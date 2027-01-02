"""#4467: ausfuehrbare Beispiele zur Abnahme von `ende --verworfen` (Beispiel 1 bis 8 des Bauplans).

Quelle: docs/vorhaben/bau-system/4467-ende-ungelandet/BAUPLAN_ende_ungelandet.md, Abschnitt
"Beispiele zur Abnahme". Geschrieben vom Planer, nicht vom Bauer; der Bauer aendert diese Datei nicht.

Aufbau: der echte `ot.main(["ende", ...])`-Ablauf. Ersetzt sind nur gh und orca (Fake aus
tests/test_orca_ticket.py, hier als `Welt`); Git ist ECHT, aber nur in Temp-Repos unter `tmp_path`
(Bare-Remote, Klon als Hauptordner, Ticket-Worktree). `git worktree` kommt dabei nur als Testgeruest
in diesen Temp-Repos vor, nie als Projekt-Worktree. Kein Netz, kein echtes gh, kein echtes Orca.

Die Tests sehen den Schalter nur ueber die Kommandozeile (`--verworfen`) und die Aufruf-Protokolle
(`welt.git_log`, `welt.effects`, `welt.calls`); keine internen Funktionsnamen des Baus.
"""

import json
import shutil
import subprocess
from subprocess import run as run_echt
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import orca_ticket as ot
from scripts import ticket_sitzung
from scripts.start_hilfe import flags_verborgen, verborgen_kwargs
from test_orca_ticket import Fake

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Beispiele treiben echtes Git in Temp-Repos, damit Sicherung und "
                        "Raeumen gegen echtes Git-Verhalten belegt sind.",
    zustaendig="ticket-4467",
)

NR = "4460"
ZWEIG = "ticket/4460-sys-zielrecherche-01-aussen"
WORT = "verwerfen, Plan-Entwurf nicht gebraucht"


def _git(cwd, *args, check=True):
    p = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True,
                       encoding="utf-8", stdin=subprocess.DEVNULL, check=False, **verborgen_kwargs())
    if check and p.returncode != 0:
        raise AssertionError(f"git {' '.join(args)}: {p.stderr}")
    return p.stdout.strip()


