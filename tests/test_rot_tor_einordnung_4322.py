"""#4322: acceptance examples 1–11, before production changes (Verify RED).

Only external reprocheck/pytest/transport boundaries are doubled; Git and the
checker, gate, graph nodes, escalation and landing control flow remain real.
Nearest tests and unique faults: see each test's docstring and final report.
No Node, network or model calls. All files live in tmp_path.
"""

import contextlib
import importlib
import io
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import rot_vor_gruen as rv
from scripts.start_hilfe import verborgen_kwargs

# Required solely to opt out of conftest's automatic gate replacement; this
# file supplies its own reprocheck boundary and never invokes real Node/npx.
pytestmark = [
    pytest.mark.rot_tor_echt,
    pytest.mark.schwer(
        warum_nicht_leichter=("Echte Wegwerf-Git-Repos und echte Aufrufe von rot_vor_gruen/rot_tor pruefen die "
                              "Einordnung; gefaelschte Prozessgrenzen waeren schein-gruen."),
        zustaendig="#4322",
    ),
]

# H6: 60 s from the existing world fixture, not a production pipeline limit.
# Only tiny local Git children; a hung child makes the test fail.
CHILD_TIMEOUT_S = 60
TEST = "tests/test_red.py"
NODE = TEST + "::test_bug"
SOURCE = "def test_bug():\n    assert True\n"


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True,
        text=True, encoding="utf-8", stdin=subprocess.DEVNULL,
        timeout=CHILD_TIMEOUT_S, **verborgen_kwargs(),
    ).stdout.strip()


def put(repo, path, text=SOURCE):
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def commit(w, files=None, *, code=True, message="head"):
    if code:
        put(w.repo, "app.py", "value = 1\n")
    for path, text in (files or {}).items():
        put(w.repo, path, text)
    git(w.repo, "add", ".")
    git(w.repo, "commit", "-qm", message)
    return git(w.repo, "rev-parse", "HEAD")


def report(verdict="VERIFIED", base_exit=1, base_tail="1 failed in 0.20s",
           head_exit=0, head_tail="1 passed in 0.18s"):
    return {"verdict": verdict,
            "base": {"exitCode": base_exit, "timedOut": False, "outputTail": base_tail},
            "head": {"exitCode": head_exit, "timedOut": False, "outputTail": head_tail}}


@pytest.fixture
def world(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "user.name", "Test")
    git(repo, "config", "user.email", "test@example.invalid")
    git(repo, "config", "commit.gpgsign", "false")
    git(repo, "config", "core.hooksPath", str(tmp_path / "no-hooks"))
    put(repo, "app.py", "value = 0\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "base")
    base = git(repo, "rev-parse", "HEAD")
    git(repo, "update-ref", "refs/remotes/origin/main", base)
    fake = tmp_path / "reprocheck.py"
    fake.write_text("# In-process external-program double.\n", encoding="utf-8")
    monkeypatch.setenv("KS_REPROCHECK", str(fake))
    log = tmp_path / "calls.jsonl"
    log.write_text("", encoding="utf-8")
    w = SimpleNamespace(repo=repo, base=base, log=log, payload=report(), calls=[])

    def run(argv, cwd):
        if argv[:2] == [sys.executable, str(fake.resolve())]:
            w.calls.append(list(argv))
            with log.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps({"args": argv}) + "\n")
            raw = w.payload if isinstance(w.payload, str) else json.dumps(w.payload)
            rc = 0 if isinstance(w.payload, dict) and w.payload.get("verdict") == "VERIFIED" else 1
            return subprocess.CompletedProcess(argv, rc, raw, "")
        # Fail loudly if product accidentally bypasses KS_REPROCHECK.
        assert argv[0] == "git", f"Unexpected external program: {argv}"
        return subprocess.run(
            argv, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True,
            text=True, encoding="utf-8", timeout=CHILD_TIMEOUT_S,
            **verborgen_kwargs(),
        )

    monkeypatch.setattr(rv, "_run", run)
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    tor = importlib.import_module("rot_tor")
    w.tor = tor
    w.checker_reports = []

    def gate_run(argv, cwd):
        if argv[0] == "git":
            return run(argv, cwd)
        assert Path(argv[1]).name == "rot_vor_gruen.py", argv
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = rv.main(argv[2:])
        w.checker_reports.append(json.loads(out.getvalue()))
        return subprocess.CompletedProcess(argv, rc, out.getvalue(), "")

    # V1: main() in-process, not an extra Python child for every gate call.
    monkeypatch.setattr(tor, "_run", gate_run)
    return w


