> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T05: Grafik und Physik

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Renderer, Shader und Effekte, Physik-Bibliotheken, 2D-Kollision.

**Suchbegriffe (2026-12-26):** WebGPU browser support status 2026 | PixiJS renderer WebGPU WebGL autoDetectRenderer preference docs | three.js WebGPURenderer TSL three shading language docs | tunneling continuous collision detection Box2D bullet Rapier CCD docs | spatial hash broadphase 2D collision detection tutorial SAT collision | cannon-es maintenance status unmaintained alternative 2026 | GLSL WGSL shader learning | SAT collision library JavaScript | matter.js planck.js rapier2d comparison 2D physics. Dazu gezielt gelesen (ohne Suche): Paket-Register npm, GitHub-Repos und die Doku von PixiJS, three.js, Godot, Rapier, Box2D, Jolt, MDN.

Bibliotheken für Darstellung und Physik. Sie legen keine 2D- oder 3D-Wahl für ein Spiel fest.

## Renderer

```spielwissen
kennung: SW-T05-01
art: werkzeug
was: three.js zeigt 3D-Szenen im Browser (WebGL).
wofuer: Browser-Spiele mit 3D.
version: 0.187.0
versionsdatum: 2026-10-30
lizenz: MIT
quelle: https://registry.npmjs.org/three | https://github.com/mrdoob/three.js
abruf: 2026-12-29
beleg: stark
fallstricke: Die nächste Version 0.188 liegt außerhalb des Fensters von postprocessing (SW-T05-04).
erprobt_in: nicht erprobt
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T05-07
art: erkenntnis
was: WebGPU (neuere Grafik-Schnittstelle des Browsers) gibt es in Chrome, Edge, Firefox und Safari (ab Version 26), aber nicht auf jeder Plattform: Firefox auf Linux, Android und Intel-Mac sowie Teile von Chromium auf Linux, Windows-ARM und Android sind noch nicht freigeschaltet.
wofuer: Jedes Browser-Spiel, das WebGPU nutzen will.
quelle: https://github.com/gpuweb/gpuweb/wiki/Implementation-Status | https://web.dev/blog/webgpu-supported-major-browsers
abruf: 2026-12-26
beleg: stark
fallstricke: Der Stand ändert sich laufend; „in allen großen Browsern“ heißt nicht „auf jedem Gerät“, deshalb einen WebGL-Rückweg einplanen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-08
art: fallstrick
was: Die WebGPU-Schnittstelle steht nur in sicheren Kontexten (HTTPS) zur Verfügung.
wofuer: Test auf Handy oder zweitem Rechner über das lokale Netz und Auslieferung im Web.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/WebGPU_API
abruf: 2026-12-26
beleg: stark
fallstricke: Eine Seite, die über eine einfache http-Adresse im Netz geöffnet wird, hat kein WebGPU.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-09
art: erkenntnis
was: Der „Compatibility Mode“ von WebGPU bringt Programme mit engeren Grenzen auf ältere Geräte und wird seit Chrome 146 ausgeliefert.
wofuer: WebGPU-Spiele, die auch ältere Geräte erreichen sollen.
quelle: https://webgpufundamentals.org/webgpu/lessons/webgpu-compatibility-mode.html
abruf: 2026-12-26
beleg: mittel
fallstricke: Er verlangt Rücksicht schon beim Bauen (etwa bei Texturansichten); Stand in anderen Browsern nicht erhoben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-10
art: werkzeug
was: PixiJS ist ein 2D-Renderer für den Browser mit den Wegen WebGL (empfohlen), WebGPU (experimentell) und Canvas 2D (Rückfall, experimentell).
wofuer: 2D-Spiele im Browser.
version: 8.24.0
versionsdatum: 2026-12-18
lizenz: MIT
quelle: https://registry.npmjs.org/pixi.js | https://pixijs.com/8.x/guides/components/renderers.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die Doku rät für Produktion zum WebGL-Renderer, weil Browser WebGPU uneinheitlich umsetzen; die Wahl steuert die Option `preference`.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-11
art: fallstrick
was: Der WebGPURenderer von three.js gilt laut Handbuch noch als experimentell; er fällt ohne WebGPU auf WebGL 2 zurück, unterstützt aber weder `ShaderMaterial`, `RawShaderMaterial`, `onBeforeCompile()` noch `EffectComposer`.
wofuer: three.js-Spiele vor der Wahl des Renderers.
quelle: https://threejs.org/manual/pages/webgpurenderer.html
abruf: 2026-12-26
beleg: stark
fallstricke: Ein späterer Wechsel heißt: eigene Shader und Nachbearbeitung neu schreiben; laut Handbuch ist je nach Szene der WebGLRenderer schneller oder vollständiger.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-12
art: fallstrick
was: three 0.188.0 ist am 2026-12-21 erschienen und liegt außerhalb der Vorgabe von postprocessing 6.39.6 (three >= 0.168.0 < 0.188.0), das am Abruftag die neueste stabile Fassung ist.
wofuer: Neues Projekt mit three und postprocessing.
quelle: https://registry.npmjs.org/three | https://registry.npmjs.org/postprocessing
abruf: 2026-12-26
beleg: stark
fallstricke: Ein Install ohne Versions-Pin holt eine unpassende three-Version; löst SW-T05-01 (dort noch 0.187.0) als Versionsstand ab.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-13
art: arbeitsweg
was: three.js rechnet Licht im linearen Farbraum: Farbtexturen brauchen `texture.colorSpace = SRGBColorSpace`, Datentexturen (etwa Normal-Maps) `NoColorSpace`, die Ausgabe stellt `outputColorSpace` ein.
wofuer: Jedes 3D-Spiel mit three.js, vor dem ersten Abstimmen von Farben und Licht.
quelle: https://threejs.org/manual/pages/color-management.html
abruf: 2026-12-26
beleg: stark
fallstricke: Bei Nachbearbeitung mit dem WebGLRenderer ist laut Handbuch ein eigener Ausgabe-Schritt (OutputPass) nötig.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-14
art: fallstrick
was: three.js gibt Geometrien, Materialien und Texturen nicht von selbst frei; dafür muss `dispose()` aufgerufen werden.
wofuer: Spiele mit Levelwechsel oder vielen kurzlebigen Objekten.
quelle: https://threejs.org/manual/pages/how-to-dispose-of-objects.html
abruf: 2026-12-26
beleg: stark
fallstricke: Speicher wächst mit jedem Wechsel; `renderer.info` hilft beim Nachzählen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-15
art: fallstrick
was: Ein Browser kann den WebGL-Kontext (die Verbindung zur Grafikkarte) entziehen; die Wiederherstellung wird nur gemeldet, wenn das Ereignis `webglcontextlost` mit `preventDefault()` behandelt wird.
wofuer: Jedes WebGL-Spiel, besonders mobil und bei langen Sitzungen.
quelle: https://registry.khronos.org/webgl/specs/latest/1.0/ | https://developer.mozilla.org/en-US/docs/Web/API/WEBGL_lose_context
abruf: 2026-12-26
beleg: stark
fallstricke: Mit der Erweiterung `WEBGL_lose_context` lässt sich der Verlust gezielt auslösen und testen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-16
art: arbeitsweg
was: Viele Zeichenaufrufe zu wenigen bündeln (Batching, Textur-Atlas) und im laufenden Spiel blockierende Abfragen wie `getError` und `getParameter` vermeiden.
wofuer: Spiele mit vielen Sprites oder Objekten über WebGL.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/WebGL_API/WebGL_best_practices
abruf: 2026-12-26
beleg: stark
fallstricke: Was eine Bibliothek selbst bündelt, ist je Bibliothek zu prüfen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-17
art: erkenntnis
was: Godot 4 kann für das Web nur den Compatibility-Renderer (WebGL 2.0) nutzen; Forward+ und Mobile laufen dort nicht, WebGPU wird nicht unterstützt.
wofuer: Godot-Projekte, die auch im Browser laufen sollen.
quelle: https://docs.godotengine.org/en/stable/tutorials/rendering/renderers.html | https://raw.githubusercontent.com/godotengine/godot-docs/stable/tutorials/export/exporting_for_web.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Effekte, die am Desktop mit Forward+ gebaut wurden, können im Web fehlen oder anders aussehen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-18
art: werkzeug
was: TWGL ist eine kleine Hilfsbibliothek, die das direkte Arbeiten mit WebGL kürzer macht.
wofuer: Eigene Zeichenwege ohne große 3D-Bibliothek.
version: 7.0.6
versionsdatum: 2026-12-21
lizenz: MIT
quelle: https://registry.npmjs.org/twgl.js | https://github.com/greggman/twgl.js
abruf: 2026-12-26
beleg: stark
fallstricke: Das README nennt als einzigen Zweck, die WebGL-Schnittstelle kürzer zu machen (ein Szenen-System ist also nicht zu erwarten, eigener Schluss), und rät für schnelle Ergebnisse zu three.js.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-19
art: werkzeug
was: OGL ist eine minimale WebGL-Bibliothek.
wofuer: Kleine Browser-Spiele oder Effekte, bei denen wenig Code geladen werden soll.
version: 1.0.11
versionsdatum: 2025-01-27
lizenz: Unlicense
quelle: https://registry.npmjs.org/ogl | https://github.com/oframe/ogl | https://api.github.com/repos/oframe/ogl
abruf: 2026-12-26
beleg: stark
fallstricke: Letzte npm-Fassung vom Januar 2025, der letzte Push im Repo war im April 2025.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Shader und Effekte

```spielwissen
kennung: SW-T05-03
art: werkzeug
was: postprocessing legt Bildeffekte (Glühen, Unschärfe) über das 3D-Rendern.
wofuer: three.js-Spiele mit Bildeffekten.
version: 6.39.6
versionsdatum: 2026-11-01
lizenz: Zlib
quelle: https://registry.npmjs.org/postprocessing | https://github.com/pmndrs/postprocessing
abruf: 2026-12-29
beleg: stark
fallstricke: An ein three-Versionsfenster gekoppelt (SW-T05-04).
erprobt_in: nicht erprobt
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T05-04
art: fallstrick
was: postprocessing 6.39.6 verlangt three >= 0.168.0 < 0.188.0; three 0.187.0 liegt gerade noch darin, 0.188 wäre außerhalb.
wofuer: Jedes Projekt, das three und postprocessing zusammen pinnt.
quelle: https://registry.npmjs.org/postprocessing
abruf: 2026-12-29
beleg: stark
fallstricke: Ein three-Update ohne postprocessing-Update bricht die Abhängigkeit.
erprobt_in: nicht erprobt
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T05-20
art: arbeitsweg
was: TSL (Three.js Shading Language) beschreibt Shader in JavaScript und erzeugt daraus WGSL (WebGPU) oder GLSL (WebGL).
wofuer: three.js-Spiele mit eigenen Effekten und WebGPURenderer.
quelle: https://threejs.org/docs/pages/TSL.html.md | https://raw.githubusercontent.com/wiki/mrdoob/three.js/Three.js-Shading-Language.md | https://raw.githubusercontent.com/wiki/mrdoob/three.js/Migration-Guide.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die Schnittstelle ändert sich zwischen Versionen (etwa `PostProcessing` in `RenderPipeline` umbenannt); vor jedem Update den Migration Guide lesen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-21
art: arbeitsweg
was: Vor einem three.js-Update den Migration Guide lesen: Versionssprünge entfernen Klassen und ändern auch das Aussehen (0.188 ändert Licht und Verdeckung bei Standard-Materialien).
wofuer: Jedes three.js-Projekt.
quelle: https://raw.githubusercontent.com/wiki/mrdoob/three.js/Migration-Guide.md
abruf: 2026-12-26
beleg: stark
fallstricke: Ein Bild-Vergleich vor und nach dem Update findet solche Änderungen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-22
art: arbeitsweg
was: Lernquellen für Shader: „The Book of Shaders“ (Fragment-Shader, GLSL), WebGL Fundamentals (WebGL ab den Grundlagen), WebGPU Fundamentals (auch „WebGPU from WebGL“) und die WGSL-Spezifikation des W3C.
wofuer: Einstieg in eigene Effekte.
quelle: https://thebookofshaders.com/ | https://webglfundamentals.org/ | https://webgpufundamentals.org/webgpu/lessons/webgpu-from-webgl.html | https://www.w3.org/TR/WGSL/
abruf: 2026-12-26
beleg: mittel
fallstricke: WebGL läuft mit GLSL, WebGPU mit WGSL; die WGSL-Spezifikation ist noch ein Entwurf (Candidate Recommendation Draft).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-23
art: erkenntnis
was: Godot hat eine eigene Shader-Sprache, die an GLSL ES 3.0 angelehnt ist; fremde GLSL-Shader (etwa von Shadertoy) müssen umgeschrieben werden.
wofuer: Godot-Spiele, die Shader aus dem Netz übernehmen.
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/stable/tutorials/shaders/converting_glsl_to_godot_shaders.rst | https://raw.githubusercontent.com/godotengine/godot-docs/stable/tutorials/shaders/shader_reference/shading_language.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Eingänge und Namen weichen ab, und die y-Richtung von `UV` ist gegenüber GLSL gespiegelt; die Lizenz eines übernommenen Shaders gesondert prüfen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-24
art: fallstrick
was: Beim ersten Gebrauch eines Shaders kann durch das Übersetzen ein Ruckler entstehen; für den Compatibility-Renderer von Godot nennt die Doku als Weg dagegen, Materialien, Shader und Partikel beim Laden mindestens ein Bild lang im Sichtfeld der Kamera anzuzeigen.
wofuer: Godot-Spiele, vor allem im Web.
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/stable/tutorials/performance/pipeline_compilations.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Forward+ und Mobile haben dafür eigene Mechanik, Compatibility nicht.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-25
art: arbeitsweg
was: WebGL-Shader gebündelt übersetzen und linken, ohne nach jedem einzeln den Status abzufragen; viele Browser arbeiten dann parallel.
wofuer: Eigene WebGL-Zeichenwege mit vielen Shadern.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/WebGL_API/WebGL_best_practices
abruf: 2026-12-26
beleg: stark
fallstricke: Die Statusabfrage zu früh erzwingt das Warten.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-26
art: fallstrick
was: Shader, die auf dem Desktop stimmen, können auf Mobilgeräten an der Zahlen-Genauigkeit scheitern: `mediump` reicht oft nicht, und `highp` ist in WebGL 1 im Fragment-Shader nicht garantiert.
wofuer: Eigene Shader in Browser-Spielen für Handys.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/WebGL_API/WebGL_best_practices
abruf: 2026-12-26
beleg: stark
fallstricke: Früh auf einem echten Handy prüfen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-27
art: fallstrick
was: Eigene PixiJS-Filter brauchen für beide Renderer zwei Programme: `glProgram` (WebGL) und `gpuProgram` (WebGPU); eine größere `resolution` kostet Speicher und Zeit.
wofuer: PixiJS-Spiele mit eigenen Bildeffekten.
quelle: https://pixijs.com/8.x/guides/components/filters.md
abruf: 2026-12-26
beleg: stark
fallstricke: Mit `filterArea` lässt sich die bearbeitete Fläche begrenzen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-28
art: werkzeug
was: pixi-filters ist eine Sammlung fertiger Bildeffekte für PixiJS.
wofuer: 2D-Spiele mit Glühen, Verzerrung oder Farbeffekten.
version: 6.1.5
versionsdatum: 2025-11-29
lizenz: MIT
quelle: https://registry.npmjs.org/pixi-filters | https://github.com/pixijs/filters
abruf: 2026-12-26
beleg: stark
fallstricke: Die Hauptversion muss zur PixiJS-Hauptversion passen (Tabelle im README).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-29
art: fallstrick
was: Die Shader-Sammlung LYGIA steht nicht unter einer freien Lizenz: sie nutzt die Prosperity License (mit Regel gegen kommerzielle Nutzung) und eine Patron License für Sponsoren und Beitragende.
wofuer: Jedes Spiel, das verkauft werden oder Geld einbringen soll.
quelle: https://registry.npmjs.org/lygia | https://github.com/patriciogonzalezvivo/lygia
abruf: 2026-12-26
beleg: stark
fallstricke: Vor dem Kopieren auch einzelner Funktionen die Lizenz klären.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Physik-Bibliotheken