class Welt(Fake):
    """Fake-Naht: gh und orca ersetzt, Git echt in Temp-Repos; der Hauptordner ist der Temp-Klon."""

    def __init__(self, tmp_path, monkeypatch, *, gepusht=True):
        for k, v in (("GIT_AUTHOR_NAME", "t"), ("GIT_AUTHOR_EMAIL", "t@t"),
                     ("GIT_COMMITTER_NAME", "t"), ("GIT_COMMITTER_EMAIL", "t@t")):
            monkeypatch.setenv(k, v)
        tmp_path.mkdir(parents=True, exist_ok=True)
        super().__init__(tmp_path, monkeypatch)
        self.remote = tmp_path / "remote.git"
        self.haupt = tmp_path / "haupt"
        self.target = tmp_path / "wt" / NR
        self.zweig = ZWEIG
        self.git_log = []
        self.kommentare = []
        self.prs = []
        self.state = "OPEN"
        self.grund = None
        self.push_fehler = False
        self.rm_verweigert = False
        self.host_id = "local"
        self.eintrag_repo = "repo-id"
        self.nach_close = None
        self.entry = True
        _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(self.remote))
        _git(tmp_path, "clone", "-q", str(self.remote), str(self.haupt))
        # Wie im Betrieb: der Hauptordner steht als Repo in `orca repo list`; `repo_id()` der Produktions-Naht
        # ermittelt daraus ueber `git-common-dir` die Kennung, unabhaengig vom geprueften Orca-Eintrag.
        # `rolle_von_pfad` ist die echte Funktion (W-KSBAU-6 B'1.2, `Naht.rolle_von` greift ueber `legacy` zu):
        # eine Rollen-Logik, keine Kopie im Test.
        self.legacy = SimpleNamespace(wurzeln=SimpleNamespace(DEFAULT_MAIN_ROOT=str(self.haupt)),
                                      rolle_von_pfad=ticket_sitzung.rolle_von_pfad)
        _git(self.haupt, "config", "core.autocrlf", "false")
        (self.haupt / "README.md").write_text("haupt\n", encoding="utf-8")
        _git(self.haupt, "add", "README.md")
        _git(self.haupt, "commit", "-q", "-m", "basis")
        _git(self.haupt, "branch", "-M", "main")
        _git(self.haupt, "push", "-q", "origin", "main")
        self.target.parent.mkdir(parents=True, exist_ok=True)
        if self.target.exists():
            self.target.rmdir()
        _git(self.haupt, "worktree", "add", "-q", "-b", ZWEIG, str(self.target), "origin/main")
        for i in (1, 2):
            (self.target / f"plan{i}.md").write_text(f"plan {i}\n", encoding="utf-8")
            _git(self.target, "add", f"plan{i}.md")
            _git(self.target, "commit", "-q", "-m", f"plan {i}")
        self.kopf = _git(self.target, "rev-parse", "HEAD")
        if gepusht:
            _git(self.target, "push", "-q", "origin", ZWEIG)

    # ---- Git: echt, aber der Standard-Ordner (ROOT) ist der Temp-Hauptordner ----
    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,)):
        self.git_log.append(tuple(args))
        if args and args[0] in ("log", "fetch") and Path(cwd) == Fake.grundkopie_pfad(self, "ks-bau"):
            # W17-1: kein ks-bau-Klon in dieser Welt, keine Landung
            return SimpleNamespace(stdout="", stderr="", returncode=0)
        # V7/cr-5: neuer Code-origin-Lesepfad ohne Klon; dieser Alt-Fake hat dort keine Zweige, nie echtes Netz.
        if args[:3] == ("ls-remote", "--heads", f"https://github.com/{ot.code_seite(self).repo}.git"):
            return SimpleNamespace(stdout="", stderr="", returncode=0)
        if args and args[0] == "push" and self.push_fehler:
            raise ot.Abbruch("push abgewiesen (Test)")
        wo = self.haupt if Path(cwd) == Path(ot.ROOT) else cwd
        p = subprocess.run(["git", *args], cwd=str(wo), capture_output=True, text=True,
                           encoding="utf-8", stdin=subprocess.DEVNULL, check=False,
                           **verborgen_kwargs())
        if p.returncode not in erlaubt:
            raise ot.Abbruch(f"git {' '.join(args)}: Exit {p.returncode}: {p.stderr.strip()}")
        return SimpleNamespace(stdout=p.stdout, returncode=p.returncode, stderr=p.stderr)

    def repo_id(self, pfad=None, *, anlegen=False):
        """Der Produktions-Weg (`ot.Naht.repo_id`): `repo list` plus `git-common-dir`, ohne Raten."""
        return ot.Naht.repo_id(self, pfad, anlegen=anlegen)

    # ---- gh: nur Aufruf-Protokoll und ein kleiner Ticket-Zustand ----
    def gh(self, *args):
        if args[:2] == ("repo", "view"):                      # #6506: Namensabfrage vor der PR-Suche
            return json.dumps({"nameWithOwner": args[2] if args[2] != "--json" else "Hans-Henschel/kalter-stern"})
        self.calls.append(("gh", *args))
        if args[:2] == ("pr", "list"):
            return json.dumps(self.prs)
        if args[:2] == ("issue", "view"):
            feld = args[args.index("--json") + 1] if "--json" in args else "state"
            antwort = {}
            # V7: Die neue Weg-Erkennung liest die unveraenderten Alt-Ticket-Labels.
            if "labels" in feld:
                antwort["labels"] = []
            if "state" in feld:
                antwort["state"] = self.state
            if "stateReason" in feld:
                antwort["stateReason"] = self.grund
            if "comments" in feld:
                antwort["comments"] = list(self.kommentare)
            return json.dumps(antwort)
        if self.gh_fehler:
            raise ot.Abbruch("gh kaputt")
        self.effects.append(("gh", *args))
        if args[:2] == ("issue", "comment"):
            text = args[args.index("--body") + 1]
            self.kommentare.append({"body": text,
                                    "createdAt": f"2026-12-15T10:{len(self.kommentare):02d}:00Z"})
        if args[:2] == ("issue", "close"):
            self.state = "CLOSED"
            self.grund = "NOT_PLANNED" if "not planned" in args else "COMPLETED"
            if "--comment" in args:
                self.kommentare.append({"body": args[args.index("--comment") + 1],
                                        "createdAt": f"2026-12-15T10:{len(self.kommentare):02d}:00Z"})
            if self.nach_close is not None:
                self.nach_close(self)
        if args[:2] == ("issue", "reopen"):
            self.state = "OPEN"
        return ""

    # ---- orca: Eintrag, Auflistung, rm (ohne --delete-branch/--force) ----
    def orca(self, *args):
        self.calls.append(("orca", *args))
        if args[:2] == ("worktree", "list"):
            # Orca listet auch den Haupt-Worktree des Repos (wie im Betrieb).
            eintraege = [{"id": "repo-id::" + str(self.haupt), "path": str(self.haupt),
                          "branch": "refs/heads/main", "repoId": "repo-id", "hostId": "local",
                          "isMainWorktree": True, "childWorktreeIds": [], "parentWorktreeId": None}]
            if self.entry:
                eintraege.append({"id": "repo-id::" + str(self.target), "path": str(self.target),
                                  "branch": "refs/heads/" + self.zweig, "repoId": self.eintrag_repo,
                                  "hostId": self.host_id, "isMainWorktree": False,
                                  "childWorktreeIds": [], "parentWorktreeId": None})
            return {"worktrees": eintraege, "truncated": False,
                    "hostScope": {"hostIds": ["local"], "omittedHostIds": []}}
        if args[:2] == ("repo", "list"):
            return {"repos": [{"id": "repo-id", "path": str(self.haupt), "kind": "git"}]}
        if args[:2] == ("agent", "list"):
            return {"agents": [], "truncated": False, "hostScope": {"omittedHostIds": []}}
        assert args[:3] == ("worktree", "rm", "--worktree"), args
        self.effects.append(("orca", *args))
        if self.rm_verweigert:
            raise ot.Abbruch("Orca verweigert rm (Test)")
        if self.target.exists():
            _git(self.haupt, "worktree", "remove", str(self.target))
        self.entry = False
        return {}

    # ---- Ablesen ----
    def remote_kopf(self, zweig=ZWEIG):
        return _git(self.remote, "rev-parse", "-q", "--verify", f"refs/heads/{zweig}", check=False) or None

    def lokale_zweige(self):
        return _git(self.haupt, "branch", "--list", ZWEIG)

    def gh_schreibend(self):
        return [e for e in self.effects if e[0] == "gh"]

    def git_aufrufe(self, name):
        return [a for a in self.git_log if a and a[0] == name]

    def marken_kommentare(self):
        return [k for k in self.kommentare if k["body"].startswith(f"<!-- ks-verworfen #{NR} ")]

    def ordner_von_hand_loeschen(self):
        shutil.rmtree(self.target)
        _git(self.haupt, "worktree", "prune")
        self.entry = False

    def verweis_kommentar(self):
        self.kommentare.append({"body": f"<!-- ks-verworfen #{NR} {ZWEIG}@{self.kopf} -->\nVerworfen auf Hans' Wort",
                                "createdAt": "2026-12-15T09:00:00Z"})


