# -*- coding: utf-8 -*-
# Kontaktbogen-Wirkungsbeleg: je Bogen Zahl der Quellbilder (aus dem Erzeuger-Befehl) und Token-Vergleich.
import pickle, os, re, collections, sys, statistics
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
IMGEXT = re.compile(r'[\w\-\.\$\{\}/: ]*?\.(?:png|jpg|jpeg|webp)', re.I)
def n_sources(r):
    c = r['prod']; base = os.path.basename(r['path']); i = c.find(base)
    w = c[max(0, i - 900): i + 100] if i >= 0 else c
    # das ffmpeg-Kommando, das diese Datei schreibt: letzte 'ffmpeg' vor dem Dateinamen
    j = w.rfind('ffmpeg')
    seg = w[j:] if j >= 0 else w
    m = re.search(r'tile=(\d+)x(\d+)', seg)
    if m: return int(m.group(1)) * int(m.group(2)), 'tile'
    m = re.search(r'(?:hstack|vstack|xstack)=inputs=(\d+)', seg)
    if m: return int(m.group(1)), 'stack-inputs'
    if re.search(r'hstack|vstack', seg):
        n = len(re.findall(r'\s-i\s', seg));
        if n >= 2: return n, 'stack-i'
    if r['_prod'] == 'PIL-bogen':
        m = re.search(r'cols\s*=\s*(\d+)\D+rows\s*=\s*(\d+)', c)
        if m: return int(m.group(1)) * int(m.group(2)), 'pil-cols-rows'
        return None, 'pil-?'
    return None, '?'
out = []
for r in ROWS:
    if not r['_lage'].startswith('C'): continue
    n, how = n_sources(r); r['_n'] = n; r['_how'] = how; out.append(r)
print('C-Lesungen', len(out), 'mit N', sum(1 for r in out if r['_n']))
g = collections.Counter((r['_how'], r['_video'], r['who']) for r in out)
for k, v in sorted(g.items(), key=lambda x: -x[1]): print(v, k)
def summ(rows, title):
    rows = [r for r in rows if r['_n']]
    if not rows: return
    N = sum(r['_n'] for r in rows); T = sum(r['_tok'] for r in rows)
    print(f"{title}: Boegen-Lesungen={len(rows)} Quellbilder/Standbilder={N} (Median {statistics.median([r['_n'] for r in rows])} je Bogen) Tokens={T:,.0f} -> {T/len(rows):,.0f} je Bogen, {T/N:,.0f} je enthaltenem Bild")
summ([r for r in out if r['_video'] and r['who'] == 'main'], 'VIDEO-Raster Hauptchat')
summ([r for r in out if r['_video'] and r['who'] == 'sub'], 'VIDEO-Raster Subs')
summ([r for r in out if not r['_video'] and r['who'] == 'main'], 'BILD-Boegen Hauptchat')
summ([r for r in out if not r['_video'] and r['who'] == 'sub'], 'BILD-Boegen Subs')
print('\nVerteilung N je Video-Raster (alle):', sorted(collections.Counter(r['_n'] for r in out if r['_video'] and r['_n']).items()))
pickle.dump(out, open(os.path.join(H, 'sheets.pkl'), 'wb'))
# Liste ohne N
print('\nohne N (distinct):')
seen = set()
for r in out:
    if r['_n']: continue
    key = re.sub(r'\d+', 'N', short(r['path']))
    if key in seen: continue
    seen.add(key); print('  ', r['job'][-3:], r['sid'][:4], r['who'][0], r['_prod'], r['_video'], f"{r['dw']}x{r['dh']}", short(r['path'])[-70:])
