---
name: Abhängigkeitsanalyse vor jeder Änderung
description: "[P1] Vor jedem Bug-Fix, Feature und Refactor die betroffenen Stellen und Abhängigkeiten nennen — alle, auch leere explizit als „leer“."
type: regel
lagen:
  - Vor jedem Bau-Schritt überhaupt
bindung: P1
maschinell geprüft: ""
---
# Abhängigkeitsanalyse vor jeder Änderung

Vor jedem Bug-Fix, Feature, Refactor: Wer liest, schreibt, verlässt sich auf die betroffene Stelle? Eigene Sektion „Betroffene Stellen und Abhängigkeiten“ im Plan. Lieber eine zu viel als eine zu wenig. Wozu: Keine betroffene Stelle soll unbemerkt bleiben (Kern `AGENTS.md` §„Arbeitsmodus“, „Vor jeder Änderung“).

**Kartier-Haltung:** System nennen und ALLE Stellen durchgehen, auch leere/saubere Felder explizit als „leer“ markieren (nicht weglassen). Eine fehlende Stelle = alles neu durchgehen, nicht nur die eine nachtragen. Mess-Stab: Nennt die Antwort auf „welche Stellen sind betroffen?“ eine einzige Stelle, ist die Karte unvollständig — erst die anderen prüfen und „nicht betroffen“ explizit dazuschreiben.
