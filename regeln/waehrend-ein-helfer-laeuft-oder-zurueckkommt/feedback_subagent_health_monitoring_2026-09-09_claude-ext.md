---
name: subagent-health-monitoring
description: "Background-Subagents auf Hänge-Signale überwachen — eingefrorener Diff = Hänge-Frühsignal, Stand proaktiv prüfen lassen und weitergeben statt passiv \"läuft\" melden"
lagen:
  - Während ein Helfer läuft oder zurückkommt
bindung: P2
maschinell geprüft: ""
---

**Why:** Background-Subs (Agent-Tool `run_in_background=true`) melden Abschluss via Notification — aber wenn der Agent-Loop SELBST hängt (nicht der Code/die Tests), kommt nie eine Meldung, und passives Warten verbrennt Stunden. Der git-Diff im gemeinsamen Worktree ist das verlässliche Außen-Signal für tatsächlichen Fortschritt.

**How to apply:** Bei laufenden Subs den Bau-Stand von außen prüfen mit `git diff --stat` im Worktree (NICHT die Sub-JSONL-Transkript-Datei lesen — die überläuft den Kontext). **Eingefrorener Diff über ≥2 Checks = Hänge-Frühsignal** → statt weiter „läuft" zu melden: den vorliegenden Bau-Stand auf dem Welle-Branch als Prüfbefund an einen beauftragten Auditor geben (Syntax + Tests + Diff-Audit gegen Plan), fehlende Teile oder Reparaturen an einen neu beauftragten Bau-Subagent. Das Frühsignal ist Anlass zur Prüfung, kein Beweis für Stillstand. Der Diff-Check gilt für Subs mit Schreibrecht (Bau-Subs); Auditoren und Prüf-Subs sind read-only (Kern, „Least Privilege für Agents“), bei ihnen bleibt der Diff immer leer und sagt über einen Hänger nichts. Commit und Abschluss bedient der Router über die Welle-Skripte — Werkzeug bedienen, kein Eigenbau. KEIN TaskStop o.ä. zum Stoppen. Grund und Grenze: Der Hook `scripts/hooks/popup_block.py` sperrt `TaskStop` nicht (Zeile 216: „Eigene Laeufe darfst Du lesen und beenden“; Kern, Abschnitt „Claude Code“: `TaskStop` frei), die Grenze ist diese Regel; ein eingefrorener Diff beweist keinen Stillstand (siehe oben), darum prüft der Router und beauftragt neu, statt den Lauf zu beenden. Verwandt: [[feedback_run_in_background_default_2026-09-11_claude-ext]].

**Herkunft (Entscheidung mit Begründung, 2026-06-10):**
Hans-Rüge 2026-06-10 (Set-C, W-Gen-VideoModus-Reasoning): Ein `run_in_background` Bau-Sub hing ~2h in seiner Schlussphase ohne Abschluss-Meldung. Der Router meldete passiv weiter „läuft" — obwohl der git-Diff im Worktree schon zwischen zwei Status-Checks eingefroren war. Hans: „der hängt. Das ist 2h her... sowas musst du auf dem Schirm haben."

Alter Wortlaut (W6-E3b 2026-11-30): „Verwandt: [[feedback_run_in_background_default]].“ (der Verweis zeigte auf keine Datei).

W7-E1 2026-12-01, Beschriftung aus dem Regelteil hierher verschoben (Ausnahme (c), Verweis ohne Ziel): „REGEL 13: “ vor „KEIN TaskStop o.ä. zum Stoppen.“ (`REGEL 13` steht nur im Archiv `regeln/_archive/STRATEGIE_HINWEISE_ARCHIV.md:780` und meint dort den Konzept-Filter für Codex-Befunde, eine andere Regel; die Stop-Regel selbst bleibt wörtlich).
Zusatz am 2026-12-02 (W8), Grund: F1: „Eingefrorener Diff über ≥2 Checks = Hänge-Frühsignal“ gilt nur für Subs mit Schreibrecht; Auditoren und Prüf-Subs sind read-only (Kern, „Least Privilege für Agents“), ihr Diff bleibt immer leer
Zusatz am 2026-12-02 (W8), Grund: F1/F4: „KEIN TaskStop“ nannte weder Grund noch Grenze; der Hook sperrt `TaskStop` nicht (`scripts/hooks/popup_block.py:216`: „Eigene Laeufe darfst Du lesen und beenden (TaskGet/TaskList/TaskOutput/TaskStop)“; Kern, Abschnitt „Claude Code“, „Keine Harness-Pop-ups“: `TaskStop` frei), die Grenze steht allein in dieser Regel
