"""Effektivitaets-Test — W-NEU-POPUP-BLOCK-1 (Harness-Popup-Waechter).

Beweist die Sperr-LOGIK (nicht die Harness-Verdrahtung, die kann nur Claude Code
selbst ausloesen): der Waechter weist jeden Popup-/Chip-Tool-Namen mit exit 2 ab,
laesst alles andere durch (exit 0) und faellt bei kaputtem Input fail-open (exit 0).
Zusaetzlich: die settings.json-Matcher-Liste deckt das BLOCKSET wirklich ab — sonst
feuert der Hook fuer ein Tool gar nicht erst (stille Luecke = auch falsch-gruen).
"""
import io
import json
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_HOOKS = os.path.join(os.path.dirname(_HERE), "scripts", "hooks")
if _HOOKS not in sys.path:
    sys.path.insert(0, _HOOKS)

import pytest  # noqa: E402
import popup_block as pb  # noqa: E402
from scripts.start_hilfe import verborgen_kwargs  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="der Kindprozess-Test prueft UTF-8-stdin ohne PYTHONUTF8 an der echten Prozessgrenze",
    zustaendig="#5409",
)


def _run(payload, monkeypatch):
    """Waechter mit einem stdin-JSON laufen lassen; Rueckgabe = exit-Code."""
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(payload.encode("utf-8")), encoding="utf-8"))
    return pb.main()


def test_jedes_popup_tool_blockt(monkeypatch):
    for tool in sorted(pb.BLOCKSET):
        code = _run(json.dumps({"tool_name": tool, "tool_input": {}}), monkeypatch)
        assert code == 2, f"Popup-Tool {tool} wurde NICHT blockiert (exit {code})"


def test_askuserquestion_blockt_konkret(monkeypatch):
    # Die von Hans benannte Kern-Nervquelle explizit eingefroren.
    assert "AskUserQuestion" in pb.BLOCKSET
    assert _run(json.dumps({"tool_name": "AskUserQuestion"}), monkeypatch) == 2


@pytest.mark.parametrize("tool", ["ScheduleWakeup", "CronCreate", "CronDelete", "CronList"])
def test_wecker_sind_frei(tool, monkeypatch):
    """#5409: kein Ordner-/Zeitplan-Beleg noetig, auch kein Matcher fuer Wecker."""
    settings_path = os.path.join(os.path.dirname(_HERE), ".claude", "settings.json")
    with open(settings_path, encoding="utf-8") as fh:
        settings = json.load(fh)
    matcher = [entry["matcher"] for entry in settings["hooks"]["PreToolUse"]
               if any("popup_block.sh" in h.get("command", "") for h in entry["hooks"])]
    assert len(matcher) == 1
    assert _run(json.dumps({"tool_name": tool}), monkeypatch) == 0
    assert re.fullmatch(matcher[0], tool) is None


def test_spawn_task_durchgelassen(monkeypatch):
    """Verbot lebt im Regeltext, nicht im Wächter (E7.11j)."""
    assert "mcp__ccd_session__spawn_task" not in pb.BLOCKSET
    assert _run(json.dumps({"tool_name": "mcp__ccd_session__spawn_task", "tool_input": {}}),
                monkeypatch) == 0


def test_erlaubte_tools_durchgelassen(monkeypatch):
    # Alltags-Tools duerfen NIE blockiert werden (auch Geschwister der ccd_session-Familie).
    for tool in ("Read", "Bash", "Edit", "Write", "Grep",
                 "mcp__ccd_session__mark_chapter", "mcp__ccd_session__dismiss_task"):
        assert _run(json.dumps({"tool_name": tool}), monkeypatch) == 0, \
            f"{tool} faelschlich blockiert"


def test_fail_open_bei_kaputtem_input(monkeypatch):
    # FAIL-OPEN-Doktrin: kaputtes/leeres JSON, fehlendes Feld -> durchlassen (exit 0).
    assert _run("das ist kein json {{{", monkeypatch) == 0
    assert _run("", monkeypatch) == 0
    assert _run(json.dumps({}), monkeypatch) == 0
    assert _run(json.dumps({"tool_name": None}), monkeypatch) == 0


