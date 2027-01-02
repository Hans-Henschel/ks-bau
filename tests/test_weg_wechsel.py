"""W-KSBAU-6 B'8.2p: ein geruhtes Ticket des alten Wegs ausdruecklich auf `ks-bau` heben.

Echter Ablauf `auf` mit echten Mini-Repos (bare `ks-bau` und `kalter-stern`, Klon, Papier-Hauptordner); ersetzt
sind nur Orca (`worktree create` fuehrt dabei ein echtes `git worktree add` aus) und gh.
Testgrenze: faengt falschen Weg und verlorenen Papier-Stand; faengt nicht die echte Orca-App, andere Rechner und
den Wechsel an einem echten Planer-Ordner. Alles in tmp_path.
V5-Abweichung: kein `-n auto`-Probelauf, der Bauauftrag laesst die benannten Dateien nur seriell zu.
"""
import json
import re
from pathlib import Path

import pytest

import ticket_sitzung as ts
from scripts import orca_ticket as ot
from test_orca_ticket import FakeB2Auf
from test_wksbau6_b7_u3 import Welt, _bare, _g, _klonen

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Zweige, Arbeitsbaeume und ungelandete Commits sind nur an echtem Git belegt",
    zustaendig="W-KSBAU-6",
)

PAPIER_ZWEIG = "ticket/2700-alter-name"      # weicht bewusst vom Titel-Kurznamen ab


class WechselWelt(FakeB2Auf):
    """`auf` mit echtem Git in beiden Repos; Orca und gh bleiben Ersatz."""

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.zweig = PAPIER_ZWEIG
        for leer in (self.haupt, self.klon):                     # die leeren `.git` der Basis durch Klone ersetzen
            (leer / ".git").rmdir()
            leer.rmdir()
        _klonen(_bare(tmp_path, "ks-bau"), self.klon)
        _klonen(_bare(tmp_path, "kalter-stern"), self.haupt)
        # Schalter bewusst auf `alt`: `--weg` liest die Umgebung nicht.
        monkeypatch.setenv("KS_TICKET_WEG", "alt")
        monkeypatch.setattr(ts, "git", self.legacy_git)

    prozess = ot.Naht.prozess
    je_ordner = None                             # {Ordner: Sitzungen}; None: `laufende` gilt fuer jeden Ordner

    def sitzungen_im(self, ordner):
        alle = super().sitzungen_im(ordner)
        return alle if self.je_ordner is None else list(self.je_ordner.get(Path(ordner), []))

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,), **kw):
        cwd = self.haupt if Path(cwd) == Path(ot.ROOT) else Path(cwd)
        ergebnis = ot.Naht.git(self, *args, cwd=cwd, erlaubt=erlaubt, **kw)
        if args[:2] == ("worktree", "add"):
            ziel = Path(args[4] if args[2] == "-b" else args[2])
            self.kinder[ziel] = {"id": "kind::" + str(ziel), "path": str(ziel), "branch": "refs/heads/" + self.zweig,
                                 "repoId": self.repo_id(self.haupt), "childWorktreeIds": [], "parentWorktreeId": None}
        return ergebnis

    def orca(self, *args):
        if args[:2] != ("worktree", "create"):
            return super().orca(*args)
        self.log.append(("orca", *args))
        ordner = self.basis_dir / args[args.index("--name") + 1]
        zweig = args[args.index("--branch") + 1]
        basis = args[args.index("--base-branch") + 1]
        # Wie gemessen: ein lokaler Zweig auf dem Basis-Commit wird ausgecheckt, sonst neu angelegt.
        steht = _g(self.klon, "for-each-ref", "--format=%(objectname)", f"refs/heads/{zweig}").strip()
        if steht == _g(self.klon, "rev-parse", basis).strip():
            _g(self.klon, "worktree", "add", str(ordner), zweig)
        else:
            _g(self.klon, "worktree", "add", "-b", zweig, str(ordner), basis)
        self.ziele.append((ordner, zweig))
        self.kind_eltern = None
        return {"worktree": {"path": str(ordner)}}

    def werkstueck_pfad(self, projekt, nr):
        return self.ablage / projekt / str(nr)

    def weg_kommentare(self, nr):
        return [{"body": "<!-- ks-ruht #%s %s@%s -->\nRuhen" % (nr, PAPIER_ZWEIG, "a" * 40),
                 "createdAt": "2026-12-16T10:00:00Z"}]

    def angelegt_worden(self):
        return any(c[:3] == ("orca", "worktree", "create") for c in self.log)


