// Kalter Stern — Pi-GUI-Sitzungswerkzeuge (W-DELEGATOR-PI-1, E1 + E3). Entwurf, Halt 4.
// Ort: <repo>/.pi/extensions/ks_sitzung.js
// Plan: docs/vorhaben/bau-system/891-sys-delegator-start-01/BAUPLAN_SYS-DELEGATOR-START-01_W-DELEGATOR-PI-1.md, B2, B3, B5, B6.
//
// Klebecode an Pi GUI 1.0.1, nur Transport. Vier Werkzeuge:
//   ks_sitzung_start   startet in einem Ticket-Ordner einen Thread (Manager -> Planer, Planer -> Child)
//   ks_sitzung_zeigen  nennt je Ticket-Ordner Sitzung, Zustand, Modell
//   ks_sitzung_melden  Weitergabe an einen geladenen Thread (Register, kein Electron-Griff)
//   ks_pi_fassung      installierte, geprüfte und neueste Fassung samt Release-Notizen
// Rueckweg (B3): Beim Start einer Sitzung mit Rolle `ticket` merkt das Register "Child X meldet an
// Sitzung Y"; beim `agent_end` des Childs ruft die Erweiterung `pi.sendUserMessage(Zeile, followUp)`
// der Starter-Sitzung (oeffentliche API, gemessen M1).
//
// Nicht-oeffentliche Schnittstelle: `window.piApp` (addWorkspacePath, startThread, getState,
// selectSession) ueber `electron` im Hauptprozess, wie tests/fixtures/pi_gui_lauf/probe_ext.js:33-40.
// `require("electron")` steht deshalb in der AUSFUEHRUNG, nicht beim Laden: das Pi-CLI laedt
// `.pi/extensions` ebenfalls (Plan B2). Ohne Electron verweigern die Werkzeuge laut.
//
// Fehler sind laut, ohne Ersatzweg und ohne automatische Wiederholung (Plan B2, Tabelle
// Fehlerbilder): jede Verweigerung wirft; kein Standardmodell (`modell` ist Pflicht, `M:3315`
// faellt ohne Anbieter+Modell sonst auf das Standardmodell); keine freien Pfade (nur Ticket-Nummern).
//
// Grenzwerte (Plan B6, Wert · Quelle · Konsequenz):
//   GEPRUEFTE_FASSUNG "1.0.1"   Quelle: Messlauf 2026-11-01. Folge: jede andere Fassung -> Verweigerung
//                               bis zum Prüflauf (Rezept tests/fixtures/pi_gui_lauf/) und gehobener Konstante.
//   Gleichzeitige Starts: 1     Quelle: Abweichung 7 (ein Vorfall). Kette auf `globalThis`; Folge: Starts
//                               laufen nacheinander, auch das Warten auf den Laufbeleg liegt in der Kette.
//   LAUFBELEG_WARTE_MS 60000    Schaden ohne Grenze: das Start-Werkzeug blockiert den Chef-Aufruf endlos (Plan B6).
//                               Gemessen: Attrappe unter 1 s (E0 M2 hoechstens 2,05 s), im E1-Lauf bei neuen
//                               Ordnern bis rund 18 s. Folge: Ablauf heisst nur "unbestaetigt", kein Urteil,
//                               kein zweiter Start.
//   GH_ZEITLIMIT_MS 60000       Quelle: GH_ZEITLIMIT in scripts/ticket_sitzung.py:170. Folge: "nicht geprueft".

import * as fs from "node:fs";
import * as pathmod from "node:path";
import { createRequire } from "node:module";
import { execFile } from "node:child_process";

export const GEPRUEFTE_FASSUNG = "1.0.1";
const LAUFBELEG_WARTE_MS = 60000;
const GH_ZEITLIMIT_MS = 60000;
const PI_GUI_REPO = "minghinmatthewlam/pi-gui";
const PIAPP_NAMEN = ["addWorkspacePath", "startThread", "getState", "selectSession"]; // Plan B5
const AUFTRAG_DATEI = "Auftrag.md"; // Plan B2 Schritt 1
const MINI_AUFTRAG = "Du führst dieses Ticket als Delegator (Rolle `ks-steuer`). Manager ist der Delegator am Manager-Ticket, sonst Planer. Lies `.opencode/agent/ks-steuer.md` und Auftrag.md im Ordner.";
const CHILD_AUFTRAG = "Lies Auftrag.md im Ordner.";

