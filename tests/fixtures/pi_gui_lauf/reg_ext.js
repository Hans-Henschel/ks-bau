// Register auf globalThis (Messungen M1, M9). session_start traegt das pi-Objekt jeder Sitzung ein;
// agent_end eines Threads im Ordner "ordnerB_set-b" ruft sendUserMessage(Zeile,{deliverAs:"followUp"}) der Sitzung,
// deren ID in <BASE>/mini_target.txt steht. Protokoll: <BASE>/reg_log.jsonl.
import fs from "node:fs";
import path from "node:path";
const BASE = process.env.PI_LAUF_BASE;
const LOG = BASE ? path.join(BASE, "reg_log.jsonl") : null;
const TARGET = BASE ? path.join(BASE, "mini_target.txt") : null;
const w = o => { if (!LOG) return; try { fs.appendFileSync(LOG, JSON.stringify({ t: new Date().toISOString(), ...o }) + "\n"); } catch (_e) { /* Messprotokoll */ } };
export default function reg(pi) {
  const R = (globalThis.__piReg = globalThis.__piReg || {});
  pi.on("session_start", (_e, ctx) => { const sid = ctx.sessionManager.getSessionId(); R[sid] = { pi, cwd: ctx.cwd }; w({ ev: "register", sid, cwd: ctx.cwd, n: Object.keys(R).length }); });
  pi.on("agent_end", (_e, ctx) => {
    if (!/ordnerB_set-b$/.test(ctx.cwd)) return;
    let tgt = ""; try { tgt = fs.readFileSync(TARGET, "utf8").trim(); } catch (_e2) { /* kein Ziel gesetzt */ }
    const e = R[tgt];
    if (!e) { w({ ev: "no_target", tgt, keys: Object.keys(R) }); return; }
    try { e.pi.sendUserMessage("[[S:plain]] Zeile von Thread in B: fertig " + new Date().toISOString(), { deliverAs: "followUp" }); w({ ev: "sent", from: ctx.sessionManager.getSessionId(), to: tgt }); }
    catch (err) { w({ ev: "send_error", err: String((err && err.message) || err) }); }
  });
}
