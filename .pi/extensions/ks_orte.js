// W-F #5431: reiner Hinweis, nie ein Werkzeug-Urteil.
// Installiertes Pi runner.js emitToolCall laeuft in Ladereihenfolge und kehrt
// bei block sofort zurueck. Helfer laden ks_gate.js ausdruecklich zuerst.
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { homedir } from "node:os";
import { isAbsolute, join, resolve } from "node:path";

const PRUEFUNG = fileURLToPath(new URL("../../scripts/hooks/checks/orte_hinweis.py", import.meta.url));
const NAMEN = {write: "Write", edit: "Edit", bash: "Bash", powershell: "PowerShell"};
// 5000 ms, Quelle ks_gate.js / W-F-Brief. Ablauf/Startfehler: kein Hinweis, Durchlass.
const TIMEOUT_MS = 5000;

// Pi 1.4.0: tools/{write,edit}.js -> path-utils.js resolveToCwd() ->
// utils/paths.js normalizePath()/resolvePath(). Keine privaten Paket-Imports:
// dieselben Regeln am Anschluss, bevor Python den Pfad woertlich beurteilt.
function resolveToCwd(input, cwd) {
  const normalize = (value, toolPath = false) => {
    let p = toolPath ? value.replace(/[\u00A0\u2000-\u200A\u202F\u205F\u3000]/g, " ") : value;
    if (toolPath && p.startsWith("@")) p = p.slice(1);
    if (process.platform === "win32" && p.startsWith("/") && !p.startsWith("//") && !p.includes("\\")) {
      const match = p.match(/^\/(?:mnt\/|cygdrive\/)?([a-z])(?:\/(.*))?$/i);
      if (match) p = `${match[1].toUpperCase()}:\\${match[2]?.replaceAll("/", "\\") ?? ""}`;
    }
    if (p === "~") return homedir();
    if (p.startsWith("~/") || (process.platform === "win32" && p.startsWith("~\\"))) {
      return join(homedir(), p.slice(2));
    }
    if (/^file:\/\//.test(p)) return fileURLToPath(p);
    return p;
  };
  const p = normalize(input, true);
  return isAbsolute(p) ? resolve(p) : resolve(normalize(cwd), p);
}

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
          ? {command: args.command} : {file_path: resolveToCwd(args.path, ctx.cwd)};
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
        if (event.isError && (event.toolName === "write" || event.toolName === "edit")) return undefined;
        // Shell-Fehler bestaetigen trotzdem: vor dem Fehler kann schon etwas
        // angelegt worden sein (bash/powershell, auch bei Exit ungleich null).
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
