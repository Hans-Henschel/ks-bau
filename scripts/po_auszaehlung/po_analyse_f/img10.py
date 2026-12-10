# -*- coding: utf-8 -*-
# Sichtung im Sub: Bild-Tokens im Sub vs. Laenge der Rueckgabe (letzter Antworttext des Subs).
import pickle, os, re, collections, sys, statistics
sys.stdout.reconfigure(encoding='utf-8')
H = os.path.dirname(os.path.abspath(__file__))
ROWS = pickle.load(open(os.path.join(H, 'imgs2.pkl'), 'rb'))
OUT = pickle.load(open(os.path.join(H, 'f.pkl'), 'rb'))
img = collections.defaultdict(lambda: [0, 0.0])
for r in ROWS:
    if r['who'] == 'sub': img[(r['sid'], r['aid'])][0] += 1; img[(r['sid'], r['aid'])][1] += r['_tok']
res = []
for S in OUT:
    for X in S['subs']:
        k = (S['sid'], X['aid'])
        if k not in img: continue
        calls = [e for e in X['ev'] if e['t'] == 'call']
        last = calls[-1]['text'] if calls else ''
        peak = max(c['ctx'] for c in calls) if calls else 0
        res.append((img[k][1], img[k][0], len(last), peak, S['sid'][:4], X['meta'].get('description'), last))
res.sort(reverse=True)
print('Subs mit Bildern:', len(res), 'Bild-Tokens', round(sum(r[0] for r in res)), 'Rueckgabe-Zeichen', sum(r[2] for r in res), '=> Tokens (1,88 Z/T)', round(sum(r[2] for r in res) / 1.88))
print('Median Rueckgabe', statistics.median([r[2] for r in res]), 'Median Bild-Tokens', statistics.median([r[0] for r in res]))
for r in res[:8]: print(round(r[0]), r[1], 'Bilder | Rueckgabe', r[2], 'Zeichen | Spitze', r[3], '|', r[4], r[5])
print('\n--- Beispiel-Rueckgabe (groesster Sichtungs-Sub) ---\n', res[0][6][:2500])
print('\n--- Beispiel 2 ---\n', res[2][6][:1800])
# Werkzeuge rund um Video-Analyse
c = collections.Counter()
for S in OUT:
    for who, ev in [('main', S['ev'])] + [('sub', X['ev']) for X in S['subs']]:
        for e in ev:
            if e['t'] == 'use' and re.search(r'video_analyze|extract_frames|video_metadata|show_media|creations_show', e['name']): c[(who, e['name'].split('__')[-1])] += 1
print(c)
