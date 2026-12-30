#!/usr/bin/env python3
"""Chef-Kandidaten: lokale Rückstand-Sicht, begrenzte Leser und getrenntes Nachziehen."""
import argparse
import hashlib
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid

import adapter_puls
import worker_ablage as ablage
from start_hilfe import flags_verborgen

# Wert 0x200 · Python subprocess.CREATE_NEW_PROCESS_GROUP / adapter_puls ·
# eigene Gruppe fuer Baum-Abbruch; flags_verborgen ergaenzt wirksames CREATE_NO_WINDOW.
PROZESS_GRUPPE = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)

# Wert · Quelle · Folge: B4 der geprüften Lese-Kopie #4085 (2026-12-12).
RUECKSTAND_MIN = 60  # ⚠ BAUCH, ein Weckertakt; erst danach Ablehnung melden.
HAENGT_H = 72  # ⚠ BAUCH, Z2 „seit Tagen“; ältere laeuft-Tickets sind Kandidaten.
STUFEN_H = (24, 72, 168)  # ⚠ BAUCH, Z2; danach alle 168 h erinnern.
# Wert: sechs Stoerungsklassen unten. Quelle: Hans 2026-12-13, Kommentar 7674983092,
# Entscheid 15/E5c; aus_quelle/rueckstand_lesen @ 2f85a94c74.
# Folge: neue Stoerung vor neuem Rest, dann Stoerungs- vor Rest-Erinnerung.
# #5003: "behoben" bleibt Stoerungsklasse (Entscheid 15/E5c), steht aber in lage() hinter
# aller offenen Arbeit (Rang 4) und wird nur einmal gemeldet; still/erledigt nimmt es heraus
# (vorher bedingungslos: kehrte bei jedem Lauf zurueck und verdraengte 3 Plaetze).
STOERUNG_KLASSEN = frozenset({"Ausfall", "behoben", "wiederkehrender Fehler",
                             "Quelle nicht lesbar", "Hauptordner-Rückstand", "Hauptordner weicht ab"})
FENSTER_H = 168  # B4, sieben Tage; ältere Wiederholungsbelege zählen nicht.
FEHLER_TAGE = 2  # ⚠ BAUCH, kleinste Wiederholung; zwei verschiedene Kalendertage.
LASTWAECHTER_WIEDERHOLUNGEN = 2  # ⚠ BAUCH, B1; erst zwei Übergaben drücken.
MAX_PUNKTE = 3  # Hans „keinen neuen Lagebericht“; Rest bleibt neu.
PRECHECK_TIMEOUT_S = 180  # Orca-Hilfe/B4; Vertrag mit zeitplan.json, durch Test geprüft.
LESE_FRIST_S = 150  # ⚠ BAUCH, B4; gemeinsam für lokale und parallele Leser, 30 s Aufräumpuffer.
ABGLEICH_H = 3  # ⚠ BAUCH, drei verpasste Stundenläufe; Abgleich-Ausfall melden.
TOR_ENDE_S = 240  # ⚠ BAUCH, 180 s + 60 s Puffer; danach mit Vermerk starten.
POLL_S = 1  # B4; Torende einmal pro Sekunde prüfen.
# Je Ort 600 s (⚠ BAUCH, >3x Sperrenwartezeit; #5849: Gesamtfrist = Wert x Zahl der verschiedenen Orte, weil
# das Kind sie nacheinander vorspult). Folge: Hänger samt Kindern beenden; bei zwei Orten erst nach 1200 s. Mit
# TOR_ENDE_S sind das 24 min: unter NACHZUG_TOT_MIN (30 min) und dem Takt der chef-wache (60 min).
NACHZUG_FRIST_S = 600
NACHZUG_TOT_MIN = 30  # ⚠ BAUCH, B4; tote Marke mit neuer Kennung übernehmen.
SPERRE_S = 180.0  # MainTxnLock-Bestandswert/B6; nur Erwerbs-Wartezeit.
GH_ZEITLIMIT = 60  # ticket_sitzung.GH_ZEITLIMIT/B4; lokaler git-Leser begrenzt.
# Vorhandene Begrenzung der GH-Ticket-Quelle, keine neue stillschweigende Kappe.
from cockpit_quellen import TICKET_LIMIT
from worker_tafel import KURZ_FALL_ROUTINEN
# Ticket-Repo ausdruecklich (Wert und Folge: welle_merge.TICKET_REPO); nie aus dem Arbeitsordner.
from welle_merge import TICKET_REPO

