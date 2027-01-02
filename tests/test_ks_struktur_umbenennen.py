"""Grundkopie samt Git-Verweisen umziehen und zurueck (`ks_struktur_migration.py umbenennen`).

Testgrenze: faengt halben Umzug, Verlust beim Umbenennen und Wirkung ohne Freigabe; faengt nicht
Prozess-Sperren auf grossen Baeumen, die echte Orca-App und die Windows-Aufgaben (dafuer der Probelauf auf
einem leeren Rechner). Echtes git an Mini-Repos in tmp_path mit gesetztem KS_SYSTEM_ORT; Orca, `gh`,
Prozess-Liste und Halter-Messung sind nachgebaut.
"""
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import ks_claude_verlauf as kv
import ks_struktur_migration as sm
import prozess_kennung
from tests import test_umzug_zwei_orte as zwei_orte
from tests.test_umzug_zwei_orte import gleich, ordner, schalter
from tests.test_wurzeln_ticket_papier import git, repo

welt = zwei_orte.welt          # Fixture: `tmp_path` als <Ort> mit gesetztem KS_SYSTEM_ORT

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="benennt echte git-Grundkopien in tmp_path um; ob absolute und relative Verweise, HEAD "
                         "und Status danach stimmen, ist nur an echtem git belegt",
    zustaendig="W-KSBAU-6-B8",
)

PROJEKTE = ("ks-bau", "kalter-stern")
# Ueber jeder vorgegebenen PID: in einem kleinen PID-Raum galt sonst der fremde Prozess 15 als der eigene, und
# der Umsteller nahm eine vorgegebene PID wie 31 als eigene von der Pruefung aus.
EIGENE_PID = 2 ** 31 - 3


@pytest.fixture(autouse=True)
def _feste_eigene_pid(monkeypatch):
    lebt = prozess_kennung._pid_alive
    monkeypatch.setattr(os, "getpid", lambda: EIGENE_PID)
    # Quittungen im Test nennen den eigenen Prozess als laufenden Graph: er lebt.
    monkeypatch.setattr(prozess_kennung, "_pid_alive", lambda pid: pid == EIGENE_PID or lebt(pid))


class Ps:
    """psutil-Ersatz: nur die vorgegebenen Prozesse, kein Blick auf den echten Rechner."""

    class Error(Exception):
        pass

    class NoSuchProcess(Error):
        pass

    class ZombieProcess(NoSuchProcess):
        pass

    class AccessDenied(Error):
        pass

    def __init__(self, r):
        self.r = r

    def process_iter(self):
        return list(self.r.prozesse)

    def Process(self, pid=None):
        # `os.getpid` ist in dieser Datei fest (`_feste_eigene_pid`): der eigene Prozess ist nie ein vorgegebener.
        if pid in (None, os.getpid()):
            return SimpleNamespace(pid=pid, username=lambda: "ich", parents=lambda: list(self.r.eltern))
        for p in self.r.prozesse:
            if p.pid == pid:
                return p
        raise self.NoSuchProcess(pid)


def prozess(pid, zeile=(), cwd=None, benutzer="ich", name="x.exe"):
    """`zeile`/`cwd`/`name` = None: Lesen wird verweigert. `benutzer` als Ausnahme-Klasse: wird geworfen."""
    def lies(wert):
        def lesen():
            if wert is None:
                raise Ps.AccessDenied(pid)
            if isinstance(wert, type):
                raise wert(pid)
            return wert
        return lesen
    return SimpleNamespace(pid=pid, cmdline=lies(None if zeile is None else list(zeile)),
                           cwd=lies(None if cwd is None else str(cwd)), username=lies(benutzer),
                           name=lies(name))


class Rechner:
    """Zwei echte Grundkopien mit Baeumen am alten und am neuen Ort; Orca und `gh` nachgebaut."""

    def __init__(self, welt, relativ=False, neue_baeume=True):
        self.welt = welt
        self.alt = {"ks-bau": welt.ablage / "ks-bau" / "_haupt", "kalter-stern": welt.ort / "Bau_System"}
        self.neu = {p: welt.ort / p / "_haupt" for p in PROJEKTE}
        self.baeume = {"ks-bau": [welt.dach / "7"], "kalter-stern": [welt.ablage / "kalter-stern" / "7"]}
        if neue_baeume:
            for p in PROJEKTE:
                self.baeume[p].append(welt.ort / p / "8")
        for p in PROJEKTE:
            haupt = self.alt[p]
            repo(haupt)
            (haupt / "datei.txt").write_text("versioniert", encoding="utf-8")
            git(haupt, "add", "datei.txt")
            git(haupt, "-c", "user.name=Probe", "-c", "user.email=probe@example.invalid", "commit", "-m", "Datei")
            ordner(haupt / ".git" / "info")
            (haupt / ".git" / "info" / "exclude").write_text("/_runtime/\n", encoding="utf-8")
            if relativ:
                git(haupt, "config", "worktree.useRelativePaths", "true")
            for i, baum in enumerate(self.baeume[p]):
                git(haupt, "worktree", "add", "-b", "ticket/%d-x" % (7 + i), str(baum))
                (baum / "frei.txt").write_text("unversioniert", encoding="utf-8")
            ordner(haupt / "_runtime")
            (haupt / "_runtime" / "merk.txt").write_text("ignoriert", encoding="utf-8")
            (haupt / "frei.txt").write_text("unversioniert", encoding="utf-8")
        self.anfangs = {sm.ot.norm(b) for p in PROJEKTE for b in self.baeume[p]}
        self.repos = [{"id": "id-" + p, "path": str(self.alt[p]), "externalWorktreeVisibility": "show"}
                      for p in PROJEKTE]
        self.versteckt, self.basis, self.vergeben = set(), {}, 0
        self.meta = {}              # (Repo-Id, normierter Pfad) -> Orca-Angaben des Eintrags
        self.set_wirkt = True       # False: `worktree set` meldet Erfolg und aendert nichts
        self.ausgelassen = ["runtime:a", "runtime:b"]       # Normalfall: gekoppelte Rechner fehlen in der Liste
        self.checks = {}            # PR-Kopf -> Zustand des Mergify-Check-Runs (None: Antwort unlesbar)
        self.opencode = []          # Antwort von `opencode api debug.location.list` (Ausnahme: wird geworfen)
        self.nicht_lesbar = 0
        self.sitzungen, self.prozesse, self.eltern, self.prs = [], [], [], []
        self.halter, self.aufrufe, self.gits, self.ghs = {}, [], [], []
        self.orca_aus = None        # True oder (Gruppe, Befehl)
        self.gh_aus = False
        self.git_aus = None         # Anfang eines git-Aufrufs, der scheitert
        self.app = False            # laeuft die Orca-App?
        self.app_schliesst = self.app_oeffnet = True
        self.beim_schliessen = lambda: None     # was waehrend des Schliessens auf der Platte geschieht
        self.folge = []             # Reihenfolge von Schliessen, Umbenennen, repair, Oeffnen, Orca
        self._naht = sm.ot.Naht()

    # --- Naht ---
    def git(self, *args, cwd=None, **kw):
        if self.git_aus and args[:len(self.git_aus)] == self.git_aus:
            raise sm.ot.Abbruch("git scheitert")
        self.gits.append((args, str(cwd)))
        if args[:2] == ("worktree", "repair"):
            self.folge.append("repair")
        return self._naht.git(*args, cwd=cwd, zeit=60, **kw)        # 60 s: Haenger wird rot (H6)

    def gh(self, *args):
        self.ghs.append(args)
        if self.gh_aus:
            raise sm.ot.Abbruch("gh antwortet nicht")
        if args[0] == "api":
            kopf = args[1].split("/commits/")[1].split("/")[0]
            zustand = self.checks.get(kopf, "")
            if zustand is None:
                return "{}"
            laeufe = [{"name": "Mergify Merge Queue", "status": zustand}] if zustand else []
            return json.dumps({"check_runs": laeufe})
        return json.dumps([{"headRefOid": "kopf-%s" % p["number"], **p} for p in self.prs])

    def opencode_orte(self):
        if isinstance(self.opencode, Exception):
            raise self.opencode
        return self.opencode

    def orca_app_laeuft(self):
        return self.app

    def orca_schliessen_geht(self):
        return True

    def orca_schliessen(self):
        self.folge.append("schliessen")
        self.beim_schliessen()
        self.app = not self.app_schliesst
        return self.app_schliesst

    def orca_oeffnen(self):
        self.folge.append("oeffnen")
        self.app = self.app_oeffnet
        return self.app_oeffnet

    def prozess_liste(self):
        return sm.Prozessliste(Ps(self))

    def halter_prozesse(self, pfad, liste):
        befund = sm.ot.HalterBefund()
        treffer, fehler = self.halter.get(sm.ot.norm(pfad), ([], []))
        befund.treffer.extend(treffer)
        befund.fehler.extend(fehler)
        befund.nicht_lesbar_eigen = self.nicht_lesbar
        return befund

    def orca(self, *args):
        assert args[-2:] == ("--environment", "local"), args
        args = args[:-2]
        self.aufrufe.append(args)
        if args[:1] in (("repo",), ("worktree",), ("project",)) and args[1] in ("add", "hide", "unhide"):
            self.folge.append("orca")
        if self.orca_aus is True or self.orca_aus == args[:2]:
            raise sm.ot.OrcaAusfall("antwortet nicht")
        if args == ("worktree", "list"):
            return {"worktrees": self.eintraege(), "truncated": False,
                    "hostScope": {"omittedHostIds": list(self.ausgelassen)}}
        if args[:3] == ("worktree", "set", "--worktree"):
            art, _, wert = args[3].partition(":")
            treffer = [e for e in self.eintraege() if (e["id"] == wert if art == "id" else gleich(e["path"], wert))]
            angaben = self.meta.setdefault(self.schluessel(treffer[0]), {})
            rest = list(args[4:])
            neu = {}
            while rest:
                schalter = rest.pop(0)
                if schalter == "--issue":
                    neu["linkedIssue"] = int(rest.pop(0))
                elif schalter == "--display-name":
                    neu.update(displayName=rest.pop(0), displayNameMode="manual")
                else:
                    assert schalter == "--parent-worktree", args
                    neu["parentWorktreeId"] = rest.pop(0).removeprefix("id:")
            if self.set_wirkt:
                angaben.update(neu)
            return {}
        if args[:2] == ("agent", "list"):
            agenten = [{"orcaSessionId": "s1", "state": "working", "worktreeId": "x::%s" % p}
                       for p in self.sitzungen
                       if len(args) == 2 or gleich(args[-1].removeprefix("path:"), p)]
            return {"agents": agenten, "truncated": False,
                    "hostScope": {"omittedHostIds": list(self.ausgelassen)}}
        if args == ("repo", "list"):
            return {"repos": [{**r, **({"hiddenAt": 1} if r["id"] in self.versteckt else {})} for r in self.repos]}
        if args == ("project", "setups"):
            return {"setups": [{"id": "s-" + r["id"], "hostId": "local", "path": r["path"], "setupState": "ready",
                                "worktreeBasePath": self.basis.get(r["id"])} for r in self.repos]}
        if args[:2] == ("repo", "add"):
            assert args[2] == "--path", args
            self.vergeben += 1       # wie Orca: eine Repo-Id wird nie wiederverwendet
            self.repos.append({"id": "id-%d" % self.vergeben, "path": args[3], "externalWorktreeVisibility": "hide"})
            return {}
        if args[:2] == ("repo", "set"):
            assert args[2] == "--repo" and args[4:] == ("--external-worktree-visibility", "show"), args
            (treffer,) = [r for r in self.repos if r["id"] == args[3][3:]]
            treffer["externalWorktreeVisibility"] = "show"
            return {}
        if args[:2] in (("repo", "hide"), ("repo", "unhide")):
            assert args[2] == "--repo" and args[3].startswith("id:"), args
            kennung = args[3][3:]
            assert kennung in [r["id"] for r in self.repos], args
            (self.versteckt.add if args[1] == "hide" else self.versteckt.discard)(kennung)
            return {}
        assert args[:3] == ("project", "setup-update", "--setup") and args[6:] == ("--host", "local"), args
        self.basis[args[3].removeprefix("s-")] = args[5]
        return {}

    def eintraege(self):
        """Je Repo die Grundkopie und ihre Baeume: das alte und das neue Repo fuehren dieselben Baum-Pfade."""
        erg = []
        for r in self.repos:
            pfade = [r["path"]]
            for p in PROJEKTE:
                if gleich(r["path"], self.alt[p]) or gleich(r["path"], self.neu[p]):
                    pfade += [str(b) for b in self.baeume[p]]
            # Wie die App: auch ein Baum, den ein Test erst spaeter anlegt, steht in der Liste.
            for verweis in Path(r["path"]).glob(".git/worktrees/*/gitdir"):
                baum = os.path.dirname(os.path.normpath(os.path.join(
                    verweis.parent, verweis.read_text(encoding="utf-8").strip())))
                if os.path.isdir(baum) and sm.ot.norm(baum) not in self.anfangs:
                    pfade.append(baum)
            for pfad in pfade:
                e = {"id": r["id"] + "::" + pfad, "path": pfad, "hostId": "local", "linkedIssue": None,
                     "displayName": os.path.basename(pfad), "displayNameMode": "automatic", "parentWorktreeId": None}
                e = {**e, **self.meta.get(self.schluessel(e), {})}
                if r["id"] in self.versteckt:       # gemessen: ausgeblendet ohne Zweig und Kopf
                    e.update(branch="", head="", displayName="_haupt")
                erg.append(e)
        return erg

    def schluessel(self, eintrag):
        return eintrag["id"].split("::")[0], sm.ot.norm(eintrag["path"])

    def eintrag(self, repo_pfad, pfad):
        """Der Eintrag zu `pfad` im Repo, dessen Grundkopie `repo_pfad` ist."""
        (treffer,) = [e for e in self.eintraege()
                      if e["id"].split("::")[0] == self.kennung(repo_pfad) and gleich(e["path"], pfad)]
        return treffer

    def setze_angaben(self, repo_pfad, pfad, **angaben):
        self.meta.setdefault(self.schluessel(self.eintrag(repo_pfad, pfad)), {}).update(angaben)

    def kennung(self, pfad):
        (treffer,) = [r["id"] for r in self.repos if gleich(r["path"], pfad)]
        return treffer

    def sichtbar(self):
        return sorted(sm.ot.norm(r["path"]) for r in self.repos if r["id"] not in self.versteckt)


