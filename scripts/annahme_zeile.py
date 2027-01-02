#!/usr/bin/env python3
"""Nur lesende Annahme-Zeilen: gelandete Tickets, Listenpreise und Messluecken."""
from __future__ import annotations

import argparse
import http.client
import json
import math
import re
import statistics
import sys
import time
from bisect import bisect_left, bisect_right
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import langfuse_modell_bericht as mb  # noqa: E402
import spuren_backend as sb  # noqa: E402
import wurzeln  # noqa: E402
from ticket_sitzung import _projekt_repo, WERKZEUG_PROJEKT, PAPIER_PROJEKT  # noqa: E402
from welle_merge import _gh_json, _rollup_rot  # noqa: E402

PARALLEL = 3  # Auftrag: hoechstens 3 unabhaengige Abfragen, kein Modell.
JUENGSTE = 10  # Auftrag: ohne Auswahl zehn juengste Auftraege.
PR_SEITE = 100  # GitHub GraphQL connection-Maximum; Cursor bis zum Ende.
RESET_TOLERANZ = 120  # Sekunden, Router: Schwankung; groesser = neues Fenster.
# 24 Stunden, Auftrag Audit-Runde 1: ⚠ BAUCH, da cli_adapter.DEFAULT_TIMEOUT=0
# keine maximale Laufdauer garantiert. Begrenzt Kontohistorie; laengere gefundene
# Laeufe werden laut gemeldet, nicht als Vollstaendigkeitsbeweis ausgegeben.
KONTO_VORLAUF = timedelta(hours=24)
TAG = timedelta(days=1)  # UTC-Kalendertag; --bis ist inklusive laut Auftrag.
HUELLEN_BLOCK = timedelta(days=7)  # 7 Tage: Messung 2026-12-31 ca. 2900/Tag,
# ca. 20300 statt maximal 50000 Huellen je Abfrage (mb.HUELLEN_MAX_SEITEN *
# sb.SEITE_LIMIT). Reserve fuer Dichteschwankungen; am Limit weiterhin lauter Fehler.
# 60 s: Messung 2026-12-31, 22 Auftraege: 299/304 Reviews nach 4–39 s,
# uebrige 5 nach mindestens 277 s; Konsequenz: spaetere Laeufe bleiben unsicher.
CODE_REVIEW_ABSTAND = timedelta(seconds=60)
RUNDEN_ARTEN = ('audit', 'plan', 'kontra', 'treue')
ROLLEN_ARTEN = {'pruefer-audit': 'audit', 'pruefer-plan': 'plan',
               'kontra': 'kontra', 'treue': 'treue'}
ZEITSCHRITT = timedelta(microseconds=1)  # datetime-Aufloesung; inklusive Spanne nach [von,bis).
SITZUNG = "Hauptsitzung und Helfer (Planung darin nicht getrennt)"
POSTEN = (SITZUNG, "Fehlversuche", "Hochstufen", "Planung", "Prüfung", "Bau", "Übriges")
TICKET = re.compile(r"(?:ticket-)?([0-9]+)\Z")
KOPF = re.compile(r"ticket/([0-9]+)-")
PUNKT = re.compile(r"([^:;]+):([^=;]+)=([0-9.]+)@([0-9.]+)/([0-9.]+|unbekannt)\Z")


class QuellenFehler(mb.BerichtFehler):
    """Quelle fehlt oder ist unvollstaendig: keine scheinbar vollstaendige Summe."""


def zeit(wert):
    try:
        t = datetime.fromisoformat(str(wert).replace("Z", "+00:00"))
        return t.replace(tzinfo=timezone.utc) if t.tzinfo is None else t.astimezone(timezone.utc)
    except (ValueError, TypeError):
        raise QuellenFehler("Zeitstempel der Quelle unlesbar") from None


def zahl(wert):
    return type(wert) in (int, float) and math.isfinite(wert) and wert >= 0


def merkmal(h, name):
    """Gemessenes Langfuse-Grenzschema: direkt oder Collector-Praefix, nie Rohtexte.

    cli_adapter.TRACE_UNBEKANNT (echte Probe 2026-12-31) ist nicht erfasst,
    nicht ein widersprechender Wert. Ein echter Wert hat deshalb Vorrang.
    """
    m = mb._meta(h)
    werte = [m[k] for k in (name, "attributes.langsmith.metadata." + name)
             if k in m and m[k] not in (None, "", "unbekannt")]
    if len(werte) > 1 and werte[0] != werte[1]:
        raise QuellenFehler("Widerspruechliches Langfuse-Merkmal: " + name)
    return werte[0] if werte else None


def alle_kennungen(h):
    return [int(t.group(1)) for k in ("set_id", "welle_id")
            if (t := TICKET.fullmatch(str(merkmal(h, k))))]


def kennungen(h):
    ids = alle_kennungen(h)
    # Auftrag: gueltige set_id vor welle_id; nie zwei Auftraege fuer einen Lauf.
    return {ids[0]} if ids else set()


def vereinigen(huellen):
    nach_id = {}
    for h in huellen:
        if not h.get("id") or not h.get("traceId"):
            raise QuellenFehler("Langfuse-Huelle ohne Id oder Spurkennung")
        nach_id[h["id"]] = h
    return list(nach_id.values())


def parallel(auftraege):
    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        return list(pool.map(lambda f: f(), auftraege))


def netz_lesen(lesen):
    """Genau ein lauter Retry nur fuer belegte Verbindungsfehler der Grenzen.

    sb._anfrage kennzeichnet URLError/OSError als 'nicht erreichbar'; gh reicht
    Transportfehler als Text weiter. Keine Wiederholung von HTTP/Auth/JSON/Limits.
    """
    try:
        return lesen()
    except (sb.SpurenBackendFehler, QuellenFehler, OSError, http.client.HTTPException) as exc:
        grund = str(exc).lower()
        transport = ('nicht erreichbar', 'tls handshake timeout', 'connection reset',
                     'connection refused', 'connection timed out', 'network is unreachable',
                     'temporary failure in name resolution', 'no such host',
                     'error connecting to', 'unexpected eof', 'i/o timeout',
                     'connectex', 'wsarecv', 'forcibly closed', 'gh-aufruf nach')
        if not isinstance(exc, (ConnectionError, TimeoutError, http.client.HTTPException)) and not any(g in grund for g in transport):
            raise
        sys.stderr.write('Netz-Aussetzer: lesende Abfrage wird nach 5 Sekunden Pause genau einmal wiederholt\n')
        # 5 s, Router/Messung 2026-12-31: fuenf sofortige Versuche trafen
        # denselben Aussetzer. Nur vor dem einzigen zweiten Transport-Versuch.
        time.sleep(5)
    try:
        return lesen()
    except http.client.HTTPException:
        # Antworttext kann Lauf-Inhalte enthalten; nur die Fehlerklasse benennen.
        raise QuellenFehler('Langfuse-Verbindungsabbruch (HTTPException) beim Lesen der Antwort') from None


def langfuse_anfrage(methode, pfad, params=None, body=None):
    if methode != 'GET' or body is not None:
        raise QuellenFehler('Annahme-Zeile erlaubt nur lesende Langfuse-Abfragen')
    return netz_lesen(lambda: sb._anfrage(methode, pfad, params))


def huellen_holen(*args, **kwargs):
    return mb.huellen_holen(*args, **kwargs, anfrage=langfuse_anfrage)


def zeitblock_jobs(von, bis, *, metadaten=None):
    """Halboffene, lueckenlose Zeitbloecke; ein gemeinsamer Pool, nie verschachtelt."""
    jobs = []
    while von < bis:
        ende = min(von + HUELLEN_BLOCK, bis)
        jobs.append(lambda v=von, b=ende: huellen_holen(von=v, bis=b, metadaten=metadaten))
        von = ende
    return jobs


def gh(args):
    def lesen():
        daten, grund = _gh_json(args, str(Path(__file__).resolve().parents[1]))
        if grund:
            raise QuellenFehler(grund)
        return daten
    return netz_lesen(lesen)


