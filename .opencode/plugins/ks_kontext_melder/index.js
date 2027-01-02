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
// OpenCode 2.4.4: SDK-freies Verzeichnis-Plugin. Messung R6 zeigt, dass
// session.step.ended per SSE erst NACH dem naechsten context-Hook eintreffen kann.
// Darum Tokens direkt aus ctx.session.context({sessionID}), letzte Assistant-
// Nachricht; Fenster aus ctx.model.list().data (nur Modellmetadaten, keine Provider).
// Summe input + cache.read + cache.write wie V1, real mit 2.4.4 belegt.
// Unabhaengige Zweitmessung der tatsaechlichen Prompt-Groesse bleibt offen.
// Beleg: MEMO_SYS-OPENCODE2-01_Messung-E2-Plugins-2.4.4.md, Runde 6.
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

import { subscribe } from "../../lib/events.js";
import { execFile } from "node:child_process";
import { fileURLToPath } from "node:url";

// Pfad relativ zu <projekt>/.opencode/plugins/ks_kontext_melder/index.js.
const KS_SKRIPT = fileURLToPath(
  new URL("../../../scripts/kontext_fuellstand.py", import.meta.url),
);

// Python-Aufruf wie in den KS-Skript-Doku-Beispielen und wie ks_session_title.js.
const KS_PYTHON = "python";
const KS_NACHZUG = fileURLToPath(new URL("../../../scripts/nachzug.py", import.meta.url));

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

