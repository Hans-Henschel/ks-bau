"""#3236 E7: kein Gruen ohne wirklich ausgefuehrten Test.

Naechster vorhandener Test: test_pytest_exit_5_zaehlt_als_rot prueft nur
Exit 5. Hier wird insbesondere Exit 0 bei ausschliesslich Skips abgewiesen,
ueber beide echten Aufrufwege, ohne die gemeinsame Pruefung zu ersetzen.
"""
import io
import json
import subprocess
import sys
from contextlib import nullcontext

import pytest

import ticket_sitzung as ts
import graph_prototype_w_graph2 as gp
from start_hilfe import flags_verborgen

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 3 verlangt echte Wegwerf-Projekte: geprueft wird der echte Testlauf "
                         "als Kindprozess (Pipe, cwd, Ausgabe-Kodierung, Zaehlung); ein Ersatz prueft diesen Weg nicht",
    zustaendig="#3236 #3390",
)


@pytest.mark.parametrize("ausgabe, anzahl", [
    ("Test Files  4 passed (4)\nTests  22 passed (22)", 22),
    ("Test Files  4 skipped (4)\nTests  22 skipped (22)", 0),
    ("Test Files  1 passed | 3 skipped (4)\nTests  1 passed | 21 skipped (22)", 1),
    ("Tests  2 passed | 1 failed | 7 skipped (10)", 3),
    ("Tests  1 passed | 2 xfailed | 3 xpassed (6)", 1),
    ("Tests  22 passed (22)\nTests  22 skipped (22)", 0),
    ("2 passed, 1 skipped in 0.10s", 2),
    ("3 skipped in 0.05s", 0),
    ("===== 3 skipped in 0.05s =====", 0),
    ("== 1 passed, 2 failed, 3 xfailed, 4 xpassed, 5 skipped in 0.10s ==", 10),
    ("No test files found, exiting with code 1", None),
    ("22 tests collected in 0.10s", None),
    ("Build fertig in 2.3s", None),
    ("", None),
    ("\x1b[32mTests  22 passed (22)\x1b[0m", 22),
    ("\x1b[33m3 skipped in 0.05s\x1b[0m", 0),
])
def test_parser(ausgabe, anzahl):
    assert ts._fremd_anzahl_ausgabe(ausgabe) == anzahl


@pytest.fixture
def prozessgrenze(monkeypatch):
    """Nur Prozessgrenze absichern: 120s aus H6, Haenger wird roter Test.

    Produktiv bleibt der Lauf ohne Zeitlimit. V1/V4: echte Unterprozesse sind
    hier das Testobjekt (pytest-Ausgabe, Pipes und cwd), kein main()-Ersatz.
    Koordination wird isoliert, damit kein globaler CPU-Zustand den Test lenkt.
    """
    from subprocess import run as echt_run, Popen as echt_popen
    class Aufrufe(list):
        stdin = subprocess.DEVNULL

        def __init__(self):
            super().__init__()
            self.kinder = []

    aufrufe = Aufrufe()

    def run(*args, **kwargs):
        kwargs.setdefault("timeout", 120)
        kwargs.setdefault("stdin", subprocess.DEVNULL)
        flags = kwargs.pop("creationflags", 0)
        return echt_run(*args, **kwargs, creationflags=flags_verborgen(flags))

    def popen(*args, **kwargs):
        kwargs.setdefault("stdin", aufrufe.stdin)
        flags = kwargs.pop("creationflags", 0)
        prozess = echt_popen(*args, **kwargs, creationflags=flags_verborgen(flags))
        aufrufe.append(args[0])
        aufrufe.kinder.append(prozess)
        return prozess

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(gp.startkoordination, "einlass", lambda *a, **k: nullcontext())
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    # Der Live-Pipe-Leser wird durch pytest-timeout begrenzt, nicht wait().
    return aufrufe


def projekt(ordner, befehl, **felder):
    (ordner / ts.PROJEKT_DATEI).write_text(
        json.dumps(dict(test=befehl, **felder)), encoding="utf-8")


def pruefen(weg, ordner):
    if weg == "landen":
        mangel = ts._fremd_tests(ordner)
        return mangel is None, mangel or "", None
    ergebnis = gp._test_node_projekt({}, ordner, "test-sha")
    assert ergebnis["test_commit_sha"] == "test-sha"
    return (ergebnis["test_returncode"] == 0,
            "\n".join(ergebnis["test_output_tail"]), ergebnis["test_gelaufen_anzahl"])


