#!/usr/bin/env python3
"""SYS-ENF-01 / SYS-SPERRABRISS-01 E4 - Hauptordner-Sperre (Claude Code PreToolUse).

Matcher: beide Gruppen (Edit|Write|MultiEdit und Bash|PowerShell) laufen seit E4N ueber dieses
Skript (SYS-SPERRABRISS-01 E4/E4N: ein Hook-Skript fuer Datei-Edit UND Shell). Reine Stdlib,
kein Fremd-SDK.

DUENNER DURCHREICHER SEIT E4 (2026-10-23): die Pruefung liegt vollstaendig im Kern
`checks/mainfolder.py` (`pruefe_edit`, `pruefe_shell`). Dieses Modul liest nur noch die
Hook-Nutzlast, bildet den Basis-Pfad und uebersetzt das Urteil in den Claude-Block-Kanal.

DIE PRUEFUNG (im Kern): ein aufgeloestes Ziel mit Verzeichnis-Segment EXAKT `01_Agent` oder
`Bau_System` (case-insensitiv) blockt (P0 "Hauptordner nie mit der Hand editieren"). Die fruehere
zweite Stufe (fremde Set-Arbeitskopie) ist mit W-ABBAU-11 entfallen.

FAILURE-MODE:
- fremdes Tool / leeres stdin / fehlendes file_path -> exit 0
  (hier liegt gar kein beurteilbares Schreib-Ziel vor; der Hook feuert vor JEDEM Edit).
- Ziel im Hauptordner oder Papier-Ordner aus KS_NUR_LESEN_ORDNER -> exit 2 (+ deny-JSON).
- Jeder andere Ort -> exit 0.
- #5640: unlesbare Eingabe oder eigener Ausfall in beiden Kanaelen -> Exit 3.
  Die Huelle sperrt dann Loeschbefehle und laesst alles andere laut durch.
- Im Durchlass-Pfad (nach dem Sperr-Urteil) kann ein Orts-Hinweis als `additionalContext` folgen
  (W-B #5428, `checks/orte_hinweis.py`); jeder Fehler dort laesst durch und aendert kein Urteil.

Basis-Pfad (Adapter-Aufgabe; der Kern bleibt kontext-frei): OBERSTES cwd der Nutzlast ->
CLAUDE_PROJECT_DIR -> getcwd. `tool_input.cwd` ist bewusst NICHT in der Kette: das Feld gehoert
zum modell-geschriebenen Teil der Nutzlast (Begruendung an der Fundstelle in `main()`).

Bekannte Grenzen (dokumentiert, keine stillen Limits):
- Segment-Regel: ein (nicht existenter) fremder Ordner gleichen Namens irgendwo anders wuerde
  mit-blocken - bewusst konservativ, es gibt keinen legitimen solchen Pfad.
- NotebookEdit ist NICHT im Matcher (im Bau-System nicht in Gebrauch) - dokumentierte Luecke.
- Der Shell-Kanal (Bash|PowerShell) laeuft seit E4N ueber dieses Skript und denselben Kern, aber
  mit eigener Nutzlast: `checks.mainfolder.pruefe_shell`.

Tests: tests/test_bau_system_sperre.py, tests/test_mainfolder.py.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# Der eine Pruef-Kern.
from checks.mainfolder import (  # noqa: E402,F401  (F401: Re-Export der Kern-Namen)
    HAUPTORDNER_GRUND, NUR_LESEN_GRUND, is_main_path, is_main_target, pruefe_edit, pruefe_shell,
)
__all__ = ["is_main_path", "is_main_target", "pruefe_edit", "pruefe_shell", "main"]


def _emit_block(reason, prefix="SYS-ENF-01 Hauptordner-Sperre"):
    """Strukturiertes deny (stdout) + exit-2-Kanal (stderr) - Claude-PreToolUse-Vertrag."""
    try:
        sys.stdout.write(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }
        }))
    except Exception:
        pass
    sys.stderr.write(prefix + ": " + reason + "\n")
    return 2


def _orte_hinweis(tool, tool_input, base, data):
    """Orts-Hinweis (W-B #5428): eigener try, auch gegen SystemExit; Ausgabe nur additionalContext."""
    try:
        from checks import orte_hinweis
        text = orte_hinweis.hinweis(tool, tool_input, base,
                                    session_id=data.get("session_id"),
                                    agent_id=data.get("agent_id"))
    except BaseException:
        return
    if not text:
        return
    try:
        sys.stdout.write(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "additionalContext": text,
            }
        }, ensure_ascii=True) + "\n")
        sys.stdout.flush()
    except BaseException:
        pass


def main():
    # #5640: unlesbare Eingabe ist Ausfall; leere/uninteressante Eingabe bleibt Exit 0.
    try:
        # Hook-JSON ist UTF-8; sys.stdin.read() nutzt unter Windows cp1252 und verfaelscht Nicht-ASCII (#2477). Bytes selbst dekodieren.
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        data = json.loads(raw) if raw.strip() else {}
    except Exception:
        return 3
    if not isinstance(data, dict):
        return 3
    tool = data.get("tool_name") or ""
    tool_input = data.get("tool_input")
    if not isinstance(tool_input, dict):
        return 0

    # base-Praezedenz (Adapter-Aufgabe; Kern bleibt kontext-frei): OBERSTES cwd der Nutzlast ->
    # CLAUDE_PROJECT_DIR -> getcwd. `tool_input.cwd` fehlt hier bewusst: es ist der
    # modell-geschriebene Teil der Nutzlast (Geprueften nicht nach eigenem Ausweis fragen).
    base = data.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
    if not isinstance(base, str) or not base.strip():
        base = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()

    # EIN Skript fuer BEIDE Werkzeug-Gruppen (SYS-SPERRABRISS-01 E4): Datei-Edit und Shell
    # laufen ueber denselben Kern. #5640: eigener Ausfall meldet in beiden Kanaelen Exit 3;
    # nur die Huelle entscheidet dann anhand der rohen Eingabe ueber Sperre oder Meldung.
    if tool in ("Bash", "PowerShell"):
        command = tool_input.get("command") or ""
        if not isinstance(command, str) or not command:
            return 0
        try:
            urteil = pruefe_shell(command, base)
        except Exception:
            return 3  # #5640: kein eigenes Ersatz-Urteil bei Pruef-Ausfall.
        if urteil.blockiert:
            return _emit_block(urteil.grund, "SYS-ENF-01 Hauptordner-Sperre (Shell)")
        _orte_hinweis(tool, tool_input, base, data)
        return 0

    if tool not in ("Edit", "Write", "MultiEdit"):
        return 0
    file_path = tool_input.get("file_path") or ""
    if not isinstance(file_path, str) or not file_path:
        return 0

    try:
        urteil = pruefe_edit(file_path, base)
    except Exception:
        return 3  # #5640: Edit-Ausfall ist keine positive Hauptordner-Erkennung.

    if not urteil.blockiert:
        _orte_hinweis(tool, tool_input, base, data)
        return 0
    # #5640 Runde 4: der geteilte Kern sperrt auch bei eigenem Fehler.
    # Positive Hauptordner- und Papier-Erkennung sind gesunde Sperren;
    # Fehlertext (mit moeglicher Nutzlast) nie an stdout/stderr weitergeben.
    if urteil.grund not in (HAUPTORDNER_GRUND, NUR_LESEN_GRUND):
        return 3
    return _emit_block(urteil.grund)


if __name__ == "__main__":
    sys.exit(main())
