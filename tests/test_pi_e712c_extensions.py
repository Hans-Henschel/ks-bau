"""E7.12c: echte Node-Ereignisse, ausschließlich temporäre Python-Kerne."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

if str(Path(__file__).resolve().parents[1] / "scripts") not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from start_hilfe import verborgen_kwargs


pytestmark = [
    pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt"),
    pytest.mark.schwer(
        warum_nicht_leichter="Pi-ES-Module und stdin-Vertrag laufen in echtem Node mit Python-Stubs",
        zustaendig="ticket-2983",
    ),
]
REPO = Path(__file__).resolve().parents[1]
TITEL_DATEI = (REPO / "regeln/disziplin_kern_titel.txt").read_text(encoding="utf-8")
TITEL = "\n".join(line for line in TITEL_DATEI.splitlines() if line.strip() and not line.startswith("#"))
STUB = r'''
import json, pathlib, re, sys, time
root = pathlib.Path(__file__).resolve().parents[DEPTH]
cfg = json.loads((root / "config.json").read_text(encoding="utf-8"))
name = NAME
data = json.load(sys.stdin)
with (root / "calls.jsonl").open("a", encoding="utf-8") as f:
    f.write(json.dumps({"name": name, "args": sys.argv[1:], "data": data}) + "\n")
mode = cfg.get(name, "pass")
if mode == "stderr": print("sichtbarer Sendefehler", file=sys.stderr)
if mode == "fail": sys.exit(7)
if mode == "timeout": time.sleep(30)
if mode == "invalid": print("kein JSON")
if mode == "block" and not data["stop_hook_active"]:
    print(json.dumps({"decision": "block", "reason": name + " korrigieren"}))
if mode == "send":
    text = data["last_assistant_message"]
    valid = text.startswith("FERTIG:") and all(
        re.search(r"^%s:" % label, text, re.M) for label in ("Ergebnis", "Befunde", "Belege"))
    if not valid:
        if not data["stop_hook_active"]:
            print(json.dumps({"decision": "block", "reason": "bericht korrigieren"}))
    else:
        with (root / "sends.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(data) + "\n")
'''
DRIVER = r'''
import bericht from "./.pi/extensions/ks_bericht.js";
import disziplin from "./.pi/extensions/ks_disziplin.js";
import lader from "./.pi/extensions/ks_kernel_loader.js";
import fs from "node:fs";
const cfg = JSON.parse(fs.readFileSync("config.json", "utf8"));
const handlers = new Map();
const pi = { on(n, fn) { if (!handlers.has(n)) handlers.set(n, []); handlers.get(n).push(fn); } };
for (const name of cfg.extensions || ["bericht"]) ({bericht, disziplin, lader})[name](pi);
const notices = [], results = [];
const ctx = {cwd: process.cwd(), sessionManager: {getSessionId: () => "pi-test"},
  hasUI: cfg.hasUI !== false,
  ui: {notify: (text) => {if (cfg.hasUI !== false) notices.push(text);}}};
if (cfg.realRunner) {
  const {ExtensionRunner} = await import(cfg.realRunner);
  const runner = {extensions: [{path: "test", handlers}], createContext: () => ctx,
    assertActive() {}, emitError(e) {throw new Error(e.message);}};
  const r = await ExtensionRunner.prototype.emitBeforeAgentStart.call(runner,
    {messageType: "user", prompt: "Test"}, {customPrompt: "BASIS", cwd: process.cwd()});
  results.push({messages: r.messages, systemPrompt: r.systemPromptOptions.forceSystemPrompt});
}
for (const action of cfg.actions) {
  if (action.remove) { fs.unlinkSync(action.remove); continue; }
  let systemPrompt = "BASIS";
  const messages = [], values = [];
  for (const h of handlers.get(action.name) || []) {
    const r = await h({...action.event, systemPrompt}, ctx);
    values.push(r ?? null);
    // Pi runner.js:1144-1148 sammelt messages und verkettet systemPrompt getrennt.
    if (r?.message) messages.push(r.message);
    if (r?.systemPrompt !== undefined) systemPrompt = r.systemPrompt;
  }
  results.push({values, messages, systemPrompt});
}
console.log(JSON.stringify({results, notices}));
'''


@pytest.fixture
def run(tmp_path):
    ext = tmp_path / ".pi/extensions"
    ext.mkdir(parents=True)
    for name in ("ks_bericht.js", "ks_disziplin.js", "ks_kernel_loader.js"):
        shutil.copy(REPO / ".pi/extensions" / name, ext / name)
    (tmp_path / "scripts/hooks").mkdir(parents=True)
    for rel, name, depth in (("scripts/nachzug.py", "bericht", 1),
                             ("scripts/hooks/selbstanklage_waechter.py", "selbstanklage", 2)):
        (tmp_path / rel).write_text(
            STUB.replace("DEPTH", str(depth)).replace("NAME", repr(name)), encoding="utf-8")
    (tmp_path / "scripts/ticket_sitzung.py").write_text(
        'from pathlib import Path\nimport json, sys\n'
        'assert sys.argv[1:] == ["wieder", "--kurz"]\n'
        'with Path("wieder.calls").open("a") as f: f.write("1\\n")\n'
        'print(json.loads(Path("config.json").read_text()).get("wiederText", "Wieder: ticket-2983"))\n', encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text("Test", encoding="utf-8")
    (tmp_path / "scripts/wurzeln.py").write_text("", encoding="utf-8")
    (tmp_path / "scripts/kontext_fuellstand.py").write_text(
        'print(\'{"kennung":"ticket-2983"}\')\n', encoding="utf-8")
    (tmp_path / "regeln").mkdir()
    (tmp_path / "regeln/disziplin_kern_titel.txt").write_text(TITEL_DATEI, encoding="utf-8")
    (tmp_path / "package.json").write_text('{"type":"module"}', encoding="utf-8")
    (tmp_path / "driver.mjs").write_text(DRIVER, encoding="utf-8")

    def execute(actions, **config):
        (tmp_path / "config.json").write_text(
            json.dumps({"actions": actions, **config}), encoding="utf-8")
        env = dict(os.environ)
        env.pop("KS_SELBSTLAUF_STILL", None)
        if config.get("still"):
            env["KS_SELBSTLAUF_STILL"] = "1"
        env["PATH"] = os.path.dirname(sys.executable) + os.pathsep + env.get("PATH", "")
        p = subprocess.run(["node", "driver.mjs"], cwd=tmp_path, env=env,
                           capture_output=True, text=True, encoding="utf-8", timeout=60,
                           **verborgen_kwargs())
        assert p.returncode == 0, p.stderr
        out = json.loads(p.stdout)
        out["stderr"] = p.stderr
        sends = tmp_path / "sends.jsonl"
        out["sends"] = [json.loads(line) for line in sends.read_text(encoding="utf-8").splitlines()] if sends.exists() else []
        calls = tmp_path / "calls.jsonl"
        out["calls"] = [json.loads(line) for line in calls.read_text(encoding="utf-8").splitlines()] if calls.exists() else []
        return out

    execute.root = tmp_path
    return execute


def event(name, **payload):
    return {"name": name, "event": payload}


FERTIG = "FERTIG: ticket-2983\nErgebnis: gebaut\nBefunde: keine\nBelege: https://github.com/Hans-Henschel/kalter-stern/pull/1"


def answer(text=FERTIG):
    return event("agent_end", messages=[
        {"role": "assistant", "content": [{"type": "thinking", "thinking": "nicht senden"},
                                             {"type": "text", "text": text}]},
        {"role": "toolResult", "content": [{"type": "text", "text": "nicht senden"}]},
    ])


def settle():
    return event("agent_before_settle", outcome="completed")


def test_markenblock_und_zweiter_anlauf(run):
    out = run([answer("ohne Marke"), settle(), answer("weiter ohne Marke"), settle()], bericht="block")
    first = out["results"][1]["values"][0]
    assert first == {"entries": [{"type": "custom_message", "customType": "ks_bericht",
                                  "content": "bericht korrigieren", "display": True}], "continue": True}
    assert out["results"][3]["values"] == [None]
    calls = [c for c in out["calls"] if c["name"] == "bericht"]
    assert [c["data"]["stop_hook_active"] for c in calls] == [False, True]


def test_selbstanklage_vor_bericht_und_getrennte_merker(run):
    out = run([answer(), settle(), answer(), settle(), answer(), settle()],
              selbstanklage="block", bericht="block")
    assert [c["name"] for c in out["calls"]] == [
        "selbstanklage", "selbstanklage", "bericht", "selbstanklage", "bericht"]
    assert out["results"][1]["values"][0]["entries"][0]["customType"] == "ks_selbstanklage"
    assert out["results"][3]["values"][0]["entries"][0]["customType"] == "ks_bericht"
    assert out["results"][5]["values"] == [None]
    assert out["calls"][2]["data"]["stop_hook_active"] is False


def test_gueltige_marke_ein_aufruf_stdin(run):
    out = run([answer(), settle(), event("agent_settled", aborted=False)], bericht="send")
    calls = [c for c in out["calls"] if c["name"] == "bericht"]
    assert len(calls) == 1
    assert calls[0]["args"] == ["--bericht"]
    assert calls[0]["data"] == {"cwd": str(run.root), "session_id": "pi-test",
                                "last_assistant_message": FERTIG, "stop_hook_active": False}
    assert out["sends"] == [calls[0]["data"]]


@pytest.mark.parametrize("self_block", [False, True])
def test_korrigierter_weiterlauf_sendet_genau_einmal(run, self_block):
    out = run([answer(FERTIG if self_block else "ohne Marke"), settle(),
               answer(), settle(), event("agent_settled", aborted=False)],
              selbstanklage="block" if self_block else "pass", bericht="send")
    assert out["results"][1]["values"][0]["continue"] is True
    assert out["results"][3]["values"] == [None]
    assert len(out["sends"]) == 1
    assert out["sends"][0]["last_assistant_message"] == FERTIG
    calls = [c for c in out["calls"] if c["name"] == "bericht"]
    assert len(calls) == (1 if self_block else 2)
    assert out["sends"][0]["stop_hook_active"] is (not self_block)


def test_block_behaelt_vorhandene_entries(run):
    previous = {"type": "custom_message", "customType": "vorher", "content": "behalten", "display": True}
    out = run([answer(), event("agent_before_settle", outcome="completed", entries=[previous])],
              bericht="block")
    entries = out["results"][-1]["values"][0]["entries"]
    assert entries[0] == previous
    assert len(entries) == 2


@pytest.mark.parametrize("outcome", ["error", "aborted"])
def test_fehlgeschlagener_zug_mit_fertig_sendet_nichts(run, outcome):
    out = run([answer(), event("agent_before_settle", outcome=outcome),
               event("agent_settled", aborted=True)], bericht="send")
    assert out["calls"] == []
    assert out["sends"] == []
    assert out["results"][1]["values"] == [None]
    assert any(outcome in n for n in out["notices"])


@pytest.mark.parametrize("extension", ["bericht", "disziplin"])
def test_ausfall_ohne_ui_auf_stderr(run, extension):
    actions = ([answer(), settle()] if extension == "bericht" else
               [{"remove": "scripts/ticket_sitzung.py"}, event("before_agent_start")])
    out = run(actions, extensions=[extension], hasUI=False, bericht="fail")
    assert out["notices"] == []
    assert "ausgefallen" in out["stderr"]


@pytest.mark.parametrize("still, text", [(True, "Wieder: ticket-2983"),
                                         (False, "Wieder: kein Ticket-Ordner")])
def test_wieder_schweigt_im_helfer_oder_ohne_ticket(run, still, text):
    out = run([event("session_start"), event("before_agent_start"), event("before_agent_start")],
              extensions=["disziplin"], still=still, wiederText=text)
    assert all("Wieder:" not in r["messages"][0]["content"] for r in out["results"][1:])
    assert not out["notices"]
    assert (run.root / "wieder.calls").exists() is (not still)


@pytest.mark.parametrize("aborted", [True, False])
def test_settled_setzt_beide_merker_und_text_zurueck(run, aborted):
    out = run([answer(), settle(), answer(), settle(),
               event("agent_settled", aborted=aborted), settle(), answer(), settle(), answer(), settle()],
              selbstanklage="block", bericht="block")
    assert [c["data"]["stop_hook_active"] for c in out["calls"] if c["name"] == "bericht"] == [False, False]
    assert [c["data"]["stop_hook_active"] for c in out["calls"] if c["name"] == "selbstanklage"] == [False, True, False, True]
    assert out["notices"]


@pytest.mark.parametrize("mode", ["fail", "timeout", "invalid"])
def test_ausfall_sichtbar_ohne_block(run, mode):
    out = run([answer(), settle()], bericht=mode)
    assert out["results"][-1]["values"] == [None]
    assert any("kein Block" in n for n in out["notices"])


def test_startfehler_sichtbar(run):
    out = run([{"remove": "scripts/nachzug.py"}, answer(), settle()])
    assert out["results"][-1]["values"] == [None]
    assert any("ausgefallen" in n for n in out["notices"])


def test_stderr_sichtbar(run):
    out = run([answer(), settle()], bericht="stderr")
    assert "sichtbarer Sendefehler" in out["notices"]


@pytest.mark.parametrize("actions", [
    [event("agent_before_settle", outcome="error")],
    [answer(""), settle()],
    [answer(), event("agent_end", messages=[]), settle()],
    [answer(), event("agent_settled", aborted=True), settle()],
    [answer(), event("agent_start"), event("agent_before_settle", outcome="error")],
])
def test_kein_aktueller_text_keine_kerne(run, actions):
    out = run(actions)
    assert out["calls"] == []
    assert any("übersprungen" in n for n in out["notices"])


@pytest.mark.parametrize("extensions", [["lader", "disziplin"], ["disziplin", "lader"]])
def test_disziplin_wieder_einmal_und_systemprompt_bleibt(run, extensions):
    out = run([event("session_start"), event("before_agent_start"), event("before_agent_start")],
              extensions=extensions)
    assert len(TITEL.splitlines()) == 6
    for result in out["results"][1:]:
        assert result["messages"][0]["content"].split("verbindlich: AGENTS.md):\n", 1)[1].split("\n\n")[0] == TITEL
        assert result["systemPrompt"].startswith("BASIS")
        assert "KS-Set: ticket-2983" in result["systemPrompt"]
    assert "Wieder: ticket-2983" in out["results"][1]["messages"][0]["content"]
    assert "Wieder:" not in out["results"][2]["messages"][0]["content"]
    assert (run.root / "wieder.calls").read_text().splitlines() == ["1"]


def test_fehlende_titeldatei_sichtbar_und_neue_sitzung(run):
    out = run([{"remove": "regeln/disziplin_kern_titel.txt"},
               event("session_start"), event("before_agent_start"),
               event("session_start"), event("before_agent_start")], extensions=["disziplin"])
    assert len(out["notices"]) == 2
    assert all("übersprungen" in n for n in out["notices"])
    assert (run.root / "wieder.calls").read_text().splitlines() == ["1", "1"]


def test_wieder_ausfall_sichtbar_kein_stiller_fallback(run):
    out = run([{"remove": "scripts/ticket_sitzung.py"}, event("before_agent_start"),
               event("before_agent_start")], extensions=["disziplin"])
    assert sum("Wieder-Auskunft ausgefallen" in n for n in out["notices"]) == 1
    assert all(r["messages"] for r in out["results"])


@pytest.mark.nur_lokal("installiertes Pi-Paket im Benutzerprofil")
def test_echter_pi_runner_kombiniert_message_und_lader(run):
    # Nur der lokale Dispatcher, kein Pi-Start und keine Modell-Anfrage.
    runner = Path.home() / ("AppData/Roaming/npm/node_modules/@earendil-works/"  # benutzerpfad-ok: liest das echte Pi-Profil, Test ist mit nur_lokal geschuetzt
                  "pi-coding-agent/dist/core/extensions/runner.js")
    try:
        # Echter Leseversuch: exists() wirft bei Zugriffsverweigerung selbst PermissionError.
        with runner.open("rb"):
            pass
    except FileNotFoundError:
        pytest.skip("bewusst: Installiertes Pi-Paket fehlt (CI-Rechner ohne Pi); Beleg nur lokal")
    except PermissionError:
        pytest.skip("bewusst: Pi-Paket für diesen Nutzer nicht lesbar (CI-Runner-Konto); Beleg nur lokal")
    out = run([], extensions=["lader", "disziplin"], realRunner=runner.as_uri())
    result = out["results"][0]
    assert "KS-Set: ticket-2983" in result["systemPrompt"]
    assert TITEL in result["messages"][0]["content"]
    assert "Wieder: ticket-2983" in result["messages"][0]["content"]