// ---- Register auf globalThis (ein Prozess, gemessen F11/M1) -------------------------------------
function reg() {
  if (!globalThis.__ksSitzung) {
    globalThis.__ksSitzung = { sessions: {}, belege: {}, warter: {}, meldeAn: {}, kette: Promise.resolve() };
  }
  return globalThis.__ksSitzung;
}

function sidVon(ctx) {
  try { return ctx.sessionManager.getSessionId(); } catch (_e) { return null; }
}

function norm(p) {
  return String(p).replace(/\\/g, "/").replace(/\/+$/, "").toLowerCase();
}

function melde(ctx, text) {
  try { if (ctx && ctx.ui && typeof ctx.ui.notify === "function") ctx.ui.notify(text, "warning"); } catch (_e) { /* Anzeige ist Zusatz */ }
}

// ---- Electron-Griff (nur in der Ausfuehrung) ----------------------------------------------------
function ladeElectronStandard() {
  let electron;
  try {
    electron = createRequire(import.meta.url)("electron");
  } catch (_e) {
    electron = null;
  }
  if (!electron || typeof electron !== "object" || !electron.app || !electron.BrowserWindow) {
    throw new Error("nur in Pi GUI; im CLI öffnet `--oeffnen pi` ein Fenster ohne Rolle");
  }
  return electron;
}

async function rendere(electron, ausdruck) {
  const fenster = electron.BrowserWindow.getAllWindows().filter((w) => !(typeof w.isDestroyed === "function" && w.isDestroyed()));
  if (!fenster.length) throw new Error("kein Pi-GUI-Fenster offen");
  const roh = await fenster[0].webContents.executeJavaScript("(async()=>JSON.stringify(await (" + ausdruck + ")))()");
  return roh === undefined ? undefined : JSON.parse(roh);
}

// Gekuerzter Zustand aus window.piApp.getState() / dem Rueckgabezustand der Aufrufe.
const REDUZIERE_JS = "const R=s=>({selectedSessionId:s.selectedSessionId,lastError:s.lastError,modelle:[...new Set(Object.values(s.runtimeByWorkspace||{}).flatMap(r=>((r&&r.models)||[]).filter(m=>m.available!==false).map(m=>m.providerId+'/'+m.modelId)))],workspaces:(s.workspaces||[]).map(w=>({id:w.id,path:w.path,name:w.name,sessions:(w.sessions||[]).map(x=>({id:x.id,status:x.status,archivedAt:x.archivedAt,title:x.title,config:x.config}))}))});";
const ZUSTAND_JS = "(async()=>{" + REDUZIERE_JS + "return R(await window.piApp.getState());})()";

function zustandLesen(electron) {
  return rendere(electron, ZUSTAND_JS);
}

function ordnerEintrag(zustand, ordner) {
  const ziel = norm(ordner);
  return (zustand.workspaces || []).find((w) => norm(w.path) === ziel) || null;
}

// ---- Fassungs-Pruefung (E3) ---------------------------------------------------------------------
async function pruefeFassung(electron) {
  const installiert = String(electron.app.getVersion());
  let fehlt = [];
  let fensterFehler = null;
  try {
    fehlt = await rendere(electron, "(()=>{const p=window.piApp;if(!p||typeof p!=='object')return ['window.piApp'];return " + JSON.stringify(PIAPP_NAMEN) + ".filter(n=>typeof p[n]!=='function').map(n=>'window.piApp.'+n);})()");
  } catch (e) {
    fensterFehler = String((e && e.message) || e);
  }
  const ok = installiert === GEPRUEFTE_FASSUNG && fehlt.length === 0 && fensterFehler === null;
  const teile = [];
  if (installiert !== GEPRUEFTE_FASSUNG) {
    teile.push("Pi GUI Fassung " + installiert + " ist nicht die geprüfte " + GEPRUEFTE_FASSUNG);
  }
  if (fehlt.length) teile.push("fehlt: " + fehlt.join(", "));
  if (fensterFehler) teile.push("Fenster: " + fensterFehler);
  const text = ok ? "" : "ks_sitzung_* verweigert: " + teile.join("; ")
    + ". Kein anderer Startweg. Erst das Lauf-Rezept tests/fixtures/pi_gui_lauf/ gegen diese Fassung fahren, dann die Konstante GEPRUEFTE_FASSUNG heben.";
  return { ok, installiert, fehlt, fensterFehler, text };
}

