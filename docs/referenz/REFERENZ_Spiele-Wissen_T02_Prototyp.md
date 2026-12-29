> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T02: Prototyp- und Minispiel-Weg

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Starter-Vorlagen, Game-Jam-Praxis, Pilot vor Vollbau, Wegwerf-Regeln.

**Suchbegriffe (2026-12-26):** ⟨official game starter template Phaser create-game Vite Godot Unity Unreal templates⟩ · ⟨Ludum Dare rules 72 hour compo jam rules⟩ · ⟨Global Game Jam rules 48 hours theme scope advice jammers⟩ · ⟨how to prototype a game in under 7 days Gamasutra Experimental Gameplay Project⟩ · ⟨game jam study completion rate submissions empirical research paper scope⟩ · ⟨throwaway vs evolutionary prototype prototype to production rewrite game development⟩ · ⟨paper prototype playtest greybox blockout level design book⟩ · ⟨playtesting with small sample how many playtesters game user research⟩ · ⟨GDC prototyping kill criteria cut prototype question each prototype answers one question⟩ · ⟨Unity Manual project templates; Unreal Engine templates reference; Godot demo projects official⟩ · ⟨Global Game Jam official site rules 48 hours license submit game jammer guide globalgamejam.org⟩ · ⟨spike solution throw away extreme programming; GOV.UK alpha phase prototypes throw away code⟩ · ⟨game jam postmortem research study scope development time participants Kultima Pirker empirical⟩ · ⟨RITE method rapid iterative testing and evaluation games Medlock Age of Empires tutorial⟩ · ⟨game studio kills prototypes timebox weeks prototyping process Supercell OR Valve OR "game developer" prototype cancel⟩ · ⟨gamedeveloper one-week prototype limit no extensions team how we prototype "one week" kill games indie⟩ · ⟨Supercell why we kill games prototype team decides blog⟩ · ⟨Vu Bezemer "An Empirical Study of the Characteristics of Popular Game Jams" arXiv pdf⟩ · ⟨Ludum Dare compo rules 2024 2025 "source code" "created during" ldjam.com rules⟩ · ⟨docs.unity.com Unity Hub templates overview Core Sample Learning templates⟩ · ⟨game jam percentage of participants who submit a game study data itch.io joined vs submissions analysis⟩

Wie man schnell und billig etwas Spielbares baut, bevor groß gebaut wird.

## Starter-Vorlagen

