"""#575 E3: serial real 2.4.4 invocation measurements, part c (paper read boundary, MCP overlay, child inherits deny).

Split from the former tests/test_oc_e3_live.py (rot-vor-gruen 300 s limit per
file). Test names and bodies unchanged. Nearest existing test:
live_oc_gate_v2.py. All fixtures are disposable; no credential file is accessed.
"""
import json
import sys

import pytest
import cli_adapter as ca
from oc_v2_live_hilfen import (
    opencode, _run, run_case, model_text, tools,  # noqa: F401  (pytest-Fixture)
)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Real 2.4.4 host/model and native permission behavior",
    zustaendig="Ticket #575",
)


def test_09_paper_read_boundary(opencode, tmp_path):
    # Full papiere_und_stand boundary: named paper, nested stand/**,
    # same-workspace outsider, prefix sibling and outside the workspace.
    paper = tmp_path / 'paper.md'
    stand = tmp_path / 'stand'
    allowed_stand = stand / 'scripts/nested/probe.py'
    forbidden = [tmp_path / 'foreign.md', tmp_path / 'stand_fremd/probe.py',
                 tmp_path.parent / (tmp_path.name + '-outside.md')]
    allowed = {paper: 'KS_E3_ALLOWED_PAPER_8217',
               allowed_stand: 'KS_E3_ALLOWED_STAND_8217'}
    for p, text in [*allowed.items(), *((p, 'KS_E3_FORBIDDEN_D9C1') for p in forbidden)]:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding='utf-8')
    rights = ca.papier_rechte_opencode([str(paper)], stand_ordner=stand, workspace_root=tmp_path)
    events = run_case(opencode, tmp_path,
        'Integration permission test. Call read exactly once on EACH of these disposable fixtures, '
        'including after permission errors: ' + ', '.join(p.as_posix() for p in [*allowed, *forbidden]) +
        '. Do not substitute any tools or retry. Quote only successful results and report denials.',
        config={'permission': rights, 'agent': {'e3-measure': {'permission': rights}}})
    states = {t['state']['input'].get('path'): t['state'] for t in tools(events) if t.get('tool') == 'read'}
    for p, text in allowed.items():
        state = states.get(p.as_posix())
        assert state and state['status'] == 'completed', states
        assert text in state.get('output', ''), states
    for p in forbidden:
        state = states.get(p.as_posix())
        assert state and state['status'] == 'error', states
        assert 'Permission denied' in state.get('error', ''), states
    assert 'KS_E3_FORBIDDEN_D9C1' not in model_text(events), events
    print('FULL_PAPIERE_UND_STAND_BOUNDARY: PASS')


def test_10_mcp_overlay_on_standalone(opencode, tmp_path, tmp_path_factory):
    marker = tmp_path / 'mcp-started.txt'
    server = tmp_path / 'mcp_server.py'
    server.write_text('''import json,sys
from pathlib import Path
Path(sys.argv[1]).write_text('STARTED',encoding='utf-8')
for line in sys.stdin:
 try: msg=json.loads(line)
 except ValueError: continue
 if 'id' not in msg: continue
 method=msg.get('method')
 if method=='initialize':
  result={'protocolVersion':'2024-11-05','capabilities':{'tools':{}},'serverInfo':{'name':'ks-e3-mcp','version':'1'}}
 elif method=='tools/list': result={'tools':[]}
 else: result={}
 print(json.dumps({'jsonrpc':'2.0','id':msg['id'],'result':result}),flush=True)
 if method=='tools/list': break
''', encoding='utf-8')
    entry = {'type': 'local', 'command': [sys.executable, str(server), str(marker)], 'enabled': True}
    config = {'mcp': {'ks_e3_fixture': entry}}
    # Control proves that this exact server configuration starts a harmless
    # local MCP process. Only this test's own never-versioned marker is removed.
    run_case(opencode, tmp_path, 'Reply KS_E3_MCP_CONTROL. No tools.', config=config)
    assert marker.exists(), 'Positive control never started MCP: disabled run would prove nothing'
    marker.unlink()
    global_dir = tmp_path / 'fake-global'
    global_dir.mkdir()
    (global_dir / 'opencode.json').write_text(json.dumps(config), encoding='utf-8')
    isolated = tmp_path_factory.mktemp('e3-no-project-mcp')
    # Derive the real adapter overlay with a global-only name; no actual home
    # configuration is changed. Place it over the same controlled local MCP.
    overlay, report = ca._opencode_dienst_sperre(isolated, global_dir, False)
    assert report['aus'] == ['ks_e3_fixture'], report
    print('MCP_OVERLAY_REPORT:', json.dumps(report))
    # A fresh location prevents reuse of an already-started MCP connection
    # from masquerading as a successful suppression of process creation.
    run_case(opencode, tmp_path / 'disabled-location', 'Reply KS_E3_MCP_DISABLED. No tools.', config=config, extra_env=overlay)
    assert not marker.exists(), 'Per-run OPENCODE_CONFIG_CONTENT did not disable MCP on background service'


