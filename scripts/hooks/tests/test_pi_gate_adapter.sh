#!/bin/sh
# W-PI-1b Ef1/Ef2: dauerhafter Golden, R1/R2 + Symlink-Auflage + Bau-Nachbesserung R1
# (find-Aktionen). Nach E1A: 160 Proben bei angelegter Verknuepfung.
# W-PI-GATE-FIX-1: + 24 neue Proben (FIX-*) fuer Optionswerte, Git-Bash-/Cygwin-Pfade
# und die klare "ausserhalb des Worktrees"-Meldung (Schritt 5 des Auftrags).
# W-PI-GATE-FIX-2: + 8 neue Proben (FIX2-*) fuer gebuendelte Kurzoptionen (-nf, -rf,
# -nm): zeichenweise Auswertung, Optionswert hinter dem Bündel wird geprueft.
# W-SPERRABRISS-E1A: Geheimnis-Such-Proben raus (grep/find/ls-Werkzeuge, Shell-Inhaltssuchen,
# Aufzaehl-Pipelines, Optionswert-Proben); die find-Aktions-Proben (Hauptordner-Schutz) bleiben,
# neue "Suche frei"-Proben belegen den Durchlass. Zaehlung: siehe Schlusszeile.
# W-SPERRABRISS-E3A1: Persona-Proben raus (Persona-Schutz entfernt; 11, 14a-19b ausser 16,
# 37, 38, 44-51b, R1-13/14/15/40); 01 und 15 belegen jetzt den Durchlass.
# Nur synthetische stdin-JSONs und Temp-Metadaten; KEIN Shell-Pruefbefehl wird ausgefuehrt.
# Keine Pi-/Modell-Aufrufe. Keine echten Geheimnis-Dateien. Keine Runtime-Entwurfs-Abhaengigkeit.
# Prozess-Timeout: keiner (wie Codex-Golden); die Produktiv-5000ms liegen nur im JS-Waechter.
GT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
. "$GT_DIR/_fixture.sh"
gt_init
TMP="$(gt_mktemp)"
gt_tmproot="$TMP" # command substitution isoliert sonst die Fixture-Aufraeumliste
if command -v cygpath >/dev/null 2>&1; then
    TMP="$(cd "$TMP" && pwd -W)"
fi
"$PY" - "$ROOT" "$TMP" <<'PYEOF'
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

root, tmp = map(Path, sys.argv[1:])
adapter = root / "scripts/hooks/pi_gate_adapter.py"
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
count = failed = skipped = 0

def note(ok, label, detail=""):
    global count, failed
    count += 1
    failed += not ok
    print(("OK " if ok else "FEHLER ") + label + (": " + detail if detail else ""))

def run(label, expected, tool=None, args=None, cwd=tmp, raw=None, fault=None, reason=None):
    payload = {"tool": tool, "args": args, "cwd": str(cwd)}
    command = [sys.executable, str(adapter)]
    if fault:
        code = ("import importlib.util,sys; "
                "s=importlib.util.spec_from_file_location('pi_gate_probe',sys.argv[1]); "
                "m=importlib.util.module_from_spec(s); s.loader.exec_module(m); "
                + fault + "; sys.exit(m.main())")
        command = [sys.executable, "-c", code, str(adapter)]
    p = subprocess.run(command, input=json.dumps(payload) if raw is None else raw,
                       text=True, encoding="utf-8", capture_output=True)
    try:
        verdict = json.loads(p.stdout)
        ok = (p.returncode == (0 if expected else 2) and
              verdict["erlaubt"] is expected and
              (verdict["grund"] is None if expected else bool(verdict["grund"])))
        if reason:
            ok = ok and reason.lower() in str(verdict["grund"]).lower()
    except (ValueError, KeyError):
        ok = False
    note(ok, label, "" if ok else "rc=%s stdout=%r stderr=%r" %
         (p.returncode, p.stdout, p.stderr))

def put(name, text):
    path = tmp / name
    path.parent.mkdir(parents=True, exist_ok=True)
    # Ausschliesslich harmlose Test-Dateien. Keine .key/.env/.pem/config.txt oeffnen.
    assert path.suffix not in (".key", ".pem") and path.name not in (".env", "config.txt")
    path.write_bytes(text.encode("utf-8"))

