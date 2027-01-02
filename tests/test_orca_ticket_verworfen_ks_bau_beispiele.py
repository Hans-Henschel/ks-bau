"""SYS-KSBAU-01 B'5.5 (#6092): Beispiel-Tests 1 bis 6 zu `ende --verworfen` mit Ordnern aus ks-bau.

Aufbau: der echte `ot.main(["ende", ...])`-Ablauf. Git ist echt, nur gegen lokale Bare-Remotes unter `tmp_path`
(`GIT_ALLOW_PROTOCOL=file` sperrt Netz-Zugriffe); gh und Orca sind Fakes auf Basis von `KWelt`. Die Tests pruefen
nur sichtbare Wirkungen (Remote-Zweige, Ordner, lokale Zweige, Orca-Eintraege, Ticket, Vermerk, Exit, Ausgabe).

Testgrenzen: faengt das sichtbare Ergebnis des Befehls; faengt nicht das echte Orca, das echte GitHub, die echte
PowerShell und einen zweiten Rechner.

Abweichungen: H6 - Git laeuft ueber den vorhandenen Helfer `_git` (stdin=DEVNULL, ohne timeout), derselbe, mit dem
`KWelt` ihre Welt baut; nur lokale Repos, keine Eingabe moeglich. V5 - die Probe unter Last steht noch aus (vor der
ersten Landung), weil der Bau-Auftrag nur den Lauf dieser Datei vorsieht.
"""

import base64
import contextlib
import io
import json
import re
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest
import ticket_sitzung as ts
from test_orca_ticket import Fake
from test_orca_ticket_4467_beispiele import NR, ZWEIG, _git
from test_orca_ticket_ruhen import handgriffe_abfangen, sitzung
from test_wksbau6_b7_u3 import KWelt

from scripts import orca_ticket as ot
from scripts import ticket_sitzung as ts_paket
from scripts import welle_merge

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echtes Git in Temp-Repos ist das Gepruefte: Sicherung auf dem Remote (samt Ablehnung "
                         "durch einen pre-receive-Hook) und Raeumen der Arbeitsordner.",
    zustaendig="ticket-6092",
)

WORT = "verwerfen, wird nicht gebraucht"
PROJEKT = "spielprobe"
EIGENTUEMER = welle_merge.TICKET_REPO.split("/")[0]
RECHNER = "zielrechner"


def _adresse(name):
    return f"https://github.com/{EIGENTUEMER}/{name}.git"


