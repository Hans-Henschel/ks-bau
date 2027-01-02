# -*- coding: utf-8 -*-
import pickle, os, re, collections, sys
sys.stdout.reconfigure(encoding='utf-8')
H = os.path.dirname(os.path.abspath(__file__))
ROWS = pickle.load(open(os.path.join(H, 'imgs2.pkl'), 'rb'))
def short(p):
    from pathlib import Path
    home = re.escape(Path.home().as_posix())
    p = re.sub(r'^' + home + r'/AppData/Local/Temp/claude/[^/]+/[^/]+/scratchpad', 'SCR', p)  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
    p = re.sub(r'^[A-Za-z]:/Google Drive/02_Jobs/', 'JOB:', p)
    p = re.sub(r'^' + home + r'/AppData/Local/Temp/', 'TMP/', p)  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
    return p
mode = sys.argv[1]
if mode == 'c':
    g = collections.defaultdict(list)
    for r in ROWS:
        if r['_lage'].startswith('C'): g[(r['_prod'], r['_video'])].append(r)
    for k, v in g.items():
        print('\n####', k, len(v))
        seen = set()
        for r in v:
            key = re.sub(r'\d+', 'N', short(r['path']))
            if key in seen: continue
            seen.add(key)
            base = os.path.basename(r['path']); c = r['prod']; i = c.find(base)
            snip = c[max(0, i - 330): i + 60].replace('\n', ' ⏎ ') if i >= 0 else c[:300].replace('\n', ' ⏎ ')
            print(f"- {r['job'][-3:]} {r['sid'][:4]} {r['who'][0]} {r['dw']}x{r['dh']} tok={r['_tok']:.0f} {short(r['path'])[-60:]}\n      {snip[-390:]}")
if mode == 'unk':
    for r in ROWS:
        if r['_prod'] in ('unbekannt', 'sonst') and r['tool'] == 'Read' and ('scratchpad' in r['path'] or '/Temp/' in r['path']):
            print(r['job'][-3:], r['sid'][:4], r['who'][0], r['_lage'][:1], f"{r['dw']}x{r['dh']}", short(r['path'])[-70:], '|', r['prod'][:100].replace('\n', ' '))
