"""test_jev_client.py -- Einheitstests fuer den Jev-Aufruf-Baustein (W-MODELLEINSATZ-0).

Alle Faelle laufen ohne Netz (Attrappe: `httpx2.MockTransport` wird ueber
`langchain_typesafe.classifier.httpx2.Client` in den echten `TypeSafeClassifier`
injiziert) -- bis auf den einen markierten Live-Test, der nur mit gesetztem
`ZEN_API_KEY` laeuft und sonst mit lauter Begruendung uebersprungen wird.

Repo-Konvention fuer bedingt uebersprungene Tests: `@pytest.mark.skipif(...)` mit
benanntem Grund (Muster aus einem früheren Vertrags-Test) -- kein eigener `pytest.ini`-Marker `live`
gefunden (grep ueber `pytest.ini`/`tests/*.py`, 2026-09-26); der Live-Test folgt
deshalb demselben skipif-Muster statt einen neuen Mechanismus zu erfinden.
"""

from __future__ import annotations

import os
from pathlib import Path

import httpx2
import pytest
from langchain_typesafe import Choice, Noul, Score

import langchain_typesafe.classifier as _classifier_mod

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import jev_client  # noqa: E402


# --- Hilfsfunktionen ---------------------------------------------------------


_ECHTER_HTTPX2_CLIENT = httpx2.Client


def _mock_client_factory(handler):
    """Baut eine Factory, die `httpx2.Client(timeout=...)` durch eine
    MockTransport-Variante ersetzt -- dieselbe Konstruktions-Stelle, die
    `TypeSafeClassifier._build_clients` beim Fehlen eines eigenen Clients
    aufruft (installiertes Paket: langchain_typesafe/classifier.py:267-273).
    Nutzt bewusst die vor jedem Monkeypatch gesicherte Original-Klasse, sonst
    ruft die Attrappe sich selbst rekursiv auf."""

    def factory(*args, **kwargs):
        kwargs.pop("transport", None)
        timeout = kwargs.get("timeout")
        return _ECHTER_HTTPX2_CLIENT(
            transport=httpx2.MockTransport(handler), timeout=timeout
        )

    return factory


@pytest.fixture(autouse=True)
def _kein_echtes_netz(monkeypatch):
    """Sicherheitsnetz: jeder Test, der `httpx2.Client` nicht selbst patcht,
    bekommt trotzdem eine Attrappe -- kein Test darf real ins Netz."""

    def _verweigert(request):
        raise AssertionError(
            "Test hat versucht, echtes HTTP zu senden: %r" % (request,)
        )

    monkeypatch.setattr(
        _classifier_mod.httpx2, "Client", _mock_client_factory(_verweigert)
    )


# --- Fehlender Schluessel -----------------------------------------------------


def test_frage_ohne_zen_api_key_wirft_fail_closed(monkeypatch):
    monkeypatch.delenv("ZEN_API_KEY", raising=False)
    with pytest.raises(jev_client.JevSchluesselFehlt) as exc:
        jev_client.frage("Lage", {"dringend": Noul(instructions="Ist das dringend?")})
    # Meldung nennt den Variablennamen, nie einen Wert.
    assert "ZEN_API_KEY" in str(exc.value)


def test_frage_mit_leerem_zen_api_key_wirft_fail_closed(monkeypatch):
    monkeypatch.setenv("ZEN_API_KEY", "")
    with pytest.raises(jev_client.JevSchluesselFehlt):
        jev_client.frage("Lage", {"dringend": Noul(instructions="Ist das dringend?")})


# --- Antwort-Mapping -----------------------------------------------------------


def test_frage_noul_antwort_mapping(monkeypatch):
    monkeypatch.setenv("ZEN_API_KEY", "dummy-test-schluessel")

    def handler(request):
        return httpx2.Response(
            200,
            json={
                "model": "jev-1.13-free",
                "answers": {"dringend": {"type": "noul", "noul": 0.97}},
                "usage": {},
            },
        )

    monkeypatch.setattr(
        _classifier_mod.httpx2, "Client", _mock_client_factory(handler)
    )

    ergebnis = jev_client.frage(
        "Kunde schreibt: Server down.",
        {"dringend": Noul(instructions="Ist diese Nachricht dringend?")},
    )
    assert set(ergebnis.keys()) == {"dringend"}
    antwort = ergebnis["dringend"]
    assert antwort.type == "noul"
    assert antwort.noul == pytest.approx(0.97)


def test_frage_choice_antwort_mapping(monkeypatch):
    monkeypatch.setenv("ZEN_API_KEY", "dummy-test-schluessel")

    def handler(request):
        return httpx2.Response(
            200,
            json={
                "model": "jev-1.13-free",
                "answers": {
                    "route": {
                        "type": "choice",
                        "choice": "a",
                        "probabilities": {"a": 0.7, "b": 0.3},
                        "confidence": 0.7,
                    }
                },
                "usage": {},
            },
        )

    monkeypatch.setattr(
        _classifier_mod.httpx2, "Client", _mock_client_factory(handler)
    )

    ergebnis = jev_client.frage(
        "Lage",
        {"route": Choice(instructions="Welcher Weg?", criteria={"a": "Weg A", "b": "Weg B"})},
    )
    antwort = ergebnis["route"]
    assert antwort.type == "choice"
    assert antwort.choice == "a"
    assert antwort.probabilities == {"a": 0.7, "b": 0.3}


