import json,os,glob,re,collections
from pathlib import Path
BASE=(Path.home() / '.claude/projects').as_posix() + '/'  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
JOBS={'BKW':'G--Google-Drive-02-Jobs-AI-BKW','BMUKN':'G--Google-Drive-02-Jobs-AI-BMUKN','Test':'G--Google-Drive-02-Jobs-AI-Test'}
OUT=(Path.home() / 'AppData/Local/Temp/po_analyse_c1').as_posix() + '/'  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
def txt(content):
    if isinstance(content,str): return content,False
    t=[];tr=False
    for c in content:
        if not isinstance(c,dict): continue
        if c.get('type')=='text': t.append(c.get('text',''))
        elif c.get('type')=='tool_result': tr=True
        elif c.get('type')=='image': t.append('[BILD]')
    return '\n'.join(t),tr
stats=[]
qlog=open(OUT+'queued.txt','w',encoding='utf-8')
def comp(tl):
    tl=[t.split(':')[0] if t.startswith(('Bash','PowerShell')) else t for t in tl]
    out=[]
    for t in tl:
        if out and out[-1][0]==t: out[-1][1]+=1
        else: out.append([t,1])
    return ' | '.join(a if b==1 else f'{a}x{b}' for a,b in out)[:700]

for job,d in JOBS.items():
    for f in sorted(glob.glob(BASE+d+'/*.jsonl'),key=os.path.getmtime):
        sid=os.path.basename(f)[:8]
        out=open(OUT+f'c_{job}_{sid}.txt','w',encoding='utf-8')
        last_a='';tools=[];n=0;nq=0;first=None;last=None;errs=0;toolcount=collections.Counter();nturn=0
        events=[]
        with open(f,encoding='utf-8',errors='replace') as fh:
            for line in fh:
                try: o=json.loads(line)
                except: continue
                if o.get('isSidechain'): continue
                ty=o.get('type'); ts=o.get('timestamp','')
                if ty=='assistant':
                    for c in o.get('message',{}).get('content',[]) or []:
                        if c.get('type')=='text' and c.get('text','').strip(): last_a=c['text']
                        elif c.get('type')=='tool_use':
                            nm=c.get('name','');inp=c.get('input',{}) or {}
                            if nm=='Skill': nm='Skill:'+str(inp.get('skill'))
                            elif nm in('Bash','PowerShell'): nm=nm+':'+str(inp.get('command',''))[:60].replace('\n',' ')
                            elif nm in('Agent','Task'): nm=nm+':'+str(inp.get('description',''))[:40]
                            nm=nm.replace('mcp__','')
                            nm=re.sub(r'[0-9a-f]{8}-[0-9a-f-]{27}__','',nm)
                            tools.append(nm);toolcount[nm.split(':')[0]]+=1
                elif ty=='attachment' and isinstance(o.get('attachment'),dict) and o['attachment'].get('type')=='queued_command':
                    p=o['attachment'].get('prompt')
                    if isinstance(p,list): p=' '.join(x.get('text','') for x in p if isinstance(x,dict))
                    p=str(p)
                    if p.startswith('<task-notification>'): continue
                    n+=1; nq+=1
                    if not first:first=ts
                    last=ts
                    out.write(f'\n=== #{n}Q {ts} (mitten im Zug eingeworfen)\n')
                    out.write('  [A-vorher] '+last_a[-300:].replace('\n',' / ')+'\n')
                    out.write(f'  [Tools {len(tools)}] '+comp(tools)+'\n')
                    out.write('  [HANS-Q] '+' / '.join(x.strip() for x in p.splitlines() if x.strip())[:3000]+'\n')
                    qlog.write(f'{job} {sid} {ts} {p[:1500]!r}\n')
                    tools=[]
                elif ty=='user':
                    m=o.get('message',{})
                    t,tr=txt(m.get('content',''))
                    if tr:
                        c=m.get('content')
                        for x in c:
                            if isinstance(x,dict) and x.get('type')=='tool_result' and x.get('is_error'):
                                errs+=1; tools.append('!ERR')
                        if not t.strip(): continue
                    if o.get('isMeta'): continue
                    if not t.strip(): continue
                    if t.startswith('<local-command') or 'Caveat: The messages below' in t[:200]: continue
                    t2=re.sub(r'<system-reminder>.*?</system-reminder>','',t,flags=re.S); t2=re.sub(r'<widget_context_hint>.*?</widget_context_hint>','',t2,flags=re.S); t2=' / '.join(x.strip() for x in t2.splitlines() if x.strip())
                    if not t2: continue
                    if t2.startswith('<task-notification>'):
                        tools.append('(bg-wait)'); continue
                    n+=1
                    if not first:first=ts
                    last=ts
                    out.write(f'\n=== #{n} {ts} uuid={o.get("uuid","")[:8]}\n')
                    out.write('  [A-vorher] '+last_a[-450:].replace('\n',' / ')+'\n')
                    out.write(f'  [Tools {len(tools)}] '+comp(tools)+'\n')
                    out.write('  [HANS] '+t2[:3000]+'\n')
                    tools=[];last_a=''
        out.write(f'\n=== ENDE  tools danach {len(tools)}: '+' | '.join(tools[:60])+'\n  [A-letzte] '+last_a[-600:]+'\n')
        out.close()
        stats.append((job,sid,first,last,n,nq,errs,sum(toolcount.values()),toolcount.most_common(12)))
for s in stats: print(s)
