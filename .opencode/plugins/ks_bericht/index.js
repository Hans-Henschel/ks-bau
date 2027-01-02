// Kalter Stern — OpenCode Zug-Ende (Ticket #2982, E7.12b): Selbstanklage-Waechter,
// dann Marken-Pruefung und Meldung an den Mini. Nur Transport zu den unveraenderten
// Python-Kernen; die Erkennung liegt allein dort.
//
// OpenCode 2.4.4: session.hook("experimental.idle") laeuft im run-Modus VOR
// Idle. ctx.session.context({sessionID}) liefert direkte Nachrichten, type/content.
// Ein Block wird via ctx.session.synthetic({sessionID,text}) im selben Lauf
// fortgesetzt. Realer Konsumenten-Lauf: MEMO_SYS-OPENCODE2-01_Messung-E2-Plugins-2.4.4.md, Runde 6.
//
// Kette = Folge von experimental.idle einer Sitzung, bis ein Durchlauf ohne neuen Block
// endet. Je Waechter ein eigener Merker: er geht als `stop_hook_active` an seinen Kern,
// jeder Waechter blockt hoechstens einmal je Kette; am Kettenende werden beide geloescht.
//
// Schweigen: Unter-Sitzung mit Eltern-Verweis. `KS_OC_SITZUNG_ART=sub` (#5594): ein
// Dienst vererbt die Marke auch an echte Chats, darum entscheidet der Bericht-Kern; er
// bekommt sie als Feld `oc_sitzung_art`. Selbstanklage-Waechter und Hinweis entfallen dann.
// Maschinen-Rollen: der Bericht-Kern entscheidet anhand der Rolle
// der letzten Antwort (agent_name); die Rollen-Menge liegt nur in oc_sitzung_art.py.
// Alles andere, was die Pruefung verhindert, wird sichtbar gemeldet und blockt nicht.
//
// Selbsttest: tests/test_opencode_e712b_bericht.py.

import { execFile } from "node:child_process";
import { fileURLToPath } from "node:url";

// Pfad relativ zu <projekt>/.opencode/plugins/ks_bericht/index.js.
const KS_WURZEL = fileURLToPath(new URL("../../../", import.meta.url));

const KS_PYTHON = "python";

// Wert 10000 ms je Kern-Aufruf. Quelle: `timeout: 10` der Claude-Stop-Hooks in
// `.claude/settings.json` (--bericht und Selbstanklage). Konsequenz: der Kindprozess
// wird beendet, sichtbarer Ausfall-Hinweis, kein Block.
const KS_TIMEOUT_MS = 10000;

// Wert 1 MiB je Ausgabe-Strom. Quelle: Node-Standard von execFile, wie
// .pi/extensions/ks_bericht.js. Konsequenz: Ueberschreitung ist ein sichtbarer
// Aufruf-Ausfall, kein Block.
const KS_MAX_BUFFER = 1024 * 1024;

const KS_SUB_ENV = "KS_OC_SITZUNG_ART";

// #4033 E7b: Gesamtfrist am Zug-Ende fuer Warten auf einen laufenden Messlauf UND die frische Messung, ab Eintritt
// in die Hinweis-Zustellung. Wert 9000 ms = HOOK_FRIST_SEKUNDEN in scripts/nachzug.py (der Kern beendet jeden
// Aufruf spaetestens nach 9 s; Hook-Timeout 10 s minus 1 s Reserve). Konsequenz: das Zug-Ende verzoegert sich um
// hoechstens 9 s; bei Ablauf eine laute Zeile, ein schon vorhandener Hinweistext wird trotzdem zugestellt.
const KS_ZUGENDE_WARTE_MS = 9000;
// Test-Naht (wie `KS_CACHE_ENV` im Melder): eine Uhr mit {jetzt(), warten(ms)}; sonst die echte.
const KS_ECHTE_UHR = { jetzt: () => Date.now(), warten: (ms) => new Promise((r) => setTimeout(r, ms)) };

const KS_WAECHTER = [
  { name: "selbstanklage", skript: "scripts/hooks/selbstanklage_waechter.py", args: [] },
  { name: "bericht", skript: "scripts/nachzug.py", args: ["--bericht"] },
];

function ksFehlerText(fehler) {
  if (fehler && fehler.message) return String(fehler.message);
  if (fehler && fehler.data && fehler.data.message) return String(fehler.data.message);
  return JSON.stringify(fehler);
}