// ---- Ticket-Ordner ------------------------------------------------------------------------------
// Alte und neue Form (Regel wie wurzeln.ticket_orte, hier klein nachgebildet): neu ist `<Ort>/ks-bau/<nr>`,
// nur mit gesetztem KS_SYSTEM_ORT; das zugehoerige alte Dach ist das abgeleitete `<Ort>/Bau_System.worktrees`
// selbst, und der eigene Ordner direkt darunter heisst eine Ziffernfolge.
function systemDaecher() {
  const ort = String(process.env.KS_SYSTEM_ORT || "").trim();
  if (ort === "") return null;
  return { alt: pathmod.resolve(ort, "Bau_System.worktrees"), neu: pathmod.resolve(ort, "ks-bau") };
}

function unterFremd(pfad) {
  return norm(pfad).split("/").some((teil) => teil.endsWith(".fremd"));
}

// Eigener Ticket-Ordner = erster Vorfahr von ctx.cwd, dessen Elternordner auf ".worktrees" endet oder
// das neue Dach ist. `anderes` ist das Dach am anderen Ort (oder null).
function ticketDach(cwd) {
  const sys = systemDaecher();
  let ort = pathmod.resolve(String(cwd));
  while (true) {
    const eltern = pathmod.dirname(ort);
    if (eltern === ort) return null;
    if (pathmod.basename(eltern).toLowerCase().endsWith(".worktrees")) {
      const abgeleitet = sys && norm(eltern) === norm(sys.alt) && /^[0-9]+$/.test(pathmod.basename(ort));
      return { eigener: ort, dach: eltern, anderes: abgeleitet ? sys.neu : null };
    }
    if (sys && norm(eltern) === norm(sys.neu) && /^[0-9]+$/.test(pathmod.basename(ort)) && !unterFremd(eltern)) {
      return { eigener: ort, dach: eltern, anderes: sys.alt };
    }
    ort = eltern;
  }
}

function imDach(d, dach) {
  return norm(dach) === norm(d.dach) || (d.anderes !== null && norm(dach) === norm(d.anderes));
}

const NUR_TICKET_ORDNER = "nur aus einem Ticket-Ordner (<Hauptordner>.worktrees/<nr> oder <Ort>/ks-bau/<nr>) aufrufbar";

function ticketNummer(wert) {
  const s = typeof wert === "number" && Number.isInteger(wert) ? String(wert) : (typeof wert === "string" ? wert.trim() : "");
  if (!/^[0-9]+$/.test(s)) throw new Error("ticket muss eine Ticket-Nummer sein (nur Ziffern); freie Pfade nimmt das Werkzeug nicht");
  return s;
}

// Unlesbar ist nicht fehlend (wie wurzeln.pfad_steht): nur ENOENT und ENOTDIR heissen "fehlt".
function pfadSteht(pfad) {
  try {
    fs.lstatSync(pfad);
    return true;
  } catch (e) {
    if (e && (e.code === "ENOENT" || e.code === "ENOTDIR")) return false;
    throw new Error("Pfad " + pfad + " nicht lesbar: " + String((e && e.message) || e) + "; verweigert");
  }
}

function geschwisterOrdner(ctx, ticketWert) {
  const nr = ticketNummer(ticketWert);
  const d = ticketDach(ctx && ctx.cwd);
  if (d === null) throw new Error(NUR_TICKET_ORDNER);
  const orte = [d.dach, d.anderes].filter((x) => x !== null).map((dach) => ({ nr, ordner: pathmod.join(dach, nr), dach }));
  const vorhanden = orte.filter((o) => pfadSteht(o.ordner));
  if (vorhanden.length > 1) {
    throw new Error("Ticket-Ordner " + nr + " steht an beiden Orten: " + vorhanden.map((o) => o.ordner).join(" UND ") + "; verweigert");
  }
  return vorhanden[0] || orte[0];
}

// Kanonische Pruefung: der echte Pfad des Ziels muss DIREKT im echten Pfad des Dachs liegen (Junction/Symlink
// auf einen fremden Ort wird laut verweigert).
function kanonischPruefen(ordner, dach) {
  let echt;
  let echtDach;
  try {
    echt = fs.realpathSync(ordner);
    echtDach = fs.realpathSync(dach);
  } catch (e) {
    throw new Error("Ordner " + ordner + " nicht kanonisch aufloesbar: " + String((e && e.message) || e));
  }
  if (norm(pathmod.dirname(echt)) !== norm(echtDach)) {
    throw new Error("Ordner " + ordner + " zeigt auf " + echt + " und liegt damit nicht direkt im Ticket-Dach " + echtDach + "; verweigert");
  }
}

