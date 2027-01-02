# -*- coding: utf-8 -*-
import pickle, os, re, collections
D = collections.defaultdict
HERE = os.path.dirname(os.path.abspath(__file__))
P = pickle.load(open(os.path.join(HERE, 'parsed.pkl'), 'rb'))
ALLS = P['ALLS']; CPT = 3.5
SERVER = {'1626a278-80b3-4476-b226-00ad9291993f': 'Notion', '2446189a-4e2b-4ff3-9c2a-ff50214dd726': 'Magnific(2446)', 'fal-ai': 'fal-ai',
          '7f4f8fc3-eee1-40e5-b942-65af4d5acded': 'Kling?(7f4f)', '16422677-ec2a-4929-8e9d-aaf72bf09941': 'ElevenLabs?(1642)',
          '19775fb4-944c-41e6-ac16-6949e09059c7': 'Video-Dienst(1977)', 'Claude_Browser': 'Browser', 'blender': 'Blender'}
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
def grp(tool):
    if tool.startswith('mcp__'):
        p = tool.split('__'); return 'MCP ' + SERVER.get(p[1], p[1][:8])
    return tool
def cat(tool):
    if tool.startswith('mcp__'):
        p = tool.split('__'); return SERVER.get(p[1], p[1][:8]) + ':' + p[-1]
    return tool
JOBS = sorted(set(S['job'] for S in ALLS))

# ---------- B4: gemessene Zuordnung des Zuflusses ueber ALLE Intervalle (anteilig nach Gewicht)
def regroup(g):
    if g.startswith('tool:MCP '):
        g[9:]  # Auswertung ohne ungenutzte lokale Bindung beibehalten.
        for kk, v in P['SERVER'].items():
            pass
    return g
print('=== B4) Gemessener Token-Zufluss, anteilig zugeordnet (Gewicht: Text Zeichen/2, Bild 1500, ToolSearch 4000 pauschal) ===')
# Intervalle tragen nur Gruppen-Label aus measure.py (tool:<gruppe alt>). Mapping alter Gruppen -> neue Namen
OLD = {}
for kk in SERVER:
    OLD['tool:MCP ' + str(P['SERVER'].get(kk, kk[:8]))] = None
def newg(g):
    if g.startswith('tool:MCP '):
        s = g[9:]
        for kk, v in SERVER.items():
            if s == kk or s == P['SERVER'].get(kk) or s == kk[:8]:
                # fal-ai wurde in measure.py faelschlich auf 2446 gemappt -> bleibt in Magnific-Gruppe enthalten (siehe Grenzen)
                return 'tool:MCP ' + SERVER.get(s, v)
    if g.startswith('Attachment:'):
        a = g[11:]
        if a.startswith('hook_additional_context:UserPromptSubmit'): return 'Hook UserPromptSubmit (Zusatzkontext)'
        if a.startswith('hook'): return 'Hook sonstige (' + a.split(':')[-1] + ')'
        if a in ('skill_listing', 'deferred_tools_delta', 'agent_listing_delta', 'mcp_instructions_delta', 'instructions', 'environment', 'prompt_snapshot', 'session_context', 'date', 'model', 'remote_session_change', 'auto_mode'): return 'Harness-Listen (Skills/Tools/Agents/MCP-Hinweise)'
        if a == 'total_tokens_reminder': return 'Harness total_tokens_reminder'
        if a == 'queued_command': return 'Nutzer-Nachricht (eingereiht)'
        if a in ('invoked_skills',): return 'Skill-Text (Re-Injektion nach Kompaktierung)'
        return 'Harness sonstige Attachments'
    return g
