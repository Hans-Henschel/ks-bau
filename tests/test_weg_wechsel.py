"""W-KSBAU-6 B'8.2p: ein geruhtes Ticket des alten Wegs ausdruecklich auf `ks-bau` heben.

Echter Ablauf `auf` mit echten Mini-Repos (bare `ks-bau` und `kalter-stern`, Klon, Papier-Hauptordner); ersetzt
sind nur Orca (`worktree create` fuehrt dabei ein echtes `git worktree add` aus) und gh.
Testgrenze: faengt falschen Weg und verlorenen Papier-Stand; faengt nicht die echte Orca-App, andere Rechner und
den Wechsel an einem echten Planer-Ordner. Alles in tmp_path.
V5-Abweichung: kein `-n auto`-Probelauf, der Bauauftrag laesst die benannten Dateien nur seriell zu.
"""
import json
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
        _g(self.klon, "worktree", "add", "-b", zweig, str(ordner), args[args.index("--base-branch") + 1])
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


def _papier_zweig(w, lage):
    """Papier-Zweig des geruhten Tickets; Rueckgabe: (erwarteter Kopf, Dateien, die im Papier-Ordner stehen muessen)."""
    _g(w.haupt, "checkout", "-b", PAPIER_ZWEIG)
    kopf, dateien = _commit(w.haupt, "papier.txt"), ["papier.txt"]
    if lage != "nur-lokal":
        _g(w.haupt, "push", "origin", PAPIER_ZWEIG)
    if lage == "lokal-voraus":
        kopf, dateien = _commit(w.haupt, "spaeter.txt"), ["papier.txt", "spaeter.txt"]
    if lage == "origin-voraus":
        kopf, dateien = _commit(w.haupt, "spaeter.txt"), ["papier.txt", "spaeter.txt"]
        _g(w.haupt, "push", "origin", PAPIER_ZWEIG)
        _g(w.haupt, "reset", "--hard", "HEAD~1")
    _g(w.haupt, "checkout", "main")
    if lage == "nur-origin":
        _g(w.haupt, "branch", "-D", PAPIER_ZWEIG)
    return kopf, dateien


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


@pytest.mark.parametrize("vorher, argv, grund", [
    (_code_ordner_steht, AUF, "nur ohne Ordner"),
    (_papier_ordner_steht, AUF, "nur ohne Ordner"),
    (_zweig_woanders_ausgecheckt, AUF, "nur ohne Ordner"),
    (_nichts, ["auf", "--titel", "Neu", "--eigenstaendig", "--weg", "ks-bau"], "nicht mit --titel"),
    (_nichts, AUF + ["--rechner", "razer"], "nicht mit --titel oder --rechner"),
    (_zweiter_zweig, AUF, "mehrere Papier-Zweige"),
    (_auseinander, AUF, "auseinandergelaufen"),
], ids=["code-ordner", "papier-ordner", "anderer-ordner", "titel", "rechner", "zwei-zweige", "auseinander"])
def test_auf_weg_wird_nur_im_geruhten_zustand_angenommen(tmp_path, monkeypatch, capsys, vorher, argv, grund):
    """Gefangener Fehler: Wechsel trotz stehendem Ordner, bei neuem Ticket oder Fern-Start."""
    w = WechselWelt(tmp_path, monkeypatch)
    _papier_zweig(w, "lokal-voraus" if vorher is not _auseinander else "nur-lokal")
    vorher(w)
    zweige = [_g(r, "for-each-ref", "refs/heads") for r in (w.haupt, w.klon)]

    assert ot.main(argv, naht=w) != 0

    aus = capsys.readouterr()
    assert grund in aus.out + aus.err, aus
    assert not w.angelegt_worden()
    assert not any(c[0] in ("ticket", "marke", "auftrag") for c in w.log if c[0] != "ticket" or "--titel" in argv)
    assert [_g(r, "for-each-ref", "refs/heads") for r in (w.haupt, w.klon)] == zweige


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
    with pytest.raises(SystemExit) as exc:                       # juengster Vermerk widerspricht den Zweigen
        weg(_vermerk("9650", alt, True), _vermerk("9650", neu, False))
    assert "nicht eindeutig" in str(exc.value.code)
    with pytest.raises(SystemExit) as exc:
        weg(_vermerk("9650", None, True), _vermerk("9650", neu, True))
    assert "Ticket-Daten unlesbar" in str(exc.value.code)