@pytest.fixture
def umgebung(welt, monkeypatch):
    monkeypatch.setenv("KS_CLAUDE_PROJECTS_DIR", str(welt.ort / "claude"))
    ordner(welt.ort / "claude")
    return welt


def lauf(r, projekt, *argv):
    return sm.main(["umbenennen", "--projekt", projekt, *argv], naht=r)


def zieh(r, projekt, nach="neu", *argv):
    return lauf(r, projekt, "--nach", nach, "--ja-echt", *argv)


def text(capsys):
    erfasst = capsys.readouterr()
    return (erfasst.out + erfasst.err).replace("\\", "/")


def journal(welt, projekt="ks-bau"):
    pfad = welt.ort / "_betrieb" / "umzug" / ("umbenennen_%s.json" % projekt)
    return json.loads(pfad.read_text(encoding="utf-8")) if pfad.exists() else None


def stand(welt):
    """Alle Ordner und Dateien unter <Ort> mit Groesse, ohne git-Verwaltung und Verlauf."""
    erg = []
    for wurzel, unter, namen in os.walk(welt.ort):
        unter[:] = [u for u in unter if u not in (".git", "claude")]
        erg.append(Path(wurzel).as_posix())
        erg.extend("%s:%d" % ((Path(wurzel) / n).as_posix(), (Path(wurzel) / n).stat().st_size)
                   for n in namen if n != ".git" and not n.endswith(("-wal", "-shm")))
    return sorted(erg)


def heil(r, projekt, ort):
    """Grundkopie steht an `ort` ("alt"|"neu"), der andere ist leer, jeder Baum arbeitet."""
    ist = (r.alt if ort == "alt" else r.neu)[projekt]
    weg = (r.neu if ort == "alt" else r.alt)[projekt]
    assert (ist / ".git").is_dir() and not weg.exists(), (projekt, ist)
    assert git(ist, "status", "--porcelain", "--untracked-files=no") == ""
    for name in ("frei.txt", "_runtime/merk.txt", "datei.txt"):
        assert (ist / name).is_file(), name
    kopf = git(ist, "rev-parse", "HEAD")
    for i, baum in enumerate(r.baeume[projekt]):
        oben, gemeinsam, baum_kopf, zweig = git(
            baum, "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir", "HEAD",
            "--abbrev-ref", "HEAD").splitlines()       # ein Aufruf je Baum
        assert gleich(oben, baum) and gleich(gemeinsam, ist / ".git")
        assert baum_kopf == kopf and zweig == "ticket/%d-x" % (7 + i)
        assert (baum / "frei.txt").is_file()


@pytest.mark.parametrize("relativ", [False, True], ids=["absolut", "relativ"])
def test_grundkopie_zieht_um_und_zurueck(umgebung, relativ):
    welt = umgebung
    r = Rechner(welt, relativ)
    verlauf = welt.ort / "claude" / kv.kodiere(str(r.alt["ks-bau"]))
    ordner(verlauf)
    (verlauf / "a.jsonl").write_text("alt", encoding="utf-8")

    assert zieh(r, "kalter-stern") == 2                       # erst ks-bau
    assert zieh(r, "ks-bau") == 0
    heil(r, "ks-bau", "neu")
    assert (welt.ort / "claude" / kv.kodiere(str(r.neu["ks-bau"])) / "a.jsonl").read_text(encoding="utf-8") == "alt"
    assert journal(welt)["schritte"] == dict.fromkeys(("ordner", "verweise", "verlauf", "orca"), "geprueft")
    assert zieh(r, "ks-bau") == 0                             # nichts zu tun
    assert zieh(r, "kalter-stern") == 0
    heil(r, "kalter-stern", "neu")
    assert r.sichtbar() == sorted(sm.ot.norm(r.neu[p]) for p in PROJEKTE)

    assert zieh(r, "ks-bau", "alt") == 2                      # zurueck erst kalter-stern
    assert zieh(r, "kalter-stern", "alt") == 0
    assert zieh(r, "ks-bau", "alt") == 0
    for p in PROJEKTE:
        heil(r, p, "alt")
    assert r.sichtbar() == sorted(sm.ot.norm(r.alt[p]) for p in PROJEKTE)
    assert journal(welt)["schritte"] == dict.fromkeys(("ordner", "verweise", "verlauf", "orca"), "zurueck")
    assert zieh(r, "ks-bau") == 0                             # und noch einmal hin
    heil(r, "ks-bau", "neu")


class Absturz(BaseException):
    """Abbruch des Programms: keine Fehlerbehandlung darf ihn fangen."""


def absturz_nach_journal(mp, nummer):
    """Bricht ab, nachdem das Journal zum `nummer`-ten Mal geschrieben wurde."""
    echt, zahl = sm.schreib_journal, []

    def schreiben(*args):
        echt(*args)
        zahl.append(1)
        if len(zahl) == nummer:
            raise Absturz
    mp.setattr(sm, "schreib_journal", schreiben)


def mitten_in(mp, r, schritt):
    """Bricht mitten im Schritt ab: die Wirkung ist (teilweise) geschehen, das Journal weiss es nicht."""
    def dann_absturz(echt):
        def tun(*args, **kw):
            echt(*args, **kw)
            raise Absturz
        return tun
    if schritt == "ordner":
        mp.setattr(os, "rename", dann_absturz(os.rename))
    elif schritt == "verweise":
        echt_git = r.git

        def halb(*args, **kw):
            if args[:2] == ("worktree", "repair"):
                echt_git(*args[:3], **kw)           # nur der erste Baum
                raise Absturz
            return echt_git(*args, **kw)
        mp.setattr(r, "git", halb)
    elif schritt == "verlauf":
        mp.setattr(sm.kv, "kopiere", dann_absturz(sm.kv.kopiere))
    else:
        echt_orca = r.orca

        def nach_dem_ersten(*args):
            ergebnis = echt_orca(*args)
            if args[:2] in (("repo", "add"), ("repo", "unhide")):
                raise Absturz
            return ergebnis
        mp.setattr(r, "orca", nach_dem_ersten)


def test_abbruch_an_jeder_journal_stelle_geht_weiter_und_zurueck(umgebung, monkeypatch, capsys):
    welt = umgebung
    r = Rechner(welt, relativ=True, neue_baeume=False)
    baum = welt.ort / "ks-bau" / "8"                          # zwei Baeume, damit "halb repariert" moeglich ist
    git(r.alt["ks-bau"], "worktree", "add", "-b", "ticket/8-x", str(baum))
    (baum / "frei.txt").write_text("x", encoding="utf-8")
    r.baeume["ks-bau"].append(baum)

    def verlauf_neu():
        """Jede Richtung hat etwas zu kopieren."""
        for i, pfad in enumerate((r.alt["ks-bau"], r.neu["ks-bau"])):
            ziel = welt.ort / "claude" / kv.kodiere(str(pfad))
            if i == 0:
                ordner(ziel)
                (ziel / "a.jsonl").write_text("v", encoding="utf-8")
            else:
                shutil.rmtree(ziel, ignore_errors=True)      # Wegwerf-Verlauf in tmp_path

    punkte = [("journal", n) for n in range(1, 13)] + [("mitten", s) for s in sm.UMZUG_SCHRITTE]

    def bricht_ab(punkt, nach):
        with pytest.MonkeyPatch.context() as mp:
            if punkt[0] == "journal":
                absturz_nach_journal(mp, punkt[1])
            else:
                mitten_in(mp, r, punkt[1])
            try:
                zieh(r, "ks-bau", nach)
            except Absturz:
                return True
        return False

    # An diesen Stellen bricht zusaetzlich der Rueckweg selbst ab und geht weiter.
    auch_zurueck = [("journal", 1), ("journal", 2), ("journal", 4), ("mitten", "ordner"), ("mitten", "verweise")]
    for punkt in punkte:
        verlauf_neu()
        assert bricht_ab(punkt, "neu"), punkt                 # der Abbruch hat wirklich stattgefunden
        assert zieh(r, "ks-bau", "neu") == 0, punkt           # weiter
        heil(r, "ks-bau", "neu")
        if punkt in auch_zurueck:
            assert bricht_ab(punkt, "alt"), punkt
        assert zieh(r, "ks-bau", "alt") == 0, punkt
        heil(r, "ks-bau", "alt")
        verlauf_neu()
        assert bricht_ab(punkt, "neu"), punkt
        assert zieh(r, "ks-bau", "alt") == 0, punkt           # zurueck aus dem halben Stand
        heil(r, "ks-bau", "alt")
        assert r.sichtbar() == sorted(sm.ot.norm(r.alt[p]) for p in PROJEKTE), punkt

    # Scheitert das Umbenennen selbst, steht alles am alten Ort und der Schritt ist wieder geplant.
    def verweigert(*a, **k):
        raise PermissionError(13, "verweigert")

    capsys.readouterr()
    with monkeypatch.context() as mp:
        mp.setattr(os, "rename", verweigert)
        assert zieh(r, "ks-bau") == 1
    assert journal(welt)["schritte"]["ordner"] == "geplant"
    heil(r, "ks-bau", "alt")
    # Der Notfall-Befehl steht vor "weiter" und "zurueck" und nennt jeden Baum.
    ausgabe = capsys.readouterr().err.replace("\\", "/")
    notfall = ausgabe[ausgabe.index("Notfall:"):ausgabe.index("--nach neu")]
    assert 'git -C "%s" worktree repair' % r.neu["ks-bau"].as_posix() in notfall
    assert all(b.as_posix() in notfall for b in r.baeume["ks-bau"])
    assert journal(welt)["notfall"].replace("\\", "/") in notfall

    # Wiederaufnahme: Neues und Gewachsenes ist ein Hinweis, Fehlendes und Geschrumpftes ein Fehler.
    neu = r.neu["ks-bau"]
    for name, aendern, code in (("dazu.txt", lambda p: p.write_text("neu", encoding="utf-8"), 0),
                                ("frei.txt", lambda p: p.write_text("unversioniert und mehr", encoding="utf-8"), 0),
                                ("frei.txt", lambda p: p.write_text("u", encoding="utf-8"), 1),
                                ("dazu.txt", lambda p: p.unlink(), 1)):
        abbruch_mitten(monkeypatch, r, "ks-bau", "neu", "ordner")
        inhalt = (neu / name).read_bytes() if (neu / name).is_file() else None
        aendern(neu / name)
        capsys.readouterr()
        assert zieh(r, "ks-bau") == code, name
        assert name in text(capsys), name
        if code:
            (neu / name).write_bytes(inhalt)
            assert zieh(r, "ks-bau") == 0, name
        assert zieh(r, "ks-bau", "alt") == 0, name


