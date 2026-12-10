# -*- coding: utf-8 -*-
"""Tests fuer scripts/welle_bilanz.py — Geruest-Erzeuger der Hans-Welle-Bilanz.

Deckt die Abnahme-Punkte D2 ab: Set-Blindheit (a), None != 0, Test-Nachweis
ausgeschrieben, sauberer Fall exit==0 / A-Regel-Bruch exit==2, vier Feldnamen
in Reihenfolge. Kein Netz, kein CLI.
"""
import os
import re
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import welle_bilanz as wb  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV = _ort_wurzeln.ARCHIV_ORDNER


def _basis_zustand(**overrides):
    z = {
        "welle_id": "W-DIRIGENT-D2",
        "set_id": "ticket-9001",
        "klasse": 2,
        "base_sha": "aaaaaaa",
        "head_sha": "bbbbbbb",
        "dateien": ["scripts/welle_bilanz.py", "tests/test_welle_bilanz.py"],
        "zeilen_delta": (120, 30),
        "commits": 3,
        "geschlossen": [{"id": "SYS-ABSCHLUSS-DIRIGENT-01"}],
        "verschiebungen": [{"quelle": "a.md", "ziel": f"{_ARCHIV}/a.md"}],
        "schon_archiviert": [],
        "test_nachweis": {"returncode": 0},
        "claimed_substance": "Bilanz-Erzeuger als eigenes Modul.",
        "commit_subjects": ["D2: welle_bilanz.py gebaut", "D2: Test ergänzt"],
    }
    z.update(overrides)
    return z


def _feldnamen(text):
    """Extrahiert die Feld-Kopf-Namen in Reihenfolge des Textes."""
    return re.findall(r"^- \*\*(.+?):\*\*", text, flags=re.MULTILINE)


# --- (1) Set-Blindheits-Gegenprobe (Abnahme a) ------------------------------

def test_set_blindheit_identischer_kopf_und_feldnamen():
    erster = wb.erzeuge_bilanz(_basis_zustand(set_id="ticket-9001"))
    zweiter = wb.erzeuge_bilanz(_basis_zustand(set_id="ticket-9002"))

    # Blockkopf identisch.
    assert erster["text"].splitlines()[0] == zweiter["text"].splitlines()[0]
    assert erster["text"].splitlines()[0] == wb.BLOCKKOPF

    # Feldnamen identisch und in derselben Reihenfolge.
    assert _feldnamen(erster["text"]) == _feldnamen(zweiter["text"])
    assert _feldnamen(erster["text"]) == wb.FELDER

    # Beide sauber.
    assert erster["exit"] == 0
    assert zweiter["exit"] == 0


def test_keine_set_verzweigung_im_quelltext():
    """Set-Blindheit hart: keine set-abhaengige Verzweigung im Kontrollfluss."""
    quelle = os.path.join(os.path.dirname(__file__), "..", "scripts",
                          "welle_bilanz.py")
    with open(quelle, encoding="utf-8") as fh:
        code = fh.read()
    assert 'startswith("set-' + 'r' not in code
    assert "startswith('set-" + "r" not in code


# --- (2) None-Werte -> nicht_belegt, NIE als "0" ----------------------------

def test_none_werte_landen_in_nicht_belegt_nicht_als_null():
    erg = wb.erzeuge_bilanz(_basis_zustand(
        zeilen_delta=None, commits=None, dateien=None))

    verbund = " ".join(erg["nicht_belegt"])
    assert "Zeilen-Delta" in verbund
    assert "Commit-Anzahl" in verbund
    assert "Datei-Liste" in verbund

    # Nie als 0 gerendert.
    assert "+0 / -0" not in erg["text"]
    assert "0 Commits" not in erg["text"]

    # Im Rohstoff bleiben die Zahlen None, nicht 0.
    assert erg["rohstoff"]["zahlen"]["zeilen_delta"] is None
    assert erg["rohstoff"]["zahlen"]["commits"] is None
    assert erg["rohstoff"]["zahlen"]["dateien_anzahl"] is None


def test_leere_ticketliste_ist_aussage_nicht_luecke():
    erg = wb.erzeuge_bilanz(_basis_zustand(geschlossen=[]))
    verbund = " ".join(erg["nicht_belegt"])
    assert "schließt kein Ticket" in verbund


