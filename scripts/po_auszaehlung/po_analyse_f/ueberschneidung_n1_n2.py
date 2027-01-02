# -*- coding: utf-8 -*-
# Nur lesend. Ueberschneidung N1 (Kontroll-Lesen nach eigenem Schreiben, Klassen 2+3 aus not3.py)
# mit N2 (Altfassungs-Zeichen auf Prompt-Seiten, Logik aus not6.py). Fuer Konzept PO-Renovierung Fassung 8.
import pickle, os, re, collections, sys, json
sys.stdout.reconfigure(encoding='utf-8')
H = os.path.dirname(os.path.abspath(__file__))
R = pickle.load(open(os.path.join(H, 'notion.pkl'), 'rb'))
FE = pickle.load(open(os.path.join(H, 'fetch.pkl'), 'rb'))
fkey = {(r['sid'], r['aid'], r['k']): r for r in FE}


def nid(x):
    m = re.search(r'([0-9a-f]{32})', json.dumps(x, ensure_ascii=False).replace('-', ''))
    return m.group(1) if m else json.dumps(x)[:60]


def alt(f):
    """Zeichen unterhalb von Kopf + oberster Fassung (wie not6.py); 0, wenn < 2 Abschnitte."""
    body = f['body'].replace('\\n', '\n'); cs = body.find('<content>'); cont = body[cs:]
    hs = [m.start() for m in re.finditer(r'\n## [^\n]+', cont)]
    return (len(cont) - hs[1]) if len(hs) >= 2 else 0


def writes_between(rows, pid, k0, k1):
    return [w for w in rows if w['tool'] in ('notion-update-page', 'notion-create-pages') and k0 < w['k'] < k1 and pid in json.dumps(w['input']).replace('-', '')]


for who in ('main', 'sub'):
    # N2 gesamt (Gegenprobe gegen F:188)
    P = [r for r in FE if r['who'] == who and r['parent'] == 'Prompts' and r['cont'] > 0]
    n2 = sum(alt(r) for r in P)
    by = collections.defaultdict(list)
    for r in R:
        if r['who'] == who: by[(r['sid'], r['aid'])].append(r)
    n1 = [];
    for key, rows in by.items():
        last = {}
        for r in [r for r in rows if r['tool'] == 'notion-fetch']:
            pid = nid(r['input'])
            if pid in last:
                p = last[pid]
                own = writes_between(rows, pid, p['k'], r['k'])
                comp = r['seg'] != p['seg']; off_prev = p['text'].startswith('Error: result')
                if not off_prev and not comp and own: n1.append(r)
            last[pid] = r
    n1c = sum(r['chars'] for r in n1)
    hit = 0; hitn = 0; pn = 0; pc = 0; nof = 0; par = collections.Counter()
    for r in n1:
        f = fkey.get((r['sid'], r['aid'], r['k']))
        if not f: nof += 1; continue
        par[f['parent']] += 1
        if f['parent'] == 'Prompts' and f['cont'] > 0:
            pn += 1; pc += r['chars']; a = alt(f)
            if a: hitn += 1; hit += a
    print(f"{who}: N1 Lesungen={len(n1)} Zeichen={n1c:,} | N2 Altfassungs-Zeichen gesamt={n2:,} (Prompt-Lesungen {len(P)})")
    print(f"   N1 nach Seitenart: {dict(par)} | ohne Fetch-Zuordnung: {nof}")
    print(f"   N1 auf Prompt-Seiten: {pn} Lesungen, {pc:,} Zeichen | davon Altfassungs-Zeichen (= Ueberschneidung mit N2): {hit:,} in {hitn} Lesungen")
    print(f"   bereinigt N1+N2 = {n1c:,} + {n2:,} - {hit:,} = {n1c + n2 - hit:,} Zeichen = {(n1c + n2 - hit)/1.82:,.0f} Tokens (unbereinigt {(n1c+n2)/1.82:,.0f})")

# N4 (Sub liest Seite, die in der Sitzung schon ein anderer Akteur gelesen hat; Logik not3.py) gegen N2
first = {}; cross = []
for r in sorted(FE, key=lambda r: r['ts']):
    k = (r['sid'], nid(r['input']))
    if r['who'] == 'sub':
        seen = first.get(k, set())
        if r['aid'] not in seen and seen: cross.append(r)
    first.setdefault(k, set()).add(r['aid'] or 'MAIN')
cp = [r for r in cross if r['parent'] == 'Prompts' and r['cont'] > 0]
print(f"N4: {len(cross)} Lesungen, {sum(r['chars'] for r in cross):,} Zeichen | davon Prompt-Seiten {len(cp)}, {sum(r['chars'] for r in cp):,} Zeichen | Altfassungs-Zeichen darin (Ueberschneidung N4/N2): {sum(alt(r) for r in cp):,}")
