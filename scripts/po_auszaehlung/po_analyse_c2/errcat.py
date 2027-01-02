import glob,re,collections
cats=[("Notion query validation_error (Abfrage falsch gebaut)",r"notion-query.*validation_error"),
("Notion Verbindung/Credential",r"notion.*(Connection closed|credential|not connected|Server not|unavailable)|Connection closed"),
("Notion sonst",r"notion"),
("Magnific simulate_cost Parameter",r"simulate_cost"),
("Magnific Creation not found/Upload-ID",r"Creation not found|identifier"),
("Magnific sonst (generate/wait/get)",r"mcp:(video|images|creations|audio|account)"),
("ElevenLabs creative_*",r"mcp:creative"),
("fal",r"fal-ai"),
("Nutzer-Abbruch/abgelehnt",r"doesn't want to proceed|rejected|interrupted"),
("Auto-Mode-Klassifizierer / Berechtigung",r"classifier|permission|Permission|denied|not allowed|blocked"),
("Datei zu gross/Token-Limit beim Lesen",r"exceeds maximum|too large|token"),
("Sleep/Warten blockiert",r"sleep|Sleep"),
("Bash Exit-Code (Skript/ffmpeg/Python-Fehler)",r"Exit code"),
("Browser",r"Browser"),
("Agent",r"^Agent"),
]
tot=collections.Counter(); ex={}
for f in sorted(glob.glob("*_errors.txt")):
    c=collections.Counter(); seen=set()
    for l in open(f,encoding="utf-8"):
        l=re.sub(r"mcp__[0-9a-f-]{36}__","mcp:",l)
        if l in seen: continue
        seen.add(l)
        body=l[27:]
        for name,rx in cats:
            if re.search(rx,body): c[name]+=1; ex.setdefault(name,[]).append(f[:12]+" "+l[5:19]+" "+body[:260].strip()); break
        else: c["sonst"]+=1; ex.setdefault("sonst",[]).append(f[:12]+" "+l[5:19]+" "+body[:260].strip())
    print(f[:12],sum(c.values()),dict(c)); tot+=c
print("TOTAL",sum(tot.values()),tot.most_common())
for k,v in ex.items():
    print("\n##",k,len(v))
    for e in v[:7]: print("   ",e)
