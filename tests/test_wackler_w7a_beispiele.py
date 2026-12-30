"""Bauplan SYS-WACKLER-01, Welle W7, Schritt A: Beispiele 1 bis 12.

Nur Testbau. Geändert: diese Datei; Schreib-Abhängigkeiten: leer.
Lese-Abhängigkeiten: quarantaene_eintrag, ticket_sitzung, welle_merge,
testgate_klassen, echter Quarantäne-Hook, zwei Regeln und Worker-Auftrag.
V1/V2: isolierte Mini-Repos und echte pytest-Kinder sind hier Prüfgegenstand;
kein Netz, kein echter Push, kein Commit außerhalb von tmp_path.
H6: 120 s je Kind, aus dem W7-Nachbartest übernommen: Hängerschutz, kein
Laufzeit-Tor. Alle Kinder nicht interaktiv, keine Wiederholung oder Wartezeit.
Beispiel 8 lädt den echten Hook aus einer unveränderten conftest-Dateikopie;
keine Ersetzung ihres aus __file__ abgeleiteten Listenpfads. Die fremden
Suite-Fixtures (halte_tafel, pruef_zeilen, worker_start, ...) sind nicht Teil
dieses Mini-Repos: registriert wird nur der echte Hook (bewusste Näherung).
Beispiele 11/12 prüfen den Inhalt, nie einen dauerhaft eingefrorenen PR-Diff.
Geschützte Dateien im W7-Diff unverändert: absichtlich Aufgabe des Audits.
Git-Status in Beispiel 1: nur die Liste darf schmutzig werden; wörtlich
unveränderter Status wäre mit dem verlangten Anhängen unvereinbar.
"""
from __future__ import annotations

import builtins
import importlib
import inspect
import io
import os
import re
import subprocess
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.start_hilfe import verborgen_kwargs
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV = _ort_wurzeln.ARCHIV_ORDNER

ROOT = Path(__file__).resolve().parents[1]
LISTE = "scripts/testgate_ausnahmen.txt"
KENNUNG = "tests/test_a.py::test_x"
HEUTE = date(2026, 12, 1)
FRIST = "2026-12-08"
ALT = (
    b"tests/test_alt_eins.py::test_alt | Bestand eins | repariert | Team eins | bis 2026-12-04\r\n"
    b"tests/test_alt_zwei.py::test_alt | Bestand zwei | repariert | Team zwei | bis 2026-12-05\r\n"
)
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Abnahme verlangt echten lokalen Git-Klon, Checkout und pytest-Ergebnis",
    zustaendig="Ticket-Sitzung #2670",
)


def schreiben(root, rel, text):
    ziel = root / rel
    ziel.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(text, bytes):
        ziel.write_bytes(text)
    else:
        ziel.write_text(text, encoding="utf-8", newline="\n")


def kind(args, cwd, *, env=None):
    return subprocess.run(
        [str(x) for x in args], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
        **verborgen_kwargs(),
    )


def git(root, *args):
    p = kind(["git", "-c", "core.hooksPath=", *args], root)
    assert p.returncode == 0, f"git {args}: {p.stdout}\n{p.stderr}"
    return p.stdout.strip()


def zeile(bis=FRIST):
    return (f"{KENNUNG} | fremder Wackler (Läufe 20, 21) | Ursache repariert | "
            f"Ticket-Sitzung #2670 | bis {bis}\r\n").encode("utf-8")


