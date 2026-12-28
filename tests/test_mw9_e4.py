"""E4: real main/cmd_run/spawn/Job, private provider and service doubles.
Affected: cli_adapter.py, this file/fixtures/mw9_e4, test_mw9_e1_e3.py,
test_mw9_e2.py, docs/tech/scripts/10b_cli_adapter.md. Read-only dependencies:
job_objekt.py (no destructor, handles survive GC; explicit close is deadly),
lastsicht.py, clean_child_env.py, adapter_puls.py, build.py, mw9_e1 JSONL.
Other changed dependencies: none. Necessity: muss.
V1: fresh interpreters required: self-assignment is irreversible.
V5: load probe is router's landing task, not this bounded worker run.
H6: 10 s cap from existing MW9 replay tests, hung-test safeguard only.
Test limits: real kernel/entry, not real providers, job-free host, other Python
versions or non-Windows. No sleep/poller/real collector; held PID+FILETIME.
"""
import importlib.util
import json
from pathlib import Path
import shlex
import statistics
import subprocess
import sys
import tempfile
import time
import uuid

import pytest
from clean_child_env import clean_child_env
from job_objekt import CREATE_SUSPENDED, Job
from start_hilfe import flags_verborgen, verborgen_kwargs

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "tests/fixtures/mw9_e4"
if sys.platform == "win32":
    _spec = importlib.util.spec_from_file_location("e4_support", FIX / "mw9_e4_support.py")
    win = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(win)
else:
    win = None
pytestmark = [pytest.mark.skipif(sys.platform != "win32", reason=(
    "Windows Job contract; non-Windows behavior is not proved by these tests")),
    pytest.mark.schwer(warum_nicht_leichter="Kernel lifetime requires fresh CLI processes",
                      zustaendig="Ticket #2657")]


class World:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.token = uuid.uuid4().hex
        self.events = {n: win.Event(self.token, n) for n in (
            "created", "continue", "work", "ready", "finish", "release",
            "kind_ready", "enkel_ready", "sammler_ready", "nachbar_ready")}
        self.held = {}
        self.p = None
        self.outer = None
        self.stderr_file = None
        self.stdout_file = None
        self.start_seconds = None

    def retain(self, name):
        if name not in self.held:
            self.held[name] = win.Process(win.load(self.folder, name))
        return self.held[name]

    def neighbor(self):
        p = subprocess.Popen([sys.executable, str(FIX / "tree.py"), str(self.folder),
            self.token, "nachbar", "pi", "0"], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **verborgen_kwargs())
        self.events["nachbar_ready"].wait()
        assert self.retain("nachbar").ident["pid"] == p.pid

    def launch(self, cli="pi", rc=0, outer=False, direct=None, fail=None):
        prompt = self.folder / "prompt.txt"
        prompt.write_text("Offline fixture, keine echte Arbeit.", encoding="utf-8")
        role = self.folder / ".opencode/agent/ks-maschine.md"
        role.parent.mkdir(parents=True, exist_ok=True)
        role.write_text((ROOT / ".opencode/agent/ks-maschine.md").read_text(
            encoding="utf-8"), encoding="utf-8")
        argv = ["run", "--cli", cli, "--model", "fixture/model", "--prompt-file",
                str(prompt), "--timeout", "10", "--workspace-root", str(self.folder),
                "--control-root", str(ROOT)]
        command = [sys.executable, str(ROOT / "scripts/cli_adapter.py"), *argv]
        if direct:
            tail = ([cli, self.token] if direct == "spawn" else argv)
            command = [sys.executable, str(FIX / "direct.py"), direct,
                       str(self.folder), *tail]
        env = clean_child_env()
        env.update({"PYTHONPATH": str(FIX), "PYTHONIOENCODING": "utf-8",
            "HOME": str(self.folder), "USERPROFILE": str(self.folder),
            "KS_TRACE": "0", "KS_VERTEILER": "0",
            "MW9_E4_FOLDER": str(self.folder), "MW9_E4_TOKEN": self.token,
            "KS_FAKE_CLI": str(FIX / "tree.py"),
            "KS_FAKE_CLI_ARGS": shlex.join([str(self.folder), self.token,
                                             "programm", cli, str(rc)])})
        if fail:
            env["MW9_E4_FAIL"] = fail
        self.stdout_file = (self.folder / "stdout.txt").open("w", encoding="utf-8")
        self.stderr_file = (self.folder / "stderr.txt").open("w", encoding="utf-8")
        self.started_at = time.perf_counter()
        self.p = subprocess.Popen(command, cwd=self.folder, env=env,
            stdin=subprocess.DEVNULL, stdout=self.stdout_file, stderr=self.stderr_file,
            creationflags=flags_verborgen(CREATE_SUSPENDED if outer else 0))
        win.save(self.folder, "adapter", win.identity(self.p.pid))
        self.retain("adapter")
        if outer:
            # Same ordering as build.run_adapter; outer job stays open at oracle.
            import psutil
            self.outer = Job()
            self.outer.zuweisen(self.p.pid)
            psutil.Process(self.p.pid).resume()

    def created(self, work=True):
        self.events["created"].wait()
        self.start_seconds = time.perf_counter() - self.started_at
        self.retain("created")
        self.retain("sammler")
        if work:
            self.events["continue"].set()
            self.events["work"].set()
            self.events["ready"].wait()
            for name in ("programm", "kind", "enkel"):
                self.retain(name)

    def end(self, ending):
        if ending == "hard":
            self.retain("adapter").kill()  # ONLY adapter; descendants are oracle.
        else:
            self.events["finish"].set()
        return self.p.wait(timeout=win.CAP)

    def text(self, stream):
        return (self.folder / (stream + ".txt")).read_text(encoding="utf-8")

    def bound(self):
        result = win.load(self.folder, "bound")
        assert result == {"pid": self.p.pid, "self": True, "sammler": False,
                          "inheritable": False}
        return result

    def close(self):
        # Only known own identities; no enumeration or bare PID kill.
        for name in ("created", "programm", "kind", "enkel", "sammler", "nachbar"):
            if (self.folder / (name + ".json")).exists():
                self.retain(name)
        try:
            if self.p is not None:
                self.retain("adapter").kill()
            for name, process in self.held.items():
                if name != "adapter":
                    process.kill()
            assert all(not p.alive() for p in self.held.values()), "own leftovers"
        finally:
            for name in ("continue", "finish", "release"):
                self.events[name].set()
            if self.outer:
                self.outer.schliessen()
            for p in self.held.values():
                p.close()
            if self.p:
                self.p.wait(timeout=win.CAP)
            for f in (self.stdout_file, self.stderr_file):
                if f:
                    f.close()
            for event in self.events.values():
                event.close()


