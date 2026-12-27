"""W-F #5431: transportiert Orts-Texte, ohne ein Gate-Urteil zu veraendern.

Abhaengigkeiten: codex/agy Gate, agy Lifecycle, cli_adapter._pi_argv,
checks.orte_hinweis, ablage_zustand, _v4a_patch; JS nur Node/Python-Systemgrenze.
Neue Anschluesse: .pi/extensions/ks_orte.js, .opencode/plugins/ks_orte/{index.js,package.json}.
Saubere/unveraenderte Abhaengigkeiten: Orts-Kern, bestehende pi/OC-Gates und Melder.
Verify RED: Codex erlaubt heute still statt additionalContext auszugeben.
"""
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def welt(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    monkeypatch.syspath_prepend(str(ROOT / "scripts/hooks"))
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(tmp_path / "ablage_zustand"))
    monkeypatch.delenv("KS_AGY_PRUEFER", raising=False)
    monkeypatch.delenv("KS_SELBSTLAUF_STILL", raising=False)
    import orte
    import codex_gate_adapter as codex
    import agy_gate_adapter as agy
    import agy_lifecycle_adapter as lifecycle
    from checks import orte_hinweis
    ort = tmp_path / "ort"
    ort.mkdir()
    liste = {"version": 1, "zwecke": {z: str(tmp_path / z) for z in
             ("temp", "test", "mess", "sicherung", "erzeugt")},
             "zonen": [{"pfad": ort.as_posix(), "eintraege": []}]}
    monkeypatch.setattr(orte, "laden", lambda pfad=None: liste)
    monkeypatch.setattr(lifecycle, "_lauf", lambda *a: None)
    return codex, agy, lifecycle, orte_hinweis, ort


def aufruf(modul, payload, monkeypatch, capsys, argv=None):
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(
        io.BytesIO(json.dumps(payload).encode("utf-8")), encoding="utf-8"))
    assert (modul.main() if argv is None else modul.main(argv)) == 0
    aus = capsys.readouterr().out.strip()
    return json.loads(aus) if aus else None


def patch(*zeilen):
    return "*** Begin Patch\n" + "\n".join(zeilen) + "\n*** End Patch"


def agy_payload(ort, conversation="wf-test"):
    return {"conversationId": conversation, "cwd": str(ort),
            "toolCall": {"name": "write_file", "args": {"Path": str(ort / "neu")}}}


def test_codex_hinweis_bei_shell_und_patch(welt, monkeypatch, capsys):
    codex, _, _, _, ort = welt
    for werkzeug, eingabe in [("Bash", {"command": "mkdir neu"}),
                              ("apply_patch", {"command": patch("*** Add File: neu", "+x")})]:
        aus = aufruf(codex, {"tool_name": werkzeug, "tool_input": eingabe,
                            "cwd": str(ort), "session_id": "wf-test"}, monkeypatch, capsys)
        assert aus is not None, "Erlaubender Codex-Aufruf verliert den Orts-Hinweis"
        assert set(aus) == {"hookSpecificOutput"}
        assert set(aus["hookSpecificOutput"]) == {"hookEventName", "additionalContext"}
        assert aus["hookSpecificOutput"]["hookEventName"] == "PreToolUse"
        assert "Orts-Hinweis:" in aus["hookSpecificOutput"]["additionalContext"]
        assert not (ort / "neu").exists()
    assert aufruf(codex, {"tool_name": "Bash", "tool_input": {"command": "git status"},
                          "cwd": str(ort)}, monkeypatch, capsys) is None


def test_codex_patch_loeschung_still_umzug_zaehlt(welt, monkeypatch, capsys):
    codex, _, _, kern, ort = welt
    calls = []
    monkeypatch.setattr(kern, "hinweis", lambda tool, args, *a, **k:
                        calls.append((tool, args)) or "Orts-Hinweis: gleich")
    daten = {"tool_name": "apply_patch", "cwd": str(ort), "tool_input": {"command": patch(
        "*** Delete File: weg", "*** Update File: alt", "*** Move to: neu", "@@", "-x", "+y",
        "*** Add File: nochmal", "+x")}}
    aus = aufruf(codex, daten, monkeypatch, capsys)
    assert [a[1]["file_path"] for a in calls] == ["alt", "nochmal", "neu"]
    assert all(t == "Write" for t, _ in calls)
    assert aus["hookSpecificOutput"]["additionalContext"] == "Orts-Hinweis: gleich"
    calls.clear()
    daten["tool_input"]["command"] = patch("*** Delete File: weg")
    assert aufruf(codex, daten, monkeypatch, capsys) is None
    assert calls == []


