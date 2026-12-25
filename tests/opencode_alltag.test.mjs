// W-OC-TITEL-SOFORT-1 — Node-Test für .opencode/plugins/ks_session_title/index.js.
// Umstellung der Alt-Szenarien (W-OC-TITEL-VOLLFORM-1) auf die NEUE Achse:
//   Titel = GENAU der Brückenwert (kein Thema, kein Anhang), geschrieben SOFORT
//   bei session.created; abweichende Titel (Agent-Erfindung, Hand-Rename) setzt
//   der session.renamed-Abgleich zurück; SUB-Sitzungen (parentID oder
//   KS_OC_SITZUNG_ART=sub) werden NIE angefasst — 0 Updates, 0 Brückenaufrufe.
// V2 session.get/update (direct values) + event.data.sessionID; REALE
// Python-Brücke via scripts/session_label.py, kein npm-Install.
// Die Handler-Seam erlaubt auch gleichzeitige Events/Dispose ohne Host-Prozess;
// ein zusätzlicher Setup-Test unten prüft die echte V2-Subscription.
// Aufruf: node tests/opencode_alltag.test.mjs

const PLUGIN_URL = new URL("../.opencode/plugins/ks_session_title/index.js", import.meta.url);
// Der Test simuliert Router-Sitzungen: kein geerbtes Sub-Kennzeichen aus dem
// aufrufenden KS-Adapter darf die Baseline veraendern.
const ambientSitzungArt = process.env.KS_OC_SITZUNG_ART;
delete process.env.KS_OC_SITZUNG_ART;
process.once("exit", () => {
  if (ambientSitzungArt === undefined) delete process.env.KS_OC_SITZUNG_ART;
  else process.env.KS_OC_SITZUNG_ART = ambientSitzungArt;
});

// Szenario-Zaehler + Fehlerliste
let checks = 0;
const fehler = [];

function pruefe(name, cond, detail) {
  checks++;
  if (!cond) fehler.push(name + (detail ? " :: " + detail : ""));
  console.log((cond ? "PASS " : "FAIL ") + name + (cond ? "" : " :: " + String(detail)));
}

// --- Mock: belegter 2.4.4-Vertrag (MESSUNG E2 R6) ---------------------------
// ctx.session.get({sessionID}) -> SessionInfo, location.directory
// ctx.session.update({sessionID,title}) -> SessionInfo; Fehler werfen.
// V2 console.error statt app.log: nur an dieser Systemgrenze abfangen.

function baueClient() {
  const store = new Map();
  const getRuf = [];
  const updateRuf = [];
  const logs = [];
  const getOverride = new Map(); // id -> async fn

  const client = {
    _store: store,
    _getRuf: getRuf,
    _updateRuf: updateRuf,
    _logs: logs,
    _getOverride: getOverride,
    _setze(id, felder) {
      // time.created bewusst OHNE Zahl (undefined): die Szenarien ohne Zeit-
      // Anker prüfen den RÜCKFALL-Weg (Brücke ohne Zeit = --set-cwd, nur
      // Setname). Reale OpenCode-Sessions tragen eine echte Epoch-ms-Zahl —
      // die Vollform-Szenarien S13/S15 setzen sie explizit.
      store.set(id, { id, projectID: "p", version: "1", time: { created: undefined, updated: 0 },
        ...store.get(id), ...felder });
    },
    _snap(id) {
      const s = store.get(id);
      return s ? { ...s, time: { ...s.time } } : null;
    },
    _updates(id) { return updateRuf.filter((u) => u.id === id); },
    _warns(id) { return logs.filter((l) => l.level === "warn" && (!id || (l.extra && l.extra.sessionId === id))); },
    session: {
      async get(args) {
        const id = args.sessionID;
        getRuf.push(id);
        const ov = getOverride.get(id);
        // Existing fault/race scenarios supply a boundary response. Convert
        // only that fixture protocol; the production handler gets V2 values.
        const response = ov ? await ov(args) : {data: store.get(id)};
        if (response.error) throw Error(response.error.message);
        const s = response.data;
        if (!s) throw Error("not found: " + id);
        const value = JSON.parse(JSON.stringify(s));
        value.location = {directory: value.directory};
        delete value.directory;
        return value;
      },
      async update(args) {
        const id = args.sessionID;
        const titel = args.title;
        updateRuf.push({ id, title: titel });
        const s = store.get(id);
        if (!s) throw Error("not found: " + id);
        s.title = titel;
        return { ...s, location: {directory:s.directory} };
      },
    },

  };
  return client;
}

