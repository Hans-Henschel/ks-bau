#!/bin/sh
# #4028 PreToolUse-Anlasser des Uebergabe-Waechters (W13-B2 HF27).
# Nur Exit 0 reicht stdout durch. Jeder Fehler laesst durch (fail-open), aber laut:
# die Warnung kommt als stdout-JSON (systemMessage/additionalContext), hier von Hand erzeugt
# (fester ASCII-Text, kein Escaping noetig), Exit 0.
WARN_TEXT='Uebergabe-Waechter: Pruefung nicht gestartet (Python fehlt oder brach ab), Ziel nicht geprueft. Der Kommentar geht raus; ob eine Uebergabe ein totes Ziel trifft, ist unbekannt.'
warnen() {
    printf '{"systemMessage":"%s","hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"%s"}}\n' "$WARN_TEXT" "$WARN_TEXT"
    exit 0
}
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" 2>/dev/null && pwd)"
[ -n "$SCRIPT_DIR" ] || warnen
[ -f "$SCRIPT_DIR/uebergabe_waechter.py" ] || warnen
PYBIN=""
for cand in python3 python py; do
    if command -v "$cand" >/dev/null 2>&1; then PYBIN="$cand"; break; fi
done
[ -n "$PYBIN" ] || warnen
AUS="$("$PYBIN" "$SCRIPT_DIR/uebergabe_waechter.py")"
RC=$?
if [ "$RC" -eq 0 ]; then
    [ -n "$AUS" ] && printf '%s\n' "$AUS"
    exit "$RC"
fi
warnen
