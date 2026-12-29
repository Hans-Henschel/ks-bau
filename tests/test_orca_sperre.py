"""#5982: echte subprocess-/pytest-Wege mit harmlosen Ersatzprogrammen.

V1-Abweichung: isolierte pytest-Kinder sind noetig, um rote Abbau-Berichte
nach verschluckter Ausnahme zu pruefen, ohne die eigene Sitzung rot zu machen.
H6: 30 s Deckel je kurzer Kind-Sitzung, stdin=DEVNULL; keine Last-Wartezeit.
"""
import os
from pathlib import Path
import subprocess
import sys

import pytest

from _orca_sperre import launcher_anlegen


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Roter pytest-Abbau und geerbte Prozessumgebung brauchen isolierte Interpreter.",
    zustaendig="ticket-5982",
)


@pytest.fixture(scope="session")
def orca_probe(tmp_path_factory):
    ordner = tmp_path_factory.mktemp("orca-probe")
    marker = ordner / "echt-gestartet"
    echt = launcher_anlegen(ordner / "echt", f"from pathlib import Path\nPath({str(marker)!r}).touch()\n")
    fake_marker = ordner / "attrappe-gestartet"
    fake = launcher_anlegen(ordner / "attrappe", f"from pathlib import Path\nPath({str(fake_marker)!r}).touch()\n")
    lokal = ordner / "localdata"
    installation = launcher_anlegen(lokal / "Programs" / "orca" / "resources" / "bin",
                                    f"from pathlib import Path\nPath({str(marker)!r}).touch()\n")
    return echt, marker, fake, fake_marker, lokal, installation


def sitzung(tmp_path, orca_probe, code):
    echt, marker, fake, fake_marker, lokal, installation = orca_probe
    # Nur die drei echten Sperr-Einstiege des Repo-conftest laden. Auf dem alten
    # Stand fehlen sie: derselbe Verhaltenstest laeuft dann ungeschuetzt rot,
    # aber ausschliesslich gegen das harmlose, selbst erzeugte Programm.
    quelle = Path(__file__).with_name("conftest.py")
    (tmp_path / "conftest.py").write_text(
        "import importlib.util, sys\n"
        f"s = importlib.util.spec_from_file_location('_probe_conftest', {str(quelle)!r})\n"
        "m = importlib.util.module_from_spec(s)\nsys.modules[s.name] = m\ns.loader.exec_module(m)\n"
        "for name in ('pytest_configure', 'pytest_unconfigure', 'pytest_runtest_makereport'):\n"
        "    if hasattr(m, name): globals()[name] = getattr(m, name)\n", encoding="utf-8")
    (tmp_path / "test_probe.py").write_text(
        "import os, subprocess, sys\n"
        f"ECHT = {str(echt)!r}\nFAKE = {str(fake)!r}\nINSTALLATION = {str(installation)!r}\n"
        "def test_probe():\n" + "\n".join("    " + zeile for zeile in code.splitlines()) + "\n",
        encoding="utf-8")
    env = dict(os.environ, PATH=str(echt.parent) + os.pathsep + os.environ["PATH"],
               KS_ORCA_BIN=str(echt), LOCALAPPDATA=str(lokal), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    ergebnis = subprocess.run([sys.executable, "-m", "pytest", "-q", "--confcutdir", str(tmp_path),
                              str(tmp_path / "test_probe.py")],
                             env=env, cwd=tmp_path, stdin=subprocess.DEVNULL,
                             capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert not marker.exists(), "Das als echt eingestufte harmlose Orca wurde erreicht"
    return ergebnis, fake_marker


@pytest.mark.parametrize("aufruf", ["subprocess.run([ECHT], check=True)",
                                      "subprocess.Popen(['orca']).wait()",
                                      "subprocess.run([os.environ['KS_ORCA_BIN']])",
                                      "subprocess.run(['orca.cmd'])",
                                      "subprocess.run([INSTALLATION])",
                                      "subprocess.run(['orca'], env={'PATH': ''})"])
def test_direkter_start_bricht_laut_ab(tmp_path, orca_probe, aufruf):
    # Naechster: test_reihenfolge_fenster_innen_gitleaks_aussen_in_der_echten_sitzung;
    # neu: Orca erreicht niemals CreateProcess, mit Test/Programm/Argumenten im Fehler.
    p, _ = sitzung(tmp_path, orca_probe, aufruf)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "RuntimeError: ORCA-SPERRE" in p.stdout
    assert "test_probe" in p.stdout and "Programm=" in p.stdout and "Argumente=" in p.stdout


def test_verschluckter_start_macht_test_rot(tmp_path, orca_probe):
    # Naechster: _gitleaks_attrappe_fuer_welten; neu: gefangene Orca-Ausnahme bleibt rot.
    p, _ = sitzung(tmp_path, orca_probe,
                  "try:\n    subprocess.run(['orca'])\nexcept Exception:\n    pass")
    assert p.returncode == 1, p.stdout + p.stderr
    assert "1 passed, 1 error" in p.stdout
    assert "ORCA-SPERRE" in p.stdout


@pytest.mark.parametrize("befehl", ["['orca']", "[__import__('os').environ['KS_ORCA_BIN']]"])
def test_kindprozess_erreicht_orca_nicht(tmp_path, orca_probe, befehl):
    # Naechster: test_nicht_windows_ersetzt_nichts; neu: geerbter PATH hat eine echte
    # EXE-Sperre, auch der Kindversuch faerbt den verursachenden Test im Abbau rot.
    p, _ = sitzung(tmp_path, orca_probe,
                  "p = subprocess.run([sys.executable, '-c', \"import subprocess; "
                  f"p=subprocess.run({befehl}, capture_output=True, text=True); "
                  "print(p.stderr); raise SystemExit(p.returncode)\"], "
                  "stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)\n"
                  "assert p.returncode == 97, p.stdout + p.stderr\n"
                  "assert 'ORCA-SPERRE' in p.stdout")
    assert p.returncode == 1, p.stdout + p.stderr
    assert "1 passed, 1 error" in p.stdout, p.stdout + p.stderr
    assert "ORCA-SPERRE" in p.stdout


def test_attrappe_laeuft_unveraendert(tmp_path, orca_probe):
    # Naechster: test_3202_ende_rechner_raeumt_nur_am_razer_und_schliesst;
    # neu: nackter Orca-Name darf eine eigene Attrappe im Testordner starten.
    p, marker = sitzung(tmp_path, orca_probe,
                        "os.environ['PATH'] = os.path.dirname(FAKE) + os.pathsep + os.environ['PATH']\n"
                        "p = subprocess.run(['orca'], stdin=subprocess.DEVNULL, timeout=30)\n"
                        "assert p.returncode == 0")
    assert p.returncode == 0, p.stdout + p.stderr
    assert marker.exists()