for scope in ['GESAMT'] + JOBS:
    att = D(float); tot = 0; neg = 0; nint = 0; unattr = 0
    for S in ALLS:
        if scope != 'GESAMT' and S['job'] != scope: continue
        for iv in S['intervals']:
            infl = iv['infl']
            if infl <= 0: neg += 1; continue
            nint += 1; tot += infl
            ws = []
            for g, ch, im in iv['items']:
                w = 4000 if g == 'tool:ToolSearch' else ch / 2.0 + im * 1500
                ws.append((newg(g), w))
            W = sum(w for _, w in ws)
            if W <= 0: unattr += infl; att['(kein Eingang protokolliert: Overhead/Schemas)'] += infl; continue
            for g, w in ws: att[g] += infl * w / W
    print(f'\n--- {scope}: gemessener Zufluss {tot/1e6:.2f}M Tokens in {nint} Intervallen (ohne eigene Ausgabe); nicht-positive Intervalle {neg}')
    for g, v in sorted(att.items(), key=lambda x: -x[1])[:22 if scope == 'GESAMT' else 10]:
        print(f'  {g[:62]:62} {v:>11,.0f} tok  {100*v/max(tot,1):5.1f}%')

# Regression tokens = a + b*chars fuer Text-only-Intervalle je Gruppe
print('\n=== B5) Regression Tokens = a + b*Zeichen (Einzelgruppen-Intervalle ohne Bilder) ===')
reg = D(list)
for S in ALLS:
    for iv in S['intervals']:
        if iv['infl'] <= 0: continue
        main = [i for i in iv['items'] if not i[0].startswith('Attachment')]
        attc = sum(i[1] for i in iv['items'] if i[0].startswith('Attachment'))
        gs = set(i[0] for i in main)
        if len(gs) == 1 and attc < 400 and sum(i[2] for i in main) == 0:
            reg[newg(gs.pop())].append((sum(i[1] for i in main) + attc, iv['infl']))
allp = []
for g, pts in sorted(reg.items(), key=lambda x: -len(x[1])):
    if len(pts) < 20 or g == 'tool:ToolSearch': continue
    allp += pts
    n = len(pts); sx = sum(p[0] for p in pts); sy = sum(p[1] for p in pts); sxx = sum(p[0]**2 for p in pts); sxy = sum(p[0]*p[1] for p in pts)
    b = (n*sxy - sx*sy) / max(n*sxx - sx*sx, 1); a = (sy - b*sx) / n
    print(f'  {g[:40]:40} n={n:5} Sockel a={a:6.0f} tok/Zug  b={b:.3f} tok/Zeichen -> {1/max(b,1e-9):.2f} Zeichen/Token')
n = len(allp); sx = sum(p[0] for p in allp); sy = sum(p[1] for p in allp); sxx = sum(p[0]**2 for p in allp); sxy = sum(p[0]*p[1] for p in allp)
b = (n*sxy - sx*sy) / (n*sxx - sx*sx); a = (sy - b*sx) / n
print(f'  ALLE Text-Gruppen                        n={n:5} Sockel a={a:6.0f} tok/Zug  b={b:.3f} -> {1/b:.2f} Zeichen/Token')
# Bild-Tokens: Read-Intervalle mit Bildern
im = [(sum(i[2] for i in iv['items']), iv['infl'], sum(i[1] for i in iv['items'])) for S in ALLS for iv in S['intervals'] if iv['infl'] > 0 and set(i[0] for i in iv['items'] if not i[0].startswith('Attachment')) == {'tool:Read'} and sum(i[2] for i in iv['items']) > 0]
if im: print(f'  Bild-Lesungen (Read): Intervalle={len(im)} Bilder={sum(x[0] for x in im)} Tokens={sum(x[1] for x in im):,} -> ~{(sum(x[1] for x in im)-sum(x[2] for x in im)*b)/sum(x[0] for x in im):,.0f} Tokens je Bild (gemessen, Textanteil abgezogen)')
ts_ = [iv['infl'] for S in ALLS for iv in S['intervals'] if iv['infl'] > 0 and set(i[0] for i in iv['items'] if not i[0].startswith('Attachment')) == {'tool:ToolSearch'}]
print('  ToolSearch: Tokens je Zug (gemessen):', dist(ts_))

