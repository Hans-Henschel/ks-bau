"""#4649 RV-7: `orca_ticket.py ruhen` und die Wiederaufnahme in `auf` (T1-T31, Plan BAUPLAN_ruhen.md).

Aufbau: der echte `ot.main(["ruhen", ...])`-Ablauf. Ersetzt sind nur gh und orca (`RWelt`, Erweiterung
der `Welt` aus test_orca_ticket_4467_beispiele.py); Git ist ECHT, aber nur in Temp-Repos unter `tmp_path`
(Bare-Remote, Klon als Hauptordner, Ticket-Worktree). Abweichung vom Plan (Rechnerlast): auch die
Reihenfolge-Tests laufen gegen echtes Git statt gegen einen Git-Fake, weil ein zweiter Git-Fake mehr
Fehlerquellen braeuchte als er spart; gemessen wird mit `pytest --durations`. Die `auf`-Tests (T23-T29)
laufen gegen `FakeAuf` (ohne Prozess-Aufruf). Kein Netz, kein echtes gh, kein echtes Orca, kein Push
ausserhalb der Temp-Repos.
"""

import json
import subprocess
import time
from datetime import UTC, datetime
from subprocess import run as run_echt

import pytest
from test_orca_ticket import Fake, FakeAuf
from test_orca_ticket_4467_beispiele import NR, ZWEIG, Welt, _git

from scripts import orca_ticket as ot
from scripts.start_hilfe import flags_verborgen

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Tests treiben echtes Git in Temp-Repos (Bare-Remote), damit Sicherung, "
                        "Vorfahr-Logik und Raeumen gegen echtes Git-Verhalten belegt sind.",
    zustaendig="ticket-4649",
)

RUHE_WORT = "ruhen"


def iso(epoche):
    return datetime.fromtimestamp(epoche, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class RWelt(Welt):
    """`Welt` plus: Marke `laeuft`, Stand-Notiz, gh-Labels und ein Gesamt-Verlauf aller Aufrufe."""

    def __init__(self, tmp_path, monkeypatch, *, gepusht=False, marke=True, notiz=True):
        self.verlauf = []
        super().__init__(tmp_path, monkeypatch, gepusht=gepusht)
        self.labels = {"laeuft"} if marke else set()
        self.marke_haftet = False          # `--remove-label` wirkt nicht (Gegenlesung zeigt die Marke)
        self.labels_roh = None             # schemawidrige Label-Antwort (z. B. {}), sonst Liste
        if notiz:
            self.stand_notiz(time.time() + 86400)

    def stand_notiz(self, epoche, kopf="## Stand"):
        self.kommentare.append({"body": f"{kopf}\nalles committet", "createdAt": iso(epoche),
                                "url": f"https://example.invalid/stand{len(self.kommentare)}"})

    def vermerk(self, paar=None):
        self.kommentare.append({"body": f"<!-- ks-ruht #{NR} {paar or f'{ZWEIG}@{self.kopf}'} -->\nRuhen",
                                "createdAt": iso(time.time() + 86400), "url": "https://example.invalid/vermerk"})

    def grundkopie_pfad(self, projekt):
        # V7 (#5280, Runde 2, cr-5): ein ordnerloses Ticket erkennt seinen Weg jetzt wie `ende`/`auf` ueber `weg_erkennen()`; das
        # Papier-Repo ist dort lesbar (in Produktion immer), hier der Temp-Klon `haupt`. Ein ks-bau-Klon bleibt nicht vorhanden.
        return self.haupt if projekt == "kalter-stern" else super().grundkopie_pfad(projekt)

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,)):
        self.verlauf.append(("git", *args))
        return super().git(*args, cwd=cwd, erlaubt=erlaubt)

    def orca(self, *args):
        self.verlauf.append(("orca", *args))
        return super().orca(*args)

    def sitzungen_im(self, ordner, selektor=(), **kwargs):
        self.verlauf.append(("sitzungen", str(ordner)))
        return super().sitzungen_im(ordner, selektor, **kwargs)

    def terminale_im(self, ordner):
        self.verlauf.append(("terminale", str(ordner)))
        return super().terminale_im(ordner)

    def marke_setzen(self, nr):
        self.gh("issue", "edit", nr, "--add-label", "laeuft")
        return ""

    def gh(self, *args):
        self.verlauf.append(("gh", *args))
        self.calls.append(("gh", *args))
        if args[:2] == ("issue", "view"):
            feld = args[args.index("--json") + 1]
            antwort = {}
            if "state" in feld:
                antwort["state"] = self.state
            if "labels" in feld:
                antwort["labels"] = ([{"name": n} for n in sorted(self.labels)]
                                     if self.labels_roh is None else self.labels_roh)
            if "comments" in feld:
                antwort["comments"] = list(self.kommentare)
            return json.dumps(antwort)
        if self.gh_fehler:
            raise ot.Abbruch("gh kaputt")
        self.effects.append(("gh", *args))
        if args[:2] == ("issue", "comment"):
            self.kommentare.append({"body": args[args.index("--body") + 1], "createdAt": iso(time.time()),
                                    "url": f"https://example.invalid/c{len(self.kommentare)}"})
        if args[:2] == ("issue", "edit"):
            if "--remove-label" in args and not self.marke_haftet:
                self.labels.discard(args[args.index("--remove-label") + 1])
            if "--add-label" in args:
                self.labels.add(args[args.index("--add-label") + 1])
        if args[:2] == ("issue", "close"):
            self.state = "CLOSED"
        return ""

    # ---- Ablesen ----
    def wirkungen(self, push=True):
        """Schreibende gh-/orca-Aufrufe, Pushes (`push=False`: ohne, wenn der Push selbst scheitert) und
        `branch -D`, die ein Abbruch vor der Wirkung NICHT haben darf."""
        return ([e for e in self.effects if e[0] in ("gh", "orca")] + (self.git_aufrufe("push") if push else [])
                + [a for a in self.git_log if a[:2] == ("branch", "-D")])

    def pos(self, *teil, ab=0):
        return next(i for i, e in enumerate(self.verlauf) if i >= ab and e[:len(teil)] == teil)

    def hat(self, *teil):
        return any(e[:len(teil)] == teil for e in self.verlauf)

    def remote_zweige(self):
        return _git(self.remote, "for-each-ref", "--format=%(refname:short)", "refs/heads/").split()


