#!/usr/bin/env python3
"""SYS-NEUTRAL-01 W-NEU-5 - OpenCode Pre-Tool-Gate-Adapter (duenne Uebersetzungsschicht).

Ruft AUSSCHLIESSLICH bestehende Pruef-Kerne auf - KEINE eigene Erkennungslogik hier:
  - checks.git_verwerfen.verwerfen_grund                     -> Verlust ungesicherter Arbeit
    (lazy bei git+Verb; eigener Ausfall blockiert sichtbar wie ein Plugin-Ausfall)
  - checks.mainfolder.pruefe_edit / pruefe_shell               -> Hauptordner-Schreib-Sperre
    (beide Stufen: Hauptordner-Riegel + fremde Set-Arbeitskopie; SYS-SPERRABRISS-01 E4 - die
    Pruefung liegt im Kern, dieser Adapter liefert nur Nutzlast und Failure-Policy)
  - checks.git_stash                                           -> Stash-Riegel am Shell-Kanal
  - checks.prozess_ende                                        -> direkte Namens-Beendigung
    (wie Stash: bei eigenem Lade-/Prueffehler fail-open)
  - checks.secret._is_secret -> read-Dateiziel (E2, #575; kein Such-Riegel)
    Suchen bleiben frei (W-SPERRABRISS-E1A).
Der Persona-Schutz (checks.persona + Shell-Scan auf prompts/*.md) ist entfernt
(W-SPERRABRISS-E3A1, Hans-Massstab 2026-10-23: mechanische Sperre ohne Nutzen).

AUFRUF-VERTRAG (vom .opencode/plugins/ks_gate_hook/index.js gebaut): stdin = EIN JSON-Objekt
  {"tool": "<opencode-tool-name>", "args": {...}, "cwd": "<absoluter pfad>"}
V2-Laufbeleg: MEMO_SYS-OPENCODE2-01_Messung-E2-Plugins-2.4.4.md, Abschnitt 2 (2026-12-06).
ctx.tool.hook('execute.before') liefert event.tool und event.input;
read/edit/write benutzen input.path, shell benutzt input.command und input.workdir.
execute (Code Mode) wird bis zum Beleg innerer Schreib-/Shell-Hooks verweigert.
Der JS-Transport reicht event.input unveraendert als args durch.

FIX 2026-07-20 (Codex-Gegencheck-Fund #1, Hans-verifiziert): "patch" war NIE ein echter OpenCode-
Tool-Name. Re-verifiziert gegen den echten OpenCode-Quellcode (github.com/anomalyco/opencode,
packages/opencode/src/tool/apply_patch.ts) UND opencode.ai/docs/tools/: das dritte Datei-Edit-Tool
heisst "apply_patch" und liefert seinen GESAMTEN Patch-Text (moeglicherweise mehrere Dateien) im
Feld `args.patchText` (Zod/Effect-Schema `{ patchText: string }`) - KEIN `filePath`-Feld wie bei
edit/write. Das Patch-Format ist identisch zu Codex' apply_patch-V4A-Format (verifiziert gegen
packages/core/src/patch.ts: "*** Begin Patch"/"*** Update File:"/"*** Add File:"/
"*** Delete File:"/"*** End Patch") - die Struktur-Uebersetzung laeuft deshalb ueber denselben
geteilten Parser wie am Codex-Kanal (_v4a_patch.py), keine zweite Kopie.

ECHTE OPENCODE-TOOL-NAMEN (verifiziert 2026-07-19 gegen `opencode.ai/docs/plugins/` Beispiele +
`node_modules/opencode-ai@1.18.3`-Paket-Strings auf dieser Maschine - `read`/`bash` sind in der
offiziellen Doku als Beispiel-Tool-Namen belegt; `edit`/`write`/`apply_patch` sind die opencode-Tool-
IDs des Kern-Toolsets, klein geschrieben, wie ALLE dokumentierten Tool-Namen (`read`, `bash`)
lowercase sind - Konvention konsistent uebernommen, NICHT geraten aus Claude-Konvention (dort
PascalCase `Edit`/`Write`/`Bash`). Falls ein zukuenftiges opencode-Release andere Namen nutzt,
ist dieser Adapter FAIL-OPEN bei unbekanntem `tool`-Wert (Zeile im Skript: unbekannt -> exit 0),
schweigt also lieber, statt falsch zu blocken.

FAILURE-POLICY:
  - Hauptordner-Kern (Datei-Edit-Tools + Shell) = fail-OPEN bei EIGENEM internen Fehler (Zusatzgurt;
    ein Crash darf NIE die ganze OpenCode-Session lahmlegen). NUR ein positiv erkannter Treffer blockt.
  - apply_patch-Struktur = fail-CLOSED: Tool erkannt, aber Patch-Text nicht extrahierbar oder der
    V4A-Parser nicht ladbar -> BLOCK (Ziel unbestimmbar, koennte Hauptordner-Datei sein).

EXIT-KONVENTION: 0 = ALLOW, 2 = DENY (Grund auf stderr). Der V2-JS-Adapter
(.opencode/plugins/ks_gate_hook/index.js) wirft bei Exit != 0 ein Error(reason).
Der Block im ctx.tool.hook("execute.before") ist am Produktionsplugin live belegt
(tests/live_oc_gate_v2.py; MEMO_SYS-OPENCODE2-01_Messung-E2-Plugins-2.4.4.md, Runde 4).
apply_patch/patchText oben ist ein historischer V1-Beleg. Runde 5 mit 2.4.4:
apply_patch ist im echten Toolset nicht vorhanden (MEMO_SYS-OPENCODE2-01_Messung-E2-Plugins-2.4.4.md).
Kein erfundenes V2-Feld: sollte es spaeter auftauchen, bleibt der Parser fail-closed.
"""
import json
import os
import shutil
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