# Prüfwert-Länge in Hex-Zeichen; Quelle #5003 (WinError 206 bei langem --stand);
# Folge: 16 Zeichen = 64 Bit, genug gegen Verwechslung je Schlüssel, kurz auf der Befehlszeile.
STAND_PRUEFWERT_LAENGE = 16

ROOT = Path(__file__).resolve().parents[1]
LASTWAECHTER_ZIELE = (4101,)  # lastwaechter.ZIELE/B6; Roundtrip-Test schützt Drift.
LESER = ("wartende", "halte", "wiedervorlagen", "herzschlag", "tests_ci", "mutation_trend", "langfuse")


def jetzt():
    return datetime.now(timezone.utc)


def datum(text):
    d = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if d.utcoffset() is None:
        raise ValueError("Zeit ohne Zeitzone")
    return d


def stand_pruefwert(stand):
    return hashlib.sha256(str(stand).encode("utf-8")).hexdigest()[:STAND_PRUEFWERT_LAENGE]


def kandidat(schluessel, klasse, stand, quelle, *, seit=None, nr=None, detail="", bedingungslos=False):
    return {"schluessel": schluessel, "klasse": klasse, "stand": str(stand), "seit": seit,
            "quelle": quelle, "nr": nr, "detail": detail, "bedingungslos": bedingungslos,
            "erinnerung": False,
            "detail_befehl": "python scripts/chef_lage.py zeigen --nr %s" % nr if nr is not None
            else "python scripts/chef_lage.py rueckstand" if quelle == "rueckstand"
            else "python scripts/chef_lage.py zeigen --json"}


def lesefehler(quelle, art, detail):
    return kandidat("quelle:" + quelle, "Quelle nicht lesbar", quelle + ":" + art, quelle, detail=detail)


