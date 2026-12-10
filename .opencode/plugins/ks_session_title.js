// Kalter Stern — OpenCode Session-Titel NUR aus dem KS-Skript, SOFORT beim Start
// (W-OC-TITEL-SOFORT-1; Vorgänger: W-OC-ALLTAG-1, W-OC-TITEL-VOLLFORM-1).
//
// Neue Regel (Hans-Entscheid 2026-09-25, Bauplan §B3/E1+E6): Eine OpenCode-
// ROUTER-Sitzung bekommt beim session.created SOFORT genau den Wert aus der
// Brücke (scripts/session_label.py: `Set | Zeit [| Initiative]`) als Titel —
// kein Thema, kein Anhang, kein Warten auf OpenCodes Titel-Agent. Abweichende
// Titel (Agent-Erfindung, Hand-Rename) setzt der session.updated-Abgleich auf
// den Brückenwert zurück; session.idle bleibt gewöhnliche zweite Chance.
// SUB-Sitzungen werden NIE angefasst (H2): Sub-Art 1 trägt `parentID`
// (Kind-Sitzung einer Router-Sitzung), Sub-Art 2 trägt die Umgebungsvariable
// `KS_OC_SITZUNG_ART=sub` (Werkzeug-Lauf, gesetzt von scripts/oc_sitzung_art.py
// an jeder KS-Startstelle). Der Abgleich endet bei Sub VOR der Brücke.
//
// Weg: der vom Host gelieferte SDK-Client (v1-Argumentform, belegt lokal
// @opencode-ai/sdk types.gen.d.ts — Session.get/SessionUpdate), KEIN eigener
// Server, keine DB, kein TUI-Code, kein Bestandsscan beim Start, kein
// Timer/Polling/Sleep, kein LLM-Aufruf.
//
// Logging: der dokumentierte Plugin-Weg client.app.log (Q3-Doku) — nur
// Fehlfälle, OHNE Titel-/Prompt-Volltext.

import { execFile } from "node:child_process";
import { fileURLToPath } from "node:url";

// Die dünne Exposition des bestehenden Setlesers (Bauteil 3 derselben Welle).
// Pfad relativ zu DIESER Datei: <projekt>/.opencode/plugins/ → <projekt>/scripts/.
const KS_LABEL_SKRIPT = fileURLToPath(
  new URL("../../scripts/session_label.py", import.meta.url),
);

// Ausdrücklich gesetztes Limit (keine stillen Grenzen): 10 s pro Brücken-Lauf.
// Wert: großzügig gegen Prozessanlauf unter Windows; Quelle: Bau-Entscheid
// W-OC-ALLTAG-1. Konsequenz bei Überschreitung: Lauf wird abgebrochen, kein
// Rename, sichtbarer Log-Eintrag — kein Retry (Bauplan §3.2 Schritt 7).
const KS_BRIDGE_TIMEOUT_MS = 10000;

// Python-Aufruf wie in den KS-Skript-Doku-Beispielen („python scripts/…“).
const KS_BRIDGE_BEFEHL = "python";

// Router-Filter (W-OC-TITEL-SOFORT-1, E6, Hans H2): eine Sitzung ist Sub, wenn
// sie einen nicht-leeren Eltern-Verweis traegt (Sub-Art 1, SDK `Session.parentID`)
// ODER wenn ihr OpenCode-Prozess die KS-Sub-Marke traegt (Sub-Art 2,
// `KS_OC_SITZUNG_ART=sub`, gesetzt von scripts/oc_sitzung_art.py). Fail-Richtung
// (Bauplan §B3/E6): im Zweifel NICHT anfassen — nur der Router (kein parentID,
// keine Marke) bekommt den Skript-Titel; ein unbenannter Router zeigt „New
// session …“, ein faelschlich benannter Sub wuerde taeuschen.
function ksIstSub(session) {
  if (session && typeof session.parentID === "string"
    && session.parentID !== "") {
    return true;
  }
  return process.env.KS_OC_SITZUNG_ART === "sub";
}

