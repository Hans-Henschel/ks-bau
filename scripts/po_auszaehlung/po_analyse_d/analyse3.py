# -*- coding: utf-8 -*-
import pickle, os, re, collections
D = collections.defaultdict
HERE = os.path.dirname(os.path.abspath(__file__))
P = pickle.load(open(os.path.join(HERE, 'parsed.pkl'), 'rb')); ALLS = P['ALLS']
def pct(v, p):
    v = sorted(v); k = (len(v) - 1) * p / 100; f = int(k); c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)
def dist(v):
    v = [x for x in v if x is not None]
    if not v: return 'n=0'
    return f"n={len(v)} sum={round(sum(v)):,} min={round(min(v)):,} p25={round(pct(v,25)):,} med={round(pct(v,50)):,} p75={round(pct(v,75)):,} p90={round(pct(v,90)):,} max={round(max(v)):,}"
def secs(a, b):
    from datetime import datetime
    try:
        f = lambda s: datetime.fromisoformat(s.replace('Z', '+00:00')); return (f(b) - f(a)).total_seconds()
    except Exception: return None
JOBS = sorted(set(S['job'] for S in ALLS))
print('=== X1) Verarbeitete Kontext-Tokens nach Zug-Art (gemessen: Summe input+cache je Zug) ===')
for scope in ['GESAMT'] + JOBS:
    agg = D(lambda: [0, 0]); tot = 0
    for S in ALLS:
        if scope != 'GESAMT' and S['job'] != scope: continue
        for c in S['calls']:
            cl = set(x[1] for x in c['tools'])
            kind = 'nur Text' if not cl else ('enthaelt Arbeit' if 'Arbeit' in cl else '+'.join(sorted(cl)))
            agg[kind][0] += 1; agg[kind][1] += c['ctx']; tot += c['ctx']
    print(f'--- {scope}: {tot/1e6:.0f}M')
    for kk, v in sorted(agg.items(), key=lambda x: -x[1][1])[:7]: print(f'   {kk[:45]:45} Zuege={v[0]:5} ({100*v[0]/sum(a[0] for a in agg.values()):4.1f}%) ctx-Summe={v[1]/1e6:7.1f}M ({100*v[1]/tot:4.1f}%) mittl. Kontext={v[1]/v[0]/1000:,.0f}k')
# Polling-Werkzeuge einzeln
pt = collections.Counter()
for S in ALLS:
    for c in S['calls']:
        for n, cl in c['tools']:
            if cl == 'Warten/Polling': pt[n.split('__')[-1]] += 1
print('Polling-Werkzeuge (Hauptchat):', dict(pt))

print('\n=== X2) UserPromptSubmit-Hook: wodurch ausgeloest? (naechstliegendes Ereignis +-5 s) ===')
tot = collections.Counter(); totc = collections.Counter()
for S in ALLS:
    ev = [(it['ts'], it['kind']) for it in S['items'] if it['kind'] in ('Nutzer-Nachricht', 'Sub-Ruecklauf (Nachricht)', 'Task-Notification', 'Skill-Text', 'Meta/sonstige Nutzer-Zeile')]
    c = collections.Counter()
    for u in S['ups_ctx']:
        best = None
        for t, kd in ev:
            d = secs(t, u[3])
            if d is None: continue
            if abs(d) <= 5 and (best is None or abs(d) < best[0]): best = (abs(d), kd)
        kd = best[1] if best else 'unklar'
        c[kd] += 1; tot[kd] += 1; totc[kd] += u[0]
    if S['ups_ctx']: print(f"  {S['job']} {S['sid']} human={S['human']} (davon eingereiht {S.get('human_queued',0)}) subs={len(S['subs'])} UPS={len(S['ups_ctx'])} ->", dict(c))
print('  GESAMT:', dict(tot), ' Zeichen:', dict(totc))
print('  Nutzer-Nachrichten gesamt:', sum(S['human'] for S in ALLS), ' davon eingereiht:', sum(S.get('human_queued', 0) for S in ALLS))