# ---------- C) Subagenten
print('\n=== C) Subagenten ===')
rows = []
for S in ALLS:
    subs = {X['agentId']: X for X in S['subs']}
    launches = [it for it in S['items'] if it['kind'] == 'tool_result' and it['tool'] in ('Agent', 'Task')]
    # alle Subs dieses Jobs fuer Verknuepfung
    for it in launches:
        ag = it['agent']; aid = ag.get('agentId')
        X = None
        for S2 in ALLS:
            if S2['job'] == S['job']:
                for Y in S2['subs']:
                    if Y['agentId'] == aid: X = Y
        peers = [p for p in S['peer'] if p['from'] == aid]
        notifs = [n for n in S['notif'] if n['task'] == aid]
        ret_chars = it['chars'] + sum(p['chars'] for p in peers) + sum(n['chars'] for n in notifs)
        ret_ts = peers[0]['ts'] if peers else (notifs[0]['ts'] if notifs else it['ts'])
        r = {'job': S['job'], 'sid': S['sid'], 'aid': aid, 'desc': ag.get('desc'), 'stype': ag.get('stype'), 'bg': ag.get('bg'), 'status': ag.get('status'),
             'prompt': ag.get('prompt_chars'), 'receipt': it['chars'], 'peer': sum(p['chars'] for p in peers), 'npeer': len(peers), 'notif': sum(n['chars'] for n in notifs),
             'ret': ret_chars, 'launch': ag.get('launch_ts'), 'ret_ts': ret_ts, 'dur': secs(ag.get('launch_ts'), ret_ts) if (peers or notifs or ag.get('status') == 'completed') else None,
             'tt': ag.get('totalTokens'), 'tdur': ag.get('totalDurationMs'), 'ttools': ag.get('totalToolUseCount'), 'has_return': bool(peers or ag.get('status') == 'completed')}
        if X:
            c = X['calls']
            hb = [len(str(tu['input'].get('message', ''))) for tu in X['tooluses'].values() if tu['name'] == 'SubagentHandback']
            r.update({'calls': len(c), 'peak': max((a['ctx'] for a in c), default=0), 'base': c[0]['ctx'] if c else 0, 'sctx': sum(a['ctx'] for a in c), 'cc': sum(a['cc'] for a in c),
                      'out': sum(a['out'] for a in c), 'ntools': len(X['tooluses']), 'hb': sum(hb), 'nhb': len(hb), 'subdur': secs(X['first_ts'], X['last_ts']), 'subprompt': X['prompt_chars'],
                      'model': ','.join(X['models'].keys()), 'depth': X['meta'].get('spawnDepth'), 'shape': X['meta'].get('requestShape')})
        rows.append(r)
