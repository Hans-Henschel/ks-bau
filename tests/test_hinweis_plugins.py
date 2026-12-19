"""#4033 E7/E7b: derselbe Halt-7-Hinweis in OpenCode und Pi, auch am Zug-Ende (echte JS-Plugins mit node).

Nur `node:child_process` ist durch ein kleines Modul ersetzt (Muster tests/test_kontext_melder_versand.py), die Uhr
des Zug-Endes durch `globalThis.__ksZugEndeUhr` (Test-Naht der Plugins). Keine feste Wartezeit (H2): die Uhr
laeuft nur, wenn der Treiber sie weiterstellt.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from start_hilfe import verborgen_kwargs

ROOT = Path(__file__).resolve().parents[1]
HINT = "HINT-AUS-NACHZUG"

pytestmark = [
    pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt"),
    pytest.mark.schwer(
        warum_nicht_leichter="Echter Node-Prozess mit den echten JS-Plugins; nur child_process und die Zug-Ende-Uhr sind ersetzt, "
                             "ein Ersatz im Python-Prozess würde die Plugin-Logik nicht prüfen",
        zustaendig="ticket-4033",
    ),
]

FAKE = '''export const calls = [];
export const handler = { fn: null, sync: null };
export function execFile(bin, args, options, callback) {
  const aufruf = { bin, args, options, stdin: null };
  calls.push(aufruf);
  if (args.includes('--schwellen')) callback(null, JSON.stringify({ kennung: 'ticket-1', melden: 50, halten: 65 }), '');
  else handler.fn(args, options, callback);
  return { stdin: { end(x) { aufruf.stdin = x === undefined ? null : String(x); }, on() {} } };
}
export function spawnSync(bin, args, options) {
  calls.push({ bin, args, options, sync: true });
  return handler.sync(args, options);
}
'''

TREIBER = '''
import * as fake from './fake.mjs';
const [, , melderPfad, berichtPfad, werkzeug, szenario] = process.argv;
const cwd = process.cwd();
const logs = [], prompts = [];
const tick = () => new Promise((r) => setImmediate(r));
let t = 0;
let letzteAntwort = 'ZWISCHENSTAND: x';
let kontextTor = null;   // Test-Naht: haelt `ctx.session.context` des Melders an (langsame Kontextabfrage)
globalThis.__ksZugEndeUhr = { jetzt: () => t, warten: (ms) => new Promise((res) => {
  const ziel = t + ms; const pruefe = () => (t >= ziel ? res() : setImmediate(pruefe)); pruefe(); }) };
const melder = await import(melderPfad);
const bericht = await import(berichtPfad);
const HINT = 'HINT-AUS-NACHZUG';

let tw;
if (werkzeug === 'opencode') {
  // V2-Form (#575): Ordner-Plugins, `ctx.session.hook`/`synthetic`; der Melder laeuft ueber die V2-Fixture des Repos.
  const { fixtureFactory } = await import(process.env.KS_TEST_V2_FIXTURE);
  let idleHook = null;
  const sitzung = {
    hook(name, fn) { if (name === 'experimental.idle') idleHook = fn; },
    get: async (o) => ({ id: o.sessionID }),
    context: async () => [{ type: 'assistant', content: [{ type: 'text', text: letzteAntwort }] }],
    synthetic: async (o) => { prompts.push(o.text); },
  };
  const langsamerMelder = { ...melder.default, setup: (c) => {
    const echt = c.session.context.bind(c.session);
    c.session.context = async (o) => { if (kontextTor) await kontextTor; return echt(o); };
    return melder.default.setup(c);
  } };
  const m = await fixtureFactory(langsamerMelder)({ directory: cwd });
  await bericht.default.setup({ session: sitzung, location: { directory: cwd } });
  tw = {
    tokens: async (n) => m.event({ event: { type: 'message.part.updated', properties: { part: {
      type: 'step-finish', sessionID: 'probe', tokens: { input: n, cache: { read: 0, write: 0 } } } } } }),
    anfrage: async () => {
      const out = { system: [] };
      await m['experimental.chat.system.transform']({ sessionID: 'probe', model: { limit: { context: 1000 } } }, out);
      await tick(); await tick();
      return out.system;
    },
    idle: () => idleHook({ sessionID: 'probe', background: [] }),
  };
} else {
  const hm = {}, hb = {};
  melder.default({ registerTool() {}, on(n, f) { hm[n] = f; } });
  bericht.default({ on(n, f) { hb[n] = f; } });
  let usage = 0;
  const ctx = { cwd, hasUI: true, sessionManager: { getSessionId: () => 'probe' },
    getContextUsage: () => ({ tokens: usage, contextWindow: 1000 }), ui: { notify(x) { logs.push(x); } } };
  tw = {
    tokens: async (n) => { usage = n; },
    anfrage: async () => {
      const r = await hm.context({ messages: [] }, ctx);
      await tick(); await tick();
      return (r && r.messages ? r.messages : []).map((x) => x.content);
    },
    idle: async () => {
      await hb.agent_end({ messages: [{ role: 'assistant', content: letzteAntwort }] });
      const r = await hb.agent_before_settle({ outcome: 'ok', entries: [] }, ctx);
      if (r && r.continue) prompts.push(r.entries[r.entries.length - 1].content);
    },
  };
}

const fuell = () => fake.calls.filter((c) => c.args.includes('--fuellstand'));
const zug = () => fake.calls.filter((c) => c.args.includes('--zugestellt'));
const wert = (c, name) => c.args[c.args.indexOf(name) + 1];
let n = 0;
let offen = null;
// Wachter-Aufrufe (Selbstanklage/Bericht) lassen durch, ausser `blockiert` ist gesetzt.
let blockiert = false;
function waechter(args) {
  if (args.some((a) => String(a).includes('--bericht')) && blockiert) { blockiert = false; return JSON.stringify({ decision: 'block', reason: 'BLOCK' }); }
  return '';
}
fake.handler.sync = (args) => ({ stdout: waechter(args), stderr: '', status: 0 });
function nachzug(zuFuell) {
  fake.handler.fn = (args, options, cb) => {
    if (args.includes('--fuellstand')) { n += 1; zuFuell(n, args, options, cb); }
    else if (args.includes('--zugestellt')) cb(null, '', '');
    else cb(null, waechter(args), '');
  };
}
const ergebnis = (extra = {}) => { console.log(JSON.stringify({ prompts, logs, fuell: fuell().length, zug: zug().map((c) => wert(c, '--weg')),
  timeouts: fuell().map((c) => c.options.timeout ?? null), ...extra })); process.exit(0); };

if (szenario === 'einmal') {
  nachzug((i, a, o, cb) => cb(null, i === 1 ? HINT + '\\n' : '', ''));
  await tw.tokens(700);
  const l1 = await tw.anfrage(), l2 = await tw.anfrage(), l3 = await tw.anfrage();
  ergebnis({ l1, l2, l3 });
}
if (szenario === 'leer') {
  nachzug((i, a, o, cb) => cb(null, '', ''));
  await tw.tokens(700);
  const l1 = await tw.anfrage(), l2 = await tw.anfrage();
  ergebnis({ l1, l2 });
}
if (szenario === 'stderr') {
  nachzug((i, a, o, cb) => cb(null, '', 'boom'));
  await tw.tokens(700);
  const l1 = await tw.anfrage(), l2 = await tw.anfrage();
  ergebnis({ l1, l2 });
}
if (szenario === 'zugende') {
  nachzug((i, a, o, cb) => cb(null, i === 1 ? HINT : '', ''));
  await tw.tokens(700);
  await tw.anfrage();
  await tw.idle();
  ergebnis();
}
if (szenario === 'schon_zugestellt') {
  nachzug((i, a, o, cb) => cb(null, i === 1 ? HINT : (i === 3 ? 'ZWEI' : ''), ''));
  await tw.tokens(700);
  await tw.anfrage();
  const l2 = await tw.anfrage();
  const vorher = fuell().length;
  await tw.idle();
  const nach = fuell().length;
  await tw.idle();
  ergebnis({ l2, vorher, nach });
}
if (szenario === 'block_dann_hinweis') {
  nachzug((i, a, o, cb) => cb(null, i === 1 ? HINT : '', ''));
  await tw.tokens(700);
  await tw.anfrage();
  blockiert = true;
  await tw.idle();
  const nachBlock = prompts.slice();
  await tw.idle();
  ergebnis({ nachBlock });
}
if (szenario === 'frist_a') {
  nachzug((i, a, o, cb) => { if (i === 1) offen = cb; else cb(null, '', ''); });
  await tw.tokens(700);
  await tw.anfrage();
  const p = tw.idle();
  await tick(); t += 2000; offen(null, HINT, '');
  await p;
  ergebnis();
}
if (szenario === 'frist_b') {
  nachzug((i, a, o, cb) => { if (i === 1) offen = cb; else cb(null, '', ''); });
  await tw.tokens(700);
  await tw.anfrage();
  const p = tw.idle();
  await tick(); t += 9000;
  await p;
  ergebnis();
}
if (szenario === 'frist_b_mit_text') {
  nachzug((i, a, o, cb) => cb(null, i === 1 ? HINT : '', ''));
  await tw.tokens(700);
  await tw.anfrage();
  const e = globalThis.__ksHinweis.get('probe');
  e.lauf = new Promise(() => {});    // ein weiterer Messlauf, der nie antwortet
  const p = tw.idle();
  await tick(); t += 9000;
  await p;
  ergebnis();
}
if (szenario === 'frist_c') {
  nachzug((i, a, o, cb) => { if (i === 1) offen = cb; else cb(Object.assign(new Error('Zeitablauf'), { killed: true }), '', ''); });
  await tw.tokens(700);
  await tw.anfrage();
  const p = tw.idle();
  await tick(); t += 8000; offen(null, HINT, '');
  await p;
  ergebnis();
}
if (szenario === 'kontext_langsam') {
  nachzug((i, a, o, cb) => cb(null, i === 1 ? HINT : '', ''));
  await tw.tokens(700);
  await tw.anfrage();
  const vorher = fuell().length;
  let frei; kontextTor = new Promise((res) => { frei = res; });
  const p = tw.idle();
  await tick(); t += 9000; frei();           // die Kontextabfrage kehrt erst nach der Gesamtfrist zurueck
  await p;
  for (let k = 0; k < 10; k++) await tick(); // verwaisten Rest von messeFrisch auslaufen lassen
  ergebnis({ vorher, nach: fuell().length });
}
if (szenario === 'wettlauf') {
  const offene = [];
  nachzug((i, a, o, cb) => { if (i <= 2) offene.push(cb); else cb(null, '', ''); });
  await tw.tokens(700);
  await tw.anfrage();            // Lauf 1 (aelter), antwortet nie sofort
  await tw.anfrage();            // Lauf 2 (neuer)
  offene[1](null, 'NEU-HINWEIS', ''); await tick(); await tick();
  offene[0](null, 'ALT-HINWEIS', ''); await tick(); await tick();
  const l3 = await tw.anfrage();
  const gemerkt = globalThis.__ksHinweis.get('probe').text;
  ergebnis({ l3, gemerkt });
}
if (szenario === 'drei_laeufe') {
  const offene = [];
  nachzug((i, a, o, cb) => { if (i <= 3) offene.push(cb); else cb(null, '', ''); });
  await tw.tokens(700);
  await tw.anfrage();            // Lauf 1 (Erst-Hinweis, spaeter)
  await tw.anfrage();            // Lauf 2 (Wiederholung)
  await tw.anfrage();            // Lauf 3 (ohne Text)
  offene[0](null, 'ERST-HINWEIS', ''); await tick(); await tick();
  offene[1](null, 'WIEDER-HINWEIS', ''); await tick(); await tick();
  offene[2](null, '', ''); await tick(); await tick();
  const l4 = await tw.anfrage();
  ergebnis({ l4, gemerkt: globalThis.__ksHinweis.get('probe').text });
}
if (szenario === 'unter') {
  nachzug((i, a, o, cb) => cb(null, '', ''));
  await tw.tokens(200);
  await tw.anfrage();
  await tw.idle();
  ergebnis();
}
if (szenario === 'fertig') {
  nachzug((i, a, o, cb) => cb(null, '', ''));
  await tw.tokens(700);
  await tw.anfrage();
  letzteAntwort = 'FERTIG: Ergebnis x';
  await tw.idle();
  const messungen = fuell().map((c) => c.stdin);
  ergebnis({ messungen });
}
if (szenario === 'fertig_wartend') {
  nachzug((i, a, o, cb) => cb(null, i === 1 ? HINT : '', ''));
  await tw.tokens(700);
  await tw.anfrage();
  letzteAntwort = 'FERTIG: Ergebnis x';
  await tw.idle();
  ergebnis({ eintrag: globalThis.__ksHinweis.get('probe').text });
}
if (szenario === 'still') {
  nachzug((i, a, o, cb) => cb(null, 'FRISCH', ''));
  await tw.tokens(700);
  globalThis.__ksHinweis.set('probe', { text: HINT, zugestellt: false, weg: null, lauf: null, prozent: 70 });
  const vorher = fuell().length;
  process.env.KS_SELBSTLAUF_STILL = '1';
  await tw.idle();
  ergebnis({ vorher, nach: fuell().length });
}
if (szenario === 'frisch_60_70' || szenario === 'frisch_60_64') {
  nachzug((i, a, o, cb) => cb(null, i === 2 && szenario === 'frisch_60_70' ? HINT : '', ''));
  await tw.tokens(600);
  await tw.anfrage();
  await tw.tokens(szenario === 'frisch_60_70' ? 700 : 640);
  await tw.idle();
  ergebnis({ tokens: fuell().map((c) => wert(c, '--tokens')), prozent: fuell().map((c) => wert(c, '--prozent')) });
}
'''


def plugin_quelle(werkzeug, name):
    """Quelle eines Plugins im Repo: OpenCode als Ordner-Plugin `<name>/index.js` (#575), Pi als `<name>.js`."""
    if werkzeug == "opencode":
        return ROOT / ".opencode/plugins" / name / "index.js"
    return ROOT / ".pi/extensions" / (name + ".js")


def laufen(tmp_path, werkzeug, szenario):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "AGENTS.md").touch()
    (tmp_path / "scripts/wurzeln.py").touch()
    (tmp_path / "fake.mjs").write_text(FAKE, encoding="utf-8")
    (tmp_path / "fahrer.mjs").write_text(TREIBER, encoding="utf-8")
    if werkzeug == "opencode":      # der Melder importiert `../../lib/events.js`; `.js` im Baum braucht type=module
        (tmp_path / ".opencode/lib").mkdir(parents=True)
        shutil.copy(ROOT / ".opencode/lib/events.js", tmp_path / ".opencode/lib/events.js")
        (tmp_path / "package.json").write_text('{"type":"module"}', encoding="utf-8")
    module = []
    for name in ("ks_kontext_melder", "ks_bericht"):
        ordner = tmp_path / ".opencode/plugins" / name if werkzeug == "opencode" else tmp_path / ".pi/extensions"
        ordner.mkdir(parents=True, exist_ok=True)
        fake = "../../../fake.mjs" if werkzeug == "opencode" else "../../fake.mjs"
        text = plugin_quelle(werkzeug, name).read_text(encoding="utf-8").replace('from "node:child_process"', 'from "' + fake + '"')
        ziel = ordner / (name + ".mjs")
        ziel.write_text(text, encoding="utf-8")
        module.append(ziel.as_uri())
    env = dict(os.environ)
    for name in ("KS_SELBSTLAUF_STILL", "KS_OC_SITZUNG_ART"):
        env.pop(name, None)
    env["KS_TEST_V2_FIXTURE"] = (ROOT / "tests/oc_v2_fixture.mjs").as_uri()
    p = subprocess.run(["node", "fahrer.mjs", *module, werkzeug, szenario], cwd=tmp_path, env=env,
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=60,
                       **verborgen_kwargs())
    assert p.returncode == 0, p.stderr
    ergebnis = json.loads(p.stdout.strip().splitlines()[-1])
    ergebnis["stderr"] = p.stderr
    return ergebnis


