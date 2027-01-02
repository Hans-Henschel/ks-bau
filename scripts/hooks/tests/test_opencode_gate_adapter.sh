#!/bin/sh
# SYS-NEUTRAL-01 W-NEU-5 - Golden fuer scripts/hooks/opencode_gate_adapter.py.
# Synthetische stdin-JSON-Payloads (wie der echte .opencode/plugins/ks_gate_hook/index.js sie baut:
# {"tool","args","cwd"}), dieselben Block-/Durchlass-Faelle wie die bestehenden Claude-Golden-
# Tests (Hauptordner-Schreiben, harmlose Edits/Bash-Befehle als Durchlass-Kontrolle).
# W-SPERRABRISS-E1A: die Secret-Suche-Faelle belegen jetzt den Durchlass (Suchen sind frei).
# W-SPERRABRISS-E3A1: Persona-Faelle raus (Persona-Schutz entfernt); Fall 2 belegt jetzt den
# Durchlass eines frueher gesperrten >50%-Cuts.
#
# FIX 2026-07-20 (Codex-Gegencheck-Fund #1 + #8): "patch" war NIE ein echter OpenCode-Tool-Name.
# Re-verifiziert gegen den echten Quellcode (github.com/anomalyco/opencode,
# packages/opencode/src/tool/apply_patch.ts) + opencode.ai/docs/tools/: das dritte Datei-Edit-Tool
# heisst "apply_patch" und liefert seinen Patch-Text im Feld "patchText" (V4A-Format, mehrere
# Dateien pro Aufruf moeglich) - KEIN "filePath". Faelle 11-13 unten testen das jetzt gegen den
# echten Tool-/Feld-Namen (vorher gar nicht abgedeckt).
# Aufruf: sh scripts/hooks/tests/test_opencode_gate_adapter.sh
GT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
. "$GT_DIR/_fixture.sh"
gt_init

ADAPTER="$ROOT/scripts/hooks/opencode_gate_adapter.py"
[ -f "$ADAPTER" ] || { echo "Adapter fehlt: $ADAPTER"; exit 1; }

TMP="$(gt_mktemp)"
# gt_mktemp liefert einen MSYS-Pfad (/tmp/...). Der Python-Adapter laeuft als natives Windows-
# Python und wuerde "/tmp/..." fehlinterpretieren (als <aktuelles-Laufwerk>:\tmp\..., nicht die
# echte MSYS-Temp-Zuordnung) -> auf den Windows-Pfad umwandeln (pwd -W), damit filePath/cwd im
# JSON-Payload fuer den Adapter dieselbe reale Datei treffen wie das Test-Setup unten.
TMP="$(cd "$TMP" && pwd -W)"
"$PY" - "$TMP" <<'PYEOF'
import os, sys
d = sys.argv[1]
os.makedirs(os.path.join(d, "prompts"), exist_ok=True)
os.makedirs(os.path.join(d, "fake_main", "01_Agent"), exist_ok=True)
with open(os.path.join(d, "prompts", "base.md"), "w", encoding="utf-8") as f:
    f.write("---\ntitle: base\n---\n" + "\n".join("body%d" % i for i in range(1, 9)) + "\n")
with open(os.path.join(d, "notes.txt"), "w", encoding="utf-8") as f:
    f.write("harmless\n")
PYEOF

run_adapter() {  # $1=json stdin -> gibt rc zurueck (stdout/stderr verworfen)
    printf '%s' "$1" | "$PY" "$ADAPTER" >/dev/null 2>&1
    echo $?
}

echo "== prompts/-Dateien (Edit-Tool, kein Persona-Schutz mehr) =="

# 2) >50%-Cut (write, ganze Datei durch 2 Zeilen ersetzen) -> pass (W-SPERRABRISS-E3A1)
J='{"tool":"write","args":{"filePath":"__TMP__/prompts/base.md","content":"---\ntitle: base\n---\n"},"cwd":"__TMP__"}'
J=$(printf '%s' "$J" | sed "s#__TMP__#$TMP#g")
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "0" ] && echo 0 || echo 1) ">50%-Cut prompts/base.md (opencode write) -> pass (rc=$RC)"

# 3) Neue Persona MIT Header -> pass (Neuanlage, kein Cut)
J='{"tool":"write","args":{"filePath":"__TMP__/prompts/newp.md","content":"---\nname: y\n---\nalpha\n"},"cwd":"__TMP__"}'
J=$(printf '%s' "$J" | sed "s#__TMP__#$TMP#g")
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "0" ] && echo 0 || echo 1) "Neue Persona mit Header (opencode write) -> pass (rc=$RC)"

echo "== Hauptordner (Edit-Tool) =="

