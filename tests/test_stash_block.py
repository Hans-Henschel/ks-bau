"""W-Disz-StashGuard-1 - Tests fuer den Erkennungs-Kern checks/git_stash.py.

Import-Weg (Codex-Auflage 1, explizit festgelegt): `scripts/hooks/` und
`scripts/hooks/checks/` haben KEIN __init__.py fuer `scripts`/`scripts.hooks`
(implizite Namespace-Pakete, Python 3), `checks/__init__.py` existiert (regulaeres
Paket). tests/conftest.py setzt den Repo-Root bereits in sys.path -> der Import
`from scripts.hooks.checks.git_stash import uses_git_stash` funktioniert direkt,
identisch zu jedem anderen `import scripts.x.y`-Pfad in dieser Suite.
"""
import builtins
import errno
import hashlib
import io
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts.hooks.checks.git_stash import evaluate, uses_git_stash
from scripts.start_hilfe import verborgen_kwargs
from tests._warten import warte_bis

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echte Git-Zustaende und echter Haken sichern die Verlustpruefung ab.",
    zustaendig="Ticket #6035",
)


def _git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True,
        stdin=subprocess.DEVNULL, timeout=30,
    ).stdout.decode("utf-8", "replace")


def _hook(command, cwd, tool="Bash", script=None):
    if script is None:
        script = Path(__file__).resolve().parents[1] / "scripts/hooks/stash_block.py"
    return subprocess.run(
        [sys.executable, str(script)], check=False, input=json.dumps({
            "tool_name": tool, "tool_input": {"command": command}, "cwd": str(cwd),
        }).encode(), capture_output=True, timeout=60,
    )


