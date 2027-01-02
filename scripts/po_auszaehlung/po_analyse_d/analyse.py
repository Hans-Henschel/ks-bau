# -*- coding: utf-8 -*-
import pickle, os, collections, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
D = collections.defaultdict
P = pickle.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'parsed.pkl'), 'rb'))
ALLS = P['ALLS']; SERVER = P['SERVER']; CPT = 3.5
def pct(v, p):
    v = sorted(v); k = (len(v) - 1) * p / 100; f = int(k); c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)
def dist(v):
    v = [x for x in v if x is not None]
    if not v: return 'n=0'
    return f"n={len(v)} sum={round(sum(v)):,} min={round(min(v)):,} p25={round(pct(v,25)):,} med={round(pct(v,50)):,} p75={round(pct(v,75)):,} p90={round(pct(v,90)):,} max={round(max(v)):,}"
def k(n): return f'{n/1000:,.0f}k'
def secs(a, b):
    from datetime import datetime
    try:
        f = lambda s: datetime.fromisoformat(s.replace('Z', '+00:00')); return (f(b) - f(a)).total_seconds()
    except Exception: return None
def grp(tool):
    if tool.startswith('mcp__'):
        p = tool.split('__'); return 'MCP ' + str(SERVER.get(p[1], p[1][:8]))
    return tool
def cat(tool):
    if tool.startswith('mcp__'):
        p = tool.split('__'); return str(SERVER.get(p[1], p[1][:8])) + ':' + p[-1]
    return tool

