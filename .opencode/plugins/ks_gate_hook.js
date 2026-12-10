// Kalter Stern — OpenCode Pre-Tool-GATE (SYS-NEUTRAL-01 W-NEU-5). Eigene Datei, NICHT in
// ks_disziplin_reminder.js (der bleibt INERT/rein additiv, s. dort). Dieser Hook kann HART
// blocken (throw) — anderer Auftrag, andere Datei (Ein-Werkzeug pro Zweck).
//
// Zweck: schliesst fuer OpenCode dieselbe Luecke, die am Claude-Kanal ueber
// scripts/hooks/mainfolder_protect_block.py (beide Gruppen, plus Stash-Riegel)
// laeuft — hier via EINEM Python-Adapter (opencode_gate_adapter.py), der NUR bestehende
// Pruef-Kerne (checks/mainfolder.py, checks/git_stash.py) aufruft. Keine
// Erkennungslogik hier in JS — reiner Transport. Der Persona-Schutz ist entfernt
// (W-SPERRABRISS-E3A1).
//
// HOOK-PUNKT verifiziert (2026-07-19, WebFetch https://opencode.ai/docs/plugins/): die Doku
// zeigt `"tool.execute.before": async (input, output) => {...}` mit `input.tool` (Tool-Name)
// und `output.args` (Tool-Argumente, z.B. `output.args.filePath`/`output.args.command`). DAS ist
// der korrekte Hook-Punkt — NICHT `experimental.chat.system.transform` (das nutzt
// ks_disziplin_reminder.js fuer den reinen Prompt-Reminder, ein anderer Zweck). Block-Signal:
// `throw new Error(reason)` (Doku-Zitat).
//
// FAIL-OPEN AUF JS-SEITE: nur der JS-Wrapper selbst (Python fehlt, Subprozess-Fehler, Timeout)
// faellt fail-open durch (try/catch, catch tut nichts -> Session laeuft ohne Gate weiter fuer
// DIESEN einen Aufruf). Das inhaltliche fail-closed (apply_patch erkannt, aber Patch-Inhalt
// nicht zerlegbar) passiert AUSSCHLIESSLICH im Python-Kern (Exit 2) — der JS-Adapter wirft dann
// bewusst (kein fail-open fuer eine ECHTE Block-Antwort des Kerns).
//
// TOOL-AUSWAHL: nur Datei-Edit-Tools (edit/write/apply_patch) und bash — dieselbe Teilmenge wie am
// Claude-Kanal (Edit|Write|MultiEdit + Bash|PowerShell). Andere Tools (read, task, ...) werden
// gar nicht erst an den Python-Adapter geschickt (kein Subprozess-Overhead fuer Irrelevantes).
//
// FIX 2026-07-20 (Codex-Gegencheck-Fund #1, Hans-verifiziert): "patch" ist KEIN echter OpenCode-
// Tool-Name — es gibt kein Tool namens "patch". Re-verifiziert gegen den echten OpenCode-
// Quellcode (github.com/anomalyco/opencode, packages/opencode/src/tool/apply_patch.ts,
// `Tool.define("apply_patch", ...)`) UND die offizielle Doku (opencode.ai/docs/tools/): das
// dritte Datei-Edit-Tool neben "edit" (find/replace) und "write" (Vollinhalt) heisst
// "apply_patch" und liefert seinen gesamten Patch-Text im Feld `args.patchText` (Schema:
// `Schema.Struct({ patchText: Schema.String })`) — KEIN `filePath`-Feld wie bei edit/write, weil
// EIN apply_patch-Aufruf mehrere Dateien in einem V4A-Patch-Dokument aendern kann (identisches
// Format zu Codex' apply_patch: "*** Begin Patch"/"*** Update File:"/"*** Add File:"/
// "*** Delete File:"/"*** End Patch", verifiziert gegen packages/core/src/patch.ts). Die
// Sektions-/Hunk-Rekonstruktion aus patchText passiert im Python-Adapter (geteilter Parser
// scripts/hooks/_v4a_patch.py, derselbe wie am Codex-Kanal).

import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const RELEVANT_TOOLS = new Set(["edit", "write", "apply_patch", "bash"]);

