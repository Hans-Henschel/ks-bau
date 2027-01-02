"""Bleibende Helfer von scripts/testgate.py (CLI-Abweisung, PDOC-Praedikat, Delta-Leser).

Die Tests des frueheren lokalen Testlaufs sind mit W-TESTGATE-LOKAL-ABBAU-1 entfallen,
die des Publish-Kerns (Profilwahl, P0..P3, Kandidat) mit W-ABBAU-4C."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

for ROOT in Path(__file__).resolve().parents:
    if (ROOT / "scripts" / "testgate.py").is_file():
        break
else:
    raise RuntimeError("could not locate repository root containing scripts/testgate.py")
TARGET_ROOT = ROOT / "scripts"
sys.path.insert(0, str(TARGET_ROOT))
import testgate  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="PDOC-Praedikat und Delta-Leser gegen ein echtes Git-Repo (git als Kindprozess, auch mktree mit rohen Bytes); eine Attrappe pruefte das UTF-8-Verhalten von git nicht",
    zustaendig="SYS-SCHLANK-01",
)


def test_cli_requires_a_known_verb() -> None:
    # Kein Verb / unbekanntes Verb bleibt ein harter argparse-Abbruch.
    with pytest.raises(SystemExit):
        testgate.main([])
    with pytest.raises(SystemExit):
        testgate.main(["frobnicate"])


def test_legacy_product_entrypoints_absent() -> None:
    import welle_merge
    # Der dritte Prüfling (der alte Abschluss) ist mit W-ABBAU-4A ganz entfallen.
    for module, names in (
        (welle_merge, ("_testgate_oid_guard", "_consume_testgate_pin", "_testgate_bypass_notice")),
        (testgate, ("PIN_FILENAME", "_fortschreiben_und_pinnen", "_resolve_common_dir",
                    "BASELINE_FILENAME", "create_baseline", "run_pruefe", "run_flaky_nachlauf",
                    "_bind_runtime", "_run_bau_suite", "_listenwaechter",
                    "klassifiziere_vor_z")),
    ):
        for name in names:
            assert not hasattr(module, name), (module.__name__, name)


def _t3_git(root, *args):
    result = subprocess.run(
        ["git", "-C", str(root), "-c", "user.name=Notice Fixture",
         "-c", "user.email=notice@example.invalid", *args],
        capture_output=True, text=True, check=True)
    return result.stdout.strip()


E2_PLAN = ('# RENOVATION_PLAN\n<!-- reno:tickets -->\n'
           '| Initiative | Was (in einfach) | Detail | D | Z | Zustand | Stand | Blockiert durch |\n'
           '|---|---|---|---|---|---|---|---|\n'
           '| **SYS-PROBE-01** | Zweck | - | D2 | Z-PLAN | offen | 1 von 3 | - |\n'
           '<!-- /reno:tickets -->\n')


@pytest.fixture
def pdoc_repo(tmp_path):
    """main mit einer docs/-Datei; Welle-Zweig ausgecheckt; a_root detached auf m0."""
    repo = tmp_path / "pdoc-repo"
    (repo / "docs").mkdir(parents=True)
    _t3_git(repo, "init", "--initial-branch=main")
    (repo / "docs" / "seed.md").write_text("seed\n", encoding="utf-8")
    plan_seed = repo / testgate.RENOVATION_PLAN_REL
    plan_seed.parent.mkdir(parents=True, exist_ok=True)
    plan_seed.write_text(E2_PLAN, encoding="utf-8")
    liste = repo / testgate.CODE_EINGANG_DOCS_DATEI
    liste.parent.mkdir(parents=True, exist_ok=True)
    liste.write_bytes((ROOT / testgate.CODE_EINGANG_DOCS_DATEI).read_bytes())
    _t3_git(repo, "add", ".")
    _t3_git(repo, "commit", "-m", "fixture main")
    m0 = _t3_git(repo, "rev-parse", "HEAD")
    _t3_git(repo, "checkout", "-b", "welle")
    a_root = tmp_path / "a"
    _t3_git(repo, "worktree", "add", "--detach", str(a_root), m0)
    return repo, m0, a_root


@pytest.mark.parametrize("paths,expected", [
    ({"docs/x.md", "regeln/y.md"}, True),
    ({"docs/x.md", "plan/z.md"}, False),         # E5e: plan/ ist keine Push-Area mehr
    (set(), False),                              # leeres Delta -> nie PDOC
    ({"docs/x.md", "scripts/y.py"}, False),      # Code dabei
    ({"docs/x.svg"}, False),                     # Nicht-.md
    ({"docs/../scripts/x.md"}, False),           # T-4: Traversal getarnt als .md
    ({"/etc/passwd.md"}, False),                 # T-4: absolut
    ({"C:/win.md"}, False),                      # T-4: Drive-Prefix
    ({"docs//x.md"}, False),                     # T-4: Leersegment
    ({"AGENTS.md"}, False),                       # ausserhalb Push-Area (docs/regeln)
])
def test_pdoc_t4_is_doc_only_delta_predicate(paths, expected):
    """T-4 + Praedikat-Zaun: nur reine .md in docs/·regeln/ ohne Traversal/absolut.
    B2-Nachbesserung: `root` ist jetzt Pflicht — hier der echte Repo-Root, weil der
    einzige True-Fall (paths0) tatsaechlich bis zur CODE_EINGANG_DOCS-Liste durchlaeuft."""
    assert testgate._is_doc_only_delta(paths, root=ROOT) is expected


def _baum_mit_nicht_utf8_namen(repo, m0, tmp_path):
    """Wurzelbaum = M0-Baum plus ein Eintrag, dessen Name-Bytes `description` + 0xE9
    kein gueltiges UTF-8 sind; gebaut mit rohen Bytes ueber `git mktree -z`."""
    datei = tmp_path / "nicht_utf8_inhalt.md"
    datei.write_text("# Papier\n", encoding="utf-8")
    blob = _t3_git(repo, "hash-object", "-w", str(datei))
    m0_baum = _t3_git(repo, "rev-parse", m0 + "^{tree}")
    roh = subprocess.run(["git", "-C", str(repo), "ls-tree", "-z", m0_baum],
                         capture_output=True, check=True).stdout
    eintrag = b"100644 blob " + blob.encode("ascii") + b"\tdescription\xe9\0"
    baum = subprocess.run(["git", "-C", str(repo), "mktree", "-z"], input=roh + eintrag,
                          capture_output=True, check=True).stdout.decode("ascii").strip()
    return m0_baum, baum


def test_git_diff_entries_nicht_utf8_name_wirft_testgate_error(pdoc_repo, tmp_path):
    repo, m0, _a_root = pdoc_repo
    m0_baum, k_baum = _baum_mit_nicht_utf8_namen(repo, m0, tmp_path)
    with pytest.raises(testgate.TestgateError, match="kein gueltiges UTF-8"):
        testgate._git_diff_entries(repo, m0_baum, k_baum)
