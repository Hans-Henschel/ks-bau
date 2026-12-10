#!/bin/sh
# W-WIEDEREINSTIEG-1 E2 - Anlasser fuer den Start-Ausloeser Claude (SessionStart: startup|resume|clear|compact).
# FAIL-OPEN wie nachzug_melder.sh: ein eigener Fehler darf NIE stoeren, hier endet IMMER exit 0.
# stdin (Hook-Eingabe) bleibt unberuehrt; die Ausgabe (additionalContext) kommt nur aus dem Python-Teil.
# Argumente (z. B. --werkzeug codex) gehen unveraendert an scripts/hooks/wieder_melder.py.
# Selbsttest: tests/test_wieder_melder.py
ROOT="${CLAUDE_PROJECT_DIR:-$(CDPATH= cd -- "$(dirname -- "$0")/../.." 2>/dev/null && pwd)}"
SCRIPT="$ROOT/scripts/hooks/wieder_melder.py"
[ -f "$SCRIPT" ] || exit 0   # fail-open: Melder nicht gefunden -> stumm durchlassen
PYBIN=""
for cand in python3 python py; do
    if command -v "$cand" >/dev/null 2>&1; then PYBIN="$cand"; break; fi
done
[ -n "$PYBIN" ] || exit 0     # fail-open: kein Python -> stumm durchlassen
"$PYBIN" "$SCRIPT" "$@"
exit 0
