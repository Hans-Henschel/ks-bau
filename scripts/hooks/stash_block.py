#!/usr/bin/env python3
"""W-Disz-StashGuard-1 - Git-Stash-Waechter fuer den Shell-Kanal (Claude Code PreToolUse).

Matcher: Bash|PowerShell. Reine Stdlib, kein Fremd-SDK. 1:1-Adapter-Vorbild
(Claude-Hook: stdin/JSON rein, exit-2/stderr raus) - die Erkennungs-Logik `uses_git_stash` + alle
Helfer liegen in checks/git_stash.py (Ein-Werkzeug-Prinzip, EIN Ort fuer Claude-Hook
UND den neutralen Kern ks_gate). Diese Datei ist nur der Claude-Adapter: stdin/JSON
rein, fail-open + exit-2/stderr raus.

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

FAIL-OPEN - bewusstes Gegenstueck zum
fail-closed scripts/secret_scan.py: dieser Hook laeuft vor JEDEM Bash-/PowerShell-
Aufruf in jeder Sitzung. Ein eigener Fehler darf NIE blockieren -> jede
Exception / kaputtes JSON / fehlendes Feld / unbalancierte Quotes -> exit 0
(durchlassen). NUR ein positiv erkannter Stash-SCHREIB-Aufruf -> exit 2 (block).
Begruendung: Verfuegbarkeit > Haerte; ein Hook-Bug darf die Arbeit aller Sets nicht
lahmlegen. Test: tests/test_stash_block.py.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# Erkennungs-Kern aus dem geteilten checks/-Paket (single-source, Ein-Werkzeug). Wie
# beim Secret-Hook: fail-OPEN-Doktrin (Verfuegbarkeit > Haerte) - schlaegt der Import
# fehl, degradiert der Hook zu "durchlassen", aber NICHT still (P0 keine stillen
# Limits): eine einmalige Warnung beim Laden macht den ausgefallenen Schutz sichtbar.
try:
    from checks.git_stash import uses_git_stash  # noqa: E402
except Exception as _import_err:  # pragma: no cover - Kern-Ladefehler ist der Ausnahmefall
    sys.stderr.write(
        "W-Disz-StashGuard-1 WARN: Erkennungs-Kern checks/git_stash nicht ladbar (%s) "
        "-> fail-open (Stash-Riegel AUS bis behoben).\n" % _import_err
    )

    def uses_git_stash(command, _depth=0):  # noqa: E402  Fallback = fail-open
        return False


def main():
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
            sys.stderr.write(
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
            return 2
        return 0
    except Exception:
        return 0  # FAIL-OPEN: niemals wegen eigenem Fehler blockieren


if __name__ == "__main__":
    sys.exit(main())
