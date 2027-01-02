"""#4763 P1-P8: echte Tafel-Ablaufe gegen das Journal, kein Netz.

V5: Lastprobe beim Landen durch Router; lokal nur die beauftragte Auswahl.
"""
import halte_tafel as ht
import pytest
from test_orca_ticket_4763_beispiele import (
    Journal4763, tafel_an_journal, tafel_lauf, zaehl_welt, gruppe,
    gesamt, geschlossene_mit_offenen, entscheidungen,
)
import cockpit_quellen

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Datei importiert tests/test_orca_ticket_4763_beispiele.py, das ueber tests/test_orca_ticket_4632_beispiele.py tests/test_orca_ticket.py laedt; dort starten Tests Kindprozesse (subprocess), die Import-Kette ist nicht aufloesbar.",
    zustaendig="ticket-4763",
)



@pytest.fixture
def journal(monkeypatch):
    j = Journal4763()
    j.ticket("900", marke=True)
    j.ticket("910")
    j.protokoll("900", 21, "h5", "semi")
    tafel_an_journal(monkeypatch, j)
    return j


def test_p1(journal):
    # Fehler: der alte Kopierer verliert Protokoll-Kopf und fuenf Felder.
    e = ht.entscheid_lesen(None, ["21=weiter:910"])
    ht.handgriffe_erledigen("900", e, arten=("protokoll",))
    ziel = journal.protokolle("910")
    assert len(ziel) == 1
    assert journal.felder5("900", 21) == ziel[0]["body"].splitlines()[1:6]
    assert "Zustand: offen" in ziel[0]["body"]
    assert "Herkunft: #900" in ziel[0]["body"]
    assert journal.abhaken_zustaende("900") == [("21", "weitergereicht an #910")]


def test_p2(journal, monkeypatch):
    # Fehler: Herkunft nur unter Handgriff gesucht; Marke wird grundlos neu geschrieben.
    zeile = ht.offene_zeilen("900", ht.ARTEN_ALLE)[0][0]
    original = ht._gh
    def gh(a, zeit, eingabe=None):
        if "--add-label" in a:
            return None, "Marke gescheitert"
        return original(a, zeit, eingabe)
    monkeypatch.setattr(ht, "_gh", gh)
    with pytest.raises(RuntimeError):
        ht.ziel_zeile_anlegen("900", zeile, "910")
    assert len(journal.protokolle("910")) == 1
    monkeypatch.setattr(ht, "_gh", original)
    ht.ziel_zeile_anlegen("900", zeile, "910")
    anzahl = journal.schreibaufrufe
    ht.ziel_zeile_anlegen("900", zeile, "910")
    assert journal.schreibaufrufe == anzahl
    assert len(journal.protokolle("910")) == 1
    assert ht.MARKE in journal.tickets["910"]["labels"]


def test_p3(journal):
    # Fehler: Pauschale fuer Handgriffe bestaetigt semi; aus verliert die Automatik.
    journal.protokoll("900", 22, "h4", "aus")
    offen = ht.offene_zeilen("900", ht.ARTEN_ALLE)[0]
    for e in (ht.entscheid_lesen(standard=True),
              ht.entscheid_lesen(protokolle="mit", standard=True),
              ht.entscheid_lesen("mit", grund="fertig", standard=True),
              ht.entscheid_lesen(zeilen=["21=mit"], grund="fertig", standard=True)):
        with pytest.raises(ValueError, match="Zeile 21.*--protokolle weiter:"):
            ht.entscheide_pruefen("900", offen, e, arten=ht.ARTEN_ALLE)
    e = ht.entscheid_lesen(protokolle="weiter:910", standard=True)
    plan = ht.entscheide_pruefen("900", offen, e, arten=ht.ARTEN_ALLE)
    assert [p["zustand"] for p in plan] == ["weiter:910", "mit"]
    assert plan[1]["grund"] == ht.AUTOMATIK_GRUND % "900"
    journal.handgriff("900", 11)
    with pytest.raises(ValueError, match="Offene Handgriffe"):
        ht.entscheide_pruefen("900", ht.offene_zeilen("900", ht.ARTEN_ALLE)[0], e, arten=ht.ARTEN_ALLE)
    assert journal.schreibaufrufe == 0


