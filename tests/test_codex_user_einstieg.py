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
import io
import json
import os
import shlex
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
                          stdin=subprocess.DEVNULL,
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
            b"printf 'KS_HAKEN_WERKZEUG=%s\\n' \"${KS_HAKEN_WERKZEUG:-}\"\n"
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
        assert "KS_HAKEN_WERKZEUG=codex" in text.splitlines()       # #5594 L1a: Messfeld `werkzeug`

        # Fehlt das Ziel-Skript im Toplevel: still Exit 0 mit einer stderr-Zeile.
        p = _lauf(tmp_path, "selbstanklage", _payload(wt))
        assert p.returncode == 0
        assert p.stdout == b""
        assert b"Ziel-Skript fehlt" in p.stderr
    finally:
        _worktree_weg(wt)


def test_15_marke_innen_und_aussen(tmp_path, monkeypatch):
    """RED: Ziel marke unbekannt; Nachbar test_innen_gate prueft keine Umschreibung."""
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    monkeypatch.setenv('TEMP', str(tmp_path))
    monkeypatch.setenv('TMP', str(tmp_path))
    monkeypatch.setenv('ORCA_AGENT_SESSION_ID', 'test-codex-einstieg')
    eingabe = _payload(REPO, command='gh issue comment 3119 --body "x"')
    p = _lauf(tmp_path, 'marke', eingabe)
    assert p.returncode == 0, p.stderr
    daten = json.loads(p.stdout)
    out = daten['hookSpecificOutput']
    assert out['permissionDecision'] == 'allow'
    command = out['updatedInput']['command']
    assert command != json.loads(eingabe)['tool_input']['command']
    # Codex-Vorgabe PowerShell: tatsaechlicher Dateitext, kein Aufruf-Mock.
    datei = Path(shlex.split(command)[-1])
    assert 'ks-sitzung test-codex-einstieg' in datei.read_text(encoding='utf-8')
    for cwd in [tmp_path, _fremdes_repo(tmp_path)]:
        p = _lauf(tmp_path, 'marke', _payload(cwd, command='gh issue comment 3119 --body x'))
        assert p.returncode == 0 and p.stdout == b''


def test_15_direktadapter_repo_bedingung(tmp_path, monkeypatch):
    """(19): gekuerzte echte Kette; Nachbar test_15 prueft nur den Einstieg.

    V1-Abweichung: beide realen Startwege brauchen ihre eigene Prozess-Gegenprobe.
    """
    monkeypatch.setenv('KS_ABLAGE_ORDNER', str(tmp_path / 'ablage_zustand'))
    monkeypatch.setenv('TEMP', str(tmp_path))
    monkeypatch.setenv('TMP', str(tmp_path))
    monkeypatch.setenv('ORCA_AGENT_SESSION_ID', 'test-direkt-codex')
    adapter = REPO / 'scripts/hooks/absender_marke_adapter.py'
    for cwd in [tmp_path, _fremdes_repo(tmp_path), REPO, REPO / 'scripts']:
        eingabe = _payload(cwd, command='gh issue comment 3119 --body "x"')
        p = subprocess.run([sys.executable, str(adapter), '--werkzeug', 'codex', '--bau-system'],
                           input=eingabe, capture_output=True, cwd=tmp_path, env=dict(os.environ),
                           timeout=60, creationflags=FLAGS, check=False)
        assert p.returncode == 0, p.stderr
        if cwd in (REPO, REPO / 'scripts'):
            out = json.loads(p.stdout)['hookSpecificOutput']
            assert out['permissionDecision'] == 'allow'
            assert out['updatedInput']['command'] != json.loads(eingabe)['tool_input']['command']
        else:
            assert p.stdout == b'' and p.stderr == b''


def test_15_stdin_bytes_und_argumente(tmp_path, monkeypatch):
    """Einstieg: echtes Repo + Wegwerf-Adapter spiegelt Bytes und empfangene Argumente.

    Kein eigener Worktree: der Test erzeugt ein isoliertes lokales Git-Repo.
    """
    from importlib import util

    fremd = _fremdes_repo(tmp_path)
    hooks = fremd / 'scripts/hooks'
    hooks.mkdir(parents=True)
    (hooks / 'absender_marke_adapter.py').write_text(
        'import sys\n'
        'assert sys.argv[1:] == ["--werkzeug", "codex"]\n'
        'sys.stdout.buffer.write(sys.stdin.buffer.read())\n', encoding='utf-8')
    spec = util.spec_from_file_location('codex_einstieg_bytes', EINSTIEG)
    modul = util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    monkeypatch.setattr(modul, 'EIGEN_ORDNER', fremd)
    payload = b'{ "cwd": ' + json.dumps(str(fremd)).encode() + b', "extra": [1,2], "tool_input": {"command":"echo x"}}\n'
    aus = io.BytesIO()
    err = io.BytesIO()
    monkeypatch.setattr(sys, 'argv', [str(EINSTIEG), 'marke'])
    monkeypatch.setattr(sys, 'stdin', io.TextIOWrapper(io.BytesIO(payload)))
    monkeypatch.setattr(sys, 'stdout', io.TextIOWrapper(aus))
    monkeypatch.setattr(sys, 'stderr', io.TextIOWrapper(err))
    assert modul.main() == 0
    assert aus.getvalue() == payload and err.getvalue() == b''


