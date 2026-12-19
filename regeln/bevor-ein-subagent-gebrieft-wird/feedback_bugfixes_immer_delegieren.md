---
name: Router baut NICHTS selbst — ausnahmslos delegieren
description: Router führt keine Code-/Prompt-/Config-Änderungen selbst durch. Jede Änderung geht an einen Subagent, auch wenn es nur 2 Zeilen sind.
type: feedback
originSessionId: 55282af9-3ac8-4866-8310-51060e9aa5e8
lagen:
  - Bevor ein Subagent gebrieft wird
bindung: P2
maschinell geprüft: ""
---
Der Router (die Hauptinstanz im Chat) schreibt oder editiert keine Code-, Prompt- oder Config-Dateien mehr. Jede Änderung — egal wie klein — geht an einen Subagent. Auch "nur zwei Zeilen", auch "schnell zwischendurch", auch "offensichtlich".

**Why:** Hans' Erfahrung: Aus "kleinen Fixes" werden in der Praxis regelmäßig größere. Der Router liest Code, findet Folgefehler, editiert nach, liest mehr — und das Context-Fenster ist voll mit Müll, der im Subagent-Context gehört hätte. Ausnahmen haben sich nicht bewährt.

**How to apply:**
- Jede Änderung an Code, Prompts, Configs, YAMLs, Personas → Subagent. Domain erkennen, briefen, Subagent macht Diagnose/Plan, Router legt Plan kompakt vor, Subagent baut nach der Go-Linie (Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist.), das Audit nach dem Kern validiert (sobald dessen Auslöser greift, `AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“; Prüfweg `WFB-AUDIT-02`).
- Plan-Präsentation an Hans: kompakt halten. Wurzel + Fix + Betroffene Dateien als Liste. Details nur auf Anfrage. Ausführliche Diffs ausschließlich bei Persona-Änderungen — und auch dann erst im Nachhinein (nach dem Bau), nicht vor dem Go. Ausnahme: Draft-first (Kern `AGENTS.md` §„Draft-first + Löschungs-Tor“): Änderungen an AGENTS.md, Skills, Agents, Hooks und settings.json gehen zuerst als Draft mit Diff; Hans bekommt dazu die Einschätzung statt des Diffs (`feedback_hans_vorlage_einschaetzung_statt_diff_2026-10-08.md`).
- Kommunikation und Absichts-Sätze bleiben beim Router (Kernaufgabe, nicht "Bauen"): Plan an Hans kommunizieren, Subagent-Briefings schreiben, Rückfragen stellen, Entscheidungen begründen. Die Papier-Pflege (Memory-Dateien, Nachzug des Stands am Issue) geht an Hintergrund-Helfer (Kern `AGENTS.md` §„Helfer und Modell“, `AGENTS.md` §„Papier läuft beständig im Hintergrund mit“).
- Wenn unsicher: Delegieren. Router-Context bleibt frei für Strategie, Kommunikation, Plan-Entscheidungen.

**Herkunft (ungeprüfte Praxis, 2026-04-21):** Hans reklamierte am 21.04. zweimal (Wortlaut aus der Why-Zeile unten unter „Alter Wortlaut“). Vorher-Wortlaut des überholten Wegs (W6-E2 2026-11-30; der Fahrplan liegt seit #1289 im Archiv, den Verlauf tragen Git und PR-Text, den Status das Issue): „Die Papier-Pflege (Memory-Dateien, Protokoll-Einträge) geht an Hintergrund-Helfer.“

Alter Wortlaut (W6-E3b 2026-11-30): „Die Router-Mini-Bau-Ausnahme, die früher mit "disproportional bei Zwei-Zeilen-Fixes" begründet wurde, ist gestrichen.“ (Absatz „Der Router (die Hauptinstanz …“) · „Hans hat das am 21.04. zweimal reklamiert, erst nach drei Mini-Fixes und nochmal als der Router beim Schema-Mismatch-Bug wieder selbst in den Code las.“ (Why-Zeile; der Satz „Ausnahmen haben sich nicht bewährt.“ bleibt dort).
Aus der Beschreibung hierher verschoben (W7-E2 2026-12-01, Ausnahme (d), abgelöster Zustand mit belegtem Ende; die Aussage „jede Änderung geht an einen Subagent“ trägt die Regel allein): „Router-Mini-Bau ist abgeschafft.“ · Satzstellung: „… geht an Hintergrund-Helfer. Das ist Router-Kernaufgabe, nicht "Bauen".“ (der Bezug von „Das“ war zweideutig, jetzt auf die Kommunikation bezogen).
Abgelöst am 2026-12-02 (W8), Grund: F4: „Code-Auditor validiert“ nannte keinen Prüfweg und keinen Auslöser; der Kern kennt das Audit nach Code-Bau und bei Papier mit neuem Inhalt, nicht beim reinen Stand-Nachzug (`AGENTS.md:90 @ f1df21055f`), Prüfweg `WFB-AUDIT-02`, `ks-code-auditor` ist der optionale Zusatz (`regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md`, Phase AUDIT-TOR); alter Wortlaut: „Domain erkennen, briefen, Subagent macht Diagnose/Plan, Router legt Plan kompakt vor, Subagent baut nach der Go-Linie (Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist.), Code-Auditor validiert.“
Zusatz am 2026-12-02 (W8), Grund: F1/K: „Ausführliche Diffs … nicht vor dem Go“ ließ die Ausnahme des Kerns aus: Änderungen an AGENTS.md, Skills, Agents, Hook und settings.json gehen zuerst als Draft mit Diff (`AGENTS.md` §„Draft-first + Löschungs-Tor“, Draft-first); für Hans gilt „Einschätzung statt Diff“ (`feedback_hans_vorlage_einschaetzung_statt_diff_2026-10-08.md`); ein Satz ergänzt, der alte bleibt wörtlich
