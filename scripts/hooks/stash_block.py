#!/usr/bin/env python3
"""W-Disz-StashGuard-1 - Git-Stash-Waechter fuer den Shell-Kanal (Claude Code PreToolUse).

Matcher: Bash|PowerShell. Reine Stdlib, kein Fremd-SDK. 1:1-Adapter-Vorbild
(Claude-Hook: stdin/JSON rein, exit-2/stderr + deny-JSON raus) - die Erkennungs-Logik `uses_git_stash` + alle
Helfer liegen in checks/git_stash.py (Ein-Werkzeug-Prinzip, EIN Ort fuer Claude-Hook
UND den neutralen Kern ks_gate). Diese Datei ist nur der Claude-Adapter: stdin/JSON
rein, gesund exit-2/stderr + deny-JSON raus; eigener Ausfall Exit 3 an die Huelle.

Zweck (Vorfall 2026-07-19): `git stash` legt Aenderungen in EINEM Ref-Stapel
(`refs/stash`) ab, der von ALLEN Git-Worktrees dieses Repos GETEILT wird - nicht pro
Baustelle isoliert. Drei parallele Baustellen kollidierten am selben Tag, eine
(Set-B) verlor unwiederbringlich mehrere Stunden Bau-Arbeit. Eine reine Text-Warnung
hatte das im Mai bereits einmal nicht verhindert - dieser Hook blockiert technisch.

Block-Set: `git stash` (jede Schreib-Form: push/save/pop/apply/drop/clear/branch/
create/store/export/import, auch Subcommand-los = push-Alias), inkl. Wrapper
(sudo/env/...), verschachtelter Shells (bash -lc/pwsh -Command/...) und eval/
Invoke-Expression. Lese-/Hilfe-Zugriffe (`list`, `show`, `-h`/`--help`) bleiben
erlaubt (Diagnose muss moeglich bleiben). Tokenisierung + alle Grenzen/Luecken:
checks/git_stash.py (Modul-Docstring).

#5640: Import-/Laufzeitfehler und kaputtes JSON -> Exit 3; die Huelle sperrt
bei eigenem Ausfall git+stash (auch lesend), alles andere laeuft laut durch.
Leere Eingabe, fremdes Werkzeug und fehlende Felder bleiben Exit 0.
Gesund sperrt nur ein positiv erkannter Stash-SCHREIB-Aufruf (Exit 2).
Unbalancierte Quotes bleiben das unveraenderte Kern-Verhalten.
Tests: tests/test_stash_block.py, tests/test_waechter_ausfall.py.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# #5640: Import-Ausfall ist kein negatives Stash-Urteil. Kein Ersatz-Kern.
try:
    from checks.git_stash import uses_git_stash  # noqa: E402
    _IMPORT_AUSFALL = False
except Exception:  # Systemgrenze: Huelle entscheidet, ohne Import-Fehlertext.
    _IMPORT_AUSFALL = True


def main():
    if _IMPORT_AUSFALL:
        return 3
    try:
        # Hook-JSON ist UTF-8; sys.stdin.read() nutzt unter Windows cp1252 und verfaelscht Nicht-ASCII (#2477). Bytes selbst dekodieren.
        raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        data = json.loads(raw) if raw.strip() else {}
        if (data.get("tool_name") or "") not in ("Bash", "PowerShell"):
            return 0
        command = (data.get("tool_input") or {}).get("command") or ""
        if not command:
            return 0
        if uses_git_stash(command):
            reason = (
                "W-Disz-StashGuard-1: `git stash` erkannt -> BLOCKIERT.\n"
                "Der Stash-Stapel (refs/stash) ist repo-weit UEBER ALLE Git-Worktrees "
                "geteilt (nicht pro Baustelle isoliert) - am 2026-07-19 hat das drei "
                "parallele Baustellen kollidieren lassen und bei einer echte "
                "Bau-Arbeit unwiederbringlich vernichtet.\n"
                "Alternativen: `git diff` (Aenderungen ansehen) / "
                "`git show HEAD:<pfad>` (alte Version ansehen) / Commit oder Branch "
                "(dauerhaft sichern) / manuelles Kopieren der Datei.\n"
                "Lesend bleibt erlaubt: `git stash list`, `git stash show`.\n"
            )
            sys.stderr.write(reason)
            # #5640: Exit 2 allein kann auch von Python vor Skriptstart kommen.
            # Nur die echte Sperre liefert zusaetzlich ein strukturiertes Urteil.
            sys.stdout.write(json.dumps({
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": reason,
                }
            }, ensure_ascii=True) + "\n")
            return 2
        return 0
    except Exception:
        return 3  # #5640: kaputte Eingabe/Laufzeitfehler an die Ausfall-Huelle.


if __name__ == "__main__":
    sys.exit(main())
