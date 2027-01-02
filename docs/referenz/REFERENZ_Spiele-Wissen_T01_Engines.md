> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T01: Engines und Frameworks

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Web 2D, Web 3D, native Engines, Fantasy-Konsolen und Mini-Engines, Auswahl-Kriterien.

**Suchbegriffe (2026-12-26):** awesome game development github list engines | HTML5 2D game engine comparison 2026 | Godot release policy supported versions | Unity LTS support releases Unity 6 end of support | Unreal Engine license royalty 5% $1 million threshold seat price | fantasy console PICO-8 TIC-80 WASM-4 comparison limits | how to choose a game engine criteria study game developers | WebGL WebGPU 3D game engine three.js babylon.js PlayCanvas | academic study game engine selection developers 2024 2025 empirical game engines usage Steam analysis (außerdem direkt nachgeschlagen: Paket-Register, GitHub-Releases und Doku der gefundenen Engines).

Welche Engines und Frameworks es gibt und was damit erprobt ist. Die Einträge vergleichen und belegen, sie wählen keine Engine für ein Spiel.

## Web 2D

```spielwissen
kennung: SW-T01-01
art: werkzeug
was: Phaser ist eine 2D-Engine für Browser-Spiele.
wofuer: Browser-Spiele in 2D mit TypeScript.
version: 3.90.0
versionsdatum: nicht erhoben
lizenz: MIT
quelle: https://registry.npmjs.org/phaser | https://docs.phaser.io/phaser/getting-started/what-is-phaser
abruf: 2026-12-29
beleg: stark
fallstricke: Ein Aussehen, das auf der Prototyp-Darstellung aufbaut, taugt nicht als Vorlage für die Ziel-Grafik (SW-T02-03).
erprobt_in: ein eigenes Spiel (nicht öffentlich)
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T01-05
art: werkzeug
was: Phaser 4 ist die neue Hauptversion des 2D-Frameworks für Browser-Spiele mit WebGL- und Canvas-Darstellung; der WebGL-Renderer wurde in 4.0 von Grund auf neu gebaut.
wofuer: Neue Browser-Spiele in 2D mit JavaScript oder TypeScript; Bestandsprojekte auf Phaser 3 vor einem Umstieg.
version: 4.3.0
versionsdatum: 2026-12-10
lizenz: MIT
quelle: https://registry.npmjs.org/phaser | https://github.com/phaserjs/phaser/releases/tag/v4.0.0 | https://github.com/phaserjs/phaser
abruf: 2026-12-26
beleg: stark
fallstricke: Das alte Pipeline-System aus Version 3 wurde ersetzt; für den Umstieg gibt es eine Migrations-Anleitung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-06
art: fallstrick
was: Der Anbieter von Phaser warnt selbst, dass KI-Helfer mehr Phaser-3- als Phaser-4-Code kennen und leicht Code schreiben, der unter Version 4 nicht läuft; er legt dafür Anleitungs-Dateien für Agenten („Skills“) bei.
wofuer: Spiele, deren Code KI-Helfer schreiben, bei jedem Werkzeug mit jungem Versionssprung.
quelle: https://github.com/phaserjs/phaser
abruf: 2026-12-26
beleg: schwach
fallstricke: Anbieter-Aussage ohne Messung. Eigener Schluss: Bei jeder Engine die verwendete Version im Helfer-Auftrag nennen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-07
art: werkzeug
was: PixiJS ist eine Darstellungs-Bibliothek für das Web mit Szenenbaum, Asset-Lader und Maus- und Touch-Eingabe; sie zeichnet mit WebGL und wahlweise WebGPU (neuere Grafik-Schnittstelle des Browsers).
wofuer: Browser-Spiele, die eine schnelle 2D-Darstellung wollen und den Spiel-Aufbau selbst bestimmen.
version: 8.24.0
versionsdatum: 2026-12-18
lizenz: MIT
quelle: https://registry.npmjs.org/pixi.js | https://pixijs.com/8.x/guides/getting-started/intro
abruf: 2026-12-26
beleg: stark
fallstricke: Die Funktionsliste der Einführung nennt keine Physik (eigener Schluss: Physik-Bibliothek getrennt wählen, siehe T05).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-08
art: werkzeug
was: KAPLAY ist eine 2D-Spiele-Bibliothek für JavaScript und TypeScript mit eigenem Editor im Browser.
wofuer: Kleine Browser-Spiele, Lernprojekte und schnelle Proben.
version: 3001.0.19
versionsdatum: 2025-06-15
lizenz: MIT
quelle: https://registry.npmjs.org/kaplay | https://github.com/kaplayjs/kaplay/releases/tag/4000.0.0-alpha.28 | https://github.com/kaplayjs/kaplay
abruf: 2026-12-26
beleg: stark
fallstricke: Im Paket-Register ist 3001.0.19 (2025-06-15) die neueste Fassung; das jüngste GitHub-Release ist eine Vorabversion 4000.0.0-alpha.28 (2026-12-08). Vor dem Start festlegen, welche Linie gilt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-09
art: werkzeug
was: Excalibur ist eine 2D-Engine in TypeScript für HTML5-Canvas und hat Version 1.0 erreicht, die das Projekt als produktionsreif und nach Versionsregeln (SemVer) gepflegt bezeichnet.
wofuer: Browser-Spiele in 2D mit TypeScript.
version: 1.0.1
versionsdatum: 2026-11-13
lizenz: BSD-2-Clause
quelle: https://registry.npmjs.org/excalibur | https://github.com/excaliburjs/Excalibur
abruf: 2026-12-26
beleg: stark
fallstricke: „Produktionsreif“ ist die Aussage des Projekts selbst.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-10
art: werkzeug
was: LittleJS ist eine kleine HTML5-Engine mit 2D- und 3D-Darstellung, Physik, Partikeln, Ton und Eingabe; TypeScript-Typen liegen bei.
wofuer: Kleine Browser-Spiele und Größen-Wettbewerbe wie js13k (Spiele in sehr kleinen ZIP-Dateien).
version: 1.31.5
versionsdatum: 2026-12-18
lizenz: MIT
quelle: https://registry.npmjs.org/littlejsengine | https://github.com/KilledByAPixel/LittleJS | https://github.com/KilledByAPixel/LittleJS/releases
abruf: 2026-12-26
beleg: stark
fallstricke: Das Paket-Register steht bei 1.31.5 (2026-12-18), das jüngste GitHub-Release bei v1.31.0 (2026-11-20). Größenangaben des Projekts (kleines 2D-Spiel etwa 29 KB gepackt) sind eigene Messungen des Anbieters.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-11
art: werkzeug
was: Kontra.js ist eine sehr kleine JavaScript-Bibliothek für Spiele, ausgelegt auf den Größen-Wettbewerb js13kGames.
wofuer: Kleinst-Spiele mit harter Größen-Grenze.
version: 10.0.2
versionsdatum: 2024-08-25
lizenz: MIT
quelle: https://registry.npmjs.org/kontra | https://github.com/straker/kontra
abruf: 2026-12-26
beleg: stark
fallstricke: Die letzte Veröffentlichung ist von August 2024 (mehr als zwei Jahre alt).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-12
art: werkzeug
was: melonJS ist eine HTML5-Engine für 2D und 3D, die mit WebGPU, WebGL 2 oder Canvas zeichnet und Karten aus dem Kachel-Editor Tiled lädt.
wofuer: Browser-Spiele, besonders mit Kachel-Karten.
version: 20.24.2
versionsdatum: 2026-12-25
lizenz: MIT
quelle: https://registry.npmjs.org/melonjs | https://github.com/melonjs/melonJS
abruf: 2026-12-26
beleg: stark
fallstricke: Sehr häufige Veröffentlichungen (laut Paket-Register acht Fassungen vom 7. bis 25. Dezember 2026); die Funktionsbeschreibung stammt vom Anbieter.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-13
art: werkzeug
was: GDevelop ist eine quelloffene Baukasten-Engine ohne Programmieren (Ereignis-System) für 2D-, 3D- und Mehrspieler-Spiele auf Web, Desktop und Mobil.
wofuer: Spiele, die ohne Code oder mit wenig Code entstehen.
version: 5.7.290
versionsdatum: 2026-12-21
lizenz: MIT (Kern, Engine, Editor, Erweiterungen)
quelle: https://github.com/4ian/GDevelop/releases/tag/v5.7.290 | https://github.com/4ian/GDevelop/blob/master/LICENSE.md | https://gdevelop.io/pricing | https://gdevelop.io/
abruf: 2026-12-26
beleg: stark
fallstricke: Engine, Editor und Erweiterungen sind MIT-lizenziert; wer ein GDevelop-Konto für eine Firma oder Kunden-Firma mit mehr als 50 000 US-Dollar Umsatz oder eingeworbenem Kapital in den letzten 12 Monaten nutzt, muss laut Preisseite das Pro-Abo nehmen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-14
art: werkzeug
was: Construct 3 ist ein kommerzieller Spiele-Baukasten im Abo, der laut einer auf der Preisseite zitierten Nutzerstimme im Browser läuft und mit einem Ereignis-System arbeitet.
wofuer: Spiele aus dem Baukasten, wenn ein Abo tragbar ist.
version: nicht erhoben
versionsdatum: nicht angegeben
lizenz: proprietär (Abo)
quelle: https://www.construct.net/en/make-games/buy-construct
abruf: 2026-12-26
beleg: schwach
fallstricke: Die Personal-Lizenz ist laut Preisseite nicht für Firmen mit mehr als 50 000 US-Dollar Jahresumsatz (erzielt oder für das laufende Jahr erwartet) oder über 100 000 US-Dollar Vermögen; Preise je Platz waren im Seitentext nicht lesbar.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Web 3D

```spielwissen
kennung: SW-T01-15
art: werkzeug
was: three.js ist eine allgemeine 3D-Bibliothek für das Web (eigener Schluss: keine vollständige Spiel-Engine) mit WebGL- und WebGPU-Darstellung.
wofuer: Browser-Spiele in 3D, bei denen Spielschleife, Eingabe und Physik selbst gewählt werden.
version: 0.188.0 (r188)
versionsdatum: 2026-12-21
lizenz: MIT
quelle: https://registry.npmjs.org/three | https://github.com/mrdoob/three.js | https://github.com/mrdoob/three.js/releases/tag/r188
abruf: 2026-12-26
beleg: stark
fallstricke: Die Versionen zählen als 0.x (r-Nummern) hoch; eigener Schluss: jedes Update wie einen möglichen Bruch prüfen und die Version festhalten (T21).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-16
art: fallstrick
was: Der neue WebGPURenderer von three.js fällt ohne WebGPU auf WebGL 2 zurück, unterstützt aber weder ShaderMaterial noch onBeforeCompile noch EffectComposer und gilt laut Handbuch noch als experimentell.
wofuer: 3D-Browser-Spiele mit eigenen Shadern oder Nachbearbeitungs-Effekten, vor der Renderer-Wahl.
quelle: https://threejs.org/manual/pages/webgpurenderer
abruf: 2026-12-26
beleg: stark
fallstricke: Eigene Shader müssen auf Knoten-Materialien und TSL (Shader-Sprache von three.js) umgeschrieben werden; für reine WebGL-2-Anwendungen empfiehlt das Handbuch weiter den WebGLRenderer. Renderer-Tiefe: T05.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-17
art: werkzeug
was: Babylon.js ist eine quelloffene Spiel- und Darstellungs-Engine als JavaScript-Framework.
wofuer: Browser-Spiele in 3D, die mehr Engine-Funktionen mitbringen sollen als eine reine Darstellungs-Bibliothek.
version: 9.40.0
versionsdatum: 2026-12-14
lizenz: Apache-2.0
quelle: https://registry.npmjs.org/@babylonjs/core | https://github.com/BabylonJS/Babylon.js
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-18
art: werkzeug
was: PlayCanvas Engine ist eine quelloffene Web-Grafik-Engine auf WebGPU und WebGL 2 für 2D- und 3D-Spiele.
wofuer: Browser-Spiele in 3D, optional mit dem zugehörigen Online-Editor.
version: 2.25.0
versionsdatum: 2026-12-17
lizenz: MIT
quelle: https://registry.npmjs.org/playcanvas | https://github.com/playcanvas/engine
abruf: 2026-12-26
beleg: stark
fallstricke: Geprüft sind nur die quelloffene Engine und ihre Lizenz; Bedingungen des Online-Editors wurden nicht gelesen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-19
art: werkzeug
was: A-Frame ist ein Web-Framework auf three.js, das 3D-, AR- und VR-Szenen in HTML-Schreibweise beschreibt (WebXR: Browser-Schnittstelle für VR/AR-Geräte).
wofuer: 3D-Erlebnisse und Spiele mit VR- oder AR-Brillen im Browser.
version: 1.8.0
versionsdatum: 2026-06-23
lizenz: MIT
quelle: https://registry.npmjs.org/aframe | https://github.com/aframevr/aframe
abruf: 2026-12-26
beleg: stark
fallstricke: Seit 1.8.0 (Juni 2026) keine neuere Veröffentlichung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-20
art: werkzeug
was: React Three Fiber stellt three.js-Szenen als React-Bausteine dar.
wofuer: 3D-Browser-Spiele in Projekten, die ohnehin React nutzen.
version: 9.8.2
versionsdatum: 2026-10-14
lizenz: MIT
quelle: https://registry.npmjs.org/@react-three%2Ffiber | https://r3f.docs.pmnd.rs/getting-started/introduction
abruf: 2026-12-26
beleg: stark
fallstricke: Die Hauptversion ist an die React-Version gekoppelt (9 passt zu React 19); Version 10 mit WebGPU ist laut Doku noch Alpha (das Paket-Register führt seit 2026-12-05 auch eine 10.0.0-beta.1).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## native Engines