def prs_holen(repo, nummern, *, juengste=None, von=None, kopfseite=False, suchkopf=True):
    """Explizite Tickets vollstaendig suchen, sonst zeitlich begrenzter Cursor."""
    if nummern:
        # #6506: nur die Suche braucht den aktuellen Namen; der Cursor-Abruf folgt der Umleitung.
        such_repo = wurzeln.repo_name_aktuell(repo, gh, fehler=QuellenFehler)
        result = []
        for nr in nummern:
            limit = 30  # Vorbild orca_ticket._gemergte_ticket_prs: gh-Standardseite.
            while True:
                rows = gh(["pr", "list", "--repo", such_repo, "--state", "merged", "--search",
                           f"head:ticket/{nr}-", "--limit", str(limit), "--json",
                           "number,headRefName,mergedAt"])
                if not isinstance(rows, list):
                    raise QuellenFehler("gh PR-Suche ohne Liste")
                if len(rows) < limit:
                    result.extend(p for p in rows if p["headRefName"].startswith(f"ticket/{nr}-"))
                    break
                if limit * 2 > 1000:  # GitHub search-Maximum; vor Verdopplung pruefen,
                    # sonst beendet die 1000er-Kappung eine 1920er-Anfrage still.
                    sys.stderr.write("PR-Suche voll: vollstaendiger Cursor-Abruf statt Suchlimit\n")
                    return prs_holen(repo, [])
                limit *= 2  # Vorbild orca_ticket: volle Trefferseite => nachladen.
        # Auftrag letzte Nachbesserung: genau eine UPDATED_AT-Kopfseite je Repo
        # ergänzt den verzögerten Suchindex, keine zweite Vollhistorie.
        if suchkopf:
            frisch = prs_holen(repo, [], kopfseite=True)
            result.extend(p for p in frisch if int(KOPF.match(p['headRefName']).group(1)) in nummern)
        return list({p['number']: p for p in result}.values())
    owner, name = repo.split("/")
    beginn = datetime.now(timezone.utc)
    nachlesen = False
    cursor = None
    seen = set()
    result = {}
    query = """query($owner:String!,$name:String!,$after:String,$n:Int!){
      repository(owner:$owner,name:$name){pullRequests(states:MERGED,first:$n,after:$after,orderBy:{field:UPDATED_AT,direction:DESC}){
        nodes{number headRefName mergedAt updatedAt} pageInfo{hasNextPage endCursor}}}}"""
    while True:
        args = ["api", "graphql", "-f", "query=" + query, "-f", "owner=" + owner,
                "-f", "name=" + name, "-F", "n=" + str(PR_SEITE)]
        if cursor is not None:
            args += ["-f", "after=" + cursor]
        antwort = gh(args)
        if not isinstance(antwort, dict) or antwort.get("errors"):
            raise QuellenFehler("GitHub GraphQL ohne vollstaendige Antwort")
        try:
            conn = antwort["data"]["repository"]["pullRequests"]
            rows, info = conn["nodes"], conn["pageInfo"]
            weiter, cursor = info["hasNextPage"], info["endCursor"]
        except (KeyError, TypeError):
            raise QuellenFehler("GitHub PR-Cursor-Antwort unlesbar") from None
        if not isinstance(rows, list) or type(weiter) is not bool:
            raise QuellenFehler("GitHub PR-Cursor-Antwort unlesbar")
        result.update((p['number'], p) for p in rows if KOPF.match(p["headRefName"]))
        if kopfseite:
            return list(result.values())
        grenze = beginn if nachlesen else von
        if not nachlesen and juengste is not None:
            landungen = {}
            for p in result.values():
                nr = int(KOPF.match(p["headRefName"]).group(1))
                landung = zeit(p["mergedAt"])
                if nr not in landungen or landung > landungen[nr]:
                    landungen[nr] = landung
            if len(landungen) >= juengste:
                grenze = sorted(landungen.values(), reverse=True)[juengste-1]
        # UPDATED_AT absteigend: Eine Aenderung liegt nie VOR der Landung.
        # Ist die letzte Aenderung aelter als die N-te Ticket-Landung (je Repo)
        # bzw. --von, kann keine spaetere Seite ein neueres Ticket enthalten.
        # Strikt '<' erhaelt Gleichstaende; PRs ausgewaehlter Tickets werden
        # danach gezielt vollstaendig gesucht, auch in der anderen Historie.
        if not weiter or (rows and grenze is not None and zeit(rows[-1]["updatedAt"]) < grenze):
            if nachlesen:
                return list(result.values())
            # UPDATED_AT kann PRs vor den Cursor verschieben. Einmal von vorn
            # bis strikt vor Abfragebeginn lesen, nach PR-Nummer vereinigen.
            # Auftrag Runde 4: meist 1 Zusatzseite/Repo, gemessen ca. 1 s/Seite;
            # bei mehr Aenderungen weitere Seiten, keine stille Mengengrenze.
            nachlesen = True
            cursor = None
            seen.clear()
            continue
        if not cursor or cursor in seen:
            raise QuellenFehler("GitHub PR-Cursor wiederholt oder fehlt; Abfrage abgeschnitten")
        seen.add(cursor)


def auftraege_holen(nummern, juengste, von, bis, *, gefunden=()):
    repos = [_projekt_repo(p) for p in (WERKZEUG_PROJEKT, PAPIER_PROJEKT)]
    gruppen = defaultdict(list)
    for repo, rows in zip(repos, parallel([lambda r=r: prs_holen(r, nummern, juengste=juengste if von is None else None, von=von, suchkopf=not gefunden) for r in repos])):
        for p in rows:
            nr = int(KOPF.match(p["headRefName"]).group(1))
            if not nummern or nr in nummern:
                gruppen[nr].append(dict(p, repo=repo))
    # GraphQL-Funde behalten: der Suchindex kann nach einer Landung nachhinken.
    for t in gefunden:
        gruppen[t['nr']].extend(t['prs'])
    for nr, ps in gruppen.items():
        gruppen[nr] = list({(p['repo'], p['number']): p for p in ps}.values())
    fehlt = set(nummern) - set(gruppen)
    if fehlt:
        raise QuellenFehler("Kein gelandeter Auftrag gefunden: " + ", ".join(map(str, sorted(fehlt))))
    tickets = [dict(nr=n, prs=ps, landung=max(zeit(p["mergedAt"]) for p in ps)) for n, ps in gruppen.items()]
    tickets.sort(key=lambda t: (t["landung"], t["nr"]), reverse=True)
    if von is not None:
        tickets = [t for t in tickets if von <= t["landung"] < bis]
    elif not nummern:
        tickets = tickets[:juengste]
    if not nummern and tickets:
        # Die begrenzten Seiten finden Kandidaten, nicht alle PRs eines Tickets.
        # Suche in BEIDEN Repos, damit Tests und letzte Landung vollstaendig sind.
        return auftraege_holen([t["nr"] for t in tickets], juengste, von, bis, gefunden=tickets)
    return tickets


def ticket_laeufe(nummern):
    jobs = [lambda k=k, v=v: huellen_holen(metadaten={k: v})
            for nr in nummern for key in ("set_id", "welle_id")
            for k in (key, "attributes.langsmith.metadata." + key)
            for v in (str(nr), "ticket-" + str(nr))]
    return vereinigen([h for rows in parallel(jobs) for h in rows])


