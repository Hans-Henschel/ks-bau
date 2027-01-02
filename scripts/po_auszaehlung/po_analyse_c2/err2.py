import json,glob,os,re,collections,sys,io
sys.stdout=io.TextIOWrapper(sys.stdout.buffer,encoding="utf-8",errors="replace")
from pathlib import Path
BASE=(Path.home() / '.claude/projects').as_posix() + '/'  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
cats=[
("Nutzer-Abbruch",r"doesn't want to proceed|Request interrupted|user rejected"),
("Auto-Mode/Berechtigung verweigert",r"classifier|Permission|permission|denied by|not allowed|requires approval|blocked"),
("Warten: sleep blockiert",r"sleep"),
("Notion-Abfrage falsch gebaut (no such column / data source not found)",r"notion-query.*(validation_error|not found)"),
("Notion Verbindung/Zugang",r"notion.*(Connection closed|credential|Unauthorized|timed out|fetch failed)"),
("Notion sonst (Validierung update/create/upload)",r"TOOL=mcp:notion"),
("Magnific Kosten-Simulation: Parameter fehlen/falsch",r"TOOL=mcp:simulate_cost"),
("Magnific Lauf/Upload/Abruf",r"TOOL=mcp:(video|images|creations|audio|account)"),
("ElevenLabs",r"TOOL=mcp:creative"),
("fal",r"TOOL=mcp__fal"),
("Browser",r"TOOL=mcp__Claude_Browser"),
("ffmpeg/Bild-Absturz (Segfault/Fontconfig, Exit 139)",r"Exit code 139|Segmentation"),
("Bash/Python-Skriptfehler (Syntax, Traceback, Datei fehlt)",r"TOOL=(Bash|PowerShell)"),
("Datei lesen (zu gross / nicht da)",r"TOOL=Read"),
("Agent",r"TOOL=(Agent|SendMessage)"),
("ToolSearch/sonst",r"."),
]
tot=collections.Counter(); ex=collections.defaultdict(list); per={}
for f in sorted(glob.glob(BASE+"G--Google-Drive-02-Jobs-RSYM-*/*.jsonl"),key=os.path.getmtime):
    sid=("IU3_" if "IU3" in f else "DHL_")+os.path.basename(f)[:8]
    id2={}; seen=set(); c=collections.Counter()
    for line in open(f,encoding="utf-8",errors="replace"):
        try:o=json.loads(line)
        except: continue
        if o.get("isSidechain"): continue
        m=o.get("message",{}); cont=m.get("content") if isinstance(m,dict) else None
        if not isinstance(cont,list): continue
        for x in cont:
            if not isinstance(x,dict): continue
            if x.get("type")=="tool_use":
                nm=re.sub(r"mcp__[0-9a-f-]{36}__","mcp:",x.get("name",""))
                id2[x["id"]]=(nm,json.dumps(x.get("input"),ensure_ascii=False)[:160])
            elif x.get("type")=="tool_result" and x.get("is_error"):
                i=x.get("tool_use_id")
                if i in seen: continue
                seen.add(i)
                r=x.get("content")
                if isinstance(r,list): r=" ".join(y.get("text","") for y in r if isinstance(y,dict))
                nm,inp=id2.get(i,("?",""))
                s=f"TOOL={nm} "+str(r).replace("\n"," ")[:400]
                for name,rx in cats:
                    if re.search(rx,s): c[name]+=1; ex[name].append(f"{sid} {o.get('timestamp','')[5:16]} {s[:230]} || IN {inp[:110]}"); break
    per[sid]=c; tot+=c
    print(sid,sum(c.values()))
print("TOTAL",sum(tot.values()))
for k,v in tot.most_common(): print(f"  {v:3d} {k}")
for k,v in ex.items():
    print("\n##",k,len(v))
    step=max(1,len(v)//6)
    for e in v[::step][:7]: print("   ",e)
