// Kalter Stern — Pi-Wächter (W-PI-1B-EF-ENTWURF, Ef2a · Runde 1).
// Ort: <repo>/.pi/extensions/ks_gate.js
//
// Auftrag (Plan Z. 214): Wächter vor jedem Werkzeug-Aufruf schickt die Prüfung an denselben
// KS-Prüf-Kern wie am OpenCode-Kanal. Nur Transport — KEINE Erkennungslogik in JS
// (Klebecode-Ausnahme WFB-FVE-01).
//
// Anschluss (typsicher belegt an installiertem Pi 1.4.0):
//  * Ereignis `tool_call`, blockierbar: `return { block: true, reason }`
//    (dist/core/extensions/types.d.ts:979-984 Ereignis, :1089-1098 Result; Doku-Kopie
//    e0/m6_extensions_md_copy.md „tool_call can mutate input or block execution“;
//    Beispiel permission-gate.ts:27-28).
//  * ctx.cwd: types.d.ts:221. Input-Felder je Werkzeug: plan/_runtime/pi_entwurf/ef/abbildung.md Tab. 2.
//
// RUNDE-1-FIX (Einwand 1): Der Adapter liefert jetzt ein AUSDRÜCKLICHES Urteil als JSON auf
// stdout (`{"erlaubt": true|null-Feld}`). Dieses JS lässt NUR durch, wenn der Lauf mit
// Exit 0 endete UND das geparste Objekt `erlaubt === true` trägt. Ein blosser Exit 0 ohne
// verwertbares Urteil blockt (fail-closed). Jeder andere Fall blockt mit Grund.
//
// W-SPERRABRISS-E1A: Die Such-Werkzeuge `grep`, `find`, `ls` gehen NICHT mehr an den Adapter
// (Suchen sind frei, Hans-Entscheid 2026-10-24); geprüft werden nur noch Schreiben/Editieren
// (Hauptordner), die Shell (Hauptordner, Stash, Verwerfen) und `read` (Schlüssel-Dateien).
//
// Abweichung vom OpenCode-Fall-Verhalten, bewusst und laut: der OC-Plugin-JS-Wrapper ist
// fail-OPEN auf eigene JS-/Subprozess-Ausfälle (ks_gate_hook.js:18-22), weil dort drei weitere
// Kanäle liegen. Dieser Pi-Anschluss ist per Auftrag fail-CLOSED (Auftrag „Kein Fallback, der
// durchlässt“; plan/_runtime/pi_entwurf/ef/abbildung.md §6).

import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import * as pathmod from "node:path";

const RELEVANT_TOOLS = new Set(["write", "edit", "bash", "powershell", "read"]);
const PFAD_PFLICHT = new Set(["write", "edit", "read"]);   // pi-Schema verlangt hier `path`

// Adapter steht neben seinem OC-Pendant: <repo>/scripts/hooks/pi_gate_adapter.py.
// Relativ zu DIESER Datei verankert (dieselbe Verankerung wie ks_gate_hook.js:50-52) statt cwd.
const __dirname = pathmod.dirname(fileURLToPath(import.meta.url));
const ADAPTER_PATH = pathmod.join(__dirname, "..", "..", "scripts", "hooks", "pi_gate_adapter.py");

// Quelle: OC-Kanal ks_gate_hook.js:98; gesunder Aufruf ca. 0,1 s (2026-12-29).
const TIMEOUT_MS = 5000;
// Quelle: Plan #6048 Vertrag 1; ohne gueltiges Urteil erneut, insgesamt 5 + 20 = 25 s.
// Konsequenz: nach beiden Ausfaellen fail-closed, kein konfigurierbarer Durchlass.
const RETRY_TIMEOUT_MS = 20000;

function rufeAdapter(payload, timeout) {
  const start = performance.now();
  let stdout = "";
  let status = 0;
  let code = null;
  try {
    stdout = execFileSync("python", [ADAPTER_PATH], {
      input: payload, encoding: "utf-8", timeout, windowsHide: true,
    });
  } catch (e) {
    status = (e && typeof e.status === "number") ? e.status : -1;
    code = e && e.code;
    stdout = (e && e.stdout) ? e.stdout.toString() : "";
  }
  return { urteil: liesUrteil(stdout), status,
    diagnose: String(code || ("Exit " + status)) + ", " +
      Math.round(performance.now() - start) + " ms" };
}

