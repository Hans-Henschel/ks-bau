// Node-Treiber fuer tests/test_pi_sitzung.py (W-DELEGATOR-PI-1, E1 bis E3). Kein Messwerkzeug der App,
// sondern die Naht fuer Electron: eine Attrappe von `electron` und `window.piApp`, die das ECHTE
// Renderer-Skript aus ks_sitzung.js in einem vm-Kontext ausfuehrt. Aufruf (Arbeitsordner = Test-Ordner,
// darin .pi/extensions/ks_sitzung.js, ks_kontext_melder.js und package.json {"type":"module"}):
//   node sitzung_treiber.mjs '<json: {szenario, ...Optionen}>'   -> druckt ein JSON-Ergebnis
import vm from "node:vm";
import fs from "node:fs";
import path from "node:path";

const P = JSON.parse(process.argv[2]);
const BASIS = process.cwd();
const DACH = path.join(BASIS, "Bau.worktrees");
const W = { lastError: P.alterFehler, lastSid: null, version: P.version || "1.0.1", n: 0, ws: [], aufrufe: [], notify: [], ereignisse: [], pi: {}, ctx: {} };

function mkPi() {
  const h = {}; const t = {}; const nach = [];
  return {
    h, t, nach,
    on: (n, f) => { (h[n] = h[n] || []).push(f); },
    registerTool: (d) => { t[d.name] = d; },
    sendUserMessage: (x, o) => { nach.push({ x, o }); },
  };
}
async function feuer(pi, name, ev, ctx) { for (const f of pi.h[name] || []) await f(ev, ctx); }

function zustand(extra) {
  return { selectedSessionId: W.gewaehlt || "", lastError: W.lastError, runtimeByWorkspace: { ws0: { models: [{ providerId: "mock", modelId: "mock-a", available: true }, { providerId: "mock", modelId: "mock-b", available: true }, { providerId: "mock", modelId: "mock-x", available: false }] } }, ...(extra || {}), workspaces: W.ws.map((w) => ({ id: w.id, path: w.path, name: w.name, sessions: w.sessions.map((s) => ({ ...s })) })) };
}
function logge(a, b) { W.aufrufe.push([a, b]); W.ereignisse.push(a + (b && b.tag ? ":" + b.tag : "")); }

const piApp = {
  getState: async () => zustand(),
  selectSession: async () => zustand(),
  addWorkspacePath: async (p) => {
    logge("addWorkspacePath", { p, tag: path.basename(p) });
    if (P.addFehler) return zustand({ lastError: P.addFehler });
    if (!W.ws.find((w) => w.path === p)) W.ws.push({ id: "ws" + (++W.n), path: p, name: path.basename(p), sessions: [] });
    if (!P.bleibtAlt) W.lastError = undefined; // die App loescht den Fehler bei Erfolg (Memo M7)
    return zustand();
  },
  startThread: async (inp) => {
    const ws = W.ws.find((w) => w.id === inp.rootWorkspaceId);
    logge("startThread", { inp, tag: ws ? path.basename(ws.path) : "?" });
    if (inp.modelId === "nope") { W.lastError = "Unknown model " + inp.provider + ":" + inp.modelId; return zustand(); }
    if (!P.bleibtAlt) W.lastError = undefined;
    const sid = "sid-" + (++W.n);
    W.lastSid = sid;
    const ist = P.istModell ? P.istModell.split("/") : [inp.provider, inp.modelId];
    ws.sessions.push({ id: sid, status: "running", archivedAt: null, title: inp.prompt.slice(0, 20), config: P.configFehlt ? undefined : { provider: ist[0], modelId: ist[1] } });
    W.gewaehlt = sid;
    // Die neue Sitzung laedt ihre eigene Erweiterungs-Instanz (wie die App je Thread).
    const kpi = mkPi(); W.pi[sid] = kpi; ext(kpi);
    const kctx = { cwd: ws.path, sessionManager: { getSessionId: () => sid }, ui: { notify: (m) => W.notify.push([sid, m]) }, model: { provider: ist[0], id: ist[1] } };
    W.ctx[sid] = kctx;
    await feuer(kpi, "session_start", { type: "session_start" }, kctx);
    if (P.frueh) await feuer(kpi, "agent_end", {}, kctx); // Lauf endet, bevor startThread zurueckkehrt (E1-Lauf)
    if (P.beleg !== false) {
      setTimeout(() => { W.ereignisse.push("turn_start:" + ws.path.split(path.sep).pop()); feuer(kpi, "turn_start", {}, kctx); }, P.belegMs || 20);
    }
    return zustand();
  },
};
for (const n of P.fehlt || []) delete piApp[n];

