#!/bin/sh
# T6109 E1 - Anlasser fuer den Regel-Melder (UserPromptSubmit).
# FAIL-OPEN: ein eigener Fehler darf NIE stoeren, hier endet IMMER exit 0.
# stdin (Hook-Eingabe) bleibt unberuehrt; die Ausgabe kommt nur aus dem Python-Teil.
# T6109 E4: Das Python-Skript liegt neben diesem Anlasser. Er spricht nur, wenn vom Start-Ordner
# (CLAUDE_PROJECT_DIR, sonst laufender Ordner) aufwaerts regeln/disziplin_kern_titel.txt liegt.
# Selbsttest: tests/test_disziplin_melder.py
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" 2>/dev/null && pwd)"
SCRIPT="$SCRIPT_DIR/disziplin_melder.py"
[ -f "$SCRIPT" ] || exit 0   # fail-open: Melder nicht gefunden -> stumm durchlassen
ORT="$(CDPATH= cd -- "${CLAUDE_PROJECT_DIR:-.}" 2>/dev/null && pwd)"
# "${ORT%/}" vermeidet an der Wurzel "//regeln" (unter Git Bash ein Netz-Pfad).
while [ -n "$ORT" ] && [ ! -f "${ORT%/}/regeln/disziplin_kern_titel.txt" ]; do
    case "$ORT" in
        /) ORT="" ;;              # Wurzel geprueft: Ende
        */*) ORT="${ORT%/*}"; ORT="${ORT:-/}" ;;   # jede Stufe wird kuerzer, ohne Zusatz-Prozess
        *) ORT="" ;;
    esac
done
[ -n "$ORT" ] || exit 0       # fremdes Projekt: still
PYBIN=""
for cand in python3 python py; do
    if command -v "$cand" >/dev/null 2>&1; then PYBIN="$cand"; break; fi
done
[ -n "$PYBIN" ] || exit 0     # fail-open: kein Python -> stumm durchlassen
"$PYBIN" "$SCRIPT" "$@"
exit 0
