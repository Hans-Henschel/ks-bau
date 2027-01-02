"""E16: echter Starter-Ablauf, nur Kindprozessgrenze ersetzt, kein Sammlerlauf."""
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import cockpit_takt_start as starter
import pytest
from start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="echter konsolenloser pythonw.exe-Start noetig: der Fehler (ungueltige Std-Handles, Errno 22, Exit 120) entsteht nur so, eine Attrappe des Prozessstarts faengt ihn nicht",
    zustaendig="SYS-COCKPIT-01 #2818",
)


@pytest.mark.parametrize("exitcode", [0, 7])
@pytest.mark.parametrize("wirt", ["python.exe", "pythonw.exe"])
def test_starter_wartet_verborgen_und_gibt_exit_weiter(tmp_path, monkeypatch, exitcode, wirt):
    monkeypatch.setenv("KS_COCKPIT_ORDNER", str(tmp_path / "ausgabe"))
    (tmp_path / "python.exe").touch()
    monkeypatch.setattr(starter.sys, "executable", str(tmp_path / wirt))
    aufrufe = []
    def run(args, **kw):
        aufrufe.append((args, kw))
        return SimpleNamespace(returncode=exitcode)
    monkeypatch.setattr(starter.subprocess, "run", run)
    assert starter.main() == exitcode
    assert len(aufrufe) == 1
    args, kw = aufrufe[0]
    root = Path(starter.__file__).resolve().parents[1]
    assert args == [str(tmp_path / "python.exe"), str(root / "scripts/cockpit_erzeuger.py"),
                    "--ausloeser", "takt"]
    log = kw.pop("stdout")
    assert kw.pop("stderr") is log
    assert Path(log.name).parent == (tmp_path / "ausgabe").resolve()
    assert Path(log.name).name.startswith("takt_ausgabe_") and Path(log.name).suffix == ".log"
    assert kw.pop("env")["KS_COCKPIT_ORDNER"] == str((tmp_path / "ausgabe").resolve())
    assert kw == {"cwd": root, "check": False, "stdin": starter.subprocess.DEVNULL,
                  **verborgen_kwargs()}


def test_starter_gibt_relativen_ausgabeort_absolut_ans_kind(tmp_path, monkeypatch):
    """Audit R2: Starter und Kind (cwd=root) loesten relativen KS_COCKPIT_ORDNER verschieden auf."""
    (tmp_path / "python.exe").touch()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("KS_COCKPIT_ORDNER", "rel_ausgabe")
    monkeypatch.setenv("KS_ANDERE_VARIABLE", "bleibt")
    monkeypatch.setattr(starter.sys, "executable", str(tmp_path / "python.exe"))
    gesehen = {}
    def run(args, **kw):
        gesehen.update(kw["env"])
        kw["stdout"].write(b"kind\n")
        return SimpleNamespace(returncode=3)
    monkeypatch.setattr(starter.subprocess, "run", run)
    assert starter.main() == 3
    ort = (tmp_path / "rel_ausgabe").resolve()
    assert gesehen["KS_COCKPIT_ORDNER"] == str(ort) and Path(gesehen["KS_COCKPIT_ORDNER"]).is_absolute()
    assert gesehen["KS_ANDERE_VARIABLE"] == "bleibt"
    zeilen = next(ort.glob("takt_ausgabe_*.log")).read_text(encoding="utf-8").splitlines()
    assert "START ausloeser=takt" in zeilen[0] and zeilen[1] == "kind" and zeilen[2].endswith("ENDE exit=3")


def test_starter_log_haengt_an_statt_zu_kuerzen(tmp_path, monkeypatch):
    """Audit R2: ein frueherer Fehlerlauf darf im Monatslog nicht verschwinden."""
    (tmp_path / "python.exe").touch()
    monkeypatch.setenv("KS_COCKPIT_ORDNER", str(tmp_path / "a"))
    monkeypatch.setattr(starter.sys, "executable", str(tmp_path / "python.exe"))
    monkeypatch.setattr(starter.subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=0))
    starter.main()
    starter.main()
    (log,) = (tmp_path / "a").glob("takt_ausgabe_*.log")
    assert log.read_text(encoding="utf-8").count("START ausloeser=takt") == 2


def test_starter_fehlendes_python_ist_laut(tmp_path, monkeypatch):
    monkeypatch.setattr(starter.sys, "executable", str(tmp_path / "pythonw.exe"))
    with pytest.raises(FileNotFoundError):
        starter.main()


def test_starter_logdatei_nicht_oeffenbar_ist_laut(tmp_path, monkeypatch):
    """Kein stiller DEVNULL-Rueckfall: ist der Ausgabeort kein Ordner, endet der Starter mit OSError."""
    (tmp_path / "python.exe").touch()
    (tmp_path / "datei").write_text("x")
    monkeypatch.setenv("KS_COCKPIT_ORDNER", str(tmp_path / "datei"))
    monkeypatch.setattr(starter.sys, "executable", str(tmp_path / "python.exe"))
    monkeypatch.setattr(starter.subprocess, "run", lambda *a, **k: pytest.fail("Kind darf nicht starten"))
    with pytest.raises(OSError):
        starter.main()