try:
    from checks import mainfolder as _mainfolder
except Exception:
    _mainfolder = None

try:
    from checks.git_stash import uses_git_stash as _uses_git_stash
except Exception:
    _uses_git_stash = None  # fail-open: Kern nicht ladbar -> Stash-Scan laesst durch

try:
    from checks.prozess_ende import beendet_nach_namen as _beendet_nach_namen
except Exception:
    _beendet_nach_namen = None  # fail-open wie die Stash-Pruefung

# Geteilter V4A-Patch-Parser (scripts/hooks/_v4a_patch.py) - OpenCodes apply_patch-Tool sendet
# denselben V4A-Text wie Codex' apply_patch (WebFetch-verifiziert gegen packages/core/src/patch.ts
# im echten OpenCode-Quellcode). EIN Parser statt zweier fast identischer Kopien.
try:
    from _v4a_patch import split_patch_sections as _split_patch_sections
except Exception:
    _split_patch_sections = None

_EDIT_TOOLS = {"edit"}     # opencode 'edit' = In-Place-Aenderung (old/newString), Vertrag wie "Edit"
_WRITE_TOOLS = {"write"}   # opencode 'write' = Voll-Inhalt-Schreiben, Vertrag wie "Write"
_PATCH_TOOLS = {"apply_patch"}  # opencode 'apply_patch' = V4A-Multi-Datei-Patch (args.patchText)
_BASH_TOOLS = {"bash", "shell"}  # V2: shell (live gemessen, E2 #575)


def _check_read(args, cwd):
    """Nur Dateiziel, keine Inhaltssuche. Defekte Policy verweigert sichtbar."""
    try:
        from checks.secret import _is_secret
        path = _file_path_of(args)
        if not path:
            return "read: Dateiziel fehlt -> blockiert (fail-closed)."
        if _is_secret(path, cwd):
            return "Geheimnis-Datei lesen -> blockiert (deny_policy.json)."
    except Exception:
        return "read: Schluessel-Policy nicht pruefbar -> blockiert (fail-closed)."
    return None


def _emit_block(reason):
    try:
        sys.stdout.write(json.dumps({"decision": "block", "reason": reason}))
    except Exception:
        pass
    sys.stderr.write("SYS-NEUTRAL-01 KS-Gate (OpenCode): " + reason + "\n")
    return 2


def _file_path_of(args):
    if not isinstance(args, dict):
        return None
    for key in ("filePath", "file_path", "path"):
        v = args.get(key)
        if isinstance(v, str) and v:
            return v
    return None


def _check_mainfolder_edit(args, cwd):
    """Datei-Edit-Tool gegen den einen Hauptordner-Prüf-Kern (Stufe 1 + fremde Set-Kopie).
    fail-open, solange der Kern selbst nicht ladbar ist (Hauptordner ist Zusatzgurt)."""
    if _mainfolder is None:
        return None
    file_path = _file_path_of(args)
    if not file_path:
        return None
    urteil = _mainfolder.pruefe_edit(file_path, cwd)
    return urteil.grund if urteil.blockiert else None