def aus_quelle(name, d, uhr):
    """Bestands-Schemas an der Prozessgrenze strikt lesen; Fehler übersetzt der Sammler."""
    import re
    p = []
    def add(key, klasse, stand, **kw):
        p.append(kandidat(key, klasse, stand, name, **kw))
    if name == "wartende":
        for e in d["eintraege"]:
            add("ticket:%s" % e["nr"], "blockiert Hans",
                json.dumps([e["frage"], e["stand_notiz"]], ensure_ascii=False, sort_keys=True),
                nr=e["nr"], seit=e["zuletzt_aktiv"], detail=json.dumps(e, ensure_ascii=False))
    elif name == "haengt":
        if len(d) >= TICKET_LIMIT:
            raise ValueError("Ticket-Limit erreicht; Quelle unvollständig")
        for e in d:
            if uhr - datum(e["updatedAt"]) > timedelta(hours=HAENGT_H):
                add("haengt:%s" % e["number"], "hängt seit Tagen", e["updatedAt"],
                    nr=e["number"], seit=e["updatedAt"], detail=e["title"])
    elif name == "halte":
        if d["nicht_lesbar"]:
            raise ValueError("Halte-Zeilen nicht lesbar: %r" % d["nicht_lesbar"])
        for art, feld in (("handgriff", "text"), ("protokoll", "frage")):
            for e in d["protokolle" if art == "protokoll" else "handgriffe"]:
                if e["ticket_offen"] is False or (art == "protokoll" and e["stellung"] != "semi"):
                    continue
                # E5a: UTC-Tagesbeginn statt int/str-Mischung; innerhalb des Tages stabil.
                seit = None if e["alter_tage"] is None else (
                    uhr.astimezone(timezone.utc).date() - timedelta(days=e["alter_tage"])
                ).isoformat() + "T00:00:00Z"
                add("halt:%s:%s:%s" % (art, e["nr"], e["url"]), "fällige Entscheidung", e[feld],
                    nr=e["nr"], seit=seit, detail=json.dumps(e, ensure_ascii=False))
    elif name == "wiedervorlagen":
        for e in d["eintraege"]:
            add("review:%s:%s" % (e["quelle"], e["id"]), "fällige Entscheidung", e["ausloeser"],
                detail=json.dumps(e, ensure_ascii=False))
    elif name == "tafel":
        for e in d["handlung"]:
            if e["art"] in ("fehler", "kein_ergebnis"):
                routine = e["text"].split(" · ", 1)[0]
                add("ausfall:tafel:%s:%s" % (routine, e["art"]), "Ausfall", e["art"], detail=e["text"])
        for zeile in d["ausgeblieben"]:
            routine = zeile.split(" · ", 1)[0]
            termin = zeile.split("fällig ", 1)[1]
            add("ausfall:ausgeblieben:" + routine, "Ausfall", termin, detail=zeile)
        if len(d["verspaetet_offen"]) != len(d["verspaetet_offen_termine"]):
            raise ValueError("Tafel: verspätete Termine nicht parallel")
        for e, text in zip(d["verspaetet_offen_termine"], d["verspaetet_offen"]):
            add("ausfall:verspaetet:" + e["routine"], "Ausfall", e["faellig"], detail=text)
        for e in d["faelle"]:
            if e["routine"] not in KURZ_FALL_ROUTINEN:
                continue
            f = e["text"]
            key = "fall:%s:%s" % (e["routine"], json.dumps(ablage.fall_schluessel(f), ensure_ascii=False))
            beendet = e["routine"] in ("runner", "schlange") and bool(f.get("beendet"))
            add(key, "behoben" if beendet else "wiederkehrender Fehler",
                # Messzeiten wechseln bei jedem Routinenlauf, nicht der Zustand (Audit R1).
                # Vollständiger Befund bleibt im Detail; fachliche Felder inkl. Ende bleiben im Stand.
                json.dumps({k: v for k, v in f.items() if k not in ("gemessen_utc", "letzte_messung_utc")},
                           ensure_ascii=False, sort_keys=True), seit=e["seit"],
                detail=json.dumps(f, ensure_ascii=False))
        for routine, zeilen in d["fruehere_fehler"].items():
            tage = {datum(e["gestartet"]).date() for e in zeilen
                    if uhr - datum(e["gestartet"]) <= timedelta(hours=FENSTER_H)}
            if len(tage) >= FEHLER_TAGE:
                add("fehler:" + routine, "wiederkehrender Fehler", "wiederholt")
    elif name == "lastwaechter":
        funde = {}
        kopf = re.compile(r"Übergabe von lastwaechter \(#3458\) an ticket-(\d+) \(Rechner ([^)]+)\): (\d+) schwere")
        zeile = re.compile(r"^(.*?), Art (.*?), Skript (.*?), ([\d.]+) Kerne, Dauer ([\d.]+) s, Herkunft (.*)$")
        for e in d["comments"]:
            teile = e["body"].splitlines()
            m = kopf.match(teile[0]) if teile else None
            if m is None:
                continue  # Hand-Kommentare sind laut B1 keine maschinellen Übergaben.
            if int(m[1]) not in LASTWAECHTER_ZIELE:
                raise ValueError("Lastwächter: unbekanntes Ziel")
            if not timedelta(0) <= uhr - datum(e["createdAt"]) <= timedelta(hours=FENSTER_H):
                continue
            keys = set()
            for text in teile[1:]:
                if not text.strip():
                    continue
                z = zeile.fullmatch(text)
                if z is None:
                    raise ValueError("Lastwächter: Fundzeile nicht lesbar: " + text)
                skript = z[3] if z[3] else "-"
                keys.add("lastwaechter:%s:%s:%s:%s" % (m[2], z[1], z[2], skript))
            if not keys and int(m[3]):
                raise ValueError("Lastwächter: Fundzeilen fehlen")
            for key in keys:
                funde.setdefault(key, []).append(e["createdAt"])
        for key, zeiten in funde.items():
            if len(zeiten) >= LASTWAECHTER_WIEDERHOLUNGEN:
                add(key, "wiederkehrender Fehler", "wiederholt", seit=min(zeiten))
    elif name == "langfuse":
        if d["angeschlossen"] is False:
            add("quelle:langfuse", "Quelle nicht eingerichtet", "nicht-eingerichtet", detail=d["hinweis"])
        elif d["veraltet"]:
            p.append(lesefehler(name, "fehler", "Langfuse ist veraltet"))
    elif name == "herzschlag":
        if d["dauer"]["status"] != "online":
            add("ausfall:herzschlag:dauer", "Ausfall", "gestoert", detail=json.dumps(d["dauer"]))
        e = d["empfang"]
        if e is not None:
            if e["nicht_pruefbar"]["anzahl"]:
                p.append(lesefehler(name, "fehler", e["nicht_pruefbar"]["grund"]))
            if e["nicht_zugestellt"]["anzahl"] or e["nicht_zugestellt_im_postfach"] or e["nicht_im_postfach"]:
                add("ausfall:herzschlag:empfang", "Ausfall", "gestoert", detail=json.dumps(e))
    elif name == "tests_ci":
        e = d["letzter_aussagekraeftiger"]
        if e is not None and e["ergebnis"] in ("failure", "cancelled", "timed_out", "action_required"):
            add("ausfall:tests_ci:ks-tests-pc", "Ausfall", e["url"], seit=e["zeit"], detail=e["titel"])
    elif name == "mutation_trend":
        # Eine Quelle/ein Schlüssel, auch wenn mehrere Mutationsziele zugleich ausfallen.
        # Nur die Zustandswörter des Lesers, keine Zähler oder Messzeit im Stand.
        zustaende = {ziel["eintraege"][-1]["status"] for ziel in d["ziele"]
                     if ziel["eintraege"] and ziel["eintraege"][-1]["status"] != "ok"}
        if zustaende:
            add("ausfall:mutation_trend", "Ausfall", "+".join(sorted(zustaende)), detail=json.dumps(d))
    else:
        raise ValueError("Unbekannte Quelle " + name)
    return p