function pickPayload(toolName, input, cwd) {
  // EIN Formular auf stdin, wie am OC-Kanal: {"tool","args","cwd"} — pi_gate_adapter.py versteht
  // genau dieselbe Nutzlast (kein zweites Schema). pi-Felder bleiben: write/path/content,
  // edit/path/edits, bash|powershell/command, read/path (Übersetzung passiert im Adapter).
  return JSON.stringify({
    tool: String(toolName || "").toLowerCase(),
    args: (input && typeof input === "object") ? input : {},
    cwd: String(cwd || ""),
  });
}

// Liest das Adapter-Urteil aus stdout: nur ein geparstes `{"erlaubt": true}` erlaubt.
function liesUrteil(stdout) {
  const text = String(stdout || "").trim();
  if (!text) return null;
  const letzte = text.split(/\r?\n/).filter((z) => z.trim() !== "").pop();
  try {
    const obj = JSON.parse(letzte);
    if (obj && typeof obj === "object" && obj.erlaubt === true) {
      return { erlaubt: true, grund: null };
    }
    if (obj && typeof obj === "object" && obj.erlaubt === false) {
      return { erlaubt: false, grund: typeof obj.grund === "string" ? obj.grund : "" };
    }
  } catch (_e) { /* unparsebar -> null -> blocken */ }
  return null;
}

export default function ksGate(pi) {
  pi.on("tool_call", async (event, ctx) => {
    let tool;
    try {
      tool = String(event.toolName || "").toLowerCase();
    } catch (_e) {
      tool = "";
    }
    if (!RELEVANT_TOOLS.has(tool)) return undefined;

    let cwd = process.cwd();
    try {
      if (ctx && typeof ctx.cwd === "string" && ctx.cwd) cwd = ctx.cwd;
    } catch (_e) { /* Fall-through auf process.cwd */ }

    const args = (event.input && typeof event.input === "object") ? event.input : {};
    // Datei-Werkzeuge ohne Pfad im Input: Ziel unbekannt → fail-closed blocken (P0-Doktrin
    // wie opencode_gate_adapter.py:237-246 für apply_patch).
    if (PFAD_PFLICHT.has(tool) && !(typeof args.path === "string" && args.path !== "")) {
      return { block: true, reason: "KS-Gate: Datei-Werkzeug ohne erkennbaren Pfad blockiert (fail-closed, P0)." };
    }
    // Feld-Erreichbarkeit benannt prüfen (kein stiller Codepfad):
    if ((tool === "bash" || tool === "powershell") && !(typeof args.command === "string")) {
      return { block: true, reason: "KS-Gate: Shell-Aufruf ohne 'command'-Feld — Ziel unbestimmbar, blockiert (fail-closed)." };
    }

    const payload = pickPayload(tool, args, cwd);
    const versuche = [rufeAdapter(payload, TIMEOUT_MS)];
    const erster = versuche[0];
    if (!(erster.urteil && (erster.urteil.erlaubt === false ||
          (erster.status === 0 && erster.urteil.erlaubt === true)))) {
      versuche.push(rufeAdapter(payload, RETRY_TIMEOUT_MS));
    }
    const { urteil, status } = versuche[versuche.length - 1];
    // Ausdrückliches Erlaubt-Urteil NUR bei Exit 0. Alles andere blockt, laut und mit Grund.
    if (status === 0 && urteil && urteil.erlaubt === true) {
      return undefined; // ALLOW
    }
    let reason;
    if (urteil && urteil.erlaubt === false) {
      reason = "KS-Pi-Wächter: " + (urteil.grund || "Prüfung verweigert (ohne lesbaren Grund)") ;
    } else {
      reason = "KS-GATE-AUSFALL " + versuche.map((v, i) =>
        "Versuch " + (i + 1) + ": " + v.diagnose).join("; ") +
        " — kein erfolgreiches Erlaubt-Urteil, blockiert (fail-closed).";
    }
    if (ctx && ctx.hasUI) {
      try { ctx.ui.notify("KS-Gate blockiert: " + reason, "warning"); } catch (_e) {}
    }
    return { block: true, reason };
  });
}
