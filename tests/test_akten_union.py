"""Lokaler Abnahmeweg für die Befund-Akten und ihre Merge-Regel (seit #2304 ohne `merge=union`).

Früher (W-SCHLANK-W6-AKTEN-UNION) fügte `merge=union` beim Rebase beide Seiten still zusammen und
brachte am 16.11. einen gelöschten Block zurück. Jetzt hat keine der fünf Akten mehr die Sonderregel;
der Rebase meldet Löschen gegen Ändern als sichtbaren Konflikt. Läuft mit echtem Git und der
unveränderten Repo-.gitattributes. Der Dateiname bleibt (Importe in anderen Tests).
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_BEFUNDE = _ort_wurzeln.REL_BEFUNDE

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 1 prueft das Merge-Verhalten der Befund-Akten (ohne merge=union in .gitattributes) beim echten Rebase; das gibt es nur in einem echten git im Wegwerf-Repo, eine Attrappe wuerde genau diese Git-Grenze nicht belegen",
    zustaendig="SYS-LANDEAKTE-01",
)

ROOT = Path(__file__).resolve().parents[1]
AKTE = _REL_BEFUNDE + "/MEMO_Pruefer-Ausfaelle.md"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    # Keine geerbten Git-Verzeichnis-/Index-Umlenkungen, persönlichen Hooks,
    # Signaturen oder rerere-Lösungen in der Wegwerf-Welt verwenden.
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT="0", GIT_EDITOR="true")
    return subprocess.run(
        ["git", "-c", "core.hooksPath=" + os.devnull,
         "-c", "commit.gpgSign=false", "-c", "rerere.enabled=false",
         *args], cwd=repo, env=env, stdin=subprocess.DEVNULL,
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )


def _ok(repo: Path, *args: str) -> str:
    result = _git(repo, *args)
    assert result.returncode == 0, (args, result.stdout, result.stderr)
    return result.stdout.strip()


def test_merge_attribute_keine_befund_akte_hat_union():
    """Keine der fünf Befund-Akten und nicht die Trägheits-Diagnose hat eine Merge-Sonderregel."""
    akten = (
        AKTE,
        _REL_BEFUNDE + "/MEMO_Bau-Fehlerbilder.md",
        _REL_BEFUNDE + "/MEMO_Graph-Betriebsbefunde.md",
        _REL_BEFUNDE + "/MEMO_Ticketweg-Befunde.md",
        _REL_BEFUNDE + "/MEMO_Fremdrepo-Befunde.md",
        _REL_BEFUNDE + "/MEMO_Traegheits-Diagnose.md",
    )
    ausgabe = _ok(ROOT, "check-attr", "merge", "--", *akten)
    erhalten = {}
    for zeile in ausgabe.splitlines():
        pfad, attribut, wert = zeile.rsplit(": ", 2)
        assert attribut == "merge", zeile
        erhalten[pfad] = wert
    assert erhalten == {pfad: "unspecified" for pfad in akten}


def test_beispiel_1_rebase_gleicher_stelle_endet_mit_sichtbarem_konflikt(tmp_path):
    """Zwei Anhänge an derselben Stelle: ohne union ein Konflikt, nichts wird still zusammengefügt."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _ok(repo, "init", "--initial-branch=main")
    _ok(repo, "config", "user.name", "Akten-Test")
    _ok(repo, "config", "user.email", "akten-test@example.invalid")
    # Bytegetreue echte Datei: insbesondere KEINE union-Zeilen ergänzen.
    shutil.copyfile(ROOT / ".gitattributes", repo / ".gitattributes")
    akte = repo / AKTE
    akte.parent.mkdir(parents=True)
    basis = (
        "# Prüfer-Ausfälle\n\n## Reihe\n\n"
        "| Datum | Set | Modell | Bild | Ausfallgrund/Beleg |\n"
        "|---|---|---|---|---|\n"
        "| 2026-10-29 | ticket-9001 | Test | A | Basiseintrag |\n"
    )
    zeile_a = "| 2026-10-30 | ticket-9002 | Test | A | Eintrag Zweig A |\n"
    zeile_b = "| 2026-10-30 | ticket-9003 | Test | B | Eintrag Zweig B |\n"
    akte.write_text(basis, encoding="utf-8")
    _ok(repo, "add", ".gitattributes", AKTE)
    _ok(repo, "commit", "-m", "Basis mit echter Attributdatei")
    _ok(repo, "switch", "-c", "eintrag-a")
    akte.write_text(basis + zeile_a, encoding="utf-8")
    _ok(repo, "add", AKTE)
    _ok(repo, "commit", "-m", "Eintrag A")
    _ok(repo, "switch", "main")
    _ok(repo, "switch", "-c", "eintrag-b")
    akte.write_text(basis + zeile_b, encoding="utf-8")
    _ok(repo, "add", AKTE)
    _ok(repo, "commit", "-m", "Eintrag B")
    # A steht für den inzwischen auf main gelandeten anderen Eintrag.
    _ok(repo, "switch", "main")
    _ok(repo, "merge", "--ff-only", "eintrag-a")
    _ok(repo, "switch", "eintrag-b")
    result = _git(repo, "rebase", "main")
    assert result.returncode != 0, (result.stdout, result.stderr)
    assert AKTE in _ok(repo, "ls-files", "--unmerged")
    assert any(z.startswith("<<<<<<<") for z in akte.read_text(encoding="utf-8").splitlines())
