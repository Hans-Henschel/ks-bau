#!/bin/sh
# SYS-NEUTRAL-01 W-NEU-5 - Golden fuer scripts/hooks/codex_gate_adapter.py.
# Synthetische stdin-JSON-Payloads im verifizierten Codex-PreToolUse-Format (tool_name/
# tool_input/cwd, WebFetch learn.chatgpt.com/docs/hooks 2026-07-19), dieselben Block-/
# Durchlass-Faelle wie die bestehenden Claude-Golden-Tests. Rein additiv.
#
# FIX 2026-07-20 (Codex-Gegencheck-Fund #2 + #8): apply_patch-Faelle nutzen jetzt das
# tool_input-Feld "command" (nicht "input") - re-verifiziert per WebFetch learn.chatgpt.com/
# docs/hooks (2026-07-20): "Bash and apply_patch use tool_input.command". Vorher testeten diese
# Faelle ein Feld, das der echte Codex-Payload nie befuellt (Golden blieb gruen, obwohl der
# reale Pfad offen war) - jetzt gegen den echten Feldnamen.
# W-SPERRABRISS-E1A: die Secret-Suche-Faelle belegen jetzt den Durchlass (Suchen sind frei).
# W-SPERRABRISS-E3A1: Persona-Faelle raus (Persona-Schutz entfernt); Fall 1 belegt jetzt den
# Durchlass einer frueher gesperrten Header-Zerstoerung.
# Aufruf: sh scripts/hooks/tests/test_codex_gate_adapter.sh
GT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
. "$GT_DIR/_fixture.sh"
gt_init

ADAPTER="$ROOT/scripts/hooks/codex_gate_adapter.py"
[ -f "$ADAPTER" ] || { echo "Adapter fehlt: $ADAPTER"; exit 1; }

TMP="$(gt_mktemp)"
# Siehe test_opencode_gate_adapter.sh: MSYS-Pfad -> Windows-Pfad (pwd -W), sonst loest das
# native Windows-Python filePath/cwd im JSON-Payload falsch auf.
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

# Codex-Vertrag (gemessen 0.144.1): Nein = Exit 0 + stdout {"decision":"block",...}; Durchlass =
# Exit 0 + KEIN decision:block. Ausgabe: "<rc>:<block|pass>".
run_adapter() {  # $1=payload-json-file -> "rc:block|pass"
    _OUT="$("$PY" "$ADAPTER" < "$1" 2>/dev/null)"
    _RC=$?
    if printf '%s' "$_OUT" | grep -q '"decision": *"block"'; then _V=block; else _V=pass; fi
    echo "$_RC:$_V"
}

# Payloads werden je als Python-Skript gebaut (JSON-Dumping statt Shell-Quoting - robuster fuer
# Mehrzeilen-Patch-Bodies mit Sonderzeichen).
mk_payload() {  # $1=out-file $2=tool_name $3=input-key $4=input-value(-datei) $5=cwd
    "$PY" - "$1" "$2" "$3" "$4" "$5" <<'PYEOF'
import json, sys
out, tool_name, key, val_file, cwd = sys.argv[1:6]
with open(val_file, "r", encoding="utf-8") as f:
    val = f.read()
payload = {"tool_name": tool_name, "tool_input": {key: val}, "cwd": cwd}
with open(out, "w", encoding="utf-8") as f:
    json.dump(payload, f)
PYEOF
}

VAL="$TMP/.val.txt"
PAY="$TMP/.payload.json"

echo "== prompts/-Dateien (apply_patch, kein Persona-Schutz mehr) =="

# 1) Update File: Header-Zerstoerung -> pass (Persona-Schutz entfernt, W-SPERRABRISS-E3A1)
cat > "$VAL" <<'EOF'
*** Begin Patch
*** Update File: prompts/base.md
@@
 ---
-title: base
----
+nothing
*** End Patch
EOF
mk_payload "$PAY" "apply_patch" "command" "$VAL" "$TMP"
RC=$(run_adapter "$PAY")
gt_note_result $([ "$RC" = "0:pass" ] && echo 0 || echo 1) "Header-Zerstoerung prompts/base.md (apply_patch Update File) -> pass (rc=$RC)"

# 3) Add File mit intaktem Header -> pass (Neuanlage)
cat > "$VAL" <<'EOF'
*** Begin Patch
*** Add File: prompts/new.md
+---
+name: y
+---
+alpha
*** End Patch
EOF
mk_payload "$PAY" "apply_patch" "command" "$VAL" "$TMP"
RC=$(run_adapter "$PAY")
gt_note_result $([ "$RC" = "0:pass" ] && echo 0 || echo 1) "Neue Persona mit Header (apply_patch Add File) -> pass (rc=$RC)"