def test_verletzte_oder_nicht_messbare_bedingung_aendert_nichts(umgebung, monkeypatch, capsys):
    welt = umgebung
    r = Rechner(welt)
    haupt, (baum, baum_neu) = r.alt["ks-bau"], r.baeume["ks-bau"]
    zweig = "ticket/7-x"

    def setze(liste_oder_dict, wert, schluessel=None):
        if schluessel is None:
            liste_oder_dict.append(wert)
            return liste_oder_dict.pop
        liste_oder_dict[schluessel] = wert
        return lambda: liste_oder_dict.pop(schluessel)

    def attr(name, wert):
        alt = getattr(r, name)
        setattr(r, name, wert)
        return lambda: setattr(r, name, alt)

    def mit_patch(*patch, cwd=None):
        mp = pytest.MonkeyPatch()
        if patch:
            mp.setattr(*patch)
        if cwd is not None:
            mp.chdir(cwd)
        return mp.undo

    def datei(pfad, inhalt="x"):
        ordner(Path(pfad).parent)
        vorher = Path(pfad).read_bytes() if Path(pfad).is_file() else None
        Path(pfad).write_text(inhalt, encoding="utf-8")
        return (lambda: Path(pfad).unlink()) if vorher is None else (lambda: Path(pfad).write_bytes(vorher))

    def quittung(wo, inhalt=None):
        daten = {"run_id": "l1", "welle_id": "welle-x", "set_id": "s", "pid": os.getpid(),
                 "started_at": "2000-01-01T00:00:00+00:00"}
        return datei(wo / "_runtime" / "graph_laeufe" / "welle-x__l1.json", inhalt or json.dumps(daten))

    def gesperrt():
        git(haupt, "worktree", "lock", str(baum))
        return lambda: git(haupt, "worktree", "unlock", str(baum))

    def weggelegt():
        baum.rename(welt.ort / "weggelegt")
        return lambda: (welt.ort / "weggelegt").rename(baum)

    def git_datei_kaputt():
        pfad = baum / ".git"
        inhalt = pfad.read_bytes()
        pfad.unlink()
        pfad.mkdir()

        def zurueck():
            pfad.rmdir()
            pfad.write_bytes(inhalt)
        return zurueck

    def index_kaputt():
        pfad = haupt / ".git" / "index"
        inhalt = pfad.read_bytes()
        pfad.write_bytes(b"kaputt")
        return lambda: pfad.write_bytes(inhalt)

    def leer_am_ziel():
        ordner(r.neu["ks-bau"])
        return r.neu["ks-bau"].rmdir

    def fremder_ordner(dach):
        zurueck = datei(dach / "fremd" / "x.txt")

        def alles():
            zurueck()
            (dach / "fremd").rmdir()
        return alles

    def unlesbares_journal():
        return datei(welt.ort / "_betrieb" / "umzug" / "umbenennen_ks-bau.json", "{")

    def variable(name, wert):
        mp = pytest.MonkeyPatch()
        if wert is None:
            mp.delenv(name)
        else:
            mp.setenv(name, wert)
        return mp.undo

    def halter(befund, wo=haupt):
        return setze(r.halter, befund, sm.ot.norm(wo))

    def eingereiht(zustand):
        r.prs.append({"number": 4, "headRefName": zweig, "autoMergeRequest": None})
        r.checks["kopf-4"] = zustand

        def zurueck():
            r.prs.pop()
            r.checks.clear()
        return zurueck

    def opencode(antwort):
        r.prozesse.append(prozess(16, name="opencode.exe"))
        r.opencode = antwort

        def zurueck():
            r.prozesse.pop()
            r.opencode = []
        return zurueck

    def opencode_stumm(antwort):
        """Befehlszeile und Benutzer verweigert, der Name ist lesbar: er zaehlt trotzdem."""
        zurueck = opencode(antwort)
        r.prozesse[-1] = prozess(16, None, benutzer=Ps.AccessDenied, name="opencode.exe")
        return zurueck

    def repo_unter_anderem_ordner():
        """Wie an `Naht.repo_id` beschrieben: angemeldet an einem Arbeitsbaum, nicht an der Grundkopie."""
        aus = attr("ausgelassen", [])           # ohne gekoppelte Rechner faengt es die Orca-Liste nicht ab
        r.repos[0]["path"] = str(baum)

        def zurueck():
            r.repos[0]["path"] = str(haupt)
            aus()
        return zurueck

    landung = ["python", "C:/x/scripts/ticket_sitzung.py", "landen", "7"]
    faelle = {
        "gesperrt": gesperrt,
        "baum fehlt": weggelegt,
        "git-datei nicht lesbar": git_datei_kaputt,
        "git-liste nicht messbar": lambda: attr("git_aus", ("worktree", "list")),
        "sitzung grundkopie": lambda: setze(r.sitzungen, haupt),
        "sitzung baum": lambda: setze(r.sitzungen, baum_neu),
        "sitzung nicht messbar": lambda: attr("orca_aus", ("agent", "list")),
        "orca-liste nicht messbar": lambda: attr("orca_aus", ("worktree", "list")),
        "graph grundkopie": lambda: quittung(haupt),
        "graph baum unlesbar": lambda: quittung(baum, "{"),
        "landung": lambda: setze(r.prozesse, prozess(11, landung)),
        "pr-landung": lambda: setze(r.prozesse, prozess(11, landung[:2] + ["pr-landen", "7"])),
        "befehlszeile nicht lesbar": lambda: setze(r.prozesse, prozess(12, None)),
        "uebernahme wartet": lambda: setze(r.prs, {"number": 1, "headRefName": zweig, "autoMergeRequest": {"a": 1}}),
        "gh nicht messbar": lambda: attr("gh_aus", True),
        "uebernahme eingereiht": lambda: eingereiht("in_progress"),
        "check-run nicht messbar": lambda: eingereiht(None),
        "halter im baum": lambda: halter(([(13, "bash.exe")], []), baum_neu),
        "eltern im baum": lambda: setze(r.eltern, prozess(14, cwd=baum_neu)),
        "opencode geladen": lambda: opencode([{"directory": str(baum)}]),
        "opencode unlesbar": lambda: opencode({"directory": str(baum)}),
        "opencode nicht messbar": lambda: opencode(OSError("keine Antwort")),
        "opencode-ordner nicht lesbar": lambda: opencode([{"directory": "  "}]),
        "benutzer nicht lesbar": lambda: setze(r.prozesse, prozess(12, None, benutzer=Ps.Error)),
        "benutzer zum namen nicht lesbar": lambda: setze(r.prozesse, prozess(12, benutzer=Ps.Error, name=None)),
        "repo unter anderem ordner": repo_unter_anderem_ordner,
        "opencode-name nicht messbar": lambda: setze(r.prozesse, prozess(16, name=Ps.Error)),
        "opencode ohne befehlszeile und benutzer": lambda: opencode_stumm([{"directory": str(baum)}]),
        "halter": lambda: halter(([(13, "bash.exe")], [])),
        "halter nicht messbar": lambda: halter(([], ["aus"])),
        "eltern drin": lambda: setze(r.eltern, prozess(14, cwd=haupt / "_runtime")),
        "eltern nicht lesbar": lambda: setze(r.eltern, prozess(14, cwd=None)),
        "skript drin": lambda: mit_patch(sm, "_SKRIPTE", str(haupt / "scripts")),
        "python drin": lambda: mit_patch(sm.sys, "executable", str(haupt / "python.exe")),
        "aufrufer drin": lambda: mit_patch(cwd=haupt),
        "ungesichert": lambda: datei(haupt / "datei.txt", "geaendert"),
        "status nicht messbar": index_kaputt,
        "untermodule": lambda: datei(haupt / ".gitmodules"),
        "untermodule nicht messbar": lambda: mit_patch(sm, "bed_untermodule", mock_fehler),
        "anderes laufwerk": lambda: mit_patch(sm, "_laufwerk", lambda p: str(p)),
        "hauptordner-vermerk": lambda: datei(haupt / ".git" / "ks_hauptordner", str(haupt)),
        "fremder ordner dach": lambda: fremder_ordner(welt.dach),
        "fremder ordner ablage": lambda: fremder_ordner(welt.ablage / "kalter-stern"),
        "dach nicht messbar": lambda: mit_patch(sm, "unterordner", mock_fehler),
        "laufwerk nicht messbar": lambda: mit_patch(sm, "_laufwerk", mock_fehler),
        "standort nicht messbar": lambda: mit_patch(sm, "bed_standort", mock_fehler),
        "vermerk nicht messbar": lambda: mit_patch(sm, "bed_vermerk", mock_fehler),
        "beide da": leer_am_ziel,
        "journal unlesbar": unlesbares_journal,
        "ohne ort": lambda: variable("KS_SYSTEM_ORT", None),
        "abweichendes dach": lambda: variable("KS_TICKET_WORKTREES", str(welt.ort / "anders")),
    }
    for name, setzen in faelle.items():
        zuruecksetzen = setzen()
        try:
            vorher = (stand(welt), journal_roh(welt))
            assert zieh(r, "ks-bau") == 2, name
            assert (stand(welt), journal_roh(welt)) == vorher, name
            assert not r.neu["ks-bau"].joinpath(".git").exists(), name
        finally:
            zuruecksetzen()

    # Alle Gruende auf einmal.
    setze(r.prozesse, prozess(11, landung))
    (haupt / ".gitmodules").write_text("x", encoding="utf-8")
    capsys.readouterr()
    assert zieh(r, "ks-bau") == 2
    ausgabe = text(capsys)
    assert "PID 11" in ausgabe and ".gitmodules" in ausgabe
    r.prozesse.clear()
    zurueck = opencode([{"directory": str(haupt / "scripts")}])
    assert zieh(r, "ks-bau") == 2
    assert 'debug.location.evict --param "location[directory]=%s"' % (haupt / "scripts").as_posix() in text(capsys)
    zurueck()
    (haupt / ".gitmodules").unlink()

    # Der Herzschlag-Dauerlauf wird als Halter genannt.
    r.prozesse.append(prozess(13, ["python", "x/herzschlag_dauer.py", "schleife"]))
    r.halter[sm.ot.norm(haupt)] = ([(13, "python.exe")], [])
    capsys.readouterr()
    assert zieh(r, "ks-bau") == 2
    assert "Herzschlag" in text(capsys)
    r.prozesse.clear()
    r.halter.clear()

    # Fremde Prozesse, fremde Zweige, leere und genannte Ordner halten nichts auf.
    r.prozesse.append(prozess(15, None, benutzer="anderer"))
    # Zwischen verweigertem Lesen und `username()` beendet: der Prozess ist weg.
    r.prozesse.append(prozess(17, None, benutzer=Ps.NoSuchProcess, name=None))
    r.prs.append({"number": 2, "headRefName": "woanders", "autoMergeRequest": {"a": 1}})
    r.prs.append({"number": 3, "headRefName": zweig, "autoMergeRequest": None})
    ordner(welt.dach / "leer")
    datei(welt.ablage / "ks-bau" / "fremd" / "x.txt")
    r.checks["kopf-3"] = "completed"
    r.nicht_lesbar = 218
    opencode([{"directory": str(welt.ort / "woanders")}])
    # Systemprozesse verweigern Befehlszeile und Benutzer: kein Grund, aber gezaehlt.
    r.prozesse.extend(prozess(1000 + i, None, benutzer=Ps.AccessDenied, name=None) for i in range(137))
    del r.ghs[:]
    capsys.readouterr()
    assert zieh(r, "ks-bau", "neu", "--bekannt", str(welt.ablage / "ks-bau" / "fremd")) == 0
    ausgabe = text(capsys)
    assert "218" in ausgabe and "137 Prozesse" in ausgabe
    heil(r, "ks-bau", "neu")
    # Eine Messung: die Liste und je PR mit hiesigem Zweig ein Check-Run.
    assert [a[0] for a in r.ghs] == ["pr", "api"] and all("Hans-Henschel/ks-bau" in " ".join(a) for a in r.ghs)
    assert "/commits/kopf-3/check-runs?check_name=Mergify%20Merge%20Queue" in r.ghs[1][1]

    # Die Abfrage an OpenCode geht ueber den Weg, dessen Zeitgrenze auch an einer `.cmd`-Huelle greift.
    grenzen = []

    def haengt(self, argv, cwd, erlaubt=(0,), zeit=None, umgebung=None):
        grenzen.append(zeit)
        raise subprocess.TimeoutExpired(argv, zeit)

    with monkeypatch.context() as mp:
        mp.setattr(sm.shutil, "which", lambda name: str(welt.ort / "opencode.cmd"))
        mp.setattr(sm.ot.Naht, "prozess", haengt)
        with pytest.raises(sm.Vorbedingung):
            sm.opencode_orte()
    assert grenzen == [30]


