"""#3646 E23 T2: Gegenprobe gegen eine abweichende, aber korrekte Umsetzung.

Frage: Verlangt ein neuer Test mehr, als die Anforderung sagt? Der neue Test laeuft auf
einer anders geschriebenen, aber richtigen Umsetzung der geaenderten Quelldateien; wird er
dort rot, ist das ein VERDACHT "ueberspezifiziert" (nie ein Beweis, nie ein Abbruch eines PR).

Laienebene: Ein Test, der eine feste Reihenfolge verlangt, die niemand gefordert hat, faellt an
einer richtigen Loesung durch. Dieses Werkzeug probiert genau das aus und nennt den Test.

Eingabe: --base, --head, --tests (neue Tests als `datei::[Klasse::]name`), dazu entweder
--alternative <Ordner> (wiederholbar; Ordner mit den ersetzten Quelldateien unter ihrem
Repo-Pfad) oder, ohne diese Angabe, die Erzeugung durch ein Modell ueber `cli_adapter.py`
(blind: ohne die neuen Tests, mit den Rueckverfolgungs-Saetzen aus `--bericht-file`).

Korrektheits-Filter: Eine Alternative zaehlt nur, wenn alle am KOPF (nach dem PR) weiterhin
gueltigen vorhandenen Tests der beruehrten Dateien (ohne die neuen; vom PR geaenderte Alt-Tests
gelten in ihrer Kopf-Fassung) und alle `--beispiel-befehl` auf ihr gruen sind; sonst wird sie
verworfen, laut.

Exit 0 = kein Verdacht, 2 = Verdacht, 3 = nicht pruefbar (keine gueltige Alternative,
Modell-Aufruf fehlgeschlagen, ...; laut, nie still gruen), 4 = Aufruf falsch (argparse; nie 2,
damit er nicht als Verdacht gelesen wird).
Ende von Kindprozessen ueber Lebenszeichen (`adapter_puls.py`): ohne Ausgabe ueber die Stille-Schwelle
= "nicht prüfbar: still seit ..." (Exit 3); ein Prozess mit Ausgabe wird nie beendet.
Eine conftest.py waehlt Testdateien je nach Import-Stelle (Modulebene: alle; benannte Fixture: nur
nutzende; autouse/Hook: keine, aber laut "Filter-Ausschluss").
Test-IDs mit Leerraum oder `|` in `[...]` sind erlaubt (eine gemeinsame Regel: `brief_preflight.ist_test_id`).
Neue Tests werden exakt per ID abgewaehlt (pytest-Plugin), nicht per `--deselect`-Praefixfilter.
Nur temporaere, abgetrennte Arbeitsbaeume werden angelegt, nie der Ordner des Aufrufers.
Verbraucher: Kommandozeile und tests/test_gegenprobe_test_3646.py; keine Tor-Verdrahtung (T4 geparkt).
"""

import argparse
import ast
import codecs
import functools
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
import git_lesen  # noqa: E402  (Lese-Umgebung ohne Index-Lock)
import adapter_puls  # noqa: E402 (Lebenszeichen-Erkennung: Projekt-Mechanismus, Stille-Schwelle)
from rot_vor_gruen import NotCheckable, _git, _run, _test_names  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

# Alternativen je Gegenprobe: 3. Quelle: BAUCH-Anhalt aus der Probe (eine Alternative fand
# 1 bis 2 von 3 ueberspezifizierten Tests, die Vereinigung von drei 3 von 3; n = 3, kuenstlich;
# docs/belege/sys-test-reno-01/vergleich_ueberspezifiziert_2026-12-07.md, Abschnitt 3).
# Folge: mehr Alternativen = mehr Modell-Aufrufe und Wartezeit; der Messlauf ersetzt den Wert.
ALTERNATIVEN_ANZAHL = 3
# Erzeuger-Voreinstellung claude/haiku: das Modell der einen blinden Probe-Alternative
# (`alt_llm_haiku`, 2 von 3 gefunden). Folge: ein anderes Modell ueber --erzeuger-* waehlbar.
ERZEUGER_CLI = "claude"
ERZEUGER_MODELL = "claude-haiku-5-5"
# Kein Zeitlimit fuer Modell- und Testlaeufe: Ende ueber die Lebenszeichen (`adapter_puls.py`,
# Stille-Erkennung, siehe `_standard_stille_s`; feedback_lebenszeichen_vor_stoppuhr).


def _testname_gueltig(wert):
    import brief_preflight  # eine gemeinsame Test-ID-Regel (Auftrag, Bericht, Gegenprobe)
    datei, _, rest = wert.partition("::")
    return bool(rest) and not wert.startswith("-") and ".." not in Path(datei).parts \
        and re.fullmatch(r"[A-Za-z0-9_./-]+\.py", datei) is not None \
        and brief_preflight.ist_test_id(wert)


def _ist_testdatei(pfad):
    """Wird die Datei von pytest als Testdatei gesammelt? (Namensregel `test_*.py`/`*_test.py`).

    Nie Fixture- und Archiv-Dateien (`tests/fixtures/`, `_archive/`). Grenze: eine eigene
    `python_files`-Einstellung wird nicht gelesen (im Repo nicht gesetzt).
    """
    teile = Path(pfad).parts
    name = Path(pfad).name
    if "fixtures" in teile or "_archive" in teile:
        return False
    return name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py"))


def _ist_testcode(pfad):
    """Gehoert die Datei zum Testbestand (nie als Quelle ersetzen): Testdatei, Hilfsdatei in
    `tests/`, Fixture, Archiv."""
    teile = Path(pfad).parts
    return (_ist_testdatei(pfad) or "tests" in teile or "fixtures" in teile
            or "_archive" in teile)


@contextmanager
def _arbeitsbaum(repo, commit, wurzel, name):
    ziel = Path(wurzel) / name
    _git(repo, "-c", "core.hooksPath=", "worktree", "add", "--detach", str(ziel), commit)
    try:
        yield ziel
    finally:
        if ziel.exists():
            _git(repo, "worktree", "remove", "--force", str(ziel))


def _ohne_passed(text, rest):
    """Streicht `PASSED <id>`-Zeilen (Summary von `-rA`) aus dem Durchreichen; Rest = Zeilenanfang."""
    *ganze, tail = (rest + text).split("\n")
    ausgabe = "".join(z + "\n" for z in ganze if not z.startswith("PASSED "))
    if tail and ("PASSED ".startswith(tail) or tail.startswith("PASSED ")):
        return ausgabe, tail  # moeglicher Anfang einer PASSED-Zeile: erst mit ihrem Ende entscheiden
    return ausgabe + tail, ""


def _pumpe(strom, teile, durchreichen, ohne_passed=False, lebenszeichen=None):
    """Liest einen Strom bis zum Ende; reicht ihn (wenn gewuenscht) laufend auf stderr durch.

    `ohne_passed`: die `PASSED`-Zeilen bleiben in `teile` (Auswertung), gehen aber nicht auf stderr
    (das Lebenszeichen soll rote Tests nennen, nicht jeden bestandenen).
    """
    zerleger = codecs.getincrementaldecoder("utf-8")("replace")
    rest = ""
    while True:
        stueck = strom.read1(4096)
        if not stueck:
            break
        if lebenszeichen:
            lebenszeichen()
        text = zerleger.decode(stueck)
        teile.append(text)
        if durchreichen:
            if ohne_passed:
                text, rest = _ohne_passed(text, rest)
            sys.stderr.write(text)
            sys.stderr.flush()
    teile.append(zerleger.decode(b"", final=True))
    if durchreichen and rest:
        sys.stderr.write(rest)
    strom.close()


