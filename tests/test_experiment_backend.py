"""W-LANGFUSE-EXPERIMENTE-1 E1 — experiment_backend.py mit Fake-Client (kein Netz)."""
from __future__ import annotations

import sys
import types
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import experiment_backend as eb  # noqa: E402


class FakeClient:
    """Bildet das gemessene Server-Verhalten nach: Datensatz und Item sind Upserts."""

    def __init__(self):
        self.datensaetze = {}
        self.items = {}
        self.aufrufe = []

    def create_dataset(self, *, name, description=None):
        self.aufrufe.append(("create_dataset", name))
        self.datensaetze.setdefault(name, {"name": name, "description": description})
        return self.datensaetze[name]

    def create_dataset_item(self, *, dataset_name, id, input=None,  # noqa: A002
                            expected_output=None, metadata=None):
        self.items.setdefault(dataset_name, {})[id] = types.SimpleNamespace(
            id=id, input=input, expected_output=expected_output, metadata=metadata)
        return self.items[dataset_name][id]

    def get_dataset(self, name):
        return types.SimpleNamespace(items=list(self.items.get(name, {}).values()))


def test_client_ohne_variable_wirft_ohne_werte(monkeypatch):
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://geheim-url.invalid")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-testwert-123")
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    with pytest.raises(eb.VoraussetzungFehlt) as exc:
        eb.hole_client()
    meldung = str(exc.value)
    assert "LANGFUSE_SECRET_KEY" in meldung
    assert "geheim-url" not in meldung
    assert "pk-testwert-123" not in meldung


def test_client_bekommt_gemessenen_lesetimeout(monkeypatch):
    """#3028 Runde 2: der SDK-Standard (5 s, langfuse 5.0.2) liegt unter der
    gemessenen normalen Lesung (bis 50,8 s) — der Client traegt den gemessenen
    Wert als ausdrueckliches Limit."""
    erhalten = {}
    klasse = type("Langfuse", (), {"__init__": lambda self, **kw: erhalten.update(kw)})
    modul = types.ModuleType("langfuse")
    modul.Langfuse = klasse
    monkeypatch.setitem(sys.modules, "langfuse", modul)
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://geheim-url.invalid")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-testwert-123")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-testwert-123")
    eb.hole_client()
    assert erhalten["timeout"] == eb.LESE_TIMEOUT_S == 300
    # 300 = gemessene Lesung 50,8 s (ks-pruefurteil-audit, 2026-12-01) mit ~6-facher Reserve.


def test_datensatz_sichern_zweimal_ein_datensatz():
    fake = FakeClient()
    eb.datensatz_sichern("ds", "Beschreibung", client=fake)
    eb.datensatz_sichern("ds", "Beschreibung", client=fake)
    assert len(fake.datensaetze) == 1
    assert fake.aufrufe == [("create_dataset", "ds"), ("create_dataset", "ds")]


def test_beispiel_ablegen_gleiche_id_ein_item():
    fake = FakeClient()
    eb.beispiel_ablegen("ds", "a-1", "x", "y", {"n": 1}, client=fake)
    eb.beispiel_ablegen("ds", "a-1", "x2", "y2", {"n": 2}, client=fake)
    assert len(fake.items["ds"]) == 1
    assert fake.items["ds"]["a-1"].input == "x2"


def test_beispiele_lesen_form():
    fake = FakeClient()
    eb.beispiel_ablegen("ds", "a-1", "abc", "cba", {"q": "t"}, client=fake)
    eb.beispiel_ablegen("ds", "a-2", "hi", "ih", None, client=fake)
    assert eb.beispiele_lesen("ds", client=fake) == [
        {"id": "a-1", "input": "abc", "expected": "cba", "metadata": {"q": "t"},
         "created_at": None},
        {"id": "a-2", "input": "hi", "expected": "ih", "metadata": None,
         "created_at": None},
    ]


def test_beispiele_lesen_reicht_created_at_durch():
    zeit = datetime(2026, 10, 30, 12, 0, tzinfo=timezone.utc)
    fake = FakeClient()
    eb.beispiel_ablegen("ds", "a-1", "abc", "cba", None, client=fake)
    fake.items["ds"]["a-1"].created_at = zeit
    (eintrag,) = eb.beispiele_lesen("ds", client=fake)
    assert eintrag["created_at"] is zeit


def _ergebnis(*ids):
    return types.SimpleNamespace(item_results=[
        types.SimpleNamespace(item=types.SimpleNamespace(id=i)) for i in ids])


def test_lauf_pruefen_unvollstaendig_nennt_fehlende_id():
    with pytest.raises(eb.LaufUnvollstaendig) as exc:
        eb.lauf_pruefen(_ergebnis("a-1"), ["a-1", "a-2"])
    assert "a-2" in str(exc.value)


def test_lauf_pruefen_vollstaendig():
    eb.lauf_pruefen(_ergebnis("a-1", "a-2"), ["a-1", "a-2"])


def test_max_nebenlaeufigkeit():
    assert eb.MAX_NEBENLAEUFIGKEIT == 1