@pytest.fixture(autouse=True)
def schutz(monkeypatch, tmp_path):
    """Auch falscher Produktcode darf weder gh noch die echte Liste erreichen."""
    # Import-Aliase bleiben vom folgenden monkeypatch unberuehrt (Vorbild: t3056).
    from subprocess import Popen as popen
    from subprocess import run

    def bewacht(args, *a, **kw):
        assert isinstance(args, (list, tuple)), "Keine Shell-Kommandos in diesen Tests"
        tokens = [str(x) for x in args]
        programm = Path(tokens[0]).stem.lower()
        if programm in {"gh", "curl", "wget", "ssh", "scp"}:
            pytest.fail(f"Außenaufruf verboten: {tokens}")
        if programm == "git":
            assert not any(re.match(r"(?:https?://|ssh://|git@)", t) for t in tokens), tokens
            if any(t in tokens for t in ("fetch", "pull", "push", "clone")):
                cwd = Path(kw.get("cwd") or Path.cwd()).resolve()
                assert cwd.is_relative_to(tmp_path.resolve()), tokens
                if "clone" in tokens:
                    # Quelle und Ziel sind immer absolute Wegwerf-Pfade.
                    for t in tokens[-2:]:
                        assert Path(t).resolve().is_relative_to(tmp_path.resolve()), tokens
                else:
                    with popen(["git", "remote", "get-url", "origin"], cwd=cwd,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, **verborgen_kwargs()) as p:
                        out, _ = p.communicate(timeout=120)
                    assert p.returncode == 0, tokens
                    assert Path(out.decode().strip()).resolve().is_relative_to(tmp_path.resolve()), tokens
        flags = kw.pop("creationflags", 0)
        return popen(args, *a, **kw, **verborgen_kwargs(flags))

    def begrenzt(*a, **kw):
        kw.setdefault("timeout", 120)
        kw.setdefault("stdin", subprocess.DEVNULL)
        flags = kw.pop("creationflags", 0)
        return run(*a, **kw, **verborgen_kwargs(flags))

    monkeypatch.setattr(subprocess, "Popen", bewacht)
    monkeypatch.setattr(subprocess, "run", begrenzt)

    def dateischutz(oeffnen):
        def bewacht_datei(file, mode="r", *a, **kw):
            if not isinstance(file, int) and any(x in mode for x in "wax+"):
                pfad = Path(file).resolve()
                if pfad.as_posix().endswith(LISTE):
                    assert pfad.is_relative_to(tmp_path.resolve()), "Echte Liste ist schreibgeschützt"
            return oeffnen(file, mode, *a, **kw)
        return bewacht_datei

    monkeypatch.setattr(builtins, "open", dateischutz(builtins.open))
    monkeypatch.setattr(io, "open", dateischutz(io.open))
    for key, value in {
        "GIT_TERMINAL_PROMPT": "0", "GIT_EDITOR": "true", "EDITOR": "true",
        "GIT_SEQUENCE_EDITOR": "true", "GIT_PAGER": "cat",
        "GIT_AUTHOR_DATE": "2026-12-01T12:00:00+00:00",
        "GIT_COMMITTER_DATE": "2026-12-01T12:00:00+00:00",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTEST_ADDOPTS": "",
        "PYTHONIOENCODING": "utf-8",
    }.items():
        monkeypatch.setenv(key, value)


@pytest.fixture
def module(monkeypatch):
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    q = importlib.import_module("quarantaene_eintrag")
    monkeypatch.setitem(sys.modules, "scripts.quarantaene_eintrag", q)
    monkeypatch.setattr(q, "heute", lambda: HEUTE)
    return SimpleNamespace(
        q=q, ts=importlib.import_module("ticket_sitzung"),
        wm=importlib.import_module("welle_merge"),
    )


