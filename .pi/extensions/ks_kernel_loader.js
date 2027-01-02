// Kalter Stern — Pi-Set-Lader (W-PI-1B-EF-ENTWURF, Ef1; W-KERNUMBAU-4: Kern-Anhang entfällt; W-RG-9: Stellung entfällt).
// Ort: <repo>/.pi/extensions/ks_kernel_loader.js
//
// Auftrag: Pi nennt in JEDEM Run die aktuelle Kennung (Set oder `ticket-<nr>`).
// Den Kern (AGENTS.md) lädt Pi selbst nativ als Kontextdatei (Praxisbeleg P4, Akte
// MEMO_SYS-KERNUMBAU-01); dieser Lader hängt ihn deshalb NICHT mehr an (sonst doppelt im Prompt).
//
// Set-Bezug (PI-A4 „Pi startet im richtigen Set“): EINE Zeile je Run, in jedem Run —
//   `python scripts/kontext_fuellstand.py --schwellen --json --cwd <repoStamm>`, Feld `kennung` (dieselbe Quelle wie am
//   OC-Kontext-Melder ks_kontext_melder.js; gemessene Laufzeit des alten Aufrufs 122–373 ms, neu in E2 messen). Pfad-Nachbau
//   der Set-/Worktree-Logik ist ausdrücklich NICHT hier (OC-Doktrin ks_kontext_melder.js, Kopf).
//   Grund (PI-A4-Ursache): Pi baut den systemPrompt je Run neu aus der Basis
//   (pi-coding-agent/dist/core/agent-session.js:1370-1380,1481-1524); eine nur im ersten Run
//   angehängte Zeile fehlt ab Run 2. Deshalb kein Merker je Prozess; --continue und jeder
//   Folge-Run bekommen die Zeile ohne Sonderfall. Kein Zwischenspeicher: die Auskunft kostet je
//   Run ~0,19 s (Messung Brief; Attrappe 96–130 ms), ein Cache brächte eine veraltbare Kennung.
//
// Repo-Stamm: erster Vorfahr mit AGENTS.md UND scripts/wurzeln.py — ein fremdes Repo mit
// eigener AGENTS.md gilt damit nicht als KS-Stamm. Ohne Stamm schweigt der Lader.
// Der Lader blockiert NIE (kein { block }). Nur die Kennungs-Auskunft schweigt bei Ausfall
// (Melder-Doktrin wie am Claude-/OC-Kanal).
//
// Werte (keine stillen Limits — Wert · Quelle · Konsequenz):
//   zeigen-Subprozess: 5000 ms — Quelle OC-Melder-Messung (122–373 ms, n=3, rund 13-facher Puffer),
//   identisch zur OC-Konstante KS_AUSKUNFT_TIMEOUT_MS (ks_kontext_melder.js).
//   Konsequenz: keine Kennungs-Auskunft bei Zeitüberschreitung; APPEND_SYSTEM untersagt dann Bau.
//   Stamm-Suche: bis zur Dateisystem-Wurzel, keine künstliche Tiefengrenze (Auftrag Punkt 3).
//
// Kein Geheimnis-Kontakt: nur der zeigen-Aufruf und Existenzprüfungen. Keine Nachrichten-Inhalte geloggt.

import { execFile } from "node:child_process";
import * as fs from "node:fs";
import * as path from "node:path";

const AUSKUNFT_TIMEOUT_MS = 5000;
const KS_PYTHON = "python"; // wie .opencode/plugins/ks_kontext_melder.js
const KS_SKRIPT_REL = path.join("scripts", "kontext_fuellstand.py");
const KS_STAMM_MARKE = path.join("scripts", "wurzeln.py"); // Repo-Stamm-Marke (W-RG-9)

function repoStammAb(cwd) {
  let ort = path.resolve(cwd);
  while (true) {
    if (fs.existsSync(path.join(ort, "AGENTS.md")) && fs.existsSync(path.join(ort, KS_STAMM_MARKE))) return ort;
    const eltern = path.dirname(ort);
    if (eltern === ort) return null;
    ort = eltern;
  }
}

// EINE Auskunft: liefert { kennung } oder null (still). Keine geratenen Werte.
function auskunft(cwd, fertig) {
  const skript = path.join(cwd, KS_SKRIPT_REL);
  execFile(
    KS_PYTHON,
    [skript, "--schwellen", "--json", "--cwd", String(cwd)],
    { cwd, timeout: AUSKUNFT_TIMEOUT_MS, windowsHide: true, encoding: "utf8" },
    (fehler, stdout) => {
      if (fehler) return fertig(null);
      let daten;
      try {
        daten = JSON.parse(String(stdout || "").trim());
      } catch (_e) {
        return fertig(null);
      }
      if (!daten || typeof daten !== "object" || typeof daten.kennung !== "string" || daten.kennung === "") {
        return fertig(null);
      }
      fertig({ kennung: daten.kennung });
    },
  );
}

export default function ksKernelLoader(pi) {
  pi.on("before_agent_start", async (event, ctx) => {
    try {
      const cwd = (ctx && typeof ctx.cwd === "string" && ctx.cwd) || process.cwd();
      const repoStamm = repoStammAb(cwd);
      let zusatz = "";

      if (repoStamm !== null) {
        const info = await new Promise((resolve) => auskunft(repoStamm, resolve));
        if (info) {
          zusatz +=
            "KS-Set: " + info.kennung
            + " | Quelle: scripts/kontext_fuellstand.py --schwellen\n";
        }
      }

      if (zusatz === "") return undefined;
      return { systemPrompt: event.systemPrompt + "\n\n" + zusatz };
    } catch (_e) {
      return { systemPrompt: event.systemPrompt + "\n⚠ KS: Set-Lader-Fehler. Kein Bau, kein Edit; Grund im Hauptchat melden.\n" };
    }
  });
}
