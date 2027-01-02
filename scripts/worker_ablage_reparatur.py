#!/usr/bin/env python3
"""Reparatur der Lauf-Ablage nach dem Test-Leck vom 2026-12-19 (#5115, Etappe E2).

Ein Test ohne conftest hat die echte `worker.sqlite` ueberschrieben: bei allen 1148 alten Laeufen steht `routine`
auf "andere" und `gestartet`/`beendet` auf Test-Werten. Dieses Skript stellt die Angaben aus dem Berichtstext und
den Start-Marken (`starts`) wieder her, ordnet jede Marke einer Ablage-Zeile zu (`lauf_marke`) und traegt fuer
alte Marken ohne Lauf einmalig die Zeile "ergebnis ausgeblieben" ein.

    python scripts/worker_ablage_reparatur.py               Trockenlauf (Grundstellung): schreibt NICHTS
    python scripts/worker_ablage_reparatur.py --ausfuehren  Reparatur (Wache, dann EINE Schreib-Transaktion mit Kopie)
    python scripts/worker_ablage_reparatur.py --zurueck     Rücknahme aus `reparatur_5115` (keine Zeile geloescht)

Die Ablage kommt aus `ablage_zustand.ordner()` (Env `KS_ABLAGE_ORDNER`, sonst das Konto-Verzeichnis).

Kein Start wird wegen E2 abgelehnt und keine Sperre gehalten: `--ausfuehren` und `--zurueck` proben vorab nur die Routinen-
Sperren (Altlauf-Wache; gehalten oder gestoert = Abbruch, nichts geaendert), geben jede sofort wieder frei und
arbeiten dann in EINER `BEGIN IMMEDIATE`-Transaktion. Die Markensperren (gehaltene Marken bekommen keine Alt-Zeile)
prueft nur `--ausfuehren`; `--zurueck` kennt keine Markensperren.
"""
import argparse
import json
import os
import re
import sqlite3
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

_HIER = os.path.dirname(os.path.abspath(__file__))
if _HIER not in sys.path:
    sys.path.insert(0, _HIER)

import ablage_zustand  # noqa: E402
import tor_metrik  # noqa: E402
import worker_ablage  # noqa: E402

# Quelle: Plan E2 / IST. Die Ids 1-1150 sind die vom Leck verfaelschten Zeilen (ids 1123-1150 sind Testzeilen mit
# dem Text "Text"; ab 1151 ist die Ablage sauber). Konsequenz: nur diese Zeilen werden umgeschrieben.
LECK_MAX_ID = 1150
# Leck-Muster (R6-2). Quelle: am 2026-12-21 nur lesend an der echten Ablage gemessen: alle 1150 Zeilen mit id <= 1150
# tragen routine `andere`/`prueftermin` und gestartet == beendet == 2026-12-01T09:00:00+00:00 oder 2026-12-15T09:00:00+00:00
# (1147 andere/01.12., 2 prueftermin/15.12., 1 andere/15.12.). Konsequenz: nur Zeilen mit diesem Muster zaehlen als
# beschaedigt; eine Ablage ohne solche Zeilen wird bei `--ausfuehren` nur auf `repariert` gesetzt.
LECK_ROUTINEN = ("andere", "prueftermin")
LECK_ZEITEN = (datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc), datetime(2026, 12, 15, 9, 0, tzinfo=timezone.utc))
TESTZEILEN_VON = 1123
TESTZEILEN_ROUTINE = "test-leck-5115"
TESTZEILEN_TEXT = "Text"
UNBEKANNT = "unbekannt"
ALT_TEXT = "ergebnis ausgeblieben (nachtrag 5115, alt)"
KOPIE_PRAEFIX = "worker.sqlite.vor-5115-"
EXIT_ABBRUCH = 2
# Der Starter nimmt `gestartet` und Marke mit getrennten `now()`: die Marke kann knapp NACH `gestartet` liegen
# (⚠ BAUCH: 5 s; Plan E2 Schritt 4 i-b). Konsequenz: nur die Zuordnung sauberer Bestandszeilen haengt daran.
MARKE_NACHLAUF = timedelta(seconds=5)

