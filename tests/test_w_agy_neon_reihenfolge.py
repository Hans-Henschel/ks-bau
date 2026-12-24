#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Ticket #3126: Beispiel-Tests E2-B Schritt 1, E5 und E3a (vor dem Bau geschrieben).

Beispiel 1 (E5): nach dem Austragen bleiben nur die "belassen"-Treffer von
`gemini-3.8-flash`; `hersteller("agy/gemini-3.8-flash-high")` meldet unbelegt.
Beispiel 2 (E2-B): `agy/gemini-4-neon-xhigh` -> google / gemini-4-neon, in der Familien-Liste.
Beispiel 3 (Reihenfolge): Freigabe `pruefung` fuer Neon nur mit Mess-Datei.
E3a: `_agy_argv` setzt kein `--effort`, wenn der Modellname eine Stufe traegt.
"""
import re
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import cli_adapter  # noqa: E402
import model_registry  # noqa: E402
import modellkarte  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_BELEGE = _ort_wurzeln.REL_BELEGE

_ARCHIV = _ort_wurzeln.ARCHIV_ORDNER

NEON_STUFEN = ("low", "medium", "high", "xhigh")
NEON_ABRUFNAMEN = ["agy/gemini-4-neon-%s" % s for s in NEON_STUFEN]
MESS_DATEI = Path(_ort_wurzeln.papier_basis()) / _REL_BELEGE /"3126_pruefer_messung" / "agy_ergebnis.md"

# Stellen-Tabelle E5 (Bauplan, "belassen"), repo-relativ mit "/". Ein Eintrag mit
# Schluss-"/" ist ein Ordner-Praefix. Diese Testdatei zeigt sich selbst (Suchwort im Text).
BELASSEN = (
    "tests/test_review_bench2.py",
    "scripts/hooks/agy_gate_adapter.py",
    "scripts/worker_newsfeed.py",
    f"scripts/{_ARCHIV}/decision_layer_rueckbau_2916/",
    "tests/fixtures/t5e6_doc_kopien/MEMO_Pruefer-Ausfaelle.md",
    # Etappe 5.1b (#3547): eingefrorener Preis-Abzug des Anbieters (Kopie des Belegs zu #3583), kein Austrag-Ort.
    "tests/fixtures/langfuse_3583/oc_models.json",
    "docs/referenz/REFERENZ_Codex_AutoReview.md",
    "tests/test_w_agy_neon_reihenfolge.py",
)


def _belassen(rel):
    return any(rel == b or (b.endswith("/") and rel.startswith(b)) for b in BELASSEN)


def _treffer_3_8_flash():
    """Wie `grep -rn "gemini-3.8-flash" scripts tests docs/referenz`, ohne .pyc/Zwischenspeicher."""
    treffer = set()
    for wurzel in ("scripts", "tests", "docs/referenz"):
        for pfad in (_REPO / wurzel).rglob("*"):
            if not pfad.is_file() or pfad.suffix == ".pyc" or "__pycache__" in pfad.parts:
                continue
            try:
                text = pfad.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            # #3452: commandcode/google/ ist ein anderer Zugangsweg, nicht der agy-Austrag.
            if re.search(r"(?<!commandcode/google/)gemini-3\.8-flash", text):
                treffer.add(pfad.relative_to(_REPO).as_posix())
    return treffer


# --- Beispiel 1 (E5) ---------------------------------------------------------

def test_e5_nur_belassen_treffer_bleiben():
    uebrig = sorted(t for t in _treffer_3_8_flash() if not _belassen(t))
    assert uebrig == [], "gemini-3.8-flash muss noch ausgetragen werden in: %s" % uebrig


@pytest.mark.parametrize("stufe", ["high", "medium", "low"])
def test_e5_hersteller_3_8_flash_unbelegt(stufe):
    familie, _grund = model_registry.hersteller("agy/gemini-3.8-flash-%s" % stufe)
    assert familie is None


def test_e5_familien_liste_ohne_3_8_flash():
    google = model_registry.FAMILIEN_ALLOWLIST["google"]
    assert "gemini-3.8-flash" not in google
    assert "gemini-3.8-flash-lite" not in google


def test_e5_modellkarte_ohne_3_8_flash():
    assert not [k for k in modellkarte.kategorie_quelle() if "gemini-3.8-flash" in k[1]]


# --- Beispiel 2 (E2-B Schritt 1) ----------------------------------------------

def test_e2b_neon_xhigh_hersteller_und_basisname():
    familie, _quelle = model_registry.hersteller("agy/gemini-4-neon-xhigh")
    assert familie == "google"
    assert model_registry._basisname_fuer_familie("agy/gemini-4-neon-xhigh") == "gemini-4-neon"


@pytest.mark.parametrize("name", NEON_ABRUFNAMEN)
def test_e2b_neon_alle_stufen_google_neon(name):
    assert model_registry.hersteller(name)[0] == "google"
    assert model_registry._basisname_fuer_familie(name) == "gemini-4-neon"


def test_e2b_neon_in_familien_liste():
    assert "gemini-4-neon" in model_registry.FAMILIEN_ALLOWLIST["google"]


# --- Modellkarte: Freigaben und Zaehlung --------------------------------------

def test_modellkarte_neon_mit_bau():
    # E2-B Schritt 3: `bau` nach Bau-Probe 2 und Hans-Wort 2026-12-07.
    karte = modellkarte.kategorie_quelle()
    for name in NEON_ABRUFNAMEN:
        eintrag = karte[("agy", name)]
        assert eintrag["freigabe"] == frozenset({"bau", "pruefung", "recon", "routing"}), name


def test_modellkarte_zaehlzeilen_nach_e2b_e5():
    karte = modellkarte.kategorie_quelle()
    # #5277: die Sollzahl kommt aus der Zaehlzeile der Referenz ("**N Abrufnamen**",
    # Vorbild tests/test_modellkarte.py) statt neu getippt — so stimmen Zaehlstelle,
    # Tabelle B und Leser ueberein (107 seit #5277: +2 claude-Zugaenge 5.6).
    soll = {int(n) for n in re.findall(
        r"\*\*(\d+) Abrufnamen\*\*",
        Path(modellkarte._REFERENZ_PFAD).read_text(encoding="utf-8"))}
    assert soll == {len(karte)}, soll
    assert sum(1 for cli, _m in karte if cli == "agy") == 18


# --- Beispiel 3 (Reihenfolge) -------------------------------------------------

def _reihenfolge_verletzt(freigaben_je_name, mess_datei_da):
    """True, wenn ein Neon-Abrufname `pruefung` hat, aber die agy-Mess-Datei fehlt."""
    hat_pruefung = any("pruefung" in f for n, f in freigaben_je_name.items() if "gemini-4-neon" in n)
    return hat_pruefung and not mess_datei_da


def test_reihenfolge_logik_rot_bei_pruefung_ohne_messung():
    # Beispiel 3 im Kleinen: Freigabe pruefung, keine Mess-Datei -> verletzt.
    assert _reihenfolge_verletzt({"agy/gemini-4-neon-high": frozenset({"pruefung"})}, False)
    assert not _reihenfolge_verletzt({"agy/gemini-4-neon-high": frozenset({"pruefung"})}, True)
    assert not _reihenfolge_verletzt({"agy/gemini-4-neon-high": frozenset({"recon"})}, False)


# --- E3a: kein --effort bei Stufen-Namen ---------------------------------------

@pytest.mark.parametrize("effort", ["low", "high"])
@pytest.mark.parametrize("modell", ["gemini-4-neon-medium", "agy/gemini-4-neon-medium",
                                    "agy/gemini-4-neon-xhigh"])
def test_e3a_stufen_name_ohne_effort(modell, effort):
    argv = cli_adapter._agy_argv("agy", modell, effort=effort, prompt_text="kurz")
    assert "--effort" not in argv
    assert "--model" in argv


@pytest.mark.parametrize("effort", ["low", "medium", "high"])
def test_e3a_ohne_stufen_suffix_bleibt_effort(effort):
    argv = cli_adapter._agy_argv("agy", "agy/gemini-4-neon", effort=effort, prompt_text="kurz")
    i = argv.index("--effort")
    assert argv[i + 1] == effort
