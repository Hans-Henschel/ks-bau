"""SYS-COCKPIT-01 W3: lesende Quellen, JSON auf stdout, Fehler laut auf stderr.

Alter der Wartenden = Näherung: Tage seit letzter Ticket-Änderung, nicht Wartebeginn.
gh-Vertrag: cli.github.com/manual/gh_run_list und gh_issue_list, Abruf 2026-11-29.
"""
import argparse
import ast
from collections import Counter
from contextlib import closing, contextmanager, redirect_stdout
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

import wurzeln
from start_hilfe import verborgen_kwargs
from testgate_klassen import _parse_ausnahmen

ROOT = Path(__file__).resolve().parents[1]
# V17: 1000 (Plan §2, BAUCH); voller Abruf ist ungültig statt still abgeschnitten.
TICKET_LIMIT = 1000
# V12: zehn nicht-uebersprungene Laeufe (Plan §2, BAUCH).
TEST_LIMIT = 10
# E16: 62/100 am 2026-12-28 uebersprungen (Audit-Messung im Auftrag).
# Erst 100 holen, dann filtern: volle 10 bleiben trotz leerer Antrag-Laeufe sichtbar.
TEST_ABRUF_LIMIT = 100
# V2: jede Quelle läuft außen höchstens 120 s; auch direkte Aufrufe sind begrenzt.
ZEITGRENZE_S = 120
ALTER = r"(?:(?P<tage>\d+) Tage alt|Alter unbekannt)"
HANDGRIFF = re.compile(
    r"^- #(?P<nr>\d+) · Handgriff: (?P<text>.*?) · Befehl: `(?P<befehl>.*?)`"
    r" · Warum nur Hans: (?P<warum_nur_hans>.*?) · " + ALTER + r" · \[Link\]\((?P<url>[^\n]+)\)$")
PROTOKOLL = re.compile(
    r"^- #(?P<nr>\d+) · Halt (?P<halt>\S+) · Stellung (?P<stellung>\S+) · " + ALTER
    + r" · Frage: (?P<frage>.*?) · Wahl: (?P<wahl>.*?) · Rückholweg: (?P<rueckholweg>.*?)"
    r" · \[Link\]\((?P<url>[^\n]+)\)$")


def aufruf(args, *, timeout=ZEITGRENZE_S, env=None):
    p = subprocess.run(args, cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, encoding="utf-8", timeout=timeout, env=env, **verborgen_kwargs())
    if p.stderr:
        print(p.stderr, end="", file=sys.stderr)  # Bestandswarnungen bleiben sichtbar.
    p.check_returncode()
    return p.stdout


def skript(name, *args):
    return [sys.executable, str(ROOT / "scripts" / name), *args]


def halte_parse(text):
    zeilen = text.splitlines()
    if not zeilen or not re.fullmatch(r"Offen in der Abhak-Ansicht: \d+", zeilen[0]):
        raise ValueError("halte: Kopfzeile fehlt/ungültig")
    daten = {"offen_gesamt": int(zeilen[0].rsplit(": ", 1)[1]), "handgriffe": [],
             "protokolle": [], "nicht_lesbar": []}
    for zeile in zeilen[1:]:
        for muster, ziel in ((HANDGRIFF, "handgriffe"), (PROTOKOLL, "protokolle")):
            match = muster.fullmatch(zeile)
            if match:
                e = match.groupdict()
                e["nr"] = int(e["nr"])
                tage = e.pop("tage")
                e["alter_tage"] = None if tage is None else int(tage)
                e['ticket_offen'] = None  # Parser ohne gh-Zustand: explizit unbekannt.
                # W14 E3 / #5209: Titel erst aus gh, Kurzfassung noch nicht geliefert.
                e.update(ticket_titel=None, kurz_text=None, kurz_aktuell=None)
                daten[ziel].append(e)
                break
        else:
            daten["nicht_lesbar"].append(zeile)
    halte_auswahl(daten)
    daten['ticketzustand_fehler'] = None
    return daten


# W9-A notwendigkeit: muss. Beruehrt: halte/tafel -> Erzeuger-Schemata ->
# ht_tafel (tafel + lesender halte-Subrequest), hg_tab/hz_halt/hz_alter/hz_prot,
# h_kpi/hp_kpi und Detailseiten; pruefen_e15 Z2, cockpit.js TEILE unveraendert.
# Andere halte_tafel-Verbraucher/Schreibwege: leer/unberuehrt.
HALT_BEZEICHNUNG = {
    'h4': 'Änderung an Kern, Regeln, Hooks', 'h5': 'Einwand von Gewicht',
    'h7': 'Kontext-Halte-Schwelle', 'start': 'Ticket-Start',
    'beispiele': 'Beispiel-Abnahme', 'abschluss': 'Schließen und Löschen', 'sonstig': 'Rest',
    'familien': 'Prüfer-Familien (kein Halt)',
    'vertretung': 'Review-Bot (nur Anzeige, kein Halt)',
}
# E22 §11.15.4: Wort und Tooltip aus Entwurf build.py, KLAR.
HALT_KURZ = {
    'h4': ('Regel-Änderung', 'Halt (4): Änderung am Kern oder an Regeln, Skills und Hooks'),
    'h5': ('Einwand von Gewicht', 'Halt (5): gebundener Prüfer-Einwand von Gewicht'),
    'h7': ('Kontext-Schwelle', 'Halt (7): Kontext-Halte-Schwelle erreicht'),
    'start': ('Ticket-Start', 'Ticket-Start-Halt'),
    'beispiele': ('Beispiel-Abnahme', 'Abnahme der Beispiele eines Bauplans'),
    'abschluss': ('Ticket schließen', 'Halt (8): Schließen und Löschen eines Tickets'),
    'sonstig': ('übriger Halt', 'sonstig: fängt alle Halte ohne eigene Zeile'),
}
# Sieben reine Anzeige-Stufen aus dem abgenommenen Entwurf, keine Ampel-Grenzen.
ALTER_STUFEN = (
    ('heute', 0, 0), ('1 Tag', 1, 1), ('2–3 Tage', 2, 3), ('4–7 Tage', 4, 7),
    ('8–14 Tage', 8, 14), ('15–21 Tage', 15, 21), ('22 Tage und älter', 22, None),
)
# W9-A: ein gh-Abruf mit 500 Tickets. Volle Antwort => unbekannt mit Diagnose,
# nie still abschneiden; fehlender Zustand entfernt keine Zeile.
HALTE_TICKET_LIMIT = 500


def tafel_konstanten():
    namen = {'SCHLUESSEL', 'FESTE_SCHLUESSEL', 'GRUND_STELLUNG', 'TAFEL_TICKET'}
    baum = ast.parse((ROOT / 'scripts/halte_tafel.py').read_text(encoding='utf-8'))
    return {n.targets[0].id: ast.literal_eval(n.value) for n in baum.body
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
            and n.targets[0].id in namen}


class TafelLesefehler(ValueError):
    def __init__(self, art, text):
        super().__init__(text)
        self.art = art


def tafel_lesen():
    k = tafel_konstanten()
    # W9-A: 20 s = zwei vorhandene 8-s-Lesungen + 4 s Start (BAUCH).
    # Aeussere Prozessbaum-Grenze im Erzeuger faengt auch haengende Enkel.
    p = subprocess.run(skript('halte_tafel.py', 'zeigen', k['TAFEL_TICKET']),
        cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True,
        encoding='utf-8', timeout=20, **verborgen_kwargs())
    for zeile in p.stderr.splitlines():
        fehler = re.search(r'(Tafel|Ticket) nicht lesbar, alle an \((.*)\)', zeile)
        if fehler:
            raise TafelLesefehler(fehler[1].lower(), fehler[2])
    if p.stderr:
        print(p.stderr, file=sys.stderr, end='')
    p.check_returncode()
    stellungen = []
    for zeile in p.stdout.splitlines():
        m = re.fullmatch(r'(\S+): (an|semi|aus) \((Ticket|Tafel|Grundstellung|Anzeige, nicht wirksam)\)', zeile)
        if not m:
            raise ValueError('tafel: ungueltige zeigen-Zeile: ' + zeile)
        s, stellung, herkunft = m.groups()
        stellungen.append(dict(schluessel=s, stellung=stellung,
            # Die reine Anzeige stammt ebenfalls nur aus dem globalen Tafel-Journal.
            herkunft='Tafel' if herkunft in ('Ticket', 'Anzeige, nicht wirksam') else herkunft,
            bezeichnung=HALT_BEZEICHNUNG[s]))
    if [r['schluessel'] for r in stellungen] != list(k['SCHLUESSEL']):
        raise ValueError('tafel: zeigen liefert nicht genau die geordneten Schalter')
    return dict(stellungen=stellungen, fest_an=list(k['FESTE_SCHLUESSEL']))


def halte_auswahl(daten):
    # W14 E3: einmal je Rohzeile gruppieren, auch geschlossene Tickets behalten.
    # Quellposition bricht Gleichstände, unbekanntes Alter steht immer hinten.
    def altersrang(alter):
        return (alter is None, 0 if alter is None else -alter)

    # W14 E5: dieselbe Wort-Zuordnung für jede Zeile und die Startprojektion.
    # Audit: Rohzeilen gehören dem Aufrufer; ausschließlich Kopien anreichern.
    daten['protokolle'] = [dict(r) for r in daten['protokolle']]
    for r in daten['protokolle']:
        r['halt_wort'], r['halt_tipp'] = HALT_KURZ.get(r['halt'], (r['halt'], r['halt']))
        r['stellung_wort'] = {'aus': 'vom Set', 'semi': 'vorläufig vom Set'}.get(
            r['stellung'], r['stellung'])
    daten['gruppen'] = {}
    for key in ('handgriffe', 'protokolle'):
        zeilen = daten[key]
        gruppen = {}
        for i, r in enumerate(zeilen):
            g = gruppen.setdefault(r['nr'], dict(nr=r['nr'], titel=None, anzahl=0,
                aeltestes_alter=None, pos=i, eintraege=[]))
            if not g['titel'] and r.get('ticket_titel'):
                g['titel'] = r['ticket_titel']
            g['anzahl'] += 1
            g['eintraege'].append(i)
            if r['alter_tage'] is not None:
                g['aeltestes_alter'] = max(r['alter_tage'],
                    g['aeltestes_alter'] if g['aeltestes_alter'] is not None else r['alter_tage'])
        for g in gruppen.values():
            g['eintraege'].sort(key=lambda i: (altersrang(zeilen[i]['alter_tage']), i))
        daten['gruppen'][key] = sorted(gruppen.values(),
            key=lambda g: (altersrang(g['aeltestes_alter']), g['pos']))
    for name, zustand in (('offen_tickets', True), ('geschlossen_tickets', False)):
        daten[name] = {key: sum(r['ticket_offen'] is zustand for r in daten[key])
                       for key in ('handgriffe', 'protokolle')}
    hand = [dict(r, art='Handgriff', kurztext=r['text']) for r in daten['handgriffe']
            if r['ticket_offen'] is not False]
    prot = [dict(r, art='Protokoll', kurztext=r['frage']) for r in daten['protokolle']
            if r['ticket_offen'] is not False]
    def alt(r):
        return (r['alter_tage'] is None, 0 if r['alter_tage'] is None else -r['alter_tage'])
    hand.sort(key=alt)
    semi = sorted((r for r in prot if r['stellung'] == 'semi'), key=alt)
    rest = sorted((r for r in prot if r['stellung'] != 'semi'),
                  key=lambda r: (r['alter_tage'] is None, r['alter_tage']))
    auswahl = hand + semi + rest
    # W9-A Plan: hoechstens 5 Zeilen, Restzahl explizit, Detail unbeschraenkt.
    daten['kurzliste'] = auswahl[:5]
    daten['weitere'] = max(0, len(auswahl) - 5)

    # E22 notwendigkeit: muss. Additive Startseiten-Projektion; Rohlisten,
    # Bereich-2-Auswahl und diagramm_anteile bleiben unveraendert.
    sicht, angezeigt = {}, {}
    for key in ('handgriffe', 'protokolle'):
        angezeigt[key] = [r for r in daten[key] if r['ticket_offen'] is not False]
        unbekannt = sum(r['ticket_offen'] is None for r in daten[key])
        def rang(r, key=key):
            alter = r['alter_tage']
            return (alter is None, 0 if alter is None else (
                -alter if key == 'handgriffe' else alter), r['nr'])
        kurz = [dict(r) for r in sorted(angezeigt[key], key=rang)[:5]]
        sicht[key] = {'unbekannt': unbekannt,
            'anzeige': daten['offen_tickets'][key] + unbekannt, 'kurz': kurz}
    halte = Counter(r['halt'] for r in angezeigt['protokolle'])
    sicht['halt_zeilen'] = [{'halt': h, 'wort': HALT_KURZ.get(h, (h, h))[0],
        'tipp': HALT_KURZ.get(h, (h, h))[1], 'anzahl': n}
        for h, n in sorted(halte.items(), key=lambda p: (-p[1], p[0]))]
    alle = angezeigt['handgriffe'] + angezeigt['protokolle']
    alter = [r['alter_tage'] for r in alle if r['alter_tage'] is not None]
    sicht['alter_stufen'] = [{'name': name, 'von': von, 'bis': bis,
        'anzahl': sum(a >= von and (bis is None or a <= bis) for a in alter)}
        for name, von, bis in ALTER_STUFEN]
    sicht['zeilen'] = {'anzeige': sum(sicht[k]['anzeige'] for k in angezeigt),
        'alter_unbekannt': len(alle) - len(alter), 'aelteste_tage': max(alter, default=None)}
    daten['sicht'] = sicht


def halte():
    daten = halte_parse(aufruf(skript('halte_tafel.py', 'offen')))
    konstanten = tafel_konstanten()
    try:
        tickets = json.loads(aufruf(['gh', 'issue', 'list', '--label', 'halte-offen',
            '--state', 'all', '--limit', str(HALTE_TICKET_LIMIT), '--json', 'number,state,title']))
        if not isinstance(tickets, list) or len(tickets) >= HALTE_TICKET_LIMIT:
            raise ValueError('Ticket-Zustaende unvollstaendig: Limit 500 oder ungueltige Liste')
        if any(type(t['number']) is not int or t['state'] not in ('OPEN', 'CLOSED') for t in tickets):
            raise ValueError('Ticket-Zustaende ungueltig')
        zustaende = {t['number']: t['state'] == 'OPEN' for t in tickets}
        titel = {t['number']: t.get('title') for t in tickets}
        if any(v is not None and not isinstance(v, str) for v in titel.values()):
            raise ValueError('Ticket-Titel ungueltig')
        daten['ticketzustand_fehler'] = None
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
        # GitHub-Systemgrenze: unbekannt bleibt sichtbar, keine Zeile verschwindet.
        zustaende, titel = {}, {}
        daten['ticketzustand_fehler'] = str(exc)
    for key in ('handgriffe', 'protokolle'):
        for r in daten[key]:
            r['ticket_offen'] = zustaende.get(r['nr'])  # fehlendes Ticket ist unbekannt
            r['ticket_titel'] = titel.get(r['nr'])
    # W15 E2: vor den Kopien in Kurzliste und Sicht anreichern, nie ein Modell.
    from cockpit_kurz import anreichern
    anreichern('halte', daten)
    halte_auswahl(daten)
    daten['grundstellung'] = {'schalter': list(konstanten['SCHLUESSEL']),
        'fest_an': list(konstanten['FESTE_SCHLUESSEL']), 'stellung': konstanten['GRUND_STELLUNG']}
    return daten


def wartende(*, jetzt=None):
    if jetzt is None:
        jetzt = datetime.now(timezone.utc)
    liste = json.loads(aufruf(skript("wartet_liste.py")))
    aktiv = json.loads(aufruf(["gh", "issue", "list", "--state", "open", "--limit", str(TICKET_LIMIT),
                           "--json", "number,updatedAt,labels,url"]))
    if len(aktiv) >= TICKET_LIMIT:
        raise ValueError("V17: Ticket-Limit erreicht; Quelle ungueltig")
    nach_nr = {t["number"]: t for t in aktiv}
    eintraege = []
    for e in liste:
        t = nach_nr[e["nr"]]  # Drift/Formfehler wird laut; kein erfundenes Ticket.
        zeit = t["updatedAt"]
        alter = None if zeit is None else max(0, (jetzt - datetime.fromisoformat(zeit.replace("Z", "+00:00"))).days)
        eintraege.append({"nr": e["nr"], "titel": e["titel"], "frage": e["frage"],
            "stand_notiz": e["stand_notiz"], "marken": [l["name"] for l in t["labels"]],
            "zuletzt_aktiv": zeit, "alter_tage": alter, "url": t["url"]})
        # W18: additiv und nicht im Schema. Fehlt der Schlüssel, bleibt er weg (`leitstand`: unbekannt).
        if "frage_echt" in e:
            eintraege[-1]["frage_echt"] = e["frage_echt"]
    alter = [e["alter_tage"] for e in eintraege if e["alter_tage"] is not None]
    daten = {"anzahl": len(eintraege), "aelteste_tage": max(alter) if alter else None, "eintraege": eintraege}
    from cockpit_kurz import anreichern
    anreichern("wartende", daten)
    return daten


def _papier_pruefen(root, ordner=("docs/vorhaben", "docs/worker")):
    root = Path(root)
    for rel in ordner:
        if not (root / rel).is_dir():
            raise FileNotFoundError(f"Papier-Ort fehlt: {root / rel}")
    return root


def papier_ort():
    """E16: Papier bleibt in der Werkstatt, auch beim direkten Quellen-Aufruf."""
    import wurzeln
    gesetzt = os.environ.get('KS_PAPIER_ROOT', '')
    if gesetzt.strip():
        root = Path(gesetzt)
    else:
        root = Path(wurzeln.systemorte().hauptordner)
    return _papier_pruefen(root)


def wiedervorlagen_befehl():
    return skript('park_wiedervorlage.py', '--json', '--alle', '--root', str(papier_ort()), '--github')


def wiedervorlagen():
    roh = json.loads(aufruf(wiedervorlagen_befehl()))
    if any(q["status"] != "gelesen" for q in roh["quellen"]):
        raise ValueError("wiedervorlagen: mindestens eine Quell-Datei nicht lesbar")
    namen = {"bauplan": "bauplan", "github_ticket": "ticket", "park_register": "register"}
    eintraege, nach_quelle = [], {"bauplan": 0, "ticket": 0, "register": 0}
    for e in roh["eintraege"]:
        if e["art"] == "review_faellig":
            quelle = namen[e["quelle"]]
            nach_quelle[quelle] += 1
            eintraege.append({"quelle": quelle, "id": e["id"], "review": e["review"],
                              "datei": e["datei"], "zeile": e["zeile"],
                              "tage_ueber": e["tage_ueber"],
                              # §4: String-Vertrag erhalten; fehlender Quelltext wird
                              # sichtbar gemeldet, niemals ein Auslöser erfunden.
                              "ausloeser": "Quelle fehlt: Auslöser" if e["ausloeser"] is None else e["ausloeser"]})
    return {"stichtag": roh["stichtag"], "faellig": len(eintraege), "gesamt": len(roh["parks"]),
        "laengste_ueberfaelligkeit_tage": max((e["tage_ueber"] for e in eintraege), default=None),
        "nach_quelle": nach_quelle,
        "parks_nach_quelle": dict(Counter(namen[e["quelle"]] for e in roh["parks"])),
        "quellen_gelesen": len(roh["quellen"]),
        "nach_art": {art: sum(e["art"] == art for e in roh["eintraege"]) for art in (
            "review_faellig", "messweg_fehlt", "review_fehlt", "review_unlesbar",
            "ausloeser_fehlt", "messweg_unlesbar", "messweg_ungemessen")},
        "messweg_fehlt": sum(e["art"] == "messweg_fehlt" for e in roh["eintraege"]), "eintraege": eintraege}


def _faelle_gleich(handlung, faelle, zeitzone='Europe/Berlin'):
    """W14 E7: Mehrfachmengen, Ortsminute in der Zeitzone des Zeitplans; unprüfbar ist nicht gleich.

    routinen() reicht plan['zeitzone'] durch (dieselbe Zone, in der worker_tafel die Meldung
    schreibt); der Rückfall Europe/Berlin gilt nur für Aufrufer ohne Zeitplan (z. B. Messskript).
    """
    from zoneinfo import ZoneInfo
    links, rechts = Counter(), Counter()
    try:
        for meldung in handlung:
            if meldung['art'] != 'fall':
                continue
            routine, rest = meldung['text'].split(' · ', 1)
            text, minute = rest.rsplit(' · seit ', 1)
            if not routine or datetime.strptime(minute, '%Y-%m-%d %H:%M').strftime('%Y-%m-%d %H:%M') != minute:
                return None
            links[routine, text, minute] += 1
        zone = ZoneInfo(zeitzone)
        for fall in faelle:
            minute = _routinen_zeit(fall['seit']).astimezone(zone).strftime('%Y-%m-%d %H:%M')
            rechts[fall['routine'], fall['text'], minute] += 1
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    return links == rechts


