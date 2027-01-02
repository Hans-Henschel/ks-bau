> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T06: Asset-Pipeline 3D

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Formate, Prüfer, Optimierung, Import in Engines.

**Suchbegriffe (2026-12-26):** „glTF vs FBX vs USD game asset format comparison 2026“ · „texel density draw calls LOD guidelines game 3D assets official documentation“ · „Godot import 3D scenes glTF FBX axis orientation unit scale documentation“ · „Unity glTFast package import glTF editor runtime documentation com.unity.cloud.gltfast“ · „Unreal Engine USD Importer documentation glTF Interchange units centimeters Z-up FBX import scale problem“ · „Blender manual glTF 2.0 exporter apply modifiers +Y up export materials supported“ · „Khronos glTF validator asset auditor glTF Transform CLI inspect“ · „Draco vs meshopt compression KTX2 Basis Universal LOD simplification glTF game“ · „OpenUSD game engine support Unity Godot USD import 2026“ (dazu Direktabruf von Doku, Registern und Releases).

Wie 3D-Dateien ausgetauscht, geprüft und verkleinert werden.

## Formate

```spielwissen
kennung: SW-T06-04
art: erkenntnis
was: glTF 2.0 legt fest: rechtshändiges Koordinatensystem, +Y oben, die Vorderseite eines Modells zeigt nach +Z, Längen in Metern, Winkel im Bogenmaß.
wofuer: Jedes 3D-Spiel: beim Festlegen von Maßstab und Achsen vor dem ersten Modell.
quelle: https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Zielumgebung kann anders rechnen (Unreal: SW-T06-06); Maßstab und Blickrichtung nach dem ersten Import prüfen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-05
art: erkenntnis
was: glTF wird über Erweiterungen (Extensions) ergänzt; die von Khronos ratifizierten stehen getrennt von Hersteller-Erweiterungen, etwa KHR_draco_mesh_compression, KHR_mesh_quantization (kleinere Zahlenformate) und KHR_texture_basisu (GPU-Texturen).
wofuer: Wer glTF-Dateien mit Kompression oder Zusatzfunktionen ausliefert.
quelle: https://raw.githubusercontent.com/KhronosGroup/glTF/main/extensions/README.md | https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html
abruf: 2026-12-26
beleg: stark
fallstricke: Eine Erweiterung, ohne die das Modell nicht geladen werden kann, muss in `extensionsRequired` stehen; vor dem Einsatz prüfen, ob der eigene Lader sie kennt (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-06
art: erkenntnis
was: Unreal Engine rechnet im Editor linkshändig mit Z-Achse nach oben und nutzt als Längeneinheit standardmäßig Zentimeter.
wofuer: Spiele in Unreal, die Modelle aus anderen Programmen übernehmen.
quelle: https://dev.epicgames.com/documentation/en-us/unreal-engine/coordinate-system-and-spaces-in-unreal-engine | https://dev.epicgames.com/documentation/en-us/unreal-engine/units-of-measurement-in-unreal-engine
abruf: 2026-12-26
beleg: stark
fallstricke: Epic weist darauf hin, Händigkeit und Achsen der Quell-Software beim Import zu beachten.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-07
art: erkenntnis
was: USD-Szenen tragen die Hoch-Achse (`upAxis`, erlaubt `Y` oder `Z`) als Angabe an der Szene (Stage); ohne Angabe gilt in einer Standard-Installation `Y`.
wofuer: Wer USD als Austauschformat erwägt.
quelle: https://openusd.org/release/api/group___usd_geom_up_axis__group.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Angabe gilt für die ganze Szene; eingebundene Teile mit anderer Hoch-Achse brauchen eine Korrektur-Drehung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-08
art: erkenntnis
was: USD (Universal Scene Description, offenes Format von Pixar) dient dem Austausch einzelner Modelle und Animationen und zusätzlich dem Zusammenbauen vieler Teile zu Szenen und Welten; laut eigener Einführung ist es kein Rigging-System (Werkzeug für Figuren-Gerüste).
wofuer: Größere Projekte, in denen mehrere Programme an denselben Szenen arbeiten.
quelle: https://openusd.org/release/intro.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Unterstützung in Engines ist teils Vorab- oder Beta-Stand (SW-T06-11).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-09
art: erkenntnis
was: Godot nennt glTF 2.0 als empfohlenes 3D-Format und liest außerdem `.blend` (über Blender), DAE, OBJ und FBX (über die Bibliothek ufbx).
wofuer: Spiele in Godot bei der Wahl des Austauschformats.
quelle: https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/available_formats.html
abruf: 2026-12-26
beleg: stark
fallstricke: OBJ kennt laut Godot keine Drehpunkte, Skelette, Animationen, zweite UV-Ebene oder PBR-Materialien (physikbasierte Materialien); `.blend` setzt ein installiertes Blender voraus.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-10
art: erkenntnis
was: Unity nutzt FBX als internes Importformat, liest als Standardformate FBX, DAE, DXF und OBJ und rät, in der Produktion keine programmeigenen Dateiformate zu verwenden.
wofuer: Spiele in Unity bei der Wahl des Austauschformats.
quelle: https://docs.unity3d.com/6000.0/Documentation/Manual/3D-formats.html | https://docs.unity3d.com/Packages/com.unity.cloud.gltfast@6.19/manual/index.html
abruf: 2026-12-26
beleg: stark
fallstricke: Programmeigene Dateien wie `.blend` lassen sich nur importieren, wenn die passende Software installiert ist, also auf jedem Rechner des Projekts; glTF steht nicht in dieser Liste; ein Zusatzpaket dafür ist Unity glTFast (SW-T06-33).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-11
art: fallstrick
was: USD-Unterstützung ist in Unity-Importpaket und Unreal noch nicht als fertig gekennzeichnet: `com.unity.importer.usd` steht auf 1.0.0-pre.2 (Vorabversion), Unreal führt USD als Beta.
wofuer: Wer USD mit Unity oder Unreal ausliefern will.
quelle: https://docs.unity3d.com/Packages/com.unity.importer.usd@1.0/manual/index.html | https://packages.unity.com/com.unity.importer.usd | https://dev.epicgames.com/documentation/en-us/unreal-engine/universal-scene-description-in-unreal-engine
abruf: 2026-12-26
beleg: stark
fallstricke: Epic schreibt, beim Ausliefern mit dieser Beta-Funktion vorsichtig zu sein; andere Unity-USD-Pakete wurden hier nicht geprüft.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Prüfer

```spielwissen
kennung: SW-T06-02
art: arbeitsweg
was: 3D-Modelle als glTF 2.0 (.glb) austauschen, mit dem Khronos gltf-validator prüfen und mit Blender (headless) vermessen; Grenzwerte stehen getrennt in einer Datei.
wofuer: Jedes Spiel mit eingelieferten oder erzeugten 3D-Modellen.
quelle: https://github.com/KhronosGroup/glTF-Validator (trägt nur den Prüfer) | eigene Erfahrung, nicht öffentlich
abruf: 2026-12-29
beleg: schwach
fallstricke: Klassen und Grenzwerte hängen vom Spiel ab und gehören in dessen eigene Datei.
erprobt_in: ein eigenes Spiel (nicht öffentlich)
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T06-12
art: werkzeug
was: Der Khronos glTF-Validator prüft `.gltf`/`.glb` gegen die Spezifikation, schreibt einen JSON-Bericht und endet auf der Kommandozeile mit Fehlercode, wenn mindestens ein Fehler gefunden wurde.
wofuer: Automatische Prüfung jedes eingelieferten Modells, etwa in CI (automatischer Prüflauf).
version: 2.0.0-dev.3.10
versionsdatum: 2024-10-22
lizenz: Apache-2.0
quelle: https://github.com/KhronosGroup/glTF-Validator | https://registry.npmjs.org/gltf-validator
abruf: 2026-12-26
beleg: stark
fallstricke: Die README-Liste der geprüften Erweiterungen nennt Draco, meshopt und `KHR_texture_basisu` nicht; für solche Dateien ist der Prüfumfang kleiner (eigener Schluss). Die neueste npm-Version stammt von 2024.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-13
art: werkzeug
was: Der Khronos glTF Asset Auditor prüft ein Modell gegen eine Anforderungs-Datei in JSON, etwa Dateigröße, Dreiecks- und Materialzahl, Maße, Texturgrößen, Texeldichte (Texturpunkte je Länge) und UV-Überlappungen (UV: Lage der Textur auf dem Modell).
wofuer: Projekte, die Grenzwerte für Modelle maschinell prüfen wollen.
version: 1.0.6
versionsdatum: 2026-07-27
lizenz: Apache-2.0
quelle: https://github.com/KhronosGroup/glTF-Asset-Auditor | https://registry.npmjs.org/@khronosgroup/gltf-asset-auditor
abruf: 2026-12-26
beleg: stark
fallstricke: Draco-komprimierte Dateien funktionieren laut README nicht; die Vorgabewerte stammen aus Richtlinien für 3D-Warenhandel, nicht für Spiele; manche Prüfungen sind bei vielen Dreiecken langsam.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-14
art: werkzeug
was: glTF Transform ist ein Kommandozeilen-Werkzeug für glTF mit `inspect` (Inhalt ansehen), `validate` (gegen die Spezifikation prüfen), `optimize` und Einzelschritten wie `dedup`, `prune`, `join`, `simplify`, `draco`, `meshopt`, `etc1s` und `uastc`.
wofuer: Modelle untersuchen und in Skripten nachbearbeiten.
version: 4.5.1
versionsdatum: 2026-09-28
lizenz: MIT
quelle: https://gltf-transform.dev/cli | https://registry.npmjs.org/@gltf-transform/cli | https://github.com/donmccurdy/glTF-Transform
abruf: 2026-12-26
beleg: stark
fallstricke: Die Textur-Befehle für KTX2 brauchen zusätzlich KTX-Software (SW-T06-17).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Optimierung

