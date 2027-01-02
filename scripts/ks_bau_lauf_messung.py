#!/usr/bin/env python3
"""Dynamische KS-Messlatte: Python-Zugriffe aus neutralen Arbeitsordnern.

notwendigkeit: muss (SYS-KSBAU-01, W-KSBAU-1, Etappen 1.1/1.2/1.3/1.4).
Betroffene Stellen/Abhaengigkeiten vor Bau (Zaehler-Teil): dieses CLI erhaelt
die Unterbefehle `zaehler` (git grep/semgrep, statisch) und `messen`
(Gesamturteil aus `zaehler` und `probe`); neue Regressionstests und
docs/tech/SCRIPTS.md. Der `probe`-Vertrag bleibt unveraendert; bestehende
Aufrufer des probe-CLI: leer (nur neue Unterbefehle). Aenderungen an wurzeln,
Wurzel-Vertrag, Regeln, Hooks, Kern und strace-Auswertung (1.5): leer.
Der Code-Ort ist NICHT control_root/state_root: wurzeln.py wird nicht importiert
(dessen Standortsuche wuerde die Messung selbst an die Werkstatt binden).
"""
from __future__ import annotations

import argparse
import ast
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

# Code-Ort dieses Werkzeugs (tool_root): Importpfad, Probe-Vorgabe, Schutz-Einstellung.
_SKRIPT_ORDNER = Path(__file__).resolve().parent

# Direkter CLI-Aufruf und Paket-Import nutzen dieselbe vorhandene Start-Hilfe.
if not __package__:
    sys.path.insert(0, str(_SKRIPT_ORDNER.parent))
from scripts.start_hilfe import flags_verborgen


# Papier- und Archiv-Namen, aus Teilen gebildet (#3544): so traegt der Quelltext
# der Messlatte selbst keinen Treffer ihrer eigenen Suchmuster. Bewusst lokal
# statt aus wurzeln.py (siehe Modulkopf); tests/test_ks_bau_lauf_messung.py haelt
# die Namen im Gleichschritt mit wurzeln.
_DOCS = "docs"
_PAPIER_ARTEN = ("vorhaben", "befunde", "belege")
_PAPIER_ORDNER = tuple(_DOCS + "/" + art for art in _PAPIER_ARTEN)
_ARCHIV = "_archive"

# Wert: fuenf Papier-/Laufzeit-Praefixe; Quelle: B'7.3c (g), regeln ist Produkt.
# Konsequenz: Code darf geladen werden, Werkstatt-Daten duerfen es nicht.
BLOCKED_DIRS = (*_PAPIER_ORDNER, _ARCHIV, "_runtime")
# Wert: zwoelf Muster; Quelle: elf aus Abnahme A2 + regeln aus R2/E4
# (fremde Werkstatt-Kopie unter Temp). Konsequenz: auch Zugriffe auf
# andere Werkstatt-Kopien unter Temp sind rot. Nur der Code-Ort selbst (nicht
# dessen relative Datenpfade) und eigene Probe-Ordner sind musterfrei.
PATTERNS = (
    "g:", "/g/", "00_ai_projekte", "01_bau_system", "bau_system", "kalter-stern",
    *_PAPIER_ORDNER, _ARCHIV, "_runtime",
    "regeln",
)
# Wert: drei schnelle, feste Dateien; Quelle: Brief Schritt 3 (3-5 Dateien).
# Konsequenz: Pfadbildung, Dokumentzugang und CLI-Fehlerweitergabe sind
# vertreten; keine volle Testausfuehrung und keine Performance-Zusicherung.
# Quelle R6/E12: keine Messlatten-Metatests, deren eigene run_probes()-Kinder
# die aeussere Probe wegen abweichender Hook-Konfiguration verweigern muesste.
SMALL_TESTS = (
    "tests/test_ks_paths.py", "tests/test_doc_paths.py",
    "tests/test_cli_adapter_envelope.py",
)

def _schutz_dateien():
    """Feste Schluessel-Dateien ausserhalb des Home fuer die Probe-Sperre.

    Quelle: die Schutz-Einstellung scripts/hooks/deny_policy.json, Eintrag
    schluessel-orte (Schutzpfad K4: dort unveraendert, hier nur gelesen). Fehlt
    der Eintrag, startet keine Probe — nie eine Probe mit stiller Luecke.
    """
    policy = _SKRIPT_ORDNER / "hooks" / "deny_policy.json"
    daten = json.loads(policy.read_text(encoding="utf-8"))
    pfade = [pfad for eintrag in daten["resources"] if eintrag["id"] == "schluessel-orte"
             for pfad in eintrag["opencode_read_deny"] if not pfad.startswith("~")]
    if not pfade:
        raise ValueError(f"kein fester Schluessel-Ort in {policy} (schluessel-orte)")
    return pfade


