# -*- coding: utf-8 -*-
"""A2 (SYS-BAUSYSTEM-01) — `unpublished_report` mit Pfad-Bereich.

Der Naht-Melder selbst (`naht_module`, `naht_report`, `NAHT_LADER`) entfiel mit
W-ABBAU-4D (#1004): sein einziger Konsument, das fruehere Anmelde-Skript, und beide Lader sind
geloescht. Es bleibt, was am lebenden Vergleichs-Kern haengt:
  * `unpublished_report` verhaelt sich OHNE `pfade` unveraendert (Doc-Bereiche).
  * Mit `pfade` findet er uncommittete, committete und neue Abweichungen und
    schweigt bei Deckungsgleichheit.
"""
import os
import sys

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="leitet die Naht-Liste aus einem echten git-Wegwerf-Repo ab und prueft den Melder gegen dessen echten Stand; git ist Pruefgegenstand",
    zustaendig="SYS-BAUSYSTEM-01",
)

_HIER = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HIER)
sys.path.insert(0, os.path.join(_REPO, "scripts"))

import main_read as mr  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (git bzw. Python-CLI gegen Fixture-Repos); die Datei wurde in W-ABBAU-4B nur wegen geloeschter Alt-Module angefasst, ein Umbau auf In-Prozess-Laeufe gehoert nicht zu dieser Welle",
    zustaendig="SYS-SCHLANK-01",
)


def test_unpublished_report_ohne_pfade_bleibt_doc_bereich():
    """Die Vorgabe des vorhandenen Melders darf sich NICHT geaendert haben."""
    import inspect
    sig = inspect.signature(mr.unpublished_report)
    assert sig.parameters["pfade"].default is None
    assert sig.parameters["pfade"].kind is inspect.Parameter.KEYWORD_ONLY


def _git(root, *args):
    import subprocess
    r = subprocess.run(("git",) + args, cwd=root, capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    assert r.returncode == 0, f"git {args}: {r.stderr}"
    return r.stdout


@pytest.fixture
def git_paar(tmp_path):
    """Echtes main-Repo + Arbeitskopie. Ohne das prueft KEIN Test den
    `pfade`-Weg gegen git — er koennte still gekappt werden und alle
    uebrigen Tests blieben gruen (Audit-Beobachtung 2026-08-15)."""
    haupt = tmp_path / "haupt"
    haupt.mkdir()
    _git(haupt, "init", "-q", "-b", "main")
    _git(haupt, "config", "user.email", "t@t")
    _git(haupt, "config", "user.name", "t")
    (haupt / "scripts").mkdir()
    (haupt / "utils.py").write_text("VERSION = 1\n", encoding="utf-8")
    (haupt / "doku.md").write_text("egal\n", encoding="utf-8")
    _git(haupt, "add", "-A")
    _git(haupt, "commit", "-q", "-m", "start")

    arbeit = tmp_path / "arbeit"
    _git(tmp_path, "clone", "-q", str(haupt), str(arbeit))
    _git(arbeit, "config", "user.email", "t@t")
    _git(arbeit, "config", "user.name", "t")
    # Eigener Arbeits-Zweig — wie in Wirklichkeit: der Set-Worktree steht NIE
    # auf `main`, sonst waere `main...HEAD` immer leer und der Zustand
    # "committet-unveroeffentlicht" koennte gar nicht entstehen.
    _git(arbeit, "checkout", "-q", "-b", "welle/test")
    return str(haupt).replace("\\", "/"), str(arbeit).replace("\\", "/")


def test_pfad_bereich_findet_uncommittete_skript_abweichung(git_paar):
    """Der Kern des Melders: ein geaendertes Skript AUSSERHALB der Doc-Bereiche
    wird gefunden — genau das konnte die alte Fassung nicht."""
    haupt, arbeit = git_paar
    (__import__("pathlib").Path(arbeit) / "utils.py").write_text(
        "VERSION = 2\n", encoding="utf-8")
    treffer = mr.unpublished_report(haupt, arbeit, pfade=["utils.py"])
    assert [(e[0], e[1]) for e in treffer] == [("utils.py", "uncommittet")]


def test_pfad_bereich_findet_committete_skript_abweichung(git_paar):
    """Zweiter Zustand: committet, aber noch nicht in main."""
    import pathlib
    haupt, arbeit = git_paar
    (pathlib.Path(arbeit) / "utils.py").write_text("VERSION = 3\n",
                                                   encoding="utf-8")
    _git(arbeit, "add", "-A")
    _git(arbeit, "commit", "-q", "-m", "eigene Fassung")
    treffer = mr.unpublished_report(haupt, arbeit, pfade=["utils.py"])
    assert [(e[0], e[1]) for e in treffer] == [
        ("utils.py", "committet-unveroeffentlicht")]


def test_pfad_bereich_schweigt_bei_deckungsgleich(git_paar):
    """Kein Falsch-Alarm, wenn beide Kopien gleich sind."""
    haupt, arbeit = git_paar
    assert mr.unpublished_report(haupt, arbeit, pfade=["utils.py"]) == []


def test_pfad_bereich_findet_neues_modul_ohne_main_gegenstueck(git_paar):
    """Der Fall, den Audit-Runde 2 aufgedeckt hat: ein BRANDNEUES Naht-Modul
    liegt nur im Arbeitsbaum. Zustand ist `uncommittet` wie bei einer Aenderung
    — aber es gibt keine main-Fassung. Der Melder muss es finden, und der
    Aufrufer muss den Unterschied ueber `exists` erkennen koennen."""
    import pathlib
    haupt, arbeit = git_paar
    (pathlib.Path(arbeit) / "neues_naht_modul.py").write_text(
        "X = 1\n", encoding="utf-8")
    treffer = mr.unpublished_report(haupt, arbeit,
                                    pfade=["neues_naht_modul.py"])
    assert [(e[0], e[1]) for e in treffer] == [
        ("neues_naht_modul.py", "uncommittet")]
    # Genau diese Unterscheidung trifft die Ausgabe-Entscheidung im frueheren Anmelde-Skript:
    assert mr.exists(haupt, "main", "neues_naht_modul.py") is False
    assert mr.exists(haupt, "main", "utils.py") is True


def test_pfad_bereich_ignoriert_was_nicht_in_der_liste_steht(git_paar):
    """Der Bereichs-Filter muss wirklich filtern — sonst meldete der
    Naht-Melder fremde Aenderungen als Naht-Befund."""
    import pathlib
    haupt, arbeit = git_paar
    (pathlib.Path(arbeit) / "doku.md").write_text("geaendert\n",
                                                  encoding="utf-8")
    assert mr.unpublished_report(haupt, arbeit, pfade=["utils.py"]) == []


# W-ABBAU-4A: der Lader des frueheren Transport-Skripts ist aus NAHT_LADER entfallen.
