#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ticket #5277: Modell-Wechsel Opus/Sonnet 5.5 -> 5.6; gpt-6.1-sol bleibt.

Hans 2026-12-21: "Opus 5.6 loest Opus 5.5 bei uns ab"; Nachtrag zum selben Tag
(Ticket-Kommentar 7927801504): "Sol 6.2 vorerst nicht umstellen" — `gpt-6.2-sol`
wird NICHT eingetragen.

Belegte Probelaeufe 2026-12-21 (Router, gemessen): `claude -p ... --model
claude-opus-5-6 --output-format json` -> `modelUsage` nennt `claude-opus-5-6`,
Antwort OK (stderr-Warnung `[claude-code:unrecognized_model]`, die API bedient
die Kennung); dito `claude-sonnet-5-6`.
"""
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import model_registry as mr  # noqa: E402

#: Conftest stubbt `model_registry.alle_kandidaten` suite-weit; dieser Test
#: braucht die ECHTE Filterkette (Vorbild tests/test_model_registry.py:32).
_ECHTE_ALLE_KANDIDATEN = mr.alle_kandidaten


def test_allowlist_modellwechsel_5277(tmp_path):
    """Opus/Sonnet 5.6 sind freigegeben, 5.5 nicht mehr; openai unveraendert."""
    # (a) Familien-Positivliste anthropic: 5.6 rein, 5.5 raus, Haiku 5.5 bleibt.
    anthropic = mr.FAMILIEN_ALLOWLIST["anthropic"]
    assert {"claude-opus-5-6", "claude-sonnet-5-6"} <= anthropic, anthropic
    assert {"claude-opus-5-5", "claude-sonnet-5-5"}.isdisjoint(anthropic), anthropic
    assert "claude-haiku-5-5" in anthropic, anthropic
    # (b) openai-Familie unveraendert: gpt-6.1-sol drin, gpt-6.2-sol NICHT.
    openai = mr.FAMILIEN_ALLOWLIST["openai"]
    assert "gpt-6.1-sol" in openai, openai
    assert "gpt-6.2-sol" not in openai, openai
    # (c) Echter Ablauf: Katalog fuehrt alt und neu; die Familien-Positivliste
    #     filtert 5.5 LAUT heraus und laesst 5.6 als Kandidat durch.
    pfad = tmp_path / "models.json"
    pfad.write_text(json.dumps({"anthropic": {"models": {
        "claude-opus-5-6": {}, "claude-sonnet-5-6": {},
        "claude-opus-5-5": {}, "claude-sonnet-5-5": {},
    }}}), encoding="utf-8")
    roh = "\n".join(["openai/gpt-6.1-sol", "openai/gpt-6.2-sol"])
    meldungen = []
    # Prozess-Zwischenspeicher leeren: der Vorgaengertest
    # tests/test_gegencheck_ueberspez_3646.py ruft die echte Zugangsliste ab und
    # legt ihr Ergebnis (auch (None, None)) in mr._CACHE ab, unabhaengig vom
    # katalog_pfad — sonst sieht dieser Test den geerbten Ausfall statt tmp_path
    # (CI-Lauf 51654647853, Teil 4, zweimal rot).
    mr._CACHE.clear()
    kandidaten = _ECHTE_ALLE_KANDIDATEN(
        runner=lambda: roh, katalog_pfad=str(pfad), melder=meldungen.append)
    modelle = {k["model"] for k in kandidaten}
    assert {"claude-opus-5-6", "claude-sonnet-5-6"} <= modelle, modelle
    assert {"claude-opus-5-5", "claude-sonnet-5-5"}.isdisjoint(modelle), modelle
    assert "openai/gpt-6.1-sol" in modelle, modelle
    assert "openai/gpt-6.2-sol" not in modelle, modelle
    # Der Ausschluss der alten Kennungen ist laut (P0 "keine stillen Limits").
    for alt in ("claude-opus-5-5", "claude-sonnet-5-5"):
        assert any("FAMILIEN_ALLOWLIST" in m and alt in m
                   for m in meldungen), (alt, meldungen)


def test_claude_gemessen_ergaenzt_katalog_5277(tmp_path):
    """Audit c58defa00d23 Befund 1: Katalog-Hinterherhang macht 5.6 unwaehlbar.

    Gefangener Fehler (RED auf 300d334d86): `claude_modelle()` nimmt
    Claude-Namen NUR aus dem Katalog; der fuehrt (Router-Messung 2026-12-22,
    auch nach `opencode models --refresh`) nur claude-opus-5-5/claude-sonnet-5-5,
    keine 5.6. Opus/Sonnet verschwanden dann komplett aus der Kandidatenmenge
    und `pruefe_modellname` lehnte die 5.6-IDs als "in der Zugangsliste nicht
    enthalten" ab. Seit #5536 liefert die Modellkarte alle Claude-Namen.
    """
    mr._CACHE.clear()
    pfad = tmp_path / "models.json"
    # Katalog, der NUR die alten Kennungen fuehrt (Gemessener Ist-Stand).
    pfad.write_text(json.dumps({"anthropic": {"models": {
        "claude-opus-5-5": {}, "claude-sonnet-5-5": {},
    }}}), encoding="utf-8")
    meldungen = []
    liste, quelle = mr.claude_modelle(
        pfad=str(pfad), cache=False, melder=meldungen.append)
    # #5536: Kartenquelle statt Katalog-Ergaenzung; dieselben 5.6-IDs bleiben Pflicht.
    assert quelle == "modellkarte", (quelle, meldungen)
    # Die gemessenen 5.6-IDs sind Kandidat, auch ohne Katalog-Eintrag.
    assert {"claude-opus-5-6", "claude-sonnet-5-6"} <= set(liste), liste
    # Keine Doppelung, wenn der Katalog einen Namen schon fuehrt.
    assert len(liste) == len(set(liste)), liste
    # (b) Dieselben Namen durch den ECHTEN Kandidaten-Weg (Filterkette inklusive):
    #     FAMILIEN_ALLOWLIST["anthropic"] haelt die 5.6-IDs, sie bleiben drin.
    roh = "\n".join(["openai/gpt-6.1-sol", "openai/gpt-6.2-sol"])
    kandidaten = _ECHTE_ALLE_KANDIDATEN(
        runner=lambda: roh, katalog_pfad=str(pfad), melder=meldungen.append)
    modelle = {k["model"] for k in kandidaten}
    assert {"claude-opus-5-6", "claude-sonnet-5-6"} <= modelle, modelle
    # (c) Die ausdrueckliche Nennung wird nicht abgelehnt (B13-Pfad).
    for name in ("claude-opus-5-6", "claude-sonnet-5-6"):
        ok, meldung = mr.pruefe_modellname(
            "claude", name, katalog_pfad=str(pfad), melder=meldungen.append)
        assert ok, (name, meldung)


def test_nachzug_tabellen_5277():
    """Nachzug #5277: Modellkarte, 1M-Kontextliste, Preistabelle und Alias-Messfakt."""
    import kontext_fuellstand as kf
    import langfuse_modelle as lm
    import modellkarte as mk

    # (a) #5536: Sonnet 5.6 behaelt die Freigabe, 5.5 verliert die Alias-Ausnahme;
    # Opus 5.6 traegt ausschliesslich das Zeichen fuer den festen Code-Review.
    quelle = mk.kategorie_quelle()
    assert ("claude", "claude-sonnet-5-6") in quelle, "claude-sonnet-5-6 fehlt in Modellkarte"
    assert ("claude", "claude-opus-5-6") in quelle, "claude-opus-5-6 fehlt in Modellkarte"
    assert quelle[("claude", "claude-sonnet-5-5")]["freigabe"] == frozenset()
    assert quelle[("claude", "claude-sonnet-5-6")]["freigabe"] == frozenset(
        {"pruefung", "bau", "recon"})
    assert quelle[("claude", "claude-opus-5-6")]["freigabe"] == frozenset({"code-review"})

    # (b) Kontext-Fuellstand: beide 5.6-IDs in nativer 1M-Liste.
    assert {"claude-opus-5-6", "claude-sonnet-5-6"} <= kf.CLAUDE_NATIVE_1M_MODELLE

    # (c) Langfuse-Preistabelle: beide 5.6-IDs mit Preisen und eigenem Abrufdatum.
    erwartete_preise = {
        "claude-opus-5-6": {
            "eingabe": 4.0, "ausgabe": 20.0, "cache_lesen": 0.20,
            "cache_schreiben_5m": 5.0, "cache_schreiben_1h": 8.0,
        },
        "claude-sonnet-5-6": {
            "eingabe": 2.0, "ausgabe": 10.0, "cache_lesen": 0.10,
            "cache_schreiben_5m": 2.5, "cache_schreiben_1h": 4.0,
        },
    }
    assert lm.ABRUF_DATUM == "2026-10-22"
    for name, preise in erwartete_preise.items():
        assert name in lm.MODELLE, f"{name} fehlt in langfuse_modelle.MODELLE"
        eintrag = lm.MODELLE[name]
        assert eintrag["quelle"] == lm.PREISQUELLE
        assert eintrag["abruf"] == "2026-12-21"
        assert len(eintrag["stufen"]) == 1
        assert eintrag["stufen"][0]["bedingung"] is None
        assert eintrag["stufen"][0]["preise"] == preise

    # (d) Alias-Messfakt: Ziele aus Tabelle B (gemessen 2026-12-25, #5536).
    assert mk.agent_alias("sonnet") == "claude-sonnet-5-6"
    assert mk.agent_alias("opus") == "claude-opus-5-6"
    assert mk.agent_alias("haiku") == "claude-haiku-5-5"
    assert "2026-12-25" in mk.AGENT_ALIAS_STAND