print('SERVER', SERVER)
print('\n=== A) Sitzungen: Kontextverlauf Hauptchat (gemessen aus message.usage) ===')
print('job|sid|titel|von|bis|calls|human|start|q25|q50|q75|peak|end|kompakt(pre->post)|subs|dups|modelle|summe_ctx|cache_read%|out')
tot = D(lambda: D(float))
for S in ALLS:
    c = S['calls']
    if not c: print(S['job'], S['sid'], 'KEINE API-CALLS', S['lines'], 'dups', S['dups']); continue
    x = [a['ctx'] for a in c]; n = len(x)
    comp = ';'.join(f"{cm['trigger']}:{k(cm['pre'] or 0)}->{k(cm['post'] or 0)}" for cm in S['compactions'])
    sctx = sum(x); cr = sum(a['cr'] for a in c); cc = sum(a['cc'] for a in c); inn = sum(a['in'] for a in c); out = sum(a['out'] for a in c)
    print('|'.join(str(v) for v in [S['job'], S['sid'], (S['title'] or '')[:28], S['first_ts'][:10], S['last_ts'][:10], n, S['human'], k(x[0]), k(x[n//4]), k(x[n//2]), k(x[3*n//4]), k(max(x)), k(x[-1]), comp or '-', len(S['subs']), S['dups'], ','.join(f'{m}:{v}' for m, v in S['models'].items()), f'{sctx/1e6:.1f}M', f'{100*cr/max(sctx,1):.0f}', k(out)]))
    for key, v in (('calls', n), ('human', S['human']), ('sctx', sctx), ('cr', cr), ('cc', cc), ('in', inn), ('out', out), ('comp', len(S['compactions'])), ('sess', 1), ('subs', len(S['subs']))):
        tot[S['job']][key] += v; tot['GESAMT'][key] += v
    tot[S['job']].setdefault('peaks', []); tot['GESAMT'].setdefault('peaks', [])
    tot[S['job']]['peaks'].append(max(x)); tot['GESAMT']['peaks'].append(max(x))
    tot[S['job']].setdefault('ends', []); tot['GESAMT'].setdefault('ends', []); tot[S['job']]['ends'].append(x[-1]); tot['GESAMT']['ends'].append(x[-1])
    tot[S['job']].setdefault('allctx', []); tot['GESAMT'].setdefault('allctx', []); tot[S['job']]['allctx'] += x; tot['GESAMT']['allctx'] += x
print('\nje Job: sess|calls|human|kompakt|subs| peak-Verteilung | end-Verteilung | ctx je Zug Verteilung | Summe verarbeitet (in/cache_creation/cache_read/out)')
for j, t in tot.items():
    print(j, int(t['sess']), int(t['calls']), int(t['human']), int(t['comp']), int(t['subs']), '\n   PEAK', dist(t['peaks']), '\n   END ', dist(t['ends']), '\n   CTX/Zug', dist(t['allctx']), f"\n   SUMME in={t['in']/1e6:.2f}M cc={t['cc']/1e6:.1f}M cr={t['cr']/1e6:.1f}M out={t['out']/1e6:.2f}M")

# Sub-Verbrauch
print('\n=== Sub-Gesamtverbrauch je Job (gemessen) ===')
for j in list(tot.keys()):
    subs = [X for S in ALLS if (j == 'GESAMT' or S['job'] == j) for X in S['subs']]
    if not subs: continue
    sc = [a for X in subs for a in X['calls']]
    print(j, 'subs', len(subs), 'calls', len(sc), f"in={sum(a['in'] for a in sc)/1e6:.2f}M cc={sum(a['cc'] for a in sc)/1e6:.1f}M cr={sum(a['cr'] for a in sc)/1e6:.1f}M out={sum(a['out'] for a in sc)/1e6:.2f}M sctx={sum(a['ctx'] for a in sc)/1e6:.1f}M")

print('\n=== B) Zufluss in den Hauptchat nach Quelle (Zeichen gemessen; Tokens = Zeichen/3,5 geschaetzt) ===')
for scope in ['GESAMT'] + sorted(set(S['job'] for S in ALLS)):
    agg = D(lambda: [0, 0, 0, 0]); aggc = D(lambda: [0, 0, 0, 0])
    asst = D(int); attc = D(lambda: [0, 0])
    for S in ALLS:
        if scope != 'GESAMT' and S['job'] != scope: continue
        for it in S['items']:
            if it['kind'] == 'tool_result':
                g = grp(it['tool']); a = agg[g]; a[0] += 1; a[1] += it['chars'] + it.get('other', 0); a[2] += it['imgs']; a[3] += it.get('b64', 0)
                g = cat(it['tool']); a = aggc[g]; a[0] += 1; a[1] += it['chars'] + it.get('other', 0); a[2] += it['imgs']; a[3] += it.get('b64', 0)
            else:
                a = agg['* ' + it['kind']]; a[0] += 1; a[1] += it['chars']; a[2] += it.get('imgs', 0); a[3] += it.get('b64', 0)
        for kk, v in S['att'].items():
            a = agg['@ Attachment ' + kk]; a[0] += v[0]; a[1] += v[1]
        for kk, v in S['asst_chars'].items(): asst[kk] += v
    T = sum(v[1] for v in agg.values())
    print(f'\n--- {scope}: Eingangs-Zeichen gesamt {T:,} (~{T/CPT/1e6:.2f}M Tokens geschaetzt), Bilder {sum(v[2] for v in agg.values())}')
    for g, v in sorted(agg.items(), key=lambda x: -x[1][1])[:28 if scope == 'GESAMT' else 12]:
        if v[1] == 0 and v[2] == 0: continue
        print(f"  {g[:52]:52} n={v[0]:5} chars={v[1]:>10,} ~tok={v[1]/CPT:>9,.0f} anteil={100*v[1]/max(T,1):5.1f}% mittel={v[1]/max(v[0],1):>7,.0f} bilder={v[2]}")
    if scope == 'GESAMT':
        print('  .. Werkzeug-fein (Top 30):')
        for g, v in sorted(aggc.items(), key=lambda x: -x[1][1])[:30]:
            print(f"    {g[:50]:50} n={v[0]:5} chars={v[1]:>10,} ~tok={v[1]/CPT:>9,.0f} mittel={v[1]/max(v[0],1):>7,.0f} bilder={v[2]}")
        A = sum(asst.values())
        print(f'  .. Eigene Ausgabe des Hauptchats (bleibt ebenfalls im Kontext): {A:,} Zeichen (~{A/CPT/1e6:.2f}M Tokens)')
        for g, v in sorted(asst.items(), key=lambda x: -x[1])[:14]: print(f'    {g[:50]:50} chars={v:>10,} ~tok={v/CPT:>9,.0f}')

print('\n=== B2) Kalibrierung: gemessener Token-Zufluss je Intervall vs. Zeichen (nur Intervalle mit genau einer Quell-Gruppe) ===')
cal = D(lambda: [0, 0, 0, 0])  # n, tokens, chars, imgs
totinfl = 0; totchars = 0; negs = 0
for S in ALLS:
    for iv in S['intervals']:
        infl = iv['infl']
        if infl < 0: negs += 1; continue
        totinfl += infl; totchars += sum(i[1] for i in iv['items'])
        main = [i for i in iv['items'] if not i[0].startswith('Attachment')]
        attc = sum(i[1] for i in iv['items'] if i[0].startswith('Attachment'))
        gs = set(i[0] for i in main)
        if len(gs) == 1 and attc < 400:
            g = gs.pop(); a = cal[g]; a[0] += 1; a[1] += infl; a[2] += sum(i[1] for i in main) + attc; a[3] += sum(i[2] for i in main)
        elif not main and attc:
            a = cal['(nur Attachments)']; a[0] += 1; a[1] += infl; a[2] += attc
print(f'Summe positiver Zufluss gemessen: {totinfl/1e6:.2f}M Tokens; Zeichen in denselben Intervallen: {totchars:,} -> {totchars/max(totinfl,1):.2f} Zeichen/Token (inkl. Bilder/Schemas, die keine Zeichen haben); negative Intervalle: {negs}')
for g, v in sorted(cal.items(), key=lambda x: -x[1][1]):
    if v[0] < 3: continue
    print(f"  {g[:52]:52} n={v[0]:5} tok_gemessen={v[1]:>10,} chars={v[2]:>10,} bilder={v[3]:4} tok/Aufruf={v[1]/v[0]:>8,.0f} zeichen/tok={v[2]/max(v[1],1):.2f}")

print('\n=== B3) Top-25 Einzel-Brocken im Hauptchat ===')
allit = []
for S in ALLS:
    for it in S['items']:
        allit.append((it['chars'] + it.get('other', 0), S['job'], S['sid'], it.get('tool') and cat(it['tool']) or it['kind'], str(it.get('key', ''))[-95:], it['ts'][:16], it.get('imgs', 0)))
for r in sorted(allit, key=lambda x: -x[0])[:25]: print('  ', f'{r[0]:>8,}', f'~{r[0]/CPT:>7,.0f}tok', r[1], r[2], r[3], '|', r[4], '|', r[5])
print('  Groessen-Verteilung aller tool_results (Zeichen):', dist([it['chars'] + it.get('other', 0) for S in ALLS for it in S['items'] if it['kind'] == 'tool_result']))
big = [x[0] for x in allit]; bs = sorted(big, reverse=True)
print('  Anteil Top-1% der Brocken an allen Zeichen:', f'{100*sum(bs[:max(1,len(bs)//100)])/sum(bs):.1f}%', ' Top-10%:', f'{100*sum(bs[:len(bs)//10])/sum(bs):.1f}%')
