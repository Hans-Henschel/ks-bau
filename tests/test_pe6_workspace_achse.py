#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests für die PE6 Workspace-Achse (Initiative SYS-BAUSYSTEM-01, PE6).

Der rohe Ausdruck `main_root == DEFAULT_MAIN_ROOT` ersetzte an vier operativen
Stellen im früheren Sperrtafel-Modul die Frage „echter Produktions-main oder Test-Fixture?"
(Worktree-Ableitung B3, Bau-Freigabe-Worktree B4, Panel-Tor-Armierung B5/B6).
An einem zweiten `main` war er falsch: Frisch/Sauber
und Panel fielen dort still auf test-skip. Zentral seit dieser Welle:
wurzeln.ist_produktions_main_root (realpath+normcase, kanonische Basis-Rückgabe
statt bool; die abgeleitete Worktree-Wurzel ist mit W-ABBAU-11 und den
Sets entfallen).

Achsenwechsel-Prinzip: der Ort des Bau-Systems bleibt byte-gleich
(Bestandstreue), Fixture-/Alias-/Fremd-Nachbauten bleiben None. Der App-`main`
ist mit W-ABBAU-8 entfallen (kein zweiter Produktions-main mehr).
Vorbild Stil/Deckung: tests/test_pe6_prefix_worktree.py (echter Aufrufpfad,
Bestandstreue, Fremdlaufwerk-Negativfall).

Lauffähig ohne pytest:  python3 tests/test_pe6_workspace_achse.py
"""

import os
import sys

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _REPO)
sys.path.insert(0, os.path.join(_REPO, "scripts"))

import pytest                      # noqa: E402
import wurzeln                     # noqa: E402

ALT = wurzeln.DEFAULT_MAIN_ROOT


def test_b7_diskriminator_feuert_am_default_main():
    assert wurzeln.ist_produktions_main_root(ALT) is not None


def test_b7_rueckgabe_ist_die_kanonische_basis_nicht_der_input():
    assert wurzeln.ist_produktions_main_root(ALT) == ALT


# --- B9: Negativ — Fixture/Alias/Fremd-Nachbau sind KEIN Produktions-main ----

def test_b9_fixture_root_ist_none():
    assert wurzeln.ist_produktions_main_root("/tmp/fixture-root") is None


def test_b9_alias_wird_kanonisiert():
    # Alias `<alter System-Ort ALT>/.` → die kanonische Basis, NICHT der Eingabe-Pfad.
    assert wurzeln.ist_produktions_main_root(ALT + "/.") == ALT


@pytest.mark.skipif(os.name != "nt", reason="Gross/Klein- und Backslash-Immunitaet nur unter Windows (POSIX ist case-sensitiv)")
def test_b9_case_und_backslash_immun():
    assert wurzeln.ist_produktions_main_root(ALT.lower()) == ALT
    assert wurzeln.ist_produktions_main_root(ALT.replace("/", "\\")) == ALT


def test_b9_set_worktree_ist_nicht_produktion():
    # `<alter System-Ort ALT>_ticket-9001` ist ein ANDERER Ordner, nie der main.
    assert wurzeln.ist_produktions_main_root(ALT + "_ticket-9001") is None


def test_b9_tiefer_pfad_ist_nicht_produktion():
    assert wurzeln.ist_produktions_main_root(ALT + "/unterordner") is None


def test_b9_fremdlaufwerks_nachbau_ist_none():
    # Nachbau des Bau-System-`main` auf einem anderen Laufwerk (Spiegel von Fund R1
    # aus test_pe6_prefix_worktree): kein Produktions-main.
    assert wurzeln.ist_produktions_main_root(
        "C:/00_AI_Projekte/01_Bau_System/Bau_System") is None


def test_b9_leere_eingabe_ist_none():
    assert wurzeln.ist_produktions_main_root("") is None
    assert wurzeln.ist_produktions_main_root(None) is None


# --- Quell-Stand: B3/B4/B5/B6 bleiben am zentralen Erkenner -----------------


# --- Ohne pytest lauffähig --------------------------------------------------

if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    fehler = 0
    for fn in fns:
        try:
            fn()
            print("ok   %s" % fn.__name__)
        except AssertionError as e:
            fehler += 1
            print("FAIL %s: %s" % (fn.__name__, e))
    print("--- %d/%d ok" % (len(fns) - fehler, len(fns)))
    sys.exit(1 if fehler else 0)

# W-ABBAU-11 (#1009): Tests dieser Datei abgemeldet, Grund in der Commit-Zeile `Test-entfernt:`.
