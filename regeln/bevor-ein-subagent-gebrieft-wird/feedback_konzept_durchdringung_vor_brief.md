---
name: Konzept-Durchdringung vor jedem Pre-Welle-Brief
description: "[P2] Vor jedem Pre-Welle-Brief (Kontra, Gegencheck, Sub-Dispatch) Konzept/Bauplan durchdringen, bis Frage-Achsen ableitbar; ohne Anker suchen, sichtbar entscheiden."
type: feedback
originSessionId: 2026-05-16-block-b-doppel-hat
lagen:
  - Bevor ein Subagent gebrieft wird
bindung: P2
maschinell geprüft: ""
---

**How to apply:**

**Vor jedem Pre-Welle-Brief (Kontra / Plan-Gegencheck / Sub-Dispatch) im Regelfall:** Grund: Lückenhaftes Konzept-Verständnis kontaminiert den Brief (`description`), deshalb wird das Konzept vorher durchdrungen. Gilt für Briefe zu einer Welle mit Konzept oder Bauplan als Anker; ohne Anker sucht der Router im Bauplan und in den Memos, und findet er nichts, entscheidet er sichtbar im Plan, ob eine Konzept-Welle vorgeschaltet wird (`regeln/bevor-ein-subagent-gebrieft-wird/regel_brief_bau_ablauf_bericht_2026-11-15_ticket-1978.md`, Ablauf Punkt 1).

1. **Konzept-Durchdringung selbst-prüfen.** Damit der Brief nicht aus einem Halb-Bild entsteht, wird vor dem Schreiben geprüft: kann ich in 3-5 Sätzen das Welt-Bild der Welle erklären (Was ist heute · Was ist nachher · Welche Mechanik ändert sich · Warum genau diese Reihenfolge)? Aus dem KONZEPT-Doc, nicht aus Compact-Summary, nicht aus MEMO-Halbsätzen. Gelingt das nicht, liest der Router das Konzept im Regelfall nochmal im Volltext und schreibt den Brief danach.

2. **Frage-Achsen aus dem Konzept ableiten.** Pre-Welle-Brief-Frage-Achsen stammen im Regelfall aus Konzept-§-Substanz, damit sie nicht auf Annahmen beruhen wie „könnte vielleicht ein Cross-Cut sein". Mess-Stab: zu jeder Frage-Achse wird die Konzept-§ benannt, die sie motiviert. Wenn keine Konzept-Verankerung möglich: ist die Achse echt nötig?

3. **Pre-Welle-Befund-Filter: gegen Konzept gegenprüfen, bevor der Plan korrigiert wird.** Wenn Pre-Welle-Instanz einen „Architektur-Knoten" / „Default-Entscheidung" liefert: zuerst zum Konzept zurück und prüfen, ob das Konzept die Frage schon beantwortet hat. Häufiger Drift: Pre-Welle-Instanz sieht Inkonsistenz wo Konzept sie als Vorarbeit gelöst hat. Mess-Stab: Verlangt ein Befund eine Hans-Entscheidung, wird vorher das Konzept-Doc komplett auf die Antwort durchsucht — Hans-Klärung ist letzte Stufe, nicht erste.

4. **MEMO-Sektionen als Plan-Basis: gegen Code-Realität verifiziert sein.** Damit keine ungeprüfte Behauptung als Fakt in einen Brief fließt, tragen konkrete technische Behauptungen in MEMO-Sektionen im Regelfall einen Code-Z.-Beleg; ohne Beleg gelten sie als Hypothesen und gehen nicht als Fakt in Briefe.

**Anti-Pattern (im Regelfall zu meiden):**

- Frage-Achsen ohne Konzept-Beleg in einen Plan-Gegencheck-Brief als Tatsache schreiben.
- Pre-Welle-Befund als „Architektur-Knoten" deklarieren + Default-Entscheidung treffen + in Bauplan einbauen, bevor die Frage gegen Konzept gequerprüft wurde.
- MEMO-Halbsätze („v1 runtime-tot" / „Tool X gehört zu Y") ungeprüft in Briefe übernehmen.
- Hans-Klärungs-Fragen formulieren, deren Antwort im Konzept-Doc bereits steht (zeigt Konzept-Lücke des Routers, nicht echte Hans-Frage).

**Mess-Stab (Drift-Erkennung früh):**

- Wenn Pre-Welle-Befund 1 Welle vorher als Mücke abgestuft wurde aber jetzt wieder als Elefant kommt → wahrscheinlich Brief-Drift, nicht Code-Drift.
- Wenn drei Pre-Welle-Runden in Folge „neue Architektur-Knoten" finden → Anzeichen für eine Konzept-Lücke beim Router, nicht für Code-Drift (nicht belegt; Gegenprobe: das Konzept auf die Antwort durchsuchen, Punkt 3).
- Wenn Hans-Klärungs-Frage formuliert wird aber Konzept-§ existiert die sie beantwortet → Konzept-Lese-Lücke beim Router.

