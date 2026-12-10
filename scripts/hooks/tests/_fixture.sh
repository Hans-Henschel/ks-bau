# SYS-NEUTRAL-01 W-NEU-1 - Geteiltes Bootstrap fuer die Golden-Test-Dateien.
# WIRD GESOURCED ( . _fixture.sh ), NICHT ausgefuehrt. Setzt ROOT/PY + Zaehler + Assert-Helfer,
# damit run_golden.sh / wrapper_canary.sh / test_shell_write_scan.sh nicht je den Kopf duplizieren
# (Ein-Werkzeug-Prinzip). Aendert nichts an Waechtern/settings.json - reine additive Test-Infra.
#
# Vertrag der Helfer:
#   gt_init                       -> ROOT (git-toplevel) ermitteln, dorthin cd, PY aufloesen,
#                                    Zaehler nullen, EXIT-Trap fuer Temp-Aufraeumen setzen.
#   gt_pipe_rc EXP LABEL STDIN CMD...  -> STDIN in CMD pipen, Exit-Code gegen EXP pruefen.
#   gt_note_result RC LABEL       -> Ergebnis eines Unter-Laufs verbuchen (RC 0 = gruen).
#   gt_mktemp                     -> Temp-Verzeichnis anlegen + fuer Aufraeumen vormerken (echo Pfad).
#   gt_summary MODUL              -> Schluss-Zeile + Rueckgabecode (0 = alles gruen).

gt_cleanup() {
    for _d in $gt_tmproot; do rm -rf "$_d" 2>/dev/null; done
}

gt_init() {
    ROOT="$(git rev-parse --show-toplevel 2>/dev/null)" || { echo "kein Git-Repo"; exit 1; }
    cd "$ROOT" || exit 1
    PY=""
    for _c in python3 python py; do
        command -v "$_c" >/dev/null 2>&1 && { PY="$_c"; break; }
    done
    [ -n "$PY" ] || { echo "kein Python gefunden"; exit 1; }
    gt_N=0
    gt_FAIL=0
    gt_tmproot=""
    trap gt_cleanup EXIT
}

gt_mktemp() {
    _d=$(mktemp -d 2>/dev/null) || {
        _d="${TMPDIR:-/tmp}/gt_$$_${gt_N:-0}"
        mkdir -p "$_d"
    }
    gt_tmproot="$gt_tmproot $_d"
    echo "$_d"
}

gt_pipe_rc() {  # $1=erwarteter rc  $2=label  $3=stdin  $4..=command
    _exp="$1"; _label="$2"; _stdin="$3"; shift 3
    gt_N=$((gt_N + 1))
    _rc=$(printf '%s' "$_stdin" | "$@" >/dev/null 2>&1; echo $?)
    if [ "$_rc" = "$_exp" ]; then
        echo "  OK [$_rc] $_label"
    else
        echo "  FEHLER erwartet $_exp bekam $_rc: $_label"
        gt_FAIL=$((gt_FAIL + 1))
    fi
}

gt_note_result() {  # $1=rc eines Unter-Laufs (0 = gruen)  $2=label
    gt_N=$((gt_N + 1))
    if [ "$1" -eq 0 ]; then
        echo "  OK  $2"
    else
        echo "  FEHLER (rc=$1) $2"
        gt_FAIL=$((gt_FAIL + 1))
    fi
}

gt_pipe_deny_json() {  # $1=label  $2=stdin  $3..=command -- erwartet rc2 UND stdout-Deny-JSON
    _label="$1"; _stdin="$2"; shift 2
    gt_N=$((gt_N + 1))
    _out=$(printf '%s' "$_stdin" | "$@" 2>/dev/null); _rc=$?
    if [ "$_rc" = "2" ] && printf '%s' "$_out" | grep -q '"permissionDecision"'; then
        echo "  OK [rc2+deny-JSON] $_label"
    else
        echo "  FEHLER erwartet rc2+deny-JSON (rc=$_rc stdout=[$(printf '%s' "$_out" | tr -d '\n' | cut -c1-60)]): $_label"
        gt_FAIL=$((gt_FAIL + 1))
    fi
}

gt_pipe_deny_nostdout() {  # $1=label  $2=stdin  $3..=command -- erwartet rc2 UND LEEREN stdout (nur stderr)
    _label="$1"; _stdin="$2"; shift 2
    gt_N=$((gt_N + 1))
    _out=$(printf '%s' "$_stdin" | "$@" 2>/dev/null); _rc=$?
    if [ "$_rc" = "2" ] && [ -z "$_out" ]; then
        echo "  OK [rc2+kein-stdout] $_label"
    else
        echo "  FEHLER erwartet rc2+leeren stdout (rc=$_rc stdout=[$(printf '%s' "$_out" | tr -d '\n' | cut -c1-60)]): $_label"
        gt_FAIL=$((gt_FAIL + 1))
    fi
}

gt_summary() {  # $1=modul-name
    if [ "${gt_FAIL:-0}" -eq 0 ]; then
        echo "OK: $gt_N Faelle, 0 FEHLER ($1)"
        return 0
    fi
    echo "FEHLGESCHLAGEN: $gt_N Faelle, $gt_FAIL FEHLER ($1)"
    return 1
}
