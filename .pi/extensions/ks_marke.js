// W11.3.2: nur Transport; die Erkennung und Marke bleiben im Python-Kern.
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import * as pathmod from "node:path";

const ADAPTER_PATH = pathmod.join(pathmod.dirname(fileURLToPath(import.meta.url)),
  "..", "..", "scripts", "hooks", "absender_marke_adapter.py");
// 5000 ms, Quelle: ks_gate.js. Konsequenz hier: unveraendert durchlassen,
// niemals blockieren. Gleicher Prozess-Deckel, nicht die 0,1-s-Zeit-Abnahme.
const TIMEOUT_MS = 5000;

export default function ksMarke(pi) {
  pi.on("tool_call", async (event, ctx) => {
    try {
      const tool = String(event.toolName || "").toLowerCase();
      if (tool !== "bash" && tool !== "powershell") return;
      const command = event.input.command;
      // Nur billiger Vorfilter, keine Kommentar-Erkennung in JS.
      if (typeof command !== "string" || !command.includes("gh") || !command.includes("comment")) return;
      const stdout = execFileSync("python", [ADAPTER_PATH, "--werkzeug", "pi"], {
        input: JSON.stringify({tool_name: tool, tool_input: event.input,
          cwd: ctx.cwd, shell: tool}),
        encoding: "utf-8",
        timeout: TIMEOUT_MS,
        windowsHide: true,
      });
      if (!stdout.trim()) return;
      const answer = JSON.parse(stdout);
      if (answer && typeof answer.command === "string") event.input.command = answer.command;
    } catch (_e) {
      // Eigene Systemgrenze: Ausfall/Exit/JSON/Timeout laesst das Original stehen.
    }
    // Kein block, keine Rueckgabe: pi fuehrt das (ggf. geaenderte) input aus.
  });
}