linked = set(r['aid'] for r in rows)
orph = [X for S in ALLS for X in S['subs'] if X['agentId'] not in linked]
print('Agent-Starts im Hauptchat:', len(rows), ' Sub-Protokolle:', sum(len(S['subs']) for S in ALLS), ' Sub-Protokolle ohne Start im Hauptchat (z.B. Sub-von-Sub, Kopien):', len(orph), [(X['agentId'][:6], X['meta'].get('spawnDepth'), X['meta'].get('description')) for X in orph][:6])
print('Status:', collections.Counter(r['status'] for r in rows), ' Typ:', collections.Counter(r['stype'] for r in rows), ' Hintergrund:', collections.Counter(str(r['bg']) for r in rows), ' Form:', collections.Counter(r.get('shape') for r in rows), ' Modell:', collections.Counter(r.get('model') for r in rows))
print('Ruecklauf vorhanden:', sum(r['has_return'] for r in rows), 'von', len(rows))
for scope in ['GESAMT'] + JOBS:
    R = [r for r in rows if scope == 'GESAMT' or r['job'] == scope]
    if not R: continue
    L = [r for r in R if 'calls' in r]
    print(f'\n--- {scope}: Starts={len(R)}, mit Sub-Protokoll={len(L)}')
    persess = collections.Counter((r['job'], r['sid']) for r in R)
    print('  Starts je Sitzung:', dict((k[1], v) for k, v in persess.items()))
    print('  Auftrags-Prompt Zeichen      ', dist([r['prompt'] for r in R]))
    print('  Start-Quittung Zeichen       ', dist([r['receipt'] for r in R]))
    print('  Ruecklauf-Nachricht Zeichen  ', dist([r['peer'] for r in R if r['npeer']]))
    print('  Ruecklauf gesamt Zeichen     ', dist([r['ret'] for r in R]))
    print('  Handback im Sub (Zeichen)    ', dist([r['hb'] for r in L if r.get('nhb')]))
    print('  Sub: API-Zuege               ', dist([r['calls'] for r in L]))
    print('  Sub: Werkzeugaufrufe         ', dist([r['ntools'] for r in L]))
    print('  Sub: Start-Kontext (Sockel)  ', dist([r['base'] for r in L]))
    print('  Sub: Spitzen-Kontext         ', dist([r['peak'] for r in L]))
    print('  Sub: Summe verarbeitet (ctx) ', dist([r['sctx'] for r in L]))
    print('  Sub: neu geschrieben cc+out  ', dist([r['cc'] + r['out'] for r in L]))
    print('  Dauer Start->Ruecklauf (s)   ', dist([r['dur'] for r in R if r['dur'] is not None]))
    print('  Sub-Laufzeit lt. Protokoll(s)', dist([r['subdur'] for r in L]))
    ok = [r for r in L if r['ret'] and r['peak']]
    print('  Ruecklauf-Tokens(Z/3,5) / Sub-Spitzenkontext %:', dist([100 * (r['ret'] / CPT) / r['peak'] for r in ok]).replace('sum', 'x'))
    print('  Ruecklauf-Tokens(Z/3,5) / (Sub-Spitze minus Sockel) %:', dist([100 * (r['ret'] / CPT) / max(r['peak'] - r['base'], 1) for r in ok]).replace('sum', 'x'))
    print(f"  SUMMEN: Prompts {sum(r['prompt'] or 0 for r in R):,} Z | Ruecklauf {sum(r['ret'] for r in R):,} Z (~{sum(r['ret'] for r in R)/CPT:,.0f} tok) | Sub-Spitzen {sum(r['peak'] for r in L):,} tok | Sub verarbeitet {sum(r['sctx'] for r in L)/1e6:.1f}M tok")
print('\nGroesste 12 Ruecklaeufe:')
for r in sorted(rows, key=lambda r: -r['ret'])[:12]:
    print(f"  {r['ret']:>7,} Z | {r['job']} {r['sid']} | {str(r['desc'])[:50]} | prompt {r['prompt']:,} | Sub-Spitze {r.get('peak',0):,} | Sub-Zuege {r.get('calls')}")
# was lesen die Subs?
sg = D(lambda: [0, 0, 0])
for S in ALLS:
    for X in S['subs']:
        for it in X['items']:
            if it['kind'] == 'tool_result':
                a = sg[cat(it['tool'])]; a[0] += 1; a[1] += it['chars'] + it.get('other', 0); a[2] += it['imgs']
T = sum(v[1] for v in sg.values())
print(f'\nWas die Subs selbst an Werkzeug-Antworten aufnehmen (bleibt im Sub, NICHT im Hauptchat): {T:,} Zeichen')
for g, v in sorted(sg.items(), key=lambda x: -x[1][1])[:12]: print(f'  {g[:45]:45} n={v[0]:5} chars={v[1]:>10,} {100*v[1]/T:5.1f}% bilder={v[2]}')
subskills = collections.Counter((sk['name']) for S in ALLS for X in S['subs'] for sk in X['skills'])
print('Skill-Ladungen in Subs:', dict(subskills))