# 4) Harmloser Body-Edit (kein Header-Touch, kein Cut) -> pass
cat > "$VAL" <<'EOF'
*** Begin Patch
*** Update File: prompts/base.md
@@
 body1
-body2
+body2x
 body3
*** End Patch
EOF
mk_payload "$PAY" "apply_patch" "command" "$VAL" "$TMP"
RC=$(run_adapter "$PAY")
gt_note_result $([ "$RC" = "0:pass" ] && echo 0 || echo 1) "Harmloser Body-Edit (apply_patch Update File) -> pass (rc=$RC)"

echo "== Hauptordner (apply_patch) =="

# 5) Add File im Hauptordner-Segment -> block
cat > "$VAL" <<'EOF'
*** Begin Patch
*** Add File: fake_main/01_Agent/x.txt
+hello
*** End Patch
EOF
mk_payload "$PAY" "apply_patch" "command" "$VAL" "$TMP"
RC=$(run_adapter "$PAY")
gt_note_result $([ "$RC" = "0:block" ] && echo 0 || echo 1) "Hauptordner-Ziel (apply_patch Add File) -> block (rc=$RC)"

echo "== Shell-Kanal (Bash) =="

printf 'echo x > %s/fake_main/01_Agent/y.txt' "$TMP" > "$VAL"
mk_payload "$PAY" "Bash" "command" "$VAL" "$TMP"
RC=$(run_adapter "$PAY")
gt_note_result $([ "$RC" = "0:block" ] && echo 0 || echo 1) "Shell-Redirect in Hauptordner (Bash) -> block (rc=$RC)"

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

# e8_docs gibt es NUR unter $TMP: "pass" belegt zugleich, dass das Payload-cwd im Kern ankommt.
printf 'grep -rn ".env" e8_docs' > "$VAL"
mk_payload "$PAY" "Bash" "command" "$VAL" "$TMP"
RC=$(run_adapter "$PAY")
gt_note_result $([ "$RC" = "0:pass" ] && echo 0 || echo 1) "Suchmuster .env ueber Ordner (Payload-cwd) -> pass (rc=$RC)"

# Gleicher Befehl, anderes Payload-cwd -> frei (kein Such-Riegel mehr).
mk_payload "$PAY" "Bash" "command" "$VAL" "$TMP/prompts"
RC=$(run_adapter "$PAY")
gt_note_result $([ "$RC" = "0:pass" ] && echo 0 || echo 1) "Gleiche Suche, abweichendes Payload-cwd -> pass (rc=$RC)"

printf 'grep -r "API_KEY" .' > "$VAL"
mk_payload "$PAY" "Bash" "command" "$VAL" "$TMP"
RC=$(run_adapter "$PAY")
gt_note_result $([ "$RC" = "0:pass" ] && echo 0 || echo 1) "grep -r API_KEY . (Arbeitsordner) -> pass (rc=$RC)"

printf 'grep -r "API_KEY"' > "$VAL"
mk_payload "$PAY" "Bash" "command" "$VAL" "$TMP"
RC=$(run_adapter "$PAY")
gt_note_result $([ "$RC" = "0:pass" ] && echo 0 || echo 1) "grep -r API_KEY ohne Ziel -> pass (rc=$RC)"

printf 'grep -rn API_KEY e8_sec' > "$VAL"
mk_payload "$PAY" "Bash" "command" "$VAL" "$TMP"
RC=$(run_adapter "$PAY")
gt_note_result $([ "$RC" = "0:pass" ] && echo 0 || echo 1) "Suche ueber Ordner mit Schluessel-Namen -> pass (rc=$RC)"

echo "== Durchlass-Kontrolle =="

printf 'echo hallo' > "$VAL"
mk_payload "$PAY" "Bash" "command" "$VAL" "$TMP"
RC=$(run_adapter "$PAY")
gt_note_result $([ "$RC" = "0:pass" ] && echo 0 || echo 1) "Harmloser Bash-Befehl -> pass (rc=$RC)"

# irrelevantes Tool (MCP-Pfad) -> pass
"$PY" - "$PAY" <<PYEOF
import json
json.dump({"tool_name": "mcp__foo__bar", "tool_input": {}, "cwd": "$TMP"}, open(r"$PAY", "w"))
PYEOF
RC=$(run_adapter "$PAY")
gt_note_result $([ "$RC" = "0:pass" ] && echo 0 || echo 1) "Irrelevantes Tool (MCP) -> pass (rc=$RC)"