def routinen():
    from worker_tafel import zeitplan_lesen, werkstatt_wurzel
    _papier_pruefen(werkstatt_wurzel(), ('docs/worker',))
    from cockpit_erzeuger import routinen_kartendaten_pruefen
    d = json.loads(aufruf(skript("worker_tafel.py", "lage", "--json")))
    plan = zeitplan_lesen()
    karten_befehl = ([sys.executable, os.environ["KS_KARTE_SKRIPT"]]
                     if "KS_KARTE_SKRIPT" in os.environ else skript("routinen_karte.py"))
    try:
        karten_env = os.environ.copy()
        orca_bin = karten_env.get("KS_ORCA_BIN")
        if orca_bin and Path(orca_bin).is_file():
            # Wert: Orca-Ordner zuerst im PATH; Quelle: KS_ORCA_BIN des Takt-Starters.
            # Konsequenz: nur das Karten-Kind findet Orca; ohne Datei bleibt PATH unveraendert.
            karten_env["PATH"] = str(Path(orca_bin).parent) + os.pathsep + karten_env.get("PATH", "")
        karte = json.loads(aufruf(karten_befehl, timeout=KARTE_ZEIT_S, env=karten_env))
        neu, nachgeholt, belegt = _routinen_karte(karte, plan)
        # M11/K1: dieselben Typen UND Invarianten wie beim Erzeuger,
        # bevor Kartenwerte den Abgleich oder die gesamte Quelle beeinflussen.
        routinen_kartendaten_pruefen(neu)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as exc:
        # K1: die Prozessgrenze ist isoliert, niemals ein Ersatz-Erfolg.
        grund = "Karte: " + str(exc)
        neu, nachgeholt, belegt = _routinen_karte({
            "zustand": "nicht_messbar", "grund": grund, "erreichbar": None,
            "routinen": None, "ausserhalb": {"routinen": None, "grund": grund}}, plan)
    offen = d["verspaetet_offen"]
    termine = d["verspaetet_offen_termine"]
    if len(offen) != len(termine):
        raise ValueError("Tafel: verspaetet_offen_termine nicht parallel")
    offen = [text for text, t in zip(offen, termine)
             if (t["routine"], _routinen_minute(t["faellig"])) not in belegt]
    h = d["handlung"]
    ampel = "gelb" if h or d["ausgeblieben"] or offen else "gruen"
    if any(e["art"] in ("fehler", "kein_ergebnis") for e in h):
        ampel = "rot"
    faelle, gruppen = [], {}
    # W14 E7: ein Durchlauf, Quellplätze erhalten auch doppelte Fälle.
    for i, fall in enumerate(d['faelle']):
        faelle.append({'routine': fall['routine'],
                       'text': ' · '.join(f'{k}: {v}' for k, v in fall['text'].items()),
                       'seit': fall['seit']})
        gruppe = gruppen.setdefault(fall['routine'], dict(nr=fall['routine'], titel=fall['routine'],
                                                        anzahl=0, pos=i, eintraege=[]))
        gruppe['anzahl'] += 1
        gruppe['eintraege'].append(i)
    return {"gesamt_ampel": ampel, "anzahl_routinen": len(d["routinen"]),
        "handlungsbedarf": h, "ausgeblieben": d["ausgeblieben"],
        "verspaetet_offen": offen, "nachgeholt": nachgeholt,
        "laeuft": d["laeuft"], "routinen": d["routinen"],
        "faelle": faelle, "faelle_gleich": _faelle_gleich(h, faelle, plan["zeitzone"]),
        "gruppen": {"faelle": list(gruppen.values())}, **neu}


# V27: 90 s, Plan E21 (BAUCH), 120 s Quellbudget minus 30 s Tafel/Aufbau.
# Bei Ueberschreitung nur die Karte nicht messbar, Tafel/Ampel bleiben erhalten.
KARTE_ZEIT_S = 90


def _routinen_zeit(iso):
    if not isinstance(iso, str):
        raise ValueError("Karte: Zeit kein ISO-Text")
    t = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    if t.utcoffset() is None:
        raise ValueError("Karte: Termin ohne Zeitzone")
    return t


def _routinen_minute(iso):
    # E21-Abgleich: gleiche UTC-Minute, kein neues Toleranzfenster.
    return _routinen_zeit(iso).astimezone(timezone.utc).replace(second=0, microsecond=0)


def _routinen_karte(karte, plan):
    from cockpit_erzeuger import SCHEMATA, pruefe
    from zoneinfo import ZoneInfo
    zone = ZoneInfo(plan["zeitzone"])
    def zeit(iso):
        return _routinen_zeit(iso).astimezone(zone).strftime("%Y-%m-%d %H:%M")
    def leer(ident, welt, name):
        return dict(id=ident, welt=welt, name=name, takt=None, bot=None,
                    zustand="nicht_messbar", ergebnis="unbekannt" if welt == "orca" else None,
                    naechster_lauf=None, letzter_lauf=None, dauer_ms=None, grund=None,
                    ticket=None, kosten_usd_7d=None)
    eintraege = {r["routine"]: r for r in plan["routinen"]}
    eintraege.update({r["wache"]: r for r in plan["wachen"]})
    if type(karte) is not dict or karte["zustand"] not in ("gelesen", "nicht_messbar"):
        raise ValueError("Karte: falsche Form")
    erreichbar = karte["erreichbar"]
    if erreichbar is not None and type(erreichbar) is not bool:
        raise ValueError("Karte: erreichbar kein Boolean/null")
    gelesen = karte["zustand"] == "gelesen"
    rows = karte["routinen"]
    if (gelesen and type(rows) is not list) or (not gelesen and rows is not None):
        raise ValueError("Karte: Zustand widerspricht Routinen")
    grund = None if gelesen else karte["grund"]
    if not gelesen and not isinstance(grund, str):
        raise ValueError("Karte: Fehlergrund fehlt")
    zeilen, nachgeholt, belegt = [], [], set()
    unbewertbar = []
    # V29: Fenster/Zustaende stammen aus termine_bewerten, nicht neu berechnen.
    # R8: nicht_messbar eigens zaehlen (977/1072 im Messbeleg), nie verschweigen.
    zaehlung = dict.fromkeys(("puenktlich", "nachgeholt", "uebersprungen", "fehlgeschlagen",
                             "nicht_messbar"), 0) if gelesen else None
    if rows is None:
        for name, r in eintraege.items():
            row = leer("orca:" + name, "orca", name)
            row.update(takt=r["cron"], bot=r.get("bot"), grund=grund,
                       zustand="wartet_auf_orca" if erreichbar is False else "nicht_messbar")
            zeilen.append(row)
    else:
        for r in rows:
            if type(r) is not dict:
                raise ValueError("Karte: Orca-Zeile kein Objekt")
            name = r["name"]
            if not isinstance(name, str):
                raise ValueError("Karte: Name kein Text")
            row = leer("orca:" + name, "orca", name)
            p = eintraege.get(name)
            if p is not None:
                row.update(takt=p["cron"], bot=p.get("bot"))
            if "termine" not in r:
                row["grund"] = r["grund"]
                unbewertbar.append(f'{name}: {r["grund"]}')
                zeilen.append(row)
                continue
            if type(r["termine"]) is not list:
                raise ValueError("Karte: Termine keine Liste")
            for t in r["termine"]:
                if type(t) is not dict:
                    raise ValueError("Karte: Termin kein Objekt")
                _routinen_zeit(t["termin"])
                if t["start"] is not None:
                    _routinen_zeit(t["start"])
                if not isinstance(t["zustand"], str):
                    raise ValueError("Karte: Termin-Zustand kein Text")
                if t["dauer_ms"] is not None and type(t["dauer_ms"]) is not int:
                    raise ValueError("Karte: Dauer keine Ganzzahl/null")
                if t["grund"] is not None and not isinstance(t["grund"], str):
                    raise ValueError("Karte: Termin-Grund kein Text/null")
                if t["ergebnis"] is not None and t["ergebnis"] not in ("gelungen", "gescheitert", "unbekannt"):
                    raise ValueError("Karte: ungueltiges Ergebnis")
            termine = sorted(r["termine"], key=lambda t: _routinen_zeit(t["termin"]))
            for t in termine:
                if t["zustand"] in zaehlung:
                    zaehlung[t["zustand"]] += 1
                if t["zustand"] == "nachgeholt":
                    belegt.add((name, _routinen_minute(t["termin"])))
                    nachgeholt.append(f'{name} · Termin {zeit(t["termin"])} · gestartet '
                                      f'{zeit(t["start"])} · nachgeholt, Erfolg belegt')
            row.update(naechster_lauf=r["nächster_lauf"], kosten_usd_7d=r["kosten_usd_7d"])
            starts = [t["start"] for t in termine if t["start"] is not None]
            row["letzter_lauf"] = max(starts, key=_routinen_zeit) if starts else None
            if termine:
                t = termine[-1]
                row.update(zustand=t["zustand"], ergebnis=t["ergebnis"] or "unbekannt",
                           dauer_ms=t["dauer_ms"], grund=t["grund"])
                auffaellig = [a for a in termine[:-1] if a["zustand"] in (
                    "uebersprungen", "fehlgeschlagen", "nachgeholt", "ausgeblieben")]
                if t["zustand"] == "puenktlich" and auffaellig:
                    a = auffaellig[-1]
                    dauer = "Dauer nicht messbar" if a["dauer_ms"] is None else f'{a["dauer_ms"] // 1000} s'
                    row["grund"] = (f'zuletzt pünktlich; {zeit(a["termin"])} {a["zustand"]} '
                                    f'nach {dauer}: {a["grund"] or a["zustand"]}')
            else:
                row["zustand"] = "ausgeschaltet" if p is not None and p.get("aktiv") is False else "kein_termin_im_fenster"
            zeilen.append(row)
    aussen = karte["ausserhalb"]
    if type(aussen) is not dict:
        raise ValueError("Karte: Außerhalb kein Objekt")
    if aussen["routinen"] is None:
        row = leer("ausserhalb", "karte", "Außerhalb-Karte")
        row["grund"] = aussen["grund"]
        zeilen.append(row)
    else:
        if type(aussen["routinen"]) is not list:
            raise ValueError("Karte: Außerhalb keine Liste")
        for r in aussen["routinen"]:
            if type(r) is not dict:
                raise ValueError("Karte: Außerhalb-Zeile kein Objekt")
            # Der Ersatztext darf einen ungueltigen, aber falsy Rohwert
            # (etwa [] als Grund) nicht in scheinbar gueltigen Text verwandeln.
            pruefe(r["grund"], SCHEMATA["routinen"]["alle_routinen"][0]["grund"])
            unbekannt = r["zustand"] == "unbekannte Aufgabe"
            row = leer("windows:" + r["name"] if unbekannt else r["id"], r["welt"], r["name"])
            row.update(zustand=r["zustand"], takt=r.get("takt_text"), ticket=r.get("ticket"),
                       naechster_lauf=r.get("naechster_lauf"), letzter_lauf=r.get("letzter_lauf"),
                       grund=r["grund"] or f'Außerhalb Orca: {r["zustand"]}; kein Orca-ERGEBNIS-Vertrag')
            zeilen.append(row)
    drift = [f'{r["name"]} · {r["zustand"]}' for r in zeilen if r["welt"] != "orca" and
             r["zustand"] in ("unbekannte Aufgabe", "fehlt", "angekündigt, fehlt")]
    if unbewertbar:
        # M12: unbekannte Termin-Anzahl ist keine 0. Die Kachel zeigt den
        # bestehenden null-Zweig samt Grund; gueltige Einzelzeilen bleiben.
        zaehlung = None
        grund = "7-Tage-Zählung unvollständig: " + "; ".join(unbewertbar)
    return dict(orca_erreichbar=erreichbar, orca_grund=grund, alle_routinen=zeilen,
                nachholen_7d=zaehlung, drift=drift), nachgeholt, belegt


def quarantaene_parse(text, geaendert):
    # Besitzer-Vertrag: testgate_klassen.py:276-342 (Frist :260-273).
    # Keine zweite Formatannahme; defekte Einzelzeilen bleiben laute Hinweise,
    # ohne die gültigen Einträge der ganzen Quelle zu verwerfen.
    liste = _parse_ausnahmen(text)
    defekte_zeilen, hinweise, gesehen = [], [], set()
    for nummer, zeile in enumerate(text.splitlines(), 1):
        einzeln = _parse_ausnahmen(zeile)
        kennungen = set(einzeln.gueltig) | set(einzeln.tests)
        gruende = [grund for _, grund in einzeln.defekt]
        if kennungen & gesehen:
            gruende.append("doppelter Eintrag: " + zeile.strip())
        gesehen.update(kennungen)
        if gruende:
            defekte_zeilen.append(nummer)
            hinweise.append(f"Quarantäne Zeile {nummer}: " + "; ".join(gruende))
    for kennung, grund in liste.defekt:
        print(f"Quarantäne Hinweis: {kennung}: {grund}", file=sys.stderr)
    dateien = [{"pfad": pfad, "grund": grund, "wieder_rein_wenn": wieder}
               for pfad, (grund, wieder) in liste.gueltig.items()]
    tests = [{"pfad": e.datei, "test": e.kennung.split("::", 1)[1],
              "grund": e.grund, "wieder_rein_wenn": e.wieder,
              "zustaendig": e.zustaendig, "bis": e.bis.isoformat()}
             for e in liste.tests.values()]
    return {"liste_geaendert": geaendert, "datei_zeilen": dateien, "test_zeilen": tests,
            "defekte_anzahl": len(defekte_zeilen), "defekte_zeilen": defekte_zeilen,
            "hinweise": hinweise}


def tests_quarantaene(*, pfad=ROOT / "scripts" / "testgate_ausnahmen.txt"):
    zeit = aufruf(["git", "log", "-1", "--format=%cI", "--", "scripts/testgate_ausnahmen.txt"]).strip()
    return quarantaene_parse(Path(pfad).read_text(encoding="utf-8"), zeit if zeit else None)


def ci_parse(roh):
    zaehlung = {"success": 0, "failure": 0, "skipped": 0, "sonstige": 0}
    laeufe, aussage = [], []
    for r in sorted(roh, key=lambda r: r["createdAt"], reverse=True):
        ergebnis = r["conclusion"] if r["status"] == "completed" else r["status"]
        e = {"zeit": r["createdAt"], "ergebnis": ergebnis, "titel": r["displayTitle"], "url": r["url"]}
        laeufe.append(e)
        zaehlung[ergebnis if ergebnis in ("success", "failure", "skipped") else "sonstige"] += 1
        if r["status"] == "completed" and ergebnis != "skipped":
            aussage.append(e)
    return {"zaehlung": zaehlung, "laeufe": laeufe, "letzter_aussagekraeftiger": aussage[0] if aussage else None}


BAU_REPO = "Hans-Henschel/ks-bau"


def tests_ci_befehl():
    return ["gh", "run", "list", "-R", BAU_REPO, "--workflow", "ks-bau-pruefung.yml",
            "--limit", str(TEST_ABRUF_LIMIT), "--json", "createdAt,conclusion,status,displayTitle,url"]


def ci_auswahl(roh):
    laeufe = sorted((r for r in roh if r['conclusion'] not in ('skipped', 'cancelled')),
                    key=lambda r: r['createdAt'], reverse=True)[:TEST_LIMIT]
    if not laeufe:
        raise ValueError('tests_ci: keine nicht-uebersprungenen Laeufe im Abruf')
    # zaehlung.skipped bleibt fuer Schema/Seite vorhanden (fuer die Auswahl 0).
    return ci_parse(laeufe)


def tests_ci():
    return ci_auswahl(json.loads(aufruf(tests_ci_befehl())))


def ticket_repo_binden(env=None):
    from welle_merge import TICKET_REPO
    ziel = os.environ if env is None else env
    ziel['GH_REPO'] = TICKET_REPO


# E6: dieselben Ausdrücke wie ks_last_und_tor.json; keine erfundenen Nullzahlen.
SYSTEM_QUERIES = {
    "cpu_prozent": "ks:host_cpu_prozent",
    "zeit_ueber_90_24h_prozent": "100 * avg_over_time(ks:host_cpu_ueber_90[24h])",
    "speicher_commit_prozent": "100 * ks:speicher_commit_anteil",
    "ruhe_cpu_24h_prozent": "avg_over_time(ks:host_cpu_prozent_ruhe[24h])",
    # Entwurf Bereich 8: dieselben Bestandsreihen; leere Reihe bleibt null (§4).
    "cpu_ohne_zuordnung_prozent": "ks:cpu_ohne_zuordnung_anteil_prozent",
    "zeit_ueber_90_7t_prozent": "100 * avg_over_time(ks:host_cpu_ueber_90[7d])",
    "freier_ram_gb": "max(windows_memory_available_bytes) / 1024^3",
    "wartende_starts": "sum(ks_start_wartend)",
    "prometheus_serien": "prometheus_tsdb_head_series",
}
LEISTUNG_QUERIES = {
    "wartende_starts": "sum(ks_start_wartend)",
    # E6: Anzahl aus windows_process_info (ks_gruppen.rules.yml), nicht bool-Merker.
    "testlaeufe_aktiv": 'count(windows_process_info{ks_rolle="tests"})',
    "freier_ram_gb": "max(windows_memory_available_bytes) / 1024^3",
}
# Health-Pfade: tools/monitoring/README.md und Langfuse public health (ohne Schlüssel).
HEALTH = {"Prometheus": "http://127.0.0.1:9090/-/healthy",
          "Grafana": "http://127.0.0.1:3000/api/health",
          "Langfuse": "http://127.0.0.1:3100/api/public/health"}


def http_get(url, *, timeout=ZEITGRENZE_S):
    # V2: 120 s an der HTTP-Grenze; der Sammler begrenzt die ganze Quelle.
    with urlopen(url, timeout=timeout) as antwort:  # noqa: S310 - Feste lokale Monitoring-Endpunkte der Sammler
        return antwort.status, antwort.read()


def prom_query(query, zeit):
    # E6/V13: time gehört zur API, Doku-Abruf 2026-11-29:
    # https://prometheus.io/docs/prometheus/latest/querying/api/#instant-queries
    status, body = http_get("http://127.0.0.1:9090/api/v1/query?" + urlencode({"query": query, "time": zeit}))
    roh = json.loads(body)
    if status != 200 or roh["status"] != "success" or roh["data"]["resultType"] != "vector":
        raise ValueError("Prometheus: erfolgreiche Vektor-Antwort erwartet")
    for warnung in roh.get("warnings", []):  # optionales API-Feld, keine Ersatzdaten
        print(f"Prometheus Warnung: {warnung}", file=sys.stderr)
    reihen = roh["data"]["result"]
    if not isinstance(reihen, list):
        raise ValueError("Prometheus: result ist keine Liste")
    for r in reihen:
        if not isinstance(r["metric"], dict) or len(r["value"]) != 2:
            raise ValueError("Prometheus: ungültige Reihe")
        wert = float(r["value"][1])
        if not math.isfinite(wert):
            raise ValueError("Prometheus: nicht endlicher Wert")
    return reihen


def prom_query_range(query, start, ende, schritt):
    """W12 E1: GET-Matrix; keine Instant-Abfragen in SYSTEM_QUERIES aendern.

    Vertrag: prometheus.io/docs/prometheus/latest/querying/api/#range-queries
    und #range-vectors, abgerufen 2026-12-19 (W12-Probe im Ticket-Ordner).
    """
    status, body = http_get('http://127.0.0.1:9090/api/v1/query_range?' + urlencode(
        dict(query=query, start=start, end=ende, step=schritt)))
    try:
        roh = json.loads(body)
        if status != 200 or roh['status'] != 'success' or roh['data']['resultType'] != 'matrix':
            raise ValueError('Prometheus: erfolgreiche Matrix-Antwort erwartet')
        reihen = roh['data']['result']
        if not isinstance(reihen, list):
            raise ValueError('Prometheus: result ist keine Liste')
        for r in reihen:
            if not isinstance(r['metric'], dict) or not isinstance(r['values'], list):
                raise ValueError('Prometheus: ungueltige Matrix-Reihe')
            for punkt in r['values']:
                if (not isinstance(punkt, list) or len(punkt) != 2
                        or type(punkt[0]) not in (int, float) or not isinstance(punkt[1], str)
                        or not all(math.isfinite(float(v)) for v in punkt)):
                    raise ValueError('Prometheus: ungueltiger oder nicht endlicher Matrix-Punkt')
    except (KeyError, TypeError) as exc:
        raise ValueError('Prometheus: ungueltige Matrix-Antwort') from exc
    for warnung in roh.get('warnings', []):  # optionales Feld der Fremd-API
        print(f'Prometheus Warnung: {warnung}', file=sys.stderr)
    return reihen