class Welt:
    def __init__(self, root, module, *, dateien=None, aenderung=None, liste=ALT):
        self.root, self.m = root, module
        root.mkdir()
        dateien = {
            "scripts/__init__.py": "", "tests/__init__.py": "",
            "tests/conftest.py": "# Minimale pytest-Infrastruktur des Wegwerf-Projekts.\n",
            "scripts/a.py": "X = 1\n", "scripts/b.py": "X = 1\n",
            "scripts/c.py": "X = 1\n",
            "tests/test_a.py": "def test_x(): assert True\n",
            "tests/test_alt_eins.py": "def test_alt(): assert True\n",
            "tests/test_alt_zwei.py": "def test_alt(): assert True\n",
            "pytest.ini": "[pytest]\n", ".gitignore": "_runtime/\n__pycache__/\n",
            LISTE: liste,
            "scripts/testgate_klassen.py": (ROOT / "scripts/testgate_klassen.py").read_bytes(),
            # GL-26: testgate_klassen importiert start_hilfe (Fenster-Verbot) und git_lesen (Index-Kopie) als Geschwister-Module
            "scripts/start_hilfe.py": (ROOT / "scripts/start_hilfe.py").read_bytes(),
            "scripts/git_lesen.py": (ROOT / "scripts/git_lesen.py").read_bytes(),
            **(dateien or {}),
        }
        for rel, text in dateien.items():
            schreiben(root, rel, text)
        git(root, "init", "-b", "main")
        for key, value in {"user.name": "W7A Test", "user.email": "w7a@example.invalid",
                           "core.autocrlf": "false", "commit.gpgsign": "false"}.items():
            git(root, "config", key, value)
        git(root, "add", ".")
        git(root, "commit", "-m", "lokales main")
        ursprung = root.parent / "origin.git"
        git(root, "init", "--bare", str(ursprung))
        git(root, "remote", "add", "origin", str(ursprung))
        git(root, "push", "origin", "main")  # Nur der lokale Bare-Ursprung, kein echter Push.
        git(root, "fetch", "origin", "main")
        git(root, "checkout", "-b", "ticket/2670-w7a")
        for rel, text in (aenderung if aenderung is not None else {"scripts/b.py": "X = 2\n"}).items():
            schreiben(root, rel, text)
        git(root, "add", ".")
        git(root, "commit", "--allow-empty", "-m", "PR Änderung")
        self.kopf = git(root, "rev-parse", "HEAD")
        self.anzahl = git(root, "rev-list", "--count", "HEAD")
        self.status = git(root, "status", "--porcelain", "--untracked-files=no")
        self.vorher = (root / LISTE).read_bytes()

    def cli(self, kennung=KENNUNG, grund="fremder Wackler"):
        return self.m.q.main([
            "eintragen", "--ordner", str(self.root), "--kennung", kennung,
            "--grund", grund, "--lauf", "20", "--lauf", "21",
        ])

    def kein_commit(self):
        assert git(self.root, "rev-parse", "HEAD") == self.kopf
        assert git(self.root, "rev-list", "--count", "HEAD") == self.anzahl

    def unveraendert(self):
        assert (self.root / LISTE).read_bytes() == self.vorher
        self.kein_commit()

    def aufgeraeumt(self):
        basis = self.root / self.m.q.MAIN_LAUF_BASIS
        assert not basis.exists() or not list(basis.iterdir()), list(basis.iterdir())
        worktrees = git(self.root, "worktree", "list", "--porcelain")
        assert [x for x in worktrees.splitlines() if x.startswith("worktree ")] == [
            "worktree " + self.root.resolve().as_posix()]


@pytest.fixture
def welt(tmp_path, module):
    return lambda **kw: Welt(tmp_path / "zweig", module, **kw)


def ablehnung(w, capsys, grund, *details, kennung=KENNUNG, text="fremder Wackler"):
    assert w.cli(kennung, text) == 2
    out = capsys.readouterr()
    meldung = out.out + out.err
    for wort in (grund, *details):
        assert wort.casefold() in meldung.casefold(), (wort, meldung)
    w.unveraendert()
    return meldung


def kein_main(monkeypatch, q):
    monkeypatch.setattr(q, "main_lauf", lambda *a: pytest.fail("main-Lauf trotz früherer Weigerung"),
                        raising=False)


