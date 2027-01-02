// Kalter Stern — Pi-Kontext-Melder (W-RG-9; bis dahin ks_selbstlauf_melder.js aus W-PI-1B-EF-ENTWURF Ef2b).
// Ort: <repo>/.pi/extensions/ks_kontext_melder.js
//
// Vorbild (nur lesen): .opencode/plugins/ks_kontext_melder.js.
// Aufgabe (Kern „Kontext-Füllstand“, Halt 7): einem laufenden Pi-Set je Schwellen-Wechsel
// GENAU EINE Fuellstands-Zeile geben und das Werkzeug `ks_fuellstand` stellen.
// Der Melder hält nichts an: kein block-Feld, kein Wurf.
// Er blockiert nie (fail-open); still ist er nur ohne Kennung und bei der Stille-Marke, ein Abruf-Fehler
// meldet sich laut (siehe „Schweigen“ unten).
//
// RUNDE-1-FIX (Einwand 3): `before_agent_start` feuert nur vor einem RUN
// (types.d.ts:741-742 „Fired before a run starts“), nicht vor jeder Modell-Anfrage. Der
// Melder hängt jetzt an `context`:
//   types.d.ts:672-682  „Fired before each LLM call. Can modify messages.“
//   types.d.ts:1082-1084 `ContextEventResult { messages?: AgentMessage[] }`
//   docs/extensions.md:116 „`context` transforms conversation messages without prompt and
//   tool system messages; Pi restores that state afterward.“
// Damit landet ein Wechsel mitten im Lauf an der NÄCHSTEN Modell-Anfrage — dieselbe Wirkung
// wie am OC-Kanal (system transform in ks_kontext_melder.js). Ein Wechsel, der
// zwischen letzter Anfrage und Run-Ende passiert, kommt an der ersten Anfrage des Folge-Runs.
// Verworfen: `tool_result` (Result kann Werkzeuginhalte umbauen, types.d.ts:1110-1120),
// `turn_start` (nur Run-Start je Turn, kein Text-Träger), `context_with_system` (Handler
// übernimmt den GESAMTEN Transkript-/Prompt-Besitz, docs/extensions.md:114-116 — zu breit),
// `before_provider_request` (Payload ist `unknown`, Roh-Provider-Ebene, types.d.ts:692-696).
//
// Meldeträger: eine angehängte User-Nachricht im `messages`-Array der Anfrage
// (AgentMessage = Message | …, Message.UserMessage = {role:"user", content, timestamp}).
// Es werden KEINE Werkzeuginhalte verändert; es wird nur angehängt (nur bei echtem Wechsel).
//
// Eine Quelle: `python scripts/kontext_fuellstand.py --schwellen --json --cwd <repoStamm>`
// (Schwellen-Konstanten und Kennung dort; keine zweite Tabelle, kein Pfad-Nachbau hier).
// Repo-Stamm aufwärts bis AGENTS.md + scripts/wurzeln.py; keine künstliche Tiefengrenze (Auftrag Punkt 3).
//
// Schweigen (stumm, no-op):
//   * Umgebungs-Marke KS_SELBSTLAUF_STILL=1 (Fremd-CLI-Kindlauf)
//   * jede Auskunft ohne verwertbare Kennung (kein Set-Ort)
//   * jeder eigene Fehler im Melder selbst, soweit er nicht den Schwellen-Abruf betrifft (FAIL-OPEN: Melder, kein Wächter)
// Laut (eine Zeile je Fehlerlauf): der Schwellen-Abruf scheitert, liefert Ungültiges oder ohne Halte-Schwelle; Ersatz-Zahl gibt es nie.
//
// W-DELEGATOR-PI-1 (E2, Plan B4): zusaetzlich
//   * Werkzeug `ks_fuellstand` (Gegenstueck zu get_usage): liest `ctx.getContextUsage()` (Pi 0.87.1,
//     agent-session.js:3098-3131). Kein Datei-Umweg, keine Schaetzung: ohne Zahl "nicht messbar" mit Ursache.
//   * Melde- und Halte-Zeile im selben `context`-Hook, Muster .opencode/plugins/ks_kontext_melder.js
//     (`ksFuellstand`): je Wechsel genau eine Zeile, Ruecksetzen beim Unterschreiten und nach Verdichtung.
//     Schwellen NUR aus `kontext_fuellstand.py --schwellen --json` (`melden`, `halten`);
//     es gibt keine zweite Tabelle. Bezugsgroesse ist das Modell-Fenster wie bei Codex, nicht die
//     Verdichtungs-Schwelle (liegt tiefer, fuer die Halte-Schwelle der sichere Fall).
//   Der Melder bleibt fail-open und haelt nichts an; bei "nicht messbar" schweigt er.
//
// Kein Geheimnis-Kontakt, keine Nachrichteninhalte gelesen oder geloggt, kein Log.

