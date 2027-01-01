#!/usr/bin/env python3
"""SYS-NEUTRAL-01 W-NEU-5 - OpenCode Pre-Tool-Gate-Adapter (duenne Uebersetzungsschicht).

Ruft AUSSCHLIESSLICH bestehende Pruef-Kerne auf - KEINE eigene Erkennungslogik hier:
  - checks.git_verwerfen.verwerfen_grund                     -> Verlust ungesicherter Arbeit
    (lazy bei git+Verb; eigener Ausfall sperrt Verwerfen per Wortfilter)
  - checks.mainfolder.pruefe_edit / pruefe_shell               -> Hauptordner-Schreib-Sperre
    (beide Stufen: Hauptordner-Riegel + fremde Set-Arbeitskopie; SYS-SPERRABRISS-01 E4 - die
    Pruefung liegt im Kern, dieser Adapter liefert nur Nutzlast und Failure-Policy)
  - checks.git_stash                                           -> Stash-Riegel am Shell-Kanal
  - checks.prozess_ende                                        -> direkte Namens-Beendigung
    (eigener Lade-/Prueffehler wird der Sitzung gemeldet)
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

Abnahme 2027-01-01, OpenCode 2.6.7/OpenAI: patch und apply_patch liefern args.patchText;
beide nutzen denselben V4A-Parser wie Codex (_v4a_patch.py), kein filePath-Feld.

ECHTE OPENCODE-TOOL-NAMEN (verifiziert 2026-07-19 gegen `opencode.ai/docs/plugins/` Beispiele +
`node_modules/opencode-ai@1.18.3`-Paket-Strings auf dieser Maschine - `read`/`bash` sind in der
offiziellen Doku als Beispiel-Tool-Namen belegt; `edit`/`write`/`apply_patch` sind die opencode-Tool-
IDs des Kern-Toolsets, klein geschrieben, wie ALLE dokumentierten Tool-Namen (`read`, `bash`)
lowercase sind - Konvention konsistent uebernommen, NICHT geraten aus Claude-Konvention (dort
PascalCase `Edit`/`Write`/`Bash`). Falls ein zukuenftiges opencode-Release andere Namen nutzt,
ist dieser Adapter FAIL-OPEN bei unbekanntem `tool`-Wert (Zeile im Skript: unbekannt -> exit 0),
schweigt also lieber, statt falsch zu blocken.

FAILURE-POLICY (nur bei eigenem Ausfall, W13-C3a):
  - Schluessel-Lesen bleibt gesperrt, wenn Ziel oder Policy unpruefbar sind.
  - Hauptordner: Shell sperrt Loeschwoerter; Patch sperrt Delete-File-Marken;
    edit/write melden. Parser-Ausfall prueft Loeschen im Rohtext.
  - Unpruefbare workdir: Loeschen/Verwerfen; Stash-Ausfall: Stash;
    Namens-Ende-Ausfall: nur melden; Verwerfen-Ausfall: Verwerfen sperren.
  - Unlesbare Eingabe/unerwarteter Shell-Fehler: alle Wortfilter-Arten sperren.
  - Sonst Exit 0 mit EINEM JSON {decision: allow, meldung: Text}; gesunde
    Pruefungen laufen weiter und positive Treffer sperren weiterhin immer.
  - Filter selbst unladbar/defekt: Shell/Patch/unlesbare Eingabe sperren beim
    Ausfall, edit/write melden. JS-/Python-Transportausfall bleibt fail-closed.

EXIT-KONVENTION: 0 = ALLOW, 2 = DENY (Grund auf stderr). Der V2-JS-Adapter
(.opencode/plugins/ks_gate_hook/index.js) wirft bei Exit != 0 ein Error(reason).
Der Block im ctx.tool.hook("execute.before") ist am Produktionsplugin live belegt
(tests/live_oc_gate_v2.py; MEMO_SYS-OPENCODE2-01_Messung-E2-Plugins-2.4.4.md, Runde 4).
Die Abnahme vom 2027-01-01 mit OpenCode 2.6.7/OpenAI belegt patch/apply_patch
mit args.patchText im echten Toolset; fuer beide gilt die Failure-Policy oben.
"""
import json
import os
import re
import shutil
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

