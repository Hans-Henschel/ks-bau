"""#4763 A1-A5b: Teil-Laeufe mit Uhr und Budget-Datei im Temp-Ordner.

V5: Lastprobe beim Landen durch Router; lokal nur die beauftragte Auswahl.
"""
import json
from datetime import timedelta

import halte_tafel as ht
import pytest
import test_orca_ticket_4763_beispiele as bsp
from test_orca_ticket_4763_beispiele import Journal4763, tafel_an_journal, tafel_lauf

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Datei importiert tests/test_orca_ticket_4763_beispiele.py, das ueber tests/test_orca_ticket_4632_beispiele.py tests/test_orca_ticket.py laedt; dort starten Tests Kindprozesse (subprocess), die Import-Kette ist nicht aufloesbar.",
    zustaendig="ticket-4763",
)


budget = bsp.budget


@pytest.fixture
def welt(monkeypatch, tmp_path, budget):
    j = Journal4763()
    j.ticket("900", state="CLOSED", marke=True)
    j.ticket("910")
    tafel_an_journal(monkeypatch, j)
    datei = tmp_path / "liste.txt"
    return j, datei


def lauf(capsys, datei, *args):
    return tafel_lauf(capsys, "handgriffe-altbestand", "--liste", str(datei), *args)


def test_a1(welt, capsys):
    # Fehler: Art-Schalter fehlt oder semi=mit wird erst nach Wirkung erkannt.
    j, datei = welt
    j.protokoll("900", 21, "h4", "aus")
    j.protokoll("900", 22, "h5", "semi")
    datei.write_text('900 21 mit "fertig"\n900 22 mit "fertig"\n', encoding="utf-8")
    assert lauf(capsys, datei, "--ausfuehren")[0] == 2
    assert lauf(capsys, datei, "--arten", "alle", "--ausfuehren")[0] == 2
    assert j.schreibaufrufe == 0
    datei.write_text('# Kommentar\n900 21 mit "fertig"\n900 22 weiter:910\n', encoding="utf-8")
    assert lauf(capsys, datei, "--arten", "alle")[0] == 0
    assert j.schreibaufrufe == 0
    assert lauf(capsys, datei, "--arten", "alle", "--ausfuehren")[0] == 0
    assert dict(j.abhaken_zustaende("900")) == {"21": "mitgeschlossen", "22": "weitergereicht an #910"}
    assert len(j.protokolle("910")) == 1


def vier_zeilen(j, datei):
    for k in (21, 22, 23, 24):
        j.protokoll("900", k, "h4", "aus")
    datei.write_text(''.join(f'900 {k} mit "fertig"\n' for k in (21, 22, 23, 24)), encoding="utf-8")


def test_a2(welt, capsys, budget):
    # Fehler: Grenze wird erst nach dem vierten Schreibaufruf geprueft.
    j, datei = welt
    vier_zeilen(j, datei)
    args = ("--arten", "alle", "--ausfuehren", "--schreib-limit", "3")
    rc, out, err = lauf(capsys, datei, *args)
    assert rc == 4 and j.schreibaufrufe == 3
    assert "Budget erreicht" in out + err and "weiter frühestens um 11:00" in out + err
    budget.uhr.weiter(61)
    assert lauf(capsys, datei, *args)[0] == 0
    assert j.schreibaufrufe == 5
    assert len(j.abhaken_zustaende("900")) == 4


def test_a3(welt, capsys, budget):
    # Fehler: Ziel-Zeile/Marke fehlen im Budget; Wirkung muss mitten in weiter stoppen.
    j, datei = welt
    j.protokoll("900", 21, "h5", "semi")
    datei.write_text('900 21 weiter:910\n', encoding="utf-8")
    args = ("--arten", "alle", "--ausfuehren", "--schreib-limit", "2")
    assert lauf(capsys, datei, *args)[0] == 4
    assert len(j.protokolle("910")) == 1 and ht.MARKE in j.tickets["910"]["labels"]
    assert j.abhaken_zustaende("900") == [] and j.schreibaufrufe == 2
    assert len(json.loads(budget.datei.read_text(encoding="utf-8"))) == 2
    budget.uhr.weiter(61)
    assert lauf(capsys, datei, *args)[0] == 0
    assert j.schreibaufrufe == 4 and len(j.protokolle("910")) == 1
    assert ht.MARKE not in j.tickets["900"]["labels"]