_PRAEFIX_LAUF = re.compile(r"^([a-z0-9][a-z0-9-]*) · Lauf \d{4}-\d{2}-\d{2}")
_PRAEFIX_FEHLER = re.compile(r"^FEHLER · ([a-z0-9][a-z0-9-]*) ·")
# Inhalts-Regel fuer Zeilen ohne Praefix. Quelle der Muster: die Ausgabezeilen von `tools/langfuse_betrieb/sicherung.ps1`
# ("Sicherung fertig:", "ClickHouse") und der Nachpruefung. An der echten Ablage gemessen (Trockenlauf des Routers):
# die go-nachpruefung-Zeilen ids 73 und 133 beginnen NICHT mit `[gegencheck:`, sondern mit den Ausgabezeilen von
# `go_nachpruefung.py` ("Fall <id>/<platz>: Nachpruefer=…", `melden()`) bzw. `langfuse_bewertung.go_vermerk()`
# ("go_nachpruefung=<urteil> geschrieben: Pruefung …"), je mit der anderen Zeile dahinter.
_INHALT = (
    ("langfuse-sicherung", re.compile(r"Sicherung fertig:|ClickHouse[: ]")),
    ("go-nachpruefung", re.compile(
        r"Nachpr(?:ü|ue)fung|Gegencheck|\A\s*\[gegencheck:[^\]\s]+"
        r"|^go_nachpruefung=\w+ geschrieben: Pruefung |^Fall \S+/\d+: Nachpruefer=", re.M)),
)


class Abbruch(Exception):
    """Lauter Abbruch ohne Aenderung (Sperre belegt, falscher Stand)."""


# --------------------------------------------------------------------------- Plan (nur lesend)

def _zeit(wert):
    return datetime.fromisoformat(worker_ablage.utc_text(wert))


def _zeitplan():
    import worker_tafel
    return json.loads(Path(worker_tafel.zeitplan_pfad()).read_text(encoding="utf-8"))


def _zone(plan):
    from zoneinfo import ZoneInfo
    return ZoneInfo(plan.get("zeitzone") or "Europe/Berlin")


def _tagesbeginn(datum, zone):
    return datetime.fromisoformat(datum).replace(tzinfo=zone).astimezone(timezone.utc)


