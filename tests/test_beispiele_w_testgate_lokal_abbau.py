"""Beispiel-Tests der Welle W-TESTGATE-LOKAL-ABBAU-1 (Beispiele 2, 7, 8, 9;
Beispiel 3 fiel mit dem alten Abschluss, W-ABBAU-4A).

Quelle: BAUPLAN_W-TESTGATE-LOKAL-ABBAU-1.md,
Block "Beispiele zur Abnahme". Alle Faelle laufen ueber echte Aufrufe
(subprocess), ohne Attrappen und ohne Netz.

Nicht getestet (echter Abschluss oder Pruefzweig der Warteschlange):
Beispiele 1, 4, 5, 6, 10, 11, 12, 13.

Beispiel 8 entfällt mit W-ABBAU-4C (#898), Hans 2026-11-04: geprüftes Teil gelöscht.
"""
from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path
import pytest  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (git bzw. Python-CLI gegen Fixture-Repos); die Datei wurde in W-ABBAU-4B nur wegen geloeschter Alt-Module angefasst, ein Umbau auf In-Prozess-Laeufe gehoert nicht zu dieser Welle",
    zustaendig="SYS-SCHLANK-01",
)

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
EIGENE_DATEI = "tests/test_beispiele_w_testgate_lokal_abbau.py"


def _run(args: list[str], cwd: Path = ROOT) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, *args], cwd=str(cwd), capture_output=True,
                          text=True, encoding="utf-8", errors="replace",
                          stdin=subprocess.DEVNULL, check=False)


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                          check=False)


def test_beispiel_7_reiner_text_pr_bleibt_pdoc_und_nur_text(tmp_path):
    """Ein reiner Text-PR (nur .md) wird lokal weiter als PDOC erkannt und in CI
    weiter als "nur Text" uebersprungen (`ci_nur_docs.py` gibt nur_docs=true)."""
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    (repo / "docs").mkdir()
    # Die Ausnahme-Liste des Repos (Lesequelle von zwischen_delta_pdoc) mitnehmen.
    liste = (SCRIPTS / "code_eingang_docs.json").read_text(encoding="utf-8")
    (repo / "scripts" / "code_eingang_docs.json").write_text(liste, encoding="utf-8")
    (repo / "docs" / "a.md").write_text("alt\n", encoding="utf-8")
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.org")
    _git(repo, "config", "user.name", "t")
    _git(repo, "add", "-A")
    assert _git(repo, "commit", "-q", "-m", "basis").returncode == 0
    basis = _git(repo, "rev-parse", "HEAD").stdout.strip()
    (repo / "docs" / "a.md").write_text("neu\n", encoding="utf-8")
    (repo / "docs" / "b.md").write_text("zusaetzlich\n", encoding="utf-8")
    _git(repo, "add", "-A")
    assert _git(repo, "commit", "-q", "-m", "nur text").returncode == 0
    kopf = _git(repo, "rev-parse", "HEAD").stdout.strip()

    # CI: ci_nur_docs.py unveraendert
    ci = _run([str(SCRIPTS / "ci_nur_docs.py"), "--pr-basis", basis, "--kopf", kopf,
               "--repo", str(repo)])
    assert ci.returncode == 0, (ci.stdout, ci.stderr)
    assert ci.stdout.strip() == "nur_docs=true", (ci.stdout, ci.stderr)

    # lokal: das PDOC-Praedikat der Landeregel (testgate.zwischen_delta_pdoc)
    code = textwrap.dedent(f"""
        import sys
        sys.path.insert(0, {str(SCRIPTS)!r})
        import testgate
        from pathlib import Path
        repo = Path({str(repo)!r})
        print(sorted(testgate.zwischen_delta_pdoc(repo, {basis!r}, {kopf!r}, k_root=repo)))
    """)
    lokal = _run(["-c", code])
    assert lokal.returncode == 0, (lokal.stdout, lokal.stderr)
    assert "docs/a.md" in lokal.stdout and "docs/b.md" in lokal.stdout


def test_beispiel_9_keine_testgate_reste_ausser_archiv_hinweisen():
    """`git grep -n "testgate_baseline\\|testgate_ausserdienst\\|testgate_parallelstart\\|
    testgate_last_observer" -- scripts .github tests` findet nichts mehr ausser
    Archiv-Hinweisen.

    Ausnahme (benannt): Treffer, deren Zeile das Wort "archiv" traegt (Archiv-Hinweis,
    z. B. "ins Archiv verschoben"), zaehlen nicht. Diese Testdatei schliesst sich selbst
    von der Suche aus, weil sie die Suchbegriffe nennt."""
    res = _git(ROOT, "grep", "-n",
               r"testgate_baseline\|testgate_ausserdienst\|testgate_parallelstart"
               r"\|testgate_last_observer",
               "--", "scripts", ".github", "tests", f":(exclude){EIGENE_DATEI}")
    assert res.returncode in (0, 1), (res.returncode, res.stderr)
    treffer = [z for z in res.stdout.splitlines() if z.strip()
               and "archiv" not in z.lower()]
    assert not treffer, "Reste:\n" + "\n".join(treffer)