# Eigenstaendiger Kind-Code, nur stdlib. CPython-Vertrag: docs.python.org/3.12/
# library/audit_events.html (open, os.listdir/scandir/chdir: Pfad in args[0]).
# Kein globaler Hook im aufrufenden Prozess, keine vorhandenen Hooks geaendert.
HOOK = r'''
import atexit
import fnmatch
import json
import os
import shlex
import shutil
import sys
import threading

cfg = json.loads(os.environ["KS_PROBE_CONFIG"])
# Quelle Audit-R11/E19: die Start-Kennung kommt aus der Start-Zeile des
# Eltern-Hakens und reist in der Umgebung. Beim Windows-venv-Redirector
# (PC/launcher.c) ist die Eltern-PID des Kindes die des Zwischenprozesses,
# der Token dagegen erbt ueber die Umgebung. Der direkte Probe-Prozess hat
# keinen Token (None) — er wird weiterhin ueber seine PID belegt.
start_token = os.environ.get("KS_PROBE_START_TOKEN")
fd = os.open(cfg["log"], os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
local = threading.local()
# Wert: fortlaufender Zaehler je Prozess; Quelle Audit-R11/E19.
# Konsequenz: jeder Start bekommt eine eindeutige Kennung (PID + Zaehler +
# Zufall), damit zwei Starts desselben Prozesses nicht verwechselbar sind.
_starts = [0]

def norm(p):
    return os.path.normcase(os.path.realpath(os.fsdecode(p))).replace("\\", "/")

def under(p, root):
    return p == root or p.startswith(root.rstrip("/") + "/")

def pattern_matches(path, pattern):
    # Pfadmuster sind Verzeichnis-/Laufwerkskomponenten, keine Teilwoerter
    # eines Modulnamens (z.B. test_bau_system_sperre.py oder _runtime_env.py).
    if pattern == "g:":
        return path.startswith("g:/")
    return ("/" + pattern.strip("/") + "/") in ("/" + path.strip("/") + "/")

blocked = [(raw, norm(raw)) for raw in cfg["blocked"]]
code_root = norm(cfg["code_root"])
secrets = [norm(p) for p in cfg["secrets"]]
# Wert: acht Dateimuster plus Login-Verzeichnisse; Quelle: Audit-R3/E5.
# Konsequenz: auch unbekannte Schluesselnamen werden VOR open verweigert,
# unabhaengig von Temp-/Produkt-Freigaben; Test-Fixtures koennen daran scheitern.
secret_patterns = (".env*", "*.key", "*.pem", "id_rsa*", "*.p12", "*.pfx",
                   "credentials*", ".credentials*")
secret_directories = (".ssh", ".aws", ".azure")
writable = norm(cfg["writable"])
owned = [norm(p) for p in cfg["owned"]]
python = norm(sys.executable)

def secret_path(path):
    parts = path.replace("\\", "/").lower().split("/")
    return (any(under(path, root) for root in secrets)
            or any(part in secret_directories for part in parts)
            or any(fnmatch.fnmatchcase(part, pattern)
                   for part in parts for pattern in secret_patterns))

def emit(row):
    row.update(probe=cfg["probe"], command=cfg["command"], pid=os.getpid())
    os.write(fd, (json.dumps(row, ensure_ascii=True) + "\n").encode("utf-8"))

def abschluss():
    # Quelle Audit-R3: ein ready belegt nur den START eines Kindes. Diese
    # Zeile belegt sein ENDE; fehlt sie, hat das Kind bei der Auswertung noch
    # laufen koennen und der Lauf ist nicht_messbar statt gruen/rot.
    try:
        emit(dict(kind="exit", token=start_token))
    except OSError as exc:
        # Kein stilles Verschlucken: ohne Abschlusszeile bleibt die Probe
        # nicht_messbar; die Ursache steht sichtbar in stderr des Kindes.
        os.write(2, ("[KS-Probe] Abschlusszeile nicht schreibbar: %s\n"
                     % exc).encode("utf-8", "replace"))

def start_kennung(env):
    _starts[0] += 1
    token = "%d-%d-%s" % (os.getpid(), _starts[0], os.urandom(4).hex())
    # env=None erbt die Prozess-Umgebung erst beim Start: dort setzen.
    os.environ["KS_PROBE_START_TOKEN"] = token
    if isinstance(env, dict):
        env["KS_PROBE_START_TOKEN"] = token
    return token

def lesendes_git(event, args):
    # E7-30: nur diese beiden Git-Abfragen, keine globalen -c/--exec-path-
    # Optionen oder unbekannten Unteroptionen (z.B. --output/--help).
    if event != "subprocess.Popen":
        return False
    executable, argv, cwd, env = args
    if isinstance(argv, str):
        lexer = shlex.shlex(argv, posix=False)
        lexer.whitespace_split = True
        lexer.commenters = ""
        tokens = (w.strip('"') for w in lexer)
    else:
        tokens = (os.fsdecode(w) for w in argv)
    try:
        first = next(tokens, "")
        program = first if executable is None else os.fsdecode(executable)
        if os.path.basename(program.replace("\\", "/")).lower() not in ("git", "git.exe"):
            return False
        words = [first, *tokens]
    except ValueError:
        # Nicht zerlegbarer Windows-Text ist keine belegte Git-Leseausnahme.
        return False
    if norm(shutil.which(program) or program) != norm(shutil.which(words[0]) or words[0]):
        return False
    tail = words[1:]
    if tail[:1] == ["-C"]:
        if len(tail) < 3 or not tail[1] or tail[1].startswith("-"):
            return False
        tail = tail[2:]
    if tail[:2] == ["worktree", "list"]:
        return all(w in ("--porcelain", "-z", "-v", "--verbose") for w in tail[2:])
    if tail[:1] == ["rev-parse"]:
        allowed = {"--show-toplevel", "--git-common-dir", "--git-dir", "--absolute-git-dir",
                   "--path-format=absolute", "--path-format=relative", "--show-prefix",
                   "--abbrev-ref", "--verify", "--quiet", "-q", "--is-inside-work-tree",
                   "--is-bare-repository", "--is-inside-git-dir", "--show-cdup"}
        return all(not w.startswith("-") or w in allowed for w in tail[1:])
    return False

def process_start(event, args):
    # CPython audit_events.html: Popen(executable,args,cwd,env),
    # spawn(mode,file,args,env), exec/posix_spawn(path,args,env).
    # Wert: alle hier benannten Start-Events in JEDER Probe-Art; Quelle R5/E10.
    # Konsequenz: fehlende Hook-Vererbung ist Messluecke, niemals Gruen/Rot.
    if event == "subprocess.Popen":
        executable, argv, cwd, env = args
    elif event == "os.spawn":
        _, executable, argv, env = args
    elif event in ("os.exec", "os.posix_spawn"):
        executable, argv, env = args
    else:
        # Shell/Dateizuordnung/fork haben keinen verlaesslichen Python-argv-
        # und Umgebungsvertrag. Jeden Start mit Rohargumenten protokollieren;
        # R7/E14: native/opaque Starts getrennt von Python-Hook-Luecken halten.
        raw_program = args[0] if args else event
        if isinstance(raw_program, (list, tuple)):
            raw_program = raw_program[0] if raw_program else event
        program = os.fsdecode(raw_program)
        first = program
        if event == "os.system":
            words = shlex.shlex(program, posix=False)
            words.whitespace_split = True
            words.commenters = ""
            first = next(words, "").strip('"')
        is_python = os.path.basename(first).lower().startswith(("python", "pypy"))
        emit(dict(kind="process_start", event=event,
                  program=first, arguments=[repr(a) for a in args],
                  unmonitored=is_python, nicht_python=not is_python))
        return False, is_python
    words = shlex.shlex(argv, posix=False) if isinstance(argv, str) else iter(argv)
    if isinstance(words, shlex.shlex):
        words.whitespace_split = True
        words.commenters = ""
    first = os.fsdecode(next(words, "")).strip('"')
    options = []
    for word in words:
        word = os.fsdecode(word).strip('"')
        if word in ("-c", "-m", "--") or not word.startswith("-"):
            break
        if word in ("-W", "-X", "--check-hash-based-pycs"):
            next(words, "")
            continue
        options.append(word)
    program = first if executable is None else os.fsdecode(executable)
    resolved = shutil.which(program)
    child_env = os.environ if env is None else {
        os.fsdecode(k): os.fsdecode(v) for k, v in env.items()}
    is_python = (resolved is not None and norm(resolved) == python
                 or os.path.basename(program).lower().startswith(("python", "pypy")))
    unsafe = (resolved is None or norm(resolved) != python
              or any(not a.startswith(("-W", "-X", "--"))
                     and any(flag in a[1:] for flag in "ISE") for a in options)
              or child_env.get("KS_PROBE_CONFIG") != os.environ["KS_PROBE_CONFIG"]
               # Quelle R6/E11: nur der ERSTE Eintrag sichert den Vorrang vor
               # einem fremden sitecustomize.py; blosse Mitgliedschaft reicht nicht.
               or child_env.get("PYTHONPATH", "").split(os.pathsep)[0] != cfg["hook_dir"])
    emit(dict(kind="process_start", event=event, program=program,
              arguments=argv if isinstance(argv, str) else [os.fsdecode(a) for a in argv],
              unmonitored=bool(is_python and unsafe), nicht_python=not is_python,
              token=start_kennung(env)))
    return not unsafe, bool(is_python and unsafe)

def audit(event, args):
    if getattr(local, "busy", False):
        return
    # Wert: null Netz-/Nicht-Python-Starts; Quelle: Audit-R2/E1.
    # Konsequenz: auch Import-Arbeit vor parse_args wird am Effekt gestoppt.
    if event in ("subprocess.Popen", "os.spawn", "os.exec", "os.posix_spawn",
                 "os.system", "os.startfile", "os.startfile/2", "pty.spawn",
                 "os.fork", "os.forkpty"):
        local.busy = True
        try:
            safe, unsafe_python = process_start(event, args)
            git_read = cfg["help_guard"] and lesendes_git(event, args)
        finally:
            local.busy = False
        if (unsafe_python or cfg["help_guard"]
                and (event != "subprocess.Popen" or not (safe or git_read))):
            emit(dict(kind="denied", event=event, reason="process-guard",
                      path=event))
            raise PermissionError("KS-Probe verweigert ungeprueftes Kindprogramm")
        return
    network = event in ("socket.connect", "socket.bind", "socket.getaddrinfo",
                        "socket.gethostbyname", "socket.gethostbyaddr", "socket.sendto",
                        "socket.sendmsg")
    if network:
        address = args[1] if event in ("socket.connect", "socket.bind", "socket.sendto",
                                       "socket.sendmsg") else args[0]
        host = address[0] if isinstance(address, tuple) else address
        # Auch --help braucht Loopback: urllib3 prueft IPv6 per bind,
        # build fragt lokales Prometheus. A2 misst Pfade, nicht lokales Netz;
        # fremde Adressen bleiben in jeder Probe gesperrt (E7-30).
        if host in ("127.0.0.1", "::1", "localhost"):
            return
    if (network
            or cfg["help_guard"] and event in (
                "os.startfile", "os.startfile/2", "os.system", "os.exec",
                "os.spawn", "os.posix_spawn", "pty.spawn", "os.fork", "os.forkpty")):
        reason = "network-guard" if event.startswith("socket.") else "process-guard"
        emit(dict(kind="denied", event=event, reason=reason, path=event))
        raise PermissionError("KS-Probe verweigert " + reason)
    read_event = event in ("open", "os.listdir", "os.scandir", "os.chdir")
    mutation = event in ("os.mkdir", "os.remove", "os.rmdir", "os.rename",
                         "os.link", "os.symlink", "os.truncate", "os.chmod",
                         "os.chown", "os.utime")
    if not read_event and not mutation:
        return
    # R7/E13: Audit-Schema laut docs.python.org/3/library/audit_events.html.
    # Wert: alle hier unterstuetzten dir_fd-Felder; Quelle: Audit-Tabelle.
    # Konsequenz: relative Namen mit gesetztem fd sind nicht gegen CWD pruefbar
    # und im --help-Lauf nie erlaubt (auch fd=0; CPython nutzt -1 fuer 'kein fd').
    dir_fd_fields = {
        "os.mkdir": ((0, 2),), "os.remove": ((0, 1),), "os.rmdir": ((0, 1),),
        "os.rename": ((0, 2), (1, 3)), "os.link": ((0, 2), (1, 3)),
        "os.symlink": ((1, 2),), "os.chmod": ((0, 2),),
        "os.chown": ((0, 3),), "os.utime": ((0, 3),),
    }
    if cfg["help_guard"] and any(
            args[fd_index] not in (None, -1)
            and not isinstance(args[path_index], int)
            and not os.path.isabs(os.fsdecode(args[path_index]))
            for path_index, fd_index in dir_fd_fields.get(event, ())):
        emit(dict(kind="denied", event=event, path=os.fsdecode(args[0]),
                  reason="write-guard", detail="relativer Pfad mit dir_fd"))
        raise PermissionError("KS-Probe verweigert relativen Schreibpfad mit dir_fd")
    if not args or isinstance(args[0], int):
        return  # fd-Ereignisse haben keinen rekonstruierbaren Pfad.
    local.busy = True
    try:
        raw = os.getcwd() if args[0] is None else os.fsdecode(args[0])
        path = norm(raw)
        requested = os.path.normcase(os.path.abspath(raw)).replace("\\", "/")
        # Quelle Audit-R4/E7: beide Namen pruefen; realpath allein verliert
        # gesperrte Symlink-Namen, deren Ziel ausserhalb der Werkstatt liegt.
        candidates = {requested, path}
        if event == "open" and path == norm(os.devnull):
            return  # Betriebssystem-Grenze: DEVNULL ist kein Werkstatt-Schreibort.
        matches = [label for label, root in blocked
                   if any(under(candidate, root) for candidate in candidates)]
        # Sowohl angeforderter Name als auch aufgeloestes Symlink-Ziel pruefen.
        secret = any(secret_path(candidate) for candidate in candidates)
        pattern_hits = set()
        for candidate in candidates:
            if any(under(candidate, root) for root in owned):
                continue
            # Der absolute Produkt-Standort darf Werkstatt-Woerter enthalten;
            # seine relativen Datenpfade sind KEINE pauschale Code-Freigabe.
            checked = (candidate[len(code_root):]
                       if under(candidate, code_root) else candidate)
            pattern_hits.update("pattern:" + s for s in cfg["patterns"]
                                if not (s == "regeln" and under(candidate, code_root + "/regeln"))
                                and pattern_matches(checked.lower(), s))
        matches = sorted(pattern_hits) + matches
        writing = mutation
        if event == "open":
            mode, flags = args[1:3]
            writing = (isinstance(mode, str) and any(c in mode for c in "wax+"))
            writing = writing or bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT))
        # Schutz gegen Collection-/Import-Schreibeffekte ausserhalb Temp.
        # Kein Sicherheits-Sandbox-Versprechen: native Programme sieht dies nicht.
        targets = [path]
        if event in ("os.rename", "os.link", "os.symlink"):
            targets.append(norm(args[1]))
        denied = []
        if secret:
            denied.append("secret-guard")
        if writing and any(not under(p, writable) for p in targets):
            denied.append("write-guard")
        for reason in denied:
            emit(dict(kind="denied", event=event, path=path, reason=reason))
        if matches:
            emit(dict(kind="hit", event=event, path=path, raw_path=raw,
                      prefixes=matches))
            raise PermissionError("KS-Probe sperrt Zugriff: " + path)
        if denied:
            raise PermissionError("KS-Probe verweigert " + ", ".join(denied) + ": " + path)
    finally:
        local.busy = False

sys.addaudithook(audit)
atexit.register(abschluss)
emit(dict(kind="ready", ppid=os.getppid(), token=start_token))
'''


