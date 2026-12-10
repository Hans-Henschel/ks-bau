---
name: Ein Test, der eine Zusicherung behauptet, treibt den echten Ablauf und prüft das Ziel ausdrücklich
description: Ein Test, der nur den herausgelösten Ausdruck auswertet, ist schein-grün — er bleibt grün, auch wenn die Funktion die Zusicherung bricht. Der Test muss den echten Ablauf fahren und die Zielgröße ausdrücklich prüfen; ein grüner statischer Prüfer ersetzt das nicht.
lagen:
  - Bei Skript- und Prüfer-Bau
bindung: P2
maschinell geprüft: ""
---

Ein Test, der eine Zusicherung behauptet („Erfolg bleibt Erfolg“), ist nur etwas wert, wenn er den Ablauf fährt, in dem die Zusicherung entsteht. Wertet er bloß den herausgelösten Ausdruck aus und prüft die Zielgröße nie, bleibt er grün, auch wenn die Funktion die Zusicherung bricht.

## How to apply

1. Den Test den echten Kontrollfluss treiben lassen, nicht einen herausgelösten Teil-Ausdruck.
2. Die behauptete Zielzusicherung ausdrücklich prüfen (zum Beispiel `success is True`), nicht nur „es wirft nichts“.
3. Auditor-Grün heißt nicht merge-reif: ein statisch prüfender Auditor kann eine solche Naht übersehen; im belegten Fall (Herkunft) deckte erst der Lauf eines Gegenprüfers sie auf.

**Herkunft (ungeprüfte Praxis, 2026-07-16):** aus Lehre 11hk „Total fehlertolerant ist erst total, wenn auch das Guard-Log nicht wirft“ (2026-07-16, `regeln/_archive/STRATEGIE_HINWEISE_ARCHIV.md`, Zeile 3726, Lehre-Absatz Zeile 3730), Teil (2) und (3); Teil (1) steht in `regeln/bei-skript-und-pruefer-bau/feedback_total_guard_log_absturzsicher_2026-11-15_ticket-1980.md`; verwandt `feedback_pruefer_gruen_muss_erreichbar_sein_2026-09-09_claude-ext.md`.

Belegfall: Ein Test „Erfolg bleibt Erfolg“ rief die geprüfte Funktion nie auf und prüfte nie `success is True`; der statisch prüfende Auditor gab Grün, erst der Gegenprüfer-Lauf fand die Lücke.
Alter Wortlaut von Schritt 3: „Auditor-Grün heißt nicht merge-reif: der statisch prüfende Auditor übersah diese Naht im Belegfall, erst der Gegenprüfer-Lauf fand sie.“
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): „(im Belegfall `run_veo_sync`)“ aus Schritt 1 (Fallkennung, `run_veo_sync` gibt es im Repo nicht, Ausnahme (b)) · „im Belegfall“ in Schritt 2 (jetzt „zum Beispiel“, Ausnahme (a)).
Abgelöst am 2026-12-02 (W8), Grund: Der Satz setzt „erst“ als Regel, die Herkunft belegt einen Fall (Lehre 11hk, 2026-07-16); der Auditor `ks-code-auditor` hat `bash: allow` (`.opencode/agent/ks-code-auditor.md:7`) und die Landung öffnet allein das GO von `WFB-AUDIT-02` (`regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md:17`); auf das Belegte begrenzt (F5); alter Wortlaut: „Auditor-Grün heißt nicht merge-reif: ein statisch prüfender Auditor kann eine solche Naht übersehen; erst der Lauf eines Gegenprüfers deckt sie auf.“