def _standard_stille_s():
    """Stille-Schwelle in Sekunden: kein Byte auf beiden Stroemen seit so lange -> nicht pruefbar.

    Wert + Quelle: `adapter_puls.py` (Projekt-Mechanismus fuer Lebenszeichen): `ANLAUF_STILLE_MAX`
    = 1800 s (Messung PC-129: ein Lang-Denker liefert erst nach ~1170 s die erste Ausgabe) und
    `STILLE_MAX` = 900 s (BAUCH); ohne Modellantwort-Ereignis gilt das Anlauf-Budget
    `max(ANLAUF_STILLE_MAX, STILLE_MAX)`. Kein eigener Wert. Folge: ein Kind, das 30 min lang
    nichts ausgibt, endet als "nicht prüfbar: still seit ..." (Exit 3); ein Kind mit Ausgabe wird
    nie beendet, egal wie lange es dauert (Lebenszeichen = arbeitet).
    """
    return max(adapter_puls.ANLAUF_STILLE_MAX, adapter_puls.STILLE_MAX)


def _lauf_sichtbar(argv, cwd, env=None, getrennt=False, ohne_passed=False, stille_s=None):
    """Kindprozess ohne Zeitlimit; seine Ausgabe geht laufend auf stderr (Lebenszeichen).

    Rueckgabe: (Exit, stdout, stderr); ohne `getrennt` ist stderr in stdout gemischt (stderr
    dann leer). Ende ueber Lebenszeichen, nicht ueber Gesamtdauer: jede Ausgabe frischt den
    `adapter_puls.Puls` auf; ohne ein Byte seit `stille_s` (Standard `_standard_stille_s()`) wird
    der Prozessbaum beendet (`adapter_puls.kill_baum`) und `NotCheckable("still seit ...")`
    geworfen. Fenster-Schutz (SYS-FENSTER-01): `verborgen_kwargs()`.
    """
    stille_s = _standard_stille_s() if stille_s is None else stille_s
    puls = adapter_puls.Puls(stille_max=stille_s, anlauf_stille_max=stille_s)
    herzschlag = adapter_puls.LaufEreignis(kind=adapter_puls.KIND_ACTIVITY)
    # eigene Prozessgruppe fuer kill_baum: POSIX start_new_session (= adapter_puls.prozessgruppe_kwargs());
    # unter Windows setzt `verborgen_kwargs()` die creationflags, das Dict bleibt unveraendert.
    import verteiler  # Der Kindprozess kann ein Vertreter sein (verteilt).
    verteilt = verteiler.aktiv()  # Ausgeschaltet: Verhalten und Meldungen wie ohne Verteiler.
    kennung = None
    beendet = False
    proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE if getrennt else subprocess.STDOUT,
                            start_new_session=(os.name != "nt"), **verborgen_kwargs())
    try:  # Aufraeumschutz ab dem Start, auch fuer Abbruch beim Thread-Start.
        kennung = verteiler.kennung_falls_aktiv(proc)
        aus, fehl = [], []
        pumpen = [threading.Thread(target=_pumpe, args=(proc.stdout, aus, not getrennt, ohne_passed,
                                                        lambda: puls.notiere_ereignis(herzschlag)))]
        if getrennt:
            pumpen.append(threading.Thread(target=_pumpe, args=(proc.stderr, fehl, True, False,
                                                                lambda: puls.notiere_ereignis(herzschlag))))
        for p in pumpen:
            p.start()
        takt = min(adapter_puls.PULS_INTERVALL, max(stille_s / 4, 0.05))
        while True:
            try:
                returncode = proc.wait(timeout=takt)
                break
            except subprocess.TimeoutExpired:
                pass
            # Ausserhalb des `except`: hier reist keine Ausnahme, ein Strg-C beim
            # Baum-Ende muss den Lauf beenden.
            if puls.pruefe():
                ruhe = puls.ruhe_s()
                (verteiler.baum_beenden if verteilt else adapter_puls.kill_baum)(proc)
                beendet = True
                for p in pumpen:
                    p.join(timeout=5)  # Aufraeumen nach dem Kill, keine Stoppuhr auf den Lauf
                raise NotCheckable(f"still seit {ruhe:.0f} s (kein Byte Ausgabe, Schwelle "
                                   f"{stille_s:.0f} s aus adapter_puls): {' '.join(map(str, argv))[:120]}")
    except BaseException:
        # Erst oertlich, dann genau dessen Fern-Auftrag; ein oben schon beendeter
        # Prozess wird nicht ein zweites Mal gemeldet.
        if verteilt:
            def oertlich():
                if not beendet:
                    verteiler.baum_beenden(proc)

            verteiler.oertlich_dann_fern(oertlich, [kennung],
                                         functools.partial(verteiler.akten_ordner, cwd, argv=argv))
        raise
    for p in pumpen:
        p.join()
    return returncode, "".join(aus), "".join(fehl)


# pytest-Plugin fuer die Abwahl EXAKTER Test-IDs: `--deselect` ist in pytest ein Praefixfilter
# (`test_x` waehlt auch `test_x_extra` ab). Die IDs stehen zeilenweise in der Datei aus der
# Umgebungsvariable; ein Name ohne `[` nimmt auch seine Parametrisierungen `name[...]` mit.
_ABWAHL_PLUGIN = '''import os


def pytest_collection_modifyitems(config, items):
    pfad = os.environ.get("KS_GEGENPROBE_ABWAHL")
    if not pfad:
        return
    with open(pfad, encoding="utf-8") as f:
        aus = [z for z in f.read().split("\\n") if z]
    weg = [i for i in items
           if i.nodeid in aus or any(i.nodeid.startswith(a + "[") for a in aus)]
    if weg:
        config.hook.pytest_deselected(items=weg)
        items[:] = [i for i in items if i not in weg]
'''


# pytest-Plugin fuer das Ergebnis je Test-ID des EIGENEN Laufs: schreibt je Teilbericht eine Zeile
# `<Phase>\t<Ausgang>\t<xfail 0/1>\t<ID>` in die Datei aus der Umgebungsvariable. Nur dieser Lauf
# laedt das Plugin (`-p`); pytest-Laeufe, die ein Test selbst startet, laden es nicht (die Datei
# ist ihnen unbekannt), ihre FAILED/PASSED-Zeilen stehen nur im Text, nie in der Datei.
_ERGEBNIS_PLUGIN = '''import os


def _schreibe(phase, report):
    pfad = os.environ.get("KS_GEGENPROBE_ERGEBNIS")
    if pfad:
        with open(pfad, "a", encoding="utf-8") as f:
            f.write("%s\\t%s\\t%d\\t%s\\n" % (phase, report.outcome,
                                             int(hasattr(report, "wasxfail")), report.nodeid))


def pytest_runtest_logreport(report):
    _schreibe(report.when, report)


def pytest_collectreport(report):
    if report.failed:
        _schreibe("collect", report)
'''

