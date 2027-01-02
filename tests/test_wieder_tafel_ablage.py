"""GL26 single-flight tests: real resume CLI, fake network boundary.

V1 exception: process concurrency and process-shared locks are the feature here.
The fake's sleeps are the measured network delay, not test synchronization.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="braucht 12 echte gleichzeitige Prozesse fuer den Single-Flight-Beweis; eine Attrappe beweist die Prozess-Grenze nicht",
    zustaendig="ticket-3812",
)

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import ablage_zustand
from start_hilfe import verborgen_kwargs
import ticket_sitzung as ts

FAKE = f"import sys\nsys.path.insert(0, {str(Path(__file__).resolve().parent)!r})\n" + '''import json, os, time
from pathlib import Path
from _spur_datei import zeile_anhaengen
args = sys.argv[1:]
# #5423: Single-Flight-Zaehler zaehlt Ticket-Koepfe je Prozess (nicht je Haenger-Neuversuch), Seiten separat.
nr = args[1].split("/issues/")[1].split("/")[0] if args[0] == "api" else args[2]
if args[0] == "api" and "/comments?" in args[1]:
    print("[]")
    sys.exit(0)
logs = Path(os.environ["GL26_LOG"])
proc = os.environ["GL26_PROC"]
try:
    fd = os.open(logs / (nr + "_" + proc), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
except FileExistsError:
    pass
else:
    os.write(fd, str(time.monotonic()).encode("ascii"))
    os.close(fd)
if nr == "1894":
    mode = os.environ.get("GL26_MODE", "ok")
    if mode == "slow":
        time.sleep(12)
    elif mode == "fail_first":
        order_file = logs / "first_order"
        zeile_anhaengen(order_file, proc)
        order = order_file.read_text(encoding="utf-8").splitlines()
        if order[0] == proc:
            if order.count(proc) == 1:
                # #5423: deutlich unter LESE_HAENGER_ZEIT (2,5 s), ueberlappt Wartenden weiter.
                time.sleep(0.6)
            sys.exit(1)
    elif mode == "fail":
        sys.stderr.write("network unavailable")
        sys.exit(1)
    else:
        time.sleep(0.2)
print(json.dumps({"body": "", "comments": 0 if args[0] == "api" else []}))  # #5423: REST-Anzahl.
'''


def _run(argv, cwd, env=None):
    return subprocess.run(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8", timeout=60,
                          **verborgen_kwargs())


@pytest.fixture
def world(tmp_path, monkeypatch):
    repo = tmp_path / "Bau_System.worktrees" / "3812"
    repo.mkdir(parents=True)
    for args in (("init",), ("config", "user.name", "Test"),
                 ("config", "user.email", "test@example.invalid"),
                 ("commit", "--allow-empty", "-m", "initial")):
        p = _run(["git", *args], repo)
        assert p.returncode == 0, p.stderr
    fake = tmp_path / "gh.py"
    fake.write_text(FAKE, encoding="utf-8")
    logs = tmp_path / "calls"
    logs.mkdir()
    cache = tmp_path / "cache"
    monkeypatch.setenv("KS_TICKET_WORKTREES", str(repo.parent))
    monkeypatch.setenv("KS_GH_BIN", json.dumps([sys.executable, str(fake)]))
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(cache))
    monkeypatch.setenv("GL26_LOG", str(logs))
    monkeypatch.setenv("KS_HALTE_TAFEL_TICKET", "1894")
    monkeypatch.delenv("KS_WIEDER_OHNE_ZWISCHENSPEICHER", raising=False)
    return repo, logs, cache


def _wave(world, count=1):
    repo, logs, cache = world
    def one(_):
        start = time.monotonic()
        env = dict(os.environ)
        env["GL26_PROC"] = uuid.uuid4().hex
        p = _run([sys.executable, str(SCRIPTS / "ticket_sitzung.py"), "wieder", "--kurz"], repo,
                 env)
        assert p.returncode == 0, p.stderr
        assert "Halte-Tafel:" in p.stdout, p.stdout + p.stderr
        return p.stdout, time.monotonic() - start
    with ThreadPoolExecutor(max_workers=count) as pool:
        return list(pool.map(one, range(count)))


def _count(world, nr="1894"):
    return len(list(world[1].glob(nr + "_*")))


def _expire(world):
    path = world[2] / "wieder_tafel_1894.json"
    entry = json.loads(path.read_text(encoding="utf-8"))
    entry["eintraege"]["zeit"] = time.time() - ts.WIEDER_TAFEL_FRIST - 1
    path.write_text(json.dumps(entry), encoding="utf-8")


def test_twelve_resume_processes_single_flight_and_fresh_hit(world):
    results = _wave(world, 12)
    assert _count(world) == 1
    assert _count(world, "3812") == 12
    assert sum("Zwischenspeicher, Stand" in text for text, _ in results) == 11
    assert all("Halte-Tafel: alle an" in text for text, _ in results)
    assert "Zwischenspeicher, Stand" in _wave(world)[0][0]
    assert _count(world) == 1
    _expire(world)
    _wave(world)
    assert _count(world) == 2


def test_corrupt_cache_is_loud_and_refetched(world):
    world[2].mkdir()
    (world[2] / "wieder_tafel_1894.json").write_text('{"schema":', encoding="utf-8")
    output = _wave(world)[0][0]
    assert _count(world) == 1
    assert "nicht lesbar" in output and "[ablage]" in output
    assert "Halte-Tafel: alle an" in output


def test_bypass_always_live(world, monkeypatch):
    _wave(world)
    monkeypatch.setenv("KS_WIEDER_OHNE_ZWISCHENSPEICHER", "1")
    assert "Zwischenspeicher" not in _wave(world)[0][0]
    assert _count(world) == 2


def test_expired_cache_never_masks_network_failure(world, monkeypatch):
    _wave(world)
    _expire(world)
    monkeypatch.setenv("GL26_MODE", "fail")
    output = _wave(world)[0][0]
    assert "Halte-Tafel: nicht lesbar, alle an" in output
    assert "network unavailable" in output
    assert "Zwischenspeicher" not in output


def test_waiter_retries_failed_first_fetch_with_remaining_budget(world, monkeypatch):
    monkeypatch.setenv("GL26_MODE", "fail_first")
    results = _wave(world, 2)
    assert _count(world) == 2
    assert sum("Halte-Tafel: nicht lesbar, alle an" in text for text, _ in results) == 1
    # 8 s chain + 5 s process/local Git tolerance (BAUCH, not a production timeout).
    assert max(elapsed for _, elapsed in results) <= ts.WIEDER_TAFEL_BUDGET + 5


def test_twelve_slow_fetches_are_bounded(world, monkeypatch):
    # Bezugslauf (#3547, Etappe 5.4): dieselben 12 Prozesse mit sofort scheiterndem Abruf messen den Grundaufwand
    # von `wieder` auf diesem Rechner unter derselben Last (Start, Importe, uebrige Zeilen). Behauptet wird, dass
    # ein haengender Abruf hoechstens das Budget dazulegt; ein fester Rest von 5 s riss auf gehosteten Rechnern
    # (13,4 s und 13,3 s gegen 13 s, ks-bau Lauf 48665452463). 2 s Spiel fuer die Streuung zwischen zwei Wellen.
    monkeypatch.setenv("GL26_MODE", "fail")
    grund = max(elapsed for _, elapsed in _wave(world, 12))
    assert not (world[2] / "wieder_tafel_1894.json").exists()
    monkeypatch.setenv("GL26_MODE", "slow")
    results = _wave(world, 12)
    assert all("Halte-Tafel: nicht lesbar, alle an" in text for text, _ in results)
    assert max(elapsed for _, elapsed in results) <= ts.WIEDER_TAFEL_BUDGET + grund + 2
    assert not (world[2] / "wieder_tafel_1894.json").exists()


def test_chain_passes_only_remaining_time_including_lock_fallback(monkeypatch, tmp_path):
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path))
    monkeypatch.delenv("KS_WIEDER_OHNE_ZWISCHENSPEICHER", raising=False)
    clock = [100.0]
    monkeypatch.setattr(ts.time, "monotonic", lambda: clock[0])
    calls = []
    def fetch(zeit):
        calls.append(zeit)
        clock[0] += zeit
        return None, "timed out"
    def storage(name, function, melder=None, timeout=None):
        assert timeout == 3.0
        clock[0] += timeout
        melder("Schloss nicht bekommen")
        return False
    monkeypatch.setattr(ablage_zustand, "aendere", storage)
    monkeypatch.setattr(ts.halte_tafel, "tafel_lesen", fetch)
    assert ts._wieder_tafel_lesen(True)[0] is None
    assert calls == [5.0]
    assert clock[0] == 108.0
    calls.clear()
    def exhausted(name, function, melder=None, timeout=None):
        clock[0] += 8.0
        return False
    monkeypatch.setattr(ablage_zustand, "aendere", exhausted)
    assert "Budget 8,0 s verbraucht" in ts._wieder_tafel_lesen(True)[1]
    assert calls == []


def test_waiter_lock_success_also_gets_remaining_budget(monkeypatch, tmp_path):
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path))
    monkeypatch.delenv("KS_WIEDER_OHNE_ZWISCHENSPEICHER", raising=False)
    clock = [100.0]
    monkeypatch.setattr(ts.time, "monotonic", lambda: clock[0])
    calls = []
    def fetch(zeit):
        calls.append(zeit)
        return None, "network failed"
    def storage(name, function, melder=None, timeout=None):
        clock[0] += 2.0
        assert function({}) is None
        return False
    monkeypatch.setattr(ablage_zustand, "aendere", storage)
    monkeypatch.setattr(ts.halte_tafel, "tafel_lesen", fetch)
    assert ts._wieder_tafel_lesen(True)[0] is None
    assert calls == [6.0]


def test_storage_timeout_parameter_and_message(monkeypatch, tmp_path):
    import pruefer_rotation
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage_zustand"))
    seen = []
    class Lock:
        def __init__(self, path, timeout=5.0):
            self.timeout, self.hat = timeout, False
            seen.append(timeout)
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
    monkeypatch.setattr(pruefer_rotation, "_Schloss", Lock)
    messages = []
    assert not ablage_zustand.aendere("test.json", lambda d: d, messages.append, timeout=3.0)
    assert seen == [3.0]
    assert "3.0 s" in messages[0]
