"""E15 lesende System-Probe; Attrappen nur in _runtime/w3/probe, Port 8081.

Abhängigkeiten: cockpit_erzeuger (Hüllen/atomare Ausgabe), lesende Bestands-CLI,
gh GET, Glance 0.8.8, Edge via Playwright/CDP. Keine Aufgabe, keine echte Ablage
beschreiben. Betroffen: dieser Prüfer, cockpit_quellen.py und dessen Quelltests.
Konsumenten: Probe.run → ausfall; tests/test_cockpit_pruefen.py.
Fix-Abhängigkeit: cockpit_quellen.vergessen → wiedervorlagen → park-CLI;
Schema und Glance-vg_liste akzeptieren null samt Hinweis (§4).
Betroffene Stellen: Sammler.sammeln → abgeschlossene Wiedervorlagen-Hülle →
vergessen; Prüfer.vergleich/fenster_chips/zeitproben/ausfall und Regressionen.
Neue Netz-/Schreibkonsumenten: leer. lage()-Änderung: leer.
P-gh-Last: Probe.run -> sammler_mit_raten -> rate_verlauf/gh_last ->
Hüllen/index.schreibfehler -> Urteil; Rate-Limit-Verlauf im Probe-Belegordner.
Regression: test_cockpit_pruefen.py, Belege: docs/belege/cockpit_w3/e15.
Schreibfehler-Anzeige: glance.yml -> cockpit.js.uhr -> test_cockpit_seite.py.
Sammler-Vertrag bleibt unverändert; worker_tafel/lage-Aufrufer unberührt.
worker_tafel/Prometheus-Vertrag/Regeln bleiben unberührt. Notwendigkeit: muss.
Playwright: context7 /microsoft/playwright-python, abgerufen 2026-11-29.
"""
import argparse
import hashlib
import json
import os
import re
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta, timezone
from itertools import pairwise
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from start_hilfe import verborgen_kwargs

# V2: 120 s je Quelle; V3: vier Wellen, maximal 480 s Sammler.
V2, WELLEN = 120, 4
# V5/V15: echte Zeit, keine Browser-Uhr-Attrappe.
V5, V15 = 300, 60
# V13: höchstens drei Klammern; instabile Quelle bleibt offen.
V13 = 3
# V16/V18: 21 min 20 s Hart-Grenze für P-Test.
FRISCHE = 21 * 60 + 20
# Technische Bereitschaft 0,1 s pollen (Messwahl, keine Sollgrenze).
POLL = 0.1
# Runde 5: 10 s Abtastung bei search-Fenstern von ca. 60 s laut
# resources.search.reset (GitHub REST rate-limit); mehrere Lesungen je Fenster.
# 60 s ist die Fensterbreite, kein Sammler-Abbruch: größere Messlücken sind
# nicht auswertbar. GET /rate_limit belastet search nicht (GitHub REST-Doku).
RATE_TAKT_S, SEARCH_FENSTER_S = 10, 60
KENNUNGEN = ('P-Z2', 'P-Ampel', 'P-Test', 'P-Z5', 'P-Ausfall', 'P-Treue',
             'P-Reload', 'P-Browser', 'P-145', 'P-Esc', 'P-Chip', 'P-gh-Last', 'P-Herzschlag',
             'P-Mutation')
PRUEFPLAN = {
    'P-Z2': ('Abweichung 0 für vier Kopfzahlen', 'V13: direkte Quelle A → Sammler → B → DOM'),
    'P-Ampel': ('Listen und handgerechnete Ampel gleich', 'V13: worker_tafel lage A/B, JSON und DOM'),
    'P-Test': ('Einträge/Lauf gleich; Alter ≤1280 s; CI-Laufzeit gleich A und Laufalter wächst', 'V13: Quarantänedatei/gh A/B, Hüllen und DOM; CI-Alter zweimal'),
    'P-Z5': ('0 Browser-/Python-Schreibaufrufe und 0 Schaltflächen mit Systemwirkung', 'statische Muster, getrennte Dateiarten; alle Schaltflächen mit Fund-/Handlerzeile und Einordnung'),
    'P-Ausfall': ('f1–f8: nur eigene Kacheln; vergessen bleibt bei Wiedervorlagen-Ausfall ok; bei Ausfall `halte`: roter Hinweis ‚Grundstellung nicht lesbar‘, kein Wert, kein Alter', 'Probe-Hüllen, Edge-DOM; f3 ≥120 s; f7 Exit/f8 echter V2-Hänger'),
    'P-Treue': ('12 Bereiche, 57 Teile', 'DOM zählen; Hans-Abnahme bleibt außerhalb der Zählung'),
    'P-Reload': ('a/c1/c2 und wachsende Uhr; BAUCH 305s/5s/75s', 'Edge, wirkliche V5/V15-Zeit, performance.timeOrigin'),
    'P-Browser': ('geänderter Wert im DOM gleich Probe-Quelle', 'DOM nach wirklichem Auto-Erneuern'),
    'P-145': ('N_F=N_erwartet; alle auf/zu; BAUCH load ≤5s', 'Zeilen aus Hüllen, DOM, jedes Fenster, Navigation Timing'),
    'P-Esc': ('alle Fenster Esc/Tab/Fokusrückkehr', 'jedes echte DOM-Fenster öffnen, Tastaturereignisse'),
    'P-Chip': ('57 Chips alle an/aus, Auswahl nach manuell/auto gleich', 'DOM-Klicks, localStorage und Auswahl-DOM'),
    'P-Herzschlag': ('E18: Runner, Warteschlange, Protokollzahlen gleich den Quellen (A=B); Ausfall-, Datei-, Zeilen-, Grenz-, Empfangs- und Färbefälle wie im Plan, nur eigene Kachel betroffen', 'echte Quelle gegen unabhängige Lesung; Attrappen über KS_GH_BIN/KS_ORCA_BIN/KS_ABLAGE_ORDNER nur im Probe-Ordner; DOM der Kachel'),
    'P-Mutation': ('E20: Kachel gleich der Tabelle aus `zeigen` (A = B, Abweichung 0); neun Ausfallfälle mit Grund und letzter guter Zahl, Verlauf-, Status-, Delta-, Fenster- und Alterfälle wie im Plan, 0 Schwellen, echter Holweg einmal (core <= 4, graphql <= 1, search = 0 nur unter Ruhe)', 'echte Quelle gegen `mutation_trend.py zeigen`; Attrappen über KS_GH_BIN/KS_COCKPIT_ORDNER nur im Probe-Ordner; DOM der Kachel'),
    'P-gh-Last': ('search=0; BAUCH core/graphql je ≤125', 'rate_limit vor/nach und alle 10 s während eines Sammler-Laufs; Abfragen belasten search nicht'),
}
LISTEN = (('routinen', 'routinen'), ('graph', 'laeufe'),
    ('tests_quarantaene', 'datei_zeilen'), ('tests_quarantaene', 'test_zeilen'),
    ('wiedervorlagen', 'eintraege'), ('modelle', 'matrix'), ('hooks_skripte', 'hooks'),
    ('halte', 'handgriffe'), ('halte', 'protokolle'), ('tickets', 'zuletzt'))


def fenster_erwartet(huellen):
    """P-145: Datenzeilen plus sechs feste Hinweisfenster, keine 145er-Kappe."""
    for q, _ in LISTEN:
        if huellen[q]['daten'] is None:
            raise ValueError('P-145 ohne Daten nicht auswertbar: ' + q)
    return 6 + sum(len(huellen[q]['daten'][k]) for q, k in LISTEN)


def norm(text):
    # Text-Abruf und Quelldatei verwenden dieselben Zeilengrenzen, auch CRLF
    # und Unicode-Trenner; ein mehrzeiliger Eintrag bleibt genau ein Eintrag.
    return re.sub(r'seit \d+ min ohne Ablage-Zeile', 'seit N min ohne Ablage-Zeile',
                  re.sub(r'\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]', '\n', text))


def dom_text(text):
    return ' '.join(norm(text).split())


def routine_namen():
    return {r['routine'] for r in json.loads((ROOT / 'docs/worker/zeitplan.json').read_text(encoding='utf-8'))['routinen']}


def routine_kopf(zeile, namen):
    return any(zeile.startswith(n + ' · ') for n in namen)


def ampel_mehrdeutig(daten, namen):
    """E212: JSON nur auf zitierte Kopfzeilen prüfen, niemals daraus zählen."""
    return [f'Eintrag {i}, Zeile {j}: {z}'
            for i, e in enumerate(daten['handlung'], 1)
            for j, z in enumerate(e['text'].splitlines()[1:], 2)
            if routine_kopf(z, namen) or z in ('HANDLUNGSBEDARF', 'AUSGEBLIEBEN', 'VERSPÄTET', 'LÄUFT')]


def ampel_text(text, namen=None):
    """Unabhängige E4-Handrechnung aus dem Text, nicht aus dessen JSON-Ampel."""
    listen = {k: [] for k in ('handlungsbedarf', 'ausgeblieben', 'verspaetet', 'laeuft')}
    koepfe = dict(zip(('HANDLUNGSBEDARF', 'AUSGEBLIEBEN', 'VERSPÄTET', 'LÄUFT'), listen))
    gruppe = None
    if namen is None:
        namen = routine_namen()
    zeilen = text.splitlines()
    # lage_text hängt Status-Zeilen und Hinweise an. Vom echten Footer rückwärts
    # abtrennen; dieselben Wörter innerhalb eines Eintrags bleiben Folgezeilen.
    if zeilen and zeilen[-1].startswith('Rest-Risiko:'):
        zeilen.pop()
        while zeilen and (zeilen[-1].startswith(('OFFEN · ', 'HINWEIS · ')) or
                re.search(r' · letzter Lauf .* · Exit |^\S+ · noch nie gelaufen$', zeilen[-1])):
            zeilen.pop()
    for z in zeilen:
        if z in koepfe:
            gruppe = koepfe[z]
        elif z.startswith('Fall bearbeitet? Schließen mit `python scripts/worker_tafel.py fall-erledigt '):
            gruppe = None
        elif gruppe == 'handlungsbedarf':
            if routine_kopf(z, namen):
                listen[gruppe].append(norm(z))
            elif listen[gruppe]:
                listen[gruppe][-1] += '\n' + norm(z)
            else:
                raise ValueError('P-Ampel: Eintrag ohne Routine-Kopf: ' + z)
        elif any(z.startswith(p) for p in ('Fall bearbeitet?', 'HINWEIS', 'Kein Handlungsbedarf',
                    'OFFEN', 'Rest-Risiko:')) or re.search(r' · letzter Lauf .* · Exit |^\S+ · noch nie gelaufen$', z):
            gruppe = None
        elif gruppe is not None and z:
            listen[gruppe].append(norm(z))
    rot = any(re.match(r'^\S+ · (?:FEHLER|gestartet, kein Ergebnis) · ', z.splitlines()[0])
              for z in listen['handlungsbedarf'])
    ampel = 'rot' if rot else ('gelb' if any(listen[k] for k in
              ('handlungsbedarf', 'ausgeblieben', 'verspaetet')) else 'gruen')
    return {'listen': listen, 'ampel': ampel}


def wertung(hart, messbefunde):
    return {'status': 'bestanden' if hart else 'verfehlt',
            'komplett': bool(hart and not messbefunde), 'messbefunde': messbefunde}


def messwerte(k, m):
    """Nur Messgrößen; Quelltexte und DOM-Zeilen bleiben ohne Kürzung in roh.json.

    V13: A/B werden vollständig verglichen, erst die Beleg-Ausgabe zählt die
    Listen. V9: Rohbelege bleiben im eigenen _runtime-Ausgabeort. Keine Kappe.
    """
    if k == 'P-Ampel':
        return {'ampel_A': m['A']['ampel'], 'ampel_B': m['B']['ampel'], 'kopf': m['kopf'],
            'A_gleich_B': m['A'] == m['B'], 'dom_listen': m['dom_listen'],
            **({'frische': m['frische']} if 'frische' in m else {}),
            'listen': {name: {'A': len(werte), 'B': len(m['B']['listen'][name]),
                'datei': len(m['datei_listen'][name]), 'dom': len(m['dom_ist'][name]),
                'datei_gleich_A': m['datei_listen'][name] == werte,
                'dom_gleich_A': m['dom_ist'][name] == [dom_text(e) for e in werte]}
                for name, werte in m['A']['listen'].items()}}
    if k == 'P-Test':
        return {**{f: m[f] for f in ('alter_s', 'dom_ci', 'dom_quarantaene',
                    'datei_ci_gleich', 'datei_quar_gleich')},
            **({'ci_alter': m['ci_alter']} if 'ci_alter' in m else {}),
            'ci_zaehlung': m['ci']['zaehlung'],
            'quarantaene_zeilen': len(m['quarantaene']['datei_zeilen']) + len(m['quarantaene']['test_zeilen']),
            'quarantaene_dom_zeilen': len(m['quarantaene_dom_zeilen']),
            **{f: m[f] for f in ('quarantaene_roh_anzahl', 'quarantaene_defekte_anzahl',
                'quarantaene_anzahl_gleich', 'quarantaene_defekte_sichtbar') if f in m}}
    if k == 'P-Ausfall':
        return [{'fall': r['fall'], 'ok': r['ok'],
            'kacheln': len(r['kacheln']),
            'rot': sum(n['rot'] for n in r['kacheln']),
            'gelb': sum(n['gelb'] for n in r['kacheln']),
            **{f: r[f] for f in ('vergessen_zustand', 'unabhaengige_werte_gleich',
                'datei_fehlt', 'fehler_art_dom', 'andere_verfaerbt', 'ohne_alter', 'tafel') if f in r}}
            for r in m]
    if k == 'P-Esc':
        return {'N_F': m['N_F'], 'fenster_gemessen': len(m['fenster']),
            'erfuellt': {f: sum(f in r and bool(r[f]) for r in m['fenster'])
                for f in ('fokus', 'tab', 'ruecktab', 'zu', 'zurueck')}}
    if k == 'P-Chip':
        c = m['chip']
        return {'chips': len(c['chips']),
            'erfuellt': {f: sum(bool(r[f]) for r in c['chips']) for f in ('um', 'sicht', 'zurueck')},
            'auswahl_nach_reload_gleich': c['auswahl'] == c['nach_reload'],
            'auswahl_nach_auto_gleich': c['auswahl'] == m['nach_auto'],
            'dom_nach_reload_gleich': sorted(json.loads(c['auswahl'])) == c['dom_nach_reload'],
            'dom_nach_auto_gleich': sorted(json.loads(c['auswahl'])) == m['dom_auto']}
    if k == 'P-Z5':
        return m  # (c): vollständige Liste mit Fund-/Handlerzeilen und Einordnung.
    # Die übrigen Prüfungen liefern bereits Messwerte (Zeiten, Zahlen, Zustände),
    # keine Quell-/DOM-Listen. Vollständig erhalten, nie nach Größe abschneiden.
    return m


def kurzergebnis(obj, rohdatei):
    """Serialisierungs-Vertrag für Einzel- und Gesamtbeleg; Urteil unverändert."""
    kurz = {k: v for k, v in obj.items() if k not in ('messung', 'pruefungen')}
    kurz['rohdatei'] = str(rohdatei)
    if 'pruefungen' in obj:
        kurz['pruefungen'] = [kurzergebnis(r, rohdatei) for r in obj['pruefungen']]
    else:
        k = obj['kennung']
        kurz['soll'], kurz['messweg'] = PRUEFPLAN[k]
        if 'messung' in obj:
            kurz['messung'] = messwerte(k, obj['messung'])
    return kurz


