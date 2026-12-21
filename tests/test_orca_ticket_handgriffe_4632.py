"""#4632 E2: ende mit gh-/git-/Orca-Attrappen, keine Fremdprozesse.

Die Systemgrenzen stammen aus den abgenommenen Beispielen; echte Vorpruefung/Wirkung.
"""
import json
from types import SimpleNamespace

import pytest
from test_orca_ticket_4632_beispiele import (
    EndeWelt,
    ende,
    gegen_referenz,
    nichts_geschrieben,
    zeitleiste,
)

from scripts import orca_ticket as ot

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Datei importiert tests/test_orca_ticket_4632_beispiele.py und damit tests/test_orca_ticket.py, dessen Fake-Naht und Kindprozess-Tests Prozesse starten; die Journal-Attrappen selbst laufen ohne Netz.",
    zustaendig="ticket-4632",
)



@pytest.fixture
def welt(tmp_path, monkeypatch):
    w = EndeWelt(tmp_path, monkeypatch)
    w.zwei_handgriffe()
    return w


MIT = ("--hans-wort", "ja", "--handgriffe", "mit", "--handgriffe-grund", "ueberholt")


@pytest.mark.parametrize("ordnerlos", [False, True])
def test_o1(welt, capsys, ordnerlos):
    if ordnerlos:
        welt.ziele, welt.entry = [], False
    rc, out = ende(welt, capsys, "--hans-wort", "ja")
    assert rc == 1
    assert "Zeile 11" in out and "Zeile 12" in out
    assert "--handgriff" in out and "--handgriffe" in out
    nichts_geschrieben(welt)
    assert welt.state == "OPEN"


def test_o2(welt, capsys):
    rc, out = ende(welt, capsys, *MIT)
    assert rc == 0, out
    z = zeitleiste(welt)
    assert [x[0] for x in z[:4]] == ["abhaken", "abhaken", "marke-", "close"]
    assert welt.state == "CLOSED"


@pytest.mark.parametrize("zustand", ["OPEN", "CLOSED"])
def test_o3(welt, capsys, zustand):
    welt.journal.ticket("910", state=zustand)
    rc, out = ende(welt, capsys, "--hans-wort", "ja", "--handgriffe", "weiter:910")
    if zustand == "CLOSED":
        assert rc == 1 and "Ziel #910 ist nicht offen" in out
        nichts_geschrieben(welt)
    else:
        assert rc == 0, out
        z = zeitleiste(welt)
        assert z.index(("zeile", "910")) < z.index(("abhaken", "900", "11", "weitergereicht an #910"))
        assert z.index(("abhaken", "900", "12", "weitergereicht an #910")) < z.index(("close", "900", False))


def test_o4(welt, capsys):
    rc, out = ende(welt, capsys, "--hans-wort", "ja", "--handgriff", "11=mit", "--handgriffe-grund", "ueberholt")
    assert rc == 1 and "Zeile 12" in out
    nichts_geschrieben(welt)
    welt.journal.ticket("910")
    rc, out = ende(welt, capsys, *MIT, "--handgriff", "11=weiter:910")
    assert rc == 0, out
    assert welt.journal.abhaken_zustaende("900") == [("11", "weitergereicht an #910"), ("12", "mitgeschlossen")]


def test_o5(welt, capsys):
    welt.journal.tickets["900"]["comments"] = []
    rc, out = ende(welt, capsys, *MIT)
    assert rc == 0, out
    gegen_referenz(welt)


def test_o6(welt, capsys, monkeypatch):
    original = welt.gh

    def gh(*a, **k):
        if a[0] == "api":
            raise ot.Abbruch("Kommentare nicht lesbar")
        return original(*a, **k)

    monkeypatch.setattr(welt, "gh", gh)
    rc, out = ende(welt, capsys, *MIT)
    assert rc == 1 and "nicht lesbar" in out
    nichts_geschrieben(welt)


def test_o7(welt, capsys):
    welt.journal.fehler.append(lambda nr, body: nr == "900" and "Zeile 12" in body)
    rc, out = ende(welt, capsys, *MIT)
    assert rc == 1 and "teilweise erledigt" in out
    assert welt.state == "OPEN"
    assert welt.journal.abhaken_zustaende("900") == [("11", "mitgeschlossen")]
    rc, out = ende(welt, capsys, *MIT)
    assert rc == 0, out
    assert welt.journal.abhaken_zustaende("900") == [("11", "mitgeschlossen"), ("12", "mitgeschlossen")]
    assert welt.state == "CLOSED"


