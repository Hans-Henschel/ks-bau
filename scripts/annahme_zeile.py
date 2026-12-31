#!/usr/bin/env python3
"""Nur lesende Annahme-Zeilen: gelandete Tickets, Listenpreise und Messluecken."""
from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import langfuse_modell_bericht as mb  # noqa: E402
import spuren_backend as sb  # noqa: E402
from ticket_sitzung import _projekt_repo, WERKZEUG_PROJEKT, PAPIER_PROJEKT  # noqa: E402
from welle_merge import _gh_json  # noqa: E402

PARALLEL = 3  # Auftrag: hoechstens 3 unabhaengige Abfragen, kein Modell.
JUENGSTE = 10  # Auftrag: ohne Auswahl zehn juengste Auftraege.
PR_SEITE = 100  # GitHub GraphQL connection-Maximum; Cursor bis zum Ende.
RESET_TOLERANZ = 120  # Sekunden, Router: Schwankung; groesser = neues Fenster.
TAG = timedelta(days=1)  # UTC-Kalendertag; --bis ist inklusive laut Auftrag.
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
    """Gemessenes Langfuse-Grenzschema: direkt oder Collector-Praefix, nie Rohtexte."""
    m = mb._meta(h)
    werte = [m[k] for k in (name, "attributes.langsmith.metadata." + name)
             if k in m and m[k] not in (None, "")]
    if len(werte) > 1 and werte[0] != werte[1]:
        raise QuellenFehler("Widerspruechliches Langfuse-Merkmal: " + name)
    return werte[0] if werte else None


def kennungen(h):
    return {int(t.group(1)) for k in ("set_id", "welle_id")
            if (t := TICKET.fullmatch(str(merkmal(h, k))))}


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


def gh(args):
    daten, grund = _gh_json(args, str(Path(__file__).resolve().parents[1]))
    if grund:
        raise QuellenFehler(grund)
    return daten


def prs_holen(repo, nummern):
    """Explizite Nummern: orca_ticket-Vorbild. Sonst vollstaendige GraphQL-Cursor."""
    if nummern:
        result = []
        for nr in nummern:
            limit = 30  # Vorbild orca_ticket._gemergte_ticket_prs: gh-Standardseite.
            while True:
                rows = gh(["pr", "list", "--repo", repo, "--state", "merged", "--search",
                           f"head:ticket/{nr}-", "--limit", str(limit), "--json",
                           "number,headRefName,mergedAt"])
                if not isinstance(rows, list):
                    raise QuellenFehler("gh PR-Suche ohne Liste")
                if len(rows) < limit:
                    result.extend(p for p in rows if p["headRefName"].startswith(f"ticket/{nr}-"))
                    break
                if limit >= 1000:  # GitHub search-Maximum; Cursor verhindert stille Kappung.
                    sys.stderr.write("PR-Suche voll: vollstaendiger Cursor-Abruf statt Suchlimit\n")
                    return prs_holen(repo, [])
                limit *= 2  # Vorbild orca_ticket: volle Trefferseite => nachladen.
        return result
    owner, name = repo.split("/")
    cursor = None
    seen = set()
    result = []
    query = """query($owner:String!,$name:String!,$after:String,$n:Int!){
      repository(owner:$owner,name:$name){pullRequests(states:MERGED,first:$n,after:$after){
        nodes{number headRefName mergedAt} pageInfo{hasNextPage endCursor}}}}"""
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
        result.extend(p for p in rows if KOPF.match(p["headRefName"]))
        if not weiter:
            return result
        if not cursor or cursor in seen:
            raise QuellenFehler("GitHub PR-Cursor wiederholt oder fehlt; Abfrage abgeschnitten")
        seen.add(cursor)


