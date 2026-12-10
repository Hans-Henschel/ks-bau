"""Tests integrity_check.py — Bau-System-Pruefungen ohne Foto.

Herkunft: W-Integrity-Foto-RepoOnly-1 (Foto nur Repo-Code + deterministisch). Seit
W-INTEGRITY-WEGB-1 (Hans "B", 2026-10-23) gibt es kein Foto mehr: Foto-Code,
.integrity_state/baseline.json und die neun Foto-Tests sind weg (E1-E3; die neun Foto-Tests sind mit W-INTEGRITY-WEGB-1 E3 entfernt; sie sind im Testgate abgemeldet (`scripts/testgate.py ausserdienst`, W-INTEGRITY-WEGB-1)). Den Schrumpf-Schutz traegt der
Pull-Request (scripts/schrumpf_pruefung.py, tests/test_schrumpf_pruefung.py).
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import integrity_check as ic


def test_keine_app_pruefungen_mehr(monkeypatch):
    # E2 (f) W-INTEGRITY-RAUSCHEN-1: die sechs App-Pruefungen und ihr Zubehoer sind weg;
    # Bau-Pruefungen bleiben. W-INTEGRITY-WEGB-1 E3: sieben Pruefungen, kein Foto-Teil;
    # #1004: Owner-Drift entfiel (owner_drift_check.py geloescht) -> sechs.
    names = [cr.name for cr in ic.run_all_checks()]
    assert len(names) == 6, names
    assert not any("Owner-Drift" in n for n in names), names
    assert not any("Drift vs." in n or "Baseline" in n for n in names), names
    for verboten in ("Persona", "Knowledge", "JSON", "YAML", "DNA", "Frontend"):
        assert not any(verboten in n for n in names), (verboten, names)
    for gone in ("APP_UMGEZOGENE_DATEIEN", "paths", "check_json", "_user_data_glob_patterns"):
        assert not hasattr(ic, gone), gone
    for kept in ("Python-Module", "Pyflakes", "Deny-Policy-Sync"):
        assert any(kept in n for n in names), (kept, names)
    for gone in ("BASELINE_FILE", "BASELINE_TRACK_PATTERNS", "save_baseline", "check_drift"):
        assert not hasattr(ic, gone), gone
    # --baseline ist laut weg (kein Alias): Exit 2 des Aufruf-Parsers
    monkeypatch.setattr(sys, "argv", ["integrity_check.py", "--baseline"])
    with pytest.raises(SystemExit) as fehler:
        ic.main()
    assert fehler.value.code == 2
