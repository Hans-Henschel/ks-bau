"""Ein echter Hook-Huellen-Aufruf: stdin, Python-Importweg, fail-open."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from start_hilfe import verborgen_kwargs
from _werkzeug_probe import erste_startbare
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
    env['KS_ABLAGE_ORDNER'] = os.environ['KS_ABLAGE_ORDNER']
    daten = {'tool_name': 'Bash', 'tool_input': {'command': 'gh issue comment 3119 --body x'},
             'cwd': str(tmp_path)}
    p = subprocess.run([bash, str(script)], input='{kaputt' if kaputt else json.dumps(daten),
                       capture_output=True, text=True, encoding='utf-8', env=env,
                       timeout=60, **verborgen_kwargs())
    assert p.returncode == 0
    # Neuer Vertrag W9.6, Plan-Gegencheck W9 R5 E3: nur gueltige Kommentare liefern JSON.
    if kaputt:
        assert p.stdout == ''
        assert p.stderr.count('\n') == 1 and 'vormerkung_fehler' in p.stderr
        assert not list(tmp_path.rglob('absender.json'))
    else:
        neu = json.loads(p.stdout)['hookSpecificOutput']['updatedInput']['command']
        from test_absender_vormerkung_hook import hook
        assert list(hook.kommentare(neu, str(tmp_path))) == [
            ('3119', 'x\n\n<!-- ks-sitzung test-hook-prozess -->')]
        assert p.stderr == ''
        # W10.3: die Marke ist die einzige Absender-Erkennung.
        assert not list(tmp_path.rglob('absender.json'))


def _w114_bash():
    kandidaten = [os.environ.get('KS_TEST_BASH'),
                  r'C:\Program Files\Git\bin\bash.exe',
                  r'C:\Program Files\Git\usr\bin\bash.exe', shutil.which('bash')]
    pfad, grund = erste_startbare([k for k in kandidaten
                                  if k and os.path.isfile(k) and 'system32' not in k.casefold()])
    assert pfad is not None, f'W11.4 braucht Bash: {grund}'
    return pfad


def _w114_hook_prozess(tmp_path, befehl):
    import sys

    from test_absender_vormerkung_hook import hook
    daten = {'tool_name': 'Bash', 'cwd': str(tmp_path), 'tool_input': {'command': befehl}}
    env = dict(os.environ, KS_ABLAGE_ORDNER=str(tmp_path / 'ablage'))
    env[av.SESSION_ENV] = 'test-w114'
    env.pop('GH_REPO', None)
    p = subprocess.run([sys.executable, hook.__file__], check=False, input=json.dumps(daten).encode(),
                       capture_output=True, env=env, timeout=60, **verborgen_kwargs())
    assert p.returncode == 0
    return (json.loads(p.stdout)['hookSpecificOutput']['updatedInput']['command']
            if p.stdout else befehl)


def _w114_bash_lauf(tmp_path, befehl, *, vorspann=''):
    # V1: echte Bash fuer Umleitung/Endwort; gh ist ausschliesslich eine Funktion.
    # 60 s aus dem vorhandenen Huellen-Test: Haenger-Schutz, keine Gruen-Reparatur.
    stub = '''gh() {
    local f="${@: -1}"
    if [[ ! -f "$f" ]]; then printf 'Datei fehlt\\n' >&2; return 1; fi
    command cat -- "$f" > gesendet
}
'''
    return subprocess.run([_w114_bash(), '--noprofile', '--norc', '-c', stub + vorspann + befehl],
                          check=False, cwd=tmp_path, env=dict(os.environ, BASH_ENV=''),
                          capture_output=True, stdin=subprocess.DEVNULL, timeout=60,
                          **verborgen_kwargs())


# T12 | Plan W11.4 Testliste „T12“ | RED alt: Stub sieht `Text\n` ohne Marke.
@pytest.mark.parametrize('trenner', ['&&', ';', '\n'])
def test_w114_echtlauf_gh_stub_sieht_markierte_datei(tmp_path, trenner):
    from test_absender_vormerkung_hook import _w114
    befehl = _w114(trenner)
    neu = _w114_hook_prozess(tmp_path, befehl)
    p = _w114_bash_lauf(tmp_path, neu)
    assert p.returncode == 0, p.stderr
    erwartet = ('Text\n' + av.sitzungsmarke('test-w114') + '\n').encode()
    assert (tmp_path / 'gesendet').read_bytes() == erwartet
    assert (tmp_path / 'f').read_bytes() == erwartet
    fehlt = tmp_path / 'fehlt_probe'
    fehlt.mkdir()
    p = _w114_bash_lauf(fehlt, _w114_hook_prozess(fehlt, _w114(trenner, ziel='fehlt/f')))
    assert p.returncode != 0
    assert not (fehlt / 'gesendet').exists()
    assert not (fehlt / 'fehlt/f').exists()
    if trenner != '&&':
        assert b'Datei fehlt' in p.stderr
    alt = tmp_path / 'alt_probe'
    alt.mkdir()
    (alt / 'f').write_bytes(b'ALT')
    original = _w114(';', prefix='false && ')
    assert _w114_hook_prozess(alt, original) == original
    assert _w114_bash_lauf(alt, original).returncode == 0
    assert (alt / 'gesendet').read_bytes() == b'ALT'


# T24 | Plan W11.4 Testliste „T24“ | Schutz-Test, grün auf altem Stand.
@pytest.mark.parametrize('tag', ["'<!-- ks-sitzung test-w114 -->'", "-' '"])
def test_w114_endwort_gleich_markenzeile_bleibt_gesperrt(tmp_path, tag):
    from test_absender_vormerkung_hook import _w114
    befehl = _w114(tag=tag)
    if tag.startswith('-'):
        befehl = befehl.replace('\n \n', '\n\t \n')
    assert _w114_hook_prozess(tmp_path, befehl) == befehl
    assert _w114_bash_lauf(tmp_path, befehl).returncode == 0
    assert (tmp_path / 'f').read_bytes() == b'Text\n'
    assert (tmp_path / 'gesendet').read_bytes() == b'Text\n'