def _git(haupt, *args, check=True, frist=None):
    timeout = GH_ZEITLIMIT if frist is None else min(GH_ZEITLIMIT, frist - time.monotonic())
    if timeout <= 0:
        raise subprocess.TimeoutExpired(["git", *args], 0)
    p = subprocess.run(["git", "-C", str(haupt), *args], stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, encoding="utf-8", timeout=timeout,
                       creationflags=flags_verborgen(PROZESS_GRUPPE), start_new_session=os.name != "nt")
    if check:
        p.check_returncode()
    return p


def _grund_am_ort(grund, ort, orte):
    """Nachzug-Grund fuer den Ort `ort`. Bei zwei Orten traegt `grund` "Ort <x>: " je versuchtem Ort; der
    letzte genannte ist der, an dem der Nachzug hielt, ein nicht genannter wurde nicht versucht."""
    if len(orte) == 1:
        return grund
    marke = "Ort %s: " % ort
    stellen = {o: grund.find("Ort %s: " % o) for o in orte}
    halt = max(stellen, key=stellen.get)
    if stellen[halt] < 0:      # Grund ohne Ortsangabe (Fehler vor oder neben dem Nachzug)
        return marke + grund
    if stellen[ort] < 0:
        return marke + "nicht versucht"
    if ort == halt:
        vermerk = grund[:min(s for s in stellen.values() if s >= 0)]
        return marke + vermerk + grund[stellen[ort] + len(marke):]
    return marke + grund[stellen[ort] + len(marke):stellen[halt]].rstrip("; ")


def rueckstand_lesen(*, frist=None):
    # Dieselben Orte wie die Vorpruefung der uebrigen Wecker: Werkzeug-Ort, dann Auftrags-Ort (oder nur einer).
    from worker_automationen import _precheck_orte
    if frist is None:
        frist = time.monotonic() + LESE_FRIST_S
    orte = _precheck_orte()
    n = ablage.chef_nachzug_lesen()
    p, veraltet = [], False
    for i, ort in enumerate(orte):
        haupt = Path(ort)
        # Der Werkzeug-Ort bekommt nur bei zwei Orten einen eigenen Schluessel; "hauptordner" bleibt der alte.
        schluessel = "werkzeugort" if len(orte) > 1 and i == 0 else "hauptordner"
        ortsangabe = "Ort %s: " % ort if len(orte) > 1 else ""
        def git(*args, haupt=haupt, **kw):
            return _git(haupt, *args, frist=frist, **kw)
        head = git("rev-parse", "HEAD").stdout.strip()
        origin = git("rev-parse", "origin/main").stdout.strip()
        zeiten = []
        fetch = Path(git("rev-parse", "--git-path", "FETCH_HEAD").stdout.strip())
        if not fetch.is_absolute():
            fetch = haupt / fetch
        if fetch.exists():
            zeiten.append(datetime.fromtimestamp(fetch.stat().st_mtime, timezone.utc))
        if n is not None and n["ok_utc"] is not None:
            zeiten.append(datum(n["ok_utc"]))
        veraltet = veraltet or not zeiten or jetzt() - max(zeiten) > timedelta(hours=ABGLEICH_H)
        if head == origin:
            continue
        vorfahr = git("merge-base", "--is-ancestor", "HEAD", "origin/main", check=False)
        if vorfahr.returncode not in (0, 1):
            vorfahr.check_returncode()
        anzahl = int(git("rev-list", "--count", "HEAD..origin/main").stdout)
        stand = json.dumps([anzahl, origin], separators=(",", ":"))
        if vorfahr.returncode == 1:
            p.append(kandidat(schluessel, "Hauptordner weicht ab", stand, "rueckstand", detail=ortsangabe))
        else:
            zeiten = git("log", "--reverse", "--format=%cI", "HEAD..origin/main").stdout.splitlines()
            if not zeiten:
                raise ValueError("Fehlende Änderungsstände ohne Datum")
            if jetzt() - datum(zeiten[0]) > timedelta(minutes=RUECKSTAND_MIN) and n is not None and n["art"] == "abgelehnt":
                p.append(kandidat(schluessel, "Hauptordner-Rückstand", stand, "rueckstand", seit=zeiten[0],
                                  detail=_grund_am_ort(n["grund"], ort, orte)))
    kopf = []
    if veraltet:
        kopf.append(lesefehler("Abgleich mit GitHub", "abgleich-alt", "Letzter erfolgreicher Abgleich älter als drei Stunden"))
    if n is not None and n["art"] == "haengt":
        kopf.append(lesefehler("Hintergrund-Nachzug", "haengt", n["grund"]))
    return kopf + p


