#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests fuer scripts/abnahme_router_matrix.py — Randfall 'alle N/A' (E1).

Nagelt den Blocker fest, den ein Pruefer nach dem Bau von SYS-BUILD-ENVELOPE-01
fand: die Bilanz-Funktion summary() rechnet N/A-Zellen korrekt aus dem Soll
heraus, lieferte aber Exit 0 (gruen), wenn ALLE Zellen N/A sind — 0/0 bestanden
soll kein Erfolg sein (Falsch-Gruen-Klasse SYS-TOR-FAILCLOSED-01).

Deckt:
  (1) alle Zellen N/A     => Rueckgabe 1 (NICHT 0)  — der Blocker
  (2) alle Zellen PASS    => Rueckgabe 0             — Gegenprobe (Normalfall)
  (3) PASS + N/A gemischt => Rueckgabe 0             — N/A bleibt erlaubt

Lauffaehig ohne pytest:  python tests/test_abnahme_matrix_na.py
"""
import contextlib
import io
import os
import sys

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _REPO)
sys.path.insert(0, os.path.join(_REPO, "scripts"))

import abnahme_router_matrix as arm  # noqa: E402


def _row(verdikt, grund=""):
    """Eine Matrix-Zelle (verkuerzt auf die von summary() gelesenen Felder)."""
    return {"verdikt": verdikt, "grund": grund, "router": "Test",
            "frage": "bau", "versuche": 1}


def _summary(rows, erwartet):
    """Ruft summary() auf und schluckt die stdout-Tabelle."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        return arm.summary(rows, erwartet)


# --------------------------------------------------------------------------- #
def test_alle_na_ist_nicht_gruen():
    """(1) Blocker: alle Zellen N/A => ziehbar == 0 => KEIN Exit 0."""
    rows = [_row("N/A", "CLI nicht schreibfaehig (Exit 6)") for _ in range(3)]
    rc = _summary(rows, erwartet=len(rows))
    assert rc != 0, "Alle N/A darf nicht gruen sein (0/0 bestanden ist kein Erfolg)"


def test_alle_pass_ist_gruen():
    """(2) Gegenprobe: alle Zellen PASS => Exit 0 (Normalfall unveraendert)."""
    rows = [_row("PASS") for _ in range(3)]
    rc = _summary(rows, erwartet=len(rows))
    assert rc == 0, "Alle PASS muss gruen bleiben"


def test_pass_und_na_gemischt_ist_gruen():
    """(3) N/A bleibt erlaubt: PASS + N/A, alle ziehbaren bestanden => Exit 0."""
    rows = [_row("PASS"), _row("PASS"),
            _row("N/A", "nicht anwendbar")]
    rc = _summary(rows, erwartet=len(rows))
    assert rc == 0, "PASS + N/A (alle ziehbaren bestanden) muss gruen bleiben"


if __name__ == "__main__":
    # Lauffaehig ohne pytest.
    test_alle_na_ist_nicht_gruen()
    test_alle_pass_ist_gruen()
    test_pass_und_na_gemischt_ist_gruen()
    print("OK - 3 Tests gruen")
