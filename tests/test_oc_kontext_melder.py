# -*- coding: utf-8 -*-
"""Tests fuer den OpenCode-Kontext-Melder (W-RG-9; bis dahin `test_oc_selbstlauf_melder.py`).

Laedt `.opencode/plugins/ks_kontext_melder/index.js` mit `node` und treibt die Hooks mit gestellten
Eingaben. Das Plugin meldet keine Stellung mehr, nur die Fuellstands-Zeilen (Melde- und
Halte-Schwelle). Schwellen und Kennung holt es mit EINEM Kindprozess
`python scripts/kontext_fuellstand.py --schwellen --json --cwd <ort>`.

Zwei Laeufe, kein Test-Haken im Plugin:
  * ECHT:      das Plugin im Repo mit dem echten Skript (Schwellen 50/65, Kennung ueber eine
               Fixture-Bereichs-Tabelle `KS_SCHREIBBEREICHE`); es gibt weder `selbstlauf.json`
               noch `scripts/selbstlauf.py`.
  * ATTRAPPE:  eine Kopie des Plugins in einem Wegwerf-Baum mit einem Attrappen-Skript
               `scripts/kontext_fuellstand.py`, das die Antwort aus `FAKE_SCHWELLEN` druckt —
               fuer andere Schwellen, ungueltige Felder und fehlende Kennung.
Der Zwischenspeicher wird ueber `KS_SELBSTLAUF_MELDER_CACHE_MS=0` ausgeschaltet (Test-Naht,
bleibt unter dem alten Namen).

Faelle: Unter-Sitzung still (Marke UND Eltern-Verweis) · Marke still · Fuellstand unter Schwelle
still · bei Schwelle genau eine Zeile mit richtigen Zahlen · Ruecksetzen bei `session.compacted` ·
fehlendes `limit.context` => keine Zeile · Kindprozess-Fehler/Zeitueberschreitung/ungueltige
Ausgabe => laute Zeile mit Grund, kein Wurf · keine Kennung bestimmbar => still · 40/60 Melde-Zeile bei 40 und Halte-Zeile bei 60, je
einmal · ungueltige Felder => keine Ersatzzahl, laute Zeile (Entwurf W-RG-9 §5.4).

Ist `node` nicht vorhanden, wird sauber uebersprungen (wie das Muster
`tests/test_oc_disziplin_reminder.py`).
"""

import json
import os
import shutil
import subprocess
import sys

import pytest

from scripts import wurzeln
from scripts.start_hilfe import verborgen_kwargs


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Test startet das OpenCode-Plugin .opencode/plugins/ks_kontext_melder/index.js in einem echten node-Prozess und treibt dessen Hooks; ohne echtes node waere die JavaScript-Grenze nicht belegt",
    zustaendig="ticket-1301",
)

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.normpath(os.path.join(HERE, ".."))
PLUGIN = os.path.join(REPO_ROOT, ".opencode", "plugins", "ks_kontext_melder", "index.js")

NODE = shutil.which("node")
require_node = pytest.mark.skipif(NODE is None, reason="node nicht im PATH")

KENNUNG = "ticket-8801"


def _halte(prozent, tokens):
    # Anweisung wandert aus dem Plugin in `nachzug.py` (#4033, eine Textquelle): die feste Zeile nennt nur noch die Messung.
    return "Kontext %s: %d von 1000 (%d %%) - Schwelle erreicht" % (KENNUNG, tokens, prozent)


def _melde(prozent, tokens):
    return "Kontext %s: %d von 1000 (%d %%) - Melde-Schwelle erreicht" % (KENNUNG, tokens, prozent)


