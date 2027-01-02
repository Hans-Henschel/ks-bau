import json,sys,glob
from pathlib import Path
BASE=(Path.home() / '.claude/projects').as_posix() + '/'  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
def find(sid):
    return glob.glob(BASE+"G--Google-Drive-02-Jobs-RSYM-*/"+sid+"*.jsonl")[0]
sid=sys.argv[1]; a=int(sys.argv[2]); b=int(sys.argv[3]); maxc=int(sys.argv[4]) if len(sys.argv)>4 else 1500
with open(find(sid),encoding="utf-8",errors="replace") as fh:
    for ln,line in enumerate(fh):
        if ln<a: continue
        if ln>b: break
        try:o=json.loads(line)
        except: continue
        if o.get("isSidechain"): continue
        t=o.get("type"); ts=o.get("timestamp","")[5:19]
        if t not in("assistant","user"): continue
        c=o.get("message",{}).get("content")
        if isinstance(c,str): print(f"[{ln} {ts} {t}] {c[:maxc]}"); continue
        for x in c or []:
            if not isinstance(x,dict): continue
            if x.get("type")=="text": print(f"[{ln} {ts} {t} TEXT] {x['text'][:maxc]}")
            elif x.get("type")=="tool_use":
                print(f"[{ln} {ts} TOOL] {x.get('name','')[-40:]} {json.dumps(x.get('input'),ensure_ascii=False)[:350]}")
            elif x.get("type")=="tool_result":
                r=x.get("content"); 
                if isinstance(r,list): r=" ".join(y.get("text","") for y in r if isinstance(y,dict))
                print(f"[{ln} {ts} RESULT{' ERR' if x.get('is_error') else ''}] {str(r)[:300]}")