def test_bash_auswahl_schliesst_wsl_starter_aus():
    """Dieselbe Aufloesung wie die Repo-Tests: `C:\\Windows\\System32\\bash.exe` (WSL) ist verworfen."""
    from importlib import util

    spec = util.spec_from_file_location("codex_user_einstieg", EINSTIEG)
    modul = util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    gewaehlt = modul._bash()
    if gewaehlt is not None:
        assert "system32" not in gewaehlt.casefold()


@pytest.fixture
def einstieg_welt(tmp_path, monkeypatch):
    from tests.test_wurzeln_ticket_papier import repo, baum
    haupt = repo(tmp_path / "Bau_System")
    (haupt / "agents").mkdir()
    ablage = tmp_path / "ablage"
    klon = repo(ablage / "ks-bau/_haupt")
    ticket = baum(klon, tmp_path / "tickets/9102")
    einstieg = haupt / "scripts/hooks/codex_user_einstieg.py"
    einstieg.parent.mkdir(parents=True)
    shutil.copyfile(EINSTIEG, einstieg)
    shutil.copyfile(REPO / "scripts/wurzeln.py", haupt / "scripts/wurzeln.py")
    shutil.copyfile(REPO / "scripts/code_root.py", haupt / "scripts/code_root.py")
    monkeypatch.setenv("KS_SYSTEM_ORT", str(tmp_path))
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(ablage))
    for ort in (haupt, ticket):
        ziel = ort / "scripts/hooks/codex_gate_adapter.py"
        ziel.parent.mkdir(parents=True, exist_ok=True)
        ziel.write_text(
            "from pathlib import Path\nimport sys\n"
            "Path('gelaufen').write_text('ja')\n"
            "sys.stdout.write('ziel-aus-sitzung')\n"
            "sys.stderr.write('ziel-stderr')\nsys.exit(7)\n", encoding="utf-8")
    return haupt, klon, ticket, einstieg


def _kopie_lauf(einstieg, cwd):
    # V1: Prozessgrenze ist hier das Ziel (Passthrough und Skript-Ort), wie im Bestand.
    return subprocess.run(
        [sys.executable, str(einstieg), "gate"], input=_payload(cwd),
        capture_output=True, timeout=60, creationflags=FLAGS)


def test_einstieg_laesst_ks_bau_ticket_baum_durch(einstieg_welt):
    """33: fremdes gemeinsames Git-Verzeichnis des erlaubten Klons darf nicht schweigen."""
    haupt, _, ticket, einstieg = einstieg_welt
    p = _kopie_lauf(einstieg, ticket)
    assert p.returncode == 7, p.stderr
    assert p.stdout == b"ziel-aus-sitzung"
    assert p.stderr == b"ziel-stderr"
    assert (ticket / "gelaufen").read_text() == "ja"
    assert not (haupt / "gelaufen").exists()


def test_einstieg_fremdes_repo_und_nicht_git_bleiben_still(einstieg_welt, tmp_path):
    """34: weder fremde Repos noch Nicht-Git duerfen ein Ziel starten."""
    haupt, _, ticket, einstieg = einstieg_welt
    fremd = _fremdes_repo(tmp_path)
    for cwd in (fremd, tmp_path):
        p = _kopie_lauf(einstieg, cwd)
        assert (p.returncode, p.stdout, p.stderr) == (0, b"", b"")
    assert not (haupt / "gelaufen").exists()
    assert not (ticket / "gelaufen").exists()


@pytest.mark.parametrize("kandidat", ["klon", "hauptordner"])
def test_einstieg_kandidat_unter_fremdem_repo_bleibt_still(
        einstieg_welt, tmp_path, monkeypatch, kandidat):
    """34/R3: ein vorhandener Unterordner ist kein erlaubtes eigenes Repo.

    Faengt geerbte Git-Zugehoerigkeit am konfigurierten Klon/Hauptordner;
    faengt nicht eine absichtlich als Repo konfigurierte fremde Grundkopie.
    """
    haupt, _, _, einstieg = einstieg_welt
    fremd = _fremdes_repo(tmp_path)
    if kandidat == "klon":
        ablage = fremd / "ablage"
        (ablage / "ks-bau/_haupt").mkdir(parents=True)
        monkeypatch.setenv("KS_FREMD_ABLAGE", str(ablage))
    else:
        (fremd / "Bau_System").mkdir()
        monkeypatch.setenv("KS_SYSTEM_ORT", str(fremd))
    ziel = fremd / "scripts/hooks/codex_gate_adapter.py"
    ziel.parent.mkdir(parents=True)
    shutil.copyfile(haupt / "scripts/hooks/codex_gate_adapter.py", ziel)

    p = _kopie_lauf(einstieg, fremd)

    assert (p.returncode, p.stdout, p.stderr) == (0, b"", b"")
    assert not (fremd / "gelaufen").exists()


def test_einstieg_ohne_klon_nur_eigene_repos(einstieg_welt, monkeypatch, tmp_path):
    """35: ein fehlender Klon darf Hauptordner-Sitzungen nicht beeintraechtigen."""
    haupt, _, _, einstieg = einstieg_welt
    monkeypatch.setenv("KS_FREMD_ABLAGE", str(tmp_path / "fehlend"))
    p = _kopie_lauf(einstieg, haupt)
    assert p.returncode == 7, p.stderr
    assert p.stdout == b"ziel-aus-sitzung"
    assert p.stderr == b"ziel-stderr"
    assert (haupt / "gelaufen").read_text() == "ja"
