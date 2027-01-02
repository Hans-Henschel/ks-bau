# -*- coding: utf-8 -*-
"""Test-Schreiber für Welle SYS-SICHTBARKEIT-01 W2 (#1620) — Beispiel-Tests.

 Dieser Test ist NICHT vom Bauer geschrieben (Unabhängigkeit): er prüft die
 drei wörtlichen Beispiel-Sätze aus dem Bauplan
 `BAUPLAN_SYS-SICHTBARKEIT-01.md`
 (Block „Beispiele zur Abnahme", Prüfziffer f1bc420d2a97) unabhängig nach —
 gegen die erweiterte Weg-Suche-Pflichtfrage in `scripts/gegencheck.py`
 (PROMPT_PLAN_PFLICHTFRAGEN, Frage 2).

 Geprüft wird die öffentliche Schnittstelle: `prompt_mit_format(roh, pruef_art)`,
 die Blöcke `PROMPT_PLAN_PFLICHTFRAGEN` und `PROMPT_AUDIT_EINWAND_BLOCK`.
 Jede Beispiel-Lage wird im Test selbst unter `tmp_path` hergestellt.
"""
from __future__ import annotations

from pathlib import Path

import pytest
import sys

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import gegencheck as gc  # noqa: E402

PLAN_KOPF = "Beantworte alle vier Fragen ausdruecklich:"


# ---------------------------------------------------------------- Lagen ----
def _lage_ausschluss_ohne_messlage(tmp_path: Path) -> Path:
    """Beispiel 1: Plan streicht einen Weg mit „kein Schaden belegt“,
    obwohl die Messlage fehlt."""
    plan = tmp_path / "plan_streicht_weg.md"
    plan.write_text(
        "# Plan W2\n\n"
        "## Weg-Pruefung\n"
        "Weg Auto-Anbindung: kein Schaden belegt -> ausgeschieden.\n"
        "Messlage: (nicht angegeben)\n",
        encoding="utf-8",
    )
    return plan


def _lage_ungemessen_verworfen(tmp_path: Path) -> Path:
    """Beispiel 2 (Lage): Plan weist „ungemessen“ aus und verwirft den Weg
    allein deshalb — OHNE Untersuchung und OHNE offen benanntes „Messweg
    fehlt“ in der Lage."""
    plan = tmp_path / "plan_ungemessen.md"
    plan.write_text(
        "# Plan W2\n\n"
        "## Weg-Pruefung\n"
        "Weg Opt-in: ungemessen -> verworfen.\n"
        "Untersuchung: (nicht durchgefuehrt)\n",
        encoding="utf-8",
    )
    return plan


def _prueftext_aus_plan(plan: Path) -> str:
    return gc.prompt_mit_format(plan.read_text(encoding="utf-8"), "plan")


# ------------------------------------------------------------- Beispiel 1 ----
def test_beispiel1_ausschlussfrage_haelt_grund_messlage_messschritt(tmp_path):
    """Beispiel 1 (wörtlich aus dem Bauplan):
    **Gegeben** ein Plan streicht einen Weg mit „kein Schaden belegt“,
    obwohl die Messlage fehlt, **wenn** der Prüfauftrag erzeugt wird,
    **dann** erhalten beide Prüfer und jeder bestehende Rückfall die
    ausdrückliche Frage nach Grund, Messlage und Messschritt der
    Ausschlüsse vor und in der Planung. (Z1.)"""
    plan = _lage_ausschluss_ohne_messlage(tmp_path)
    text = _prueftext_aus_plan(plan)
    block = text.split("## Pflichtfragen an jeden Plan-Pruefer", 1)[1]
    fragen = [zeile for zeile in block.splitlines()
              if zeile[:1].isdigit() and zeile[1:3] == ". "]
    assert len(fragen) >= 1, fragen
    assert "Beantworte alle vier Fragen ausdruecklich:" in text
    # Frage-2-Teil zwischen Frage-1-Kopf und Frage-3-Kopf
    frage2 = block.split("2. ", 1)[1].split("3. ", 1)[0]
    for wort in ("Ausschluesse", "Messlage", "Messschritt", "Grund"):
        assert wort in frage2, ("Beispiel 1 fehlt", wort)
    for wort in ("Ausschluesse", "Messlage", "Messschritt"):
        assert wort in text, wort


# ------------------------------------------------------------- Beispiel 2 ----
def test_beispiel2_ausschluss_behauptung_mit_fundstelle_beanstandet(tmp_path):
    """Beispiel 2 (wörtlich aus dem Bauplan):
    **Gegeben** ein Plan weist „ungemessen“ aus und verwirft den Weg allein
    deshalb ohne Untersuchung oder „Messweg fehlt“, **wenn** ein Prüfer das
    beanstandet, **dann** benennt er die falsche Ausschlussbehauptung mit
    Fundstelle; dieser konkret begründete Einwand wird wie andere
    Plan-Einwände behandelt. (Z1, Z2, Z3.)"""
    plan = _lage_ungemessen_verworfen(tmp_path)
    text = _prueftext_aus_plan(plan)
    block = text.split("## Pflichtfragen an jeden Plan-Pruefer", 1)[1]
    frage2 = block.split("2. ", 1)[1].split("3. ", 1)[0]
    for wort in ("Fundstelle", "Ausschlussbehauptung",
                 "konkret begruendeten Einwand"):
        assert wort in frage2, ("Beispiel 2 fehlt", wort)
    # Einwand-Bindung wie jeder andere Plan-Einwand: der Block selbst traegt
    # im Wortlaut kein parsbares Urteil — die Einwände binden über den
    # Format-Block (EINWAND-Zeilen), den jeder Prüf-Text angehängt bekommt.
    assert gc.extract_verdict(text)[0] is None


# ------------------------------------------------------------- Beispiel 3 ----
@pytest.mark.parametrize("art", ["audit", "treue", "smoke"])
def test_beispiel3_keine_planfrage_bei_nicht_plan(art):
    """Beispiel 3 (wörtlich aus dem Bauplan):
    **Gegeben** ein Audit- oder Treue-Auftrag statt eines Plan-Auftrags,
    **wenn** der Motor den Prüftext erzeugt, **dann** wird ihm keine neue
    Plan-Pflichtfrage untergeschoben; die jeweiligen Aufgaben und
    Exit-Verträge bleiben unverändert. (Begrenzung Z1.)
    Hier belegt der Test die Begrenzung mit audit/treue/smoke."""
    text = gc.prompt_mit_format("# Auftrag\n\nPruefe X.\n", art)
    for wort in ("Ausschluesse", "Messlage", "Ausschlussbehauptung",
                 PLAN_KOPF, "Pflichtfragen an jeden Plan-Pruefer"):
        assert wort not in text, (art, wort)


def test_beispiel3_audit_block_bleibt_enthalten():
    """Beispiel 3 Fortsetzung: der Audit-Block (PROMPT_AUDIT_EINWAND_BLOCK)
    bleibt im Audit-Prüftext enthalten und unverändert."""
    roh = "# Auftrag\n\nPruefe X.\n"
    voll = gc.prompt_mit_format(roh, "audit")
    assert gc.PROMPT_AUDIT_EINWAND_BLOCK in voll
    assert gc.extract_verdict(gc.PROMPT_AUDIT_EINWAND_BLOCK)[0] is None
