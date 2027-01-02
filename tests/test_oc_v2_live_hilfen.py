"""#575 R2: live-test modules import without collecting sibling test modules.

Nearest: live_oc_e3_a..d exercise the model, not clean-process collection.
Only this test catches accidental imports from test_*.py independent of order.
30 s is a subprocess hang guard (H6); a timeout is red. No host/model started.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
from start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Fresh interpreter required to exclude collection-order imports",
    zustaendig="Ticket #575",
)

ROOT = Path(__file__).resolve().parents[1]
MODULES = (
    'test_oc_gate_v2', 'live_oc_gate_v2', 'live_oc_plugins_v2',
    'live_oc_plugins_v2_b', 'live_oc_e3_a', 'live_oc_e3_b',
    'live_oc_e3_c', 'live_oc_e3_d', 'live_oc_e3_adapter',
    'live_oc_e3_adapter_b', 'live_oc_gate_v2_codemode',
    'test_opencode_gate_canary',
)


@pytest.mark.parametrize('name', MODULES)
def test_clean_import_without_sibling_tests(tmp_path, name):
    """Only the consumer and helper exist; sibling imports cannot succeed."""
    tests = tmp_path / 'tests'
    tests.mkdir()
    for filename in (name + '.py', 'oc_v2_live_hilfen.py'):
        shutil.copyfile(ROOT / 'tests' / filename, tests / filename)
    code = (
        'import sys, importlib, site\n'
        # -I drops the user site, where this Windows setup installs pytest.
        # Restore installed dependencies, never the source tests directory.
        'sys.path.append(site.getusersitepackages())\n'
        f'sys.path[:0] = {json.dumps([str(tests), str(ROOT / "scripts")])}\n'
        f'module = importlib.import_module("{name}")\n'
        'print("CLEAN_IMPORT_OK:", module.__name__)\n'
        f'assert not any(k.startswith("test_oc_") and k != "{name}" for k in sys.modules)\n'
    )
    result = subprocess.run([sys.executable, '-I', '-c', code], cwd=tmp_path,
                            stdin=subprocess.DEVNULL, capture_output=True,
                            text=True, encoding='utf-8', errors='replace', timeout=30,
                            **verborgen_kwargs())
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'CLEAN_IMPORT_OK: ' + name in result.stdout
