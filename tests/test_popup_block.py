"""Effektivitaets-Test — W-NEU-POPUP-BLOCK-1 (Harness-Popup-Waechter).

Beweist die Hinweis-/Sperr-LOGIK (nicht die Harness-Verdrahtung): H8 meldet
Pop-ups laut mit Exit 0, H9 sperrt RemoteTrigger mit Exit 2; kaputter Input
laeuft seit HF17 laut durch. Wecker und eigene Laeufe bleiben frei und stumm.
Zusaetzlich: die settings.json-Matcher-Liste deckt alle vier Namen ab — sonst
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


def test_fremdstart_werkzeuge_im_blockset_bleiben_gesperrt(monkeypatch):
    for tool in sorted(pb.BLOCKSET):
        code = _run(json.dumps({"tool_name": tool, "tool_input": {}}), monkeypatch)
        assert code == 2, f"Fremdstart-Werkzeug {tool} wurde NICHT blockiert (exit {code})"


def test_askuserquestion_meldet_konkret(monkeypatch, capsys):
    # V7: Hans 2026-12-29 H8: Meldung statt Sperre, Verbot bleibt Regeltext.
    assert "AskUserQuestion" not in pb.BLOCKSET
    assert _run(json.dumps({"tool_name": "AskUserQuestion"}), monkeypatch) == 0
    assert "AskUserQuestion" in capsys.readouterr().out


@pytest.mark.parametrize("tool", ["AskUserQuestion", "TaskCreate", "TaskUpdate"])
def test_popup_namen_melden_und_laufen_durch(tool, monkeypatch, capsys):
    # Verify RED: bisher Exit 2 statt lauter Durchlass (Hans 2026-12-29 H8).
    assert _run(json.dumps({"tool_name": tool}), monkeypatch) == 0
    out = capsys.readouterr()
    assert out.err == "" and len(out.out.splitlines()) == 1 and out.out.isascii()
    obj = json.loads(out.out)
    h = obj["hookSpecificOutput"]
    assert h["hookEventName"] == "PreToolUse" and "permissionDecision" not in h
    assert obj["systemMessage"] == h["additionalContext"]
    for wort in (tool, "laeuft durch", "Hauptchat", "Funde", "keine Aufgaben-Chips"):
        assert wort in obj["systemMessage"]


@pytest.mark.parametrize("payload", ["", "{GEHEIM", "[]", "null", "{}",
                                    '{"tool_name":null}', '{"tool_name":[]}',
                                    '{"tool_name":42}', '{"tool_name":""}',
                                    '{"tool_name":"   "}'])
def test_eigener_ausfall_ist_laut_und_laesst_durch(payload, monkeypatch, capsys):
    # Verify RED HF17: leere/ungueltige Eingabe wurde bisher still durchgelassen.
    assert _run(payload, monkeypatch) == 0
    out = capsys.readouterr()
    assert len(out.out.splitlines()) == 1 and out.out.isascii()
    obj = json.loads(out.out)
    h = obj["hookSpecificOutput"]
    assert h["hookEventName"] == "PreToolUse" and "permissionDecision" not in h
    assert obj["systemMessage"] == h["additionalContext"]
    assert " ausgefallen: " in obj["systemMessage"] and "laeuft durch" in obj["systemMessage"]
    assert "GEHEIM" not in out.out and "tool_name" not in out.out
    assert out.err


@pytest.mark.parametrize("fall", ["lesen", "dekodieren", "ausnahme"])
def test_eigener_ausfall_systemgrenze(fall, monkeypatch, capsys):
    # Verify RED HF17: auch echte Lesefehler/Exceptions waren still; kein Nutzlast-Log.
    if fall == "lesen":
        class Defekt:
            def read(self):
                raise OSError("GEHEIM")
        monkeypatch.setattr(sys, "stdin", type("Eingabe", (), {"buffer": Defekt()})())
    else:
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(
            b'\xff' if fall == "dekodieren" else b'{"tool_name":"Read"}')))
        if fall == "ausnahme":
            def defekt(*args):
                raise RuntimeError("GEHEIM")
            monkeypatch.setattr(pb.json, "loads", defekt)
    assert pb.main() == 0
    out = capsys.readouterr()
    assert out.out.isascii() and len(out.out.splitlines()) == 1
    # json.loads ist im Ausnahme-Fall absichtlich gestoert: Patch vor Auswertung loesen.
    monkeypatch.undo()
    obj = json.loads(out.out)
    h = obj["hookSpecificOutput"]
    assert h["hookEventName"] == "PreToolUse" and "permissionDecision" not in h
    assert obj["systemMessage"] == h["additionalContext"]
    assert " ausgefallen: " in out.out and "laeuft durch" in out.out and out.err
    assert "GEHEIM" not in out.out + out.err


@pytest.mark.parametrize("tool", ["ScheduleWakeup", "CronCreate", "CronDelete", "CronList"])
def test_wecker_sind_frei(tool, monkeypatch, capsys):
    """#5409: kein Ordner-/Zeitplan-Beleg noetig, auch kein Matcher fuer Wecker."""
    settings_path = os.path.join(os.path.dirname(_HERE), ".claude", "settings.json")
    with open(settings_path, encoding="utf-8") as fh:
        settings = json.load(fh)
    matcher = [entry["matcher"] for entry in settings["hooks"]["PreToolUse"]
               if any("popup_block.sh" in h.get("command", "") for h in entry["hooks"])]
    assert len(matcher) == 1
    assert _run(json.dumps({"tool_name": tool}), monkeypatch) == 0
    assert re.fullmatch(matcher[0], tool) is None
    assert capsys.readouterr() == ("", "")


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


