#!/bin/sh
# W-AUTOAUS-1 Etappe A1 - Anlasser fuer die Ruhig-Marke (Stop + Notification).
# FAIL-OPEN: haengt an JEDEM Zug-Ende und an jeder Notification -> ein eigener Fehler
# darf NIE stoeren. Hier endet IMMER exit 0, stdin wird unberuehrt an das Python
# durchgereicht, dessen stderr verworfen wird, weil der Hook-Kanal keinen Fehler
# braucht. Python-Aufloesung robust (python3/python/py), wie selbstlauf_melder.sh.
ROOT="$(git rev-parse --show-toplevel 2>/dev/null)"
if [ -z "$ROOT" ]; then
    ROOT="${CLAUDE_PROJECT_DIR:-$(CDPATH= cd -- "$(dirname -- "$0")/../.." 2>/dev/null && pwd)}"
fi
SCRIPT="$ROOT/scripts/hooks/ruhig_marke.py"
[ -f "$SCRIPT" ] || exit 0   # fail-open: Schreiber nicht gefunden -> stumm durchlassen
PYBIN=""
for cand in python3 python py; do
    if command -v "$cand" >/dev/null 2>&1; then PYBIN="$cand"; break; fi
done
[ -n "$PYBIN" ] || exit 0     # fail-open: kein Python -> stumm durchlassen
"$PYBIN" "$SCRIPT" 2>/dev/null   # stdin (Hook-Eingabe) wird unberuehrt durchgereicht
exit 0
