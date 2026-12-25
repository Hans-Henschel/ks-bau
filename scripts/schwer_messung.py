#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""schwer_messung — Messstand fuer die Zeit-Pruefung schwerer Tests (W-TESTBAU-KRITERIUM-1).

Das Problem, das dieses Skript loest:

    `testgate_klassen.py schwer` soll einen Test, der dauerhaft ueber der Grenze liegt,
    nach einer Begruendung fragen (Marke `pytest.mark.schwer`). Die Dauer misst sie
    selbst nie: sie liest nur einen Messstand. Den baut dieses Skript ausserhalb der
    Merge-Schlange (Workflow `.github/workflows/ks-schwer-messung.yml`) aus den
    JUnit-Berichten der letzten gruenen Volllaeufe von `ks-tests-pc`.

Rechnung (Plan BAUPLAN_SYS-TESTBAU-01_wackeln-und-last.md, W-TESTBAU-KRITERIUM-1,
Tabelle "Entscheid Grenze"):
    * je Lauf die Vereinigung der Teile (`junit-teil-1` .. `junit-teil-N`, N aus den
      Jobs des Laufs), Attribut `time` je `testcase`; uebersprungene Faelle zaehlen nicht;
    * nur Laeufe der eigenen Runner: die Jobs-API muss alle Teile mit dem Eigen-Runner-Label
      in `labels` melden; hosted Laeufe (Weg `github`) werden nicht gezaehlt und nicht
      geladen (die 10-s-Grenze gilt fuer die eigenen Runner);
    * Fenster 1 = die letzten fuenf auswertbaren Laeufe, Fenster 2 = die fuenf davor;
      je Fenster der Median je Test ueber die Laeufe, in denen der Test vorkommt;
    * unter zehn auswertbaren Laeufen: Stand "nicht gemessen" (kein Rot, die Pruefung
      meldet "kein Messstand"); ein Lauf ohne JUnit oder mit unlesbarem JUnit zaehlt nicht.

Zwei Wege zur Eingabe:
    --junit-ordner DIR   je Lauf ein Unterordner, Name = Lauf-Nummer (groesser = neuer),
                         darin beliebig viele `*.xml` (rekursiv). Fuer Probe und Tests.
    --holen              holt die Laeufe per `gh` (GH_REPO bzw. --gh-repo) in einen
                         Wegwerf-Ordner und rechnet dann wie oben (Workflow-Weg).