// JS/Python-Brücke: GENAU EINE stdout-Zeile aus dem KS-Skript holen. Seit
// W-OC-TITEL-VOLLFORM-1 ruft sie DIE VOLLFORM (Bauplan §9): mit übergebener
// Sitzungs-Startzeit (Epoch-ms, session.time.created) über
//   --cwd <directory> --zeit-override <ISO-UTC>
// → `Set | Zeit [| Initiative]`; ohne endliche Zeit exakt der heutige
// --set-cwd-Aufruf (Rückfall = altes Verhalten, nur der Setname). Der Wert
// wird weiter 1:1 weitergereicht, inklusive „??“ und „main“ — Transport-
// Sanität (genau eine nicht-leere Zeile) ist Grenzvertrag dieser Brücke,
// keine Prüfung des WERTS: fail-soft (null = kein Rename).
function ksPraefixAusDirectory(sessionDirectory, startzeitMs) {
  const args = Number.isFinite(startzeitMs)
    ? [KS_LABEL_SKRIPT, "--cwd", String(sessionDirectory),
       "--zeit-override", new Date(startzeitMs).toISOString()]
    : [KS_LABEL_SKRIPT, "--set-cwd", String(sessionDirectory)];
  return new Promise((aufloesen) => {
    execFile(
      KS_BRIDGE_BEFEHL,
      args,
      { timeout: KS_BRIDGE_TIMEOUT_MS, windowsHide: true, encoding: "utf8" },
      (fehler, stdout, stderr) => {
        if (fehler) {
          // Sichtbar, aber ohne Titel-/Prompt-Volltext (stdout ist der Wert).
          aufloesen({ wert: null, grund: {
            art: "brueckenfehler",
            code: fehler.code === undefined ? null : fehler.code,
            signal: fehler.signal === undefined ? null : fehler.signal,
            stderrKurz: String(stderr || "").slice(0, 200),
          } });
          return;
        }
        const zeilen = String(stdout || "")
          .split(/\r?\n/)
          .map((z) => z.trim())
          .filter((z) => z !== "");
        if (zeilen.length !== 1) {
          aufloesen({ wert: null, grund: {
            art: zeilen.length === 0 ? "kein_wert" : "formbruch",
            zeilen: zeilen.length,
          } });
          return;
        }
        aufloesen({ wert: zeilen[0], grund: null });
      },
    );
  });
}