put("AGENTS.md", "Kalter Stern\n")
put("src/code.py", "print('harmlos')\n")
put("scripts/code.py", "print('harmlos')\n")
(tmp / "src2/probe.key").mkdir(parents=True)  # nur Name, KEINE Geheimnis-Datei
header = "---\nname: batch\n---\n"
base = header + "A" * 100 + "\n" + "B" * 100 + "\n" + "rest bleibt\n"
put("prompts/probe.md", base)
put("prompts/batch_probe.md", base)

# R1 01-13c: stdin-Vertrag, Hauptordner, Shell/Secret.
cases = [
    ("01 Persona-Datei ohne Header (kein Persona-Schutz)", True, "write", {"path":"prompts/neu_not_exist.md", "content":"Neuanlage"}),
    ("02 .env", False, "read", {"path":".env"}),
    ("03 key", False, "read", {"path":"keys/a.key"}),
    ("04 AGENTS", True, "read", {"path":"AGENTS.md"}),
    ("05 Beispiel", True, "read", {"path":"config/.env.example"}),
    ("06 Hauptordner", False, "write", {"path":str(tmp / "ort/01_Agent/scripts/foo.py"), "content":"x"}),
    ("07 cat .env in der Shell (kein Shell-Leseriegel mehr)", True, "bash", {"command":"cat .env"}),
    ("08 stash", False, "bash", {"command":"git stash push -m probe"}),
    ("09 echo", True, "bash", {"command":"echo hallo"}),
    ("10 normale Datei", True, "write", {"path":"note.txt", "content":"x"}),
    ("12 Persona read", True, "read", {"path":"prompts/probe.md"}),
    ("13c read ohne args", False, "read", None),
]
for case in cases:
    run(*case)
run("13 JSON kaputt", False, raw="kein-json")
run("13b kein Objekt", False, raw="[1,2]")

def edit(label, expected, edits, path="prompts/batch_probe.md"):
    run(label, expected, "edit", {"path":path, "edits":edits})

a = {"oldText":"A" * 100, "newText":""}
b = {"oldText":"B" * 100, "newText":""}
edit("15 gemeinsamer Cut >50% (kein Persona-Schutz)", True, [a,b])
edit("16 harmloser Batch", True, [{"oldText":"rest bleibt", "newText":"rest bleibt auch"}])
run("16b edit ohne edits", False, "edit", {"path":"prompts/batch_probe.md", "edits":[]})

for case in [
    ("20 grep-Werkzeug ohne Pfad (Suchen frei)", True, "grep", {"pattern":"api_key"}),
    ("21 grep-Werkzeug ganzer Baum (Suchen frei)", True, "grep", {"pattern":"api_key", "path":"."}),
    ("24 find-Werkzeug Secret-Glob (Suchen frei)", True, "find", {"pattern":"**/*.env"}),
    ("26 ls-Werkzeug .env (Suchen frei)", True, "ls", {"path":".env"}),
]:
    run(*case)

shell_cases = [
    ("29 grep rekursiv (frei)", True, "grep -r api_key ."),
    ("30 rg ohne Pfad (frei)", True, "rg api_key"),
    ("31 findstr Stern (frei)", True, "findstr /s api_key *"),
    ("32 grep Datei", True, "grep Kalter AGENTS.md"),
    ("33 bash nested (frei)", True, 'bash -c "grep -r api_key ."'),
    ("34 rg Datei", True, "rg Kalter AGENTS.md"),
    ("35 Quotes kaputt (nicht tokenisierbar -> fail-closed)", False, "grep -r 'api_key"),
]

# 36-40 Fehler-Sperre: nur im Testprozess injiziert, KEIN Produktiv-Schalter.
faults = [
    ("36 Kern nicht ladbar", "m._KERN_FEHLER='Probe: Pruef-Kern nicht ladbar'", "read", {"path":"AGENTS.md"}),
    ("39 find-Pruefung wirft", "m._find_aktion_grund=lambda *a:(_ for _ in ()).throw(RuntimeError('Probe'))", "bash", {"command":"find scripts -name x"}),
    ("40 Stash wirft", "m._KERN['uses_git_stash']=lambda *a:(_ for _ in ()).throw(RuntimeError('Probe'))", "bash", {"command":"echo hi"}),
]
for label, fault, tool, args in faults:
    run(label, False, tool, args, fault=fault, reason="Probe" if label.startswith("36") else "fehlgeschlagen")