# Gemeinsame Helfer der beiden Treiber (je Fall eine FRISCHE Plugin-Instanz).
KOPF = r"""
const pluginUrl = "file:///" + process.argv[2].replace(/\\/g, "/");
const { default: plugin } = await import(pluginUrl);
const { fixtureFactory } = await import(process.env.KS_TEST_V2_FIXTURE);
const KsKontextMelder = fixtureFactory(plugin);

const PROJEKT = "@@PROJEKT@@";

function neu(client) {
  return KsKontextMelder({ directory: PROJEKT, worktree: PROJEKT, client: client });
}
function kontext(out) {
  return out.system.filter((s) => typeof s === "string" && s.startsWith("Kontext "));
}
function hook(h) {
  return h["experimental.chat.system.transform"];
}
async function schritt(h, sessionID, system, model) {
  const m = model === undefined ? { limit: { context: 1000000 } } : model;
  await hook(h)({ sessionID, model: m }, system);
}
function stepFinish(sessionID, input, read, write) {
  return {
    type: "message.part.updated",
    properties: {
      part: {
        type: "step-finish",
        sessionID,
        tokens: { input, output: 0, reasoning: 0, cache: { read, write } },
      },
    },
  };
}
function compacted(sessionID) {
  return { type: "session.compacted", properties: { sessionID } };
}
const GROSS = { limit: { context: 1000 } };
const ergebnisse = {};
"""
# Der Arbeitsordner ist ein Ticket-Ordner unter dem Ticket-Dach: daraus entsteht die Kennung `ticket-8801`.
KOPF = KOPF.replace("@@PROJEKT@@", wurzeln.DEFAULT_MAIN_ROOT + ".worktrees/8801")


TREIBER_ECHT = KOPF + r"""
// 1) Unter-Sitzung ueber die Umgebungs-Marke: still.
{
  process.env.KS_OC_SITZUNG_ART = "sub";
  const h = await neu();
  const out = { system: [] };
  await h.event({ event: stepFinish("s1", 600, 100, 0) });
  await schritt(h, "s1", out, GROSS);
  delete process.env.KS_OC_SITZUNG_ART;
  ergebnisse.unter_sitzung_env = out.system.slice();
}

// 2) Unter-Sitzung ueber den Eltern-Verweis (Client-Auskunft): still.
{
  const client = {
    session: { get: async () => ({ data: { id: "s2", parentID: "ses_parent" } }) },
  };
  const h = await neu(client);
  const out = { system: [] };
  await h.event({ event: stepFinish("s2", 600, 100, 0) });
  await schritt(h, "s2", out, GROSS);
  ergebnisse.eltern_sitzung = out.system.slice();
}

// 3) Stille-Marke KS_SELBSTLAUF_STILL=1: still.
{
  process.env.KS_SELBSTLAUF_STILL = "1";
  const h = await neu();
  const out = { system: [] };
  await h.event({ event: stepFinish("s3", 600, 100, 0) });
  await schritt(h, "s3", out, GROSS);
  delete process.env.KS_SELBSTLAUF_STILL;
  ergebnisse.marke_still = out.system.slice();
}

// 4) Fuellstand unter der Melde-Schwelle (40 %): keine Zeile; es gibt nie eine Stellungs-Zeile.
{
  const h = await neu();
  const out = { system: [] };
  await schritt(h, "s4", out);
  await h.event({ event: stepFinish("s4", 300, 100, 0) });
  await schritt(h, "s4", out, GROSS);
  ergebnisse.fuellstand_unter = out.system.slice();
}

// 5) Genau auf der Melde-Schwelle (50 %): genau EINE Zeile; dann auf der Halte-Schwelle (65 %): genau eine.
{
  const h = await neu();
  const out = { system: [] };
  await h.event({ event: stepFinish("s5", 400, 100, 0) });
  await schritt(h, "s5", out, GROSS);
  await schritt(h, "s5", out, GROSS);
  ergebnisse.melde_schwelle = kontext(out);
  await h.event({ event: stepFinish("s5", 550, 100, 0) });
  await schritt(h, "s5", out, GROSS);
  await schritt(h, "s5", out, GROSS);
  ergebnisse.melde_dann_halte = kontext(out);
}

// 6) session.compacted setzt zurueck; erneutes Ueberschreiten meldet wieder.
{
  const h = await neu();
  const out = { system: [] };
  await h.event({ event: stepFinish("s6", 550, 100, 0) });
  await schritt(h, "s6", out, GROSS);
  await h.event({ event: compacted("s6") });
  await h.event({ event: stepFinish("s6", 550, 100, 0) });
  await schritt(h, "s6", out, GROSS);
  ergebnisse.compacted = kontext(out);
}

// 7) Fehlendes limit.context: keine Zeile (nie schaetzen).
{
  const h = await neu();
  const out = { system: [] };
  await h.event({ event: stepFinish("s7", 550, 100, 0) });
  await schritt(h, "s7", out, {});
  ergebnisse.fehlendes_limit = out.system.slice();
}

// 8) Kindprozess-Fehler: laute Zeile, kein Wurf.
{
  const h = await neu();
  const out = { system: [] };
  await h.event({ event: stepFinish("s8", 550, 100, 0) });
  const altPath = process.env.PATH || process.env.Path;
  process.env.PATH = process.argv[3];
  let error = "";
  try {
    await schritt(h, "s8", out, GROSS);
  } catch (e) {
    error = String(e);
  }
  process.env.PATH = altPath;
  ergebnisse.kindprozess_fehler = { system: out.system.slice(), error };
}

// 9) Kindprozess-Zeitueberschreitung: laute Zeile, kein Wurf.
{
  process.env.KS_SELBSTLAUF_MELDER_TIMEOUT_MS = "1";
  const h = await neu();
  const out = { system: [] };
  await h.event({ event: stepFinish("s9", 550, 100, 0) });
  let error = "";
  try {
    await schritt(h, "s9", out, GROSS);
  } catch (e) {
    error = String(e);
  }
  delete process.env.KS_SELBSTLAUF_MELDER_TIMEOUT_MS;
  ergebnisse.kindprozess_timeout = { system: out.system.slice(), error };
}

// 10) Keine Kennung bestimmbar: still (kein Standard-Rueckfall).
{
  const h = await KsKontextMelder({ directory: "X:/Fremd/x", worktree: "X:/Fremd/x" });
  const out = { system: [] };
  await h.event({ event: stepFinish("s10", 550, 100, 0) });
  await schritt(h, "s10", out, GROSS);
  ergebnisse.kein_set = out.system.slice();
}

console.log(JSON.stringify(ergebnisse));
"""