const electron = {
  app: { getVersion: () => W.version },
  BrowserWindow: { getAllWindows: () => (P.keinFenster ? [] : [{ isDestroyed: () => false, webContents: { executeJavaScript: (js) => vm.runInNewContext(js, { window: { piApp } }) } }]) },
};

const modul = await import("./.pi/extensions/ks_sitzung.js");
const ghAntwort = P.ghAntwort;
const factory = modul.baueSitzung({
  electron: () => { if (P.keinElectron) throw new Error("nur in Pi GUI; im CLI öffnet `--oeffnen pi` ein Fenster ohne Rolle"); return electron; },
  gh: async () => { if (P.ghFehler) throw new Error(P.ghFehler); return ghAntwort; },
  belegWarteMs: P.belegWarteMs === undefined ? 2000 : P.belegWarteMs,
});
function ext(pi) { factory(pi); }

// Ordner anlegen: DACH/971 (Chef), DACH/<nr> mit Auftrag.md
fs.mkdirSync(path.join(DACH, "971"), { recursive: true });
for (const nr of P.ordner || ["900", "901", "902"]) {
  if (P.junction === nr) { // Ziel liegt ausserhalb des Dachs, im Dach nur eine Junction
    const fern = path.join(BASIS, "woanders", nr);
    fs.mkdirSync(fern, { recursive: true });
    fs.writeFileSync(path.join(fern, "Auftrag.md"), "Auftrag " + nr);
    fs.symlinkSync(fern, path.join(DACH, nr), "junction");
    continue;
  }
  fs.mkdirSync(path.join(DACH, nr), { recursive: true });
  if (!(P.ohneAuftrag || []).includes(nr)) fs.writeFileSync(path.join(DACH, nr, "Auftrag.md"), "Auftrag " + nr);
}
for (const v of P.vorhanden || []) {
  W.ws.push({ id: "ws" + (++W.n), path: path.join(DACH, String(v.ticket)), name: String(v.ticket), sessions: (v.sessions || []).map((s, i) => ({ id: "alt-" + v.ticket + "-" + i, status: s.status || "idle", archivedAt: s.archivedAt || null, title: "alt", config: { provider: "mock", modelId: "mock-a" } })) });
}

const chef = mkPi(); ext(chef);
const chefCtx = { cwd: path.join(DACH, "971"), sessionManager: { getSessionId: () => "chef-1" }, ui: { notify: (m) => W.notify.push(["chef-1", m]) }, model: { provider: "mock", id: "mock-a" } };
await feuer(chef, "session_start", { type: "session_start" }, chefCtx);

async function ruf(pi, name, params, ctx) {
  try {
    const r = await pi.t[name].execute("id", params, null, null, ctx);
    return { ok: true, text: r.content[0].text, details: r.details };
  } catch (e) {
    return { ok: false, fehler: String((e && e.message) || e) };
  }
}
const startPar = (nr, extra) => ({ ticket: nr, rolle: P.rolle || "planer", modell: P.modell === undefined ? "mock/mock-a" : P.modell, ...(extra || {}) });
const zaehle = (n) => W.aufrufe.filter((a) => a[0] === n).length;
const aus = (o) => console.log(JSON.stringify({ ...o, aufrufe: W.aufrufe.map((a) => a[0]), ereignisse: W.ereignisse, notify: W.notify }));

