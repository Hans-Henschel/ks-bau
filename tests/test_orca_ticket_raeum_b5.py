"""B'5: echte ende-Ablaufe, nur Git/Orca/GitHub an der Systemgrenze ersetzt.

V4: Fake fuer Repo-Verwechslung und Reihenfolge; Test 35b nutzt echtes Git.
H6: Git-Kinder mit 30 s Sicherungsdeckel (Testregel H6), DEVNULL und
nichtinteraktiver Umgebung aus conftest; Ueberschreitung macht den Test rot.
"""
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_orca_ticket import Fake, FakeFremdEnde, run
from scripts import orca_ticket as ot
from scripts.start_hilfe import verborgen_kwargs
import ticket_sitzung as ts


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echtes Git deckt Faelle ab, die der Fake verdeckt (drei Tests starten git)",
    zustaendig="ticket-4608 (W-KSBAU-6 B′5)",
)


class FakeKsBauEnde(FakeFremdEnde):
    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.klon = tmp_path / "ks-bau" / "_haupt"
        self.klon.mkdir(parents=True)
        self.papier_anlegen()
        self.werk.rmdir()
        self.w_entry = False
        self.state = "CLOSED"
        self.branch_bleibt = True
        self.p_branch = True
        self.p_reg = True
        self.p_status = ""
        self.p_ancestor = 0
        self.p_fremd = False
        self.klon_wt = True
        self.protokoll_git = []
        self.effekt_git = []
        self.ziel = ot.Ziel(self.target, self.zweig, repo=self.klon)
        monkeypatch.setenv("KS_TICKET_WEG", "ks-bau")
        monkeypatch.setattr(ts, "_ablage", lambda: self.ablage)
        monkeypatch.setattr(ts, "ks_bau_klon", lambda: self.klon)
        monkeypatch.setattr(ts, "grundkopie_von", lambda projekt: self.klon if projekt == ts.WERKZEUG_PROJEKT else self.papier_haupt)
        monkeypatch.setattr(ot, "worktrees", lambda *a, **k: [self.ziel] if self.klon_wt else [])

    def grundkopie_pfad(self, projekt):
        if projekt == ts.WERKZEUG_PROJEKT:
            return self.klon
        assert projekt == ts.PAPIER_PROJEKT
        return self.papier_haupt

    def git(self, *args, **kw):
        self.protokoll_git.append((args, dict(kw)))
        cwd = Path(kw.get("cwd", ot.ROOT))
        rc, out = 0, ""
        if args[:2] == ("ls-remote", "--heads"):
            # B'7.3b: `weg_von()` liest auch origin der zwei Repos; hier steht dort kein Ticket-Zweig.
            return SimpleNamespace(stdout="", returncode=0)
        if cwd == self.klon:
            if args[0] == "merge-base":
                rc = self.ancestor
            elif args[:2] == ("branch", "--list"):
                out = self.zweig if self.branch else ""
            elif args[:2] == ("branch", "-D"):
                self.effects.append(("klon", *args))
                self.branch = False
            elif args[:2] == ("worktree", "list"):
                out = f"worktree {self.target}\0branch refs/heads/{self.zweig}\0\0" if self.klon_wt else ""
            elif args[0] == "rev-parse":
                out = str(self.klon / ".git")
            elif args[0] == "config":
                out = "false"
            elif args[0] != "log":                     # W17-1: keine sichtbare Landung
                assert args[:2] == ("fetch", "origin"), args
        elif cwd in (self.papier, self.papier_haupt):
            if args[0] == "rev-parse":
                out = str((self.haupt if self.p_fremd and cwd == self.papier else self.papier_haupt) / ".git")
            elif args[0] == "symbolic-ref":
                # `-q HEAD` (Audit R3) liefert die volle Ref; `--short` den Kurznamen.
                out = self.zweig if "--short" in args else "refs/heads/" + self.zweig
            elif args[:2] == ("worktree", "list"):
                out = f"worktree {self.papier}\0branch refs/heads/{self.zweig}\0prunable missing\0\0" if self.p_reg else ""
            elif args[:2] == ("branch", "--list"):
                out = self.zweig if self.p_branch else ""
            elif args[0] == "merge-base":
                rc = self.p_ancestor
            elif args[0] == "status":
                out = self.p_status
            elif args[0] == "ls-files":
                out = ""
            elif args[:2] == ("branch", "-D"):
                self.p_branch = False
                self.effects.append(("papier", *args))
            elif args[:2] == ("worktree", "remove"):
                self.papier.rmdir()
                self.p_reg = False
                self.effects.append(("papier", *args))
            else:
                assert args[:2] == ("fetch", "origin"), args
        elif cwd == self.haupt and self.p_fremd and args[:2] == ("worktree", "list"):
            out = f"worktree {self.papier}\0branch refs/heads/{self.zweig}\0\0"
        else:
            # Gleichnamiger Papier-Zweig in ROOT ist gelandet, aber nach Papier-Raeumung weg.
            if args[0] == "merge-base":
                out, rc = "", 0
            elif args[:2] == ("branch", "--list"):
                out = self.zweig if self.p_branch else ""
            else:
                return super().git(*args, **kw)
        if args[:2] in (("worktree", "remove"), ("branch", "-D")):
            self.effekt_git.append((args, dict(kw)))
        assert rc in kw.get("erlaubt", (0,))
        return SimpleNamespace(stdout=out, returncode=rc)

    def gh(self, *args):
        if args[:2] == ("pr", "list"):
            self.calls.append(("gh", *args))
            return json.dumps([{"headRefName": self.zweig, "mergedAt": "2026-12-03T00:00:00Z", "mergeCommit": {"oid": "b" * 40}}])
        if args[:2] == ("issue", "view") and "comments" in args:
            return json.dumps({"comments": [{"body": "PRAXIS-LAUF GRUEN commit=" + "a" * 40 + " datum=2026-12-04 art=papier", "createdAt": "2026-12-04T00:00:00Z"}]})
        return super().gh(*args)


