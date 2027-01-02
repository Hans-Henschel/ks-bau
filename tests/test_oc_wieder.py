# -*- coding: utf-8 -*-
"""Tests fuer SYS-DELEGATOR-START-01 W-WIEDEREINSTIEG-1 Etappe E5 — OpenCode-Wieder-Plugin.

Laedt `.opencode/plugins/ks_wieder/index.js` mit `node` und treibt die Hooks mit gestellten
Eingaben. Das Ticket-Skript wird ueber die Naht `KS_WIEDER_SKRIPT` durch ein Ersatz-
Skript ersetzt (kein `gh` noetig); die Zeitgrenze kommt aus `KS_WIEDER_TIMEOUT_MS`.
Das Ersatz-Skript liest seinen Modus aus `modus.txt` neben sich, zaehlt jeden Aufruf
in `aufrufe.log` und gibt Aufruf-Nummer und `os.getcwd()` aus.

Faelle: Haupt-Sitzung holt einmal und haengt je Anfrage an · session.compacted holt
neu · Unter-Sitzung (Marke / parentID / session.created) still und ohne Aufruf ·
KS_SELBSTLAUF_STILL still · "kein Ticket-Ordner" still · Fehler/Timeout still, kein
Wurf, keine Wiederholung · Ausgabe ohne Marke still · zwei Sitzungen getrennt ·
Kindprozess laeuft mit cwd = directory.

Ohne `node` wird sauber uebersprungen (Muster test_oc_kontext_melder.py).
"""

import json
import os
import shutil
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.normpath(os.path.join(HERE, ".."))
PLUGIN = os.path.join(REPO_ROOT, ".opencode", "plugins", "ks_wieder", "index.js")

NODE = shutil.which("node")
require_node = pytest.mark.skipif(NODE is None, reason="node nicht im PATH")

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Das Plugin laeuft nur in node; der Treiber startet node und das Plugin echte "
                         "Python-Kindprozesse per execFile, Zeit- und Rennfaelle brauchen echte Prozesse.",
    zustaendig="W-WIEDEREINSTIEG-1 E5 (#1076)",
)

ERSATZ_SKRIPT = r'''
import os, sys, time
hier = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(hier, "aufrufe.log"), "a", encoding="utf-8") as fh:
    fh.write(" ".join(sys.argv[1:]) + "\n")
with open(os.path.join(hier, "aufrufe.log"), encoding="utf-8") as fh:
    nummer = len(fh.read().splitlines())
with open(os.path.join(hier, "modus.txt"), encoding="utf-8") as fh:
    modus = fh.read().strip()
if modus == "fehler":
    sys.stderr.write("kaputt\n")
    sys.exit(3)
if modus == "langsam":
    time.sleep(1.5)
    print("Wieder: alt %d" % nummer)
    sys.exit(0)
if modus == "schlaf":
    time.sleep(30)
if modus == "kein":
    print("Wieder: kein Ticket-Ordner (%s) - nichts zu melden." % os.getcwd())
elif modus == "ohnemarke":
    print("Irgendwas anderes")
elif modus == "leer":
    pass
else:
    print("Wieder: Aufruf %d cwd=%s" % (nummer, os.getcwd()))
'''

