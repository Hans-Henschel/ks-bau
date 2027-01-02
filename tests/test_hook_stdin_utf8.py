"""#2477 (SYS-HOOK-UTF8-01): acht Hooks lesen das Hook-JSON als UTF-8, nicht in der Windows-Locale (cp1252).

Die ersten sieben Hooks laufen als echte Kindprozesse, UTF-8-Bytes auf stdin, OHNE `PYTHONUTF8`/`PYTHONIOENCODING`.
einordnung_waechter wird nur in Prozess geprüft: So lässt sich direkt an der Parse-Stelle belegen,
ob das Zeichen unverfälscht ankommt, ohne einen von der Kodierung unabhängigen Entscheid zu prüfen.
Das Zeichen `ā` (C4 81) kennt cp1252 nicht (0x81 undefiniert). Gemessen (Python 3.12, Pipe-stdin): `sys.stdin.read()`
wirft NICHT, sondern setzt ein Surrogat (errors=surrogateescape) und verfälscht den Text. Im Kindprozess war nur ruhig_marke
rot (Surrogat -> UnicodeEncodeError beim Schreiben); die Entscheidung der anderen sechs bleibt gleich. Darum prüft
bei den anderen sechs und beim achten Hook ein In-Prozess-Test (stdin = cp1252-Wrapper wie unter Windows), dass der von `json.loads`
gesehene Text das Zeichen unverfälscht trägt - ohne Fix rot.
"""
import importlib.util
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet sieben Hooks als Kindprozesse und prüft die Parse-Stellen mit cp1252-stdin in Prozess",
    zustaendig="ticket-2477",
)

ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / "scripts" / "hooks"
HAUPT = "C:/ci-2477/Bau_System"  # nur Text; der Hook beurteilt den Pfad, greift nicht darauf zu
TICKET = HAUPT + ".worktrees/2477"
A = "\u0101"  # ā


# H6: timeout=60 s - Wert und Quelle wie die Hook-Kindprozess-Tests tests/test_disziplin_hook_bedingung.py:113
# (Hook-Start unter Last braucht Sekunden; 60 s fängt nur ein Hängen ab).
KIND_TIMEOUT_S = 60


def _lauf(hook, payload, extra_env=None):
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
    env.update(extra_env or {})
    return subprocess.run([sys.executable, str(HOOKS / hook)],
                          input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                          env=env, capture_output=True, cwd=str(ROOT), timeout=KIND_TIMEOUT_S)


def test_stash_block_blockt_mit_umlaut_kommentar():
    res = _lauf("stash_block.py", {"tool_name": "Bash", "cwd": str(ROOT),
                                   "tool_input": {"command": 'git stash push -m "%s"' % A}})
    assert res.returncode == 2, (res.returncode, res.stderr)


def test_mainfolder_protect_block_blockt_mit_umlaut():
    cmd = "echo %s > %s/x.md" % (A, HAUPT)
    res = _lauf("mainfolder_protect_block.py", {"tool_name": "Bash", "cwd": TICKET, "tool_input": {"command": cmd}})
    assert res.returncode == 2, (res.returncode, res.stderr)


def test_codex_gate_adapter_blockt_mit_umlaut():
    cmd = "echo %s > %s/x.md" % (A, HAUPT)
    res = _lauf("codex_gate_adapter.py", {"tool_name": "Bash", "cwd": TICKET, "tool_input": {"command": cmd}})
    assert res.returncode == 0
    assert res.stdout, "kein Block-JSON (fail-open)"
    assert json.loads(res.stdout.decode("utf-8")).get("decision") == "block", res.stdout


def test_opencode_gate_adapter_blockt_mit_umlaut():
    cmd = "echo %s > %s/x.md" % (A, HAUPT)
    res = _lauf("opencode_gate_adapter.py", {"tool": "bash", "cwd": TICKET, "args": {"command": cmd}})
    assert res.returncode == 2, (res.returncode, res.stdout, res.stderr)


