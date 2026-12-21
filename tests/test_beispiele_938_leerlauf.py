# -*- coding: utf-8 -*-
"""Test-Schreiber fuer Ticket #938 (W-D1-LEERLAUF) — Beispiel-Tests.

Dieser Test ist NICHT vom Bauer geschrieben (Unabhaengigkeit): er prueft die
sechs wortgetreuen Beispiel-Saetze aus dem Bauplan
`BAUPLAN_SYS-PRUEFER-ROBUST-01.md` (Archiv)
(Abschnitt „Beispiele zur Abnahme" der Karte W-D1-LEERLAUF) gegen die
oeffentliche Schnittstelle `gegencheck._ist_ersetzbar` und
`gegencheck.ist_wechsel_fall`. Die Befunde werden im Test selbst hergestellt.

Vor dem Bau sind die Ersatz-Beispiele (1, 2) rot; die Nicht-Wechsel-Beispiele
(3-6) beschreiben Verhalten, das schon heute gilt und nach dem Bau gelten muss.
"""
from __future__ import annotations

import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import gegencheck as gc  # noqa: E402

_RECHTE = ("permission requested: external_directory (C:\\x\\*); "
           "auto-rejecting")


def _befund(**kw):
    """Befund eines sauber gelaufenen Prueferlaufs ohne Ausgabe."""
    f = {"cli": "opencode", "model": "m", "adapter_exit": 0, "returncode": 0,
         "verdict": None, "blockers": [], "note": "", "raw_output": "",
         "stderr_tail": "", "model_error": "", "abbruch_grund": None,
         "abbruch_beleg": "", "adapter_status": "ok", "run_status": "empty"}
    f.update(kw)
    return f


def test_leerlauf_bei_adapter_exit_1():
    ja, achse, grund = gc._ist_ersetzbar(_befund(adapter_exit=1))
    assert ja is True
    assert achse == "leerlauf"
    assert grund.startswith("Leerlauf")
    assert gc.ist_wechsel_fall(_befund(adapter_exit=1)) == (False, "")


def test_run_error_exit_1_kein_leerlauf():
    assert gc._ist_ersetzbar(_befund(adapter_exit=1, run_status="run_error")) == (False, "", "")


def test_beispiel_1_leerlauf_wird_ersetzt_ohne_konto_sperre():
    """Gegeben ein Befund mit adapter_exit 0, returncode 0, run_status
    "empty", raw_output "" und stderr_tail "", wenn _ist_ersetzbar ihn
    beurteilt, dann ist es ein Leerlauf auf der Achse "leerlauf" mit
    Grund "Leerlauf ...", das Konto wird nicht gesperrt und ein
    Ersatz-Pruefer aus einer anderen Familie rueckt nach."""
    f = _befund()
    ja, achse, grund = gc._ist_ersetzbar(f)
    assert ja is True
    assert achse == "leerlauf"
    assert grund.startswith("Leerlauf")
    # Konto-Achse unberuehrt: kein Kontingent-Beleg, keine Konto-Sperre.
    assert gc.ist_wechsel_fall(f) == (False, "")
    assert gc.ist_anbieter_absage(f) == (False, "")


def test_beispiel_2_nur_leerraum_zaehlt_als_leer():
    """Gegeben der gleiche Befund wie in Beispiel 1, aber mit raw_output
    "   \\n", wenn _ist_ersetzbar ihn beurteilt, dann ist es ebenfalls ein
    Leerlauf (Leerraum zaehlt als leer)."""
    f = _befund(raw_output="   \n")
    ja, achse, grund = gc._ist_ersetzbar(f)
    assert ja is True
    assert achse == "leerlauf"
    assert grund.startswith("Leerlauf")


def test_beispiel_3_befund_mit_text_ist_kein_leerlauf():
    """Gegeben ein Befund mit returncode 0, run_status "ok" und raw_output
    mit "VERDIKT: GO" (oder ein Text ohne Verdikt), wenn _ist_ersetzbar ihn
    beurteilt, dann ist es kein Leerlauf und es gibt keinen Ersatz."""
    mit_urteil = _befund(run_status="ok", raw_output="Alles gut.\nVERDIKT: GO\n",
                         verdict="GO")
    ohne_verdikt = _befund(run_status="ok", raw_output="Ich habe gelesen.")
    assert gc._ist_ersetzbar(mit_urteil) == (False, "", "")
    assert gc._ist_ersetzbar(ohne_verdikt) == (False, "", "")


def test_beispiel_4_geheimnis_riegel_bleibt_terminal():
    """Gegeben ein Befund wie in Beispiel 1, aber mit adapter_exit 3
    (Geheimnis-Riegel), wenn _ist_ersetzbar ihn beurteilt, dann gibt es
    keinen Wechsel und Exit 3 bleibt terminal."""
    f = _befund(adapter_exit=3)
    assert gc._ist_ersetzbar(f) == (False, "", "")
    assert gc.ist_wechsel_fall(f) == (False, "")


def test_beispiel_5_rechte_fall_ist_kein_wechsel():
    """Gegeben ein Befund wie in Beispiel 1, aber mit einem stderr_tail,
    der "permission requested: external_directory (...); auto-rejecting"
    enthaelt, wenn _ist_ersetzbar ihn beurteilt, dann gibt es keinen
    Wechsel (Rechte-Fall, Komponente P)."""
    f = _befund(stderr_tail=_RECHTE)
    assert gc._ist_ersetzbar(f) == (False, "", "")
    assert gc.ist_wechsel_fall(f) == (False, "")


def test_beispiel_6_rc_ungleich_null_bleibt_wie_bisher():
    """Gegeben ein Befund mit adapter_exit 1, returncode 1 und
    raw_output "" ohne Limit-Muster, wenn _ist_ersetzbar ihn beurteilt,
    dann gibt es keinen Wechsel wie bisher (rc ungleich 0 ist nicht
    Gegenstand)."""
    f = _befund(adapter_exit=1, returncode=1, run_status="run_error")
    assert gc._ist_ersetzbar(f) == (False, "", "")
