#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests fuer scripts/model_registry.py + die W3-Zusaetze in gegencheck.py.

Alle Tests laufen OHNE Prozess-Start und OHNE Netz: der Registry-Aufruf wird
ueber `runner=` injiziert, der Katalog ueber `katalog_pfad=`. Damit haengt kein
Test an Hans' Konto-Zustand — die echten Zugangslisten aendern sich taeglich,
genau das ist der Anlass dieser Welle (B17).
"""

import json
import os
import sys
import types
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import gegencheck as gc          # noqa: E402
import model_registry as mr      # noqa: E402
import modellkarte               # noqa: E402  # fuer SOL61-1 Karten-Pruefung (test_modellkarte.py als Vorbild)

#: Conftest stubbt `model_registry.alle_kandidaten` suite-weit auf drei
#: Fixtur-Modelle (`tests/conftest.py::_isolate_pruefer_auswahl`, W5/S5.1).
#: Die SYS-MODELLWAHL-01-W1/W2-Tests brauchen die ECHTE Funktion — deshalb
#: eine Referenz zur Modul-Import-Zeit festhalten (vor dem per-Test-Stub);
#: dasselbe Aufheben, das der Conftest-Kommentar fuer "braucht die echte
#: Liste"-Tests vorsieht.
_ECHTE_ALLE_KANDIDATEN = mr.alle_kandidaten


#: Ausschnitt aus der echten Zugangsliste (gemessen 2026-08-06, 29 Eintraege).
REGISTRY_ROH = "\n".join([
    "opencode/big-pickle",
    "opencode/deepseek-v4-flash-free",
    "opencode/nemotron-3-ultra-free",
    "kimi-for-coding/k3",
    "openai/gpt-5.6-sol",
    "zai-coding-plan/glm-5.2",
])


def _runner(text=REGISTRY_ROH):
    return lambda: text


@pytest.fixture(autouse=True)
def _kein_cache():
    """S3.5 cacht je Prozess — im Test waere das ein Ueberlaeufer zwischen Faellen."""
    mr.cache_leeren()
    yield
    mr.cache_leeren()


def test_3452_konto_statisch_ohne_zugangsliste(monkeypatch):
    def unerlaubter_aufruf(*args, **kwargs):
        pytest.fail("Statische Konto-Pruefung darf keine Zugangsliste lesen")

    monkeypatch.setattr(mr, "_namen_fuer_cli", unerlaubter_aufruf)
    monkeypatch.setattr(mr, "_cli_namen", unerlaubter_aufruf)
    for cli, model in [
        ("pi", "commandcode/deepseek/deepseek-v4.1-flash"),
        ("pi", "commandcode/z-ai/glm-5.3-flash"),
        ("opencode", "opencode-go/glm-5.3-flash"),
        ("claude", "sonnet"), ("opencode", "openai/gpt-6-luna"),
    ]:
        assert mr.pruefe_konto(cli, model) == (True, "")
    for cli, model, grund in [
        ("pi", "commandcode/google/gemini-4-neon", "KONTO_ALLOWLIST"),
        ("opencode", "commandcode/google/gemini-3.8-flash", "KONTO_ALLOWLIST"),
        ("opencode", next(iter(mr.GESPERRT)), "GESPERRT"),
    ]:
        ok, meldung = mr.pruefe_konto(cli, model)
        assert not ok and grund in meldung and "Abgelehnt VOR dem Lauf" in meldung


def test_3452_modellname_behaelt_konto_meldung():
    for cli, model in [
        ("pi", "commandcode/google/gemini-4-neon"),
        ("opencode", "commandcode/google/gemini-3.8-flash"),
        *[("opencode", model) for model in mr.GESPERRT],
    ]:
        assert mr.pruefe_modellname(cli, model, runner=_runner()) == mr.pruefe_konto(cli, model)


def test_pi_table_parser_and_cli_lookup():
    table = "provider  model  context  max-out  thinking  images\nopenai  gpt-6-luna  272K  128K  yes  yes\nopenai  gpt-6.1-sol  272K  128K  yes  yes\n"
    result, source = mr.pi_modelle(runner=lambda: table, cache=False)
    assert result == ["openai/gpt-6-luna", "openai/gpt-6.1-sol"] and source == "registry"
    assert mr._namen_fuer_cli("pi", runner={"pi": lambda: table}) == result


def test_pi_full_e0_inventory_is_not_curated_or_derived():
    table = (REPO_ROOT / "tests/fixtures/pi_probe/e0_m2_models.txt").read_text(encoding="utf-8")
    models, source = mr.pi_modelle(runner=lambda: table, cache=False)
    assert len(models) == 44 and source == "registry"
    assert "openai/gpt-4" in models and "openai/gpt-6.1-sol" in models


@pytest.mark.parametrize("table", ["", "{}", "provider model context max-out thinking images\n", "unknown header\n"])
def test_pi_inventory_failure_is_loud(table):
    messages = []
    assert mr.pi_modelle(runner=lambda: table, cache=False, melder=messages.append) == (None, None)
    assert any("REGISTRY-AUSFALL" in m and "pi" in m for m in messages)


def test_pi_inventory_process_failure_and_cached_failure_loud():
    def broken():
        raise RuntimeError("synthetic failure")
    messages = []
    assert mr.pi_modelle(runner=broken, melder=messages.append) == (None, None)
    assert mr.pi_modelle(runner=broken, melder=messages.append) == (None, None)
    assert len(messages) == 2 and all("AUSFALL" in m for m in messages)


def test_pi_is_queried_and_proposed_after_the_pilot_lift(katalog_datei):
    """W-PI-FREI-1 F1: die Pilot-Sperre ist abgerissen — der Pi-Inventar-Read
    laeuft wie jeder andere und ein freigegebenes Pi-Modell ist Kandidat
    (Plau-Beispiel 1); die Familien-Regel bleibt unveraendert (Beispiel 6)."""
    table = ("provider  model  context  max-out  thinking  images\n"
             "openai  gpt-6.1-sol  272K  128K  yes  yes\n"
             "openai  gpt-5.4  128K  64K  yes  no\n")
    messages = []
    # Dict-Runner: JE Runner-CLI bekommt ihre eigene Attrappe, kein Live-Prozess.
    runner = {"opencode": lambda: "", "agy": lambda: "", "pi": lambda: table}
    result = _ECHTE_ALLE_KANDIDATEN(runner=runner,
                                    katalog_pfad=katalog_datei,
                                    melder=messages.append)
    kandidaten = [(k["cli"], k["model"]) for k in result]
    assert ("pi", "openai/gpt-6.1-sol") in kandidaten
    # Beispiel 6: Pi umgeht FAMILIEN_ALLOWLIST nicht.
    assert not any(k == ("pi", "openai/gpt-5.4") for k in kandidaten)
    assert not any("PILOT-SPERRE" in m for m in messages), messages


def test_pi_pilot_cli_not_queried_in_zen_reserve(monkeypatch, katalog_datei):
    """D3: der Zen-Rueckfall fragt das gesperrte Pi-Inventar nicht ab (kein
    `pi --list-models`, keine 20-s-Wartezeit, keine falsche REGISTRY-AUSFALL-Zeile)."""
    gesehen = {}

    def fake_bekannte(**kw):
        gesehen.update(kw)
        return {"opencode": sorted(mr.ZEN_RESERVE)}

    monkeypatch.setattr(mr, "bekannte_namen", fake_bekannte)
    kand = mr.zen_reserve_kandidaten(melder=lambda _t: None, katalog_pfad=katalog_datei)
    assert gesehen["ohne_clis"] == mr.PILOT_CLIS
    assert {k["model"] for k in kand} == set(mr.ZEN_RESERVE)


def test_pi_reserve_read_runs_through_the_same_per_cli_naht(katalog_datei):
    """D3, zweite Naht, nach F1: mit leerer Pilotliste liest auch die
    Zen-Reserve die pi-Zugangsliste ueber dieselbe per-CLI-Naht — ein fehlender
    Pi-Runner-Eintrag waere jetzt ein echter Prozess, deshalb setzt der Test
    ihn bewusst (pi-Zeilen aendern die Reserve-Menge nicht: nur ZEN_RESERVE)."""
    table = ("provider  model  context  max-out  thinking  images\n"
             "openai  gpt-6.1-sol  272K  128K  yes  yes\n")
    gerufen = []
    # Dict-Runner: JEZT am per-CLI-Einstieg mitverfolgt — der Pi-Read laeuft wie
    # der opencode-Read ueber dieselbe Naht; agy bleibt in ihrer Attrappe.
    def _pi_lauf():
        gerufen.append("pi")
        return table
    runner = {"opencode": lambda: "\n".join(sorted(mr.ZEN_RESERVE)) + "\n",
              "agy": lambda: "",
              "pi": _pi_lauf}
    kand = mr.zen_reserve_kandidaten(runner=runner, melder=lambda _t: None,
                              katalog_pfad=katalog_datei)
    assert gerufen == ["pi"]
    assert {k["model"] for k in kand} == set(mr.ZEN_RESERVE)


@pytest.fixture()
def katalog_datei(tmp_path):
    p = tmp_path / "models.json"
    p.write_text(json.dumps({
        "anthropic": {"models": {"claude-opus-5": {}, "claude-sonnet-5": {}}},
        "openai": {"models": {"gpt-5.6-sol": {}}},
        "opencode-go": {"models": {
            "minimax-m3": {"family": "minimax"},
            "glm-5.3-flash": {"family": "glm"},
        }},
        "opencode": {"models": {
            "glm-5.3-flash": {"family": "glm"},
            "deepseek-v4.1-flash": {"family": "deepseek"},
            "minimax-m3": {"family": "minimax"},
            "muse-spark-1.3": {"family": "muse"},
            "muse-spark-1.3-contributor-free": {"family": "muse"},
            "qwen3.8-flash": {"family": "qwen"},
        }},
    }), encoding="utf-8")
    return str(p)


# --------------------------------------------------------------------------- #
# Hersteller — belegt statt geraten
# --------------------------------------------------------------------------- #
def test_anbieter_konto_ist_hersteller():
    assert mr.hersteller("openai/gpt-5.6-sol")[0] == "openai"
    assert mr.hersteller("zai-coding-plan/glm-5.2")[0] == "zai"
    assert mr.hersteller("kimi-for-coding/k3")[0] == "moonshot"


def test_durchreicher_praefix_oeffnet_die_sechs_recherchierten():
    """B16: `opencode/` benennt den Durchreicher, nicht den Hersteller.

    Vor W3 fielen diese Modelle durch, obwohl ihr Hersteller belegbar ist.
    """
    erwartet = {
        "opencode/nemotron-3-ultra-free": "nvidia",
        "opencode/ling-3.0-flash-free": "ant-group",
        "opencode/mimo-v2.5-free": "xiaomi",
        "opencode/laguna-s-2.1-free": "poolside",
        "opencode/longcat-2.0-free": "meituan",
        "opencode/north-mini-code-free": "cohere",
    }
    for model, fam in erwartet.items():
        gefunden, quelle = mr.hersteller(model)
        assert gefunden == fam, model
        assert quelle, "jede Zeile traegt ihre Quelle: %s" % model


def test_nicht_offengelegter_hersteller_bleibt_ohne_familie():
    """`big-pickle` ist ein Stealth-Modell — der Anbieter schweigt bewusst.

    Das ist ein EIGENER Zustand, nicht 'noch nicht recherchiert': die Meldung
    nennt den Grund, damit niemand die Recherche ein zweites Mal fuehrt.
    """
    fam, grund = mr.hersteller("opencode/big-pickle")
    assert fam is None
    assert "stealth" in grund.lower()


def test_claude_alias_ohne_praefix():
    """Die CLI verlangt Aliase; ohne diesen Weg faende die Fremdheits-Regel nichts."""
    assert mr.hersteller("sonnet")[0] == "anthropic"
    assert mr.hersteller("opus")[0] == "anthropic"
    assert mr.hersteller("claude-opus-5")[0] == "anthropic"


def test_unbekannter_name_wird_nicht_geraten():
    fam, grund = mr.hersteller("opencode/voellig-neues-modell")
    assert fam is None
    assert "Recherche" in grund or "Durchreicher" in grund
    assert "RECHERCHE NOETIG" in mr.recherche_meldung("opencode/voellig-neues-modell")


def _katalog_mit_opencode_go(tmp_path, models):
    p = tmp_path / "models.json"
    p.write_text(json.dumps({
        "opencode-go": {"models": models},
        "opencode": {"models": {"mimo-v2.5-free": {"family": "gpt-test"}}},
        "anthropic": {"models": {"claude-opus-5": {}}},
    }), encoding="utf-8")
    return str(p)


def test_opencode_go_katalog_family_glm_wird_zai(tmp_path, monkeypatch):
    # #5536: Katalog-Pfad mit unbekanntem Kartennamen pruefen; Karte hat Vorrang.
    pfad = _katalog_mit_opencode_go(tmp_path, {
        "katalog-test-5536": {"family": "glm", "name": "Katalog-Test"},
    })
    monkeypatch.setattr(mr, "KATALOG_PFAD", pfad)
    fam, quelle = mr.hersteller("opencode-go/katalog-test-5536")
    assert fam == "zai"
    assert "family='glm'" in quelle
    assert "abgebildet auf zai" in quelle


def test_opencode_go_katalog_family_gpt_wird_openai(tmp_path, monkeypatch):
    pfad = _katalog_mit_opencode_go(tmp_path, {
        "gpt-5.6-luna": {"family": "gpt-luna", "name": "GPT-5.6 Luna"},
    })
    monkeypatch.setattr(mr, "KATALOG_PFAD", pfad)
    assert mr.hersteller("opencode-go/gpt-5.6-luna")[0] == "openai"


def test_handliste_behaelt_vorrang_vor_katalog(tmp_path, monkeypatch):
    pfad = _katalog_mit_opencode_go(tmp_path, {})
    monkeypatch.setattr(mr, "KATALOG_PFAD", pfad)
    fam, quelle = mr.hersteller("opencode/mimo-v2.5-free")
    assert fam == "xiaomi"
    assert "Xiaomi MiMo" in quelle


def test_unbekannte_katalog_family_bleibt_ohne_familie(tmp_path, monkeypatch):
    pfad = _katalog_mit_opencode_go(tmp_path, {
        "mystery-1": {"family": "unbelegt", "name": "Mystery 1"},
    })
    monkeypatch.setattr(mr, "KATALOG_PFAD", pfad)
    fam, grund = mr.hersteller("opencode-go/mystery-1")
    assert fam is None
    assert "Durchreicher" in grund
    assert "RECHERCHE NOETIG" in mr.recherche_meldung("opencode-go/mystery-1")


def test_fehlender_katalog_bleibt_rueckfall_ohne_absturz(tmp_path, monkeypatch):
    monkeypatch.setattr(mr, "KATALOG_PFAD", str(tmp_path / "fehlt.json"))
    # #5536: Ohne Katalog UND Karteneintrag bleibt der Hersteller unbelegt.
    fam, grund = mr.hersteller("opencode-go/katalog-test-5536")
    assert fam is None
    assert "Durchreicher" in grund


def test_katalog_family_vergleich_ist_case_insensitiv(tmp_path, monkeypatch):
    pfad = _katalog_mit_opencode_go(tmp_path, {
        "hy3": {"family": "Hy", "name": "Hy3"},
    })
    monkeypatch.setattr(mr, "KATALOG_PFAD", pfad)
    assert mr.hersteller("opencode-go/hy3")[0] == "tencent"


# --------------------------------------------------------------------------- #
# S3.1 / S3.4 — Zugangsliste und lauter Rueckfall
# --------------------------------------------------------------------------- #
def test_zugangsliste_wird_gelesen():
    liste, quelle = mr.opencode_modelle(runner=_runner())
    assert quelle == "registry"
    assert "kimi-for-coding/k3" in liste


def test_registry_ausfall_meldet_laut_und_faellt_zurueck():
    """S3.4: kein stiller Abbruch, keine stille Weiterfahrt."""
    meldungen = []

    def kaputt():
        raise RuntimeError("Rueckgabewert 1")

    liste, quelle = mr.opencode_modelle(runner=kaputt, melder=meldungen.append)
    assert liste is None and quelle is None
    assert any("REGISTRY-AUSFALL" in m for m in meldungen)


def test_leere_registry_gilt_als_ausfall():
    meldungen = []
    liste, quelle = mr.opencode_modelle(runner=_runner(""), melder=meldungen.append)
    assert liste is None and quelle is None
    assert any("LEERE" in m.upper() for m in meldungen)


def test_registry_wird_je_lauf_nur_einmal_gefragt():
    """S3.5 — kein Dauer-Aufruf; Wert + Konsequenz stehen im Bauplan."""
    aufrufe = []

    def zaehlend():
        aufrufe.append(1)
        return REGISTRY_ROH

    mr.opencode_modelle(runner=zaehlend)
    mr.opencode_modelle(runner=zaehlend)
    assert len(aufrufe) == 1


# --------------------------------------------------------------------------- #
# S3.6 — die Claude-Seite
# --------------------------------------------------------------------------- #
def test_claude_namen_aus_dem_katalog(katalog_datei):
    liste, quelle = mr.claude_modelle(pfad=katalog_datei)
    # #5536: Quellenwechsel ist Vertragsaenderung, keine abgeschwaechte Pruefung.
    assert quelle == "modellkarte"
    assert "claude-opus-5" in liste
    # Aliase gehoeren dazu, sonst waere der heutige Pruefer abgelehnt worden.
    for alias in mr.CLAUDE_ALIASE:
        assert alias in liste


def test_katalog_ausfall_meldet_laut(tmp_path):
    meldungen = []
    # #5536: der Katalog ist nur noch Herstellerquelle; sein Ausfall bleibt laut.
    daten = mr.katalog(pfad=str(tmp_path / "gibtsnicht.json"), melder=meldungen.append)
    assert daten is None
    assert any("KATALOG-AUSFALL" in m for m in meldungen)


# --------------------------------------------------------------------------- #
# S3.2 — Eingangspruefung (Belegfall B13)
# --------------------------------------------------------------------------- #
def test_b13_tippfehler_wird_vor_dem_lauf_abgelehnt(katalog_datei):
    ok, meldung = mr.pruefe_modellname("opencode", "kimi-k3",
                                       runner=_runner(), katalog_pfad=katalog_datei)
    assert ok is False
    assert "kimi-for-coding/k3" in meldung, "die richtige Schreibweise muss dabeistehen"


def test_gueltiger_name_geht_durch(katalog_datei):
    ok, _ = mr.pruefe_modellname("opencode", "openai/gpt-5.6-sol",
                                 runner=_runner(), katalog_pfad=katalog_datei)
    assert ok is True


def test_gesperrte_id_wird_mit_sperrgrund_abgelehnt(katalog_datei):
    """Wurzel-Fix Audit-Runde 2: pruefe_modellname lehnt GESPERRT-IDs ab, auch
    wenn sie ausdruecklich genannt werden (z. B. Override-Weg) — mit Sperrgrund."""
    gid = "zai-coding-plan/glm-5.3-flash"
    ok, meldung = mr.pruefe_modellname("opencode", gid,
                                       runner=lambda: "\n".join([gid, "kimi-for-coding/k3"]),
                                       katalog_pfad=katalog_datei)
    assert ok is False
    assert "Hans 2026-10-16" in meldung and "GESPERRT" in meldung
    # unabhaengig vom Zugangslisten-Ausfall (statische Sperre)
    def kaputt():
        raise RuntimeError("kaputt")
    ok, meldung = mr.pruefe_modellname("opencode", gid, runner=kaputt,
                                       katalog_pfad=katalog_datei, melder=lambda _t: None)
    assert ok is False and "GESPERRT" in meldung
    # nicht gesperrte erlaubte ID bleibt unveraendert akzeptiert
    ok, _ = mr.pruefe_modellname("opencode", "openai/gpt-5.6-sol",
                                 runner=_runner(), katalog_pfad=katalog_datei)
    assert ok is True


def test_claude_alias_wird_nicht_abgelehnt(katalog_datei):
    """Regression: der heutige Pruefer heisst `sonnet`, nicht `claude-sonnet-5`."""
    ok, _ = mr.pruefe_modellname("claude", "sonnet",
                                 runner=_runner(), katalog_pfad=katalog_datei)
    assert ok is True


def test_bei_registry_ausfall_wird_nicht_abgelehnt(tmp_path):
    """Fail-open NUR beim Ausfall — sonst legte ein kaputter Aufruf alles still."""
    def kaputt():
        raise RuntimeError("kaputt")

    ok, meldung = mr.pruefe_modellname(
        "opencode", "voellig-erfunden", runner=kaputt,
        katalog_pfad=str(tmp_path / "gibtsnicht.json"), melder=lambda _t: None)
    assert ok is True
    assert "NICHT geprueft" in meldung


# --------------------------------------------------------------------------- #
# Verdrahtung in gegencheck.familie — keine stille Verhaltens-Aenderung
# --------------------------------------------------------------------------- #
def test_familie_unveraendert_fuer_repraesentative_live_pruefer():
    assert gc.familie("openai/gpt-5.6-sol") == "openai"
    assert gc.familie("zai-coding-plan/glm-5.2") == "zai"
    assert gc.familie("sonnet") == "anthropic"


def test_familie_oeffnet_die_recherchierten_modelle():
    """Vor W3 lieferten diese None und fielen fail-closed heraus (B16)."""
    assert gc.familie("opencode/nemotron-3-ultra-free") == "nvidia"
    assert gc.familie("opencode/longcat-2.0-free") == "meituan"


def test_familie_bleibt_hart_ohne_belegten_hersteller():
    """Die Haerte bleibt: unbekannt heisst abgelehnt, nicht 'vermutlich fremd'."""
    assert gc.familie("opencode/big-pickle") is None
    assert gc.familie("etwas-voellig-neues") is None


def test_paar_mit_recherchierten_familien_braucht_auch_pruef_freigabe():
    """Belegte Herkunft erlaubt erst mit zwei Karten-Freigaben das Pruefen."""
    paar = [("opencode", "opencode/nemotron-3-ultra-free"),
            ("opencode", "opencode/longcat-2.0-free")]
    karte = {slot: {"freigabe": frozenset({"pruefung"})} for slot in paar}
    ok, grund = gc.assert_pairing_fremd(
        "claude", paar, karte_fn=lambda: karte,
        # Herkunft und Freigabe-Token sind hier der Vertrag, nicht Mess-Belege.
        freigabe_fn=lambda basis, art: (True, ""))
    assert ok is True, grund
    karte[paar[1]] = {"freigabe": frozenset({"recon"})}
    ok, grund = gc.assert_pairing_fremd("claude", paar, karte_fn=lambda: karte)
    assert ok is False and "Freigabe 'pruefung'" in grund


def test_fremdheits_sperre_lehnt_unbelegten_hersteller_weiter_ab():
    ok, grund = gc.assert_pairing_fremd(
        "claude",
        [("opencode", "opencode/big-pickle"),
         ("opencode", "zai-coding-plan/glm-5.2")])
    assert ok is False
    assert "KEINER bekannten Familie" in grund


# --------------------------------------------------------------------------- #
# Audit-Runde 1 (2026-08-06) — Regressionen zu den angenommenen Befunden
# --------------------------------------------------------------------------- #
def test_durchreicher_name_wird_nicht_geraten():
    """A-Blocker: `opencode/gpt-...` galt allein wegen des Namens als OpenAI.

    Der Durchreicher vergibt Namen frei — daraus eine Herkunft abzuleiten kann
    FALSCHE Verschiedenheit vortaeuschen: zwei Modelle aus demselben Haus, die
    sich als zwei Richtungen ausgeben.
    """
    for erfunden in ("opencode/gpt-unbelegt", "opencode/claude-unbelegt",
                     "opencode/glm-unbelegt"):
        fam, grund = mr.hersteller(erfunden)
        assert fam is None, erfunden
        assert "Durchreicher" in grund


def test_echtes_anbieter_konto_bleibt_unberuehrt():
    """Die Verschaerfung trifft NUR den Durchreicher, nicht die Konten."""
    assert mr.hersteller("openai/gpt-irgendwas")[0] == "openai"
    assert mr.hersteller("zai-coding-plan/glm-irgendwas")[0] == "zai"


def test_familie_faellt_nicht_hinter_eine_antwort_zurueck():
    """C1: die Praefix-Liste darf ein belegtes 'nicht offengelegt' nicht kippen."""
    assert gc.familie("opencode/gpt-unbelegt") is None
    assert gc.familie("opencode/big-pickle") is None


def test_fremdheits_sperre_lehnt_erfundenen_durchreicher_namen_ab():
    ok, grund = gc.assert_pairing_fremd(
        "claude",
        [("opencode", "opencode/gpt-unbelegt"),
         ("opencode", "zai-coding-plan/glm-5.2")])
    assert ok is False
    assert "KEINER bekannten Familie" in grund


def test_leerer_katalog_meldet_laut(tmp_path):
    """#5536: ein Katalog ohne Anthropic-Namen darf Claude nicht sperren."""
    p = tmp_path / "leer.json"
    p.write_text('{"openai": {"models": {"gpt-5.6-sol": {}}}}', encoding="utf-8")
    meldungen = []
    liste, quelle = mr.claude_modelle(pfad=str(p), melder=meldungen.append)
    # #5536: statt des entfallenen Rueckfalls wird die echte Kartenquelle geprueft.
    import modellkarte
    assert set(liste) == {m for cli, m in modellkarte.kategorie_quelle() if cli == "claude"} | set(mr.CLAUDE_ALIASE)
    assert quelle == "modellkarte"
    assert meldungen == []


