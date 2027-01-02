"""Direkte Beende-Formen nur als Text an echten Gate-Einstiegen testen.

V5: kein xdist; lokale Texttests und ein echter Hüllen-Prozesstest.
"""
import builtins
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die echte sh-Hülle ist die Prozessgrenze des Claude-Hakens; "
                        "nur dort zeigt sich, ob sie die Sperre durchreicht.",
    zustaendig="ticket-5934",
)

ROOT = Path(__file__).resolve().parents[1]
MELDUNG = ("Beenden nach Programmnamen ist gesperrt, weil es alle gleichnamigen Programme "
           "des Rechners trifft, auch fremde Laeufe; eigenen Lauf nur ueber seine Nummer "
           "beenden (taskkill /PID <nr> /T /F, Stop-Process -Id <nr>, kill <nr>).")
SATZ = ("Beende eigene Hintergrund-Laeufe nur ueber ihre eigene Nummer, nie nach Programmnamen "
        "(nicht taskkill /IM, Stop-Process -Name, pkill, killall): das trifft alle gleichnamigen "
        "Programme des Rechners, auch fremde Laeufe.")


@pytest.fixture(autouse=True)
def keine_ausfuehrung(monkeypatch):
    def verboten(*args, **kwargs):
        raise AssertionError("Beende-Befehle sind ausschliesslich Prueftext")

    monkeypatch.setattr(os, "system", verboten)
    monkeypatch.setattr(os, "kill", verboten)


@pytest.fixture
def module_laden(monkeypatch):
    vorher = set(sys.modules)
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    monkeypatch.syspath_prepend(str(ROOT / "scripts" / "hooks"))
    # Auch Adapter-Imports, die sys.path direkt erweitern, vollstaendig rueckbauen.
    monkeypatch.setattr(sys, "path", list(sys.path))

    def laden(name):
        spec = importlib.util.spec_from_file_location("prozess_test_" + name,
                                                     ROOT / "scripts" / "hooks" / (name + ".py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod

    yield laden
    for name in set(sys.modules) - vorher:
        sys.modules.pop(name, None)


@pytest.fixture(params=["pi-bash", "pi-powershell", "opencode",
                        "claude-bash", "claude-powershell", "codex"])
def urteil(request, module_laden, monkeypatch, tmp_path, capsys):
    def verboten(*args, **kwargs):
        raise AssertionError("Beende-Befehle sind ausschliesslich Prueftext")

    monkeypatch.setattr(subprocess, "Popen", verboten)
    if request.param.startswith("pi-"):
        mod = module_laden("pi_gate_adapter")
        tool = request.param.split("-", 1)[1]
        return lambda command: mod.pruefe(tool, {"command": command}, str(tmp_path))
    adapter = ("stash_block" if request.param.startswith("claude-") else
               "codex_gate_adapter" if request.param == "codex" else "opencode_gate_adapter")
    mod = module_laden(adapter)
    if request.param == "codex":
        monkeypatch.setattr(mod, "_orte_hinweis", lambda *a, **kw: None)

    def pruefen(command):
        if request.param == "opencode":
            payload = {"tool": "shell", "args": {"command": command}, "cwd": str(tmp_path)}
        else:
            tool = "PowerShell" if request.param == "claude-powershell" else "Bash"
            payload = {"tool_name": tool, "tool_input": {"command": command}, "cwd": str(tmp_path)}
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(payload).encode())))
        rc = mod.main()
        ausgabe = capsys.readouterr()
        if request.param == "codex":
            assert rc == 0
            obj = json.loads(ausgabe.out) if ausgabe.out else {}
            return obj.get("decision") != "block", obj.get("reason", "")
        if request.param.startswith("claude-"):
            assert rc in (0, 2)
            if rc == 2:
                h = json.loads(ausgabe.out)["hookSpecificOutput"]
                assert h["hookEventName"] == "PreToolUse"
                assert h["permissionDecision"] == "deny"
                assert h["permissionDecisionReason"] == ausgabe.err
        return rc != 2, ausgabe.err

    return pruefen


