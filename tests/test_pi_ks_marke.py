"""W11.3.2 (16)/(17): echte Node-Handler, Python nur an Prozessgrenze ersetzt.

RED: ks_marke.js fehlt. Naechster Bestand test_pi_e712c_extensions.py
prueft andere Ereignisse/Erweiterungen, nicht tool_call/in-place/fail-open.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.start_hilfe import verborgen_kwargs

REPO = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Echter Node-Handler mit Python-Kind und Timeout-Systemgrenze',
    zustaendig='ticket-3119')


@pytest.fixture
def run(tmp_path):
    assert shutil.which('node'), 'node ist fuer den JS-Transport erforderlich'
    quelle = REPO / '.pi/extensions/ks_marke.js'
    assert quelle.is_file(), 'RED: pi-Erweiterung fehlt'
    ext = tmp_path / '.pi/extensions'
    ext.mkdir(parents=True)
    shutil.copy(quelle, ext / 'ks_marke.js')
    hook = tmp_path / 'scripts/hooks'
    hook.mkdir(parents=True)
    stub = hook / 'absender_marke_adapter.py'
    stub.write_text('''import json, sys, pathlib, time
root = pathlib.Path(__file__).resolve().parents[2]
cfg = json.loads((root / "cfg.json").read_text())
data = json.load(sys.stdin)
(root / "call.json").write_text(json.dumps({"data": data, "args": sys.argv[1:]}))
mode = cfg["mode"]
if mode == "fail": sys.exit(7)
if mode == "timeout": time.sleep(30)
if mode == "invalid": print("kaputt")
elif mode == "wrong": print('{"command":42}')
elif mode == "empty": pass
else: print(json.dumps({"command": data["tool_input"]["command"] + " MARKE"}))
''', encoding='utf-8')
    (tmp_path / 'package.json').write_text('{"type":"module"}', encoding='utf-8')
    (tmp_path / 'driver.mjs').write_text('''
import extension from './.pi/extensions/ks_marke.js';
import fs from 'node:fs';
const cfg = JSON.parse(fs.readFileSync('cfg.json', 'utf8'));
let handler;
extension({on(name, fn) { if(name === 'tool_call') handler = fn; }});
const input = {command: cfg.command, extra: 42};
const event = {toolName: cfg.tool, input};
const result = await handler(event, {cwd: process.cwd()});
console.log(JSON.stringify({input, same: input === event.input, result: result ?? null}));
''', encoding='utf-8')

    def execute(command='gh issue comment 3119 --body x', tool='bash', mode='ok'):
        (tmp_path / 'cfg.json').write_text(json.dumps({'command': command, 'tool': tool, 'mode': mode}))
        if mode == 'missing':
            stub.rename(stub.with_suffix('.weg'))
        env = dict(os.environ)
        env['PATH'] = str(Path(sys.executable).parent) + os.pathsep + env.get('PATH', '')
        p = subprocess.run(['node', 'driver.mjs'], cwd=tmp_path, env=env, check=False,
                           stdin=subprocess.DEVNULL, capture_output=True, text=True,
                           encoding='utf-8', timeout=60,
                           **verborgen_kwargs())
        assert p.returncode == 0, p.stderr
        call = tmp_path / 'call.json'
        return json.loads(p.stdout), json.loads(call.read_text()) if call.exists() else None
    return execute


@pytest.mark.parametrize('command,tool,treffer', [
    ('echo x', 'bash', False), ('gh issue view 1', 'bash', False),
    ('echo comment', 'bash', False), ('gh issue comment 1 --body x', 'read', False),
    ('gh issue comment 1 --body x', 'bash', True),
])
def test_16_vorfilter(run, command, tool, treffer):
    out, call = run(command=command, tool=tool)
    assert (call is not None) is treffer
    assert out == {'input': {'command': command + (' MARKE' if treffer else ''), 'extra': 42},
                   'same': True, 'result': None}


@pytest.mark.parametrize('tool', ['bash', 'powershell'])
def test_17_in_place_und_shell(run, tool):
    command = 'gh issue comment 3119 --body x'
    out, call = run(tool=tool)
    assert out == {'input': {'command': command + ' MARKE', 'extra': 42},
                   'same': True, 'result': None}
    assert call['args'] == ['--werkzeug', 'pi']
    assert call['data']['shell'] == tool
    assert call['data']['tool_input'] == {'command': command, 'extra': 42}
    assert call['data']['cwd']


@pytest.mark.parametrize('mode', ['missing', 'fail', 'invalid', 'wrong', 'empty', 'timeout'])
def test_17_fehler_fail_open(run, mode):
    command = 'gh issue comment 3119 --body x'
    out, _ = run(mode=mode)
    assert out == {'input': {'command': command, 'extra': 42}, 'same': True, 'result': None}