@pytest.mark.parametrize("ks_bau", [False, True])
@pytest.mark.parametrize("fehler", [False, True])
def test_t7_135_136_ende_protokoll(tmp_path, monkeypatch, capsys, ks_bau, fehler):
    """Teil 3; naechster D: Inhalt/Reihenfolge/Kopierfehler an Papier, Code/Steuer, Werk.
    Grenze: echte Temp-Dateien, Git/Orca/gh gefaelscht; Race nach Kopie nicht belegt."""
    from test_orca_ticket import _b77_protokolle, _b77_vor_rm
    w = FakeKsBauEnde(tmp_path, monkeypatch) if ks_bau else FakeFremdEnde(tmp_path, monkeypatch)
    if ks_bau:
        pfade = [(w.papier, "papier"), (w.target, "code")]
        w.p_status = ""
    else:
        pfade = [(w.werk, "werkstueck"), (w.target, "steuer")]
    name = "einordnung_waechter_protokoll.jsonl"
    w.ignored = [name]
    w.w_ignored = [name]
    protokolle = _b77_protokolle(tmp_path, monkeypatch, pfade, fehler=fehler)
    gesehen, ziel = protokolle.gesehen, protokolle.ziel
    original_git, original_orca = w.git, w.orca

    def git(*args, **kw):
        if ks_bau and args[0] == "ls-files" and kw.get("cwd") == w.papier:
            return SimpleNamespace(stdout=name, returncode=0)
        if args[:2] == ("worktree", "remove"):
            _b77_vor_rm(protokolle, Path(args[-1]))
        return original_git(*args, **kw)

    def orca(*args):
        if args[:2] == ("worktree", "rm"):
            _b77_vor_rm(protokolle, w.target)
        return original_orca(*args)

    monkeypatch.setattr(w, "git", git)
    monkeypatch.setattr(w, "orca", orca)
    rc = run(w, "--hans-wort", "ja")
    text = capsys.readouterr()
    if fehler:
        assert rc == 1 and "Sicherung absichtlich gesperrt" in text.out + text.err
        assert not gesehen
        assert all((p / name).is_file() for p, _ in pfade)
    else:
        assert rc == 0, text
        assert gesehen == pfade and all(not p.exists() for p, _ in pfade)
        assert len(list((ziel / "einordnung_waechter").glob("*.jsonl"))) == 2
        assert all(not (p / name).exists() for p in (w.haupt, w.papier_haupt))