def mock_fehler(*a, **k):
    raise OSError("nicht lesbar")


def journal_roh(welt):
    pfad = welt.ort / "_betrieb" / "umzug" / "umbenennen_ks-bau.json"
    return pfad.read_bytes() if pfad.is_file() else None


def test_orca_schritt_wird_nachgeholt_und_zurueckgenommen(umgebung, capsys):
    welt = umgebung
    r = Rechner(welt, neue_baeume=False)
    alt, neu = r.alt["ks-bau"], r.neu["ks-bau"]
    schalter(welt, "ks-bau")
    r.basis["id-ks-bau"] = str(welt.ort / "ks-bau")

    # Verlauf scheitert (Rest einer frueheren Kopie): Ordner bleibt am Ziel, Orca noch unberuehrt.
    for pfad in (alt, neu):
        name = kv.kodiere(str(pfad))
        if pfad == alt:
            ordner(welt.ort / "claude" / name)
        else:
            rest = ordner(welt.ort / "claude" / (name + kv.ZWISCHEN_ENDUNG))
    capsys.readouterr()
    assert zieh(r, "ks-bau") == 1
    assert "ks_claude_verlauf.py kopieren" in text(capsys)
    assert (neu / ".git").is_dir() and journal(welt)["schritte"]["verlauf"] == "begonnen"
    rest.rmdir()

    r.orca_aus = ("repo", "add")
    capsys.readouterr()
    assert zieh(r, "ks-bau") == 1
    ausgabe = text(capsys)
    assert "orca repo add --path" in ausgabe and "orca repo hide --repo" in ausgabe
    assert "--external-worktree-visibility show" in ausgabe
    assert "umbenennen --projekt ks-bau --nach neu --ja-echt" in ausgabe
    assert "umbenennen --projekt ks-bau --nach alt --ja-echt" in ausgabe
    assert (neu / ".git").is_dir() and journal(welt)["schritte"]["orca"] == "begonnen"

    r.orca_aus = None
    del r.aufrufe[:], r.gits[:]
    assert zieh(r, "ks-bau") == 0                             # holt nur das Offene nach
    assert not [a for a, _ in r.gits if a[:2] == ("worktree", "repair")]
    assert gleich(r.basis[r.kennung(neu)], welt.ort / "ks-bau")
    assert "id-ks-bau" in r.versteckt and r.kennung(neu) not in r.versteckt
    assert journal(welt)["schritte"]["orca"] == "geprueft"
    assert {x["externalWorktreeVisibility"] for x in r.repos} == {"show"}

    schalter(welt, "ks-bau", "alt")
    del r.aufrufe[:]
    assert zieh(r, "ks-bau", "alt") == 0
    assert "id-ks-bau" not in r.versteckt and r.kennung(neu) in r.versteckt
    assert gleich(r.basis["id-ks-bau"], welt.dach)
    assert not [a for a in r.aufrufe if a[:2] == ("repo", "add")]   # der alte Eintrag wird eingeblendet

    schalter(welt, "ks-bau")
    del r.aufrufe[:]
    assert zieh(r, "ks-bau") == 0
    assert r.kennung(neu) not in r.versteckt and "id-ks-bau" in r.versteckt
    assert not [a for a in r.aufrufe if a[:2] == ("repo", "add")]

    # Das ausgeblendete Repo aus dem Journal gibt es in Orca nicht mehr: anmelden statt einblenden.
    assert journal(welt)["versteckt"]
    r.repos = [x for x in r.repos if x["id"] != "id-ks-bau"]
    r.versteckt.discard("id-ks-bau")
    schalter(welt, "ks-bau", "alt")
    del r.aufrufe[:]
    assert zieh(r, "ks-bau", "alt") == 0
    assert [a for a in r.aufrufe if a[:2] == ("repo", "add")]
    assert r.kennung(alt) not in r.versteckt and r.kennung(neu) in r.versteckt
    schalter(welt, "ks-bau")
    assert zieh(r, "ks-bau") == 0
    # Auch der Ersatz-Befehl nennt keine Id, die `repo list` am Ziel nicht fuehrt.
    u = SimpleNamespace(projekt="kalter-stern", quelle=str(alt), ziel=str(neu))
    zeilen = " ".join(sm.ersatz_befehle(u, "orca", {sm.ot.norm(neu): "id-weg"}, {}, []))
    assert "id-weg" not in zeilen and "repo add" in zeilen

    # kalter-stern: keine Basis. Am Ziel steht schon ein ausgeblendetes Repo, von dem kein Journal weiss.
    r.repos.append({"id": "id-vorher", "path": str(r.neu["kalter-stern"]), "externalWorktreeVisibility": "hide"})
    r.versteckt.add("id-vorher")
    del r.aufrufe[:]
    assert zieh(r, "kalter-stern") == 0
    assert not [a for a in r.aufrufe if a[:2] in (("project", "setup-update"), ("repo", "add"))]
    assert "id-kalter-stern" in r.versteckt and "id-vorher" not in r.versteckt

    # Zwei Repos am selben Pfad: der Schritt bricht mit beiden Ids ab.
    r.repos.append({"id": "id-doppelt", "path": str(r.alt["kalter-stern"])})
    capsys.readouterr()
    assert zieh(r, "kalter-stern", "alt") == 1
    ausgabe = text(capsys)
    assert "id-kalter-stern" in ausgabe and "id-doppelt" in ausgabe
    assert "id-kalter-stern" in r.versteckt and "id-vorher" not in r.versteckt
    r.repos.pop()
    assert zieh(r, "kalter-stern", "alt") == 0
    assert "id-kalter-stern" not in r.versteckt and "id-vorher" in r.versteckt


def test_orca_angaben_der_baeume_bleiben_erhalten(umgebung, monkeypatch, capsys):
    welt = umgebung
    monkeypatch.setattr(sm, "ORCA_PAUSE_S", 0)
    r = Rechner(welt)
    code, code_neu = r.alt["ks-bau"], r.neu["ks-bau"]
    papier, papier_neu = r.alt["kalter-stern"], r.neu["kalter-stern"]
    (sieben, acht), papier_sieben = r.baeume["ks-bau"], r.baeume["kalter-stern"][0]
    r.setze_angaben(code, sieben, linkedIssue=7, displayName="Name sieben", displayNameMode="manual",
                    parentWorktreeId=r.eintrag(code, code)["id"])
    r.setze_angaben(code, acht, displayName="von selbst", parentWorktreeId=r.eintrag(code, sieben)["id"])
    r.setze_angaben(papier, papier_sieben, displayName="Papier sieben", displayNameMode="manual",
                    parentWorktreeId=r.eintrag(code, sieben)["id"])

    def pruefe(code_ort, papier_ort, name):
        grund, baum = r.eintrag(code_ort, code_ort), r.eintrag(code_ort, sieben)
        assert (baum["linkedIssue"], baum["displayName"], baum["parentWorktreeId"]) == (7, name, grund["id"])
        zweiter = r.eintrag(code_ort, acht)
        assert zweiter["parentWorktreeId"] == baum["id"]
        kind = r.eintrag(papier_ort, papier_sieben)
        assert (kind["displayName"], kind["parentWorktreeId"]) == ("Papier sieben", baum["id"])

    # Orca uebernimmt nichts: offen, Exit 1, fertige Befehle, die Quelle bleibt sichtbar.
    r.set_wirkt = False
    capsys.readouterr()
    assert zieh(r, "ks-bau") == 1
    ausgabe = text(capsys)
    for teil in ("orca worktree set --worktree", "--issue 7", "'Name sieben'", "--parent-worktree",
                 "orca repo hide --repo"):
        assert teil in ausgabe, teil
    assert journal(welt)["schritte"]["orca"] == "begonnen" and "id-ks-bau" not in r.versteckt
    r.set_wirkt = True
    assert zieh(r, "ks-bau") == 0
    pruefe(code_neu, papier, "Name sieben")
    # Der von selbst vergebene Name wird nicht festgeschrieben.
    assert r.eintrag(code_neu, acht)["displayNameMode"] == "automatic"
    assert "id-ks-bau" in r.versteckt

    assert zieh(r, "kalter-stern") == 0
    pruefe(code_neu, papier_neu, "Name sieben")               # Eltern liegen im anderen Repo

    # Rueckweg: was am neuen Ort geaendert wurde, kommt mit zurueck.
    r.setze_angaben(code_neu, sieben, displayName="Neuer Name")
    assert zieh(r, "kalter-stern", "alt") == 0
    assert zieh(r, "ks-bau", "alt") == 0
    pruefe(code, papier, "Neuer Name")

    # Zurueck aus einem Stand, in dem die Angaben noch nicht nachgezogen waren; dann ein Journal ohne das Feld.
    abbruch_mitten(monkeypatch, r, "ks-bau", "neu", "orca")
    assert zieh(r, "ks-bau", "alt") == 0
    pruefe(code, papier, "Neuer Name")
    abbruch_mitten(monkeypatch, r, "ks-bau", "neu", "orca")
    pfad = welt.ort / "_betrieb" / "umzug" / "umbenennen_ks-bau.json"
    alt_fassung = journal(welt)
    del alt_fassung["orca_vorher"]
    pfad.write_text(json.dumps(alt_fassung), encoding="utf-8")
    assert zieh(r, "ks-bau") == 0