def beobachte_main(monkeypatch, w):
    """Nur Beobachter: Git und pytest laufen unverändert durch die echte Naht."""
    q = w.m.q
    # Unabhängig vom lokalen origin/main-Ref direkt den lokalen Ursprung lesen.
    ursprung = Path(git(w.root, "remote", "get-url", "origin"))
    main_kopf = git(ursprung, "rev-parse", "refs/heads/main")
    pr_kopf = git(w.root, "rev-parse", "HEAD")
    assert main_kopf != pr_kopf, "Prüfzweig braucht einen eigenen Commit"
    git_echt, pytest_echt = q._git, q._pytest_im_klon
    aufrufe, tests = [], []

    def git_spur(ordner, *args):
        aufrufe.append((Path(ordner), args))
        return git_echt(ordner, *args)

    def pytest_spur(klon, kennung):
        klon_kopf = git(Path(klon), "rev-parse", "HEAD")
        assert klon_kopf == main_kopf, "pytest läuft nicht auf dem Ursprungs-main"
        assert klon_kopf != pr_kopf, "pytest darf nicht den PR-Kopf prüfen"
        tests.append((Path(klon), kennung))
        return pytest_echt(klon, kennung)

    monkeypatch.setattr(q, "_git", git_spur)
    monkeypatch.setattr(q, "_pytest_im_klon", pytest_spur)
    return aufrufe, tests


def test_bsp01_cli_genau_eine_zeile_keine_commits_echter_main(welt, monkeypatch):
    w = welt()
    _, tests = beobachte_main(monkeypatch, w)
    assert w.m.q.TICKET == 4565 and w.m.q.FRIST_TAGE == 7
    assert w.m.q.ZUSTAENDIG == "Ticket-Sitzung #4565"
    assert w.m.q.frist() == date(2026, 12, 8)
    assert w.cli() == 0
    daten = (w.root / LISTE).read_bytes()
    assert daten[:len(ALT)] == ALT
    neu = daten[len(ALT):].decode("utf-8").splitlines()
    assert len(neu) == 1
    spalten = [s.strip() for s in neu[0].split("|")]
    assert len(spalten) == 5 and all(spalten)
    assert spalten[0] == KENNUNG
    assert spalten[3:] == ["Ticket-Sitzung #4565", "bis 2026-12-08"]
    assert re.search(r"\b2026-12-08\b", spalten[4])
    for nr in (20, 21):
        assert re.search(rf"\b{nr}\b", spalten[1])
    w.kein_commit()
    assert w.status == ""
    assert git(w.root, "status", "--porcelain", "--untracked-files=no").strip() == "M " + LISTE
    p = kind([sys.executable, "scripts/testgate_klassen.py", "check"], w.root)
    assert p.returncode == 0, p.stdout + p.stderr
    assert len(tests) == 1 and tests[0][1] == KENNUNG
    assert not tests[0][0].exists(), "Wegwerf-Klon nach erfolgreichem Lauf übrig"
    w.aufgeraeumt()


def test_bsp02_zweiter_cli_exit3_schon_aktiv(welt, monkeypatch, capsys):
    w = welt()
    assert w.cli() == 0
    w.vorher = (w.root / LISTE).read_bytes()
    capsys.readouterr()
    kein_main(monkeypatch, w.m.q)
    assert w.cli() == 3
    out = capsys.readouterr()
    assert "schon aktiv" in out.out + out.err
    w.unveraendert()


@pytest.mark.parametrize("kennung,grund,diagnose", [
    ("tests/test_a.py::test_pipe[|]", "Beleg", "enthält |"),
    ("tests/test_omega.py", "Beleg", "pfad::testname"),
    ("tests/test_delta.py::test_y", "Beleg", "fehlt in HEAD"),
    ("tests/test_a.py::test_x", "erste\nzweite", "Zeilenumbruch"),
])
def test_bsp03_ungueltige_eingaben_exit2(welt, monkeypatch, capsys, kennung, grund, diagnose):
    w = welt()
    kein_main(monkeypatch, w.m.q)
    meldung = ablehnung(w, capsys, diagnose, kennung=kennung, text=grund)
    # Der Dateiname selbst darf die Diagnose nicht vortäuschen.
    assert diagnose in meldung.replace(kennung, "")


