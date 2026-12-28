"""W-F #5431: transportiert Orts-Texte, ohne ein Gate-Urteil zu veraendern.

Abhaengigkeiten: codex/agy Gate, agy Lifecycle, cli_adapter._pi_argv,
checks.orte_hinweis, ablage_zustand, _v4a_patch; JS nur Node/Python-Systemgrenze.
Neue Anschluesse: .pi/extensions/ks_orte.js, .opencode/plugins/ks_orte/{index.js,package.json}.
Saubere/unveraenderte Abhaengigkeiten: Orts-Kern, bestehende pi/OC-Gates und Melder.
Runde 2 / Verify RED: falsche Shell-Grammatik, Verlust fertiger Patch-Texte,
5-s-Abholschloss mit leeren Schreibungen und Orts-Ladung in schreiblosen Laeufen.
Betroffene Dateien: codex_gate_adapter.py, agy_gate_adapter.py,
agy_lifecycle_adapter.py, cli_adapter.py, OC ks_orte/index.js, dieses Testmodul,
test_cli_adapter.py (Ruecknahme Runde 1) und Doku 11y.
Abhaengigkeiten unveraendert/sauber: Orts-Kern, ablage_zustand, _v4a_patch,
pi ks_orte, beide bestehenden JS-Gates und die Python-Sperrpruefungen.
Neue Dateien/Inventar-Ergaenzungen: leer.
Runde 3, notwendigkeit: muss. Vor Aenderung betroffene Dateien: dieser Test,
codex_gate_adapter.py (Direktstart-Budget), agy_gate_adapter.py (nur Orts-Basis),
.pi/extensions/ks_orte.js (Pfadnormalisierung), Doku 11y.
Abhaengigkeiten unveraendert/sauber: Orts-Kern, Parser, Sperrpruefungen,
agy Lifecycle, cli_adapter, OpenCode-Plugin (echte 5000-ms-Grenze bleibt).
Verify RED: S1 verliert fertigen Text am echten Kindprozess; S2 ignoriert Cwd;
S3 reicht rohe statt der vom pi-Werkzeug normalisierten Pfade weiter.
Runde 4, notwendigkeit: muss. Betroffen: dieses Testmodul, pi ks_orte,
codex_gate_adapter._orte_hinweis und Doku 11y. Abhaengigkeiten sauber/unveraendert:
cli_adapter.cmd_run/_pi_argv (nun echt getestet), agy, OC, Orts-Kern, Parser,
alle Sperrpruefungen. Neue Dateien/Inventar-Ergaenzungen: leer.
Verify RED: pi bestaetigt fehlerhafte write/edit; Patch-Ablauf ohne ersten
Treffer bleibt ungemeldet. Nachbarn pruefen nur Erfolg bzw. fertige Teiltexte.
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
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
from start_hilfe import verborgen_kwargs  # noqa: E402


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
if (cfg.platform) Object.defineProperty(process, 'platform', {value: cfg.platform});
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


def node_lauf(tmp_path, kind, actions, gate=False, reverse=False, extra_env=None, platform=None,
              echter_adapter=False):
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
    if echter_adapter:
        # S1: echter Direktstart und Parser, nur der haengende Kern ist Test-Double.
        for rel in ("scripts/hooks/codex_gate_adapter.py", "scripts/hooks/_v4a_patch.py"):
            shutil.copy(ROOT / rel, tmp_path / rel)
        (tmp_path / "scripts/hooks/checks/orte_hinweis.py").write_text(
            'import threading\n'
            'def hinweis(tool, args, *a, **k):\n'
            '    if args["file_path"] == "eins": return "Orts-Hinweis: schon gefunden"\n'
            '    threading.Event().wait()\n', encoding="utf-8")
    for rel in ("scripts/hooks/pi_gate_adapter.py", "scripts/hooks/opencode_gate_adapter.py"):
        (tmp_path / rel).write_text('import sys\nprint(\'{"erlaubt":false,"grund":"Probe-Sperre"}\')\n'
                                   'print("Probe-Sperre", file=sys.stderr)\nsys.exit(2)\n', encoding="utf-8")
    (tmp_path / "package.json").write_text('{"type":"module"}', encoding="utf-8")
    (tmp_path / "driver.mjs").write_text(JS_DRIVER, encoding="utf-8")
    (tmp_path / "config.json").write_text(json.dumps({"kind": kind, "actions": actions, "gate": gate, "reverse": reverse, "platform": platform}), encoding="utf-8")
    shell = tmp_path / "bash.exe"
    shell.write_bytes(b"probe")
    env = dict(os.environ, SHELL=str(shell), MSYSTEM="")
    env.update(extra_env or {})
    env.update(KS_ABLAGE_ORDNER=str(tmp_path / "ablage_zustand"),
               PATH=str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", ""))
    p = subprocess.run([shutil.which("node"), "driver.mjs"], cwd=tmp_path, env=env,
                       stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", timeout=30,
                       **verborgen_kwargs())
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
    # S3: pi schreibt resolveToCwd(path), daher denselben absoluten Pfad pruefen.
    assert aus["calls"][0]["tool_input"] == {"file_path": str(tmp_path / "neu")}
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
        {"file_path": str(tmp_path / "abbildung" / "ziel")}, {"command": "mkdir ziel"}, {"command": "mkdir ziel"}]
    assert all(weitere["out"][i]["returns"][0]["messages"][-1]["role"] == "user" for i in (2, 5, 8))


def test_pi_gescheiterter_schreibaufruf_ohne_hinweis(tmp_path):
    """U1: Nachbar Einmal-Test kennt nur erfolgreiche Werkzeug-Ergebnisse."""
    for tool in ("write", "edit", "bash", "powershell"):
        aus = node_lauf(tmp_path / tool, "pi", [
            {"name": "tool_call", "event": {"toolName": tool, "toolCallId": "a",
             "input": {"path": "neu", "command": "mkdir neu"}}},
            {"name": "tool_result", "event": {"toolName": tool, "toolCallId": "a",
             "isError": True, "content": []}},
            {"name": "context", "event": {"messages": []}},
            {"name": "context", "event": {"messages": []}},
        ])
        assert len(aus["calls"]) == 1
        assert aus["out"][0]["returns"] == [None]
        assert aus["out"][1]["returns"] == [None]
        if tool in ("write", "edit"):
            assert aus["out"][2]["returns"] == [None], "Fehlgeschlagener Schreibaufruf bestaetigt Hinweis"
        else:
            assert "Orts-Hinweis:" in aus["out"][2]["returns"][0]["messages"][-1]["content"]
        assert aus["out"][3]["returns"] == [None]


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
    args = cli_adapter._pi_argv("pi", "provider/modell", None, control_root=tmp_path, bau_modus=True)
    names = [Path(args[i+1]).name for i, a in enumerate(args) if a == "--extension"]
    assert names == ["ks_gate.js", "ks_orte.js"]
    args = cli_adapter._pi_argv("pi", "provider/modell", None, control_root=tmp_path, treue=True)
    assert str(ext / "ks_orte.js") not in args
    # Nur eigene unversionierte Wegwerfdatei im temporaeren Testort entfernen.
    (ext / "ks_orte.js").unlink()
    args = cli_adapter._pi_argv("pi", "provider/modell", None, control_root=tmp_path, bau_modus=True)
    assert str(ext / "ks_gate.js") in args
    assert "ks_orte.js" in capsys.readouterr().err


def test_shell_name_folgt_der_wirklichen_shell(welt, monkeypatch, capsys, tmp_path):
    """Nur Runde 2: alter Shell-/Patch-Test faengt keine PowerShell-Grammatik."""
    codex, agy, lifecycle, kern, ort = welt
    echt = kern.hinweis
    calls = []

    def messen(name, *args, **kwargs):
        calls.append(name)
        return echt(name, *args, **kwargs)

    monkeypatch.setattr(kern, "hinweis", messen)
    for platform, name, command in (("win32", "PowerShell", "New-Item -ItemType Directory -Path neu"),
                                     ("linux", "Bash", "mkdir neu")):
        monkeypatch.setattr(sys, "platform", platform)
        aus = aufruf(codex, {"tool_name": "Bash", "tool_input": {"command": command},
                            "cwd": str(ort)}, monkeypatch, capsys)
        assert calls[-1] == name
        assert "Orts-Hinweis:" in aus["hookSpecificOutput"]["additionalContext"]
        payload = agy_payload(ort)
        payload["toolCall"] = {"name": "run_command", "args": {"CommandLine": command}}
        assert aufruf(agy, payload, monkeypatch, capsys) == {"decision": "allow"}
        assert calls[-1] == name
        assert "Orts-Hinweis:" in lifecycle._orte_abholen(payload)
    monkeypatch.setattr(sys, "platform", "win32")
    tief = ort / "tief"
    tief.mkdir()
    command = "mkdir " + str(tief / "neu").replace("/", "\\")
    assert aufruf(codex, {"tool_name": "Bash", "tool_input": {"command": command},
                          "cwd": str(ort)}, monkeypatch, capsys) is None
    payload["toolCall"]["args"]["CommandLine"] = command
    assert aufruf(agy, payload, monkeypatch, capsys) == {"decision": "allow"}
    assert lifecycle._orte_abholen(payload) == ""
    # OpenCode-Direktstart: schon bestimmte Bash darf unter Windows NICHT
    # nachtraeglich durch die Codex-Host-Heuristik zu PowerShell werden.
    daten = {"tool_name": "Bash", "tool_input": {"command": "New-Item -ItemType Directory -Path neu"},
             "cwd": str(ort)}
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(
        io.BytesIO(json.dumps(daten).encode()), encoding="utf-8"))
    assert codex._orte_direkt() == 0
    assert capsys.readouterr().out == ""
    assert calls[-1] == "Bash"

    # Systemgrenze: nur ausfuehrbare Pfade nachbilden, keine echte Shell starten.
    binaries = tmp_path / "bin"
    binaries.mkdir()
    for name in ("pwsh.exe", "bash.exe", "fish.exe"):
        (binaries / name).write_bytes(b"probe")
    for nummer, (shell, expected) in enumerate(((str(binaries / "bash.exe"), "Bash"),
                                               ("", "PowerShell"),
                                               (str(binaries / "pwsh.exe"), "PowerShell"),
                                               (str(binaries / "fish.exe"), None))):
        aus = node_lauf(tmp_path / str(nummer), "oc", [
            {"name": "execute.before", "event": {"id": "a", "tool": "shell",
             "input": {"command": "New-Item neu"}}},
            {"name": "execute.after", "event": {"id": "a", "result": {"content": []}}},
        ], extra_env={"SHELL": shell, "MSYSTEM": "", "PATH": str(binaries)}, platform="win32")
        assert [c["tool_name"] for c in aus["calls"]] == ([] if expected is None else [expected])
        content = aus["out"][-1]["event"]["result"]["content"]
        assert bool(content) == (expected is not None)


def test_patch_mit_vielen_dateien_liefert_gefundene_hinweise(welt, monkeypatch, capsys):
    """Der normale Patch-Test wartet nicht mitten in der zweiten Datei."""
    codex, _, _, kern, ort = welt
    monkeypatch.setattr(codex, "ORTE_SEKUNDEN", 0.02)  # V3: Produktgrenze als Naht.
    monkeypatch.setattr(codex, "ORTE_DIREKT_SEKUNDEN", 0.02)  # S1 hat eigenes inneres Budget.
    data = {"tool_name": "apply_patch", "cwd": str(ort), "tool_input": {"command": patch(
        "*** Add File: eins", "+x", "*** Add File: zwei", "+x", "*** Add File: drei", "+x")}}
    for direkt in (False, True):
        freigabe, beendet = threading.Event(), threading.Event()
        calls = []

        def hinweis(tool, args, *a, **k):
            calls.append(args["file_path"])
            if args["file_path"] == "eins":
                return "Orts-Hinweis: schon gefunden"
            try:
                freigabe.wait()
                return "Orts-Hinweis: zu spaet"
            finally:
                beendet.set()

        monkeypatch.setattr(kern, "hinweis", hinweis)
        try:
            if direkt:
                monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(
                    io.BytesIO(json.dumps(data).encode()), encoding="utf-8"))
                assert codex._orte_direkt() == 0
                text = capsys.readouterr().out
            else:
                aus = aufruf(codex, data, monkeypatch, capsys)
                assert aus is not None, "Schon fertige Hinweise gehen bei Patch-Zeitablauf verloren"
                text = aus["hookSpecificOutput"]["additionalContext"]
            assert "Orts-Hinweis: schon gefunden" in text
            assert "zu spaet" not in text
            assert "unvollstaendig" in text
        finally:
            freigabe.set()
            assert beendet.wait(2), "Test-Worker muss freigegeben sein"
        assert calls == ["eins", "zwei"], "Nach Ablauf keine weitere Datei pruefen"


def test_patch_zeitablauf_ohne_treffer_wird_genannt(welt, monkeypatch, capsys):
    """U2: Nachbar Viele-Dateien-Test hat vor dem Ablauf schon einen Treffer."""
    codex, _, _, kern, ort = welt
    monkeypatch.setattr(codex, "ORTE_SEKUNDEN", 0.02)
    monkeypatch.setattr(codex, "ORTE_DIREKT_SEKUNDEN", 0.02)
    for direkt in (False, True):
        for tool, args in (("apply_patch", {"command": patch("*** Add File: neu", "+x")}),
                           ("Bash", {"command": "mkdir neu"}),
                           ("Write", {"file_path": "neu"})):
            freigabe, beendet = threading.Event(), threading.Event()

            def haengt(*a, **k):
                try:
                    freigabe.wait()
                    return "Orts-Hinweis: zu spaet"
                finally:
                    beendet.set()

            monkeypatch.setattr(kern, "hinweis", haengt)
            data = {"tool_name": tool, "tool_input": args, "cwd": str(ort)}
            try:
                if direkt:
                    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(
                        io.BytesIO(json.dumps(data).encode()), encoding="utf-8"))
                    assert codex._orte_direkt() == 0
                    text = capsys.readouterr().out
                elif tool == "Write":
                    text = codex._orte_hinweis(data)  # Codex hat kein eigenes Write-Tool.
                else:
                    aus = aufruf(codex, data, monkeypatch, capsys)
                    text = aus["hookSpecificOutput"]["additionalContext"] if aus else None
                if tool == "apply_patch":
                    assert text and "unvollstaendig" in text, "Patch-Ablauf ohne Treffer bleibt still"
                    assert "zu spaet" not in text
                else:
                    assert not text, "Einzelaufruf bleibt bei Ablauf still"
            finally:
                freigabe.set()
                assert beendet.wait(2), "Test-Worker muss freigegeben sein"
        # Ein Prueffehler ist kein Zeitablauf und bleibt auch beim Patch still.
        def kaputt(*a, **k):
            raise SystemExit(7)
        monkeypatch.setattr(kern, "hinweis", kaputt)
        assert codex._orte_hinweis({"tool_name": "apply_patch", "tool_input": {
            "command": patch("*** Add File: neu", "+x")}, "cwd": str(ort)}) is None


def test_agy_abholen_wartet_kurz(welt, monkeypatch):
    """Vorhandener Einmal-Test prueft weder Schlossbudget noch leere Schreibungen."""
    import ablage_zustand
    _, agy, lifecycle, _, ort = welt
    payload = agy_payload(ort)
    assert lifecycle._orte_abholen(payload) == ""
    assert not Path(ablage_zustand.pfad(agy.ORTE_ABLAGE)).exists()
    payload["toolCall"]["args"]["Path"] = str(ort / "vorhanden")
    (ort / "vorhanden").write_text("x", encoding="utf-8")
    agy._orte_vormerken(payload)
    assert not Path(ablage_zustand.pfad(agy.ORTE_ABLAGE)).exists()
    payload["toolCall"]["args"]["Path"] = str(ort / "neu")
    agy._orte_vormerken(payload)
    datei = Path(ablage_zustand.pfad(agy.ORTE_ABLAGE))
    vorher = datei.read_bytes(), datei.stat().st_mtime_ns
    assert lifecycle._orte_abholen({"conversationId": "fremd"}) == ""
    assert (datei.read_bytes(), datei.stat().st_mtime_ns) == vorher
    aendere = ablage_zustand.aendere
    zeiten = []

    def belegt(name, funktion, **kwargs):
        zeiten.append(kwargs["timeout"])
        return False  # Schloss nicht bekommen: Bestand muss unveraendert bleiben.

    with monkeypatch.context() as m:
        m.setattr(ablage_zustand, "aendere", belegt)
        assert lifecycle._orte_abholen(payload) == ""
    assert zeiten == [0.5]
    assert (datei.read_bytes(), datei.stat().st_mtime_ns) == vorher
    assert aendere is ablage_zustand.aendere
    assert "Orts-Hinweis:" in lifecycle._orte_abholen(payload)
    assert lifecycle._orte_abholen(payload) == ""


def test_nur_schreibende_helferlaeufe_laden_hinweis(welt, monkeypatch, tmp_path):
    """Echter argv-/cmd_run-Weg statt isolierter Bedingung; kein Modell."""
    import cli_adapter as ca
    from test_cli_adapter import _args, _ladelast_lauf
    for nummer, (bau, pruef_art, erwartet) in enumerate(((False, None, False),
                                                       (True, None, True),
                                                       (True, "audit", False))):
        lauf = tmp_path / str(nummer)
        lauf.mkdir()
        prompt = lauf / "prompt.txt"
        prompt.write_text("Harmloser Prompt", encoding="utf-8")
        gesehen_pi = []

        def spawn_pi(argv, *args, **kwargs):
            gesehen_pi.append(argv)
            kwargs["puls"].pi_settled = True  # Fremd-CLI-Ende, wie vorhandene cmd_run-Tests.
            return "ok\n", "", 0

        monkeypatch.delenv("KS_FAKE_CLI", raising=False)
        monkeypatch.setattr(ca, "_resolve_bin", lambda c: "fake-bin")
        monkeypatch.setattr(ca, "_spawn", spawn_pi)
        # cmd_run weist orte_laden selbst zu; der echte argv-Bauer bleibt aktiv.
        assert ca.cmd_run(_args(str(prompt), cli="pi",
            model="commandcode/z-ai/glm-5.3-flash", workspace_root=str(lauf), control_root=str(ROOT),
            erlaube_datei_schreiben=bau, pruef_art=pruef_art)) == ca.EX_OK
        assert len(gesehen_pi) == 1
        argv = gesehen_pi[0]
        namen = [Path(argv[i+1]).name for i, a in enumerate(argv) if a == "--extension"]
        assert ("ks_orte.js" in namen) == erwartet
        monkeypatch.setattr(ca, "_opencode_v2_gate", lambda: (ROOT / ".opencode/plugins/ks_gate_hook").resolve())
        code, _, err, gesehen = _ladelast_lauf(monkeypatch, lauf,
                                              erlaube_datei_schreiben=bau, pruef_art=pruef_art)
        assert code == ca.EX_OK, err
        plugins = json.loads(gesehen["extra_env"][ca.DIENST_SPERRE_ENV])["plugins"]
        assert ("ks_orte" in [Path(p).name for p in plugins]) == erwartet
    # Vorhandene Treue-/werkzeuglos-Tests bleiben unveraendert und laufen separat mit.


@pytest.mark.schwer(
    warum_nicht_leichter="S1 verlangt echten Python-Direktstart unter der echten 5000-ms-Aussengrenze",
    zustaendig="ticket-5431",
)
def test_opencode_teiltexte_kommen_vor_der_aussengrenze(tmp_path):
    """Nachbar test_patch_mit_vielen_dateien prueft nur im Prozess, nicht den Abschuss."""
    aus = node_lauf(tmp_path, "oc", [
        {"name": "execute.before", "event": {"tool": "apply_patch", "id": "a",
         "input": {"patchText": patch("*** Add File: eins", "+x", "*** Add File: zwei", "+x")}}},
        {"name": "execute.after", "event": {"id": "a", "result": {"content": []}}},
    ], echter_adapter=True)
    content = aus["out"][-1]["event"]["result"]["content"]
    assert content, "5000-ms-Aussengrenze vernichtet bereits gefundene Teiltexte"
    assert "Orts-Hinweis: schon gefunden" in content[-1]["text"]
    assert "unvollstaendig" in content[-1]["text"]
    assert "3 s" in content[-1]["text"]


def test_agy_arbeitsordner_des_befehls_zaehlt(welt, monkeypatch, capsys):
    """S2: agy.EXE Schema bei Byte 263963497: Cwd = working directory for the command.

    Nachbar test_agy_vormerken_und_einmal_einsetzen hat keinen Befehls-cwd.
    Relative Form als defensive Anschlussprobe; Schema-Beispiel benutzt absolute Cwd.
    """
    _, agy, lifecycle, kern, ort = welt
    tief = ort / "tief"
    tief.mkdir()
    payload = {"conversationId": "cwd-probe", "cwd": str(tief), "toolCall": {
        "name": "run_command", "args": {"CommandLine": "mkdir neu", "Cwd": str(ort)}}}
    echt = kern.hinweis
    basen = []

    def messen(tool, args, basis, **kwargs):
        basen.append(basis)
        return echt(tool, args, basis, **kwargs)

    monkeypatch.setattr(kern, "hinweis", messen)
    for cwd in (str(ort), ".."):
        payload["toolCall"]["args"]["Cwd"] = cwd
        assert aufruf(agy, payload, monkeypatch, capsys) == {"decision": "allow"}
        assert Path(basen[-1]) == ort
        assert "Orts-Hinweis:" in lifecycle._orte_abholen(payload)
    payload["cwd"] = str(ort)
    payload["toolCall"]["args"]["Cwd"] = "tief"
    assert aufruf(agy, payload, monkeypatch, capsys) == {"decision": "allow"}
    assert Path(basen[-1]) == tief
    assert lifecycle._orte_abholen(payload) == ""
    # Ohne Feld gilt weiterhin die Nutzlast-Basis; Datei-Werkzeuge ignorieren Cwd.
    del payload["toolCall"]["args"]["Cwd"]
    aufruf(agy, payload, monkeypatch, capsys)
    assert Path(basen[-1]) == ort
    assert "Orts-Hinweis:" in lifecycle._orte_abholen(payload)
    payload["toolCall"] = {"name": "write_file", "args": {"Path": "neu", "Cwd": str(tief)}}
    aufruf(agy, payload, monkeypatch, capsys)
    assert Path(basen[-1]) == ort
    assert "Orts-Hinweis:" in lifecycle._orte_abholen(payload)


def test_pi_pfad_wie_pi_aufgeloest(tmp_path):
    """S3: write/edit -> resolveToCwd -> utils/paths.js; Nachbar prueft nur rohe Namen.

    Nur die an Python uebergebenen Pfade messen; niemals echte Wurzeln beschreiben.
    """
    drive = tmp_path.drive[0].lower() if tmp_path.drive else "d"
    pfade = ["neu", "@neu", "~/neu", "@~/neu", "mit\u202fplatz",  # benutzerpfad-ok: nur Textvergleich der Pfad-Aufloesung, kein Dateizugriff
             f"/{drive}/probe/neu", f"/mnt/{drive}/probe/neu", f"/cygdrive/{drive}/probe/neu",
             (tmp_path / "url-probe").as_uri()]
    actions = []
    for tool in ("write", "edit"):
        for i, p in enumerate(pfade):
            id_ = tool + str(i)
            actions.extend([
                {"name": "tool_call", "event": {"toolName": tool, "toolCallId": id_, "input": {"path": p}}},
                {"name": "tool_result", "event": {"toolName": tool, "toolCallId": id_}},
            ])
    actions.append({"name": "context", "event": {"messages": []}})
    aus = node_lauf(tmp_path, "pi", actions)
    erwartet = [str(tmp_path / "neu"), str(tmp_path / "neu"),
                str(Path.home() / "neu"), str(Path.home() / "neu"), str(tmp_path / "mit platz")]  # benutzerpfad-ok: nur Textvergleich der Pfad-Aufloesung, kein Dateizugriff
    erwartet += ([str(Path(f"{drive.upper()}:/probe/neu"))] * 3 if os.name == "nt"
                 else [f"/{drive}/probe/neu", f"/mnt/{drive}/probe/neu", f"/cygdrive/{drive}/probe/neu"])
    erwartet += [str(tmp_path / "url-probe")]
    assert [c["tool_input"]["file_path"] for c in aus["calls"]] == erwartet * 2
    assert "Orts-Hinweis:" in aus["out"][-1]["returns"][0]["messages"][-1]["content"]