```spielwissen
kennung: SW-T02-02
art: werkzeug
was: `npm create vite@latest` legt ein Browser-Projekt aus einer offiziellen Vorlage an (vanilla, vanilla-ts, vue, react, preact, lit, svelte, solid, qwik); `--no-interactive` ist möglich. Das Vorlagen-Paket `create-vite` hat eine eigene Versionsnummer neben `vite`; Version und Datum dieses Eintrags gelten für `create-vite`.
wofuer: Schneller Start einer Browser-Spielprobe.
version: 9.4.2
versionsdatum: 2026-12-21
lizenz: MIT
quelle: https://registry.npmjs.org/create-vite | https://vite.dev/guide
abruf: 2026-12-29
beleg: stark
fallstricke: Die Dauer „in Minuten“ ist nicht gemessen (⚠ BAUCH).
erprobt_in: nicht erprobt
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T02-04
art: werkzeug
was: `npm create @phaserjs/game@latest` (Paket `@phaserjs/create-game`, von Phaser Studio) bietet in einer Auswahl im Terminal offizielle Projekt-Vorlagen und drei Demo-Spiele an, laut README unter anderem mit Vue, React, Angular, Svelte und Vite als Bundler (Programm, das den Code zu auslieferbaren Dateien bündelt).
wofuer: Start einer 2D-Browser-Spielprobe mit Phaser.
version: 1.3.2
versionsdatum: 2026-04-21
lizenz: MIT
quelle: https://raw.githubusercontent.com/phaserjs/create-game/main/README.md | https://registry.npmjs.org/@phaserjs/create-game
abruf: 2026-12-26
beleg: stark
fallstricke: Das README beschreibt die Auswahl als Frage-und-Antwort-Ablauf; ein Lauf ohne Rückfragen ist dort nicht beschrieben. Nicht jede Kombination gibt es laut README in JavaScript und TypeScript.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-05
art: werkzeug
was: Die offizielle Phaser-Vorlage `template-vite-ts` (Phaser 4, Vite, TypeScript) bringt Entwicklungs-Server mit automatischem Neuladen und einen Produktions-Build mit; ihre Skripte senden laut README beim `dev`- und `build`-Lauf Vorlagen-Name, Lauf-Art und Phaser-Version an eine Domain von Phaser Studio.
wofuer: Schneller Start einer TypeScript-Spielprobe; vor dem Einsatz entscheiden, ob die Meldung nach außen erwünscht ist.
version: 1.4.0
versionsdatum: 2026-04-21
lizenz: MIT
quelle: https://raw.githubusercontent.com/phaserjs/template-vite-ts/main/README.md | https://github.com/phaserjs/template-vite-ts (package.json und Lizenz über die GitHub-API gelesen)
abruf: 2026-12-26
beleg: stark
fallstricke: Ohne Meldung laufen laut README `npm run dev-nolog` und `npm run build-nolog`. Keine GitHub-Releases; die Version ist die aus `package.json`, das Datum das des letzten Commits.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-06
art: werkzeug
was: Die offizielle Sammlung `godot-demo-projects` enthält je Ordner mit `project.godot` ein lauffähiges Demo-Projekt; Zweige passen zu den stabilen Godot-Versionen, die meisten Demos lassen sich auch im Browser ausprobieren.
wofuer: Nachsehen, wie Godot eine Sache löst, oder ein Demo als Ausgangspunkt einer Probe nehmen.
version: 4.7-6ad6167
versionsdatum: 2026-07-07
lizenz: MIT
quelle: https://raw.githubusercontent.com/godotengine/godot-demo-projects/master/README.md | https://github.com/godotengine/godot-demo-projects/releases
abruf: 2026-12-26
beleg: stark
fallstricke: Der Zweig `master` passt zur Entwicklungs-Version von Godot, nicht zur stabilen. Laut README läuft Godot im Browser langsamer als auf dem Gerät. Demos sind Beispiele, keine Spiel-Startvorlagen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-07
art: erkenntnis
was: Unity Hub teilt neue Projekte in drei Vorlagen-Gruppen: Core (allgemeine Starts für 2D, 3D, VR, AR, Mobil), Sample (fertige Szenen zum Zeigen von Abläufen) und Learning (Anleitungen); eigene Projekte lassen sich als Vorlage speichern.
wofuer: Start einer Unity-Probe; wiederkehrende eigene Grundeinstellungen als Vorlage ablegen.
quelle: https://docs.unity.com/en-us/hub/project-create.md | https://docs.unity.com/en-us/hub/templates.md
abruf: 2026-12-26
beleg: stark
fallstricke: Welche Vorlagen erscheinen, hängt laut Doku von der gewählten Editor-Version ab.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-08
art: erkenntnis
was: Unreal bringt Projekt-Vorlagen mit; die Spiele-Vorlagen (unter anderem Ich-Perspektive, Verfolger-Perspektive, Draufsicht, VR, Fahrzeug) bringen laut Doku wie die übrigen Vorlagen Funktionen mit, die ohne weitere Einrichtung laufen, viele davon eine steuerbare Figur, und je Gruppe gibt es eine leere Vorlage.
wofuer: Start einer Unreal-Probe, die sofort bedienbar sein soll.
quelle: https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-engine-templates-reference
abruf: 2026-12-26
beleg: stark
fallstricke: Stand der gelesenen Seite: Unreal Engine 5.9; die Liste kann je Version abweichen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-09
art: luecke
was: Eine offizielle Godot-Startvorlage für ein ganzes Spiel wurde in dieser Recherche nicht gefunden (nur Demo-Projekte, SW-T02-06): gesucht mit ⟨official game starter template Phaser create-game Vite Godot Unity Unreal templates⟩ ⟨Unity Manual project templates; Unreal Engine templates reference; Godot demo projects official⟩, ⟨Godot official project template 2D game starter godotengine templates asset library Godot Foundation platformer template⟩ und ⟨Godot 4.7 OR 4.6 release project manager templates Asset Store New Project official starter templates 2026⟩, nichts gefunden.
wofuer: Vor der Annahme, Godot liefere wie Unity oder Unreal Spiel-Vorlagen mit, selbst nachsehen.
quelle: https://raw.githubusercontent.com/godotengine/godot-demo-projects/master/README.md | https://docs.godotengine.org/en/stable/tutorials/editor/project_manager.html | https://store.godotengine.org/publisher/godot-foundation/
abruf: 2026-12-26
beleg: schwach
fallstricke: Nicht gefunden heißt nicht, dass es keine gibt; die Godot-Doku wurde nicht vollständig durchsucht. Laut Doku-Seite zum Projekt-Manager (Stand „stable“) lassen sich im Tab „Asset Library“ quelloffene Projekt-Vorlagen und Demos herunterladen; auf der Herausgeber-Seite der Godot Foundation im Asset Store war beim Abruf kein Eintrag als Vorlage bezeichnet.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Game-Jam-Praxis

```spielwissen
kennung: SW-T02-10
art: erkenntnis
was: Game Jams (Bau-Wettbewerbe mit fester Frist) haben feste Formate: Ludum Dare hat die Compo (eine Person, 48 Stunden, Quellcode wird geteilt) und den Jam (auch Teams, 72 Stunden), die Global Game Jam läuft 48 Stunden je Zeitzone mit einem vorgegebenen Thema.
wofuer: Eine Spielprobe in einen Jam legen oder dessen Frist als Zeitgrenze für eine eigene Probe übernehmen.
quelle: https://en.wikipedia.org/wiki/Ludum_Dare | https://ludumdare.com/resources/archive/rules-2017/ | https://en.wikipedia.org/wiki/Global_Game_Jam
abruf: 2026-12-26
beleg: mittel
fallstricke: Widerspruch zwischen Quellen: Die Regel-Seite von 2017 (als veraltet markiert) erlaubt vorhandenen Basis-Code, Wikipedia sagt, aller Code müsse im Wettbewerb entstehen. Laut Wikipedia ist Ludum Dare 64 (Oktober 2028) als letzter Termin angekündigt. Die offiziellen Seiten ludumdare.com/rules und globalgamejam.org ließen sich nicht öffnen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-11
art: erkenntnis
was: Bei großen Online-Jams auf itch.io reicht nur ein kleiner Teil der Angemeldeten etwas ein: Auf der ersten Seite der nach Teilnehmern sortierten Liste vergangener Jams lagen 48 beendete Jams bei 4 bis 33 Prozent Einreichungen je Anmeldung, Median 16 Prozent (eigene Rechnung).
wofuer: Jam-Teilnahme und Zeitplan realistisch ansetzen; Anmeldungen nicht mit fertigen Spielen verwechseln.
quelle: https://itch.io/jams/past/with-participants
abruf: 2026-12-26
beleg: mittel
fallstricke: Nur die 50 größten Einträge der Liste, ohne die zwei noch laufenden Bewertungen; eine Einreichung kann von einem Team mit mehreren Angemeldeten stammen, die Quote ist also keine Quote je Person. Anmeldezahlen ab 10.000 zeigt die Seite gerundet (etwa „37.4k“); Stand des Abrufs, die Liste ändert sich.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-12
art: arbeitsweg
was: Jam-Rat des Engine-Anbieters Defold: zuerst den Kern in einem Behelfs-Level prüfen, den Umfang nicht überschätzen, etwa zur Halbzeit einen ersten abgabefähigen Build erzeugen und wenige gute Level einem Dutzend kaputter vorziehen.
wofuer: Jede Probe mit fester Frist.
quelle: https://defold.com/2022/07/22/Big-list-of-game-jam-advice/
abruf: 2026-12-26
beleg: schwach
fallstricke: Anbieter-Blog (2022). Eine vorbereitete eigene Jam-Vorlage ist laut Quelle meist erlaubt, aber nicht in jedem Jam; Regeln vorher lesen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-13
art: arbeitsweg
was: Ein Team der Epic MegaJam (eine Woche) legte Stunden je Phase fest, ordnete die Merkmale nach Vorrang, baute zuerst die kleinste spielbare Fassung mit Platzhalter-Grafik, ließ sie von Freunden und Familie spielen und prüfte jedes Level gleich nach dem Bau.
wofuer: Ablaufplan für eine Probe von wenigen Tagen.
quelle: https://www.gamedeveloper.com/design/how-to-make-a-game-in-one-week-epic-megajam-learnings
abruf: 2026-12-26
beleg: schwach
fallstricke: Erfahrung eines Teams (2015). Tester mussten laut Bericht daran erinnert werden, nur das Spielen und nicht das Aussehen zu bewerten.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-14
art: arbeitsweg
was: Jam-Rat eines mehrfachen Global-Game-Jam-Teilnehmers: zu jedem geplanten Spieltest einen Build bereithalten, auch wenn nur die Figur läuft, und neue Merkmale erst nach dem Kern bauen.
wofuer: Probe im Team mit kurzer Frist.
quelle: https://www.gamedeveloper.com/design/how-to-create-a-game-in-48-hours
abruf: 2026-12-26
beleg: schwach
fallstricke: Einzelbericht (2013).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-15
art: erkenntnis
was: In einer Umfrage zur Global Game Jam 2017 (198 Antworten) kreuzten Teilnehmer aus einer vorgegebenen Liste als genutzte Praktiken unter anderem die kleinste spielbare Fassung (113 Nennungen), Umfangs-Steuerung (102) und Papier-Prototypen (84) an, Zeitboxen (feste Zeitfenster je Aufgabe) nur 40.
wofuer: Auswahl leichter Arbeitsmittel für eine Probe unter Zeitdruck.
quelle: https://arxiv.org/pdf/1904.00462
abruf: 2026-12-26
beleg: mittel
fallstricke: Selbstauskunft, Teilnehmer meldeten sich selbst (laut Studie Rücklauf rund 0,5 Prozent der angemeldeten Teilnehmer); die Studie zeigt Häufigkeit, nicht Wirkung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Pilot vor Vollbau

