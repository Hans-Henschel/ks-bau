# -*- coding: utf-8 -*-
"""Ort-Tests gate_vorflug_backtest (#3544, W-KSBAU-2 2.2-B1)."""
from pathlib import Path

import pytest

import gate_vorflug_backtest as backtest
from _ort_hilfe import REPO, ohne_orte


def test_ort_backtest_sammelt_papiere_unter_papier_root(tmp_path, monkeypatch):
    """Faengt: der Doc-Bestand kommt weiter aus dem Arbeitsbaum."""
    ohne_orte(monkeypatch)
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    doc = tmp_path / "docs" / "vorhaben" / "bau-system" / "1500-ort" / "BAUPLAN_ORT.md"
    doc.parent.mkdir(parents=True)
    doc.write_text("# Plan\n", encoding="utf-8")
    docs, _blocks, _infos = backtest.backtest_sauber(str(REPO))
    assert [Path(d) for d in docs] == [doc]


def test_ort_backtest_prueft_den_arbeitsbaum(tmp_path, monkeypatch):
    """Faengt: der Lauf nimmt den Code-Baum statt des Arbeitsbaums."""
    ohne_orte(monkeypatch)
    monkeypatch.setenv("REPO_ROOT", str(tmp_path))

    class Ende(Exception):
        pass

    def ende(root):
        raise Ende(root)

    monkeypatch.setattr(backtest, "backtest_frisch", ende)
    with pytest.raises(Ende) as fund:
        backtest.main()
    assert Path(fund.value.args[0]) == tmp_path