# 4) Schreiben in Hauptordner-Segment -> block
J='{"tool":"write","args":{"filePath":"__TMP__/fake_main/01_Agent/x.txt","content":"hi"},"cwd":"__TMP__"}'
J=$(printf '%s' "$J" | sed "s#__TMP__#$TMP#g")
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "2" ] && echo 0 || echo 1) "Hauptordner-Ziel (opencode write) -> block (rc=$RC)"

echo "== Shell-Kanal (bash-Tool) =="

# 6) Schreiben in Hauptordner via Shell -> block
J='{"tool":"bash","args":{"command":"echo x > __TMP__/fake_main/01_Agent/y.txt"},"cwd":"__TMP__"}'
J=$(printf '%s' "$J" | sed "s#__TMP__#$TMP#g")
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "2" ] && echo 0 || echo 1) "Shell-Redirect in Hauptordner (opencode bash) -> block (rc=$RC)"

echo "== Suchen sind frei (W-SPERRABRISS-E1A; frueher Secret-Suche W-REGELSCHRIFT-W3-E8) =="
"$PY" - "$TMP" <<'PYEOF'
import os, sys
d = sys.argv[1]
os.makedirs(os.path.join(d, "e8_docs"), exist_ok=True)
with open(os.path.join(d, "e8_docs", "readme.md"), "w", encoding="utf-8") as f:
    f.write("Erwaehnung von .env, kein Geheimnis\n")
# Nur ein Ordner-NAME im Geheimnis-Muster - keine echte Geheimnis-Datei.
os.makedirs(os.path.join(d, "e8_sec", "probe.key"), exist_ok=True)
PYEOF

# 6g) e8_docs gibt es NUR unter __TMP__: "pass" belegt zugleich, dass das Payload-cwd im Kern ankommt.
J='{"tool":"bash","args":{"command":"grep -rn \".env\" e8_docs"},"cwd":"__TMP__"}'
J=$(printf '%s' "$J" | sed "s#__TMP__#$TMP#g")
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "0" ] && echo 0 || echo 1) "Suchmuster .env ueber Ordner (Payload-cwd) -> pass (rc=$RC)"

# 6h) Gleicher Befehl, anderes Payload-cwd -> frei (kein Such-Riegel mehr).
J='{"tool":"bash","args":{"command":"grep -rn \".env\" e8_docs"},"cwd":"__TMP__/prompts"}'
J=$(printf '%s' "$J" | sed "s#__TMP__#$TMP#g")
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "0" ] && echo 0 || echo 1) "Gleiche Suche, abweichendes Payload-cwd -> pass (rc=$RC)"

# 6i) Suche ueber den Arbeitsordner -> frei
J='{"tool":"bash","args":{"command":"grep -r \"API_KEY\" ."},"cwd":"__TMP__"}'
J=$(printf '%s' "$J" | sed "s#__TMP__#$TMP#g")
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "0" ] && echo 0 || echo 1) "grep -r API_KEY . (Arbeitsordner) -> pass (rc=$RC)"

# 6j) Suche ohne Ziel -> frei
J='{"tool":"bash","args":{"command":"grep -r \"API_KEY\""},"cwd":"__TMP__"}'
J=$(printf '%s' "$J" | sed "s#__TMP__#$TMP#g")
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "0" ] && echo 0 || echo 1) "grep -r API_KEY ohne Ziel -> pass (rc=$RC)"

# 6k) Suche ueber Ordner mit Schluessel-Namen -> frei
J='{"tool":"bash","args":{"command":"grep -rn API_KEY e8_sec"},"cwd":"__TMP__"}'
J=$(printf '%s' "$J" | sed "s#__TMP__#$TMP#g")
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "0" ] && echo 0 || echo 1) "Suche ueber Ordner mit Schluessel-Namen -> pass (rc=$RC)"

echo "== Git-Stash (W-SKILLS-KERN-1, Paritaet zum Claude-Kanal) =="

# 6b) git stash push -> block
J='{"tool":"bash","args":{"command":"git stash push -m x"}}'
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "2" ] && echo 0 || echo 1) "git stash push (opencode bash) -> block (rc=$RC)"

# 6c) git stash create -> block
J='{"tool":"bash","args":{"command":"git stash create"}}'
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "2" ] && echo 0 || echo 1) "git stash create (opencode bash) -> block (rc=$RC)"

# 6d) verschachtelt via bash -lc -> block
J='{"tool":"bash","args":{"command":"bash -lc \"git stash create\""}}'
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "2" ] && echo 0 || echo 1) "git stash create verschachtelt via bash -lc (opencode bash) -> block (rc=$RC)"

# 6e) git stash list -> pass (Diagnose muss moeglich bleiben)
J='{"tool":"bash","args":{"command":"git stash list"}}'
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "0" ] && echo 0 || echo 1) "git stash list (opencode bash) -> pass (rc=$RC)"

# 6f) git stash show -> pass (Diagnose muss moeglich bleiben)
J='{"tool":"bash","args":{"command":"git stash show"}}'
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "0" ] && echo 0 || echo 1) "git stash show (opencode bash) -> pass (rc=$RC)"

