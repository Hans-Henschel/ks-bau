#!/bin/sh
# SYS-NEUTRAL-01 W-NEU-3 - Golden fuer den ks_gate Commit-Backstop (scripts/ks_gate.py).
# Seit W-SPERRABRISS-E3B1 nur noch Secret-Datei-Schutz (Persona-Teil entfernt).
# Teil 1: echte Git-e2e-Faelle (staged -> ks_gate im Temp-Repo -> Exit-Code), inkl. D (Loeschung);
#         dazu die Ersatzfaelle: gestagte Loeschung/100-%-Kuerzung unter prompts/ blockt NICHT mehr.
# Teil 2: deterministische Policy-Map-Unit-Checks (Secret und Staging-Enumeration fail-closed)
#         OHNE Git, damit die Failure-Landkarte auch ohne git-Zufall beweisbar ist.
# Ergebnis: EIN gruen/rot-Urteil (gt_summary). Wird von run_golden.sh mitgefuehrt.
GT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
. "$GT_DIR/_fixture.sh"
gt_init  # setzt ROOT (git-toplevel), PY, cd ROOT, Zaehler, EXIT-Trap

KSGATE="$ROOT/scripts/ks_gate.py"
[ -f "$KSGATE" ] || { echo "ks_gate.py fehlt: $KSGATE"; exit 1; }

# --- Temp-Repo mit einer committeten Basis-Datei unter prompts/ + README aufbauen ---
TMP="$(gt_mktemp)"
git -C "$TMP" init -q
git -C "$TMP" config user.email tester@example.invalid
git -C "$TMP" config user.name tester
git -C "$TMP" config commit.gpgsign false
mkdir -p "$TMP/prompts"
printf -- '---\ntitle: base persona\nrole: x\n---\nbody line 1\nbody line 2\nbody line 3\nbody line 4\nbody line 5\nbody line 6\nbody line 7\nbody line 8\n' > "$TMP/prompts/base.md"
printf 'readme\n' > "$TMP/README.md"
git -C "$TMP" add -A >/dev/null 2>&1
git -C "$TMP" commit -qm base >/dev/null 2>&1
BASE="$(git -C "$TMP" rev-parse HEAD 2>/dev/null)"
[ -n "$BASE" ] || { echo "Temp-Repo-Setup fehlgeschlagen (kein BASE)"; exit 1; }

reset_repo() {  # zurueck zur Basis zwischen den Faellen (staged + untracked weg)
    git -C "$TMP" reset -q --hard "$BASE" >/dev/null 2>&1
    git -C "$TMP" clean -fdq >/dev/null 2>&1
}

assert_rc() {  # $1=erwarteter rc  $2=label -- ks_gate MIT cwd=Temp-Repo laufen lassen
    gt_N=$((gt_N + 1))
    _rc=$(cd "$TMP" && "$PY" "$KSGATE" >/dev/null 2>&1; echo $?)
    if [ "$_rc" = "$1" ]; then
        echo "  OK [$_rc] $2"
    else
        echo "  FEHLER erwartet $1 bekam $_rc: $2"
        gt_FAIL=$((gt_FAIL + 1))
    fi
}


echo "== Teil 1: Git-e2e (Secret-Datei, inkl. D; Ersatzfaelle prompts/) =="

# (a) Ersatzfaelle: prompts/ ist kein Schutzbereich mehr -> Loeschung und 100-%-Kuerzung passieren.
git -C "$TMP" rm -q prompts/base.md >/dev/null 2>&1
assert_rc 0 "gestagte Loeschung prompts/base.md (D) -> pass (kein Persona-Schutz mehr)"
reset_repo

printf -- '' > "$TMP/prompts/base.md"
git -C "$TMP" add prompts/base.md >/dev/null 2>&1
assert_rc 0 "100-%-Kuerzung prompts/base.md (M, leer) -> pass (kein Persona-Schutz mehr)"
reset_repo

printf 'kein header\nnur text\n' > "$TMP/prompts/x.md"
git -C "$TMP" add prompts/x.md >/dev/null 2>&1
assert_rc 0 "neue header-lose prompts/x.md -> pass"
reset_repo

# --- SECRET-DATEI (Kern-Fehler und Treffer blocken) ---
printf 'API_KEY=realvalue1234567890\n' > "$TMP/.env"
git -C "$TMP" add -f .env >/dev/null 2>&1
assert_rc 1 "Secret-Datei .env committen -> block"
reset_repo

printf 'API_KEY=changeme\n' > "$TMP/.env.example"
git -C "$TMP" add .env.example >/dev/null 2>&1
assert_rc 0 "Placeholder .env.example -> pass (Template-Ausnahme)"
reset_repo

printf 'public cert body\n' > "$TMP/server.key"
git -C "$TMP" add server.key >/dev/null 2>&1
assert_rc 1 "*.key -> block"
reset_repo

printf 'x=1\n' > "$TMP/notes.txt"
git -C "$TMP" add notes.txt >/dev/null 2>&1
assert_rc 0 "Nicht-Persona/Nicht-Secret -> pass"
reset_repo

printf 'API_KEY=%s%s\n' 'z1234567' '890abcdef' > "$TMP/.env"
git -C "$TMP" add -f .env >/dev/null 2>&1
git -C "$TMP" commit -qm addsecret >/dev/null 2>&1
git -C "$TMP" rm -q .env >/dev/null 2>&1
assert_rc 0 "Secret-Datei-LOESCHUNG (D) -> pass (Loeschen ist harmlos)"
reset_repo

echo "== Teil 2: deterministische Policy-Map (ohne Git) =="
gt_N=$((gt_N + 1))
KSDIR="$ROOT/scripts" "$PY" - <<'PYEOF'
import io, sys, os, contextlib
sys.path.insert(0, os.environ["KSDIR"])
import ks_gate
fails = []

# W13-C1c E1, CF1: Secret-Kern-Ladefehler -> block (Ausfall, kein Fund)
ks_gate._SECRET_ERR = Exception("sim-secret-down")
ks_gate.staged_entries = lambda: [("A", None, ".env")]
f = ks_gate.scan()
if not [x for x in f if x[0] == "block" and x[1] == "secret" and "Pruefung ausgefallen" in x[3]] or \
   [x for x in f if x[0] == "warn" and x[1] == "secret"]:
    fails.append("secret core-err nicht fail-closed: %r" % f)
ks_gate._SECRET_ERR = None

# harmlose Nicht-Secret-Datei -> keine Funde
ks_gate.staged_entries = lambda: [("M", None, "src/app.py")]
if ks_gate.scan():
    fails.append("harmlose Datei erzeugte Funde")

# (e) Staging-Enumeration scheitert -> main() fail-CLOSED (Exit 1)
def _boom():
    raise RuntimeError("sim-git-kaputt")
ks_gate.staged_entries = _boom
with contextlib.redirect_stderr(io.StringIO()):
    rc = ks_gate.main()
if rc != 1:
    fails.append("Staging-Enumeration-Fehler nicht fail-closed: rc=%r" % rc)

if fails:
    for x in fails:
        sys.stderr.write("  DET-FEHLER: %s\n" % x)
    sys.exit(1)
sys.exit(0)
PYEOF
if [ "$?" -eq 0 ]; then
    echo "  OK  Policy-Map (secret fail-closed / Staging-Enumeration fail-closed / harmlos leer)"
else
    echo "  FEHLER Policy-Map-Unit-Checks"
    gt_FAIL=$((gt_FAIL + 1))
fi

echo "----------------------------------------"
gt_summary "check_ks_gate (W-NEU-3 Commit-Backstop)"