def default_probes(repo):
    probes, skipped = [], []
    # Wert: ALLE scripts/*.py mit argparse (keine Kappe); Quelle: Brief Schritt 3.
    # Konsequenz: keine Import-/Namens-Whitelist, auch diese Datei wird unter
    # demselben Effekt-Schutz ausgefuehrt. Syntaxdefekte und nachgewiesene
    # GUI-Starts OHNE Parser bleiben einzeln begruendet ausgelassen: Tk laeuft
    # nativ und umgeht die Effekt-Haken (realer Haenger bei pc_aus_fenster).
    for path in sorted((repo / "scripts").glob("*.py")):
        source = path.read_text(encoding="utf-8-sig")
        if "argparse" not in source:
            continue
        try:
            tree = ast.parse(source)
        except SyntaxError as exc:
            skipped.append(dict(path=str(path), reason=f"Syntaxfehler: {exc}"))
            continue
        if any(isinstance(n, (ast.Import, ast.ImportFrom)) and (
                isinstance(n, ast.ImportFrom) and n.module == "argparse"
                or isinstance(n, ast.Import) and any(a.name == "argparse" for a in n.names))
               for n in ast.walk(tree)):
            calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
            parser_calls = any(isinstance(n.func, ast.Attribute) and n.func.attr in (
                "ArgumentParser", "parse_args", "parse_known_args", "parse_intermixed_args")
                               for n in calls)
            tk_names = set()
            tk_modules = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    tk_modules.update(a.asname or a.name for a in node.names if a.name == "tkinter")
                if isinstance(node, ast.ImportFrom) and node.module == "tkinter":
                    tk_names.update(a.asname or a.name for a in node.names if a.name == "Tk")
            gui_calls = [n for n in calls if (
                isinstance(n.func, ast.Name) and n.func.id in tk_names
                or isinstance(n.func, ast.Attribute) and n.func.attr == "Tk"
                and isinstance(n.func.value, ast.Name) and n.func.value.id in tk_modules)]
            if gui_calls and not parser_calls:
                skipped.append(dict(path=str(path), reason=(
                    f"Zeile {gui_calls[0].lineno}: nativer Tk-Fensterstart ohne Parser-Aufruf; "
                    "--help wird nicht ausgewertet und kann im Fenster warten")))
                continue
            probes.append(("help", [sys.executable, str(path), "--help"]))
    # Kein pytest -n; Collection ist ausdruecklich Teil der Messung, nicht
    # Ausfuehrung der ganzen Suite. Cache-Plugin aus: keine Werkstatt-Schreibspur.
    # confcutdir ist die Code-Wurzel, keine Mengen-Kappe: verhindert pytest-
    # Eltern-Collection bis zur Laufwerkswurzel aus einer fremden CWD.
    base = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider",
            "--confcutdir", str(repo)]
    probes.append(("collect", base + ["--collect-only", "-q", str(repo / "tests")]))
    probes.append(("tests", base + ["-q", *[str(repo / p) for p in SMALL_TESTS]]))
    return probes, skipped


def _rows(path):
    if not path.exists():
        return []  # Externe Prozessgrenze: kein Hook-Log ist Selbsttest-Ausfall.
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _execute(command, cwd, env, stdout, stderr):
    # Keine Stoppuhr: stdin DEVNULL verhindert Eingabe-Warten, --help wird nur
    # unter Effekt-Schutz gestartet. Fortschritt steht auf
    # stderr vor/nach JEDEM Lauf; Roh-Ausgabe bleibt in Dateien einsehbar.
    with stdout.open("wb") as out, stderr.open("wb") as err:
        with subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                              stdout=out, stderr=err,
                              creationflags=flags_verborgen()) as child:
            return child.wait(), child.pid


def _launch(command, cwd, env, stdout, stderr, execute):
    # E15: CPython 3.12 PC/launcher.c, VENV_REDIRECT: Windows-venv-python.exe
    # startet einen weiteren Prozess; Popen.pid waere die PID des Redirectors.
    # Dessen dokumentierter Quellcode-Vertrag (__PYVENV_LAUNCHER__) erhaelt
    # sys.executable/prefix, wenn wir den Basis-Interpreter DIREKT starten.
    # Keine gelockerte PID-Pruefung: -S-Kinder koennen weiterhin keine ready-
    # Zeile eines Enkels ausleihen. Nur der eigene Interpreter wird entpackt.
    if (sys.platform == "win32" and sys.prefix != sys.base_prefix
            and Path(command[0]).resolve() == Path(sys.executable).resolve()):
        env = dict(env)
        env["__PYVENV_LAUNCHER__"] = sys.executable
        command = [sys._base_executable, *command[1:]]
    return execute(command, cwd, env, stdout, stderr)


def _hook_failure(rows, pid, rc, stderr, *, bait=None):
    """Fehlende Nachweise samt Rohdiagnose nennen, nie aus Fremd-PID leihen."""
    missing = []
    if not any(row["kind"] == "ready" and row["pid"] == pid for row in rows):
        missing.append(f"Kind ohne Hook: ready fuer direkte PID {pid} fehlt")
    # Quelle Audit-R3: ohne Abschlusszeile ist der Lauf nicht zu Ende belegt.
    if not any(row["kind"] == "exit" and row["pid"] == pid for row in rows):
        missing.append(f"Kind ohne Abschlussnachweis: exit fuer direkte PID {pid} fehlt")
    if bait is not None and not any(
            row["kind"] == "hit" and row["event"] == "open" and row["pid"] == pid
            and row["path"] == os.path.normcase(str(bait.resolve())).replace("\\", "/")
            for row in rows):
        missing.append(f"Koeder-open-Treffer fuer direkte PID {pid} fehlt: {bait}")
    if not missing:
        return None
    ready = [row["pid"] for row in rows if row["kind"] == "ready"]
    # Keine Kappe: die echte Systemgrenzen-Diagnose bleibt vollstaendig sichtbar.
    diagnostic = stderr.read_text(encoding="utf-8", errors="replace") if stderr.exists() else "keine stderr-Datei"
    return ("Probe erkennt Öffnungen nicht sicher: " + "; ".join(missing)
             + f"; Exit {rc}; beobachtete ready-PIDs: {ready}; stderr ({stderr}): {diagnostic}")


def _child_hook_counts(rows):
    """Startabsicht reicht nicht: jedes Python-Kind braucht eigenes ready.

    Zuordnung ueber die Start-Kennung des Eltern-Hakens, NICHT ueber die
    Eltern-PID (Quelle Audit-R11/E19): unter einem Windows-venv schiebt
    `sys.executable` (venv-Redirector) einen Zwischenprozess dazwischen, die
    ready-Zeile des echten Kindes traegt dann dessen PID als `ppid`. Der
    Token reist in der Umgebung und bleibt richtig. Fehlt er (aeltere Zeile
    oder nicht setzbare Umgebung), ist der Start nicht belegt — nie gruen.
    """
    starts = [row for row in rows
              if row["kind"] == "process_start" and not row["nicht_python"]]
    unsafe = sum(row["unmonitored"] for row in starts)
    expected = {}
    untagged = 0
    for row in starts:
        if row["unmonitored"]:
            continue
        token = row.get("token")
        if not token:
            untagged += 1
            continue
        expected[token] = expected.get(token, 0) + 1
    # Wert: eine Kennung je (Token, PID); Quelle Audit-R10/E17.
    # Konsequenz: weder fremde Eltern noch doppelte ready-Zeilen koennen
    # fehlende Kinder ausgleichen. Startversuche ohne ready (auch OS-Fehler)
    # sind konservativ nicht messbar, keine Behauptung erfolgreicher Starts.
    ready = {}
    for row in rows:
        if row["kind"] == "ready" and row.get("token"):
            ready.setdefault(row["token"], set()).add(row["pid"])
    missing = untagged + sum(max(0, count - len(ready.get(token, ())))
                             for token, count in expected.items())
    return len(starts), missing, unsafe + missing


def _unfinished_processes(rows):
    """ready ohne exit: das Kind lief bei der Auswertung noch.

    Quelle Audit-R3: `ready` belegt nur den Start. Ohne Abschlusszeile kann
    ein bereits ausgewerteter Lauf spaeter noch auf gesperrte Pfade greifen —
    dann ist das Ergebnis hoechstens nicht_messbar, nie gruen oder rot.
    Rueckgabe: PIDs mit ready, aber ohne exit (leer = alle beendet).
    """
    ready = {row["pid"] for row in rows if row["kind"] == "ready"}
    exited = {row["pid"] for row in rows if row["kind"] == "exit"}
    return sorted(ready - exited)


