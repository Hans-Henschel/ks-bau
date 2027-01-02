import re,glob
for f in glob.glob("*_????????.txt"):
    s=open(f,encoding="utf-8").read()
    out=[]
    for line in s.split("\n"):
        if line.startswith("  ASST_VORHER: "): line="  A: "+line[15:][-280:]
        elif line.startswith("  TOOLS: "): line="  T: "+line[9:][:260]
        elif line.startswith("  HANS: "): line="  H: "+line[8:][:900]
        elif line.startswith("#####"): line=re.sub(r"\.\d+Z","",line.replace("##### ","# ").replace("2026-",""))
        else: line=line[:900]
        if line.strip(): out.append(line)
    open("slim_"+f,"w",encoding="utf-8").write("\n".join(out))
