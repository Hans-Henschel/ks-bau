"""Direct-start canary: real production import/registration, no model/network.

Nearest: live_oc_e3_d::test_direct_broken_gate_import shows a silent host.
These tests require a standalone, automatable nonzero signal for that failure.
"""
import importlib
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import orca_ticket

from oc_v2_live_hilfen import clean_gate_copy

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Canary laedt den echten Gate-Plugin-Import ueber oc_v2_live_hilfen, das Kindprozesse (node) startet; ohne Prozess kein belastbares Nonzero-Signal",
    zustaendig="#575")


def load_canary():
    path = Path(__file__).resolve().parents[1] / 'scripts/opencode_gate_canary.py'
    spec = importlib.util.spec_from_file_location('opencode_gate_canary', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_healthy_gate(tmp_path, capsys):
    clean = clean_gate_copy(tmp_path)
    assert load_canary().main(['--root', str(clean)]) == 0
    assert 'KS_GATE_CANARY_OK' in capsys.readouterr().out


def test_broken_direct_gate_is_loud(tmp_path, capsys):
    clean = clean_gate_copy(tmp_path)
    entry = clean / '.opencode/plugins/ks_gate_hook/index.js'
    with entry.open('a', encoding='utf-8') as stream:
        stream.write('\nimport "./intentionally-missing-e3.js";\n')
    assert load_canary().main(['--root', str(clean)]) == 1
    captured = capsys.readouterr()
    assert 'KS_GATE_CANARY_BLOCK' in captured.err
    assert 'KS_GATE_CANARY_OK' not in captured.out


@pytest.mark.parametrize('broken', [False, True])
def test_orca_launch_checks_real_target_gate(tmp_path, monkeypatch, capsys, broken):
    """Nearest test_broken_direct_gate_is_loud never drives the real launcher.

    Only this test catches a launcher ignoring the canary (Verify RED on E3).
    No sessions/messages: the Orca system boundary is replaced, not the guard.
    """
    clean = clean_gate_copy(tmp_path)
    if broken:
        entry = clean / '.opencode/plugins/ks_gate_hook/index.js'
        with entry.open('a', encoding='utf-8') as stream:
            stream.write('\nimport "./intentionally-missing-e4.js";\n')
    calls = []

    class OrcaBoundary:
        # Die neue Rollen-Lesung bleibt ebenso lokal wie die Orca-Grenze.
        def rolle(self, ordner):
            return 'ticket'

        def orca(self, *args):
            calls.append(args)
            return {'sessionId': 'e4-test-session'}

    monkeypatch.setattr(orca_ticket, 'sitzungs_prompt', lambda *args: 'test only')
    kwargs = dict(nr='575', titel='E4', ordner=clean, zweig='ticket/575-test',
                  rolle='chef', werkzeug='opencode', stand='bereit', warnungen=[],
                  wiederholung='erneut pruefen')
    if broken:
        with pytest.raises(orca_ticket.Abbruch, match='OpenCode-Start verweigert'):
            orca_ticket.sitzung_launchen(OrcaBoundary(), **kwargs)
        assert calls == []
        captured = capsys.readouterr()
        assert 'KS_GATE_CANARY_BLOCK' in captured.err
        print('BROKEN_TARGET_GATE:', captured.err.strip())
        print('ORCA_LAUNCH_CALLS:', len(calls), '(start refused)')
    else:
        text, _ = orca_ticket.sitzung_launchen(OrcaBoundary(), **kwargs)
        launches = [c for c in calls if c[:2] == ('agent', 'launch')]
        assert len(launches) == 1
        assert launches[0][:4] == ('agent', 'launch', '--agent', 'opencode')
        assert 'Sitzung gestartet' in text


@pytest.mark.parametrize('name', ['bench.build.build_bench', 'bench.review.review_bench',
                                  'bench.review.review_bench2'])
@pytest.mark.parametrize('broken', [False, True])
def test_legacy_bench_checks_gate_before_popen(name, broken, tmp_path, monkeypatch, capsys):
    """Nearest Orca test does not catch the three direct benchmark spawns.

    Real launcher function + real gate import; only the model process is fake.
    Old bench import mkdir calls are suppressed to keep tests in tmp_path (H5).
    """
    import opencode_gate_canary as canary
    clean = clean_gate_copy(tmp_path)
    if broken:
        entry = clean / '.opencode/plugins/ks_gate_hook/index.js'
        with entry.open('a', encoding='utf-8') as stream:
            stream.write('\nimport "./intentionally-missing-e4.js";\n')
    monkeypatch.setattr(canary, '__file__', str(clean / 'scripts/opencode_gate_canary.py'))
    with patch('os.makedirs'):
        bench = importlib.import_module(name)
    calls = []

    def spawn(*args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=0, communicate=lambda **kw: ('test output', None))

    # Replace this boundary object, not shared subprocess.Popen: the canary
    # must still start the actual Node import check.
    monkeypatch.setattr(bench, 'subprocess', SimpleNamespace(
        Popen=spawn, PIPE=-1, STDOUT=-2, DEVNULL=-3))
    argv = ['opencode.cmd', 'run', '-m', 'opencode-go/glm-5.3-flash']
    if name == 'bench.build.build_bench':
        code, output, _ = bench._run_eingelassen(argv, 'arg', 'task1', 120)
    else:
        code, output, _ = bench._run_eingelassen(argv, 'arg')
    if broken:
        assert code != 0 and 'KS_GATE_CANARY_BLOCK' in output
        assert calls == []
        assert 'KS_GATE_CANARY_BLOCK' in capsys.readouterr().err
        print('BENCH_START_REFUSED:', name, 'Popen calls:', len(calls))
    else:
        assert code == 0 and output == 'test output'
        assert len(calls) == 1
