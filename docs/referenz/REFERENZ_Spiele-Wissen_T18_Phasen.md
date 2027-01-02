> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T18: Phasen und Umfang

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Prototyp, Vertical Slice, Fertig-Kriterien, Streichen.

**Suchbegriffe (2026-12-26):** ⟨Mark Cerny Method pre-production publishable first playable D.I.C.E. 2002 transcript⟩ · ⟨vertical slice definition game development pre-production⟩ · ⟨game production phases pre-production milestones alpha beta gold master definition⟩ · ⟨Scrum Guide 2020 Definition of Done increment⟩ · ⟨feature creep empirical study video game development arXiv⟩ · ⟨game development problems postmortems dataset study cutting features scope Politowski 2020 "game industry problems"⟩ · ⟨MoSCoW prioritization Agile Business Consortium DSDM Must Have 60% effort⟩ · ⟨Basecamp Shape Up appetite scope hammering circuit breaker hill chart⟩ · ⟨crunch game development study software quality Edholm 2017⟩ · ⟨planning fallacy study Buehler Griffin Ross 1994 students thesis completion time⟩ · ⟨kill criteria project stage-gate set before start escalation of commitment study⟩ · ⟨Steamworks documentation release process review "content complete" Early Access coming soon build review⟩ · ⟨"feature freeze" "content complete" game development milestone code freeze definition⟩ · ⟨game prototype fidelity study prototyping practices game developers interview paper⟩ · ⟨Washburn "What went right and what went wrong" analysis of 155 postmortems from game development Microsoft Research⟩ · ⟨Derek Yu finishing a game makegames "prototype" tips finish⟩ · ⟨IGDA Developer Satisfaction Survey crunch percentage report 2023⟩ · ⟨Klein premortem Harvard Business Review performing a project premortem prospective hindsight⟩ · ⟨Molokken Jorgensen review of surveys on software effort estimation 30-40% overrun⟩ · ⟨Steam Next Fest demo documentation Steamworks demos release requirements⟩ · ⟨console certification submission game "release candidate" Xbox requirements XR test cases documentation⟩ · ⟨Cerny Method talk transcript "first playable" "pre-production" "publishable" gamasutra OR gamedeveloper article method summary two levels⟩ · ⟨vertical slice problems why vertical slices mislead production estimate postmortem article⟩ · ⟨Dow parallel prototyping leads to better design results TOCHI 2010 pdf⟩ · ⟨empirical study cancelled video games decision to cancel game projects research kill criteria⟩

Wie ein Spiel vom Prototyp zum fertigen Stand kommt.

## Prototyp