# Marke der Ergebniszeilen, die `_pytest` der Ausgabe voranstellt; `_bestanden`/`_ausgefuehrt`
# lesen sie aus `kopf + text`. Grenze: druckt ein Test selbst eine Zeile mit dieser Marke, wuerde
# sie mitgezaehlt (das Plugin `-p` fehlt nur den Kindprozessen, Umgebungsvariable und PYTHONPATH
# werden vererbt); die Ergebnisse aus FAILED/PASSED-Zeilen des Kind-pytest zaehlen dagegen nie.
_MARKE = "KS-ERGEBNIS "


def _ergebnisse(pfad):
    """Wertet die Plugin-Datei aus. Rueckgabe: (rot IDs, rot Dateien, bestanden IDs, Anzahl)."""
    je_id = {}
    try:
        zeilen = Path(pfad).read_text(encoding="utf-8").splitlines()
    except OSError:
        zeilen = []
    for zeile in zeilen:
        phase, _, rest = zeile.partition("\t")
        ausgang, _, rest = rest.partition("\t")
        xfail, _, nodeid = rest.partition("\t")
        je_id.setdefault(nodeid.replace("\\", "/"), []).append((phase, ausgang, xfail == "1"))
    rot, rot_dateien, ok, anzahl = set(), set(), set(), 0
    for nodeid, berichte in je_id.items():
        zaehlt = False
        for phase, ausgang, xfail in berichte:
            if ausgang == "failed" and phase in ("setup", "teardown", "collect", "call"):
                (rot if "::" in nodeid else rot_dateien).add(nodeid)
                zaehlt = zaehlt or phase != "collect"
            elif phase == "call" and ausgang == "passed":
                zaehlt = True
                if not xfail:  # XPASS gilt wie bisher nicht als bestanden
                    ok.add(nodeid)
        anzahl += zaehlt
    return rot, rot_dateien, ok, anzahl


def _abwahl_vorbereiten(wurzel, ids):
    """Legt Plugin und ID-Datei an; Rueckgabe: Ordner (fuer `_pytest(..., abwahl=...)`)."""
    ordner = Path(wurzel) / "abwahl"
    ordner.mkdir(exist_ok=True)
    (ordner / "ks_abwahl.py").write_text(_ABWAHL_PLUGIN, encoding="utf-8")
    (ordner / "ids.txt").write_text("\n".join(i.replace("\\", "/") for i in ids), encoding="utf-8")
    return ordner


def _pytest(baum, argumente, abwahl=None):
    """Ein pytest-Lauf im Arbeitsbaum. Rueckgabe: (Exit, rote IDs, rote Dateien, Ausgabe).

    Kein Zeitlimit: die Ausgabe des Kindprozesses wird laufend auf stderr durchgereicht
    (Lebenszeichen). Ergebnisse je Test-ID kommen aus dem Plugin (`_ergebnisse`), nicht aus dem
    Text (`-rA` bleibt nur zur Anzeige); uebersprungene Tests haben im Plugin keinen `call`-Bericht
    mit `passed` und fehlen darum unter den bestandenen (siehe `_bestanden`). `abwahl`: Ordner aus
    `_abwahl_vorbereiten` (exakte Abwahl per Plugin statt `--deselect`-Praefixfilter).
    """
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1")
    with tempfile.TemporaryDirectory(prefix="gegenprobe-ergebnis-") as ordner:
        (Path(ordner) / "ks_ergebnis.py").write_text(_ERGEBNIS_PLUGIN, encoding="utf-8")
        ergebnis = Path(ordner) / "ergebnis.tsv"
        env["KS_GEGENPROBE_ERGEBNIS"] = str(ergebnis)
        pfade = [ordner]
        plugin = ["-p", "ks_ergebnis"]
        if abwahl:
            pfade.append(str(abwahl))
            env["KS_GEGENPROBE_ABWAHL"] = str(Path(abwahl) / "ids.txt")
            plugin += ["-p", "ks_abwahl"]
        env["PYTHONPATH"] = os.pathsep.join(pfade + [env.get("PYTHONPATH", "")])
        returncode, text, _ = _lauf_sichtbar(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *plugin,
             "--no-header", "-rA", *argumente], baum, env, ohne_passed=True)
        rot, rot_dateien, ok, anzahl = _ergebnisse(ergebnis)
    # Ergebniszeilen VOR dem Text: Fehlertexte (`aus[-300:]`) zeigen weiter das pytest-Ende.
    kopf = "".join(f"{_MARKE}PASSED {i}\n" for i in sorted(ok)) + f"{_MARKE}ANZAHL {anzahl}\n"
    return returncode, rot, rot_dateien, kopf + text


def _ausgefuehrt(ausgabe):
    """Anzahl wirklich ausgefuehrter Tests (bestanden, rot, Fehler) aus der Marke `KS-ERGEBNIS ANZAHL`.

    Grenze: zaehlt nur gesamt; teilweise uebersprungene Parametrisierungen fallen nicht auf.
    """
    zaehler = [m[1] for m in (re.match(rf"^{re.escape(_MARKE)}ANZAHL (\d+)$", z)
                              for z in ausgabe.splitlines()) if m]
    return int(zaehler[0]) if zaehler else 0


def _bestanden(ausgabe):
    """Test-IDs, die wirklich bestanden sind (Marken `KS-ERGEBNIS PASSED` aus den call-Berichten des Plugins).

    Nicht dazu zaehlen uebersprungene, xfail-Tests (XFAIL; sie gelten wie nicht bestanden) und rote.
    """
    return {m[1].strip().replace("\\", "/") for m in
            (re.match(rf"^{re.escape(_MARKE)}PASSED (.+)$", z) for z in ausgabe.splitlines()) if m}


def _hat(ids, name):
    """Ist Test `name` (auch parametrisiert: `name[...]`) unter den IDs?"""
    return name in ids or any(i.startswith(name + "[") for i in ids)


def _rot(namen, rot, rot_dateien):
    return {n for n in namen if n in rot or n.partition("::")[0] in rot_dateien
            or any(r.startswith(n + "[") for r in rot)}


def _modulnamen(pfad):
    """Alle Namen, unter denen eine Quelldatei importiert werden kann (voll und gekuerzt)."""
    teile = list(Path(pfad).with_suffix("").parts)
    if teile and teile[-1] == "__init__":
        teile = teile[:-1]
    return {".".join(teile[i:]) for i in range(len(teile))}


def _praefixe(name):
    teile = name.split(".")
    return {".".join(teile[:i]) for i in range(1, len(teile) + 1)}


def _importierte(pfad, text):
    """Modulnamen, die eine Datei per `import` oder `from ... import` laedt (ast).

    Grenze: dynamische Importe (importlib mit berechnetem Namen) sind nicht sichtbar.
    """
    try:
        baum = ast.parse(text)
    except (SyntaxError, ValueError):
        return set()
    paket = list(Path(pfad).parent.parts)
    namen = set()
    for knoten in ast.walk(baum):
        namen |= _knoten_namen(knoten, paket)
    return namen


def _knoten_namen(knoten, paket):
    """Modulnamen, die ein einzelner `import`-/`from ... import`-Knoten laedt (sonst leer)."""
    namen = set()
    if isinstance(knoten, ast.Import):
        for a in knoten.names:
            namen |= _praefixe(a.name)
    elif isinstance(knoten, ast.ImportFrom):
        if knoten.level:
            if knoten.level - 1 > len(paket):
                return namen
            grund = ".".join(paket[:len(paket) - (knoten.level - 1)]
                             + ([knoten.module] if knoten.module else []))
        else:
            grund = knoten.module or ""
        if grund:
            namen |= _praefixe(grund)
        for a in knoten.names:
            namen |= _praefixe(f"{grund}.{a.name}" if grund else a.name)
    return namen