TREIBER = r"""
const pluginUrl = "file:///" + process.argv[2].replace(/\\/g, "/");
const { default: plugin } = await import(pluginUrl);
const { fixtureFactory } = await import(process.env.KS_TEST_V2_FIXTURE);
const KsWieder = fixtureFactory(plugin);
const fs = await import("node:fs");

const WERK = process.argv[3];   // Ordner mit Ersatz-Skript, modus.txt, aufrufe.log
const PROJEKT = process.argv[4]; // directory fuer die Plugin-Instanz

function modus(m) { fs.writeFileSync(WERK + "/modus.txt", m, "utf8"); }
function aufrufe() {
  try {
    return fs.readFileSync(WERK + "/aufrufe.log", "utf8").split("\n").filter(Boolean).length;
  } catch (_e) { return 0; }
}
function neu(client, dir) {
  return KsWieder({ directory: dir === undefined ? PROJEKT : dir, worktree: PROJEKT, client });
}
async function anfrage(h, sessionID, out) {
  await h["experimental.chat.system.transform"]({ sessionID, model: {} }, out);
}
function wieder(out) { return out.system.filter((s) => typeof s === "string" && s.startsWith("Wieder:")); }
function zuruecksetzen() {
  try { fs.unlinkSync(WERK + "/aufrufe.log"); } catch (_e) { /* leer */ }
}

const ergebnisse = {};

// 1) Haupt-Sitzung: erste Anfrage holt, weitere haengen denselben Text ohne Aufruf an.
{
  zuruecksetzen(); modus("text");
  const h = await neu();
  const out1 = { system: [] }, out2 = { system: [] }, out3 = { system: [] };
  await anfrage(h, "a1", out1);
  await anfrage(h, "a1", out2);
  await anfrage(h, "a1", out3);
  ergebnisse.haupt = { o1: wieder(out1), o2: wieder(out2), o3: wieder(out3), zaehler: aufrufe() };
}

// 1b) Gleichzeitige Anfragen teilen sich einen Abruf.
{
  zuruecksetzen(); modus("text");
  const h = await neu();
  const o = [{ system: [] }, { system: [] }, { system: [] }];
  await Promise.all(o.map((x) => anfrage(h, "g1", x)));
  ergebnisse.gleichzeitig = { texte: o.map(wieder), zaehler: aufrufe() };
}

// 2) session.compacted -> naechste Anfrage holt neu.
{
  zuruecksetzen(); modus("text");
  const h = await neu();
  const o1 = { system: [] }, o2 = { system: [] }, o3 = { system: [] };
  await anfrage(h, "c1", o1);
  await h.event({ event: { type: "session.compacted", properties: { sessionID: "c1" } } });
  await anfrage(h, "c1", o2);
  await anfrage(h, "c1", o3);
  ergebnisse.compacted = { o1: wieder(o1), o2: wieder(o2), o3: wieder(o3), zaehler: aufrufe() };
}

// 3) Unter-Sitzung ueber Marke.
{
  zuruecksetzen(); modus("text");
  process.env.KS_OC_SITZUNG_ART = "sub";
  const h = await neu();
  const out = { system: [] };
  await anfrage(h, "s3", out);
  delete process.env.KS_OC_SITZUNG_ART;
  ergebnisse.sub_marke = { texte: wieder(out), zaehler: aufrufe() };
}

// 4) Unter-Sitzung ueber parentID (Client-Stub).
{
  zuruecksetzen(); modus("text");
  const client = { session: { get: async () => ({ data: { id: "s4", parentID: "ses_parent" } }) } };
  const h = await neu(client);
  const out = { system: [] };
  await anfrage(h, "s4", out);
  ergebnisse.sub_parent = { texte: wieder(out), zaehler: aufrufe() };
}

// 5) Unter-Sitzung ueber session.created-Event mit parentID.
{
  zuruecksetzen(); modus("text");
  const h = await neu();
  await h.event({ event: { type: "session.created",
    properties: { info: { id: "s5", parentID: "ses_parent" } } } });
  const out = { system: [] };
  await anfrage(h, "s5", out);
  ergebnisse.sub_event = { texte: wieder(out), zaehler: aufrufe() };
}

// 6) KS_SELBSTLAUF_STILL=1.
{
  zuruecksetzen(); modus("text");
  process.env.KS_SELBSTLAUF_STILL = "1";
  const h = await neu();
  const out = { system: [] };
  await anfrage(h, "s6", out);
  delete process.env.KS_SELBSTLAUF_STILL;
  ergebnisse.still = { texte: wieder(out), zaehler: aufrufe() };
}

// 7) kein Ticket-Ordner.
{
  zuruecksetzen(); modus("kein");
  const h = await neu();
  const o1 = { system: [] }, o2 = { system: [] };
  await anfrage(h, "s7", o1);
  await anfrage(h, "s7", o2);
  ergebnisse.kein_ticket = { o1: o1.system.slice(), o2: o2.system.slice(), zaehler: aufrufe() };
}

// 8a) Kindprozess-Fehler: still, kein Wurf, keine Wiederholung.
{
  zuruecksetzen(); modus("fehler");
  const h = await neu();
  const o1 = { system: [] }, o2 = { system: [] };
  let error = "";
  try { await anfrage(h, "s8", o1); await anfrage(h, "s8", o2); } catch (e) { error = String(e); }
  ergebnisse.fehler = { o1: o1.system.slice(), o2: o2.system.slice(), zaehler: aufrufe(), error };
}

// 8b) Timeout: still, kein Wurf, keine Wiederholung.
{
  zuruecksetzen(); modus("schlaf");
  process.env.KS_WIEDER_TIMEOUT_MS = "4000";
  const h = await neu();
  const o1 = { system: [] }, o2 = { system: [] };
  let error = "";
  try { await anfrage(h, "s8b", o1); await anfrage(h, "s8b", o2); } catch (e) { error = String(e); }
  delete process.env.KS_WIEDER_TIMEOUT_MS;
  ergebnisse.timeout = { o1: o1.system.slice(), o2: o2.system.slice(), zaehler: aufrufe(), error };
}

// 9) Ausgabe ohne Marke (und leere Ausgabe).
{
  zuruecksetzen(); modus("ohnemarke");
  const h = await neu();
  const o1 = { system: [] };
  await anfrage(h, "s9", o1);
  modus("leer");
  const h2 = await neu();
  const o2 = { system: [] };
  await anfrage(h2, "s9b", o2);
  ergebnisse.ohne_marke = { o1: o1.system.slice(), o2: o2.system.slice() };
}

// 10) Zwei Sitzungen getrennt gemerkt.
{
  zuruecksetzen(); modus("text");
  const h = await neu();
  const a = { system: [] }, b = { system: [] }, a2 = { system: [] };
  await anfrage(h, "x1", a);
  await anfrage(h, "x2", b);
  await anfrage(h, "x1", a2);
  ergebnisse.zwei = { a: wieder(a), b: wieder(b), a2: wieder(a2), zaehler: aufrufe() };
}

// 11) Aufruf-Argumente + cwd = directory (Ersatz-Skript schreibt os.getcwd()).
{
  zuruecksetzen(); modus("text");
  const h = await neu();
  const out = { system: [] };
  await anfrage(h, "s11", out);
  ergebnisse.cwd = { texte: wieder(out), argv: fs.readFileSync(WERK + "/aufrufe.log", "utf8").trim() };
}

// 12) Defensiv: kaputte Eingaben werfen nie.
{
  zuruecksetzen(); modus("text");
  const h = await KsWieder(undefined);
  let error = "";
  try {
    await h["experimental.chat.system.transform"](undefined, undefined);
    await h["experimental.chat.system.transform"]({ sessionID: "z" }, { system: [] });
    await h["experimental.chat.system.transform"]({}, { system: [] });
    await h["experimental.chat.system.transform"]({ sessionID: "z" }, {});
    await h.event({});
  } catch (e) { error = String(e); }
  ergebnisse.defensiv = { error, zaehler: aufrufe() };
}

// 13) Haengende client.session.get: Hook endet in der Frist, pusht nichts, kein Aufruf;
//     Fehlschlag wird gemerkt (genau 1 Client-Aufruf), nach Compact holt es neu.
{
  zuruecksetzen(); modus("text");
  process.env.KS_WIEDER_TIMEOUT_MS = "400";
  let clientAufrufe = 0;
  let haengt = true;
  const client = { session: { get: () => {
    clientAufrufe += 1;
    return haengt ? new Promise(() => {})
      : Promise.resolve({ data: { id: "h1" } });
  } } };
  const h = await neu(client);
  const o1 = { system: [] }, o2 = { system: [] }, o3 = { system: [] };
  const t0 = Date.now();
  await anfrage(h, "h1", o1);
  const d1 = Date.now() - t0;
  const t1 = Date.now();
  await anfrage(h, "h1", o2);
  await anfrage(h, "h1", o3);
  const d23 = Date.now() - t1;
  const zaehlerVor = aufrufe();
  const clientVor = clientAufrufe;
  haengt = false;
  // Nach Compact braucht der echte Kindprozess die Standard-Frist.
  delete process.env.KS_WIEDER_TIMEOUT_MS;
  await h.event({ event: { type: "session.compacted", properties: { sessionID: "h1" } } });
  const o4 = { system: [] };
  await anfrage(h, "h1", o4);
  ergebnisse.get_haengt = {
    d1, d23, system: [o1.system, o2.system, o3.system], zaehlerVor, clientVor,
    nachCompact: wieder(o4), clientNach: clientAufrufe, zaehlerNach: aufrufe(),
  };
}

// 14) Compact waehrend eines laufenden Abrufs: alter Text verworfen, naechste Anfrage holt neu.
{
  zuruecksetzen(); modus("langsam");
  const h = await neu();
  const o1 = { system: [] }, o2 = { system: [] };
  const lauf = anfrage(h, "k1", o1);
  await new Promise((r) => setTimeout(r, 300));
  await h.event({ event: { type: "session.compacted", properties: { sessionID: "k1" } } });
  modus("text");
  await lauf;
  await anfrage(h, "k1", o2);
  ergebnisse.compact_im_lauf = { o1: o1.system.slice(), o2: wieder(o2), zaehler: aufrufe() };
}

// 15) session.created mit parentID kommt, waehrend session.get offen ist; get antwortet
//     danach OHNE parentID -> Unter-Sitzung bleibt, nichts gepusht.
{
  zuruecksetzen(); modus("text");
  let frei;
  const client = { session: { get: () => new Promise((r) => { frei = r; }) } };
  const h = await neu(client);
  const out = { system: [] };
  const lauf = anfrage(h, "e1", out);
  await new Promise((r) => setTimeout(r, 100));
  await h.event({ event: { type: "session.created",
    properties: { info: { id: "e1", parentID: "ses_parent" } } } });
  frei({ data: { id: "e1" } });
  await lauf;
  ergebnisse.event_waehrend_get = { system: out.system.slice() };
}

// 16) Event kommt waehrend des laufenden Kindprozesses -> nichts gepusht.
{
  zuruecksetzen(); modus("langsam");
  const h = await neu();
  const out = { system: [] };
  const lauf = anfrage(h, "e2", out);
  await new Promise((r) => setTimeout(r, 400));
  await h.event({ event: { type: "session.updated",
    properties: { info: { id: "e2", parentID: "ses_parent" } } } });
  await lauf;
  ergebnisse.event_waehrend_kind = { system: out.system.slice() };
}

// 17) Compact waehrend offenem session.get; Frist laeuft ab; get wird aufgeloest;
//     naechste Anfrage startet einen NEUEN Abruf und zeigt den Text.
{
  zuruecksetzen(); modus("text");
  process.env.KS_WIEDER_TIMEOUT_MS = "400";
  let n = 0, frei1;
  const client = { session: { get: () => {
    n += 1;
    if (n === 1) return new Promise((r) => { frei1 = r; });
    return Promise.resolve({ data: { id: "r1" } });
  } } };
  const h = await neu(client);
  const o1 = { system: [] }, o2 = { system: [] };
  const lauf = anfrage(h, "r1", o1);
  await new Promise((r) => setTimeout(r, 100));
  await h.event({ event: { type: "session.compacted", properties: { sessionID: "r1" } } });
  await new Promise((r) => setTimeout(r, 600)); // Frist des alten Abrufs laeuft ab
  frei1({ data: { id: "r1" } });
  await lauf;
  // Der neue Abruf braucht einen echten Kindprozess und die Standard-Frist.
  delete process.env.KS_WIEDER_TIMEOUT_MS;
  await anfrage(h, "r1", o2);
  ergebnisse.compact_im_get = { o1: o1.system.slice(), o2: wieder(o2), zaehler: aufrufe() };
}

// 18) Compact waehrend des Kindprozesses: alter Text nirgends, neuer schon.
{
  zuruecksetzen(); modus("langsam");
  const h = await neu();
  const o1 = { system: [] }, o2 = { system: [] }, o3 = { system: [] };
  const lauf = anfrage(h, "r2", o1);
  await new Promise((r) => setTimeout(r, 300));
  await h.event({ event: { type: "session.compacted", properties: { sessionID: "r2" } } });
  modus("text");
  await anfrage(h, "r2", o2);
  await lauf;
  await anfrage(h, "r2", o3);
  ergebnisse.compact_im_kind = { o1: o1.system.slice(), o2: wieder(o2), o3: wieder(o3),
    zaehler: aufrufe() };
}

console.log(JSON.stringify(ergebnisse));
"""


