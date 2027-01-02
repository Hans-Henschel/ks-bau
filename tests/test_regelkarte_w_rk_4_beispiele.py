#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Beispiel-Tests zu „Nachladen statt Volllesen" (Welle W-RK-4, Initiative SYS-REGELKARTE-01).

Quelle: die zwei Beispiele aus dem Bauplan (`BAUPLAN_SYS-REGELKARTE-01.md`,
Abschnitt W-RK-4); nicht zu aendern. Sie stehen hier woertlich:

1. Gegeben W-RK-4 ist gelandet, wenn man die Pflicht-Lesemenge misst, dann ist sie die Byte-Zahl
   des größten Lage-Wegweisers (plus Wegweiser „gilt immer", falls es ihn gibt) und kleiner als
   54 815 Bytes (Wert wird gemessen und in der Ziel-Abnahme-Zeile genannt).
2. Gegeben eine Sitzung steht vor einem Subagent-Briefing, wenn sie den Wegweiser „Bevor ein
   Subagent gebrieft wird" liest, dann findet sie dort die passenden Regeln und lädt nur deren
   Volltext.

Vor dem Bau rot, nach dem Bau grün. Rot-Grund vor dem Bau: der Kern verlangt noch, `regeln/MEMORY.md`
(59 452 Bytes, ueber dem Ausgangswert) vor dem ersten Subagent-Dispatch „aktiv" zu lesen, nennt weder
`regeln/_wegweiser/gilt-immer.md` noch den Wegweiser-Ordner und nennt keinen Nachlade-Weg fuer den
Volltext. Die Pruefungen am Ist-Bestand der erzeugten Wegweiser (W-RK-3) sind schon gruen; sie
halten nur die Voraussetzung fest.

Was „der Kern verlangt" heisst: der Lesepflicht-Satz steht im Kern-Abschnitt „Gedaechtnis" und ist
die Zeile, die „Subagent-Dispatch" nennt. Seine PFLICHT-KLAUSEL ist der durch Semikolon begrenzte
Teil dieser Zeile, der „Subagent-Dispatch" nennt. Pflicht-Dateien sind die in Backticks genannten
`.md`-Pfade der Pflicht-Klausel; nennt sie den Ordner `regeln/_wegweiser/`, kommt der groesste
Lage-Wegweiser dieses Ordners (ohne `gilt-immer.md`) hinzu. Alles, was in einer Klausel mit
„bei Bedarf" steht, ist keine Pflicht.

Lauffaehig via: diese Datei als expliziten Dateipfad an pytest uebergeben, z. B.
    python -m pytest <Pfad zu dieser Datei> -q
"""
import re
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO / "scripts"))

import regeln_index as ri  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

KERN = _REPO / "AGENTS.md"
BAUPLAN = Path(_ort_wurzeln.papier_basis()) / _ort_wurzeln.ARCHIV_ORDNER / "vorhaben" / "BAUPLAN_SYS-REGELKARTE-01.md"
REGELN = _REPO / "regeln"
WEGWEISER = REGELN / "_wegweiser"

# Grenzwert Beispiel 1. Quelle: Ziel-Karte der Initiative, Zeile „Ausgangswert": 54 815 Bytes
# (`wc -c regeln/MEMORY.md`, 2026-11-05); im Bauplan Abschnitt W-RK-4 Beispiel 1 und Abnahme RK4-1.
# Konsequenz: eine Pflicht-Lesemenge ab diesem Wert ist keine Senkung.
AUSGANGSWERT = 54_815
GILT_IMMER = "gilt-immer.md"
WEGWEISER_ORDNER_TEXT = "regeln/_wegweiser/"

# Beispiel 2: die Lage und ihre Wegweiser-Datei (Lage = Dateiname in `regeln/_wegweiser/`).
LAGE_2 = "Bevor ein Subagent gebrieft wird"
DATEI_2 = "bevor-ein-subagent-gebrieft-wird.md"
# Zeilenform einer Regel im Wegweiser (Quelle: erzeugte Wegweiser, `regeln_index.py erzeugen`):
# `- [Pn] <name> — <description> (`<datei>.md`)`, Pn = P0..P3 (gemessen 2026-11-10: keine Wegweiser-Zeile
# traegt `**[Pn]**`; das Fett-Praefix gilt nur im Verzeichnis `regeln/MEMORY.md`).
REGEL_ZEILE = re.compile(r"^- \[P[0-3]\] .+ \(`(?:[^`/]+/)?([^`/]+\.md)`\)$")


# --------------------------------------------------------------------------- Hilfen

def _lf(s):
    return s.replace("\r\n", "\n")


def _bytes_lf(pfad):
    """Byte-Zahl der Datei mit LF-Zeilenenden (wie `wc -c` auf dem LF-Stand; ein Windows-Checkout
    mit CRLF soll das Ergebnis nicht veraendern)."""
    return len(Path(pfad).read_bytes().replace(b"\r\n", b"\n"))


def _kern_text():
    return _lf(KERN.read_text(encoding="utf-8"))


def _gedaechtnis_abschnitt():
    """Kern-Abschnitt „## Gedächtnis …" bis zur naechsten Ueberschrift der Ebene 2."""
    text = _kern_text()
    start = text.index("\n## Gedächtnis")
    ende = text.find("\n## ", start + 4)
    return text[start:ende if ende != -1 else len(text)]


def _lesepflicht_zeile():
    treffer = [z for z in _gedaechtnis_abschnitt().splitlines() if "Subagent-Dispatch" in z]
    assert len(treffer) == 1, ("Der Kern-Abschnitt „Gedächtnis“ soll genau eine Lesepflicht-Zeile "
                               "mit „Subagent-Dispatch“ tragen, hat %d" % len(treffer))
    return treffer[0]


def _pflicht_klausel():
    klauseln = [k for k in _lesepflicht_zeile().split(";") if "Subagent-Dispatch" in k]
    assert klauseln, "keine Klausel der Lesepflicht-Zeile nennt „Subagent-Dispatch“"
    return klauseln[0]


def _lage_wegweiser():
    """Alle Wegweiser-Dateien ausser `gilt-immer.md`, die Lagen (Dateiname = Lage)."""
    return sorted(p for p in WEGWEISER.glob("*.md") if p.name != GILT_IMMER)


def _pflicht_dateien():
    """Pfade (relativ zum Repo, Schraegstrich), die der Kern vor dem ersten Subagent-Dispatch
    zu lesen verlangt, nach der Auslegung im Kopf dieser Datei."""
    klausel = _pflicht_klausel()
    dateien = []
    if "bei Bedarf" not in klausel:
        dateien += [m for m in re.findall(r"`([^`]+\.md)`", klausel) if (_REPO / m).is_file()]
    if WEGWEISER_ORDNER_TEXT in klausel and _lage_wegweiser():
        groesster = max(_lage_wegweiser(), key=_bytes_lf)
        dateien.append(groesster.relative_to(_REPO).as_posix())
    gesehen = []
    for d in dateien:
        if d not in gesehen:
            gesehen.append(d)
    return gesehen


def _regel_pfad(name):
    """Pfad der Regel-Datei `name` unter `regeln/` (W-RK-5: Lage-Ordner; ohne Archiv-Ordner und `_wegweiser/`)
    oder None."""
    for p in sorted(REGELN.rglob(name)):
        teile = p.relative_to(REGELN).parts
        if p.is_file() and "_archive" not in teile and "_wegweiser" not in teile:
            return p
    return None


def _wegweiser_regel_dateien(pfad):
    ziele = []
    for zeile in _lf(Path(pfad).read_text(encoding="utf-8")).splitlines():
        if zeile.startswith("- "):
            m = REGEL_ZEILE.match(zeile)
            assert m, "Regel-Zeile hat nicht die Wegweiser-Form: %r" % zeile[:120]
            ziele.append(m.group(1))
    return ziele


# --------------------------------------------------------------------------- Beispiel 1

def test_b1_voraussetzung_wegweiser_vorhanden():
    """Beispiel 1, Voraussetzung (schon gruen): der Wegweiser „gilt immer“ und mindestens ein
    Lage-Wegweiser sind erzeugt, und jeder ist kleiner als der Ausgangswert."""
    assert (WEGWEISER / GILT_IMMER).is_file()
    assert _lage_wegweiser(), "keine Lage-Wegweiser in regeln/_wegweiser/"
    for pfad in [WEGWEISER / GILT_IMMER] + _lage_wegweiser():
        assert _bytes_lf(pfad) < AUSGANGSWERT, pfad.name


def test_b1_kern_verlangt_gilt_immer_und_wegweiser_ordner():
    """Beispiel 1: der Kern nennt als Pflicht-Lesen den Wegweiser „gilt immer“ und den Ordner
    der Lage-Wegweiser (Dateiname = Lage)."""
    klausel = _pflicht_klausel()
    assert WEGWEISER_ORDNER_TEXT + GILT_IMMER in klausel, (
        "Die Pflicht-Klausel nennt `%s%s` nicht: %r" % (WEGWEISER_ORDNER_TEXT, GILT_IMMER, klausel))
    assert WEGWEISER_ORDNER_TEXT in klausel.replace(WEGWEISER_ORDNER_TEXT + GILT_IMMER, ""), (
        "Die Pflicht-Klausel nennt den Ordner `%s` der Lage-Wegweiser nicht" % WEGWEISER_ORDNER_TEXT)


def test_b1_kern_nennt_memory_nicht_mehr_als_pflicht():
    """Beispiel 1: `regeln/MEMORY.md` steht nicht mehr als Pflicht-Lesen („aktiv“) im Kern; wo
    der Kern sie nennt, steht sie in einer Klausel „bei Bedarf“."""
    zeile = _lesepflicht_zeile()
    assert "regeln/MEMORY.md` in der Orient-/Planungsphase aktiv" not in zeile
    for klausel in zeile.split(";"):
        if "regeln/MEMORY.md" in klausel:
            assert "bei Bedarf" in klausel, (
                "`regeln/MEMORY.md` steht ohne „bei Bedarf“ im Kern: %r" % klausel)
    assert "regeln/MEMORY.md" not in _pflicht_dateien()


def test_b1_pflicht_lesemenge_unter_ausgangswert():
    """Beispiel 1: die Pflicht-Lesemenge (alle Dateien, die der Kern vor dem ersten Subagent-
    Dispatch zu lesen verlangt) ist kleiner als 54 815 Bytes. Der gemessene Wert steht in der
    Assert-Meldung (Wert fuer die Ziel-Abnahme-Zeile, Nachweis RK4-1)."""
    dateien = _pflicht_dateien()
    assert dateien, "der Kern verlangt keine lesbare Pflicht-Datei"
    menge = sum(_bytes_lf(_REPO / d) for d in dateien)
    assert menge < AUSGANGSWERT, (
        "Pflicht-Lesemenge %d Bytes (%s) ist nicht kleiner als der Ausgangswert %d"
        % (menge, ", ".join(dateien), AUSGANGSWERT))


def test_b1_pflicht_lesemenge_ist_groesster_wegweiser_plus_gilt_immer():
    """Beispiel 1: die Menge ist genau „größter Lage-Wegweiser plus gilt immer“."""
    groesster = max(_lage_wegweiser(), key=_bytes_lf)
    soll = {(WEGWEISER / GILT_IMMER).relative_to(_REPO).as_posix(),
            groesster.relative_to(_REPO).as_posix()}
    assert set(_pflicht_dateien()) == soll


# --------------------------------------------------------------------------- Beispiel 2

def test_b2_wegweiser_der_lage_existiert():
    """Beispiel 2, Voraussetzung (schon gruen): die Lage „Bevor ein Subagent gebrieft wird“ hat
    ihren Wegweiser; die erste nicht leere Zeile ist `# <Lage>`."""
    pfad = WEGWEISER / DATEI_2
    assert pfad.is_file()
    erste = next(z for z in _lf(pfad.read_text(encoding="utf-8")).splitlines() if z.strip())
    assert erste.strip() == "# " + LAGE_2


def test_b2_jede_regel_zeile_zeigt_auf_vorhandene_datei():
    """Beispiel 2 („findet dort die passenden Regeln“, schon gruen): jede Regel-Zeile hat die
    Wegweiser-Form und zeigt auf eine vorhandene Datei in `regeln/`."""
    ziele = _wegweiser_regel_dateien(WEGWEISER / DATEI_2)
    assert ziele, "der Wegweiser nennt keine Regel"
    assert len(set(ziele)) == len(ziele), "eine Regel steht doppelt im Wegweiser"
    for name in ziele:
        assert _regel_pfad(name), "Wegweiser nennt fehlende Datei unter regeln/: %s" % name


def test_b2_wegweiser_deckt_sich_mit_nachschlagen_nach_lage():
    """Beispiel 2: die Regeln im Wegweiser sind genau die, die das Nachschlagen nach dieser Lage
    (`regeln_index.py lookup`, Tabelle `situationen`) liefert."""
    daten = ri._lade_tabelle()
    eintraege = [e for e in daten["situationen"] if e.get("situation") == LAGE_2]
    assert len(eintraege) == 1, "Tabelle kennt die Lage %r nicht genau einmal" % LAGE_2
    assert set(eintraege[0]["ziele"]) == set(_wegweiser_regel_dateien(WEGWEISER / DATEI_2))


def test_b2_wegweiser_ist_kleiner_als_die_volltexte():
    """Beispiel 2 („lädt nur deren Volltext“, schon gruen): der Wegweiser ist kuerzer als die
    Volltexte seiner Regeln zusammen; wer nur ihn liest, liest weniger als alle Volltexte."""
    ziele = _wegweiser_regel_dateien(WEGWEISER / DATEI_2)
    volltexte = sum(_bytes_lf(_regel_pfad(n)) for n in ziele)
    assert _bytes_lf(WEGWEISER / DATEI_2) < volltexte


def test_b2_kern_nennt_den_nachlade_weg_fuer_den_volltext():
    """Beispiel 2: der Kern sagt, dass der Volltext einer Regel erst bei Bedarf geholt wird, und
    nennt den Weg (`scripts/regeln_index.py lookup`)."""
    zeile = _lesepflicht_zeile()
    assert "Volltext" in zeile, "Kern-Lesepflicht nennt den Volltext einer Regel nicht"
    volltext_klausel = next(k for k in zeile.split(";") if "Volltext" in k)
    assert "bei Bedarf" in volltext_klausel, volltext_klausel
    assert "scripts/regeln_index.py lookup" in zeile
