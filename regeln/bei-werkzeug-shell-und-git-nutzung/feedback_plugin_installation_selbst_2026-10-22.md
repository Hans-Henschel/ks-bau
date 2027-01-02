---
name: Plugin-Installation macht der Agent selbst — nie als Handarbeit anbieten
description: "Nach jeder Plugin-Auslieferung installiert und aktiviert der Agent in Claude, Codex und OpenCode selbst; Hans bekommt nur Oberflächen-Schritte (Neustart)."
type: feedback
lagen:
  - Bei Werkzeug-, Shell- und Git-Nutzung
bindung: P2
maschinell geprüft: ""
---

**Regel:** Nach einer Plugin-Auslieferung (Produktions-Ordnung und jedes andere Plugin aus einer Quelle für mehrere Werkzeuge) führt der Agent alle Installations-Schritte selbst aus — Claude (`claude plugin marketplace update …`, `claude plugin update …`), Codex (`codex plugin remove/add …`), OpenCode (Transport nach `~/.config/opencode`). Er bietet sie Hans weder als Handarbeit noch als Option an. Übrig bleibt nur, was eine Oberfläche braucht (Codex `/hooks` vertrauen, Neustart), und das wird einmal benannt, nicht als Frage.

**Abgrenzung:** Das gilt für Plugins über die eigenen Befehle des Werkzeugs; globale Programme und Pakete werden nur aus Claude Desktop nicht installiert, in Orca installiert die Sitzung selbst (`regeln/bei-werkzeug-shell-und-git-nutzung/feedback_keine_installation_aus_claude_app_2026-10-15.md`). Grund: Das Update ist kein Halt (Kern `AGENTS.md` §„Halte-Liste“: „nicht: ein Programm unter dem echten Konto oder Home laufen lassen“) und läuft lautlos, nie als Entscheidung im Chat (wie die stille Routine in `AGENTS.md` §„Halte-Liste“).

**How to apply:** Gehört zum Auslieferungs-Schritt jeder Plugin-Welle. In Stopp-Zusammenfassungen steht das Update als erledigt mit Beleg (Versionsanzeige), nie unter „Was jetzt bei Dir liegt“.

**Herkunft (Entscheidung mit Begründung, 2026-10-22):**
Abgelöst am 2026-12-25 (#5574), Grund: Installation außerhalb Claude Desktop erfolgt durch die Sitzung (Plan E3 Nr. 6); alter Wortlaut: „globale Programme und Pakete werden nie aus einer Claude-Desktop-Sitzung installiert“.
**Why:** Hans 2026-10-22 wörtlich: „Grundsätzlich. Du machst das Claude-Update immer selbst. Warum soll ich das denn manuell machen? Warum bietest du mir das immer wieder an? Das nervt“. Ursache war `NACHZIEH_RUNBOOK.md` im Plugin („interaktiv bei Hans, nicht im Agent-Flow“), behoben in Commit `23e38c3` (`multitool/neutralize`).
Ergänzt im Regelteil (W7-E2 2026-12-01, Ausnahme (e), Zeiger): Absatz „Abgrenzung“ zur Regel „keine Installation aus der Claude-App“ (beide stehen in derselben Lage; ohne Abgrenzung lesen sich „Agent installiert selbst“ und „nie installieren“ widersprüchlich) und Kern-Zeiger `AGENTS.md` §„Halte-Liste“.
Abgelöst am 2026-12-02 (W8), Grund: F6: die `description` sagte „nie als manuellen Schritt angeboten“, der Regelteil (Zeile 11) lässt Oberflächen-Schritte (Codex `/hooks` vertrauen, Neustart) übrig, die einmal benannt werden; alter Wortlaut: „Nach jeder Plugin-Auslieferung führt der Agent das Installieren/Aktivieren in Claude, Codex und OpenCode selbst aus; Hans bekommt es nie als manuellen Schritt angeboten.“
Abgelöst am 2026-12-02 (W8), Grund: F1/K: `AGENTS.md:34 @ 9cd47610e6` nennt als stille Routine Umsortieren, Status-Haken, Form-Korrektur, Checks, Anmeldung und Transport der eigenen Welle, kein Plugin-Update; den Grund „kein Halt“ trägt `AGENTS.md:17 @ 24d112b3f1` („nicht: ein Programm unter dem echten Konto oder Home laufen lassen“, `sed -n 17p AGENTS.md`); alter Wortlaut: „Grund: Das Update ist Routine-Tech und läuft lautlos, nie als Entscheidung im Chat (`AGENTS.md:34 @ 9cd47610e6`).“