export default { id: "ks-bericht", async setup(ctx) {
  const client = ctx;
  const directory = ctx.location.directory;

  const merker = new Map();   // sessionID -> { selbstanklage, bericht }
  const laeufe = new Map();   // sessionID -> Promise des letzten Durchlaufs

  // V2 server API has no app.log/Toast: stderr is the documented substitute.
  function hinweis(text) { console.error(text); }

  // EIN Kern-Aufruf; liefert das Urteil-Objekt oder null (durchgelassen bzw. Ausfall,
  // dieser dann mit Hinweis).
  function kern(waechter, daten) {
    const { skript, args } = waechter;
    return new Promise((aufloesen) => {
      const kind = execFile(
        KS_PYTHON,
        [KS_WURZEL + skript, ...args],
        {
          cwd: directory,
          timeout: KS_TIMEOUT_MS,
          maxBuffer: KS_MAX_BUFFER,
          windowsHide: true,
          encoding: "utf8",
          env: { ...process.env, PYTHONIOENCODING: "utf-8" },
        },
        (fehler, stdout, stderr) => {
          if (stderr.trim()) hinweis(stderr.trim());
          if (fehler) {
            const grund = fehler.killed
              ? `abgebrochen (Zeitlimit ${KS_TIMEOUT_MS} ms oder Ausgabe-Limit): ${fehler.message}`
              : fehler.message;
            hinweis(`KS: ${skript} ausgefallen: ${grund}; kein Block.`);
            aufloesen(null);
            return;
          }
          if (!stdout.trim()) { // Hook-Vertrag: leeres stdout laesst durch.
            aufloesen(null);
            return;
          }
          try {
            const urteil = JSON.parse(stdout);
            if (!urteil || typeof urteil !== "object") throw new Error("kein JSON-Objekt");
            if (urteil.decision === "block"
              && (typeof urteil.reason !== "string" || !urteil.reason.trim())) {
              throw new Error("Block ohne reason");
            }
            aufloesen(urteil);
          } catch (e) {
            hinweis(`KS: ${skript} ungueltige Hook-Ausgabe: ${e.message}; kein Block.`);
            aufloesen(null);
          }
        },
      );
      // Endet der Kern, bevor er gelesen hat, meldet der Schreib-Strom den Fehler.
      kind.stdin.on("error", (e) => {
        hinweis(`KS: ${skript} Eingabe nicht uebergeben: ${e.message}`);
      });
      kind.stdin.end(JSON.stringify(daten));
    });
  }

  // V2 Promise API returns direct data and rejects on errors.
  async function sdk(_name, aufruf) { return await aufruf(); }

  // #4033 E7b: der Hinweis des Kerns (nachzug.py, eine Textquelle) wird am Zug-Ende zugestellt, wenn er noch nicht vor
  // einer Anfrage ausgegeben wurde. Eine gemeinsame Gesamtfrist fuer das Warten auf einen laufenden Messlauf und die
  // frische Messung; ein schon vorhandener Text geht auch bei Fristablauf hinaus. Liefert den Text oder "".
  async function hinweisText(sessionID, letzteAntwort) {
    if (process.env.KS_SELBSTLAUF_STILL === "1") return "";   // stiller Lauf: auch kein gespeicherter Hinweis
    const speicher = globalThis.__ksHinweis;
    if (!speicher || typeof speicher.messeFrisch !== "function") return "";
    const uhr = globalThis.__ksZugEndeUhr || KS_ECHTE_UHR;
    const start = uhr.jetzt();
    const rest = () => Math.max(0, KS_ZUGENDE_WARTE_MS - (uhr.jetzt() - start));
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
      const t = await mitFrist(speicher.messeFrisch(sessionID, null, rest(), letzteAntwort));
      if (typeof t === "string") frisch = t;
    } else {
      abgelaufen = true;
    }
    if (abgelaufen) hinweis("KS: h7-Frist am Zug-Ende abgelaufen");
    // #4033 Audit Runde 3: FERTIG: am Zug-Ende (gleiche Schranke wie nachzug.py) - ein wartender Text wird verworfen, laut.
    if (/^[\s*_#>]*FERTIG\b/.test(letzteAntwort || "")) {
      if (wartend || frisch) {
        if (eintrag) eintrag.text = "";
        hinweis("KS: wartender Hinweis verworfen, die letzte Antwort meldet FERTIG:");
      }
      return "";
    }
    return frisch || wartend;   // ein anderer Stand der frischen Messung ersetzt den wartenden Text, nie zwei Texte
  }

  function hinweisZugestellt(sessionID, text) {
    const speicher = globalThis.__ksHinweis;
    const eintrag = speicher.get(sessionID) || { text: "", zugestellt: false, lauf: null, prozent: 0 };
    Object.assign(eintrag, { text, zugestellt: true, weg: "zug-ende" });   // je Ankunft einmal
    speicher.set(sessionID, eintrag);
    if (typeof speicher.meldeZugestellt === "function") speicher.meldeZugestellt(sessionID, "zug-ende");
  }

  // Ein Zug-Ende. Rueckgabe true = ein Block wurde als Weiterlauf uebergeben, die Kette
  // laeuft weiter; sonst ist sie zu Ende.
  async function durchlauf(sessionID) {
    const ziel = { sessionID };
    const sitzung = await sdk("session.get", () => client.session.get(ziel));
    if (!sitzung) throw new Error("session.get ohne Sitzungs-Daten");
    // experimental.idle traegt kein parentID, darum die Abfrage.
    if (typeof sitzung.parentID === "string" && sitzung.parentID !== "") return false;

    const liste = await sdk("session.context", () => client.session.context(ziel));
    if (!Array.isArray(liste)) throw new Error("session.context ohne Liste");
    // Nur die Antwort dieses Zugs: steht am Ende keine Assistant-Nachricht, waere jede
    // fruehere ein alter Bericht.
    const letzte = liste[liste.length - 1];
    if (letzte && letzte.type === "assistant" && letzte.error) {
      hinweis(`KS: Zug mit ${letzte.error.type} beendet; Waechter und Meldung uebersprungen.`);
      return false;
    }
    const text = letzte && letzte.type === "assistant"
      ? letzte.content.filter((p) => p.type === "text").map((p) => p.text).join("\n")
      : "";
    if (!text.trim()) {
      hinweis("KS: Kein Assistant-Text am Zug-Ende; Waechter und Meldung uebersprungen.");
      return false;
    }

    const rolle = letzte && typeof letzte.agent === "string" && letzte.agent ? letzte.agent : null;
    if (rolle === null) hinweis("KS: Sitzungs-Rolle fehlt an der Antwort; Meldung wie bisher.");

    const sub = process.env[KS_SUB_ENV] === "sub";
    const aktiv = merker.get(sessionID) || { selbstanklage: false, bericht: false };
    merker.set(sessionID, aktiv);
    for (const waechter of KS_WAECHTER) {
      if (sub && waechter.name !== "bericht") continue;
      const urteil = await kern(waechter, {
        cwd: directory,
        session_id: sessionID,
        last_assistant_message: text,
        ...(rolle === null ? {} : { agent_name: rolle }),
        ...(sub ? { oc_sitzung_art: "sub" } : {}),
        stop_hook_active: aktiv[waechter.name],
      });
      if (urteil && urteil.decision === "block" && !aktiv[waechter.name]) {
        // Merker VOR dem Weiterlauf setzen: dessen Zug-Ende muss ihn sehen.
        aktiv[waechter.name] = true;
        await sdk("session.synthetic", () => client.session.synthetic({
          ...ziel, text: urteil.reason,
        }));
        return true;
      }
    }
    // Hinweis erst nach der Schleife und nur ohne Block: nie zwei Weiterlaeufe in Folge (der Bericht-Block
    // verlangt "Marke zuerst", der Hinweis einen Neustart); zusammenfuehren waere widerspruechlich.
    const hinweisInhalt = sub ? "" : await hinweisText(sessionID, text);
    if (hinweisInhalt) {
      await sdk("session.synthetic", () => client.session.synthetic({ ...ziel, text: hinweisInhalt }));
      hinweisZugestellt(sessionID, hinweisInhalt);
      return true;
    }
    return false;
  }

  async function zugEnde(sessionID) {
    let weiter = false;
    try {
      weiter = await durchlauf(sessionID);
    } catch (e) {
      // Grenze zum Host: ein Event darf ihn nie werfen lassen; der Ausfall bleibt sichtbar.
      hinweis(`KS: Zug-Ende-Pruefung ausgefallen: ${ksFehlerText(e)}; kein Block.`);
    }
    if (!weiter) merker.delete(sessionID);
  }

  ctx.session.hook("experimental.idle", async (event) => {
      if (event.background?.length) return;
      const sessionID = event.sessionID;
      if (typeof sessionID !== "string" || !sessionID || !directory) {
        hinweis("KS: experimental.idle ohne sessionID oder Verzeichnis; Waechter und Meldung uebersprungen.");
        return;
      }
      // Durchlaeufe je Sitzung nacheinander, damit die Merker nie parallel gelesen werden.
      const lauf = (laeufe.get(sessionID) || Promise.resolve()).then(() => zugEnde(sessionID));
      laeufe.set(sessionID, lauf);
      await lauf;
  });
  return () => { merker.clear(); laeufe.clear(); };
} };
