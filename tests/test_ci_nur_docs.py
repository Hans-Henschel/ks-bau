"""E3b.4b — scripts/ci_nur_docs.py: Docs-Erkennung im Job `ks-tests` (T1–T8 der Karte).

Git-Zustaende in tmp_path per echtem `git init` (regeln/bei-skript-und-pruefer-bau/regel_testbau_harte_regeln_h1_h7_2026-11-15_ticket-1978.md H1–H6),
keine Zeit-/PID-Asserts. T8 prueft nur die FORM des Workflows, nicht GitHubs
Verhalten (das belegen Abnahme 3 und 5 im Probe-PR).
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (subprocess/git bzw. Import einer solchen Testdatei); geprueft wird das Verhalten ueber diese Prozessgrenze. Marke nachgetragen, weil W-ABBAU-10 (#1008) die Datei nur fuer Pfad-Namen anfasst; Leichter-Machen ist nicht Teil dieses Tickets",
    zustaendig="SYS-SCHLANK-01 #1008",
)

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import ci_nur_docs  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

WORKFLOW = ROOT / ".github" / "workflows" / "ks-tests-pc.yml"
TESTS_LAUFEN = "!(steps.docs.outcome == 'success' && steps.docs.outputs.nur_docs == 'true')"
# H6: Zeitgrenze je Git-Aufruf. Wert 120 s · Quelle: GIT_ZEITGRENZE_S in
# tests/test_schlank_w2_landung.py · Folge: ein haengender Git-Aufruf endet rot.
GIT_ZEITGRENZE_S = 120


def _git(repo: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                         encoding="utf-8", stdin=subprocess.DEVNULL, timeout=GIT_ZEITGRENZE_S,
                         check=True)
    return out.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "r"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "t@example.invalid")
    _git(r, "config", "user.name", "t")
    _git(r, "config", "core.autocrlf", "false")
    (r / "scripts").mkdir()
    shutil.copy(ROOT / "scripts" / "code_eingang_docs.json", r / "scripts" / "code_eingang_docs.json")
    (r / "docs").mkdir()
    (r / "docs" / "x.md").write_text("eins\n", encoding="utf-8")
    _git(r, "add", "-A")
    _git(r, "commit", "-q", "-m", "basis")
    return r


def _aendern(repo: Path, dateien: dict[str, str]) -> str:
    for rel, inhalt in dateien.items():
        pfad = repo / rel
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_text(inhalt, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "pr")
    return _git(repo, "rev-parse", "HEAD")


def _lauf(repo: Path, capsys, basis: str = "HEAD~1", kopf: str = "HEAD"):
    code = ci_nur_docs.main(["--repo", str(repo), "--pr-basis", basis, "--kopf", kopf])
    out = capsys.readouterr()
    return code, out.out.splitlines(), out.err


def test_t1_nur_docs_ist_true(repo, capsys):
    _aendern(repo, {"docs/x.md": "zwei\n"})
    code, zeilen, err = _lauf(repo, capsys)
    assert code == 0 and zeilen == ["nur_docs=true"]
    assert "docs/x.md" in err


def test_t1b_abzweigpunkt_statt_spitze(repo, capsys):
    # main laeuft nach dem Abzweig weiter (Code); der PR aendert nur Text -> true.
    abzweig = _git(repo, "rev-parse", "HEAD")
    _git(repo, "checkout", "-q", "-b", "pr")
    kopf = _aendern(repo, {"docs/x.md": "zwei\n"})
    _git(repo, "checkout", "-q", "main")
    main_neu = _aendern(repo, {"scripts/a.py": "x = 1\n"})
    code, zeilen, _err = _lauf(repo, capsys, basis=main_neu, kopf=kopf)
    assert code == 0 and zeilen == ["nur_docs=true"]
    assert abzweig != main_neu


def test_t2_mit_skript_ist_false(repo, capsys):
    _aendern(repo, {"docs/x.md": "zwei\n", "scripts/a.py": "x = 1\n"})
    code, zeilen, err = _lauf(repo, capsys)
    assert code == 0 and zeilen == ["nur_docs=false"]
    assert "nicht nur Text" in err


def test_t3_code_eingang_docs_ist_false(repo, capsys):
    _aendern(repo, {"regeln/vorlage_kontra_angriff.md": "neu\n"})
    code, zeilen, err = _lauf(repo, capsys)
    assert code == 0 and zeilen == ["nur_docs=false"]
    assert "kein PDOC" in err


def test_t4_testcode_ist_false(repo, capsys):
    _aendern(repo, {"tests/test_x.py": "def test_a():\n    pass\n"})
    code, zeilen, _err = _lauf(repo, capsys)
    assert code == 0 and zeilen == ["nur_docs=false"]


def test_t5_vorhaben_plan_ist_false(repo, capsys):
    _aendern(repo, {_REL_VORHABEN + "/RENOVATION_PLAN.md": "plan\n"})
    code, zeilen, _err = _lauf(repo, capsys)
    assert code == 0 and zeilen == ["nur_docs=false"]


@pytest.mark.parametrize("art", ["fehlt", "kaputt"])
def test_t6_ausnahme_liste_unlesbar_ist_false(repo, capsys, art):
    liste = repo / "scripts" / "code_eingang_docs.json"
    if art == "fehlt":
        liste.unlink()
    else:
        liste.write_text("{kein json", encoding="utf-8")
    # Die kaputte Liste liegt schon auf dem Abzweigpunkt; der PR aendert nur Text.
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "liste kaputt")
    _aendern(repo, {"docs/x.md": "zwei\n"})
    code, zeilen, err = _lauf(repo, capsys)
    assert code == 0 and zeilen == ["nur_docs=false"]
    assert "CODE_EINGANG_DOCS" in err


def test_t6b_leeres_delta_ist_false(repo, capsys):
    code, zeilen, _err = _lauf(repo, capsys, basis="HEAD", kopf="HEAD")
    assert code == 0 and zeilen == ["nur_docs=false"]


def test_t6c_loeschen_ist_false(repo, capsys):
    (repo / "docs" / "x.md").unlink()
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "weg")
    code, zeilen, _err = _lauf(repo, capsys)
    assert code == 0 and zeilen == ["nur_docs=false"]


def test_t7_unbekannter_commit_exit_1_ohne_zeile(repo, capsys):
    code, zeilen, err = _lauf(repo, capsys, basis="0123456789abcdef0123456789abcdef01234567")
    assert code == 1 and zeilen == []
    assert "Commit unbekannt" in err


def test_t7b_skript_als_prozess(repo):
    # Ganzer Prozess (wie im Workflow): unbekannter Commit -> Exit != 0, keine Zeile.
    out = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "scripts" / "ci_nur_docs.py"),
                          "--repo", str(repo), "--pr-basis", "deadbeef", "--kopf", "HEAD"],
                         capture_output=True, text=True, encoding="utf-8",
                         stdin=subprocess.DEVNULL, timeout=GIT_ZEITGRENZE_S)
    assert out.returncode != 0 and "nur_docs=" not in out.stdout


def _jobs():
    daten = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return daten, daten["jobs"]