function ev(type, props) {
  // Translate the old scenario labels, not the production API. Every event
  // passed into the real handler has the measured V2 data.sessionID shape.
  return { type: type === "session.updated" ? "session.renamed" : type,
    data: props.info ? {sessionID:props.info.id} : props };
}

// --- Factory laden -------------------------------------------------------------
let mod;
try {
  mod = await import(PLUGIN_URL.href);
} catch (e) {
  console.error("IMPORT-FEHLER: " + (e && e.stack ? e.stack : e));
  process.exit(1);
}
const factory = mod && mod.createHandlers;
pruefe("Export: V2 setup + testbare Produktionshandler",
  mod.default?.id === "ks-session-title" && typeof mod.default.setup === "function"
  && typeof factory === "function");
if (typeof factory !== "function") process.exit(1);

async function baueHooks(client) {
  const originalError = console.error;
  console.error = (...args) => {
    client._logs.push({level: args[1], message: args[2], extra: JSON.parse(args[3] || "{}")});
  };
  const handlers = factory({location:{directory:"G:/01_Agent"}, session:client.session});
  return {
    event: ({event}) => handlers.event(event),
    async dispose() {try {await handlers.dispose();} finally {console.error = originalError;}},
  };
}

const HAUPT_DIR = "G:\\01_Agent";

// S13/S15 Zeitanker: derselbe ISO-Zeitpunkt wie pytest-T2 (Winter, UTC +1h
// Europe/Berlin), damit der erwartete Titel quellenübergreifend belegt ist.
const ZEIT_MS = Date.parse("2026-01-15T20:46:00Z");
const ZEIT_BERLIN = "2026-01-15 21:46";

// Hilfs-Schutz für die Env-/PATH-Manipulationen der Sub-Szenarien.
async function mitUmgeworfenemEnv(aenderungen, arbeit) {
  const zurueck = {};
  for (const [name, wert] of Object.entries(aenderungen)) {
    zurueck[name] = process.env[name];
    if (wert === undefined) delete process.env[name];
    else process.env[name] = wert;
  }
  try {
    await arbeit();
  } finally {
    for (const [name, wert] of Object.entries(zurueck)) {
      if (wert === undefined) delete process.env[name];
      else process.env[name] = wert;
    }
  }
}

// --- S1 (NEU): Created schreibt SOFORT; abweichender Titel wird zurückgesetzt ---
{
  const c = baueClient();
  c._setze("s1", { directory: HAUPT_DIR, title: "New session - 2026-09-14T10:00:00.000Z" });
  const hooks = await baueHooks(c);
  await hooks.event({ event: ev("session.created", { info: c._snap("s1") }) });
  pruefe("S1 Sofort-Titel: Created schreibt GENAU EINEN Write", c._updates("s1").length === 1,
    JSON.stringify(c._updates("s1")));
  pruefe("S1 Sofort-Titel: Titel = Brückenwert (main, kein Default bleibt stehen)",
    c._updates("s1")[0] && c._updates("s1")[0].title === "main",
    JSON.stringify(c._updates("s1")));
  // Titel-Agent liefert später ein Thema (Bare-Write des Hosts, ohne Re-Check):
  c._setze("s1", { title: "Titel-Anpassung pruefen" });
  await hooks.event({ event: ev("session.updated", { info: c._snap("s1") }) });
  pruefe("S1 Abweichender Titel: GENAU EIN weiterer Write zurück auf Brückenwert",
    c._updates("s1").length === 2 && c._updates("s1")[1].title === "main",
    JSON.stringify(c._updates("s1")));
  await hooks.event({ event: ev("session.idle", { sessionID: "s1" }) });
  pruefe("S1 Idle am Fixpunkt schreibt nicht", c._updates("s1").length === 2);
  await hooks.dispose();
}

