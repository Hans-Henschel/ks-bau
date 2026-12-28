"""Bauplan SYS-WACKLER-01, Welle W8 (Schritt B 1): Beispiele 1 bis 9.

Nur Testbau, vor dem Code-Bau von unabhängiger Hand geschrieben. Geändert: diese Datei;
Schreib-Abhängigkeiten: leer. Lese-Abhängigkeiten: `scripts/quarantaene_eintrag.py`
(`eintragen()`, `main_lauf()`, `_pytest_im_klon()`, `_git()`, `main()`), `scripts/testgate_klassen.py`,
`scripts/ticket_sitzung.py`, `scripts/worker_wackler.py`.

Vertrag laut Bauplan Ebene B „### W8“: Option `--neustart` am Befehl `eintragen`; erstes Grün →
unveränderter W7-Weg „auf main grün“; erstes reguläres Rot → genau ein zweiter frischer `main_lauf()`;
danach Grün → „wackelt“ (Exit 0, eine Zeile), nochmals Rot → „unentschieden“ (Exit 2, nichts geschrieben).
Exit 0 nur bei geschriebener Zeile, 3 schon aktiv, 2 verweigert/unentschieden.

Wechselnd rot/grün ohne Zufall: Die Wegwerf-conftest liest und erhöht eine Zähler-Datei AUSSERHALB des
Klons (absoluter Pfad unter tmp_path); das Muster (z. B. "RG") legt je Lauf-Nummer Rot oder Grün fest.
Die Testdatei selbst bleibt frei von Prozess-/Datei-Markern, damit S1a sie entscheiden kann.
Wo Ebene B offen lässt (Form der Belegorte), wird die schwächste prüfbare Aussage getestet.
Kein gh, kein Netz außer lokalen Wegwerf-Ursprüngen; die echte Liste ist schreibgeschützt.
H6: 120 s je Hilfs-Kind (aus W7 übernommen), Hängerschutz, kein Laufzeit-Tor.
"""
from __future__ import annotations

import builtins
import importlib
import io
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from _lebenszeichen_uhr import LebenszeichenUhr
from scripts.start_hilfe import verborgen_kwargs

ROOT = Path(__file__).resolve().parents[1]
LISTE = "scripts/testgate_ausnahmen.txt"
KENNUNG = "tests/test_a.py::test_x"
HEUTE = date(2026, 12, 4)
FRIST = "2026-12-11"
ZUSTAENDIG = "Ticket-Sitzung #4565"
ALT = (
    b"tests/test_alt_eins.py::test_alt | Bestand eins | repariert | Team eins | bis 2026-12-05\r\n"
    b"tests/test_alt_zwei.py::test_alt | Bestand zwei | repariert | Team zwei | bis 2026-12-06\r\n"
)
TEST_STANDARD = "def test_x(wechsel):\n    assert wechsel == 'G'\n"
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Abnahme verlangt echten lokalen Git-Klon, zwei frische pytest-Kinder und Lebenszeichen",
    zustaendig="Ticket-Sitzung #2670",
)

CONFTEST = '''# Wegwerf-Infrastruktur W8: Zähler außerhalb des Klons steuert Rot/Grün je Lauf.
# #5577: lebendig/still warten auf die Freigabe-Datei der Testuhr (H2: kurz neu lesen,
# 60 s Deckel als reiner Haengerschutz, Ende mit klarer Ausnahme).
import os
import time
from pathlib import Path

import pytest

ZAEHLER = Path({zaehler!r})
LOG = Path({log!r})
FREIGABE = Path({freigabe!r})
MUSTER = {muster!r}
MODUS = {modus!r}
TAKT = 0.05
DECKEL = 60.0


def _haenger(was):
    raise AssertionError(
        f"{{was}}: Freigabe-Datei {{FREIGABE}} nach {{DECKEL}} s nicht erschienen")


@pytest.fixture
def wechsel(request, capsys):
    n = int(ZAEHLER.read_text(encoding="utf-8")) if ZAEHLER.exists() else 0
    ZAEHLER.write_text(str(n + 1), encoding="utf-8")
    with LOG.open("a", encoding="utf-8") as handle:
        handle.write(request.node.nodeid + "\\n")
    if MODUS == "absturz":
        os._exit(7)
    if MODUS == "still":
        ende = time.monotonic() + DECKEL
        while not FREIGABE.exists():
            if time.monotonic() >= ende:
                _haenger("still")
            time.sleep(TAKT)
    if MODUS == "lebendig":
        ende = time.monotonic() + DECKEL
        with capsys.disabled():
            while not FREIGABE.exists():
                if time.monotonic() >= ende:
                    _haenger("lebendig")
                print("lebenszeichen", flush=True)
                time.sleep(TAKT)
    return MUSTER[min(n, len(MUSTER) - 1)]
'''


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