def _commit(repo, datei):
    (repo / datei).write_text(datei, encoding="utf-8")
    _g(repo, "add", datei)
    _g(repo, "commit", "-m", datei)
    return _g(repo, "rev-parse", "HEAD").strip()


def _zweig(repo, lage, stamm):
    """Ticket-Zweig in einem Repo; Rueckgabe: (erwarteter Kopf, Dateien, die im Ordner stehen muessen)."""
    erste, spaeter = stamm + ".txt", stamm + "-spaeter.txt"
    _g(repo, "checkout", "-b", PAPIER_ZWEIG)
    kopf, dateien = _commit(repo, erste), [erste]
    if lage != "nur-lokal":
        _g(repo, "push", "origin", PAPIER_ZWEIG)
    if lage in ("lokal-voraus", "origin-voraus"):
        kopf, dateien = _commit(repo, spaeter), [erste, spaeter]
    if lage == "origin-voraus":
        _g(repo, "push", "origin", PAPIER_ZWEIG)
        _g(repo, "reset", "--hard", "HEAD~1")
    _g(repo, "checkout", "main")
    if lage == "nur-origin":
        _g(repo, "branch", "-D", PAPIER_ZWEIG)
    return kopf, dateien


def _papier_zweig(w, lage):
    return _zweig(w.haupt, lage, "papier")


@pytest.mark.parametrize("lage", ["nur-origin", "nur-lokal", "lokal-voraus", "origin-voraus"])
def test_auf_weg_ks_bau_hebt_geruhtes_alt_ticket(tmp_path, monkeypatch, lage):
    """Gefangener Fehler: der Zweig auf origin haelt das Ticket auf `alt`, oder der Inhalt des vorhandenen
    Papier-Zweigs fehlt im neuen Papier-Ordner."""
    w = WechselWelt(tmp_path, monkeypatch)
    kopf, dateien = _papier_zweig(w, lage)

    assert ot.main(["auf", "2700", "--weg", "ks-bau"], naht=w) == 0

    code, papier = w.basis_dir / "2700", w.ablage / "kalter-stern" / "2700"
    assert _g(code, "rev-parse", "--abbrev-ref", "HEAD").strip() == PAPIER_ZWEIG
    assert _g(code, "remote", "get-url", "origin").strip().endswith("ks-bau.git")
    assert not (code / "papier.txt").exists()
    assert _g(papier, "rev-parse", "--abbrev-ref", "HEAD").strip() == PAPIER_ZWEIG
    assert _g(papier, "rev-parse", "HEAD").strip() == kopf
    assert all((papier / d).is_file() for d in dateien)
    assert w.unterlaeufe == []                                   # kein neuer Papier-Zweig ab origin/main


def _code_ordner_steht(w):
    (w.basis_dir / "2700").mkdir(parents=True)


def _papier_ordner_steht(w):
    (w.ablage / "kalter-stern" / "2700").mkdir(parents=True)


def _zweig_woanders_ausgecheckt(w):
    _g(w.haupt, "worktree", "add", str(w.ablage.parent / "woanders"), PAPIER_ZWEIG)


def _zweiter_zweig(w):
    _g(w.haupt, "branch", "ticket/2700-zweiter")


def _auseinander(w):
    _g(w.haupt, "checkout", PAPIER_ZWEIG)
    _commit(w.haupt, "fern.txt")
    _g(w.haupt, "push", "origin", PAPIER_ZWEIG)
    _g(w.haupt, "reset", "--hard", "HEAD~1")
    _commit(w.haupt, "lokal.txt")
    _g(w.haupt, "checkout", "main")


def _nichts(w):
    pass


AUF = ["auf", "2700", "--weg", "ks-bau"]