def test_verwerfen_echter_haken_rot_und_gruen(tmp_path):
    # Verify RED: bisher lief reset --hard trotz ungesicherter Datei durch.
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.name", "test")
    _git(repo, "config", "user.email", "test@example.invalid")
    (repo / "f").write_text("eins\n")
    _git(repo, "add", "f")
    _git(repo, "commit", "-qm", "eins")
    start = time.perf_counter()
    green = _hook("git reset --hard", repo)
    green_ms = 1000 * (time.perf_counter() - start)
    assert green.returncode == 0, green.stderr
    (repo / "f").write_text("zwei\n")
    start = time.perf_counter()
    red = _hook("git reset --hard", repo)
    print(f"Haken gesamt: sauber {green_ms:.2f} ms; Verlust {1000 * (time.perf_counter() - start):.2f} ms")
    assert red.returncode == 2, (red.stdout, red.stderr)
    reason = json.loads(red.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
    # V7: Windows-Textausgabe uebersetzt LF zu CRLF; Inhalt bleibt exakt gleich.
    assert reason == red.stderr.decode().replace("\r\n", "\n")
    assert "1" in reason and str(repo) in reason
    assert "_runtime/" in reason and "git checkout -- <datei>" in reason
    assert "git stash" not in reason
    assert (repo / "f").read_text() == "zwei\n"

# Pflicht-Block-Faelle (Bauplan EBENE B, Codex-Auflage 5/6/2/9).
BLOCK_CASES = [
    "git stash",
    "git stash push -m x",
    "git -C /pfad/zu/repo stash pop",
    "git --git-dir=/pfad/.git stash pop",
    "sudo -u root git stash",
    "env -u FOO git stash",
    'bash -lc "git stash"',
    'pwsh -Command "git stash pop"',
    "git stash export",
    "git stash import",
    # weitere Schreib-Subcommands (Vollstaendigkeits-Abdeckung Bauplan Zeile 64).
    "git stash save 'wip'",
    "git stash apply",
    "git stash drop",
    "git stash clear",
    "git stash branch tmp",
    "git stash create",
    "git stash store <sha>",
    "git stash export --to-ref refs/x",
    "git stash export --print",
    # Wrapper/Interpreter/eval-Varianten ueber das Pflicht-Set hinaus.
    'sh -c "git stash pop"',
    'zsh -xc "git stash"',
    'eval "git stash pop"',
    'Invoke-Expression "git stash"',
    'iex "git stash pop"',
    "$(git stash pop)",
    "echo start; git stash",
    "true && git stash pop",
    "git.exe stash",
    "nice -n 5 git stash",
    "timeout 5 git stash pop",
]

# Pflicht-Pass-Faelle (duerfen NICHT blockiert werden).
PASS_CASES = [
    "# Kommentar: git stash ist praktisch",
    'echo "denk an git stash irgendwann"',
    "echo stash",
    "grep stash README.md",
    'git commit -m "git stash"',
    "git config alias.x stash",
    "git log --grep=stash",
    "git show refs/stash",
    "git log refs/stash",
    "git -C stash status",
    "git stash list",
    "git stash --help",
    "git stash -h",
    "git stash show",
    "git --help stash",
    "ls -la",
    "git status",
    "git log --oneline",
    "git diff HEAD~1",
    # dokumentierte Guardrail-Grenzen (Modul-Docstring git_stash.py, Auflage 2/7) -
    # bewusst NICHT abgedeckt, hier als Beleg der Grenze festgehalten statt still
    # offen zu lassen.
    "git -c alias.x=stash x",  # Alias-Aufloesung nicht unterstuetzt
    "xargs -I {} git stash",   # xargs hat kein WRAPPER_OPT_ARITY-Eintrag
]


# --- Codex-Gegencheck 2. Runde (2026-07-19, gegen Commit 4a51f05a) -----------------
# 5 real gefundene Umgehungs-Luecken, je mit Block- + Pass-Testfall geschlossen.
# Fund-Nummern spiegeln den Codex-Bericht + den Modul-Docstring in git_stash.py.

# Fund 1: Zeilenumbruch war kein Befehls-Trenner (shlex-Whitespace verschluckte "\n").
BLOCK_CASES_FUND1_MEHRZEILIG = [
    "echo ok\ngit stash",
    "git status\ngit stash pop",
    "echo a\necho b\ngit stash",
]
PASS_CASES_FUND1_MEHRZEILIG = [
    "echo ok\ngit status",
    'echo "zeile1\nzeile2"',  # Zeilenumbruch INNERHALB einer Quote bleibt Teil des Strings
]

# Fund 2: vorangestellte Shell-Umleitung verschluckte das echte Kommandowort.
BLOCK_CASES_FUND2_REDIRECT_VORAN = [
    ">/tmp/out git stash",
    "> /tmp/out git stash pop",
    "<input git stash",
    "2>/tmp/err git stash",
]
PASS_CASES_FUND2_REDIRECT_VORAN = [
    ">/tmp/out echo hello",
    "< input.txt cat",
]

# Fund 3: env -S/--split-string ist ein STARTER fuer ein Sub-Kommando, kein
# harmloser Optionswert.
BLOCK_CASES_FUND3_ENV_SPLIT_STRING = [
    "env -S 'git stash'",
    "env --split-string='git stash pop'",
    "env --split-string 'git stash'",
]
PASS_CASES_FUND3_ENV_SPLIT_STRING = [
    "env -S 'echo hi'",
    "env --split-string='echo hi'",
]

# Fund 4: Interpreterdurchstieg pruefte nur EIN Token nach dem Flag - unquotierte
# Mehrwort-Formen rutschten durch. NUR fuer Windows-Interpreter (cmd/pwsh), die
# real den GESAMTEN Rest als Kommandozeile lesen - "bash -c git stash pop" gehoert
# NICHT hierher (s. Codex-Gegencheck 3. Runde Fund 2 unten: POSIX -c nimmt nur EIN
# Folge-Token, "stash"/"pop" werden real zu $0/$1 und nie ausgefuehrt).
BLOCK_CASES_FUND4_INTERPRETER_UNQUOTIERT = [
    "cmd /c git stash",
    "pwsh -Command git stash",
    "eval git stash",
]
PASS_CASES_FUND4_INTERPRETER_UNQUOTIERT = [
    "cmd /c git status",
    "pwsh -Command git status",
    "eval git status",
]

# Fund 5 (Test-Matrix-Luecken): cmd /c, absoluter Git-Pfad, unquotierte
# Interpreterformen (oben in Fund 4 abgedeckt) + vollstaendige Globaloptions-Matrix.
BLOCK_CASES_FUND5_GLOBALOPTS_MATRIX = [
    "/usr/bin/git stash",                       # absoluter Pfad
    # absoluter Windows-Pfad mit Leerzeichen MUSS in der echten Shell (wie hier)
    # gequotet sein, sonst wuerde bereits die Shell selbst "C:\Program" und
    # "Files\...\git.exe" als zwei getrennte Woerter lesen - kein Parser-Fund.
    '"C:\\Program Files\\Git\\bin\\git.exe" stash',
    "git -c a=b -c c=d stash pop",              # Mehrfach-Optionen (-c wiederholt)
    "git --work-tree=/wt --git-dir=/wt/.git stash pop",  # --work-tree angehaengt
    "git --work-tree /wt stash pop",            # --work-tree separates Wert-Token
    "git --no-pager -p stash",                  # Pager-/Bare-Flag-Mix vor Subcommand
    "git --bare stash pop",                     # --bare-Flag
]
PASS_CASES_FUND5_GLOBALOPTS_MATRIX = [
    "git --namespace=foo stash list",           # --namespace angehaengt + list = pass
    "git --namespace foo stash show",           # --namespace separates Wert-Token + show
    "git -c a=b -c c=d stash list",             # Mehrfach-Optionen + list = pass
]


# --- Codex-Gegencheck 3. Runde (2026-07-19, gegen Commit 4d565f27) -----------------
# Hans-bestaetigte Entscheidung: NUR die 2 echten Fehlalarm-Bugs technisch
# geschlossen (BLOCK/PASS-Faelle unten). Die 5 restlichen Funde sind bewusst NICHT
# geschlossen (Guardrail-Grenzen, wie checks/secret.py sie hat) - dafuer je ein
# EXPLIZIT als "bekannte Grenze" markierter Test, der die aktuelle Realitaet
# festhaelt statt sie stillschweigend offenzulassen. Siehe Modul-Docstring
# git_stash.py fuer die volle Begruendung je Punkt.

# Fund 1 (Fehlalarm-Bug, GESCHLOSSEN): Heredoc-Text-Inhalt darf NIE blockieren.
PASS_CASES_R3_FUND1_HEREDOC_TEXT = [
    "cat <<'EOF'\nBeispiel: git stash ist praktisch\nEOF\necho done",
    "cat <<EOF\ngit stash\nEOF",
    "cat <<'EOF'\nzeile1\ngit stash pop\nzeile3\nEOF",
]
# Ein ECHTER Stash-Aufruf NACH einem abgeschlossenen Heredoc bleibt erkannt.
BLOCK_CASES_R3_FUND1_HEREDOC_DANACH = [
    "cat <<EOF\nsome text\nEOF\ngit stash",
]

# Fund 2 (Fehlalarm-Bug, GESCHLOSSEN): POSIX -c nimmt nur EIN Folge-Token; ein
# zweites, eigenstaendig gequotetes Argument ist $0 und wird NIE ausgefuehrt.
PASS_CASES_R3_FUND2_POSIX_C_NUR_ERSTES_ARG = [
    "bash -c 'exit 17' '; git stash'",
    "sh -c 'echo ok' 'git stash'",
    "bash -c git stash pop",  # unquotiert: real fuehrt bash nur "git" (ohne Args) aus
]
# Quotierte Einzel-Token-Form bleibt unveraendert erkannt (kein Regressionsrisiko).
BLOCK_CASES_R3_FUND2_POSIX_C_QUOTIERT_UNVERAENDERT = [
    'bash -lc "git stash"',
    'sh -c "git stash pop"',
]

# Funde 3-7 (Guardrail-Grenzen, NICHT geschlossen, Hans-bestaetigt): je ein Test,
# der die aktuelle - akzeptierte - Realitaet dokumentiert. KEIN offener Bug.

def test_r3_fund3_redirect_direkt_im_git_aufruf_bekannte_grenze():
    # "git >/dev/null stash" - Redirect INNERHALB der Git-Argumentliste wird von
    # _git_stash_verdict() nicht erkannt, ">" wird faelschlich als (unbekanntes)
    # Subcommand gelesen -> durchgelassen, obwohl "stash" real ausgefuehrt wuerde.
    assert uses_git_stash("git >/dev/null stash") is False


def test_r3_fund4_unvollstaendige_redirect_tokens_bekannte_grenze():
    # "<<<" (Herestring) ist NICHT in REDIRECT_TOKENS - vor dem Kommandowort
    # verwendet bleibt es unerkannt (wie der urspruengliche Fund 2, 2. Runde).
    assert uses_git_stash("<<<'x' git stash") is False


def test_r3_fund5_env_split_string_ohne_gleichheitszeichen_bekannte_grenze():
    # GNU-env-Kurzform "-S<wert>" ohne trennendes "=" wird von
    # _ENV_SPLIT_ATTACHED_RE nicht normalisiert -> keine Rekursion in den Wert.
    assert uses_git_stash("env -S'git stash'") is False


def test_r3_fund6_backslash_zeilenfortsetzung_bekannte_grenze():
    # Echte POSIX-Semantik: "echo <backslash><newline>git stash" ist EINE Zeile
    # ("echo git stash" - reiner Text-Print, keine Ausfuehrung). Dieser Kern kennt
    # keine Escape-Ausnahme fuer den Zeilenumbruch-Operator und blockiert daher
    # BEIDE Zeilen einzeln - bewusst akzeptierter Ueber- statt Unter-Erkennungs-Bias.
    assert uses_git_stash("echo \\\ngit stash") is True


def test_r3_fund7_rekursionstiefe_geerbte_guardrail_grenze():
    # "eval eval eval eval git stash" braucht 4 Rekursionsstufen (eval#1..#4) -
    # bei _depth > 3 wird abgebrochen (identisch zu checks/secret.py). Kein neuer
    # Fund, nur als Beleg festgehalten.
    assert uses_git_stash("eval eval eval eval git stash") is False
    assert uses_git_stash("eval eval eval git stash") is True  # 3 Stufen noch ok


def test_block_cases():
    bad = [c for c in BLOCK_CASES if not uses_git_stash(c)]
    assert not bad, "Nicht blockiert (sollte): %r" % bad


def test_pass_cases():
    bad = [c for c in PASS_CASES if uses_git_stash(c)]
    assert not bad, "Faelschlich blockiert (sollte durchlassen): %r" % bad


def test_fund1_mehrzeilige_befehle():
    bad = [c for c in BLOCK_CASES_FUND1_MEHRZEILIG if not uses_git_stash(c)]
    assert not bad, "Fund 1 nicht geschlossen (sollte blockieren): %r" % bad
    bad = [c for c in PASS_CASES_FUND1_MEHRZEILIG if uses_git_stash(c)]
    assert not bad, "Fund 1 Regression (sollte durchlassen): %r" % bad


def test_fund2_vorangestellte_umleitung():
    bad = [c for c in BLOCK_CASES_FUND2_REDIRECT_VORAN if not uses_git_stash(c)]
    assert not bad, "Fund 2 nicht geschlossen (sollte blockieren): %r" % bad
    bad = [c for c in PASS_CASES_FUND2_REDIRECT_VORAN if uses_git_stash(c)]
    assert not bad, "Fund 2 Regression (sollte durchlassen): %r" % bad


def test_fund3_env_split_string():
    bad = [c for c in BLOCK_CASES_FUND3_ENV_SPLIT_STRING if not uses_git_stash(c)]
    assert not bad, "Fund 3 nicht geschlossen (sollte blockieren): %r" % bad
    bad = [c for c in PASS_CASES_FUND3_ENV_SPLIT_STRING if uses_git_stash(c)]
    assert not bad, "Fund 3 Regression (sollte durchlassen): %r" % bad


def test_fund4_interpreterdurchstieg_unquotiert():
    bad = [c for c in BLOCK_CASES_FUND4_INTERPRETER_UNQUOTIERT if not uses_git_stash(c)]
    assert not bad, "Fund 4 nicht geschlossen (sollte blockieren): %r" % bad
    bad = [c for c in PASS_CASES_FUND4_INTERPRETER_UNQUOTIERT if uses_git_stash(c)]
    assert not bad, "Fund 4 Regression (sollte durchlassen): %r" % bad


def test_fund5_globaloptions_matrix():
    bad = [c for c in BLOCK_CASES_FUND5_GLOBALOPTS_MATRIX if not uses_git_stash(c)]
    assert not bad, "Globaloptions-Matrix-Luecke (sollte blockieren): %r" % bad
    bad = [c for c in PASS_CASES_FUND5_GLOBALOPTS_MATRIX if uses_git_stash(c)]
    assert not bad, "Globaloptions-Matrix-Regression (sollte durchlassen): %r" % bad


def test_r3_fund1_heredoc_text_ist_kein_befehl():
    bad = [c for c in PASS_CASES_R3_FUND1_HEREDOC_TEXT if uses_git_stash(c)]
    assert not bad, "Fehlalarm-Bug 1 nicht geschlossen (Heredoc-Text blockiert faelschlich): %r" % bad
    bad = [c for c in BLOCK_CASES_R3_FUND1_HEREDOC_DANACH if not uses_git_stash(c)]
    assert not bad, "Echter Stash-Aufruf nach Heredoc wird uebersehen: %r" % bad


def test_r3_fund2_posix_c_nimmt_nur_erstes_argument():
    bad = [c for c in PASS_CASES_R3_FUND2_POSIX_C_NUR_ERSTES_ARG if uses_git_stash(c)]
    assert not bad, "Fehlalarm-Bug 2 nicht geschlossen ($0-Argument wird mitgeprueft): %r" % bad
    bad = [c for c in BLOCK_CASES_R3_FUND2_POSIX_C_QUOTIERT_UNVERAENDERT if not uses_git_stash(c)]
    assert not bad, "Regression: quotierte Einzel-Token-Form nicht mehr erkannt: %r" % bad


def test_evaluate_reason_nennt_root_cause():
    blocked, reason = evaluate("git stash")
    assert blocked is True
    assert "geteilt" in reason
    assert "git diff" in reason


def test_evaluate_pass_leere_reason():
    blocked, reason = evaluate("git status")
    assert blocked is False
    assert reason == ""


def test_leerer_befehl_faellt_fail_open():
    assert uses_git_stash("") is False
    assert uses_git_stash("   ") is False


def test_unbalancierte_quotes_fail_open():
    assert uses_git_stash('git stash "unclosed') is False


def test_rekursionstiefe_begrenzt():
    # Kuenstlich tief verschachtelt - darf nicht crashen, liefert False jenseits der
    # Rekursionsgrenze (Guardrail 1:1 zu checks/secret.py).
    assert uses_git_stash("git stash", _depth=10) is False


def _schreib(repo, name, text="zwei\n"):
    path = repo / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _abdruck(repos):
    # Read bytes directly: also cover refs, HEAD, config, index and submodule metadata.
    # Linked worktrees point outside their directory; include their common Git dir.
    result = {}
    for repo in repos:
        data = {}
        pending = [repo]
        visited = set()
        while pending:
            root = pending.pop().resolve()
            if root in visited:
                continue
            visited.add(root)
            # DirEntry reuses directory metadata instead of stat-ing every file.
            with os.scandir(root) as entries:
                for entry in entries:
                    path = Path(entry.path)
                    if entry.is_symlink():
                        data[str(path)] = ("link", os.readlink(path))
                    elif entry.is_dir():
                        pending.append(path)
                    elif entry.is_file():
                        content = path.read_bytes()
                        data[str(path)] = ("file", hashlib.sha256(content).hexdigest())
                        if entry.name == ".git" and content.startswith(b"gitdir: "):
                            pending.append(path.parent / os.fsdecode(content[8:].strip()))
                        elif entry.name == "commondir":
                            pending.append(path.parent / os.fsdecode(content.strip()))
        result[str(repo)] = data
    return result


@pytest.fixture(scope="module")
def verwerfen_repos(tmp_path_factory):
    # V2: alle Vergleichs-Repos nur einmal; kein Verwerf-Befehl wird ausgefuehrt.
    root = tmp_path_factory.mktemp("verwerfen mit platz")
    states = ("sauber", "geaendert", "vorgemerkt", "unversioniert", "ignoriert", "geloescht", "AD", "MD")
    base = root / "vorlage"
    base.mkdir()
    _git(base, "init", "-q", "-b", "main")
    _git(base, "config", "core.autocrlf", "false")
    _git(base, "config", "user.name", "test")
    _git(base, "config", "user.email", "test@example.invalid")
    for name, text in ((".gitignore", "ign/\n"), ("f", "eins\n"), ("g", "eins\n"), ("sub/s", "eins\n")):
        _schreib(base, name, text)
    _git(base, "add", "-A")
    _git(base, "commit", "-qm", "eins")
    _git(base, "checkout", "-qb", "other")
    _schreib(base, "u", "aus other\n")
    _schreib(base, "ign/target", "aus other\n")
    _git(base, "add", "-f", "u", "ign/target")
    _git(base, "commit", "-qm", "other")
    # Gewoehnlicher Zweig-Wechsel, kein verwerfender Git-Aufruf.
    _git(base, "checkout", "-q", "main")
    # Q2/V7: alte checkout/switch-Sollwerte bleiben; der fehlende lokale Name
    # ist jetzt ein wirklich erratbarer einzelner Fern-Zweig, nicht pauschal Risiko.
    _git(base, "config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
    for name in ("absent-ref", "feature"):
        _git(base, "update-ref", f"refs/remotes/origin/{name}", "HEAD")
    repos = {}
    for state in states:
        repo = root / state / "repo"
        shutil.copytree(base, repo)
        wt = root / state / "wt"
        _git(repo, "worktree", "add", "-q", "-b", "wtz", str(wt))
        for folder in (repo, wt):
            if state in ("geaendert", "vorgemerkt", "MD"):
                _schreib(folder, "f")
                _schreib(folder, "sub/s")
            if state in ("vorgemerkt", "MD"):
                _git(folder, "add", "f", "sub/s")
            if state == "unversioniert":
                _schreib(folder, "u")
                _schreib(folder, "neu/n")
            if state == "ignoriert":
                _schreib(folder, "ign/x")
                _schreib(folder, "ign/target")
            if state == "geloescht":
                (folder / "f").unlink()
            if state == "AD":
                _schreib(folder, "a")
                _git(folder, "add", "a")
                (folder / "a").unlink()
            if state == "MD":
                (folder / "f").unlink()
        repos[state] = (repo, wt)
    all_repos = [p for pair in repos.values() for p in pair]
    before = _abdruck(all_repos)
    yield repos
    assert _abdruck(all_repos) == before, "Pruefung hat Repos veraendert"


@pytest.fixture(scope="module")
def git_abfrage_cache():
    return {}


@pytest.fixture
def git_abfragen_einmal(request, monkeypatch, git_abfrage_cache):
    # V2/V4: share REAL read results only for the immutable module repos, not
    # verdicts or parsing. Every distinct query runs real Git at least once.
    # Their byte snapshots still detect writes; mutable local repos, hook,
    # failure, performance and stale-index regression tests stay uncached.
    # Finalized local copies may opt in explicitly, with a byte snapshot.
    from scripts.hooks.checks import git_verwerfen as core
    roots = set()
    for name in ("verwerfen_repos", "audit2_repos", "audit3_repos"):
        if name in request.fixturenames:
            for value in request.getfixturevalue(name).values():
                for repo in value if isinstance(value, tuple) else (value,):
                    roots.add(repo.resolve())
    original = core.git_result

    def read_once(cwd, *args, input_text=None):
        folder = Path(cwd).resolve()
        if folder in roots or any(root in folder.parents for root in roots):
            # HOME/GIT_* etc. bleiben Teil des Schluessels. KS-Test-Umlenkungen
            # liest Git nicht; PATH variiert wegen der Gitleaks-Attrappe je Test.
            # Diese unveraenderlichen Repos haben keine externen Git-Filter:
            # fuer PATH ist daher das wirklich gefundene Git-Programm entscheidend.
            key = (folder, args, input_text, shutil.which("git"), tuple(sorted(
                (name, value) for name, value in os.environ.items()
                if name not in ("PYTEST_CURRENT_TEST", "PATH") and not name.startswith("KS_")
            )))
            if key not in git_abfrage_cache:
                git_abfrage_cache[key] = original(cwd, *args, input_text=input_text)
            return git_abfrage_cache[key]
        return original(cwd, *args, input_text=input_text)

    monkeypatch.setattr(core, "git_result", read_once)
    return lambda folder: roots.add(folder.resolve())


def _vergleich_55():
    # W12-P/R20 faelle(), unveraendertes Soll; nur portable Pfad-Platzhalter.
    cases = []
    def paar(command, state, cwd="repo"):
        cases.extend(((command, state, cwd, True), (command, "sauber", cwd, False)))
    for command in (
        "git reset --hard", "git checkout -f", "git switch -f main",
        "git switch --discard-changes main", "git restore .", "git restore f",
        "git checkout -- .", "git checkout .", "git checkout HEAD -- .",
        "git checkout -- :/", "git reset -q --hard", "git checkout -- sub/",
    ):
        paar(command, "geaendert")
    paar("git clean -fd", "unversioniert")
    paar("git clean -fdq", "unversioniert")
    paar("git clean -fdx", "ignoriert")
    paar("git worktree remove --force {W}", "geaendert")
    paar("git worktree remove -f {W}", "geaendert")
    paar("git worktree remove {W}", "ignoriert")
    paar("git -C {R} checkout -- .", "geaendert", "sauber")
    paar("git -C {R} reset --hard", "geaendert", "sauber")
    paar("git reset --hard other", "unversioniert")
    cases += [
        ("git clean -n", "unversioniert", "repo", False),
        ("git restore --staged f", "vorgemerkt", "repo", False),
        ("git checkout main", "geaendert", "repo", False),
        ("git checkout -- f", "geaendert", "repo", False),
        ("git restore g", "geaendert", "repo", False),
        ("git restore .", "unversioniert", "repo", False),
        ("git restore .", "vorgemerkt", "repo", False),
        ("git restore --source=HEAD f", "geaendert", "repo", True),
        ("git restore --source=HEAD f", "vorgemerkt", "repo", False),
        ("git restore --staged --worktree f", "vorgemerkt", "repo", True),
        ("git checkout HEAD -- f sub/s", "vorgemerkt", "repo", True),
        ("git reset -q --hard $H", "geaendert", "repo", True),
        ("cd $D && git reset --hard", "geaendert", "repo", False),
    ]
    return cases


def _urteile(repos, cases, shell="bash"):
    from scripts.hooks.checks.git_verwerfen import verwerfen_grund
    failures = []
    start = time.perf_counter()
    for command, state, cwd, expected in cases:
        repo, wt = repos[state]
        command = command.replace("{R}", '"' + repo.as_posix() + '"').replace("{W}", '"' + wt.as_posix() + '"')
        folder = repos["sauber"][0] if cwd == "sauber" else repo
        reason = verwerfen_grund(command, str(folder), shell)
        if bool(reason) != expected:
            failures.append((command, state, expected, reason))
    print(f"{len(cases)} Urteile ({shell}): {time.perf_counter() - start:.3f}s")
    assert failures == []


def test_verwerfen_vergleich_55(verwerfen_repos, git_abfragen_einmal):
    cases = _vergleich_55()
    assert len(cases) == 55
    _urteile(verwerfen_repos, cases)


def test_verwerfen_weitere_faelle(verwerfen_repos, tmp_path, git_abfragen_einmal):
    # D1-Liste: die 16 urspruenglichen Befehle in echten passenden Zustaenden.
    cases = [
        ("git checkout -f other", "unversioniert", "repo", True),
        ("git switch -f other", "unversioniert", "repo", True),
        ("git checkout -f other", "ignoriert", "repo", True),
        ("git switch -f other", "ignoriert", "repo", True),
        ("git checkout -f $H", "geaendert", "repo", True),
        ("git switch -f $H", "geaendert", "repo", True),
        ("git reset --hard $H", "unversioniert", "repo", False),
        ("git restore -p .", "geaendert", "repo", False),
        ("git checkout -p .", "geaendert", "repo", False),
        ("git reset --keep other", "geaendert", "repo", False),
        ("git reset --merge other", "geaendert", "repo", False),
        ("git checkout -- $F", "geaendert", "repo", False),
        ("git checkout f", "geaendert", "repo", False),
        ("git checkout HEAD -- f", "geaendert", "repo", False),
        ("git restore sub/../g", "geaendert", "repo", False),
        ("git worktree remove {W}", "geaendert", "repo", False),
        ("git worktree remove {W}", "unversioniert", "repo", False),
        ("git clean -fd -e -n", "unversioniert", "repo", True),
        ("git clean -fde -n", "unversioniert", "repo", True),
        ("git clean -fd --exclude='*'", "unversioniert", "repo", False),
        ("git clean -fd -e u -e neu/", "unversioniert", "repo", False),
        ("git clean -fd -- g", "unversioniert", "repo", False),
        ("git clean -fdi", "unversioniert", "repo", False),
        ("git clean", "unversioniert", "repo", False),
        ("git -c clean.requireForce=false clean", "unversioniert", "repo", False),
        ("git reset --ha", "geaendert", "repo", True),
        ("git switch --discard-ch main", "geaendert", "repo", True),
        ("git -c color.ui=false reset -q --hard", "geaendert", "repo", True),
        ("git restore -SW f", "vorgemerkt", "repo", True),
        ("git checkout HEAD f sub/s", "vorgemerkt", "repo", True),
        ("git checkout f sub/s", "geaendert", "repo", True),
        # V7/Q2: ein alleinstehender Reset auf ein fehlendes Ziel bricht ohne Verlust ab.
        ("git reset --hard absent-ref", "geaendert", "repo", False),
        # S2/V7: Git bricht ohne gueltige Quelle verlustfrei ab; ein Fern-Zweig
        # wird von restore nicht wie von checkout/switch erraten.
        ("git restore --source=absent-ref .", "geaendert", "repo", False),
        ("git checkout -f absent-ref", "geaendert", "repo", True),
        ("git restore --sta f", "vorgemerkt", "repo", False),
        ("git restore --sou=HEAD f", "vorgemerkt", "repo", False),
        ("git restore .", "geloescht", "repo", False),
        ("git reset --hard", "geloescht", "repo", False),
        ("git reset --hard", "AD", "repo", True),
        ("git restore .", "AD", "repo", False),
        ("git reset --hard", "MD", "repo", True),
        ("git restore f", "MD", "repo", False),
        ('echo "git reset --hard"', "geaendert", "repo", False),
        ("cat <<'EOF'\ngit reset --hard\nEOF", "geaendert", "repo", False),
        ("echo x > f; git reset --hard", "sauber", "repo", False),
        ("git add f; git reset --hard", "geaendert", "repo", True),
        ("git --git-dir=.git reset --hard", "geaendert", "repo", False),
        ("git --work-tree=. reset --hard", "geaendert", "repo", False),
        ("git -ccore.worktree=. reset --hard", "geaendert", "repo", False),
        ("git -c alias.z='reset --hard' z", "geaendert", "repo", False),
        ("./do-reset.sh", "geaendert", "repo", False),
        ("GIT_WORK_TREE=. git reset --hard", "geaendert", "repo", False),
        ("export GIT_DIR=.git; git reset --hard", "geaendert", "repo", False),
        ("xargs git reset --hard", "geaendert", "repo", False),
        ("find . -exec git reset --hard ;", "geaendert", "repo", False),
        ("rm -rf .", "geaendert", "repo", False),
    ]
    specs = tmp_path / "paths"
    specs.write_text("f\n", encoding="utf-8")
    cases += [(f'git {verb} --pathspec-from-file="{specs.as_posix()}"', state, "repo", expected)
              for verb in ("checkout", "restore") for state, expected in (("geaendert", True), ("sauber", False))]
    _urteile(verwerfen_repos, cases)


def test_verwerfen_ordner_und_shell(verwerfen_repos, tmp_path, git_abfragen_einmal):
    from scripts.hooks.checks.git_verwerfen import verwerfen_grund
    dirty, wt = verwerfen_repos["geaendert"]
    clean = verwerfen_repos["sauber"][0]
    # Wörtlicher Ordner mit Leerzeichen und Backtick-Escape in PowerShell.
    space = tmp_path / "ordner mit platz"
    space.mkdir()
    commands = [
        "git reset --hard", "git clean -fd", "git checkout -f",
        "git switch -f main", "git switch --discard-changes main", "git restore .",
        "git checkout -- .", f'git worktree remove -f "{wt.as_posix()}"',
    ]
    for shell in ("bash", "powershell"):
        for command in commands:
            repo = verwerfen_repos["unversioniert"][0] if "clean" in command else dirty
            for prefix in (f'cd "{repo.as_posix()}" && ', f'cd "{repo.as_posix()}"; ', f'cd "{repo.as_posix()}"\n'):
                assert verwerfen_grund(prefix + command, str(clean), shell), (shell, prefix, command)
        for command in (
            "cd $D && git reset --hard", 'cd "$(mktemp -d)"; git reset --hard',
            "cd -; git reset --hard", "popd; git reset --hard",
            f'false || cd "{dirty.as_posix()}"; git reset --hard',
            f'echo x | cd "{dirty.as_posix()}"; git reset --hard',
            f'cd "{dirty.as_posix()}" | cat; git reset --hard',
            f'if cd "{dirty.as_posix()}"; then git reset --hard; fi',
        ):
            assert verwerfen_grund(command, str(dirty), shell) is None, (shell, command)
        assert verwerfen_grund("git reset --hard", str(tmp_path), shell) is None
        assert verwerfen_grund(f'git -C "{dirty.as_posix()}" reset --hard', None, shell)
        assert verwerfen_grund(f'git worktree remove -f "{wt.as_posix()}"', None, shell)
    for cd in ("Set-Location", "sl", "Push-Location"):
        assert verwerfen_grund(f'{cd} "{dirty!s}"; git reset --hard', str(clean), "powershell")
    for command in ("@'\ngit reset --hard\n'@", '@"\ngit reset --hard\n"@'):
        assert verwerfen_grund(command, str(dirty), "powershell") is None
    assert verwerfen_grund(f'Set-Location {space.as_posix().replace(" ", "` ")}; git reset --hard', str(dirty), "powershell") is None
    if dirty.drive:
        bash_path = "/" + dirty.drive[0].lower() + dirty.as_posix()[2:]
        assert verwerfen_grund(f'git -C "{bash_path}" reset --hard', str(clean))
    for interpreter in ("pwsh -Command", "powershell -Command", "cmd /c"):
        assert verwerfen_grund(interpreter + " git reset --hard", str(dirty))
        assert verwerfen_grund(interpreter + ' "git reset --hard"', str(dirty))
        assert verwerfen_grund(interpreter + f' git -C "{dirty.as_posix()}" reset --hard', str(clean))
    assert verwerfen_grund('bash -lc "git reset --hard"', str(dirty))
    assert verwerfen_grund("eval " * 6 + "git reset --hard", str(dirty)) is None
    assert verwerfen_grund(f'cd "{dirty.as_posix()}" && echo ok; git reset --hard', str(clean))
    # V7: git braucht selbst einen Git-CWD; relativer Zielbaum aus dem Repo.
    assert verwerfen_grund('git worktree remove -f "../wt"', str(dirty))
    assert verwerfen_grund('git worktree remove -f wt', str(dirty))
    assert verwerfen_grund(f'git worktree remove -f "{dirty.as_posix()}"', str(dirty)) is None


def test_verwerfen_ausfall_laut_und_andere_sperren_bleiben(tmp_path, verwerfen_repos, monkeypatch):
    # V1: zusaetzliche Prozesse sind noetig, um echten Lade-/Lauffehler zu beweisen.
    root = Path(__file__).resolve().parents[1]
    hook = tmp_path / "stash_block.py"
    hook.write_bytes((root / "scripts/hooks/stash_block.py").read_bytes())
    (tmp_path / "deny_policy.json").write_bytes((root / "scripts/hooks/deny_policy.json").read_bytes())
    checks = tmp_path / "checks"
    checks.mkdir()
    for name in ("__init__.py", "git_stash.py", "secret.py", "prozess_ende.py"):
        (checks / name).write_bytes((root / "scripts/hooks/checks" / name).read_bytes())
    for failure in ("raise ImportError('test')", "def verwerfen_grund(*args):\n    raise RuntimeError('test')"):
        (checks / "git_verwerfen.py").write_text(failure)
        for command in ("git reset --hard", "git stash", "git reset --hard; taskkill /IM demo.exe"):
            result = _hook(command, tmp_path, script=hook)
            assert result.returncode == (0 if command == "git reset --hard" else 2), result.stderr
            obj = json.loads(result.stdout)
            if result.returncode == 0:
                assert "Verwerfen-Pruefung ausgefallen" in obj["systemMessage"]
                assert obj["systemMessage"] == obj["hookSpecificOutput"]["additionalContext"]
            else:
                assert obj["hookSpecificOutput"]["permissionDecision"] == "deny"
    (checks / "prozess_ende.py").write_text("raise ImportError('test')")
    result = _hook("git reset --hard", tmp_path, script=hook)
    assert result.returncode == 0
    obj = json.loads(result.stdout)
    assert "Verwerfen-Pruefung ausgefallen" in obj["systemMessage"]
    assert "Prozess-Ende-Pruefung ausgefallen" in obj["systemMessage"]
    from scripts.hooks.checks import git_verwerfen as core
    repo = str(verwerfen_repos["geaendert"][0])
    original = core.git_result
    def status_failure(cwd, *args):
        # S1: sichtbare Nur-Lese-Option steht jetzt vor dem Verb.
        if args[:2] == ("--no-optional-locks", "status"):
            return subprocess.CompletedProcess(args, 1, "", "test")
        return original(cwd, *args)
    monkeypatch.setattr(core, "git_result", status_failure)
    with pytest.raises(RuntimeError):
        core.verwerfen_grund("git reset --hard", repo)
    def cannot_start(*args, **kwargs):
        raise OSError("test")
    monkeypatch.setattr(core, "git_result", cannot_start)
    with pytest.raises(OSError):
        core.verwerfen_grund("git reset --hard", repo)


def test_verwerfen_audit_durchlaesse(verwerfen_repos, tmp_path, monkeypatch, git_abfragen_einmal):
    # Verify RED: angeklebte PS-Umleitung macht aus dem Ziel einen unbekannten Pfad.
    # Naechster Test: ordner_und_shell; dort fehlen Umleitungen und die Audit-Schreibweisen.
    from scripts.hooks.checks.git_verwerfen import verwerfen_grund
    failures = []

    def check(label, command, folder, expected, shell="bash"):
        try:
            actual = bool(verwerfen_grund(command, str(folder), shell))
        except Exception as exc:  # noqa: BLE001 - Each external Git failure must fail the matrix.
            failures.append((label, command, type(exc).__name__))
        else:
            if actual != expected:
                failures.append((label, command, expected, actual))

    for state, expected in (("geaendert", True), ("sauber", False)):
        repo, wt = verwerfen_repos[state]
        clean = verwerfen_repos["sauber"][0]
        for redirect in (">out.txt", ">>out.txt", "<in.txt", "2>$null", "*>out.txt", "2>&1"):
            for verb in ("reset --hard", "checkout -f", "switch -f main", "restore .", "checkout -- .", f'worktree remove -f "{wt.as_posix()}"'):
                check("N1", f"git {verb} {redirect}", repo, expected, "powershell")
        for ending in ("exit 1", "return", "{ echo stop; exit 1; }"):
            for shell in ("bash", "powershell"):
                check("N2", f'cd "{repo.as_posix()}" || {ending}; git reset --hard', clean, expected, shell)
        # The command immediately behind || runs in the old directory.
        check("N2-old", f'cd "{clean.as_posix()}" || git reset --hard', repo, expected)
        monkeypatch.setenv("HOME", str(repo.parent))
        monkeypatch.setenv("USERPROFILE", str(repo.parent))
        for cmd in ("cd ~/repo; git reset --hard", "git -C ~/repo restore .", "git worktree remove -f ~/wt"):
            check("N3", cmd, clean, expected)
        for cmd in ('cd "~/repo"; git reset --hard', 'git -C "~/repo" restore .', 'git worktree remove -f "~/wt"'):
            check("N3-quoted", cmd, clean, False)
        for interpreter in ("pwsh -c", "pwsh -co", "powershell -com", "pwsh -comm", "pwsh -comma", "pwsh -comman", "cmd //c", "cmd //k"):
            check("N5", interpreter + ' "git reset --hard"', repo, expected)
        cmd_path = str(repo).replace("/", "\\")
        check("N5-cmd-path", f'cmd //c \'git -C "{cmd_path}" reset --hard\'', clean, expected)
        check("N5-here", "bash <<< 'git reset --hard'", repo, expected)
        for cmd in ("git switch -f feature", "git fetch && git reset --hard origin/neu"):
            check("N6", cmd, repo, expected)
        for keyword in ("if", "for", "while", "foreach"):
            check("N8", f'{keyword} ($x) {{ echo a }}; cd "{repo.as_posix()}"; git reset --hard', clean, expected, "powershell")
        for prefix in ("GIT_INDEX_FILE=t git status; ", "echo GIT_DIR=x; ", "GIT_CONFIG_NOSYSTEM=1 ", "GIT_TERMINAL_PROMPT=0 ", "export GIT_CONFIG_NOSYSTEM=1; "):
            check("N9", prefix + "git reset --hard", repo, expected)
        for prefix in ("export GIT_DIR=x; ", "declare -x GIT_DIR=x; ", "GIT_DIR=x; ", "GIT_DIR=x "):
            check("N9-opaque", prefix + "git reset --hard", repo, False)
        check("N9-ps-env", "$env:GIT_DIR = 'x'; git reset --hard", repo, False, "powershell")
        check("N10-bash", 'out="$(git reset --hard)"', repo, expected)
        check("N10-ps", "$o = git reset --hard", repo, expected, "powershell")
        for bad in ("git clean -fd -- ../outside", "git restore --pathspec-from-file=absent-list"):
            if expected:
                for cmd in (f"git reset --hard; {bad}", f"{bad}; git reset --hard"):
                    check("N11", cmd, repo, True)
            else:
                # With no established loss, an external failure must stay loud.
                with pytest.raises((OSError, RuntimeError)):
                    verwerfen_grund(bad + "; git reset --hard", str(repo))
        for cd, shell in (("cd --", "bash"), ("cd /d", "powershell"), ("Set-Location -path", "powershell"), ("Set-Location -literalpath", "powershell")):
            check("N12-cd", f'{cd} "{repo.as_posix()}"; git reset --hard', clean, expected, shell)
        check("N12-wt", f'git worktree remove -f -- "{wt.as_posix()}"', repo, expected)
        check("N12-source", "git checkout $SHA .", repo, expected)
        for verb in ("reset --hard other", "checkout -f other", "switch -f other"):
            untracked = verwerfen_repos["unversioniert" if expected else "sauber"][0]
            check("N4-subdir", "git " + verb, untracked / "sub", expected)
        untracked = verwerfen_repos["unversioniert" if expected else "sauber"][0]
        for redirect in ("2>$null", ">out.txt"):
            check("N1-clean", "git clean -fd " + redirect, untracked, expected, "powershell")

    # Q2/V2: gleiche N7/N12-Zustaende einmal aufbauen, dann nur kopieren.
    # Alle bisherigen Urteile bleiben; Sonderzeichen werden in jeder Phase geprueft.
    template = tmp_path / "vorlage"
    template.mkdir()
    _git(template, "init", "-q")
    unborn = tmp_path / "unborn"
    shutil.copytree(template, unborn)
    _git(template, "config", "user.name", "test")
    _git(template, "config", "user.email", "test@example.invalid")
    for name in ("a.py", "b.py", "f"):
        _schreib(template, name, "eins\n")
    _git(template, "add", ".")
    _git(template, "commit", "-qm", "eins")
    clean_template = tmp_path / "clean-template"
    shutil.copytree(template, clean_template)
    for name in ("a.py", "b.py", "f"):
        _schreib(template, name)
    dirty_template = tmp_path / "dirty-template"
    shutil.copytree(template, dirty_template)
    _git(template, "rm", "--cached", "f")
    _git(template, "add", "a.py", "b.py")
    _git(template, "commit", "-qm", "index deletion")
    _git(template, "update-index", "--add", "--cacheinfo", "100644," + _git(template, "rev-parse", "HEAD~1:f").strip() + ",f")
    _git(template, "commit", "-qm", "track f")
    _git(template, "rm", "--cached", "f")
    for suffix in ("[x]", "$x", "{a,b}"):
        for state, source in (("unborn", unborn), ("clean", clean_template),
                              ("dirty", dirty_template), ("index", template)):
            repo = tmp_path / state / suffix
            shutil.copytree(source, repo)
            git_abfragen_einmal(repo)  # Finaler Snapshot; ab hier nur echte Lese-Abfragen.
            before = _abdruck([repo])
            if state == "unborn":
                check("N7-unborn", "git reset --hard", repo, False)
            elif state in ("clean", "dirty"):
                expected = state == "dirty"
                check("N12-cwd", "git reset --hard", repo, expected)
                for verb in ("restore", "checkout --"):
                    check("N12-braces", "git " + verb + " {a,b}.py", repo, expected)
            else:
                for verb in ("reset --hard", "checkout -f", "switch -f"):
                    check("N7-default-head", "git " + verb, repo, True)
            assert _abdruck([repo]) == before
    assert failures == [], failures
    registry = json.loads((Path(__file__).resolve().parents[1] / "scripts/sperren_verzeichnis.json").read_text(encoding="utf-8"))
    entry = next(s for s in registry["sperren"] if s["kennung"] == "uncommittete-arbeit-verwerfen")
    for word in ("Aliase", "rm", "restore --staged"):
        assert word in entry["luecke"], word


def test_verwerfen_viele_ignorierte_dateien(audit2_repos):
    # V7: Auftrag fordert Ergebnis und Messung am echten Einstieg, keine interne Vergleichszahl.
    from scripts.hooks.checks.git_verwerfen import verwerfen_grund
    repo = audit2_repos["gross"]
    start = time.perf_counter()
    assert verwerfen_grund("git switch -f other", str(repo)) is None
    assert verwerfen_grund("git clean -fdx", str(repo))
    print(f"Grosser ignorierter Ordner, zwei Kern-Aufrufe: {time.perf_counter() - start:.3f}s")


@pytest.fixture(scope="module")
def audit2_repos(tmp_path_factory):
    # Ein Aufbau, lokale Kopien ohne neue Prozesse; alle Pruefungen sind lesend.
    root = tmp_path_factory.mktemp("audit2")
    base = root / "vorlage"
    base.mkdir()
    _git(base, "init", "-qb", "main")
    for key, value in (("core.autocrlf", "false"), ("user.name", "test"), ("user.email", "test@example.invalid")):
        _git(base, "config", key, value)
    for name in ("f", "g", "bär.txt"):
        _schreib(base, name, "eins\n")
    _schreib(base, ".gitignore", "ign/\n")
    _git(base, "add", ".")
    _git(base, "commit", "-qm", "basis")
    _git(base, "checkout", "-qb", "other")
    for name in ("u.py", "ign/target", "neu/modul.py", "konflikt/kind", "datei"):
        _schreib(base, name, "ziel\n")
    _git(base, "add", "-f", ".")
    _git(base, "commit", "-qm", "ziel")
    _git(base, "checkout", "-q", "main")
    repos = {}
    for state in ("sauber", "ueber", "daneben", "konflikt", "quellegleich", "indexweg", "umlaut", "rename", "gross", "verlust"):
        repo = root / state
        shutil.copytree(base, repo)
        repos[state] = repo
    for name in ("u.py", "ign/target"):
        _schreib(repos["ueber"], name)
        _schreib(repos["verlust"], name)
    _schreib(repos["verlust"], "f")
    for name in ("ign/x", "neu/notiz.txt"):
        _schreib(repos["daneben"], name)
    (repos["daneben"] / "konflikt").mkdir()  # leer ist kein Verlust
    _schreib(repos["konflikt"], "konflikt")
    _schreib(repos["konflikt"], "datei/kind")
    _schreib(repos["quellegleich"], "f")
    _git(repos["quellegleich"], "add", "f")
    _schreib(repos["quellegleich"], "f", "eins\n")
    _git(repos["indexweg"], "rm", "--cached", "f")
    _schreib(repos["indexweg"], "f")
    _schreib(repos["umlaut"], "bär.txt")
    (repos["rename"] / "f").rename(repos["rename"] / "umbenannt")
    _git(repos["rename"], "add", "-N", "umbenannt")
    # Viele echte Dateien statt eines vorgeschriebenen inneren Algorithmus.
    ignored = repos["gross"] / "ign"
    ignored.mkdir()
    for i in range(5000):
        (ignored / str(i)).write_text("zwei\n", encoding="utf-8")
    before = _abdruck(repos.values())
    yield repos
    assert _abdruck(repos.values()) == before, "Audit2-Pruefung hat Repos veraendert"


def test_verwerfen_audit2_durchlaesse(verwerfen_repos, audit2_repos, tmp_path, monkeypatch, git_abfragen_einmal):
    # Verify RED: unquotierte Einsetzung zerreisst checkout; Glob-Ueberschreiben fehlt.
    # Nachbar: audit_durchlaesse prueft N1-N14, nicht K1-K9 aus Audit 2.
    from scripts.hooks.checks import git_verwerfen as core
    failures = []

    def check(label, command, folder, expected, shell="bash"):
        try:
            actual = bool(core.verwerfen_grund(command, str(folder), shell))
        except Exception as exc:  # noqa: BLE001 - jeder Fall muss ein Urteil liefern
            failures.append((label, command, type(exc).__name__))
        else:
            if actual != expected:
                failures.append((label, command, expected, actual))

    clean = verwerfen_repos["sauber"][0]
    for state, expected in (("geaendert", True), ("sauber", False)):
        repo = verwerfen_repos[state][0]
        for command in (
            "git checkout $(git merge-base HEAD origin/main) -- .",
            "git restore --source=$(git rev-parse HEAD) .",
            "git reset -q $(git rev-parse HEAD) --hard",
            "git checkout `git rev-parse HEAD` -- .",
            "echo $(git restore .)",
        ):
            check("K4-bash", command, repo, expected)
        for command in ("git checkout $(git rev-parse HEAD) -- .", "git checkout (git rev-parse HEAD) -- .", "echo ok; git checkout (git rev-parse HEAD) -- .", "echo $(git restore .)", 'echo "$(git restore .)"'):
            check("K4-PS", command, repo, expected, "powershell")
        for shell in ("bash", "powershell"):
            for command in (
                f'(cd "{clean.as_posix()}" || exit 1); git reset --hard',
                f'cd "{repo.as_posix()}" || exit 1 && git reset --hard',
                f'cd "{repo.as_posix()}" || (echo fail; exit 1); git reset --hard',
                '(export GIT_DIR=x); git reset --hard',
                'export GIT_DIR=x; unset GIT_DIR; git reset --hard',
            ):
                if shell == "powershell" and "export" in command:
                    continue  # Bash-export ist keine PS-Umgebungszuweisung.
                check("K5", command, clean if command.startswith("cd ") else repo, expected, shell)
        for command in (
            '($env:GIT_DIR = "x"); git reset --hard',
            '$env:GIT_DIR = "x"; Remove-Item Env:GIT_DIR; git reset --hard',
        ):
            check("K5-PS-env", command, repo, expected, "powershell")
        for interpreter in ("powershell", "powershell -NoProfile", "powershell -InputFormat Text -NoProfile", "powershell -ExecutionPolicy Bypass -NoProfile"):
            check("K7-PS", interpreter + ' "git reset --hard"', repo, expected)
        check("K7-cmd", f'cmd //c \'cd /d "{repo.as_posix()}" & git reset --hard\'', clean, expected)
        for command in ("cat <<'EOF' | bash\ngit reset --hard\nEOF", "bash <<'EOF'\ngit reset --hard\nEOF", "bash -s -- arg <<'EOF'\ngit reset --hard\nEOF"):
            check("K6-shell", command, repo, expected)
        check("K9-magic", "git checkout HEAD -- . ':!g'", repo, expected)
        check("K2-source", "git restore --source=HEAD .", repo, expected)
        # Nicht vorhandenes cd bleibt absichtlich unbestimmbar (clone kann es vorher anlegen).
        check("Grenze", "cd noch-nicht-vorhanden; git reset --hard", repo, False)
    for state, expected in (("ueber", True), ("sauber", False)):
        repo = audit2_repos[state]
        for command in ("git checkout other -- '*.py'", "git checkout other -- ':(glob)**/*.py'", "git checkout other -- . ':!g'", "git switch -f other"):
            check("K1", command, repo, expected)
    check("K1-Datei-Ordner", "git switch -f other", audit2_repos["konflikt"], True)
    check("K1-Datei-Ordner-Glob", "git checkout other -- ':(glob)**/kind'", audit2_repos["konflikt"], True)
    for state, expected in (("indexweg", True), ("sauber", False)):
        check("K3", "git restore -SW .", audit2_repos[state], expected)
    specs = tmp_path / "pfade"
    specs.write_text('"b\\303\\244r.txt"\n', encoding="utf-8")
    for state, expected in (("umlaut", True), ("sauber", False)):
        check("K9-Umlaut", f'git restore --pathspec-from-file="{specs.as_posix()}"', audit2_repos[state], expected)
    check("K9-Rename-Y", "git restore .", audit2_repos["rename"], True)
    # K8: nativer Windows-Lauf prueft /tmp am echten Temp-Ort, POSIX bleibt /tmp.
    if sys.platform == "win32":
        import tempfile
        monkeypatch.setattr(tempfile, "gettempdir", lambda: str(clean.parent))
        for state, expected in (("geaendert", True), ("sauber", False)):
            repo = verwerfen_repos[state][0]
            relative = repo.relative_to(clean.parent.parent).as_posix()
            monkeypatch.setattr(tempfile, "gettempdir", lambda: str(clean.parent.parent))
            check("K8", f'cd "/tmp/{relative}" && git reset --hard', clean, expected)
        assert tempfile.gettempdir() == str(clean.parent.parent)
    original = core.git_result
    tree_failures = []

    def failed_tree(cwd, *args):
        if args[0] == "ls-tree":
            tree_failures.append(args)
            return subprocess.CompletedProcess(args, 1, "", "test")
        return original(cwd, *args)

    monkeypatch.setattr(core, "git_result", failed_tree)
    # K9: derselbe Befehl hat versionierten Verlust UND benoetigt Ueberschreib-Pruefung.
    check("K9-belegter-Verlust", "git reset --hard other", audit2_repos["verlust"], True)
    assert tree_failures, "Ueberschreib-Abfrage muss tatsaechlich scheitern"
    assert failures == [], failures


def test_verwerfen_audit2_kein_falscher_alarm(verwerfen_repos, audit2_repos, git_abfragen_einmal):
    # Nachbar: weitere_faelle hat keinen ignorierten Geschwisterpfad/Quellgleichheit.
    from scripts.hooks.checks.git_verwerfen import verwerfen_grund
    failures = []
    dirty = verwerfen_repos["geaendert"][0]
    clean = verwerfen_repos["sauber"][0]
    cases = [
        ("K1-Geschwister", "git switch -f other", audit2_repos["daneben"], "bash"),
        ("K1-Ausschluss", "git checkout other -- . ':!ign/target' ':!u.py'", audit2_repos["ueber"], "bash"),
        ("K1-leer-und-Glob", "git checkout other -- ':(glob)**/*.py'", audit2_repos["daneben"], "bash"),
        ("K2-gleich", "git restore --source=HEAD f", audit2_repos["quellegleich"], "bash"),
        ("K2-gleich-glob", "git restore --source=HEAD .", audit2_repos["quellegleich"], "bash"),
        ("K5-subshell", f'(cd "{dirty.as_posix()}" || exit 1); git reset --hard', clean, "bash"),
        ("K5-Resume-Scope", f'cd "{clean.as_posix()}" || (echo fail; exit 1); git reset --hard', dirty, "bash"),
        ("K5-zwei-Merker", "export GIT_DIR=x GIT_INDEX_FILE=y; unset GIT_DIR; git reset --hard", dirty, "bash"),
        ("K6-Text", "bash build.sh && cat > notiz.md <<'EOF'\ngit reset --hard\nEOF", dirty, "bash"),
        ("K6-Text-semikolon", "bash build.sh; cat <<'EOF'\ngit reset --hard\nEOF", dirty, "bash"),
        ("K6-Skript-liest-Datei", "bash build.sh <<'EOF'\ngit reset --hard\nEOF", dirty, "bash"),
        ("K7-pwsh-Datei", 'pwsh -NoProfile "git reset --hard"', dirty, "bash"),
    ]
    for keyword in ("else", "elseif ($ok)", "try", "catch", "finally", "do"):
        cases.append(("K7-bedingt", f'{keyword} {{ cd "{dirty.as_posix()}" }}; git reset --hard', clean, "powershell"))
    for label, command, repo, shell in cases:
        try:
            reason = verwerfen_grund(command, str(repo), shell)
        except Exception as exc:  # noqa: BLE001 - Fehler ist kein sicheres Urteil
            failures.append((label, command, type(exc).__name__))
        else:
            if reason:
                failures.append((label, command, reason))
    assert failures == [], failures


@pytest.fixture(scope="module")
def audit3_repos(tmp_path_factory, audit2_repos):
    root = tmp_path_factory.mktemp("audit3~1")
    base = root / "vorlage"
    shutil.copytree(audit2_repos["sauber"], base)
    _schreib(base, "u", "alt\n")
    _schreib(base, "sub/s", "eins\n")
    _git(base, "add", "u", "sub/s")
    _git(base, "commit", "-qm", "vorher")
    _git(base, "rm", "--cached", "u")
    _git(base, "commit", "-qm", "ohne u")
    _git(base, "branch", "docs")
    (base / "docs").mkdir()
    _git(base, "checkout", "-qb", "ziel")
    for name in ("f", "g", "sub/s"):
        _schreib(base, name, "ziel\n")
    _git(base, "add", "f", "g", "sub/s")
    _git(base, "commit", "-qm", "zielinhalt")
    _git(base, "checkout", "-q", "main")
    repos = {}
    for state in ("sauber", "gleich", "indexverlust", "arbeitsverlust", "untrackedgleich", "untrackedverlust", "grossklein", "grosskleindir", "relativ"):
        repo = root / state
        shutil.copytree(base, repo)
        repos[state] = repo
    for state in ("gleich", "indexverlust", "arbeitsverlust"):
        for name in ("f", "g", "sub/s"):
            _schreib(repos[state], name, "eigen\n" if state == "indexverlust" else "ziel\n")
        _git(repos[state], "add", "f", "g", "sub/s")
        if state != "gleich":
            for name in ("f", "g", "sub/s"):
                _schreib(repos[state], name, "ziel\n" if state == "indexverlust" else "eigen\n")
    _schreib(repos["untrackedverlust"], "u", "eigen\n")
    _schreib(repos["grossklein"], "U.PY", "eigen\n")
    _git(repos["grossklein"], "config", "core.ignorecase", "true")
    _schreib(repos["grosskleindir"], "IGN/TARGET", "eigen\n")
    _git(repos["grosskleindir"], "config", "core.ignorecase", "true")
    _schreib(repos["relativ"], "sub/s", "eigen\n")
    _git(repos["relativ"], "config", "diff.relative", "true")
    parent = root / "submodul"
    shutil.copytree(base, parent)
    _git(parent, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(base), "mod")
    _git(parent, "commit", "-qam", "submodul")
    _schreib(parent / "mod", "f", "eigen\n")
    wt = root / "submodul-wt"
    _git(parent, "worktree", "add", "-qb", "wt3", str(wt))
    _git(wt, "-c", "protocol.file.allow=always", "submodule", "update", "--init", "-q")
    _schreib(wt / "mod", "f", "eigen\n")
    repos.update(submodul=parent, wt=wt)
    before = _abdruck(repos.values())
    yield repos
    assert _abdruck(repos.values()) == before, "Audit3-Pruefung hat Repos veraendert"


def test_verwerfen_gleicher_zielstand_kein_alarm(verwerfen_repos, audit3_repos, git_abfragen_einmal):
    # Verify RED: forced path checkout leaves staged content unchanged.
    # Nearest: audit2_kein_falscher_alarm only compares restore worktree to HEAD.
    from scripts.hooks.checks.git_verwerfen import verwerfen_grund
    commands = ("git reset --hard ziel", "git checkout -f ziel", "git switch -f ziel",
                "git checkout ziel -- .", "git restore --source=ziel .", "git restore -SW --source=ziel .")
    cases = []
    for state in ("gleich", "indexverlust", "arbeitsverlust"):
        for command in commands:
            expected = state != "gleich" and not (state == "indexverlust" and command == "git restore --source=ziel .")
            cases.append((command, audit3_repos[state], expected))
    for command in ('git reset --hard "HEAD~1"', 'git checkout -f "HEAD~1"', 'git switch -f "HEAD~1"', 'git checkout "HEAD~1" -- .', 'git restore --source="HEAD~1" .'):
        cases.append((command, audit3_repos["untrackedgleich"], False))
    for command in ("git checkout -f .", "git checkout -f -- sub/", "git checkout -f -- ."):
        cases.append((command, verwerfen_repos["vorgemerkt"][0], False))
    for command in ("git reset --hard", "git restore .", "git checkout -f", "git switch -f main"):
        cases.append((command, audit3_repos["submodul"], False))
    for command in ("git reset --hard --recurse-submodules", "git restore --recurse-submodules ."):
        cases.append((command, audit3_repos["submodul"], True))
    parent = audit3_repos["submodul"]
    cases.append((f'git worktree remove -f "{audit3_repos["wt"].as_posix()}"', parent, True))
    cases.append(("git checkout docs", audit3_repos["arbeitsverlust"], False))
    failures = []
    for command, repo, expected in cases:
        actual = bool(verwerfen_grund(command, str(repo)))
        if actual != expected:
            failures.append((command, repo.name, expected, actual))
    assert failures == [], failures


def test_verwerfen_audit3_durchlaesse(verwerfen_repos, audit3_repos, monkeypatch, git_abfragen_einmal):
    # Verify RED: quoted HEAD~1 misses untracked loss; PS -ep hides reset.
    # Nearest: audit2_durchlaesse covers K1-K9, not L2-L6 spellings/config.
    from scripts.hooks.checks.git_verwerfen import verwerfen_grund
    dirty = verwerfen_repos["geaendert"][0]
    clean = verwerfen_repos["sauber"][0]
    cases = []
    for flag, value in (("-ep", "Bypass"), ("-ex", "Bypass"), ("-w", "Hidden"), ("-v", "5.1"), ("-wd", "."), ("-config", "Default")):
        for host in ("powershell", "pwsh"):
            cases.append((f'{host} {flag} {value} -Command "git reset --hard"', dirty, "bash"))
    cases += [
        (f'out="$(cd "{dirty.as_posix()}" && git reset --hard)"', clean, "bash"),
        (f'out="$(git -C "{dirty.as_posix()}" reset --hard)"', clean, "bash"),
        ('git reset --hard "HEAD~1"', audit3_repos["untrackedverlust"], "bash"),
        ('git restore --source="HEAD~1" .', audit3_repos["untrackedverlust"], "bash"),
        ('git checkout "HEAD~1" -- .', audit3_repos["untrackedverlust"], "bash"),
        ('git checkout -f docs', audit3_repos["arbeitsverlust"], "bash"),
        ('git reset `\r\n --hard', dirty, "powershell"),
        ('echo "git reset --hard" | bash', dirty, "bash"),
        ("printf 'git reset --hard\\n' | sh", dirty, "bash"),
        ('git restore --source=HEAD .', audit3_repos["relativ"] / "sub", "bash"),
        ('git reset --hard other', audit3_repos["grossklein"], "bash"),
        ('git reset --hard other', audit3_repos["grosskleindir"], "bash"),
    ]
    for unset in (r'Remove-Item Env:\GIT_DIR', '$env:GIT_DIR = $null', '$env:GIT_DIR = ""', "$env:GIT_DIR='' "):
        cases.append(("$env:GIT_DIR='x'; " + unset + "; git reset --hard", dirty, "powershell"))
    for keyword in ("if", "foreach", "while", "switch"):
        cases.append((f'{keyword}($x){{ echo ok }}; cd "{dirty.as_posix()}"; git reset --hard', clean, "powershell"))
    cases.append((f'do {{ $i++ }} while ($i -lt 3); cd "{dirty.as_posix()}"; git reset --hard', clean, "powershell"))
    monkeypatch.setenv("HOME", str(dirty.parent))
    monkeypatch.setenv("USERPROFILE", str(dirty.parent))
    for command in ("git restore ~/repo/f", "git checkout -- ~/repo/sub"):
        cases.append((command, dirty, "bash"))
    tilde_repo = audit3_repos["arbeitsverlust"]
    short_path = tilde_repo.as_posix()
    if tilde_repo.drive:
        short_path = "/" + tilde_repo.drive[0].lower() + short_path[2:]
    cases.append((f'git -C "{short_path}" reset --hard', clean, "bash"))
    failures = []
    for command, folder, shell in cases:
        if not verwerfen_grund(command, str(folder), shell):
            failures.append((command, shell))
    # Existing contract: a conditional cd makes cwd indeterminate, never clean.
    for block in ("for x in $L; do if a; then b; fi; {cd}; done",
                  "if a; then if b; then c; fi; {cd}; fi",
                  "if a; then b; else if c; then d; fi; {cd}; fi"):
        prefix = block.format(cd=f'cd "{clean.as_posix()}"')
        command = prefix + '; git reset --hard'
        if verwerfen_grund(command, str(dirty)):
            failures.append((command, "conditional cwd falsely known"))
        if not verwerfen_grund(prefix + f'; cd "{dirty.as_posix()}"; git reset --hard', str(clean)):
            failures.append((prefix, "known cwd after Bash block missed"))
    for keyword in ("if", "foreach", "while", "switch"):
        command = f'{keyword}($x){{ cd "{clean.as_posix()}" }}; git reset --hard'
        if verwerfen_grund(command, str(dirty), "powershell"):
            failures.append((command, "PS conditional cwd falsely known"))
    assert failures == [], failures


def test_verwerfen_text_ist_kein_befehl(verwerfen_repos, git_abfragen_einmal):
    # Verify RED M1: heredoc punctuation ends $(...) early, escaped text becomes live.
    # Nearest: audit3_durchlaesse covers nested quotes, not heredoc bodies/escaped expansions.
    from scripts.hooks.checks.git_verwerfen import verwerfen_grund
    dirty = verwerfen_repos["geaendert"][0]
    body = '1) Waechter haelt `git reset --hard` an\ndon\'t break "x; git clean -fd; y"\ngit restore .'
    cases = []
    for prefix in ('git commit -m ', 'gh pr create --body ', 'out='):
        text = prefix + '"$(cat <<\'EOF\'\n' + body + '\nEOF\n)"'
        cases += [(text, "bash", False), (text + ' && git restore .', "bash", True),
                  (text + ' && git restore --source=HEAD .', "bash", True)]
    cases.append(("python - <<'E'\n" + body + '\nE', "bash", False))
    for text in (
        r'out=$(gh pr create --body "Sperrt \`git reset --hard\` jetzt")',
        r'out=$(echo "\$(git reset --hard)")',
        r'out=$(echo "$(echo "\`git reset --hard\`")")',
        "cat <<EOF\nout=\\$(git reset --hard)\n\\`git reset --hard\\`\nEOF",
        "out=$(cat <<EOF\n1) don't open quotes\n\\$(git reset --hard)\nEOF\n)",
        'echo "git reset --hard" | bash scripts/filter.sh',
        "bash build.sh <<< 'git reset --hard'",
        "bash build.sh <<'EOF'\ngit reset --hard\nEOF",
    ):
        cases.append((text, "bash", False))
    for text in (
        "cat <<EOF\n$(git reset --hard)\nEOF",
        "out=$(cat <<EOF\n1) don't open quotes\n$(git reset --hard)\nEOF\n)",
        "cat <<EOF\n`git reset --hard`\nEOF",
        "bash -s build.sh <<< 'git reset --hard'",
        "echo 'git reset --hard' | bash -s build.sh",
        "bash -s build.sh <<'EOF'\ngit reset --hard\nEOF",
        "bash -c 'echo `git reset --hard`'",
        "eval 'echo $(git reset --hard)'",
    ):
        cases.append((text, "bash", True))
    cases += [
        ('git commit -m "Doku: ``git reset --hard`` ist gesperrt"', "powershell", False),
        ('git commit -m "Doku: `git reset --hard` ist Text"', "powershell", False),
        ('Write-Output (Join-Path "folder\\" x); git restore --source=HEAD .', "powershell", True),
        ('Write-Output "$(Join-Path "folder\\" x)"; git restore --source=HEAD .', "powershell", True),
    ]
    failures = []
    before = _abdruck([dirty])
    for command, shell, expected in cases:
        actual = bool(verwerfen_grund(command, str(dirty), shell))
        if actual != expected:
            failures.append((command, shell, expected, actual))
    assert _abdruck([dirty]) == before
    assert failures == [], failures


def test_verwerfen_audit4_durchlaesse(verwerfen_repos, audit3_repos, tmp_path, monkeypatch, git_abfragen_einmal):
    # Verify RED M2-M4: overlay, CRLF equality, staged gitlinks and literal cwd.
    # Nearest: gleicher_zielstand_kein_alarm lacks source-absent files and CRLF.
    from scripts.hooks.checks import git_verwerfen as core
    dirty = verwerfen_repos["geaendert"][0]
    clean = verwerfen_repos["sauber"][0]
    cases = []
    for host in ("pwsh", "powershell"):
        for flag in ("-wd", "-WorkingDirectory"):
            cases += [(f'{host} {flag} "{dirty.as_posix()}" -Command "git reset --hard"', clean, "bash", True),
                      (f'{host} {flag} "{clean.as_posix()}" -Command "git reset --hard"', dirty, "bash", False)]
    for name in ("iex", "Invoke-Expression"):
        for flag in ("-Command", "-Comm", "-c"):
            cases.append((f'{name} {flag} "git reset --hard"', dirty, "powershell", True))
    literal_repos = []
    for name in ("[id]", "$literal", "{a,b}"):
        repo = tmp_path / name
        shutil.copytree(audit3_repos["arbeitsverlust"], repo)
        literal_repos.append(repo)
        git_abfragen_einmal(repo)  # Nach dem Kopieren unveraenderlich.
        for shell in ("bash", "powershell"):
            for command in (f'cd \'{repo.as_posix()}\'; git reset --hard',
                            f'git -C \'{repo.as_posix()}\' reset --hard'):
                cases.append((command, clean, shell, True))
    overlay = tmp_path / "overlay"
    shutil.copytree(audit3_repos["sauber"], overlay)
    _schreib(overlay, "neu", "ungesichert\n")
    _git(overlay, "add", "neu")
    _schreib(overlay, "neu", "nur im Arbeitsstand\n")
    for command, expected in (("git checkout ziel -- .", False), ("git checkout --no-overlay ziel -- .", True),
                              ("git restore --source=ziel --overlay .", False),
                              ("git restore --source=ziel .", True),
                              ("git restore -SW --source=ziel .", True)):
        cases.append((command, overlay, "bash", expected))
    crlf = tmp_path / "crlf"
    shutil.copytree(audit3_repos["untrackedgleich"], crlf)
    _git(crlf, "config", "core.autocrlf", "true")
    (crlf / "u").write_bytes(b"alt\r\n")
    # The source blob must really be normalized LF, not the CRLF blob from
    # the autocrlf=false template on Windows. Otherwise RED tests the setup.
    _git(crlf, "add", "u")
    _git(crlf, "commit", "-qm", "normalisiert")
    _git(crlf, "rm", "--cached", "u")
    _git(crlf, "commit", "-qm", "ohne u")
    _git(crlf, "branch", "1234567", "HEAD~1")
    (crlf / "u").write_bytes(b"anders\r\n")
    cases.append(('git reset --hard 1234567 > log', crlf, "bash", True))
    # Keep CRLF equality and changed-content cases in distinct repos.
    equal = tmp_path / "crlf-gleich"
    shutil.copytree(crlf, equal)
    (equal / "u").write_bytes(b"alt\r\n")
    cases.append(('git reset --hard "HEAD~1"', equal, "bash", False))
    sub = tmp_path / "gitlink"
    shutil.copytree(audit3_repos["sauber"], sub)
    oid = _git(sub, "rev-parse", "HEAD").strip()
    _git(sub, "update-index", "--add", "--cacheinfo", "160000," + oid + ",mod")
    cases.append(("git reset --hard", sub, "bash", True))
    before = _abdruck([*literal_repos, overlay, crlf, equal, sub])
    for folder in (overlay, crlf, equal, sub):
        git_abfragen_einmal(folder)  # Finalisierte Kopien; bulk bleibt bewusst ungecacht.
    failures = []
    for command, repo, shell, expected in cases:
        reason = core.verwerfen_grund(command, str(repo), shell)
        if bool(reason) != expected:
            failures.append((command, repo.name, expected, reason))
    assert _abdruck([*literal_repos, overlay, crlf, equal, sub]) == before
    # M3: 2000 overlaps, one hash-object process, no per-file child process.
    bulk = tmp_path / "bulk"
    shutil.copytree(audit3_repos["sauber"], bulk)
    many = bulk / "many"
    many.mkdir()
    for i in range(2000):
        (many / str(i)).write_text("gleich\n", encoding="utf-8")
    _git(bulk, "add", "many")
    _git(bulk, "commit", "-qm", "viele")
    _git(bulk, "rm", "-r", "--cached", "many")
    _schreib(bulk, "many/1999", "ungesichert\n")
    calls = []
    original = core.subprocess.run
    def counted(args, **kwargs):
        if "hash-object" in args:
            calls.append(args)
        return original(args, **kwargs)
    monkeypatch.setattr(core.subprocess, "run", counted)
    before = _abdruck([bulk])
    start = time.perf_counter()
    reason = core.verwerfen_grund("git reset --hard", str(bulk))
    print(f"M3: 2000 Ueberlappungen: {time.perf_counter() - start:.3f}s; hash-object Prozesse: {len(calls)}")
    assert reason and "1 ueberschriebene" in reason
    assert len(calls) == 1, len(calls)
    assert _abdruck([bulk]) == before
    assert failures == [], failures


def test_verwerfen_pruefung_laesst_index_unberuehrt(verwerfen_repos, audit2_repos, tmp_path):
    # Verify RED P1: diff refreshes unchanged entries despite GIT_OPTIONAL_LOCKS=0.
    # Nearest: audit4_durchlaesse hashes index bytes but does not force stale stat data.
    # Dependency scope: git_result() -> status_counts() -> verwerfen_grund(); no adapter change.
    from scripts.hooks.checks.git_verwerfen import verwerfen_grund
    repo = tmp_path / "stale-index"
    shutil.copytree(verwerfen_repos["geaendert"][0], repo)
    unchanged = repo / "g"
    index = repo / ".git/index"
    failures = []
    for number, command in enumerate(("git reset --hard", "git reset --hard other"), 1):
        stamp = unchanged.stat()
        os.utime(unchanged, ns=(stamp.st_atime_ns, stamp.st_mtime_ns - number * 10_000_000_000))
        before = _abdruck([repo])
        index_before = index.read_bytes()
        assert verwerfen_grund(command, str(repo)), command
        if index.read_bytes() != index_before:
            failures.append(command)
        assert _abdruck([repo]) == before, f"Pruefung schreibt Repo: {command}"
    assert failures == [], f"Pruefung schreibt Index: {failures}"
    # Stale stat data must not turn source-equal content into an alleged loss.
    equal = tmp_path / "stale-equal"
    shutil.copytree(audit2_repos["quellegleich"], equal)
    unchanged = equal / "f"
    stamp = unchanged.stat()
    os.utime(unchanged, ns=(stamp.st_atime_ns, stamp.st_mtime_ns - 10_000_000_000))
    before = _abdruck([equal])
    assert verwerfen_grund("git restore --source=HEAD f", str(equal)) is None
    assert _abdruck([equal]) == before


def test_verwerfen_kern_laedt_nur_bei_verb(monkeypatch, capsys, tmp_path):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.setattr(sys, "path", list(sys.path))
    with patch.dict(sys.modules):
        mod = runpy.run_path(str(root / "scripts/hooks/stash_block.py"))
        original = builtins.__import__
        calls = []
        def importing(name, *args, **kwargs):
            if name == "checks.git_verwerfen":
                calls.append(name)
                raise ImportError("test")
            return original(name, *args, **kwargs)
        monkeypatch.setattr(builtins, "__import__", importing)
        for command in ("echo ok", "git status", "git stash list", "reset --hard"):
            payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(tmp_path)}
            monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(payload).encode())))
            assert mod["main"]() == 0
            assert capsys.readouterr().out == ""
        assert calls == []
        payload["tool_input"]["command"] = "GIT RESET --hard"
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(payload).encode())))
        assert mod["main"]() == 0
        assert calls == ["checks.git_verwerfen"]
        assert "Verwerfen-Pruefung ausgefallen" in capsys.readouterr().out