@pytest.mark.skipif(sys.platform != "win32", reason="pythonw.exe/Konsolenlosigkeit gibt es nur unter Windows")
def test_takt_ohne_konsole_kind_schreibt_stdout_stderr_ohne_errno22(tmp_path, monkeypatch):
    """Fehler: unter pythonw.exe (ohne Konsole) erbte der Sammler ungueltige Std-Handles;
    sein print nach stderr warf [Errno 22] (Quellen tickets/modelle) und das Beenden Exit 120.
    Grenze: echter pythonw-Start ohne Std-Handles, Sammler durch eine Attrappe ersetzt."""
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    quelle = Path(starter.__file__).resolve().parent
    for name in ("cockpit_takt_start.py", "start_hilfe.py"):
        shutil.copy(quelle / name, scripts / name)
    ausgabe = tmp_path / "ausgabe"
    spur = tmp_path / "spur.txt"
    code = ("import os\nimport sys\n"
            "from pathlib import Path\n"
            "from datetime import datetime\n"
            "def jetzt_iso():\n"
            "    return datetime.now().astimezone().isoformat()\n"
            "def ausgabeort():\n"
            "    return Path(os.environ['KS_COCKPIT_ORDNER'])\n"
            "if __name__ == '__main__':\n"
            "    try:\n"
            "        print('diagnose', file=sys.stderr, flush=True)\n"
            "        print('ausgabe', flush=True)\n"
            "        erg = 'ok'\n"
            "    except OSError as exc:\n"
            "        erg = f'{type(exc).__name__}: {exc}'\n"
            f"    Path({str(spur)!r}).write_text(erg, encoding='utf-8')\n")
    (scripts / "cockpit_erzeuger.py").write_text(code, encoding="utf-8")
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    assert pythonw.is_file()
    monkeypatch.setenv("KS_COCKPIT_ORDNER", str(ausgabe))
    ps = ("$p = Start-Process -FilePath '%s' -ArgumentList '\"%s\"' -WindowStyle Hidden -Wait -PassThru; "
          "exit $p.ExitCode" % (pythonw, scripts / "cockpit_takt_start.py"))
    ende = subprocess.run(["powershell", "-NoProfile", "-Command", ps], stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=60, **verborgen_kwargs())
    assert spur.read_text(encoding="utf-8") == "ok", ende
    assert ende.returncode == 0, ende
    (logdatei,) = ausgabe.glob("takt_ausgabe_*.log")
    log = logdatei.read_text(encoding="utf-8")
    assert "diagnose" in log and "ausgabe" in log


# ---------------------------------------------------------------- E18: Orca-Pfad fuer das Kind
# Fehler: unter der Windows-Aufgabe liegt `orca` nicht im PATH und KS_ORCA_BIN ist leer; die Quelle
# `herzschlag` meldete den Empfang dann als "nicht pruefbar" (FileNotFoundError WinError 2).

def _orca_lage(tmp_path, monkeypatch, *, ks_orca_bin=None, orca_auf_path=False, datei=True):
    """Starter-Lauf mit Prozessattrappe; liefert die Umgebung, die das Kind bekommt."""
    (tmp_path / "python.exe").touch()
    lokal = tmp_path / "lokal"
    orca = lokal / "Programs" / "orca" / "resources" / "bin" / "orca.exe"
    if datei:
        orca.parent.mkdir(parents=True)
        orca.touch()
    leer = tmp_path / "leer"
    leer.mkdir()
    pfad = leer
    if orca_auf_path:
        auf_path = tmp_path / "aufpath"
        auf_path.mkdir()
        (auf_path / "orca.exe").touch()
        (auf_path / "orca").touch()
        pfad = auf_path
    monkeypatch.setenv("PATH", str(pfad))
    monkeypatch.setenv("LOCALAPPDATA", str(lokal))
    monkeypatch.setenv("KS_COCKPIT_ORDNER", str(tmp_path / "ausgabe"))
    if ks_orca_bin is None:
        monkeypatch.delenv("KS_ORCA_BIN", raising=False)
    else:
        monkeypatch.setenv("KS_ORCA_BIN", ks_orca_bin)
    monkeypatch.setattr(starter.sys, "executable", str(tmp_path / "python.exe"))
    gesehen = {}
    def run(args, **kw):
        gesehen.update(kw["env"])
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(starter.subprocess, "run", run)
    assert starter.main() == 0
    return gesehen, orca


def test_starter_setzt_orca_pfad_als_einfachen_pfad_wenn_leer_orca_fehlt_und_datei_da(tmp_path, monkeypatch):
    env, orca = _orca_lage(tmp_path, monkeypatch)
    assert env["KS_ORCA_BIN"] == str(orca)  # einfacher Pfad, keine JSON-Liste


def test_starter_orca_pfad_ist_die_form_die_herzschlag_bin_naht_erwartet(tmp_path, monkeypatch):
    env, orca = _orca_lage(tmp_path, monkeypatch)
    import herzschlag
    monkeypatch.setenv("KS_ORCA_BIN", env["KS_ORCA_BIN"])
    assert herzschlag._bin_naht("KS_ORCA_BIN", "orca") == [str(orca)]
    assert herzschlag._orca_weg()[0] == str(orca)


def test_starter_setzt_nichts_wenn_ks_orca_bin_schon_gesetzt_ist(tmp_path, monkeypatch):
    env, _ = _orca_lage(tmp_path, monkeypatch, ks_orca_bin="C:/eigener/orca.exe")
    assert env["KS_ORCA_BIN"] == "C:/eigener/orca.exe"


def test_starter_setzt_nichts_wenn_orca_auf_path_liegt(tmp_path, monkeypatch):
    env, _ = _orca_lage(tmp_path, monkeypatch, orca_auf_path=True)
    assert "KS_ORCA_BIN" not in env


def test_starter_setzt_nichts_wenn_die_datei_fehlt_kein_weiterer_rateversuch(tmp_path, monkeypatch):
    env, _ = _orca_lage(tmp_path, monkeypatch, datei=False)
    assert "KS_ORCA_BIN" not in env


def test_starter_leeres_ks_orca_bin_zaehlt_als_nicht_gesetzt(tmp_path, monkeypatch):
    env, orca = _orca_lage(tmp_path, monkeypatch, ks_orca_bin="  ")
    assert env["KS_ORCA_BIN"] == str(orca)
