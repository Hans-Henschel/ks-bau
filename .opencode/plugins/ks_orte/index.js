// W-F #5431, OpenCode 2.6.6: SDK-frei wie ks_gate_hook.
// Der Kern laeuft VOR dem Schreiben; nur execute.after ergaenzt das Ergebnis.
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { resolve, join, dirname, delimiter, win32 } from "node:path";
import { statSync } from "node:fs";

// Gemeinsame Python-Zerlegung aus codex_gate_adapter/_v4a_patch, kein JS-Patch-Parser.
const ADAPTER = fileURLToPath(new URL("../../../scripts/hooks/codex_gate_adapter.py", import.meta.url));
const NAMEN = {shell: "Bash", bash: "Bash", write: "Write", edit: "Edit", apply_patch: "apply_patch"};
// 5000 ms, Quelle ks_gate.js / W-F-Brief. Ablauf: kein Hinweis, Urteil unveraendert.
const TIMEOUT_MS = 5000;

// OpenCode 2.6.6, installierte opencode.exe: ShellSelect Ms/Pp/Ts/ps,
// Byte-Offsets 188562029-188564200. SHELL hat Vorrang, danach pwsh, powershell,
// Git-Bash, COMSPEC. MSYSTEM waehlt dort KEINE Shell. Keine Shell starten.
// Nur bekannte Grammatiken abbilden; unbekannte/nicht aufloesbare Shell: still.
export function shellName(env = process.env, platform = process.platform) {
  const file = (p) => { try { return statSync(p).isFile(); } catch (_) { return false; } };
  const kind = (p) => {
    const name = win32.parse(p).name.toLowerCase();
    if (["bash", "sh", "dash", "ksh", "zsh"].includes(name)) return "Bash";
    if (["pwsh", "powershell"].includes(name)) return "PowerShell";
    return undefined;
  };
  const find = (name) => {
    for (const dir of (env.PATH || "").split(delimiter)) {
      if (!dir) continue;
      for (const ext of platform === "win32" ? [".exe", ".cmd", ".bat", ""] : [""]) {
        const p = join(dir, name + ext);
        if (file(p)) return p;
      }
    }
  };
  const gitBash = () => {
    const git = find("git");
    const bash = git && join(dirname(git), "..", "bin", "bash.exe");
    return bash && file(bash) ? bash : undefined;
  };
  const selected = env.SHELL;
  if (selected) {
    const name = win32.parse(selected).name.toLowerCase();
    const resolved = platform === "win32" && name === "bash"
      ? gitBash() || (file(selected) ? selected : find(name))
      : file(selected) ? selected : find(selected);
    if (resolved) return kind(resolved);
  }
  if (platform !== "win32") return undefined; // POSIX-Auswahl hier nicht belegt.
  const fallback = find("pwsh") || find("powershell") || gitBash();
  // COMSPEC/cmd hat keine passende Kern-Grammatik: nicht als Bash raten.
  return fallback ? kind(fallback) : undefined;
}

export default {
  id: "ks-orte",
  async setup(ctx) {
    const vorgemerkt = new Map();
    let shell;
    try { shell = shellName(); } catch (_) { /* unbekannt bleibt still */ }
    const kennung = (event) => typeof event.id === "string" && event.id
      ? JSON.stringify([event.sessionID || "", event.id]) : null;
    try {
      ctx.tool.hook("execute.before", (event) => {
        try {
          const id = kennung(event);
          if (!id) return;
          vorgemerkt.delete(id);
          const tool = String(event.tool || "").toLowerCase();
          const name = ["shell", "bash"].includes(tool) ? shell
            : Object.hasOwn(NAMEN, tool) ? NAMEN[tool] : undefined;
          if (!name) return;
          const args = event.input || {};
          const eingabe = name === "apply_patch"
            ? {command: args.patchText ?? args.patch ?? args.command ?? args.input}
            : ["Bash", "PowerShell"].includes(name) ? {command: args.command} : {file_path: args.path};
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
