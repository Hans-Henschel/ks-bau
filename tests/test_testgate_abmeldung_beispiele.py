"""W-TESTGATE-ABMELDUNG-1 — Beispiele 4, 5, 6 und 10 lokal nachgestellt.

Echte Git-Baeume in tmp_path; `ci_testliste_vergleich.main([...])` laeuft im Prozess
gegen selbst geschriebene Test-Listen (Form von `pytest --collect-only -q`).
Dazu: der alte Schreiber `testgate.py ausserdienst` lehnt laut ab und schreibt nichts.
Testbau nach regeln/bei-skript-und-pruefer-bau/regel_testbau_harte_regeln_h1_h7_2026-11-15_ticket-1978.md H1–H6.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="die Beispiele lesen Commit-Trailer aus einem echten Git-Wegwerf-Repo; git log/diff-tree sind Pruefgegenstand",
    zustaendig="SYS-TESTGATE-01",
)

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import ci_testliste_vergleich as ctv  # noqa: E402
import testgate  # noqa: E402

# H6: Wert 120 s · Quelle: GIT_ZEITGRENZE_S in tests/test_schlank_w2_landung.py ·
# Folge: ein haengender Git-Aufruf endet rot statt nie.
GIT_ZEITGRENZE_S = 120
CO = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
X_IDS = ["tests/test_x.py::test_eins", "tests/test_x.py::TestK::test_zwei[p]"]
B_IDS = ["tests/test_b.py::test_bleibt", "tests/test_b.py::test_geht"]


def _git(repo: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                         encoding="utf-8", stdin=subprocess.DEVNULL, timeout=GIT_ZEITGRENZE_S,
                         check=True)
    return out.stdout.strip()


def _commit(repo: Path, nachricht: str) -> str:
    msg = repo.parent / "msg.txt"
    msg.write_text(nachricht, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-F", str(msg))
    return _git(repo, "rev-parse", "HEAD")


def _liste(pfad: Path, ids) -> str:
    pfad.write_text("\n".join(ids) + f"\n\n{len(ids)} tests collected in 0.10s\n",
                    encoding="utf-8")
    return str(pfad)


def _vergleich(repo: Path, basis: str, kopf: str, basis_ids, kopf_ids, capsys):
    t = repo.parent
    code = ctv.main(["--repo", str(repo), "--basis", basis, "--kopf", kopf,
                     "--basis-liste", _liste(t / "basis.txt", basis_ids),
                     "--kopf-liste", _liste(t / "kopf.txt", kopf_ids)])
    out = capsys.readouterr()
    return code, out.out, out.err


@pytest.fixture
def repo(tmp_path: Path) -> tuple[Path, str]:
    r = tmp_path / "r"
    (r / "tests").mkdir(parents=True)
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "t@example.invalid")
    _git(r, "config", "user.name", "t")
    (r / "tests" / "test_x.py").write_text("# x\n", encoding="utf-8")
    (r / "tests" / "test_b.py").write_text("# b\n", encoding="utf-8")
    (r / "docs").mkdir()
    (r / "docs" / "n.md").write_text("n\n", encoding="utf-8")
    return r, _commit(r, "basis\n")


def test_beispiel_4_ganze_datei_geloescht_mit_zeile_ist_gruen(repo, capsys):
    r, basis = repo
    (r / "tests" / "test_x.py").unlink()
    kopf = _commit(r, f"Bau\n\nTest-entfernt: tests/test_x.py | Gegenstand entfaellt\n{CO}\n")
    code, out, _err = _vergleich(r, basis, kopf, X_IDS + B_IDS, B_IDS, capsys)
    assert code == 0, out
    assert "abgemeldet: tests.test_x::test_eins" in out
    assert "abgemeldet: tests.test_x.TestK::test_zwei[p]" in out


def test_beispiel_5_ohne_zeile_rot_mit_kopierzeilen(repo, capsys):
    r, basis = repo
    (r / "tests" / "test_x.py").unlink()
    kopf = _commit(r, f"Bau\n\n{CO}\n")
    code, out, _err = _vergleich(r, basis, kopf, X_IDS + B_IDS, B_IDS, capsys)
    assert code == 1
    for node in X_IDS:
        assert f"Test verschwunden ohne Abmeldung: {ctv.junit_id(node)} ({node})" in out
        assert f"Test-entfernt: {node} | <Grund>" in out


def test_beispiel_6_zeile_in_commit_der_datei_nicht_aendert_ist_rot(repo, capsys):
    r, basis = repo
    (r / "tests" / "test_x.py").unlink()
    _commit(r, "loeschen\n")
    (r / "docs" / "n.md").write_text("n2\n", encoding="utf-8")
    kopf = _commit(r, f"Doku\n\nTest-entfernt: tests/test_x.py | Gegenstand entfaellt\n{CO}\n")
    code, out, _err = _vergleich(r, basis, kopf, X_IDS + B_IDS, B_IDS, capsys)
    assert code == 1
    assert "Commit aendert Datei nicht (tests/test_x.py)" in out


def test_beispiel_10_zwei_sets_loeschen_am_selben_tag_ohne_konflikt(repo, capsys):
    r, basis = repo
    # Set A loescht tests/test_x.py, Set B einen Test aus tests/test_b.py — beide ab demselben Abzweig.
    _git(r, "switch", "-q", "-c", "ticket-9001")
    (r / "tests" / "test_x.py").unlink()
    kopf_a = _commit(r, f"A\n\nTest-entfernt: tests/test_x.py | Gegenstand entfaellt\n{CO}\n")
    _git(r, "switch", "-q", "-c", "ticket-9002", basis)
    (r / "tests" / "test_b.py").write_text("# b ohne test_geht\n", encoding="utf-8")
    kopf_b = _commit(r, f"B\n\nTest-entfernt: tests/test_b.py::test_geht | ersetzt\n{CO}\n")
    alle = X_IDS + B_IDS
    _git(r, "switch", "-q", "main")
    _git(r, "merge", "-q", "--ff-only", kopf_a)
    main_a = _git(r, "rev-parse", "HEAD")
    # B landet nach A: der Merge hat keinen Konflikt (es gibt keine Abmelde-Datei).
    _git(r, "merge", "-q", "--no-ff", "-m", "B landet", kopf_b)
    assert not list(r.glob("*.json"))
    # Je PR gruen; B gegen den neuen Abzweig (main nach A).
    code, out, _err = _vergleich(r, basis, kopf_a, alle, B_IDS, capsys)
    assert code == 0, out
    code, out, _err = _vergleich(r, _git(r, "merge-base", main_a, kopf_b), kopf_b, alle,
                                 [i for i in alle if not i.endswith("test_geht")], capsys)
    assert code == 0, out
    # Beide zusammen ab dem alten Stand: beide Zeilen werden gelesen.
    code, out, _err = _vergleich(r, basis, _git(r, "rev-parse", "HEAD"), alle,
                                 ["tests/test_b.py::test_bleibt"], capsys)
    assert code == 0, out
    assert "fehlend 3" in out


def test_ausserdienst_lehnt_laut_ab_und_schreibt_nichts(tmp_path, monkeypatch, capsys):
    # Die Wache auf den Vorschlags-Aufruf der frueheren Sperrtafel entfiel mit W-ABBAU-4D (#1004);
    # "schreibt nichts" belegt der leere tmp_path unten.
    monkeypatch.chdir(tmp_path)
    rc = testgate.main(["ausserdienst", "tests.test_x::t", "--grund", "x", "--welle-id", "W",
                        "--beleg-commit", "HEAD", "--set-id", "ticket-9001",
                        "--worktree", str(tmp_path), "--main-root", str(tmp_path)])
    assert rc == 1
    err = capsys.readouterr().err
    assert "Test-entfernt:" in err and "nichts geschrieben" in err
    assert list(tmp_path.iterdir()) == []
    assert not hasattr(testgate, "run_ausserdienst")
