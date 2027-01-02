#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SYS-MODELLKARTE-01 Welle 1: Tests fuer den Referenz-Leser scripts/modellkarte.py.

Gepueft wird gegen die ECHTE Referenz-Datei
(docs/referenz/REFERENZ_Modell-Kategorien-v0.md) — sie ist der Vertrag.
"""
import re
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import modellkarte  # noqa: E402


def _tabelle_b_zeilen_zaehlen() -> int:
    """Zaehlt die Datenzeilen von Tabelle B direkt in der Referenz-Datei."""
    zeilen = Path(modellkarte._REFERENZ_PFAD).read_text(encoding="utf-8").splitlines()
    idx = modellkarte._finde_header(zeilen, "cli", "model")
    return len(modellkarte._parse_tabelle(zeilen, idx))


def test_join_trifft_jeden_zugang():
    """Kein Exception, und jede Tabelle-B-Zeile ergibt genau einen Eintrag."""
    quelle = modellkarte.kategorie_quelle()
    assert len(quelle) == _tabelle_b_zeilen_zaehlen()
    assert len(quelle) > 0


def test_rang_mapping_stichproben():
    quelle = modellkarte.kategorie_quelle()
    assert quelle[("claude", "claude-opus-4-8")]["rang"] == 2  # frontier
    assert quelle[("agy", "agy/gemini-3.7-flash-high")]["rang"] == 1  # stark
    assert quelle[("agy", "agy/gemini-3.5-flash-low")]["rang"] == 0  # leicht-schnell


def test_einsatz_mapping_stichprobe():
    quelle = modellkarte.kategorie_quelle()
    # Gemini 3.1 Pro hat einsatz_primaer=pruefung.
    assert quelle[("agy", "agy/gemini-3.1-pro-high")]["einsatz"] == "pruefung"


def test_abstellgleis():
    quelle = modellkarte.kategorie_quelle()
    abgestellte = [
        ("agy", "agy/gemini-3.1-pro-high"),
        ("agy", "agy/gemini-3.1-pro-low"),
        ("opencode", "opencode/big-pickle"),
        ("opencode", "openai/gpt-5.4-mini"),
        ("opencode", "openai/gpt-5.4-mini-fast"),
        # W-PI-1B: Pi-Zugang zum selben abgestellten Grundmodell GPT-5.4 mini
        # (Tabelle-B-Spalte `abstellgleis` = ja, wie die opencode-Zeile).
        ("pi", "openai/gpt-5.4-mini"),
    ]
    for schluessel in abgestellte:
        assert quelle[schluessel]["abgestellt"] is True, schluessel
    # Aktive Stichprobe: nicht abgestellt.
    assert quelle[("claude", "claude-opus-4-8")]["abgestellt"] is False
    # Obere Grenze: GENAU die Liste oben (Zaehlung der Tabelle-B-Zeilen mit
    # `abstellgleis` = ja, #3360 nach Direktkonto-Rueckbau: 6).
    assert sum(1 for u in quelle.values() if u["abgestellt"] is True) == len(abgestellte)


def test_schluessel_form():
    quelle = modellkarte.kategorie_quelle()
    for schluessel in quelle:
        assert isinstance(schluessel, tuple)
        assert len(schluessel) == 2
        cli, model = schluessel
        assert isinstance(cli, str)
        assert isinstance(model, str)


def test_e4_w5w6_nachtrag_joint_fehlerfrei():
    """E4-Minor (SYS-MODELLWAHL-01): der W5W6-Doc-Nachtrag joint sauber (kein
    ModellkarteError). glm-5.3-flash trifft seit W-MODELLEINSATZ-1 seine eigene Basis;
    deepseek-v4.1-flash die neue Basis DeepSeek V4.1 Flash. Beide NICHT abgestellt;
    die Einsatz-Achse der neuen Basis ist offen (—)."""
    quelle = modellkarte.kategorie_quelle()  # wirft ModellkarteError bei Join-Drift
    glm = quelle[("opencode", "opencode-go/glm-5.3-flash")]
    assert glm["basismodell"] == "GLM-5.3 Flash"
    assert glm["rang"] == 2            # eigene Basis = frontier
    assert glm["abgestellt"] is False
    ds = quelle[("opencode", "opencode-go/deepseek-v4.1-flash")]
    assert ds["basismodell"] == "DeepSeek V4.1 Flash"
    assert ds["rang"] == 2            # frontier (vorläufig)
    assert ds["abgestellt"] is False
    assert ds["einsatz"] is None      # Einsatz offen ("—")


@pytest.mark.parametrize("schluessel,freigabe", [
    # Hans 2026-11-04, #1195: gemeinsame Pruef-Freigabe, Opus ohne Freigabe.
    (("claude", "claude-opus-5-5"), frozenset()),
    (("claude", "claude-sonnet-5-5"), frozenset()),
    (("claude", "claude-sonnet-5-6"), {"pruefung", "bau", "recon"}),
    (("opencode", "openai/gpt-6.1-sol"), {"pruefung", "bau", "recon"}),
    (("opencode", "openai/gpt-6.1-terra"), {"pruefung", "bau", "recon", "routing"}),
    (("pi", "openai/gpt-6.1-terra"), {"pruefung", "bau", "recon", "routing"}),
    (("opencode", "opencode-go/deepseek-v4.1-flash"), {"pruefung", "bau", "recon", "routing"}),
    (("opencode", "openai/gpt-6-luna"), {"recon", "routing"}),
    # GLM-5.3 Flash: Pruef-Freigabe Hans 2026-10-12, Option A (Modellkarte Row 76).
    (("opencode", "opencode-go/glm-5.3-flash"), {"recon", "bau-aufsicht", "routing", "pruefung"}),
    # Hans 2026-10-04: MiniMax M3 ohne Freigabe (Bau-Bilanz 8 von 14 ohne Ergebnis).
    (("opencode", "opencode-go/minimax-m3"), frozenset()),
    # KADER (Hans 2026-10-01): Sonnet 5, Kimi for Coding, Muse Spark ohne Freigabe.
    (("claude", "claude-sonnet-5"), frozenset()),
    (("opencode", "opencode-go/kimi-k3"), frozenset()),
    (("opencode", "opencode/muse-spark-1.3-contributor-free"), frozenset()),
    (("opencode", "opencode/qwen3.8-flash"), {"recon", "bau-aufsicht", "routing"}),
    (("claude", "claude-haiku-5-5"), {"recon", "routing"}),
])
def test_w1_h5_und_routing_je_abrufname(schluessel, freigabe):
    assert modellkarte.kategorie_quelle()[schluessel]["freigabe"] == frozenset(freigabe)


def test_w1_alle_nicht_freigegebenen_basismodelle_sind_leer():
    quelle = modellkarte.kategorie_quelle()
    for schluessel in (("claude", "claude-opus-4-8"),
                       ("claude", "claude-haiku-4-5"),
                       ("opencode", "openai/gpt-5.6-sol"),
                       ("agy", "agy/gemini-3.7-flash-high"),
                       # KADER (Hans 2026-10-01): Sonnet 5 ohne Freigabe.
                       ("claude", "claude-sonnet-5"),
                       # SOL61-1 (Hans 2026-10-03): GPT-6 Sol ohne Freigabe.
                       ("opencode", "openai/gpt-6-sol")):
        assert quelle[schluessel]["freigabe"] == frozenset()


def test_w1_alle_fuenf_tokens_und_kommaliste(tmp_path, monkeypatch):
    original = Path(modellkarte._REFERENZ_PFAD).read_text(encoding="utf-8")
    # #5536: Sonnet 5.5 ist nicht mehr freigegeben; Anker auf die 5.6-Zeile.
    anker = "Hans-Wort 2026-12-21 | pruefung,bau,recon |"
    assert anker in original
    varianten = ("pruefung", "bau", "bau-aufsicht", "recon", "routing", "code-review")
    for token in varianten:
        pfad = tmp_path / "karte.md"
        pfad.write_text(original.replace(
            anker,
            f"Hans-Wort 2026-12-21 | {token} |", 1), encoding="utf-8")
        monkeypatch.setattr(modellkarte, "_REFERENZ_PFAD", str(pfad))
        assert modellkarte.kategorie_quelle()[
            ("claude", "claude-sonnet-5-6")]["freigabe"] == frozenset({token})
    pfad.write_text(original, encoding="utf-8")
    assert modellkarte.kategorie_quelle()[
        ("claude", "claude-sonnet-5-6")]["freigabe"] == frozenset(
            {"pruefung", "bau", "recon"})


def test_pi_erbt_die_freigabe_seines_grundmodells_schwester_behaelt_sie():
    """W-PI-FREI-1 F1: Pi erbt die Bau-Freigabe seines Grundmodells (Erb-Regel
    ueber `basismodell`, Hans-Entscheid 2026-10-22 "Pi erben lassen"); die
    Schwester-CLI (echtes Abruf-Geruest) verliert dadurch nichts."""
    quelle = modellkarte.kategorie_quelle()
    pi = quelle[("pi", "openai/gpt-6.1-sol")]
    opencode = quelle[("opencode", "openai/gpt-6.1-sol")]
    assert pi["basismodell"] == opencode["basismodell"]
    assert pi["freigabe"] == opencode["freigabe"] == frozenset(
        {"pruefung", "bau", "recon"})


def test_pilot_sperre_folgt_der_registry_quelle(monkeypatch):
    # Synthetischer Wechsel: keine Pi-Sonderliste; Freigabe kehrt nach
    # Entfernen aus PILOT_CLIS zurueck (W-PI-3), andere Pilot-CLI wird gesperrt.
    monkeypatch.setattr(modellkarte.model_registry, "PILOT_CLIS", ("opencode",))
    quelle = modellkarte.kategorie_quelle()
    assert quelle[("pi", "openai/gpt-6.1-sol")]["freigabe"] == frozenset(
        {"pruefung", "bau", "recon"})
    assert quelle[("opencode", "openai/gpt-6.1-sol")]["freigabe"] == frozenset()


def test_karte_hat_kein_treue_token():
    assert all("treue" not in u["freigabe"]
               for u in modellkarte.kategorie_quelle().values())


@pytest.mark.parametrize("wert,erwartet", [("—", frozenset()), ("", frozenset()),
                                           ("pruefung, recon", frozenset({"pruefung", "recon"}))])
def test_w1_leer_und_liste(tmp_path, monkeypatch, wert, erwartet):
    original = Path(modellkarte._REFERENZ_PFAD).read_text(encoding="utf-8")
    pfad = tmp_path / "karte.md"
    # #3299: Der Beleg-Vermerk bleibt beim Token-Wechsel unveraendert erhalten.
    alt = ("Live-ID openai/gpt-6.1-sol; [Bestand](../belege/pruefer_messung/bestand_2026-12-02.md#bestand-am-stichtag) "
           "Freigabe-Verweis: plan,audit,treue: Bestand Hans 2026-10-03 | pruefung,bau,recon |")
    assert alt in original
    pfad.write_text(original.replace(alt,
                                  alt.rsplit("|", 2)[0] + "| " + wert + " |", 1), encoding="utf-8")
    monkeypatch.setattr(modellkarte, "_REFERENZ_PFAD", str(pfad))
    assert modellkarte.kategorie_quelle()[
        ("opencode", "openai/gpt-6.1-sol")]["freigabe"] == erwartet


@pytest.mark.parametrize("wert", ["falsch", "pruefung,falsch", "bau,", "—,bau", "treue"])
def test_w1_unbekanntes_token_bricht_laut_ab(tmp_path, monkeypatch, wert):
    original = Path(modellkarte._REFERENZ_PFAD).read_text(encoding="utf-8")
    pfad = tmp_path / "karte.md"
    # #3299: Auch ungueltige Tokens werden mit erhaltenem Bestands-Vermerk getestet.
    alt = ("Live-ID openai/gpt-6.1-sol; [Bestand](../belege/pruefer_messung/bestand_2026-12-02.md#bestand-am-stichtag) "
           "Freigabe-Verweis: plan,audit,treue: Bestand Hans 2026-10-03 | pruefung,bau,recon |")
    assert alt in original
    pfad.write_text(original.replace(alt,
                                  alt.rsplit("|", 2)[0] + "| " + wert + " |", 1), encoding="utf-8")
    monkeypatch.setattr(modellkarte, "_REFERENZ_PFAD", str(pfad))
    with pytest.raises(modellkarte.ModellkarteError, match=r"Freigabe-Token.*GPT-6\.1 Sol"):
        modellkarte.kategorie_quelle()


def test_w3_jev_nur_in_a_und_bau_freigabe_als_einzige_achse():
    zeilen = Path(modellkarte._REFERENZ_PFAD).read_text(encoding="utf-8").splitlines()
    a = modellkarte._parse_tabelle(zeilen, modellkarte._finde_header(
        zeilen, "basismodell", "hersteller"))
    b = modellkarte._parse_tabelle(zeilen, modellkarte._finde_header(
        zeilen, "cli", "model"))
    jev = next(z for z in a if z["basismodell"] == "Jev")
    assert jev["hersteller"] == "TypeSafe AI"
    assert jev["stärke"] == "leicht-schnell"
    assert jev["freigabe"] == "routing"
    assert "scripts/jev_client.py, nicht CLI" in jev["beleg/ableitung"]
    assert all(z["basismodell"] != "Jev" for z in b)
    # W-PI-1B R3: die Sollzahl ist eine Zaehlung der Tabelle B; sie wird aus der
    # Zaehlzeile der Referenz ("**N Abrufnamen**") gelesen statt neu getippt
    # (2026-10-19 gemessen: 105 = main 95 + zehn Pi-Zugaenge). So prueft der Test,
    # dass JEDE Zaehlstelle, Tabelle B und Leser uebereinstimmen.
    soll = {int(n) for n in re.findall(r"\*\*(\d+) Abrufnamen\*\*", "\n".join(zeilen))}
    assert soll == {len(b)}, soll
    assert len(modellkarte.kategorie_quelle()) == len(b)
    quelle = modellkarte.kategorie_quelle()
    # #5536: eigenstaendiges Klein-Kennzeichen erweitert den Datenvertrag.
    assert all(set(u) == {"rang", "einsatz", "abgestellt", "freigabe", "basismodell", "klein"}
               for u in quelle.values())
    assert quelle[("claude", "claude-opus-4-8")]["freigabe"] == frozenset()
    assert "bau" in quelle[("opencode", "openai/gpt-6.1-sol")]["freigabe"]
    assert "bau-aufsicht" in quelle[("opencode", "opencode-go/glm-5.3-flash")]["freigabe"]


def test_kurznamen_tragen_keine_eigene_freigabe():
    """#5536: Wandernde Kurznamen duerfen keine Basis-Freigabe erben.

    Naechster: test_alias_kommt_aus_tabelle_b prueft nur das Alias-Ziel.
    Faengt geerbte Freigaben, nicht die Modell-Aufloesung der echten CLI.
    """
    quelle = modellkarte.kategorie_quelle()
    bauer = modellkarte.bau_freigegebene()
    router = modellkarte.routing_freigegebene()
    for name in modellkarte.model_registry.CLAUDE_ALIASE:
        schluessel = ("claude", name)
        assert quelle[schluessel]["freigabe"] == frozenset(), name
        assert schluessel not in bauer
        assert schluessel not in router
        ziel = quelle[("claude", modellkarte.agent_alias(name))]
        for feld in ("rang", "einsatz", "basismodell"):
            assert quelle[schluessel][feld] == ziel[feld]
    assert modellkarte.bau_freigegeben("claude", modellkarte.agent_alias("sonnet"))


def test_alias_kommt_aus_tabelle_b(tmp_path, monkeypatch):
    """#5536: gemessene Ziele und Kartenwechsel statt zweitem Alias-Satz im Code."""
    quelle = modellkarte.kategorie_quelle()
    erwartet = {
        "sonnet": ("Claude Sonnet 5.6", "claude-sonnet-5-6"),
        "opus": ("Claude Opus 5.6", "claude-opus-5-6"),
        "haiku": ("Claude Haiku 5.5", "claude-haiku-5-5"),
    }
    for alias, (basis, ziel) in erwartet.items():
        assert quelle[("claude", alias)]["basismodell"] == basis
        assert modellkarte.agent_alias(alias) == ziel
    assert modellkarte.agent_alias("fable") == "claude-fable-5"
    for name in ("unbekannt", "claude-sonnet-5-6", "sonnet[1m]"):
        assert modellkarte.agent_alias(name) == name

    original = Path(modellkarte._REFERENZ_PFAD).read_text(encoding="utf-8")
    pfad = tmp_path / "karte.md"
    # Nur die Tabelle aendern: eine versteckte zweite Alias-Liste bliebe auf 5.6.
    alt = "| claude | sonnet | Claude Sonnet 5.6 |"
    neu = "| claude | sonnet | Claude Sonnet 5 |"
    assert alt in original
    pfad.write_text(original.replace(alt, neu, 1), encoding="utf-8")
    monkeypatch.setattr(modellkarte, "_REFERENZ_PFAD", str(pfad))
    assert modellkarte.agent_alias("sonnet") == "claude-sonnet-5"

    # Die Tabellen-Reihenfolge entscheidet bei mehreren vollen Abrufnamen.
    pfad.write_text(original.replace("| claude | haiku | Claude Haiku 5.5 |",
                                    "| claude | haiku | Claude Haiku 4.5 |", 1),
                    encoding="utf-8")
    assert modellkarte.agent_alias("haiku") == "claude-haiku-4-5"
    # Ohne vollen Claude-Zugang bleibt der Kurzname stehen, trotz fremder CLI.
    pfad.write_text(original.replace("| claude | claude-haiku-5-5 |",
                                    "| opencode | claude-haiku-5-5 |", 1),
                    encoding="utf-8")
    assert modellkarte.agent_alias("haiku") == "haiku"
    pfad.write_text("\n".join(z for z in original.splitlines()
                              if not z.startswith("| claude | haiku |")),
                    encoding="utf-8")
    assert modellkarte.agent_alias("haiku") == "haiku"
    # Strukturfehler und Lesefehler duerfen nicht als unveraenderter Alias gelten.
    pfad.write_text("keine Tabellen", encoding="utf-8")
    with pytest.raises(modellkarte.ModellkarteError):
        modellkarte.agent_alias("sonnet")
    monkeypatch.setattr(modellkarte, "_REFERENZ_PFAD", str(tmp_path / "fehlt.md"))
    with pytest.raises(modellkarte.ModellkarteError):
        modellkarte.agent_alias("sonnet")