@pytest.mark.parametrize("vorher, argv, genannt", [
    (_code_ordner_steht, AUF, "ruhen --ticket 2700"),
    (_papier_ordner_steht, AUF, "ruhen --ticket 2700"),
    (_zweig_woanders_ausgecheckt, AUF, "woanders"),
    (_nichts, ["auf", "--titel", "Neu", "--eigenstaendig", "--weg", "ks-bau"], "--weg"),
    (_nichts, AUF + ["--rechner", "razer"], "--weg"),
    (_zweiter_zweig, AUF, "ticket/2700-zweiter"),
    (_auseinander, AUF, PAPIER_ZWEIG),
], ids=["code-ordner", "papier-ordner", "anderer-ordner", "titel", "rechner", "zwei-zweige", "auseinander"])
def test_auf_weg_wird_nur_im_geruhten_zustand_angenommen(tmp_path, monkeypatch, capsys, vorher, argv, genannt):
    """Gefangener Fehler: Wechsel trotz stehendem Ordner, bei neuem Ticket oder Fern-Start."""
    w = WechselWelt(tmp_path, monkeypatch)
    _papier_zweig(w, "lokal-voraus" if vorher is not _auseinander else "nur-lokal")
    vorher(w)
    zweige = [_g(r, "for-each-ref", "refs/heads") for r in (w.haupt, w.klon)]

    assert ot.main(argv, naht=w) != 0

    aus = capsys.readouterr()
    assert genannt in aus.out + aus.err, aus
    assert not w.angelegt_worden()
    assert not any(c[0] in ("ticket", "marke", "auftrag") for c in w.log if c[0] != "ticket" or "--titel" in argv)
    assert [_g(r, "for-each-ref", "refs/heads") for r in (w.haupt, w.klon)] == zweige


class SkriptInKsBau(WechselWelt):
    """Das Skript laeuft aus dem ks-bau-Repo: ROOT meint den Klon, nicht das Papier-Repo. Von Hand oder per
    `git worktree add` angelegte Code-Ordner fuehrt Orca wie im echten Betrieb."""

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,), **kw):
        cwd = self.klon if Path(cwd) == Path(ot.ROOT) else Path(cwd)
        ergebnis = ot.Naht.git(self, *args, cwd=cwd, erlaubt=erlaubt, **kw)
        if args[:2] == ("worktree", "add"):
            ziel = Path(args[4] if args[2] == "-b" else args[2])
            if cwd == self.klon:
                self.ziele.append((ziel, self.zweig))
            else:
                self.kinder[ziel] = {"id": "kind::" + str(ziel), "path": str(ziel),
                                     "branch": "refs/heads/" + self.zweig, "repoId": self.repo_id(self.haupt),
                                     "childWorktreeIds": [], "parentWorktreeId": None}
        return ergebnis


def _abbruch_beim_code_zweig(w):
    _g(w.klon, "branch", PAPIER_ZWEIG)


def _abbruch_beim_code_zweig_origin(w):
    _g(w.klon, "push", "origin", "main:refs/heads/" + PAPIER_ZWEIG)


def _abbruch_beim_code_ordner(w):
    ordner = w.basis_dir / "2700"
    _g(w.klon, "worktree", "add", "-b", PAPIER_ZWEIG, str(ordner))
    w.ziele.append((ordner, PAPIER_ZWEIG))


def _abbruch_beim_papier_ordner(w):
    ordner = w.ablage / "kalter-stern" / "2700"
    _g(w.haupt, "worktree", "add", str(ordner), PAPIER_ZWEIG)
    w.kinder[ordner] = {"id": "kind::" + str(ordner), "path": str(ordner), "branch": "refs/heads/" + PAPIER_ZWEIG,
                        "repoId": w.repo_id(w.haupt), "childWorktreeIds": [], "parentWorktreeId": None}


@pytest.mark.parametrize("abbruch", [_abbruch_beim_code_zweig, _abbruch_beim_code_zweig_origin,
                                     _abbruch_beim_code_ordner, _abbruch_beim_papier_ordner],
                         ids=["code-zweig", "code-zweig-origin", "code-ordner", "papier-ordner"])