TREIBER_ATTRAPPE = KOPF + r"""
function schwellen(wert) {
  process.env.FAKE_SCHWELLEN = JSON.stringify(wert);
}

// A) 40/60: Melde-Zeile bei 40 Prozent, Halte-Zeile bei 60, je GENAU EINMAL (melden < halten).
{
  schwellen({ melden: 40, halten: 60, kennung: "ticket-8801" });
  const h = await neu();
  const out = { system: [] };
  await h.event({ event: stepFinish("a", 300, 100, 0) }); // 400/1000 = 40 %
  await schritt(h, "a", out, GROSS);
  await schritt(h, "a", out, GROSS);
  await h.event({ event: stepFinish("a", 500, 100, 0) }); // 600/1000 = 60 %
  await schritt(h, "a", out, GROSS);
  await schritt(h, "a", out, GROSS);
  ergebnisse.melde_und_halte = kontext(out);
}

// B) Ungueltige Felder: keine Ersatzzahl. `halten` ungueltig -> gar keine Zeile;
//    `melden` ungueltig -> nur die Halte-Zeile.
{
  schwellen({ melden: "x", halten: null, kennung: "ticket-8801" });
  const h = await neu();
  const out = { system: [] };
  await h.event({ event: stepFinish("b", 500, 100, 0) }); // 600/1000 = 60 %
  await schritt(h, "b", out, GROSS);
  ergebnisse.felder_ungueltig_halten = kontext(out);

  schwellen({ melden: "x", halten: 50, kennung: "ticket-8801" });
  const h2 = await neu();
  const out2 = { system: [] };
  await h2.event({ event: stepFinish("b2", 500, 100, 0) }); // 600/1000 = 60 %
  await schritt(h2, "b2", out2, GROSS);
  ergebnisse.felder_ungueltig_melden = kontext(out2);
}

// C) Fehlende oder leere Kennung: still, auch bei bester Schwelle.
{
  for (const [name, wert] of [["ohne_kennung", { melden: 40, halten: 60 }],
                              ["leere_kennung", { melden: 40, halten: 60, kennung: "" }],
                              ["null_kennung", { melden: 40, halten: 60, kennung: null }]]) {
    schwellen(wert);
    const h = await neu();
    const out = { system: [] };
    await h.event({ event: stepFinish("c" + name, 500, 100, 0) });
    await schritt(h, "c" + name, out, GROSS);
    ergebnisse[name] = out.system.slice();
  }
}

// D) Keine verwertbare Antwort (leere Ausgabe): laute Zeile, kein Wurf.
{
  process.env.FAKE_SCHWELLEN = "";
  const h = await neu();
  const out = { system: [] };
  await h.event({ event: stepFinish("d", 500, 100, 0) });
  let error = "";
  try {
    await schritt(h, "d", out, GROSS);
  } catch (e) {
    error = String(e);
  }
  ergebnisse.leere_antwort = { system: out.system.slice(), error };
}

console.log(JSON.stringify(ergebnisse));
"""

