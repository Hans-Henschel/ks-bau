#!/bin/sh
# SYS-NEUTRAL-01 W-NEU-1 - Wrapper-Canary fuer die Hook-Huellen. Beweist den
# TATSAECHLICH verdrahteten Pfad (.sh -> Python-Aufloesung -> stdin/exit-Vertrag), nicht nur die
# .py-Kernlogik. Bricht ein Wrapper (kein Python / falscher Pfad), faellt er fail-open auf
# exit 0 -> der Block-Fall (erwartet 2) meldet hier ROT. Rein additiv, aendert kein
# Waechter-/Settings-Verhalten. W-SPERRABRISS-E4N: die persona_*.sh-Huellen und
# mainfolder_write_block.sh sind geloescht; hier wird mainfolder_protect_block.sh belegt.
# W-SPERRABRISS-E1A: der Geheimnis-Such-Hook secret_read_block.sh ist entfernt - sein Abschnitt
# (Zustellung + Deny-Ausgabe-Vertrag) ist hier raus.
# Aufruf: sh scripts/hooks/tests/wrapper_canary.sh   (Exit 0 = alles gruen, 1 = Fehler)
GT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
. "$GT_DIR/_fixture.sh"
gt_init

echo "== mainfolder_protect_block.sh (beide Gruppen: Edit|Write|MultiEdit und Bash|PowerShell) =="
# cwd steht in der Nutzlast (Basis-Praezedenz: oberstes cwd), damit der Fall vom Aufruf-Ort
# unabhaengig ist. Der Hauptordner ist ein Pfad-Segment und muss nicht existieren.
# TEST_ORT: absoluter Wegwerf-Ort (unter Windows in Laufwerks-Schreibweise) als Dach.
TEST_ORT="$(gt_mktemp)"
gt_tmproot="$TEST_ORT" # command substitution isoliert sonst die Fixture-Aufraeumliste
if command -v cygpath >/dev/null 2>&1; then
    TEST_ORT="$(cd "$TEST_ORT" && pwd -W)"
fi
TEST_HAUPT="$TEST_ORT/Bau_System"
TEST_CWD="$TEST_ORT/Bau_System_ticket"
gt_pipe_rc 2 "mainfolder_protect.sh: Bash echo > Hauptordner -> block" \
    '{"tool_name":"Bash","tool_input":{"command":"echo x > '"$TEST_HAUPT"'/x.md"},"cwd":"'"$TEST_CWD"'"}' \
    sh scripts/hooks/mainfolder_protect_block.sh
gt_pipe_rc 2 "mainfolder_protect.sh: Write in Hauptordner -> block" \
    '{"tool_name":"Write","tool_input":{"file_path":"'"$TEST_HAUPT"'/x.md","content":"x"},"cwd":"'"$TEST_CWD"'"}' \
    sh scripts/hooks/mainfolder_protect_block.sh
gt_pipe_rc 0 "mainfolder_protect.sh: ls -la (harmlos) -> pass" \
    '{"tool_name":"Bash","tool_input":{"command":"ls -la"},"cwd":"'"$TEST_CWD"'"}' \
    sh scripts/hooks/mainfolder_protect_block.sh

gt_summary "wrapper_canary (mainfolder_protect-Zustellung)"
