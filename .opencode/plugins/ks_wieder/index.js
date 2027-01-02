// Kalter Stern — OpenCode-Wiedereinstiegs-Zeile (SYS-DELEGATOR-START-01,
// W-WIEDEREINSTIEG-1, Etappe E5). Eigenes Plugin; ks_kontext_melder.js und
// ks_disziplin_reminder.js bleiben unberuehrt.
//
// Zweck: Die ERSTE Anfrage einer Haupt-Sitzung holt einmal
// `python scripts/ticket_sitzung.py wieder --kurz` (Kindprozess im Sitzungs-
// Verzeichnis). V2 session.hook("context") haengt den gemerkten Text bei
// JEDER Anfrage an (OpenCode baut den Systemtext je Anfrage neu). `session.compaction.ended`
// loescht den Merker; die naechste Anfrage holt neu. Unter-Sitzungen schweigen wie
// ks_kontext_melder.js (ksIstSub). Das Plugin aendert ausser `output.system.push`
// nichts und haelt nichts an.
//
// Schweigen: Unter-Sitzung (`KS_OC_SITZUNG_ART=sub` ODER Eltern-Verweis am
// Sitzungs-Objekt) · `KS_SELBSTLAUF_STILL=1` · Ausgabe `Wieder: kein Ticket-Ordner`
// (wie der Claude-Hook: ohne Ticket-Kennung keine Zeile) · Fehler, Zeitueberschreitung,
// leere Ausgabe oder andere erste Marke als `Wieder:` · fehlende sessionID,
// fehlendes `output.system`, fehlendes Verzeichnis. Fail-open.
//
// Ablaufsteuerung: je Sitzung GENAU EIN Eintrag `abruf = { gen, promise }`. Er wird
// synchron angelegt, BEVOR ein `await` laeuft (gleich nach den Eingangspruefungen);
// liegt einer mit der aktuellen Generation vor, wird er wiederverwendet. Die Promise
// macht den ganzen Ausloeser in einem Stueck (Unter-Sitzungs-Abfrage gegen die
// Gesamtfrist, dann Kindprozess mit der Restzeit), liefert `{ sub, text }` und wirft
// nie. Ein Fehlschlag (text null, auch Frist-Ablauf) bleibt gemerkt, weil der Eintrag
// stehen bleibt, bis `session.compaction.ended` die Generation erhoeht und ihn loescht. Ein
// alter Abruf schreibt nie in den Merker; der Hook prueft nach dem `await`, ob der
// Eintrag noch DERSELBE ist, sonst schweigt er. Eine Unter-Sitzungs-Marke `true` wird
// nie ueberschrieben und vor dem Push erneut geprueft.
//
// OpenCode 2.4.4: SDK-freies Verzeichnis-Plugin; V2 event.data, direkte
// ctx.session.get({sessionID})-Daten und SystemPart-Objekte. Compaction-Event
// typbelegt; realer Verdichtungs-Lauf bleibt ausserhalb des kurzen Effektlaufs.
//
// Nie: die Provider-Liste ueber den Client abrufen · Inhalte oder Umgebungs-Werte
// loggen. Kein Log im Normalbetrieb.
//
// Selbsttest: tests/test_oc_wieder.py.

import { subscribe } from "../../lib/events.js";
import { execFile } from "node:child_process";
import { fileURLToPath } from "node:url";

// Pfad relativ zu <projekt>/.opencode/plugins/ks_wieder/index.js.
const KS_SKRIPT = fileURLToPath(
  new URL("../../../scripts/ticket_sitzung.py", import.meta.url),
);

const KS_PYTHON = "python";

// Zeitgrenze fuer den Ausloeser GESAMT (Unter-Sitzungs-Abfrage plus Kindprozess,
// eine gemeinsame Frist je Abruf, nicht je Teilschritt). Wert 15000 ms. Quelle: Bauplan
// docs/vorhaben/bau-system/891-sys-delegator-start-01/BAUPLAN_SYS-DELEGATOR-START-01_W-WIEDEREINSTIEG-1.md
// B8 („Ausloeser gesamt: 15 s … Summe 13,1 s aufgerundet“). Konsequenz: die erste
// Anfrage einer Sitzung wartet hoechstens 15 s; danach kommt keine Zeile, und die
// Kern-Zeile greift, weil `Wieder:` fehlt.
const KS_WIEDER_TIMEOUT_MS = 15000;

// Nur benannte Test-/Betriebs-Naehte (ohne Env gelten Konstante bzw. echter Pfad).
const KS_TIMEOUT_ENV = "KS_WIEDER_TIMEOUT_MS";
const KS_SKRIPT_ENV = "KS_WIEDER_SKRIPT";

const KS_STILL_ENV = "KS_SELBSTLAUF_STILL";
const KS_SUB_ENV = "KS_OC_SITZUNG_ART";

const KS_MARKE = "Wieder:";
const KS_KEIN_TICKET = "Wieder: kein Ticket-Ordner";

function ksZahlAusEnv(name, vorgabe) {
  const roh = process.env[name];
  if (roh === undefined || roh === null || String(roh).trim() === "") return vorgabe;
  const zahl = Number(roh);
  return Number.isFinite(zahl) && zahl >= 0 ? zahl : vorgabe;
}