// --- S2 (NEU): Sub-Art 1 — Kind-Sitzung (parentID) wird NIE angefasst ----------
{
  const c = baueClient();
  // Kind-Default-Titel ist NICHT immer „Child session - …" (Vorab-Messung M4a,
  // z. B. „… (@general subagent)") — der Titel-Text ist bewusst KEIN Signal.
  const def = "Unterauftrag (@general subagent)";
  c._setze("s2", { directory: HAUPT_DIR, parentID: "router-eltern", title: def });
  const hooks = await baueHooks(c);
  await mitUmgeworfenemEnv({ PATH: "" }, async () => {
    // PATH leer: liefe der Filter nicht VOR der Brücke, würde der Brückenaufruf
    // scheitern und einen „set prefix bridge failed“-Warn schreiben —
    // 0 Warns + 0 Updates beweisen: kein Update, kein Brückenaufruf (E6).
    await hooks.event({ event: ev("session.created", { info: c._snap("s2") }) });
    await hooks.event({ event: ev("session.idle", { sessionID: "s2" }) });
    c._setze("s2", { title: "Fremdes Thema" });
    await hooks.event({ event: ev("session.updated", { info: c._snap("s2") }) });
  });
  pruefe("S2 parentID: 0 Updates (Created/Idle/Updated)", c._updates("s2").length === 0,
    JSON.stringify(c._updates("s2")));
  pruefe("S2 parentID: 0 Brückenaufrufe (kein bridge failed-Warn)", c._warns("s2").length === 0,
    JSON.stringify(c._logs));
  pruefe("S2 parentID: Titel unangetastet", c._snap("s2").title === "Fremdes Thema");
  await hooks.dispose();
}

// --- S-run (NEU): Sub-Art 2 — KS-Marke KS_OC_SITZUNG_ART=sub --------------------
{
  const c = baueClient();
  c._setze("srun", { directory: HAUPT_DIR, title: "Werkzeug-Lauf" });
  const hooks = await baueHooks(c);
  await mitUmgeworfenemEnv({ PATH: "", KS_OC_SITZUNG_ART: "sub" }, async () => {
    await hooks.event({ event: ev("session.updated", { info: c._snap("srun") }) });
  });
  pruefe("S-run Marke: 0 Updates", c._updates("srun").length === 0,
    JSON.stringify(c._updates("srun")));
  pruefe("S-run Marke: 0 Brückenaufrufe (kein bridge failed-Warn)", c._warns("srun").length === 0,
    JSON.stringify(c._logs));
  // Gegenprobe: dieselbe Session ohne Marke und ohne parentID = Router → Titel.
  await mitUmgeworfenemEnv({ KS_OC_SITZUNG_ART: undefined }, async () => {
    await hooks.event({ event: ev("session.updated", { info: c._snap("srun") }) });
  });
  pruefe("S-run Gegenprobe ohne Marke: Router bekommt den Skript-Titel",
    c._updates("srun").length === 1 && c._updates("srun")[0].title === "main",
    JSON.stringify(c._updates("srun")));
  await hooks.dispose();
}