@pytest.mark.parametrize("extra", [
    ["--alle-pruefen"], ["--sammel-wort", "ja"], ["--tickets", "900"],
    ["--pruefen"], ["--rechner", "razer"],
])
def test_o8(welt, capsys, extra, monkeypatch):
    # #4763 W3 ersetzt die alte Rechner-Sperre durch Entscheid-Transport.
    # V7: Keine Sperr-Pruefung entfaellt: extra4 prueft jetzt ausdruecklich
    # Annahme UND vollstaendigen Transport; die uebrigen Kombinationen bleiben gesperrt.
    fern = []
    if "--rechner" in extra:
        def fern_beenden(naht, args, handgriffe=None):
            fern.append((naht, args.rechner, args.ticket, handgriffe))
            return "Fern-Abschluss (Attrappe)"
        monkeypatch.setattr(ot, "fern_beenden", fern_beenden)
    rc, out = ende(welt, capsys, *MIT, *extra)
    if "--rechner" in extra:
        assert rc == 0, out
        assert fern == [(welt, "razer", 900, {
            "alle": "mit", "zeilen": {}, "grund": "ueberholt",
            "protokolle": None, "standard": True,
        })]
        assert "Fern-Abschluss (Attrappe)" in out
    else:
        assert rc == 2, out
        assert fern == []
    nichts_geschrieben(welt)
    rc, out = ende(welt, capsys, "--hans-wort", "ja", "--handgriffe", "mit")
    assert rc == 2 and "grund" in out
    nichts_geschrieben(welt)


def test_o9(welt, capsys):
    # Sammel-Wort schliesst offene Tickets nie, selbst bei offenen Handgriffen.
    rc = ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja", "--tickets", "900"], naht=welt)
    assert rc == 0
    # Formkorrektur: der bestehende Sammel-Text schreibt Umlaute (keine geaenderte Pruefung).
    assert "übersprungen" in capsys.readouterr().out
    nichts_geschrieben(welt)
    assert not any(c[:2] == ("gh", "api") for c in welt.calls)


class VerworfenAttrappe(EndeWelt):
    """Zusaetzlicher Git-Remote-Zustand, nur im Speicher."""
    sha = "a" * 40

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.ancestor = 1
        self.remote = False
        self.verweise = []

    def repo_id(self, *a, **k):
        return "repo-id"

    def git(self, *a, **k):
        # Remote-Sicherungs-Beleg: eigener Kopf ist im frisch geholten identischen SHA,
        # aber nicht in origin/main (ungelandet). Die Attrappe muss beides unterscheiden.
        if a[0] == "merge-base" and a[-1] == self.sha:
            self.calls.append(("git", *a))
            return SimpleNamespace(stdout="", returncode=0)
        if a[0] in ("ls-remote", "push", "rev-list") or a[:2] in (("rev-parse", self.zweig), ("rev-parse", "FETCH_HEAD")):
            self.calls.append(("git", *a))
            out = self.sha
            if a[0] == "ls-remote":
                out = self.sha + "\trefs/heads/" + self.zweig if self.remote else ""
            elif a[0] == "push":
                self.effects.append(("git", *a))
                self.remote = True
            elif a[0] == "rev-list":
                out = "1"
            return SimpleNamespace(stdout=out, returncode=0)
        return super().git(*a, **k)

    def gh(self, *a, **k):
        if a[:2] == ("issue", "view") and "comments" in a:
            return json.dumps({"comments": self.verweise})
        if a[:2] == ("issue", "view") and "state,stateReason" in a:
            return json.dumps({"state": self.state, "stateReason": "NOT_PLANNED"})
        if a[:2] == ("issue", "comment") and "<!-- ks-verworfen" in a[-1]:
            self.verweise.append({"body": a[-1]})
        return super().gh(*a, **k)

    def orca(self, *a):
        if a[:2] == ("worktree", "rm"):
            return super().orca(*a, "--delete-branch")
        return super().orca(*a)


@pytest.mark.parametrize("ordnerlos", [False, True])
def test_o10(tmp_path, monkeypatch, capsys, ordnerlos):
    w = VerworfenAttrappe(tmp_path, monkeypatch)
    w.zwei_handgriffe()
    if ordnerlos:
        w.ziele, w.entry = [], False
    rc, out = ende(w, capsys, "--verworfen", "--hans-wort", "ja")
    assert rc == 1, out
    assert "Zeile 11" in out
    assert not w.remote
    nichts_geschrieben(w)
    rc, out = ende(w, capsys, "--verworfen", *MIT)
    assert rc == 0, out
    z = [x for x in zeitleiste(w) if x[0] in ("push", "abhaken", "verweis", "close")]
    assert [x[0] for x in z] == ["push", "abhaken", "abhaken", "verweis", "close"]
    assert z[-1] == ("close", "900", True)


def test_o11(welt):
    with pytest.raises(ot.Abbruch, match="handgriffe-erledigen"):
        ot.fern_beenden_vor_ort(welt, "900", "ja", False)
    nichts_geschrieben(welt)
