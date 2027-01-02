#!/usr/bin/env python3
"""W-NEU-POPUP-BLOCK-1: PreToolUse-Hinweis fuer Pop-ups, Sperre fuer RemoteTrigger.

Hans 2026-12-29 (H8/H9): AskUserQuestion/TaskCreate/TaskUpdate melden nur.
Matcher in settings.json erreicht weiterhin alle vier Namen. Eigene Laeufe,
Wecker (#5409) und andere Werkzeuge bleiben frei und stumm.
HF17: eigener Eingabe-/Lauffehler laesst laut durch (ASCII-JSON, Exit 0).
Eine echte Sperre liefert Exit 2, stderr-Grund und identisches deny-JSON als
Beleg fuer die Huelle; Python allein kann ebenfalls mit Exit 2 ausfallen.
"""
import json
import sys

BLOCKSET = frozenset({"RemoteTrigger"})
POPUPSET = frozenset({"AskUserQuestion", "TaskCreate", "TaskUpdate"})
_MSG = (
    "W-NEU-POPUP-BLOCK-1: `RemoteTrigger` -> BLOCKIERT. "
    "RemoteTrigger startet fremde Laeufe; Sessions startet nur Hans.\n"
)


def _hinweis(text):
    sys.stdout.write(json.dumps({"systemMessage": text, "hookSpecificOutput": {
        "hookEventName": "PreToolUse", "additionalContext": text}}, ensure_ascii=True) + "\n")


def main():
    try:
        # Externe Hook-Eingabe ist UTF-8, unabhaengig von Windows cp1252.
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise TypeError("Hook-Eingabe ist kein Objekt")
        tool = data["tool_name"]
        if not isinstance(tool, str):
            raise TypeError("Werkzeugname ist kein String")
        if not tool or tool.strip() != tool:
            raise ValueError("Werkzeugname ist leer oder hat Randleerraum")
        if tool in BLOCKSET:
            sys.stderr.write(_MSG)
            sys.stdout.write(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": _MSG}}, ensure_ascii=True) + "\n")
            return 2
        if tool in POPUPSET:
            _hinweis("W-NEU-POPUP-BLOCK-1: `%s` laeuft durch. Gewuenschter Weg: "
                     "Fragen als Text im Hauptchat, Funde als Text, keine Aufgaben-Chips." % tool)
        return 0
    except Exception as exc:  # Hook-Systemgrenze; niemals Nutzlast/Exception-Text ausgeben.
        typ = type(exc).__name__
        try:
            sys.stderr.write("[popup_block.py] eigener Ausfall: %s\n" % typ)
        except Exception:
            pass  # Auch defektes stderr darf den lauten stdout-Weg nicht verhindern.
        _hinweis("popup_block ausgefallen: %s. Pop-up-Hinweis und Sperre von RemoteTrigger "
                 "blieben ungeprueft. Aufruf laeuft durch; Waechter reparieren." % typ)
        return 0


if __name__ == "__main__":
    sys.exit(main())