// --- S3: Doppelte/parallele Events + eigenes Updated-Echo ---------------------
{
  const c = baueClient();
  c._setze("s3", { directory: HAUPT_DIR, title: "Thema Parallel" });
  const hooks = await baueHooks(c);
  const p1 = hooks.event({ event: ev("session.updated", { info: c._snap("s3") }) });
  await hooks.event({ event: ev("session.updated", { info: c._snap("s3") }) });
  await hooks.event({ event: ev("session.idle", { sessionID: "s3" }) });
  await p1;
  pruefe("S3 Parallele Events: GENAU ein Write, Titel = Brückenwert",
    c._updates("s3").length === 1 && c._updates("s3")[0].title === "main",
    JSON.stringify(c._updates("s3")));
  // Eigenes Updated-Echo (Host publiziert den Patch): nur Lesepruefung, kein Write.
  const updVorEcho = c._updates("s3").length;
  const getVorEcho = c._getRuf.filter((x) => x === "s3").length;
  await hooks.event({ event: ev("session.updated", { info: c._snap("s3") }) });
  pruefe("S3 Eigenes Echo: kein weiterer Write bei Fixpunkt",
    c._updates("s3").length === updVorEcho,
    JSON.stringify(c._updates("s3")));
  pruefe("S3 Eigenes Echo: hat frisch gelesen (Lesepruefung)",
    c._getRuf.filter((x) => x === "s3").length === getVorEcho + 1);
  await hooks.dispose();
}

// --- S4: SDK-Fehler nicht als Erfolg ------------------------------------------
{
  const c = baueClient();
  c._setze("s4", { directory: HAUPT_DIR, title: "Fehlerfall" });
  c._getOverride.set("s4", async () => ({ data: null, error: { message: "boom get" } }));
  const hooks = await baueHooks(c);
  await hooks.event({ event: ev("session.updated", { info: c._snap("s4") }) });
  pruefe("S4 GET-Fehler: kein Write", c._updates("s4").length === 0);
  pruefe("S4 GET-Fehler: sichtbarer Warn-Log mit sessionId",
    c._warns("s4").length >= 1 && c._warns("s4")[0].extra.sessionId === "s4",
    JSON.stringify(c._logs));
  await hooks.dispose();
}
{
  const c = baueClient();
  c._setze("s5", { directory: HAUPT_DIR, title: "Patch-Fehler" });
  const origUpdate = c.session.update;
  c.session.update = async (args) => {
    // Fehler-Antwort, aber WEITERHIN aufzeichnen (sonst verliert der Test die Spur).
    const id = args.sessionID;
    c._updateRuf.push({ id, title: args.title });
    throw Error("boom patch");
  };
  const hooks = await baueHooks(c);
  await hooks.event({ event: ev("session.updated", { info: c._snap("s5") }) });
  pruefe("S5 PATCH-Fehler: kein Erfolg vorgetaeuscht, genau 1 Versuch",
    c._updates("s5").length === 1,
    JSON.stringify(c._updates("s5")));
  pruefe("S5 PATCH-Fehler: Warn-Log vorhanden", c._warns("s5").length >= 1,
    JSON.stringify(c._logs));
  await hooks.dispose();
}

// --- S6: Leeres Thema — Titel = Brückenwert, kein Fülltext ---------------------
{
  const c = baueClient();
  c._setze("s6", { directory: "G:\\01_Agent", title: "" });
  const hooks = await baueHooks(c);
  await hooks.event({ event: ev("session.updated", { info: c._snap("s6") }) });
  pruefe("S6 Leeres Thema: Titel = Brückenwert (main), kein Fülltext/Trenner",
    c._updates("s6").length === 1 && c._updates("s6")[0].title === "main",
    JSON.stringify(c._updates("s6")));
  await hooks.dispose();
}

// --- S7 (NEU): Manuelles Rename an Router — Hand-Titel wird ersetzt (H1) ------
{
  const c = baueClient();
  c._setze("s7", { directory: HAUPT_DIR, title: "Mein manuelles Thema" });
  const hooks = await baueHooks(c);
  await hooks.event({ event: ev("session.updated", { info: c._snap("s7") }) });
  pruefe("S7 Manuelles Rename: Hand-Titel durch Skript-Titel ersetzt (H1 = ja)",
    c._updates("s7").length === 1 && c._updates("s7")[0].title === "main",
    JSON.stringify(c._updates("s7")));
  await hooks.dispose();
}

