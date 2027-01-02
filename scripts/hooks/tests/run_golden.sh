#!/bin/sh
# SYS-NEUTRAL-01 W-NEU-1 - Golden-Sammel-Runner. Friert das heutige Verhalten ALLER
# Sicherheits-Waechter mit EINEM Aufruf ein: ruft die vorhandenen check_*.sh (Kernlogik
# + settings.json-Verdrahtung + e2e) plus die Canaries (Wrapper-Zustellung + geteilter Scanner).
# EIN gruen/rot-Gesamturteil; Exit 0 = alles gruen, sonst 1.
#
# ZWECK (SYS-NEUTRAL-01): Sicherheitsnetz VOR dem Umbau auf den neutralen ks_gate-Kern. Aendert
# nichts an Waechtern/settings.json - reine additive Test-Infrastruktur (read-only-Klasse).
# SYS-SPERRABRISS-01 E4 (2026-10-23): die zwei Hook-Selbsttest-Skripte
# `check_mainfolder_block.sh` und `check_stash_block.sh` sind geloescht (tote Reste, ihre
# Abdeckung liegt in tests/test_mainfolder.py, tests/test_bau_system_sperre.py,
# tests/test_stash_block.py und tests/test_mainfolder.py). Sie stehen deshalb nicht mehr
# in der Liste - ein fehlender Eintrag waere hier sonst Dauer-Rot.
# W-SPERRABRISS-E3A1: `check_persona_block.sh` und `check_persona_write_block.sh` sind mit dem
# Persona-Schutz geloescht; E4N hat auch die persona_*.sh-Huellen und die Doppel-Huelle
# mainfolder_write_block.sh entfernt - die Zustellung von mainfolder_protect_block.sh steht in
# wrapper_canary.sh.
# W-SPERRABRISS-E3B1: check_ks_gate_block.sh prueft nur noch den Secret-Datei-Teil von ks_gate.py.
# W-SPERRABRISS-E1A: `check_secret_block.sh` (Selbsttest des entfernten Geheimnis-Such-Hooks) ist
# geloescht und steht nicht mehr in der Liste.
# Aufruf: sh scripts/hooks/tests/run_golden.sh
GT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
. "$GT_DIR/_fixture.sh"
gt_init

SUITE="
scripts/hooks/tests/wrapper_canary.sh
scripts/hooks/tests/test_shell_write_scan.sh
scripts/hooks/tests/check_ks_gate_block.sh
scripts/hooks/tests/test_generate_deny_policy.sh
scripts/hooks/tests/test_opencode_gate_adapter.sh
scripts/hooks/tests/test_codex_gate_adapter.sh
scripts/hooks/tests/test_pi_gate_adapter.sh
"

for chk in $SUITE; do
    if [ ! -f "$chk" ]; then
        echo "______ $chk ______"
        gt_note_result 1 "$chk (Datei fehlt)"
        continue
    fi
    echo "______ $chk ______"
    out=$(sh "$chk" 2>&1); rc=$?
    if [ "$rc" -ne 0 ]; then
        printf '%s\n' "$out"            # bei ROT: volle Ausgabe zeigen
    else
        printf '%s\n' "$out" | tail -1  # bei GRUEN: nur die Ergebnis-Zeile
    fi
    gt_note_result "$rc" "$chk"
done

echo "========================================"
gt_summary "GOLDEN-MATRIX (7 Suiten: wrapper_canary + geteilter Scanner + ks_gate-Backstop W-NEU-3 + Deny-Policy-Sync W-NEU-PERM-PROJ + OpenCode-/Codex-/Pi-Gate-Adapter W-SKILLS-KERN-1)"