print('\n=== X3) Sub-Ruecklauf: Nutzlast vs. Verpackung im Hauptchat (Zeichen) ===')
FRAME = 0
for S in ALLS:
    if not S['subs']: continue
    launches = [it for it in S['items'] if it['kind'] == 'tool_result' and it['tool'] in ('Agent', 'Task')]
    aids = set(X['agentId'] for X in S['subs'])
    hb = sum(len(str(tu['input'].get('message', ''))) for X in S['subs'] for tu in X['tooluses'].values() if tu['name'] == 'SubagentHandback')
    peer = [p for p in S['peer']]
    nt = [n for n in S['notif'] if n['task'] in aids or (n['task'] or '').startswith('a') and len(n['task'] or '') == 17]
    prompts = sum((it['agent'].get('prompt_chars') or 0) for it in launches)
    print(f"  {S['job']} {S['sid']} Starts={len(launches)} | Auftraege(Prompt)={prompts:,} | Quittungen={sum(i['chars'] for i in launches):,} | Ruecklauf-Nachrichten n={len(peer)} Z={sum(p['chars'] for p in peer):,} (davon eingereiht {sum(1 for p in peer if p.get('queued'))}) | Agent-Notifications n={len(nt)} Z={sum(n['chars'] for n in nt):,} | Handback-Nutzlast lt. Sub={hb:,}")
ap = sum(len(S['peer']) for S in ALLS); apc = sum(p['chars'] for S in ALLS for p in S['peer'])
print('  Ruecklauf-Nachrichten gesamt:', ap, 'Zeichen', apc, ' Verteilung:', dist([p['chars'] for S in ALLS for p in S['peer']]))
print('  Agent-Notifications gesamt:', dist([n['chars'] for S in ALLS for n in S['notif'] if re.fullmatch(r'a[0-9a-f]{16}', n['task'] or '')]))
print('  Sonstige Notifications (Hintergrund-Befehle):', dist([n['chars'] for S in ALLS for n in S['notif'] if not re.fullmatch(r'a[0-9a-f]{16}', n['task'] or '')]))

print('\n=== X4) notion-fetch in Subs: Wiederholung innerhalb DESSELBEN Subs ===')
n = rep = ch = rch = 0
for S in ALLS:
    for X in S['subs']:
        per = D(list)
        for it in X['items']:
            if it['kind'] == 'tool_result' and it['tool'].endswith('notion-fetch'): per[it.get('key')].append(it['chars'])
        for L in per.values():
            n += len(L); ch += sum(L)
            if len(L) > 1: rep += len(L) - 1; rch += sum(L[1:])
print(f'  Fetches {n}, Zeichen {ch:,}; Wiederholung im selben Sub {rep} ({100*rep/max(n,1):.0f}%), Zeichen {rch:,} ({100*rch/max(ch,1):.0f}%)')
print('  Sub-Fetch Groesse:', dist([it['chars'] for S in ALLS for X in S['subs'] for it in X['items'] if it['kind'] == 'tool_result' and it['tool'].endswith('notion-fetch')]))
print('  Hauptchat-Fetch Groesse:', dist([it['chars'] for S in ALLS for it in S['items'] if it['kind'] == 'tool_result' and it['tool'].endswith('notion-fetch')]))

print('\n=== X5) Aufgebauter Kontext je Nutzer-Nachricht (gemessen: Zufluss + eigene Ausgabe) ===')
v = []
for S in ALLS:
    infl = sum(iv['infl'] for iv in S['intervals'] if iv['infl'] > 0); out = sum(c['out'] for c in S['calls'])
    if S['human'] >= 5:
        v.append((infl + out) / S['human'])
        print(f"  {S['job']} {S['sid']} human={S['human']:4} Zuege={len(S['calls']):4} Zuege/Nachricht={len(S['calls'])/S['human']:.1f} Zufluss={infl/1000:,.0f}k Ausgabe={out/1000:,.0f}k -> {(infl+out)/S['human']/1000:.1f}k Tokens je Nutzer-Nachricht")
print('  Verteilung Tokens je Nutzer-Nachricht:', dist(v))
print('\ncost-state:', [(S['job'], S['sid'], S['cost_state']) for S in ALLS if S['cost_state']])
print('Versionen:', sorted(set(v for S in ALLS for v in S['versions'])))
print('sidechain-Zeilen in Hauptdateien:', sum(S['sidechain'] for S in ALLS), ' API-Fehler:', sum(S['api_errors'] for S in ALLS), ' Duplikate (Resume-Kopien):', sum(S['dups'] for S in ALLS))
print('Sub: Start-Kontext Summe', sum(X['calls'][0]['ctx'] for S in ALLS for X in S['subs'] if X['calls']))
