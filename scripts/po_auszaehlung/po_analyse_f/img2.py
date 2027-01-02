# -*- coding: utf-8 -*-
import pickle, os, re, sys
sys.stdout.reconfigure(encoding='utf-8')
H = os.path.dirname(os.path.abspath(__file__))
OUT = pickle.load(open(os.path.join(H, 'f.pkl'), 'rb'))
def norm(p): return str(p).replace(chr(92), '/')
def short(p):
    from pathlib import Path
    home = re.escape(Path.home().as_posix())
    p = re.sub(r'^' + home + r'/AppData/Local/Temp/claude/[^/]+/[^/]+/scratchpad', 'SCR', p)  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
    p = re.sub(r'^[A-Za-z]:/Google Drive/02_Jobs/', 'JOB:', p)
    p = re.sub(r'^' + home + r'/AppData/Local/Temp/', 'TMP/', p)  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
    p = re.sub(r'^' + home + r'/.claude/projects/[^/]+/[^/]+/', 'PROJ/', p)  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
    return p
for S in OUT:
    for who, aid, ev in [('main', '', S['ev'])] + [('sub', X['aid'][:6], X['ev']) for X in S['subs']]:
        uses = {e['id']: e for e in ev if e['t'] == 'use'}
        for e in ev:
            if e['t'] == 'res' and e['imgs'] and e['name'] == 'Read':
                i = e['imgs'][0]
                print(S['job'][-4:], S['sid'][:4], who[0] + aid, e['ts'][5:16], f"{i.get('ow')}x{i.get('oh')}>{i.get('dw')}x{i.get('dh')}", i['b64'] // 1000, short(norm(uses[e['id']]['input'].get('file_path'))))
