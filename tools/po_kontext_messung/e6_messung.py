"""E6 Vorher-Messung W-PO-30: nur Metadaten/Zahlen aus Claude-Job-Mitschriften.

Je Sitzung: Assistenz-Antworten, Kontext am Ende (input + cache_read + cache_creation
der letzten Antwort vor jeder Verdichtung), Verdichtungen, Generierungs-Aufrufe
(Werkzeugname passt auf den Generierungs-Kern aus po_hooks), Subagent-Aufrufe.
Keine Chat-Inhalte werden gelesen oder ausgegeben.
"""
import glob, json, os, sys

sys.path.insert(0, r"G:/00_AI_Projekte/Produktions_Ordnung/scripts")
import po_hooks  # noqa: E402

GEN = po_hooks.GENERATION
root = os.path.expanduser("~/.claude/projects")
rows = []
for d in sorted(glob.glob(os.path.join(root, "G--Google-Drive-02-Jobs*"))):
    for f in sorted(glob.glob(os.path.join(d, "*.jsonl"))):
        ctx_series, compacts, gens, subs, turns = [], 0, 0, 0, 0
        peak_before_compact = []
        cur_peak = 0
        with open(f, encoding="utf-8") as fh:
            for line in fh:
                try:
                    e = json.loads(line)
                except Exception:
                    continue
                if e.get("isSidechain"):
                    continue
                if e.get("type") == "system" and e.get("subtype") == "compact_boundary":
                    compacts += 1
                    peak_before_compact.append(cur_peak)
                    cur_peak = 0
                    continue
                if e.get("type") != "assistant":
                    continue
                msg = e.get("message") or {}
                u = msg.get("usage") or {}
                if u:
                    c = (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
                    ctx_series.append(c)
                    cur_peak = max(cur_peak, c)
                    turns += 1
                for part in msg.get("content") or []:
                    if isinstance(part, dict) and part.get("type") == "tool_use":
                        name = part.get("name") or ""
                        if name in ("Agent", "Task"):
                            subs += 1
                        short = name.split("__")[-1] if name.startswith("mcp__") else ""
                        if short and GEN.search(short):
                            gens += 1
        if not ctx_series:
            continue
        rows.append(dict(job=os.path.basename(d).replace("G--Google-Drive-02-Jobs-", ""),
                         turns=turns, end_ctx=ctx_series[-1], peak=max([cur_peak] + peak_before_compact),
                         compacts=compacts, gens=gens, subs=subs))

print("job | antworten | kontext_ende | kontext_spitze | verdichtungen | gen_aufrufe | sub_aufrufe")
for r in rows:
    print(f"{r['job']} | {r['turns']} | {r['end_ctx']} | {r['peak']} | {r['compacts']} | {r['gens']} | {r['subs']}")
g = [r for r in rows if r["gens"] > 0]
print("sitzungen gesamt", len(rows), "mit generierung", len(g))
if g:
    per = sorted(r["peak"] / r["gens"] for r in g)
    print("kontext-spitze je gen-aufruf median", round(per[len(per) // 2]), "min", round(per[0]), "max", round(per[-1]))
    print("verdichtungen in gen-sitzungen", sum(r["compacts"] for r in g), "sub-aufrufe in gen-sitzungen", sum(r["subs"] for r in g))
