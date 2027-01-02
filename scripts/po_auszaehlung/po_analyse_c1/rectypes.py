import json,collections
from pathlib import Path
f=(Path.home() / '.claude/projects/G--Google-Drive-02-Jobs-AI-BKW/cea6e336-89a7-43c6-b63b-eb69cee2a4ee.jsonl').as_posix()  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
c=collections.Counter()
for line in open(f,encoding='utf-8',errors='replace'):
    try:o=json.loads(line)
    except: continue
    k=(o.get('type'),o.get('subtype'),(o.get('attachment') or {}).get('type') if isinstance(o.get('attachment'),dict) else None, o.get('operation'))
    c[k]+=1
    if o.get('type')=='queue-operation' and o.get('operation')=='enqueue':
        print('Q',o.get('timestamp'),str(o.get('content'))[:300].replace('\n',' / '))
    if isinstance(o.get('attachment'),dict) and o['attachment'].get('type') in('queued_command',):
        print('A',o.get('timestamp'),str(o['attachment'].get('prompt'))[:300].replace('\n',' / '))
for k,v in c.most_common(): print(v,k)