def _treiber_lauf(tmp_path):
    werk = tmp_path / "werk"
    werk.mkdir()
    (werk / "ersatz.py").write_text(ERSATZ_SKRIPT, encoding="utf-8")
    projekt = tmp_path / "ticket_ordner"
    projekt.mkdir()
    driver = tmp_path / "driver.mjs"
    driver.write_text(TREIBER, encoding="utf-8")
    env = dict(os.environ, KS_WIEDER_SKRIPT=str(werk / "ersatz.py"))
    env['KS_TEST_V2_FIXTURE'] = __import__('pathlib').Path(REPO_ROOT, 'tests/oc_v2_fixture.mjs').as_uri()
    # Der Test-Prozess selbst kann eine KS-Untersitzung sein — Ausgangszustand frei.
    env.pop("KS_OC_SITZUNG_ART", None)
    env.pop("KS_SELBSTLAUF_STILL", None)
    env.pop("KS_WIEDER_TIMEOUT_MS", None)
    env["PATH"] = os.path.dirname(sys.executable) + os.pathsep + env.get("PATH", "")   # die Plugins rufen `python` (W5 L4)
    lauf = subprocess.run(
        [NODE, str(driver), PLUGIN, str(werk), str(projekt)],
        cwd=REPO_ROOT, env=env, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=180,
    )
    assert lauf.returncode == 0, "node-Treiber scheiterte:\n" + lauf.stderr
    return json.loads(lauf.stdout.strip().splitlines()[-1]), projekt