def _cpu_tagesreihe(zeit):
    from datetime import UTC, timedelta
    jetzt = datetime.fromisoformat(zeit)
    if jetzt.utcoffset() is None:
        raise ValueError('CPU-Verlauf: Zeit ohne Zeitzone')
    ende = jetzt.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    reihe = dict(fehler='', punkte=[])
    try:
        # E1: 14 volle Tage, ein Tagesmittel pro Tag. 86400 s = UTC-Tag;
        # avg_over_time[1d] am Folgemorgen gehoert zum Vortag. Deshalb
        # 14 Auswertungen von ende-13d bis ende (beide Grenzen inklusiv).
        # Prometheus-Funktionsdoku avg_over_time, Abruf 2026-12-19.
        start = ende - timedelta(days=13)
        rows = prom_query_range('avg_over_time(ks:host_cpu_prozent[1d])',
                                start.isoformat(), ende.isoformat(), 86400)
        if len(rows) > 1:
            raise ValueError('CPU-Verlauf: mehrere Host-Reihen')
        punkte = []
        for row in rows:
            for timestamp, wert in row['values']:
                zeitpunkt = datetime.fromtimestamp(timestamp, UTC)
                if (not start <= zeitpunkt <= ende or zeitpunkt.hour or zeitpunkt.minute
                        or zeitpunkt.second or zeitpunkt.microsecond):
                    raise ValueError('CPU-Verlauf: Punkt ausserhalb des UTC-Tagesrasters')
                punkte.append(dict(tag=(zeitpunkt - timedelta(days=1)).date().isoformat(), wert=float(wert)))
        if len({p['tag'] for p in punkte}) != len(punkte):
            raise ValueError('CPU-Verlauf: doppelter Tag')
        reihe['punkte'] = sorted(punkte, key=lambda p: p['tag'])
    except (OSError, ValueError, OverflowError) as exc:
        # E1 Quellgrenze: kein alter Wert/keine Null; keine URLs ausgeben.
        reihe['fehler'] = 'CPU-Tagesmittel nicht abgerufen (' + type(exc).__name__ + ')'
    return reihe


def einzelwert(query, zeit):
    reihen = prom_query(query, zeit)
    if not reihen:
        return None  # §4: ausschließlich eine fehlende Reihe ist null, nie 0.
    if len(reihen) != 1:
        raise ValueError(f"Prometheus: mehrere Reihen für Einzelwert {query}")
    return float(reihen[0]["value"][1])


def dienste():
    ergebnis = []
    # V2: drei Health-Aufrufe teilen 3/4 des 120-s-Budgets (je 30 s,
    # BAUCH, abgeleitet aus V2); 1/4 bleibt für die Prometheus-Abfragen.
    # Schaden ohne Unterbudget: ein hängender Dienst verhindert sein „unten“.
    timeout = ZEITGRENZE_S / (len(HEALTH) + 1)
    for name, url in HEALTH.items():
        try:
            status, body = http_get(url, timeout=timeout)
            lage = "oben" if status == 200 else "unten"
            info = f"GET {url}: HTTP {status} · {body.decode('utf-8')}"
        except (URLError, TimeoutError, ConnectionError) as exc:
            lage, info = "unten", f"GET {url}: {exc}"
        ergebnis.append({"name": name, "lage": lage, "info": info})
    return ergebnis


# RV-6-W3 E1: Zeile „Mini-Job“ in `system()`. Rohreihen der Mini-Prozesse,
# ohne Regel am Mini; der Abfrage-String geht genau so an Prometheus.
MINI_JOB_QUERY = r'windows_mini_process_start_time_seconds_timestamp{job="windows_mini",process=~"Runner\\.(Worker|Listener)"}'
# Wert: 100 min · Quelle: Wellen-Plan RV-6-W3 (90 min Zeitgrenze der Teil-Läufe
# plus Nachlauf; der Abstand ist ⚠ BAUCH) · Folge: Worker älter als 100 min = Verdacht.
MINI_JOB_VERDACHT_S = 100 * 60


def mini_job_zeile(zeit: str) -> dict:
    """{"name": "Mini-Job", "lage": "oben"|"unten"|"unbekannt", "info": str}"""
    from runner_namen import lade_rechner
    eintrag = lade_rechner().get("hans-mini")
    if eintrag is None:
        return {"name": "Mini-Job", "lage": "unbekannt", "info": "kein Eintrag in config/rechner.json"}
    reihen = prom_query(MINI_JOB_QUERY, zeit)
    jetzt = datetime.fromisoformat(zeit.replace("Z", "+00:00")).timestamp()
    listeners = 0
    aeltester = None
    for reihe in reihen:
        prozess = reihe["metric"]["process"]
        if prozess == "Runner.Listener":
            listeners += 1
        elif prozess == "Runner.Worker":
            alter = jetzt - float(reihe["value"][1])
            if aeltester is None or alter > aeltester[0]:
                aeltester = (alter, reihe["metric"]["process_id"])
    erwartet = sum(len(eintrag[feld]) for feld in (
        "runner_test", "runner_vortest", "runner_gate", "runner_org"))
    if aeltester is not None and aeltester[0] > MINI_JOB_VERDACHT_S:
        alter, pid = aeltester
        return {"name": "Mini-Job", "lage": "unten",
                "info": f"Verdacht: Worker läuft seit {int(alter // 60)} min (PID {pid}); "
                        f"{listeners} von {erwartet} Listenern sichtbar"}
    if not reihen or listeners == 0:
        return {"name": "Mini-Job", "lage": "unbekannt", "info": "nicht messbar"}
    if listeners < erwartet:
        return {"name": "Mini-Job", "lage": "unbekannt",
                "info": f"unvollständig, {listeners} von {erwartet} sichtbar"}
    if listeners > erwartet:
        return {"name": "Mini-Job", "lage": "unbekannt",
                "info": f"Runner-Liste passt nicht, {listeners} von {erwartet} sichtbar"}
    if aeltester is not None:
        return {"name": "Mini-Job", "lage": "oben",
                "info": f"ok, {listeners} von {erwartet}; "
                        f"ältester Worker {int(aeltester[0] // 60)} min"}
    return {"name": "Mini-Job", "lage": "oben",
            "info": f"ok, {listeners} von {erwartet}; kein Worker"}


def system(*, zeit=None):
    if zeit is None:
        zeit = datetime.now(timezone.utc).isoformat()
    daten = {name: einzelwert(q, zeit) for name, q in SYSTEM_QUERIES.items()}
    for feld, query, einheit, teiler in (
            ("top_cpu", "ks:gruppe_cpu_kerne", "kerne", 1),
            ("top_ram", "ks:gruppe_ram_bytes", "gb", 1024**3)):
        # Keine neue Top-N-Kappe: alle gelieferten Gruppen, nach Last sortiert.
        daten[feld] = sorted([{"gruppe": r["metric"]["gruppe"], einheit: float(r["value"][1]) / teiler}
                              for r in prom_query(query, zeit)], key=lambda r: r[einheit], reverse=True)
    daten["dienste"] = [mini_job_zeile(zeit), *dienste()]
    # Größen aus dem Entwurf; kein künstliches Top-N und keine Laufwerksauswahl.
    daten["laufwerke"] = [{"laufwerk": r["metric"]["volume"], "frei_gb": float(r["value"][1]) / 1024**3}
                          for r in prom_query("windows_logical_disk_free_bytes", zeit)]
    # Öffentliche Targets-API (Prometheus-Doku via context7, 2026-11-29):
    # tatsächlicher Intervall-/Scrape-Stand, nicht der Sollwert einer lokalen YAML.
    status, body = http_get("http://127.0.0.1:9090/api/v1/targets?state=active")
    targets = json.loads(body)
    if status != 200 or targets["status"] != "success":
        raise ValueError("Prometheus: Targets-Antwort nicht erfolgreich")
    daten['cpu_je_tag_14d'] = _cpu_tagesreihe(zeit)
    daten["prometheus_jobs"] = [{"job": t["labels"]["job"], "lage": t["health"],
                                "intervall": t["scrapeInterval"], "scrape_s": t["lastScrapeDuration"],
                                "info": t["lastError"]} for t in targets["data"]["activeTargets"]]
    return daten


def leistung(*, zeit=None):
    if zeit is None:
        zeit = datetime.now(timezone.utc).isoformat()
    daten = {name: einzelwert(q, zeit) for name, q in LEISTUNG_QUERIES.items()}
    if daten["testlaeufe_aktiv"] is None:
        # E6/V13: count liefert ohne Testprozesse keinen Vektor. Nur ein
        # zum selben Zeitpunkt erreichbarer Windows-Exporter belegt die Null;
        # fehlender/ausgefallener Exporter bleibt die Messlücke null (§4).
        if einzelwert('min(up{job="windows"})', zeit) == 1:
            daten["testlaeufe_aktiv"] = 0.0
    for feld in ("wartende_starts", "testlaeufe_aktiv"):
        wert = daten[feld]
        if wert is not None:
            if not wert.is_integer() or wert < 0:
                raise ValueError(f"Prometheus: {feld} ist keine Anzahl")
            daten[feld] = int(wert)
    reihen = prom_query("max by (stelle) (ks_start_aeltester_wartender_sekunden)", zeit)
    aelteste = max(reihen, key=lambda r: float(r["value"][1])) if reihen else None
    daten["aeltester_wartender_s"] = None if aelteste is None else float(aelteste["value"][1])
    # E6: eine Stelle bezeichnet einen wartenden Start, keine leere Queue.
    daten["stelle"] = None if aelteste is None or daten["wartende_starts"] == 0 else aelteste["metric"]["stelle"]
    # E6/le_dienste: alle Prometheus-Jobs, daneben die zwei Health-Dienste.
    daten["ziele"] = [{"dienst": r["metric"]["job"], "oben": float(r["value"][1]) == 1}
                      for r in prom_query("min by (job) (up)", zeit)]
    daten["ziele"] += [{"dienst": d["name"], "oben": d["lage"] == "oben"}
                       for d in dienste() if d["name"] in ("Grafana", "Langfuse")]
    endmarken = prom_query("ks_tor_ende_zeitpunkt_sekunden", zeit)
    # Plan P2: die Tor-Messung liefert nicht. Eine persistierte Endmarke ist
    # kein Nachweis einer laufenden Messung; keine erfundene Frische-Grenze.
    daten["tor"] = {"liefert": False, "hinweis": (
        "Nur historische Tor-Endmarken vorhanden; keine laufende Tor-Messung belegt"
        if endmarken else "Quelle liefert dazu nichts")}
    return daten


# P6 (Audit): Arbeitsordner je Lauf `<ziel>/.cockpit_arbeit/<quelle>-<pid>-<zufall>`. Ein harter Kill (V2) laesst ihn
# liegen; der naechste Lauf raeumt nur NACHWEISLICH verwaiste Geschwister: Besitzer-PID tot UND Ordner aelter als
# VERWAIST_ALTER_S. Wert 2 x ZEITGRENZE_S = 240 s, Quelle V2 (cockpit_erzeuger.ZEITGRENZE_S) · Konsequenz: eine
# wiederverwendete PID haelt einen Rest hoechstens bis zum Alter, ein junger Ordner toter PID bleibt bis zum naechsten
# Lauf stehen; ein lebender oder fremder Lauf wird nie beruehrt (kein geteilter Ordner, keine Sperre noetig).
ARBEIT_WURZEL = ".cockpit_arbeit"
VERWAIST_ALTER_S = 240
_ARBEIT_NAME = re.compile(r"^.+-(\d+)-[A-Za-z0-9_]+$")


def _pid_lebt_windows(pid, kernel, letzter_fehler):
    """Nur ein NACHGEWIESENES Ende heisst tot: OpenProcess-Fehler 87 (ERROR_INVALID_PARAMETER, Prozess existiert nicht;
    Quelle: Win32-Doku OpenProcess) oder GetExitCodeProcess erfolgreich mit Code != 259 (STILL_ACTIVE).
    Jeder andere Zustand (Zugriff verweigert, sonstiger Fehler, GetExitCodeProcess scheitert) gilt als lebend ·
    Konsequenz: ein Rest bleibt eher liegen, als dass eine aktive Kopie geloescht wird."""
    handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return letzter_fehler() != 87
    try:
        import ctypes
        code = ctypes.c_ulong()
        if not kernel.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(code)):
            return True
        return code.value == 259
    finally:
        kernel.CloseHandle(ctypes.c_void_p(handle))


def _pid_lebt(pid):
    """Lebt der Prozess? Unbekannter Zustand zaehlt als lebend (siehe _pid_lebt_windows); sonst os.kill(pid, 0)."""
    if os.name == "nt":
        import ctypes
        kernel = ctypes.windll.kernel32
        kernel.OpenProcess.restype = ctypes.c_void_p
        return _pid_lebt_windows(pid, kernel, ctypes.GetLastError)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _verwaiste_raeumen(wurzel, jetzt=None):
    jetzt = time.time() if jetzt is None else jetzt
    for ordner in wurzel.iterdir():
        treffer = _ARBEIT_NAME.match(ordner.name)
        if not treffer or not ordner.is_dir() or _pid_lebt(int(treffer.group(1))):
            continue
        try:
            if jetzt - ordner.stat().st_mtime <= VERWAIST_ALTER_S:
                continue
            shutil.rmtree(ordner)
        except FileNotFoundError:
            continue  # ein paralleler Raeumer war schneller: Erfolgsfall, kein Fehler
        except OSError as exc:  # laut, aber ein fremder Rest bricht diesen Lauf nicht ab
            print(f"Arbeitsordner {ordner} nicht geraeumt: {exc}", file=sys.stderr)


@contextmanager
def arbeitsordner(ziel, quelle):
    """Eigener Arbeitsordner dieses Laufs; raeumt zu Beginn verwaiste Geschwister, am Ende den eigenen (Fehler laut)."""
    wurzel = Path(ziel) / ARBEIT_WURZEL
    wurzel.mkdir(parents=True, exist_ok=True)
    _verwaiste_raeumen(wurzel)
    eigen = Path(tempfile.mkdtemp(prefix=f"{quelle}-{os.getpid()}-", dir=wurzel))
    try:
        yield eigen
    finally:
        shutil.rmtree(eigen)


def graph_halt(q, root):
    """Endstatus nach graph_starter.status, ausschließlich auf eigener Kopie."""
    try:
        return graph_checkpoint_ende(q, root)
    except Exception as exc:
        # E7: Grenze zu den fremden Checkpoint-/Faden-Lesern. Auch deren
        # Laufzeit-/Formfehler betreffen nur diesen Lauf, niemals Ersatz-Erfolg.
        return "ohne_ende_ungeprueft", f"Checkpoint/Faden nicht lesbar ({type(exc).__name__}): {exc}"


def graph_checkpoint_ende(q, root):
    import cockpit_erzeuger
    import graph_starter
    db = Path(q["checkpoint_db"]) if q.get("checkpoint_db") else root / "_runtime/graph_checkpoints.sqlite"
    if not db.is_absolute():
        db = root / db
    if not db.is_file():
        return "ohne_ende_ungeprueft", "Checkpoint-Datei fehlt; Ende/Halt nicht belegbar"
    ziel = cockpit_erzeuger.ausgabeort()
    ziel.mkdir(parents=True, exist_ok=True)
    with arbeitsordner(ziel, "graph") as temp:
        kopie = Path(temp) / "checkpoint.sqlite"
        # Z5: auch SQLite-Schema-Setup des Graph-Lesers nur auf eigener Kopie.
        with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as quelle:
            with closing(sqlite3.connect(kopie)) as ausgabe:
                quelle.backup(ausgabe)
        with redirect_stdout(sys.stderr):
            gp = graph_starter._gp()
        vorher, build = gp.REPO_ROOT, gp.build_graph
        gebaut = []

        def auf_kopie(pfad):
            compiled = build(pfad)
            gebaut.append(compiled)
            return compiled

        try:
            gp.REPO_ROOT, gp.build_graph = Path(temp), auf_kopie
            with redirect_stdout(sys.stderr):
                stand = gp.checkpoint_stand(str(kopie), q["welle_id"])
                steuere = gp.faden_steuere_stand(str(kopie), q["welle_id"])
            if stand["fehler"]:
                return "ohne_ende_ungeprueft", f"Checkpoint nicht lesbar: {stand['fehler']}"
            if steuere["fehler"]:
                return "ohne_ende_ungeprueft", f"Faden nicht lesbar: {steuere['fehler']}"
            eigen = stand["vorhanden"] and graph_starter._stand_gehoert_zum_lauf(
                stand, q["started_at"], q["ende"]["finished_at"])
            rc = q["ende"]["exit_code"]
            if rc == 2:
                return ("wartet_am_halt" if eigen and steuere["next"] else "fehler",
                        "Nächster Knoten: " + ", ".join(steuere["next"]))
            # Exit 0: nur Graph-Ende, geordnetes Teil-Ende oder kein eigener
            # Checkpoint erlauben Erfolg (graph_starter.status:2904-2937).
            if not eigen or stand["ende"]:
                return "beendet", "Eigener Abschluss; Graph-Ende oder kein eigener Checkpoint"
            werte = steuere.get("werte")  # optional im Bestands-Faden
            teil = werte.get("teil") if werte else None
            if teil and teil.get("ende_vor") and list(steuere["next"]) == [teil["ende_vor"]]:
                return "beendet", f"Geordnetes Teil-Ende vor {teil['ende_vor']}"
            return "fehler", "Exit 0, aber eigener Graph-Checkpoint hat sein Ende nicht erreicht"
        finally:
            gp.REPO_ROOT, gp.build_graph = vorher, build
            for compiled in gebaut:
                compiled.checkpointer.conn.close()


def graph(*, hauptordner=None, arbeitsordner=None):
    import prozess_kennung
    import wurzeln
    orte = wurzeln.systemorte()
    main = Path(orte.hauptordner if hauptordner is None else hauptordner)
    basis = Path(orte.arbeitsordner_dach if hauptordner is None else main.parent / (main.name + ".worktrees")) if arbeitsordner is None else Path(arbeitsordner)
    # Explizite Test-/Probe-Orte begrenzen die Suche; Produktion liest beide Projekte.
    daechern = [basis]
    neues_dach = None
    if hauptordner is None and arbeitsordner is None:
        daechern.append(Path(orte.fremd_ordner) / "ks-bau")
        # Neues Dach (Ticket-Ordner und Grundkopie am neuen Ort), erst sobald es steht.
        neu = wurzeln.ticket_orte(wurzeln.CODE_ORDNERNAME, "1", orte.arbeitsordner_dach)[1]
        if neu is not None and Path(neu).parent.is_dir():
            neues_dach = Path(neu).parent
            daechern.append(neues_dach)
    # E7: Hauptordner ausdrücklich dabei, unabhängig davon, wo der Sammler läuft.
    nicht_lesbar = []

    def melden(pfad, exc):
        text = f"{pfad}: {type(exc).__name__}: {exc}"
        nicht_lesbar.append(text)
        print(f"graph ungeprüft: {text}", file=sys.stderr)

    worktrees = []
    for dach in daechern:
        try:
            worktrees.extend(sorted(p for p in dach.iterdir() if p.is_dir()))
        except OSError as exc:
            if isinstance(exc, FileNotFoundError) and neues_dach not in (None, dach):
                continue  # Altes Dach nach dem Umzug weg: der Bestand liegt unter dem neuen.
            melden(dach, exc)  # Unbekannter Bestand bleibt ausdrücklich ungeprüft.
    gruppen, anzahl = {}, 0
    for root in [main, *worktrees]:
        laufdir = root / "_runtime/graph_laeufe"
        try:
            pfade = sorted(p for p in laufdir.iterdir() if p.suffix == ".json")
        except FileNotFoundError:
            continue  # Ordner ohne jemals gestarteten Graph hat keine Quittungen.
        except OSError as exc:
            melden(laufdir, exc)
            continue
        for pfad in pfade:
            anzahl += 1
            try:
                q = json.loads(pfad.read_text(encoding="utf-8"))
                welle = q["welle_id"]
                if not isinstance(welle, str):
                    raise ValueError("welle_id ist kein Text")
                start = q["started_at"] if q["started_at"] is not None else q["angelegt_at"]
                zeit = datetime.fromisoformat(start.replace("Z", "+00:00"))
                if zeit.utcoffset() is None:
                    raise ValueError("Quittungszeit ohne Zeitzone")
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                # Keine erfundene Welle/Startzeit für unzuordenbare Dateien.
                # Diagnose bleibt im JSON und auf stderr; andere Läufe bleiben.
                melden(pfad, exc)
                continue
            # Erst nach Ordner/Welle auswählen: historische Endmarken werden
            # weder ausgewertet noch gegen den heutigen Checkpoint geprüft.
            gruppen.setdefault((str(root), welle), []).append((start, q, root, pfad))
    laeufe = []
    for (_, welle), quittungen in sorted(gruppen.items()):
        juengste = max(quittungen, key=lambda e: datetime.fromisoformat(e[0].replace("Z", "+00:00")))
        for start, q, root, pfad in quittungen:
            # §4/graph_starter: keine Prozessnummer ist noch kein laufender Prozess.
            try:
                ziel = "unknown" if q["pid"] is None else prozess_kennung._marker_target_status(
                    q["pid"], q["started_at"], tolerance_seconds=0.5)
            except (OSError, ValueError, TypeError, KeyError) as exc:
                ziel = "unknown"
                melden(root, exc)
            # 0.5 s: unverändert graph_starter._STATUS_STARTZEIT_TOLERANZ_S, E7.
            # E7: auch ältere lebende Läufe sichtbar halten, insbesondere in
            # anderen Ordnern; teurer Checkpoint-Blick nur für die jüngste.
            if q is not juengste[1] and ziel != "confirmed_same":
                continue
            if ziel == "confirmed_same":
                stand, text = "laeuft", "Prozess lebt, Startzeit passt"
            else:
                stand, text = "ohne_ende_ungeprueft", f"Keine sichere eigene Beendigung; Prozessprüfung: {ziel}"
                try:
                    ende = q.get("ende")  # optional; nur eigene run_id gilt.
                    eigen = isinstance(ende, dict) and ende.get("run_id") == q["run_id"] and bool(q["run_id"])
                    if ziel in ("dead", "unsafe") and eigen:
                        rc = ende["exit_code"]
                        if type(rc) is not int:
                            raise ValueError("Endmarke exit_code ist keine Ganzzahl")
                        stand = "beendet" if rc == 0 else "fehler"
                        text = f"Eigene Endmarke: Exit {rc}"
                        if rc in (0, 2):
                            stand, beleg = graph_halt(q, root)
                            text += "; " + beleg
                except (ValueError, TypeError, KeyError) as exc:
                    stand, text = "ohne_ende_ungeprueft", f"Quittung nicht lesbar: {exc}"
            ticket = re.fullmatch(r"ticket-(\d+)", welle)
            # §4: jüngster Start der Welle, unabhängig davon, welche ältere
            # noch lebende Quittung diese Zeile repräsentiert (auch worktreeübergreifend).
            wellenstart = max((e[0] for (_, w), es in gruppen.items() if w == welle for e in es),
                             key=lambda s: datetime.fromisoformat(s.replace("Z", "+00:00")))
            # W14 E8: feste Kennung je Lauf — run_id der Quittung, ersatzweise
            # ihr Dateiname ohne Endung; cockpit.js/Vorlage merken danach.
            kennung = q.get("run_id")
            if not isinstance(kennung, str) or not kennung:
                kennung = pfad.stem
            laeufe.append({"welle": welle, "quittungen": len(quittungen), "juengster_start": wellenstart,
                           "stand": stand, "text": f"{root}: {text}", "ticket": int(ticket[1]) if ticket else None,
                           "lauf_id": kennung})
    daten = {"worktrees": len(worktrees), "quittungen": anzahl, "laeufe": laeufe}
    if nicht_lesbar:
        # Erweiterungsfeld: unzuordenbare Dateien/Ordner sind keine erfundenen
        # Läufe. Der Konsument muss die unvollständige Bestandsaufnahme zeigen.
        daten["nicht_lesbar"] = nicht_lesbar
    return daten


