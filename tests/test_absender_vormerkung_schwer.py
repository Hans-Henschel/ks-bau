"""Ein echter Hook-Huellen-Aufruf: stdin, Python-Importweg, fail-open."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from start_hilfe import verborgen_kwargs
from _werkzeug_probe import erste_startbare
import ablage_zustand as az
import absender_vormerkung as av

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Echter Bash-Anlasser mit stdin und Python-Prozess; Unit-Tests pruefen main separat',
    zustaendig='SYS-WORKER-01 #3119 W4',
)


def _bash():
    """Git-Bash wie im Bestand (`test_codex_disziplin_adapter._bash`).

    Kandidatenliste ohne den WSL-Starter unter `system32`; die Start-Probe
    (`erste_startbare`) verwirft Kandidaten, die nur als Datei existieren.
    """
    kandidaten = [os.environ.get('KS_TEST_BASH'),
                  r'C:\Program Files\Git\bin\bash.exe',
                  r'C:\Program Files\Git\usr\bin\bash.exe',
                  shutil.which('bash')]
    ohne_wsl = [k for k in kandidaten
                if k and os.path.isfile(k) and 'system32' not in k.casefold()]
    pfad, grund = erste_startbare(ohne_wsl)
    if pfad is None:
        pytest.skip('bewusst: kein (Git-)bash startbar (%s)' % (grund or 'kein Kandidat'))
    return pfad


@pytest.mark.parametrize('kaputt', [False, True])
def test_hook_huelle_exit_null_kein_stdout(tmp_path, kaputt):
    bash = _bash()
    script = Path(__file__).resolve().parents[1] / 'scripts/hooks/absender_vormerker.sh'
    env = {k: v for k, v in os.environ.items() if not k.startswith('ORCA_')}
    env[av.SESSION_ENV] = 'test-hook-prozess'
    daten = {'tool_name': 'Bash', 'tool_input': {'command': 'gh issue comment 3119 --body x'},
             'cwd': str(tmp_path)}
    p = subprocess.run([bash, str(script)], input='{kaputt' if kaputt else json.dumps(daten),
                       capture_output=True, text=True, encoding='utf-8', env=env,
                       timeout=60, **verborgen_kwargs())
    assert p.returncode == 0
    assert p.stdout == ''
    if kaputt:
        assert p.stderr.count('\n') == 1 and 'vormerkung_fehler' in p.stderr
        assert az.lies(av.DATEI) == {}
    else:
        assert p.stderr == ''
        assert av.verbrauche('3119', 'x', 'test-hook-prozess', av.time.time())
