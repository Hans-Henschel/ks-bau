#!/bin/sh
# W-RG-4 E4 / RB-E11 (#2916): immer Exit 0. stdout traegt hoechstens die eine
# Sperr-Zeile (JSON) des Python-Teils; die .sh selbst schreibt nie auf stdout.
# Jeder Fehler laesst durch (fail-open). Auch ein kaputtes Python
# wird protokolliert. Kein eigener Timer; Settings: 10 s wie Helfer-Erinnerung.
# Protokoll-Ort wie im Python-Teil: Elternordner des gemeinsamen Git-Ordners
# (im Arbeitsordner derselbe Hauptordner). Ohne Git und ohne Test-Naht wird
# NICHT in das jeweilige cwd geschrieben (kein Streufile am falschen Ort).
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" 2>/dev/null && pwd)"
SCRIPT="$SCRIPT_DIR/einordnung_waechter.py"
PYBIN=""
for cand in python3 python py; do
    if command -v "$cand" >/dev/null 2>&1; then PYBIN="$cand"; break; fi
done
if [ -n "$PYBIN" ]; then
    "$PYBIN" "$SCRIPT" 2>/dev/null
    RC=$?
    [ "$RC" -eq 0 ] && exit 0
    GRUND="python-exit-$RC"
else
    GRUND="python-fehlt"
fi
if [ "${KS_EINORDNUNG_WAECHTER_PROTOKOLL+x}" = x ]; then
    PROTOKOLL="$KS_EINORDNUNG_WAECHTER_PROTOKOLL"
else
    PROTOKOLL=""
    if [ -n "$SCRIPT_DIR" ]; then
        COMMON="$(git -C "$SCRIPT_DIR" rev-parse --path-format=absolute --git-common-dir 2>/dev/null | tr -d '\r')"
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
    ZEIT="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    { printf '{"zeit":"%s","urteil":"absturz","grund":"%s"}\n' "$ZEIT" "$GRUND" >> "$PROTOKOLL"; } 2>/dev/null
fi
exit 0