def lauf(h, kosten):
    out = mb.ausgabe_von(h)
    start = mb._hstart(h)
    sitzung = merkmal(h, "anlass") == "sitzung"
    dauer = out.get("duration_s") if out is not None else None
    dauer = dauer if zahl(dauer) and not sitzung else None
    ende = zeit(h["endTime"]) if h.get("endTime") else (
        start + timedelta(seconds=dauer) if dauer is not None else None)
    preis = kosten.get(h["traceId"])
    preis = preis if zahl(preis) else None
    konto = merkmal(h, "konto")
    konto = None if konto in (None, "ungewiss") else str(konto)
    status = out["run_status"] if out is not None else None
    # cli_adapter.py:6932ff definiert genau diese Statuswerte. Andere sind unlesbar, kein Fehlversuch.
    if status not in ("ok", "run_error", "abgebrochen", "empty"):
        status = None
    rolle, anlass, art = (merkmal(h, k) for k in ("rolle", "anlass", "pruef_art"))
    # sitzungs_verbrauch.py: optionaler Zaehler unlesbarer Zeilen am Paket;
    # fehlendes Merkmal bedeutet keine gemeldete Luecke, kein geschaetzter Verbrauch.
    unlesbar = merkmal(h, 'verbrauch_unlesbar') if sitzung else None
    if unlesbar is not None and not str(unlesbar).isdigit():
        raise QuellenFehler('Sitzungs-Paket: verbrauch_unlesbar ist keine Anzahl')
    unlesbar = int(unlesbar) if unlesbar is not None else 0
    # gegencheck.py/Erfassungsvertrag: nur diese vier Arten sind Pruefungen;
    # z.B. 'smoke' ist keine fachliche Pruefung und bleibt Uebriges.
    pruefung = anlass == "pruefung" or art in ("audit", "plan", "kontra", "treue") or str(rolle).startswith("pruefer") or rolle in ("kontra", "treue")
    stufe = merkmal(h, "bau_stufe")
    try:
        stufe = int(stufe) if stufe is not None else None
    except (ValueError, TypeError):
        stufe = None  # Optionale externe Erfassung: sichtbar als nicht erfasst.
    if sitzung:
        posten = SITZUNG
    elif status is not None and status != "ok":
        posten = "Fehlversuche"
    elif stufe is not None and stufe > 0:
        posten = "Hochstufen"
    elif rolle == "planer":
        posten = "Planung"
    elif pruefung:
        posten = "Prüfung"
    elif anlass == "bau":
        posten = "Bau"
    else:
        posten = "Übriges"
    return dict(id=h["id"], start=start, ende=ende, dauer_s=dauer, listenpreis_usd=preis,
                konto=konto, modell=merkmal(h, "model"), kostenart=merkmal(h, "kostenart"),
                status=status, posten=posten, sitzung=sitzung, pruefung=pruefung,
                pruef_art=art, rolle=rolle, pruefung_id=merkmal(h, "pruefung_id"), bau=anlass == "bau",
                verbrauch_unlesbar=unlesbar, listenpreis_mindestwert=preis is not None and bool(unlesbar),
                nachrichten_mindestwert=sitzung and str(merkmal(h, 'verbrauch_nachrichten')).isdigit() and bool(unlesbar),
                stufe=stufe, kennungen=kennungen(h), doppelte_kennung=len(set(alle_kennungen(h))) > 1,
                export_fehler=sitzung and status == 'run_error',
                verbrauch_von=zeit(merkmal(h, "verbrauch_von")) if sitzung and merkmal(h, "verbrauch_von") else None,
                verbrauch_bis=zeit(merkmal(h, "verbrauch_bis")) if sitzung and merkmal(h, "verbrauch_bis") else None,
                nachrichten=merkmal(h, "verbrauch_nachrichten") if sitzung else None,
                kontingent_start=merkmal(h, "kontingent_start"),
                kontingent_ende=out.get("kontingent_ende") if out is not None else None)


def zusammen(liste):
    preise = [r["listenpreis_usd"] for r in liste if r["listenpreis_usd"] is not None]
    dauern = [r["dauer_s"] for r in liste if r["dauer_s"] is not None]
    nachrichten = [int(r['nachrichten']) for r in liste
                   if r['sitzung'] and str(r['nachrichten']).isdigit()]
    return dict(anzahl=len(liste), listenpreis_usd=sum(preise) if preise else None,
                ohne_preis=len(liste)-len(preise), dauer_s=sum(dauern) if dauern else None,
                ohne_dauer=len(liste)-len(dauern), ohne_konto=sum(r["konto"] is None for r in liste),
                status_unlesbar=sum(r["status"] is None for r in liste),
                # sitzungs_verbrauch.py schreibt denselben Gesamtzaehler an
                # jedes Paket: Hoechstwert, nie je Modell/Tag vervielfachen.
                # 0 ohne Pakete: keine gemeldete Luecke, kein Verbrauchswert.
                verbrauch_unlesbar=max((r['verbrauch_unlesbar'] for r in liste), default=0),
                listenpreis_mindestwert=bool(preise) and any(
                    r['listenpreis_usd'] is None or r['listenpreis_mindestwert'] for r in liste),
                # 0 ohne Sitzungs-Paket ist die leere Summe; mit Paket und
                # ohne lesbare Zahl dagegen None, damit nichts als null gilt.
                sitzungs_nachrichten=(sum(nachrichten) if nachrichten else
                                      None if any(r['sitzung'] for r in liste) else 0),
                sitzungs_nachrichten_mindestwert=bool(nachrichten) and any(
                    r['nachrichten_mindestwert'] or (r['sitzung'] and not str(r['nachrichten']).isdigit())
                    for r in liste))


def punkte(text):
    if not isinstance(text, str) or not text:
        return None
    result = []
    try:
        for teil in text.split(";"):
            match = PUNKT.fullmatch(teil.strip())
            if not match:
                return None
            code, fenster, prozent, messzeit, reset = match.groups()
            p, t = float(prozent), float(messzeit)
            r = None if reset == "unbekannt" else float(reset)
            if not zahl(p) or p > 100 or not zahl(t) or (r is not None and not zahl(r)):
                return None  # 100: Prozent-Skala laut Erfassungsformat; sonst unlesbar.
            result.append((code, fenster, p, t, r))
    except ValueError:
        return None
    return result


def modell_hat_stand(r):
    # lauf_kosten.kontingent_stand: agy liefert nur für Modelle mit 'gemini'
    # einen Stand. Fehlendes Modell belegt keine Teilnahme am Gemini-Fenster.
    return r['konto'] != 'agy' or (r['modell'] is not None and 'gemini' in r['modell'].lower())


def laufspanne(r):
    if r['sitzung']:
        return r['verbrauch_von'], r['verbrauch_bis']
    # Auftrag: offenes Ende höchstens KONTO_VORLAUF aktiv, nicht monatslang.
    return r['start'], r['ende'] if r['ende'] is not None else r['start'] + KONTO_VORLAUF


class KontingentIndex:
    """Ein Bericht, ein Index: Punkte einmal parsen, Zeitspannen binär suchen."""

    def __init__(self, laeufe):
        self.staende = {}
        gruppen, konten = defaultdict(lambda: defaultdict(set)), defaultdict(list)
        self.ohne_spanne = defaultdict(list)
        for r in laeufe:
            ps = tuple(punkte(r[feld]) for feld in ('kontingent_start', 'kontingent_ende'))
            self.staende[r['id']] = ps
            konto = r['konto']
            if not konto or r['export_fehler'] or not modell_hat_stand(r):
                continue
            for werte in ps:
                if werte is not None:
                    for code, fenster, p, t, reset in werte:
                        gruppen[konto][code, fenster].add((t, p, reset))
            links, rechts = laufspanne(r)
            if links is None or rechts is None:
                self.ohne_spanne[konto].append(r)
            else:
                konten[konto].append((links.timestamp(), rechts.timestamp(), r))
        self.reihen = {}
        for konto, reihen in gruppen.items():
            self.reihen[konto] = {}
            for key, werte in reihen.items():
                geordnet = []
                for punkt in sorted(werte, key=lambda p: (p[0], p[1])):
                    if geordnet and punkt[:2] == geordnet[-1][:2]:
                        alt, neu = geordnet[-1][2], punkt[2]
                        if alt is not None and neu is not None and abs(alt-neu) <= RESET_TOLERANZ:
                            continue
                    geordnet.append(punkt)
                self.reihen[konto][key] = ([p[0] for p in geordnet], geordnet)
        self.laeufe = {}
        for konto, spans in konten.items():
            spans.sort(key=lambda s: (s[0], s[1], s[2]['id']))
            max_enden = []
            ende = -math.inf
            for _, rechts, _ in spans:
                ende = max(ende, rechts)
                max_enden.append(ende)
            self.laeufe[konto] = ([s[0] for s in spans], max_enden, spans)

    def ueberlappende(self, konto, links, rechts):
        result = list(self.ohne_spanne[konto])
        if konto in self.laeufe:
            starts, enden, spans = self.laeufe[konto]
            # Inklusive Grenzen erhalten Ein-Nachricht-Pakete (Beginn == Ende).
            anfang = bisect_left(enden, links)
            ende = bisect_right(starts, rechts)
            result.extend(r for _, b, r in spans[anfang:ende] if b >= links)
        return result

    def punkte_im_fenster(self, konto, von, bis):
        result = {}
        for key, (zeiten, werte) in self.reihen.get(konto, {}).items():
            # Letzter Zeitpunkt davor/erster danach, einschließlich aller
            # widersprechenden Messungen mit demselben Zeitstempel.
            links, rechts = bisect_left(zeiten, von), bisect_right(zeiten, bis)
            if links:
                links = bisect_left(zeiten, zeiten[links-1])
            if rechts < len(zeiten):
                rechts = bisect_right(zeiten, zeiten[rechts])
            result[key] = werte[links:rechts]
        return result


