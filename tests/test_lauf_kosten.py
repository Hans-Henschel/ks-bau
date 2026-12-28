"""W-MW-1a E1: Rohangaben je Lauf, keine Dienst- oder Modell-Aufrufe.

Verify RED: die bestehende Huelle verliert Konto/Kostenart/Startstand;
test_huelle_traegt_konto_kostenart_und_stand prueft genau diesen Verlust.
"""
from argparse import Namespace
import sys
import types

import cli_adapter
import pytest


def _huelle(monkeypatch):
    gesehen = {}
    def traceable(**kw):
        def deko(kern):
            def lauf(**felder):
                gesehen.update(felder)
                gesehen["ergebnis"] = kern(**{k: v for k, v in felder.items()
                                              if k != "langsmith_extra"})
            return lauf
        return deko
    monkeypatch.setitem(sys.modules, "langsmith", types.SimpleNamespace(traceable=traceable))
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    monkeypatch.setattr(cli_adapter, "_trace_versand_nutzbar", lambda: True)
    monkeypatch.setattr(cli_adapter, "_traceparent", lambda: None)
    monkeypatch.setattr(cli_adapter, "_verbrauch_in_spur", lambda *a: None)
    monkeypatch.setattr(cli_adapter, "_LETZTER_LAUF", {})
    return gesehen


def test_huelle_traegt_konto_kostenart_und_stand(monkeypatch, tmp_path):
    # Naechster Bestand: TestE1a1Metadaten.test_metadaten_tragen_set_welle_anlass;
    # dort fehlt die Konten-/Kosten-Zusicherung.
    import cockpit_orca_limits as limits
    from utils import atomic_write_json
    pfad = tmp_path / "verlauf.json"
    atomic_write_json(pfad, {"version": 1, "series": {
        "local|codex|test|weekly": {"points": [[100, 25, 300]]}}})
    monkeypatch.setattr(limits, "VERLAUF_PFAD", pfad)
    gesehen = _huelle(monkeypatch)
    args = Namespace(cli="pi", model="openai/test", lauf_rolle="bauer")
    assert cli_adapter._mit_trace(lambda a: 4, args) == 4
    assert gesehen["konto"] == "openai"
    assert gesehen["kostenart"] == "abo"
    assert gesehen["kontingent_start"] == "test:weekly=25@100/300"
    for feld in ("konto", "kostenart", "kontingent_start"):
        assert gesehen["langsmith_extra"]["metadata"][feld] == gesehen[feld]
