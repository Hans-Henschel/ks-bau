s=open('ex2.py',encoding='utf-8').read()
NL=chr(92)+'n'
old="                elif ty=='user':\n"
new='''                elif ty=='attachment' and isinstance(o.get('attachment'),dict) and o['attachment'].get('type')=='queued_command':
                    p=o['attachment'].get('prompt')
                    if isinstance(p,list): p=' '.join(x.get('text','') for x in p if isinstance(x,dict))
                    p=str(p)
                    if p.startswith('<task-notification>'): continue
                    n+=1; nq+=1
                    if not first:first=ts
                    last=ts
                    out.write(f'@@=== #{n}Q {ts} (mitten im Zug eingeworfen)@@')
                    out.write('  [A-vorher] '+last_a[-300:].replace('@@',' / ')+'@@')
                    out.write(f'  [Tools {len(tools)}] '+comp(tools)+'@@')
                    out.write('  [HANS-Q] '+' / '.join(x.strip() for x in p.splitlines() if x.strip())[:3000]+'@@')
                    qlog.write(f'{job} {sid} {ts} {p[:1500]!r}@@')
                    tools=[]
'''.replace('@@',NL)+old
assert old in s
s=s.replace(old,new,1)
s=s.replace("last_a='';tools=[];n=0;","last_a='';tools=[];n=0;nq=0;")
s=s.replace("stats=[]","stats=[]\nqlog=open(OUT+'queued.txt','w',encoding='utf-8')",1)
s=s.replace("stats.append((job,sid,first,last,n,","stats.append((job,sid,first,last,n,nq,")
open('ex3.py','w',encoding='utf-8').write(s)
