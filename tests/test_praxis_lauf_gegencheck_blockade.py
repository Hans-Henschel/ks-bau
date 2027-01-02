"""#4802: Einordnung wie exit_verdict und 500 Zeichen mit note-Vorrang.

V1-Abweichung: echte Kindprozesse pruefen den stdout/Exit-Vertrag wie #3839.
Naechste Tests: test_lauf_fehler_grund_mit_fehlzeile_und_kontingent_gegenprobe
(nur adapter_exit != 0) und test_auszug_und_fehlzeile_sind_begrenzt_und_einzeilig
(nur NO-GO ohne note) in test_praxis_lauf_gegencheck_grund.py.
Grenze: keine echten PRUEFBLOCKADE-Rohtexte; JSON-Felder nach gegencheck._judge.
"""
import json
import re
import sys

import pytest

from scripts import praxis_lauf as pl

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echter Kindprozess belegt stdout-Bericht und Exit zusammen.",
    zustaendig="#4802")


def _lauf(verdict, note, raw, *, returncode=0, blockade=False):
    finding = {"cli": "pi", "model": "probe", "adapter_exit": 0,
               "returncode": returncode, "verdict": verdict, "note": note,
               "raw_output": raw, "blockers": [],
               "pruefblockade": ["PRUEFBLOCKADE: Kontext fehlt"] if blockade else []}
    label = "LAUF-FEHLER" if returncode else "UNPARSBAR"
    bericht = json.dumps({"exit_verdict": label, "findings": [finding]}, indent=2)
    code = (f"import sys\nsys.stdout.write({bericht + chr(10)!r})\n"
            f"sys.stdout.flush()\nraise SystemExit({1 if returncode else 4})\n")
    kommentare, befunde = [], []
    ergebnis = pl.praxis_lauf(
        4802, [pl.Schritt("gegencheck", [sys.executable, "-c", code])],
        commit="a" * 40, art="code", heute="2026-12-18",
        kommentar_fn=lambda *a: kommentare.append(a),
        befund_fn=lambda *a: befunde.append(a))
    assert not ergebnis.gruen and not ergebnis.nicht_pruefbar
    assert kommentare == befunde == [(4802, ergebnis.protokoll)]
    return ergebnis.protokoll


def test_pruefblockade_ist_unparsbar_mit_note_text():
    # Plan B3-E1 Schritt 2: endet dort als UNPARSBAR, so auch hier.
    note = "Prüfer-Ausfall (PRUEFBLOCKADE): Kontext fehlt"
    text = _lauf(None, note, "Nicht pruefbar.", blockade=True)
    assert "pi/probe UNPARSBAR · erste Fehlzeile: " + note in text
    assert "  | pi/probe UNPARSBAR: " + note + " · Rohtext-Ende: Nicht pruefbar." in text


def test_returncode_ungleich_null_ist_lauf_fehler():
    # Plan B3-E1 Schritt 2: LAUF-FEHLER deckt auch den inneren returncode ab.
    note = "Modell-Prozess rc=3 -> GO nicht vertrauenswuerdig"
    text = _lauf("GO", note, "VERDIKT: GO", returncode=3)
    assert "pi/probe LAUF-FEHLER · erste Fehlzeile: " + note in text
    assert "  | pi/probe LAUF-FEHLER: " + note in text
    assert "  | pi/probe GO:" not in text


def test_auszug_je_pruefer_hoechstens_500_mit_note_vorrang():
    # Plan B3-E1 Schritt 2: Gesamtgrenze je Pruefer 500 Zeichen Text.
    for laenge in (300, 700):
        note = "n" * laenge
        text = _lauf(None, note, "x" * 2000)
        zeile = next(z for z in text.splitlines() if z.startswith("  | pi/probe UNPARSBAR: "))
        auszug = zeile.removeprefix("  | pi/probe UNPARSBAR: ")
        inhalt = re.sub(r" ?\(gekürzt, \d+ Zeichen\)$", "", auszug)
        assert len(inhalt) <= 500
        if laenge < 500:
            assert inhalt.startswith(note + " · Rohtext-Ende: ")
            assert inhalt.endswith("x" * (500 - laenge - len(" · Rohtext-Ende: ")))
        else:
            assert inhalt == "n" * 500
            assert "x" not in auszug and "Rohtext-Ende" not in auszug