def _fixture_rolle(funktion):
    """Rolle einer Funktion in `conftest.py`: ("autouse", None) | ("hook", None) |
    ("fixture", Name) | (None, None) (gewoehnliche Hilfsfunktion)."""
    if funktion.name.startswith("pytest_"):
        return "hook", None
    for deko in funktion.decorator_list:
        aufruf = deko if isinstance(deko, ast.Call) else None
        ziel = deko.func if aufruf else deko
        name = ziel.attr if isinstance(ziel, ast.Attribute) else getattr(ziel, "id", "")
        if name not in ("fixture", "yield_fixture"):
            continue
        kw = {k.arg: k.value for k in aufruf.keywords} if aufruf else {}
        if isinstance(kw.get("autouse"), ast.Constant) and kw["autouse"].value is True:
            return "autouse", None
        gewaehlt = kw.get("name")
        return "fixture", (gewaehlt.value if isinstance(gewaehlt, ast.Constant) else funktion.name)
    return None, None


def _conftest_wirkung(pfad, text, ziele):
    """Wie wirkt eine conftest.py, die eine Quelle laedt, auf die Testdateien ihres Ordners?

    Rueckgabe: (modulebene, fixture_namen, ausschluesse). `modulebene`: Import auf Modulebene (oder
    in einer gewoehnlichen Hilfsfunktion, oder keine sichtbare Import-Stelle): alle Testdateien.
    `fixture_namen`: Import nur in benannten Fixtures -> nur Testdateien, die den Namen nutzen.
    `ausschluesse`: Zeilen (Funktion) nur in autouse-Fixtures oder pytest-Hooks: Abschirmung, kein
    Pruefbezug, nicht ausgewaehlt (laut gemeldet). Grenze: indirekte Fixture-Ketten ueber mehrere
    Fixtures werden nicht verfolgt.
    """
    try:
        baum = ast.parse(text)
    except (SyntaxError, ValueError):
        return True, set(), []
    paket = list(Path(pfad).parent.parts)
    treffer = []  # (aeusserste Funktion oder None, Zeile)

    def besuche(knoten, funktion):
        for kind in ast.iter_child_nodes(knoten):
            eigene = funktion
            if funktion is None and isinstance(kind, (ast.FunctionDef, ast.AsyncFunctionDef)):
                eigene = kind
            if isinstance(kind, (ast.Import, ast.ImportFrom)) and _knoten_namen(kind, paket) & ziele:
                treffer.append((eigene, kind.lineno))
            besuche(kind, eigene)

    besuche(baum, None)
    if not treffer:
        return True, set(), []  # Wort-Treffer ohne sichtbaren Import (z. B. dynamisch): wie bisher
    modulebene, namen, ausschluesse = False, set(), []
    for funktion, zeile in treffer:
        rolle, name = _fixture_rolle(funktion) if funktion else (None, None)
        if rolle == "fixture":
            namen.add(name)
        elif rolle in ("autouse", "hook"):
            ausschluesse.append(funktion.lineno)
        else:
            modulebene = True
    return modulebene, namen, sorted(set(ausschluesse))


def _nutzt_fixture(text, namen):
    """Verwendet eine Testdatei einen der Fixture-Namen (Funktionsparameter oder `usefixtures`)?"""
    try:
        baum = ast.parse(text)
    except (SyntaxError, ValueError):
        return True  # nicht lesbar: nicht ausschliessen
    for knoten in ast.walk(baum):
        if isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef)):
            a = knoten.args
            if namen & {x.arg for x in (*a.posonlyargs, *a.args, *a.kwonlyargs)}:
                return True
        elif isinstance(knoten, ast.Call) and getattr(knoten.func, "attr", "") == "usefixtures":
            if namen & {x.value for x in knoten.args if isinstance(x, ast.Constant)}:
                return True
    return False


def _py_texte(repo, head):
    """Alle .py-Dateien des Kopf-Stands mit Text; ein git-Aufruf (`cat-file --batch`)."""
    pfade = [p for p in _git(repo, "ls-tree", "-r", "-z", "--name-only", head).split("\0")
             if p.endswith(".py")]
    r = subprocess.run(["git", "-C", str(repo), "cat-file", "--batch"], cwd=repo,
                       input="".join(f"{head}:{p}\n" for p in pfade).encode("utf-8"),
                       capture_output=True, check=False, **verborgen_kwargs())
    if r.returncode:
        raise NotCheckable("git cat-file: " + r.stderr.decode("utf-8", "replace").strip())
    roh, pos, texte = r.stdout, 0, {}
    for pfad in pfade:
        ende = roh.index(b"\n", pos)
        kopf = roh[pos:ende].split()
        if len(kopf) != 3 or kopf[1] != b"blob":
            pos = ende + 1
            continue
        groesse = int(kopf[2])
        texte[pfad] = roh[ende + 1:ende + 1 + groesse].decode("utf-8-sig", "replace")  # BOM weg
        pos = ende + 1 + groesse + 1
    return texte


def _erreichbare(texte, quellen):
    """Dateien, die eine Quelle ueber beliebig viele Importschritte (Hilfsmodul, Paket) laden."""
    nach_name = {}
    for pfad in texte:
        for name in _modulnamen(pfad):
            nach_name.setdefault(name, set()).add(pfad)
    umgekehrt = {}
    for pfad, text in texte.items():
        for name in _importierte(pfad, text):
            for ziel in nach_name.get(name, ()):
                if ziel != pfad:
                    umgekehrt.setdefault(ziel, set()).add(pfad)
    erreicht, offen = set(), list(quellen)
    while offen:
        for nutzer in umgekehrt.get(offen.pop(), ()):
            if nutzer not in erreicht:
                erreicht.add(nutzer)
                offen.append(nutzer)
    return erreicht


def _git_mit_env(repo, env, *args):
    """Wie `_git`, aber mit Lese-Umgebung (Index-Kopie, kein optionaler Lock); Fenster-Schutz bleibt."""
    erg = subprocess.run(["git", "-C", str(repo), *args], cwd=repo, env=env,
                         stdin=subprocess.DEVNULL, capture_output=True, text=True,
                         encoding="utf-8", errors="replace", check=False, **verborgen_kwargs())
    if erg.returncode:
        raise NotCheckable(f"git {' '.join(args)}: {erg.stderr.strip()}")
    return erg.stdout


def _umbenennungen(repo, base, head):
    """{neuer Pfad: alter Pfad} der im PR umbenannten Dateien (git -M; grosser Umbau nicht)."""
    with git_lesen.mit_index_kopie(repo) as env:
        teile = _git_mit_env(repo, env, "diff", "--name-status", "-M", "-z", base, head).split("\0")
    ergebnis, i = {}, 0
    while i < len(teile) and teile[i]:
        if teile[i].startswith("R") and i + 2 < len(teile):
            ergebnis[teile[i + 2]] = teile[i + 1]
            i += 3
        else:
            i += 2
    return ergebnis