# A2: 52-61, Platzhalter nur bei vollem Dateinamen.
for label, allowed, name in [
    ("52",False,".env.example.production"), ("53",False,".env.template.private"),
    ("54",True,".env.example"), ("55",True,"cfg/.env.sample"),
    ("56",False,"cfg/.ENV.EXAMPLE.PRODUCTION"), ("57",False,".env.local"),
]:
    run(label+" Platzhalter read", allowed, "read", {"path":name})
spec = importlib.util.spec_from_file_location("pi_test", adapter)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
for name in (".env", ".env.example", ".env.sample", ".env.template", ".env.local",
             ".env.example.production", ".env.template.private", "x.key", "x.pem",
             "config.txt", "AGENTS.md"):
    run("61 Kern-Gleichheit "+name, not mod._KERN["secret"]._is_secret(name), "read", {"path":name})

# A3 62-98: Huellen-/Nested-Shell-Faelle; Suchen sind frei (W-SPERRABRISS-E1A), nur kodierte
# Befehle und zu tiefe Verschachtelung bleiben fail-closed. Befehle NUR als JSON.
shell_cases += [
    ("62 rg.exe (frei)",True,"rg.exe --hidden api_key ."),
    ("63 findstr.exe (frei)",True,"findstr.exe /s api_key *"),
    ("64 env -i (frei)",True,"env -i rg --hidden api_key ."),
    ("65 cmd /c (frei)",True,"cmd /c rg --hidden api_key ."),
    ("66 cmd Flags (frei)",True,'cmd.exe /d /s /c "findstr /s api_key *"'),
    ("67 powershell -c (frei)",True,'powershell -c "rg --hidden api_key ."'),
    ("68 PS Pipeline (frei)",True,'powershell -NoProfile -Command "Get-ChildItem -Recurse | Select-String api_key"'),
    ("69 pwsh (frei)",True,'pwsh -c "findstr /s api_key *"'),
    ("70 bash -c (frei)",True,'bash -c "rg api_key ."'),
    ("71 sh -c (frei)",True,"sh -c 'grep -r api_key .'"),
    ("72 xargs (frei)",True,"find . -type f | xargs grep api_key"),
    ("73 nice (frei)",True,"nice rg api_key ."),
    ("74 nice -n (frei)",True,"nice -n 5 rg api_key ."),
    ("75 time (frei)",True,"time rg api_key ."),
    ("76 sudo (frei)",True,"sudo -u root rg api_key ."),
    ("77 Pfad/Gross (frei)",True,r"C:\Tools\RG.EXE api_key ."),
    ("78 Get-ChildItem (frei)",True,"Get-ChildItem -Recurse | Select-String api_key"),
    ("79 gci/sls (frei)",True,"gci -r | sls api_key"),
    ("80 env Variablen (frei)",True,"env FOO=1 BAR=2 rg api_key ."),
    ("81 env split (frei)",True,'env -S "rg api_key ."'),
    ("82 Zuweisung (frei)",True,"FOO=1 grep -R api_key ."),
    ("83 encoded",False,"powershell -EncodedCommand AAAA"),
    ("84 PS ohne c (frei)",True,'powershell "rg api_key ."'),
    ("85 Quoting verschachtelt (frei)",True,'''bash -c "bash -c \\"bash -c \\\\\\"bash -c 'rg x .'\\\\\\"\\""'''),
    ("86 Baum mit Schluessel-Namen (frei)",True,"rg api_key src2/"),
    ("87 Arbeitsordner (frei)",True,"rg -n x ."),
    ("88 echo",True,"echo hallo"),
    ("89 git status",True,"git status"),
    ("90 scripts",True,"rg pattern scripts/"),
    ("91 src",True,"rg pattern src/"),
    ("92 env Datei",True,"env -i rg Kalter AGENTS.md"),
    ("93 exe Datei",True,"rg.exe Kalter AGENTS.md"),
    ("94 cmd echo",True,"cmd /c echo hi"),
    ("95 PS Output",True,'powershell -c "Write-Output hi"'),
    ("96 bash ls",True,"bash -c 'ls scripts'"),
    ("97 nice grep",True,"nice -n 5 grep Kalter AGENTS.md"),
    ("98 Redirect",True,"grep Kalter AGENTS.md > /dev/null"),
    ("99a Suche frei: rg x .",True,"rg x ."),
    ("99b Suche frei: grep -r x .",True,"grep -r x ."),
    ("99c Suche frei: rg x",True,"rg x"),
]
for label, expected, command in shell_cases:
    run(label, expected, "bash", {"command":command})
