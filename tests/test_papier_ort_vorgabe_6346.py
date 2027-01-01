"""#6346: Repo-Papier ohne Git; fremde Ziffern-Ordner bleiben echt.

V5: Auftrag verbietet -n; gezielte serielle Nachbarprobe statt Lastlauf.
"""
import subprocess
from pathlib import Path

from scripts import wurzeln as paket_wurzeln


REPO = Path(__file__).resolve().parents[1]


def test_repo_ordner_fragt_kein_git(monkeypatch):
    """Faengt Repo-Git trotz run-Ersatz; ohne Ziffernname auch ohne Fixture gruen."""
    import wurzeln
    import graph_prototype_w_graph2 as graph

    def verboten(*args, **kwargs):
        raise AssertionError("Repo-Papier darf keinen Git-Aufruf ausloesen")

    monkeypatch.delenv("KS_PAPIER_ROOT", raising=False)
    monkeypatch.setattr(graph, "_PLAN_WURZEL_CACHE", {})
    monkeypatch.setattr(subprocess, "run", verboten)
    for modul in (wurzeln, paket_wurzeln):
        assert Path(modul.papier_basis(workspace_root=str(REPO), env={})) == REPO
        # Direkte Naht prueft Schreibweisen, ohne Existenzpruefung des Aufrufers.
        assert modul.ticket_papier_ordner(str(REPO).swapcase().replace("/", "\\")) is None
    assert Path(graph.plan_wurzel({"workspace_root": str(REPO)})) == REPO


def test_anderer_ordner_nutzt_die_echte_ortssuche(tmp_path, monkeypatch):
    """Faengt zu breite Vorgabe; Git-Systemgrenze ersetzt, Ortssuche bleibt echt."""
    import wurzeln

    anderer = tmp_path / "6346"
    anderer.mkdir()
    gesehen = []

    def git(cmd, **kwargs):
        gesehen.append(cmd)
        return subprocess.CompletedProcess(cmd, 128, "", "fatal: not a git repository")

    monkeypatch.setattr(subprocess, "run", git)
    for modul in (wurzeln, paket_wurzeln):
        assert Path(modul.papier_basis(workspace_root=str(anderer), env={})) == anderer
    assert gesehen == [
        ["git", "-C", anderer.as_posix(), "rev-parse", "--path-format=absolute",
         "--git-common-dir", "--show-toplevel"],
    ] * 2
