"""#4763 O1-O14: echte ende-Wege, nur Systemgrenzen als Attrappen.

V5: Lastprobe beim Landen durch Router; lokal nur die beauftragte Auswahl.
"""
from dataclasses import replace

import halte_tafel as ht
import pytest
from test_orca_ticket_4763_beispiele import (
    Ende4763, Journal4763, zeitleiste,
)
from test_orca_ticket_4632_beispiele import ende, nichts_geschrieben, gegen_referenz
from test_orca_ticket_handgriffe_4632 import VerworfenAttrappe
from scripts import orca_ticket as ot

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Datei importiert tests/test_orca_ticket_4763_beispiele.py und tests/test_orca_ticket_4632_beispiele.py, die tests/test_orca_ticket.py laden; dort starten Tests Kindprozesse (subprocess), und die ende-Wege laufen ueber diese Naht.",
    zustaendig="ticket-4763",
)


@pytest.fixture
def welt(tmp_path, monkeypatch):
    return Ende4763(tmp_path, monkeypatch)


JA = ("--hans-wort", "ja")
WEITER = (*JA, "--protokolle", "weiter:910")


def test_o1(welt, capsys):
    # Fehler: aus-Protokolle bleiben liegen oder werden erst nach close abgehakt.
    for k, s in ((21, "h4"), (22, "beispiele"), (23, "h5")):
        welt.journal.protokoll("900", k, s, "aus")
    rc, out = ende(welt, capsys, *JA)
    assert rc == 0, out
    z = zeitleiste(welt)
    assert [x[0] for x in z[:5]] == ["abhaken", "abhaken", "abhaken", "marke-", "close"]
    assert welt.state == "CLOSED"
    assert ht.MARKE not in welt.journal.tickets["900"]["labels"]
    assert "3 Zeilen mitgeschlossen" in out


def test_o2(welt, capsys):
    # Fehler: semi-Halt fehlt, Pauschal-weiter zieht auch aus mit.
    j = welt.journal
    j.protokoll("900", 21, "h5", "semi")
    j.protokoll("900", 22, "h4", "aus")
    rc, out = ende(welt, capsys, *JA)
    assert rc == 1 and "Zeile 21" in out and "--protokolle weiter:" in out
    nichts_geschrieben(welt)
    j.ticket("910", state="CLOSED")
    rc, out = ende(welt, capsys, *WEITER)
    assert rc == 1 and "Ziel #910 ist nicht offen" in out
    nichts_geschrieben(welt)
    j.tickets["910"]["state"] = "OPEN"
    rc, out = ende(welt, capsys, *WEITER)
    assert rc == 0, out
    assert dict(j.abhaken_zustaende("900")) == {"21": "weitergereicht an #910", "22": "mitgeschlossen"}
    assert len(j.protokolle("910")) == 1
    assert welt.state == "CLOSED"


def test_o3(welt, capsys):
    # Fehler: eigene Abschluss-Zeile bleibt trotz aus offen.
    welt.st = "aus"
    rc, out = ende(welt, capsys, *JA)
    assert rc == 0, out
    j = welt.journal
    k = str(j.protokolle("900")[0]["id"])
    assert j.abhaken_zustaende("900") == [(k, "mitgeschlossen")]
    # Die eigene Protokoll-Zeile setzt zuerst ihre Marke, dann Abhak vor close.
    assert [x[0] for x in zeitleiste(welt)[:5]] == ["protokoll", "marke+", "abhaken", "marke-", "close"]


def test_o5(welt, capsys):
    # Absicherung: Automatik umgeht den Handgriff-Halt nicht.
    welt.journal.handgriff("900", 11)
    welt.journal.protokoll("900", 21, "h4", "aus")
    rc, out = ende(welt, capsys, *JA)
    assert rc == 1 and "Zeile 11" in out
    nichts_geschrieben(welt)


class Verworfen4763(VerworfenAttrappe):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.journal = Journal4763()
        self.journal.ticket(self.nr, marke=True)

    def protokoll(self, *a, **k):
        return ot.Naht.protokoll(self, *a, **k)

    def gh(self, *args, zeit=None):
        # VerworfenAttrappe erweitert nur Git/Verweis; der neue Ziel-Kopf ist ebenfalls Journal-GitHub.
        if args[:2] == ("issue", "comment") and "--body" in args:
            text = args[args.index("--body") + 1]
            if text.startswith("## Halt-Protokoll"):
                ausgabe, grund = self.journal.ht_gh(list(args), zeit)
                if grund:
                    raise ot.Abbruch(grund)
                self.effects.append(("gh", *args))
                return ausgabe
        return super().gh(*args, zeit=zeit)


