"""GL-39 N6 (#4343): Rest-Ordner mit fehlender `.git`-Verknüpfung (Fall #4399).

Beispiel-Tests der fünf N6-Abnahme-Beispiele, vom Test-Schreiber vor dem Bau (rot auf dem alten Stand).
Der Bauer ändert diese Datei nicht. Alle externen Effekte laufen über die Fake-Naht aus
tests/test_orca_ticket.py; das Fake bildet Git nicht nach (fängt: Aufruf-Reihenfolge, Meldungstext,
„kein repair/prune“; fängt nicht: die echte `.git`-Pfadform — das deckt Bau-Test 21 am Wegwerf-Repo).
"""

# Rückverfolgung: test_gl39_n6_bsp1_vorschau_meldet_verknuepfung | BAUPLAN_SYS-PCLAST-01_GL-39.md, Beispiele zur Abnahme (Etappe GL39-N6) Nr. 1 | „Verknüpfung fehlt, wird beim Wirklauf hergestellt“
# Rückverfolgung: test_gl39_n6_bsp2_wirklauf_schreibt_nur_git_dann_rest_weg | BAUPLAN_SYS-PCLAST-01_GL-39.md, Beispiele zur Abnahme (Etappe GL39-N6) Nr. 2 | „schreibt es nur die `.git`-Datei des Ordners (ohne `git worktree repair`)“
# Rückverfolgung: test_gl39_n6_bsp3_ohne_wort_nichts | BAUPLAN_SYS-PCLAST-01_GL-39.md, Beispiele zur Abnahme (Etappe GL39-N6) Nr. 3 | „schreibt und löscht es nichts, auch keine `.git`-Datei“
# Rückverfolgung: test_gl39_n6_bsp4_fremde_registrierung_oder_nachpruefung_negativ | BAUPLAN_SYS-PCLAST-01_GL-39.md, Beispiele zur Abnahme (Etappe GL39-N6) Nr. 4 | „bricht es ab, entfernt eine selbst angelegte `.git`-Datei wieder und löscht nichts“
# Rückverfolgung: test_gl39_n6_bsp5_ordner_fehlt_benannter_abbruch | BAUPLAN_SYS-PCLAST-01_GL-39.md, Beispiele zur Abnahme (Etappe GL39-N6) Nr. 5 | „meldet es den benannten Abbruch mit Handgriff-Hinweis statt eines rohen Fehlers und ändert nichts“

from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import orca_ticket as ot
import test_orca_ticket as alt

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Nutzt die Fake-Naht aus tests/test_orca_ticket.py, deren Modul Kindprozesse startet; "
                         "diese Datei selbst startet keine.",
    zustaendig="ticket-4343 / GL39-N6",
)

RM = ("orca", "worktree", "rm")
WORT_VORSCHAU = "Verknüpfung fehlt, wird beim Wirklauf hergestellt"
WORT_OHNE_FREIGABE = "Verknüpfung fehlt; Herstellung und Löschung erst mit Hans' Wort bzw. Scharf-Gate; nichts geändert"
WORT_ORDNER_FEHLT = "Ordner fehlt auf der Platte, Registrierung steht noch (prunable); nichts geändert"


class FakeVerknuepfung(alt.Fake):
    """Registrierter Rest-Ordner ohne `.git`-Datei (Fall #4399): `git status` im Ordner stirbt mit Exit 128,
    `git worktree list` trägt `prunable`, solange `<ordner>/.git` fehlt."""

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.registrierung = tmp_path / "bau" / ".git" / "worktrees" / self.target.name
        self.registrierung.mkdir(parents=True)
        self.gitdir_zeigt_auf(self.target)
        self.toplevel_falsch = False
        self.status_nach_schreiben_kaputt = False
        self.status_cwd = []
        self.toplevel_gelesen_mit_git_datei = False
        self.git_inhalt_bei_rm = None

    def gitdir_zeigt_auf(self, ordner):
        (self.registrierung / "gitdir").write_text(Path(ordner).joinpath(".git").as_posix() + "\n", encoding="utf-8")

    def git(self, *args, cwd=ot.ROOT, erlaubt=(0,)):
        if args[:2] == ("worktree", "list"):
            self.calls.append(("git", *args))
            out = ""
            for p, z in self.ziele:
                prunable = "" if (Path(p) / ".git").exists() else "prunable gitdir file points to non-existent location\0"
                out += f"worktree {p}\0HEAD test\0branch refs/heads/{z}\0{prunable}\0"
            return SimpleNamespace(stdout=out, returncode=0)
        if args[0] == "rev-parse" and "--show-toplevel" in args:
            self.calls.append(("toplevel", str(cwd)))
            if not (Path(cwd) / ".git").exists():
                raise ot.Abbruch("git rev-parse --show-toplevel: Exit 128: fatal: not a git repository")
            self.toplevel_gelesen_mit_git_datei = True
            if self.toplevel_falsch:
                return SimpleNamespace(stdout=str(Path(cwd).parent / "ganz-anderer-ordner") + "\n", returncode=0)
            return SimpleNamespace(stdout=Path(cwd).as_posix() + "\n", returncode=0)
        if args[0] == "config" and "worktree.useRelativePaths" in args:
            self.calls.append(("git", *args))
            return SimpleNamespace(stdout="false\n", returncode=0)
        if args[0] == "status":
            self.status_cwd.append(Path(cwd))
            if not Path(cwd).is_dir():
                self.calls.append(("git", *args))
                raise FileNotFoundError(2, "Das System kann den angegebenen Pfad nicht finden", str(cwd))
            if not (Path(cwd) / ".git").exists():
                self.calls.append(("git", *args))
                raise ot.Abbruch("git status --porcelain: Exit 128: fatal: not a git repository "
                                 "(or any of the parent directories): .git")
            if self.status_nach_schreiben_kaputt:
                self.calls.append(("git", *args))
                raise ot.Abbruch("git status --porcelain: Exit 128: fatal: Nachprüfung kaputt")
        return super().git(*args, cwd=cwd, erlaubt=erlaubt)

    def orca(self, *args):
        if args[:2] == ("worktree", "rm"):
            git_datei = self.target / ".git"
            if git_datei.exists():
                self.git_inhalt_bei_rm = git_datei.read_text(encoding="utf-8")
                git_datei.unlink()   # Nur die vom Test-Bau selbst unter tmp_path angelegte Datei.
        return super().orca(*args)