def test_code_review_zeichen_macht_opus_nicht_waehlbar():
    """#5536: Review-Erlaubnis ist weder allgemeine Pruef- noch Bau-Erlaubnis."""
    import pruef_freigabe

    opus = modellkarte.kategorie_quelle()[("claude", "claude-opus-5-6")]
    assert opus["freigabe"] == frozenset({"code-review"})
    for art in ("plan", "audit", "treue"):
        gueltig, grund = pruef_freigabe.freigabe_gueltig("Claude Opus 5.6", art)
        assert gueltig is False, (art, grund)
        assert "keine Karten-Freigabe" in grund
    assert modellkarte.bau_freigegeben("claude", "claude-opus-5-6") is False


def test_review_modell_traegt_code_review_zeichen():
    """#5536: Hans' festes Code-Review-Modell ist in der echten Karte vermerkt."""
    import audit_code_review

    review = modellkarte.kategorie_quelle()[("claude", audit_code_review.REVIEW_MODELL)]
    assert "code-review" in review["freigabe"]


# #1195 (Hans-Go 2026-11-04): Treue-Sondertests (eigene Freigabe treue, Platz 0, Opus-Tausch) entfernt; Abmeldung im Commit-Trailer Test-entfernt.

# Ticket #3126 E5: Gemini 3.8 Flash ist aus der Modellkarte ausgetragen (Hans 2026-12-04); dadurch verschiebt sich der Parameter-Index von test_w1_h5_und_routing_je_abrufname (schluessel14-freigabe14 entfaellt).