def run_probes(probes, blocked, output_dir, code_root, *, patterns=PATTERNS,
               execute=_execute):
    """Bibliotheksnaht fuer tmp-Proben; niemals implizit den Repo-Bestand testen."""
    if not probes:
        raise ValueError("Leere Probe-Menge ist kein gruener Nachweis")
    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    results = []
    by_kind = {kind: dict(probes=0, hits=0, failures=0, denied=0, unmonitored_children=0,
                         python_child_starts=0, missing_child_ready=0,
                         python_children_without_exit=0,
                         nicht_python_kinder=0, nicht_python_programme={},
                         collection_errors=0, failure_causes={}) for kind, _ in probes}
    by_prefix = {str(Path(p).resolve()): 0 for p in blocked}
    report = dict(verdict="gruen", exit_code=0, hits=0, by_kind=by_kind,
                  by_prefix=by_prefix, results=results, log_dir=str(output_dir),
                    failed_commands=0, denied=0, denied_by_reason={}, unmonitored_children=0,
                    python_child_starts=0, missing_child_ready=0,
                    python_children_without_exit=0,
                   nicht_python_kinder=0, nicht_python_programme={},
                   limit="Nur Python mit sitecustomize; bash/git/native Starts gezaehlt, deren Zugriffe unsichtbar; Teilprobe.")
    with tempfile.TemporaryDirectory(prefix="ks-probe-",
                                     ignore_cleanup_errors=True) as temp:
        # Wert: Aufraeum-Fehler brechen den Lauf nicht ab; Quelle: Windows
        # sperrt Verzeichnisse laufender Kinder (Audit-R3-Fall). Konsequenz:
        # ein noch laufendes Kind laesst den Probe-Temp-Ordner liegen; der
        # Pfad steht dann sichtbar in der Fehlermeldung des Laufs.
        temp = Path(temp)
        hook_dir = temp / "hook"
        hook_dir.mkdir()
        (hook_dir / "sitecustomize.py").write_text(HOOK, encoding="utf-8")
        bait_dir = temp / ("ks-koeder-werkstatt-" + os.urandom(8).hex())
        bait_dir.mkdir()
        bait = bait_dir / "koeder.txt"
        bait.write_text("audit-selftest", encoding="utf-8")
        all_blocked = [str(Path(p).resolve()) for p in blocked] + [str(bait_dir)]
        # Wert: ein Selbsttest VOR JEDEM Kommando, Quelle: Brief Schritt 4.
        # Konsequenz: Koe­der-Treffer werden separat gehalten und zaehlen nie
        # zum Ausgangswert. Ein defekter Haken kann niemals Gruen erzeugen.
        for index, (kind, command) in enumerate(probes):
            name = f"{index:04d}-{kind}"
            sandbox = temp / name
            sandbox.mkdir()
            cwd = sandbox / "cwd"
            cwd.mkdir()
            scratch = sandbox / "temp"
            scratch.mkdir()
            log = output_dir / (name + ".jsonl")
            if log.exists():
                raise ValueError(f"Ausgabe existiert bereits: {log}; frischen --log-dir verwenden")
            env = dict(os.environ)
            env["PYTHONPATH"] = str(hook_dir) + os.pathsep + os.pathsep.join(
                [str(code_root), str(Path(code_root) / "scripts")]
                + ([env["PYTHONPATH"]] if "PYTHONPATH" in env else []))
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            env["PYTHONIOENCODING"] = "utf-8"
            # Wert 1, Quelle: pytest-Plugin-Isolation der festen Teilprobe.
            # Konsequenz: keine fremden installierten Auto-Plugins (z.B. SDK-
            # Telemetrie) vor der Collection; Projekt-conftest bleibt aktiv.
            env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
            # Eigene Temp-Wurzel pro Kommando; Quelle: Neutralitaetsvertrag.
            # Bibliotheken/conftest duerfen hier schreiben, nicht im globalen
            # Temp-Ordner. CWD bleibt davon getrennt und beim Start ganz leer.
            for key in ("TEMP", "TMP", "TMPDIR"):
                env[key] = str(scratch)
            env["GIT_TERMINAL_PROMPT"] = "0"
            for key in ("GIT_EDITOR", "GIT_SEQUENCE_EDITOR", "EDITOR", "GIT_PAGER"):
                env[key] = "true" if key != "GIT_PAGER" else "cat"
            home = Path.home()
            cfg = dict(log=str(log), blocked=all_blocked, patterns=list(patterns),
                       code_root=str(Path(code_root).resolve()), owned=[str(temp)],
                        help_guard=kind == "help", hook_dir=str(hook_dir),
                       secrets=[*_schutz_dateien(), *[str(home / p) for p in (
                           ".ssh", ".aws", ".azure", ".codex/auth.json", ".claude/.credentials.json",
                            ".config/opencode/auth.json", ".local/share/opencode/auth.json",
                            ".pi/agent/auth.json", ".config/gcloud", ".config/gh",
                            ".config/hub", ".docker/config.json", ".npmrc",
                            ".netrc", "_netrc", ".git-credentials")]],
                        writable=str(sandbox), probe=name, command=command)
            selflog = output_dir / (name + "-selftest.jsonl")
            if selflog.exists():
                raise ValueError(f"Selbsttest-Ausgabe existiert bereits: {selflog}")
            cfg["log"] = str(selflog)
            env["KS_PROBE_CONFIG"] = json.dumps(cfg)
            print(f"[probe] {name}: Selbsttest", file=sys.stderr, flush=True)
            selferr = output_dir / (name + "-selftest.err")
            selfrc, selfpid = _launch(
                [sys.executable, "-c", f"open({str(bait)!r}).read()"], cwd, env,
                output_dir / (name + "-selftest.out"), selferr, execute)
            error = _hook_failure(_rows(selflog), selfpid, selfrc, selferr, bait=bait)
            if error is not None:
                report.update(verdict="nicht_messbar", exit_code=3,
                              error=error)
                return report
            cfg["log"] = str(log)
            env["KS_PROBE_CONFIG"] = json.dumps(cfg)
            print(f"[probe] {name}: {subprocess.list2cmdline(command)}", file=sys.stderr, flush=True)
            err = output_dir / (name + ".err")
            rc, pid = _launch(command, cwd, env, output_dir / (name + ".out"), err, execute)
            rows = _rows(log)
            # Quelle Audit-R3/E6: EIN ready genau des direkt gestarteten Kindes;
            # ein Enkel mit Hook darf ein ungemessenes direktes Kind nie verdecken.
            error = _hook_failure(rows, pid, rc, err)
            if error is not None:
                report.update(verdict="nicht_messbar", exit_code=3,
                              error=error)
                return report
            # Wert: EIN Treffer je normalisiertem Pfad UND Probe; Quelle: Brief
            # Schritt 2 'je Pfad'. Wiederholte Events/Enkel erzeugen keine Inflation.
            paths = {}
            denied = [row for row in rows if row["kind"] == "denied"]
            child_starts, missing_ready, unmonitored = _child_hook_counts(rows)
            unfinished = _unfinished_processes(rows)
            for counts in (report, by_kind[kind]):
                counts["python_child_starts"] += child_starts
                counts["missing_child_ready"] += missing_ready
                counts["python_children_without_exit"] += len(unfinished)
            report["unmonitored_children"] += unmonitored
            by_kind[kind]["unmonitored_children"] += unmonitored
            native = [row for row in rows
                      if row["kind"] == "process_start" and row["nicht_python"]]
            native_programs = {}
            for row in native:
                for counts in (native_programs, report["nicht_python_programme"],
                               by_kind[kind]["nicht_python_programme"]):
                    program = row["program"]
                    counts[program] = counts.get(program, 0) + 1
            report["nicht_python_kinder"] += len(native)
            by_kind[kind]["nicht_python_kinder"] += len(native)
            for row in denied:
                reason = row["reason"]
                counts = report["denied_by_reason"]
                counts[reason] = counts.get(reason, 0) + 1
            for row in rows:
                if row["kind"] == "hit":
                    paths.setdefault(row["path"], set()).update(row["prefixes"])
            for prefixes in paths.values():
                for prefix in prefixes:
                    if prefix not in by_prefix:
                        by_prefix[prefix] = 0
                    by_prefix[prefix] += 1
            by_kind[kind]["probes"] += 1
            by_kind[kind]["hits"] += len(paths)
            by_kind[kind]["failures"] += int(rc != 0)
            by_kind[kind]["denied"] += len(denied)
            # Ein gesperrter Werkstattzugriff ist echte Abhaengigkeit; ein
            # Effekt-Riegel ist Schutz-Abbruch. Beides kann gemeinsam auftreten,
            # deshalb keine falsche exklusive Ursachen-Zuschreibung.
            causes = []
            if rc:
                if paths:
                    causes.append("werkstattzugriff_verweigert")
                if denied:
                    causes.append("schutz_verweigert")
                if not paths and not denied:
                    causes.append("kommando_fehler_ohne_audit_treffer")
                for cause in causes:
                    counts = by_kind[kind]["failure_causes"]
                    counts[cause] = counts.get(cause, 0) + 1
            # Keine gekappte Diagnose: alle pytest-Fehler-/Exception-Zeilen,
            # unveraenderter vollstaendiger Output bleibt daneben erhalten.
            diagnostics = []
            exception_lines = {}
            pytest_errors = 0
            for suffix in (".out", ".err"):
                stream = output_dir / (name + suffix)
                if stream.exists():
                    for line in stream.read_text(encoding="utf-8", errors="replace").splitlines():
                        if re.search(r"(^ERROR |^FAILED |^E\s+|\b\w*(?:Error|Exception):|collected | passed| errors? in )", line):
                            diagnostics.append(line)
                        pytest_errors += int(line.startswith("ERROR "))
                        match = re.match(r"^(?:E\s+)?([\w.]+(?:Error|Exception|Fehler)):", line)
                        if match:
                            error_type = match[1]
                            exception_lines[error_type] = exception_lines.get(error_type, 0) + 1
            by_kind[kind]["collection_errors"] += pytest_errors
            results.append(dict(kind=kind, command=command, returncode=rc, pid=pid,
                                hits=len(paths), denied=len(denied), failure_causes=causes,
                                 unmonitored_children=unmonitored,
                                 python_child_starts=child_starts,
                                 missing_child_ready=missing_ready,
                                 python_children_without_exit=len(unfinished),
                                 nicht_python_kinder=len(native),
                                 nicht_python_programme=native_programs,
                                pytest_collection_errors=pytest_errors,
                                exception_lines_by_type=exception_lines,
                                diagnostics=diagnostics, cwd=str(cwd), log=str(log)))
            report["hits"] += len(paths)
            report["denied"] += len(denied)
            report["failed_commands"] += int(rc != 0)
            print(f"[probe] {name}: Exit {rc}, {len(paths)} Pfade, {len(denied)} verweigert",
                  file=sys.stderr, flush=True)
    failures = sum(v["failures"] for v in by_kind.values())
    # Fehler ohne Treffer sind NICHT Gruen. Rot hat Vorrang, Ausfaelle bleiben
    # trotzdem in results/by_kind einzeln sichtbar (keine kaschierten Abstuerze).
    if report["unmonitored_children"]:
        report.update(verdict="nicht_messbar", exit_code=2,
                       error=("Kind-Prozess ohne gesicherten Hook-Weg; "
                              f"fehlende eigene ready-Nachweise: {report['missing_child_ready']} "
                              "(Abgleich je Start-Kennung des Eltern-Hakens; siehe JSONL)"))
    elif report["python_children_without_exit"]:
        # Quelle Audit-R3: ein Kind ohne Abschlusszeile kann nach der
        # Auswertung noch zugreifen — messbar ist der Lauf dann nicht.
        report.update(verdict="nicht_messbar", exit_code=2,
                       error=("Ueberwachte Python-Kinder ohne Abschlussnachweis "
                              f"(ready ohne exit): {report['python_children_without_exit']}; "
                              "mindestens ein Kind lief bei der Auswertung noch "
                              "(siehe JSONL); Probe-Temp ggf. nicht aufgeraeumt: "
                              f"{temp}"))
    elif report["hits"]:
        report.update(verdict="rot", exit_code=1)
    elif failures or report["denied"]:
        report.update(verdict="nicht_messbar", exit_code=2,
                      error="Probe-Kommandos fehlgeschlagen (siehe results)")
    return report