def test_bsp04_abgelaufen_keine_verlaengerung(welt, monkeypatch, capsys):
    w = welt(liste=ALT + zeile("2026-11-30"))
    kein_main(monkeypatch, w.m.q)
    ablehnung(w, capsys, "Quarantäne abgelaufen, kein automatisches Verlängern")
    assert (w.root / LISTE).read_bytes().count(KENNUNG.encode()) == 1


@pytest.mark.parametrize("fall,pfad", [
    ("test", "tests/test_a.py"), ("name", "scripts/a.py"),
    ("import", "scripts/c.py"), ("transitiv", "scripts/d.py"),
    ("testimport", "tests/test_helfer.py"),
    ("testimport_transitiv", "scripts/d.py"),
    ("prozess", "scripts/prozess_kennung.py"),
    ("datei", "daten/wert.txt"), ("datei", "docs/hinweis.md"),
    ("datei", "regeln/hinweis.md"),
    ("unlesbar", "scripts/fremd.py"), ("diff", "scripts/fremd.py"),
])
def test_bsp05_beruehrt_oder_unentscheidbar_kein_main(welt, monkeypatch, capsys, fall, pfad):
    dateien = {}
    if fall in {"import", "transitiv", "unlesbar"}:
        dateien = {"tests/test_a.py": "import scripts.c\ndef test_x(): assert True\n",
                   "scripts/c.py": "import scripts.d\n", "scripts/d.py": "X = 1\n"}
    if fall.startswith("testimport"):
        dateien = {"tests/test_a.py": "from tests import test_helfer\ndef test_x(): assert True\n",
                   "tests/test_helfer.py": "import scripts.d\n", "scripts/d.py": "X = 1\n"}
    if fall == "unlesbar":
        dateien["scripts/d.py"] = b"\xff\xfe\xff unlesbar\n"
    if fall == "prozess":
        dateien["tests/test_a.py"] = (
            "import subprocess\ndef test_x(): subprocess.run(['python', 'scripts/prozess_kennung.py'])\n")
    if fall == "datei":
        dateien["tests/test_a.py"] = (
            "from pathlib import Path\ndef test_x(): Path('daten/wert.txt').read_text()\n")
    dateien.setdefault(pfad, "X = 1\n")
    w = welt(dateien=dateien, aenderung={pfad: "# PR\ndef test_x(): assert True\n"})
    if fall == "diff":
        git(w.root, "update-ref", "-d", "refs/remotes/origin/main")
        git(w.root, "update-ref", "-d", "refs/heads/main")
        git(w.root, "remote", "set-url", "origin", str(w.root.parent / "abwesend.git"))
    kein_main(monkeypatch, w.m.q)
    text = ablehnung(w, capsys, "vom PR berührt")
    if fall not in {"unlesbar", "diff"}:
        assert pfad in text
    elif fall == "unlesbar":
        assert "scripts/d.py" in text and re.search("lesbar|lesen|decode|kodier|syntax", text, re.I)
    else:
        assert re.search("Diff|Referenz|origin/main|main", text, re.I)
    if fall in {"prozess", "datei"}:
        assert "nicht entscheidbar" in text


@pytest.mark.parametrize("quelle,ergebnis", [
    ("def test_x(): assert False\n", "FAILED"),
    ("import pytest\ndef test_x(): pytest.skip('absichtlich')\n", "SKIPPED"),
    ("import pytest\n@pytest.mark.xfail\ndef test_x(): assert False\n", "XFAIL"),
    ("import modul_gibt_es_nicht_w7a\ndef test_x(): assert True\n", "ERROR"),
])
def test_bsp06_main_nur_passed_ist_gruen(welt, monkeypatch, capsys, quelle, ergebnis):
    w = welt(dateien={"tests/test_a.py": quelle})
    # Der Test bleibt gegenüber main unverändert, nur scripts/b.py ändert sich.
    # Der Beobachter verlangt trotzdem den main-Commit statt des PR-Commits.
    assert git(w.root, "show", "HEAD:tests/test_a.py") == quelle.strip()
    assert git(w.root, "show", "main:tests/test_a.py") == quelle.strip()
    _, tests = beobachte_main(monkeypatch, w)
    ablehnung(w, capsys, "auf main nicht grün", ergebnis)
    assert len(tests) == 1
    w.aufgeraeumt()