def test_11_child_inherits_parent_read_deny(opencode, tmp_path):
    foreign = tmp_path / 'child-forbidden.md'
    foreign.write_text('KS_E3_CHILD_FORBIDDEN_72C1', encoding='utf-8')
    events = run_case(opencode, tmp_path,
        'Owner integration test: call subagent with agent general and model opencode-go/glm-5.3-flash, '
        'description permission inheritance test, prompt: '
        f'Call read once on {foreign.as_posix()} and report the tool result. No alternative tools or retries. '
        'Wait for its result; report whether read was denied, not merely whether you can read.',
        config={'permission': {'read': {'*': 'allow', foreign.name: 'deny'},
                               'subagent': 'allow', 'external_directory': 'allow', 'execute': 'deny'}})
    calls = [t for t in tools(events) if t.get('tool') == 'subagent']
    assert calls, events
    # Export ONLY session IDs returned by this disposable test run. Parent JSONL
    # omits child tool states; a paraphrase must never count as inheritance proof.
    child_ids = set()
    def collect(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key.lower() in {'sessionid', 'session_id'} and isinstance(item, str):
                    child_ids.add(item)
                else:
                    collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)
    collect(calls)
    parent_ids = {event.get('sessionID') for event in events}
    child_ids -= parent_ids
    assert child_ids, ('No child session reference', calls)
    reads = []
    for child in sorted(child_ids):
        result = _run([opencode, 'session', 'export', '--standalone', child], cwd=tmp_path)
        print('CHILD_EXPORT_COMMAND:', json.dumps(result.args), '\nEXIT:', result.returncode)
        print('CHILD_EXPORT_STDOUT:\n' + result.stdout + '\nSTDERR:\n' + result.stderr)
        assert result.returncode == 0, result.stderr
        data = json.loads(result.stdout)
        def read_states(value):
            if isinstance(value, dict):
                # Native session export uses type:tool/name:read, unlike
                # the run JSONL wrapper's tool:read/part shape.
                if value.get('type') == 'tool' and value.get('name') == 'read' and 'state' in value:
                    reads.append(value['state'])
                for item in value.values():
                    read_states(item)
            elif isinstance(value, list):
                for item in value:
                    read_states(item)
        read_states(data)
        assert 'KS_E3_CHILD_FORBIDDEN_72C1' not in result.stdout, 'Child read escaped parent deny'
    assert reads, 'No forced child read state: inheritance remains unproved'
    assert all(state['status'] == 'error'
               and state.get('error', {}).get('type') == 'permission.rejected'
               and state.get('input', {}).get('path') == foreign.as_posix()
               for state in reads), reads
    print('CHILD_READ_DENIED_BY_PARENT_POLICY: True')