@pytest.fixture
def welt(tmp_path, monkeypatch):
    return FakeVerknuepfung(tmp_path, monkeypatch)


def _gate(monkeypatch, wert):
    # raising=False: Auf dem alten Stand fehlt die Schnittstelle noch; der Ablauf bleibt testbar.
    monkeypatch.setattr(ot, "kern_raeum_orte_eingebaut", lambda *a, **k: wert, raising=False)


def _rest_ohne_git(welt, monkeypatch, *, gate=True, stellung="an", n=3):
    # Ticket CLOSED, Zweig gelandet (ancestor=0), keine Sitzung, kein Halter, nur ` D`-Einträge, `.git` fehlt.
    welt.state, welt.st = "CLOSED", stellung
    welt.status = "".join(f" D datei{i}.py\n" for i in range(n))
    _gate(monkeypatch, gate)
    assert not (welt.target / ".git").exists()


def _restore_call(c):
    return c[0] == "git" and "restore" in c[:3]


def _angefasst(welt):
    return [e for e in welt.effects if e[:3] == RM or e[:2] == ("git", "restore")]


def _kein_repair_prune(welt):
    return not any(c[0] == "git" and c[1:3] in (("worktree", "repair"), ("worktree", "prune")) for c in welt.calls)


def test_gl39_n6_bsp1_vorschau_meldet_verknuepfung(welt, monkeypatch, capsys):
    # Faengt: `ende --pruefen` bricht heute mit "git status --porcelain: Exit 128: not a git repository" ab, statt
    # "Verknüpfung fehlt, wird beim Wirklauf hergestellt" zu melden; und die Vorschau darf nichts schreiben.
    _rest_ohne_git(welt, monkeypatch)
    rc = ot.main(["ende", "--ticket", "2118", "--pruefen"], naht=welt)
    ausgabe = capsys.readouterr()
    text = ausgabe.out + ausgabe.err
    assert "Exit 128" not in text, text
    assert WORT_VORSCHAU in text, text
    assert rc == 0
    assert welt.effects == [] and welt.target.is_dir() and not (welt.target / ".git").exists()
    assert welt.target not in welt.status_cwd            # kein `git status` im Ordner ohne Verknüpfung
    assert not any(_restore_call(c) or c[:3] == RM for c in welt.calls)
    assert _kein_repair_prune(welt)


def test_gl39_n6_bsp2_wirklauf_schreibt_nur_git_dann_rest_weg(welt, monkeypatch, capsys):
    # Faengt: der Wirklauf mit Hans' Wort bricht heute an der fehlenden `.git`-Datei ab; erwartet: nur die
    # `.git`-Datei wird geschrieben (eine Zeile `gitdir: …`, kein repair/prune), frisch geprüft, dann
    # restore -> rm über den bestehenden Weg.
    _rest_ohne_git(welt, monkeypatch)
    rc = ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja"], naht=welt)
    ausgabe = capsys.readouterr()
    assert rc == 0, ausgabe.out + ausgabe.err
    assert welt.git_inhalt_bei_rm is not None, "keine .git-Datei geschrieben"
    zeilen = welt.git_inhalt_bei_rm.splitlines()
    assert len(zeilen) == 1 and zeilen[0].startswith("gitdir: ")
    ziel = zeilen[0][len("gitdir: "):]
    aufgeloest = (Path(ziel) if Path(ziel).is_absolute() else welt.target / ziel).resolve()
    assert aufgeloest == welt.registrierung.resolve(), zeilen
    assert _kein_repair_prune(welt)
    art = ["toplevel" if c[0] == "toplevel" else "restore" if _restore_call(c) else "rm"
           for c in welt.calls if c[0] == "toplevel" or _restore_call(c) or c[:3] == RM]
    assert art.index("toplevel") < art.index("restore") < art.index("rm"), art
    angefasst = _angefasst(welt)
    assert [e[:2] == ("git", "restore") for e in angefasst] == [True, False] and angefasst[1][:3] == RM
    assert angefasst[0][2:] == ("datei0.py", "datei1.py", "datei2.py")
    assert not welt.target.is_dir() and not welt.branch and not welt.entry
    assert not any(e[:3] == ("gh", "issue", "close") for e in welt.effects)   # Ticket war schon zu


