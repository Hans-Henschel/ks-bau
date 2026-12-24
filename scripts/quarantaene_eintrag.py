#!/usr/bin/env python3
"""Befristete Quarantaene-Zeile fuer einen fremden roten Test (SYS-WACKLER-01 W7, #2670).

`eintragen` haengt genau eine Test-Zeile an scripts/testgate_ausnahmen.txt an (kein Commit). Es prueft vorher
selbst zwei Bedingungen und verweigert sonst mit Grund: (S1a) die Aenderung des Zweigs beruehrt den Test nicht
(Testdatei, Namens-Zuordnung, Import-Huelle, Gemeinsam-Dateien, fail-closed-Grenze fuer Prozess-Aufrufe und
Datei-Zugriffe) und (S1b) der Test ist auf dem aktuellen `origin/main` gruen (ein Einzeltest im Wegwerf-Klon).
Die Automatik beim Landen gibt es nicht mehr; der fruehere Automatik-Code liegt in
`wackler_w7_automatik` im Skript-Archiv.

Aufruf:
  python scripts/quarantaene_eintrag.py eintragen --kennung <pfad::test> --grund <text> --lauf 20 --lauf 21
Exit: 0 eingetragen, 3 schon aktiv (nichts geschrieben), 2 verweigert (nichts geschrieben).
"""
import argparse
import ast
import datetime
import fnmatch
import importlib.metadata
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
import uuid
import warnings
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import testgate_klassen as tk
from start_hilfe import verborgen_kwargs

# --- Pipeline-Werte (Wert · Quelle · Konsequenz) ---------------------------------------------------------
# Zustaendiger und Meldeziel fest #4565 (seit #4993; vorher #2670), nie das gerade landende Ticket. Quelle: Plan W7.
TICKET = 4565
ZUSTAENDIG = "Ticket-Sitzung #%d" % TICKET
# Frist heute plus 7 Tage. Quelle: Plan W7. Folge: danach zaehlt der Test wieder voll.
FRIST_TAGE = 7
# Import-Huelle hoechstens 10 Ebenen. Quelle: Plan W7. Folge: erreicht = gilt als beruehrt.
MAX_EBENEN = 10
# Prozess-Aufrufe und Datei-Zugriffe in der Testdatei (fail-closed). Quelle: Plan W7.
MARKER = ("subprocess", "os.system", "runpy", "importlib", "__import__", "spec_from_file_location", "open(",
          "read_text", "read_bytes")
# Gemeinsam-Dateien, die auf alle Tests wirken. Quelle: Plan W7.
GEMEINSAM = ("tests/conftest.py", "tests/_*.py", "pytest.ini", "requirements*.txt", ".github/workflows/*",
             "scripts/testgate_*.py", "scripts/ci_*.py")
WIEDER_REIN = "die Ursache repariert ist"
NICHT_ENTSCHEIDBAR = "Zuordnung nicht entscheidbar: Prozess-Aufruf oder Datei-Zugriff in der Testdatei"
# Wegwerf-Klon je Pruefung, relativ zum Arbeitsordner. Quelle: Plan W7 (eigene, nie versionierte Wegwerf-Datei,
# kein `git worktree`). Folge: nach dem Lauf entfernt, auch nach Fehler.
MAIN_LAUF_BASIS = "_runtime/t%d/main_lauf" % TICKET
# Lebenszeichen statt Stoppuhr: Abbruch erst, wenn der pytest-Prozess laenger als dieser Wert KEINE Ausgabe mehr
# liefert und noch laeuft. Quelle: Regel „Lebenszeichen vor Stoppuhr“; Wert wie der Kind-Schutz der W7-Tests
# (`tests/test_wackler_w7a_beispiele.py`, `timeout=120`). Folge: ein haengender Lauf endet als
# „main-Lauf nicht möglich“ (Handweg); ein stiller Test ueber 120 s waere eine Fehlweigerung.
MAIN_LAUF_LEBENSZEICHEN_SECONDS = 120
# Ueberwachungs-Takt der Lebenszeichen-Schleife in Sekunden. Quelle: eigener Wert; die Ausgabe kommt zeilenweise
# und ein Takt unter 0,1 s genuegt, damit der Abbruch nach weniger als einem Zehntel der Grenze greift. Folge:
# haeufigere `poll()`-Aufrufe, aber nie ein Warten ohne Takt.
MAIN_LAUF_TAKT_SECONDS = 0.05
# Wartezeit je Lesefaden nach dem Prozessende, damit stdout/stderr vollstaendig gelesen sind. Quelle: eigener Wert;
# nach dem Prozessende steht nur noch der Restpuffer aus. Folge: laeuft ein Faden danach noch, gilt das Ergebnis
# als nicht lesbar (fail-closed) und die Auswertung beginnt nie mit halb gelesener Ausgabe.
MAIN_LAUF_FADEN_WARTE_SECONDS = 5.0
# Groesse je Lesestueck der Lebenszeichen-Ueberwachung in Bytes. Quelle: eigener Wert; die Pipe liefert Bloecke,
# 4096 Byte entspricht der ueblichen Puffergroesse und vermeidet Zeichen-fuer-Zeichen-Lesen. Folge: jedes
# tatsaechlich eintreffende Stueck setzt die Lebenszeichen-Uhr zurueck, auch ohne Zeilenumbruch.
MAIN_LAUF_LESE_BLOCK_BYTES = 4096
# Wartezeit nach `kill()` auf das Prozessende. Quelle: eigener Wert; `kill()` beendet den Prozess sofort, `wait()`
# holt danach den Rueckgabewert ab. Folge: kommt danach kein Rueckgabewert, gilt „main-Lauf nicht möglich“
# (fail-closed, der Klon wird trotzdem entfernt), kein Absturz in der Auswertung.
MAIN_LAUF_KILL_WARTE_SECONDS = 5.0
# Zeitgrenze fuer die Git-Aufrufe des main-Laufs (fetch, clone, checkout) in Sekunden. Quelle: Plan W7 (gemessen
# 2026-12-01: fetch 1,3 s, clone 0,3 s, checkout 8,2 s); 300 s ist die >30-fache Messzeit. Folge: ein haengender
# git-Aufruf endet als „main-Lauf nicht möglich“ (Handweg), kein unbegrenztes Warten, kein falsches Urteil.
GIT_ZEITGRENZE_SECONDS = 300
# W8: hoechstens zwei main-Laeufe, genau eine vollstaendige nodeid, null Reruns/Worker.
# Quelle: Bauplan W8 Bauteil 1/Werte-Tabelle; Folge: nur regulaeres Rot erlaubt Lauf zwei.
# Belege vollstaendig und ohne Umgebungs-Dump ausserhalb der Klone. Quelle: W8 Bauteil 2;
# Folge: Rohdateien bleiben nach dem Aufraeumen fuer die anschliessende Meldung erhalten.
NEUSTART_BELEGE = "_runtime/t%d/neustart_belege" % TICKET

