---
name: Pläne kompakt halten — keine Technik-Detailfluten
description: "Hans ist kein Techniker: Pläne vermitteln Grundprinzip und Fehlerfrüherkennung statt Code-Strukturen; Fragen am Ende nur bei echten Architektur-Knoten."
type: feedback
originSessionId: 40947767-eb20-4f38-b4f5-e6bdb168d620
lagen:
  - Bevor ein Bau-Plan an Hans geht
bindung: P2
maschinell geprüft: ""
---
Hans will aus einem Plan das Grundprinzip und die Stellen verstehen, an denen früh Fehler erkennbar wären — nicht mehr. Lange Detailpläne mit Datei-für-Datei-Breakdown, 7-stufigen Abhängigkeitsketten, Tabellen mit UI-Vollständigkeits-Checkmarks und Risiko-Sektionen fressen massiv Context-Window und lesen sich wie Spec-Docs.

**Why:** Hans muss das Grundprinzip verstehen, um Fehler früh zu erkennen; lange Detailpläne verschwenden zuviel Context-Window. Kombiniert mit feedback_autonomy_level.md: Mikroentscheidungen trifft Claude selbst, Fragen am Ende des Plans nur bei echten Architektur-Knoten.

**How to apply:**
- Plan in 3-6 Sätzen oder 5-10 Bullets (⚠ BAUCH: Richtwerte ohne Messweg): Was baue ich, in welcher Reihenfolge, worauf soll Hans beim Zwischentest achten.
- Abhängigkeitsanalyse intern denken, nicht als eigene Sektion rausgeben. Nur erwähnen wenn sie Hans-relevant ist (z.B. "Der Aufrufer greift auf Schnittstelle N zu — die baue ich zuerst"). Das gilt für den Plan-Text an Hans (Ebene A); die Pflicht des Kerns, vor jeder Änderung betroffene Dateien und Abhängigkeiten zu nennen (`AGENTS.md` §„Arbeitsmodus“), bleibt und steht im Plan-Doc unter „berührte Dateien“ (`regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_ablauf_2026-11-15_ticket-1978.md:25`).
- Keine Fragen am Plan-Ende zu Mikroentscheidungen (Legacy-Endpoint erweitern vs. neuer Endpoint, Namenswahl, Slot-Formatierung). Claude entscheidet nachhaltig und sauber.
- Test-Empfehlung nur als kurzer Fließtext oder 3-5 Bullets, nicht als nummerierte 9-Schritt-Anleitung.
- Risiken/offene Punkte nur erwähnen wenn echte Weggabelung. Sonst im Bau auffangen.
- Faustregel: wenn der Plan länger ist als die Zusammenfassung nach dem Bau, ist er zu lang.

**Herkunft (ungeprüfte Praxis, 2026-04-26):** (Datum: frühester Git-Beleg `006363a521` des Hans-Wortlauts, zugleich erste Aufnahme der Datei.) Umbau 2026-11-30: Hans-Wortlaut zum Why-Satz (W6-E3b 2026-11-30, aus dem Regelteil hierher verschoben): Hans hat wörtlich gesagt "ich bin kein Techniker — ich muss das Grundprinzip verstehen, um Fehler früh zu erkennen, aber das ist krasser Overkill und verschwendet zuviel von deinem context window."
W7-E1 2026-12-01, aus dem Regelteil hierher verschoben (Ausnahme (c), Produkt-Begriffe): „(z.B. "Frontend greift auf Backend-Endpoint N zu — den baue ich zuerst")“.
Zusatz am 2026-12-02 (W8), Grund: F1/K: „Abhängigkeitsanalyse … nicht als eigene Sektion rausgeben“ trug keinen Geltungsbereich, der Kern verlangt vor jeder Änderung „betroffene Dateien + Abhängigkeiten nennen“ (`AGENTS.md` §„Arbeitsmodus“), und das Plan-Doc trägt „berührte Dateien“ (`regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_ablauf_2026-11-15_ticket-1978.md:25`); der Satz gilt für den Plan-Text an Hans, ein Satz ist ergänzt, der alte bleibt wörtlich
