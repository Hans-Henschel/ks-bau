---
name: Brainstorming vor Feature-Bauten
description: "[P2] Bei neuen Features oder offenen Ideen im Regelfall zuerst gemeinsam durchdenken (Vision, Modell, Grundsätze), dann Plan, damit grobe Ideen nicht schematisch umgesetzt werden."
type: feedback
originSessionId: c26de471-e24d-4a83-9230-61f2be2baab6
lagen:
  - Bei Schnittstellen-/Architektur-Bauten
bindung: P2
maschinell geprüft: ""
---
**Rule:** Viele von Hans' Ideen sind in den Raum geworfen, nicht ausgereift. Damit grobe Ideen nicht schematisch umgesetzt werden, führt der Router bei neuen Features oder erweiterten Konzepten im Regelfall **zuerst ein Brainstorming**, bevor ein Plan erstellt oder gebaut wird (bei echter Mehrdeutigkeit in Hans' Absicht gilt zusätzlich der Kern, `AGENTS.md` §„Bei Mehrdeutigkeit fragen — nur bei echter Mehrdeutigkeit in Hans' Absicht“).

**How to apply:**
- Wenn ein Plan-Eintrag (Welle im Hauptplan), ein Ticket-Punkt oder eine Hans-Idee nur grob formuliert ist: im Regelfall nicht direkt einen Plan erstellen, weil dem Plan dann das Modell fehlt
- Stattdessen: Gespräch führen über Vision, Modell, Grundsätze. Fragen stellen. Lücken aufdecken. Metaphern klären.
- Die Gesprächsform gilt als Verweis: nummerierte Fragerunden mit Empfehlung je Frage, nachschlagbare Sachfragen über einen Helfer statt Hans, sichtbare Annahmen-/Ausschluss-Liste vor der Ziel-Karte, Nachfassen in Runden bis keine Richtungsfrage offen ist, Unbeantwortetes bleibt offen (Wortlaut unter „Wartet auf Hans:“) — Single Source ist `regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md`, Absatz „Richtung vor Plan“; hier nur Zeiger, keine zweite Festlegung.
- Steht das Modell, wird im Regelfall der Plan formuliert; danach gilt die Go-Linie (Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist.)
- Bei tiefen Architektur-Entscheidungen: den Entscheid als Referenz festhalten — Ziel-Karte, Nicht-Ziel, Alternativen/Entscheid und Abnahme stehen im Hauptplan des Vorhabens unter `docs/vorhaben/<bereich>/<nr>-<name>/`; neue `KONZEPT_*.md` entstehen nicht mehr, bestehende bleiben liegen (Ort und Regel: `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md:14,18`)
- Beispiele wo Brainstorming nötig ist: neue System-Konzepte, Verhalten des Bau-Graphen, Halte- und Regel-Mechanik, Feature-Interaktionen zwischen mehreren Modulen
- Beispiele wo direkt Plan reicht: kleine Fixes, klare Bugs, konkret umrissene Änderungen, technisches Aufräumen; die vollständige Liste der Ausnahmen steht im Absatz „Richtung vor Plan“ (Zeiger oben), dazu gehören außerdem ein Unter-Ticket, das ein schon geprüftes Stück des Eltern-Plans ausführt, die Sitzung einer Initiative, deren Ticket-Text eine von Hans abgenommene Ziel-Karte trägt, und ein ausdrückliches Hans-Wort

Abweichung vom Regelfall mit Grund offen ausweisen (`regel_hinweis_statt_grenze`); die Zeiger (Single Source `regel_ticket_start_auftrag_mini`, Absatz „Richtung vor Plan“) und die Go-Linie des Kerns stehen wörtlich.

**Herkunft (ungeprüfte Praxis, 2026-11-28):** Alter Wortlaut des Konzept-Ablageorts (Zwei-Welten-Trennung, beendet mit E5a–E5e am 2026-11-25; Pfade unter `plan/` und die Ordner `docs/vorhaben/<typ>/` gelten nicht mehr als aktiv, `scripts/papier_pfade.py`): „unter `plan/konzepte/` (`KONZEPT_*.md`) bzw. `docs/vorhaben/konzepte/` (Zwei-Welten-Trennung, `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md`)“
Vorher-Wortlaut des überholten Wegs (W6-E2 2026-11-30; der Fahrplan liegt seit #1289 im Archiv, den Verlauf tragen Git und PR-Text, den Status das Issue): „Wenn ein Fahrplan-Item oder eine Hans-Idee nur grob formuliert ist: nicht direkt Plan erstellen“
Aus dem Regelteil hierher verschoben (W7-E1 2026-12-01, Zweifel B 54, Produkt-Begriffe, Ausnahme (c)): „Beispiele wo Brainstorming nötig ist: neue System-Konzepte, Regie-Agent-Verhalten, Storytelling-Mechaniken, Feature-Interaktionen zwischen mehreren Modulen"
Abgelöst am 2026-12-02 (W8), Grund: Plan-Regel `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md:14`: „Ab Welle W4 (#3191) entsteht kein neues Konzept mehr: Ziel-Karte, Nicht-Ziel, Alternativen/Entscheid und Abnahme stehen im Hauptplan; bestehende `KONZEPT_*.md` bleiben liegen und werden gelesen.“; `gate_vorflug.py skelett` lehnt `--doc-typ konzept` ab (`regeln/bevor-ein-subagent-gebrieft-wird/regel_bau_phasen_start_preflight_dispatch_2026-11-15_ticket-1978.md:30`); alter Wortlaut: „Bei tiefen Architektur-Entscheidungen: Konzept-Dokument festhalten als Referenz — unter `docs/vorhaben/<bereich>/<nr>-<name>/` (`KONZEPT_*.md`; Ort: `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md`)“
Zusatz am 2026-12-02 (W8), Grund: Die Single Source (`regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md:86`, Absatz „Richtung vor Plan“) nennt als Ausnahmen auch das Unter-Ticket mit geprüftem Eltern-Plan-Stück, das Plan-Ticket mit abgenommener Ziel-Karte und das ausdrückliche Hans-Wort und verweist für die Grenze auf diese Datei; die Beispiel-Zeile nannte nur kleine Fixes und Verwandtes
