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

// #4033 E7b: Gesamtfrist am Zug-Ende fuer Warten auf einen laufenden Messlauf UND die frische Messung. Wert 9000 ms =
// HOOK_FRIST_SEKUNDEN in scripts/nachzug.py (Hook-Timeout 10 s minus 1 s Reserve). Konsequenz: das Zug-Ende verzoegert
// sich um hoechstens 9 s; bei Ablauf eine laute Zeile, ein schon vorhandener Hinweistext wird trotzdem zugestellt.
const ZUGENDE_WARTE_MS = 9000;
// Test-Naht: eine Uhr mit {jetzt(), warten(ms)}; sonst die echte.
const ECHTE_UHR = { jetzt: () => Date.now(), warten: (ms) => new Promise((r) => setTimeout(r, ms)) };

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

// Der Hinweis des Kerns (nachzug.py, eine Textquelle) am Zug-Ende, wenn er nicht schon vor einer Anfrage ausgegeben wurde.
// Liefert den Text oder "". Gemeinsame Gesamtfrist fuer Warten und frische Messung; ein vorhandener Text geht auch
// bei Fristablauf hinaus; nie zwei Texte (ein anderer Stand der frischen Messung ersetzt den wartenden).
async function hinweisText(ctx, sessionID, letzteAntwort) {
  if (process.env.KS_SELBSTLAUF_STILL === "1") return "";   // stiller Lauf: auch kein gespeicherter Hinweis
  const speicher = globalThis.__ksHinweis;
  if (!speicher || typeof speicher.messeFrisch !== "function") return "";
  const uhr = globalThis.__ksZugEndeUhr || ECHTE_UHR;
  const start = uhr.jetzt();
  const rest = () => Math.max(0, ZUGENDE_WARTE_MS - (uhr.jetzt() - start));
  const eintrag = speicher.get(sessionID);
  // #4033 Audit: auch nach einem vor der Anfrage zugestellten Hinweis wird frisch gemessen (E7b); der alte Text gilt
  // als zugestellt (kein `wartend`), ein neuer Stand wird nur zugestellt, wenn der Zaehler in nachzug.py es erlaubt.
  if (eintrag && eintrag.zugestellt === true && eintrag.weg === "vor-anfrage") eintrag.weg = null;
  let abgelaufen = false;
  const mitFrist = async (versprechen) => {
    const r = rest();
    if (r <= 0) { abgelaufen = true; return undefined; }
    const ende = Symbol("frist");
    const erg = await Promise.race([versprechen, uhr.warten(r).then(() => ende)]);
    if (erg === ende) { abgelaufen = true; return undefined; }
    return erg;
  };
  if (eintrag && eintrag.lauf) await mitFrist(eintrag.lauf);
  const wartend = eintrag && eintrag.text && !eintrag.zugestellt ? eintrag.text : "";
  let frisch = "";
  if (!abgelaufen && rest() > 0) {
    const t = await mitFrist(speicher.messeFrisch(sessionID, ctx, rest(), letzteAntwort));
    if (typeof t === "string") frisch = t;
  } else {
    abgelaufen = true;
  }
  if (abgelaufen) hinweis(ctx, "KS: h7-Frist am Zug-Ende abgelaufen");
  // #4033 Audit Runde 3: FERTIG: am Zug-Ende (gleiche Schranke wie nachzug.py) - ein wartender Text wird verworfen, laut.
  if (/^[\s*_#>]*FERTIG\b/.test(letzteAntwort || "")) {
    if (wartend || frisch) {
      if (eintrag) eintrag.text = "";
      hinweis(ctx, "KS: wartender Hinweis verworfen, die letzte Antwort meldet FERTIG:");
    }
    return "";
  }
  return frisch || wartend;
}

function hinweisZugestellt(ctx, sessionID, text) {
  const speicher = globalThis.__ksHinweis;
  const eintrag = speicher.get(sessionID) || { text: "", zugestellt: false, weg: null, lauf: null, prozent: 0 };
  Object.assign(eintrag, { text, zugestellt: true, weg: "zug-ende" });   // je Ankunft einmal
  speicher.set(sessionID, eintrag);
  if (typeof speicher.meldeZugestellt === "function") speicher.meldeZugestellt(sessionID, "zug-ende", ctx);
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
    // Hinweis erst nach der Schleife und nur ohne Block: nie zwei Rueckgaben `continue` in Folge (der Bericht-Block
    // verlangt „Marke zuerst“, der Hinweis einen Neustart); zusammenfuehren waere widerspruechlich.
    const sid = ctx.sessionManager.getSessionId();
    const text = await hinweisText(ctx, sid, letzterText);
    if (text) {
      hinweisZugestellt(ctx, sid, text);
      return {
        entries: [...(event.entries || []), { type: "custom_message", customType: "ks_hinweis",
          content: text, display: true }],
        continue: true,
      };
    }
  });
  pi.on("agent_settled", async () => {
    aktiv.selbstanklage = false;
    aktiv.bericht = false;
    letzterText = ""; // auch bei aborted, kein Text aus der vorigen Kette
  });
}