def beleg_verdichten(pfad):
    """Vorhandenen versionierten Beleg verlustfrei nach _runtime auslagern.

    Nur Darstellung ändern: Zeit, Code-Hash und Urteile stammen aus dem alten
    Lauf, nicht aus dem jetzt laufenden Prüfer. Kein neuer Messlauf behauptet.
    """
    from cockpit_erzeuger import atomar
    pfad = pfad.resolve()
    basis = ROOT / 'docs/belege/cockpit_w3'
    rel = pfad.relative_to(basis)
    obj = json.loads(pfad.read_text(encoding='utf-8'))
    if 'rohdatei' in obj:
        raise ValueError('Beleg bereits verdichtet: ' + str(pfad))
    rohdatei = ROOT / '_runtime/w3/belege/vortest-roh' / rel
    rohdatei.parent.mkdir(parents=True, exist_ok=True)
    atomar(rohdatei, json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
    kurz = kurzergebnis(obj, rohdatei.relative_to(ROOT).as_posix())
    atomar(pfad, json.dumps(kurz, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
    return kurz


def reload_hart(starts, mess, alter_ok):
    """V5: Navigation ANFORDERN und Wert EINTRETEN getrennt beurteilen.

    c1 muss vor dem nächsten periodischen Termin anfordern; c2 darf vor
    seinem ersten V5-Termin keine Navigation anfordern. Kein 5-s-Hartlimit:
    der DOM-Wert darf bis 2×V5 nach dem Schließen brauchen (§2/§8).
    """
    if not alter_ok or not all(k in mess for k in ('a', 'c1', 'c2')):
        return False
    nav = mess['navigationen']
    if not nav['c1'] or not nav['c2']:
        return False
    close = mess['c1_close_epoch']
    return (mess['c1_vor_close_origin'] == starts['c1']
        and close <= nav['c1'][0] < starts['c1']/1000 + 2*V5
        and nav['c2'][0] >= starts['c2']/1000 + V5
        and mess['a']['seit_load_s'] <= 2*V5
        and mess['c2']['seit_load_s'] <= 2*V5
        and mess['c1']['epoch'] - close <= 2*V5)


def quar_dom_gleich(quar, zeilen):
    """§8 P-Test: jedes Feld jeder Zeile, keine bloße Pfad-Teilstringsuche."""
    erwartet = quar['datei_zeilen'] + quar['test_zeilen']
    return [{k: dom_text(v) for k, v in e.items()} for e in erwartet] == zeilen


def ampel_dom_gleich(erwartet, fakten):
    """Exakte Listen, einschließlich leerer Listen und ihrer Zuordnung."""
    titel = {'handlungsbedarf': 'Handlungsbedarf', 'ausgeblieben': 'Ausgeblieben',
             'verspaetet': 'Verspätet', 'laeuft': 'Läuft'}
    ist = {}
    form_ok = True
    for k, name in titel.items():
        feld = fakten[name]
        form_ok = form_ok and not (feld['texte'] if k == 'handlungsbedarf' else feld['zeilen'])
        ist[k] = ([dom_text(e['text']) for e in feld['zeilen']] if k == 'handlungsbedarf'
                  else [dom_text(e) for e in feld['texte']])
    return form_ok and ist == {k: [dom_text(e) for e in v] for k, v in erwartet.items()}, ist


def ci_dom_gleich(ci, fakten):
    """V12/§8: Zählung, jeder Lauf samt URL, jüngster aussagekräftiger Lauf."""
    def zelle(e):
        return {k: dom_text(str(v)) for k, v in e.items()}
    zahl = fakten['Zehn Läufe (V12)']['objekt']
    letzter = fakten['Jüngster abgeschlossener nicht übersprungener Lauf']
    letzter_ok = (letzter['wert'] == 'Quelle liefert dazu nichts' if ci['letzter_aussagekraeftiger'] is None
                  else letzter['objekt'] == zelle(ci['letzter_aussagekraeftiger']))
    return (zahl == zelle(ci['zaehlung']) and letzter_ok
            and not fakten['Läufe und Links']['texte']
            and fakten['Läufe und Links']['zeilen'] == [zelle(r) for r in ci['laeufe']])


def code_stand():
    # V9: Prüfer und alle direkt ausgeführten Produkt-/Darstellungsdateien binden.
    pfade = [ROOT / p for p in ('scripts/cockpit_erzeuger.py', 'scripts/cockpit_quellen.py',
        'scripts/worker_tafel.py', 'tools/cockpit/pruefen_e15.py', 'tools/cockpit/glance.yml')]
    pfade.extend(p for p in (ROOT / 'tools/cockpit/assets').rglob('*') if p.is_file())
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(pfade)}


def historie(belege):
    """Alle archivierten Haupt- UND Teil-Ergebnisse, auch verfehlte/offene."""
    zeilen = ['## Frühere Läufe (unverändert archiviert)', '',
              '| Ergebnis-Datei | Ergebnis | Ursache / Messbefunde |', '|---|---|---|']
    for p in sorted(belege.rglob('ergebnis.json')):
        rel = p.relative_to(belege)
        if rel.parts[0] not in ('archiv', 'ausfall-nachpruefung') and not rel.parts[0].startswith('wiedervorlagen-fix'):
            continue
        obj = json.loads(p.read_text(encoding='utf-8'))
        results = obj['pruefungen'] if 'pruefungen' in obj else [obj]
        status = '; '.join(f"{r['kennung']}: {r['status']}" for r in results)
        gruende = [r['grund'] for r in results if 'grund' in r]
        gruende.extend(str(r['messbefunde']) for r in results if r.get('messbefunde'))
        for r in results:
            if r['status'] == 'verfehlt':
                gruende.append(r['kennung'] + ': ' + json.dumps(r.get('messung'), ensure_ascii=False))
        # Rohmessungen bleiben in der verlinkten Datei; keine langen DOM-Kopien im Bericht.
        grund = '; '.join(gruende) if not any(r['status'] == 'verfehlt' for r in results) else 'Verfehlung: Einzelwerte/Ursache in verlinkter Rohdatei; ' + '; '.join(r['grund'] for r in results if 'grund' in r)
        ort = p.relative_to(ROOT).as_posix() if p.is_relative_to(ROOT) else str(p)
        zeilen.append(f"| `{ort}` (lokal, nicht versioniert) | {status} | {grund.replace('|', '/').replace(chr(10), ' ')} |")
    return zeilen


def rate_delta(a, b, ende=None):
    deltas = {}
    for k in ('core', 'graphql', 'search'):
        if (k == 'search' and ende is not None and ende >= a[k]['reset']
                and b[k]['reset'] > a[k]['reset']):
            # Runde 5: schon aufsummierte Fenster bleiben erhalten; nach einem
            # belegten Reset ist used der Verbrauch des neuen Fensters.
            deltas[k] = b[k]['used']
            continue
        # GitHub gibt bei unbenutztem search einen wandernden reset=jetzt+60
        # zurück. Vor Ablauf des ALTEN reset kann kein Zähler verborgen sein.
        unbenutzt = (k == 'search' and a[k]['used'] == b[k]['used'] == 0
                     and ende is not None and ende < a[k]['reset'])
        if (a[k]['reset'] != b[k]['reset'] and not unbenutzt) or b[k]['used'] < a[k]['used']:
            raise ValueError('Rate-Limit-Eimer zurückgesetzt: ' + k)
        deltas[k] = b[k]['used'] - a[k]['used']
    return deltas


def rate_verlauf(messungen):
    """Fensterweise Differenzen; kein über 60 s unbeobachtetes Fenster grün."""
    if len(messungen) < 2:
        raise ValueError('search: Anfangs-/Endmessung fehlt; nicht auswertbar')
    delta = dict.fromkeys(('core', 'graphql', 'search'), 0)
    for (ta, a), (tb, b) in pairwise(messungen):
        if tb - ta > SEARCH_FENSTER_S:
            raise ValueError(f'search: Messlücke {tb - ta:.1f} s > '
                             f'{SEARCH_FENSTER_S} s Fenster; nicht auswertbar')
        for k, wert in rate_delta(a, b, tb).items():
            delta[k] += wert
    return delta


def minuten(text):
    m = re.fullmatch(r'vor (?:(\d+) h )?(\d+) min', text)
    if not m:
        raise ValueError('Alterstext ungültig: '+text)
    return int(m[2]) + (int(m[1])*60 if m[1] else 0)


def ohne_alter(kacheln):
    return bool(kacheln) and all(n['keine'] and n['alter_anzahl'] == 0 for n in kacheln)


def unabhaengige_werte(daten):
    """f7/f8: Quell-Isolation messen, nicht das Weiterlaufen der Uhr.

    §4/V19: Alter ist abgeleitet und darf während des echten V2-Hängers
    eine Tagesgrenze überschreiten. Identität, Anzahl und Inhalte bleiben
    verglichen; nur Wiedervorlagen-Folgefelder und Alterswerte entfallen.
    Konsument: ausfall_wiedervorlagen; Regression test_cockpit_pruefen.
    """
    if isinstance(daten, dict):
        return {k: unabhaengige_werte(v) for k, v in daten.items()
                if k not in ('faellige_wiedervorlagen', 'hinweise',
                             'alter_tage', 'aelteste_idee_tage')}
    if isinstance(daten, list):
        return [unabhaengige_werte(v) for v in daten]
    return daten


def z5_funde(root):
    browser = re.compile(r'fetch\s*\(|XMLHttpRequest|sendBeacon|<form\b|\bmethod\s*:', re.I)
    python = re.compile(
        r'\bgh[\s\"\x27,]+issue[\s\"\x27,]+(?:comment|edit|close|create|label)\b|'
        r'\bgh[\s\"\x27,]+api[^\n]*(?:-X|--method)[\s\"\x27,]+(?:POST|PUT|PATCH|DELETE)\b|'
        r'(?:urlopen|Request|requests\.(?:post|put|patch|delete))\([^\n]*(?:data\s*=|method\s*=\s*[\x27\"](?:POST|PUT|PATCH|DELETE))', re.I)
    funde = {'browser_konfiguration': [], 'python': [], 'schaltflaechen': [], 'schaltflaechen_mit_wirkung': []}
    # Gelesene Handler: nur Darstellung/Navigation und lokaler Browser-Speicher.
    # Unbekannte Treffer bleiben laut ungeprüft und verfehlen (c), nie automatisch grün.
    gelesen = (
        ('<button type="button" class="x"', "if (x) { dashboard.toggle", 'Browser-Auswahl entfernen'),
        ("element('button', 'pre'", 'if (pre) dashboard.preset', 'Browser-Auswahl voreinstellen'),
        ("element('button', 'btn'", "katbtn.addEventListener('click'", 'Katalog ein-/ausklappen'),
        ("element('button', 'chip'", 'if (chip) { dashboard.toggle', 'Browser-Auswahl umschalten'),
        ("katbtn.addEventListener('click'", "katbtn.addEventListener('click'", 'Katalog ein-/ausklappen'),
        ("d.addEventListener('click'", "d.addEventListener('click'", 'Navigation/Fenster und Browser-Auswahl'))
    js = root / 'tools/cockpit/assets/cockpit.js'
    handler = js.read_text(encoding='utf-8').splitlines() if js.exists() else []
    knopf = re.compile(r'<button\b|element\(\s*[\x27"]button[\x27"]|onclick\b|addEventListener\(\s*[\x27"]click[\x27"]')
    for p in (root / 'tools/cockpit').rglob('*'):
        if p.suffix in ('.js', '.css', '.yml', '.yaml', '.html'):
            for n, z in enumerate(p.read_text(encoding='utf-8').splitlines(), 1):
                if browser.search(z):
                    funde['browser_konfiguration'].append(f'{p.relative_to(root)}:{n}: {z}')
                if knopf.search(z):
                    klassifikation = [(h, art) for muster, h, art in gelesen if muster in z]
                    hs = [(i, s, art) for h, art in klassifikation for i, s in enumerate(handler, 1) if h in s]
                    ok = len(hs) == 1 and p.relative_to(root).as_posix() in (
                        'tools/cockpit/assets/cockpit.js', 'tools/cockpit/glance.yml')
                    row = {'fundstelle': f'{p.relative_to(root)}:{n}', 'zeile': z,
                           'handler': [f'tools/cockpit/assets/cockpit.js:{i}: {s}' for i, s, _ in hs],
                           'einordnung': hs[0][2] if ok else 'ungeprüft; Wirkung nicht ausgeschlossen'}
                    funde['schaltflaechen'].append(row)
                    if not ok:
                        funde['schaltflaechen_mit_wirkung'].append(row)
    for name in ('cockpit_erzeuger.py', 'cockpit_quellen.py'):
        p = root / 'scripts' / name
        for n, z in enumerate(p.read_text(encoding='utf-8').splitlines(), 1):
            if python.search(z):
                funde['python'].append(f'{p.relative_to(root)}:{n}: {z}')
    return funde


class Probe:
    def __init__(self, ziel, belege):
        self.ziel, self.belege = ziel.resolve(), belege.resolve()
        erlaubt = (ROOT / '_runtime/w3/probe').resolve()
        if not self.ziel.is_relative_to(erlaubt) or self.ziel == erlaubt:
            raise ValueError('V9: eigener Unterordner von _runtime/w3/probe erforderlich')
        if not self.belege.is_relative_to((ROOT / '_runtime/w3/belege/e15').resolve()):
            raise ValueError('Belege außerhalb des eigenen Ausgabeorts')
        if os.environ.get('KS_ABLAGE_ORDNER'):
            raise ValueError('V9: KS_ABLAGE_ORDNER muss ungesetzt sein')
        self.env = dict(os.environ, KS_COCKPIT_ORDNER=str(self.ziel), KS_COCKPIT_PORT='8081',
                        PYTHONIOENCODING='utf-8', GH_PROMPT_DISABLED='1', GH_PAGER='cat')
        self.env.pop('KS_ABLAGE_ORDNER', None)
        self.ergebnisse = {}
        self.stand = code_stand()

    def meta(self):
        return {'code_sha256': self.stand, 'probe': str(self.ziel), 'cwd': str(ROOT)}

    def speichern(self, k, name, obj):
        p = self.belege / k / name
        p.parent.mkdir(parents=True, exist_ok=True)
        if name == 'ergebnis.json':
            obj = dict(obj, **self.meta())
            rohtext = json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n'
            # V9: unveränderlicher Rohbeleg; Archivieren eines Ergebnisses oder
            # ein späterer Lauf darf dessen Verweis nicht auf neue Daten lenken.
            rohdatei = self.belege / 'rohdaten' / (hashlib.sha256(rohtext.encode('utf-8')).hexdigest()+'.json')
            rohdatei.parent.mkdir(parents=True, exist_ok=True)
            self.ce.atomar(rohdatei, rohtext)
            obj = kurzergebnis(obj, rohdatei.relative_to(ROOT).as_posix())
        if isinstance(obj, str):
            self.ce.atomar(p, obj)
        else:
            self.ce.atomar(p, json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n')

    def ergebnis(self, k, hart, messung, messbefunde=()):
        obj = dict(kennung=k, zeit=datetime.now(timezone.utc).isoformat(),
                   messung=messung, **wertung(hart, list(messbefunde)))
        self.ergebnisse[k] = obj
        self.speichern(k, 'ergebnis.json', obj)
        print(json.dumps({k:v for k,v in obj.items() if k != 'messung'}, ensure_ascii=True), flush=True)

    def aufruf(self, args, k, name, budget=V2):
        beginn = time.time()
        p = subprocess.run(args, cwd=ROOT, env=self.env, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, encoding='utf-8', timeout=budget, **verborgen_kwargs())
        self.speichern(k, name + '.json', {'args': args, 'exit': p.returncode,'beginn_epoch':beginn,'ende_epoch':time.time(),
                        'stdout': p.stdout, 'stderr': p.stderr})
        p.check_returncode()
        return p.stdout

    def huellen(self):
        return {q: json.loads((self.ziel / 'assets/daten' / (q + '.json')).read_text(encoding='utf-8'))
                for q in self.ce.QUELLEN}

    def sammler(self, name):
        self.aufruf([sys.executable, 'scripts/cockpit_erzeuger.py', *self.ce.QUELLEN],
                     'P-gh-Last', name, WELLEN * V2 + V2)
        # Auftrag 3e: kein stiller sofortiger Voll-Retry bei GitHub-5xx.
        # Nur betroffene Prüfungen später mit --nur wiederholen (≥5 min,
        # höchstens drei Wiederholungen, BAUCH); das steuert der Aufrufer.
        return self.huellen()

    def fakten(self, page, selector):
        """Gerenderte Fakten lesen: keine JSON-Datei als Ersatz für DOM-Treue."""
        rows = page.locator(selector + ' .facts > div').evaluate_all('''ns=>ns.map(n=>{
          const dl = d=>Object.fromEntries([...d.querySelectorAll(':scope > dt')].map(t=>{
            const v=t.nextElementSibling,a=v.querySelector('a[href]');
            return [t.textContent.trim(),a?a.getAttribute('href'):v.textContent.trim().replace(/\\s+/g,' ')];}));
          const lis=[...n.querySelectorAll(':scope > ul > li')];
          const leer=lis.length===1&&!lis[0].querySelector('dl')&&lis[0].textContent.trim()==='Keine Einträge.';
          const obj=n.querySelector(':scope > dl');
          return {titel:n.querySelector(':scope > span').textContent.trim(),
            objekt:obj?dl(obj):null,
            zeilen:lis.filter(l=>l.querySelector('dl')).map(l=>dl(l.querySelector('dl'))),
            texte:leer?[]:lis.filter(l=>!l.querySelector('dl')).map(l=>l.textContent.trim()),
            wert:n.querySelector(':scope > p,:scope > b')?.textContent.trim()};})''')
        if len({r['titel'] for r in rows}) != len(rows):
            raise ValueError('Doppelte Fakten-Titel im DOM: ' + selector)
        return {r['titel']: r for r in rows}

    def direkt(self, suffix):
        anfang = {}
        commands = {
            'wartende': [sys.executable, 'scripts/wartet_liste.py'],
            'halte': [sys.executable, 'scripts/halte_tafel.py', 'offen'],
            'wiedervorlagen': [sys.executable, 'scripts/park_wiedervorlage.py', '--json', '--alle'],
            'routinen': [sys.executable, 'scripts/worker_tafel.py', 'lage'],
            'tests_ci': ['gh', 'run', 'list', '--workflow', 'ks-tests-pc.yml', '--limit', '10',
                         '--json', 'createdAt,conclusion,status,displayTitle,url'],  # V12
        }
        def lesen(item):
            q, cmd = item
            try:
                anfang[q] = time.time()
                return q, self.aufruf(cmd, 'P-Z2' if q in ('wartende', 'halte', 'wiedervorlagen')
                    else ('P-Ampel' if q == 'routinen' else 'P-Test'), suffix + '-' + q)
            except (OSError, subprocess.SubprocessError) as exc:
                # Ein externer Leser-Ausfall ist kein Beweis einer DOM-Abweichung.
                return q, {'fehler': f'{type(exc).__name__}: {exc}'}
        with ThreadPoolExecutor(max_workers=4) as pool:  # V3: schonender Fächer
            daten = dict(pool.map(lesen, commands.items()))
        daten['beginn_epoch'] = anfang['routinen']
        daten['quarantaene'] = (ROOT / 'scripts/testgate_ausnahmen.txt').read_text(encoding='utf-8')
        self.speichern('P-Test', suffix + '-quarantaene.txt', daten['quarantaene'])
        return daten

    def ampel_kollisionsprobe(self):
        """Einmal je Lauf; getrennte JSON-Einträge zeigen Text-Kollisionen."""
        try:
            roh = self.aufruf([sys.executable, 'scripts/worker_tafel.py', 'lage', '--json'],
                              'P-Ampel', 'mehrdeutigkeit')
            funde = ampel_mehrdeutig(json.loads(roh), routine_namen())
            if funde:
                self.offen('P-Ampel', 'E212: mehrdeutige Folgezeile: ' + '; '.join(funde))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            self.offen('P-Ampel', 'E212: Kollisionsprobe fehlgeschlagen: ' + str(exc))

    def ci_alter(self, page, ci):
        """E116: tatsächlich gezeigtes Laufalter zweimal lesen (V15/V19)."""
        from playwright.sync_api import TimeoutError as BrowserTimeout
        letzter = ci['letzter_aussagekraeftiger']
        if letzter is None:
            ok = page.locator('#p-te_ci .ks-laufalter').count() == 0
            return {'ok': ok, 'grund': 'Kein aussagekräftiger Lauf; kein Laufalter erwartet'}
        loc = page.locator('#p-te_ci .ks-laufalter')
        script = 'n=>({zeit:n.dataset.laufzeit,text:n.textContent,jetzt:Date.now()})'
        a = loc.evaluate(script)
        # V19 zeigt Minuten, V15 aktualisiert spätestens alle 60 s:
        # bis nächste Minute + V15, vorhandenes V2=120 s als Messbudget.
        gewachsen = True
        try:
            page.wait_for_function('s=>document.querySelector("#p-te_ci .ks-laufalter").textContent!==s',
                                   arg=a['text'], timeout=V2 * 1000)
        except BrowserTimeout:
            gewachsen = False  # stehende Uhr ist ein Soll-Verfehlen, kein Abbruch anderer Prüfungen
        b = loc.evaluate(script)
        def stimmt(r):
            alter = r['jetzt'] / 1000 - datetime.fromisoformat(r['zeit']).timestamp()
            # V15: DOM-Uhr darf höchstens einen Takt hinter der Echtzeit liegen.
            return (r['zeit'] == letzter['zeit'] and
                    max(0, int((alter - V15) // 60)) <= minuten(r['text']) <= max(0, int(alter // 60)))
        ok = gewachsen and stimmt(a) and stimmt(b) and minuten(b['text']) > minuten(a['text'])
        return {'ok': ok, 'vorher': a, 'nachher': b,
                'wachstum_min': minuten(b['text']) - minuten(a['text'])}

    @contextmanager
    def glance(self, exe):
        # V9: keine fremde Instanz auf 8081 irrtümlich als eigene Probe lesen.
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',8081))
        logpfad = self.ziel / 'glance.log'
        with logpfad.open('w', encoding='utf-8') as log:
            p = subprocess.Popen([str(exe), '--config', str(self.ziel / 'glance/glance.yml')],
                cwd=self.ziel, env=self.env, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                **verborgen_kwargs())
            try:
                ende = time.monotonic() + V2
                while True:
                    if p.poll() is not None:
                        raise RuntimeError(logpfad.read_text(encoding='utf-8'))
                    try:
                        with urlopen('http://127.0.0.1:8081/', timeout=V2) as r:
                            if r.status == 200:
                                break
                    except URLError:
                        if time.monotonic() >= ende:
                            raise
                        time.sleep(POLL)
                yield p
            finally:
                if p.poll() is None:
                    p.terminate()
                p.wait(timeout=V2)
                self.speichern('infrastruktur', 'glance-ende.json', {'pid': p.pid, 'exit': p.returncode})

    def laden(self, page, slug='uebersicht'):
        page.goto('http://127.0.0.1:8081/' + slug, wait_until='load', timeout=V2 * 1000)
        page.wait_for_function("document.querySelectorAll('.teil').length>=57 && document.querySelector('#ks-kopfzahlen .k')", timeout=V2 * 1000)
        return page.evaluate('performance.now()/1000')  # inklusive dynamischem DOM

    def vergleich(self, page, a, b, h):
        gruppen = {'P-Z2': ('wartende','halte','wiedervorlagen'),
                   'P-Ampel': ('routinen',), 'P-Test': ('tests_ci','tests_quarantaene')}
        for k, quellen in gruppen.items():
            if k in self.ergebnisse:
                continue
            fehler = []
            for q in quellen:
                for seite, daten in (('A', a), ('B', b)):
                    if q in daten and isinstance(daten[q], dict):
                        fehler.append(f'{q} {seite}: {daten[q]["fehler"]}')
                if q in h and h[q]['zustand'] != 'ok':
                    fehler.append(f'{q} Sammler: {h[q]["fehler"]}')
            if fehler:
                self.offen(k, '; '.join(fehler))
        def zahlen(d):
            halte = self.cq.halte_parse(d['halte'])
            return [len(json.loads(d['wartende'])), len(halte['handgriffe']),
                sum(e['art'] == 'review_faellig' for e in json.loads(d['wiedervorlagen'])['eintraege']), len(halte['protokolle'])]
        if 'P-Z2' not in self.ergebnisse:
            za, zb = zahlen(a), zahlen(b)
            kopf = page.locator('#ks-kopfzahlen .k b').all_text_contents()
            if za == zb:
                self.ergebnis('P-Z2', kopf == list(map(str, za)), {'A': za, 'B': zb, 'kopf': kopf})
        if 'P-Ampel' not in self.ergebnisse:
            try:
                index = json.loads((self.ziel / 'assets/daten/index.json').read_text(encoding='utf-8'))
                dom_stand = page.locator('.ks-sammler').get_attribute('data-sammler')
                stand = index['sammler_lauf_um']
                frisch = datetime.fromisoformat(stand).timestamp() > a['beginn_epoch']
                if dom_stand != stand or not frisch:
                    self.offen('P-Ampel', f'E207: Sammlerstand nicht nach A oder Seite abgekoppelt: '
                               f'A beginn_epoch={a["beginn_epoch"]}, index={stand}, DOM={dom_stand}')
            except (OSError, ValueError, KeyError, TypeError) as exc:
                self.offen('P-Ampel', 'E207: Frische-Nachweis nicht lesbar: ' + str(exc))
        ra = ampel_text(a['routinen']) if 'P-Ampel' not in self.ergebnisse else None
        rb = ampel_text(b['routinen']) if 'P-Ampel' not in self.ergebnisse else None
        if 'P-Ampel' not in self.ergebnisse and ra == rb:
            d = h['routinen']['daten']
            listen = {k: [norm(e['text'] if k == 'handlungsbedarf' else e) for e in d[k]] for k in ra['listen']}
            dom = page.locator('#ks-ampel').inner_text()
            fakten = self.fakten(page, '#p-ro_meld')
            dom_listen, ist = ampel_dom_gleich(ra['listen'], fakten)
            self.ergebnis('P-Ampel', listen == ra['listen'] and d['gesamt_ampel'] == ra['ampel']
                and ra['ampel'].upper() in dom and dom_listen,
                 {'A': ra, 'B': rb, 'datei_listen': listen, 'kopf': dom, 'dom_listen': dom_listen,'dom_ist':ist,
                  'frische': {'beginn_epoch': a['beginn_epoch'], 'sammler_lauf_um': stand, 'dom': dom_stand}})
        if ('P-Test' not in self.ergebnisse and json.loads(a['tests_ci']) == json.loads(b['tests_ci'])
                and a['quarantaene'] == b['quarantaene']):
            ci = self.cq.ci_parse(json.loads(a['tests_ci']))
            # §8 P-Test/V13: unabhängiges Soll aus ALLEN aktiven Rohzeilen,
            # nicht aus dem Produkt-Parser (auch defekte/doppelte Zeilen zählen).
            erwartet = sum(bool(z.strip()) and not z.lstrip().startswith('#')
                           for z in a['quarantaene'].splitlines())
            quar = h['tests_quarantaene']['daten']
            defekte = h['tests_quarantaene']['defekte_anzahl']
            ages = page.locator('#p-te_ci,#p-te_quar').evaluate_all('(ns)=>ns.map(n=>(Date.now()-Date.parse(n.dataset.erzeugt))/1000)')
            ci_fakten = self.fakten(page, '#p-te_ci')
            dom_ci = ci_dom_gleich(ci, ci_fakten)
            ci_alter = self.ci_alter(page, ci)
            zeilen = page.locator('.mdl[id^="m-q-"] .mdl-body > dl.kv').evaluate_all('''ns=>ns.map(n=>
                Object.fromEntries([...n.querySelectorAll('dt')].map(d=>[d.textContent.trim(),
                d.nextElementSibling.textContent.trim().replace(/\\s+/g,' ')])))''')
            dom_quar = quar_dom_gleich(quar, zeilen)
            hinweise = page.locator('#p-te_quar .ks-fehler').all_text_contents()
            defekte_sichtbar = defekte == 0 or (
                f'Quarantäne unvollständig: {defekte} defekte Zeilen.' in hinweise)
            anzahl_gleich = len(zeilen) + defekte == erwartet
            self.ergebnis('P-Test', ci == h['tests_ci']['daten']
                and anzahl_gleich and defekte_sichtbar
                and max(ages) <= FRISCHE and dom_ci and dom_quar and ci_alter['ok'],
                {'ci': ci, 'quarantaene': quar, 'alter_s': ages, 'dom_ci': dom_ci, 'dom_quarantaene': dom_quar,
                   'quarantaene_roh_anzahl': erwartet, 'quarantaene_defekte_anzahl': defekte,
                   'quarantaene_anzahl_gleich': anzahl_gleich, 'quarantaene_defekte_sichtbar': defekte_sichtbar,
                   'quarantaene_dom_zeilen':zeilen,
                   'datei_ci_gleich':ci == h['tests_ci']['daten'],
                   'datei_quar_gleich':len(quar['datei_zeilen']) + len(quar['test_zeilen']) + defekte == erwartet,
                    'ci_dom_fakten':ci_fakten, 'ci_alter': ci_alter})

    def fenster_chips(self, page, h):
        dom_ladezeit = self.laden(page)
        actual, expected = page.locator('.mdl').count(), fenster_erwartet(h)
        ladezeit = page.evaluate('performance.getEntriesByType("navigation")[0].loadEventEnd/1000')
        rows = page.evaluate('''() => {
          document.querySelectorAll('.ber').forEach(n=>n.open=true);
          return [...document.querySelectorAll('.mdl')].map(m=>{
            const a=document.querySelector('a[href="#'+m.id+'"]');
            if(!a)return {id:m.id,fehler:'Anker fehlt'};
            a.focus();a.click();const offen=m.classList.contains('open');
            const fokus=document.activeElement===m.querySelector('.mdl-x');
            const fs=[...m.querySelectorAll('a[href]:not([tabindex="-1"]),button:not([disabled]),[tabindex="0"]')];
            fs.at(-1).focus();document.dispatchEvent(new KeyboardEvent('keydown',{key:'Tab',bubbles:true}));
            const tab=document.activeElement===fs[0];
            document.dispatchEvent(new KeyboardEvent('keydown',{key:'Tab',shiftKey:true,bubbles:true}));
            const ruecktab=document.activeElement===fs.at(-1);
            document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));
            return {id:m.id,offen,fokus,tab,ruecktab,zu:!m.classList.contains('open'),zurueck:document.activeElement===a};
          });}''')
        self.speichern('P-145', 'fenster.json', rows)
        self.ergebnis('P-145', actual == expected and all(r.get('offen') and r.get('zu') for r in rows),
            {'N_F': actual, 'N_erwartet': expected, 'ladezeit_s': ladezeit,
             'dynamisches_dom_bereit_s': dom_ladezeit,
             'hinweis': 'load misst das HTML-Skelett; dynamisches DOM separat gemessen'},
            [] if ladezeit <= 5 else [f'§8 BAUCH: load {ladezeit} s > 5 s'])
        self.ergebnis('P-Esc', actual == expected and all(all(r.get(k) for k in
            ('fokus', 'tab', 'ruecktab', 'zu', 'zurueck')) for r in rows), {'N_F': actual, 'fenster': rows})
        self.treue(page)
        self.laden(page, 'mein-dashboard')
        page.wait_for_function("document.querySelectorAll('.chip').length===57")
        chips = page.evaluate('''() => [...document.querySelectorAll('.chip')].map(c=>{
          const vorher=c.getAttribute('aria-pressed');c.click();
          const um=c.getAttribute('aria-pressed')!==vorher;
          const sicht=!!document.querySelector('#dgrid [data-id="'+c.dataset.id+'"]')===(vorher==='false');
          c.click();return {id:c.dataset.id,um,sicht,zurueck:c.getAttribute('aria-pressed')===vorher};})''')
        page.locator('.pre').first.click()
        auswahl = page.evaluate("localStorage.getItem('ks_w1_r5b_auswahl_v1')")
        self.laden(page, 'mein-dashboard')
        return {'chips': chips, 'auswahl': auswahl,
                'nach_reload':page.evaluate("localStorage.getItem('ks_w1_r5b_auswahl_v1')"),
                'dom_nach_reload':page.locator('#dgrid .teil').evaluate_all('ns=>ns.map(n=>n.dataset.id).sort()'),
                 'start_origin': self.lesen_nach_navigation(page, 'performance.timeOrigin')}

    def treue(self, page):
        teile = page.locator('.teil').evaluate_all('ns=>ns.map(n=>({id:n.dataset.id,bereich:n.dataset.area,fehlt:n.hasAttribute("data-fehlt")}))')
        echte = [n for n in teile if not n['fehlt']]
        self.ergebnis('P-Treue', len(echte) == len({n['id'] for n in echte}) == 57
            and len({n['bereich'] for n in echte}) == page.locator('.ber').count() == 12
            and not any(n['fehlt'] for n in teile),
            {'bereiche': page.locator('.ber').count(), 'teile': len(echte),
             'platzhalter': [n['id'] for n in teile if n['fehlt']]})

    def lesen_nach_navigation(self, page, ausdruck):
        """Nur lesende Messungen: V5-Neuladen ist ein Messfall, kein Abbruch."""
        # V2: bestehende 120-s-Ladegrenze auch für die Browser-Systemgrenze;
        # kein Ersatzwert und keine eigene Wiederholungszahl. V5 kann den
        # Kontext während JEDER Lesung zerstören: nach load erneut lesen.
        ende = time.monotonic() + V2
        while True:
            try:
                return page.evaluate(ausdruck)
            except self.pw_error as exc:
                if 'Execution context was destroyed' not in str(exc):
                    raise
                rest = min(V2, ende - time.monotonic())  # Gleitkomma-Rest nie über V2
                if rest <= 0:
                    raise
                print(json.dumps({'messfall': 'V5 Navigation', 'wiederholung': ausdruck,
                    'grund': str(exc), 'ladegrenze': 'V2', 'rest_s': rest}, ensure_ascii=True), flush=True)
                page.wait_for_load_state('load', timeout=rest * 1000)

    def browserwert(self, page, origin, pfad):
        """P-Browser: nach Navigation nur den aktuellen Dateiwert akzeptieren."""
        data = self.lesen_nach_navigation(page, '''() => ({origin:performance.timeOrigin,wert:document.querySelector('#p-w_kpi .num')?.textContent})''')
        erwartet = str(json.loads(pfad.read_text(encoding='utf-8'))['daten']['anzahl'])
        if data['origin'] != origin and data['wert'] == erwartet:
            return data
        return None

    def zeitproben(self, context, chip_page, chip):
        pfad = self.ziel / 'assets/daten/wartende.json'
        original = json.loads(pfad.read_text(encoding='utf-8'))
        pages = {k: context.new_page() for k in ('a', 'c1', 'c2')}
        starts, mess = {}, {'navigationen': {k: [] for k in pages}}
        for k, p in pages.items():
            self.laden(p); starts[k] = self.lesen_nach_navigation(p, 'performance.timeOrigin')
            # Lesende Beobachtung des Navigationsauftrags: ein asynchrones
            # reload() kann nicht zwischen Esc und timeOrigin-Lesung verschwinden.
            def navigation(request, kennung=k):
                if request.is_navigation_request() and request.frame == pages[kennung].main_frame:
                    mess['navigationen'][kennung].append(time.time())
            p.on('request', navigation)
        start = time.monotonic()
        changed, opened, closed = False, set(), set()
        ages, ticks = [], []
        naechste_lesung = 0
        # §8 Probe-Zeiten c2: offen 1min, Änderung 2min, zu 3min;
        # c1: offen 4min, Änderung 4,5min, zu 5,5min. Keine Soll-Umdeutung.
        # §8: c1 schließt bei 330 s und hat DANACH volle 2×V5 zum Eintreten.
        # Kein globaler 600-s-Deckel für ein erst später beginnendes Soll.
        ende = start + 330 + 2 * V5
        while time.monotonic() <= ende:
            t = time.monotonic() - start
            if 'c2' in opened and 'c2' not in closed and t >= naechste_lesung:
                sample = pages['c2'].locator('#p-w_kpi').evaluate('n=>({text:n.querySelector(".ks-alter").textContent,erzeugt:n.dataset.erzeugt,jetzt:Date.now()})')
                sample['t_s'] = t
                if not ticks or sample['text'] != ticks[-1]['text']:
                    sample['verzug_s'] = sample['jetzt']/1000-datetime.fromisoformat(sample['erzeugt']).timestamp()-minuten(sample['text'])*60
                ticks.append(sample)
                naechste_lesung = t+15  # §8/V15 Messabstand 15 s
            if t >= 60 and 'c2' not in opened:
                self.open_first(pages['c2']); opened.add('c2')
                ages.append({'t':t,'text':pages['c2'].locator('#p-w_kpi .ks-alter').inner_text()})
            if t >= 120 and not changed:
                h = json.loads(json.dumps(original)); h['daten']['anzahl'] = 150015
                self.ce.json_schreiben(pfad,h); changed = True
            if 'c2' in opened and t >= ages[0]['t']+120 and 'c2' not in closed:
                ages.append({'t':t,'text':pages['c2'].locator('#p-w_kpi .ks-alter').inner_text()})
                pages['c2'].keyboard.press('Escape'); closed.add('c2')
                mess['c2_close_origin'] = self.lesen_nach_navigation(pages['c2'], 'performance.timeOrigin')
            if t >= 240 and 'c1' not in opened:
                self.open_first(pages['c1']); opened.add('c1')
            if t >= 270 and 'change_c1' not in closed:
                h = json.loads(json.dumps(original)); h['daten']['anzahl'] = 150027
                self.ce.json_schreiben(pfad,h); closed.add('change_c1')
            if t >= 330 and 'c1' not in closed:
                mess['c1_vor_close_origin'] = self.lesen_nach_navigation(pages['c1'], 'performance.timeOrigin')
                mess['c1_close_epoch'] = time.time()
                pages['c1'].keyboard.press('Escape'); closed.add('c1'); mess['c1_close_t'] = t
                ende = time.monotonic() + 2 * V5  # volle Frist ab tatsächlichem Schließen
            for k,p in pages.items():
                if k in mess or (k == 'c1' and 'c1' not in closed):
                    continue
                data = self.browserwert(p, starts[k], pfad)
                # §8 P-Browser: exakt der JETZT in der Probe-Datei stehende Wert,
                # nicht irgendein früherer Wert. c1 muss Änderung 150027 zeigen.
                if data is not None and changed:
                    mess[k] = {'t_s':t, **data, 'epoch':time.time(), 'seit_load_s':(time.time()*1000-starts[k])/1000}
            if 'chip_auto' not in mess and self.lesen_nach_navigation(chip_page, 'performance.timeOrigin') != chip['start_origin']:
                chip_page.wait_for_function("document.querySelectorAll('.chip').length===57")
                mess['chip_auto'] = chip_page.evaluate("localStorage.getItem('ks_w1_r5b_auswahl_v1')")
                mess['chip_dom'] = chip_page.locator('#dgrid .teil').evaluate_all('ns=>ns.map(n=>n.dataset.id).sort()')
            if all(k in mess for k in pages) and 'chip_auto' in mess:
                break
            chip_page.wait_for_timeout(1000)  # fortlaufende Messung; echte Zeit ist Prüfziel
        self.ce.json_schreiben(pfad,original)
        alter_ok = len(ages) == 2 and ages[1]['t']-ages[0]['t'] >= 120 and minuten(ages[1]['text']) > minuten(ages[0]['text'])
        hart = reload_hart(starts, mess, alter_ok)
        befunde = []
        for sample in ticks[1:]:
            if 'verzug_s' in sample and sample['verzug_s'] > V15+15:
                befunde.append(f"V15 BAUCH Minutensprung: {sample['verzug_s']} s")
        if 'a' in mess and mess['a']['seit_load_s'] > V5+5:
            befunde.append(f"V5 BAUCH a: {mess['a']['seit_load_s']} s")
        if 'c1' in mess and mess['c1']['t_s']-mess['c1_close_t'] > 5:
            befunde.append(f"§8 BAUCH c1: {mess['c1']['t_s']-mess['c1_close_t']} s")
        self.ergebnis('P-Reload',hart,{'starts':starts,'messungen':mess,'alter':ages,'uhr_lesungen':ticks},befunde)
        self.ergebnis('P-Browser',all(k in mess for k in pages),mess)
        self.ergebnis('P-Chip',len(chip['chips']) == 57 and all(all(r[k] for k in ('um','sicht','zurueck')) for r in chip['chips'])
            and chip['auswahl'] == chip['nach_reload'] == mess.get('chip_auto')
            and sorted(json.loads(chip['auswahl'])) == chip['dom_nach_reload'] == mess.get('chip_dom'),
            {'chip':chip,'nach_auto':mess.get('chip_auto'),'dom_auto':mess.get('chip_dom')})
        for p in pages.values():
            p.close()

    @staticmethod
    def open_first(page):
        page.evaluate("document.querySelectorAll('.ber').forEach(n=>n.open=true);document.querySelector('a.mo[href^=\"#m-\"]').click()")

    def ausfall(self,page):
        originals = self.huellen()
        ip = self.ziel/'assets/daten/index.json'
        index = json.loads(ip.read_text(encoding='utf-8'))
        result = []
        fresh = datetime.now(timezone.utc).isoformat()
        # V6: andere Quellen frisch/gesund, Dienste getrennt neutralisieren.
        for q,h in originals.items():
            h = json.loads(json.dumps(h)); h.update(zustand='ok',erzeugt_um=fresh,fehler=None)
            if q == 'system' and h['daten']:
                for d in h['daten']['dienste']:
                    d['lage'] = 'oben'
            if q == 'leistung' and h['daten']:
                for d in h['daten']['ziele']:
                    d['oben'] = True
            self.ce.json_schreiben(self.ziel/'assets/daten'/(q+'.json'),h)
        pfad = self.ziel/'assets/daten/wartende.json'
        basis = json.loads(pfad.read_text(encoding='utf-8'))
        try:
            for f in range(1,7):
                h = json.loads(json.dumps(basis))
                idx = dict(index,sammler_lauf_um=datetime.now(timezone.utc).isoformat())
                if f == 1:
                    # W2 f1/§8: echte fehlende Quell-Datei, keine Exit-Attrappe.
                    # Eigene nie versionierte V9-Probe-Datei; finally stellt sie wieder her.
                    pfad.unlink()
                    h.update(zustand='ausgefallen', erzeugt_um=None, daten=None)
                elif f <= 3:
                    h.update(zustand='ausgefallen',fehler={'art':('fehlt','ungueltig','exit')[f-1],'text':'E15 f'+str(f),'seit':fresh})
                    if f == 2:
                        # §8 f1/f2: tatsächlich frischer Sammler-Ort, nie gut gelaufen.
                        ziel = self.ziel/('erstlauf-f'+str(f))
                        code = "print('kein JSON')"
                        h = self.ce.sammeln_quelle('wartende',[sys.executable,'-c',code],ziel)
                        self.speichern('P-Ausfall','f'+str(f)+'-sammler.json',h)
                elif f in (4,5):
                    h['erzeugt_um'] = (datetime.now(timezone.utc)-timedelta(minutes=35 if f == 4 else 65)).isoformat()
                else:
                    idx['sammler_lauf_um'] = (datetime.now(timezone.utc)-timedelta(minutes=65)).isoformat()
                if f != 1:
                    self.ce.json_schreiben(pfad,h)
                self.ce.json_schreiben(ip,idx)
                ende = time.monotonic()+V2
                while True:
                    self.laden(page)
                    seen = page.locator('.teil[data-quelle="wartende"]').evaluate_all('(ns)=>ns.map(n=>({z:n.dataset.zustand,t:n.dataset.erzeugt}))')
                    if seen and all(s['z'] == h['zustand'] and s.get('t') == h['erzeugt_um'] for s in seen):
                        break
                    if time.monotonic() > ende:
                        raise ValueError('V8: Ausfall-Attrappe nicht übernommen')
                snap = page.locator('.teil').evaluate_all('''ns=>ns.map(n=>({id:n.dataset.id,q:n.dataset.quelle,rot:n.classList.contains('ks-rot'),gelb:n.classList.contains('ks-alt'),alter:n.querySelector('.ks-alter')?.textContent,alter_anzahl:n.querySelectorAll('.ks-alter').length,keine:n.textContent.includes('noch keine Daten')}))''')
                target = [n for n in snap if n['q'] == 'wartende']
                others = [n for n in snap if n['q'] != 'wartende' and (n['rot'] or n['gelb'])]
                kopf = page.locator('.ks-sammler-text').inner_text()
                ok = not others and all(n['rot'] if f in (1,2,3,5) else (n['gelb'] and not n['rot'] if f == 4 else not n['gelb'] and not n['rot']) for n in target)
                if f <= 2:
                    ok = ok and ohne_alter(target)
                extra = {}
                if f == 1:
                    arten = page.locator('.teil[data-quelle="wartende"] .ks-fehler').all_text_contents()
                    extra = {'datei_fehlt': not pfad.exists(), 'fehler_art_dom': arten,
                             'andere_verfaerbt': len(others), 'ohne_alter': ohne_alter(target)}
                    ok = (ok and extra['datei_fehlt'] and len(arten) == len(target)
                          and all('Quelle ausgefallen: fehlt · HTTP 404' in a for a in arten))
                if f == 3:
                    alter1 = page.locator('#p-w_kpi .ks-alter').inner_text(); t1 = time.monotonic()
                    page.wait_for_function('(s)=>performance.now()>=s',arg=page.evaluate('performance.now()')+120000,timeout=(120+V2)*1000)
                    alter2 = page.locator('#p-w_kpi .ks-alter').inner_text()
                    ok = ok and minuten(alter2) >= minuten(alter1)+1
                    self.speichern('P-Ausfall','f3-alter.json',{'vorher':alter1,'nachher':alter2,'abstand_s':time.monotonic()-t1})
                ok = ok and (('Daten veraltet' in kopf) == (f == 6))
                row = {'fall':'f'+str(f),'ok':ok,'kacheln':snap,'kopf':kopf, **extra}
                result.append(row); self.speichern('P-Ausfall','f'+str(f)+'.json',row)
            self.ce.json_schreiben(pfad,basis)
            self.ce.json_schreiben(ip,dict(index,sammler_lauf_um=datetime.now(timezone.utc).isoformat()))
            result.append(self.ausfall_wiedervorlagen(page))
            result.append(self.ausfall_wiedervorlagen(page, haengt=True))
            result.append(self.ausfall_halte(page))
            self.ergebnis('P-Ausfall',all(r['ok'] for r in result),result)
        finally:
            for q,h in originals.items():
                self.ce.json_schreiben(self.ziel/'assets/daten'/(q+'.json'),h)
            self.ce.json_schreiben(ip,index)

    HERZ_ATTRAPPE = '''import json, os, sys, time
cfg = json.load(open(os.environ['KS_HERZ_ATTRAPPE'], encoding='utf-8'))
rolle, a = sys.argv[1], sys.argv[2:]
with open(os.environ['KS_HERZ_ATTRAPPE'] + '.aufrufe', 'a', encoding='utf-8') as log:
    log.write(json.dumps([rolle, *a]) + '\\n')
if rolle == 'gh':
    if cfg.get('schlaeft'):
        time.sleep(cfg['schlaeft'])
    if cfg.get('gh_exit'):
        print('Attrappe: gh scheitert', file=sys.stderr); raise SystemExit(cfg['gh_exit'])
    if a[0] == 'api':
        print(json.dumps({'total_count': len(cfg['runner']), 'runners': cfg['runner']}))
    else:
        print(json.dumps(cfg['wartend']))
else:
    print(json.dumps({'id': 'x', 'ok': True, 'result': {'messages': cfg['postfach']}}))
'''

    def herz_fall(self, name, ordner, cfg, zeilen=None, *, roh=None, mtime_alter=None, orca_fehlt=False):
        """E18: eine Attrappen-Lage durch die ECHTE Quelle (eigener Prozess, V2) und den echten Sammler-Weg.

        Mehrfachaufruf im selben Ordner: die Hülle behält beim Ausfall die letzte gute Zahl (V19).
        """
        ordner.mkdir(parents=True, exist_ok=True)
        skript = ordner / 'herz_attrappe.py'
        skript.write_text(self.HERZ_ATTRAPPE, encoding='utf-8')
        konfig = ordner / 'attrappe.json'
        konfig.write_text(json.dumps(cfg), encoding='utf-8')
        log = ordner / 'attrappe.json.aufrufe'
        log.unlink(missing_ok=True)
        ablage = ordner / 'ablage'
        ablage.mkdir(exist_ok=True)
        prot = ablage / 'herzschlag.jsonl'
        if zeilen is not None or roh is not None:
            prot.write_bytes(roh if roh is not None else ''.join(json.dumps(z) + '\n' for z in zeilen).encode('utf-8'))
            if mtime_alter is not None:
                t = time.time() - mtime_alter
                os.utime(prot, (t, t))
        elif prot.exists():
            prot.unlink()
        neu = {'KS_HERZ_ATTRAPPE': str(konfig), 'KS_ABLAGE_ORDNER': str(ablage),
               'KS_GH_BIN': json.dumps([sys.executable, str(skript), 'gh']),
               'KS_ORCA_BIN': str(ordner / 'orca-gibt-es-nicht.exe') if orca_fehlt
                              else json.dumps([sys.executable, str(skript), 'orca'])}
        alt = {k: os.environ.get(k) for k in neu}
        os.environ.update(neu)
        try:
            h = self.ce.sammeln_quelle('herzschlag', [sys.executable, 'scripts/cockpit_quellen.py', 'herzschlag'], ordner / 'ziel')
        finally:
            for k, v in alt.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        self.herz_aufrufe = [json.loads(z) for z in log.read_text(encoding='utf-8').splitlines()] if log.exists() else []
        self.speichern('P-Herzschlag', name + '-huelle.json', h)
        return h

    def herz_dom(self, page, h, *, schreiben=True):
        """Hülle als herzschlag.json einspielen (oder die vom Sammler geschriebene nehmen), Kachel samt Farben lesen.

        Glance hält Widgets 1 s im Zwischenspeicher: gelesen wird erst, wenn der DOM die NEU geschriebene Marke
        trägt. Jeder Fall bekommt einen eigenen, eindeutigen `erzeugt_um` (bei Ausfall mit letzter guter Zahl um
        Mikrosekunden verschoben, das Alter bleibt erhalten); ohne guten Lauf (kein `data-erzeugt`) trägt der
        Fehlertext eine eindeutige Marke.
        """
        pfad = self.ziel / 'assets/daten/herzschlag.json'
        marke = None
        if schreiben:
            self.herz_nr = getattr(self, 'herz_nr', 0) + 1
            h = dict(h)
            marke = f'[Marke {self.herz_nr}-{time.time_ns()}]'
            if h['erzeugt_um'] is None:
                h['fehler'] = dict(h['fehler'], text=h['fehler']['text'] + ' ' + marke)
            else:
                h['erzeugt_um'] = (datetime.fromisoformat(h['erzeugt_um']) + timedelta(microseconds=self.herz_nr)).isoformat()
            self.ce.json_schreiben(pfad, h)
        else:
            h = json.loads(pfad.read_text(encoding='utf-8'))
        ende = time.monotonic() + V2
        while True:
            self.laden(page)
            wert = page.locator('#p-ro_herz').evaluate('''n=>({zustand:n.dataset.zustand,ausfall:n.dataset.dienstAusfall,
              erzeugt:n.dataset.erzeugt||null,rot:n.classList.contains('ks-rot'),
              text:n.textContent.replace(/\\s+/g,' ').trim(),alter:n.querySelector('.ks-alter')?.textContent||null,
              rotzeilen:[...n.querySelectorAll('.ks-fehler')].map(e=>e.textContent.replace(/\\s+/g,' ').trim()),
              laufzeiten:[...n.querySelectorAll('.ks-laufalter')].map(e=>({zeit:e.dataset.laufzeit,text:e.textContent.trim()})),
              runner:[...n.querySelectorAll('li')].map(e=>e.textContent.replace(/\\s+/g,' ').trim())})''')
            uebernommen = (wert['erzeugt'] == h['erzeugt_um']) if h['erzeugt_um'] is not None else (marke is None or marke in wert['text'])
            if uebernommen and wert['zustand'] == h['zustand'] and (h['erzeugt_um'] is None or wert['alter']):
                break
            if time.monotonic() >= ende:
                raise ValueError('V8: Herzschlag-Attrappe nicht übernommen (Marke nicht im DOM)')
        andere = page.locator('.teil:not(#p-ro_herz)').evaluate_all('ns=>ns.filter(n=>n.classList.contains("ks-rot")).map(n=>n.dataset.id)')
        return dict(wert, andere_rot=andere)

    def herzschlag(self, page, huellen):
        """P-Herzschlag (Plan E18, §8 (a)-(g)): Attrappen-Lagen durch Quelle, Sammler-Weg und Seite; echte Gegenprobe.

        Nur lesend: GET bei GitHub, Postfach lesen, Dateien lesen. Attrappen und Probe nur unter _runtime/w3/probe.
        Planfall -> Fallname: siehe `PLANFAELLE`.
        """
        original = self.ziel / 'assets/daten/herzschlag.json'
        gesichert = original.read_text(encoding='utf-8')
        basis = self.ziel / 'herz-faelle'
        # Andere Kacheln können unabhängig von E18 rot sein (z. B. alte Quelle): nur die Abweichung zählt.
        andere_vorher = set(self.herz_dom(page, json.loads(gesichert))['andere_rot'])
        def bauen():
            """Alle Fälle frisch mit aktueller Uhr: Altersgrenzen (12 h, 120 s, 3 h) dürfen nicht über die Laufzeit der Prüfung driften."""
            jetzt = datetime.now(timezone.utc)

            def iso(vor):
                return (jetzt - timedelta(seconds=vor)).isoformat()

            def zeile(erg='gesendet', vor=60, ticket='100', kid='9000', sitzung='S-1', verzug=10.0):
                return {'zeit': iso(vor), 'empfangen': iso(vor), 'zugestellt': iso(vor) if erg == 'gesendet' else None,
                        'ticket': ticket, 'kommentar_id': kid, 'erstellt': iso(vor), 'autor': 'x', 'orca_bin': 'o',
                        'orca_quelle': 'PATH', 'ergebnis': erg, 'grund': None, 'sitzung': sitzung,
                        'verzug_s': verzug if erg == 'gesendet' else None}

            def runner(status='online', busy=False, label='ks-herzschlag', name='ks-herzschlag'):
                return {'name': name, 'status': status, 'busy': busy, 'labels': [{'name': label}]}

            def lauf(vor):
                return {'databaseId': 1, 'createdAt': iso(vor), 'status': 'queued', 'url': 'u'}

            def url(z):
                return f"https://github.com/Hans-Henschel/kalter-stern/issues/{z['ticket']}#issuecomment-{z['kommentar_id']}"

            def post(z, an=None, vor=30, geliefert=True, read=1, adresse=None, vorschau='V'):
                return {'to_handle': an or 'orca_session_id:' + z['sitzung'], 'created_at': iso(vor),
                        'delivered_at': iso(vor) if geliefert else None, 'read': read,
                        'body': f"Neuer Kommentar an ticket-{z['ticket']}: {vorschau} - {adresse or url(z)}\nAutomatisch"}

            def fuenf_zeilen(ab=3000):
                return [zeile(vor=ab - 100 * i, ticket=str(100 + i), kid=str(9000 + i), sitzung=f'S-{i}') for i in range(5)]

            fuenf = fuenf_zeilen()
            gesund = {'runner': [runner()], 'wartend': [], 'postfach': [post(z) for z in fuenf]}
            z0 = fuenf[0]
            kaputt = (json.dumps(fuenf[0]) + '\n{kaputt\n' + ''.join(json.dumps(z) + '\n' for z in fuenf[1:])).encode('utf-8')
            halb = (''.join(json.dumps(z) + '\n' for z in fuenf) + '{"zeit": "halb').encode('utf-8')
            rot_keine = lambda d: not d['rotzeilen']  # noqa: E731
            # 2h: erste Zeile endet auf eine ANDERE Adresse; die gesuchte ID steht nur im Vorschautext und in einer späteren Zeile.
            fremd = dict(z0, ticket='999', kommentar_id='1')
            vorschau_fremd = dict(post(fremd), body=f"Neuer Kommentar an ticket-999: V #issuecomment-{z0['kommentar_id']} - {url(fremd)}" + chr(10) + url(z0),
                                  to_handle='orca_session_id:' + z0['sitzung'])
            # (Fallname, Konfiguration, Protokollzeilen, Optionen, Prüfung(Hülle, DOM)) in der Reihenfolge des Plans §8 P-Herzschlag.
            faelle = [
                ('d2-datei-fehlt', gesund, None, {}, lambda h, d: h['zustand'] == 'ok' and h['daten']['protokoll']['vorhanden'] is False
                    and 'Protokoll fehlt (' in d['text'] and 'ks-herzschlag: online' in d['text'] and 'noch keine Zeilen' not in d['text']
                    and any(r.startswith('Protokoll fehlt') for r in d['rotzeilen'])),
                ('d2-datei-leer', gesund, [], {}, lambda h, d: h['daten']['protokoll']['zeilen'] == 0 and 'noch keine Zeilen' in d['text']
                    and 'Protokoll fehlt' not in d['text']),
                ('d3-100-jung', dict(gesund, wartend=[lauf(60)] * 100), fuenf, {}, lambda h, d: 'mindestens 100 wartend, gekürzt' in d['text']
                    and 'ältester gelesener' in d['text'] and d['ausfall'] == 'true' and len([a for a in self.herz_aufrufe if a[0] == 'gh']) == 2),
                ('d3-100-alt', dict(gesund, wartend=[lauf(13 * 3600)] + [lauf(60)] * 99), fuenf, {}, lambda h, d: 'mindestens 100 wartend, gekürzt' in d['text'] and d['ausfall'] == 'true'),
                ('d3-99-jung', dict(gesund, wartend=[lauf(60)] * 99), fuenf, {}, lambda h, d: d['ausfall'] == 'false' and 'gekürzt' not in d['text']),
                ('d4a-endzeile-jung', gesund, None, {'roh': halb, 'mtime_alter': 10},
                    lambda h, d: h['daten']['protokoll']['unlesbar'] == 0 and h['daten']['protokoll']['endzeile_unvollstaendig_seit_s'] is None and rot_keine(d)),
                ('d4c-endzeile-alt', gesund, None, {'roh': halb, 'mtime_alter': 300},
                    lambda h, d: h['daten']['protokoll']['unlesbar'] == 0 and any('unvollständig seit' in r for r in d['rotzeilen'])),
                ('d4b-beschaedigt', gesund, None, {'roh': kaputt},
                    lambda h, d: h['zustand'] == 'ok' and h['daten']['protokoll']['unlesbar'] == 1 and 'unlesbare Protokollzeilen: 1' in d['rotzeilen']),
                ('d7-status-unbekannt', dict(gesund, runner=[runner('unbekannt')]), fuenf, {}, lambda h, d: h['daten']['runner'][0]['status'] == 'unbekannt' and d['ausfall'] == 'true'),
                ('d7-status-ausserhalb', dict(gesund, runner=[runner('merkwuerdig')]), fuenf, {}, lambda h, d: h['daten']['runner'][0]['status'] == 'unbekannt' and d['ausfall'] == 'true'),
                ('d7-gemischt', dict(gesund, runner=[runner(), runner('offline', name='zweiter')]), fuenf, {}, lambda h, d: len(h['daten']['runner']) == 2
                    and 'ks-herzschlag: online' in d['text'] and 'zweiter: offline' in d['text'] and d['ausfall'] == 'true'),
                ('d8-1-angekommen', gesund, fuenf, {}, lambda h, d: 'angekommen 5 von 5 · gelesen 5' in d['text'] and rot_keine(d) and d['ausfall'] == 'false'),
                ('d8-2-nicht-im-postfach', dict(gesund, postfach=gesund['postfach'][:4]), fuenf, {},
                    lambda h, d: 'angekommen 4 von 5' in d['text'] and 'nicht prüfbar (nicht im Postfach): 1' in d['text'] and rot_keine(d)),
                ('d8-2b-fenster-deckt-nicht', dict(gesund, postfach=[post(dict(z0, ticket='1', kommentar_id='1'), vor=5)] * 1000), fuenf, {},
                    lambda h, d: 'nicht prüfbar (nicht im Postfach): 5' in d['text'] and rot_keine(d)),
                ('d8-2c-unzugestellt-3h', gesund, fuenf + [zeile('unzugestellt', vor=600, ticket='555')], {},
                    lambda h, d: 'angekommen 5 von 5' in d['text'] and any(r.startswith('nicht zugestellt: 1 (unzugestellt)') and '#555' in r for r in d['rotzeilen'])),
                ('d8-2c-unzugestellt-aelter-3h', gesund, fuenf + [zeile('unzugestellt', vor=3 * 3600 + 60, ticket='555')], {},
                    lambda h, d: rot_keine(d) and '1 unzugestellt' in d['text']),
                ('d8-2c2-fehler-neben-erfolg', gesund, fuenf_zeilen(7200) + [zeile('fehler', vor=600, ticket='321')], {},
                    lambda h, d: 'angekommen 5 von 5' in d['text'] and any(r.startswith('nicht zugestellt: 1 (fehler)') and '#321' in r for r in d['rotzeilen'])),
                ('d8-2c3-keine-sitzung-neutral', gesund, fuenf + [zeile('keine_sitzung', vor=600)], {}, lambda h, d: 'ohne Sitzung: 1 (3 h)' in d['text'] and rot_keine(d)),
                ('d8-2c4-vormerkung-plus-gesendet', gesund, fuenf + [zeile('vormerkung_fehler', vor=400), zeile('gesendet', vor=399, ticket='100', kid='9000', sitzung='S-0')], {},
                    lambda h, d: 'Vormerkung gescheitert: 1 (3 h)' in d['text'] and rot_keine(d)),
                ('d8-2d-keine-zustellung-24h', gesund, [zeile(vor=25 * 3600)], {}, lambda h, d: 'keine Zustellung in 24 h – Empfang nicht geprüft' in d['text'] and rot_keine(d)),
                ('d8-2e-ohne-zustellmarke-alt', dict(gesund, postfach=[post(z0, vor=400, geliefert=False)] + gesund['postfach'][1:]), fuenf, {},
                    lambda h, d: any('im Postfach, nicht zugestellt: #100' in r for r in d['rotzeilen'])),
                ('d8-2e-offen-jung-ab-created_at', dict(gesund, postfach=[post(z0, vor=30, geliefert=False)] + gesund['postfach'][1:]), fuenf, {},
                    lambda h, d: 'noch offen: 1' in d['text'] and rot_keine(d)),  # Sendung 3000 s alt, Nachricht 30 s: Alter ab created_at
                ('d8-2f-ungelesen', dict(gesund, postfach=[post(z0, read=0)] + gesund['postfach'][1:]), fuenf, {},
                    lambda h, d: 'zugestellt, ungelesen: 1' in d['text'] and rot_keine(d)),
                ('d8-2g-url-praefix', dict(gesund, postfach=[post(z0, adresse=url(z0) + '9')] + gesund['postfach'][1:]), fuenf, {},
                    lambda h, d: h['daten']['empfang']['angekommen'] == 4 and 'nicht prüfbar (nicht im Postfach): 1' in d['text'] and rot_keine(d)),
                ('d8-2h-id-nur-im-vorschautext', dict(gesund, postfach=[vorschau_fremd] + gesund['postfach'][1:]), fuenf, {},
                    lambda h, d: h['daten']['empfang']['angekommen'] == 4 and 'nicht prüfbar (nicht im Postfach): 1' in d['text'] and rot_keine(d)),
                ('d8-2i-zwei-treffer', dict(gesund, postfach=[post(z0, vor=10), post(z0, vor=5000), post(z0, vor=300, geliefert=False)] + gesund['postfach'][1:]), fuenf, {},
                    lambda h, d: h['daten']['empfang']['angekommen'] == 4 and any('im Postfach, nicht zugestellt: #100' in r for r in d['rotzeilen'])),
                ('d8-2j-andere-sitzung', dict(gesund, postfach=[post(z0, an='orca_session_id:ANDERE')] + gesund['postfach'][1:]), fuenf, {},
                    lambda h, d: h['daten']['empfang']['angekommen'] == 4 and h['daten']['empfang']['nicht_im_postfach'] == 1 and rot_keine(d)),
                ('d8-2k-nur-run-adresse', dict(gesund, postfach=[post(z0, an='run:r1')] + gesund['postfach'][1:]), fuenf, {},
                    lambda h, d: 'nicht prüfbar (an Lauf adressiert): 1' in d['text'] and rot_keine(d)),
                ('d8-4-orca-fehlt', gesund, fuenf, {'orca_fehlt': True},
                    lambda h, d: h['zustand'] == 'ok' and 'Empfang nicht prüfbar:' in d['text'] and rot_keine(d) and '5 versendet' in d['text']),
                ('e-kein-runner', dict(gesund, runner=[runner(label='anderes')]), fuenf, {}, lambda h, d: h['daten']['runner'] == [] and d['ausfall'] == 'true'),
                ('e-runner-offline', dict(gesund, runner=[runner('offline')]), fuenf, {}, lambda h, d: 'ks-herzschlag: offline' in d['text'] and d['ausfall'] == 'true'),
                ('e-12h-1min', dict(gesund, wartend=[lauf(12 * 3600 + 60)]), fuenf, {}, lambda h, d: d['ausfall'] == 'true'),
                ('e-11h-59min', dict(gesund, wartend=[lauf(11 * 3600 + 3540)]), fuenf, {}, lambda h, d: d['ausfall'] == 'false'),
                ('e-eintrag-30h', gesund, [zeile(vor=30 * 3600)], {}, lambda h, d: d['ausfall'] == 'false' and rot_keine(d)),
            ]
            return {'faelle': faelle, 'gesund': gesund, 'fuenf': fuenf, 'kaputt': kaputt}

        ergebnisse = []

        def ausfall_mit_guter_zahl(name, art_text, cfg_aus):
            """(d)/(d5): erst ein guter Sammler-Lauf im selben Fallordner, danach der Ausfall; letzte gute Zahl bleibt."""
            frisch = bauen()
            gut = self.herz_fall(name + '-gut', basis / name, frisch['gesund'], frisch['fuenf'])
            beginn = time.monotonic()
            aus = self.herz_fall(name, basis / name, dict(frisch['gesund'], **cfg_aus), frisch['fuenf'])
            dauer = time.monotonic() - beginn
            dom = self.herz_dom(page, aus)
            ok = (gut['zustand'] == 'ok' and aus['zustand'] == 'ausgefallen' and aus['fehler']['art'] == 'exit' and art_text in aus['fehler']['text']
                  and aus['daten'] == gut['daten'] and aus['erzeugt_um'] == gut['erzeugt_um']
                  and f"Quelle ausgefallen: exit · Exit 1: FEHLER: {art_text}" in dom['text']
                  and 'ks-herzschlag: online' in dom['text'] and dom['alter'] is not None
                  and abs(minuten(dom['alter']) - (datetime.now(timezone.utc) - datetime.fromisoformat(gut['erzeugt_um'])).total_seconds() / 60) <= 2
                  and set(dom['andere_rot']) == andere_vorher)
            return {'fall': name, 'ok': ok, 'zustand': aus['zustand'], 'dauer_s': dauer, 'alter_dom': dom['alter'], 'dom': dom}
        try:
            ergebnisse.append(ausfall_mit_guter_zahl('d-gh-exit-mit-letzter-guter-zahl', 'gh api endet mit 1', {'gh_exit': 1}))
            ergebnisse.append(ausfall_mit_guter_zahl('d5-haengt-mit-letzter-guter-zahl', 'gh api ohne Antwort nach 30 s', {'schlaeft': 75}))
            for nr in range(len(bauen()['faelle'])):
                name, cfg, zeilen, opt, pruefung = bauen()['faelle'][nr]
                h = self.herz_fall(name, basis / name, cfg, zeilen, **opt)
                dom = self.herz_dom(page, h)
                ergebnisse.append({'fall': name, 'ok': bool(pruefung(h, dom)), 'zustand': h['zustand'], 'dom': dom})
            # (d4b) Quelle `ok` auch im zweiten Lauf bei dauerhaft beschädigter Zeile.
            frisch = bauen()
            zweiter = self.herz_fall('d4b-zweiter-lauf', basis / 'd4b-beschaedigt', frisch['gesund'], None, roh=frisch['kaputt'])
            ergebnisse.append({'fall': 'd4b-zweiter-lauf', 'ok': zweiter['zustand'] == 'ok' and zweiter['daten']['protokoll']['unlesbar'] == 1})
            # (d8-4) echte Messung: Dauer des einen Aufrufs `orca orchestration inbox` in 3 Läufen (nur lesend).
            ergebnisse.append(self.herz_orca_dauer())
            # (a)-(c) echter Sammler-Lauf zwischen A und B, Hülle und DOM feldweise.
            ergebnisse.append(self.herz_echt(page, huellen))
        finally:
            original.write_text(gesichert, encoding='utf-8')
        self.speichern('P-Herzschlag', 'faelle.json', ergebnisse)
        nicht = next((r['nicht_auswertbar'] for r in ergebnisse if r.get('nicht_auswertbar')), None)
        if nicht:
            # Nie als Übereinstimmung werten: Vergleichsquelle (`lage`) oder stabiles A = B fehlt.
            self.offen('P-Herzschlag', 'nicht auswertbar: ' + nicht)
            return
        self.ergebnis('P-Herzschlag', all(r['ok'] for r in ergebnisse), ergebnisse,
                      ['Zuwachs beschädigter Zeilen (f1) und ausgefallene Takte (f2) misst die E18-Nachmessung, nicht dieser Lauf'])

    def herz_orca_dauer(self):
        """Echter Aufruf des Postfachs, dreimal (nur lesend), Dauer als Messwert ohne Soll; Obergrenze 8 s ist die der Quelle."""
        import herzschlag as hz
        dauern = []
        for _ in range(3):
            beginn = time.monotonic()
            p = subprocess.run([*hz._orca_weg(), 'orchestration', 'inbox', '--limit', '1000', '--full', '--json'], capture_output=True,
                               text=True, encoding='utf-8', timeout=60, **verborgen_kwargs())
            dauern.append(round(time.monotonic() - beginn, 2))
            if p.returncode != 0:
                return {'fall': 'd8-4-orca-dauer', 'ok': False, 'nicht_auswertbar': f'orca inbox Exit {p.returncode}: {p.stderr.strip()[:200]}', 'dauer_s': dauern}
        return {'fall': 'd8-4-orca-dauer', 'ok': max(dauern) < 8, 'dauer_s': dauern}

    PLANFAELLE = {
        'd': 'd-gh-exit-mit-letzter-guter-zahl', 'd2': 'd2-datei-fehlt, d2-datei-leer', 'd3': 'd3-100-jung, d3-100-alt, d3-99-jung',
        'd4a': 'd4a-endzeile-jung', 'd4b': 'd4b-beschaedigt, d4b-zweiter-lauf', 'd4c': 'd4c-endzeile-alt',
        'd5': 'd5-haengt-mit-letzter-guter-zahl', 'd7': 'd7-status-unbekannt, d7-status-ausserhalb, d7-gemischt',
        'd8-1': 'd8-1-angekommen', 'd8-2': 'd8-2-nicht-im-postfach', 'd8-2b': 'd8-2b-fenster-deckt-nicht',
        'd8-2c': 'd8-2c-unzugestellt-3h, d8-2c-unzugestellt-aelter-3h', 'd8-2c2': 'd8-2c2-fehler-neben-erfolg',
        'd8-2c3': 'd8-2c3-keine-sitzung-neutral', 'd8-2c4': 'd8-2c4-vormerkung-plus-gesendet', 'd8-2d': 'd8-2d-keine-zustellung-24h',
        'd8-2e': 'd8-2e-ohne-zustellmarke-alt, d8-2e-offen-jung-ab-created_at', 'd8-2f': 'd8-2f-ungelesen',
        'd8-2g': 'd8-2g-url-praefix', 'd8-2h': 'd8-2h-id-nur-im-vorschautext', 'd8-2i': 'd8-2i-zwei-treffer',
        'd8-2j': 'd8-2j-andere-sitzung', 'd8-2k': 'd8-2k-nur-run-adresse', 'd8-4': 'd8-4-orca-fehlt, d8-4-orca-dauer',
        'e': 'e-kein-runner, e-runner-offline, e-12h-1min, e-11h-59min, e-eintrag-30h', 'a-c': 'a-c-echt (echter Sammler-Lauf A–B)',
    }

    @staticmethod
    def herz_protokoll_unabhaengig(pfad, jetzt):
        """Eigener Zähler (nicht die Funktion der Quelle): Zeilen, letzte Zeiten, Zählung der letzten 24 h je Ergebnis."""
        zeilen, unlesbar = [], 0
        if pfad.is_file():
            teile = pfad.read_bytes().decode('utf-8', errors='replace').split('\n')[:-1]
            for roh in teile:
                if not roh.strip():
                    continue
                try:
                    z = json.loads(roh)
                    z['_s'] = datetime.fromisoformat(z['zeit'].replace('Z', '+00:00')).timestamp()
                    zeilen.append(z)
                except (ValueError, KeyError, TypeError, AttributeError):
                    unlesbar += 1
        frisch = [z for z in zeilen if jetzt - z['_s'] <= 24 * 3600]
        namen = ('gesendet', 'eigen', 'gefiltert', 'keine_sitzung', 'unzugestellt', 'fehler')
        zaehl = {n: sum(z['ergebnis'] == n for z in frisch) for n in namen}
        zaehl['sonstige'] = sum(z['ergebnis'] not in namen for z in frisch)
        gesendet = [z for z in zeilen if z['ergebnis'] == 'gesendet']
        return {'zeilen': len(zeilen), 'unlesbar': unlesbar, 'letzter': zeilen[-1]['_s'] if zeilen else None,
                'versand': gesendet[-1]['_s'] if gesendet else None,
                'verzug': gesendet[-1].get('verzug_s') if gesendet else None, 'zaehlung': zaehl,
                'verspaetet': sum(z['ergebnis'] == 'gesendet' and (z.get('verzug_s') or 0) > 120 for z in frisch)}

    def herz_unabhaengig(self):
        """Eine unabhängige Lesung: Runner (dieselbe vollständige Lesung `Leser.liste`), `lage`, Protokoll.

        `lage` scheitert oder liefert keine auswertbare Zeile -> Grund statt Zahl (nie als 0 gewertet).
        """
        import herzschlag as hz
        import worker_runner as wr
        jetzt = datetime.now(timezone.utc)

        def gh(*x):
            return subprocess.run(['gh', *x], capture_output=True, text=True, encoding='utf-8', check=True,
                                  **verborgen_kwargs()).stdout
        runner = [(r['name'], r['status'] if r['status'] in ('online', 'offline') else 'unbekannt', r['busy'])
                  for r in wr.Leser(gh, jetzt).liste('repos/{owner}/{repo}/actions/runners', 'runners')
                  if 'ks-herzschlag' in wr.labels(r)]
        p = subprocess.run([sys.executable, 'scripts/herzschlag.py', 'lage'], cwd=ROOT, capture_output=True,
                           text=True, encoding='utf-8', **verborgen_kwargs())
        treffer = re.search(r'^Wartende Laeufe: (keine|\d+)', p.stdout, re.M)
        wartend, aeltester, grund = None, None, None
        if p.returncode != 0:
            grund = f'`herzschlag.py lage` Exit {p.returncode}: {(p.stderr or p.stdout).strip()[:200]}'
        elif not treffer:
            grund = '`herzschlag.py lage` ohne auswertbare Zeile „Wartende Laeufe:“'
        else:
            wartend = 0 if treffer[1] == 'keine' else int(treffer[1])
            if wartend:
                zeiten = re.findall(r'^\s+\S+ h \| (\S+) \|', p.stdout, re.M)
                if not zeiten:
                    grund = '`herzschlag.py lage` nennt Läufe ohne lesbares createdAt'
                else:
                    aeltester = jetzt.timestamp() - min(datetime.fromisoformat(z.replace('Z', '+00:00')).timestamp() for z in zeiten)
        return {'jetzt': jetzt.timestamp(), 'runner': runner, 'wartend': wartend, 'aeltester_s': aeltester, 'lage_grund': grund,
                'protokoll': self.herz_protokoll_unabhaengig(hz._protokoll_pfad(), jetzt.timestamp())}

    def herz_echt(self, page, huellen):
        """(a)-(c) mit V13-Klammer A–Sammler–B: unabhängige Lesung vor und nach dem Lauf der echten Quelle.

        Stabil (A = B, sonst Wiederholung, höchstens 3) muss die Hülle UND der DOM der Kachel feldweise gleich sein:
        Runner (Status, busy), Warteschlange (Zahl, ältester innerhalb 120 s, Leerfall), Protokoll (Zeilen, letzter
        Eintrag, letzter Versand mit Verzug, Zählung je Ergebnis, verspätet) und der Alterstext beider Zeilen.
        """
        versuche = []
        for n in range(1, V13 + 1):
            a = self.herz_unabhaengig()
            # Echter Sammler-Lauf (wie P-Ausfall/P-gh-Last) schreibt die Hülle in den Probe-Ausgabeort; die Anzeige liest sie.
            self.ce.sammeln(self.ziel, {'herzschlag': [sys.executable, 'scripts/cockpit_quellen.py', 'herzschlag']})
            h = json.loads((self.ziel / 'assets/daten/herzschlag.json').read_text(encoding='utf-8'))
            b = self.herz_unabhaengig()
            dom = self.herz_dom(page, h, schreiben=False)
            h = h['daten'] if h['zustand'] == 'ok' else None
            if h is None:
                versuche.append({'versuch': n, 'nicht_auswertbar': 'Sammler-Lauf der Quelle herzschlag ausgefallen'})
                continue
            versuch = {'versuch': n, 'A': a, 'B': b, 'dom': dom}
            versuche.append(versuch)
            if a['lage_grund'] or b['lage_grund']:
                versuch['nicht_auswertbar'] = a['lage_grund'] or b['lage_grund']
                continue
            stabil = (a['runner'] == b['runner'] and a['wartend'] == b['wartend']
                      and a['protokoll']['zeilen'] == b['protokoll']['zeilen']
                      and a['protokoll']['zaehlung'] == b['protokoll']['zaehlung'])
            if not stabil:
                versuch['instabil'] = True
                continue
            pa, pq = a['protokoll'], h['protokoll']
            ps = re.search(r'(\d+) versendet · (\d+) eigen · (\d+) gefiltert · (\d+) ohne Sitzung · (\d+) unzugestellt · (\d+) Fehler · (\d+) sonstige · davon verspätet: (\d+)', dom['text'])

            def minuten_ok(eintrag, zeit_s):
                """Alterstext der Kachel gleich jetzt - Zeit, Toleranz T = 120 s (V19)."""
                soll_min = (datetime.now(timezone.utc).timestamp() - zeit_s) / 60
                return abs(minuten(eintrag['text']) - soll_min) <= 2

            felder = {
                'runner_huelle': [(r['name'], r['status'], r['busy']) for r in h['runner']] == a['runner'],
                'runner_dom': dom['runner'][:len(a['runner'])] == [f"{r[0]}: {r[1]}, {'busy' if r[2] else 'frei'}" for r in a['runner']],
                'wartend_huelle': h['wartende']['anzahl'] == a['wartend'],
                'wartend_dom': (('keine wartenden' in dom['text']) if a['wartend'] == 0
                                else (f"{a['wartend']} wartend" in dom['text'] or f"mindestens {a['wartend']} wartend" in dom['text'])),
                'aeltester': (h['wartende']['aeltester_s'] is None and a['wartend'] == 0)
                             or (a['aeltester_s'] is not None and abs(h['wartende']['aeltester_s'] - a['aeltester_s']) <= V2),
                'zeilen': pq['zeilen'] == pa['zeilen'] and pq['unlesbar'] == pa['unlesbar'],
                'letzter_eintrag': (pq['letzter_eintrag'] is None) == (pa['letzter'] is None)
                                   and (pa['letzter'] is None or abs(datetime.fromisoformat(pq['letzter_eintrag']).timestamp() - pa['letzter']) < 0.01),
                'letzter_versand': (pq['letzte_zustellung'] is None) == (pa['versand'] is None)
                                   and (pa['versand'] is None or (abs(datetime.fromisoformat(pq['letzte_zustellung']['zeit']).timestamp() - pa['versand']) < 0.01
                                                                  and pq['letzte_zustellung']['verzug_s'] == pa['verzug'])),
                'zaehlung_huelle': pq['zaehlung_24h'] == pa['zaehlung'] and pq['verspaetet_24h'] == pa['verspaetet'],
                'zaehlung_dom': bool(ps) and [int(x) for x in ps.groups()] == [pa['zaehlung'][k] for k in ('gesendet', 'eigen', 'gefiltert', 'keine_sitzung', 'unzugestellt', 'fehler', 'sonstige')] + [pa['verspaetet']],
                'laufzeit_dom': len(dom['laufzeiten']) == 2 and abs(datetime.fromisoformat(dom['laufzeiten'][0]['zeit']).timestamp() - pa['letzter']) < 0.01
                                and abs(datetime.fromisoformat(dom['laufzeiten'][1]['zeit']).timestamp() - pa['versand']) < 0.01,
                'alterstext': len(dom['laufzeiten']) == 2 and minuten_ok(dom['laufzeiten'][0], pa['letzter']) and minuten_ok(dom['laufzeiten'][1], pa['versand']),
            }
            versuch['felder'] = felder
            if all(felder.values()):
                return {'fall': 'a-c-echt', 'ok': True, 'versuche': n, 'felder': felder}
        grund = next((v['nicht_auswertbar'] for v in reversed(versuche) if 'nicht_auswertbar' in v), None)
        if grund is None and all(v.get('instabil') for v in versuche):
            grund = 'V13: nach drei Klammern kein stabiles A = B (Runner, Warteschlange oder Protokoll wechselten)'
        letzter = versuche[-1]
        return {'fall': 'a-c-echt', 'ok': False, 'nicht_auswertbar': grund, 'versuche': len(versuche),
                'felder': letzter.get('felder'), 'letzter_versuch': {k: v for k, v in letzter.items() if k != 'dom'}}

    MUT_ATTRAPPE = '''import json, os, sys, time
cfg = json.load(open(os.environ['KS_MUT_ATTRAPPE'], encoding='utf-8'))
a = sys.argv[1:]
with open(os.environ['KS_MUT_ATTRAPPE'] + '.aufrufe', 'a', encoding='utf-8') as log:
    log.write(json.dumps(a) + '\\n')
if cfg.get('schlaeft'):
    time.sleep(cfg['schlaeft'])
if cfg.get('gh_exit'):
    print('Attrappe: gh scheitert', file=sys.stderr); raise SystemExit(cfg['gh_exit'])
if a[0] == 'api':
    if cfg.get('kein_json'):
        print('kein json'); raise SystemExit(0)
    print(json.dumps({'total_count': cfg.get('total', len(cfg['artefakte'])), 'artifacts': cfg['artefakte']}))
else:
    if cfg.get('download_exit'):
        print('Attrappe: gh run download scheitert', file=sys.stderr); raise SystemExit(cfg['download_exit'])
    if cfg.get('verlauf') is not None:
        with open(os.path.join(a[a.index('-D') + 1], 'verlauf.jsonl'), 'w', encoding='utf-8') as f:
            f.write(cfg['verlauf'])
'''

    def mut_fall(self, name, ordner, cfg):
        """E20: eine Attrappen-Lage durch die ECHTE Quelle (eigener Prozess, V2) und den echten Sammler-Weg.

        Mehrfachaufruf im selben Ordner: die Hülle behält beim Ausfall die letzte gute Zahl (V19). Der Arbeitsordner
        der Quelle liegt im Probe-Ausgabeort `ordner/ziel` (KS_COCKPIT_ORDNER); nach dem Lauf darf nichts darin liegen.
        """
        ordner.mkdir(parents=True, exist_ok=True)
        skript = ordner / 'mut_attrappe.py'
        skript.write_text(self.MUT_ATTRAPPE, encoding='utf-8')
        konfig = ordner / 'attrappe.json'
        konfig.write_text(json.dumps(cfg), encoding='utf-8')
        log = ordner / 'attrappe.json.aufrufe'
        log.unlink(missing_ok=True)
        neu = {'KS_MUT_ATTRAPPE': str(konfig), 'KS_COCKPIT_ORDNER': str(ordner / 'ziel'),
               'KS_GH_BIN': json.dumps([sys.executable, str(skript)])}
        alt = {k: os.environ.get(k) for k in neu}
        os.environ.update(neu)
        try:
            h = self.ce.sammeln_quelle('mutation_trend', [sys.executable, 'scripts/cockpit_quellen.py', 'mutation_trend'], ordner / 'ziel')
        finally:
            for k, v in alt.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        self.mut_aufrufe = [json.loads(z) for z in log.read_text(encoding='utf-8').splitlines()] if log.exists() else []
        arbeit = ordner / 'ziel' / '.cockpit_arbeit'
        self.mut_rest = [p.name for p in arbeit.iterdir()] if arbeit.is_dir() else []
        self.speichern('P-Mutation', name + '-huelle.json', h)
        return h

    def mut_dom(self, page, h, *, schreiben=True):
        """Hülle als mutation_trend.json einspielen (oder die vom Sammler geschriebene nehmen), Kachel `te_mut` lesen.

        Wie `herz_dom`: eindeutiger `erzeugt_um` je Fall (bei Ausfall mit guter Zahl um Mikrosekunden verschoben),
        ohne guten Lauf trägt der Fehlertext eine eindeutige Marke; gelesen wird erst, wenn der DOM sie trägt.
        """
        pfad = self.ziel / 'assets/daten/mutation_trend.json'
        marke = None
        if schreiben:
            self.mut_nr = getattr(self, 'mut_nr', 0) + 1
            h = dict(h)
            marke = f'[Marke {self.mut_nr}-{time.time_ns()}]'
            if h['erzeugt_um'] is None:
                h['fehler'] = dict(h['fehler'], text=h['fehler']['text'] + ' ' + marke)
            else:
                h['erzeugt_um'] = (datetime.fromisoformat(h['erzeugt_um']) + timedelta(microseconds=self.mut_nr)).isoformat()
            self.ce.json_schreiben(pfad, h)
        else:
            h = json.loads(pfad.read_text(encoding='utf-8'))
        ende = time.monotonic() + V2
        while True:
            self.laden(page)
            wert = page.locator('#p-te_mut').evaluate('''n=>({zustand:n.dataset.zustand,ausfall:n.dataset.dienstAusfall||null,
              erzeugt:n.dataset.erzeugt||null,rot:n.classList.contains('ks-rot'),
              text:n.textContent.replace(/\\s+/g,' ').trim(),alter:n.querySelector('.ks-alter')?.textContent||null,
              rotzeilen:[...n.querySelectorAll('.ks-fehler')].map(e=>e.textContent.replace(/\\s+/g,' ').trim()),
              listenalter:n.querySelector('.ks-listenalter')?.textContent||null,
              listenstand:n.querySelector('[data-listenstand]')?.dataset.listenstand||null,
              aelter:[...n.querySelectorAll('p')].map(p=>p.textContent.trim()).filter(t=>t.includes('ältere Einträge')),
              tabellen:[...n.querySelectorAll('h3')].map(h=>({ziel:h.textContent.trim(),
                zeilen:[...h.nextElementSibling.querySelectorAll('tbody tr')].map(r=>({klasse:r.className,
                  zellen:[...r.children].map(c=>c.textContent.replace(/\\s+/g,' ').trim())}))}))})''')
            uebernommen = (wert['erzeugt'] == h['erzeugt_um']) if h['erzeugt_um'] is not None else (marke is None or marke in wert['text'])
            if uebernommen and wert['zustand'] == h['zustand'] and (h['erzeugt_um'] is None or wert['alter']):
                break
            if time.monotonic() >= ende:
                raise ValueError('V8: Mutations-Trend-Attrappe nicht übernommen (Marke nicht im DOM)')
        andere = page.locator('.teil:not(#p-te_mut)').evaluate_all('ns=>ns.filter(n=>n.classList.contains("ks-rot")).map(n=>n.dataset.id)')
        return dict(wert, andere_rot=andere)

    @staticmethod
    def mut_grund(text, art):
        """Der Grund hinter „Quelle ausgefallen: <art> · “ im Text der Kachel; leer, wenn keiner folgt."""
        m = re.search(r'Quelle ausgefallen: ' + re.escape(art) + r' · (\S[^·]*)', text)
        return m.group(1).strip() if m else ''

    @staticmethod
    def mut_zeile(ziel='z1', datum='2026-12-01T00:00:00Z', status='ok', quote=0.5, mutanten=100, dauer=60.0, commit='a' * 40):
        ok = status == 'ok'
        getoetet = round(quote * mutanten) if ok else None
        return {'datum': datum, 'commit': commit, 'ziel': ziel, 'mutanten': mutanten if ok else None, 'getoetet': getoetet,
                'ueberlebt': mutanten - getoetet if ok else None, 'zeitueberschreitung': 0 if ok else None,
                'fehler': 0 if ok else None, 'quote': quote if ok else None, 'dauer_s': dauer, 'status': status}

    @staticmethod
    def mut_text(*zeilen, ende='\n'):
        return ''.join(json.dumps(z) + ende for z in zeilen)

    @staticmethod
    def mut_md(text):
        """Parst die Markdown-Tabellen von `mutation_trend.py zeigen` (nur hier, nie in der Quelle): {ziel: (Zeilen, aelter)}."""
        erg, ziel = {}, None
        for z in text.splitlines():
            if z.startswith('## '):
                ziel = z[3:].strip()
                erg[ziel] = ([], 0)
            elif z.startswith('| 2') and ziel:
                erg[ziel][0].append([c.strip().strip('`') for c in z.strip().strip('|').split('|')])
            elif ' ältere Einträge im Verlauf' in z and ziel:
                erg[ziel] = (erg[ziel][0], int(z.split()[0]))
        return erg

    def mut_vergleich(self, md, dom):
        """Je Ziel und Zeile Text für Text gleich der Tabelle aus `zeigen`; gleiche Zeilenzahl, gleicher Satz „N ältere Einträge“."""
        if sorted(md) != sorted(t['ziel'] for t in dom['tabellen']):
            return {'ok': False, 'grund': 'Ziele verschieden', 'md': sorted(md), 'dom': [t['ziel'] for t in dom['tabellen']]}
        abweichungen = 0
        saetze = []
        for t in dom['tabellen']:
            zeilen, aelter = md[t['ziel']]
            gezeigt = [z['zellen'] for z in t['zeilen']]
            abweichungen += abs(len(zeilen) - len(gezeigt)) + sum(a != b for a, b in zip(zeilen, gezeigt))
            if aelter:
                saetze.append(f'{aelter} ältere Einträge im Verlauf, hier nicht gezeigt.')
        ok = abweichungen == 0 and sorted(saetze) == sorted(dom['aelter'])
        return {'ok': ok, 'abweichungen': abweichungen, 'aelter_saetze': dom['aelter']}

    def mut_artefakt_holen(self, ziel):
        """Echter Holweg wie die Quelle (nur lesend): jüngstes nicht abgelaufenes Artefakt in `ziel`; Prüfsumme der Datei."""
        liste = json.loads(subprocess.run(['gh', 'api', 'repos/{owner}/{repo}/actions/artifacts?name=mutation-trend&per_page=100'],
                                          capture_output=True, text=True, encoding='utf-8', check=True, cwd=ROOT, timeout=60,
                                          **verborgen_kwargs()).stdout)
        frisch = [a for a in liste['artifacts'] if a['expired'] is False]
        jung = max(frisch, key=lambda a: a['created_at'])
        ziel.mkdir(parents=True, exist_ok=True)
        subprocess.run(['gh', 'run', 'download', str(jung['workflow_run']['id']), '-n', 'mutation-trend', '-D', str(ziel)],
                       capture_output=True, text=True, encoding='utf-8', check=True, cwd=ROOT, timeout=60, **verborgen_kwargs())
        datei = ziel / 'verlauf.jsonl'
        return {'datei': datei, 'sha256': hashlib.sha256(datei.read_bytes()).hexdigest(), 'artefakt': jung['id']}

    def mut_rate(self):
        """`gh api rate_limit` je Eimer (zählt selbst nicht): {core, graphql, search: used}."""
        r = json.loads(subprocess.run(['gh', 'api', 'rate_limit'], capture_output=True, text=True, encoding='utf-8', check=True,
                                      cwd=ROOT, timeout=60, **verborgen_kwargs()).stdout)['resources']
        return {k: r[k]['used'] for k in ('core', 'graphql', 'search')}

    def mut_echt(self, page):
        """(a) Gleichheit und (h) echter Holweg einmal: V13-Klammer A, Sammler-Lauf von Hand, B, Seite; nur lesend.

        A = B (Prüfsumme der `verlauf.jsonl`) sonst höchstens 3 Wiederholungen. Messbefund-Soll nur unter der
        Ruhe-Bedingung (zwei Leerlauf-Ablesungen mit gleichem `used`), sonst „ungetrennt, Messwert ohne Soll“.
        """
        versuche = []
        for n in range(1, V13 + 1):
            try:
                a = self.mut_artefakt_holen(self.ziel / f'mut-a{n}')
                md_pfad = self.ziel / f'mut-a{n}' / 'zeigen.md'
                md_pfad.unlink(missing_ok=True)
                subprocess.run([sys.executable, 'scripts/mutation_trend.py', 'zeigen', '--verlauf', str(a['datei']), '--md', str(md_pfad)],
                               capture_output=True, text=True, encoding='utf-8', check=True, cwd=ROOT, timeout=60, **verborgen_kwargs())
                ruhe1, ruhe2 = self.mut_rate(), self.mut_rate()
                vor = self.mut_rate()
                self.ce.sammeln(self.ziel, {'mutation_trend': [sys.executable, 'scripts/cockpit_quellen.py', 'mutation_trend']})
                nach = self.mut_rate()
                b = self.mut_artefakt_holen(self.ziel / f'mut-b{n}')
            except (subprocess.SubprocessError, OSError, ValueError, KeyError) as exc:
                return {'fall': 'a-echt', 'ok': False, 'nicht_auswertbar': f'echter Holweg scheitert: {type(exc).__name__}: {str(exc)[:200]}'}
            h = json.loads((self.ziel / 'assets/daten/mutation_trend.json').read_text(encoding='utf-8'))
            dom = self.mut_dom(page, h, schreiben=False)
            versuch = {'versuch': n, 'sha_a': a['sha256'], 'sha_b': b['sha256'], 'zustand': h['zustand']}
            versuche.append(versuch)
            if h['zustand'] != 'ok':
                versuch['nicht_auswertbar'] = 'Sammler-Lauf der Quelle mutation_trend ausgefallen: ' + str((h['fehler'] or {}).get('text'))
                continue
            if a['sha256'] != b['sha256']:
                versuch['instabil'] = True
                continue
            gleich = self.mut_vergleich(self.mut_md(md_pfad.read_text(encoding='utf-8')), dom)
            ruhe = ruhe1 == ruhe2
            delta = {k: nach[k] - vor[k] for k in nach}
            rest, fremd = self.mut_arbeit_rest(self.ziel / '.cockpit_arbeit')
            messung = {'dauer_s': h['dauer_s'], 'rate_delta': delta, 'ruhe': ruhe, 'arbeit_rest': rest, 'arbeit_fremd': fremd,
                       'soll': 'core <= 4 und graphql <= 1, search = 0' if ruhe else 'ungetrennt, Messwert ohne Soll'}
            hart = gleich['ok'] and h['dauer_s'] < V2 and not rest and (delta['search'] == 0 or not ruhe)
            weich = (not ruhe) or (delta['core'] <= 4 and delta['graphql'] <= 1)
            return {'fall': 'a-echt', 'ok': hart, 'versuche': n, 'gleichheit': gleich, 'messung': messung,
                    'messbefund_soll_erfuellt': weich}
        grund = next((v['nicht_auswertbar'] for v in reversed(versuche) if 'nicht_auswertbar' in v), None)
        if grund is None:
            grund = 'V13: nach drei Klammern kein stabiles A = B (das Artefakt entsteht wöchentlich)'
        return {'fall': 'a-echt', 'ok': False, 'nicht_auswertbar': grund, 'versuche': versuche}

    @staticmethod
    def mut_arbeit_rest(arbeit):
        """Reste im Arbeitsordner: (eigene `mutation_trend-*`, fremde). Nur eigene Reste verfehlen (E20); Fremdes wird gemeldet, nicht gewertet."""
        namen = sorted(p.name for p in arbeit.iterdir()) if arbeit.is_dir() else []
        return [n for n in namen if n.startswith('mutation_trend-')], [n for n in namen if not n.startswith('mutation_trend-')]

    @staticmethod
    def mut_statisch(yml_text=None, quelle_text=None):
        """(g) Quelltext von `mutation_trend()` und der Baustein `te_mut`: keine Schwelle, keine Färbung, kein Schreibweg.

        Der Baustein wird vom Anfang seines Zweigs bis zum Anfang des nächsten Bausteins (`{{/* E18`) ausgeschnitten, gesucht
        erst ab dem eigenen Anfang. Ein leerer oder merkmalloser Ausschnitt ist ein Fehler, nie ein Bestehen. P-Z5 (b) wird
        mit derselben Funktion `z5_funde` über beide Python-Dateien wiederholt (Fundstellen im Beleg).
        """
        quelle = quelle_text if quelle_text is not None else (ROOT / 'scripts/cockpit_quellen.py').read_text(encoding='utf-8')
        code = ' '.join(z for z in quelle[quelle.index('MUTATION_GH_SEKUNDEN = '):quelle.index('LESER = {')].splitlines()
                        if not z.lstrip().startswith('#'))
        yml = yml_text if yml_text is not None else (ROOT / 'tools/cockpit/glance.yml').read_text(encoding='utf-8')
        anfang = yml.find('{{ if eq $id "te_mut" }}')
        ende = yml.find('{{/* E18', anfang) if anfang >= 0 else -1
        baustein = yml[anfang:ende] if anfang >= 0 and ende > anfang else ''
        merkmal = '<table class="tbl dense">' in baustein and 'ks-mutation-trend.yml' in baustein
        if len(baustein) <= 500 or not merkmal:
            raise ValueError(f'Baustein te_mut nicht ausgeschnitten (Länge {len(baustein)}, Merkmal {merkmal})')
        schreib = [m for m in ('"send"', '"POST"', '"issue"', '"comment"', '"workflow"', '"delete"', '.write_text', 'open(', '--method', '-X') if m in code]
        schwellen = (re.findall(r'(?:quote|alter|delta)\w*\s*(?:<=|>=|<|>)\s*\d', code, re.I)
                     + re.findall(r'\b(?:gt|lt|ge|le)\s+\(?\.(?:JSON\.)?(?:Int|Float|String)\s+"[^"]*(?:quote|alter|delta|tage)', baustein, re.I))
        faerbung = [k for k in ('ks-fehler', 'ks-rot', 'ks-alt', 'data-dienst-ausfall') if k in baustein]
        z5 = z5_funde(ROOT)['python']
        return {'fall': 'g-statisch', 'ok': not (schreib or schwellen or faerbung or z5), 'schreibmuster': schreib,
                'schwellen': schwellen, 'faerbung': faerbung, 'baustein_laenge': len(baustein), 'baustein_merkmal': merkmal,
                'p_z5_python_funde': z5}

    def mut_last(self, echt):
        """(i) Last im Gesamtlauf wie P-gh-Last; der Anteil von E20 je Eimer steht eigens da (aus der Messung von (h)).

        Ist P-gh-Last in diesem Lauf nicht auswertbar, steht (i) als „nicht auswertbar“ mit Grund, nie als bestanden.
        """
        anteil = (echt.get('messung') or {}).get('rate_delta')
        last = self.ergebnisse.get('P-gh-Last')
        if last is None or last.get('status') == 'nicht auswertbar':
            grund = 'P-gh-Last nicht gelaufen' if last is None else str(last.get('grund'))
            return {'fall': 'i-last-im-gesamtlauf', 'ok': False, 'nicht_auswertbar': 'P-gh-Last: ' + grund, 'anteil_e20': anteil}
        return {'fall': 'i-last-im-gesamtlauf', 'ok': last.get('status') == 'bestanden', 'gesamtlauf': last.get('messung'),
                'anteil_e20': anteil}

    def mutation(self, page, huellen):
        """P-Mutation (Plan E20, §8 (a)-(j)): Attrappen-Lagen durch Quelle, Sammler-Weg und Seite; echter Holweg einmal.

        Nur lesend: GET bei GitHub, Artefakt in den Probe-Ordner laden. Attrappen und Probe nur unter _runtime/w3/probe.
        Planfall -> Fallname: siehe `PLANFAELLE_MUT`. (j) Unter der Aufgabe misst die Sitzung nach dem Landen (P-gh, E16).
        """
        original = self.ziel / 'assets/daten/mutation_trend.json'
        gesichert = original.read_text(encoding='utf-8') if original.exists() else None
        basis = self.ziel / 'mut-faelle'
        art = {'id': 15984807794, 'name': 'mutation-trend', 'expired': False, 'created_at': '2026-12-06T11:25:57Z',
               'expires_at': '2027-03-06T09:26:36Z', 'workflow_run': {'id': 47633136908}}
        zeile = self.mut_zeile
        ergebnisse = []

        def mit(verlauf):
            return {'artefakte': [art], 'verlauf': verlauf}

        def gut_cfg():
            jetzt = datetime.now(timezone.utc)
            return mit(self.mut_text(zeile(datum=(jetzt - timedelta(days=2)).strftime('%Y-%m-%dT%H:%M:%SZ'))))

        def ausfall(name, cfg_aus, art_erwartet, text, *, grenze_s=None, letzte_gute=True):
            """(b): erst ein guter Lauf im selben Fallordner (außer b9), dann der Fall; nur die eigene Kachel färbt sich."""
            ordner = basis / name
            gut = self.mut_fall(name + '-gut', ordner, gut_cfg()) if letzte_gute else None
            beginn = time.monotonic()
            aus = self.mut_fall(name, ordner, cfg_aus)
            dauer = time.monotonic() - beginn
            rest = list(self.mut_rest)
            dom = self.mut_dom(page, aus)
            grund = self.mut_grund(dom['text'], art_erwartet)
            ok = (aus['zustand'] == 'ausgefallen' and aus['fehler']['art'] == art_erwartet and text in aus['fehler']['text']
                  and bool(grund) and text in grund
                  and not rest and (grenze_s is None or dauer < grenze_s) and set(dom['andere_rot']) == andere_vorher)
            if letzte_gute:
                ok = ok and (gut['zustand'] == 'ok' and aus['daten'] == gut['daten'] and aus['erzeugt_um'] == gut['erzeugt_um']
                             and '%' in dom['text'] and dom['alter'] is not None)
            else:
                ok = ok and aus['daten'] is None and 'noch keine Daten' in dom['text'] and '%' not in dom['text']
            return {'fall': name, 'ok': ok, 'zustand': aus['zustand'], 'dauer_s': round(dauer, 1), 'rest': rest, 'grund': grund, 'dom': dom}

        def lage(name, cfg, pruefung):
            h = self.mut_fall(name, basis / name, cfg)
            dom = self.mut_dom(page, h)
            return {'fall': name, 'ok': bool(pruefung(h, dom)), 'zustand': h['zustand'], 'dom': dom}

        def zellen(dom, ziel_name):
            return next((t['zeilen'] for t in dom['tabellen'] if t['ziel'] == ziel_name), [])

        try:
            andere_vorher = set(self.mut_dom(page, self.mut_fall('basis', basis / 'basis', gut_cfg()))['andere_rot'])
            # (b) Ausfall: neun Fälle, bei (b1) bis (b8) mit letzter guter Zahl.
            ergebnisse += [
                ausfall('b1-leere-liste', {'artefakte': [], 'total': 0}, 'exit', 'kein Artefakt mutation-trend vorhanden'),
                ausfall('b2-alle-abgelaufen', {'artefakte': [dict(art, expired=True), dict(art, expired=True, id=2)]}, 'exit', 'alle 2 Artefakte mutation-trend abgelaufen'),
                ausfall('b3-gh-exit-1', {'gh_exit': 1}, 'exit', 'gh'),
                ausfall('b4-kein-json', {'kein_json': True, 'artefakte': [art]}, 'ungueltig', 'Expecting value'),
                ausfall('b5-haengt-30-s', {'schlaeft': 75, 'artefakte': [art]}, 'exit', '30', grenze_s=50),
                ausfall('b6-liste-unvollstaendig', {'artefakte': [art], 'total': 5}, 'exit', 'Liste unvollständig'),
                ausfall('b7-abruf-exit-1', {'artefakte': [art], 'download_exit': 1}, 'exit', 'gh run download'),
                ausfall('b8-ohne-verlauf', {'artefakte': [art], 'verlauf': None}, 'exit', 'verlauf.jsonl'),
                ausfall('b9-nie-ein-guter-lauf', {'artefakte': [], 'total': 0}, 'exit', 'kein Artefakt', letzte_gute=False),
            ]
            ok_zeile = zeile()
            faelle = [
                ('c1-leere-datei', mit(''), lambda h, d: h['zustand'] == 'ok' and h['daten']['zeilen_gesamt'] == 0 and 'Verlauf leer' in d['text'] and not d['rotzeilen']),
                ('c2-nur-leerzeilen', mit('\n\n  \n'), lambda h, d: h['zustand'] == 'ok' and 'Verlauf leer' in d['text'] and 'noch keine Verlaufszeile' in d['text'] and not d['rotzeilen']),
                ('c3-beschaedigte-zeile-2', mit(self.mut_text(ok_zeile) + '{kaputt\n'), lambda h, d: h['zustand'] == 'ausgefallen' and h['fehler']['art'] == 'exit' and ':2:' in h['fehler']['text']),
                ('c4-falsche-felder', mit(json.dumps({'datum': 'x'}) + '\n'), lambda h, d: h['zustand'] == 'ausgefallen' and h['fehler']['art'] == 'exit'),
                ('c4-unbekannter-status', mit(self.mut_text(dict(ok_zeile, status='neu'))), lambda h, d: h['zustand'] == 'ausgefallen' and h['fehler']['art'] == 'exit'),
                ('c5-datum-kein-iso', mit(self.mut_text(zeile(datum='gestern'))), lambda h, d: h['zustand'] == 'ausgefallen' and h['fehler']['art'] == 'ungueltig'),
                ('d-fuenf-status', mit(self.mut_text(*[zeile('a', f'2026-11-0{i + 1}T00:00:00Z', s, quote=0.5 + i / 100)
                                                       for i, s in enumerate(('ok', 'kein_bericht', 'unlesbar', 'budget_gesperrt', 'job_ausgefallen'))],
                                                     zeile('a', '2026-11-06T00:00:00Z', quote=0.6), zeile('b', '2026-11-01T00:00:00Z'))),
                    lambda h, d: [z['zellen'][2] for z in zellen(d, 'a')] == ['ok', 'kein_bericht', 'unlesbar', 'budget_gesperrt', 'job_ausgefallen', 'ok']
                    and all(z['zellen'][3:10] == ['–'] * 7 and z['klasse'] == 'nolese-zeile' for z in zellen(d, 'a')[1:5])
                    and zellen(d, 'a')[5]['zellen'][9] == '–' and zellen(d, 'a')[5]['zellen'][8] == '60.00 %'  # Δ nach Nicht-ok-Zeile (Plan §8 d)
                    and zellen(d, 'b')[0]['zellen'][8] == '50.00 %' and zellen(d, 'b')[0]['klasse'] == ''
                    and not re.search(r'(?<![\d.])0(\.00)? %', d['text']) and not d['rotzeilen'] and not d['rot']),
                ('e-delta-verschachtelt', mit(self.mut_text(zeile('a', '2026-12-01T00:00:00Z', quote=0.5), zeile('b', '2026-12-01T12:00:00Z', quote=0.9),
                                                            zeile('a', '2026-12-02T00:00:00Z', quote=0.55), zeile('b', '2026-12-02T12:00:00Z', quote=0.8),
                                                            zeile('a', '2026-12-03T00:00:00Z', quote=0.54))),
                    lambda h, d: [z['zellen'][9] for z in zellen(d, 'a')] == ['–', '+5.00 pp', '-1.00 pp'] and [z['zellen'][9] for z in zellen(d, 'b')] == ['–', '-10.00 pp']),
                ('e-fenster-31', mit(self.mut_text(*[zeile(datum=f'2026-11-{i + 1:02d}T00:00:00Z' if i < 30 else '2026-12-01T00:00:00Z') for i in range(31)])),
                    lambda h, d: len(zellen(d, 'z1')) == 30 and d['aelter'] == ['1 ältere Einträge im Verlauf, hier nicht gezeigt.']),
            ]
            for name, cfg, pruefung in faelle:
                ergebnisse.append(lage(name, cfg, pruefung))
            # (f) Alter: volle Tage, Toleranz T = 120 s, Tagesgrenze 23 h 59 min / 24 h 1 min.
            for name, stunden in (('f-alter-23h50', 23 + 50 / 60), ('f-alter-24h10', 24 + 10 / 60)):
                datum = (datetime.now(timezone.utc) - timedelta(hours=stunden)).strftime('%Y-%m-%dT%H:%M:%SZ')
                h = self.mut_fall(name, basis / name, mit(self.mut_text(zeile(datum=datum))))
                dom = self.mut_dom(page, h)
                zeit = datetime.fromisoformat(datum.replace('Z', '+00:00')).timestamp()
                erlaubt = {f'Alter {int(max(0, datetime.now(timezone.utc).timestamp() + d - zeit) // 86400)} Tage' for d in (-120, 0, 120)}
                # Abstand 10 min zur Tagesgrenze: die Toleranz ±120 s trennt beide Seiten eindeutig, es gilt genau ein Text.
                ergebnisse.append({'fall': name, 'ok': len(erlaubt) == 1 and dom['listenalter'] in erlaubt and dom['listenstand'] == datum, 'alter': dom['listenalter'], 'erlaubt': sorted(erlaubt)})
            ergebnisse.append(self.mut_statisch())
            echt = self.mut_echt(page)
            ergebnisse.append(echt)
            ergebnisse.append(self.mut_last(echt))
        except ValueError as exc:
            self.offen('P-Mutation', str(exc))
            return
        finally:
            if gesichert is not None:
                original.write_text(gesichert, encoding='utf-8')
        self.speichern('P-Mutation', 'faelle.json', ergebnisse)
        nicht = next((r['nicht_auswertbar'] for r in ergebnisse if r.get('nicht_auswertbar')), None)
        if nicht:
            self.offen('P-Mutation', 'nicht auswertbar: ' + nicht)
            return
        self.ergebnis('P-Mutation', all(r['ok'] for r in ergebnisse), ergebnisse,
                      ['(j) Unter der Aufgabe KS_cockpit_takt und das echte Ablaufen des Artefakts misst die Sitzung nach dem Landen'])

    PLANFAELLE_MUT = {
        'a': 'a-echt (echter Holweg, A = B)', 'b1': 'b1-leere-liste', 'b2': 'b2-alle-abgelaufen', 'b3': 'b3-gh-exit-1',
        'b4': 'b4-kein-json', 'b5': 'b5-haengt-30-s', 'b6': 'b6-liste-unvollstaendig', 'b7': 'b7-abruf-exit-1',
        'b8': 'b8-ohne-verlauf', 'b9': 'b9-nie-ein-guter-lauf', 'c1': 'c1-leere-datei', 'c2': 'c2-nur-leerzeilen',
        'c3': 'c3-beschaedigte-zeile-2', 'c4': 'c4-falsche-felder, c4-unbekannter-status', 'c5': 'c5-datum-kein-iso',
        'd': 'd-fuenf-status', 'e': 'e-delta-verschachtelt, e-fenster-31', 'f': 'f-alter-23h50, f-alter-24h10',
        'g': 'g-statisch', 'h': 'a-echt (Messung rate_limit; dauer_s; Arbeitsordner)', 'i': 'i-last-im-gesamtlauf',
    }

    def ausfall_halte(self, page):
        """D13: ht_tafel ist ein Hinweis, kein letzter Messwert mit Alter."""
        pfad = self.ziel / 'assets/daten/halte.json'
        original = json.loads(pfad.read_text(encoding='utf-8'))
        try:
            self.ce.json_schreiben(pfad, dict(original, zustand='ausgefallen',
                fehler={'art': 'exit', 'text': 'E15 halte', 'seit': datetime.now(UTC).isoformat()}))
            ende = time.monotonic() + V2  # E219/V2: 120 s Übernahme, wie f7/f8.
            while True:
                self.laden(page)
                # glance.yml:60,65: eigener Hinweis ohne data-quelle="halte";
                # andere Halte-Widgets belegen seine Übernahme nicht.
                tafel = page.locator('#p-ht_tafel').evaluate('''n=>{
                const h=n.querySelector('.ks-fehler'), ref=document.createElement('span');
                ref.style.color='var(--bad)';n.appendChild(ref);
                const rot=!!h&&!!getComputedStyle(ref).getPropertyValue('--bad').trim()
                    &&getComputedStyle(h).color===getComputedStyle(ref).color;
                ref.remove();return ({rot:rot, text:n.textContent,
                hinweis:n.querySelector('.ks-fehler')?.textContent,
                alter:n.querySelectorAll('.ks-alter').length,
                letzte:n.querySelectorAll('[data-erzeugt]').length + Number(n.hasAttribute('data-erzeugt'))});}''')
                if (tafel['rot'] and tafel['hinweis'] is not None
                        and 'Grundstellung nicht lesbar' in tafel['hinweis']):
                    break
                if time.monotonic() >= ende:
                    raise ValueError('V8: Halte-Ausfall nicht übernommen')
            ok = (tafel['rot'] and tafel['hinweis'] is not None
                  and 'Grundstellung nicht lesbar' in tafel['hinweis']
                  and 'Grundstellung:' not in tafel['text'] and 'Fest an:' not in tafel['text']
                  and tafel['alter'] == 0 and tafel['letzte'] == 0)
            row = {'fall': 'ht_tafel', 'ok': ok, 'kacheln': [], 'tafel': tafel}
            self.speichern('P-Ausfall', 'ht_tafel.json', row)
            return row
        finally:
            self.ce.json_schreiben(pfad, original)

    def ausfall_wiedervorlagen(self, page, *, haengt=False):
        """f7/f8: echte Leser/Sammler; externe Park-CLI scheitert/hängt."""
        fall = 'f8' if haengt else 'f7'
        # V9: Kindprozesse schreiben ausschließlich in diesen Probe-Ausgabeort;
        # KS_ABLAGE_ORDNER bleibt ungesetzt, Worker und gh lesen echte Quellen.
        code = f'''import os, sys, subprocess
sys.path.insert(0, {str(ROOT / 'scripts')!r})
os.environ['KS_COCKPIT_ORDNER'] = {str(self.ziel)!r}
os.environ['KS_COCKPIT_PORT'] = '8081'
os.environ.pop('KS_ABLAGE_ORDNER', None)
os.environ['PYTHONIOENCODING'] = 'utf-8'
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')
import cockpit_quellen as cq
original = cq.aufruf
def lesen(args, **kwargs):
    if sys.argv[2] == 'haengt' and any(str(a).endswith('park_wiedervorlage.py') for a in args):
        import threading
        threading.Event().wait()  # V2: real vom äußeren Sammler beenden lassen.
    if sys.argv[2] == 'ausfall' and any(str(a).endswith('park_wiedervorlage.py') for a in args):
        raise subprocess.CalledProcessError(1, args, stderr='E15 f7: Wiedervorlagen-Quelle ausgefallen')
    return original(args, **kwargs)
cq.aufruf = lesen
raise SystemExit(cq.main([sys.argv[1], *sys.argv[3:]]))
'''
        def sammeln(modus):
            self.ce.sammeln(self.ziel, {q: [sys.executable, '-c', code, q, modus]
                for q in ('wiedervorlagen', 'vergessen')})
            h = self.huellen()
            for q in ('wiedervorlagen', 'vergessen'):
                self.speichern('P-Ausfall', fall + '-' + q + '-' + modus + '.json', h[q])
            return h['wiedervorlagen'], h['vergessen']
        _, vorher = sammeln('gut')
        w, v = sammeln('haengt' if haengt else 'ausfall')
        ende = time.monotonic() + V2  # V2: technische Bereitschaft, kein stilles Limit.
        while True:
            self.laden(page)
            gesehen = page.locator('.teil[data-quelle="wiedervorlagen"],.teil[data-quelle="vergessen"]').evaluate_all(
                '(ns)=>ns.map(n=>({q:n.dataset.quelle,z:n.dataset.zustand,t:n.dataset.erzeugt}))')
            if (gesehen and {n['q'] for n in gesehen} == {'wiedervorlagen', 'vergessen'}
                    and all(n['z'] == {'wiedervorlagen': w, 'vergessen': v}[n['q']]['zustand']
                        and n.get('t') == {'wiedervorlagen': w, 'vergessen': v}[n['q']]['erzeugt_um'] for n in gesehen)):
                break
            if time.monotonic() >= ende:
                raise ValueError('V8: Wiedervorlagen-Ausfall nicht übernommen')
        snap = page.locator('.teil').evaluate_all('''ns=>ns.map(n=>({id:n.dataset.id,q:n.dataset.quelle,
            rot:n.classList.contains('ks-rot'),gelb:n.classList.contains('ks-alt')}))''')
        target = [n for n in snap if n['q'] == 'wiedervorlagen']
        others = [n for n in snap if n['q'] != 'wiedervorlagen' and (n['rot'] or n['gelb'])]
        # §4: alle unabhängigen Werte bleiben exakt erhalten, nur dieses Feld null.
        unveraendert = (vorher['zustand'] == v['zustand'] == 'ok'
            and unabhaengige_werte(vorher['daten']) == unabhaengige_werte(v['daten']))
        # Bereich kann zugeklappt sein; der gerenderte Inhalt zählt, nicht Sichtbarkeit.
        hinweis = page.locator('#p-vg_liste').text_content()
        ok = (w['zustand'] == 'ausgefallen' and {n['id'] for n in target} == {'wv_kpi', 'wv_tab', 'wv_art'}
            and all(n['rot'] for n in target)
            and not others and unveraendert and v['daten']['faellige_wiedervorlagen'] is None
            and 'Quelle Wiedervorlagen ausgefallen' in hinweis
            and w['fehler']['art'] == ('zeitgrenze' if haengt else 'exit'))
        row = {'fall': fall, 'ok': ok, 'kacheln': snap, 'andere_verfaerbt': others,
               'vergessen_zustand': v['zustand'], 'unabhaengige_werte_gleich': unveraendert,
               'hinweis_dom': hinweis}
        self.speichern('P-Ausfall', fall + '.json', row)
        return row

    def sammler_mit_raten(self):
        """Sammler unverändert, parallel nur lesende Rate-Limit-Abtastung."""
        messungen = []

        def lesen():
            rates = json.loads(self.aufruf(['gh', 'api', 'rate_limit'],
                'P-gh-Last', 'rate-' + str(len(messungen))))['resources']
            messungen.append((time.time(), rates))

        lesen()
        # Ein Sammler, keine Parallelisierung seiner Quellen. wait begrenzt
        # nur den Leseabstand, niemals die Laufzeit des Sammlers (V2 bleibt).
        with ThreadPoolExecutor(max_workers=1) as pool:
            lauf = pool.submit(self.sammler, 'sammler1')
            while True:
                fertig, _ = wait({lauf}, timeout=RATE_TAKT_S)
                lesen()
                if fertig:
                    huellen = lauf.result()
                    break
        self.speichern('P-gh-Last', 'rate-verlauf.json', {
            'messungen': messungen,
            'hinweis': 'GET /rate_limit zählt nicht gegen search; '
                       'sekundäre API-Limits gelten weiterhin.'})
        return huellen, messungen

    # Quellen, die nachweislich kein gh aufrufen (Quelltext von cockpit_quellen.py gelesen); jede andere, auch eine neue,
    # zählt als gh-Quelle: ein Lauf ohne ihre Hülle ist unvollständig (Audit R3, vorher feste Liste ohne herzschlag, mutation_trend).
    KEIN_GH = ('routinen', 'tests_quarantaene', 'system', 'leistung', 'graph', 'modelle', 'hooks_skripte')

    @classmethod
    def gh_quellen(cls):
        import cockpit_erzeuger
        return tuple(q for q in cockpit_erzeuger.QUELLEN if q not in cls.KEIN_GH)

    def gh_last(self, messungen, huellen, index):
        # §8/V13: nur ein vollständiger Lauf ist auswertbar, keine letzte gute
        # Zahl als Beweis. Handgriffe kommen aus der Quelle halte (§4).
        # graph liest ausschließlich lokale Quittungen/Prozesszustände, kein gh.
        quellen = self.gh_quellen()
        fehler = [q for q in quellen if q not in huellen or huellen[q]['zustand'] != 'ok'
                  or q in index.get('schreibfehler', {})]
        if fehler:
            self.offen('P-gh-Last', 'Unvollständiger Sammler-Lauf; gh-Quellen nicht ok: ' + ', '.join(fehler))
            return
        try:
            delta = rate_verlauf(messungen)
            self.ergebnis('P-gh-Last', delta['search'] == 0, delta,
                [f'§8 BAUCH {k}: {delta[k]} > 125' for k in ('core', 'graphql') if delta[k] > 125])
        except ValueError as exc:
            self.offen('P-gh-Last', str(exc))

    def run(self,glance,browser,nur=None):
        sys.path.insert(0,str(ROOT/'scripts'))
        import cockpit_erzeuger
        import cockpit_quellen
        from playwright.sync_api import sync_playwright, Error
        self.ce,self.cq,self.pw_error = cockpit_erzeuger,cockpit_quellen,Error
        if (self.ziel/'assets/daten/index.json').exists():
            raise ValueError('Frischer Probe-Unterordner erforderlich')
        ausgewaehlt = set(nur or KENNUNGEN)
        if 'P-Ampel' in ausgewaehlt:
            self.ampel_kollisionsprobe()
        vergleich_noetig = bool(ausgewaehlt & {'P-Z2', 'P-Ampel', 'P-Test'})
        a = self.direkt('A1') if vergleich_noetig else None
        h, messungen = self.sammler_mit_raten()
        index = json.loads((self.ziel/'assets/daten/index.json').read_text(encoding='utf-8'))
        self.gh_last(messungen, h, index)
        b = self.direkt('B1') if vergleich_noetig else None
        self.speichern('infrastruktur','huellen.json',h)
        cfg = (self.ziel/'glance/glance.yml').read_text(encoding='utf-8')
        if any(s in cfg for s in ('8080','@@PORT@@','@@ASSETS@@')) or (self.ziel/'assets').as_posix() not in cfg:
            raise ValueError('V9 Probe-Konfiguration nicht isoliert')
        funde = z5_funde(ROOT)
        self.ergebnis('P-Z5', not any(funde[k] for k in
            ('browser_konfiguration', 'python', 'schaltflaechen_mit_wirkung')), funde)
        with self.glance(glance):
            with sync_playwright() as pw:
                br = pw.chromium.launch(executable_path=str(browser),headless=True)
                try:
                    context = br.new_context(); page = context.new_page()
                    self.laden(page)
                    if vergleich_noetig:
                        self.vergleich(page,a,b,h)
                        for n in range(2,V13+1):
                            if all(k in self.ergebnisse for k in ('P-Z2','P-Ampel','P-Test')):
                                break
                            a = self.direkt('A'+str(n)); h = self.sammler('sammler'+str(n)); b = self.direkt('B'+str(n))
                            self.laden(page); self.vergleich(page,a,b,h)
                        for k in ('P-Z2','P-Ampel','P-Test'):
                            if k not in self.ergebnisse:
                                self.offen(k,'V13: nach drei Klammern kein stabiles A=B')
                    page.screenshot(path=str(self.belege/'infrastruktur/uebersicht.png'),full_page=True)
                    self.speichern('infrastruktur','dom.html',page.content())
                    # Unabhängige Ausfallprüfung nie durch fehlende Fensterdaten sperren.
                    if 'P-Ausfall' in ausgewaehlt:
                        self.ausfall(page)
                    if 'P-Treue' in ausgewaehlt:
                        self.treue(page)
                    if 'P-Herzschlag' in ausgewaehlt:
                        self.herzschlag(page, h)
                    if 'P-Mutation' in ausgewaehlt:
                        self.mutation(page, h)
                    if ausgewaehlt & {'P-145','P-Esc','P-Chip','P-Reload','P-Browser'}:
                        try:
                            chip = self.fenster_chips(page,h)
                            if ausgewaehlt & {'P-Chip','P-Reload','P-Browser'}:
                                self.zeitproben(context,page,chip)
                        except ValueError as exc:
                            for k in ausgewaehlt & {'P-145','P-Esc','P-Chip','P-Reload','P-Browser'}:
                                if k not in self.ergebnisse:
                                    self.offen(k,str(exc))
                finally:
                    br.close()

    def dienstluecke(self,page,prozess,glance):
        """Nicht bindender Audit-Hinweis: echter Serverausfall beim V5-Neuladen."""
        self.laden(page)
        origin = page.evaluate('performance.timeOrigin')
        prozess.terminate(); prozess.wait(timeout=V2)
        bis = time.monotonic()+2*V5
        fehlerseite = False
        while time.monotonic() < bis:
            try:
                if page.evaluate('performance.timeOrigin') != origin:
                    fehlerseite = page.locator('.teil').count() == 0
                    break
            except self.pw_error as exc:
                self.speichern('Audit-Dienstausfall','navigation.txt',str(exc))
            page.wait_for_timeout(1000)  # V5-Ereignis beobachten, kein Blind-Schlaf
        self.speichern('Audit-Dienstausfall','ausfall.json',{'fehlerseite':fehlerseite,'url':page.url,'teile':page.locator('.teil').count()})
        with self.glance(glance):
            # Server wieder oben; ohne Benutzereingriff bleibt eine Browser-Fehlerseite
            # ohne cockpit.js (also ohne V5-Intervall). Kein neuer Fallback gebaut.
            self.speichern('Audit-Dienstausfall','wieder_oben.json',{
                'url':page.url,'teile':page.locator('.teil').count(),
                'cockpit_skript':page.locator('script[src="/assets/cockpit.js"]').count(),
                'befund':'C: Browser-Fehlerseite ohne eigenen Neuversuch' if fehlerseite else 'Ausfall nicht eingetreten'})

    def offen(self,k,grund):
        obj = {'kennung':k,'status':'nicht auswertbar','komplett':False,'grund':grund}
        self.ergebnisse[k] = obj; self.speichern(k,'ergebnis.json',obj)
        print(json.dumps(obj,ensure_ascii=True),flush=True)


def main(argv=None):
    # E219: ArgumentParser druckt schon bei -h Unicode aus __doc__/Hilfetext.
    # Ausgabegrenze vor parse_args setzen, nicht PYTHONUTF8 vom Aufrufer verlangen.
    for strom in (sys.stdout, sys.stderr):
        if hasattr(strom, 'reconfigure'):
            strom.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--glance',type=Path)
    parser.add_argument('--browser',type=Path)
    parser.add_argument('--beleg-verdichten', type=Path, action='append',
                        help='nur bestehenden Beleg unter docs/belege/cockpit_w3 verdichten; kein Messlauf')
    parser.add_argument('--probe',type=Path,default=ROOT/'_runtime/w3/probe'/datetime.now().strftime('e15-%Y%m%d-%H%M%S'))
    parser.add_argument('--belege',type=Path,default=ROOT/'_runtime/w3/belege/e15')
    parser.add_argument('--stand',action='store_true',help='vorhandene Ergebnisse knapp ausgeben, kein Messlauf')
    parser.add_argument('--nur', choices=KENNUNGEN, action='append', help='nur benannte Prüfung(en); technische gemeinsame Vorbereitung bleibt')
    args = parser.parse_args(argv)
    if args.beleg_verdichten:
        for pfad in args.beleg_verdichten:
            beleg_verdichten(pfad)
        return 0
    if not args.stand and (args.glance is None or args.browser is None):
        parser.error('--glance und --browser sind für einen Messlauf erforderlich')
    probe = Probe(args.probe,args.belege)
    if args.stand:
        obj = json.loads((args.belege/'ergebnis.json').read_text(encoding='utf-8'))
        for r in obj['pruefungen']:
            print(r['kennung'],r['status'],r['komplett'])
            if r['kennung'] in ('P-Ampel', 'P-Test'):
                print(r['messung'])
        return 0
    if (args.belege/'ergebnis.json').exists():
        archiv = args.belege/'archiv'/datetime.now().strftime('%Y%m%d-%H%M%S')
        archiv.mkdir(parents=True)
        for name in (*KENNUNGEN,'infrastruktur','Audit-Dienstausfall','ergebnis.json','bericht.md'):
            p = args.belege/name
            if p.exists():
                p.rename(archiv/name)
    try:
        probe.run(args.glance,args.browser,args.nur)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
        for k in (args.nur or KENNUNGEN):
            if k not in probe.ergebnisse:
                probe.offen(k,f'{type(exc).__name__}: {exc}')
    finally:
        for k in (args.nur or KENNUNGEN):
            if k not in probe.ergebnisse:
                probe.offen(k,'Messlauf abgebrochen; siehe Prozess-stderr')
        if hasattr(probe,'ce'):
            stand = probe.stand
            kennungen = args.nur or KENNUNGEN
            if stand != code_stand():
                raise RuntimeError('Code während Messlauf verändert; kein Abschlussbeleg zulässig')
            obj = {'cwd':str(ROOT),'probe':str(args.probe),
                'code_sha256': stand,
                'pruefungen':[dict(probe.ergebnisse[k], **probe.meta()) for k in kennungen],
                'komplett':all(probe.ergebnisse[k]['komplett'] for k in kennungen)}
            probe.speichern('', 'ergebnis.json', obj)
            zeilen = ['# E15 Messbericht', '', 'CWD: '+str(ROOT), '',
                'Code-Stand (SHA256): `'+json.dumps(stand)+'`', '',
                'Versioniert werden Urteil, Soll, Messwerte, code_sha256, Probe-Pfad und Rohdatei-Verweis. '
                'Rohausgaben bleiben ausschließlich unter `_runtime/` (vor Nachbesserung rund 426 MB); '
                'sie sind nicht versioniert und nach dem Räumen dieses Worktrees nicht aus Git rekonstruierbar. '
                'Alle folgenden Rohpfade sind lokal und relativ zum CWD, keine Repo-Beleg-Links. '
                'Die Großdatei-Grenze beträgt 500 KB; Rohdaten werden nicht abgeschnitten.', '',
                'Diese Tabelle nennt nur die tatsächlich in diesem Lauf gemessenen Prüfungen. '
                'Ältere GO-Ergebnisse ersetzen kein verfehltes oder nicht auswertbares Urteil dieses Laufs. '
                'Code-Hashes früherer Belege bleiben unverändert; Verdichtung/Fensterschutz im vorherigen '
                'Commit waren Änderungen am Prüfer nach den alten Messungen, keine Neumessung.', '',
                'Historie: frühere Hauptläufe unter archiv/; Wiedervorlagen-Nachläufe unter '
                'wiedervorlagen-fix* bleiben erhalten. Der erste f7-Nachlauf verfehlte den DOM-Hinweis '
                '(innerText statt textContent bei zugeklapptem Bereich); Nachläufe 2/3 bestanden. '
                'P-Ausfall misst f7 (Exit) und f8 (echter V2-Hänger). '
                'loadEventEnd misst nur das HTML-Skelett; P-145 nennt zusätzlich die Zeit bis zum dynamischen DOM.', '',
                '| Kennung | Soll | Messweg | Ergebnis |', '|---|---|---|---|']
            for k in kennungen:
                soll,weg = PRUEFPLAN[k]
                zeilen.append(f"| {k} | {soll} | {weg} | {probe.ergebnisse[k]['status']} |")
            zeilen += ['', '## Endtabelle (dieser Code-Stand)', '',
                '| Kennung | Ergebnis | code_sha256 |', '|---|---|---|']
            for k in kennungen:
                zeilen.append(f"| {k} | {probe.ergebnisse[k]['status']} | `{json.dumps(stand, sort_keys=True)}` |")
            zeilen += ['', 'Gesamt komplett: ' + str(obj['komplett']),
                '', 'Quellzustände und Ursachen (lokale Rohdaten, nicht versioniert): `'
                    +(args.belege/'infrastruktur/huellen.json').resolve().relative_to(ROOT).as_posix()+'`.',
                '', 'Historische Prüferkorrekturen: 104131: Ampel-Textabgrenzung/DOM-Leerwerte und f1/f2-null-Abgleich korrigiert; '
                '104251: direkter wartet_liste-Abbruch, kein fachlich auswertbarer Vergleich. '
                '115636: UTF-8-Probewrapper für f7/f8 korrigiert. '
                '115947 und nachfolgender Hauptlauf: Halte- UND Wartende-Quellenfehler (u.a. HTTP 504), '
                'keine nachträgliche Umwertung als bestanden. '
                'Aktuell: exakte DOM-Listen/CI-Felder, Browserwert gegen aktuelle Probe-Datei, '
                 'kein sofortiger Voll-Retry bei HTTP 5xx; nur betroffene Prüfungen mit --nur, '
                 'höchstens 3 Wiederholungen im Abstand ≥5 min (Auftrag 3e, BAUCH). '
                 'Metadaten in jedem Einzel-Ergebnis.', '']
            zeilen += ['## Quellen dieses Laufs', '', '| Quelle | Zustand | Ursache |', '|---|---|---|']
            huellenpfad = args.belege/'infrastruktur/huellen.json'
            if huellenpfad.exists():
                for q, h in json.loads(huellenpfad.read_text(encoding='utf-8')).items():
                    zeilen.append(f"| {q} | {h['zustand']} | {json.dumps(h['fehler'],ensure_ascii=False)} |")
            for k in kennungen:
                r = probe.ergebnisse[k]
                if 'grund' in r or r.get('messbefunde'):
                    zeilen += ['', k + ': ' + r.get('grund', '') + ' ' + str(r.get('messbefunde', []))]
            zeilen += ['']
            zeilen += historie(args.belege)
            probe.ce.atomar(args.belege/'bericht.md','\n'.join(zeilen)+'\n')
            print(json.dumps({k:r['status'] for k,r in probe.ergebnisse.items()},ensure_ascii=True))
    return 0 if all(probe.ergebnisse[k]['komplett'] for k in (args.nur or KENNUNGEN)) else 1


if __name__ == '__main__':
    raise SystemExit(main())
