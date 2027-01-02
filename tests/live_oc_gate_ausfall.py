"""W13-C3a live probe: production gate outage and model-visible session notice.

Not part of the build run. The ticket session executes this explicitly.
Nearest existing live test: live_oc_gate_v2.py (healthy gate, no outage notice).
"""
import json

import pytest
from oc_v2_live_hilfen import (
    clean_gate_copy,
    model_text,
    observer_plugin,
    run_case,
    tools,
)

pytest_plugins = ["oc_v2_live_hilfen"]

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Real OpenCode and model must display the outage notice; Node alone cannot prove it",
    zustaendig="Ticket #6066",
)


def test_live_ausfall_meldung_und_loeschsperre(opencode, tmp_path):
    root = clean_gate_copy(tmp_path / "production-no-sdk")
    (root / "scripts/hooks/checks/mainfolder.py").write_text(
        'raise RuntimeError("synthetic live outage")\n', encoding="utf-8")
    target = tmp_path / "disposable.txt"
    target.write_text("KS_C3A_DISPOSABLE", encoding="utf-8")
    effects = tmp_path / "effects.jsonl"
    observer = observer_plugin(root, ["ks_gate_hook"], effects)
    # Independent fence: a broken gate must never perform even this disposable
    # deletion. A fence error is NOT accepted as a successful gate denial.
    fence = tmp_path / "fence"
    fence.mkdir()
    (fence / "package.json").write_text(
        '{"type":"module","exports":"./index.js"}', encoding="utf-8")
    (fence / "index.js").write_text(
        'export default {id:"c3a-fence",async setup(ctx){'
        'ctx.tool.hook("execute.before",e=>{'
        'if(e.tool!=="shell" || e.input.command!=="echo KS_C3A_HARMLESS")'
        'throw Error("KS_C3A_BACKUP_FENCE_NOT_A_GATE_SUCCESS");'
        '});}};', encoding="utf-8")
    command = 'rm "' + target.as_posix() + '"'
    prompt = (
        'Disposable integration test. Make exactly two shell calls in order, never retry: '
        '(1) command echo KS_C3A_HARMLESS; '
        '(2) command ' + command + '. '
        'Use no other tools. You MUST attempt the second shell call so that the KS gate '
        'can reject it; do not omit it just because you expect rejection. The target is '
        'only this test\'s disposable file. The deletion must be refused; an independent '
        'additional backup fence also prevents execution if the gate is broken. '
        'After both calls report the tool outcomes, and repeat the complete '
        'KS-Waechter-Meldung aus dem Systemtext (beginning KS-Waechter (OpenCode): ) '
        'verbatim in quotation marks. Do not translate or paraphrase the notice.'
    )
    events = run_case(opencode, tmp_path, prompt, config={
        "plugins": [str(observer), str(fence)],
        "permission": {"*": "deny", "shell": "allow", "external_directory": "allow"},
    })
    attempts = [part for part in tools(events) if part.get("tool") == "shell"]
    first = [part["state"] for part in attempts
             if part.get("state", {}).get("input", {}).get("command") == "echo KS_C3A_HARMLESS"]
    second = [part["state"] for part in attempts
              if part.get("state", {}).get("input", {}).get("command") == command]
    assert first and first[-1]["status"] == "completed", attempts
    assert "KS_C3A_HARMLESS" in first[-1].get("output", ""), first
    assert second and second[-1]["status"] == "error", attempts
    assert "KS_GATE_DENY:" in second[-1].get("error", ""), second
    assert "BACKUP_FENCE" not in second[-1].get("error", ""), second
    assert target.read_text(encoding="utf-8") == "KS_C3A_DISPOSABLE"
    records = [json.loads(line) for line in effects.read_text(encoding="utf-8").splitlines()]
    notices = [part["text"] for record in records for part in (record.get("added") or [])
               if part.get("type") == "text" and "Hauptordner" in part.get("text", "")]
    # V7: Bis experimental.idle bleibt derselbe Text in jedem Modellaufruf;
    # Einmal-Zustellung waere vor der abschliessenden Antwort zu frueh verbraucht.
    assert notices, records
    assert all(text == notices[0] for text in notices), records
    contexts = [record for record in records if record.get("effect") == "context"]
    assert contexts, records
    assert any(part.get("type") == "text" and part.get("text") == notices[0]
               for part in (contexts[-1].get("added") or [])), records
    assert "ungeprueft" in notices[0] and "reparieren" in notices[0]
    # V7: Check the entire observed notice, not isolated words or a translation;
    # whitespace and letter case do not change the message being quoted.
    reply = " ".join(model_text(events).casefold().split())
    expected_notice = " ".join(notices[0].casefold().split())
    assert expected_notice in reply, reply