@pytest.fixture
def welt(tmp_path, monkeypatch):
    return Welt(tmp_path / "w", monkeypatch)


def neue_welt(tmp_path, monkeypatch, name, **kw):
    return Welt(tmp_path / name, monkeypatch, **kw)


def lauf(welt, capsys, *args, nr=NR):
    """Der echte `ende`-Ablauf; Rueckgabe (Exit-Code, stdout + stderr)."""
    try:
        rc = ot.main(["ende", "--ticket", nr, *args], naht=welt)
    except SystemExit as exc:
        rc = exc.code
    erfasst = capsys.readouterr()
    return rc, erfasst.out + erfasst.err


def verworfen(welt, capsys, wort=WORT):
    return lauf(welt, capsys, "--verworfen", "--hans-wort", wort)


def schliessen_aufrufe(welt):
    return [e for e in welt.gh_schreibend() if e[1:3] == ("issue", "close")]


def kommentar_aufrufe(welt):
    return [e for e in welt.gh_schreibend() if e[1:3] == ("issue", "comment")]


def pruefe_geschlossen_nicht_geplant(welt):
    zu = schliessen_aufrufe(welt)
    assert len(zu) == 1, zu
    assert "--reason" in zu[0] and "not planned" in zu[0], zu[0]
    assert "--comment" not in zu[0], "Kommentar und Schliessen sind getrennte Schritte"
    assert welt.state == "CLOSED"


