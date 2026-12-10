"""B1: isolierter Import aus scripts ohne Repo-Wurzel im Suchpfad, ohne Netz."""
from pathlib import Path
import subprocess
import sys

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Nur ein frischer Interpreter zeigt den Skript-Suchpfad ohne Test-Imports.",
    zustaendig="Ticket #495",
)


def test_import_aus_scripts_ohne_repo_wurzel_im_suchpfad():
    # -I ignoriert PYTHONPATH und entfernt die Wurzel aus dem initialen Suchpfad.
    # H6: 120 s als großzügiger Hängerschutz; Überschreitung macht den Test rot.
    result = subprocess.run(
        [sys.executable, "-I", "-c",
         "import sys; sys.path.insert(0, 'scripts'); import pruef_runden"],
        cwd=Path(__file__).resolve().parent.parent,
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