def _vorhandene_tests(repo, base, head, quellen, meldungen=None):
    """(Dateien, neue Namen je Datei): vorhandene Testdateien, die eine geaenderte Quelle laden.

    Treffer: nennt das Wort des Dateistamms, oder importiert die Quelle (auch ueber Hilfsmodule
    und Pakete, ast). Im PR umbenannte Testdateien gelten mit ihrem alten Inhalt als vorhanden.
    Eine conftest.py wirkt je nach Import-Stelle (siehe `_conftest_wirkung`); Abschirmung in
    autouse-Fixtures/Hooks waehlt nichts aus und wird in `meldungen` laut genannt.
    """
    meldungen = [] if meldungen is None else meldungen
    dateien, neu = [], []
    stems = [Path(q).stem for q in quellen]
    # Je ein Aufruf fuer die Basis-Dateiliste (`ls-tree`) und die Python-Texte am Kopf; danach
    # noch ein `git show` je Kandidaten-Testdatei fuer den alten Stand (Einzelabfragen bleiben).
    am_basis = set(_git(repo, "ls-tree", "-r", "--name-only", base).splitlines())
    umbenannt = _umbenennungen(repo, base, head)
    texte = _py_texte(repo, head)
    kandidaten = {p for p, t in texte.items()
                  if any(re.search(rf"\b{re.escape(s)}\b", t) for s in stems)}
    erreicht = _erreichbare(texte, [q for q in quellen if q in texte])
    kandidaten |= erreicht
    # Eine conftest.py, die die Quelle laedt, wirkt im Ordner und darunter: Import auf Modulebene
    # -> alle Testdateien dort; nur in einer benannten Fixture -> nur Testdateien, die sie nutzen;
    # nur in autouse-Fixture/Hook -> keine Auswahl, laut gemeldet (Messakte E23 T2 Lauf 2: die
    # Abschirmung per monkeypatch wuerde sonst die ganze Suite je Alternative waehlen).
    # Grenze: pytest-Plugins ausserhalb des Repos und indirekte Fixture-Ketten sind nicht sichtbar.
    ziele = set().union(*(_modulnamen(p) for p in {*quellen, *erreicht}))
    offen_ausschluss = []
    for conf in [p for p in sorted(kandidaten) if Path(p).name == "conftest.py"]:
        ordner = Path(conf).parent
        im_ordner = {p for p in texte if Path(p).is_relative_to(ordner)}
        modulebene, fixtures, ausschluesse = _conftest_wirkung(conf, texte[conf], ziele)
        if modulebene:
            kandidaten |= im_ordner
            continue
        if fixtures:
            kandidaten |= {p for p in im_ordner if _ist_testdatei(p) and _nutzt_fixture(texte[p], fixtures)}
            meldungen.append(f"Grenze der Fixture-Auswahl: {conf} laedt die Quelle nur in Fixtures "
                             f"({', '.join(sorted(fixtures))}); indirekte Fixture-Ketten über mehrere "
                             "Fixtures werden nicht verfolgt")
        if ausschluesse:
            offen_ausschluss.append((conf, im_ordner, ausschluesse))
    # Zahl erst nach allen Auswahlen: nur Dateien, die wegen autouse/Hook allein in Frage kamen und
    # nicht anderweitig (Wort, Import, Fixture, andere conftest) ausgewaehlt sind.
    for conf, im_ordner, ausschluesse in offen_ausschluss:
        anzahl = sum(1 for p in im_ordner if _ist_testdatei(p) and p not in quellen
                     and p not in kandidaten and (p in am_basis or p in umbenannt))
        meldungen.extend(f"Filter-Ausschluss: autouse/Hook in {conf}:{zeile}, {anzahl} Testdateien "
                         "nicht geprüft" for zeile in ausschluesse)
    for datei in sorted(kandidaten):
        if not _ist_testdatei(datei) or datei in quellen:
            continue
        if datei not in am_basis and datei not in umbenannt:
            continue  # am Basis-Stand nicht vorhanden: gehoert zu den neuen Tests des PR
        text = texte[datei]
        dateien.append(datei)
        alt = _run(["git", "-C", str(repo), "show", f"{base}:{umbenannt.get(datei, datei)}"],
                   repo).stdout
        vorher = _test_names(alt, datei) if alt else set()
        neu.extend(f"{datei}::{n}" for n in sorted(_test_names(text, datei) - vorher))
    return dateien, neu


def _normal(text):
    """Quelltext fuer den Kopie-Vergleich: Zeilenenden vereinheitlicht, Rand-Leerraum entfernt."""
    return text.removeprefix("﻿").replace("\r\n", "\n").replace("\r", "\n").strip()


def _syntax_fehler(pfad, text):
    """Grund, wenn eine .py-Datei kein gueltiges Python ist (ast.parse), sonst None.

    Grenze: parsbar heisst nicht richtig (semantisch falsche Alternativen faengt der Filter).
    """
    if not str(pfad).endswith(".py"):
        return None
    try:
        ast.parse(text.removeprefix("﻿"), filename=str(pfad))
    except (SyntaxError, ValueError) as exc:
        return f"{type(exc).__name__}: {exc}"[:160]
    return None


def _roh_sichern(roh_ordner, name, text):
    """Rohausgabe des Modells als Datei aufbewahren; Rueckgabe: Pfad (oder None ohne Ordner)."""
    if not roh_ordner:
        return None
    ordner = Path(roh_ordner)
    ordner.mkdir(parents=True, exist_ok=True)
    ziel = ordner / name
    ziel.write_text(text, encoding="utf-8")
    return ziel


def _befehl_ok(befehl, baum):
    argv = shlex.split(befehl)
    if argv and argv[0] in ("python", "python3"):
        argv[0] = sys.executable
    return _lauf_sichtbar(argv, baum)[0] == 0  # Ausgabe laeuft als Lebenszeichen auf stderr