# V11: 1500 Textzeichen, drei Kommentare mit je 500 Zeichen (Plan §2, BAUCH).
TEXT_ZEICHEN, KOMMENTARE, KOMMENTAR_ZEICHEN = 1500, 3, 500
# E210: 50 Tickets/Labels je Seite, Router-Vortest 2026-12-03:
# 164 Tickets = 4 Seiten, 4,7 s / 0,73 MB; wächst linear. Labels darüber: laut ungültig.
TICKET_SEITE = 50
# E8 Reißleine: 5 MB (dezimal, BAUCH), gemessen an der gekürzten Quelldatei.
TICKET_BYTES = 5_000_000
# E8/V2: Router-Vorgabe, 24 h BAUCH zwischen Vollproben; verhindert Pendeln
# bei dauernder Überlast. Erst eine gemessene kleine Vollprobe hebt sie auf.
VOLLPROBE_ABSTAND_S = 24 * 60 * 60
# W14 E13 / Hans 2026-12-27: halbe Quellgrenze (120 s); danach
# erfolgreiche eingeschränkte Ausgabe, damit Liste und Schreiben hinein passen.
TICKET_NACHLESE_S = 60
# W14 E13 Runde 2 a / Hans 2026-12-27: 15 s vor der 120-s-Quellgrenze
# ab Laufbeginn für Gliedern und Schreiben freihalten; bei langsamer Liste
# ggf. gar nicht nachlesen, trotzdem erfolgreich eingeschränkte Daten liefern.
TICKET_NACHLESE_RESERVE_S = 15


def ticket_liste(*, marke=None, kommentare=True):
    if marke is None:
        query = '''query($owner: String!, $repo: String!, $endCursor: String) {
          repository(owner: $owner, name: $repo) {
            issues(first: TICKET_SEITE, states: OPEN, after: $endCursor) {
              totalCount pageInfo { hasNextPage endCursor }
              nodes { number title updatedAt url body
                labels(first: TICKET_SEITE) { totalCount nodes { name } }
                KOMMENTAR_FELDER
              }
            }
          }
        }'''.replace('TICKET_SEITE', str(TICKET_SEITE)).replace('KOMMENTAR_FELDER',
                f'comments(last: {KOMMENTARE}) {{ totalCount nodes {{ id createdAt body author {{ login }} }} }}'
                if kommentare else '')
        roh = aufruf(['gh', 'api', 'graphql', '--paginate', '--slurp',
                      '-F', 'owner={owner}', '-F', 'repo={repo}', '-f', 'query=' + query])
        seiten = json.loads(roh)
        if not isinstance(seiten, list) or not seiten:
            raise ValueError('E210: GraphQL-Seiten fehlen')
        liste, nummern, gesamt = [], set(), None
        for i, seite in enumerate(seiten):
            if seite.get('errors'):
                raise ValueError('E210: GraphQL-Fehler: ' + str(seite['errors']))
            verbindung = seite['data']['repository']['issues']
            if gesamt is None:
                gesamt = verbindung['totalCount']
            if verbindung['totalCount'] != gesamt:
                raise ValueError('E210: Ticket-Gesamtzahl während Abruf geändert')
            if gesamt >= TICKET_LIMIT:
                raise ValueError('V17: Ticket-Limit erreicht')
            info = verbindung['pageInfo']
            if info['hasNextPage'] != (i < len(seiten) - 1) or (info['hasNextPage'] and not info['endCursor']):
                raise ValueError('E210: unvollständige Ticket-Seiten')
            for t in verbindung['nodes']:
                if t is None or t['number'] in nummern:
                    raise ValueError('E210: Ticket fehlt oder doppelt')
                nummern.add(t['number'])
                labels = t['labels']
                if labels['totalCount'] > TICKET_SEITE or len(labels['nodes']) != labels['totalCount']:
                    raise ValueError(f"E210: Labels von #{t['number']} unvollständig (Grenze {TICKET_SEITE})")
                t = dict(t, labels=labels['nodes'])
                if kommentare:
                    connection = t['comments']
                    if len(connection['nodes']) != min(KOMMENTARE, connection['totalCount']):
                        raise ValueError(f"E210: Kommentare von #{t['number']} unvollständig")
                    t['comments'] = connection['nodes']
                liste.append(t)
        if len(liste) != gesamt:
            raise ValueError('E210: Ticket fehlt; Gesamtzahl stimmt nicht')
        return liste, len(roh.encode('utf-8'))
    felder = "number,title,labels,updatedAt,url,body"
    if kommentare:
        felder += ",comments"
    args = ["gh", "issue", "list", "--state", "open", "--limit", str(TICKET_LIMIT), "--json",
            felder if marke is None else ("number,title,createdAt,url" if marke == "idee" else "number")]
    if marke is not None:
        args += ["--label", marke]
    roh = aufruf(args)
    liste = json.loads(roh)
    if not isinstance(liste, list) or len(liste) >= TICKET_LIMIT:
        raise ValueError("V17: ungültige Liste oder Ticket-Limit erreicht")
    return liste, len(roh.encode("utf-8"))


def ticket_metadaten():
    """E8-Reißleine: alle Metadaten per REST-GET, ohne Kommentar-Inhalte.

    So bleibt es auch eingeschränkt bei genau einem gh-Listen-Aufruf (V11).
    100 ist die externe REST-Seitengröße, keine Gesamtkappe; --paginate liest
    alle Seiten. V17 wird auf die Gesamtzahl echter Issues angewendet.
    REST liefert auch PRs: dokumentiertes pull_request-Feld ausschließen.
    """
    roh = aufruf(["gh", "api", "--method", "GET", "--paginate", "--slurp",
                 "repos/{owner}/{repo}/issues?state=open&per_page=100"])
    seiten = json.loads(roh)
    liste = [{"number": t["number"], "title": t["title"], "labels": t["labels"],
              "updatedAt": t["updated_at"], "url": t["html_url"], "body": t["body"]}
             for seite in seiten for t in seite if "pull_request" not in t]
    if len(liste) >= TICKET_LIMIT:
        raise ValueError("V17: Ticket-Limit erreicht (REST-Metadaten)")
    return liste, len(roh.encode("utf-8"))


def markdown_leser():
    """Leser für `_ticket_bloecke()`; auch die Quelle `leitstand` (W18 E4) nutzt ihn."""
    # Pflicht-Abhängigkeit: ein Importfehler ist ein Quellfehler, kein Rohtext-Notweg.
    from markdown_it import MarkdownIt
    markdown = MarkdownIt("commonmark", {"html": False}).enable("table")
    # Auch gesperrte Link-Schemata nur in Beschriftung/Adresse zerlegen.
    # Es entsteht ausschließlich Text, niemals href/src oder gerendertes HTML.
    markdown.validateLink = lambda _adresse: True
    return markdown


def _ticket_bloecke(text, markdown):
    """W14 E11: Token werden zu Textdaten, niemals zu HTML.

    Die Anzeige kennt nur diese feste Block-/Teilemenge. Code bleibt wörtlich;
    auch ungeschlossene Markdown-Marken verschwinden nur aus der Anzeige.
    """
    def teile(kinder):
        aus, fett, links = [], 0, []
        kinder = kinder or []
        # E11d R2: nur die Eigenschaft des folgenden Wortrests merken, nie
        # wachsende Suffixe kopieren. Jeder Token-/Textbuchstabe wird einmal
        # rückwärts gelesen, auch bei a*b*... ohne Leerzeichen.
        nachlauf, muster = [False] * len(kinder), False
        for i in range(len(kinder) - 1, -1, -1):
            token = kinder[i]
            nachlauf[i] = muster
            if token.type in ("softbreak", "hardbreak"):
                muster = False
            else:
                for zeichen in reversed(token.markup + token.content):
                    if zeichen.isspace():
                        muster = False
                    elif zeichen in "/*":
                        muster = True
        letztes_zeichen = ""
        for i, token in enumerate(kinder):
            vorher = len(aus)
            if token.type in ("text", "text_special"):
                # Nur ungeschlossene Marken am Wortanfang bereinigen; vor
                # öffnenden Anführungszeichen/Klammern ebenfalls. Dateimuster
                # und Adressen behalten Slash/Sterne (auch über Token-Grenzen).
                davor = "x" if letztes_zeichen and not letztes_zeichen.isspace() else ""
                textteil = davor + token.content

                def marke_entfernen(treffer):
                    wort = treffer.group("wort")
                    fortgesetzt = treffer.end() == len(textteil) and nachlauf[i]
                    if ("/" in wort or "*" in wort or fortgesetzt
                            or not re.match(r'''[„“"'‚‘«»‹›(\[{]*[^\W_]''', wort)):
                        return treffer.group()
                    return wort

                inhalt = re.sub(r"(?<!\S)(?:#{2,}|\*{2,})(?P<wort>[^\s#*][^\s]*)",
                                marke_entfernen, textteil)[len(davor):]
                aus.append({"art": "fett" if fett else "text", "text": inhalt})
            elif token.type == "code_inline":
                aus.append({"art": "code", "text": token.content})
            elif token.type in ("softbreak", "hardbreak"):
                aus.append({"art": "text", "text": "\n"})
            elif token.type == "strong_open":
                fett += 1
            elif token.type == "strong_close":
                fett -= 1
            elif token.type == "link_open":
                links.append(token.attrGet("href"))
            elif token.type == "link_close":
                aus.append({"art": "text", "text": f" ({links.pop()})"})
            elif token.type == "image":
                aus.extend(teile(token.children))
                aus.append({"art": "text", "text": f" ({token.attrGet('src')})"})
            for teil in aus[vorher:]:
                if teil["text"]:
                    letztes_zeichen = teil["text"][-1]
        return aus

    bloecke, listen, zitate, titel, zeile = [], [], 0, False, None

    def block_anhaengen(art, inhalt):
        # Die erste Ausgabe verbraucht die Punktnummer, auch Titel/Code.
        block = {"art": art, "teile": inhalt}
        if listen and listen[-1]["anfang"]:
            if listen[-1]["art"] == "nummer":
                block["nummer"] = listen[-1]["nummer"]
            # Aufzählungen behalten ihren Punkt bis zum ersten Textabsatz;
            # Titel, Code und Tabellen davor verschlucken das Zeichen nicht.
            if listen[-1]["art"] == "nummer" or art == "punkt":
                listen[-1]["anfang"] = False
        bloecke.append(block)

    for token in markdown.parse(text):
        art = token.type
        if art in ("bullet_list_open", "ordered_list_open"):
            listen.append({"art": "punkt" if art == "bullet_list_open" else "nummer",
                           "anfang": False, "nummer": None})
        elif art in ("bullet_list_close", "ordered_list_close"):
            listen.pop()
        elif art == "list_item_open":
            # markdown-it bewahrt die Originalzahl am einzelnen Punkt, auch
            # bei Start != 1 und verschachtelten/unterbrochenen Listen.
            listen[-1]["anfang"] = True
            listen[-1]["nummer"] = int(token.info) if listen[-1]["art"] == "nummer" else None
        elif art == "blockquote_open":
            zitate += 1
        elif art == "blockquote_close":
            zitate -= 1
        elif art in ("heading_open", "heading_close"):
            titel = art == "heading_open"
        elif art == "tr_open":
            zeile = []
            zellen = 0
        elif art in ("th_open", "td_open"):
            # Leere Zellen haben keine Teile, zählen aber als eigene Spalte.
            if zellen:
                zeile.append({"art": "text", "text": " | "})
            zellen += 1
        elif art == "tr_close":
            block_anhaengen("tabellenzeile", zeile)
            zeile = None
        elif art in ("fence", "code_block"):
            block_anhaengen("code", [{"art": "code", "text": token.content}])
        elif art == "inline":
            inhalt = teile(token.children)
            if zeile is not None:
                zeile.extend(inhalt)
            else:
                # Nur der erste Absatz ist ein Listenpunkt. Folge-Absätze
                # bekommen kein eigenes Zeichen und insbesondere keine Zahl.
                punkt = listen[-1] if listen and listen[-1]["anfang"] else None
                blockart = "titel" if titel else punkt["art"] if punkt else "zitat" if zitate else "absatz"
                block_anhaengen(blockart, inhalt)
    return bloecke


def tickets(*, uhr=time.monotonic, epoch=time.time, vollprobe=False):
    start = uhr()
    import cockpit_erzeuger
    markdown = markdown_leser()
    # E210: regulär GraphQL-Seiten; E8 eingeschränkt: REST-Metadaten und aktive Kommentare einzeln.
    messpfad = cockpit_erzeuger.ausgabeort() / "tickets_messung.json"
    eingeschraenkt = False
    reissleine_bisher = False
    jetzt = epoch()
    letzte_vollprobe = jetzt
    if messpfad.exists():
        messung = cockpit_erzeuger.ticket_messung_lesen(messpfad)
        eingeschraenkt = messung["reissleine"]
        reissleine_bisher = eingeschraenkt
        # Alter Timeout-Merkzettel ohne Zeit: ab jetzt messen, nicht raten.
        if "vollprobe_um" in messung:
            letzte_vollprobe = messung["vollprobe_um"]
            if type(letzte_vollprobe) not in (int, float) or not math.isfinite(letzte_vollprobe):
                raise ValueError("E8: ungültige Vollproben-Zeit")
        if eingeschraenkt:
            cockpit_erzeuger.json_schreiben(messpfad, {
                **messung, "vollprobe_um": letzte_vollprobe})
            if jetzt - letzte_vollprobe >= VOLLPROBE_ABSTAND_S:
                eingeschraenkt = False
            elif vollprobe:
                print("E8: Vollprobe vor Ablauf von 24 h nicht erneut erlaubt", file=sys.stderr)
    if not eingeschraenkt:
        letzte_vollprobe = jetzt
        # Vor dem Abruf sichern: auch Fehler/äußerer V2-Abbruch darf nicht
        # sofort eine weitere schwere Vollprobe auslösen.
        cockpit_erzeuger.json_schreiben(messpfad, {
            "reissleine": reissleine_bisher, "vollprobe_um": letzte_vollprobe})
    liste, groesse = ticket_metadaten() if eingeschraenkt else ticket_liste()
    if eingeschraenkt:
        print("E8 Reißleine: Kommentare nur für wartet-auf-hans, halte-offen, laeuft", file=sys.stderr)
    zaehlung, zuletzt, nachlesen = Counter(), [], 0
    nicht_nachgelesen = 0
    nachlese_abgelaufen = False
    # Gleiche Textsortierung wie ti_zuletzt; Gleichstände an Platz fünf einschließen.
    zeiten = sorted((t["updatedAt"] for t in liste), reverse=True)
    fenster_ab = zeiten[min(5, len(zeiten)) - 1] if zeiten else None
    nachlese_start = uhr()
    nachlese_ende = min(nachlese_start + TICKET_NACHLESE_S,
                       start + ZEITGRENZE_S - TICKET_NACHLESE_RESERVE_S)
    for t in sorted(liste, key=lambda t: t["updatedAt"], reverse=True):
        marken = [m["name"] for m in t["labels"]]
        zaehlung.update(marken)
        ausgelassen = eingeschraenkt and not {"wartet-auf-hans", "halte-offen", "laeuft"}.intersection(marken)
        kommentare = [] if eingeschraenkt else t["comments"]
        if eingeschraenkt and not ausgelassen:
            # E13: neueste aktive Tickets zuerst; ein gemeinsames Nachlesebudget,
            # auch der laufende Abruf endet vor Budget und Quellreserve.
            args = ["gh", "issue", "view", str(t["number"]), "--json", "number,comments"]
            rest = nachlese_ende - uhr()
            if rest <= 0:
                nachlese_abgelaufen = True
            if not nachlese_abgelaufen:
                try:
                    roh = aufruf(args, timeout=rest)
                except subprocess.TimeoutExpired:
                    nachlese_abgelaufen = True
                else:
                    ansicht = json.loads(roh)
                    if ansicht["number"] != t["number"] or not isinstance(ansicht["comments"], list):
                        raise ValueError("E8: aktive Ansicht liefert anderes Ticket/keine Kommentarliste")
                    kommentare = ansicht["comments"]
                    nachlesen += 1
            if nachlese_abgelaufen:
                ausgelassen = True
                nicht_nachgelesen += 1
        zuletzt.append({"nr": t["number"], "titel": t["title"], "marken": marken,
            # GitHub REST erlaubt body:null (leerer Issue-Text).
            "zuletzt_aktiv": t["updatedAt"], "url": t["url"], "text": ("" if t["body"] is None else t["body"])[:TEXT_ZEICHEN],
            "kommentare": [{"id": k["id"], "zeit": k["createdAt"],
                # GitHub: gelöschter Account hat author=null, als solcher sichtbar.
                "autor": "[gelöscht]" if k["author"] is None else k["author"]["login"],
                "text": k["body"][:KOMMENTAR_ZEICHEN]}
                for k in sorted(kommentare, key=lambda k: k["createdAt"], reverse=True)[:KOMMENTARE]]})
        if fenster_ab is not None and t["updatedAt"] >= fenster_ab:
            eintrag = zuletzt[-1]
            eintrag["text_bloecke"] = _ticket_bloecke(eintrag["text"], markdown)
            eintrag["text_gekuerzt"] = len(t["body"] or "") > TEXT_ZEICHEN
            rohe_kommentare = {k["id"]: k for k in kommentare}
            for kommentar in eintrag["kommentare"]:
                kommentar["text_bloecke"] = _ticket_bloecke(kommentar["text"], markdown)
                kommentar["text_gekuerzt"] = len(rohe_kommentare[kommentar["id"]]["body"]) > KOMMENTAR_ZEICHEN
        if ausgelassen:
            # Erweiterungsfeld: bleibt in der gespeicherten Quelldatei sichtbar,
            # anders als stderr. [] heißt hier ausdrücklich nicht „keine“.
            zuletzt[-1]["kommentare_hinweis"] = "E8 Reißleine: Kommentare nicht abgefragt"
    daten = {"offen": len(liste), "wartend": zaehlung["wartet-auf-hans"], "laeuft": zaehlung["laeuft"],
             "geparkt": zaehlung["geparkt"], "zuletzt": zuletzt, "marken_zaehlung": dict(zaehlung)}
    from cockpit_kurz import anreichern
    anreichern("tickets", daten)
    if eingeschraenkt:
        daten["kommentare_eingeschraenkt"] = True
        daten["kommentare_nicht_nachgelesen"] = nicht_nachgelesen
    datei_bytes = len((json.dumps(daten, ensure_ascii=False) + "\n").encode("utf-8"))
    dauer = uhr() - start
    # E8/V2: nur eine gemessene Vollprobe unter BEIDEN Grenzen setzt zurück.
    reissleine = eingeschraenkt or dauer >= ZEITGRENZE_S or datei_bytes >= TICKET_BYTES
    if reissleine and not eingeschraenkt:
        print("E8 Reißleine gemessen: nur aktive Kommentare; nächste Vollprobe nach 24 h", file=sys.stderr)
    cockpit_erzeuger.json_schreiben(messpfad, {"reissleine": reissleine,
        "vollprobe_um": letzte_vollprobe,
        "liste_bytes": groesse, "datei_bytes": datei_bytes,
        "dauer_s": dauer, "nachlesen": nachlesen, "nicht_nachgelesen": nicht_nachgelesen,
        "nachlese_s": uhr() - nachlese_start})
    print(json.dumps({"messung": "P-Ticketlast/V20", "liste_bytes": groesse,
        "datei_bytes": datei_bytes, "dauer_s": dauer,
        "nachlesen": nachlesen, "nicht_nachgelesen": nicht_nachgelesen,
        "nachlese_s": uhr() - nachlese_start}), file=sys.stderr)
    return daten