def test_eltern_verweis_auf_alten_eintrag_bleibt_erhalten(umgebung, monkeypatch, capsys):
    monkeypatch.setattr(sm, "ORCA_PAUSE_S", 0)
    r = Rechner(umgebung)
    code, neu = r.alt["ks-bau"], r.neu["ks-bau"]
    sieben, acht = r.baeume["ks-bau"]
    assert zieh(r, "ks-bau") == 0
    # Ein Chat am alten Eintrag startet ein Kind: dessen Eltern-Id nennt das ausgeblendete Repo.
    r.setze_angaben(neu, acht, parentWorktreeId="id-ks-bau::" + str(sieben))

    capsys.readouterr()
    assert zieh(r, "ks-bau", "alt") == 0
    assert "Verweis entfaellt" not in text(capsys)
    assert r.eintrag(code, acht)["parentWorktreeId"] == r.eintrag(code, sieben)["id"]


@pytest.mark.parametrize("fall", ["eltern-schon-weg", "eltern-spaeter-weg", "neuere-angaben", "rueckweg-halb",
                                  "repo-nicht-gefuehrt"])
def test_orca_angaben_bei_halbem_stand_und_fehlenden_eltern(umgebung, monkeypatch, capsys, fall):
    welt = umgebung
    monkeypatch.setattr(sm, "ORCA_PAUSE_S", 0)
    r = Rechner(welt)
    code, neu = r.alt["ks-bau"], r.neu["ks-bau"]
    sieben, acht = r.baeume["ks-bau"]

    def angaben(ort, pfad):
        e = r.eintrag(ort, pfad)
        return e["linkedIssue"], e["displayName"], e["parentWorktreeId"]

    def acht_entfernen():
        (acht / "frei.txt").unlink()
        git(neu if (neu / ".git").is_dir() else code, "worktree", "remove", str(acht))
        r.baeume["ks-bau"].remove(acht)

    if fall == "repo-nicht-gefuehrt":
        r.repos = [x for x in r.repos if x["id"] != "id-ks-bau"]
        capsys.readouterr()
        assert zieh(r, "ks-bau") == 0
        assert "--parent-environment" in text(capsys)         # Eltern anderer Rechner: nur von Hand
        heil(r, "ks-bau", "neu")
        assert r.kennung(neu)
        return

    eltern = r.eintrag(code, acht)["id"]
    r.setze_angaben(code, sieben, linkedIssue=7, displayName="Name sieben", displayNameMode="manual",
                    parentWorktreeId=eltern)

    if fall == "eltern-schon-weg":
        acht_entfernen()                                      # Orca fuehrt den Eltern-Eintrag schon vorher nicht
        capsys.readouterr()
        assert zieh(r, "ks-bau") == 0
        assert acht.as_posix() in text(capsys)
        assert journal(welt)["orca_vorher"][0]["eltern"] is None
        assert angaben(neu, sieben) == (7, "Name sieben", None)
        return

    if fall == "eltern-spaeter-weg":
        r.orca_aus = ("repo", "add")
        assert zieh(r, "ks-bau") == 1
        r.orca_aus = None
        acht_entfernen()
        capsys.readouterr()
        assert zieh(r, "ks-bau") == 0
        assert acht.as_posix() in text(capsys)
        assert angaben(neu, sieben) == (7, "Name sieben", None)
        assert journal(welt)["schritte"]["orca"] == "geprueft"
        return

    r.setze_angaben(code, code, displayName="Grund", displayNameMode="manual")
    papier, kind = r.alt["kalter-stern"], r.baeume["kalter-stern"][0]
    r.setze_angaben(papier, kind, parentWorktreeId=r.eintrag(code, sieben)["id"])

    if fall == "neuere-angaben":
        r.orca_aus = ("worktree", "set")                      # angemeldet, aber noch nichts nachgezogen
        assert zieh(r, "ks-bau") == 1
        r.orca_aus = None
        anderes = r.eintrag(neu, neu)["id"]
        r.setze_angaben(neu, sieben, linkedIssue=99, displayName="neuer", displayNameMode="manual",
                        parentWorktreeId=anderes)
        assert zieh(r, "ks-bau") == 0
        assert angaben(neu, sieben) == (99, "neuer", anderes)
        assert angaben(neu, neu)[1] == "Grund"                # Luecke: aus dem Journal
        assert angaben(papier, kind)[2] == r.eintrag(neu, sieben)["id"]     # zeigte noch auf die Quelle
        return

    r.orca_aus = ("repo", "add")
    assert zieh(r, "ks-bau") == 1
    r.orca_aus = None
    r.setze_angaben(code, sieben, linkedIssue=99, displayName="spaeter")   # Orca fuehrt noch das alte Repo
    assert zieh(r, "ks-bau", "alt") == 0
    assert angaben(code, sieben) == (99, "spaeter", eltern)


def test_vorschau_aendert_nichts_und_nennt_handgriffe(umgebung, capsys):
    welt = umgebung
    r = Rechner(welt, neue_baeume=False)
    alt, neu = r.alt["ks-bau"], r.neu["ks-bau"]
    ordner(welt.dach / "leer")

    def handgriffe(ausgabe, code):
        for name in ("herzschlag_umstellen.py", "codex_haken_einrichten.py", "ks_ort_abgleich.py"):
            assert "%s/scripts/%s" % (code.as_posix(), name) in ausgabe, name
        assert "--schreiben" in ausgabe and "pruefen --ort" in ausgabe

    vorher = stand(welt)
    capsys.readouterr()
    assert lauf(r, "ks-bau") == 0
    ausgabe = text(capsys)
    assert neu.as_posix() in ausgabe and alt.as_posix() in ausgabe and (welt.dach / "leer").as_posix() in ausgabe
    handgriffe(ausgabe, neu)
    assert "KS_RUNNER_SPERRPFAD" not in ausgabe
    assert lauf(r, "ks-bau", "--nach", "alt") == 0            # nie umgezogen: nichts zu tun
    assert stand(welt) == vorher and not (welt.ort / "_betrieb").exists()
    assert r.versteckt == set() and len(r.repos) == 2
    assert not [a for a, _ in r.gits if a[:2] == ("worktree", "repair")]

    capsys.readouterr()
    assert zieh(r, "ks-bau") == 0
    handgriffe(text(capsys), neu)                             # auch nach dem Lauf

    vorher = stand(welt)
    assert lauf(r, "kalter-stern") == 0
    ausgabe = text(capsys)
    handgriffe(ausgabe, neu)
    (zeile,) = [z for z in ausgabe.splitlines() if "KS_RUNNER_SPERRPFAD" in z]
    assert r.alt["kalter-stern"].as_posix() in zeile and r.neu["kalter-stern"].as_posix() in zeile
    assert stand(welt) == vorher and journal(welt, "kalter-stern") is None


def abbruch_mitten(monkeypatch, r, projekt, nach, schritt):
    with monkeypatch.context() as mp:
        mitten_in(mp, r, schritt)
        with pytest.raises(Absturz):
            zieh(r, projekt, nach)


@pytest.mark.parametrize("projekt", PROJEKTE)
def test_wiederaufnahme_mit_gekoppelten_rechnern(umgebung, monkeypatch, projekt):
    r = Rechner(umgebung, neue_baeume=False)
    if projekt == "kalter-stern":
        assert zieh(r, "ks-bau") == 0
    # Umbenannt, Orca kennt den neuen Pfad noch nicht: weiter ...
    abbruch_mitten(monkeypatch, r, projekt, "neu", "ordner")
    assert zieh(r, projekt) == 0
    heil(r, projekt, "neu")
    assert zieh(r, projekt, "alt") == 0
    # ... und zurueck.
    abbruch_mitten(monkeypatch, r, projekt, "neu", "ordner")
    assert zieh(r, projekt, "alt") == 0
    heil(r, projekt, "alt")