def test_agy_vormerken_und_einmal_einsetzen(welt, monkeypatch, capsys):
    _, agy, lifecycle, _, ort = welt
    import ablage_zustand
    import time
    # Altbestand unter demselben Bestandsschloss; 24 h werden ohne Warten geprueft.
    ablage_zustand.aendere("agy_orte_hinweise.json", lambda e:
        {"alt": {"zeit": time.time() - 86401, "texte": ["veraltet"]}})
    assert aufruf(agy, agy_payload(ort), monkeypatch, capsys) == {"decision": "allow"}
    assert "alt" not in ablage_zustand.lies("agy_orte_hinweise.json")
    assert aufruf(lifecycle, {"conversationId": "fremd", "invocationNum": 2},
                  monkeypatch, capsys, ["--event", "pre-invocation"]) == {}
    for nummer in (0, 1, 2, 8):
        if nummer:
            aufruf(agy, agy_payload(ort), monkeypatch, capsys)
        aus = aufruf(lifecycle, {"conversationId": "wf-test", "invocationNum": nummer},
                     monkeypatch, capsys, ["--event", "pre-invocation"])
        assert "Orts-Hinweis:" in aus["injectSteps"][-1]["systemMessage"]["systemMessage"]
        assert aufruf(lifecycle, {"conversationId": "wf-test", "invocationNum": nummer},
                      monkeypatch, capsys, ["--event", "pre-invocation"]) == {}
    aufruf(agy, agy_payload(ort, None), monkeypatch, capsys)
    assert not ablage_zustand.lies("agy_orte_hinweise.json")


def test_agy_hinweis_auch_fuer_unter_agent_und_kindlauf(welt, monkeypatch, capsys):
    _, agy, lifecycle, _, ort = welt
    for extra in ({"parentConversationId": "eltern"}, {"still": True}):
        if extra.get("still"):
            monkeypatch.setenv("KS_SELBSTLAUF_STILL", "1")
        aufruf(agy, agy_payload(ort), monkeypatch, capsys)
        aus = aufruf(lifecycle, {"conversationId": "wf-test", "invocationNum": 1, **extra},
                     monkeypatch, capsys, ["--event", "pre-invocation"])
        assert len(aus["injectSteps"]) == 1
        assert aus["injectSteps"][0]["systemMessage"]["systemMessage"].startswith("Orts-Hinweis:")
    monkeypatch.setenv("KS_AGY_PRUEFER", "1")
    assert aufruf(agy, agy_payload(ort), monkeypatch, capsys) == {"decision": "allow"}
    assert aufruf(lifecycle, {"conversationId": "wf-test", "invocationNum": 2},
                  monkeypatch, capsys, ["--event", "pre-invocation"]) == {}


# Node faehrt echte Registrierungen und echte Python-Unterlaeufe mit temporaerem Kern.
# V1: ES-Module brauchen Node als Systemgrenze; kein Modell und keine Benutzer-Konfiguration.
JS_DRIVER = r'''
import fs from 'node:fs';
const cfg = JSON.parse(fs.readFileSync('config.json', 'utf8'));
const h = new Map(), out = [];
const on = (n, f) => {if (!h.has(n)) h.set(n, []); h.get(n).push(f);};
const pi = {on};
const ctx = {location: {directory: process.cwd()}, tool: {hook: on}};
async function gate() {
  if (!cfg.gate) return;
  if (cfg.kind === 'pi') {
    const {default: start} = await import('./.pi/extensions/ks_gate.js'); start(pi);
  } else {
    const {default: plugin} = await import('./.opencode/plugins/ks_gate_hook/index.js'); await plugin.setup(ctx);
  }
}
if (!cfg.reverse) await gate();
if (cfg.kind === 'pi') {
  const {default: start} = await import('./.pi/extensions/ks_orte.js'); start(pi);
} else {
  const {default: plugin} = await import('./.opencode/plugins/ks_orte/index.js'); await plugin.setup(ctx);
}
if (cfg.reverse) await gate();
for (const a of cfg.actions) {
  let e = structuredClone(a.event), returns = [];
  if (a.name === 'execute.after' && !e.status) e.status = 'completed';
  for (const fn of h.get(a.name) || []) {
    try {
      const r = await fn(e, {cwd: process.cwd(), sessionManager: {getSessionId: () => 'js-test'}});
      returns.push(r ?? null);
      if (r?.block) break; // installierter runner.js emitToolCall
    } catch (error) {returns.push({error: error.message}); break;}
  }
  out.push({event: e, returns});
}
const calls = fs.existsSync('calls.jsonl') ? fs.readFileSync('calls.jsonl','utf8').trim().split('\n').map(JSON.parse) : [];
console.log(JSON.stringify({out, calls}));
'''
JS_STUB = '''import json, pathlib, sys
p = json.load(sys.stdin)
with pathlib.Path('calls.jsonl').open('a', encoding='utf-8') as f:
    f.write(json.dumps(p) + '\\n')
if p.get('tool_input', {}).get('command') == 'kaputt': sys.exit(7)
if p.get('tool_input', {}).get('command') == 'haengt':
    import threading
    threading.Event().wait()  # endet nur durch die Produkt-Zeitgrenze des JS-Anschlusses
print('Orts-Hinweis: Probe')
'''