// --- S8 (NEU): Bereits praefixierter Titel ist abweichend → Zurücksetzung ------
{
  const c = baueClient();
  c._setze("s8", { directory: "G:\\01_Agent", title: "main | Thema X" });
  const hooks = await baueHooks(c);
  await hooks.event({ event: ev("session.updated", { info: c._snap("s8") }) });
  pruefe("S8 Abweichender Titel (alt-Format): zurückgesetzt auf Brückenwert",
    c._updates("s8").length === 1 && c._updates("s8")[0].title === "main",
    JSON.stringify(c._updates("s8")));
  // Danach Fixpunkt: Echo des zurückgesetzten Titels schreibt nicht.
  c._setze("s8", { title: "main" });
  await hooks.event({ event: ev("session.updated", { info: c._snap("s8") }) });
  pruefe("S8 Echo am Fixpunkt schreibt nicht", c._updates("s8").length === 1,
    JSON.stringify(c._updates("s8")));
  await hooks.dispose();
}

// --- S9: 1:1-Weiterreichung (Hans-Nachtrag) — main, unbekannt, R-N -------------
{
  const c = baueClient();
  c._setze("s9", { directory: "G:/01_Agent", title: "Hauptthema" });
  c._setze("s10", { directory: "C:/sonstwo", title: "Fremdthema" });
  c._setze("s11", { directory: "G:/01_Agent/sub", title: "Tiefer" });
  const hooks = await baueHooks(c);
  await hooks.event({ event: ev("session.updated", { info: c._snap("s9") }) });
  await hooks.event({ event: ev("session.updated", { info: c._snap("s10") }) });
  await hooks.event({ event: ev("session.updated", { info: c._snap("s11") }) });
  const u9 = c._updates("s9");
  const u10 = c._updates("s10");
  const u11 = c._updates("s11");
  pruefe("S9 main 1:1", u9.length === 1 && u9[0].title === "main", JSON.stringify(u9));
  pruefe("S9 unbekannt 1:1 (?? wird weitergereicht, nicht geprueft)",
    u10.length === 1 && u10[0].title === "??", JSON.stringify(u10));
  pruefe("S9 main-Unterordner 1:1", u11.length === 1 && u11[0].title === "main", JSON.stringify(u11));
  await hooks.dispose();
}

// --- S10: Session deleted waehrend laufendem Abgleich --------------------------
{
  const c = baueClient();
  c._setze("s12", { directory: HAUPT_DIR, title: "Stirbt bald" });
  let loeseGet;
  c._getOverride.set("s12", () => new Promise((r) => { loeseGet = r; }));
  const hooks = await baueHooks(c);
  const p = hooks.event({ event: ev("session.updated", { info: c._snap("s12") }) });
  await hooks.event({ event: ev("session.deleted", { info: c._snap("s12") }) });
  loeseGet({ data: JSON.parse(JSON.stringify(c._snap("s12"))), error: null });
  await p;
  pruefe("S10 Deleted waehrend Lauf: kein Write nach Delete", c._updates("s12").length === 0,
    JSON.stringify(c._updates("s12")));
  // Folge-Event nach Delete: GET liefert 404 (Session weg) -> kein Write, kein Crash.
  c._getOverride.set("s12", async () => ({ data: null, error: { message: "not found: s12" } }));
  await hooks.event({ event: ev("session.updated", { info: c._snap("s12") }) });
  pruefe("S10 Nach Delete: weiterer Event unproblematisch", c._updates("s12").length === 0);
  await hooks.dispose();
  pruefe("S10 dispose raeumt ohne Fehler", true);
}

// --- S11: Subprozess-Fehler (kein Python) -> kein Rename, Log ------------------
{
  const c = baueClient();
  c._setze("s13alt", { directory: HAUPT_DIR, title: "Ohne Bruecke" });
  // Bridge hart an der Grenze testen: Werkzeug fehlt -> execFile-Fehlerpfad.
  const orig = process.env.PATH;
  process.env.PATH = "";
  const hooks = await baueHooks(c);
  await hooks.event({ event: ev("session.updated", { info: c._snap("s13alt") }) });
  process.env.PATH = orig;
  pruefe("S11 Brueckenfehler: kein Rename", c._updates("s13alt").length === 0,
    JSON.stringify(c._updates("s13alt")));
  pruefe("S11 Brueckenfehler: sichtbarer Log-Eintrag", c._warns("s13alt").length >= 1,
    JSON.stringify(c._logs));
  // Log traegt keinen Titel-Volltext:
  const logText = JSON.stringify(c._logs);
  pruefe("S11 Log ohne Titel-/Prompt-Volltext", !logText.includes("Ohne Bruecke"),
    logText.slice(0, 200));
  await hooks.dispose();
}

