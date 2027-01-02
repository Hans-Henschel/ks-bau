// E7.12c: Titel zur Laufzeit; Wieder-Zeile einmal pro Sitzung.
// Pi 1.4.0 runner.js:1129-1163 sammelt message unabhängig von systemPrompt.
// Daher erster before_agent_start statt einer Nachricht aus session_start:
// keine zusätzliche Modell-Anfrage, beide Lader-Ergebnisse bleiben erhalten.
import { readFileSync } from "node:fs";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import * as path from "node:path";

const ROOT = fileURLToPath(new URL("../../", import.meta.url));
// OC ks_wieder.js:55: 15 s; Ausfall sichtbar, kein Block, kein erneuter Abruf.
const WIEDER_TIMEOUT_MS = 15000;
// Node-Standard 1 MiB: bei Überschreitung sichtbarer Aufruf-Ausfall.
const MAX_BUFFER = 1024 * 1024;
const KOPF = "DISZIPLIN-KERN (Reaktivierung; verbindlich: AGENTS.md):";

function hinweis(ctx, text) {
  if (ctx?.ui?.notify) ctx.ui.notify(text, "warning");
  if (!ctx?.hasUI || !ctx?.ui?.notify) console.error(text);
}

export default function ksDisziplin(pi) {
  let wiederGeholt = false;
  pi.on("session_start", async () => { wiederGeholt = false; });
  pi.on("before_agent_start", async (_event, ctx) => {
    const teile = [];
    try {
      const titel = readFileSync(path.join(ROOT, "regeln/disziplin_kern_titel.txt"), "utf8")
        .split(/\r?\n/).filter((zeile) => zeile.trim() && !zeile.trimStart().startsWith("#"));
      // Dateivertrag: 6 Titel (SYS-06); fehlerhafte Quelle sichtbar überspringen. Dieselbe Zahl:
      // TITEL_ZAHL (agy_lifecycle_adapter.py), DISZIPLIN_TITEL_ERWARTET (papier_check.py).
      if (titel.length !== 6) throw new Error(`Erwartet: 6 Titel, erhalten: ${titel.length}`);
      teile.push(KOPF + "\n" + titel.join("\n"));
    } catch (e) {
      hinweis(ctx, `KS: Disziplin-Erinnerung übersprungen: ${e.message}`);
    }
    // Wie ks_wieder.js:61,186 und wieder_melder.py:78: Helfer ohne Wieder-Zeile.
    if (!wiederGeholt && process.env.KS_SELBSTLAUF_STILL !== "1") {
      wiederGeholt = true;
      const r = spawnSync("python", [path.join(ROOT, "scripts/ticket_sitzung.py"), "wieder", "--kurz"], {
        cwd: ctx.cwd, encoding: "utf8", timeout: WIEDER_TIMEOUT_MS,
        maxBuffer: MAX_BUFFER, windowsHide: true,
        env: { ...process.env, PYTHONIOENCODING: "utf-8" },
      });
      if (r.stderr?.trim()) hinweis(ctx, r.stderr.trim());
      if (r.error || r.status !== 0 || !r.stdout.trim()) {
        hinweis(ctx, `KS: Wieder-Auskunft ausgefallen: ${r.error?.message || `Exit ${r.status}, leere Ausgabe: ${!r.stdout?.trim()}`}`);
      } else if (!r.stdout.trim().startsWith("Wieder: kein Ticket-Ordner")) {
        teile.push(r.stdout.trim());
      }
    }
    if (teile.length) return {
      message: { customType: "ks_disziplin", content: teile.join("\n\n"), display: true },
    };
  });
}
