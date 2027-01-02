import json,glob,os,re,collections
from pathlib import Path
BASE=(Path.home() / '.claude/projects').as_posix() + '/'  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
JOBS={"DHL":"G--Google-Drive-02-Jobs-RSYM-DHL","IU3":"G--Google-Drive-02-Jobs-RSYM-IU3"}
def text_of(c):
    if isinstance(c,str): return c
    return "\n".join(x.get("text","") for x in c or [] if isinstance(x,dict) and x.get("type")=="text")
tot=collections.Counter()
for job,d in JOBS.items():
    for f in sorted(glob.glob(BASE+d+"/*.jsonl"), key=os.path.getmtime):
        sid=os.path.basename(f)[:8]
        seen=set(); seen_tool=set()
        n=0; go=0; intr=0; cmd=0; compactq=0
        tools=collections.Counter(); skills=collections.Counter(); errs=0
        first=None; last=None; asst_chars=0; asst_msgs=0
        days=set()
        for line in open(f,encoding="utf-8",errors="replace"):
            try:o=json.loads(line)
            except: continue
            if o.get("isSidechain"): continue
            t=o.get("type"); ts=o.get("timestamp","")
            if t=="assistant":
                for c in o.get("message",{}).get("content",[]) or []:
                    if not isinstance(c,dict): continue
                    if c.get("type")=="tool_use":
                        if c.get("id") in seen_tool: continue
                        seen_tool.add(c.get("id"))
                        nm=re.sub(r"mcp__[0-9a-f-]{36}__","mcp:",c.get("name",""))
                        tools[nm]+=1
                        if nm=="Skill": skills[c.get("input",{}).get("skill")]+=1
                        if nm=="Bash":
                            cmdtxt=c.get("input",{}).get("command","")
                            if "example.com" in cmdtxt and "sleep" in cmdtxt: tools["_WARTE-HACK(curl example.com+sleep)"]+=1
                            if "api.notion.com" in cmdtxt: tools["_curl notion upload"]+=1
                            if "plugins/cache/hans-lokal/produktions-ordnung" in cmdtxt: tools["_Bash liest Plugin-references"]+=1
                    elif c.get("type")=="text":
                        key=("a",ts,c.get("text","")[:50])
                        if key in seen: continue
                        seen.add(key); asst_chars+=len(c.get("text","")); asst_msgs+=1
            elif t=="user":
                c=o.get("message",{}).get("content")
                if isinstance(c,list) and any(isinstance(x,dict) and x.get("type")=="tool_result" for x in c):
                    for x in c:
                        if isinstance(x,dict) and x.get("is_error") and x.get("tool_use_id") not in seen:
                            seen.add(x.get("tool_use_id")); errs+=1
                    continue
                if o.get("isMeta"): continue
                txt=text_of(c).strip()
                txt=re.sub(r"<widget_context_hint>.*?</widget_context_hint>","",txt,flags=re.S).strip()
                if not txt or txt.startswith("<local-command") or txt.startswith("<task-notification") or "This session is being continued" in txt[:200]: continue
                key=(ts,txt[:80])
                if key in seen: continue
                seen.add(key)
                if txt.startswith("[Request interrupted"): intr+=1; continue
                if "<command-name>" in txt: cmd+=1; continue
                n+=1; first=first or ts; last=ts; days.add(ts[:10])
                if re.fullmatch(r"(\d(\s*[\+,und ]+\s*\d)*|weiter|a|b|go.{0,25}|Go.{0,25})\.?",txt): go+=1
                if re.search(r"compac",txt,re.I) and len(txt)<60: compactq+=1
        print(f"\n{job} {sid}: msgs={n} go_only={go} interrupts={intr} slashcmds={cmd} compactfragen={compactq} errs={errs} asst_text_msgs={asst_msgs} asst_chars={asst_chars} avg={asst_chars//max(asst_msgs,1)} {first} -> {last} tage={sorted(days)}")
        print("  tools_total",sum(v for k,v in tools.items() if not k.startswith('_')), dict(tools.most_common(22)))
        print("  hacks",{k:v for k,v in tools.items() if k.startswith('_')})
        print("  skills",dict(skills))