@pytest.mark.parametrize("identitaet", ["gleich", "verschieden", "unlesbar"])
@pytest.mark.parametrize("lesend", [False, True])
def test_t7_134_ende_git_verzeichnis(tmp_path, monkeypatch, identitaet, lesend):
    """Teil 2; naechster C: gleiche Zweignamen in gleichen/anderen Repos, Nachzug.
    Grenze: Identitaet aus kleinen echten Temp-Repos, uebrige Git-/Orca-/gh-Wirkungen Attrappen."""
    w = FakeKsBauEnde(tmp_path, monkeypatch)
    w.klon_wt = w.entry = False
    w.papier.rmdir()
    w.p_reg = False
    w.state = "OPEN"
    for repo in (w.caller, w.klon):
        # 30 s: vorhandener H6-Sicherungsdeckel dieser Datei; ein haengendes git init macht rot.
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True, text=True, capture_output=True,
                       stdin=subprocess.DEVNULL, timeout=30, **verborgen_kwargs())
    monkeypatch.setattr(ot, "ROOT", w.klon if identitaet == "gleich" else w.caller)
    monkeypatch.setattr(w, "weg_kommentare", lambda nr: [{
        "body": f"<!-- ks-ruht #{nr} {w.zweig}@{'b' * 40} ks-bau:{w.zweig}@{'b' * 40} -->\nRuhen",
        "createdAt": "2026-12-16T10:00:00Z"}])
    original = w.git
    gh_alt = w.gh

    def gh(*args):
        if args[:2] == ("issue", "view") and "comments" in args:
            return json.dumps({"comments": [{
                "body": "PRAXIS-LAUF GRUEN commit=" + "a" * 40 + " datum=2026-12-04 art=" + art,
                "createdAt": "2026-12-04T00:00:00Z"} for art in ("papier", "code")]})
        return gh_alt(*args)

    monkeypatch.setattr(w, "gh", gh)
    geloescht, nachzug = [], []

    def git(*args, **kw):
        if args == ("remote", "get-url", "origin"):
            return SimpleNamespace(stdout="https://github.com/" + ts.TICKET_REPO + ".git", returncode=0)
        if args == ("rev-parse", "--path-format=absolute", "--git-common-dir"):
            if identitaet == "unlesbar":
                raise ot.Abbruch("Identitaet kaputt")
            return subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                  cwd=kw["cwd"], check=True, text=True, capture_output=True,
                                  stdin=subprocess.DEVNULL, timeout=30, **verborgen_kwargs())
        if args[:2] == ("branch", "-D"):
            repo = w.klon if identitaet == "gleich" else kw.get("cwd", w.caller)
            assert repo not in geloescht, "Zweig im selben Repo zweimal geloescht"
            geloescht.append(repo)
            if kw.get("cwd") == w.klon:
                w.branch = False
            else:
                w.p_branch = False
                if identitaet == "gleich":
                    w.branch = False
            return SimpleNamespace(stdout="", returncode=0)
        return original(*args, **kw)

    monkeypatch.setattr(w, "git", git)
    monkeypatch.setattr(ot, "abschluss_nachziehen", lambda *a: nachzug.append(True) or "")
    if identitaet == "unlesbar" and not lesend:
        with pytest.raises(ot.Abbruch, match="Git.*(Identitaet|Verzeichnis)|Identitaet|Git-Verzeichnis"):
            ot._ohne_ordner_beenden_markiert(w, "2118", "ja", lesend, ordnerlos_erlaubt=True)
    else:
        text = ot._ohne_ordner_beenden_markiert(w, "2118", "ja", lesend, ordnerlos_erlaubt=True)
        if identitaet == "unlesbar":
            assert "gesperrt" in text and "Git" in text
    if identitaet == "unlesbar" or lesend:
        assert w.state == "OPEN" and not geloescht and not nachzug
        assert not any(e[:3] == ("gh", "issue", "close") for e in w.effects)
    else:
        assert w.state == "CLOSED" and nachzug == [True]
        assert len(geloescht) == (1 if identitaet == "gleich" else 2)


def test_b5_pruefen_ks_bau_urteilt_im_klon(tmp_path, monkeypatch):
    """29: gleichnamiger gelandeter Papier-Zweig darf Code nicht freigeben."""
    w = FakeKsBauEnde(tmp_path, monkeypatch)
    w.ancestor = 1
    for lesend in (True, False):
        w.protokoll_git.clear()
        assert ot.pruefen(w, w.ziel, "ja", lesend, repo_wurzeln={}).urteil == "ungelandet"
        relevant = [(a, k) for a, k in w.protokoll_git if a[0] in ("fetch", "merge-base")]
        assert relevant and all(k["cwd"] == w.klon for a, k in relevant)
        assert any(a[0] == "fetch" for a, k in relevant) == (not lesend)


def test_b5_beenden_ks_bau_restzweig_im_klon(tmp_path, monkeypatch, capsys):
    """30: ROOT ohne Zweig darf den Restzweig im Klon nicht verschweigen."""
    w = FakeKsBauEnde(tmp_path, monkeypatch)
    assert run(w, "--hans-wort", "ja") == 0
    assert not w.branch and not w.target.exists()
    assert (("branch", "-D", w.zweig), {"cwd": w.klon}) in w.effekt_git
    assert all(k.get("cwd") == w.klon for a, k in w.protokoll_git if a[:2] == ("branch", "--list") and k.get("cwd") != w.papier_haupt)
    assert "Zweig weg" in capsys.readouterr().out


