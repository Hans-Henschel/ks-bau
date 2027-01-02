# -*- coding: utf-8 -*-
"""Tests fuer das Blatt-Modul scripts/bilanz_belege.py (SYS-ABSCHLUSS-DIRIGENT-01 D3).

Die Dirigenten-Tests des alten Abschlusses sind mit ihm entfallen (W-ABBAU-4A).
Kein Netz, kein echtes git — `bilanz_belege._git` wird gepatcht.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import bilanz_belege as bb             # noqa: E402


# --- Hilfen -----------------------------------------------------------------

class _FakeProc:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


# ===========================================================================
# (2) git-Belege „None nie 0" (bilanz_belege) — vier Faelle A/B/C/D
# ===========================================================================

def test_belege_delta_und_commits_erhoben(monkeypatch):
    def fake_git(args, cwd=None):
        if "diff" in args:
            return _FakeProc(0, "12\t3\tx.py\n5\t0\ty.md\n")
        if "rev-list" in args:
            return _FakeProc(0, "4\n")
        return _FakeProc(1, "")
    monkeypatch.setattr(bb, "_git", fake_git)
    assert bb.zeilen_delta("a", "b", "/wt") == (17, 3)
    assert bb.commit_anzahl("a", "b", "/wt") == 4


def test_belege_none_bei_git_fehler_nie_null(monkeypatch):
    monkeypatch.setattr(bb, "_git", lambda a, cwd=None: _FakeProc(128, "", "boom"))
    assert bb.zeilen_delta("a", "b", "/wt") is None    # NICHT (0, 0)
    assert bb.commit_anzahl("a", "b", "/wt") is None    # NICHT 0


def test_belege_nur_binaer_ist_unzaehlbar_nie_null(monkeypatch):
    monkeypatch.setattr(bb, "_git",
                        lambda a, cwd=None: _FakeProc(0, "-\t-\tfoo.png\n-\t-\tbar.jpg\n"))
    assert bb.zeilen_delta("a", "b", "/wt") is None    # NICHT (0, 0)


def test_belege_gemischt_binaer_ueberspringt(monkeypatch):
    monkeypatch.setattr(bb, "_git",
                        lambda a, cwd=None: _FakeProc(0, "-\t-\tbild.png\n8\t2\tx.py\n"))
    assert bb.zeilen_delta("a", "b", "/wt") == (8, 2)


def test_belege_leerer_diff_ist_echtes_null(monkeypatch):
    def fake_git(args, cwd=None):
        if "diff" in args:
            return _FakeProc(0, "")
        if "rev-list" in args:
            return _FakeProc(0, "0\n")
        return _FakeProc(1, "")
    monkeypatch.setattr(bb, "_git", fake_git)
    assert bb.zeilen_delta("a", "b", "/wt") == (0, 0)
    assert bb.commit_anzahl("a", "b", "/wt") == 0


def test_commit_anzahl_none_bei_unparsbar(monkeypatch):
    monkeypatch.setattr(bb, "_git", lambda a, cwd=None: _FakeProc(0, "nonsense\n"))
    assert bb.commit_anzahl("a", "b", "/wt") is None