def test_pi_gate_adapter_laesst_harmlosen_umlaut_befehl_durch():
    res = _lauf("pi_gate_adapter.py", {"tool": "bash", "cwd": str(ROOT), "args": {"command": "echo %s" % A}})
    assert res.returncode == 0, (res.returncode, res.stdout, res.stderr)
    assert json.loads(res.stdout.decode("utf-8"))["erlaubt"] is True


def test_ruhig_marke_schreibt_umlaut_unverfaelscht(tmp_path):
    pfad = "C:/Users/user/%s/t.jsonl" % A  # benutzerpfad-ok: Protokolltext, Ziel per KS_RUHIG_DIR umgelenkt
    res = _lauf("ruhig_marke.py", {"hook_event_name": "Stop", "session_id": "s-2477",
                                   "transcript_path": pfad, "background_tasks": []},
                {"KS_RUHIG_DIR": str(tmp_path)})
    assert res.returncode == 0
    marken = list(tmp_path.glob("*.json"))
    assert len(marken) == 1, res.stderr
    assert json.loads(marken[0].read_text(encoding="utf-8"))["transcript_path"] == pfad


HOOKS_MIT_STDIN = [
    ("stash_block", {"tool_name": "Bash", "tool_input": {"command": "echo %s"}}),
    ("mainfolder_protect_block", {"tool_name": "Bash", "tool_input": {"command": "echo %s"}}),
    ("codex_gate_adapter", {"tool_name": "Bash", "tool_input": {"command": "echo %s"}}),
    ("opencode_gate_adapter", {"tool": "bash", "args": {"command": "echo %s"}}),
    ("pi_gate_adapter", {"tool": "bash", "args": {"command": "echo %s"}}),
]


@pytest.mark.parametrize("name,payload", HOOKS_MIT_STDIN, ids=[h[0] for h in HOOKS_MIT_STDIN])
def test_hook_liest_stdin_als_utf8_in_prozess(name, payload, monkeypatch):
    """stdin wie unter Windows (cp1252, surrogateescape): der Hook muss trotzdem `ā` sehen."""
    spec = importlib.util.spec_from_file_location("hook_" + name, HOOKS / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    roh = json.dumps(payload, ensure_ascii=False).replace("%s", A).encode("utf-8")
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(roh), encoding="cp1252", errors="surrogateescape"))
    gesehen = []
    echt = json.loads

    def spaeh(text, *a, **k):
        gesehen.append(text)
        return echt(text, *a, **k)

    monkeypatch.setattr(json, "loads", spaeh)
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    try:
        mod.main()
    except SystemExit:
        pass
    monkeypatch.setattr(json, "loads", echt)
    assert gesehen, "Hook hat die Eingabe nicht geparst"
    assert A in gesehen[0], ascii(gesehen[0])


def test_einordnung_waechter_liest_stdin_als_utf8_in_prozess(monkeypatch, tmp_path):
    """Achter Hook (Runde 3): stdin wie unter Windows (cp1252); `json.load(sys.stdin)` sah `\\xc4\\udc81` statt `ā`."""
    monkeypatch.syspath_prepend(str(HOOKS))
    spec = importlib.util.spec_from_file_location("hook_einordnung_waechter", HOOKS / "einordnung_waechter.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setenv("KS_EINORDNUNG_WAECHTER_PROTOKOLL", str(tmp_path / "p.jsonl"))
    payload = {"tool_name": "Bash", "tool_input": {"command": "echo " + A}}
    roh = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(roh), encoding="cp1252", errors="surrogateescape"))
    gesehen = []
    echt = json.loads

    def spaeh(text, *a, **k):
        gesehen.append(text)
        return echt(text, *a, **k)

    monkeypatch.setattr(json, "loads", spaeh)
    mod.main()
    monkeypatch.setattr(json, "loads", echt)
    assert gesehen, "Hook hat die Eingabe nicht geparst"
    assert A in gesehen[0], ascii(gesehen[0])