def test_orca_wird_zum_umbenennen_geschlossen_und_wieder_geoeffnet(umgebung, monkeypatch, capsys):
    welt = umgebung
    r = Rechner(welt, neue_baeume=False)
    alt, neu = r.alt["ks-bau"], r.neu["ks-bau"]
    echt = os.rename

    def rename(quelle, ziel):
        if r.app:                                   # Orca haelt offene Griffe auf `.git`
            raise PermissionError(13, "verweigert")
        r.folge.append("rename")
        echt(quelle, ziel)

    monkeypatch.setattr(os, "rename", rename)
    r.app = True

    # Ohne den Schalter ein Grund, der ihn nennt; die Befehle der Ausgabe tragen ihn.
    vorher = stand(welt)
    capsys.readouterr()
    assert zieh(r, "ks-bau") == 2
    assert "--orca-schliessen" in text(capsys)
    assert lauf(r, "ks-bau", "--orca-schliessen") == 0
    assert "--nach neu --orca-schliessen --ja-echt" in text(capsys)
    assert stand(welt) == vorher and r.folge == []

    def offen(code, schritt):
        capsys.readouterr()
        assert zieh(r, "ks-bau", "neu", "--orca-schliessen") == code
        assert journal(welt)["schritte"]["ordner"] == schritt
        assert r.folge[0] == "schliessen" and "oeffnen" in r.folge and r.app
        ausgabe = text(capsys)
        r.folge.clear()
        return ausgabe

    # Die App schliesst nicht: nichts umbenannt.
    r.app_schliesst = False
    offen(1, "geplant")
    heil(r, "ks-bau", "alt")
    r.app_schliesst = True

    # Das Umbenennen scheitert: Orca ist trotzdem wieder offen.
    with monkeypatch.context() as mp:
        def verweigert(*a):
            raise PermissionError(13, "verweigert")
        mp.setattr(os, "rename", verweigert)
        offen(1, "geplant")
    heil(r, "ks-bau", "alt")

    # Strg+C mitten im Schritt: ebenso.
    with monkeypatch.context() as mp:
        echt_git = r.git

        def strg_c(*args, **kw):
            if args[:2] == ("worktree", "repair"):
                raise KeyboardInterrupt
            return echt_git(*args, **kw)
        mp.setattr(r, "git", strg_c)
        with pytest.raises(KeyboardInterrupt):
            zieh(r, "ks-bau", "neu", "--orca-schliessen")
    assert r.folge == ["schliessen", "rename", "oeffnen"] and r.app
    r.folge.clear()
    assert zieh(r, "ks-bau", "neu", "--orca-schliessen") == 0      # am Ziel spielt der Schalter keine Rolle
    assert "schliessen" not in r.folge and "oeffnen" not in r.folge
    heil(r, "ks-bau", "neu")
    assert zieh(r, "ks-bau", "alt", "--orca-schliessen") == 0
    r.folge.clear()

    # Orca kommt nicht wieder: Umbenennen und Verweise gelten, nur der Orca-Schritt bleibt offen.
    r.app_oeffnet = False
    capsys.readouterr()
    assert zieh(r, "ks-bau", "neu", "--orca-schliessen") == 1
    assert "--nach neu --orca-schliessen --ja-echt" in text(capsys)
    heil(r, "ks-bau", "neu")
    schritte = journal(welt)["schritte"]
    assert (schritte["verweise"], schritte["verlauf"]) == ("geprueft", "geprueft")
    assert schritte["orca"] != "geprueft" and "orca" not in r.folge
    r.app_oeffnet = True
    assert zieh(r, "ks-bau") == 0
    assert zieh(r, "ks-bau", "alt") == 0
    r.folge.clear()

    # Der gute Fall; eine Sitzung in einem anderen Projekt ist nur ein Hinweis. Die Konsole faellt aus,
    # die Datei fuehrt den Verlauf trotzdem.
    r.app = True
    r.sitzungen.append(welt.ort / "anderswo")
    # Waehrend des Schliessens waechst eine ignorierte Datei: kein Inventar-Befund.
    r.beim_schliessen = lambda: (alt / "_runtime" / "merk.txt").write_text("ignoriert, laenger", encoding="utf-8")
    capsys.readouterr()
    assert zieh(r, "ks-bau", "neu", "--orca-schliessen") == 0
    r.beim_schliessen = lambda: None
    assert "1 Sitzungen" in text(capsys)
    assert r.folge[:4] == ["schliessen", "rename", "repair", "oeffnen"] and "orca" in r.folge[4:]
    heil(r, "ks-bau", "neu")
    assert not alt.exists()

    protokoll = welt.ort / "_betrieb" / "umzug" / "umbenennen_ks-bau.log"
    for teil in ("1 Sitzungen", "Notfall-Befehl", str(neu)):   # auch die Zeilen vor der ersten Wirkung
        assert teil in protokoll.read_text(encoding="utf-8"), teil
    zeilen = protokoll.read_text(encoding="utf-8").count("\n")

    def konsole_weg(*a, **k):
        raise OSError("Konsole weg")

    with monkeypatch.context() as mp:
        mp.setattr("builtins.print", konsole_weg)
        assert zieh(r, "ks-bau", "alt", "--orca-schliessen") == 0
    heil(r, "ks-bau", "alt")
    assert protokoll.read_text(encoding="utf-8").count("\n") > zeilen

    # Wo das Schliessen nicht unterstuetzt ist, ist der Schalter ein Grund.
    r.folge.clear()
    r.app = False
    monkeypatch.setattr(r, "orca_schliessen_geht", lambda: False)
    assert zieh(r, "ks-bau", "neu", "--orca-schliessen") == 2
    assert r.folge == []


def test_prozess_mit_skript_aus_der_grundkopie_ist_halter(umgebung, capsys):
    welt = umgebung
    r = Rechner(welt, neue_baeume=False)
    haupt = r.alt["ks-bau"]
    skript = str(haupt / "scripts" / "herzschlag_dauer.py")

    # Arbeitsordner woanders, keine offene Datei: nur die Befehlszeile verraet ihn.
    for zeile in (["python.exe", "-B", skript, "schleife"], ["python.exe", "--datei=%s" % skript],
                  ["cmd.exe", "/c", 'python "%s" schleife' % skript]):
        r.prozesse[:] = [prozess(31, zeile, cwd=welt.ort)]
        capsys.readouterr()
        assert zieh(r, "ks-bau") == 2, zeile
        ausgabe = text(capsys)
        assert "PID 31" in ausgabe and "Herzschlag" in ausgabe
        assert (haupt / ".git").is_dir() and journal(welt) is None

    # Nachbar-Ordner mit gleichem Anfang, eigener Prozess und seine Eltern zaehlen nicht.
    r.eltern[:] = [prozess(32, ["python", skript], cwd=welt.ort)]
    r.prozesse[:] = [prozess(31, ["python", str(haupt) + "-alt/x.py"], cwd=welt.ort), r.eltern[0],
                     prozess(os.getpid(), ["python", skript], cwd=welt.ort)]
    assert zieh(r, "ks-bau") == 0
    heil(r, "ks-bau", "neu")


def app_prozesse(monkeypatch, tmp_path, prozesse):
    """`psutil.process_iter` und `LOCALAPPDATA` nachgebaut. `prozesse`: (PID, Teilpfad unter LOCALAPPDATA, Argumente)."""
    import psutil
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    erg = [SimpleNamespace(pid=pid, info={"name": teil.rsplit("/", 1)[-1]},
                           exe=lambda pfad=os.path.join(str(tmp_path), *teil.split("/")): pfad,
                           cmdline=lambda zeile=list(argumente): zeile)
           for pid, teil, argumente in prozesse]
    monkeypatch.setattr(psutil, "process_iter", lambda attrs=None: list(erg))


def test_orca_kommandozeile_zaehlt_nicht_als_app(monkeypatch, tmp_path):
    app = "Programs/orca/"
    app_prozesse(monkeypatch, tmp_path, [
        (1, app + "Orca.exe", []),
        (2, app + "Orca.exe", ["--type=renderer"]),
        (3, app + "resources/runtime/bun-aot/orca-runtime.exe", []),
        (4, app + "resources/bin/orca-sidecar.exe", ["watch"]),
        (5, app + "resources/bin/orca.exe", ["worktree", "wait"]),      # die Kommandozeile
        (6, app + "Orca.exe", ["--type=crashpad-handler"]),
        (7, "Orca/daemon-host-profiles/x/Orca.exe", []),                # der Terminal-Dienst
    ])
    assert sorted(sm.orca_app_prozesse()) == [1, 2, 3, 4]


def langsame_app(monkeypatch, endet_bei):
    """Die alte App endet erst `endet_bei` Sekunden nach dem Schliessen. Uhr, `orca` und PowerShell sind
    nachgebaut. Rueckgabe: (Uhr, `alte_app()`, `app_da()`, Start-Zeiten der neuen App)."""
    uhr = [0.0]
    neu_gestartet = []

    def alte_app():
        return uhr[0] < endet_bei

    def app_da():
        return alte_app() or bool(neu_gestartet)

    class Naht:
        def prozess(self, befehl, *a, **kw):
            if not alte_app():                          # `orca open` bei laufender App startet nichts
                neu_gestartet.append(uhr[0])

        def orca(self, *args, **kw):
            return {"app": {"running": app_da()}, "runtime": {"reachable": app_da(), "state": "ready"}}

    def schlafen(sekunden):
        uhr[0] += sekunden

    monkeypatch.setattr(sm, "time", SimpleNamespace(monotonic=lambda: uhr[0], sleep=schlafen))
    monkeypatch.setattr(sm, "_ALTE_APP", set())
    monkeypatch.setattr(sm.subprocess, "run", lambda *a, **kw: None)
    monkeypatch.setattr(sm.ot, "Naht", Naht)
    return uhr, alte_app, app_da, neu_gestartet


@pytest.mark.parametrize("endet_bei, bereit", [(25, True), (1000, False)])
def test_langsames_schliessen_laesst_orca_nicht_zu(monkeypatch, endet_bei, bereit):
    """Die App endet nach der Schliess-Grenze: nie "bereit", solange die alte noch lebt."""
    uhr, alte_app, app_da, neu_gestartet = langsame_app(monkeypatch, endet_bei)
    monkeypatch.setattr(sm, "orca_app_prozesse", lambda: [41] if alte_app() else [42] if neu_gestartet else [])

    assert sm.orca_schliessen() is False
    assert sm.orca_oeffnen() is bereit
    if bereit:
        uhr[0] += 60                                    # auch spaeter ist Orca noch offen
        assert app_da() and not alte_app()


def test_lesefehler_beim_warten_wird_wiederholt(monkeypatch, tmp_path):
    """Ein gerade endender Prozess ist einmal nicht lesbar: je einmal beim Schliessen und beim Oeffnen."""
    import psutil
    uhr, alte_app, app_da, neu_gestartet = langsame_app(monkeypatch, 25)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    exe = os.path.join(str(tmp_path), "Programs", "orca", "Orca.exe")
    unlesbar = [3, 22]                                  # Zeitpunkte: im Schliessen (Grenze 20 s), danach

    def pfad():
        if unlesbar and uhr[0] >= unlesbar[0]:
            unlesbar.pop(0)
            raise psutil.AccessDenied(41)
        return exe

    def prozesse(attrs=None):
        pids = [41] if alte_app() else [42] if neu_gestartet else []
        return [SimpleNamespace(pid=pid, info={"name": "Orca.exe"}, exe=pfad, cmdline=lambda: []) for pid in pids]

    monkeypatch.setattr(psutil, "process_iter", prozesse)

    assert sm.orca_schliessen() is False
    assert sm.orca_oeffnen() is True
    assert app_da() and not alte_app() and not unlesbar

    # Bleibt er unlesbar, wird das nach der Grenze gemeldet; die Messung davor ist sofort streng.
    uhr[0] = 0.0
    neu_gestartet.clear()
    unlesbar[:] = [0]
    with pytest.raises(sm.Vorbedingung):
        sm.orca_schliessen()
    assert uhr[0] == 0.0
    unlesbar[:] = [0.5] * 100
    with pytest.raises(sm.Vorbedingung):
        sm.orca_schliessen()
    assert uhr[0] >= sm.ORCA_SCHLIESSEN_S


def test_wiederaufnahme_am_ziel_ignoriert_befehlszeilen(umgebung):
    welt = umgebung
    r = Rechner(welt, neue_baeume=False)
    r.orca_aus = ("repo", "add")
    assert zieh(r, "ks-bau") == 1                       # umbenannt, der Orca-Schritt ist offen
    heil(r, "ks-bau", "neu")
    r.orca_aus = None

    # Der Herzschlag-Dauerlauf laeuft inzwischen mit dem Skript aus der neuen Grundkopie.
    skript = str(r.neu["ks-bau"] / "scripts" / "herzschlag_dauer.py")
    r.prozesse[:] = [prozess(31, ["python.exe", "-B", skript, "schleife"], cwd=welt.ort)]
    assert zieh(r, "ks-bau") == 0
    assert journal(welt)["schritte"]["orca"] == "geprueft"


def orca_liest_spaet(monkeypatch, r):
    """Gestellte Uhr statt Warten. `spaet`: {(Repo-Id, normierter Pfad): ab welcher Sekunde Orca den Eintrag
    in `worktree list` fuehrt}."""
    uhr, spaet, echt = [0.0], {}, r.orca

    def schlafen(sekunden):
        uhr[0] += sekunden

    def orca(*args):
        ergebnis = echt(*args)
        if args[:2] == ("worktree", "list"):
            ergebnis["worktrees"] = [e for e in ergebnis["worktrees"] if uhr[0] >= spaet.get(r.schluessel(e), 0)]
        return ergebnis

    monkeypatch.setattr(sm, "time", SimpleNamespace(monotonic=lambda: uhr[0], sleep=schlafen,
                                                    strftime=time.strftime))
    monkeypatch.setattr(r, "orca", orca)
    return uhr, spaet


