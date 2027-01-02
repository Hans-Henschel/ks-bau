"""Tests mit echten Kindprozessen für scripts/review_lage.py (SYS-REVIEWBOT-01 B3).

Eigene Datei, weil die Schwer-Prüfung (`testgate_klassen.py schwer`) die Marke je Datei verlangt: die Betriebssystem-
Sperre, die Prozess-Erkennung und die Kommandozeile lassen sich nur mit echten Prozessen belegen. Geschrieben wird nur
unter tmp_path (``KS_FREIGABE_WURZEL``), nie nach C:/ProgramData.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
import review_antrag as ra
import review_lage as rl
from _review_stubs import sperre_ist_frei
from start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Kindprozesse: Betriebssystem-Dateisperre über Prozessgrenzen, Prozess-Tod-Erkennung und "
                         "Kommandozeilen-Hülle lassen sich mit Stubs nicht belegen (Bauplan E3, Beispiel 5).",
    zustaendig="#4980")


@pytest.fixture
def welt(tmp_path):
    w = tmp_path / "w"
    (w / "bot").mkdir(parents=True)
    return type("Welt", (), {"w": w})()


def test_prozess_lebt_eigener_und_beendeter_prozess():
    assert rl.prozess_lebt(os.getpid()) is True
    kind = subprocess.Popen([sys.executable, "-c", "pass"], **verborgen_kwargs())
    kind.wait()
    assert rl.prozess_lebt(kind.pid) is False


def test_sperre_endet_mit_dem_prozess_echte_betriebssystem_sperre(welt):
    code = ("import sys, time; sys.path.insert(0, sys.argv[1]); import review_lage as rl; from pathlib import Path; "
            "h = rl.sperre_nehmen(Path(sys.argv[2])); print('ready' if h else 'nein', flush=True); time.sleep(120)")
    kind = subprocess.Popen([sys.executable, "-c", code, str(Path(rl.__file__).parent), str(welt.w)],
                            stdout=subprocess.PIPE, text=True, **verborgen_kwargs())
    try:
        assert kind.stdout.readline().strip() == "ready"
        assert rl.sperre_nehmen(welt.w) is None  # fremder Prozess hält die Sperre
    finally:
        kind.kill()
        kind.wait()
    # Wartegrenze 10 s (Quelle: Microsoft-Doku LockFileEx/LockFile: "the time it takes for the operating system to
    # unlock these locks depends upon available system resources"; Takt 0,05 s). Konsequenz: ist die Sperre nach 10 s
    # noch belegt, bleibt der Test rot; die Prüfung selbst (Sperre endet mit dem Prozess, nichts wird geräumt) bleibt.
    ende = time.monotonic() + 10
    frei = sperre_ist_frei(welt.w)
    while not frei and time.monotonic() < ende:
        time.sleep(0.05)
        frei = sperre_ist_frei(welt.w)
    assert frei


def test_cli_hilfe_und_tor_gegen_leere_wurzel(tmp_path):
    env = {**os.environ, ra.WURZEL_ENV: str(tmp_path)}
    skript = str(Path(rl.__file__))
    hilfe = subprocess.run([sys.executable, skript, "--help"], check=False, capture_output=True, text=True, env=env,
                          **verborgen_kwargs())
    assert hilfe.returncode == 0 and "--probe" in hilfe.stdout
    lauf = subprocess.run([sys.executable, skript], check=False, capture_output=True, text=True, env=env,
                          **verborgen_kwargs())
    assert lauf.returncode == 0 and "Schalter aus" in lauf.stdout


def test_arbeiter_starten_erbt_nicht_den_ordner_des_aufrufers(tmp_path, monkeypatch):
    # Rueckverfolgung: Auftrag #5245, Ziel „andere Dauerprozesse, die ohne cwd gestartet werden“.
    # Faengt: der Bot-Arbeiter erbt den Ticket-Ordner des Aufrufers als Arbeitsordner und blockiert so dessen
    # Loeschung (Windows). Erwartet wird die dauerhafte Freigabe-Wurzel, auch wenn w relativ uebergeben wird.
    aufrufer = tmp_path / "aufrufer"
    aufrufer.mkdir()
    w = tmp_path / "freigabe"
    w.mkdir()
    aufrufe = []

    class P:
        pid = 4242

    def popen(*args, **kwargs):
        aufrufe.append((args, kwargs))
        return P()
    monkeypatch.chdir(aufrufer)
    monkeypatch.setattr(rl.subprocess, "Popen", popen)

    pid = rl.arbeiter_starten(Path(os.path.relpath(str(w), str(aufrufer))))

    assert pid == 4242
    assert len(aufrufe) == 1
    _args, kwargs = aufrufe[0]
    cwd = kwargs.get("cwd")
    assert cwd, "cwd muss gesetzt sein"
    assert Path(cwd).is_absolute() and Path(cwd).is_dir()
    assert Path(cwd).resolve() != aufrufer.resolve()
    assert Path(cwd).resolve() == w.resolve()
    env_w = kwargs["env"][ra.WURZEL_ENV]
    assert Path(env_w).is_absolute()
    assert Path(env_w).resolve() == w.resolve()
