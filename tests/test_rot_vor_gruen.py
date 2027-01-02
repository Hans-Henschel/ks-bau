"""#3236: real Git/main flow, fake only the external reprocheck boundary.

Nearest existing test: tests/test_w_abbau_10_namen.py (name hygiene only).
Only these tests catch wrong red/green aggregation and multi-file copying.
"""

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import rot_vor_gruen as rv
from scripts.start_hilfe import flags_verborgen, verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter=(
        "Echte Wegwerf-Git-Repos, echtes pytest fuer den Teilstring-Fall und main() "
        "pruefen die Rot-Gruen-Zusicherung; gefaelschte Prozessgrenzen waeren schein-gruen."
    ),
    zustaendig="#3236",
)

# 60 s per child: H6 requires a generous bound for tiny local Git/fake calls;
# exceeding it fails the test, not the production red/green check.
CHILD_TIMEOUT_S = 60
SILENCE = " 2>NUL" if os.name == "nt" else " 2>/dev/null"


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True,
        text=True, encoding="utf-8", stdin=subprocess.DEVNULL,
        timeout=CHILD_TIMEOUT_S,
        **verborgen_kwargs(),
    ).stdout.strip()


@pytest.fixture
def world(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "user.email", "test@example.invalid")
    git(repo, "config", "commit.gpgsign", "false")
    (repo / "app.py").write_text("value = 0\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "base")
    base = git(repo, "rev-parse", "HEAD")
    fake = tmp_path / "fake.py"
    log = tmp_path / "calls.jsonl"
    # Schema matches N.3 of the measured reprocheck 0.2.0 evidence:
    # verdict, base/head exitCode, timedOut and outputTail, not invented keys.
    fake.write_text(
        "import json, os, pathlib, subprocess, sys\n"
        "flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0\n"
        "a = sys.argv[1:]\n"
        "file = a[a.index('--test-file') + 1]\n"
        "repo = pathlib.Path(a[a.index('--repo') + 1])\n"
        "with open(os.environ['FAKE_LOG'], 'a', encoding='utf-8') as f:\n"
        " f.write(json.dumps({'args': a, 'source': (repo / file).read_text()}) + '\\n')\n"
        "mode = os.environ.get('FAKE_MODE', 'by_file')\n"
        "if mode == 'second_head_red' and 'b_' in file:\n mode = 'head_red'\n"
        "if mode == 'bad_json':\n print('not json'); sys.exit(0)\n"
        "if 'FAKE_REPORT' in os.environ:\n print(os.environ['FAKE_REPORT']); sys.exit(0)\n"
        "v = 'VERIFIED' if 'red' in file else 'NOT-REPRODUCED'\n"
        "if mode in ('ERROR', 'STILL-FAILING', 'BROKEN-BY-HEAD'):\n v = mode\n"
        "b = {'exitCode': int(v != 'NOT-REPRODUCED'), 'timedOut': False,\n"
        " 'outputTail': '1 failed in 0.01s' if v == 'VERIFIED' else '1 passed in 0.01s'}\n"
        "h = {'exitCode': 0, 'timedOut': mode == 'timeout', 'outputTail': '1 passed in 0.01s'}\n"
        "if 'FAKE_HEAD_TAIL' in os.environ:\n h['outputTail'] = os.environ['FAKE_HEAD_TAIL']\n"
        "if 'FAKE_BASE_TAIL' in os.environ:\n b['outputTail'] = os.environ['FAKE_BASE_TAIL']\n"
        "if 'FAKE_BASE_EXIT' in os.environ:\n b['exitCode'] = json.loads(os.environ['FAKE_BASE_EXIT'])\n"
        "if mode == 'run_pytest':\n"
        " # This fixture changes only app.py; copy its real base/head contents.\n"
        " app = repo / 'app.py'\n"
        " head_app = app.read_text()\n"
        " base_app = subprocess.run(['git', '-C', str(repo), 'show',\n"
        "  a[a.index('--base') + 1] + ':app.py'], check=True,\n"
        "  stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,\n"
        "  creationflags=flags).stdout\n"
        " for phase in (b, h):\n"
        "  app.write_text(base_app if phase is b else head_app)\n"
        "  r = subprocess.run(a[a.index('--cmd') + 1], shell=True, cwd=repo,\n"
        "   stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,\n"
        "   creationflags=flags)\n"
        "  phase.update(exitCode=r.returncode, outputTail=r.stdout + r.stderr)\n"
        " v = 'VERIFIED' if b['exitCode'] == 1 and h['exitCode'] == 0 else 'NOT-REPRODUCED'\n"
        "if mode == 'missing_field':\n del h['exitCode']\n"
        "if mode == 'head_red':\n h['exitCode'] = 1\n"
        "print(json.dumps({'verdict': v, 'base': b, 'head': h}))\n"
        "sys.exit(0 if v == 'VERIFIED' else 1)\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("KS_REPROCHECK", str(fake))
    monkeypatch.setenv("FAKE_LOG", str(log))
    # Production subprocess boundary stays real, but test children are bounded
    # per H6 without imposing a production stopwatch on live worktree setup.
    def bounded_run(*args, **kwargs):
        kwargs.setdefault("timeout", CHILD_TIMEOUT_S)
        creationflags = flags_verborgen(kwargs.pop("creationflags", 0))
        check = kwargs.pop("check", False)
        return subprocess.run(*args, **kwargs, creationflags=creationflags, check=check)

    # Keep the real subprocess module intact so the bounded call cannot recurse.
    bounded_subprocess = SimpleNamespace(**vars(subprocess))
    bounded_subprocess.run = bounded_run
    monkeypatch.setattr(rv, "subprocess", bounded_subprocess)
    return repo, base, log


def head(world, tests=(), message="head"):
    repo, _, _ = world
    (repo / "app.py").write_text("value = 1\n", encoding="utf-8")
    for file, content in tests:
        path = repo / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", message)
    return git(repo, "rev-parse", "HEAD")


def invoke(world, sha, *extra):
    repo, base, _ = world
    return rv.main(["--repo", str(repo), "--base", base, "--head", sha, *extra])


def test_only_green_new_tests_rejected(world, capsys):
    sha = head(world, [("tests/test_green.py", "def test_safe():\n    assert True\n")])
    assert invoke(world, sha) == 2
    output = capsys.readouterr().out
    assert "nicht rot auf der Basis" in output
    assert "tests/test_green.py::test_safe" in output


def test_code_without_new_test(world, capsys):
    assert invoke(world, head(world)) == 2
    assert "kein neuer Test" in capsys.readouterr().out
    assert not world[2].exists()


def test_explicit_existing_test_rejected_before_reprocheck(world, capsys):
    repo, _, log = world
    old = repo / "tests" / "test_old.py"
    old.parent.mkdir()
    old.write_text("def test_old():\n    assert True\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "existing test")
    world = repo, git(repo, "rev-parse", "HEAD"), log
    assert invoke(world, head(world), "--tests", "tests/test_old.py::test_old") == 2
    assert "nicht neu: tests/test_old.py::test_old" in capsys.readouterr().out
    assert not log.exists()


def test_second_file_red_two_calls_and_caller_untouched(world, capsys):
    repo, base, log = world
    sha = head(world, [
        ("tests/test_a_green.py", "def test_safe():\n    assert True\n"),
        ("tests/test_b_red.py", "def test_bug():\n    assert True\n"),
    ])
    # Head test files do not exist in caller checkout: wrapper must supply them.
    git(repo, "checkout", "--detach", base)
    (repo / "app.py").write_text("caller dirty\n", encoding="utf-8")
    before = git(repo, "status", "--porcelain")
    assert invoke(world, sha, "--json") == 0
    result = json.loads(capsys.readouterr().out)
    assert result["base"] == base
    assert len(result["files"]) == 2
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    assert len(calls) == 2
    for call, file, name in zip(calls, ["tests/test_a_green.py", "tests/test_b_red.py"],
                                ["test_safe", "test_bug"], strict=True):
        args = call["args"]
        assert args.count("--test-file") == 1
        assert args[args.index("--test-file") + 1] == file
        assert name in args[args.index("--cmd") + 1]
        assert name in call["source"]
        assert not Path(args[args.index("--repo") + 1]).exists()
    assert git(repo, "rev-parse", "HEAD") == base
    assert git(repo, "status", "--porcelain") == before
    assert (repo / "app.py").read_text() == "caller dirty\n"
    assert len(git(repo, "worktree", "list", "--porcelain").split("worktree ")) == 2


def test_verhaltensgleich_commit_line(world, capsys):
    sha = head(world, message="refactor\n\nVerhaltensgleich: rename local variable")
    assert invoke(world, sha) == 0
    assert "Verhaltensgleich: rename local variable" in capsys.readouterr().out
    assert not world[2].exists()


@pytest.mark.parametrize("explicit", [False, True])
def test_verhaltensgleich_with_green_new_test_skips_reprocheck(world, capsys, explicit):
    sha = head(world, [("tests/test_green.py", "def test_safe():\n    assert True\n")],
               message="refactor\n\nVerhaltensgleich: rename local variable")
    extra = ["--tests", "tests/test_green.py::test_safe"] if explicit else []
    assert invoke(world, sha, *extra) == 0
    assert "Verhaltensgleich: rename local variable" in capsys.readouterr().out
    assert not world[2].exists()


@pytest.mark.parametrize("explicit", [False, True])
def test_tests_only_with_green_new_test_skips_reprocheck(world, capsys, explicit):
    repo, _, log = world
    (repo / "tests").mkdir()
    (repo / "tests" / "test_green.py").write_text(
        "def test_safe():\n    assert True\n", encoding="utf-8"
    )
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "tests only")
    extra = ["--tests", "tests/test_green.py::test_safe"] if explicit else []
    assert invoke(world, "HEAD", *extra) == 0
    assert "keine Verhaltensaenderung (nur tests/ und docs/)" in capsys.readouterr().out
    assert not log.exists()


def test_missing_reprocheck(world, monkeypatch, tmp_path, capsys):
    sha = head(world, [("tests/test_red.py", "def test_bug():\n    assert True\n")])
    monkeypatch.setenv("KS_REPROCHECK", str(tmp_path / "missing"))
    assert invoke(world, sha) == 3
    assert "reprocheck fehlt" in capsys.readouterr().out


@pytest.mark.parametrize("mode", ["ERROR", "STILL-FAILING", "BROKEN-BY-HEAD",
                                      "bad_json", "timeout", "missing_field", "head_red"])
def test_uncheckable_never_green(world, monkeypatch, capsys, mode):
    sha = head(world, [("tests/test_red.py", "def test_bug():\n    assert True\n")])
    monkeypatch.setenv("FAKE_MODE", mode)
    assert invoke(world, sha, "--json") == 3
    result = json.loads(capsys.readouterr().out)
    assert "nicht pruefbar" in result["message"]
    assert len(git(world[0], "worktree", "list", "--porcelain").split("worktree ")) == 2


@pytest.mark.parametrize("report,reason", [
    ({"verdict": []}, "verdict ist kein String"),
    ({"verdict": {}}, "verdict ist kein String"),
    ({"verdict": None}, "verdict ist kein String"),
    ({"verdict": 1}, "verdict ist kein String"),
    ({"verdict": True}, "verdict ist kein String"),
    ([], "JSON ist kein Objekt"),
])
def test_wrong_report_types_are_not_checkable(world, monkeypatch, capsys, report, reason):
    sha = head(world, [("tests/test_red.py", "def test_bug():\n    assert True\n")])
    monkeypatch.setenv("FAKE_REPORT", json.dumps(report))
    assert invoke(world, sha, "--json") == 3
    output = capsys.readouterr()
    result = json.loads(output.out)
    assert result["exit_code"] == 3
    assert "nicht pruefbar" in result["message"]
    assert reason in result["message"]
    assert result["files"] == []
    assert "Traceback" not in output.out + output.err
    assert len(world[2].read_text().splitlines()) == 1
    assert len(git(world[0], "worktree", "list", "--porcelain").split("worktree ")) == 2


def test_explicit_tests_grouped_and_parameter_suffix_preserved(world):
    sha = head(world, [("tests/test_red.py",
                        "def test_bug():\n    assert True\ndef test_other():\n    assert True\n")])
    assert invoke(world, sha, "--tests", "tests/test_red.py::test_bug[param]",
                  "tests/test_red.py::test_other") == 0
    calls = [json.loads(line) for line in world[2].read_text().splitlines()]
    assert len(calls) == 1
    command = calls[0]["args"][calls[0]["args"].index("--cmd") + 1]
    quoted = ('"tests/test_red.py::test_bug[param]"' if os.name == 'nt'
              else "'tests/test_red.py::test_bug[param]'")
    interpreter = f'"{sys.executable}"' if os.name == 'nt' else shlex.quote(sys.executable)
    # -rfEs preserves failure/error summaries and adds skips; selection remains checked (V7).
    assert command == (f"{interpreter} -m pytest -q -rfEs -p no:cacheprovider "
                       f"{quoted} tests/test_red.py::test_other" + SILENCE)


def test_exact_node_does_not_run_existing_substring_test(world, monkeypatch, capsys):
    repo, _, log = world
    path = repo / "tests" / "test_green.py"
    path.parent.mkdir()
    old = ("from pathlib import Path\n"
           "def test_safe_old():\n"
           "    assert Path('app.py').read_text() == 'value = 1\\n'\n")
    path.write_text(old, encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "existing failing test")
    world = repo, git(repo, "rev-parse", "HEAD"), log
    sha = head(world, [("tests/test_green.py", old +
                       "\ndef test_safe():\n    assert True\n")])
    # Old test is red on base (app value 0), green on head (app value 1).
    # Substring selection would falsely VERIFIED this always-green new test.
    monkeypatch.setenv("FAKE_MODE", "run_pytest")
    assert invoke(world, sha, "--json") == 2
    result = json.loads(capsys.readouterr().out)
    assert "nicht rot auf der Basis" in result["message"]
    assert result["files"][0]["report"]["base"]["exitCode"] == 0
    assert "1 passed" in result["files"][0]["report"]["base"]["outputTail"]
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    assert len(calls) == 1
    command = calls[0]["args"][calls[0]["args"].index("--cmd") + 1]
    interpreter = f'"{sys.executable}"' if os.name == 'nt' else shlex.quote(sys.executable)
    assert command == (f"{interpreter} -m pytest -q -rfEs -p no:cacheprovider "
                       "tests/test_green.py::test_safe" + SILENCE)


def test_class_node_and_one_parameter_execute_exactly(world, monkeypatch, capsys):
    sha = head(world, [("tests/test_green.py",
                        ("import pytest\n"
                        "from pathlib import Path\n"
                        "class TestSafe:\n"
                        "    def test_safe_old(self):\n        assert False\n"
                        "    @pytest.mark.parametrize('value', [1, 2])\n"
                        "    def test_safe(self, value):\n"
                        "        assert value == 1 or Path('app.py').read_text() == 'value = 1\\n'\n"))])
    # Variant 2 is red on base and green on head. Widening [1] to both
    # variants would falsely verify the explicitly selected always-green [1].
    monkeypatch.setenv("FAKE_MODE", "run_pytest")
    assert invoke(world, sha, "--tests",
                  "tests/test_green.py::TestSafe::test_safe[1]", "--json") == 2
    result = json.loads(capsys.readouterr().out)
    assert "1 passed" in result["files"][0]["report"]["base"]["outputTail"]
    calls = [json.loads(line) for line in world[2].read_text().splitlines()]
    command = calls[0]["args"][calls[0]["args"].index("--cmd") + 1]
    quoted = ('"tests/test_green.py::TestSafe::test_safe[1]"' if os.name == 'nt'
              else "'tests/test_green.py::TestSafe::test_safe[1]'")
    interpreter = f'"{sys.executable}"' if os.name == 'nt' else shlex.quote(sys.executable)
    assert command == f"{interpreter} -m pytest -q -rfEs -p no:cacheprovider {quoted}" + SILENCE


@pytest.mark.parametrize("character", ['&', '%', '!', '"', "'", '$', '`', ';', '\n'])
def test_unsafe_interpreter_path_is_loud(world, monkeypatch, capsys, character):
    sha = head(world, [("tests/test_red.py", "def test_bug():\n    assert True\n")])
    monkeypatch.setattr(rv.sys, "executable", f"C:/unsafe{character}/python.exe")
    assert invoke(world, sha, "--json") == 3
    result = json.loads(capsys.readouterr().out)
    assert "Interpreter-Pfad nicht sicher uebergebbar" in result["message"]
    assert not world[2].exists()


def test_interpreter_path_with_spaces_is_quoted(world, monkeypatch):
    sha = head(world, [("tests/test_red.py", "def test_bug():\n    assert True\n")])
    # Keep the fake process real; substitute only the interpreter used in --cmd.
    executable = "C:/Program Files/Python/python.exe"
    real_run = rv._run

    def run(argv, cwd):
        with monkeypatch.context() as patch:
            patch.setattr(rv.sys, "executable", sys_executable)
            return real_run(argv, cwd)

    sys_executable = sys.executable
    monkeypatch.setattr(rv, "_run", run)
    program = rv._program()
    monkeypatch.setattr(rv, "_program", lambda: program)
    monkeypatch.setattr(rv.sys, "executable", executable)
    assert invoke(world, sha) == 0
    call = json.loads(world[2].read_text().splitlines()[0])
    command = call["args"][call["args"].index("--cmd") + 1]
    quoted = f'"{executable}"' if os.name == 'nt' else shlex.quote(executable)
    assert command == f"{quoted} -m pytest -q -rfEs -p no:cacheprovider tests/test_red.py::test_bug" + SILENCE


def test_discovery_keeps_class_scope_for_same_method_name(world, capsys):
    repo, _, log = world
    path = repo / "tests" / "test_red.py"
    path.parent.mkdir()
    old = "class TestOld:\n    def test_safe(self):\n        assert True\n"
    path.write_text(old, encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "old class")
    world = repo, git(repo, "rev-parse", "HEAD"), log
    sha = head(world, [("tests/test_red.py", old +
                       "\nclass TestNew:\n    def test_safe(self):\n        assert True\n")])
    assert invoke(world, sha, "--json") == 0
    result = json.loads(capsys.readouterr().out)
    assert result["files"][0]["tests"] == ["TestNew::test_safe"]
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    command = calls[0]["args"][calls[0]["args"].index("--cmd") + 1]
    assert command.endswith("tests/test_red.py::TestNew::test_safe" + SILENCE)


def test_later_main_base_uses_fork_and_ignores_foreign_test(world, capsys):
    repo, fork, log = world
    later_main = head(world, [("tests/test_foreign.py",
                               "def test_foreign():\n    assert True\n")])
    git(repo, "checkout", "--detach", fork)
    sha = head(world, [("tests/test_red.py", "def test_bug():\n    assert True\n")])
    assert rv.main(["--repo", str(repo), "--base", later_main,
                    "--head", sha, "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["base"] == fork
    assert [item["file"] for item in result["files"]] == ["tests/test_red.py"]
    calls = [json.loads(line) for line in log.read_text().splitlines()]
    assert len(calls) == 1
    args = calls[0]["args"]
    assert args[args.index("--base") + 1] == fork
    assert args[args.index("--test-file") + 1] == "tests/test_red.py"


def test_no_common_ancestor_is_loud(world, capsys):
    repo, _, log = world
    git(repo, "checkout", "--orphan", "unrelated")
    (repo / "app.py").write_text("value = 9\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "unrelated root")
    assert invoke(world, "HEAD", "--json") == 3
    result = json.loads(capsys.readouterr().out)
    assert "kein gemeinsamer Vorfahr" in result["message"]
    assert not log.exists()


def test_later_main_code_is_not_a_topic_code_diff(world, capsys):
    repo, fork, log = world
    later_main = head(world, [("tests/test_foreign.py",
                               "def test_foreign():\n    assert True\n")])
    git(repo, "checkout", "--detach", fork)
    (repo / "docs").mkdir()
    (repo / "docs" / "note.md").write_text("topic docs\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "topic docs only")
    assert rv.main(["--repo", str(repo), "--base", later_main,
                    "--head", "HEAD", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["base"] == fork
    assert result["message"] == "keine Verhaltensaenderung (nur tests/ und docs/)"
    assert not log.exists()


def test_docs_only_nothing_to_check(world, capsys):
    repo, _, _ = world
    (repo / "docs").mkdir()
    (repo / "docs" / "note.md").write_text("note\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "docs")
    assert invoke(world, "HEAD") == 0
    assert "keine Verhaltensaenderung (nur tests/ und docs/)" in capsys.readouterr().out


def test_invalid_ref_is_loud(world, capsys):
    assert invoke(world, "no-such-ref", "--json") == 3
    assert "nicht pruefbar" in json.loads(capsys.readouterr().out)["message"]


def test_empty_exemption_does_not_bypass(world):
    assert invoke(world, head(world, message="head\n\nVerhaltensgleich:   ")) == 2


def test_invalid_selector_is_loud(world, capsys):
    sha = head(world)
    assert invoke(world, sha, "--tests", "tests/../test_bad.py::test_x") == 3
    assert "ungueltiger" in capsys.readouterr().out


def test_missing_node_npx_is_loud(world, monkeypatch, capsys):
    sha = head(world, [("tests/test_red.py", "def test_bug():\n    assert True\n")])
    monkeypatch.delenv("KS_REPROCHECK")
    monkeypatch.setattr(rv.shutil, "which", lambda program: None)
    assert invoke(world, sha) == 3
    assert "node/npx fehlt" in capsys.readouterr().out


def test_later_head_failure_overrides_verified(world, monkeypatch, capsys):
    sha = head(world, [("tests/test_a_red.py", "def test_bug():\n    assert True\n"),
                       ("tests/test_b_red.py", "def test_other():\n    assert True\n")])
    monkeypatch.setenv("FAKE_MODE", "second_head_red")
    # Beauftragte Vertragsaenderung, Ticket #4260 (E25), Ziel 2 (H8/V7): Rot-Tor endet beim ersten VERIFIED in
    # fester Pfad-Reihenfolge; eine danach liegende nicht pruefbare Datei kippt den Lauf nicht mehr
    # (alt: Exit 3 nach 2 Aufrufen). Keine Abschwaechung fuer Gruen: ein Beleg genuegt dem Tor.
    assert invoke(world, sha, "--json") == 0
    assert json.loads(capsys.readouterr().out)["files"][0]["report"]["verdict"] == "VERIFIED"
    assert len(world[2].read_text().splitlines()) == 1


def test_stderr_silenced_keeps_collecting_block_in_tail_window(tmp_path):
    path = tmp_path / "tests" / "test_x.py"
    path.parent.mkdir()
    path.write_text("import gibt_es_nicht\n" + "".join(
        f"def test_{i}():\n    pass\n" for i in range(19)), encoding="utf-8")
    argv = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
            *(f"tests/test_x.py::test_{i}" for i in range(19))]
    command = subprocess.list2cmdline(argv) if os.name == "nt" else shlex.join(argv)
    result = subprocess.run(
        command + SILENCE, shell=True, cwd=tmp_path, stdin=subprocess.DEVNULL,
        capture_output=True, text=True, timeout=CHILD_TIMEOUT_S,
        **verborgen_kwargs(),
    )
    tail = "\n".join(result.stdout.splitlines()[-25:])
    assert result.returncode == 4
    assert "ERROR collecting tests/test_x.py" in tail
    assert "1 error in" in tail
    assert "found no collectors" not in result.stdout + result.stderr


def test_changed_existing_signature_not_a_new_test(world, capsys):
    repo, _, log = world
    (repo / "tests").mkdir()
    (repo / "tests" / "test_old.py").write_text(
        "def test_old():\n    assert True\n", encoding="utf-8"
    )
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "existing test")
    world = repo, git(repo, "rev-parse", "HEAD"), log
    sha = head(world, [("tests/test_old.py", "def test_old(tmp_path):\n    assert True\n")])
    assert invoke(world, sha) == 2
    assert "kein neuer Test" in capsys.readouterr().out
    assert not log.exists()


def test_reason_output_ascii(world, capsys):
    sha = head(world, message="refactor\n\nVerhaltensgleich: Gr\u00fcnde")
    assert invoke(world, sha) == 0
    assert capsys.readouterr().out.isascii()


@pytest.mark.parametrize("explicit", [False, True])
@pytest.mark.parametrize("copy", [False, True], ids=["rename", "copy"])
def test_moved_existing_tests_are_not_new(world, capsys, copy, explicit):
    repo, _, log = world
    old = repo / "tests" / "test_old.py"
    old.parent.mkdir()
    source = "def test_bug():\n    assert True\n"
    old.write_text(source, encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "existing tests")
    world = repo, git(repo, "rev-parse", "HEAD"), log
    if not copy:
        git(repo, "mv", "tests/test_old.py", "tests/test_red.py")
    sha = head(world, [("tests/test_red.py", source)])
    extra = ["--tests", "tests/test_red.py::test_bug[param]"] if explicit else []
    assert invoke(world, sha, *extra) == 2
    expected = "nicht neu: tests/test_red.py::test_bug[param]" if explicit else "kein neuer Test"
    assert expected in capsys.readouterr().out
    assert not log.exists()


@pytest.mark.parametrize("base_exit,base_tail,head_tail,expected,reason", [
    (2, "1 error in 0.01s", "1 passed in 0.01s", 0, "VERIFIED"),
    (2, "2 errors in 0.01s", "1 passed in 0.01s", 0, "VERIFIED"),
    (2, "1 error in 0.01s", "1 skipped in 0.01s", 3, "Kopf nicht gruen"),
    (2, "1 failed in 0.01s", "1 passed in 0.01s", 3, "Basis nicht rot"),
    (2, "no summary", "1 passed in 0.01s", 3, "Basis nicht rot"),
    (3, "1 error in 0.01s", "1 passed in 0.01s", 3, "base unvollstaendig"),
    (None, "1 error in 0.01s", "1 passed in 0.01s", 3, "base unvollstaendig"),
])
def test_collection_error_requires_green_head_and_error_summary(
        world, monkeypatch, capsys, base_exit, base_tail, head_tail, expected, reason):
    sha = head(world, [("tests/test_red.py", "def test_bug():\n    assert True\n")])
    monkeypatch.setenv("FAKE_BASE_EXIT", json.dumps(base_exit))
    monkeypatch.setenv("FAKE_BASE_TAIL", base_tail)
    monkeypatch.setenv("FAKE_HEAD_TAIL", head_tail)
    assert invoke(world, sha) == expected
    assert reason in capsys.readouterr().out
    assert len(world[2].read_text().splitlines()) == 1


@pytest.mark.parametrize("tail", ["1 skipped in 0.01s", "1 xfailed in 0.01s",
                                     "1 xpassed in 0.01s", "1 passed, 1 skipped in 0.01s",
                                     "76 deselected in 0.01s", "no summary",
                                     "assert '1 passed'\n1 skipped in 0.01s"])
def test_verified_requires_executed_green_head(world, monkeypatch, capsys, tail):
    sha = head(world, [("tests/test_red.py", "def test_bug():\n    assert True\n")])
    monkeypatch.setenv("FAKE_HEAD_TAIL", tail)
    assert invoke(world, sha) == 3
    assert "Kopf nicht gruen ausgefuehrt:" in capsys.readouterr().out


@pytest.mark.parametrize("base_tail,expected", [
    ("____ ERROR collecting tests/test_red.py ____\n"
     "ImportError while importing test module\n1 error in 0.01s", 0),
    ("ERROR collecting tests/test_red.py\r\n1 error in 0.01s", 0),
    ("ERROR: found no collectors for tests/test_red.py::test_bug\n"
     "1 error in 0.01s", 3),
    ("____ ERROR collecting tests/test_other.py ____\n1 error in 0.01s", 3),
    ("____ ERROR collecting tests/test_red.py.extra ____\n1 error in 0.01s", 3),
    ("____ ERROR collecting tests/test_red.py ____\nno summary", 3),
    ("____ ERROR collecting tests/test_red.py ____\n1 failed in 0.01s", 3),
])
def test_base_exit_four_requires_collection_error_for_exact_file(
        world, monkeypatch, capsys, base_tail, expected):
    # Nearest: test_collection_error_requires_green_head_and_error_summary.
    # Only this test catches selected-node collection exit 4 being misclassified
    # as infrastructure, without accepting usage errors or another file's error.
    sha = head(world, [("tests/test_red.py", "def test_bug():\n    assert True\n")])
    monkeypatch.setenv("FAKE_BASE_EXIT", "4")
    monkeypatch.setenv("FAKE_BASE_TAIL", base_tail)
    assert invoke(world, sha, "--json") == expected
    report = json.loads(capsys.readouterr().out)
    assert report["exit_code"] == expected
    if expected == 0:
        assert report["files"][0]["report"]["verdict"] == "VERIFIED"
        assert report["files"][0]["report"]["base"]["exitCode"] == 4
    else:
        assert "nicht pruefbar" in report["message"]


@pytest.mark.parametrize("tail", ["1 skipped in 0.01s", "1 passed in 0.01s", "no summary"])
def test_verified_requires_failed_base_summary(world, monkeypatch, capsys, tail):
    sha = head(world, [("tests/test_red.py", "def test_bug():\n    assert True\n")])
    monkeypatch.setenv("FAKE_BASE_TAIL", tail)
    assert invoke(world, sha) == 3
    assert "Basis nicht rot ausgefuehrt:" in capsys.readouterr().out


@pytest.mark.parametrize("tail", ["1 failed in 0.01s", "1 error in 0.01s",
                                     "2 errors in 0.01s"])
def test_verified_allows_failure_or_error_and_deselection(world, monkeypatch, tail):
    sha = head(world, [("tests/test_red.py", "def test_bug():\n    assert True\n")])
    monkeypatch.setenv("FAKE_BASE_TAIL", tail)
    monkeypatch.setenv("FAKE_HEAD_TAIL", "5 passed, 76 deselected in 0.86s")
    assert invoke(world, sha) == 0


@pytest.mark.parametrize("parameter", ["a b", "a&b", "a%b", "a/b", "a]oops", "", "a::b"])
def test_unsafe_parameter_id_is_loud(world, capsys, parameter):
    sha = head(world, [("tests/test_red.py", "def test_bug():\n    assert True\n")])
    assert invoke(world, sha, "--tests", f"tests/test_red.py::test_bug[{parameter}]") == 3
    assert "Parameter-ID nicht sicher uebergebbar" in capsys.readouterr().out
    assert not world[2].exists()


# --- Pannenhilfe #5280: Befehlszeile zu lang (cmd.exe 8191) -> Pakete -------------------------

def _paket_fake(tmp_path, monkeypatch):
    """Fake reprocheck: red on base only for a package whose --cmd names test_rot."""
    fake = tmp_path / "fake_paket.py"
    fake.write_text(
        "import json, os, sys\n"
        "a = sys.argv[1:]\n"
        "cmd = a[a.index('--cmd') + 1]\n"
        "with open(os.environ['FAKE_LOG'], 'a', encoding='utf-8') as f:\n"
        " f.write(json.dumps({'cmd_len': len(cmd), 'cmd': cmd}) + '\\n')\n"
        "red = 'test_rot' in cmd\n"
        "v = 'VERIFIED' if red else 'NOT-REPRODUCED'\n"
        "b = {'exitCode': int(red), 'timedOut': False,\n"
        " 'outputTail': '1 failed in 0.01s' if red else '1 passed in 0.01s'}\n"
        "h = {'exitCode': 0, 'timedOut': False, 'outputTail': '1 passed in 0.01s'}\n"
        "print(json.dumps({'verdict': v, 'base': b, 'head': h}))\n"
        "sys.exit(0 if red else 1)\n", encoding="utf-8")
    monkeypatch.setenv("KS_REPROCHECK", str(fake))


def _viele(prefix, n):
    return "".join(f"def test_{prefix}_{'x' * 90}_{i:03d}():\n    assert True\n" for i in range(n))


def test_panne_1_lange_liste_mehrere_aufrufe_urteil_gleich(world, tmp_path, monkeypatch, capsys):
    """89 neue Tests in einer Datei duerfen nicht in einem einzigen, zu langen Befehl laufen.
    Gefangener Fehler: Befehlslaenge ueber `CMD_MAX_ZEICHEN` (Windows) - nicht in Pakete geteilt, Urteil je Aufruf verschieden."""
    _paket_fake(tmp_path, monkeypatch)
    sha = head(world, [("tests/test_lang.py", _viele("rot", 89))])
    assert invoke(world, sha, "--json") == 0
    result = json.loads(capsys.readouterr().out)
    calls = [json.loads(line) for line in world[2].read_text().splitlines()]
    assert len(calls) >= 2
    assert all(call["cmd_len"] <= rv.CMD_MAX_ZEICHEN for call in calls)
    pakete = result["files"][0]["pakete"]
    assert sum(len(p["tests"]) for p in pakete) == 89
    assert result["files"][0]["report"]["verdict"] == "VERIFIED"


def test_panne_2_einzelne_zu_lange_id_ist_nicht_pruefbar(world, tmp_path, monkeypatch, capsys):
    """Eine einzelne Test-ID, die allein nicht in einen Befehl passt, ist "nicht pruefbar" (Exit 3).
    Gefangener Fehler: die ID wurde abgeschnitten oder trotzdem gestartet und als gruen/rot gewertet."""
    _paket_fake(tmp_path, monkeypatch)
    name = "test_rot_" + "y" * (rv.CMD_MAX_ZEICHEN + 10)
    sha = head(world, [("tests/test_zulang.py", f"def {name}():\n    assert True\n")])
    assert invoke(world, sha) == 3
    assert "Test-ID zu lang" in capsys.readouterr().out
    assert not world[2].exists()


def test_panne_3_ein_paket_rot_gesamt_rot_aussage_je_test(world, tmp_path, monkeypatch, capsys):
    """Ein rotes Paket unter mehreren gruenen macht die Datei rot, Aussage je Test bleibt erhalten.
    Gefangener Fehler: Paket-Urteile gingen beim Zusammenfassen verloren, das rote Paket ging unter."""
    _paket_fake(tmp_path, monkeypatch)
    # Only the LAST sorted test is named test_rot..., so exactly one package is red.
    src = _viele("a", 60) + "def test_rot_ende():\n    assert True\n"
    sha = head(world, [("tests/test_eins_rot.py", src)])
    assert invoke(world, sha, "--json") == 0
    entry = json.loads(capsys.readouterr().out)["files"][0]
    verdicts = [p["verdict"] for p in entry["pakete"]]
    assert len(verdicts) >= 2 and verdicts.count("VERIFIED") == 1
    assert "NOT-REPRODUCED" in verdicts
    assert "test_rot_ende" in entry["tests"]
    assert sorted(t for p in entry["pakete"] for t in p["tests"]) == entry["tests"]