def test_unbekannte_cli_wird_abgelehnt(katalog_datei):
    """B-Punkt: eine unbekannte CLI war vorher ein stiller Durchlaeufer."""
    ok, meldung = mr.pruefe_modellname("gibtsnicht", "egal",
                                       runner=_runner(), katalog_pfad=katalog_datei)
    assert ok is False
    assert "Unbekannte CLI" in meldung


# --------------------------------------------------------------------------- #
# Audit-Runde 2 (2026-08-06) — Regressionen
# --------------------------------------------------------------------------- #
def test_fremdes_praefix_erbt_keine_auskunft():
    """A-Blocker R2: die Tabellen greifen auf den Basenamen zu.

    Ohne die Praefix-Sperre waere `evil/laguna-s-2.1-free` Poolside geworden
    und `evil/gpt-unbelegt` OpenAI — die Herkunft haengt aber am Anbieter UND
    am Modell.
    """
    for erfunden in ("evil/laguna-s-2.1-free", "evil/gpt-unbelegt",
                     "evil/big-pickle", "evil/claude-opus-5"):
        fam, grund = mr.hersteller(erfunden)
        assert fam is None, erfunden
        assert "Unbekanntes Anbieter-Praefix" in grund


def test_bekannte_praefixe_bleiben_unberuehrt():
    assert mr.hersteller("opencode/laguna-s-2.1-free")[0] == "poolside"
    assert mr.hersteller("openai/gpt-5.6-sol")[0] == "openai"
    assert mr.hersteller("sonnet")[0] == "anthropic"