// EIN Kindprozess-Aufruf; liefert den Text oder null (still). Loest nie mit Fehler.
function ksHole(directory, restMs) {
  return new Promise((aufloesen) => {
    try {
      // Frist schon um: kein Aufruf.
      if (!(restMs > 0)) {
        aufloesen(null);
        return;
      }
      const ersatz = process.env[KS_SKRIPT_ENV];
      const skript = typeof ersatz === "string" && ersatz.trim() !== ""
        ? ersatz : KS_SKRIPT;
      execFile(
        KS_PYTHON,
        [skript, "wieder", "--kurz"],
        {
          cwd: String(directory),
          timeout: Math.max(1, Math.floor(restMs)),
          windowsHide: true,
          encoding: "utf8",
        },
        (fehler, stdout) => {
          if (fehler) {
            aufloesen(null);
            return;
          }
          const text = String(stdout || "").trim();
          if (text === "" || !text.startsWith(KS_MARKE)
            || text.startsWith(KS_KEIN_TICKET)) {
            aufloesen(null);
            return;
          }
          aufloesen(text);
        },
      );
    } catch (_e) {
      aufloesen(null);
    }
  });
}

export default { id: "ks-wieder", async setup(ctx) {
  // Defensiv: Factory wirft nie, auch wenn ctx undefined/null ist oder ein Getter wirft.
  const sicher = ctx && typeof ctx === "object" ? ctx : {};
  let directory = "";
  let client = null;
  try {
    directory = typeof sicher.location?.directory === "string" ? sicher.location.directory : "";
  } catch (_e) {
    directory = "";
  }
  try {
    client = sicher;
  } catch (_e) {
    client = null;
  }

  // Merkzustand je Sitzung im Speicher (keine Datei, kein Log).
  const abruf = new Map(); // sessionID -> { gen, promise } (genau ein Eintrag)
  const sub = new Map();   // sessionID -> ist Unter-Sitzung
  const gen = new Map();   // sessionID -> Generation (waechst bei session.compaction.ended)

  // Der ganze Ausloeser in einem Stueck; wirft nie.
  async function ksLauf(sessionID, frist) {
    let uhr = null;
    try {
      if (process.env[KS_SUB_ENV] === "sub" || sub.get(sessionID) === true) {
        return { sub: true, text: null };
      }
      if (!sub.has(sessionID)
        && client && client.session && typeof client.session.get === "function") {
        const ABLAUF = Symbol("frist");
        const antwort = await Promise.race([
          Promise.resolve(
            client.session.get({ sessionID }),
          ).catch(() => null),
          new Promise((aufloesen) => {
            uhr = setTimeout(() => aufloesen(ABLAUF), Math.max(1, frist - Date.now()));
          }),
        ]);
        if (antwort === ABLAUF) return { sub: false, text: null };
        const eltern = antwort?.parentID;
        const ist = typeof eltern === "string" && eltern !== "";
        // Eine bekannte Marke (Event waehrend der Abfrage) nie ueberschreiben.
        sub.set(sessionID, ist || sub.get(sessionID) === true);
      }
      if (sub.get(sessionID) === true) return { sub: true, text: null };
      const text = await ksHole(directory, frist - Date.now());
      return { sub: sub.get(sessionID) === true, text };
    } catch (_e) {
      return { sub: false, text: null };
    } finally {
      if (uhr) clearTimeout(uhr);
    }
  }

  const handlers = {
    async dispose() {
      abruf.clear();
      sub.clear();
      gen.clear();
    },
    context: async (input) => {
      const output = input;
      try {
        if (!output || !Array.isArray(output.system)) return;
        if (process.env[KS_STILL_ENV] === "1") return;
        if (!input || typeof input.sessionID !== "string" || input.sessionID === "") {
          return;
        }
        if (!directory) return;
        const sessionID = input.sessionID;
        // Eintrag synchron anlegen, BEVOR irgendein await laeuft.
        const aktuell = gen.get(sessionID) || 0;
        let eintrag = abruf.get(sessionID);
        if (!eintrag || eintrag.gen !== aktuell) {
          eintrag = { gen: aktuell, promise: null };
          // Eine Frist fuer den ganzen Ausloeser (KS_WIEDER_TIMEOUT_MS oben).
          const frist = Date.now() + ksZahlAusEnv(KS_TIMEOUT_ENV, KS_WIEDER_TIMEOUT_MS);
          abruf.set(sessionID, eintrag);
          eintrag.promise = ksLauf(sessionID, frist);
        }
        const ergebnis = await eintrag.promise;
        // Compact waehrend des Abrufs: Eintrag nicht mehr derselbe -> schweigen.
        if (abruf.get(sessionID) !== eintrag) return;
        if (sub.get(sessionID) === true || !ergebnis || ergebnis.sub) return;
        if (typeof ergebnis.text === "string" && ergebnis.text !== "") {
          output.system.push({ type: "text", text: ergebnis.text });
        }
      } catch (_e) {
        // FAIL-OPEN: nie werfen, nie blockieren.
      }
    },
    async event(event) {
      try {
        if (!event || typeof event.type !== "string") return;
        if (event.type === "session.compaction.ended") {
          const sessionID = event.data?.sessionID;
          if (typeof sessionID === "string" && sessionID) {
            gen.set(sessionID, (gen.get(sessionID) || 0) + 1);
            abruf.delete(sessionID);
          }
          return;
        }
        if (event.type === "session.created") {
          const info = event.data;
          const id = info?.sessionID;
          if (typeof id === "string" && id
            && typeof info.parentID === "string" && info.parentID !== "") {
            sub.set(id, true);
          }
        }
      } catch (_e) {
        // FAIL-OPEN: ein Event darf den Host nie werfen lassen.
      }
    },
  };
  ctx.session.hook("context", handlers.context);
  const stop = subscribe(ctx, handlers.event);
  return async () => { await stop(); await handlers.dispose(); };
} };