class ZaehlerFehler(RuntimeError):
    """Sichtbarer Zaehler-Aufruf-Fehler: die Art ist nicht_messbar (Exit 2),
    nie stillem Gruen (Auftrag 3543; Grundregel 'nicht messbar darf nie gruen
    sein, aber Gruen muss erreichbar bleiben')."""


# ---------------------------------------------------------------------------
# Statischer Zaehler (Etappe 1.1, SYS-KSBAU-01 W-KSBAU-1).
# Rot: Werkstatt-Pfad-Literale, Papier-Pfad-Verweise, Eigen-Runner-Label, Hooks auf
# die Werkstatt, __file__-Wurzel als Papier-Ort (semgrep). Information (nie
# Rot): __file__-Wurzeln selbst — der legitime Code-Ort (tool_root, Etappe 2.1).
# ---------------------------------------------------------------------------

# Wert: neun Pfad-Ausschluesse; Quelle: Plan-Zahlbefehl C3, wörtlich (Brief
# 3543). Belegt: am Beleg-Stand 79935d7cca liefert C3 damit exakt 168 Dateien/
# 595 Zeilen (Beleg 1.0, Abschnitt 1). Konsequenz: Papier-/Archiv-/Laufzeit-
# Ordner zaehlen fuer keine Art mit.
GREP_AUSSCHLUESSE = tuple(":(exclude)" + ordner for ordner in (
    _ARCHIV, _DOCS + "/belege", _DOCS + "/befunde", _DOCS + "/vorhaben", "_runtime",
    "scripts/" + _ARCHIV, "regeln/" + _ARCHIV, "tests/" + _ARCHIV,
    _DOCS + "/decisions/" + _ARCHIV,
))
# Quelle: Plan-Zahlbefehl C3, wörtlich; rote Art "Werkstatt-Pfad-Literale
# (G:, Ordnernamen der Werkstatt)", Teil Laufwerksbuchstabe.
C3_MUSTER = r"G:[/\\]"
# Quelle: Plan SYS-KSBAU-01, Abschnitt Zaehlbefehle, C23/C24 (Brief Runde 3).
# Wörtliche Muster; gleiche Ausschluesse wie C3. C23 nutzt -F statt -E.
C23_MUSTER = "//" + "g/"
C24_MUSTER = '"G' + ':"'
# Quelle: Plan SYS-KSBAU-01, Abschnitt Zaehlbefehle, C5, wörtlich
# (Router-Korrektur Z3 im Brief); keine Rekonstruktion aus dem Vergleich.
C5_MUSTER = _DOCS + "/(" + "|".join(_PAPIER_ARTEN) + ")|" + _ARCHIV + "/"
# Quelle: Beleg 1.0, Abschnitt 1 (Satz SH: das Label des Eigen-Runners mit den
# C3-Ausschluessen); rote Art self_hosted aus Plan 1.1.
SH_MUSTER = "self" + "-hosted"
# Quelle: Beleg 1.0, Abschnitt 1 (Satz CPD: 'CLAUDE_PROJECT_DIR' mit den
# C3-Ausschluessen); rote Art "Hooks auf die Werkstatt" aus Plan 1.1.
CPD_MUSTER = r"CLAUDE_PROJECT_DIR"
# Quelle: Plan-Zahlbefehl C4, wörtlich; Information (kein Rot): __file__-
# Wurzeln sind der legitime Code-Ort (tool_root, Etappe 2.1).
C4_MUSTER = r"__file__.*(\.parent|parents\[|dirname)|(dirname|parent).*__file__"
# Wert: ein Muster; Quelle: Plan 1.1 ("G:, Ordnernamen der Werkstatt"),
# Schreibweisen der PATTERNS oben. Konsequenz: auch feste Werkstatt-Orte
# ohne CLAUDE_PROJECT_DIR zaehlen in command-Feldern unter hooks rot.
# Gross-/Kleinschreibung egal; Konfigurations-Kommentare zaehlen nicht.
WERKSTATT_ORDNER = re.compile(
    r"g:[/\\]|00_ai_projekte|01_bau_system|bau_system|kalter[-_ ]stern",
    re.IGNORECASE)
# Quelle: Beleg 1.0, Abschnitt 2 — Regel probe_c.yml v2 (Taint: __file__ ->
# Verknuepfung mit Papier-Ordnernamen, Ketten bis 4 Glieder, v2 findet 46
# Treffer/32 Dateien gegen 12/12 bei git grep; git grep 6 Falsch-Positive).
# Wörtlich aus Papiere:belege/3543_vergleich_1_0/probe_c.yml; im Zaehler je Lauf
# in einen Temp-Ordner geschrieben (kein Repo-Ort, keine Kopplung).
SEMGREP_REGEL_C = """rules:
- id: probe-c-file-root-papier
  languages: [python]
  severity: ERROR
  message: __file__-Wurzel wird mit Papier-Ordnername verknuepft
  mode: taint
  pattern-sources:
  - pattern: __file__
  pattern-sinks:
  - patterns:
    - pattern-either:
      - pattern: $X / "docs" / "vorhaben"
      - pattern: $X / "docs" / "vorhaben" / $Y
      - pattern: $X / "docs" / "vorhaben" / $Y / $Z
      - pattern: $X / "docs" / "vorhaben" / $Y / $Z / $W
      - pattern: $X / "docs" / "befunde"
      - pattern: $X / "docs" / "befunde" / $Y
      - pattern: $X / "docs" / "befunde" / $Y / $Z
      - pattern: $X / "docs" / "befunde" / $Y / $Z / $W
      - pattern: $X / "docs" / "belege"
      - pattern: $X / "docs" / "belege" / $Y
      - pattern: $X / "docs" / "belege" / $Y / $Z
      - pattern: $X / "docs" / "belege" / $Y / $Z / $W
      - pattern: $X / "vorhaben"
      - pattern: $X / "vorhaben" / $Y
      - pattern: $X / "vorhaben" / $Y / $Z
      - pattern: $X / "vorhaben" / $Y / $Z / $W
      - pattern: $X / "befunde"
      - pattern: $X / "befunde" / $Y
      - pattern: $X / "befunde" / $Y / $Z
      - pattern: $X / "befunde" / $Y / $Z / $W
      - pattern: $X / "belege"
      - pattern: $X / "belege" / $Y
      - pattern: $X / "belege" / $Y / $Z
      - pattern: $X / "belege" / $Y / $Z / $W
      - pattern: $X / "_archive"
      - pattern: $X / "_archive" / $Y
      - pattern: $X / "_archive" / $Y / $Z
      - pattern: $X / "_archive" / $Y / $Z / $W
      - pattern: $X.joinpath(..., "vorhaben", ...)
      - pattern: os.path.join($X, ..., "vorhaben", ...)
      - pattern: $X.joinpath(..., "befunde", ...)
      - pattern: os.path.join($X, ..., "befunde", ...)
      - pattern: $X.joinpath(..., "belege", ...)
      - pattern: os.path.join($X, ..., "belege", ...)
      - pattern: $X.joinpath(..., "_archive", ...)
      - pattern: os.path.join($X, ..., "_archive", ...)
    - focus-metavariable: $X
"""

