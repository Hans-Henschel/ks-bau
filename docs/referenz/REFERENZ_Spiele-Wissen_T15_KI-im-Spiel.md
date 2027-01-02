> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T15: KI im Spiel

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Gegner-Logik, Wegfindung, Modelle im Spiel (etwa im Browser).

**Suchbegriffe (2026-12-26):** `finite state machine vs behavior tree game AI Game AI Pro free chapter` | `utility AI game decision making Game AI Pro introduction to utility theory` | `GOAP goal oriented action planning F.E.A.R. Jeff Orkin "Three States and a Plan"` | `flow field pathfinding jump point search RVO ORCA local avoidance library` | `LLM NPC dialogue in games study latency hallucination players research 2026` | `arXiv large language model NPC game prompt injection jailbreak in-game characters study` | `game AI time slicing frame budget pathfinding requests spread over frames Game AI Pro` | `navmesh Recast Detour recast-navigation-js tiled navmesh dynamic obstacles web games` | `ONNX Runtime Web WebGPU WebLLM in-browser inference game performance limitations` | `Unity Inference Engine Sentis Unreal NNE runtime neural network inference in games` | `LimboAI Beehave Godot behavior tree Unreal StateTree Unity Behavior package comparison` | `Red Blob Games A* pathfinding grid heuristics tower defense flow field` | `llama.cpp game integration LLMUnity ML-Agents NPC runtime Steam AI disclosure live-generated content`

KI als Teil des Spiels, nicht als Bau-Helfer.

## Gegner-Logik

