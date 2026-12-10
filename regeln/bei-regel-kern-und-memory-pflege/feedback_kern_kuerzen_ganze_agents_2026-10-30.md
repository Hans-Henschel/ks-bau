---
name: Kern kürzen über die ganze AGENTS.md
description: "[P1] Reißt eine Kern-Änderung das Kern-Budget, wird der Ausgleich über die gesamte AGENTS.md gesucht (Doppelungen, tote Bezüge, Detail mit vorhandenem Zeiger), nicht per Budget-Go; jede Kürzung mit Grund und Beleg im Entwurf, Kern-Änderung bleibt Halt 4."
metadata:
  type: feedback
lagen:
  - Bei Regel-, Kern- und Memory-Pflege
bindung: P1
maschinell geprüft: ""
---

# Kern kürzen über die ganze AGENTS.md

**Why:** Der Kern-Budget-Wächter (`scripts/hooks/checks/kern_budget.py`) blockt Wachstum der AGENTS.md. Hans will kein Budget-Go, sondern einen schlankeren Kern.

**How to apply:** Reißt eine Kern-Änderung das Budget, sucht das Set den Ausgleich über die ganze AGENTS.md, nicht nur in der Nähe der Änderung: Doppelungen, tote Bezüge (z. B. abgeschaltete Werkzeuge), Detail, für das schon ein Zeiger auf ein Detail-Doc steht. Jede Kürzung steht im Entwurf einzeln mit Grund und Beleg. Die Kern-Änderung bleibt Halt 4 (Entwurf zuerst; Hans-Go bei h4 `an` oder wo die Tafel nicht gilt, sonst Protokoll-Zeile); Löschungs-Tor und >50-%-Cut-Regel bleiben unberührt.

**Herkunft (Entscheidung mit Begründung, 2026-10-30):**
Hans 2026-10-30: „beim kürzen kannst du gerne generell immer über die gesamte agent.md schauen, auch in andere Bereiche, wo es eventuell zu lang ist oder für den Kern unnötig“.