def test_b5_verknuepfung_ks_bau_liest_klon(tmp_path, monkeypatch):
    """31: Registrierung und config muessen aus dem Klon kommen."""
    w = FakeKsBauEnde(tmp_path, monkeypatch)
    reg = w.klon / ".git" / "worktrees" / "registrierung"
    reg.mkdir(parents=True)
    (reg / "gitdir").write_text(str(w.target / ".git"), encoding="utf-8")
    w.ziel.prunable = True
    b = ot.pruefen(w, w.ziel, "ja", True, repo_wurzeln={})
    assert b.urteil == ot.VERKNUEPFUNG_URTEIL and b.verknuepfung == reg
    original = w.git
    def git(*args, **kw):
        if args == ("rev-parse", "--show-toplevel"):
            return SimpleNamespace(stdout=str(w.target), returncode=0)
        return original(*args, **kw)
    monkeypatch.setattr(w, "git", git)
    ot.verknuepfung_herstellen(w, w.ziel, reg)
    assert (w.target / ".git").read_text(encoding="utf-8").startswith("gitdir: ")
    # F3 liest zusaetzlich Papier/Grundkopie, F1 die Steuer-Grundkopie.
    common = [(a, k) for a, k in w.protokoll_git if a[0] == "rev-parse" and "--git-common-dir" in a]
    assert common[0][1] == {"cwd": w.klon}
    assert all("cwd" in k for a, k in common)
    config = [k for a, k in w.protokoll_git if a[0] == "config"]
    assert config == [{"erlaubt": (0, 1), "cwd": w.klon}]


