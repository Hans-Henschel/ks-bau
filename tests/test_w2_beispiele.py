"""Beispiel-Tests der Welle W2 (Ticket #3189), geschrieben vor dem Bau (Entwurf der Abnahme-Beispiele).

Beispiel 1: Gegeben ein Bau ist fertig, wenn der Mini benachrichtigt wird, dann erhaelt er das Ergebnis mit dem
            Verweis auf den dauerhaften Beleg statt einer zweiten Langfassung.
Beispiel 2: Gegeben eine Frage an Hans ist beantwortet, wenn danach ein anderer Kommentar erscheint, dann wird die
            alte Frage nicht wieder offen und eine andere offene Frage nicht verdeckt.

Schnittstellen laut Plan: E2 `nachzug._meldung_teile()` (FERTIG-Koerper = Ergebnis, Belege), E3
`wartet_marke.offene_gruende(body, kommentare)` -> Liste von (kennung|None, fundort, inhalt) und
`wartet_marke.wartet_zeile()`. Nur Unit-Ebene, kein Netz, kein gh, kein Orca.
Vor dem Bau rot (Funktion fehlt oder altes Verhalten); die Importe sind so, dass die Datei sammelbar bleibt.
"""
import sys
from pathlib import Path

import pytest

SKRIPTE = Path(__file__).resolve().parents[1] / "scripts"
if str(SKRIPTE) not in sys.path:
    sys.path.insert(0, str(SKRIPTE))
import nachzug  # noqa: E402
import wartet_marke as wm  # noqa: E402

PR_LINK = "https://github.com/Hans-Henschel/kalter-stern/pull/3175"
EINLEITUNG = "Einleitungsabsatz-Langfassung " + "wortreiche Erklaerung des Baus " * 20


def _offene_gruende():
    fn = getattr(wm, "offene_gruende", None)
    if fn is None:
        pytest.fail("wartet_marke.offene_gruende(body, kommentare) fehlt (E3, Lesevertrag Wartet auf Hans)")
    return fn


def _k(*texte):
    return [{"body": t} for t in texte]


# --- Beispiel 1: Meldung an den Mini traegt den Beleg-Verweis, nicht die Langfassung ------------------------

@pytest.fixture
def ticket_nr(monkeypatch):
    monkeypatch.setattr(nachzug, "_ticket_nr", lambda ordner, cwd: "3189")


def _fertig_bericht(belege):
    return ("FERTIG: " + EINLEITUNG + "\nErgebnis: gebaut und geprueft\nBefunde: keine\nBelege: " + belege)


def test_beispiel1_fertig_koerper_traegt_beleg_link_nicht_die_langfassung(ticket_nr):
    text = _fertig_bericht(PR_LINK)
    assert len(text.split("\nErgebnis:")[0]) > nachzug.MELDUNG_ZEICHEN      # Voraussetzung: langer Einleitungsabsatz
    betreff, koerper = nachzug._meldung_teile("ordner", "cwd", "FERTIG", text)
    assert betreff.startswith("FERTIG ticket-3189")
    assert PR_LINK in koerper                                               # Verweis vollstaendig, Zeile Belege:
    assert "Belege:" in koerper
    assert "Einleitungsabsatz-Langfassung" not in koerper                   # keine zweite Langfassung


def test_beispiel1_fertig_koerper_traegt_auch_das_ergebnis(ticket_nr):
    _, koerper = nachzug._meldung_teile("ordner", "cwd", "FERTIG", _fertig_bericht(PR_LINK))
    assert "Ergebnis: gebaut und geprueft" in koerper


# --- Beispiel 2: Erledigung bleibt erledigt, andere offene Frage wird nicht verdeckt --------------------------

def test_beispiel2a_erledigte_frage_bleibt_nach_fremdem_kommentar_erledigt():
    kommentare = _k(
        "## Stand\nWartet auf Hans: [frage-a] Soll X gebaut werden?",
        "## Stand\nWartet auf Hans: Nichts\nErledigt: frage-a",
        "Danke, sieht gut aus.",                                            # fremder Kommentar ohne Wartet-Zeile
    )
    assert _offene_gruende()("", kommentare) == []
    zustand, _fundort, inhalt = wm.wartet_zeile("", kommentare)
    assert zustand == wm.NICHTS and inhalt == "Nichts"                      # Rueckgabeform bei erledigtem Stand


def test_beispiel2b_andere_offene_frage_wird_nicht_verdeckt():
    kommentare = _k(
        "## Stand\nWartet auf Hans: [frage-a] Soll X gebaut werden?",
        "## Stand\nWartet auf Hans: [frage-b] Soll Y gebaut werden?",
        "## Stand\nWartet auf Hans: Nichts\nErledigt: frage-a",              # erledigt genau frage-a, nie frage-b
        "Noch ein Hinweis ohne Wartet-Zeile.",                              # fremder Kommentar danach
    )
    gruende = _offene_gruende()("", kommentare)
    assert [g[0] for g in gruende] == ["frage-b"]
    assert "Soll Y gebaut werden?" in gruende[0][2]
    zustand, _fundort, inhalt = wm.wartet_zeile("", kommentare)
    assert zustand == wm.OFFEN and "Soll Y gebaut werden?" in inhalt


def test_beispiel2c_offene_frage_bleibt_nach_fremdem_kommentar_offen():
    kommentare = _k(
        "## Stand\nWartet auf Hans: [frage-b] Soll Y gebaut werden?",
        "Ein fremder Kommentar.",
    )
    assert [g[0] for g in _offene_gruende()("", kommentare)] == ["frage-b"]
    assert wm.wartet_zeile("", kommentare)[0] == wm.OFFEN
