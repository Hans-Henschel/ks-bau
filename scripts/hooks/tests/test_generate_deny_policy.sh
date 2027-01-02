#!/bin/sh
# W-NEU-PERM-PROJ (SYS-NEUTRAL-01) - Golden-Test fuer den Deny-Policy-Generator.
# Prueft: (1) --check ist am committeten Stand gruen, (2) inhaltliche Drift wird erkannt,
# (3) REIHENFOLGE-Drift wird erkannt (Codex-Gegencheck Blockfund 1: "*": "allow" ans Ende
# verschoben haebelt bei OpenCode alle Deny-Regeln davor aus, ein reihenfolge-blinder
# Vergleich wuerde das als "synchron" durchwinken), (4) --write repariert beide Faelle,
# (5) secret.py laedt weiter byte-identische Muster aus derselben Quelle.
# Backup/Restore via EXIT-Trap (gt_init setzt bereits einen -- wir haengen unseren eigenen
# an, der VOR gt_cleanup laeuft) deckt BEIDE Zieldateien ab, nicht nur opencode.json.
GT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
. "$GT_DIR/_fixture.sh"
gt_init

GEN="$PY scripts/generate_deny_policy.py"

_bak_dir=$(gt_mktemp)
cp opencode.json "$_bak_dir/opencode.json.bak"
cp .claude/settings.json "$_bak_dir/settings.json.bak"
_tgp_restore() {
    cp "$_bak_dir/opencode.json.bak" opencode.json 2>/dev/null
    cp "$_bak_dir/settings.json.bak" .claude/settings.json 2>/dev/null
}
trap '_tgp_restore; gt_cleanup' EXIT

# 1) IST-Stand muss synchron sein.
$GEN >/dev/null 2>&1
gt_note_result $? "Check gruen am committeten Stand"

# 2) Inhaltliche Drift kuenstlich erzeugen (opencode.json) -> Exit 1.
"$PY" - <<'EOF'
import json
p = "opencode.json"
data = json.loads(open(p, encoding="utf-8").read())
data["permission"]["read"]["*.pem"] = "allow"
open(p, "w", encoding="utf-8").write(json.dumps(data, indent=2, ensure_ascii=False))
EOF
$GEN >/dev/null 2>&1
_content_drift_rc=$?
gt_N=$((gt_N + 1))
if [ "$_content_drift_rc" = "1" ]; then
    echo "  OK  Inhaltliche Drift wird erkannt (Exit 1)"
else
    echo "  FEHLER erwartet Exit 1 bei inhaltlicher Drift, bekam $_content_drift_rc"
    gt_FAIL=$((gt_FAIL + 1))
fi
_tgp_restore

# 3) REIHENFOLGE-Drift: "*": "allow" in permission.read ans Ende verschieben (Inhalt
#    identisch, Reihenfolge geaendert) -> muss ALS DRIFT erkannt werden (Codex Blockfund 1).
#    Bewusst `read`, nicht `bash`: permission.bash fuehrt seit der Sperr-Abriss-Welle (24b3f5acb)
#    nur noch {"*": "allow"} -- bei einem Eintrag gibt es keine Reihenfolge, die driften koennte.
"$PY" - <<'EOF'
import json
p = "opencode.json"
data = json.loads(open(p, encoding="utf-8").read())
sect = data["permission"]["read"]
assert len(sect) > 1, "Fall 3 braucht einen Abschnitt mit mehreren Eintraegen"
star = sect.pop("*")
sect["*"] = star  # ans Ende verschieben, sonst identischer Inhalt
open(p, "w", encoding="utf-8").write(json.dumps(data, indent=2, ensure_ascii=False))
EOF
$GEN >/dev/null 2>&1
_order_drift_rc=$?
gt_N=$((gt_N + 1))
if [ "$_order_drift_rc" = "1" ]; then
    echo "  OK  Reihenfolge-Drift wird erkannt (Exit 1) -- '*: allow' ans Ende ist ein echter Sicherheitsfall"
else
    echo "  FEHLER erwartet Exit 1 bei Reihenfolge-Drift ('*: allow' ans Ende), bekam $_order_drift_rc -- WAERE eine stille Schutzluecke"
    gt_FAIL=$((gt_FAIL + 1))
fi
_tgp_restore

# 4) --write repariert (nach erneuter kuenstlicher Drift).
"$PY" - <<'EOF'
import json
p = "opencode.json"
data = json.loads(open(p, encoding="utf-8").read())
data["permission"]["read"]["*.key"] = "allow"
open(p, "w", encoding="utf-8").write(json.dumps(data, indent=2, ensure_ascii=False))
EOF
$GEN --write >/dev/null 2>&1
$GEN >/dev/null 2>&1
gt_note_result $? "--write repariert Drift wieder auf gruen"
_tgp_restore

# 5) Claude-seitige Drift wird ebenfalls erkannt (nicht nur OpenCode).
"$PY" - <<'EOF'
import json
p = ".claude/settings.json"
data = json.loads(open(p, encoding="utf-8").read())
data["permissions"]["deny"].append("Read(irgendwas-erfundenes)")
open(p, "w", encoding="utf-8").write(json.dumps(data, indent=2, ensure_ascii=False))
EOF
$GEN >/dev/null 2>&1
_claude_drift_rc=$?
gt_N=$((gt_N + 1))
if [ "$_claude_drift_rc" = "1" ]; then
    echo "  OK  Claude-seitige Drift wird erkannt (Exit 1)"
else
    echo "  FEHLER erwartet Exit 1 bei Claude-Drift, bekam $_claude_drift_rc"
    gt_FAIL=$((gt_FAIL + 1))
fi
_tgp_restore

# 6) secret.py-Muster stammen aus derselben Quelle (kein zweiter Hand-Spiegel).
"$PY" - <<'EOF'
import json, re, sys
sys.path.insert(0, "scripts/hooks")
from checks import secret

policy = json.loads(open("scripts/hooks/deny_policy.json", encoding="utf-8").read())
alts = [r["basename_regex"] for r in policy["resources"] if r.get("category") == "secret-read"]
expect = re.compile(r"^(?:" + "|".join(alts) + r")$", re.IGNORECASE)
assert secret._SECRET_NAME.pattern == expect.pattern, "secret.py-Muster weicht von deny_policy.json ab"
assert secret._is_secret("G:/config.txt") is True
assert secret._is_secret(".env.example") is False
# W12-D3 (#6038): Anmelde-Ort von Codex gesperrt, harmlose Nachbar-Datei frei (Entscheid 2027-01-01).
assert secret._is_secret("~/.codex/auth.json") is True
assert secret._is_secret("~/.codex/config.toml") is False
EOF
gt_note_result $? "secret.py laedt Muster 1:1 aus deny_policy.json"

gt_summary "test_generate_deny_policy"
