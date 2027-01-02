"""Beispiel-Tests Welle 2 (W-TESTBAU-RICHTLINIE-1): Beispiele 4-7 des Bauplans
`BAUPLAN_SYS-TESTBAU-01.md` (Block "Beispiele zur Abnahme").

Geschrieben VOR dem Bau von einem Test-Schreiber, der nicht der Bauer ist
(`WFB-BEISPIELE-01`). Soll-Verhalten nach T1 (Temp-Ordner raeumen sich per
`atexit` selbst weg) und P4 (`--durations=25` im Mess-Lauf, nur Bericht).

  * Beispiel 4 / 5: T1 — Kind-Prozess-Laeufe mit eigenem TEMP/TMP.
  * Beispiel 6 / 7: P4 — mit dem lokalen Testlauf entfallen (W-TESTGATE-LOKAL-ABBAU-1).

Richtlinie H1-H6: kein sleep als Synchronisation, Kind-Prozesse mit timeout und
stdin=DEVNULL, Schreiben nur in tmp_path.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
import pytest  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (git bzw. Python-CLI gegen Fixture-Repos); die Datei wurde in W-ABBAU-4B nur wegen geloeschter Alt-Module angefasst, ein Umbau auf In-Prozess-Laeufe gehoert nicht zu dieser Welle",
    zustaendig="SYS-SCHLANK-01",
)


_REPO = Path(__file__).resolve().parent.parent
_PRAEFIXE = ("ks_befunde_test_", "ks_tor_textfile_test_", "ks_e1_test_")
_KIND_TIMEOUT = 300

_PROBE_PLUGIN = '''\
import json, os
from pathlib import Path


def pytest_sessionfinish(session, exitstatus):
    werte = {}
    for name in ("KS_BEFUNDE_DIR", "KS_TOR_TEXTFILE_DIR"):
        wert = os.environ.get(name)
        werte[name] = {"pfad": wert, "ist_ordner": bool(wert) and Path(wert).is_dir()}
    Path(os.environ["KS_PROBE_AUSGABE"]).write_text(json.dumps(werte), encoding="utf-8")
'''


def _zaehle(temp: Path) -> list[str]:
    return sorted(p.name for p in temp.iterdir()
                  if p.is_dir() and p.name.startswith(_PRAEFIXE))


def _kind_lauf(tmp_path: Path, args: list[str], extra_env: dict[str, str] | None = None):
    """pytest im Kind-Prozess mit eigenem TEMP/TMP unter tmp_path; liefert
    (CompletedProcess, temp_ordner). Gezaehlt und geraeumt wird nur dort."""
    temp = tmp_path / "kind_temp"
    temp.mkdir()
    env = dict(os.environ)
    env.update({"TEMP": str(temp), "TMP": str(temp), "TMPDIR": str(temp)})
    env.update(extra_env or {})
    cmd = [sys.executable, "-m", "pytest", *args, "-q", "-p", "no:cacheprovider"]
    proc = subprocess.run(cmd, cwd=str(_REPO), env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=_KIND_TIMEOUT)
    return proc, temp


_AUSWAHL_T1 = ["tests/test_graph_stufe2_e1_bauausgabe.py", "tests/test_doc_paths.py"]


def test_beispiel_4_t1_nichts_bleibt_liegen_ohne_xdist(tmp_path):
    """Beispiel 4 (ohne -n): Zaehlung der drei Praefixe nachher == vorher (0)."""
    vorher = _zaehle(tmp_path)  # leerer Ausgangsstand ist per Konstruktion 0
    proc, temp = _kind_lauf(tmp_path, [*_AUSWAHL_T1, "-p", "no:xdist"])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    nachher = _zaehle(temp)
    assert vorher == [] and nachher == [], f"liegen geblieben: {nachher}"


def test_beispiel_4_t1_nichts_bleibt_liegen_mit_xdist_n2(tmp_path):
    """Beispiel 4 (mit -n 2): auch Worker-Prozesse raeumen ihre Ordner weg."""
    proc, temp = _kind_lauf(tmp_path, [*_AUSWAHL_T1, "-n", "2"])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    nachher = _zaehle(temp)
    assert nachher == [], f"liegen geblieben: {nachher}"


def test_beispiel_5_t1_umlenkung_gilt_waehrend_lauf_und_ordner_danach_weg(tmp_path):
    """Beispiel 5: gruen wie vorher; waehrend des Laufs zeigen beide Variablen auf
    einen vorhandenen Ordner, nach dem Lauf ist er weg."""
    plugin_dir = tmp_path / "probe"
    plugin_dir.mkdir()
    (plugin_dir / "ks_probe_plugin.py").write_text(_PROBE_PLUGIN, encoding="utf-8")
    ausgabe = tmp_path / "probe_ausgabe.json"
    sep = os.pathsep
    alt_pp = os.environ.get("PYTHONPATH", "")
    proc, _temp = _kind_lauf(
        tmp_path,
        ["tests/test_befunde.py", "tests/test_tor_metrik.py", "-p", "no:xdist",
         "-p", "ks_probe_plugin"],
        {"PYTHONPATH": str(plugin_dir) + (sep + alt_pp if alt_pp else ""),
         "KS_PROBE_AUSGABE": str(ausgabe)})
    assert proc.returncode == 0, proc.stdout + proc.stderr
    werte = json.loads(ausgabe.read_text(encoding="utf-8"))
    for name in ("KS_BEFUNDE_DIR", "KS_TOR_TEXTFILE_DIR"):
        assert werte[name]["pfad"], f"{name} im Lauf nicht gesetzt"
        assert werte[name]["ist_ordner"], f"{name} zeigte waehrend des Laufs nicht auf einen Ordner"
        assert not Path(werte[name]["pfad"]).exists(), f"{name}-Ordner nach dem Lauf noch da"
