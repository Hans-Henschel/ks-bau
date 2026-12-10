#!/bin/sh
# Huelle fuer den Selbstanklage-Waechter (Stop-Hook, Ticket #1802 W2).
# FAIL-OPEN: Exit immer 0; stdin geht unberuehrt an Python, stdout (Block-JSON) bleibt erhalten,
# stderr bleibt erhalten (Plan Beispiel 11: einzeilige Fehlermeldung bei kaputter Eingabe).
# ROOT: CLAUDE_PROJECT_DIR zuerst (wie in .claude/settings.json registriert), Rueckfall nur
# bei fehlender Variable: Pfad dieser Datei (Muster mainfolder_protect_block.sh / nachzug_melder.sh).
ROOT="${CLAUDE_PROJECT_DIR:-$(CDPATH= cd -- "$(dirname -- "$0")/../.." 2>/dev/null && pwd)}"
SCRIPT="$ROOT/scripts/hooks/selbstanklage_waechter.py"
[ -f "$SCRIPT" ] || exit 0
PYBIN=""
for cand in python3 python py; do
    if command -v "$cand" >/dev/null 2>&1; then PYBIN="$cand"; break; fi
done
[ -n "$PYBIN" ] || exit 0
"$PYBIN" "$SCRIPT"
exit 0