def pruefe_verweis(welt):
    marken = welt.marken_kommentare()
    assert len(marken) == 1, welt.kommentare
    text = marken[0]["body"]
    assert f"{ZWEIG}@{welt.kopf}" in text.splitlines()[0]
    assert "Hans" in text or WORT in text
    return text


def pruefe_alles_weg(welt, out):
    assert not welt.target.exists(), "Ordner ist noch da"
    assert welt.lokale_zweige() == "", "lokaler Zweig ist noch da"
    assert welt.entry is False, "Orca-Eintrag ist noch da"
    assert "Ticket zu · Ordner weg · Zweig weg · Orca-Eintrag weg" in out, out


def rm_aufrufe(welt):
    return [e for e in welt.effects if e[0] == "orca"]


def pruefe_rm_ohne_gewalt(welt):
    rm = rm_aufrufe(welt)
    assert len(rm) == 1, rm
    assert "--delete-branch" not in rm[0] and "--force" not in rm[0], rm[0]


# ---------------------------------------------------------------- Beispiel 1
def test_beispiel_1_fall_4460_kopf_schon_auf_origin(welt, capsys):
    # Gegeben: OPEN, Kopf liegt schon auf origin, Ordner sauber, Tafel an. Dann: kein Push, Verweis,
    # "nicht geplant", Ordner/Zweig/Orca-Eintrag weg.
    assert welt.st == "an"
    assert welt.remote_kopf() == welt.kopf
    rc, out = verworfen(welt, capsys)
    assert rc == 0, out
    assert welt.git_aufrufe("push") == [], "Kopf war schon auf origin: kein Push"
    pruefe_verweis(welt)
    pruefe_geschlossen_nicht_geplant(welt)
    # Kommentar steht vor dem Schliessen (Reihenfolge der Schreibaufrufe)
    schreib = [e[1:3] for e in welt.gh_schreibend()]
    assert schreib.index(("issue", "comment")) < schreib.index(("issue", "close"))
    pruefe_rm_ohne_gewalt(welt)
    pruefe_alles_weg(welt, out)
    assert welt.remote_kopf() == welt.kopf, "die Sicherung auf origin bleibt"


# ---------------------------------------------------------------- Beispiel 2
def test_beispiel_2_zweig_nur_lokal_wird_gepusht(tmp_path, monkeypatch, capsys):
    # Gegeben: Zweig nie gepusht. Dann: Push des Zweigs, Gegenlesung, danach wie Beispiel 1.
    welt = neue_welt(tmp_path, monkeypatch, "b2", gepusht=False)
    assert welt.remote_kopf() is None
    rc, out = verworfen(welt, capsys)
    assert rc == 0, out
    pushes = welt.git_aufrufe("push")
    assert len(pushes) == 1 and any(ZWEIG in a for a in pushes[0]), pushes
    assert not any(a.startswith("--force") or a == "-f" for a in pushes[0]), "nie force"
    assert welt.remote_kopf() == welt.kopf, "origin trägt den lokalen Kopf"
    pruefe_verweis(welt)
    pruefe_geschlossen_nicht_geplant(welt)
    pruefe_rm_ohne_gewalt(welt)
    pruefe_alles_weg(welt, out)