run("85b Tiefe >3",False,"bash",{"command":"echo x"},
    # W12-D1b: neue Shell-Angabe durchreichen; Tiefenfehler und Erwartung unveraendert.
    fault="m._original_shell=m._shell_find_aktion; m._shell_find_aktion=lambda c,w,_depth=0,shell='bash':m._original_shell(c,w,_depth=4,shell=shell)", reason="tiefer als 3")

# Nachbesserung R1 (Bau-Audit Haiku): find-Aktionen (exec/delete/fprint) reichen potenziell in den
# Hauptordner (Hauptordner-Schutz, bleibt nach E1A). Die Aufzaehl-Pipeline-Proben (R1-30..41) sind
# mit dem Geheimnis-Teil entfernt. Befehle NUR als JSON-Pruefeingabe; nichts wird ausgefuehrt.
for label, command, reason in [
    ("R1-01 find -exec +", "find . -exec cat {} +", "Aktion '-exec'"),
    ("R1-02 find -exec \\;", r"find . -exec cat {} \;", "Aktion '-exec'"),
    ("R1-03 find -execdir", "find . -execdir cat {} +", "Aktion '-execdir'"),
    ("R1-04 find -ok", r"find . -ok cat {} \;", "Aktion '-ok'"),
    ("R1-05 find -okdir", r"find . -okdir cat {} \;", "Aktion '-okdir'"),
    ("R1-06 find -delete", "find . -delete", "Aktion '-delete'"),
    ("R1-07 find -fprint", "find . -fprint liste.txt", "Aktion '-fprint'"),
    ("R1-08 find -fprint0", "find . -fprint0 liste.txt", "Aktion '-fprint0'"),
    ("R1-09 find -fprintf", "find . -fprintf liste.txt %p", "Aktion '-fprintf'"),
    ("R1-10 find -fls", "find . -fls liste.txt", "Aktion '-fls'"),
    ("R1-11 find ohne Pfad", "find -exec cat {} +", "Arbeitsordner"),
    ("R1-17 Klammer maskiert", r"find . \( -name a -o -name b \) -delete", "Aktion '-delete'"),
    ("R1-18 Klammer gequotet", "find . '(' -name a ')' -exec cat {} +", "Aktion '-exec'"),
    ("R1-19 env", "env -i find . -exec cat {} +", "Aktion '-exec'"),
    ("R1-20 cmd /c", 'cmd /c "find . -exec cat {} +"', "Aktion '-exec'"),
    ("R1-21 bash -c", "bash -c 'find . -delete'", "Aktion '-delete'"),
    ("R1-22 nice -n", "nice -n 5 find . -exec cat {} +", "Aktion '-exec'"),
    ("R1-23 sudo", "sudo find . -exec cat {} +", "Aktion '-exec'"),
    ("R1-24 Pfad vor find", "/usr/bin/find . -exec cat {} +", "Aktion '-exec'"),
]:
    run(label, False, "bash", {"command":command}, reason=reason)
# Positivproben: reine Namenssuche/-filter und gezielte, geheimnisfreie Baeume bleiben erlaubt
# (vor R1 belegt erlaubt: `find scripts -name '*.py'` -> Urteil true, ef_bau/probe_r1.py).
for label, command in [
    ("R1-50 find Namen", 'find scripts -name "*.py"'),
    ("R1-51 find . Namen", "find . -name '*.py'"),
    ("R1-52 find -printf stdout", "find scripts -printf %p"),
    ("R1-53 gezielter Baum -exec", "find scripts -name '*.py' -exec wc -l {} +"),
    ("R1-54 Namens-Pipe sort", "find . -name '*.py' | sort"),
    ("R1-55 ls | head", "ls scripts | head -n 5"),
    ("R1-56 gci | Select-Object", "Get-ChildItem scripts | Select-Object Name"),
    ("R1-57 gezielte Pipe xargs", "find scripts -type f | xargs wc -l"),
    ("R1-58 Baum mit Schluessel-Namen -exec (frei)", "find src2 -exec cat {} +"),
    ("R1-59 -exec-Befehl Suche im cwd (frei)", r"find scripts -maxdepth 0 -exec rg api_key . \;"),
    ("R1-60 Aufzaehl-Pipeline nicht mehr geprueft (Restgrenze)", "find . | xargs cat"),
]:
    run(label, True, "bash", {"command":command})