def zeile(kennung=KENNUNG, bis=FRIST):
    return (f"{kennung} | fremder Wackler (Läufe 20, 21) | Ursache repariert | "
            f"{ZUSTAENDIG} | bis {bis}\r\n").encode("utf-8")


@pytest.fixture(autouse=True)
def schutz(monkeypatch, tmp_path):
    """Auch falscher Produktcode darf weder gh/Netz noch die echte Liste erreichen (Vorlage W7)."""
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
            if any(t in tokens for t in ("fetch", "pull", "push", "clone", "ls-remote")):
                cwd = Path(kw.get("cwd") or Path.cwd()).resolve()
                assert cwd.is_relative_to(tmp_path.resolve()), tokens
                if "clone" in tokens:
                    for t in tokens[-2:]:
                        assert Path(t).resolve().is_relative_to(tmp_path.resolve()), tokens
                else:
                    with popen(["git", "remote", "get-url", "origin"], cwd=cwd,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, **verborgen_kwargs()) as p:
                        out, _ = p.communicate(timeout=120)
                    if p.returncode == 0:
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
        "GIT_AUTHOR_DATE": "2026-12-04T12:00:00+00:00",
        "GIT_COMMITTER_DATE": "2026-12-04T12:00:00+00:00",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1", "PYTEST_ADDOPTS": "",
        "PYTHONIOENCODING": "utf-8",
    }.items():
        monkeypatch.setenv(key, value)


@pytest.fixture
def q(monkeypatch):
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    modul = importlib.import_module("quarantaene_eintrag")
    monkeypatch.setitem(sys.modules, "scripts.quarantaene_eintrag", modul)
    monkeypatch.setattr(modul, "heute", lambda: HEUTE)
    return modul