# Lokaler Diagnose-Plugin, keine Wiederholung: prueft die wirksame Konfiguration und
# Sammlung vor dem ersten Testkoerper sowie alle drei echten Testphasen (W8 Bauteil 1).
NEUSTART_PLUGIN = '''import json
from pathlib import Path
import pytest

KENNUNG = {kennung!r}
ERGEBNIS = {ergebnis!r}
berichte = []

@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    for name in ("numprocesses", "dist", "looponfail", "reruns", "force_reruns",
                 "count", "flake_runs", "runxfail"):
        wert = config.getoption(name, default=None)
        if name == "count" and wert == 1:
            continue
        if wert not in (None, False, 0, "no"):
            raise pytest.UsageError("W8: Wiederholung/Worker/runxfail unzulaessig: " + name)

@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_collection_modifyitems(config, items):
    pytest_configure(config)
    if [item.nodeid for item in items] != [KENNUNG]:
        raise pytest.UsageError("W8: genau eine exakte gesammelte Kennung erforderlich")
    if any(item.get_closest_marker(name) is not None
           for item in items for name in ("flaky", "repeat")):
        raise pytest.UsageError("W8: Wiederholungs-Marker unzulaessig")
    yield
    if [item.nodeid for item in items] != [KENNUNG]:
        raise pytest.UsageError("W8: Sammlung veraendert, keine exakte Kennung")

def pytest_runtest_logreport(report):
    berichte.append([report.nodeid, report.when, report.outcome, hasattr(report, "wasxfail")])

def pytest_sessionfinish(session, exitstatus):
    Path(ERGEBNIS).write_text(json.dumps(berichte), encoding="utf-8")
'''


def heute():
    """Datum des Rechners; einzige Datumsquelle (wie die Frist-Pruefung in tests/conftest.py)."""
    return datetime.date.today()


def frist():
    return heute() + datetime.timedelta(days=FRIST_TAGE)


def _git(ordner, *args, env=None):
    # `core.longpaths=true`: Windows-Grenze 260 Zeichen; der Klon liegt unter `_runtime/…` und das Repo hat
    # laengere Pfade (sonst „unable to checkout working tree“). Folge: der Klon entsteht; kein Fehlschlag.
    # Eine benannte Zeitgrenze (A7) haelt auch fetch/clone/checkout des main-Laufs an; ein Abbruch kommt als
    # CompletedProcess mit Returncode 124 zurueck, damit jeder Aufrufer ihn wie einen Fehler behandelt.
    try:
        return subprocess.run(["git", "-c", "core.quotePath=false", "-c", "core.longpaths=true", *args],
                              cwd=str(ordner), capture_output=True, text=True, encoding="utf-8",
                              errors="replace", stdin=subprocess.DEVNULL, timeout=GIT_ZEITGRENZE_SECONDS,
                              env=env, **verborgen_kwargs())
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "",
                                           "git %s nach %d s abgebrochen"
                                           % (args[0] if args else "?", GIT_ZEITGRENZE_SECONDS))


# --- eintragen ---------------------------------------------------------------------------------------------
def _kennung_fehler(kennung):
    """Grund, warum die Kennung nie in die Liste darf, oder ""."""
    if "|" in kennung:
        return "Kennung unzulässig (enthält |)"
    if "\n" in kennung or "\r" in kennung:
        return "Kennung unzulässig (enthält einen Zeilenumbruch)"
    datei, trenner, test = kennung.partition("::")
    if not trenner or not datei or not test:
        return "Kennung unzulässig (ohne `pfad::testname`)"
    return ""


def _in_head(ordner, datei):
    return _git(ordner, "cat-file", "-e", "HEAD:%s" % datei).returncode == 0