ATTRAPPE_SKRIPT = (
    "import os, sys\n"
    "sys.stdout.write(os.environ.get('FAKE_SCHWELLEN', ''))\n"
)


def _umgebung(tmp_path):
    tabelle = tmp_path / "bereiche.json"
    tabelle.write_text(json.dumps({"bereiche": [
        {"projekt": "Test", "bereich": r"^[a-z]:/01_agent_{set}(?:/|$)", "set": "*"},
    ]}), encoding="utf-8")
    env = dict(
        os.environ,
        KS_SCHREIBBEREICHE=str(tabelle),
        KS_SELBSTLAUF_MELDER_CACHE_MS="0",
    )
    # Der Test-Prozess selbst kann eine KS-Untersitzung sein (KS_OC_SITZUNG_ART=sub
    # / KS_SELBSTLAUF_STILL=1) — fuer die Faelle muss der Ausgangszustand frei sein;
    # die Still-Faelle setzt der Treiber selbst.
    env.pop("KS_OC_SITZUNG_ART", None)
    env.pop("KS_SELBSTLAUF_STILL", None)
    env["PATH"] = os.path.dirname(sys.executable) + os.pathsep + env.get("PATH", "")   # die Plugins rufen `python` (W5 L4)
    return env


def _treiber_lauf(tmp_path, code, plugin, extra_arg="", name="driver.mjs"):
    driver = tmp_path / name
    driver.write_text(code, encoding="utf-8")
    fixture_uri = __import__('pathlib').Path(REPO_ROOT, 'tests/oc_v2_fixture.mjs').as_uri()
    lauf = subprocess.run(
        [NODE, str(driver), plugin, extra_arg],
        cwd=REPO_ROOT, env={**_umgebung(tmp_path), 'KS_TEST_V2_FIXTURE': fixture_uri}, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=180,
        **verborgen_kwargs(),
    )
    assert lauf.returncode == 0, "node-Treiber scheiterte:\n" + lauf.stderr
    return json.loads(lauf.stdout.strip().splitlines()[-1])


@require_node
def test_kontext_melder_faelle_echtes_skript(tmp_path):
    leer = tmp_path / "leer"
    leer.mkdir()
    d = _treiber_lauf(tmp_path, TREIBER_ECHT, PLUGIN, extra_arg=str(leer))

    # 1 - 3: Unter-Sitzung (Marke/Eltern) und Stille-Marke schweigen vollstaendig.
    assert d["unter_sitzung_env"] == [], d["unter_sitzung_env"]
    assert d["eltern_sitzung"] == [], d["eltern_sitzung"]
    assert d["marke_still"] == [], d["marke_still"]

    # 4: unter der Schwelle keine Zeile (und nie eine Stellungs-Zeile).
    assert d["fuellstand_unter"] == [], d["fuellstand_unter"]

    # 5: 50 % = genau eine Melde-Zeile, 65 % danach genau eine Halte-Zeile (echte Schwellen 50/65).
    assert d["melde_schwelle"] == [_melde(50, 500)], d["melde_schwelle"]
    assert d["melde_dann_halte"] == [_melde(50, 500), _halte(65, 650)], d["melde_dann_halte"]

    # 6: session.compacted setzt zurueck, erneutes Ueberschreiten meldet wieder.
    assert d["compacted"] == [_halte(65, 650), _halte(65, 650)], d["compacted"]

    # V2 resolves metadata separately: an absent window is now reported explicitly,
    # never replaced by an invented number (stronger observability, same numeric boundary).
    assert d["fehlendes_limit"] == ['Kontext: Modellfenster nicht bestimmbar; Fuellstand selbst messen.']

    # 8 + 9: Kindprozess-Fehler/Timeout -> laute Zeile mit Grund, keine Ersatz-Zahl, kein Wurf.
    f = d["kindprozess_fehler"]
    assert f["error"] == "" and len(f["system"]) == 1, f
    assert f["system"][0].startswith("Kontext <unbekannt>: Schwellen nicht lesbar (Kindprozess scheiterte"), f
    assert f["system"][0].endswith("Fuellstand selbst messen: python scripts/kontext_fuellstand.py"), f
    t = d["kindprozess_timeout"]
    assert t["error"] == "" and len(t["system"]) == 1, t
    assert "Schwellen nicht lesbar (Kindprozess scheiterte: Zeitueberschreitung)" in t["system"][0], t
    assert not any("von 1000" in z for z in f["system"] + t["system"]), "keine Ersatz-Zahl"

    # 10: keine Kennung bestimmbar -> still.
    assert d["kein_set"] == [], d["kein_set"]