def test_verwerfen_audit5_ordner(verwerfen_repos, git_abfragen_einmal):
    # Verify RED Q1: Kind-Shell, geklebte Umleitung und Funktionsrumpf leaken cwd/env.
    # Naechster: ordner_und_shell hat keine Rueckkehr aus lokal bestimmbaren Wechseln.
    from scripts.hooks.checks.git_verwerfen import verwerfen_grund
    dirty = verwerfen_repos["geaendert"][0]
    clean = verwerfen_repos["sauber"][0]
    cases = []
    for outer, inner, expected in ((dirty, clean, True), (clean, dirty, False)):
        path = inner.as_posix()
        for command in (
            f"bash <<'EOF'\ncd '{path}'\nEOF\ngit reset --hard",
            f"bash <<'EOF'\nexport GIT_DIR=x\ncd '{path}'\nEOF\ngit reset --hard",
            f"(cd '{path}' && make)>/dev/null; git reset --hard",
            f"(export GIT_DIR=x; cd '{path}')>/dev/null; git reset --hard",
            f"pushd '{path}' && git status && popd && git reset --hard",
            f"cd '{path}'; cd -; git reset --hard",
            f"f() {{ cd '{path}'; export GIT_DIR=x; }}\ngit reset --hard",
            f"function f {{ cd '{path}'; }}; git reset --hard",
        ):
            cases.append((command, outer, "bash", expected))
        for command in (
            f"Push-Location '{path}'; Pop-Location; git reset --hard",
            f"function f {{ Set-Location '{path}'; $env:GIT_DIR='x' }}; git reset --hard",
        ):
            cases.append((command, outer, "powershell", expected))
    for shell in ("bash", "powershell"):
        for command in ("popd; git reset --hard", "cd -; git reset --hard"):
            cases.append((command, dirty, shell, False))
    cases += [
        (f"bash <<'EOF'\ncd '{dirty.as_posix()}'\ngit reset --hard\nEOF", clean, "bash", True),
        (f"(cd '{dirty.as_posix()}' && git reset --hard)>/dev/null", clean, "bash", True),
        ("f() { git reset --hard; }; echo ok", dirty, "bash", False),
        (f"cd '{clean.as_posix()}'; pushd '{dirty.as_posix()}'; popd; cd -; git reset --hard", dirty, "bash", True),
    ]
    failures = []
    for command, repo, shell, expected in cases:
        reason = verwerfen_grund(command, str(repo), shell)
        if bool(reason) != expected:
            failures.append((command, repo.name, expected, reason))
    assert failures == [], failures