def invoke(w, head="HEAD"):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = rv.main(["--repo", str(w.repo), "--base", w.base,
                      "--head", head, "--json"])
    data = json.loads(out.getvalue())
    assert data["exit_code"] == rc
    return rc, data


def gate(w):
    return w.tor.rot_tor_pruefen(w.repo, w.base, "HEAD")


def red_head(w):
    w.payload = report("STILL-FAILING", head_exit=1,
                       head_tail=f"FAILED {NODE}\n1 failed in 0.18s")
    commit(w, {TEST: SOURCE})


def test_b1_basis_exit4_kurzzeile_gilt_als_rot(world):
    """B1; nearest: test_base_exit_four_requires_collection_error_for_exact_file.
    Unique fault: valid short ERROR line is rejected after header truncation.
    """
    w = world
    w.payload = report(base_exit=4, base_tail=f"ERROR {TEST}\n1 error in 0.20s")
    commit(w, {TEST: SOURCE})
    rc, data = invoke(w)
    assert rc == 0, data
    assert "VERIFIED" in data["message"]
    assert len(w.calls) == 1


@pytest.mark.parametrize("tail", [
    f"ERROR: found no collectors for {NODE}\n1 error in 0.20s",
    "ERROR tests/test_other.py\n1 error in 0.20s",
    f"ERROR {TEST}.extra\n1 error in 0.20s",
])
def test_b2_aufruffehler_bleibt_exit3(world, tail):
    """B2; nearest: exact-file collection guard; adds actionable error wording."""
    w = world
    w.payload = report(base_exit=4, base_tail=tail)
    commit(w, {TEST: SOURCE})
    rc, text = gate(w)
    assert rc == 3, text
    assert TEST in text
    assert "Basis Exit 4" in text
    assert "kein Sammelfehler dieser Datei" in text


def test_b3_kopf_rot_ist_baumangel(world):
    """B3; nearest: test_uncheckable_never_green uses contradictory HEAD=0.
    Unique fault: a genuinely failed HEAD is classified as infrastructure.
    """
    w = world
    red_head(w)
    rc, text = gate(w)
    data = w.checker_reports[-1]
    assert (rc, data.get("art")) == (2, "kopf-rot"), (text, data)
    assert text.startswith("Bau-Mangel (kopf-rot)")
    assert NODE in text
    assert w.payload["head"]["outputTail"] in text
    assert "Infrastruktur" not in text
    assert "Verhaltensgleich" not in text


def landen_setup(monkeypatch, repo):
    # Same entry seam as test_rot_tor.test_landen_aborts_before_push_and_merge.
    ts = importlib.import_module("ticket_sitzung")
    args = SimpleNamespace(nr="4322", beispiele_hans_go=None, nur_pruefen=False,
                           tests=[], papier=False, zustand=[])
    events = []
    monkeypatch.setattr(ts, "_landeordner_suchen", lambda *a: repo)
    monkeypatch.setattr(ts, "_landeordner_pruefen", lambda *a: "ticket/4322-rot")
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
        pytest.fail("push/PR/merge reached despite red HEAD")

    for name in ("_abschluss_baustein", "_pr_lesen", "_offene_prs_nachziehen",
                 "_pr_landen_mit_vortest"):
        monkeypatch.setattr(ts, name, forbidden)
    return ts, args, events


def test_b4_kopf_rot_fuehrt_zu_test_rot(world, monkeypatch, capsys):
    """B4; nearest: graph_rejects_missing_red_proof mocks away real classification.
    Unique fault: real HEAD-red report routes to terminal infrastructure.
    """
    w = world
    red_head(w)
    graph = importlib.import_module("graph_prototype_w_graph2")
    esk = importlib.import_module("eskalation")
    monkeypatch.setattr(graph, "arbeits_wurzel", lambda state: str(w.repo))
    monkeypatch.setattr(graph, "_current_head_sha", lambda repo: "HEAD")
    proc = SimpleNamespace(**vars(subprocess))
    proc.run = lambda *a, **kw: subprocess.CompletedProcess([], 0, "1 passed\n", "")
    monkeypatch.setattr(graph, "subprocess", proc)
    monkeypatch.setattr(graph, "_check_test_gate", lambda state: (False, "HEAD rot"))
    state = {"welle_id": "TEST-4322", "test_path": "tests", "build_returncode": 0,
             "eskalation_aktiv": True}
    state.update(graph.test_node(state))
    # Drive both consumers even on RED, so landing is not hidden by first assert.
    decision = esk.classify(state, quelle="test")
    result = graph.eskalation_node(state)
    ts, args, events = landen_setup(monkeypatch, w.repo)
    landing_rc = ts.cmd_landen(args)
    stderr = capsys.readouterr().err
    assert state["rot_tor_exit"] == 2, state
    assert decision == esk.Situation.TEST_ROT
    assert result["naechstes_ziel"] == "bauen", result
    assert "PRUEF_INFRA_ROT_TOR" not in str(result)
    assert landing_rc == 2
    assert events == ["rebase"]
    assert "ABBRUCH: Rot-Tor:" in stderr
    assert "Bau-Mangel (kopf-rot)" in stderr


