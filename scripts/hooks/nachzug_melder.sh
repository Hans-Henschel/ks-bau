#!/bin/sh
# SYS-NACHZUG-02 - Anlasser fuer UserPromptSubmit, Stop, SessionStart und PreToolUse (Chef und Mini).
# FAIL-OPEN wie selbstlauf_melder.sh: ein eigener Fehler darf NIE stoeren, hier endet IMMER exit 0.
# Argumente (--stop, --abruf, --zug, --start, --werkzeug) gehen an scripts/nachzug.py; stdin (Hook-Eingabe) bleibt
# unberuehrt. Selbsttest: tests/test_nachzug.py
# Projektordner OHNE Git bestimmen: eine Ticket-Sitzung zahlt kein Git (Rolle und Stumm-Marke prueft nachzug.py
# vor jedem Git-Aufruf).
ROOT="${CLAUDE_PROJECT_DIR:-$(CDPATH= cd -- "$(dirname -- "$0")/../.." 2>/dev/null && pwd)}"
SCRIPT="$ROOT/scripts/nachzug.py"
[ -f "$SCRIPT" ] || exit 0   # fail-open: Skript nicht gefunden -> stumm durchlassen
PYBIN=""
for cand in python3 python py; do
    if command -v "$cand" >/dev/null 2>&1; then PYBIN="$cand"; break; fi
done
[ -n "$PYBIN" ] || exit 0     # fail-open: kein Python -> stumm durchlassen
"$PYBIN" "$SCRIPT" "$@"
exit 0
