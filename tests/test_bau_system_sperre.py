"""W-BAUSYS-UMZUG-A (A5): die Hauptordner-Sperre sperrt den neuen Hauptordner `Bau_System`
genauso wie `01_Agent` und laesst `Bau_System_set-<x>` (ein anderes Segment) durch - ueber alle vier Kanaele.

Nur oeffentliche Einstiege: Kern scripts/hooks/checks/mainfolder.py (is_main_path /
is_main_target) und die Hook-/Adapter-Skripte per subprocess mit JSON auf stdin.
Alle Ordner liegen unter pytest tmp_path; ausserhalb wird nichts angelegt (die Ziel-Lage kommt
aus `wurzeln.systemorte()` mit tmp_path als System-Ort; is_main_path prueft nur die Zeichenkette).

Claude-Edit-Kanal: Es gilt nur der Hauptordner-Riegel. Ein unbekannter tmp-Pfad bleibt frei.
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="ruft die Hook- und Adapter-Skripte als Kindprozess mit JSON auf stdin auf, weil die Hauptordner-Sperre ueber alle vier Kanaele nur am echten Skript-Einstieg belegt ist; ein Funktionsaufruf liesse genau diesen Einstieg aus",
    zustaendig="W-BAUSYS-UMZUG-A",
)

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / "scripts" / "hooks"
sys.path.insert(0, str(ROOT / "scripts"))
import wurzeln  # noqa: E402

_spec = importlib.util.spec_from_file_location("ks_mainfolder_a5", HOOKS / "checks" / "mainfolder.py")
mainfolder = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mainfolder)

MAIN = "Bau_System"
SET_R = "Bau_System_set-r"
MAIN_RIEGEL_TEXT = "Hauptordner eines Projekts"


def test_pruefe_edit_und_hook_blocken_klon_nicht_ticket_ordner(tmp_path):
    """B′6 Test 42: der Zielpfad entscheidet, nicht cwd."""
    cwd = str(tmp_path / "Bau_System.worktrees" / "9102")
    for rel, blockiert in (("ks-bau/_haupt/scripts/x.py", True),
                           ("Bau_System.worktrees/9102/x", False),
                           ("kalter-stern/9102/x", False)):
        ziel = (tmp_path / rel).as_posix()
        assert mainfolder.pruefe_edit(ziel, cwd).blockiert is blockiert
        # _run mischt stderr und stdout; deny-JSON steht ausschliesslich auf stdout.
        lauf = subprocess.run(
            [sys.executable, str(HOOKS / "mainfolder_protect_block.py")],
            input=json.dumps({"tool_name": "Write", "tool_input": {"file_path": ziel},
                              "cwd": cwd}),
            capture_output=True, text=True, timeout=60, **verborgen_kwargs())
        assert lauf.returncode == (2 if blockiert else 0), lauf.stderr
        if blockiert:
            assert json.loads(lauf.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def _p(*teile):
    return "/".join(str(t).replace("\\", "/") for t in teile)


# ---------------------------------------------------------------- 1. Kern (mainfolder.py)

@pytest.mark.parametrize("segment, gesperrt", [
    ("Bau_System", True),
    ("bau_system", True),            # case-insensitiv
    ("Bau_System_set-r", False),
    ("Bau_System_set-r-3", False),
    ("01_Agent", True),              # Regression: alter Hauptordner bleibt gesperrt
])
def test_kern_tmp(tmp_path, segment, gesperrt):
    pfad = _p(tmp_path, segment, "x")
    assert mainfolder.is_main_path(pfad) is gesperrt
    assert mainfolder.is_main_target(pfad) is gesperrt
    # relativ gegen expliziten base
    assert mainfolder.is_main_target(segment + "/x", base=str(tmp_path)) is gesperrt


@pytest.mark.parametrize("endung, gesperrt", [("", True), ("_set-r", False)],
                         ids=["hauptordner-gesperrt", "nachbar-ordner-frei"])
def test_kern_echter_zielpfad(tmp_path, endung, gesperrt):
    # Lage wie im Betrieb: der Traeger-Ordner heisst aehnlich wie der Hauptordner und zaehlt nicht.
    traeger = tmp_path / "01_Bau_System"
    traeger.mkdir()
    pfad = wurzeln.systemorte(system_ort=str(traeger), env={}).hauptordner + endung + "/x"
    assert mainfolder.is_main_path(pfad) is gesperrt
    assert mainfolder.is_main_path(pfad.replace("/", "\\")) is gesperrt


# ---------------------------------------------------------------- Hilfen fuer die Kanaele

def _run(skript, payload):
    r = subprocess.run(
        [sys.executable, str(HOOKS / skript)],
        input=json.dumps(payload), capture_output=True, text=True, timeout=60,
    )
    return r.returncode, (r.stderr or "") + (r.stdout or "")


@pytest.fixture
def ziele(tmp_path):
    for d in (MAIN, SET_R):
        (tmp_path / d).mkdir()
    return {d: _p(tmp_path, d, "y.txt") for d in (MAIN, SET_R)}


# ---------------------------------------------------------------- 2. OpenCode-Kanal

def _oc_payloads(ziel, cwd):
    return [
        {"tool": "bash", "args": {"command": "echo x > " + ziel}, "cwd": cwd},
        {"tool": "edit", "args": {"filePath": ziel, "oldString": "a", "newString": "b"}, "cwd": cwd},
        {"tool": "write", "args": {"filePath": ziel, "content": "b"}, "cwd": cwd},
    ]


@pytest.mark.parametrize("idx", [0, 1, 2], ids=["bash", "edit", "write"])
def test_opencode(tmp_path, ziele, idx):
    rc, out = _run("opencode_gate_adapter.py", _oc_payloads(ziele[MAIN], str(tmp_path))[idx])
    assert rc == 2, out
    rc, out = _run("opencode_gate_adapter.py", _oc_payloads(ziele[SET_R], str(tmp_path))[idx])
    assert rc == 0, out


# ---------------------------------------------------------------- 3. Codex-Kanal

def _codex_payloads(ziel, cwd):
    patch = "*** Begin Patch\n*** Add File: " + ziel + "\n+hi\n*** End Patch\n"
    return [
        {"tool_name": "Bash", "tool_input": {"command": "echo x > " + ziel}, "cwd": cwd},
        {"tool_name": "apply_patch", "tool_input": {"command": patch}, "cwd": cwd},
    ]


@pytest.mark.parametrize("idx", [0, 1], ids=["bash", "apply_patch"])
def test_codex(tmp_path, ziele, idx):
    # Codex-Vertrag (gemessen 0.144.1): Nein = Exit 0 + stdout {"decision":"block",...}; Exit 2 wirkt dort nicht.
    rc, out = _run("codex_gate_adapter.py", _codex_payloads(ziele[MAIN], str(tmp_path))[idx])
    assert rc == 0, out
    d = json.loads(out)
    assert set(d) == {"decision", "reason"} and d["decision"] == "block" and d["reason"], out
    rc, out = _run("codex_gate_adapter.py", _codex_payloads(ziele[SET_R], str(tmp_path))[idx])
    assert rc == 0, out
    assert '"decision"' not in out, out


@pytest.mark.parametrize("quelle_ok", [False, True], ids=["move_in_hauptordner", "move_im_worktree"])
def test_codex_apply_patch_move(tmp_path, ziele, quelle_ok):
    ziel = ziele[SET_R] if quelle_ok else ziele[MAIN]
    patch = chr(10).join(["*** Begin Patch", "*** Update File: " + str(tmp_path / "a.txt"),
                       "*** Move to: " + ziel, "@@", "-x", "+x", "*** End Patch", ""])
    pl = {"tool_name": "apply_patch", "tool_input": {"command": patch}, "cwd": str(tmp_path)}
    rc, out = _run("codex_gate_adapter.py", pl)
    assert rc == 0, out
    if quelle_ok:
        assert '"decision"' not in out, out
    else:
        d = json.loads(out)
        assert set(d) == {"decision", "reason"} and d["decision"] == "block", out


# ---------------------------------------------------------------- 4. Claude-Kanal

def test_claude_bash(tmp_path, ziele):
    def pl(z):
        return {"tool_name": "Bash", "tool_input": {"command": "echo x > " + z}, "cwd": str(tmp_path)}
    rc, out = _run("mainfolder_protect_block.py", pl(ziele[MAIN]))
    assert rc == 2, out
    rc, out = _run("mainfolder_protect_block.py", pl(ziele[SET_R]))
    assert rc == 0, out


@pytest.mark.parametrize("tool", ["Edit", "Write"])
def test_claude_edit_write(tmp_path, ziele, tool):
    def pl(z):
        ti = {"file_path": z, "old_string": "a", "new_string": "b"} if tool == "Edit" \
            else {"file_path": z, "content": "b"}
        return {"tool_name": tool, "tool_input": ti, "cwd": str(tmp_path)}
    rc, out = _run("mainfolder_protect_block.py", pl(ziele[MAIN]))
    assert rc == 2, out
    assert MAIN_RIEGEL_TEXT in out, out
    # Kein Hauptordner, keine erkannte fremde Arbeitskopie: durchlassen.
    rc, out = _run("mainfolder_protect_block.py", pl(ziele[SET_R]))
    assert rc == 0 and MAIN_RIEGEL_TEXT not in out, out
