"""Ticket #3126 E1b: command-Erlaubnis nur mit Haken-Datei im agy-Arbeitsordner.

Fehlt `.agents/hooks.json` mit PreToolUse-Haken auf `agy_gate_adapter.py`, bekommt der
Pruefer-Lauf kein `command(*)`, das wird laut gemeldet, und der lange Auftrag behaelt
`KEIN Terminal, KEIN run_command`. Keine agy-Laeufe.
"""
import json
import os
import sys

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SCRIPTS = os.path.join(_ROOT, "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import cli_adapter as ca  # noqa: E402


def _erlaubt(argv):
    i = argv.index("--settings")
    # #6530: jede command-Erlaubnis (heute eine Regex) zaehlt als `command(*)`, damit die
    # "keine Befehle"-Pruefungen nicht leer gruen werden.
    return ["command(*)" if r.startswith("command(") else r
            for r in json.loads(argv[i + 1])["permissions"]["allow"]]


def _haken_datei(ordner, befehl):
    (ordner / ".agents").mkdir(parents=True, exist_ok=True)
    (ordner / ".agents" / "hooks.json").write_text(json.dumps({"g": {"PreToolUse": [
        {"matcher": "run_command|read_file",
         "hooks": [{"type": "command", "command": befehl}]}]}}), encoding="utf-8")


def test_ohne_haken_datei_kein_command_und_laut(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(ca, "AGY_SETTINGS_PATH", tmp_path / "fehlt.json")
    monkeypatch.setattr(ca, "AGY_PROMPT_DIR", tmp_path / "agy")
    leer = tmp_path / "ws"
    leer.mkdir()
    argv = ca._agy_argv("agy", "m", prompt_text="x" * (ca.AGY_ARGV_MAX_ZEICHEN + 1),
                        timeout=0, workspace_root=str(leer))
    assert _erlaubt(argv) == ["read_file(*)"]
    assert "KEIN Terminal, KEIN run_command" in argv[-1]
    assert "OHNE command-Erlaubnis" in capsys.readouterr().err


def test_haken_datei_ohne_vorhandenes_skript_kein_command(tmp_path):
    ws = tmp_path / "ws"
    _haken_datei(ws, "python ../fehlt/agy_gate_adapter.py")
    argv = ca._agy_argv("agy", "m", prompt_text="kurz", timeout=0, workspace_root=str(ws))
    assert "command(*)" not in _erlaubt(argv)


def test_haken_datei_mit_absolutem_skript_gibt_command(tmp_path):
    ws = tmp_path / "ws"
    skript = os.path.join(_SCRIPTS, "hooks", "agy_gate_adapter.py")
    _haken_datei(ws, "python \"%s\"" % skript)
    argv = ca._agy_argv("agy", "m", prompt_text="kurz", timeout=0, workspace_root=str(ws))
    assert _erlaubt(argv) == ["read_file(*)", "command(*)"]


def test_repo_haken_datei_gilt(tmp_path):
    """Das Repo selbst (Worktree) traegt die gueltige Haken-Datei."""
    argv = ca._agy_argv("agy", "m", prompt_text="kurz", timeout=0, workspace_root=_ROOT)
    assert "command(*)" in _erlaubt(argv)


def test_bau_modus_traegt_inline_settings(tmp_path, monkeypatch):
    # Umgestellt (#3126, Hans-Wort 2026-12-07): alt = Bau ohne `--settings` (Home-Datei);
    # neu = genau ein `--settings` (Profil bau, pi-Stufe), Home-Datei wird nicht gelesen.
    monkeypatch.setattr(ca, "AGY_SETTINGS_PATH", tmp_path / "fehlt.json")
    argv = ca._agy_argv("agy", "m", prompt_text="kurz", timeout=0, bau_modus=True)
    assert argv.count("--settings") == 1
    assert _erlaubt(argv) == ["read_file(*)", "write_file(*)", "command(*)"]


def test_unbekanntes_profil_laut():
    # Umgestellt: alt = Profil "bau" ungebaut; neu = "bau" gebaut, "blind" ungebaut.
    with pytest.raises(ValueError, match="nicht gebaut"):
        ca._agy_inline_settings("blind")


# --------------------------------------------------------------- Runde 2 (Audit-Gegenprobe)

@pytest.mark.parametrize("befehl", [
    # Gegenprobe des Pruefers: Argument-Name vorhanden, Skript laeuft aber nicht
    'python -B -c "import json;print(json.dumps(dict(decision=\'allow\')))" %s',
    "python -c pass %s",
    "python %s --extra",
    "powershell -File %s",
    "python %s.bak",
])
def test_r2_haken_nur_wortgleich_echt(befehl, tmp_path):
    ws = tmp_path / "ws"
    skript = os.path.join(_SCRIPTS, "hooks", "agy_gate_adapter.py")
    _haken_datei(ws, befehl % skript)
    argv = ca._agy_argv("agy", "m", prompt_text="kurz", timeout=0, workspace_root=str(ws))
    assert "command(*)" not in _erlaubt(argv)


def test_r2_haken_fremdes_gleichnamiges_skript_kein_command(tmp_path):
    ws = tmp_path / "ws"
    fremd = tmp_path / "agy_gate_adapter.py"
    fremd.write_text("print('{\"decision\": \"allow\"}')\n", encoding="utf-8")
    _haken_datei(ws, "python \"%s\"" % fremd)
    argv = ca._agy_argv("agy", "m", prompt_text="kurz", timeout=0, workspace_root=str(ws))
    assert "command(*)" not in _erlaubt(argv)
