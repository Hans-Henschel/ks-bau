# -*- coding: utf-8 -*-
# Lesende Extraktion (PO-ANALYSE F). Erweitert measure.py aus po_analyse_d: Ereignisfolge je Protokoll inkl. Bild-Masse, Notion-Volltexte, Plugin-Version.
import json, glob, os, re, pickle
from pathlib import Path
ROOT = (Path.home() / '.claude/projects').as_posix()  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
JOBS = ['AI-BKW', 'AI-BMUKN', 'AI-Test', 'RSYM-DHL', 'RSYM-IU3']
NOTION = '1626a278'; MAGN = '2446189a'
def norm(p): return str(p).replace(chr(92), '/')
VER = re.compile(r'produktions-ordnung[\\/]+(\d+\.\d+\.\d+)')
def rendered_chars(o):
    r = o.get('rendered'); n = 0
    for x in r or []:
        c = x.get('content') if isinstance(x, dict) else x
        if isinstance(c, str): n += len(c)
        elif isinstance(c, list): n += sum(len(b.get('text', '')) for b in c if isinstance(b, dict))
    return n
def parse(path, seen, is_sub):
    ev = []; callmap = {}; uses = {}
    with open(path, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            try: o = json.loads(line)
            except Exception: continue
            t = o.get('type'); u = o.get('uuid')
            if u:
                if u in seen: continue
                seen.add(u)
            ts = o.get('timestamp') or ''
            if 'produktions-ordnung' in line:
                vs = set(VER.findall(line))
                if vs: ev.append({'t': 'ver', 'vers': sorted(vs), 'ts': ts, 'ltype': t, 'att': (o.get('attachment') or {}).get('type')})
            if t == 'assistant':
                m = o.get('message', {}); mid = m.get('id'); us = m.get('usage') or {}
                if m.get('model') == '<synthetic>' or o.get('isApiErrorMessage'): continue
                if mid not in callmap:
                    ctx = (us.get('input_tokens') or 0) + (us.get('cache_read_input_tokens') or 0) + (us.get('cache_creation_input_tokens') or 0)
                    c = {'t': 'call', 'ctx': ctx, 'out': 0, 'ts': ts, 'text': ''}
                    callmap[mid] = c; ev.append(c)
                c = callmap[mid]; c['out'] = max(c['out'], us.get('output_tokens') or 0)
                for b in m.get('content') or []:
                    if b.get('type') == 'text': c['text'] += b.get('text', '')
                    elif b.get('type') == 'tool_use':
                        e = {'t': 'use', 'id': b['id'], 'name': b['name'], 'input': b.get('input') or {}, 'ts': ts}
                        uses[b['id']] = e; ev.append(e)
                continue
            if t == 'system':
                if o.get('subtype') == 'compact_boundary': ev.append({'t': 'compact', 'ts': ts, 'meta': o.get('compactMetadata')})
                continue
            if t == 'attachment':
                rc = rendered_chars(o)
                if rc: ev.append({'t': 'att', 'chars': rc, 'ts': ts, 'kind': (o.get('attachment') or {}).get('type')})
                continue
            if t == 'user':
                m = o.get('message', {}); c = m.get('content')
                og = o.get('origin'); ogk = og.get('kind') if isinstance(og, dict) else og
                if isinstance(c, list) and any(isinstance(b, dict) and b.get('type') == 'tool_result' for b in c):
                    tur = o.get('toolUseResult') if isinstance(o.get('toolUseResult'), dict) else {}
                    for b in c:
                        if not isinstance(b, dict) or b.get('type') != 'tool_result':
                            continue
                        tu = uses.get(b.get('tool_use_id')) or {'name': '?', 'input': {}}
                        cc = b.get('content'); txt = ''; imgs = []
                        if isinstance(cc, str): txt = cc
                        else:
                            for x in cc or []:
                                if not isinstance(x, dict): continue
                                if x.get('type') == 'text': txt += x.get('text', '')
                                elif x.get('type') == 'image':
                                    imgs.append({'b64': len((x.get('source') or {}).get('data', '') or ''), 'mt': (x.get('source') or {}).get('media_type')})
                        if imgs and tur.get('type') == 'image':
                            f = tur.get('file') or {}; d = f.get('dimensions') or {}
                            imgs[0].update({'ow': d.get('originalWidth'), 'oh': d.get('originalHeight'), 'dw': d.get('displayWidth'), 'dh': d.get('displayHeight'), 'osize': f.get('originalSize')})
                        n = tu['name']
                        keep = (NOTION in n) or (MAGN in n)
                        ev.append({'t': 'res', 'id': b.get('tool_use_id'), 'name': n, 'chars': len(txt), 'imgs': imgs, 'ts': ts, 'err': bool(b.get('is_error')),
                                   'text': txt if keep else txt[:500]})
                    continue
                txt = c if isinstance(c, str) else ' '.join(b.get('text', '') for b in c or [] if isinstance(b, dict) and b.get('type') == 'text')
                nimg = 0 if isinstance(c, str) else sum(1 for b in c or [] if isinstance(b, dict) and b.get('type') == 'image')
                kind = 'human' if (ogk == 'human' or (ogk is None and not o.get('isMeta') and not is_sub)) else ('peer' if ogk == 'peer' else ('notif' if ogk == 'task-notification' else 'meta'))
                if o.get('isCompactSummary'): kind = 'compactsum'
                if txt.startswith('Base directory for this skill:'): kind = 'skill'
                ev.append({'t': 'user', 'kind': kind, 'chars': len(txt), 'nimg': nimg, 'ts': ts, 'text': txt[:3000] if kind in ('human', 'skill') else txt[:12000]})
    return ev
OUT = []
for j in JOBS:
    base = f'{ROOT}/G--Google-Drive-02-Jobs-{j}'
    mains = [norm(p) for p in glob.glob(base + '/*.jsonl')]
    def first_ts(p):
        with open(p, encoding='utf-8', errors='replace') as fh:
            for line in fh:
                m = re.search(r'"timestamp":"([^"]+)"', line)
                if m: return m.group(1)
        return ''
    mains.sort(key=first_ts); seen = set()
    for p in mains:
        S = {'job': j, 'sid': os.path.basename(p)[:8], 'ev': parse(p, seen, False), 'subs': []}
        for sp in sorted(glob.glob(p[:-6] + '/subagents/agent-*.jsonl')):
            sp = norm(sp)
            try: meta = json.load(open(sp[:-6] + '.meta.json', encoding='utf-8'))
            except Exception: meta = {}
            S['subs'].append({'aid': os.path.basename(sp)[6:-6], 'meta': meta, 'ev': parse(sp, set(), True)})
        OUT.append(S); print(j, S['sid'], len(S['ev']), len(S['subs']), flush=True)
pickle.dump(OUT, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'f.pkl'), 'wb'))
