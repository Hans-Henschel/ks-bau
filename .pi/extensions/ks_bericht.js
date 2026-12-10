// E7.12c: Zug-Ende, nur Transport zu den unveränderten Python-Kernen.
// Pi 1.4.0 types.d.ts:748-805: agent_end ist nicht final; erst
// agent_before_settle kann mit custom_message + continue einen Weiterlauf fordern.
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import * as path from "node:path";

const ROOT = fileURLToPath(new URL("../../", import.meta.url));
// 10 s: .claude/settings.json Stop-Hooks timeout:10. Ausfall: sichtbar, kein Block.
const TIMEOUT_MS = 10000;
// Node-Standard 1 MiB explizit: Überschreitung ist ein sichtbarer Aufruf-Ausfall.
const MAX_BUFFER = 1024 * 1024;

function hinweis(ctx, text) {
  if (ctx?.ui?.notify) ctx.ui.notify(text, "warning");
  if (!ctx?.hasUI || !ctx?.ui?.notify) console.error(text);
}

function kern(ctx, skript, args, daten) {
  const r = spawnSync("python", [path.join(ROOT, skript), ...args], {
    cwd: ctx.cwd, input: JSON.stringify(daten), encoding: "utf8",
    timeout: TIMEOUT_MS, maxBuffer: MAX_BUFFER, windowsHide: true,
    env: { ...process.env, PYTHONIOENCODING: "utf-8" },
  });
  if (r.stderr?.trim()) hinweis(ctx, r.stderr.trim());
  if (r.error || r.status !== 0) {
    hinweis(ctx, `KS: ${skript} ausgefallen: ${r.error?.message || `Exit ${r.status}, Signal ${r.signal}`}; kein Block.`);
    return null;
  }
  if (!r.stdout.trim()) return null; // Hook-Vertrag: leeres stdout lässt durch.
  try {
    const urteil = JSON.parse(r.stdout);
    if (!urteil || typeof urteil !== "object") throw new Error("kein JSON-Objekt");
    if (urteil.decision === "block" && (typeof urteil.reason !== "string" || !urteil.reason.trim())) {
      throw new Error("Block ohne reason");
    }
    return urteil;
  } catch (e) {
    hinweis(ctx, `KS: ${skript} ungültige Hook-Ausgabe: ${e.message}; kein Block.`);
    return null;
  }
}

export default function ksBericht(pi) {
  let letzterText = "";
  const aktiv = { selbstanklage: false, bericht: false };
  pi.on("before_agent_start", async () => { letzterText = ""; });
  pi.on("agent_start", async () => { letzterText = ""; });
  pi.on("agent_end", async (event) => {
    // Nur die letzte Assistant-Antwort dieses Laufs, niemals alte Kontext-Züge.
    const letzte = [...event.messages].reverse().find((m) => m.role === "assistant");
    letzterText = typeof letzte?.content === "string" ? letzte.content
      : (letzte?.content || []).filter((c) => c.type === "text").map((c) => c.text).join("\n");
  });
  pi.on("agent_before_settle", async (event, ctx) => {
    if (event.outcome === "error" || event.outcome === "aborted") {
      hinweis(ctx, `KS: Zug ${event.outcome}; Wächter und Meldung übersprungen.`);
      return;
    }
    if (!letzterText.trim()) {
      hinweis(ctx, "KS: Kein Assistant-Text dieser Kette; Wächter und Meldung übersprungen.");
      return;
    }
    const daten = {
      cwd: ctx.cwd, session_id: ctx.sessionManager.getSessionId(),
      last_assistant_message: letzterText,
    };
    for (const [name, skript, args] of [
      ["selbstanklage", "scripts/hooks/selbstanklage_waechter.py", []],
      ["bericht", "scripts/nachzug.py", ["--bericht"]],
    ]) {
      const urteil = kern(ctx, skript, args, { ...daten, stop_hook_active: aktiv[name] });
      if (urteil?.decision === "block" && !aktiv[name]) {
        aktiv[name] = true;
        return {
          entries: [...(event.entries || []), { type: "custom_message", customType: "ks_" + name,
            content: urteil.reason, display: true }],
          continue: true,
        };
      }
    }
  });
  pi.on("agent_settled", async () => {
    aktiv.selbstanklage = false;
    aktiv.bericht = false;
    letzterText = ""; // auch bei aborted, kein Text aus der vorigen Kette
  });
}
