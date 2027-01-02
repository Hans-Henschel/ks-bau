import json,glob,os,re,collections,sys,io
sys.stdout=io.TextIOWrapper(sys.stdout.buffer,encoding="utf-8",errors="replace")
from pathlib import Path
BASE=(Path.home() / '.claude/projects').as_posix() + '/'  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
P={"VideoErfahrung angeboten":r"Video-Erfahrung",
"Loeschen-Freigabe angeboten":r"(l[öo]schen|gelöscht).{0,80}(Freigabe|Okay|Go|entscheidest)|(Freigabe|Okay|entscheidest).{0,80}l[öo]sch",
"480p-Regel":r"480p-Regel",
"eigenes Go":r"eigenes Go|eigener Lauf|dein Go|deinem Go",
"Einzelshot/Startbild-Vorschlag":r"(separat|einzeln|Einzelshot|nur Shot \d).{0,60}(Startbild|Lauf)|Startbild.{0,40}(separat|einzeln)",
"Upscale/hochrechnen vorgeschlagen":r"hochrechnen|Hochzug|Upscale|hochskalier",
"job-abschluss angeboten":r"job-abschluss",
"Wie weiter/Optionen-Block":r"\*\*(Wie weiter\??|Optionen:?)\*\*|^Optionen",
"Regel erst Prompt-Seite":r"erst Prompt-Seite|Prompt-Seite zuerst|lege ich vorher an",
}
for f in sorted(glob.glob(BASE+"G--Google-Drive-02-Jobs-RSYM-*/*.jsonl"),key=os.path.getmtime):
    sid=("IU3_" if "IU3" in f else "DHL_")+os.path.basename(f)[:8]
    seen=set(); c=collections.Counter(); n=0; ve=[]
    for line in open(f,encoding="utf-8",errors="replace"):
        try:o=json.loads(line)
        except: continue
        if o.get("isSidechain") or o.get("type")!="assistant": continue
        for x in o.get("message",{}).get("content",[]) or []:
            if isinstance(x,dict) and x.get("type")=="text":
                k=(o.get("timestamp"),x["text"][:40])
                if k in seen: continue
                seen.add(k); n+=1
                for name,rx in P.items():
                    if re.search(rx,x["text"],re.M|re.S): c[name]+=1
            if isinstance(x,dict) and x.get("type")=="tool_use":
                s=json.dumps(x.get("input"),ensure_ascii=False)
                if x.get("id") in seen: continue
                seen.add(x.get("id"))
                if re.search(r"Video-Erfahrung|Erfahrungen",s) and "notion-create-pages" in x.get("name",""): c["_SCHREIBT Erfahrungs-DB(create-pages)"]+=1; ve.append(o.get("timestamp","")[5:16])
                if x.get("name")=="Write" and "memory" in s[:300]: c["_Memory-Datei geschrieben"]+=1
    print(sid,n,dict(c),ve)
