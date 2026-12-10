"""Parallel-Schreiber-Test des Lauflogs (Ticket #3073): echte Kindprozesse, darum eigene Datei mit Marke `schwer`."""

import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
_BENCH = _REPO / "scripts" / "bench" / "regelwirkung"
sys.path.insert(0, str(_BENCH))
sys.path.insert(0, str(_REPO / "scripts"))
import claude_provider
from start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="belegt die atomare Dateiablage bei echten parallelen Prozessen unter Windows (verlorene Appends gemessen); Threads teilen sich den Prozess und belegen das nicht",
    zustaendig="#3073",
)


SCHREIBER = """
import sys
sys.path.insert(0, sys.argv[1])
import claude_provider
from pathlib import Path
log, nr = Path(sys.argv[2]), int(sys.argv[3])
for i in range(50):
    name = claude_provider.datei_name("alle", "A01-F1", i, "m", f"{nr:04d}{i:012d}")
    claude_provider.schreibe_atomar(log / name, {"stand": "alle", "fall_id": "A01-F1", "wdh": i, "status": "roh",
                                                  "roh": {"returncode": 0, "stdout": "x" * 20000, "stderr": ""}, "nr": nr})
"""


def test_parallele_schreiber_ueber_mehrere_prozesse_3x50_alle_150_dateien_lesbar(tmp_path):
    log = tmp_path / "log"
    log.mkdir()
    prozesse = [subprocess.Popen([sys.executable, "-c", SCHREIBER, str(_BENCH), str(log), str(nr)], **verborgen_kwargs()) for nr in range(3)]
    assert [p.wait() for p in prozesse] == [0, 0, 0]
    dateien = sorted(log.glob("*.json"))
    assert len(dateien) == 150 and not list(log.glob("*.part"))
    assert all(claude_provider.lese_lauf(d)["roh"]["stdout"] == "x" * 20000 for d in dateien)  # keine halben Dateien