class Welt:
    """Wegwerf-Repo mit lokalem Bare-Ursprung; der Prüfzweig ändert nur `scripts/b.py` (S1a: unberührt)."""

    def __init__(self, tmp_path, q, monkeypatch, *, muster="RG", modus="", test=TEST_STANDARD,
                 aenderung=None, liste=ALT):
        self.tmp, self.q, self.mp = tmp_path, q, monkeypatch
        self.root = tmp_path / "zweig"
        self.zaehler = tmp_path / "zaehler.txt"
        self.log = tmp_path / "laeufe.log"
        self.freigabe = tmp_path / "freigabe.txt"
        self.root.mkdir()
        dateien = {
            "scripts/__init__.py": "", "tests/__init__.py": "",
            "tests/conftest.py": CONFTEST.format(zaehler=str(self.zaehler), log=str(self.log),
                                                 freigabe=str(self.freigabe),
                                                 muster=muster, modus=modus),
            "scripts/b.py": "X = 1\n", "scripts/c.py": "X = 1\n",
            "tests/test_a.py": test,
            "tests/test_alt_eins.py": "def test_alt(): assert True\n",
            "tests/test_alt_zwei.py": "def test_alt(): assert True\n",
            "pytest.ini": "[pytest]\n", ".gitignore": "_runtime/\n__pycache__/\n",
            LISTE: liste,
            "scripts/testgate_klassen.py": (ROOT / "scripts/testgate_klassen.py").read_bytes(),
            # GL-26: testgate_klassen importiert start_hilfe (Fenster-Verbot) und git_lesen (Index-Kopie) als Geschwister-Module
            "scripts/start_hilfe.py": (ROOT / "scripts/start_hilfe.py").read_bytes(),
            "scripts/git_lesen.py": (ROOT / "scripts/git_lesen.py").read_bytes(),
        }
        for rel, text in dateien.items():
            schreiben(self.root, rel, text)
        git(self.root, "init", "-b", "main")
        for key, value in {"user.name": "W8 Test", "user.email": "w8@example.invalid",
                           "core.autocrlf": "false", "commit.gpgsign": "false"}.items():
            git(self.root, "config", key, value)
        git(self.root, "add", ".")
        git(self.root, "commit", "-m", "lokales main")
        self.ursprung = tmp_path / "origin.git"
        git(self.root, "init", "--bare", str(self.ursprung))
        git(self.root, "remote", "add", "origin", str(self.ursprung))
        git(self.root, "push", "origin", "main")  # Nur der lokale Bare-Ursprung.
        git(self.root, "fetch", "origin", "main")
        git(self.root, "checkout", "-b", "ticket/2670-w8")
        for rel, text in (aenderung if aenderung is not None else {"scripts/b.py": "X = 2\n"}).items():
            schreiben(self.root, rel, text)
        git(self.root, "add", ".")
        git(self.root, "commit", "--allow-empty", "-m", "PR Änderung")
        self.kopf = git(self.root, "rev-parse", "HEAD")
        self.vorher = (self.root / LISTE).read_bytes()
        self.main_kopf = git(self.ursprung, "rev-parse", "refs/heads/main")
        # Beobachter an den echten Nähten (laufen unverändert durch).
        self.main_laeufe, self.pytest_laeufe, self.git_aufrufe = [], [], []
        self.nach_pytest = None
        main_echt, pytest_echt, git_echt = q.main_lauf, q._pytest_im_klon, q._git

        def main_spur(*a, **kw):
            self.main_laeufe.append(a)
            return main_echt(*a, **kw)

        def pytest_spur(klon, kennung, *a, **kw):
            self.pytest_laeufe.append((Path(klon), kennung, git(Path(klon), "rev-parse", "HEAD")))
            ergebnis = pytest_echt(klon, kennung, *a, **kw)
            if self.nach_pytest:
                ergebnis = self.nach_pytest(len(self.pytest_laeufe), ergebnis) or ergebnis
            return ergebnis

        def git_spur(ordner, *args, **kw):
            self.git_aufrufe.append(args)
            return git_echt(ordner, *args, **kw)

        monkeypatch.setattr(q, "main_lauf", main_spur)
        monkeypatch.setattr(q, "_pytest_im_klon", pytest_spur)
        monkeypatch.setattr(q, "_git", git_spur)

    def cli(self, *kennungen, neustart=True, grund="fremder Wackler"):
        args = ["eintragen", "--ordner", str(self.root)]
        for k in (kennungen or (KENNUNG,)):
            args += ["--kennung", k]
        args += ["--grund", grund, "--lauf", "20", "--lauf", "21"]
        if neustart:
            args.append("--neustart")
        try:
            return self.q.main(args)
        except SystemExit as exc:
            return exc.code

    def laeufe(self):
        """Tatsächlich gestartete Testkörper (Zähler außerhalb des Klons)."""
        return int(self.zaehler.read_text(encoding="utf-8")) if self.zaehler.exists() else 0

    def log_zeilen(self):
        return self.log.read_text(encoding="utf-8").splitlines() if self.log.exists() else []

    def unveraendert(self, erwartet=None):
        assert (self.root / LISTE).read_bytes() == (self.vorher if erwartet is None else erwartet)

    def neue_zeilen(self):
        daten = (self.root / LISTE).read_bytes()
        assert daten[:len(ALT)] == ALT, "Bestandszeilen verändert"
        return daten[len(ALT):].decode("utf-8").splitlines()

    def aufgeraeumt(self):
        """Keine liegengebliebenen Wegwerf-Klone (eigener Git-Ordner) und kein git worktree."""
        basis = self.root / self.q.MAIN_LAUF_BASIS
        if basis.exists():
            reste = [p for p in basis.rglob(".git")]
            assert not reste, reste
        for klon, _, _ in self.pytest_laeufe:
            assert not klon.exists(), f"Wegwerf-Klon übrig: {klon}"
        worktrees = git(self.root, "worktree", "list", "--porcelain")
        assert [x for x in worktrees.splitlines() if x.startswith("worktree ")] == [
            "worktree " + self.root.resolve().as_posix()]

    def fetches(self):
        return [a for a in self.git_aufrufe if a and a[0] == "fetch"]


