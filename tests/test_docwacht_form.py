"""Abnahmetests SYS-DOCWACHT-01 (W1 Single-Source + skelett · W3 Anmelde-Tor).

Was geschützt wird:
  * W1 — die EINE Single-Source `gate_vorflug.DOC_FORM_PUNKTE` /
    `DOC_FORM_PFLICHT_MARKER` ist typ-getrennt (Bauplan 8 / Konzept 6) und die
    `skelett`-Ausgabe trägt die typ-richtigen Regel-Zeiger (Konzept OHNE
    Hans-Übersicht-/Wellen-Tabellen-Zeiger).
  * W3 — `_doc_form_tor` des frueheren Anmelde-Skripts blockt bei form-kaputtem Bauplan, lässt einen
    sauberen durch, `--override` lässt mit Grund durch, ein Konzept OHNE
    Hans-Übersicht wird NICHT beanstandet, ein Bauplan OHNE Vision-Anker blockt.

HAERTE-Grenze: nur Form/Existenz, nie Inhalt.
"""
import importlib
import os
import sys

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SCRIPTS = os.path.join(_ROOT, "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

gate_vorflug = importlib.import_module("gate_vorflug")


# ---------------------------------------------------------------------------
# W1 — Single-Source typ-getrennt (8 / 6) + Pflicht-Marker typ-abhängig
# ---------------------------------------------------------------------------

def test_single_source_punktezahl():
    # SYS-ZIELFADEN-01 W1: +Ziel-Karte (beide) +Zuordnung Kernziel (nur Bauplan).
    assert len(gate_vorflug.DOC_FORM_PUNKTE["bauplan"]) == 10
    assert len(gate_vorflug.DOC_FORM_PUNKTE["konzept"]) == 7


def test_konzept_traegt_keine_hans_uebersicht_pflicht():
    # Konzept-Punkte enthalten kein hans_uebersicht/wellen_tabelle-Kürzel.
    kuerzel = {k for k, _t, _z in gate_vorflug.DOC_FORM_PUNKTE["konzept"]}
    assert "hans_uebersicht" not in kuerzel
    assert "wellen_tabelle" not in kuerzel
    # Und das W3-Tor verlangt im Konzept nur den Vision-Anker.
    marker = dict((n, m) for n, m in
                  ((x[0], x[1]) for x in gate_vorflug.DOC_FORM_PFLICHT_MARKER["konzept"]))
    assert set(marker) == {"Vision-Anker"}


def test_bauplan_pflicht_marker_beide():
    # Rückbau (Reha E2b, Weg A): Hans-Übersicht UND Vision-Anker sind am Bauplan
    # wieder Pflicht.
    namen = {n for n, _m in gate_vorflug.DOC_FORM_PFLICHT_MARKER["bauplan"]}
    assert namen == {"Hans-Übersicht", "Vision-Anker"}


# ---------------------------------------------------------------------------
# W1 — doc_form_pflicht_defekte (die pure Prüf-Funktion, die W3 nutzt)
# ---------------------------------------------------------------------------

_BAUPLAN_OK = "## Hans-Übersicht\n\n## Vision-Anker\n"
_BAUPLAN_VORLAGENFORM = "## Schicht 1 — Hans-Übersicht\n\n## Vision-Anker\n"
_KONZEPT_OK = "## Vision-Anker\n\n## Problem\n"
# SYS-ZIELFADEN-01 W1: die Tor-Fixtures liegen in tmp (nicht auf main) → neue
# Docs → Ziel-Karte (+ Zuordnung im Bauplan) Pflicht. Für die W3-Tor-Fälle hier,
# die Hans-Übersicht/Vision-Anker prüfen, hängen sie den Ziel-Faden an.
_ZF_BAUPLAN = ("\n## Ziel-Karte\n| **Versuchsobjekt** | keins |\n"
               "\n## Zuordnung Kernziel → Welle\n")
_ZF_KONZEPT = "\n## Ziel-Karte\n| **Versuchsobjekt** | keins |\n"


def test_bauplan_ohne_hans_uebersicht_defekt():
    # Rückbau (Reha E2b): fehlende Hans-Übersicht ist wieder ein Defekt.
    assert gate_vorflug.doc_form_pflicht_defekte("bauplan", "## Vision-Anker\n") == ["Hans-Übersicht"]


def test_bauplan_ohne_vision_anker_defekt():
    assert gate_vorflug.doc_form_pflicht_defekte("bauplan", "## Hans-Übersicht\n") \
        == ["Vision-Anker"]


def test_bauplan_sauber_keine_defekte():
    assert gate_vorflug.doc_form_pflicht_defekte("bauplan", _BAUPLAN_OK) == []
    # Vorlagen-Form `## Schicht 1 — Hans-Übersicht` gilt ebenso (wie check_d).
    assert gate_vorflug.doc_form_pflicht_defekte("bauplan", _BAUPLAN_VORLAGENFORM) == []


def test_konzept_ohne_hans_uebersicht_ist_ok():
    # Ein Konzept ohne Hans-Übersicht ist typ-korrekt — darf NIE feuern.
    assert gate_vorflug.doc_form_pflicht_defekte("konzept", _KONZEPT_OK) == []


def test_konzept_ohne_vision_anker_defekt():
    assert gate_vorflug.doc_form_pflicht_defekte("konzept", "## Problem\n") \
        == ["Vision-Anker"]


def test_unbekannter_typ_keine_defekte():
    assert gate_vorflug.doc_form_pflicht_defekte("referenz", "irgendwas") == []
    assert gate_vorflug.doc_form_pflicht_defekte(None, "irgendwas") == []


def test_marker_nur_in_codefence_zaehlt_nicht():
    # Marker ausschließlich in einem ```-Beispielblock → gilt als fehlend.
    text = "```\n## Hans-Übersicht\n## Vision-Anker\n```\n"
    assert set(gate_vorflug.doc_form_pflicht_defekte("bauplan", text)) == {"Hans-Übersicht", "Vision-Anker"}


# ---------------------------------------------------------------------------
# W1 — skelett-Ausgabe trägt die typ-richtigen Zeiger
# ---------------------------------------------------------------------------

def test_skelett_bauplan_traegt_acht_zeiger(tmp_path):
    ziel = tmp_path / "BAUPLAN_TEST.md"
    rc, _msg = gate_vorflug.write_skelett("bauplan", str(ziel), _ROOT)
    assert rc == 0
    text = ziel.read_text(encoding="utf-8")
    assert "FORM-CHECKLISTE" not in text
    for feld in ("Als Nächstes", "Bei Dir", "Zuletzt geändert", "Ziel-Abnahme"):
        assert f"**{feld}:**" in text
    # Reale Struktur-Marker bleiben (die Prüfer 5d/5g des Bau-Systems greifen weiter).
    assert "\n## Hans-Übersicht" in text
    assert "\n## Vision-Anker" in text
    # Rückbau (Reha E2b): Kopf-Zeile mit `**Ticket:**` und beide Pflicht-Marker ok.
    assert "**Ticket:**" in text
    assert gate_vorflug.doc_form_pflicht_defekte("bauplan", text) == []


def test_skelett_konzept_wird_abgelehnt(tmp_path):
    # Ersetzt test_skelett_konzept_ohne_hans_uebersicht_zeiger (abgemeldet per Commit-Zeile Test-entfernt).
    # W4 E1: ein neues Konzept entsteht nicht mehr (Exit 2, keine Datei). Der alte Zweck
    # (7-Punkte-Konzept-Gerüst ohne Hans-Übersicht) war konzept-spezifisch; Bestands-
    # Konzepte prüft doc_form_pflicht_defekte("konzept", …) weiter in den Tests oben.
    ziel = tmp_path / "KONZEPT_TEST.md"
    rc, _msg = gate_vorflug.write_skelett("konzept", str(ziel), _ROOT)
    assert rc == 2
    assert not ziel.exists()


# W3 — `_doc_form_tor` des frueheren Anmelde-Skripts entfiel mit W-ABBAU-4D (#1004).


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
