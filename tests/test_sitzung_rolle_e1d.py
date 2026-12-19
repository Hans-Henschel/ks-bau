"""E1d (#4834): Rollenwerte `manager`/`planer`/`ticket` innen, alte Werte nur an den Einlese-Grenzen.

Nur das Blatt-Modul `scripts/sitzung_rolle.py` und die zwei Auftrags-Leser; Schalter, Wechsel-Datei, Draht und
Hook stehen in den Testdateien ihrer Skripte. Alles unter tmp_path, kein Prozess, keine Wartezeit.
"""
import argparse
from pathlib import Path

import pytest

import nachzug
import sitzung_rolle as sr
import ticket_sitzung

ROOT = Path(__file__).resolve().parents[1]

ANFAENGE = [("Manager:", "manager"), ("Chef:", "manager"), ("Planer:", "planer"), ("Mini:", "planer"),
            ("Ticket-Sitzung:", "ticket")]


@pytest.mark.parametrize("wert, erwartet", [
    ("chef", "manager"), ("mini", "planer"),
    ("manager", "manager"), ("planer", "planer"), ("ticket", "ticket"),
    (None, None),
])
def test_t1_rolle_normalisieren_alt_und_neu(wert, erwartet):
    """Faengt: vertauschte oder fehlende Alias-Zeile (chef<->mini), None wird nicht zur Rolle."""
    assert sr.rolle_normalisieren(wert) == erwartet


@pytest.mark.parametrize("wert", ["ja", "", "Mini", "Planer", "xyz"])
def test_t1_unbekannte_rolle_ist_laut(wert):
    """Faengt: stilles Durchlassen eines Unbekannten (auch Gross-/Kleinschreibung); der Schalter meldet laut."""
    with pytest.raises(ValueError):
        sr.rolle_normalisieren(wert)
    with pytest.raises(argparse.ArgumentTypeError) as exc:
        sr.rolle_normalisieren_schalter(wert)
    assert "manager" in str(exc.value) and "planer" in str(exc.value) and "ticket" in str(exc.value)


@pytest.mark.parametrize("anfang, erwartet", ANFAENGE)
def test_t2_auftragstext_alle_fuenf_anfaenge(anfang, erwartet):
    """Faengt: ein Anfang fehlt in der einen Tabelle; ohne Anfang oder ohne Abschnitt kommt None (nie raten)."""
    assert sr.rolle_aus_auftragstext("# Auftrag\n\n## Rolle\n%s Du fuehrst ...\n" % anfang) == erwartet
    assert sr.rolle_aus_auftragstext("## Rolle\r\n%s x\r\n" % anfang) == erwartet
    assert sr.rolle_aus_auftragstext("## Rolle\nUnbekannt: x\n") is None
    assert sr.rolle_aus_auftragstext("## Ziel\n%s x\n" % anfang) is None


@pytest.mark.parametrize("anfang, erwartet", ANFAENGE)
def test_t2_beide_leser_liefern_denselben_wert(tmp_path, anfang, erwartet):
    """Faengt: Drift zwischen `nachzug._rolle` und `ticket_sitzung._rolle_lesen`, Rueckfall in eine zweite Tabelle."""
    (tmp_path / ".git").mkdir()
    (tmp_path / "Auftrag.md").write_text("## Rolle\n%s Test\n" % anfang, encoding="utf-8")
    assert nachzug._rolle(str(tmp_path)) == erwartet
    assert ticket_sitzung._rolle_lesen(tmp_path) == erwartet


def test_t2_kein_anfang_gibt_none(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / "Auftrag.md").write_text("# Auftrag\n\n## Ziel\nx\n", encoding="utf-8")
    assert nachzug._rolle(str(tmp_path)) is None
    assert ticket_sitzung._rolle_lesen(tmp_path) is None


def test_t3_nur_eine_anfang_tabelle():
    """Waechter (Mechanik statt Disziplin): die Anfang-Tabelle steht in genau einer Datei von scripts/.
    Gezaehlt wird als Text (wie `git grep -c '(\"Chef:\"' -- scripts`), damit auch eine neue, noch nicht
    versionierte Datei zaehlt."""
    treffer = [p.relative_to(ROOT).as_posix() for p in sorted((ROOT / "scripts").rglob("*.py"))
               if '("Chef:"' in p.read_text(encoding="utf-8", errors="ignore")]
    assert treffer == ["scripts/sitzung_rolle.py"]


def test_t10_rolle_draht_alt_und_neu():
    """Die EINE Rueck-Uebersetzung fuer den Draht zu einem anderen Rechner: nimmt alt und neu."""
    assert sr.rolle_draht("manager") == "chef" and sr.rolle_draht("chef") == "chef"
    assert sr.rolle_draht("planer") == "mini" and sr.rolle_draht("mini") == "mini"
    assert sr.rolle_draht("ticket") == "ticket"
    assert sr.rolle_draht(None) is None
    with pytest.raises(ValueError):
        sr.rolle_draht("xyz")