@pytest.fixture
def welt(tmp_path, q, monkeypatch):
    return lambda **kw: Welt(tmp_path, q, monkeypatch, **kw)


def neustart_bekannt(q, capsys):
    """Die Option muss existieren; heute fehlt sie (erwartetes Rot vor dem Bau)."""
    with pytest.raises(SystemExit):
        q.main(["eintragen", "--help"])
    hilfe = capsys.readouterr().out
    assert "--neustart" in hilfe, "Option --neustart fehlt am Befehl eintragen (W8 noch nicht gebaut)"


def ausgabe(capsys):
    out = capsys.readouterr()
    return out.out + out.err


def grund_rest(text, *weg):
    for w in (KENNUNG, *weg):
        text = text.replace(w, "")
    return text.strip(" :\n-")


def belegorte(text, root):
    """Pfade aus Ausgabe/Zeile, die nach dem Lauf tatsächlich existieren (ohne Repo-Wurzel und Liste)."""
    orte = []
    for roh in re.split(r"[\s|,;()<>\"'`]+", text):
        token = roh.strip(".:")
        if not token or ("/" not in token and "\\" not in token):
            continue
        try:
            pfad = Path(token)
            pfad = pfad if pfad.is_absolute() else root / token
            if pfad.exists() and pfad.resolve() not in {root.resolve(), (root / LISTE).resolve()}:
                orte.append(pfad)
        except (OSError, ValueError):
            continue
    return orte


def beleg_text(orte):
    teile = []
    for ort in orte:
        dateien = [ort] if ort.is_file() else [p for p in ort.rglob("*") if p.is_file()]
        for datei in dateien:
            try:
                teile.append(datei.read_text(encoding="utf-8", errors="replace"))
            except OSError:
                continue
    return "\n".join(teile)


# --- Beispiel 1 ---------------------------------------------------------------------------------------------
def test_beispiel_1_rot_dann_gruen_ergibt_genau_eine_wackler_zeile(welt, capsys):
    """Unberührter Test, örtlich erst rot, dann grün, mit Neustart-Option: genau zwei frische Einzeltests
    über main_lauf(), genau eine befristete Zeile mit Zuständigem, Frist und Fundorten beider Ergebnisse;
    kein gh, einziger Netzzugriff das lesende git fetch origin main je main_lauf()."""
    w = welt(muster="RG")
    neustart_bekannt(w.q, capsys)
    assert w.cli() == 0
    text = ausgabe(capsys)
    assert "wackelt" in text.casefold(), text
    assert len(w.main_laeufe) == 2, w.main_laeufe
    assert len(w.pytest_laeufe) == 2 and w.laeufe() == 2
    assert all(k == KENNUNG for _, k, _ in w.pytest_laeufe)
    assert {kopf for _, _, kopf in w.pytest_laeufe} == {w.main_kopf}, "beide Läufe auf demselben origin/main"
    assert w.pytest_laeufe[0][0] != w.pytest_laeufe[1][0], "zweiter Lauf braucht eigenen frischen Klon"
    assert w.log_zeilen() == [KENNUNG, KENNUNG]
    neu = w.neue_zeilen()
    assert len(neu) == 1, neu
    spalten = [s.strip() for s in neu[0].split("|")]
    assert len(spalten) == 5 and all(spalten)
    assert spalten[0] == KENNUNG
    assert spalten[3:] == [ZUSTAENDIG, f"bis {FRIST}"]
    p = kind([sys.executable, "scripts/testgate_klassen.py", "check"], w.root)
    assert p.returncode == 0, p.stdout + p.stderr
    # Fundorte beider Ergebnisse: in Ausgabe oder Zeile genannt, nach dem Lauf vorhanden, Inhalt zeigt Rot und Grün.
    orte = belegorte(text + "\n" + neu[0], w.root)
    assert orte, f"keine vorhandenen Belegorte genannt: {text}"
    beleg = beleg_text(orte)
    assert re.search(r"fail", beleg, re.I) and re.search(r"pass", beleg, re.I), "Belege zeigen nicht Rot und Grün"
    # Netz: nur fetch, genau eines je main_lauf(), nie push/ls-remote/pull.
    assert len(w.fetches()) == 2, w.git_aufrufe
    assert all(a[1:3] == ("origin", "main") for a in w.fetches()), w.fetches()
    assert not [a for a in w.git_aufrufe if a and a[0] in {"push", "pull", "ls-remote"}]
    assert git(w.root, "rev-parse", "HEAD") == w.kopf, "kein Commit"
    w.aufgeraeumt()