Dritte Ausgabe (Ticket #5658):
    --je-datei           nur mit --junit-ordner: statt des Stands die Sekunden je Testdatei aus
                         dem neuesten auswertbaren Lauf, Form wie `scripts/testdauer_je_datei.json`
                         ({"quelle": {...}, "sekunden": {pfad: s}}); Leser `ci_teststufe.lies_dauern`,
                         Aufrufer Job `ks-zeitwerte` in `.github/workflows/ks-bau-pruefung.yml`.

Stand-Datei (JSON, UTF-8), gelesen von `lies_stand` (einziger Leser):
    {"format": 1, "erstellt": "<ISO-UTC>", "status": "gemessen" | "nicht gemessen",
     "grund": "<Text>", "grenze_s": 10.0, "fenster_groesse": 5,
     "laeufe": [<Lauf-Nummern, neueste zuerst>],
     "tests": {"tests/x.py::[Klasse::]test_y": [<Median F1 | null>, <Median F2 | null>]}}
    `tests` traegt nur Tests, die in mindestens einem Fenster ueber der Grenze liegen.

Exit-Codes:
    0  Stand bzw. Zeitwerte geschrieben ("nicht gemessen" ist ein gueltiger Stand)
    2  Eingabe-/Werkzeugfehler (Ordner fehlt, gh scheitert, Ausgabe nicht schreibbar; bei
       --je-datei auch: kein auswertbarer Lauf, --holen dazu)
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable, Sequence

# Grenzwerte (Wert | Quelle | Konsequenz):
# - GRENZE_S 10 s Median je Test | Plan, Tabelle "Entscheid Grenze" (Bericht J 5.3: ueber 10 s
#   44 Tests in 21 Dateien) | ein Test darueber braucht die Marke `schwer`; rot wird nur die
#   fehlende Begruendung, nie die Dauer (testbau.md (e) "Kein Laufzeit-Tor").
GRENZE_S = 10.0
# - FENSTER_GROESSE 5 gruene Volllaeufe je Fenster | Plan (Bericht J: Median aus fuenf Laeufen
#   stabil im Rang) | zwei Fenster = 10 Laeufe; die Fenster folgen ohne gespeicherten Zustand.
FENSTER_GROESSE = 5
# - MINDEST_LAEUFE 10 auswertbare Laeufe | = 2 x FENSTER_GROESSE (Plan: "unter 10 auswertbaren
#   Laeufen nicht gemessen") | weniger: Stand "nicht gemessen", die Zeit-Pruefung blockiert nichts.
MINDEST_LAEUFE = 2 * FENSTER_GROESSE
# - STAND_HOECHSTALTER_TAGE 30 | = Aufbewahrung des Artefakts `schwer-stand` (Plan: "30 Tage
#   wie skip-stand", ks-tests-pc.yml "Skip-Stand sichern") | ein aelterer Stand gilt als
#   abgelaufen = "kein Messstand"; ohne den Riegel waere ein lokal gehaltener Stand ewig gueltig.
STAND_HOECHSTALTER_TAGE = 30
# - LAUF_SEITE 100 gruene Laeufe je Abfrage, eine Seite | GitHub-API-Hoechstwert per_page | bei
#   rund 20 gruenen Volllaeufen je Tag (Plan, jobs.tsv) reicht eine Seite fuer zehn auswertbare
#   Laeufe mehrfach; reichen sie doch nicht: Stand "nicht gemessen" mit Zahl, nie still.
LAUF_SEITE = 100
STAND_FORMAT = 1
WORKFLOW_DATEI = "ks-tests-pc.yml"
#: Artefakt, das nur ein gruener Volllauf der Stufe `voll` schreibt (ks-tests-pc.yml, Schritt
#: "Skip-Stand sichern": success() && stufe == 'voll' && stand == 'ja') — daran
#: wird "voll" erkannt. Seit GL-16 schreiben alle Wege den Stand; hosted Laeufe (Weg github)
#: fallen ueber `teile_aus_jobs` (Zaehler `gehostet`) weiter heraus.
VOLL_MARKE = "skip-stand"
#: Teile-Jobs heissen `ks-tests-teil <n>` (SYS-PCLAST-01 W2: 2 lokal, 5 github).
TEIL_NAME = re.compile(r"^ks-tests-teil\s+(\d+)$")

EX_OK = 0
EX_FEHLER = 2


class MessFehler(RuntimeError):
    """Eingabe oder Werkzeug nicht nutzbar — kein Stand geschrieben."""


# --------------------------------------------------------------------------- #
# JUnit lesen
# --------------------------------------------------------------------------- #

def test_kennung(classname: str, name: str) -> str | None:
    """`tests.test_x.TestK` + `test_y[a]` -> `tests/test_x.py::TestK::test_y[a]`.

    Modulpfad = Segmente von `classname` bis zur ersten Klasse mit Grossbuchstaben (dieselbe
    Regel wie die Zusammenfassung in ks-tests-pc.yml). Ohne Modulpfad: None (nicht zuordenbar).
    """
    teile = [t for t in (classname or "").split(".") if t]
    modul: list[str] = []
    rest: list[str] = []
    for i, seg in enumerate(teile):
        if seg[:1].isupper():
            rest = teile[i:]
            break
        modul.append(seg)
    if not modul or not name:
        return None
    return "::".join(["/".join(modul) + ".py", *rest, name])


def lies_junit(pfade: Iterable[Path]) -> dict[str, float]:
    """Dauer je Test aus den JUnit-Dateien EINES Laufs (Vereinigung). Unlesbar -> MessFehler."""
    zeiten: dict[str, float] = {}
    for pfad in pfade:
        try:
            wurzel = ET.parse(str(pfad)).getroot()  # noqa: S314 - JUnit-Dateien eines eigenen pytest-Messlaufs
        except (OSError, ET.ParseError) as exc:
            raise MessFehler("JUnit unlesbar: %s (%s)" % (pfad, exc)) from exc
        for fall in wurzel.iter("testcase"):
            if fall.find("skipped") is not None:
                continue
            kennung = test_kennung(fall.get("classname", ""), fall.get("name", ""))
            if kennung is None:
                continue
            try:
                zeiten[kennung] = float(fall.get("time", ""))
            except ValueError:
                continue
    return zeiten


# --------------------------------------------------------------------------- #
# Stand rechnen, schreiben, lesen
# --------------------------------------------------------------------------- #

def _median(werte: Sequence[float]) -> float | None:
    return round(statistics.median(werte), 3) if werte else None


def berechne_stand(laeufe: Sequence[tuple[str, dict[str, float]]], jetzt: datetime | None = None,
                   uebersprungen: int = 0, gehostet: int = 0) -> dict:
    """Stand aus auswertbaren Laeufen, NEUESTE ZUERST: [(lauf_nummer, {test: sekunden})].

    `gehostet` = gesichtete hosted Laeufe (Weg `github`), nicht gezaehlt; steht im Grund.
    """
    jetzt = jetzt or datetime.now(timezone.utc)
    stand = {"format": STAND_FORMAT, "erstellt": jetzt.isoformat(timespec="seconds"),
             "grenze_s": GRENZE_S, "fenster_groesse": FENSTER_GROESSE,
             "laeufe": [nr for nr, _z in laeufe[:MINDEST_LAEUFE]], "tests": {}}
    # Seit GL-16 tragen auch hosted Laeufe (Weg github) einen Skip-Stand; sie fallen ueber die
    # Jobs-Pruefung (`teile_aus_jobs`) heraus und stehen dann als `gehostet`. Ist die Zahl 0,
    # nicht "0 hosted Laeufe nicht gezaehlt" behaupten (irrefuehrend), sondern den Grund nennen.
    if gehostet:
        hosted = ("%s hosted Läufe nicht gezählt (Grenze %s s gilt für die eigenen Runner)"
                  % (gehostet, GRENZE_S))
    else:
        hosted = ("keine hosted Läufe gesichtet; hosted Läufe würden nicht gezählt (Grenze %s s "
                  "gilt für die eigenen Runner)" % GRENZE_S)
    if len(laeufe) < MINDEST_LAEUFE:
        stand["status"] = "nicht gemessen"
        stand["grund"] = ("%s auswertbare(r) gruene(r) Volllauf/-laeufe, noetig %s (%s ohne "
                          "auswertbares JUnit nicht gezaehlt); %s"
                          % (len(laeufe), MINDEST_LAEUFE, uebersprungen, hosted))
        return stand
    fenster = (laeufe[:FENSTER_GROESSE], laeufe[FENSTER_GROESSE:MINDEST_LAEUFE])
    alle = set()
    for _nr, zeiten in laeufe[:MINDEST_LAEUFE]:
        alle |= set(zeiten)
    for kennung in sorted(alle):
        medians = [_median([z[kennung] for _nr, z in f if kennung in z]) for f in fenster]
        if any(m is not None and m > GRENZE_S for m in medians):
            stand["tests"][kennung] = medians
    stand["status"] = "gemessen"
    stand["grund"] = ("Fenster 1 = Laeufe %s, Fenster 2 = Laeufe %s; %s"
                      % (", ".join(nr for nr, _z in fenster[0]),
                         ", ".join(nr for nr, _z in fenster[1]), hosted))
    return stand


def schreibe_stand(stand: dict, ziel: Path) -> None:
    ziel = Path(ziel)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(json.dumps(stand, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                    encoding="utf-8")


def lies_stand(pfad: Path | None, jetzt: datetime | None = None) -> tuple[dict | None, str]:
    """(Stand, Text) — Stand nur, wenn gemessen, lesbar und nicht abgelaufen; sonst (None, Grund).

    Systemgrenze: ein fehlender, unlesbarer, abgelaufener oder "nicht gemessener" Stand
    blockiert nie, er wird laut als "kein Messstand (<Grund>)" gemeldet (Beispiel 8).
    """
    if pfad is None:
        return None, "kein Messstand (keine Stand-Datei uebergeben)"
    pfad = Path(pfad)
    if not pfad.is_file():
        return None, "kein Messstand (Datei %s fehlt)" % pfad
    try:
        stand = json.loads(pfad.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError) as exc:
        return None, "kein Messstand (Datei %s unlesbar: %s)" % (pfad, exc)
    if not isinstance(stand, dict) or stand.get("format") != STAND_FORMAT \
            or not isinstance(stand.get("tests"), dict):
        return None, "kein Messstand (Datei %s hat nicht das Format %s)" % (pfad, STAND_FORMAT)
    if stand.get("status") != "gemessen":
        return None, "kein Messstand (Stand nicht gemessen: %s)" % stand.get("grund", "ohne Grund")
    try:
        erstellt = datetime.fromisoformat(str(stand.get("erstellt")))
    except ValueError:
        return None, "kein Messstand (Erstellzeit unlesbar: %r)" % stand.get("erstellt")
    if erstellt.tzinfo is None:
        erstellt = erstellt.replace(tzinfo=timezone.utc)
    jetzt = jetzt or datetime.now(timezone.utc)
    if jetzt - erstellt > timedelta(days=STAND_HOECHSTALTER_TAGE):
        return None, ("kein Messstand (Stand vom %s abgelaufen, gilt %s Tage)"
                      % (stand["erstellt"], STAND_HOECHSTALTER_TAGE))
    for kennung, werte in stand["tests"].items():
        if not (isinstance(kennung, str) and isinstance(werte, list) and len(werte) == 2
                and all(w is None or isinstance(w, (int, float)) for w in werte)):
            return None, "kein Messstand (Eintrag %r unlesbar)" % (kennung,)
    return stand, ("Messstand vom %s (%s Laeufe, %s Test(s) ueber %s s in mindestens einem Fenster)"
                   % (stand["erstellt"], len(stand.get("laeufe") or []), len(stand["tests"]),
                      GRENZE_S))


# --------------------------------------------------------------------------- #
# Eingabe: Ordner oder gh
# --------------------------------------------------------------------------- #

def laeufe_aus_ordner(ordner: Path) -> tuple[list[tuple[str, dict[str, float]]], int]:
    """Unterordner je Lauf (Name = Lauf-Nummer), neueste zuerst. Ohne/unlesbares JUnit: gezaehlt
    als uebersprungen, nicht als Lauf."""
    ordner = Path(ordner)
    if not ordner.is_dir():
        raise MessFehler("JUnit-Ordner fehlt: %s" % ordner)

    def schluessel(p: Path):
        return (0, int(p.name), "") if p.name.isdigit() else (1, 0, p.name)

    unter = sorted((p for p in ordner.iterdir() if p.is_dir()), key=schluessel, reverse=True)
    laeufe: list[tuple[str, dict[str, float]]] = []
    uebersprungen = 0
    for lauf in unter:
        xml = sorted(lauf.rglob("*.xml"))
        if not xml:
            uebersprungen += 1
            continue
        try:
            zeiten = lies_junit(xml)
        except MessFehler as exc:
            print("HINWEIS: Lauf %s nicht gezaehlt: %s" % (lauf.name, exc))
            uebersprungen += 1
            continue
        laeufe.append((lauf.name, zeiten))
    return laeufe, uebersprungen


def _gh(args: Sequence[str]) -> str:
    # Kein eigener Timeout | Kern "keine stillen Limits": der Messlauf liegt ausserhalb der
    # Merge-Schlange, ein haengendes gh belegt nur den Messlauf (Job ohne timeout-minutes wie
    # der Vorlauf von ks-tests-pc.yml) | ein Limit kaeme erst mit belegtem Schaden.
    res = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8",
                         errors="replace", stdin=subprocess.DEVNULL, check=False)
    if res.returncode != 0:
        raise MessFehler("gh %s gescheitert (Exit %s): %s"
                         % (" ".join(args[:2]), res.returncode, res.stderr.strip()))
    return res.stdout


def _als_objekt(daten) -> dict:
    if isinstance(daten, dict):
        return daten
    if isinstance(daten, str):
        try:
            daten = json.loads(daten)
        except ValueError as exc:
            raise MessFehler("Jobs-Antwort ist kein JSON: %s" % exc) from exc
    if not isinstance(daten, dict):
        raise MessFehler("Jobs-Antwort ist kein Objekt")
    return daten


def teile_aus_jobs(jobs_json) -> tuple[bool, int]:
    """(lokal, n) aus der Jobs-Antwort: Teile sind die Jobs `ks-tests-teil <n>`.

    `lokal` = alle Teile tragen das Eigen-Runner-Label in `labels`. Kein Teil: (False, 0) —
    ein Lauf ohne erkennbare Teile wird nicht als lokal gezaehlt (fail-safe: nicht laden).
    """
    daten = _als_objekt(jobs_json)
    jobs = daten.get("jobs")
    if not isinstance(jobs, list):
        raise MessFehler("Jobs-Antwort ohne Liste jobs")
    teile = [job for job in jobs if TEIL_NAME.match(str(job.get("name") or ""))]
    lokal = bool(teile) and all(
        "self-hosted" in [str(x) for x in (job.get("labels") or [])] for job in teile)
    return lokal, len(teile)


def hole_laeufe(repo: str, ziel: Path) -> tuple[int, int]:
    """Laedt die JUnit-Artefakte der neuesten gruenen Volllaeufe nach `ziel/<lauf>/` (bis zehn
    auswertbare). Rueckgabe: (Zahl der gesichteten Laeufe ohne alle JUnit-Teile, Zahl der
    gesichteten hosted Laeufe ohne Zaehlung und ohne Download)."""
    antwort = json.loads(_gh(["api", "repos/%s/actions/workflows/%s/runs?status=success&per_page=%s"
                              % (repo, WORKFLOW_DATEI, LAUF_SEITE)]))
    laeufe = sorted(antwort.get("workflow_runs") or [], key=lambda r: r.get("created_at", ""),
                    reverse=True)
    geholt = ohne = gehostet = 0
    for lauf in laeufe:
        if geholt >= MINDEST_LAEUFE:
            break
        nr = str(lauf["id"])
        artefakte = json.loads(_gh(["api", "repos/%s/actions/runs/%s/artifacts?per_page=100"
                                    % (repo, nr)])).get("artifacts") or []
        namen = {a.get("name") for a in artefakte if not a.get("expired")}
        if VOLL_MARKE not in namen:
            continue                      # kein gruener Volllauf der Stufe voll (Text, leicht); hosted Volllaeufe tragen die Marke (GL-16) und fallen unten an der Jobs-Pruefung heraus
        # SYS-PCLAST-01 W2 E6: nur Laeufe der eigenen Runner zaehlen (Grenze 10 s gilt fuer sie).
        jobs = _gh(["api", "repos/%s/actions/runs/%s/jobs?filter=latest&per_page=100" % (repo, nr)])
        lokal, n = teile_aus_jobs(jobs)
        if not lokal:
            gehostet += 1
            continue
        teile_namen = tuple("junit-teil-%d" % i for i in range(1, n + 1))
        if not all(name in namen for name in teile_namen):
            ohne += 1
            continue
        for name in teile_namen:
            _gh(["run", "download", nr, "--repo", repo, "--name", name,
                 "--dir", str(Path(ziel) / nr / name)])
        geholt += 1
    return ohne, gehostet


def dauern_je_datei(laeufe: Sequence[tuple[str, dict[str, float]]]) -> dict:
    """Zeitwerte je Testdatei aus dem neuesten auswertbaren Lauf (`--je-datei`, Ticket #5658).

    `laeufe` wie aus `laeufe_aus_ordner` (neueste zuerst). Form wie `scripts/testdauer_je_datei.json`,
    Leser: `ci_teststufe.lies_dauern`. Ohne Lauf mit Testfaellen oder mit nan/inf/negativer Zeit:
    MessFehler.
    """
    nr, zeiten = next(((nr, z) for nr, z in laeufe if z), (None, None))
    if nr is None:
        raise MessFehler("kein auswertbarer Lauf fuer --je-datei")
    summen: dict[str, float] = {}
    for kennung, sekunden in zeiten.items():
        if not math.isfinite(sekunden) or sekunden < 0:
            raise MessFehler("unbrauchbare Zeit %s bei %s (Lauf %s)" % (sekunden, kennung, nr))
        datei = kennung.split("::", 1)[0]
        summen[datei] = summen.get(datei, 0.0) + sekunden
    quelle = {"was": "Summe der testcase-Zeiten (JUnit) je Testdatei, ein Lauf; Worker-Sekunden",
              "laeufe": [nr], "abgerufen": datetime.now(timezone.utc).date().isoformat(),
              "erzeugt_von": "schwer_messung.py --je-datei"}
    return {"quelle": quelle, "sekunden": {d: round(s, 1) for d, s in summen.items()}}


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Messstand fuer `testgate_klassen.py schwer` aus "
                                     "JUnit gruener Volllaeufe (W-TESTBAU-KRITERIUM-1).")
    quelle = parser.add_mutually_exclusive_group(required=True)
    quelle.add_argument("--junit-ordner", help="je Lauf ein Unterordner (Name = Lauf-Nummer)")
    quelle.add_argument("--holen", action="store_true", help="Laeufe per gh holen (Workflow)")
    parser.add_argument("--gh-repo", default=os.environ.get("GH_REPO", ""),
                        help="owner/name fuer --holen (Vorgabe: GH_REPO)")
    parser.add_argument("--je-datei", action="store_true",
                        help="statt Stand: Sekunden je Testdatei (nur mit --junit-ordner)")
    parser.add_argument("--ausgabe", required=True, help="Ziel der Stand- bzw. Zeitwert-Datei (JSON)")
    args = parser.parse_args(argv)
    try:
        if args.je_datei:
            if args.holen:
                raise MessFehler("--je-datei geht nur mit --junit-ordner, nicht mit --holen")
            daten = dauern_je_datei(laeufe_aus_ordner(Path(args.junit_ordner))[0])
            schreibe_stand(daten, Path(args.ausgabe))
            print("schwer_messung: %s Testdatei(en) aus Lauf %s -> %s"
                  % (len(daten["sekunden"]), daten["quelle"]["laeufe"][0], args.ausgabe))
            return EX_OK
        if args.holen:
            if not args.gh_repo:
                raise MessFehler("--holen braucht --gh-repo oder GH_REPO")
            with tempfile.TemporaryDirectory(prefix="schwer-messung-") as td:
                ohne, gehostet = hole_laeufe(args.gh_repo, Path(td))
                laeufe, kaputt = laeufe_aus_ordner(Path(td))
                stand = berechne_stand(laeufe, uebersprungen=ohne + kaputt, gehostet=gehostet)
        else:
            laeufe, kaputt = laeufe_aus_ordner(Path(args.junit_ordner))
            stand = berechne_stand(laeufe, uebersprungen=kaputt)
        schreibe_stand(stand, Path(args.ausgabe))
    except (MessFehler, OSError, ValueError, KeyError) as exc:
        sys.stderr.write("ABBRUCH: %s\n" % exc)
        return EX_FEHLER
    print("schwer_messung: Stand %s — %s; %s Test(s) ueber %s s in mindestens einem Fenster -> %s"
          % (stand["status"], stand["grund"], len(stand["tests"]), GRENZE_S, args.ausgabe))
    return EX_OK


if __name__ == "__main__":
    sys.exit(main())
