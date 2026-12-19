"""#4649 RV-7: ausfuehrbare Beispiele zur Abnahme von `ruhen` (Beispiel 1 bis 9 des Bauplans).

Quelle: docs/vorhaben/bau-system/4649-ruhen/BAUPLAN_ruhen.md, Abschnitt "Beispiele zur Abnahme".
Aufbau wie tests/test_orca_ticket_ruhen.py: der echte `ot.main(["ruhen", ...])`-Ablauf, gh/orca ersetzt
(`RWelt`), Git echt nur in Temp-Repos; Beispiel 9 laeuft gegen `FakeAuf`. Je Beispiel ein Test, der den
gefangenen Fehler der zugehoerigen T-Zeile traegt (Bsp. 1 <-> T1, 2 <-> T5/T6, 3 <-> T9, 4 <-> T7/T8,
5 <-> T10, 6 <-> T4, 7 <-> T2/T3, 8 <-> T18/T19, 9 <-> T23/T24/T26).
"""

import time

import pytest
from test_orca_ticket_4467_beispiele import NR, ZWEIG
from test_orca_ticket_ruhen import (
    GESICHERT,
    SHA,
    auf_welt,
    commit_mit_zeit,
    creates,
    gestartet,
    handgriffe_abfangen,
    ruhen_lauf,
    sitzung,
    welt_neu,
)

from scripts import orca_ticket as ot

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Beispiele treiben echtes Git in Temp-Repos, damit Sicherung und "
                        "Raeumen gegen echtes Git-Verhalten belegt sind.",
    zustaendig="ticket-4649",
)


@pytest.fixture
def w(tmp_path, monkeypatch):
    return welt_neu(tmp_path, monkeypatch)


@pytest.fixture
def handgriffe(monkeypatch):
    return handgriffe_abfangen(monkeypatch)


def test_beispiel_1(tmp_path, monkeypatch, capsys):
    w = welt_neu(tmp_path, monkeypatch)
    kopf = w.kopf
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert out.strip() == (f"#{NR}: ruht · Ticket offen · Marke laeuft ab · Ordner weg · Zweig lokal weg, "
                           f"origin {ZWEIG}@{kopf[:12]} · Orca-Eintrag weg · Stand-Notiz https://example.invalid/stand0")
    assert w.remote_kopf() == kopf
    vermerke = [k["body"] for k in w.kommentare if k["body"].startswith("<!-- ks-ruht")]
    assert len(vermerke) == 1 and vermerke[0].splitlines()[0] == f"<!-- ks-ruht #{NR} {ZWEIG}@{kopf} -->"
    assert w.labels == set() and w.state == "OPEN" and not w.hat("gh", "issue", "close")
    assert not w.target.exists() and w.lokale_zweige() == "" and w.entry is False
    rm = w.verlauf[w.pos("orca", "worktree", "rm")]
    assert "--force" not in rm and "--delete-branch" not in rm


def test_beispiel_2(tmp_path, monkeypatch, capsys):
    # (a) keine Stand-Notiz: kein Kommentar mit Stand-Kopf
    a = welt_neu(tmp_path, monkeypatch, "a", notiz=False)
    rc, out = ruhen_lauf(a, capsys)
    assert rc == 1 and ("keine Stand-Notiz am Ticket; erst Ruhen-Nachricht an die Sitzung oder "
                        "Ersatznotiz des Delegators; nichts geändert") in out, out
    assert a.wirkungen() == []
    # (b) Notiz aelter als ein Commit des Zweigs
    b = welt_neu(tmp_path, monkeypatch, "b", notiz=False)
    jetzt = time.time()
    b.stand_notiz(jetzt + 3600)
    commit_mit_zeit(b, jetzt + 7200, monkeypatch)
    rc, out = ruhen_lauf(b, capsys)
    assert rc == 1 and "Stand-Notiz älter als 1 Commits; neue Stand-Notiz nötig" in out, out
    assert b.wirkungen() == []


def test_beispiel_3(tmp_path, monkeypatch, capsys, handgriffe):
    a = welt_neu(tmp_path, monkeypatch, "a")
    (a.target / "entwurf.md").write_text("offen\n", encoding="utf-8")
    rc, out = ruhen_lauf(a, capsys)
    assert rc == 1 and "Ordner unsauber" in out and "erst einchecken und wiederholen; nichts geaendert" in out, out
    assert a.labels == {"laeuft"} and handgriffe == [] and a.wirkungen() == []
    b = welt_neu(tmp_path, monkeypatch, "b")
    with (b.haupt / ".git" / "info" / "exclude").open("a", encoding="utf-8") as f:
        f.write("plan/_runtime/\n")
    (b.target / "plan" / "_runtime").mkdir(parents=True)
    (b.target / "plan" / "_runtime" / "x.json").write_text("{}", encoding="utf-8")
    rc, out = ruhen_lauf(b, capsys)
    assert rc == 1 and "x.json" in out, out
    assert len(handgriffe) == 1 and "einchecken oder als Wegwerf freigeben" in " ".join(handgriffe[0])
    assert (b.target / "plan" / "_runtime" / "x.json").exists() and b.wirkungen() == []


