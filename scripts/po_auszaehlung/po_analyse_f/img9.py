# -*- coding: utf-8 -*-
# Teil 1 b/c/e: Groessen, Stapel, Wiederholungen, Vorher/Nachher 0.19.0, Video.
import pickle, os, re, collections, sys, statistics
from datetime import datetime
sys.stdout.reconfigure(encoding='utf-8')
H = os.path.dirname(os.path.abspath(__file__))
ROWS = pickle.load(open(os.path.join(H, 'imgs2.pkl'), 'rb'))
OUT = pickle.load(open(os.path.join(H, 'f.pkl'), 'rb'))
PXT = 765.0
def T(s): return datetime.fromisoformat(s.replace('Z', '+00:00'))
def pct(v, p):
    v = sorted(v); k = (len(v) - 1) * p / 100; f = int(k); c = min(f + 1, len(v) - 1); return v[f] + (v[c] - v[f]) * (k - f)
def dist(v): return f"n={len(v)} sum={sum(v):,.0f} min={min(v):,.0f} p25={pct(v,25):,.0f} med={pct(v,50):,.0f} p75={pct(v,75):,.0f} p90={pct(v,90):,.0f} max={max(v):,.0f}"
M = [r for r in ROWS if r['who'] == 'main' and r['tool'] == 'Read']; SB = [r for r in ROWS if r['who'] == 'sub']
print('Tokens je Bild-Lesung Hauptchat:', dist([r['_tok'] for r in M]))
print('Tokens je Bild-Lesung Subs     :', dist([r['_tok'] for r in SB]))
def bucket(t): return '<600' if t < 600 else '600-1200' if t < 1200 else '1200-2000' if t < 2000 else '2000-2800' if t < 2800 else '2800-3200' if t < 3200 else '>3200'
for nm, rows in (('Haupt', M), ('Sub', SB)):
    c = collections.Counter(bucket(r['_tok']) for r in rows); t = collections.Counter()
    for r in rows: t[bucket(r['_tok'])] += r['_tok']
    print(nm, [(k, c[k], f"{100*c[k]/len(rows):.0f}%", f"{t[k]:,.0f}") for k in ('<600', '600-1200', '1200-2000', '2000-2800', '2800-3200', '>3200')])
full = [r for r in M if max(r['dw'], r['dh']) >= 1990]
down = [r for r in M if r['ow'] and (r['ow'] > r['dw'])]
print(f"Hauptchat: lange Kante am Harness-Deckel (2000px): {len(full)} ({100*len(full)/len(M):.1f}%), Tokens {sum(r['_tok'] for r in full):,.0f} ({100*sum(r['_tok'] for r in full)/sum(r['_tok'] for r in M):.1f}%)")
print(f"Hauptchat: vom Harness verkleinert (Original > Anzeige): {len(down)}; Original lange Kante Median {statistics.median([max(r['ow'], r['oh']) for r in down])}")
print('lange Kante Anzeige Hauptchat, Quantile:', dist([max(r['dw'], r['dh']) for r in M]))
# Lage A/B Einzelbilder: Stapel (gleicher Akteur+Sitzung, Abstand <= 120 s)
def batches(rows, gap=120):
    rows = sorted(rows, key=lambda r: (r['sid'], r['aid'], r['ts'])); out = []; cur = []
    for r in rows:
        if cur and (r['sid'], r['aid']) == (cur[-1]['sid'], cur[-1]['aid']) and (T(r['ts']) - T(cur[-1]['ts'])).total_seconds() <= gap: cur.append(r)
        else:
            if cur: out.append(cur)
            cur = [r]
    if cur: out.append(cur)
    return out
A = [r for r in M if r['_lage'][0] in 'A']
AB = [r for r in M if r['_lage'][0] in 'AB']
B = batches(A)
print(f"\nLage A Hauptchat: {len(A)} Lesungen, {sum(r['_tok'] for r in A):,.0f} Tokens; Stapel (<=120s Abstand): {len(B)}")
for lo, hi in ((1, 1), (2, 3), (4, 7), (8, 99)):
    bb = [b for b in B if lo <= len(b) <= hi]
    print(f"  Stapelgroesse {lo}-{hi}: Stapel={len(bb)} Bilder={sum(len(b) for b in bb)} Tokens={sum(r['_tok'] for b in bb for r in b):,.0f}")
big = [b for b in B if len(b) >= 4]
big_full = [r for b in big for r in b if max(r['dw'], r['dh']) >= 1568]
print(f"  KRITERIUM 'ueber Bedarf': Stapel >=4 UND lange Kante >=1568: {len(big_full)} Lesungen, {sum(r['_tok'] for r in big_full):,.0f} Tokens")
b2 = [r for b in B if len(b) >= 2 for r in b if max(r['dw'], r['dh']) >= 1568]
print(f"  weiter gefasst: Stapel >=2 UND lange Kante >=1568: {len(b2)} Lesungen, {sum(r['_tok'] for r in b2):,.0f} Tokens")
def scaled(r, edge):
    m = max(r['dw'], r['dh']); f = min(1.0, edge / m); return r['dw'] * f * r['dh'] * f / PXT
