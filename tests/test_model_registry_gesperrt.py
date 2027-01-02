#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""#3839 (Fehler 1): ein bewusst gesperrtes CLI faellt aus JEDER Wahl-Menge.

Gefangener Fehler (Praxis-Lauf nach #3483, `_runtime/recon_bericht.md`): die
gemeinsame Wahl-Menge entsteht in `model_registry`; dort fehlte die Sperr-
Erkennung (#575). Deshalb zog `eskalation.kandidaten("pruefer")` ein
`opencode`-Modell, obwohl die Startdatei als `opencode.cmd.gesperrt-575` im PATH
liegt — der Lauf endete mit LAUF-FEHLER (Binary nicht gefunden).

Kein Modell-Aufruf, kein echter PATH: der PATH ist `tmp_path` mit einer
Sperrdatei, Katalog und Runner sind Doubles.

Wichtig (Plan-Gegencheck R2): `tests/conftest.py` stubbt `alle_kandidaten` und
`_gesperrt_grund` suite-weit — die echten Funktionen werden deshalb zur
Import-Zeit festgehalten (Muster `tests/test_model_registry.py:32`).
"""
import json
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts"))

import adapter_smoke  # noqa: E402
import eskalation as es  # noqa: E402
import model_registry as mr  # noqa: E402

#: Conftest stubbt beide suite-weit; hier die echten Funktionen (Import-Zeit).
_ECHTE_ALLE_KANDIDATEN = mr.alle_kandidaten
#: Die Sperr-Erkennung liegt seit #3839 in `model_registry`; vor dem Umzug in
#: `adapter_smoke` (Rueckfall haelt den Test auch gegen den alten Stand lauffaehig,
#: damit Rot-vor-Gruen aus dem Verhalten kommt und nicht aus einem Import-Fehler).
_ECHTE_GESPERRT_GRUND = getattr(mr, "_gesperrt_grund", None) or adapter_smoke._gesperrt_grund

#: Verbotene Woerter im neuen Meldetext: `cockpit_quellen.modell_kandidaten()`
#: bricht bei JEDEM dieser beiden in den mitgelesenen Meldungen mit ValueError ab
#: (`scripts/cockpit_quellen.py:855`) — und die Meldung feuert im Normalbetrieb.
_VERBOTENE_WOERTER = ("AUSFALL", "FEHLER")


@pytest.fixture(autouse=True)
def _kein_cache():
    """S3.5 cacht je Prozess — im Test waere das ein Ueberlaeufer zwischen Faellen."""
    mr.cache_leeren()
    yield
    mr.cache_leeren()


@pytest.fixture()
def katalog_datei(tmp_path):
    """Kleiner Katalog: opencode-go/glm kommt ueber opencode, pi liefert openai."""
    p = tmp_path / "models.json"
    p.write_text(json.dumps({
        "anthropic": {"models": {"claude-opus-5": {}, "claude-sonnet-5": {}}},
        "openai": {"models": {"gpt-5.6-sol": {}}},
        "opencode-go": {"models": {"glm-5.3-flash": {"family": "glm"}}},
        "opencode": {"models": {
            "glm-5.3-flash": {"family": "glm"},
            "qwen3.8-flash": {"family": "qwen"},
        }},
    }), encoding="utf-8")
    return str(p)


#: Pi-Tabelle im echten Ausgabeformat (`pi --list-models`), eine erlaubte ID.
PI_TABELLE = ("provider  model  context  max-out  thinking  images\n"
              "openai  gpt-6.1-sol  272K  128K  yes  yes\n")


def _renner(aufgerufen=None):
    """Runner je CLI. `opencode` liefert nur dann Zeilen, wenn er gefragt wird —
    und genau das darf bei gesperrtem CLI NICHT passieren (sonst meldet
    `opencode_modelle()` bei kaltem Cache REGISTRY-AUSFALL)."""
    aufgerufen = aufgerufen if aufgerufen is not None else []

    def _opencode():
        aufgerufen.append("opencode")
        return "opencode-go/glm-5.3-flash\nopencode/glm-5.3-flash\n"
    return {"opencode": _opencode, "agy": lambda: "", "pi": lambda: PI_TABELLE}


def _sperren(monkeypatch, tmp_path):
    """Echte Sperr-Erkennung zurueck + PATH mit Sperrdatei fuer opencode."""
    monkeypatch.setattr(mr, "_gesperrt_grund", _ECHTE_GESPERRT_GRUND, raising=False)
    ordner = tmp_path / "bin"
    ordner.mkdir(exist_ok=True)
    (ordner / "opencode.cmd.gesperrt-575").write_text("", encoding="utf-8")
    monkeypatch.setenv("PATH", str(ordner))


def test_alle_kandidaten_ohne_gesperrtes_cli(monkeypatch, tmp_path, katalog_datei):
    """T1: `alle_kandidaten()` fragt ein gesperrtes CLI gar nicht erst ab.

    Der Sperr-Grund steht im PATH (`opencode.cmd.gesperrt-575`). Erwartet: kein
    einziger `opencode`-Kandidat, `opencode` wird NICHT abgefragt (sonst
    REGISTRY-AUSFALL), die Sperre wird laut gemeldet — ohne die Woerter, an
    denen das Cockpit abbricht.
    """
    _sperren(monkeypatch, tmp_path)
    aufgerufen = []
    meldungen = []
    kand = _ECHTE_ALLE_KANDIDATEN(runner=_renner(aufgerufen),
                                  katalog_pfad=katalog_datei,
                                  melder=meldungen.append)
    assert aufgerufen == [], "ein gesperrtes CLI darf gar nicht abgefragt werden"
    assert not any(k["cli"] == "opencode" for k in kand), kand
    assert ("pi", "openai/gpt-6.1-sol") in [(k["cli"], k["model"]) for k in kand]
    sperr_zeilen = [m for m in meldungen if "uebersprungen" in m and "opencode" in m]
    assert sperr_zeilen, meldungen
    assert any("#575" in m for m in sperr_zeilen)
    for wort in _VERBOTENE_WOERTER:
        assert not any(wort in m for m in sperr_zeilen), (wort, sperr_zeilen)


def test_zen_reserve_leer_bei_gesperrtem_opencode(monkeypatch, tmp_path, katalog_datei):
    """T1b: die Zen-Notfall-Reserve traegt fest `cli="opencode"` — bei Sperre leer.

    Ohne diesen Zweig liefert `zen_reserve_kandidaten()` weiter ein gesperrtes
    `opencode`-Modell an `eskalation.kandidaten(zen_reserve=True)` und
    `gegencheck.waehle_pairing()` (Plan-Gegencheck R1, Einwand 1).
    """
    _sperren(monkeypatch, tmp_path)
    meldungen = []
    reserve = mr.zen_reserve_kandidaten(
        runner=_renner(), katalog_pfad=katalog_datei, melder=meldungen.append)
    assert reserve == []
    assert any("uebersprungen" in m and "opencode" in m for m in meldungen), meldungen
    for wort in _VERBOTENE_WOERTER:
        assert not any(wort in m for m in meldungen), (wort, meldungen)


def test_eskalation_kandidaten_ohne_gesperrtes_cli(monkeypatch, tmp_path, katalog_datei):
    """T2: der gemessene Aufrufer — `eskalation.kandidaten("pruefer")`.

    Geprueft wird der echte Weg ohne `kandidaten_fn`: `_rufbare_modelle()` ruft
    selbst `model_registry.alle_kandidaten` (ohne `runner=`), deshalb wird die
    Runner-Naht dort gepatcht. Kein echter CLI-Aufruf.
    """
    _sperren(monkeypatch, tmp_path)
    monkeypatch.setattr(mr, "alle_kandidaten", _ECHTE_ALLE_KANDIDATEN)
    # Katalog aus dem Wegwerf-Ordner (kein Lesen des echten Katalogs).
    monkeypatch.setattr(mr, "katalog", lambda pfad=None, melder=None: json.loads(
        Path(katalog_datei).read_text(encoding="utf-8")))
    aufgerufen = []

    def _namen(cli, *a, **k):
        """Doppel der Zugangsliste je CLI (Systemgrenze): kein Prozess-Start."""
        if cli == "opencode":
            aufgerufen.append("opencode")
            return ["opencode-go/glm-5.3-flash", "opencode/glm-5.3-flash"]
        if cli == "pi":
            return ["openai/gpt-6.1-sol"]
        return []

    monkeypatch.setattr(mr, "_namen_fuer_cli", _namen)
    monkeypatch.setattr(mr, "_opencode_bin", lambda: "C:/fake/opencode.cmd")
    # Freigabe-Karte: pi/gpt-6.1-sol ist ein Pruefer (sonst faellt alles heraus).
    monkeypatch.setattr(es, "_bau_freigabe_quelle", lambda: {
        ("pi", "openai/gpt-6.1-sol"): {"pruefung"},
        ("opencode", "opencode-go/glm-5.3-flash"): {"pruefung"},
    })
    meldungen = []
    kand = es.kandidaten("pruefer", (), melder=meldungen.append,
                         rotation_pfad=str(tmp_path / "rotation.json"))
    assert not any(k["cli"] == "opencode" for k in kand), kand
    assert any(k["cli"] == "pi" for k in kand), kand
    assert "opencode" not in aufgerufen, "gesperrtes CLI wurde abgefragt"