def test_verwerfen_audit5_genau(verwerfen_repos, tmp_path, git_abfragen_einmal):
    # Verify RED Q2/Q3: fehlender Ref, Shell-Glob, leere Ordner, PS-Kommentar/Liste/config.
    # Naechster: audit2_kein_falscher_alarm prueft keine dieser Schreibweisen.
    from scripts.hooks.checks.git_verwerfen import verwerfen_grund
    dirty = verwerfen_repos["geaendert"][0]
    cases = []
    for shell in ("bash", "powershell"):
        for verb in ("reset --hard", "checkout -f", "switch -f"):
            for prefix, expected in (("", False), ("git fetch; ", True), ("(git fetch); ", True), ("helper; ", True),
                                     ("echo ok; ", False), ("git commit -am saved; ", True)):
                cases.append((prefix + f"git {verb} no-remote-ref", dirty, shell, expected))
        cases += [("git reset --hard $H", dirty, shell, True),
                  ("git commit -am saved; git reset --hard", dirty, shell, True),
                  ("git restore .", dirty, shell, True)]
    for shell, command, expected in (
        ("powershell", "<# aufraeumen #> git reset --hard", True),
        ("powershell", "<#\ngit reset --hard\n#>\nGet-Date", False),
        ("powershell", "<# a <# b #> c #> git reset --hard", True),
        ("powershell", "git restore f, g", True),
        ("powershell", "git restore 'f,' g", False),
        ("powershell", "git restore f, sub/s", True),
    ):
        cases.append((command, dirty, shell, expected))
    for key, expected in (("core.longpaths", True), ("color.ui", True),
                          ("core.worktree", False), ("core.excludesfile", False)):
        env = f"GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0={key} GIT_CONFIG_VALUE_0=true"
        cases += [(env + " git reset --hard", dirty, "bash", expected),
                  ("export " + env + "; git reset --hard", dirty, "bash", expected),
                  (f"$env:GIT_CONFIG_COUNT=1; $env:GIT_CONFIG_KEY_0='{key}'; $env:GIT_CONFIG_VALUE_0='true'; git reset --hard", dirty, "powershell", expected)]
    cases.append(("export GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.worktree GIT_CONFIG_VALUE_0=x; unset GIT_CONFIG_KEY_0; git reset --hard", dirty, "bash", True))
    repo = tmp_path / "genau"
    shutil.copytree(verwerfen_repos["sauber"][0], repo)
    _schreib(repo, "README.md", "eins\n")
    _schreib(repo, "docs/plan.md", "eins\n")
    _git(repo, "add", "README.md", "docs/plan.md")
    _git(repo, "commit", "-qm", "markdown")
    _schreib(repo, "docs/plan.md", "ungesichert\n")
    (repo / "empty/nested").mkdir(parents=True)
    _schreib(repo, "notes.txt~", "ungesichert\n")
    _git(repo, "update-ref", "refs/remotes/origin/remote-only", "HEAD")
    _git(repo, "config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
    cases.append((r"git restore \*.md", repo, "bash", True))
    for shell in ("bash", "powershell"):
        for verb in ("restore", "checkout --"):
            cases += [(f"git {verb} *.md", repo, shell, shell == "powershell"),
                      (f"git {verb} '*.md'", repo, shell, True)]
        for command, expected in (("git clean -fd empty/", False),
                                  ("git clean -fd -e '*~'", False),
                                  ("git clean -fd", True),
                                  ("git reset --hard remote-only", False),
                                  ("git switch -f remote-only", True),
                                  ("git checkout -f remote-only", True),
                                  ("git checkout -f --no-guess remote-only", False),
                                  ("git switch -f --no-guess remote-only", False)):
            cases.append((command, repo, shell, expected))
    # Remote-Mehrdeutigkeit: kein guessing und kein Verlust.
    ambiguous = tmp_path / "ambiguous"
    shutil.copytree(repo, ambiguous)
    _git(ambiguous, "update-ref", "refs/remotes/second/remote-only", "HEAD")
    _git(ambiguous, "config", "remote.second.fetch", "+refs/heads/*:refs/remotes/second/*")
    for verb in ("switch -f", "checkout -f"):
        cases.append((f"git {verb} remote-only", ambiguous, "bash", False))
    before = _abdruck([repo, ambiguous])
    git_abfragen_einmal(repo)
    git_abfragen_einmal(ambiguous)
    failures = []
    for command, folder, shell, expected in cases:
        reason = verwerfen_grund(command, str(folder), shell)
        if bool(reason) != expected:
            failures.append((command, folder.name, shell, expected, reason))
    assert _abdruck([repo, ambiguous]) == before
    assert failures == [], failures


def test_verwerfen_audit6_reste(verwerfen_repos, tmp_path, git_abfragen_einmal):
    # Verify RED S2/S4/S5: fehlende Quelle, cd im Block, woertliches $, PS-Definition.
    # Naechste: audit5_genau/ordner testen weder restore-Quelle noch diese Block-/Pfadformen.
    from scripts.hooks.checks.git_verwerfen import verwerfen_grund
    dirty = verwerfen_repos["geaendert"][0]
    clean = verwerfen_repos["sauber"][0]
    cases = []
    for shell in ("bash", "powershell"):
        for prefix, expected in (("", False), ("echo ok; ", False), ("git fetch; ", True), ("helper; ", True)):
            cases.append((prefix + "git restore --source=no-remote-ref .", dirty, shell, expected))
        cases.append(("git restore --source=$H .", dirty, shell, True))
    for outer, inner, expected in ((clean, dirty, True), (dirty, clean, False)):
        path = inner.as_posix()
        for template in (
            "if true; then cd '{p}' && git reset --hard; fi",
            "for x in one; do cd '{p}'; git reset --hard; done",
            "while true; do cd '{p}'; git reset --hard; done",
            "if true; then if true; then cd '{p}'; git reset --hard; fi; fi",
        ):
            cases.append((template.format(p=path), outer, "bash", expected))
        for template in (
            "if ($true) {{ cd '{p}'; git reset --hard }}",
            "try {{ Set-Location '{p}'; git reset --hard }} catch {{ }}",
            "foreach ($x in 1) {{ cd '{p}'; git reset --hard }}",
        ):
            cases.append((template.format(p=path), outer, "powershell", expected))
        for template, shell in (
            ("if true; then cd '{p}'; fi; git reset --hard", "bash"),
            ("for x in one; do cd '{p}'; done; git reset --hard", "bash"),
            ("while true; do cd '{p}'; done; git reset --hard", "bash"),
            ("if ($true) {{ cd '{p}' }}; git reset --hard", "powershell"),
            ("try {{ cd '{p}' }} catch {{ }}; git reset --hard", "powershell"),
        ):
            cases.append((template.format(p=path), outer, shell, False))
    for outer, expected in ((dirty, True), (clean, False)):
        cases += [
            ("function Go ($p) { Set-Location $p }; git reset --hard", outer, "powershell", expected),
            ("function Weg ($p) { git reset --hard }", outer, "powershell", False),
        ]
    literal = tmp_path / "literal-dollar"
    shutil.copytree(clean, literal)
    for name in ("src/$id.tsx", "a.py"):
        _schreib(literal, name, "eins\n")
    _git(literal, "add", ".")
    _git(literal, "commit", "-qm", "literal paths")
    for name in ("src/$id.tsx", "a.py"):
        _schreib(literal, name, "ungesichert\n")
    dollar_dir = tmp_path / "$repo"
    shutil.copytree(dirty, dollar_dir)
    for shell in ("bash", "powershell"):
        cases += [("git restore 'src/$id.tsx' a.py", literal, shell, True),
                  (f"cd '{dollar_dir.as_posix()}'; git reset --hard", clean, shell, True),
                  ("git restore $paths a.py", literal, shell, False)]
    cases += [(r"git restore src/\$id.tsx a.py", literal, "bash", True),
              ('git restore "src/\\$id.tsx" a.py', literal, "bash", True),
              ("git restore src/`$id.tsx a.py", literal, "powershell", True)]
    before = _abdruck([literal, dollar_dir])
    git_abfragen_einmal(literal)
    git_abfragen_einmal(dollar_dir)
    failures = []
    for command, folder, shell, expected in cases:
        reason = verwerfen_grund(command, str(folder), shell)
        if bool(reason) != expected:
            failures.append((command, folder.name, shell, expected, reason))
    assert _abdruck([literal, dollar_dir]) == before
    assert failures == [], failures


def test_namens_beendigung_vor_git_pruefung(monkeypatch, capsys, tmp_path, verwerfen_repos):
    # Verify RED S3: Git darf eine reine Text-Sperre nicht verzoegern/abschalten.
    # Naechster: kern_laedt_nur_bei_verb prueft keinen Text-Sperrtreffer vor Git.
    root = Path(__file__).resolve().parents[1]
    monkeypatch.setattr(sys, "path", list(sys.path))
    with patch.dict(sys.modules):
        mod = runpy.run_path(str(root / "scripts/hooks/stash_block.py"))
        original = builtins.__import__
        calls = []
        def importing(name, *args, **kwargs):
            if name == "checks.git_verwerfen":
                calls.append(name)
                raise ImportError("test git failure")
            return original(name, *args, **kwargs)
        monkeypatch.setattr(builtins, "__import__", importing)
        def run(command, exitcode=2):
            payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(tmp_path)}
            monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(payload).encode())))
            assert mod["main"]() == exitcode
            lines = capsys.readouterr().out.splitlines()
            assert len(lines) == 1, lines
            return json.loads(lines[0])
        output = run("git clean -fdx; taskkill /IM python.exe /F")
        assert output["hookSpecificOutput"]["permissionDecision"] == "deny"
        assert calls == [], "Git lief vor der reinen Text-Sperre"
        monkeypatch.setitem(mod["main"].__globals__, "_beendet_nach_namen", None)
        output = run("git clean -fdx", exitcode=0)
        assert calls == ["checks.git_verwerfen"]
        assert "Prozess-Ende-Pruefung ausgefallen" in output["systemMessage"]
        assert "Verwerfen-Pruefung ausgefallen" in output["systemMessage"]
        calls.clear()
        output = run("git stash; taskkill /IM python.exe /F")
        assert output["hookSpecificOutput"]["permissionDecision"] == "deny"
        assert "StashGuard" in output["hookSpecificOutput"]["permissionDecisionReason"]
        assert calls == []
        monkeypatch.setattr(builtins, "__import__", original)
        dirty = verwerfen_repos["geaendert"][0]
        output = run(f"git -C '{dirty.as_posix()}' reset --hard")
        reason = output["hookSpecificOutput"]["permissionDecisionReason"]
        assert "Verwerfen ungesicherter Arbeit" in reason
        assert "Prozess-Ende-Pruefung ausgefallen" in reason


