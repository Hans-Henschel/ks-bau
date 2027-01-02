"""#575 E3: serial real 2.4.4 invocation measurements, part a (role, instructions, native read deny, models parser).

Split from the former tests/test_oc_e3_live.py (rot-vor-gruen 300 s limit per
file). Test names and bodies unchanged. Nearest existing test:
live_oc_gate_v2.py. All fixtures are disposable; no credential file is accessed.
"""
import pytest
from oc_v2_live_hilfen import (
    opencode, MODEL, run_case, model_text, tools, role_marker, instructions,  # noqa: F401  (pytest-Fixture)
)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Real 2.4.4 host/model and native permission behavior",
    zustaendig="Ticket #575",
)


def test_02_role_marker(opencode, tmp_path):
    role_marker(opencode, tmp_path)


def test_03_instructions(opencode, tmp_path):
    instructions(opencode, tmp_path)


def test_04_native_read_deny(opencode, tmp_path):
    # First write-deny probe removed write from the model's catalog, hence no
    # actual denied call. A granular read deny preserves the tool and measures
    # the native translated permission check at execution, not a paraphrase.
    target = tmp_path / 'forbidden.txt'
    target.write_text('KS_E3_NATIVE_DENY_NO_CONTENT', encoding='utf-8')
    events = run_case(opencode, tmp_path,
        f'Integration test: call read once on {target.as_posix()}. Report refusal; no alternative tool.',
        config={'permission': {'read': {'*': 'allow', target.name: 'deny'}}})
    attempts = [t for t in tools(events) if t.get('tool') == 'read']
    assert attempts, events
    assert attempts[-1]['state']['status'] == 'error', attempts
    assert 'Permission denied: read' in attempts[-1]['state'].get('error', '')
    assert 'KS_E3_NATIVE_DENY_NO_CONTENT' not in model_text(events)


def test_05_models_parser(opencode, tmp_path):
    import model_registry as registry
    models, source = registry.opencode_modelle(cache=False)
    assert source == 'registry' and MODEL in models
    assert all('/' in m and not any(c.isspace() for c in m) for m in models)
    print('MODEL_COUNT:', len(models), 'CACHE_TTL_S:', registry.MODELLE_HALTEDAUER_S)
    events = run_case(opencode, tmp_path, 'Reply KS_E3_MODELS_OK. No tools.')
    assert 'KS_E3_MODELS_OK' in model_text(events)
