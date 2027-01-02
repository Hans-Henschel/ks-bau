---
name: Groß-zu-Klein-Bauprinzip
description: "Erst Grundbau, dann Features. Side-Features als „später ggf. eigener Tab\" markieren. Mess-Stab: 80% Use-Case-Abdeckung mit kleinerer Variante = empfehlen."
lagen:
  - Bei Konzept- und Planungsarbeit
bindung: P2
maschinell geprüft: ""
---
# Groß-zu-Klein-Bauprinzip

Hans bevorzugt das Groß-zu-Klein-Prinzip: erst den Grundbau sauber stellen, dann mit Features auffüllen. Mini-Features nicht schon im ersten Architektur-Bau mitnehmen.

**Why:** Zu viele Minifeatures im ersten Architektur-Bau lassen die Arbeit auseinanderlaufen und führen zu Über-Engineering.

**How to apply:** Bei Architektur-Wahl im Brainstorming die einfachere/kleinere Variante anbieten und empfehlen wenn sie den Kern abdeckt. Side-Features als „später ggf. eigener Tab" markieren (als Parken zählt das nur mit Park-Artefakt und Trigger, sonst verwerfen, Kern `AGENTS.md` §„Fund-Triage und Parken“) — nicht in den Grundbau ziehen.

**Mess-Stab beim Plan-Aufstellen:** Wenn die kleinere Variante 80% (⚠ BAUCH, Faustwert ohne Messweg) des Use-Case abdeckt und das fehlende 20% als getrenntes Feature später nachbaubar ist → kleinere Variante vorschlagen + empfehlen. Hans korrigiert wenn er das fehlende 20% sofort braucht.

**Herkunft (ungeprüfte Praxis, 2026-04-27):**
Aus dem Regelteil hierher verschoben, alte Why-Zeile: **Why:** Selbstauskunft 2026-04-27 nach E0-Brainstorming: „Da hatte ich mich deswegen auch die letzten Tage verlaufen, weil zu viele Minifeatures schon mitkommen sollten." Belegt durch PROT-Reihe 2026-04-25 bis 2026-04-26_b mit Über-Engineering (Phase 6 ref_chain als 2.000-Zeilen-Stammbaum aus Mini-Direktive „Referenzen mitgeben", siehe Archiv-Lehre 11b in `regeln/_archive/STRATEGIE_HINWEISE_ARCHIV.md`).
Aus dem Regelteil hierher verschoben, Beispielzeile: Beispiel E0 2026-04-27: Variante A (Sequences entsorgen, Active-Pick aus Status) gewählt statt B (Sequence-Switcher mit Picks pro Cut), weil Cut-Varianten falls gebraucht später eigener Cutter-Tab werden.
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Produkt-Beispiele, Ausnahme (c)): „Side-Features wie A/B-Vergleich, Multi-Cut, Sondersichten“.
