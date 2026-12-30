#!/bin/sh
# W13-B3 H8/H9: Pop-ups melden, nur belegtes RemoteTrigger-Urteil sperrt mit Exit 2.
# HF18: Teil-stdout bei Ausfall verwerfen, stderr durchreichen, laut durchlassen.
# Gesund: ein Python-Start plus cat. Exit 49/126/127: naechster Kandidat.
# ROOT wie bisher; gemeinsamer Melder neben der Huelle, auch bei Backslash-Pfad.
SCRIPT_PFAD=""
REST_PFAD=$0
while :; do
    case "$REST_PFAD" in
        *\\*) SCRIPT_PFAD="$SCRIPT_PFAD${REST_PFAD%%\\*}/"; REST_PFAD=${REST_PFAD#*\\} ;;
        *) SCRIPT_PFAD="$SCRIPT_PFAD$REST_PFAD"; break ;;
    esac
done
case "$SCRIPT_PFAD" in
    */*) SCRIPT_DIR=${SCRIPT_PFAD%/*} ;;
    *) SCRIPT_DIR=. ;;
esac
ROOT="${CLAUDE_PROJECT_DIR:-}"
if [ -z "$ROOT" ]; then
    ROOT="$(git rev-parse --show-toplevel 2>/dev/null)"
fi
if [ -z "$ROOT" ]; then
    ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/../.." 2>/dev/null && pwd)"
fi
SCRIPT="$ROOT/scripts/hooks/popup_block.py"
WAECHTER=popup_block
EINGABE_RC=0
if command -v cat >/dev/null 2>&1; then
    EINGABE="$(cat)" || EINGABE_RC=$?
else
    EINGABE="$(while IFS= read -r ZEILE || [ -n "$ZEILE" ]; do printf '%s\n' "$ZEILE"; done)" || EINGABE_RC=$?
fi
RC=127
PYBIN=""
if [ "$EINGABE_RC" = 0 ] && [ -f "$SCRIPT" ]; then
    for cand in python3 python py; do
        if command -v "$cand" >/dev/null 2>&1; then
            PYBIN=$cand
            AUS="$(printf '%s' "$EINGABE" | "$PYBIN" "$SCRIPT")"; RC=$?
            case "$RC" in
                0) [ -z "$AUS" ] || printf '%s\n' "$AUS"; exit 0 ;;
                2)
                    # Nur das vollstaendige kanonische Sperr-JSON belegt H9.
                    # Exit 2 mit beliebigem/Teil-stdout ist ein eigener Ausfall.
                    SPERRBELEG='{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "W-NEU-POPUP-BLOCK-1: `RemoteTrigger` -> BLOCKIERT. RemoteTrigger startet fremde Laeufe; Sessions startet nur Hans.\n"}}'
                    if [ "$AUS" = "$SPERRBELEG" ]; then printf '%s\n' "$AUS"; exit 2; fi
                    break ;;
                49|126|127) continue ;;
                *) break ;;
            esac
        fi
    done
fi
if [ "$EINGABE_RC" != 0 ]; then
    printf '%s\n' '[popup_block.sh] Eingabe nicht lesbar' >&2
elif [ ! -f "$SCRIPT" ]; then
    printf '[popup_block.sh] Pruefkern nicht gefunden: %s\n' "$SCRIPT" >&2
elif [ -z "$PYBIN" ]; then
    printf '%s\n' '[popup_block.sh] kein Python gefunden' >&2
else
    printf '[popup_block.sh] Python-Code %s\n' "$RC" >&2
fi
MELDUNG="$(. "$SCRIPT_DIR/ausfall_melden.sh" 2>/dev/null && ausfall_melden)"
if [ -n "$MELDUNG" ]; then
    printf '%s\n' "$MELDUNG"
else
    # Letzte Systemgrenze: feste, nutzlastfreie Meldung, auch ohne Melder/PATH.
    TEXT='popup_block ausgefallen: Ausfall-Melder fehlt. Pop-up-Hinweis und Sperre von RemoteTrigger blieben ungeprueft. Aufruf laeuft durch; Waechter reparieren und erneut pruefen.'
    printf '{"systemMessage":"%s","hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"%s"}}\n' "$TEXT" "$TEXT"
fi
exit 0