class VWelt(KWelt):
    """`KWelt` mit Ordnern an den Betriebs-Orten, GitHub-Herkunft je Repo und auf Wunsch einem Projekt-Werkstueck.

    Nichts gelandet und (ausser auf Wunsch) nichts gepusht."""

    def __init__(self, tmp_path, monkeypatch, *, projekt=False):
        ablage = tmp_path / "ablage"
        monkeypatch.setenv("KS_FREMD_ABLAGE", str(ablage))
        monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
        self.ablage = ablage
        self.projekt_dir = None
        self.projekt_entry = False
        self.adressen = {}
        super().__init__(tmp_path, monkeypatch, gepusht=False, code_gepusht=False)
        # Ordner an die Orte des Betriebs verschieben: Code unter `<Klon>.worktrees/<nr>`, Papier in der Ablage.
        self.code = self._verschieben(self.klon, self.code, tmp_path / "ks-bau.worktrees" / NR)
        self.target = self._verschieben(self.haupt, self.target, ablage / ts.PAPIER_PROJEKT / NR)
        self._adresse_merken(self.haupt, welle_merge.TICKET_REPO.split("/")[1])
        self._adresse_merken(self.klon, "ks-bau")
        if projekt:
            self._projekt_anlegen(tmp_path)
        monkeypatch.setattr(ts.wurzeln, "hauptordner_ort", lambda: str(self.haupt))
        for modul in (ts, ts_paket):
            self._herkunft_ersetzen(monkeypatch, modul)
        # Die Ersetzung aus `KWelt`, aber nur fuer diesen Rechner: ein Fern-Aufrufer sieht keinen Ordner.
        monkeypatch.setattr(ot, "worktrees", lambda naht, *a, **k: (
            [ot.Ziel(self.code, ZWEIG, repo=self.klon)] if naht is self and self.code.exists() else []))

    @staticmethod
    def _verschieben(repo, alt, neu):
        neu.parent.mkdir(parents=True, exist_ok=True)
        _git(repo, "worktree", "move", str(alt), str(neu))
        return neu

    def _projekt_anlegen(self, tmp_path):
        self.projekt_remote = tmp_path / "projekt_remote.git"
        self.projekt_haupt = self.ablage / PROJEKT / ts.GRUNDKOPIE
        self.projekt_dir = self.ablage / PROJEKT / NR
        self.projekt_haupt.parent.mkdir(parents=True, exist_ok=True)
        _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(self.projekt_remote))
        _git(tmp_path, "clone", "-q", str(self.projekt_remote), str(self.projekt_haupt))
        _git(self.projekt_haupt, "config", "core.autocrlf", "false")
        (self.projekt_haupt / "README.md").write_text("projekt\n", encoding="utf-8")
        _git(self.projekt_haupt, "add", "README.md")
        _git(self.projekt_haupt, "commit", "-q", "-m", "basis")
        _git(self.projekt_haupt, "branch", "-M", "main")
        _git(self.projekt_haupt, "push", "-q", "origin", "main")
        _git(self.projekt_haupt, "worktree", "add", "-q", "-b", ZWEIG, str(self.projekt_dir), "origin/main")
        (self.projekt_dir / "stueck.py").write_text("y = 2\n", encoding="utf-8")
        _git(self.projekt_dir, "add", "stueck.py")
        _git(self.projekt_dir, "commit", "-q", "-m", "werkstueck 1")
        self.projekt_kopf = _git(self.projekt_dir, "rev-parse", "HEAD")
        self.projekt_entry = True
        self.labels.add(ts.MARKE_PROJEKT + PROJEKT)
        self._adresse_merken(self.projekt_haupt, PROJEKT)

    # ---- Herkunft: nur `git remote get-url origin` wird ersetzt ----
    def _adresse_merken(self, repo, name):
        self.adressen[self._gemeinsam(repo)] = _adresse(name)

    @staticmethod
    def _gemeinsam(ordner):
        return ot.norm(_git(ordner, "rev-parse", "--path-format=absolute", "--git-common-dir", check=False))

    def _herkunft_ersetzen(self, monkeypatch, modul):
        echt = modul.git

        def git(*args, **kw):
            if args == ("remote", "get-url", "origin"):
                adresse = self.adressen.get(self._gemeinsam(kw.get("cwd") or self.haupt))
                if adresse:
                    return SimpleNamespace(stdout=adresse + "\n", stderr="", returncode=0)
            return echt(*args, **kw)

        monkeypatch.setattr(modul, "git", git)

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,)):
        if args == ("remote", "get-url", "origin"):
            wo = self.haupt if Path(cwd) == Path(ot.ROOT) else Path(cwd)
            adresse = self.adressen.get(self._gemeinsam(wo))
            if adresse:
                return SimpleNamespace(stdout=adresse + "\n", stderr="", returncode=0)
        return super().git(*args, cwd=cwd, erlaubt=erlaubt)

    # ---- Naht: Orte und Projekt ----
    def grundkopie_pfad(self, projekt):
        if projekt == PROJEKT and self.projekt_dir is not None:
            return self.projekt_haupt
        return super().grundkopie_pfad(projekt)

    def werkstueck_pfad(self, projekt, nr):
        if projekt == ts.PAPIER_PROJEKT and nr == NR:
            return self.target
        return self.ablage / projekt / str(nr)

    def werkstuecke(self, nr):
        return sorted(self.ablage.glob(f"*/{nr}"))

    def projekt(self, issue):
        return ts_paket._issue_projekt(issue)

    # ---- gh ----
    def gh(self, *args):
        if args[:2] == ("pr", "list"):
            self.calls.append(("gh", *args))
            return "[]"
        if args[:2] == ("issue", "view"):
            self.calls.append(("gh", *args))
            felder = args[args.index("--json") + 1].split(",")
            alles = {"number": int(NR), "title": "Testticket", "url": f"https://example.invalid/{NR}", "body": "",
                     "state": self.state, "stateReason": self.grund,
                     "labels": [{"name": n} for n in sorted(self.labels)], "comments": list(self.kommentare)}
            return json.dumps({f: alles[f] for f in felder if f in alles})
        antwort = super().gh(*args)
        if args[:2] == ("issue", "close"):
            self.grund = "NOT_PLANNED" if "not planned" in args else "COMPLETED"
            if "--comment" in args:
                self.kommentare.append({"body": args[args.index("--comment") + 1],
                                        "createdAt": "2026-12-30T10:00:00Z", "url": "https://example.invalid/zu"})
            if self.nach_close is not None:
                self.nach_close(self)
        if args[:2] == ("issue", "reopen"):
            self.state, self.grund = "OPEN", "REOPENED"
        return antwort

    # ---- orca ----
    def _ordner(self):
        """(Flag, Ordner, Grundkopie, Repo-Id) je Arbeitsordner des Tickets."""
        liste = [("entry", self.target, self.haupt, "repo-id"), ("code_entry", self.code, self.klon, "repo-code")]
        if self.projekt_dir is not None:
            liste.append(("projekt_entry", self.projekt_dir, self.projekt_haupt, "repo-projekt"))
        return liste

    def _repos(self):
        repos = [(self.haupt, "repo-id"), (self.klon, "repo-code")]
        if self.projekt_dir is not None:
            repos.append((self.projekt_haupt, "repo-projekt"))
        return repos

    def orca(self, *args):
        self.verlauf.append(("orca", *args))
        self.calls.append(("orca", *args))
        if args[:2] == ("worktree", "list"):
            def eintrag(pfad, zweig, repo, haupt):
                return {"id": f"{repo}::{pfad}", "path": str(pfad), "branch": "refs/heads/" + zweig, "repoId": repo,
                        "hostId": "local", "isMainWorktree": haupt, "childWorktreeIds": [], "parentWorktreeId": None}

            liste = [eintrag(pfad, "main", repo, True) for pfad, repo in self._repos()]
            offen = {repo: eintrag(pfad, ZWEIG, repo, False)
                     for flag, pfad, _, repo in self._ordner() if getattr(self, flag)}
            kind, code = offen.get("repo-projekt"), offen.get("repo-code")
            if kind and code:
                kind["parentWorktreeId"] = code["id"]
                code["childWorktreeIds"] = [kind["id"]]
            return {"worktrees": liste + list(offen.values()), "truncated": False,
                    "hostScope": {"hostIds": ["local"], "omittedHostIds": []}}
        if args[:2] == ("repo", "list"):
            return {"repos": [{"id": repo, "path": str(pfad), "kind": "git"} for pfad, repo in self._repos()]}
        if args[:2] == ("agent", "list"):
            return {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
        assert args[:3] == ("worktree", "rm", "--worktree"), args
        self.effects.append(("orca", *args))
        for flag, pfad, repo_pfad, repo in self._ordner():
            if args[3] == f"id:{repo}::{pfad}":
                if pfad.exists():
                    _git(repo_pfad, "worktree", "remove", str(pfad))
                setattr(self, flag, False)
                return {}
        raise AssertionError(f"unbekannter Orca-Eintrag: {args[3]}")

    # ---- Ablesen ----
    def seiten(self):
        """Seite -> (Bare-Remote, Grundkopie, Ordner, Commit vor dem Lauf, Orca-Flag)."""
        seiten = {"papier": (self.remote, self.haupt, self.target, self.kopf, "entry"),
                  "code": (self.code_remote, self.klon, self.code, self.code_kopf, "code_entry")}
        if self.projekt_dir is not None:
            seiten["projekt"] = (self.projekt_remote, self.projekt_haupt, self.projekt_dir, self.projekt_kopf,
                                 "projekt_entry")
        return seiten

    def auf_github(self):
        return {name: _git(s[0], "rev-parse", "-q", "--verify", f"refs/heads/{ZWEIG}", check=False) or None
                for name, s in self.seiten().items()}


@pytest.fixture
def welt_bauen(tmp_path, monkeypatch):
    handgriffe_abfangen(monkeypatch)
    return lambda **kw: VWelt(tmp_path / "w", monkeypatch, **kw)


def lauf(naht, capsys, *zusatz):
    try:
        rc = ot.main(["ende", "--ticket", NR, "--verworfen", "--hans-wort", WORT, *zusatz], naht=naht)
    except SystemExit as exc:
        rc = exc.code
    erfasst = capsys.readouterr()
    return rc, erfasst.out + erfasst.err


def pruefe_gesichert_und_geraeumt(w, rc, out):
    assert rc == 0, out
    seiten = w.seiten()
    assert w.auf_github() == {name: s[3] for name, s in seiten.items()}, out
    assert (w.state, w.grund) == ("CLOSED", "NOT_PLANNED"), out
    assert any(all(s[3] in k["body"] for s in seiten.values()) for k in w.kommentare), (
        "kein Vermerk nennt alle Staende", w.kommentare)
    for name, (_, grundkopie, ordner, _, flag) in seiten.items():
        assert not ordner.exists(), f"Ordner {name} steht noch\n{out}"
        assert _git(grundkopie, "branch", "--list", ZWEIG) == "", f"lokaler Zweig {name} steht noch\n{out}"
        assert getattr(w, flag) is False, f"Orca-Eintrag {name} steht noch\n{out}"


def pruefe_nichts_geloescht(w, out):
    for name, (_, grundkopie, ordner, kopf, flag) in w.seiten().items():
        assert ordner.is_dir(), f"Ordner {name} ist weg\n{out}"
        assert _git(grundkopie, "rev-parse", f"refs/heads/{ZWEIG}") == kopf, f"lokaler Zweig {name}\n{out}"
        assert getattr(w, flag) is True, f"Orca-Eintrag {name} ist weg\n{out}"


def test_beispiel_1_zwei_ordner_werden_geraeumt(welt_bauen, capsys):
    w = welt_bauen()
    rc, out = lauf(w, capsys)
    pruefe_gesichert_und_geraeumt(w, rc, out)


def test_beispiel_2_eine_seite_nicht_gesichert(welt_bauen, capsys):
    w = welt_bauen()
    haken = w.code_remote / "hooks" / "pre-receive"
    haken.write_bytes(b"#!/bin/sh\necho KS-TEST-ABLEHNUNG-CODE >&2\nexit 1\n")
    haken.chmod(0o755)
    rc, out = lauf(w, capsys)
    assert rc not in (0, None), out
    assert "KS-TEST-ABLEHNUNG-CODE" in out, out
    assert w.auf_github()["code"] is None
    assert w.state == "OPEN", out
    assert not any(e[:3] == ("gh", "issue", "close") for e in w.effects), out
    pruefe_nichts_geloescht(w, out)


def test_beispiel_3_projekt_ticket_mit_drei_ordnern(welt_bauen, capsys):
    w = welt_bauen(projekt=True)
    rc, out = lauf(w, capsys)
    pruefe_gesichert_und_geraeumt(w, rc, out)


def test_beispiel_4_unbekannte_datei_haelt_an(welt_bauen, capsys):
    w = welt_bauen()
    fremd = w.target / "nie-eingecheckt.txt"
    fremd.write_text("x\n", encoding="utf-8")
    rc, out = lauf(w, capsys)
    assert rc not in (0, None), out
    assert fremd.name in out, out
    assert fremd.read_text(encoding="utf-8") == "x\n"
    assert w.auf_github() == {"papier": None, "code": None}, out
    assert w.effects == [], out
    assert w.state == "OPEN"
    pruefe_nichts_geloescht(w, out)


def test_beispiel_5_sitzung_arbeitet_wieder(welt_bauen, capsys):
    w = welt_bauen()

    def arbeitet_wieder(welt):
        welt.sitzungen[ot.norm(welt.target)] = sitzung("working")

    w.nach_close = arbeitet_wieder
    rc, out = lauf(w, capsys)
    assert rc not in (0, None), out
    assert re.search(r"arbeitet|Sitzung s1", out), out
    schritte = [e[2] for e in w.effects if e[:2] == ("gh", "issue") and e[2] in ("close", "reopen")]
    assert schritte == ["close", "reopen"], out
    assert w.state == "OPEN"
    pruefe_nichts_geloescht(w, out)


class Aufrufer(Fake):
    """Leichte Naht des aufrufenden Rechners (Vorbild `Fern5329`): kein Ticket-Ordner; der per `terminal create`
    geschickte Quelltext laeuft im selben Prozess gegen die Ziel-Welt, mit echtem Git. GitHub ist gemeinsam."""

    def __init__(self, tmp_path, monkeypatch, ziel):
        super().__init__(tmp_path, monkeypatch)
        monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
        monkeypatch.setattr(ot, "lade_rechner", lambda: {})
        self.ziel, self.monkeypatch, self.quelltext = ziel, monkeypatch, None

    def gh(self, *args):
        return self.ziel.gh(*args)

    def grundkopie_pfad(self, projekt):
        return self.ziel.grundkopie_pfad(projekt)

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,)):
        if args == ("merge-base", "HEAD", "origin/main"):
            stdout = _git(self.ziel.klon, "rev-parse", "origin/main")
        elif args == ("remote", "get-url", "origin"):
            stdout = _adresse("ks-bau")
        else:
            raise ot.Abbruch(f"Aufrufer hat fuer git {' '.join(args)} keinen Ordner (Test)")
        return SimpleNamespace(stdout=stdout + "\n", stderr="", returncode=0)

    def orca(self, *args, **kwargs):
        fern = "--environment" in args
        if fern:
            stelle = args.index("--environment")
            assert args[stelle + 1] == RECHNER, args
        if args[:2] == ("terminal", "create"):
            befehl = args[args.index("--command") + 1]
            kodiert = re.search(r"b64decode\(''([A-Za-z0-9+/=]+)''\)", befehl).group(1)
            self.quelltext = base64.b64decode(kodiert).decode("utf-8")
            return {"terminal": {"handle": "fern6092"}}
        if args[:2] == ("terminal", "read"):
            return {"terminal": {"tail": self._ausfuehren(), "nextCursor": 1, "status": "running"}}
        if args[:2] == ("terminal", "close"):
            return {}
        if args[:2] == ("repo", "list"):
            if not fern:
                return {"repos": []}
            kennungen = {"repo-id": ot.KS_KENNUNG, "repo-code": ot.KS_BAU_KENNUNG}
            return {"repos": [{"id": r, "path": str(p), "kind": "git",
                               "gitRemoteIdentity": {"canonicalKey": kennungen[r]}}
                              for p, r in self.ziel._repos() if r in kennungen]}
        if fern:
            return self.ziel.orca(*args[:stelle], *args[stelle + 2:])
        if args[:2] == ("worktree", "list"):
            return {"worktrees": [], "truncated": False, "hostScope": {"hostIds": ["local"], "omittedHostIds": []}}
        if args[:2] == ("agent", "list"):
            return {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
        raise ot.Abbruch(f"Aufrufer-Orca kennt {args} nicht (Test)")

    def _ausfuehren(self):
        modul = types.ModuleType("orca_ticket")
        modul.__dict__.update(vars(ot))
        modul.Naht = lambda: self.ziel
        ausgabe, rc = io.StringIO(), 0
        with self.monkeypatch.context() as m, contextlib.redirect_stdout(ausgabe), \
                contextlib.redirect_stderr(ausgabe):
            m.setitem(sys.modules, "orca_ticket", modul)
            m.setattr(sys, "path", list(sys.path))
            m.chdir(self.ziel.klon)
            try:
                exec(self.quelltext, {})
            except SystemExit as exc:
                rc = exc.code
        return ausgabe.getvalue().splitlines() + [f"KS_ENDE_EXIT {rc}"]


def test_beispiel_6_anderer_rechner(welt_bauen, tmp_path, monkeypatch, capsys):
    w = welt_bauen()
    aufrufer = Aufrufer(tmp_path / "aufrufer", monkeypatch, w)
    rc, out = lauf(aufrufer, capsys, "--rechner", RECHNER)
    pruefe_gesichert_und_geraeumt(w, rc, out)
