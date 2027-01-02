"""#4632 E3: Altbestand ausschliesslich mit Journal und Zeitgeber-Attrappe."""
import halte_tafel as ht
import pytest
from test_orca_ticket_4632_beispiele import Journal, tafel_an_journal

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Datei importiert tests/test_orca_ticket_4632_beispiele.py und damit tests/test_orca_ticket.py, dessen Fake-Naht und Kindprozess-Tests Prozesse starten; die Journal-Attrappen selbst laufen ohne Netz.",
    zustaendig="ticket-4632",
)



@pytest.fixture
def welt(tmp_path, monkeypatch):
    j = Journal()
    for nr, kid in (("801", 31), ("802", 32), ("803", 33)):
        j.ticket(nr, state="CLOSED", marke=True)
        j.handgriff(nr, kid)
    j.ticket("867")
    tafel_an_journal(monkeypatch, j)
    p = tmp_path / "liste.txt"
    p.write_text('801 31 mit "ueberholt"\n802 32 mit "ueberholt"\n803 33 weiter:867\n', encoding="utf-8")
    return j, p


def lauf(p, *args):
    return ht.main(["handgriffe-altbestand", "--liste", str(p), "--pause", "0", *args])


def test_a1(welt, capsys):
    j, p = welt
    vorher = j.stand()
    assert lauf(p) == 0
    out = capsys.readouterr().out
    for nr, kid in (("801", "31"), ("802", "32"), ("803", "33")):
        assert any(nr in z and kid in z for z in out.splitlines())
    assert "weiter:867" in out
    assert j.geschrieben == [] and j.stand() == vorher


def test_a2(welt):
    j, p = welt
    assert lauf(p, "--ausfuehren") == 0
    assert j.abhaken_zustaende("801") == [("31", "mitgeschlossen")]
    assert j.abhaken_zustaende("802") == [("32", "mitgeschlossen")]
    assert j.abhaken_zustaende("803") == [("33", "weitergereicht an #867")]
    assert all(ht.MARKE not in j.tickets[nr]["labels"] for nr in ("801", "802", "803"))
    assert ht.MARKE in j.tickets["867"]["labels"]


def test_a3(welt, capsys):
    j, p = welt
    j.tickets["801"]["state"] = "OPEN"
    # Absichtlich fremde ID: OPEN muss VOR der semantischen Zeilenpruefung uebersprungen werden.
    p.write_text('801 999 mit "ueberholt"\n802 32 mit "ueberholt"\n', encoding="utf-8")
    assert lauf(p, "--ausfuehren") == 0
    assert "#801 OPEN: uebersprungen" in capsys.readouterr().out
    assert j.abhaken_zustaende("801") == []
    assert j.abhaken_zustaende("802") == [("32", "mitgeschlossen")]


def test_a4(welt):
    j, p = welt
    assert lauf(p, "--ausfuehren") == 0
    vorher = j.stand()
    geschrieben = list(j.geschrieben)
    assert lauf(p, "--ausfuehren") == 0
    assert j.geschrieben == geschrieben and j.stand() == vorher


def test_a5(welt, capsys):
    j, p = welt
    j.fehler.append(lambda nr, body: nr == "802")
    assert lauf(p, "--ausfuehren") == 1
    assert "abgebrochen" in capsys.readouterr().err
    assert j.abhaken_zustaende("801") == [("31", "mitgeschlossen")]
    assert j.abhaken_zustaende("802") == []
    assert j.abhaken_zustaende("803") == []
    assert lauf(p, "--ausfuehren") == 0
    assert j.abhaken_zustaende("801") == [("31", "mitgeschlossen")]
    assert len(j.neue_handgriffe("867")) == 1


def test_a6(welt):
    j, p = welt
    p.write_text(p.read_text(encoding="utf-8") + 'unlesbar "\n', encoding="utf-8")
    assert lauf(p, "--ausfuehren") == 2
    assert j.geschrieben == []


def test_a7(welt, monkeypatch):
    _, p = welt
    ereignisse = []
    original = ht._gh

    def gh(a, zeit, eingabe=None):
        if a[:2] in (["issue", "comment"], ["issue", "edit"]):
            ereignisse.append("schreiben")
        return original(a, zeit, eingabe)

    monkeypatch.setattr(ht, "_gh", gh)
    monkeypatch.setattr(ht.time, "sleep", lambda s: ereignisse.append(s))
    assert ht.main(["handgriffe-altbestand", "--liste", str(p), "--ausfuehren"]) == 0
    # Zaehlkorrektur: 3 Abhak + 3 Quellen-Marken + Ziel-Kommentar + Ziel-Marke = 8,
    # nicht 7; die Pause bleibt unveraendert zwischen JEDEM Schreibaufruf verpflichtend.
    assert len([e for e in ereignisse if e == "schreiben"]) == 8
    assert ereignisse == ["schreiben", *[x for _ in range(7) for x in (1.0, "schreiben")]]
    assert ht._gh is gh, "Naht nach Lauf wiederhergestellt"
