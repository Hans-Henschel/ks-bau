#!/bin/sh
# W-B (#5428) - Anlasser fuer den Orts-Start-Text (SessionStart/SubagentStart).
# FAIL-OPEN: ein eigener Fehler darf NIE stoeren, hier endet IMMER exit 0.
# stdin (Hook-Eingabe) bleibt unberuehrt; die Ausgabe kommt nur aus dem Python-Teil.
# Selbsttest: tests/test_ort_waechter.py
ROOT="${CLAUDE_PROJECT_DIR:-$(CDPATH= cd -- "$(dirname -- "$0")/../.." 2>/dev/null && pwd)}"
SCRIPT="$ROOT/scripts/hooks/orte_start.py"
[ -f "$SCRIPT" ] || exit 0   # fail-open: Melder nicht gefunden -> stumm durchlassen
PYBIN=""
for cand in python3 python py; do
    if command -v "$cand" >/dev/null 2>&1; then PYBIN="$cand"; break; fi
done
[ -n "$PYBIN" ] || exit 0     # fail-open: kein Python -> stumm durchlassen
"$PYBIN" "$SCRIPT" "$@"
exit 0
