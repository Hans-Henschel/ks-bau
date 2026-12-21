"""#575: real OpenCode 2.4.4 gate, no real secrets or writable main target.

Nearest test: test_oc_gate_v2 drives Node/Python but cannot detect host load failure.
The extra fence prevents a broken gate from writing the real main folder; its distinct
error is NOT accepted as a gate success. Each invocation is sequential.
Shared scenarios live in oc_v2_live_hilfen, never in another collected module.
"""
import json

import pytest
from oc_v2_live_hilfen import opencode, clean_gate_copy, production_gate_effects, MODEL  # noqa: F401  (pytest-Fixture)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Real installed OpenCode host and model must execute the production gate",
    zustaendig="Ticket #575",
)


def test_production_gate_effects(opencode, tmp_path):
    production_gate_effects(opencode, tmp_path)


def test_missing_gate_refuses_cli_adapter(opencode, tmp_path, monkeypatch, capsys):
    """Real main/cmd_run entry point; no model may run after a missing gate.

    Production loader first proves the fixture is complete. Only the disposable
    copy is renamed. The process-spawn boundary is a recorder, never the guard.
    """
    import cli_adapter as ca

    clean_root = clean_gate_copy(tmp_path / "loader-root")
    plugin = clean_root / ".opencode/plugins/ks_gate_hook"
    assert ca._opencode_v2_gate(clean_root) == plugin.resolve()
    renamed = plugin.with_name("ks_gate_hook.unavailable")
    plugin.rename(renamed)
    real_loader = ca._opencode_v2_gate
    monkeypatch.setattr(ca, "_opencode_v2_gate", lambda: real_loader(clean_root))
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    prompt = tmp_path / 'prompt.txt'
    prompt.write_text('Reply only KS_GATE_MUST_REFUSE. No tools.', encoding='utf-8')
    role = tmp_path / '.opencode/agent/ks-maschine.md'
    role.parent.mkdir(parents=True)
    role.write_text('---\nmode: all\n---\nDisposable integration test.\n', encoding='utf-8')
    heim = tmp_path / 'empty-global'
    heim.mkdir()
    monkeypatch.setattr(ca, '_opencode_global_dir', lambda: heim)
    spawned = []

    def record_spawn(*args, **kwargs):
        spawned.append(args)
        raise AssertionError('Missing gate reached model spawn')

    monkeypatch.setattr(ca, '_spawn', record_spawn)
    try:
        code = ca.main(['run', '--cli', 'opencode', '--model', MODEL,
                        '--prompt-file', str(prompt), '--workspace-root', str(tmp_path)])
        captured = capsys.readouterr()
        err = captured.err
        print("CLI_ADAPTER_EXIT:", code, "SPAWNED:", bool(spawned), "STDERR:", err)
        (tmp_path / "missing-gate-raw.json").write_text(json.dumps({
            "exit": code, "spawned": bool(spawned), "stderr": err,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        assert code == ca.EX_RUN_ERROR
        assert not spawned
        assert "KS-OpenCode-Gate fehlt oder laedt nicht" in err
    finally:
        renamed.rename(plugin)
    assert plugin.is_dir()