def quellen_befehle():
    befehle = {name: [sys.executable, str(ROOT / "scripts/cockpit_quellen.py"), name] for name in LESER}
    befehle["tafel"] = [sys.executable, str(ROOT / "scripts/worker_tafel.py"), "lage", "--kurz", "--json", "--fenster-h", str(FENSTER_H)]
    befehle["haengt"] = ["gh", "issue", "list", "--repo", TICKET_REPO, "--state", "open", "--label", "laeuft", "--limit", str(TICKET_LIMIT), "--json", "number,title,updatedAt"]
    for nr in LASTWAECHTER_ZIELE:
        befehle["lastwaechter"] = ["gh", "issue", "view", str(nr), "--repo", TICKET_REPO, "--json", "comments"]
    return befehle


def quellen_laufen(befehle=None, frist_s=None):
    """Eine gemeinsame Frist; Dateien statt Rohre, auch ein Enkel hält uns nicht auf."""
    if befehle is None:
        befehle = quellen_befehle()
    if frist_s is None:
        frist_s = LESE_FRIST_S
    ende = time.monotonic() + frist_s
    ergebnis, prozesse = {}, {}
    # Ein Nachzügler im Baum kann eine Ausgabedatei noch halten (WinError 32): Rest bleibt liegen statt Absturz.
    with tempfile.TemporaryDirectory(prefix="chef-leser-", ignore_cleanup_errors=True) as temp:
        try:
            for i, (name, argv) in enumerate(befehle.items()):
                aus = open(Path(temp) / (str(i) + ".out"), "w+b")
                err = open(Path(temp) / (str(i) + ".err"), "w+b")
                prozesse[name] = (None, aus, err)
                try:
                    # GH_REPO bindet auch die gh-Aufrufe der Leser-Skripte (`{owner}/{repo}`, issue) ans Ticket-Repo.
                    proc = subprocess.Popen(argv, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=aus, stderr=err,
                                            env=dict(os.environ, GH_REPO=TICKET_REPO),
                                            creationflags=flags_verborgen(PROZESS_GRUPPE), start_new_session=os.name != "nt")
                    prozesse[name] = (proc, aus, err)
                except OSError as exc:
                    ergebnis[name] = lesefehler(name, "fehler", str(exc))
            offen = {n for n, (p, _, _) in prozesse.items() if p is not None}
            while offen:
                for name in list(offen):
                    proc, aus, err = prozesse[name]
                    if proc.poll() is not None:
                        offen.remove(name)
                        aus.seek(0); err.seek(0)
                        try:
                            if proc.returncode:
                                raise ValueError("Exit %s: %s" % (proc.returncode, err.read().decode("utf-8", errors="replace")))
                            ergebnis[name] = json.loads(aus.read().decode("utf-8"))
                        except (ValueError, UnicodeError) as exc:
                            ergebnis[name] = lesefehler(name, "fehler", str(exc))
                    elif time.monotonic() >= ende:
                        kill = adapter_puls.kill_baum(proc)
                        offen.remove(name)
                        detail = "Gemeinsame Lese-Frist überschritten"
                        if not kill.bestaetigt or not kill.baum:
                            detail += "; Baum-Abbruch nicht bestätigt: " + kill.grund
                        ergebnis[name] = lesefehler(name, "zu-langsam", detail)
                if offen:
                    time.sleep(min(POLL_S, max(0, ende - time.monotonic())))
        finally:
            for proc, aus, err in prozesse.values():
                if proc is not None and proc.poll() is None:
                    adapter_puls.kill_baum(proc)
                aus.close(); err.close()
    if os.path.exists(temp):
        print(json.dumps(lesefehler("Leser-Aufräumen", "fehler", "Ordner blieb liegen: " + temp), ensure_ascii=False), file=sys.stderr)
    return ergebnis