def test_wechsel_nach_abbruch_wird_zu_ende_gefuehrt(tmp_path, monkeypatch, capsys, abbruch):
    """Gefangener Fehler: nach einem Abbruch bei Code-Zweig, Code-Ordner oder Papier-Ordner fuehrt kein Befehl
    weiter."""
    w = SkriptInKsBau(tmp_path, monkeypatch)
    kopf, dateien = _papier_zweig(w, "lokal-voraus")
    abbruch(w)
    zweige = _g(w.klon, "for-each-ref", "--format=%(refname)", "refs/heads").split()
    if abbruch in (_abbruch_beim_code_zweig, _abbruch_beim_code_zweig_origin):   # ohne `--weg`: nennt den Weg
        assert ot.main(["auf", "2700"], naht=w) != 0
        aus = capsys.readouterr()
        assert "auf 2700 --weg ks-bau" in aus.out + aus.err, aus

    assert ot.main(AUF, naht=w) == 0, capsys.readouterr()

    code, papier = w.basis_dir / "2700", w.ablage / "kalter-stern" / "2700"
    for ordner in (code, papier):
        assert _g(ordner, "rev-parse", "--abbrev-ref", "HEAD").strip() == PAPIER_ZWEIG
    assert _g(code, "remote", "get-url", "origin").strip().endswith("ks-bau.git")
    assert _g(papier, "rev-parse", "HEAD").strip() == kopf
    assert all((papier / d).is_file() for d in dateien)
    danach = _g(w.klon, "for-each-ref", "--format=%(refname)", "refs/heads").split()
    assert danach == sorted({*zweige, "refs/heads/" + PAPIER_ZWEIG})
    assert ot.main(AUF, naht=w) == 0, capsys.readouterr()        # vollstaendig: wie `auf <nr>`


def _papier_anderswo(w):
    _zweig_woanders_ausgecheckt(w)


def _papier_verwaist(w):
    _zweig_woanders_ausgecheckt(w)
    (w.ablage.parent / "woanders").rename(w.ablage.parent / "weggeschoben")


@pytest.mark.parametrize("vorher", [_papier_anderswo, _papier_verwaist], ids=["anderswo", "verwaist"])
def test_wechsel_liest_beide_repos_vor_jeder_wirkung(tmp_path, monkeypatch, capsys, vorher):
    """Gefangener Fehler: der Papier-Zweig ist anderswo registriert, der Code-Ordner entsteht trotzdem."""
    w = SkriptInKsBau(tmp_path, monkeypatch)
    _papier_zweig(w, "nur-lokal")
    vorher(w)

    assert ot.main(AUF, naht=w) != 0

    aus = capsys.readouterr()
    assert "woanders" in aus.out + aus.err, aus
    assert not w.angelegt_worden() and not (w.basis_dir / "2700").exists()
    _g(w.klon, "branch", PAPIER_ZWEIG)                       # hier fuehrte der Befehl mit `--weg` nicht weiter
    assert ot.main(["auf", "2700"], naht=w) != 0
    aus = capsys.readouterr()
    assert "--weg ks-bau" not in aus.out + aus.err, aus
    if vorher is _papier_verwaist:
        _verwaiste_am_eigenen_ort(w, capsys)


def _verwaiste_am_eigenen_ort(w, capsys):
    """Ordner am eigenen Code- und Papier-Ort von Hand weg, Git fuehrt sie noch: genau die genannten Befehle plus
    derselbe `auf` fuehren zum Endzustand, Zweige samt Commits bleiben."""
    _g(w.haupt, "worktree", "remove", str(w.ablage.parent / "woanders"))
    code, papier = w.basis_dir / "2700", w.ablage / "kalter-stern" / "2700"
    for repo, ordner in ((w.klon, code), (w.haupt, papier)):
        ordner.parent.mkdir(parents=True, exist_ok=True)
        _g(repo, "worktree", "add", str(ordner), PAPIER_ZWEIG)
        ordner.rename(ordner.parent.parent / (repo.name + "-von-hand-weg"))
    koepfe = [_koepfe(r) for r in (w.klon, w.haupt)]

    assert ot.main(AUF, naht=w) != 0

    aus = capsys.readouterr()
    text = aus.out + aus.err
    befehle = re.findall(r'git -C "([^"]+)" worktree remove "([^"]+)"', text)
    assert len(befehle) == 2 and "auf 2700 --weg ks-bau" in text, aus
    assert [_koepfe(r) for r in (w.klon, w.haupt)] == koepfe       # das Skript traegt selbst nichts aus
    assert all(str(o) in _g(r, "worktree", "list") or o.as_posix() in _g(r, "worktree", "list")
               for r, o in ((w.klon, code), (w.haupt, papier)))
    for repo, pfad in befehle:
        _g(Path(repo), "worktree", "remove", pfad)

    assert ot.main(AUF, naht=w) == 0, capsys.readouterr()

    for ordner in (code, papier):
        assert _g(ordner, "rev-parse", "--abbrev-ref", "HEAD").strip() == PAPIER_ZWEIG
    assert [_koepfe(r) for r in (w.klon, w.haupt)] == koepfe


