#!/bin/sh
# SYS-PAPIERLAST-01 REST-3 E2/E4 - Anlasser fuer den Helfer-Start-Waechter (PreToolUse).
# Claude Code: matcher "Agent"; Codex: matcher "spawn_agent|Agent".
# Aufruf:  <hook-json auf stdin> | helferstart_erinnerung.sh --werkzeug claude|codex
#          (Kurzform: helferstart_erinnerung.sh claude|codex)
# Duenn: sucht Projektwurzel und Python, ruft helferstart_erinnerung.py auf, reicht stdin,
# stdout, stderr und Exit-Code unveraendert durch. Pruefkern: scripts/hooks/helferstart_erinnerung.py.
# FAIL-OPEN (ein eigener Fehler blockiert nie die Arbeit), aber NIE STILL: jeder
# Anlasser-Fehler (Skript/Python fehlt) schreibt EINE Diagnose-Zeile auf stderr.
# ROOT: CLAUDE_PROJECT_DIR zuerst, dann git rev-parse, dann Pfad dieser Datei (Muster popup_block.sh).
PREFIX="[helferstart_erinnerung.sh]"
ROOT="${CLAUDE_PROJECT_DIR:-}"
if [ -z "$ROOT" ]; then
    ROOT="$(git rev-parse --show-toplevel 2>/dev/null)"
fi
if [ -z "$ROOT" ]; then
    ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/../.." 2>/dev/null && pwd)"
fi
SCRIPT="$ROOT/scripts/hooks/helferstart_erinnerung.py"
if [ ! -f "$SCRIPT" ]; then
    echo "$PREFIX Pruefkern nicht gefunden ($SCRIPT) - Durchlass" >&2
    exit 0
fi
PYBIN=""
for cand in python3 python py; do
    if command -v "$cand" >/dev/null 2>&1; then PYBIN="$cand"; break; fi
done
if [ -z "$PYBIN" ]; then
    echo "$PREFIX kein Python gefunden (python3/python/py) - Durchlass" >&2
    exit 0
fi
case "${1:-}" in
    claude|codex) W="$1"; shift; exec "$PYBIN" "$SCRIPT" --werkzeug "$W" "$@" ;;
    *) exec "$PYBIN" "$SCRIPT" "$@" ;;
esac
