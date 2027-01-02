# ADR E4 — Wegwerf-Ordner unter `<Arbeitsordner-Dach>/<nr>`

**Status:** Accepted (2026-10-19)
**Quelle:** Router-Vorschlag
**Löst ab:** keine Vorgänger-Frage

## Kontext

Eine Ticket-Sitzung braucht einen eigenen Arbeitsordner ohne Set-Kennung. Liegt der Ordner im Hauptordner, blockt der Hauptordner-Riegel Schreibziele. `.claude/worktrees/` liegt unter `<Hauptordner>` und trifft damit `is_main_target` (`scripts/hooks/checks/mainfolder.py:72`, am 19.10. `:77`).

## Entscheidung

Wegwerf-Ordner unter **`<Arbeitsordner-Dach>/<nr>`** — nicht unter `<Hauptordner>/.claude/worktrees/`, dort blockt der Hauptordner-Riegel (`scripts/hooks/checks/mainfolder.py:72` `is_main_target`, Funktionsname gegen Datei geprüft 2026-10-19).

## Konsequenzen

- Positiv: der Ordner liegt neben dem Hauptordner, der Riegel greift nicht.
- Positiv: `worktree remove` + `branch -d` + `prune` ist im Prototyp belegt; nichts geht verloren.
- Offen: ob Projekt-Hooks (`core.hooksPath`, `.claude/settings.json`) im Wegwerf-Ordner fälschlich blocken, misst W3.

## Belege

`KONZEPT_SYS-SCHLANK-01.md:117` (Ticket-Sitzung), `:132` (Entscheid), `:146` (worktree add), `:155` (Wechselwirkungen), `:196` (Worktree-Abbau belegt); `scripts/hooks/checks/mainfolder.py:72`.