def test_frage_score_antwort_mapping(monkeypatch):
    monkeypatch.setenv("ZEN_API_KEY", "dummy-test-schluessel")

    def handler(request):
        return httpx2.Response(
            200,
            json={
                "model": "jev-1.13-free",
                "answers": {
                    "bewertung": {
                        "type": "score",
                        "score": 4,
                        "legend": {1: "schlecht", 5: "gut"},
                        "probabilities": {4: 0.6, 5: 0.4},
                        "confidence": 0.6,
                    }
                },
                "usage": {},
            },
        )

    monkeypatch.setattr(
        _classifier_mod.httpx2, "Client", _mock_client_factory(handler)
    )

    ergebnis = jev_client.frage(
        "Lage",
        {"bewertung": Score(instructions="Wie gut?", criteria=["schlecht", "mittel", "gut", "sehr gut", "top"])},
    )
    antwort = ergebnis["bewertung"]
    assert antwort.type == "score"
    assert antwort.score == 4


# --- model/timeout/base_url werden korrekt durchgereicht -----------------------


def test_frage_gibt_model_timeout_base_url_an_das_paket_weiter(monkeypatch):
    monkeypatch.setenv("ZEN_API_KEY", "dummy-test-schluessel")
    gesehen = {}

    orig_init = _classifier_mod.TypeSafeClassifier.__init__

    def spy_init(self, *args, **kwargs):
        gesehen.update(kwargs)
        return orig_init(self, *args, **kwargs)

    monkeypatch.setattr(_classifier_mod.TypeSafeClassifier, "__init__", spy_init)

    def handler(request):
        return httpx2.Response(
            200,
            json={"model": "jev-1.13-free", "answers": {}, "usage": {}},
        )

    monkeypatch.setattr(
        _classifier_mod.httpx2, "Client", _mock_client_factory(handler)
    )

    jev_client.frage("Lage", {}, model="jev-abweichend", timeout=12.5)

    assert gesehen["model"] == "jev-abweichend"
    assert gesehen["timeout"] == 12.5
    assert gesehen["base_url"] == jev_client.ZEN_BASE_URL
    assert gesehen["api_key"] == "dummy-test-schluessel"


def test_frage_nutzt_defaults_wenn_nicht_angegeben(monkeypatch):
    monkeypatch.setenv("ZEN_API_KEY", "dummy-test-schluessel")
    gesehen = {}

    orig_init = _classifier_mod.TypeSafeClassifier.__init__

    def spy_init(self, *args, **kwargs):
        gesehen.update(kwargs)
        return orig_init(self, *args, **kwargs)

    monkeypatch.setattr(_classifier_mod.TypeSafeClassifier, "__init__", spy_init)

    def handler(request):
        return httpx2.Response(
            200,
            json={"model": "jev-1.13-free", "answers": {}, "usage": {}},
        )

    monkeypatch.setattr(
        _classifier_mod.httpx2, "Client", _mock_client_factory(handler)
    )

    jev_client.frage("Lage", {})

    assert gesehen["model"] == jev_client.DEFAULT_MODEL == "jev-1.13-free"
    assert gesehen["timeout"] == jev_client.DEFAULT_TIMEOUT == 30.0
    assert gesehen["base_url"] == "https://opencode.ai/zen"


# --- Netz-/HTTP-Fehler werden nicht verschluckt ---------------------------------


def test_frage_bei_http_fehler_wird_exception_durchgereicht(monkeypatch):
    monkeypatch.setenv("ZEN_API_KEY", "dummy-test-schluessel")

    def handler(request):
        return httpx2.Response(500, json={"error": "kaputt"})

    monkeypatch.setattr(
        _classifier_mod.httpx2, "Client", _mock_client_factory(handler)
    )

    with pytest.raises(Exception):
        jev_client.frage("Lage", {"dringend": Noul(instructions="?")})


def test_frage_bei_verbindungsfehler_wird_exception_durchgereicht(monkeypatch):
    monkeypatch.setenv("ZEN_API_KEY", "dummy-test-schluessel")

    def handler(request):
        raise httpx2.ConnectError("Verbindung abgelehnt", request=request)

    monkeypatch.setattr(
        _classifier_mod.httpx2, "Client", _mock_client_factory(handler)
    )

    with pytest.raises(Exception):
        jev_client.frage("Lage", {"dringend": Noul(instructions="?")})


# --- Live-Test (kein Netz-Skip-Mechanismus im Repo -> Repo-Konvention skipif) ---


@pytest.mark.skipif(
    not (os.environ.get("ZEN_API_KEY") and os.environ.get("KS_LIVE_TESTS") == "1"),
    reason="bewusst: Live-Test braucht ZEN_API_KEY und KS_LIVE_TESTS=1 -- nicht beides "
    "gesetzt, wird uebersprungen (nicht still, kein Fehlschlag; Werte nie geloggt).",
)
def test_frage_live_gegen_zen_endpoint():
    """Echter Lauf gegen den Zen-Endpoint -- NUR mit Hans-Go je Lauf (P0-Regel
    'jeder Generierungslauf braucht ein eigenes Go' sinngemaess auf Modell-Laeufe).
    Wird in dieser Welle NICHT ausgefuehrt."""
    ergebnis = jev_client.frage(
        "Kunde schreibt: Server ist seit einer Stunde down.",
        {"dringend": Noul(instructions="Ist diese Nachricht dringend?")},
    )
    antwort = ergebnis["dringend"]
    assert antwort.type == "noul"
    assert 0.0 <= antwort.noul <= 1.0