def test_b5_sicherungskopie_frueh_abgelehnt(world):
    """B5; nearest: explicit_existing_test_rejected_before_reprocheck.
    Unique fault: backup files start expensive reprocheck instead of rejection.
    """
    w = world
    commit(w, {"scripts/x.prev.py": "value = 1\n", "tests/test_y.prev.py": SOURCE})
    rc, text = gate(w)
    assert (rc, w.checker_reports[-1].get("art")) == (2, "sicherungskopie"), text
    assert "scripts/x.prev.py" in text and "tests/test_y.prev.py" in text
    assert "Verhaltensgleich" not in text
    assert w.log.read_text(encoding="utf-8") == ""


def backup_base(w):
    # Different test identity/source: this is a deletion, not Git's inferred
    # rename of an unchanged test (the unrelated #4260 behaviour).
    put(w.repo, "tests/test_y.prev.py", "def test_old_backup():\n    assert 7 == 7\n")
    git(w.repo, "add", ".")
    git(w.repo, "commit", "-qm", "backup on base")
    w.base = git(w.repo, "rev-parse", "HEAD")
    git(w.repo, "rm", "tests/test_y.prev.py")


def test_b6_loeschung_sicherungskopie_ohne_meldung(world):
    """B6; nearest: discover deleted-file guard; deletion is not a backup defect."""
    w = world
    backup_base(w)
    commit(w, {TEST: SOURCE})
    rc, data = invoke(w)
    assert rc == 0, data
    assert "VERIFIED" in data["message"]
    assert data.get("art") != "sicherungskopie"
    assert "sicherungskopie" not in data["message"].lower()
    assert len(w.calls) == 1
    assert w.calls[0][w.calls[0].index("--test-file") + 1] == TEST


def test_b7_uebersprungen_mit_grund_und_weg(world):
    """B7; nearest: verified_requires_executed_green_head only checks rejection.
    Unique fault: mixed passed/skipped has no environment diagnosis or recovery.
    """
    w = world
    w.payload = report(head_tail="1 passed, 3 skipped in 0.5s")
    commit(w, {TEST: SOURCE})
    rc, text = gate(w)
    esk = importlib.import_module("eskalation")
    state = w.tor.rot_tor_graph(w.repo, "HEAD", {
        "test_returncode": 0, "test_output_tail": [], "build_returncode": 0})
    assert esk.classify(state, quelle="test") == esk.Situation.PRUEF_INFRA_ROT_TOR
    assert (rc, w.checker_reports[-1].get("art")) == (3, "kopf-uebersprungen"), text
    assert not text.startswith("Infrastruktur")
    assert "3 übersprungen" in text
    assert "mögliche Ursache" in text and "Umgebungs-Variable" in text
    assert "KS_COCKPIT_BROWSER" in text
    assert "setzen" in text
    assert "graph_starter.py --von test" in text or "ticket_sitzung.py landen" in text
    assert text in "\n".join(state["test_output_tail"])


def test_b8_cockpit_variablen_erreichen_lauf(tmp_path, monkeypatch):
    """B8; nearest: m2_erw_zulassungsliste covers telemetry, not cockpit names.
    Unique fault: session browser paths are dropped at the child boundary.
    """
    gs = importlib.import_module("scripts.graph_starter")
    names = {"KS_COCKPIT_GLANCE_EXE": "attrappe-glance.exe",
             "KS_COCKPIT_BROWSER": "attrappe-browser.exe"}
    for name in gs._STEUER_ENV:
        monkeypatch.delenv(name, raising=False)
    for name, value in names.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("KS_COCKPIT_ORDNER", "attrappe-ordner")
    monkeypatch.setenv("KS_COCKPIT_KEY", "ATTRAPPE_KEIN_ZUGANGSDATUM")
    log_path = str(tmp_path / "start.log")
    Path(log_path).write_text("start evidence\n", encoding="utf-8")
    commands = []

    def popen(argv, **kwargs):
        commands.append(argv)
        return SimpleNamespace(pid=4322, poll=lambda: None)

    proc = SimpleNamespace(**vars(subprocess))
    proc.Popen = popen
    monkeypatch.setattr(gs, "subprocess", proc)
    monkeypatch.setattr(gs, "_lauf_python", lambda python: python)
    monkeypatch.setattr(gs, "_schonfrist_warten_auf_erste_meldung", lambda *a: False)
    monkeypatch.setattr(gs, "_pk", lambda: SimpleNamespace(
        _pid_start_time_iso=lambda pid: "2000-01-01T00:00:00+00:00"))
    # Exercise transport command generation without creating any live process.
    gs._starte_lauf_posix(["attrappe-graph.py"], sys.executable, log_path)
    data = json.loads(Path(gs._env_datei_pfad(log_path)).read_text(encoding="utf-8"))
    assert data["env"] == names, data
    for name in names:
        monkeypatch.delenv(name)
    # Child writes directly to os.environ; register undo for every affected name.
    for name in gs._SDK_TRACING_SCHALTER:
        if name in gs.os.environ:
            monkeypatch.setenv(name, gs.os.environ[name])
    log = io.StringIO()
    taken, _ = gs._kind_umgebung_uebernehmen(log_path, log)
    assert set(taken) == set(names)
    for name, value in names.items():
        assert gs.os.environ[name] == value
        assert name in log.getvalue()
        for im_log in (False, True):
            text = gs._umgebungs_grenze_text(im_log)
            assert name in text and value not in text
        assert all(value not in str(argv) for argv in commands)
        assert value not in log.getvalue()
    assert len(commands) == 1


