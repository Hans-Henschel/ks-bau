"""#3236: gate consumers must reject green tests without a red base proof.

Nearest existing test: test_rot_vor_gruen.test_only_green_new_tests_rejected.
Only this file catches a missing graph/landing call and the subprocess contract.
V5: load probe is left to the delegator's controlled landing, not spawned here.
"""

import importlib
import json
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from scripts.start_hilfe import verborgen_kwargs

pytestmark = [pytest.mark.rot_tor_echt, pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 1 wird am echten Rot-Pruefer nachgewiesen (git-Worktrees und reprocheck ueber Node); das geht nicht ohne Kindprozesse",
    zustaendig="#3236",
)]


# B'4: die Beispiel-Welt ersetzt ebenfalls das Tor. Die gemeinsame autouse-
# Isolation kann beim Rueckbau deren Stub stehen lassen; hier muss ausdruecklich
# das echte Tor laufen, nicht ein gruener Stub eines vorherigen Tests (H4/V7).
with pytest.MonkeyPatch.context() as _import_patch:
    from pathlib import Path
    _import_patch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    _ECHTES_ROT_TOR = importlib.import_module("rot_tor").rot_tor_pruefen


@pytest.fixture
def tor(monkeypatch):
    # Canonical import also used by the local imports at both consumer seams.
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    modul = importlib.import_module("rot_tor")
    monkeypatch.setattr(modul, "rot_tor_pruefen", _ECHTES_ROT_TOR)
    return modul


def _git(repo, *args):
    # H6: 60 s for tiny local Git operations; a hang fails this test.
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True,
        text=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=60,
        **verborgen_kwargs(),
    ).stdout.strip()


@pytest.mark.schwer(
    warum_nicht_leichter="Real Git, real checker and reprocheck prove example 1 at the process boundary.",
    zustaendig="#3236",
)
@pytest.mark.parametrize("consumer,changed_file", [
    ("direct", "app.py"), ("graph", "app.py"), ("landen", "app.py"),
    ("direct", "notes.txt"),
])
def test_real_green_new_test_is_rejected(tor, tmp_path, monkeypatch, capsys, consumer, changed_file):
    if not shutil.which("node") or not shutil.which("npx"):
        pytest.skip("Beispiel 1 nicht pruefbar: Node/npx fuer reprocheck fehlt")
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@example.invalid")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / changed_file).write_text("value = 0\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "base")
    base = _git(repo, "rev-parse", "HEAD")
    _git(repo, "update-ref", "refs/remotes/origin/main", base)
    (repo / changed_file).write_text("value = 1\n", encoding="utf-8")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_green.py").write_text(
        "def test_safe():\n    assert True\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "head")
    # No outer stopwatch: the checker owns the reprocheck phase limit.
    if consumer == "direct":
        code, message = tor.rot_tor_pruefen(repo, base, "HEAD")
    elif consumer == "graph":
        graph = importlib.import_module("graph_prototype_w_graph2")
        monkeypatch.setattr(graph, "arbeits_wurzel", lambda state: str(repo))
        result = graph.test_node({"welle_id": "TEST-ROT-TOR", "test_path": "tests"})
        code, message = result["test_returncode"], "\n".join(result["test_output_tail"])
    else:
        ts, args, events = _landen_setup(monkeypatch, repo)
        code = ts.cmd_landen(args)
        message = capsys.readouterr().err
        assert events == ["rebase"]
    if code == 3 and any(text in message for text in (
            "node/npx fehlt", "braucht Node >= 20", "reprocheck fehlt")):
        pytest.skip("Beispiel 1: reprocheck nicht verfuegbar: " + message)
    assert code == 2, message
    assert "nicht rot auf der Basis" in message
    assert "tests/test_green.py::test_safe" in message