def test_archiv_quellen_einzeln_geprueft_verschiebungen_none():
    # Defekt 1: verschiebungen None, schon_archiviert [] -> die fehlende
    # Angabe darf NICHT still hinter der leeren Liste verschwinden.
    erg = wb.erzeuge_bilanz(_basis_zustand(
        verschiebungen=None, schon_archiviert=[]))
    verbund = " ".join(erg["nicht_belegt"])
    assert "Archiv-Zug (Verschiebungen): nicht belegt" in verbund
    # Die belegte leere Liste erzeugt KEINE zweite Luecke.
    assert "Archiv-Zug (schon archiviert)" not in verbund


def test_archiv_quellen_einzeln_geprueft_schon_archiviert_none():
    erg = wb.erzeuge_bilanz(_basis_zustand(
        verschiebungen=[], schon_archiviert=None))
    verbund = " ".join(erg["nicht_belegt"])
    assert "Archiv-Zug (schon archiviert): nicht belegt" in verbund
    assert "Archiv-Zug (Verschiebungen)" not in verbund


# --- (3) Test-Nachweis None -> "nicht belegt" im Text -----------------------

def test_test_nachweis_none_wird_ausgeschrieben():
    erg = wb.erzeuge_bilanz(_basis_zustand(test_nachweis=None))
    assert "Test-Nachweis: nicht belegt" in erg["text"]


# --- (4) sauberer Fall exit==0 / A-Regel-Bruch exit==2 ----------------------

def test_sauberer_fall_exit_null():
    erg = wb.erzeuge_bilanz(_basis_zustand())
    assert erg["exit"] == 0
    assert erg["grund"] is None
    assert erg["meldungen"] == []


def test_code_pfad_in_prosa_feld_bricht_exit_zwei():
    bad = (
        wb.BLOCKKOPF + "\n\n"
        "- **Was wurde gebaut:** [ROUTER: siehe renoabschluss.py:684 für Details]\n"
        "- **Warum:** [ROUTER: eine Wurzel.]\n"
    )
    exit_code, meldungen = wb.pruefe_bilanz_block(bad, klasse=2)
    assert exit_code == 2
    assert any(m.startswith("A2") for m in meldungen)


def test_ziffrige_welle_id_kein_kopfzeilen_fehlalarm():
    # Defekt 2: eine saubere Bilanz mit ziffriger welle_id darf NICHT als
    # Commit-Hash (A3) auf der Maschinen-Kopfzeile anschlagen.
    erg = wb.erzeuge_bilanz(_basis_zustand(welle_id="1234567"))
    assert erg["exit"] == 0
    assert erg["meldungen"] == []


def test_code_spur_nur_im_was_feld_gescoped():
    # Dieselbe Code-Spur: im „Warum"-Feld erlaubt (Was-only-Scope), im
    # „Was wurde gebaut"-Feld verboten.
    im_warum = (
        wb.BLOCKKOPF + "\n\n"
        "- **Was wurde gebaut:** [ROUTER: sauber, ohne Spur.]\n"
        "- **Warum:** [ROUTER: siehe pfad.py:12 als Wurzel]\n"
    )
    exit_warum, _ = wb.pruefe_bilanz_block(im_warum, klasse=2)
    assert exit_warum == 0

    im_was = (
        wb.BLOCKKOPF + "\n\n"
        "- **Was wurde gebaut:** [ROUTER: siehe pfad.py:12 im Detail]\n"
        "- **Warum:** [ROUTER: eine Wurzel.]\n"
    )
    exit_was, meld_was = wb.pruefe_bilanz_block(im_was, klasse=2)
    assert exit_was == 2
    assert any(m.startswith("A2") for m in meld_was)


def test_snake_case_variablenname_im_was_feld_bricht_exit_zwei():
    # A2-Erweiterung: reiner snake_case-Bezeichner ist ein Variablenname und
    # im „Was"-Feld verboten (feedback:62-64).
    bad = (
        wb.BLOCKKOPF + "\n\n"
        "- **Was wurde gebaut:** [ROUTER: die variable_name steuert jetzt alles]\n"
    )
    exit_code, meldungen = wb.pruefe_bilanz_block(bad, klasse=2)
    assert exit_code == 2
    assert any(m.startswith("A2") for m in meldungen)