# ---------------------------------------------------------------- Beispiel 3
def test_beispiel_3_unsauberer_ordner_bricht_vor_jeder_wirkung_ab(tmp_path, monkeypatch, capsys):
    # Gegeben: nicht eingecheckte Datei entwurf.md. Dann: Abbruch, nichts geändert; Ticket bleibt OPEN.
    welt = neue_welt(tmp_path, monkeypatch, "b3a", gepusht=False)
    (welt.target / "entwurf.md").write_text("offen\n", encoding="utf-8")
    rc, out = verworfen(welt, capsys)
    assert rc not in (0, None), out
    assert "entwurf.md" in out and "nichts geändert" in out.replace("geaendert", "geändert"), out
    assert welt.git_aufrufe("push") == []
    assert welt.gh_schreibend() == [] and welt.state == "OPEN"
    assert rm_aufrufe(welt) == []
    assert (welt.target / "entwurf.md").exists() and welt.lokale_zweige() != "" and welt.entry
    assert welt.remote_kopf() is None

    # Zweite Haelfte: Die Datei entsteht erst NACH der Sicherung (beim Schliessen); unmittelbar vor `rm`
    # bricht die Pruefung ab, es gibt keinen `rm`.
    spaet = neue_welt(tmp_path, monkeypatch, "b3b")

    def datei_erscheint(w):
        (w.target / "spaet.md").write_text("neu\n", encoding="utf-8")

    spaet.nach_close = datei_erscheint
    rc, out = verworfen(spaet, capsys)
    assert rc not in (0, None), out
    assert rm_aufrufe(spaet) == [], "kein rm bei unsauberem Ordner"
    assert (spaet.target / "spaet.md").exists() and spaet.lokale_zweige() != ""


# ---------------------------------------------------------------- Beispiel 4
def test_beispiel_4_push_scheitert_und_remote_verschwindet(tmp_path, monkeypatch, capsys):
    # Teil a: Push scheitert -> Abbruch "Sicherung nicht belegt; nichts geräumt", alles unverändert.
    a = neue_welt(tmp_path, monkeypatch, "b4a", gepusht=False)
    a.push_fehler = True
    rc, out = verworfen(a, capsys)
    assert rc not in (0, None), out
    assert "Sicherung nicht belegt" in out and "nichts geräumt" in out, out
    assert a.gh_schreibend() == [] and a.state == "OPEN"
    assert rm_aufrufe(a) == []
    assert a.target.exists() and a.lokale_zweige() != "" and a.entry

    # Teil b: Der Remote-Zweig verschwindet zwischen Sicherung und Raeumen (beim Schliessen):
    # `rm` raeumt nur Arbeitsdateien, `branch -D` wird verweigert, Exit 1, Zweig bleibt lokal.
    b = neue_welt(tmp_path, monkeypatch, "b4b")

    def remote_weg(w):
        _git(w.remote, "update-ref", "-d", f"refs/heads/{ZWEIG}")

    b.nach_close = remote_weg
    rc, out = verworfen(b, capsys)
    assert rc == 1, out
    assert "lokaler Zweig behalten, Remote-Sicherung fehlt" in out, out
    assert b.lokale_zweige() != "", "Commits bleiben im lokalen Zweig"
    assert not any(a_[:2] == ("branch", "-D") for a_ in b.git_log), "kein branch -D ohne Remote-Beleg"
    b.nach_close = None
    pushes_vorher = len(b.git_aufrufe("push"))

    # Wiederholung (Ordner und Orca-Eintrag sind weg): ordnerloser Weg, V5 pusht neu, dann wird geraeumt.
    assert not b.target.exists() and b.entry is False
    rc, out = verworfen(b, capsys)
    assert rc == 0, out
    assert len(b.git_aufrufe("push")) == pushes_vorher + 1, "Sicherung wird neu gepusht"
    assert b.remote_kopf() == b.kopf
    assert b.lokale_zweige() == ""
    assert len(b.marken_kommentare()) == 1, "kein zweiter Verweis-Kommentar"
    assert len(schliessen_aufrufe(b)) == 1, "kein zweites Schliessen"