def kontingent(ziele, alle, lesen, *, index=None):
    """Preis * Zeitueberlappung verteilt Prozentpunkte, nicht bezahlte Dollar.

    Handbeispiel im Test: 10 Prozentpunkte, Gewichte 2*1 und 6*0.5 => 4 und 6.
    Reset-Wechsel werden nie ueberbrueckt; berechenbare Reste sind Schaetzungen.
    """
    if lesen and index is None:
        index = KontingentIndex(alle)
    ids = {r["id"] for r in ziele}
    betraege, gruende = defaultdict(float), defaultdict(set)
    abdeckung = defaultdict(list)
    for r in ziele:
        if not lesen:
            gruende[r["id"]].add("nicht abgefragt")
        elif r["sitzung"]:
            gruende[r["id"]].add("Sitzungs-Paket: Laufzeit nicht erfasst")
        elif not r["konto"]:
            gruende[r["id"]].add("Konto nicht erfasst")
        elif not modell_hat_stand(r):
            gruende[r['id']].add('kein Kontingent-Stand für dieses Modell')
        elif r['ende'] is None:
            gruende[r['id']].add('Endzeit fehlt; Aktivität auf Konto-Vorlauf begrenzt')
        elif any(ps is None for ps in index.staende[r['id']]):
            gruende[r["id"]].add("Stand fehlt oder ist unlesbar")
    if lesen:
        for konto in {r["konto"] for r in ziele if r["konto"]}:
            ziel = [r for r in ziele if r["konto"] == konto and not r["sitzung"] and modell_hat_stand(r)]
            if not ziel:
                continue
            von = min(r["start"].timestamp() for r in ziel)
            bis = max(laufspanne(r)[1].timestamp() for r in ziel)
            reihen = index.punkte_im_fenster(konto, von, bis)
            for (code, fenster), geordnet in reihen.items():
                reset_anker = None
                for a, b in zip(geordnet, geordnet[1:]):
                    t0, p0, reset0 = a
                    t1, p1, reset1 = b
                    ueberlappt = []
                    for r in index.ueberlappende(konto, t0, t1):
                        if r["sitzung"]:
                            verbrauch_von, verbrauch_bis = r["verbrauch_von"], r["verbrauch_bis"]
                            if verbrauch_von is None or verbrauch_bis is None or (verbrauch_von.timestamp() <= t1 and verbrauch_bis.timestamp() >= t0):
                                ueberlappt.append((r, None))
                            continue
                        ende = r["ende"]
                        if ende is None:
                            if r['start'].timestamp() < t1 and (r['start'] + KONTO_VORLAUF).timestamp() > t0:
                                ueberlappt.append((r, None))
                            continue
                        dauer = (ende-r["start"]).total_seconds()
                        schnitt = min(t1, ende.timestamp()) - max(t0, r["start"].timestamp())
                        if schnitt > 0:
                            # 0: Auftrag/Audit – run_error mit Dauer 0 und ohne
                            # Preis hat kein Modell gestartet, also kein Gewicht.
                            nicht_gestartet = r['status'] == 'run_error' and r['dauer_s'] == 0 and r['listenpreis_usd'] is None
                            gewicht = (0 if nicht_gestartet else None if r['listenpreis_usd'] is None or dauer <= 0
                                       else r['listenpreis_usd'] * schnitt / dauer)
                            ueberlappt.append((r, gewicht))
                    betroffen = [r for r, _ in ueberlappt if r['id'] in ids]
                    for r in betroffen:
                        abdeckung[r['id'], code, fenster].append((t0, t1))
                    # Andere Kuerzel zaehlen nur in der tatsaechlich gemeinsam
                    # ueberlappten Laufzeit, nicht pauschal fuer den ganzen Auftrag.
                    mehrdeutig = set()
                    for (anderer_code, anderes_fenster), andere in reihen.items():
                        if anderer_code == code or anderes_fenster != fenster:
                            continue
                        for r in betroffen:
                            r_ende = r['ende'].timestamp() if r['ende'] else t1
                            if (any(max(t0, r['start'].timestamp()) <= p[0] <= min(t1, r_ende)
                                    for p in andere) or
                                    any(min(t1, y[0], r_ende) > max(t0, x[0], r['start'].timestamp())
                                        for x, y in zip(andere, andere[1:]))):
                                mehrdeutig.add(r['id'])
                                gruende[r['id']].add('mehrere Anmeldungen fuer ' + fenster)
                    if p1 > p0:
                        # Vereinigung der erfassten Laufzeiten, nicht ihre Summe:
                        # parallele Laeufe duerfen eine zeitliche Luecke nicht verdecken.
                        gedeckt_bis = t0
                        for links, rechts in sorted(
                                (max(t0, r['start'].timestamp()), min(t1, r['ende'].timestamp()))
                                for r, _ in ueberlappt if not r['sitzung'] and r['ende'] is not None):
                            if links > gedeckt_bis:
                                break
                            gedeckt_bis = max(gedeckt_bis, rechts)
                        if gedeckt_bis < t1:
                            for r in betroffen:
                                gruende[r['id']].add('nicht erfasste Nutzung möglich')
                    grund = None
                    if reset0 is None or reset1 is None:
                        reset_anker = None
                        grund = "Reset unbekannt"
                    elif abs(reset0-reset1) > RESET_TOLERANZ:
                        reset_anker = reset1
                        grund = 'Reset im Messintervall'
                    elif t1 <= t0:
                        grund = "widerspruechliche Messpunkte"
                    elif p1 < p0:
                        grund = "Stand faellt ohne belegten Reset"
                    elif p1 == p0:
                        # Belegter Stillstand braucht weder Preis noch Verteilgewicht.
                        if reset_anker is None:
                            reset_anker = reset0
                        for r in betroffen:
                            if r['id'] not in mehrdeutig:
                                betraege[r['id'], konto, code, fenster, reset_anker] += 0
                        continue
                    elif not ueberlappt:
                        grund = "kein Lauf ueberlappt das Messintervall"
                    elif any(g is None for _, g in ueberlappt):
                        grund = "Listenpreis oder Laufzeit eines beteiligten Laufs fehlt"
                    elif sum(g for _, g in ueberlappt) <= 0:
                        grund = "Verteilgewicht ist null"
                    if grund:
                        for r in betroffen:
                            gruende[r["id"]].add(grund)
                        continue
                    if reset_anker is None:
                        reset_anker = reset0
                    gesamt = sum(g for _, g in ueberlappt)
                    for r, gewicht in ueberlappt:
                        if r["id"] in ids and r['id'] not in mehrdeutig:
                            betraege[r["id"], konto, code, fenster, reset_anker] += (p1-p0)*gewicht/gesamt
    result = []
    for r in ziele:
        if lesen and not r['sitzung'] and r['konto'] and modell_hat_stand(r) and not gruende[r['id']].intersection({'Stand fehlt oder ist unlesbar'}):
            reihen_lauf = [intervalle for (i, _, _), intervalle in abdeckung.items() if i == r['id']]
            ganz = bool(reihen_lauf) and r['ende'] is not None
            for intervalle in reihen_lauf:
                bis_gedeckt = r['start'].timestamp()
                for links, rechts in sorted(intervalle):
                    if links > bis_gedeckt:
                        break
                    bis_gedeckt = max(bis_gedeckt, rechts)
                if r['ende'] is None or bis_gedeckt < r['ende'].timestamp():
                    ganz = False
            if not ganz:
                gruende[r['id']].add('Laufzeit nicht ganz abgedeckt')
        anteile = [dict(konto=k, kuerzel=c, fenster=f, reset=reset, prozentpunkte=p)
                   for (i, k, c, f, reset), p in sorted(betraege.items()) if i == r["id"]]
        result.append(dict(id=r["id"], anteile=anteile, ungewiss=sorted(gruende[r["id"]])))
    return result


