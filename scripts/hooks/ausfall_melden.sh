#!/bin/sh
# #5640 W13-B1: einzige Ausfall-Entscheidung an der Hook-Systemgrenze.
# Nur Shell-Bordmittel, auch ohne PATH. Keine Nutzlast in Meldung oder Urteil.
# Eingabe: EINGABE und WAECHTER (fest durch die jeweilige Huelle gesetzt).
# Kein JSON-/Shell-Parser: konservativer Wortfilter, nur bei eigenem Ausfall.
# Helfer-Start umgeht ihn immer: Auftragstext ist kein Shell-Befehl.

ausfall_melden() {
    WERKZEUG=""
    # printf ist ein POSIX-Builtin: kein rohes CR im Skript (Git-Bash
    # ueberliest es sonst im Muster). Rand-Leerraum in einem Schritt abtragen.
    LEERRAUM=" $(printf '\t\r')
"
    case "$EINGABE" in
        *'"tool_name"'*)
            REST=${EINGABE#*'"tool_name"'}
            REST=${REST#"${REST%%[!"$LEERRAUM"]*}"}
            case "$REST" in
                :*)
                    REST=${REST#?}
                    REST=${REST#"${REST%%[!"$LEERRAUM"]*}"}
                    case "$REST" in
                        \"*\"*) REST=${REST#?}; WERKZEUG=${REST%%\"*} ;;
                    esac ;;
            esac ;;
    esac
    SPERRE=0
    GIT=0
    STASH=0
    CLEAN=0
    LOESCHEN=0
    # #5640 Runde 2: Edit-Inhalte gar nicht filtern. Shell/unklares Werkzeug:
    # zwei lineare POSIX-Wortteilungen statt quadratischer Zeichen-Schleife.
    case "$WAECHTER:$WERKZEUG" in
        helferstart_erinnerung:*|popup_block:*) ;;  # nie Auftragstext/Popup-Nutzlast filtern, auch bei unbekanntem Werkzeug
        *:Bash|*:PowerShell|*:)
            # #5640 Runde 4: nur command beurteilen, nie cwd/description.
            # Ist kein String-Feld abgrenzbar, bleibt die gesamte Eingabe.
            FILTER=$EINGABE
            FELD=0
            case "$EINGABE" in
                *'"command"'*)
                    REST=${EINGABE#*'"command"'}
                    REST=${REST#"${REST%%[!"$LEERRAUM"]*}"}
                    case "$REST" in
                        :*)
                            REST=${REST#?}
                            REST=${REST#"${REST%%[!"$LEERRAUM"]*}"}
                            case "$REST" in
                                \"*) FILTER=${REST#?}; FELD=1 ;;
                            esac ;;
                    esac ;;
            esac
            IFS_GESETZT=${IFS+x}
            IFS_ALT=${IFS-}
            case $- in *f*) GLOB_ALT=aus ;; *) GLOB_ALT=an ;; esac
            set -f
            IFS='\'
            ERSTER=1
            LITERAL=0
            for TEIL in $FILTER; do
                ENDE=0
                if [ "$ERSTER" = 1 ]; then
                    ERSTER=0
                elif [ "$LITERAL" = 1 ]; then
                    LITERAL=0
                elif [ -z "$TEIL" ]; then
                    # Doppelter JSON-Backslash: das Folgefeld ist woertlich.
                    LITERAL=1
                else
                    # ASCII-Buchstaben koennen Befehlswoerter verbergen:
                    # nicht beurteilbar, beim jeweiligen Waechter sperren.
                    # Andere JSON-Escapes bleiben Grenzen (\u0026rm -> rm).
                    case "$TEIL" in
                        u00[4-7]?*) SPERRE=1; TEIL=${TEIL#?????} ;;
                        u????*) TEIL=${TEIL#?????} ;;
                        b*|f*|n*|r*|t*|\"*|/*) TEIL=${TEIL#?} ;;
                    esac
                fi
                # Escape zuerst abtragen: ein escaptes Anfuehrungszeichen
                # beendet command nicht; das erste verbleibende tut es.
                if [ "$FELD" = 1 ]; then
                    case "$TEIL" in
                        *\"*) TEIL=${TEIL%%\"*}; ENDE=1 ;;
                    esac
                fi
                IFS="$LEERRAUM\"'(){}[];&|<>,:=./\$\`"
                for WORT in $TEIL; do
                    case "$WORT" in
                        [rR][mM]|[uU][nN][lL][iI][nN][kK]|[sS][hH][rR][eE][dD]|[dD][eE][lL]|[eE][rR][aA][sS][eE]|[rR][dD]|[rR][mM][dD][iI][rR]|[rR][eE][mM][oO][vV][eE]-[iI][tT][eE][mM]|[rR][iI]) LOESCHEN=1 ;;
                        [gG][iI][tT]) GIT=1 ;;
                        [sS][tT][aA][sS][hH]) STASH=1 ;;
                        [cC][lL][eE][aA][nN]) CLEAN=1 ;;
                    esac
                done
                [ "$ENDE" = 0 ] || break
                IFS='\'
            done
            if [ "$IFS_GESETZT" = x ]; then IFS=$IFS_ALT; else unset IFS; fi
            [ "$GLOB_ALT" = aus ] || set +f
            if [ "$WAECHTER" = stash_block ]; then
                [ "$GIT" = 1 ] && [ "$STASH" = 1 ] && SPERRE=1
            elif [ "$LOESCHEN" = 1 ] || { [ "$GIT" = 1 ] && [ "$CLEAN" = 1 ]; }; then
                SPERRE=1
            fi ;;
    esac
    if [ "$SPERRE" = 1 ]; then
        TEXT="$WAECHTER ausgefallen: Loeschen oder Stash blieb ungeprueft und ist gesperrt. Waechter reparieren und erneut pruefen. Verschieben statt loeschen (mv); reicht das nicht, Handgriff-Zeile an Hans ablegen. Fuer Stash: Aenderungen per Commit oder Branch sichern."
        printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"%s"}}\n' "$TEXT"
    else
        case "$WAECHTER" in
            popup_block)
                TEXT='popup_block ausgefallen: Pop-up-Hinweis und Sperre von RemoteTrigger blieben ungeprueft. Aufruf laeuft durch; Waechter reparieren und erneut pruefen.' ;;
            helferstart_erinnerung)
                TEXT='helferstart_erinnerung ausgefallen: Modellwahl, Weg-Zeile, Bau-Freigabe und Einlass blieben ungeprueft. Helfer startet; Waechter reparieren und erneut pruefen.' ;;
            einordnung_waechter)
                TEXT='einordnung_waechter ausgefallen: Loesch-, Kern-/Regel-Pfad- und Ziel-Karten-Pruefung blieben ungeprueft. Aktion laeuft durch. Waechter reparieren und erneut pruefen.'
                case "$WERKZEUG" in
                    Edit|Write|MultiEdit|'') TEXT="$TEXT Ziel-Karten-Abnahme ungeprueft: nicht landen, bevor die Go-Zeile belegt ist" ;;
                esac ;;
            mainfolder_protect_block)
                TEXT='mainfolder_protect_block ausgefallen: Hauptordner-Ziel blieb ungeprueft. Aktion laeuft durch. Nur im Ticket-Ordner schreiben; Waechter reparieren und erneut pruefen.' ;;
            stash_block)
                TEXT='stash_block ausgefallen: Stash-Aufruf blieb ungeprueft. Aktion laeuft durch. Waechter reparieren und erneut pruefen.' ;;
        esac
        printf '{"systemMessage":"%s","hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"%s"}}\n' "$TEXT" "$TEXT"
    fi
    return 0
}
