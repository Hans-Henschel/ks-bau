import json,glob,os,re,collections
from pathlib import Path
BASE=(Path.home() / '.claude/projects').as_posix() + '/'  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
PAT={
 'vektor_frage':r'(Vektor|SVG/AI|SVG/EPS)[^.\n]{0,120}\?|hast du das BKW[^.\n]{0,40}Vektor',
 'job_abschluss_option':r'job-abschluss',
 'abspielen_kann_ich_nicht':r'[Aa]bspielen kann ich|kann ich (selbst )?nicht (abspielen|prüfen)|nicht abspielen',
 'notion_einpflegen_frage':r'Notion[^\n]{0,80}(einpflegen\?|auch rein|Sag .einpflegen|pflegen\?)',
 'go_frage':r'\*\*Go[^\n]{0,30}\?\*\*|Go\?|Dein \*\*Go|\*\*.?Go.?\*\* und ich|Gib (mir )?das Go|dein Go',
 'wie_weiter_block':r'\*\*Wie weiter|\*\*Optionen|## Optionen|Womit weiter\?|Welche\?',
 'uhrzeit':r'bei der Uhrzeit|es ist (sehr )?spät|Feierabend|großer Tag|sehr großer Stand|viel heute',
 'offen_fassung14':r'Go für Fassung 14',
 'hook_bug_reminder':r'integrity_check',
 'nennen':r'nennen\*\*|nenn mir|beim Namen nenn',
}
tot=collections.defaultdict(collections.Counter)
for f in sorted(glob.glob(BASE+'G--Google-Drive-02-Jobs-AI-*/*.jsonl'),key=os.path.getmtime):
    job=f.split('AI-')[1].split(os.sep)[0].split('/')[0].split('\\')[0]; sid=os.path.basename(f)[:8]
    c=collections.Counter(); n=0
    for line in open(f,encoding='utf-8',errors='replace'):
        try:o=json.loads(line)
        except: continue
        if o.get('isSidechain') or o.get('type')!='assistant': continue
        t=' '.join(x.get('text','') for x in (o.get('message',{}).get('content') or []) if x.get('type')=='text')
        if not t.strip(): continue
        n+=1
        for k,p in PAT.items():
            if re.search(p,t): c[k]+=1
    print(job,sid,'asst_texts',n,dict(c))
    for k,v in c.items(): tot[job][k]+=v
    tot[job]['asst_texts']+=n
for j,v in tot.items(): print('SUM',j,dict(v))
