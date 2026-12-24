#!/bin/sh
# W-NEU-POPUP-BLOCK-1 - Anlasser fuer den Harness-Popup-Waechter (Claude Code PreToolUse).
# Matcher (settings.json): AskUserQuestion/TaskCreate/TaskUpdate/RemoteTrigger.
# Wecker frei seit #5409, mit Anlass und Ende. E7.11j: der Orca-fremde ccd_session-Chip-Name ist
# aus dem Block-Set entfernt; sein Verbot lebt nur im Regeltext. 1:1-Muster von stash_block.sh:
# FAIL-OPEN (ein eigener Fehler darf NIE blockieren); nur exit 2 (Popup-Tool erkannt)
# wird durchgereicht, alles andere -> exit 0. Python robust aufgeloest (Sandbox hat
# evtl. kein 'python3'). ROOT wie beim Stash-Hook: CLAUDE_PROJECT_DIR ZUERST
# (von Claude Code gesetzt, verlaesslich), git rev-parse nur als Fallback.
ROOT="${CLAUDE_PROJECT_DIR:-}"
if [ -z "$ROOT" ]; then
    ROOT="$(git rev-parse --show-toplevel 2>/dev/null)"
fi
if [ -z "$ROOT" ]; then
    ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/../.." 2>/dev/null && pwd)"
fi
SCRIPT="$ROOT/scripts/hooks/popup_block.py"
[ -f "$SCRIPT" ] || exit 0   # fail-open: Waechter nicht gefunden -> durchlassen
PYBIN=""
for cand in python3 python py; do
    if command -v "$cand" >/dev/null 2>&1; then PYBIN="$cand"; break; fi
done
[ -n "$PYBIN" ] || exit 0     # fail-open: kein Python -> durchlassen
"$PYBIN" "$SCRIPT"
[ $? -eq 2 ] && exit 2
exit 0
