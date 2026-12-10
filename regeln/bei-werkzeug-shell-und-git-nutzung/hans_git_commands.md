---
name: Hans braucht Git-Befehle explizit
description: Hans ist kein Programmierer und wird sich Git-Befehle anfangs nicht merken. Immer wenn Hans eine Speicher-, Lade-, Prüf- oder Reset-Aktion selbst ausführen muss, den konkreten Befehl zum Copy-Pasten mitliefern.
type: feedback
originSessionId: 3e9a2e3a-0c59-4c93-8c16-760a6d1a6c2d
lagen:
  - Bei Werkzeug-, Shell- und Git-Nutzung
bindung: P2
maschinell geprüft: ""
---
Hans ist Bauherr, kein Programmierer. Bei jedem Git-relevanten Schritt, den Hans selbst ausführen muss (Snapshot, Reset, Diff, Log, Checkout), den **konkreten Befehl** zum Copy-Pasten explizit hinschreiben. Schritte, die das Set selbst ausführt (Landen, Commit, stille Routine, `AGENTS.md:34`), nennt es nicht als Aufgabe an Hans. Nicht annehmen, dass er sich die Syntax aus früheren Sessions merkt.

**Why:** Hans ist kein Programmierer und hat sich die Syntax der Befehle nicht gemerkt; ohne den konkreten Befehl kann er die Aktion nicht ausführen.

**How to apply:**
- Für den Code-Weg gilt: Ticket-Zweig + Ticket-Skripte (Start: `python scripts/orca_ticket.py auf <nr>`; `python scripts/ticket_sitzung.py wieder|landen <nr>`; Fremd-Weg: `python scripts/orca_ticket.py auf --titel "<Titel>" --projekt <name> --eltern <nr>` (oder mit `--eigenstaendig`)).
- Nach abgeschlossenen Änderungen: Committen und Veröffentlichen laufen über das Landen der Ticket-Sitzung.
- Bei Problemen ("das hat nicht geklappt"): Konkreten Rollback-Befehl hinschreiben, nicht nur "du kannst zurücksetzen"
- Bei Inspection (Diff/Status/Log): Befehl direkt mitgeben, nicht "schau mal mit git ob..."
- Format: Immer in Code-Block, ein Befehl pro Zeile, copy-paste-fähig

Gilt für alle CLI-Befehle (Git, Python, npm etc.), nicht nur Git, soweit Hans sie selbst ausführen muss.

**Herkunft (Entscheidung mit Begründung, 2026-04-26):** Datum nach dem frühesten Git-Stand der Datei. Hans hat explizit gesagt: "Ich werde mir diese Befehle und das ganze System anfangs erstmal nicht merken können. Weise mich immer darauf hin, wenn ich speichern, laden, etc. machen muss mit dem konkreten Befehl."

Abgelöster Start-Weg aus der Zeile „Für den Code-Weg gilt“ (W6-E3b 2026-11-30, aus dem Regelteil hierher verschoben): „der frühere `python scripts/ticket_sitzung.py auf <nr>` ist seit E7.11d archiviert“.
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): Rollenwort „Regisseur/Drehbuchautor“ (der Kern kennt Hans als Bauherrn, `AGENTS.md:8`; jetzt „Bauherr“, Ausnahme (a)).
Abgelöst am 2026-12-02 (W8), Grund: F1: gleicher Befund in der `description`: „bei jeder … Aktion“ ohne den Auslöser „wenn ich … machen muss“ (Herkunft, Hans-Wortlaut); alter Wortlaut: „Immer bei jeder Speicher-, Lade-, Prüf- oder Reset-Aktion den konkreten Befehl zum Copy-Pasten mitliefern.“
Abgelöst am 2026-12-02 (W8), Grund: F1: „Bei jedem Git-relevanten Schritt“ ohne den Auslöser des Hans-Worts „wenn ich speichern, laden, etc. machen muss“ (Herkunft); im Ticket-Weg führt das Set Landen und Commit selbst aus (`AGENTS.md:91`, `:103`), stille Routine läuft lautlos (`AGENTS.md:34`); alter Wortlaut: „Bei jedem Git-relevanten Schritt (Snapshot, Reset, Diff, Log, Checkout) den **konkreten Befehl** zum Copy-Pasten explizit hinschreiben.“
Abgelöst am 2026-12-02 (W8), Grund: F1: „alle CLI-Befehle“ ohne den Auslöser (Hans führt sie selbst aus), siehe Zeile 11; alter Wortlaut: „Gilt für alle CLI-Befehle (Git, Python, npm etc.), nicht nur Git.“