def test_a5(welt, capsys, budget, monkeypatch):
    # Fehler K1: neuer Lauf startet mit frischem Zaehler; Reservierung erst NACH Wirkung.
    j, datei = welt
    j.protokoll("900", 21, "h4", "aus")
    j.protokoll("900", 22, "h4", "aus")
    datei.write_text('900 21 mit "fertig"\n900 22 mit "fertig"\n', encoding="utf-8")
    args = ("--arten", "alle", "--ausfuehren", "--schreib-limit", "5")
    assert lauf(capsys, datei, *args)[0] == 0
    assert j.schreibaufrufe == 3
    assert len(json.loads(budget.datei.read_text(encoding="utf-8"))) == 3
    budget.uhr.weiter(10)
    for k in (23, 24, 25):
        j.protokoll("900", k, "h4", "aus")
    datei.write_text(''.join(f'900 {k} mit "fertig"\n' for k in (23, 24, 25)), encoding="utf-8")
    assert lauf(capsys, datei, *args)[0] == 4
    assert j.schreibaufrufe == 5
    assert len(json.loads(budget.datei.read_text(encoding="utf-8"))) == 5
    budget.uhr.weiter(51)
    original = ht._gh
    def absturz(a, zeit, eingabe=None):
        if a[:2] == ["issue", "comment"]:
            # Vor dem Aufruf ist die neue Reservierung schon dauerhaft sichtbar.
            assert len(json.loads(budget.datei.read_text(encoding="utf-8"))) == 3
            raise SystemExit(99)
        return original(a, zeit, eingabe)
    monkeypatch.setattr(ht, "_gh", absturz)
    # tafel_lauf bildet SystemExit auf den Exit-Code ab; der Absturz bleibt nachgewiesen.
    assert lauf(capsys, datei, *args)[0] == 99
    assert j.schreibaufrufe == 5
    monkeypatch.setattr(ht, "_gh", original)
    assert lauf(capsys, datei, *args)[0] == 0
    assert len(json.loads(budget.datei.read_text(encoding="utf-8"))) == 5
    # Auch ein gh-Fehler verbraucht eine Reservierung, kein stilles Zuruecksetzen.
    budget.uhr.weiter(61)
    j.protokoll("900", 26, "h4", "aus")
    datei.write_text('900 26 mit "fertig"\n', encoding="utf-8")
    j.fehler.append(lambda nr, body: "Zeile 26 " in body)
    assert lauf(capsys, datei, *args)[0] == 1
    assert len(json.loads(budget.datei.read_text(encoding="utf-8"))) == 1
    budget.datei.write_text('{kaputt', encoding="utf-8")
    vorher = j.schreibaufrufe
    assert lauf(capsys, datei, *args)[0] == 1
    assert j.schreibaufrufe == vorher
    assert budget.datei.read_text(encoding="utf-8") == '{kaputt'


def test_a5b(welt, capsys, budget):
    # Fehler: Stopp nur an Ticket-Grenzen macht grosse Tickets unabschliessbar.
    j, datei = welt
    vier_zeilen(j, datei)
    args = ("--arten", "alle", "--ausfuehren", "--schreib-limit", "3")
    assert lauf(capsys, datei, *args)[0] == 4
    assert len(j.abhaken_zustaende("900")) == 3 and ht.MARKE in j.tickets["900"]["labels"]
    stand = j.stand()
    assert lauf(capsys, datei, *args)[0] == 4
    assert j.stand() == stand and j.schreibaufrufe == 3
    budget.uhr.weiter(61)
    assert lauf(capsys, datei, *args)[0] == 0
    assert len(j.abhaken_zustaende("900")) == len(dict(j.abhaken_zustaende("900"))) == 4
    assert ht.MARKE not in j.tickets["900"]["labels"]
    assert lauf(capsys, datei, *args)[0] == 0 and j.schreibaufrufe == 5


def test_a6_budget_zeitpunkt(welt, capsys, budget):
    # Plan Pipeline-Werte/E4/A2: fruehestens darf keine zu fruehe Wiederaufnahme nennen.
    # Naechster Test A2 startet bei Sekunde null und erkennt abgeschnittene Sekunden nicht.
    j, datei = welt
    vier_zeilen(j, datei)
    budget.uhr.jetzt += timedelta(seconds=45, microseconds=123456)
    args = ("--arten", "alle", "--ausfuehren", "--schreib-limit", "3")
    rc, out, err = lauf(capsys, datei, *args)
    assert rc == 4 and j.schreibaufrufe == 3
    assert "weiter frühestens um 11:00:45.123456 UTC am 2026-12-18" in out + err
    budget.uhr.jetzt += timedelta(hours=1, microseconds=-1)
    assert lauf(capsys, datei, *args)[0] == 4
    assert j.schreibaufrufe == 3
    budget.uhr.jetzt += timedelta(microseconds=1)
    assert lauf(capsys, datei, *args)[0] == 0
    assert j.schreibaufrufe == 5


def test_a4(welt, capsys):
    # Absicherung: offene Tickets werden vor semantischer Pruefung uebersprungen.
    j, datei = welt
    j.tickets["900"]["state"] = "OPEN"
    j.protokoll("900", 21, "h5", "semi")
    datei.write_text('900 21 mit "fertig"\n', encoding="utf-8")
    rc, out, err = lauf(capsys, datei, "--arten", "alle", "--ausfuehren")
    assert rc == 0 and "OPEN: uebersprungen" in out
    assert j.schreibaufrufe == 0
    j.tickets["900"]["state"] = "CLOSED"
    j.tickets["900"]["labels"] = []
    j.abhaken("900", 21, "mitgeschlossen")
    rc, out, err = lauf(capsys, datei, "--arten", "alle", "--ausfuehren")
    assert rc == 0 and " s, Schreibaufrufe 0" in err
    assert j.schreibaufrufe == 0