def _vermerk(nr, zeit, ks_bau):
    paar = "ticket/%s-x@%s" % (nr, "a" * 40)
    paare = "%s ks-bau:%s" % (paar, paar) if ks_bau else paar
    eintrag = {"body": "<!-- ks-ruht #%s %s -->\nRuhen" % (nr, paare)}
    if zeit is not None:
        eintrag["createdAt"] = zeit
    return eintrag


def test_juengster_ruhe_vermerk_entscheidet(tmp_path, monkeypatch):
    """Gefangener Fehler: ein alter Vermerk macht das gewechselte Ticket beim naechsten ordnerlosen `auf`
    "nicht eindeutig"."""
    welt = Welt(tmp_path, monkeypatch)
    welt.zweig_im_klon("9650")
    welt.zweig_im_papier("9650")
    alt, neu = "2026-12-01T10:00:00Z", "2026-12-02T10:00:00Z"

    def weg(*vermerke):
        monkeypatch.setattr(ts, "_gh", lambda *a, **k: json.dumps({"labels": [], "comments": list(vermerke)}))
        return ts.weg_von("9650")

    # Zeitstempel entscheidet, nicht der Listenplatz.
    assert weg(_vermerk("9650", alt, False), _vermerk("9650", neu, True)) == "ks-bau"
    assert weg(_vermerk("9650", neu, True), _vermerk("9650", alt, False)) == "ks-bau"
    with pytest.raises(SystemExit):                              # juengster Vermerk widerspricht den Zweigen
        weg(_vermerk("9650", alt, True), _vermerk("9650", neu, False))
    with pytest.raises(SystemExit):                              # ohne Zeitstempel nicht entscheidbar
        weg(_vermerk("9650", None, True), _vermerk("9650", neu, True))


class Abbrechend(SkriptInKsBau):
    """Bricht einmal direkt NACH dem genannten wirkenden Schritt ab; `schritte` haelt die Reihenfolge fest."""

    bruch = None

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.schritte = []

    def _schritt(self, name):
        self.schritte.append(name)
        if self.bruch == name:
            self.bruch = None
            raise ot.Abbruch("eingespritzt nach " + name)

    def repo_id(self, pfad=None, *, anlegen=False):
        ergebnis = super().repo_id(pfad, anlegen=anlegen)
        if anlegen:
            self._schritt("anmeldung")
        return ergebnis

    def repo_sichtbar(self, repo_id):
        self.schritte.append("sichtbar")
        return False

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,), **kw):
        ergebnis = super().git(*args, cwd=cwd, erlaubt=erlaubt, **kw)
        code = self.basis_dir / "2700"
        if args[:2] == ("worktree", "add"):
            self._schritt("code" if Path(args[4] if args[2] == "-b" else args[2]) == code else "papier")
        if args[:2] == ("merge", "--ff-only"):
            self._schritt("vor-code" if Path(cwd) == code else "vor-papier")
        return ergebnis

    def orca(self, *args):
        ergebnis = super().orca(*args)
        if args[:2] == ("worktree", "create"):
            self._schritt("code")
        return ergebnis


