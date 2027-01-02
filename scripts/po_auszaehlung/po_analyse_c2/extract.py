import json, os, glob, re
from pathlib import Path
BASE = (Path.home() / '.claude/projects').as_posix() + '/'  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
JOBS = {"DHL":"G--Google-Drive-02-Jobs-RSYM-DHL","IU3":"G--Google-Drive-02-Jobs-RSYM-IU3"}
OUT = os.path.dirname(os.path.abspath(__file__))
def text_of(content):
    if isinstance(content,str): return content
    parts=[]
    for c in content or []:
        if isinstance(c,dict) and c.get("type")=="text": parts.append(c.get("text",""))
    return "\n".join(parts)
def is_tool_result(content):
    return isinstance(content,list) and any(isinstance(c,dict) and c.get("type")=="tool_result" for c in content)
def tooldesc(c):
    n=c.get("name",""); i=c.get("input",{}) or {}
    if n=="Skill": return "Skill:"+str(i.get("skill"))
    if n in("Bash","PowerShell"): return n+":"+str(i.get("command",""))[:90].replace("\n"," ")
    if n in("Read","Write","Edit","Glob","Grep"): return n+":"+str(i.get("file_path") or i.get("pattern") or i.get("path"))[-80:]
    if n=="ToolSearch": return "ToolSearch:"+str(i.get("query"))[:60]
    if n=="Agent" or n=="Task": return n+":"+str(i.get("description"))
    return re.sub(r"mcp__[0-9a-f-]{36}__","mcp:",n)
stats={}
for job,d in JOBS.items():
    for f in sorted(glob.glob(BASE+d+"/*.jsonl"), key=os.path.getmtime):
        sid=os.path.basename(f)[:8]
        out=open(f"{OUT}/{job}_{sid}.txt","w",encoding="utf-8")
        last_asst=""; tools=[]; errs=0; n=0; first=None; last=None; idx=0
        toolcount={}; errlist=[]
        id2tool={}
        with open(f,encoding="utf-8",errors="replace") as fh:
            for ln,line in enumerate(fh):
                try: o=json.loads(line)
                except Exception: continue
                if o.get("isSidechain"): continue
                t=o.get("type"); ts=o.get("timestamp","")
                if t=="assistant":
                    for c in o.get("message",{}).get("content",[]) or []:
                        if not isinstance(c,dict): continue
                        if c.get("type")=="text" and c.get("text","").strip(): last_asst=c["text"]
                        elif c.get("type")=="tool_use":
                            td=tooldesc(c); tools.append(td); id2tool[c.get("id")]=td
                            k=td.split(":")[0] if not td.startswith(("mcp:","Skill")) else td
                            toolcount[k]=toolcount.get(k,0)+1
                elif t=="user":
                    content=o.get("message",{}).get("content")
                    if is_tool_result(content):
                        for c in content:
                            if isinstance(c,dict) and c.get("type")=="tool_result" and c.get("is_error"):
                                errs+=1
                                et=c.get("content"); et=text_of(et) if not isinstance(et,str) else et
                                errlist.append((ts,id2tool.get(c.get("tool_use_id"),"?"),(et or "")[:200].replace("\n"," ")))
                        continue
                    if o.get("isMeta"): continue
                    txt=text_of(content).strip()
                    if not txt: continue
                    if txt.startswith("<local-command") or txt.startswith("<command-name>/clear"): continue
                    if txt.startswith("<task-notification") or txt.startswith("<system-reminder>") and "</system-reminder>" in txt[-30:]: 
                        continue
                    if "This session is being continued from a previous conversation" in txt[:200]:
                        out.write(f"\n##### [{ts}] <<COMPACT-FORTSETZUNG>>\n"); last_asst=""; tools=[]; continue
                    idx+=1; n+=1
                    first=first or ts; last=ts
                    out.write(f"\n##### U{idx} [{ts}] L{ln}  (tools davor: {len(tools)}, fehler bisher: {errs})\n")
                    out.write("  ASST_VORHER: "+last_asst[-600:].replace("\n"," ⏎ ")+"\n")
                    # compress tools
                    comp=[]; 
                    for td in tools:
                        if comp and comp[-1][0]==td: comp[-1][1]+=1
                        else: comp.append([td,1])
                    out.write("  TOOLS: "+" | ".join((a if b==1 else f"{a} x{b}") for a,b in comp)[:1500]+"\n")
                    out.write("  HANS: "+txt[:1800]+"\n")
                    tools=[]
        out.write(f"\n##### ENDE  tools danach: {len(tools)}\n  ASST_LETZT: {last_asst[-600:]}\n")
        out.close()
        with open(f"{OUT}/{job}_{sid}_errors.txt","w",encoding="utf-8") as eh:
            for e in errlist: eh.write(f"{e[0]} | {e[1]} | {e[2]}\n")
        stats[f"{job}_{sid}"]=dict(n=n,first=first,last=last,errs=errs,tools=dict(sorted(toolcount.items(),key=lambda x:-x[1])[:25]))
json.dump(stats,open(f"{OUT}/stats.json","w",encoding="utf-8"),indent=1,ensure_ascii=False)
for k,v in stats.items(): print(k,v["n"],v["first"],v["last"],"errs",v["errs"], sum(v["tools"].values()))
