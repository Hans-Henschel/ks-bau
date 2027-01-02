"""#575: measured 2.4.4 stream; V1 recordings are deliberately retained.

Nearest existing coverage: V1 argv and synthetic stream cases in the adapter suite.
Only this replay catches background_wait from an actual V2 subagent invocation.
No host/model/network/notification is started by these unit tests.
"""
import json
from pathlib import Path

import pytest
import adapter_puls
import cli_adapter as ca

FIXTURE = Path(__file__).parent / 'fixtures/cli_struct_v244_opencode_subagent.jsonl'


def test_v2_argv_uses_supported_flags():
    argv = ca._opencode_argv('opencode', 'provider/model', effort='high',
                             workspace_root='disposable-workspace')
    assert argv[argv.index('--log-level') + 1] == 'debug'
    assert argv[argv.index('-m') + 1] == 'provider/model#high'
    assert '--variant' not in argv
    assert '--dir' not in argv  # cmd_run/_spawn supplies the real child cwd.
    assert '--format' in argv and '--agent' in argv


def test_v2_conflicting_variant_is_not_silently_overridden():
    with pytest.raises(ValueError, match='variant'):
        ca._opencode_argv('opencode', 'provider/model#low', effort='high')


def test_v244_adapter_uses_private_server_for_child_environment():
    # Otherwise KS_OC_SITZUNG_ART reaches the CLI but not plugin process.env.
    argv = ca._opencode_argv('opencode', 'provider/model')
    assert '--standalone' in argv


def test_v244_stream_has_no_unknown_events():
    events = [ca._opencode_ereignis_aus_zeile(line)
              for line in FIXTURE.read_text(encoding='utf-8').splitlines()]
    assert events
    assert all(e.kind != adapter_puls.KIND_UNKNOWN for e in events)


def test_v244_background_wait_is_activity_not_answer():
    raw = next(line for line in FIXTURE.read_text(encoding='utf-8').splitlines()
               if json.loads(line)['type'] == 'background_wait')
    event = ca._opencode_ereignis_aus_zeile(raw)
    assert event.kind == adapter_puls.KIND_ACTIVITY
    assert event.source == adapter_puls.SOURCE_CLI
    assert event.session_id == json.loads(raw)['sessionID']
    assert not event.text


def _wfix12_retry_line():
    # Measured top-level shape: ticket-4649 log lines 363/1116 (#4822).
    # The truncated provider error is completed synthetically, not a recording.
    return json.dumps({
        'type': 'retry', 'timestamp': 1797469745539,
        'sessionID': 'test-session', 'messageID': 'test-message',
        'attempt': 2, 'nextRetryAt': 1797469747518,
        'error': {'type': 'provider.transient', 'message': 'Please retry'}})


@pytest.mark.parametrize('raw', [_wfix12_retry_line(), '{"type":"retry"}'])
def test_wfix12_retry_ist_statusmeldung(raw):
    # Nearest: background_wait activity test; it never sends type=retry.
    event = ca._opencode_ereignis_aus_zeile(raw)
    assert event.kind == adapter_puls.KIND_ACTIVITY
    assert event.source == adapter_puls.SOURCE_CLI
    assert not event.text
    assert 'retry' in event.status
    if 'attempt' in json.loads(raw):
        assert event.session_id == 'test-session'


def test_v244_unknown_future_type_still_fails_closed():
    event = ca._opencode_ereignis_aus_zeile(json.dumps({
        'type': 'unmeasured_future_event', 'sessionID': 'test-session'}))
    assert event.kind == adapter_puls.KIND_UNKNOWN
    assert event.source == adapter_puls.SOURCE_UNKNOWN