```spielwissen
kennung: SW-T06-01
art: werkzeug
was: meshoptimizer macht 3D-Dateien kleiner und schneller; Kommandozeilen-Werkzeug gltfpack für glTF.
wofuer: Spiele mit 3D-Modellen.
version: 1.3.0
versionsdatum: 2026-09-25
lizenz: MIT
quelle: https://registry.npmjs.org/meshoptimizer | https://github.com/zeux/meshoptimizer | https://github.com/zeux/meshoptimizer/blob/master/gltf/README.md
abruf: 2026-12-29
beleg: stark
fallstricke: Mit `-c`/`-cc` komprimierte Dateien brauchen beim Laden einen Decoder (SW-T06-03).
erprobt_in: nicht erprobt
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T06-03
art: arbeitsweg
was: glTF mit `gltfpack -i scene.gltf -o scene.glb` optimieren, mit `-c` oder `-cc` komprimieren (`EXT_meshopt_compression`) und in three.js ab r122 nach `GLTFLoader.setMeshoptDecoder(MeshoptDecoder)` laden.
wofuer: Wer optimierte glTF-Dateien in three.js laden will.
quelle: https://github.com/zeux/meshoptimizer/blob/master/gltf/README.md | https://threejs.org/docs/pages/GLTFLoader.html
abruf: 2026-12-25
beleg: stark
fallstricke: Ohne gesetzten Decoder lädt three.js die komprimierte Datei nicht; `meshopt_decoder` setzt WebAssembly voraus.
erprobt_in: nicht erprobt
geprueft: 2026-12-25
```