@pytest.mark.timeout(120)
@pytest.mark.parametrize("weg", ["landen", "graph"])
@pytest.mark.parametrize("fall, gruen, zahl, meldung", [
    ("leer", False, 0, "Exit 5"),
    ("skip", False, 0, "0 Tests ausgeführt"),
    ("laeuft", True, 1, ""),
])
def test_echter_pytest_lauf(tmp_path, prozessgrenze, capsys, weg, fall, gruen, zahl, meldung):
    projekt(tmp_path, ["python", "-m", "pytest", "-q", "tests"])
    tests = tmp_path / "tests"
    tests.mkdir()
    if fall != "leer":
        inhalt = ("import pytest\n@pytest.mark.skip(reason='absichtlich')\n"
                  if fall == "skip" else "")
        (tests / "test_probe.py").write_text(
            inhalt + "def test_probe():\n    assert True\n", encoding="utf-8")
    ok, text, anzahl = pruefen(weg, tmp_path)
    assert ok is gruen, text
    assert meldung in text
    assert len(prozessgrenze) == 1, "Tests laufen genau einmal"
    if weg == "graph":
        assert anzahl == zahl
    elif gruen:
        assert "Projekt-Testlauf: 1 Tests ausgeführt" in capsys.readouterr().out


@pytest.mark.timeout(120)
@pytest.mark.parametrize("weg", ["landen", "graph"])
@pytest.mark.parametrize("ausgabe, erwartet", [("Ergebnis 99\n1", True), ("0", False),
                                                ("-1", False), ("unbekannt", False)])
def test_zaehlbefehl(tmp_path, prozessgrenze, weg, ausgabe, erwartet):
    projekt(tmp_path, ["python", "-c", "print('unbekannt')"],
            test_zaehlen=["python", "-c",
                          "from pathlib import Path; assert Path('ks-projekt.json').is_file(); "
                          "print(%r)" % ausgabe])
    befehl, mangel = ts._fremd_zaehlbefehl(tmp_path)
    assert mangel is None and befehl[0] == sys.executable
    ok, text, anzahl = pruefen(weg, tmp_path)
    assert ok is erwartet, text
    assert len(prozessgrenze) == 2
    if not erwartet:
        assert "ABBRUCH" in text
    if weg == "graph" and erwartet:
        assert anzahl == 1


@pytest.mark.parametrize("weg", ["landen", "graph"])
@pytest.mark.parametrize("wert", [None, [], "python -c pass", ["python", 3], [""], ["bad\0program"]])
def test_zaehlfeld_ungueltig(tmp_path, weg, wert):
    projekt(tmp_path, ["python", "-c", "raise AssertionError('darf nicht laufen')"],
            test_zaehlen=wert)
    ok, text, _ = pruefen(weg, tmp_path)
    assert not ok and "Feld `test_zaehlen`" in text


@pytest.mark.timeout(120)
@pytest.mark.parametrize("weg", ["landen", "graph"])
def test_unbekannte_ausgabe_ist_rot(tmp_path, prozessgrenze, weg):
    projekt(tmp_path, ["python", "-c", "print('ok')"])
    ok, text, anzahl = pruefen(weg, tmp_path)
    assert not ok and "nicht erkennbar" in text and "test_zaehlen" in text
    assert anzahl is None and len(prozessgrenze) == 1


@pytest.mark.timeout(120)
@pytest.mark.parametrize("weg", ["landen", "graph"])
def test_roter_lauf_startet_keine_zaehlung(tmp_path, prozessgrenze, weg):
    projekt(tmp_path, ["python", "-c", "import sys; print('Fehlerbeleg'); sys.exit(7)"],
            test_zaehlen=["python", "-c", "raise AssertionError('darf nicht laufen')"])
    ok, text, _ = pruefen(weg, tmp_path)
    assert not ok and "Exit 7" in text and len(prozessgrenze) == 1
    if weg == "graph":
        assert "Fehlerbeleg" in text


@pytest.mark.timeout(120)
@pytest.mark.parametrize("weg", ["landen", "graph"])
@pytest.mark.parametrize("ausgabe, zahl", [("3 skipped in 0.05s", 0),
                                         ("1 passed in 0.05s", 1)])
def test_erkannte_zahl_startet_keine_zaehlung(tmp_path, prozessgrenze, weg, ausgabe, zahl):
    """Naechster Test: test_roter_lauf_startet_keine_zaehlung deckt nur Exit != 0.

    Hier darf auch Exit 0 eine erkannte Zahl nicht durch den Zusatzbefehl ersetzen.
    """
    projekt(tmp_path, ["python", "-c", "print(%r)" % ausgabe],
            test_zaehlen=["python", "-c", "print(1)"])
    ok, text, anzahl = pruefen(weg, tmp_path)
    assert ok is (zahl > 0), text
    if zahl == 0:
        assert "0 Tests ausgeführt" in text
    assert len(prozessgrenze) == 1, "Erkannte Zahl: Zaehlbefehl darf nicht starten"
    if weg == "graph":
        assert anzahl == zahl