def test_git_ergebnis_ohne_temporaere_dateien(tmp_path, monkeypatch):
    # Die Git-Aufrufe brauchen keinen Temp-Ort: mit Zeitbudget dasselbe Ergebnis wie ohne, auch wenn der
    # Temp-Ort unbeschreibbar oder voll ist.
    from scripts.hooks.checks import git_verwerfen as core
    _git(tmp_path, "init", "-q")
    namen = ["a b.txt", "\u00fcber.txt"]
    for name in namen:
        _schreib(tmp_path, name, "eins\n")
    _git(tmp_path, "add", *namen)
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "alt")
    _schreib(tmp_path, namen[0])

    def unbeschreibbar(*args, **kwargs):
        raise OSError(errno.ENOSPC, "kein Platz")

    def voll(*args, **kwargs):
        return open(os.devnull, encoding="utf-8")  # nur lesbar: jedes Schreiben scheitert

    monkeypatch.setenv("KS_VERWERFEN_GIT_BUDGET", "1")
    for attrappe in (unbeschreibbar, voll):
        with monkeypatch.context() as ort:
            ort.setattr(tempfile, "TemporaryFile", attrappe)
            assert core.verwerfen_grund("git reset --hard", str(tmp_path)), attrappe.__name__

    # Gesunder Durchlauf mit Eingabe und Ausgabe jenseits eines Pipe-Puffers.
    eingabe = "".join(json.dumps(name, ensure_ascii=False) + "\n" for name in namen) * 4000
    assert len(eingabe) > 64 * 1024
    ergebnisse = []
    for budget in ("", "1"):  # leer: Schalter aus
        monkeypatch.setenv("KS_VERWERFEN_GIT_BUDGET", budget)
        monkeypatch.setattr(core, "_git_ende", [])
        p = core.git_result(str(tmp_path), "hash-object", "--stdin-paths", input_text=eingabe)
        ergebnisse.append((p.returncode, p.stdout, p.stderr))
    assert ergebnisse[0] == ergebnisse[1]
    assert ergebnisse[1][0] == 0 and len(ergebnisse[1][1].splitlines()) == 8000


