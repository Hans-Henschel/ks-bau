"""#4649 RV-7: ausfuehrbare Beispiele zur Abnahme von `ruhen` (Beispiel 1 bis 22 des Bauplans).

Quelle: docs/vorhaben/bau-system/4649-ruhen/BAUPLAN_ruhen.md, Abschnitt "Beispiele zur Abnahme".
Aufbau wie tests/test_orca_ticket_ruhen.py: der echte `ot.main(["ruhen", ...])`-Ablauf, gh/orca ersetzt
(`RWelt`), Git echt nur in Temp-Repos; Beispiel 9 laeuft gegen `FakeAuf`. Je Beispiel ein Test, der den
gefangenen Fehler der zugehoerigen T-Zeile traegt (Bsp. 1 <-> T1, 2 <-> T5/T6, 3 <-> T9, 4 <-> T7/T8,
5 <-> T10, 6 <-> T4, 7 <-> T2/T3, 8 <-> T18/T19, 9 <-> T23/T24/T26; E13: 16 <-> T64, 17 <-> T65, 18 <-> T66,
19 <-> T67, 20 <-> T70, 21 <-> T71, 22 <-> T72).
"""

import time

import pytest
from test_orca_ticket import Fake, Fern5329
from test_orca_ticket_4467_beispiele import NR, ZWEIG
from test_orca_ticket_ruhen import (
    BEENDET,
    GESICHERT,
    LEBEND,
    SECHS,
    SHA,
    StartTerminals,
    WerkRuhe5329,
    fernsicht5329,
    abbrechen,
    auf_welt,
    commit_mit_zeit,
    creates,
    echte_lesung,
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


def test_5329_t7_vor_ort_gleicher_kern(tmp_path, monkeypatch):
    """T7 | Bauplan #5329 E2: closest test_5329_t8 runs locally, never the remote entry.
    Same full core/effects on the target, independent of caller-role checking.
    Catches call-order drift, not real Orca terminal peculiarities.
    """
    lokal = WerkRuhe5329(tmp_path / "lokal", monkeypatch)
    assert "Ticket offen" in ot.ruhen(lokal, type("Args", (), {"ticket": 2118, "hans_wort": "ja"})())
    fern = WerkRuhe5329(tmp_path / "fern", monkeypatch)
    assert "Ticket offen" in ot.fern_ruhen_vor_ort(fern, "2118", "ja", "Hans02")

    def gleich(w):
        text = repr(w.calls)
        for p, label in [(w.target, "STEUER"), (w.werk, "WERK"), (w.haupt, "HAUPT"),
                         (w.caller, "CALLER")]:
            text = text.replace(repr(str(p))[1:-1], label)
        return text
    assert gleich(lokal) == gleich(fern)
    assert lokal.state == fern.state == "OPEN" and lokal.labels == fern.labels == set()


@pytest.mark.parametrize("ausgelassen", ["keine", "worktree", "agent", "terminal", "alle"])
@pytest.mark.parametrize("befehl,zustand,lesend", [
    ("ruhen", "OPEN", False), ("ende", "OPEN", False),
    ("ende", "CLOSED", False), ("ende", "CLOSED", True),
])
def test_5329_t18c_fernrest_setzt_fort(tmp_path, monkeypatch, capsys, befehl, zustand, lesend,
                                      ausgelassen):
    """T18c | #5329 E5. Closest test_t19 repeats locally, without a remote Orca rest.
    Only complete empty peer sight plus target absence proof permits a second remote run.
    Real Naht readers catch missing rest evidence with omitted peers (audit round 2);
    previous T18c only covered empty hostScope and Fake readers.
    Does not catch a new folder created elsewhere after the sight read.
    """
    caller = Fake(tmp_path / "caller", monkeypatch)
    caller.entry = False
    target = WerkRuhe5329(tmp_path / "target", monkeypatch)
    target.werk.rmdir()
    target.target.rmdir()
    target.w_entry, target.ziele, target.state = False, [], zustand
    # Ordnerloser Alt-Weg als Voraussetzung wie Nachbesserung 1; Fern-Rest-Schutz bleibt echt.
    monkeypatch.setattr(ot, "weg_erkennen", lambda *a, **k: "alt")
    original_gh = target.gh

    def gh(*args):
        if args[:2] == ("pr", "list"):
            return "[]"  # GitHub boundary: no merged ticket PR; real Praxis gate stays active.
        return original_gh(*args)

    monkeypatch.setattr(target, "gh", gh)
    original_orca = target.orca

    def orca(*args):
        if args[:2] == ("agent", "list"):
            daten = {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
        elif args[:2] == ("terminal", "list"):
            daten = {"terminals": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
        else:
            daten = original_orca(*args)
        if (args[1] == "list" and args[0] in ("worktree", "agent", "terminal")
                and ausgelassen in (args[0], "alle")):
            daten["hostScope"]["omittedHostIds"] = ["peer-ohne-ordner"]
        return daten

    monkeypatch.setattr(target, "orca", orca)
    monkeypatch.setattr(target, "sitzungen_im", ot.Naht.sitzungen_im.__get__(target))
    monkeypatch.setattr(target, "terminale_im", ot.Naht.terminale_im.__get__(target))
    assert target.entry and target.branch
    rest = target.orca("worktree", "list")["worktrees"]
    assert len(rest) == 1 and rest[0]["path"] == str(target.target)
    assert rest[0]["hostId"] == "local" and not target.target.exists()
    fernsicht5329(caller, monkeypatch)
    fern = Fern5329(caller, target, monkeypatch)
    args = [befehl, "--ticket", "2118", "--hans-wort", "ja", "--rechner", "Hans02"]
    if lesend:
        args.append("--pruefen")
    rc = ot.main(args, naht=caller)
    text = capsys.readouterr()
    assert rc == 0, text.out + text.err
    assert sum(a[:2] == ("terminal", "create") for a in fern.calls) == 2
    assert "ordnerlos_erlaubt=True" in fern.code
    assert target.state == ("OPEN" if befehl == "ruhen" else "CLOSED")
    if befehl == "ruhen":
        assert target.labels == set()
    if lesend:
        assert target.entry and target.branch and target.effects == []
        assert "Orca-Eintrag noch da" in text.out
    else:
        assert not target.entry and not target.branch
        assert any(e[:3] == ("orca", "worktree", "rm") for e in target.effects)
    assert caller.effects == []


@pytest.mark.parametrize("gekoppelt", [False, True])
@pytest.mark.parametrize("stelle", ["vorher", "nach-close"])
@pytest.mark.parametrize("fehler", ["sitzung", "terminal", "pfad"])
def test_5329_t18c_rest_schutz(tmp_path, monkeypatch, capsys, stelle, fehler, gekoppelt):
    """T18c-Schutz | neighbour T18c proves success, not renewed activity at a stale entry.
    Drives the local ende entry; catches missing guards before close / before Orca rm.
    Does not catch a session starting after the last read.
    """
    w = WerkRuhe5329(tmp_path, monkeypatch)
    # Wie Nachbesserung 1: Alt-Voraussetzung, keine Attrappe der Rest-/Raeum-Schutzpruefung.
    monkeypatch.setattr(ot, "weg_erkennen", lambda *a, **k: "alt")
    w.werk.rmdir()
    w.target.rmdir()
    w.w_entry, w.ziele = False, []
    fernsicht5329(w, monkeypatch)
    original_gh = w.gh

    def sperren():
        if fehler == "sitzung":
            w.sitzungen[ot.norm(w.target)] = sitzung("blocked")
        elif fehler == "terminal":
            w.terminale[ot.norm(w.target)] = [{"handle": "test-terminal"}]
        else:
            w.target.mkdir()

    def gh(*args):
        if args[:2] == ("pr", "list"):
            return "[]"
        result = original_gh(*args)
        if args[:2] == ("issue", "close") and stelle == "nach-close":
            sperren()
        return result

    monkeypatch.setattr(w, "gh", gh)
    if gekoppelt:
        original_orca = w.orca

        def orca(*args):
            if args[:2] == ("agent", "list"):
                daten = {"agents": w.sitzungen.get(ot.norm(w.target), []), "truncated": False,
                         "hostScope": {"omittedHostIds": ["peer"]}}
            elif args[:2] == ("terminal", "list"):
                daten = {"terminals": w.terminale.get(ot.norm(w.target), []), "truncated": False,
                         "hostScope": {"omittedHostIds": ["peer"]}}
            else:
                daten = original_orca(*args)
                if args[:2] == ("worktree", "list"):
                    daten["hostScope"]["omittedHostIds"] = ["peer"]
            return daten

        monkeypatch.setattr(w, "orca", orca)
        monkeypatch.setattr(w, "sitzungen_im", ot.Naht.sitzungen_im.__get__(w))
        monkeypatch.setattr(w, "terminale_im", ot.Naht.terminale_im.__get__(w))
    if stelle == "vorher":
        sperren()
    rc = ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja"], naht=w)
    text = capsys.readouterr()
    assert rc == 1, text.out + text.err
    assert w.entry and w.branch
    assert not any(e[0] in ("orca", "git") for e in w.effects)
    if stelle == "vorher":
        assert w.effects == [] and w.state == "OPEN"
    else:
        assert w.state == "CLOSED"
        assert any(e[:3] == ("gh", "issue", "close") for e in w.effects)


def test_5329_t18d_ende_falsches_ziel(tmp_path, monkeypatch, capsys):
    """T18d (ende) | #5329 E5. Closest T18 only sends ruhen, not ende.
    The neustart part belongs to explicitly deferred E4, not this build.
    """
    caller = Fake(tmp_path / "caller", monkeypatch)
    caller.entry = False
    target = Fake(tmp_path / "target", monkeypatch)
    target.ziele, target.entry = [], False
    fernsicht5329(caller, monkeypatch, ordner=True)
    fern = Fern5329(caller, target, monkeypatch, umgebung="B")
    rc = ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja", "--rechner", "B"], naht=caller)
    text = capsys.readouterr().err
    assert rc == 1 and "Ordner liegt am Rechner Hans02" in text, text
    assert any("kein Ordner zu #2118" in z for z in fern.output)
    assert target.effects == caller.effects == []


@pytest.mark.parametrize("befehl", ["ruhen", "ende"])
def test_5329_r4_lokaler_rest_sperrt_fremdes_ziel(tmp_path, monkeypatch, capsys, befehl):
    """R4-A | E5: 'Nur ... am Rechner mit dem Rest ... ausfuehren.'
    Neighbour test_5329_t18d_ende_falsches_ziel covers a remote folder, not a local
    missing-path Orca rest. Catches a second run on B bypassing A's activity guards;
    does not catch activity starting after the last read on the correct machine.
    """
    caller = WerkRuhe5329(tmp_path / "caller", monkeypatch)
    target = WerkRuhe5329(tmp_path / "target", monkeypatch)
    target.werk.rmdir()
    target.target.rmdir()
    target.w_entry = False
    caller.werk.rmdir()
    caller.target.rmdir()
    caller.w_entry, caller.ziele = False, []
    caller.sitzungen[ot.norm(caller.target)] = sitzung("blocked")
    target.ziele, target.entry, target.branch = [], False, False
    original_gh = target.gh

    def gh(*args):
        if args[:2] == ("pr", "list"):
            return "[]"
        return original_gh(*args)

    monkeypatch.setattr(target, "gh", gh)
    fernsicht5329(caller, monkeypatch)
    fern = Fern5329(caller, target, monkeypatch, umgebung="Hans02")
    rc = ot.main([befehl, "--ticket", "2118", "--hans-wort", "ja", "--rechner", "Hans02"],
                 naht=caller)
    text = capsys.readouterr()
    assert rc == 1, text.out + text.err
    assert "local" in text.err and "nichts geaendert" in text.err
    assert sum(a[:2] == ("terminal", "create") for a in fern.calls) == 1
    assert caller.effects == target.effects == []
    assert caller.entry and caller.branch and caller.state == target.state == "OPEN"


@pytest.mark.parametrize("stelle", ["vor-pruefung", "nach-close"])
def test_5329_r4_rest_werkstueck_nummer(tmp_path, monkeypatch, capsys, stelle):
    """R4-B | E5: '... mit ... Orca-Rest als Arbeitsgrundlage.'
    Neighbour test_5329_t18c_rest_schutz covers sessions/terminals/path, not a new
    workpiece. Real ticket_sitzung._werkstuecke and rolle_von_pfad catch refs/heads/
    passed to Ziel (nr=None); does not catch work appearing after the final check.
    """
    from scripts import ticket_sitzung

    w = WerkRuhe5329(tmp_path, monkeypatch)
    # Wie Nachbesserung 1: Alt-Voraussetzung; Erkennung neuer Werkstuecke bleibt echt.
    monkeypatch.setattr(ot, "weg_erkennen", lambda *a, **k: "alt")
    w.werk.rmdir()
    w.target.rmdir()
    w.w_entry, w.ziele = False, []
    fernsicht5329(w, monkeypatch)
    nummern = []

    def werkstuecke(nr):
        nummern.append(nr)
        funde = ticket_sitzung._werkstuecke(nr)
        # Filesystem boundary: work appears after the initial global absence read,
        # so the first Ziel-based guard (not the initial guard) must detect it.
        if len(nummern) == 1 and stelle == "vor-pruefung":
            w.werk.mkdir()
        return funde

    monkeypatch.setattr(w, "werkstuecke", werkstuecke)
    original_gh = w.gh

    def gh(*args):
        if args[:2] == ("pr", "list"):
            return "[]"
        result = original_gh(*args)
        if args[:2] == ("issue", "close") and stelle == "nach-close":
            w.werk.mkdir()
        return result

    monkeypatch.setattr(w, "gh", gh)
    rc = ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja"], naht=w)
    text = capsys.readouterr()
    assert rc == 1, text.out + text.err
    # The real finder classifies the workpiece, then fails closed because the
    # control folder is absent: its Git identity cannot be proved (no fake guard).
    assert "Git-Verzeichnis des Steuer-Ordners nicht lesbar; nichts geraeumt" in text.err, text.err
    assert nummern and set(nummern) == {"2118"}
    assert w.entry and w.branch and w.werk.is_dir()
    assert not any(e[0] in ("orca", "git", "fremd-git") for e in w.effects)
    if stelle == "vor-pruefung":
        assert w.effects == [] and w.state == "OPEN"
    else:
        assert w.state == "CLOSED"
        assert any(e[:3] == ("gh", "issue", "close") for e in w.effects)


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
    assert len(handgriffe) == 1 and "Löschen von" in " ".join(handgriffe[0])
    assert "Einchecken macht die Sitzung selbst, dann ist diese Zeile hinfällig" in " ".join(handgriffe[0])
    assert handgriffe[0][-2:] == ["--fester-halt", "loeschung"]
    assert (b.target / "plan" / "_runtime" / "x.json").exists() and b.wirkungen() == []


def test_beispiel_4(tmp_path, monkeypatch, capsys):
    """(Fassung 5, Wartevertrag) `working` -> warten, dann raeumen (a); `blocked`/`waiting` -> Abbruch (b, c)."""
    a = welt_neu(tmp_path, monkeypatch, "a")
    a.sitzungen_folge[ot.norm(a.target)] = [sitzung("working")] + [sitzung("done")] * SECHS
    rc, out = ruhen_lauf(a, capsys)
    assert rc == 0 and "ruhen wartet: Sitzung s1 arbeitet (working)" in out, out
    assert not a.target.exists() and a.labels == set()
    for zustand in ("blocked", "waiting"):
        b = welt_neu(tmp_path, monkeypatch, "b-" + zustand)
        b.sitzungen[ot.norm(b.target)] = sitzung(zustand)
        rc, out = ruhen_lauf(b, capsys)
        assert rc == 1 and "Kind arbeitet wieder; nichts geschlossen, nichts ge" in out, out
        assert b.wirkungen() == [] and b.pausen == 0
        c = welt_neu(tmp_path, monkeypatch, "c-" + zustand)
        c.sitzungen_folge[ot.norm(c.target)] = [[], [], sitzung(zustand)]
        rc, out = ruhen_lauf(c, capsys)
        assert rc == 1 and "Marke wieder gesetzt" in out, out
        assert c.labels == {"laeuft"} and not c.hat("orca", "worktree", "rm") and c.target.exists()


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


def test_beispiel_10(w, capsys):
    """Probefall-Lage: einziges Terminal im Ordner ist ein beendeter Reiter, Sitzung `done` -> raeumt wie Fall 1."""
    echte_lesung(w, [BEENDET])
    w.sitzungen[ot.norm(w.target)] = sitzung("done")
    kopf = w.kopf
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert out.strip() == (f"#{NR}: ruht · Ticket offen · Marke laeuft ab · Ordner weg · Zweig lokal weg, "
                           f"origin {ZWEIG}@{kopf[:12]} · Orca-Eintrag weg · Stand-Notiz https://example.invalid/stand0")
    assert not w.target.exists() and w.labels == set()


def test_beispiel_11(w, capsys):
    """Im Ordner laeuft ein Terminal -> Exit 1 `Lebendes Terminal im Ordner; nichts geaendert`, nichts geaendert."""
    echte_lesung(w, [LEBEND])
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Lebendes Terminal im Ordner; nichts geaendert" in out, out
    assert w.wirkungen() == [] and w.labels == {"laeuft"} and w.target.exists()


def test_beispiel_12(w, capsys):
    """Herzschlag-Quittung: Sitzung steht beim Aufruf `working` -> eine Zeile `ruhen wartet`, nach stabilem `done`
    laeuft `ruhen` weiter; Ausgabe wie Fall 1 plus `gewartet auf Sitzung s1`. Wortlaut wie abgenommenes Beispiel 12
    (`führt` mit Umlaut; Korrektur Runde 5, Audit Runde 4)."""
    kopf = w.kopf
    w.sitzungen_folge[ot.norm(w.target)] = [sitzung("working")] + [sitzung("done")] * SECHS
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    warten = [z for z in out.splitlines() if z.startswith("ruhen wartet:")]
    erwartet = ("ruhen wartet: Sitzung s1 arbeitet (working); weiter, sobald Orca sie ruhig führt; "
                "Abbruch mit Strg+C")
    assert warten == [erwartet], out
    assert [z for z in out.splitlines() if z.startswith(f"#{NR}:")] == [(
        f"#{NR}: ruht · Ticket offen · Marke laeuft ab · Ordner weg · Zweig lokal weg, "
        f"origin {ZWEIG}@{kopf[:12]} · Orca-Eintrag weg · Stand-Notiz https://example.invalid/stand0"
        " · gewartet auf Sitzung s1")], out


@pytest.mark.parametrize("zustand", ["blocked", "waiting"])
def test_beispiel_13(tmp_path, monkeypatch, capsys, zustand):
    """Sitzung wartet auf eine Person -> Exit 1 `Kind arbeitet wieder`, ohne Warten, nichts geaendert."""
    w = welt_neu(tmp_path, monkeypatch, "person")
    w.sitzungen[ot.norm(w.target)] = sitzung(zustand)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Kind arbeitet wieder; nichts geschlossen, nichts ge" in out, out
    assert w.pausen == 0 and w.wirkungen() == [] and w.labels == {"laeuft"} and w.target.exists()
    # Abnahme-Sicht (ueber t40 hinaus): blocked/waiting wird nie als Warten behandelt -> keine Wartezeile,
    # kein Ruhe-Vermerk, kein fetch (Abbruch vor P3..P5), ein Abbruchtext.
    assert "ruhen wartet" not in out and "gewartet auf" not in out, out
    assert not [k for k in w.kommentare if k["body"].startswith("<!-- ks-ruht")]
    assert not w.git_aufrufe("fetch"), "Abbruch muss vor dem fetch (P5) liegen"


def test_beispiel_14(w, capsys):
    """Die Sitzung arbeitet nach abgenommener Marke, Strg+C beim Warten -> Marke wieder gesetzt, nichts geraeumt,
    Exit 1; ein spaeterer Aufruf bei ruhiger Sitzung raeumt, ohne zweiten Ruhe-Vermerk."""
    w.sitzungen_folge[ot.norm(w.target)] = [[], [], sitzung("working"), sitzung("working")]
    w.bei_pause = abbrechen
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "ruhen beim Warten abgebrochen; Marke wieder gesetzt; nichts ger" in out, out
    assert w.labels == {"laeuft"} and w.target.exists() and not w.hat("orca", "worktree", "rm")
    assert len([k for k in w.kommentare if k["body"].startswith("<!-- ks-ruht")]) == 1
    w.bei_pause = None
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert len([k for k in w.kommentare if k["body"].startswith("<!-- ks-ruht")]) == 1, "kein zweiter Vermerk"
    assert not w.target.exists() and w.labels == set()


def test_beispiel_15(tmp_path, monkeypatch, capsys):
    """`ende --ticket N --verworfen` an einem Ordner mit nur einem beendeten Reiter: die Vorpruefung bricht nicht an
    `Lebendes Terminal` ab; `ende` laeuft wie bisher weiter (Sicherung, Raeumen, Schliessen)."""
    from test_orca_ticket_4467_beispiele import Welt, verworfen
    a = Welt(tmp_path / "a", monkeypatch)
    echte_lesung(a, [BEENDET])
    folge = []                        # Aufruf-Protokoll der Fake-Welt in Reihenfolge (gh, git, orca zusammen)
    for name, wirt in (("gh", a.gh), ("git", a.git), ("orca", a.orca)):
        setattr(a, name, lambda *args, _n=name, _w=wirt, **kw: (folge.append((_n, *args)), _w(*args, **kw))[1])
    rc, out = verworfen(a, capsys)
    assert rc == 0 and "Lebendes Terminal" not in out, out
    assert not a.target.exists() and a.state == "CLOSED"
    # Abnahme-Sicht (ueber t36 hinaus, Runde 8): Praxis-Tor (Merge-Pruefung `gh pr list`), Sicherung (der Verweis-
    # Kommentar traegt `Praxis-Tor ...` und `Gesichert: <zweig>@<kopf>`, der Zweig steht auf origin) und Raeumen
    # (`orca worktree rm`) sind bei beendetem Reiter wirklich gelaufen, in dieser Reihenfolge. Die Fake-Welt hat keinen
    # eigenen Praxis-Lauf; das Tor ist ueber seine Merge-Pruefung und den Tor-Text im Verweis belegt.
    tor = next((i for i, e in enumerate(folge) if e[:3] == ("gh", "pr", "list")), None)
    sicherung = next((i for i, e in enumerate(folge) if e[:3] == ("gh", "issue", "comment")
                      and "Praxis-Tor" in e[-1] and f"Gesichert: {ZWEIG}@{a.kopf}" in e[-1]), None)
    raeumen = next((i for i, e in enumerate(folge) if e[:3] == ("orca", "worktree", "rm")), None)
    assert None not in (tor, sicherung, raeumen), folge
    assert tor < sicherung < raeumen, folge
    assert a.remote_kopf() == a.kopf, "Sicherung: Zweig steht auf origin"


def _abgewiesen(welt, terminals, capsys):
    """Gemeinsame Abnahme-Sicht Beispiel 18-20: Exit 1 mit Beleg, Fenster bleibt offen, nichts geaendert."""
    offen = [t["handle"] for t in terminals.eintraege]
    rc, out = ruhen_lauf(welt, capsys)
    assert rc == 1 and "Lebendes Terminal im Ordner; nichts geaendert (" in out, out
    assert terminals.geschlossen() == [] and [t["handle"] for t in terminals.eintraege] == offen
    assert welt.wirkungen() == [] and welt.labels == {"laeuft"} and welt.target.exists()


def test_beispiel_16(w, monkeypatch, capsys):
    """Unbenutzte Start-PowerShell, Sitzung `done` -> `ruhen` schliesst sie und raeumt wie Fall 1, Exit 0."""
    terminals = StartTerminals(w, monkeypatch)
    w.sitzungen[ot.norm(w.target)] = sitzung("done")
    kopf = w.kopf
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert "Leeres Start-Terminal geschlossen: start1" in out.splitlines(), out
    assert [z for z in out.splitlines() if z.startswith(f"#{NR}:")] == [(
        f"#{NR}: ruht · Ticket offen · Marke laeuft ab · Ordner weg · Zweig lokal weg, "
        f"origin {ZWEIG}@{kopf[:12]} · Orca-Eintrag weg · Stand-Notiz https://example.invalid/stand0")], out
    assert terminals.geschlossen() == [("terminal", "close", "--terminal", "start1")]
    assert w.remote_kopf() == kopf
    vermerke = [k["body"] for k in w.kommentare if k["body"].startswith("<!-- ks-ruht")]
    assert len(vermerke) == 1 and vermerke[0].splitlines()[0] == f"<!-- ks-ruht #{NR} {ZWEIG}@{kopf} -->"
    assert w.labels == set() and w.state == "OPEN" and not w.hat("gh", "issue", "close")
    assert not w.target.exists() and w.lokale_zweige() == "" and w.entry is False
    rm = w.verlauf[w.pos("orca", "worktree", "rm")]
    assert "--force" not in rm and "--delete-branch" not in rm


def test_beispiel_17(tmp_path, monkeypatch, capsys, handgriffe):
    """Dieselbe Lage mit `ende --verworfen` -> Fenster geschlossen, `ende` laeuft durch, ohne Handgriff."""
    from test_orca_ticket_4467_beispiele import Welt, verworfen
    a = Welt(tmp_path / "a", monkeypatch)
    terminals = StartTerminals(a, monkeypatch)
    rc, out = verworfen(a, capsys)
    assert rc == 0, out
    assert "Leeres Start-Terminal geschlossen: start1" in out, out
    assert terminals.geschlossen() == [("terminal", "close", "--terminal", "start1")]
    assert not a.target.exists() and a.state == "CLOSED"
    assert handgriffe == []


def test_beispiel_18(w, monkeypatch, capsys):
    """In der PowerShell laeuft ein Programm (Kindprozess) -> Exit 1, das Fenster bleibt offen."""
    terminals = StartTerminals(w, monkeypatch)
    terminals.prozesse[101] = ("pwsh.exe", terminals.start, [202])
    _abgewiesen(w, terminals, capsys)


def test_beispiel_19(tmp_path, monkeypatch, capsys):
    """Befehl ohne eigenes Programm, Verlauf oder `lastOutputAt: null` -> Exit 1 wie Fall 18."""
    for fall in ("befehl", "verlauf", "ausgabezeit-null"):
        welt = welt_neu(tmp_path, monkeypatch, fall)
        terminals = StartTerminals(welt, monkeypatch)
        if fall == "befehl":
            terminals.eintraege[0]["preview"] += " Start-Sleep 600"
        elif fall == "verlauf":
            terminals.bild["terminal"]["tail"] = [
                f"{terminals.prompt} dir", "Ausgabe", terminals.prompt]
        else:
            terminals.eintraege[0]["lastOutputAt"] = None
        _abgewiesen(welt, terminals, capsys)


def test_beispiel_20(w, monkeypatch, capsys):
    """Zwei Terminals, eines leer, eines mit Programm -> Exit 1, keines wird geschlossen."""
    terminals = StartTerminals(w, monkeypatch)
    terminals.eintraege.append({**terminals.eintraege[0], "handle": "start2", "ptyId": "pty2"})
    terminals.memory["worktrees"][0]["sessions"].append({"sessionId": "pty2", "pid": 102})
    terminals.prozesse[102] = ("pwsh.exe", terminals.start, [303])
    _abgewiesen(w, terminals, capsys)


def test_beispiel_21(tmp_path, monkeypatch, capsys):
    """Sitzung wartet auf eine Person, leeres Fenster im Ordner -> `Kind arbeitet wieder`, nichts geschlossen."""
    for zustand in ("blocked", "waiting"):
        welt = welt_neu(tmp_path, monkeypatch, zustand)
        terminals = StartTerminals(welt, monkeypatch)
        # Erste Lesung (P2a) ruhig, erst die Vorpruefung (P6) sieht die wartende Sitzung: nur so faengt der Test
        # ein Schliessen vor der Sitzungs-Pruefung (T71).
        welt.sitzungen_folge[ot.norm(welt.target)] = [[], sitzung(zustand)]
        rc, out = ruhen_lauf(welt, capsys)
        assert rc == 1 and "Kind arbeitet wieder; " in out, out
        assert welt.git_aufrufe("fetch"), "die Vorpruefung (nach dem fetch) muss erreicht sein"
        assert terminals.geschlossen() == [] and len(terminals.eintraege) == 1
        assert welt.wirkungen() == [] and welt.labels == {"laeuft"} and welt.target.exists()


def test_beispiel_22(w, monkeypatch, capsys):
    """Orca verweigert das Schliessen -> Exit 1; Ticket, Zweig, Marke und Ordner unveraendert."""
    terminals = StartTerminals(w, monkeypatch)
    terminals.close_fehler = True
    kopf, zweige, fern = w.kopf, w.lokale_zweige(), w.remote_kopf()
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1, out
    assert "Leeres Terminal nicht geschlossen (close verweigert); nichts geraeumt" in out, out
    assert terminals.geschlossen() == [("terminal", "close", "--terminal", "start1")]
    assert w.wirkungen() == [] and w.state == "OPEN" and w.labels == {"laeuft"} and w.target.exists()
    assert (w.kopf, w.lokale_zweige(), w.remote_kopf()) == (kopf, zweige, fern)