try:
    from checks import mainfolder as _mainfolder
except Exception:  # noqa: BLE001 - import is a guard failure boundary.
    _mainfolder = None

try:
    from checks.git_stash import uses_git_stash as _uses_git_stash
except Exception:  # noqa: BLE001 - import is a guard failure boundary.
    _uses_git_stash = None  # Ausfall-Entscheidung erst beim betroffenen Aufruf

try:
    from checks.prozess_ende import beendet_nach_namen as _beendet_nach_namen
except Exception:  # noqa: BLE001 - import is a guard failure boundary.
    _beendet_nach_namen = None  # Ausfall-Entscheidung erst beim betroffenen Aufruf

# Geteilter V4A-Patch-Parser (scripts/hooks/_v4a_patch.py) - OpenCodes apply_patch-Tool sendet
# denselben V4A-Text wie Codex' apply_patch (WebFetch-verifiziert gegen packages/core/src/patch.ts
# im echten OpenCode-Quellcode). EIN Parser statt zweier fast identischer Kopien.
try:
    from _v4a_patch import split_move_targets as _split_move_targets
    from _v4a_patch import split_patch_sections as _split_patch_sections
except Exception:  # noqa: BLE001 - import is a guard failure boundary.
    _split_patch_sections = None
    _split_move_targets = None

try:
    from checks.ausfall_filter import gefaehrlich as _gefaehrlich
    from checks.ausfall_filter import json_rohtext as _json_rohtext
except Exception:  # noqa: BLE001 - import is a guard failure boundary.
    _gefaehrlich = None
    _json_rohtext = None

_ARTEN = ("loeschen", "stash", "verwerfen")


class _Bedienfehler(ValueError):
    """Invalid external tool argument, not an unavailable guard."""


class _Ausfaelle:
    """One failure decision at the external guard boundary; never expose payloads."""

    def __init__(self, kanal):
        self.kanal = kanal
        self.meldungen = []

    def fehler(self, name, text, arten, exc=None, read=False, angabe=None):
        typ = f" ({type(exc).__name__})" if exc is not None else ""
        if isinstance(exc, _Bedienfehler):
            angabe = str(exc)  # Only adapter-authored field names, never payloads.
        try:
            if _gefaehrlich is None:
                raise ImportError("Ausfall-Filter")
            art = _gefaehrlich(text, arten) if arten else None
        except Exception:  # noqa: BLE001 - the failure filter is itself a failure boundary.
            name += "/Ausfall-Filter"
            art = "Ausfall-Filter" if self.kanal != "edit" else None
            angabe = None  # A genuinely broken filter still requires guard repair.
        if angabe is not None:
            if read or art:
                return (f"{name}: Angabe {angabe} fehlt oder ist ungueltig: ungeprueft, "
                        "blockiert (fail-closed). Angabe korrigieren.")
            meldung = (f"{name}: Angabe {angabe} fehlt oder ist ungueltig: Aufruf lief ungeprueft. "
                       "Angabe korrigieren und dem Nutzer in einem Satz sagen.")
        else:
            if read or art:
                return (f"{name} fehlgeschlagen{typ}: ungeprueft, "
                        "blockiert (fail-closed). Waechter reparieren.")
            meldung = (f"{name} ausgefallen{typ}: Aufruf lief ungeprueft. "
                       "Waechter reparieren und dem Nutzer in einem Satz sagen.")
        if meldung not in self.meldungen:
            self.meldungen.append(meldung)
        return None

    def pruefe(self, name, text, arten, funktion):
        try:
            return funktion()
        except Exception as exc:  # noqa: BLE001 - invoked guard is a failure boundary.
            return self.fehler(name, text, arten, exc)

    def blockieren(self, reason):
        return _emit_block(" ".join([reason, *self.meldungen]))

    def erlauben(self):
        if self.meldungen:
            sys.stdout.write(json.dumps({"decision": "allow", "meldung":
                                         "KS-Waechter (OpenCode): " + " ".join(self.meldungen)}))
        return 0