```spielwissen
kennung: SW-T02-01
art: arbeitsweg
was: Kleine Spielproben vor dem großen Bau: schnelle, billige Prototypen (oft in Stunden), wiederholter Gegencheck durch die Person, die entscheidet, parallel ein Praxis-Gegencheck durch einen Review-Agenten, kleine Schritte dauerhaft sichtbar zeigen.
wofuer: Jedes Spiel, sobald eine visuelle oder spieldesignerische Entscheidung ansteht; Spieldesign auch im Kleinen vereinzelt testen.
quelle: https://www.gamedevfoundry.com/StagesOfGameDevelopment.html (trägt nur die kleinen, schnellen Prototypen vor dem Vollbau) | eigene Erfahrung, nicht öffentlich
abruf: 2026-12-29
beleg: schwach
fallstricke: Ohne sichtbare Kleinschritte fällt ein falscher Weg erst spät auf (SW-T02-03).
erprobt_in: ein eigenes Spiel (nicht öffentlich)
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T02-16
art: erkenntnis
was: Im Experimental Gameplay Project (Carnegie Mellon, 2005) entstand jedes Spiel in unter sieben Tagen von einer Person zu einem Thema; die Autoren berichten, dass sich meist jede Spielidee in unter einer Woche proben lässt und dass die investierte Zeit nicht mit dem Erfolg zusammenhing.
wofuer: Dauer einer Spielidee-Probe begrenzen.
quelle: https://www.gamedeveloper.com/game-platforms/how-to-prototype-a-game-in-under-7-days
abruf: 2026-12-26
beleg: schwach
fallstricke: Bericht eines Studenten-Teams über kleine Spiele, keine Studie; gilt nicht ohne Weiteres für große oder vernetzte Systeme.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-17
art: arbeitsweg
was: Je Probe eine Frage (eigener Schluss): eine Spielprobe prüft den Kern-Handgriff (höchstens zwei bis drei Mechaniken, sehr einfache Aufgaben, Werte während des Spielens verstellbar), eine technische Probe prüft ein Teilsystem, Spaß ist dabei nicht das Ziel.
wofuer: Vor jeder Probe aufschreiben, ob sie eine Spiel- oder eine Technik-Frage beantwortet.
quelle: https://www.cs.cornell.edu/courses/cs3152/2026sp/lectures/lecture7/slides-7.pdf | https://www.gov.uk/service-manual/agile-delivery/how-the-alpha-phase-works
abruf: 2026-12-26
beleg: mittel
fallstricke: Die Zahl zwei bis drei stammt aus Vorlesungsfolien, nicht aus einer Messung. GOV.UK (Behörden-Dienste, keine Spiele) rät, zuerst die riskantesten Annahmen zu prüfen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-18
art: arbeitsweg
was: Ein Spike (kleines Code-Experiment zu einer einzigen Technik-Frage) dauert bei James Shore meist unter einem Tag; die Regel-Seite zu Extreme Programming setzt bei einer drohenden Blockade ein Zweier-Team für ein bis zwei Wochen an.
wofuer: Technik-Risiko vor dem großen Bau klären.
quelle: https://www.jamesshore.com/v2/books/aoad2/spike_solutions | http://www.extremeprogramming.org/rules/spike.html
abruf: 2026-12-26
beleg: mittel
fallstricke: Die beiden Quellen nennen sehr verschiedene Dauern; Shore-Text ist ein Buch-Auszug, nur der Anfang ist frei.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-19
art: erkenntnis
was: In Interviews mit zehn Indie-Entwicklern lief das Erproben in der Vorproduktion in kleinen Runden von typisch ein bis zwei Wochen, getestet meist mit dem eigenen Team und Publisher und mit Platzhalter-Grafik.
wofuer: Takt der Proben in kleinen Teams einordnen.
quelle: https://arxiv.org/pdf/2610.06004
abruf: 2026-12-26
beleg: mittel
fallstricke: Befragung weniger Firmen (zehn Firmen; arXiv, Oktober 2026); beschreibt, was getan wird, nicht was am besten wirkt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-20
art: arbeitsweg
was: Abbruch: Eine Sackgasse früh erkennen und fallen lassen; das Team des Experimental Gameplay Project berichtet von einer Federmechanik, die in Stunden stand und danach eine Woche ohne Ergebnis verschlang.
wofuer: Vor der Probe eine Zeitgrenze setzen und bei Überschreitung bewusst entscheiden (Zeitgrenze vorab: eigener Schluss).
quelle: https://www.gamedeveloper.com/game-platforms/how-to-prototype-a-game-in-under-7-days
abruf: 2026-12-26
beleg: schwach
fallstricke: Die Quelle nennt kein messbares Abbruch-Maß.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-21
art: erkenntnis
was: Laut Jonathan Dower von Supercell (Bericht von 2016) wurden von den letzten zehn Spielen sieben schon als Prototyp und zwei im Soft Launch (begrenzte Vorab-Veröffentlichung) eingestellt, eines erschien; über den Abbruch entscheidet das Spiel-Team.
wofuer: Abbruch als normalen Ausgang einer Probe einplanen.
quelle: https://www.gamedeveloper.com/business/quality-is-worth-killing-for-supercell-s-ruthless-approach-to-production
abruf: 2026-12-26
beleg: schwach
fallstricke: Aussage eines Studios über sich selbst, große Mobil-Firma.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-22
art: fallstrick
was: Ohne feste Grenzen driften Teams laut Supercell in vorsichtige Kleinänderungen und späte Kurswechsel; die Firma empfiehlt Fristen, Erfolgs-Kriterien und offene Abwägungen früh festzulegen.
wofuer: Vor dem Start einer Probe Frist und Erfolgs-Kriterium notieren.
quelle: https://supercell.com/en/news/learning-from-failures/
abruf: 2026-12-26
beleg: schwach
fallstricke: Rückblick eines Studios auf eigene Projekte, kein Vergleich.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-23
art: arbeitsweg
was: Papier-Prototyp: Regeln mit Papier, Würfeln und Figuren durchspielen; laut Roblox-Doku beginnt das in Minuten statt in Tagen oder Wochen.
wofuer: Regel-, Ablauf- und Oberflächen-Fragen vor dem ersten Code.
quelle: https://create.roblox.com/docs/production/game-design/prototyping.md | https://www.gamedeveloper.com/design/why-you-should-love-clunky-paper-playtests
abruf: 2026-12-26
beleg: mittel
fallstricke: Laut Roblox-Doku ist nichts davon direkt wiederverwendbar, manche Mechaniken lassen sich nicht nachstellen, und etwas kann auf Papier mehr Spaß machen als am Bildschirm.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-24
art: arbeitsweg
was: Blockout (auch Graybox): das Level zuerst aus einfachen grauen Formen ohne fertige Grafik bauen und so spielen lassen, weil Umbauen dort billig und Wegwerfen fertiger Grafik teuer ist.
wofuer: Spiele mit begehbaren Räumen oder Levels.
quelle: https://book.leveldesignbook.com/process/blockout
abruf: 2026-12-26
beleg: schwach
fallstricke: Die Quelle beschreibt 3D-Level.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-25
art: erkenntnis
was: Nielsen empfiehlt für Bedien-Tests höchstens fünf Personen je Runde und lieber mehrere kleine Runden; er rechnet, dass eine Person im Mittel 31 Prozent der Probleme zeigt, und nennt für Zahlen-Messungen mindestens 20 Personen.
wofuer: Testerzahl für eine Runde, die Bedien-Probleme finden soll.
quelle: https://www.nngroup.com/articles/why-you-only-need-to-test-with-5-users/ | https://www.nngroup.com/articles/how-many-test-users/
abruf: 2026-12-26
beleg: mittel
fallstricke: Stammt aus der Web-Bedienbarkeit; für Spiele ist die Übertragung umstritten (SW-T02-26). Laut Nielsen braucht es bei deutlich verschiedenen Nutzergruppen Personen aus jeder Gruppe. Dass die Zahlen nichts darüber sagen, ob ein Spiel Spaß macht, ist eigener Schluss.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-26
art: erkenntnis
was: Der Spiele-Nutzerforscher Steve Bromley empfiehlt je Testrunde sechs Personen, um Probleme zu finden, zwölf, um Spielergruppen zu beschreiben, und hundert für Messfragen (etwa 10 Prozent Fehlerspanne); die Sechs und die Zwölf gelten je Spielertyp.
wofuer: Testerzahl nach der Frage der Probe wählen.
quelle: https://gamesuserresearch.com/how-many-players-do-i-need-for-a-playtest/
abruf: 2026-12-26
beleg: schwach
fallstricke: Persönliche Empfehlung eines Beraters (Stand 2022). Bei Mehrspieler-Spielen braucht es mindestens so viele Personen, wie eine Partie verlangt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-27
art: fallstrick
was: Freunde und Familie urteilen als Tester oft zu freundlich; befragte Indie-Entwickler beobachten häufig das Spielen selbst, die Studie rät, dabei keine lenkenden Fragen zu stellen und nicht zu helfen, und die Befragten nennen für Vor-Ort-Tests acht bis zehn Personen als ausreichend.
wofuer: Jeder Spieltest, besonders mit Bekannten.
quelle: https://arxiv.org/pdf/2610.06004
abruf: 2026-12-26
beleg: mittel
fallstricke: Befragung von zehn Entwicklern. Wird während eines über Wochen laufenden Tests der Build geändert, vermischen sich laut Quelle die Rückmeldungen zu verschiedenen Builds.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-28
art: arbeitsweg
was: RITE (schnelles wiederholtes Testen und Ändern): Ist ein Problem erkannt und die Lösung klar, wird vor der nächsten Testperson geändert, manchmal schon nach einer einzigen.
wofuer: Wenige verfügbare Tester, Anleitung oder Bedienung schnell verbessern.
quelle: https://en.wikipedia.org/wiki/RITE_Method
abruf: 2026-12-26
beleg: schwach
fallstricke: Die Testpersonen sehen verschiedene Fassungen; Häufigkeiten lassen sich dann nicht vergleichen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-29
art: fallstrick
was: Ein Prototyp ohne Ziel und ohne sicht- und hörbare Rückmeldung zeigt wenig: Ohne Spielziel ist er laut Experimental Gameplay Project nur ein Spielzeug, und Aktionen, die man nicht sieht oder hört, kommen beim Spieler nicht an.
wofuer: Jede spielbare Probe, auch mit Platzhaltern.
quelle: https://www.gamedeveloper.com/game-platforms/how-to-prototype-a-game-in-under-7-days | https://www.gamedeveloper.com/business/lessons-of-rapid-prototyping
abruf: 2026-12-26
beleg: mittel
fallstricke: Gemeint ist einfache Rückmeldung, nicht fertige Grafik.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Wegwerf-Regeln

```spielwissen
kennung: SW-T02-03
art: fallstrick
was: Grafik nicht auf dem Prototyp-Kern aufbauen: In einem eigenen Spiel wurde die Übergangs-Darstellung der Probe in der Ziel-Engine nachgebaut; das war falsch. Aus der Probe sollen nur Spielregeln und Spielzustand kommen, nie das Aussehen.
wofuer: Jedes Spiel mit Prototyp-Probe und späterer Ziel-Grafik.
quelle: https://www.cs.hmc.edu/~markk/cs181f.f12/supp/zPrototype.htm (trägt nur: Prototyp-Code ist zum Wegwerfen gedacht) | https://lostgarden.com/2005/08/21/common-game-prototyping-pitfalls/ (trägt nur: Prototypen sind zum Wegwerfen) | eigene Erfahrung, nicht öffentlich
abruf: 2026-12-29
beleg: schwach
fallstricke: Tests, die „gleiches Aussehen wie der Prototyp“ verlangen, halten den Fehler fest; in einem eigenen Spiel wurden sie offen als abgelöst markiert.
erprobt_in: ein eigenes Spiel (nicht öffentlich)
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T02-30
art: arbeitsweg
was: Vor der Probe festlegen, welche Art sie ist: Wegwerf-Prototyp (wird nach Gebrauch verworfen, oft mit Prototyp-Werkzeug, gut für Spiel-Fragen) oder evolutionärer Prototyp (robust gebaut, Code wandert ins Produkt, gut für Technik-Fragen).
wofuer: Jede Probe; verhindert, dass Behelfs-Code unbemerkt Produkt wird.
quelle: https://www.cs.cornell.edu/courses/cs3152/2026sp/lectures/lecture7/slides-7.pdf
abruf: 2026-12-26
beleg: schwach
fallstricke: Vorlesungsfolien (Cornell, Spiele-Kurs); beide Arten lassen sich je Teilsystem mischen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-31
art: arbeitsweg
was: Mehrere Quellen planen das Wegwerfen von Probe-Code ein: Spikes werden nach der Antwort verworfen, und GOV.UK rät für die Alpha-Phase (Erprobungs-Phase eines Behörden-Dienstes, meist sechs bis acht Wochen) nicht in Produktions-Qualität zu bauen und das Wegwerfen allen Codes zu erwarten.
wofuer: Erwartung vorab mit allen Beteiligten klären.
quelle: https://www.jamesshore.com/v2/books/aoad2/spike_solutions | http://www.extremeprogramming.org/rules/spike.html | https://www.gov.uk/service-manual/agile-delivery/how-the-alpha-phase-works
abruf: 2026-12-26
beleg: mittel
fallstricke: Keine der drei Quellen handelt von Spielen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-32
art: erkenntnis
was: Gegenbeispiel: Das kleine Studio Boomzap arbeitete mit schnellen Behelfs-Builds und Platzhaltern und baute täglich von der ersten Demo bis zur Veröffentlichung weiter, wobei Werte außerhalb des Codes in Tabellen lagen.
wofuer: Wenn die Probe in das Spiel übergehen soll: früh Versionsverwaltung, täglichen Build und änderbare Daten vorsehen.
quelle: https://www.gamedeveloper.com/design/quick-and-dirty-prototyping-a-success-story
abruf: 2026-12-26
beleg: schwach
fallstricke: Ein Studio, ein Gelegenheitsspiel (2010). Steht gegen die Wegwerf-Regel in SW-T02-31; beide Wege kommen vor.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-33
art: erkenntnis
was: Martin Fowler nennt es Sacrificial Architecture: Code bewusst so bauen, dass man ihn später ersetzt; viele sehen das Wegwerfen als Versagen, laut Fowler ist aber oft der beste Code der, den man nach ein paar Jahren verwirft, und klar getrennte Module erleichtern das Ersetzen.
wofuer: Entscheidung, was vom Probe-Stand bleibt, wenn das Spiel wächst.
quelle: https://martinfowler.com/bliki/SacrificialArchitecture.html
abruf: 2026-12-26
beleg: schwach
fallstricke: Meinung eines Autors (2014) aus der allgemeinen Software-Entwicklung; kein Freibrief für schlechten Code.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T02-34
art: fallstrick
was: Im Wegwerf-Prototyp nicht überbauen: Wer dort nach richtiger oder wiederverwendbarer Lösung sucht, landet laut Experimental Gameplay Project leicht bei Werkzeugen und Technik-Vorführungen ohne spielbaren Kern.
wofuer: Proben, deren einziger Zweck eine Antwort ist.
quelle: https://www.gamedeveloper.com/game-platforms/how-to-prototype-a-game-in-under-7-days
abruf: 2026-12-26
beleg: schwach
fallstricke: Gilt für Wegwerf-Proben; für evolutionäre Prototypen (SW-T02-30) nicht.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```
