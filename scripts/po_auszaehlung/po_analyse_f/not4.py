# -*- coding: utf-8 -*-
# Beispiele: Notion-Abfolge in Subs; Auftrags-Text zur 39x gelesenen Seite.
import pickle, os, re, collections, sys, json
sys.stdout.reconfigure(encoding='utf-8')
H = os.path.dirname(os.path.abspath(__file__))
R = pickle.load(open(os.path.join(H, 'notion.pkl'), 'rb'))
OUT = pickle.load(open(os.path.join(H, 'f.pkl'), 'rb'))
def nid(x):
    m = re.search(r'([0-9a-f]{32})', json.dumps(x, ensure_ascii=False).replace('-', '')); return m.group(1) if m else '-'
S = [s for s in OUT if s['sid'].startswith('b678')][0]
PID = '3eabf647'
n = 0; inprompt = 0; full = None
for X in S['subs']:
    first = next((e for e in X['ev'] if e['t'] == 'user'), None)
    fetched = any(e['t'] == 'use' and e['name'].endswith('notion-fetch') and nid(e['input']).startswith(PID) for e in X['ev'])
    if fetched:
        n += 1
        if first and PID in first['text'].replace('-', ''): inprompt += 1; full = full or first['text']
print('Subs in b678, die Seite', PID, 'holten:', n, '| davon stand die Seiten-ID im Auftrag:', inprompt)
print('--- Auftrag (Auszug) ---\n', (full or '')[:2200])
by = collections.defaultdict(list)
for r in R:
    if r['who'] == 'sub': by[(r['sid'], r['aid'], r['desc'])].append(r)
# zwei Beispiele mit vielen Kontroll-Lesungen
def reps(rows):
    c = collections.Counter(nid(r['input']) for r in rows if r['tool'] == 'notion-fetch'); return sum(v - 1 for v in c.values())
top = sorted(by.items(), key=lambda kv: -reps(kv[1]))[:3]
for k, rows in top:
    print('\n=====', k[0][:4], k[2], '| Notion-Aufrufe', len(rows), '| Fetch-Wiederholungen', reps(rows), '| Fetch-Zeichen', sum(r['chars'] for r in rows if r['tool'] == 'notion-fetch'))
    for r in rows:
        cmd = r['input'].get('command', '') if isinstance(r['input'], dict) else ''
        print(f"   {r['ts'][11:19]} {r['tool'][7:]:22} {nid(r['input'])[:8]} {cmd:18} ein={len(json.dumps(r['input'], ensure_ascii=False)):>6} aus={r['chars']:>6}")