def ruhen_lauf(welt, capsys, wort=RUHE_WORT, nr=NR):
    try:
        rc = ot.main(["ruhen", "--ticket", nr, "--hans-wort", wort], naht=welt)
    except SystemExit as exc:
        rc = exc.code
    erfasst = capsys.readouterr()
    return rc, erfasst.out + erfasst.err


def welt_neu(tmp_path, monkeypatch, name="w", **kw):
    return RWelt(tmp_path / name, monkeypatch, **kw)


@pytest.fixture
def w(tmp_path, monkeypatch):
    return welt_neu(tmp_path, monkeypatch)


def handgriffe_abfangen(monkeypatch):
    """Faengt den `halte_tafel.py handgriff`-Aufruf ab (Liste der Aufrufe), alles andere laeuft echt."""
    liste = []

    def abfangen(argv, *a, **k):
        if any("halte_tafel" in str(x) for x in argv):
            liste.append([str(x) for x in argv])
            return subprocess.CompletedProcess(argv, 0, "", "")
        flags = flags_verborgen(k.pop("creationflags", 0))
        k.setdefault("check", False)
        return run_echt(argv, *a, **k, creationflags=flags)  # noqa: PLW1510 - check steht per setdefault in k

    monkeypatch.setattr(subprocess, "run", abfangen)
    return liste


@pytest.fixture
def handgriffe(monkeypatch):
    return handgriffe_abfangen(monkeypatch)


def sitzung(zustand):
    return [{"orcaSessionId": "s1", "state": zustand}]


def commit_mit_zeit(welt, epoche, monkeypatch):
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"{int(epoche)} +0000")
    _git(welt.target, "commit", "--allow-empty", "-qm", "spaeter")
    monkeypatch.delenv("GIT_COMMITTER_DATE")


# ---------------------------------------------------------------------------------------------- E2: Ordner-Weg
def test_t01(w, capsys):
    """Voller Lauf: Reihenfolge fetch -> Vorpruefung -> Sauberkeit -> Frische -> Sicherung -> Vermerk ->
    Marke ab -> Gegenlesung -> Sitzungslesung -> rm (ohne Gewalt) -> branch -D nach frischem ls-remote."""
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    fetch, vorpruefung = w.pos("git", "fetch", "origin"), w.pos("orca", "agent", "list")
    sauber, frische = w.pos("git", "status"), w.pos("git", "log")
    push, vermerk = w.pos("git", "push"), w.pos("gh", "issue", "comment")
    marke = w.pos("gh", "issue", "edit")
    gegenlesung = w.pos("gh", "issue", "view", NR, "--json", "labels")
    sitzungslesung = w.pos("sitzungen", ab=gegenlesung)
    rm = w.pos("orca", "worktree", "rm")
    frisch = w.pos("git", "ls-remote", ab=rm)
    loeschen = w.pos("git", "branch", "-D", ab=rm)
    assert (fetch < vorpruefung < sauber < frische < push < vermerk < marke < gegenlesung
            < sitzungslesung < rm < frisch < loeschen)
    assert not w.hat("gh", "issue", "close"), "ruhen schliesst nie"
    rm_aufruf = w.verlauf[rm]
    assert "--force" not in rm_aufruf and "--delete-branch" not in rm_aufruf, rm_aufruf
    assert w.state == "OPEN" and "ruht · Ticket offen" in out, out