WERKZEUGE = ["opencode", "pi"]


@pytest.mark.parametrize("werkzeug", WERKZEUGE)
def test_plugin_gibt_stdout_genau_einmal_weiter(tmp_path, werkzeug):
    """T7.2. Rot auf altem Stand (stdout verworfen). Fängt: verworfenes stdout, Doppelausgabe.
    Fängt nicht: reales Orca/OpenCode."""
    r = laufen(tmp_path, werkzeug, "einmal")
    assert r["l1"] == [] or all("Schwelle erreicht" in z for z in r["l1"])
    assert [z for z in r["l2"] if HINT in z] == [HINT]                  # bei der NÄCHSTEN Anfrage, genau einmal
    assert not any(HINT in z for z in r["l3"])
    assert r["zug"] == ["vor-anfrage"]


@pytest.mark.parametrize("werkzeug", WERKZEUGE)
def test_plugin_leeres_stdout_keine_zeile_stderr_laut(tmp_path, werkzeug):
    """T7.2: leeres stdout -> keine Zeile; stderr -> laute Zeile wie bisher."""
    r = laufen(tmp_path / "leer", werkzeug, "leer") if (tmp_path / "leer").mkdir() is None else None
    assert not any(HINT in z for z in r["l2"]) and r["zug"] == []
    r = laufen(tmp_path / "err", werkzeug, "stderr") if (tmp_path / "err").mkdir() is None else None
    assert "Kontext: boom" in json.dumps(r) or "Kontext: boom" in r["stderr"]