@pytest.mark.parametrize("command", [
    "taskkill //F //IM python.exe", "taskkill /F /IM python.exe",
    "TASKKILL.EXE -f -im python.exe", "C:/Windows/System32/taskkill.exe /IM python.exe /F",
    'taskkill /F /FI "IMAGENAME eq python.exe"',
    "MSYS_NO_PATHCONV=1 taskkill /F /IM python.exe", "cd x && taskkill //F //IM python.exe",
    "Stop-Process -Name python -Force", "spps -ProcessName python",
    "Get-Process python | Stop-Process -Force", "pkill -f python", "sudo killall python",
    "taskkill /PID 4711 /IM python.exe", "gps -Name python | spps",
    "pkill -v python", "killall -v python", "taskkill /F \\\n/IM python.exe",
    "pkill -PIPE python", "pkill -FPE python", "git status; pkill x",
])
def test_sperrt_direkte_formen(urteil, command):
    erlaubt, grund = urteil(command)
    assert erlaubt is False
    assert MELDUNG in grund


@pytest.mark.parametrize("command", [
    "taskkill /PID 4711 /T /F", "taskkill //PID 4711 //F", "taskkill /?",
    "taskkill /IM /?", "Stop-Process -Id 4711 -Force",
    "Get-Process -Id 4711 | Stop-Process", "kill 4711", "kill -9 4711", "kill $!",
    "pkill --help", "pkill -V", "pkill -P 4711", "killall -l", "killall --version",
    "pkill -9 -P 4711", "pkill -TERM -P 4711", "pkill -P $$", "pkill -P $PID",
    "pkill -g 4711", "killall --list",
    r"echo marker\; pkill x", r"grep -rn taskkill\|pkill scripts",
    "pkill -F server.pid", "pkill -P4711", "killall -V",
    "tasklist", "pgrep python", "Get-Process python", "command -v pkill",
    'grep -rn "taskkill /IM" scripts', 'rg "taskkill|pkill -f x"', "rg pkill",
    "git log --grep=killall", 'git grep "Stop-Process -Name"',
    'echo "x; taskkill /IM python.exe"', "ls # don't; pkill x",
    "sed -n 1,20p scripts/x.py", "git diff origin/main",
    "python -m pytest -q tests/test_x.py 2>&1 | tail -5",
    "python <<'PY'\ntaskkill /F /IM python.exe\nPY",
    "git status;# suche pkill; pkill x", 'pkill -P"$PID"',
])
def test_laesst_uebliche_befehle_durch(urteil, command):
    erlaubt, grund = urteil(command)
    assert erlaubt is True, grund


@pytest.mark.parametrize("adapter", ["stash_block", "codex_gate_adapter"])
@pytest.mark.parametrize("fehler", ["laden", "lauf"])
def test_ausfall_haelt_nichts_auf(module_laden, monkeypatch, capsys, tmp_path, adapter, fehler):
    original_import = builtins.__import__
    ladeversuche = []

    def importieren(name, *args, **kwargs):
        if name == "checks.prozess_ende":
            ladeversuche.append(name)
            raise ImportError("Test-Ausfall")
        return original_import(name, *args, **kwargs)

    if fehler == "laden":
        monkeypatch.setattr(builtins, "__import__", importieren)
    mod = module_laden(adapter)
    if fehler == "lauf":
        def wirft(command):
            raise RuntimeError("Test-Ausfall")
        monkeypatch.setattr(mod, "_beendet_nach_namen", wirft, raising=False)
    if adapter == "codex_gate_adapter":
        monkeypatch.setattr(mod, "_orte_hinweis", lambda *a, **kw: None)
    for command in ("git status", "git stash list", "taskkill /IM x.exe", "git stash"):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(tmp_path)}
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(payload).encode())))
        rc = mod.main()
        ausgabe = capsys.readouterr()
        obj = json.loads(ausgabe.out) if ausgabe.out else {}
        if adapter == "stash_block":
            assert rc == (2 if command == "git stash" else 0)
            h = obj["hookSpecificOutput"]
            assert h["hookEventName"] == "PreToolUse"
            if command == "git stash":
                assert h["permissionDecision"] == "deny"
                assert "W-Disz-StashGuard-1" in ausgabe.err
            else:
                assert "permissionDecision" not in h
                assert obj["systemMessage"] == h["additionalContext"]
                for text in ("Prozess-Ende-Pruefung ausgefallen", "ungeprueft", "Aktion laeuft durch",
                             "Waechter reparieren"):
                    assert text in obj["systemMessage"]
        else:
            assert rc == 0
            assert (obj.get("decision") == "block") == (command == "git stash")
            if command == "git stash":
                assert "Git-Stash" in obj["reason"]
    if fehler == "laden":
        assert ladeversuche == ["checks.prozess_ende"]