def test_settings_matcher_deckt_blockset():
    """Kein Drift: der Matcher in .claude/settings.json muss JEDEN BLOCKSET-Namen
    treffen — sonst erreicht der Tool-Call den Waechter gar nicht (stille Luecke)."""
    settings_path = os.path.join(os.path.dirname(_HERE), ".claude", "settings.json")
    with open(settings_path, encoding="utf-8") as fh:
        settings = json.load(fh)
    matcher = None
    for entry in settings.get("hooks", {}).get("PreToolUse", []):
        cmds = " ".join(h.get("command", "") for h in entry.get("hooks", []))
        if "popup_block.sh" in cmds:
            matcher = entry.get("matcher")
            break
    assert matcher, "Popup-Block-Hook nicht in .claude/settings.json registriert"
    pattern = re.compile(matcher)
    for tool in pb.BLOCKSET:
        assert pattern.fullmatch(tool), \
            f"settings-Matcher deckt {tool} nicht ab (Hook feuert nicht) -> Drift"


# ---------------------------------------------------------------- W-SPERRABRISS-E4 Teil a: Popup-Freigabe (umgezogen aus test_sperrabriss_e4.py)

def _popup(tool, monkeypatch):
    return _run(json.dumps({"tool_name": tool, "tool_input": {}}), monkeypatch)


@pytest.mark.parametrize("tool", ["TaskStop", "TaskOutput", "TaskList", "TaskGet"])
def test_eigene_laeufe_aufraeumen_ist_frei(tool, monkeypatch):
    assert _popup(tool, monkeypatch) == 0


@pytest.mark.parametrize("tool", ["TaskCreate", "TaskUpdate", "AskUserQuestion",
                                  "RemoteTrigger"])
def test_popup_und_fremd_task_bleiben_gesperrt(tool, monkeypatch):
    assert _popup(tool, monkeypatch) == 2


def _anleitung_wecker_paare(plan, gruppe, erneuern=False):
    """(Takt, Text)-Paare aller CronCreate-Zeilen aus `worker_tafel.anleitung`."""
    import worker_tafel
    paare = []
    for zeile in worker_tafel.anleitung(plan, gruppe, erneuern=erneuern).splitlines():
        if zeile.startswith("CronCreate:"):
            treffer = re.search(r"Zeitplan `([^`]+)`, Text `([^`]+)`", zeile)
            assert treffer, zeile
            paare.append((treffer.group(1), treffer.group(2)))
    return paare


def test_fehler_ausserhalb_des_cron_zweigs_bleibt_fail_open(monkeypatch):
    """Unveraendert: eigener Fehler bei allen anderen Eingaben -> Exit 0."""
    assert _run(json.dumps({"tool_name": ["unhashbar"], "tool_input": {}}), monkeypatch) == 0
    assert _run("{kaputt", monkeypatch) == 0
    assert _run(json.dumps([1, 2]), monkeypatch) == 0
    assert _run(json.dumps({"tool_name": "Read", "tool_input": None}), monkeypatch) == 0


def test_kindprozess_utf8_eingabe_ohne_pythonutf8():
    """#5409: kleiner echter Prozess, UTF-8 mit Mittelpunkt, ohne Werkstatt-Zeitplan."""
    import subprocess
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
    hook = os.path.join(_HOOKS, "popup_block.py")
    for tool, erwartet in (("AskUserQuestion", 2), ("CronCreate", 0)):
        eingabe = json.dumps({"tool_name": tool, "tool_input": {"prompt": "Wecker · Test"}},
                             ensure_ascii=False).encode("utf-8")
        # 30 s wie Stop-Hook-Tests: nur Haengerschutz des direkten Testprozesses (H6).
        p = subprocess.run([sys.executable, hook], input=eingabe, env=env,
                           capture_output=True, timeout=30, **verborgen_kwargs())
        assert p.returncode == erwartet, p.stderr
        assert p.stdout == b""
