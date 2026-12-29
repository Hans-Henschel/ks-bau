"""#5982: echte subprocess-/pytest-Wege mit harmlosen Ersatzprogrammen.

V1-Abweichung: isolierte pytest-Kinder sind noetig, um rote Abbau-Berichte
nach verschluckter Ausnahme zu pruefen, ohne die eigene Sitzung rot zu machen.
H6: 30 s Deckel je kurzer Kind-Sitzung, stdin=DEVNULL; keine Last-Wartezeit.
"""
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest

from _orca_sperre import OrcaSperre, echte_pfade, einrichten, launcher_anlegen, norm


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


def sitzung(tmp_path, orca_probe, code, *, modul=None, hooks="", parallel=False, junit=False):
    echt, marker, fake, fake_marker, lokal, installation = orca_probe
    # Nur die echten Sperr-Einstiege des Repo-conftest laden. Auf dem alten
    # Stand fehlen sie: derselbe Verhaltenstest laeuft dann ungeschuetzt rot,
    # aber ausschliesslich gegen das harmlose, selbst erzeugte Programm.
    quelle = Path(__file__).with_name("conftest.py")
    (tmp_path / "conftest.py").write_text(
        "import importlib.util, sys\n"
        f"s = importlib.util.spec_from_file_location('_probe_conftest', {str(quelle)!r})\n"
        "m = importlib.util.module_from_spec(s)\nsys.modules[s.name] = m\ns.loader.exec_module(m)\n"
        "for name in ('pytest_configure', 'pytest_unconfigure', 'pytest_runtest_makereport',\n"
        "             'pytest_collection_finish', 'pytest_sessionfinish', 'pytest_testnodedown'):\n"
        "    if hasattr(m, name): globals()[name] = getattr(m, name)\n" + hooks, encoding="utf-8")
    (tmp_path / "test_probe.py").write_text(
        "import os, subprocess, sys\n"
        f"ECHT = {str(echt)!r}\nFAKE = {str(fake)!r}\nINSTALLATION = {str(installation)!r}\n" +
        (modul if modul is not None else
         "def test_probe():\n" + "\n".join("    " + zeile for zeile in code.splitlines()) + "\n"),
        encoding="utf-8")
    env = dict(os.environ, PATH=str(echt.parent) + os.pathsep + os.environ["PATH"],
               KS_ORCA_BIN=str(echt), LOCALAPPDATA=str(lokal), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    optionen = ["-p", "xdist.plugin", "-n", "2"] if parallel else []
    if junit:
        optionen += ["--junitxml", str(tmp_path / "berichte.xml")]
    ergebnis = subprocess.run([sys.executable, "-m", "pytest", "-q", *optionen, "--confcutdir", str(tmp_path),
                              str(tmp_path / "test_probe.py")],
                             env=env, cwd=tmp_path, stdin=subprocess.DEVNULL,
                             capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert not marker.exists(), "Das als echt eingestufte harmlose Orca wurde erreicht"
    return ergebnis, fake_marker


def test_direkter_start_bricht_laut_ab(tmp_path, orca_probe):
    # Naechster: test_reihenfolge_fenster_innen_gitleaks_aussen_in_der_echten_sitzung;
    # neu: Orca erreicht niemals CreateProcess, mit Test/Programm/Argumenten im Fehler.
    aufrufe = ["subprocess.run([ECHT], check=True)",
               "subprocess.Popen(['orca']).wait()",
               "subprocess.run([os.environ['KS_ORCA_BIN']])",
               "subprocess.run(['orca.cmd'])",
               "subprocess.run([INSTALLATION])",
               "subprocess.run(['orca'], env={'PATH': ''})"]
    modul = "\n".join(f"def test_probe_{i}():\n    {aufruf}\n" for i, aufruf in enumerate(aufrufe))
    p, _ = sitzung(tmp_path, orca_probe, "", modul=modul, junit=True)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "6 failed" in p.stdout, p.stdout + p.stderr
    alle_berichte = ET.parse(tmp_path / "berichte.xml").findall(".//testcase")
    # pytest schreibt Call-Fehler und Teardown-Fehler als getrennte testcases.
    berichte = [b for b in alle_berichte if b.find("failure") is not None]
    assert len(berichte) == 6
    assert sum(b.find("error") is not None for b in alle_berichte) == 6
    for i, bericht in enumerate(berichte):
        assert bericht.attrib["name"] == f"test_probe_{i}"
        fehler = bericht.find("failure")
        assert fehler is not None
        assert "RuntimeError: ORCA-SPERRE" in fehler.text
        assert "Programm=" in fehler.text and "Argumente=" in fehler.text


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


@pytest.mark.parametrize("fall", ["gemeinsamer_path", "zeichenketten", "leerzeichen",
                                     "createprocess_reihenfolge", "vererbung", "konfigurierter_pfad"])
def test_pfade_und_zeichenketten(tmp_path, monkeypatch, fall):
    # Naechster: test_attrappe_laeuft_unveraendert; nur hier: gemischter PATH,
    # kaputte Argument-Quotes, CreateProcess-Praefixe und vererbte echte Pfade.
    echt = tmp_path / "Mit Leerzeichen" / "orca.exe"
    echt.parent.mkdir()
    echt.touch()  # Nie ausfuehren: der Original-Aufruf ist unten eine Aufzeichnung.
    journal = tmp_path / "versuche"
    sperre = OrcaSperre({norm(echt)}, journal)
    gesehen = []
    start = sperre.init_bauen(lambda *a, **k: gesehen.append((a, k)))
    if fall == "zeichenketten":
        for befehl in ["cmd /c echo it's ok", 'cmd /c echo "offen', '"cmd" /c echo "offen']:
            start(object(), befehl)
        assert len(gesehen) == 3
    elif fall == "leerzeichen":
        with pytest.raises(RuntimeError, match="ORCA-SPERRE"):
            start(object(), str(echt) + ' --argument "offen')
    elif fall == "createprocess_reihenfolge":
        # Ein frueher gefundenes EXE gewinnt: nicht irrtuemlich das spaetere Orca sperren.
        prefix = tmp_path / "Mit.exe"
        prefix.touch()
        start(object(), str(echt))
        assert len(gesehen) == 1
    else:
        monkeypatch.setenv("PATH", str(echt.parent))
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
        monkeypatch.delenv("KS_ORCA_BIN", raising=False)
        if fall == "gemeinsamer_path":
            (echt.parent / "anderes.exe").touch()
        elif fall == "vererbung":
            monkeypatch.setenv("PATH", "")
            monkeypatch.setenv("KS_TEST_ORCA_ECHTE_PFADE", json.dumps([str(echt)]))
        elif fall == "konfigurierter_pfad":
            monkeypatch.setenv("PATH", "")
            monkeypatch.setenv("KS_ORCA_BIN", json.dumps([str(echt), "--json"]))
        eingerichtet, abbauen = einrichten()
        try:
            if fall == "gemeinsamer_path":
                assert shutil.which("anderes.exe") is not None
            else:
                assert eingerichtet.echte.issuperset(echte_pfade({"PATH": str(echt.parent)}))
                assert json.loads(os.environ["KS_TEST_ORCA_ECHTE_PFADE"])
                if fall == "konfigurierter_pfad":
                    assert norm(os.environ["KS_ORCA_BIN"]) == eingerichtet.ersatz
        finally:
            abbauen()


@pytest.mark.parametrize("phase,parallel", [("collection", False), ("sitzungsende", False),
                                            ("collection", True), ("sitzungsende", True)])
def test_versuch_ausserhalb_eines_tests_macht_sitzung_rot(tmp_path, orca_probe, phase, parallel):
    # Naechster: test_verschluckter_start_macht_test_rot; nur hier: kein weiterer
    # Test-Abbau folgt; ein Worker-Fund muss auch den Controller rot machen.
    versuch = ("os.environ['PYTEST_CURRENT_TEST'] = 'ursprung-test (call)'\n"
               "try:\n    subprocess.run(['orca'])\nexcept RuntimeError:\n    pass\n"
               "os.environ.pop('PYTEST_CURRENT_TEST', None)\n")
    modul = "def test_probe():\n    pass\n"
    hooks = ""
    if phase == "collection":
        modul = versuch + modul
    else:
        # Eigener Sessionfinish-Hook schreibt NACH dem letzten Test-Abbau.
        hooks = ("import os, subprocess\n"
                 "class Probe:\n"
                 "    def pytest_sessionfinish(self, session, exitstatus):\n" +
                 "\n".join("        " + zeile for zeile in versuch.splitlines()) + "\n"
                 "def pytest_configure(config):\n"
                 "    m.pytest_configure(config)\n"
                 "    config.pluginmanager.register(Probe())\n")
    p, _ = sitzung(tmp_path, orca_probe, "", modul=modul, hooks=hooks, parallel=parallel)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "ORCA-SPERRE" in p.stdout + p.stderr
    assert "ursprung-test (call)" in p.stdout + p.stderr
    assert "1 passed" in p.stdout and "1 error" not in p.stdout, p.stdout + p.stderr
