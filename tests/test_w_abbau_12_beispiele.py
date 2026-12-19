"""W-ABBAU-12: unabhängiger Beispiel-Entwurf vor Abnahme und Produktivbau.

Keine Altbeispiele verändert; keine xfail-Maske. Alle Aufrufe im Prozess.
Git wird nur an seiner Prozessgrenze ersetzt, nicht die Wegentscheidung.
"""
import inspect
import os
import sys
from datetime import date
from types import SimpleNamespace

import pytest

from scripts import brief_preflight as brief
from scripts import schlank_messung as messung
from scripts import set_schalter as schalter


@pytest.fixture
def orte(tmp_path, monkeypatch):
    dach = tmp_path / "haupt.worktrees"
    ticket = dach / "1572"
    ungueltig = dach / "nichtnumerisch"
    fremd = tmp_path / "fremd"
    for ort in (ticket, ungueltig, fremd):
        ort.mkdir(parents=True)
    monkeypatch.setattr(schalter, "TICKET_DACH", dach.as_posix().lower() + "/")
    monkeypatch.setitem(sys.modules, "set_schalter", schalter)
    # Externe Git-Prozessgrenze: kein echter Kindprozess, keine Umgebungsabhängigkeit.
    monkeypatch.setattr(schalter.subprocess, "run", lambda *a, **k: SimpleNamespace(
        returncode=128, stdout="", stderr="not a git repository"))
    monkeypatch.chdir(fremd)
    return ticket, ungueltig, fremd


@pytest.mark.parametrize("index", [1, 2])
@pytest.mark.parametrize("kennung", [None, "ticket-9001"])
def test_b1_unbekannter_ort_wirft_auch_mit_kennung(orte, index, kennung):
    with pytest.raises(ValueError, match="keine Ticketnummer im Arbeitsordner"):
        schalter.lies_weg(kennung, cwd=str(orte[index]))


@pytest.mark.parametrize("mit_set", [False, True])
def test_b1_cli_fehler_ist_klar_und_nicht_alt(orte, capsys, mit_set):
    ort = str(orte[2])
    argv = ["zeigen", "--cwd", ort]
    if mit_set:
        argv += ["--set", "ticket-9001"]
    rc = schalter.main(argv)
    ausgabe = capsys.readouterr()
    assert rc == 2
    assert ausgabe.out == ""
    assert ausgabe.err == f"SET_SCHALTER ABBRUCH: keine Ticketnummer im Arbeitsordner: {ort}\n"


def test_b2_ticket_erfolg(orte, capsys):
    ort = str(orte[0])
    assert schalter.lies_weg(None, cwd=ort) == {
        "set": None, "stellung": "schlank", "quelle": "Ticket-Ordner",
        "bis": None, "gesetzt": None, "abgelaufen": False,
    }
    assert schalter.main(["zeigen", "--cwd", ort]) == 0
    assert capsys.readouterr().out == "Weg (kein Set): schlank (Quelle: Ticket-Ordner)\n"


def test_b2_explizite_kennung_ersetzt_nicht_die_erkannte_herkunft(orte):
    assert schalter.lies_weg("ticket-1572", cwd=str(orte[0])) == {
        "set": "ticket-1572", "stellung": "schlank", "quelle": "Ticket-Ordner",
        "bis": None, "gesetzt": None, "abgelaufen": False,
    }


def test_b2_ohne_cwd_nimmt_tatsaechlichen_ticketort(orte, monkeypatch):
    monkeypatch.chdir(orte[0])
    assert schalter.lies_weg(None)["stellung"] == "schlank"


def test_b2_kennungshilfen_und_signatur_bleiben_ladbar(orte):
    assert list(inspect.signature(schalter.lies_weg).parameters) == [
        "set_id", "root", "cwd", "heute"]
    assert schalter.ist_ticket_kennung("ticket-1572")
    assert not schalter.ist_ticket_kennung("set-r-1")
    assert schalter.ticket_kennung_aus_cwd(str(orte[0])) == "ticket-1572"
    assert schalter.ticket_kennung_aus_cwd(str(orte[2])) is None
    assert schalter.kennung_aus_cwd(str(orte[2])) is None