def worker_faelle():
    import ablage_zustand
    import worker_ablage
    if not Path(ablage_zustand.pfad("worker.sqlite")).exists():
        return None  # §4: keine Ablage ist keine gemessene Null.
    return worker_ablage.lage_lesen()["faelle"]  # SQLite mode=ro, keine neue Ablage.


def vergessen(*, jetzt=None, wiedervorlagen_datei=None):
    if jetzt is None:
        jetzt = datetime.now(timezone.utc)
    faelle = worker_faelle()
    parks, _ = ticket_liste(marke="geparkt")
    # E8/§5: #2618 benennt selbst `gh issue list --label idee --state open`.
    ideen, _ = ticket_liste(marke="idee")
    ideen_zeilen = [{"nr": e["number"], "titel": e["title"], "angelegt": e["createdAt"],
                     "alter_tage": max(0, (jetzt - datetime.fromisoformat(e["createdAt"].replace("Z", "+00:00"))).days),
                     "url": e["url"]} for e in ideen]
    hinweise = ["Worker-Vorschläge: offene Fälle der Routine vorschlaege",
                "Alte Handgriffe: keine abgenommene Alters-Schwelle; Zahl nicht definiert",
                "Offene Ideen: Marke idee, Liste der Sammelstelle #2618"]
    if faelle is None:
        hinweise.append("Worker-Ablage fehlt: keine Fallzahlen verfügbar")
    try:
        if wiedervorlagen_datei is None:
            faellige_wiedervorlagen = wiedervorlagen()["faellig"]
        else:
            # V2/V3: Sammler übergibt den abgeschlossenen Lauf dieser Quelle.
            # Keine zweite 120-s-Abfrage innerhalb eines 120-s-Quellprozesses.
            h = json.loads(Path(wiedervorlagen_datei).read_text(encoding="utf-8"))
            if h["quelle"] != "wiedervorlagen" or h["schema"] != 1:
                raise ValueError("Unpassende Wiedervorlagen-Hülle")
            if h["zustand"] != "ok":
                raise ValueError(h["fehler"]["text"])
            faellige_wiedervorlagen = h["daten"]["faellig"]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, wurzeln.WurzelFehler) as exc:
        # §4: nur der nullable Einzelwert dieser externen Quelle fehlt.
        # Wurzel: ihre Abfrage darf unabhängige Vergessen-Zähler nicht ausfällen.
        faellige_wiedervorlagen = None
        hinweise.append(f"Quelle Wiedervorlagen ausgefallen: {exc}")
    daten = {"worker_vorschlaege": None if faelle is None else sum(f["routine"] == "vorschlaege" for f in faelle),
            "faellige_wiedervorlagen": faellige_wiedervorlagen, "geparkte_tickets": len(parks),
            "aufraeum_faelle": None if faelle is None else sum(f["routine"] == "aufraeumen" for f in faelle),
            # §4: dafür kein belegter Zähler in Worker-Ablage; nicht 0 erfinden.
            "alte_handgriffe": None, "ideen_offen": len(ideen),
            "ideen": ideen_zeilen,
            "aelteste_idee_tage": max((e["alter_tage"] for e in ideen_zeilen), default=None),
            "hinweise": hinweise}
    from cockpit_kurz import anreichern
    anreichern("vergessen", daten)
    return daten


def modell_tabellen(text):
    import modellkarte
    zeilen = text.splitlines()
    try:
        a = modellkarte._parse_tabelle(zeilen, modellkarte._finde_header(zeilen, "basismodell", "hersteller"))
        b = modellkarte._parse_tabelle(zeilen, modellkarte._finde_header(zeilen, "cli", "model"))
    except modellkarte.ModellkarteError as exc:
        raise ValueError(f"Modell-Referenz ungueltig: {exc}") from exc
    if not a or not b:
        raise ValueError("Modell-Referenz: leere Tabelle A/B")
    return a, b


def modell_kandidaten():
    # E9/V2: Import und Kandidatensuche leben im isolierten Quellprozess.
    # Z5: Registry-Cache ausschalten; Rotation nur als Kopie im V9-Ausgabeort,
    # denn lies_sperren kann alte Achsen beim Lesen migrieren (Bestand :287-290).
    import cockpit_erzeuger
    import modellkarte
    vorher = os.environ.get("KS_MODELLE_OHNE_ABLAGE")
    os.environ["KS_MODELLE_OHNE_ABLAGE"] = "1"
    try:
        import eskalation
        import model_registry
        import pruefer_rotation
        ziel = cockpit_erzeuger.ausgabeort()
        ziel.mkdir(parents=True, exist_ok=True)
        with arbeitsordner(ziel, "rotation") as temp:
            kopie = Path(temp) / "rotation.json"
            original = Path(pruefer_rotation.speicher_pfad())
            if original.exists():
                kopie.write_bytes(original.read_bytes())
            meldungen = []

            def melden(text):
                meldungen.append(text)
                print(text, file=sys.stderr)

            # Fremd-Importe dürfen stdout nicht mit Log-Zeilen statt JSON füllen.
            with redirect_stdout(sys.stderr):
                # Derselbe echte Pool für beide Rollen; Registry-Meldungen über
                # ihre öffentliche Melder-Naht mitlesen, damit ein Bestands-
                # Rückfall nicht unbemerkt zu scheinbar gültigen Zahlen wird.
                pool = model_registry.alle_kandidaten(melder=melden)

                def kandidat_ohne_lesen(rolle):
                    # E3: Bestandszählung, kein Start -> Kontingent-Stand nicht
                    # lesen (`kontingent=False`).
                    return eskalation.kandidaten(
                        rolle, kandidaten_fn=lambda: pool, melder=melden,
                        rotation_pfad=str(kopie), kontingent=False)

                bauer = kandidat_ohne_lesen("bauer")
                pruefer = kandidat_ohne_lesen("pruefer")
            if any("AUSFALL" in m or "FEHLER" in m for m in meldungen):
                raise ValueError("Modelle: Kandidaten-Suche meldet Ausfall; keine Ersatzliste")
            return bauer, pruefer
    except modellkarte.ModellkarteError as exc:
        raise ValueError(f"Modell-Referenz ungueltig: {exc}") from exc
    finally:
        if vorher is None:
            os.environ.pop("KS_MODELLE_OHNE_ABLAGE")
        else:
            os.environ["KS_MODELLE_OHNE_ABLAGE"] = vorher


def modelle():
    a, b = modell_tabellen((ROOT / "docs/referenz/REFERENZ_Modell-Kategorien-v0.md").read_text(encoding="utf-8"))
    bauer, pruefer = modell_kandidaten()
    freigegeben = [r for r in a if r["freigabe"] not in ("", "—")]
    return {"basismodelle": len(a), "abrufnamen": len(b),
        "mit_freigabe": len(freigegeben),
        "bauer_kandidaten": len(bauer), "pruefer_kandidaten": len(pruefer),
        "matrix": [{"modell": r["basismodell"], "hersteller": r["hersteller"], "staerke": r["stärke"],
                    "rollen": [rolle.strip() for rolle in r["freigabe"].split(",")]} for r in freigegeben],
        "je_programm": dict(Counter(r["cli"] for r in b)), "je_zugang": dict(Counter(r["abo"] for r in b))}


def hook_kopf(pfad):
    """E9: dokumentierter Zweck aus dem Kopf der referenzierten Hülle."""
    text = pfad.read_text(encoding="utf-8")
    if pfad.suffix == ".py":
        doc = ast.get_docstring(ast.parse(text))
        if doc:
            return doc.strip()
    kommentare = []
    for zeile in text.splitlines():
        if zeile.startswith("#!") or not zeile.strip():
            continue
        if not zeile.lstrip().startswith("#"):
            break
        kommentare.append(zeile.lstrip().lstrip("#").strip())
    return " ".join(kommentare).strip()


def katalog_zwecke(katalog):
    """Zweck gehört seinem Abschnitt, nie allen Namen eines ganzen Blatts."""
    index = katalog.read_text(encoding="utf-8")
    namen_re = re.compile(r"`(?:scripts/)?([\w-]+\.py)(?:\s[^`]*)?`")
    blaetter, eigentuemer = [(katalog, [])], []
    for zeile in index.splitlines():
        if zeile.startswith("#"):
            eigentuemer = namen_re.findall(zeile)
        verweis = re.fullmatch(r"Text: `(docs/tech/scripts/[^`]+\.md)`", zeile)
        if verweis:
            blaetter.append((ROOT / verweis[1], eigentuemer))
    # E9: Der Index ist kein vollständiges Verzeichnis der Katalog-Blätter.
    verlinkt = {blatt for blatt, _ in blaetter}
    blaetter.extend((blatt, []) for blatt in sorted((katalog.parent / "scripts").glob("*.md"))
                    if blatt not in verlinkt)
    gefunden = {}

    def merken(namen, zweck, rang):
        for name in namen:
            if name not in gefunden or rang > gefunden[name][0]:
                gefunden[name] = (rang, zweck)

    for blatt, namen in blaetter:
        zeilen = blatt.read_text(encoding="utf-8").splitlines()
        if not zeilen:
            raise ValueError(f"Skriptkatalog: leeres Blatt {blatt}")
        # Die eigene Einzel-Fundstelle im Index ist maßgeblicher als eine
        # Teilfunktion in einem fremden Blatt (z.B. ticket_sitzung/Lande-Messung).
        abschnitte = [(0, namen, 5 if len(namen) == 1 else 2)]
        for nummer, zeile in enumerate(zeilen):
            header = re.match(r"^(#{1,6})\s+(.+)$", zeile)
            if header:
                tiefe, titel = len(header[1]), header[2]
                while abschnitte[-1][0] >= tiefe:
                    abschnitte.pop()
                eigene = namen_re.findall(titel)
                eltern = abschnitte[-1]
                rang = (6 if set(eigene).intersection(namen) else 3) if eigene else eltern[2]
                abschnitte.append((tiefe, eigene if eigene else eltern[1], rang))
                if len(namen) == 1 and not eigene and blatt != katalog:
                    merken(namen, titel, 1)
                if tiefe >= 2 and re.match(r"^Zweck\b", titel):
                    # E9: erster Textabsatz unter „Zweck …“, keine Befehle,
                    # Folgeabschnitte oder beiläufig darin erwähnte Skripte.
                    absatz = []
                    for folge in zeilen[nummer + 1:]:
                        if not folge.strip():
                            if absatz:
                                break
                            continue
                        if folge.startswith(("#", "```", "- ")):
                            break
                        absatz.append(folge.strip())
                    if absatz:
                        merken(abschnitte[-1][1], " ".join(absatz), abschnitte[-1][2])
            zweck = re.match(r"^\s*- \*\*Zweck:\*\*\s*(.+)$", zeile)
            if zweck:
                _, zugehoerig, rang = abschnitte[-1]
                merken(zugehoerig, zweck[1], rang)
            eintrag = re.match(r"^- `(?:python )?scripts/([\w-]+\.py)[^`]*`: (.+)$", zeile)
            if eintrag:
                merken([eintrag[1]], eintrag[2], 4 if blatt != katalog else 1)
    return {name: eintrag[1] for name, eintrag in gefunden.items()}


def hooks_skripte():
    einstellungen = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
    hooks = []
    for ereignis, gruppen in einstellungen["hooks"].items():
        for gruppe in gruppen:
            for hook in gruppe["hooks"]:
                befehl = hook["command"]
                pfade = re.findall(r"scripts/hooks/([\w.-]+)", befehl)
                for pfad in pfade:
                    if not (ROOT / "scripts/hooks" / pfad).is_file():
                        raise ValueError(f"Hook-Hülle fehlt: {pfad}")
                # statusMessage ist Lauf-Wartetext, keine Zweck-Dokumentation.
                koepfe = [hook_kopf(ROOT / "scripts/hooks" / p) for p in pfade]
                zweck = " · ".join(k for k in koepfe if k)
                hooks.append({"ereignis": ereignis, "ausloeser": gruppe.get("matcher", "(alle)"),
                              "huelle": befehl, "zweck": zweck if zweck else "Zweck nicht dokumentiert"})
    # Gefrorener Index verweist auf die Katalog-Blätter; pro dokumentiertem
    # Python-Skript genau ein Eintrag, nicht eine Überschrift als „Skript“ zählen.
    gefunden = katalog_zwecke(ROOT / "docs/tech/SCRIPTS.md")
    skripte = []
    for pfad in sorted((ROOT / "scripts").glob("*.py")):
        eintrag = {"name": pfad.name, "zweck": gefunden[pfad.name] if pfad.name in gefunden else "Zweck nicht dokumentiert"}
        skripte.append(eintrag)
    python_dateien = len(skripte)
    enthalten = {e["name"] for e in skripte}
    skripte.extend({"name": name, "zweck": gefunden[name]} for name in sorted(gefunden) if name not in enthalten)
    if not skripte:
        raise ValueError("Skriptkatalog: keine Abschnitte gefunden")
    daten = {"hook_eintraege": len(hooks), "huellen": len(list((ROOT / "scripts/hooks").glob("*.sh"))),
            "python_dateien": python_dateien,
            "hook_dateien": sum(p.is_file() for p in (ROOT / "scripts/hooks").iterdir()),
            "eintraege_gesamt": len(skripte),
            "hooks": hooks, "skripte_gesamt": len(skripte), "skripte": skripte}
    from cockpit_kurz import anreichern
    anreichern("hooks_skripte", daten)
    return daten


# E18 (Plan Abschnitt 6, Zeile E18): Herzschlag-Kachel, reine Lesung ohne Schreibaufruf.
# Wert: 24 h · Quelle: Wert übernommen aus scripts/herzschlag.py KEINE_SITZUNG_FENSTER_S, Bedeutung
# neu (Zählung je ergebnis und Fenster der Stichprobe; Set-Wahl) · Folge: eine spätere Änderung dort
# verschiebt die Kachel nicht.
ZAEHL_FENSTER_S = 24 * 3600
# Wert: 60 s · Quelle: Router-Entscheid W9.13, Stempel-Takt 10 s
# (herzschlag_dauer.STEMPEL_TAKT_S) plus Abfragepause · Folge: nach 1 min veraltet.
DAUER_STEMPEL_FRISCH_S = 60
# Wert: 3 h (⚠ BAUCH, Set-Wahl, rückholbar) · Quelle: Plan E18 „Konstanten“ · Folge: ein Zustellfehler
# färbt die Empfangszeile höchstens 3 h rot, die 24-h-Zählung zeigt ihn weiter.
FEHLER_FENSTER_S = 3 * 3600
# Wert: 5 jüngste gesendet-Zeilen (Router-Entscheid) · Folge: der Empfang ist eine Stichprobe.
STICHPROBE_K = 5
# Wert: 1000 Zeilen (⚠ BAUCH, R10-Messung 2026-12-08: 24 h = 256 Zeilen, rund 3,9-faches Polster) und
# 8 s (⚠ BAUCH, gut das Neunfache des Höchstwerts 0,85 s) · Folge: Worst Case 60 s + 8 s unter V2.
EMPFANG_LIMIT = 1000
EMPFANG_SEKUNDEN = 8
KOMMENTAR_URL = "https://github.com/Hans-Henschel/kalter-stern/issues/{ticket}#issuecomment-{kommentar_id}"
ZAEHL_ERGEBNISSE = ("gesendet", "eigen", "gefiltert", "keine_sitzung", "unzugestellt", "fehler", "abgelegt")
ZUSTELLFEHLER = ("fehler", "unzugestellt")


def _zahl_oder_none(wert):
    return float(wert) if isinstance(wert, (int, float)) and not isinstance(wert, bool) else None


def _iso(sekunden):
    return datetime.fromtimestamp(sekunden, timezone.utc).isoformat()


def herzschlag_protokoll_lesen(pfad, jetzt_s, endzeile_s):
    """Tolerante Zeilenlesung (R12 Punkt 1): (Objekt-Zeilen, unlesbar, Endzeile-unvollständig-seit_s).

    Eine mit \\n abgeschlossene, ungültige Zeile wird gezählt und übersprungen; eine letzte Zeile ohne
    \\n gilt als in Schreibung (still), solange die Datei jünger als `endzeile_s` ist.
    """
    teile = pfad.read_bytes().decode("utf-8", errors="replace").split("\n")
    rest = teile.pop()
    zeilen, unlesbar = [], 0
    for roh in teile:
        if not roh.strip():
            continue
        try:
            daten = json.loads(roh)
        except ValueError:
            unlesbar += 1
            continue
        if not isinstance(daten, dict):
            unlesbar += 1
        else:
            zeilen.append(daten)
    seit = None
    if rest.strip():
        alter = jetzt_s - pfad.stat().st_mtime
        if alter > endzeile_s:
            seit = alter
    return zeilen, unlesbar, seit


def _herzschlag_dauer(jetzt_s):
    import ablage_zustand as az
    from herzschlag_dauer import STEMPEL_NAME

    daten = {"status": "unlesbar", "alter_s": None, "pid": None, "letzter_kommentar_id": None}
    try:
        Path(az.pfad(STEMPEL_NAME)).stat()
    except FileNotFoundError:
        return {**daten, "status": "fehlt"}
    except OSError:
        return daten
    stempel = az.lies(STEMPEL_NAME)
    zeit = _herzschlag_zeit(stempel.get("zeit"))
    pid = stempel.get("pid")
    kommentar = stempel.get("letzter_kommentar_id")
    if zeit is None or type(pid) is not int or (kommentar is not None and type(kommentar) is not int):
        return daten
    alter = jetzt_s - zeit
    return {"status": "online" if alter <= DAUER_STEMPEL_FRISCH_S else "veraltet",
            "alter_s": alter, "pid": pid, "letzter_kommentar_id": kommentar}


def _herzschlag_empfang_lesen(hz):
    """Eine lesende Abfrage des Postfachs; (Nachrichten, None) oder ([], Grund)."""
    befehl = [*hz._orca_weg(), "orchestration", "inbox", "--limit", str(EMPFANG_LIMIT), "--full", "--json"]
    try:
        p = hz._lauf(befehl, EMPFANG_SEKUNDEN, "orca orchestration inbox")
    except hz.HerzschlagFehler as exc:
        return [], str(exc)
    try:
        roh = json.loads(p.stdout)
        if roh.get("ok") is False:
            raise ValueError("ok=false")
        nachrichten = roh["result"]["messages"]
        if not isinstance(nachrichten, list) or not all(isinstance(n, dict) for n in nachrichten):
            raise TypeError("keine Nachrichtenliste")
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return [], "orca orchestration inbox: Ausgabe unlesbar (%s)" % exc
    return nachrichten, None


def _herzschlag_zeit(text):
    """ISO-Text -> Sekunden (ohne Zone gilt UTC); None, wenn unlesbar (keine Zuordnung)."""
    try:
        zeit = datetime.fromisoformat(text.strip().replace("Z", "+00:00"))
    except (ValueError, AttributeError, TypeError):
        return None
    return (zeit if zeit.tzinfo else zeit.replace(tzinfo=timezone.utc)).timestamp()


def herzschlag_empfang_bewerten(zeile, nachrichten, jetzt_s, offen_s):
    """Eine Stichproben-Zeile gegen das Postfach: Art in angekommen/offen_alt/offen_jung/lauf/fehlt.

    Drei Bedingungen (R14): URL streng gleich (erste body-Zeile ENDET damit), to_handle = Sitzung der
    Protokollzeile, created_at nicht vor `empfangen` (auf Sekunden abgerundet).
    """
    url = KOMMENTAR_URL.format(ticket=zeile.get("ticket"), kommentar_id=zeile.get("kommentar_id"))
    ende = " - " + url
    sitzung, empfangen = zeile.get("sitzung"), _herzschlag_zeit(zeile.get("empfangen"))
    if not isinstance(sitzung, str) or not sitzung or empfangen is None:
        return "fehlt", None
    ab = math.floor(empfangen)
    eigene, lauf = [], False
    for n in nachrichten:
        body = n.get("body")
        if not isinstance(body, str) or not body.split("\n", 1)[0].rstrip().endswith(ende):
            continue
        erstellt = _herzschlag_zeit(n.get("created_at"))
        if erstellt is None or erstellt < ab:
            continue
        ziel = n.get("to_handle")
        if ziel == "orca_session_id:" + sitzung:
            eigene.append((erstellt, n))
        elif isinstance(ziel, str) and ziel.startswith("run:"):
            lauf = True
    if eigene:
        erstellt, n = min(eigene, key=lambda e: e[0])
        if n.get("delivered_at"):
            return "angekommen", bool(n.get("read"))
        return ("offen_alt" if jetzt_s - erstellt > offen_s else "offen_jung"), None
    return ("lauf" if lauf else "fehlt"), None


