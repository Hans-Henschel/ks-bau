"""V2 gate: drive the registered JS hook and real Python judgments, never real targets.

Nearest existing test: test_cli_adapter.py (plugin list only). These tests catch
missing registration, ignored V2 path/shell fields and swallowed Python DENY.
Subprocess deadline 30 s is a test hang guard, not a model-run limit.
"""
import json
import shutil
import subprocess
import sys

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
    # W13-C3a/V7: uncheckable workdir is an outage, not a harmless-command denial.
    # Each changed expectation retains a destructive counterprobe below.
    ("shell", {"command": "pwd", "workdir": "missing-workdir"}, False),
    ("shell", {"command": "rm fixture", "workdir": "missing-workdir"}, True),
    ("shell", {"command": "pwd", "workdir": ""}, False),
    ("shell", {"command": "rm fixture", "workdir": ""}, True),
    ("shell", {"command": "pwd", "workdir": None}, False),
    ("shell", {"command": "rm fixture", "workdir": None}, True),
    ("shell", {"command": "pwd", "workdir": 42}, False),
    ("shell", {"command": "rm fixture", "workdir": 42}, True),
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
        check=False, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=30,
        cwd=ROOT, **verborgen_kwargs(),
    )
    assert result.returncode == 0, result.stderr
    actual = json.loads(result.stdout)
    assert actual["denied"] is denied, actual
    if denied:
        assert "KS_GATE_DENY:" in actual["reason"], actual


@pytest.mark.parametrize("shell", ["bash", "pwsh.exe"])
def test_verwerfen_rot_und_gruen(tmp_path, monkeypatch, shell):
    # V1: echte Python-Prozesse pruefen workdir und die durchgereichte Host-Umgebung.
    from test_codex_hooks_e712a import _verwerfen_git, _verwerfen_repo
    repo = _verwerfen_repo(tmp_path)
    clean_parent = tmp_path / "clean"
    clean_parent.mkdir()
    clean = _verwerfen_repo(clean_parent)
    # _shell_name() prueft nur die Datei; keine installierte Shell wird gestartet.
    # Windows darf zuerst Git-Bash finden: beide Bash-Wege haben dieselbe Grammatik.
    shell_path = tmp_path / shell
    shell_path.touch()
    monkeypatch.setenv("SHELL", str(shell_path))
    script = ROOT / "scripts/hooks/opencode_gate_adapter.py"

    def urteil(command, cwd=repo, **args):
        p = subprocess.run([sys.executable, str(script)], check=False, input=json.dumps({
            "tool": "shell", "args": {"command": command, **args}, "cwd": str(cwd)}).encode(),
            capture_output=True, timeout=60)
        assert p.returncode in (0, 2), p.stderr
        return p.returncode, json.loads(p.stdout) if p.stdout else None

    assert urteil("git reset --hard")[0] == 0
    (repo / "f").write_text("zwei\n", encoding="utf-8")
    _verwerfen_git(repo, "add", "f")  # echte Vormerkung fuer restore --staged
    rc, obj = urteil("git reset --hard")
    assert rc == 2
    from scripts.hooks.checks.git_verwerfen import verwerfen_grund
    grammar = "powershell" if shell == "pwsh.exe" else "bash"
    assert obj["reason"] == verwerfen_grund("git reset --hard", str(repo), grammar)
    for command in ("git restore --staged f", "git switch other"):
        assert urteil(command)[0] == 0
    assert urteil("git reset --hard", clean, workdir="../../" + repo.name)[0] == 2
    assert urteil("git reset --hard", repo, workdir="../clean/" + clean.name)[0] == 0
    assert urteil("git reset --hard", clean, workdir=str(repo))[0] == 2
    cd = "Set-Location" if grammar == "powershell" else "cd"
    assert urteil(f'{cd} "{repo.as_posix()}"; git reset --hard', clean)[0] == 2
    assert (urteil("echo `git reset --hard`")[0] == 0) is (grammar == "powershell")
    wt = tmp_path / "wt"
    _verwerfen_git(repo, "worktree", "add", "-qb", "wt", str(wt))
    command = f'git worktree remove -f "{wt.as_posix()}"'
    assert urteil(command)[0] == 0
    (wt / "f").write_text("ungesichert\n", encoding="utf-8")
    assert urteil(command)[0] == 2
    assert (repo / "f").read_text(encoding="utf-8") == "zwei\n"
    assert _verwerfen_git(repo, "diff", "--cached", "--name-only").stdout.strip() == b"f"


