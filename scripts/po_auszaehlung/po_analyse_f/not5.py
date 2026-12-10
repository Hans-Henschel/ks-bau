# -*- coding: utf-8 -*-
# Teil 2c: Stichprobe 10 Hauptchat-Fetches, Gliederung der Seite + Folgeschritte zur Hand-Beurteilung.
import pickle, os, re, sys, json, random
sys.stdout.reconfigure(encoding='utf-8')
H = os.path.dirname(os.path.abspath(__file__))
F = pickle.load(open(os.path.join(H, 'fetch.pkl'), 'rb'))
OUT = pickle.load(open(os.path.join(H, 'f.pkl'), 'rb'))
random.seed(20261005)
cand = [r for r in F if r['who'] == 'main' and not r['off'] and not r['err'] and r['chars'] > 1500]
smp = random.sample(cand, 10)
EV = {S['sid']: S['ev'] for S in OUT}
for n, r in enumerate(sorted(smp, key=lambda r: r['ts']), 1):
    body = r['body'].replace('\\n', '\n')
    print(f"\n################ #{n} {r['job']} {r['sid'][:4]} {r['ts'][:16]} [{r['parent']}] {r['title'][:70]!r} Zeichen={r['chars']:,} (prop {r['prop']:,} / cont {r['cont']:,} / url {r['urlc']:,})")
    # Gliederung
    cs = body.find('<content>'); cont = body[cs:] if cs >= 0 else body
    heads = [(m.start(), m.group(0).strip()[:70]) for m in re.finditer(r'\n#{1,3} [^\n]+', cont)]
    out = []
    for i, (pos, h) in enumerate(heads):
        end = heads[i + 1][0] if i + 1 < len(heads) else len(cont)
        if h.startswith('## ') or h.startswith('# '): out.append(f"{h[:48]}={end - pos}")
    print('  GLIEDERUNG(##):', ' | '.join(out)[:1300])
    ev = EV[r['sid']]; k = r['k']
    # vorher: letzter Aufruf-Text
    prev = [e for e in ev[max(0, k - 12):k] if e['t'] == 'call' and e['text']]
    if prev: print('  DAVOR:', prev[-1]['text'][-300:].replace('\n', ' '))
    cnt = 0
    for e in ev[k + 1:k + 60]:
        if e['t'] == 'call' and e['text']: print('  TEXT:', e['text'][:500].replace('\n', ' ')); cnt += 1
        if e['t'] == 'use': print('  USE :', e['name'].split('__')[-1], json.dumps(e['input'], ensure_ascii=False)[:380]); cnt += 1
        if e['t'] == 'user' and e['kind'] == 'human': print('  HANS:', e['text'][:150].replace('\n', ' ')); break
        if cnt >= 6: break