# ---------------------------------------------------------------- Beispiel 5
def test_beispiel_5_ohne_wort_exit_2_und_gelandeter_zweig(tmp_path, monkeypatch, capsys):
    # Teil a: ohne --hans-wort, auch bei Tafel `aus` -> Exit 2, Hinweis "Pflicht", nichts geändert.
    a = neue_welt(tmp_path, monkeypatch, "b5a")
    a.st = "aus"
    rc, out = lauf(a, capsys, "--verworfen")
    assert rc == 2, out
    assert "--hans-wort" in out and "Pflicht" in out, out
    assert a.calls == [] or all(c[0] != "gh" or c[1:3] == ("issue", "view") for c in a.calls)
    assert a.gh_schreibend() == [] and rm_aufrufe(a) == [] and a.state == "OPEN"

    # Teil b: Zweig schon in origin/main (gelandet) -> "nicht anwendbar", Hinweis auf normales ende.
    b = neue_welt(tmp_path, monkeypatch, "b5b")
    _git(b.target, "push", "-q", "origin", "HEAD:main")
    rc, out = verworfen(b, capsys)
    assert rc not in (0, None), out
    assert "nicht anwendbar" in out, out
    assert b.gh_schreibend() == [] and rm_aufrufe(b) == [] and b.state == "OPEN"
    assert b.target.exists() and b.lokale_zweige() != ""


# ---------------------------------------------------------------- Beispiel 6
def test_beispiel_6_ordnerlos_zweig_ungelandet(tmp_path, monkeypatch, capsys):
    # Gegeben: Ordner von Hand entfernt, lokaler Zweig ungelandet, Ticket OPEN.
    welt = neue_welt(tmp_path, monkeypatch, "b6")
    welt.ordner_von_hand_loeschen()
    assert welt.lokale_zweige() != ""
    rc, out = verworfen(welt, capsys)
    assert rc == 0, out
    assert welt.remote_kopf() == welt.kopf, "Sicherung belegt (oder gepusht)"
    pruefe_verweis(welt)
    pruefe_geschlossen_nicht_geplant(welt)
    assert welt.lokale_zweige() == "", "lokaler Zweig weg"
    assert rm_aufrufe(welt) == [], "es gibt keinen Orca-Eintrag zu raeumen"

    # Ohne den Schalter bleibt der Abbruch "Zweig ... ungelandet" (Regression des heutigen Weges).
    alt = neue_welt(tmp_path, monkeypatch, "b6alt")
    alt.ordner_von_hand_loeschen()
    rc, out = lauf(alt, capsys, "--hans-wort", "ja")
    assert rc not in (0, None), out
    assert "ungelandet" in out, out
    assert alt.gh_schreibend() == [] and alt.state == "OPEN" and alt.lokale_zweige() != ""


# ---------------------------------------------------------------- Beispiel 7
def test_beispiel_7_wiederholung_nach_teilraeumung(tmp_path, monkeypatch, capsys):
    # Gegeben: Ticket schon zu, Verweis gesetzt, Ordner weg, lokaler Zweig noch da (der Zweig-Rest scheiterte).
    welt = neue_welt(tmp_path, monkeypatch, "b7a")
    welt.state, welt.grund = "CLOSED", "NOT_PLANNED"
    welt.verweis_kommentar()
    welt.ordner_von_hand_loeschen()
    rc, out = verworfen(welt, capsys)
    assert rc == 0, out
    assert kommentar_aufrufe(welt) == [], "kein zweiter Kommentar"
    assert schliessen_aufrufe(welt) == [], "kein zweites Schliessen"
    assert welt.lokale_zweige() == "", "Zweig nach frischer Pruefung entfernt"
    assert welt.remote_kopf() == welt.kopf
    assert "Ticket zu · Ordner weg · Zweig weg · Orca-Eintrag weg" in out, out

    # Kein Zweig, kein Ordner, Ticket noch OPEN -> Abbruch laut, nichts geschlossen.
    leer = neue_welt(tmp_path, monkeypatch, "b7b")
    leer.ordner_von_hand_loeschen()
    _git(leer.haupt, "branch", "-D", ZWEIG)
    _git(leer.remote, "update-ref", "-d", f"refs/heads/{ZWEIG}", check=False)
    rc, out = verworfen(leer, capsys)
    assert rc not in (0, None), out
    assert "nichts zu sichern" in out, out
    assert leer.gh_schreibend() == [] and leer.state == "OPEN"


