---
name: Subagent-Briefe nicht im Klartext vorlegen
description: Router zeigt Hans nur die Entscheidungs-Essenz (Scope + harte Regeln + Verifikations-Tiefe), nicht den ausformulierten Subagent-Brief. Brief-Mechanik ist Router-intern.
type: feedback
originSessionId: b6052584-d5d3-4f7b-bc95-11fc6942ab69
lagen:
  - Bevor ein Subagent gebrieft wird
bindung: P2
maschinell geprüft: ""
---
Subagent-Briefe niemals als ausformulierten Klartext-Block an Hans zur „Abnahme" liefern. Hans bekommt nur die Entscheidungs-Essenz: Scope / harte Regeln / Verifikations-Tiefe. Der eigentliche Brief-Text (Bindende Referenzen, Pflicht-Verifikations-Schritte im Detail, Bericht-Format, Pflicht-Wording zum atomaren Write (`utils.atomic_write_text`, `validate_code_write`) etc.) ist Router-interne Mechanik.

**Why:** Subagent-Brief-Volltext ist für Hans sinnlose Leselast — er prüft nicht die Brief-Formatierung, er prüft die inhaltliche Entscheidung (Was wird gemacht? Wo sind die Grenzen? Wie tief wird verifiziert?).

**How to apply:** Vor jeder Subagent-Delegation liefert der Router maximal drei Bullets: (1) Scope in 1 Zeile, (2) harte Regeln in 2-4 Zeilen, (3) Verifikations-Umfang in 1-2 Zeilen. Bei einem **Bau**-Auftrag gilt danach die Go-Linie (Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist.) — beim Bau-Start die Start-Meldung (Kern); Recherche-, Prüf- und Plan-Aufträge brauchen kein eigenes Go. Der ausformulierte Brief wird erst danach verfasst und direkt an den Subagent delegiert — Hans sieht ihn nicht. Ausnahme: Hans fragt explizit „zeig mir den Brief" — dann volltext.

**Herkunft (Entscheidung mit Begründung, 2026-04-24):** Hans-Direktive 2026-04-24_d: „Devise ist immer, geb mir soviel wie ich brauche und dabei so wenig wie möglich."

Alter Wortlaut (W6-E3b 2026-11-30): „Safe_file_ops-Pflicht-Wording etc.)“ (das Werkzeug `safe_file_ops` gibt es nicht mehr; heute `utils.atomic_write_text` + `validate_code_write`, `agents/_subagent_briefing_reminder.md` Abschnitt 1).