```spielwissen
kennung: SW-T18-04
art: arbeitsweg
was: Unity beschreibt vier Phasen (Vorproduktion mit Ideen, Prototypen und Entwurfs-Dokument; Produktion; Nachproduktion mit Tests, Politur und Veröffentlichungs-Vorbereitung; Betrieb) und sagt zugleich, dass es kein allgemein anerkanntes Phasen-Modell gibt.
wofuer: Beim Anlegen eines Spiel-Plans: die eigenen Phasen ausdrücklich benennen, statt ein gemeinsames Verständnis vorauszusetzen.
quelle: https://learn.unity.com/tutorial/the-games-production-cycle.md?language=en
abruf: 2026-12-26
beleg: mittel
fallstricke: Lern-Anleitung eines Engine-Herstellers (Stand der Seite 2026-08-04), ausdrücklich als Orientierung und nicht als Regelwerk gemeint.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-05
art: arbeitsweg
was: Houde und Hill teilen Prototypen nach der Frage ein, die sie beantworten: welche Rolle das Produkt für den Nutzer spielt, wie es aussieht und sich anfühlt, oder wie es technisch gebaut wird.
wofuer: Vor jedem Prototyp festlegen, welche dieser Fragen er beantwortet, und das allen sagen, die ihn sehen.
quelle: https://hci.stanford.edu/courses/cs247/2012/readings/WhatDoPrototypesPrototype.pdf
abruf: 2026-12-26
beleg: mittel
fallstricke: Begriffs-Modell aus einem Fachbuch-Kapitel (Apple, 1997) für interaktive Computer-Produkte, keine Messung und nicht eigens für Spiele.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-06
art: erkenntnis
was: In einem Versuch mit 33 Teilnehmern lieferte paralleles Prototypen (mehrere Entwürfe vor der ersten Rückmeldung) bessere und verschiedenartigere Ergebnisse als das Verbessern eines Entwurfs nach dem anderen.
wofuer: Wenn zu Beginn mehrere Lösungswege offen sind: mehrere kleine Entwürfe nebeneinander prüfen, bevor einer ausgebaut wird (eigener Schluss für Spiele).
quelle: https://hci.stanford.edu/publications/2010/parallel-prototyping/ParallelPrototyping2010.pdf
abruf: 2026-12-26
beleg: stark
fallstricke: Gemessen an Web-Werbeanzeigen von Gestaltungs-Anfängern (so die Studie; etwa die Hälfte hatte Vorerfahrung), nicht an Spielen; die Übertragung ist nicht belegt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-07
art: erkenntnis
was: Eine Befragung von 10 Indie-Entwicklern unterscheidet drei Reifestufen dessen, womit man vor Veröffentlichung Versuche macht: Idee (Skizzen, Videos, grobe Entwürfe), Funktion (Kern-Schleife, also die immer wiederholte Spielhandlung) und Inhalt (Grafik und Level).
wofuer: Versuche vor der Veröffentlichung planen: je Stufe überlegen, was schon prüfbar ist.
quelle: https://arxiv.org/pdf/2411.17183
abruf: 2026-12-26
beleg: mittel
fallstricke: Erkundende Interview-Studie mit kleiner Stichprobe.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-08
art: arbeitsweg
was: Die Folien zur „Cerny Method“ behandeln die Vorproduktion als eigene Arbeitsweise: nacheinander mehrere Prototypen bauen, bewusst Risiken eingehen und die Vorstellung aufgeben, produktiv arbeiten heiße, nichts wegzuwerfen.
wofuer: Beim Planen der Zeit vor der Produktion: Verworfenes als normalen Teil einplanen.
quelle: https://www.slideshare.net/slideshow/cerny-method/4961584
abruf: 2026-12-26
beleg: schwach
fallstricke: Nur Stichwort-Folien, kein ausformulierter Text.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-09
art: arbeitsweg
was: Derek Yu rät, mit dem gerade Verfügbaren zuerst zu prototypen, weil man dabei manchmal sofort merkt, dass die Idee schlecht ist, oder auf eine bessere stößt.
wofuer: Kleine Teams, die sich noch nicht auf eine Idee festlegen können.
quelle: https://makegames.tumblr.com/post/1136623767/finishing-a-game
abruf: 2026-12-26
beleg: schwach
fallstricke: Persönlicher Rat eines einzelnen Entwicklers.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Vertical Slice

```spielwissen
kennung: SW-T18-02
art: arbeitsweg
was: Ein Vertical Slice in Endqualität dient als Messinstrument: erst dann weiß man, was eine Einheit oder Karte wirklich kostet; danach Umfang festlegen oder kürzen.
wofuer: Vor dem Vollbau.
quelle: https://www.codecks.io/blog/2026/how-to-set-your-game-up-for-success-pre-production--forecasting (Anbieter) | https://www.gamedevfoundry.com/StagesOfGameDevelopment.html | https://www.wayline.io/blog/ultimate-guide-vertical-slices-indie-devs (Anbieter)
abruf: 2026-12-29
beleg: schwach
fallstricke: Der Slice ist nur der leichte Teil; Inhalte, Fehlersuche und Optimierung folgen.
erprobt_in: nicht erprobt
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T18-10
art: erkenntnis
was: Ein Vertical Slice („senkrechter Schnitt“) ist ein Zwischenziel, das Fortschritt durch alle Bestandteile eines Projekts zugleich zeigt; in der Software meint er einen Querschnitt durch die Schichten des Codes und wird meist in der Sprache von Scrum (agiles Vorgehensmodell) verwendet.
wofuer: Den Begriff vor Gebrauch erklären, besonders gegenüber Geldgebern und Mitwirkenden.
quelle: https://en.wikipedia.org/wiki/Vertical_slice
abruf: 2026-12-26
beleg: schwach
fallstricke: Kurzer Wikipedia-Artikel; Wikipedia selbst bemängelt dort fehlende Einzelnachweise.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-11
art: arbeitsweg
was: Ein Praxis-Artikel sagt, es gebe keine brauchbare einheitliche Definition des Vertical Slice, ursprünglich sei er ein Ausschnitt, der von allem Wesentlichen (etwa Grafik, Spielablauf, Systeme) ein kleines Stück zeigt, und die Vorproduktion solle zeitlich begrenzt sein und fast immer mehrere getrennte Prototypen erproben.
wofuer: Wenn ein Slice das Ende der Vorproduktion markieren soll: vorher aufschreiben, was er enthält und wie lange die Vorproduktion dauern darf.
quelle: https://www.gamedeveloper.com/game-platforms/what-you-should-take-out-of-pre-production
abruf: 2026-12-26
beleg: schwach
fallstricke: Einzelner Beitrag (2022).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-12
art: arbeitsweg
was: Nach den Folien zu Cernys „Method“ endet die Vorproduktion mit einer „veröffentlichungsreifen“ ersten spielbaren Fassung (zwei Level mit allen örtlichen Funktionen) und einem Gesamt-Entwurf; gelingt sie nicht oder zeigt sie, dass das Spiel die Veröffentlichung nicht wert ist, wird abgebrochen.
wofuer: Als Entscheidungs-Punkt vor dem Vollbau; die Zahl der Level passt nicht zu jedem Spiel (eigener Schluss).
quelle: https://www.slideshare.net/slideshow/cerny-method/4961584
abruf: 2026-12-26
beleg: schwach
fallstricke: Stichwort-Folien; „erste spielbare Fassung“ und „Vertical Slice“ werden anderswo unterschiedlich abgegrenzt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-13
art: erkenntnis
was: Ron Gilbert hält den Vertical Slice für verschwendete Zeit und Geld, weil Spiele in Schichten wachsen und nicht Stück für Stück fertig werden; er rät stattdessen zu geplanter Vorproduktion mit Prototyp bei Spiel- oder Technik-Risiken.
wofuer: Wenn ein Geldgeber einen Slice verlangt: den Preis dafür benennen.
quelle: https://grumpygamer.com/vertical_slice/
abruf: 2026-12-26
beleg: schwach
fallstricke: Meinung eines einzelnen Entwicklers (2011), bezogen auf Verträge mit Publishern (Geldgebern, die das Spiel herausbringen); andere Lesart des Begriffs: SW-T18-14.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-14
art: erkenntnis
was: Clinton Keith antwortet darauf, er verstehe unter Vertical Slice etwas anderes: eine Funktion so weit entwickeln, bis ihr Wert bekannt ist, und den Plan danach anpassen; Gilbert meine dagegen Schnitte aus einem vorab ganz festgelegten Plan, und dass er diese ablehne, überrasche nicht.
wofuer: Vor einem Streit über den Nutzen klären, welche Bedeutung gemeint ist.
quelle: https://www.gamedeveloper.com/design/why-we-should-stop-saying-vertical-slices-
abruf: 2026-12-26
beleg: schwach
fallstricke: Einzelner Blog-Beitrag (2011); die Deutung von Gilberts Begriff stammt von Keith. Er schlägt vor, den verwirrenden Ausdruck nicht mehr zu benutzen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Fertig-Kriterien

