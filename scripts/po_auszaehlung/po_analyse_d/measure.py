# -*- coding: utf-8 -*-
# Lesende Messung der Kontextlast aus Claude-Code-JSONL-Protokollen (PO-Jobs). Schreibt nur result.json neben sich.
import json, glob, os, re, collections, hashlib, sys
from pathlib import Path
ROOT = (Path.home() / '.claude/projects').as_posix()  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
JOBS = ['AI-BKW', 'AI-BMUKN', 'AI-Test', 'RSYM-DHL', 'RSYM-IU3']
CPT = 3.5
D = collections.defaultdict
def norm(p): return p.replace(chr(92), '/')
def ts(o): return o.get('timestamp') or ''
def secs(a, b):
    from datetime import datetime
    try:
        f = lambda s: datetime.fromisoformat(s.replace('Z', '+00:00'))
        return (f(b) - f(a)).total_seconds()
    except Exception: return None

SERVER = {}
def toolcat(n):
    if n.startswith('mcp__'):
        p = n.split('__'); srv = SERVER.get(p[1], p[1][:8]); return f'{srv}:{p[-1]}'
    return n
def toolgroup(n):
    if n.startswith('mcp__'):
        p = n.split('__'); return 'MCP ' + SERVER.get(p[1], p[1][:8])
    if n in ('Agent', 'Task'): return 'Agent (Start-Quittung/Sync-Ruecklauf)'
    return n
COORD = {'Agent', 'Task', 'SendMessage', 'TaskStop', 'TaskOutput', 'SubagentHandback'}
LOADT = {'ToolSearch', 'Skill'}
POLL_SUFFIX = ('creations_wait', 'check_job', 'query_tasks', 'get_flow_run_status', 'creation_status', 'flows_wait', 'get_task', 'Monitor')
def toolclass(n, inp):
    if n in COORD: return 'Koordination'
    if n in LOADT: return 'Werkzeug-/Skill-Laden'
    if n.endswith(POLL_SUFFIX): return 'Warten/Polling'
    if n in ('Bash', 'PowerShell') and re.search(r'(^|[;&|\s])(sleep|Start-Sleep|timeout)\s+\d', str((inp or {}).get('command', ''))): return 'Warten/Polling'
    if n in ('AskUserQuestion', 'SendUserFile'): return 'Nutzer-Kommunikation'
    return 'Arbeit'

def blocks_size(c):
    """-> (text_chars, n_images, image_b64_chars, other_chars)"""
    if c is None: return (0, 0, 0, 0)
    if isinstance(c, str): return (len(c), 0, 0, 0)
    t = i = ib = oth = 0
    for b in c:
        if not isinstance(b, dict): oth += len(str(b)); continue
        ty = b.get('type')
        if ty == 'text': t += len(b.get('text', ''))
        elif ty == 'image':
            i += 1; ib += len((b.get('source') or {}).get('data', '') or '')
        elif ty == 'tool_result':
            a = blocks_size(b.get('content')); t += a[0]; i += a[1]; ib += a[2]; oth += a[3]
        else: oth += len(json.dumps(b, ensure_ascii=False))
    return (t, i, ib, oth)

def rendered_chars(o):
    r = o.get('rendered')
    if not r: return 0
    n = 0
    for x in r:
        c = x.get('content') if isinstance(x, dict) else x
        if isinstance(c, str): n += len(c)
        else: n += sum(blocks_size(c)[:1])
    return n

def notion_id(inp):
    s = json.dumps(inp, ensure_ascii=False)
    m = re.search(r'([0-9a-f]{32})', s.replace('-', ''))
    return m.group(1) if m else s[:80]

def pct(v, p):
    if not v: return 0
    v = sorted(v); k = (len(v) - 1) * p / 100; f = int(k); c = min(f + 1, len(v) - 1)
    return v[f] + (v[c] - v[f]) * (k - f)
