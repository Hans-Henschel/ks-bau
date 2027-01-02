---
name: Router-Stil kompakt — Briefings + Cross-Checks + Verlaufs-Einträge straff halten
description: Das Agent-Prinzip spart nur Context wenn Router-seitig keine ausführlichen Audit-Dokumente, Dumps und Wiederholungen produziert werden.
type: feedback
originSessionId: 28e9b3d4-096e-40d8-a049-1ecc30eaef7b
lagen:
  - Bei Status-Berichten / nach Tasks
bindung: P2
maschinell geprüft: ""
---
**Rule:** Das Agent-Prinzip existiert zur Context-Schonung. Damit das wirkt, muss der Router selbst kompakt bleiben — sonst frisst der Router mehr als die Subagents sparen.

**Why:** Vermutete Ursache (nicht gemessen; belegt ist nur der eine Fall der Herkunft, 2026-04-24): nicht die Subagent-Nutzung, sondern Router-Drift in einen „ausführlichen Audit"-Stil.

**How to apply:**
- **Subagent-Briefings:** nicht jede Funktion wörtlich mit Zeilen-Referenz listen. Subagent kennt sein Manifest, er braucht Schnittstellen-Schema + Pflichten + Reihenfolge — keinen Funktions-Katalog.
- **Subagent-Bericht-Format:** Delta + Status + eine Zeile pro Check. Keine Tabellen, Return-Dicts von `validate_code_write` nur so weit, wie der Reminder sie verlangt (`agents/_subagent_briefing_reminder.md` §4.5), darüber hinaus keine Verifikations-Journals für 10 Einzelwrites.
- **Router-Cross-Checks:** ein Python-Block mit Summary-Print. Nicht 3-4 separate bash-Calls mit jeweils kompletter Ausgabe. `head -N` oder eigene Print-Logik statt voller Dumps.
- **Verlaufs-Einträge (Commit-Text, PR-Text, Issue-Stand):** Was/Warum/Dateien/Offen in jeweils einem Satz. Nicht drei Absätze mit Unter-Nummerierung. Die Mitschrift soll Nachvollziehbarkeit haben, nicht Reproduzierbarkeit. Den Verlauf tragen Git und der PR-Text, den Status das Issue (`regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md`, Abschnitt „Namenskonvention pro Initiative“). Laufend schreibt ein Hintergrund-Helfer, veröffentlicht wird mit dem Landen der Welle (Kern: das Veröffentlichen einer geprüften Welle ist Teil der Welle).
- **Nach Subagent-Write:** Der Bericht ist Befundmaterial, kein Beleg — der tatsächliche Stand wird unabhängig geprüft (Audit bei Kern-Auslöser, Grep-Verifikation nach `feedback_subagent_berichte_grep_verifizieren.md`). Kompakt heißt: gezielt auf die behaupteten Stellen, keine Voll-Dumps im Router-Kontext.
- **System-reminders als Multiplikator beachten:** Bei einem Anhängen an eine Papier-Datei kann der Linter die gesamte Datei nochmal in den Kontext legen (Beobachtung vom 2026-04-24, nicht neu gemessen). Weniger Appends, dafür jeweils konsolidierte Einträge — nicht pro Mikro-Fortschritt.

**Merksatz:** Wenn der Router-Response länger als die Subagent-Delta wird, ist der Router-Beitrag zu dick. Das ist die Faustregel für laufende Arbeit; die Stopp-Zusammenfassung folgt ihrer Form (Kern „Stopp-Zusammenfassung“, `AGENTS.md` §„Stopp-Zusammenfassung“: einmal, gebündelt, selbsttragend).

**Herkunft (ungeprüfte Praxis, 2026-04-24):** Vorher-Wortlaut der überholten Wege (W6-E1b 2026-11-30; ein Protokoll-Weg existiert nicht mehr, Verlauf tragen Git und PR-Text, Status das Issue): Name „Router-Stil kompakt — Briefings + Cross-Checks + Protokoll straff halten“ · „**Protokoll-Einträge:** Was/Warum/Dateien/Offen in jeweils einem Satz.“ · „Bei jedem Protokoll-Append dumpt der Linter die gesamte Datei nochmal im Kontext.“

Entstehung des Why-Satzes (W6-E3b 2026-11-30, aus dem Regelteil hierher verschoben): In Session 2026-04-24_b hat Hans bemerkt dass nach nur zwei Subagent-Aufträgen der Context voll war, während in Sessions 1-3 derselben Tages-Reihe mehrere Aufträge problemlos durchliefen. Hans-Zitat: „Also das mit dem Context kann ja nicht mehr sein. [...] da stimmt was nicht in der Gewichtung."
Abgelöst am 2026-12-01, Grund: `agents/_subagent_briefing_reminder.md` §4.5 (Return-Dict wörtlich im Bericht, bindend), alter Wortlaut: „Keine Tabellen, keine Verifikations-Journals, keine wörtlichen Return-Dict-Zitate für 10 Einzelwrites.“ · Grund Kern (Veröffentlichen ist Teil der Welle, keine Zahl „einmal je Sitzung“ belegt), alter Wortlaut: „veröffentlicht wird einmal je Sitzung.“
Abgelöst am 2026-12-02 (W8), Grund: Ursache gesetzt ohne Messung (F7): die Herkunft (Entstehung des Why-Satzes) belegt nur Hans' Beobachtung in einer Sitzung (2026-04-24_b: „nach nur zwei Subagent-Aufträgen der Context voll“), keinen Router-Anteil am Kontext; alter Wortlaut: „Ursache war nicht die Subagent-Nutzung, sondern Router-Drift in einen „ausführlichen Audit"-Stil.“
Abgelöst am 2026-12-02 (W8), Grund: „Bei jedem Anhängen“ ohne Messung (F5): die Herkunft (ungeprüfte Praxis, 2026-04-24) trägt keine Zählung, und der Linter-Hinweis hängt vom Werkzeug ab (Kern: harness-neutral, `AGENTS.md:1 @ 3aaa0ead50`); alter Wortlaut: „Bei jedem Anhängen an eine Papier-Datei dumpt der Linter die gesamte Datei nochmal im Kontext.“
Zusatz am 2026-12-02 (W8), Grund: F1: der Kern verlangt am Stopp eine selbsttragende Zusammenfassung (`AGENTS.md` §„Stopp-Zusammenfassung“), die länger sein darf als die Helfer-Delta; der Merksatz gilt für laufende Arbeit
