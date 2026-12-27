// W-F #5431, OpenCode 2.6.6: SDK-frei wie ks_gate_hook.
// Der Kern laeuft VOR dem Schreiben; nur execute.after ergaenzt das Ergebnis.
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { resolve } from "node:path";

// Gemeinsame Python-Zerlegung aus codex_gate_adapter/_v4a_patch, kein JS-Patch-Parser.
const ADAPTER = fileURLToPath(new URL("../../../scripts/hooks/codex_gate_adapter.py", import.meta.url));
const NAMEN = {shell: "Bash", bash: "Bash", write: "Write", edit: "Edit", apply_patch: "apply_patch"};
// 5000 ms, Quelle ks_gate.js / W-F-Brief. Ablauf: kein Hinweis, Urteil unveraendert.
const TIMEOUT_MS = 5000;

export default {
  id: "ks-orte",
  async setup(ctx) {
    const vorgemerkt = new Map();
    const kennung = (event) => typeof event.id === "string" && event.id
      ? JSON.stringify([event.sessionID || "", event.id]) : null;
    try {
      ctx.tool.hook("execute.before", (event) => {
        try {
          const id = kennung(event);
          if (!id) return;
          vorgemerkt.delete(id);
          const tool = String(event.tool || "").toLowerCase();
          const name = Object.hasOwn(NAMEN, tool) ? NAMEN[tool] : undefined;
          if (!name) return;
          const args = event.input || {};
          const eingabe = name === "apply_patch"
            ? {command: args.patchText ?? args.patch ?? args.command ?? args.input}
            : name === "Bash" ? {command: args.command} : {file_path: args.path};
          const cwd = tool === "shell" && typeof args.workdir === "string"
            ? resolve(ctx.location.directory, args.workdir) : ctx.location.directory;
          const payload = JSON.stringify({tool_name: name, tool_input: eingabe, cwd,
            session_id: event.sessionID, agent_id: event.agent});
          for (const python of ["python3", "python"]) {
            try {
              const text = execFileSync(python, [ADAPTER, "--orte-hinweis"], {
                input: payload, encoding: "utf8", timeout: TIMEOUT_MS, windowsHide: true,
                env: {...process.env, PYTHONIOENCODING: "utf-8"},
              }).trim();
              if (text) vorgemerkt.set(id, text);
              return;
            } catch (error) {
              if (error.code === "ENOENT") continue;
              return;
            }
          }
        } catch (_) { /* Hinweis-Ausfall aendert kein Urteil. */ }
      });
      ctx.tool.hook("execute.after", (event) => {
        try {
          const id = kennung(event);
          if (!id) return;
          const text = vorgemerkt.get(id);
          vorgemerkt.delete(id);
          // Auch bei umgekehrter Plugin-Reihenfolge: Fehler/Sperre bekommt keinen Text.
          if (text && event.status === "completed" && Array.isArray(event.result?.content)) {
            event.result.content = event.result.content.concat([{type: "text", text}]);
          }
        } catch (_) { /* nie werfen */ }
      });
    } catch (_) { /* Auch Registrierungsfehler duerfen nicht sperren. */ }
  },
};