def test_t02(w, capsys):
    """Ohne --hans-wort, leeres Wort, --ticket 0 -> Exit 2, null Aufrufe."""
    for argv in (["ruhen", "--ticket", NR], ["ruhen", "--ticket", NR, "--hans-wort", "  "],
                 ["ruhen", "--ticket", "0", "--hans-wort", "ruhen"]):
        with pytest.raises(SystemExit) as exc:
            ot.main(argv, naht=w)
        assert exc.value.code == 2, argv
    capsys.readouterr()
    assert w.verlauf == []


def test_t03(w, capsys):
    """Rolle `ticket` -> nur Chef oder Mini, null Aufrufe an Git/gh/Orca."""
    (w.caller / "Auftrag.md").write_text("## Rolle\nTicket-Sitzung: Test\n", encoding="utf-8")
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "nur Manager oder Planer" in out, out
    assert w.wirkungen() == [] and w.labels == {"laeuft"} and w.target.exists()   # Wirkungsaufrufe, nicht Lesungen


def test_t04(w, capsys):
    """Ticket CLOSED -> Abbruch, null Wirkungsaufrufe."""
    w.state = "CLOSED"
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Ticket zu; ruhen nur für offene Tickets" in out, out
    assert w.wirkungen() == [] and w.target.exists()


def test_t05(w, capsys):
    """Keine Stand-Notiz: nur ein Kommentar OHNE Stand-Kopf in der ersten Zeile (auch wenn `## Stand` spaeter
    im Kommentar oder im Ticket-Text steht) -> Abbruch, nichts geaendert."""
    w.kommentare.clear()
    w.kommentare.append({"body": "Notiz\n## Stand\nvorn fehlt der Kopf", "createdAt": iso(time.time() + 99),
                         "url": "https://example.invalid/x"})
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "keine Stand-Notiz am Ticket" in out, out
    assert w.wirkungen() == [] and w.labels == {"laeuft"}


def test_t06(tmp_path, monkeypatch, capsys):
    """Stand-Notiz aelter als ein Commit des Zweigs -> `älter als 1 Commits`; Notiz juenger -> weiter."""
    jetzt = time.time()
    alt = welt_neu(tmp_path, monkeypatch, "alt", notiz=False)
    alt.stand_notiz(jetzt + 3600)
    commit_mit_zeit(alt, jetzt + 7200, monkeypatch)
    rc, out = ruhen_lauf(alt, capsys)
    assert rc == 1 and "älter als 1 Commits" in out, out
    assert alt.wirkungen() == [] and alt.target.exists()
    neu = welt_neu(tmp_path, monkeypatch, "neu", notiz=False)
    neu.stand_notiz(jetzt + 10800)
    commit_mit_zeit(neu, jetzt + 7200, monkeypatch)
    rc, out = ruhen_lauf(neu, capsys)
    assert rc == 0, out


@pytest.mark.parametrize("zustand", ["working", "blocked", "waiting"])
def test_t07(w, capsys, zustand):
    """Sitzung arbeitet bei der Vorpruefung -> KindArbeitet, null Schreibaufrufe."""
    w.sitzungen[ot.norm(w.target)] = sitzung(zustand)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Kind arbeitet wieder" in out, out
    assert w.wirkungen() == [] and w.labels == {"laeuft"} and w.target.exists()


def test_t08(w, capsys, monkeypatch):
    """Sitzung wird zwischen Marke-ab und rm aktiv -> Marke wieder gesetzt, kein rm, Exit 1."""
    w.sitzungen_folge[ot.norm(w.target)] = [[], sitzung("working")]
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Marke wieder gesetzt" in out, out
    assert ("gh", "issue", "edit", NR, "--add-label", "laeuft") in w.effects
    assert w.labels == {"laeuft"}
    assert not w.hat("orca", "worktree", "rm") and w.target.exists()
    # Runde 1, Befund 2: Kopfbindung W4 auch bei SAUBEREM Ordner. Gefangener Fehler: ein Commit nach der
    # Sicherung (Sitzung bei W3 untaetig) wird nicht gegen den gesicherten Kopf geprueft -> Ordner geraeumt.
    b = welt_neu(w.target.parent.parent, monkeypatch, "kopf")
    echt = b.terminale_im

    def terminale_mit_commit(ordner):
        _git(b.target, "commit", "--allow-empty", "-qm", "nach-sicherung")
        return echt(ordner)
    b.terminale_im = terminale_mit_commit
    rc, out = ruhen_lauf(b, capsys)
    assert rc == 1 and "HEAD seit der Sicherung bewegt" in out, out
    assert not b.hat("orca", "worktree", "rm") and b.target.exists()


