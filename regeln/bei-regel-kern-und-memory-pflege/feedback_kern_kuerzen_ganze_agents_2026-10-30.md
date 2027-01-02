---
name: Kern kürzen über die ganze AGENTS.md
description: "[P2] Reißt eine Kern-Änderung das Budget: Ausgleich in der ganzen AGENTS.md suchen (Doppelungen, tote Bezüge); jede Kürzung mit Grund+Beleg im Entwurf; Halt 4"
metadata:
  type: feedback
lagen:
  - Bei Regel-, Kern- und Memory-Pflege
bindung: P2
maschinell geprüft: ""
---

# Kern kürzen über die ganze AGENTS.md

**Why:** Der Kern-Budget-Wächter (`scripts/hooks/checks/kern_budget.py`) hält Wachstum der AGENTS.md an, Zeilenlänge und Ausfall melden nur, die feste Obergrenze von 32 768 Byte und die lokale Kette mit der globalen Codex-Datei blockieren (W15-A, Hans 2026-12-31). Hans will kein Budget-Go, sondern einen schlankeren Kern.

**How to apply:** Reißt eine Kern-Änderung das Budget, sucht das Set den Ausgleich über die ganze AGENTS.md, nicht nur in der Nähe der Änderung: Doppelungen, tote Bezüge (z. B. abgeschaltete Werkzeuge), Detail, für das schon ein Zeiger auf ein Detail-Doc steht. Jede Kürzung steht im Entwurf einzeln mit Grund und Beleg. Die Kern-Änderung bleibt Halt 4 (Entwurf zuerst; Hans-Go bei h4 `an` oder wo die Tafel nicht gilt, sonst Protokoll-Zeile); Löschungs-Tor und >50-%-Cut-Regel bleiben unberührt.

Abweichung vom Regelfall mit Grund offen ausweisen (`regel_hinweis_statt_grenze`); der Halt-4-Satz oben bleibt wörtlich.

**Herkunft (Entscheidung mit Begründung, 2026-10-30):**
Hans 2026-10-30: „beim kürzen kannst du gerne generell immer über die gesamte agent.md schauen, auch in andere Bereiche, wo es eventuell zu lang ist oder für den Kern unnötig“.
Abgelöst am 2026-12-31 (#6283), Grund: neues Kernziel Z1 der Initiative SYS-REGELN-RICHTUNG-01; alter Wortlaut: „Der Kern-Budget-Wächter (`scripts/hooks/checks/kern_budget.py`) meldet Wachstum und Zeilenlänge der AGENTS.md ohne Halt (W13-C1c, Hans 2026-12-29); nur die feste Obergrenze von 32 768 Byte und die lokale Kette mit der globalen Codex-Datei blockieren.“