import { execFile } from "node:child_process";
import * as pathmod from "node:path";
import * as fs from "node:fs";

const AUSKUNFT_TIMEOUT_MS = 5000; // Quelle: OC-Melder-Messung 122–373 ms (n=3), rund 13-facher Puffer; Konsequenz: bei Zeitueberschreitung meldet der Melder laut „Schwellen nicht lesbar (Zeitueberschreitung)“, ohne Ersatz-Zahl.
const STILL_ENV = "KS_SELBSTLAUF_STILL";
const KS_PYTHON = "python";
const KS_SKRIPT_REL = pathmod.join("scripts", "kontext_fuellstand.py");
const KS_STAMM_MARKE = pathmod.join("scripts", "wurzeln.py"); // Repo-Stamm-Marke (W-RG-9)

function repoStammAb(cwd) {
  let ort = pathmod.resolve(cwd);
  while (true) {
    if (fs.existsSync(pathmod.join(ort, "AGENTS.md")) && fs.existsSync(pathmod.join(ort, KS_STAMM_MARKE))) return ort;
    const eltern = pathmod.dirname(ort);
    if (eltern === ort) return null;
    ort = eltern;
  }
}

function auskunft(cwd, fertig) {
  const skript = pathmod.join(cwd, KS_SKRIPT_REL);
  execFile(
    KS_PYTHON,
    [skript, "--schwellen", "--json", "--cwd", String(cwd)],
    { cwd, timeout: AUSKUNFT_TIMEOUT_MS, windowsHide: true, encoding: "utf8" },
    (fehler, stdout) => {
      // Scheitert der Abruf, bleibt der Melder nicht stumm: Grund melden, keine Ersatz-Zahl.
      if (fehler) {
        const grund = fehler.killed ? "Zeitueberschreitung" : String(fehler.message || fehler).split("\n")[0].slice(0, 120);
        return fertig({ fehler: "Kindprozess scheiterte: " + grund });
      }
      let daten;
      try {
        daten = JSON.parse(String(stdout || "").trim());
      } catch (_e) {
        return fertig({ fehler: "Ausgabe ist kein gueltiges JSON" });
      }
      if (!daten || typeof daten !== "object") return fertig({ fehler: "Ausgabe hat keine Objekt-Form" });
      // Keine Kennung bestimmbar (kein Set-Ort): kein Fehler, der Melder schweigt.
      if (typeof daten.kennung !== "string" || daten.kennung === "") return fertig(null);
      // Schwellen nur aus derselben Quelle; fehlt eine Zahl, gibt es keine Ersatz-Zahl, sondern eine laute Zeile.
      if (!Number.isFinite(daten.melden) || !Number.isFinite(daten.halten)) {
        return fertig({ kennung: daten.kennung, fehler: "Schwellen fehlen oder sind ungueltig" });
      }
      fertig({ kennung: daten.kennung, kontext: { melden: daten.melden, halten: daten.halten } });
    },
  );
}

