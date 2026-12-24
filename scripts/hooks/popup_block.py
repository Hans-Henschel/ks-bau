#!/usr/bin/env python3
"""W-NEU-POPUP-BLOCK-1 - Harness-Popup-Waechter (Claude Code PreToolUse).

Blockiert AskUserQuestion, TaskCreate, TaskUpdate und RemoteTrigger anhand des
Tool-Namens. Klaerungen gehoeren in den Hauptchat, Funde in Text statt Pop-up.
Matcher in .claude/settings.json und BLOCKSET enthalten dieselben vier Namen.
Eigene Laeufe (TaskGet/TaskList/TaskOutput/TaskStop) bleiben frei.
Wecker frei seit #5409: ScheduleWakeup und CronCreate/CronDelete/CronList,
mit konkretem Anlass und mit Ende; sie wecken nur denselben Chat.
Der Orca-fremde spawn_task-Name bleibt nur im Regeltext verboten (E7.11j).

FAIL-OPEN: ein eigener Fehler (JSON, Feld, Exception) endet mit Exit 0 und
leerem stdout. Nur ein positiv erkannter gesperrter Tool-Name ergibt Exit 2.
Effektivitaets-Nachweis: tests/test_popup_block.py.
"""
import json
import sys

# Kanonische Sperr-Liste. Aenderung hier -> Matcher in .claude/settings.json nachziehen
# (test_popup_block.py::test_settings_matcher_deckt_blockset friert die Deckung ein).
BLOCKSET = frozenset({
    "AskUserQuestion",
    "TaskCreate", "TaskUpdate",
    "RemoteTrigger",
})

_MSG = (
    "W-NEU-POPUP-BLOCK-1: Harness-Popup/-Chip `%s` -> BLOCKIERT.\n"
    "KS-Regel (AGENTS.md, Abschnitt Claude Code: 'Keine Harness-Pop-ups' + Disziplin-Punkt 2 'kein Popup'):\n"
    "  * Klaerung/Frage -> am Stopp als HAUPTCHAT-TEXT (Ja/Nein-Vorschlag fuer den naechsten Schritt; bei Entscheidung Optionen 2-4, Empfehlung markiert und immer auf Platz 1); ausserhalb des Stopps als Text-Zeile ohne Options-Block.\n"
    "  * Out-of-scope-Fund -> als TEXT melden (kein Chip).\n"
    "  * TaskCreate, TaskUpdate und RemoteTrigger sind im KS-Kern\n"
    "    verboten. Eigene Laeufe darfst Du lesen und beenden (TaskGet/TaskList/TaskOutput/TaskStop).\n"
    "  * Wecker frei seit #5409 (ScheduleWakeup, CronCreate/CronDelete/CronList), mit konkretem Anlass\n"
    "    und mit Ende: einmalig oder wiederkehrend bis zur benannten Loesch-Bedingung. Nur derselbe Chat,\n"
    "    keine neue Sitzung und kein Ticket.\n"
)


def main():
    try:
        # Claude Code liefert UTF-8; `sys.stdin.read()` nutzt unter Windows die Konsolen-Kodierung (cp1252)
        # und macht aus dem Trenner "·" ein "Â·" (#2124). Bytes lesen, selbst dekodieren.
        # errors="replace": ein Dekodier-Fehler wirft nicht; eigener Fehler bleibt fail-open.
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        data = json.loads(raw) if raw.strip() else {}
        tool = data.get("tool_name") or ""
        if tool in BLOCKSET:
            sys.stderr.write(_MSG % tool)
            return 2
        return 0
    except Exception:
        return 0  # FAIL-OPEN: niemals wegen eigenem Fehler blockieren


if __name__ == "__main__":
    sys.exit(main())
