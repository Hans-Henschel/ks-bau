# -*- coding: utf-8 -*-
"""SYS-OPENHANDS-01 E7.12a - Codex-Haken: leere Projekt-Datei, Stash-Riegel, Stop-Durchlass.

(a) `.codex/hooks.json` ist leer (E7.12a-2): die KS-Haken stehen in Codex' Benutzer-Datei und laufen
    ueber `scripts/hooks/codex_user_einstieg.py`; Codex fuehrt Benutzer- und Projekt-Haken beide aus
    (Doku 2026-11-29), also wuerde ein Projekt-Eintrag jeden Haken doppelt starten. Die kanonische
    Liste prueft `tests/test_codex_haken_einrichten.py`.
(b) `scripts/hooks/codex_gate_adapter.py` blockt `git stash` und `git stash pop` ueber
    den vorhandenen Kern `checks/git_stash.uses_git_stash` und laesst `git status` durch.
(d) Stop-Durchlass: `nachzug.py --bericht`/`--stop` und `selbstanklage_waechter.py`
    schreiben auf dem Durchlass-Weg nichts auf stdout; Codex wertet Klartext bei Stop
    als ungueltig (learn.chatgpt.com/docs/hooks, 2026-11-28).

Kein Netz, keine echten Orca-Aufrufe; alle Laeufe enden in `tmp_path`.
Die Listen-Tests der Projekt-Datei sind mit E7.12a-2 nach tests/test_codex_haken_einrichten.py gewandert (Projekt-Datei leer).
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
HOOKS_JSON = REPO / ".codex" / "hooks.json"
ADAPTER = REPO / "scripts" / "hooks" / "codex_gate_adapter.py"
NACHZUG = REPO / "scripts" / "nachzug.py"
SELBSTANKLAGE = REPO / "scripts" / "hooks" / "selbstanklage_waechter.py"

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter=(
        "startet die echten Hook-Skripte als Kindprozesse (Codex-Adapter, nachzug, "
        "Selbstanklage) ueber stdin/stdout - genau diese Prozessgrenze ist der Codex-Vertrag"
    ),
    zustaendig="SYS-OPENHANDS-01 E7.12a #2981",
)


def _daten():
    return json.loads(HOOKS_JSON.read_text(encoding="utf-8"))


# --- (a) Projekt-Datei ------------------------------------------------------------------------------------

def test_projekt_datei_ist_gueltiges_json_und_leer():
    daten = _daten()
    assert daten["hooks"] == {}, "E7.12a-2: Projekt-Datei muss leer sein (sonst Doppellauf)"


# --- (b) Stash-Riegel im Codex-Adapter --------------------------------------------------------------------

def _adapter(command, cwd):
    payload = {
        "session_id": "codex-test",
        "turn_id": "t1",
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": command},
        "cwd": str(cwd),
    }
    p = subprocess.run([sys.executable, str(ADAPTER)],
                       input=json.dumps(payload).encode("utf-8"),
                       capture_output=True, cwd=str(cwd), timeout=60,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
    assert p.returncode == 0, p.stderr
    return p.stdout


@pytest.mark.parametrize("command", ["git stash", "git stash pop"])
def test_adapter_blockt_git_stash(command, tmp_path):
    daten = json.loads(_adapter(command, tmp_path).decode("utf-8"))
    assert daten["decision"] == "block"
    assert "Git-Stash" in daten["reason"] and "git stash" in daten["reason"]


def test_adapter_laesst_git_status_durch(tmp_path):
    assert _adapter("git status", tmp_path) == b""


# --- (d) Stop-Durchlass ohne stdout ----------------------------------------------------------------------
#
# SYS-OPENHANDS-01 E7.12a (Audit-Nachbesserung): ein leerer Temp-Ordner ohne `Auftrag.md` verlaesst die
# Stop-Wege schon an der Rollen-Pruefung - der eigentliche Arbeitsweg bliebe ungeprueft gruen. Darum
# tragen diese Tests einen Ticket-Ordner mit passender Rolle; der Bericht faehrt den Versand ueber die
# Test-Naht `KS_ORCA_BIN` (kein echter Versand, kein Netz).

def _auftrag(tmp_path, rolle, starter=None):
    """Ticket-Ordner fuer `nachzug._rolle`; `.git` stoppt die Aufwaerts-Suche nach Auftrag.md."""
    (tmp_path / ".git").mkdir(exist_ok=True)
    # E1e: Alt-Wert entfernt, neue Rollen-Zeilen; alte Fallnamen sind nur Fixture-Selektoren.
    zeilen = ["# Auftrag zu Ticket #9:", "", "## Rolle",
              {"ticket": "Ticket-Sitzung: #9", "mini": "Planer: #9", "chef": "Manager: #9"}[rolle]]
    if starter:
        zeilen += ["", "Starter: orca_session_id:" + starter]
    (tmp_path / "Auftrag.md").write_text("\n".join(zeilen) + "\n", encoding="utf-8")


def _stop_eingabe(cwd, text=None, **extra):
    """Codex-Stop-Eingabe; `last_assistant_message` nur wenn gegeben, Zusatzfelder ueber `extra`."""
    daten = {
        "session_id": "codex-test",
        "turn_id": "t1",
        "hook_event_name": "Stop",
        "cwd": str(cwd),
        "model": "codex",
        "stop_hook_active": False,
    }
    if text is not None:
        daten["last_assistant_message"] = text
    daten.update(extra)
    return json.dumps(daten).encode("utf-8")


def _lauf(skript, argv, cwd, eingabe, env_extra=None):
    env = dict(os.environ)
    env.pop("KS_SELBSTLAUF_STILL", None)
    env["KS_SELBSTANKLAGE_LOG"] = str(cwd / "waechter.log")
    env["KS_NACHZUG_MERK_ORDNER"] = str(cwd / "merk")
    env.update(env_extra or {})
    return subprocess.run([sys.executable, str(skript), *argv], input=eingabe,
                          capture_output=True, cwd=str(cwd), env=env, timeout=60,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))


def _fake_orca(tmp_path):
    """Test-Naht `KS_ORCA_BIN`: schreibt den Aufruf als Marke und endet mit 0 (kein echter Versand)."""
    marker = tmp_path / "orca_aufgerufen.txt"
    skript = tmp_path / "fake_orca.py"
    skript.write_text(
        "import pathlib, sys\n"
        "pathlib.Path(%r).write_text(' '.join(sys.argv[1:]), encoding='utf-8')\n" % str(marker),
        encoding="utf-8")
    return marker, json.dumps([sys.executable, str(skript)])


def test_bericht_durchlass_aktiver_weg_schreibt_nichts_auf_stdout(tmp_path):
    """Ticket-Rolle, Starter-Zeile und Versand-Naht sind gesetzt: der echte Bericht-Weg (Marken-Pruefung,
    Meldeweg) laeuft durch; die Marke belegt den erreichten Versand, stdout bleibt leer."""
    _auftrag(tmp_path, "ticket", starter="mini-1")
    marker, orca_bin = _fake_orca(tmp_path)
    eingabe = _stop_eingabe(tmp_path, "FERTIG: ok\nErgebnis: x\nBefunde: keine\nBelege: https://github.com/Hans-Henschel/kalter-stern/pull/1")
    gh = tmp_path / "fake_gh.py"
    gh.write_text(
        f"import sys\nsys.path.insert(0, {str(Path(__file__).resolve().parent)!r})\n"
        + '''import json
from _spur_datei import zeile_anhaengen
if sys.argv[1:3] == ["repo", "view"]:
    print(json.dumps({"nameWithOwner": "test/repo"}))
    sys.exit(0)
if sys.argv[1] == "api" and sys.argv[2].endswith("/parent"):
    print(json.dumps({"message": "No parent issue found", "status": "404"}))
    sys.exit(1)
if sys.argv[1:3] == ["issue", "view"] and sys.argv[-1] == "number,title,body,comments,labels,state":
    print(json.dumps({"number": int(sys.argv[3]), "title": "", "body": "", "comments": [], "labels": [], "state": "OPEN"}))
    sys.exit(0)
# V-1: fehlende oertliche Planer-Zeile am Issue nachlesen.
if sys.argv[1:3] == ["issue", "view"] and sys.argv[-1] == "body":
    print(json.dumps({"body": ""}))
    sys.exit(0)
if sys.argv[1:3] == ["issue", "comment"]:   # #5107 E1: Auto-Stand bei FERTIG
    zeile_anhaengen(sys.argv[0] + ".spur", json.dumps(sys.argv[1:]))
    print("https://github.com/test/repo/issues/9#issuecomment-1")
    sys.exit(0)
sys.exit(2)
''', encoding="utf-8")
    p = _lauf(NACHZUG, ["--bericht"], tmp_path, eingabe,
              {"KS_ORCA_BIN": orca_bin, "KS_GH_BIN": json.dumps([sys.executable, str(gh)])})
    assert p.returncode == 0
    assert p.stdout == b"", "Codex-Stop vertraegt keinen Klartext auf stdout"
    spur = (tmp_path / "fake_gh.py.spur").read_text(encoding="utf-8").splitlines()
    assert len(spur) == 1 and json.loads(spur[0])[2] == "9"       # genau ein Auto-Stand am eigenen Ticket (E1)
    assert "Quelle: FERTIG-Meldung (nachzug)" in json.loads(spur[0])[json.loads(spur[0]).index("--body") + 1].split("\n")
    assert marker.is_file(), "Bericht-Weg nicht erreicht (kein Versand an den Mini)"


def test_stop_codex_form_aktive_rolle_schweigt(tmp_path):
    """Codex liefert kein `background_tasks`; mit aktiver Rolle laeuft der Weg bis zum Feld-Check und schweigt."""
    _auftrag(tmp_path, "mini")
    p = _lauf(NACHZUG, ["--stop"], tmp_path, _stop_eingabe(tmp_path))
    assert p.returncode == 0
    assert p.stdout == b""


def test_stop_wirksamer_weg_schweigt(tmp_path):
    """Leere Aufgabenliste: `_stop` laeuft durch `_ziehe` und `_ruhe_schreiben` (tieferer Weg) und schreibt
    nichts auf stdout; der geschriebene Ruhe-Zustand belegt, dass der Weg erreicht wurde."""
    _auftrag(tmp_path, "mini")
    p = _lauf(NACHZUG, ["--stop"], tmp_path, _stop_eingabe(tmp_path, background_tasks=[]))
    assert p.returncode == 0
    assert p.stdout == b""
    zustaende = [json.loads(pfad.read_text(encoding="utf-8"))
                 for pfad in (tmp_path / "merk").glob("*.ruhe.json")]
    assert zustaende and zustaende[0]["zustand"] == "ruhig", "Stop-Weg nicht erreicht"


def test_selbstanklage_durchlass_schreibt_nichts_auf_stdout(tmp_path):
    p = _lauf(SELBSTANKLAGE, [], tmp_path, _stop_eingabe(tmp_path, "Alles gebaut, Tests gruen."))
    assert p.returncode == 0
    assert p.stdout == b""
