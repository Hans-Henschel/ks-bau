"""Abnahmeproben für die konto-unabhängigen Tests aus Ticket 3127."""

import ast
import builtins
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import sys
import io
import tokenize

import pytest
from scripts.start_hilfe import verborgen_kwargs


ROOT = Path(__file__).resolve().parents[1]
# B4-Annahmen: subprocess.run wird über das Modul aufgerufen; erste_startbare
# gibt den startbaren Kandidaten unverändert zurück. An den Bauer weitergeben.
# Fund-Vertrag: str(funde) enthält Datei:Zeile und bei Benutzerpfaden den
# Ausweg nur_lokal oder benutzerpfad-ok; auch Importzeit-Funde nennen Datei:Zeile.
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte pytest-Kindläufe für Hook und Welt-Verbraucher",
    zustaendig="ticket-3127",
)


def _probe():
    spec = importlib.util.spec_from_file_location("werkzeug_probe_3127", ROOT / "tests" / "_werkzeug_probe.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _kind_pytest(datei, env, *args):
    # V1: Der pytest-Hook muss in einem frischen pytest-Prozess laufen.
    config = datei.parent / "pytest.ini"
    config.write_text("[pytest]\n", encoding="utf-8")
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-c", str(config), str(datei), "-q", "-rs", "-p", "no:cacheprovider", *args],
        cwd=datei.parent, env=env, stdin=subprocess.DEVNULL, capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=840,
        **verborgen_kwargs(),
    )


def _umgebung(monkeypatch, tmp_path):
    monkeypatch.setenv("PYTHONUTF8", "1")
    monkeypatch.setenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "leer"))
    # tests vor ROOT: "-p conftest" muss tests/conftest.py laden, nicht das Wurzel-conftest.py (GL-17, #3458)
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join((str(ROOT / "tests"), str(ROOT))))
    return os.environ.copy()


def _testdatei(tmp_path, text):
    ordner = tmp_path / "tests"
    ordner.mkdir(exist_ok=True)
    datei = ordner / "test_probe.py"
    datei.write_text(text, encoding="utf-8")
    return datei


def _funde(wurzel):
    from scripts.testgate_klassen import finde_benutzerpfade
    return finde_benutzerpfade(wurzel)


def _enthaelt_pfad(args, pfad):
    elemente = args if isinstance(args, (list, tuple)) else [args]
    return any(str(pfad) in str(element) for element in elemente)


@pytest.mark.parametrize("als_liste", [True, False])
def test_b4_attrappe_argumentformen(tmp_path, als_liste):
    for name in ("kaputt.exe", "haengt.exe"):
        pfad = tmp_path / name
        args = [str(pfad), "--version"] if als_liste else str(pfad)
        assert _enthaelt_pfad(args, pfad)


