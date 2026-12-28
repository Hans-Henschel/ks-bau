"""Direkte Beende-Formen nur als Text an echten Gate-Einstiegen testen.

V5: kein xdist, laut Bau-Auftrag nur lokale, begrenzte Texttests.
"""
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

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


@pytest.fixture(params=["pi-bash", "pi-powershell", "opencode"])
def urteil(request, module_laden, monkeypatch, tmp_path, capsys):
    def verboten(*args, **kwargs):
        raise AssertionError("Beende-Befehle sind ausschliesslich Prueftext")

    monkeypatch.setattr(subprocess, "Popen", verboten)
    if request.param.startswith("pi-"):
        mod = module_laden("pi_gate_adapter")
        tool = request.param.split("-", 1)[1]
        return lambda command: mod.pruefe(tool, {"command": command}, str(tmp_path))
    mod = module_laden("opencode_gate_adapter")

    def pruefen(command):
        payload = {"tool": "shell", "args": {"command": command}, "cwd": str(tmp_path)}
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(payload).encode())))
        rc = mod.main()
        ausgabe = capsys.readouterr()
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
