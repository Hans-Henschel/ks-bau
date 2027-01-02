# -*- coding: utf-8 -*-
"""Ort-Tests gate_vorflug (#3544, W-KSBAU-2 2.2-B1)."""
from pathlib import Path

import pytest

import gate_vorflug
from _ort_hilfe import frisch, ohne_orte


@pytest.mark.parametrize(
    ("skript", "hauptkonstante"),
    [("scripts/gate_vorflug.py", "MAIN_ROOT_DEFAULT"),
     ("scripts/hygiene_checks.py", "MAIN_ROOT")],
    ids=["gate_vorflug", "hygiene_checks"],
)
def test_ort_laden_ohne_fremd_ordner(tmp_path, monkeypatch, skript, hauptkonstante):
    """Faengt: Laden prueft einen Fremd-Ordner, obwohl nur der Hauptordner noetig ist."""
    ohne_orte(monkeypatch)
    fremd = tmp_path / "fehlender_fremd_ordner"
    monkeypatch.setenv("KS_MAIN_ROOT", str(tmp_path))
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(fremd))
    assert not fremd.exists()
    modul = frisch(monkeypatch, skript)
    assert Path(getattr(modul, hauptkonstante)) == tmp_path
    assert not fremd.exists()


def test_ort_hauptordner_vorgabe_folgt_system_ort(tmp_path, monkeypatch):
    """Faengt: --main-root nimmt trotz KS_SYSTEM_ORT die gefundene Lage."""
    ohne_orte(monkeypatch)
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    modul = frisch(monkeypatch, "scripts/gate_vorflug.py")
    assert Path(modul.MAIN_ROOT_DEFAULT) == tmp_path / "Bau_System"


def test_ort_skelett_aus_ticket_entsteht_unter_papier_root(tmp_path, monkeypatch):
    """Faengt: der neue Plan landet im Arbeitsbaum statt in der Papier-Wurzel."""
    ohne_orte(monkeypatch)
    papier, baum = tmp_path / "papier", tmp_path / "baum"
    papier.mkdir()
    baum.mkdir()
    monkeypatch.setenv("KS_PAPIER_ROOT", str(papier))
    rc = gate_vorflug.main(["--repo-root", str(baum), "skelett", "--doc-typ", "hauptplan",
                            "--ticket", "1500", "--name", "ort", "--marken-json", "[]"])
    assert rc == 0
    assert (papier / "docs" / "vorhaben" / "bau-system" / "1500-ort" / "BAUPLAN_ort.md").is_file()
    assert list(baum.iterdir()) == []


def test_ort_ohne_repo_root_gilt_der_arbeitsbaum(tmp_path, monkeypatch):
    """Faengt: ohne --repo-root/--worktree wird der Code-Baum geprueft."""
    ohne_orte(monkeypatch)
    monkeypatch.setenv("REPO_ROOT", str(tmp_path))
    gesehen = []
    monkeypatch.setattr(gate_vorflug, "check_sauber", lambda _doc, root: gesehen.append(root) or [])
    monkeypatch.setattr(gate_vorflug, "check_frisch", lambda root: gesehen.append(root) or [])
    assert gate_vorflug.main(["sauber", "--doc", "x.md"]) == 0
    assert gate_vorflug.main(["frisch"]) == 0
    assert [Path(r) for r in gesehen] == [tmp_path, tmp_path]