@pytest.mark.parametrize("fall", ["fetch", "klon", "checkout", "test_fehlt", "kein_junit", "leeres_junit"])
def test_bsp07_main_unmoeglich_raeumt_auch_nach_fehler_auf(welt, monkeypatch, capsys, fall):
    # Bei test_fehlt existiert die Testdatei in HEAD, aber test_x nicht auf main.
    dateien = {"tests/test_a.py": "def test_anders(): assert True\n"} if fall == "test_fehlt" else {}
    w = welt(dateien=dateien)
    q = w.m.q
    git_echt = q._git
    # Fehlende Nähte sind erwartetes Rot, kein xfail/skip.
    assert callable(q.main_lauf)
    klone = []

    def git_fehler(ordner, *args):
        if args and args[0] == "clone":
            klone.append(Path(args[-1]))
            if fall == "klon":
                Path(args[-1]).mkdir(parents=True, exist_ok=True)
                schreiben(Path(args[-1]), "teilweise.txt", "angefangener Klon")
                return subprocess.CompletedProcess(args, 128, "", "Klon absichtlich gescheitert")
        if args and args[0] == "checkout" and fall == "checkout":
            # Kein nachgestellter Exit: echtes git checkout mit unbrauchbarem
            # Index-Pfad. Systemgrenzen-Fehlerinjektion, kein Fake des Urteils.
            with monkeypatch.context() as mp:
                mp.setenv("GIT_INDEX_FILE", str(Path(ordner)))
                return git_echt(ordner, *args)
        return git_echt(ordner, *args)

    monkeypatch.setattr(q, "_git", git_fehler)
    if fall == "fetch":
        git(w.root, "remote", "set-url", "origin", str(w.root.parent / "nicht_vorhanden.git"))
    if fall in {"kein_junit", "leeres_junit"}:
        monkeypatch.setattr(q, "_pytest_im_klon", lambda *a: (0, "", None if fall == "kein_junit" else ""))
    text = ablehnung(w, capsys, "main-Lauf nicht möglich")
    rest = text.replace("main-Lauf nicht möglich", "").replace(KENNUNG, "").strip(" :\n-")
    assert rest, "Konkreter Grund fehlt"
    assert "vermutlich grün" not in text
    if fall == "fetch":
        assert re.search("fetch|abruf|origin|erreich", rest, re.I)
    if fall == "klon":
        assert re.search("klon|clone", rest, re.I)
    if fall == "checkout":
        assert re.search("checkout|index", rest, re.I)
    if fall == "test_fehlt":
        assert re.search("fehlt|nicht gefunden|not found|kein.*Test", rest, re.I)
    if fall in {"kein_junit", "leeres_junit"}:
        assert re.search("lesbar|Ergebnis|JUnit", rest, re.I)
    assert all(not p.exists() for p in klone)
    w.aufgeraeumt()