@pytest.mark.parametrize("inhalt,teil", [
    ("{}", "leer oder kein Objekt"),
    ("[]", "leer oder kein Objekt"),
    ('{"anthropic": [1]}', "kein Objekt"),
    ('{"anthropic": {"models": [1]}}', "kein Objekt"),
    ('{"openai": {"models": {"x": {}}}}', "Anthropic-Abschnitt fehlt"),
])
def test_katalog_formen_melden_laut_statt_stumm_oder_absturz(tmp_path, inhalt, teil):
    """#5536: Kartenwahl und unabhaengige Katalog-Formpruefung bleiben getrennt."""
    p = tmp_path / "k.json"
    p.write_text(inhalt, encoding="utf-8")
    meldungen = []
    liste, quelle = mr.claude_modelle(pfad=str(p), melder=meldungen.append)
    # #5536: geaenderter Vertrag, nicht weniger Schutz: alle Kartennamen muessen da sein.
    import modellkarte
    assert set(liste) == {m for cli, m in modellkarte.kategorie_quelle() if cli == "claude"} | set(mr.CLAUDE_ALIASE)
    assert quelle == "modellkarte"
    assert meldungen == []
    # Audit 12f8bd5a1b82: die getrennte Katalog-Pruefung darf nicht entfallen.
    assert mr.claude_katalog_modelle(pfad=str(p), melder=meldungen.append) is None
    assert any("KATALOG-AUSFALL" in m and teil in m for m in meldungen)


# --------------------------------------------------------------------------- #
# Audit-Runde 3 (2026-08-06) — Regressionen
# --------------------------------------------------------------------------- #
def test_praefixloser_name_nur_noch_anthropic():
    """A-Blocker R3: `gpt-unbelegt` wurde allein ueber den Namen zu OpenAI.

    Praefixlose Namen gibt es nur an einer Stelle — die Claude-CLI verlangt
    einen Alias. Alles andere kommt praefixiert aus einer Zugangsliste.
    """
    for erfunden in ("gpt-unbelegt", "glm-unbelegt", "kimi-unbelegt",
                     "gemini-unbelegt", "deepseek-unbelegt"):
        assert mr.hersteller(erfunden)[0] is None, erfunden
    for alias in ("sonnet", "opus", "haiku", "fable", "claude-opus-5"):
        assert mr.hersteller(alias)[0] == "anthropic", alias
    # Die Anbieter-Konten bleiben unberuehrt.
    assert mr.hersteller("openai/gpt-unbelegt")[0] == "openai"


def test_rueckfall_raet_nicht_bei_ausfall(monkeypatch):
    """A-Blocker R3: faellt die Hersteller-Auskunft aus, griff die alte
    Praefix-Liste — und machte `opencode/gpt-x` wieder zu OpenAI."""
    def kaputt(_model):
        raise RuntimeError("Auskunft weg")

    monkeypatch.setattr(mr, "hersteller", kaputt)
    assert gc.familie("opencode/gpt-unbelegt") is None
    assert gc.familie("opencode/big-pickle") is None
    # #5536: ohne die einzige Auskunft bleibt auch ein Anbieter-Konto unbekannt.
    assert gc.familie("openai/gpt-5.6-sol") is None
    assert gc.familie("zai-coding-plan/glm-5.2") is None
    assert gc.familie("sonnet") is None


# --------------------------------------------------------------------------- #
# Audit-Bestaetigungsrunde (2026-08-07) — Regressionen
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("erfunden", [
    "/sonnet", "//sonnet", "sonnet/", "sonnet-junk", "opus-junk",
    "haiku-erfunden", "fable-x", "claude-",
])
def test_alias_aehnliche_namen_erzeugen_keine_familie(erfunden):
    """A-Blocker: der ANFANGS-Vergleich machte `sonnet-junk` zu Anthropic, und
    ein fuehrender Schraegstrich liess `/sonnet` praefixlos aussehen."""
    assert mr.hersteller(erfunden)[0] is None, erfunden
    assert gc.familie(erfunden) is None, erfunden


@pytest.mark.parametrize("gueltig", [
    "sonnet", "opus", "haiku", "fable", "claude-opus-5", "claude-sonnet-5",
])
def test_echte_claude_namen_bleiben_gueltig(gueltig):
    assert mr.hersteller(gueltig)[0] == "anthropic", gueltig
    assert gc.familie(gueltig) == "anthropic", gueltig


def test_paar_mit_alias_aehnlichem_namen_wird_abgelehnt():
    ok, grund = gc.assert_pairing_fremd(
        "opencode:gpt",
        [("claude", "sonnet-junk"), ("opencode", "zai-coding-plan/glm-5.2")])
    assert ok is False
    assert "KEINER bekannten Familie" in grund


def test_rueckfall_raet_auch_bei_alias_aehnlichen_namen_nicht(monkeypatch):
    """Auch im degradierten Weg (Auskunft ausgefallen) gilt dieselbe Regel."""
    def kaputt(_model):
        raise RuntimeError("Auskunft weg")

    monkeypatch.setattr(mr, "hersteller", kaputt)
    assert gc.familie("sonnet-junk") is None
    assert gc.familie("/sonnet") is None
    # #5536: auch echte Aliase duerfen die ausgefallene Auskunft nicht ersetzen.
    assert gc.familie("sonnet") is None
    assert gc.familie("claude-opus-5") is None


# --------------------------------------------------------------------------- #
# SYS-KONTINGENT-ROUTE-01 — Konto/Route aus dem Praefix (Design-Frage 1)
# --------------------------------------------------------------------------- #
def test_konto_ist_der_providerID_praefix():
    """Der providerID IST der Praefix des qualifizierten Namens — die Wallet."""
    assert mr.konto("openai/gpt-5.6-sol") == "openai"
    assert mr.konto("zai-coding-plan/glm-5.2") == "zai-coding-plan"
    assert mr.konto("kimi-for-coding/k3") == "kimi-for-coding"
    # agy-Modelle tragen im Register das `agy/`-Praefix -> ein Login = ein Konto.
    assert mr.konto("agy/gemini-3.7-flash-low") == "agy"


def test_konto_schneidet_feiner_als_die_familie():
    """Der Kern der Welle: zwei GPT-Routen derselben Marke sind zwei Wallets.

    `opencode-go/gpt-luna` und `openai/gpt-sol` sind beide GPT (Haus openai), aber
    ZWEI verschiedene Konten — genau deshalb darf das eine leere das andere volle
    nicht mitsperren."""
    assert mr.konto("opencode-go/gpt-luna") == "opencode-go"
    assert mr.konto("openai/gpt-sol") == "openai"
    assert mr.konto("opencode-go/gpt-luna") != mr.konto("openai/gpt-sol")