def test_b5_verknuepfung_mit_papier_echtes_git(tmp_path, monkeypatch):
    """Audit Runde 1: ein reparierbarer Steuer-Ordner darf mit Papier nicht abbrechen.

    Naechster Test: test_b5_verknuepfung_ks_bau_liest_klon; dessen Fake
    akzeptiert Git im Ordner ohne .git und verdeckt deshalb diesen Fehler.
    Rueckverfolgung: NO-GO Runde 1, scripts/orca_ticket.py:1009:
    "der Lauf bricht vor der Wiederherstellung ab."
    Grenze: echtes Git samt Reparatur und Raeumen; Orca/GitHub bleiben Fakes.
    """
    worktrees = ot.worktrees
    w = FakeKsBauEnde(tmp_path, monkeypatch)
    monkeypatch.setattr(ot, "worktrees", worktrees)

    def git(cwd, *args, erlaubt=(0,)):
        result = subprocess.run(["git", *args], cwd=cwd, text=True, capture_output=True,
                                stdin=subprocess.DEVNULL, timeout=30,
                                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
        assert result.returncode in erlaubt, result.stderr
        return result

    for haupt, ordner in ((w.klon, w.target), (w.papier_haupt, w.papier)):
        haupt.mkdir(parents=True, exist_ok=True)
        git(haupt, "init", "-b", "main")
        git(haupt, "config", "user.name", "Test")
        git(haupt, "config", "user.email", "test@example.invalid")
        git(haupt, "commit", "--allow-empty", "-m", "test")
        git(haupt, "remote", "add", "origin", str(haupt))
        git(haupt, "fetch", "origin")
        git(haupt, "worktree", "add", "-b", w.zweig, str(ordner))
    # Nur die selbst angelegte Wegwerf-Verknuepfung entfernen, Registrierung bleibt.
    (w.target / ".git").unlink()
    w.ziel.prunable = True

    def echt(*args, **kw):
        # Auch die implizite Papier-Grundkopie liegt ausschliesslich im Temp-Ort.
        return git(kw.get("cwd", w.papier_haupt), *args, erlaubt=kw.get("erlaubt", (0,)))

    monkeypatch.setattr(w, "git", echt)
    original_orca = w.orca

    def orca(*args):
        if args[:2] == ("worktree", "rm"):
            # Orca ist die externe Grenze; seine Git-Wirkung bleibt hier echt.
            assert (w.target / ".git").is_file()
            assert not w.papier.exists()
            git(w.klon, "worktree", "remove", str(w.target))
            git(w.klon, "branch", "-d", w.zweig)
            w.entry = False
            return {}
        return original_orca(*args)

    monkeypatch.setattr(w, "orca", orca)
    b = ot.pruefen(w, w.ziel, "ja", True, repo_wurzeln={})
    assert b.urteil == ot.VERKNUEPFUNG_URTEIL
    assert [fund.rolle for fund in b.werkstuecke] == ["papier"]
    assert not (w.target / ".git").exists() and w.papier.is_dir()
    assert run(w, "--hans-wort", "ja") == 0
    assert not w.target.exists() and not w.papier.exists()
    for haupt in (w.klon, w.papier_haupt):
        assert not git(haupt, "branch", "--list", w.zweig).stdout.strip()


def test_b5_alt_weg_aufrufe_unveraendert(tmp_path, monkeypatch):
    """32: F1 darf am alten Weg keine neuen cwd-Argumente erzeugen."""
    monkeypatch.setenv("KS_TICKET_WEG", "alt")
    for fremd in (False, True):
        ort = tmp_path / str(fremd)
        ort.mkdir()
        w = FakeFremdEnde(ort, monkeypatch) if fremd else Fake(ort, monkeypatch)
        if fremd:
            w.papier_anlegen()
        w.state = "CLOSED"
        w.branch_bleibt = True
        original, protokoll = w.git, []
        def git(*args, **kw):
            protokoll.append((args, kw))
            return original(*args, **kw)
        monkeypatch.setattr(w, "git", git)
        assert run(w, "--hans-wort", "ja") == 0
        # F1 unveraendert: kein neues cwd ausser Grundkopien. Der R3-HEAD-Beleg liest frisch im
        # Werkstueck, aber als `git -C <werkstueck> merge-base --is-ancestor HEAD origin/main`
        # OHNE cwd-Argument - es ist kein neues cwd-Argument am alten Weg.
        grundkopien = (getattr(w, "haupt", None), getattr(w, "papier_haupt", None))
        assert all("cwd" not in k for a, k in protokoll
                   if a[0] in ("fetch", "merge-base", "branch")
                   and k.get("cwd") not in grundkopien)


def test_b5_ende_ks_bau_raeumt_papier_vor_steuer(tmp_path, monkeypatch):
    """33: Papier zuerst, richtige Grundkopie, kein Schliessen bei CLOSED."""
    w = FakeKsBauEnde(tmp_path, monkeypatch)
    assert run(w, "--hans-wort", "ja") == 0
    assert not w.papier.exists() and not w.target.exists() and not w.p_branch
    p = w.effects.index(("papier", "worktree", "remove", str(w.papier)))
    d = w.effects.index(("papier", "branch", "-D", w.zweig))
    s = next(i for i, e in enumerate(w.effects) if e[:3] == ("orca", "worktree", "rm"))
    assert p < d < s
    assert (("worktree", "remove", str(w.papier)), {"cwd": w.papier_haupt}) in w.effekt_git
    assert not any(e[:3] == ("gh", "issue", "close") for e in w.effects)


def test_b5_ende_ks_bau_fremd_drei_ordner_reihenfolge_und_wiederholung(tmp_path, monkeypatch, capsys):
    """34: Teil-Raeumung muss Papier-vor-Werk-vor-Steuer fortsetzen koennen."""
    w = FakeKsBauEnde(tmp_path, monkeypatch)
    w.werk.mkdir()
    w.w_entry = True
    w.w_fehler = True
    assert run(w, "--hans-wort", "ja") == 1
    assert not w.papier.exists() and w.werk.exists() and w.target.exists()
    assert w.effects[0][:3] == ("papier", "worktree", "remove")
    w.w_fehler = False
    assert run(w, "--hans-wort", "ja") == 0
    assert not w.werk.exists() and not w.target.exists()
    assert "Papier: schon weg" in capsys.readouterr().out
    werk = next(i for i, e in enumerate(w.effects) if e[:4] == ("fremd-git", str(w.haupt), "worktree", "remove"))
    steuer = next(i for i, e in enumerate(w.effects) if e[:3] == ("orca", "worktree", "rm"))
    assert werk < steuer


def test_b5_papier_unversioniert_loescht_nichts(tmp_path, monkeypatch, capsys):
    """35: unversioniertes Papier verhindert jede Loesch-/Schliesswirkung."""
    w = FakeKsBauEnde(tmp_path, monkeypatch)
    w.state = "OPEN"
    w.p_status = "?? notiz.md\n"
    assert run(w, "--hans-wort", "ja") == 1
    aus = capsys.readouterr()
    assert "Werkstueck ungesichert" in aus.out + aus.err
    assert str(w.papier) in aus.out + aus.err and "notiz.md" in aus.out + aus.err
    assert w.effects == [] and w.papier.exists() and w.target.exists()


def test_b5_papier_unversioniert_echtes_git(tmp_path, monkeypatch):
    """35b: echtes status statt Fake, zwei rein lokale Wegwerf-Repos."""
    def git(cwd, *args):
        return subprocess.run(["git", *args], cwd=cwd, check=True, text=True, capture_output=True,
                              stdin=subprocess.DEVNULL, timeout=30,
                              creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
    origin, haupt = tmp_path / "origin", tmp_path / "haupt"
    git(tmp_path, "init", "--bare", str(origin))
    git(tmp_path, "clone", str(origin), str(haupt))
    git(haupt, "config", "user.name", "Test")
    git(haupt, "config", "user.email", "test@example.invalid")
    git(haupt, "checkout", "-b", "main")
    git(haupt, "commit", "--allow-empty", "-m", "test")
    git(haupt, "push", "origin", "main")
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "ablage"))
    papier = ts.papier_pfad("2118")
    papier.parent.mkdir(parents=True)
    git(haupt, "worktree", "add", "-b", "ticket/2118-x", str(papier))
    (papier / "notiz.md").write_text("ungesichert", encoding="utf-8")
    w = FakeKsBauEnde(tmp_path, monkeypatch)
    # Ablage/Naht sind Systemgrenzen, die zu pruefende Fund-/Status-Logik bleibt echt.
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "ablage"))
    from scripts import ticket_sitzung as scripts_ts
    monkeypatch.setattr(ts, "_ablage", lambda: tmp_path / "ablage")
    monkeypatch.setattr(scripts_ts, "_ablage", lambda: tmp_path / "ablage")
    monkeypatch.setattr(w, "werkstuecke", lambda nr: [papier])
    monkeypatch.setattr(w, "grundkopie_pfad", lambda projekt: haupt)
    fake_git = w.git
    def echt(*args, **kw):
        if Path(kw.get("cwd", ot.ROOT)) in (w.target, w.klon):
            return fake_git(*args, **kw)
        result = subprocess.run(["git", *args], cwd=kw["cwd"], text=True, capture_output=True,
                                stdin=subprocess.DEVNULL, timeout=30,
                                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0)
        assert result.returncode in kw.get("erlaubt", (0,)), result.stderr
        return result
    monkeypatch.setattr(w, "git", echt)
    b = ot.werkstuecke_pruefen(w, ot.Befund(w.ziel, "raeumbar", "CLOSED", "an", "Test"), "ja", False, False, {})
    assert b.urteil == "Werkstueck ungesichert" and "notiz.md" in b.unsauber
    assert papier.is_dir() and (papier / "notiz.md").read_text(encoding="utf-8") == "ungesichert"
    assert w.effects == []


