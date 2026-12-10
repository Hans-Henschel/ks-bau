// Kalter Stern — OpenCode-Kontext-Melder (W-RG-9; bis dahin ks_selbstlauf_melder.js aus
// SYS-SELBSTLAUF-01 W-SELBSTLAUF-0 Etappe 4). Eigenes Plugin, NICHT ks_disziplin_reminder.js (dessen INERT-Auflage
// gilt nur für jene Datei, tests/test_oc_disziplin_reminder.py:89-95).
//
// Zweck: einem laufenden OpenCode-Set bei Erreichen der Kontext-Schwellen
// GENAU EINE Fuellstands-Zeile geben (Kern „Kontext-Füllstand“, Halt 7)
// (Melde-Schwelle bzw. Halte-Schwelle, je Schwelle getrennt). Der
// Melder HAELT NICHTS AN (Bauplan „Kein Blockieren"): kein decision, kein exit,
// keine Sperre im Host. E7.12g: jede Messung geht zusaetzlich an den Versand-Kern.
//
// Eine Quelle fuer Schwellen und Kennung: KEIN Nachbau der Pfad-Logik aus
// scripts/wurzeln.py, KEINE zweite Schwellen-Tabelle hier. Der Kindprozess
// `python scripts/kontext_fuellstand.py --schwellen --json --cwd <verzeichnis>`
// liefert `melden`, `halten` (Konstanten dort) und die Kennung (Set oder `ticket-<nr>`)
// aus einer Hand. Fehlt die Kennung (kein Set-Ort), schweigt der Melder: an diesem Aufruf keine Zeile.
// Faellt der Abruf aus, ist die Ausgabe ungueltig oder fehlt die Halte-Schwelle, meldet er das LAUT
// (eine Fehlerzeile je Fehlerlauf, nie eine Ersatz-Zahl).
//
// Mess-Befund der Etappe-1-Probe (plan/_runtime/W0_oc_probe.log, Bau-Lauf mit
// openai/gpt-6.1-sol am 2026-10-07): `input.model.limit.context` kommt im Hook an
// (Wert 1.050.000); `message.part.updated` mit Teil-Typ `step-finish` traegt
// `tokens.input|output|reasoning|cache.read|cache.write`, die Summe
// `input + cache.read + cache.write` waechst plausibel (24.129 -> 67.554).
// VORBEHALT (im Bauplan ausdruecklich verlangt): es gibt in OpenCode keine
// zweite Quelle, gegen die die Summe als „Kontextgroesse" geprueft werden konnte;
// `session.compacted` trat im Probe-Lauf NICHT auf. Beides bleibt offen.
//
// Version: Plugin-Paket 1.18.10 gegen gepinnte CLI 1.18.2 (.opencode/plugins/PIN).
// Benutzt werden nur Felder, die die Probe zur Laufzeit belegt hat oder die in
// den Typen stehen (dist/index.d.ts:265-270, types.gen.d.ts:282-299,419-424,
// 1323-1326).
//
// Schweigen: Unter-Sitzung (`KS_OC_SITZUNG_ART=sub` ODER Eltern-Verweis am
// Sitzungs-Objekt, Muster ks_session_title.js:48-54) · Umgebungs-Marke
// `KS_SELBSTLAUF_STILL=1` (setzt der Kind-Lauf-Weg fuer Fremd-CLI) · kein Set
// bestimmbar (keine Kennung). Abruf-Fehler, ungueltige Antwort und fehlende Schwelle schweigen NICHT
// (laute Fehlerzeile). Fail-open bleibt: kein Fehler stoert oder blockiert den Lauf.
//
// Nie: die Provider-Liste ueber den Client abrufen (kann einen API-Schluessel
// tragen) · Nachrichten-Inhalte/Prompts/Umgebungs-Werte loggen. Kein Log im
// Normalbetrieb.
//
// Selbsttest: tests/test_oc_kontext_melder.py.

import { execFile } from "node:child_process";
import { fileURLToPath } from "node:url";

// Pfad relativ zu DIESER Datei: <projekt>/.opencode/plugins/ -> <projekt>/scripts/.
const KS_SKRIPT = fileURLToPath(
  new URL("../../scripts/kontext_fuellstand.py", import.meta.url),
);

// Python-Aufruf wie in den KS-Skript-Doku-Beispielen und wie ks_session_title.js.
const KS_PYTHON = "python";
const KS_NACHZUG = fileURLToPath(new URL("../../scripts/nachzug.py", import.meta.url));

