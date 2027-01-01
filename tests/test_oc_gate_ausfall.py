"""W13-C3a: real adapter entry point, synthetic failures, never execute commands.

Verify RED: missing mainfolder silently allows echo without the required notice.
Nearest tests and traceability are recorded in the build report.
"""
import builtins
import importlib.util
import io
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from oc_v2_live_hilfen import clean_gate_copy

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def adapter(monkeypatch):
    before = set(sys.modules)
    monkeypatch.setattr(sys, "path", list(sys.path))
    spec = importlib.util.spec_from_file_location(
        "oc_ausfall_test", ROOT / "scripts/hooks/opencode_gate_adapter.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    yield module
    for name in set(sys.modules) - before:
        if name == "checks" or name.startswith("checks.") or name == "_v4a_patch":
            sys.modules.pop(name, None)


def aufruf(adapter, monkeypatch, capsys, tmp_path, tool="shell", args=None, raw=None):
    if raw is None:
        raw = json.dumps({"tool": tool, "args": args, "cwd": str(tmp_path)})
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw.encode())))
    code = adapter.main()
    captured = capsys.readouterr()
    obj = json.loads(captured.out) if captured.out else None
    return code, obj, captured.err


def kaputt(*args, **kwargs):
    raise RuntimeError("PRIVATE_COMMAND_PATH_CONTENT")


@pytest.mark.schwer(
    warum_nicht_leichter="One real adapter process with a broken core in a disposable copy proves the import boundary",
    zustaendig="Ticket #6066")