def test_t09(tmp_path, monkeypatch, capsys, handgriffe):
    """`?? entwurf.md` -> Abbruch vor jedem Schreibaufruf, keine Handgriff-Zeile; unbekannte ignorierte Datei
    `plan/_runtime/x.json` -> Abbruch plus Handgriff-Zeile."""
    a = welt_neu(tmp_path, monkeypatch, "a")
    (a.target / "entwurf.md").write_text("offen\n", encoding="utf-8")
    rc, out = ruhen_lauf(a, capsys)
    assert rc == 1 and "entwurf.md" in out and "erst einchecken und wiederholen" in out, out
    assert a.wirkungen() == [] and handgriffe == []
    b = welt_neu(tmp_path, monkeypatch, "b")
    with (b.haupt / ".git" / "info" / "exclude").open("a", encoding="utf-8") as f:
        f.write("plan/_runtime/\n")
    (b.target / "plan" / "_runtime").mkdir(parents=True)
    (b.target / "plan" / "_runtime" / "x.json").write_text("{}", encoding="utf-8")
    rc, out = ruhen_lauf(b, capsys)
    assert rc == 1 and "x.json" in out, out
    assert b.wirkungen() == [] and (b.target / "plan" / "_runtime" / "x.json").exists()
    assert len(handgriffe) == 1 and "einchecken oder als Wegwerf freigeben" in " ".join(handgriffe[0])


def test_t10(w, capsys):
    """Push scheitert -> Sicherung nicht belegt; kein Kommentar, keine Marken-Aenderung, kein rm."""
    w.push_fehler = True
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Sicherung nicht belegt" in out, out
    assert w.wirkungen(push=False) == [] and w.labels == {"laeuft"} and w.target.exists()
    assert w.remote_kopf() is None
    assert not w.hat("gh", "issue", "comment") and not w.hat("gh", "issue", "edit")


def test_t11(w, capsys, monkeypatch):
    """Marke-Abnahme scheitert (Gegenlesung zeigt `laeuft`) -> Abbruch, kein rm."""
    w.marke_haftet = True
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Marke nicht abgenommen" in out, out
    assert not w.hat("orca", "worktree", "rm") and w.target.exists()
    # Runde 2: schemawidrige Gegenlesung (`labels` ist kein Array) gilt NICHT als belegte Abwesenheit.
    s = welt_neu(w.target.parent.parent, monkeypatch, "schema")
    orig = s.gh

    def gh(*args):
        if args[:2] == ("issue", "edit") and "--remove-label" in args:
            s.labels_roh = {}                 # ab jetzt liefert die Gegenlesung ein Objekt statt einer Liste
        return orig(*args)
    s.gh = gh
    rc, out = ruhen_lauf(s, capsys)
    assert rc == 1 and "Marke nicht abgenommen" in out and "unlesbar" in out, out
    assert not s.hat("orca", "worktree", "rm") and s.target.exists()


def test_t12(tmp_path, monkeypatch, capsys):
    """Marke fehlt schon (Altbestand) -> kein `issue edit`, Lauf geht weiter."""
    w = welt_neu(tmp_path, monkeypatch, marke=False)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert not w.hat("gh", "issue", "edit")
    assert not w.target.exists()


def test_t13(w, capsys, monkeypatch):
    """Werkstueck vorhanden -> Abbruch, nichts geaendert."""
    monkeypatch.setattr(ot, "werkstuecke_finden", lambda *a, **k: ["werkstueck"])
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Werkstueck vorhanden" in out, out
    assert w.wirkungen() == [] and w.target.exists()


def test_t14(w, capsys):
    """Orca-Eintrag fehlt bei vorhandenem Ordner -> Abbruch, nichts geaendert."""
    w.entry = False
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Orca-Eintrag fehlt" in out, out
    assert w.wirkungen() == [] and w.target.exists()


def test_t15(w, capsys):
    """Echtes Git: Zweig nur lokal -> Push, Remote-Kopf gleich lokal, danach lokaler Zweig weg."""
    assert w.remote_kopf() is None
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert w.remote_kopf() == w.kopf
    assert w.lokale_zweige() == "" and not w.target.exists()
    assert len(w.git_aufrufe("push")) == 1


def test_t16(w, capsys):
    """Plan-Widerspruch T16 <-> T31 (Fassung 3): `origin weiter als lokal` ist seit P9a KEIN Abbruch mehr
    (T31). Was bleibt: ein origin-Kopf, der vom lokalen abweicht (kein Vorfahr), bricht ab, nichts wird
    gepusht, nichts geraeumt. Gefangener Fehler: Vorfahr-Gleichheit nicht verlangen."""
    _git(w.target, "checkout", "-qb", "anders", "origin/main")
    _git(w.target, "commit", "--allow-empty", "-qm", "anders")
    _git(w.target, "push", "-q", "origin", f"anders:refs/heads/{ZWEIG}")
    _git(w.target, "checkout", "-q", ZWEIG)
    fremd = w.remote_kopf()
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 1 and "Sicherung nicht belegt" in out and "weicht ab" in out, out
    assert w.git_aufrufe("push") == [] and w.remote_kopf() == fremd
    assert w.wirkungen() == [] and w.target.exists()