const S = {
  async start() {
    const r = await ruf(chef, "ks_sitzung_start", startPar(P.ticket === undefined ? 900 : P.ticket), chefCtx);
    aus({ r, startThread: zaehle("startThread"), addWorkspace: zaehle("addWorkspacePath"), startEingabe: (W.aufrufe.find((a) => a[0] === "startThread") || [])[1], addPfad: (W.aufrufe.find((a) => a[0] === "addWorkspacePath") || [])[1], dach: DACH });
  },
  async parallel() {
    const [a, b] = await Promise.all([ruf(chef, "ks_sitzung_start", startPar(900), chefCtx), ruf(chef, "ks_sitzung_start", startPar(901), chefCtx)]);
    aus({ a, b });
  },
  async chef_ende() {
    const r = await ruf(chef, "ks_sitzung_start", startPar(900), chefCtx);
    const davor = W.aufrufe.length;
    await feuer(chef, "agent_end", { aborted: true }, chefCtx); // Stop-Knopf im Chef
    await feuer(chef, "session_shutdown", {}, chefCtx);         // Chef archiviert / geschlossen
    const G = globalThis.__ksSitzung; const mini = r.details && r.details.sitzung;
    // Der Mini bleibt vollstaendig im Register (Sitzung + Beleg), der Chef ist aufgeraeumt.
    aus({ r, neueAufrufe: W.aufrufe.slice(davor).map((a) => a[0]), miniPi: Object.keys(G.sessions).includes(mini), miniBeleg: !!G.belege[mini], chefImRegister: Object.keys(G.sessions).includes("chef-1"), sitzung: mini });
  },
  async child() {
    const m = await ruf(chef, "ks_sitzung_start", startPar(900), chefCtx); // Mini
    const mini = m.details.sitzung;
    const c = await ruf(W.pi[mini], "ks_sitzung_start", { ticket: 901, rolle: "ticket", modell: "mock/mock-a" }, W.ctx[mini]);
    const kind = c.details.sitzung;
    if (P.miniGeschlossen) await feuer(W.pi[mini], "session_shutdown", {}, W.ctx[mini]);
    await feuer(W.pi[kind], "agent_end", {}, W.ctx[kind]);
    if (P.zweimal) { await feuer(W.pi[kind], "agent_end", {}, W.ctx[kind]); await feuer(W.pi[kind], "agent_end", {}, W.ctx[kind]); } // weitere Turn-Enden
    await feuer(W.pi[mini], "agent_end", {}, W.ctx[mini]); // Ende des Mini-Laufs (Rolle mini meldet nicht)
    await feuer(chef, "agent_end", {}, chefCtx);            // Chef-Lauf nach der Zeile: kein Pingpong
    aus({ m, c, miniNach: W.pi[mini].nach, chefNach: chef.nach, kindOrdner: path.basename(W.ctx[kind].cwd) });
  },
  async child_helfer() {
    const m = await ruf(chef, "ks_sitzung_start", startPar(900), chefCtx);
    const mini = m.details.sitzung;
    const c = await ruf(W.pi[mini], "ks_sitzung_start", { ticket: 901, rolle: "ticket", modell: "mock/mock-a" }, W.ctx[mini]);
    const kind = c.details.sitzung; const kcwd = W.ctx[kind].cwd;
    const fremd = async (sid) => { const pi = mkPi(); ext(pi); const ctx = { cwd: kcwd, sessionManager: { getSessionId: () => sid }, ui: { notify: (x) => W.notify.push([sid, x]) } }; W.pi[sid] = pi; W.ctx[sid] = ctx; await feuer(pi, "session_start", {}, ctx); return [pi, ctx]; };
    const n = () => W.pi[mini].nach.length;
    const [hp, hc] = await fremd("helfer-1");           // create_child_thread im Child-Ordner
    await feuer(hp, "agent_end", {}, hc);
    const nachHelfer = n();                             // Helfer endet vor dem Child: keine Zeile
    await feuer(W.pi[kind], "agent_end", {}, W.ctx[kind]);
    const nachChild = n();
    const [xp, xc] = await fremd("hand-1");             // spaetere Hand-Sitzung im selben Ordner
    await feuer(xp, "agent_end", {}, xc);
    const nachHand = n();
    await feuer(W.pi[kind], "session_shutdown", {}, W.ctx[kind]); // Child weg: Zuordnung veraltet
    const [yp, yc] = await fremd("hand-2");
    await feuer(yp, "agent_end", {}, yc);
    const nachVeraltet = n();
    aus({ nachHelfer, nachChild, nachHand, nachVeraltet, meldeAn: Object.keys(globalThis.__ksSitzung.meldeAn) });
  },
  async aufraeumen() {
    const m = await ruf(chef, "ks_sitzung_start", startPar(900, { rolle: "ticket" }), chefCtx);
    const sid = m.details.sitzung; const G = globalThis.__ksSitzung;
    const vorher = { beleg: !!G.belege[sid], meldeAn: Object.keys(G.meldeAn).length, sessions: Object.keys(G.sessions).includes(sid) };
    await feuer(W.pi[sid], "session_shutdown", {}, W.ctx[sid]);
    aus({ vorher, nachher: { beleg: !!G.belege[sid], warter: Object.keys(G.warter).includes(sid), meldeAn: Object.keys(G.meldeAn).length, sessions: Object.keys(G.sessions).includes(sid) } });
  },
  async warten_shutdown() {
    const t0 = Date.now();
    const lauf = ruf(chef, "ks_sitzung_start", startPar(900), chefCtx);
    while (!W.lastSid) await new Promise((r) => setTimeout(r, 10)); // Zustand abwarten, nicht schlafen
    await feuer(W.pi[W.lastSid], "session_shutdown", {}, W.ctx[W.lastSid]);
    const r = await lauf;
    aus({ r, dauerMs: Date.now() - t0, warter: Object.keys(globalThis.__ksSitzung.warter).length });
  },
  async modellfehler_dann_ordner() {
    const a = await ruf(chef, "ks_sitzung_start", startPar(900, { modell: "mock/nope" }), chefCtx);
    const b = await ruf(chef, "ks_sitzung_start", startPar(901), chefCtx);
    const c = await ruf(chef, "ks_sitzung_start", startPar(902, { modell: "mock/nope" }), chefCtx);
    const d = await ruf(chef, "ks_sitzung_start", startPar(902, { modell: "mock/nope" }), chefCtx);
    aus({ a, b, c, d });
  },
  async melden() {
    const m = await ruf(chef, "ks_sitzung_start", startPar(900), chefCtx);
    const mini = m.details.sitzung;
    const nachTicket = await ruf(chef, "ks_sitzung_melden", { ticket: 900, text: "Hans sagt: weiter" }, chefCtx);
    const nachSitzung = await ruf(chef, "ks_sitzung_melden", { sitzung: mini, text: "zweite" }, chefCtx);
    const unbekannt = await ruf(chef, "ks_sitzung_melden", { ticket: 902, text: "x" }, chefCtx);
    const fpi = mkPi(); ext(fpi); // Sitzung ausserhalb jedes Ticket-Dachs (Hauptordner o. ae.)
    await feuer(fpi, "session_start", {}, { cwd: path.join(BASIS, "woanders"), sessionManager: { getSessionId: () => "fremd-1" }, ui: { notify: () => {} } });
    const fremd = await ruf(chef, "ks_sitzung_melden", { sitzung: "fremd-1", text: "x" }, chefCtx);
    const leer = await ruf(chef, "ks_sitzung_melden", { ticket: 900, text: "  " }, chefCtx);
    let geschlossen = null;
    if (P.miniGeschlossen) {
      await feuer(W.pi[mini], "session_shutdown", {}, W.ctx[mini]);
      geschlossen = await ruf(chef, "ks_sitzung_melden", { ticket: 900, text: "x" }, chefCtx);
    }
    aus({ nachTicket, nachSitzung, unbekannt, leer, geschlossen, miniNach: W.pi[mini].nach, fremd });
  },
  async zeigen() {
    await ruf(chef, "ks_sitzung_start", startPar(900), chefCtx);
    const alle = await ruf(chef, "ks_sitzung_zeigen", {}, chefCtx);
    const eins = await ruf(chef, "ks_sitzung_zeigen", { ticket: 900 }, chefCtx);
    const leer = await ruf(chef, "ks_sitzung_zeigen", { ticket: 902 }, chefCtx);
    aus({ alle, eins, leer });
  },
  async verweigert() {
    const start = await ruf(chef, "ks_sitzung_start", startPar(900), chefCtx);
    const zeigen = await ruf(chef, "ks_sitzung_zeigen", {}, chefCtx);
    const melden = await ruf(chef, "ks_sitzung_melden", { ticket: 900, text: "x" }, chefCtx);
    aus({ start, zeigen, melden });
  },
  async fassung() {
    const r = await ruf(chef, "ks_pi_fassung", {}, chefCtx);
    aus({ r });
  },
  async eingaben() {
    const out = {};
    for (const [k, par] of Object.entries(P.faelle)) out[k] = await ruf(chef, "ks_sitzung_start", par, chefCtx);
    aus({ out, startThread: zaehle("startThread") });
  },
  async cli() {
    // Standard-Export wie vom Pi-CLI geladen: Electron fehlt, Laden darf nicht werfen, Werkzeuge verweigern laut.
    const std = mkPi(); modul.default(std);
    await feuer(std, "session_start", {}, chefCtx);
    const r = await ruf(std, "ks_sitzung_start", startPar(900), chefCtx);
    const z = await ruf(std, "ks_sitzung_zeigen", {}, chefCtx);
    aus({ r, z, werkzeuge: Object.keys(std.t) });
  },
};

async function melderSzenario() {
  const m = await import("./.pi/extensions/ks_kontext_melder.js");
  const pi = mkPi(); m.default(pi);
  const schritte = [];
  for (const u of P.usages) {
    const ctx = { cwd: BASIS, getContextUsage: () => u, ui: { notify: () => {} } };
    const r = await pi.h.context[0]({ messages: [{ role: "user", content: "hallo" }] }, ctx);
    schritte.push(r ? r.messages.slice(1).map((x) => x.content) : null);
  }
  const werkzeug = {};
  for (const [i, u] of (P.werkzeugUsages || []).entries()) {
    const r = await pi.t.ks_fuellstand.execute("id", {}, null, null, { getContextUsage: () => u });
    werkzeug[i] = r.content[0].text;
  }
  const einordnung = (P.einordnung || []).map((u) => m.fuellstandAus(u));
  console.log(JSON.stringify({ schritte, werkzeug, einordnung, werkzeuge: Object.keys(pi.t) }));
}

if (P.szenario === "melder") await melderSzenario();
else if (S[P.szenario]) await S[P.szenario]();
else { console.error("unbekanntes Szenario " + P.szenario); process.exit(2); }