export const KsSessionTitle = async (ctx) => {
  // Lokale Buchführung je Session-ID: laufender Abgleich + „erneut prüfen“-
  // Merker (W-OC-TITEL-SOFORT-1: die Idle-Absicht-Buchführung entfällt mit
  // der Default-Schonung). Kein dauerhafter Bestand, keine zusätzlichen
  // Schlösser, keine Retry-Schleife.
  const laufende = new Map();
  const client = ctx && ctx.client ? ctx.client : null;
  const instanzDirectory = ctx && typeof ctx.directory === "string"
    ? ctx.directory
    : "";

  function ksLog(level, meldung, extra) {
    try {
      if (!client || typeof client.app === "undefined" || !client.app
        || typeof client.app.log !== "function") {
        return;
      }
      client.app.log({
        body: {
          service: "ks_session_title",
          level,
          message: meldung,
          extra: extra || {},
        },
      });
    } catch (_e) {
      // Logging darf nie werfen.
    }
  }

  // EIN Durchgang: frisch GET → Solltitel aus diesem Stand → PATCH nur bei
  // Ist≠Soll (Bauplan §B3/E1). Eventtitel dienen als Anlass, nie als
  // Schreibvorlage; maßgeblich ist data.directory der Session. Der `eintrag`-
  // Vergleich ist der Delete/Dispose-Stopp: wurde die Session gelöscht oder
  // dispose gerufen, bricht der laufende Durchgang an der nächsten Grenze ab —
  // kein spätes Write in eine gelöschte Session.
  async function ksEinDurchgang(sessionId, eintrag) {
    const gelesen = await client.session.get({
      path: { id: sessionId },
      query: { directory: instanzDirectory },
    });
    if (laufende.get(sessionId) !== eintrag) return;
    if (gelesen && gelesen.error) {
      ksLog("warn", "session get failed", {
        sessionId,
        fehler: String(gelesen.error && gelesen.error.message
          ? gelesen.error.message
          : gelesen.error).slice(0, 200),
      });
      return;
    }
    const session = gelesen ? gelesen.data : null;
    // Fehlende Sessiondaten → kein Rename.
    if (!session || typeof session.title !== "string"
      || typeof session.directory !== "string" || !session.directory) {
      ksLog("warn", "session data incomplete, no rename", { sessionId });
      return;
    }
    // Router-Filter VOR der Brücke (E6): Sub → Ende, kein Rename, kein
    // Python-Aufruf. parentID kommt am frisch gelesenen Session-Objekt mit
    // (Vorab-Messung M4a), die Marke aus dem opencode-Prozess-Env (M4b).
    if (ksIstSub(session)) {
      return;
    }
    // Soll-Titel (E1) ist GENAU der Brückenwert — kein Thema, kein ` | `-Anhang
    // (Hans-Entscheid 2026-09-25). Ein Hand-Rename an einer Router-Sitzung wird
    // dadurch ersetzt (H1 = ja).
    // Vollform-Zeit mitreichen: session.time.created = Epoch-ms (SDK-Typ,
    // types.gen.d.ts). Fehlt sie → ksPraefixAusDirectory fällt auf den
    // heutigen --set-cwd-Aufruf zurück (Bauplan §9 Randfall „ohne Zeit“).
    const bridge = await ksPraefixAusDirectory(
      session.directory,
      session.time && session.time.created,
    );
    if (laufende.get(sessionId) !== eintrag) return;
    if (bridge.wert === null) {
      ksLog("warn", "set prefix bridge failed, no rename", {
        sessionId,
        grund: bridge.grund,
      });
      return;
    }
    const soll = bridge.wert;
    if (soll === session.title) {
      return; // Fixpunkt — kein Write, das eigene Updated-Echo bleibt Leseprüfung.
    }
    const geschrieben = await client.session.update({
      path: { id: sessionId },
      query: { directory: session.directory },
      body: { title: soll },
    });
    if (geschrieben && geschrieben.error) {
      ksLog("warn", "session title update failed", {
        sessionId,
        fehler: String(geschrieben.error && geschrieben.error.message
          ? geschrieben.error.message
          : geschrieben.error).slice(0, 200),
      });
    }
  }

  // Pro Session-ID höchstens EIN laufender Abgleich; weitere Events
  // währenddessen als „erneut prüfen“ merken, nicht verwerfen. Jeder Durchgang
  // liest frisch — dadurch bewirkt das eigene Updated-Echo höchstens eine
  // erneute Leseprüfung. (Die Idle-Absicht-Buchführung ist mit der
  // Default-Schonung entfallen — W-OC-TITEL-SOFORT-1, E1.)
  async function ksAbgleich(sessionId) {
    if (!client || !client.session || typeof client.session.get !== "function"
      || typeof client.session.update !== "function") {
      return;
    }
    const vorhandener = laufende.get(sessionId);
    if (vorhandener) {
      vorhandener.nochmal = true;
      return;
    }
    const eintrag = { nochmal: false };
    laufende.set(sessionId, eintrag);
    try {
      do {
        eintrag.nochmal = false;
        await ksEinDurchgang(sessionId, eintrag);
      } while (eintrag.nochmal);
    } catch (fehler) {
      // Grenzfehler (SDK/Prozess) sichtbar, nie nach außen werfen, kein Retry.
      ksLog("warn", "title reconciliation failed", {
        sessionId,
        fehler: String(fehler && fehler.message ? fehler.message : fehler)
          .slice(0, 200),
      });
    } finally {
      // Nur den EIGENEN Eintrag räumen — ein zwischenzeitlich gelöschter
      // (session.deleted) oder neu gestarteter Eintrag bleibt unberührt.
      if (laufende.get(sessionId) === eintrag) laufende.delete(sessionId);
    }
  }

  return {
    async dispose() {
      // Lokale Buchführung räumen — nichts sonst.
      laufende.clear();
    },
    async event({ event }) {
      try {
        if (!event || typeof event.type !== "string") return;
        if (event.type === "session.deleted") {
          const info = event.properties && event.properties.info;
          const id = info && info.id;
          if (typeof id === "string" && id) {
            laufende.delete(id); // laufenden Eintrag beenden
          }
          return;
        }
        if (event.type === "session.created"
          || event.type === "session.updated") {
          const info = event.properties && event.properties.info;
          const id = info && info.id;
          if (typeof id === "string" && id) {
            // E1: session.created schreibt SOFORT (kein Warten auf Thema/Idle);
            // session.updated ist der Rücksetzungsweg für abweichende Titel.
            await ksAbgleich(id);
          }
          return;
        }
        if (event.type === "session.idle") {
          const info = event.properties;
          const id = info && info.sessionID;
          if (typeof id === "string" && id) {
            // Gewöhnlicher Anlass (ohne Sonderrecht): zweite Chance, wenn die
            // Brücke beim Start ausfiel. Gestrichen wäre verworfen (D).
            await ksAbgleich(id);
          }
        }
      } catch (_e) {
        // FAIL-OPEN: ein Event darf den Host nie werfen lassen.
      }
    },
  };
};
