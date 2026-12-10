---
name: Eigenmessung verteidigen — Sub-Berichte mit Zahl-Widerspruch nicht stillschweigend übernehmen
description: Wenn Sub/Codex/Auditor eine Zahl liefert die der eigenen verifizierten Messung widerspricht — nochmal selbst messen, dann entscheiden welche Zahl plan-buildend ist. Niemals stillschweigend Sub-Zahl übernehmen.
lagen:
  - Während ein Helfer läuft oder zurückkommt
bindung: P2
maschinell geprüft: ""
---
Bei Zahlen-Widersprüchen zwischen Eigenmessung und Sub-Bericht: nicht stillschweigend übernehmen. Nochmal selbst messen, Quelle der Differenz klären, dann entscheiden welche Zahl plan-buildend ist.

**How to apply:**

1. **Bei jedem Zahlen-Widerspruch** zwischen Sub/Codex/Auditor und meiner Eigenmessung: STOP (der Schritt hält an; kein Halt der Halte-Liste, `AGENTS.md:14`). Nicht ungeprüft übernehmen.
2. **Quelle der Differenz klären:** welcher Befehl (`wc -l`, `grep -c`, `rg --files`)? Welcher File-Pfad? Beide auf gleichem File-Stand?
3. **Nochmal selbst messen** mit gleichem Befehl wie Sub. Wenn Zahlen jetzt übereinstimmen → Sub recht, eigene Messung war stale. Wenn Eigenmessung weiterhin abweicht → Sub-Zahl als Fehler markieren, NICHT plan-buildend.
4. **Plan-Math nur auf verifizierten Zahlen.** Wenn ich Sub-Zahlen ohne Verifikation übernehme, hafte ich für Plan-Math-Fehler.

**Mess-Stab:** Wenn Plan-Werte aus Sub-Berichten ohne Eigenmessungs-Bestätigung übernommen werden = Disziplin-Verstoß.

Verwandt: `regeln/bei-auditor-lauf-pruefung/feedback_subagent_berichte_grep_verifizieren.md` (gleiche Logik für Berichts-Inhalte), `regeln/bei-modell-runner-und-pruefer-wahl/feedback_codex_gegencheck_default_2026-09-11_claude-ext.md` (Codex bringt zweite Sicht — aber nicht automatisch korrekt).