def vortest_status(prs):
    ergebnisse = []
    for p in prs:
        checks = p.get("statusCheckRollup")
        if not isinstance(checks, list):
            ergebnisse.append("unbekannt")
            continue
        matches = [c for c in checks if c.get("name") == "ks-vortest"]
        if not matches:
            ergebnisse.append("unbekannt")
        elif _rollup_rot(p, 'ks-vortest'):
            ergebnisse.append("rot")
        elif any(c.get("status") == "COMPLETED" and c.get("conclusion") == "SUCCESS" for c in matches):
            ergebnisse.append("grün")
        else:
            ergebnisse.append("unbekannt")
    return "rot" if "rot" in ergebnisse else "grün" if ergebnisse and all(s == "grün" for s in ergebnisse) else "unbekannt"


def pakete_entdoppeln(laeufe):
    """Nur exakt belegte Wiederholungen entfernen; Teilüberlappung bleibt laut."""
    result, gesehen, gruppen = [], set(), defaultdict(list)
    doppelt = moeglich = 0  # Leere Zähler; je entfernter Hülle bzw. überlappendem Paar.
    for r in sorted(laeufe, key=lambda r: (r['start'], r['id'])):
        if r['sitzung'] and r['status'] == 'ok':
            gruppe = tuple(sorted(r['kennungen'])), r['rolle'], r['modell']
            von, bis = r['verbrauch_von'], r['verbrauch_bis']
            if von is not None and bis is not None and str(r['nachrichten']).isdigit():
                key = gruppe, von, bis, int(r['nachrichten'])
                if key in gesehen:
                    doppelt += 1
                    continue
                gesehen.add(key)
            if von is not None and bis is not None:
                moeglich += sum(von <= b and bis >= a for a, b in gruppen[gruppe])
                gruppen[gruppe].append((von, bis))
        result.append(r)
    return result, doppelt, moeglich


def zeile(ticket, laeufe, alle, kontingent_lesen, *, index=None):
    landung = ticket["landung"]
    drin, spaet = [], []
    export_fehler = sum(r['export_fehler'] for r in laeufe)
    laeufe, doppelte_pakete, moegliche_doppelungen = pakete_entdoppeln(laeufe)
    for r in laeufe:
        if r['export_fehler']:
            continue
        start = r["verbrauch_von"] if r["sitzung"] and r["verbrauch_von"] is not None else r["start"]
        ist_spaet = start >= landung if r["sitzung"] else start > landung
        (spaet if ist_spaet else drin).append(r)
    posten = []
    for name in POSTEN:
        rs = [r for r in drin if r["posten"] == name]
        gruppen = defaultdict(list)
        for r in rs:
            gruppen[r["modell"], r["konto"]].append(r)
        posten.append(dict(name=name, **zusammen(rs), modelle_konten=[
            dict(modell=m, konto=k, kostenarten=sorted({r["kostenart"] for r in gr if r["kostenart"]}),
                 kostenart_unbekannt=sum(r["kostenart"] is None for r in gr),
                 **zusammen(gr)) for (m, k), gr in gruppen.items()]))
    vorgaenge = {art: defaultdict(list) for art in RUNDEN_ARTEN}
    for r in drin:
        if r['pruef_art'] in vorgaenge and r['pruefung_id']:
            vorgaenge[r['pruef_art']][r['pruefung_id']].append(r)
    # Nur die Enden der gekennzeichneten Pruefer-Laeufe sind Zeitanker.
    # Reviews bilden keine Kette, die spaetere unbekannte Laeufe verschluckt.
    audit_enden = {kennung: max(r['ende'] for r in rs)
                   for kennung, rs in vorgaenge['audit'].items()
                   if all(r['ende'] is not None for r in rs)}
    code_reviews = {}
    for r in drin:
        if r['rolle'] != 'pruefer-audit' or r['pruef_art'] is not None or r['pruefung_id']:
            continue
        passend = [kennung for kennung, ende in audit_enden.items()
                   if ende <= r['start'] <= ende + CODE_REVIEW_ABSTAND]
        if passend:
            # Bei mehreren nahen Runden gehoert der Review zur zuletzt beendeten.
            # Gleiche Enden werden nach Kennung stabil aufgeloest, nie API-Reihenfolge.
            code_reviews[r['id']] = max(passend, key=lambda k: (audit_enden[k], k))
    # Eine Kennung mit mehreren Plaetzen/Versuchen zaehlt erst mit einem ok.
    # Reine Ausfaelle sind weder Pruefrunde noch Beginn von Nacharbeit.
    runden = {art: {kennung: rs for kennung, rs in gruppen.items()
                    if any(r['status'] == 'ok' for r in rs)}
              for art, gruppen in vorgaenge.items()}
    unbekannte_runden = {art: {kennung for kennung, rs in gruppen.items()
                              if kennung not in runden[art] and any(r['status'] is None for r in rs)}
                        for art, gruppen in vorgaenge.items()}
    gescheitert = {art: len(vorgaenge[art])-len(runden[art])-len(unbekannte_runden[art])
                  for art in RUNDEN_ARTEN}
    audits = runden['audit']
    # Erst NACH der Statuswertung ergaenzen: ein erfolgreicher Review darf
    # eine reine Ausfallrunde nicht zur erfolgreichen Pruefrunde machen.
    for r in drin:
        kennung = code_reviews.get(r['id'])
        if kennung in audits:
            audits[kennung].append(r)
    nacharbeit = None
    if audits:
        erste = min(audits.values(), key=lambda rs: min(r["start"] for r in rs))
        if all(r["ende"] is not None for r in erste):
            ende = max(r["ende"] for r in erste)
            nacharbeit = sum(r["bau"] and r['rolle'] not in ('planer', 'test-schreiber')
                             and r["start"] > ende for r in drin)
    # Bekannte andere Adapter-Arten sind keine Erfassungsluecke. Bei fehlender
    # Art grenzt eine eindeutige Rolle die Unsicherheit auf genau diese Art ein.
    unvollstaendig = {art: not any(not r['sitzung'] for r in drin) or bool(unbekannte_runden[art]) or any(r['id'] not in code_reviews and r['pruefung'] and (
        (r['pruef_art'] is None and (r['rolle'] not in ROLLEN_ARTEN or ROLLEN_ARTEN[r['rolle']] == art))
        or (r['pruef_art'] == art and not r['pruefung_id']))
        for r in drin) for art in RUNDEN_ARTEN}
    if kontingent_lesen and index is None:
        index = KontingentIndex(pakete_entdoppeln(alle)[0])
    anteile = kontingent(drin, alle, kontingent_lesen, index=index)
    return dict(nr=ticket["nr"], landung=landung, **zusammen(drin), posten=posten,
                laeufe=drin, nach_der_landung=dict(**zusammen(spaet), laeufe_details=spaet),
                tests=vortest_status(ticket["prs"]), pruefrunden={k: len(v) for k, v in runden.items()},
                gescheiterte_pruefrunden=gescheitert,
                code_reviews_zeitlich_zugeordnet=len(code_reviews),
                pruefrunden_unvollstaendig=unvollstaendig,
                gescheiterte_paket_exporte=export_fehler,
                doppelte_pakete=doppelte_pakete, moegliche_doppelungen=moegliche_doppelungen,
                doppelte_kennungen=sum(r['doppelte_kennung'] for r in drin),
                pruefungen_ohne_kennung=sum(r['id'] not in code_reviews and r["pruefung"] and not r["pruefung_id"] for r in drin),
                pruefungen_ohne_art=sum(r['id'] not in code_reviews and r["pruefung"] and not r["pruef_art"] for r in drin),
                nacharbeit=nacharbeit, nacharbeit_unvollstaendig=unvollstaendig['audit'] or nacharbeit is None,
                bau_stufe_nicht_erfasst=sum(r["bau"] and r['rolle'] not in ('planer', 'test-schreiber')
                                           and r["stufe"] is None for r in drin),
                sitzungs_pakete=sum(r["sitzung"] for r in drin),
                kontingent=anteile, kontingent_summe=kontingent_summe(anteile))


