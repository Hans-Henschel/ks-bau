"""#4632 E1: echter Journal-Ablauf mit gh-Attrappe, kein Netz.

Verify RED: test_h1 zeigte auf dem Altstand den Link trotz mitgeschlossen.
Die Rueckverfolgung H1-H13 steht im Bauplan, Etappe E1.
"""
import halte_tafel as ht
import pytest
from test_orca_ticket_4632_beispiele import Journal, tafel_an_journal

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Datei importiert tests/test_orca_ticket_4632_beispiele.py und damit tests/test_orca_ticket.py, dessen Fake-Naht und Kindprozess-Tests Prozesse starten; die Journal-Attrappen selbst laufen ohne Netz.",
    zustaendig="ticket-4632",
)



@pytest.fixture
def journal(monkeypatch):
    j = Journal()
    j.ticket("900", marke=True)
    j.ticket("910")
    j.handgriff("900", 11)
    tafel_an_journal(monkeypatch, j)
    return j


def lauf(*args):
    return ht.main(["handgriffe-erledigen", "--ticket", "900", *args])


def test_h1(journal, capsys):
    journal.abhaken("900", 11, "mitgeschlossen")
    assert ht.offene_links("900") == ([], None)
    assert ht.main(["offen"]) == 0
    assert "Offen in der Abhak-Ansicht: 0" in capsys.readouterr().out


def test_h2(journal, capsys):
    journal.abhaken("900", 11, "weitergereicht an #910")
    assert ht.offene_links("900") == ([], None)
    assert ht.main(["offen"]) == 0
    assert "Offen in der Abhak-Ansicht: 0" in capsys.readouterr().out


def test_h3(journal, capsys):
    assert lauf("--alle", "mit") == 2
    assert "grund" in capsys.readouterr().err
    assert journal.geschrieben == []


def test_h4(journal):
    original = journal.felder("900", 11)
    assert lauf("--alle", "weiter:910") == 0
    ziel = journal.neue_handgriffe("910")
    assert len(ziel) == 1
    assert all(f in ziel[0]["body"].splitlines() for f in original)
    assert "Herkunft: #900 · " + journal.url("900", 11) in ziel[0]["body"]
    assert [nr for nr, _ in journal.geschrieben] == ["910", "900"]
    assert ht.MARKE in journal.tickets["910"]["labels"]
    assert journal.abhaken_zustaende("900") == [("11", "weitergereicht an #910")]


@pytest.mark.parametrize("nachweis", [
    "Fester Halt: Löschung",
    "Versuch: orca worktree rm --worktree id:x\nFehlermeldung: requires approval\nNach Ja: Ja, tu es",
])
def test_weiterreichen_nimmt_nachweis_mit(journal, nachweis):
    # Naechster test_h4 kopiert nur die drei Pflichtfelder, nicht Nachweise.
    kommentar = next(k for k in journal.tickets["900"]["comments"] if str(k["id"]) == "11")
    kommentar["body"] += "\n" + nachweis
    assert lauf("--alle", "weiter:910") == 0
    ziel = journal.neue_handgriffe("910")
    assert len(ziel) == 1
    assert all(z in ziel[0]["body"].splitlines() for z in nachweis.splitlines())


def test_h5(journal):
    journal.fehler.append(lambda nr, body: nr == "900")
    assert lauf("--alle", "weiter:910") == 1
    assert journal.abhaken_zustaende("900") == []
    assert lauf("--alle", "weiter:910") == 0
    assert len(journal.neue_handgriffe("910")) == 1
    assert ht.offene_links("900") == ([], None)


@pytest.mark.parametrize("wiederherstellen", [False, True])
def test_h12(journal, monkeypatch, capsys, wiederherstellen):
    original = ht._gh
    fehler = [True]

    def gh(a, zeit, eingabe=None):
        if a[:4] == ["issue", "edit", "910", "--add-label"] and fehler:
            fehler.pop()
            return None, "Marke-Testfehler"
        return original(a, zeit, eingabe)

    monkeypatch.setattr(ht, "_gh", gh)
    args = (["handgriff-wiederherstellen", "--ticket", "900", "--zeile", "11", "--ziel", "910"]
            if wiederherstellen else ["handgriffe-erledigen", "--ticket", "900", "--alle", "weiter:910"])
    assert ht.main(args) == 1
    assert "Marke" in capsys.readouterr().err
    assert len(journal.neue_handgriffe("910")) == 1
    assert ht.MARKE not in journal.tickets["910"]["labels"]
    assert journal.abhaken_zustaende("900") == []
    assert ht.main(args) == 0
    assert len(journal.neue_handgriffe("910")) == 1
    assert ht.MARKE in journal.tickets["910"]["labels"]
    assert ht.main(["offen"]) == 0
    assert "#910" in capsys.readouterr().out