_OUT="$(printf '' | "$PY" "$ADAPTER" 2>/dev/null)"; _RC=$?
if printf '%s' "$_OUT" | grep -q '"decision": *"block"'; then _V=block; else _V=pass; fi
RC="$_RC:$_V"
gt_note_result $([ "$RC" = "0:pass" ] && echo 0 || echo 1) "Leeres stdin -> fail-open pass (rc=$RC)"

echo "== apply_patch mit fehlendem/leerem Patch-Feld (Schema-Drift-Fall) =="

# apply_patch erkannt, aber kein bekanntes tool_input-Feld liefert Text -> BLOCK (fail-closed,
# nicht mehr stilles Allow - Ziel ist unbestimmbar, koennte Hauptordner sein)
"$PY" - "$PAY" <<PYEOF
import json
json.dump({"tool_name": "apply_patch", "tool_input": {"someOtherField": "x"}, "cwd": "$TMP"}, open(r"$PAY", "w"))
PYEOF
RC=$(run_adapter "$PAY")
gt_note_result $([ "$RC" = "0:block" ] && echo 0 || echo 1) "apply_patch ohne extrahierbares Feld -> fail-closed block (rc=$RC)"

# apply_patch erkannt, command-Feld vorhanden aber leer/whitespace -> BLOCK
"$PY" - "$PAY" <<PYEOF
import json
json.dump({"tool_name": "apply_patch", "tool_input": {"command": "   "}, "cwd": "$TMP"}, open(r"$PAY", "w"))
PYEOF
RC=$(run_adapter "$PAY")
gt_note_result $([ "$RC" = "0:block" ] && echo 0 || echo 1) "apply_patch mit leerem command -> fail-closed block (rc=$RC)"

echo "== apply_patch Move to: (Audit 2026-10-16) =="

# Move-Ziel im Hauptordner-Segment -> block (Quelle harmlos)
cat > "$VAL" <<'EOF2'
*** Begin Patch
*** Update File: notes.txt
*** Move to: fake_main/01_Agent/moved.txt
@@
-harmless
+harmless
*** End Patch
EOF2
mk_payload "$PAY" "apply_patch" "command" "$VAL" "$TMP"
RC=$(run_adapter "$PAY")
gt_note_result $([ "$RC" = "0:block" ] && echo 0 || echo 1) "Move to Hauptordner (apply_patch) -> block (rc=$RC)"

# Move innerhalb des Worktrees (kein Hauptordner-Pfad) -> pass
cat > "$VAL" <<'EOF2'
*** Begin Patch
*** Update File: notes.txt
*** Move to: notes_moved.txt
@@
-harmless
+harmless
*** End Patch
EOF2
mk_payload "$PAY" "apply_patch" "command" "$VAL" "$TMP"
RC=$(run_adapter "$PAY")
gt_note_result $([ "$RC" = "0:pass" ] && echo 0 || echo 1) "Move innerhalb Worktree (apply_patch) -> pass (rc=$RC)"

echo "== Reines Ausgabeformat (nur decision + reason) =="
cat > "$VAL" <<'EOF2'
*** Begin Patch
*** Add File: fake_main/01_Agent/x.txt
+hello
*** End Patch
EOF2
mk_payload "$PAY" "apply_patch" "command" "$VAL" "$TMP"
FMT=$("$PY" "$ADAPTER" < "$PAY" 2>/dev/null | "$PY" -c "
import json, sys
d = json.loads(sys.stdin.read())
ok = isinstance(d, dict) and set(d) == {'decision', 'reason'} and d['decision'] == 'block' and d['reason']
print('ok' if ok else 'bad')
")
gt_note_result $([ "$FMT" = "ok" ] && echo 0 || echo 1) "Block-Ausgabe = genau ein JSON-Objekt {decision, reason}, kein hookSpecificOutput ($FMT)"
FMT=$(printf 'echo x > %s/fake_main/01_Agent/y.txt' "$TMP" > "$VAL"; mk_payload "$PAY" "Bash" "command" "$VAL" "$TMP"; "$PY" "$ADAPTER" < "$PAY" 2>/dev/null | "$PY" -c "
import json, sys
d = json.loads(sys.stdin.read())
print('ok' if set(d) == {'decision', 'reason'} and d['decision'] == 'block' else 'bad')
")
gt_note_result $([ "$FMT" = "ok" ] && echo 0 || echo 1) "Bash-Block-Ausgabe: nur decision + reason ($FMT)"

echo "----------------------------------------"
gt_summary "test_codex_gate_adapter (W-NEU-5)"