// --- S12: Titel EXAKT gleich Brückenwert (Fixpunkt, eigenes Echo) --------------
{
  const c = baueClient();
  c._setze("s14alt", { directory: "G:\\01_Agent", title: "" });
  const hooks = await baueHooks(c);
  await hooks.event({ event: ev("session.updated", { info: c._snap("s14alt") }) });
  pruefe("S12 Leeres Thema: erster Write nur der Brückenwert",
    c._updates("s14alt").length === 1 && c._updates("s14alt")[0].title === "main",
    JSON.stringify(c._updates("s14alt")));
  // Host publiziert den eigenen Patch: Titel ist jetzt EXAKT der Brückenwert.
  c._setze("s14alt", { title: "main" });
  await hooks.event({ event: ev("session.updated", { info: c._snap("s14alt") }) });
  pruefe("S12 Titel exakt Brückenwert: eigenes Echo loest KEINEN weiteren Write aus",
    c._updates("s14alt").length === 1,
    JSON.stringify(c._updates("s14alt")));
  pruefe("S12 Kein Stapeln: jeder Write bleibt exakt der Brückenwert",
    c._updates("s14alt").every((u) => u.title === "main"),
    JSON.stringify(c._updates("s14alt")));
  await hooks.dispose();
}

// --- S13 (NEU): Vollform mit Zeit — Titel = GENAU der Brückenwert ---------------
{
  const c = baueClient();
  c._setze("s15", {
    directory: HAUPT_DIR,
    title: "Thema mit Zeit",
    time: { created: ZEIT_MS, updated: ZEIT_MS }, // echte Epoch-ms wie im SDK
  });
  const hooks = await baueHooks(c);
  await hooks.event({ event: ev("session.updated", { info: c._snap("s15") }) });
  const voll = c._updates("s15");
  const titel = voll.length === 1 ? voll[0].title : "";
  const seg = titel.split(" | ");
  // Seit W-ABBAU-11 kennt die Brücke kein Feld 3 (Initiative) mehr; der Test lässt
  // es offen (seg.length 2 oder 3). Die exakte Vollform-Feld-Folge ist in pytest
  // belegt (tests/test_session_label.py). NEU (E1): danach kommt KEIN Thema mehr.
  pruefe("S13 Vollform mit Zeit: GENAU EIN Write", voll.length === 1, JSON.stringify(voll));
  console.log("DIAG S13 logs", JSON.stringify(c._logs));
  pruefe("S13 Vollform mit Zeit: Titel = Brückenwert, Feld 1 main, Feld 2 Zeit (UTC→Berlin)",
    seg.length >= 2 && seg[0] === "main" && seg[1] === ZEIT_BERLIN,
    JSON.stringify(voll));
  pruefe("S13 Vollform mit Zeit: nach der Zeit KEIN Thema — höchstens das Initiative-Feld",
    seg.length === 2 || seg.length === 3,
    JSON.stringify(voll));
  pruefe("S13 Vollform mit Zeit: letztes Feld ist nie das alte Thema",
    seg.length >= 1 && seg[seg.length - 1] !== "Thema mit Zeit",
    JSON.stringify(voll));
  // Fixpunkt: Host publiziert den eigenen Patch — Bare-Write DES TATSÄCHLICH
  // geschriebenen Titels → Echo ist nur Leseprüfung, kein zweiter Write.
  c._setze("s15", { title: titel });
  await hooks.event({ event: ev("session.updated", { info: c._snap("s15") }) });
  pruefe("S13 Echo am Fixpunkt schreibt nicht", c._updates("s15").length === 1,
    JSON.stringify(c._updates("s15")));
  // Abweichender Titel danach (Agent/Hand) → Zurücksetzung auf denselben Wert.
  c._setze("s15", { title: "Eigenes Thema" });
  await hooks.event({ event: ev("session.updated", { info: c._snap("s15") }) });
  pruefe("S13 Abweichender Titel: GENAU EIN weiterer Write auf denselben Brückenwert",
    c._updates("s15").length === 2 && c._updates("s15")[1].title === titel,
    JSON.stringify(c._updates("s15")));
  await hooks.dispose();
}