def test_konto_praefixloser_claude_name_bekommt_pro_cli_label():
    """Design-Frage 1: die claude-CLI bekommt das Modell praefixlos (`sonnet`,
    `claude-opus-5`, cli_adapter.py:992). Ohne pro-CLI-Label waere das Konto leer
    und `merke_sperre` verpuffte — das Router-Anthropic-Konto waere nicht mehr
    sperrbar. Das Label ist stabil und nicht leer."""
    assert mr.konto("sonnet", cli="claude") == "claude:anthropic"
    assert mr.konto("opus", cli="claude") == "claude:anthropic"
    assert mr.konto("claude-opus-5", cli="claude") == "claude:anthropic"
    # Ohne cli und ohne Praefix bleibt es leer (der Aufrufer/Waechter entscheidet).
    assert mr.konto("sonnet") == ""
    # Kaputte ID mit cli -> trotzdem ein nicht-leeres, stabiles Label.
    kaputt = mr.konto("/sonnet", cli="claude")
    assert kaputt and kaputt.startswith("claude:")


def test_gegencheck_konto_faellt_soft_konsistent_und_fail_open(monkeypatch):
    """gc.konto nutzt model_registry; faellt `model_registry.konto` aus, wird das
    Label LOKAL reproduziert (Praefix bzw. `<cli>:<familie>` ueber das fail-soft
    `familie()`), statt ein divergentes nacktes `<cli>` zu liefern.

    FIX 2 (Gegencheck-NO-GO): Der Ausfall-Pfad ergibt fuer die realistischen Faelle
    DASSELBE Label wie der Primaerpfad (`claude:anthropic`), sodass eine als
    `claude:anthropic` geschriebene Sperre auch im Ausfall gefunden wird.

    Die Korrektheits-GARANTIE ist aber die Fehlerrichtung (fail-open / safe): die
    Kontingent-Sperre ist nie ein Ausschluss (nur Zuruecksortieren/Ueberspringen
    mit Verbleib in der Reserve). Weicht ein Label doch ab, wird eine Sperre
    HOECHSTENS VERFEHLT -> der Pruefer wird erneut versucht (Retry), nie faelschlich
    ausgeschlossen."""
    # Primaerpfad
    assert gc.konto("openai/gpt-5.6-sol") == "openai"
    assert gc.konto("sonnet", cli="claude") == "claude:anthropic"

    def kaputt(*a, **k):
        raise RuntimeError("Konto-Auskunft weg")

    monkeypatch.setattr(mr, "konto", kaputt)
    # Praefix bleibt tragfaehig ...
    assert gc.konto("openai/gpt-5.6-sol") == "openai", "Praefix-Rueckfall traegt"
    # ... und der praefixlose claude-Name wird KONSISTENT zum Primaerpfad gelabelt,
    # weil `familie()` `sonnet`->anthropic auch ohne Registry kennt. Damit findet
    # eine `claude:anthropic`-Sperre denselben Schluessel wieder.
    assert gc.konto("sonnet", cli="claude") == "claude:anthropic", \
        "Ausfall-Label deckt sich mit dem Primaerpfad (kein Sperr-Verfehler)"
    assert gc.konto("claude-opus-5", cli="claude") == "claude:anthropic"

    # Safe direction / fail-open: kann `familie()` das Modell nicht belegen, bleibt
    # das Label strukturell `<cli>:...` (nicht leer, nicht ausschliessbar); eine
    # eventuell verfehlte Sperre kostet nur einen Retry, nie einen Ausschluss.
    label = gc.konto("voellig-unbekannt-ohne-praefix", cli="claude")
    assert label.startswith("claude:") and label != "", label


def test_recherchierter_name_gilt_nur_hinter_seinem_durchreicher():
    """Letzte Audit-Runde: der nackte Name bekam die Auskunft ebenfalls.

    Die Familie war belegt, nicht geraten — aber der Vertrag lautet
    'recherchierter Eintrag HINTER einem bekannten Durchreicher'.
    """
    for nackt in ("laguna-s-2.1-free", "nemotron-3-ultra-free", "big-pickle"):
        assert mr.hersteller(nackt)[0] is None, nackt
        assert gc.familie(nackt) is None, nackt
    assert mr.hersteller("opencode/laguna-s-2.1-free")[0] == "poolside"
    assert mr.hersteller("opencode/big-pickle")[0] is None


# --------------------------------------------------------------------------- #
# SYS-MODELLWAHL-01 W1+W2 (2026-09-18) — deepseek-Konto + Daten-Sperrliste
# --------------------------------------------------------------------------- #
#: Live-Zugangsliste (gemessen 2026-09-18, `opencode models`): deepseek-Modelle
#: stehen unter dem ECHTEN Konto-Praefix `deepseek/` (Gabel A im Bauplan) —
#: nicht nur als `opencode/`-Durchreicher.
REGISTRY_ROH_LIVE = "\n".join([
    "opencode/big-pickle",
    "opencode/mimo-v2.5-free",
    "opencode/nemotron-3-ultra-free",
    "opencode/ling-3.0-flash-free",
    "deepseek/deepseek-flash",
    "deepseek/deepseek-v4-flash",
    "deepseek/deepseek-v4-flash-vision-exp",
    "deepseek/deepseek-v4-pro",
    "deepseek/deepseek-v4.1-flash",
    "kimi-for-coding/k3",
    "openai/gpt-5.6-sol",
])


def test_w1_deepseek_konto_liefert_familie_fuer_live_ids():
    """W1: alle zur Bauzeit live vorhandenen deepseek-IDs belegen das Haus
    deepseek (Abnahme misst 'Familie != None', keine feste Namensliste —
    die LIVE-IDs sind der Messstand 2026-09-18 im Bauplan)."""
    live_ids = [z for z in REGISTRY_ROH_LIVE.splitlines()
                if z.startswith("deepseek/")]
    assert live_ids, "Fixture muss die live gemessenen deepseek-IDs tragen"
    for model in live_ids:
        fam, quelle = mr.hersteller(model)
        assert fam == "deepseek", model
        assert quelle, "Quelle gesetzt: %s" % model


def test_w1_hebel_wirkt_praefixweit_nicht_nur_fuer_gemessene_ids():
    """Der Hebel ist der KONTO-Eintrag, keine Namensliste: auch eine noch nie
    gesehene deepseek-ID belegt das Haus."""
    fam, quelle = mr.hersteller("deepseek/deepseek-v9-ganz-neu")
    assert fam == "deepseek"
    assert "Anbieter-Konto" in quelle


def test_w1_deepseek_steht_mit_hersteller_in_alle_kandidaten(katalog_datei):
    """Die W1-Herkunft bleibt wahr, W8 kuratiert aber den Kandidaten-Topf.

    Direktkonten sind ausgeschlossen (#3360); die Herkunft bleibt gueltig.
    V4.1 Flash kommt weiter ueber OpenCode Zen als Reserve hinzu.
    """
    normal_roh = "\n".join([
        "deepseek/deepseek-flash",
        "deepseek/deepseek-v4-pro",
        "openai/gpt-5.6-sol",
    ])
    for model in ("deepseek/deepseek-flash", "deepseek/deepseek-v4-pro"):
        familie, quelle = mr.hersteller(model)
        assert familie == "deepseek", model
        assert quelle, model

    kandidaten = _ECHTE_ALLE_KANDIDATEN(runner=lambda: normal_roh,
                                        katalog_pfad=katalog_datei,
                                        melder=lambda _t: None)
    modelle = {k["model"] for k in kandidaten}
    assert "deepseek/deepseek-flash" not in modelle
    assert "deepseek/deepseek-v4-pro" not in modelle

    reserve = mr.zen_reserve_kandidaten(
        namen={"opencode": ["opencode/deepseek-v4.1-flash"]},
        katalog_pfad=katalog_datei,
        melder=lambda _t: None)
    assert {k["model"] for k in reserve} == {
        "opencode/deepseek-v4.1-flash"}
    assert reserve[0]["hersteller"] == "deepseek"
    assert reserve[0]["quelle"]


def test_w2_gesperrte_ids_fehlen_in_alle_kandidaten(katalog_datei):
    """W2: beide Sperr-IDs fehlen. GESPERRT ist datengetrieben (kein Pauschal-
    Block): die Sperre bleibt eigenstaendig; danach greift die Familien-Kuratierung.

    E2-Nachzug (SYS-MODELLWAHL-01): die `opencode/`-Zen-IDs fehlen jetzt
    ZUSAETZLICH ueber den Zen-Ausschluss (nur Reserve) — darum ist auch das
    NICHT gesperrte opencode/ling-3.0-flash-free nicht mehr im Normal-Topf."""
    meldungen = []
    kandidaten = _ECHTE_ALLE_KANDIDATEN(
                                        runner=lambda: REGISTRY_ROH_LIVE + "\nopenai/gpt-6.1-sol",
                                        katalog_pfad=katalog_datei,
                                        melder=meldungen.append)
    modelle = {k["model"] for k in kandidaten}
    assert "opencode/mimo-v2.5-free" not in modelle
    assert "opencode/nemotron-3-ultra-free" not in modelle
    # #3360: das ganze Direktkonto ist ausgeschlossen.
    assert "deepseek/deepseek-flash" not in modelle
    assert "deepseek/deepseek-v4.1-flash" not in modelle
    assert "openai/gpt-5.6-sol" not in modelle
    assert "openai/gpt-6.1-sol" in modelle
    # E2 Zen-Ausschluss: der opencode/-Durchreicher ist nur noch Reserve.
    assert "opencode/ling-3.0-flash-free" not in modelle
    # Beide Ausschluesse sind LAUT (P0 "keine stillen Limits").
    assert any("GESPERRT" in m for m in meldungen), meldungen
    assert any("OpenCode Zen" in m for m in meldungen), meldungen


def test_w2_gesperrt_ist_daten_mit_beleg_grund_je_zeile():
    """Regel feedback_modellkarte_einzige_faehigkeits_quelle: die Sperre ist
    eine Daten-Tabelle — voll-qualifizierte IDs, Grund je Zeile mit Beleg."""
    assert isinstance(mr.GESPERRT, dict) and mr.GESPERRT
    for model_id, grund in mr.GESPERRT.items():
        assert "/" in model_id, "voll-qualifizierte ID mit Praefix: %s" % model_id
        # Benannte Hans-Entscheide (Datum im Grund Pflicht): -fast zu teuer
        # (2026-09-24/-10-03); GLM-5.3 nicht ueber Zai, nur opencode-go (2026-10-16).
        assert ("MEMO_Pruefer-Ausfaelle" in grund or
                (model_id in {"openai/gpt-6-sol-fast", "openai/gpt-6-luna-fast",
                                  "openai/gpt-6.1-sol-fast", "openai/gpt-6.1-terra-fast",
                              "zai-coding-plan/glm-5.3",
                              "zai-coding-plan/glm-5.3-flash"}
                 and ("Hans 2026-09-24" in grund or "Hans 2026-10-03" in grund
                      or "Hans 2026-10-16" in grund))), model_id
        assert grund.strip(), model_id