@pytest.mark.parametrize("werkzeug", WERKZEUGE)
def test_plugin_halte_zeile_ohne_anweisung(werkzeug):
    """T7.3. Fängt: Doppelanweisung."""
    text = plugin_quelle(werkzeug, "ks_kontext_melder").read_text(encoding="utf-8")
    assert "Schwelle erreicht" in text and "naechstmoeglichen Etappe" not in text
    assert "Halt an der" not in text


@pytest.mark.parametrize("werkzeug", WERKZEUGE)
def test_zug_ende_stellt_ausstehenden_hinweis_zu(tmp_path, werkzeug):
    """T7.4. Rot auf altem Stand (kein Zweig) und gegen die Fassung „nur frische Messung entscheidet“ (der wartende
    Text ginge verloren). Fängt: verlorenen Hinweis, Doppelzustellung. Fängt nicht: reales Orca/OpenCode."""
    r = laufen(tmp_path, werkzeug, "zugende")
    assert r["prompts"] == [HINT]                                       # wartender Text, frische Messung ohne Text
    assert r["zug"] == ["zug-ende"] and r["fuell"] == 2                 # Anfrage-Messung + frische Messung


@pytest.mark.parametrize("werkzeug", WERKZEUGE)
def test_bereits_zugestellter_hinweis_wird_nicht_doppelt_gesendet(tmp_path, werkzeug):
    """T7.5. Fängt: Doppelzustellung. Fängt nicht: Reihenfolge der Host-Ereignisse im echten Host."""
    r = laufen(tmp_path, werkzeug, "schon_zugestellt")
    assert [z for z in r["l2"] if HINT in z] == [HINT]
    # Begründung (Audit-Einwand 1, #4033): die alte Zusicherung „am Zug-Ende wird nicht gemessen“ war der Fehler; E7b
    # verlangt die frische Messung auch nach einem vor der Anfrage zugestellten Hinweis (siehe Test unten).
    assert r["prompts"] == ["ZWEI"]                                     # kein zweites HINT, nur der neue Stand


