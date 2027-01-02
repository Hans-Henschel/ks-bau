"""Der Waechter liest ausschliesslich Testquellen, nie Benutzerprofile."""
from pathlib import Path

import pytest

from scripts.testgate_klassen import finde_benutzerpfade

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="importiert _werkzeug_probe und Werkzeug-Tests fuer die echte Profilpfad-Sperre; deren Prozess-Start-Helfer gehoeren zum geprueften Aufrufpfad",
    zustaendig="ticket-3127",
)


@pytest.mark.schwer(
    warum_nicht_leichter="liest den echten Testbestand per AST; gemessen 22,25 s unter xdist-Last (#3127)",
    zustaendig="ticket-3127",
)
def test_bestand_hat_keine_unmarkierten_benutzerpfade():
    assert not (funde := finde_benutzerpfade(Path(__file__).resolve().parents[1])), "\n".join(funde)


def test_probe_marke_kommentar_und_importzeit(tmp_path):
    tests = tmp_path / "tests"
    tests.mkdir()
    probe = tests / "test_probe.py"
    probe.write_text("from pathlib import Path\ndef test_x():\n    return Path.home()\n", encoding="utf-8")
    assert "test_probe.py:3" in str(finde_benutzerpfade(tmp_path))
    probe.write_text("import pytest\nfrom pathlib import Path\n"
                     "@pytest.mark.nur_lokal('Konto')\ndef test_x():\n    return Path.home()\n", encoding="utf-8")
    assert not finde_benutzerpfade(tmp_path)
    probe.write_text("from pathlib import Path\nP = Path.home()\n", encoding="utf-8")
    assert "Zugriff zur Importzeit" in str(finde_benutzerpfade(tmp_path))
    probe.write_text("from pathlib import Path\ndef test_x():\n"
                     "    return Path.home()  # benutzerpfad-ok: Probe\n", encoding="utf-8")
    assert not finde_benutzerpfade(tmp_path)


@pytest.mark.parametrize("quelle,importzeit", [
    ("import os\nP = os.environ['HOME']\n", True),
    ("from pathlib import Path\ndef ort():\n    return Path.home()\n"
     "def weiter():\n    return ort()\nP = weiter()\n", True),
    ("from pathlib import Path\ndef test_x(p=Path.home()):\n    pass\n", True),
    ("from pathlib import Path\nclass TestX:\n    P = Path.home()\n", True),
    ("from pathlib import Path\n# benutzerpfad-ok: beliebig\nP = Path.home()\n", True),
    ("from pathlib import Path\ndef test_x():\n    return Path.home()\n", False),
    ("import os\ndef test_x():\n    return os.getenv('APPDATA')\n", False),
    ('from os.path import expanduser\nP = expanduser("~")\n', True),
    ('from os import environ\ndef test_x():\n    return open(environ["APPDATA"]+"/x")\n', False),
    ('from os import getenv\ndef test_x():\n    return getenv("HOME")\n', False),
    ('import os as system\ndef test_x():\n    return system.getenv("APPDATA")\n', False),
    ('import os as system\ndef test_x():\n    return system.environ["HOME"]\n', False),
    ('import os as system\nP = system.environ.get("USERPROFILE")\n', True),
    ('import os.path as paths\ndef test_x():\n    return paths.expanduser("~")\n', False),
])
def test_weitere_zugriffsformen(tmp_path, quelle, importzeit):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_probe.py").write_text(quelle, encoding="utf-8")
    funde = finde_benutzerpfade(tmp_path)
    assert funde
    assert ("Zugriff zur Importzeit" in "\n".join(funde)) is importzeit


@pytest.mark.parametrize("marke", [
    "pytestmark = pytest.mark.nur_lokal('Konto')\ndef test_x():\n    return Path.home()\n",
    "@pytest.mark.nur_lokal('Konto')\nclass TestX:\n    def test_x(self):\n        return Path.home()\n",
    "class TestX:\n    pytestmark = pytest.mark.nur_lokal('Konto')\n"
    "    def test_x(self):\n        return Path.home()\n",
])
def test_marke_gilt_auf_modul_klasse_und_test(tmp_path, marke):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_probe.py").write_text("import pytest\nfrom pathlib import Path\n" + marke, encoding="utf-8")
    assert not finde_benutzerpfade(tmp_path)


@pytest.mark.parametrize("pfad,erwartet", [
    (r"C:\Users\user\bin\pwsh.exe", True),  # benutzerpfad-ok: synthetische Vergleichsdaten
    ("c:/uSeRs/benutzer/bin/gitleaks.exe", True),  # benutzerpfad-ok: synthetische Vergleichsdaten
    (r"D:\uSeRs\user\bin\pwsh.exe", True),  # benutzerpfad-ok: synthetische Vergleichsdaten
    ("z:/USERS/benutzer/bin/gitleaks.exe", True),  # benutzerpfad-ok: synthetische Vergleichsdaten
    ("D:/UsersAndere/bin/pwsh.exe", False),
    ("C:/Program Files/PowerShell/pwsh.exe", False),
    ("C:/UsersAndere/bin/pwsh.exe", False),
])
def test_profilerkennung_ohne_dateizugriff(pfad, erwartet):
    from _werkzeug_probe import liegt_im_benutzerprofil
    assert liegt_im_benutzerprofil(pfad) is erwartet