def test_h13(journal, monkeypatch):
    original = ht._gh
    fehler = [True]

    def gh(a, zeit, eingabe=None):
        if "--remove-label" in a and fehler:
            fehler.pop()
            return None, "Entfernen-Testfehler"
        return original(a, zeit, eingabe)

    monkeypatch.setattr(ht, "_gh", gh)
    assert lauf("--alle", "mit", "--grund", "ueberholt") == 1
    assert ht.offene_links("900") == ([], None)
    assert ht.MARKE in journal.tickets["900"]["labels"]
    geschrieben = list(journal.geschrieben)
    assert lauf("--alle", "mit", "--grund", "ueberholt") == 0
    assert ht.MARKE not in journal.tickets["900"]["labels"]
    assert journal.geschrieben == geschrieben


@pytest.mark.parametrize("ziel", ["900", "910", "keinezahl"])
def test_h6(journal, ziel):
    journal.tickets["910"]["state"] = "CLOSED"
    assert lauf("--alle", "weiter:" + ziel) == 2
    assert journal.geschrieben == []


def test_h7(journal, monkeypatch):
    journal.handgriff("900", 12)
    e = ht.entscheid_lesen(None, ["11=mit"], "ueberholt")
    ht.handgriffe_erledigen("900", {**e, "nur_genannte": True})
    assert ht.MARKE in journal.tickets["900"]["labels"]
    original = ht._gh

    def gh(a, zeit, eingabe=None):
        antwort = original(a, zeit, eingabe)
        if "--remove-label" in a:
            journal.handgriff("900", 13)
        return antwort

    monkeypatch.setattr(ht, "_gh", gh)
    assert lauf("--alle", "mit", "--grund", "ueberholt") == 0
    assert ht.MARKE in journal.tickets["900"]["labels"]
    assert len(ht.offene_zeilen("900")[0]) == 1


def test_h8(journal, capsys):
    assert ht.main(["abhaken", "--ticket", "900", "--zeile", "11", "--wortlaut", "ja"]) == 0
    out = capsys.readouterr().out
    assert "Halt-Abhaken an #900 geschrieben (Zeile 11 · abgehakt)" in out
    assert "Marke halte-offen an #900 entfernt (keine offene Zeile mehr)." in out
    assert ht.main(["abhaken", "--ticket", "900", "--zeile", "11", "--wortlaut", "ja"]) == 2
    assert "ist schon abgehakt oder zurückgeholt" in capsys.readouterr().err


def test_h9(journal, monkeypatch):
    monkeypatch.setattr(ht, "_gh", lambda *a, **k: (None, "Lesefehler"))
    assert ht.offene_zeilen("900") == (None, "Lesefehler")


def test_h11(journal):
    journal.abhaken("900", 11, "mitgeschlossen")
    vorher = list(journal.tickets["900"]["comments"])
    args = ["handgriff-wiederherstellen", "--ticket", "900", "--zeile", "11", "--ziel", "910"]
    assert ht.main(args) == 0
    assert ht.main(args) == 0
    assert len(journal.neue_handgriffe("910")) == 1
    assert journal.tickets["900"]["comments"] == vorher
    journal.tickets["910"]["state"] = "CLOSED"
    assert ht.main(args) == 2
    assert len(journal.neue_handgriffe("910")) == 1


def test_h10(journal):
    journal.kommentar("900", "## Halt-Protokoll 2026-12-01 (ticket-900) — h4 · aus", 12)
    for kid in ("12", "999"):
        assert lauf("--zeile", kid + "=mit", "--grund", "ueberholt") == 2
    assert journal.geschrieben == []
    journal.abhaken("900", 11)
    assert lauf("--zeile", "11=mit", "--grund", "ueberholt") == 0
    assert journal.geschrieben == []
