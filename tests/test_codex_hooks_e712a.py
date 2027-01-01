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


# W12-D1b: Fehler nur im echten Prozess sichtbar: Verwerfen fehlt bisher ganz.
# V1: mehrere Prozessaufrufe pruefen absichtlich den JSON-/Exit-Vertrag je Zustand.
def _verwerfen_repo(tmp_path):
    repo = tmp_path / "repo mit platz"
    repo.mkdir()
    for args in (("init", "-q"), ("config", "user.name", "test"),
                 ("config", "user.email", "test@example.invalid")):
        _verwerfen_git(repo, *args)
    (repo / "f").write_text("eins\n", encoding="utf-8")
    _verwerfen_git(repo, "add", "f")
    _verwerfen_git(repo, "commit", "-qm", "eins")
    _verwerfen_git(repo, "branch", "other")
    return repo


def _verwerfen_git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          stdin=subprocess.DEVNULL, capture_output=True, timeout=30)


def test_verwerfen_rot_und_gruen(tmp_path):
    repo = _verwerfen_repo(tmp_path)
    assert _adapter("git reset --hard", repo) == b""
    (repo / "f").write_text("zwei\n", encoding="utf-8")
    _verwerfen_git(repo, "add", "f")  # restore --staged muss eine echte Vormerkung freigeben.
    obj = json.loads(_adapter("git reset --hard", repo))
    assert obj["decision"] == "block"
    from scripts.hooks.checks.git_verwerfen import verwerfen_grund
    shell = "powershell" if sys.platform == "win32" else "bash"
    assert obj["reason"] == verwerfen_grund("git reset --hard", str(repo), shell)
    assert "git stash" not in obj["reason"]
    for command in ("git restore --staged f", "git switch other"):
        assert _adapter(command, repo) == b""
    # Wörtlicher Ordner und Host-Grammatik, obwohl die Nutzlast stets Bash meldet.
    cd = "Set-Location" if sys.platform == "win32" else "cd"
    obj = json.loads(_adapter(f'{cd} "{repo.as_posix()}"; git reset --hard', tmp_path))
    assert obj["decision"] == "block"
    wt = tmp_path / "wt"
    _verwerfen_git(repo, "worktree", "add", "-qb", "wt", str(wt))
    command = f'git worktree remove -f "{wt.as_posix()}"'
    assert _adapter(command, repo) == b""
    (wt / "f").write_text("ungesichert\n", encoding="utf-8")
    assert json.loads(_adapter(command, repo))["decision"] == "block"
    assert (repo / "f").read_text(encoding="utf-8") == "zwei\n"
    assert _verwerfen_git(repo, "diff", "--cached", "--name-only").stdout.strip() == b"f"


@pytest.mark.parametrize("fehler", ["laden", "lauf"])
@pytest.mark.parametrize("mit_ort", [False, True])
def test_verwerfen_ausfall_laut(tmp_path, fehler, mit_ort):
    # Import-/Lauffehler an der Kern-Grenze; kein Ersatz fuer die Verlustpruefung.
    code = '''import builtins, importlib.util, sys, types
original = builtins.__import__
def kaputt(*a, **kw):
    raise RuntimeError("synthetischer Ausfall")
def laden(name, *a, **kw):
    if name == "checks.git_verwerfen":
        if sys.argv[2] == "laden":
            raise ImportError("synthetischer Ausfall")
        return types.SimpleNamespace(verwerfen_grund=kaputt)
    return original(name, *a, **kw)
builtins.__import__ = laden
spec = importlib.util.spec_from_file_location("codex_probe", sys.argv[1])
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
if sys.argv[3] == "mit-ort":
    mod._orte_hinweis = lambda *a, **kw: "Orts-Test"
sys.exit(mod.main())
'''
    for command in ("git reset --hard", "git status", "git stash"):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(tmp_path)}
        p = subprocess.run([sys.executable, "-c", code, str(ADAPTER), fehler,
                            "mit-ort" if mit_ort else "ohne-ort"], check=False,
                           input=json.dumps(payload).encode(), capture_output=True, timeout=60)
        assert p.returncode == 0, p.stderr
        if command == "git reset --hard":
            obj = json.loads(p.stdout)  # genau EIN Objekt, kein angehaengtes Hinweis-JSON
            assert "decision" not in obj
            text = obj["hookSpecificOutput"]["additionalContext"]
            assert "Verwerfen-Pruefung ausgefallen" in text
            assert ("Orts-Test" in text) is mit_ort
        elif command == "git status":
            if mit_ort:
                assert json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"] == "Orts-Test"
            else:
                assert p.stdout == b""  # kein Vorfilter-Treffer -> kein Laden, kein Hinweis
        else:
            assert json.loads(p.stdout)["decision"] == "block"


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
    # AB-1: Kommentar kommt ueber die Standard-Eingabe; die Spur haelt ihn wie bisher hinter `--body`.
    spur = sys.argv[1:]
    if spur[-2:] == ["--body-file", "-"]:
        spur[-2:] = ["--body", sys.stdin.buffer.read().decode("utf-8")]
    zeile_anhaengen(sys.argv[0] + ".spur", json.dumps(spur))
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