def dist(v):
    v = [x for x in v if x is not None]
    if not v: return {'n': 0}
    return {'n': len(v), 'sum': round(sum(v)), 'min': round(min(v)), 'p25': round(pct(v, 25)), 'med': round(pct(v, 50)), 'p75': round(pct(v, 75)), 'p90': round(pct(v, 90)), 'max': round(max(v)), 'mean': round(sum(v) / len(v))}

SERVER.update({'1626a278-80b3-4476-b226-00ad9291993f': 'Notion', '2446189a-4e2b-4ff3-9c2a-ff50214dd726': 'Magnific(2446)', 'fal-ai': 'fal-ai',
          '7f4f8fc3-eee1-40e5-b942-65af4d5acded': 'Kling?(7f4f)', '16422677-ec2a-4929-8e9d-aaf72bf09941': 'ElevenLabs?(1642)',
          '19775fb4-944c-41e6-ac16-6949e09059c7': 'Video-Dienst(1977)', 'Claude_Browser': 'Browser', 'blender': 'Blender'})

def parse_file(path, seen, is_sub):
    """Liefert Sitzungs-Messung. seen = bereits gezaehlte uuids (Resume-Kopien)."""
    S = {'path': norm(path), 'calls': [], 'compactions': [], 'items': [], 'tooluses': {}, 'tu_order': [], 'human': 0,
         'dups': 0, 'lines': 0, 'sidechain': 0, 'first_ts': None, 'last_ts': None, 'models': collections.Counter(),
         'skills': [], 'att': D(lambda: [0, 0]), 'hooks': D(lambda: [0, 0, 0]), 'ups_ctx': [], 'reads': [], 'fetches': [],
         'peer': [], 'notif': [], 'handback': None, 'prompt_chars': None, 'cost_state': None, 'asst_chars': D(int), 'api_errors': 0,
         'intervals': [], 'title': None, 'versions': set()}
    cur = None; bucket = []; compact_pending = False; seg = 0
    callmap = {}
    with open(path, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            S['lines'] += 1
            try: o = json.loads(line)
            except Exception: continue
            t = o.get('type')
            if t == 'custom-title': S['title'] = o.get('customTitle'); continue
            if t == 'cost-state': S['cost_state'] = {k: o.get(k) for k in ('totalCostUSD', 'totalAPIDuration', 'totalToolDuration', 'totalDuration')}; continue
            u = o.get('uuid')
            if u:
                if u in seen: S['dups'] += 1; continue
                seen.add(u)
            if not is_sub and o.get('isSidechain'): S['sidechain'] += 1; continue
            if ts(o):
                S['first_ts'] = S['first_ts'] or ts(o); S['last_ts'] = ts(o)
            if o.get('version'): S['versions'].add(o['version'])
            if t == 'assistant':
                m = o.get('message', {}); mid = m.get('id'); us = m.get('usage') or {}
                if m.get('model') == '<synthetic>' or o.get('isApiErrorMessage'): continue
                if mid not in callmap:
                    ctx = (us.get('input_tokens') or 0) + (us.get('cache_read_input_tokens') or 0) + (us.get('cache_creation_input_tokens') or 0)
                    c = {'id': mid, 'ts': ts(o), 'ctx': ctx, 'in': us.get('input_tokens') or 0, 'cr': us.get('cache_read_input_tokens') or 0,
                         'cc': us.get('cache_creation_input_tokens') or 0, 'out': 0, 'tools': [], 'seg': seg, 'model': m.get('model')}
                    S['models'][m.get('model')] += 1
                    # Intervall abschliessen
                    if cur is not None and not compact_pending:
                        infl = c['ctx'] - cur['ctx'] - cur['out']
                        S['intervals'].append({'infl': infl, 'items': bucket})
                    compact_pending = False; bucket = []
                    callmap[mid] = c; S['calls'].append(c); cur = c
                c = callmap[mid]; c['out'] = max(c['out'], us.get('output_tokens') or 0)
                for b in (m.get('content') or []):
                    ty = b.get('type')
                    if ty == 'tool_use':
                        n = b['name']; inp = b.get('input') or {}
                        S['tooluses'][b['id']] = {'name': n, 'input': inp, 'ts': ts(o), 'call': mid, 'seg': seg}
                        S['tu_order'].append(b['id']); c['tools'].append((n, toolclass(n, inp)))
                        S['asst_chars']['tool_use:' + toolcat(n)] += len(json.dumps(inp, ensure_ascii=False))
                    elif ty == 'text': S['asst_chars']['text'] += len(b.get('text', ''))
                    elif ty == 'thinking': S['asst_chars']['thinking'] += len(b.get('thinking', ''))
                continue
            if t == 'system':
                st = o.get('subtype')
                if st == 'compact_boundary':
                    cm = o.get('compactMetadata') or {}
                    S['compactions'].append({'ts': ts(o), 'trigger': cm.get('trigger'), 'pre': cm.get('preTokens'), 'post': cm.get('postTokens')})
                    compact_pending = True; seg += 1
                elif st == 'api_error': S['api_errors'] += 1
                continue
            if t == 'attachment':
                a = o.get('attachment') or {}; at = a.get('type'); rc = rendered_chars(o)
                key = at + (':' + a.get('hookEvent') if a.get('hookEvent') else '')
                S['att'][key][0] += 1; S['att'][key][1] += rc
                if at in ('hook_success', 'hook_additional_context', 'hook_system_message', 'hook_cancelled'):
                    hk = (a.get('hookEvent'), at, (a.get('command') or '')[:90])
                    S['hooks'][hk][0] += 1; S['hooks'][hk][1] += rc; S['hooks'][hk][2] += len(json.dumps(a.get('content', ''), ensure_ascii=False))
                    if at == 'hook_additional_context' and a.get('hookEvent') == 'UserPromptSubmit':
                        txt = json.dumps(a.get('content'), ensure_ascii=False)
                        S['ups_ctx'].append((rc, hashlib.md5(txt.encode()).hexdigest()[:8], txt[:300], ts(o)))
                if at == 'invoked_skills':
                    for sk in a.get('skills') or []:
                        S['skills'].append({'name': sk.get('name'), 'chars': len(sk.get('content') or ''), 'via': 'nach-Kompaktierung', 'seg': seg, 'ts': ts(o)})
                if at == 'queued_command':
                    pr = a.get('prompt'); ptxt = pr if isinstance(pr, str) else json.dumps(pr, ensure_ascii=False)
                    okind = (a.get('origin') or {}).get('kind') if isinstance(a.get('origin'), dict) else None
                    S['att'][key][0] -= 1; S['att'][key][1] -= rc
                    if '<agent-message from=' in ptxt[:300] or okind == 'peer':
                        mm = re.search(r'from="([^"]+)"', ptxt[:400])
                        S['peer'].append({'from': mm.group(1) if mm else None, 'chars': rc, 'ts': ts(o), 'queued': True})
                        S['items'].append({'kind': 'Sub-Ruecklauf (Nachricht)', 'chars': rc, 'imgs': 0, 'ts': ts(o), 'seg': seg, 'key': mm.group(1) if mm else None}); bucket.append(('Sub-Ruecklauf (Nachricht)', rc, 0))
                    elif '<task-notification>' in ptxt[:300] or okind == 'task-notification':
                        mm = re.search(r'<task-id>([^<]+)</task-id>', ptxt)
                        S['notif'].append({'task': mm.group(1) if mm else None, 'chars': rc, 'ts': ts(o), 'queued': True})
                        S['items'].append({'kind': 'Task-Notification', 'chars': rc, 'imgs': 0, 'ts': ts(o), 'seg': seg}); bucket.append(('Task-Notification', rc, 0))
                    else:
                        S['human'] += 1; S['human_queued'] = S.get('human_queued', 0) + 1
                        S['items'].append({'kind': 'Nutzer-Nachricht', 'chars': rc, 'imgs': 0, 'ts': ts(o), 'seg': seg, 'queued': True}); bucket.append(('Nutzer-Nachricht', rc, 0))
                    continue
                if rc: bucket.append(('Attachment:' + key, rc, 0))
                continue
            if t == 'user':
                m = o.get('message', {}); c = m.get('content'); og = o.get('origin'); ogk = og.get('kind') if isinstance(og, dict) else og
                if isinstance(c, list) and any(isinstance(b, dict) and b.get('type') == 'tool_result' for b in c):
                    for b in c:
                        if not isinstance(b, dict): continue
                        if b.get('type') != 'tool_result':
                            sz = blocks_size([b]); bucket.append(('Beipack zum tool_result', sz[0] + sz[3], sz[1])); continue
                        tu = S['tooluses'].get(b.get('tool_use_id')) or {'name': '?', 'input': {}}
                        sz = blocks_size(b.get('content')); n = tu['name']
                        it = {'kind': 'tool_result', 'tool': n, 'chars': sz[0], 'imgs': sz[1], 'b64': sz[2], 'other': sz[3], 'ts': ts(o), 'seg': seg,
                              'err': bool(b.get('is_error')), 'tuid': b.get('tool_use_id')}
                        inp = tu['input']
                        if n == 'Read': it['key'] = norm(str(inp.get('file_path'))) ; it['range'] = (inp.get('offset'), inp.get('limit'), inp.get('pages'))
                        elif n.endswith('notion-fetch'): it['key'] = notion_id(inp)
                        elif n in ('Bash', 'PowerShell'): it['key'] = str(inp.get('command', ''))[:160]
                        elif n in ('Agent', 'Task'):
                            r = o.get('toolUseResult') if isinstance(o.get('toolUseResult'), dict) else {}
                            it['agent'] = {k: r.get(k) for k in ('agentId', 'status', 'isAsync', 'totalTokens', 'totalDurationMs', 'totalToolUseCount', 'resolvedModel', 'agentType')}
                            it['agent']['usage'] = {k: (r.get('usage') or {}).get(k) for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens', 'output_tokens')} if r.get('usage') else None
                            it['agent']['handbackReportChars'] = len(json.dumps(r.get('handbackReport'), ensure_ascii=False)) if r.get('handbackReport') else 0
                            it['agent']['prompt_chars'] = len(str(inp.get('prompt', ''))); it['agent']['desc'] = inp.get('description'); it['agent']['bg'] = inp.get('run_in_background'); it['agent']['stype'] = inp.get('subagent_type')
                            it['agent']['launch_ts'] = tu.get('ts')
                        else: it['key'] = json.dumps(inp, ensure_ascii=False)[:120]
                        S['items'].append(it); bucket.append(('tool:' + toolgroup(n), sz[0] + sz[3], sz[1]))
                    continue
                sz = blocks_size(c); txt = c if isinstance(c, str) else ' '.join(b.get('text', '') for b in c if isinstance(b, dict) and b.get('type') == 'text')
                if o.get('isCompactSummary'):
                    S['items'].append({'kind': 'Kompakt-Zusammenfassung', 'chars': sz[0], 'imgs': 0, 'ts': ts(o), 'seg': seg}); continue
                if txt.startswith('Base directory for this skill:'):
                    mm = re.search(r'skills[\\/]+([^\\/\s]+)', txt[:400]); vv = re.search(r'produktions-ordnung[\\/]+([\d.]+)', txt[:400])
                    S['skills'].append({'name': mm.group(1) if mm else '?', 'chars': sz[0], 'via': 'Skill-Werkzeug' if o.get('sourceToolUseID') else 'Slash-Befehl', 'seg': seg, 'ts': ts(o), 'po': bool(vv), 'ver': vv.group(1) if vv else None})
                    S['items'].append({'kind': 'Skill-Text', 'chars': sz[0], 'imgs': 0, 'ts': ts(o), 'seg': seg, 'key': mm.group(1) if mm else '?'}); bucket.append(('Skill-Text', sz[0], 0)); continue
                if ogk == 'peer' or '<agent-message from=' in txt[:200]:
                    mm = re.search(r'from="([^"]+)"', txt[:300])
                    S['peer'].append({'from': mm.group(1) if mm else None, 'chars': sz[0], 'ts': ts(o)})
                    S['items'].append({'kind': 'Sub-Ruecklauf (Nachricht)', 'chars': sz[0], 'imgs': 0, 'ts': ts(o), 'seg': seg, 'key': mm.group(1) if mm else None}); bucket.append(('Sub-Ruecklauf (Nachricht)', sz[0], 0)); continue
                if ogk == 'task-notification' or txt.startswith('<task-notification>') or txt.startswith('[SYSTEM NOTIFICATION'):
                    mm = re.search(r'<task-id>([^<]+)</task-id>', txt)
                    S['notif'].append({'task': mm.group(1) if mm else None, 'chars': sz[0], 'ts': ts(o)})
                    S['items'].append({'kind': 'Task-Notification', 'chars': sz[0], 'imgs': 0, 'ts': ts(o), 'seg': seg}); bucket.append(('Task-Notification', sz[0], 0)); continue
                if ogk == 'human' or (not o.get('isMeta') and not is_sub and ogk is None and not txt.startswith('<command-name>') and not txt.startswith('[Request interrupted')):
                    if ogk == 'human' or sz[0] > 0:
                        S['human'] += 1
                        S['items'].append({'kind': 'Nutzer-Nachricht', 'chars': sz[0], 'imgs': sz[1], 'b64': sz[2], 'ts': ts(o), 'seg': seg}); bucket.append(('Nutzer-Nachricht', sz[0], sz[1])); continue
                if is_sub and S['prompt_chars'] is None and not o.get('isMeta'):
                    S['prompt_chars'] = sz[0]; continue
                S['items'].append({'kind': 'Meta/sonstige Nutzer-Zeile', 'chars': sz[0], 'imgs': sz[1], 'b64': sz[2], 'ts': ts(o), 'seg': seg}); bucket.append(('Meta/sonstige', sz[0], sz[1]))
    S['versions'] = sorted(S['versions'])
    S['att'] = {k: list(v) for k, v in S['att'].items()}; S['hooks'] = {k: list(v) for k, v in S['hooks'].items()}; S['asst_chars'] = dict(S['asst_chars'])
    return S

OUT = {'jobs': {}, 'servers': SERVER}
ALLS = []; ALLSUB = []
for j in JOBS:
    base = f'{ROOT}/G--Google-Drive-02-Jobs-{j}'
    mains = [norm(p) for p in glob.glob(base + '/*.jsonl')]
    def first_ts(p):
        with open(p, encoding='utf-8', errors='replace') as fh:
            for line in fh:
                m = re.search(r'"timestamp":"([^"]+)"', line)
                if m: return m.group(1)
        return ''
    mains.sort(key=first_ts)
    seen = set()
    for p in mains:
        S = parse_file(p, seen, False); S['job'] = j; S['sid'] = os.path.basename(p)[:8]
        subs = []
        for sp in glob.glob(p[:-6] + '/subagents/agent-*.jsonl'):
            sp = norm(sp); aid = os.path.basename(sp)[6:-6]
            X = parse_file(sp, set(), True); X['agentId'] = aid; X['job'] = j; X['sid'] = S['sid']
            try: X['meta'] = json.load(open(sp[:-6] + '.meta.json', encoding='utf-8'))
            except Exception: X['meta'] = {}
            subs.append(X); ALLSUB.append(X)
        S['subs'] = subs; ALLS.append(S)

json.dump({'n_main': len(ALLS), 'n_sub': len(ALLSUB)}, sys.stdout); print()
import pickle
pickle.dump({'ALLS': ALLS, 'SERVER': SERVER}, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'parsed.pkl'), 'wb'))
