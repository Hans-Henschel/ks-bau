# -*- coding: utf-8 -*-
import pickle, os, collections, sys, json
sys.stdout.reconfigure(encoding='utf-8')
H = os.path.dirname(os.path.abspath(__file__))
OUT = pickle.load(open(os.path.join(H, 'f.pkl'), 'rb'))
NOT = '1626a278'
rows = []
for S in OUT:
    for who, aid, desc, ev in [('main', '', '', S['ev'])] + [('sub', X['aid'], X['meta'].get('description'), X['ev']) for X in S['subs']]:
        uses = {e['id']: e for e in ev if e['t'] == 'use'}
        seg = 0; idx = 0
        for k, e in enumerate(ev):
            if e['t'] == 'compact': seg += 1
            if e['t'] == 'res' and NOT in e['name']:
                u = uses.get(e['id']) or {'input': {}}
                rows.append({'job': S['job'], 'sid': S['sid'], 'who': who, 'aid': aid, 'desc': desc, 'tool': e['name'].split('__')[-1], 'input': u['input'], 'chars': e['chars'], 'text': e['text'], 'ts': e['ts'], 'seg': seg, 'k': k, 'err': e['err']})
pickle.dump(rows, open(os.path.join(H, 'notion.pkl'), 'wb'))
print(len(rows))
c = collections.defaultdict(lambda: [0, 0, []])
for r in rows:
    a = c[(r['who'], r['tool'])]; a[0] += 1; a[1] += r['chars']; a[2].append(r['chars'])
for k, v in sorted(c.items(), key=lambda x: -x[1][1]):
    s = sorted(v[2]); print(k, 'n', v[0], 'chars', v[1], 'med', s[len(s) // 2], 'p90', s[int(len(s) * .9)], 'max', s[-1])
# Beispiele fetch
import random; random.seed(3)
f = [r for r in rows if r['tool'] == 'notion-fetch' and r['who'] == 'main']
for r in random.sample(f, 4):
    print('\n#####', r['job'], r['sid'][:4], r['chars'], json.dumps(r['input'], ensure_ascii=False)[:200]); print(r['text'][:1500])