# Wert: Text; Quelle: Beleg 1.0 (Abschnitte 1 und 2) + Plan 1.1. Konsequenz:
# die Grenzen stehen in jeder Zaehler-Ausgabe, nicht nur im Katalog.
GRENZEN_ZAEHLER = (
    "Grenzen: git grep liest nur versionierte (getrackte) Dateien (Beleg 1.0, "
    "Abschnitt 1); die Muster sind zeilenbasiert, Kommentare auf derselben "
    "Zeile zaehlen mit; werkstatt_literal: Dateien als Vereinigung C3/C23/C24, "
    "Treffer als Summe der Zeilentreffer je Muster (Teilzahlen ausgewiesen); "
    "Hooks zaehlen command-Aufrufe unter hooks in JSON/TOML-Harness-Konfigurationen "
    "(keine JSONC-Unterstuetzung, keine Freitexte); semgrep scannt nur scripts/ und tests/ als Python "
    "(Beleg 1.0, Abschnitt 2) und ist optional — fehlt es, ist "
    "file_wurzel_als_papier_ort nicht_messbar (Exit 2), nie still gruen; "
    "__file__-Wurzeln sind Information (legitimer Code-Ort, tool_root, "
    "Etappe 2.1) und machen nie rot; die Suchmuster dieser Datei "
    "(scripts/ks_bau_lauf_messung.py) sind aus Teilen gebildet und treffen sich "
    "deshalb nicht selbst; die Datei wird ohne Pfad-Ausschluss mitgezaehlt.")


