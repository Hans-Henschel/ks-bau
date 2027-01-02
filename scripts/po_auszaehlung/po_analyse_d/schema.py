import json,glob,collections
from pathlib import Path
root=(Path.home() / '.claude/projects').as_posix()  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
jobs=['AI-BKW','AI-BMUKN','AI-Test','RSYM-DHL','RSYM-IU3']
types=collections.Counter(); keys=collections.defaultdict(collections.Counter)
subt=collections.Counter(); att=collections.Counter(); tur=collections.Counter(); turkeys=collections.defaultdict(collections.Counter)
usagekeys=collections.Counter(); ex={}
for j in jobs:
    for f in glob.glob(f'{root}/G--Google-Drive-02-Jobs-{j}/**/*.jsonl',recursive=True):
        side='sub' if 'subagents' in f.replace(chr(92),'/') else 'main'
        with open(f,encoding='utf-8',errors='replace') as fh:
            for line in fh:
                try:o=json.loads(line)
                except: types['BAD']+=1; continue
                t=o.get('type'); types[(side,t)]+=1
                for k in o: keys[(side,t)][k]+=1
                if t=='system': subt[(side,o.get('subtype'))]+=1; ex.setdefault(('system',o.get('subtype')),line[:700])
                if t=='attachment':
                    a=o.get('attachment',{}); at=a.get('type'); att[(side,at,a.get('hookEvent') or a.get('hookName'))]+=1; ex.setdefault(('att',at),line[:900])
                if t=='assistant':
                    for k in (o.get('message',{}).get('usage') or {}): usagekeys[k]+=1
                r=o.get('toolUseResult')
                if isinstance(r,dict):
                    kk=tuple(sorted(r.keys()))
                    if 'agentId' in r or 'totalTokens' in r:
                        tur[kk]+=1; ex.setdefault(('agentres',kk),json.dumps({k:(v if not isinstance(v,(str,list)) or len(str(v))<300 else str(v)[:300]) for k,v in r.items()})[:2500])
                if t not in('user','assistant','system','attachment'): ex.setdefault(('type',t),line[:500])
print('TYPES');[print(' ',k,v) for k,v in sorted(types.items(),key=str)]
print('KEYS');[print(' ',k,dict(v)) for k,v in sorted(keys.items(),key=str)]
print('SYSTEM subtypes',dict(subt))
print('ATT');[print(' ',k,v) for k,v in sorted(att.items(),key=lambda x:-x[1])]
print('USAGE keys',dict(usagekeys))
print('AGENT RESULT keysets');[print(' ',k,v) for k,v in tur.items()]
print('EXAMPLES')
for k,v in ex.items(): print('##',k,'\n',v,'\n')