def test_ungueltiges_byte_hebt_sperre_nicht_auf(monkeypatch, capsys):
    # Verify RED: striktes UTF-8-Dekodieren liess RemoteTrigger bei kaputtem
    # Byte im Auftrag als eigenen Ausfall durch; der Werkzeugname ist lesbar.
    raw = b'{"tool_name":"RemoteTrigger","tool_input":{"prompt":"GEHEIM\xff"}}'
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw)))
    assert pb.main() == 2
    out = capsys.readouterr()
    assert len(out.out.splitlines()) == 1 and out.out.isascii()
    h = json.loads(out.out)["hookSpecificOutput"]
    assert h["hookEventName"] == "PreToolUse" and h["permissionDecision"] == "deny"
    assert h["permissionDecisionReason"] == out.err
    assert "RemoteTrigger" in out.err and "GEHEIM" not in out.out + out.err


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
    # V7: H8 wird Hinweis; Matcher muss weiterhin alle vier Namen erreichen.
    for tool in ("AskUserQuestion", "TaskCreate", "TaskUpdate", "RemoteTrigger"):
        assert pattern.fullmatch(tool), \
            f"settings-Matcher deckt {tool} nicht ab (Hook feuert nicht) -> Drift"


# ---------------------------------------------------------------- W-SPERRABRISS-E4 Teil a: Popup-Freigabe (umgezogen aus test_sperrabriss_e4.py)

def _popup(tool, monkeypatch):
    return _run(json.dumps({"tool_name": tool, "tool_input": {}}), monkeypatch)


@pytest.mark.parametrize("tool", ["TaskStop", "TaskOutput", "TaskList", "TaskGet"])
def test_eigene_laeufe_aufraeumen_ist_frei(tool, monkeypatch, capsys):
    assert _popup(tool, monkeypatch) == 0
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("tool", ["TaskCreate", "TaskUpdate", "AskUserQuestion",
                                  "RemoteTrigger"])
def test_popups_melden_nur_remote_trigger_bleibt_gesperrt(tool, monkeypatch, capsys):
    # V7: Hans 2026-12-29: nur H9 bleibt Sperre, H8 muss laut durchlaufen.
    assert _popup(tool, monkeypatch) == (2 if tool == "RemoteTrigger" else 0)
    out = capsys.readouterr()
    assert tool in (out.err if tool == "RemoteTrigger" else out.out)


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
    # HF17/H8: Ausgabe muss auch unter cp1252 ASCII-sicher sein.
    env["PYTHONIOENCODING"] = "cp1252"
    hook = os.path.join(_HOOKS, "popup_block.py")
    # V7: H8 meldet seit Hans' Entscheid; UTF-8-Grenze bleibt geprueft.
    for tool, erwartet in (("AskUserQuestion", 0), ("CronCreate", 0)):
        eingabe = json.dumps({"tool_name": tool, "tool_input": {"prompt": "Wecker · Test"}},
                             ensure_ascii=False).encode("utf-8")
        # 30 s wie Stop-Hook-Tests: nur Haengerschutz des direkten Testprozesses (H6).
        p = subprocess.run([sys.executable, hook], input=eingabe, env=env,
                           capture_output=True, timeout=30, **verborgen_kwargs())
        assert p.returncode == erwartet, p.stderr
        if tool == "CronCreate":
            assert p.stdout == b""
        else:
            assert p.stdout.isascii()
            obj = json.loads(p.stdout)
            assert obj["systemMessage"] == obj["hookSpecificOutput"]["additionalContext"]
