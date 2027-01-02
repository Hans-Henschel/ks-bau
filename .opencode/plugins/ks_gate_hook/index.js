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
    ctx.tool.hook("execute.before", (event) => {
      const tool = String(event.tool || "").toLowerCase();
      if (!RELEVANT.has(tool)) return;
      if (!event.input || typeof event.input !== "object") {
        throw new Error("KS_GATE_UNAVAILABLE: invalid tool input");
      }
      const payload = JSON.stringify({ tool, args: event.input, cwd });
      for (const python of ["python3", "python"]) {
        try {
          execFileSync(python, [ADAPTER], {
            input: payload, encoding: "utf8", timeout: 5000,
            maxBuffer: 1024 * 1024, windowsHide: true,
            env: { ...process.env, PYTHONIOENCODING: "utf-8" },
          });
          return;
        } catch (error) {
          if (error.code === "ENOENT") continue;
          const detail = String(error.stderr || error.message || "adapter failed").trim();
          throw new Error((error.status === 2 ? "KS_GATE_DENY: " : "KS_GATE_UNAVAILABLE: ") + detail);
        }
      }
      throw new Error("KS_GATE_UNAVAILABLE: Python not found");
    });
  },
};