// Eine Messung aus `ctx.getContextUsage()` einordnen (Plan B4, Tabelle). Reine Funktion, keine Schaetzung.
export function fuellstandAus(usage) {
  const nicht = (ursache) => ({ messbar: false, kategorie: ursache.kategorie, text: "nicht messbar: " + ursache.text });
  if (!usage || typeof usage !== "object") {
    return nicht({ kategorie: "fenster", text: "Modell-Fenster fehlt" });
  }
  const fenster = usage.contextWindow;
  if (typeof fenster !== "number" || !Number.isFinite(fenster) || fenster <= 0) {
    return nicht({ kategorie: "fenster", text: "Modell-Fenster fehlt" });
  }
  const tokens = usage.tokens;
  if (tokens === null) return nicht({ kategorie: "verdichtet", text: "nach Verdichtung bis zur nächsten Antwort" });
  if (typeof tokens !== "number" || !Number.isFinite(tokens) || tokens < 0) {
    return nicht({ kategorie: "ungueltig", text: "Wert ungültig" });
  }
  if (tokens === 0) return nicht({ kategorie: "keine_antwort", text: "noch keine Antwort" });
  if (tokens > fenster) return nicht({ kategorie: "ueber_fenster", text: "Wert über der Bezugsgröße" });
  const prozent = (tokens / fenster) * 100;
  return {
    messbar: true,
    kategorie: "gemessen",
    tokens,
    fenster,
    prozent,
    text: tokens + " von " + fenster + " = " + (Math.round(prozent * 10) / 10) + " % (Quelle getContextUsage, Bezug Modell-Fenster)",
  };
}

function nutzung(ctx) {
  try {
    return ctx && typeof ctx.getContextUsage === "function" ? ctx.getContextUsage() : undefined;
  } catch (_e) {
    return undefined;
  }
}