def eintragen(ordner, kennung, grund, laeufe, neustart=False):
    """Haengt genau eine Test-Zeile an; Bestandszeilen bleiben Byte fuer Byte. Rueckgabe (Exit, Text)."""
    ordner = Path(ordner).resolve()
    # W8 Bauteil 1: Eingabe vor S1a, Sammlung und jedem Prozessstart eingrenzen.
    if neustart and (not isinstance(kennung, str) or re.fullmatch(
            r"[^:\s\[\]\\]+\.py::(?:[^\W\d]\w*::)*[^\W\d]\w*(?:\[[^\r\n]*\])?", kennung) is None):
        return tk.EX_BEFUND, "genau eine vollständige Kennung erforderlich - nichts geschrieben"
    fehler = _kennung_fehler(kennung)
    if fehler:
        return tk.EX_BEFUND, "%s: %s - nichts geschrieben" % (kennung, fehler)
    if not grund.strip() or any(z in grund for z in "|\r\n"):
        return tk.EX_BEFUND, ("%s: Grund unzulässig (leer, mit | oder Zeilenumbruch) - nichts geschrieben"
                              % kennung)
    if not _in_head(ordner, kennung.partition("::")[0]):
        return tk.EX_BEFUND, "%s: Testdatei fehlt in HEAD - nichts geschrieben" % kennung
    datum = frist()
    pfad = ordner / tk.AUSNAHMEN_REL
    try:
        alt = pfad.read_bytes() if pfad.is_file() else b""
        alt_text = alt.decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return tk.EX_BEFUND, "%s: Liste unlesbar (%s) - nichts geschrieben" % (kennung, exc)
    vorher = tk._parse_ausnahmen(alt_text)
    if kennung in vorher.tests:
        bis = vorher.tests[kennung].bis
        if bis >= heute():
            return 3, "%s: schon aktiv, schon in Quarantäne bis %s - nichts geschrieben" % (kennung, bis)
        return tk.EX_BEFUND, ("%s: Quarantäne abgelaufen, kein automatisches Verlängern (bis %s) - nichts "
                              "geschrieben" % (kennung, bis))
    # (S1a) zuerst und billig: beruehrt der Zweig den Test?
    # Ausgangsstand VOR S1a binden (Audit-Nachbesserung: kein neuer Ausgangsstand
    # nach der Beruehrt-Pruefung). W7 braucht diese zusaetzliche Aufnahme nicht.
    pruefstand = None
    if neustart:
        try:
            pruefstand = {"stand": _stand(ordner)}
        except (OSError, ValueError) as exc:
            return tk.EX_BEFUND, "%s: Stand nicht prüfbar (%s) - nichts geschrieben" % (kennung, exc)
    beruehrt_grund = _beruehrt_grund(ordner, kennung)
    if beruehrt_grund:
        return tk.EX_BEFUND, "%s: vom PR berührt: %s - nichts geschrieben" % (kennung, beruehrt_grund)
    # (S1b) erst danach der teure Lauf auf origin/main.
    if neustart:
        try:
            urteil, text = _neustart_pruefung(ordner, kennung, laeufe, alt, pruefstand)
        except (OSError, UnicodeError, ValueError) as exc:
            return tk.EX_BEFUND, "%s: main-Lauf nicht möglich: %s - nichts geschrieben" % (kennung, exc)
    else:
        urteil, text = main_lauf(ordner, kennung)
    if urteil != "gruen":
        kopf = "auf main nicht grün" if urteil == "nicht gruen" else "main-Lauf nicht möglich"
        return tk.EX_BEFUND, "%s: %s: %s - nichts geschrieben" % (kennung, kopf, text)
    ende = "\r\n" if b"\r\n" in alt else "\n"
    eintragsgrund = "%s (Läufe %s)" % (grund.strip(), ", ".join(str(x) for x in laeufe))
    if neustart:
        # Fuenf Spalten beibehalten, Fundorte BEIDER Proben in der Grund-Spalte.
        eintragsgrund += "; " + text
    zeile = " | ".join((kennung, eintragsgrund,
                        WIEDER_REIN, ZUSTAENDIG, "%s %s" % (tk.QUARANTAENE_DATUM_PRAEFIX, datum)))
    anhang = ("" if not alt or alt.endswith(b"\n") else ende) + zeile + ende
    # Derselbe Parser wie der Listen-Waechter: genau eine neue gueltige Test-Zeile, kein neuer Defekt.
    neu = tk._parse_ausnahmen(alt_text + anhang)
    eintrag = neu.tests.get(kennung)
    if (eintrag is None or eintrag.bis != datum or eintrag.zustaendig != ZUSTAENDIG
            or len(neu.tests) != len(vorher.tests) + 1 or neu.defekt != vorher.defekt
            or neu.gueltig != vorher.gueltig):
        return tk.EX_BEFUND, ("%s: der Listen-Parser liest die Zeile nicht als genau diese Test-Zeile - nichts "
                              "geschrieben" % kennung)
    try:
        # Auch W7 nimmt dieselbe Sperre: sonst koennte dessen Append waehrend
        # des W8-Ersatzes verloren gehen. Zeilenformat und Testurteil bleiben W7.
        pruefen = (lambda: _neustart_stand_pruefen(ordner, pruefstand)) if neustart else None
        _liste_anhaengen(pfad, alt, anhang.encode("utf-8"), pruefen=pruefen)
    except (OSError, ValueError) as exc:
        return tk.EX_BEFUND, "%s: Liste nicht schreibbar (%s) - nichts geschrieben; %s" % (kennung, exc, text)
    if neustart:
        return tk.EX_SAUBER, "%s: eingetragen bis %s, zuständig %s; %s" % (kennung, datum, ZUSTAENDIG, text)
    return tk.EX_SAUBER, "%s: eingetragen bis %s, zuständig %s" % (kennung, datum, ZUSTAENDIG)


def _atomar_bytes(pfad, inhalt):
    """Erst vollstaendig schreiben, dann im selben Verzeichnis atomar veroeffentlichen."""
    temp = pfad.with_name(pfad.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with open(temp, "xb") as handle:
            handle.write(inhalt)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, pfad)
    finally:
        if temp.exists():
            temp.unlink()  # eigene, nie versionierte Wegwerf-Datei