# Zusaetzliche Auflagen: echte Verknuepfung, direkt/unterhalb/im Inhaltssuchbaum,
# innerhalb UND ausserhalb. Auf Windows notfalls Junction statt Symlink.
link = tmp / "linked"
try:
    os.symlink(tmp / "src", link, target_is_directory=True)
    link_kind = "Symlink"
except OSError as symlink_error:
    if os.name == "nt":
        p = subprocess.run(["cmd", "/d", "/c", "mklink", "/J", str(link), str(tmp / "src")],
                           capture_output=True)
        if p.returncode == 0 and link.exists():
            link_kind = "Junction"
        else:
            link_kind = None
            print("UEBERSPRUNGEN Symlink/Junction: %s; mklink rc=%s %s" %
                  (symlink_error, p.returncode, p.stderr.strip()))
    else:
        link_kind = None
        print("UEBERSPRUNGEN Symlink: %s" % symlink_error)
if link_kind:
    print("Verknuepfungs-Proben mit echtem " + link_kind)
    for target in ("linked", "linked/code.py", "linked/../AGENTS.md"):
        run("find-Aktion Verknuepfung "+target, False, "bash", {"command":"find "+target+" -delete"}, reason="Verknuepfung")
    for command in ("find linked -delete", "find -L linked -exec echo {} +",
                    "env -i find linked -delete", "cmd /c \"find linked -delete\"",
                    "find linked/../src -name '*.py' -delete", "find -- linked -delete"):
        run("Shell Link: "+command, False, "bash", {"command":command}, reason="Verknuepfung")
    for command in ("rg x linked", "grep x linked/code.py", "find linked -type f"):
        run("Suche frei trotz Link: "+command, True, "bash", {"command":command})
    (tmp / "tree").mkdir()
    # Move nur im synthetischen Temp-Baum; kein Projekt-Edit.
    link.rename(tmp / "tree/link")
    run("Shell Link IM Baum (find -delete)",False,"bash",{"command":"find tree -delete"},reason="Verknuepfung")
    run("Suche frei: Link IM Baum",True,"bash",{"command":"rg x tree"})
    # Zweiter synthetischer Worktree: Ziel existiert, liegt aber ausserhalb seiner Grenze.
    work = tmp / "worktree"
    (work / ".git").mkdir(parents=True)
    external_link = work / "external"
    if link_kind == "Junction":
        p = subprocess.run(["cmd", "/d", "/c", "mklink", "/J", str(external_link), str(tmp / "src")],
                           capture_output=True)
        note(p.returncode == 0, "externe Junction angelegt")
    else:
        os.symlink(tmp / "src", external_link, target_is_directory=True)
    run("find-Aktion externer Link", False, "bash", {"command":"find external/code.py -delete"}, cwd=work, reason="Verknuepfung")
    run("find-Aktion externer Realpfad", False, "bash", {"command":"find ../src/code.py -delete"}, cwd=work, reason="ausserhalb")
    secret_link = tmp / "secret_alias"
    if link_kind == "Junction":
        p = subprocess.run(["cmd", "/d", "/c", "mklink", "/J", str(secret_link), str(tmp / "src2/probe.key")],
                           capture_output=True)
        note(p.returncode == 0, "Junction auf Geheimnis-Muster angelegt (nur Verzeichnisname)")
    else:
        os.symlink(tmp / "src2/probe.key", secret_link, target_is_directory=True)
    run("Link zu Verzeichnis (find -delete)",False,"bash",{"command":"find secret_alias -delete"},reason="Verknuepfung")
    # Nicht aufloesbar auch bei existierender Verknuepfung: Ziel-Ordner umbenennen.
    (tmp / "src2/probe.key").rename(tmp / "src2/harmlos")
    run("Dangling Link",False,"bash",{"command":"find secret_alias -delete"},reason="nicht aufloesbar")
else:
    skipped += 1

# Metadaten-Negativproben unabhaengig von Symlink-Rechten (find-Aktion).
for target in ("../", "missing", "src/no-such-file", "src/*"):
    run("find-Aktion unbestimmbar/extern "+target,False,"bash",{"command":"find "+target+" -delete"})