def node_lauf(tmp_path, kind, actions, gate=False, reverse=False):
    tmp_path.mkdir(parents=True, exist_ok=True)
    for rel in (".pi/extensions/ks_orte.js", ".opencode/plugins/ks_orte/index.js",
                ".opencode/plugins/ks_orte/package.json", ".pi/extensions/ks_gate.js",
                ".opencode/plugins/ks_gate_hook/index.js", ".opencode/plugins/ks_gate_hook/package.json"):
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, target)
    for rel in ("scripts/hooks/checks/orte_hinweis.py", "scripts/hooks/codex_gate_adapter.py"):
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(JS_STUB, encoding="utf-8")
    for rel in ("scripts/hooks/pi_gate_adapter.py", "scripts/hooks/opencode_gate_adapter.py"):
        (tmp_path / rel).write_text('import sys\nprint(\'{"erlaubt":false,"grund":"Probe-Sperre"}\')\n'
                                   'print("Probe-Sperre", file=sys.stderr)\nsys.exit(2)\n', encoding="utf-8")
    (tmp_path / "package.json").write_text('{"type":"module"}', encoding="utf-8")
    (tmp_path / "driver.mjs").write_text(JS_DRIVER, encoding="utf-8")
    (tmp_path / "config.json").write_text(json.dumps({"kind": kind, "actions": actions, "gate": gate, "reverse": reverse}), encoding="utf-8")
    env = dict(os.environ, KS_ABLAGE_ORDNER=str(tmp_path / "ablage_zustand"),
               PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", ""))
    p = subprocess.run(["node", "driver.mjs"], cwd=tmp_path, env=env,
                       stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", timeout=30)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def test_pi_hinweis_in_naechster_anfrage_einmal(tmp_path):
    aus = node_lauf(tmp_path, "pi", [
        {"name": "tool_call", "event": {"toolName": "read", "input": {"path": "a"}}},
        {"name": "tool_call", "event": {"toolName": "write", "toolCallId": "a", "input": {"path": "neu"}}},
        {"name": "tool_result", "event": {"toolName": "write", "toolCallId": "a", "content": []}},
        {"name": "context", "event": {"messages": [{"role": "user", "content": "bestehend"}]}},
        {"name": "context", "event": {"messages": []}},
        {"name": "tool_call", "event": {"toolName": "bash", "input": {"command": "kaputt"}}},
        {"name": "context", "event": {"messages": []}},
    ])
    assert aus["out"][0]["returns"] == [None]
    assert aus["out"][1]["returns"] == [None]
    msgs = aus["out"][3]["returns"][0]["messages"]
    assert len(msgs) == 2 and msgs[-1]["role"] == "user"
    assert "Orts-Hinweis: Probe" in str(msgs[-1]["content"])
    assert aus["out"][4]["returns"] == [None]
    assert aus["out"][5]["returns"] == [None]
    assert aus["out"][6]["returns"] == [None]
    assert [p["tool_name"] for p in aus["calls"]] == ["Write", "Bash"]
    assert aus["calls"][0]["tool_input"] == {"file_path": "neu"}
    actions = []
    for tool in ("edit", "bash", "powershell"):
        actions.extend([
            {"name": "tool_call", "event": {"toolCallId": tool, "toolName": tool,
             "input": {"path": "ziel", "command": "mkdir ziel"}}},
            {"name": "tool_result", "event": {"toolCallId": tool, "toolName": tool, "content": []}},
            {"name": "context", "event": {"messages": []}},
        ])
    weitere = node_lauf(tmp_path / "abbildung", "pi", actions)
    assert [c["tool_name"] for c in weitere["calls"]] == ["Edit", "Bash", "PowerShell"]
    assert [c["tool_input"] for c in weitere["calls"]] == [
        {"file_path": "ziel"}, {"command": "mkdir ziel"}, {"command": "mkdir ziel"}]
    assert all(weitere["out"][i]["returns"][0]["messages"][-1]["role"] == "user" for i in (2, 5, 8))


def test_opencode_hinweis_am_ergebnis(tmp_path):
    aus = node_lauf(tmp_path, "oc", [
        {"name": "execute.before", "event": {"tool": "shell", "id": "a", "input": {"command": "mkdir neu", "workdir": "anderer-ort"}}},
        {"name": "execute.before", "event": {"tool": "apply_patch", "id": "b", "input": {"patchText": patch("*** Add File: neu", "+x")}}},
        {"name": "execute.after", "event": {"tool": "write", "id": "fremd", "result": {"content": []}}},
        {"name": "execute.after", "event": {"tool": "apply_patch", "id": "b", "result": {"content": [{"type": "text", "text": "fertig"}]}}},
        {"name": "execute.after", "event": {"tool": "shell", "id": "a", "result": {"content": []}}},
        {"name": "execute.after", "event": {"tool": "shell", "id": "a", "result": {"content": []}}},
    ])
    assert aus["out"][2]["event"]["result"]["content"] == []
    assert aus["out"][3]["event"]["result"]["content"] == [
        {"type": "text", "text": "fertig"}, {"type": "text", "text": "Orts-Hinweis: Probe"}]
    assert aus["out"][4]["event"]["result"]["content"] == [{"type": "text", "text": "Orts-Hinweis: Probe"}]
    assert aus["out"][5]["event"]["result"]["content"] == []
    assert aus["calls"][0]["cwd"].endswith("anderer-ort")
    assert aus["calls"][1]["tool_name"] == "apply_patch"
    assert aus["calls"][1]["tool_input"]["command"].startswith("*** Begin Patch")
    actions = [{"name": "execute.before", "event": {"id": "lesen", "tool": "read", "input": {"path": "a"}}}]
    for tool in ("write", "edit", "bash"):
        actions.extend([
            {"name": "execute.before", "event": {"id": tool, "tool": tool, "input": {"path": "ziel", "command": "mkdir ziel"}}},
            {"name": "execute.after", "event": {"id": tool, "tool": tool, "result": {"content": []}}},
        ])
    weitere = node_lauf(tmp_path / "abbildung", "oc", actions)
    assert [c["tool_name"] for c in weitere["calls"]] == ["Write", "Edit", "Bash"]
    assert all(weitere["out"][i]["event"]["result"]["content"][-1]["text"] == "Orts-Hinweis: Probe" for i in (2, 4, 6))


@pytest.mark.schwer(
    warum_nicht_leichter="Haengender Kern muss an der echten Node/Python-Grenze nach 5000 ms durchlassen (je Anschluss)",
    zustaendig="ticket-5431",
)
def test_kaputte_pruefung_aendert_kein_urteil(welt, monkeypatch, capsys, tmp_path):
    codex, agy, _, kern, ort = welt
    for fehler in (SystemExit, RuntimeError):
        def kaputt(*a, **k):
            raise fehler()
        monkeypatch.setattr(kern, "hinweis", kaputt)
        assert aufruf(codex, {"tool_name": "Bash", "tool_input": {"command": "mkdir neu"},
                              "cwd": str(ort)}, monkeypatch, capsys) is None
        assert aufruf(agy, agy_payload(ort), monkeypatch, capsys) == {"decision": "allow"}
    monkeypatch.setattr(kern, "hinweis", lambda *a, **k: {"unsinn": True})
    assert aufruf(codex, {"tool_name": "Bash", "tool_input": {"command": "mkdir neu"},
                          "cwd": str(ort)}, monkeypatch, capsys) is None
    assert aufruf(agy, agy_payload(ort), monkeypatch, capsys) == {"decision": "allow"}
    with monkeypatch.context() as m:
        m.setitem(sys.modules, "checks.orte_hinweis", None)
        assert aufruf(codex, {"tool_name": "apply_patch", "tool_input": {
            "command": patch("*** Add File: neu", "+x")}, "cwd": str(ort)}, m, capsys) is None
        assert aufruf(agy, agy_payload(ort), m, capsys) == {"decision": "allow"}
    # H1/V3: statt fester Schlafzeit eine freizugebende Sperre und eine kleine Test-Naht.
    fertig = threading.Event()
    monkeypatch.setattr(kern, "hinweis", lambda *a, **k: fertig.wait() or "zu spaet")
    monkeypatch.setattr(codex, "ORTE_SEKUNDEN", 0.01)
    monkeypatch.setattr(agy, "ORTE_SEKUNDEN", 0.01)
    try:
        assert aufruf(codex, {"tool_name": "Bash", "tool_input": {"command": "mkdir neu"},
                              "cwd": str(ort)}, monkeypatch, capsys) is None
        assert aufruf(agy, agy_payload(ort), monkeypatch, capsys) == {"decision": "allow"}
    finally:
        fertig.set()
    for befehl in ("kaputt", "haengt"):
        aus = node_lauf(tmp_path / ("pi-" + befehl), "pi", [
            {"name": "tool_call", "event": {"toolCallId": "a", "toolName": "bash", "input": {"command": befehl}}},
            {"name": "tool_result", "event": {"toolCallId": "a", "toolName": "bash", "content": []}},
            {"name": "context", "event": {"messages": []}},
        ])
        assert all(r["returns"] == [None] for r in aus["out"])
        aus = node_lauf(tmp_path / ("oc-" + befehl), "oc", [
            {"name": "execute.before", "event": {"id": "a", "tool": "shell", "input": {"command": befehl}}},
            {"name": "execute.after", "event": {"id": "a", "tool": "shell", "result": {"content": []}}},
        ])
        assert all(r["returns"] == [None] for r in aus["out"])
        assert aus["out"][-1]["event"]["result"]["content"] == []


def test_gesperrter_aufruf_bleibt_gesperrt_ohne_hinweis(welt, monkeypatch, capsys, tmp_path):
    codex, agy, _, kern, ort = welt
    calls = []
    monkeypatch.setattr(kern, "hinweis", lambda *a, **k: calls.append(a) or "verboten")
    assert aufruf(codex, {"tool_name": "Bash", "tool_input": {"command": "git stash"},
                          "cwd": str(ort)}, monkeypatch, capsys)["decision"] == "block"
    data = agy_payload(ort)
    data["toolCall"] = {"name": "run_command", "args": {"CommandLine": "git stash"}}
    assert aufruf(agy, data, monkeypatch, capsys)["decision"] == "deny"
    assert calls == []
    for reverse in (False, True):
        aus = node_lauf(tmp_path / ("pi-" + str(reverse)), "pi", [
            {"name": "tool_call", "event": {"toolCallId": "blockiert", "toolName": "write", "input": {"path": "neu"}}},
            {"name": "context", "event": {"messages": []}},
        ], gate=True, reverse=reverse)
        assert aus["out"][0]["returns"][-1]["block"] is True
        assert aus["out"][1]["returns"] == [None]
        if not reverse:
            assert aus["calls"] == [], "Gate muss vor der Orts-Pruefung abbrechen"
        aus = node_lauf(tmp_path / ("oc-" + str(reverse)), "oc", [
            {"name": "execute.before", "event": {"id": "blockiert", "tool": "write", "input": {"path": "neu"}}},
            {"name": "execute.after", "event": {"id": "blockiert", "tool": "write", "status": "error", "error": "Probe-Sperre"}},
            {"name": "execute.after", "event": {"id": "blockiert", "tool": "write", "result": {"content": []}}},
        ], gate=True, reverse=reverse)
        assert "KS_GATE_DENY" in aus["out"][0]["returns"][-1]["error"]
        assert aus["out"][2]["event"]["result"]["content"] == []
        if not reverse:
            assert aus["calls"] == []


def test_pi_helferlauf_laedt_orte_erweiterung(welt, monkeypatch, tmp_path, capsys):
    import cli_adapter
    ext = tmp_path / ".pi/extensions"
    ext.mkdir(parents=True)
    for name in ("ks_gate.js", "ks_orte.js"):
        (ext / name).write_text("// probe", encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text("Probe", encoding="utf-8")
    args = cli_adapter._pi_argv("pi", "provider/modell", None, control_root=tmp_path)
    names = [Path(args[i+1]).name for i, a in enumerate(args) if a == "--extension"]
    assert names == ["ks_gate.js", "ks_orte.js"]
    args = cli_adapter._pi_argv("pi", "provider/modell", None, control_root=tmp_path, treue=True)
    assert str(ext / "ks_orte.js") not in args
    # Nur eigene unversionierte Wegwerfdatei im temporaeren Testort entfernen.
    (ext / "ks_orte.js").unlink()
    args = cli_adapter._pi_argv("pi", "provider/modell", None, control_root=tmp_path)
    assert str(ext / "ks_gate.js") in args
    assert "ks_orte.js" in capsys.readouterr().err