```spielwissen
kennung: SW-T01-02
art: erkenntnis
was: Eigene kurze Engine-Versuche liefen mit Godot 4.7.2, Unity 6000.6.8f1 und Unreal 5.8 (Werkzeugkette VS 2026, MSVC 14.51, Windows-SDK 10.0.26100); die Messprotokolle sind nicht öffentlich.
wofuer: Anhaltspunkt, mit welchen Versionsständen eine native Engine probeweise aufgesetzt wurde, bevor ein Spiel eine prüft.
quelle: eigene Erfahrung, nicht öffentlich
abruf: 2026-12-04
beleg: schwach
fallstricke: Die Versuche gelten für die damaligen Versionen und den damaligen Rechner.
erprobt_in: ein eigenes Spiel (nicht öffentlich)
geprueft: 2026-12-04
```

```spielwissen
kennung: SW-T01-04
art: werkzeug
was: Unreal Assistant Panel: Im Unreal Editor lässt sich statt des Unreal-Assistant-Dienstes ein eigener Agent (Claude Code, Codex, Cursor, OpenCode, Antigravity oder eigener ACP-Befehl) betreiben; er spricht über ACP, der Editor bindet ihn an den Unreal-MCP-Server.
wofuer: Unreal-Projekte, in denen KI-Agenten Editor-Werkzeuge und Blueprints bedienen sollen.
version: Doku-Stand Unreal Engine 5.9
versionsdatum: nicht angegeben
lizenz: nicht angegeben
quelle: https://dev.epicgames.com/documentation/unreal-engine/run-external-ai-agents-in-the-unreal-assistant-panel-in-unreal-engine | https://dev.epicgames.com/community/assistant/unreal-engine (Web-Seite „Epic Assistant for Unreal Engine“, nur Titel abrufbar)
abruf: 2026-12-25
beleg: stark
fallstricke: Der MCP-Server hat keine Authentifizierung: jeder lokale Prozess und jede Browser-Seite von localhost kann die Editor-Werkzeuge aufrufen. Nötig sind die Plugins Unreal Assistant und Unreal MCP sowie All Toolsets oder einzelne Toolset-Plugins; npm-Adapter brauchen Node.js LTS.
erprobt_in: nicht erprobt
geprueft: 2026-12-25
```