@pytest.mark.parametrize("pfad,erwartet", [
    (r"E:\Konten\Probe\bin\pwsh.exe", True),
    ("e:/konten/probe", True),
    ("E:/Konten/ProbeAndere/pwsh.exe", False),
])
def test_profilerkennung_mit_userprofile(monkeypatch, pfad, erwartet):
    import _werkzeug_probe as probe

    monkeypatch.setenv("USERPROFILE", "E:/Konten/Probe")

    def verboten(*args, **kwargs):
        pytest.fail("Textvergleich darf keine Datei anfassen")

    monkeypatch.setattr(probe.Path, "open", verboten)
    monkeypatch.setattr(probe.Path, "stat", verboten)
    assert probe.liegt_im_benutzerprofil(pfad) is erwartet


@pytest.mark.parametrize("importe,marke", [
    ("from pytest import mark", "mark.nur_lokal"),
    ("import pytest as pt", "pt.mark.nur_lokal"),
])
def test_import_alias_marken(tmp_path, importe, marke):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_probe.py").write_text(
        importe + "\nfrom pathlib import Path\n@" + marke
        + "('Konto')\ndef test_x():\n    return Path.home()\n", encoding="utf-8")
    assert not finde_benutzerpfade(tmp_path)


@pytest.mark.parametrize("programm", ["pwsh", "pwsh_rueckfall", "gitleaks"])
@pytest.mark.parametrize("schalter", ["GITHUB_ACTIONS", "KS_NUR_LOKAL"])
def test_profil_path_treffer_wird_vor_oeffnen_und_start_gesperrt(monkeypatch, programm, schalter):
    import _werkzeug_probe as probe
    import sys

    monkeypatch.setattr(sys, "path", sys.path[:])
    from test_codex_disziplin_adapter import _pwsh
    from test_w8_starts_senken import echtes_gitleaks

    monkeypatch.setenv(schalter, "true" if schalter == "GITHUB_ACTIONS" else "1")
    monkeypatch.setattr(probe.shutil, "which", lambda name: None if programm == "pwsh_rueckfall" else f"C:/Users/user/bin/{name}.exe")  # benutzerpfad-ok: synthetischer PATH-Treffer, Oeffnen/Start verboten

    def verboten(*args, **kwargs):
        pytest.fail("Profil-Datei wurde geoeffnet oder gestartet")

    monkeypatch.setattr(probe.Path, "open", verboten)
    monkeypatch.setattr(probe.subprocess, "run", verboten)
    probe.werkzeug_startet.cache_clear()
    try:
        with pytest.raises(pytest.skip.Exception, match="bewusst: nur_lokal"):
            if programm.startswith("pwsh"):
                _pwsh()
            else:
                echtes_gitleaks.__wrapped__()
    finally:
        probe.werkzeug_startet.cache_clear()


@pytest.mark.parametrize("marke,geschuetzt", [
    ("@pytest.mark.parametrize('x', [pytest.param(1, marks=pytest.mark.nur_lokal), 2])\n", False),
    ("@pytest.mark.parametrize('x', [pytest.param(1, marks=pytest.mark.nur_lokal), 2])\n"
     "@pytest.mark.nur_lokal('ganzes Konto')\n", True),
    ("pytestmark = [pytest.mark.schwer, pytest.mark.nur_lokal('Konto')]\n", True),
    ("pytestmark = pytest.mark.parametrize('x', [pytest.param(1, marks=pytest.mark.nur_lokal), 2])\n", False),
    ("@andere_funktion(pytest.mark.nur_lokal)\n", False),
])
def test_parameter_marke_schuetzt_nicht_den_ganzen_scope(tmp_path, marke, geschuetzt):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_probe.py").write_text(
        "import pytest\nfrom pathlib import Path\n" + marke
        + "def test_x(x):\n    return Path.home()\n", encoding="utf-8")
    funde = finde_benutzerpfade(tmp_path)
    assert bool(funde) is not geschuetzt
    if not geschuetzt:
        assert "tests/test_probe.py:" in funde[0]
        assert "Marke nur_lokal" in funde[0]


@pytest.mark.parametrize("zugriff", [
    'Path("C:/Users/name/datei").read_text()',
    'P = Path("C:/Users/name/datei")\nP.read_bytes()',
    'P = "C:/Users/name/datei"\nopen(P)',
    'def lesen():\n    return Path("C:/Users/name/datei").read_text()\nlesen()',
    'class TestX:\n    P = Path("C:/Users/name/datei").exists()',
    'def test_x(p=Path("C:/Users/name/datei").read_text()):\n    pass',
])
def test_marke_schuetzt_nicht_vor_literal_lesezugriff_beim_import(tmp_path, zugriff):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_probe.py").write_text(
        "import pytest\nfrom pathlib import Path\n"
        "pytestmark = pytest.mark.nur_lokal('Konto')\n" + zugriff + "\n",
        encoding="utf-8")
    funde = finde_benutzerpfade(tmp_path)
    assert any("tests/test_probe.py:" in f and "Zugriff zur Importzeit" in f for f in funde)


@pytest.mark.parametrize("koerper", [
    'P = Path("C:/Users/name/datei")',
    'def test_x():\n    return Path("C:/Users/name/datei").read_text()',
    '@pytest.fixture\ndef konto():\n    return Path("C:/Users/name/datei").read_text()',
])
def test_markiertes_literal_ohne_importzeit_lesezugriff_ist_erlaubt(tmp_path, koerper):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_probe.py").write_text(
        "import pytest\nfrom pathlib import Path\n"
        "pytestmark = pytest.mark.nur_lokal('Konto')\n" + koerper + "\n",
        encoding="utf-8")
    assert not finde_benutzerpfade(tmp_path)