// Zeitgrenze je Kindprozess. Wert 5000 ms. Quelle: gemessen 2026-10-08 in dieser
// Welle (`zeigen --json --cwd <worktree>` 122–373 ms, n=3, Windows) — rund das
// 13-fache des schlechtesten Messwerts. Konsequenz: ein haengender Python-Lauf
// haelt eine Modell-Anfrage bis zu 5 s auf; danach meldet der Melder laut
// „Schwellen nicht lesbar (Zeitueberschreitung)“, ohne Ersatz-Zahl.
const KS_AUSKUNFT_TIMEOUT_MS = 5000;

// Kurzer Zwischenspeicher der Auskunft je Sitzung. Wert 3000 ms. Quelle: der
// gemessene Kindprozess-Aufruf ist mit ~120–373 ms je Modell-Anfrage messbar
// teuer; 3 s deckeln das auf hoechstens einen Aufruf je ~3 s. Konsequenz: unveraendert
// seit W-SELBSTLAUF-0; die Werte selbst aendern sich nur ueber ein Ticket.
const KS_AUSKUNFT_CACHE_MS = 3000;

// Nur benannte Test-/Betriebs-Naehte (Wert bleibt sonst die Konstante oben).
const KS_CACHE_ENV = "KS_SELBSTLAUF_MELDER_CACHE_MS";
const KS_TIMEOUT_ENV = "KS_SELBSTLAUF_MELDER_TIMEOUT_MS";

const KS_STILL_ENV = "KS_SELBSTLAUF_STILL";
const KS_SUB_ENV = "KS_OC_SITZUNG_ART";

function ksZahlAusEnv(name, vorgabe) {
  const roh = process.env[name];
  if (roh === undefined || roh === null || String(roh).trim() === "") return vorgabe;
  const zahl = Number(roh);
  return Number.isFinite(zahl) && zahl >= 0 ? zahl : vorgabe;
}

// EIN Kindprozess-Aufruf; liefert {kennung, melden, halten}, {fehler[, kennung]} oder null
// (kein Set-Ort: keine Kennung bestimmbar -> schweigen, nie raten). Scheitert der Abruf oder ist die
// Ausgabe ungueltig, kommt {fehler: Grund}: der Melder meldet das laut, nie eine Ersatz-Zahl.
function ksAuskunft(directory, timeoutMs) {
  return new Promise((aufloesen) => {
    execFile(
      KS_PYTHON,
      [KS_SKRIPT, "--schwellen", "--json", "--cwd", String(directory)],
      { timeout: timeoutMs, windowsHide: true, encoding: "utf8" },
      (fehler, stdout) => {
        if (fehler) {
          const grund = fehler.killed ? "Zeitueberschreitung" : String(fehler.message || fehler).split("\n")[0].slice(0, 120);
          aufloesen({ fehler: "Kindprozess scheiterte: " + grund });
          return;
        }
        let daten;
        try {
          daten = JSON.parse(String(stdout || "").trim());
        } catch (_e) {
          aufloesen({ fehler: "Ausgabe ist kein gueltiges JSON" });
          return;
        }
        if (!daten || typeof daten !== "object") {
          aufloesen({ fehler: "Ausgabe hat keine Objekt-Form" });
          return;
        }
        // Keine bestimmbare Kennung -> schweigen, nie raten.
        if (typeof daten.kennung !== "string" || daten.kennung === "") {
          aufloesen(null);
          return;
        }
        // Keine Ersatz-Zahl in JavaScript: fehlt die Halte-Schwelle, laute Zeile statt Fuellstands-Zeile.
        const halten = Number.isFinite(daten.halten) ? daten.halten : null;
        const melden = Number.isFinite(daten.melden) ? daten.melden : null;
        if (halten === null) {
          aufloesen({ kennung: daten.kennung, fehler: "Schwelle halten fehlt oder ist ungueltig" });
          return;
        }
        aufloesen({ kennung: daten.kennung, melden, halten });
      },
    );
  });
}