def _koepfe(repo):
    zeilen = _g(repo, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads").splitlines()
    return dict(z.split() for z in zeilen)


@pytest.mark.parametrize("bruch", [None, "anmeldung", "code", "papier", "vor-code", "vor-papier"],
                         ids=["ungestoert", "anmeldung", "code-ordner", "papier-ordner", "vor-code", "vor-papier"])
@pytest.mark.parametrize("code_lage, papier_lage", [
    ("origin-voraus", "origin-voraus"), ("lokal-voraus", "lokal-voraus"), ("nur-origin", "origin-voraus"),
], ids=["origin-voraus", "lokal-voraus", "code-nur-origin"])
def test_wechsel_stellt_endzustand_her(tmp_path, monkeypatch, capsys, code_lage, papier_lage, bruch):
    """Gefangener Fehler: die Wiederholung meldet Erfolg, obwohl Commits, Ordner oder Orca-Sichtbarkeit fehlen."""
    w = Abbrechend(tmp_path, monkeypatch)
    soll = [_zweig(w.klon, code_lage, "code"), _zweig(w.haupt, papier_lage, "papier")]
    repos = (w.klon, w.haupt)
    vorher = [_koepfe(r) for r in repos]
    w.bruch = bruch

    if bruch is not None:
        assert ot.main(AUF, naht=w) != 0
        assert w.bruch is None, w.schritte                      # der Fehler ist wirklich gefallen
        capsys.readouterr()
    w.schritte.clear()
    assert ot.main(AUF, naht=w) == 0, capsys.readouterr()

    assert "sichtbar" in w.schritte
    assert all(w.schritte.index("sichtbar") < i for i, s in enumerate(w.schritte) if s in ("code", "papier"))
    for ordner, (kopf, dateien) in zip((w.basis_dir / "2700", w.ablage / "kalter-stern" / "2700"), soll):
        assert _g(ordner, "rev-parse", "--abbrev-ref", "HEAD").strip() == PAPIER_ZWEIG
        assert _g(ordner, "rev-parse", "HEAD").strip() == kopf
        assert all((ordner / d).is_file() for d in dateien)
    for repo, alt in zip(repos, vorher):                        # kein Zweig geloescht, kein Commit fehlt
        neu = _koepfe(repo)
        assert set(neu) == {*alt, "refs/heads/" + PAPIER_ZWEIG}
        for ref, sha in alt.items():
            _g(repo, "merge-base", "--is-ancestor", sha, neu[ref])


class OrdnerUnbekannt(Abbrechend):
    """Die echte Sitzungs-Lesung; Orca kennt den Ordner-Selektor erst, nachdem das Repo sichtbar gemacht wurde."""

    sitzungen_im = ot.Naht.sitzungen_im
    gelistet = ()
    gekuerzt = False

    def orca(self, *args):
        bekannt = "sichtbar" in self.schritte
        if args[:2] != ("agent", "list") or (bekannt and "--worktree" not in args):
            return super().orca(*args)
        if "--worktree" in args and not bekannt:
            raise ot.OrcaAusfall('orca: {"ok": false, "error": {"code": "selector_not_found"}}')
        return {"agents": [] if bekannt else list(self.gelistet), "truncated": self.gekuerzt,
                "hostScope": {"omittedHostIds": []}}


def _sitzung(ordner=None):
    """`done` mit offenem Chat ist erreichbar."""
    eintrag = {"orcaSessionId": "s-offen", "state": "done"}
    if ordner is not None:
        eintrag["worktreeId"] = "r::" + str(ordner)
    return eintrag


def _vor_dem_vorziehen(w, capsys):
    """Papier-Ordner steht, noch nicht vorgezogen: (Zielkopf, Code-Ordner, Papier-Ordner, Stand-Leser)."""
    kopf, _ = _zweig(w.haupt, "origin-voraus", "papier")
    w.bruch = "papier"
    assert ot.main(AUF, naht=w) != 0
    capsys.readouterr()
    w.schritte.clear()
    code, papier = w.basis_dir / "2700", w.ablage / "kalter-stern" / "2700"

    def stand():
        return ([_koepfe(r) for r in (w.klon, w.haupt)],
                [_g(o, "rev-parse", "HEAD") for o in (code, papier)],
                sorted(p.name for p in papier.iterdir()))

    return kopf, code, papier, stand


def _lage_vorziehen(tmp_path, monkeypatch, capsys):
    w = Abbrechend(tmp_path, monkeypatch)
    kopf, _ = _zweig(w.haupt, "origin-voraus", "papier")
    w.bruch = "papier"                                          # Papier-Ordner steht, noch nicht vorgezogen
    assert ot.main(AUF, naht=w) != 0
    capsys.readouterr()
    code, papier = w.basis_dir / "2700", w.ablage / "kalter-stern" / "2700"

    def stand():
        return ([_koepfe(r) for r in (w.klon, w.haupt)],
                [_g(o, "rev-parse", "HEAD") for o in (code, papier)],
                sorted(p.name for p in papier.iterdir()))

    vorher = stand()
    sitzung = {"orcaSessionId": "s-offen", "state": "done"}     # `done` mit offenem Chat ist erreichbar
    for laufende, unlesbar in (([sitzung], False), ([], True)):
        w.laufende, w.list_fehler = laufende, unlesbar
        w.log.clear()

        assert ot.main(AUF, naht=w) != 0

        aus = capsys.readouterr()
        text = aus.out + aus.err
        assert str(code) in text or str(papier) in text, aus
        if laufende:
            assert "s-offen" in text and "auf 2700 --weg ks-bau" in text, aus
        assert stand() == vorher
        assert not w.angelegt_worden()
        assert not any(c[0] in ("marke", "auftrag", "starter", "anlage") for c in w.log), w.log

    w.laufende, w.list_fehler = [], False
    assert ot.main(AUF, naht=w) == 0, capsys.readouterr()
    assert _g(papier, "rev-parse", "HEAD").strip() == kopf
    capsys.readouterr()
    w.laufende, vorher = [sitzung], stand()

    assert ot.main(AUF, naht=w) == 0, capsys.readouterr()        # Endzustand da: wie `auf <nr>`

    aus = capsys.readouterr()
    assert "s-offen" in aus.out, aus
    assert stand() == vorher


def _lage_ordner_unbekannt(tmp_path, monkeypatch, capsys):
    """Kennt Orca den stehenden Ordner noch nicht, entscheidet die ungefilterte, vollstaendige Liste."""
    w = OrdnerUnbekannt(tmp_path, monkeypatch)
    kopf, code, papier, stand = _vor_dem_vorziehen(w, capsys)
    vorher = stand()
    for gelistet, gekuerzt in (([_sitzung(papier)], False), ([], True)):
        w.gelistet, w.gekuerzt = gelistet, gekuerzt

        assert ot.main(AUF, naht=w) != 0

        aus = capsys.readouterr()
        text = aus.out + aus.err
        assert str(papier) in text or str(code) in text, aus
        assert ("s-offen" in text) == bool(gelistet), aus
        assert stand() == vorher

    w.gelistet, w.gekuerzt = [_sitzung(w.ablage / "anderswo")], False
    assert ot.main(AUF, naht=w) == 0, capsys.readouterr()
    assert _g(papier, "rev-parse", "HEAD").strip() == kopf


def _lage_ohne_papier_zweig(tmp_path, monkeypatch, capsys):
    """Ohne Papier-Zweig ist der Code-Ordner allein der Endzustand."""
    w = SkriptInKsBau(tmp_path, monkeypatch)
    _abbruch_beim_code_ordner(w)
    w.laufende = [_sitzung()]
    koepfe = [_koepfe(r) for r in (w.klon, w.haupt)]

    assert ot.main(AUF, naht=w) == 0, capsys.readouterr()

    aus = capsys.readouterr()
    assert "s-offen" in aus.out, aus
    assert [_koepfe(r) for r in (w.klon, w.haupt)] == koepfe


def _lage_nur_papier_sitzung(tmp_path, monkeypatch, capsys):
    """Endzustand steht, erreichbar ist nur die Sitzung im Papier-Ordner: melden, nichts Zweites starten."""
    w = SkriptInKsBau(tmp_path, monkeypatch)
    _papier_zweig(w, "nur-lokal")
    assert ot.main(AUF, naht=w) == 0, capsys.readouterr()
    capsys.readouterr()
    code, papier = w.basis_dir / "2700", w.ablage / "kalter-stern" / "2700"
    worker = ["--ohne-start", "--starter", "orca_session_id:s-koordinator", "--starter-ticket", "872"]
    im_code = {"orcaSessionId": "s-code", "state": "working"}
    for je_ordner, argv, exit_code, genannt in (
            ({papier: [_sitzung()]}, AUF, 0, ("s-offen", str(papier))),
            ({papier: [_sitzung()], code: [im_code]}, AUF, 0, ("s-code", str(code))),
            ({papier: [_sitzung()]}, AUF + worker, 1, ("s-offen", str(papier)))):
        w.je_ordner = je_ordner
        w.log.clear()
        if argv != AUF:
            monkeypatch.chdir(w.klon)                            # der Worker-Lauf startet aus dem Klon

        assert ot.main(argv, naht=w) == exit_code

        aus = capsys.readouterr()
        text = aus.out + aus.err
        assert all(g in text for g in genannt), aus
        if code not in je_ordner:                                # der gewohnte Weg schreibt hier nichts fest
            assert not any(c[0] in ("marke", "auftrag", "starter", "anlage") for c in w.log), w.log


@pytest.mark.parametrize("lage", [_lage_vorziehen, _lage_ordner_unbekannt, _lage_ohne_papier_zweig,
                                  _lage_nur_papier_sitzung],
                         ids=["vorziehen", "ordner-unbekannt", "ohne-papier-zweig", "nur-papier-sitzung"])
def test_wechsel_laesst_erreichbare_sitzung_unberuehrt(tmp_path, monkeypatch, capsys, lage):
    """Gefangener Fehler: Dateien werden unter einer laufenden Sitzung vorgezogen (auch bei unlesbarem
    Sitzungs-Stand oder in Orca unbekanntem Ordner), oder der fertige Wechsel meldet die Sitzung nicht."""
    lage(tmp_path, monkeypatch, capsys)


@pytest.mark.parametrize("hinweis, lage", [
    ("papier", "frei"), ("papier", "sitzung"), ("papier", "unlesbar"), ("papier", "worker"),
    ("gemischt", "sitzung"), ("gemischt", "unlesbar"),
])
def test_auf_ohne_weg_nennt_nach_halbem_wechsel_den_fuehrenden_befehl(tmp_path, monkeypatch, capsys, hinweis, lage):
    """Gefangener Fehler: die Meldung verweist auf `ruhen`, das ebenfalls abbricht, oder nennt `--weg`, obwohl
    der Befehl an einer Sitzung scheitert bzw. an einem anderen Rechner laufen muesste."""
    w = SkriptInKsBau(tmp_path, monkeypatch)
    _papier_zweig(w, "nur-lokal")
    if hinweis == "papier":                                     # Code-Ordner steht, Papier-Ordner fehlt
        _abbruch_beim_code_ordner(w)
        ordner = w.basis_dir / "2700"
    else:                                                       # Papier-Ordner steht, Code nur als Zweig
        _abbruch_beim_papier_ordner(w)
        _abbruch_beim_code_zweig(w)
        ordner = w.ablage / "kalter-stern" / "2700"
        # Die Weg-Erkennung sucht am Soll-Ort und sieht den Ordner am Ablage-Ort nicht: Lage bleibt gemischt.
        w.papier_soll = lambda nr: w.ablage / "soll-anderswo" / str(nr)
    argv = ["auf", "2700"]
    if lage == "worker":
        argv += ["--ohne-start", "--starter", "orca_session_id:s-koordinator", "--starter-ticket", "872"]
        monkeypatch.chdir(w.klon)
        monkeypatch.setattr("socket.gethostname", lambda: "rechner-zz")
    w.laufende = [_sitzung()] if lage == "sitzung" else []
    w.list_fehler = lage == "unlesbar"
    koepfe = [_koepfe(r) for r in (w.klon, w.haupt)]

    assert ot.main(argv, naht=w) == 1

    aus = capsys.readouterr()
    text = aus.out + aus.err
    assert ("auf 2700 --weg ks-bau" in text) == (lage != "unlesbar"), aus
    if lage == "sitzung":
        assert "s-offen" in text and str(ordner) in text, aus
    if lage == "unlesbar":
        assert str(ordner) in text, aus
        if hinweis == "papier":                                 # `ruhen` braeche hier ebenfalls ab
            assert "orca_ticket.py ruhen" not in text and "Sitzungsliste unvollstaendig" in text, aus
    if lage == "worker":
        assert "rechner-zz" in text, aus
    assert [_koepfe(r) for r in (w.klon, w.haupt)] == koepfe
    if lage == "frei":
        assert not (w.ablage / "kalter-stern" / "2700").exists()
        assert ot.main(AUF, naht=w) == 0, capsys.readouterr()    # der genannte Befehl fuehrt weiter


def test_wechsel_verwirft_keine_lokale_aenderung(tmp_path, monkeypatch, capsys):
    """Gefangener Fehler: eine lokale Aenderung im stehenden Ordner wird ueberschrieben, oder der Wechsel meldet
    trotz veraltetem Stand Erfolg."""
    w = Abbrechend(tmp_path, monkeypatch)
    _zweig(w.haupt, "origin-voraus", "papier")
    w.bruch = "papier"
    assert ot.main(AUF, naht=w) != 0
    capsys.readouterr()
    papier = w.ablage / "kalter-stern" / "2700"
    (papier / "papier-spaeter.txt").write_text("eigen", encoding="utf-8")

    assert ot.main(AUF, naht=w) != 0

    aus = capsys.readouterr()
    assert str(papier) in aus.out + aus.err, aus
    assert (papier / "papier-spaeter.txt").read_text(encoding="utf-8") == "eigen"