@pytest.mark.parametrize("werkzeug", WERKZEUGE)
def test_nach_vor_anfrage_hinweis_misst_zug_ende_frisch_mit_gesamtfrist(tmp_path, werkzeug):
    """Audit-Einwand 1 (#4033). Fängt: Zug-Ende-Handler, der nach einem `vor-anfrage`-Hinweis nicht frisch misst (der
    neue Stand ZWEI geht verloren); die frische Messung läuft mit der vollen Gesamtfrist 9000 ms.
    Fängt nicht: die reale Ereignis-Reihenfolge im Host."""
    r = laufen(tmp_path, werkzeug, "schon_zugestellt")
    assert r["nach"] == r["vorher"] + 1                                 # genau eine frische Messung am Zug-Ende
    assert r["prompts"] == ["ZWEI"] and r["zug"] == ["vor-anfrage", "zug-ende"]
    assert r["timeouts"][2] == 9000


@pytest.mark.parametrize("werkzeug", WERKZEUGE)
def test_block_zuerst_hinweis_erst_am_folge_zug_ende(tmp_path, werkzeug):
    """T7.5: ein Block am selben Zug-Ende: genau ein Weiterlauf (der Block), der Hinweis erst am Folge-Zug-Ende."""
    r = laufen(tmp_path, werkzeug, "block_dann_hinweis")
    assert r["nachBlock"] and HINT not in r["nachBlock"][0] and len(r["nachBlock"]) == 1
    assert r["prompts"][1] == HINT and len(r["prompts"]) == 2


