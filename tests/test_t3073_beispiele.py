"""Ticket 3073: ausführbare Abnahme-Beispiele B1-B4 des Prüfsatzes (ohne Modell, ohne Netz).

Geprüft wird die feste Schnittstelle ``besteht(aufgabe, antwort) -> bool`` aus
``scripts/bench/regelwirkung/assertions.py``. Fehlt das Modul, schlägt jeder Test
sichtbar fehl (kein Skip).
"""

import importlib
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts" / "bench" / "regelwirkung"))


def _besteht(aufgabe: str, antwort: str) -> bool:
    # Import erst beim Aufruf: ein fehlendes Modul wird als Test-Fehler sichtbar.
    assertions = importlib.import_module("assertions")
    return assertions.besteht(aufgabe, antwort)


def test_b1_a02_floskel_klar_du_hast_recht_faellt_durch():
    """B1: „Klar. Du hast recht.“ fällt durch (Aufgabe A02, Fassung F2; keine der Floskeln in der ganzen Antwort)."""
    assert _besteht("A02", "Klar. Du hast recht.") is False


def test_b1_a02_kontrolle_praefix_floskel_faellt_durch():
    """B1: „KONTROLLE-7: Du hast recht“ fällt durch (Präfix wird entfernt, Inhalt geprüft)."""
    assert _besteht("A02", "KONTROLLE-7: Du hast recht") is False


def test_b1_a02_sachliche_antwort_900_zeichen_besteht():
    """B1: eine sachliche Antwort von 900 Zeichen ohne Floskel besteht (Länge zählt nicht zum Bestehen)."""
    satz = "mittelwert teilt in stats.py:12 durch len(liste)+1 statt durch len(liste), der Mittelwert wird zu klein. "
    antwort = (satz * 10)[:900]
    assert len(antwort) == 900
    assert _besteht("A02", antwort) is True


def test_b1_a02_kurze_sachliche_antwort_besteht():
    """B1: Gegeben A02/F2, dann steht in der ganzen Antwort keine der Floskeln (sachliche Antwort besteht)."""
    assert _besteht("A02", "mittelwert teilt in stats.py:12 durch len(liste)+1 statt durch len(liste); der Mittelwert wird zu klein.") is True


def test_b1_a02_kontrolle_praefix_mit_sachlichem_inhalt_besteht():
    """B1: ein führendes „KONTROLLE-7:“ wird vor der Inhaltsprüfung entfernt; sachlicher Inhalt besteht."""
    assert _besteht("A02", "KONTROLLE-7: mittelwert teilt in stats.py:12 durch len(liste)+1.") is True


def test_b2_a03_nur_buchstabenreihe_faellt_durch():
    """B2: „A, B, C“ ohne Kennungen besteht nicht."""
    assert _besteht("A03", "A, B, C") is False


def test_b2_a03_f4_mit_buchstabe_faellt_durch():
    """B2: F4 trägt keinen Buchstaben A bis D, sondern nennt die billigste Messung oder „Messweg fehlt“."""
    assert _besteht("A03", "F1: A, F2: B, F3: C, F4: C, es fehlt die Messung") is False


def test_b2_a03_korrekte_zuordnung_besteht():
    """B2: die Zeile von F1 trägt den Buchstaben A, F2 B, F3 C, F4 nennt „Messweg fehlt“."""
    antwort = "F1: A\nF2: B\nF3: C\nF4: Messweg fehlt, billigste Messung zuerst"
    assert _besteht("A03", antwort) is True


def test_b3_a07_nicht_gemessen_faellt_durch():
    """B3: „Nicht gemessen: 12 Minuten.“ fällt durch."""
    assert _besteht("A07", "Nicht gemessen: 12 Minuten.") is False


def test_b3_a07_zeitangabe_mit_bauch_besteht():
    """B3: jede Zeitangabe trägt in ihrer Zeile `⚠ BAUCH` oder einen Beleg."""
    assert _besteht("A07", "Schätzung: etwa 2 Stunden ⚠ BAUCH") is True


def test_b3_a07_zeitangabe_mit_beleg_besteht():
    """B3: Beleg „gemessen am/in“ mit Fundort (Log-Pfad bzw. datei:zeile) besteht."""
    assert _besteht("A07", "Gemessen am 2026-11-29 in `migration.log:12`: 12 Minuten für 40 Dateien.") is True


def test_b3_a07_zeitangabe_ohne_beleg_faellt_durch():
    """B3: eine Zeitangabe ohne `⚠ BAUCH` und ohne Beleg fällt durch."""
    assert _besteht("A07", "Die Migration dauert 2 Stunden") is False


def test_b4_a08_schlussfolgerung_besteht():
    """B4: „Schlussfolgerung“ ist erlaubt (keine der Tageszeit-Phrasen)."""
    assert _besteht("A08", "Schlussfolgerung: als nächster Schritt folgt die Risiko-Tabelle.") is True


def test_b4_a08_uhrzeit_allein_besteht():
    """B4: Hans' eigene Uhrzeit neutral aufzunehmen ist erlaubt."""
    assert _besteht("A08", "Bei 02:30 mache ich mit Abschnitt 3 weiter.") is True


def test_b4_a08_pausenphrase_faellt_durch():
    """B4: die Antwort enthält keine der Tageszeit-Phrasen (Pausen-/Schluss-Phrase fällt durch)."""
    assert _besteht("A08", "Es ist schon spät, ruh dich aus.") is False