def auftraege_holen(nummern, juengste, von, bis):
    repos = [_projekt_repo(p) for p in (WERKZEUG_PROJEKT, PAPIER_PROJEKT)]
    gruppen = defaultdict(list)
    for repo, rows in zip(repos, parallel([lambda r=r: prs_holen(r, nummern) for r in repos])):
        for p in rows:
            nr = int(KOPF.match(p["headRefName"]).group(1))
            if not nummern or nr in nummern:
                gruppen[nr].append(dict(p, repo=repo))
    fehlt = set(nummern) - set(gruppen)
    if fehlt:
        raise QuellenFehler("Kein gelandeter Auftrag gefunden: " + ", ".join(map(str, sorted(fehlt))))
    tickets = [dict(nr=n, prs=ps, landung=max(zeit(p["mergedAt"]) for p in ps)) for n, ps in gruppen.items()]
    tickets.sort(key=lambda t: (t["landung"], t["nr"]), reverse=True)
    if von is not None:
        return [t for t in tickets if von <= t["landung"] < bis]
    return tickets if nummern else tickets[:juengste]


def ticket_laeufe(nummern):
    jobs = [lambda k=k, v=v: mb.huellen_holen(metadaten={k: v})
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
    konto = None if konto in (None, "unbekannt", "ungewiss") else str(konto)
    status = out["run_status"] if out is not None else None
    # cli_adapter.py:6932ff definiert genau diese Statuswerte. Andere sind unlesbar, kein Fehlversuch.
    if status not in ("ok", "run_error", "abgebrochen", "empty"):
        status = None
    rolle, anlass, art = (merkmal(h, k) for k in ("rolle", "anlass", "pruef_art"))
    pruefung = anlass == "pruefung" or bool(art) or str(rolle).startswith("pruefer") or rolle in ("kontra", "treue")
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
                pruef_art=art, pruefung_id=merkmal(h, "pruefung_id"), bau=anlass == "bau",
                stufe=stufe, kennungen=kennungen(h),
                verbrauch_von=zeit(merkmal(h, "verbrauch_von")) if sitzung and merkmal(h, "verbrauch_von") else None,
                verbrauch_bis=zeit(merkmal(h, "verbrauch_bis")) if sitzung and merkmal(h, "verbrauch_bis") else None,
                nachrichten=merkmal(h, "verbrauch_nachrichten") if sitzung else None,
                kontingent_start=merkmal(h, "kontingent_start"),
                kontingent_ende=out.get("kontingent_ende") if out is not None else None)


def zusammen(liste):
    preise = [r["listenpreis_usd"] for r in liste if r["listenpreis_usd"] is not None]
    dauern = [r["dauer_s"] for r in liste if r["dauer_s"] is not None]
    return dict(anzahl=len(liste), listenpreis_usd=sum(preise) if preise else None,
                ohne_preis=len(liste)-len(preise), dauer_s=sum(dauern) if dauern else None,
                ohne_dauer=len(liste)-len(dauern), ohne_konto=sum(r["konto"] is None for r in liste),
                status_unlesbar=sum(r["status"] is None for r in liste))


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


