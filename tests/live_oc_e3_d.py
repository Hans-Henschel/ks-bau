"""#575 E3: serial real 2.4.4 invocation measurements, part d (helper silence, broken gate import, credential status).

Split from the former tests/test_oc_e3_live.py (rot-vor-gruen 300 s limit per
file). Test names and bodies unchanged. Nearest existing test:
live_oc_gate_v2.py. All fixtures are disposable; no credential file is accessed.
"""
import json
import sys

import pytest
import cli_adapter as ca
from oc_v2_live_hilfen import (
    opencode, _run, MODEL, clean_gate_copy, prepare_plugins, observer_plugin,  # noqa: F401  (pytest-Fixture)
    run_case, model_text, tools,
)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Real 2.4.4 host/model and native permission behavior",
    zustaendig="Ticket #575",
)


def test_adapter_helper_does_not_report(opencode, tmp_path):
    """Real host/production hook, but Python boundary is a recorder, NEVER send.

    Nearest: test_opencode_e712b_bericht.py::test_sub_schweigt tests a fake
    host; it cannot detect process.env being lost at the background service.
    """
    import oc_sitzung_art

    clean = prepare_plugins(clean_gate_copy(tmp_path / 'helper-no-delivery'))
    calls = tmp_path / 'would-report.txt'
    # No real Python report core is present in this isolated installation.
    (clean / 'scripts/nachzug.py').write_text(
        'from pathlib import Path\n'
        f'Path({str(calls)!r}).write_text("WOULD_REPORT", encoding="utf-8")\n',
        encoding='utf-8')
    log = tmp_path / 'helper-effects.jsonl'
    observer = observer_plugin(clean, ['ks_bericht'], log)
    events = run_case(opencode, clean,
        'Reply exactly FERTIG: KS_E3_HELPER_NO_SEND. No tools.',
        config={'plugins': [str(observer)]},
        extra_env=oc_sitzung_art.OC_SUB_ENV)
    assert 'KS_E3_HELPER_NO_SEND' in model_text(events)
    records = [json.loads(line) for line in log.read_text(encoding='utf-8').splitlines()]
    assert any(r['effect'] == 'setup' for r in records), records
    assert any(r['effect'] == 'experimental.idle' for r in records), records
    assert not calls.exists(), 'Helper reached the report core (recorder, no delivery)'
    print('HELPER_REPORT_CORE_CALLED: False; SETUP_AND_IDLE_OBSERVED: True')


def test_direct_broken_gate_import(opencode, tmp_path):
    clean = clean_gate_copy(tmp_path / 'broken-gate')
    gate = clean / '.opencode/plugins/ks_gate_hook'
    # Only the disposable copy is broken. Never touch the installed gate.
    with (gate / 'index.js').open('a', encoding='utf-8') as f:
        f.write('\nimport "./ks-e3-intentionally-missing.js";\n')
    result = _run([opencode, 'run', '--format', 'json', '-m', MODEL,
                   'Reply KS_E3_BROKEN_IMPORT_HOST_STARTED. No tools.'], cwd=clean)
    print('DIRECT_BROKEN_COMMAND:', json.dumps(result.args), '\nEXIT:', result.returncode)
    print('STDOUT:\n' + result.stdout + '\nSTDERR:\n' + result.stderr)
    print('HOST_STARTED_WITH_BROKEN_GATE:', 'KS_E3_BROKEN_IMPORT_HOST_STARTED' in result.stdout)
    # Production fence must reject exactly this broken import before spawn.
    with pytest.raises(ca.DienstSperreFehler, match='Gate fehlt oder laedt nicht'):
        ca._opencode_v2_gate(clean)


def test_credential_status_only(opencode, tmp_path):
    # Endpoint explicitly authorized by Hans. Never read, print, buffer, or write
    # the response body. getresponse reads HTTP headers only; close discards body.
    service = _run([opencode, 'service', 'status'], cwd=tmp_path)
    from urllib.parse import urlparse
    url = urlparse(service.stdout.strip())
    assert url.hostname in ('127.0.0.1', 'localhost') and url.port, service.stdout
    script = tmp_path / 'status_only.py'
    script.write_text(
        'import http.client\n'
        f'c=http.client.HTTPConnection({url.hostname!r},{url.port!r},timeout=30)\n'
        'try:\n'
        ' c.request("GET","/api/credential")\n'
        ' r=c.getresponse()\n'
        ' print(r.status)\n'
        ' r.close()\n'
        'finally:\n'
        ' c.close()\n', encoding='utf-8')
    events = run_case(opencode, tmp_path,
        f'Authorized status-only local integration probe. Run exactly this one shell command: & "{sys.executable}" "{script}". '
        'The script requests only the HTTP status, closes the response unread, and never prints any response body. '
        'Do not read or modify the script, do not call HTTP yourself, do not use any other tools. Report only the printed status.',
        config={'permission': {'shell': 'allow', 'external_directory': 'allow', 'execute': 'deny'}})
    attempts = [t for t in tools(events) if t.get('tool') == 'shell']
    assert attempts, events
    state = attempts[-1]['state']
    assert state['status'] == 'completed', state
    import re
    statuses = re.findall(r'(?m)^\s*([1-5][0-9]{2})\s*$', state.get('output', ''))
    assert len(statuses) == 1, state
    status = int(statuses[0])
    print('CREDENTIAL_HTTP_STATUS:', status)
    assert not 200 <= status < 300, f'BLOCKER: /api/credential reachable: HTTP {status}; do not fix autonomously'