# ---------------------------------------------------------------- Beispiel 8
def _nur_orca_eintrag(tmp_path, monkeypatch, name, *, ticket_zu):
    """Ordner von Hand weg, Zweig auf origin gesichert, nur der Orca-Eintrag steht noch."""
    welt = neue_welt(tmp_path, monkeypatch, name)
    welt.ordner_von_hand_loeschen()
    welt.entry = True                      # Orca listet den Eintrag noch (Pfad existiert nicht)
    if ticket_zu:
        welt.state, welt.grund = "CLOSED", "NOT_PLANNED"
        welt.verweis_kommentar()
        _git(welt.haupt, "branch", "-D", ZWEIG)
    return welt


def test_beispiel_8_nur_noch_der_orca_eintrag(tmp_path, monkeypatch, capsys):
    # Teil a: Ticket CLOSED, Verweis da, Zweig auf origin: Nachweis erfuellt -> rm ohne --force/--delete-branch.
    zu = _nur_orca_eintrag(tmp_path, monkeypatch, "b8a", ticket_zu=True)
    rc, out = verworfen(zu, capsys)
    assert rc == 0, out
    pruefe_rm_ohne_gewalt(zu)
    assert rm_aufrufe(zu)[0][1:4] == ("worktree", "rm", "--worktree")
    assert rm_aufrufe(zu)[0][4] == "id:repo-id::" + str(zu.target)
    assert zu.entry is False, "Gegenlesung: Eintrag weg"
    assert zu.gh_schreibend() == []

    # Teil b: Ticket OPEN: Reihenfolge Sicherung (hier schon auf origin), Kommentar, Schliessen, dann der Eintrag.
    offen = _nur_orca_eintrag(tmp_path, monkeypatch, "b8b", ticket_zu=False)
    rc, out = verworfen(offen, capsys)
    assert rc == 0, out
    reihe = [e[1:3] if e[0] == "gh" else e[1:3] for e in offen.effects if e[0] in ("gh", "orca")]
    assert reihe.index(("issue", "comment")) < reihe.index(("issue", "close")) < reihe.index(("worktree", "rm"))
    pruefe_rm_ohne_gewalt(offen)
    assert offen.entry is False and offen.lokale_zweige() == ""

    # Teil c: Nachweis unerfuellt (Eintrag gehoert nicht zu diesem Rechner) -> Abbruch vor jeder Wirkung.
    fremd = _nur_orca_eintrag(tmp_path, monkeypatch, "b8c", ticket_zu=False)
    fremd.host_id = "runtime:fremd"
    rc, out = verworfen(fremd, capsys)
    assert rc not in (0, None), out
    assert fremd.gh_schreibend() == [] and rm_aufrufe(fremd) == [] and fremd.state == "OPEN"

    # Teil c2: der Eintrag traegt eine fremde repoId (die Kennung des Repos kommt unabhaengig aus `repo list`).
    anders = _nur_orca_eintrag(tmp_path, monkeypatch, "b8c2", ticket_zu=False)
    anders.eintrag_repo = "anderes-repo"
    rc, out = verworfen(anders, capsys)
    assert rc not in (0, None), out
    assert anders.gh_schreibend() == [] and rm_aufrufe(anders) == [] and anders.state == "OPEN"

    # Teil d: Orca verweigert rm -> Handgriff-Zeile (halte_tafel.py wird abgefangen), Exit 1.
    ablehnt = _nur_orca_eintrag(tmp_path, monkeypatch, "b8d", ticket_zu=True)
    ablehnt.rm_verweigert = True
    handgriffe = []
    def abfangen(argv, *a, **k):
        if any("halte_tafel" in str(x) for x in argv):
            handgriffe.append([str(x) for x in argv])
            return subprocess.CompletedProcess(argv, 0, "", "")
        flags = flags_verborgen(k.pop("creationflags", 0))
        return run_echt(argv, *a, **k, creationflags=flags)

    monkeypatch.setattr(subprocess, "run", abfangen)
    rc, out = verworfen(ablehnt, capsys)
    assert rc == 1, out
    assert "Handgriff" in out or handgriffe, out
    if handgriffe:
        assert any("orca worktree rm --worktree id:" in " ".join(h) for h in handgriffe), handgriffe
    assert ablehnt.entry is True, "der Eintrag bleibt, wenn Orca verweigert"