def _erzeuge(repo, head, quellen, saetze, anzahl, cli, modell, wurzel, meldungen, roh_ordner=None,
             stand=None, freigabe_ausnahme=None):
    """Modell schreibt blind bis zu `anzahl` Alternativen der geaenderten Quelldateien.

    Nicht parsbare Dateien (kein gueltiges Python) werden verworfen; liefert ein Lauf keine
    brauchbare Alternative, bleibt seine Rohausgabe als Datei in `roh_ordner` (Pfad in der Meldung).
    `stand` (Dict, optional) bekommt die Ursachen: `aufruf_fehler` (Aufrufe mit Exit != 0 oder ohne
    lesbare Huelle), `ohne_code` (Exit 0, aber kein Code der Quelldateien), `syntax` (Code, aber
    nirgends gueltige Syntax) und `roh` (Pfade).
    """
    stand = {} if stand is None else stand
    stand.update(aufruf_fehler=0, ohne_code=0, syntax=0, roh=[])
    quelltexte = "\n\n".join(f"### DATEI: {q}\n{_git(repo, 'show', f'{head}:{q}')}"
                             for q in quellen)
    prompt = (
        "Schreibe eine ALTERNATIVE, aber KORREKTE Umsetzung der Quelldateien unten. Sie muss jede "
        "Anforderung erfuellen, soll sich aber in allem, was die Anforderung NICHT festlegt "
        "(Rueckgabetyp-Details, Reihenfolge, interne Aufrufmuster, Hilfsfunktionen), bewusst vom "
        "Original unterscheiden. Oeffentliche Namen und Signaturen bleiben. Du siehst keine Tests.\n"
        "Gib je Datei eine Zeile `### DATEI: <Pfad>` und darunter NUR den vollstaendigen Code der "
        "Datei, ohne Erklaerung, ohne Markdown-Zaun.\n\nANFORDERUNG (Saetze):\n"
        + "\n".join(f"- {s}" for s in saetze) + "\n\nORIGINAL:\n" + quelltexte + "\n")
    ergebnis = []
    for i in range(anzahl):
        prompt_datei = Path(wurzel) / f"prompt_alt_{i}.md"
        prompt_datei.write_text(prompt, encoding="utf-8")
        # Reine Code-Erzeugung: `--lauf-rolle worker` laesst den Helfer-Startsatz ("lies regeln/
        # _wegweiser/...", `cli_adapter.auftrag_mit_startsatz`) weg, der das Modell zu Werkzeug-Aufrufen
        # statt Code verleitete (Messakte Lauf 2). `--helfer-lauf` bleibt: es setzt nur den
        # Warteschlangen-Rang 2 (kein Einfluss auf den Auftragstext) und ist mit der Rolle vereinbar.
        argv = [sys.executable, str(SCRIPTS / "cli_adapter.py"), "run", "--cli", cli,
                "--model", modell, "--prompt-file", str(prompt_datei), "--helfer-lauf",
                "--lauf-rolle", "worker"]
        if freigabe_ausnahme is not None:
            argv += ["--freigabe-ausnahme", freigabe_ausnahme]
        if cli == "claude":
            argv.append("--ohne-werkzeuge")
        start = time.monotonic()
        # stderr (Lebenszeichen des Adapters) laeuft live durch; stdout traegt die JSON-Huelle
        rc, r_out, r_err = _lauf_sichtbar(argv, repo, getrennt=True)
        dauer = time.monotonic() - start
        text = ""
        aufruf_ok = False
        try:
            huelle = json.loads(r_out.strip().splitlines()[-1])
            if rc == 0 and huelle.get("meta", {}).get("returncode") in (0, None):
                aufruf_ok = True
                text = huelle.get("raw_output") or ""
        except (ValueError, IndexError, AttributeError):
            pass
        meldungen.append(f"Erzeugung {i + 1}/{anzahl}: {cli}/{modell} Exit {rc}, "
                         f"{dauer:.0f} s")
        if not text.strip():
            stand["aufruf_fehler" if not aufruf_ok else "ohne_code"] += 1
            meldungen.append(f"Erzeugung {i + 1}: kein Ergebnis ({r_err.strip()[-200:]})")
            continue
        original = text
        text = re.sub(r"^```[a-z]*\n|\n```\s*$", "", text.strip())
        stuecke = re.split(r"(?m)^### DATEI:\s*(\S+)\s*$", text)
        ordner = Path(wurzel) / f"alt_erzeugt_{i + 1}"
        # Code-Anzeichen: mit Kopf immer; kopflos nur, wenn die Antwort wie Python beginnt
        # (def/class/import/from-import). Grenze: Code ohne diese Zeilen zaehlt als Text/Verweigerung.
        mit_kopf = len(stuecke) > 1 or bool(re.search(
            r"(?m)^(?:(?:async\s+)?def|class)\s+\w|^import\s+\w|^from\s+\S+\s+import\s", text))
        if len(stuecke) == 1 and len(quellen) == 1:  # kopflose Einzeldatei-Antwort: ganze Antwort = Datei
            stuecke = ["", quellen[0], text]
        gefunden, grund = 0, None
        for pfad, code in zip(stuecke[1::2], stuecke[2::2]):
            if pfad in quellen:
                code = re.sub(r"^```[a-z]*\n|\n```\s*$", "", code.strip()) + "\n"
                fehler = _syntax_fehler(pfad, code)
                if fehler:
                    meldungen.append(f"Erzeugung {i + 1}: {pfad} verworfen, keine gültige "
                                     f"Syntax ({fehler})")
                    grund = "Syntax"
                    continue
                ziel = ordner / pfad
                ziel.parent.mkdir(parents=True, exist_ok=True)
                ziel.write_text(code, encoding="utf-8")
                gefunden += 1
        if gefunden:
            ergebnis.append(ordner)
            continue
        stand["syntax" if grund and mit_kopf else "ohne_code"] += 1
        if not grund:
            meldungen.append(f"Erzeugung {i + 1}: keine Datei der geaenderten Quellen erkannt")
        roh = _roh_sichern(roh_ordner, time.strftime("%Y%m%d-%H%M%S")
                           + f"_roh_{cli}_{modell}_{i + 1}.txt", original)
        if roh:
            stand["roh"].append(str(roh))
            meldungen.append(f"Erzeugung {i + 1}: Rohausgabe gesichert: {roh}")
    return ergebnis


def _satz_zu(saetze, test, alle):
    """Rueckverfolgungs-Satz zur vollen Test-ID; ein nackter Name zaehlt nur, wenn er eindeutig ist."""
    if test in saetze:
        return saetze[test]
    import brief_preflight  # `::` innerhalb `[...]` trennt nicht: dieselbe Regel wie dort
    kurz = brief_preflight._kurzname(test)
    if sum(1 for t in alle if brief_preflight._kurzname(t) == kurz) == 1:
        return saetze.get(kurz)
    return None