export const KsKontextMelder = async (ctx) => {
  // Defensiv (Muster ks_disziplin_reminder.js Fix 1): Factory wirft nie, auch
  // wenn ctx undefined/null ist oder ein Getter wirft.
  const sicher = ctx && typeof ctx === "object" ? ctx : {};
  let directory = "";
  let client = null;
  try {
    directory = typeof sicher.directory === "string" ? sicher.directory : "";
  } catch (_e) {
    directory = "";
  }
  try {
    client = sicher.client || null;
  } catch (_e) {
    client = null;
  }
  if (!directory) {
    try {
      directory = typeof sicher.worktree === "string" ? sicher.worktree : "";
    } catch (_e) {
      directory = "";
    }
  }

  // Merkzustand je Sitzung im Speicher des Plugins (keine Datei, kein Log).
  const auskunft = new Map(); // sessionID -> {zeit, wert} (Cache)
  const sub = new Map();      // sessionID -> ist Unter-Sitzung
  const tokens = new Map();      // sessionID -> letzte step-finish-Summe
  const meldeMarkiert = new Map(); // sessionID -> Melde-Schwelle bereits gemeldet
  const halteMarkiert = new Map(); // sessionID -> Halte-Schwelle bereits gemeldet
  const fehlerMarkiert = new Map(); // sessionID -> Abruf-Fehler bereits gemeldet (eine Zeile je Fehlerlauf)
  const versandFehler = new Map(); // nur auszugebende Fehler, KEIN Versand-Merker

  function kernMessen(sessionID, wert, fenster, prozent, gemessen) {
    // E7.12g: kein Messpunkt ausgelassen, auch bei laufendem Vorgänger; nicht abwarten.
    // Keine weitere Stoppuhr: Kern begrenzt Sperre auf 4 s und Versand auf 3 s (M48 offen).
    // Node-Standardpuffer 1 MiB explizit: Überschreitung wird als Fehler sichtbar.
    const kind = execFile(KS_PYTHON, [KS_NACHZUG, "--fuellstand", "--werkzeug", "opencode",
      "--tokens", String(wert), "--fenster", String(fenster), "--prozent", String(prozent),
      "--gemessen", String(gemessen), "--sitzung", sessionID, "--cwd", directory],
    { windowsHide: true, encoding: "utf8", maxBuffer: 1024 * 1024,
      env: { ...process.env, PYTHONIOENCODING: "utf-8" } }, (fehler, _stdout, stderr) => {
      if (fehler || stderr?.trim()) {
        const text = "Kontext: " + (stderr?.trim() || fehler.message);
        versandFehler.set(sessionID, text);
        process.stderr.write(text + "\n"); // Fehler sofort laut; zusätzlich nächste Modell-Anfrage
      }
    });
    kind.stdin?.end();
  }

  async function ksIstSub(sessionID) {
    if (process.env[KS_SUB_ENV] === "sub") return true;
    if (sub.has(sessionID)) return sub.get(sessionID);
    let ist = false;
    try {
      if (client && client.session && typeof client.session.get === "function") {
        const antwort = await client.session.get({
          path: { id: sessionID },
          query: { directory },
        });
        const eltern = antwort && antwort.data ? antwort.data.parentID : undefined;
        ist = typeof eltern === "string" && eltern !== "";
      }
    } catch (_e) {
      ist = false; // fail-open: ohne Eltern-Auskunft wie Router behandeln
    }
    sub.set(sessionID, ist);
    return ist;
  }

  async function ksAuskunftMitCache(sessionID) {
    const jetzt = Date.now();
    const eintrag = auskunft.get(sessionID);
    const cacheMs = ksZahlAusEnv(KS_CACHE_ENV, KS_AUSKUNFT_CACHE_MS);
    if (eintrag && (jetzt - eintrag.zeit) < cacheMs) {
      return eintrag.wert;
    }
    const wert = directory
      ? await ksAuskunft(directory, ksZahlAusEnv(KS_TIMEOUT_ENV, KS_AUSKUNFT_TIMEOUT_MS))
      : null;
    auskunft.set(sessionID, { zeit: jetzt, wert });
    return wert;
  }

  // Fuellstands-Zeile: genau einmal je Schwelle; Fenster aus
  // input.model.limit.context, Token aus dem letzten step-finish. Zwei
  // Schwellen, getrennt gemerkt (Bauplan: Hans kann `melden` und `halten`
  // spaeter ohne Welle trennen): erreicht der Anteil `melden` (nur wenn
  // melden < halten) und noch nicht `halten`, kommt die Melde-Zeile; bei
  // `halten` die Halte-Zeile. Gleichstand -> nur die
  // Halte-Zeile. Ruecksetzen: session.compacted und Fallen unter die
  // jeweilige Schwelle.
  function ksFuellstand(input, output, info) {
    const sessionID = input.sessionID;
    const model = input.model;
    const limit = model && model.limit ? model.limit : null;
    const fenster = limit && Number.isFinite(limit.context) ? limit.context : null;
    if (fenster === null || fenster <= 0) return;
    const wert = tokens.has(sessionID) ? tokens.get(sessionID) : null;
    if (wert === null || !Number.isFinite(wert) || wert <= 0) return;
    if (!Number.isFinite(info.halten)) return;
    const prozent = (wert / fenster) * 100;
    kernMessen(sessionID, wert, fenster, prozent, Date.now());
    const halteUeber = prozent >= info.halten;
    const meldeAktiv = Number.isFinite(info.melden) && info.melden < info.halten;
    const meldeUeber = meldeAktiv && !halteUeber && prozent >= info.melden;
    const halteVorher = halteMarkiert.get(sessionID) === true;
    const meldeVorher = meldeMarkiert.get(sessionID) === true;
    if (halteUeber && !halteVorher) {
      halteMarkiert.set(sessionID, true);
      output.system.push("Kontext " + info.kennung + ": " + wert + " von " + fenster
        + " (" + Math.round(prozent) + " %) - Schwelle erreicht, Halt an der "
        + "naechstmoeglichen Etappe");
    } else if (!halteUeber && halteVorher) {
      halteMarkiert.set(sessionID, false); // erneutes Melden bei neuer Ueberschreitung
    }
    if (meldeUeber && !meldeVorher) {
      meldeMarkiert.set(sessionID, true);
      output.system.push("Kontext " + info.kennung + ": " + wert + " von " + fenster
        + " (" + Math.round(prozent) + " %) - Melde-Schwelle erreicht");
    } else if (!meldeUeber && meldeVorher) {
      meldeMarkiert.set(sessionID, false); // erneutes Melden bei neuer Ueberschreitung
    }
  }

  return {
    async dispose() {
      auskunft.clear();
      sub.clear();
      tokens.clear();
      meldeMarkiert.clear();
      halteMarkiert.clear();
      fehlerMarkiert.clear();
      versandFehler.clear();
    },
    "experimental.chat.system.transform": async (input, output) => {
      try {
        if (!output || !Array.isArray(output.system)) return;
        if (process.env[KS_STILL_ENV] === "1") return;
        if (!input || typeof input.sessionID !== "string" || input.sessionID === "") {
          return;
        }
        if (await ksIstSub(input.sessionID)) return;
        if (versandFehler.has(input.sessionID)) {
          output.system.push(versandFehler.get(input.sessionID));
          versandFehler.delete(input.sessionID);
        }
        const info = await ksAuskunftMitCache(input.sessionID);
        if (!info) return;
        if (info.fehler) {
          // Laut statt still: ohne Schwellen kann die Halte-Warnung ausbleiben.
          if (fehlerMarkiert.get(input.sessionID) !== true) {
            fehlerMarkiert.set(input.sessionID, true);
            output.system.push("Kontext " + (info.kennung || "<unbekannt>") + ": Schwellen nicht lesbar ("
              + info.fehler + ") - Fuellstand selbst messen: python scripts/kontext_fuellstand.py");
          }
          return;
        }
        fehlerMarkiert.set(input.sessionID, false);
        ksFuellstand(input, output, info);
      } catch (_e) {
        // FAIL-OPEN: nie werfen, nie blockieren.
      }
    },
    async event({ event }) {
      try {
        if (!event || typeof event.type !== "string") return;
        if (event.type === "message.part.updated") {
          const part = event.properties ? event.properties.part : null;
          if (!part || part.type !== "step-finish") return;
          const sessionID = part.sessionID;
          if (typeof sessionID !== "string" || sessionID === "") return;
          const t = part.tokens;
          const c = t ? t.cache : null;
          const operanden = [
            t ? t.input : undefined,
            c ? c.read : undefined,
            c ? c.write : undefined,
          ];
          if (!operanden.every((v) => Number.isFinite(v))) return;
          tokens.set(sessionID, operanden.reduce((sum, v) => sum + v, 0));
          return;
        }
        if (event.type === "session.compacted") {
          const sessionID = event.properties ? event.properties.sessionID : null;
          if (typeof sessionID === "string" && sessionID) {
            tokens.delete(sessionID);
            meldeMarkiert.delete(sessionID);
            halteMarkiert.delete(sessionID);
          }
          return;
        }
        if (event.type === "session.created" || event.type === "session.updated") {
          const info = event.properties ? event.properties.info : null;
          const id = info ? info.id : null;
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
};
