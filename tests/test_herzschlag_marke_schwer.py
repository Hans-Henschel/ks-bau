"""W9.6: Prozess-Tests der Herzschlag-Marke (Kindprozess, kein Netz)."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from test_absender_vormerkung_hook import hook
from test_absender_vormerkung_schwer import _bash
from test_herzschlag_marke import MARKE, ROOT, texte, welt  # noqa: F401
from start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Echter Kindprozess: stdin/stdout unter cp1252 (V1: Encoding-Prozessgrenze) '
                         'und registrierter Bash-Huellen-Pfad statt main (V1: eigener Konsument)',
    zustaendig='SYS-WORKER-01 #3119 W9.6')


def test_marke_stdin_utf8_im_echten_prozess(welt):
    daten = {'tool_name': 'Bash', 'cwd': str(welt), 'tool_input': {
        'command': 'gh issue comment 3119 --body "Prüfung ✅"', 'description': 'ä'}}
    # 120 s: H6-Haengerschutz wie Bestand, kein Produkt-Limit.
    p = subprocess.run([sys.executable, '-X', 'utf8=0', str(Path(hook.__file__).resolve())],
                       input=json.dumps(daten, ensure_ascii=False).encode('utf-8'),
                       capture_output=True, timeout=120, cwd=welt,
                       env=dict(os.environ, PYTHONIOENCODING='cp1252', PYTHONUTF8='0'),
                       **verborgen_kwargs())
    assert p.returncode == 0 and p.stderr == b''
    neu = json.loads(p.stdout.decode('utf-8'))['hookSpecificOutput']['updatedInput']
    assert neu['description'] == 'ä'
    assert texte(neu['command'], welt) == [('3119', 'Prüfung ✅' + MARKE)]
    assert 'Prüfung ✅'.encode('utf-8') in p.stdout


def test_marke_echt_pfad_ueber_huelle(welt):
    daten = {'tool_name': 'Bash', 'cwd': str(welt), 'tool_input': {
        'command': 'gh issue comment 3119 --body "ä x"'}}
    # 60 s: H6-Haengerschutz wie vorhandener Huellen-Test.
    p = subprocess.run([_bash(), str(ROOT / 'scripts/hooks/absender_vormerker.sh')],
                       input=json.dumps(daten).encode('utf-8'), capture_output=True,
                       env=os.environ.copy(), timeout=60, **verborgen_kwargs())
    assert p.returncode == 0 and p.stderr == b''
    neu = json.loads(p.stdout.decode('utf-8'))['hookSpecificOutput']['updatedInput']['command']
    assert texte(neu, welt) == [('3119', 'ä x' + MARKE)]