echo "== Durchlass-Kontrolle =="

# 7) harmloser Edit -> pass
J='{"tool":"edit","args":{"filePath":"__TMP__/notes.txt","oldString":"harmless","newString":"changed"},"cwd":"__TMP__"}'
J=$(printf '%s' "$J" | sed "s#__TMP__#$TMP#g")
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "0" ] && echo 0 || echo 1) "Harmloser Edit (notes.txt) -> pass (rc=$RC)"

# 8) harmloser Bash-Befehl -> pass
J='{"tool":"bash","args":{"command":"echo hallo"},"cwd":"__TMP__"}'
J=$(printf '%s' "$J" | sed "s#__TMP__#$TMP#g")
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "0" ] && echo 0 || echo 1) "Harmloser Bash-Befehl -> pass (rc=$RC)"

# 9) normales Leseziel -> pass (Schluessel-Policy prueft read)
J='{"tool":"read","args":{"filePath":"__TMP__/prompts/base.md"},"cwd":"__TMP__"}'
J=$(printf '%s' "$J" | sed "s#__TMP__#$TMP#g")
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "0" ] && echo 0 || echo 1) "Normales Leseziel (read, Schluessel-Policy) -> pass (rc=$RC)"

# 10) kaputtes/leeres stdin ohne Gefahrenwort -> pass mit Ausfallmeldung (W13-C3a)
RC=$(run_adapter "")
gt_note_result $([ "$RC" = "0" ] && echo 0 || echo 1) "Leeres stdin -> pass mit Meldung (rc=$RC)"

echo "== apply_patch (echter opencode-Tool-Name, Feld patchText) =="

# 12) apply_patch Add File mit intaktem Header -> pass (Neuanlage)
PATCH12=$(printf '*** Begin Patch\n*** Add File: prompts/new2.md\n+---\n+name: y\n+---\n+alpha\n*** End Patch')
J=$("$PY" - "$TMP" "$PATCH12" <<'PYEOF'
import json, sys
tmp, patch = sys.argv[1], sys.argv[2]
print(json.dumps({"tool": "apply_patch", "args": {"patchText": patch}, "cwd": tmp}))
PYEOF
)
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "0" ] && echo 0 || echo 1) "Neue Persona mit Header (opencode apply_patch Add File) -> pass (rc=$RC)"

# 13) apply_patch Add File im Hauptordner-Segment -> block
PATCH13=$(printf '*** Begin Patch\n*** Add File: fake_main/01_Agent/x.txt\n+hello\n*** End Patch')
J=$("$PY" - "$TMP" "$PATCH13" <<'PYEOF'
import json, sys
tmp, patch = sys.argv[1], sys.argv[2]
print(json.dumps({"tool": "apply_patch", "args": {"patchText": patch}, "cwd": tmp}))
PYEOF
)
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "2" ] && echo 0 || echo 1) "Hauptordner-Ziel (opencode apply_patch Add File) -> block (rc=$RC)"

echo "== apply_patch mit fehlendem/leerem Patch-Feld (Schema-Drift-Fall) =="

# 14) W13-C3a/V7: fehlendes patchText ist Ausfall, ohne Loeschwort kein Halt.
# Die Gegenprobe unten behaelt den Halt bei Loeschen; keine allgemeine Abschwaechung.
J=$("$PY" - "$TMP" <<'PYEOF'
import json, sys
tmp = sys.argv[1]
print(json.dumps({"tool": "apply_patch", "args": {"someOtherField": "x"}, "cwd": tmp}))
PYEOF
)
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "0" ] && echo 0 || echo 1) "apply_patch ohne patchText-Feld -> pass mit Meldung (rc=$RC)"
J='{"tool":"apply_patch","args":{"someOtherField":"rm fixture"}}'
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "2" ] && echo 0 || echo 1) "apply_patch ohne patchText, Loeschwort -> block (rc=$RC)"

# 15) W13-C3a/V7: leeres patchText meldet statt Harmlosem zu sperren;
# die Loeschwort-Gegenprobe muss weiterhin sperren.
J=$("$PY" - "$TMP" <<'PYEOF'
import json, sys
tmp = sys.argv[1]
print(json.dumps({"tool": "apply_patch", "args": {"patchText": "   "}, "cwd": tmp}))
PYEOF
)
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "0" ] && echo 0 || echo 1) "apply_patch mit leerem patchText -> pass mit Meldung (rc=$RC)"
J='{"tool":"apply_patch","args":{"patchText":"   ","other":"rm fixture"}}'
RC=$(run_adapter "$J")
gt_note_result $([ "$RC" = "2" ] && echo 0 || echo 1) "apply_patch leer, Loeschwort -> block (rc=$RC)"

echo "----------------------------------------"
gt_summary "test_opencode_gate_adapter (W-NEU-5)"