```spielwissen
kennung: SW-T06-15
art: werkzeug
was: Draco ist eine Bibliothek von Google zum Komprimieren von 3D-Netzen und Punktwolken; in glTF heißt die Erweiterung `KHR_draco_mesh_compression`.
wofuer: Spiele mit großen Netzdaten, die über das Netz geladen werden.
version: 1.5.9
versionsdatum: 2026-10-16
lizenz: Apache-2.0
quelle: https://github.com/google/draco | https://registry.npmjs.org/draco3d | https://gltf-transform.dev/modules/functions/functions/draco | https://gltf-transform.dev/modules/functions/functions/meshopt | https://raw.githubusercontent.com/KhronosGroup/glTF/main/extensions/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Der Lader braucht den Draco-Decoder (SW-T06-28); der Asset Auditor liest solche Dateien nicht (SW-T06-13); laut glTF Transform zielt Draco auf Dreiecks-Geometrie, meshopt erfasst auch Morph-Ziele (Formveränderungen) und Animationsdaten.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-16
art: fallstrick
was: Neben `EXT_meshopt_compression` gibt es die Erweiterung `KHR_meshopt_compression` im Stand „Release Candidate“; Blender bietet beim Export beide zur Wahl.
wofuer: Wer meshopt-komprimierte Dateien erzeugt.
quelle: https://github.com/KhronosGroup/glTF/blob/main/extensions/2.0/Khronos/KHR_meshopt_compression/README.md | https://docs.blender.org/manual/en/latest/addons/scene_gltf2.html
abruf: 2026-12-26
beleg: stark
fallstricke: Der Erweiterungstext empfiehlt Modellierprogrammen (DCC-Werkzeugen), beim Export beide Varianten anzubieten und die neue erst zur Vorgabe zu machen, wenn die meisten Lader sie unterstützen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-17
art: werkzeug
was: KTX-Software von Khronos liefert Bibliothek und das Werkzeug `ktx` für KTX2-Texturdateien, die mit Basis Universal (ETC1S oder UASTC) gespeichert werden können.
wofuer: Texturen, die auch im Grafikspeicher komprimiert bleiben sollen.
version: 4.4.2
versionsdatum: 2025-10-04
lizenz: überwiegend Apache-2.0 laut LICENSE.md; dazu viele weitere Lizenzen für eingebundene Fremdteile
quelle: https://github.com/KhronosGroup/KTX-Software | https://raw.githubusercontent.com/donmccurdy/glTF-Transform/main/packages/cli/src/transforms/toktx.ts | https://github.com/KhronosGroup/KTX-Software/releases/tag/v4.4.2 | https://raw.githubusercontent.com/KhronosGroup/KTX-Software/main/README.md | https://raw.githubusercontent.com/KhronosGroup/KTX-Software/main/LICENSE.md
abruf: 2026-12-26
beleg: stark
fallstricke: glTF Transform verlangt mindestens KTX-Software 4.4.0; vor dem Mitliefern die Lizenzen der Fremdteile prüfen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-18
art: erkenntnis
was: Basis Universal speichert Texturen so, dass sie beim Laden schnell in das Format der jeweiligen Grafikkarte umgewandelt werden: ETC1S komprimiert stark bei niedriger bis mittlerer Qualität, UASTC liefert hohe Qualität mit 8 Bit je Bildpunkt.
wofuer: Wahl der Texturkompression je nach Bildart.
quelle: https://github.com/BinomialLLC/basis_universal | https://github.com/KhronosGroup/glTF/blob/main/extensions/2.0/Khronos/KHR_texture_basisu/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Welche Stufe reicht, am eigenen Bild ansehen; KTX2 in glTF verlangt Breite und Höhe als Vielfache von 4 (https://github.com/KhronosGroup/glTF/blob/main/extensions/2.0/Khronos/KHR_texture_basisu/README.md).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-19
art: erkenntnis
was: GPU-Texturformate bleiben im Grafikspeicher komprimiert und brauchen dort weniger Platz als PNG oder JPEG; eine kleinere Datei ist damit laut glTF Transform nicht garantiert.
wofuer: Spiele mit vielen oder großen Texturen.
quelle: https://gltf-transform.dev/modules/extensions/classes/KHRTextureBasisu
abruf: 2026-12-26
beleg: stark
fallstricke: Dateigröße und Grafikspeicher getrennt messen; GPU-Texturen brauchen oft sorgfältigeres Einstellen für gute Bildqualität.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-20
art: fallstrick
was: gltfpack verändert die Datei stark: Netze werden zusammengelegt, Geometrie und Animationen quantisiert (mit weniger Stellen gespeichert) und überflüssige Knoten entfernt.
wofuer: Spiele, deren Code einzelne Knoten, Netze oder Materialien beim Namen anspricht.
quelle: https://github.com/zeux/meshoptimizer/blob/master/gltf/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: `-kn` behält benannte Knoten, `-km` benannte Materialien; unbekannte Vertex-Attribute werden laut README in der Regel verworfen; der Lader muss `KHR_mesh_quantization` können (abschaltbar mit `-noq`).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-21
art: arbeitsweg
was: Netze lassen sich mit `simplify` (glTF Transform) oder `-si R` (gltfpack) auf weniger Dreiecke reduzieren; das ist verlustbehaftet, und glTF Transform empfiehlt vorher `weld` (gleiche Eckpunkte zusammenführen).
wofuer: Selbst erzeugte Detailstufen (LOD, vereinfachte Netze für Entferntes).
quelle: https://gltf-transform.dev/modules/functions/functions/simplify | https://github.com/zeux/meshoptimizer/blob/master/gltf/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die Fehlergrenze `error` kann verhindern, dass das Zielverhältnis erreicht wird; getrennte Eckpunkte begrenzen die Vereinfachung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-22
art: erkenntnis
was: Godot erzeugt für importierte 3D-Szenen (glTF, .blend, Collada, FBX) standardmäßig automatisch Detailstufen (LOD), für als Netz importierte OBJ-Dateien aber nicht.
wofuer: Spiele in Godot mit Modellen in unterschiedlicher Entfernung.
quelle: https://docs.godotengine.org/en/stable/tutorials/3d/mesh_lod.html | https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/import_configuration.html
abruf: 2026-12-26
beleg: stark
fallstricke: Für OBJ den Import-Typ auf „Scene“ stellen; die Erzeugung lässt sich abschalten, nicht jedes Netz profitiert.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-23
art: erkenntnis
was: Unity 6.3 hat zwei Wege für Detailstufen (LOD): „Mesh LOD“ kann die Stufen beim Modell-Import automatisch erzeugen und legt sie im Index-Puffer (Liste der Eckpunkt-Verweise) des ursprünglichen Netzes ab; bei „LOD Group“ werden die Stufen-Netze von Hand in einem externen Werkzeug gebaut und über eigene Mesh Renderer gezeigt.
wofuer: Spiele in Unity mit vielen Dreiecken in der Ferne.
quelle: https://docs.unity3d.com/6000.3/Documentation/Manual/LevelOfDetail.html | https://docs.unity3d.com/6000.0/Documentation/Manual/LevelOfDetail.html
abruf: 2026-12-26
beleg: stark
fallstricke: „Mesh LOD“ verringert laut Doku keine Materialien und keine Zeichenaufrufe; die Doku zu 6.0 beschreibt die Stufen als getrennte Objekte, also die eigene Unity-Version prüfen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-24
art: erkenntnis
was: Texeldichte ist das Maß „Bildpunkte der Textur je Länge in der Welt“ (etwa 256 px/m); ein spielweit gleicher Wert verhindert, dass Gegenstände nebeneinander unterschiedlich scharf wirken.
wofuer: Vorgabe für Modelle aus verschiedenen Quellen, vor dem Bestellen oder Bauen.
quelle: https://www.beyondextent.com/deep-dives/deepdive-texeldensity
abruf: 2026-12-26
beleg: schwach
fallstricke: Der passende Wert hängt vom Spiel ab; hier steht bewusst keiner.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-25
art: fallstrick
was: Laut Android-Leitfaden liegt auf Mobilgeräten eine gängige Obergrenze bei 65.535 Eckpunkten je Netz, weil nicht alle Grafikchips mehr als 16-Bit-Indizes garantieren.
wofuer: Mobile Spiele mit großen zusammengefassten Netzen.
quelle: https://developer.android.com/games/optimize/geometry
abruf: 2026-12-26
beleg: stark
fallstricke: UV-Sprünge und harte Kanten erhöhen die Eckpunktzahl beim glTF-Export (SW-T06-27).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-26
art: erkenntnis
was: Mipmaps (vorab verkleinerte Texturstufen) sparen Bandbreite und mindern Flimmern in der Ferne, erhöhen aber den Speicherbedarf der Textur um etwa 33 %; Texturatlanten (viele Bilder in einer Textur) fassen Texturen mehrerer Objekte zusammen.
wofuer: 3D-Spiele, besonders auf Mobilgeräten.
quelle: https://developer.android.com/games/optimize/textures
abruf: 2026-12-26
beleg: stark
fallstricke: Für Texturen in festem Abstand zur Kamera sind Mipmaps laut Leitfaden unnötiger Speicher.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Import in Engines

```spielwissen
kennung: SW-T06-27
art: erkenntnis
was: Der Blender-Export nach glTF zerlegt Vierecke und Vielecke in Dreiecke, bietet mit „Y Up“ die glTF-Ausrichtung (+Y oben) an und überträgt UDIM (auf mehrere Kacheln verteilte Texturen), Flächenlichter und Welt-Licht nicht unverändert, weil glTF sie nicht kennt.
wofuer: Modellbau in Blender für beliebige Engines.
quelle: https://docs.blender.org/manual/en/latest/addons/scene_gltf2.html
abruf: 2026-12-26
beleg: stark
fallstricke: UDIM-Bilder werden beim Export in ein Bild je Kachel aufgeteilt; UV-Sprünge und flach schattierte Kanten können die Eckpunktzahl erhöhen; „Apply Modifiers“ prüfen, sonst fehlen Modifikator-Ergebnisse (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-28
art: fallstrick
was: three.js lädt komprimierte glTF-Dateien nur mit passend gesetzten Helfern: `setDRACOLoader`, `setKTX2Loader` und `setMeshoptDecoder` am `GLTFLoader`.
wofuer: Browser-Spiele mit three.js.
quelle: https://threejs.org/docs/pages/GLTFLoader.html | https://github.com/mrdoob/three.js/blob/r188/examples/jsm/loaders/GLTFLoader.js
abruf: 2026-12-26
beleg: stark
fallstricke: Der Quelltext von r188 kennt auch `KHR_meshopt_compression`; die Doku-Seite führt sie in der Erweiterungsliste, nennt bei `setMeshoptDecoder` aber nur die EXT-Variante.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-29
art: arbeitsweg
was: Vor dem Laden von KTX2-Texturen braucht three.js beim `KTX2Loader` den Aufruf `detectSupport(renderer)` und den Umwandler (Transcoder, WASM und JavaScript), der ohne Angabe aus `examples/jsm/libs/basis` geladen wird (Pfad änderbar mit `setTranscoderPath`); beim `DRACOLoader` wird der Decoder-Pfad vor dem ersten Dekodieren festgelegt.
wofuer: Browser-Spiele mit three.js und komprimierten Assets.
quelle: https://threejs.org/docs/pages/KTX2Loader.html | https://threejs.org/docs/pages/DRACOLoader.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Decoder-Dateien müssen mit ausgeliefert oder von einer gewählten Adresse geladen werden (eigener Schluss für den Build).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-30
art: arbeitsweg
was: Godot wertet Namens-Endungen im Modell beim Import aus, etwa `-noimp` (Knoten weglassen) und `-col`, `-colonly`, `-convcol` (Kollisionsformen erzeugen).
wofuer: Kollision und Aufräumen direkt im Modellierprogramm vorbereiten.
quelle: https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/node_type_customization.html
abruf: 2026-12-26
beleg: stark
fallstricke: Ein zufällig so benanntes Objekt wird mitbehandelt (eigener Schluss); `nodes/use_node_type_suffixes = false` schaltet die Knoten-Endungen ab (`-noimp` gilt dann weiter), `nodes/use_name_suffixes = false` die allgemeine Auswertung der Namens-Endungen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-31
art: erkenntnis
was: Godot kann beim Import den Wurzel-Maßstab in Netze und Animationen einrechnen (Apply Root Scale) und fehlende Tangenten (Richtungsdaten für Normal-Maps) erzeugen.
wofuer: Modelle mit abweichendem Maßstab in Godot.
quelle: https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/import_configuration.html
abruf: 2026-12-26
beleg: stark
fallstricke: Ohne Einrechnen wird stattdessen der Wurzelknoten skaliert; Godot rät, Tangenten möglichst im Modellierprogramm zu erzeugen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-32
art: erkenntnis
was: Godot stellt Texturen, die in 3D verwendet werden, über „Detect 3D“ automatisch um; „VRAM Compressed“ senkt den Grafikspeicher laut Doku meist um das 4- bis 6-Fache.
wofuer: Spiele in Godot mit Texturen aus Modell-Importen.
quelle: https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_images.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Voreinstellung (ohne Mipmaps, verlustfrei) passt zu 2D, nicht zu den meisten 3D-Projekten.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-33
art: werkzeug
was: Unity glTFast importiert und exportiert glTF zur Laufzeit und im Editor und unterstützt laut Funktionsliste Draco beim Import und Export (über DracoForUnity), meshoptimizer (über Zusatzpaket) und KTX2/Basis (über KtxUnity) beim Import.
wofuer: Unity-Projekte, die glTF laden, auch nachträglich zur Laufzeit.
version: 6.22.0
versionsdatum: 2026-12-12
lizenz: Apache-2.0
quelle: https://docs.unity3d.com/Packages/com.unity.cloud.gltfast@6.22/manual/features.html | https://docs.unity3d.com/Packages/com.unity.cloud.gltfast@6.19/manual/index.html | https://packages.unity.com/com.unity.cloud.gltfast | https://github.com/Unity-Technologies/com.unity.cloud.gltfast/blob/main/LICENSE.md
abruf: 2026-12-26
beleg: stark
fallstricke: Im Register zeigt die Marke `latest` auf die Experimentalversion 7.0.0-exp.2; die höchste Version ohne Zusatz ist 6.22.0. Komprimierungen brauchen Zusatzpakete; der Editor-Export ist als experimentell markiert.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-34
art: werkzeug
was: UnityGLTF von Khronos ist eine zweite Unity-Bibliothek für Import und Export von glTF 2.0 im Editor und zur Laufzeit, in reinem C# ohne native Abhängigkeiten.
wofuer: Unity-Projekte, die glTF auch exportieren oder den Weg erweitern wollen.
version: 2.25.1
versionsdatum: 2026-11-27
lizenz: MIT
quelle: https://github.com/KhronosGroup/UnityGLTF | https://github.com/KhronosGroup/UnityGLTF/releases/tag/release/2.25.1 | https://raw.githubusercontent.com/KhronosGroup/UnityGLTF/main/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Die README vergleicht in einem eigenen Abschnitt mit glTFast; beide können im selben Projekt liegen, beim Import hat dann laut README glTFast Vorrang.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-35
art: erkenntnis
was: Unreal importiert `.gltf` und `.glb` wie andere Inhalte, einzeln oder als ganze Szene, über das Interchange-System (Import- und Export-Gerüst), das sich per Blueprint oder Python anpassen lässt.
wofuer: Spiele in Unreal mit glTF-Quellen.
quelle: https://dev.epicgames.com/documentation/en-us/unreal-engine/importing-gltf-files-into-unreal-engine | https://dev.epicgames.com/documentation/en-us/unreal-engine/interchange-framework-in-unreal-engine
abruf: 2026-12-26
beleg: stark
fallstricke: Maßstab und Achsen nach dem ersten Import prüfen (SW-T06-06, eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-36
art: erkenntnis
was: Beim Modell-Import hat Unity die Einstellungen Scale Factor, Convert Units (Maßstab aus der Datei umrechnen) und Bake Axis Conversion (Achsen-Umrechnung in die Daten einrechnen).
wofuer: Spiele in Unity, wenn Modelle zu groß, zu klein oder gedreht ankommen.
quelle: https://docs.unity3d.com/6000.0/Documentation/Manual/FBXImporter-Model.html
abruf: 2026-12-26
beleg: stark
fallstricke: Unitys Physik erwartet, dass 1 Meter im Spiel 1 Einheit in der Datei ist.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T06-37
art: fallstrick
was: FBX2glTF, ein Kommandozeilen-Wandler von FBX nach glTF 2.0, hat auf npm als letzte Version 0.9.7-p1 von 2019; Godot nutzt für FBX inzwischen standardmäßig ufbx.
wofuer: Wer alte FBX-Bestände umwandeln will.
quelle: https://github.com/facebookincubator/FBX2glTF | https://registry.npmjs.org/fbx2gltf | https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_3d_scenes/available_formats.html
abruf: 2026-12-26
beleg: stark
fallstricke: Godots alter FBX2glTF-Weg braucht ein externes Programm mit dem proprietären FBX-SDK; das GitHub-Repo ist nicht archiviert, das npm-Paket aber alt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```