@require_node
def test_wieder_faelle(tmp_path):
    d, projekt = _treiber_lauf(tmp_path)

    # 1: erste Anfrage holt, die weiteren haengen denselben Text ohne neuen Aufruf an.
    h = d["haupt"]
    assert len(h["o1"]) == 1 and h["o1"][0].startswith("Wieder: Aufruf 1 "), h
    assert h["o1"] == h["o2"] == h["o3"], h
    assert h["zaehler"] == 1, h

    # 1b: gleichzeitige Anfragen teilen sich einen Abruf.
    g = d["gleichzeitig"]
    assert g["zaehler"] == 1, g
    assert all(len(t) == 1 and t == g["texte"][0] for t in g["texte"]), g

    # 2: session.compacted -> neuer Abruf, neuer Text; danach wieder gemerkt.
    c = d["compacted"]
    assert c["o1"][0].startswith("Wieder: Aufruf 1 "), c
    assert c["o2"][0].startswith("Wieder: Aufruf 2 "), c
    assert c["o3"] == c["o2"], c
    assert c["zaehler"] == 2, c

    # 3 + 4 + 5 + 6: Unter-Sitzungen und Stille-Marke schweigen, ohne Kindprozess.
    for name in ("sub_marke", "sub_parent", "sub_event", "still"):
        assert d[name]["texte"] == [], (name, d[name])
        assert d[name]["zaehler"] == 0, (name, d[name])

    # 7: "kein Ticket-Ordner" -> nichts angehaengt, einmal geholt.
    k = d["kein_ticket"]
    assert k["o1"] == [] and k["o2"] == [] and k["zaehler"] == 1, k

    # 8: Fehler und Timeout -> still, kein Wurf, keine Wiederholung.
    for name in ("fehler", "timeout"):
        e = d[name]
        assert e["o1"] == [] and e["o2"] == [], (name, e)
        assert e["error"] == "", (name, e)
        assert e["zaehler"] == 1, (name, e)

    # 9: ohne Marke / leer -> still.
    assert d["ohne_marke"]["o1"] == [] and d["ohne_marke"]["o2"] == []

    # 10: zwei Sitzungen getrennt gemerkt.
    z = d["zwei"]
    assert z["a"][0].startswith("Wieder: Aufruf 1 "), z
    assert z["b"][0].startswith("Wieder: Aufruf 2 "), z
    assert z["a2"] == z["a"] and z["zaehler"] == 2, z

    # 11: Aufruf `wieder --kurz`, Kindprozess mit cwd = directory.
    assert d["cwd"]["argv"] == "wieder --kurz", d["cwd"]
    text = d["cwd"]["texte"][0]
    cwd = text.split("cwd=", 1)[1]
    assert os.path.normcase(os.path.realpath(cwd)) == \
        os.path.normcase(os.path.realpath(str(projekt))), (cwd, projekt)

    # 13: haengende Sitzungs-Abfrage: 1 Client-Aufruf, Anfragen 2+3 sofort, still,
    # kein Kindprozess; nach Compact holt die naechste Anfrage neu.
    g13 = d["get_haengt"]
    assert g13["system"] == [[], [], []], g13
    assert g13["clientVor"] == 1 and g13["zaehlerVor"] == 0, g13
    assert g13["d1"] < 3000 and g13["d23"] < 200, g13
    assert len(g13["nachCompact"]) == 1, g13
    assert g13["nachCompact"][0].startswith("Wieder: Aufruf 1 "), g13
    assert g13["clientNach"] == 2 and g13["zaehlerNach"] == 1, g13

    # 14: Compact im laufenden Abruf: alter Text nicht angehaengt, neuer Abruf zeigt neuen Text.
    k14 = d["compact_im_lauf"]
    assert k14["o1"] == [], k14
    assert len(k14["o2"]) == 1 and k14["o2"][0].startswith("Wieder: Aufruf 2 "), k14
    assert k14["zaehler"] == 2, k14

    # 15 + 16: Unter-Sitzungs-Event waehrend get bzw. Kindprozess -> nichts gepusht.
    assert d["event_waehrend_get"]["system"] == [], d["event_waehrend_get"]
    assert d["event_waehrend_kind"]["system"] == [], d["event_waehrend_kind"]

    # 17: Compact im offenen get -> neuer Abruf (Kindprozess 1), Text angehaengt.
    r17 = d["compact_im_get"]
    assert r17["o1"] == [] and r17["zaehler"] == 1, r17
    assert len(r17["o2"]) == 1 and r17["o2"][0].startswith("Wieder: Aufruf 1 "), r17

    # 18: Compact im Kindprozess -> alter Text ("alt") nirgends, neuer Text da.
    r18 = d["compact_im_kind"]
    assert r18["o1"] == [], r18
    assert len(r18["o2"]) == 1 and "alt" not in r18["o2"][0], r18
    assert r18["o3"] == r18["o2"], r18

    # 12: kaputte Eingaben werfen nie und rufen nichts auf.
    assert d["defensiv"]["error"] == "", d["defensiv"]
    assert d["defensiv"]["zaehler"] == 0, d["defensiv"]


@require_node
def test_node_check_plugin():
    r = subprocess.run([NODE, "--check", PLUGIN],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr


def test_plugin_form_und_verbote():
    with open(PLUGIN, encoding="utf-8") as fh:
        src = fh.read()
    for pflicht in ('ctx.session.hook("context"', "output.system.push",
                    "wieder", "--kurz", "windowsHide", "KS_SELBSTLAUF_STILL",
                    "KS_OC_SITZUNG_ART", "session.compaction.ended"):
        assert pflicht in src, "Pflicht-Baustein fehlt im Plugin: %r" % pflicht
    assert "providers(" not in src, "Plugin darf client.config.providers() nie aufrufen"
    assert "console." not in src, "Plugin darf im Normalbetrieb nichts loggen"