@pytest.mark.parametrize("verworfen", [False, True])
@pytest.mark.parametrize("ordnerlos", [False, True])
def test_o6(tmp_path, monkeypatch, capsys, verworfen, ordnerlos):
    # Fehler: ein Schliessweg vergisst Vorab oder Wirkung; Vorab muss vor Push liegen.
    w = (Verworfen4763 if verworfen else Ende4763)(tmp_path, monkeypatch)
    j = w.journal
    j.protokoll("900", 21, "h5", "semi")
    j.protokoll("900", 22, "h4", "aus")
    j.ticket("910")
    if ordnerlos:
        w.ziele, w.entry = [], False
    zusatz = ("--verworfen",) if verworfen else ()
    rc, out = ende(w, capsys, *JA, *zusatz)
    assert rc == 1, out
    nichts_geschrieben(w)
    assert not verworfen or not w.remote
    rc, out = ende(w, capsys, *WEITER, *zusatz)
    assert rc == 0, out
    assert dict(j.abhaken_zustaende("900")) == {"21": "weitergereicht an #910", "22": "mitgeschlossen"}
    assert len(j.protokolle("910")) == 1 and w.state == "CLOSED"
    effects = w.effects
    abhak = next(i for i, x in enumerate(effects) if x[:3] == ("gh", "issue", "comment") and "Halt-Abhaken" in x[-1])
    close = next(i for i, x in enumerate(effects) if x[:3] == ("gh", "issue", "close"))
    assert abhak < close
    if verworfen:
        verweis = next(i for i, x in enumerate(effects) if x[:3] == ("gh", "issue", "comment") and "ks-verworfen" in x[-1])
        assert abhak < verweis < close


@pytest.mark.parametrize("ordnerlos", [False, True])
@pytest.mark.parametrize("stellung", ["semi", "aus"])
def test_o15_verworfen_abschluss(tmp_path, monkeypatch, capsys, ordnerlos, stellung):
    # Plan Entscheid (c), O6/O12: auch Verwerfen schreibt und behandelt den eigenen Abschluss.
    # Naechster Test O6 prueft nur bereits vorhandene Zeilen, nicht den eigenen Abschluss.
    w = Verworfen4763(tmp_path, monkeypatch)
    w.st = stellung
    if ordnerlos:
        w.ziele, w.entry = [], False
    if stellung == "semi":
        rc, out = ende(w, capsys, *JA, "--verworfen")
        assert rc == 1 and "--protokolle weiter:" in out
        nichts_geschrieben(w)
        assert not w.remote  # auch kein Sicherungs-Push vor dem Halt
        w.journal.ticket("910")
    args = WEITER if stellung == "semi" else JA
    rc, out = ende(w, capsys, *args, "--verworfen")
    assert rc == 0, out
    j = w.journal
    quelle = j.protokolle("900")
    assert len(quelle) == 1 and f"abschluss · {stellung}" in quelle[0]["body"]
    kid = str(quelle[0]["id"])
    urteil = "weitergereicht an #910" if stellung == "semi" else "mitgeschlossen"
    assert j.abhaken_zustaende("900") == [(kid, urteil)]
    assert ht.MARKE not in j.tickets["900"]["labels"]
    assert w.state == "CLOSED"
    z = zeitleiste(w)
    assert z.index(("protokoll", "900")) < z.index(("abhaken", "900", kid, urteil))
    assert z.index(("abhaken", "900", kid, urteil)) < z.index(("kommentar", "900")) < z.index(("close", "900"))
    if stellung == "semi":
        assert len(j.protokolle("910")) == 1
        assert ht.MARKE in j.tickets["910"]["labels"]


