---
name: feedback_konzept_ungereimtheiten_proaktiv_melden
description: "Konzeptionelle/Design-Ungereimtheiten proaktiv melden, auch ungefragt — nicht nur die gemeldeten Bugs"
lagen:
  - Bei Konzept- und Planungsarbeit
bindung: P2
maschinell geprüft: ""
---

Wenn mir eine konzeptionelle/Design-Ungereimtheit auffällt (etwas, das nicht ganz Sinn ergibt, auch wenn es funktioniert), melde ich sie proaktiv an Hans — nicht warten, bis er fragt.

**Why:** Hans ist Bauherr und kein Programmierer (Kern `AGENTS.md` §„Projekt“) und sieht Design-Drift in technischer Mechanik oft nicht; ein aufmerksames zweites Auge bringt sie hoch.

**How to apply:** als Befund melden (kein Bau), zwei Ebenen, klassifizieren (A Blocker / B Folgepunkt / C Beobachtung / D Verwerfen, Kern „Fund-Triage und Parken“) nach Scope-Control — Aufmerksam-machen ≠ Baupflicht. Verwandt: [[feedback_audit_welle_ist_befund_welle_2026-09-09_claude-ext]] · [[feedback_scope_disziplin_kein_overengineering]] · [[feedback_initiative_filter_vor_tech_detail_2026-09-09_claude-ext]].

**Herkunft (Entscheidung mit Begründung, 2026-06-14):**
Hans-Direktive 2026-06-14 (Node-Graph, Dossier-als-Node): „Solche Ungereimtheiten kannst du auch gerne aufmerksam machen, wenn dir sowas auffällt."

Vorher-Wortlaut der Klassen (W6-E1b 2026-11-30, die Klasse D fehlte, Kern `AGENTS.md` „Fund-Triage und Parken“ führt A bis D): „klassifizieren (Blocker/Folgepunkt/Beobachtung) nach Scope-Control“.
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:8 @ 71321c3d7c` (Hans ist Bauherr; „Regisseur“ ist die Produkt-Rolle), alter Wortlaut: „Hans ist Regisseur, kein Programmierer, und sieht“.
