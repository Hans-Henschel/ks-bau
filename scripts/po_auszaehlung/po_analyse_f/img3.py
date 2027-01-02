# -*- coding: utf-8 -*-
# Bild-Tabelle: je Bild-Lesung Akteur, Pfad, Masse, gemessene Tokens (Intervall-Differenz), erzeugender Befehl.
import pickle, os, re, collections, sys, json
sys.stdout.reconfigure(encoding='utf-8')
H = os.path.dirname(os.path.abspath(__file__))
OUT = pickle.load(open(os.path.join(H, 'f.pkl'), 'rb'))
def norm(p): return str(p).replace(chr(92), '/')
CPT = 1.88
ROWS = []
for S in OUT:
    # alle Shell-Befehle der Sitzung (Haupt + Subs) zeitlich
    cmds = []
    for who, aid, ev in [('main', '', S['ev'])] + [('sub', X['aid'], X['ev']) for X in S['subs']]:
        for e in ev:
            if e['t'] == 'use' and e['name'] in ('Bash', 'PowerShell'):
                cmds.append((e['ts'], norm(e['input'].get('command', '')), who))
            if e['t'] == 'use' and e['name'] == 'Write':
                cmds.append((e['ts'], 'WRITE ' + norm(e['input'].get('file_path', '')) + '\n' + str(e['input'].get('content', ''))[:6000], who))
    cmds.sort()
    for who, X, ev in [('main', None, S['ev'])] + [('sub', X, X['ev']) for X in S['subs']]:
        uses = {e['id']: e for e in ev if e['t'] == 'use'}
        # Intervalle
        prev = None; bucket = []; skip = False; seg = 0; last_human = ''
        idx_use = 0
        for k, e in enumerate(ev):
            if e['t'] == 'compact': skip = True; seg += 1; continue
            if e['t'] == 'user' and e['kind'] == 'human': last_human = e['text'][:400]
            if e['t'] == 'call':
                if prev is not None and not skip:
                    infl = e['ctx'] - prev['ctx'] - prev['out']
                    imgs = [b for b in bucket if b['t'] == 'res' and b['imgs']]
                    other = sum(b.get('chars', 0) for b in bucket)
                    n = sum(len(b['imgs']) for b in imgs)
                    if n:
                        est = (infl - other / CPT)
                        tot_px = sum((i.get('dw') or 0) * (i.get('dh') or 0) for b in imgs for i in b['imgs'])
                        for b in imgs:
                            px = sum((i.get('dw') or 0) * (i.get('dh') or 0) for i in b['imgs'])
                            b['_tok'] = est * (px / tot_px) if tot_px else est / len(imgs)
                            b['_clean'] = other < 600
                            b['_n_in_iv'] = n
                skip = False; prev = e; bucket = []
                continue
            if e['t'] in ('res', 'att', 'user'): bucket.append(e)
        for k, e in enumerate(ev):
            if e['t'] == 'user' and e['kind'] == 'human': last_human = e['text'][:300]
            if e['t'] == 'compact': seg += 1
            if e['t'] == 'res' and e['imgs']:
                u = uses.get(e['id']) or {'input': {}}
                p = norm(u['input'].get('file_path')) if e['name'] == 'Read' else e['name']
                i = e['imgs'][0]
                base = os.path.basename(p)
                prod = ''
                if e['name'] == 'Read':
                    for ts, c, w in reversed(cmds):
                        if ts <= e['ts'] and base in c:
                            prod = c; break
                    if not prod:
                        d = os.path.basename(os.path.dirname(p)); stem = re.sub(r'\d+', '', os.path.splitext(base)[0])
                        ext = os.path.splitext(base)[1]
                        for ts, c, w in reversed(cmds):
                            if ts <= e['ts'] and ('/' + d + '/' in c or d + '/' in c) and ext in c and (stem[:3] in c if stem else True) and ('scratchpad' in p or 'Temp' in p):
                                prod = 'DIR~ ' + c; break
                # nachfolgende Nutzung: Upload?
                nxt = [x for x in ev[k:k + 60] if x['t'] == 'use'][:12]
                up = any(('file-upload' in x['name'] or 'upload' in x['name'].lower() or ('curl' in json.dumps(x['input']) and 'notion' in json.dumps(x['input']).lower())) and (os.path.splitext(base)[0] in json.dumps(x['input'], ensure_ascii=False)) for x in nxt)
                ROWS.append({'id': e['id'], 'job': S['job'], 'sid': S['sid'], 'who': who, 'aid': X['aid'] if X else '', 'desc': (X['meta'].get('description') if X else ''), 'ts': e['ts'], 'tool': e['name'],
                             'path': p, 'ow': i.get('ow'), 'oh': i.get('oh'), 'dw': i.get('dw'), 'dh': i.get('dh'), 'osize': i.get('osize'), 'b64': i['b64'],
                             'tok': e.get('_tok'), 'clean': e.get('_clean'), 'n_iv': e.get('_n_in_iv'), 'prod': prod[:5000], 'upload_after': up, 'seg': seg, 'human': last_human})
pickle.dump(ROWS, open(os.path.join(H, 'imgs.pkl'), 'wb'))
print('rows', len(ROWS), 'main', sum(r['who'] == 'main' for r in ROWS))
# Token je Bild nach Anzeige-Mass (saubere Intervalle)
g = collections.defaultdict(list)
for r in ROWS:
    if r['clean'] and r['tok'] is not None and r['dw']:
        g[(r['dw'], r['dh'])].append(r['tok'])
print('dw x dh | n clean | median tok | min | max | px/750')
for k, v in sorted(g.items(), key=lambda x: -len(x[1]))[:40]:
    v = sorted(v); print(k, len(v), round(v[len(v) // 2]), round(v[0]), round(v[-1]), round(k[0] * k[1] / 750))
xs = [(r['dw'] * r['dh'], r['tok']) for r in ROWS if r['clean'] and r['tok'] is not None and r['dw'] and r['n_iv'] == 1]
print('n single clean', len(xs))
import statistics
ratio = [t / px for px, t in xs if px]
print('tok/px median', statistics.median(ratio), '=> px/tok', 1 / statistics.median(ratio))
print('unprod scratch:', sum(1 for r in ROWS if not r['prod'] and ('scratchpad' in r['path'] or '/Temp/' in r['path'])))