# --------------------------------------------------------------------------- #
# SYS-MODELLWAHL-01 E1/E2 (2026-09-21) — KONTO_ALLOWLIST + Zen-Ausschluss
# --------------------------------------------------------------------------- #
def test_e1_e2_konto_allowlist_positivliste(katalog_datei):
    """Die Konto-Achse bleibt eng; die fruehere zai-Zeile ist in W8 gefaltet."""
    assert set(mr.KONTO_ALLOWLIST) == {"opencode-go", "commandcode"}
    assert mr.KONTO_ALLOWLIST["opencode-go"] == {
        "deepseek-v4.1-flash", "glm-5.3-flash",
        "qwen3.8-flash",
    }   # Muse-Zeilen raus: Hans 2026-10-01 (KADER); MiniMax M3 raus: Hans 2026-10-04
    assert "zai-coding-plan" not in mr.KONTO_ALLOWLIST

    roh = "\n".join([
        "zai-coding-plan/glm-5.3-flash",   # Hans 2026-10-16 GESPERRT -> raus
        "zai-coding-plan/glm-5.3",         # Familie nicht erlaubt -> raus
        "zai-coding-plan/glm-5.2",         # Familie nicht erlaubt -> raus
        "opencode-go/glm-5.3-flash",       # E2 erlaubt    -> bleibt
        "opencode-go/grok-4.5",            # nicht erlaubt -> raus
        "openai/gpt-6.1-sol",              # Familie erlaubt -> bleibt
        "kimi-for-coding/k3",              # Familie moonshot, Basis nicht erlaubt -> raus
    ])
    meldungen = []
    kandidaten = _ECHTE_ALLE_KANDIDATEN(runner=lambda: roh,
                                        katalog_pfad=katalog_datei,
                                        melder=meldungen.append)
    modelle = {k["model"] for k in kandidaten}
    assert "zai-coding-plan/glm-5.3-flash" not in modelle   # GESPERRT (Hans 2026-10-16)
    assert "zai-coding-plan/glm-5.3" not in modelle
    assert "zai-coding-plan/glm-5.2" not in modelle
    assert "opencode-go/glm-5.3-flash" in modelle
    assert "opencode-go/grok-4.5" not in modelle
    # Konto ohne Konto-Allowlist ist nicht mehr automatisch frei: Familie entscheidet.
    assert "openai/gpt-6.1-sol" in modelle
    assert "kimi-for-coding/k3" not in modelle
    assert any("KONTO_ALLOWLIST" in m for m in meldungen), meldungen
    assert any("FAMILIEN_ALLOWLIST" in m for m in meldungen), meldungen


def test_e2_zen_ausschluss_trifft_nur_opencode_nicht_opencode_go(katalog_datei):
    """E2: EXAKT das Praefix `opencode` (Zen-Durchreicher) faellt aus dem
    Normal-Topf (nur Reserve); das eigene Konto `opencode-go` wird NICHT als Zen
    behandelt (nur seine Allowlist greift). Der Zen-Ausschluss ist LAUT."""
    roh = "\n".join([
        "opencode/glm-5.3-flash",          # Zen -> raus (Reserve)
        "opencode/deepseek-v4.1-flash",    # Zen -> raus (Reserve)
        "opencode-go/glm-5.3-flash",       # opencode-go, erlaubt -> bleibt
    ])
    meldungen = []
    kandidaten = _ECHTE_ALLE_KANDIDATEN(runner=lambda: roh,
                                        katalog_pfad=katalog_datei,
                                        melder=meldungen.append)
    modelle = {k["model"] for k in kandidaten}
    assert "opencode/glm-5.3-flash" not in modelle
    assert "opencode/deepseek-v4.1-flash" not in modelle
    assert "opencode-go/glm-5.3-flash" in modelle
    assert any("OpenCode Zen" in m for m in meldungen), meldungen


def test_e2_gesperrt_hat_vorrang_vor_zen_meldung(katalog_datei):
    """Reihenfolge GESPERRT -> KONTO_ALLOWLIST -> Zen: ein gesperrtes opencode/-
    Modell wird als GESPERRT gemeldet (nicht doppelt als Zen)."""
    roh = "\n".join([
        "opencode/mimo-v2.5-free",         # GESPERRT (und opencode/)
        "opencode/qwen3.8-flash",          # nur Zen
        "openai/gpt-6.1-sol",              # bleibt
    ])
    meldungen = []
    kandidaten = _ECHTE_ALLE_KANDIDATEN(runner=lambda: roh,
                                        katalog_pfad=katalog_datei,
                                        melder=meldungen.append)
    modelle = {k["model"] for k in kandidaten}
    assert "opencode/mimo-v2.5-free" not in modelle
    assert "opencode/qwen3.8-flash" not in modelle
    assert "openai/gpt-6.1-sol" in modelle
    gesperrt_zeile = [m for m in meldungen if "GESPERRT" in m]
    zen_zeile = [m for m in meldungen if "OpenCode Zen" in m]
    assert gesperrt_zeile and "opencode/mimo-v2.5-free" in gesperrt_zeile[0]
    # Das gesperrte Modell steht NICHT (auch) in der Zen-Zeile.
    assert zen_zeile and "opencode/mimo-v2.5-free" not in zen_zeile[0]
    assert "opencode/qwen3.8-flash" in zen_zeile[0]


def test_e2_zen_reserve_kandidaten_form(katalog_datei):
    """`zen_reserve_kandidaten()` liefert die Reserve-Dicts in alle_kandidaten-
    Form; cli='opencode', model in ZEN_RESERVE (opencode/-praefixiert).

    Live-Read (Audit 2026-09-21): `namen` wird so gefaked, dass ALLE 3 Reserve-IDs
    (nach KADER, Hans 2026-10-01, und MiniMax-Entzug, Hans 2026-10-04) aktuell in
    der Zugangsliste stehen -> alle 3 kommen durch."""
    kand = mr.zen_reserve_kandidaten(
        namen={"opencode": sorted(mr.ZEN_RESERVE)},
        katalog_pfad=katalog_datei)
    assert len(kand) == len(mr.ZEN_RESERVE) == 3
    for k in kand:
        assert set(k) == {"cli", "model", "hersteller", "quelle"}
        assert k["cli"] == "opencode"
        assert k["model"] in mr.ZEN_RESERVE
        assert k["model"].startswith("opencode/")


def test_e3_zen_reserve_live_fehlende_id_faellt_raus_und_meldet_laut(katalog_datei):
    """Audit 2026-09-21 (Befund E3): die Reserve liest LIVE aus derselben Registry.
    Eine `ZEN_RESERVE`-ID, die live NICHT vorkommt, wird NICHT eingespeist und LAUT
    gemeldet (P0 keine stillen Limits) — kein eingefrorenes Raten aus dem
    frozenset."""
    fehlend = "opencode/qwen3.8-flash"
    live_ids = sorted(mr.ZEN_RESERVE - {fehlend})
    meldungen = []
    kand = mr.zen_reserve_kandidaten(namen={"opencode": live_ids},
                                     melder=meldungen.append,
                                     katalog_pfad=katalog_datei)
    modelle = {k["model"] for k in kand}
    # Nur die live vorhandenen IDs stehen drin; die fehlende faellt heraus.
    assert modelle == set(live_ids), modelle
    assert fehlend not in modelle
    # ... und genau darueber gibt es eine LAUTE Zeile mit ID + Quelle + Konsequenz.
    laut = [m for m in meldungen if "live NICHT" in m]
    assert laut, meldungen
    assert fehlend in laut[0]
    assert "ZEN_RESERVE" in laut[0] and "keine stillen Limits" in laut[0]


def test_e3_zen_reserve_default_liest_live(monkeypatch, katalog_datei):
    """Der Default liest live (kein namen-Argument) — belegt ueber eine gefakete
    `bekannte_namen`, dass die Reserve deren Ausgabe filtert statt blind das
    frozenset zu nehmen."""
    monkeypatch.setattr(mr, "bekannte_namen",
                        lambda **_kw: {"opencode": ["opencode/glm-5.3-flash"]})
    kand = mr.zen_reserve_kandidaten(melder=lambda _t: None,
                                     katalog_pfad=katalog_datei)
    assert {k["model"] for k in kand} == {"opencode/glm-5.3-flash"}


def test_e4_zen_reserve_requires_opencode_not_pi_inventory(katalog_datei):
    """Nearest test_e3_zen_reserve_default_liest_live only has a healthy OC.

    This catches false reserve injection when only Pi lists the Zen IDs.
    """
    messages = []
    candidates = mr.zen_reserve_kandidaten(
        namen={"opencode": [], "pi": sorted(mr.ZEN_RESERVE)},
        katalog_pfad=katalog_datei, melder=messages.append)
    assert candidates == []
    assert any("REGISTRY-AUSFALL" in m and "OpenCode" in m for m in messages)


def test_e1_e2_fehlende_erlaubte_id_wird_laut_gemeldet(katalog_datei):
    """Audit 2026-09-21: liefert ein Konto MIT Allowlist-Eintrag eine erlaubte
    Ziel-ID live GAR NICHT (hier: opencode-go liefert 0 seiner 3 erlaubten
    Basisnamen), verschwindet sie NICHT still — eine laute Zeile pro Konto nennt
    die fehlenden Basisnamen + Konsequenz (P0 'keine stillen Limits')."""
    roh = "\n".join([
        "openai/gpt-6.1-sol",              # Konto ohne Allowlist -> bleibt
        "zai-coding-plan/glm-5.3-flash",   # zai: GESPERRT (Hans 2026-10-16)
    ])
    meldungen = []
    kandidaten = _ECHTE_ALLE_KANDIDATEN(runner=lambda: roh,
                                        katalog_pfad=katalog_datei,
                                        melder=meldungen.append)
    modelle = {k["model"] for k in kandidaten}
    # Kandidatenmenge unveraendert — nur eine Zusatz-MELDUNG.
    assert "openai/gpt-6.1-sol" in modelle
    assert "zai-coding-plan/glm-5.3-flash" not in modelle
    fehl = [m for m in meldungen if "live NICHT vorhanden" in m]
    # opencode-go: kein einziger seiner erlaubten Basisnamen live -> feuert.
    assert any("opencode-go" in m for m in fehl), meldungen
    go_zeile = [m for m in fehl if "opencode-go" in m][0]
    assert "glm-5.3-flash" in go_zeile and "qwen3.8-flash" in go_zeile
    assert "Abschnitt K" in go_zeile and "keine stillen Limits" in go_zeile
    # W8-Faltung: zai-coding-plan hat KEINE Konto-Allowlist mehr; die Familien-
    # Positivliste uebernimmt und erzeugt hier keine Konto-Fehlmeldung.
    assert not any("Konto 'zai-coding-plan'" in m for m in fehl), meldungen


def test_e1_e2_alle_erlaubten_ids_live_da_meldet_nicht(katalog_datei):
    """Gegentest: sind ALLE erlaubten Basisnamen eines Konts live vorhanden,
    feuert die 'live NICHT vorhanden'-Zeile fuer dieses Konto NICHT."""
    roh = "\n".join([
        "zai-coding-plan/glm-5.3-flash",       # zai: vollstaendig live
        "opencode-go/deepseek-v4.1-flash",     # opencode-go: alle 3 ...
        "opencode-go/glm-5.3-flash",
        "opencode-go/qwen3.8-flash",
    ])
    meldungen = []
    _ECHTE_ALLE_KANDIDATEN(runner=lambda: roh,
                           katalog_pfad=katalog_datei,
                           melder=meldungen.append)
    konto_fehl = [m for m in meldungen
                  if "Konto 'opencode-go'" in m and "live NICHT vorhanden" in m]
    assert konto_fehl == [], meldungen