for edge in (1568, 1280, 1024, 768):
    for nm, rows in (('A+B alle Einzelbilder', AB), ('nur Stapel>=4 (A)', big_full), ('nur Stapel>=2 (A)', b2)):
        now = sum(r['_tok'] for r in rows); then = sum(scaled(r, edge) for r in rows)
        print(f"  Sicht-Kopie lange Kante {edge}: {nm}: {now:,.0f} -> {then:,.0f}  Ersparnis {now-then:,.0f} ({100*(now-then)/now:.0f}%)")
# Wiederholungen
print('\nWiederholungen (gleiche Datei, gleicher Akteur, gleiche Sitzung):')
for nm, rows in (('Hauptchat', M), ('Subs', SB)):
    c = collections.defaultdict(list)
    for r in rows: c[(r['sid'], r['aid'], r['path'])].append(r)
    rep = [(k, v) for k, v in c.items() if len(v) > 1]
    print(f"  {nm}: Dateien={len(c)} mehrfach={len(rep)} Wiederhol-Lesungen={sum(len(v)-1 for k, v in rep)} Tokens={sum(sum(x['_tok'] for x in v[1:]) for k, v in rep):,.0f}; davon ueber Kompaktierungs-Grenze={sum(1 for k, v in rep for x in v[1:] if x['seg'] != v[0]['seg'])}")
    top = sorted(rep, key=lambda kv: -len(kv[1]))[:5]
    for k, v in top: print('     ', len(v), 'x', k[0][:4], os.path.basename(k[2])[:70], [x['ts'][5:16] for x in v][:6])
c = collections.defaultdict(set); cc = collections.defaultdict(list)
for r in ROWS:
    if r['tool'] == 'Read': c[(r['sid'], r['path'])].add((r['who'], r['aid'])); cc[(r['sid'], r['path'])].append(r)
both = [k for k, v in c.items() if any(w == 'main' for w, a in v) and any(w == 'sub' for w, a in v)]
print(f"  Datei sowohl von Sub als auch vom Hauptchat gelesen (gleiche Sitzung): {len(both)} Dateien, Hauptchat-Tokens dafuer {sum(x['_tok'] for k in both for x in cc[k] if x['who']=='main'):,.0f}")
# Vorher/Nachher
print('\n=== Vorher/Nachher (Sitzung): Version | Zufluss Hauptchat | Bild-Tokens Haupt | Anteil | Bild-Tokens Subs | Bilder Haupt/Sub | Laeufe Bild/Video | Hans-Nachr.')
VER = {}
for S in OUT:
    vs = collections.Counter()
    for e in S['ev']:
        if e['t'] == 'ver' and e['ltype'] in ('attachment', 'user'):
            for v in e['vers']: vs[v] += 1
    infl = 0; prev = None; skip = False
    for e in S['ev']:
        if e['t'] == 'compact': skip = True
        if e['t'] == 'call':
            if prev is not None and not skip: infl += max(0, e['ctx'] - prev['ctx'] - prev['out'])
            skip = False; prev = e
    gi = sum(1 for e in S['ev'] if e['t'] == 'use' and re.search(r'images_generate|image_to_image|text_to_image|generate_image|images_upscale|images_variations', e['name']))
    gv = sum(1 for e in S['ev'] if e['t'] == 'use' and re.search(r'video_generate|image_to_video|text_to_video|generate_video|omni_ref_video|video_extend', e['name']))
    grun = sum(1 for e in S['ev'] if e['t'] == 'use' and e['name'].endswith(('run_model', 'submit_job')))
    hm = sum(1 for e in S['ev'] if e['t'] == 'user' and e['kind'] == 'human')
    im = [r for r in ROWS if r['sid'] == S['sid'] and r['who'] == 'main']; isub = [r for r in ROWS if r['sid'] == S['sid'] and r['who'] == 'sub']
    tm = sum(r['_tok'] for r in im); tsu = sum(r['_tok'] for r in isub)
    v = vs.most_common(1)[0][0] if vs else '?'
    VER[S['sid']] = v
    S['_sum'] = dict(ver=v, infl=infl, tm=tm, tsu=tsu, nm=len(im), ns=len(isub), gi=gi, gv=gv, grun=grun, hm=hm, nsub=len(S['subs']))
    print(f"{S['job'][-4:]} {S['sid'][:4]} {v:8} infl={infl/1000:7.0f}k bild_haupt={tm/1000:6.0f}k ({100*tm/max(infl,1):4.1f}%) bild_sub={tsu/1000:5.0f}k  n={len(im)}/{len(isub)}  laeufe={gi}/{gv}/fal{grun}  hans={hm} subs={len(S['subs'])}")