# --- Beispiel 2 ---------------------------------------------------------------------------------------------
def test_beispiel_2_sofort_gruen_bleibt_w7_ohne_zweiten_lauf(welt, capsys):
    """Lauf 1 auf origin/main schon grün: kein zweiter Test, Eintrag über W7 „auf main grün“, keine
    Behauptung eines örtlichen Rot/Grün-Wechsels."""
    w = welt(muster="G")
    neustart_bekannt(w.q, capsys)
    assert w.cli() == 0
    text = ausgabe(capsys)
    assert "auf main grün" in text, text
    assert "wackelt" not in text.casefold(), text
    assert len(w.main_laeufe) == 1 and len(w.pytest_laeufe) == 1 and w.laeufe() == 1
    neu = w.neue_zeilen()
    assert len(neu) == 1 and neu[0].split("|")[0].strip() == KENNUNG
    assert "wackelt" not in neu[0].casefold()
    w.aufgeraeumt()


# --- Beispiel 3 ---------------------------------------------------------------------------------------------
def test_beispiel_3_zweimal_rot_unentschieden_kein_dritter_lauf(welt, capsys):
    """Örtlich zweimal rot: Urteil „unentschieden“, nicht „echter Fehler bewiesen“; kein dritter Versuch,
    keine Quarantäne-Zeile."""
    w = welt(muster="RRRR")
    neustart_bekannt(w.q, capsys)
    assert w.cli() == 2
    text = ausgabe(capsys)
    assert "unentschieden" in text.casefold(), text
    assert not re.search(r"echter Fehler", text, re.I), text
    assert len(w.pytest_laeufe) == 2 and w.laeufe() == 2, "genau zwei Läufe, kein dritter"
    w.unveraendert()
    w.aufgeraeumt()


# --- Beispiel 4 ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("fall", ["beruehrt", "nicht_entscheidbar"])
def test_beispiel_4_s1a_verweigert_vor_teststart(welt, capsys, fall):
    """Änderung berührt den Test oder S1a ist nicht entscheidbar: Verweigerung mit Grund vor dem Teststart,
    nichts eingetragen."""
    if fall == "beruehrt":
        w = welt(aenderung={"tests/test_a.py": "# PR\n" + TEST_STANDARD})
    else:
        # Prozess-Marker in der Testdatei: S1a ist laut W7 fail-closed nicht entscheidbar.
        w = welt(test="import subprocess\n" + TEST_STANDARD)
    neustart_bekannt(w.q, capsys)
    assert w.cli() == 2
    text = ausgabe(capsys)
    assert "vom PR berührt" in text, text
    if fall == "nicht_entscheidbar":
        assert "nicht entscheidbar" in text
    assert w.main_laeufe == [] and w.pytest_laeufe == [] and w.laeufe() == 0
    w.unveraendert()


def test_beispiel_4_main_stand_zwischen_laeufen_geaendert_kein_beleg(welt, capsys, tmp_path):
    """Zwischen den beiden main-Läufen geänderter Stand: kein Rot/Grün-Beleg, kein Eintrag, eine Meldung."""
    w = welt(muster="RG")
    neustart_bekannt(w.q, capsys)

    def drift(nr, ergebnis):
        if nr == 1:
            fremd = tmp_path / "fremd"
            git(tmp_path, "clone", "-b", "main", str(w.ursprung), str(fremd))
            git(fremd, "config", "user.name", "W8 Drift")
            git(fremd, "config", "user.email", "w8@example.invalid")
            schreiben(fremd, "scripts/c.py", "X = 99\n")
            git(fremd, "commit", "-am", "main bewegt sich")
            git(fremd, "push", "origin", "main")
        return None

    w.nach_pytest = drift
    rc = w.cli()
    text = ausgabe(capsys)
    assert rc == 2, text
    assert grund_rest(text), "Meldung ohne Grund"
    assert re.search(r"Stand|Baum|main", grund_rest(text), re.I), text
    assert git(w.ursprung, "rev-parse", "refs/heads/main") != w.main_kopf, "Drift nicht hergestellt"
    assert len(w.pytest_laeufe) <= 2
    w.unveraendert()
    w.aufgeraeumt()


