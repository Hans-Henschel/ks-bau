import json,glob,os,re,sys,io
sys.stdout=io.TextIOWrapper(sys.stdout.buffer,encoding="utf-8",errors="replace")
from pathlib import Path
BASE=(Path.home() / '.claude/projects').as_posix() + '/'  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
rx=re.compile(sys.argv[1],re.I|re.S); w=int(sys.argv[2]) if len(sys.argv)>2 else 220; who=sys.argv[3] if len(sys.argv)>3 else "assistant"; lim=int(sys.argv[4]) if len(sys.argv)>4 else 40
n=0
for f in sorted(glob.glob(BASE+"G--Google-Drive-02-Jobs-RSYM-*/*.jsonl"),key=os.path.getmtime):
    sid=os.path.basename(f)[:8]; seen=set()
    for ln,line in enumerate(open(f,encoding="utf-8",errors="replace")):
        try:o=json.loads(line)
        except: continue
        if o.get("isSidechain") or o.get("type")!=who: continue
        c=o.get("message",{}).get("content")
        txts=[c] if isinstance(c,str) else [x.get("text","") for x in c or [] if isinstance(x,dict) and x.get("type")=="text"]
        for t in txts:
            for m in rx.finditer(t):
                k=(o.get("timestamp"),m.start())
                if k in seen: continue
                seen.add(k); n+=1
                if n<=lim: print(sid,ln,o.get("timestamp","")[5:16],"|",re.sub(r"\s+"," ",t[max(0,m.start()-w):m.end()+w]))
                break
print("TREFFER",n)