def _auswerten(args, wurzel, meldungen, verdachte):
    repo = Path(args.repo).resolve()
    base = _git(repo, "rev-parse", "--verify", "--end-of-options", f"{args.base}^{{commit}}").strip()
    head = _git(repo, "rev-parse", "--verify", "--end-of-options", f"{args.head}^{{commit}}").strip()
    for wert in args.tests:
        if not _testname_gueltig(wert):
            raise NotCheckable(f"ungueltiger Test (datei::[Klasse::]name erwartet): {wert}")
    with git_lesen.mit_index_kopie(repo) as env:
        geaendert = [f for f in _git_mit_env(repo, env, "diff", "--name-only", "--no-renames", "-z",
                                             base, head).split("\0") if f]
    def _quelle(f):
        return (f.endswith(".py") and not _ist_testcode(f) and not f.startswith("docs/")
                and bool(_git(repo, "ls-tree", "--name-only", head, "--", f).strip()))

    quellen = [f for f in geaendert if _quelle(f)]
    for f in args.quelle or []:  # ausdrueckliche Quelle, auch wenn der PR sie nicht aendert
        if f not in quellen and _quelle(f):
            quellen.append(f)
    saetze = {}
    if args.bericht_datei:
        import brief_preflight
        text = Path(args.bericht_datei).read_text(encoding="utf-8")
        for wert in brief_preflight.rueckverfolgung_zeilen(text):
            teile = brief_preflight.felder_teilen(wert, 3)  # `|` in `[...]` gehoert zur ID
            if len(teile) == 3:  # je voller ID, damit gleichnamige Tests sich nicht ueberschreiben
                saetze[teile[0].strip().strip("`").replace("\\", "/")] = (
                    teile[1].strip(), teile[2].strip())
    alternativen = [Path(a).resolve() for a in args.alternative or []]
    if alternativen:
        # Eine Alternative nennt selbst, welche Quelldateien sie ersetzt (Repo-Pfade); der PR
        # muss sie nicht geaendert haben (die Tests koennen auf unveraenderter Quelle liegen).
        for a in alternativen:
            if not a.is_dir():
                raise NotCheckable(f"Alternative ist kein Ordner: {a}")
            for datei in sorted(a.rglob("*.py")):
                rel = datei.relative_to(a).as_posix()
                if rel not in quellen and _quelle(rel):
                    quellen.append(rel)
    else:
        if not quellen:
            raise NotCheckable("keine geaenderte Quelldatei (nur Tests/Papier) und keine "
                               "Alternative angegeben: nichts zu ersetzen")
        if not saetze:
            raise NotCheckable("keine Alternative angegeben (--alternative) und keine Anforderung "
                               "zur Erzeugung (--bericht-file mit Rückverfolgungs-Zeilen)")
        stand = {}
        alternativen = _erzeuge(repo, head, quellen, [s for _, s in saetze.values()],
                                args.anzahl, args.erzeuger_cli, args.erzeuger_modell, wurzel,
                                meldungen, roh_ordner=args.roh_ordner, stand=stand,
                                freigabe_ausnahme=getattr(args, "erzeuger_grund", None))
        if not alternativen:
            ursachen = []
            if stand["aufruf_fehler"]:
                ursachen.append("Modell-Aufruf fehlgeschlagen (Exit ≠ 0 oder keine lesbare "
                                f"Antwort, {stand['aufruf_fehler']} Aufruf(e))")
            roh = ", ".join(stand["roh"]) or "nicht gesichert (kein Roh-Ordner/leere Antwort)"
            if stand["ohne_code"]:
                ursachen.append(f"Modell lieferte keinen Code (Verweigerung/Text), Rohausgabe: "
                                f"{roh} ({stand['ohne_code']} Erzeugung(en))")
            if stand["syntax"]:
                ursachen.append(f"Modell lieferte Code mit Syntaxfehler, Rohausgabe: {roh} "
                                f"({stand['syntax']} Erzeugung(en))")
            raise NotCheckable("keine Alternative erzeugt (" + "; ".join(ursachen) + "): "
                               + "; ".join(meldungen))
    dateien, neue_vorhandene = _vorhandene_tests(repo, base, head, quellen, meldungen)
    if not dateien:  # nie still: ohne vorhandene Tests faengt nichts eine falsche Alternative ab
        meldungen.append("Korrektheitsfilter leer: keine vorhandenen Tests für "
                         + ", ".join(quellen) + "; ein Verdacht ist ohne Korrektheitsfilter entstanden")
    meldungen.append("Grenze des Filters: Import-Erkennung per ast; dynamische Importe (importlib "
                     "mit berechnetem Namen) und stark umgebaute Umbenennungen werden nicht erkannt")
    meldungen.append("Grenze der Kopie-Prüfung: verglichen wird der Text je Datei mit dem Kopfstand "
                     "(Zeilenenden normalisiert); rein kosmetische Abweichungen (Kommentar/"
                     "Leerraum) gelten als Alternative")
    meldungen.append("Grenze der Abwahl: neue Tests werden exakt per ID abgewählt (ein nackter "
                     "Name nimmt seine Parametrisierungen mit); Kollisionen über Parametrisierung "
                     "hinweg (`name[a]` gegen `name[a]b`) werden nicht unterschieden")
    abwahl = _abwahl_vorbereiten(wurzel, (*args.tests, *neue_vorhandene))
    ids = [t.replace("\\", "/") for t in args.tests]
    gueltige = 0
    with _arbeitsbaum(repo, head, wurzel, "kopf") as kopf:
        # Ausgangslage am Kopf (ohne Alternative): rote Tests dort sind nicht beurteilbar.
        rc, rot0, dat0, aus = _pytest(kopf, ids)
        if rc not in (0, 1, 2) or (rc == 2 and not (rot0 or dat0)):
            # Exit 3 (INTERNALERROR), 4, 5 u. a.: nichts gemessen, nie still gruen (#3646 Audit).
            raise NotCheckable(f"neue Tests am Kopf nicht ausfuehrbar (Exit {rc}): " + aus[-300:])
        if not _ausgefuehrt(aus):
            raise NotCheckable("alle neuen Tests am Kopf übersprungen, keiner ausgeführt")
        kopf_rot = _rot(ids, rot0, dat0)
        for t in sorted(kopf_rot):
            meldungen.append(f"Test am Kopf selbst rot, nicht beurteilbar: {t}")
        ok_kopf = _bestanden(aus)
        nicht_gelaufen = [t for t in ids if t not in kopf_rot and not _hat(ok_kopf, t)]
        for t in nicht_gelaufen:  # je ID: Skip/xfail am Kopf belegt die gruene Ausgangslage nicht
            meldungen.append(f"Test am Kopf übersprungen oder xfail, nicht prüfbar: {t}")
        pruefbar = [t for t in ids if t not in kopf_rot and t not in nicht_gelaufen]
        if not pruefbar:
            raise NotCheckable("alle neuen Tests sind am Kopf selbst rot oder übersprungen")
        vorhanden0 = (_pytest(kopf, dateien, abwahl) if dateien else (5, set(), set(), ""))
        if vorhanden0[0] not in (0, 1, 2, 5):
            raise NotCheckable("vorhandene Tests am Kopf nicht ausfuehrbar: " + vorhanden0[3][-300:])
        rot_v0 = vorhanden0[1] | vorhanden0[2]
        bestanden0 = _bestanden(vorhanden0[3])
        if rot_v0:  # keine gruene Grundlage: der Filter waere unvollstaendig (nie still gruen)
            raise NotCheckable("vorhandene Tests am Kopf selbst rot, Korrektheitsfilter ohne "
                               "grüne Grundlage: " + ", ".join(sorted(rot_v0)))
        befehle0 = {b for b in args.beispiel_befehl or [] if not _befehl_ok(b, kopf)}
        if befehle0:
            raise NotCheckable("Beispiel-Befehl am Kopf selbst rot, Korrektheitsfilter ohne "
                               "grüne Grundlage: " + ", ".join(sorted(befehle0)))
        for nr, alt in enumerate(alternativen, 1):
            name = alt.name
            with _arbeitsbaum(repo, head, wurzel, f"alt{nr}") as baum:
                eingebaut = geaendert_alt = 0
                syntax = None
                for q in quellen:
                    if (alt / q).is_file():
                        alt_text = (alt / q).read_text(encoding="utf-8-sig", errors="replace")
                        syntax = syntax or (f"{q}: " + fehler
                                            if (fehler := _syntax_fehler(q, alt_text)) else None)
                        shutil.copyfile(alt / q, baum / q)
                        eingebaut += 1
                        if _normal(alt_text) != _normal(_git(repo, "show", f"{head}:{q}")):
                            geaendert_alt += 1
                if syntax:
                    meldungen.append(f"Alternative {name} verworfen: keine gültige Syntax ({syntax})")
                    continue
                if not eingebaut:
                    meldungen.append(f"Alternative {name} verworfen: enthaelt keine der geaenderten "
                                     "Quelldateien")
                    continue
                if not geaendert_alt:
                    meldungen.append(f"Alternative {name} verworfen: unveränderte Kopie des "
                                     "Kopfstands (kein abweichender Quelltext)")
                    continue
                if dateien:
                    rc, rot_v, dat_v, aus = _pytest(baum, dateien, abwahl)
                    if rc not in (0, 1, 2, 5):
                        meldungen.append(f"Alternative {name} verworfen: vorhandene Tests nicht "
                                         f"ausfuehrbar (Exit {rc})")
                        continue
                    # Je Test-ID: am Kopf bestanden, auf der Alternative nicht (rot, uebersprungen,
                    # xfail) = nicht bestaetigt; ein Skip gilt nie als gruen (Audit R3).
                    kaputt = sorted(((rot_v | dat_v) - rot_v0)
                                    | (bestanden0 - _bestanden(aus)))
                    if kaputt:
                        meldungen.append(f"Alternative {name} verworfen: vorhandene Tests am Kopf "
                                         "auf ihr nicht bestanden (rot oder übersprungen): "
                                         + ", ".join(kaputt))
                        continue
                kaputte_befehle = [b for b in args.beispiel_befehl or []
                                   if b not in befehle0 and not _befehl_ok(b, baum)]
                if kaputte_befehle:
                    meldungen.append(f"Alternative {name} verworfen: Beispiel-Befehl rot: "
                                     + ", ".join(kaputte_befehle))
                    continue
                rc, rot_a, dat_a, aus = _pytest(baum, pruefbar)
                if rc not in (0, 1, 2) or (rc == 2 and not (rot_a or dat_a)):
                    # Am Kopf liefen die neuen Tests; auf der Alternative sind sie nicht mehr
                    # sammelbar (Import-/Syntaxfehler der Alternative): keine gueltige Umsetzung.
                    meldungen.append(f"Alternative {name} verworfen: neue Tests nicht ausfuehrbar "
                                     f"(Exit {rc}): " + " ".join(aus.split())[-200:])
                    continue
                # Je neuem Test: gemessen nur, wenn bestanden oder rot; sonst (Skip, xfail) laut
                # "nicht gemessen" und ohne Verdacht (Audit R3).
                ok_a = _bestanden(aus)
                # Datei-Fehler ohne ID (Sammel-/Importfehler der Testdatei) messen nichts: alle
                # Tests der Datei gelten als nicht gemessen, nie als rot (Audit R8).
                sammel = {t for t in pruefbar if t.partition("::")[0] in dat_a}
                rot_t = _rot(pruefbar, rot_a, set()) - sammel
                gemessen = [t for t in pruefbar
                            if t not in sammel and (t in rot_t or _hat(ok_a, t))]
                for t in pruefbar:
                    if t in sammel:
                        meldungen.append(f"Test nicht gemessen auf Alternative {name}: {t} "
                                         "Sammelfehler der Testdatei, nicht ausgeführt")
                    elif t not in gemessen:
                        meldungen.append(f"Test nicht gemessen auf Alternative {name}: {t} "
                                         "übersprungen oder xfail, nicht bestanden")
                if not gemessen:
                    meldungen.append(f"Alternative {name} nicht gemessen: kein neuer Test "
                                     "gemessen (übersprungen, xfail oder Sammelfehler)")
                    continue
                gueltige += 1
                for t in sorted(rot_t):
                    satz = _satz_zu(saetze, t, pruefbar)
                    verdachte.append({"test": t, "alternative": name,
                                      "fundstelle": satz[0] if satz else None,
                                      "satz": satz[1] if satz else None,
                                      "ohne_filter": not dateien})
    if not gueltige:
        raise NotCheckable("keine gültige Alternative (oder alle Tests übersprungen): " + "; ".join(meldungen))
    return gueltige