def _sammeln():
    punkte, gelesen = [], set()
    frist = time.monotonic() + LESE_FRIST_S
    try:
        punkte.extend(rueckstand_lesen(frist=frist))
        gelesen.update(("rueckstand", "Abgleich mit GitHub", "Hintergrund-Nachzug"))
    except subprocess.TimeoutExpired as exc:
        punkte.append(lesefehler("rueckstand", "zu-langsam", str(exc)))
    except (OSError, ValueError, ablage.WorkerFehler, subprocess.SubprocessError) as exc:
        punkte.append(lesefehler("rueckstand", "fehler", str(exc)))
    for name, d in quellen_laufen(frist_s=max(0, frist - time.monotonic())).items():
        if isinstance(d, dict) and d.get("klasse") == "Quelle nicht lesbar":
            punkte.append(d)
            continue
        try:
            neu = aus_quelle(name, d, jetzt())
            punkte.extend(neu)
            if not any(p["klasse"] == "Quelle nicht lesbar" for p in neu):
                gelesen.add(name)
        except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            punkte.append(lesefehler(name, "fehler", str(exc)))
    return punkte, gelesen


sammeln = _sammeln


def filtern(punkte, gelesen, gemeldet):
    ergebnis = []
    keys = {p["schluessel"] for p in punkte}
    for p in punkte:
        alt = gemeldet.get(p["schluessel"])
        # "erledigt" macht wiederkehrende Punkte neu; ein behobener Punkt ist damit schon erledigt (#5003).
        neu = (alt is None or alt["stand"] != p["stand"]
               or (alt["urteil"] == "erledigt" and p["klasse"] != "behoben"))
        if p["bedingungslos"] or neu:
            ergebnis.append(dict(p, erinnerung=False))
        elif alt["urteil"] == "gemeldet" and p["klasse"] != "behoben":  # #5003: Behobenes nur einmal, keine Erinnerung
            stunden = STUFEN_H[min(alt["stufe"], len(STUFEN_H) - 1)]
            if jetzt() - datum(alt["zuletzt_utc"]) >= timedelta(hours=stunden):
                ergebnis.append(dict(p, erinnerung=True))
    for key, alt in gemeldet.items():
        if key not in keys and alt["quelle"] in gelesen and alt["urteil"] == "gemeldet" and alt["klasse"] != "behoben":
            ergebnis.append(kandidat(key, "behoben", alt["stand"], alt["quelle"], detail="Quelle gelesen, Punkt nicht mehr vorhanden"))
    return ergebnis


def lage(*, alle=False, nr=None, weckbefund=True):
    def rang(p):
        if p["klasse"] == "behoben":
            return 4  # #5003: Erledigtes steht hinter jeder offenen Arbeit, auch hinter Erinnerungen.
        if p["klasse"] in STOERUNG_KLASSEN:
            return 2 if p["erinnerung"] else 0
        return 3 if p["erinnerung"] else 1

    punkte, gelesen = sammeln()
    gemeldet = ablage.chef_gemeldet_lesen()
    result = filtern(punkte, gelesen, gemeldet) if nr is None else punkte
    keys = {p["schluessel"] for p in result}
    if weckbefund:
        for p in ablage.chef_weckbefund_lesen():
            alt = gemeldet.get(p["schluessel"])
            if p["schluessel"] not in keys and (alt is None or alt["stand"] != p["stand"]):
                result.append(dict(p, erinnerung=False)); keys.add(p["schluessel"])
    result.sort(key=lambda p: (rang(p), p["seit"] is None, p["seit"] or "", p["schluessel"]))
    if nr is not None:
        result = [p for p in result if p["nr"] == nr]
    weitere = 0 if alle else max(0, len(result) - MAX_PUNKTE)
    result = [dict(p, stand_pruefwert=stand_pruefwert(p["stand"])) for p in result]  # #5003: an einer Stelle für alle Kandidaten
    return {"kandidaten": result if alle else result[:MAX_PUNKTE], "weitere": weitere,
            "quellenfehler": [p for p in punkte if p["klasse"] == "Quelle nicht lesbar"]}