Diese Regel verbindet Konzept-Lesen (Rehydrate), Welle-Planung und Pre-Welle-Brief für Kontra und Plan-Gegenchecks: damit der Brief trägt, ist das Konzept vor dem Brief im Regelfall durchdrungen, nicht nur gelesen.

**Eskalation bei Wiederholung:** Wiederholung des Drift-Patterns ist Disziplin-Bruch. Mess-Stab: landet trotz Konzept-Lektüre eine Konzept-fremde Frage-Achse im Brief, wird im Regelfall der Brief zurückgestellt (kein Halt der Halte-Liste, `AGENTS.md` §„Go nur am echten Halt“), das Konzept nochmal im Volltext gelesen und der Brief neu geschrieben, damit die Achse wieder aus dem Konzept stammt.

---

## Strukturelle Verstärkung

**E1 — Konzept-Verifikation:** Vor Hans-Präsentation den Plan gegen das wörtliche Konzept prüfen. Sie ersetzt weder die Kontra-Prüfung (`WFB-KONTRA-01`) noch die Plan-Gegenchecks (freigegebene Prüfer nach Prüf-Stufe) (`WFB-PLAN-01`, `regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_ablauf_2026-11-15_ticket-1978.md`), die bei substanzieller Plan-Arbeit Pflicht sind.

Abweichung vom Regelfall mit Grund offen ausweisen (`regel_hinweis_statt_grenze`).

**Herkunft (ungeprüfte Praxis, 2026-05-16):**
Überschrift des Abschnitts „Strukturelle Verstärkung“, alter Wortlaut: ## Strukturelle Verstärkung 2026-05-16 (nach W-B-D2-Drift)
Alter Satz in Punkt 4 „MEMO-Sektionen als Plan-Basis“: „Heutige Wurzel war MEMO §A „v1 runtime-tot" ohne Grep.“

Alter Wortlaut (W6-E3b 2026-11-30): Ende der Beschreibung „… Schutz-Layer explizit klären statt vorsorglich bauen. Konsolidiert 2026-05-22 (W-Disz-4a).“
Aus Name und Beschreibung hierher verschoben (W7-E2 2026-12-01, Ausnahme (a); der Regelteil trug diesen Inhalt nicht, die Zeilen versprachen mehr als die Datei sagt): Namensende „ + Konzept-Vorbau starr-vs-iterativ“ · Beschreibungsende „Plus Hans-Default-Stil flexibel-iterativ statt starr-vorsichtig — Schutz-Layer explizit klären statt vorsorglich bauen.“ Heute trägt der Kern diesen Grundsatz (`AGENTS.md` §„Streng in der Disziplin, nicht vorsichtig“, „Streng in der Disziplin, nicht vorsichtig“).
Abweichung in der Beschreibung (W7-E2 2026-12-01, Ausnahme (d), Zahl ohne Messweg): „Drift wächst exponentiell“ (nie gemessen) ersetzt durch „wächst von Runde zu Runde“.
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Zuschreibung, Ausnahme (ii)): „Hans hat das als Warnung formuliert — Wiederholung des Drift-Patterns ist Disziplin-Bruch.“ (die Wirkung, dass die Wiederholung Disziplin-Bruch ist, steht im Regelteil weiter).
Abgelöst am 2026-12-02 (W8), Grund: F2: die Rolle „Skeptiker“ ist abgeschafft (Commit `74d3c28cd8`: „Rolle ks-plan-skeptiker abgeschafft“; `git ls-files .opencode/agent .claude/agents | grep -ic skept` = 0); Codex bleibt als Fremd-CLI, die Prüfer-Rolle ist `.opencode/agent/ks-pruefer.md`; alter Wortlaut: „Bevor Router einen Codex/Skeptiker-/Sub-Brief schreibt, muss er das Konzept der aktiven Welle so durchdrungen haben, dass er Frage-Achsen aus dem Konzept selbst ableiten kann.“
Zusatz am 2026-12-02 (W8), Grund: F1: „Pflicht VOR jedem Pre-Welle-Brief“ ohne die Fälle ohne Konzept; die Brief-Regel nennt den Weg ohne Anker (Ablauf Punkt 1: „Ohne Anker sucht der Router im Bauplan und in den Memos; findet er nichts, entscheidet er sichtbar im Plan, ob eine Konzept-Welle vorgeschaltet wird“)
Abgelöst am 2026-12-02 (W8), Grund: F7: „→ Konzept-Lücke beim Router, nicht Code-Drift“ setzte eine Ursache als gegeben; die Datei belegt sie nicht (die Zeile davor sagt „wahrscheinlich“, die Herkunft nennt die Praxis „ungeprüft“), belegt ist nur die Zahl der Runden; die Gegenprobe steht in Punkt 3 (Konzept auf die Antwort durchsuchen); alter Wortlaut: „Wenn drei Pre-Welle-Runden in Folge „neue Architektur-Knoten" finden → Konzept-Lücke beim Router, nicht Code-Drift.“