export default { id: "ks-kontext-melder", async setup(ctx) {
  // Defensiv (Muster ks_disziplin_reminder.js Fix 1): Factory wirft nie, auch
  // wenn ctx undefined/null ist oder ein Getter wirft.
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

  // Merkzustand je Sitzung im Speicher des Plugins (keine Datei, kein Log).
  const auskunft = new Map(); // sessionID -> {zeit, wert} (Cache)
  const sub = new Map();      // sessionID -> ist Unter-Sitzung
  const tokens = new Map();      // sessionID -> letzte kanonische Token-Summe
  const meldeMarkiert = new Map(); // sessionID -> Melde-Schwelle bereits gemeldet
  const halteMarkiert = new Map(); // sessionID -> Halte-Schwelle bereits gemeldet
  const fehlerMarkiert = new Map(); // sessionID -> Abruf-Fehler bereits gemeldet (eine Zeile je Fehlerlauf)
  const versandFehler = new Map(); // nur auszugebende Fehler, KEIN Versand-Merker
  const fensterJe = new Map();     // sessionID -> zuletzt gemerktes Modell-Fenster (session.idle traegt kein Modell)
  // #4033 E7/E7b: gemeinsamer Speicher mit ks_bericht (ob beide im selben Host-Prozess laufen, ist
  // ungemessen: fehlt er dort, bleibt nur der Weg "naechste Anfrage"). Eintrag je Sitzung:
  // {text, zugestellt, lauf, prozent}; Zaehlerlogik und Schleifenschutz bleiben in nachzug.py.
  const hinweisSpeicher = (globalThis.__ksHinweis ??= new Map());

  // EIN nachzug-Aufruf; loest immer auf (nie ein Wurf). `timeoutMs` nur beim Zug-Ende (Restfrist).
  function nachzugLauf(args, timeoutMs, eingabe) {
    return new Promise((aufloesen) => {
      const optionen = { windowsHide: true, encoding: "utf8", maxBuffer: 1024 * 1024,
        env: { ...process.env, PYTHONIOENCODING: "utf-8" } };
      if (timeoutMs !== undefined) optionen.timeout = Math.max(1, Math.floor(timeoutMs));
      const kind = execFile(KS_PYTHON, [KS_NACHZUG, ...args], optionen, (fehler, stdout, stderr) => {
        aufloesen({ fehler, stdout: String(stdout || ""), stderr: String(stderr || "") });
      });
      kind.stdin?.end(eingabe);
    });
  }

  function messArgs(sessionID, wert, fenster, prozent, gemessen) {
    return ["--fuellstand", "--werkzeug", "opencode",
      "--tokens", String(wert), "--fenster", String(fenster), "--prozent", String(prozent),
      "--gemessen", String(gemessen), "--sitzung", sessionID, "--cwd", directory];
  }

  // Die Ausgabe des Kerns ist der Hinweistext (eine Textquelle: nachzug.py); Fehler bleiben laut.
  function ergebnisText(sessionID, { fehler, stdout, stderr }) {
    if (fehler || stderr.trim()) {
      const text = "Kontext: " + (stderr.trim() || fehler.message);
      versandFehler.set(sessionID, text);
      process.stderr.write(text + "\n"); // Fehler sofort laut; zusätzlich nächste Modell-Anfrage
    }
    return fehler ? "" : stdout.trim();
  }

  function kernMessen(sessionID, wert, fenster, prozent, gemessen) {
    // E7.12g: kein Messpunkt ausgelassen, auch bei laufendem Vorgänger; nicht abwarten.
    // Keine weitere Stoppuhr: Kern begrenzt Sperre auf 4 s und Versand auf 3 s (M48 offen).
    // Node-Standardpuffer 1 MiB explizit: Überschreitung wird als Fehler sichtbar.
    // #4033: stdout wird nicht mehr verworfen; ein Text wird je Sitzung gemerkt und bei der naechsten
    // Anfrage genau einmal ausgegeben (kein Warten im Anfrage-Weg).
    const eintrag = hinweisSpeicher.get(sessionID) || { text: "", zugestellt: false, lauf: null, prozent: 0 };
    hinweisSpeicher.set(sessionID, eintrag);
    // Audit #4033 Runde 5: der neueste vorhandene Text gewinnt (Lauf-Nummer); ein Lauf ohne Text loescht keinen.
    const nr = (eintrag.laufNr = (eintrag.laufNr || 0) + 1);
    const lauf = nachzugLauf(messArgs(sessionID, wert, fenster, prozent, gemessen))
      .then((antwort) => ergebnisText(sessionID, antwort))
      .then((text) => {
        if (eintrag.lauf === lauf) eintrag.lauf = null;
        if (text && nr > (eintrag.textNr || 0)) Object.assign(eintrag, { text, textNr: nr, zugestellt: false, weg: null, prozent });
        return text;
      });
    eintrag.lauf = lauf;
  }

  // Nur das Messprotokoll (`ereignis=zugestellt`); nie ein Wurf, Fehler laut.
  function zugestelltMelden(sessionID, weg) {
    nachzugLauf(["--zugestellt", "--werkzeug", "opencode", "--sitzung", sessionID, "--cwd", directory,
      "--weg", weg]).then(({ fehler, stderr }) => {
      if (fehler || stderr.trim()) process.stderr.write("Zustellung: " + (stderr.trim() || fehler.message) + "\n");
    });
  }

  // Zug-Ende (E7b): frische Messung aus dem letzten Messwert und dem gemerkten Fenster, auch unter der
  // Schwelle; die Restfrist kommt aus der Gesamtfrist des Aufrufers (ks_bericht). Liefert den Hinweistext oder "".
  // `letzteAntwort` (Audit #4033): geht als Hook-Eingabe an nachzug.py, damit dessen FERTIG-Schranke greift.
  hinweisSpeicher.messeFrisch = async (sessionID, _ctx, restMs, letzteAntwort) => {
    if (process.env[KS_STILL_ENV] === "1") return "";   // wie der Anfrageweg: stiller Lauf schweigt
    // V2: der Wert kommt kanonisch aus der letzten abgeschlossenen Antwort (nicht aus dem `context`-Zwischenstand,
    // der erst bei der naechsten Anfrage nachzieht); ein Lesefehler wirft nicht, das Zug-Ende bleibt fail-open.
    // Audit #4033 R7: dieselbe Uhr wie der Aufrufer (ks_bericht: globalThis.__ksZugEndeUhr); die Restfrist wird nach der
    // Kontextabfrage neu berechnet, bei verbrauchter Frist startet kein Messlauf mehr (er liefe verwaist weiter).
    const uhr = globalThis.__ksZugEndeUhr || { jetzt: () => Date.now() };
    const start = uhr.jetzt();
    let wert = null;
    try { wert = await tokensLesen(sessionID); } catch (e) {
      process.stderr.write("Kontext: Messung ausgefallen: " + String(e.message) + String.fromCharCode(10));
      return "";
    }
    const fenster = fensterJe.get(sessionID);
    if (!Number.isFinite(wert) || wert <= 0 || !Number.isFinite(fenster) || fenster <= 0) return "";
    const rest = restMs - (uhr.jetzt() - start);
    if (!(rest > 0)) {
      process.stderr.write("Kontext: Frist nach Kontextabfrage verbraucht" + String.fromCharCode(10));
      return "";
    }
    return ergebnisText(sessionID, await nachzugLauf(
      messArgs(sessionID, wert, fenster, (wert / fenster) * 100, Date.now()), rest,
      JSON.stringify({ last_assistant_message: String(letzteAntwort || "") })));
  };
  hinweisSpeicher.meldeZugestellt = (sessionID, weg) => zugestelltMelden(sessionID, weg);

  // Summe input + cache.read + cache.write der letzten Assistant-Nachricht (kanonisch, `ctx.session.context`); sonst null.
  async function tokensLesen(sessionID) {
    const messages = await ctx.session.context({ sessionID });
    const t = messages.filter((m) => m.type === "assistant").at(-1)?.tokens;
    const values = [t?.input, t?.cache?.read, t?.cache?.write];
    if (!values.every(Number.isFinite)) { tokens.delete(sessionID); return null; }
    const summe = values.reduce((a, b) => a + b, 0);
    tokens.set(sessionID, summe);
    return summe;
  }

  async function ksIstSub(sessionID) {
    if (process.env[KS_SUB_ENV] === "sub") return true;
    if (sub.has(sessionID)) return sub.get(sessionID);
    let ist = false;
    try {
      if (client && client.session && typeof client.session.get === "function") {
        const antwort = await client.session.get({ sessionID });
        const eltern = antwort?.parentID;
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
  // Modell-Metadaten limit.context, Tokens der letzten abgeschlossenen Antwort. Zwei
  // Schwellen, getrennt gemerkt (Bauplan: Hans kann `melden` und `halten`
  // spaeter ohne Welle trennen): erreicht der Anteil `melden` (nur wenn
  // melden < halten) und noch nicht `halten`, kommt die Melde-Zeile; bei
  // `halten` die Halte-Zeile. Gleichstand -> nur die
  // Halte-Zeile. Ruecksetzen: session.compaction.ended und Fallen unter die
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
      output.system.push({ type: "text", text: "Kontext " + info.kennung + ": " + wert + " von " + fenster
        + " (" + Math.round(prozent) + " %) - Schwelle erreicht" });   // #4033: die Anweisung kommt aus nachzug.py
    } else if (!halteUeber && halteVorher) {
      halteMarkiert.set(sessionID, false); // erneutes Melden bei neuer Ueberschreitung
    }
    if (meldeUeber && !meldeVorher) {
      meldeMarkiert.set(sessionID, true);
      output.system.push({ type: "text", text: "Kontext " + info.kennung + ": " + wert + " von " + fenster
        + " (" + Math.round(prozent) + " %) - Melde-Schwelle erreicht" });
    } else if (!meldeUeber && meldeVorher) {
      meldeMarkiert.set(sessionID, false); // erneutes Melden bei neuer Ueberschreitung
    }
  }

  const handlers = {
    async dispose() {
      auskunft.clear();
      sub.clear();
      tokens.clear();
      meldeMarkiert.clear();
      halteMarkiert.clear();
      fehlerMarkiert.clear();
      versandFehler.clear();
      fensterJe.clear();
    },
    context: async (input) => {
      const output = input;
      try {
        if (!output || !Array.isArray(output.system)) return;
        if (process.env[KS_STILL_ENV] === "1") return;
        if (!input || typeof input.sessionID !== "string" || input.sessionID === "") {
          return;
        }
        if (await ksIstSub(input.sessionID)) return;
        if (versandFehler.has(input.sessionID)) {
          output.system.push({ type: "text", text: versandFehler.get(input.sessionID) });
          versandFehler.delete(input.sessionID);
        }
        // #4033: ein noch nicht zugestellter Hinweistext aus nachzug.py geht genau einmal an die Sitzung.
        const wartend = hinweisSpeicher.get(input.sessionID);
        if (wartend && wartend.text && !wartend.zugestellt) {
          wartend.zugestellt = true;
          wartend.weg = "vor-anfrage";
          output.system.push({ type: "text", text: wartend.text });
          zugestelltMelden(input.sessionID, "vor-anfrage");
        }
        const info = await ksAuskunftMitCache(input.sessionID);
        if (!info) return;
        if (info.fehler) {
          // Laut statt still: ohne Schwellen kann die Halte-Warnung ausbleiben.
          if (fehlerMarkiert.get(input.sessionID) !== true) {
            fehlerMarkiert.set(input.sessionID, true);
            output.system.push({ type: "text", text: "Kontext " + (info.kennung || "<unbekannt>") + ": Schwellen nicht lesbar ("
              + info.fehler + ") - Fuellstand selbst messen: python scripts/kontext_fuellstand.py" });
          }
          return;
        }
        fehlerMarkiert.set(input.sessionID, false);
        // 2.4.4 ModelApi exposes list(), not get() (installed .d.ts).
        // Metadata only; never enumerate provider configuration/credentials.
        // SSE notifications can arrive AFTER the next context hook (live R6).
        // Read canonical completed messages here; never calculate from a stale SSE cache.
        await tokensLesen(input.sessionID);
        const models = await ctx.model.list();
        const model = models.data.find((m) => m.id === input.model.id
          && m.providerID === input.model.providerID);
        if (!model?.limit?.context) {
          output.system.push({ type: "text", text: "Kontext: Modellfenster nicht bestimmbar; Fuellstand selbst messen." });
          return;
        }
        fensterJe.set(input.sessionID, model.limit.context);
        ksFuellstand({ ...input, model }, output, info);
      } catch (error) {
        // V2 host/metadata boundary: fail-open but never silently lose the meter.
        process.stderr.write("Kontext: Messung ausgefallen: " + String(error.message) + "\n");
      }
    },
    async event(event) {
      try {
        if (!event || typeof event.type !== "string") return;
        if (event.type === "session.compaction.ended") {
          const sessionID = event.data?.sessionID;
          if (typeof sessionID === "string" && sessionID) {
            tokens.delete(sessionID);
            meldeMarkiert.delete(sessionID);
            halteMarkiert.delete(sessionID);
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
