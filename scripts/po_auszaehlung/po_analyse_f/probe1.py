# -*- coding: utf-8 -*-
import json, glob
from pathlib import Path
ROOT=(Path.home() / '.claude/projects').as_posix()  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
n=0
for p in glob.glob(ROOT+'/G--Google-Drive-02-Jobs-AI-BKW/*.jsonl')[:3]+glob.glob(ROOT+'/G--Google-Drive-02-Jobs-RSYM-IU3/*.jsonl'):
    for line in open(p,encoding='utf-8',errors='replace'):
        if '"type":"image"' not in line: continue
        o=json.loads(line)
        if o.get('type')!='user': continue
        def strip(x):
            if isinstance(x,dict): return {k:(('<b64 %d>'%len(v)) if k in('data','base64') and isinstance(v,str) and len(v)>200 else strip(v)) for k,v in x.items()}
            if isinstance(x,list): return [strip(v) for v in x]
            if isinstance(x,str) and len(x)>300: return x[:300]+'...'
            return x
        print(json.dumps(strip(o),ensure_ascii=False)[:2500]); print('---')
        n+=1
        if n%2==0: break
    if n>=6: break
