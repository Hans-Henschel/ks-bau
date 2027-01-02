// Pruef-Erweiterung fuer den Messlauf. Gehoert nach <ordner>/.pi/extensions/ der Test-Ordner (setup.js kopiert sie).
// Schreibt Ereignisse nach <BASE>/probe_log.jsonl (BASE aus PI_LAUF_BASE, setzt launch_app.js).
// Werkzeuge: probe_electron (erreicht die Erweiterung electron im Hauptprozess und startet einen Thread?),
//            probe_notify (ctx.ui.notify, M6).
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
const BASE = process.env.PI_LAUF_BASE;
const LOG = BASE ? path.join(BASE, "probe_log.jsonl") : null;
function w(o) { if (!LOG) return; try { fs.appendFileSync(LOG, JSON.stringify({ t: new Date().toISOString(), pid: process.pid, ptype: process.type || null, ...o }) + "\n"); } catch (_e) { /* Messprotokoll darf den Lauf nie stoeren */ } }
function sid(ctx) { try { return ctx.sessionManager.getSessionId(); } catch (_e) { return null; } }
function usage(ctx) { try { return ctx.getContextUsage(); } catch (e) { return "ERR " + e.message; } }
const EVENTS = ["session_start", "session_shutdown", "before_agent_start", "agent_start", "agent_end", "turn_start", "turn_end", "tool_call", "tool_result", "message_end", "session_compact", "agent_settled"];
export default function probe(pi) {
  w({ ev: "extension_load" });
  for (const name of EVENTS) {
    try {
      pi.on(name, (event, ctx) => {
        const o = { ev: name, sid: sid(ctx), usage: usage(ctx), hasUI: (() => { try { return ctx.hasUI; } catch (_e) { return null; } })() };
        if (name === "tool_call") { o.toolName = event.toolName; }
        if (name === "before_agent_start") { o.prompt = String(event.prompt || "").slice(0, 80); }
        w(o);
      });
    } catch (e) { w({ ev: "on_failed", name, err: e.message }); }
  }
  pi.registerTool({
    name: "probe_electron",
    label: "Probe electron",
    description: "Messprobe: erreicht eine Erweiterung electron im Hauptprozess und startet per window.piApp einen Thread?",
    parameters: { type: "object", properties: { folder: { type: "string" }, prompt: { type: "string" }, model: { type: "string" } }, required: [] },
    async execute(_id, params) {
      const out = { processType: process.type };
      try {
        const require = createRequire(import.meta.url);
        const electron = require("electron");
        const wins = electron.BrowserWindow.getAllWindows();
        out.windows = wins.map(x => x.getTitle());
        if (wins.length && params.folder) {
          const js = `(async()=>{ await window.piApp.addWorkspacePath(${JSON.stringify(params.folder)}); const s=await window.piApp.getState(); const wsp=s.workspaces.find(x=>x.path===${JSON.stringify(params.folder)}); if(!wsp) return 'workspace nicht gefunden'; const r=await window.piApp.startThread({rootWorkspaceId:wsp.id, environment:'local', prompt:${JSON.stringify(params.prompt || "")}, provider:'mock', modelId:${JSON.stringify(params.model || "mock-b")}}); if(r&&r.lastError) throw new Error('startThread: '+r.lastError); return 'startThread ok'; })()`;
          out.result = await wins[0].webContents.executeJavaScript(js);
        }
      } catch (e) { out.error = String((e && e.stack) || e).slice(0, 600); }
      w({ ev: "probe_electron_result", out });
      return { content: [{ type: "text", text: "probe_electron: " + JSON.stringify(out) }], details: out };
    },
  });
  pi.registerTool({
    name: "probe_notify",
    label: "Probe notify",
    description: "Messprobe M6: ruft ctx.ui.notify auf und meldet, was zurueckkam.",
    parameters: { type: "object", properties: { text: { type: "string" } }, required: [] },
    async execute(_id, params, _signal, _upd, ctx) {
      const out = { hasUI: ctx.hasUI, mode: ctx.mode, uiKeys: Object.keys(ctx.ui || {}) };
      out.sent = "TOAST-" + (params.text || "MESSTEXT");
      try { out.ret = String(ctx.ui.notify(out.sent, "warning")); } catch (e) { out.error = String(e && e.message || e); }
      w({ ev: "probe_notify_result", out });
      return { content: [{ type: "text", text: "probe_notify: " + JSON.stringify(out) }], details: out };
    },
  });
}
