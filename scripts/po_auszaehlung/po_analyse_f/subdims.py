# -*- coding: utf-8 -*-
# Masse der an Subs gesendeten Bilder aus dem Bild-Kopf (PNG/JPEG/WebP) lesen, weil Sub-Protokolle kein dimensions-Feld tragen.
import json, glob, base64, struct, pickle, os
from pathlib import Path
ROOT = (Path.home() / '.claude/projects').as_posix()  # benutzerpfad-ok: Einmal-Analyse #3236, Wegwerf-Skript (README)
def dims(b):
    if b[:8] == b'\x89PNG\r\n\x1a\n': return struct.unpack('>II', b[16:24])
    if b[:2] == b'\xff\xd8':
        i = 2
        while i < len(b) - 9:
            if b[i] != 0xFF: i += 1; continue
            m = b[i + 1]
            if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack('>HH', b[i + 5:i + 9]); return (w, h)
            if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7: i += 2; continue
            L = struct.unpack('>H', b[i + 2:i + 4])[0]; i += 2 + L
        return None
    if b[:4] == b'RIFF' and b[8:12] == b'WEBP':
        if b[12:16] == b'VP8X': return (int.from_bytes(b[24:27], 'little') + 1, int.from_bytes(b[27:30], 'little') + 1)
        if b[12:16] == b'VP8 ': w, h = struct.unpack('<HH', b[26:30]); return (w & 0x3FFF, h & 0x3FFF)
        if b[12:16] == b'VP8L':
            n = int.from_bytes(b[21:25], 'little'); return ((n & 0x3FFF) + 1, ((n >> 14) & 0x3FFF) + 1)
    return None
OUT = {}
for p in glob.glob(ROOT + '/G--Google-Drive-02-Jobs-*/*/subagents/agent-*.jsonl'):
    for line in open(p, encoding='utf-8', errors='replace'):
        if '"type":"image"' not in line: continue
        o = json.loads(line)
        c = (o.get('message') or {}).get('content')
        if not isinstance(c, list): continue
        for b in c:
            if isinstance(b, dict) and b.get('type') == 'tool_result' and isinstance(b.get('content'), list):
                for x in b['content']:
                    if isinstance(x, dict) and x.get('type') == 'image':
                        try: d = dims(base64.b64decode(x['source']['data']))
                        except Exception: d = None
                        OUT[b['tool_use_id']] = d
print(len(OUT), sum(1 for v in OUT.values() if v))
pickle.dump(OUT, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'subdims.pkl'), 'wb'))