# ---------------------------------------------------------------------------------------------- E3: ordnerlos
def test_t17(w, capsys, monkeypatch):
    """Ordnerlos, lokaler Zweig, Ticket OPEN, Notiz da -> Sicherung, Vermerk, Marke ab, Zweig weg, Ticket offen."""
    # V7-Begruendung (Schluss-Audit 36dd6fb250e6, gc-r1-s1-v1-1): ein ordnerloses Ticket ohne jeden Weg-Beleg bricht jetzt laut ab;
    # dieser Test prueft den Alt-Weg des Parkens, nicht die Weg-Erkennung: Befund `alt` vorgegeben.
    monkeypatch.setattr(ot, "weg_erkennen", lambda naht, nr, ordner=None: "alt")
    w.ordner_von_hand_loeschen()
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert w.remote_kopf() == w.kopf and len(w.git_aufrufe("push")) == 1
    assert len([k for k in w.kommentare if k["body"].startswith("<!-- ks-ruht")]) == 1
    assert w.labels == set() and w.lokale_zweige() == "" and w.state == "OPEN"
    assert not w.hat("gh", "issue", "close")
    # Runde 1, Befund 1: arbeitende Sitzung am Resteintrag -> Abbruch VOR Push, Vermerk und Marken-Aenderung.
    b = welt_neu(w.target.parent.parent, monkeypatch, "arbeit")
    b.ordner_von_hand_loeschen()
    b.entry = True                          # Orca listet den Resteintrag noch
    b.sitzungen[ot.norm(b.target)] = sitzung("working")
    rc, out = ruhen_lauf(b, capsys)
    assert rc == 1 and "Kind arbeitet wieder" in out, out
    assert b.wirkungen() == [] and b.labels == {"laeuft"} and b.remote_kopf() is None


def test_t18(tmp_path, monkeypatch, capsys):
    """Fortsetzung: Vermerk da, Marke ab, Ordner weg, lokaler Zweig da -> kein zweiter Kommentar, frische
    Pruefung, `branch -D`, Zusatz `Fortsetzung`."""
    w = welt_neu(tmp_path, monkeypatch, gepusht=True, marke=False)
    w.vermerk()
    w.ordner_von_hand_loeschen()
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and "Fortsetzung" in out, out
    assert not w.hat("gh", "issue", "comment"), "kein zweiter Vermerk"
    assert w.hat("git", "ls-remote") and w.hat("git", "branch", "-D", ZWEIG)
    assert w.lokale_zweige() == ""


def test_t19(w, capsys):
    """Nichts mehr da -> Exit 0 `ruht schon`, null Schreibaufrufe."""
    assert ruhen_lauf(w, capsys)[0] == 0
    vorher = len(w.effects)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and f"#{NR}: ruht schon" in out, out
    assert len(w.effects) == vorher and len(w.git_aufrufe("push")) == 1
    # Runde 2: Remote-Zweig inzwischen gelandet und auf origin entfernt -> weiter `ruht schon`, kein zweiter Vermerk.
    _git(w.remote, "branch", "-D", ZWEIG)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and f"#{NR}: ruht schon" in out, out
    assert len(w.effects) == vorher


def test_t20(tmp_path, monkeypatch, capsys, handgriffe):
    """Nur Orca-Eintrag ohne Ordner -> Nachweis erfuellt -> rm ohne Gewalt, Gegenlesung; Orca verweigert ->
    Handgriff-Zeile, Exit 1."""
    def nur_eintrag(name):
        s = welt_neu(tmp_path, monkeypatch, name, gepusht=True, marke=False)
        s.vermerk()
        s.ordner_von_hand_loeschen()
        _git(s.haupt, "branch", "-D", ZWEIG)
        s.entry = True                      # Orca listet den Eintrag noch (Pfad existiert nicht)
        return s
    ok = nur_eintrag("ok")
    rc, out = ruhen_lauf(ok, capsys)
    assert rc == 0, out
    rm = [e for e in ok.effects if e[0] == "orca"]
    assert len(rm) == 1 and "--force" not in rm[0] and "--delete-branch" not in rm[0] and ok.entry is False
    nein = nur_eintrag("nein")
    nein.rm_verweigert = True
    rc, out = ruhen_lauf(nein, capsys)
    assert rc == 1 and "Orca verweigert rm" in out, out
    assert len(handgriffe) == 1 and "orca worktree rm --worktree id:" in " ".join(handgriffe[0])
    assert nein.entry is True


