// Kalter Stern — OpenCode Zug-Ende (Ticket #2982, E7.12b): Selbstanklage-Waechter,
// dann Marken-Pruefung und Meldung an den Mini. Nur Transport zu den unveraenderten
// Python-Kernen; die Erkennung liegt allein dort.
//
// Zug-Ende (Messung M27, OpenCode 1.19.6): `event` mit `session.idle`, properties nur
// {sessionID}. Gegenstueck zu `decision:block` ist `client.session.promptAsync` mit dem
// `reason`. In `opencode run` endet der Prozess nach `session.idle`; die Fortsetzung in
// TUI/Server belegt erst der Konsumenten-Lauf.
//
// Kette = Folge von `session.idle` einer Sitzung, bis ein Durchlauf ohne neuen Block
// endet. Je Waechter ein eigener Merker: er geht als `stop_hook_active` an seinen Kern,
// jeder Waechter blockt hoechstens einmal je Kette; am Kettenende werden beide geloescht.
//
// Schweigen: Unter-Sitzung (Eltern-Verweis ODER `KS_OC_SITZUNG_ART=sub`, wie
// ks_wieder.js). Alles andere, was die Pruefung verhindert, wird sichtbar gemeldet
// und blockt nicht.
//
// Selbsttest: tests/test_opencode_e712b_bericht.py.

import { execFile } from "node:child_process";
import { fileURLToPath } from "node:url";

// Pfad relativ zu DIESER Datei: <projekt>/.opencode/plugins/ -> <projekt>/.
const KS_WURZEL = fileURLToPath(new URL("../../", import.meta.url));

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

const KS_WAECHTER = [
  { name: "selbstanklage", skript: "scripts/hooks/selbstanklage_waechter.py", args: [] },
  { name: "bericht", skript: "scripts/nachzug.py", args: ["--bericht"] },
];

function ksFehlerText(fehler) {
  if (fehler && fehler.message) return String(fehler.message);
  if (fehler && fehler.data && fehler.data.message) return String(fehler.data.message);
  return JSON.stringify(fehler);
}

export const KsBericht = async (ctx) => {
  const client = ctx && ctx.client ? ctx.client : null;
  const directory = ctx && typeof ctx.directory === "string" ? ctx.directory : "";

  const merker = new Map();   // sessionID -> { selbstanklage, bericht }
  const laeufe = new Map();   // sessionID -> Promise des letzten Durchlaufs

  // Sichtbarer Hinweis auf drei Wegen: stderr (zuerst, synchron, haengt an keinem
  // Client), `client.app.log` (SDK sdk.gen.d.ts App.log, types.gen.d.ts AppLogData) und
  // `client.tui.showToast` (sdk.gen.d.ts Tui.showToast, TuiShowToastData). Scheitert ein
  // Client-Weg, steht auch das auf stderr.
  function hinweis(text) {
    console.error(text);
    const ausfall = (weg) => (fehler) => {
      console.error(`KS: Hinweis ueber ${weg} nicht zugestellt: ${ksFehlerText(fehler)}`);
    };
    const sende = (weg, aufruf) => {
      new Promise((aufloesen) => aufloesen(aufruf()))
        .then((antwort) => { if (antwort && antwort.error) ausfall(weg)(antwort.error); })
        .catch(ausfall(weg));
    };
    sende("app.log", () => client.app.log({
      body: { service: "ks_bericht", level: "warn", message: text },
      query: { directory },
    }));
    sende("tui.showToast", () => client.tui.showToast({
      body: { title: "KS", message: text, variant: "warning" },
      query: { directory },
    }));
  }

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

  // SDK-Antwort ist {data, error}; ein Fehler-Feld wird zum Wurf.
  async function sdk(name, aufruf) {
    const antwort = await aufruf();
    if (antwort && antwort.error) {
      throw new Error(`${name}: ${ksFehlerText(antwort.error)}`);
    }
    return antwort ? antwort.data : undefined;
  }

  // Ein Zug-Ende. Rueckgabe true = ein Block wurde als Weiterlauf uebergeben, die Kette
  // laeuft weiter; sonst ist sie zu Ende.
  async function durchlauf(sessionID) {
    const ziel = { path: { id: sessionID }, query: { directory } };
    const sitzung = await sdk("session.get", () => client.session.get(ziel));
    if (!sitzung) throw new Error("session.get ohne Sitzungs-Daten");
    // `session.idle` traegt kein parentID, darum die Abfrage.
    if (typeof sitzung.parentID === "string" && sitzung.parentID !== "") return false;

    const liste = await sdk("session.messages", () => client.session.messages(ziel));
    if (!Array.isArray(liste)) throw new Error("session.messages ohne Liste");
    // Nur die Antwort dieses Zugs: steht am Ende keine Assistant-Nachricht, waere jede
    // fruehere ein alter Bericht.
    const letzte = liste[liste.length - 1];
    if (letzte && letzte.info.role === "assistant" && letzte.info.error) {
      hinweis(`KS: Zug mit ${letzte.info.error.name} beendet; Waechter und Meldung uebersprungen.`);
      return false;
    }
    const text = letzte && letzte.info.role === "assistant"
      ? letzte.parts.filter((p) => p.type === "text").map((p) => p.text).join("\n")
      : "";
    if (!text.trim()) {
      hinweis("KS: Kein Assistant-Text am Zug-Ende; Waechter und Meldung uebersprungen.");
      return false;
    }

    const aktiv = merker.get(sessionID) || { selbstanklage: false, bericht: false };
    merker.set(sessionID, aktiv);
    for (const waechter of KS_WAECHTER) {
      const urteil = await kern(waechter, {
        cwd: directory,
        session_id: sessionID,
        last_assistant_message: text,
        stop_hook_active: aktiv[waechter.name],
      });
      if (urteil && urteil.decision === "block" && !aktiv[waechter.name]) {
        // Merker VOR dem Weiterlauf setzen: dessen Zug-Ende muss ihn sehen.
        aktiv[waechter.name] = true;
        await sdk("session.promptAsync", () => client.session.promptAsync({
          ...ziel,
          body: { parts: [{ type: "text", text: urteil.reason }] },
        }));
        return true;
      }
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

  return {
    async dispose() {
      merker.clear();
      laeufe.clear();
    },
    async event({ event }) {
      if (!event || event.type !== "session.idle") return;
      if (process.env[KS_SUB_ENV] === "sub") return;
      const sessionID = event.properties ? event.properties.sessionID : "";
      if (typeof sessionID !== "string" || !sessionID || !directory) {
        hinweis("KS: session.idle ohne sessionID oder Verzeichnis; Waechter und Meldung uebersprungen.");
        return;
      }
      // Durchlaeufe je Sitzung nacheinander, damit die Merker nie parallel gelesen werden.
      const lauf = (laeufe.get(sessionID) || Promise.resolve()).then(() => zugEnde(sessionID));
      laeufe.set(sessionID, lauf);
      await lauf;
    },
  };
};