def _herzschlag_empfang(hz, zeilen, jetzt_s):
    fenster = [z for z in zeilen if jetzt_s - z["_s"] <= FEHLER_FENSTER_S]
    arten = Counter(z.get("ergebnis") for z in fenster if z.get("ergebnis") in ZUSTELLFEHLER)
    juengste = [z for z in fenster if z.get("ergebnis") in ZUSTELLFEHLER]
    empfang = {"geprueft": 0, "angekommen": 0, "gelesen": 0, "nicht_zugestellt_im_postfach": [],
               "offen_jung": 0, "ungelesen": 0, "nicht_im_postfach": 0, "an_lauf_adressiert": 0,
               "nicht_pruefbar": {"anzahl": 0, "grund": None},
               "nicht_zugestellt": {"anzahl": sum(arten.values()), "arten": dict(arten),
                                    "juengstes_ticket": str(juengste[-1].get("ticket")) if juengste else None},
               "ohne_sitzung_3h": sum(z.get("ergebnis") == "keine_sitzung" for z in fenster)}
    probe = sorted((z for z in zeilen if z.get("ergebnis") == "gesendet"
                    and jetzt_s - z["_s"] <= ZAEHL_FENSTER_S), key=lambda z: z["_s"])[-STICHPROBE_K:]
    if not probe:
        return empfang
    nachrichten, grund = _herzschlag_empfang_lesen(hz)
    if grund is not None:
        empfang["nicht_pruefbar"] = {"anzahl": len(probe), "grund": grund}
        return empfang
    empfang["geprueft"] = len(probe)
    for z in probe:
        art, gelesen = herzschlag_empfang_bewerten(z, nachrichten, jetzt_s, hz.VERSPAETUNG_S)
        if art == "angekommen":
            empfang["angekommen"] += 1
            empfang["gelesen" if gelesen else "ungelesen"] += 1
        elif art == "offen_alt":
            empfang["nicht_zugestellt_im_postfach"].append(
                {"ticket": str(z.get("ticket")), "kommentar_id": str(z.get("kommentar_id"))})
        elif art == "offen_jung":
            empfang["offen_jung"] += 1
        elif art == "lauf":
            empfang["an_lauf_adressiert"] += 1
        else:
            empfang["nicht_im_postfach"] += 1
    return empfang


def herzschlag():
    """Kachel „Herzschlag“ (E18): Dauerprozess, Zustell-Protokoll, Empfang. Nur lesend."""
    import herzschlag as hz

    jetzt_s = hz._jetzt().timestamp()
    pfad = hz._protokoll_pfad()
    protokoll = {"vorhanden": pfad.is_file(), "pfad": str(pfad), "zeilen": None, "unlesbar": None,
                 "endzeile_unvollstaendig_seit_s": None, "letzter_eintrag": None,
                 "letzte_zustellung": None, "zaehlung_24h": None, "verspaetet_24h": None}
    empfang = None
    if protokoll["vorhanden"]:
        roh, unlesbar, seit = herzschlag_protokoll_lesen(pfad, jetzt_s, hz.VERSPAETUNG_S)
        zeilen = []
        for z in roh:
            try:
                z["_s"] = hz._epoch(z.get("zeit"), "Protokollzeit")
            except hz.HerzschlagFehler:
                unlesbar += 1  # gültiges Objekt, aber ohne lesbare Zeit: nicht einordenbar
                continue
            zeilen.append(z)
        frisch = [z for z in zeilen if jetzt_s - z["_s"] <= ZAEHL_FENSTER_S]
        zaehlung = {k: 0 for k in (*ZAEHL_ERGEBNISSE, "sonstige")}
        for z in frisch:
            zaehlung[z.get("ergebnis") if z.get("ergebnis") in ZAEHL_ERGEBNISSE else "sonstige"] += 1
        gesendet = [z for z in zeilen if z.get("ergebnis") == "gesendet"]
        letzte = gesendet[-1] if gesendet else None
        protokoll.update(
            zeilen=len(zeilen), unlesbar=unlesbar, endzeile_unvollstaendig_seit_s=seit,
            letzter_eintrag=_iso(zeilen[-1]["_s"]) if zeilen else None,
            letzte_zustellung=None if letzte is None else {
                "zeit": _iso(letzte["_s"]), "ticket": str(letzte.get("ticket")),
                "verzug_s": _zahl_oder_none(letzte.get("verzug_s"))},
            zaehlung_24h=zaehlung,
            verspaetet_24h=sum(z.get("ergebnis") == "gesendet"
                               and (_zahl_oder_none(z.get("verzug_s")) or 0) > hz.VERSPAETUNG_S for z in frisch))
        empfang = _herzschlag_empfang(hz, zeilen, jetzt_s)
    return {"dauer": _herzschlag_dauer(jetzt_s),
            "empfang": empfang, "protokoll": protokoll}


# E20: Mutations-Trend. Zeitgrenze je gh-Aufruf 30 s (Quelle: gemessene Höchstwerte 0,87 s Liste, 2,13 s Abruf;
# wie herzschlag.GH_SEKUNDEN; Konsequenz: Worst Case 2 x 30 s unter der V2-Grenze). Fenster: mt.FENSTER (importiert).
MUTATION_GH_SEKUNDEN = 30
MUTATION_ARTEFAKT = "mutation-trend"


def mutation_verlauf(ziele):
    """W14 E8: flache Verlaufsliste samt Gruppen der gleichen Quelle, additiv aus `ziele`.

    `verlauf` = die Fenstzeilen der Ziele in Quellfolge je Ziel, mit `ziel` je Zeile;
    `gruppen.verlauf` = Gruppe je Ziel mit denselben Plätzen. Alte Hüllen ohne
    beide Felder bleiben gültig (Schema optional).
    """
    verlauf, gruppen = [], []
    for z in ziele:
        zeilen = [dict(e, ziel=z["ziel"]) for e in z["eintraege"]]
        gruppen.append({"nr": z["ziel"], "titel": z["ziel"], "anzahl": len(zeilen), "pos": len(verlauf),
                        "eintraege": list(range(len(verlauf), len(verlauf) + len(zeilen)))})
        verlauf += zeilen
    return verlauf, {"verlauf": gruppen}


def mutation_trend(lauf_id=None):
    """Kachel „Mutations-Trend“ (E20): jüngstes nicht abgelaufenes Artefakt `mutation-trend`, nur lesend.

    #3028 W3-E12: mit `lauf_id` wird das frische Artefakt genau dieses Laufs gelesen, über
    `actions/runs/<Id>/artifacts` (höchstens die Artefakte eines Laufs; die 100er-Grenze der Repo-Liste greift nicht).
    Ohne `lauf_id` bleibt alles wie bisher. Ein Lauf ohne frisches Artefakt ist ein OSError, nie ein anderes Artefakt.
    """
    import cockpit_erzeuger
    import herzschlag as hz
    import mutation_trend as mt
    from welle_merge import TICKET_REPO  # ausdruecklich, nie aus dem Arbeitsordner

    gh = hz._bin_naht(hz.GH_BIN_ENV, "gh")
    if lauf_id is None:
        liste = json.loads(aufruf([*gh, "api", "repos/%s/actions/artifacts?name=%s&per_page=100"
                                   % (TICKET_REPO, MUTATION_ARTEFAKT)], timeout=MUTATION_GH_SEKUNDEN))
    else:
        liste = json.loads(aufruf([*gh, "api", "repos/%s/actions/runs/%s/artifacts?name=%s&per_page=100"
                                   % (TICKET_REPO, lauf_id, MUTATION_ARTEFAKT)], timeout=MUTATION_GH_SEKUNDEN))
    artefakte = liste["artifacts"]
    if liste["total_count"] == 0:
        raise OSError("kein Artefakt %s vorhanden" % MUTATION_ARTEFAKT if lauf_id is None
                      else "kein frisches Artefakt für Lauf %s (keines vorhanden)" % lauf_id)
    if liste["total_count"] > len(artefakte):
        raise OSError("Liste unvollständig: total_count %d, geliefert %d" % (liste["total_count"], len(artefakte)))
    frisch = [a for a in artefakte if a["name"] == MUTATION_ARTEFAKT and a["expired"] is False]
    if lauf_id is not None:
        frisch = [a for a in frisch if str(a["workflow_run"]["id"]) == str(lauf_id)]
        if not frisch:
            raise OSError("kein frisches Artefakt für Lauf %s" % lauf_id)
    if not frisch:
        raise OSError("alle %d Artefakte %s abgelaufen (jüngstes created_at %s)"
                      % (len(artefakte), MUTATION_ARTEFAKT, max(a["created_at"] for a in artefakte)))
    jung = max(frisch, key=lambda a: a["created_at"])
    with arbeitsordner(cockpit_erzeuger.ausgabeort(), "mutation_trend") as temp:
        aufruf([*gh, "run", "download", str(jung["workflow_run"]["id"]), "-n", MUTATION_ARTEFAKT, "-D", str(temp),
                "--repo", TICKET_REPO], timeout=MUTATION_GH_SEKUNDEN)
        datei = Path(temp) / "verlauf.jsonl"
        if not datei.is_file():
            raise OSError("Artefakt %s ohne verlauf.jsonl" % MUTATION_ARTEFAKT)
        try:
            eintraege = mt.verlauf_lesen(datei)
        except mt.VerlaufFehler as exc:
            raise OSError(str(exc)) from None
    for e in eintraege:  # jede Zeile, nicht nur das Fenster: ein ungültiges Datum ist Fehlerweg F (ungueltig)
        cockpit_erzeuger.pruefe(e["datum"], cockpit_erzeuger.ISO, "datum")
    ziele = []
    for ziel in sorted({e["ziel"] for e in eintraege}):
        reihe = sorted((e for e in eintraege if e["ziel"] == ziel), key=lambda e: e["datum"])
        start = max(0, len(reihe) - mt.FENSTER)
        zeilen = []
        for i in range(start, len(reihe)):
            e = reihe[i]
            vorher = reihe[i - 1]["quote"] if i > 0 else None
            zeilen.append({"datum": e["datum"], "commit": e["commit"][:10], "status": e["status"],
                           **{k: e[k] for k in mt.ZAHL_FELDER}, "quote_text": mt._prozent(e["quote"]),
                           "delta_text": mt._delta(e["quote"], vorher), "dauer_s": e["dauer_s"]})
        ziele.append({"ziel": ziel, "im_fenster": len(zeilen), "aelter": start, "eintraege": zeilen})
    verlauf, gruppen = mutation_verlauf(ziele)
    return {"artefakt": {"lauf": jung["workflow_run"]["id"], "id": jung["id"], "erstellt": jung["created_at"],
                         "laeuft_ab": jung.get("expires_at")},
            "zeilen_gesamt": len(eintraege), "juengste_zeile": max((e["datum"] for e in eintraege), default=None),
            "ziele": ziele, "verlauf": verlauf, "gruppen": gruppen}


# W9-G Langfuse-Zahlen, notwendigkeit: muss (Hans 2026-12-13).
# Beruehrt: langfuse -> optionale zahlen/kacheln -> B7/B12 glance.yml;
# Konsumenten: cockpit_erzeuger, pruefen_e15, Quellen-/Seiten-/Pruefertests.
# Nur gelesen: spuren_backend._anfrage und langfuse_modelle.UMGEBUNG.
# Leer/unveraendert: W5-Hauptplan, to_archiv, Preislogik, Zugang, Schreibwege,
# Tafel, A/C/D, Quellgrenze ce.ZEITGRENZE_S und Sammler-Takt 15 min.
# G: 12 GETs; harte 10 s je Abfrage (sb.HTTP_TIMEOUT_S), Gesamtbudget 90 s
# (BAUCH: Quellgrenze minus 30 s Start/Schreiben). Konsequenz: Teilfehler
# statt Verlust bereits gelesener Bloecke. Naehte fuer Uhr-/Haenger-Tests.
LF_FRIST_S = 10
LF_BUDGET_S = 90
# W10 Werte-Tabelle: 30 volle UTC-Tage, gleiches Fenster in Haupt-/Nebenzeile.
LF_QUALITAET_TAGE = 30
# W10 H2: 5,26 s warm gemessen; 30 s Frist BAUCH, Kaltlesen ungemessen.
LF_BUCH_FRIST_S = 30
# W13 E8a Runde 3: BAUCH-Reserve 1 s fuer Sichern/Thread-Rueckgabe.
# Konsequenz: bei knappem Restbudget Aufbau-Text statt aeusserem Fristfehler.
LF_BUCH_RESERVE_S = 1
from time import monotonic as _lf_uhr


def _lf_block(sb, query, ende):
    """API-Systemgrenze; eigene Daemon-Threads halten den Prozess nie fest."""
    import threading
    rest = ende - _lf_uhr()
    if rest <= 0:
        return {'fehler': 'Budget 90 s'}
    resultat = []
    def lesen():
        try:
            antwort = sb._anfrage('GET', '/api/public/v2/metrics', {'query': json.dumps(query)})
            if not isinstance(antwort, dict) or not isinstance(antwort.get('data'), list):
                resultat.append({'fehler': 'Ungültige Antwort (data-Liste fehlt)'})
                return
            rows = antwort['data']
            # Die Fremdschnittstelle wird vor der internen Projektion validiert.
            numerisch = [m['aggregation'] + '_' + m['measure'] for m in query['metrics']]
            for row in rows:
                if not isinstance(row, dict):
                    raise ValueError('Zeile')
                for key in numerisch:
                    value = row[key]
                    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                        # Leere Score-Aggregation (n=0) darf avg=null liefern.
                        if key == 'avg_value' and value is None and row['count_count'] == 0:
                            continue
                        raise ValueError('Zahl')
                for dim in query['dimensions']:
                    value = row[dim['field']]
                    if dim['field'] == 'tags':
                        if not isinstance(value, list) or not all(isinstance(t, str) for t in value):
                            raise ValueError('Tags')
                    elif value is not None and not isinstance(value, str):
                        raise ValueError('Dimension')
                if 'timeDimension' in query:
                    value = row['time_dimension']
                    if not isinstance(value, str):
                        raise ValueError('Datum')
                    datetime.fromisoformat(value)
            resultat.append({'daten': rows})
        except sb.SpurenBackendFehler:
            # Keine Freitexte, URLs, Auth- oder Provider-Werte ausgeben.
            resultat.append({'fehler': 'Langfuse-Abfrage fehlgeschlagen (HTTP/Netz/JSON)'})
        except (ValueError, KeyError, TypeError):
            resultat.append({'fehler': 'Ungültige Metrics-Antwort'})
    worker = threading.Thread(target=lesen, daemon=True)
    worker.start()
    worker.join(timeout=min(LF_FRIST_S, rest))
    if worker.is_alive():
        return {'fehler': 'nicht abgerufen (Budget 90 s)' if rest < LF_FRIST_S
                else 'nicht abgerufen (Frist 10 s)'}
    if not resultat:
        return {'fehler': 'Abfrage ohne verwertbares Ergebnis'}
    return resultat[0]


def _lf_zahlen(sb, jetzt, ende):
    """Feste UTC-Kalendertage, Formen laut langfuse_probe.json und G-Doku."""
    from datetime import UTC, timedelta
    heute = jetzt.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    def query(view, metrics, tage, *, dimensions=(), order=None, limit=1000, name=None):
        # 1000 = Metrics-v2-Maximum (Plan G); Erreichen ist sichtbar abgeschnitten.
        q = dict(view=view, metrics=[dict(measure=m, aggregation=a) for m, a in metrics],
                 dimensions=[{'field': f} for f in dimensions], filters=[],
                 fromTimestamp=(heute - timedelta(days=tage)).isoformat(),
                 toTimestamp=heute.isoformat(), config={'row_limit': limit})
        if order:
            q['orderBy'] = [{'field': order, 'direction': 'desc'}]
        if name:
            q['filters'] = [{'column': 'name', 'operator': '=', 'value': name, 'type': 'string'}]
        if view == 'observations' and any(m == 'totalCost' for m, _ in metrics):
            # Derselbe Claude-Verbrauch steht bereits in der Orca-Ansicht.
            q['filters'].append({'column': 'name', 'operator': 'does not contain',
                                 'value': 'cli_adapter.sitzung', 'type': 'string'})
        return q
    tage = query('observations', [('totalCost', 'sum'), ('totalTokens', 'sum'), ('count', 'count')], 14)
    # 14 volle Tage + heute, 15 Buckets; kein rollierender erster Teil-Tag.
    tage.update(timeDimension={'granularity': 'day'}, toTimestamp=jetzt.isoformat(),
                orderBy=[{'field': 'time_dimension', 'direction': 'asc'}])
    abfragen = {
        'kosten_je_tag_14d': tage,
        # W10 H2 Werte-Tabelle: 1000 = API-Maximum, Abschneiden wird angezeigt.
        'kosten_je_modell_7d': query('observations', [('totalCost', 'sum'), ('totalTokens', 'sum')],
                                   7, dimensions=('providedModelName',), order='sum_totalCost', limit=1000),
        'gesamtkosten_7d': query('observations', [('totalCost', 'sum')], 7),
        'kosten_je_tagkombination_7d': query('observations', [('totalCost', 'sum')], 7,
                                          dimensions=('tags',), order='sum_totalCost'),
        'pruef_urteil_30d': query('scores-categorical', [('count', 'count')], LF_QUALITAET_TAGE,
                                dimensions=('stringValue',), name='pruef_urteil'),
    }
    # W12 E1: dieselben 14 vollen UTC-Tage plus heute wie Kosten, nur
    # fund_bestaetigt. Genau ein zusaetzlicher Metrics-GET, keine zweite
    # Tagesreihe fuer urteil_stimmt_mit_zweitpruefer.
    fund = query('scores-numeric', [('value', 'avg'), ('count', 'count')], 14, name='fund_bestaetigt')
    fund.update(timeDimension={'granularity': 'day'}, toTimestamp=jetzt.isoformat(),
                orderBy=[{'field': 'time_dimension', 'direction': 'asc'}])
    abfragen['fund_bestaetigt_je_tag_14d'] = fund
    for name in ('fund_bestaetigt', 'urteil_stimmt_mit_zweitpruefer', 'landen_tests_gruen'):
        abfragen[name + '_30d'] = query('scores-numeric', [('value', 'avg'), ('count', 'count')], LF_QUALITAET_TAGE, name=name)
    return {key: _lf_block(sb, q, ende) for key, q in abfragen.items()}


def _lf_kosten_segmente(werte):
    """W10 H2: ganze Cent laut Kachel-Schnitt, keine riesigen lcm-Gewichte."""
    segmente = kreis_segmente({n: round(v * 100) for n, v in werte.items()})
    for s in segmente:
        s['wert'] = werte[s['name']]
    return segmente


def _zahl_de(wert, *, stellen=None, token=False):
    """W10 Kachel-Schnitt: ein Zahlenformat für Kosten, Token und Zählungen."""
    suffix = ''
    if token:
        if abs(wert) >= 1_000_000_000:
            wert, suffix = wert / 1_000_000_000, ' Mrd'
        elif abs(wert) >= 1_000_000:
            wert, suffix = wert / 1_000_000, ' Mio'
        stellen = 1 if suffix else 0
    elif stellen is None:
        stellen = 0 if abs(wert) >= 100 else 2
    return format(wert, f',.{stellen}f').translate(str.maketrans(',.', '.,')) + suffix


def _lf_tagesreihe(tage, heute):
    """W10 H1: gemeinsame 15 UTC-Tage für lf0 und das Wochenfenster."""
    from datetime import timedelta
    kosten = {}
    for offset in range(14, -1, -1):
        tag = heute - timedelta(days=offset)
        name = str(tag) + (' · heute (angebrochen)' if tag == heute else '')
        if tag in tage:
            if tage[tag]['count_count'] == 0:
                name += ' · keine Beobachtung'
            kosten[name] = tage[tag]['sum_totalCost']
        else:
            kosten[name + ' · noch keine Beobachtung'] = 0
    segmente = _lf_kosten_segmente(kosten)
    if not segmente:
        # W10 H-1: immer 15 Tage, auch wenn positive Rohkosten unter
        # einem halben Cent auf 0 Cent runden. Keine Verteilung erfinden;
        # die Fenster-Balken unten verwenden weiterhin die echten Rohwerte.
        segmente = [dict(name=n, anzahl=0, wert=v, anteil=0, versatz=0) for n, v in kosten.items()]
    maximum = max(kosten.values())
    for s in segmente:
        s['fenster_anteil'] = 100 * s['wert'] / maximum if maximum else 0
    return segmente


def _lf_lesen(leser, ende, frist, *, buch=False):
    """Systemgrenze Score-Netz/Buch: Frist und Gesamtbudget gelten gemeinsam."""
    import threading
    rest = ende - _lf_uhr()
    if rest <= 0:
        return {'fehler': 'nicht abgerufen (Budget 90 s)'}
    result = []
    warte_ende = min(ende, _lf_uhr() + frist)
    def lesen():
        import spuren_backend as sb
        from pruef_runden import BuchWirdEingelesen
        try:
            if buch:
                daten = leser(lesezeit_s=max(0, warte_ende - _lf_uhr() - LF_BUCH_RESERVE_S))
            else:
                daten = leser()
            result.append({'daten': daten})
        except BuchWirdEingelesen as exc:
            result.append({'fehler': str(exc)})
        except (OSError, ValueError, KeyError, TypeError, sb.SpurenBackendFehler, wurzeln.WurzelFehler):
            result.append({'fehler': 'nicht abgerufen (Score-/Buchquelle ungültig oder ausgefallen)'})
    worker = threading.Thread(target=lesen, daemon=True)
    worker.start()
    worker.join(timeout=min(frist, rest))
    if worker.is_alive():
        return {'fehler': f'nicht abgerufen (Frist {frist} s / Budget 90 s)'}
    if not result:
        return {'fehler': 'nicht abgerufen (Quelle ohne Ergebnis)'}
    return result[0]