def test_t21(tmp_path, monkeypatch, capsys):
    """Registriert, Pfad fehlt -> `git worktree remove --force <pfad>` nur fuer diesen Pfad, nie `prune`."""
    w = welt_neu(tmp_path, monkeypatch, gepusht=True)
    import shutil
    shutil.rmtree(w.target)                 # Ordner von Hand weg, Git fuehrt ihn noch (prunable)
    # V7-Begruendung (Schluss-Audit 36dd6fb250e6, gc-r1-s1-v1-1): ohne Weg-Beleg bricht das ordnerlose `ruhen` jetzt laut ab;
    # dieser Teil prueft das Austragen des Alt-Weg-Ordners, nicht die Weg-Erkennung: Befund `alt` vorgegeben (nur fuer diesen Lauf).
    echter_weg = ot.weg_erkennen
    monkeypatch.setattr(ot, "weg_erkennen", lambda naht, nr, ordner=None: "alt")
    rc, out = ruhen_lauf(w, capsys)
    monkeypatch.setattr(ot, "weg_erkennen", echter_weg)
    assert rc == 0, out
    entfernen = [a for a in w.git_log if a[:2] == ("worktree", "remove")]
    assert entfernen == [("worktree", "remove", "--force", str(w.target))], entfernen
    assert not [a for a in w.git_log if a[:2] == ("worktree", "prune")]
    assert w.labels == set() and w.entry is False
    # Runde 2 (P2): ks-bau-Eintrag mit fehlendem Pfad -> Abbruch VOR jeder Wirkung (kein Vermerk, keine Marken-Aenderung).
    import dataclasses
    k = welt_neu(tmp_path, monkeypatch, "ksbau")
    shutil.rmtree(k.target)                 # Git fuehrt den Eintrag noch (prunable)
    echt = ot.worktrees
    # V7 (#5280, Runde 2, cr-7): `worktrees()` nimmt jetzt `nr=` (Weg-Erkennung bei unlesbarem Klon); der Fake reicht es durch.
    monkeypatch.setattr(ot, "worktrees", lambda naht, **kw: [dataclasses.replace(z, repo="r") for z in echt(naht, **kw)])
    rc, out = ruhen_lauf(k, capsys)
    # V7 (B'7.3b (e), #5280): die Sperre "kommt mit B'5" entfaellt; der ks-bau-Weg bricht hier vor jeder Wirkung an
    # der fehlenden Papier-/Klon-Grundkopie dieser Test-Welt ab (Grund geaendert, Aussage "nichts geaendert" gleich).
    assert rc == 1 and "nichts geändert" in out, out
    assert k.wirkungen() == [] and k.labels == {"laeuft"}


def test_t22(tmp_path, monkeypatch, capsys):
    """Nur Remote-Zweig, kein lokaler -> Form `Remote-Zweig existiert`, kein Push."""
    w = welt_neu(tmp_path, monkeypatch, gepusht=True)
    # V7-Begruendung (Schluss-Audit 36dd6fb250e6, gc-r1-s1-v1-1): wie in test_t17: Befund `alt` vorgegeben, die Weg-Erkennung ist hier nicht der Gegenstand.
    monkeypatch.setattr(ot, "weg_erkennen", lambda naht, nr, ordner=None: "alt")
    w.ordner_von_hand_loeschen()
    _git(w.haupt, "branch", "-D", ZWEIG)
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert w.git_aufrufe("push") == [] and w.remote_kopf() == w.kopf
    assert f"{ZWEIG}@{w.kopf[:12]}" in out
    assert any(k["body"].startswith(f"<!-- ks-ruht #{NR} {ZWEIG}@{w.kopf} -->") for k in w.kommentare)


# ---------------------------------------------------------------------------------------------- E4: `auf`
def auf_welt(tmp_path, monkeypatch):
    tmp_path.mkdir(parents=True, exist_ok=True)
    w = FakeAuf(tmp_path, monkeypatch)
    monkeypatch.setenv("KS_TICKET_WEG", "alt")   # V7 (B′7.3 (c)): Alt-Weg ausdruecklich; die Vorgabe ist jetzt `ks-bau`
    return w


def creates(w):
    return [c for c in w.log if c[:3] == ("orca", "worktree", "create")]


def gestartet(w):
    return any(c[:3] == ("orca", "agent", "launch") for c in w.log) or any(c[0] == "marke" for c in w.log)


GESICHERT = "ticket/2700-x"
SHA = "d" * 40


def test_t23(tmp_path, monkeypatch):
    """`auf <nr>` ohne Ordner, genau ein origin/ticket/<nr>-x -> create mit --branch und --base-branch auf diesen Zweig."""
    w = auf_welt(tmp_path, monkeypatch)
    w.remote_zweige = {GESICHERT: SHA}
    assert ot.main(["auf", "2700"], naht=w) == 0
    (create,) = creates(w)
    assert create[create.index("--branch") + 1] == GESICHERT
    assert create[create.index("--base-branch") + 1] == "origin/" + GESICHERT
    assert any(c[:3] == ("orca", "agent", "launch") for c in w.log) and ("marke", "2700") in w.log
    # Runde 2: Worker (`--ohne-start`) nimmt denselben gesicherten Zweig als Basis (E4 (a)-(c) gelten auch dort).
    v = auf_welt(tmp_path / "worker", monkeypatch)
    v.remote_zweige = {GESICHERT: SHA}
    ot.main(["auf", "2700", "--starter", "orca_session_id:x", "--ohne-start"], naht=v)
    (create,) = creates(v)
    assert create[create.index("--branch") + 1] == GESICHERT
    assert create[create.index("--base-branch") + 1] == "origin/" + GESICHERT