// --- S14 (NEU): ohne Zeit — Rueckfall --set-cwd, Titel = nur der Setname --------
{
  const c = baueClient();
  // time.created bewusst undefined (Alt-/Sonderfall, Bauplan §9 „ohne Zeit“).
  c._setze("s16", { directory: HAUPT_DIR, title: "Thema ohne Zeit" });
  const hooks = await baueHooks(c);
  await hooks.event({ event: ev("session.updated", { info: c._snap("s16") }) });
  pruefe("S14 ohne Zeit: Titel = Brückenwert (Rückfall --set-cwd, nur Setname)",
    c._updates("s16").length === 1 && c._updates("s16")[0].title === "main",
    JSON.stringify(c._updates("s16")));
  await hooks.dispose();
}

// --- S15 (NEU): ??-Ordner MIT Zeit — Titel = GENAU der Brückenwert --------------
{
  const c = baueClient();
  c._setze("s17", {
    directory: "C:/sonstwo",
    title: "Fremdthema",
    time: { created: ZEIT_MS, updated: ZEIT_MS },
  });
  const hooks = await baueHooks(c);
  await hooks.event({ event: ev("session.updated", { info: c._snap("s17") }) });
  pruefe("S15 ??-Ordner mit Zeit: Titel = exakt der Brückenwert, ?? 1:1 durchgereicht",
    c._updates("s17").length === 1
      && c._updates("s17")[0].title === "?? | " + ZEIT_BERLIN,
    JSON.stringify(c._updates("s17")));
  await hooks.dispose();
}

// --- S16 (NEU): Unvollständige Session-Daten → kein Rename (ungeändert geltend) -
{
  const c = baueClient();
  c._setze("s18", { title: "Ohne directory" }); // directory fehlt bewusst
  const hooks = await baueHooks(c);
  await hooks.event({ event: ev("session.updated", { info: c._snap("s18") }) });
  pruefe("S16 Unvollständige Daten: kein Rename", c._updates("s18").length === 0,
    JSON.stringify(c._updates("s18")));
  await hooks.dispose();
}

// S17: default.setup really subscribes to V2 events and cleanup stops it.
{
  const c = baueClient();
  c._setze("v2-setup", {directory:HAUPT_DIR, title:"Start"});
  let handled, stopped = false;
  const completed = new Promise(resolve => {handled = resolve;});
  const cleanup = await mod.default.setup({
    location:{directory:HAUPT_DIR}, session:c.session,
    event:{async *subscribe({signal}) {
      try {
        yield {type:"session.created",data:{sessionID:"v2-setup"}};
        handled(); // next pull proves the real event handler completed
        await new Promise(resolve => {
          if (signal.aborted) resolve();
          else signal.addEventListener("abort", resolve, {once:true});
        });
      } finally {stopped = true;}
    }},
  });
  try {
    await completed;
    pruefe("S17 V2 setup: subscription creates title", c._updates("v2-setup")[0]?.title === "main");
  } finally {await cleanup();}
  pruefe("S17 V2 cleanup aborts subscription", stopped);
}

console.log("");
console.log("==== ERGEBNIS: " + (checks - fehler.length) + "/" + checks + " PASS ====");
if (fehler.length) {
  console.log("FEHLER:");
  for (const f of fehler) console.log(" - " + f);
  process.exit(1);
}
process.exit(0);
