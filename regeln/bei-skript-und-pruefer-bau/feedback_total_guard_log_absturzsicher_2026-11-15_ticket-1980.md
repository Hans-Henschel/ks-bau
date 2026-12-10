---
name: Ein Total-Guard ist erst total, wenn auch sein eigenes Fehler-Log absturzsicher ist
description: Ein Guard, der „nie werfen“ verspricht (äußeres try/except mit Rückgabe-Fallback), ist nur total, wenn auch die Fehler-Protokollierung im except-Block gekapselt ist. Das Log ist Teil des except-Blocks, nicht außerhalb; sonst entkommt eine Exception mit werfendem __str__/__repr__ genau dort, wo „nie werfen“ versprochen wurde.
lagen:
  - Bei Skript- und Prüfer-Bau
bindung: P2
maschinell geprüft: ""
---

Ein Total-Guard (äußeres `try/except`, das bei jedem Fehler einen Ersatzwert zurückgibt) ist erst total, wenn auch seine eigene Fehler-Protokollierung absturzsicher gekapselt ist. Das Guard-Log (zum Beispiel `print(f"…{_e}")`) kann sonst selbst werfen: Eine Exception mit werfendem `__str__`/`__repr__` entkommt dann aus dem `except`-Block, also genau aus der Stelle, die „nie werfen“ verspricht.

## How to apply

1. Die Protokollierung im `except`-Block selbst kapseln (`try/except pass` um das Log; nur im Total-Guard an einer Systemgrenze, sonst gilt der Kern „Keine Pflaster, niemals still“, `AGENTS.md:66`): das Log ist Teil des `except`-Blocks, nicht außerhalb.
2. Beim Prüfen eines Total-Guards ausdrücklich fragen: „Kann das Log selbst werfen?“ (z. B. eine Exception mit werfendem `__str__`/`__repr__`).

**Herkunft (ungeprüfte Praxis, 2026-07-16):** aus Lehre 11hk „Total fehlertolerant ist erst total, wenn auch das Guard-Log nicht wirft“ (2026-07-16, `regeln/_archive/STRATEGIE_HINWEISE_ARCHIV.md`, Zeile 3726, Lehre-Absatz Zeile 3730), Teil (1); Teil (2) und (3) stehen in `regeln/bei-skript-und-pruefer-bau/feedback_invarianz_test_treibt_echten_ablauf_2026-11-15_ticket-1980.md`; verwandt `feedback_keine_pflaster_niemals_still.md` (Fallback nur an echter Systemgrenze).
Belegfall-Verlauf: Der statisch prüfende Auditor gab Grün, erst der Gegenprüfer-Lauf fand die Lücke.
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Ausnahme (ii)): „Belegfall: Ein als „total fehlertolerant“ gebauter Übersetzer kapselte jeden Attributzugriff, jeden Iterator und jedes `str()`; sein Guard-Log (`print(f"…{_e}")`) konnte trotzdem werfen. Eine Exception mit werfendem `__str__`/`__repr__` entkam so aus dem `except`-Block, also genau aus der Stelle, die „nie werfen“ versprach.“ · Kern-Zeiger in Schritt 1 ergänzt (Ausnahme (e)).
