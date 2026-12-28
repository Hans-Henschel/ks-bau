#!/bin/sh
# Huelle fuer den Selbstanklage-Waechter (Stop-Hook, Ticket #1802 W2).
# W13-B2 HF30: Exit immer 0; stdin und stderr bleiben erhalten, stdout nur bei Erfolg.
# Bei jedem Start-/Python-Fehler ein festes Hinweis-JSON und dieselbe stderr-Zeile.
WARN_TEXT='Selbstanklage-Waechter: Pruefung nicht gelaufen (Python oder Skript fehlt oder brach ab)'
warnen() {
    printf '{"systemMessage":"%s"}\n' "$WARN_TEXT"
    printf '%s\n' "$WARN_TEXT" >&2
    exit 0
}
# ROOT: CLAUDE_PROJECT_DIR zuerst (wie in .claude/settings.json registriert), Rueckfall nur
# bei fehlender Variable: Pfad dieser Datei (Muster mainfolder_protect_block.sh / nachzug_melder.sh).
ROOT="${CLAUDE_PROJECT_DIR:-$(CDPATH= cd -- "$(dirname -- "$0")/../.." 2>/dev/null && pwd)}"
SCRIPT="$ROOT/scripts/hooks/selbstanklage_waechter.py"
[ -f "$SCRIPT" ] || warnen
PYBIN=""
for cand in python3 python py; do
    if command -v "$cand" >/dev/null 2>&1; then PYBIN="$cand"; break; fi
done
[ -n "$PYBIN" ] || warnen
AUS="$("$PYBIN" "$SCRIPT")"
RC=$?
[ "$RC" -eq 0 ] || warnen
[ -n "$AUS" ] && printf '%s\n' "$AUS"
exit 0