def test_b5_papier_ungelandet_loescht_nichts(tmp_path, monkeypatch, capsys):
    """36: ungelandetes Papier darf nicht geloescht werden."""
    w = FakeKsBauEnde(tmp_path, monkeypatch)
    w.p_ancestor = 1
    assert run(w, "--hans-wort", "ja") == 1
    aus = capsys.readouterr()
    assert "Werkstueck ungelandet" in aus.out + aus.err and str(w.papier) in aus.out + aus.err
    assert w.effects == [] and w.papier.exists() and w.target.exists()


def test_b5_papier_fund_aus_fremdem_repo_bricht_ab(tmp_path, monkeypatch):
    """37: Papier-Identitaet ueber Naht; Werkstueck verlangt keine Papier-Grundkopie."""
    w = FakeKsBauEnde(tmp_path, monkeypatch)
    w.p_fremd = True
    with pytest.raises(ot.Abbruch, match="gehört nicht zum Papier-Repo"):
        ot.werkstuecke_finden(w, w.ziel, w.orca("worktree", "list")["worktrees"])
    assert w.effects == []
    w.p_fremd = False
    w.werk.mkdir()
    w.w_entry = True
    assert [f.rolle for f in ot.werkstuecke_finden(w, w.ziel, w.orca("worktree", "list")["worktrees"])] == ["papier", "werkstueck"]
    def unerlaubt(projekt):
        raise AssertionError("Werkstueck darf Papier-Grundkopie nicht lesen")
    monkeypatch.setattr(w, "grundkopie_pfad", unerlaubt)
    assert len(ot.werkstuecke_finden(w, w.ziel, w.orca("worktree", "list")["worktrees"], rolle="werkstueck")) == 1


@pytest.mark.parametrize("rest", ["zweig", "registrierung", "nichts"])
def test_b5_papier_fehlt(tmp_path, monkeypatch, capsys, rest):
    """38: fehlendes Papier ist nur ohne Zweig UND Registrierung schon weg."""
    w = FakeKsBauEnde(tmp_path, monkeypatch)
    w.papier.rmdir()
    w.p_branch = rest == "zweig"
    w.p_reg = rest == "registrierung"
    assert run(w, "--hans-wort", "ja") == (0 if rest == "nichts" else 1)
    aus = capsys.readouterr()
    if rest == "nichts":
        assert "Papier: schon weg" in aus.out and not w.target.exists()
    else:
        assert "Papier fehlt" in aus.err and "Handgriff" in aus.err
        assert w.effects == [] and w.target.exists()