def _lf_merge_scores():
    """Leser-/Score-Vertrag: go_scores_lesen(), _MERGE_KENNUNG; keine Zeitkappung."""
    from langfuse_bewertung import go_scores_lesen
    rows = go_scores_lesen('merge_tests_gruen')
    for r in rows:
        if not isinstance(r, dict) or not re.fullmatch(r'ticket-\d+-merge-\d+-\d+', r['id']):
            raise ValueError('Merge-Score ohne Kennung')
        # v3/scores liefert BOOLEAN als JSON true/false; numerische 0/1
        # sind ebenfalls Boolean-Score-Werte (go_scores_lesen gibt Rohdaten).
        if type(r['value']) not in (bool, int, float) or r['value'] not in (0, 1):
            raise ValueError('Merge-Score ohne Boolean-Wert')
        if datetime.fromisoformat(r['timestamp']).utcoffset() is None:
            raise ValueError('Merge-Score ohne UTC-Zeitpunkt')
    return rows


def _lf_verlauf(block, jetzt, art):
    """W12 E1: numerische UTC-Tagespunkte, Luecken bleiben Luecken, nie Null.

    E1-Fenster: 14 volle Tage plus heute (wie kosten_je_tag_14d).
    Merge nutzt ausschliesslich bereits gelesene Scores, Quote je Lauf.
    """
    from collections import defaultdict
    from datetime import UTC, timedelta
    reihe = dict(fehler='', punkte=[])
    if 'fehler' in block:
        reihe['fehler'] = block['fehler']
        return reihe
    heute = jetzt.astimezone(UTC).date()
    tage = defaultdict(list)
    try:
        for row in block['daten']:
            rohzeit = row['timestamp' if art == 'merge' else 'time_dimension']
            zeit = datetime.fromisoformat(rohzeit)
            if art != 'merge' and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', rohzeit):
                # Langfuse-Tagesbuckets sind UTC-Daten (Probe W9), keine Zeitstempel.
                tag = zeit.date()
            else:
                if zeit.utcoffset() is None:
                    raise ValueError('Tagespunkt ohne Zeitzone')
                tag = zeit.astimezone(UTC).date()
            if not heute - timedelta(days=14) <= tag <= heute:
                continue
            if art == 'merge':
                wert = row['value']
                if type(wert) not in (bool, int, float) or wert not in (0, 1):
                    raise ValueError('Merge ohne Boolean-Wert')
            else:
                n = row['count_count']
                if type(n) not in (int, float) or not math.isfinite(n) or n < 0 or int(n) != n:
                    raise ValueError('Ungueltige Beobachtungszahl')
                if n == 0:
                    continue  # kein Messpunkt, auch bei avg=null niemals 0 erfinden
                wert = row['sum_totalCost' if art == 'kosten' else 'avg_value']
                if type(wert) not in (int, float) or not math.isfinite(wert) or wert < 0:
                    raise ValueError('Ungueltiger Tageswert')
                if art == 'fund' and wert > 1:
                    raise ValueError('Fundquote ausserhalb 0..1')
                if tage[tag]:
                    raise ValueError('Doppelter Metrics-Tag')
            tage[tag].append(wert)
        reihe['punkte'] = [dict(tag=tag.isoformat(), wert=(
            100 * sum(werte) / len(werte) if art == 'merge'
            else 100 * werte[0] if art == 'fund' else werte[0])) for tag, werte in sorted(tage.items())]
    except (KeyError, TypeError, ValueError, OverflowError):
        reihe['fehler'] = 'Tagesreihe nicht abgerufen (ungueltige Quelldaten)'
    return reihe


def _lf_kacheln(zahlen, jetzt):
    """Rechenwerte plus lesbare Darstellung; rohe API-Zeilen bleiben unveraendert."""
    from collections import defaultdict
    from datetime import UTC, timedelta
    heute = jetzt.astimezone(UTC).date()
    kacheln = {}
    def karte(ident, keys):
        k = {'text': '', 'zeilen': [], 'fehler': '', 'nicht_lieferbar': False}
        fehler = [zahlen[key]['fehler'] for key in keys if 'fehler' in zahlen[key]]
        if fehler:
            k['fehler'] = '; '.join(dict.fromkeys(fehler))
        kacheln[ident] = k
        return k
    tageskeys = ['kosten_je_tag_14d']
    for ident in ('ke_woche', 'lf0'):
        karte(ident, tageskeys)
    if not kacheln['lf0']['fehler']:
        rows = zahlen[tageskeys[0]]['daten']
        tage = {datetime.fromisoformat(r['time_dimension']).date(): r for r in rows}
        segmente = _lf_tagesreihe(tage, heute)
        kosten_heute = tage[heute]['sum_totalCost'] if heute in tage else 0
        sieben = sum(r['sum_totalCost'] for tag, r in tage.items() if heute - timedelta(days=7) <= tag < heute)
        heute_text = f'heute (angebrochen): {kosten_heute:.2f} USD' if heute in tage else 'heute: noch keine Beobachtung (0 USD)'
        kacheln['lf0'].update(heute=kosten_heute, sieben_tage=sieben,
            text=f'{heute_text} · 7 volle Tage: {sieben:.2f} USD · rechnerisch · Tag (UTC)', zeilen=segmente)
        k = kacheln['ke_woche']
        # W10 Runde 5 / Foto ke_woche: Fenster lesbar wie die Kachel,
        # lf0 bleibt unverändert. Rohkosten separat für Rechenproben erhalten.
        fenster_tage = [dict(s, kosten=s['wert'],
            name=datetime.fromisoformat(s['name'][:10]).strftime('%d.%m.') + s['name'][10:],
            wert=_zahl_de(s['wert']) + ' $') for s in segmente]
        k.update(sieben_tage=sieben, heute=kosten_heute, fenster_tage=fenster_tage)
        fehlend = sum(heute - timedelta(days=i) not in tage for i in range(1, 8))
        vor_fehlend = any(heute - timedelta(days=i) not in tage for i in range(8, 15))
        vor = sum(r['sum_totalCost'] for tag, r in tage.items()
                  if heute - timedelta(days=14) <= tag < heute - timedelta(days=7))
        k['vorwoche'] = vor
        if fehlend:
            vergleich = f'Woche mit Lücke: {fehlend} von 7 Tagen ohne Beobachtung'
        elif vor_fehlend:
            vergleich = 'Vorwoche unvollständig'
        elif vor == 0:
            vergleich = 'Vorwoche ohne Kosten, Trend nicht berechenbar'
        else:
            k['trend'] = 100 * (sieben / vor - 1)
            vergleich = ('+' if k['trend'] >= 0 else '') + _zahl_de(k['trend'], stellen=1) + f' % zur Vorwoche ({_zahl_de(vor)} $)'
        k.update(text=_zahl_de(sieben) + ' $', zeilen=[
            dict(name='Kosten der Woche', wert=_zahl_de(sieben) + ' $'),
            dict(name='Vergleich', wert=vergleich),
            (dict(name='heute bisher', wert=_zahl_de(kosten_heute) + ' $ (Tag noch offen)')
             if heute in tage else dict(name='heute', wert='noch keine Beobachtung'))])
        block = zahlen['gesamtkosten_7d']
        if 'fehler' in block:
            k['fehler'] = block['fehler']
        elif len(block['daten']) != 1:
            k['fehler'] = 'nicht abgerufen: Gesamtkosten ohne eindeutige Aggregation'
        # W10 Werte-Tabelle: 0,01 $ = kleinste Anzeige-Einheit, keine stille Toleranz.
        elif abs(sieben - block['daten'][0]['sum_totalCost']) > 0.01:
            k['fehler'] = 'nicht abgerufen: Tages- und Wochensumme verschieden'
        if k['fehler']:
            k['zeilen'] = []
    k = karte('ke_modelle', ['kosten_je_modell_7d'])
    if not k['fehler']:
        rows = zahlen['kosten_je_modell_7d']['daten']
        werte, ungepreist = defaultdict(float), defaultdict(int)
        for r in rows:
            # API erlaubt null/leer; Anzeigename nach Plan H2 ohne Anbieter-Pfad.
            name = r['providedModelName'].rsplit('/', 1)[-1] if r['providedModelName'] else 'ohne Modellnamen'
            werte[name] += r['sum_totalCost']
            if r['sum_totalTokens'] > 0 and r['sum_totalCost'] == 0:
                ungepreist[name] += r['sum_totalTokens']
        modelle = sorted(((n, v) for n, v in werte.items() if v > 0), key=lambda p: (-p[1], p[0]))
        gesamt = sum(werte.values())
        fenster = [dict(name=n, wert=_zahl_de(v, token=True) + ' Token')
                   for n, v in sorted(ungepreist.items(), key=lambda p: (-p[1], p[0]))]
        # W10 H2 Zeilenbudget 5: drei Modelle, Rest, Preis-/Abschneide-Hinweis.
        zeilen = [dict(name=n, wert=f'{_zahl_de(100*v/gesamt, stellen=1)} % · {_zahl_de(v)} $')
                  for n, v in modelle[:3]]
        if len(modelle) > 3:
            rest = sum(v for _, v in modelle[3:])
            zeilen.append(dict(name='weitere Modelle', wert=_zahl_de(100*rest/gesamt, stellen=1) + ' %'))
        hinweis = ''
        if fenster:
            hinweis = fenster[0]['name'] + ' ' + fenster[0]['wert']
            if len(fenster) > 1:
                hinweis += f' +{len(fenster)-1} weitere'
        if len(rows) >= 1000:  # W10: API-Maximum, selbst ohne Z4 melden.
            hinweis += (' · ' if hinweis else '') + 'Liste bei 1.000 abgeschnitten'
        if hinweis:
            zeilen.append(dict(name='Verbrauch ohne Preis' if fenster else 'Liste', wert=hinweis))
        k.update(text=zeilen[0]['wert'] if modelle else ('alle Kosten 0 USD im Fenster, keine Verteilung' if rows else 'keine Modelle im Fenster'),
                 zeilen=zeilen, fenster_modelle=fenster,
                 # W10 H2 Cent-Kreis: eigenes Grafikfeld, damit die fünf
                 # lesbaren Kachelzeilen und die ungepreiste Liste getrennt bleiben.
                 segmente=_lf_kosten_segmente(dict(modelle)))
    k = karte('lf1', ['kosten_je_tagkombination_7d', 'gesamtkosten_7d'])
    if not k['fehler']:
        rows = zahlen['kosten_je_tagkombination_7d']['daten']
        gesamtrows = zahlen['gesamtkosten_7d']['daten']
        if len(gesamtrows) != 1:
            k['fehler'] = 'Gesamtkosten ohne eindeutige Aggregation'
        else:
            gesamt = gesamtrows[0]['sum_totalCost']
            sets = defaultdict(float)
            getaggt = 0
            for row in rows:
                tags = sorted(set(t for t in row['tags'] if t.startswith('welle:')))
                if tags:
                    getaggt += row['sum_totalCost']
                    # Mehrfach-Wellen-Kombination bleibt eine Kombination;
                    # keine Doppelzaehlung desselben Kostenbetrags.
                    sets[', '.join(tags)] += row['sum_totalCost']
            k.update(getaggt=getaggt, gesamt=gesamt)
            if len(rows) >= 1000:
                k.update(nicht_lieferbar=True, text='abgeschnitten, Anteil unbelegt · kein vollständiges Set-Ranking')
            elif getaggt == 0:
                # Audit terra Runde 2: unabhängigen Nenner nicht unbelegt
                # als ungetaggt ausweisen. Abgleich auf derselben USD-
                # Cent-Präzision wie die bestehende G-Anzeige (.2f).
                tag_summe = math.fsum(row['sum_totalCost'] for row in rows)
                if f'{tag_summe:.2f}' != f'{gesamt:.2f}':
                    text = (f'Kosten an welle:-Tags 0 USD in gelieferten Tag-Kombinationen; '
                            f'Tag-Kosten {tag_summe:.2f} USD und unabhängige Gesamtkosten '
                            f'{gesamt:.2f} USD widersprechen sich · Zuordnung unbelegt')
                else:
                    text = f'Kosten an welle:-Tags 0 USD; {gesamt:.2f} USD ohne Welle-Tag'
                k.update(nicht_lieferbar=True,
                    text=text + f' · im Takt neu geprüft · Prüfstand {jetzt.isoformat()}')
            elif gesamt <= 0 or getaggt > gesamt:
                k.update(nicht_lieferbar=True, text='Anteil unbelegt: Tag-Kosten und unabhängige Gesamtkosten widersprechen sich')
            else:
                prozent = 100 * getaggt / gesamt
                k.update(prozent=prozent,
                    text=f'getaggt {getaggt:.2f} von {gesamt:.2f} USD = {prozent:.1f} % · rechnerisch'
                         + (' · unvollständige getaggte Teilmenge' if getaggt < gesamt else ''),
                    zeilen=[{'name': n, 'wert': v} for n, v in sorted(sets.items(), key=lambda p: -p[1])[:5]])
    k = karte('ke_nein', ['pruef_urteil_30d'])
    if not k['fehler']:
        werte = {r['stringValue']: r['count_count'] for r in zahlen['pruef_urteil_30d']['daten']}
        # Fehlende Kategorie in einer erfolgreichen gruppierten Antwort = 0.
        go, nogo = werte.get('GO', 0), werte.get('NO-GO', 0)
        nenner = go + nogo
        k['nenner'] = nenner
        if nenner:
            k['prozent'] = 100 * nogo / nenner
        ohne = sum(v for n, v in werte.items() if n not in ('GO', 'NO-GO'))
        gesamt = nenner + ohne
        # W10 Runde 5: die Hauptzahl nur einmal, keine doppelte erste Zeile.
        k['text'] = _zahl_de(k['prozent'], stellen=0) + ' %' if nenner else 'keine Beobachtung'
        k['zeilen'] = [dict(name='Urteile', wert=f'{_zahl_de(nogo, stellen=0)} Nein von {_zahl_de(nenner, stellen=0)} Urteilen'),
            dict(name='Prüfläufe ohne Urteil', wert=_zahl_de(ohne, stellen=0) +
                 (f' ({_zahl_de(100*ohne/gesamt, stellen=0)} %)' if gesamt else ' (keine Beobachtung)')),
            dict(name='Fenster', wert=f'{LF_QUALITAET_TAGE} Tage')]
    for ident, namen in [('lf3', ('fund_bestaetigt', 'urteil_stimmt_mit_zweitpruefer'))]:
        k = karte(ident, [])
        # Ein Score-Fehler darf die anderen Mittelwerte nicht verdecken.
        for name in namen:
            block = zahlen[name + '_30d']
            if 'fehler' in block:
                k['zeilen'].append({'name': name, 'fehler': block['fehler']})
            elif len(block['daten']) != 1 or block['daten'][0]['count_count'] == 0:
                k['zeilen'].append({'name': name, 'fehler': 'keine Beobachtung'})
            else:
                row = block['daten'][0]
                k['zeilen'].append({'name': name, 'wert': row['avg_value'], 'n': row['count_count']})
        k['text'] = 'Gesamtwerte · Mittel und n · 30 volle Tage; je Modell / Audit-GO in Runde 1 nicht lieferbar'
    k = karte('ke_merge', ['merge_scores'])
    if not k['fehler']:
        erst = {}
        rows = zahlen['merge_scores']['daten']
        for r in rows:
            match = re.fullmatch(r'ticket-(\d+)-merge-(\d+)-(\d+)', r['id'])
            ticket, run, versuch = map(int, match.groups())
            if ticket not in erst or (run, versuch) < erst[ticket][0]:
                erst[ticket] = ((run, versuch), r)
        von = heute - timedelta(days=LF_QUALITAET_TAGE)
        def im_fenster(r):
            return von <= datetime.fromisoformat(r['timestamp']).astimezone(UTC).date() < heute
        tickets = [r for _, r in erst.values() if im_fenster(r)]
        laeufe = [r for r in rows if im_fenster(r)]
        gruen = sum(r['value'] for r in tickets)
        k.update(tickets=len(tickets), laeufe=len(laeufe))
        if tickets:
            k['prozent'] = 100 * gruen / len(tickets)
        haupt = _zahl_de(k['prozent'], stellen=0) + ' %' if tickets else 'keine Beobachtung'
        neben = (_zahl_de(100*sum(r['value'] for r in laeufe)/len(laeufe), stellen=0)
                 + f' % ({len(laeufe)} Läufe)') if laeufe else 'keine Beobachtung'
        landen = zahlen['landen_tests_gruen_30d']
        if 'fehler' in landen:
            vor = 'nicht abgerufen: ' + landen['fehler']
        elif len(landen['daten']) != 1 or landen['daten'][0]['count_count'] == 0:
            vor = 'keine Beobachtung'
        else:
            r = landen['daten'][0]
            vor = _zahl_de(100*r['avg_value'], stellen=0) + f' % ({r["count_count"]})'
        # W10 Runde 5: Quote oben, darunter nur die erklärenden Bezugsgrößen.
        k.update(text=haupt, zeilen=[dict(name='Tickets', wert=f'{_zahl_de(gruen, stellen=0)} von {len(tickets)} Tickets, erster gespeicherter Lauf grün'),
            dict(name='Je Lauf gerechnet', wert=neben), dict(name='Beim Landen vorher grün', wert=vor),
            dict(name='Fenster', wert=f'{LF_QUALITAET_TAGE} Tage')])
    k = karte('ke_runden', ['pruef_runden'])
    if not k['fehler']:
        r = zahlen['pruef_runden']['daten'][0]
        # W10 Runde 5: große Zahl kurz, Erklärung genau einmal darunter.
        haupt = _zahl_de(r['mittel'], stellen=1) if r['mittel'] is not None else 'keine Beobachtung'
        median = _zahl_de(r['median'], stellen=1) if r['median'] is not None else 'keine Beobachtung'
        beginn = datetime.fromisoformat(r['beginn']).strftime('%d.%m.') if r['beginn'] is not None else 'keine Beobachtung'
        k.update(text=haupt, zeilen=[dict(name='Runden', wert='Runden bis zur Freigabe laut Buch (Plan-Prüfung)'),
            dict(name='Median', wert=f'{median} · {r["freigegeben"]} Prüfketten mit Freigabe'),
            dict(name='Noch ohne Freigabe', wert=f'{r["offen"]} Prüfketten'),
            dict(name='Audit-Runden', wert='heute nicht lieferbar'),
            dict(name='Gezählt seit', wert=beginn + ' (Buch-Beginn)')])
    # W12 E1: eigene Fehler je Verlauf, unabhaengig von Moment-/30d-Werten.
    # Rohbloecke und bestehende Zeile "Je Lauf gerechnet" bleiben unveraendert.
    for ident, key, art in (('ke_woche', 'kosten_je_tag_14d', 'kosten'),
                            ('ke_merge', 'merge_scores', 'merge'),
                            ('lf3', 'fund_bestaetigt_je_tag_14d', 'fund')):
        kacheln[ident]['verlauf'] = _lf_verlauf(zahlen[key], jetzt, art)
    karte('lf_weg', [])['text'] = 'Nicht lieferbar: je Prüf-Art, je Modell (Qualität), je Rolle, Kosten je Set ohne kostentragende Welle-Tags; Kosten rechnerisch (Preisliste × Token, keine Rechnung).'
    return kacheln