@pytest.mark.parametrize("werkzeug", WERKZEUGE)
def test_zug_ende_gesamtfrist_a_laufender_messlauf_restzeit(tmp_path, werkzeug):
    """T7.6 (a): `lauf` nach 2 s aufgelöst -> die frische Messung bekommt nur die Restzeit (7 s); Text zugestellt."""
    r = laufen(tmp_path, werkzeug, "frist_a")
    assert r["prompts"] == [HINT] and r["timeouts"][1] == 7000


@pytest.mark.parametrize("werkzeug", WERKZEUGE)
def test_zug_ende_gesamtfrist_b_lauf_nie_aufgeloest(tmp_path, werkzeug):
    """T7.6 (b): nach 9000 ms laute Zeile, kein zweiter Messaufruf, kein Wurf; ein vorhandener Text geht trotzdem raus."""
    r = laufen(tmp_path, werkzeug, "frist_b")
    assert r["prompts"] == [] and r["fuell"] == 1
    assert "h7-Frist am Zug-Ende abgelaufen" in json.dumps(r) or "h7-Frist am Zug-Ende abgelaufen" in r["stderr"]
    r = laufen(tmp_path / "mit", werkzeug, "frist_b_mit_text") if (tmp_path / "mit").mkdir() is None else None
    assert r["prompts"] == [HINT] and r["fuell"] == 1