def kontingent_summe(laeufe):
    """Geschaetzte Anteile je Konto/Anmeldung/Fenster, Reset-Jitter vereinigt."""
    summen, gruende = defaultdict(float), defaultdict(int)
    # Kleinster Reset als stabiler Anker, unabhaengig von Ticket-/API-Reihenfolge.
    # RESET_TOLERANZ gilt zum Anker: keine Kette ueber immer fernere Resets.
    anteile = sorted((a for r in laeufe for a in r['anteile']),
                     key=lambda a: (a['konto'], a['kuerzel'], a['fenster'], a['reset']))
    anker = {}
    for a in anteile:
        key = a['konto'], a['kuerzel'], a['fenster']
        reset = a['reset']
        if key not in anker or reset - anker[key] > RESET_TOLERANZ:
            anker[key] = reset
        summen[*key, anker[key]] += a['prozentpunkte']
    for r in laeufe:
        for grund in r["ungewiss"]:
            gruende[grund] += 1  # Ein Grund pro betroffenem Lauf (kontingent liefert Sets).
    return dict(anteile=[dict(konto=k, kuerzel=c, fenster=f, reset=reset, prozentpunkte=p)
                         for (k, c, f, reset), p in sorted(summen.items())],
                laeufe=len(laeufe),
                rest_ungewiss_laeufe=sum(bool(r["ungewiss"]) for r in laeufe),
                gruende=dict(sorted(gruende.items())))


def ausgangswert(zeilen, kontingent_lesen):
    alle = [r for z in zeilen for r in z["laeufe"]]
    preise = [z["listenpreis_usd"] for z in zeilen if z["listenpreis_usd"] is not None]
    nacharbeit = [z["nacharbeit"] for z in zeilen if not z['nacharbeit_unvollstaendig']]
    audits = [z['pruefrunden']['audit'] for z in zeilen if not z['pruefrunden_unvollstaendig']['audit']]
    paketpreise = [z['listenpreis_usd'] for z in zeilen if z['sitzungs_pakete'] and z['listenpreis_usd'] is not None]
    return dict(auftraege=len(zeilen),
                kontingent_abgefragt=kontingent_lesen,
                kontingent_summe=kontingent_summe([r for z in zeilen for r in z['kontingent']]),
                listenpreis_summe_usd=sum(preise) if preise else None,
                listenpreis_median_bekannter_anteil_usd=statistics.median(preise) if preise else None,
                listenpreis_median_fallzahl=len(preise),
                listenpreis_median_mit_paket_bekannter_anteil_usd=statistics.median(paketpreise) if paketpreise else None,
                listenpreis_median_mit_paket_fallzahl=len(paketpreise),
                listenpreis_summe_mindestwert=bool(preise),
                gescheiterte_paket_exporte=sum(z['gescheiterte_paket_exporte'] for z in zeilen),
                doppelte_kennungen=sum(z['doppelte_kennungen'] for z in zeilen),
                auftraege_mit_unvollstaendigem_preis=sum(z['listenpreis_usd'] is None or z['listenpreis_mindestwert'] for z in zeilen),
                verbrauch_unlesbar=sum(z['verbrauch_unlesbar'] for z in zeilen),
                auftraege_ganz_ohne_preis=sum(z["listenpreis_usd"] is None for z in zeilen),
                posten={name: zusammen([r for r in alle if r["posten"] == name]) for name in POSTEN},
                median_audit_runden=statistics.median(audits) if audits else None,
                audit_runden_unvollstaendig=len(zeilen)-len(audits),
                median_nacharbeit=statistics.median(nacharbeit) if nacharbeit else None,
                nacharbeit_unbekannt=len(zeilen)-len(nacharbeit),
                anteil_ohne_preis=sum(r["listenpreis_usd"] is None for r in alle)/len(alle) if alle else None,
                anteil_ohne_konto=sum(r["konto"] is None for r in alle)/len(alle) if alle else None,
                ohne_sitzungs_paket=sum(not z["sitzungs_pakete"] for z in zeilen),
                auftraege_ohne_sitzungs_paket=[z['nr'] for z in zeilen if not z['sitzungs_pakete']])


def bericht(nummern, juengste, von, bis, kontingent_lesen, baseline, jetzt):
    tickets = auftraege_holen(nummern, juengste, von, bis)
    huellen = ticket_laeufe([t["nr"] for t in tickets])
    starts = [zeit(merkmal(h, "verbrauch_von"))
              if merkmal(h, "anlass") == "sitzung" and merkmal(h, "verbrauch_von")
              else mb._hstart(h) for h in huellen]
    anfang = min(starts + [t["landung"] for t in tickets]) if tickets else von
    # Die Auftragsspanne endet an der Annahme. Spaetere eigene Laeufe werden
    # weiterhin aus der unbeschraenkten Kennungssuche separat ausgewiesen.
    ende = max(t["landung"] for t in tickets) + ZEITSCHRITT if tickets else bis
    fenster_von, fenster_bis = (von, bis) if baseline else (anfang, ende)
    if anfang is not None and ende is not None:
        umfeld = vereinigen([h for rows in parallel(zeitblock_jobs(
            min(anfang, fenster_von), max(ende, fenster_bis))) for h in rows])
    else:
        umfeld = []
    # Kontonutzung kann vor dem ersten Ticket-Lauf beginnen; Vorlauf siehe Konstante.
    # Bis zum Berichtsstand lesen, damit ein spaeterer Messpunkt die Endluecke
    # schliessen kann. Keine zusaetzliche Abfrage je Auftrag.
    konto_huellen = []
    if kontingent_lesen and huellen:
        konten = {merkmal(h, "konto") for h in huellen} - {None, "ungewiss"}
        ende_konto = max(jetzt, ende, max(
            zeit(h["endTime"]) if h.get("endTime") else mb._hstart(h) for h in huellen)) + ZEITSCHRITT
        jobs = [job for konto in konten for k in ("konto", "attributes.langsmith.metadata.konto")
                for job in zeitblock_jobs(anfang-KONTO_VORLAUF, ende_konto, metadaten={k: konto})]
        for rows in parallel(jobs):
            # Auch nicht ueberlappende Huellen koennen den Nachbarpunkt tragen.
            konto_huellen.extend(rows)
    huellen = vereinigen(huellen + umfeld + konto_huellen)
    lange_laeufe = sum(merkmal(h, 'anlass') != 'sitzung' and h.get('endTime') is not None
                       and zeit(h['endTime'])-mb._hstart(h) > KONTO_VORLAUF for h in huellen)
    if kontingent_lesen and lange_laeufe:
        sys.stderr.write(f'Kontohistorie: {lange_laeufe} gefundene Laeufe laenger als 24 Stunden Vorlauf (⚠ BAUCH); fruehere Mitlaeufer koennen fehlen\n')
    kosten = {}
    # Bestehender URL-sicherer Chunk aus dem gemeinsamen Leser; insgesamt hoechstens PARALLEL.
    jobs = [lambda teil=huellen[i:i+mb.KOSTEN_CHUNK]: mb.kosten_holen(teil, anfrage=langfuse_anfrage)
            for i in range(0, len(huellen), mb.KOSTEN_CHUNK)]
    for teil in parallel(jobs):
        kosten.update(teil)
    alle = [lauf(h, kosten) for h in huellen]
    def checks(p):
        antwort = gh(["pr", "view", str(p["number"]), "--repo", p["repo"], "--json", "statusCheckRollup"])
        if not isinstance(antwort, dict):
            raise QuellenFehler("gh Pruefstatus ohne Objekt")
        return dict(p, **antwort)
    ps = [p for t in tickets for p in t["prs"]]
    gelesen = parallel([lambda p=p: checks(p) for p in ps])
    nach_pr = {(p["repo"], p["number"]): p for p in gelesen}
    for t in tickets:
        t["prs"] = [nach_pr[p["repo"], p["number"]] for p in t["prs"]]
    index = KontingentIndex(pakete_entdoppeln(alle)[0]) if kontingent_lesen else None
    nach_ticket = defaultdict(list)
    for r in alle:
        for nr in r['kennungen']:
            nach_ticket[nr].append(r)
    zeilen = [zeile(t, nach_ticket[t['nr']], alle, kontingent_lesen, index=index) for t in tickets]
    ohne_fehler = [r for r in alle if not r['export_fehler']]
    ohne = [r for r in ohne_fehler if not r["kennungen"] and fenster_von <= r["start"] < fenster_bis]
    return dict(stand=jetzt, fenster=dict(von=fenster_von, bis_exklusive=fenster_bis), auftraege=zeilen,
                ohne_auftrag=dict(**zusammen(ohne), pruefungen=sum(r["pruefung"] for r in ohne),
                    gescheiterte_paket_exporte=sum(r['export_fehler'] for r in alle if not r['kennungen'] and fenster_von <= r['start'] < fenster_bis)),
                doppelte_kennungen=sum(r['doppelte_kennung'] for r in alle),
                ausgangswert=ausgangswert(zeilen, kontingent_lesen) if baseline else None,
                hinweise=["Listenpreise sind Gegenwerte, keine bezahlten Betraege; fehlende Werte bleiben unbekannt.",
                          "Sitzungs-Pakete werden nicht zeitanteilig geteilt; Kontingent immer ungewiss.",
                          "Kontingent-Anteile sind geschätzt: Der ganze gemessene Anstieg wird auf die erfassten Läufe verteilt; "
                          "nicht erfasste Nutzung kann darin enthalten sein. Der Wert ist weder Unter- noch Obergrenze."] +
                         (["Kontohistorie: 24 Stunden Vorlauf (⚠ BAUCH); Adapter ohne feste Laufzeitgrenze. "
                           "Noch frueher gestartete Mitlaeufer koennen fehlen; " + str(lange_laeufe) + " gefundene Laeufe laenger als der Vorlauf."]
                          if kontingent_lesen else []))


