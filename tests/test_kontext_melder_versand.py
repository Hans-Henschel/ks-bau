"""E7.12g: echte JS-Melder, nur execFile an der Prozessgrenze ersetzt.

V1: Node ist die geprüfte Laufzeit. 30 s Test-Timeout als H6-Hängeschutz.
Der nicht zurückkehrende Ersatz beweist, dass kein Messpunkt ausgelassen wird.
"""
import json
import os
import subprocess
from pathlib import Path

import pytest

from start_hilfe import verborgen_kwargs

ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Echter Node-Prozess mit den echten JS-Meldern; nur execFile ist ersetzt, "
                         "ein Ersatz im Python-Prozess würde die Melder-Logik nicht prüfen",
    zustaendig="ticket-2678",
)


@pytest.mark.parametrize("werkzeug", ["opencode", "pi"])
def test_jede_messung_startet_kern_auch_ohne_rueckkehr(tmp_path, werkzeug):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "AGENTS.md").touch()
    (tmp_path / "scripts/wurzeln.py").touch()
    ordner = tmp_path / (".opencode/plugins" if werkzeug == "opencode" else ".pi/extensions")
    ordner.mkdir(parents=True)
    quelle = ROOT / (".opencode/plugins" if werkzeug == "opencode" else ".pi/extensions") / "ks_kontext_melder.js"
    src = quelle.read_text(encoding="utf-8").replace('from "node:child_process"', 'from "../../fake.mjs"')
    modul = ordner / "ks_kontext_melder.mjs"
    modul.write_text(src, encoding="utf-8")
    (tmp_path / "fake.mjs").write_text('''export const calls = [];
export function execFile(bin, args, options, callback) {
  if (args.includes('--schwellen')) callback(null, JSON.stringify({kennung:'ticket-1', melden:50, halten:65}));
  else {
    calls.push({bin, args, options});
    if (calls.length === 2) callback(new Error('Probe-Versandfehler'), '', 'sicher gescheitert');
    // Alle anderen kehren nie zurück. Das darf keine Messung auslassen.
  }
  return {stdin:{end(){}}};
}
''', encoding="utf-8")
    driver = tmp_path / "fahrer.mjs"
    driver.write_text('''import {calls} from './fake.mjs';
const m = await import(process.argv[2]);
const cwd = process.cwd();
let lines = [], hooks = {}, wert = 0;
if (process.argv[3] === 'opencode') {
  const h = await m.KsKontextMelder({directory:cwd});
  for (const n of [200,700,700,200]) {
    await h.event({event:{type:'message.part.updated', properties:{part:{type:'step-finish',sessionID:'probe',tokens:{input:n,cache:{read:0,write:0}}}}}});
    const out = {system:[]};
    await h['experimental.chat.system.transform']({sessionID:'probe',model:{limit:{context:1000}}},out);
    lines.push(...out.system);
  }
  process.env.KS_SELBSTLAUF_STILL = '1';
  await h['experimental.chat.system.transform']({sessionID:'probe',model:{limit:{context:1000}}},{system:[]});
} else {
  m.default({registerTool(){},on(name, f){hooks[name] = f;}});
  const ctx = {cwd,sessionManager:{getSessionId:()=> 'probe'},getContextUsage:()=>({tokens:wert,contextWindow:1000}),ui:{notify(){}}};
  for (const n of [200,700,700,200]) {
    wert = n;
    const r = await hooks.context({messages:[]},ctx);
    lines.push(...(r?.messages || []).map(x=>x.content));
  }
  process.env.KS_SELBSTLAUF_STILL = '1';
  await hooks.context({messages:[]},ctx);
}
process.stdout.write(JSON.stringify({calls,lines}));
''', encoding="utf-8")
    env = dict(os.environ)
    env.pop("KS_SELBSTLAUF_STILL", None)
    env.pop("KS_OC_SITZUNG_ART", None)
    r = subprocess.run(["node", str(driver), modul.as_uri(), werkzeug], cwd=tmp_path,
                       env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                       encoding="utf-8", timeout=30, **verborgen_kwargs())
    assert r.returncode == 0, r.stderr
    result = json.loads(r.stdout)
    assert len(result["calls"]) == 4
    werte = []
    for call in result["calls"]:
        args = call["args"]
        assert "--fuellstand" in args
        assert args[args.index("--werkzeug") + 1] == werkzeug
        assert args[args.index("--sitzung") + 1] == "probe"
        assert float(args[args.index("--gemessen") + 1]) > 0
        werte.append(float(args[args.index("--tokens") + 1]))
    assert werte == [200, 700, 700, 200]
    assert sum("Schwelle erreicht, Halt" in s for s in result["lines"]) == 1
