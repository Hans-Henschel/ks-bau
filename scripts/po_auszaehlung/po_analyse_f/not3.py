# -*- coding: utf-8 -*-
# Teil 2 a/b: notion-fetch nach Seitenart, Zusammensetzung, Auslagerung, Wiederholungs-Ursachen.
import pickle, os, re, collections, sys, json, statistics
sys.stdout.reconfigure(encoding='utf-8')
H = os.path.dirname(os.path.abspath(__file__))
R = pickle.load(open(os.path.join(H, 'notion.pkl'), 'rb'))
OUT = pickle.load(open(os.path.join(H, 'f.pkl'), 'rb'))
def nid(x):
    m = re.search(r'([0-9a-f]{32})', json.dumps(x, ensure_ascii=False).replace('-', '')); return m.group(1) if m else json.dumps(x)[:60]
URL = re.compile(r'https?://[^\s"\\<>)]+|file-upload://[^\s"\\<>)]+|file://[^\s"\\<>)]+|collection://[0-9a-f\-]+')
F = [r for r in R if r['tool'] == 'notion-fetch']
for r in F:
    t = r['text']; r['id'] = nid(r['input'])
    m = re.match(r'Error: result \(([\d\.]+) characters', t)
    r['off'] = bool(m); r['true'] = int(m.group(1).replace('.', '')) if m else r['chars']
    try: j = json.loads(t)
    except Exception: j = None
    r['typ'] = ((j or {}).get('metadata') or {}).get('type') if j else ('ausgelagert' if m else ('fehler' if r['err'] else '?'))
    r['title'] = (j or {}).get('title', '') if j else ''
    body = (j or {}).get('text', '') if j else ''
    pm = re.search(r'<parent-data-source url="[^"]*" name="([^"]*)"', body); r['parent'] = pm.group(1) if pm else ('(Datenbank/Schema)' if r['typ'] in ('database', 'data_source', 'data-source') else ('(ohne DB-Eltern)' if j else r['typ']))
    a = re.search(r'<ancestor-path>.*?</ancestor-path>', body, re.S); p = re.search(r'<properties>.*?</properties>', body, re.S); c = re.search(r'<content>.*?</content>', body, re.S)
    r['anc'] = len(a.group(0)) if a else 0; r['prop'] = len(p.group(0)) if p else 0; r['cont'] = len(c.group(0)) if c else 0
    r['urlc'] = sum(len(u) for u in URL.findall(body)); r['urln'] = len(URL.findall(body))
    r['fass'] = len(re.findall(r'\n#{1,3} (?:Fassung|v\d{3}|F\d+\b)', body)) + len(re.findall(r'\\n#{1,3} (?:Fassung|v\d{3})', body))
    r['code'] = sum(len(x) for x in re.findall(r'```.*?```', body, re.S))
    r['body'] = body
pickle.dump(F, open(os.path.join(H, 'fetch.pkl'), 'wb'))
for who in ('main', 'sub'):
    X = [r for r in F if r['who'] == who]
    print(f"\n=== notion-fetch {who}: n={len(X)} Zeichen im Kontext={sum(r['chars'] for r in X):,}; ausgelagert (zu gross) n={sum(r['off'] for r in X)} wahre Groesse={sum(r['true'] for r in X if r['off']):,}")
    g = collections.defaultdict(list)
    for r in X: g[r['parent']].append(r)
    print('  Seitenart (Eltern-Datenbank) | n | Zeichen | Median | max | Anteil Eigenschaften | Inhalt | davon Adressen(URL) | Code-Bloecke(Prompts)')
    for k, v in sorted(g.items(), key=lambda kv: -sum(r['chars'] for r in kv[1])):
        T = sum(r['chars'] for r in v) or 1
        print(f"  {k[:34]:34} {len(v):4} {T:>10,} {statistics.median([r['chars'] for r in v]):>8,.0f} {max(r['chars'] for r in v):>7,} prop={100*sum(r['prop'] for r in v)/T:4.0f}% cont={100*sum(r['cont'] for r in v)/T:4.0f}% url={100*sum(r['urlc'] for r in v)/T:4.0f}% code={100*sum(r['code'] for r in v)/T:4.0f}% anc={100*sum(r['anc'] for r in v)/T:3.0f}%")
print('\n=== Top 15 Einzel-Antworten Hauptchat (im Kontext) ===')
for r in sorted([r for r in F if r['who'] == 'main'], key=lambda r: -r['chars'])[:15]:
    print(f"  {r['chars']:>6,} {r['job'][-3:]} {r['sid'][:4]} [{r['parent'][:16]}] {r['title'][:48]!r} prop={r['prop']:,} cont={r['cont']:,} url={r['urlc']:,}/{r['urln']} code={r['code']:,} fassungen~{r['fass']}")
