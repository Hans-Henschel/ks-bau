---
name: Compact-Disziplin — Compact an Safe-Points
description: "Der Router empfiehlt /compact an Safe-Points (bewährt: direkt nach jeder Welle, Auditor 🟢), Hans führt es aus; vorher Unpersistiertes sichern; keine Minuten-Frist; Melde-/Halte-Schwelle und Hans' Entscheid bei 65 % regelt der Kern."
type: feedback
lagen:
  - Bei Kontext-Füllstand und Compact
bindung: P2
maschinell geprüft: ""
---

## Rule

Der Router empfiehlt `/compact` an Safe-Points, Hans führt es aus (Kern `AGENTS.md:125`: „Hans wählt `/compact` oder neuen Chat“) — der bewährte Punkt ist direkt nach jeder Welle (Auditor 🟢 abgeschlossen). Kein starres Minuten-Fenster; die Halte-Schwelle des Kontexts regelt der Kern-Block „Kontext-Füllstand".

## Why

Ein Compact schrumpft den Hauptchat-Kontext. Direkt nach einer abgeschlossenen Welle ist der Verlauf geparkt (Sub-Berichte sind persistiert, der Verlauf liegt in Git und im PR-Text, der Stand am Issue) — nichts Offenes geht verloren.

## How to apply

1. Der Router empfiehlt `/compact` nur an Safe-Points (siehe Sektion B); vor der Empfehlung kurz prüfen, dass Wichtiges persistiert ist (Sub-Berichte, Ticket-Stand am Issue).
2. Strategischer Best-Time-Punkt: nach jeder Welle (Auditor 🟢 abgeschlossen) — reduziert den Hauptchat-Kontext stark.
3. Custom Compact Instructions stehen in `regeln/bei-kontext-fuellstand-und-compact/regel_compact_instructions_2026-11-15_ticket-1978.md` (Überschrift „Compact instructions") und steuern, was beim Auto-Compact erhalten bleibt.

---

## Sektion B — Vor /compact an Safe-Points sichern (ohne Rückfrage an Hans)

Ist ein Safe-Point erreicht (siehe `feedback_compact_safe_points_2026-09-09_claude-ext.md`) und ist der Hauptchat-Verlauf seit dem letzten Compact substantiell gewachsen, nennt der Router an Safe-Points die Empfehlung `/compact` im Bericht; er fragt nicht und wartet nicht. Die Hinweise unten gelten als Arbeitsanweisung; eine Rückfrage an Hans entfällt.

**How to apply:**

- **Trigger-Punkte:** nach Audit-🟢, nach Welle-Abschluss, nach Mehr-Schritt-Putz-Aktion (Plan-Doc- und Memory-Pflege), vor Brief-Build für nächste Welle, vor neuer Recherche-Welle. Zusätzlich die Kontext-Halte-Schwelle (Kern-Block „Kontext-Füllstand"): dort hält das Set bei `h7` = `an` an und legt vor; Hans entscheidet `/compact` oder neuen Chat (bei `semi`/`aus`: `regel_ticket_start_auftrag_mini`, „Halt 7 über Clear“).
- **Vor Compact:** kurz prüfen ob etwas im Hauptchat steht, das nicht im Code, am Issue oder in `_runtime/<Ticket-Nr>/` persistiert ist und nach Compact verloren wäre. Falls ja: schnell speichern (Sub-Bericht-Inhalt, neue Befunde, Codex-Output) bevor Hans /compact macht.

**Herkunft (ungeprüfte Praxis, 2026-05-22):**
Sektion B (aus W-Disz-4a Konsolidat 2026-05-22) — Vor /compact an Safe-Points sichern (ohne Rückfrage an Hans)
Vorher-Wortlaut der überholten Wege (W6-E2 2026-11-30; der Fahrplan liegt seit #1289 im Archiv, den Verlauf tragen Git und PR-Text, den Status das Issue): „(Sub-Berichte, PROT, Fahrplan sind persistiert)“ · „nach Mehr-Schritt-Putz-Aktion (Fahrplan/PROT/Memory)“
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:125` (bei `h7` `semi`/`aus` startet die Sitzung die Kind-Sitzung selbst neu, Rückfall auf `an`: `regel_ticket_start_auftrag_mini`, „Halt 7 über Clear“), alter Wortlaut der description: „kein automatisches /clear“.
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Ausnahme (c)): „temp_reports“ (das Verzeichnis gibt es im Repo nicht, `git ls-files | grep -c "^temp_reports"` = 0), ersetzt durch `_runtime/<Ticket-Nr>/`.
Abgelöst am 2026-12-02 (W8), Grund: Kern `AGENTS.md:125` („Hans wählt `/compact` oder neuen Chat“) und Sektion B dieser Datei (der Router nennt die Empfehlung, „er fragt nicht und wartet nicht“); die Zeilen nannten keinen Täter und ließen `/compact` als Handlung des Sets lesen (der Slash-Befehl ist nicht vom Set auslösbar); alter Wortlaut: „`/compact` an Safe-Points ausführen — der bewährte Punkt ist direkt nach jeder Welle (Auditor 🟢 abgeschlossen).“ · Beschreibung: „/compact an Safe-Points (bewährt: direkt nach jeder Welle, Auditor 🟢); vorher Unpersistiertes sichern; keine Minuten-Frist; Melde-/Halte-Schwelle und Hans' Entscheid bei 65 % regelt der Kern.“ · Schritt 1: „`/compact` nur an Safe-Points (siehe Sektion B); vor dem Aufruf kurz prüfen, dass Wichtiges persistiert ist (Sub-Berichte, Ticket-Stand am Issue).“
