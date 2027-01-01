"""#6346: Repo-Papier ohne Git; fremde Ziffern-Ordner bleiben echt.

V5: Auftrag verbietet -n; gezielte serielle Nachbarprobe statt Lastlauf.
"""
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
import wurzeln
from scripts import regeln_index
from scripts import wurzeln as paket_wurzeln


REPO = Path(__file__).resolve().parents[1]
MODULE = (wurzeln, paket_wurzeln, regeln_index.wurzeln)
ORIGINALE = {modul: modul.ticket_papier_ordner for modul in MODULE}


def test_repo_ordner_fragt_kein_git(monkeypatch):
    """Faengt Repo-Git trotz run-Ersatz; ohne Ziffernname auch ohne Fixture gruen."""
    import graph_prototype_w_graph2 as graph

    def verboten(*args, **kwargs):
        raise AssertionError("Repo-Papier darf keinen Git-Aufruf ausloesen")

    monkeypatch.delenv("KS_PAPIER_ROOT", raising=False)
    monkeypatch.setattr(graph, "_PLAN_WURZEL_CACHE", {})
    monkeypatch.setattr(subprocess, "run", verboten)
    for modul in MODULE:
        assert Path(modul.papier_basis(workspace_root=str(REPO), env={})) == REPO
        # Direkte Naht prueft Schreibweisen, ohne Existenzpruefung des Aufrufers.
        schreibweise = str(REPO).swapcase() if os.name == "nt" else str(REPO)
        assert modul.ticket_papier_ordner(schreibweise.replace("/", "\\")) is None
    assert Path(graph.plan_wurzel({"workspace_root": str(REPO)})) == REPO


def test_anderer_ordner_nutzt_die_echte_ortssuche(tmp_path, monkeypatch):
    """Faengt zu breite Vorgabe; Git-Systemgrenze ersetzt, Ortssuche bleibt echt."""
    anderer = tmp_path / "6346"
    anderer.mkdir()
    gesehen = []

    def git(cmd, **kwargs):
        gesehen.append(cmd)
        return subprocess.CompletedProcess(cmd, 128, "", "fatal: not a git repository")

    monkeypatch.setattr(subprocess, "run", git)
    for modul in MODULE:
        vorher = len(gesehen)
        assert Path(modul.papier_basis(workspace_root=str(anderer), env={})) == anderer
        # Audit #6346: Git-Aufruf fuer den fremden Ort ist der Vertrag,
        # nicht die vollstaendige interne rev-parse-Kommandozeile.
        assert any(cmd[:3] == ["git", "-C", anderer.as_posix()]
                   for cmd in gesehen[vorher:])


def test_vorgabe_gilt_nur_fuer_graph_testdateien(tmp_path):
    """Faengt Reihenfolge-Abhaengigkeit und Umlenkung echter Papier-Leser."""
    import conftest

    fixture = conftest._papier_ort_repo_vorgabe.__wrapped__
    for name, quelle in (("graph", "import graph_prototype_w_graph2\n"),
                         ("papier", "# liest echte Akten\n"),
                         ("graph_danach", "import graph_prototype_w_graph2\n")):
        datei = tmp_path / (name + ".py")
        datei.write_text(quelle, encoding="utf-8")
        request = SimpleNamespace(module=SimpleNamespace(__file__=str(datei)))
        with pytest.MonkeyPatch.context() as patch:
            for modul, original in ORIGINALE.items():
                patch.setattr(modul, "ticket_papier_ordner", original)
            lauf = fixture(request=request)
            next(lauf)
            try:
                for modul, original in ORIGINALE.items():
                    if name == "papier":
                        assert modul.ticket_papier_ordner is original
                    else:
                        assert modul.ticket_papier_ordner is not original
                        assert modul.ticket_papier_ordner(str(REPO)) is None
            finally:
                with pytest.raises(StopIteration):
                    next(lauf)
            for modul, original in ORIGINALE.items():
                assert modul.ticket_papier_ordner is original


def test_vorgabe_uebersteht_undo(monkeypatch):
    """Faengt das Entfernen der Grundwelt durch Mehrphasen-Tests."""
    import graph_prototype_w_graph2 as graph

    monkeypatch.undo()

    def verboten(*args, **kwargs):
        raise AssertionError("Repo-Papier darf nach undo kein Git fragen")

    with pytest.MonkeyPatch.context() as patch:
        patch.delenv("KS_PAPIER_ROOT", raising=False)
        patch.setattr(subprocess, "run", verboten)
        patch.setattr(graph, "_PLAN_WURZEL_CACHE", {})
        for modul in MODULE:
            assert Path(modul.papier_basis(workspace_root=str(REPO), env={})) == REPO
        assert Path(graph.plan_wurzel({"workspace_root": str(REPO)})) == REPO
