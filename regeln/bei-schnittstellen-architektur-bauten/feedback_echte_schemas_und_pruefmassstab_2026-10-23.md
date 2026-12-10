---
name: Echte Schemas vor dem Bau und begrenzter Prüf-Maßstab
description: Greift, sobald ein Bau die Aufrufe oder Eingaben eines fremden Werkzeugs (MCP-Server, API, Kommandozeile) liest, erkennt, prüft oder erzeugt — echte Eingabe-Schemas vor dem Bau belegen, die Probe am echten Aufrufweg vor der letzten Prüfrunde fahren, ein Prüf-NO-GO nur an realistischen Eingaben oder an einem benannten Schaden festmachen.
type: feedback
lagen:
  - Bei Schnittstellen-/Architektur-Bauten
  - Bei Skript- und Prüfer-Bau
bindung: P2
maschinell geprüft: ""
---

# Echte Schemas vor dem Bau und begrenzter Prüf-Maßstab

**Geltung und Auslöser.** Diese Regel gilt für jede Sitzung und für jedes Werkzeug. Sie greift, sobald ein Bau die Aufrufe oder Eingaben eines fremden Werkzeugs liest, erkennt, prüft oder erzeugt: ein MCP-Server, eine API, eine Kommandozeile.

## 1. Echte Formen vor dem Bau

Vor dem Plan-Abschluss, spätestens vor dem ersten Bau-Auftrag, werden die echten Eingabe-Schemas der beteiligten Werkzeuge geholt. Quellen sind die Werkzeug-Definition, wie der angeschlossene Server sie der Sitzung liefert, ein Schema-Abruf des Werkzeugs oder die Erste-Hand-Doku; wie die Doku recherchiert wird, steht in `regeln/bei-schnittstellen-architektur-bauten/feedback_recherche_first_bei_api_specs.md`.

Das Schema wird als Beleg-Datei abgelegt, mit Quelle und Datum. Jeder Bau- und Prüf-Auftrag verweist darauf. Feldnamen aus Plan-Text, Beispielen oder Erinnerung sind kein Beleg.

Positivtests benutzen nur belegte Formen, und ein Test hält die Pflichtfelder dieser Test-Eingaben gegen den Beleg fest. Negativtests dürfen bewusst vom Beleg abweichen; die Abweichung ist im Test benannt.

**Grund:** Teilen Code, Tests und Prüfer dieselbe erfundene Feldform, übersteht sie jede Prüfrunde — erst die Probe am echten Aufrufweg findet sie.

## 2. Probe am echten Konsumenten-Weg früh

Die Probe am installierten bzw. echten Aufrufweg, ohne Kosten, läuft vor der letzten Prüfrunde — nicht erst nach dem letzten GO. Was dabei durchgespielt werden muss, steht in `regeln/vor-jedem-bau-schritt-ueberhaupt/regel_session_start_ende_rehydrate_2026-11-15_ticket-1978.md`, „Benannte Lücken“ Punkt 4; hier steht allein der Zeitpunkt.

## 3. Begrenzter Prüf-Maßstab

Ein Prüf-Auftrag bindet ein NO-GO an realistische Eingaben — an das, was das Werkzeug oder der Assistent tatsächlich erzeugt — oder an einen benannten Schaden. Offene Fragen der Art „gibt es irgendeinen Text, der …“ sind bei Erkennern freier Sprache (Kommandozeile, Freitext) unzulässig.

**Grund:** Schreibweisen, die bei echter Arbeit nicht vorkommen, tragen keine weitere Prüfrunde: Ihr möglicher Schaden ist eine fehlende oder überflüssige Erinnerung oder das Lesen einer gewöhnlichen Projektdatei; Zugangsdaten-Dateien bleiben gesperrt.

## 4. Stopp-Punkt

Die Kern-Grenze bleibt unverändert: Halt (5) richtet sich nach dem Gewicht eines Einwands, nicht nach der Rundenzahl (`AGENTS.md`, Halte-Liste (5); `regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_dreizehn_regeln_2026-11-15_ticket-1978.md`, Regel 9): Ein gebundener Einwand geht nur an Hans, wenn er ein Ziel ändern würde oder Nicht-Rückholbares auslöst, jeden anderen entscheidet das Set. Dieser Abschnitt setzt einen **zusätzlichen, früheren** Prüfpunkt **innerhalb** dieser Grenze: Findet die zweite Runde in Folge eine neue Sonderform derselben Fehlerfamilie, prüft der Router vor der nächsten Überarbeitung den Maßstab gegen den Nutzen und benennt dabei eindeutig den Schaden, der gemeint ist — den realen Schaden, den die gefundene Sonderform im Betrieb anrichten würde. In jeder Halt-(5)-Vorlage, die aus einer solchen Fehlerfamilie entsteht, legt er Hans die Maßstab-Frage ausdrücklich mit Empfehlung vor, nicht nur „noch eine Runde?“. Kein Zweig dieses Abschnitts lässt einen Einwand, der ein Ziel ändern oder Nicht-Rückholbares auslösen würde, ohne Hans' Wort durch. Grundlage ist die Kern-Regel „Kein Prozess zum Selbstzweck“.

## Ausnahme

Hat ein Werkzeug kein abrufbares Schema, wird die Lücke im Plan benannt und mit der Probe am echten Weg geschlossen. Geraten wird nicht.

**Herkunft (ungeprüfte Praxis, 2026-10-23):** W-PO-37, Beleg `_archive/plan/protokolle/PROT_2026-10-23_set-r.md`.
- Zu „Grund" in Abschnitt 1 (Vorher-Wortlaut): In W-PO-37 überstand eine erfundene Feldform 14 Prüfrunden (R1–R14), weil Code, Tests und Prüfer dieselbe Annahme teilten — erst die Probe am installierten Plugin fand sie (`_archive/plan/protokolle/PROT_2026-10-23_set-r.md:44`).
- Zu „Grund" in Abschnitt 3 (Vorher-Wortlaut): In W-PO-37 fanden die Runden R5–R12 überwiegend Schreibweisen, die bei echter Arbeit nicht vorkommen. Ihr möglicher Schaden war eine fehlende oder überflüssige Erinnerung oder das Lesen einer gewöhnlichen Projektdatei — Zugangsdaten-Dateien blieben gesperrt, und weder Aufruf noch Ergebnis nahmen Schaden (Belege `_archive/plan/protokolle/PROT_2026-10-23_set-r.md:18-39`).
- Zu Abschnitt 4 (Vorher-Wortlaut der überholten Grenze): „Die Kern-Grenze bleibt unverändert: höchstens zwei Überarbeitungs-Runden, danach Halt nach der Kern-Halteliste (5) an Hans.“ und „Kein Zweig dieses Abschnitts erlaubt eine Runde über die Kern-Grenze ohne Hans' Wort.“ Seit der Kern-Fassung „die Rundenzahl entscheidet nie“ (`AGENTS.md`, Halte-Liste (5)) gilt die Gewichts-Grenze.
- Zu Abschnitt 2 (Verweis, W7-E2 2026-12-01, Ausnahme (c)): Der Vorher-Wortlaut „§8 Punkt 4“ zeigte auf einen Abschnitt, den die Zieldatei so nicht trägt; die Zieldatei führt Punkt 4 unter „Benannte Lücken“.