@pytest.mark.parametrize("stellung", ["an", "semi"])
def test_gl39_n6_bsp3_ohne_wort_nichts(welt, monkeypatch, capsys, stellung):
    # Faengt: Herstellung oder Loeschung ohne Hans' Wort bei CLOSED und Scharf-Gate aus; erwartet die Meldung
    # "Verknüpfung fehlt; Herstellung und Löschung erst mit Hans' Wort bzw. Scharf-Gate; nichts geändert".
    _rest_ohne_git(welt, monkeypatch, gate=False, stellung=stellung)
    ot.main(["ende", "--ticket", "2118"], naht=welt)
    ausgabe = capsys.readouterr()
    text = ausgabe.out + ausgabe.err
    assert WORT_OHNE_FREIGABE in text, text
    assert welt.effects == [] and welt.target.is_dir()
    assert not (welt.target / ".git").exists()
    assert not any(_restore_call(c) or c[:3] == RM for c in welt.calls)
    assert _kein_repair_prune(welt)


@pytest.mark.parametrize("fall", ["fremde_registrierung", "toplevel_falsch", "status_kaputt"])
def test_gl39_n6_bsp4_fremde_registrierung_oder_nachpruefung_negativ(welt, monkeypatch, capsys, fall):
    # Faengt: (a) Registrierung zeigt auf einen anderen Ordner -> nichts schreiben, "ungesichert" mit Grund;
    # (b) frische Nachprüfung (rev-parse != Ordner bzw. status != 0) schlägt fehl -> Abbruch, die selbst
    # angelegte `.git`-Datei wird wieder entfernt, kein restore, kein rm. Alt: keine Herstellung, keine Nachprüfung.
    _rest_ohne_git(welt, monkeypatch)
    if fall == "fremde_registrierung":
        welt.gitdir_zeigt_auf(welt.target.parent / "ein-anderer-ordner")
    elif fall == "toplevel_falsch":
        welt.toplevel_falsch = True
    else:
        welt.status_nach_schreiben_kaputt = True
    rc = ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja"], naht=welt)
    ausgabe = capsys.readouterr()
    text = ausgabe.out + ausgabe.err
    assert rc == 1, text
    if fall == "fremde_registrierung":
        assert "ungesichert" in text, text
        assert not welt.toplevel_gelesen_mit_git_datei                  # nie geschrieben, nie nachgeprüft
    else:
        assert welt.toplevel_gelesen_mit_git_datei, "Nachprüfung lief nie auf einer geschriebenen .git-Datei"
    assert not (welt.target / ".git").exists()                          # selbst angelegte Datei wieder weg
    assert welt.target.is_dir() and welt.branch and welt.entry
    assert _angefasst(welt) == [] and not any(_restore_call(c) or c[:3] == RM for c in welt.calls)
    assert _kein_repair_prune(welt)


def test_gl39_n6_bsp5_ordner_fehlt_benannter_abbruch(welt, monkeypatch, capsys):
    # Faengt: fehlt der Ordner auf der Platte (Registrierung steht, prunable), endet `ende` heute in einem rohen
    # OSError aus `git status … cwd=<ordner>`; erwartet: benannter Abbruch mit Handgriff-Hinweis, nichts geändert.
    _rest_ohne_git(welt, monkeypatch)
    welt.target.rmdir()                                                  # nur der leere Test-Ordner unter tmp_path
    roh = None
    try:
        rc = ot.main(["ende", "--ticket", "2118", "--hans-wort", "ja"], naht=welt)
    except OSError as exc:
        rc, roh = None, repr(exc)
    ausgabe = capsys.readouterr()
    text = ausgabe.out + ausgabe.err
    assert roh is None, f"roher Fehler statt benanntem Abbruch: {roh}"
    assert rc == 1, text
    assert WORT_ORDNER_FEHLT in text, text
    assert "--fester-halt loeschung" in text and '--vorbereitet "<Pruefergebnis>"' in text
    assert "Handgriff" in text and "Registrierung selbst prüfen (git worktree list, Ordner ansehen)" in text, text
    assert not welt.target.exists()
    assert _angefasst(welt) == [] and not any(_restore_call(c) or c[:3] == RM for c in welt.calls)
    assert not any(e[:3] == ("gh", "issue", "close") for e in welt.effects)
    assert _kein_repair_prune(welt)