def dezimal(wert, stellen):
    return f"{wert:.{stellen}f}".replace(".", ",")


def dollar(wert):
    # Auftrag Nachbesserung: 2 Dollar-Nachkommastellen; positive Kleinstwerte
    # unter 0,01 nicht zu null runden. JSON bleibt unveraendert genau.
    if wert is None:
        return "unbekannt"
    return ("unter 0,01" if 0 < wert < 0.01 else dezimal(wert, 2)) + " Dollar"


def mediantext(wert):
    # 1 Nachkommastelle: Auftrag Nachbesserung nach echter Probe;
    # nur Text runden, genaue JSON-Mediane und positive Kleinstwerte erhalten.
    if wert is None:
        return 'unbekannt'
    return 'unter 0,1' if 0 < wert < 0.1 else dezimal(wert, 1)


def preis(z):
    wert = z["listenpreis_usd"]
    return "Listenpreis unbekannt" if wert is None else (
        ("mindestens " if z["listenpreis_mindestwert"] else "") + dollar(wert) + " Listenpreis")


def minuten(wert):
    # 60 Sekunden je Minute; Auftrag: Minuten, 1 Nachkommastelle lesbar.
    return "unbekannt" if wert is None else dezimal(wert / 60, 1) + " min"


def dauertext(summe):
    """Fehlende Laufzeiten machen jede bekannte Teilsumme zum Mindestwert."""
    return ('mindestens ' if summe['ohne_dauer'] and summe['dauer_s'] is not None else '') + minuten(summe['dauer_s'])


def nachrichtentext(summe):
    wert = summe['sitzungs_nachrichten']
    if wert is None:
        return 'unbekannt'
    return ('mindestens ' if summe['sitzungs_nachrichten_mindestwert'] else '') + str(wert)


def zeittext(wert):
    # Auftrag: UTC-Zeiten auf die Minute, Sekunden nur im JSON.
    return "unbekannt" if wert is None else zeit(wert).strftime("%Y-%m-%d %H:%M")


def prozentpunkte(wert):
    # Auftrag: 1 Nachkommastelle; positive Werte unter 0,1 bleiben sichtbar.
    return ("unter 0,1" if 0 < wert < 0.1 else dezimal(wert, 1)) + " Prozentpunkte"


def anteiltext(a):
    reset = datetime.fromtimestamp(a['reset'], timezone.utc) if a['reset'] is not None else None
    return (f"Konto {sicher(a['konto'])}/{sicher(a['kuerzel'])}:{sicher(a['fenster'])} "
            f"Reset {zeittext(reset)}: geschätzt {prozentpunkte(a['prozentpunkte'])}")


def sicher(wert):
    # Nur Metadaten; Markdown-Zeilenumbrueche und Tabellenzeichen neutralisieren.
    return str(wert).replace("\n", " ").replace("\r", " ").replace("|", "/")


def rundentext(z, art):
    n = z['pruefrunden'][art]
    if z['pruefrunden_unvollstaendig'][art]:
        return 'mindestens ' + str(n) if n else 'unbekannt'
    return str(n)


def nacharbeittext(z):
    n = z['nacharbeit']
    if n is None or (z['nacharbeit_unvollstaendig'] and not n):
        return 'unbekannt'
    return ('mindestens ' if z['nacharbeit_unvollstaendig'] else '') + str(n)