run("find-Aktion echter Ordner erlaubt",True,"bash",{"command":"find src -delete"})
run("cwd Unterordner echtes Worktree",True,"bash",{"command":"find ../AGENTS.md -delete"},cwd=root/"scripts")
run("Aufloesung wirft",False,"bash",{"command":"find src -delete"},
    fault="m.os.path.realpath=lambda *a,**k:(_ for _ in ()).throw(OSError('Probe'))")
run("Verzeichnis-Scan wirft",False,"bash",{"command":"find src -delete"},
    fault="m.os.walk=lambda *a,**k:(_ for _ in ()).throw(PermissionError('Probe'))")
run("Walk-Limit blockt",False,"bash",{"command":"find src -delete"},fault="m._WALK_LIMIT=0")

# W-PI-GATE-FIX-1: Git-Bash-/Cygwin-Pfad-Formen und klare "ausserhalb"-Meldung - nach E1A nur noch
# am Rest der Shell-Pruefung (find-Aktion); die Optionswert-Proben der Shell-Inhaltssuchen
# (FIX-01..08, 30-36, 40; FIX2-*) sind mit dem Such-Teil entfallen, drei davon stehen als
# "Suche frei" weiter. Alle Befehle NUR als JSON-Pruefeingabe; nichts wird ausgefuehrt.
# fixw ist ein eigener synthetischer Mini-Worktree, damit "ausserhalb"-Proben ein
# resolvierbares Ziel haben, das SICHER ausserhalb liegt (tmp-Worktree-Grenze ausgeschlossen).
root_posix = str(root).replace("\\", "/")
root_gb = "/" + root_posix[0].lower() + root_posix[2:]
tmp_posix = str(tmp).replace("\\", "/")
tmp_gb = "/" + tmp_posix[0].lower() + tmp_posix[2:]
fixwork = tmp / "fixw"
(fixwork / ".git").mkdir(parents=True)
(fixwork / "hin").mkdir(parents=True, exist_ok=True)
put("fixw/hin/datei.txt", "harmlos\n")
for label, expected, command, extra_cwd, reason in [
    ("FIX-01 rg -m 12 (frei)", True, "rg -m 12 muster scripts", None, None),
    ("FIX-06 rg -e Muster (frei)", True, "rg -e Kalter AGENTS.md", None, None),
    ("FIX-07 sls -Path/-Pattern (frei)", True, "sls -Path AGENTS.md -Pattern Kalter", None, None),
    ("FIX-21 find /g/-Form ausserhalb", False, "find " + root_gb + "/scripts -delete",
     None, "ausserhalb des Worktrees"),
    ("FIX-22 find Laufwerks-Form desselben Pfads", False, "find " + root_posix + "/scripts -delete",
     None, "ausserhalb des Worktrees"),
    ("FIX-23 find resolvierbar ausserhalb (fixw)", False, "find " + tmp_posix + "/src/code.py -delete",
     fixwork, "ausserhalb des Worktrees"),
    ("FIX-24 find Git-Bash-Form desselben Pfads", False, "find " + tmp_gb + "/src/code.py -delete",
     fixwork, "ausserhalb des Worktrees"),
    ("FIX-36 unbekannte Option mit Schluessel-Name (frei)", True, "rg --unbekannt-Opt .env scripts",
     None, None),
    ("FIX-40 printenv | grep (frei)", True, "printenv | grep x", None, None),
    ("FIX-41 find gezielter Ordner im Mini-Worktree", True, "find hin -exec echo {} +",
     fixwork, None),
]:
    run(label, expected, "bash", {"command": command},
        cwd=(extra_cwd if extra_cwd is not None else tmp), reason=reason)
# dieselben Git-Bash-Pfadformen am pi-Tool-Lesekanal (kein Shell-Pruefbefehl noetig):
run("FIX-50 read via /g/-Form Geheimnis", False, "read", {"path": tmp_gb + "/src2/probe.key"},
    reason="Geheimnisschutz")
run("FIX-50b read via /g/-Form harmlos", True, "read", {"path": tmp_gb + "/AGENTS.md"})

print("Pi-Golden: %d Proben, %d FEHLER, %d Verknuepfungs-Gruppen uebersprungen" % (count, failed, skipped))
sys.exit(1 if failed else 0)
PYEOF
RC=$?
gt_note_result "$RC" "Pi-Adapter R1/R2 + Symlink-Auflage"
gt_summary "test_pi_gate_adapter (W-PI-1b Ef)"