@pytest.mark.parametrize("code", [0, 2, 3])
def test_checker_exit_and_merge_base_contract(tor, monkeypatch, tmp_path, code):
    calls = []

    def run(argv, repo):
        calls.append((argv, repo))
        if argv[:2] == ["git", "merge-base"]:
            return subprocess.CompletedProcess(argv, 0, "fork-sha\n", "")
        if argv[:2] == ["git", "diff"]:
            return subprocess.CompletedProcess(argv, 0, "scripts/app.py\0", "")
        return subprocess.CompletedProcess(argv, code, json.dumps(
            {"exit_code": code, "message": "checker message"}), "")

    monkeypatch.setattr(tor, "_run", run)
    rc, message = tor.rot_tor_pruefen(tmp_path, "origin/main", "built-head")
    assert rc == code
    assert "checker message" in message
    assert calls[0][0] == ["git", "merge-base", "origin/main", "built-head"]
    argv = calls[2][0]
    assert argv[argv.index("--base") + 1] == "fork-sha"
    assert argv[argv.index("--head") + 1] == "built-head"
    assert "--json" in argv


@pytest.mark.parametrize("code,stdout", [
    (17, "unknown"), (-9, "signal"), (0, "invalid JSON"),
    (0, '{"exit_code":2,"message":"contradiction"}'),
    (0, '[]'), (0, '{"exit_code":0,"message":""}'),
])
def test_unknown_or_broken_checker_never_green(tor, monkeypatch, tmp_path, code, stdout):
    replies = iter([subprocess.CompletedProcess([], 0, "fork\n", ""),
                    subprocess.CompletedProcess([], 0, "app.py\0", ""),
                    subprocess.CompletedProcess([], code, stdout, "diagnostic")])
    monkeypatch.setattr(tor, "_run", lambda *a: next(replies))
    rc, message = tor.rot_tor_pruefen(tmp_path, "origin/main", "HEAD")
    assert rc == 3
    assert "Infrastruktur: nicht pruefbar" in message


def test_git_failure_never_launches_checker(tor, monkeypatch, tmp_path):
    calls = []

    def run(*args):
        calls.append(args)
        return subprocess.CompletedProcess([], 128, "", "missing origin/main")

    monkeypatch.setattr(tor, "_run", run)
    rc, message = tor.rot_tor_pruefen(tmp_path, "origin/main", "HEAD")
    assert rc == 3
    assert "missing origin/main" in message
    assert len(calls) == 1


@pytest.mark.parametrize("files", ["AGENTS.md\0regeln/x.md\0",
                                   "tests/test_new.py\0docs/example.py\0"])
def test_non_program_diff_is_loudly_not_applicable(tor, monkeypatch, tmp_path, files):
    calls = []

    def run(argv, repo):
        calls.append(argv)
        assert argv[0] == "git", "checker must not run for paper/test-only changes"
        return subprocess.CompletedProcess(argv, 0, "fork\n" if argv[1] == "merge-base" else files, "")

    monkeypatch.setattr(tor, "_run", run)
    assert tor.rot_tor_pruefen(tmp_path, "origin/main", "HEAD") == (
        0, "Rot-Tor: nur Papier (.md) geändert, nicht anwendbar")
    assert len(calls) == 2


@pytest.mark.parametrize("file", [".github/workflows/check.yml", "pyproject.toml",
                                  "_runtime/x.json", "Dockerfile"])