export default function ksKontextMelder(pi) {
  let meldeMarkiert = false;   // Melde-Schwelle schon gemeldet
  let halteMarkiert = false;   // Halte-Schwelle schon gemeldet
  let fehlerGemeldet = false;  // Schwellen-Abruf-Fehler schon gemeldet (eine Zeile je Fehlerlauf)
  // #4033 E7/E7b: gemeinsamer Speicher mit ks_bericht.js (ob beide im selben Host-Prozess laufen, ist ungemessen).
  // Eintrag je Sitzung: {text, zugestellt, weg, lauf, prozent}; Zaehlerlogik und Schleifenschutz bleiben in nachzug.py.
  const hinweisSpeicher = (globalThis.__ksHinweis ??= new Map());

  // EIN nachzug-Aufruf; loest immer auf (nie ein Wurf). `timeoutMs` nur beim Zug-Ende (Restfrist).
  function nachzugLauf(repoStamm, args, timeoutMs, eingabe) {
    return new Promise((aufloesen) => {
      const optionen = { windowsHide: true, encoding: "utf8", maxBuffer: 1024 * 1024,
        env: { ...process.env, PYTHONIOENCODING: "utf-8" } };
      if (timeoutMs !== undefined) optionen.timeout = Math.max(1, Math.floor(timeoutMs));
      const kind = execFile(KS_PYTHON, [pathmod.join(repoStamm, "scripts", "nachzug.py"), ...args], optionen,
        (fehler, stdout, stderr) => aufloesen({ fehler, stdout: String(stdout || ""), stderr: String(stderr || "") }));
      kind.stdin?.end(eingabe);
    });
  }

  function messArgs(sid, f, cwd) {
    return ["--fuellstand", "--werkzeug", "pi", "--tokens", String(f.tokens), "--fenster", String(f.fenster),
      "--prozent", String(f.prozent), "--gemessen", String(Date.now()), "--sitzung", sid, "--cwd", cwd];
  }

  // Die Ausgabe des Kerns ist der Hinweistext (eine Textquelle: nachzug.py); Fehler bleiben laut.
  function ergebnisText(ctx, { fehler, stdout, stderr }) {
    if (fehler || stderr.trim()) {
      const text = "Kontext: " + (stderr.trim() || fehler.message);
      if (ctx?.ui?.notify) ctx.ui.notify(text, "warning");
      else console.error(text);
    }
    return fehler ? "" : stdout.trim();
  }

  // Nur das Messprotokoll (`ereignis=zugestellt`); nie ein Wurf, Fehler laut.
  function zugestelltMelden(ctx, sid, weg) {
    const repoStamm = repoStammAb((ctx && ctx.cwd) || process.cwd());
    if (repoStamm === null) return;
    nachzugLauf(repoStamm, ["--zugestellt", "--werkzeug", "pi", "--sitzung", sid, "--cwd", ctx.cwd, "--weg", weg])
      .then(({ fehler, stderr }) => {
        if (fehler || stderr.trim()) console.error("Zustellung: " + (stderr.trim() || fehler.message));
      });
  }

  // Zug-Ende (E7b): frische Messung ueber `getContextUsage()`, auch unter der Schwelle; die Restfrist kommt aus der
  // Gesamtfrist des Aufrufers (ks_bericht.js). Liefert den Hinweistext oder "".
  // `letzteAntwort` (Audit #4033): geht als Hook-Eingabe an nachzug.py, damit dessen FERTIG-Schranke greift.
  hinweisSpeicher.messeFrisch = async (sid, ctx, restMs, letzteAntwort) => {
    if (process.env[STILL_ENV] === "1") return "";      // stiller Lauf schweigt, wie bei der Anfrage
    const f = fuellstandAus(nutzung(ctx));
    if (!f.messbar) return "";
    const repoStamm = repoStammAb((ctx && ctx.cwd) || process.cwd());
    if (repoStamm === null) return "";
    return ergebnisText(ctx, await nachzugLauf(repoStamm, messArgs(sid, f, ctx.cwd), restMs,
      JSON.stringify({ last_assistant_message: String(letzteAntwort || "") })));
  };
  hinweisSpeicher.meldeZugestellt = (sid, weg, ctx) => zugestelltMelden(ctx, sid, weg);

  // Werkzeug: Gegenstueck zu get_usage. Ohne Zahl "nicht messbar" mit Ursache, nie ein Schaetzwert.
  pi.registerTool({
    name: "ks_fuellstand",
    label: "KS Füllstand",
    description: "Misst den Kontext-Füllstand dieser Sitzung (Tokens von Modell-Fenster) über getContextUsage. Ohne Zahl: nicht messbar mit Ursache, kein Schätzwert.",
    parameters: { type: "object", properties: {}, required: [] },
    async execute(_id, _params, _signal, _upd, ctx) {
      const f = fuellstandAus(nutzung(ctx));
      return { content: [{ type: "text", text: f.text }], details: f };
    },
  });

  // Melde-/Halte-Zeile nach dem Muster der OC-Funktion ksFuellstand. Liefert Zeilen, haelt nichts an.
  function fuellstandZeilen(ctx, info, repoStamm) {
    const zeilen = [];
    const f = fuellstandAus(nutzung(ctx));
    if (!f.messbar) {
      if (f.kategorie === "verdichtet") { meldeMarkiert = false; halteMarkiert = false; } // Verdichtung setzt zurueck
      return zeilen; // bei "nicht messbar" schweigt der Melder
    }
    if (!info.kontext) return zeilen;
    // E7.12g: jede Messung, auch unter der Schwelle/bei noch laufendem Vorgänger.
    // Kein Versand-Merker hier. Sitzung: belegter Pi-Weg wie ks_bericht.js:65.
    const sid = ctx?.sessionManager?.getSessionId();
    if (typeof sid === "string" && sid) {
      // Keine neue Stoppuhr (M48 offen): der Kern begrenzt Sperre 4 s und Versand 3 s.
      // 1 MiB = expliziter Node-Standardpuffer; Überlauf wird laut, keine stille Kappung.
      // #4033: stdout (der Hinweistext) wird gemerkt und bei der naechsten Anfrage genau einmal ausgegeben.
      const eintrag = hinweisSpeicher.get(sid) || { text: "", zugestellt: false, weg: null, lauf: null, prozent: 0 };
      hinweisSpeicher.set(sid, eintrag);
      // Audit #4033 Runde 5: der neueste vorhandene Text gewinnt (Lauf-Nummer); ein Lauf ohne Text loescht keinen.
      const nr = (eintrag.laufNr = (eintrag.laufNr || 0) + 1);
      const lauf = nachzugLauf(repoStamm, messArgs(sid, f, ctx.cwd))
        .then((antwort) => ergebnisText(ctx, antwort))
        .then((text) => {
          if (eintrag.lauf === lauf) eintrag.lauf = null;
          if (text && nr > (eintrag.textNr || 0)) Object.assign(eintrag, { text, textNr: nr, zugestellt: false, weg: null, prozent: f.prozent });
          return text;
        });
      eintrag.lauf = lauf;
    } else {
      console.error("Kontext: Sitzungs-Kennung fehlt, Starter-Meldung nicht möglich");
    }
    const halten = info.kontext.halten;
    const melden = info.kontext.melden;
    const halteUeber = f.prozent >= halten;
    const meldeAktiv = melden < halten;
    const meldeUeber = meldeAktiv && !halteUeber && f.prozent >= melden;
    const kopf = "Kontext " + info.kennung + ": " + f.tokens + " von " + f.fenster + " (" + Math.round(f.prozent) + " %)";
    if (halteUeber && !halteMarkiert) {
      halteMarkiert = true;
      zeilen.push(kopf + " - Schwelle erreicht");   // #4033: die Anweisung kommt aus nachzug.py
    } else if (!halteUeber && halteMarkiert) {
      halteMarkiert = false; // erneutes Melden bei neuer Ueberschreitung
    }
    if (meldeUeber && !meldeMarkiert) {
      meldeMarkiert = true;
      zeilen.push(kopf + " - Melde-Schwelle erreicht");
    } else if (!meldeUeber && meldeMarkiert) {
      meldeMarkiert = false;
    }
    return zeilen;
  }

  // `context`: vor JEDER Modell-Anfrage — die Fuellstands-Zeile reist als angehängte Nachricht mit.
  pi.on("context", async (event, ctx) => {
    try {
      if (typeof process !== "undefined" && process.env && process.env[STILL_ENV] === "1") {
        return undefined;
      }
      const cwd = (ctx && typeof ctx.cwd === "string" && ctx.cwd) || process.cwd();
      const repoStamm = repoStammAb(cwd);
      if (repoStamm === null) return undefined;
      const info = await new Promise((resolve) => auskunft(repoStamm, resolve));
      if (!info) return undefined;
      let zeilen;
      if (info.fehler) {
        // Laut statt still: ohne Schwellen kann die Halte-Warnung ausbleiben (eine Zeile je Fehlerlauf).
        zeilen = [];
        if (!fehlerGemeldet) {
          fehlerGemeldet = true;
          zeilen.push("Kontext " + (info.kennung || "<unbekannt>") + ": Schwellen nicht lesbar (" + info.fehler
            + ") - Fuellstand selbst messen: python scripts/kontext_fuellstand.py");
        }
      } else {
        fehlerGemeldet = false;
        zeilen = fuellstandZeilen(ctx, info, repoStamm);
      }
      // #4033: ein noch nicht zugestellter Hinweistext aus nachzug.py geht genau einmal an die Sitzung.
      const sid = ctx?.sessionManager?.getSessionId?.();
      const wartend = typeof sid === "string" ? hinweisSpeicher.get(sid) : null;
      if (wartend && wartend.text && !wartend.zugestellt) {
        wartend.zugestellt = true;
        wartend.weg = "vor-anfrage";
        zeilen.push(wartend.text);
        zugestelltMelden(ctx, sid, "vor-anfrage");
      }
      if (zeilen.length === 0) return undefined;
      const messages = Array.isArray(event && event.messages) ? event.messages : null;
      if (!messages) return undefined;
      // Nur anhängen, nichts ersetzen: dieselbe Konversation + je Wechsel eine Zeile.
      return {
        messages: messages.concat(zeilen.map((z) => ({ role: "user", content: z, timestamp: Date.now() }))),
      };
    } catch (_e) {
      return undefined; // FAIL-OPEN: ein Melder darf den Host nie werfen lassen.
    }
  });
}
