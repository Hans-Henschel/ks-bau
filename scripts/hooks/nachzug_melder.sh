#!/bin/sh
# SYS-NACHZUG-02 - Anlasser fuer UserPromptSubmit, Stop, SessionStart und PreToolUse (Chef und Mini).
# FAIL-OPEN wie selbstlauf_melder.sh: ein eigener Fehler darf NIE stoeren, hier endet IMMER exit 0.
# --bericht meldet eigene Start-/Python-Fehler laut (W13-B2 HF34); andere Aufrufe unveraendert.
BERICHT=0
for arg in "$@"; do
    [ "$arg" = '--bericht' ] && BERICHT=1
done
warnen() {
    if [ "$BERICHT" -eq 1 ]; then
        WARN_TEXT='Nachzug-Bericht: Pruefung nicht gelaufen (Python oder Skript fehlt oder brach ab)'
        printf '{"systemMessage":"%s"}\n' "$WARN_TEXT"
        printf '%s\n' "$WARN_TEXT" >&2
    fi
    exit 0
}
# Argumente (--stop, --abruf, --zug, --start, --werkzeug) gehen an scripts/nachzug.py; stdin (Hook-Eingabe) bleibt
# unberuehrt. Selbsttest: tests/test_nachzug.py
# Projektordner OHNE Git bestimmen: eine Ticket-Sitzung zahlt kein Git (Rolle und Stumm-Marke prueft nachzug.py
# vor jedem Git-Aufruf).
ROOT="${CLAUDE_PROJECT_DIR:-$(CDPATH= cd -- "$(dirname -- "$0")/../.." 2>/dev/null && pwd)}"
SCRIPT="$ROOT/scripts/nachzug.py"
[ -f "$SCRIPT" ] || warnen
PYBIN=""
for cand in python3 python py; do
    if command -v "$cand" >/dev/null 2>&1; then PYBIN="$cand"; break; fi
done
[ -n "$PYBIN" ] || warnen
kern() {
    "$PYBIN" "$SCRIPT" "$@"
}
if [ "$BERICHT" -eq 1 ]; then
    AUS="$(kern "$@")"
    RC=$?
    [ "$RC" -eq 0 ] || warnen
    [ -n "$AUS" ] && printf '%s\n' "$AUS"
else
    kern "$@"
fi
exit 0