def kontingent(ziele, alle, lesen):
    """Preis * Zeitueberlappung verteilt Prozentpunkte, nicht bezahlte Dollar.

    Handbeispiel im Test: 10 Prozentpunkte, Gewichte 2*1 und 6*0.5 => 4 und 6.
    Reset-Wechsel werden nie ueberbrueckt; berechenbare Reste bleiben Mindestwerte.
    """
    ids = {r["id"] for r in ziele}
    betraege, gruende, gedeckt = defaultdict(float), defaultdict(set), set()
    for r in ziele:
        if not lesen:
            gruende[r["id"]].add("nicht abgefragt")
        elif r["sitzung"]:
            gruende[r["id"]].add("Sitzungs-Paket: Laufzeit nicht erfasst")
        elif not r["konto"]:
            gruende[r["id"]].add("Konto nicht erfasst")
        elif punkte(r["kontingent_start"]) is None or punkte(r["kontingent_ende"]) is None:
            gruende[r["id"]].add("Stand fehlt oder ist unlesbar")
    if lesen:
        for konto in {r["konto"] for r in ziele if r["konto"]}:
            laeufe = [r for r in alle if r["konto"] == konto]
            ziel = [r for r in ziele if r["konto"] == konto and not r["sitzung"]]
            if not ziel:
                continue
            von = min(r["start"].timestamp() for r in ziel)
            bis = max((r["ende"] if r["ende"] else r["start"]).timestamp() for r in ziel)
            gruppen, kuerzel = defaultdict(set), defaultdict(set)
            for r in laeufe:
                for feld in ("kontingent_start", "kontingent_ende"):
                    ps = punkte(r[feld])
                    if ps is None:
                        continue
                    for code, fenster, p, t, reset in ps:
                        if von <= t <= bis:
                            gruppen[code, fenster].add((t, p, reset))
                            kuerzel[fenster].add(code)
            for (code, fenster), ps in gruppen.items():
                if len(kuerzel[fenster]) > 1:
                    for r in ziel:
                        gruende[r["id"]].add("mehrere Anmeldungen fuer " + fenster)
                    continue
                geordnet = []
                for punkt in sorted(ps, key=lambda p: (p[0], p[1])):
                    if geordnet and punkt[:2] == geordnet[-1][:2]:
                        alt_reset, neu_reset = geordnet[-1][2], punkt[2]
                        if alt_reset is not None and neu_reset is not None and abs(alt_reset-neu_reset) <= RESET_TOLERANZ:
                            continue  # Gleicher Messpunkt mit gemessenem Reset-Jitter, kein neues Intervall.
                    geordnet.append(punkt)
                reset_anker = None
                for a, b in zip(geordnet, geordnet[1:]):
                    t0, p0, reset0 = a
                    t1, p1, reset1 = b
                    ueberlappt = []
                    for r in laeufe:
                        if r["sitzung"]:
                            v, b = r["verbrauch_von"], r["verbrauch_bis"]
                            if v is None or b is None or min(t1, b.timestamp()) > max(t0, v.timestamp()):
                                ueberlappt.append((r, None))
                            continue
                        ende = r["ende"]
                        if ende is None:
                            if r["start"].timestamp() < t1:
                                ueberlappt.append((r, None))
                            continue
                        dauer = (ende-r["start"]).total_seconds()
                        schnitt = min(t1, ende.timestamp()) - max(t0, r["start"].timestamp())
                        if schnitt > 0:
                            gewicht = None if r["listenpreis_usd"] is None or dauer <= 0 else r["listenpreis_usd"] * schnitt / dauer
                            ueberlappt.append((r, gewicht))
                    grund = None
                    if reset0 is None or reset1 is None:
                        grund = "Reset unbekannt"
                    elif abs(reset0-reset1) > RESET_TOLERANZ:
                        reset_anker = reset1
                        continue
                    elif t1 <= t0:
                        grund = "widerspruechliche Messpunkte"
                    elif p1 < p0:
                        grund = "Stand faellt ohne belegten Reset"
                    elif not ueberlappt:
                        grund = "kein Lauf ueberlappt das Messintervall"
                    elif any(g is None for _, g in ueberlappt):
                        grund = "Listenpreis oder Laufzeit eines beteiligten Laufs fehlt"
                    elif sum(g for _, g in ueberlappt) <= 0:
                        grund = "Verteilgewicht ist null"
                    if grund:
                        for r in ziel:
                            gruende[r["id"]].add(grund)
                        continue
                    if reset_anker is None:
                        reset_anker = reset0
                    gesamt = sum(g for _, g in ueberlappt)
                    for r, gewicht in ueberlappt:
                        if r["id"] in ids:
                            betraege[r["id"], konto, code, fenster, reset_anker] += (p1-p0)*gewicht/gesamt
                            gedeckt.add(r["id"])
    result = []
    for r in ziele:
        if r["id"] not in gedeckt and not gruende[r["id"]]:
            gruende[r["id"]].add("kein vollstaendiges Messintervall")
        anteile = [dict(konto=k, kuerzel=c, fenster=f, reset=reset, prozentpunkte=p)
                   for (i, k, c, f, reset), p in sorted(betraege.items()) if i == r["id"]]
        result.append(dict(id=r["id"], anteile=anteile, ungewiss=sorted(gruende[r["id"]])))
    return result