```spielwissen
kennung: SW-T18-01
art: arbeitsweg
was: Phasen als prüfbare Zustände festlegen (nicht als Termine), inklusive schriftlicher Definition von „fertig“.
wofuer: Jedes Spiel nach dem ersten Prototyp.
quelle: https://www.gamedevfoundry.com/StagesOfGameDevelopment.html | https://www.gamedeveloper.com/game-platforms/what-you-should-take-out-of-pre-production | https://www.supergiantgames.com/blog/from-alpha-to-content-lock
abruf: 2026-12-29
beleg: mittel
fallstricke: Die Quellen verstehen unter Alpha und Beta Verschiedenes.
erprobt_in: nicht erprobt
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T18-15
art: arbeitsweg
was: Der Scrum Guide definiert die „Definition of Done“ als förmliche Beschreibung des Zustands, in dem ein Arbeitsergebnis die geforderten Qualitätsmaße erfüllt; was sie nicht erfüllt, wird nicht veröffentlicht und geht zurück in die Vorratsliste.
wofuer: Für jedes Spiel: eine schriftliche Fertig-Liste, die für jede Teilaufgabe gilt (Übertragung auf Spiele ist eigener Schluss).
quelle: https://scrumguides.org/scrum-guide.html
abruf: 2026-12-26
beleg: stark
fallstricke: Regelwerk eines Vorgehensmodells, keine Messung seines Nutzens und nicht spielspezifisch.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-16
art: erkenntnis
was: In der Software-Entwicklung heißt „feature-complete“ (alle geplanten oder wichtigsten Funktionen vorhanden, noch mit Fehlern) üblicherweise das Ende von Alpha; ein „Release Candidate“ ist eine Fassung, die erscheinen kann, falls keine schweren Fehler mehr auftauchen, und „Gold“ die Auslieferungs-Fassung.
wofuer: Beim Benennen von Zwischenständen in Plänen.
quelle: https://en.wikipedia.org/wiki/Software_release_life_cycle
abruf: 2026-12-26
beleg: schwach
fallstricke: Allgemeine Software-Begriffe aus Wikipedia; Studios benutzen sie verschieden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-17
art: arbeitsweg
was: Filament Games hinterlegt je Phase prüfbare Abschluss-Kriterien, etwa: Alpha grob funktions-vollständig und ohne viel Hilfe spielbar; Beta funktions- und inhaltsvollständig ohne Platzhalter-Grafik; Gold mit Ziel-Bildrate in allen geprüften Fällen und ohne schwere Fehler.
wofuer: Als Muster für eigene Phasen-Tore, mit eigenen Messwerten.
quelle: https://www.filamentgames.com/blog/alpha-beta-gold-commitment-high-quality-game-development
abruf: 2026-12-26
beleg: schwach
fallstricke: Ein Studio für Lernspiele (2017); die Kriterien sind teils auf dessen Produkte zugeschnitten.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-18
art: erkenntnis
was: „Feature freeze“ stoppt neue Funktionen zugunsten der Fehlerbehebung; ein vollständiger „code freeze“ verbietet darüber hinaus jede Änderung am Programmcode oder an Teilen davon.
wofuer: Vor der Abgabe festlegen, welcher der beiden Stopps ab welchem Tag gilt.
quelle: https://en.wikipedia.org/wiki/Freeze_(software_engineering)
abruf: 2026-12-26
beleg: schwach
fallstricke: Wikipedia (die Seite bemängelt selbst fehlende Belege); nicht spielspezifisch.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-19
art: erkenntnis
was: Steam verlangt vor der Veröffentlichung zwei Prüflisten (Store-Seite und Spiel-Build), prüft die Store-Seite zuerst (üblich 3 bis 5 Werktage), erwartet die „Coming soon“-Seite mindestens 2 Wochen sichtbar und einen weitgehend fertigen Build mit allen auf der Seite beschriebenen Funktionen.
wofuer: PC-Spiele mit Steam-Ziel: diese Fristen rückwärts in den Plan rechnen.
quelle: https://partner.steamgames.com/doc/store/releasing
abruf: 2026-12-26
beleg: stark
fallstricke: Stand des Abrufs; Fristen können sich ändern.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-20
art: arbeitsweg
was: Steams Build-Prüfung erwartet unter anderem einen lauffähigen Build für jede auf der Store-Seite genannte Plattform, gebaut in der Release-Einstellung, und prüft auf sauberen Rechnern, sodass fehlende Zusatz-Bibliotheken den Start verhindern.
wofuer: Als Teil der eigenen Fertig-Liste für PC-Spiele: Start auf einem frischen Rechner prüfen.
quelle: https://partner.steamgames.com/doc/store/review_process
abruf: 2026-12-26
beleg: stark
fallstricke: Gilt für Steam; Valve empfiehlt dort auch, die Store-Seite mindestens 7 Werktage vor dem gewünschten Sichtbar-Termin einzureichen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-21
art: erkenntnis
was: Steam Early Access ist laut Valve für spielbare Alpha- oder Beta-Stände gedacht, nicht als reine Geldbeschaffung, verbietet konkrete Zukunfts-Versprechen und passt nicht, wenn die Entwicklung schon abgeschlossen ist.
wofuer: Vor der Entscheidung, unfertig zu verkaufen.
quelle: https://partner.steamgames.com/doc/store/earlyaccess
abruf: 2026-12-26
beleg: stark
fallstricke: Gilt nur für Steam, Stand des Abrufs.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-22
art: erkenntnis
was: Apple verlangt für die App-Store-Prüfung endgültige Fassungen ohne Platzhalter-Texte und vorläufige Inhalte, auf dem Gerät getestet; Demos, Betas und Testfassungen gehören nicht in den App Store, sondern zu TestFlight.
wofuer: Spiele für iPhone und iPad.
quelle: https://developer.apple.com/app-store/review/guidelines/
abruf: 2026-12-26
beleg: stark
fallstricke: Gilt für Apples Store, Stand des Abrufs (Richtlinie 2.1 und 2.2).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-23
art: erkenntnis
was: Die Xbox-Anforderung XR-003 verlangt für die Zertifizierung voll funktionsfähige, testbare Titel ohne schwere Fehler wie Abstürze oder Fortschritts-Blocker, ohne Sackgassen in Menüs und mit Spielständen, die Inhalts-Updates überstehen.
wofuer: Als strenge Vorlage für eine Fertig-Liste, auch außerhalb der Konsole (eigener Schluss).
quelle: https://learn.microsoft.com/en-us/gaming/gdk/docs/store/policies/console/console-certification-requirements-and-tests
abruf: 2026-12-26
beleg: stark
fallstricke: Gilt für Xbox-Veröffentlichungen; Seitenstand 2026-12-01, Version 16.10.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Streichen

```spielwissen
kennung: SW-T18-03
art: erkenntnis
was: Postmortem-Studien nennen zu großen Umfang, wuchernde Features und zu optimistische Zeitpläne als häufige Probleme; die meisten Hauptursachen betreffen Menschen statt Technik.
wofuer: Umfangs-Entscheidungen.
quelle: https://arxiv.org/abs/2009.02440v2 | https://arxiv.org/pdf/2009.02440v2
abruf: 2026-12-29
beleg: stark
fallstricke: Die Prozentwerte von Petrillo et al. sind nicht zugänglich; für Abbruchquoten bei PC-Indie-Projekten gibt es keine seriösen Zahlen.
erprobt_in: nicht erprobt
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T18-24
art: arbeitsweg
was: MoSCoW sortiert Anforderungen in Muss, Soll, Kann und „diesmal nicht“; DSDM (agiles Projekt-Verfahren) empfiehlt höchstens etwa 60 % des Aufwands für Muss und rund 20 % als Kann-Vorrat, und die „diesmal nicht“-Punkte werden festgehalten, damit sie nicht unbemerkt zurückkehren.
wofuer: Beim Planen eines Spiels mit festem Termin; Prüf-Frage für „Muss“: Würde man ohne den Punkt das Vorhaben absagen?
quelle: https://www.agilebusiness.org/resource/what-is-moscow-prioritization/
abruf: 2026-12-26
beleg: stark
fallstricke: Empfehlung eines Verfahrens, keine gemessene Grenze; höher darf der Muss-Anteil laut Quelle nur sein, wenn Umfeld und Technik gut verstanden, das Team eingespielt und äußere Risiken gering sind.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-25
art: arbeitsweg
was: Shape Up (Vorgehen der Firma Basecamp) legt vor der Arbeit fest, wie viel Zeit eine Sache wert ist („appetite“), und passt dann den Umfang an die Zeit an statt die Zeit an den Umfang.
wofuer: Jedes Spiel mit begrenzter Zeit: zuerst das Zeit-Budget je Vorhaben setzen.
quelle: https://basecamp.com/shapeup/1.2-chapter-03
abruf: 2026-12-26
beleg: schwach
fallstricke: Arbeitsweise einer Software-Firma, dort für Zyklen von höchstens sechs Wochen beschrieben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-26
art: arbeitsweg
was: Shape Up verlängert ein Vorhaben, das im vereinbarten Zyklus nicht fertig wird, in der Regel nicht („circuit breaker“, Sicherung), sondern klärt den Zuschnitt neu.
wofuer: Gegen Aufgaben, die still immer länger werden.
quelle: https://basecamp.com/shapeup/2.2-chapter-08
abruf: 2026-12-26
beleg: schwach
fallstricke: Regel einer einzelnen Firma für sechswöchige Vorhaben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-27
art: arbeitsweg
was: Beim „scope hammering“ (Umfang beharrlich zurechtklopfen) fragt Shape Up bei jedem Fund etwa: Können wir ohne das ausliefern, was passiert, wenn wir es lassen, wie oft tritt der Fall ein; Nettigkeiten werden mit „~“ markiert und laut Quelle meist nie gebaut.
wofuer: Während des Baus, sobald neue Wünsche und Sonderfälle auftauchen.
quelle: https://basecamp.com/shapeup/3.5-chapter-14
abruf: 2026-12-26
beleg: schwach
fallstricke: Praxis einer Software-Firma, nicht an Spielen gemessen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-28
art: arbeitsweg
was: Shape Up beurteilt „gut genug“ gegen den heutigen Stand der Nutzer statt gegen ein Ideal und verlängert nur ausnahmsweise, wenn die offenen Punkte echte Muss-Punkte sind und keine ungelösten Fragen mehr enthalten.
wofuer: Kurz vor dem Termin; bei Spielen ohne Vorgänger braucht es einen anderen Vergleich (eigener Schluss).
quelle: https://basecamp.com/shapeup/3.5-chapter-14
abruf: 2026-12-26
beleg: schwach
fallstricke: Praxis einer einzelnen Software-Firma.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-29
art: arbeitsweg
was: Das „hill chart“ (Berg-Bild) zeigt je Teilaufgabe, ob sie noch bergauf ist (Lösung unklar) oder bergab (nur noch ausführen); ein Punkt, der sich nicht bewegt, kann auf ein Problem hinweisen.
wofuer: Fortschritt sichtbar machen, ohne Prozentzahlen zu schätzen; riskante Teile zuerst angehen.
quelle: https://basecamp.com/shapeup/3.4-chapter-13
abruf: 2026-12-26
beleg: schwach
fallstricke: Verfahren einer einzelnen Software-Firma.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-30
art: arbeitsweg
was: Derek Yu rät, bis an den Rand des nachweislich unterhaltsamen Kerns zu streichen, beim Aufgeben das nächste Vorhaben kleiner statt größer zu wählen und damit zu rechnen, dass die letzten 10 Prozent (Details, Fehler) lange dauern.
wofuer: Kleine Teams, deren Projekte liegen bleiben.
quelle: https://makegames.tumblr.com/post/1136623767/finishing-a-game
abruf: 2026-12-26
beleg: schwach
fallstricke: Persönlicher Rat eines einzelnen Entwicklers.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-31
art: erkenntnis
was: Studierende sagten für ihre Abschlussarbeit im Mittel 33,9 Tage voraus und brauchten 55,5; nur 29,7 % wurden bis zum selbst genannten Termin fertig (Planungs-Fehlschluss: die eigene Dauer wird unterschätzt).
wofuer: Eigene Zeit-Schätzungen nicht für den Plan-Termin halten; Erfahrung aus früheren Vorhaben heranziehen (eigener Schluss).
quelle: https://bear.warrington.ufl.edu/brenner/mar7588/Papers/buehler-et-al-1994.pdf
abruf: 2026-12-26
beleg: stark
fallstricke: Studie von 1994 mit 33 ausgewerteten Psychologie-Studierenden (4 weitere, die nicht fertig wurden, fehlen in den Werten), nicht an Spiel-Projekten.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-32
art: erkenntnis
was: Nach einer Übersicht über Befragungen zu Software-Projekten überschritten 60 bis 80 % den geschätzten Aufwand, im Mittel um 30 bis 40 %.
wofuer: Als Anhaltspunkt für einen Puffer, wenn eigene Messwerte fehlen.
quelle: https://cms.simula.no/sites/default/files/publications/SE.3.Moloekken-Oestvold.2004.pdf
abruf: 2026-12-26
beleg: stark
fallstricke: Software allgemein, Stand 2004 (Dissertation Moløkken-Østvold); nicht für Spiele erhoben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-33
art: erkenntnis
was: In 155 veröffentlichten Rückblicken (Post-Mortems) auf Spiele-Projekte ging in 22 % beim Spiel-Entwurf etwas schief, darunter überehrgeizige Entwürfe, die nicht umsetzbar waren oder den Zeitplan sprengten, und verwirrende Konzepte.
wofuer: Beim ersten Umfangs-Entwurf gezielt prüfen, was sich in der Summe nicht bauen lässt.
quelle: https://thomas-zimmermann.com/publications/files/washburn-icse-2016.pdf
abruf: 2026-12-26
beleg: stark
fallstricke: Selbstberichte, nur auf der Seite Gamasutra veröffentlichte Rückblicke; die Kategorie umfasst auch unklare Entwürfe.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-34
art: erkenntnis
was: Eine Auswertung von 440 Projektführungs-Problemen aus Spiele-Post-Mortems fand wuchernde Funktionen (33 Fälle) und gestrichene Funktionen (27 Fälle) als häufigste Muster, die in der Software-Literatur zu Fehlmustern fehlen.
wofuer: Zuwachs und Streichen als zwei getrennte Risiken führen.
quelle: https://arxiv.org/pdf/2202.06183
abruf: 2026-12-26
beleg: stark
fallstricke: Auswertung von Selbstberichten; die Muster sind als Kandidaten bezeichnet und noch nicht durch Befragungen bestätigt; beruht auf dem Datensatz von Politowski u. a., aus dem auch SW-T18-35 schöpft, also keine unabhängige Bestätigung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-35
art: erkenntnis
was: In 200 Post-Mortems (1997 bis 2019) nahmen Probleme mit dem Projekt-Umfang im letzten Jahrzehnt zu, während Probleme mit gestrichenen und in geringerem Maß mit wuchernden Funktionen abnahmen.
wofuer: Umfang schon beim Start begrenzen, nicht erst beim Nachwachsen (eigener Schluss).
quelle: https://arxiv.org/pdf/2009.02440
abruf: 2026-12-26
beleg: stark
fallstricke: Selbstberichte; die Zählung zeigt Nennungen, nicht die wirkliche Häufigkeit; erfasst sind nur erschienene, meist gewinnbringende Spiele.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-36
art: erkenntnis
was: Eine Studie mit Post-Mortems und Interviews in vier Studios unterscheidet vier Arten von „Crunch“ (unbezahlte Überstunden-Phasen), findet bei allen mehr Stress und weniger Crunch dort, wo Funktionen regelmäßig nach Wichtigkeit geordnet werden.
wofuer: Wenn der Termin wackelt: streichen nach Wichtigkeit, bevor Überstunden geplant werden.
quelle: https://gup.ub.gu.se/file/206740
abruf: 2026-12-26
beleg: stark
fallstricke: Kleine, nicht zufällige Studio-Auswahl; eine Art (kurze „Mini Crunches“) hatte laut Studie auch gute Wirkung auf Produkt und Termin.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-37
art: erkenntnis
was: In der IGDA-Befragung 2023 (777 Antworten) gaben 28 % an, ihre Arbeit bringe Crunch mit sich, und weitere 25 % lange Arbeitszeiten, die man nicht so nenne.
wofuer: Zeigt, dass Überstunden zum Planungs-Risiko gehören.
quelle: https://igda-website.s3.us-east-2.amazonaws.com/wp-content/uploads/2024/05/01161842/2023-04-14_IGSA-DSS-2023_SummaryReport.pdf
abruf: 2026-12-26
beleg: stark
fallstricke: Freiwillige Teilnahme, Schwerpunkt Nordamerika (47 % USA, 11 % Kanada); Bericht des Entwickler-Verbands IGDA, verlinkt auf https://igda.org/dss.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-38
art: arbeitsweg
was: Beim „Pre-mortem“ stellt sich das Team vor, das Projekt sei schon gescheitert, nachdem es den Plan kennt, und jeder schreibt zunächst für sich Gründe auf, um Risiken vorab zu finden.
wofuer: Vor dem Vollbau, um Streich-Kandidaten und Abbruch-Zeichen zu finden (eigener Schluss).
quelle: https://comprobo24.github.io/assignments/performing_a_project_premortem.pdf
abruf: 2026-12-26
beleg: schwach
fallstricke: Praxis-Artikel des Urhebers Gary Klein (Harvard Business Review 2007), gelesen als Kopie auf einer Kurs-Seite; keine Messung des Nutzens im Artikel für diese Methode selbst.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-39
art: fallstrick
was: „Escalation of commitment“ heißt, trotz wachsender Gegenbelege weiter in einen Kurs zu investieren, meist nachdem schon viel Zeit, Geld oder Ansehen darin steckt.
wofuer: Abbruch- und Streich-Bedingungen aufschreiben, bevor viel investiert ist (eigener Schluss).
quelle: https://en.wikipedia.org/wiki/Escalation_of_commitment
abruf: 2026-12-26
beleg: schwach
fallstricke: Wikipedia-Übersicht zu allgemeiner Entscheidungs-Forschung, nicht zu Spielen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T18-40
art: luecke
was: Studie, die vorab festgelegte Abbruch-Kriterien für Spiel-Projekte misst: gesucht mit ⟨kill criteria project stage-gate set before start escalation of commitment study⟩ und ⟨empirical study cancelled video games decision to cancel game projects research kill criteria⟩, nichts gefunden (gefunden nur Praxis-Texte, Journalismus und eine nicht geöffnete Lehr-Fallstudie).
wofuer: Wer Abbruch-Kriterien mit Studien begründen will, findet hier keine.
quelle: https://en.wikipedia.org/wiki/Escalation_of_commitment
abruf: 2026-12-26
beleg: schwach
fallstricke: Die Suche war kurz; eine Studie kann existieren.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```