def test_minimax_m3_ist_in_keiner_schreibweise_kandidat(katalog_datei):
    """Hans-Entscheid 2026-10-04 ("minimax generell rausnehmen"; Bau-Bilanz 8 von
    14 Bau-Einsaetzen ohne verwertbares Ergebnis): MiniMax M3 steht in KEINER
    Positivliste mehr und ist weder im Normal-Topf noch in der Zen-Reserve
    Kandidat — auch wenn beide Abruf-Schreibweisen live vorhanden sind und der
    Hersteller belegt aufloest. Der Ausschluss ist LAUT (P0 keine stillen Limits)."""
    go, zen = "opencode-go/minimax-m3", "opencode/minimax-m3"
    assert "minimax-m3" not in mr.KONTO_ALLOWLIST["opencode-go"]
    assert "minimax" not in mr.FAMILIEN_ALLOWLIST
    assert not any("minimax" in basis for menge in mr.FAMILIEN_ALLOWLIST.values()
                   for basis in menge)
    assert not any("minimax" in model for model in mr.ZEN_RESERVE)
    # Der Hersteller loest weiter belegt auf — der Ausschluss kommt aus den
    # Positivlisten, nicht aus einer fehlenden Herkunft.
    assert mr.hersteller(go, katalog_pfad=katalog_datei)[0] == "minimax"
    assert mr.hersteller(zen, katalog_pfad=katalog_datei)[0] == "minimax"

    roh = "\n".join([go, zen, "opencode-go/glm-5.3-flash", "openai/gpt-6.1-sol"])
    meldungen = []
    kandidaten = _ECHTE_ALLE_KANDIDATEN(runner=lambda: roh,
                                        katalog_pfad=katalog_datei,
                                        melder=meldungen.append)
    modelle = {k["model"] for k in kandidaten}
    assert go not in modelle and zen not in modelle, modelle
    assert not any("minimax" in m for m in modelle), modelle
    # Gegenprobe: die Nachbarn im selben Konto / Topf bleiben Kandidat.
    assert "opencode-go/glm-5.3-flash" in modelle
    assert "openai/gpt-6.1-sol" in modelle
    konto_zeile = [m for m in meldungen
                   if "KONTO_ALLOWLIST" in m and "nicht Kandidat" in m]
    assert konto_zeile and go in konto_zeile[0], meldungen

    # Zen-Reserve: auch live vorhanden wird die ID nicht eingespeist.
    reserve = mr.zen_reserve_kandidaten(
        namen={"opencode": sorted(mr.ZEN_RESERVE | {zen})},
        katalog_pfad=katalog_datei, melder=lambda _t: None)
    reserve_modelle = {k["model"] for k in reserve}
    assert zen not in reserve_modelle, reserve_modelle
    assert reserve_modelle == set(mr.ZEN_RESERVE), reserve_modelle


# --------------------------------------------------------------------------- #
# SYS-MODELLWAHL-01 E4 (2026-09-21) — Familien-Drift-Melder + Heilung
# --------------------------------------------------------------------------- #
def test_e4_familien_drift_meldet_nur_unuebersetzte_strings(tmp_path):
    """E4-Melder: gemeldet wird NUR ein Durchreicher-Modell mit gesetztem, aber
    UNuebersetztem Katalog-`family`. Uebersetzte Strings, native claude-Namen und
    Stealth (HERSTELLER_NICHT_OFFENGELEGT) werden NICHT gemeldet (Befund 3)."""
    pfad = _katalog_mit_opencode_go(tmp_path, {
        "mystery-x": {"family": "voellig-neu", "name": "Mystery X"},  # -> Drift
        "glm-neu": {"family": "glm", "name": "GLM neu"},              # uebersetzt
    })
    namen = {"opencode": [
        "opencode-go/mystery-x",     # unuebersetzt -> gemeldet
        "opencode-go/glm-neu",       # glm -> uebersetzt -> nicht
        "opencode/big-pickle",       # Stealth -> nicht
        "claude-opus-5",             # native (kein Durchreicher) -> nicht
    ]}
    drift = mr.familien_drift(namen=namen, katalog_pfad=pfad)
    assert drift == {"voellig-neu": ["opencode-go/mystery-x"]}, drift


def test_e4_heilung_nemotron_ling_muse_familie(tmp_path, monkeypatch):
    """E4-Heilung: die drei neu belegten Katalog-`family`-Strings loesen jetzt
    ihre Familie auf (nemotron->nvidia, ling->ant-group, muse->meta)."""
    pfad = _katalog_mit_opencode_go(tmp_path, {
        "nemotron-3.5-lightning": {"family": "nemotron-free", "name": "N"},
        "ling-3.0-flash-fin": {"family": "ling", "name": "L"},
        "muse-spark-1.3x": {"family": "muse", "name": "M3"},
        "muse-spark-1.2x": {"family": "muse-free", "name": "M2"},
    })
    monkeypatch.setattr(mr, "KATALOG_PFAD", pfad)
    assert mr.hersteller("opencode-go/nemotron-3.5-lightning")[0] == "nvidia"
    assert mr.hersteller("opencode-go/ling-3.0-flash-fin")[0] == "ant-group"
    assert mr.hersteller("opencode-go/muse-spark-1.3x")[0] == "meta"
    assert mr.hersteller("opencode-go/muse-spark-1.2x")[0] == "meta"


def test_e4_regression_glm_deepseek_flash_bleiben_aufgeloest(tmp_path, monkeypatch):
    """Regression (verworfene Gap-Annahme): glm-5.3-flash / deepseek-v4.1-flash
    sind schon jetzt familien-aufgeloest — ueber das echte Konto-Praefix bzw. das
    Katalog-`family`-Feld. Das wird eingefroren, damit die Gap-Annahme nicht
    zurueckkehrt."""
    # Echte Konto-Praefixe (kein Katalog noetig):
    assert mr.hersteller("zai-coding-plan/glm-5.3-flash")[0] == "zai"
    assert mr.hersteller("deepseek/deepseek-v4.1-flash")[0] == "deepseek"
    # Durchreicher-Form ueber das Katalog-`family`-Feld:
    pfad = _katalog_mit_opencode_go(tmp_path, {
        "glm-5.3-flash": {"family": "glm", "name": "GLM-5.3-Flash"},
        "deepseek-v4.1-flash": {"family": "deepseek", "name": "DeepSeek V4.1 Flash"},
    })
    monkeypatch.setattr(mr, "KATALOG_PFAD", pfad)
    assert mr.hersteller("opencode-go/glm-5.3-flash")[0] == "zai"
    assert mr.hersteller("opencode-go/deepseek-v4.1-flash")[0] == "deepseek"


# --------------------------------------------------------------------------- #
# SYS-MODELLWAHL-01 W8 — abschliessende Familien-Positivliste
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("modell,basis", [
    ("agy/gemini-4-neon-xhigh", "gemini-4-neon"),
    ("agy/gemini-4-neon-high", "gemini-4-neon"),
    ("agy/gemini-4-neon-medium", "gemini-4-neon"),
    ("agy/gemini-4-neon-low", "gemini-4-neon"),
    ("openai/gpt-5.6-luna-fast", "gpt-5.6-luna"),
    ("zai-coding-plan/glm-5.3-highspeed", "glm-5.3"),
    ("opencode/muse-spark-1.3-contributor-free", "muse-spark-1.3-contributor-free"),
    ("agy/gemini-4-neon-lite", "gemini-4-neon-lite"),
    ("agy/gemini-4-neon-thinking", "gemini-4-neon-thinking"),
    ("openai/gpt-5.6-sol-20251001", "gpt-5.6-sol-20251001"),
])
def test_w8_basisnamen_mapping_ist_deterministisch(modell, basis):
    assert mr._basisname_fuer_familie(modell) == basis


def test_w8_familie_ohne_eintrag_faellt_laut_raus(tmp_path, monkeypatch):
    pfad = tmp_path / "models.json"
    pfad.write_text(json.dumps({
        "agy": {"models": {"grok-4.5": {"family": "grok"}}},
        "anthropic": {"models": {}},
    }), encoding="utf-8")
    monkeypatch.setattr(mr, "KATALOG_PFAD", str(pfad))
    monkeypatch.setattr(mr, "bekannte_namen", lambda **_kw: {
        "opencode": [], "claude": [], "agy": ["agy/grok-4.5"],
    })
    meldungen = []
    kandidaten = _ECHTE_ALLE_KANDIDATEN(melder=meldungen.append)
    assert kandidaten == []
    assert any("FAMILIEN_ALLOWLIST" in m and "xai" in m
               and "agy/grok-4.5" in m for m in meldungen), meldungen


def test_w8_normal_topf_laesst_nur_kuratierte_basisnamen(monkeypatch):
    monkeypatch.setattr(mr, "bekannte_namen", lambda **_kw: {
        "opencode": [
            "openai/gpt-6-luna", "openai/gpt-6-luna-thinking",
            "zai-coding-plan/glm-5.3-flash", "zai-coding-plan/glm-5.3-highspeed",
        ],
        "claude": [], "agy": [],
    })
    meldungen = []
    kandidaten = _ECHTE_ALLE_KANDIDATEN(melder=meldungen.append)
    modelle = {k["model"] for k in kandidaten}
    # zai-glm-5.3-flash ist seit Hans 2026-10-16 GESPERRT (nur ueber opencode-go).
    assert modelle == {"openai/gpt-6-luna"}
    assert any("gpt-6-luna-thinking" in m
               for m in meldungen if "FAMILIEN_ALLOWLIST" in m), meldungen
    assert any("glm-5.3-highspeed" in m
               for m in meldungen if "CLI_KONTO_AUSSCHLUSS" in m), meldungen


def test_w8_zen_reserve_filtert_familienfremdes_modell_laut(tmp_path, monkeypatch):
    pfad = _katalog_mit_opencode_go(tmp_path, {})
    daten = json.loads(Path(pfad).read_text(encoding="utf-8"))
    daten["opencode"]["models"]["gpt-5.6-other"] = {"family": "gpt"}
    Path(pfad).write_text(json.dumps(daten), encoding="utf-8")
    monkeypatch.setattr(mr, "KATALOG_PFAD", pfad)
    unerwuenscht = "opencode/gpt-5.6-other"
    monkeypatch.setattr(mr, "ZEN_RESERVE", {unerwuenscht})
    meldungen = []
    kandidaten = mr.zen_reserve_kandidaten(
        namen={"opencode": [unerwuenscht]}, melder=meldungen.append)
    assert kandidaten == []
    assert any("Zen-Notfall-Reserve" in m and unerwuenscht in m
               for m in meldungen), meldungen


def test_w8_anthropic_alias_und_vollnamen_sind_abschliessend_kuratiert(tmp_path):
    pfad = tmp_path / "models.json"
    pfad.write_text(json.dumps({"anthropic": {"models": {
        "claude-fable-5": {}, "claude-opus-5-6": {},
        "claude-opus-5": {}, "claude-opus-4-8": {},
        "claude-sonnet-5": {}, "claude-sonnet-5-6": {},
        "claude-haiku-4-5": {}, "claude-haiku-5-5": {},
    }}}), encoding="utf-8")
    kandidaten = _ECHTE_ALLE_KANDIDATEN(
        runner=lambda: "", katalog_pfad=str(pfad), melder=lambda _t: None)
    modelle = {k["model"] for k in kandidaten}
    assert {"claude-opus-5-6",
            "claude-sonnet-5-6", "claude-haiku-5-5"} <= modelle
    # Sonnet 5 ist draussen (KADER, Hans 2026-10-01); der Kurzname `sonnet`
    # zeigt seit Messung 2026-12-25 auf 5.6, bleibt wegen wanderndem Ziel draussen.
    assert {"opus", "sonnet", "claude-opus-5", "claude-opus-4-8", "fable",
            "claude-fable-5", "claude-sonnet-5", "haiku", "claude-haiku-4-5"}.isdisjoint(modelle)
    assert "fable" in mr.CLAUDE_ALIASE  # expliziter Override bleibt gueltig