# Warte-/Status-Zuege
print('\n=== C2) Router-Zuege waehrend laufender Subs + Werkzeug-Klassen (gemessen) ===')
for scope in ['GESAMT'] + JOBS:
    cls = collections.Counter(); wcls = collections.Counter(); toolcls = collections.Counter(); ncalls = 0
    for S in ALLS:
        if scope != 'GESAMT' and S['job'] != scope: continue
        wins = [(r['launch'], r['ret_ts']) for r in rows if r['sid'] == S['sid'] and r['job'] == S['job'] and r['launch'] and r['has_return']]
        for c in S['calls']:
            ncalls += 1
            cl = set(x[1] for x in c['tools'])
            for x in c['tools']: toolcls[x[1]] += 1
            kind = 'nur Text (kein Werkzeug)' if not cl else ('enthaelt Arbeit' if 'Arbeit' in cl else '+'.join(sorted(cl)))
            cls[kind] += 1
            if any(a <= c['ts'] <= b for a, b in wins): wcls[kind] += 1
    if not ncalls: continue
    print(f'--- {scope}: Hauptchat-Zuege {ncalls}; davon waehrend >=1 Sub laeuft: {sum(wcls.values())}')
    print('   Werkzeugaufrufe nach Klasse:', dict(toolcls.most_common()))
    print('   Zuege nach Art (alle):', dict(cls.most_common(8)))
    if wcls: print('   Zuege nach Art (Sub laeuft):', dict(wcls.most_common(8)))

# ---------- D) Fixlast
print('\n=== D) Fixlast ===')
print('Start-Kontext je Sitzung (erster API-Zug; System-Prompt+Werkzeuge+Listen+CLAUDE.md+erste Nachricht), gemessen:', dist([S['calls'][0]['ctx'] for S in ALLS if S['calls']]))
print('Kontext direkt nach Kompaktierung (postTokens lt. Protokoll):', dist([c['post'] for S in ALLS for c in S['compactions'] if c['post']]))
# erster Zug nach Kompaktierung
fa = []
for S in ALLS:
    segs = {}
    for c in S['calls']: segs.setdefault(c['seg'], c['ctx'])
    fa += [v for kk, v in segs.items() if kk > 0]
print('Kontext im ersten Zug NACH Kompaktierung (gemessen, inkl. neu eingespielter Listen/Skills):', dist(fa))
hk = D(lambda: [0, 0, 0])
for S in ALLS:
    for kk, v in S['hooks'].items():
        a = hk[kk]; a[0] += v[0]; a[1] += v[1]; a[2] += v[2]
print('\nHooks im Hauptchat (Ereignis | Art | Befehl): n | ins Modell gerenderte Zeichen | Rohinhalt Zeichen')
for kk, v in sorted(hk.items(), key=lambda x: -x[1][1] - x[1][0] / 1e6)[:22]: print(f'  {str(kk[0]):17} {kk[1]:24} {kk[2][:70]:70} n={v[0]:5} rendered={v[1]:>10,} roh={v[2]:>10,}')
print('\nUserPromptSubmit-Zusatzkontext je Sitzung: n Einspielungen | Nutzer-Nachrichten | Zeichen gesamt | Median je Einspielung | verschiedene Texte')
ups_all = []; variants = D(lambda: [0, 0, ''])
for S in ALLS:
    u = S['ups_ctx']
    if not u: continue
    ups_all += [x[0] for x in u]
    for rc, h, txt, _t in u:
        key = re.sub(r'\d+', '#', txt[:120]); a = variants[key]; a[0] += 1; a[1] += rc; a[2] = txt
    print(f"  {S['job']} {S['sid']} n={len(u):4} human={S['human']:4} chars={sum(x[0] for x in u):>9,} med={sorted(x[0] for x in u)[len(u)//2]:>6,} versch.={len(set(x[1] for x in u))}")