def nachzug_starten():
    lauf_id = str(uuid.uuid4())
    zeit = jetzt()
    if not ablage.chef_nachzug_reservieren(lauf_id, zeit=zeit, vor=zeit - timedelta(minutes=NACHZUG_TOT_MIN)):
        return False
    try:
        # Keine geerbten Kanaele, kein wait: der Nachzug ueberlebt das Torende.
        # CREATE_NO_WINDOW statt DETACHED_PROCESS (das NO_WINDOW unwirksam macht).
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "nachziehen", lauf_id,
                          "--tor-pid", str(os.getpid())], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=ROOT,
                         creationflags=flags_verborgen(PROZESS_GRUPPE), start_new_session=os.name != "nt")
    except OSError as exc:
        ablage.chef_nachzug_ende(lauf_id, "abgelehnt", "Nachzug nicht startbar: " + str(exc), zeit=jetzt())
        raise
    return True


def nachziehen(lauf_id, tor_pid):
    from cockpit_quellen import _pid_lebt
    ende = time.monotonic() + TOR_ENDE_S
    while _pid_lebt(tor_pid) and time.monotonic() < ende:
        time.sleep(POLL_S)
    vermerk = "Torende nicht abgewartet; " if _pid_lebt(tor_pid) else ""
    if not ablage.chef_nachzug_beginn(lauf_id, zeit=jetzt(), pid=os.getpid()):
        return 0
    proc = None
    try:
        from worker_automationen import _precheck_orte
        frist = NACHZUG_FRIST_S * len(_precheck_orte())
    except Exception as exc:  # Systemgrenze Hintergrund-Nachzug: Ergebnis statt verlorener Marke.
        ablage.chef_nachzug_ende(lauf_id, "abgelehnt", vermerk + str(exc), zeit=jetzt())
        return 0
    try:
        proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "nachziehen-kern", lauf_id, "--vermerk", vermerk],
                                cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, creationflags=flags_verborgen(PROZESS_GRUPPE),
                                start_new_session=os.name != "nt")
        proc.wait(timeout=frist)
        # Das Kind schließt selbst per CAS ab. Ohne Ergebnis ist seine Marke noch gesetzt.
        ablage.chef_nachzug_ende(lauf_id, "abgelehnt", vermerk + "Kindprozess ohne Ergebnis, Exit %s" % proc.returncode, zeit=jetzt())
    except subprocess.TimeoutExpired:
        kill = adapter_puls.kill_baum(proc)
        grund = vermerk + "Nachzug nach %s s beendet" % frist
        if not kill.bestaetigt or not kill.baum:
            grund += "; Baum-Abbruch nicht bestätigt: " + kill.grund
        ablage.chef_nachzug_ende(lauf_id, "haengt", grund, zeit=jetzt())
    except OSError as exc:
        ablage.chef_nachzug_ende(lauf_id, "abgelehnt", vermerk + str(exc), zeit=jetzt())
    finally:
        if proc is not None and proc.poll() is None:
            adapter_puls.kill_baum(proc)
    return 0


def nachziehen_kern(lauf_id, vermerk=""):
    from worker_automationen import _precheck_orte
    from welle_merge import MainTxnLock, _pr_nachzug_unter_g
    belegt = False
    def sperre():
        nonlocal belegt
        try:
            return MainTxnLock(haupt, timeout=SPERRE_S).__enter__()
        except TimeoutError:
            belegt = True
            raise
    orte, gruende, haupt = [], [], None
    try:
        orte = _precheck_orte()
        for haupt in orte:      # beim ersten Ort, der nicht nachzieht, ist Schluss
            head = _git(haupt, "rev-parse", "HEAD").stdout.strip()
            r = _pr_nachzug_unter_g(str(ROOT), haupt, "", head, lock_timeout=SPERRE_S,
                                   sperre=sperre, beleg="chef_lage nachziehen")
            art = {"LANDED": "ok", "NACHZUG_OFFEN": "sperre" if belegt else "abgelehnt", "INDETERMINATE": "abweichend"}[r.status]
            gruende.append("Ort %s: %s" % (haupt, r.message) if len(orte) > 1 else r.message)
            if art != "ok":
                break
        grund = "; ".join(gruende)
    except Exception as exc:  # Systemgrenze Hintergrund-Nachzug: Ergebnis statt verlorener Marke.
        art = "abgelehnt"
        grund = "; ".join(gruende + ["Ort %s: %s" % (haupt, exc)]) if len(orte) > 1 else str(exc)
    ablage.chef_nachzug_ende(lauf_id, art, vermerk + grund, zeit=jetzt())
    return 0


