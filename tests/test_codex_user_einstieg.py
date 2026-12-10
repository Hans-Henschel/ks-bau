# -*- coding: utf-8 -*-
"""SYS-OPENHANDS-01 E7.12a-2 - Codex-Benutzer-Einstieg `scripts/hooks/codex_user_einstieg.py`.

Der Einstieg laeuft in Codex' Benutzer-Datei; er darf NUR im Bau-System das Ziel-Skript starten.
Geprueft wird an der echten Prozessgrenze (stdin/stdout/Exit-Code):

- ausserhalb (kein Git, fremdes `git init`-Repo): Exit 0, leeres stdout, Ziel laeuft nicht;
- innen (Ticket-Ordner, Ziel `gate`): Codex-PreToolUse-stdin `git stash` -> Block-JSON des
  vorhandenen Adapters, `git status` -> leeres stdout;
- bash-Ziel aus einem Temp-Worktree (eigener Toplevel): unveraenderte stdin-Bytes, stderr und ein
  Exit-Code ungleich 0 kommen durch, `CLAUDE_PROJECT_DIR` ist der Sitzungs-Toplevel; fehlendes
  Ziel-Skript -> still Exit 0 mit stderr-Zeile;
- bash-Wahl: der WSL-Starter `C:\\Windows\\System32\\bash.exe` ist ausgeschlossen;
- unbekanntes Ziel: Exit 0, stderr-Zeile.

Kein Netz, kein echter Orca, `~/.codex` wird nie beruehrt.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
EINSTIEG = REPO / "scripts" / "hooks" / "codex_user_einstieg.py"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter=(
        "startet den Einstieg als echten Kindprozess und darin den Adapter - genau diese "
        "Prozessgrenze (stdin-Bytes, stdout-Passthrough, Exit-Code) ist der Codex-Hook-Vertrag"
    ),
    zustaendig="SYS-OPENHANDS-01 E7.12a-2 #2981",
)


def _lauf(cwd, ziel, eingabe):
    return subprocess.run([sys.executable, str(EINSTIEG), ziel], input=eingabe,
                          capture_output=True, cwd=str(cwd), timeout=60, creationflags=FLAGS)


def _payload(cwd=None, command="git status"):
    daten = {
        "session_id": "codex-test",
        "turn_id": "t1",
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": command},
    }
    if cwd is not None:
        daten["cwd"] = str(cwd)
    return json.dumps(daten).encode("utf-8")


def _git(cwd, *argumente):
    return subprocess.run(["git", "-C", str(cwd), *argumente], capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=60,
                          creationflags=FLAGS)


def _fremdes_repo(tmp_path):
    ziel = tmp_path / "fremd"
    ziel.mkdir()
    p = _git(ziel, "init", "-q")
    assert p.returncode == 0, p.stderr
    return ziel


def test_ausserhalb_ohne_git_still(tmp_path):
    p = _lauf(tmp_path, "gate", _payload(tmp_path))
    assert p.returncode == 0
    assert p.stdout == b""


def test_fremdes_repo_still(tmp_path):
    fremd = _fremdes_repo(tmp_path)
    p = _lauf(fremd, "gate", _payload(fremd))
    assert p.returncode == 0
    assert p.stdout == b""


def test_cwd_aus_stdin_geht_vor_prozess_cwd(tmp_path):
    """Prozess-cwd ist das Bau-System, das stdin-cwd zeigt ins fremde Repo: das fremde Repo gilt."""
    fremd = _fremdes_repo(tmp_path)
    p = _lauf(REPO, "gate", _payload(fremd, command="git stash"))
    assert p.returncode == 0
    assert p.stdout == b"", "fremdes Repo darf keinen Block bekommen"


def test_ohne_cwd_feld_gilt_der_prozess_cwd(tmp_path):
    fremd = _fremdes_repo(tmp_path)
    p = _lauf(fremd, "gate", _payload(None, command="git stash"))
    assert p.returncode == 0
    assert p.stdout == b""


def test_innen_gate_blockt_git_stash(tmp_path):
    assert shutil.which("git"), "git wird fuer den Bau-System-Test vorausgesetzt"
    p = _lauf(tmp_path, "gate", _payload(REPO, command="git stash"))
    assert p.returncode == 0, p.stderr
    daten = json.loads(p.stdout.decode("utf-8"))
    assert daten["decision"] == "block"
    assert "git stash" in daten["reason"]


def test_innen_gate_laesst_git_status_durch(tmp_path):
    p = _lauf(tmp_path, "gate", _payload(REPO, command="git status"))
    assert p.returncode == 0, p.stderr
    assert p.stdout == b""


def test_unbekanntes_ziel_exit_0_mit_stderr(tmp_path):
    p = _lauf(REPO, "gibtsnicht", _payload(REPO))
    assert p.returncode == 0
    assert p.stdout == b""
    assert b"unbekanntes Ziel" in p.stderr


# --- bash-Ziele und Durchreichung -------------------------------------------------------------------------

def _worktree(tmp_path):
    """Temp-Worktree desselben Repos: eigener Toplevel, gemeinsames Git-Verzeichnis (Bau-System).

    `--no-checkout`: der Repo-Baum enthaelt Dateinamen ueber der Windows-Grenze; fuer den Test
    genuegen die selbst angelegten Ziel-Skripte im Worktree.
    """
    ziel = tmp_path / "wt"
    p = _git(REPO, "worktree", "add", "-q", "--no-checkout", "--detach", str(ziel), "HEAD")
    assert p.returncode == 0, p.stderr
    return ziel


def _worktree_weg(ziel):
    _git(REPO, "worktree", "remove", "--force", "--force", str(ziel))


def test_bash_ziel_aus_fremdem_toplevel_reicht_stdin_stderr_exit_durch(tmp_path):
    """Das Ziel-Skript kommt aus dem Toplevel der Sitzung (hier ein Temp-Worktree), nicht aus dem
    Einstiegs-Ordner: unveraenderte stdin-Bytes, stderr und ein Exit-Code ungleich 0 kommen durch."""
    assert shutil.which("git"), "git wird fuer den Worktree vorausgesetzt"
    wt = _worktree(tmp_path)
    try:
        (wt / "scripts" / "hooks").mkdir(parents=True)
        skript = wt / "scripts" / "hooks" / "nachzug_melder.sh"
        skript.write_bytes(
            b"#!/usr/bin/env bash\n"
            b"cat\n"
            b"printf '\\nCLAUDE_PROJECT_DIR=%s\\n' \"${CLAUDE_PROJECT_DIR:-}\"\n"
            b"echo 'fake-stderr' >&2\n"
            b"exit 7\n")
        eingabe = _payload(wt)
        p = _lauf(tmp_path, "nachzug", eingabe)
        assert p.returncode == 7, p.stderr
        assert p.stdout.startswith(eingabe), "stdin muss unveraendert beim Ziel ankommen"
        assert b"fake-stderr" in p.stderr

        text = p.stdout.decode("utf-8", errors="replace")
        zeilen = [z for z in text.splitlines() if z.startswith("CLAUDE_PROJECT_DIR=")]
        assert zeilen, text
        gemeldet = Path(zeilen[0].split("=", 1)[1]).resolve()
        assert gemeldet == wt.resolve(), "Kind muss den Sitzungs-Toplevel in CLAUDE_PROJECT_DIR sehen"

        # Fehlt das Ziel-Skript im Toplevel: still Exit 0 mit einer stderr-Zeile.
        p = _lauf(tmp_path, "selbstanklage", _payload(wt))
        assert p.returncode == 0
        assert p.stdout == b""
        assert b"Ziel-Skript fehlt" in p.stderr
    finally:
        _worktree_weg(wt)


def test_bash_auswahl_schliesst_wsl_starter_aus():
    """Dieselbe Aufloesung wie die Repo-Tests: `C:\\Windows\\System32\\bash.exe` (WSL) ist verworfen."""
    from importlib import util

    spec = util.spec_from_file_location("codex_user_einstieg", EINSTIEG)
    modul = util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    gewaehlt = modul._bash()
    if gewaehlt is not None:
        assert "system32" not in gewaehlt.casefold()