function neuerFehler(vor, nach) {
  return typeof nach === "string" && nach !== "" && nach !== vor;
}

const MODELL_HINWEIS = "Modell von Hans nennen lassen oder das eigene nehmen (beides zeigt ks_sitzung_zeigen); nie Konfig-Dateien lesen.";

function modellKopf(zustand, ctx) {
  const m = ctx && ctx.model;
  const eigen = m && m.provider && m.id ? m.provider + "/" + m.id : "nicht ablesbar";
  const liste = Array.isArray(zustand.modelle) && zustand.modelle.length ? zustand.modelle.join(", ") : "keine Liste im App-Zustand";
  return "Eigenes Modell: " + eigen + "\nVerfügbare Modelle (<anbieter>/<id>): " + liste;
}

function modellZerlegen(modell) {
  const s = typeof modell === "string" ? modell.trim() : "";
  const i = s.indexOf("/");
  if (i <= 0 || i === s.length - 1) throw new Error("modell ist Pflicht und hat die Form <anbieter>/<id>; es gibt kein Standardmodell als Ersatz. " + MODELL_HINWEIS);
  return { provider: s.slice(0, i), modelId: s.slice(i + 1) };
}

function sitzungsZeile(nr, s) {
  const c = s.config || {};
  const modell = c.provider && c.modelId ? c.provider + "/" + c.modelId : "Modell unbekannt";
  return "ticket " + nr + " | " + s.id + " | " + s.status + (s.archivedAt ? " | archiviert" : "") + " | " + modell + " | " + (s.title || "");
}

// ---- Laufbeleg (Beleg-Ereignis turn_start, E0 M2) -----------------------------------------------
function warteBeleg(G, sid, ms) {
  if (G.belege[sid]) return Promise.resolve(G.belege[sid]);
  return new Promise((aufloesen) => {
    let timer = null;
    const fertig = (wert) => {
      if (timer !== null) clearTimeout(timer);
      G.warter[sid] = (G.warter[sid] || []).filter((f) => f !== fertig);
      aufloesen(wert);
    };
    timer = setTimeout(() => fertig(null), ms);
    (G.warter[sid] = G.warter[sid] || []).push(fertig);
  });
}

function inKette(G, fn) {
  const lauf = G.kette.then(fn);
  G.kette = lauf.then(() => undefined, () => undefined);
  return lauf;
}

// ---- gh -----------------------------------------------------------------------------------------
function ghStandard(args) {
  return new Promise((aufloesen, abweisen) => {
    execFile("gh", args, { timeout: GH_ZEITLIMIT_MS, windowsHide: true, encoding: "utf8" }, (fehler, stdout, stderr) => {
      if (fehler) return abweisen(new Error(String((stderr || fehler.message || fehler)).trim()));
      aufloesen(String(stdout || ""));
    });
  });
}

function ergebnis(text, details) {
  return { content: [{ type: "text", text }], details: details || {} };
}