def _hat(db, name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def routine_erkennen(body, bekannt):
    """Routine aus Praefix oder Inhalt; None, wenn nichts passt.

    Ein wohlgeformtes Lauf-Praefix am Textanfang nennt die Routine selbst und gilt auch ohne Eintrag in `bekannt`
    (stillgelegte Routine, z. B. aufraeumen); Fehler-Praefix und Inhalts-Regel zaehlen nur fuer bekannte Routinen."""
    text = body or ""
    treffer = _PRAEFIX_LAUF.match(text)
    if treffer:
        return treffer.group(1)
    treffer = _PRAEFIX_FEHLER.match(text)
    if treffer and treffer.group(1) in bekannt:
        return treffer.group(1)
    for routine, muster in _INHALT:
        if routine in bekannt and muster.search(text):
            return routine
    return None


def _ist_leck(z):
    """R6-2: beschaedigt nur mit `id <= LECK_MAX_ID` UND Leck-Muster (Routine `andere`/`prueftermin`, `gestartet` = Leck-Zeit).
    Jede andere Zeile gilt als sauber und wird nie umgeschrieben (auch eine frische Ablage wird so nicht angefasst).
    `beendet` wird nicht geprueft: an der echten Ablage gilt `gestartet == beendet`, aber Beispiel 19 (schreibgeschuetzt)
    legt eine Leck-Zeile mit `beendet` = `gestartet` + 1 min an; die echten Zeilen bleiben vom Muster erfasst."""
    if z["id"] > LECK_MAX_ID or z["routine"] not in LECK_ROUTINEN or not z["gestartet"]:
        return False
    try:
        return _zeit(z["gestartet"]) in LECK_ZEITEN
    except ValueError:
        return False


def plan_berechnen(db, plan, frist_min, jetzt=None, gehalten=()):
    """Alles, was die Reparatur taete, als Daten. Liest nur; schreibt nichts.

    `gehalten`: Kennungen, deren Markensperre ein Prozess haelt. Eine Marke juenger als `frist_min` oder in `gehalten`
    bekommt keine Alt-Zeile (der Nachtrag behandelt sie spaeter); Zuordnung zu vorhandenen Zeilen bleibt erlaubt."""
    zone = _zone(plan)
    frist = timedelta(minutes=frist_min)
    jetzt = datetime.now(timezone.utc) if jetzt is None else jetzt
    laeufe = [dict(z) for z in db.execute(
        "SELECT id, routine, lauf_datum, gestartet, beendet, art, body FROM laeufe ORDER BY id")]
    leck = [z for z in laeufe if _ist_leck(z)]
    sauber = [z for z in laeufe if not _ist_leck(z)]
    bekannt = {r["routine"] for r in plan.get("routinen", [])}
    if _hat(db, "starts"):
        gesehen, marken = set(), []
        for z in db.execute("SELECT id, routine, gestartet, kennung FROM starts ORDER BY gestartet, id"):
            if z["kennung"] not in gesehen:
                gesehen.add(z["kennung"])
                marken.append({"kennung": z["kennung"], "routine": z["routine"], "t": _zeit(z["gestartet"]),
                               "gestartet": z["gestartet"]})
    else:
        marken = []
    bekannt |= {m["routine"] for m in marken} | {z["routine"] for z in sauber}
    vergeben_marke, vergeben_lauf = set(), set()
    if _hat(db, "lauf_marke"):
        for z in db.execute("SELECT kennung, lauf_id FROM lauf_marke"):
            vergeben_marke.add(z["kennung"])
            if z["lauf_id"] is not None:
                vergeben_lauf.add(z["lauf_id"])
    frei = [m for m in marken if m["kennung"] not in vergeben_marke]
    zuordnungen = []

    def zuordnen(marke, lauf_id, quelle):
        frei.remove(marke)
        zuordnungen.append({"kennung": marke["kennung"], "lauf_id": lauf_id, "routine": marke["routine"],
                            "quelle": quelle, "marke": marke["gestartet"]})

    # (i) saubere Bestandszeilen: a gleiche Routine + gleiches `gestartet`; b einzige freie Marke im Fenster; c nächstgelegene
    offen = [z for z in sauber if z["id"] not in vergeben_lauf]
    rest = []
    for z in offen:
        t = _zeit(z["gestartet"])
        treffer = [m for m in frei if m["routine"] == z["routine"] and m["t"] == t]
        if treffer:
            zuordnen(treffer[0], z["id"], "zuordnung:e2")
        else:
            rest.append(z)
    for z in rest:
        t = _zeit(z["gestartet"])
        kand = [m for m in frei if m["routine"] == z["routine"] and t - frist <= m["t"] <= t + MARKE_NACHLAUF]
        if kand:       # naechstgelegene Marke (kleinster Betrag der Zeitdifferenz); mehrere Kandidaten = geschaetzt
            zuordnen(min(kand, key=lambda m: abs(m["t"] - t)),
                     z["id"], "zuordnung:e2:spanne" if len(kand) == 1 else "zuordnung:e2:geschaetzt")

    # Schritt 2: routine
    zeilen, unsicher_gruppen = [], set()
    for z in leck:
        neu = {"id": z["id"], "alt_routine": z["routine"], "alt_gestartet": z["gestartet"],
               "alt_beendet": z["beendet"], "lauf_datum": z["lauf_datum"], "art": "routine"}
        if z["id"] >= TESTZEILEN_VON and (z["body"] or "").strip() == TESTZEILEN_TEXT:
            neu.update(neu_routine=TESTZEILEN_ROUTINE, art="test")
            neu["quelle"] = "testzeile"
        else:
            erkannt = routine_erkennen(z["body"], bekannt)
            neu.update(neu_routine=erkannt or UNBEKANNT, art="routine" if erkannt else "unbekannt")
        neu.update(neu_gestartet=z["gestartet"], neu_beendet=z["beendet"])
        neu.setdefault("quelle", "routine")
        zeilen.append(neu)

    # Schritt 3 + 4 (ii): Paarung je (Routine, lokales lauf_datum) in Reihenfolge
    gruppen_zeilen, gruppen_marken = {}, {}
    for r in zeilen:
        if r["art"] == "routine":
            gruppen_zeilen.setdefault((r["neu_routine"], r["lauf_datum"]), []).append(r)
    for m in frei:
        gruppen_marken.setdefault((m["routine"], m["t"].astimezone(zone).date().isoformat()), []).append(m)
    for schluessel, rs in gruppen_zeilen.items():
        ms = gruppen_marken.get(schluessel, [])
        if not ms:
            continue
        gleich = len(rs) == len(ms)
        if not gleich:
            unsicher_gruppen.add(schluessel)
        for r, m in zip(rs, ms):
            if gleich:
                r["neu_gestartet"], r["neu_beendet"], r["quelle"] = m["gestartet"], m["gestartet"], "marke:" + m["kennung"]
            zuordnen(m, r["id"], "zuordnung:e2" if gleich else "zuordnung:e2:geschaetzt")
    # Rest der Startzeiten: Untergrenze aus der Nachbar-Zeile (vorige Zeile mit bekannter Zeit), nie ausserhalb des Tages
    vorige = None
    for r in zeilen:
        if r["art"] == "test":
            continue
        if not r["quelle"].startswith("marke:"):
            von = _tagesbeginn(r["lauf_datum"], zone) if r["lauf_datum"] else _zeit(r["alt_gestartet"])
            bis = von + timedelta(days=1)
            if vorige is not None and von <= _zeit(vorige["neu_gestartet"]) < bis:
                r["neu_gestartet"], r["quelle"] = vorige["neu_gestartet"], "geschaetzt:nachbar:%d" % vorige["id"]
            else:
                r["neu_gestartet"], r["quelle"] = worker_ablage.utc_text(von), "geschaetzt:tagesbeginn"
            r["neu_beendet"] = r["neu_gestartet"]       # Untergrenze: nie kleiner als `gestartet`
        vorige = r

    # (iii) jede danach freie Marke bekommt einmalig die Alt-Zeile -- ausser einer jungen oder gehaltenen (B)
    alt, zurueckgestellt = [], []
    for m in list(frei):
        if m["t"] >= jetzt - frist or m["kennung"] in gehalten:
            zurueckgestellt.append(m["kennung"])
            continue
        schluessel = (m["routine"], m["t"].astimezone(zone).date().isoformat())
        alt.append({"kennung": m["kennung"], "routine": m["routine"], "marke": m["gestartet"],
                    "geschaetzt": schluessel in unsicher_gruppen and schluessel in gruppen_zeilen})
    return {"zeilen": zeilen, "zuordnungen": zuordnungen, "alt": alt, "marken": marken, "zurueckgestellt": zurueckgestellt,
            "vergeben_lauf": vergeben_lauf, "vergeben_marke": vergeben_marke}


def bericht(p, ausgabe):
    z = p["zeilen"]
    n_routine = sum(1 for r in z if r["art"] == "routine")
    n_test = sum(1 for r in z if r["art"] == "test")
    n_unbekannt = sum(1 for r in z if r["art"] == "unbekannt")
    n_marke = sum(1 for r in z if r["quelle"].startswith("marke:"))
    n_geschaetzt = sum(1 for r in z if r["quelle"].startswith("geschaetzt:"))
    je_quelle = {}
    for zu in p["zuordnungen"]:
        je_quelle[zu["quelle"]] = je_quelle.get(zu["quelle"], 0) + 1
    ausgabe("%d Routinen gesetzt" % n_routine)
    ausgabe("%d Testzeilen umbenannt (%s)" % (n_test, TESTZEILEN_ROUTINE))
    ausgabe("%d unbekannt (Routine nicht erkennbar)" % n_unbekannt)
    ausgabe("%d Startzeiten aus Marken" % n_marke)
    ausgabe("%d Startzeiten als geschaetzt: markiert (Untergrenze aus Nachbar-Zeile bzw. Tagesbeginn)" % n_geschaetzt)
    ausgabe("%d Marken zugeordnet (%s)" % (len(p["zuordnungen"]), ", ".join(
        "%s: %d" % (k, v) for k, v in sorted(je_quelle.items())) or "keine"))
    ausgabe("%d Alt-Ausfaelle einzutragen (Quelle alt:e2)" % len(p["alt"]))
    ausgabe("%d Marken bleiben fuer den Nachtrag (juenger als die Lauf-Frist oder Markensperre gehalten)"
            % len(p["zurueckgestellt"]))
    for r in z:
        ausgabe("Zeile %d · routine %s -> %s · gestartet %s -> %s · beendet %s -> %s · Quelle %s" % (
            r["id"], r["alt_routine"], r["neu_routine"], r["alt_gestartet"], r["neu_gestartet"],
            r["alt_beendet"], r["neu_beendet"], r["quelle"]))
    for zu in p["zuordnungen"]:
        ausgabe("Marke %s · %s · Marke-Zeit %s -> Zeile %s · %s" % (
            zu["kennung"], zu["routine"], zu["marke"], zu["lauf_id"], zu["quelle"]))
    for a in p["alt"]:
        ausgabe("Marke %s · %s · Marke-Zeit %s -> neue Zeile: %s%s · alt:e2" % (
            a["kennung"], a["routine"], a["marke"], ALT_TEXT, " · zuordnung geschaetzt" if a["geschaetzt"] else ""))


# --------------------------------------------------------------------------- Wache und Kopie

def _sperr_ordner():
    return os.path.join(ablage_zustand.ordner(), worker_ablage.SPERREN_ORDNER)


def _proben(name, praefix):
    """Grund einer Sperr-Probe oder None (frei). Nur wo die Sperrdatei schon existiert: wer eine Sperre haelt, hat
    sie angelegt; eine nie angelegte Datei kann niemand halten. Die Probe gibt sofort wieder frei, haelt also nichts."""
    ordner = _sperr_ordner()
    if not os.path.exists(tor_metrik._sperre_name(ordner, name, praefix)):
        return None
    griff, grund = tor_metrik._sperre_erwerben_mit_grund(ordner, name, praefix)
    tor_metrik._sperre_freigeben(griff)
    return None if griff is not None else grund


def wache(plan, db):
    """Altlauf-Wache (Plan E2 H): [(routine, grund)] aller Routinen aus `zeitplan.json` und `starts`, deren Routinen-
    Sperre gehalten oder gestoert ist. Ohne Bedingung an Marken oder Alter: ein Altlauf im Einlass-Warten hat noch keine
    Marke, haelt die Routinen-Sperre aber schon."""
    import worker_start
    namen = {r["routine"] for r in plan.get("routinen", [])}
    if _hat(db, "starts"):
        namen |= {z["routine"] for z in db.execute("SELECT DISTINCT routine FROM starts")}
    aktiv = []
    for name in sorted(namen):
        grund = _proben(name, worker_start.LAUF_SPERRE_PRAEFIX)
        if grund is not None:
            aktiv.append((name, grund))
    return aktiv


def wache_pruefen(plan, db):
    aktiv = wache(plan, db)
    if aktiv:
        name, grund = aktiv[0]
        raise Abbruch("Lauf %s aktiv, später erneut (Routinen-Sperre %s)" % (name, grund))


def gehaltene_marken(db, frist_min, jetzt):
    """Kennungen alter Marken ohne `lauf_marke`-Eintrag, deren Markensperre ein Prozess haelt (oder gestoert ist: dann
    ist ein Lauf nicht auszuschliessen). Junge Marken braucht niemand zu proben: sie bekommen ohnehin keine Alt-Zeile."""
    if not _hat(db, "starts"):
        return set()
    eintraege = set()
    if _hat(db, "lauf_marke"):
        eintraege = {z["kennung"] for z in db.execute("SELECT kennung FROM lauf_marke")}
    grenze = jetzt - timedelta(minutes=frist_min)
    gehalten = set()
    for z in db.execute("SELECT DISTINCT kennung, gestartet FROM starts ORDER BY kennung"):
        if z["kennung"] in eintraege or _zeit(z["gestartet"]) >= grenze:
            continue
        if _proben(z["kennung"], worker_ablage.MARKEN_SPERRE_PRAEFIX) is not None:
            gehalten.add(z["kennung"])
    return gehalten


def kopie_anlegen(jetzt):
    quelle = Path(ablage_zustand.pfad("worker.sqlite"))
    ziel = quelle.parent / (KOPIE_PRAEFIX + jetzt.strftime("%Y%m%dT%H%M%SZ"))
    if ziel.exists():
        raise Abbruch("Kopie %s existiert schon" % ziel)
    src = sqlite3.connect(quelle.as_uri() + "?mode=ro", uri=True)
    dst = sqlite3.connect(ziel)
    try:
        src.backup(dst)                                  # sqlite-Backup-API: konsistenter Stand auch im WAL-Betrieb
        dst.execute("PRAGMA journal_mode=DELETE")        # eigenstaendige Datei ohne -wal/-shm
    except BaseException:
        dst.close()
        src.close()
        ziel.unlink(missing_ok=True)                     # eigene, eben angelegte Teilkopie; die Ablage bleibt unberuehrt
        raise
    dst.close()
    src.close()
    return ziel


# --------------------------------------------------------------------------- Aktionen

def _stand(db):
    if not _hat(db, "reparatur_stand"):
        return None
    z = db.execute("SELECT status FROM reparatur_stand WHERE schluessel='e2'").fetchone()
    return None if z is None else z["status"]


def trockenlauf(ausgabe):
    ausgabe("Trockenlauf (schreibt nichts) · Ablage %s" % ablage_zustand.ordner())
    plan, frist, jetzt = _zeitplan(), worker_ablage.lauf_frist_min(), datetime.now(timezone.utc)
    with worker_ablage._verbindung() as db:
        stand = _stand(db)
        if stand is not None:
            ausgabe("Hinweis: reparatur_stand.e2 steht schon auf '%s'" % stand)
        for name, grund in wache(plan, db):
            ausgabe("Hinweis: Lauf %s aktiv, später erneut (Routinen-Sperre %s): --ausfuehren und --zurueck brächen ab"
                    % (name, grund))
        p = plan_berechnen(db, plan, frist, jetzt, gehaltene_marken(db, frist, jetzt))
    bericht(p, ausgabe)
    return 0


def _schreibe_alt(db, a, jetzt_marke):
    lauf_id = worker_ablage._ausfall_in(db, a["kennung"], a["routine"], ALT_TEXT, "alt:e2", jetzt=jetzt_marke)
    if lauf_id is not None and a["geschaetzt"]:
        db.execute("UPDATE laeufe SET body = body || ' · zuordnung geschaetzt' WHERE id=?", (lauf_id,))
    return lauf_id


def _vorab(plan, frist, jetzt, mit_marken):
    """Vor der Transaktion, nur lesend: Stand, Wache (Abbruch bei gehaltener Routinen-Sperre), gehaltene Marken."""
    with worker_ablage._verbindung() as db:
        stand = _stand(db)
        wache_pruefen(plan, db)
        return stand, (gehaltene_marken(db, frist, jetzt) if mit_marken else set())


def ausfuehren(ausgabe):
    plan = _zeitplan()
    frist = worker_ablage.lauf_frist_min()
    jetzt = datetime.now(timezone.utc)
    stand, gehalten = _vorab(plan, frist, jetzt, True)
    if stand is not None:
        raise Abbruch("reparatur_stand.e2 steht schon auf '%s': kein zweiter Lauf" % stand)
    beginn = time.monotonic()
    with worker_ablage._verbindung(schreiben=True) as db:      # BEGIN IMMEDIATE: ab hier gehoert die Ablage diesem Lauf
        if _stand(db) is not None:
            raise Abbruch("reparatur_stand.e2 steht schon auf '%s'" % _stand(db))
        kopie = kopie_anlegen(jetzt)      # zweite Lese-Verbindung bei gehaltener Transaktion: der Vorzustand (WAL)
        ausgabe("Kopie: %s" % kopie)
        p = plan_berechnen(db, plan, frist, jetzt, gehalten)
        db.execute("""CREATE TABLE IF NOT EXISTS reparatur_5115(
            id INTEGER PRIMARY KEY, alt_routine TEXT, alt_gestartet TEXT, alt_beendet TEXT,
            neu_routine TEXT, neu_gestartet TEXT, neu_beendet TEXT, quelle TEXT)""")
        db.execute("""CREATE TABLE IF NOT EXISTS reparatur_stand(
            schluessel TEXT PRIMARY KEY, status TEXT, zeit_utc TEXT)""")
        for r in p["zeilen"]:
            db.execute("INSERT INTO reparatur_5115 VALUES (?,?,?,?,?,?,?,?)", (
                r["id"], r["alt_routine"], r["alt_gestartet"], r["alt_beendet"],
                r["neu_routine"], r["neu_gestartet"], r["neu_beendet"], r["quelle"]))
            db.execute("UPDATE laeufe SET routine=?, gestartet=?, beendet=? WHERE id=?",
                       (r["neu_routine"], r["neu_gestartet"], r["neu_beendet"], r["id"]))
        for zu in p["zuordnungen"]:
            db.execute("INSERT OR IGNORE INTO lauf_marke(kennung, lauf_id, quelle) VALUES (?,?,?)",
                       (zu["kennung"], zu["lauf_id"], zu["quelle"]))
        for a in p["alt"]:
            _schreibe_alt(db, a, _zeit(a["marke"]))
        db.execute("INSERT INTO reparatur_stand VALUES ('e2','repariert',?)", (worker_ablage.utc_text(jetzt),))
    ausgabe("Schreib-Transaktion gehalten: %.2f s" % (time.monotonic() - beginn))
    bericht(p, ausgabe)
    ausgabe("Repariert: reparatur_stand.e2 = repariert")
    return 0


def zurueck(ausgabe):
    plan = _zeitplan()
    frist = worker_ablage.lauf_frist_min()
    stand, _ = _vorab(plan, frist, datetime.now(timezone.utc), False)
    if stand != "repariert":
        raise Abbruch("reparatur_stand.e2 ist nicht 'repariert' (Stand: %s): nichts zurueckzunehmen" % stand)
    with worker_ablage._verbindung(schreiben=True) as db:
        if _stand(db) != "repariert":
            raise Abbruch("reparatur_stand.e2 ist nicht 'repariert'")
        n = 0
        for r in db.execute("SELECT * FROM reparatur_5115").fetchall():
            n += db.execute("UPDATE laeufe SET routine=?, gestartet=?, beendet=? WHERE id=?",
                            (r["alt_routine"], r["alt_gestartet"], r["alt_beendet"], r["id"])).rowcount
        # Spuren bleiben: die von E2 geschriebenen Zuordnungen und Alt-Zeilen behalten ihren Eintrag, nur die Quelle sagt es
        db.execute("UPDATE lauf_marke SET quelle = quelle || ':zurueckgenommen' "
                   "WHERE (quelle LIKE 'zuordnung:e2%' OR quelle LIKE 'alt:e2%') AND quelle NOT LIKE '%:zurueckgenommen'")
        db.execute("UPDATE reparatur_stand SET status='zurueckgenommen', zeit_utc=? WHERE schluessel='e2'",
                   (worker_ablage.utc_text(datetime.now(timezone.utc)),))
    ausgabe("%d Zeilen auf die Alt-Werte zurueckgesetzt (keine Zeile geloescht); reparatur_stand.e2 = zurueckgenommen" % n)
    return 0


def main(argv=None, ausgabe=print):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    gruppe = ap.add_mutually_exclusive_group()
    gruppe.add_argument("--ausfuehren", action="store_true", help="Reparatur ausfuehren (sonst Trockenlauf)")
    gruppe.add_argument("--zurueck", action="store_true", help="Reparatur zuruecknehmen")
    args = ap.parse_args(argv)
    try:
        if args.ausfuehren:
            return ausfuehren(ausgabe)
        if args.zurueck:
            return zurueck(ausgabe)
        return trockenlauf(ausgabe)
    except Abbruch as exc:
        print("ABBRUCH: %s" % exc, file=sys.stderr)
        return EXIT_ABBRUCH
    except worker_ablage.WorkerFehler as exc:
        print("FEHLER: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
