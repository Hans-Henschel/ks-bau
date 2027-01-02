# -*- coding: utf-8 -*-
# Notion: Anteil neueste Fassung, Job-Zeilen-Ballast, Schema-Wiederholungen, Vorher/Nachher 0.19.0, Zweck-Tabelle.
import pickle, os, re, collections, sys, json, statistics
sys.stdout.reconfigure(encoding='utf-8')
H = os.path.dirname(os.path.abspath(__file__))
F = pickle.load(open(os.path.join(H, 'fetch.pkl'), 'rb')); R = pickle.load(open(os.path.join(H, 'notion.pkl'), 'rb')); SESS = pickle.load(open(os.path.join(H, 'sess.pkl'), 'rb'))
for who in ('main', 'sub'):
    P = [r for r in F if r['who'] == who and r['parent'] == 'Prompts' and r['cont'] > 0]
    tot = 0; first = 0; multi = 0; nsec = []
    for r in P:
        body = r['body'].replace('\\n', '\n'); cs = body.find('<content>'); cont = body[cs:]
        hs = [m.start() for m in re.finditer(r'\n## [^\n]+', cont)]
        tot += len(cont); nsec.append(len(hs))
        if len(hs) >= 2: multi += 1; first += hs[1]  # Kopf + erste (oberste = neueste) Fassung
        else: first += len(cont)
    print(f"{who}: Prompt-Seiten-Lesungen n={len(P)} Inhalt={tot:,} | mit >=2 Abschnitten: {multi} | Kopf+oberste Fassung={first:,} ({100*first/tot:.0f}%) -> Rest (aeltere Fassungen)={tot-first:,} ({100*(tot-first)/tot:.0f}%) | Abschnitte Median {statistics.median(nsec)} max {max(nsec)}")
    J = [r for r in F if r['who'] == who and r['parent'] == 'Jobs']
    print(f"   Jobs-Seiten: n={len(J)} Zeichen={sum(r['chars'] for r in J):,} davon Eigenschaften={sum(r['prop'] for r in J):,} Adressen={sum(r['urlc'] for r in J):,}; Lesungen mit >10k Eigenschaften: {sum(1 for r in J if r['prop']>10000)} ({sum(r['prop'] for r in J if r['prop']>10000):,} Zeichen)")
    Sx = [r for r in F if r['who'] == who and r['parent'] == '(Datenbank/Schema)']
    c = collections.Counter((r['sid'], r['aid'], r['id']) for r in Sx)
    print(f"   Schema-Lesungen: n={len(Sx)} Zeichen={sum(r['chars'] for r in Sx):,} verschiedene Datenbanken={len({r['id'] for r in Sx})}; Wiederholung im selben Akteur={sum(v-1 for v in c.values())}")
    U = [r for r in F if r['who'] == who]
    print(f"   Adressen-Zeichen in allen Fetches: {sum(r['urlc'] for r in U):,} von {sum(r['chars'] for r in U):,} ({100*sum(r['urlc'] for r in U)/sum(r['chars'] for r in U):.0f}%)")
# Zweck-Tabelle
ZW = {'notion-fetch': None, 'notion-query-data-sources': 'Abfrage (Zeilen suchen/zaehlen)', 'notion-search': 'Suche', 'notion-create-pages': 'Seite anlegen (Prompt/Asset/Lauf)', 'notion-update-page': 'Nachtragen/Aendern', 'notion-create-file-upload': 'Datei-Upload vorbereiten', 'notion-create-attachment': 'Anhang'}
def zweck(r):
    if r['tool'] != 'notion-fetch': return ZW.get(r['tool'], r['tool'])
    f = FM.get(id(r))
    return 'Lesen: ' + (f['parent'] if f else '?')
FM = {}
key = {(r['sid'], r['aid'], r['k']): r for r in F}
tab = collections.defaultdict(lambda: [0, 0, 0])
for r in R:
    f = key.get((r['sid'], r['aid'], r['k']))
    z = ('Lesen: ' + f['parent']) if (r['tool'] == 'notion-fetch' and f) else ZW.get(r['tool'], r['tool'])
    a = tab[(r['who'], z)]; a[0] += 1; a[1] += r['chars']; a[2] += len(json.dumps(r['input'], ensure_ascii=False))
for who in ('main', 'sub'):
    print(f"\nZweck-Tabelle {who}: Zweck | n | Antwort-Zeichen | Eingabe-Zeichen (eigene Ausgabe)")
    for k, v in sorted(tab.items(), key=lambda x: -(x[1][1] + x[1][2])):
        if k[0] == who: print(f"   {k[1][:44]:44} {v[0]:5} {v[1]:>10,} {v[2]:>10,}")
# Vorher/Nachher Notion im Hauptchat
print('\nNotion im Hauptchat je Sitzung: Version | Antwort-Zeichen | Eingabe-Zeichen | Fetches | Zufluss | Anteil Antwort (Z/1,82) am Zufluss')
agg = collections.defaultdict(lambda: [0, 0, 0, 0, 0, 0])
for sid, s in SESS.items():
    rr = [r for r in R if r['sid'] == sid and r['who'] == 'main']; rs = [r for r in R if r['sid'] == sid and r['who'] == 'sub']
    oc = sum(r['chars'] for r in rr); ic = sum(len(json.dumps(r['input'], ensure_ascii=False)) for r in rr); nf = sum(1 for r in rr if r['tool'] == 'notion-fetch')
    job = rr[0]['job'] if rr else '?'
    print(f"  {job[-4:]} {sid[:4]} {s['ver']:8} aus={oc:>9,} ein={ic:>9,} fetch={nf:3} zufluss={s['infl']/1000:6.0f}k anteil={100*(oc/1.82)/max(s['infl'],1):4.1f}%  sub_aus={sum(r['chars'] for r in rs):>9,}")
    g = ('DHL ' if job == 'RSYM-DHL' else job[-4:] + ' ') + ('0.19' if s['ver'].startswith('0.19') else 'vor')
    a = agg[g]; a[0] += oc; a[1] += ic; a[2] += nf; a[3] += s['infl']; a[4] += sum(r['chars'] for r in rs); a[5] += s['gi'] + s['gv'] + s['grun']
for g, a in sorted(agg.items()): print(f"  SUMME {g}: Antwort={a[0]:,} Eingabe={a[1]:,} Fetches={a[2]} Zufluss={a[3]/1e6:.2f}M Anteil={100*(a[0]/1.82)/max(a[3],1):.1f}% | Subs Antwort={a[4]:,} | Laeufe={a[5]} | Antwort-Zeichen Haupt je Lauf={a[0]/max(a[5],1):,.0f} | Haupt+Sub je Lauf={(a[0]+a[4])/max(a[5],1):,.0f}")