def test_protokoll_meldungen(journal, capsys):
    # E1: Bei aus ohne Wahl fehlten Frage und passende Tafel-Schalter;
    # P3 prueft semi/Entscheide, P1 den Ziel-Inhalt, nicht diese CLI-Meldungen.
    journal.tickets["900"]["comments"] = []
    journal.protokoll("900", 22, "h4", "aus")
    rc, out, err = tafel_lauf(capsys, "handgriffe-erledigen", "--ticket", "900", "--arten", "protokoll")
    meldung = out + err
    assert rc == 2
    assert "Zeile 22" in meldung and "Frage 22?" in meldung
    assert "--alle" in meldung and "--zeile" in meldung
    assert "Handgriff" not in meldung and "--handgriffe" not in meldung
    assert journal.schreibaufrufe == 0

    rc, out, err = tafel_lauf(capsys, "handgriffe-erledigen", "--ticket", "900", "--arten", "protokoll",
                             "--zeile", "999=weiter:910")
    assert rc == 2 and "protokoll" in out + err
    assert "kein Handgriff" not in out + err
    assert journal.schreibaufrufe == 0

    rc, out, err = tafel_lauf(capsys, "handgriff-wiederherstellen", "--ticket", "900", "--arten", "protokoll",
                             "--zeile", "999", "--ziel", "910")
    assert rc == 2 and "protokoll" in out + err
    assert journal.schreibaufrufe == 0

    rc, out, err = tafel_lauf(capsys, "handgriffe-erledigen", "--ticket", "900", "--arten", "protokoll",
                             "--zeile", "22=weiter:910")
    assert rc == 0, out + err
    assert "Halt-Protokoll" in out and "Handgriff-Vorbereitung" not in out
    assert len(journal.protokolle("910")) == 1
    assert journal.abhaken_zustaende("900") == [("22", "weitergereicht an #910")]


def test_p4(journal, tmp_path, capsys):
    # Absicherung: CLI-Standard bleibt Handgriff, Protokolle nicht versehentlich abgehakt.
    assert tafel_lauf(capsys, "handgriffe-erledigen", "--ticket", "900", "--alle", "mit", "--grund", "fertig")[0] == 0
    assert journal.abhaken_zustaende("900") == []
    journal.tickets["900"]["state"] = "CLOSED"
    datei = tmp_path / "liste.txt"
    datei.write_text('900 21 weiter:910\n', encoding="utf-8")
    assert tafel_lauf(capsys, "handgriffe-altbestand", "--liste", str(datei), "--ausfuehren")[0] == 2
    assert journal.schreibaufrufe == 0


def test_p5(journal):
    # Absicherung: mitgeschlossen entwertet den Abnahme-Beleg nicht, zurueckgeholt schon.
    journal.protokoll("900", 31, "beispiele", "aus", grund="Pruefziffer 123abc")
    journal.protokoll("900", 32, "beispiele", "aus", grund="Pruefziffer 123abc")
    journal.abhaken("900", 31, "mitgeschlossen")
    journal.abhaken("900", 32, "zurückgeholt")
    assert ht.protokoll_zeile_pruefen("900", "31", "beispiele", "aus", "123abc") == (True, None)
    assert ht.protokoll_zeile_pruefen("900", "32", "beispiele", "aus", "123abc")[0] is False


def test_p6(monkeypatch, capsys):
    # Fehler: Gruppierung verliert Ticket-Zustand oder verschmutzt den Cockpit-Vertrag.
    zaehl_welt(monkeypatch)
    monkeypatch.setattr(ht, "_alter", lambda t: "0 Tage alt")  # Cockpit verlangt das echte Altersformat.
    rc, vorher, _ = tafel_lauf(capsys, "offen")
    assert rc == 0
    rc, out, _ = tafel_lauf(capsys, "zaehlen")
    assert rc == 0 and gesamt(out) == 7 and geschlossene_mit_offenen(out) == 2
    assert gruppe(out, "protokoll", "h4", "aus") == (1, 2)
    assert groep_handgriff(out) == (1, 0)
    assert tafel_lauf(capsys, "offen")[1] == vorher
    assert cockpit_quellen.halte_parse(vorher)["nicht_lesbar"] == []


def groep_handgriff(out):
    return gruppe(out, "Handgriff", ohne=("protokoll",))


def test_p7(monkeypatch, capsys, tmp_path):
    # Fehler: Liste nimmt offene Tickets auf oder entscheidet Stufe 2 still selbst.
    j = zaehl_welt(monkeypatch)
    datei = tmp_path / "liste.txt"
    assert tafel_lauf(capsys, "zaehlen", "--liste", str(datei))[0] == 0
    e = entscheidungen(datei.read_text(encoding="utf-8"))
    assert {(nr, kid, w[0]) for nr, kid, w in e} == {
        ("801", "31", "?"), ("801", "32", "mit"), ("802", "33", "?")}
    assert tafel_lauf(capsys, "handgriffe-altbestand", "--liste", str(datei), "--arten", "alle", "--ausfuehren")[0] == 2
    assert j.schreibaufrufe == 0


def test_p8(journal, capsys):
    # Fehler: Wiederherstellen liest nur Handgriffe oder schreibt bei Wiederholung erneut.
    journal.abhaken("900", 21, "mitgeschlossen")
    quelle = list(journal.tickets["900"]["comments"])
    argv = ("handgriff-wiederherstellen", "--ticket", "900", "--zeile", "21", "--ziel", "910")
    assert tafel_lauf(capsys, *argv)[0] == 0
    stand, anzahl = journal.stand(), journal.schreibaufrufe
    assert tafel_lauf(capsys, *argv)[0] == 0
    assert journal.stand() == stand and journal.schreibaufrufe == anzahl
    assert journal.tickets["900"]["comments"] == quelle
    journal.tickets["910"]["state"] = "CLOSED"
    assert tafel_lauf(capsys, *argv)[0] == 2
    assert journal.schreibaufrufe == anzahl