def agg(sids, title):
    X = [S['_sum'] for S in OUT if S['sid'] in sids]
    infl = sum(x['infl'] for x in X); tm = sum(x['tm'] for x in X); tsu = sum(x['tsu'] for x in X); runs = sum(x['gi'] + x['gv'] + x['grun'] for x in X); nm = sum(x['nm'] for x in X); ns = sum(x['ns'] for x in X)
    print(f"{title}: Sitzungen={len(X)} Zufluss={infl/1e6:.2f}M Bild-Haupt={tm/1e6:.3f}M ({100*tm/infl:.1f}%) Bild-Sub={tsu/1e6:.3f}M  Anteil der Bild-Tokens im Sub={100*tsu/max(tm+tsu,1):.1f}%  Bild-Lesungen Haupt/Sub={nm}/{ns}  Laeufe={runs}  Bild-Tokens Haupt je Lauf={tm/max(runs,1):,.0f}  Hans-Nachr={sum(x['hm'] for x in X)}")
dhl_pre = {S['sid'] for S in OUT if S['job'] == 'RSYM-DHL' and S['_sum']['ver'].startswith('0.18')}
dhl_post = {S['sid'] for S in OUT if S['job'] == 'RSYM-DHL' and S['_sum']['ver'].startswith('0.19')}
agg(dhl_pre, 'DHL vor 0.19.0 (0.18.9/0.18.10)'); agg(dhl_post, 'DHL auf 0.19.0'); agg({S['sid'] for S in OUT if S['job'] == 'RSYM-IU3'}, 'IU3 auf 0.19.0')
agg({S['sid'] for S in OUT if not S['_sum']['ver'].startswith('0.19')}, 'ALLE vor 0.19'); agg({S['sid'] for S in OUT if S['_sum']['ver'].startswith('0.19')}, 'ALLE auf 0.19.0')
agg({S['sid'] for S in OUT if S['job'] == 'AI-BKW'}, 'BKW (0.4-0.18.3)')
# Lage-Mix vor/nach in DHL
for nm, sids in (('DHL vor', dhl_pre), ('DHL 0.19.0', dhl_post)):
    c = collections.Counter(); t = collections.Counter()
    for r in ROWS:
        if r['sid'] in sids: c[(r['who'], r['_lage'][0])] += 1; t[(r['who'], r['_lage'][0])] += r['_tok']
    print(nm, sorted((k, c[k], round(t[k])) for k in c))
# Sub-Auftraege mit Bildern
print('\nSubs mit Bild-Lesungen: Anzahl Subs', len({(r['sid'], r['aid']) for r in SB}), 'von', sum(len(S['subs']) for S in OUT))
d = collections.defaultdict(lambda: [0, 0.0])
for r in SB: d[(r['sid'][:4], r['desc'])][0] += 1; d[(r['sid'][:4], r['desc'])][1] += r['_tok']
for k, v in sorted(d.items(), key=lambda x: -x[1][1])[:25]: print('  ', v[0], round(v[1]), k)
# Video
print('\n=== Video ===')
vid = [r for r in ROWS if r['_video']]
print('Bild-Lesungen aus Video abgeleitet: Haupt', sum(1 for r in vid if r['who'] == 'main'), f"{sum(r['_tok'] for r in vid if r['who']=='main'):,.0f}", 'Sub', sum(1 for r in vid if r['who'] == 'sub'), f"{sum(r['_tok'] for r in vid if r['who']=='sub'):,.0f}")
c = collections.Counter((r['who'], r['_lage'][0], r['_prod']) for r in vid)
for k, v in sorted(c.items(), key=lambda x: -x[1]): print('  ', v, k, f"{sum(r['_tok'] for r in vid if (r['who'], r['_lage'][0], r['_prod']) == k):,.0f}")
tot_gv = sum(S['_sum']['gv'] for S in OUT); print('Video-Laeufe (Start-Aufrufe Hauptchat) gesamt', tot_gv)
for j in ('RSYM-DHL', 'RSYM-IU3', 'AI-BKW', 'AI-BMUKN', 'AI-Test'):
    gv = sum(S['_sum']['gv'] for S in OUT if S['job'] == j); vr = [r for r in vid if r['job'] == j]
    print(f"  {j}: Video-Starts={gv} video-abgeleitete Bild-Lesungen={len(vr)} Tokens={sum(r['_tok'] for r in vr):,.0f} je Start={sum(r['_tok'] for r in vr)/max(gv,1):,.0f}")
pickle.dump({S['sid']: S['_sum'] for S in OUT}, open(os.path.join(H, 'sess.pkl'), 'wb'))
