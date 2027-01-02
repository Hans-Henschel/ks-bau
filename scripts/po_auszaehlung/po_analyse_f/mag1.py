# -*- coding: utf-8 -*-
import pickle, sys, collections, re, os
sys.stdout.reconfigure(encoding='utf-8')
H = os.path.dirname(os.path.abspath(__file__))
OUT = pickle.load(open(os.path.join(H, 'f.pkl'), 'rb')); ROWS = pickle.load(open(os.path.join(H, 'imgs2.pkl'), 'rb'))
M = '2446189a'
ins = collections.Counter(); tot = collections.Counter(); pr = collections.Counter(); urlc = collections.Counter(); n = collections.Counter()
STR = r'((?:[^"\\]|\\.)*)'
for S in OUT:
    for e in S['ev']:
        if e['t'] == 'res' and M in e['name']:
            t = e['name'].split('__')[-1]; x = e['text']; tot[t] += len(x); n[t] += 1
            m = re.search(r'"instruction":"' + STR + '"', x)
            if m: ins[t] += len(m.group(1))
            for p in re.findall(r'prompt: "' + STR + '"', x) + re.findall(r'"prompt":"' + STR + '"', x): pr[t] += len(p)
            urlc[t] += sum(len(u) for u in re.findall(r'https?://[^\s"]+', x))
for t in ('images_generate', 'video_generate', 'creations_wait', 'creations_get', 'creations_search', 'video_models_list', 'creations_request_upload'):
    print(t, 'n', n[t], 'gesamt', tot[t], '| Anweisungs-Text', ins[t], f"({100*ins[t]/max(tot[t],1):.0f}%)", '| Prompt-Echo', pr[t], f"({100*pr[t]/max(tot[t],1):.0f}%)", '| Adressen', urlc[t], f"({100*urlc[t]/max(tot[t],1):.0f}%)")
c = collections.Counter()
for r in ROWS:
    b = r['path'].split('/')[-1]; i = r['prod'].find(b); w = r['prod'][max(0, i - 600):i + 50]
    if 'render-preview' in w or 'conversions/' in w: c[(r['who'], r['dw'], r['dh'])] += 1
print('Lesungen von Anbieter-Vorschaubildern (render-preview):', sum(c.values()), c.most_common(8))
