"""SYS-PCLAST-01 W4 — echter Git-Kettentest fuer `ci_testweg.waehle` (Burst-Zaehlwert).

Eigene Datei fuer echte Git-Ketten und frische Python-Importprozesse (`schwer`,
die Schwer-Pruefung arbeitet je Datei); die uebrigen Faelle bleiben leicht.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import ci_testweg as ctw
from start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="echte Zwei-Eltern-Merges brauchen Git; Paket-/Skript-Imports brauchen frische Python-Prozesse ohne pytest-sys.path (Mocks verdecken den Importfehler)",
    zustaendig="SYS-PCLAST-01 #1438",
)


@pytest.mark.parametrize("modul", ["ci_testweg", "ks_burst"])
def test_paket_import_ohne_scripts_suchpfad(modul):
    """V1: Nur ein frischer Prozess belegt den Import ohne pytest-Pfadkorrektur."""
    import subprocess

    code = (
        "import sys; from pathlib import Path; "
        "assert Path('scripts').resolve() not in "
        "[Path(p).resolve() for p in sys.path]; "
        f"from scripts import {modul}"
    )
    # PYTHONPATH leer | isolierter Paket-Vertrag | kein geerbter scripts/-Suchpfad.
    # 60 s | H6 Testdeckel fuer lokalen Python-Start | Haenger wird rot, kein Netz.
    p = subprocess.run([sys.executable, "-c", code], cwd=ROOT, check=False,
                       env=dict(os.environ, PYTHONPATH=""), stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=60, **verborgen_kwargs())
    assert p.returncode == 0, p.stdout + p.stderr


@pytest.mark.parametrize("args", [
    ["scripts/ci_testweg.py", "--help"],
    ["scripts/ks_burst.py", "--help"],
    ["-m", "scripts.schlank_messung", "--help"],
])
def test_skript_und_paket_einstiege(args):
    """V1: Huelle separat vom Paket-Import pruefen, --help bleibt offline."""
    import subprocess

    # 60 s | H6 Testdeckel fuer lokalen Python-Start | Haenger wird rot, kein Netz.
    p = subprocess.run([sys.executable, *args], cwd=ROOT, check=False,
                       env=dict(os.environ, PYTHONPATH=""), stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=60, **verborgen_kwargs())
    assert p.returncode == 0, p.stdout + p.stderr
    assert "usage:" in p.stdout


# W4b (Ticket 1438): burst folgt der Lastregel; die burst-Tests laufen daher je Last-Zweig neu parametrisiert (neue IDs).
@pytest.mark.parametrize("last,erster_weg", [(20, "lokal"), (80, "github")])
def test_burst_echte_git_kette_zaehlt_merge_struktur(tmp_path, last, erster_weg):
    """P3a-Form: main + neu erzeugte Zwei-Eltern-Merges; PR-Kopf zweiter Elternteil."""
    import subprocess

    def git(*args, input=None):
        # 60 s | H6 Testdeckel fuer lokales Git | Haenger wird rot, kein Netz.
        return subprocess.run(["git", *args], cwd=tmp_path, input=input,
                              stdin=subprocess.DEVNULL if input is None else None,
                              capture_output=True, text=True, check=True, timeout=60,
                              **verborgen_kwargs()).stdout.strip()

    git("init")
    git("config", "user.name", "Burst Test")
    git("config", "user.email", "burst@example.invalid")
    tree = git("mktree", input="")
    base = git("commit-tree", tree, "-m", "main")
    git("update-ref", "refs/remotes/origin/main", base)
    head = base
    for n, titel in enumerate(["Merge of #2508", "Merge of PR 2541", "Unbekannter Betreff"], 1):
        pr = git("commit-tree", tree, "-p", base, "-m", f"PR {n}")
        head = git("commit-tree", tree, "-p", head, "-p", pr, "-m", titel)
        git("update-ref", "HEAD", head)
        def runner(args, **kwargs):
            return subprocess.run(args, cwd=tmp_path, timeout=60, check=False,
                                  **kwargs, **verborgen_kwargs())
        w = ctw.waehle("burst", "", "", None, sperre="frei",
                       last_zustand="gelesen", last_prozent=last,
                       zweig="mergify/merge-queue/8e0e33f7ab", git=runner)
        assert w["weg"] == (erster_weg if n == 1 else "github")
        assert f"Zaehlwert {n}" in w["grund"]
        assert bool(w["warnung"]) == (n == 3)