print('  Verteilung Zeichen je Einspielung:', dist(ups_all))
print('  Text-Varianten (Ziffern neutralisiert):')
for kk, v in sorted(variants.items(), key=lambda x: -x[1][1])[:8]: print(f'   n={v[0]:4} chars={v[1]:>9,} :: {v[2][:260]}')
print('\nAttachments mit Modell-Sichtbarkeit (rendered) gesamt:')
at = D(lambda: [0, 0])
for S in ALLS:
    for kk, v in S['att'].items(): a = at[kk]; a[0] += v[0]; a[1] += v[1]
for kk, v in sorted(at.items(), key=lambda x: -x[1][1])[:16]: print(f'  {kk[:45]:45} n={v[0]:5} chars={v[1]:>10,} mittel={v[1]/max(v[0],1):>8,.0f}')
print('\nSkill-Texte im Hauptchat: name | Ladungen | Sitzungen | Zeichen min/med/max | Summe | Mehrfach in derselben Sitzung (Zusatz-Ladungen, Zeichen) | davon im selben Kompakt-Abschnitt')
sk = D(list)
for S in ALLS:
    for x in S['skills']: sk[x['name']].append((S['job'], S['sid'], x['chars'], x['via'], x['seg'], x.get('ver')))
TS = 0; TW = 0; TW2 = 0
for nme, L in sorted(sk.items(), key=lambda x: -sum(y[2] for y in x[1])):
    ch = sorted(y[2] for y in L); per = D(list); perseg = D(list)
    for y in L: per[(y[0], y[1])].append(y[2]); perseg[(y[0], y[1], y[4])].append(y[2])
    extra = sum(len(v) - 1 for v in per.values()); wasted = sum(sum(v[1:]) for v in per.values())
    extra2 = sum(len(v) - 1 for v in perseg.values()); wasted2 = sum(sum(v[1:]) for v in perseg.values())
    TS += sum(ch); TW += wasted; TW2 += wasted2
    print(f"  {nme[:22]:22} n={len(L):3} sess={len(per):2} Z={ch[0]:,}/{ch[len(ch)//2]:,}/{ch[-1]:,} sum={sum(ch):>8,} mehrfach={extra} ({wasted:,} Z) selberAbschnitt={extra2} ({wasted2:,} Z) via={dict(collections.Counter(y[3] for y in L))} ver={sorted(set(str(y[5]) for y in L))[:6]}")
print(f'  SUMME Skill-Texte {TS:,} Z (~{TS/CPT:,.0f} tok geschaetzt); Mehrfach-Ladungen je Sitzung {TW:,} Z; davon im selben Kompakt-Abschnitt {TW2:,} Z')
print('  Skill-Ladungen je Sitzung:', dist([len(S['skills']) for S in ALLS]))

# PO-Referenzdateien per Read
print('\nPO-Referenz-/Skill-Dateien per Read (Pfad enthaelt produktions-ordnung): Hauptchat und Subs')
for label, src in (('Hauptchat', [(S, S) for S in ALLS]), ('Subs', [(S, X) for S in ALLS for X in S['subs']])):
    f = D(lambda: [0, 0, set()])
    for S, X in src:
        for it in X['items']:
            if it['kind'] == 'tool_result' and it['tool'] == 'Read' and 'produktions-ordnung' in str(it.get('key', '')):
                nm = re.sub(r'.*produktions-ordnung/[\d.]+/', '', it['key']); a = f[nm]; a[0] += 1; a[1] += it['chars']; a[2].add((S['sid'], X.get('agentId')))
    tot = sum(v[1] for v in f.values()); n = sum(v[0] for v in f.values())
    print(f'  {label}: {n} Lesungen, {tot:,} Zeichen (~{tot/CPT:,.0f} tok geschaetzt)')
    for nm, v in sorted(f.items(), key=lambda x: -x[1][1])[:8]: print(f'     {nm[:60]:60} n={v[0]:4} chars={v[1]:>9,} mittel={v[1]//max(v[0],1):>7,} in {len(v[2])} Kontexten')