def test_claude_huelle_reicht_sperre_durch(module_laden, tmp_path):
    # V1/H6: echte Huelle ist die Prozessgrenze; 20 s wie test_waechter_ausfall._lauf,
    # nur Haenger werden rot. Beende-Befehle bleiben ausschliesslich JSON-Text.
    from start_hilfe import verborgen_kwargs

    sh = shutil.which("sh")
    assert sh is not None, "sh fuer die vorhandene Claude-Huelle erforderlich"
    bash = shutil.which("bash", path=str(Path(sh).parent))
    assert bash is not None, "bash neben der Test-Shell erforderlich"
    env = dict(os.environ, REAL_PY=sys.executable, PYTHONIOENCODING="utf-8",
               CLAUDE_PROJECT_DIR=str(tmp_path), MSYS_NO_PATHCONV="1")
    # Die Huelle startet Python als Programm (auch hinter dem Zeitprogramm): Schein-Programme
    # im Wegwerf-PATH wie in test_waechter_ausfall.
    schein = tmp_path / "bin"
    schein.mkdir()
    for programm in ("python3", "python", "py"):
        (schein / programm).write_text('#!/bin/sh\nexec "$REAL_PY" "$@"\n', encoding="utf-8", newline="\n")
        (schein / programm).chmod(0o755)
    env["PATH"] = str(schein) + os.pathsep + env["PATH"]
    for command, gesperrt in (("taskkill /IM ks-gibt-es-nicht-5934.exe", True),
                              ("taskkill /PID 4711", False)):
        p = subprocess.run([bash, "-c", '. "$0"', (ROOT / "scripts/hooks/stash_block.sh").as_posix()],
                           input=json.dumps({"tool_name": "Bash", "tool_input": {"command": command}}),
                           text=True, encoding="utf-8", capture_output=True, cwd=tmp_path,
                           env=env, timeout=20, check=False, **verborgen_kwargs())
        assert p.returncode == (2 if gesperrt else 0), (p.stdout, p.stderr)
        if gesperrt:
            h = json.loads(p.stdout)["hookSpecificOutput"]
            assert h["hookEventName"] == "PreToolUse" and h["permissionDecision"] == "deny"
            assert h["permissionDecisionReason"] == p.stderr
            assert MELDUNG in p.stderr
        else:
            assert (p.stdout, p.stderr) == ("", "")


def test_commit_text_im_heredoc_frei(module_laden):
    from checks import prozess_ende

    # Der pi-Adapter verwirft diesen Text bereits in seiner eigenen Quote-Pruefung;
    # hier wird ausschliesslich die Beende-Sperre mit unveraendertem Text geprueft.
    command = chr(10).join([
        "git commit -m \"$(cat <<'EOF'",
        'Sperrt "cd x && pkill -f python"',
        "EOF",
        ')"',
    ])
    assert prozess_ende.beendet_nach_namen(command) is None
    assert prozess_ende.beendet_nach_namen("cd x && pkill -f python") == MELDUNG


def test_code_review_sperrliste(module_laden):
    import cli_adapter as ca
    argv = ca._claude_argv("claude", "fixture", code_review=True)
    sperren = argv[argv.index("--disallowedTools") + 1:]
    for muster in ["Bash(taskkill*/IM *)", "Bash(taskkill*/im *)", "Bash(taskkill*/FI *)",
                   "Bash(taskkill*/fi *)", "Bash(taskkill*-IM *)", "Bash(taskkill*-im *)",
                   "Bash(taskkill*-FI *)", "Bash(taskkill*-fi *)", "Bash(pkill *)",
                   "Bash(killall *)", "Bash(Stop-Process -Name *)"]:
        assert muster in sperren


@pytest.mark.parametrize("art", ["plan", "audit"])
def test_pruefauftrag_nennt_eigene_nummer(module_laden, monkeypatch, tmp_path, art):
    import gegencheck as gc
    import adapter_puls
    gesehen = []

    def transport(argv, *args, **kwargs):
        pfad = Path(argv[argv.index("--prompt-file") + 1])
        gesehen.append(pfad.read_text(encoding="utf-8"))
        return 0, "VERDIKT: GO\n", ""

    monkeypatch.setattr(adapter_puls, "warte_beobachtet", transport)
    auftrag = tmp_path / "auftrag.md"
    auftrag.write_text(gc.prompt_mit_format("# Pruefe X", art), encoding="utf-8")
    gc.run_adapter("claude", "fixture", auftrag, 0, pruef_art=art)
    assert len(gesehen) == 1
    assert gesehen[0].count(SATZ) == 1