@require_node
def test_kontext_melder_schwellen_nur_aus_dem_skript(tmp_path):
    """Die Zahlen kommen allein aus `kontext_fuellstand.py --schwellen`; fehlt eine, entsteht keine
    Zeile (keine Ersatzzahl in JavaScript), fehlt die Kennung, schweigt der Melder."""
    baum = tmp_path / "attrappe"
    (baum / ".opencode" / "plugins").mkdir(parents=True)
    (baum / "scripts").mkdir()
    plugin = baum / ".opencode" / "plugins" / "ks_kontext_melder" / "index.js"
    plugin.parent.mkdir()
    shutil.copyfile(PLUGIN, plugin)
    (baum / ".opencode/lib").mkdir()
    shutil.copyfile(os.path.join(REPO_ROOT, '.opencode/lib/events.js'), baum / '.opencode/lib/events.js')
    (baum / 'package.json').write_text('{"type":"module"}', encoding='utf-8')
    (baum / "scripts" / "kontext_fuellstand.py").write_text(ATTRAPPE_SKRIPT, encoding="utf-8")

    d = _treiber_lauf(tmp_path, TREIBER_ATTRAPPE, str(plugin), name="driver_attrappe.mjs")

    # A: 40/60 — Melde-Zeile bei 40, Halte-Zeile bei 60, je genau einmal.
    assert d["melde_und_halte"] == [_melde(40, 400), _halte(60, 600)], d["melde_und_halte"]
    # B: ungueltige Felder — halten ungueltig -> laute Zeile, keine Ersatzzahl; melden ungueltig -> nur die Halte-Zeile.
    assert d["felder_ungueltig_halten"] == [
        "Kontext ticket-8801: Schwellen nicht lesbar (Schwelle halten fehlt oder ist ungueltig)"
        " - Fuellstand selbst messen: python scripts/kontext_fuellstand.py"], d["felder_ungueltig_halten"]
    assert d["felder_ungueltig_melden"] == [_halte(60, 600)], d["felder_ungueltig_melden"]
    # C: ohne verwertbare Kennung schweigt der Melder.
    for name in ("ohne_kennung", "leere_kennung", "null_kennung"):
        assert d[name] == [], (name, d[name])
    # D: leere Antwort (ungueltige Ausgabe) -> laute Zeile, kein Wurf.
    assert d["leere_antwort"] == {"system": [
        "Kontext <unbekannt>: Schwellen nicht lesbar (Ausgabe ist kein gueltiges JSON)"
        " - Fuellstand selbst messen: python scripts/kontext_fuellstand.py"], "error": ""}, d["leere_antwort"]


@require_node
def test_node_check_plugin():
    r = subprocess.run([NODE, "--check", PLUGIN],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr


def test_plugin_form_und_verbote():
    with open(PLUGIN, encoding="utf-8") as fh:
        src = fh.read()
    for pflicht in ('ctx.session.hook("context"', "output.system.push",
                    "Kontext ", "KS_SELBSTLAUF_STILL", "kontext_fuellstand.py", "--schwellen",
                    "KS_OC_SITZUNG_ART", "session.compaction.ended", "ctx.session.context",
                    "limit.context"):
        assert pflicht in src, "Pflicht-Baustein fehlt im Plugin: %r" % pflicht
    # Keine Stellung mehr: weder der Schalter noch seine Zeile.
    assert "selbstlauf.py" not in src and "selbstlauf.json" not in src
    assert "Selbstlauf fuer " not in src
    # Nie: client.config.providers() aufrufen; kein Log im Normalbetrieb.
    assert "providers(" not in src, "Plugin darf client.config.providers() nie aufrufen"
    assert "console." not in src, "Plugin darf im Normalbetrieb nichts loggen"