# ---------- E) Wiederholte Lesungen
print('\n=== E) Wiederholte Lesungen im Hauptchat ===')
for tool, label in (('Read', 'Read (Datei+Bereich)'), ('notion-fetch', 'notion-fetch (Seiten-ID)')):
    for scope in ['GESAMT'] + JOBS:
        n = 0; tot = 0; rep = 0; repch = 0; rep2 = 0; repch2 = 0; repimg = 0; top = []
        for S in ALLS:
            if scope != 'GESAMT' and S['job'] != scope: continue
            per = D(list)
            for it in S['items']:
                if it['kind'] == 'tool_result' and (it['tool'] == tool or it['tool'].endswith(tool)) and not it.get('err'):
                    per[(it.get('key'), str(it.get('range')))].append(it)
            for kk, L in per.items():
                n += len(L); tot += sum(i['chars'] for i in L)
                if len(L) > 1:
                    rep += len(L) - 1; repch += sum(i['chars'] for i in L[1:]); repimg += sum(i['imgs'] for i in L[1:])
                    top.append((sum(i['chars'] for i in L[1:]), len(L), S['job'], S['sid'], str(kk[0])[-70:]))
                segs = D(list)
                for i in L: segs[i['seg']].append(i)
                for LL in segs.values():
                    if len(LL) > 1: rep2 += len(LL) - 1; repch2 += sum(i['chars'] for i in LL[1:])
        if not n: continue
        print(f'  {label:26} {scope:9} Lesungen={n:5} Zeichen={tot:>10,} | Wiederholungen={rep:4} ({100*rep/n:4.1f}%) Zeichen={repch:>9,} ({100*repch/max(tot,1):4.1f}%, ~{repch/CPT:,.0f} tok) Bilder={repimg} | im selben Kompakt-Abschnitt: {rep2} / {repch2:,} Z')
        if scope == 'GESAMT':
            for t in sorted(top, reverse=True)[:8]: print(f'       {t[0]:>8,} Z verschwendet | {t[1]}x gelesen | {t[2]} {t[3]} | {t[4]}')
# Subs: dieselbe Notion-Seite von mehreren Subs einer Sitzung
print('\n  Notion-Seiten, die mehrere Subs derselben Sitzung jeweils neu holen:')
tn = 0; tch = 0; trep = 0; trch = 0; top = []
for S in ALLS:
    per = D(list)
    for X in S['subs']:
        for it in X['items']:
            if it['kind'] == 'tool_result' and it['tool'].endswith('notion-fetch'): per[it.get('key')].append((X['agentId'], it['chars']))
    for kk, L in per.items():
        tn += len(L); tch += sum(c for _, c in L)
        if len(L) > 1: trep += len(L) - 1; trch += sum(c for _, c in L[1:]); top.append((sum(c for _, c in L[1:]), len(L), len(set(a for a, _ in L)), S['job'], S['sid'], kk))
print(f'   Sub-Fetches gesamt {tn}, Zeichen {tch:,}; Wiederholungen derselben Seite innerhalb einer Sitzung {trep} ({100*trep/max(tn,1):.0f}%), Zeichen {trch:,} ({100*trch/max(tch,1):.0f}%)')
for t in sorted(top, reverse=True)[:8]: print(f'       {t[0]:>8,} Z | {t[1]}x von {t[2]} Subs | {t[3]} {t[4]} | {t[5]}')
# ToolSearch-Wiederholungen
print('\n  ToolSearch im Hauptchat je Sitzung (jede Ladung kostet gemessen im Median s.o.):')
for S in ALLS:
    q = [tu['input'].get('query', '') for tu in S['tooluses'].values() if tu['name'] == 'ToolSearch']
    if q:
        names = [x for s in q for x in s.replace('select:', '').split(',')]
        cn = collections.Counter(names)
        print(f"   {S['job']} {S['sid']} Aufrufe={len(q):3} angeforderte Werkzeugnamen={len(names):4} verschiedene={len(cn):3} Mehrfach-Anforderungen={len(names)-len(cn)} Kompaktierungen={len(S['compactions'])}")