@pytest.mark.parametrize("lage,exitcode", [("aktiv", 0), ("ohne", 1), ("gestern", 1)])
def test_bsp08_echter_hook_default_pfad_und_feste_uhr(welt, lage, exitcode):
    w = welt()
    assert w.cli() == 0  # Zeile wirklich erzeugt; main ist dabei grün.
    schreiben(w.root, "tests/test_a.py", "def test_x(): assert False, 'immer rot'\n")
    daten = (w.root / LISTE).read_bytes()
    if lage == "ohne":
        schreiben(w.root, LISTE, ALT)
    elif lage == "gestern":
        schreiben(w.root, LISTE, daten.replace(b"bis 2026-12-08", b"bis 2026-11-30"))
    for rel in ("tests/conftest.py", "tests/_fenster_schutz.py", "tests/_orca_sperre.py",
                "scripts/ablage_zustand.py"):
        schreiben(w.root, rel, (ROOT / rel).read_bytes())
    # Nur die Registrierung wird eingegrenzt, nicht Implementierung/Listenpfad.
    schreiben(w.root, "w7a_hook.py", f'''
import datetime
import importlib.util
import sys
from pathlib import Path
from unittest.mock import patch
spec = importlib.util.spec_from_file_location('echtes_conftest', Path(__file__).parent / 'tests/conftest.py')
modul = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = modul
spec.loader.exec_module(modul)
class FestesDatum(datetime.date):
    @classmethod
    def today(cls):
        return cls.fromisoformat({w.m.q.heute().isoformat()!r})
def pytest_collection_modifyitems(session, config, items):
    with patch('datetime.date', FestesDatum):
        modul.pytest_collection_modifyitems(session, config, items)
''')
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(w.root), str(w.root / "scripts")]))
    p = kind([sys.executable, "-m", "pytest", KENNUNG, "--noconftest", "-p", "w7a_hook",
              "-p", "no:cacheprovider", "-q", "-rA"], w.root, env=env)
    assert p.returncode == exitcode, p.stdout + p.stderr
    assert ("1 xfailed" if lage == "aktiv" else "1 failed") in p.stdout
    if lage == "aktiv":
        assert "XFAIL" in p.stdout
    else:
        assert "xfailed" not in p.stdout and "XFAIL" not in p.stdout


def abschnitt(text, titel):
    # [^\n]* ist absichtlich auf EINE Überschriftzeile begrenzt.
    treffer = re.search(r"(?ims)^#{1,6} [^\n]*" + titel + r"[^\n]*\n(.*?)(?=^#{1,6} |\Z)", text)
    assert treffer, f"Abschnitt fehlt: {titel}"
    return treffer[1]


def befehlsbedingungen(text):
    """Bedingungen dem Befehl zuordnen, nicht nur irgendwo Wörter finden."""
    assert "quarantaene_eintrag.py eintragen" in text
    assert re.search(r"(?:Befehl|eintragen)[\s\S]*prüf", text, re.I)
    assert re.search(r"nicht[^.\n]*berührt|unberührt", text, re.I)
    assert re.search(r"auf\s+`?main`?\s+grün", text, re.I)
    assert re.search(r"verweig|weigert|lehnt[^.\n]*ab", text, re.I)


def test_bsp09_regel_e_sitzung_befehl_bedingungen_fristsache():
    # Der neue Regeltext darf die Vorgaben auch unter einer neuen Überschrift
    # tragen; nicht am überholten Abschnitt (e) festhalten.
    e = (ROOT / "regeln/bei-skript-und-pruefer-bau/regel_schwere_tests_quarantaene_2026-11-15_ticket-1978.md").read_text(encoding="utf-8")
    befehlsbedingungen(e)
    assert re.search(r"Sitzung[^.\n]*(?:trägt|eintrag)|(?:träg|eintrag)[^.\n]*Sitzung", e, re.I)
    assert re.search(r"(?:Warteschlange|Pull-Request)[^.\n]*(?:hinaus|raus|abgewiesen|wirft)", e, re.I)
    assert re.search(r"rot\w*\s+Test|Test[^.\n]*rot", e, re.I)
    assert re.search(r"nicht[^.\n]*geändert|unverändert|unberührt", e, re.I)
    assert "Ticket-Sitzung #4565" in e and re.search(r"\b7\s+Tage\b", e)
    assert re.search(r"meld[^.\n]*(?:an|am)[^.\n]*#4565", e, re.I)
    assert re.search(r"(?:kein[^.\n]*Wort[^.\n]*Hans|ohne[^.\n]*(?:Hans|Rückfrage))", e, re.I)
    assert "nur auf Hans' Wort" not in e
    assert not re.search(r"automatisch[^.\n]*\blanden\b|\blanden\b[^.\n]*automatisch", e, re.I)


