// W-F #5431: reiner Hinweis, nie ein Werkzeug-Urteil.
// Installiertes Pi runner.js emitToolCall laeuft in Ladereihenfolge und kehrt
// bei block sofort zurueck. Helfer laden ks_gate.js ausdruecklich zuerst.
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const PRUEFUNG = fileURLToPath(new URL("../../scripts/hooks/checks/orte_hinweis.py", import.meta.url));
const NAMEN = {write: "Write", edit: "Edit", bash: "Bash", powershell: "PowerShell"};
// 5000 ms, Quelle ks_gate.js / W-F-Brief. Ablauf/Startfehler: kein Hinweis, Durchlass.
const TIMEOUT_MS = 5000;

export default function ksOrte(pi) {
  // Kandidaten je Aufruf: auch ein spaeterer Gate-Block darf keinen Text zustellen.
  const kandidaten = new Map();
  const bestaetigt = new Set();
  try {
    pi.on("tool_call", (event, ctx) => {
      try {
        const name = Object.hasOwn(NAMEN, event.toolName) ? NAMEN[event.toolName] : undefined;
        if (!name) return undefined;
        const args = event.input || {};
        const eingabe = name === "Bash" || name === "PowerShell"
          ? {command: args.command} : {file_path: args.path};
        const text = execFileSync("python", [PRUEFUNG], {
          input: JSON.stringify({tool_name: name, tool_input: eingabe, cwd: ctx.cwd,
            session_id: ctx.sessionManager?.getSessionId?.()}),
          encoding: "utf8", timeout: TIMEOUT_MS, windowsHide: true,
          env: {...process.env, PYTHONIOENCODING: "utf-8"},
        }).trim();
        if (text) kandidaten.set(event.toolCallId, text);
      } catch (_) { /* Hinweis-Ausfall aendert kein Urteil. */ }
      return undefined;
    });
    // Ein wirklich ausgefuehrtes Tool bekommt tool_result; ein blockierter Aufruf
    // nicht (pi-agent-core agent-loop.js prepareToolCall/runToolCall).
    // Damit bleibt auch umgekehrte Ladereihenfolge harmlos.
    pi.on("tool_result", (event) => {
      try {
        const text = kandidaten.get(event.toolCallId);
        kandidaten.delete(event.toolCallId);
        if (text) bestaetigt.add(text);
      } catch (_) { /* kein Urteil */ }
      return undefined;
    });
    pi.on("context", (event) => {
      try {
        kandidaten.clear(); // nicht ausgefuehrt/abgebrochen: nie spaeter zustellen
        if (!bestaetigt.size) return undefined;
        const content = [...bestaetigt].join("\n");
        bestaetigt.clear();
        return {messages: event.messages.concat([{role: "user", content, timestamp: Date.now()}])};
      } catch (_) { bestaetigt.clear(); }
      return undefined;
    });
    pi.on("session_start", () => {
      try { kandidaten.clear(); bestaetigt.clear(); } catch (_) {}
    });
  } catch (_) { /* Auch Registrierungsfehler sind kein Werkzeug-Urteil. */ }
}