def _git_grep_zaehlung(wurzel, muster, binaer_ueberspringen=True, pfadspec=(".",),
                       festes_muster=False):
    """Datei-/Zeilenzahl eines git grep; git-Vertrag: Exit 1 = keine Treffer.

    Quelle Beleg 1.0, Abschnitt 1: git grep liest nur versionierte Dateien,
    kennt .gitattributes und ist in Git schon vorhanden (Router-Entscheid aus
    dem Vergleich). Zaehl-Flag -c (je Datei die Trefferzahl) statt des
    Plan-l: dieselbe Treffermenge, Dateien und Treffer aus EINEM Lauf; der
    Beleg benutzt -l und -c parallel mit identischen Dateimengen.
    GIT_TERMINAL_PROMPT=0: git grep/rev-parse fragen nie interaktiv; der Wert
    verhindert nur ein Haengen an dieser Systemgrenze.
    """
    schalter = "-c" + ("I" if binaer_ueberspringen else "") + ("F" if festes_muster else "E")
    argv = ["git", "grep", schalter, muster, "--", *pfadspec, *GREP_AUSSCHLUESSE]
    lauf = subprocess.run(argv, cwd=str(wurzel), capture_output=True, text=True,
                          encoding="utf-8", errors="replace",
                          stdin=subprocess.DEVNULL, creationflags=flags_verborgen(),
                          env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    if lauf.returncode == 1:
        return {}
    if lauf.returncode != 0:
        raise ZaehlerFehler(
            f"git grep fehlgeschlagen (Exit {lauf.returncode}): "
            f"{lauf.stderr.strip() or 'keine stderr-Meldung'}")
    dateien = {}
    for zeile in lauf.stdout.splitlines():
        if not zeile:
            continue
        # Format "<pfad>:<zahl>"; Repo-relative Pfadnamen tragen keinen
        # Doppelpunkt (Windows-Dateinamen duerfen keinen tragen), daher
        # rechts spalten.
        pfad, trenner, zahl = zeile.rpartition(":")
        if not trenner or not zahl.isdigit():
            raise ZaehlerFehler(f"Unerwartete git grep -c Zeile: {zeile!r}")
        dateien[pfad] = int(zahl)
    return dateien


def _hook_werkstatt_zaehlung(wurzel):
    """Hook-Aufrufe, nicht Fliesstext: Quelle Plan 1.1/Tabelle (b), Brief Z2.

    git grep waehlt nur getrackte Harness-Konfigurationen. Darin werden
    command-Felder unter hooks gezaehlt, nicht Dokumentation, Kommentare,
    Berechtigungslisten oder MCP-Server. JSON/TOML werden strukturell gelesen:
    auch mehrere Aufrufe auf einer Zeile zaehlen einzeln. $CLAUDE_PROJECT_DIR
    mit Pfadfortsetzung bindet den Hook an den Projektbaum und ist ROT,
    ebenso ein festes Werkstatt-Literal auch ohne diese Variable. Die
    Variable allein ohne Pfad ist kein Hook-Pfad. Keine Konfiguration wird
    ausgefuehrt oder geaendert. JSONC ist hier nicht unterstuetzt.
    """
    konfigurationen = (
        ".claude/settings*.json", ".codex/hooks.json", ".codex/config.toml",
        ".pi/settings.json", ".pi/hooks.json", ".pi/config.toml",
        "opencode.json", ".opencode/opencode.json", ".opencode/hooks.json",
    )
    lauf = subprocess.run(["git", "grep", "-liIE",
                           CPD_MUSTER + "|" + WERKSTATT_ORDNER.pattern + "|" + C23_MUSTER + "|" + C24_MUSTER,
                           "--", *konfigurationen, *GREP_AUSSCHLUESSE],
                          cwd=str(wurzel), capture_output=True, text=True,
                          encoding="utf-8", errors="replace",
                          stdin=subprocess.DEVNULL, creationflags=flags_verborgen(),
                          env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    if lauf.returncode == 1:
        return {}, 0
    if lauf.returncode != 0:
        raise ZaehlerFehler(
            f"git grep fehlgeschlagen (Exit {lauf.returncode}): "
            f"{lauf.stderr.strip() or 'keine stderr-Meldung'}")
    def befehle(knoten):
        if isinstance(knoten, dict):
            for key, wert in knoten.items():
                if key == "command" and isinstance(wert, (str, list)):
                    yield wert if isinstance(wert, str) else " ".join(wert)
                else:
                    yield from befehle(wert)
        elif isinstance(knoten, list):
            for wert in knoten:
                yield from befehle(wert)

    rote = {}
    kandidaten = 0
    for pfad in lauf.stdout.splitlines():
        try:
            text = (Path(wurzel) / pfad).read_text(encoding="utf-8-sig")
            if pfad.endswith(".toml"):
                import tomllib
                daten = tomllib.loads(text)
            else:
                daten = json.loads(text)
            if not isinstance(daten, dict):
                raise ValueError("Konfiguration muss ein Objekt sein")
            # hooks ist laut Harness-Schema optional; ohne hooks kein Aufruf.
            for befehl in befehle(daten.get("hooks", {})):
                kandidaten += 1
                if (re.search(r"\$\{?CLAUDE_PROJECT_DIR\}?[/\\]", befehl)
                        or WERKSTATT_ORDNER.search(befehl) or C23_MUSTER in befehl
                        or C24_MUSTER in befehl):
                    rote[pfad] = rote.get(pfad, 0) + 1
        except (OSError, ValueError, TypeError) as exc:
            raise ZaehlerFehler(f"Hook-Konfiguration {pfad} nicht lesbar: {exc}") from exc
    return rote, kandidaten


def _semgrep_ergebnis(semgrep_pfad, wurzel):
    """semgrep mit Regel probe_c.yml v2 (Beleg 1.0); Ergebnisliste oder ZaehlerFehler.

    Quelle Beleg 1.0, Abschnitt 2: Befehl wörtlich (--metrics=off
    --disable-version-check --quiet --json -o <out> --config <regel>
    --x-ignore-semgrepignore-files --exclude _archive scripts tests). Die
    Regel ist als Konstante SEMGREP_REGEL_C eingebettet (wörtlich aus
    Papiere:belege/3543_vergleich_1_0/probe_c.yml) und wird je Lauf in einen
    Temp-Ordner geschrieben. Eigenheiten aus dem Beleg: ohne
    --x-ignore-semgrepignore-files ueberspringt semgrep tests/ (eingebaute
    .semgrepignore); der JSON-Zeilentext heisst ohne Login 'requires login' —
    der Zaehler liest nur results/Zaehlfelder, keine Zeilentexte, und bleibt
    davon unabhaengig. Kein Produkt-Timeout: --timeout 0 hebt die versteckte
    Vorgabe von 5 s je Regel und Datei auf (Quelle: semgrep scan --help,
    Version 1.190.0: 0 = kein Zeitlimit). Grund: Probelauf 51544229242
    brach mit Timeout auf scripts/orca_ticket.py ab, zwei Vorlaeufe waren
    gruen. Folge: keine Zeitgrenze je Datei; ein Haenger endet an der
    GitHub-Grenze von 360 Minuten je Job (GitHub Actions usage limits).
    errors bleiben ZaehlerFehler / nicht messbar, nie still gruen (T7-80).
    """
    with tempfile.TemporaryDirectory(prefix="ks-zaehler-regel-") as temp:
        regel = Path(temp) / "probe_c.yml"
        regel.write_text(SEMGREP_REGEL_C, encoding="utf-8")
        ausgabe = Path(temp) / "ergebnis.json"
        lauf = subprocess.run(
            [str(semgrep_pfad), "--metrics=off", "--disable-version-check",
             "--quiet", "--json", "-o", str(ausgabe), "--config", str(regel),
             "--timeout", "0",
             "--x-ignore-semgrepignore-files", "--exclude", "_archive",
             "scripts", "tests"],
            cwd=str(wurzel), capture_output=True, text=True,
            stdin=subprocess.DEVNULL, creationflags=flags_verborgen())
        if lauf.returncode != 0:
            diagnose = (lauf.stderr or "").strip() or (lauf.stdout or "").strip()
            raise ZaehlerFehler(
                f"semgrep fehlgeschlagen (Exit {lauf.returncode}): "
                f"{diagnose or 'keine Ausgabe'}")
        try:
            daten = json.loads(ausgabe.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ZaehlerFehler(f"semgrep-Ergebnis nicht lesbar: {exc}") from exc
        fehler = daten.get("errors") or []
        if fehler:
            raise ZaehlerFehler("semgrep meldet Fehler: "
                                + json.dumps(fehler, ensure_ascii=True))
        return daten.get("results", [])


def _art_status(zaehlung):
    """Einheitlicher Art-Eintrag: Status, Dateien, Treffer (je Datei die Zahl)."""
    return dict(status="treffer" if zaehlung else "leer",
                dateien=len(zaehlung), treffer=sum(zaehlung.values()))


def zaehle(wurzel, *, semgrep_pfad=None, semgrep_lauf=None):
    """Statischer Zaehler (Etappe 1.1): rote Kopplungs-Arten getrennt von Information.

    Urteil: rot (Exit 1), wenn eine rote Art Treffer hat — Rot hat Vorrang,
    auch wenn eine andere Art nicht messbar ist (die gemessenen Treffer sind
    echte Kopplung; Beispiel A1 verlangt am heutigen Stand Rot mit Zahlen je
    Art); nicht_messbar (Exit 2), wenn keine rote Art Treffer hat, aber eine
    Art nicht messbar ist (z.B. semgrep fehlt) — nie still gruen; gruen
    (Exit 0), wenn alle roten Arten 0 sind und alles messbar war.
    """
    wurzel = Path(wurzel).resolve()
    gruende = {}
    rote_arten = {}
    teilzahlen = {}
    try:
        gesamt = {}
        for name, muster, fest in (("C3", C3_MUSTER, False),
                                   ("C23", C23_MUSTER, True),
                                   ("C24", C24_MUSTER, False)):
            zaehlung = _git_grep_zaehlung(wurzel, muster, festes_muster=fest)
            teilzahlen[name] = _art_status(zaehlung)
            for pfad, anzahl in zaehlung.items():
                gesamt[pfad] = gesamt.get(pfad, 0) + anzahl
        # Dateien = Vereinigung; Treffer = Summe der drei Plan-Zaehler.
        # Eine Zeile mit mehreren Literal-Arten zaehlt je Muster einmal.
        rote_arten["werkstatt_literal"] = dict(_art_status(gesamt), teilzahlen=teilzahlen)
    except ZaehlerFehler as exc:
        rote_arten["werkstatt_literal"] = dict(
            status="nicht_messbar", dateien=0, treffer=0, teilzahlen=teilzahlen)
        gruende["werkstatt_literal"] = str(exc)
    for name, muster, pfadspec in (
            ("papier_verweis", C5_MUSTER, (".",)),
            ("self_hosted", SH_MUSTER, (".",))):
        try:
            rote_arten[name] = _art_status(_git_grep_zaehlung(wurzel, muster, pfadspec=pfadspec))
        except ZaehlerFehler as exc:
            rote_arten[name] = dict(status="nicht_messbar", dateien=0, treffer=0)
            gruende[name] = str(exc)
    try:
        rote, kandidaten = _hook_werkstatt_zaehlung(wurzel)
        rote_arten["hook_werkstatt"] = dict(
            status="treffer" if rote else "leer", dateien=len(rote),
            treffer=sum(rote.values()), kandidaten_aufrufe=kandidaten, je_datei=rote)
    except ZaehlerFehler as exc:
        rote_arten["hook_werkstatt"] = dict(status="nicht_messbar", dateien=0, treffer=0)
        gruende["hook_werkstatt"] = str(exc)
    # semgrep-Pfad: explizite Angabe gilt, sonst Suche auf PATH. Fehlt semgrep,
    # ist die Art nicht messbar (laut benannt), nie still gruen (Auftrag 3543).
    programm = (str(Path(semgrep_pfad)) if semgrep_pfad is not None
                else shutil.which("semgrep"))
    if programm is None:
        rote_arten["file_wurzel_als_papier_ort"] = dict(
            status="nicht_messbar", dateien=0, treffer=0)
        gruende["file_wurzel_als_papier_ort"] = (
            "semgrep nicht gefunden: weder --semgrep angegeben noch auf PATH; "
            "die Art ist nicht messbar, das Urteil ist hoechstens Exit 2, nie "
            "still gruen")
    else:
        try:
            ergebnisse = (semgrep_lauf or _semgrep_ergebnis)(programm, wurzel)
            zaehlung = {}
            for resultat in ergebnisse:
                zaehlung[resultat["path"]] = zaehlung.get(resultat["path"], 0) + 1
            # Sammel-Nachbesserung 4 (cr-3): je Datei mit ausgeben, damit der Mess-Job Art und Datei nennen kann
            rote_arten["file_wurzel_als_papier_ort"] = dict(_art_status(zaehlung), je_datei=zaehlung)
        except ZaehlerFehler as exc:
            rote_arten["file_wurzel_als_papier_ort"] = dict(
                status="nicht_messbar", dateien=0, treffer=0)
            gruende["file_wurzel_als_papier_ort"] = str(exc)
    information = {}
    try:
        information["file_wurzel"] = _art_status(_git_grep_zaehlung(
            wurzel, C4_MUSTER, binaer_ueberspringen=False, pfadspec=("*.py",)))
    except ZaehlerFehler as exc:
        information["file_wurzel"] = dict(status="nicht_messbar", dateien=0, treffer=0)
        gruende["file_wurzel"] = str(exc)
    rot = any(art["status"] == "treffer" for art in rote_arten.values())
    if rot:
        urteil, code = "rot", 1
    elif gruende:
        urteil, code = "nicht_messbar", 2
    else:
        urteil, code = "gruen", 0
    return dict(
        verdict=urteil, exit_code=code, wurzel=str(wurzel), semgrep=programm,
        rote_arten=rote_arten, information=information,
        nicht_messbar_gruende=gruende,
        zaehlweise=dict(
            ausschluesse=list(GREP_AUSSCHLUESSE),
            muster={"werkstatt_literal": {"C3": C3_MUSTER, "C23": C23_MUSTER,
                                           "C24": C24_MUSTER},
                    "papier_verweis": C5_MUSTER,
                    "self_hosted": SH_MUSTER,
                    "hook_werkstatt": ("command unter hooks in Harness-Konfiguration: "
                                       "$CLAUDE_PROJECT_DIR/Pfad ODER Werkstatt-Literal"),
                    "file_wurzel": C4_MUSTER},
            semgrep_regel=("probe_c.yml v2, wörtlich aus "
                           + _DOCS + "/belege/3543_vergleich_1_0/probe_c.yml (Beleg 1.0)")),
        grenzen=GRENZEN_ZAEHLER)


def _zaehler_text(report, *, kopf=True):
    zeilen = []
    if kopf:
        zeilen.append(
            f"Urteil: {report['verdict']}; Exit: {report['exit_code']}; "
            f"Wurzel: {report['wurzel']}; semgrep: {report['semgrep']}")
    zeilen.append("Je roter Art: " + json.dumps(report["rote_arten"], ensure_ascii=True))
    zeilen.append("Information (__file__-Wurzeln, kein Rot): "
                  + json.dumps(report["information"], ensure_ascii=True))
    zeilen.append("Nicht messbar: "
                  + json.dumps(report["nicht_messbar_gruende"], ensure_ascii=True))
    zeilen.append(report["grenzen"])
    return "\n".join(zeilen) + "\n"


def _wurzel_aus_git(cwd):
    """Vorgabe-Wurzel: git rev-parse --show-toplevel im aktuellen Arbeitsordner.

    Quelle: Brief 3543 ('Vorgabe: Repo des Skripts per git rev-parse im CWD,
    nie fest verdrahtet'). Kein Fallback auf den Skript-Ort: schlaegt der
    Aufruf fehl, ist der Zaehler nicht messbar (Exit 2); er ratet nicht.
    """
    lauf = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=str(cwd),
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", stdin=subprocess.DEVNULL,
                          creationflags=flags_verborgen(),
                          env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    if lauf.returncode != 0:
        raise ZaehlerFehler(
            f"git rev-parse --show-toplevel fehlgeschlagen (Exit {lauf.returncode}): "
            f"{lauf.stderr.strip() or 'keine stderr-Meldung'}")
    return Path(lauf.stdout.strip())


def _messen_ergebnis(statisch, dynamisch, wurzel, semgrep):
    """Gesamturteil: rot, wenn einer rot; sonst nicht_messbar, wenn einer nicht
    messbar ist (Exit 3 behaelt die Bedeutung Selbsttest-Scheitern der Probe,
    sonst 2); sonst gruen. Quelle: Brief 3543, Punkt 3.
    """
    codes = (statisch["exit_code"], dynamisch["exit_code"])
    if 1 in codes:
        urteil, code = "rot", 1
    elif 3 in codes:
        urteil, code = "nicht_messbar", 3
    elif 2 in codes:
        urteil, code = "nicht_messbar", 2
    else:
        urteil, code = "gruen", 0
    return dict(verdict=urteil, exit_code=code, wurzel=wurzel, semgrep=semgrep,
                statisch=statisch, dynamisch=dynamisch)


def _messen_text(report):
    dynamisch = report["dynamisch"]
    zeilen = [
        f"Urteil: {report['verdict']}; Exit: {report['exit_code']}; "
        f"Wurzel: {report['wurzel']}; semgrep: {report['semgrep']}",
        "Statisch (zaehler):",
    ]
    zeilen.extend(_zaehler_text(report["statisch"], kopf=False).rstrip("\n").splitlines())
    zeilen.append(
        "Dynamisch (probe): Urteil %s; Exit %s; Pfade %s; fehlgeschlagene/"
        "abgebrochene Kommandos %s; verweigerte Effekte %s"
        % (dynamisch["verdict"], dynamisch["exit_code"], dynamisch["hits"],
           dynamisch["failed_commands"], dynamisch["denied"]))
    zeilen.append(f"Roh-Logs: {report.get('log_dir')}")
    return "\n".join(zeilen) + "\n"


def _probe_lauf(args):
    repo = args.repo_root.resolve()
    if not (repo / "scripts").is_dir() or not (repo / "tests").is_dir():
        raise ValueError("--repo-root braucht scripts/ und tests/")
    logs = args.log_dir
    if logs is None:
        # Quelle R10: Produkt-Vorgabe ohne Ticket-/Werkstatt-Kopplung.
        # mkdtemp im System-Temp bleibt fuer die Rohdiagnose erhalten;
        # --log-dir legt weiterhin einen expliziten Laufzeit-Ort fest.
        logs = Path(tempfile.mkdtemp(prefix="ks-bau-probe-"))
    blocked = ([repo / p for p in BLOCKED_DIRS] if args.blocked_prefix is None
               else [p.resolve() for p in args.blocked_prefix])
    probes, skipped = default_probes(repo)
    report = run_probes(probes, blocked, logs, repo)
    report["skipped_help"] = skipped
    report["help_coverage"] = dict(scheduled=sum(k == "help" for k, _ in probes),
                                   skipped=len(skipped))
    if args.result_file is not None:
        args.result_file.parent.mkdir(parents=True, exist_ok=True)
        args.result_file.write_text(json.dumps(report, ensure_ascii=True, indent=2) + "\n",
                                    encoding="utf-8")
    if args.summary_file is not None:
        args.summary_file.parent.mkdir(parents=True, exist_ok=True)
        args.summary_file.write_text(
            f"Urteil: {report['verdict']}; Exit: {report['exit_code']}; Pfade: {report['hits']}; "
            f"fehlgeschlagene/abgebrochene Kommandos: {report['failed_commands']}; "
             f"verweigerte Effekte: {report['denied']}\n"
              + f"Python-Kinder ohne gesicherten Hook-Weg: {report['unmonitored_children']}; "
              + f"Python-Kindstartversuche: {report['python_child_starts']}; "
              + f"fehlende eigene ready-Nachweise: {report['missing_child_ready']}; "
              + f"Python-Kinder ohne Abschlussnachweis: {report['python_children_without_exit']}; "
             + f"nicht_python_kinder: {report['nicht_python_kinder']}; Programme: "
             + json.dumps(report["nicht_python_programme"], ensure_ascii=True) + "\n"
            + "Je Art: " + json.dumps(report["by_kind"], ensure_ascii=True) + "\n"
            + "Je Praefix: " + json.dumps(report["by_prefix"], ensure_ascii=True) + "\n"
            + "Verweigerte Effekte: " + json.dumps(report["denied_by_reason"], ensure_ascii=True) + "\n"
            + f"Ausgelassene --help-Skripte: {len(skipped)} (Details im JSON)\n"
            + f"Roh-Logs: {logs}\n" + report["limit"] + "\n", encoding="utf-8")
    return report


def _zaehler_lauf(args):
    """Unterbefehl zaehler: statischer Zähler (Etappe 1.1)."""
    repo = (args.wurzel.resolve() if args.wurzel is not None
            else _wurzel_aus_git(Path.cwd()))
    report = zaehle(repo, semgrep_pfad=args.semgrep)
    if args.result_file is not None:
        args.result_file.parent.mkdir(parents=True, exist_ok=True)
        args.result_file.write_text(json.dumps(report, ensure_ascii=True, indent=2) + "\n",
                                    encoding="utf-8")
    if args.summary_file is not None:
        args.summary_file.parent.mkdir(parents=True, exist_ok=True)
        args.summary_file.write_text(_zaehler_text(report), encoding="utf-8")
    return report


def _messen_lauf(args):
    """Unterbefehl messen: Gesamturteil aus statischem Zaehler und Probe."""
    repo = args.repo_root.resolve()
    if not (repo / "scripts").is_dir() or not (repo / "tests").is_dir():
        raise ValueError("--repo-root braucht scripts/ und tests/")
    semgrep = str(args.semgrep) if args.semgrep is not None else None
    statisch = zaehle(repo, semgrep_pfad=args.semgrep)
    logs = args.log_dir
    if logs is None:
        # Quelle R10: Produkt-Vorgabe ohne Ticket-/Werkstatt-Kopplung
        # (wie probe --log-dir); Rohdiagnose bleibt im System-Temp erhalten.
        logs = Path(tempfile.mkdtemp(prefix="ks-bau-messung-"))
    blocked = ([repo / p for p in BLOCKED_DIRS] if args.blocked_prefix is None
               else [p.resolve() for p in args.blocked_prefix])
    probes, skipped = default_probes(repo)
    dynamisch = run_probes(probes, blocked, logs, repo)
    dynamisch["skipped_help"] = skipped
    dynamisch["help_coverage"] = dict(scheduled=sum(k == "help" for k, _ in probes),
                                      skipped=len(skipped))
    report = _messen_ergebnis(statisch, dynamisch, str(repo), semgrep)
    report["log_dir"] = str(logs)
    if args.result_file is not None:
        args.result_file.parent.mkdir(parents=True, exist_ok=True)
        args.result_file.write_text(json.dumps(report, ensure_ascii=True, indent=2) + "\n",
                                    encoding="utf-8")
    if args.summary_file is not None:
        args.summary_file.parent.mkdir(parents=True, exist_ok=True)
        args.summary_file.write_text(_messen_text(report), encoding="utf-8")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    probe = sub.add_parser("probe", help="Python-Teilprobe aus neutralen Temp-Ordnern")
    probe.add_argument("--json", action="store_true", help="nur Ergebnis-JSON auf stdout")
    probe.add_argument("--repo-root", type=Path, default=_SKRIPT_ORDNER.parent)
    probe.add_argument("--blocked-prefix", action="append", type=Path,
                       help="ersetzt die Standard-Sperrpraefixe; mehrfach moeglich")
    probe.add_argument("--log-dir", type=Path, help="frischer Ordner fuer JSONL/Roh-Ausgaben")
    probe.add_argument("--result-file", type=Path, help="Ergebnis-JSON zusaetzlich ablegen")
    probe.add_argument("--summary-file", type=Path, help="Text-Zusammenfassung zusaetzlich ablegen")
    zaehler = sub.add_parser(
        "zaehler",
        help="Statischer Zaehler (Etappe 1.1): rote Kopplungs-Arten getrennt von __file__-Information")
    zaehler.add_argument("--json", action="store_true", help="nur Ergebnis-JSON auf stdout")
    zaehler.add_argument(
        "--wurzel", type=Path, default=None,
        help="Git-Repo, das gezaehlt wird; Vorgabe: git rev-parse --show-toplevel im "
             "aktuellen Arbeitsordner (nicht fest verdrahtet)")
    zaehler.add_argument(
        "--semgrep", type=Path, default=None,
        help="semgrep-Programm fuer die Art file_wurzel_als_papier_ort; Vorgabe: Suche "
             "auf PATH; fehlt semgrep, ist diese Art nicht_messbar (Exit 2), nie still gruen")
    zaehler.add_argument("--result-file", type=Path, help="Ergebnis-JSON zusaetzlich ablegen")
    zaehler.add_argument("--summary-file", type=Path, help="Text-Zusammenfassung zusaetzlich ablegen")
    messen = sub.add_parser(
        "messen",
        help="Gesamturteil: statischer Zaehler und dynamische Probe zusammen "
             "(rot, wenn einer rot; sonst nicht_messbar, wenn einer nicht messbar ist)")
    messen.add_argument("--json", action="store_true", help="nur Ergebnis-JSON auf stdout")
    messen.add_argument("--repo-root", type=Path, default=_SKRIPT_ORDNER.parent,
                        help="Code-Ort fuer Zaehler und Probe; braucht scripts/ und tests/")
    messen.add_argument("--semgrep", type=Path, default=None, help="wie zaehler --semgrep")
    messen.add_argument("--blocked-prefix", action="append", type=Path,
                        help="wie probe --blocked-prefix; mehrfach moeglich")
    messen.add_argument("--log-dir", type=Path, help="wie probe --log-dir")
    messen.add_argument("--result-file", type=Path, help="Ergebnis-JSON zusaetzlich ablegen")
    messen.add_argument("--summary-file", type=Path, help="Text-Zusammenfassung zusaetzlich ablegen")
    args = parser.parse_args(argv)
    try:
        if args.action == "probe":
            report = _probe_lauf(args)
        elif args.action == "zaehler":
            report = _zaehler_lauf(args)
        else:
            report = _messen_lauf(args)
    except Exception as exc:
        # CLI-Systemgrenze, R5: unerwarteter Absturz darf nie Exit 1 (= rot)
        # vortaeuschen. Kein Weiterlauf/Default im Inneren der Messpipeline.
        report = dict(verdict="nicht_messbar", exit_code=2,
                      error=f"{type(exc).__name__}: {exc}")
    if args.json:
        print(json.dumps(report, ensure_ascii=True))
    else:
        print(json.dumps(report, ensure_ascii=True, indent=2))
    return report["exit_code"]


if __name__ == "__main__":
    raise SystemExit(main())