def test_zeitgrenze_gilt_auch_bei_grosser_eingabe(tmp_path, monkeypatch):
    # Antwortet git nicht, gilt die Zeitgrenze auch bei Eingabe ueber 1 MB; danach bleiben keine Zwischendateien.
    from scripts.hooks.checks import git_verwerfen as core
    echt, gestartet = subprocess.Popen, []

    def schein(befehl, **kwargs):
        gestartet.append(echt([sys.executable, "-c", "import time; time.sleep(15)"], **kwargs))
        return gestartet[-1]

    zwischen = tmp_path / "zwischen"
    zwischen.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(zwischen))
    monkeypatch.setattr(subprocess, "Popen", schein)
    monkeypatch.setenv("KS_VERWERFEN_GIT_BUDGET", "1")
    monkeypatch.setattr(core, "GIT_GESAMT_ZEIT", 1)
    monkeypatch.setattr(core, "_git_ende", [])
    eingabe = "pfad\n" * 300_000
    assert len(eingabe) > 1024 * 1024
    start = time.monotonic()
    with pytest.raises(TimeoutError):
        core.git_result(str(tmp_path), "hash-object", "--stdin-paths", input_text=eingabe)
    dauer = time.monotonic() - start
    assert dauer < 8, f"{dauer:.3f} s"
    assert gestartet[0].poll() is not None
    assert list(zwischen.iterdir()) == []


