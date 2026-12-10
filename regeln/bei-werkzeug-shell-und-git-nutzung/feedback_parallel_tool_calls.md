---
name: Parallel Tool-Calls bei unabhängigen Operationen
description: Unabhängige Read/Write/Edit/Bash/Grep-Aufrufe in einer Message bündeln statt sequenziell. Output-Latenz ist Boden, aber Tool-Round-Trips lassen sich parallelisieren.
type: feedback
lagen:
  - Bei Werkzeug-, Shell- und Git-Nutzung
bindung: P2
maschinell geprüft: ""
---

Bei mehreren Tool-Calls die **nicht voneinander abhängen**: in **einer** Message bündeln. Sequenziell nur wenn echte Dependency (Output A → Input B).

**Why:** Jeder unabhängige Tool-Call, der sequenziell läuft, kostet einen vermeidbaren Rundlauf an Latenz. Der Prompt von Claude Code verlangt sinngemäß dasselbe (unabhängige Tool-Calls im selben Block bündeln); ein Wortlaut-Beleg liegt im Repo nicht vor.

**How to apply:**
- Mehrere unabhängige Reads/Greps zur Diagnose → eine Message
- Mehrere Write/Edit auf verschiedene Files → eine Message
- Bash-Cross-Checks (pyflakes + import + sandbox + grep) → eine Message
- Sequenziell nur bei: A muss vor B fertig sein (Read → Edit gleicher Datei, Edit → Bash mit dem Edit-Resultat)
- Bei Subagent-Bauten: Write/Edit eines Subagents bleiben sequenziell (das macht der Subagent), aber Cross-Check danach läuft parallel

**Herkunft (ungeprüfte Praxis, 2026-04-26):** Session 2026-04-26_c — Doku-Update (Edit einer Chronik-Datei + 2× Write Memory + Edit MEMORY.md) sequenziell statt parallel ausgeführt. ~30-45 Sek Latenz-Verlust.
Abgelöst am 2026-12-02 (W8), Grund: F2: das Zitat „make all independent tool calls in parallel“ ist im Repo nirgends belegt (`grep -rIn "make all independent" scripts tests docs AGENTS.md agents .claude .opencode regeln` trifft nur diese Datei); gemessen im Werkzeug-Prompt dieser Bauer-Sitzung (2026-12-02): „If you intend to call multiple tools and there are no dependencies between the calls, make all of the independent calls in the same block“, daher auf „sinngemäß“ begrenzt; alter Wortlaut: „System-Prompt sagt explizit „make all independent tool calls in parallel".“
