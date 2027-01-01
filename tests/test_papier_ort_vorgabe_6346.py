"""#6346: Repo-Papier ohne Git; fremde Ziffern-Ordner bleiben echt.

V5: Auftrag verbietet -n; gezielte serielle Nachbarprobe statt Lastlauf.
"""
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
import wurzeln
import regeln_index as direkt_regeln_index
from scripts import regeln_index
from scripts import wurzeln as paket_wurzeln


REPO = Path(__file__).resolve().parents[1]
MODULE = (wurzeln, paket_wurzeln, direkt_regeln_index.wurzeln, regeln_index.wurzeln)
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
    import graph_prototype_w_graph2 as graph

    fixture = conftest._papier_ort_repo_vorgabe.__wrapped__
    helfer = ModuleType("test_papier_helfer_6346")
    helfer.__file__ = str(tmp_path / "test_papier_helfer_6346.py")
    helfer_quelle = "import graph_prototype_w_graph2\ndef beispiel(): pass\n"
    Path(helfer.__file__).write_text(helfer_quelle, encoding="utf-8")
    exec(helfer_quelle, helfer.__dict__)
    with pytest.MonkeyPatch.context() as patch:
        patch.delenv("KS_PAPIER_ROOT", raising=False)
        patch.setattr(graph, "_PLAN_WURZEL_CACHE", {})
        graph.plan_wurzel({"workspace_root": str(REPO)})
        vorbelegt = dict.fromkeys(graph._PLAN_WURZEL_CACHE, str(tmp_path))
    for name, quelle in (("graph", "import graph_prototype_w_graph2\n"),
                         ("papier", "# liest echte Akten\n"),
                         ("modul", "import test_papier_helfer_6346 as beispiele\n"),
                         ("from", "from test_papier_helfer_6346 import beispiel\n"),
                         ("t2304", "# echte Datei, Graph ist schon geladen\n"),
                         ("graph_danach", "import graph_prototype_w_graph2\n")):
        datei = tmp_path / (name + ".py")
        datei.write_text(quelle, encoding="utf-8")
        testmodul = ModuleType("test_" + name)
        testmodul.__file__ = str(datei)
        if name == "t2304":
            testmodul.__file__ = str(REPO / "tests/test_t2304_beispiele.py")
        request = SimpleNamespace(module=testmodul)
        with pytest.MonkeyPatch.context() as patch:
            patch.setitem(sys.modules, helfer.__name__, helfer)
            exec(quelle, testmodul.__dict__)
            for modul, original in ORIGINALE.items():
                patch.setattr(modul, "ticket_papier_ordner", original)
            patch.delenv("KS_PAPIER_ROOT", raising=False)
            falscher_merker = dict(vorbelegt)
            patch.setattr(graph, "_PLAN_WURZEL_CACHE", falscher_merker)
            lauf = fixture(request=request)
            next(lauf)
            try:
                for modul, original in ORIGINALE.items():
                    if name in ("papier", "t2304"):
                        assert modul.ticket_papier_ordner is original
                    else:
                        assert modul.ticket_papier_ordner is not original
                        assert modul.ticket_papier_ordner(str(REPO)) is None
                if name not in ("papier", "t2304"):
                    assert Path(graph.plan_wurzel({"workspace_root": str(REPO)})) == REPO
                else:
                    assert graph._PLAN_WURZEL_CACHE is falscher_merker
            finally:
                with pytest.raises(StopIteration):
                    next(lauf)
            assert graph._PLAN_WURZEL_CACHE is falscher_merker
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
