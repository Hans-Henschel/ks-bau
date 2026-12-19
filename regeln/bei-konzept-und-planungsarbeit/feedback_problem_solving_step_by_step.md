---
name: Problem-Lösung step by step, nicht gleich Textbrecher
description: Bei Problem-Diagnose erst grob Problem+Lösung diskutieren, nicht sofort einen präzisen Mega-Plan mit mehreren Phasen und 20-Zeilen-Anweisungen aufmachen.
type: feedback
originSessionId: 32942f7d-17e0-46f3-8a16-832498a78a46
lagen:
  - Bei Konzept- und Planungsarbeit
bindung: P2
maschinell geprüft: ""
---
Bei der Diagnose von Problemen und Lösungssuche erst grob diskutieren: Worin besteht das Problem? Was wäre ungefähr die Lösung? Erst dann präzisieren. Nicht gleich in den Modus "ich mach dir einen Mega-Plan mit drei Phasen und vollständiger Abhängigkeitsanalyse mit 20 präzisen Textanweisungen" fallen. Das kann neue Probleme bauen, während man ein altes vermeintlich löst, nämlich dann, wenn man in die falsche Richtung spezifiziert (Annahme der Aufnahme, ohne Messung).

**How to apply:**
- Wenn ein Problem reinkommt: Erst die grobe Einordnung und ein minimaler Lösungs-Vorschlag. Eine Alternative nennen wenn hilfreich.
- Nicht sofort ins Detail-Prompt-Engineering fallen.
- Textbrecher (lange präzise Anweisungen, mehrere Phasen, vollständige Abhängigkeitsketten) ERST wenn das Grundverständnis für Problem und Lösungsrichtung gemeinsam steht.
- Besonders bei Diagnose-Problemen gilt: Lieber eine Hypothese pro Turn, statt vier Hypothesen in einem Rutsch mit je vier Unter-Punkten; eine Rückfrage an Hans gibt es außer in der Richtungsfindung am Start (`AGENTS.md` §„Scope-Änderung ist sichtbar und muss markiert werden“; Fragerunden bei Initiative, neuer Fähigkeit oder grober Idee: `regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md:86`, „Richtung vor Plan“) nur bei einem Halt der Halte-Liste, darunter echte Mehrdeutigkeit seiner Absicht (`AGENTS.md` §„Halte-Liste“ und `AGENTS.md` §„Weitere P0-Regeln“).

**Herkunft (ungeprüfte Praxis, 2026-04-26):**
Datum: erste Aufnahme der Datei (`git log --follow --diff-filter=A`, Commit `006363a521`).
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:58,59 @ 71321c3d7c` (eine Rückfrage braucht einen benannten Schaden) und die Halte-Liste `AGENTS.md:16,26 @ 85375dc621` (nur ein Halt geht an Hans), alter Wortlaut: „Lieber eine Hypothese pro Turn + Rückfrage, statt vier Hypothesen in einem Rutsch mit je vier Unter-Punkten.“
Abgelöst am 2026-12-02 (W8), Grund: die Ursache steht ohne Beleg im Regelteil (diese Datei nennt als Herkunft nur das Aufnahmedatum, keinen Fall und keine Messung); alter Wortlaut: „Das baut oft neue Probleme während man ein altes vermeintlich löst, weil man in die Falsche Richtung spezifiziert.“