# --- Beispiel 5 ---------------------------------------------------------------------------------------------
PARAM_TEST = (
    "import pytest\n\n\n"
    "@pytest.mark.parametrize('p', ['a', 'b'])\n"
    "def test_x(wechsel, p):\n    assert wechsel == 'G'\n\n\n"
    "def test_x_lang(wechsel):\n    assert wechsel == 'G'\n\n\n"
    "def test_y(wechsel):\n    assert wechsel == 'G'\n\n\n"
    "def test_y_lang(wechsel):\n    assert wechsel == 'G'\n"
)


@pytest.mark.parametrize("kennung", ["tests/test_a.py::test_x[a]", "tests/test_a.py::test_y"])
def test_beispiel_5_genau_eine_ausgepraegung_laeuft(welt, capsys, kennung):
    """Zwei ähnlich benannte Tests und mehrere Ausprägungen: bei genau einer vollständigen Kennung läuft
    nur diese Ausprägung."""
    w = welt(muster="RG", test=PARAM_TEST)
    neustart_bekannt(w.q, capsys)
    assert w.cli(kennung) == 0, ausgabe(capsys)
    assert w.log_zeilen() == [kennung, kennung], w.log_zeilen()
    neu = w.neue_zeilen()
    assert len(neu) == 1 and neu[0].split("|")[0].strip() == kennung
    w.aufgeraeumt()


@pytest.mark.parametrize("fall,kennung,test", [
    ("fehlt", "tests/test_a.py::test_x[c]", PARAM_TEST),
    ("mehrfach", "tests/test_a.py::test_x", PARAM_TEST),
    ("xfail", KENNUNG, "import pytest\n\n\n@pytest.mark.xfail\n" + TEST_STANDARD),
    ("skip", KENNUNG, "import pytest\n\n\ndef test_x(wechsel):\n    pytest.skip('absichtlich')\n"),
], ids=["fehlt", "mehrfach", "xfail", "skip"])
def test_beispiel_5_ohne_exakte_ausgepraegung_kein_wackel_beleg(welt, capsys, fall, kennung, test):
    """Fehlt die exakte Ausprägung oder wird sie nur übersprungen / als „erwartet rot“ bzw.
    „unerwartet grün“ gewertet, entsteht kein Wackel-Beleg."""
    w = welt(muster="RG", test=test)
    neustart_bekannt(w.q, capsys)
    rc = w.cli(kennung)
    text = ausgabe(capsys)
    assert rc == 2, text
    assert "wackelt" not in text.casefold(), text
    w.unveraendert()
    fremd = [z for z in w.log_zeilen() if z.endswith(("test_x_lang", "test_y", "test_y_lang"))]
    assert not fremd, f"fremde Tests liefen mit: {fremd}"
    w.aufgeraeumt()


# --- Beispiel 6 ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("kennungen", [
    (KENNUNG, "tests/test_a.py::test_y"),
    ("tests/test_a.py",),
    ("tests",),
], ids=["zwei_kennungen", "ganze_datei", "ordner"])
def test_beispiel_6_mehrere_kennungen_oder_datei_ohne_teststart(welt, capsys, kennungen):
    """Zwei Test-Kennungen oder eine ganze Datei: Abweisung ohne Teststart."""
    w = welt(muster="RG", test=PARAM_TEST)
    neustart_bekannt(w.q, capsys)
    assert w.cli(*kennungen) == 2
    assert w.main_laeufe == [] and w.pytest_laeufe == [] and w.laeufe() == 0
    assert w.fetches() == []
    w.unveraendert()