// ---- Werkzeuge ----------------------------------------------------------------------------------
export function baueSitzung(naht = {}) {
  const ladeElectron = naht.electron || ladeElectronStandard;
  const gh = naht.gh || ghStandard;
  const belegWarteMs = Number.isFinite(naht.belegWarteMs) ? naht.belegWarteMs : LAUFBELEG_WARTE_MS;

  async function mitFassung(ctx) {
    const electron = ladeElectron();
    const fassung = await pruefeFassung(electron);
    if (!fassung.ok) throw new Error(fassung.text); // FASSUNGS-PRUEFUNG
    return electron;
  }

  async function starte(ctx, p) {
    const electron = await mitFassung(ctx);
    // Dieses Werkzeug startet Planer oder Ticket-Sitzungen, keinen Manager.
    const rolle = p && p.rolle;
    if (rolle !== "planer" && rolle !== "ticket") throw new Error("rolle ist Pflicht: planer oder ticket");
    const modell = modellZerlegen(p.modell);
    const { nr, ordner, dach } = geschwisterOrdner(ctx, p.ticket);
    if (!fs.existsSync(ordner) || !fs.existsSync(pathmod.join(ordner, AUFTRAG_DATEI))) {
      throw new Error("Ordner oder " + AUFTRAG_DATEI + " fehlt (" + ordner + "): erst `auf " + nr + "`");
    }
    kanonischPruefen(ordner, dach);
    const denken = typeof p.denken === "string" && p.denken.trim() !== "" ? p.denken.trim() : undefined;
    const starter = sidVon(ctx);
    const G = reg();
    return inKette(G, async () => {
      // Schritt 4: gibt es dort schon eine nicht archivierte Sitzung? (Beispiel 2)
      const abbruchWegenSitzung = (ws) => {
        const aktiv = ws ? ws.sessions.filter((s) => !s.archivedAt) : [];
        if (!aktiv.length) return;
        throw new Error("Ordner " + nr + " hat schon eine Sitzung, es startet nichts: "
          + aktiv.map((s) => sitzungsZeile(nr, s)).join(" ; ")
          + ". Weitergabe an sie: ks_sitzung_melden");
      };
      let zustand = await zustandLesen(electron);
      let ws = ordnerEintrag(zustand, ordner);
      abbruchWegenSitzung(ws);
      if (!ws) {
        const hinzu = await rendere(electron, "(async()=>{" + REDUZIERE_JS + "return R(await window.piApp.addWorkspacePath(" + JSON.stringify(ordner) + "));})()");
        // Ein alter Fehler (z. B. aus einem gescheiterten Start) im Zustand gilt nicht als neuer.
        if (neuerFehler(zustand.lastError, hinzu.lastError)) throw new Error("addWorkspacePath: " + hinzu.lastError);
        zustand = await zustandLesen(electron);
        ws = ordnerEintrag(zustand, ordner);
        if (!ws) throw new Error("Ordner " + ordner + " steht nach addWorkspacePath nicht in der Seitenleiste");
        abbruchWegenSitzung(ws);
      }
      const vorher = new Set(ws.sessions.map((s) => s.id));
      const fehlerVorStart = zustand.lastError;
      const prompt = rolle === "planer" ? MINI_AUFTRAG : CHILD_AUFTRAG;
      const eingabe = { rootWorkspaceId: ws.id, environment: "local", prompt, provider: modell.provider, modelId: modell.modelId };
      if (denken !== undefined) eingabe.thinkingLevel = denken;
      // Rueckmeldung je Ordner und VOR dem Start eintragen: ein kurzer Child kann enden, bevor der Rueckgabezustand
      // von startThread hier ankommt (gemessen im E1-Lauf, Attrappe: Lauf-Ende 0,6 s vor der Rueckkehr des Werkzeugs).
      const ordnerKey = norm(ordner);
      // Wartender Eintrag (sid null): die erste Sitzung, die danach in diesem Ordner startet, bindet ihn an ihre Kennung.
      if (rolle === "ticket" && starter) G.meldeAn[ordnerKey] = { ziel: starter, ticket: nr, sid: null };
      else delete G.meldeAn[ordnerKey];
      let r;
      let sitzung = null;
      const t0 = Date.now();
      try {
        r = await rendere(electron, "(async()=>{" + REDUZIERE_JS + "return R(await window.piApp.startThread(" + JSON.stringify(eingabe) + "));})()");
        if (neuerFehler(fehlerVorStart, r.lastError)) {
          throw new Error("startThread: " + r.lastError + (/Unknown model/i.test(r.lastError) ? ". " + MODELL_HINWEIS : ""));
        }
        const wsNeu = (r.workspaces || []).find((w) => w.id === ws.id);
        const neu = wsNeu ? wsNeu.sessions.filter((s) => !vorher.has(s.id)) : [];
        sitzung = neu.find((s) => s.id === r.selectedSessionId) || (neu.length === 1 ? neu[0] : null);
        if (!sitzung) {
          throw new Error("startThread lieferte keine neue Sitzung im Ordner " + nr + "; kein zweiter Start"
            + (r.lastError ? " (lastError der App, unveraendert gegenueber vorher: " + r.lastError + ")" : ""));
        }
      } catch (e) {
        delete G.meldeAn[ordnerKey]; // kein Thread, keine Rueckmeldung
        throw e;
      }
      const beleg = await warteBeleg(G, sitzung.id, belegWarteMs);
      const soll = modell.provider + "/" + modell.modelId;
      const cfg = sitzung.config || {};
      const ist = cfg.provider && cfg.modelId ? cfg.provider + "/" + cfg.modelId : (beleg && beleg.modell ? beleg.modell : null);
      let text = "Sitzung gestartet: Ticket " + nr + " | Rolle " + rolle + " | Ordner " + ordner
        + " | Sitzung " + sitzung.id + " | Modell " + (ist || soll);
      if (ist === null) text += " (Ist-Modell nicht ablesbar, Soll " + soll + ")";
      if (ist !== null && ist !== soll) {
        text += "\nWARNUNG Modell weicht ab: Soll " + soll + ", Ist " + ist + ". Der Thread läuft; der Manager meldet das Hans.";
      }
      if (beleg) {
        text += " | Laufbeleg: ja (turn_start nach " + (beleg.t - t0) + " ms)";
      } else {
        let zust = "unbekannt";
        try {
          const z2 = await zustandLesen(electron);
          const w2 = ordnerEintrag(z2, ordner);
          const s2 = w2 ? w2.sessions.find((s) => s.id === sitzung.id) : null;
          if (s2) zust = s2.status;
        } catch (_e) { /* Zustand ist Zusatz zur Meldung */ }
        text += " | Laufbeleg: unbestätigt (kein turn_start innerhalb " + Math.round(belegWarteMs / 1000)
          + " s; Zustand " + zust + "; kein zweiter Start; Läuft die Erweiterung im Ordner?)";
      }
      return ergebnis(text, { ticket: nr, rolle, ordner, sitzung: sitzung.id, modell: ist || soll, laufbeleg: !!beleg });
    });
  }

  async function zeigen(ctx, p) {
    const electron = await mitFassung(ctx);
    const d = ticketDach(ctx && ctx.cwd);
    if (d === null) throw new Error(NUR_TICKET_ORDNER);
    const zustand = await zustandLesen(electron);
    const zeilen = [];
    const kopf = modellKopf(zustand, ctx) + "\n";
    if (p && p.ticket !== undefined && p.ticket !== null && p.ticket !== "") {
      const { nr, ordner } = geschwisterOrdner(ctx, p.ticket);
      const ws = ordnerEintrag(zustand, ordner);
      if (!ws) return ergebnis(kopf + "ticket " + nr + ": Ordner steht nicht in der Seitenleiste, keine Sitzung.");
      for (const s of ws.sessions) zeilen.push(sitzungsZeile(nr, s));
      if (!zeilen.length) return ergebnis(kopf + "ticket " + nr + ": Ordner steht in der Seitenleiste, keine Sitzung.");
    } else {
      const neu = systemDaecher();
      for (const w of zustand.workspaces || []) {
        const p2 = norm(w.path);
        const elt = p2.slice(0, p2.lastIndexOf("/"));
        if (!imDach(d, elt)) continue;
        const nr = p2.slice(p2.lastIndexOf("/") + 1);
        if (neu && elt === norm(neu.neu) && !/^[0-9]+$/.test(nr)) continue; // die Grundkopie `_haupt` ist kein Ticket
        for (const s of w.sessions) zeilen.push(sitzungsZeile(nr, s));
      }
      const daecher = [d.dach, d.anderes].filter((x) => x !== null).join(" und ");
      if (!zeilen.length) return ergebnis(kopf + "Keine Sitzung in Ticket-Ordnern unter " + daecher + ".");
    }
    return ergebnis(kopf + zeilen.join("\n"), { anzahl: zeilen.length });
  }

  async function melden(ctx, p) {
    await mitFassung(ctx);
    const text = p && typeof p.text === "string" ? p.text : "";
    if (text.trim() === "") throw new Error("text ist Pflicht");
    const G = reg();
    let ziel = null;
    let zielId = null;
    if (p && typeof p.sitzung === "string" && p.sitzung !== "") {
      zielId = p.sitzung;
      ziel = G.sessions[zielId] || null;
      const d = ticketDach(ctx && ctx.cwd);
      if (ziel) {
        const dz = ticketDach(ziel.cwd);
        if (d === null || dz === null || !imDach(d, dz.dach)) {
          throw new Error("Sitzung " + zielId + " liegt nicht in einem Ticket-Ordner dieses Dachs; Weitergabe verweigert");
        }
      }
    } else if (p && p.ticket !== undefined && p.ticket !== null && p.ticket !== "") {
      const { nr, ordner } = geschwisterOrdner(ctx, p.ticket);
      const treffer = Object.entries(G.sessions).filter(([, e]) => norm(e.cwd) === norm(ordner));
      if (treffer.length > 1) {
        throw new Error("Ticket " + nr + " hat mehrere geladene Sitzungen (" + treffer.map(([id]) => id).join(", ") + "); bitte `sitzung` nennen");
      }
      if (treffer.length === 1) { zielId = treffer[0][0]; ziel = treffer[0][1]; }
      if (!ziel) {
        throw new Error("Sitzung zu Ticket " + nr + " ist nicht geladen (App-Neustart oder keine Sitzung). Der Stand steht am Ticket; Hans stößt den Planer an.");
      }
    } else {
      throw new Error("ticket oder sitzung ist Pflicht");
    }
    if (!ziel) {
      throw new Error("Sitzung " + zielId + " ist nicht geladen (App-Neustart?). Der Stand steht am Ticket; Hans stößt den Planer an.");
    }
    const von = sidVon(ctx);
    ziel.pi.sendUserMessage("[Weitergabe aus Sitzung " + von + "] " + text, { deliverAs: "followUp" });
    return ergebnis("Weitergegeben an Sitzung " + zielId + ".", { sitzung: zielId });
  }

  async function fassungAuskunft(_ctx) {
    let installiert = "nicht messbar (kein Electron; nur in Pi GUI)";
    try { installiert = ladeElectron().app.getVersion(); } catch (_e) { /* Text bleibt */ }
    const zeilen = ["Installierte Fassung: " + installiert, "Geprüfte Fassung: " + GEPRUEFTE_FASSUNG];
    let neueste = null;
    try {
      const roh = await gh(["api", "repos/" + PI_GUI_REPO + "/releases/latest"]);
      const j = JSON.parse(roh);
      neueste = String(j.tag_name || "").replace(/^v/, "");
      if (neueste === "") throw new Error("Antwort ohne tag_name");
      zeilen.push("Neueste Fassung: " + neueste + (j.published_at ? " (veröffentlicht " + j.published_at + ")" : ""));
      if (neueste !== GEPRUEFTE_FASSUNG) {
        zeilen.push("Die neueste Fassung ist nicht die geprüfte. Release-Notizen:\n" + String(j.body || "(keine Notizen)"));
        zeilen.push("Erst prüfen (Lauf-Rezept tests/fixtures/pi_gui_lauf/ gegen die neue Fassung, Download nur mit Hans' Ja), dann einspielen.");
      }
    } catch (e) {
      zeilen.push("Neueste Fassung: nicht geprüft, Ursache: " + String((e && e.message) || e));
    }
    if (installiert !== GEPRUEFTE_FASSUNG) {
      zeilen.push("Die installierte Fassung ist nicht die geprüfte: ks_sitzung_* verweigert, bis geprüft und die Konstante gehoben ist.");
    }
    return ergebnis(zeilen.join("\n"), { installiert, geprueft: GEPRUEFTE_FASSUNG, neueste });
  }

  return function ksSitzung(pi) {
    const G = reg();

    pi.on("session_start", async (_e, ctx) => {
      try {
        const sid = sidVon(ctx);
        if (sid) G.sessions[sid] = { pi, cwd: String(ctx.cwd) };
        const wartend = ctx && ctx.cwd ? G.meldeAn[norm(ctx.cwd)] : null;
        if (sid && wartend && wartend.sid === null) wartend.sid = sid; // vor jedem await: bindet an die Child-Sitzung
        let electron = null;
        try { electron = ladeElectron(); } catch (_e2) { return; } // Pi-CLI: schweigen, die Werkzeuge verweigern laut
        let f;
        try { f = await pruefeFassung(electron); } catch (_e3) { return; }
        if (!f.ok) melde(ctx, f.text); // auch ein fehlendes Fenster trotz passender Fassung (Plan B5)
      } catch (_e4) { /* Laden darf den Host nie werfen lassen */ }
    });

    pi.on("session_shutdown", (_e, ctx) => {
      try {
        const sid = sidVon(ctx);
        if (!sid) return;
        if (G.sessions[sid] && G.sessions[sid].pi === pi) delete G.sessions[sid];
        for (const f of (G.warter[sid] || []).slice()) f(null); // wartender Start: "unbestaetigt" statt Rest-Timer
        delete G.warter[sid];
        delete G.belege[sid];
        for (const k of Object.keys(G.meldeAn)) if (G.meldeAn[k].sid === sid) delete G.meldeAn[k]; // veraltete Zuordnung
      } catch (_e2) { /* Aufraeumen ist Zusatz */ }
    });

    pi.on("turn_start", (_e, ctx) => {
      try {
        const sid = sidVon(ctx);
        if (!sid) return;
        const m = ctx.model;
        const beleg = { t: Date.now(), modell: m && m.provider && m.id ? m.provider + "/" + m.id : null };
        if (!G.belege[sid]) G.belege[sid] = beleg;
        for (const f of (G.warter[sid] || []).slice()) f(G.belege[sid]);
      } catch (_e2) { /* Beleg ist Zusatz */ }
    });

    pi.on("agent_end", (_e, ctx) => {
      const m = ctx && ctx.cwd ? G.meldeAn[norm(ctx.cwd)] : null;
      if (!m || m.sid === null || m.sid !== sidVon(ctx)) return; // nur die gebundene Child-Sitzung meldet
      delete G.meldeAn[norm(ctx.cwd)]; // die Bindung gilt fuer EINE Meldung: keine Kaskade bei jedem Turn-Ende
      const ziel = G.sessions[m.ziel];
      if (!ziel) {
        melde(ctx, "ks_sitzung: Rückmeldung an Sitzung " + m.ziel + " nicht möglich (nicht geladen). Der Stand steht am Ticket " + m.ticket + ".");
        return;
      }
      try {
        ziel.pi.sendUserMessage("ticket-" + m.ticket + " hat einen Lauf beendet. Stand: `gh issue view " + m.ticket + " --comments`.", { deliverAs: "followUp" });
      } catch (e) {
        melde(ctx, "ks_sitzung: Rückmeldung an Sitzung " + m.ziel + " fehlgeschlagen: " + String((e && e.message) || e));
      }
    });

    pi.registerTool({
      name: "ks_sitzung_start",
      label: "KS Sitzung starten",
      description: "Pi GUI: startet in einem Ticket-Ordner (Geschwister des eigenen Ordners am alten oder neuen Ort, mit Auftrag.md) einen eigenständigen Thread mit dem genannten Modell und trägt den Ordner bei Bedarf in die Seitenleiste ein. Nur nach Hans' Ja aufrufen. Nimmt nur Ticket-Nummern. Das Modell (modell, Pflicht) von Hans nennen lassen oder das eigene nehmen; beides steht in ks_sitzung_zeigen. Nie Konfig-Dateien lesen, um ein Modell zu finden.",
      parameters: {
        type: "object",
        properties: {
          ticket: { type: "integer", description: "Ticket-Nummer des Ordners" },
          rolle: { type: "string", enum: ["planer", "ticket"], description: "planer = Delegator am Ticket, ticket = Child (meldet Lauf-Ende an den Starter)" },
          modell: { type: "string", description: "<anbieter>/<id>, Pflicht, kein Standardmodell" },
          denken: { type: "string", description: "Denk-Stufe, optional" },
        },
        required: ["ticket", "rolle", "modell"],
      },
      async execute(_id, params, _signal, _upd, ctx) { return starte(ctx, params); },
    });

    pi.registerTool({
      name: "ks_sitzung_zeigen",
      label: "KS Sitzungen zeigen",
      description: "Pi GUI: nennt das eigene Modell, die verfügbaren Modelle (<anbieter>/<id>) und je Ticket-Ordner Sitzung, Zustand und Modell (Antwort auf: Läuft schon ein Planer?). Ohne ticket alle Ticket-Ordner des Dachs.",
      parameters: { type: "object", properties: { ticket: { type: "integer", description: "Ticket-Nummer, optional" } }, required: [] },
      async execute(_id, params, _signal, _upd, ctx) { return zeigen(ctx, params); },
    });

    pi.registerTool({
      name: "ks_sitzung_melden",
      label: "KS Sitzung melden",
      description: "Pi GUI: gibt einen Text an einen laufenden oder ruhenden Thread in einem Ticket-Ordner weiter (Manager an Planer). Nur nach Hans' Ja.",
      parameters: {
        type: "object",
        properties: {
          ticket: { type: "integer", description: "Ticket-Nummer des Ziel-Ordners" },
          sitzung: { type: "string", description: "Sitzungs-Kennung statt ticket" },
          text: { type: "string", description: "Text der Weitergabe" },
        },
        required: ["text"],
      },
      async execute(_id, params, _signal, _upd, ctx) { return melden(ctx, params); },
    });

    pi.registerTool({
      name: "ks_pi_fassung",
      label: "KS Pi-GUI-Fassung",
      description: "Pi GUI: nennt installierte, geprüfte und neueste Pi-GUI-Fassung samt Release-Notizen der neuesten. Erster Schritt des Managers.",
      parameters: { type: "object", properties: {}, required: [] },
      async execute(_id, _params, _signal, _upd, ctx) { return fassungAuskunft(ctx); },
    });
  };
}

const standard = baueSitzung({});
export default function ksSitzung(pi) {
  return standard(pi);
}
