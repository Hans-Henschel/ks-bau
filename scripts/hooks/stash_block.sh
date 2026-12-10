#!/bin/sh
# W-Disz-StashGuard-1 - Anlasser fuer den Git-Stash-Waechter (Claude Code PreToolUse, Bash|PowerShell).
# FAIL-OPEN: laeuft vor JEDEM Shell-Aufruf in
# jeder Sitzung -> ein eigener Fehler darf NIE blockieren. Nur exit 2
# (git-stash-Schreib-Aufruf erkannt) wird durchgereicht; alles andere -> exit 0.
# Python-Aufloesung robust (Sandbox hat kein 'python3', nur 'python'/'py').
#
# Codex-Auflage 9 (2026-07-19): Root-Prioritaet ABSICHTLICH CLAUDE_PROJECT_DIR ZUERST
# (nicht `git rev-parse --show-toplevel` zuerst, wie es der entfernte Geheimnis-Hook tat).
# In einem fremden/verschachtelten Git-Verzeichnis kann
# `git rev-parse` einen FALSCHEN Root waehlen und den Waechter lautlos fail-open
# enden lassen - fuer dieses Klasse-3-Enforcement-Tor ist das nicht tragbar. Hier
# gilt: CLAUDE_PROJECT_DIR ZUERST (von Claude Code selbst gesetzt, verlaesslich),
# `git rev-parse` nur als Fallback wenn die Var fehlt.
# Test (beweist Wirksamkeit): tests/test_stash_block.py
ROOT="${CLAUDE_PROJECT_DIR:-}"
if [ -z "$ROOT" ]; then
    ROOT="$(git rev-parse --show-toplevel 2>/dev/null)"
fi
if [ -z "$ROOT" ]; then
    ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/../.." 2>/dev/null && pwd)"
fi
SCRIPT="$ROOT/scripts/hooks/stash_block.py"
[ -f "$SCRIPT" ] || exit 0   # fail-open: Waechter nicht gefunden -> durchlassen
PYBIN=""
for cand in python3 python py; do
    if command -v "$cand" >/dev/null 2>&1; then PYBIN="$cand"; break; fi
done
[ -n "$PYBIN" ] || exit 0     # fail-open: kein Python -> durchlassen (Canary meldet toten Hook)
"$PYBIN" "$SCRIPT"
[ $? -eq 2 ] && exit 2
exit 0
