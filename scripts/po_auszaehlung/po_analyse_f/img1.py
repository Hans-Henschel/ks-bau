# -*- coding: utf-8 -*-
import pickle, os, collections, sys
sys.stdout.reconfigure(encoding='utf-8')
H = os.path.dirname(os.path.abspath(__file__))
OUT = pickle.load(open(os.path.join(H, 'f.pkl'), 'rb'))
def norm(p): return str(p).replace(chr(92), '/')
C = collections.Counter
print('=== Versionen je Sitzung (PO-Cache-Pfade) ===')
for S in OUT:
    ev = S['ev']
    ts = [e['ts'] for e in ev if e.get('ts')]
    vc = collections.OrderedDict()
    for e in ev:
        if e['t'] == 'ver':
            for v in e['vers']:
                vc.setdefault(v, [e['ts'], e['ts'], 0]); vc[v][1] = e['ts']; vc[v][2] += 1
    print(S['job'], S['sid'], ts[0][:16] if ts else '', '->', ts[-1][:16] if ts else '', ' | '.join(f"{v}:{a[0][5:16]}..{a[1][5:16]} n={a[2]}" for v, a in vc.items()))
print('\n=== Bilder: Quelle ===')
cnt = C();
dirs = C(); names = []
for S in OUT:
    for who, ev in [('main', S['ev'])] + [('sub', X['ev']) for X in S['subs']]:
        uses = {e['id']: e for e in ev if e['t'] == 'use'}
        for e in ev:
            if e['t'] == 'res' and e['imgs']:
                cnt[(who, e['name'].split('__')[-1], S['job'])] += len(e['imgs'])
                if e['name'] == 'Read':
                    p = norm(uses[e['id']]['input'].get('file_path'))
                    dirs[(who, S['job'], os.path.dirname(p))] += 1; names.append(p)
            if e['t'] == 'user' and e.get('nimg'):
                cnt[(who, 'USER-MSG:' + e['kind'], S['job'])] += e['nimg']
for k, v in sorted(cnt.items(), key=lambda x: -x[1]): print(v, k)
print('\n=== Verzeichnisse ===')
for k, v in sorted(dirs.items(), key=lambda x: -x[1]): print(v, k)