def test_kurzname_sonnet_ist_nicht_in_der_anthropic_allowlist(tmp_path):
    """`sonnet` zeigt auf 5.6 (Messung 2026-12-25, #5536), bleibt aber wegen
    wanderndem Alias-Ziel aus der Wahl. Sonnet nur ueber den vollen Namen
    (seit Hans 2026-12-21 #5277 `claude-sonnet-5-6`). Fliegt LAUT raus."""
    assert "sonnet" not in mr.FAMILIEN_ALLOWLIST["anthropic"]
    assert "claude-sonnet-5-6" in mr.FAMILIEN_ALLOWLIST["anthropic"]
    pfad = tmp_path / "models.json"
    pfad.write_text(json.dumps({"anthropic": {"models": {
        "claude-sonnet-5-6": {},
    }}}), encoding="utf-8")
    meldungen = []
    kandidaten = _ECHTE_ALLE_KANDIDATEN(
        runner=lambda: "", katalog_pfad=str(pfad), melder=meldungen.append)
    modelle = {k["model"] for k in kandidaten}
    assert "sonnet" in mr.CLAUDE_ALIASE  # der Alias wird weiter in die Namen gespeist
    assert "sonnet" not in modelle
    assert "claude-sonnet-5-6" in modelle
    assert any("FAMILIEN_ALLOWLIST" in m and "nicht Kandidat" in m
               and "sonnet" in m.split("anthropic:", 1)[-1]
               for m in meldungen), meldungen


def test_w9_fast_sperre_und_opus_alias_bleiben_draussen(tmp_path):
    katalog = tmp_path / "models.json"
    katalog.write_text(json.dumps({"anthropic": {"models": {
        "claude-opus-5-6": {},
    }}}), encoding="utf-8")
    roh = "\n".join([
        "openai/gpt-6.1-sol", "openai/gpt-6.1-sol-fast",
        "openai/gpt-6-luna", "openai/gpt-6-luna-fast",
        "openai/gpt-6-sol",  # SOL61-1: Vorgänger draussen, neu drin
    ])
    meldungen = []
    kandidaten = _ECHTE_ALLE_KANDIDATEN(
        runner=lambda: roh, katalog_pfad=str(katalog), melder=meldungen.append)
    modelle = {k["model"] for k in kandidaten}
    assert {"openai/gpt-6.1-sol", "openai/gpt-6-luna",
            "claude-opus-5-6"} <= modelle
    assert {"openai/gpt-6.1-sol-fast", "openai/gpt-6-luna-fast",
            "openai/gpt-6-sol", "opus"}.isdisjoint(modelle)
    assert any("GESPERRT" in m and "openai/gpt-6.1-sol-fast" in m
               and "openai/gpt-6-luna-fast" in m for m in meldungen)


def test_sol61_gpt_6_sol_ist_kein_kandidat_und_hat_keine_freigabe(tmp_path):
    """SOL61-1 (Hans 2026-10-03): nach GPT-6 Sol -> GPT-6.1 Sol ist
    `openai/gpt-6-sol` KEIN Kandidat mehr (Familien-Positivliste
    `FAMILIEN_ALLOWLIST["openai"]`) und traegt in der Modellkarte
    (REFERENZ_Modell-Kategorien-v0.md) keine Freigabe mehr."""
    katalog = tmp_path / "models.json"
    katalog.write_text(json.dumps({"anthropic": {"models": {
        "claude-opus-5-6": {},
    }}}), encoding="utf-8")
    roh = "\n".join([
        "openai/gpt-6-sol",          # Vorgänger — soll draussen sein
        "openai/gpt-6.1-sol",        # Nachfolger — soll drin sein
        "openai/gpt-6-luna",         # Vergleich
    ])
    meldungen = []
    kandidaten = _ECHTE_ALLE_KANDIDATEN(
        runner=lambda: roh, katalog_pfad=str(katalog), melder=meldungen.append)
    modelle = {k["model"] for k in kandidaten}
    # (a) GPT-6 Sol faellt raus (Familien-Positivliste), GPT-6.1 Sol ist drin.
    assert "openai/gpt-6-sol" not in modelle, modelle
    assert "openai/gpt-6.1-sol" in modelle, modelle
    # Die Familie meldet das laut (P0 keine stillen Limits).
    assert any("FAMILIEN_ALLOWLIST" in m and "gpt-6-sol" in m
               for m in meldungen), meldungen
    # (b) Modellkarte (REFERENZ_Modell-Kategorien-v0.md, gelesen ueber den
    # echten Kartenleser scripts/modellkarte.py — Muster tests/test_modellkarte.py:96/:121):
    # `openai/gpt-6-sol` traegt KEINE Freigabe mehr (leer), `openai/gpt-6.1-sol`
    # erbt genau {"pruefung","bau","recon"} vom Vorgaenger.
    karte = modellkarte.kategorie_quelle()
    assert karte[("opencode", "openai/gpt-6-sol")]["freigabe"] == frozenset()
    assert karte[("opencode", "openai/gpt-6.1-sol")]["freigabe"] == frozenset(
        {"pruefung", "bau", "recon"})


def test_sol61_gpt_6_1_sol_fast_ist_gesperrt(tmp_path):
    """SOL61-1 (Hans 2026-10-03): die Schnell-Variante
    `openai/gpt-6.1-sol-fast` ist gesperrt (Grund analog `gpt-6-sol-fast`)."""
    katalog = tmp_path / "models.json"
    katalog.write_text(json.dumps({"anthropic": {"models": {
        "claude-opus-5-6": {},
    }}}), encoding="utf-8")
    roh = "\n".join([
        "openai/gpt-6.1-sol", "openai/gpt-6.1-sol-fast",
    ])
    meldungen = []
    kandidaten = _ECHTE_ALLE_KANDIDATEN(
        runner=lambda: roh, katalog_pfad=str(katalog), melder=meldungen.append)
    modelle = {k["model"] for k in kandidaten}
    assert "openai/gpt-6.1-sol" in modelle, modelle
    assert "openai/gpt-6.1-sol-fast" not in modelle, modelle
    # GESPERRT-Eintrag ist belegt + Hans 2026-10-03 als Begründung (Daten, nicht Meldung).
    assert "openai/gpt-6.1-sol-fast" in mr.GESPERRT
    assert "Hans 2026-10-03" in mr.GESPERRT["openai/gpt-6.1-sol-fast"]
    # Die GESPERRT-Zusammenfassungs-Meldung nennt das Modell (das ist der sichtbare Beleg).
    assert any("GESPERRT" in m and "openai/gpt-6.1-sol-fast" in m
               for m in meldungen), meldungen


def test_terra61_kandidat_fast_gesperrt_opus_bleibt_zugaenglich(tmp_path):
    katalog = tmp_path / "models.json"
    katalog.write_text(json.dumps({"anthropic": {"models": {
        "claude-opus-5-6": {},
    }}}), encoding="utf-8")
    meldungen = []
    kandidaten = _ECHTE_ALLE_KANDIDATEN(
        runner=lambda: "openai/gpt-6.1-terra\nopenai/gpt-6.1-terra-fast",
        katalog_pfad=str(katalog), melder=meldungen.append)
    modelle = {k["model"] for k in kandidaten}
    assert {"openai/gpt-6.1-terra", "claude-opus-5-6"} <= modelle
    assert "openai/gpt-6.1-terra-fast" not in modelle
    assert "Router-Wahl 2026-11-04" in mr.GESPERRT["openai/gpt-6.1-terra-fast"]
    assert any("GESPERRT" in m and "openai/gpt-6.1-terra-fast" in m for m in meldungen)
    assert mr.pruefe_modellname("opencode", "openai/gpt-6.1-terra-fast")[0] is False


def test_w8_familienziele_melden_ehrlichen_wirkungsbereich(tmp_path, monkeypatch):
    pfad = tmp_path / "models.json"
    pfad.write_text(json.dumps({
        "opencode": {"models": {
            "deepseek-v4.1-flash": {"family": "deepseek"},
        }},
        "opencode-go": {"models": {
            "glm-5.3-flash": {"family": "glm"},
        }},
    }), encoding="utf-8")
    monkeypatch.setattr(mr, "KATALOG_PFAD", str(pfad))
    monkeypatch.setattr(mr, "FAMILIEN_ALLOWLIST", {
        "deepseek": {"deepseek-v4.1-flash"},
        "google": {"gemini-4-neon"},
        "moonshot": {"kimi-k2.7-code"},
        "zai": {"glm-5.3-flash"},
    })
    monkeypatch.setattr(mr, "bekannte_namen", lambda **_kw: {
        "opencode": [
            "opencode/deepseek-v4.1-flash", "opencode/kimi-k2.7-code",
        ],
        "claude": [], "agy": ["opencode-go/glm-5.3-flash"],
    })
    meldungen = []
    _ECHTE_ALLE_KANDIDATEN(melder=meldungen.append)
    assert any("moonshot/kimi-k2.7-code ist vollstaendig unwirksam" in m
               for m in meldungen), meldungen
    assert any("google/gemini-4-neon ist vollstaendig unwirksam" in m
               for m in meldungen), meldungen
    assert any("deepseek/deepseek-v4.1-flash ist nur in der Reserve wirksam" in m
               for m in meldungen), meldungen
    wirkungs_meldungen = [m for m in meldungen
                          if "FAMILIEN_ALLOWLIST-Ziel" in m]
    assert not any("nur im Normal-Topf wirksam" in m
                   for m in wirkungs_meldungen), wirkungs_meldungen
    assert len(wirkungs_meldungen) == 3, wirkungs_meldungen


def test_commandcode_nur_zwei_modelle_sind_kandidat(katalog_datei):
    """Ticket #867: vom Command-Code-Abo (~100 Modelle) kommen genau zwei durch."""
    roh = chr(10).join([
        "commandcode/deepseek/deepseek-v4.1-flash",
        "commandcode/z-ai/glm-5.3-flash",
        "commandcode/z-ai/glm-5.3-flashx",            # nicht erlaubt
        "commandcode/deepseek/deepseek-v4.1-flash-fast",  # nicht erlaubt
        "commandcode/moonshotai/Kimi-K3",             # nicht erlaubt
        "commandcode/deepseek/deepseek-v4-pro",       # nicht erlaubt
    ])
    pi_roh = chr(10).join(
        ["provider      model   context  max-out  thinking  images"] + [
            "commandcode   %s   1M   65.5K   yes   yes" % z.split("/", 1)[1]
            for z in roh.split(chr(10))])
    meldungen = []
    kandidaten = _ECHTE_ALLE_KANDIDATEN(
        runner={"opencode": lambda: roh, "pi": lambda: pi_roh,
                "agy": lambda: ""},
        katalog_pfad=katalog_datei, melder=meldungen.append)
    erwartet = {
        "commandcode/deepseek/deepseek-v4.1-flash": "deepseek",
        "commandcode/z-ai/glm-5.3-flash": "zai",
    }
    # Hans 2026-11-16: genau die zwei Modelle unter opencode UND pi.
    for cli in ("opencode", "pi"):
        commandcode = {k["model"]: k["hersteller"] for k in kandidaten
                       if k["cli"] == cli and k["model"].startswith("commandcode/")}
        assert commandcode == erwartet, (cli, commandcode)
    assert not any("CLI_KONTO_AUSSCHLUSS" in m for m in meldungen), meldungen