def test_non_paper_change_requires_red_proof(tor, tmp_path, file):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@example.invalid")
    _git(repo, "config", "commit.gpgsign", "false")
    _git(repo, "commit", "--allow-empty", "-qm", "base")
    base = _git(repo, "rev-parse", "HEAD")
    target = repo / file
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("# changed behaviour\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "head")
    code, message = tor.rot_tor_pruefen(repo, base, "HEAD")
    assert code == 2, message
    assert "kein neuer Test" in message
    assert "Verhaltensgleich: <Grund>" in message


def test_diff_failure_is_not_green(tor, monkeypatch, tmp_path):
    replies = iter([subprocess.CompletedProcess([], 0, "fork\n", ""),
                    subprocess.CompletedProcess([], 128, "", "bad head")])
    monkeypatch.setattr(tor, "_run", lambda *a: next(replies))
    code, message = tor.rot_tor_pruefen(tmp_path, "origin/main", "HEAD")
    assert code == 3
    assert "bad head" in message


@pytest.mark.parametrize("code,message", [(2, "kein neuer Test"), (3, "nicht pruefbar: Node fehlt")])
def test_rejection_help_and_single_prefix(tor, monkeypatch, tmp_path, code, message):
    replies = iter([subprocess.CompletedProcess([], 0, "fork\n", ""),
                    subprocess.CompletedProcess([], 0, "app.py\0", ""),
                    subprocess.CompletedProcess([], code, json.dumps(
                        {"exit_code": code, "message": message}), "")])
    monkeypatch.setattr(tor, "_run", lambda *a: next(replies))
    rc, text = tor.rot_tor_pruefen(tmp_path, "origin/main", "HEAD")
    assert rc == code
    if code == 2:
        assert "Verhaltensgleich: <Grund>" in text
        assert "Commit-Nachricht" in text
    else:
        assert text.count("nicht pruefbar") == 1


def test_missing_process_is_infrastructure(tor, monkeypatch, tmp_path):
    def run(*args):
        raise FileNotFoundError("git missing")

    monkeypatch.setattr(tor, "_run", run)
    assert tor.rot_tor_pruefen(tmp_path, "origin/main", "HEAD") == (
        3, "Infrastruktur: nicht pruefbar: git missing")


@pytest.mark.parametrize("code,message", [
    (2, "nicht rot auf der Basis: tests/test_new.py::test_new"),
    (2, "kein neuer Test"),
    (3, "Infrastruktur: nicht pruefbar: reprocheck fehlt"),
    (0, "VERIFIED"),
])
def test_graph_rejects_missing_red_proof(tor, monkeypatch, tmp_path, capsys, code, message):
    graph = importlib.import_module("graph_prototype_w_graph2")
    escalation = importlib.import_module("eskalation")
    monkeypatch.setattr(graph, "arbeits_wurzel", lambda state: str(tmp_path))
    monkeypatch.setattr(graph, "_current_head_sha", lambda repo: "built-head")
    monkeypatch.setattr(graph.subprocess, "run", lambda *a, **kw:
                        subprocess.CompletedProcess([], 0, "1 passed\n", ""))
    calls = []

    def check(repo, base, head):
        calls.append((repo, base, head))
        return code, message

    monkeypatch.setattr(tor, "rot_tor_pruefen", check)
    state = graph.test_node({"welle_id": "TEST-ROT-TOR", "test_path": "tests"})
    assert state["test_returncode"] == code
    assert state["test_commit_sha"] == "built-head"
    assert calls == [(str(tmp_path), "origin/main", "built-head")]
    if code:
        assert message in "\n".join(state["test_output_tail"])
        assert message in capsys.readouterr().err
        situation = (escalation.Situation.PRUEF_INFRA_ROT_TOR if code == 3
                     else escalation.Situation.TEST_ROT)
        assert escalation.classify(state, quelle="test") == situation
    assert state["rot_tor_exit"] == code


def test_infrastructure_stops_instead_of_rebuilding(tor, monkeypatch):
    graph = importlib.import_module("graph_prototype_w_graph2")
    escalation = importlib.import_module("eskalation")
    assert "rot_tor_exit" in graph.GraphState.__annotations__
    monkeypatch.setattr(tor, "rot_tor_pruefen", lambda *a: (3, "Infrastruktur: nicht pruefbar: Node fehlt"))
    state = tor.rot_tor_graph("repo", "head", {
        "test_returncode": 0, "test_output_tail": ["1 passed"],
        "build_returncode": 0,
    })
    decision = escalation.entscheide(state, quelle="test")
    assert decision.situation == escalation.Situation.PRUEF_INFRA_ROT_TOR
    assert decision.abbruch is True
    assert decision.ziel == "ende"
    assert "PRUEF_INFRA_ROT_TOR" in decision.grund
    # A fresh successful run explicitly clears the previous failure marker.
    monkeypatch.setattr(tor, "rot_tor_pruefen", lambda *a: (0, "VERIFIED"))
    state.update(tor.rot_tor_graph("repo", "head", {
        "test_returncode": 0, "test_output_tail": ["1 passed"],
    }))
    assert escalation.classify(state, quelle="test") == escalation.Situation.GRUEN


def test_graph_preserves_existing_red_test(tor, monkeypatch):
    def forbidden(*args):
        pytest.fail("Rot-Tor must not hide an already red pytest run")

    monkeypatch.setattr(tor, "rot_tor_pruefen", forbidden)
    result = {"test_returncode": 1, "test_output_tail": ["failed"]}
    assert tor.rot_tor_graph("repo", "head", result) == {**result, "rot_tor_exit": None}


def test_infrastructure_marker_reaches_real_graph_escalation(tor, monkeypatch, tmp_path):
    # Nearest test: test_infrastructure_stops_instead_of_rebuilding; only this
    # catches a missing GraphState channel dropping the marker between nodes.
    graph = importlib.import_module("graph_prototype_w_graph2")
    monkeypatch.setattr(graph, "arbeits_wurzel", lambda state: str(tmp_path))
    monkeypatch.setattr(graph, "_current_head_sha", lambda repo: "built-head")
    monkeypatch.setattr(graph.subprocess, "run", lambda *a, **kw:
                        subprocess.CompletedProcess([], 0, "1 passed\n", ""))
    monkeypatch.setattr(tor, "rot_tor_pruefen", lambda *a: (3, "Infrastruktur: nicht pruefbar: Node fehlt"))
    monkeypatch.setattr(graph, "_check_test_gate", lambda state: (False, "Rot-Tor nicht pruefbar"))
    builder = graph.StateGraph(graph.GraphState)
    builder.add_node("test", graph.test_node)
    builder.add_node("escalate", graph.eskalation_node)
    builder.set_entry_point("test")
    builder.add_edge("test", "escalate")
    builder.add_edge("escalate", graph.END)
    result = builder.compile().invoke({
        "welle_id": "TEST-ROT-TOR", "test_path": "tests", "build_returncode": 0,
        "eskalation_aktiv": True,
    })
    assert result["rot_tor_exit"] == 3
    assert result["naechstes_ziel"] == "ende"
    assert "PRUEF_INFRA_ROT_TOR" in result["abbruch_grund"]
    assert result["eskalation_log"][-1]["abbruch"] is True
    assert graph._abbruch_anlass("PRUEF_INFRA_ROT_TOR", result["abbruch_grund"]) == "werkzeug_ausfall"


def test_project_graph_path_excludes_red_proof(tor, monkeypatch, tmp_path, capsys):
    graph = importlib.import_module("graph_prototype_w_graph2")
    (tmp_path / "ks-projekt.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(graph, "arbeits_wurzel", lambda state: str(tmp_path))
    monkeypatch.setattr(graph, "_current_head_sha", lambda repo: "built-head")
    monkeypatch.setattr(graph, "_test_node_projekt", lambda *a: {
        "test_returncode": 0, "test_output_tail": ["project green"],
        "test_commit_sha": "built-head", "test_beleg_art": "exit-code"})
    monkeypatch.setattr(tor, "rot_tor_pruefen", lambda *a: pytest.fail("Fremd-Projekt called gate"))
    result = graph.test_node({"welle_id": "TEST-ROT-TOR", "test_path": "tests"})
    assert result["test_returncode"] == 0
    assert "Rot-Tor: Fremd-Projekt, nicht im Umfang (nur pytest im KS-Repo)" in capsys.readouterr().err
    assert result["test_beleg_art"] == "exit-code"


def _landen_setup(monkeypatch, tmp_path):
    ts = importlib.import_module("ticket_sitzung")
    # B'4: diese Bestandsfaelle pruefen den Alt-/Fremd-Weg, nicht den lokalen ks-bau-Klon.
    monkeypatch.setattr(ts, "_ist_ks_bau_ordner", lambda o: False)
    events = []
    args = SimpleNamespace(nr="3388", beispiele_hans_go=None, nur_pruefen=False,
                           tests=[], papier=False, zustand=[])
    monkeypatch.setattr(ts, "_landeordner_suchen", lambda *a: tmp_path)
    monkeypatch.setattr(ts, "_landeordner_pruefen", lambda *a: "ticket/3388-rot-tor")
    monkeypatch.setattr(ts, "_ticket_lage", lambda *a: (False, 0))
    monkeypatch.setattr(ts, "_zustand_optionen", lambda *a: {})

    def reihe(args, ordner, zweig, nr, steuer, stand, **kwargs):
        yield ts.FORM_ENDE
        events.append("rebase")
        stand.update(konflikt=False, zaehler=1, uebergabe="handover")

    monkeypatch.setattr(ts, "_pruefreihe", reihe)
    monkeypatch.setattr(ts, "_papiere_landen", lambda *a: None)
    monkeypatch.setattr(ts, "_ersatz_landen", lambda *a: [])
    monkeypatch.setattr(ts, "_landestand_mangel", lambda *a: (None, False))

    def forbidden(*args, **kwargs):
        pytest.fail("PR/push/merge reached despite red gate")

    for name in ("_abschluss_baustein", "_pr_lesen", "_offene_prs_nachziehen",
                 "_pr_landen_mit_vortest"):
        monkeypatch.setattr(ts, name, forbidden)
    return ts, args, events


@pytest.mark.parametrize("code", [2, 3])
def test_landen_aborts_before_push_and_merge(tor, monkeypatch, tmp_path, capsys, code):
    ts, args, events = _landen_setup(monkeypatch, tmp_path)

    def check(repo, base, head):
        assert events == ["rebase"]
        assert (repo, base, head) == (tmp_path, "origin/main", "HEAD")
        events.append("gate")
        return code, "nicht rot auf der Basis" if code == 2 else "Infrastruktur: nicht pruefbar"

    monkeypatch.setattr(tor, "rot_tor_pruefen", check)
    assert ts.cmd_landen(args) == code
    assert events == ["rebase", "gate"]
    output = capsys.readouterr().err
    assert "ABBRUCH: Rot-Tor:" in output
    assert ("nicht rot auf der Basis" if code == 2 else "nicht pruefbar") in output


def test_foreign_landen_does_not_call_red_gate(tor, monkeypatch, tmp_path, capsys):
    ts, args, events = _landen_setup(monkeypatch, tmp_path)

    def lage(wm, ordner, nr, stand):
        stand["projekt"] = "foreign"
        return False, 0

    monkeypatch.setattr(ts, "_ticket_lage", lage)
    monkeypatch.setattr(ts, "_fremd_orte", lambda *a: (tmp_path, tmp_path))
    monkeypatch.setattr(ts, "_projekt_repo_erreichbar", lambda *a: None)
    monkeypatch.setattr(ts, "_bau_repo", lambda: "ticket-repo")
    monkeypatch.setattr(ts, "_repo_von", lambda *a: "foreign-repo")
    monkeypatch.setattr(tor, "rot_tor_pruefen", lambda *a: pytest.fail("foreign gate called"))

    class BeforePush(Exception):
        pass

    def before_push(*a):
        raise BeforePush

    monkeypatch.setattr(ts, "_abschluss_baustein", before_push)
    with pytest.raises(BeforePush):
        ts.cmd_landen(args)
    assert events == ["rebase"]
    assert "Rot-Tor: Fremd-Projekt, nicht im Umfang (nur pytest im KS-Repo)" in capsys.readouterr().err


def test_gate_process_is_independent_of_pytest_run_mock(tor, monkeypatch, tmp_path):
    import sys
    monkeypatch.setattr(subprocess, "run", lambda *a, **kw: pytest.fail("pytest mock saw gate process"))
    result = tor._run([sys.executable, "-c", "print('gate process')"], tmp_path)
    assert result.returncode == 0
    assert result.stdout.strip() == "gate process"
