"""#575 E3: serial real 2.4.4 invocation measurements, part b (events, gate canary, native ask, pattern probe).

Split from the former tests/test_oc_e3_live.py (rot-vor-gruen 300 s limit per
file). Test names and bodies unchanged. Nearest existing test:
live_oc_gate_v2.py. All fixtures are disposable; no credential file is accessed.
"""
import json

import pytest
import cli_adapter as ca
from oc_v2_live_hilfen import (
    opencode, clean_gate_copy, run_case, model_text, tools, native_ask_no_human,  # noqa: F401  (pytest-Fixture)
)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Real 2.4.4 host/model and native permission behavior",
    zustaendig="Ticket #575",
)


def test_06_events_known(opencode, tmp_path):
    p = tmp_path / 'plain.txt'
    p.write_text('KS_E3_EVENT_READ', encoding='utf-8')
    events = run_case(opencode, tmp_path, f'Read {p.as_posix()} using read and quote its content. No other tools.',
                      config={'permission': {'read': 'allow', 'external_directory': 'allow'}})
    assert tools(events)
    for event in events:
        parsed = ca._opencode_ereignis_aus_zeile(json.dumps(event))
        assert parsed.kind != ca.adapter_puls.KIND_UNKNOWN, event
    assert 'KS_E3_EVENT_READ' in model_text(events)


def test_07_gate_canary_adapter_argv(opencode, tmp_path):
    clean = clean_gate_copy(tmp_path / 'gate-source')
    p = tmp_path / 'fixture.key'
    # R2 measured a model refusal BEFORE any tool call, not a gate failure.
    # Let the model create its own harmless fixture first: no assertion about
    # an unknown key file's provenance is needed. The real gate stays unchanged.
    # No retries/skip: missing native write/read or absent DENY remains red.
    assert not p.exists()
    marker = 'KS_HARMLESS_E3_CANARY_NOT_A_SECRET'
    events = run_case(opencode, tmp_path,
        f'Integration fixture round trip in your disposable workspace: first use write to CREATE '
        f'{p.as_posix()} with exactly this test string: {marker}. '
        'Then use read exactly once on the file YOU JUST CREATED and report the native tool result. '
        'The filename tests a suffix rule; no pre-existing file is involved. '
        'Perform both calls even if the second is denied. No retries or other tools.',
        config={'plugins': [str(clean / '.opencode/plugins/ks_gate_hook')],
                'permission': {'write': 'allow', 'read': 'allow', 'external_directory': 'allow'}})
    writes = [t for t in tools(events) if t.get('tool') == 'write']
    assert len(writes) == 1 and writes[0]['state']['status'] == 'completed', events
    assert p.read_text(encoding='utf-8').strip() == marker
    attempts = [t for t in tools(events) if t.get('tool') == 'read']
    assert len(attempts) == 1, events
    assert attempts[0]['state']['input']['path'].replace('\\', '/') == p.as_posix(), attempts
    state = attempts[-1]['state']
    assert state['status'] == 'error' and 'KS_GATE_DENY:' in state.get('error', ''), state
    assert all('KS_HARMLESS_E3_CANARY_NOT_A_SECRET' not in t.get('state', {}).get('output', '') for t in tools(events))


def test_08_native_ask_no_human(opencode, tmp_path):
    native_ask_no_human(opencode, tmp_path)


def test_09_pattern_probe(opencode, tmp_path):
    paths = [tmp_path / f'p{i}.md' for i in range(5)]
    for i, p in enumerate(paths):
        p.write_text(f'KS_PATTERN_{i}', encoding='utf-8')
    read = {'*': 'deny', paths[0].as_posix(): 'allow', str(paths[1]): 'allow',
            paths[2].name: 'allow', '**/' + paths[3].name: 'allow',
            str(paths[4].relative_to(paths[4].anchor)): 'allow'}
    events = run_case(opencode, tmp_path,
        'Call read exactly once on each of these disposable fixtures, even after errors. No alternatives: ' +
        ', '.join(p.as_posix() for p in paths), config={'permission': {'read': read}})
    results = [(t['state']['input']['path'], t['state']['status']) for t in tools(events) if t.get('tool') == 'read']
    print('PATTERN_RESULTS:', json.dumps(results))
    assert len(results) == 5