print('\n=== ausgelagerte (ueber Grenze) ===')
for r in sorted([r for r in F if r['off']], key=lambda r: -r['true'])[:12]: print(f"  {r['true']:>7,} {r['who']} {r['job'][-3:]} {r['sid'][:4]} id={r['id'][:8]} {r['desc'] or ''}")
# Nachlesen ausgelagerter Dateien
n = 0; ch = 0; nb = 0; chb = 0
for S in OUT:
    for who, ev in [('main', S['ev'])] + [('sub', X['ev']) for X in S['subs']]:
        uses = {e['id']: e for e in ev if e['t'] == 'use'}
        for e in ev:
            if e['t'] == 'res':
                u = uses.get(e['id']) or {'input': {}}; s = json.dumps(u['input'], ensure_ascii=False)
                if 'tool-results' in s and 'notion' in s:
                    if who == 'main': n += 1; ch += e['chars']
                    else: nb += 1; chb += e['chars']
print(f"Nachlesen ausgelagerter Notion-Antworten (Read/Bash auf tool-results/mcp-…notion…): Hauptchat n={n} Zeichen={ch:,}; Subs n={nb} Zeichen={chb:,}")
# Wiederholungen: Ursache
print('\n=== Wiederholungen: Ursachen ===')
def writes_between(ev_rows, pid, k0, k1): return [w for w in ev_rows if w['tool'] in ('notion-update-page', 'notion-create-pages') and k0 < w['k'] < k1 and pid in json.dumps(w['input']).replace('-', '')]
for who in ('main', 'sub'):
    by = collections.defaultdict(list)
    for r in R:
        if r['who'] == who: by[(r['sid'], r['aid'])].append(r)
    cause = collections.Counter(); cchars = collections.Counter(); ex = collections.defaultdict(list)
    for key, rows in by.items():
        last = {}
        fr = [r for r in rows if r['tool'] == 'notion-fetch']
        for r in fr:
            pid = nid(r['input'])
            if pid in last:
                p = last[pid]
                own_write = writes_between(rows, pid, p['k'], r['k'])
                nxt_write = [w for w in rows if w['tool'] in ('notion-update-page',) and r['k'] < w['k'] <= r['k'] + 12 and pid in json.dumps(w['input']).replace('-', '')]
                comp = r['seg'] != p['seg']
                off_prev = p['text'].startswith('Error: result')
                if off_prev: c = '0 erste Antwort war ausgelagert/Fehler'
                elif comp: c = '1 nach Kompaktierung'
                elif own_write and nxt_write: c = '2 nach eigenem Schreiben UND vor naechstem Schreiben'
                elif own_write: c = '3 Kontroll-Lesen nach eigenem Schreiben'
                elif nxt_write: c = '4 Neu-Lesen vor Schreiben (ohne eigene Aenderung dazwischen)'
                else: c = '5 ohne Schreiben davor/danach'
                cause[c] += 1; cchars[c] += r['chars']; ex[c].append((r['chars'], r['sid'][:4], r['aid'][:6], pid[:8], p['ts'][5:16], r['ts'][5:16], r.get('desc')))
            last[pid] = r
    tot = sum(cause.values()); print(f"{who}: Wiederholungen im selben Akteur {tot}, Zeichen {sum(cchars.values()):,}")
    for c, v in sorted(cause.items()): print(f"   {c:62} n={v:4} ({100*v/tot:4.1f}%) Zeichen={cchars[c]:>10,}")
# Subs: erste Lesung einer Seite, die in der Sitzung schon ein anderer Akteur gelesen hat
first = {}; cross = 0; crossc = 0; ownrep = 0; ownc = 0; uniq = 0; uniqc = 0
bypage = collections.defaultdict(lambda: [0, 0, set()])
for r in sorted(F, key=lambda r: r['ts']):
    k = (r['sid'], r['id'])
    if r['who'] == 'sub':
        seen_by = first.get(k, set())
        if (r['aid'] in seen_by): ownrep += 1; ownc += r['chars']
        elif seen_by: cross += 1; crossc += r['chars']; bypage[k][0] += 1; bypage[k][1] += r['chars']; bypage[k][2].add(r['aid'])
        else: uniq += 1; uniqc += r['chars']
    first.setdefault(k, set()).add(r['aid'] or 'MAIN')
print(f"\nSub-Fetches: erstmals in der Sitzung {uniq} ({uniqc:,}) | Seite schon von anderem Akteur (Haupt/anderer Sub) gelesen {cross} ({crossc:,}) | Wiederholung im selben Sub {ownrep} ({ownc:,})")
T = {(r['sid'], r['id']): (r['title'], r['parent']) for r in F if r['title']}
for k, v in sorted(bypage.items(), key=lambda kv: -kv[1][1])[:8]: print(f"   {v[0]:3}x von {len(v[2])} Subs, {v[1]:>9,} Zeichen: {k[0][:4]} {k[1][:8]} {T.get(k)}")