def test_camelcase_bezeichner_im_was_feld_bricht_exit_zwei():
    # Runde-2 Punkt A: CamelCase-Klassen-/Funktionsnamen im „Was"-Feld -> Exit 2.
    for bez in ("BilanzErzeuger", "erzeugeBilanz"):
        bad = (
            wb.BLOCKKOPF + "\n\n"
            f"- **Was wurde gebaut:** [ROUTER: {bez} macht jetzt die Arbeit]\n"
        )
        exit_code, meldungen = wb.pruefe_bilanz_block(bad, klasse=2)
        assert exit_code == 2, bez
        assert any(m.startswith("A2") for m in meldungen), bez


def test_code_pfad_ohne_zeilennummer_im_was_feld_bricht_exit_zwei():
    # Runde-2 Punkt A: Datei-Pfad OHNE :Zeile -> Exit 2.
    bad = (
        wb.BLOCKKOPF + "\n\n"
        "- **Was wurde gebaut:** [ROUTER: siehe scripts/bilanz.py für Details]\n"
    )
    exit_code, meldungen = wb.pruefe_bilanz_block(bad, klasse=2)
    assert exit_code == 2
    assert any(m.startswith("A2") for m in meldungen)


def test_floskel_greift_trotz_beleg_praefix():
    # Runde-2 Punkt B: A6 ist block-weit und wird vom Beleg-Skip NICHT
    # stummgeschaltet.
    text = (
        wb.BLOCKKOPF + "\n\n"
        "- **Was wurde gebaut:** [ROUTER: sauber.]\n"
        "  [BELEG] du hast recht\n"
    )
    exit_code, meldungen = wb.pruefe_bilanz_block(text, klasse=2)
    assert exit_code == 2
    assert any(m.startswith("A6") for m in meldungen)


def test_echter_ausgang_kein_falsch_positiv_durch_neue_muster():
    # Gegenprobe: der reale Erzeuger-Ausgang bleibt trotz erweiterter A2-Muster
    # und block-weiter A6 sauber (Exit 0).
    erg = wb.erzeuge_bilanz(_basis_zustand())
    ex, meld = wb.pruefe_bilanz_block(erg["text"], klasse=2)
    assert ex == 0, meld
    assert erg["exit"] == 0


def test_klasse0_formel_bei_klasse_eins_verboten():
    text = (
        wb.BLOCKKOPF + "\n\n"
        "- **Was ändert sich für Dich:** nichts wesentliches an der Mechanik.\n"
    )
    # Klasse 1: Wendung verboten -> exit 2 (A7).
    exit1, meld1 = wb.pruefe_bilanz_block(text, klasse=1)
    assert exit1 == 2
    assert any(m.startswith("A7") for m in meld1)
    # Klasse 0: erlaubt -> A7 feuert nicht.
    exit0, meld0 = wb.pruefe_bilanz_block(text, klasse=0)
    assert not any(m.startswith("A7") for m in meld0)


# --- (5) alle vier Feldnamen in Reihenfolge ---------------------------------

def test_vier_feldnamen_in_reihenfolge():
    erg = wb.erzeuge_bilanz(_basis_zustand())
    assert _feldnamen(erg["text"]) == [
        "Was wurde gebaut",
        "Warum",
        "Was ändert sich für Dich",
        "Was jetzt bei Dir liegt",
    ]


# --- Rohstoff bleibt getrennt vom text (D2.2b) ------------------------------

def test_claimed_substance_nur_im_rohstoff_nicht_im_text():
    z = _basis_zustand(
        claimed_substance="Verbatim-Zitat mit _unterstrich und pfad.py:1")
    erg = wb.erzeuge_bilanz(z)
    assert erg["rohstoff"]["claimed_substance"] == \
        "Verbatim-Zitat mit _unterstrich und pfad.py:1"
    assert "Verbatim-Zitat" not in erg["text"]
    # Trotz Code-Spuren im Rohstoff bleibt der eigene Ausgang sauber.
    assert erg["exit"] == 0


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
