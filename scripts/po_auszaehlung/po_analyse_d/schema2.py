import json,glob,collections
from pathlib import Path
root=(Path.home() / '.claude/projects').as_posix()  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
jobs=['AI-BKW','AI-BMUKN','AI-Test','RSYM-DHL','RSYM-IU3']
origin=collections.Counter(); ex={}; uu=collections.Counter(); tooln=collections.Counter(); metaK=collections.Counter()
ismeta=collections.Counter(); qop=collections.Counter(); msgid_lines=collections.Counter(); stypes=collections.Counter()
def short(s,n=600):
    s=s if isinstance(s,str) else json.dumps(s,ensure_ascii=False)
    return s[:n]
nfiles=0
for j in jobs:
    for f in glob.glob(f'{root}/G--Google-Drive-02-Jobs-{j}/**/*.jsonl',recursive=True):
        f=f.replace(chr(92),'/'); side='sub' if '/subagents/' in f else 'main'; nfiles+=1
        with open(f,encoding='utf-8',errors='replace') as fh:
            for line in fh:
                try:o=json.loads(line)
                except: continue
                t=o.get('type')
                if 'uuid' in o: uu[o['uuid']]+=1
                if t=='queue-operation':
                    c=o.get('content') or ''
                    k=(o.get('operation'), c[:25] if isinstance(c,str) else 'obj')
                    qop[(o.get('operation'),)]+=1; ex.setdefault(('qop',o.get('operation'),(c[:18] if isinstance(c,str) else '')),short(line,900))
                if t=='user':
                    m=o.get('message',{}); c=m.get('content')
                    kinds=tuple(sorted(set(b.get('type') for b in c))) if isinstance(c,list) else ('str',)
                    og=o.get('origin'); ogk=og.get('kind') if isinstance(og,dict) else og
                    key=(side,kinds,ogk,bool(o.get('isMeta')),bool(o.get('sourceToolUseID')),bool(o.get('isCompactSummary')))
                    origin[key]+=1
                    if key not in ex or (len(ex[key])<300): ex[key]=short({k:v for k,v in o.items() if k not in('cwd','sessionId','version','gitBranch','userType','entrypoint')},1200)
                if t=='assistant':
                    m=o.get('message',{}); msgid_lines[m.get('id')]+=1
                    for b in m.get('content',[]):
                        if b.get('type')=='tool_use':
                            n=b['name']; tooln[(side,n if not n.startswith('mcp__') else 'mcp__'+n.split('__')[1][:8]+'__'+n.split('__')[-1])]+=1
                            if n in('Agent','Task','SendMessage','TaskOutput','TaskStop','Skill','SubagentHandback','ToolSearch','Monitor'):
                                ex.setdefault(('tooluse',side,n),short(b,1200))
    for f in glob.glob(f'{root}/G--Google-Drive-02-Jobs-{j}/**/*.meta.json',recursive=True):
        d=json.load(open(f,encoding='utf-8'))
        metaK[tuple(sorted(d.keys()))]+=1; ex.setdefault(('meta',tuple(sorted(d.keys()))),short(d,800)); stypes[d.get('agentType')]+=1
print('files',nfiles,'uuids',len(uu),'dup uuids',sum(1 for v in uu.values() if v>1), 'max',max(uu.values()))
print('msg ids',len(msgid_lines),'lines/msg dist',collections.Counter(msgid_lines.values()).most_common(8))
print('QOP',dict(qop))
print('USER kinds');[print(' ',k,v) for k,v in sorted(origin.items(),key=lambda x:-x[1])]
print('TOOLS');[print(' ',k,v) for k,v in sorted(tooln.items(),key=lambda x:-x[1])]
print('META',dict(metaK),dict(stypes))
print('EX')
for k,v in ex.items(): print('##',k,'\n',v,'\n')
