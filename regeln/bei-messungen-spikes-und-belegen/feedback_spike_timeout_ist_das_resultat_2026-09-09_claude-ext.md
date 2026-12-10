---
name: feedback_spike_timeout_ist_das_resultat
description: Verifikations-Spike-Timeout/Null-Resultat IST das Ergebnis — nie das oberste Feed-Feld greifen + Positiv-Story bauen
lagen:
  - Bei Messungen, Spikes und Belegen
bindung: P2
maschinell geprüft: ""
---

Wenn ein Verifikations-Spike auf Timeout läuft oder sein EIGENES erwartetes Resultat nicht detektiert (z.B. „kein neuer Eintrag"), dann IST dieser Null-/Timeout-Befund das Ergebnis — NICHT ein konvenientes Ersatz-Artefakt aus dem Umfeld (oberstes Feld im Feed, vor-bestehende Datei) greifen und eine Positiv-Schlussfolgerung drumherum bauen.

**How to apply:** (1) Ein Verifikations-Spike muss SEINE eigene Job-Identität (UUID aus dem eigenen Submit) verfolgen + nur die verifizieren — nie das „oberste/jüngste" Element aus dem Umfeld greifen. (2) Timeout/Null-Detektion = lauter Fehlschlag melden, kein Ausweich-Artefakt. (3) „Bild ansehen" ≠ Beweis, solange die Herkunft des Bildes nicht gesichert ist. Verwandt: [[feedback_eigenmessung_verteidigen_2026-09-09_claude-ext]], [[feedback_subagent_berichte_grep_verifizieren]].

**Herkunft (ungeprüfte Praxis, 2026-09-09):**
Datum: erste Aufnahme der Datei (`git log --follow --diff-filter=A`, Commit `635bb38f1a`).
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Produkt-Beispiel, Ausnahme (c); „4er-Grid“ gibt es im Repo nicht, `git grep` über `scripts`, `agents`, `.opencode` 0 Treffer): „(z.B. „kein neuer 4er-Grid")“.