def _patch_sections(args):
    """Datei-Sektionen eines opencode apply_patch-Aufrufs (args.patchText) ueber denselben
    V4A-Parser wie Codex (scripts/hooks/_v4a_patch.py). Returns (sections, reason) - reason
    (str) = fail-closed-Block, dann sections None."""
    if _split_patch_sections is None:
        return None, ("V4A-Patch-Parser (_v4a_patch) nicht ladbar -> apply_patch im Zweifel "
                      "blockiert (fail-closed).")
    patch_text = args.get("patchText") if isinstance(args, dict) else None
    if not isinstance(patch_text, str) or not patch_text.strip():
        # FIX 2026-07-20 (GLM-5.2-Gegencheck M1): 'apply_patch' wurde als Tool erkannt, aber der
        # Patch-Text ist aus dem erwarteten Feld nicht extrahierbar (fehlt/leer/Schema-Drift, z.B.
        # opencode benennt 'patchText' kuenftig um). Hier steht bereits fest, dass geschrieben
        # werden soll, nur das Ziel ist unbekannt. Silent-ALLOW wuerde bei Feldnamen-Drift JEDEN
        # apply_patch-Aufruf auf eine Hauptordner-Datei lautlos durchlassen -> fail-closed.
        return None, ("apply_patch: Patch-Inhalt nicht extrahierbar, Ziel koennte Hauptordner-"
                      "Datei sein -> fail-closed.")
    return _split_patch_sections(patch_text), None


def _check_apply_patch_mainfolder(sections, cwd):
    if _mainfolder is None:
        return None
    for _kind, path, _body in sections:
        urteil = _mainfolder.pruefe_edit(path, cwd)
        if urteil.blockiert:
            return "%s (%s)" % (urteil.grund, path)
    return None


def _shell_name():
    """Host-Auswahl wie shellName() in ks_orte: nur auffindbare SHELL zaehlt."""
    def kind(path):
        name = os.path.splitext(path.replace("\\", "/").rsplit("/", 1)[-1])[0].lower()
        # cmd/fish/unbekannt: Bash ist nur die beste Naeherung. Einfache Befehle
        # ohne Ordnerwechsel funktionieren; Grammatik-Luecke im Sperren-Verzeichnis.
        return "powershell" if name in ("pwsh", "powershell") else "bash"

    def git_bash():
        git = shutil.which("git")
        if git:
            bash = os.path.normpath(os.path.join(os.path.dirname(git), "..", "bin", "bash.exe"))
            if os.path.isfile(bash):
                return bash
        return None

    selected = os.environ.get("SHELL")
    if selected:
        name = os.path.splitext(selected.replace("\\", "/").rsplit("/", 1)[-1])[0].lower()
        resolved = git_bash() if sys.platform == "win32" and name == "bash" else None
        if not resolved:
            resolved = selected if os.path.isfile(selected) else shutil.which(
                name if sys.platform == "win32" and name == "bash" else selected)
        if resolved:
            return kind(resolved)
    if sys.platform == "win32":
        fallback = shutil.which("pwsh") or shutil.which("powershell") or git_bash()
        if fallback:
            return kind(fallback)
    return "bash"


