"""PI-A4-Fix: ks_kernel_loader.js haengt die KS-Set-Zeile in JEDEM Run an."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Test faehrt ks_kernel_loader.js dreimal in einem echten node-Prozess (ES-Modul-Treiber); das Anhaengen der KS-Set-Zeile in jedem Lauf ist nur in echtem node belegbar",
    zustaendig="ticket-1301",
)

_REPO = Path(__file__).resolve().parents[1]
_LADER = _REPO / ".pi" / "extensions" / "ks_kernel_loader.js"

_TREIBER = """
import f from "./.pi/extensions/ks_kernel_loader.js";
let h; f({ on: (n, fn) => { if (n === "before_agent_start") h = fn; } });
const aus = [];
for (let i = 0; i < 3; i++) {
  const r = await h({ systemPrompt: "BASIS" }, { cwd: process.cwd() });
  aus.push(r === undefined ? null : r.systemPrompt);
}
console.log(JSON.stringify(aus));
"""


@pytest.mark.skipif(shutil.which("node") is None,
                    reason="node fehlt")
def test_set_zeile_in_jedem_run(tmp_path):
    (tmp_path / "AGENTS.md").write_text("x", encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    # Stamm-Marke (W-RG-9) und Auskunft: der Lader fragt `kontext_fuellstand.py --schwellen --json`.
    (tmp_path / "scripts" / "wurzeln.py").write_text("", encoding="utf-8")
    (tmp_path / "scripts" / "kontext_fuellstand.py").write_text(
        'import json\nprint(json.dumps({"melden": 50, "halten": 65, "kennung": "set-test"}))\n',
        encoding="utf-8")
    ext = tmp_path / ".pi" / "extensions"
    ext.mkdir(parents=True)
    shutil.copy(_LADER, ext / "ks_kernel_loader.js")
    (tmp_path / "package.json").write_text('{"type":"module"}', encoding="utf-8")
    (tmp_path / "treiber.mjs").write_text(_TREIBER, encoding="utf-8")
    env = dict(os.environ)
    env["PATH"] = os.path.dirname(sys.executable) + os.pathsep + env.get("PATH", "")   # die Plugins rufen `python` (W5 L4)
    p = subprocess.run(["node", "treiber.mjs"], cwd=tmp_path, capture_output=True,
                       text=True, encoding="utf-8", timeout=60, env=env)
    assert p.returncode == 0, p.stderr
    prompts = json.loads(p.stdout.strip())
    assert len(prompts) == 3
    for t in prompts:  # Run 1, 2 UND 3 tragen die Zeile, Basis bleibt davor stehen
        assert t is not None and t.startswith("BASIS")
        assert "KS-Set: set-test | Quelle: scripts/kontext_fuellstand.py --schwellen" in t
        assert "Selbstlauf" not in t