@pytest.mark.parametrize("sammel", [False, True])
def test_o16_geschlossener_nachzug(welt, capsys, sammel):
    # Router Runde 4 / Plan (c), O3: CLOSED+aus schreibt und erledigt den eigenen Abschluss.
    # Naechster Test test_b8_b16_sammelwort_aus_unbekannt_loescht_nicht[CLOSED]
    # prueft nur den Protokoll-Aufruf, nicht den realen Abhak-Kommentar und Restbestand.
    welt.st = "aus"
    welt.state = "CLOSED"
    welt.journal.tickets["900"]["state"] = "CLOSED"
    if sammel:
        rc = ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja", "--tickets", "900"], naht=welt)
        out = capsys.readouterr().out
    else:
        rc, out = ende(welt, capsys, *JA)
    assert rc == 0, out
    j = welt.journal
    assert len(j.protokolle("900")) == 1
    kid = str(j.protokolle("900")[0]["id"])
    assert j.abhaken_zustaende("900") == [(kid, "mitgeschlossen")]
    assert "Stellung aus" in j.zeilen("900", "## Halt-Abhaken")[0]["body"]
    assert ht.MARKE not in j.tickets["900"]["labels"]
    assert not any(x[0] == "close" for x in zeitleiste(welt))
    assert welt.state == "CLOSED"


@pytest.mark.parametrize("sammel", [False, True])
def test_o17_geschlossener_sammellauf_semi(welt, capsys, sammel):
    # Router Runde 5 ersetzt Runde 4: CLOSED+semi schreibt und wartet auf Hans' Abhaken.
    # Naechster Test test_b8_sammel_wort_raeumt_nur_gelistete[semi] prueft das Raeumen,
    # nicht den offenen Protokoll-Rest samt Marke und lauter Meldung (Plan (c), O3/O12).
    welt.st = "semi"
    welt.state = "CLOSED"
    welt.journal.tickets["900"]["state"] = "CLOSED"
    if sammel:
        rc = ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja", "--tickets", "900"], naht=welt)
        out = capsys.readouterr().out
    else:
        rc, out = ende(welt, capsys, *JA)
    assert rc == 0, out
    assert "semi-Zeile an #900 wartet auf Abhaken" in out
    assert "übersprungen" not in out
    j = welt.journal
    protokolle = j.protokolle("900")
    assert len(protokolle) == 1 and "abschluss · semi" in protokolle[0]["body"]
    assert "Zustand: offen" in protokolle[0]["body"]
    assert j.abhaken_zustaende("900") == []
    assert ht.MARKE in j.tickets["900"]["labels"]
    assert welt.state == "CLOSED"
    assert not any(x[0] == "close" for x in zeitleiste(welt))
    assert any(x[:3] == ("orca", "worktree", "rm") for x in welt.effects)


def test_o7(welt, capsys):
    # Fehler: Teilfehler schliesst trotzdem; Wiederaufnahme dupliziert Abschluss-Zeilen/Abhakungen.
    welt.st = "aus"
    for k in (21, 22, 23):
        welt.journal.protokoll("900", k, "h4", "aus")
    welt.journal.fehler.append(lambda nr, body: nr == "900" and "Zeile 23 " in body)
    rc, out = ende(welt, capsys, *JA)
    assert rc == 1 and "teilweise erledigt" in out and welt.state == "OPEN"
    assert len(welt.journal.abhaken_zustaende("900")) == 2
    rc, out = ende(welt, capsys, *JA)
    assert rc == 0, out
    urteile = welt.journal.abhaken_zustaende("900")
    assert len(urteile) == len(dict(urteile)) == 5
    assert len([c for c in welt.journal.protokolle("900") if "abschluss" in c["body"]]) == 2
    assert welt.state == "CLOSED"


@pytest.mark.parametrize("extra", [("--alle-pruefen",), ("--sammel-wort", "ja"), ("--tickets", "900"), ("--pruefen",)])
def test_o8(welt, capsys, extra):
    # Fehler: Protokoll-Schalter laeuft im Sammel-/Pruefweg.
    assert ende(welt, capsys, *JA, "--protokolle", "mit", *extra)[0] == 2
    assert ende(welt, capsys, *JA, "--protokolle", "falsch")[0] == 2
    nichts_geschrieben(welt)


def test_o9(welt, capsys):
    # Absicherung: leeres Ticket bei an behaelt seine Wirkungskette.
    rc, out = ende(welt, capsys, *JA)
    assert rc == 0, out
    gegen_referenz(welt)


@pytest.mark.parametrize("wahl", [("--protokolle", "mit"), ("--protokoll", "21=mit", "--handgriffe-grund", "fertig"),
                                  ("--handgriff", "21=mit", "--handgriffe-grund", "fertig")])
