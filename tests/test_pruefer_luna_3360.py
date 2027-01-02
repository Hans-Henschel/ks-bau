#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Beispiel-Tests E0 zu Ticket #3360 (SYS-PRUEFER-LUNA-01), Beispiele 1 und 2.

Plan: BAUPLAN_SYS-PRUEFER-LUNA-01.md
Offline: die Karte wird aus der Referenz gelesen, die Zugangsliste ist fest
eingegeben (kein Prozessstart, kein Netz, kein Modell-Lauf).
"""
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import eskalation as es  # noqa: E402
import modellkarte  # noqa: E402

LUNA = "openai/gpt-6-luna"


def test_b1_luna_traegt_nur_recon_und_routing():
    """Beispiel 1: unter opencode und pi genau `recon` und `routing`, kein `pruefung`."""
    quelle = modellkarte.kategorie_quelle()
    for cli in ("opencode", "pi"):
        freigabe = quelle[(cli, LUNA)]["freigabe"]
        assert freigabe == frozenset({"recon", "routing"}), (cli, sorted(freigabe))
        assert "pruefung" not in freigabe


def test_b2_luna_ist_kein_pruefer_aber_weiter_prozess_kandidat():
    """Beispiel 2: `kandidaten('pruefer')` ohne Luna, Meldung nennt sie, `prozess` führt sie."""
    liste = [{"cli": "opencode", "model": LUNA},
             {"cli": "opencode", "model": "openai/gpt-6.1-sol"},
             {"cli": "claude", "model": "claude-sonnet-5-6"}]
    meldungen = []
    pruefer = es.kandidaten(
        "pruefer", (), melder=meldungen.append,
        kandidaten_fn=lambda: [dict(k) for k in liste])
    modelle = [k["model"] for k in pruefer]
    assert not any("gpt-6-luna" in m for m in modelle), modelle
    assert "openai/gpt-6.1-sol" in modelle and "claude-sonnet-5-6" in modelle, modelle
    assert any(t.startswith(es.PRUEF_FREIGABE_MARKE) and "gpt-6-luna" in t
               for t in meldungen), meldungen
    prozess = [k["model"] for k in es.kandidaten(
        "prozess", (), melder=lambda _t: None,
        kandidaten_fn=lambda: [dict(k) for k in liste])]
    assert LUNA in prozess, prozess