@pytest.mark.parametrize("fall", ["alt", "gelandet", "ungelandet", "kein-klon"])
def test_b5_ohne_ordner_sieht_klon(tmp_path, monkeypatch, fall):
    """39: kein Nachzug ueber Klon-Reste hinweg, kein stiller Restzweig."""
    w = FakeKsBauEnde(tmp_path, monkeypatch)
    w.klon_wt = False
    w.entry = False
    if fall == "alt":
        monkeypatch.setenv("KS_TICKET_WEG", "alt")
        w.klon_wt = True
        monkeypatch.setattr(ot, "worktrees", lambda *a, **k: [])
        # V7 (B′7.3b (b), Ticket #5280): der Schalter `alt` verlangt hier nichts mehr (die Zeile "KS_TICKET_WEG=ks-bau
        # noetig" entfaellt, der Weg haengt am Ticket); der Klon-Rest sperrt weiter, jetzt mit der Meldung
        # des Git-Worktrees im Klon. Gleiche Aussage: kein Nachzug ueber Klon-Reste hinweg, keine Wirkung.
        with pytest.raises(ot.Abbruch, match="Git-Worktree im ks-bau-Klon vorhanden"):
            ot.ohne_ordner_beenden(w, "2118", "ja", False)
        assert w.effects == []
        return
    w.papier.rmdir()
    w.p_reg = w.p_branch = False
    if fall == "kein-klon":
        w.klon.rmdir()
        monkeypatch.setenv("KS_TICKET_WEG", "alt")
    if fall == "ungelandet":
        w.ancestor = 1
        with pytest.raises(ot.Abbruch, match="ungelandet"):
            ot.ohne_ordner_beenden(w, "2118", "ja", False)
        assert w.effects == []
    else:
        ot.ohne_ordner_beenden(w, "2118", "ja", False)
        if fall == "gelandet":
            assert not w.branch
            assert (("branch", "-D", w.zweig), {"cwd": w.klon}) in w.effekt_git
        else:
            # CLOSED-Nachzug hat schon vor B'5 Marke/Board-Effekte; keine Raeumwirkung.
            assert w.effects == [("marke", "2118"), ("board",)]


@pytest.mark.parametrize("rest", [False, True])
def test_b5_alt_ohne_ordner_isolierter_klon(tmp_path, monkeypatch, rest):
    """Runde 3: leeres Klon-Repo laesst alt unveraendert, Klon-Rest sperrt.

    Naechster Test: test_b5_ohne_ordner_sieht_klon; dessen Naht und globale
    Pfadfunktion zeigen beide auf denselben Klon, also faengt er das Umgehen
    der Naht nicht. Hier ist nur die Naht fuer den F5-Klon zustaendig.
    Rueckverfolgung: Router-Nachtrag Runde 3 (2026-12-17), Punkt (4):
    "Ein neuer Test belegt, dass F5 bei Schalter `alt` und einem Klon ohne
    Reste den alten Ablauf unveraendert laesst, und dass F5 bei Klon-Resten
    weiterhin abbricht."
    (ASCII-Umschrift des Auftrags; unveraendertes fachliches Ziel.)
    """
    w = Fake(tmp_path, monkeypatch)
    w.entry = False
    w.ziele = []
    w.branch = False
    w.state = "CLOSED"
    w.target.rmdir()
    klon = tmp_path / "isolierter-klon"
    klon.mkdir()
    monkeypatch.setenv("KS_TICKET_WEG", "alt")
    # Die globale Rechner-Aufloesung darf nicht statt der Naht gelesen werden.
    monkeypatch.setattr(ts, "grundkopie_von", lambda projekt: tmp_path / "anderer-klon-fehlt")
    monkeypatch.setattr(w, "grundkopie_pfad", lambda projekt: klon if projekt == ts.WERKZEUG_PROJEKT else pytest.fail(projekt))
    original, protokoll = w.git, []

    def git(*args, **kw):
        protokoll.append((args, dict(kw)))
        if kw.get("cwd") == klon:
            assert args[:2] in (("worktree", "list"), ("branch", "--list"), ("fetch", "origin"),
                                ("merge-base", "--is-ancestor"))
            out = w.zweig if rest and args[:2] == ("branch", "--list") else ""
            # ungelandet: `merge-base --is-ancestor` meldet 1
            return SimpleNamespace(stdout=out, returncode=1 if args[:2] == ("merge-base", "--is-ancestor") else 0)
        return original(*args, **kw)

    monkeypatch.setattr(w, "git", git)
    if rest:
        # V7 (B′7.3b (b), Ticket #5280): die Zeile "KS_TICKET_WEG=ks-bau noetig" entfaellt; ein Zweig im Klon bei
        # Schalter `alt` bricht nicht mehr am Schalter ab, sondern wird wie bei `ks-bau` geprueft (Restzweig im Klon,
        # hier ungelandet): kein Nachzug darueber hinweg, keine Wirkung. Die Aufrufe im Klon bleiben die Naht.
        with pytest.raises(ot.Abbruch, match="ungelandet"):
            ot.ohne_ordner_beenden(w, "2118", "ja", False)
        assert w.effects == []
    else:
        result = ot.ohne_ordner_beenden(w, "2118", "ja", False)
        assert "Nur Abschluss-Nachzug" in result
        assert w.effects == [("marke", "2118"), ("board",)]
    assert [a[:2] for a, k in protokoll if k.get("cwd") == klon] == [
        ("worktree", "list"), ("branch", "--list"), *([("fetch", "origin"), ("merge-base", "--is-ancestor")] if rest else [])]