def langfuse(*, jetzt=None):
    """W9 G: Zahlen ueber den vorhandenen GET-Leser, niemals Schluesseldateien."""
    from datetime import UTC, timedelta

    import spuren_backend as sb
    from langfuse_modelle import UMGEBUNG

    daten = {"angeschlossen": False,
             "hinweis": "nicht angeschlossen — Zugangsdaten fehlen (Handgriff bei Hans)",
             "datenstand": None, "alter_s": None, "veraltet": False}
    # Erst Vollständigkeit prüfen; bei fehlendem Namen weder _zugang noch Netz.
    if not all(os.environ.get(name, "").strip() for name in UMGEBUNG):
        return daten
    jetzt = jetzt or datetime.now(UTC)
    if jetzt.utcoffset() is None:
        raise ValueError("langfuse: jetzt ohne Zeitzone")
    # Wert 1 Tag: Anschluss-/Frischeprobe, kein Kosten-Zeitfenster. Außerhalb
    # dieses Fensters heißt der Stand unbekannt, nie 'frisch' oder Zahl null.
    # API-Vertrag: https://cloud.langfuse.com/generated/api/openapi.yml,
    # GET /api/public/v2/metrics, Abruf 2026-12-11; Auszug im W8-Beleg.
    # Granularität 1 Minute: Metrics-v2-Vertrag; Alter ist Bucket-Anfang
    # (konservativ bis <60 s älter als das jüngste Ereignis).
    # row_limit 1: gezielt NUR der jüngste Bucket (orderBy), keine Summen oder
    # Vollständigkeitsbehauptung über die Langfuse-Zahlen (W5-Park bleibt).
    query = {"view": "observations", "dimensions": [],
             "metrics": [{"measure": "count", "aggregation": "count"}],
             "timeDimension": {"granularity": "minute"},
             "fromTimestamp": (jetzt - timedelta(days=1)).isoformat(),
             "toTimestamp": jetzt.isoformat(),
             "orderBy": [{"field": "time_dimension", "direction": "desc"}],
             "config": {"row_limit": 1}}
    ende = _lf_uhr() + LF_BUDGET_S
    frische = _lf_block(sb, query, ende)
    if 'fehler' in frische:
        raise OSError('Langfuse-Frische: ' + frische['fehler'])
    antwort = {'data': frische['daten']}
    daten['zahlen'] = _lf_zahlen(sb, jetzt, ende)
    if all('fehler' in block for block in daten['zahlen'].values()):
        # Wie beim Frische-Ausfall: CLI Exit 1 -> Sammlerzustand ausgefallen.
        # Ein einzelner erfolgreicher Zahlenblock bleibt dagegen Teilresultat.
        raise OSError('Langfuse: alle Zahlenabfragen fehlgeschlagen')
    daten['zahlen']['merge_scores'] = _lf_lesen(_lf_merge_scores, ende, LF_FRIST_S)
    # Zahlenblock-Vertrag cockpit_erzeuger.schema_pruefen: immer Liste von Objekten.
    daten['zahlen']['pruef_runden'] = _lf_lesen(
        lambda **kw: [pruef_runden_lesen(**kw)], ende, LF_BUCH_FRIST_S, buch=True)
    daten['kacheln'] = _lf_kacheln(daten['zahlen'], jetzt)
    daten.update(angeschlossen=True, hinweis="Keine Beobachtungen im Frischefenster (24 h); Datenstand unbekannt")
    if not antwort["data"]:
        return daten
    row = antwort["data"][0]
    if not isinstance(row, dict) or not isinstance(row.get("time_dimension"), str):
        raise TypeError("langfuse: Metrics-Bucket ohne time_dimension")
    stand = datetime.fromisoformat(row["time_dimension"])
    if stand.utcoffset() is None or stand > jetzt:
        raise ValueError("langfuse: Datenstand ohne Zeitzone oder in der Zukunft")
    anzahl = row.get("count_count")
    if type(anzahl) not in (int, float) or not math.isfinite(anzahl) or anzahl <= 0:
        raise ValueError("langfuse: jüngster Bucket ohne positive Beobachtungszahl")
    alter = (jetzt - stand).total_seconds()
    # 900 s = 15 min, W5-Park BAUPLAN_SYS-COCKPIT-01.md:271-273.
    daten.update(datenstand=stand.isoformat(), alter_s=alter, veraltet=alter >= 900,
                 hinweis="Angeschlossen · Kosten rechnerisch · Tag (UTC)")
    return daten


def pruef_runden_lesen(**kw):
    import wurzeln
    from pruef_runden import runden_je_plan
    orte = wurzeln.systemorte()
    return runden_je_plan(projekte=[Path(orte.hauptordner),
        Path(wurzeln.code_grundkopie(orte.fremd_ordner))], **kw)


def modell_hinweise():
    """E19 §11.3: nur die Hinweis-Ablage lesen; Reihenfolge unverändert."""
    import ablage_zustand as az
    import modell_hinweise as mh
    from cockpit_erzeuger import ISO, TAG, ZAHL, pruefe, schema_pruefen

    if not Path(az.pfad(mh.DATEI)).is_file():
        raise OSError("modell_hinweise.json fehlt: die tägliche Aufgabe KS-Modell-Hinweise hat noch nie geschrieben")
    meldungen = []
    e = az.lies(mh.DATEI, meldungen.append)
    if not e:
        raise ValueError("; ".join(meldungen) or "modell_hinweise.json: leeres eintraege-Objekt")
    if 'zellen' not in e:
        raise ValueError('modell_hinweise.json hat keine zellen: der Hinweis-Lauf ist noch nicht in der neuen Fassung gelaufen')
    # Datei ist eine Systemgrenze: vor Quotentext und Division Typen prüfen.
    pruefe(e['zellen'], [{'modell': str, 'rolle': str, 'engine_rolle': str,
        'aufgabenart': str, 'k': int, 'n': int, 'von': ZAHL, 'bis': ZAHL}])
    pruefe(e, {"lauf_um": ISO, "stand": TAG, "von": TAG, "bis": TAG,
        "min_faelle": int, "hinweise": [{"art": ("abfall", "heraus"), "modell": str,
            "rolle": str, "aufgabenart": str, "k": int, "n": int, "von": ZAHL, "bis": ZAHL,
            "gegen": [{"modell": str, "quote": ZAHL, "von": ZAHL, "bis": ZAHL, "n": int}]}]})
    hinweise = []
    for h in e["hinweise"]:
        if h["n"] == 0:
            raise ValueError("modell_hinweise: n darf nicht null sein")
        hinweise.append({"richtung": {"abfall": "faellt_ab", "heraus": "ragt_heraus"}[h["art"]],
            **{k: h[k] for k in ("modell", "rolle", "aufgabenart", "k", "n")},
            "treffer": mh._quote({**h, "quote": h["k"] / h["n"]}),
            "gegen": [{"modell": g["modell"], "treffer": mh._quote(g), "n": g["n"]} for g in h["gegen"]]})
    # E19b §11.13 Z1/Z6: nur Darstellungsstruktur, keine Kandidaten-Sortierung.
    from fractions import Fraction

    woerter = {"pruefer-audit": "Audit-Prüfung", "pruefer-plan": "Plan-Prüfung",
               "kontra": "Kontra-Prüfung", "treue": "Treue-Prüfung", "pruefer": "Prüfung"}
    modelle, namen, arten, paarschluessel = {}, {}, {}, {}

    def seite(rolle, art, modell, k, n, treffer):
        if n < e["min_faelle"] or n <= 0 or not 0 <= k <= n:
            raise ValueError("modell_hinweise: unglaubwürdige Paar-Zahlen")
        schluessel = rolle, art, modell
        if schluessel in modelle and (modelle[schluessel]["k"], modelle[schluessel]["n"]) != (k, n):
            raise ValueError("modell_hinweise: widersprüchliche Zahlen desselben Modells in einer Zelle")
        modelle[schluessel] = {"modell": modell, "k": k, "n": n, "treffer": treffer}
        namen.setdefault(rolle, {})[modell] = modell.rsplit("/", 1)[-1]
        arten.setdefault(rolle, {})[art] = None
        return modelle[schluessel]

    dateizellen = {}
    for z in e['zellen']:
        key = z['rolle'], z['aufgabenart'], z['modell']
        if key in dateizellen or z['n'] <= 0 or not 0 <= z['k'] <= z['n']:
            raise ValueError('modell_hinweise: doppelte oder unglaubwürdige Zelle')
        if not 0 <= z['von'] <= z['k'] / z['n'] <= z['bis'] <= 1:
            raise ValueError('modell_hinweise: unglaubwürdiger Zellen-Bereich')
        dateizellen[key] = z
        namen.setdefault(z['rolle'], {})[z['modell']] = z['modell'].rsplit('/', 1)[-1]
        arten.setdefault(z['rolle'], {})[z['aufgabenart']] = None

    for h, roh in zip(hinweise, e["hinweise"], strict=True):
        r, a = h["rolle"], h["aufgabenart"]
        selbst = seite(r, a, h["modell"], h["k"], h["n"], h["treffer"])
        for g, rg in zip(h["gegen"], roh["gegen"], strict=True):
            n = g["n"]
            k = round(rg["quote"] * n)
            # §11.13.4: Gegenquote muss auf eine ganze Zahl bestätigter Fälle passen.
            if n <= 0 or abs(k / n - rg["quote"]) > 1e-9:
                raise ValueError("modell_hinweise: widersprüchliche Gegenquote")
            andere = seite(r, a, g["modell"], k, n, g["treffer"])
            stark, schwach = (andere, selbst) if h["richtung"] == "faellt_ab" else (selbst, andere)
            key = r, a, schwach["modell"], stark["modell"]
            paarschluessel.setdefault(key, (stark, schwach))

    for key, m in modelle.items():
        if key not in dateizellen or (dateizellen[key]['k'], dateizellen[key]['n']) != (m['k'], m['n']):
            raise ValueError('modell_hinweise: Paar und Zelle fehlen oder widersprechen sich')

    def kurz(rolle, modell):
        name = namen[rolle][modell]
        if list(namen[rolle].values()).count(name) == 1:
            return name
        kandidaten = {m: f'{m.split("/", 1)[0]}/{ende}' if '/' in m else m
                      for m, ende in namen[rolle].items()}
        kandidat = kandidaten[modell]
        return kandidat if list(kandidaten.values()).count(kandidat) == 1 else modell

    def rollenwort(rolle, art):
        wort = woerter.get(rolle, rolle)
        return wort + (f" ({art})" if len(arten[rolle]) > 1 else "")

    def prozente(stark, schwach):
        oben, unten = stark["k"] / stark["n"] * 100, schwach["k"] / schwach["n"] * 100
        stellen = 1 if f"{oben:.0f}" == f"{unten:.0f}" else 0
        return round(oben, stellen), round(unten, stellen), f"{oben:.{stellen}f}", f"{unten:.{stellen}f}"

    paare, zellen = [], {}
    for r in dict.fromkeys(h['rolle'] for h in hinweise):  # Paar-Dateireihenfolge bleibt erhalten.
        for (rolle, art, _, _), (stark, schwach) in paarschluessel.items():
            if rolle != r:
                continue
            po, pu, so, su = prozente(stark, schwach)
            wort = rollenwort(r, art)
            s, w = ({**m, "kurz": kurz(r, m["modell"]), "prozent": p}
                    for m, p in ((stark, po), (schwach, pu)))
            paare.append({"rolle": r, "rolle_wort": woerter.get(r, r), "aufgabenart": art, "staerker": s, "schwaecher": w,
                "satz": f'{wort}: {s["kurz"]} wurde öfter bestätigt als {w["kurz"]} ({so} % gegen {su} % bestätigte Funde).'})
            zelle = zellen.setdefault((r, art), {"paare": 0, "modelle": {}})
            zelle["paare"] += 1
            for m in (s, w):
                zelle["modelle"].setdefault(m["modell"], {k: m[k] for k in ("modell", "kurz", "k", "n")})
    gruppen = {}
    for (r, a, name), z in sorted(dateizellen.items()):
        ps = [p for p in paare if (p['rolle'], p['aufgabenart']) == (r, a)]
        stark = sum(p['staerker']['modell'] == name for p in ps)
        schwach = sum(p['schwaecher']['modell'] == name for p in ps)
        wenig = z['n'] < e['min_faelle']
        farbe = 'ohne' if wenig or not (stark or schwach) else (
            'je_paar' if stark and schwach else 'staerker' if stark else 'schwaecher')
        prozent = round(z['k'] / z['n'] * 100, 1)
        tipp = (f"{name}: {z['k']} von {z['n']} bestätigt ({prozent:.1f} %) · "
                f"stärker in {stark} Paar(en), schwächer in {schwach}")
        if farbe == 'ohne':
            tipp += ' · kein deutlicher Unterschied zu einem anderen Modell'
        g = gruppen.setdefault((r, a), {'rolle': r, 'rolle_wort': rollenwort(r, a),
            'aufgabenart': a, 'anzahl_paare': len(ps), 'modelle': []})
        g['modelle'].append({**{k: z[k] for k in ('modell', 'k', 'n', 'von', 'bis')},
            'kurz': kurz(r, name), 'prozent': prozent, 'farbe': farbe, 'zu_wenig': wenig,
            'stark_in': stark, 'schwach_in': schwach, 'tipp': tipp})
    for g in gruppen.values():
        g['modelle'].sort(key=lambda m: (-Fraction(m['k'], m['n']), m['modell']))
    alle = [m for g in gruppen.values() for m in g['modelle']]
    gezeigt = [m for m in alle if not m['zu_wenig']]

    def achse(ms):
        q = min((Fraction(m['k'] * 100, m['n']) for m in ms), default=Fraction(0))
        return max(0, min(90, 10 * math.ceil(q / 10) - 10))

    kennzahlen = {'rollen': sum(any(not m['zu_wenig'] for m in g['modelle']) for g in gruppen.values()),
        'spanne_von': min((m['prozent'] for m in gezeigt), default=0),
        'spanne_bis': max((m['prozent'] for m in gezeigt), default=0),
        'achse_ab': achse(gezeigt), 'achse_ab_detail': achse(alle),
        'zu_wenig': len(alle) - len(gezeigt)}
    daten = {**{k: e[k] for k in ("lauf_um", "stand", "von", "bis", "min_faelle")},
             "anzahl": len(hinweise), "hinweise": hinweise, "paare": paare,
             "anzahl_paare": len(paare), "gruppen": list(gruppen.values()),
             "anzahl_modelle": len(alle), "kennzahlen": kennzahlen}
    schema_pruefen("modell_hinweise", daten)
    return daten


def limits():
    # W13 E3 notwendigkeit: muss; Import erst beim Lesen, kein Orca beim Import.
    from cockpit_orca_limits import lesen
    return lesen()


def realkosten():
    from cockpit_realkosten_quelle import lesen
    return lesen()


def leitstand(*, jetzt=None, wartende_datei=None):
    # W18 E1: ohne Wartende-Hülle desselben Laufs ist „wartet“ unbekannt; kein zweiter Abruf.
    from cockpit_leitstand import lesen
    from welle_merge import TICKET_REPO
    return lesen(ticket_repo=TICKET_REPO, bau_repo=BAU_REPO, wartende_datei=wartende_datei, jetzt=jetzt)


def review_bot(*, jetzt=None):
    # SYS-REVIEWBOT-01 B6 E1: später Import, nur lesend gegenüber GitHub und Bot-Ordner.
    from cockpit_review_bot import lesen
    return lesen(jetzt=jetzt)


LESER = {"realkosten": realkosten, "limits": limits, "tafel": tafel_lesen, "wartende": wartende, "halte": halte, "handgriffe": halte,
         "wiedervorlagen": wiedervorlagen, "routinen": routinen,
         "tests_quarantaene": tests_quarantaene, "tests_ci": tests_ci,
         "system": system, "leistung": leistung, "graph": graph, "tickets": tickets,
         "vergessen": vergessen, "modelle": modelle, "hooks_skripte": hooks_skripte,
         "herzschlag": herzschlag, "mutation_trend": mutation_trend, "langfuse": langfuse,
         "modell_hinweise": modell_hinweise, "leitstand": leitstand, "review_bot": review_bot}


# W9-C/D notwendigkeit: muss. Abhaengigkeiten vor Aenderung:
# main -> additives Feld anteil -> glance.yml SVG -> cockpit.css/JS ->
# pruefen_e15 und test_cockpit_seite/quellen/pruefen. Quell-Schemata akzeptieren
# Zusatzfelder; bestehende Zahlen bleiben unveraendert. ro_*/mo_* nur Anzeige.
# ht_tafel/tafel und lf*: leer/unveraendert; Schreibwege/CLI-Vertrag: leer.
def kreis_segmente(zahlen):
    """W9 D(1): groesster Rest, ganzzahlige Prozente exakt 100 bei Summe > 0.

    Nullsummen haben keine Verteilung: leere Segmente statt erfundener 100 %.
    versatz ist nur die SVG-Position, anzahl bleibt die absolute Quellzahl.
    """
    if any(type(n) is not int or n < 0 for n in zahlen.values()):
        raise ValueError('Kreis: nichtnegative ganze Quellzahlen erwartet')
    gesamt = sum(zahlen.values())
    if not gesamt:
        return []
    namen = list(zahlen)
    anteile = [100 * zahlen[k] // gesamt for k in namen]
    reste = [100 * zahlen[k] % gesamt for k in namen]
    for i in sorted(range(len(namen)), key=lambda i: -reste[i])[:100 - sum(anteile)]:
        anteile[i] += 1
    segmente, versatz = [], 0
    for name, anteil in zip(namen, anteile):
        segmente.append(dict(name=name, anzahl=zahlen[name], anteil=anteil, versatz=versatz))
        versatz += anteil
    return segmente


def diagramm_anteile(quelle, daten):
    """W9 D: nur Zusatzfeld anteil, keine Aenderung an den Quellzahlen."""
    verteilungen = {}
    mini = {}
    # W9 D2(3): Mini-Balken in derselben Kennzahl-Kachel wie Entwurf b1.
    # Alter ist hier eine Verteilung, niemals eine Zustands-/Farb-Schwelle.
    def alter_zahlen(rows):
        return dict(Counter('Alter unbekannt' if r['alter_tage'] is None
                            else f"{r['alter_tage']} Tage" for r in rows))

    if quelle == 'wartende':
        mini['w_kpi'] = alter_zahlen(daten['eintraege'])
    elif quelle == 'halte':
        verteilungen['hz_halt'] = dict(Counter(r['halt'] for r in daten['protokolle']))
        verteilungen['hz_halt']['Handgriffe'] = len(daten['handgriffe'])
        mini['h_kpi'] = alter_zahlen(daten['handgriffe'])
        mini['hp_kpi'] = dict(Counter(r['halt'] for r in daten['protokolle']))
    elif quelle == 'wiedervorlagen':
        verteilungen['wv_art'] = daten['nach_art']
        mini['wv_kpi'] = daten['nach_art']
    elif quelle == 'modelle':
        verteilungen['mo_prog'] = daten['je_programm']
        verteilungen['mo_konto'] = daten['je_zugang']
    elif quelle == 'graph':
        verteilungen['gl_aus'] = dict(Counter(r['stand'] for r in daten['laeufe']))
    elif quelle == 'hooks_skripte':
        verteilungen['ho_ev'] = dict(Counter(r['ereignis'] for r in daten['hooks']))
        dokumentiert = sum(r['zweck'] != 'Zweck nicht dokumentiert' for r in daten['skripte'])
        verteilungen['sk_tab'] = {'dokumentiert': dokumentiert,
                                 'nicht dokumentiert': len(daten['skripte']) - dokumentiert}
    elif quelle == 'tickets':
        # Marken ueberlappen: Nenner ist die Zahl der Markierungen, nicht Tickets.
        verteilungen['ti_marken'] = daten['marken_zaehlung']
        # D2(5): getrennte Nenner je Einordnung; fehlende Marken sind kein muss.
        for ident, muster in [('ti_notw', r'^notwendigkeit:(muss|soll|kann)$'),
                              ('ti_dring', r'^dringlichkeit:d[123]$')]:
            verteilungen[ident] = {k: v for k, v in daten['marken_zaehlung'].items()
                                   if re.fullmatch(muster, k)}
    if mini:
        daten['mini_balken'] = {name: kreis_segmente(zahlen) for name, zahlen in mini.items()}
    if verteilungen:
        daten['anteil'] = {name: kreis_segmente(zahlen) for name, zahlen in verteilungen.items()}
    return daten


def main(argv=None):
    import wurzeln
    ticket_repo_binden()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("quelle", choices=(*LESER, "test"))
    parser.add_argument("--fall", choices=("gut", "muell", "haengt", "fehlt"), default="gut")
    parser.add_argument("--zeit", help="E6/V13: gemeinsamer Prometheus-Abfragezeitpunkt (ISO mit Zone)")
    parser.add_argument("--wiedervorlagen-datei", type=Path,
                        help="V2: abgeschlossene Wiedervorlagen-Hülle desselben Sammler-Laufs")
    parser.add_argument("--wartende-datei", type=Path,
                        help="W18: abgeschlossene Wartende-Hülle desselben Sammler-Laufs (Quelle leitstand)")
    parser.add_argument("--tickets-vollprobe", action="store_true",
                         help="E8: Vollmessung nach Reißleine, frühestens 24 h nach letzter Probe (auch automatisch)")
    args = parser.parse_args(argv)
    try:
        if args.quelle == "test":
            if args.fall == "haengt":
                threading.Event().wait()  # Attrappe: Sammler muss diesen Prozess nach V2 beenden.
            if args.fall == "fehlt":
                print("Test-Quelle fehlt", file=sys.stderr)
                return 2
            if args.fall == "muell":
                print("kein JSON")
                return 0
            daten = {"anzahl": 1}
        elif args.quelle in ("system", "leistung") and args.zeit is not None:
            if datetime.fromisoformat(args.zeit.replace("Z", "+00:00")).utcoffset() is None:
                raise ValueError("E6: Abfragezeit ohne Zeitzone")
            daten = LESER[args.quelle](zeit=args.zeit)
        elif args.quelle == "tickets" and args.tickets_vollprobe:
            daten = tickets(vollprobe=True)
        elif args.quelle == "vergessen" and args.wiedervorlagen_datei is not None:
            daten = vergessen(wiedervorlagen_datei=args.wiedervorlagen_datei)
        elif args.quelle == "leitstand" and args.wartende_datei is not None:
            daten = leitstand(wartende_datei=args.wartende_datei)
        else:
            daten = LESER[args.quelle]()
        diagramm_anteile(args.quelle, daten)
        print(json.dumps(daten, ensure_ascii=False, allow_nan=False))
        return 0
    except TafelLesefehler as exc:
        print(json.dumps({'art': exc.art, 'text': str(exc)}, ensure_ascii=False))
        print(f'{exc.art}: {exc}', file=sys.stderr)
        return 1
    except (ValueError, KeyError, TypeError, wurzeln.WurzelFehler) as exc:
        # §4: lesbarer Prozess, aber ungültige Daten => Exit 0, ungültiges Quell-Schema.
        # Kein Ersatzwert: der Sammler weist diese Ausgabe als ungueltig zurück.
        print(f"FEHLER: {exc}", file=sys.stderr)
        print(json.dumps(str(exc), ensure_ascii=False))
        return 0
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"FEHLER: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