def test_bsp11_echter_cmd_landen_blockiert_ohne_quarantaene(welt, monkeypatch):
    w = welt()
    ts = w.m.ts
    zaehler = Counter()

    def verboten(name):
        def aufruf(*a, **kw):
            zaehler[name] += 1
            pytest.fail(f"landen darf {name} nicht auslösen")
        return aufruf

    def landen(*a, **kw):
        zaehler["landen"] += 1
        return SimpleNamespace(status="BLOCKED", message="ks-tests rot in der Warteschlange", pr="3125")

    def pruefreihe(args, ordner, zweig, nr, steuer, stand, **kw):
        stand.update(konflikt=False, zaehler=0, uebergabe="Test-Übergabe")
        yield ts.FORM_ENDE

    monkeypatch.setattr(ts, "_landeordner_suchen", lambda *a: w.root)
    monkeypatch.setattr(ts, "_landeordner_pruefen", lambda *a: "ticket/2670-w7a")
    monkeypatch.setattr(ts, "_ticket_lage", lambda *a: (False, 0))
    monkeypatch.setattr(ts, "_pruefreihe", pruefreihe)
    monkeypatch.setattr(ts, "_papiere_landen", lambda *a: None)
    monkeypatch.setattr(ts, "_landestand_mangel", lambda *a: (None, None))
    monkeypatch.setattr(ts, "_abschluss_baustein", lambda *a: None)
    monkeypatch.setattr(ts, "_pr_lesen", lambda *a: None)
    monkeypatch.setattr(ts, "_pr_text", lambda *a: "PR Text")
    monkeypatch.setattr(ts, "_offene_prs_nachziehen", lambda *a: 0)
    monkeypatch.setattr(ts, "_hauptordner", lambda *a: str(w.root))
    monkeypatch.setattr(ts, "_landen_zeile", lambda *a: "Lande-Telemetrie")
    for name in ("_folge_uebersehen_schreiben", "_merge_nachlese", "_board_abgleich", "_halt_labels"):
        monkeypatch.setattr(ts, name, lambda *a, **kw: None)
    monkeypatch.setattr(ts, "_pr_landen_mit_vortest", landen)
    monkeypatch.setattr(w.m.wm, "pruefweg_dateien", lambda *a: [])   # Ordner ohne origin/main
    monkeypatch.setattr(ts, "_gh", verboten("GitHub/Lauf-Liste"))
    monkeypatch.setattr(ts, "_issue_kommentar", verboten("Kommentar"))
    # Alte Wege, falls noch vorhanden, an der Außennaht laut sperren.
    monkeypatch.setattr(w.m.q, "gh", verboten("Lauf-Liste"), raising=False)
    monkeypatch.setattr(w.m.q, "gh_bin", verboten("Prüfbericht"), raising=False)
    git_echt = ts.git

    def kein_commit(*a, **kw):
        if any(isinstance(x, (list, tuple)) and "commit" in x for x in a) or "commit" in a:
            return verboten("Commit")(*a, **kw)
        return git_echt(*a, **kw)

    monkeypatch.setattr(ts, "git", kein_commit)
    args = SimpleNamespace(nr="2670", beispiele_hans_go=None, nur_pruefen=False, tests=False, papier=False)
    assert ts.cmd_landen(args) == 2
    assert zaehler == Counter(landen=1)
    for name in ("Commit", "GitHub/Lauf-Liste", "Lauf-Liste", "Prüfbericht", "Kommentar"):
        assert zaehler[name] == 0
    w.unveraendert()


def test_bsp11_lande_verdrahtung_entfernt(module):
    assert not hasattr(module.ts, "_quarantaene_beim_landen")
    assert not hasattr(module.wm, "WARTESCHLANGE_ROT")


def test_bsp12_nur_eintragen_kein_belegen_kein_gh(module):
    quelle = inspect.getsource(module.q)
    assert "def belegen" not in quelle
    assert "gh(" not in quelle and "gh_bin(" not in quelle and '"gh"' not in quelle
    with pytest.raises(SystemExit) as exc:
        module.q.main(["belegen"])
    assert exc.value.code == 2


