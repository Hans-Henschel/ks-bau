"""Private interpreter: replace external boundaries before real main/run/spawn.

PYTHONPATH points here only in the private test process. No production switch.
Real cmd_run, _spawn, parser, envelope and Windows Job are never replaced.
Tracing stops before main executes; no test trace/poller in the measured start.
"""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess
import sys

from mw9_e4_support import Event, K, identity, load, save

FOLDER = os.environ.get("MW9_E4_FOLDER")
TOKEN = os.environ.get("MW9_E4_TOKEN")
HERE = Path(__file__).resolve().parent


def install(g):
    # No real collector/trace exporter, git guard or shared admission service.
    # Keep cmd_run's collector-before-spawn ordering and the real CLI entry.
    g["_trace_an"] = lambda: True
    g["_kind_telemetrie"] = lambda *a: {}
    g["_trace_versand_nutzbar"] = lambda: False
    g["_langfuse_pruefen"] = lambda: None
    g["_mit_trace"] = lambda fn, args: fn(args)
    g["_mit_kern_waechter"] = lambda fn, args: fn(args)
    import contextlib
    g["startkoordination"].einlass = lambda *a, **kw: contextlib.nullcontext()

    def collector():
        from start_hilfe import verborgen_kwargs
        p = subprocess.Popen([sys.executable, str(HERE / "tree.py"), FOLDER,
                              TOKEN, "sammler", "pi", "0"],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, **verborgen_kwargs())
        Event(TOKEN, "sammler_ready").wait()
        assert load(FOLDER, "sammler")["pid"] == p.pid
    g["_collector_sicherstellen"] = collector

    real_start = g["lastsicht"].starte

    def started(factory, argv, *args, **kwargs):
        p = real_start(factory, argv, *args, **kwargs)
        save(FOLDER, "created", identity(p.pid))
        Event(TOKEN, "created").set()
        # Observer owns the window immediately after real Popen returned,
        # before _spawn can poll/read or the fake can create grandchildren.
        Event(TOKEN, "continue").wait()
        return p
    g["lastsicht"].starte = started

    import job_objekt
    real_init, real_assign = job_objekt.Job.__init__, job_objekt.Job.zuweisen

    def init(job):
        save(FOLDER, "job_created", {"pid": os.getpid()})
        if os.environ.get("MW9_E4_FAIL") == "create":
            raise OSError("E4 injected CreateJobObject failure")
        real_init(job)

    def assign(job, pid):
        if os.environ.get("MW9_E4_FAIL") == "assign":
            raise OSError("E4 injected AssignProcessToJobObject failure")
        real_assign(job, pid)
        flags = wintypes.DWORD()
        assert K.GetHandleInformation(job._h, ctypes.byref(flags))
        save(FOLDER, "bound", {"pid": pid, "self": job.enthaelt(os.getpid()),
             "sammler": job.enthaelt(load(FOLDER, "sammler")["pid"]),
             "inheritable": bool(flags.value & 1)})
    job_objekt.Job.__init__, job_objekt.Job.zuweisen = init, assign


def trace(frame, event, arg):
    if event == "call" and frame.f_code.co_name == "main" and Path(
            frame.f_code.co_filename).name == "cli_adapter.py":
        sys.settrace(None)
        install(frame.f_globals)
    return trace


if FOLDER and TOKEN:
    sys.settrace(trace)
