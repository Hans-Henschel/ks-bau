#!/usr/bin/env python3
"""W-AGY-3: agy als Pruefer-Amt ohne echte Modell-Laeufe."""
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import build  # noqa: E402
import eskalation  # noqa: E402
import gegencheck as gc  # noqa: E402
import model_registry  # noqa: E402

import pytest


@pytest.fixture(autouse=True)
def _beleg_dateigrenze_der_kunstkarte(monkeypatch):
    # Historische Kunstmodelle isolieren den Familienvertrag, nicht Beleg-Lesen.
    # Die echte Beleg-Auswahl-Kette wird in test_pruef_freigabe.py geprueft.
    import pruef_freigabe
    monkeypatch.setattr(pruef_freigabe, "freigabe_gueltig", lambda basis, art: (True, ""))


def _pruefkandidaten_fixture():
    # Eigener Pool statt der veraenderbaren suite-weiten Zugangsliste.
    return [{"cli": cli, "model": model}
            for cli, model in (("opencode", "openai/gpt-5.6-sol"),
                               ("opencode", "zai-coding-plan/glm-5.2"),
                               ("claude", "sonnet"))]


def _pruefkarte_fixture():
    # Dieselben drei Kandidaten freigeben; nur die Familien-Regel ist Gegenstand.
    return {(k["cli"], k["model"]): {"freigabe": frozenset({"pruefung"})}
            for k in _pruefkandidaten_fixture()}


def test_agy_effort_leiter_und_startwert():
    assert eskalation.pruefe_effort("agy", "medium") == "medium"
    try:
        eskalation.pruefe_effort("agy", "max")
    except ValueError:
        pass
    else:
        raise AssertionError("agy/max muss abgelehnt werden")
    # #5536: startname() startet Neon auch bei -low als medium; daher medium.
    assert eskalation.regel_denkstufe("agy", "agy/gemini-4-neon-low") == "medium"
    assert eskalation.regel_denkstufe("agy", "agy/gemini-4-neon-medium") == "medium"
    # Ohne Startnamen-Zeile bleibt die im Namen angegebene Stufe erhalten.
    assert eskalation.regel_denkstufe("agy", "agy/claude-sonnet-4-6-low") == "low"


def test_jedes_fixture_pairing_hat_zwei_verschiedene_herstellerfamilien(tmp_path):
    for key in sorted(gc.NATIVE_FAMILIE):
        pairing, quelle, _reserve = gc.waehle_pairing(
            key, rotation_pfad=str(tmp_path / (key.replace(":", "_") + ".json")),
            kandidaten_fn=_pruefkandidaten_fixture,
            karte_fn=_pruefkarte_fixture, reserve_fn=lambda: [])
        assert quelle == "registry-rotation"
        familien = []
        for _cli, model in pairing:
            familie, grund = model_registry.hersteller(model)
            assert familie, (key, model, grund)
            familien.append(familie)
        assert len(familien) == 2, (key, pairing)
        assert familien[0] != familien[1], (key, pairing, familien)


def test_jedes_fixture_pair_hat_freigabe_und_zwei_familien_auch_bei_native_familie(tmp_path):
    for key in sorted(gc.NATIVE_FAMILIE):
        pairing, quelle, _reserve = gc.waehle_pairing(
            key, rotation_pfad=str(tmp_path / (key.replace(":", "_") + ".json")),
            kandidaten_fn=_pruefkandidaten_fixture,
            karte_fn=_pruefkarte_fixture, reserve_fn=lambda: [])
        assert quelle == "registry-rotation"
        karte = _pruefkarte_fixture()
        for cli, model in pairing:
            assert "pruefung" in karte[(cli, model)]["freigabe"]
        assert len({gc.familie(model) for _cli, model in pairing}) == 2
        ok, grund = gc.assert_pairing_fremd(key, pairing, karte_fn=_pruefkarte_fixture)
        assert ok, (key, grund)
    # Selbst der Router-Abrufname darf pruefen, sofern die andere Familie anders ist.
    ok, grund = gc.assert_pairing_fremd(
        "claude", (("claude", "sonnet"), ("opencode", "openai/gpt-5.6-sol")),
        karte_fn=_pruefkarte_fixture)
    assert ok, grund


def test_agy_native_key_weist_fremdes_modellhaus_ab():
    assert gc._normalize_native("agy:gemini-3.6-flash-low") == "agy:gemini"
    assert gc._normalize_native("agy:claude-sonnet-4-6") is None
    assert gc.NATIVE_FAMILIE["agy:gemini"] == "google"


def test_agy_claude_pruefer_gegen_claude_native_haengt_an_kartenfreigabe():
    paar = (("agy", "agy/claude-sonnet-4-6"),
            ("opencode", "zai-coding-plan/glm-5.3"))
    karte = {slot: {"freigabe": frozenset({"pruefung"})} for slot in paar}
    ok, grund = gc.assert_pairing_fremd(
        "claude", paar, karte_fn=lambda: karte)
    assert ok, grund  # gleiche Native-Familie ist keine Sperre mehr
    karte[paar[0]] = {"freigabe": frozenset({"bau"})}
    ok, grund = gc.assert_pairing_fremd("claude", paar, karte_fn=lambda: karte)
    assert not ok
    assert "Freigabe 'pruefung'" in grund


def test_agy_bau_freigeschaltet_pruefer_amt_bleibt():
    """W-KONT-4-INTEG: agy ist als Bau-Runner freigeschaltet (in
    SCHREIBFAEHIGE_CLIS); das PRUEFER-AMT besteht daneben UNVERAENDERT — der
    Pruef-Pfad (bau_modus=False) baut sein argv ohne Permission-Flag und ohne
    Settings-Zwang."""
    assert "agy" in build.SCHREIBFAEHIGE_CLIS
    import cli_adapter  # noqa: E402
    argv = cli_adapter._agy_argv("agy", "agy/gemini-3.7-flash-low",
                                 prompt_text="kurzer Auftrag")
    assert "stream-json" in argv
    assert "-p" in argv
    assert "--permission-mode" not in argv
    assert not any(str(a).startswith("AGY_") for a in argv)
