# -*- coding: utf-8 -*-
# Regelbasierte Einstufung der Bild-Lesungen (Lage) + Auswertungen Teil 1 a/b/e.
import pickle, os, re, collections, sys
sys.stdout.reconfigure(encoding='utf-8')
H = os.path.dirname(os.path.abspath(__file__))
ROWS = pickle.load(open(os.path.join(H, 'imgs.pkl'), 'rb'))
PXT = 765.0
def short(p):
    from pathlib import Path
    home = re.escape(Path.home().as_posix())
    p = re.sub(r'^' + home + r'/AppData/Local/Temp/claude/[^/]+/[^/]+/scratchpad', 'SCR', p)  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
    p = re.sub(r'^[A-Za-z]:/Google Drive/02_Jobs/', 'JOB:', p)
    p = re.sub(r'^' + home + r'/AppData/Local/Temp/', 'TMP/', p)  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
    p = re.sub(r'^' + home + r'/.claude/projects/[^/]+/[^/]+/', 'PROJ/', p)  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
    return p
SHEET_NAME = re.compile(r'(sheet|grid|kontakt|contact|tile|vergleich|overview|uebersicht|cmp|compare|collage|montage|join|sequenz|stills_|plate_|_t\d*\.|/t\d*\.jpg|/g\d+\.png|chk|check)', re.I)
CROP_NAME = re.compile(r'(crop|zoom|/z\d|/z_|mouth|markiert|_spec|detail|ausschnitt|/pp_|/pm_)', re.I)
REF_PATH = re.compile(r'(_Reference|/ref/|/refD/|referenz|Casting|_orig|quelle|ppt/media|pptx|alt_Moods|/Grafik|Farbwerte|Logo_rgb|/src/|Setcards|setcard)', re.I)
VID = re.compile(r'\.(mp4|mov|webm|mkv)', re.I)
def producer(r):
    c = r['prod']; base = os.path.basename(r['path'])
    if not c: return 'unbekannt'
    i = c.find(base); w = c[max(0, i - 700): i + 200] if i >= 0 else c
    full = c
    if re.search(r'tile=|hstack|vstack|xstack', w): return 'ffmpeg-raster'
    if 'ffmpeg' in w and VID.search(w): return 'ffmpeg-standbild'
    if re.search(r'\.paste\(|Image\.new\(', full) and re.search(r'\.paste\(', full): return 'PIL-bogen'
    if re.search(r'\.crop\(', full) or 'crop=' in w: return 'ausschnitt'
    if 'ffmpeg' in w and 'scale=' in w: return 'ffmpeg-verkleinert'
    if re.search(r'thumbnail\(|\.resize\(', full): return 'PIL-verkleinert'
    if 'ffmpeg' in w: return 'ffmpeg-sonst'
    if 'curl' in w or 'Invoke-WebRequest' in w or 'urlretrieve' in full or 'requests.get' in full: return 'download'
    if re.search(r'\bcp\b|Copy-Item|shutil', w): return 'kopie'
    return 'sonst'
def lage(r):
    sp = short(r['path']); os.path.basename(sp); pr = r['_prod']
    if r['tool'] != 'Read': return 'F Bildschirmfoto (Browser/Blender)'
    if pr in ('ffmpeg-raster', 'PIL-bogen') or SHEET_NAME.search(sp): return 'C Kontaktbogen/Vergleich'
    if pr == 'ausschnitt' or CROP_NAME.search(sp): return 'E Detail-/Fehlerpruefung (Ausschnitt)'
    if pr == 'ffmpeg-standbild': return 'V Video-Standbild einzeln'
    if r['upload_after']: return 'D Notion-Upload-Vorbereitung'
    if REF_PATH.search(sp): return 'B Referenz/Kundenmaterial'
    if sp.startswith('PROJ/'): return 'G ausgelagerte Werkzeug-Antwort (Bild)'
    return 'A Sichtung eigenes Ergebnis (Einzelbild)'
SD = pickle.load(open(os.path.join(H, 'subdims.pkl'), 'rb'))
for r in ROWS:
    if not r['dw'] and SD.get(r['id']): r['dw'], r['dh'] = SD[r['id']]; r['ow'], r['oh'] = None, None
    r['_prod'] = producer(r); r['_lage'] = lage(r)
    r['_tok'] = (r['dw'] * r['dh'] / PXT) if r['dw'] else (r['tok'] or 1500)
    r['_video'] = bool(VID.search(r['prod'][:5000])) and r['_prod'] in ('ffmpeg-raster', 'ffmpeg-standbild', 'PIL-bogen', 'ausschnitt', 'ffmpeg-sonst')
pickle.dump(ROWS, open(os.path.join(H, 'imgs2.pkl'), 'wb'))
def tab(rows, key, title):
    print('\n' + title)
    g = collections.defaultdict(lambda: [0, 0.0])
    for r in rows:
        k = key(r); g[k][0] += 1; g[k][1] += r['_tok']
    T = sum(v[1] for v in g.values()); N = sum(v[0] for v in g.values())
    for k, v in sorted(g.items(), key=lambda x: -x[1][1]):
        print(f"  {str(k):60} n={v[0]:5} ({100*v[0]/N:4.1f}%) tok={v[1]:>10,.0f} ({100*v[1]/T:4.1f}%) tok/Bild={v[1]/v[0]:,.0f}")
    print(f"  SUMME n={N} tok={T:,.0f}")
M = [r for r in ROWS if r['who'] == 'main']; SB = [r for r in ROWS if r['who'] == 'sub']
tab(ROWS, lambda r: r['who'], 'Akteur gesamt')
tab(ROWS, lambda r: (r['job'], r['who']), 'Job x Akteur')
tab(M, lambda r: r['_lage'], 'HAUPTCHAT nach Lage')
tab(SB, lambda r: r['_lage'], 'SUBS nach Lage')
tab(M, lambda r: r['_prod'], 'HAUPTCHAT nach Erzeuger')
tab(SB, lambda r: r['_prod'], 'SUBS nach Erzeuger')
for j in ['AI-BKW', 'AI-BMUKN', 'AI-Test', 'RSYM-DHL', 'RSYM-IU3']:
    tab([r for r in M if r['job'] == j], lambda r: r['_lage'], 'HAUPTCHAT ' + j + ' nach Lage')
tab(M, lambda r: (r['_lage'][:1], r['_video']), 'HAUPTCHAT Lage x aus-Video')
tab(SB, lambda r: (r['_lage'][:1], r['_video']), 'SUBS Lage x aus-Video')
print('\nStichprobe je Lage (Hauptchat+Sub), je 12 Pfade:')
import random; random.seed(7)
by = collections.defaultdict(list)
for r in ROWS: by[r['_lage']].append(r)
for k, v in sorted(by.items()):
    print('--', k, len(v))
    for r in random.sample(v, min(12, len(v))): print('    ', r['who'][0], r['_prod'][:14].ljust(14), f"{r['dw']}x{r['dh']}", short(r['path'])[-95:])