```spielwissen
kennung: SW-T01-21
art: werkzeug
was: Godot ist eine freie 2D- und 3D-Engine mit eigener Skriptsprache GDScript und wahlweise C#.
wofuer: Spiele aller Gattungen ohne Lizenzgebühr.
version: 4.8
versionsdatum: 2026-12-10
lizenz: MIT
quelle: https://github.com/godotengine/godot/releases/tag/4.8-stable | https://godotengine.org/license/ | https://docs.godotengine.org/en/stable/tutorials/scripting/c_sharp/index.html | https://github.com/godotengine/godot
abruf: 2026-12-26
beleg: stark
fallstricke: C# braucht eine eigene .NET-Fassung des Editors. Die MIT-Lizenz verlangt, den Lizenztext mitzugeben (T20).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-22
art: fallstrick
was: Godot hat keine Langzeit-Versionen (LTS): Stand Dezember 2026 werden 4.8 und 4.7 voll gepflegt, 4.6 nur noch für Sicherheit und Plattformen, 4.5 und älter der 4er-Reihe nicht mehr; aus der 3er-Reihe wird 3.6 noch gepflegt.
wofuer: Spiele, die über viele Monate auf einer Engine-Version entstehen.
quelle: https://docs.godotengine.org/en/stable/about/release_policy.html
abruf: 2026-12-26
beleg: stark
fallstricke: Wer auf einer alten Nebenversion bleibt, bekommt irgendwann keine Fehlerbehebungen mehr; Upgrades einplanen. Gemessene ältere eigene Versuche liefen mit 4.7.2 (SW-T01-02).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-23
art: fallstrick
was: Godot-4-Projekte in C# lassen sich laut Doku derzeit nicht ins Web exportieren; der Web-Export braucht WebGL 2 und nutzt den Darstellungs-Weg „Compatibility“, nicht Forward+ oder Mobile.
wofuer: Spiele, die auch im Browser laufen sollen, vor der Wahl der Skriptsprache und der Grafik.
quelle: https://docs.godotengine.org/en/stable/tutorials/export/exporting_for_web.html
abruf: 2026-12-26
beleg: stark
fallstricke: Mehrere Threads im Web verlangen besondere Server-Kopfzeilen; seit 4.3 gibt es einen Ein-Thread-Export. Export-Tiefe: T03.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-24
art: erkenntnis
was: Konsolen-Fassungen von Godot kommen heute über Portierungs-Firmen und Middleware (etwa W4 Games für Switch, Xbox Series und PS5); eine gespendete Portierungs-Technik soll laut Godot im Lauf von 2027 ausgerollt werden.
wofuer: Spiele mit möglichem Konsolen-Ziel.
quelle: https://godotengine.org/consoles/
abruf: 2026-12-26
beleg: stark
fallstricke: Die 2027-Angabe ist eine Ankündigung, kein verfügbarer Stand.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-25
art: werkzeug
was: Unity ist eine kommerzielle 2D- und 3D-Engine; 6.3 LTS wird bis Dezember 2027 gepflegt, 6.7 LTS ist erschienen (zwei Jahre Pflege).
wofuer: Spiele für viele Plattformen mit großem Funktionsumfang.
version: 6000.7.0f1
versionsdatum: 2026-12-09
lizenz: proprietär (Abo, siehe Preis-Eintrag)
quelle: https://unity.com/releases/unity-6 | https://unity.com/releases/unity-6/support | https://unity.com/releases/editor/whats-new/6000.7.0f1 | https://unity.com/products
abruf: 2026-12-26
beleg: stark
fallstricke: 6.0 LTS lief laut Support-Seite bis Oktober 2026 (Enterprise ein Jahr länger). Ältere eigene Versuche liefen mit 6000.6.8f1 (SW-T01-02).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-26
art: fallstrick
was: Unity Personal ist kostenlos, Unity Pro ist für Firmen mit mehr als 200 000 US-Dollar Jahresumsatz oder Finanzierung Pflicht, Enterprise über 25 Millionen; Konsolen-Ausgabe steht in der Preisübersicht erst ab Pro.
wofuer: Jedes Spiel, bei dem Umsatz oder Konsolen möglich sind.
quelle: https://unity.com/products | https://unity.com/blog/unity-is-canceling-the-runtime-fee
abruf: 2026-12-26
beleg: stark
fallstricke: Die 2024 angekündigte Gebühr je Installation („Runtime Fee“) wurde für Spiele zurückgenommen; Preise und Schwellen können sich jährlich ändern. Lizenz-Tiefe: T20.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-27
art: werkzeug
was: Unreal Engine ist eine kommerzielle, in C++ geschriebene 3D-Engine mit einsehbarem Quelltext; laut Sekundärquellen fallen üblicherweise 5 Prozent Umsatzbeteiligung erst oberhalb von 1 Million US-Dollar Lebenszeit-Umsatz je Projekt an, laut Wikipedia nicht für Spiele, die nur im Epic Games Store erscheinen.
wofuer: 3D-Spiele mit hohem Grafik-Anspruch auf PC und Konsole.
version: 5.8
versionsdatum: nicht erhoben
lizenz: proprietär (Umsatzbeteiligung)
quelle: https://en.wikipedia.org/wiki/Unreal_Engine | https://developers.meta.com/vr/documentation/unreal/unreal-oculus-license/
abruf: 2026-12-26
beleg: mittel
fallstricke: Epics Lizenzseite ließ sich nicht öffnen (403); Bedingungen vor Entscheidungen dort selbst lesen (T20). Laut Wikipedia sollen in Unreal Engine 6 die Blueprints (Bild-Programmierung) mit der Zeit durch Verse ersetzt werden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-28
art: fallstrick
was: Für Unreal Engine 4 gibt es für den Web-Export (HTML5) eine von der Gemeinschaft betreute Plattform-Erweiterung.
wofuer: Spiele, die im Browser laufen sollen.
quelle: https://github.com/UnrealEngineHTML5/Documentation
abruf: 2026-12-26
beleg: mittel
fallstricke: Eigener Schluss: Einen offiziellen Web-Export für Unreal Engine 5 nicht voraussetzen; er wurde hier nicht belegt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-29
art: werkzeug
was: Defold ist eine Engine mit Editor und Lua-Skripten für Desktop, Mobil, Web und Konsole.
wofuer: Kleine bis mittlere Spiele, vor allem 2D, mit kleinen Web-Builds als Ziel.
version: 1.14.2
versionsdatum: 2026-12-10
lizenz: Defold License
quelle: https://github.com/defold/defold/releases/tag/1.14.2 | https://defold.com/license/ | https://defold.com/product/ | https://defold.com/manuals/html5/
abruf: 2026-12-26
beleg: stark
fallstricke: Eigene Lizenz (aus Apache 2.0 abgeleitet): Spiele dürfen verkauft werden, Editor und Engine selbst nicht. Die Web-Fassung mit Threads braucht besondere Server-Kopfzeilen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-30
art: werkzeug
was: GameMaker ist eine Spiele-Engine, für nicht-kommerzielle Nutzung kostenlos; wer mit dem Spiel Geld verdienen will, braucht eine kommerzielle Lizenz (Professional einmalig 99,99 US-Dollar), Konsolen-Export ein Enterprise-Abo.
wofuer: Spiele, die mit einer fertigen Entwicklungs-Umgebung entstehen.
version: 2026.1.1 (LTS)
versionsdatum: nicht erhoben (Release-Seite nennt nur November 2026)
lizenz: proprietär
quelle: https://gamemaker.io/en/get | https://releases.gamemaker.io/
abruf: 2026-12-26
beleg: stark
fallstricke: Es gibt eine LTS-Linie (nur kritische Fehlerbehebungen) und eine schnelle Beta-Linie; die Linie bewusst wählen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-31
art: werkzeug
was: LÖVE ist ein freies 2D-Framework, in dem man Spiele in Lua programmiert, für Windows, macOS, Linux, Android und iOS.
wofuer: Kleine 2D-Spiele, Prototypen und Game-Jams.
version: 11.5
versionsdatum: 2023-12-03
lizenz: zlib/libpng
quelle: https://love2d.org/ | https://github.com/love2d/love/releases/tag/11.5
abruf: 2026-12-26
beleg: stark
fallstricke: Letzte Veröffentlichung Dezember 2023; die Startseite nennt kein Web als Ziel.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-32
art: werkzeug
was: Bevy ist eine datengetriebene Engine in Rust (ECS: Objekte aus Daten-Bausteinen und Systemen) für 2D und 3D.
wofuer: Rust-Projekte, die häufige Brüche in Kauf nehmen können.
version: 0.20.1
versionsdatum: 2026-10-28
lizenz: MIT oder Apache-2.0
quelle: https://github.com/bevyengine/bevy/releases/tag/v0.20.1 | https://bevy.org/learn/quick-start/introduction/
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Projekt etwa alle drei Monate brechende Änderungen, Funktionen fehlen noch; die Einführung selbst rät bei großen Projekten zu einer reiferen Engine.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-33
art: werkzeug
was: raylib ist eine schlanke C-Bibliothek zum Spiele-Programmieren ohne Editor, unter anderem für Desktop, Android und Web.
wofuer: Lernen, Prototypen und Werkzeuge, bei denen alles im Code entsteht.
version: 6.2
versionsdatum: 2026-10-15
lizenz: zlib
quelle: https://github.com/raysan5/raylib/releases/tag/6.2 | https://github.com/raysan5/raylib
abruf: 2026-12-26
beleg: stark
fallstricke: Kein Editor und keine visuellen Hilfen (laut Projekt gewollt).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-34
art: werkzeug
was: MonoGame ist ein C#-Framework (Nachbau von Microsoft XNA) für Desktop, Mobil und (für registrierte Entwickler) Konsolen.
wofuer: C#-Spiele, die auf einem Framework statt auf einer Editor-Engine bauen.
version: 3.8.6.1
versionsdatum: 2026-11-04
lizenz: Ms-PL
quelle: https://github.com/MonoGame/MonoGame/releases/tag/v3.8.6.1 | https://github.com/MonoGame/MonoGame | https://github.com/MonoGame/MonoGame/blob/develop/LICENSE.txt
abruf: 2026-12-26
beleg: stark
fallstricke: Die Liste der unterstützten Plattformen vor der Wahl lesen; einzelne Code-Teile und Fremd-Bibliotheken stehen nicht unter Ms-PL.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-35
art: werkzeug
was: FNA ist ein Nachbau der XNA-4-Laufzeit, der sich auf genaue Nachbildung für den Desktop richtet.
wofuer: Pflege und Portierung von XNA-Spielen.
version: 26.12
versionsdatum: 2026-12-01
lizenz: Ms-PL
quelle: https://github.com/FNA-XNA/FNA/releases/tag/26.12 | https://github.com/FNA-XNA/FNA | https://github.com/FNA-XNA/FNA/blob/master/licenses/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Teile stehen unter anderen Lizenzen (MSPL/LGPL, MIT).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-36
art: werkzeug
was: libGDX ist ein Java-Framework auf OpenGL für Desktop, Android, iOS und Web.
wofuer: Java- oder JVM-Spiele mit Mobil-Ziel.
version: 1.14.2
versionsdatum: 2026-06-05
lizenz: Apache-2.0
quelle: https://github.com/libgdx/libgdx/releases/tag/1.14.2 | https://github.com/libgdx/libgdx
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-37
art: werkzeug
was: Stride ist eine quelloffene C#-Engine mit Editor, ausgelegt auf realistische Darstellung und VR.
wofuer: 3D-Spiele in C# ohne Lizenzgebühr.
version: 4.4.5
versionsdatum: 2026-12-25
lizenz: MIT
quelle: https://github.com/stride3d/stride/releases/tag/releases/4.4.5 | https://github.com/stride3d/stride
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-38
art: werkzeug
was: O3DE (Open 3D Engine) ist eine quelloffene 3D-Engine ohne Gebühren für große 3D-Welten und Simulationen.
wofuer: Aufwendige 3D-Projekte; für kleine Spiele eigener Schluss: viel Einrichtung.
version: 2610.0
versionsdatum: 2026-11-20
lizenz: Apache-2.0 oder MIT
quelle: https://github.com/o3de/o3de/releases/tag/2610.0 | https://github.com/o3de/o3de | https://github.com/o3de/o3de/blob/development/LICENSE.txt
abruf: 2026-12-26
beleg: stark
fallstricke: Die Anleitung beschreibt den Bau aus dem Quelltext.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-39
art: werkzeug
was: SDL (Simple DirectMedia Layer) ist eine C-Bibliothek für Bild, Ton, Eingabe und Grafik-Zugang; sie ist eine Bibliothek, keine Engine.
wofuer: Eigene Engines und Portierungen.
version: 3.4.22
versionsdatum: 2026-12-01
lizenz: zlib
quelle: https://github.com/libsdl-org/SDL/releases/tag/release-3.4.22 | https://github.com/libsdl-org/SDL | https://en.wikipedia.org/wiki/Simple_DirectMedia_Layer
abruf: 2026-12-26
beleg: mittel
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-40
art: werkzeug
was: Ren'Py ist eine Engine für Visual Novels (bildgestützte Erzähl-Spiele).
wofuer: Text- und dialoglastige Spiele.
version: 8.6.2.26112614
versionsdatum: 2026-11-27
lizenz: MIT, Teile LGPL
quelle: https://github.com/renpy/renpy/releases/tag/8.6.2.26112614 | https://www.renpy.org/doc/html/license.html
abruf: 2026-12-26
beleg: stark
fallstricke: Überwiegend MIT, Teile unter LGPL: Spiele müssen so verteilt werden, dass die LGPL erfüllt ist (T20).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-41
art: werkzeug
was: pygame-ce ist die von der Gemeinschaft gepflegte Fassung der Python-Spielebibliothek pygame, aufgebaut auf SDL.
wofuer: Lern- und Kleinprojekte in Python.
version: 2.5.9
versionsdatum: 2026-12-24
lizenz: LGPL-2.1-or-later
quelle: https://github.com/pygame-community/pygame-ce/releases/tag/2.5.9 | https://github.com/pygame-community/pygame-ce
abruf: 2026-12-26
beleg: stark
fallstricke: LGPL verlangt Sorgfalt beim Verpacken (T20).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Fantasy-Konsolen und Mini-Engines

```spielwissen
kennung: SW-T01-42
art: werkzeug
was: PICO-8 ist eine Fantasy-Konsole (erfundene Kleinst-Konsole mit festen Grenzen): 128x128 Bildpunkte, 16 Farben, 4 Ton-Kanäle, Module mit 32k Daten, Lua mit höchstens 8192 Code-Einheiten.
wofuer: Sehr kleine Spiele, Proben von Ideen und Game-Jams; Ausgabe auch als HTML.
version: 0.2.7
versionsdatum: nicht angegeben
lizenz: nicht angegeben
quelle: https://www.lexaloffle.com/dl/docs/pico-8_manual.html | https://www.lexaloffle.com/pico-8.php?page=faq
abruf: 2026-12-26
beleg: stark
fallstricke: Die Grenzen sind hart; ein Spiel, das darüber wächst, muss neu gebaut werden (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-43
art: werkzeug
was: TIC-80 ist eine quelloffene Fantasy-Konsole mit 240x136 Bildpunkten, 16 Farben, 4 Ton-Kanälen und 64 KB Code in Lua, JavaScript, Python und weiteren Sprachen; Export unter anderem als HTML und für Windows, Linux und macOS.
wofuer: Kleinst-Spiele mit etwas mehr Bildfläche und Sprachwahl.
version: 1.4.1
versionsdatum: 2026-10-27
lizenz: MIT
quelle: https://tic80.com/learn | https://github.com/nesbox/TIC-80/releases/tag/v1.4.1 | https://github.com/nesbox/TIC-80
abruf: 2026-12-26
beleg: stark
fallstricke: Manche Funktionen (etwa Textformate für Module) gehören zur PRO-Fassung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-44
art: werkzeug
was: WASM-4 ist eine Fantasy-Konsole für WebAssembly-Spiele: 160x160 Bildpunkte, 4 Farben, 64 KB Modul-Grenze, 1024 Byte Speicherplatz; jede Sprache, die nach WebAssembly übersetzt, ist nutzbar.
wofuer: Kleinst-Spiele in Sprachen wie Rust, Go oder AssemblyScript.
version: 2.7.1
versionsdatum: 2024-12-13
lizenz: ISC
quelle: https://wasm4.org/docs/ | https://github.com/aduros/wasm4/releases/tag/v2.7.1 | https://github.com/aduros/wasm4/blob/main/LICENSE.txt
abruf: 2026-12-26
beleg: stark
fallstricke: Letzte Veröffentlichung Dezember 2024.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-45
art: werkzeug
was: Picotron ist eine „Fantasy-Workstation“ desselben Anbieters wie PICO-8: 480x270 Bildpunkte, 64 Farben, Lua, Ausgabe als HTML oder Programm.
wofuer: Kleine Spiele, denen PICO-8 zu eng ist.
version: 0.3.0e
versionsdatum: nicht angegeben
lizenz: proprietär (eigener Schluss: kostenpflichtiges Produkt)
quelle: https://www.lexaloffle.com/picotron.php
abruf: 2026-12-26
beleg: stark
fallstricke: Frühe Versionsnummer 0.3; kostenpflichtig (19,99 US-Dollar).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-46
art: werkzeug
was: Pyxel ist eine Retro-Engine für Python mit bewusst engen Grafik- und Ton-Grenzen.
wofuer: Kleine Retro-Spiele in Python.
version: 3.0.8
versionsdatum: 2026-12-16
lizenz: MIT
quelle: https://pypi.org/pypi/pyxel/json | https://github.com/kitao/pyxel/releases/tag/v3.0.8 | https://github.com/kitao/pyxel/blob/main/LICENSE | https://kitao.dev/pyxel/
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Website zeigt Pyxel nur 16 Farben und hat 4 Ton-Kanäle; weitere Grenzen wurden hier nicht erhoben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-47
art: werkzeug
was: microStudio ist eine freie, quelloffene Mini-Engine im Browser mit Export nach HTML5, Windows, Linux und macOS.
wofuer: Lernprojekte und kleine Spiele ohne Installation.
version: nicht erhoben
versionsdatum: nicht angegeben
lizenz: MIT
quelle: https://microstudio.dev/
abruf: 2026-12-26
beleg: stark
fallstricke: Angaben stammen vom Projekt selbst.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Auswahl-Kriterien

```spielwissen
kennung: SW-T01-03
art: erkenntnis
was: Kern-Weg-Test aus eigener Arbeit: Dasselbe gebündelte TypeScript-Regelprogramm spielte eine gespeicherte Partie in Node, Jint und QuickJS-NG mit gleicher Prüfsumme je Schritt nach; Urteil mit Einschränkung: Das unveränderte Bündel in eingebetteter Laufzeit ist vor der Übersetzung nach C# oder C++ der bevorzugte Ausgangspunkt, ohne Entscheidung für eines der beiden Ziele.
wofuer: Spiele, deren Regel-Kern in TypeScript entsteht und später in eine native Engine soll.
quelle: eigene Erfahrung, nicht öffentlich
abruf: 2026-12-04
beleg: schwach
fallstricke: Jint und QuickJS-NG waren bei großer Last nicht taktgerecht; ein echter Unity- oder Unreal-Host wurde nicht gemessen.
erprobt_in: ein eigenes Spiel (nicht öffentlich)
geprueft: 2026-12-04
```

```spielwissen
kennung: SW-T01-48
art: arbeitsweg
was: Vor der Engine-Wahl vier Punkte je Kandidat mit Quelle festhalten: Ziel-Plattformen samt Web- und Konsolen-Grenzen, Sprache, Kosten-Schwelle der Lizenz, Pflege-Dauer der Version.
wofuer: Jedes neue Spiel vor der ersten Zeile Code.
quelle: https://docs.godotengine.org/en/stable/tutorials/export/exporting_for_web.html | https://unity.com/products | https://docs.godotengine.org/en/stable/about/release_policy.html
abruf: 2026-12-26
beleg: schwach
fallstricke: Eigener Schluss aus den Einträgen dieser Datei, keine Studie.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-49
art: erkenntnis
was: Auswertung von über 13 000 Steam-Spielen (Video Game Insights): 2024 erschienen 51 Prozent mit Unity, 28 mit Unreal, 5 mit Godot, 4 mit GameMaker; beim Umsatz lagen eigene Engines bei 41, Unreal bei 31, Unity bei 26 Prozent.
wofuer: Einordnung, wie verbreitet eine Engine ist (Hilfe, Personal, Beispiele).
quelle: https://gamedevreports.substack.com/p/video-game-insights-game-engines
abruf: 2026-12-26
beleg: mittel
fallstricke: Zusammenfassung eines Anbieter-Berichts, Methode nicht geprüft; Verbreitung auf Steam sagt nichts über Eignung für ein Spiel oder über Web-Spiele.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-50
art: erkenntnis
was: In der GDC-Umfrage 2026 nannten 42 Prozent der Befragten Unreal und 30 Prozent Unity als Haupt-Engine; Godot kam bei neueren Indie-Studios auf 11 Prozent.
wofuer: Gegenprobe zu Steam-Zahlen.
quelle: https://gdconf.com/article/gdc-2026-state-of-the-game-industry-reveals-impact-of-layoffs-generative-ai-and-more/
abruf: 2026-12-26
beleg: mittel
fallstricke: Befragte Fachleute, kein Zählen von Spielen; widerspricht der Steam-Zählung (Unity vorn), weil anderes gemessen wird (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-51
art: arbeitsweg
was: Die kuratierte Liste magictools sammelt Werkzeuge zur Spieleentwicklung mit Lizenz-Zeichen und automatischer Link-Prüfung; sie taugt zum Finden von Kandidaten.
wofuer: Suche nach Engines und Werkzeugen, die man noch nicht kennt.
quelle: https://github.com/ellisonleao/magictools
abruf: 2026-12-26
beleg: schwach
fallstricke: Eine Liste ist kein Qualitäts-Urteil; jeden Fund an der eigenen Quelle prüfen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-52
art: fallstrick
was: Ein „quelloffen“ oder „kostenlos“ sagt nicht, dass keine Bedingungen gelten: GDevelop, Construct, Unity und GameMaker knüpfen Nutzung oder Abo an Umsatz oder Verkauf, Ren'Py enthält LGPL-Teile und pygame-ce steht unter der LGPL.
wofuer: Jedes Spiel, das veröffentlicht oder verkauft werden soll.
quelle: https://gdevelop.io/pricing | https://www.construct.net/en/make-games/buy-construct | https://unity.com/products | https://gamemaker.io/en/get | https://www.renpy.org/doc/html/license.html | https://github.com/pygame-community/pygame-ce
abruf: 2026-12-26
beleg: stark
fallstricke: Zusammenführung der Einträge dieser Datei; Lizenz-Tiefe in T20.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T01-53
art: luecke
was: Unabhängige Studie, die Auswahl-Kriterien für Spiel-Engines untersucht oder Engines vergleichend misst: gesucht mit ⟨how to choose a game engine criteria study game developers⟩ und ⟨academic study game engine selection developers 2024 2025 empirical game engines usage Steam analysis⟩, nichts gefunden (gefunden nur Praxis-Blogs, Markt-Zahlen und ein Preprint zur Godot-Verbreitung).
wofuer: Wer eine Wahl mit Studien begründen will, findet hier keine.
quelle: https://arxiv.org/html/2401.01909v2
abruf: 2026-12-26
beleg: schwach
fallstricke: Die Suche war kurz; eine Studie kann existieren.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```