# Nachfolger von test_commandcode_unter_pi_wird_laut_abgelehnt_und_fremder_unterpfad_bleibt_draussen:
# seit Ticket #867 (Hans 2026-11-16) laeuft Command Code auch ueber pi, die Sperre fiel weg.
def test_commandcode_unter_pi_nur_zwei_modelle_und_fremder_unterpfad_bleibt_draussen(
        katalog_datei):
    assert "commandcode" not in mr.CLI_KONTO_AUSSCHLUSS.get("pi", set())
    pi_tab = chr(10).join(
        ["provider      model   context  max-out  thinking  images"] + [
            "commandcode   %s   1M   65.5K   yes   yes" % m
            for m in ("z-ai/glm-5.3-flash", "z-ai/glm-5.3-flashx")])
    ok, meldung = mr.pruefe_modellname(
        "pi", "commandcode/z-ai/glm-5.3-flash", runner=lambda: pi_tab,
        katalog_pfad=katalog_datei)
    assert ok, meldung
    ok, meldung = mr.pruefe_modellname(
        "pi", "commandcode/z-ai/glm-5.3-flashx", runner=lambda: pi_tab,
        katalog_pfad=katalog_datei)
    assert not ok and "KONTO_ALLOWLIST" in meldung
    # Unterpfad-Abschneiden gilt nur fuer commandcode, nicht fuer andere Anbieter.
    assert mr._basisname_fuer_familie("openai/evil/gpt-6.1-sol") == "evil/gpt-6.1-sol"
    assert mr._basisname_fuer_familie("commandcode/z-ai/glm-5.3-flash") == "glm-5.3-flash"


def test_pruefe_modellname_wendet_konto_allowlist_an():
    liste = chr(10).join([
        "commandcode/deepseek/deepseek-v4.1-flash",
        "commandcode/z-ai/glm-5.3-flash",
        "commandcode/moonshotai/Kimi-K3",
    ])
    for model, soll in (("commandcode/deepseek/deepseek-v4.1-flash", True),
                        ("commandcode/z-ai/glm-5.3-flash", True),
                        ("commandcode/moonshotai/Kimi-K3", False)):
        ok, meldung = mr.pruefe_modellname(
            "opencode", model, runner=lambda: liste, melder=lambda _t: None)
        assert ok is soll, (model, meldung)
        if not soll:
            assert "KONTO_ALLOWLIST" in meldung


def test_w8_zai_konto_ist_in_familienliste_gefaltet():
    assert "zai-coding-plan" not in mr.KONTO_ALLOWLIST
    assert mr.FAMILIEN_ALLOWLIST["zai"] == {"glm-5.3-flash"}


def test_w8_leere_familienliste_schaltet_filter_laut_aus(monkeypatch):
    monkeypatch.setattr(mr, "FAMILIEN_ALLOWLIST", {})
    # Isoliert die Familien-Regel; Konto-Ausschluss ist unabhaengig davon.
    monkeypatch.setattr(mr, "CLI_KONTO_AUSSCHLUSS", {})
    assert mr._familie_erlaubt("evil/voellig-unbekannt", None) is True
    monkeypatch.setattr(mr, "bekannte_namen", lambda **_kw: {
        "opencode": ["zai-coding-plan/glm-5.2"], "claude": [], "agy": [],
    })
    meldungen = []
    kandidaten = _ECHTE_ALLE_KANDIDATEN(melder=meldungen.append)
    assert {k["model"] for k in kandidaten} == {"zai-coding-plan/glm-5.2"}
    assert any("Familien-Filter AUS" in m
               and "Kandidatenmenge breiter als kuratiert" in m
               and "zai-Konto-Beschraenkung entfaellt" in m
               for m in meldungen), meldungen

    reserve_meldungen = []
    mr.zen_reserve_kandidaten(namen={"opencode": []},
                              melder=reserve_meldungen.append)
    assert any("Zen-Notfall-Reserve" in m and "Familien-Filter AUS" in m
               for m in reserve_meldungen), reserve_meldungen


@pytest.mark.parametrize("auswahl", ["normal", "reserve"])
def test_w8_katalog_wird_je_kandidaten_aufruf_nur_einmal_gelesen(
        katalog_datei, monkeypatch, auswahl):
    """Regression: Herstelleraufloesung teilt den einmal geladenen Katalog."""
    echte_katalog_funktion = mr.katalog
    aufrufe = []

    def zaehlend(*args, **kwargs):
        aufrufe.append(1)
        return echte_katalog_funktion(*args, **kwargs)

    monkeypatch.setattr(mr, "katalog", zaehlend)
    if auswahl == "normal":
        _ECHTE_ALLE_KANDIDATEN(
            runner=lambda: "\n".join([
                "opencode-go/glm-5.3-flash",
                "opencode/deepseek-v4.1-flash",
                "openai/gpt-5.6-sol",
            ]),
            katalog_pfad=katalog_datei, melder=lambda _t: None)
    else:
        mr.zen_reserve_kandidaten(
            namen={"opencode": [
                "opencode/glm-5.3-flash",
                "opencode/deepseek-v4.1-flash",
            ]},
            katalog_pfad=katalog_datei, melder=lambda _t: None)

    assert len(aufrufe) == 1


def test_w8_katalog_ausfall_wird_bei_jedem_retry_laut_gemeldet(tmp_path):
    """Regression Fix 5: ein zweiter Aufruf darf nicht am Cache verstummen."""
    kaputt = tmp_path / "kaputt.json"
    kaputt.write_text("{kaputt", encoding="utf-8")
    meldungen_je_aufruf = []

    for _ in range(2):
        meldungen = []
        _ECHTE_ALLE_KANDIDATEN(
            runner=lambda: "openai/gpt-5.6-sol",
            katalog_pfad=str(kaputt),
            melder=meldungen.append)
        meldungen_je_aufruf.append(
            [m for m in meldungen if "KATALOG-AUSFALL" in m])

    assert [len(m) for m in meldungen_je_aufruf] == [1, 1]


# --------------------------------------------------------------------------- #
# W-MODELLWAHL-W10-KONTEN — direkte Konten und Hand-Kategorien
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("konto", ["kimi-code-plan-cn", "kimi-code-plan-global"])
def test_w10_kimi_abo_regionen_sind_moonshot(konto):
    familie, quelle = mr.hersteller(f"{konto}/kimi-for-coding")
    assert familie == "moonshot"
    assert "Anbieter-Konto" in quelle
    assert gc.familie(f"{konto}/kimi-for-coding") == "moonshot"


def test_w10_flash_im_normal_topf_ohne_pro_und_kimi(tmp_path):
    """#3360: DeepSeek- und Kimi-Direktkonten fallen laut konto-weit heraus."""
    katalog = tmp_path / "models.json"
    katalog.write_text(json.dumps({"anthropic": {"models": {}}}), encoding="utf-8")
    roh = "\n".join([
        "deepseek/deepseek-flash", "deepseek/deepseek-v4-pro",
        "kimi-code-plan-cn/kimi-for-coding",
        "kimi-code-plan-cn/kimi-for-coding-highspeed",
        "kimi-code-plan-cn/k3", "kimi-code-plan-cn/k3-256k",
        "kimi-code-plan-global/kimi-for-coding",
        "kimi-code-plan-global/k3",
    ])
    meldungen = []
    kandidaten = _ECHTE_ALLE_KANDIDATEN(
        runner=lambda: roh, katalog_pfad=str(katalog), melder=meldungen.append)
    # #5536: Claude bleibt ohne Katalog-Namen waehlbar; Konto-Sperren bleiben gleich.
    assert not [k for k in kandidaten if k["cli"] != "claude"]
    assert {k["model"] for k in kandidaten} == {"claude-haiku-5-5", "claude-opus-5-6", "claude-sonnet-5-6"}
    assert any("CLI_KONTO_AUSSCHLUSS" in m and "deepseek/deepseek-v4-pro" in m
               and "kimi-code-plan-cn/k3" in m for m in meldungen)


def test_w10_stufen_kommen_aus_modellkarte():
    import modellkarte

    kategorien = modellkarte.kategorie_quelle()
    erwartet = {
        ("opencode", "opencode-go/deepseek-v4.1-flash"): "DeepSeek V4.1 Flash",
        ("opencode", "opencode/deepseek-v4.1-flash"): "DeepSeek V4.1 Flash",
        ("opencode", "opencode-go/glm-5.3-flash"): "GLM-5.3 Flash",
    }
    for schluessel, basis in erwartet.items():
        assert kategorien[schluessel]["rang"] == 2, schluessel
        assert kategorien[schluessel]["basismodell"] == basis, schluessel
    # #3126 E2-B/E5: Gemini 4 Neon (stark = Rang 1) ersetzt Gemini 3.8 Flash.
    for stufe in ("low", "medium", "high", "xhigh"):
        schluessel = ("agy", "agy/gemini-4-neon-%s" % stufe)
        assert kategorien[schluessel]["rang"] == 1, schluessel
        assert kategorien[schluessel]["basismodell"] == "Gemini 4 Neon", schluessel
    k27 = kategorien[("opencode", "opencode-go/kimi-k2.7-code")]
    assert k27["rang"] == 1
    assert k27["einsatz"] == "bau"
    assert k27["freigabe"] == frozenset()


# --- #1301 PA-2: Katalog und Zugangslisten-Abfragen nutzen das echte Heim ---

def test_katalog_pfad_tilde_geht_ins_echte_heim(monkeypatch, tmp_path):
    import clean_child_env as cce
    monkeypatch.setattr(cce, "echtes_home", lambda: tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path / "wegwerf"))
    erwartet = os.path.join(str(tmp_path), ".cache", "opencode", "models.json")
    assert mr._heim_aufloesen(os.path.join("~", ".cache", "opencode", "models.json")) == erwartet
    assert os.path.normpath(mr._heim_aufloesen("~/.cache/opencode/models.json")) == os.path.normpath(erwartet)  # benutzerpfad-ok: Heim auf tmp_path umgelenkt
    assert mr._heim_aufloesen(str(tmp_path / "x.json")) == str(tmp_path / "x.json")


@pytest.mark.skipif(os.name == "nt", reason="bewusst: HOME-Ersetzung gilt nur unter POSIX, Windows bleibt unveraendert")
def test_zugangsliste_abfrage_bekommt_konto_home(monkeypatch, tmp_path):
    import clean_child_env as cce
    monkeypatch.setattr(cce, "_konto_home", lambda: tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path / "wegwerf"))
    monkeypatch.setattr(mr, "_opencode_bin", lambda: "opencode")
    gesehen = {}

    def _run(argv, **kw):
        gesehen["env"] = kw.get("env")
        return types.SimpleNamespace(returncode=0, stdout=b"a/b\n", stderr=b"")

    monkeypatch.setattr(mr.subprocess, "run", _run)
    mr._lauf_opencode_models()
    assert gesehen["env"]["HOME"] == str(tmp_path)


@pytest.mark.skipif(os.name != "nt", reason="bewusst: Windows-Zusicherung (Umgebung unveraendert)")
def test_zugangsliste_abfrage_windows_env_unveraendert(monkeypatch):
    monkeypatch.setattr(mr, "_opencode_bin", lambda: "opencode")
    gesehen = {}

    def _run(argv, **kw):
        gesehen["env"] = kw.get("env")
        return types.SimpleNamespace(returncode=0, stdout=b"a/b\n", stderr=b"")

    monkeypatch.setattr(mr.subprocess, "run", _run)
    mr._lauf_opencode_models()
    assert gesehen["env"] == dict(os.environ)

# Ticket #3126 E5: die agy-Parametrisierungen von Gemini 3.8 Flash sind entfernt (Gemini 3.8 Flash ausgetragen, Hans 2026-12-04).