```spielwissen
kennung: SW-T15-03
art: erkenntnis
was: Endliche Zustandsautomaten (FSM: Zustände mit festen Übergängen) sind laut dem Überblickskapitel in Game AI Pro schnell zu bauen und gut darstellbar; wächst die Zahl der Zustände und Übergänge, helfen verschachtelte Automaten (HFSM) in manchen Fällen, etwa um doppelte Zustände zu vermeiden.
wofuer: Gegner oder Figuren mit wenigen, klar getrennten Verhaltensweisen; Wahl des Entscheidungs-Verfahrens.
quelle: http://www.gameaipro.com/GameAIPro/GameAIPro_Chapter04_Behavior_Selection_Algorithms.pdf
abruf: 2026-12-26
beleg: schwach
fallstricke: Das Kapitel beschreibt den Fall, dass jeder Zustand in jeden anderen wechseln kann (Übergangs-Überlastung) und verschachtelte Automaten nicht helfen; dann können andere Verfahren besser passen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-04
art: arbeitsweg
was: Verhaltensbäume (behavior trees: ein Baum aus Aufgaben, der bei jedem Durchlauf den passenden Zweig wählt) lassen sich laut dem Starter-Kit-Kapitel schrittweise aufbauen; spätere Bauarten arbeiten ereignisgesteuert und sparsamer mit Speicher.
wofuer: Spiele mit vielen Figuren oder wachsendem Verhalten.
quelle: http://www.gameaipro.com/GameAIPro/GameAIPro_Chapter06_The_Behavior_Tree_Starter_Kit.pdf
abruf: 2026-12-26
beleg: schwach
fallstricke: Der Beispiel-Code des Kapitels ist laut Autoren eine Lern-Vorlage, keine wiederverwendbare Bibliothek.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-05
art: fallstrick
was: Ein Praxiskapitel zu Verhaltensbäumen rät davon ab, unnötig viele Grundbausteine einzuführen, eine eigene Programmiersprache für den Ablauf zu bauen, bevor man sie braucht, und aus Prinzip alle Daten über ein Blackboard (gemeinsamer Datenspeicher) zu leiten.
wofuer: Wer Verhaltensbäume selbst baut.
quelle: http://www.gameaipro.com/GameAIPro3/GameAIPro3_Chapter09_Overcoming_Pitfalls_in_Behavior_Tree_Design.pdf
abruf: 2026-12-26
beleg: schwach
fallstricke: Erfahrung eines einzelnen Autors.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-06
art: arbeitsweg
was: Utility-KI bewertet jede mögliche Handlung mit einer Zahl und wählt aus den besten; das Kapitel empfiehlt, die Werte einheitlich auf 0 bis 1 zu bringen, damit sie vergleichbar sind.
wofuer: Spiele, in denen Figuren zwischen vielen abgestuften Möglichkeiten wählen.
quelle: http://www.gameaipro.com/GameAIPro/GameAIPro_Chapter09_An_Introduction_to_Utility_Theory.pdf
abruf: 2026-12-26
beleg: schwach
fallstricke: Entscheidet die Figur in jedem Bild neu und liegen zwei Werte nah beieinander, kann sie hin und her springen; das Kapitel nennt dagegen Trägheit (inertia) für die laufende Wahl.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-07
art: erkenntnis
was: GOAP (Planen auf ein Ziel hin) trennt Ziele von Handlungen; im Shooter F.E.A.R. hatte der Figuren-Automat drei Zustände, und eine Suche mit A* plante die Folge der Handlungen.
wofuer: Figuren, die dasselbe Ziel auf verschiedene Arten erreichen sollen.
quelle: https://pages.cs.wisc.edu/~dyer/cs540/handouts/gdc2006_orkin_jeff_fear.pdf | http://www.gameaipro.com/GameAIPro/GameAIPro_Chapter04_Behavior_Selection_Algorithms.pdf
abruf: 2026-12-26
beleg: mittel
fallstricke: Ein Planer kann eigene Lösungen finden, die der Entwerfer nicht vorgesehen hat; das Überblickskapitel nennt das als Stärke, warnt aber, dass die Entwerfer dadurch Kontrolle über das Verhalten verlieren.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-08
art: arbeitsweg
was: Die F.E.A.R.-KI verteilte teure Prüfungen (etwa Sichtstrahlen und Wegsuche) über viele Bilder und merkte sich die Ergebnisse für den Planer.
wofuer: Spiele mit vielen Figuren, deren Wahrnehmung Rechenzeit kostet.
quelle: https://www.cs.uky.edu/~sgware/reading/papers/orkin2005agent.pdf
abruf: 2026-12-26
beleg: schwach
fallstricke: Gemerkte Ergebnisse können veraltet sein (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-09
art: arbeitsweg
was: Reagieren alle Figuren einer Gruppe im selben Bild, wirkt das laut dem Kapitel unnatürlich; kleine, zufällig gestreute Verzögerungen helfen (genannte menschliche Reaktionszeit: 0,2 bis 0,4 Sekunden).
wofuer: Spiele mit Gruppen, die auf dasselbe Ereignis reagieren.
quelle: http://www.gameaipro.com/GameAIProOnlineEdition2021/GameAIProOnlineEdition2021_Chapter11_You_had_me_at_AAAAHHH_On_the_importance_of_reactions_in_game_AI.pdf
abruf: 2026-12-26
beleg: schwach
fallstricke: Zufall erschwert das Nachstellen von Fehlern, wenn der Zufalls-Startwert nicht gespeichert wird (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-10
art: erkenntnis
was: Spiel-KI soll vor allem glaubwürdig wirken: Das Kapitel nennt dafür unter anderem sichtbare Zeichen durch Animation und Sprache, flüssige Bewegung und Figuren, die nicht bloß auf den Spieler warten.
wofuer: Jedes Spiel mit computergesteuerten Figuren, bevor viel Aufwand in klügere Logik geht.
quelle: http://www.gameaipro.com/GameAIPro3/GameAIPro3_Chapter01_The_Illusion_of_Intelligence.pdf
abruf: 2026-12-26
beleg: schwach
fallstricke: Ankündigungen über die Klugheit der KI können laut Kapitel nach hinten losgehen, wenn das Spiel sie nicht einlöst.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-11
art: erkenntnis
was: In einem Versuch mit zwei Dutzend Computer-Gegnern eines rundenbasierten Strategiespiels erkannten Spieler Strategie, Zufall und Schummeln schlecht, und aufwendige Verfahren wirkten nicht schwerer, echter oder spaßiger als deutlich einfachere.
wofuer: Entscheidung, wie viel Aufwand die Gegner-Logik bekommt, und Planung eigener Spielproben.
quelle: http://www.gameaipro.com/GameAIPro3/GameAIPro3_Chapter04_Player_Perception_of_AI_Opponents.pdf
abruf: 2026-12-26
beleg: mittel
fallstricke: Ein einzelner Versuch mit einem Spiel; auf Echtzeit-Spiele nicht ohne eigene Probe übertragbar (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-12
art: arbeitsweg
was: Viele KI-Fehler lassen sich laut dem Kapitel mit höchstens zwei Figuren nachstellen und damit als einfache automatische Tests festhalten.
wofuer: Spiele mit eigener Gegner-Logik; Regressionstests.
quelle: http://www.gameaipro.com/GameAIProOnlineEdition2021/GameAIProOnlineEdition2021_Chapter01_Automated_AI_Testing_Simple_tests_will_save_you_time.pdf
abruf: 2026-12-26
beleg: schwach
fallstricke: Einzelner Praxisbericht.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-13
art: arbeitsweg
was: Ein Aufzeichner im Spiel, der je Bild die nötigen Daten in einen Speicher fester Größe schreibt, erlaubt es, eine falsche KI-Entscheidung nachträglich zurückzuspulen, ohne dass die Simulation deterministisch (bei gleicher Eingabe gleiches Ergebnis) sein muss.
wofuer: Fehlersuche bei Figuren, deren Fehler sich schwer nachstellen lassen.
quelle: http://www.gameaipro.com/GameAIPro3/GameAIPro3_Chapter06_Debugging_AI_with_Instant_In-Game_Scrubbing.pdf
abruf: 2026-12-26
beleg: schwach
fallstricke: Die Aufzeichnung darf laut Kapitel weder das Ergebnis noch spürbar das Tempo der Simulation verändern.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-14
art: werkzeug
was: Mistreevous ist eine TypeScript-Bibliothek für Verhaltensbäume in Node und Browser, mit Definition als JSON oder eigener Kurzsprache und setzbarem Zufalls-Startwert.
wofuer: Web-Spiele mit Verhaltensbäumen.
version: 4.3.1
versionsdatum: 2025-07-24
lizenz: MIT
quelle: https://registry.npmjs.org/mistreevous | https://raw.githubusercontent.com/nikkorn/mistreevous/master/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-15
art: werkzeug
was: Yuka ist eine JavaScript-Bibliothek für Spiel-KI mit zustands- und zielgesteuerten Figuren, Lenkverhalten, Navigationsnetz, Sicht und Kurzzeit-Gedächtnis, unabhängig von der 3D-Engine.
wofuer: Web-Spiele, die Entscheidung, Bewegung und Wahrnehmung aus einer Bibliothek wollen.
version: 0.7.8
versionsdatum: 2022-09-17
lizenz: MIT
quelle: https://registry.npmjs.org/yuka | https://raw.githubusercontent.com/Mugen87/yuka/master/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die neueste Version im Register stammt von 2022.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-16
art: werkzeug
was: XState ist eine allgemeine Bibliothek für Zustandsautomaten und Statecharts in JavaScript und TypeScript ohne weitere Abhängigkeiten.
wofuer: Web-Spiele: Zustände von Figuren oder Spielablauf sauber beschreiben.
version: 5.33.5
versionsdatum: 2026-12-06
lizenz: MIT
quelle: https://registry.npmjs.org/xstate | https://raw.githubusercontent.com/statelyai/xstate/main/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Nicht eigens für Spiele gebaut; die Kosten bei sehr vielen Figuren sind nicht gemessen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-17
art: werkzeug
was: LimboAI bringt Verhaltensbäume und verschachtelte Zustandsautomaten mit Editor und sichtbarem Debugger in Godot 4.
wofuer: Godot-Spiele mit Figuren-Logik.
version: 1.9.0
versionsdatum: 2026-12-12
lizenz: MIT
quelle: https://raw.githubusercontent.com/limbonaut/limboai/master/README.md | https://github.com/limbonaut/limboai/releases/tag/v1.9.0 | https://raw.githubusercontent.com/limbonaut/limboai/master/LICENSE.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die Plugin-Version hängt an der Godot-Version: Die Reihe 1.9 verlangt laut README Godot 4.8 oder neuer.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-18
art: werkzeug
was: Beehave ist ein Godot-Zusatz für Verhaltensbäume, die als Knoten im Szenenbaum gebaut werden, mit Debug-Ansicht und Leistungs-Anzeigen.
wofuer: Godot-Spiele mit Figuren-Logik.
version: 2.9.3
versionsdatum: 2026-08-18
lizenz: MIT
quelle: https://raw.githubusercontent.com/bitbrain/beehave/godot-4.x/README.md | https://github.com/bitbrain/beehave/releases/tag/v2.9.3 | https://raw.githubusercontent.com/bitbrain/beehave/godot-4.x/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Die README-Tabelle nennt für Godot 4.5 und neuer Version 2.10 oder höher, das neueste Release ist 2.9.3; vor dem Einbau den passenden Zweig prüfen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-19
art: werkzeug
was: Unity Behavior ist Unitys Paket für sichtbar gebaute Verhaltensgraphen, in denen Zweige anders als im klassischen Baum wieder zusammenlaufen können.
wofuer: Unity-Spiele mit Figuren-Logik.
version: 1.0.17
versionsdatum: 2026-11-02
lizenz: Unity Terms of Service (LICENSE.md im Paket)
quelle: https://packages.unity.com/com.unity.behavior | https://docs.unity3d.com/Packages/com.unity.behavior@1.0/manual/index.html | https://download.packages.unity.com/com.unity.behavior/-/com.unity.behavior-1.0.17.tgz
abruf: 2026-12-26
beleg: stark
fallstricke: Verlangt laut Register Unity 6000.0 oder neuer; die Nutzung ist laut Doku kostenlos, die Lizenz-Datei verweist aber auf die Unity-Nutzungsbedingungen, eine quelloffene Lizenz ist das nicht (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-20
art: erkenntnis
was: Unreal bringt zwei Bausteine für Figuren-Logik mit: Behavior Trees, die ihre Daten aus einem Blackboard lesen, und StateTree, einen hierarchischen Zustandsautomaten mit den Auswahl-Knoten der Verhaltensbäume.
wofuer: Unreal-Spiele, Wahl zwischen beiden Wegen.
quelle: https://dev.epicgames.com/documentation/unreal-engine/behavior-trees-in-unreal-engine | https://dev.epicgames.com/documentation/en-us/unreal-engine/state-tree-in-unreal-engine
abruf: 2026-12-26
beleg: stark
fallstricke: Ein Leistungs-Vergleich beider ist hier nicht erhoben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Wegfindung

```spielwissen
kennung: SW-T15-21
art: erkenntnis
was: A* sucht den Weg von einem Ort zu einem Ziel und lenkt die Suche mit einer Schätzung der Restkosten; Breitensuche und Dijkstra-Verfahren sind die verwandten Grundformen ohne diese Schätzung.
wofuer: Jedes Spiel mit Wegsuche auf Gitter oder Graph.
quelle: https://www.redblobgames.com/pathfinding/a-star/introduction.html
abruf: 2026-12-26
beleg: schwach
fallstricke: A* liefert den Weg, aber nicht, wie die Figur ihn abläuft.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-22
art: fallstrick
was: Überschätzt die Schätzfunktion von A* manchmal die wahren Restkosten, ist der kürzeste Weg nicht mehr garantiert, die Suche kann dafür schneller sein.
wofuer: Abstimmen von Tempo gegen Weg-Güte.
quelle: https://theory.stanford.edu/~amitp/GameProgramming/Heuristics.html
abruf: 2026-12-26
beleg: schwach
fallstricke: Auf Gittern mit vielen gleich langen Wegen kann A* sie alle durchsuchen; die Seite nennt Regeln zum Auflösen von Gleichständen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-23
art: arbeitsweg
was: Wollen viele Figuren zum selben Ziel, kann eine einzige Suche vom Ziel aus ein Flussfeld (je Feld eine Richtung) für alle liefern, statt für jede Figur einzeln A* zu rechnen.
wofuer: Spiele mit Massen auf gemeinsame Ziele, etwa Wellen-Gegner.
quelle: https://www.redblobgames.com/pathfinding/tower-defense/
abruf: 2026-12-26
beleg: schwach
fallstricke: Das Feld gilt für ein Ziel; bei vielen verschiedenen Zielen entfällt der Vorteil (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-24
art: arbeitsweg
was: Flussfeld-Kacheln teilen die Karte in Sektoren mit Durchgängen und rechnen Richtungsfelder nur dort, wo Figuren sie brauchen; der Ansatz aus Supreme Commander 2 zielt auf hunderte bis tausende Einheiten auf großen Karten.
wofuer: Spiele mit sehr vielen Einheiten und veränderlichen Hindernissen.
quelle: http://www.gameaipro.com/GameAIPro/GameAIPro_Chapter23_Crowd_Pathfinding_and_Steering_Using_Flow_Field_Tiles.pdf
abruf: 2026-12-26
beleg: schwach
fallstricke: Deutlich mehr Eigenbau als eine A*-Suche (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-25
art: erkenntnis
was: Jump Point Search überspringt auf Gittern mit gleichen Schrittkosten unnötige Felder; laut der Studie bleibt der Weg optimal, ohne Vorberechnung und Zusatzspeicher, und A* kann damit um eine Größenordnung und mehr schneller werden.
wofuer: Große Gitter mit gleichen Kosten je Feld.
quelle: https://users.cecs.anu.edu.au/~dharabor/data/papers/harabor-grastien-aaai11.pdf
abruf: 2026-12-26
beleg: stark
fallstricke: Gilt für Gitter mit einheitlichen Kosten, nicht für gewichtetes Gelände.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-26
art: fallstrick
was: Godots AStarGrid2D verlangt nach Änderungen an Bereich, Zellgröße, Form oder Versatz einen Aufruf von `update()`, und mit eingeschaltetem `jumping_enabled` werden Gewichte einzelner Felder derzeit nicht beachtet.
wofuer: Godot-Spiele mit Gitter-Wegsuche.
quelle: https://docs.godotengine.org/en/stable/classes/class_astargrid2d.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Angabe gilt für den Stand der stabilen Doku am Abrufdatum.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-27
art: fallstrick
was: In Godot ist die Navigationskarte beim Start noch leer; das Beispiel der Doku wartet das erste Physik-Bild ab, bevor es ein Ziel setzt.
wofuer: Godot-Spiele mit Navigationsnetz.
quelle: https://docs.godotengine.org/en/stable/tutorials/navigation/navigation_introduction_2d.html
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-28
art: fallstrick
was: Das Backen eines Navigationsnetzes (begehbare Flächen vorberechnen) zur Laufzeit kann in Godot das Spiel stocken lassen; die Doku rät zu einem Hintergrund-Thread und zu einfachen Kollisionsformen statt sichtbarer Meshes als Ausgangsdaten.
wofuer: Godot-Spiele mit erzeugten oder veränderlichen Karten.
quelle: https://docs.godotengine.org/en/stable/tutorials/navigation/navigation_optimizing_performance.html | https://docs.godotengine.org/en/stable/tutorials/navigation/navigation_using_navigationmeshes.html
abruf: 2026-12-26
beleg: stark
fallstricke: Der Figurenradius (`agent_radius`) wird beim Backen eingerechnet, indem das Netz schrumpft.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-29
art: fallstrick
was: In Godot wirkt das Ausweichen zwischen Figuren (avoidance) nicht auf die Wegsuche; es ist ein zusätzlicher Schritt, der eingeschaltet und dessen berechnete Geschwindigkeit übernommen werden muss.
wofuer: Godot-Spiele mit mehreren beweglichen Figuren.
quelle: https://docs.godotengine.org/en/stable/tutorials/navigation/navigation_using_navigationagents.html
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Doku scheitert es bei Figuren, die genau frontal mit entgegengesetzter Geschwindigkeit aufeinander zulaufen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-30
art: werkzeug
was: Recast erzeugt aus Level-Geometrie ein Navigationsnetz und Detour sucht darauf Wege; dazu kommen Module für Netz-Nachladen in Kacheln und für Gruppenbewegung mit Ausweichen.
wofuer: 3D-Spiele mit freier Bewegung statt Gitter, vor allem mit eigener Engine oder C++-Anbindung.
version: 1.6.0
versionsdatum: 2023-05-21
lizenz: Zlib
quelle: https://raw.githubusercontent.com/recastnavigation/recastnavigation/main/README.md | https://github.com/recastnavigation/recastnavigation/releases/tag/v1.6.0 | https://raw.githubusercontent.com/recastnavigation/recastnavigation/main/License.txt
abruf: 2026-12-26
beleg: stark
fallstricke: Das neueste Release ist von 2023; neuere Änderungen liegen nur im Entwicklungszweig (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-31
art: werkzeug
was: recast-navigation-js ist eine WebAssembly-Fassung von Recast und Detour für JavaScript, mit Gruppenbewegung und Netz-Bau auch in einem Web-Worker (Nebenfaden im Browser; den Worker schreibt man laut README selbst).
wofuer: 3D-Web-Spiele und Node-Server mit Navigationsnetz.
version: 0.44.0
versionsdatum: 2026-10-30
lizenz: MIT
quelle: https://registry.npmjs.org/recast-navigation | https://raw.githubusercontent.com/isaac-mason/recast-navigation-js/main/README.md | https://raw.githubusercontent.com/isaac-mason/recast-navigation-js/main/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Wird die Gruppe mit schwankender Zeitschrittweite aktualisiert, ist das Ergebnis laut README nicht deterministisch; dafür gibt es feste Zeitschritte.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-32
art: werkzeug
was: AI Navigation ist Unitys Paket für Navigationsnetze aus der Szenen-Geometrie, mit beweglichen Hindernissen und Verbindungen für Türen, Sprünge oder Absätze.
wofuer: Unity-Spiele mit Wegsuche.
version: 2.0.17
versionsdatum: 2026-11-23
lizenz: Unity Companion License
quelle: https://packages.unity.com/com.unity.ai.navigation | https://docs.unity3d.com/Packages/com.unity.ai.navigation@2.0/manual/index.html | https://download.packages.unity.com/com.unity.ai.navigation/-/com.unity.ai.navigation-2.0.17.tgz
abruf: 2026-12-26
beleg: stark
fallstricke: Die Lizenz gilt für Projekte, die von Unity abhängen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-33
art: werkzeug
was: RVO2 ist die Referenz-Bibliothek zum Verfahren ORCA für Figuren in der Ebene (2D): Jede Figur übernimmt die Hälfte der Verantwortung, einen Zusammenstoß zu vermeiden, ohne dass sich die Figuren absprechen.
wofuer: Gedränge vieler Figuren, die sich nicht durchdringen sollen.
version: 2.0.2
versionsdatum: 2016-05-11
lizenz: Apache-2.0
quelle: https://raw.githubusercontent.com/snape/RVO2/main/README.md | https://gamma.cs.unc.edu/RVO2/ | https://github.com/snape/RVO2/releases/tag/v2.0.2 | https://raw.githubusercontent.com/snape/RVO2/main/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Löst das örtliche Ausweichen; den Weg um Wände braucht man zusätzlich (eigener Schluss). Das neueste Release ist von 2016.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-34
art: werkzeug
was: PathFinding.js ist eine Sammlung von Wegsuch-Verfahren für Gitter in JavaScript, für Browser und Node.
wofuer: Web-Spiele mit Gitterkarten; Verfahren vergleichen.
version: 0.4.18
versionsdatum: 2016-05-10
lizenz: MIT (laut README)
quelle: https://registry.npmjs.org/pathfinding | https://raw.githubusercontent.com/qiao/PathFinding.js/master/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die neueste Version im Register stammt von 2016; das Register nennt keine Lizenz, die README nennt MIT.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-35
art: werkzeug
was: EasyStar.js ist eine kleine A*-Bibliothek in JavaScript, die asynchron rechnet.
wofuer: Web-Spiele, bei denen die Wegsuche das Bild nicht aufhalten soll.
version: 0.4.4
versionsdatum: 2020-10-18
lizenz: MIT
quelle: https://registry.npmjs.org/easystarjs | https://raw.githubusercontent.com/prettymuchbryce/easystarjs/master/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die neueste Version im Register stammt von 2020.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-36
art: arbeitsweg
was: Wegsuche und Netz-Updates lassen sich mit festem Zeitbudget je Bild auf mehrere Bilder verteilen; der Anbieter Havok nennt als üblichen Start wenige Millisekunden, etwa 3 ms (⚠ BAUCH, hier nicht gemessen).
wofuer: Spiele, bei denen viele gleichzeitige Weg-Anfragen Ruckler auslösen.
quelle: https://www.havok.com/blog/asynchronous-navigation-processing/
abruf: 2026-12-26
beleg: schwach
fallstricke: Figuren bekommen ihren Weg dann verspätet; das Verhalten in dieser Wartezeit braucht eine Regel (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Modelle im Spiel (etwa im Browser)

```spielwissen
kennung: SW-T15-01
art: werkzeug
was: transformers.js lässt KI-Modelle (Text, Bild, Sprache) im Browser oder in Node laufen (WASM oder WebGPU).
wofuer: Spiele, die ein Modell zur Laufzeit nutzen wollen.
version: 4.3.2
versionsdatum: 2026-10-27
lizenz: Apache-2.0
quelle: https://registry.npmjs.org/@huggingface/transformers | https://github.com/huggingface/transformers.js | https://huggingface.co/docs/transformers.js/tutorials/node
abruf: 2026-12-29
beleg: stark
fallstricke: WebGPU ist laut README in vielen Browsern experimentell; Modell-Lizenzen kommen getrennt und sind nicht belegt.
erprobt_in: nicht erprobt
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T15-02
art: fallstrick
was: transformers.js 4.3.2 zieht als feste Abhängigkeit einen Entwicklungs-Build von onnxruntime-web (1.31.0-dev.20260914-8d85527a0).
wofuer: Wer transformers.js in ein Spiel aufnimmt.
quelle: https://registry.npmjs.org/@huggingface/transformers
abruf: 2026-12-29
beleg: stark
fallstricke: Die Stabilität dieses Vorab-Stands ist nicht bewertet.
erprobt_in: nicht erprobt
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T15-37
art: werkzeug
was: ONNX Runtime Web führt Modelle im ONNX-Format im Browser aus, auf der CPU über WebAssembly oder auf der Grafikkarte über WebGPU, WebGL oder WebNN.
wofuer: Eigene oder fertige kleine Modelle (etwa gelernte Gegner) in einem Web-Spiel.
version: 1.31.1
versionsdatum: 2026-10-26
lizenz: MIT
quelle: https://registry.npmjs.org/onnxruntime-web | https://onnxruntime.ai/docs/tutorials/web/ | https://onnxruntime.ai/docs/tutorials/web/performance-diagnosis.html
abruf: 2026-12-26
beleg: stark
fallstricke: Über WebAssembly laufen laut Doku alle ONNX-Operatoren, auf den Grafik-Wegen nur ein Teil; die Doku rät zu WebAssembly für sehr kleine Modelle oder ohne GPU.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-38
art: fallstrick
was: Mehrere Rechen-Threads bekommt ONNX Runtime Web nur in einer quellübergreifend isolierten Seite (crossOriginIsolated, gesetzt über HTTP-Kopfzeilen); auch wllama verlangt dafür die Kopfzeilen COOP und COEP.
wofuer: Web-Spiele mit Modell auf der CPU; vor der Wahl des Hosters prüfen, ob er Kopfzeilen setzen kann.
quelle: https://onnxruntime.ai/docs/tutorials/web/env-flags-and-session-options.html | https://raw.githubusercontent.com/ngxson/wllama/master/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die Isolation kann eingebundene fremde Inhalte blockieren (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-39
art: arbeitsweg
was: ONNX Runtime Web kann die Modell-Rechnung über WebAssembly in einen eigenen Web-Worker auslagern (Proxy-Worker), damit die Oberfläche bedienbar bleibt.
wofuer: Web-Spiele, deren Bild während einer Modell-Antwort nicht stehen darf.
quelle: https://onnxruntime.ai/docs/tutorials/web/env-flags-and-session-options.html
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Doku arbeitet der Proxy-Worker nicht mit WebGPU (Rechnen auf der Grafikkarte) und kann an einer einschränkenden Content Security Policy (Schutzregel der Seite) scheitern.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-40
art: fallstrick
was: Große Modelle stoßen im Browser an Grenzen: eine Modell-Datei im Protobuf-Format an 2 GB (darüber mit ausgelagerten Daten), ONNX Runtime Web laut Doku an 4 GB WebAssembly-Speicher.
wofuer: Auswahl der Modellgröße, bevor ein Entwurf vom Modell abhängt.
quelle: https://onnxruntime.ai/docs/tutorials/web/large-models.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Doku rät, das Modell zwischenzuspeichern, damit es nicht bei jedem Seitenaufruf neu geladen wird.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-41
art: fallstrick
was: Im Browser gespeicherte Daten (auch zwischengespeicherte Modelle) sind standardmäßig nur nach bestem Bemühen haltbar und können gelöscht werden; Safari löscht bei eingeschaltetem Tracking-Schutz die von Skripten angelegten Daten einer Seite nach sieben Tagen Browser-Nutzung ohne Interaktion.
wofuer: Web-Spiele mit großem Modell- oder Asset-Download.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/Storage_API/Storage_quotas_and_eviction_criteria
abruf: 2026-12-26
beleg: stark
fallstricke: Dauerhafte Speicherung kann eine Seite beantragen; ein erneuter Download muss trotzdem eingeplant werden (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-42
art: fallstrick
was: WebGPU ist laut MDN nicht Baseline (fehlt in einigen weit verbreiteten Browsern) und steht in unterstützenden Browsern teils nur auf HTTPS-Seiten bereit.
wofuer: Jedes Web-Spiel, das ein Modell auf der Grafikkarte rechnen will.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/WebGPU_API
abruf: 2026-12-26
beleg: stark
fallstricke: Ein Ersatzweg ohne WebGPU oder ein Spiel, das ohne Modell läuft, sollte früh geklärt sein (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-43
art: werkzeug
was: WebLLM führt Sprachmodelle vollständig im Browser über WebGPU aus, mit Schnittstelle im OpenAI-Stil, JSON-Modus für strukturierte Antworten und Web-Worker-Unterstützung.
wofuer: Spiele mit freiem Text oder Dialog ohne eigenen Server.
version: 0.2.89
versionsdatum: 2026-11-17
lizenz: Apache-2.0
quelle: https://registry.npmjs.org/@mlc-ai/web-llm | https://raw.githubusercontent.com/mlc-ai/web-llm/main/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Beim ersten Start muss das Modell geladen werden, was laut README lange dauern kann; die Modell-Lizenz kommt getrennt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-44
art: werkzeug
was: wllama ist die WebAssembly-Anbindung von llama.cpp für den Browser, lädt Modelle im GGUF-Format und kann Schichten auf die Grafikkarte über WebGPU legen.
wofuer: Web-Spiele mit Sprachmodell, auch auf Geräten, auf denen ein Teil auf der CPU rechnen muss.
version: 4.1.0
versionsdatum: 2026-12-16
lizenz: MIT
quelle: https://registry.npmjs.org/@wllama/wllama | https://raw.githubusercontent.com/ngxson/wllama/master/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Passt der CPU-Anteil nicht in eine WebAssembly-Instanz (4 GB), braucht es Mehrfach-Threads und dazu die Browser-Funktion JSPI oder den Compat-Build; ohne Mehrfach-Threads bricht das Laden laut README mit Fehler ab.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-45
art: werkzeug
was: llama.cpp führt Sprachmodelle in C/C++ lokal aus und bringt einen Server mit OpenAI-kompatibler Schnittstelle mit.
wofuer: Desktop-Spiele, die ein Modell lokal oder über einen eigenen Server nutzen.
version: 1.2.0
versionsdatum: 2026-12-16
lizenz: MIT
quelle: https://raw.githubusercontent.com/ggml-org/llama.cpp/master/README.md | https://github.com/ggml-org/llama.cpp/releases/tag/v1.2.0 | https://raw.githubusercontent.com/ggml-org/llama.cpp/master/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Version festnageln (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-46
art: arbeitsweg
was: Mit einer GBNF-Grammatik oder einem JSON-Schema lässt sich in llama.cpp die Ausgabe eines Modells auf eine feste Form zwingen, die das Spiel einlesen kann.
wofuer: Modell-Antworten, aus denen Spiel-Befehle werden.
quelle: https://raw.githubusercontent.com/ggml-org/llama.cpp/master/grammars/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Doku wird nur ein Teil von JSON-Schema unterstützt, nicht Unterstütztes wird stillschweigend übergangen, und Grammatiken haben Leistungs-Fallen; eine passende Form sagt nichts über den Inhalt (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-47
art: werkzeug
was: node-llama-cpp bindet llama.cpp an Node an und kann Ausgaben auf JSON oder ein JSON-Schema festlegen.
wofuer: Desktop-Hüllen oder Spiel-Server auf Node-Basis mit lokalem Modell.
version: 3.22.5
versionsdatum: 2026-12-22
lizenz: MIT
quelle: https://registry.npmjs.org/node-llama-cpp | https://raw.githubusercontent.com/withcatai/node-llama-cpp/master/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Läuft in Node, nicht als Teil einer Webseite (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-48
art: werkzeug
was: LLM for Unity bindet Sprachmodelle über eine auf llama.cpp gebaute Bibliothek in Unity ein, lokal oder über einen entfernten Server, mit Grammatik-Vorgaben und Suche in eigenen Daten (RAG).
wofuer: Unity-Spiele mit Dialog-Figuren.
version: 3.0.3
versionsdatum: 2026-03-08
lizenz: Apache-2.0
quelle: https://raw.githubusercontent.com/undreamai/LLMUnity/main/README.md | https://github.com/undreamai/LLMUnity/releases/tag/v3.0.3 | https://raw.githubusercontent.com/undreamai/LLMUnity/main/LICENSE.md
abruf: 2026-12-26
beleg: stark
fallstricke: Angaben zum Tempo stammen vom Anbieter und sind hier nicht gemessen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-49
art: werkzeug
was: Sentis (früher Inference Engine) führt trainierte Netze in Unity zur Laufzeit auf CPU oder GPU aus, etwa aus dem ONNX-Format.
wofuer: Unity-Spiele mit eigenen oder fertigen Modellen.
version: 2.6.1
versionsdatum: 2026-04-02
lizenz: Unity Terms of Service (LICENSE.md im Paket)
quelle: https://packages.unity.com/com.unity.ai.inference | https://docs.unity3d.com/Packages/com.unity.ai.inference@2.6/manual/index.html | https://download.packages.unity.com/com.unity.ai.inference/-/com.unity.ai.inference-2.6.1.tgz
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Doku werden die meisten, nicht alle ONNX-Modelle unterstützt (Opset 7 bis 25); Lizenz sind die Unity-Bedingungen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-50
art: erkenntnis
was: Unreals Neural Network Engine (NNE) bietet eine gemeinsame Schnittstelle, um Netze mit verschiedenen Laufzeiten auszuwerten, auch in Echtzeit im Spiel.
wofuer: Unreal-Spiele mit eigenen Modellen.
quelle: https://dev.epicgames.com/documentation/en-us/unreal-engine/neural-network-engine-in-unreal-engine
abruf: 2026-12-26
beleg: stark
fallstricke: Die Doku führt NNE als Beta und rät zur Vorsicht beim Ausliefern.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-51
art: werkzeug
was: ML-Agents trainiert Figuren in Unity mit bestärkendem Lernen oder Nachahmung und führt das fertige Modell im Spiel aus.
wofuer: Unity-Spiele, deren Gegner oder Figuren gelernt statt von Hand beschrieben werden.
version: 4.2.0
versionsdatum: 2026-10-30
lizenz: Apache-2.0
quelle: https://packages.unity.com/com.unity.ml-agents | https://raw.githubusercontent.com/Unity-Technologies/ml-agents/release_23_tag/Readme.md | https://download.packages.unity.com/com.unity.ml-agents/-/com.unity.ml-agents-4.2.0.tgz
abruf: 2026-12-26
beleg: stark
fallstricke: Das Training läuft getrennt vom Spiel mit Python-Werkzeugen; Register (4.2.0) und GitHub-Release (release_23 von 2025) laufen zeitlich auseinander.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-52
art: erkenntnis
was: Die in Chrome eingebaute Prompt API nutzt ein mitgeliefertes Modell (Gemini Nano), das beim ersten Zugriff geladen wird; sie verlangt ein Desktop-System oder Chromebook Plus, mindestens 22 GB freien Platz und entweder mehr als 4 GB Grafikspeicher oder 16 GB RAM mit 4 Kernen.
wofuer: Web-Spiele, die ein Sprachmodell ohne eigenen Download erwägen.
quelle: https://developer.chrome.com/docs/ai/prompt-api
abruf: 2026-12-26
beleg: stark
fallstricke: Chrome für Android und iOS werden laut Doku für diese Schnittstelle noch nicht unterstützt; andere Browser können andere Bedingungen haben, also braucht das Spiel einen Ersatzweg.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-53
art: fallstrick
was: Eine Systemanweisung allein hält Geheimnisse einer Sprachmodell-Figur nicht sicher: In einem Versuch gaben 3 von 30 Manipulations-Eingaben (prompt injection) das Geheimnis preis.
wofuer: Spiele, in denen eine Modell-Figur Wissen hüten oder Regeln durchsetzen soll.
quelle: https://arxiv.org/pdf/2508.19288
abruf: 2026-12-26
beleg: mittel
fallstricke: Kleiner Versuch mit einer Figur und einem Modell; die Quote ist nicht übertragbar.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-54
art: erkenntnis
was: Eine Übersichtsstudie über 42 Arbeiten zu Sprachmodell-Figuren nennt Antwortzeiten von 2,6 bis 15 Sekunden.
wofuer: Früh prüfen, ob das Spiel solche Wartezeiten verträgt.
quelle: https://arxiv.org/abs/2611.05427
abruf: 2026-12-26
beleg: mittel
fallstricke: Gelesen wurde die Zusammenfassung; Messaufbauten der einzelnen Arbeiten sind hier nicht geprüft.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T15-55
art: fallstrick
was: Auch Modell-Gewichte haben eigene Bedingungen: Die Llama-3.3-Lizenz verlangt bei Weitergabe unter anderem eine Kopie der Lizenz und den sichtbaren Hinweis „Built with Llama“.
wofuer: Spiele, die ein Modell mitliefern oder zum Download anbieten.
quelle: https://raw.githubusercontent.com/meta-llama/llama-models/main/models/llama3_3/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Gilt für diese Modellfamilie; jede andere Modell-Lizenz einzeln lesen. Offenlegung gegenüber Stores: siehe Thema T20.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```
