#!/bin/sh
# W13-B3: gesunder Pruefkern endet immer mit 0 (auch bei einem Form-/Freigabe-Hinweis).
# Ein eigener Ausfall laesst laut durch: Teil-stdout verwerfen, stderr durchreichen.
# Gesund: ein Python-Start plus cat. Exit 49/126/127: naechster Kandidat.
# Root-Suche unveraendert; der gemeinsame Melder liegt neben dieser Huelle.
# Codex uebergibt unter Windows str(Path): Backslashes ohne PATH normalisieren.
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
SCRIPT="$ROOT/scripts/hooks/helferstart_erinnerung.py"
WAECHTER=helferstart_erinnerung
case "${1:-}" in
    claude|codex) W="$1"; shift; set -- --werkzeug "$W" "$@" ;;
esac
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
            AUS="$(printf '%s' "$EINGABE" | "$PYBIN" "$SCRIPT" "$@")"; RC=$?
            case "$RC" in
                0) [ -z "$AUS" ] || printf '%s\n' "$AUS"; exit 0 ;;
                49|126|127) continue ;;
                *) break ;;
            esac
        fi
    done
fi
if [ "$EINGABE_RC" != 0 ]; then
    printf '%s\n' '[helferstart_erinnerung.sh] Eingabe nicht lesbar' >&2
elif [ ! -f "$SCRIPT" ]; then
    printf '[helferstart_erinnerung.sh] Pruefkern nicht gefunden: %s\n' "$SCRIPT" >&2
elif [ -z "$PYBIN" ]; then
    printf '%s\n' '[helferstart_erinnerung.sh] kein Python gefunden' >&2
else
    printf '[helferstart_erinnerung.sh] Python-Code %s\n' "$RC" >&2
fi
MELDUNG="$(. "$SCRIPT_DIR/ausfall_melden.sh" 2>/dev/null && ausfall_melden)"
if [ -n "$MELDUNG" ]; then
    printf '%s\n' "$MELDUNG"
else
    # Letzte Systemgrenze: feste, nutzlastfreie Meldung, auch ohne Melder/PATH.
    TEXT='helferstart_erinnerung ausgefallen: Ausfall-Melder fehlt, Schutz ungeprueft. Helfer startet; Waechter reparieren und erneut pruefen.'
    printf '{"systemMessage":"%s","hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"%s"}}\n' "$TEXT" "$TEXT"
fi
exit 0
