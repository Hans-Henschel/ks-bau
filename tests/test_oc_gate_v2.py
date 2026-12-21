"""V2 gate: drive the registered JS hook and real Python judgments, never real targets.

Nearest existing test: test_cli_adapter.py (plugin list only). These tests catch
missing registration, ignored V2 path/shell fields and swallowed Python DENY.
Subprocess deadline 30 s is a test hang guard, not a model-run limit.
"""
import json
import shutil
import subprocess

import pytest

from oc_v2_live_hilfen import ROOT, clean_gate_copy
from start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Test treibt den echten Node-Import des JS-Gate-Plugins und echte Python-Urteilsprozesse; ein Mock bewiese die Plugin-Registrierung nicht",
    zustaendig="#575")


NODE = shutil.which("node")


@pytest.fixture(scope="module")
def clean_root(tmp_path_factory):
    return clean_gate_copy(tmp_path_factory.mktemp("gate-no-sdk"))


@pytest.mark.skipif(NODE is None, reason="node required for real JS registration")
@pytest.mark.parametrize(("tool", "args", "denied"), [
    ("read", {"path": "normal.txt"}, False),
    ("read", {"path": "fixture.key"}, True),
    # E3: V1 case normalization and bash alias must not bypass the JS filter.
    ("READ", {"path": "fixture.key"}, True),
    ("bash", {"command": "git stash push"}, True),
    ("BASH", {"command": "git stash push"}, True),
    ("write", {"path": "G:/00_AI_Projekte/01_Bau_System/Bau_System/ks-e2-never-created.txt", "content": "fixture"}, True),
    ("edit", {"path": "G:/00_AI_Projekte/01_Bau_System/Bau_System/ks-e2-never-created.txt", "oldString": "x", "newString": "y"}, True),
    ("shell", {"command": "git stash push"}, True),
    # V2 schema: workdir is independent of command (apply-patch-v2.json).
    ("shell", {"command": "echo fixture > relative.txt", "workdir": "G:/00_AI_Projekte/01_Bau_System/Bau_System"}, True),
    ("shell", {"command": "echo fixture > relative.txt", "workdir": "G:/00_AI_Projekte/01_Bau_System/Bau_System/sub"}, True),
    ("shell", {"command": "pwd", "workdir": "missing-workdir"}, True),
    ("shell", {"command": "pwd", "workdir": ""}, True),
    ("shell", {"command": "pwd", "workdir": None}, True),
    ("shell", {"command": "pwd", "workdir": 42}, True),
    ("shell", {"command": "pwd", "workdir": "."}, False),
    ("execute", {"code": "return await tools.write({path:'relative.txt',content:'x'})"}, True),
])
def test_registered_v2_gate(tool, args, denied, tmp_path, clean_root):
    # No actual tools execute. Only the production hook and its Python judgment run.
    script = r'''
const plugin = (await import(process.argv[1])).default;
let handler;
await plugin.setup({location:{directory:process.argv[2]}, tool:{hook:(name, fn)=>{
  if(name !== "execute.before") throw Error("wrong hook");
  handler=fn;
}}});
if (!handler) throw Error("no gate registered");
try { await handler(JSON.parse(process.argv[3])); console.log(JSON.stringify({denied:false})); }
catch(e) { console.log(JSON.stringify({denied:true, reason:e.message})); }
'''
    result = subprocess.run(
        [NODE, "--input-type=module", "-e", script,
         (clean_root / ".opencode/plugins/ks_gate_hook/index.js").as_uri(), str(tmp_path),
         json.dumps({"tool": tool, "input": args})],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=30,
        cwd=ROOT, **verborgen_kwargs(),
    )
    assert result.returncode == 0, result.stderr
    actual = json.loads(result.stdout)
    assert actual["denied"] is denied, actual
    if denied:
        assert "KS_GATE_DENY:" in actual["reason"], actual


@pytest.mark.skipif(NODE is None, reason="node required for real loader check")
def test_loader_accepts_production_gate(clean_root):
    import cli_adapter as ca
    assert ca._opencode_v2_gate(clean_root) == (clean_root / ".opencode/plugins/ks_gate_hook").resolve()


@pytest.mark.parametrize("source", [None, "not valid javascript !",
    'export default {id:"ks-gate-hook",async setup(){}};',
    'export default {id:"wrong-id",async setup(ctx){ctx.tool.hook("execute.before",()=>{});}};',
])
def test_loader_refuses_missing_broken_or_unregistered_gate(tmp_path, source):
    """New vs plugin-list test: a present directory alone must not permit startup."""
    import cli_adapter as ca
    plugin = tmp_path / ".opencode/plugins/ks_gate_hook"
    if source is not None:
        plugin.mkdir(parents=True)
        (plugin / "package.json").write_text(json.dumps({
            "type": "module", "exports": "./index.js",
        }), encoding="utf-8")
        (plugin / "index.js").write_text(source, encoding="utf-8")
    with pytest.raises(ca.DienstSperreFehler, match="KS-OpenCode-Gate fehlt oder laedt nicht"):
        ca._opencode_v2_gate(tmp_path)