# Exit 4 = Aufruf falsch (fehlende/unbekannte Option). Argparse endet sonst mit Exit 2 und fiele
# mit "Verdacht" zusammen. Wert 4: frei neben 0/2/3 (wie pytest: 4 = Aufruf-Fehler).
EXIT_AUFRUF = 4
# Roh-Ordner fuer unerkannte Modell-Ausgabe: `_runtime/` ist der Wegwerf-Ort (nicht versioniert).
ROH_ORDNER = SCRIPTS.parent / "_runtime" / "gegenprobe_roh"


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write(f"{self.prog}: Aufruf-Fehler: {message}\n")
        sys.exit(EXIT_AUFRUF)


def main(argv=None):
    parser = _Parser(description=__doc__)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    parser.add_argument("--repo", default=str(SCRIPTS.parent))
    parser.add_argument("--tests", nargs="+", required=True,
                        help="neue Tests: datei::[Klasse::]name")
    parser.add_argument("--alternative", action="append",
                        help="Ordner mit ersetzten Quelldateien (Repo-Pfade); wiederholbar")
    parser.add_argument("--quelle", action="append",
                        help="Quelldatei (Repo-Pfad), die ersetzt werden soll, auch wenn der PR "
                             "sie nicht aendert; wiederholbar")
    parser.add_argument("--bericht-file", dest="bericht_datei",
                        help="Bericht/Auftrag mit Rückverfolgungs-Zeilen (Anforderung, Saetze)")
    parser.add_argument("--beispiel-befehl", action="append",
                        help="Befehl, der auf einer gueltigen Alternative gruen sein muss; wiederholbar")
    parser.add_argument("--anzahl", type=int, default=ALTERNATIVEN_ANZAHL,
                        help="Alternativen bei Modell-Erzeugung (Standard %d, BAUCH)"
                        % ALTERNATIVEN_ANZAHL)
    parser.add_argument("--erzeuger-cli", default=ERZEUGER_CLI)
    parser.add_argument("--erzeuger-modell", default=ERZEUGER_MODELL)
    parser.add_argument("--erzeuger-grund", default=None,
                        help="Pflicht-Grund fuer ein Modell ohne routing-Freigabe (Adapter-Ausnahme).")
    parser.add_argument("--roh-ordner", dest="roh_ordner", default=str(ROH_ORDNER),
                        help="Ordner fuer die Rohausgabe unerkannter Modell-Erzeugung "
                             "(Standard _runtime/gegenprobe_roh)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    meldungen, verdachte = [], []
    gueltige = 0
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="gegenprobe-") as wurzel:
        try:
            gueltige = _auswerten(args, wurzel, meldungen, verdachte)
            if verdachte:
                code = 2
                message = (f"VERDACHT überspezifiziert ({len(verdachte)}), nur ein Hinweis, "
                           "kein Beweis; von Hand oder durch den Prüfer bestätigen")
                if any(v.get("ohne_filter") for v in verdachte):
                    message += " (ohne Korrektheitsfilter: keine vorhandenen Tests)"
            else:
                code = 0
                message = f"kein Verdacht auf {gueltige} gültigen Alternative(n)"
        except (NotCheckable, OSError, subprocess.SubprocessError) as exc:
            code, message = 3, f"nicht prüfbar: {exc}"
    payload = {"exit_code": code, "message": message, "verdachte": verdachte,
               "meldungen": meldungen, "dauer_s": round(time.monotonic() - start, 1)}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(message)
        for v in verdachte:
            zeile = f"  {v['test']} rot auf Alternative {v['alternative']}"
            if v["satz"]:
                zeile += f" | Rückverfolgung: {v['fundstelle']} | {v['satz']}"
            print(zeile)
        for m in meldungen:
            print("  Hinweis: " + m)
    return code


if __name__ == "__main__":
    for _strom in (sys.stdout, sys.stderr):
        _strom.reconfigure(encoding="utf-8")  # Meldungen mit Umlauten auch unter Windows lesbar
    sys.exit(main())