def test_register_modelle_deckung_5277():
    """Audit c58defa00d23 Befund 2 + Prueferhinweis fremd-r0-s0-v0-3.

    Gefangener Fehler (RED auf 300d334d86): `_register_modelle()` verlangt
    Deckungsgleichheit zwischen langfuse_modelle.MODELLE und
    FAMILIEN_ALLOWLIST["anthropic"]; die noch gefuehrten 5.5-Eintraege zaehlten
    als "ohne Register" und brachen zeigen/pruefen/anlegen mit Exit 3. Die
    alten Preise bleiben seit #5536 unabhaengig von heutiger Freigabe erhalten.
    Eine Sonderkennung ist dafuer nicht mehr noetig. Direkt
    `_register_modelle()` aufrufen (nicht nur den Dict-Inhalt pruefen).
    """
    import langfuse_modelle as lm

    # #5536: Vertragswechsel, keine Abschwaechung: alte Preise bleiben auch ohne
    # Sonderkennung abrufbar, duerfen aber nicht in die heutige Auswahl gelangen.
    assert "claude-opus-5-5" in lm.MODELLE
    assert "claude-sonnet-5-5" in lm.MODELLE
    assert "historisch" not in lm.MODELLE["claude-opus-5-5"]
    assert "historisch" not in lm.MODELLE["claude-sonnet-5-5"]
    assert "historisch" not in lm.MODELLE["claude-sonnet-5-6"]
    assert "historisch" not in lm.MODELLE["claude-opus-5-6"]
    # Register-Drift direkt am echten Ablauf pruefen: nicht None.
    ergebnis = lm._register_modelle()
    assert ergebnis is not None, "Register-Drift: _register_modelle() bricht ab"
    assert ergebnis == sorted(mr.FAMILIEN_ALLOWLIST["anthropic"])
    assert {"claude-opus-5-5", "claude-sonnet-5-5"}.isdisjoint(ergebnis)