@pytest.mark.parametrize("fehler", ["laden", "lauf"])
def test_verwerfen_ausfall_blockt(tmp_path, monkeypatch, capsys, fehler):
    import builtins
    import importlib.util
    import io
    from types import SimpleNamespace

    vorher = set(sys.modules)
    monkeypatch.setattr(sys, "path", list(sys.path))
    spec = importlib.util.spec_from_file_location("oc_verwerfen_test", ROOT / "scripts/hooks/opencode_gate_adapter.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    original = builtins.__import__

    def kaputt(*a, **kw):
        raise RuntimeError("synthetischer Ausfall")

    def laden(name, *a, **kw):
        if name == "checks.git_verwerfen":
            if fehler == "laden":
                raise ImportError("synthetischer Ausfall")
            return SimpleNamespace(verwerfen_grund=kaputt)
        return original(name, *a, **kw)

    monkeypatch.setattr(builtins, "__import__", laden)
    try:
        for command in ("git reset --hard", "git status", "git stash"):
            payload = {"tool": "shell", "args": {"command": command}, "cwd": str(tmp_path)}
            monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(payload).encode())))
            assert mod.main() == (0 if command == "git status" else 2)
            out = capsys.readouterr()
            if command == "git status":
                assert out.out == "" and out.err == ""
            else:
                assert json.loads(out.out)["decision"] == "block"
                if command == "git reset --hard":
                    assert "Verwerfen-Pruefung fehlgeschlagen" in out.err
                    assert "fail-closed" in out.err
    finally:
        for name in set(sys.modules) - vorher:
            if name == "checks" or name.startswith("checks."):
                sys.modules.pop(name, None)


@pytest.mark.parametrize(("selected", "available", "expected"), [
    ("pwsh.exe", ["pwsh.exe", "bash"], "powershell"),
    ("/missing/bash", ["pwsh"], "powershell"),
    (None, ["pwsh", "powershell"], "powershell"),
    (None, ["powershell"], "powershell"),
    ("bash", ["git", "git-bash", "pwsh"], "bash"),
    ("/missing/bash", ["git", "git-bash", "pwsh"], "bash"),
    (None, ["git", "git-bash"], "bash"),
    ("fish", ["fish", "pwsh"], "bash"),
    ("cmd.exe", ["cmd.exe", "pwsh"], "bash"),
    (None, ["cmd.exe"], "bash"),
])
def test_shell_wahl(tmp_path, monkeypatch, selected, available, expected):
    # Naechster Test: rot_und_gruen setzt SHELL, prueft aber nicht deren Auffindbarkeit.
    import importlib.util
    import os

    vorher = set(sys.modules)
    monkeypatch.setattr(sys, "path", list(sys.path))
    spec = importlib.util.spec_from_file_location("oc_shell_test", ROOT / "scripts/hooks/opencode_gate_adapter.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    git = str(tmp_path / "cmd" / "git.exe")
    bash = os.path.normpath(os.path.join(os.path.dirname(git), "..", "bin", "bash.exe"))
    files = {str(tmp_path / name) for name in available}
    if "git-bash" in available:
        files.add(bash)
    found = {name: str(tmp_path / name) for name in available}
    if "git" in available:
        found["git"] = git
    try:
        if selected is None:
            monkeypatch.delenv("SHELL", raising=False)
        else:
            monkeypatch.setenv("SHELL", selected)
        monkeypatch.setattr(mod.shutil, "which", lambda name: found.get(name))
        monkeypatch.setattr(mod.os.path, "isfile", lambda path: os.path.normpath(path) in files)
        monkeypatch.setattr(mod.sys, "platform", "win32")
        assert mod._shell_name() == expected
    finally:
        for name in set(sys.modules) - vorher:
            if name == "checks" or name.startswith("checks."):
                sys.modules.pop(name, None)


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