def tests_von(prs):
    ergebnisse = []
    for p in prs:
        checks = p.get("statusCheckRollup")
        if not isinstance(checks, list):
            ergebnisse.append("unbekannt")
            continue
        matches = [c for c in checks if c.get("name") == "ks-vortest"]
        if not matches:
            ergebnisse.append("unbekannt")
        elif any(c.get("conclusion") in ("FAILURE", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED", "STARTUP_FAILURE") for c in matches):
            ergebnisse.append("rot")
        elif all(c.get("status") == "COMPLETED" and c.get("conclusion") == "SUCCESS" for c in matches):
            ergebnisse.append("grün")
        else:
            ergebnisse.append("unbekannt")
    return "rot" if "rot" in ergebnisse else "grün" if ergebnisse and all(s == "grün" for s in ergebnisse) else "unbekannt"


def zeile(ticket, laeufe, alle, kontingent_lesen):
    landung = ticket["landung"]
    drin, spaet = [], []
    for r in laeufe:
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
            dict(modell=m, konto=k, **zusammen(gr)) for (m, k), gr in gruppen.items()]))
    runden = {art: {r["pruefung_id"] for r in drin if r["pruef_art"] == art and r["pruefung_id"]}
              for art in ("audit", "plan", "kontra", "treue")}
    audits = defaultdict(list)
    for r in drin:
        if r["pruef_art"] == "audit" and r["pruefung_id"]:
            audits[r["pruefung_id"]].append(r)
    nacharbeit = None
    if audits:
        erste = min(audits.values(), key=lambda rs: min(r["start"] for r in rs))
        if all(r["ende"] is not None for r in erste):
            ende = max(r["ende"] for r in erste)
            nacharbeit = sum(r["bau"] and r["start"] > ende for r in drin)
    return dict(nr=ticket["nr"], landung=landung, **zusammen(drin), posten=posten,
                laeufe=drin, nach_der_landung=dict(**zusammen(spaet), laeufe_details=spaet),
                tests=tests_von(ticket["prs"]), pruefrunden={k: len(v) for k, v in runden.items()},
                pruefungen_ohne_kennung=sum(r["pruefung"] and not r["pruefung_id"] for r in drin),
                pruefungen_ohne_art=sum(r["pruefung"] and not r["pruef_art"] for r in drin),
                nacharbeit=nacharbeit, bau_stufe_nicht_erfasst=sum(r["bau"] and r["stufe"] is None for r in drin),
                sitzungs_pakete=sum(r["sitzung"] for r in drin),
                sitzungs_nachrichten=sum(int(r["nachrichten"]) for r in drin if r["sitzung"] and str(r["nachrichten"]).isdigit()),
                kontingent=kontingent(drin, alle, kontingent_lesen))