_EDIT_TOOLS = {"edit"}     # opencode 'edit' = In-Place-Aenderung (old/newString), Vertrag wie "Edit"
_WRITE_TOOLS = {"write"}   # opencode 'write' = Voll-Inhalt-Schreiben, Vertrag wie "Write"
_PATCH_TOOLS = {"apply_patch", "patch"}  # V4A-Multi-Datei-Patch (args.patchText)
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
    except Exception:  # noqa: BLE001 - unreadable secret policy must deny.
        return "read: Schluessel-Policy nicht pruefbar -> blockiert (fail-closed)."
    return None


def _emit_block(reason):
    try:
        sys.stdout.write(json.dumps({"decision": "block", "reason": reason}))
    except (OSError, UnicodeError):
        # stderr below remains the visible denial when stdout cannot be written.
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


def _mainfolder_edit_grund(path, cwd):
    """Distinguish a real hit from the core's own fail-closed error verdict."""
    if _mainfolder is None:
        raise ImportError("Hauptordner-Kern")
    urteil = _mainfolder.pruefe_edit(path, cwd)
    if not urteil.blockiert:
        return None
    if not urteil.grund:
        return "Hauptordner-Kern sperrt ohne Grund-Angabe -> blockiert."
    if urteil.grund.startswith("Hauptordner-Pruefung fuer "):
        # Never carry the core's path/exception text into an adapter notice.
        raise RuntimeError("Hauptordner-Kern ausgefallen")
    # Unbekannte Gruende sperren: neue Kern-Sperren duerfen nie als Ausfall durchlaufen.
    return urteil.grund


def _check_mainfolder_edit(args, cwd):
    """Datei-Edit-Tool gegen den Hauptordner-Kern; Ausfall entscheidet der Aufrufer."""
    if _mainfolder is None:
        raise ImportError("Hauptordner-Kern")
    file_path = _file_path_of(args)
    if not file_path:
        return None
    return _mainfolder_edit_grund(file_path, cwd)


def _patch_sections(args):
    """Gemeinsamer V4A-Parser; unpruefbare Struktur geht zur Ausfall-Entscheidung."""
    if _split_patch_sections is None or _split_move_targets is None:
        raise ImportError("V4A-Patch-Parser")
    patch_text = args.get("patchText")
    if not isinstance(patch_text, str) or not patch_text.strip():
        raise _Bedienfehler("patchText")
    sections = _split_patch_sections(patch_text) + [("move", ziel, "") for _, ziel in _split_move_targets(patch_text)]
    if not sections:
        raise _Bedienfehler("patchText")
    return sections


def _check_apply_patch_mainfolder(sections, cwd, ausfaelle):
    if _mainfolder is None:
        raise ImportError("Hauptordner-Kern")
    treffer = None
    ausfall = None
    for _kind, path, _body in sections:
        try:
            grund = _mainfolder_edit_grund(path, cwd)
        except Exception as exc:  # noqa: BLE001 - core failure must not hide another section's hit.
            ausfall = exc
        else:
            if grund and treffer is None:
                treffer = f"{grund} ({path})"
    if treffer:
        if ausfall is not None:
            # The healthy hit already denies; retain the separate failure notice.
            ausfallgrund = ausfaelle.fehler("Hauptordner", "", (), ausfall)
            if ausfallgrund:
                return f"{treffer} {ausfallgrund}"
        return treffer
    if ausfall is not None:
        raise ausfall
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


