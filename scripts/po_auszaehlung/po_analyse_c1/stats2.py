import json,os,glob,re,collections
from pathlib import Path
BASE=(Path.home() / '.claude/projects').as_posix() + '/'  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
JOBS={'BKW':'G--Google-Drive-02-Jobs-AI-BKW','BMUKN':'G--Google-Drive-02-Jobs-AI-BMUKN','Test':'G--Google-Drive-02-Jobs-AI-Test'}
OUT=(Path.home() / 'AppData/Local/Temp/po_analyse_c1').as_posix() + '/'  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
GO=re.compile(r'^\s*(go|ja|passt|ok|[1-4a-dq]|[1-4]\s*[-+]\s*(go|[1-4])|go [a-c]|update|erneut versuchen|einpflegen|b)\s*\.?\s*$',re.I)
KORR=re.compile(r'(nicht|falsch|fail|schei|mist|immer noch|weiterhin|wieder |zu gro|zu klein|zu hell|zu glatt|zu grob|fehlt|warum|wo ist|wo sind|wo leg|wo finde|kein |keine |statt|darf|stimmt|komisch|bescheuert|nerv|sack|alter |kapierst|plastik|r.ckschritt|besser, aber|noch zu|muss)',re.I)
PROC=re.compile(r'(warum|wo ist|wo sind|wo leg|wo finde|plugin|notion|ordner|ornder|link|nerv|sack|alter |kapierst|kritisch|regel|hook|speicher|pop ?up|erlaubnis|nennen|wissen|version|schau dir|analysier|compact|dbb|kalter|session|handoff|aufl.sung|immer |ab jetzt|nur noch|merk)',re.I)
def txt(content):
    if isinstance(content,str): return content,False
    t=[];tr=False
    for c in content:
        if not isinstance(c,dict): continue
        if c.get('type')=='text': t.append(c.get('text',''))
        elif c.get('type')=='tool_result': tr=True
    return '\n'.join(t),tr
def clean(t):
    t=re.sub(r'<system-reminder>.*?</system-reminder>','',t,flags=re.S)
    t=re.sub(r'<widget_context_hint>.*?</widget_context_hint>','',t,flags=re.S)
    return ' / '.join(x.strip() for x in t.splitlines() if x.strip())
errs=collections.Counter(); errex=collections.defaultdict(list)
proc=open(OUT+'proc_candidates.txt','w',encoding='utf-8')
allm=open(OUT+'all_hans.txt','w',encoding='utf-8')
tot=collections.defaultdict(lambda: collections.Counter())
for job,d in JOBS.items():
    for f in sorted(glob.glob(BASE+d+'/*.jsonl'),key=os.path.getmtime):
        sid=os.path.basename(f)[:8]
        c=collections.Counter(); id2name={}; first=last=None; turns_tools=0
        skills=collections.Counter(); toolc=collections.Counter()
        for line in open(f,encoding='utf-8',errors='replace'):
            try:o=json.loads(line)
            except: continue
            if o.get('isSidechain'): continue
            ty=o.get('type'); ts=o.get('timestamp','')
            msg=None
            if ty=='assistant':
                for x in o.get('message',{}).get('content',[]) or []:
                    if x.get('type')=='tool_use':
                        nm=x.get('name','');nm=re.sub(r'mcp__([0-9a-f-]{36}__)?','',nm)
                        inp=x.get('input') or {}
                        if nm=='Skill': skills[str(inp.get('skill')).split(':')[-1]]+=1
                        id2name[x.get('id')]=nm; toolc[nm]+=1
                        if nm=='ToolSearch': c['toolsearch']+=1
                        if nm=='AskUserQuestion': c['askuser']+=1
            elif ty=='attachment' and isinstance(o.get('attachment'),dict) and o['attachment'].get('type')=='queued_command':
                p=o['attachment'].get('prompt')
                if isinstance(p,list): p=' '.join(x.get('text','') for x in p if isinstance(x,dict))
                msg=clean(str(p))
                if msg.startswith('<task-notification>'): msg=None
            elif ty=='user':
                m=o.get('message',{}); t,tr=txt(m.get('content',''))
                if tr:
                    for x in m.get('content'):
                        if isinstance(x,dict) and x.get('type')=='tool_result' and x.get('is_error'):
                            nm=id2name.get(x.get('tool_use_id'),'?')
                            cc=x.get('content');
                            if isinstance(cc,list): cc=' '.join(y.get('text','') for y in cc if isinstance(y,dict))
                            cc=str(cc)[:160].replace('\n',' ')
                            errs[(job,nm)]+=1
                            if len(errex[(job,nm)])<4: errex[(job,nm)].append(sid+' '+ts[:16]+' '+cc)
                    if not t.strip(): continue
                if o.get('isMeta'): continue
                t=clean(t)
                if not t or t.startswith('<local-command') or t.startswith('Caveat:'): continue
                if t.startswith('<task-notification>'): c['bgwait']+=1; continue
                if t.startswith('[Request interrupted'): c['interrupt']+=1; continue
                if t.startswith('This session is being continued'): c['compact']+=1; continue
                if '<command-name>' in t:
                    c['slash']+=1; continue
                msg=t
            if msg:
                if not first:first=ts
                last=ts
                c['hans']+=1
                kind='neu'
                if GO.match(msg): kind='go'; c['go']+=1
                elif KORR.search(msg): kind='korr?'; c['korr_heur']+=1
                allm.write(f'{job}\t{sid}\t{ts[:19]}\t{kind}\t{msg[:400]}\n')
                if kind!='go' and PROC.search(msg): proc.write(f'{job} {sid} {ts[:19]} | {msg[:330]}\n')
        print(job,sid,(first or '')[:16],(last or '')[:16],dict(c),'skills',dict(skills))
        for k,v in c.items(): tot[job][k]+=v
        tot[job]['sessions']+=1
        for k in ('images_generate','video_generate','image_to_video','fal-ai__run_model','creations_wait','notion-update-page','notion-create-pages','notion-fetch','notion-query-data-sources','SendUserFile','Read','Bash'):
            tot[job]['T_'+k]+=toolc[k]
print()
for j,v in tot.items(): print(j,dict(v))
print()
for (job,nm),v in sorted(errs.items(),key=lambda x:-x[1]):
    print(v,job,nm)
    for e in errex[(job,nm)]: print('    ',e)