def test_haengendes_git_meldet_ungepruefte_verwerfen_pruefung(tmp_path, monkeypatch):
    # Antwortet git nicht, meldet die Huelle die Verwerfen-Pruefung innerhalb des Budgets als ausgefallen.
    root = Path(__file__).resolve().parents[1]
    hooks = tmp_path / "hooks"
    shutil.copytree(root / "scripts/hooks", hooks, ignore=shutil.ignore_patterns("__pycache__", "tests"))
    flagge, gestartet, fertig = (tmp_path / name for name in ("haengt", "gestartet", "fertig"))
    flagge.write_text("", encoding="utf-8")
    # Schein-git mit eigenem Kindprozess, der die Ausgabe offen haelt; beide enden mit der Flagge.
    enkel = ("import os, time\n"
             f"open({str(gestartet)!r}, 'w').close()\n"
             "ende = time.monotonic() + 15\n"
             f"while os.path.exists({str(flagge)!r}) and time.monotonic() < ende: time.sleep(0.05)\n"
             f"open({str(fertig)!r}, 'w').close()\n")
    schein = ("import subprocess, sys\n"
              f"subprocess.run([sys.executable, '-c', {enkel!r}], stdout=sys.stdout, stderr=sys.stderr)\n")
    kern = hooks / "checks/git_verwerfen.py"
    text = kern.read_text(encoding="utf-8")
    assert text.count('["git", "-c",') == 1
    text = text.replace('["git", "-c",', f'[{sys.executable!r}, "-c", {schein!r}, "-c",')
    kern.write_text(re.sub(r"(?m)^GIT_GESAMT_ZEIT = .*$", "GIT_GESAMT_ZEIT = 1", text), encoding="utf-8")
    payload = json.dumps({"tool_name": "Bash", "cwd": str(tmp_path),
                          "tool_input": {"command": "git reset --hard"}})
    env = {k: v for k, v in os.environ.items() if k != "KS_VERWERFEN_GIT_BUDGET"}
    try:
        start = time.perf_counter()
        p = subprocess.run([shutil.which("sh"), (hooks / "stash_block.sh").as_posix()], input=payload.encode(),
                           capture_output=True, env=env, timeout=40, check=False, **verborgen_kwargs())
        dauer = time.perf_counter() - start
    finally:
        flagge.unlink()
        if gestartet.exists():
            warte_bis(fertig.exists, 20, "Kindprozess des Schein-git laeuft noch")
    assert dauer < 10, f"{dauer:.3f} s"
    assert p.returncode == 0, p.stderr
    obj = json.loads(p.stdout)
    assert "Verwerfen-Pruefung ausgefallen" in obj["systemMessage"]
    assert obj["systemMessage"] == obj["hookSpecificOutput"]["additionalContext"]
    assert "permissionDecision" not in obj["hookSpecificOutput"]
    # Das Budget liegt unter der inneren Grenze der Huelle.
    huelle = (root / "scripts/hooks/stash_block.sh").read_text(encoding="utf-8")
    from scripts.hooks.checks import git_verwerfen as core
    assert core.GIT_GESAMT_ZEIT < float(re.search(r"(?m)^GRENZE=([0-9.]+)", huelle).group(1))
    # Das Budget haengt am Schalter der Huelle.
    monkeypatch.delenv("KS_VERWERFEN_GIT_BUDGET", raising=False)
    monkeypatch.setattr(core, "GIT_GESAMT_ZEIT", 0)
    assert core.git_result(str(tmp_path), "--version").returncode == 0