// Adapter-Pfad relativ zu DIESER Plugin-Datei verankern (nicht relativ zu cwd — das Plugin kann
// aus jedem Arbeitsverzeichnis heraus geladen werden; die Datei liegt immer neben diesem Modul
// im Repo unter scripts/hooks/, egal wo OpenCode gerade steht).
const __filename = fileURLToPath(import.meta.url);
const __dirname = dirname(__filename);
const ADAPTER_PATH = join(__dirname, "..", "..", "scripts", "hooks", "opencode_gate_adapter.py");

function pickPython() {
  // Kein PATH-Rate-Spiel im Hot-Path: python3 zuerst (Unix-/Git-Bash-Konvention dieses Repos),
  // python als Fallback (Windows-py-Launcher-Alias). Beide Versuche laufen NUR bei Bedarf.
  return ["python3", "python"];
}

// Diskriminator-Klasse: NUR ein absichtlicher DENY-Entscheid des Python-Kerns (exit 2) wirft
// diese Klasse. Jeder andere Fehler (ctx-Zugriff, JSON.stringify, Subprozess-Infrastruktur) ist
// ein EIGENER Absturz des JS-Wrappers und bleibt fail-open (Doku-Vertrag oben).
class KsGateDenyError extends Error {}

export const KsGateHook = async (ctx) => {
  // FAIL-OPEN Factory (Muster wie ks_disziplin_reminder.js): kein ctx-Zugriff im Factory-Koerper
  // selbst — nur Registrierung des Handlers.
  return {
    "tool.execute.before": async (input, output) => {
      try {
        const tool = input && typeof input.tool === "string" ? input.tool.toLowerCase() : "";
        // SYS-SPERRABRISS-01 E4 (2026-10-23): der frueher hier stehende Wurf fuer `question`
        // ist raus. Er war laut eigener Messung (2026-07-31) wirkungslos, weil der Host dieses
        // Werkzeug ausserhalb der tool.execute.before-Pipeline ausfuehrte; die Sperre steht
        // weiter deklarativ in opencode.json (permission/tools).
        // Ein toter Wurf ist kein Schutz, sondern nur toter Code (Hans-Massstab 2026-10-23).
        if (!RELEVANT_TOOLS.has(tool)) return;
        const args = (output && output.args) || {};
        const cwd = (ctx && (ctx.directory || ctx.worktree)) || process.cwd();
        const payload = JSON.stringify({ tool, args, cwd });

        let lastErr = null;
        for (const py of pickPython()) {
          try {
            execFileSync(py, [ADAPTER_PATH], {
              input: payload,
              encoding: "utf-8",
              timeout: 5000,
              windowsHide: true,
            });
            return; // exit 0 = ALLOW
          } catch (e) {
            if (e && typeof e.status === "number" && e.status === 2) {
              // Echter DENY-Entscheid des Python-Kerns -> hart blocken (kein fail-open hier).
              const stderrText = (e.stderr && e.stderr.toString && e.stderr.toString()) || "";
              const reason = stderrText.trim() || "KS-Gate: Aktion blockiert (Grund nicht lesbar).";
              throw new KsGateDenyError(reason);
            }
            // Python-Interpreter selbst nicht gefunden/aufrufbar (ENOENT) -> naechsten Kandidaten
            // probieren; jeder ANDERE Subprozess-Fehler -> fail-open (Adapter-eigener Absturz).
            lastErr = e;
            if (e && e.code === "ENOENT") continue;
            return; // fail-open: Adapter-Aufruf selbst kaputt, nicht der Kern-Entscheid
          }
        }
        // Kein Python-Interpreter gefunden -> fail-open (still, kein Log-Spam pro Tool-Call).
        void lastErr;
        return;
      } catch (err) {
        // NUR ein absichtlicher KsGateDenyError (echter Kern-DENY) wird weitergereicht -> der
        // Zug wird geblockt. JEDER andere Fehler (ctx-Zugriff, JSON.stringify, Proxy-Wurf, ...)
        // ist ein EIGENER Absturz des JS-Wrappers -> fail-open (still durchlassen).
        if (err instanceof KsGateDenyError) throw err;
      }
    },
  };
};