def test_beispiel_4(tmp_path, monkeypatch, capsys):
    a = welt_neu(tmp_path, monkeypatch, "a")
    a.sitzungen[ot.norm(a.target)] = sitzung("working")
    rc, out = ruhen_lauf(a, capsys)
    assert rc == 1 and "Kind arbeitet wieder" in out and a.wirkungen() == [], out
    b = welt_neu(tmp_path, monkeypatch, "b")
    b.sitzungen_folge[ot.norm(b.target)] = [[], sitzung("working")]
    rc, out = ruhen_lauf(b, capsys)
    assert rc == 1 and "Marke wieder gesetzt" in out, out
    assert b.labels == {"laeuft"} and not b.hat("orca", "worktree", "rm") and b.target.exists()


def test_beispiel_5(w, capsys):
    w.push_fehler = True
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Sicherung nicht belegt; nichts geschlossen, nichts geräumt" in out, out
    assert not [k for k in w.kommentare if k["body"].startswith("<!-- ks-ruht")]
    assert w.labels == {"laeuft"} and w.target.exists() and w.state == "OPEN"


def test_beispiel_6(w, capsys):
    w.state = "CLOSED"
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Ticket zu; ruhen nur für offene Tickets (Abschluss: ende)" in out, out
    assert w.wirkungen() == [] and w.labels == {"laeuft"} and w.target.exists()


def test_beispiel_7(w, capsys):
    (w.caller / "Auftrag.md").write_text("## Rolle\nTicket-Sitzung: Test\n", encoding="utf-8")
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "nur Manager oder Planer" in out, out
    assert w.verlauf == []
    with pytest.raises(SystemExit) as exc:
        ot.main(["ruhen", "--ticket", NR], naht=w)
    assert exc.value.code == 2 and w.verlauf == []


def test_beispiel_8(tmp_path, monkeypatch, capsys):
    """`rm` lief, `branch -D` scheiterte: derselbe Befehl setzt fort; danach `ruht schon`."""
    w = welt_neu(tmp_path, monkeypatch, gepusht=True)
    echt, versuche = w.git, []

    def kaputt(*args, **kwargs):
        if args[:2] == ("branch", "-D") and not versuche:
            versuche.append(args)
            raise ot.Abbruch("branch -D scheiterte (Test)")
        return echt(*args, **kwargs)

    w.git = kaputt
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and not w.target.exists() and w.labels == set() and w.lokale_zweige() != ""
    vermerke = len([k for k in w.kommentare if k["body"].startswith("<!-- ks-ruht")])
    assert vermerke == 1
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and "Fortsetzung" in out, out
    assert len([k for k in w.kommentare if k["body"].startswith("<!-- ks-ruht")]) == 1, "kein zweiter Vermerk"
    assert w.lokale_zweige() == ""
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and f"#{NR}: ruht schon" in out, out


def test_beispiel_9(tmp_path, monkeypatch, capsys):
    # (a) Wiederaufnahme: findet origin/ticket/N-x, Ordner auf diesem Zweig, HEAD gleich sha, Marke, Sitzung
    a = auf_welt(tmp_path / "a", monkeypatch)
    a.remote_zweige = {GESICHERT: SHA}
    assert ot.main(["auf", "2700"], naht=a) == 0
    (create,) = creates(a)
    assert create[create.index("--branch") + 1] == GESICHERT
    assert create[create.index("--base-branch") + 1] == "origin/" + GESICHERT
    assert ("marke", "2700") in a.log and gestartet(a)
    capsys.readouterr()
    # (b) Zweig-Name oder Kopf weicht ab
    b = auf_welt(tmp_path / "b", monkeypatch)
    b.remote_zweige = {GESICHERT: SHA}
    b.ist_zweig = GESICHERT + "-2"
    assert ot.main(["auf", "2700"], naht=b) == 1
    err = capsys.readouterr().err
    assert ("Ordner angelegt, Zweig oder Kopf weicht ab" in err and "Sitzung nicht gestartet" in err
            and f"origin/{GESICHERT} unberührt" in err), err
    assert not gestartet(b) and not any(c[:2] == ("git", "push") for c in b.calls)
    # (c) lokaler Ticket-Zweig ohne Ordner
    c = auf_welt(tmp_path / "c", monkeypatch)
    c.lokale_ticket_zweige = ["ticket/2700-lokal"]
    assert ot.main(["auf", "2700"], naht=c) == 1
    assert "ruhen --ticket 2700" in capsys.readouterr().err and creates(c) == []