def test_b2_bestehender_git_zweig_zaehlt_auch_fuer_weg(orte, monkeypatch):
    monkeypatch.setattr(schalter, "os", SimpleNamespace(**{**vars(os), "name": "posix"}))
    monkeypatch.setattr(schalter.subprocess, "run", lambda *a, **k: SimpleNamespace(
        returncode=0, stdout="ticket/1572-plan\n", stderr=""))
    assert schalter.ticket_kennung_aus_cwd(str(orte[2])) == "ticket-1572"
    assert schalter.lies_weg(None, cwd=str(orte[2]))["stellung"] == "schlank"


def test_b3_brief_leser_versteckt_ungueltigen_ort_nicht(orte):
    with pytest.raises(ValueError, match="keine Ticketnummer im Arbeitsordner"):
        brief._lies_weg_sicher(None, str(orte[2]), cwd=str(orte[2]))


def test_b3_selfcheck_unbekannt_blockt_mit_richtigem_grund(orte, capsys):
    text = "## CWD-Konvention\n## Harte Regeln\nBeispiele: entfällt, weil Planentwurf\n"
    text += ("Testliste: entfällt, weil Planentwurf\n"
             "Testgrenzen: entfällt, weil kein Verhalten gebaut wird\n"
             "## Bericht-Format\n"
             "Nicht belegt: keine offenen Belege im Testbrief\n"
             "Nächstliegender vorhandener Test: entfällt, weil kein neuer Test im Brief\n")
    rc, rows = brief.self_check(
        text, "W-ABBAU-12", "ticket-1572", str(orte[2]), str(orte[2]), None, None, None)
    zeile19 = next(row for row in rows if row[0] == 19)
    assert rc == 2
    assert "keine Ticketnummer im Arbeitsordner" in zeile19[3]
    assert "kein Lock-Entry" not in zeile19[3]
    assert "gilt 'alt'" not in capsys.readouterr().err


def test_b3_ticketbrief_erkennt_bestehenden_weg(orte):
    assert brief._p19_weg_schlank(str(orte[2]), str(orte[0])) == (True, "Ticket-Ordner")


def test_b3_reiner_leselauf_bleibt_bedingt(orte):
    text = "## CWD-Konvention\n## Harte Regeln\n"
    text += ("Rechnerlast/Zeit: entfällt, weil reiner Leseauftrag\n"
             "Testliste: entfällt, weil reiner Leseauftrag\n"
             "Testgrenzen: entfällt, weil kein Verhalten gebaut wird\n"
             "## Bericht-Format\n"
             "Nicht belegt: keine offenen Belege im Testbrief\n"
             "Nächstliegender vorhandener Test: entfällt, weil kein neuer Test im Brief\n")
    rc, rows = brief.self_check(
        text, "W-ABBAU-12", "ticket-1572", str(orte[2]), str(orte[2]),
        None, None, None, lese_lauf=True)
    zeile19 = next(row for row in rows if row[0] == 19)
    assert rc == 0
    assert "Lese-Lauf ohne Anmeldung" in zeile19[3]


def test_b4_historische_messung_erfindet_keine_alt_stellung(orte):
    meldungen = []
    lesen = messung.Stellungen(meldungen)
    assert lesen.am_tag("ticket/1572-plan", date(2026, 11, 9)) == "schlank"
    assert lesen.am_tag("welle/set-r-1/W-ALT", date(2026, 11, 9)) == "unbekannt"
    assert meldungen == [
        "FEHLT: historische Weg-Stellung von set-r-1 nicht ableitbar - als 'unbekannt' gezaehlt."]


def test_b4_injizierter_historischer_beleg_bleibt_nutzbar(orte):
    meldungen = []
    lesen = messung.Stellungen(meldungen, lesen=lambda kennung: {
        "set": kennung, "stellung": "alt", "quelle": "historischer Beleg",
        "gesetzt": None, "bis": None, "abgelaufen": False,
    })
    assert lesen.am_tag("welle/set-r-1/W-ALT", date(2026, 11, 9)) == "alt"
    assert meldungen == []
