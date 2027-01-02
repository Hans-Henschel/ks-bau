"""B'5.5 V1/V2: gemeinsame Welt und Helfer der vier Testdateien, selbst ohne Tests.

Faengt: Sicherung aller Seiten vor Schliessen/Raeumen und Abbrueche ohne Verlust.
Faengt nicht: echtes Orca, GitHub-Zweigschutz, parallele Laeufe oder echte Fern-Rechner.
H6-Abweichung: geerbter KWelt-Git-Helfer ohne Stoppuhr; nur file-Protokoll,
DEVNULL und gesperrte interaktive Git-Umgebung aus conftest. Keine neue Zeitgrenze.
V2-Abweichung: jede Welt braucht unabhaengige Worktree-Registrierungen fuer Fehler-Injektion.
"""
import os
import stat

import pytest
from scripts import orca_ticket as ot
from test_orca_ticket_4467_beispiele import NR, ZWEIG, _git
from test_orca_ticket_ruhen import handgriffe_abfangen
from test_orca_ticket_verworfen_ks_bau_beispiele import VWelt, lauf


class KindWelt(VWelt):
    """Wie das echte Orca: der Papier-Eintrag ist ein Kind des Code-Eintrags, in beiden Richtungen."""

    def marke(self, nr):
        """Wie die echte Naht: die Marke `laeuft` ist danach vom Ticket ab."""
        self.labels.discard("laeuft")
        return super().marke(nr)

    def orca(self, *args):
        daten = super().orca(*args)
        if args[:2] == ("worktree", "list"):
            offen = {e["repoId"]: e for e in daten["worktrees"] if not e["isMainWorktree"]}
            papier, code = offen.get("repo-id"), offen.get("repo-code")
            if papier and code:
                papier["parentWorktreeId"] = code["id"]
                code["childWorktreeIds"] = [papier["id"], *code["childWorktreeIds"]]
        return daten


@pytest.fixture
def bauen(tmp_path, monkeypatch):
    handgriffe_abfangen(monkeypatch)
    # Ohne eigene Orte entschiede ein echter Ordner der Testnummer auf diesem Rechner ueber das Ergebnis.
    (tmp_path / "system-ort").mkdir()                            # der Code verlangt ein Verzeichnis
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path / "system-ort"))
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(tmp_path / "ticket-worktrees"))
    return lambda projekt=False: KindWelt(tmp_path / "w", monkeypatch, projekt=projekt)


def marken(w):
    return ot._verworfen_marken(w.kommentare, NR)


def steht(w, out, *, offen=True, vermerk=False):
    for _, haupt, pfad, _, flag in w.seiten().values():
        assert pfad.is_dir(), out
        assert _git(haupt, "branch", "--list", ZWEIG), out
        assert getattr(w, flag), out
    if offen:
        assert w.state == "OPEN", out
    if not vermerk:
        assert not marken(w), out
    assert not w.rm_pfade(), out


def fertig(w, rc, out):
    assert rc == 0, out
    assert (w.state, w.grund) == ("CLOSED", "NOT_PLANNED"), out
    for remote, haupt, pfad, kopf, flag in w.seiten().values():
        assert _git(remote, "rev-parse", ZWEIG) == kopf, out
        assert not pfad.exists() and not getattr(w, flag), out
        assert not _git(haupt, "branch", "--list", ZWEIG), out
    assert len(marken(w)) == 1, out


def inj_git(w, monkeypatch, fn):
    original = w.git
    def git(*args, **kw):
        fn(args, kw)
        return original(*args, **kw)
    monkeypatch.setattr(w, "git", git)


def vorbereiten(w, capsys, monkeypatch):
    original = w.orca
    def orca(*a):
        if a[:3] == ("worktree", "rm", "--worktree"):
            raise ot.Abbruch("vor erstem rm")
        return original(*a)
    monkeypatch.setattr(w, "orca", orca)
    rc, out = lauf(w, capsys)
    assert rc == 1 and marken(w), out
    monkeypatch.setattr(w, "orca", original)
    w.state = "CLOSED"


def _beschreibbar(funktion, pfad, _):
    os.chmod(pfad, stat.S_IWRITE)
    funktion(pfad)