def test_o11(welt, capsys, wahl):
    # Fehler: semi wird durch mit bestaetigt (auch ueber den alten Einzel-Schalter).
    welt.journal.protokoll("900", 21, "h5", "semi")
    rc, out = ende(welt, capsys, *JA, *wahl)
    assert rc == 1 and "Zeile 21" in out
    nichts_geschrieben(welt)


def test_o12(welt, capsys):
    # Fehler: semi-Abschluss wird geschrieben, bevor das fehlende Ziel auffaellt.
    welt.st = "semi"
    assert ende(welt, capsys, *JA)[0] == 1
    nichts_geschrieben(welt)
    welt.journal.ticket("910")
    rc, out = ende(welt, capsys, *WEITER)
    assert rc == 0, out
    assert len(welt.journal.protokolle("910")) == 1
    assert welt.state == "CLOSED"


def test_o10(welt, capsys, monkeypatch):
    # Absicherung: Lesefehler ist nie eine leere Liste; Sammelweg beruehrt keine Zeile.
    original = welt.gh
    def gh(*a, **k):
        if a[0] == "api":
            raise ot.Abbruch("Kommentare nicht lesbar")
        return original(*a, **k)
    monkeypatch.setattr(welt, "gh", gh)
    rc, out = ende(welt, capsys, *JA)
    assert rc == 1 and "nicht lesbar" in out
    nichts_geschrieben(welt)
    welt.calls.clear()
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja", "--tickets", "900"], naht=welt) == 0
    assert not any(c[:2] == ("gh", "api") for c in welt.calls)
    nichts_geschrieben(welt)


@pytest.mark.parametrize("art", ["protokoll", "handgriff"])
def test_o13(welt, art):
    # Fehler: fern_beenden_vor_ort verliert den Entscheid; Transport selbst prueft Beispiel 11.
    j = welt.journal
    j.ticket("910")
    if art == "protokoll":
        j.protokoll("900", 21, "h5", "semi")
        e = ht.entscheid_lesen(protokolle="weiter:910", standard=True)
    else:
        j.handgriff("900", 21)
        e = ht.entscheid_lesen("mit", grund="fertig", standard=True)
    with pytest.raises(ot.Abbruch):
        ot.fern_beenden_vor_ort(welt, "900", "ja", False)
    nichts_geschrieben(welt)
    ot.fern_beenden_vor_ort(welt, "900", "ja", False, handgriffe=e)
    assert welt.state == "CLOSED"
    assert j.abhaken_zustaende("900") == [("21", "weitergereicht an #910" if art == "protokoll" else "mitgeschlossen")]


@pytest.mark.parametrize("urteil", [ot.VERKNUEPFUNG_URTEIL, ot.REST_URTEIL])
def test_o14(welt, monkeypatch, urteil):
    # Fehler: der innere beenden-Aufruf verliert Handgriff- und Protokoll-Entscheid.
    # V4: Hier ist Entscheid-Transport das Pruefziel, nicht Git-restore/Verknuepfung;
    # deren Systemwirkungen werden attrappiert, beide beenden-Aufrufe bleiben echt.
    j = welt.journal
    j.ticket("910")
    j.handgriff("900", 11)
    j.protokoll("900", 21, "h5", "semi")
    ziel = ot.worktrees(welt)[0]
    normal = ot.pruefen(welt, ziel, "ja", False)
    b = replace(normal, urteil=urteil)
    e = ht.entscheid_lesen("mit", grund="fertig", protokolle="weiter:910", standard=True)
    with pytest.raises(ot.Abbruch):
        ot.beenden(welt, b, "ja")
    nichts_geschrieben(welt)
    monkeypatch.setattr(ot, "pruefen", lambda *a, **k: normal)
    monkeypatch.setattr(ot, "verknuepfung_herstellen", lambda *a: None)
    monkeypatch.setattr(ot, "rest_frisch_lesen", lambda *a: ([], None))
    monkeypatch.setattr(ot, "rest_wiederherstellen", lambda *a: None)
    ot.beenden(welt, b, "ja", handgriffe=e)
    assert welt.state == "CLOSED"
    assert dict(j.abhaken_zustaende("900")) == {"11": "mitgeschlossen", "21": "weitergereicht an #910"}
    assert len(j.protokolle("910")) == 1