def _check_stash(command):
    if _uses_git_stash is None:
        raise ImportError("Stash-Kern")
    if _uses_git_stash(command):
        return ("Shell-Befehl wuerde eine Git-Stash-Operation ausfuehren (push/save/pop/"
                "apply/drop/clear/branch/create/store/export/import o.ae.) -> blockiert. "
                "Kein git stash in keiner Form (Hans-Direktive, checks/git_stash.py).")
    return None


def _check_name(command):
    if _beendet_nach_namen is None:
        raise ImportError("Namens-Ende-Kern")
    return _beendet_nach_namen(command)


def _check_shell_mainfolder(command, cwd):
    if _mainfolder is None:
        raise ImportError("Hauptordner-Kern")
    urteil = _mainfolder.pruefe_shell(command, cwd)
    return urteil.grund if urteil.blockiert else None


def _check_verwerfen(command, cwd):
    from checks.git_verwerfen import verwerfen_grund
    return verwerfen_grund(command, cwd, _shell_name())


def _check_bash(args, cwd, ausfaelle):
    command = args["command"]
    command_cwd = cwd
    # V2 workdir is independent of command. Even after an uncheckable directory,
    # every remaining healthy scanner still judges the command.
    def workdir_pruefen():
        nonlocal command_cwd
        workdir = args["workdir"]
        if not isinstance(workdir, str) or not workdir.strip():
            raise _Bedienfehler("shell.workdir")
        if _mainfolder is None:
            raise ImportError("Hauptordner-Kern")
        grund = _mainfolder_edit_grund(workdir, cwd)
        if grund:
            return "shell.workdir: " + grund
        if not os.path.isabs(workdir) and (not cwd or not os.path.isabs(cwd)):
            raise _Bedienfehler("shell.workdir (relativ ohne Sitzungs-Ordner)")
        path = workdir if os.path.isabs(workdir) else os.path.join(cwd, workdir)
        try:
            resolved = os.path.realpath(path, strict=True)
        except (FileNotFoundError, NotADirectoryError) as exc:
            raise _Bedienfehler("shell.workdir") from exc
        if not os.path.isdir(resolved):
            raise _Bedienfehler("shell.workdir")
        grund = _mainfolder_edit_grund(resolved, cwd)
        if grund:
            return "shell.workdir: " + grund
        command_cwd = resolved
        return None

    if "workdir" in args:
        reason = ausfaelle.pruefe("shell.workdir", command, ("loeschen", "verwerfen"), workdir_pruefen)
        if reason:
            return reason
    reason = ausfaelle.pruefe("Hauptordner", command, ("loeschen",),
                             lambda: _check_shell_mainfolder(command, cwd))
    if reason:
        return reason
    reason = ausfaelle.pruefe("Stash", command, ("stash",), lambda: _check_stash(command))
    if reason:
        return reason
    reason = ausfaelle.pruefe("Namens-Ende", command, (), lambda: _check_name(command))
    if reason:
        return reason
    # Keep the existing lazy prefilter: no new check outside failure handling.
    lower = command.lower()
    if "git" in lower and any(verb in lower for verb in (
        "reset", "clean", "checkout", "switch", "restore", "worktree",
    )):
        return ausfaelle.pruefe("Verwerfen-Pruefung", command, ("verwerfen",),
                               lambda: _check_verwerfen(command, command_cwd))
    return None


def _eingabe_ausfall(raw, exc=None, tool=None, angabe=None):
    ausfaelle = _Ausfaelle("eingabe")
    try:
        raw = _json_rohtext(raw)
    except Exception:  # noqa: BLE001 - unavailable failure filter remains fail-closed.
        return _emit_block("Eingabe/Ausfall-Filter fehlgeschlagen: ungeprueft, "
                           "blockiert (fail-closed). Waechter reparieren.")
    # Only malformed JSON needs a guess, including a truncated read name.
    read = tool == "read" if tool is not None else bool(
        re.search(r'(?<![\w-])read(?![\w-])', raw, re.IGNORECASE)
        or re.search(r'"tool"\s*:\s*"(?:r|re|rea|read)?\s*$', raw, re.IGNORECASE))
    reason = ausfaelle.fehler("Eingabe", raw, _ARTEN, exc, read=read, angabe=angabe)
    return _emit_block(reason) if reason else ausfaelle.erlauben()


