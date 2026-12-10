---
name: feedback_denkstufen_pruefer
description: "Prüfer- und Mess-Läufe laufen mit Denkstufe medium, DeepSeek als Ausnahme auf high; keine Oberstufen-Messungen (xhigh/high) für Top-Modelle; Abweichung nur auf Hans-Wort; ohne medium-Stufe eine Stufe höher, je Modell nur eine Stufe (Sol low)."
metadata:
  type: feedback
lagen:
  - Bei Modell-, Runner- und Prüfer-Wahl
bindung: P2
maschinell geprüft: ""
---

# Denkstufe der Prüfer- und Mess-Läufe: medium, DeepSeek high

## Regel

Prüfer- und Mess-Läufe laufen mit Denkstufe **medium**. Ausnahme: **DeepSeek läuft auf high**. Für Top-Modelle (z. B. Opus) gibt es **keine Oberstufen-Messungen** (xhigh/high).

Für die Messung `W-PR2-GRUNDLAGE` (Generation 4) gilt **Sol mit `low`** als gültiger Arm, ohne Neumessung.

Hat der Harness eines Modells keine Stufe medium, läuft es als Ausnahme eine Stufe höher. Je Modell wird nur eine Stufe gemessen; ein schon gemessenes Modell bleibt auf seiner Stufe (Sol: low).

Die Regel gilt auch für Schreiber- und Bestätiger-Läufe der Testfälle, ab 2026-10-29; davor Gebuchtes bleibt gültig.

## Why

Hans legt die Messbedingungen fest (Hans-Wort 2026-10-28 und 2026-10-29, Herkunft); einen Kosten-Grund nennt er dort nicht.

## How to apply

Bei jedem `pruefreihe`-/Gegencheck-Lauf `--effort medium` setzen, für DeepSeek `high`. Abweichungen nur auf Hans' Wort.

**Herkunft (Entscheidung mit Begründung, 2026-10-28):**
Nachweis:

- Hans, 2026-10-28: „opus nicht auf xhigh messen. Topmodelle laufen immer auf medium. deepseek als ausnahme auf high. Alles andere läuft immer medium“
- Hans, kurz danach: „du musst sol nicht nochmal messen. Wir nehmen einfach low“
- Hans, 2026-10-29: „Medium ist default immer. Nur deepseek ist high. Wenn es kein Medium gibt, geht man als Ausnahme eine Stufe höher. Es wird pro Modell nur eine Stufe getestet.“ · „dann bekommt sol low.“ · Regel-Zeile abgenommen mit „passt“.
- Hans, 2026-10-29: „1 Ja, ab jetzt“ (Regel gilt auch für Schreiber und Bestätiger) · Regel-Zeile abgenommen mit „Ja, eintragen“.
Abgelöst am 2026-12-02 (W8), Grund: Die Hans-Zitate im Nachweis nennen keinen Kosten-Grund, und Kontingent ist kein Messargument (`feedback_kontingent_kein_messargument_2026-09-09_claude-ext`); alter Wortlaut: „Hans legt die Messbedingungen fest; Oberstufen kosten Zeit und Kontingent ohne Entscheidungswert für ihn.“
