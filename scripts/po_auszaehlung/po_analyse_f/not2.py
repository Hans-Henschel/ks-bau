# -*- coding: utf-8 -*-
import pickle, os, re, collections, sys, json
sys.stdout.reconfigure(encoding='utf-8')
H = os.path.dirname(os.path.abspath(__file__))
R = pickle.load(open(os.path.join(H, 'notion.pkl'), 'rb'))
def nid(x):
    m = re.search(r'([0-9a-f]{32})', json.dumps(x, ensure_ascii=False).replace('-', '')); return m.group(1) if m else None
# update-page Kommandos
c = collections.defaultdict(lambda: [0, 0])
for r in R:
    if r['tool'] == 'notion-update-page':
        i = r['input']; cmd = i.get('command') or (i.get('data') or {}).get('command') or ','.join(sorted(k for k in i.keys()))
        a = c[(r['who'], cmd)]; a[0] += 1; a[1] += len(json.dumps(i, ensure_ascii=False))
print('update-page nach Kommando: (wer, Kommando) n, Eingabe-Zeichen')
for k, v in sorted(c.items(), key=lambda x: -x[1][1]): print('  ', k, v)
ex = [r for r in R if r['tool'] == 'notion-update-page'][:400:57]
for r in ex: print('   BSP', json.dumps(r['input'], ensure_ascii=False)[:420])
# create-pages Eingabe
for who in ('main', 'sub'):
    v = [len(json.dumps(r['input'], ensure_ascii=False)) for r in R if r['tool'] == 'notion-create-pages' and r['who'] == who]
    print('create-pages Eingabe-Zeichen', who, len(v), sum(v), sorted(v)[len(v) // 2])
# query
print('\nquery-data-sources Eingaben:')
c = collections.defaultdict(lambda: [0, 0, 0])
for r in R:
    if r['tool'] == 'notion-query-data-sources':
        i = r['input']; s = json.dumps(i, ensure_ascii=False)
        d = i.get('data') if isinstance(i.get('data'), dict) else i
        mode = d.get('mode') or ('sql' if 'SELECT' in s.upper() else 'view' if 'view' in s else '?')
        star = 'star' if re.search(r'SELECT\s+(url,\s*)?\*', s, re.I) else 'spalten' if 'SELECT' in s.upper() else '-'
        a = c[(r['who'], mode, star)]; a[0] += 1; a[1] += r['chars']; a[2] = max(a[2], r['chars'])
for k, v in sorted(c.items(), key=lambda x: -x[1][1]): print('  ', k, v)
big = sorted([r for r in R if r['tool'] == 'notion-query-data-sources'], key=lambda r: -r['chars'])[:6]
for r in big: print('   GROSS', r['who'], r['sid'][:4], r['chars'], json.dumps(r['input'], ensure_ascii=False)[:500])
print('\nsearch Eingaben:')
for r in [r for r in R if r['tool'] == 'notion-search'][:45:4]: print('  ', r['who'], r['chars'], json.dumps(r['input'], ensure_ascii=False)[:230])