def main():
    raw = ""
    try:
        # Hook-JSON ist UTF-8; Windows' cp1252 darf die Nutzlast nicht verfaelschen.
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise TypeError("kein JSON-Objekt")
    except Exception as exc:  # noqa: BLE001 - external stdin failure, no payload in notice.
        return _eingabe_ausfall(raw, exc)
    tool = str(payload.get("tool") or "").strip().lower()
    args = payload.get("args")
    cwd = payload.get("cwd") or None

    if tool == "execute":
        return _emit_block("execute: Code Mode ohne belegte innere Schreib-/Shell-Hooks "
                           "-> blockiert (fail-closed); direkte Werkzeuge benutzen.")
    if tool == "read":
        reason = _check_read(args, cwd)
        return _emit_block(reason) if reason else 0

    known = _EDIT_TOOLS | _WRITE_TOOLS | _PATCH_TOOLS | _BASH_TOOLS
    if tool not in known:
        return 0  # unbekanntes/irrelevantes Tool mit lesbarer Eingabe -> durchlassen
    if not isinstance(args, dict):
        return _eingabe_ausfall(raw, tool=tool)
    if tool in _EDIT_TOOLS | _WRITE_TOOLS and not _file_path_of(args):
        return _eingabe_ausfall(raw, tool=tool, angabe="Dateiziel")
    if tool in _BASH_TOOLS and (not isinstance(args.get("command"), str) or not args["command"].strip()):
        return _eingabe_ausfall(raw, tool=tool, angabe="command")

    kanal = "edit" if tool in _EDIT_TOOLS | _WRITE_TOOLS else "patch" if tool in _PATCH_TOOLS else "shell"
    ausfaelle = _Ausfaelle(kanal)
    if kanal == "edit":
        reason = ausfaelle.pruefe("Hauptordner", "", (), lambda: _check_mainfolder_edit(args, cwd))
    elif kanal == "patch":
        sections = None
        try:
            sections = _patch_sections(args)
            reason = None
        except Exception as exc:  # noqa: BLE001 - external patch parser failure boundary.
            try:
                text = _json_rohtext(raw)
            except Exception:  # noqa: BLE001 - failure filter itself is unavailable.
                return _emit_block("V4A-Patch-Parser/Ausfall-Filter fehlgeschlagen: ungeprueft, "
                                   "blockiert (fail-closed). Waechter reparieren.")
            reason = ausfaelle.fehler("V4A-Patch-Parser", text, ("loeschen",), exc)
        if reason:
            return ausfaelle.blockieren(reason)
        # Parsed section kinds win over marker-like text in file content.
        patch = args.get("patchText")
        if sections:
            loescht = any(kind == "Delete File" for kind, _path, _body in sections)
        else:
            loescht = isinstance(patch, str) and bool(re.search(r"\*\*\*\s*Delete File:", patch, re.IGNORECASE))
        loeschmarke = "*** Delete File:" if loescht else ""
        if sections is not None:
            reason = ausfaelle.pruefe("Hauptordner", loeschmarke, ("loeschen",),
                                     lambda: _check_apply_patch_mainfolder(sections, cwd, ausfaelle))
        elif _mainfolder is None:
            reason = ausfaelle.fehler("Hauptordner", loeschmarke, ("loeschen",))
    else:
        reason = ausfaelle.pruefe("Shell", args["command"], _ARTEN,
                                 lambda: _check_bash(args, cwd, ausfaelle))
    return ausfaelle.blockieren(reason) if reason else ausfaelle.erlauben()


if __name__ == "__main__":
    sys.exit(main())