@pytest.mark.parametrize("payload", [
    report("STILL-FAILING", head_exit=0), report("ERROR"), "not JSON",
])
def test_b9_kein_stilles_gruen(world, payload):
    """B9; nearest: uncheckable_never_green; preserve fail-closed gate consumer."""
    w = world
    w.payload = payload
    commit(w, {TEST: SOURCE})
    rc, text = gate(w)
    assert rc == 3, text
    assert "Infrastruktur: nicht pruefbar" in text
    assert len(w.calls) == 1


@pytest.mark.parametrize("paper_exemption", [False, True])
def test_b10_nur_tests_sicherungskopie(world, paper_exemption):
    """B10; nearest: non_program_diff_is_loudly_not_applicable lacks backups.
    Unique fault: tests-only and Verhaltensgleich shortcuts hide backup files.
    """
    w = world
    files = {"tests/test_y.prev.py": SOURCE}
    if paper_exemption:
        files["docs/note.md"] = "paper\n"
    commit(w, files, code=False, message=(
        "head\n\nVerhaltensgleich: nur Papier" if paper_exemption else "head"))
    rc, text = gate(w)
    # Same-test deletion counterexample is executed before checking RED add.
    old_reports = list(w.checker_reports)
    w.base = git(w.repo, "rev-parse", "HEAD")
    git(w.repo, "rm", "tests/test_y.prev.py")
    commit(w, code=False, message="delete backup only")
    delete_rc, delete_text = gate(w)
    assert delete_rc == 0, delete_text
    assert "sicherungskopie" not in delete_text.lower()
    assert w.log.read_text(encoding="utf-8") == ""
    assert rc == 2, text
    assert old_reports and old_reports[-1].get("art") == "sicherungskopie"
    assert "tests/test_y.prev.py" in text
    assert "Verhaltensgleich" not in text


def test_b11_skip_grund_aus_rs_zeile(world):
    """B11; nearest: verified_requires_executed_green_head lacks skip reason/-rfEs.
    Unique fault: real skip reason is lost, and command never requests it.
    """
    w = world
    skip = "SKIPPED [3] tests/test_seite.py:12: bewusst: nur mit KS_COCKPIT_BROWSER"
    w.payload = report(head_tail=skip + "\n1 passed, 3 skipped in 0.5s")
    commit(w, {TEST: SOURCE})
    rc, text = gate(w)
    argv = w.calls[0]
    command = argv[argv.index("--cmd") + 1]
    assert "-rfEs" in command.split(), command
    assert command.index("-rfEs") < command.index(NODE)
    assert (rc, w.checker_reports[-1].get("art")) == (3, "kopf-uebersprungen"), text
    assert skip in text
    assert "mögliche Ursache" not in text


def test_nur_tests_sicherungskopie_erreicht_fruehpruefung(world):
    """B10 entry-path guard; nearest: non_program_diff_is_loudly_not_applicable.
    Unique fault: rot_tor_pruefen does not even call RVG for tests-only backup.
    """
    w = world
    commit(w, {"tests/test_y.prev.py": SOURCE}, code=False)
    rc, text = gate(w)
    assert len(w.checker_reports) == 1, (rc, text, "RVG bypassed")
    assert w.checker_reports[0].get("art") == "sicherungskopie"
    assert rc == 2, text
    assert "tests/test_y.prev.py" in text
    assert w.log.read_text(encoding="utf-8") == ""