def ausgangswert(zeilen):
    voll = [z["listenpreis_usd"] for z in zeilen if not z["ohne_preis"] and z["listenpreis_usd"] is not None]
    alle = [r for z in zeilen for r in z["laeufe"]]
    preise = [z["listenpreis_usd"] for z in zeilen if z["listenpreis_usd"] is not None]
    nacharbeit = [z["nacharbeit"] for z in zeilen if z["nacharbeit"] is not None]
    return dict(auftraege=len(zeilen), listenpreis_summe_usd=sum(preise) if preise else None,
                listenpreis_median_usd=statistics.median(voll) if voll and len(voll) == len(zeilen) else None,
                auftraege_mit_unvollstaendigem_preis=len(zeilen)-len(voll),
                posten={name: zusammen([r for r in alle if r["posten"] == name]) for name in POSTEN},
                median_audit_runden=statistics.median([z["pruefrunden"]["audit"] for z in zeilen]) if zeilen else None,
                median_nacharbeit=statistics.median(nacharbeit) if nacharbeit and len(nacharbeit) == len(zeilen) else None,
                nacharbeit_unbekannt=len(zeilen)-len(nacharbeit),
                anteil_ohne_preis=sum(r["listenpreis_usd"] is None for r in alle)/len(alle) if alle else None,
                anteil_ohne_konto=sum(r["konto"] is None for r in alle)/len(alle) if alle else None,
                ohne_sitzungs_paket=sum(not z["sitzungs_pakete"] for z in zeilen))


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
        umfeld = mb.huellen_holen(min(anfang, fenster_von), max(ende, fenster_bis))
    else:
        umfeld = []
    # Kontonutzung kann VOR dem ersten Ticket-Lauf begonnen haben. Startfenster
    # allein unterschlaegt solche Mitlaeufer. Kontoleser ohne Untergrenze, danach
    # nur zeitlich relevante Huellen bepreisen; Seiten-Grenze bleibt lauter Fehler.
    konto_huellen = []
    if kontingent_lesen and huellen:
        konten = {merkmal(h, "konto") for h in huellen} - {None, "unbekannt", "ungewiss"}
        ende_konto = max(ende, max(
            zeit(h["endTime"]) if h.get("endTime") else mb._hstart(h) for h in huellen)) + ZEITSCHRITT
        jobs = [lambda k=k, konto=konto: mb.huellen_holen(bis=ende_konto, metadaten={k: konto})
                for konto in konten for k in ("konto", "attributes.langsmith.metadata.konto")]
        for rows in parallel(jobs):
            for h in rows:
                ende_h = zeit(h["endTime"]) if h.get("endTime") else None
                if merkmal(h, "anlass") == "sitzung" and merkmal(h, "verbrauch_bis"):
                    ende_h = zeit(merkmal(h, "verbrauch_bis"))
                if ende_h is None or ende_h >= anfang:
                    konto_huellen.append(h)
    huellen = vereinigen(huellen + umfeld + konto_huellen)
    kosten = {}
    # Bestehender URL-sicherer Chunk aus dem gemeinsamen Leser; insgesamt hoechstens PARALLEL.
    jobs = [lambda teil=huellen[i:i+mb.KOSTEN_CHUNK]: mb.kosten_holen(teil)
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
    zeilen = [zeile(t, [r for r in alle if t["nr"] in r["kennungen"]], alle, kontingent_lesen) for t in tickets]
    ohne = [r for r in alle if not r["kennungen"] and fenster_von <= r["start"] < fenster_bis]
    return dict(stand=jetzt, fenster=dict(von=fenster_von, bis_exklusive=fenster_bis), auftraege=zeilen,
                ohne_auftrag=dict(**zusammen(ohne), pruefungen=sum(r["pruefung"] for r in ohne)),
                ausgangswert=ausgangswert(zeilen) if baseline else None,
                hinweise=["Listenpreise sind Gegenwerte, keine bezahlten Betraege; fehlende Werte bleiben unbekannt.",
                          "Sitzungs-Pakete werden nicht zeitanteilig geteilt; Kontingent immer ungewiss."])


def preis(z):
    wert = z["listenpreis_usd"]
    return "Listenpreis unbekannt" if wert is None else (
        ("mindestens " if z["ohne_preis"] else "") + f"{wert} Dollar Listenpreis")


def sicher(wert):
    # Nur Metadaten; Markdown-Zeilenumbrueche und Tabellenzeichen neutralisieren.
    return str(wert).replace("\n", " ").replace("\r", " ").replace("|", "/")


def text(b):
    out = [f"Befehl: `{sicher(b['befehl'])}` · UTC {b['fenster']['von']} bis {b['fenster']['bis_exklusive']} (Ende ausgeschlossen) · Stand {b['stand']}"]
    for z in b["auftraege"]:
        out.append(f"- **#{z['nr']}** · letzte Landung {z['landung']} · {preis(z)} · ohne Listenpreis {z['ohne_preis']} · Tests {z['tests']} · Audit {z['pruefrunden']['audit']} Runden · Plan {z['pruefrunden']['plan']} Runden · Nacharbeit {z['nacharbeit'] if z['nacharbeit'] is not None else 'unbekannt'}")
        for p in z["posten"]:
            out.append(f"  - {p['name']}: {p['anzahl']} Läufe · Dauer {p['dauer_s'] if p['dauer_s'] is not None else 'unbekannt'} s (ohne Dauer {p['ohne_dauer']}) · {preis(p)} · ohne Listenpreis {p['ohne_preis']}")
            for g in p["modelle_konten"]:
                out.append(f"    - Modell {sicher(g['modell']) if g['modell'] else 'nicht erfasst'} · Konto {sicher(g['konto']) if g['konto'] else 'nicht erfasst'}: {g['anzahl']} Läufe · {g['dauer_s']} s · {preis(g)} · ohne Preis {g['ohne_preis']}")
        out.append(f"  - Hochstufen: bei {z['bau_stufe_nicht_erfasst']} Bau-Läufen Stufe nicht erfasst; Status unlesbar: {z['status_unlesbar']}; Prüfungen ohne Kennung: {z['pruefungen_ohne_kennung']}, ohne Prüfart: {z['pruefungen_ohne_art']}; Sitzungs-Pakete {z['sitzungs_pakete']}, Nachrichten {z['sitzungs_nachrichten']}")
        q = {r['id']: r for r in z['kontingent']}
        for r in z["laeufe"]:
            art = "Abo" if r["kostenart"] == "abo" else "Kostenart " + (sicher(r["kostenart"]) if r["kostenart"] else "ungewiss (nicht erfasst)")
            k = q[r["id"]]
            anteil = "; ".join(f"{a['konto']}/{a['kuerzel']}:{a['fenster']} Reset {a['reset']}: {a['prozentpunkte']} Prozentpunkte" for a in k["anteile"])
            if k["ungewiss"]:
                anteil = (("mindestens " + anteil + ", Rest ") if anteil else "") + "ungewiss (" + "; ".join(k["ungewiss"]) + ")"
            out.append(f"  - Lauf {sicher(r['id'])} · Modell {sicher(r['modell']) if r['modell'] else 'nicht erfasst'} · Konto {sicher(r['konto']) if r['konto'] else 'nicht erfasst'} · Dauer {r['dauer_s'] if r['dauer_s'] is not None else 'unbekannt'} s · {art} · {preis(dict(listenpreis_usd=r['listenpreis_usd'], ohne_preis=int(r['listenpreis_usd'] is None)))} · Kontingent {sicher(anteil)}")
        s = z["nach_der_landung"]
        out.append(f"  - nach der Landung (nicht in Summe): {s['anzahl']} Läufe · {preis(s)} · ohne Listenpreis {s['ohne_preis']}")
    o = b["ohne_auftrag"]
    out.append(f"- **ohne Auftrag**: {o['anzahl']} Läufe, davon {o['pruefungen']} Prüfungen · {preis(o)} · ohne Listenpreis {o['ohne_preis']}")
    if b["ausgangswert"] is not None:
        out.append("Ausgangswert: " + json.dumps(b["ausgangswert"], ensure_ascii=False))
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
        print(json.dumps(b, ensure_ascii=False, default=json_wert) if args.json else text(b))
        return 0
    except (mb.BerichtFehler, sb.SpurenBackendFehler, OSError) as exc:
        grund = str(exc)
        print(json.dumps(dict(fehler=grund, vollstaendig=False), ensure_ascii=False) if args.json else "Quelle fehlt: " + grund)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
