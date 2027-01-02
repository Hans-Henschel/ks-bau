"""E1d (#4834): Rollenwerte `manager`/`planer`/`ticket` innen, alte Werte nur an den Einlese-Grenzen.

Nur das Blatt-Modul `scripts/sitzung_rolle.py` und die zwei Auftrags-Leser; Schalter, Wechsel-Datei, Draht und
Hook stehen in den Testdateien ihrer Skripte. Alles unter tmp_path, kein Prozess, keine Wartezeit.
"""
import re
from pathlib import Path

import pytest

import nachzug
import sitzung_rolle as sr
import ticket_sitzung

ROOT = Path(__file__).resolve().parents[1]

# E1e: Alt-Wert entfernt, Gegentest T2: alte Anfaenge sind keine Rollen.
ANFAENGE = [("Manager:", "manager"), ("Chef:", None), ("Planer:", "planer"), ("Mini:", None),
            ("Ticket-Sitzung:", "ticket")]


@pytest.mark.parametrize("wert, erwartet", [
    ("manager", "manager"), ("planer", "planer"), ("ticket", "ticket"),
    (None, None),
])
def test_t1_rolle_normalisieren_alt_und_neu(wert, erwartet):
    """E1e: Alt-Wert entfernt, Gegentest T1 unten; neue Werte und None unveraendert."""
    assert sr.rolle_normalisieren(wert) == erwartet


@pytest.mark.parametrize("wert", ["chef", "mini", "ja", "", "Mini", "Planer", "xyz"])
def test_t1_unbekannte_rolle_ist_laut(wert):
    """E1e: Alt-Wert entfernt, Gegentest T1. Schaltergrenze: test_orca_ticket T4/T5."""
    with pytest.raises(ValueError) as exc:
        sr.rolle_normalisieren(wert)
    assert "manager, planer, ticket" in str(exc.value)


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


def test_e1e_t3_keine_rollen_alias_oder_draht_tabelle():
    """E1e: Alt-Wert entfernt, Gegentest T3 statt altem Draht-Test. Modell-Aliase sind ausgenommen."""
    for datei in ("scripts/sitzung_rolle.py", "scripts/orca_ticket.py", ".pi/extensions/ks_sitzung.js"):
        text = (ROOT / datei).read_text(encoding="utf-8")
        assert not any(wort in text for wort in ("_DRAHT", "rolle_draht", "ROLLE_ALIAS")), datei
        assert not re.search(r'''['"](?:chef|mini)['"]''', text), datei
        if datei == "scripts/sitzung_rolle.py":
            assert not re.search(r"\bALIASE\b", text)


@pytest.mark.parametrize("ende", ["\n", "\r\n"])
@pytest.mark.parametrize("anfang, erwartet", [
    ("Mini:", ("Mini:", "Planer:")), ("Chef:", ("Chef:", "Manager:")),
    ("Manager:", None), ("Planer:", None), ("Ticket-Sitzung:", None), ("Unbekannt:", None),
])
def test_e1e_t17_waechter_ist_kein_alias(tmp_path, ende, anfang, erwartet):
    """T17: erkennt nur die erste Rollen-Zeile, CRLF und LF; alte Anfaenge bleiben rollenlos."""
    text = ende.join(["# Auftrag", "## Rolle", anfang + " Test", ""])
    assert sr.rolle_veraltet_aus_auftragstext(text) == erwartet
    assert sr.rolle_veraltet_aus_auftragstext("## Ziel" + ende + anfang) is None
    assert sr.rolle_veraltet_aus_auftragstext("## Rolle\nPlaner: x\nMini: x") is None
    if erwartet:
        assert sr.rolle_aus_auftragstext(text) is None
        pfad = tmp_path / "mit Leerzeichen" / "Auftrag.md"
        zeile = sr.veraltet_zeile(*erwartet, pfad)
        assert "Rollen-Zeile veraltet: ‚%s‘ → ‚%s‘" % erwartet in zeile
        assert "sed -b -i '/^## Rolle\\r\\?$/{n;s/^%s/%s/}'" % erwartet in zeile
        assert str(pfad) in zeile
