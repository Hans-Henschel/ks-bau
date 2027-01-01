"""Beispiele zur Abnahme SYS-TESTZURECHNUNG-01 E2 (#962): fremdes Rot im Test-Knoten.

Black-Box ueber `test_node()` an einem Wegwerf-Projekt in `tmp_path` mit echtem git
und echtem pytest. `origin/main` steht auf dem Ausgangsstand, der "Bau" ist der
zweite Commit und aendert nur das Modul, nie die Testdatei.
"""
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="echtes git und echter pytest-Lauf im Test-Knoten sind das Gepruefte (Vergleich mit dem Ausgangsstand)",
    zustaendig="SYS-TESTZURECHNUNG-01",
)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import graph_prototype_w_graph2 as gp  # noqa: E402

TEST_ID = "tests/test_modul.py::test_wert"
TEST_DATEI = (
    "import modul\n"
    "\n"
    "\n"
    "def test_wert():\n"
    '    assert modul.wert() == 2, "Wert falsch"\n'
)


def _git(projekt, *args):
    # 60 s je Aufruf (H6): Haenge-Schutz fuer lokale git-Befehle, keine Laufzeit-Zusage.
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
         "-c", "commit.gpgsign=false", "-c", "core.hooksPath=keine-hooks", *args],
        cwd=projekt, check=True, capture_output=True, stdin=subprocess.DEVNULL,
        timeout=60)


def _projekt_mit_bau(tmp_path, basis_modul, bau_modul):
    """Ausgangsstand committen, als origin/main merken, dann nur das Modul aendern."""
    projekt = tmp_path / "projekt"
    (projekt / "tests").mkdir(parents=True)
    (projekt / "conftest.py").write_text("", encoding="utf-8")
    (projekt / ".gitignore").write_text("__pycache__/\n.pytest_cache/\n", encoding="utf-8")
    (projekt / "modul.py").write_text(basis_modul, encoding="utf-8")
    (projekt / "tests" / "test_modul.py").write_text(TEST_DATEI, encoding="utf-8")
    _git(projekt, "init")
    _git(projekt, "add", "-A")
    _git(projekt, "commit", "-m", "Ausgangsstand")
    _git(projekt, "update-ref", "refs/remotes/origin/main", "HEAD")
    (projekt / "modul.py").write_text(bau_modul, encoding="utf-8")
    _git(projekt, "add", "modul.py")
    _git(projekt, "commit", "-m", "Bau")
    return projekt


def _test_schritt(projekt):
    return gp.test_node({"welle_id": "TEST-962-E2", "set_id": "test-962",
                         "test_path": "tests", "workspace_root": str(projekt)})


def test_beispiel_1_fremdes_rot_zaehlt_nicht(tmp_path, capsys):
    """Auf beiden Staenden derselbe Fehler: gilt als gruen, ID gemeldet."""
    projekt = _projekt_mit_bau(
        tmp_path,
        "def wert():\n    return 1\n",
        "def wert():\n    return 1\n\n\ndef neu():\n    return 3\n")

    ergebnis = _test_schritt(projekt)
    err = capsys.readouterr().err

    assert ergebnis["test_returncode"] == 0, err
    assert ergebnis.get("test_fremd_rot", []) == [TEST_ID]
    assert TEST_ID in err


def test_beispiel_2_neues_rot_zaehlt(tmp_path, capsys):
    """Auf dem Ausgangsstand gruen, nach dem Bau rot: Nachbau wie heute."""
    projekt = _projekt_mit_bau(
        tmp_path,
        "def wert():\n    return 2\n",
        "def wert():\n    return 1\n")

    ergebnis = _test_schritt(projekt)
    err = capsys.readouterr().err

    assert ergebnis["test_returncode"] != 0, err
    assert TEST_ID not in ergebnis.get("test_fremd_rot", [])
    # Das Rot stammt vom gemeinten Test, nicht z. B. von einem Sammelfehler.
    assert TEST_ID in err


def test_beispiel_3_anderer_fehler_zaehlt(tmp_path, capsys):
    """Schon vorher rot, nach dem Bau mit anderem Fehler: Nachbau wie heute."""
    projekt = _projekt_mit_bau(
        tmp_path,
        'def wert():\n    raise ValueError("Grund eins")\n',
        'def wert():\n    raise TypeError("Grund zwei")\n')

    ergebnis = _test_schritt(projekt)
    err = capsys.readouterr().err

    assert ergebnis["test_returncode"] != 0, err
    assert TEST_ID not in ergebnis.get("test_fremd_rot", [])
    assert TEST_ID in err
    assert "Grund zwei" in err
