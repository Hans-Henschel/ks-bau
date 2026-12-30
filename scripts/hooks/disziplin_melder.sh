#!/bin/sh
# T6109 E1 - Anlasser fuer den Regel-Melder (UserPromptSubmit).
# FAIL-OPEN: ein eigener Fehler darf NIE stoeren, hier endet IMMER exit 0.
# stdin (Hook-Eingabe) bleibt unberuehrt; die Ausgabe kommt nur aus dem Python-Teil.
# Selbsttest: tests/test_disziplin_melder.py
ROOT="${CLAUDE_PROJECT_DIR:-$(CDPATH= cd -- "$(dirname -- "$0")/../.." 2>/dev/null && pwd)}"
SCRIPT="$ROOT/scripts/hooks/disziplin_melder.py"
[ -f "$SCRIPT" ] || exit 0   # fail-open: Melder nicht gefunden -> stumm durchlassen
PYBIN=""
for cand in python3 python py; do
    if command -v "$cand" >/dev/null 2>&1; then PYBIN="$cand"; break; fi
done
[ -n "$PYBIN" ] || exit 0     # fail-open: kein Python -> stumm durchlassen
"$PYBIN" "$SCRIPT" "$@"
exit 0
