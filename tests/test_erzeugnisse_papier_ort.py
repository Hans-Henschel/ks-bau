"""BAUPLAN W-KSBAU-6_B8, Messzeile M3: wohin der Testsitzungs-Start die Erzeugnisse legt.

Laeuft auf einer kleinen Kopie des Repos unter `tmp_path`: aus dem echten Ticket-Baum gestartet schriebe der
Hook in dessen Papier-Ordner oder ins Repo, beides ausserhalb von `tmp_path`.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import regeln_index, wurzeln
from scripts.start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="der Ort entsteht beim Laden der conftest und im Sitzungsstart eines neuen Prozesses",
    zustaendig="ticket-4611",
)

REPO = Path(__file__).resolve().parents[1]
KLEINE_TESTDATEI = "test_git_ohne_sperre.py"
# Orts-Variablen des Aufrufers, die den gemessenen Ort verschieben wuerden.
ORTS_VARIABLEN = (wurzeln.ENV_PAPIER_ROOT + wurzeln.ENV_WORKSPACE_ROOT + wurzeln.ENV_STATE_ROOT
                  + wurzeln.ENV_FREMD_ORDNER + wurzeln.ENV_ARBEITSORDNER_DACH
                  + ("KS_AUFTRAG_ORT", "CLAUDE_PROJECT_DIR", "PYTEST_ADDOPTS"))


def _kopie(ziel):
    ohne_cache = shutil.ignore_patterns("__pycache__")
    for ordner in ("scripts", "regeln", "agents"):  # `agents/` ist Wurzel-Marker von `code_root`
        shutil.copytree(REPO / ordner, ziel / ordner, ignore=ohne_cache)
    (ziel / "tests").mkdir()
    helfer = [p.name for p in (REPO / "tests").glob("_*.py")]
    for name in helfer + ["conftest.py", KLEINE_TESTDATEI]:
        shutil.copy2(REPO / "tests" / name, ziel / "tests" / name)
    shutil.copy2(REPO / "pytest.ini", ziel / "pytest.ini")
    # Der Erzeuger fragt Git nach dem Standort; ohne eigenes Repo bricht er in der Kopie ab.
    subprocess.run(["git", "init", "-q"], cwd=ziel, check=True, capture_output=True,
                   stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())
    return ziel


def _dateien(ordner):
    return sorted(p.relative_to(ordner).as_posix() for p in ordner.rglob("*") if p.is_file())


def test_testlauf_von_aussen_schreibt_nicht_in_den_hauptordner(tmp_path):
    kopie = _kopie(tmp_path / "repo")
    neutral, system_ort, papier = (tmp_path / n for n in ("neutral", "system-ort", "papier"))
    for ordner in (neutral, system_ort, papier):
        ordner.mkdir()
    env = {k: v for k, v in os.environ.items() if k not in ORTS_VARIABLEN}
    env.update(KS_SYSTEM_ORT=str(system_ort), GIT_CEILING_DIRECTORIES=str(tmp_path),
               PYTHONDONTWRITEBYTECODE="1")
    karte = Path(wurzeln.PAPIER_DOCS, "referenz", regeln_index.UEBERSICHT_NAME)

    def sammeln(umgebung):
        # 120 s: Haenger-Deckel (H6), ein Sammel-Lauf braucht Sekunden.
        lauf = subprocess.run(
            [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
             str(kopie / "tests" / KLEINE_TESTDATEI)],
            cwd=neutral, env=umgebung, capture_output=True, text=True, encoding="utf-8", errors="replace",
            stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())
        assert lauf.returncode == 0, lauf.stdout + lauf.stderr

    sammeln(env)
    assert _dateien(system_ort) == []
    assert (kopie / karte).is_file()

    sammeln({**env, "KS_PAPIER_ROOT": str(papier)})
    assert (papier / karte).is_file()
    assert _dateien(system_ort) == []
