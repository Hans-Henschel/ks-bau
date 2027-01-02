#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SYS-SCHLANK-01 E4.1 — der Weg-Schalter `alt|schlank` wirkt.

Gemessen wird an der Einhaengestelle Brief-Vorflug 0e-IQ
(brief_preflight.check_ideen_quittung) und am Lese-Helfer
`brief_preflight._lies_weg_sicher`.
(Die Claim-Stelle — welle_claim.run_claim und das fruehere Anmelde-Skript — entfiel mit
W-ABBAU-4D, #1004; die Stellen 3-5 im alten Abschluss mit W-ABBAU-4A.)

Fuer jede Stelle gilt: auf `schlank` wird sichtbar uebersprungen (eine Zeile
mit der Quelle, kein Subprozess, kein Write), auf `alt` laeuft alles wie
heute. Fehlt der Schalter oder ist er kaputt, gilt `alt` (fail-safe).

Alle Zustands-Writes bleiben in tmp_path (KS_TAFEL_ROOT = tmp_path).
"""
import pytest

from scripts import brief_preflight as bp
from scripts import set_schalter as ss
from scripts import wurzeln

SET_ID = "ticket-9001"


_PATCHES = []


@pytest.fixture
def ort(tmp_path, monkeypatch):
    """Leerer Zustands-Ort (kein selbstlauf.json -> Weg 'alt')."""
    monkeypatch.setenv("KS_TAFEL_ROOT", str(tmp_path))
    yield str(tmp_path)
    while _PATCHES:
        _PATCHES.pop().undo()


def _weg(ort, stellung="schlank"):
    """Seit SYS-SCHLANK-01 L7 gibt es keinen Set-Schalter mehr: der Weg kommt aus dem
    Arbeitsordner. Um die Wirkung einer 'schlank'-Lesung zu pruefen, ersetzt dieser Helfer
    `set_schalter.lies_weg` durch eine feste Lesung (Naht fuer die Einhaengestellen; die
    echte Ordner-Ableitung pruefen test_set_schalter.py und test_schlank_l7_beispiele.py)."""
    def _fest(set_id, root=None, cwd=None, heute=None):
        return {"set": set_id, "stellung": stellung, "quelle": "set",
                "bis": None, "gesetzt": None, "abgelaufen": False}
    mp = pytest.MonkeyPatch()
    mp.setattr(ss, "lies_weg", _fest)
    import importlib
    try:      # die Leser importieren es auch als Top-Level-Modul (scripts/ steht im sys.path)
        mp.setattr(importlib.import_module("set_schalter"), "lies_weg", _fest)
    except ImportError:
        pass
    _PATCHES.append(mp)
    return ort


# ===========================================================================
# 2) Brief-Vorflug 0e-IQ — PROT-Quittung
# ===========================================================================
def _iq(ort):
    # utils_mod=None beweist: auf 'schlank' wird der Lock gar nicht gelesen.
    return bp.check_ideen_quittung("W-E41", SET_ID, None, ort, None, None, "")


def test_0e_schlank_ueberspringt_mit_quelle(ort, monkeypatch):
    _weg(ort)
    def verboten(*a, **k):
        pytest.fail("#18 darf den Weg nicht erneut lesen")
    monkeypatch.setattr(bp, "_lies_weg_sicher", verboten)
    rc_, msg = _iq(ort)
    assert rc_ == 0
    assert msg == "[Schritt 0e] IDEEN-Quittung entfällt, keine Sperrtafel."


def test_0e_alt_bleibt_bei_der_bisherigen_meldung(ort, monkeypatch):
    def verboten(*a, **k):
        pytest.fail("#18 darf den Weg nicht erneut lesen")
    monkeypatch.setattr(bp, "_lies_weg_sicher", verboten)
    rc_, msg = _iq(ort)          # W-ABBAU-3 (E6): keine Sperrtafel -> "entfällt"
    assert rc_ == 0 and "entfällt, keine Sperrtafel" in msg
    assert "[schlank]" not in msg


# ===========================================================================
# Fail-safe-Vertrag des Einen Lese-Wegs
# ===========================================================================

def test_helper_nutzt_lies_weg_und_kennt_nur_zwei_stellungen(ort):
    _weg(ort)
    e = bp._lies_weg_sicher(SET_ID, ort)
    assert set(e) == {"set", "stellung", "quelle", "bis", "gesetzt", "abgelaufen"}
    assert e["stellung"] == "schlank" and e["quelle"] == "set"
    assert ss.lies_weg(SET_ID, root=ort) == e


def test_claim_set_kennung_aus_cwd_abgeleitet(ort, monkeypatch):
    # Ohne Set-Kennung leitet der Helfer aus dem Arbeitsordner ab; ein
    # Ticket-Ordner unter dem Worktree-Dach gilt als schlank. (Seit W-ABBAU-4D
    # am Lese-Helfer von brief_preflight; der Claim-Helfer ist geloescht.)
    monkeypatch.setenv("KS_TAFEL_ROOT", ort)
    e = bp._lies_weg_sicher(None, ort,
                            cwd=wurzeln.DEFAULT_MAIN_ROOT + ".worktrees/42")
    assert e["stellung"] == "schlank" and e["quelle"] == "Ticket-Ordner"


# ===========================================================================
# Audit A2 — Ticket-Ordner OHNE uebergebenes cwd gelten als 'schlank'
# ===========================================================================
#
# `lies_weg` erkennt einen Wegwerf-Ticket-Ordner (<Arbeitsordner-Dach>/<nr>)
# nur ueber ein TATSAECHLICH uebergebenes cwd. Die vier Helfer leiteten die
# Set-Kennung schon aus `cwd or os.getcwd()` ab, reichten an `lies_weg` aber
# cwd=None weiter — im echten Ticket-Ordner griff der Skip nicht. Der alte
# Test oben (test_claim_set_kennung_aus_cwd_abgeleitet) verdeckte die Luecke,
# weil er cwd AUSDRUECKLICH uebergab; diese Tests laufen ohne.

def _ticket_ort(monkeypatch, ort):
    monkeypatch.setenv("KS_TAFEL_ROOT", ort)
    ticket = wurzeln.DEFAULT_MAIN_ROOT + ".worktrees/42"
    monkeypatch.setattr("os.getcwd", lambda: ticket)
    return ticket


def test_alle_vier_helfer_lesen_ticket_ordner_ohne_cwd_argument(ort, monkeypatch):
    _ticket_ort(monkeypatch, ort)
    for helfer in (bp._lies_weg_sicher,):  # welle_claim und das fruehere Anmelde-Skript fielen mit W-ABBAU-4D
        e = helfer(None, ort)          # KEIN cwd-Argument — genau die Luecke
        assert e["stellung"] == "schlank", helfer.__module__ + "." + helfer.__name__
        assert e["quelle"] == "Ticket-Ordner", helfer.__module__ + "." + helfer.__name__
        assert e["set"] is None, helfer.__module__ + "." + helfer.__name__


def test_helfer_mit_set_id_und_ticket_cwd_bleibt_beim_set_eintrag(ort, monkeypatch):
    # Eine explizite Kennung aendert den erkannten Ticket-Arbeitsort nicht.
    _ticket_ort(monkeypatch, ort)
    e = bp._lies_weg_sicher(SET_ID, ort)          # kein cwd-Argument
    assert e["stellung"] == "schlank" and e["quelle"] == "Ticket-Ordner"
    assert e["set"] == SET_ID


def test_0e_ohne_cwd_skippt_sichtbar_im_ticket_ordner(ort, monkeypatch):
    _ticket_ort(monkeypatch, ort)
    rc_, msg = bp.check_ideen_quittung("W-E41", None, None, ort, None, None, "")
    assert rc_ == 0
    assert msg == "[Schritt 0e] IDEEN-Quittung entfällt, keine Sperrtafel."