def test_t24(tmp_path, monkeypatch, capsys):
    """Kopf oder Zweig-Name im neuen Ordner weicht ab (Suffix) -> Abbruch vor sitzung_starten, keine Marke, kein Launch."""
    for abweichung in ({"ist_zweig": GESICHERT + "-2"}, {"ist_kopf": "f" * 40}):
        w = auf_welt(tmp_path / ("w" + next(iter(abweichung))), monkeypatch)
        w.remote_zweige = {GESICHERT: SHA}
        for k, v in abweichung.items():
            setattr(w, k, v)
        assert ot.main(["auf", "2700"], naht=w) == 1
        assert "Zweig oder Kopf weicht ab" in capsys.readouterr().err
        assert not gestartet(w) and len(creates(w)) == 1


def test_t24b(tmp_path, monkeypatch, capsys):
    """T24, danach identischer Aufruf: der stehengebliebene Ordner (Zweig -2, Ruhe-Vermerk, ein Remote-Zweig)
    laeuft in den Vorhanden-Zweig -> Abbruch `weicht vom gesicherten Zweig ab`, kein Start; ebenso Zweig-Name
    gleich, Kopf enthaelt den Remote-Kopf nicht."""
    w = auf_welt(tmp_path, monkeypatch)
    w.remote_zweige = {GESICHERT: SHA}
    w.ist_zweig = GESICHERT + "-2"
    assert ot.main(["auf", "2700"], naht=w) == 1
    capsys.readouterr()
    w.ruhe_vermerk = True
    w.ist_zweig = None
    w.ziele = [(pfad, GESICHERT + "-2") for pfad, _ in w.ziele]      # der Ordner traegt den Suffix-Zweig
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "weicht vom gesicherten Zweig ab" in err and "ruhen --ticket 2700" in err, err
    assert not gestartet(w) and len(creates(w)) == 1
    # Zweig-Name gleich, aber der Kopf enthaelt den Remote-Kopf nicht (z. B. Kopf aus origin/main)
    w2 = auf_welt(tmp_path / "zwei", monkeypatch)
    w2.ruhe_vermerk = True
    w2.remote_zweige = {GESICHERT: SHA}
    ordner = w2.basis_dir / "2700"
    ordner.mkdir(parents=True)
    w2.ziele = [(ordner, GESICHERT)]
    w2.ordner_enthaelt_remote = 1
    assert ot.main(["auf", "2700"], naht=w2) == 1
    assert "weicht vom gesicherten Zweig ab" in capsys.readouterr().err
    assert not gestartet(w2) and creates(w2) == []


def test_t24c(tmp_path, monkeypatch):
    """Regression (d): vorhandener Ordner mit Ruhe-Vermerk, Zweig gleich, Kopf VOR dem Remote-Kopf -> Start wie
    heute (Vergleich gegen den Remote-Kopf, nicht gegen die SHA im Vermerk); ohne Vermerk kein ls-remote."""
    w = auf_welt(tmp_path, monkeypatch)
    w.ruhe_vermerk = True
    w.remote_zweige = {GESICHERT: SHA}
    ordner = w.basis_dir / "2700"
    ordner.mkdir(parents=True)
    w.ziele = [(ordner, GESICHERT)]
    assert ot.main(["auf", "2700"], naht=w) == 0
    assert any(c[:3] == ("orca", "agent", "launch") for c in w.log) and creates(w) == []
    ohne = auf_welt(tmp_path / "ohne", monkeypatch)
    ohne.remote_zweige = {GESICHERT: SHA}
    o2 = ohne.basis_dir / "2700"
    o2.mkdir(parents=True)
    ohne.ziele = [(o2, GESICHERT)]
    assert ot.main(["auf", "2700"], naht=ohne) == 0
    assert not any(c[:3] == ("git", "ls-remote", "--heads") for c in ohne.calls)


def test_t25(tmp_path, monkeypatch, capsys):
    """Zwei Remote-Zweige -> Abbruch, kein create."""
    w = auf_welt(tmp_path, monkeypatch)
    w.remote_zweige = {GESICHERT: SHA, "ticket/2700-y": "e" * 40}
    assert ot.main(["auf", "2700"], naht=w) == 1
    assert "mehrere gesicherte Zweige" in capsys.readouterr().err
    assert creates(w) == []


def test_t26(tmp_path, monkeypatch, capsys):
    """Lokaler Ticket-Zweig ohne Ordner -> Abbruch mit Verweis auf `ruhen`, kein create."""
    w = auf_welt(tmp_path, monkeypatch)
    w.lokale_ticket_zweige = ["ticket/2700-lokal"]
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "ruhen --ticket 2700" in err and "nichts angelegt" in err, err
    assert creates(w) == []