def test_ausfall_harmlos_laeuft_mit_meldung(adapter, monkeypatch, capsys, tmp_path):
    with monkeypatch.context() as mp:
        mp.setattr(adapter, "_mainfolder", None)
        code, obj, err = aufruf(adapter, mp, capsys, tmp_path,
                               args={"command": "echo PRIVATE_COMMAND_PATH_CONTENT"})
    assert code == 0 and err == ""
    assert obj is not None, "Ausgefallener Hauptordner-Kern laesst still durch"
    assert obj["decision"] == "allow"
    assert "Hauptordner" in obj["meldung"]
    # V7: wording is not the contract; check identity and absence of payload instead.
    assert "PRIVATE_COMMAND_PATH_CONTENT" not in obj["meldung"]
    cases = [(name, "shell", {"command": "echo PRIVATE_COMMAND_PATH_CONTENT"})
             for name in ("main", "stash", "name", "shell")]
    cases += [("main", tool, args) for tool, args in (
        ("edit", {"path": "fixture", "newString": "rm"}),
        ("write", {"path": "fixture", "content": "git stash"}),
        ("apply_patch", {"patchText": "*** Add File: fixture\n+rm"}),
        ("shell", {"command": "git checkout -b fixture"}),
        ("shell", {"command": "echo fixture", "workdir": "."}))]
    cases += [("verwerfen", "shell", {"command": "echo git checkoutish"}),
              ("parser", "apply_patch", {"patchText": "*** Add File: fixture\n+fixture"}),
              ("filter", "edit", {"path": "fixture"}),
              ("filter", "write", {"path": "fixture"})]
    (tmp_path / "fixture-file").touch()
    cases += [("", "shell", {"command": "echo fixture", "workdir": wd})
              for wd in ("missing-workdir", "fixture-file", "", None, 42)]
    cases += [("", tool, args) for tool, args in (
        ("edit", {}), ("write", {}), ("shell", {}), ("shell", []),
        ("apply_patch", {}), ("apply_patch", {"patchText": " "}))]
    for name, tool, args in cases:
        for laden in (True, False):
            with monkeypatch.context() as mp:
                setzen(adapter, mp, name, laden)
                code, obj, err = aufruf(adapter, mp, capsys, tmp_path, tool, args)
            assert code == 0 and err == "", (name, tool, args, obj)
            assert obj is not None, "Ausfall laesst still durch"
            assert obj["decision"] == "allow"
            text = obj["meldung"]
            pruefung = {"main": "Hauptordner", "stash": "Stash", "name": "Namens-Ende",
                        "shell": "Shell", "verwerfen": "Verwerfen-Pruefung",
                        "parser": "V4A-Patch-Parser", "filter": "Hauptordner"}.get(name)
            if pruefung is None:
                pruefung = "shell.workdir" if "workdir" in args else (
                    "V4A-Patch-Parser" if tool == "apply_patch" else "Eingabe")
            assert text and pruefung in text
            assert "PRIVATE_COMMAND_PATH_CONTENT" not in text and "fixture" not in text
            assert str(tmp_path) not in text
            if name == "main":
                assert "Hauptordner" in text
    with monkeypatch.context() as mp:
        setzen(adapter, mp, "main", True)
        setzen(adapter, mp, "stash", True)
        obj = aufruf(adapter, mp, capsys, tmp_path, args={"command": "echo fixture"})[1]
        assert "Hauptordner" in obj["meldung"] and "Stash" in obj["meldung"]
    # One real adapter process with a genuinely broken core in a disposable copy.
    root = kopie(tmp_path)
    (root / "scripts/hooks/checks/mainfolder.py").write_text(
        'raise RuntimeError("PRIVATE_COMMAND_PATH_CONTENT")\n', encoding="utf-8")
    result = subprocess.run([sys.executable, str(root / "scripts/hooks/opencode_gate_adapter.py")],
                            check=False, input=json.dumps({"tool": "shell", "args": {"command": "echo fixture"},
                                              "cwd": str(tmp_path)}),
                            capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert result.returncode == 0 and result.stderr == ""
    assert "Hauptordner" in json.loads(result.stdout)["meldung"]


@pytest.mark.schwer(
    warum_nicht_leichter="Real Node transport proves the malformed-output notice identifies its sender",
    zustaendig="Ticket #6066")
def test_meldung_nennt_den_waechter(adapter, monkeypatch, capsys, tmp_path):
    # Fehler: Meldung ohne Absender wird nicht als Waechter-Meldung erkannt.
    prefix = "KS-Waechter (OpenCode): "
    with monkeypatch.context() as mp:
        setzen(adapter, mp, "main", True)
        setzen(adapter, mp, "stash", True)
        code, obj, err = aufruf(adapter, mp, capsys, tmp_path,
                               args={"command": "echo fixture"})
        assert code == 0 and not err
        assert obj["meldung"].startswith(prefix)
        assert obj["meldung"].count(prefix) == 1
        assert "Hauptordner" in obj["meldung"] and "Stash" in obj["meldung"]
        code, obj, err = aufruf(adapter, mp, capsys, tmp_path,
                               args={"command": "rm fixture"})
        assert code == 2 and obj["decision"] == "block"
        assert err.startswith("SYS-NEUTRAL-01 KS-Gate (OpenCode): ")
        assert prefix not in obj["reason"]  # Mitgenommene Meldungen ohne zweiten Vorsatz.
    root = kopie(tmp_path)
    (root / "scripts/hooks/opencode_gate_adapter.py").write_text(
        'print("PRIVATE_INVALID_STDOUT")\n', encoding="utf-8")
    # V1: real wrapper boundary; same 30 s process hang guard as the delivery test.
    script = r"""
import assert from "node:assert/strict";
const plugin=(await import(process.argv[1])).default;
let gate, context;
await plugin.setup({location:{directory:process.argv[2]},
 tool:{hook:(name,fn)=>{gate=fn;}},
 session:{hook:(name,fn)=>{if(name==="context")context=fn;}}});
gate({tool:"shell",input:{command:"echo fixture"},sessionID:"one"});
const event={sessionID:"one",system:[]}; context(event);
assert.equal(event.system.length,1);
const text=event.system[0].text, prefix="KS-Waechter (OpenCode): ";
assert.ok(text.startsWith(prefix),text);
assert.equal(text.split(prefix).length-1,1);
assert.match(text,/Ausgabe unlesbar/);
assert.ok(!text.includes("PRIVATE_INVALID_STDOUT"));
"""
    result = subprocess.run(["node", "--input-type=module", "-e", script,
                             (root / ".opencode/plugins/ks_gate_hook/index.js").as_uri(), str(tmp_path)],
                            check=False, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            encoding="utf-8", timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr


def setzen(adapter, mp, name, laden):
    if name == "main":
        value = None if laden else SimpleNamespace(pruefe_edit=kaputt, pruefe_shell=kaputt)
        mp.setattr(adapter, "_mainfolder", value)
    elif name in ("stash", "name", "parser", "filter", "shell"):
        attr = {"stash": "_uses_git_stash", "name": "_beendet_nach_namen",
                "parser": "_split_patch_sections", "filter": "_gefaehrlich", "shell": "_check_bash"}[name]
        mp.setattr(adapter, attr, None if laden and name != "shell" else kaputt)
        if name == "filter":
            mp.setattr(adapter, "_mainfolder", None)
    elif name in ("verwerfen", "secret"):
        original = builtins.__import__
        module = "checks.git_verwerfen" if name == "verwerfen" else "checks.secret"

        def importer(requested, *args, **kwargs):
            if requested == module:
                if laden:
                    raise ImportError("PRIVATE_COMMAND_PATH_CONTENT")
                return SimpleNamespace(verwerfen_grund=kaputt, _is_secret=kaputt)
            return original(requested, *args, **kwargs)

        mp.setattr(builtins, "__import__", importer)


def kopie(tmp_path):
    return clean_gate_copy(tmp_path / "gate-copy")


@pytest.mark.schwer(
    warum_nicht_leichter="A real disposable dirty Git tree proves that healthy discard checks still deny after an outage",
    zustaendig="Ticket #6066")
def test_ausfall_gefaehrliches_bleibt_gesperrt(adapter, monkeypatch, capsys, tmp_path):
    cases = [("main", "shell", {"command": command}) for command in ("rm fixture", "git clean -fd")]
    cases += [(name, "apply_patch", {"patchText": "*** Delete File: fixture"}) for name in ("main", "parser")]
    cases += [("stash", "shell", {"command": "git stash list"}),
              ("verwerfen", "shell", {"command": "git checkout -b fixture"}),
              ("secret", "read", {"path": "fixture.txt"}),
              ("main", "shell", {"command": "git stash push"}),  # healthy scanner after notice
              ("main", "shell", {"command": "pkill fixture"}),
              ("stash", "shell", {"command": "pkill fixture"}),
              ("filter", "shell", {"command": "echo fixture"}),
              ("filter", "apply_patch", {"patchText": "*** Add File: fixture\n+fixture"}),
              ("filter", "write", {}), ("", "read", {}),
              ("", "apply_patch", {"other": "*** Delete File: fixture"}),
              ("", "shell", {"command": "pwd", "workdir": "01_Agent"})]
    (tmp_path / "fixture-file").touch()
    cases += [("", "shell", {"command": command, "workdir": wd})
              for command in ("rm fixture", "git reset --hard", "git stash push")
              for wd in ("missing-workdir", "fixture-file", "", None, 42)]
    for name, tool, args in cases:
        for laden in (True, False):
            with monkeypatch.context() as mp:
                setzen(adapter, mp, name, laden)
                code, obj, err = aufruf(adapter, mp, capsys, tmp_path, tool, args)
            assert code == 2 and obj["decision"] == "block", (name, tool, args, obj)
            assert err and "PRIVATE_COMMAND_PATH_CONTENT" not in json.dumps(obj)
    with monkeypatch.context() as mp:
        setzen(adapter, mp, "shell", False)
        for command in ("rm fixture", "git stash list", "git reset --hard"):
            assert aufruf(adapter, mp, capsys, tmp_path, args={"command": command})[0] == 2
    # Healthy discard check must still deny after both mainfolder and Stash notices.
    repo = tmp_path / "dirty-repo"
    repo.mkdir()
    tracked = repo / "fixture"
    tracked.write_text("one\n", encoding="utf-8")
    for args in (("init", "-q"), ("add", "fixture"),
                 ("-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid",
                  "commit", "-qm", "fixture")):
        subprocess.run(["git", *args], cwd=repo, check=True, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=30)
    tracked.write_text("two\n", encoding="utf-8")
    with monkeypatch.context() as mp:
        setzen(adapter, mp, "main", True)
        setzen(adapter, mp, "stash", True)
        code, obj, _ = aufruf(adapter, mp, capsys, repo, args={"command": "git reset --hard"})
    assert code == 2 and obj["decision"] == "block"
    assert "fehlgeschlagen" not in obj["reason"], obj  # positive healthy verdict, not failure filter
    assert tracked.read_text(encoding="utf-8") == "two\n"


def test_unlesbare_eingabe_trennt_json_zeichen(adapter, monkeypatch, capsys, tmp_path):
    # Malformed JSON and the parser outage must not glue escape letters to rm.
    for escape in (r"\n", r"\r", r"\t", r"\b", r"\f"):
        raw = '{"tool":"shell","args":{"command":"echo' + escape + 'rm PRIVATE_COMMAND_PATH_CONTENT"}'
        code, obj, _ = aufruf(adapter, monkeypatch, capsys, tmp_path, raw=raw)
        assert code == 2 and obj["decision"] == "block", (escape, obj)
        assert "PRIVATE_COMMAND_PATH_CONTENT" not in obj["reason"]
        with monkeypatch.context() as mp:
            mp.setattr(adapter, "_split_patch_sections", None)
            code, obj, _ = aufruf(adapter, mp, capsys, tmp_path, "apply_patch",
                                  {"patchText": "*** Begin Patch" + json.loads('"' + escape + '"')
                                   + "rm PRIVATE_COMMAND_PATH_CONTENT\n*** End Patch"})
        assert code == 2 and obj["decision"] == "block", (escape, obj)
        assert "PRIVATE_COMMAND_PATH_CONTENT" not in obj["reason"]


def test_kernfehler_im_echten_hauptordner_kern(adapter, monkeypatch, capsys, tmp_path):
    # Catches real pruefe_edit swallowing is_main_target errors, not a stubbed verdict.
    original = adapter._mainfolder.is_main_target
    cases = [
        ("edit", {"path": "PRIVATE_COMMAND_PATH_CONTENT"}, 1, False),
        ("write", {"path": "PRIVATE_COMMAND_PATH_CONTENT"}, 1, False),
        ("apply_patch", {"patchText": "*** Add File: PRIVATE_COMMAND_PATH_CONTENT\n+fixture"}, 1, False),
        ("apply_patch", {"patchText": "*** Delete File: PRIVATE_COMMAND_PATH_CONTENT"}, 1, True),
    ]
    for nth in (1, 2):
        for command, blocked in (("echo fixture", False), ("rm fixture", True),
                                 ("git reset --hard", True)):
            cases.append(("shell", {"command": command, "workdir": str(tmp_path)}, nth, blocked))
    for tool, args, nth, blocked in cases:
        calls = 0

        def ziel(path, base=None, nth=nth):
            nonlocal calls
            calls += 1
            if calls == nth:
                return kaputt()
            return original(path, base)

        with monkeypatch.context() as mp:
            mp.setattr(adapter._mainfolder, "is_main_target", ziel)
            code, obj, err = aufruf(adapter, mp, capsys, tmp_path, tool, args)
        assert calls >= nth
        assert code == (2 if blocked else 0), (tool, args, nth, obj)
        assert obj["decision"] == ("block" if blocked else "allow")
        assert bool(err) == blocked
        assert "PRIVATE_COMMAND_PATH_CONTENT" not in json.dumps(obj) + err
        assert str(tmp_path) not in json.dumps(obj) + err

    # A healthy hit in another patch section wins, regardless of section order.
    for paths in (("PRIVATE_COMMAND_PATH_CONTENT", "Bau_System/fixture"),
                  ("Bau_System/fixture", "PRIVATE_COMMAND_PATH_CONTENT")):
        seen = []

        def ziel(path, base=None, seen=seen):
            seen.append(path)
            if path == "PRIVATE_COMMAND_PATH_CONTENT":
                return kaputt()
            return original(path, base)

        patch = "\n".join("*** Add File: " + path + "\n+fixture" for path in paths)
        with monkeypatch.context() as mp:
            mp.setattr(adapter._mainfolder, "is_main_target", ziel)
            code, obj, _ = aufruf(adapter, mp, capsys, tmp_path, "apply_patch", {"patchText": patch})
        assert code == 2 and obj["decision"] == "block"
        assert adapter._mainfolder.HAUPTORDNER_GRUND in obj["reason"]
        assert "PRIVATE_COMMAND_PATH_CONTENT" not in obj["reason"]
        assert seen == list(paths)


def test_patch_treffer_nennt_auch_den_ausfall(adapter, monkeypatch, capsys, tmp_path):
    # Fehler: gesunder Treffer sperrt, verschweigt aber den Ausfall einer anderen Sektion.
    original = adapter._mainfolder.is_main_target

    def ziel(path, base=None):
        if path == "PRIVATE_COMMAND_PATH_CONTENT":
            return kaputt()
        return original(path, base)

    monkeypatch.setattr(adapter._mainfolder, "is_main_target", ziel)
    for tool in ("patch", "apply_patch"):
        for kind in ("Add File", "Delete File"):
            for ausfall_zuerst in (True, False):
                sections = ["*** " + kind + ": PRIVATE_COMMAND_PATH_CONTENT",
                            "*** Add File: Bau_System/fixture\n+fixture"]
                if not ausfall_zuerst:
                    sections.reverse()
                code, obj, err = aufruf(adapter, monkeypatch, capsys, tmp_path,
                                       tool, {"patchText": "\n".join(sections)})
                assert code == 2 and obj["decision"] == "block"
                reason = obj["reason"]
                assert adapter._mainfolder.HAUPTORDNER_GRUND in reason
                assert "Hauptordner" in reason and "Waechter reparieren" in reason
                assert "ausgefallen" in reason or "fehlgeschlagen" in reason
                assert "PRIVATE_COMMAND_PATH_CONTENT" not in reason + err
                assert str(tmp_path) not in reason + err
                assert reason in err


def test_jeder_sperrgrund_des_kerns_sperrt(adapter, monkeypatch, capsys, tmp_path):
    # Fehler: neue/unbekannte Sperr-Gruende werden als Ausfall erlaubt.
    # V4: Kern-Urteil an der Adapter-Grenze setzen, nicht den Adapter-Schutz ersetzen.
    kern = adapter._mainfolder
    cases = [("edit", {"path": "fixture"}), ("write", {"path": "fixture"})]
    cases += [(tool, {"patchText": "*** Add File: fixture\n+fixture"})
              for tool in ("patch", "apply_patch")]
    cases += [("shell", {"command": "echo fixture", "workdir": str(tmp_path)})]
    ersatz = "Hauptordner-Kern sperrt ohne Grund-Angabe -> blockiert."
    for grund in (kern.HAUPTORDNER_GRUND, kern.NUR_LESEN_GRUND,
                  "Neue unbekannte Sperre", "Sperre: Hauptordner-Pruefung fuer fixture",
                  None, ""):
        erwartet = grund or ersatz
        with monkeypatch.context() as mp:
            mp.setattr(kern, "pruefe_edit",
                       lambda path, base=None, grund=grund: kern.PruefUrteil(True, grund))
            for tool, args in cases:
                code, obj, err = aufruf(adapter, mp, capsys, tmp_path, tool, args)
                assert code == 2, (grund, tool, obj)
                assert obj["decision"] == "block"
                assert erwartet in obj["reason"] and erwartet in err
                assert "Waechter reparieren" not in obj["reason"]


def test_maskierter_backslash_verdeckt_kein_loeschwort(adapter, monkeypatch, capsys, tmp_path):
    # Verify RED: the old regex consumes the second slash plus r, hiding rm.
    for word in ("rm", "rmdir", "rd", "ri"):
        raw = json.dumps({"tool": "shell", "args": {"cmd": "\\" + word + " fixture"}})
        code, obj, _ = aufruf(adapter, monkeypatch, capsys, tmp_path, raw=raw)
        assert code == 2 and obj["decision"] == "block", (word, obj)
        with monkeypatch.context() as mp:
            mp.setattr(adapter, "_split_patch_sections", None)
            code, obj, _ = aufruf(adapter, mp, capsys, tmp_path, "apply_patch",
                                  {"patchText": "\\" + word + " fixture"})
        assert code == 2 and obj["decision"] == "block", (word, obj)
    for escape in (r"\\", r"\n", r"\r", r"\t", r"\b", r"\f", r'\"', r"\/", r"\u0020"):
        raw = '{"tool":"shell","args":{"cmd":"echo' + escape + 'rm fixture"}}'
        assert aufruf(adapter, monkeypatch, capsys, tmp_path, raw=raw)[0] == 2, escape
    raw = r'{"tool":"shell","args":{"cmd":"\u0072\u006d fixture"}}'
    assert aufruf(adapter, monkeypatch, capsys, tmp_path, raw=raw)[0] == 2
    # Known write is not read merely because its content contains that word.
    code, obj, err = aufruf(adapter, monkeypatch, capsys, tmp_path, "write", {"content": "read fixture"})
    assert code == 0 and obj["decision"] == "allow" and not err
    assert aufruf(adapter, monkeypatch, capsys, tmp_path, "read", {})[0] == 2


def test_wortfilter(adapter, monkeypatch, capsys, tmp_path):
    from checks.ausfall_filter import gefaehrlich
    for word in ("rm", "unlink", "shred", "del", "erase", "rd", "rmdir", "remove-item", "ri"):
        assert gefaehrlich("(" + word.upper() + ");fixture", ("loeschen",)) == "loeschen"
        for wrong in ("--" + word, word + "-suffix", "prefix-" + word, word + "x", "_" + word):
            assert gefaehrlich(wrong) is None
    for verb in ("reset", "clean", "checkout", "switch", "restore", "worktree"):
        assert gefaehrlich("GIT -C fixture " + verb.upper(), ("verwerfen",)) == "verwerfen"
    for text, kinds, expected in (
        ("git clean", ("loeschen",), "loeschen"),
        ("*** Delete File: fixture", ("loeschen",), "loeschen"),
        ("GIT -C fixture STASH", ("stash",), "stash"),
        ("git clean", ("verwerfen", "loeschen"), "verwerfen"),
        ("rm", (), None), ("stash", ("stash",), None), ("reset", ("verwerfen",), None),
        ("git stash", ("loeschen", "verwerfen"), None), ("git --stash", ("stash",), None),
        ("digit reset", ("verwerfen",), None), ("git-clean", ("loeschen",), None)):
        assert gefaehrlich(text, kinds) == expected
    # Entry point filters malformed/non-object JSON and schema drift, not just commands.
    for raw, blocked in (("not-json", False), ("", False), ("[]", False),
                         ('["rm"]', True), ('{"tool":"read"', True),
                         ('{"tool":"rea', True),
                         ('{"tool":"shell","args":null,"other":"git stash"}', True)):
        code, obj, _ = aufruf(adapter, monkeypatch, capsys, tmp_path, raw=raw)
        assert code == (2 if blocked else 0), (raw, obj)
        assert obj["decision"] == ("block" if blocked else "allow")
    # A failing stdin read is a real outage too, with no exception message leak.
    with monkeypatch.context() as mp:
        mp.setattr(sys, "stdin", SimpleNamespace(buffer=SimpleNamespace(read=kaputt)))
        assert adapter.main() == 0
        captured = capsys.readouterr()
        notice = json.loads(captured.out)["meldung"]
        assert notice and "Eingabe" in notice
        assert "PRIVATE_COMMAND_PATH_CONTENT" not in notice and not captured.err
    # No failure: even a broken word filter must never become a new general denial.
    with monkeypatch.context() as mp:
        mp.setattr(adapter, "_gefaehrlich", kaputt)
        for tool, args in (("shell", {"command": "echo rm"}), ("unknown", []),
                           ("task", {"prompt": "git stash rm"})):
            assert aufruf(adapter, mp, capsys, tmp_path, tool, args) == (0, None, "")
    # Whole-tool permissions belong to tests/test_sperren_abgleich.py, not this filter test.


@pytest.mark.schwer(
    warum_nicht_leichter="Real Node plugin and Python processes prove session delivery, not a local imitation",
    zustaendig="Ticket #6066")
def test_meldung_kommt_einmal_in_die_richtige_sitzung(tmp_path):
    # V1: real Node/Python transport. Neighbor's 30 s hang guard, not a model limit.
    root = kopie(tmp_path)
    (root / "scripts/hooks/checks/mainfolder.py").write_text('raise RuntimeError("synthetic")\n', encoding="utf-8")
    script = r"""
import assert from "node:assert/strict";
import {writeFileSync} from "node:fs";
const plugin=(await import(process.argv[1])).default;
let gate, context;
await plugin.setup({location:{directory:process.argv[2]},
 tool:{hook:(name,fn)=>{assert.equal(name,"execute.before");gate=fn;}},
 // Intentionally throws for experimental.idle: this test covers hosts without that hook.
 session:{hook:(name,fn)=>{assert.equal(name,"context");context=fn;}}});
const call=id=>gate({tool:"shell",input:{command:"echo fixture"},sessionID:id});
await call("one"); await call("one"); await call("two");
const other={sessionID:"other",system:[]}; await context(other); assert.deepEqual(other.system,[]);
await context({sessionID:"one"});
const one={sessionID:"one",system:[]}; await context(one);
assert.equal(one.system.length,1); assert.equal(one.system[0].type,"text");
assert.match(one.system[0].text,/Hauptordner/);
assert.ok(!one.system[0].text.includes("fixture"));
const again={sessionID:"one",system:[]}; await context(again); assert.deepEqual(again.system,[]);
const two={sessionID:"two",system:[]}; await context(two); assert.deepEqual(two.system,one.system);
assert.throws(()=>gate({tool:"shell",input:{command:"rm fixture"},sessionID:"one"}),/KS_GATE_DENY/);
await call(undefined); await context(again); assert.deepEqual(again.system,[]);
writeFileSync(process.argv[3], 'print("PRIVATE_INVALID_STDOUT")\n');
await call("invalid");
const invalid={sessionID:"invalid",system:[]}; await context(invalid);
assert.equal(invalid.system.length,1); assert.match(invalid.system[0].text,/Ausgabe unlesbar/);
assert.ok(!invalid.system[0].text.includes("PRIVATE_INVALID_STDOUT"));
await context({sessionID:"invalid",system:[]});
await plugin.setup({location:{directory:process.argv[2]},tool:{hook:()=>{}}});
console.log("session-isolation, deduplication, drain, malformed-output, loader: OK");
"""
    result = subprocess.run(["node", "--input-type=module", "-e", script,
                             (root / ".opencode/plugins/ks_gate_hook/index.js").as_uri(), str(tmp_path),
                             str(root / "scripts/hooks/opencode_gate_adapter.py")],
                            check=False, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            encoding="utf-8", timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "loader: OK" in result.stdout


@pytest.mark.schwer(
    warum_nicht_leichter="Real Node hook and Python adapter prove denial survives every session hook registration failure",
    zustaendig="Ticket #6066")
def test_waechter_steht_auch_ohne_anzeige(tmp_path):
    # Fehler vor Verify RED: context-Anmeldung wirft, bevor execute.before steht.
    # V1: echte Transportgrenze; bestehender 30-s-Haengerdeckel des Nachbartests.
    # V7: rm ist nur im Kern-Ausfall pauschal gesperrt; Verwerfen braucht echte Aenderungen.
    root = kopie(tmp_path)
    (root / "scripts/hooks/checks/mainfolder.py").write_text(
        'raise RuntimeError("synthetic")\n', encoding="utf-8")
    tracked = tmp_path / "fixture"
    tracked.write_text("one\n", encoding="utf-8")
    for args in (("init", "-q"), ("add", "fixture"),
                 ("-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid",
                  "commit", "-qm", "fixture")):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=30)
    tracked.write_text("two\n", encoding="utf-8")
    script = r'''
import assert from "node:assert/strict";
const plugin=(await import(process.argv[1])).default;
const order=[]; let gate;
await plugin.setup({location:{directory:process.argv[2]},
  tool:{hook:(name,fn)=>{order.push(name);gate=fn;}},
  session:{hook:(name)=>{order.push(name);throw Error("unsupported");}}});
assert.deepEqual(order,["execute.before","experimental.idle","context"]);
assert.equal(typeof gate,"function");
for(const event of [
  {tool:"read",input:{path:".env"}},
  {tool:"shell",input:{command:"rm fixture"}},
  {tool:"shell",input:{command:"git reset --hard"}},
]) assert.throws(()=>gate({...event,sessionID:"one"}),/KS_GATE_DENY/);
console.log("guard without display: OK");
'''
    result = subprocess.run(["node", "--input-type=module", "-e", script,
                             (root / ".opencode/plugins/ks_gate_hook/index.js").as_uri(), str(tmp_path)],
                            check=False, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            encoding="utf-8", timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "guard without display: OK" in result.stdout
    assert "KS-Waechter (OpenCode): context-Anmeldung fehlgeschlagen; Waechter steht ohne Anzeige." in result.stderr.splitlines()


@pytest.mark.schwer(
    warum_nicht_leichter="Real Node plugin and Python adapter prove stderr delivery at the host boundary",
    zustaendig="Ticket #6066")
@pytest.mark.parametrize("anzeige", ["fehlt", "context-fehler", "ohne-session-id", "steht"])
def test_meldung_ohne_anzeige_geht_auf_fehlerausgabe(tmp_path, anzeige):
    # Fehler: erlaubter ungepruefter Aufruf verliert seine Meldung ohne Anzeige.
    # Nachbar test_waechter_steht_auch_ohne_anzeige prueft nur gesperrte Aufrufe.
    # V1: echte Node/Python-Grenze; 30-s-Haengerdeckel unveraendert vom Nachbarn.
    root = kopie(tmp_path)
    (root / "scripts/hooks/checks/mainfolder.py").write_text(
        'raise RuntimeError("synthetic")\n', encoding="utf-8")
    script = r'''
import assert from "node:assert/strict";
const plugin=(await import(process.argv[1])).default;
const mode=process.argv[3];
let gate, context;
const ctx={location:{directory:process.argv[2]},
  tool:{hook:(name,fn)=>{assert.equal(name,"execute.before");gate=fn;}}};
if(mode!=="fehlt") ctx.session={hook:(name,fn)=>{
  if(name==="context") {
    if(mode==="context-fehler") throw Error("unsupported");
    context=fn;
  }
}};
await plugin.setup(ctx);
assert.equal(typeof gate,"function");
assert.doesNotThrow(()=>gate({tool:"shell",input:{command:"echo fixture"},
  sessionID:mode==="ohne-session-id"?undefined:"one"}));
if(mode==="steht") {
  const event={sessionID:"one",system:[]};
  await context(event);
  assert.equal(event.system.length,1);
  assert.match(event.system[0].text,/Hauptordner/);
}
console.log("allowed: OK");
'''
    result = subprocess.run(["node", "--input-type=module", "-e", script,
                             (root / ".opencode/plugins/ks_gate_hook/index.js").as_uri(),
                             str(tmp_path), anzeige],
                            check=False, stdin=subprocess.DEVNULL, capture_output=True,
                            text=True, encoding="utf-8", timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "allowed: OK" in result.stdout
    if anzeige == "steht":
        assert result.stderr == ""
    else:
        notices = [line for line in result.stderr.splitlines() if "Hauptordner" in line]
        assert len(notices) == 1, result.stderr
        assert "ungeprueft" in notices[0]
        assert "fixture" not in notices[0]


def test_rollen_ohne_schreibrecht_starten_keinen_helfer(tmp_path):
    # Fehler: task erbt die Leserechte nicht; der Bauer darf keinen Code weiterreichen.
    from test_generate_recon_adapter import lauf, welt
    config = json.loads((ROOT / "opencode.json").read_text(encoding="utf-8"))
    assert config["agent"]["plan"]["permission"]["task"] == "deny"
    paths = [*(ROOT / ".opencode/agent").glob("*.md"),
             ROOT / "scripts/bench/pruefreihe2/ks-pruefgut-schreiber.md"]
    for path in paths:
        if path.name == "ks-ticket.md":
            continue
        if path.name == "ks-pruefer.md":
            # R1 freezes role bytes; OpenCode merges this deny with the unchanged role.
            config = json.loads((ROOT / "opencode.json").read_text(encoding="utf-8"))
            assert config["agent"]["ks-pruefer"]["permission"]["task"] == "deny"
            continue
        header = path.read_text(encoding="utf-8").split("---", 2)[1]
        permission = header.split("permission:\n", 1)[1] if "permission:\n" in header else ""
        rights = []
        for line in permission.splitlines():
            if line and not line.startswith("  "):
                break
            rights.append(line)
        assert "  task: deny" in rights, path.name
    quelle, ziel = welt(tmp_path)
    path = quelle / "ks-recon-existenz.md"
    original = path.read_text(encoding="utf-8")
    path.write_text(original.replace("  task: deny\n", ""), encoding="utf-8")
    assert lauf(quelle, ziel, "--write") == 0
    assert path.read_text(encoding="utf-8") == original
    assert lauf(quelle, ziel, "--check") == 0


def test_bedienfehler_ist_kein_waechter_ausfall(adapter, monkeypatch, capsys, tmp_path):
    # Fehler: gesunder Waechter fordert bei falschen Angaben seine Reparatur.
    (tmp_path / "file").touch()
    cases = [("shell", {"command": "echo fixture", "workdir": wd}, "shell.workdir")
             for wd in ("", None, 42, "missing", "file")]
    cases += [("shell", {"command": ""}, "command"), ("shell", {}, "command"),
              ("edit", {}, "Dateiziel"), ("write", {}, "Dateiziel"),
              ("apply_patch", {"patchText": " "}, "patchText")]
    for tool, args, angabe in cases:
        code, obj, err = aufruf(adapter, monkeypatch, capsys, tmp_path, tool, args)
        assert code == 0 and not err
        assert angabe in obj["meldung"]
        assert "Angabe" in obj["meldung"] and "reparieren" not in obj["meldung"]
        assert "ausgefallen" not in obj["meldung"]
    for wd, blocked in (("relative", False), ("Bau_System/fixture", True)):
        raw = json.dumps({"tool": "shell", "args": {"command": "echo fixture", "workdir": wd}})
        code, obj, _ = aufruf(adapter, monkeypatch, capsys, tmp_path, raw=raw)
        assert code == (2 if blocked else 0), obj
        text = obj["reason" if blocked else "meldung"]
        assert "reparieren" not in text
        if blocked:
            assert adapter._mainfolder.HAUPTORDNER_GRUND in text
        else:
            assert "shell.workdir" in text and "Angabe" in text
    for command in ("rm fixture", "git reset --hard", "find . -delete"):
        code, obj, _ = aufruf(adapter, monkeypatch, capsys, tmp_path,
                             args={"command": command, "workdir": ""})
        assert code == 2, obj
        assert "Angabe" in obj["reason"] and "reparieren" not in obj["reason"]
    for tool, args, angabe in (("write", {"content": "rm fixture"}, "Dateiziel"),
                               ("shell", {"cmd": "git stash"}, "command"),
                               ("apply_patch", {"patchText": "", "other": "rm fixture"}, "patchText")):
        code, obj, _ = aufruf(adapter, monkeypatch, capsys, tmp_path, tool, args)
        assert code == 2, obj
        assert angabe in obj["reason"] and "reparieren" not in obj["reason"]
    # Genuine outage still needs repair, unlike a bad argument.
    monkeypatch.setattr(adapter, "_mainfolder", None)
    code, obj, _ = aufruf(adapter, monkeypatch, capsys, tmp_path, args={"command": "echo fixture"})
    assert code == 0 and "Waechter reparieren" in obj["meldung"]
    assert aufruf(adapter, monkeypatch, capsys, tmp_path,
                  args={"command": "find . -delete"})[0] == 2


def test_patch_ohne_sektion_ist_nicht_still(adapter, monkeypatch, capsys, tmp_path):
    # Fehler: nicht leerer Text ohne Dateisektion laeuft bei gesundem Parser still durch.
    for tool in ("apply_patch", "patch"):
        for patch, blocked in (("PRIVATE_COMMAND_PATH_CONTENT", False),
                               ("*** Begin Patch\n*** End Patch", False),
                               ("rm PRIVATE_COMMAND_PATH_CONTENT", True)):
            code, obj, err = aufruf(adapter, monkeypatch, capsys, tmp_path,
                                   tool, {"patchText": patch})
            assert code == (2 if blocked else 0), obj
            assert obj is not None, "Patch ohne Dateisektion laeuft still durch"
            assert obj["decision"] == ("block" if blocked else "allow")
            text = obj["reason" if blocked else "meldung"]
            assert "patchText" in text and "Angabe" in text
            assert "reparieren" not in text
            assert "PRIVATE_COMMAND_PATH_CONTENT" not in text + err
            assert bool(err) == blocked


def test_patch_name_und_move_ziel_bei_ausfall(adapter, monkeypatch, capsys, tmp_path):
    # Fehler: patch oder ein Move-Ziel umgeht den Hauptordner- oder Ausfall-Weg.
    original = adapter._mainfolder.is_main_target
    for tool in ("patch", "apply_patch"):
        for name in ("main", "parser"):
            for laden in (True, False):
                for patch, blocked in (("*** Add File: fixture\n+fixture", False),
                                       ("*** Delete File: fixture", True)):
                    with monkeypatch.context() as mp:
                        setzen(adapter, mp, name, laden)
                        code, obj, err = aufruf(adapter, mp, capsys, tmp_path,
                                               tool, {"patchText": patch})
                    assert code == (2 if blocked else 0), (tool, name, laden, obj)
                    assert obj["decision"] == ("block" if blocked else "allow")
                    assert bool(err) == blocked
                    text = obj["reason" if blocked else "meldung"]
                    assert ("Hauptordner" if name == "main" else "V4A-Patch-Parser") in text
                    assert "PRIVATE_COMMAND_PATH_CONTENT" not in text + err
        for nur_move in (False, True):
            patch = "*** Update File: fixture\n*** Move to: Bau_System/fixture\n"
            with monkeypatch.context() as mp:
                mp.setattr(adapter._mainfolder, "is_main_target",
                           lambda path, base=None: kaputt() if path == "fixture" else original(path, base))
                if nur_move:
                    # Die Parser-Naht isoliert ein reines Move-Ergebnis; der echte Kern prueft das Ziel.
                    mp.setattr(adapter, "_split_patch_sections", lambda text: [])
                code, obj, err = aufruf(adapter, mp, capsys, tmp_path,
                                       tool, {"patchText": patch})
            assert code == 2 and obj["decision"] == "block", (tool, nur_move, obj)
            assert adapter._mainfolder.HAUPTORDNER_GRUND in obj["reason"]
            assert "V4A-Patch-Parser" not in obj["reason"]
            assert "PRIVATE_COMMAND_PATH_CONTENT" not in obj["reason"] + err


def test_patch_loeschung_aus_sektionen(adapter, monkeypatch, capsys, tmp_path):
    # Fehler: Text einer Add-Sektion wird fuer eine Loesch-Sektion gehalten.
    monkeypatch.setattr(adapter, "_mainfolder", None)
    for patch, blocked in (("*** Add File: fixture\n+*** Delete File: example", False),
                           ("***  Delete File: fixture", True),
                           ("***\tDelete File: fixture", True)):
        code, obj, _ = aufruf(adapter, monkeypatch, capsys, tmp_path,
                             "apply_patch", {"patchText": patch})
        assert code == (2 if blocked else 0), obj
    # Ohne Sektionen gilt Rohtext, einschliesslich variablem Leerraum.
    for parser in (lambda text: [], None):
        monkeypatch.setattr(adapter, "_split_patch_sections", parser)
        for whitespace in (" ", "  ", "\t"):
            assert aufruf(adapter, monkeypatch, capsys, tmp_path, "apply_patch",
                          {"patchText": "***" + whitespace + "Delete File: fixture"})[0] == 2


@pytest.mark.schwer(
    warum_nicht_leichter="Real Node hook and Python adapter prove turn-end retention and denial delivery",
    zustaendig="Ticket #6066")
def test_meldung_bleibt_bis_zugende(tmp_path):
    # Fehler: erster Kontext leert Meldungen vor der abschliessenden Antwort.
    root = kopie(tmp_path)
    (root / "scripts/hooks/checks/mainfolder.py").write_text('raise RuntimeError("synthetic")\n', encoding="utf-8")
    script = r'''
import assert from "node:assert/strict";
const plugin=(await import(process.argv[1])).default;
// There is no separate missing-idle API: unsupported hook names throw.
// Keep that fallback covered once, rather than duplicating the same stub path.
for (const mode of ["idle", "throws"]) {
  const hooks={}; let gate;
  await plugin.setup({location:{directory:process.argv[2]},
    tool:{hook:(name,fn)=>{gate=fn;}},
    session:{hook:(name,fn)=>{
      if(name==="experimental.idle" && mode!=="idle") throw Error("unsupported");
      hooks[name]=fn;
    }}});
  const call=(id,command="echo fixture")=>gate({tool:"shell",input:{command},sessionID:id});
  const context=async id=>{const e={sessionID:id,system:[]};await hooks.context(e);return e.system;};
  await call("one"); await call("two");
  assert.deepEqual(await context("other"),[]);
  const first=await context("one"); assert.equal(first.length,1);
  assert.match(first[0].text,/Hauptordner/);
  assert.deepEqual(await context("one"),mode==="idle"?first:[]);
  if(mode==="idle") {
    await hooks["experimental.idle"]({sessionID:"one"});
    assert.deepEqual(await context("one"),[]);
    // Never delivered notices survive idle; sessions remain isolated.
    await hooks["experimental.idle"]({sessionID:"two"});
    assert.deepEqual(await context("two"),first);
    await hooks["experimental.idle"]({sessionID:"two"});
    assert.deepEqual(await context("two"),[]);
  }
  assert.throws(()=>call("one","git stash push"),error=>{
    assert.match(error.message,/KS_GATE_DENY/);
    assert.match(error.message,/Stash/);
    assert.match(error.message,/Hauptordner.*Waechter reparieren/);
    return true;
  });
}
console.log("retention, idle, undelivered, fallback, denial: OK");
'''
    result = subprocess.run(["node", "--input-type=module", "-e", script,
                             (root / ".opencode/plugins/ks_gate_hook/index.js").as_uri(), str(tmp_path)],
                            check=False, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            encoding="utf-8", timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "denial: OK" in result.stdout


@pytest.mark.schwer(
    warum_nicht_leichter="Real Node plugin and Python adapter prove retention while a background helper runs",
    zustaendig="Ticket #6066")
def test_meldung_bleibt_bei_hintergrund_helfer(tmp_path):
    # Fehler: idle beim Warten auf einen Hintergrund-Helfer verbraucht die Meldung.
    # V1: real Node/Python transport, with the existing 30 s hang guard.
    root = kopie(tmp_path)
    (root / "scripts/hooks/checks/mainfolder.py").write_text('raise RuntimeError("synthetic")\n', encoding="utf-8")
    script = r'''
import assert from "node:assert/strict";
const plugin=(await import(process.argv[1])).default;
const hooks={}; let gate;
await plugin.setup({location:{directory:process.argv[2]},
  tool:{hook:(name,fn)=>{gate=fn;}},
  session:{hook:(name,fn)=>{hooks[name]=fn;}}});
const context=async()=>{const e={sessionID:"one",system:[]};await hooks.context(e);return e.system;};
await gate({tool:"shell",input:{command:"echo fixture"},sessionID:"one"});
const first=await context(); assert.equal(first.length,1);
await hooks["experimental.idle"]({sessionID:"one",background:[{id:"helper"}]});
assert.deepEqual(await context(),first,"background idle must preserve the delivered notice");
await hooks["experimental.idle"]({sessionID:"one",background:[]});
assert.deepEqual(await context(),[],"real turn end must clear the delivered notice");
console.log("background retention and final drain: OK");
'''
    result = subprocess.run(["node", "--input-type=module", "-e", script,
                             (root / ".opencode/plugins/ks_gate_hook/index.js").as_uri(), str(tmp_path)],
                            check=False, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            encoding="utf-8", timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "background retention and final drain: OK" in result.stdout