def precheck():
    try:
        d = lage(alle=True, weckbefund=False)
        punkte = d["kandidaten"]
        ablage.chef_weckbefund_schreiben(punkte, zeit=jetzt())
        # Meldestand und Tor-Wissen sind verschieden: auch ein bereits gemeldeter
        # Quellenausfall beweist nicht, dass hinter der Quelle nichts Neues liegt.
        code = 0 if punkte or d["quellenfehler"] else 1
    except Exception as exc:  # Tor-Systemgrenze: nur positiv bestätigtes Nichts darf schweigen.
        punkte = [lesefehler("Tor", "fehler", str(exc))]
        code = 0
    print(json.dumps({"kandidaten": punkte}, ensure_ascii=False))
    try:
        nachzug_starten()  # Letzte Handlung: danach ausschließlich mit Exit-Code beenden.
    except Exception as exc:  # Ablage/Prozessstart nicht möglich: fail-open, Fehler sichtbar.
        print(json.dumps(lesefehler("Nachzug-Start", "fehler", str(exc)), ensure_ascii=False), file=sys.stderr)
        return 0
    return code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="befehl", required=True)
    zeigen = sub.add_parser("zeigen")
    zeigen.add_argument("--json", action="store_true")
    zeigen.add_argument("--nr", type=int)
    sub.add_parser("rueckstand")
    sub.add_parser("precheck")
    v = sub.add_parser("vermerken")
    v.add_argument("schluessel")
    gruppe = v.add_mutually_exclusive_group(required=True)
    gruppe.add_argument("--stand")
    gruppe.add_argument("--stand-pruefwert", dest="stand_pruefwert")  # #5003: ohne vollen Stand auf der Befehlszeile
    v.add_argument("--urteil", required=True, choices=("gemeldet", "still", "erledigt"))
    n = sub.add_parser("nachziehen")
    n.add_argument("lauf_id")
    n.add_argument("--tor-pid", type=int, required=True)
    k = sub.add_parser("nachziehen-kern")
    k.add_argument("lauf_id")
    k.add_argument("--vermerk", default="")
    args = parser.parse_args(argv)
    if args.befehl == "precheck":
        return precheck()
    if args.befehl == "nachziehen":
        return nachziehen(args.lauf_id, args.tor_pid)
    if args.befehl == "nachziehen-kern":
        return nachziehen_kern(args.lauf_id, args.vermerk)
    try:
        if args.befehl == "vermerken":
            # Erneutes Lesen erlaubt Prüfung, verändert aber ausschließlich den expliziten Schlüssel.
            kandidaten = lage(alle=True)["kandidaten"]
            p = next((p for p in kandidaten if p["schluessel"] == args.schluessel
                      and (p["stand"] == args.stand if args.stand is not None
                           else p["stand_pruefwert"] == args.stand_pruefwert)), None)
            if p is None:
                raise ValueError("Punkt mit diesem Stand nicht gezeigt; erneut zeigen aufrufen")
            ablage.chef_vermerken(args.schluessel, p["klasse"], p["stand"], args.urteil, p["quelle"], zeit=jetzt())
            return 0
        if args.befehl == "rueckstand":
            d = {"kandidaten": rueckstand_lesen()}
        else:
            d = lage(nr=args.nr)
        print(json.dumps(d, ensure_ascii=False))
        return 0
    except Exception as exc:  # CLI-Systemgrenze: auch Lesefehler sind ein Kandidat, kein Schweigen.
        print(json.dumps({"kandidaten": [lesefehler("Chef", "fehler", str(exc))], "weitere": 0}, ensure_ascii=False))
        return 2 if args.befehl == "vermerken" else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
