// OpenCode 2.4.4. Schema/throw measured in MEMO_SYS-OPENCODE2-01_Messung-E2-Plugins-2.4.4.md §2.
// Transport only; judgments remain in the shared Python checks.
// Plugin.define is an identity function in 2.4.4. Plain plugin objects load in
// the real host without an untracked SDK installation (round 5 measurement).
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const ADAPTER = fileURLToPath(new URL("../../../scripts/hooks/opencode_gate_adapter.py", import.meta.url));
// execute's inner tools.* coverage is unproved (R7 live probe); Python denies
// the outer Code Mode call fail-closed. shell.workdir travels unchanged in args.
const RELEVANT = new Set(["read", "edit", "write", "shell", "bash", "apply_patch", "patch", "execute"]);
// V1 values retained: 5 s per adapter, Node's 1 MiB output limit.
// Infrastructure failure denies the tool visibly; it never silently opens the gate.
export default {
  id: "ks-gate-hook",
  async setup(ctx) {
    const cwd = ctx.location.directory;
    if (!cwd) throw new Error("KS_GATE_UNAVAILABLE: no working directory");
    // Pending notices belong only to the emitting session, never a global fallback.
    const meldungen = new Map();
    let anzeigeSteht = false;
    function merken(sessionID, text) {
      if (!anzeigeSteht || typeof sessionID !== "string" || !sessionID) {
        console.error(text);
        return;
      }
      if (!meldungen.has(sessionID)) meldungen.set(sessionID, new Set());
      meldungen.get(sessionID).add(text);
    }
    // Retain notices for every model call until idle, but only drain texts
    // actually delivered. Loader/older hosts without idle keep the old drain.
    const zugestellt = new Map();
    let bisZugende = false;
    ctx.tool.hook("execute.before", (event) => {
      const tool = String(event.tool || "").toLowerCase();
      if (!RELEVANT.has(tool)) return;
      if (!event.input || typeof event.input !== "object") {
        throw new Error("KS_GATE_UNAVAILABLE: invalid tool input");
      }
      const payload = JSON.stringify({ tool, args: event.input, cwd });
      for (const python of ["python3", "python"]) {
        try {
          const stdout = execFileSync(python, [ADAPTER], {
            input: payload, encoding: "utf8", timeout: 5000,
            maxBuffer: 1024 * 1024, windowsHide: true,
            env: { ...process.env, PYTHONIOENCODING: "utf-8" },
          });
          if (stdout.trim()) {
            try {
              const result = JSON.parse(stdout);
              if (result?.decision !== "allow" || typeof result.meldung !== "string"
                  || !result.meldung.trim()) throw new Error("invalid notice");
              merken(event.sessionID, result.meldung);
            } catch (_error) {
              // Exit 0 is still ALLOW: a broken notice must not become a denial.
              merken(event.sessionID, "KS-Waechter (OpenCode): KS-Gate-Ausgabe unlesbar: Aufruf lief ungeprueft. "
                + "Waechter reparieren und dem Nutzer in einem Satz sagen.");
            }
          }
          return;
        } catch (error) {
          if (error.code === "ENOENT") continue;
          const detail = String(error.stderr || error.message || "adapter failed").trim();
          throw new Error((error.status === 2 ? "KS_GATE_DENY: " : "KS_GATE_UNAVAILABLE: ") + detail);
        }
      }
      throw new Error("KS_GATE_UNAVAILABLE: Python not found");
    });
    // Register the guard before optional display hooks at the host boundary.
    if (ctx.session && typeof ctx.session.hook === "function") {
      try {
        ctx.session.hook("experimental.idle", (event) => {
          if (event.background?.length) return;
          const texte = meldungen.get(event.sessionID);
          const gesehen = zugestellt.get(event.sessionID);
          if (texte && gesehen) {
            for (const text of gesehen) texte.delete(text);
            if (!texte.size) meldungen.delete(event.sessionID);
          }
          zugestellt.delete(event.sessionID);
        });
        bisZugende = true;
      } catch (_error) {
        // Host boundary: unsupported hook, preserve today's delivery behavior.
      }
      try {
        ctx.session.hook("context", (event) => {
          if (!Array.isArray(event.system)) return;
          const texte = meldungen.get(event.sessionID);
          if (!texte) return;
          for (const text of texte) event.system.push({ type: "text", text });
          if (bisZugende) {
            if (!zugestellt.has(event.sessionID)) zugestellt.set(event.sessionID, new Set());
            for (const text of texte) zugestellt.get(event.sessionID).add(text);
          } else {
            meldungen.delete(event.sessionID);
          }
        });
        anzeigeSteht = true;
      } catch (_error) {
        console.error("KS-Waechter (OpenCode): context-Anmeldung fehlgeschlagen; Waechter steht ohne Anzeige.");
      }
    }
  },
};