def test_b5_sammel_lauf_raeumt_ks_bau_ticket_nie(tmp_path, monkeypatch, capsys):
    """40: Sammel-Wort darf Einzelpflicht nicht umgehen."""
    w = FakeKsBauEnde(tmp_path, monkeypatch)
    assert ot.main(["ende", "--alle-pruefen", "--sammel-wort", "ja", "--tickets", "2118"], naht=w) == 0
    assert "Werkstuecke (nur Einzel-Lauf)" in capsys.readouterr().out
    assert w.effects == [] and w.papier.exists() and w.target.exists()


def _nur_papier_pr(w):
    """Nur der Papier-Antrag ist gemergt: eine Abfrage an `ks-bau` (`--repo`) findet keinen Code-Antrag."""
    original = w.gh

    def gh(*args):
        if args[:2] == ("pr", "list") and "--repo" in args and args[args.index("--repo") + 1].endswith("/ks-bau"):
            w.calls.append(("gh", *args))
            return "[]"
        return original(*args)
    w.gh = gh
    original_git = w.git

    def git(*args, **kw):
        # V7 (#5938): Papier-PR gibt ungelandeten Code nicht frei; Erwartungen bleiben unveraendert.
        if Path(kw.get("cwd", ot.ROOT)) == w.klon and args == ("status", "--porcelain", "--untracked-files=all"):
            w.protokoll_git.append((args, dict(kw)))
            return SimpleNamespace(stdout="", returncode=0)
        if Path(kw.get("cwd", ot.ROOT)) in (w.target, w.klon) and args[:2] == ("rev-list", "--count"):
            w.protokoll_git.append((args, dict(kw)))
            return SimpleNamespace(stdout="1", returncode=0)
        return original_git(*args, **kw)
    w.git = git


def test_b5_praxis_sperre_ks_bau_ticket(tmp_path, monkeypatch, capsys):
    """42: Papier-Marke und Papier-PR sind kein Code-Landungsbeleg.

    V7 (B′7.3b (c), Ticket #5280): die Dauer-Sperre "Landung in zwei Repos erst mit B′4 belegbar" entfaellt, das Tor
    liest jetzt den Code-Antrag in `ks-bau`. Gleiche Aussage, nicht abgeschwaecht: ohne Code-Antrag bleibt es zu,
    nichts geschlossen, nichts geraeumt; die Frage geht an `ks-bau` (`--repo`), nie an den Papier-Antrag."""
    w = FakeKsBauEnde(tmp_path, monkeypatch)
    w.state = "OPEN"
    _nur_papier_pr(w)
    assert run(w, "--hans-wort", "ja") == 1
    assert "kein gemergter Code-Antrag in Hans-Henschel/ks-bau" in capsys.readouterr().err
    assert w.effects == []
    assert all("--repo" in c for c in w.calls if c[:3] == ("gh", "pr", "list"))
    w.klon_wt = False
    w.entry = False
    w.papier.rmdir()
    w.p_reg = w.p_branch = False
    with pytest.raises(ot.Abbruch, match="kein gemergter Code-Antrag in Hans-Henschel/ks-bau"):
        ot.ohne_ordner_beenden(w, "2118", "ja", False)
    assert w.effects == []
    monkeypatch.setenv("KS_TICKET_WEG", "alt")
    assert ot.praxis_freigabe(w, "2118", lesend=True)[0] is True


def test_b5_vorschau_offenes_ks_bau_ticket_zeigt_keine_freigabe(tmp_path, monkeypatch, capsys):
    """43: Vorschau muss dieselbe Schliess-Sperre wie der Wirklauf zeigen.

    V7 (B′7.3b (c), Ticket #5280): wie Test 42 - die Vorschau meldet "kein gemergter Code-Antrag" statt der
    Dauer-Sperre; keine Freigabe ohne Code-Antrag, keine Wirkung."""
    w = FakeKsBauEnde(tmp_path, monkeypatch)
    w.state = "OPEN"
    _nur_papier_pr(w)
    assert run(w, "--pruefen") == 0
    aus = capsys.readouterr()
    assert "kein gemergter Code-Antrag in Hans-Henschel/ks-bau" in aus.out
    assert "Praxis-Lauf: gruen" not in aus.out
    assert w.effects == []
