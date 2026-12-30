#!/usr/bin/env python3
"""Stash-/Verwerfen-/Namens-Beendigungs-Waechter (Claude Code PreToolUse).

Matcher: Bash|PowerShell. Reine Stdlib, kein Fremd-SDK. 1:1-Adapter-Vorbild
(Claude-Hook: stdin/JSON rein, exit-2/stderr + deny-JSON raus) - die Stash-Erkennungs-Logik `uses_git_stash` + ihre
Helfer liegen in checks/git_stash.py (Ein-Werkzeug-Prinzip, EIN Ort fuer Claude-Hook
UND den neutralen Kern ks_gate). Diese Datei ist nur der Claude-Adapter: stdin/JSON
rein, gesund exit-2/stderr + deny-JSON raus; eigener Stash-Ausfall Exit 3 an die Huelle.
Zustands-Pruefung: checks/git_verwerfen.verwerfen_grund haelt die sieben D1-Befehle
nur bei tatsaechlichem Verlust an, geladen erst bei git+Verb im Befehlstext.
Weitere Pruefung: checks/prozess_ende.beendet_nach_namen sperrt direkte Namens-Beendigung.
Ihr Lade-/Lauffehler laesst laut mit Hinweis-JSON und Exit 0 durch, nie Exit 3:
sonst wuerde die Huelle auch lesendes `git stash list` faelschlich sperren.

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

#5640: Stash-Import-/Stash-Laufzeitfehler und kaputtes JSON -> Exit 3; die Huelle sperrt
bei eigenem Ausfall git+stash (auch lesend), alles andere laeuft laut durch.
Leere Eingabe, fremdes Werkzeug und fehlende Felder bleiben Exit 0.
Gesund sperrt ein positiv erkannter Stash-SCHREIB-Aufruf, der Verlust ungesicherter
Arbeit oder eine direkte Namens-Beendigung (Exit 2). Verwerfen-/Prozess-Ende-Ausfall
laufen laut durch; auch bei zwei Ausfaellen entsteht genau ein Hinweis-JSON.
Unbalancierte Quotes bleiben das unveraenderte Kern-Verhalten.
Tests: tests/test_stash_block.py, tests/test_waechter_ausfall.py,
tests/test_prozess_ende_sperre.py.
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

try:
    from checks.prozess_ende import beendet_nach_namen as _beendet_nach_namen
except Exception:
    _beendet_nach_namen = None  # getrennt: Stash bleibt auch bei diesem Ausfall gesund


def _sperren(reason):
    sys.stderr.write(reason)
    # Exit 2 allein kann auch vor Skriptstart kommen; nur mit Urteil ist es eine Sperre.
    sys.stdout.write(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny",
        "permissionDecisionReason": reason}}, ensure_ascii=True) + "\n")
    return 2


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
            return _sperren(reason)
        hinweise = []
        try:
            if _beendet_nach_namen is None:
                raise ImportError("Prozess-Ende-Kern nicht ladbar")
            reason = _beendet_nach_namen(command)
        except Exception:  # Zusatzgurt: eigener Ausfall darf nie den Stash-Notfilter ausloesen.
            hinweise.append(
                "Prozess-Ende-Pruefung ausgefallen: Beenden nach Programmnamen blieb "
                "ungeprueft, Aktion laeuft durch. Waechter reparieren."
            )
            reason = None
        if reason:
            return _sperren(reason)
        lower = command.lower()
        if "git" in lower and any(verb in lower for verb in (
            "reset", "clean", "checkout", "switch", "restore", "worktree",
        )):
            try:
                from checks.git_verwerfen import verwerfen_grund
                reason = verwerfen_grund(
                    command, data.get("cwd"),
                    "powershell" if data["tool_name"] == "PowerShell" else "bash",
                )
                if reason:
                    if hinweise:
                        reason += "\n" + "\n".join(hinweise)
                    return _sperren(reason)
            except Exception:  # noqa: BLE001 - Systemgrenze: jeder Zusatzkern-Ausfall muss laut durchlaufen.
                hinweise.append(
                    "Verwerfen-Pruefung ausgefallen: Verlust ungesicherter Arbeit blieb "
                    "ungeprueft, Aktion laeuft durch. Waechter reparieren."
                )
        if hinweise:
            text = "\n".join(hinweise)
            sys.stdout.write(json.dumps({"systemMessage": text, "hookSpecificOutput": {
                "hookEventName": "PreToolUse", "additionalContext": text}}, ensure_ascii=True) + "\n")
        return 0
    except Exception:
        return 3  # #5640: kaputte Eingabe/Laufzeitfehler an die Ausfall-Huelle.


if __name__ == "__main__":
    sys.exit(main())