@pytest.fixture
def world(tmp_path):
    w = World(tmp_path)
    try:
        yield w
    finally:
        w.close()


@pytest.mark.parametrize("cli", ("opencode", "pi"))
@pytest.mark.parametrize("outer", (False, True), ids=("entry", "outer_job"))
@pytest.mark.parametrize("window", ("created", "working"))
def test_hartes_ende_beendet_eigene_arbeit(world, cli, outer, window):
    world.launch(cli, outer=outer)
    world.created(work=window == "working")
    world.end("hard")
    for name in (("created",) if window == "created" else ("created", "kind", "enkel")):
        world.held[name].dead()
    world.bound()


@pytest.mark.parametrize("cli", ("opencode", "pi"))
@pytest.mark.parametrize("ending", ("hard", "normal"))
@pytest.mark.parametrize("outer", (False, True), ids=("entry", "outer_job"))
def test_nachbar_und_sammler_ueberleben(world, cli, ending, outer):
    world.neighbor()
    world.launch(cli, outer=outer)
    world.created()
    world.end(ending)
    for name in ("nachbar", "sammler"):
        assert world.held[name].alive(), name
    world.bound()


@pytest.mark.parametrize("cli", ("opencode", "pi"))
@pytest.mark.parametrize("direct", ("import", "main", "spawn"))
def test_ohne_erlaubnis_keine_bindung(world, cli, direct):
    world.launch(cli, direct=direct)
    if direct == "import":
        assert world.p.wait(timeout=win.CAP) == 0
        assert win.load(world.folder, "imported") == {"allowed": False}
    else:
        world.created()
        world.end("normal")
        for name in ("kind", "enkel", "sammler"):
            assert world.held[name].alive(), name
        assert "E4 ungebunden" not in world.text("stderr")
    assert not (world.folder / "job_created.json").exists()


@pytest.mark.parametrize("cli", ("claude", "agy"))
@pytest.mark.parametrize("ending", ("hard", "normal"))
def test_programm_ohne_nachweis_bleibt_sichtbar_ungebunden(world, cli, ending):
    world.launch(cli)
    world.created()
    world.end(ending)
    assert "E4 ungebunden: Besitz für dieses Programm nicht belegt" in world.text("stderr")
    assert not (world.folder / "job_created.json").exists()
    for name in ("kind", "enkel", "sammler"):
        assert world.held[name].alive(), name


@pytest.mark.parametrize("cli", ("opencode", "pi"))
@pytest.mark.parametrize("fail", ("create", "assign"))
def test_bindungsfehler_startet_nichts(world, cli, fail):
    world.launch(cli, fail=fail)
    assert world.p.wait(timeout=win.CAP) == 1, world.text("stderr")
    assert "E4" in world.text("stderr")
    assert fail.capitalize() in world.text("stderr")
    assert not (world.folder / "created.json").exists()
    assert not (world.folder / "programm.json").exists()
    assert world.retain("sammler").alive()


@pytest.mark.parametrize("cli", ("opencode", "pi"))
@pytest.mark.parametrize("rc", (0, 4))
@pytest.mark.parametrize("outer", (False, True), ids=("entry", "outer_job"))
def test_normales_ende_behaelt_huelle_und_exit(world, cli, rc, outer):
    world.launch(cli, rc, outer)
    world.created()
    code = world.end("normal")
    envelope = json.loads(world.text("stdout"))
    assert set(envelope) == {"cli", "model", "raw_output", "meta"}
    assert envelope["cli"] == cli and envelope["model"] == "fixture/model"
    assert envelope["raw_output"].strip(), envelope
    assert envelope["meta"]["returncode"] == rc
    assert envelope["meta"]["run_status"] == ("ok" if rc == 0 else "run_error")
    # Existing D5/#5111 in cmd_run: run_error WITH answer remains adapter exit 0;
    # the child's 4 is retained in meta.returncode, not copied to the adapter.
    assert code == 0
    for name in ("created", "kind", "enkel"):
        world.held[name].dead()
    assert world.held["sammler"].alive()
    world.bound()


def messe_startzeit(anzahl=10):
    """Explicit before/after measurement, not an extra pytest test/threshold."""
    seconds = []
    for _ in range(anzahl):
        with tempfile.TemporaryDirectory(prefix="mw9_e4_start_") as folder:
            w = World(folder)
            try:
                w.launch()
                w.created()
                seconds.append(w.start_seconds)
                assert w.end("normal") == 0, w.text("stderr")
            finally:
                w.close()
    result = {"starts": anzahl, "seconds": seconds, "median": statistics.median(seconds),
              "python": sys.version, "boundary": "Popen adapter -> fake program created"}
    print(json.dumps(result), flush=True)
    return result