# --- Beispiel 7 ---------------------------------------------------------------------------------------------
def test_beispiel_7_laufende_ausgabe_verlaengert_den_lauf(welt, capsys, monkeypatch):
    """Ein Test mit laufender echter Ausgabe über die Lebenszeichen-Grenze hinaus läuft weiter."""
    w = welt(muster="RG", modus="lebendig")
    neustart_bekannt(w.q, capsys)
    # #5577: Vor dem fertigen Zaehler und Log steht die Uhr trotz Startausgabe.
    # Je Lauf neue Runde: Nur gemessene Testkoerper-Ausgabe darf ihn freigeben.
    uhr = LebenszeichenUhr(
        w.q, monkeypatch, freigabe=w.freigabe,
        begonnen=lambda: bool(w.pytest_laeufe) and len(w.log_zeilen()) >= len(w.pytest_laeufe),
    )
    uhr.neue_runde()
    staende = []

    def je_lauf(nr, ergebnis):
        assert ergebnis[1].count("lebenszeichen") >= 3, ergebnis[1]
        assert w.freigabe.exists(), "Ueberwachung hat > 3 G gemessen"
        staende.append(uhr.stand)
        if nr == 1:
            uhr.neue_runde()
        return ergebnis

    w.nach_pytest = je_lauf
    assert w.cli() == 0, ausgabe(capsys)
    assert w.laeufe() == 2 and len(w.pytest_laeufe) == 2
    assert len(w.neue_zeilen()) == 1
    assert len(staende) == 2 and all(s > uhr.grenze for s in staende), staende
    w.aufgeraeumt()


@pytest.mark.parametrize("fall", ["still", "absturz", "unlesbar", "fetch"])
def test_beispiel_7_kein_lebenszeichen_absturz_unlesbar_fetch_ohne_eintrag(welt, capsys, monkeypatch, fall):
    """Ausbleibende Lebenszeichen, Absturz oder unvollständig lesbares Ergebnis: Ende ohne Eintrag mit
    nachprüfbarem Grund, eigene Kopie aufgeräumt; gescheitertes fetch: „main-Lauf nicht möglich“, Exit 2."""
    w = welt(muster="RG", modus={"still": "still", "absturz": "absturz"}.get(fall, ""))
    neustart_bekannt(w.q, capsys)
    if fall == "still":
        # #5577: Nur der Ueberwachungs-Takt bewegt die Uhr nach fertigem Log;
        # den Zaehler waehrend des Schreibens nie lesen (halb geschriebene Datei).
        LebenszeichenUhr(
            w.q, monkeypatch, freigabe=w.freigabe, stille=True,
            begonnen=lambda: bool(w.pytest_laeufe) and len(w.log_zeilen()) >= len(w.pytest_laeufe),
        )
    if fall == "unlesbar":
        w.nach_pytest = lambda nr, erg: (erg[0], erg[1], "<testsuites><testsuite name=")
    if fall == "fetch":
        git(w.root, "remote", "set-url", "origin", str(w.tmp / "nicht_vorhanden.git"))
    assert w.cli() == 2
    text = ausgabe(capsys)
    rest = grund_rest(text, "main-Lauf nicht möglich")
    assert rest, f"kein nachprüfbarer Grund: {text}"
    if fall == "still":
        # Nachprüfbar heißt: der Grund nennt den Abbruch, nicht nur die Folge „JUnit fehlt“.
        assert re.search(r"Lebenszeichen|ohne Ausgabe|abgebrochen", text, re.I), text
        # #5577: abgebrochen wurde im stillen Testkoerper kurz nach der Grenze, nicht im Start.
        assert w.laeufe() == 1, "Abbruch im stillen Testkörper, nicht im Start"
        assert not w.freigabe.exists(), "noch keine Freigabe: Abbruch kurz nach der Grenze"
    if fall == "unlesbar":
        assert re.search(r"lesbar|Ergebnis|JUnit", rest, re.I), text
    if fall == "fetch":
        assert "main-Lauf nicht möglich" in text and re.search(r"fetch", rest, re.I), text
        assert w.laeufe() == 0
    else:
        assert len(w.pytest_laeufe) == 1, "nach gescheitertem Lauf kein weiterer Versuch"
    w.unveraendert()
    w.aufgeraeumt()


