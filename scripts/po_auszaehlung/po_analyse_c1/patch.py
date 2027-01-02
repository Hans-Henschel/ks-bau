s=open('ex.py',encoding='utf-8').read()
old="t2=re.sub(r'<system-reminder>.*?</system-reminder>','',t,flags=re.S).strip()"
new="t2=re.sub(r'<system-reminder>.*?</system-reminder>','',t,flags=re.S); t2=re.sub(r'<widget_context_hint>.*?</widget_context_hint>','',t2,flags=re.S); t2=' / '.join(x.strip() for x in t2.splitlines() if x.strip())"
assert old in s
s=s.replace(old,new)
s=s.replace("' | '.join(tools[:60])+(' ...' if len(tools)>60 else '')","comp(tools)")
s=s.replace("last_a[-600:].replace","last_a[-450:].replace")
s=s.replace("stats=[]","""stats=[]
def comp(tl):
    tl=[t.split(':')[0] if t.startswith(('Bash','PowerShell')) else t for t in tl]
    out=[]
    for t in tl:
        if out and out[-1][0]==t: out[-1][1]+=1
        else: out.append([t,1])
    return ' | '.join(a if b==1 else f'{a}x{b}' for a,b in out)[:700]
""",1)
s=s.replace("OUT+f'{job}_{sid}.txt'","OUT+f'c_{job}_{sid}.txt'")
open('ex2.py','w',encoding='utf-8').write(s)