def _check_bash(args, cwd=None):
    if not isinstance(args, dict):
        return None
    command_cwd = cwd
    # V2 shell.workdir selects a directory independently of command. The shared
    # shell scanner intentionally ignores base, so judge the directory itself
    # through the existing edit-path core before scanning the command.
    if "workdir" in args:
        workdir = args["workdir"]
        if not isinstance(workdir, str) or not workdir.strip():
            return "shell.workdir: ungueltiger Pfad -> blockiert (fail-closed)."
        try:
            if _mainfolder is None:
                raise ValueError("Hauptordner-Kern nicht ladbar")
            if not os.path.isabs(workdir) and (not cwd or not os.path.isabs(cwd)):
                raise ValueError("relative workdir ohne absolutes Sitzungs-CWD")
            urteil = _mainfolder.pruefe_edit(workdir, cwd)
            if urteil.blockiert:
                return "shell.workdir: " + urteil.grund
            path = workdir if os.path.isabs(workdir) else os.path.join(cwd, workdir)
            resolved = os.path.realpath(path, strict=True)
            command_cwd = resolved
            if not os.path.isdir(resolved):
                raise ValueError("kein Arbeitsverzeichnis")
            urteil = _mainfolder.pruefe_edit(resolved, cwd)
            if urteil.blockiert:
                return "shell.workdir: " + urteil.grund
        except Exception:
            return "shell.workdir: nicht aufloesbar/pruefbar -> blockiert (fail-closed)."
    command = args.get("command")
    if not isinstance(command, str) or not command:
        return None
    # Hauptordner am Shell-Kanal: derselbe Pruef-Kern wie der Claude-Hook (pruefe_shell),
    # kein zweiter Scanner (SYS-SPERRABRISS-01 E4). fail-open (Mainfolder ist Zusatzgurt).
    if _mainfolder is not None:
        try:
            urteil = _mainfolder.pruefe_shell(command, cwd)
            if urteil.blockiert:
                return urteil.grund
        except Exception:
            pass
    # W-SKILLS-KERN-1: git-stash-Paritaet zum Claude-Kanal (checks/git_stash.py, stash_block.py).
    # uses_git_stash(command) ist eine reine Text-Pruefung ohne Datei-Ziel-Praedikat.
    if _uses_git_stash is not None:
        try:
            if _uses_git_stash(command):
                return ("Shell-Befehl wuerde eine Git-Stash-Operation ausfuehren (push/save/pop/"
                        "apply/drop/clear/branch/create/store/export/import o.ae.) -> blockiert. "
                        "Kein git stash in keiner Form (Hans-Direktive, checks/git_stash.py).")
        except Exception:
            pass  # fail-open pro Scanner: ein Crash blockt nicht die Session
    if _beendet_nach_namen is not None:
        try:
            grund = _beendet_nach_namen(command)
            if grund:
                return grund
        except Exception:
            pass  # fail-open wie Stash: nur positiv erkannte Treffer blockieren
    lower = command.lower()
    if "git" in lower and any(verb in lower for verb in (
        "reset", "clean", "checkout", "switch", "restore", "worktree",
    )):
        try:
            from checks.git_verwerfen import verwerfen_grund
            return verwerfen_grund(command, command_cwd, _shell_name())
        except Exception as exc:  # noqa: BLE001 - Exit 0 verwirft stderr im Plugin.
            return (f"Verwerfen-Pruefung fehlgeschlagen ({type(exc).__name__}) "
                    "- blockiert (fail-closed).")
    return None


def main():
    try:
        # Hook-JSON ist UTF-8; sys.stdin.read() nutzt unter Windows cp1252 und verfaelscht Nicht-ASCII (#2477). Bytes selbst dekodieren.
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        return 0  # fail-open: kein lesbares Payload -> nichts zu pruefen
    tool = str(payload.get("tool") or "").strip().lower()
    args = payload.get("args") or {}
    cwd = payload.get("cwd") or None

    if tool == "execute":
        return _emit_block("execute: Code Mode ohne belegte innere Schreib-/Shell-Hooks "
                           "-> blockiert (fail-closed); direkte Werkzeuge benutzen.")

    if tool == "read":
        reason = _check_read(args, cwd)
        return _emit_block(reason) if reason else 0

    if tool in _EDIT_TOOLS or tool in _WRITE_TOOLS:
        try:
            reason = _check_mainfolder_edit(args, cwd)
        except Exception:
            reason = None  # fail-open (Mainfolder ist Zusatzgurt)
        if reason:
            return _emit_block(reason)
        return 0

    if tool in _PATCH_TOOLS:
        try:
            sections, reason = _patch_sections(args)
        except Exception:
            return _emit_block("apply_patch-Struktur intern nicht zerlegbar -> blockiert "
                                "(fail-closed).")
        if reason:
            return _emit_block(reason)
        try:
            reason = _check_apply_patch_mainfolder(sections, cwd)
        except Exception:
            reason = None  # fail-open (Mainfolder ist Zusatzgurt)
        if reason:
            return _emit_block(reason)
        return 0

    if tool in _BASH_TOOLS:
        try:
            reason = _check_bash(args, cwd)
        except Exception:
            reason = None  # fail-open
        if reason:
            return _emit_block(reason)
        return 0

    return 0  # unbekanntes/irrelevantes Tool -> durchlassen


if __name__ == "__main__":
    sys.exit(main())