def test_spaet_gelesene_eintraege_verlieren_keinen_verweis(umgebung, monkeypatch, capsys):
    welt = umgebung
    r = Rechner(welt)
    uhr, spaet = orca_liest_spaet(monkeypatch, r)
    code, neu, papier = r.alt["ks-bau"], r.neu["ks-bau"], r.alt["kalter-stern"]
    sieben, acht = r.baeume["ks-bau"]
    kind = r.baeume["kalter-stern"][0]
    r.setze_angaben(code, sieben, parentWorktreeId=r.eintrag(code, acht)["id"])
    r.setze_angaben(papier, kind, parentWorktreeId=r.eintrag(code, sieben)["id"])

    def verweise(ort):
        return (r.eintrag(ort, sieben)["parentWorktreeId"] == r.eintrag(ort, acht)["id"]
                and r.eintrag(papier, kind)["parentWorktreeId"] == r.eintrag(ort, sieben)["id"])

    def spaete(repo_id, ab):
        spaet.clear()
        spaet.update({(repo_id, sm.ot.norm(acht)): ab, ("id-kalter-stern", sm.ot.norm(kind)): ab})

    # Nach dem Neustart liest Orca das Kind und den Eltern-Eintrag erst nach 10 s ein.
    r.orca_aus = ("repo", "add")
    assert zieh(r, "ks-bau") == 1
    r.orca_aus = None
    spaete("id-1", 10)                                    # "id-1": das neu angemeldete Repo
    assert zieh(r, "ks-bau") == 0
    assert verweise(neu)

    # Kommen sie gar nicht: nach der Grenze offen statt fertig, die Wiederholung holt es nach.
    r.orca_aus = ("repo", "unhide")
    assert zieh(r, "ks-bau", "alt") == 1
    r.orca_aus = None
    spaete("id-ks-bau", float("inf"))
    vorher = uhr[0]
    assert zieh(r, "ks-bau", "alt") == 1
    assert 90 <= uhr[0] - vorher <= 90 + sm.ORCA_PAUSE_S
    assert journal(welt)["schritte"]["orca"] != "zurueck" and "id-1" not in r.versteckt
    spaet.clear()
    assert zieh(r, "ks-bau", "alt") == 0
    assert verweise(code)


def test_neu_angemeldetes_repo_behaelt_den_verweis(umgebung, monkeypatch):
    welt = umgebung
    r = Rechner(welt)
    orca_liest_spaet(monkeypatch, r)
    code, neu, papier = r.alt["ks-bau"], r.neu["ks-bau"], r.alt["kalter-stern"]
    sieben, kind = r.baeume["ks-bau"][0], r.baeume["kalter-stern"][0]
    r.setze_angaben(papier, kind, parentWorktreeId=r.eintrag(code, sieben)["id"])
    r.orca_aus = ("repo", "add")
    assert zieh(r, "ks-bau") == 1
    r.orca_aus = None

    # Das Papier-Repo wird in Orca entfernt und doppelt neu angemeldet: zwei Treffer bleiben offen.
    r.repos = [x for x in r.repos if x["id"] != "id-kalter-stern"]
    r.repos += [{"id": k, "path": str(papier), "externalWorktreeVisibility": "show"} for k in ("id-a", "id-b")]

    def eltern(repo_id):
        return {e["id"]: e for e in r.eintraege()}["%s::%s" % (repo_id, kind)]["parentWorktreeId"]

    assert zieh(r, "ks-bau") == 1
    assert journal(welt)["schritte"]["orca"] == "begonnen"
    r.versteckt.add("id-b")                               # ein ausgeblendetes zaehlt nicht
    assert zieh(r, "ks-bau") == 0
    assert eltern("id-a") == r.eintrag(neu, sieben)["id"]


def test_umzug_beginnt_nur_mit_vollstaendiger_orca_liste(umgebung, monkeypatch, capsys):
    welt = umgebung
    r = Rechner(welt)
    uhr, spaet = orca_liest_spaet(monkeypatch, r)
    code, neu, papier = r.alt["ks-bau"], r.neu["ks-bau"], r.alt["kalter-stern"]
    acht, kind = r.baeume["ks-bau"][1], r.baeume["kalter-stern"][0]
    r.setze_angaben(code, acht, linkedIssue=8)
    # Je ein Baum des bewegten und eines anderen Repos fehlt noch in Orca.
    spaet.update({("id-ks-bau", sm.ot.norm(acht)): float("inf"),
                  ("id-kalter-stern", sm.ot.norm(kind)): float("inf")})

    vorher = stand(welt)
    for argv in (("--nach", "neu"), ("--nach", "neu", "--ja-echt")):        # Vorschau und Lauf
        capsys.readouterr()
        assert lauf(r, "ks-bau", *argv) == 2, argv
        ausgabe = text(capsys)
        assert acht.as_posix() in ausgabe and kind.as_posix() in ausgabe
    assert stand(welt) == vorher and uhr[0] == 0              # nichts geschrieben, nicht gewartet

    # Genau der genannte Pfad ist ausgenommen.
    assert lauf(r, "ks-bau", "--bekannt", str(acht)) == 2
    capsys.readouterr()
    assert lauf(r, "ks-bau", "--bekannt", str(acht), str(kind)) == 0
    ausgabe = text(capsys)
    assert acht.as_posix() in ausgabe and kind.as_posix() in ausgabe

    # Ein Repo, dessen Baeume Git nicht nennen kann, ist ein Grund; ein ausgeblendetes oder ohne Git nicht.
    spaet.clear()
    kaputt = ordner(welt.ort / "kaputt")
    ordner(kaputt / ".git")
    r.repos.append({"id": "id-kaputt", "path": str(kaputt)})
    assert lauf(r, "ks-bau") == 2
    r.versteckt.add("id-kaputt")
    r.repos.append({"id": "id-ohne-git", "path": str(ordner(welt.ort / "ohne-git"))})
    assert zieh(r, "ks-bau") == 0
    assert r.eintrag(neu, acht)["linkedIssue"] == 8 and (papier / ".git").is_dir()


def test_rest_ordner_ohne_git_haelt_den_umzug_nicht_auf(umgebung, monkeypatch, capsys):
    welt = umgebung
    r = Rechner(welt)
    uhr, _ = orca_liest_spaet(monkeypatch, r)
    code, neu, papier = r.alt["ks-bau"], r.neu["ks-bau"], r.alt["kalter-stern"]
    sieben, kind = r.baeume["ks-bau"][0], r.baeume["kalter-stern"][1]      # nicht unter einem alten Dach
    r.setze_angaben(code, sieben, linkedIssue=7, parentWorktreeId=r.eintrag(papier, kind)["id"])
    r.orca_aus = ("repo", "add")
    assert zieh(r, "ks-bau") == 1
    r.orca_aus = None

    # Der Eltern-Baum ist in Git entfernt, sein Ordner bleibt mit einem Rest; Orca fuehrt sein Repo nicht mehr.
    (kind / "frei.txt").unlink()
    git(papier, "worktree", "remove", str(kind))
    (ordner(kind) / "rest.log").write_text("rest", encoding="utf-8")
    r.baeume["kalter-stern"].remove(kind)
    r.repos = [x for x in r.repos if x["id"] != "id-kalter-stern"]
    capsys.readouterr()
    assert zieh(r, "ks-bau") == 0
    assert kind.as_posix() in text(capsys) and uhr[0] < 90
    assert r.eintrag(neu, sieben)["linkedIssue"] == 7
    assert journal(welt)["schritte"]["orca"] == "geprueft"


def test_verweis_landet_nicht_am_eintrag_eines_anderen_repos(umgebung, monkeypatch, capsys):
    welt = umgebung
    r = Rechner(welt)
    uhr, spaet = orca_liest_spaet(monkeypatch, r)
    code, neu, papier = r.alt["ks-bau"], r.neu["ks-bau"], r.alt["kalter-stern"]
    sieben, kind = r.baeume["ks-bau"][0], r.baeume["kalter-stern"][0]
    richtig = r.eintrag(papier, kind)["id"]
    r.setze_angaben(code, sieben, linkedIssue=7, parentWorktreeId=richtig)
    r.repos.append({"id": "id-zweit", "path": str(papier), "externalWorktreeVisibility": "show"})
    r.orca_aus = ("repo", "add")
    assert zieh(r, "ks-bau") == 1
    r.orca_aus = None

    def eltern(ort):
        return r.eintrag(ort, sieben)["parentWorktreeId"]

    # Das gemerkte Repo liest den Eltern-Eintrag noch ein: nach der Grenze offen, die Nummer steht schon.
    spaet[("id-kalter-stern", sm.ot.norm(kind))] = float("inf")
    capsys.readouterr()
    assert zieh(r, "ks-bau") == 1
    assert kind.as_posix() in text(capsys)
    assert eltern(neu) is None and r.eintrag(neu, sieben)["linkedIssue"] == 7
    spaet[("id-kalter-stern", sm.ot.norm(kind))] = uhr[0] + 10
    assert zieh(r, "ks-bau") == 0
    assert eltern(neu) == richtig

    # Bewusst aufgegeben: der Schritt wird fertig, der Verweis nicht ersatzweise umgehaengt.
    r.orca_aus = ("repo", "unhide")
    assert zieh(r, "ks-bau", "alt") == 1
    r.orca_aus = None
    r.setze_angaben(code, sieben, parentWorktreeId=None)
    spaet[("id-kalter-stern", sm.ot.norm(kind))] = float("inf")
    capsys.readouterr()
    assert zieh(r, "ks-bau", "alt", "--bekannt", str(kind)) == 0
    assert kind.as_posix() in text(capsys) and eltern(code) is None


def test_gemerkt_wird_die_gepruefte_orca_liste(umgebung, monkeypatch, capsys):
    welt = umgebung
    r = Rechner(welt)
    uhr, spaet = orca_liest_spaet(monkeypatch, r)
    neu, acht = r.neu["ks-bau"], r.baeume["ks-bau"][1]
    r.setze_angaben(r.alt["ks-bau"], acht, linkedIssue=8)
    echt = sm.lies_orca_angaben

    def geschrumpft(*args):          # der Eintrag faellt erst zwischen Pruefung und Merken aus der Liste
        spaet[("id-ks-bau", sm.ot.norm(acht))] = float("inf")
        return echt(*args)

    monkeypatch.setattr(sm, "lies_orca_angaben", geschrumpft)
    vorher = stand(welt)
    capsys.readouterr()
    assert zieh(r, "ks-bau") == 2
    assert acht.as_posix() in text(capsys)
    assert stand(welt) == vorher and uhr[0] == 0              # nichts geschrieben, nicht gewartet

    monkeypatch.setattr(sm, "lies_orca_angaben", echt)
    spaet.clear()
    assert zieh(r, "ks-bau") == 0
    assert r.eintrag(neu, acht)["linkedIssue"] == 8


