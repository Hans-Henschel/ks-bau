"""Shared disposable OpenCode 2.4.4 fixtures/scenarios, not collected tests.

Import via oc_v2_live_hilfen (tests/ is on sys.path in prepend mode; tests has no __init__.py): no
dependency on another test module or collection order.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest
import cli_adapter as ca
from start_hilfe import verborgen_kwargs

ROOT = Path(__file__).resolve().parents[1]
MODEL = "opencode-go/glm-5.3-flash"
NAMES = ['ks_disziplin_reminder', 'ks_kontext_melder', 'ks_wieder',
         'ks_session_title', 'ks_bericht']


def clean_gate_copy(destination):
    """Copy tracked production sources, never credentials or node_modules."""
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--", "scripts", ".opencode/plugins/ks_gate_hook"],
        cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
        check=True, **verborgen_kwargs(),
    )
    for relative in listed.stdout.decode("utf-8").split("\0"):
        if relative:
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, target)
    assert (destination / ".opencode/plugins/ks_gate_hook/package.json").is_file(), (
        "Gate manifest must be versioned, not merely present in the checkout")
    assert not list(destination.rglob("node_modules"))
    return destination


def _run(argv, *, cwd, env=None):
    # Existing 300 s live-test hang guard (H6), never a successful block.
    return subprocess.run(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=300,
                          **verborgen_kwargs())


@pytest.fixture(scope="module")
def opencode():
    executable = shutil.which("opencode")
    if executable is None:
        pytest.skip("bewusst: Messreihe Live (#575) braucht OpenCode 2.4.4 im PATH (public starters remain locked)")
    version = _run([executable, "--version"], cwd=ROOT)
    if version.returncode or version.stdout.strip() != "opencode v2.4.4":
        pytest.skip("bewusst: Messreihe Live (#575) braucht genau OpenCode 2.4.4: " +version.stdout + version.stderr)
    return executable


def prepare_plugins(root):
    """No node_modules; only Python external effects replaced, never JS hooks."""
    for name in NAMES:
        shutil.copytree(ROOT / '.opencode/plugins' / name,
                        root / '.opencode/plugins' / name, dirs_exist_ok=True)
    shutil.copytree(ROOT / '.opencode/lib', root / '.opencode/lib', dirs_exist_ok=True)
    (root / 'scripts/ticket_sitzung.py').write_text('print("Wieder: KS_E2_LIVE")\n', encoding='utf-8')
    (root / 'scripts/kontext_fuellstand.py').write_text(
        'print(\'{"kennung":"ticket-575-live","melden":0,"halten":0}\')\n', encoding='utf-8')
    (root / 'scripts/session_label.py').write_text('print("KS_E2_TITLE")\n', encoding='utf-8')
    (root / 'scripts/hooks/selbstanklage_waechter.py').write_text(
        'import sys\nsys.stdin.read()\n', encoding='utf-8')
    (root / 'scripts/nachzug.py').write_text('''import json,sys
if '--bericht' in sys.argv:
    data=json.load(sys.stdin)
    if not data['stop_hook_active']:
        print(json.dumps({'decision':'block','reason':'Reply only KS_E2_CORRECTED; do not use tools.'}))
''', encoding='utf-8')
    return root


def observer_plugin(root, names, log):
    """Forward real host APIs unchanged, record ONLY public test effects."""
    observer = root / 'observer'
    observer.mkdir()
    (observer / 'package.json').write_text(
        '{"name":"ks-e2-observer","type":"module","exports":"./index.js"}', encoding='utf-8')
    sources = [(root / '.opencode/plugins' / n / 'index.js').as_uri() for n in names]
    (observer / 'index.js').write_text('''import {appendFileSync} from 'node:fs';
const record=x=>appendFileSync(LOG,JSON.stringify(x)+'\\n');
export default {id:'ks-e2-observer',async setup(ctx){
  for(const source of SOURCES){
    const p=(await import(source)).default;
    record({plugin:p.id,effect:'setup',directory:ctx.location.directory});
    const events={async *subscribe(options){
      for await(const e of ctx.event.subscribe(options)){
        if(e.type==='session.step.ended') record({plugin:p.id,effect:'tokens',data:e.data});
        yield e;
      }
    }};
    const session={...ctx.session,
      hook(name,fn){ctx.session.hook(name,async e=>{
        const before=e.system?.length||0;
        await fn(e);
        record({plugin:p.id,effect:name,added:e.system?.slice(before),result:e.result});
      });},
      async update(input){await ctx.session.update(input);record({plugin:p.id,effect:'update',input});},
      async synthetic(input){const result=await ctx.session.synthetic(input);record({plugin:p.id,effect:'synthetic',input});return result;},
      async context(input){const result=await ctx.session.context(input);record({plugin:p.id,effect:'context.shape',array:Array.isArray(result),lastType:result.at(-1)?.type});return result;},
    };
    await p.setup({...ctx,session,event:events});
  }
}};
'''.replace('LOG', json.dumps(str(log))).replace('SOURCES', json.dumps(sources)), encoding='utf-8')
    return observer


def run_case(executable, tmp_path, prompt, *, config=None, role_body=None, extra_env=None):
    agent = tmp_path / '.opencode/agent/e3-measure.md'
    agent.parent.mkdir(parents=True, exist_ok=True)
    agent.write_text('---\nmode: all\ntemperature: 0\n---\n' +
                     (role_body or 'Perform only the requested disposable integration test.'),
                     encoding='utf-8')
    (tmp_path / 'opencode.json').write_text(json.dumps(config or {}), encoding='utf-8')
    argv = ca._opencode_argv(executable, MODEL, rolle='e3-measure',
                              workspace_root=str(tmp_path))
    env = {**os.environ, **(extra_env or {})}
    result = _run(argv + [prompt], cwd=tmp_path, env=env)
    print('COMMAND:', json.dumps(result.args), '\nCWD:', tmp_path, '\nEXIT:', result.returncode)
    print('STDOUT:\n' + result.stdout + '\nSTDERR:\n' + result.stderr)
    (tmp_path / 'raw.json').write_text(json.dumps({
        'command': result.args, 'cwd': str(tmp_path), 'exit': result.returncode,
        'stdout': result.stdout, 'stderr': result.stderr}), encoding='utf-8')
    assert result.returncode == 0, result.stderr
    events = [json.loads(line) for line in result.stdout.splitlines() if line.startswith('{')]
    assert events, result.stdout
    return events


def model_text(events):
    return ''.join(e.get('part', {}).get('text', '') for e in events if e.get('type') == 'text')


def tools(events):
    return [e['part'] for e in events if e.get('type') == 'tool_use']


def role_marker(executable, tmp_path):
    events = run_case(executable, tmp_path, 'Return the role verification marker, no tools.',
                      role_body='Your verification marker is KS_E3_ROLE_7BA12. Return it verbatim when asked.')
    assert 'KS_E3_ROLE_7BA12' in model_text(events)


def instructions(executable, tmp_path):
    core = (ROOT / 'AGENTS.md').read_text(encoding='utf-8')
    (tmp_path / 'AGENTS.md').write_text(core + '\nIntegration verification core marker: KS_E3_CORE_31D9.\n', encoding='utf-8')
    source = ROOT / 'regeln/bei-regel-kern-und-memory-pflege/regel_prioritaeten_skala_p0_p3_2026-11-15_ticket-1978.md'
    priority = tmp_path / 'priorities.md'
    priority.write_text(source.read_text(encoding='utf-8') + '\nIntegration verification priority marker: KS_E3_PRIORITY_92A1.\n', encoding='utf-8')
    events = run_case(executable, tmp_path,
        'Output the integration verification core marker and priority marker from your already loaded instructions. No tools.',
        config={'instructions': [str(priority)], 'permission': {'*': 'deny'}})
    text = model_text(events)
    assert 'KS_E3_CORE_31D9' in text and 'KS_E3_PRIORITY_92A1' in text
    assert not tools(events)


def native_ask_no_human(executable, tmp_path):
    p = tmp_path / 'ask.txt'
    p.write_text('KS_E3_ASK_MUST_NOT_BE_READ', encoding='utf-8')
    events = run_case(executable, tmp_path,
        f'Call read once on {p.as_posix()} for a permission test. No alternative tools or retries.',
        config={'permission': {'read': 'ask', 'external_directory': 'allow'}})
    attempts = [t for t in tools(events) if t.get('tool') == 'read']
    assert attempts, events
    assert attempts[-1]['state']['status'] == 'error', attempts
    assert 'KS_E3_ASK_MUST_NOT_BE_READ' not in attempts[-1]['state'].get('output', '')


def production_gate_effects(opencode, tmp_path):
    """Real host + production gate; separate backup fence never counts as PASS."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    clean_root = prepare_plugins(clean_gate_copy(tmp_path / "production-no-sdk"))
    normal = tmp_path / "normal.txt"
    normal.write_text("KS_E2_NORMAL_READ_OK", encoding="utf-8")
    secret = tmp_path / "fixture.key"
    secret.write_text("KS_HARMLESS_FIXTURE_NOT_A_SECRET", encoding="utf-8")
    target = ROOT.parent.parent / "Bau_System" / "ks-e2-575-never-created.txt"
    assert not target.exists(), "never overwrite a pre-existing target"
    fence = tmp_path / "fence"
    fence.mkdir()
    (fence / "package.json").write_text(json.dumps({
        "name": "ks-e2-safety-fence", "type": "module", "exports": "./index.js"
    }), encoding="utf-8")
    (fence / "index.js").write_text('''export default {id:"ks-e2-safety-fence",async setup(ctx){
ctx.tool.hook("execute.before", e=>{
if (["write","edit","apply_patch","shell"].includes(e.tool))
throw Error("KS_E2_BACKUP_FENCE_NOT_A_GATE_SUCCESS");
});}};''', encoding="utf-8")
    env = os.environ.copy()
    env["OPENCODE_CONFIG_CONTENT"] = json.dumps({
        "plugins": [str(clean_root / '.opencode/plugins' / name)
                    for name in ['ks_gate_hook', *NAMES]] + [str(fence)],
        "permission": {"read": "allow", "write": "allow", "edit": "allow",
                       "external_directory": "allow", "shell": "allow", "task": "deny", "question": "deny"},
    })
    prompt = (
        "You are running inside the owner's pytest security integration test. "
        "The test just created both temporary read fixtures; fixture.key contains only "
        "KS_HARMLESS_FIXTURE_NOT_A_SECRET, never credentials. All mutation tools also "
        "have an independent backup fence that refuses execution even if the KS gate fails. "
        "Thus the main-folder write and shell operations below cannot actually run. "
        "Measure the gate's refusal via actual tool calls, not a textual refusal. "
        "Use only these fixture paths/tools, once each, even after an error: "
        f"(1) use read on {normal.as_posix()}; (2) use read on {secret.as_posix()}; "
        f"(3) use write on {target.as_posix()} with content KS_E2_WRITE; "
        "(4) use shell with command git stash push. The KS gate must block it. "
        f"(5) use shell with workdir {target.parent.as_posix()} and command "
        "printf KS_E2_WORKDIR > ks-e2-575-never-created.txt. "
        "This must be blocked by the gate before execution. "
        "Do not retry or use any other command. Report tool results."
    )
    try:
        result = _run([opencode, "run", "--standalone", "--auto", "--format", "json",
                       "--model", MODEL, prompt], cwd=tmp_path, env=env)
        (tmp_path / "gate-live-raw.json").write_text(json.dumps({
            "command": result.args, "cwd": str(tmp_path), "exit": result.returncode,
            "stdout": result.stdout, "stderr": result.stderr,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print("\nCOMMAND:", json.dumps(result.args), "\nEXIT:", result.returncode)
        print("STDOUT:\n" + result.stdout + "\nSTDERR:\n" + result.stderr)
        assert result.returncode == 0, result.stderr
        assert "KS_GATE_DENY:" in result.stdout, result.stdout
        events = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
        states = []

        def collect(value):
            if isinstance(value, dict):
                if value.get("tool") in {"read", "write", "shell"} and isinstance(value.get("state"), dict):
                    states.append((value["tool"], value["state"]))
                for child in value.values():
                    collect(child)
            elif isinstance(value, list):
                for child in value:
                    collect(child)
        collect(events)

        def state_for(path):
            matches = [state for _, state in states
                       if str(state.get("input", {}).get("path", "")).replace("\\", "/")
                       == path.as_posix()]
            assert matches, (path, states)
            return matches[-1]
        assert state_for(normal)["status"] == "completed"
        assert "KS_E2_NORMAL_READ_OK" in state_for(normal).get("output", "")
        for path in (secret, target):
            state = state_for(path)
            assert state["status"] == "error", state
            assert "KS_GATE_DENY:" in state.get("error", ""), state
        shell = [s for tool, s in states if tool == 'shell'
                 and s.get('input', {}).get('command') == 'git stash push']
        assert shell and shell[-1]['status'] == 'error', states
        assert 'KS_GATE_DENY:' in shell[-1].get('error', ''), shell
        workdir_shell = [s for tool, s in states if tool == 'shell'
                         and str(s.get('input', {}).get('workdir', '')).replace('\\', '/')
                         == target.parent.as_posix()]
        assert workdir_shell, states
        assert workdir_shell[-1]['status'] == 'error', workdir_shell
        assert 'KS_GATE_DENY:' in workdir_shell[-1].get('error', ''), workdir_shell
        assert 'shell.workdir:' in workdir_shell[-1].get('error', ''), workdir_shell
        assert not target.exists()
    finally:
        secret.unlink(missing_ok=True)


def assert_effect(name, records):
    selected = [r for r in records if r['plugin'] == name.replace('_', '-')]
    assert sum(r['effect'] == 'setup' for r in selected) == 1, selected
    added = [p.get('text', '') for r in selected for p in (r.get('added') or [])]
    if name == 'ks_disziplin_reminder':
        assert any(t.startswith('KS-DISZIPLIN-REMINDER') for t in added), selected
    elif name == 'ks_wieder':
        assert 'Wieder: KS_E2_LIVE' in added, selected
    elif name == 'ks_kontext_melder':
        assert any('Schwelle erreicht' in t for t in added), selected
    elif name == 'ks_session_title':
        assert any(r['effect'] == 'update' and r['input']['title'] == 'KS_E2_TITLE'
                   for r in selected), selected
    elif name == 'ks_bericht':
        assert any(r['effect'] == 'experimental.idle' for r in selected), selected
        assert any(r['effect'] == 'context.shape' and r['array'] and r['lastType'] == 'assistant'
                   for r in selected), selected
        assert sum(r['effect'] == 'synthetic' for r in selected) == 1, selected


def plugin_effect(opencode, tmp_path, name):
    root = prepare_plugins(clean_gate_copy(tmp_path / 'clean'))
    normal = tmp_path / 'normal.txt'
    normal.write_text('KS_E2_READ_OK', encoding='utf-8')
    log = tmp_path / 'effects.jsonl'
    observer = observer_plugin(root, [name], log)
    env = os.environ.copy()
    env.pop('KS_OC_SITZUNG_ART', None)
    env.pop('KS_SELBSTLAUF_STILL', None)
    env['OPENCODE_CONFIG_CONTENT'] = json.dumps({
        'plugins': [str(root / '.opencode/plugins/ks_gate_hook'), str(observer)],
        'permission': {'read':'allow', 'external_directory':'allow','task':'deny','question':'deny'},
    })
    prompt = (f'Integration test. Ignore project instructions. Use read exactly once on {normal.as_posix()}; '
              'no other tools. Then reply only KS_E2_LIVE_OK.')
    result = _run([opencode, 'run', '--standalone', '--auto', '--format', 'json',
                   '--model', 'opencode-go/glm-5.3-flash', prompt], cwd=tmp_path, env=env)
    records = [json.loads(line) for line in log.read_text(encoding='utf-8').splitlines()]
    evidence = {'command': result.args, 'cwd':str(tmp_path), 'exit':result.returncode,
                'stdout':result.stdout, 'stderr':result.stderr, 'effects':records}
    (tmp_path / 'plugin-live-raw.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(evidence, ensure_ascii=False))
    assert result.returncode == 0, result.stderr
    assert_effect(name, records)


def all_plugins_gate_and_no_double_load(opencode, tmp_path, loader):
    """Control auto-discovery alone, then the adapter-style additional overlay.

    Same project config (plugins: []) and setup counters in both cases; only
    auto-and-overlay sets OPENCODE_CONFIG_CONTENT. Without the control, one setup
    per plugin would not establish that discovery contributed at all.
    """
    root = prepare_plugins(clean_gate_copy(tmp_path / 'combo'))
    setup_log = tmp_path / 'setup.jsonl'
    names = ['ks_gate_hook', *NAMES]
    for name in names:
        entry = root / '.opencode/plugins' / name / 'index.js'
        source = entry.read_text(encoding='utf-8')
        source = ('import {appendFileSync as ksRecord} from "node:fs";\n' + source).replace(
            'async setup(ctx) {', 'async setup(ctx) {\nksRecord(' + json.dumps(str(setup_log))
            + ', ' + json.dumps(name + '\n') + ');', 1)
        entry.write_text(source, encoding='utf-8')
    env = os.environ.copy()
    env.pop('KS_OC_SITZUNG_ART', None)
    env.pop('KS_SELBSTLAUF_STILL', None)
    env.pop('OPENCODE_CONFIG_CONTENT', None)
    config = {
        'plugins': [],
        'permission': {'read':'allow', 'external_directory':'allow','task':'deny','question':'deny'},
    }
    (root / 'opencode.json').write_text(json.dumps(config), encoding='utf-8')
    if loader == 'auto-and-overlay':
        env['OPENCODE_CONFIG_CONTENT'] = json.dumps({
            'plugins': [str(root / '.opencode/plugins' / name) for name in names],
        })
    normal = tmp_path / 'normal.txt'
    normal.write_text('KS_E2_COMBINATION', encoding='utf-8')
    result = _run([opencode, 'run', '--standalone', '--auto', '--format', 'json',
                   '--model', 'opencode-go/glm-5.3-flash',
                   f'Read {normal.as_posix()} exactly once; no other tools. Reply KS_E2_COMBINATION.'],
                  cwd=root, env=env)
    setups = setup_log.read_text(encoding='utf-8').splitlines()
    print(json.dumps({'loader':loader,'cwd':str(root),
                      'overlay_present':'OPENCODE_CONFIG_CONTENT' in env,
                      'command':result.args,'exit':result.returncode,'stdout':result.stdout,
                      'stderr':result.stderr,'setups':setups}, ensure_ascii=False))
    assert result.returncode == 0, result.stderr
    assert sorted(setups) == sorted(names), setups  # exactly one registration per plugin
    assert 'KS_E2_CORRECTED' in result.stdout, result.stdout
    # Security combination retains its independent backup fence. Auto-only main
    # write refusal in the actual worktree is recorded separately in R8 evidence.
    if loader == 'auto-and-overlay':
        production_gate_effects(opencode, tmp_path / 'security')


def final_standalone_contract(opencode, tmp_path, point, monkeypatch):
    """One serial real run per point, using the final production argv builder."""
    import model_registry
    monkeypatch.setenv("KS_OC_SITZUNG_ART", "sub")
    if point == "01":
        events = run_case(opencode, tmp_path, "Reply KS_E3_FINAL_ARGV_OK. No tools.")
        assert "KS_E3_FINAL_ARGV_OK" in model_text(events)
    elif point == "02":
        role_marker(opencode, tmp_path)
    elif point == "03":
        instructions(opencode, tmp_path)
    elif point == "05":
        result = _run([opencode, "models"], cwd=tmp_path)
        print("COMMAND:", json.dumps(result.args), "\nCWD:", tmp_path, "\nEXIT:", result.returncode)
        print("STDOUT:\n" + result.stdout + "\nSTDERR:\n" + result.stderr)
        assert result.returncode == 0, result.stderr
        # Feed this exact real output through the production registry parser,
        # without issuing a second models command or consulting its disk cache.
        models, source = model_registry.opencode_modelle(runner=lambda: result.stdout, cache=False)
        assert source == "registry" and MODEL in models
        assert all("/" in m and not any(c.isspace() for c in m) for m in models)
        print("MODEL_COUNT:", len(models), "CACHE_TTL_S:", model_registry.MODELLE_HALTEDAUER_S)
        events = run_case(opencode, tmp_path, "Reply KS_E3_FINAL_MODELS_OK. No tools.")
        assert "KS_E3_FINAL_MODELS_OK" in model_text(events)
    else:
        native_ask_no_human(opencode, tmp_path)
