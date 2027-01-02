# -*- coding: utf-8 -*-
import pickle, os, re, sys
sys.stdout.reconfigure(encoding='utf-8')
H = os.path.dirname(os.path.abspath(__file__))
ROWS = pickle.load(open(os.path.join(H, 'imgs.pkl'), 'rb'))
def short(p):
    from pathlib import Path
    home = re.escape(Path.home().as_posix())
    p = re.sub(r'^' + home + r'/AppData/Local/Temp/claude/[^/]+/[^/]+/scratchpad', 'SCR', p)  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
    p = re.sub(r'^[A-Za-z]:/Google Drive/02_Jobs/', 'JOB:', p)
    p = re.sub(r'^' + home + r'/AppData/Local/Temp/', 'TMP/', p)  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
    p = re.sub(r'^' + home + r'/.claude/projects/[^/]+/[^/]+/', 'PROJ/', p)  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
    return p
seen = set()
for r in ROWS:
    if r['tool'] != 'Read': continue
    sp = short(r['path'])
    if not (sp.startswith('SCR') or sp.startswith('TMP') or sp.startswith('PROJ')): continue
    key = re.sub(r'\d+', 'N', sp)
    if key in seen: continue
    seen.add(key)
    base = os.path.basename(r['path'])
    c = r['prod']
    # Ausschnitt um den Dateinamen
    i = c.find(base)
    snip = c[max(0, i - 420): i + 120].replace('\n', ' ⏎ ') if i >= 0 else c[:500].replace('\n', ' ⏎ ')
    print(f"## {r['job'][-4:]} {r['sid'][:4]} {r['who']} {r['dw']}x{r['dh']} {sp}\n   {snip}\n")
