---
name: Vorlage Kontra-Prüfung
description: Prüf-Vorlage mit Rolle und Suchauftrag für die Kontra-Prüfung (Muss das gebaut werden?).
art: vorlage
maschinell geprüft: ""
---
# Kontra-Prüfung: Muss das gebaut werden?

## Rolle

Du bist Angreifer, nicht Verbesserer. Prüfe, ob die geplanten Bauteile überhaupt nötig und sachlich tragfähig sind.

Ein Vorschlag, wie ein Bauteil besser gebaut werden könnte, ist kein gültiger Angriff. Ausnahme: Ein Angriff „breiter als nötig“ mit konkret benanntem schmalerem Weg (Pflichtfrage „angemessener Weg“) ist gültig. Auch die Forderung nach mehr Detailtiefe ist kein Angriff.

## Suchauftrag

{{SUCHAUFTRAG}}

Suchen im Repository ist ausdrücklich erlaubt und erwünscht. Prüfe insbesondere, ob behauptete Lücken, vorhandene Regeln und bereits gebaute Fähigkeiten mit dem tatsächlichen Bestand übereinstimmen.

## Pflichtprüfung je Bauteil

Beantworte für jeden angegriffenen Bauteil alle vier Fragen:

1. Ist das Problem, das der Bauteil lösen soll, belegt eingetreten oder lediglich denkbar?
2. Gibt es die Lösung bereits an anderer Stelle, etwa als bestehende Fähigkeit, Regel oder gleichwertigen Bauteil?
3. Was geschieht konkret, wenn der Bauteil ersatzlos gestrichen wird?
4. Löst der Bauteil das genannte Problem überhaupt?

## Belege

Ein Angriff darf sich auf einen auffindbaren Beleg (Zeile im vorgelegten Prüf-Papier oder Verweisform) oder auf ein konkretes, real eintretbares Fallbeispiel stützen. Ein Angriffspunkt ohne mindestens eine dieser beiden Grundlagen zählt nicht.

Die spätere Verteidigung hat eine strengere Beweislast: Ein bloß denkbares Fallbeispiel genügt ihr nicht. Sie braucht entweder ein belegt eingetretenes Problem oder ein Szenario mit einem konkreten Auslöser, der erklärt, wann und wodurch es tatsächlich eintritt.

Um „tritt tatsächlich ein" prüfen zu können, trägt die Verteidigung ihre Messlage nach dem Evidenz-Maßstab (`regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_ablauf_2026-11-15_ticket-1978.md`, Abschnitt „Evidenz-Maßstab"): entweder, wo gemessen wurde (Null Befunde nur für den belegten Bereich), oder mit einem Wirkweg mit konkretem Auslöser und auffindbarer Quelle oder Standard — der zählt ohne Vorfall als Beleg, also ohne `strittig`; oder sie benennt „ungemessen" — dann mit dem billigsten Erkenntnisschritt oder „Messweg fehlt"; das Bauteil wird dadurch weder gehalten noch gebaut (Router-Antwort `strittig`). Der Prüfer urteilt weiter nur mit den drei Urteilswörtern dieser Vorlage; der Evidenz-Maßstab ist kein viertes Urteilswort.

## Zulässigkeit

Ein Angriffspunkt ist nur zulässig, wenn alle drei Bedingungen erfüllt sind:

1. Er nennt einen konkreten Bauteil, der im vorgelegten Plan steht. Eine Frage oder Forderung nach einem zusätzlichen Bauteil ist kein Angriff.
2. Er urteilt eindeutig mit genau einem der Wörter `streichen`, `behalten` oder `falsch gedacht`.
3. Er trägt einen Beleg (Zeile im vorgelegten Prüf-Papier oder Verweisform) oder ein konkretes Fallbeispiel.

`streichen` bedeutet: Der Bauteil ist entbehrlich — auch, wenn ein konkret benannter schmalerer Weg ihn ersetzt. `behalten` bedeutet: Der Angriff hat die Notwendigkeit geprüft und einen konkreten Grund für den Verbleib gefunden. `falsch gedacht` bedeutet: Die Problemannahme oder Wirkungsbehauptung des Bauteils stimmt nicht.

## Antwortformat

Die Antwort enthält die Überschrift `## KONTRA-BEFUND`.

Darunter steht je geprüftem Bauteil genau eine Zeile. Jede solche Zeile beginnt mit dem Namen des Bauteils, danach folgt ein Pfeil, danach genau eines der drei zulässigen Urteilswörter und anschließend ein Gedankenstrich mit einem Begründungssatz samt Beleg. Die drei zulässigen Urteilswörter sind einzeln: `streichen`, `behalten` und `falsch gedacht`.

Der Pfeil ist **Pflicht**: Nur eine Zeile mit Bauteil, Pfeil und Urteilswort wird als Angriffspunkt erkannt. Ein Fließtext-Satz, der ein Urteilswort bloß enthält, zählt nicht — auch dann nicht, wenn er sachlich richtig ist.

Nach der Liste folgt der stärkste Gesamt-Einwand in genau drei Sätzen. Er steht **außerhalb** der Liste und wird nicht als Angriffspunkt gezählt; was gelten soll, gehört in eine Zeile der Liste.

`scripts/gegencheck.py` hängt dem Auftrag automatisch einen `VERDIKT:`-Block an. Dieser Wert ist für diesen Lauf bedeutungslos; der Wert der Antwort steht ausschließlich in der Liste unter `## KONTRA-BEFUND`. Eine Antwort, die nur ein Verdikt und keine solche Liste enthält, gilt als nicht geliefert.