def test_b1_nicht_lesbar(monkeypatch, tmp_path):
    probe = _probe()
    datei = tmp_path / "pi.exe"
    datei.touch()
    original = Path.open
    original_open = builtins.open

    def verweigern(self, *args, **kwargs):
        if self == datei:
            raise PermissionError("gesperrt")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", verweigern)
    def eingebaut_verweigern(pfad, *args, **kwargs):
        if isinstance(pfad, (str, os.PathLike)) and Path(pfad) == datei:
            raise PermissionError("gesperrt")
        return original_open(pfad, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", eingebaut_verweigern)
    assert probe.werkzeug_startet(datei) == (False, "nicht lesbar")


def test_b1_runner_ueberspringt_vor_zugriff(monkeypatch, tmp_path):
    datei = _testdatei(tmp_path, "import pytest\n@pytest.mark.nur_lokal('Pi')\ndef test_pi():\n    raise PermissionError('Datei angefasst')\n")
    env = _umgebung(monkeypatch, tmp_path)
    env["GITHUB_ACTIONS"] = "true"
    ergebnis = _kind_pytest(datei, env, "-p", "conftest")
    ausgabe = ergebnis.stdout + ergebnis.stderr
    assert ergebnis.returncode == 0, ausgabe
    assert "bewusst: nur_lokal" in ausgabe and "1 skipped" in ausgabe


def test_b2_marke_kommentar_und_bestand(tmp_path):
    datei = _testdatei(tmp_path, "from pathlib import Path\ndef test_x():\n    return Path.home() / '.x'\n")
    funde = _funde(tmp_path)
    assert re.search(r"test_probe\.py[\"']?:3\b", str(funde))
    assert "nur_lokal" in str(funde) or "benutzerpfad-ok" in str(funde)
    datei.write_text("from pathlib import Path\nimport pytest\n@pytest.mark.nur_lokal('Konto')\ndef test_x():\n    return Path.home() / '.x'\n", encoding="utf-8")
    assert not _funde(tmp_path)
    datei.write_text("from pathlib import Path\ndef test_x():\n    return Path.home() / '.x'  # benutzerpfad-ok: Probe\n", encoding="utf-8")
    assert not _funde(tmp_path)
    assert not _funde(ROOT)


def test_b3_drei_bewusste_skips(monkeypatch, tmp_path):
    datei = _testdatei(tmp_path, "import pytest\npytestmark = pytest.mark.nur_lokal('Probe')\ndef test_a(): pass\ndef test_b(): pass\ndef test_c(): pass\n")
    env = _umgebung(monkeypatch, tmp_path)
    env["KS_NUR_LOKAL"] = "1"
    ergebnis = _kind_pytest(datei, env, "-p", "conftest")
    ausgabe = ergebnis.stdout + ergebnis.stderr
    assert ergebnis.returncode == 0, ausgabe
    assert "3 skipped" in ausgabe
    assert re.search(r"SKIPPED\s+\[3\].*?:\s*bewusst: nur_lokal", ausgabe)
    assert "nur_lokal: 3 Tests bewusst übersprungen" in ausgabe


def test_b3_lokal_ohne_schalter_laeuft(monkeypatch, tmp_path):
    datei = _testdatei(tmp_path, "import pytest\n@pytest.mark.nur_lokal('Probe')\ndef test_x(): pass\n")
    env = _umgebung(monkeypatch, tmp_path)
    env.pop("GITHUB_ACTIONS", None)
    env.pop("KS_NUR_LOKAL", None)
    ergebnis = _kind_pytest(datei, env, "-p", "conftest")
    ausgabe = ergebnis.stdout + ergebnis.stderr
    assert ergebnis.returncode == 0 and "1 passed" in ausgabe and "skipped" not in ausgabe, ausgabe


def test_b4_startzustaende_und_auswahl(monkeypatch, tmp_path):
    probe = _probe()
    gut, kaputt, haengt = (tmp_path / name for name in ("gut.exe", "kaputt.exe", "haengt.exe"))
    for datei in (gut, kaputt, haengt):
        datei.touch()

    def starten(args, **kwargs):
        assert kwargs["timeout"] == 30
        if _enthaelt_pfad(args, kaputt):
            raise PermissionError("gesperrt")
        if _enthaelt_pfad(args, haengt):
            raise subprocess.TimeoutExpired(args, 30)
        return subprocess.CompletedProcess(args, 0, stdout=b"", stderr=b"")

    monkeypatch.setattr(subprocess, "run", starten)
    assert probe.werkzeug_startet(gut)[0] is True
    assert probe.werkzeug_startet(tmp_path / "fehlt.exe") == (False, "nicht gefunden")
    ok, grund = probe.werkzeug_startet(kaputt)
    assert not ok and grund.startswith("nicht startbar:")
    assert probe.werkzeug_startet(haengt) == (False, "Zeitgrenze 30 s")
    assert probe.erste_startbare((kaputt, gut))[0] == gut
    pfad, grund = probe.erste_startbare((kaputt, haengt))
    assert pfad is None and "kaputt" in str(grund) and "haengt" in str(grund)


def _welt_lauf(env):
    faelle = [
        "test_schlank_w2_landung.py::test_beispiel_11_nachzug_nach_fremdem_merge_bricht_bei_dirty_ab",
        "test_schlank_w2b.py::test_doppelpr_fall5_verschiedene_zweige_warten_nicht_aufeinander",
        "test_schlank_w2c.py::test_g_nicht_erhaeltlich_nach_gruenem_gate_blockt_ohne_merge",
        "test_beispiele_w_abbau_4c.py::test_beispiel_1_ohne_schalter_landet_ueber_den_pr",
        "test_w6_doppelpr_beispiele.py::test_beispiel_24_zwei_gleichzeitige_laeufe_nutzen_einen_pr",
        "test_w6_w5_beispiele.py::test_beispiel_17_keine_ruleset_regel_pr_landung",
        "test_testbau_w3_beispiele.py::test_beispiel_7_welt_wird_nicht_je_test_neu_gebaut",
        "test_testbau_w3_beispiele.py::test_beispiel_8_tests_bleiben_getrennt",
    ]
    # V1: Die Verbraucher müssen mit der Kindprozess-Umgebung ausgeführt werden.
    lauf = subprocess.run([sys.executable, "-m", "pytest", f"--rootdir={ROOT}", *[f"tests/{name}" for name in faelle], "-v", "-rs", "-p", "no:cacheprovider"], cwd=ROOT, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=840, **verborgen_kwargs())
    text = lauf.stdout + lauf.stderr
    assert lauf.returncode == 0, text
    for fall in faelle:
        zeilen = [z for z in text.splitlines() if f"tests/{fall}" in z and (" PASSED " in z or " SKIPPED " in z or " FAILED " in z)]
        assert zeilen and all(" PASSED " in z for z in zeilen), text


def test_b7_welt_leerer_ordner(monkeypatch, tmp_path):
    (tmp_path / "leer").mkdir()
    _welt_lauf(_umgebung(monkeypatch, tmp_path))


def test_b7_welt_ohne_variable(monkeypatch, tmp_path):
    env = _umgebung(monkeypatch, tmp_path)
    env.pop("LOCALAPPDATA", None)
    _welt_lauf(env)


def test_b7_fixture_code_ohne_localappdata():
    for name in ("test_schlank_w2_landung.py", "test_testbau_w3_beispiele.py"):
        quelle = (ROOT / "tests" / name).read_text(encoding="utf-8")
        baum = ast.parse(quelle)
        docstrings = {(n.body[0].lineno, n.body[0].col_offset) for n in ast.walk(baum)
                      if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                      and ast.get_docstring(n, clean=False) is not None}
        for token in tokenize.generate_tokens(io.StringIO(quelle).readline):
            if token.type != tokenize.COMMENT and token.start not in docstrings:
                assert "LOCALAPPDATA" not in token.string, f"{name}:{token.start[0]}"


def test_b8_importzeit_und_verlagerung(tmp_path):
    datei = _testdatei(tmp_path, "from pathlib import Path\nimport pytest\npytestmark = pytest.mark.nur_lokal('Konto')\nP = Path.home()\n")
    fund = str(_funde(tmp_path))
    assert "Zugriff zur Importzeit" in fund and re.search(r"test_probe\.py[\"']?:4\b", fund)
    datei.write_text("from pathlib import Path\nimport pytest\ndef ort():\n    return Path.home()\nP = ort()\n", encoding="utf-8")
    assert "Zugriff zur Importzeit" in str(_funde(tmp_path))
    datei.write_text("from pathlib import Path\nimport pytest\n@pytest.mark.nur_lokal('Konto')\ndef test_x():\n    return Path.home()\n", encoding="utf-8")
    assert not _funde(tmp_path)


def test_b8_ungueltige_und_unlesbare_datei(monkeypatch, tmp_path):
    datei = _testdatei(tmp_path, "def kaputt(:\n")
    assert "test_probe.py" in str(_funde(tmp_path))
    datei.write_text("def test_ok(): pass\n", encoding="utf-8")
    def sperre(original):
        def verweigern(pfad, *args, **kwargs):
            if isinstance(pfad, (str, os.PathLike)) and Path(pfad) == datei:
                raise PermissionError("gesperrt")
            return original(pfad, *args, **kwargs)
        return verweigern

    for objekt, name in ((Path, "read_text"), (Path, "read_bytes"), (Path, "open"),
                         (builtins, "open"), (tokenize, "open")):
        monkeypatch.setattr(objekt, name, sperre(getattr(objekt, name)))
    assert "test_probe.py" in str(_funde(tmp_path))


@pytest.mark.parametrize("leer", [False, True])
def test_b8_waechter_ohne_umgebung_und_prozess(monkeypatch, leer):
    for name in ("HOME", "USERPROFILE", "LOCALAPPDATA"):
        if leer:
            monkeypatch.setenv(name, "")
        else:
            monkeypatch.delenv(name, raising=False)

    def verboten(*args, **kwargs):
        raise AssertionError("Wächter darf kein Programm starten")

    monkeypatch.setattr(subprocess, "run", verboten)
    monkeypatch.setattr(subprocess, "Popen", verboten)
    assert not _funde(ROOT)