@pytest.mark.parametrize("werkzeug", WERKZEUGE)
def test_zug_ende_gesamtfrist_c_spaet_fertig_dann_zeitablauf(tmp_path, werkzeug):
    """T7.6 (c): `lauf` nach 8 s fertig -> frische Messung mit 1 s; bei Zeitüberschreitung laute Zeile, der Text geht raus."""
    r = laufen(tmp_path, werkzeug, "frist_c")
    assert r["timeouts"][1] == 1000 and r["prompts"] == [HINT]
    assert "Kontext: Zeitablauf" in r["stderr"] or "Kontext: Zeitablauf" in json.dumps(r["logs"])


def test_zug_ende_gesamtfrist_d_langsame_kontextabfrage_startet_keinen_messlauf(tmp_path):
    """Audit #4033 Runde 7. Fängt: Messlauf-Start nach abgelaufener Gesamtfrist wegen langsamer Kontextabfrage im
    OpenCode-Plugin (Restfrist nicht neu berechnet). Fängt nicht: echte Laufzeit im OpenCode-Host.
    Nur OpenCode: Pi liest die Nutzung synchron (`getContextUsage`), dort gibt es keinen `await` vor dem Messlauf."""
    r = laufen(tmp_path, "opencode", "kontext_langsam")
    assert r["nach"] == r["vorher"]                                     # kein zweiter Messlauf nach Fristablauf
    assert "h7-Frist am Zug-Ende abgelaufen" in r["stderr"] or "Frist nach Kontextabfrage verbraucht" in r["stderr"]


@pytest.mark.parametrize("werkzeug", WERKZEUGE)
def test_zug_ende_unter_schwelle_misst_trotzdem_stellt_nichts_zu(tmp_path, werkzeug):
    """T7.6 (d): unter der Schwelle läuft die frische Messung trotzdem (ein Aufruf je Zug-Ende), Ausgabe leer."""
    r = laufen(tmp_path, werkzeug, "unter")
    assert r["fuell"] == 2 and r["prompts"] == [] and r["zug"] == []


@pytest.mark.parametrize("werkzeug", WERKZEUGE)
def test_zug_ende_misst_frisch_60_dann_70(tmp_path, werkzeug):
    """T7.8. Rot gegen die Fassung „Wert vor der Anfrage“. Fängt: Schwellenüberschreitung in der letzten Antwort.
    Fängt nicht: die reale Reihenfolge `step-finish` gegen `session.idle` (Ungemessen 11)."""
    r = laufen(tmp_path, werkzeug, "frisch_60_70")
    assert r["tokens"] == ["600", "700"] and r["prozent"][1] in ("70", "70.0")
    assert r["prompts"] == [HINT] and r["zug"] == ["zug-ende"]
    (tmp_path / "gegen").mkdir()
    r = laufen(tmp_path / "gegen", werkzeug, "frisch_60_64")
    assert r["tokens"] == ["600", "640"] and r["prompts"] == [] and r["zug"] == []


