#!/bin/sh
# #5640 W13-B1: gesundes Urteil unveraendert; eigener Ausfall laut auf stdout.
# Loeschen bzw. Stash wird nur im Ausfall durch den Bordmittel-Filter gesperrt.
# Gesund: ein Python-Start ueber das Zeitprogramm plus cat zum Puffern, sonst nur Shell-Bordmittel.
# Nur stdout puffern; stderr direkt durchreichen (gesunder Exit-2-Sperrgrund).
# Exit 49/126/127: naechster Interpreter. Harness-Zeitgrenze unveraendert.
# Begleit-Skript neben dieser Huelle: kein git/dirname-Prozess zum Aufloesen.
case "$0" in
    */*) SCRIPT_DIR=${0%/*} ;;
    *) SCRIPT_DIR=. ;;
esac
SCRIPT="$SCRIPT_DIR/stash_block.py"
WAECHTER=stash_block
# Innere Zeitgrenze 50 s: Werkzeug-Grenze 60 s (.claude/settings.json), 10 s bleibt fuer
# Huelle und Ausfallweg. Antwortet die Pruefung nicht (137), gilt der Ausfallweg.
GRENZE=50
ZEITPROG=/usr/bin/timeout
# Schaltet das Zeitbudget der Git-Aufrufe in checks/git_verwerfen.py ein (liegt unter GRENZE).
export KS_VERWERFEN_GIT_BUDGET=1
# cat puffert grosse Edit-Inhalte zuegig; ohne PATH bleibt POSIX-read.
EINGABE_RC=0
if command -v cat >/dev/null 2>&1; then
    EINGABE="$(cat)" || EINGABE_RC=$?
else
    EINGABE="$(while IFS= read -r ZEILE || [ -n "$ZEILE" ]; do printf '%s\n' "$ZEILE"; done)"
fi
# Bei cat-Ausfall den ungelesenen Rest anhaengen; nur der Melder sieht ihn.
if [ "$EINGABE_RC" != 0 ]; then
    REST="$(while IFS= read -r ZEILE || [ -n "$ZEILE" ]; do printf '%s\n' "$ZEILE"; done)"
    EINGABE="$EINGABE$REST"
fi
RC=127
if [ "$EINGABE_RC" = 0 ] && [ -f "$SCRIPT" ]; then
    for cand in python3 python py; do
        if command -v "$cand" >/dev/null 2>&1; then
            PYBIN=$cand
            # Fester Pfad. Ist das Zeitprogramm nicht vorhanden, meldet die Huelle das.
            if [ -x "$ZEITPROG" ]; then set -- "$ZEITPROG" -s KILL "$GRENZE"; else set --; fi
            # #5640: echte Sperre liefert stderr-Grund UND deny-JSON auf stdout.
            AUS="$(printf '%s' "$EINGABE" | "$@" "$PYBIN" "$SCRIPT")"; RC=$?
            case "$RC" in
                0)
                    if [ -n "$AUS" ]; then
                        printf '%s\n' "$AUS"
                    elif [ "$#" = 0 ]; then
                        TEXT="$WAECHTER: Hilfsprogramm nicht gefunden: $ZEITPROG. Git-Installation pr\u00fcfen."
                        printf '{"systemMessage":"%s","hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"%s"}}\n' "$TEXT" "$TEXT"
                    fi
                    exit 0 ;;
                2) if [ -n "$AUS" ]; then printf '%s\n' "$AUS"; exit 2; fi; break ;;
                49|126|127) continue ;;
                *) break ;;
            esac
        fi
    done
fi
MELDUNG="$(. "$SCRIPT_DIR/ausfall_melden.sh" 2>/dev/null && ausfall_melden)"
if [ -n "$MELDUNG" ]; then
    printf '%s\n' "$MELDUNG"
else
    # Letzte Systemgrenze: auch ein fehlender Melder darf nie still bleiben.
    printf '{"systemMessage":"%s ausgefallen: Ausfall-Melder fehlt, Schutz ungeprueft. Aktion laeuft durch; Waechter reparieren und erneut pruefen.","hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"Ausfall-Melder fehlt: Schutz ungeprueft; Waechter reparieren und erneut pruefen."}}\n' "$WAECHTER"
fi
exit 0
