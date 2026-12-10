---
name: Go-Linie (Zeiger auf den Kern), Router baut nichts, Welle-Abschluss als ein Block
description: "Die Go-Regel steht allein im Kern (`AGENTS.md`, P0 „Go nur am echten Halt\"; gebaut wird ohne vorherige Frage, solange kein Halt der Halte-Liste offen ist) — diese Datei zeigt nur darauf. Plus Router baut NICHTS am Produktiv-Code. Plus Welle-Abschluss nach Audit-🟢 läuft als ein Block ohne eigene Abschluss-Frage (Kern: Veröffentlichen einer geprüften Welle ist Teil der Welle)."
type: feedback
originSessionId: 4a153f72-a063-45b1-84a8-b47436c63328
lagen:
  - Vor jedem Bau-Schritt überhaupt
bindung: P0
maschinell geprüft: ""
---

**Geltend:** Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist.

**Why:** Die Autonomie-Level-Regel besagt "Mikro-Entscheidungen selbst treffen" — das bezieht sich auf Formulierungs-/Naming-/Detail-Entscheidungen IM PLAN, nicht auf das Bauen selbst. Ob vor einem Bau gefragt wird, regelt allein die Go-Linie (Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist.).

**How to apply:**
- Eine Diagnose ist kein Bau: keinen Fix „mitschreiben", sondern als Plan-Schritt ausweisen; gebaut wird nach der Go-Linie (Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist.).
- Fix-Schritte, die aus der Analyse "logisch folgen", trotzdem als eigenen Plan-Schritt ausweisen.
- Bei einem Halt der Halte-Liste, der an ist (z. B. Löschung statt Verschiebung; Regel-Draft nur bei h4 `an`): "Ich baue es so, es sei denn du widersprichst" ist NICHT ausreichend — Hans muss aktiv "go" sagen.
- Gilt für Code, Prompt-Dateien, Knowledge-Blöcke, Config, YAML, JSON — alles.
- Welle-Abschluss nach Audit-🟢 läuft als ein Block ohne eigene Abschluss-Frage: Das Veröffentlichen einer geprüften Welle ist Teil der Welle und keine eigene Frage, Doku-/Protokoll-Nachzug nie (Kern `AGENTS.md:31`); das Schließen eines Tickets durch den Delegator bleibt Halt (8) (`AGENTS.md:23`).
- Stand-Nachträge am Issue und Diff-Berichte sind davon nicht betroffen — die begleiten den Bau und brauchen kein separates Go; ein Memory-Update, das eine Regel ändert, ist Halt (4) und folgt der Tafel `h4` (`AGENTS.md:19`).
**Herkunft (Entscheidung mit Begründung, 2026-12-01):** Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:19` (Änderung an Regeln ist Halt (4), Tafel `h4`; Z1-12, Memory-Updates sind `regeln/`), alter Wortlaut: „Memory-Updates, Stand-Nachträge am Issue und Diff-Berichte sind davon nicht betroffen — die begleiten den Bau und brauchen kein separates Go."
Zusatz am 2026-12-02 (W8), Grund: F6: die `description` verspricht „Welle-Abschluss nach Audit-🟢 läuft als ein Block ohne eigene Abschluss-Frage“, der Regelteil trug dazu keine Zeile; Quelle ist der Kern (`AGENTS.md:31`: „Das Veröffentlichen einer geprüften Welle ist Teil der Welle und keine eigene Frage; Doku-/Protokoll-Nachzug nie“); das Schließen eines Tickets bleibt Halt (8) (`AGENTS.md:23`)
