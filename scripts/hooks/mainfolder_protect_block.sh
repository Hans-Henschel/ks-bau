#!/bin/sh
# SYS-ENF-01 W-ENF-2 - Anlasser fuer die Hauptordner-Sperre (PreToolUse, beide Gruppen: Edit|Write|MultiEdit und Bash|PowerShell).
# block NUR bei positiv bestaetigtem Hauptordner-Ziel (exit 2); jeder andere Pfad/Fehler -> exit 0.
# Python-Aufloesung robust (python3/python/py). Pruefung: scripts/hooks/checks/mainfolder.py (pruefe_edit/pruefe_shell).
# Tests: tests/test_bau_system_sperre.py, tests/test_mainfolder.py (SYS-SPERRABRISS-01 E4/E4N).
ROOT="$(git rev-parse --show-toplevel 2>/dev/null)"
if [ -z "$ROOT" ]; then
    ROOT="${CLAUDE_PROJECT_DIR:-$(CDPATH= cd -- "$(dirname -- "$0")/../.." 2>/dev/null && pwd)}"
fi
SCRIPT="$ROOT/scripts/hooks/mainfolder_protect_block.py"
[ -f "$SCRIPT" ] || exit 0   # fail-open: Waechter nicht gefunden -> durchlassen
PYBIN=""
for cand in python3 python py; do
    if command -v "$cand" >/dev/null 2>&1; then PYBIN="$cand"; break; fi
done
[ -n "$PYBIN" ] || exit 0     # fail-open: kein Python -> durchlassen (Selbsttest meldet toten Hook)
"$PYBIN" "$SCRIPT"
[ $? -eq 2 ] && exit 2
exit 0
