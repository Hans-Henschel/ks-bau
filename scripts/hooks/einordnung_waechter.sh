#!/bin/sh
# #5640 W13-B1: gesundes Urteil unveraendert; eigener Ausfall laut auf stdout.
# Loeschen bzw. Stash wird nur im Ausfall durch den Bordmittel-Filter gesperrt.
# Gesund: ein Python-Start ueber das Zeitprogramm plus cat zum Puffern, sonst nur Shell-Bordmittel.
# stdout erst nach Exit pruefen; keine Dateien. stderr verwerfen.
# Exit 49/126/127: naechster Interpreter. Harness-Zeitgrenze unveraendert.
# Begleit-Skript neben dieser Huelle: kein git/dirname-Prozess zum Aufloesen.
case "$0" in
    */*) SCRIPT_DIR=${0%/*} ;;
    *) SCRIPT_DIR=. ;;
esac
SCRIPT="$SCRIPT_DIR/einordnung_waechter.py"
WAECHTER=einordnung_waechter
# Innere Zeitgrenze 8 s: Werkzeug-Grenze 10 s (.claude/settings.json), 2 s bleiben fuer
# Huelle und Ausfallweg. Antwortet die Pruefung nicht (137), gilt der Ausfallweg.
GRENZE=8
ZEITPROG=/usr/bin/timeout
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
            AUS="$(printf '%s' "$EINGABE" | "$@" "$PYBIN" "$SCRIPT" 2>/dev/null)"; RC=$?
            case "$RC" in
                0)
                    if [ -n "$AUS" ]; then
                        printf '%s\n' "$AUS"
                    elif [ "$#" = 0 ]; then
                        TEXT="$WAECHTER: Hilfsprogramm nicht gefunden: $ZEITPROG. Git-Installation pr\u00fcfen."
                        printf '{"systemMessage":"%s","hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"%s"}}\n' "$TEXT" "$TEXT"
                    fi
                    exit 0 ;;
                49|126|127) continue ;;
                *) break ;;
            esac
        fi
    done
fi
# Exit 4 gehoert dem Python-Teil: genau dort schon datensparsam protokolliert.
# Alle anderen Abbrueche (auch Import vor main) schreibt nur die Huelle.
if [ "$RC" -ne 4 ]; then
    GRUND="python-exit-$RC"
    [ "$RC" -ne 127 ] || GRUND="python-fehlt"
    [ "$EINGABE_RC" = 0 ] || GRUND="eingabe-lesefehler"
if [ "${KS_EINORDNUNG_WAECHTER_PROTOKOLL+x}" = x ]; then
    PROTOKOLL="$KS_EINORDNUNG_WAECHTER_PROTOKOLL"
else
    PROTOKOLL=""
    if [ -n "$SCRIPT_DIR" ]; then
        # Grenze der Ortssuche 0,3 s | Quelle: ein gesundes git antwortet deutlich darunter | Folge:
        # ohne Antwort gilt der Ersatzort aus CLAUDE_PROJECT_DIR, sonst entfaellt die Mitschrift.
        if [ -x "$ZEITPROG" ]; then set -- "$ZEITPROG" -s KILL 0.3; else set --; fi
        COMMON="$("$@" git -C "$SCRIPT_DIR" rev-parse --path-format=absolute --git-common-dir 2>/dev/null | tr -d '\r')"
        # Nur absolute Orte: ein relatives ".git" (altes Git) darf nie zu
        # einem Protokoll im jeweiligen cwd werden.
        case "$COMMON" in
            /*|[A-Za-z]:*) ;;
            *) COMMON="" ;;
        esac
        if [ -n "$COMMON" ] && [ "$(basename -- "$COMMON")" = ".git" ]; then
            PROTOKOLL="$(dirname -- "$COMMON")/einordnung_waechter_protokoll.jsonl"
        fi
    fi
    if [ -z "$PROTOKOLL" ] && [ -n "${CLAUDE_PROJECT_DIR:-}" ]; then
        case "$CLAUDE_PROJECT_DIR" in
            /*|[A-Za-z]:*) PROTOKOLL="$CLAUDE_PROJECT_DIR/einordnung_waechter_protokoll.jsonl" ;;
        esac
    fi
fi
if [ -n "$PROTOKOLL" ]; then
    # Ohne PATH fehlt auch date; Diagnose bleibt allein das stdout-JSON.
    ZEIT="$(date -u +%Y-%m-%dT%H:%M:%SZ 2>/dev/null)"
    { printf '{"zeit":"%s","urteil":"absturz","grund":"%s"}\n' "$ZEIT" "$GRUND" >> "$PROTOKOLL"; } 2>/dev/null
fi
fi
MELDUNG="$(. "$SCRIPT_DIR/ausfall_melden.sh" 2>/dev/null && ausfall_melden)"
if [ -n "$MELDUNG" ]; then
    printf '%s\n' "$MELDUNG"
else
    # Letzte Systemgrenze: auch ein fehlender Melder darf nie still bleiben.
    printf '{"systemMessage":"%s ausgefallen: Ausfall-Melder fehlt, Schutz ungeprueft. Aktion laeuft durch; Waechter reparieren und erneut pruefen. Nicht landen, bevor die Go-Zeile belegt ist.","hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"Ausfall-Melder fehlt: Schutz ungeprueft; Waechter reparieren und erneut pruefen."}}\n' "$WAECHTER"
fi
exit 0
