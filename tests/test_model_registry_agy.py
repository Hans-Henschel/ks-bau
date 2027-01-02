#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests fuer W-AGY-2 in scripts/model_registry.py.

Alle Tests laufen OHNE Prozess-Start: `agy models` wird ueber `runner=` ersetzt.
"""

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import model_registry as mr      # noqa: E402


AGY_MODELS = "\n".join([
    "Fetching available models...",
    "ID\tName",
    "gemini-3.7-flash-high\tGemini 3.7 Flash (High)",
    "gemini-3.6-flash-low\tGemini 3.6 Flash (Low)",
    "claude-sonnet-4-6\tClaude Sonnet 4.6 (Thinking)",
    "gpt-oss-120b-medium\tGPT-OSS 120B (Medium)",
])


def _runner(text=AGY_MODELS):
    return lambda: text


@pytest.fixture(autouse=True)
def _kein_cache():
    mr.cache_leeren()
    yield
    mr.cache_leeren()


def test_agy_modelle_qualifiziert_rohe_ids():
    liste, quelle = mr.agy_modelle(runner=_runner())
    assert quelle == "registry"
    assert "agy/gemini-3.6-flash-low" in liste
    assert "gemini-3.6-flash-low" not in liste


def test_agy_modelle_ignoriert_statuszeile():
    liste, _quelle = mr.agy_modelle(runner=_runner())
    assert "agy/Fetching available models..." not in liste
    assert "agy/ID" not in liste
    assert all("Fetching" not in eintrag for eintrag in liste)


def test_agy_modelle_ignoriert_kleingeschriebene_kopfzeilen():
    liste, quelle = mr.agy_modelle(runner=_runner("\n".join([
        "id\tname",
        "model_id\tName",
        "gemini-3.6-flash-low\tGemini 3.6 Flash (Low)",
    ])))

    assert quelle == "registry"
    assert "agy/id" not in liste
    assert "agy/model_id" not in liste
    assert "agy/gemini-3.6-flash-low" in liste


def test_agy_registry_ausfall_meldet_laut():
    meldungen = []

    def kaputt():
        raise RuntimeError("kaputt")

    liste, quelle = mr.agy_modelle(runner=kaputt, melder=meldungen.append)
    assert liste is None and quelle is None
    assert any("REGISTRY-AUSFALL" in m and "agy" in m for m in meldungen)


def test_agy_gemini_hersteller_ist_google():
    fam, quelle = mr.hersteller("agy/gemini-3.6-flash-low")
    assert fam == "google"
    assert quelle


@pytest.mark.parametrize("modell, anzeigename", [
    ("agy/gemini-3.7-flash-high", "Gemini 3.7 Flash (High)"),
    ("agy/gemini-3.7-flash-medium", "Gemini 3.7 Flash (Medium)"),
    ("agy/gemini-3.7-flash-low", "Gemini 3.7 Flash (Low)"),
])
def test_agy_gemini_37_hersteller_ist_belegt(modell, anzeigename):
    fam, quelle = mr.hersteller(modell)
    assert fam == "google"
    assert anzeigename in quelle


def test_agy_claude_bleibt_anthropic_statt_google():
    fam, quelle = mr.hersteller("agy/claude-sonnet-4-6")
    assert fam == "anthropic"
    assert "Claude Sonnet" in quelle


def test_agy_quellen_zitate_sind_live_namen():
    assert "Claude Sonnet 4.6 (Thinking)" in mr.hersteller(
        "agy/claude-sonnet-4-6")[1]
    assert "Claude Opus 4.6 (Thinking)" in mr.hersteller(
        "agy/claude-opus-4-6-thinking")[1]

    gpt_oss_quelle = mr.hersteller("agy/gpt-oss-120b-medium")[1]
    assert "GPT-OSS 120B (Medium)" in gpt_oss_quelle
    assert "Marke" in gpt_oss_quelle
    assert "Hersteller" not in gpt_oss_quelle


def test_agy_unbekannt_meldet_recherchebedarf():
    fam, grund = mr.hersteller("agy/unbekannt-xyz")
    assert fam is None
    assert "Durchreicher" in grund
    meldung = mr.recherche_meldung("agy/unbekannt-xyz")
    assert "agy/unbekannt-xyz" in meldung
    assert "RECHERCHE NOETIG" in meldung


def test_agy_rohe_id_hat_keine_herkunft():
    fam, grund = mr.hersteller("gemini-3.6-flash-low")
    assert fam is None
    assert "kein Anbieter-Konto" in grund


def test_herstellerbelege_sind_an_durchreicher_gebunden():
    assert mr.hersteller("opencode/laguna-s-2.1-free")[0] == "poolside"
    assert mr.hersteller("agy/gemini-3.6-flash-low")[0] == "google"

    fam, grund = mr.hersteller("agy/laguna-s-2.1-free")
    assert fam is None
    assert "Durchreicher" in grund

    fam, grund = mr.hersteller("opencode/gemini-3.6-flash-low")
    assert fam is None
    assert "Durchreicher" in grund

    fam, grund = mr.hersteller("agy/big-pickle")
    assert fam is None
    assert "Durchreicher" in grund

    fam, grund = mr.hersteller("opencode/big-pickle")
    assert fam is None
    assert "stealth model" in grund


def test_pruefe_modellname_agy_nimmt_qualifiziert_und_lehnt_roh_ab():
    runner = {"agy": _runner(), "opencode": _runner("")}
    ok, meldung = mr.pruefe_modellname(
        "agy", "agy/gemini-3.6-flash-low", runner=runner)
    assert ok is True, meldung

    ok, meldung = mr.pruefe_modellname(
        "agy", "gemini-3.6-flash-low", runner=runner)
    assert ok is False
    assert "agy/gemini-3.6-flash-low" in meldung


def test_pruefe_modellname_opencode_startet_agy_nicht():
    def agy_darf_nicht_laufen():
        raise AssertionError("agy models wurde fuer opencode gestartet")

    runner = {
        "opencode": _runner("opencode-go/deepseek-v4.1-flash"),
        "agy": agy_darf_nicht_laufen,
    }
    ok, meldung = mr.pruefe_modellname(
        "opencode", "opencode-go/deepseek-v4.1-flash", runner=runner)
    assert ok is True, meldung


def test_pruefe_modellname_unbekannte_cli_bleibt_fail_closed():
    ok, meldung = mr.pruefe_modellname(
        "erfunden", "agy/gemini-3.6-flash-low",
        runner={"agy": _runner(), "opencode": _runner("")})
    assert ok is False
    assert "Unbekannte CLI" in meldung


@pytest.mark.parametrize("modell, familie", [
    ("opencode-go/deepseek-v4.1-flash", "deepseek"),
    ("opencode-go/glm-5.3-flash", "zai"),
])
def test_freigegebene_go_familien_ohne_lokalen_katalog(modell, familie):
    """#3360: ein frischer CI-Runner hat keinen opencode-Katalog im Home."""
    hersteller, quelle = mr.hersteller(modell, katalog_daten={})
    assert hersteller == familie
    assert "REFERENZ_Modell-Kategorien-v0.md" in quelle
    # Der Beleg gilt nur fuer genau diesen Durchreicher und Modellnamen.
    assert mr.hersteller("unbekannt/" + modell.split("/", 1)[1],
                         katalog_daten={})[0] is None
    assert mr.hersteller(modell + "-unbelegt", katalog_daten={})[0] is None