def _liste_anhaengen(pfad, alt, anhang, pruefen=None):
    """W7/W8: Vergleich und atomarer Ersatz unter derselben bleibenden Seitendatei-Sperre."""
    # 1 Sperrbyte, 0 Wiederholungen/Wartefrist. Quelle: Audit Runde 1 Einwand 3;
    # Folge: konkurrierender Schreiber verweigert sofort, kein Doppel/Verlaengern.
    with open(pfad.with_name(pfad.name + ".neustart.lock"), "a+b") as sperre:
        if os.name == "nt":
            import msvcrt
            if os.fstat(sperre.fileno()).st_size == 0:
                sperre.write(b"\0")
                sperre.flush()
            sperre.seek(0)
            msvcrt.locking(sperre.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(sperre.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            aktuell = pfad.read_bytes() if pfad.is_file() else b""
            if aktuell != alt:
                raise OSError("Liste seit Prüfung geändert")
            if pruefen is not None:
                pruefen()
            _atomar_bytes(pfad, alt + anhang)
        finally:
            if os.name == "nt":
                sperre.seek(0)
                msvcrt.locking(sperre.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(sperre.fileno(), fcntl.LOCK_UN)


def _stand(ordner):
    """Sitzungs-HEAD, Index und verfolgter Arbeitsbaum; main wird erst nach fetch separat gebunden."""
    teile = []
    for args in (("rev-parse", "HEAD"), ("ls-files", "--stage"),
                 ("diff", "--binary", "HEAD", "--")):
        if args[0] == "diff":
            import git_lesen
            try:
                with git_lesen.mit_index_kopie(ordner) as env:
                    res = _git(ordner, *args, env=env)
            except git_lesen.IndexKopieFehler as exc:
                raise ValueError("Stand nicht lesbar: %s" % exc) from exc
        else:
            res = _git(ordner, *args)
        if res.returncode:
            raise ValueError("Stand nicht lesbar: %s" % res.stderr.strip())
        teile.append(res.stdout)
    return teile


def _pakete():
    return sorted((d.metadata["Name"], d.version) for d in importlib.metadata.distributions())


def _neustart_stand_pruefen(ordner, pruefstand):
    """Vor Teststart und vor Schreiben denselben bereits S1a-geprueften Stand verlangen."""
    if _stand(ordner) != pruefstand["stand"]:
        raise ValueError("Sitzungs-HEAD oder verfolgter Stand seit Prüfung geändert")
    if "main" in pruefstand:
        aktuell = _git(ordner, "rev-parse", "origin/main", "origin/main^{tree}")
        if aktuell.returncode or aktuell.stdout.splitlines() != pruefstand["main"]:
            raise ValueError("main-Stand seit Lauf geändert oder nicht lesbar")


def _neustart_pruefung(ordner, kennung, laeufe, alt, pruefstand):
    """W8: ein main-Lauf, ausschliesslich nach regulaerem Rot genau ein zweiter."""
    _neustart_stand_pruefen(ordner, pruefstand)
    stand = pruefstand["stand"]
    umgebung, pakete = dict(os.environ), _pakete()
    beleg = ordner / NEUSTART_BELEGE / uuid.uuid4().hex
    beleg.mkdir(parents=True)
    daten = {"repo": str(ordner), "kennung": kennung, "herkunft_ungeprueft": laeufe,
             "interpreter": sys.executable, "pakete": pakete, "laeufe": []}
    protokoll = beleg / "beleg.json"
    # Quelle: Audit Runde 1 Einwand 2. Vor Rohbelegen ist die Akte ausdruecklich
    # unvollstaendig; Schreib-/Auswertungsfehler koennen sie nie gueltig machen.
    daten["vollstaendig"] = False
    _atomar_bytes(protokoll, json.dumps(daten, ensure_ascii=False, indent=2).encode("utf-8"))

    def pruefen(nummer):
        _neustart_stand_pruefen(ordner, pruefstand)
        lauf = {"beleg": str(beleg / ("lauf%d" % nummer))}
        if nummer == 2:
            lauf["erwarteter_main"] = daten["laeufe"][0]["main"]
        daten["laeufe"].append(lauf)
        urteil, text = main_lauf(ordner, kennung, neustart=lauf)
        lauf.update(urteil=urteil, grund=text)
        if _stand(ordner) != stand:
            return "nicht moeglich", "Sitzungs-HEAD oder verfolgter Stand seit Prüfung geändert"
        if "main" in lauf:
            pruefstand["main"] = lauf["main"]
            aktuell = _git(ordner, "rev-parse", "origin/main", "origin/main^{tree}")
            if aktuell.returncode or aktuell.stdout.splitlines() != lauf["main"]:
                return "nicht moeglich", "main-Stand seit Lauf geändert oder nicht lesbar"
        if dict(os.environ) != umgebung or _pakete() != pakete:
            return "nicht moeglich", "Umgebung oder Paketbestand seit Prüfung geändert"
        if ((ordner / tk.AUSNAHMEN_REL).read_bytes() if (ordner / tk.AUSNAHMEN_REL).is_file() else b"") != alt:
            return "nicht moeglich", "Liste seit Prüfung geändert"
        return urteil, text

    def auswerten():
        erstes, text = pruefen(1)
        if erstes == "gruen":
            return "gruen", "auf main grün"
        if erstes != "rot":
            return "nicht moeglich", text
        zweites, text = pruefen(2)
        if zweites == "gruen":
            return "gruen", "wackelt (rot/grün auf gleichem main-Stand)"
        if zweites == "rot":
            text = "unentschieden (zweimal regulär rot, kein dritter Lauf)"
        return "nicht moeglich", text

    urteil, text = auswerten()
    daten.update(urteil=urteil, grund=text)
    # Erst nach Auswertung und vollstaendig gesicherten Rohdateien aller Proben
    # darf die Akte als vollstaendig erscheinen. Fehlversuche bleiben markiert.
    daten["vollstaendig"] = all(
        lauf.get("urteil") in ("rot", "gruen") and "phasen" in lauf
        and all(Path(lauf["beleg"] + suffix).is_file() for suffix in (".txt", ".xml"))
        for lauf in daten["laeufe"])
    _atomar_bytes(protokoll, json.dumps(daten, ensure_ascii=False, indent=2).encode("utf-8"))
    # Relative Pfade sind im Listen-Grund unabhaengig vom Arbeitsordner-Namen
    # und koennen keine Spaltentrenner aus einem aeusseren Ordner einschleppen.
    orte = [str(Path(lauf["beleg"]).relative_to(ordner).as_posix()) + suffix
            for lauf in daten["laeufe"] for suffix in (".txt", ".xml")]
    return urteil, "%s; Belege %s; Akte %s" % (
        text, ", ".join(orte), protokoll.relative_to(ordner).as_posix())


# --- "nicht beruehrt" (S1a) --------------------------------------------------------------------------------
def _modul_namen(knoten):
    """(level, [gepunktete Namen]) eines Import-Knotens, samt aller Paket-Praefixe und Untermodule."""
    if isinstance(knoten, ast.Import):
        level, namen = 0, [a.name for a in knoten.names]
    else:
        level, modul = knoten.level, knoten.module or ""
        namen = [modul] if modul else []
        namen += [(modul + "." if modul else "") + a.name for a in knoten.names if a.name != "*"]
    alle = []
    for name in namen:
        teile = name.split(".")
        alle += [".".join(teile[:i]) for i in range(1, len(teile) + 1)]
    return level, list(dict.fromkeys(alle))


def _import_huelle(ordner, datei, verfolgt):
    """Alle Repo-Module, die `datei` statisch importiert, transitiv bis zum Fixpunkt.

    Rueckgabe {"pfade", "suffixe", "tiefe", "problem"}: `pfade` enthaelt auch moegliche, nicht (mehr) vorhandene
    Orte (ein geloeschtes Modul trifft so ebenfalls); `suffixe` gilt Namen ausserhalb der Standard-Suchorte, die
    nirgends liegen; `problem` ist gesetzt, wenn die Huelle nicht sicher bestimmbar ist."""
    pfade, suffixe, gesehen, problem = set(), set(), {datei}, None
    welle, tiefe = [datei], 0
    while welle:
        naechste = []
        for rel in welle:
            try:
                quelle = (ordner / rel).read_bytes().decode("utf-8-sig")
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    baum = ast.parse(quelle)
            except (OSError, UnicodeError, SyntaxError, ValueError, RecursionError) as exc:
                problem = problem or "%s nicht lesbar (%s)" % (rel, type(exc).__name__)
                continue
            eltern = rel.split("/")[:-1]
            for knoten in ast.walk(baum):
                if not isinstance(knoten, (ast.Import, ast.ImportFrom)):
                    continue
                level, namen = _modul_namen(knoten)
                if level:
                    basis = eltern[:len(eltern) - (level - 1)]
                    orte = ["/".join(basis)]
                    namen = namen + [""]
                else:
                    orte = ["/".join(eltern), "scripts", "tests", ""]
                for name in namen:
                    teil = name.replace(".", "/")
                    enden = (teil + ".py", teil + "/__init__.py") if teil else ("__init__.py",)
                    kandidaten = ["/".join(x for x in (ort, e) if x) for ort in orte for e in enden]
                    treffer = [k for k in kandidaten if k in verfolgt]
                    pfade.update(kandidaten)
                    if not treffer and not level and name.split(".")[0] not in sys.stdlib_module_names:
                        # Module, die ein Test ueber eigene sys.path-Eintraege findet (z. B. scripts/hooks/).
                        treffer = [f for f in verfolgt if any(f.endswith("/" + e) for e in enden)]
                        pfade.update(treffer)
                        suffixe.update("/" + e for e in enden)
                    for k in treffer:
                        if k not in gesehen:
                            gesehen.add(k)
                            naechste.append(k)
        if naechste:
            tiefe += 1
            if tiefe >= MAX_EBENEN:
                problem = problem or "%d Ebenen erreicht" % MAX_EBENEN
                pfade.update(naechste)
                break
        welle = naechste
    pfade.discard(datei)
    return {"pfade": pfade, "suffixe": tuple(sorted(suffixe)), "tiefe": tiefe, "problem": problem}


def _ist_gemeinsam(pfad):
    return any(fnmatch.fnmatchcase(pfad.rsplit("/", 1)[-1] if m.startswith("requirements") else pfad, m)
               for m in GEMEINSAM)


def _namens_treffer(datei, geaendert):
    """Die Abbildung von `testgate_klassen.diff_auswahl` auf eine beliebige Dateiliste (die Funktion selbst kann nur
    gegen HEAD vergleichen): `tests/test_<stamm>*` zu `scripts/<stamm>.py`, Kern-Test zu AGENTS.md."""
    return [p for p in geaendert
            if (p.startswith("scripts/") and p.endswith(".py") and datei.startswith("tests/test_%s" % Path(p).stem))
            or (p == "AGENTS.md" and datei == tk.KERNTEST)]


def _beruehrt(ordner, datei, geaendert, auswahl, huelle):
    """Grund, warum `geaendert` die Testdatei beruehrt, oder "" (Vereinigung aus Testdatei, Gemeinsam-Dateien,
    Namens-Zuordnung, Import-Huelle und der fail-closed-Grenze fuer Prozess-Aufrufe und Datei-Zugriffe)."""
    if datei in geaendert:
        return "vom PR berührt (Testdatei geändert): %s" % datei
    gemeinsam = [p for p in geaendert if _ist_gemeinsam(p)]
    if gemeinsam:
        return "vom PR berührt: Gemeinsam-Datei geändert: %s" % ", ".join(gemeinsam)
    namen = _namens_treffer(datei, geaendert)
    if namen:
        return "vom PR berührt (Namens-Zuordnung): %s" % ", ".join(namen)
    if datei in auswahl:
        return "vom PR berührt (Namens-Zuordnung): diff_auswahl wählt %s" % datei
    # Eine unlesbare Huelle ist nicht entscheidbar - fail-closed, also beruehrt.
    if huelle["problem"]:
        return "nicht entscheidbar, Import-Hülle: %s" % huelle["problem"]
    module = [p for p in geaendert if p in huelle["pfade"]
              or (huelle["suffixe"] and p.endswith(huelle["suffixe"]))]
    if module:
        return "vom PR berührt: Modul der Import-Hülle geändert: %s" % ", ".join(module)
    try:
        quelle = (ordner / datei).read_bytes().decode("utf-8-sig")
    except (OSError, UnicodeError) as exc:
        return "nicht entscheidbar, Testdatei %s nicht lesbar (%s)" % (datei, type(exc).__name__)
    if geaendert and any(m in quelle for m in MARKER):
        mehr = " und %d weitere" % (len(geaendert) - 5) if len(geaendert) > 5 else ""
        return "%s (%s%s)" % (NICHT_ENTSCHEIDBAR, ", ".join(geaendert[:5]), mehr)
    return ""


def _dateiliste(ordner, *bereich):
    """(geaenderte Pfade ohne Umbenennungs-Erkennung, "") oder (None, Grund)."""
    res = _git(ordner, "diff", "--name-only", "--no-renames", *bereich)
    if res.returncode:
        return None, "Diff gegen origin/main nicht lesbar: %s" % res.stderr.strip()
    return res.stdout.splitlines(), ""


def _beruehrt_grund(ordner, kennung):
    """Grund, warum die Aenderung des Zweigs den Test beruehrt, oder "" (fail-closed)."""
    datei = kennung.partition("::")[0]
    try:
        auswahl = set(tk.diff_auswahl(ordner, "origin/main"))
    except (tk.ListenFehler, OSError, UnicodeError) as exc:
        return "Änderung nicht lesbar (Diff gegen origin/main): %s" % exc
    geaendert, fehler = _dateiliste(ordner, "origin/main...HEAD")
    if geaendert is None:
        return fehler
    if not geaendert:
        return ""
    dateien = _git(ordner, "ls-files", "--", "*.py")
    if dateien.returncode:
        return "Änderung nicht lesbar (Repository-Liste): %s" % dateien.stderr.strip()
    huelle = _import_huelle(ordner, datei, set(dateien.stdout.splitlines()))
    return _beruehrt(ordner, datei, geaendert, auswahl, huelle)


# --- "auf main gruen" (S1b) --------------------------------------------------------------------------------
def _rmtree_lesbar(func, pfad, exc_info):
    """Windows: schreibgeschuetzte Git-Dateien vor dem Entfernen freigeben; eine Ausnahme des zweiten Versuchs
    wird nicht verschluckt, sondern an `shutil.rmtree` zurueckgereicht (dort laut)."""
    try:
        os.chmod(pfad, stat.S_IWRITE)
        func(pfad)
    except OSError as exc:
        raise exc


def _entfernen(pfad):
    """Wegwerf-Ordner wirklich entfernen; Rueckgabe "" bei Erfolg, sonst ein lauter Fehlertext mit Pfad."""
    pfad = Path(pfad)
    if not pfad.exists():
        return ""
    try:
        shutil.rmtree(pfad, onerror=_rmtree_lesbar)
    except Exception as exc:  # noqa: BLE001 - Aufraeumen darf nie still als Erfolg durchgehen
        return "Wegwerf-Klon nicht entfernbar (%s): %s" % (pfad, exc)
    try:
        noch_da = pfad.exists()
    except OSError as exc:
        return "Wegwerf-Klon nicht pruefbar (%s): %s" % (pfad, exc)
    if noch_da:
        return "Wegwerf-Klon bleibt liegen: %s" % pfad
    return ""


def _roh_strom(strom):
    """Byte-Strom hinter einem Text-Wrapper, damit die Lebenszeichen-Messung einzelne Stuecke sieht."""
    return getattr(strom, "buffer", strom)


def _stueck_lesen(strom):
    """Ein tatsaechlich eingetroffenes Ausgabestueck (Bytes) oder b"" am Ende.

    `read1` liefert, was gerade in der Pipe liegt (auch ohne Zeilenumbruch), und blockiert sonst bis zum
    naechsten Stueck oder bis zum Prozessende. Ohne `read1` wird ein fester Block gelesen."""
    leser = getattr(strom, "read1", None)
    if leser is not None:
        return leser(MAIN_LAUF_LESE_BLOCK_BYTES)
    return strom.read(MAIN_LAUF_LESE_BLOCK_BYTES)


def _stuecke_text(stuecke):
    roh = b"".join(stueck.encode("utf-8", "replace") if isinstance(stueck, str) else stueck
                   for stueck in stuecke)
    return roh.decode("utf-8", "replace")


def _mit_lebenszeichen(prozess):
    """stdout/stderr mitlesen und den Lauf erst abbrechen, wenn er laenger als die Lebenszeichen-Grenze KEINE
    Ausgabe mehr liefert und noch laeuft. Gemessen wird jedes eintreffende Byte-Stueck, nicht nur eine
    vollstaendige Zeile, damit Fortschritt ohne Zeilenumbruch die Wartezeit zuruecksetzt.
    Rueckgabe (stdout, stderr, vollstaendig); `vollstaendig` ist False, wenn ein Lesefaden nach dem Prozessende
    nicht fertig wurde (dann gilt das Ergebnis als nicht lesbar)."""
    aus, fehler, letzte = [], [], {"t": time.monotonic()}

    def lesen(strom, ziel):
        strom = _roh_strom(strom)
        while True:
            stueck = _stueck_lesen(strom)
            if not stueck:
                break
            ziel.append(stueck)
            letzte["t"] = time.monotonic()

    faeden = [threading.Thread(target=lesen, args=(prozess.stdout, aus), daemon=True),
              threading.Thread(target=lesen, args=(prozess.stderr, fehler), daemon=True)]
    for faden in faeden:
        faden.start()
    gehaengt = False
    while prozess.poll() is None:
        if time.monotonic() - letzte["t"] > MAIN_LAUF_LEBENSZEICHEN_SECONDS:
            gehaengt = True
            prozess.kill()
            # Das Ende nach dem Abbruch abholen, damit `returncode` gesetzt ist (sonst None -> Auswertung
            # verweigert fail-closed, siehe `_urteil`).
            try:
                prozess.wait(timeout=MAIN_LAUF_KILL_WARTE_SECONDS)
            except subprocess.TimeoutExpired:
                pass
            break
        time.sleep(MAIN_LAUF_TAKT_SECONDS)
    if prozess.returncode is None:
        # Auch ein bereits beendeter Prozess kann hier ohne Rueckgabewert stehen; dann nie ein Urteil raten.
        try:
            prozess.wait(timeout=MAIN_LAUF_KILL_WARTE_SECONDS)
        except subprocess.TimeoutExpired:
            pass
    for faden in faeden:
        faden.join(timeout=MAIN_LAUF_FADEN_WARTE_SECONDS)
    vollstaendig = not any(faden.is_alive() for faden in faeden)
    if gehaengt:
        fehler.append("Lauf ohne Lebenszeichen länger als %d s abgebrochen"
                      % MAIN_LAUF_LEBENSZEICHEN_SECONDS)
    if not vollstaendig:
        fehler.append("Ausgabe nicht vollständig gelesen (Lesefaden nach %d s noch aktiv)"
                      % MAIN_LAUF_FADEN_WARTE_SECONDS)
    return _stuecke_text(aus), _stuecke_text(fehler), vollstaendig


def _pytest_im_klon(klon, kennung, neustart=None):
    """Ein pytest-Lauf im Wegwerf-Klon; Rueckgabe (returncode, stdout+stderr, JUnit-Text oder None)."""
    klon = Path(klon)
    junit = klon / "_runtime_junit.xml"
    befehl = [sys.executable, "-m", "pytest", kennung, "-p", "no:cacheprovider", "-rA",
              "--junitxml", str(junit)]
    if neustart is not None:
        plugin = klon / "_ks_w8_probe.py"
        phasen = klon / "_runtime_phasen.json"
        if plugin.exists():
            return None, "W8-Plugin-Pfad bereits vorhanden", None
        plugin.write_text(NEUSTART_PLUGIN.format(kennung=kennung, ergebnis=str(phasen)), encoding="utf-8")
        befehl += ["-p", "_ks_w8_probe", "--basetemp", str(klon / "_runtime_basetemp")]
        neustart["argumente"] = befehl
    # Byte-Pipes: die Lebenszeichen-Messung sieht einzelne Stuecke, nicht erst komplette Zeilen.
    prozess = subprocess.Popen(befehl, cwd=str(klon), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               stdin=subprocess.DEVNULL, **verborgen_kwargs())
    aus, fehler, vollstaendig = _mit_lebenszeichen(prozess)
    if neustart is not None:
        Path(neustart["beleg"] + ".txt").write_text(aus + fehler, encoding="utf-8")
        neustart["exit"] = prozess.returncode
    if not vollstaendig:
        return prozess.returncode, aus + fehler, None
    try:
        junit_text = junit.read_text(encoding="utf-8", errors="replace") if junit.is_file() else None
    except OSError:
        junit_text = None
    if neustart is not None:
        if junit_text is not None:
            Path(neustart["beleg"] + ".xml").write_text(junit_text, encoding="utf-8")
        try:
            berichte = json.loads(phasen.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return prozess.returncode, aus + fehler + "\nTestphasen nicht vollständig lesbar", None
        neustart["phasen"] = berichte
        # Nur ein regulaerer call zwischen bestandenem Setup/Teardown. XFAIL/XPASS nie echt.
        if (len(berichte) != 3 or berichte[0] != [kennung, "setup", "passed", False]
                or berichte[2] != [kennung, "teardown", "passed", False]
                or berichte[1] not in ([kennung, "call", "passed", False],
                                       [kennung, "call", "failed", False])):
            return prozess.returncode, aus + fehler + "\nKein regulärer exakter Einzeltest-Outcome", None
    return prozess.returncode, aus + fehler, junit_text


def _kurzliste(text):
    """(status, rest) je kurzer Ergebniszeile (-rA): PASSED/FAILED/ERROR/SKIPPED/XFAIL/XPASS."""
    treffer = []
    for zeile in text.splitlines():
        teile = re.match(r"^(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\b(.*)$", zeile.strip())
        if teile:
            treffer.append((teile.group(1), teile.group(2).strip()))
    return treffer


def _ist_bestanden(kennung, rest):
    """Gehoert die PASSED-Zeile `rest` zu `kennung`? Exakt oder als parametrisierter Knoten `kennung[param]`
    (pytest haengt Parameter ohne Leerzeichen an). Nur wenn `kennung` selbst unparametrisiert ist; sonst zaehlt
    allein die exakte Kennung (fail-closed, kein Praefix-Treffer auf eine fremde Kennung)."""
    if rest == kennung or rest.startswith(kennung + " "):
        return True
    return "[" not in kennung and rest.startswith(kennung + "[")


def _urteil(kennung, returncode, text, junit_text):
    """"gruen" nur, wenn der Test als bestanden steht; jede andere Lage ist "nicht gruen" oder "nicht moeglich"."""
    if returncode is None:
        # Nach einem Abbruch kann der Prozess ohne Rueckgabewert enden: nie ein Urteil raten, fail-closed.
        return "nicht moeglich", "kein lesbares Ergebnis (pytest-Prozess ohne Rückgabewert)"
    if not junit_text or not junit_text.strip():
        return "nicht moeglich", "kein lesbares Ergebnis (JUnit-Datei fehlt oder ist leer)"
    try:
        ET.fromstring(junit_text)  # noqa: S314 - JUnit-Bericht des eigenen Quarantaene-Prueflaufs
    except ET.ParseError as exc:
        return "nicht moeglich", "kein lesbares Ergebnis (JUnit-Datei nicht lesbar: %s)" % exc
    zeilen = _kurzliste(text)
    bestanden = [rest for status, rest in zeilen if status == "PASSED" and _ist_bestanden(kennung, rest)]
    abgelehnt = [(status, rest) for status, rest in zeilen if status in ("XPASS", "XFAIL", "SKIPPED")]
    rot = [(status, rest) for status, rest in zeilen if status in ("FAILED", "ERROR")]
    if returncode == 0 and len(bestanden) == 1 and not abgelehnt and not rot:
        return "gruen", "bestanden"
    unten = text.lower()
    if "not found" in unten or "no tests ran" in unten or "no match in any of" in unten:
        return "nicht moeglich", "Test %s fehlt auf main oder wurde nicht gefunden (pytest Exit %d)" % (
            kennung, returncode)
    if rot:
        return "nicht gruen", "Lauf rot: %s %s" % rot[0]
    if abgelehnt:
        return "nicht gruen", "Test nicht als bestanden gewertet: %s %s" % abgelehnt[0]
    return "nicht moeglich", "kein lesbares Ergebnis (pytest Exit %d, keine PASSED-Zeile für %s)" % (
        returncode, kennung)


def _urteil_neustart(kennung, returncode, text, junit_text):
    """Exakte Kurzliste UND genau passender JUnit-Fall, kein W7-Praefix-Treffer."""
    def unklar(grund):
        return "nicht moeglich", "%s; %s" % (grund, text.strip())

    if returncode not in (0, 1) or not junit_text:
        return unklar("kein lesbares reguläres Ergebnis (pytest Exit %s)" % returncode)
    try:
        wurzel = ET.fromstring(junit_text)  # noqa: S314 - JUnit-Bericht des eigenen Neustart-Prueflaufs
    except ET.ParseError as exc:
        return unklar("JUnit-Ergebnis nicht lesbar: %s" % exc)
    faelle = list(wurzel.iter("testcase"))
    basis, klammer, parameter = kennung.partition("[")
    datei, *teile = basis.split("::")
    teile[-1] += klammer + parameter
    klasse = datei.removesuffix(".py").replace("/", ".")
    if len(teile) > 1:
        klasse += "." + ".".join(teile[:-1])
    if (len(faelle) != 1 or faelle[0].get("classname") != klasse
            or faelle[0].get("name") != teile[-1]):
        return unklar("JUnit-Kennung nicht exakt oder mehrdeutig")
    fall = faelle[0]
    zeilen = _kurzliste(text)
    # system-out/system-err sind kein Outcome; nur genau ein failure ohne error/skip ist rot.
    outcomes = [k.tag for k in fall if k.tag not in ("system-out", "system-err", "properties")]
    if returncode == 0 and zeilen == [("PASSED", kennung)] and not outcomes:
        return "gruen", "exakt bestanden"
    if (returncode == 1 and len(zeilen) == 1 and zeilen[0][0] == "FAILED"
            and (zeilen[0][1] == kennung or zeilen[0][1].startswith(kennung + " - "))
            and outcomes == ["failure"]):
        return "rot", "regulär rot: %s" % zeilen[0][1]
    return unklar("kein regulärer exakter Test-Outcome")


def main_lauf(ordner, kennung, neustart=None):
    """Einzeltest auf dem aktuellen origin/main im Wegwerf-Klon. Rueckgabe ("gruen"|"nicht gruen"|
    "nicht moeglich", Text). Der Klon wird immer entfernt, auch nach Fehler oder Ausnahme."""
    ordner = Path(ordner).resolve()
    fetch = _git(ordner, "fetch", "origin", "main")
    if fetch.returncode:
        return "nicht moeglich", "git fetch origin main gescheitert: %s" % fetch.stderr.strip()
    kopf = _git(ordner, "rev-parse", "--verify", "origin/main")
    if kopf.returncode:
        return "nicht moeglich", "origin/main nicht lesbar: %s" % kopf.stderr.strip()
    if neustart is not None:
        baum = _git(ordner, "rev-parse", "origin/main^{tree}")
        if baum.returncode:
            return "nicht moeglich", "main-Baum nicht lesbar: %s" % baum.stderr.strip()
        neustart["main"] = [kopf.stdout.strip(), baum.stdout.strip()]
        if ("erwarteter_main" in neustart and neustart["main"] != neustart["erwarteter_main"]):
            return "nicht moeglich", "main-Stand zwischen Läufen geändert"
    basis = ordner / MAIN_LAUF_BASIS
    try:
        basis.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return "nicht moeglich", "Wegwerf-Ordner nicht anlegbar: %s" % exc
    ziel = basis / uuid.uuid4().hex[:12]
    zustand = {}
    try:
        try:
            klon = _git(ordner, "clone", "--shared", "--no-checkout", str(ordner.resolve()), str(ziel))
            if klon.returncode:
                zustand["urteil"] = ("nicht moeglich", "git clone gescheitert: %s" % klon.stderr.strip())
            else:
                checkout = _git(ziel, "checkout", "--detach", kopf.stdout.strip())
                if checkout.returncode:
                    zustand["urteil"] = ("nicht moeglich",
                                         "git checkout --detach gescheitert: %s" % checkout.stderr.strip())
                else:
                    if neustart is None:
                        zustand["urteil"] = _urteil(kennung, *_pytest_im_klon(ziel, kennung))
                    else:
                        vorher = _stand(ziel)
                        ergebnis = _pytest_im_klon(ziel, kennung, neustart=neustart)
                        zustand["urteil"] = _urteil_neustart(kennung, *ergebnis)
                        if _stand(ziel) != vorher:
                            zustand["urteil"] = ("nicht moeglich", "verfolgter main-Baum im Lauf geändert")
        except OSError as exc:
            zustand["urteil"] = ("nicht moeglich", "Wegwerf-Klon nicht möglich: %s" % exc)
    finally:
        zustand["entfernen"] = _entfernen(ziel)
    if zustand["entfernen"]:
        # Kein Erfolg ohne wirklich entfernten Klon (auch nach Fehler und bei Ausnahme).
        return "nicht moeglich", zustand["entfernen"]
    return zustand["urteil"]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Befristete Quarantaene-Zeile eintragen (kein Commit).")
    sub = ap.add_subparsers(dest="befehl", required=True)
    e = sub.add_parser("eintragen", help="eine Test-Zeile anhaengen (kein Commit)")
    e.add_argument("--kennung", required=True)
    e.add_argument("--grund", required=True)
    e.add_argument("--lauf", type=int, action="append", required=True)
    e.add_argument("--ordner", default=str(tk.REPO_ROOT), help="Arbeitsordner (Standard: dieses Repo)")
    e.add_argument("--neustart", action="store_true", help="nur nach regulärem Rot einen frischen main-Lauf starten")
    args = ap.parse_args(argv)
    if args.neustart and sum(a == "--kennung" or a.startswith("--kennung=")
                             for a in (argv if argv is not None else sys.argv[1:])) != 1:
        print("genau eine vollständige Kennung erforderlich - nichts geschrieben")
        return tk.EX_BEFUND
    if args.neustart:
        rc, text = eintragen(args.ordner, args.kennung, args.grund, args.lauf, neustart=True)
    else:
        rc, text = eintragen(args.ordner, args.kennung, args.grund, args.lauf)
    print(text)
    return rc


if __name__ == "__main__":
    for _strom in (sys.stdout, sys.stderr):
        if hasattr(_strom, "reconfigure"):
            _strom.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
