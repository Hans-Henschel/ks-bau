# -*- coding: utf-8 -*-
import pickle, os, sys
sys.stdout.reconfigure(encoding='utf-8')
H = os.path.dirname(os.path.abspath(__file__))
ROWS = pickle.load(open(os.path.join(H, 'imgs2.pkl'), 'rb'))
names = sys.argv[1:]
done = set()
for r in ROWS:
    b = os.path.basename(r['path'])
    if b in names and b not in done:
        done.add(b)
        c = r['prod']; i = c.find(b)
        print('=====', r['job'], r['sid'][:4], r['who'], b, f"{r['dw']}x{r['dh']}", 'tok', round(r['_tok']), 'reads', sum(1 for x in ROWS if x['path'] == r['path']))
        print(c[max(0, i - 1500): i + 200])