def text(b, *, laeufe=False):
    out = [f"Befehl: `{sicher(b['befehl'])}` · UTC {zeittext(b['fenster']['von'])} bis {zeittext(b['fenster']['bis_exklusive'])} (Ende ausgeschlossen) · Stand {zeittext(b['stand'])}"]
    for z in b["auftraege"]:
        out.append(f"- **#{z['nr']}** · letzte Landung {zeittext(z['landung'])} · {preis(z)} · ohne Listenpreis {z['ohne_preis']} · Tests {z['tests']} · Audit {rundentext(z, 'audit')} Runden · Plan {rundentext(z, 'plan')} Runden · Nacharbeit {nacharbeittext(z)}")
        for p in z["posten"]:
            if not p['anzahl']:
                if p['name'] in ('Planung', 'Bau', 'Prüfung', 'Fehlversuche', 'Hochstufen'):
                    out.append(f"  - {p['name']}: keine")
                continue
            out.append(f"  - {p['name']}: {p['anzahl']} Läufe · Dauer {dauertext(p)} (ohne Dauer {p['ohne_dauer']}) · {preis(p)} · ohne Listenpreis {p['ohne_preis']}")
            for g in p["modelle_konten"]:
                arten = ['Abo' if k == 'abo' else sicher(k) for k in g['kostenarten']]
                if g['kostenart_unbekannt']:
                    arten.append('Kostenart ungewiss (nicht erfasst)')
                out.append(f"    - Modell {sicher(g['modell']) if g['modell'] else 'nicht erfasst'} · Konto {sicher(g['konto']) if g['konto'] else 'nicht erfasst'}: {g['anzahl']} Läufe · {dauertext(g)} · {', '.join(arten)} · {preis(g)} · ohne Preis {g['ohne_preis']}")
        out.append(f"  - Erfassung: bei {z['bau_stufe_nicht_erfasst']} Bau-Läufen Stufe für Hochstufen nicht erfasst; Status unlesbar: {z['status_unlesbar']}; Prüfungen ohne Kennung: {z['pruefungen_ohne_kennung']}, ohne Prüfart: {z['pruefungen_ohne_art']}; Code-Reviews zeitlich zugeordnet: {z['code_reviews_zeitlich_zugeordnet']}; gescheiterte Prüfrunden: Audit {z['gescheiterte_pruefrunden']['audit']}, Plan {z['gescheiterte_pruefrunden']['plan']}, Kontra {z['gescheiterte_pruefrunden']['kontra']}, Treue {z['gescheiterte_pruefrunden']['treue']}; Sitzungs-Pakete {z['sitzungs_pakete']}, Nachrichten {nachrichtentext(z)}; unlesbare Verbrauchszeilen {z['verbrauch_unlesbar']}; gescheiterte Paket-Exporte {z['gescheiterte_paket_exporte']}; doppelte Ticketkennungen {z['doppelte_kennungen']}; doppelte Pakete: {z['doppelte_pakete']}; mögliche Doppelung: {z['moegliche_doppelungen']}")
        qs = z['kontingent_summe']
        for a in qs['anteile']:
            out.append('  - Kontingent ' + anteiltext(a))
        if not qs['anteile']:
            out.append('  - Kontingent ungewiss')
        gruende = '; '.join(f'{sicher(g)}: {n}' for g, n in qs['gruende'].items())
        out.append(f"  - Kontingent Rest ungewiss: {qs['rest_ungewiss_laeufe']} Läufe" + (f" ({gruende})" if gruende else ''))
        q = {r['id']: r for r in z['kontingent']}
        for r in z["laeufe"] if laeufe else []:
            art = "Abo" if r["kostenart"] == "abo" else "Kostenart " + (sicher(r["kostenart"]) if r["kostenart"] else "ungewiss (nicht erfasst)")
            k = q[r["id"]]
            anteil = "; ".join(anteiltext(a) for a in k["anteile"])
            if k["ungewiss"]:
                anteil = ((anteil + ", Rest ") if anteil else "") + "ungewiss (" + "; ".join(k["ungewiss"]) + ")"
            out.append(f"  - Lauf {sicher(r['id'])} · Modell {sicher(r['modell']) if r['modell'] else 'nicht erfasst'} · Konto {sicher(r['konto']) if r['konto'] else 'nicht erfasst'} · Dauer {minuten(r['dauer_s'])} · {art} · {preis(r)} · Kontingent {sicher(anteil)}")
        s = z["nach_der_landung"]
        out.append(f"  - nach der Landung (nicht in Summe): {s['anzahl']} Läufe · {preis(s)} · ohne Listenpreis {s['ohne_preis']} · unlesbare Verbrauchszeilen {s['verbrauch_unlesbar']}"
                   if s['anzahl'] else '  - nach der Landung (nicht in Summe): keine')
    o = b["ohne_auftrag"]
    out.append((f"- **ohne Auftrag**: {o['anzahl']} Läufe, davon {o['pruefungen']} Prüfungen · {preis(o)} · ohne Listenpreis {o['ohne_preis']} · unlesbare Verbrauchszeilen {o['verbrauch_unlesbar']}"
                if o['anzahl'] else '- **ohne Auftrag**: keine') + f" · gescheiterte Paket-Exporte {o['gescheiterte_paket_exporte']}")
    if b["ausgangswert"] is not None:
        a = b['ausgangswert']
        out.extend([
            f"Ausgangswert: {a['auftraege']} Aufträge",
            "- Summe Listenpreis: " + ("unbekannt" if a['listenpreis_summe_usd'] is None else
                                        "mindestens " + dollar(a['listenpreis_summe_usd'])),
            f"- Median Listenpreis: {mediantext(a['listenpreis_median_bekannter_anteil_usd'])} Dollar je Auftrag mit bekanntem Preisanteil; Fallzahl {a['listenpreis_median_fallzahl']}",
            f"- Median Listenpreis mit Sitzungs-Paket: {mediantext(a['listenpreis_median_mit_paket_bekannter_anteil_usd'])} Dollar je Auftrag mit bekanntem Preisanteil; Fallzahl {a['listenpreis_median_mit_paket_fallzahl']}",
            f"- Preis unvollständig: {a['auftraege_mit_unvollstaendigem_preis']} Aufträge; ganz ohne Preis: {a['auftraege_ganz_ohne_preis']} (nicht als null gezählt)",
            f"- Audit-Runden: Median {mediantext(a['median_audit_runden'])}; unvollständige Aufträge {a['audit_runden_unvollstaendig']}",
            f"- Nacharbeit: Median {mediantext(a['median_nacharbeit'])}; unbekannt {a['nacharbeit_unbekannt']}",
            f"- Läufe ohne Preis: {prozentpunkte(a['anteil_ohne_preis'] * 100).replace('Prozentpunkte', 'Prozent') if a['anteil_ohne_preis'] is not None else 'unbekannt'}; ohne Konto: {prozentpunkte(a['anteil_ohne_konto'] * 100).replace('Prozentpunkte', 'Prozent') if a['anteil_ohne_konto'] is not None else 'unbekannt'}",
            (f"- Ohne Sitzungs-Paket: {a['ohne_sitzungs_paket']} Aufträge: {', '.join('#'+str(n) for n in a['auftraege_ohne_sitzungs_paket'])}"
             if a['auftraege_ohne_sitzungs_paket'] else '- Ohne Sitzungs-Paket: keine'),
            f"- Gescheiterte Paket-Exporte: {a['gescheiterte_paket_exporte']}; doppelte Ticketkennungen: {a['doppelte_kennungen']}",
            f"- Unlesbare Verbrauchszeilen: {a['verbrauch_unlesbar']} (Summe der Auftrag-Höchstwerte)",
        ])
        if a['kontingent_abgefragt']:
            qs = a['kontingent_summe']
            for anteil in qs['anteile']:
                out.append('- Ausgangswert Kontingent ' + anteiltext(anteil))
            if not qs['anteile']:
                out.append('- Ausgangswert Kontingent: ungewiss' if qs['laeufe'] else '- Ausgangswert Kontingent: keine Läufe')
            out.append(f"- Ausgangswert Kontingent Rest ungewiss: {qs['rest_ungewiss_laeufe']} von {qs['laeufe']} Läufen")
        else:
            out.append('- Ausgangswert Kontingent: nicht abgefragt')
        # 100: Anteil [0,1] in Prozent, nicht gerundete JSON-Werte veraendern.
        for name, p in a['posten'].items():
            out.append(f"- Ausgangswert {name}: {p['anzahl']} Läufe · {preis(p)} · Dauer {dauertext(p)}"
                       if p['anzahl'] else f'- Ausgangswert {name}: keine')
    out.extend(b["hinweise"])
    return "\n".join(out)


def json_wert(wert):
    if isinstance(wert, datetime):
        return wert.isoformat()
    if isinstance(wert, set):
        return sorted(wert)
    raise TypeError(type(wert).__name__)


def main(argv=None, *, uhr=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("nummern", type=int, nargs="*")
    p.add_argument("--juengste", type=int)
    p.add_argument("--json", action="store_true")
    p.add_argument("--laeufe", action="store_true", help="Einzelne Laeufe im Text zeigen; JSON bleibt vollstaendig")
    p.add_argument("--ohne-kontingent", action="store_true")
    p.add_argument("--ausgangswert", action="store_true")
    p.add_argument("--von", type=date.fromisoformat)
    p.add_argument("--bis", type=date.fromisoformat)
    args = p.parse_args(argv)
    if args.nummern and (args.juengste is not None or args.ausgangswert):
        p.error("Nummern nicht mit --juengste oder --ausgangswert kombinieren")
    if args.juengste is not None and (args.juengste <= 0 or args.ausgangswert):
        p.error("--juengste braucht eine positive Zahl und kein --ausgangswert")
    if any(n <= 0 for n in args.nummern):
        p.error("Ticketnummern muessen positiv sein")
    if args.ausgangswert:
        if args.von is None or args.bis is None or args.bis < args.von:
            p.error("--ausgangswert braucht --von und --bis in richtiger Reihenfolge")
    elif args.von is not None or args.bis is not None:
        p.error("--von und --bis nur mit --ausgangswert")
    jetzt = datetime.now(timezone.utc) if uhr is None else uhr()
    try:
        b = bericht(sorted(set(args.nummern)), JUENGSTE if args.juengste is None else args.juengste,
                    zeit(args.von) if args.von else None,
                    zeit(args.bis)+TAG if args.bis else None,
                    not args.ohne_kontingent, args.ausgangswert, jetzt)
        b["befehl"] = "python scripts/annahme_zeile.py " + " ".join(sys.argv[1:] if argv is None else argv)
        print(json.dumps(b, ensure_ascii=False, default=json_wert) if args.json else text(b, laeufe=args.laeufe))
        return 0
    except (mb.BerichtFehler, sb.SpurenBackendFehler, OSError) as exc:
        grund = str(exc)
        print(json.dumps(dict(fehler=grund, vollstaendig=False), ensure_ascii=False) if args.json else "Quelle fehlt: " + grund)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
