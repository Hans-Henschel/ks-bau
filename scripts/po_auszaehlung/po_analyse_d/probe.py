# -*- coding: utf-8 -*-
import json, glob, re, collections
from pathlib import Path
ROOT = (Path.home() / '.claude/projects').as_posix()  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
f = glob.glob(ROOT + '/G--Google-Drive-02-Jobs-RSYM-IU3/*.jsonl')[0]
tu = {}; shown = collections.Counter(); ups = {}; pre = collections.Counter(); notif_kinds = collections.Counter()
for line in open(f, encoding='utf-8', errors='replace'):
    try: o = json.loads(line)
    except Exception: continue
    t = o.get('type')
    if t == 'assistant':
        for b in o['message'].get('content') or []:
            if b.get('type') == 'tool_use': tu[b['id']] = b
    elif t == 'user':
        c = o['message'].get('content')
        if isinstance(c, list):
            for b in c:
                if b.get('type') == 'tool_result' and tu.get(b.get('tool_use_id'), {}).get('name') == 'Agent':
                    txt = b['content'] if isinstance(b['content'], str) else ' '.join(x.get('text', '') for x in b['content'] if isinstance(x, dict))
                    k = 'short' if len(txt) < 500 else 'long'
                    if shown[k] < 2:
                        shown[k] += 1; print('AGENT RESULT', k, len(txt), '::', txt[:1100].replace('\n', ' | ')); print()
        elif isinstance(c, str):
            if c.startswith('<task-notification>'):
                kind = 'agent' if re.search(r'<task-id>a[0-9a-f]{16}</task-id>', c) else 'other'
                notif_kinds[kind] += 1
                if shown['n' + kind] < 2: shown['n' + kind] += 1; print('NOTIF', kind, len(c), '::', c[:900].replace('\n', ' | ')); print()
            if 'agent-message from=' in c[:200] and shown['peer'] < 1:
                shown['peer'] += 1; print('PEER', len(c), '::', c[:1500].replace('\n', ' | ')); print()
    elif t == 'attachment':
        a = o['attachment']
        if a.get('type') == 'hook_additional_context':
            txt = json.dumps(a.get('content'), ensure_ascii=False)
            if a.get('hookEvent') == 'UserPromptSubmit': ups[txt] = ups.get(txt, 0) + 1
            else: pre[(a.get('hookName', '')[-40:], re.sub(r'\d+', '#', txt)[:200])] += 1
print('notif kinds', notif_kinds)
for k, v in ups.items(): print('UPS n=', v, 'len=', len(k), 'items=', len(json.loads(k)), '\n', k[:3200]); print()
print('PreToolUse additional context variants:')
for k, v in pre.most_common(12): print(v, k)