```spielwissen
kennung: SW-T05-02
art: werkzeug
was: Rapier ist eine 2D- und 3D-Physik-Engine; das npm-Paket @dimforge/rapier3d liefert die 3D-Variante für JavaScript als WebAssembly-Paket.
wofuer: Spiele, die Physik brauchen.
version: 0.21.0
versionsdatum: 2026-09-25
lizenz: Apache-2.0
quelle: https://registry.npmjs.org/@dimforge/rapier3d | https://github.com/dimforge/rapier
abruf: 2026-12-29
beleg: stark
fallstricke: Versionsquelle ist nur npm (SW-T05-05); WebAssembly braucht Bundler-Unterstützung oder die -compat-Variante.
erprobt_in: nicht erprobt
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T05-05
art: fallstrick
was: Das JS-Repo dimforge/rapier.js ist archiviert, der Code liegt im Repo dimforge/rapier; dort gibt es keine GitHub-Releases, npm ist die einzige belegte Versionsquelle.
wofuer: Versions-Pflege und Recherche zu rapier.
quelle: https://github.com/dimforge/rapier.js | https://registry.npmjs.org/@dimforge/rapier3d | https://api.github.com/repos/dimforge/rapier/releases (leere Liste am Prüftag)
abruf: 2026-12-29
beleg: stark
fallstricke: Wer das alte Repo liest, sieht veralteten Stand.
erprobt_in: nicht erprobt
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T05-06
art: arbeitsweg
was: Ohne WASM-fähigen Bundler die Variante @dimforge/rapier3d-compat nutzen (WebAssembly eingebettet, `await RAPIER.init()`).
wofuer: Schnelle Physik-Probe im Browser.
quelle: https://rapier.rs/docs/user_guides/javascript/getting_started_js
abruf: 2026-12-29
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T05-30
art: werkzeug
was: Rapier gibt es auch als 2D-Paket @dimforge/rapier2d (WebAssembly).
wofuer: 2D-Spiele, die eine Physik mit Zusatzfunktionen wie Character Controller brauchen.
version: 0.21.0
versionsdatum: 2026-09-25
lizenz: Apache-2.0
quelle: https://registry.npmjs.org/@dimforge/rapier2d | https://rapier.rs/docs/user_guides/javascript/character_controller
abruf: 2026-12-26
beleg: stark
fallstricke: Der Character Controller bewegt einen kinematischen (vom Code gesteuerten) Körper an Hindernissen entlang; Schwerkraft und Stöße wirken auf solche Körper nicht.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-31
art: werkzeug
was: Jolt Physics läuft als WebAssembly-Portierung JoltPhysics.js im Browser; die Schnittstelle entspricht der C++-Schnittstelle.
wofuer: 3D-Spiele im Browser.
version: 1.1.2
versionsdatum: 2026-11-21
lizenz: MIT
quelle: https://registry.npmjs.org/jolt-physics | https://github.com/jrouwe/JoltPhysics.js
abruf: 2026-12-26
beleg: stark
fallstricke: Mit `new Jolt.…` angelegte Objekte muss der Code selbst freigeben; mehrere Bau-Varianten (mit eingebettetem oder separatem WASM, mit oder ohne Threads).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-32
art: erkenntnis
was: Godot bringt Jolt seit 4.4 als eingebaute 3D-Physik mit; neue Projekte nutzen sie von Haus aus.
wofuer: Godot-Spiele mit 3D-Physik.
quelle: https://docs.godotengine.org/en/stable/tutorials/physics/using_jolt_physics.html
abruf: 2026-12-26
beleg: stark
fallstricke: Verhalten und Einstellungen weichen von Godot Physics ab (etwa Gelenk-Eigenschaften und Kollisions-Ränder); ein Wechsel braucht neues Testen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-33
art: werkzeug
was: Das npm-Paket @babylonjs/havok liefert die Havok-Physik als WebAssembly für Babylon.js.
wofuer: 3D-Spiele auf Babylon.js.
version: 1.3.14
versionsdatum: 2026-07-29
lizenz: MIT
quelle: https://registry.npmjs.org/@babylonjs/havok | https://doc.babylonjs.com/features/featuresDeepDive/physics/havokPlugin
abruf: 2026-12-26
beleg: stark
fallstricke: Vor der Nutzung initialisiert ein asynchroner Aufruf das WASM-Modul.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-34
art: werkzeug
was: cannon-es ist ein Ableger der 3D-Physik cannon.js in reinem JavaScript.
wofuer: Vorhandene Projekte, die schon darauf bauen.
version: 0.20.0
versionsdatum: 2022-08-12
lizenz: MIT
quelle: https://registry.npmjs.org/cannon-es | https://github.com/pmndrs/cannon-es | https://registry.npmjs.org/cannon | https://api.github.com/repos/pmndrs/cannon-es/commits
abruf: 2026-12-26
beleg: stark
fallstricke: Das README nennt sich „maintained fork“, die letzte Fassung ist aber von 2022 und der letzte Commit von Januar 2024; das ältere Paket `cannon` steht seit 2015 bei 0.6.2.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-35
art: werkzeug
was: ammo.js ist die per Emscripten übersetzte Bullet-Physik für JavaScript.
wofuer: 3D-Spiele, die Bullet-Funktionen wie Stoff, Seil oder Fahrzeuge brauchen.
version: 0.0.10 (npm)
versionsdatum: 2016-04-17
lizenz: zlib (laut README)
quelle: https://registry.npmjs.org/ammo.js | https://github.com/kripken/ammo.js
abruf: 2026-12-26
beleg: stark
fallstricke: Das npm-Paket `ammo.js` steht bei 0.0.10 von 2016; das Repo liefert fertige Dateien unter `builds/`; die Schnittstelle ist die von Bullet.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-36
art: werkzeug
was: crashcat ist eine junge 3D-Physik in reinem JavaScript mit Kollisionserkennung für schnelle Objekte.
wofuer: 3D-Browser-Spiele, die ohne WebAssembly auskommen wollen.
version: 0.0.6
versionsdatum: 2026-12-24
lizenz: MIT
quelle: https://registry.npmjs.org/crashcat | https://github.com/isaac-mason/crashcat
abruf: 2026-12-26
beleg: stark
fallstricke: Version 0.0.x: die Schnittstelle ändert sich noch (0.0.6 entfernt einen Einstiegspunkt).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-37
art: werkzeug
was: Box2D ist eine 2D-Physik in C; Version 3 ist eine neue Schnittstelle gegenüber 2.4.
wofuer: 2D-Spiele, direkt in nativen Projekten oder über eine Portierung.
version: 3.2.0
versionsdatum: 2026-10-19
lizenz: MIT
quelle: https://github.com/erincatto/box2d | https://box2d.org/posts/2024/08/releasing-box2d-3.0/ | https://api.github.com/repos/erincatto/box2d/releases/latest
abruf: 2026-12-26
beleg: stark
fallstricke: Anleitungen und Portierungen zu 2.x passen nicht zu 3.x (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-38
art: werkzeug
was: box2d3-wasm bringt Box2D v3 als WebAssembly in den Browser.
wofuer: 2D-Browser-Spiele, die das Verhalten von Box2D v3 wollen.
version: 7.0.1
versionsdatum: 2026-12-11
lizenz: MIT
quelle: https://registry.npmjs.org/box2d3-wasm | https://github.com/Birch-san/box2d3-wasm | https://registry.npmjs.org/box2d-wasm
abruf: 2026-12-26
beleg: stark
fallstricke: Threads brauchen die Server-Header `Cross-Origin-Embedder-Policy` und `Cross-Origin-Opener-Policy`; selbst erzeugte WASM-Objekte mit `.delete()` freigeben (IDs nicht); das ähnlich benannte `box2d-wasm` ist von 2021.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-39
art: werkzeug
was: planck (planck.js) ist eine Neufassung von Box2D in JavaScript und TypeScript.
wofuer: 2D-Browser-Spiele ohne WebAssembly.
version: 1.5.1
versionsdatum: 2026-10-12
lizenz: MIT
quelle: https://registry.npmjs.org/planck | https://github.com/piqnt/planck.js | https://registry.npmjs.org/planck-js
abruf: 2026-12-26
beleg: stark
fallstricke: Das alte Paket `planck-js` ist als veraltet markiert; `planck` verwenden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-40
art: werkzeug
was: matter.js ist eine 2D-Starrkörper-Physik in JavaScript.
wofuer: 2D-Browser-Spiele und schnelle Proben.
version: 0.20.0
versionsdatum: 2024-06-23
lizenz: MIT
quelle: https://registry.npmjs.org/matter-js | https://github.com/liabru/matter-js | https://github.com/liabru/matter-js/issues/5
abruf: 2026-12-26
beleg: stark
fallstricke: Letzte npm-Fassung von 2024; keine eingebaute Erkennung für sehr schnelle Körper (SW-T05-52).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-41
art: arbeitsweg
was: Die Physik in festen Zeitschritten rechnen und die Darstellung davon trennen (Rest-Zeit sammeln); die Zahl der Schritte je Bild begrenzen, sonst droht die „spiral of death“ (die Simulation fällt immer weiter zurück).
wofuer: Jedes Spiel mit Physik oder Simulation.
quelle: https://box2d.org/documentation/md_simulation.html | https://gafferongames.com/post/fix_your_timestep/
abruf: 2026-12-26
beleg: stark
fallstricke: Ein Schritt, der an die Bildrate gekoppelt ist, verhält sich auf schnellen und langsamen Rechnern verschieden (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-42
art: fallstrick
was: Rapier und Box2D sind auf Meter (SI-Einheiten) ausgelegt: Werden Pixel als Längeneinheit benutzt, sind die Körper riesig und alles wirkt wie in Zeitlupe.
wofuer: 2D-Spiele mit Rapier oder Box2D.
quelle: https://rapier.rs/docs/user_guides/javascript/common_mistakes | https://box2d.org/documentation/md_faq.html | https://docs.phaser.io/phaser/concepts/physics
abruf: 2026-12-26
beleg: stark
fallstricke: Einen festen Umrechnungsfaktor zwischen Grafik und Physik früh festlegen; beim in Phaser eingebauten Matter zählt die Geschwindigkeit dagegen in Pixeln je Schritt (SW-T05-53).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-43
art: erkenntnis
was: Ob gleiche Ergebnisse auf verschiedenen Rechnern (Determinismus) zugesagt sind, hängt von Bibliothek und Paket ab: Rapier nennt auf der Webseite die JavaScript-Fassung plattformübergreifend deterministisch, die README von `@dimforge/rapier2d` 0.21.0 garantiert das aber nicht für das Standardpaket, sondern nur für die `-deterministic`-Pakete; Box2D 3 sagt es zu, Jolt nur mit der Bau-Option `CROSS_PLATFORM_DETERMINISTIC`.
wofuer: Spiele mit Wiederholungen, Lockstep-Netzspiel oder Spielstand-Nachrechnung.
quelle: https://rapier.rs/docs/user_guides/javascript/determinism | https://box2d.org/posts/2024/08/determinism/ | https://raw.githubusercontent.com/jrouwe/JoltPhysics/master/Docs/Architecture.md | https://registry.npmjs.org/@dimforge/rapier2d
abruf: 2026-12-26
beleg: stark
fallstricke: Wer das braucht, nimmt bei Rapier ein `-deterministic`-Paket (eigener Schluss, SW-T04-25); Rapier verlangt gleiche Version und gleiche Reihenfolge beim Anlegen und Entfernen, Jolt gleiche Reihenfolge der Aufrufe; Werte aus `Math.sin`/`Math.cos` können laut Rapier je Plattform abweichen; ob die npm-Pakete von Jolt und die WASM-Portierungen von Box2D so gebaut sind, ist nicht erhoben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## 2D-Kollision

```spielwissen
kennung: SW-T05-44
art: arbeitsweg
was: Kollision in zwei Stufen prüfen: eine grobe Vorauswahl (Broadphase, etwa Quadtree, R-Baum oder räumliches Raster/Spatial Hash) und danach die genaue Prüfung (Narrowphase) nur für die Kandidaten.
wofuer: 2D-Spiele mit vielen Objekten.
quelle: https://developer.mozilla.org/en-US/docs/Games/Techniques/2D_collision_detection
abruf: 2026-12-26
beleg: stark
fallstricke: Jedes Objekt gegen jedes zu testen verschwendet Rechenzeit, sobald es viele werden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-45
art: erkenntnis
was: Achsparallele Rechtecke (AABB, ohne Drehung) und Kreise sind einfach zu prüfen; für gedrehte oder beliebige konvexe Vielecke dient der Trennachsen-Satz (SAT), der nur konvexe Formen behandelt.
wofuer: Wahl der Trefferflächen (Hitboxen) am Anfang eines Spiels.
quelle: https://developer.mozilla.org/en-US/docs/Games/Techniques/2D_collision_detection
abruf: 2026-12-26
beleg: stark
fallstricke: Konkave Formen müssen in konvexe Teile zerlegt werden (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-46
art: werkzeug
was: SAT.js prüft Kollisionen zwischen Kreisen und konvexen Vielecken und liefert die Überlappung zum Zurückschieben.
wofuer: 2D-Spiele, die nur Kollision ohne Physik brauchen.
version: 0.9.0
versionsdatum: 2021-04-05
lizenz: MIT
quelle: https://registry.npmjs.org/sat | https://github.com/jriecken/sat-js
abruf: 2026-12-26
beleg: stark
fallstricke: Das README beschreibt nur Kreise und konvexe Vielecke und nennt keine Broadphase (die grobe Vorauswahl baut man also selbst, eigener Schluss); letzte Fassung von 2021.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-47
art: werkzeug
was: check2d verbindet eine Broadphase (BVH, Baum aus Hüllkörpern) mit SAT und kann Kreise, Ellipsen, Rechtecke, Vielecke, Linien, Punkte und Raycasts.
wofuer: 2D-Spiele mit gemischten Formen ohne Physik-Simulation.
version: 9.36.4
versionsdatum: 2025-12-19
lizenz: MIT
quelle: https://registry.npmjs.org/check2d | https://github.com/nenjack/check2d | https://registry.npmjs.org/detect-collisions
abruf: 2026-12-26
beleg: stark
fallstricke: Der Vorgänger `detect-collisions` ist umgezogen; seine Versionsnummer 10.10.2025 ist höher als die von check2d, aber älter.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-48
art: werkzeug
was: RBush ist ein räumlicher Index (R-Baum) für Punkte und Rechtecke, in den sich laufend einfügen und entfernen lässt.
wofuer: Broadphase für bewegte Objekte in selbst gebauter Kollision.
version: 4.0.1
versionsdatum: 2024-08-21
lizenz: MIT
quelle: https://registry.npmjs.org/rbush | https://github.com/mourner/rbush
abruf: 2026-12-26
beleg: stark
fallstricke: Für reine Punkte, die sich nicht ändern, verweist das README auf das schnellere kdbush.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-49
art: werkzeug
was: Flatbush ist ein sehr schneller, unveränderlicher räumlicher Index für Punkte und Rechtecke.
wofuer: Feste Geometrie wie Wände oder Kartenflächen.
version: 4.10.0
versionsdatum: 2026-12-12
lizenz: ISC
quelle: https://registry.npmjs.org/flatbush | https://github.com/mourner/flatbush
abruf: 2026-12-26
beleg: stark
fallstricke: Nach dem Aufbau lässt sich nichts hinzufügen oder entfernen; für bewegte Objekte daher ungeeignet (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-50
art: fallstrick
was: Tunneling: Schnelle Körper springen in einem Zeitschritt durch dünne Hindernisse, wenn nur an Einzelpositionen geprüft wird. Box2D und Rapier schützen dynamische gegen feste Körper von selbst, gegen bewegte Körper nur mit dem Bullet- bzw. CCD-Schalter (CCD: Prüfung entlang des Weges).
wofuer: Spiele mit Geschossen, schnellen Figuren oder dünnen Wänden.
quelle: https://box2d.org/documentation/md_simulation.html | https://rapier.rs/docs/user_guides/javascript/rigid_body_ccd
abruf: 2026-12-26
beleg: stark
fallstricke: Zwei Bullet-Körper können sich trotzdem verfehlen; bei Rapier gilt der Automatik-Schutz nicht für Körper mit Netz-Formen (Dreiecksnetz, Linienzug, Höhenfeld).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-51
art: fallstrick
was: Jolt prüft ohne eigene Einstellung nur an Einzelpositionen (Motion Quality „Discrete“); schnelle kleine Körper brauchen „LinearCast“.
wofuer: 3D- und 2,5D-Spiele mit Jolt.
quelle: https://raw.githubusercontent.com/jrouwe/JoltPhysics/master/Docs/Architecture.md
abruf: 2026-12-26
beleg: stark
fallstricke: Auch LinearCast kann schnell drehende lange Körper verfehlen; Sensoren können derzeit nur „Discrete“.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-52
art: fallstrick
was: matter.js hat keine eingebaute CCD; das Anliegen ist als Issue 5 offen, dort wird als Behelf das Unterteilen in mehrere Updates je Bild genannt.
wofuer: matter.js-Spiele mit schnellen oder dünnen Körpern.
quelle: https://github.com/liabru/matter-js/issues/5
abruf: 2026-12-26
beleg: mittel
fallstricke: Mehr Teilschritte kosten Rechenzeit.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-53
art: erkenntnis
was: Phaser hat zwei Physiken: Arcade (nur nicht gedrehte Rechtecke und Kreise, wenig Kosten, instabiles Stapeln) und Matter (beliebige Formen, Drehung, Gelenke, teurer); auch die Einheit der Geschwindigkeit unterscheidet sich (Pixel je Sekunde gegen Pixel je Schritt).
wofuer: Phaser-Spiele vor dem ersten Bewegungs-Code.
quelle: https://docs.phaser.io/phaser/concepts/physics
abruf: 2026-12-26
beleg: stark
fallstricke: Ein späterer Wechsel ändert Einheiten und Verhalten.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T05-54
art: fallstrick
was: An den Stößen aneinandergereihter Strecken kann ein Körper hängen bleiben („ghost collisions“); Box2D verhindert das mit Ketten-Formen (chain shapes).
wofuer: 2D-Spiele mit Boden aus vielen Teilstücken oder Kacheln.
quelle: https://box2d.org/documentation/md_simulation.html
abruf: 2026-12-26
beleg: stark
fallstricke: Ketten dürfen sich nicht selbst schneiden und sind einseitig.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

**Siehe auch:**

- Grafik nicht auf dem Prototyp-Kern aufbauen: SW-T02-03.
- Kopplung von Versionen: auch Thema T21.