def test_t27(tmp_path, monkeypatch):
    """Regression: kein Remote-Zweig -> `auf` wie heute (kurzname, origin/main); vorhandener Ordner -> unveraendert."""
    w = auf_welt(tmp_path, monkeypatch)
    assert ot.main(["auf", "2700"], naht=w) == 0
    (create,) = creates(w)
    assert create[create.index("--branch") + 1] == "ticket/2700-neuer-bau-test"
    assert create[create.index("--base-branch") + 1] == "origin/main"
    assert ot.main(["auf", "2700"], naht=w) == 0           # Ordner steht jetzt: unveraendert
    assert len(creates(w)) == 1
    # V7 (B′7.3b (b), Ticket #5280): der erste Lauf (ohne Ordner) fragt origin zweimal, einmal fuer die Weg-Erkennung
    # (`weg_von()`, Papier-Repo) und einmal fuer den gesicherten Zweig (`ruhe_zweig_suchen()`); der zweite Lauf
    # (Ordner steht) liest nur die Herkunft des Ordners und fragt origin nicht. Die Aussage "nur der erste Lauf sucht"
    # bleibt, die Zahl ist von 1 auf 2 gestiegen.
    assert sum(c[:4] == ("git", "ls-remote", "--heads", "origin") for c in w.calls) == 2, "nur der erste Lauf sucht"


def test_t28(tmp_path, monkeypatch):
    """Regression: `verworfen_vorpruefung()` ohne Schalter ruft das Praxis-Tor wie heute; mit `praxis=False` nicht."""
    f = Fake(tmp_path, monkeypatch)
    aufrufe = []
    monkeypatch.setattr(ot, "praxis_freigabe", lambda *a, **k: aufrufe.append(a) or (True, "Tor"))
    ziel = ot.Ziel(f.target, f.zweig)
    assert ot.verworfen_vorpruefung(f, ziel, "2118") == "Tor" and len(aufrufe) == 1
    ot.verworfen_vorpruefung(f, ziel, "2118", praxis=False)
    assert len(aufrufe) == 1


def test_t29(tmp_path, monkeypatch, capsys):
    """`auf <nr>`: Git fuehrt den Ordner noch, Pfad fehlt -> Abbruch `Git führt den Ordner ... noch` mit Verweis
    auf `ruhen`; kein create, kein `worktree remove`, kein `prune`, kein `rev-parse` im fehlenden Pfad."""
    w = auf_welt(tmp_path, monkeypatch)
    fehlt = w.basis_dir / "2700"
    w.ziele = [(fehlt, GESICHERT)]
    assert ot.main(["auf", "2700"], naht=w) == 1
    err = capsys.readouterr().err
    assert "Git führt den Ordner" in err and "ruhen --ticket 2700" in err, err
    assert creates(w) == [] and not gestartet(w)
    assert not [c for c in w.calls if c[:3] in (("git", "worktree", "remove"), ("git", "worktree", "prune"))]
    assert not any(c[0] == "git" and str(fehlt) in str(c) for c in w.calls)


# ---------------------------------------------------------------------------------------------- Nachtrag T30/T31
def test_t30(tmp_path, monkeypatch, capsys):
    """`ruhen` am von T24 abgewiesenen Ordner (Zweig `-2` auf dem gesicherten Kopf, Vermerk da, keine Marke):
    kein Push, kein zweiter Remote-Zweig, kein zweiter Vermerk, kein issue edit, rm, `branch -D` erst nach
    frischem Beleg gegen den gesicherten Zweig, Exit 0."""
    w = welt_neu(tmp_path, monkeypatch, gepusht=True, marke=False)
    zwei = ZWEIG + "-2"
    _git(w.target, "branch", "-m", ZWEIG, zwei)
    w.zweig = zwei
    w.vermerk()
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0, out
    assert w.git_aufrufe("push") == []
    assert [z for z in w.remote_zweige() if z.startswith("ticket/")] == [ZWEIG]
    assert not w.hat("gh", "issue", "comment") and not w.hat("gh", "issue", "edit")
    rm = w.pos("orca", "worktree", "rm")
    assert w.pos("git", "ls-remote", ab=rm) < w.pos("git", "branch", "-D", zwei, ab=rm)
    assert _git(w.haupt, "branch", "--list", zwei) == ""
    assert not w.target.exists()


def test_t31(w, capsys):
    """Echtes Git: lokaler Ticket-Zweig ist Vorfahr des Remote-Kopfs gleichen Namens -> kein Push, kein Abbruch
    `origin ist weiter als lokal`, lokaler Zweig nach Beleg weg, Remote-Kopf unveraendert."""
    _git(w.target, "push", "-q", "origin", ZWEIG)
    _git(w.target, "commit", "--allow-empty", "-qm", "weiter")
    _git(w.target, "push", "-q", "origin", ZWEIG)
    weiter = w.remote_kopf()
    _git(w.target, "reset", "-q", "--hard", "HEAD~1")
    rc, out = ruhen_lauf(w, capsys)
    assert rc == 0 and "weiter als lokal" not in out, out
    assert w.git_aufrufe("push") == [] and w.remote_kopf() == weiter
    assert w.lokale_zweige() == "" and not w.target.exists()