# --- Beispiel 8 ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("lage,rc", [("aktiv", 3), ("abgelaufen", 2)])
def test_beispiel_8_bestehende_zeile_kein_doppel_keine_verlaengerung(welt, capsys, lage, rc):
    """Aktive oder abgelaufene Zeile desselben Tests: Liste unverändert, keine doppelte Zeile, keine
    Fristverlängerung, kein Teststart."""
    bis = "2026-12-06" if lage == "aktiv" else "2026-12-01"
    w = welt(muster="RG", liste=ALT + zeile(bis=bis))
    neustart_bekannt(w.q, capsys)
    assert w.cli() == rc
    w.unveraendert()
    assert (w.root / LISTE).read_bytes().count(KENNUNG.encode()) == 1
    assert w.pytest_laeufe == [] and w.laeufe() == 0


@pytest.mark.parametrize("drift", ["liste", "head"])
def test_beispiel_8_drift_zwischen_pruefung_und_schreiben(welt, capsys, drift):
    """Zwischen Prüfung und Schreiben geänderte Liste bzw. geänderter Stand: der Befehl schreibt nichts."""
    w = welt(muster="RG")
    neustart_bekannt(w.q, capsys)
    fremde = b"tests/test_alt_drei.py::test_alt | fremd | repariert | Team drei | bis 2026-12-07\r\n"

    def nach(nr, ergebnis):
        if nr == 2:
            if drift == "liste":
                with open(w.root / LISTE, "ab") as handle:
                    handle.write(fremde)
            else:
                git(w.root, "commit", "--allow-empty", "-m", "Stand ändert sich")
        return None

    w.nach_pytest = nach
    rc = w.cli()
    text = ausgabe(capsys)
    assert rc == 2, text
    assert grund_rest(text), "Meldung ohne Grund"
    w.unveraendert(w.vorher + fremde if drift == "liste" else None)
    assert (w.root / LISTE).read_bytes().count(KENNUNG.encode()) == 0
    w.aufgeraeumt()


# --- Beispiel 9 ---------------------------------------------------------------------------------------------
def test_beispiel_9_ohne_option_unveraendert_w7_kein_neustart(welt, capsys):
    """Bisheriger Befehl ohne Neustart-Option: unverändert „nicht berührt“ und „auf dem Hauptzweig grün“;
    erstes Rot startet keinen zweiten Lauf."""
    w = welt(muster="RG")
    assert w.cli(neustart=False) == 2
    text = ausgabe(capsys)
    assert "auf main nicht grün" in text, text
    assert len(w.main_laeufe) == 1 and w.laeufe() == 1
    w.unveraendert()
    w.aufgeraeumt()


def test_beispiel_9_ohne_option_gruen_meldet_ergebnis(welt, capsys):
    """Ohne Option und sofort grün: Eintrag wie W7, die Sitzung erhält das Ergebnis für ihre Meldung."""
    w = welt(muster="G")
    assert w.cli(neustart=False) == 0
    text = ausgabe(capsys)
    assert KENNUNG in text and FRIST in text and ZUSTAENDIG in text, text
    assert len(w.main_laeufe) == 1 and w.laeufe() == 1
    assert len(w.neue_zeilen()) == 1
    w.aufgeraeumt()


def test_beispiel_9_ohne_option_beruehrt_verweigert(welt, capsys):
    """Ohne Option prüft der Befehl weiter „nicht berührt“ vor jedem main-Lauf."""
    w = welt(muster="G", aenderung={"tests/test_a.py": "# PR\n" + TEST_STANDARD})
    assert w.cli(neustart=False) == 2
    assert "vom PR berührt" in ausgabe(capsys)
    assert w.main_laeufe == [] and w.laeufe() == 0
    w.unveraendert()


def test_beispiel_9_landen_und_routine_starten_keinen_neustart():
    """Weder Landen noch die Routine starten selbst den Befehl oder einen Neustart."""
    for rel in ("scripts/ticket_sitzung.py", "scripts/worker_wackler.py", "scripts/welle_merge.py"):
        quelle = (ROOT / rel).read_text(encoding="utf-8")
        assert "quarantaene_eintrag" not in quelle, rel
        assert "--neustart" not in quelle, rel
