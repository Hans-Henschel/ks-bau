#!/bin/sh
# SYS-NEUTRAL-01 W-NEU-1 - Direkter Unit-Test des GETEILTEN Shell-Schreib-Scanners
# scripts/hooks/_shell_write_scan.py (Herz des Shell-Zweigs von mainfolder_protect_block; der
# Persona-Konsument ist seit W-SPERRABRISS-E3A1 entfernt). Bisher nur INDIREKT ueber die Konsumenten geprueft ->
# ein Scanner-Regress schlug erst ueber einen Konsumenten durch. Hier mit SYNTHETISCHEN Praedikaten (Schutz-Segment "guard",
# Datei-Ziel = .md-unter-guard) isoliert, damit die Tokenizer-/Ziel-Familien-Logik direkt HIER
# rot wird. Friert das heutige Scanner-Verhalten ein. Rein additiv, aendert nichts.
# Aufruf: sh scripts/hooks/tests/test_shell_write_scan.sh   (Exit 0 = alles gruen, 1 = Fehler)
GT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
. "$GT_DIR/_fixture.sh"
gt_init

"$PY" - <<'EOFPY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("sws", "scripts/hooks/_shell_write_scan.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

def segs(p):
    return [x.lower() for x in str(p).replace("\\", "/").split("/") if x]
def is_path_target(p):          # breites Praedikat: irgendein "guard"-Segment im Pfad
    return "guard" in segs(p)
def is_file_target(p):          # enges Praedikat: .md-Datei unter guard (getrennte Praedikate)
    return is_path_target(p) and str(p).lower().endswith(".md")

def w(cmd):
    return m.writes_protected_shell(cmd, is_file_target=is_file_target, is_path_target=is_path_target)

cases = [
    # --- Output-Redirect nutzt das DATEI-Praedikat (.md), nicht das Pfad-Praedikat ---
    (True,  "echo x > guard/a.md"),
    (False, "echo x > guard/a.txt"),        # guard-Segment, aber kein .md -> file_target False
    (False, "echo x > other/a.md"),         # .md, aber nicht guard
    (True,  "echo x >> guard/a.md"),
    (True,  ": > guard/a.md"),
    # --- ANY_ARG_DESTROYERS nutzen das PFAD-Praedikat (jedes Arg) ---
    (True,  "rm guard/a.txt"),              # kein .md, aber guard-Segment -> path_target True
    (True,  "rm -rf guard"),
    (True,  "mv new guard/a.md"),
    (True,  "touch guard/x"),
    (True,  "mkdir guard/sub"),
    (True,  "unlink guard/a.md"),
    (False, "rm other/x"),
    # --- DEST_WRITERS: nur das ZIEL zaehlt (Quelle lesen/sichern ist harmlos) ---
    (True,  "cp t.md guard/a.md"),
    (True,  "cp -t guard src.md"),
    (False, "cp guard/a.md backup/"),       # guard = Quelle -> ok
    # --- PS_FILE_WRITERS: -Path/Positions-Ziel, nicht -Value-Inhalt ---
    (True,  "Set-Content guard/a.md -Value y"),
    (True,  "Set-Content -Path:guard/a.md -Value y"),
    (False, "Set-Content log.txt -Value guard/a.md"),
    # --- INPLACE_EDITORS: nur mit -i ---
    (True,  "sed -i s/a/b/ guard/a.md"),
    (False, "sed s/a/b/ guard/a.md"),
    (True,  "perl -pi -e s/a/b/ guard/a.md"),
    # --- DOWNLOAD_WRITERS: Schreib-/Ziel-Flags ja, Lese-/Upload-Flags nein ---
    (True,  "curl -o guard/a.md https://x.invalid"),
    (True,  "wget -P guard https://x.invalid/f"),
    (False, "curl -T guard/a.md https://x.invalid"),   # -T = Upload (lesen) -> ok
    (False, "curl -o /tmp/x https://x.invalid"),
    # --- dd ---
    (True,  "dd if=/dev/null of=guard/a.md"),
    # --- Archiv: Extrahieren INS Ziel blockt, Erzeugen liest nur ---
    (True,  "tar -xf a.tar -C guard"),
    (False, "tar -cf out.tar -C guard ."),   # CREATE liest aus guard -> kein Block
    (True,  "tar -cf guard/out.tar ."),      # CREATE schreibt Archiv IN guard
    (True,  "zip guard/a.zip src"),
    (True,  "unzip a.zip -d guard"),
    # --- Nested Shell: eingebettetes Kommando wird rekursiv gescannt ---
    (True,  'bash -c "rm guard/a.md"'),
    (True,  "powershell -Command Set-Content guard/a.md -Value y"),
    # --- Wrapper: sudo/env/timeout-Dauer werden uebersprungen, echtes Kommando geprueft ---
    (True,  "sudo rm guard/a.md"),
    (True,  "timeout 5s rm guard/a.md"),
    (True,  "env FOO=bar rm guard/a.md"),
    # --- git ausgenommen (kein Schreiber), aber git-REDIRECT wird erkannt ---
    (False, "git rm guard/a.md"),
    (True,  "git diff > guard/a.md"),
    # --- Multiline segmentiert; Heredoc-Body wird uebersprungen ---
    (True,  "ls\nrm guard/a.md"),
    (False, "cat > other/a.md <<EOF\nrm guard/b.md\nEOF"),  # Ziel other (kein .md-guard), Body kein Befehl
    # --- harmlos ---
    (False, "ls -la"),
    (False, "cat guard/a.md"),              # lesen
    (False, "grep foo guard/a.md"),
]
bad = 0
for exp, cmd in cases:
    got = w(cmd)
    if got != exp:
        bad += 1
        print("  FEHLER %r erwartet=%s got=%s" % (cmd, exp, got))