@pytest.mark.parametrize("werkzeug", WERKZEUGE)
def test_zug_ende_nach_fertig_uebergibt_letzte_antwort_an_nachzug(tmp_path, werkzeug):
    """Audit-Nachbesserung 2 (#4033), Einwand 2. Fängt: Zug-Ende-Messung ohne die letzte Antwort (stdin leer),
    womit die FERTIG-Schranke in nachzug.py nie greifen kann. Fängt nicht: die Schranke selbst (eigene Tests
    in test_nachzug_hinweis.py) und den echten Host-Zug."""
    r = laufen(tmp_path, werkzeug, "fertig")
    zug_ende = json.loads(r["messungen"][-1] or "{}")
    assert zug_ende.get("last_assistant_message", "").startswith("FERTIG:")


@pytest.mark.parametrize("werkzeug", WERKZEUGE)
def test_zug_ende_fertig_stellt_wartenden_hinweis_nicht_zu(tmp_path, werkzeug):
    """Audit Runde 3 (#4033), Einwand 1. Fängt: Zustellung eines vor der letzten Antwort erzeugten, noch nicht
    zugestellten Hinweises, obwohl die Antwort mit `FERTIG:` beginnt (Beispiel 4c); der Text wird verworfen und
    laut protokolliert. Fängt nicht: die Schranke in nachzug.py (eigene Tests) und den echten Host-Zug."""
    r = laufen(tmp_path, werkzeug, "fertig_wartend")
    assert r["prompts"] == [] and r["zug"] == [] and r["eintrag"] == ""
    assert "wartender Hinweis verworfen" in r["stderr"] + json.dumps(r["logs"])


@pytest.mark.parametrize("werkzeug", WERKZEUGE)
def test_zug_ende_stiller_lauf_stellt_keinen_hinweis_zu_und_misst_nicht(tmp_path, werkzeug):
    """Audit-Nachbesserung 2 (#4033), Einwand 1. Fängt: Zug-Ende-Zustellung eines gespeicherten Hinweises und
    Messung unter `KS_SELBSTLAUF_STILL=1`. Fängt nicht: Kindläufe, deren Umgebung die Variable nicht erbt."""
    r = laufen(tmp_path, werkzeug, "still")
    assert r["prompts"] == [] and r["nach"] == r["vorher"] and r["zug"] == []


@pytest.mark.parametrize("werkzeug", WERKZEUGE)
def test_aelterer_messlauf_ueberschreibt_neueren_hinweis_nicht(tmp_path, werkzeug):
    """Audit-Einwand 1 und 2 (#4033). Faengt: ein aelterer Messlauf, der nach einem neueren endet, ersetzt dessen
    gemerkten Hinweis (`text` wird ohne Pruefung auf den aktuellen Lauf gespeichert). Faengt nicht: das
    Zusammenspiel mit dem echten Host-Ereignisstrom."""
    r = laufen(tmp_path, werkzeug, "wettlauf")
    zeilen = [z for z in r["l3"] if "HINWEIS" in z]
    assert zeilen == ["NEU-HINWEIS"], r


@pytest.mark.parametrize("werkzeug", WERKZEUGE)
def test_ueberholter_messlauf_hinweis_bleibt_bei_text_loser_nachfolge_zustellbar(tmp_path, werkzeug):
    """Audit Runde 5 (#4033), Einwand 1. Faengt: Erst-Hinweis aus aelterem, Wiederholung aus neuerem Lauf und
    ein dritter Lauf ohne Text; frueher wurden beide Texte verworfen, weil nur der zuletzt gestartete Lauf
    speichern durfte (Zaehler erschoepft, nichts zugestellt). Faengt nicht: das Zusammenspiel mit dem echten
    Host-Ereignisstrom."""
    r = laufen(tmp_path, werkzeug, "drei_laeufe")
    assert r["gemerkt"] == "WIEDER-HINWEIS", r
    assert [z for z in r["l4"] if "HINWEIS" in z] == ["WIEDER-HINWEIS"], r