def test_verweis_geht_an_den_sichtbaren_eintrag_desselben_git(umgebung, monkeypatch, capsys):
    welt = umgebung
    r = Rechner(welt)
    orca_liest_spaet(monkeypatch, r)
    code, neu, papier = r.alt["ks-bau"], r.neu["ks-bau"], r.alt["kalter-stern"]
    sieben, kind = r.baeume["ks-bau"][0], r.baeume["kalter-stern"][0]
    gemerkt = r.eintrag(papier, kind)
    r.setze_angaben(code, sieben, parentWorktreeId=gemerkt["id"])
    r.orca_aus = ("repo", "add")
    assert zieh(r, "ks-bau") == 1
    r.orca_aus = None

    def eltern():
        return r.eintrag(neu, sieben)["parentWorktreeId"]

    # Am Ordner bleibt nur der Eintrag eines Repos mit anderem Git: offen, nichts umgehaengt.
    fremd = welt.ort / "fremd"
    repo(fremd)
    r.repos = [x for x in r.repos if x["id"] != "id-kalter-stern"]
    r.repos.append({"id": "id-fremd", "path": str(fremd), "externalWorktreeVisibility": "show"})
    ohne_fremd = r.orca

    def mit_fremd(*args):
        ergebnis = ohne_fremd(*args)
        if args[:2] == ("worktree", "list"):
            ergebnis["worktrees"].append({**gemerkt, "id": "id-fremd::%s" % kind})
        return ergebnis

    monkeypatch.setattr(r, "orca", mit_fremd)
    capsys.readouterr()
    assert zieh(r, "ks-bau") == 1
    assert kind.as_posix() in text(capsys) and eltern() is None
    assert journal(welt)["schritte"]["orca"] == "begonnen"

    # Das gemerkte Repo steht ausgeblendet weiter da, dasselbe Git ist neu angemeldet: dorthin.
    r.repos += [{"id": k, "path": str(papier), "externalWorktreeVisibility": "show"}
                for k in ("id-kalter-stern", "id-neu")]
    r.versteckt.add("id-kalter-stern")
    assert zieh(r, "ks-bau") == 0
    assert eltern() == "id-neu::%s" % kind


def test_ausgegebene_befehle_tragen_die_bestaetigung(umgebung, monkeypatch, capsys):
    welt = umgebung
    r = Rechner(welt, neue_baeume=False)
    namen = ("-debug.log", "_runtime/a.log")
    for name in namen:
        (r.alt["ks-bau"] / name).write_text("protokoll", encoding="utf-8")
    abbruch_mitten(monkeypatch, r, "ks-bau", "neu", "ordner")
    for name in namen:
        (r.neu["ks-bau"] / name).unlink()                 # Wegwerf-Dateien in tmp_path

    def befehl(ausgabe, marke):
        """Die Argumente des ausgegebenen Befehls hinter `marke`."""
        (zeile,) = [z for z in ausgabe.splitlines() if marke in z and " umbenennen --projekt " in z]
        return zeile[zeile.index(" umbenennen --projekt ", zeile.index(marke)) + 1:].split()

    capsys.readouterr()
    assert zieh(r, "ks-bau") == 1
    vorschlag = befehl(text(capsys), "Handgriff")
    assert vorschlag[-3:] == ["--abweichung-bestaetigt", "./-debug.log", "_runtime/a.log"]

    # Vorschau, dann die dort genannte Zeile; blockiert traegt "weiter" die Bestaetigung, "zurueck" nicht.
    assert sm.main([a for a in vorschlag if a != "--ja-echt"], naht=r) == 0
    ausfuehren = befehl(text(capsys), "Ausfuehren:")
    r.sitzungen.append(str(r.neu["ks-bau"]))
    assert sm.main(ausfuehren, naht=r) == 2
    ausgabe = text(capsys)
    assert "--abweichung-bestaetigt" not in befehl(ausgabe, "zurueck:")
    weiter = befehl(ausgabe, "weiter:")
    r.sitzungen.clear()
    assert sm.main(weiter, naht=r) == 0
    assert journal(welt)["schritte"]["orca"] == "geprueft"

    # Inzwischen versioniert: nicht bestaetigbar, also auch kein Vorschlag.
    abbruch_mitten(monkeypatch, r, "ks-bau", "alt", "ordner")
    haupt = r.alt["ks-bau"]
    git(haupt, "add", "frei.txt")
    git(haupt, "-c", "user.name=Probe", "-c", "user.email=probe@example.invalid", "commit", "-m", "spaeter")
    capsys.readouterr()
    assert zieh(r, "ks-bau", "alt") == 1
    ausgabe = text(capsys)
    assert "frei.txt" in ausgabe and "--abweichung-bestaetigt" not in ausgabe


def test_nicht_mehr_gefuehrter_eintrag_haelt_den_orca_schritt_nicht_auf(umgebung, monkeypatch, capsys):
    welt = umgebung
    r = Rechner(welt)
    orca_liest_spaet(monkeypatch, r)                      # gestellte Uhr: die Wartegrenze kostet keine Zeit
    code, neu = r.alt["ks-bau"], r.neu["ks-bau"]
    sieben, acht = r.baeume["ks-bau"]
    kind = r.baeume["kalter-stern"][0]
    r.setze_angaben(r.alt["kalter-stern"], kind, parentWorktreeId=r.eintrag(code, sieben)["id"])
    r.setze_angaben(code, acht, linkedIssue=8)
    r.orca_aus = ("repo", "add")
    assert zieh(r, "ks-bau") == 1
    r.orca_aus = None

    # Ein Baum des bewegten Repos, den Orca noch nicht eingelesen hat: der Schritt bleibt offen ...
    r.baeume["ks-bau"].remove(acht)
    assert zieh(r, "ks-bau") == 1
    assert journal(welt)["schritte"]["orca"] == "begonnen"
    r.baeume["ks-bau"].append(acht)

    # ... ein Eintrag eines anderen Repos, dessen Ordner noch steht, ist nur ein Hinweis.
    r.repos = [x for x in r.repos if x["id"] != "id-kalter-stern"]
    capsys.readouterr()
    assert zieh(r, "ks-bau") == 0
    assert kind.as_posix() in text(capsys) and kind.is_dir()
    assert journal(welt)["schritte"]["orca"] == "geprueft" and "id-ks-bau" in r.versteckt
    assert r.eintrag(neu, acht)["linkedIssue"] == 8


def test_benannte_inventar_abweichung_laesst_sich_bestaetigen(umgebung, monkeypatch, capsys):
    welt = umgebung
    r = Rechner(welt, neue_baeume=False)
    for name in ("a.log", "b.log"):
        (r.alt["ks-bau"] / "_runtime" / name).write_text("protokoll", encoding="utf-8")
    abbruch_mitten(monkeypatch, r, "ks-bau", "neu", "ordner")
    for name in ("a.log", "b.log"):
        (r.neu["ks-bau"] / "_runtime" / name).unlink()          # Wegwerf-Dateien in tmp_path

    capsys.readouterr()
    assert zieh(r, "ks-bau") == 1
    assert "--nach neu --ja-echt --abweichung-bestaetigt _runtime/a.log _runtime/b.log" in text(capsys)
    # Nur genau die benannten Dateien zaehlen: weder Platzhalter noch Ordner, und eine reicht nicht.
    for namen in (["_runtime/*"], ["_runtime"], ["_runtime/a.log"]):
        assert zieh(r, "ks-bau", "neu", "--abweichung-bestaetigt", *namen) == 1, namen
    assert zieh(r, "ks-bau", "neu", "--abweichung-bestaetigt", "_runtime/a.log", "_runtime/b.log") == 0
    heil(r, "ks-bau", "neu")
    assert journal(welt)["schritte"]["orca"] == "geprueft"


def test_ersatz_befehle_blenden_das_ziel_wieder_ein(umgebung, capsys):
    r = Rechner(umgebung, neue_baeume=False)
    r.repos.append({"id": "id-vorher", "path": str(r.neu["ks-bau"]), "externalWorktreeVisibility": "hide"})
    r.versteckt.add("id-vorher")                                # nur Orca weiss davon, kein Journal
    r.orca_aus = ("repo", "unhide")
    capsys.readouterr()
    assert zieh(r, "ks-bau") == 1
    zeilen = [z for z in text(capsys).splitlines() if z.startswith("Ersatz:")]
    (ein,) = [i for i, z in enumerate(zeilen) if "repo unhide --repo id:id-vorher" in z]
    (aus,) = [i for i, z in enumerate(zeilen) if "repo hide --repo id:id-ks-bau" in z]
    assert ein < aus
    r.orca_aus = None
    assert zieh(r, "ks-bau") == 0
    assert "id-vorher" not in r.versteckt and "id-ks-bau" in r.versteckt


def test_kalter_stern_wartet_auf_den_fertigen_umzug_von_ks_bau(umgebung, monkeypatch, capsys):
    r = Rechner(umgebung, neue_baeume=False)
    abbruch_mitten(monkeypatch, r, "ks-bau", "neu", "ordner")       # am neuen Ort, Verweise offen
    capsys.readouterr()
    assert zieh(r, "kalter-stern") == 2
    assert "--projekt ks-bau --nach neu --ja-echt" in text(capsys)
    assert (r.alt["kalter-stern"] / ".git").is_dir()
    assert zieh(r, "ks-bau") == 0
    assert zieh(r, "kalter-stern") == 0

    abbruch_mitten(monkeypatch, r, "kalter-stern", "alt", "ordner")  # spiegelbildlich zurueck
    capsys.readouterr()
    assert zieh(r, "ks-bau", "alt") == 2
    assert "--projekt kalter-stern --nach alt --ja-echt" in text(capsys)
    assert (r.neu["ks-bau"] / ".git").is_dir()
    assert zieh(r, "kalter-stern", "alt") == 0
    assert zieh(r, "ks-bau", "alt") == 0
    for p in PROJEKTE:
        heil(r, p, "alt")


@pytest.mark.parametrize("nach", ["neu", "alt"])
def test_abbruch_vor_dem_umbenennen_liest_die_baeume_neu(umgebung, monkeypatch, nach):
    welt = umgebung
    r = Rechner(welt)
    haupt, (baum, weg) = r.alt["ks-bau"], r.baeume["ks-bau"]
    with monkeypatch.context() as mp:
        absturz_nach_journal(mp, 1)                          # Journal begonnen, noch nicht umbenannt
        with pytest.raises(Absturz):
            zieh(r, "ks-bau")
    assert journal(welt)["baeume_offen"] and (haupt / ".git").is_dir()

    # Danach wird weitergearbeitet: ein neuer Stand, ein Baum weg, ein Baum dazu.
    git(baum, "-c", "user.name=Probe", "-c", "user.email=probe@example.invalid",
        "commit", "--allow-empty", "-m", "spaeter")
    (weg / "frei.txt").unlink()
    git(haupt, "worktree", "remove", str(weg))
    dazu = welt.ort / "ks-bau" / "9"
    git(haupt, "worktree", "add", "-b", "ticket/9-x", str(dazu))
    koepfe = {b: git(b, "rev-parse", "HEAD") for b in (baum, dazu)}

    for ziel in (nach, "alt" if nach == "neu" else "neu"):
        assert zieh(r, "ks-bau", ziel) == 0, ziel
        ort = (r.alt if ziel == "alt" else r.neu)["ks-bau"]
        for b, kopf in koepfe.items():
            gemeinsam, gelesen = git(b, "rev-parse", "--path-format=absolute", "--git-common-dir", "HEAD").splitlines()
            assert gleich(gemeinsam, ort / ".git") and gelesen == kopf, (ziel, b)