# --- Zweite Praedikat-Konfiguration: MAINFOLDER-Variante (is_file_target == is_path_target,
# KEINE .md-Einschraenkung; Codex-H2). Testet den Scanner-Codepfad, den die guard-Konfig oben
# NICHT beruehrt: hier blockt ein Redirect auf JEDE Datei im Schutz-Segment, nicht nur .md. ---
def is_seg_only(p):
    return "vault" in segs(p)
def wm(cmd):
    return m.writes_protected_shell(cmd, is_file_target=is_seg_only, is_path_target=is_seg_only)
main_cases = [
    (True,  "echo x > vault/a.txt"),      # Redirect: Datei-Praedikat = Segment -> auch .txt blockt
    (True,  "echo x > vault/a.md"),
    (True,  "rm vault/x"),
    (True,  "sed -i s/a/b/ vault/note"),  # in-place, file_target = Segment (kein .md noetig)
    (True,  "cp t vault/f"),
    (True,  "mkdir vault/sub"),
    (False, "echo x > other/a.txt"),
    (False, "cat vault/a.txt"),           # lesen bleibt harmlos
    (False, "cp vault/a.txt backup/"),    # Segment = Quelle -> ok
]
for exp, cmd in main_cases:
    got = wm(cmd)
    if got != exp:
        bad += 1
        print("  FEHLER [main-praedikat] %r erwartet=%s got=%s" % (cmd, exp, got))

# Fassade writes_protected_shell() == ShellWriteScan().writes() (gleiches Ergebnis)?
inst = m.ShellWriteScan(is_file_target=is_file_target, is_path_target=is_path_target)
for _, cmd in cases:
    if inst.writes(cmd) != w(cmd):
        bad += 1
        print("  FEHLER Fassade != Klasse fuer %r" % cmd)

# Archiv-Create-Praedikat defaultet auf is_path_target (nicht None -> Crash)?
if not inst.writes("zip guard/out.zip src"):
    bad += 1
    print("  FEHLER archive_create Default-Praedikat greift nicht")

print("  %s: %d Faelle, %d FEHLER" % ("OK" if not bad else "FEHLGESCHLAGEN",
                                      len(cases) + len(main_cases), bad))
sys.exit(1 if bad else 0)
EOFPY
gt_note_result $? "scanner-unit (_shell_write_scan.py, synthetische Praedikate)"

gt_summary "test_shell_write_scan"