@pytest.mark.timeout(120)
@pytest.mark.parametrize("weg", ["landen", "graph"])
@pytest.mark.parametrize("stdout, gruen", [("0", False), ("1", True)])
def test_zaehlung_nur_stdout(tmp_path, prozessgrenze, capsys, weg, stdout, gruen):
    """Naechster Test: test_zaehlbefehl hat keine widersprechende stderr-Zahl.

    Unbekannte Testausgabe nutzt weiter den Fluchtweg; Warnungen zaehlen nie mit.
    """
    projekt(tmp_path, ["python", "-c", "print('unbekannt')"],
            test_zaehlen=["python", "-c",
                          "import sys; print(%r); print('Warnung 1', file=sys.stderr)" % stdout])
    ok, text, anzahl = pruefen(weg, tmp_path)
    assert ok is gruen, text
    assert len(prozessgrenze) == 2
    assert "Warnung 1" in capsys.readouterr().out
    if not gruen:
        assert "0 Tests ausgeführt" in text
    if weg == "graph":
        assert anzahl == int(stdout)


@pytest.mark.timeout(120)
@pytest.mark.parametrize("zaehlen", [False, True])
def test_fremdausgabe_cp1252(tmp_path, prozessgrenze, monkeypatch, zaehlen):
    """Naechster Test: test_zaehlung_nur_stdout prueft keine Ausgabekodierung.

    Echte ungueltige UTF-8-Bytes duerfen weder Live-Ausgabe noch Zaehler abbrechen.
    V1/V4: Kindprozess und echte cp1252-Pipe sind hier die gepruefte Systemgrenze.
    """
    roh = io.BytesIO()
    strom = io.TextIOWrapper(roh, encoding="cp1252", errors="surrogateescape")
    monkeypatch.setattr(sys, "stdout", strom)
    byte_ausgabe = "import os; os.write(1, b'\\xfc\\n')"
    felder = {}
    if zaehlen:
        felder["test_zaehlen"] = ["python", "-c", byte_ausgabe + "; print(0)"]
    projekt(tmp_path, ["python", "-c", byte_ausgabe] if not zaehlen
            else ["python", "-c", "print('unbekannt')"], **felder)
    mangel = ts._fremd_tests(tmp_path)
    assert mangel is not None
    assert ("0 Tests ausgeführt" if zaehlen else "nicht erkennbar") in mangel
    strom.flush()
    assert b"\\ufffd" in roh.getvalue(), "Unkodierbare Ausgabe bleibt als Escape sichtbar"
    assert len(prozessgrenze) == (2 if zaehlen else 1)


@pytest.mark.timeout(120)
def test_landung_zeigt_ausgabe_vor_prozessende(tmp_path, prozessgrenze, monkeypatch):
    """Naechster Test: test_echter_pytest_lauf zaehlt Starts, nicht Live-Ausgabe.

    Das Kind wartet auf die Bestaetigung seines sichtbaren Texts, ohne sleep.
    H6: 120s pytest-Deckel wie in prozessgrenze; stdin ist nur Test-Handschlag.
    V1/V4: echte Pipe statt vorgefertigter Prozessausgabe.
    """
    prozessgrenze.stdin = subprocess.PIPE

    def kein_run(*args, **kwargs):
        pytest.fail("Live-Testlauf darf nicht bis subprocess.run puffern")

    class Sichtbar(io.StringIO):
        bestaetigt = False

        def write(self, text):
            geschrieben = super().write(text)
            if text.strip() == "LIVE-PROBE":
                kind = prozessgrenze.kinder[0]
                assert kind.poll() is None, "Ausgabe erst nach Prozessende sichtbar"
                kind.stdin.write("sichtbar\n")
                kind.stdin.flush()
                self.bestaetigt = True
            return geschrieben

    strom = Sichtbar()
    monkeypatch.setattr(subprocess, "run", kein_run)
    monkeypatch.setattr(sys, "stdout", strom)
    projekt(tmp_path, ["python", "-c",
                      "import sys; print('LIVE-PROBE', flush=True); "
                      "assert sys.stdin.readline() == 'sichtbar\\n'; "
                      "print('1 passed in 0.01s')"])
    try:
        assert ts._fremd_tests(tmp_path) is None
        assert strom.bestaetigt
        assert len(prozessgrenze) == 1
    finally:
        for kind in prozessgrenze.kinder:
            if kind.poll() is None:
                kind.kill()
            kind.wait(timeout=120)
            kind.stdin.close()
