import json,sys,glob,re
from pathlib import Path
BASE=(Path.home() / '.claude/projects').as_posix() + '/'  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
# usage: ctx.py SID FROM_TS TO_TS [cap]
sid,a,b=sys.argv[1],sys.argv[2],sys.argv[3]
cap=int(sys.argv[4]) if len(sys.argv)>4 else 1200
f=glob.glob(BASE+'G--Google-Drive-02-Jobs-AI-*/'+sid+'*.jsonl')[0]
for line in open(f,encoding='utf-8',errors='replace'):
    try:o=json.loads(line)
    except: continue
    ts=o.get('timestamp','')
    if not (a<=ts[:len(a)] and ts[:len(b)]<=b): continue
    if o.get('isSidechain'): continue
    ty=o.get('type')
    if ty=='assistant':
        for x in o.get('message',{}).get('content',[]) or []:
            if x.get('type')=='text' and x.get('text','').strip():
                print('A',ts[11:19],x['text'][:cap].replace('\n',' / '))
            elif x.get('type')=='tool_use':
                inp=json.dumps(x.get('input'),ensure_ascii=False)[:160]
                print('  T',ts[11:19],re.sub(r'mcp__([0-9a-f-]{36}__)?','',x.get('name','')),inp)
    elif ty=='user':
        c=o.get('message',{}).get('content','')
        if isinstance(c,str):
            if not o.get('isMeta'): print('H',ts[11:19],c[:600].replace('\n',' / '))
        else:
            for x in c:
                if x.get('type')=='text' and not o.get('isMeta'): print('H',ts[11:19],re.sub(r'<widget_context_hint>.*?</widget_context_hint>','',x.get('text',''),flags=re.S)[:600].replace('\n',' / '))
                elif x.get('type')=='tool_result' and x.get('is_error'):
                    cc=x.get('content')
                    if isinstance(cc,list): cc=' '.join(y.get('text','') for y in cc if isinstance(y,dict))
                    print('  !ERR',str(cc)[:200].replace('\n',' '))
    elif ty=='attachment' and isinstance(o.get('attachment'),dict) and o['attachment'].get('type')=='queued_command':
        print('HQ',ts[11:19],str(o['attachment'].get('prompt'))[:400].replace('\n',' / '))
