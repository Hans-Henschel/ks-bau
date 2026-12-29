> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T07: Asset-Pipeline 2D und Animation

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Sprites, Atlanten, Skelett-Animation, Kachel-Karten.

**Suchbegriffe (2026-12-26):** Aseprite CLI export sprite sheet documentation | Spine runtimes license requirements editor license | texture atlas bleeding padding extrude TexturePacker documentation | Tiled map editor JSON map format export documentation | premultiplied alpha sprite dark fringe halo texture filtering explanation WebGL PixiJS | tile map seams gaps camera sub-pixel tile bleeding fix 2D game documentation | DragonBones editor discontinued maintenance status 2026 | Rive game runtime pricing editor export paid plan 2026 rive.app pricing | autotile wang tiles bitmask 47 tiles blob tileset explained cr31 | LibreSprite Pixelorama Krita sprite animation comparison | pixel art scaling nearest neighbour integer scaling rotation artifacts RotSprite | LDtk level designer maintenance 2026 | Godot Skeleton2D cutout animation maximum texture size WebGL mobile sprites. Dazu gezielt gelesen (ohne Suche): Doku von Aseprite, Krita, Pixelorama, Godot, MDN, PixiJS, Tiled, LDtk, Spine und Rive, Paket-Register npm und GitHub-Repos.

Wie 2D-Grafik und Animation entstehen und ins Spiel kommen.

## Sprites

```spielwissen
kennung: SW-T07-01
art: werkzeug
was: Aseprite ist ein Editor für Sprites (einzelne 2D-Grafiken im Spiel) und ihre Animation, mit Kommandozeile zum Ausgeben von Sprite-Sheets (Bild mit vielen Einzelbildern) samt JSON-Datendatei.
wofuer: Pixel-Art und Bild-für-Bild-Animation in 2D-Spielen.
version: 1.3.18.7
versionsdatum: 2026-12-15
lizenz: Aseprite EULA (proprietär)
quelle: https://api.github.com/repos/aseprite/aseprite/releases/latest | https://www.aseprite.org/docs/cli/ | https://raw.githubusercontent.com/aseprite/aseprite/main/EULA.txt
abruf: 2026-12-26
beleg: stark
fallstricke: Der Quelltext ist einsehbar, aber nicht frei lizenziert: fertig gebaute Fassungen dürfen nicht weitergegeben werden (laut EULA ausgenommen die Testfassungen von den Anbieter-Seiten).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-02
art: arbeitsweg
was: Aseprite lässt sich ohne Oberfläche (--batch) aufrufen und schreibt mit --sheet das Bild und mit --data die Frame-Angaben als JSON (json-hash oder json-array); --sheet-type wählt die Anordnung (horizontal, vertical, rows, columns, packed).
wofuer: Sprites bei jeder Änderung per Skript neu ausgeben, statt von Hand zu exportieren.
quelle: https://www.aseprite.org/docs/cli/
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Doku wirkt --split-tags (eine Datei je Animations-Markierung) auf --save-as; die Reihenfolge der Optionen zählt bei manchen Schaltern (etwa --split-layers vor der Datei).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-03
art: erkenntnis
was: Wer den Aseprite-Quelltext selbst übersetzt, darf das Programm laut Anbieter für eigene Zwecke nutzen und damit auch Grafik für kommerzielle Spiele erstellen.
wofuer: Lizenzfrage vor der Wahl des Zeichenwerkzeugs.
quelle: https://www.aseprite.org/faq/ | https://raw.githubusercontent.com/aseprite/aseprite/main/EULA.txt
abruf: 2026-12-26
beleg: stark
fallstricke: Weitergeben darf man die selbst gebaute Fassung nicht; das betrifft auch Build-Server, die sie an andere verteilen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-04
art: werkzeug
was: LibreSprite ist ein freier Editor für animierte Sprites, abgezweigt vom letzten Aseprite-Stand unter GPLv2.
wofuer: Pixel-Art ohne Kaufpreis.
version: 1.3
versionsdatum: 2026-10-02
lizenz: GPL-2.0
quelle: https://github.com/LibreSprite/LibreSprite | https://api.github.com/repos/LibreSprite/LibreSprite/releases/latest
abruf: 2026-12-26
beleg: stark
fallstricke: Eigene Entwicklungslinie seit 2016: nicht annehmen, dass Funktionen oder Kommandozeile von Aseprite dort gleich sind (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-05
art: werkzeug
was: Pixelorama ist ein freier Pixel-Art-Editor mit Zeitleiste, Animations-Markierungen und Export als PNG, Sprite-Sheet, GIF oder Video; es gibt Desktop- und Web-Fassung.
wofuer: Sprites und Kacheln zeichnen und animieren.
version: 1.2.5
versionsdatum: 2026-12-22
lizenz: MIT
quelle: https://github.com/Orama-Interactive/Pixelorama | https://api.github.com/repos/Orama-Interactive/Pixelorama/releases/latest
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-06
art: arbeitsweg
was: Pixelorama hat eine Kommandozeile mit --export, --spritesheet, --scale (ganze Zahl) und --json für den Export ohne Handarbeit.
wofuer: Export im Build-Skript.
quelle: https://www.oramainteractive.com/Pixelorama-Docs/user_manual/cli/
abruf: 2026-12-26
beleg: stark
fallstricke: Die Kommandozeile gibt es nur auf Desktop-Systemen, nicht in der Web-Fassung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-07
art: werkzeug
was: Krita ist ein Malprogramm mit Animationsfunktion, das eine Animation als Bildfolge oder als GIF- bzw. Videodatei ausgibt.
wofuer: Handgemalte Bild-für-Bild-Animation; die Bildfolge lässt sich danach in einen Atlas packen (eigener Schluss).
version: 5.3.5
versionsdatum: 2026-11-25
lizenz: GPL-3.0
quelle: https://docs.krita.org/en/reference_manual/render_animation.html | https://krita.org/en/posts/ | https://github.com/KDE/krita
abruf: 2026-12-26
beleg: stark
fallstricke: Die Render-Doku beschreibt Bildfolge und Video, keinen Sprite-Sheet-Export; neben 5.3.x gibt es eine 6.x-Linie.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-08
art: fallstrick
was: Browser glätten hochskalierte Bilder standardmäßig; für scharfe Pixel-Art braucht es image-rendering: pixelated (CSS) oder imageSmoothingEnabled = false (Canvas 2D).
wofuer: Jedes Pixel-Art-Spiel im Browser.
quelle: https://developer.mozilla.org/en-US/docs/Games/Techniques/Crisp_pixel_art_look | https://developer.mozilla.org/en-US/docs/Web/API/CanvasRenderingContext2D/imageSmoothingEnabled
abruf: 2026-12-26
beleg: stark
fallstricke: Ist das Verhältnis von Geräte- zu CSS-Pixel nicht ganzzahlig (etwa bei Seiten-Zoom), werden auch mit pixelated manche Pixel ungleich groß.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-09
art: arbeitsweg
was: Godot kann seit 4.2 den Skalierfaktor des Bildes auf ganze Zahlen beschränken (Stretch Scale Mode „integer“), damit jedes Spielpixel gleich groß erscheint.
wofuer: Pixel-Art in Godot auf verschieden großen Bildschirmen.
quelle: https://docs.godotengine.org/en/stable/tutorials/rendering/multiple_resolutions.html
abruf: 2026-12-26
beleg: stark
fallstricke: Passt das Fenster nicht als Vielfaches, bleiben schwarze Ränder.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-10
art: erkenntnis
was: Beim Drehen von Pixel-Art erzeugt das Verfahren RotSprite deutlich weniger Fehler als das einfache Nächster-Nachbar-Drehen und bringt keine neuen Farben ins Bild.
wofuer: Gedrehte Sprites, deren Palette erhalten bleiben soll.
quelle: https://en.wikipedia.org/wiki/Pixel-art_scaling_algorithms
abruf: 2026-12-26
beleg: schwach
fallstricke: Es arbeitet intern mit einer achtfachen Vergrößerung; ob das zur Laufzeit zu teuer ist, ist nicht gemessen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-11
art: fallstrick
was: Falschfarbige (etwa dunkle) Ränder um Sprites entstehen, wenn die Grafikkarte beim Filtern die Farbwerte voll durchsichtiger Pixel mit den sichtbaren Nachbarn mischt.
wofuer: Jedes Spiel mit transparenten Sprites, die skaliert, gedreht oder zwischen Pixeln bewegt werden.
quelle: https://www.adriancourreges.com/blog/2017/05/09/beware-of-transparent-pixels
abruf: 2026-12-26
beleg: schwach
fallstricke: Derselbe Effekt kann beim Erzeugen von Mipmaps (verkleinerte Vorstufen einer Textur) auftreten.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-12
art: arbeitsweg
was: Gegen die Ränder hilft vormultipliziertes Alpha (Farbe wird vorab mit der Deckkraft malgenommen) oder das „Alpha Bleeding“ (durchsichtige Pixel bekommen die Farbe des nächsten deckenden Pixels).
wofuer: Saubere Kanten bei gefilterten Sprites.
quelle: https://www.adriancourreges.com/blog/2017/05/09/beware-of-transparent-pixels | https://www.codeandweb.com/texturepacker/documentation/texture-settings
abruf: 2026-12-26
beleg: mittel
fallstricke: Vormultipliziertes Alpha muss zur Mischeinstellung beim Zeichnen passen (eigener Schluss, gestützt auf SW-T07-13).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-13
art: fallstrick
was: Godot richtet Texturränder beim Import standardmäßig selbst (fix_alpha_border); wer stattdessen premult_alpha einschaltet, braucht zusätzlich ein Material oder Shader mit vormultiplizierter Mischung.
wofuer: Godot-Projekte mit dunklen Sprite-Rändern.
quelle: https://docs.godotengine.org/en/stable/classes/class_resourceimportertexture.html
abruf: 2026-12-26
beleg: stark
fallstricke: Nur den Import umzustellen reicht nicht, die Darstellung muss mit umgestellt werden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Atlanten

```spielwissen
kennung: SW-T07-14
art: erkenntnis
was: Ein Textur-Atlas (viele Bilder in einer Textur) erlaubt, mehr Zeichenaufrufe zu weniger, größeren Paketen zu bündeln, weil ein Texturwechsel das Paket unterbricht.
wofuer: 2D-Spiele mit vielen Sprites.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/WebGL_API/WebGL_best_practices | https://pixijs.com/8.x/guides/concepts/performance-tips
abruf: 2026-12-26
beleg: stark
fallstricke: Manche Renderer bündeln auch mehrere Texturen (PixiJS: bis zu 16, je nach Hardware), ein Atlas ist dort nicht der einzige Weg.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-15
art: erkenntnis
was: Laut den bei web3dsurvey gesammelten WebGL2-Meldungen erlauben 100 % mindestens 4096 Pixel Texturkante und 98 % mindestens 8192; auf Android erreichen nur 77 % die 8192.
wofuer: Größe eines Atlas für Web- und Handy-Spiele festlegen.
quelle: https://web3dsurvey.com/webgl2/parameters/MAX_TEXTURE_SIZE | https://developer.mozilla.org/en-US/docs/Web/API/WebGLRenderingContext/getParameter
abruf: 2026-12-26
beleg: stark
fallstricke: Die Zahlen sind eine Stichprobe gemeldeter Geräte und ändern sich; das Limit des Geräts liefert zur Laufzeit MAX_TEXTURE_SIZE.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-16
art: fallstrick
was: Die Godot-Doku warnt, dass Mobil- und Web-Plattformen Texturen über 4096×4096 meist nicht anzeigen können; die Import-Einstellung size_limit verkleinert beim Import, ohne die Quelldatei zu ändern.
wofuer: Große Sprite-Sheets in Godot-Spielen für Handy oder Browser.
quelle: https://docs.godotengine.org/en/stable/classes/class_resourceimportertexture.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Verkleinerung nutzt kubische Interpolation; bei Pixel-Art lieber den Atlas teilen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-17
art: werkzeug
was: TexturePacker packt Einzelbilder zu Sprite-Sheets mit Datendatei und kennt Trimmen, Abstände, Extrude, Multipack (mehrere Texturen) und eine Höchstgröße (Vorgabe 2048).
wofuer: Atlanten automatisch im Build erzeugen.
version: nicht erhoben
versionsdatum: nicht erhoben
lizenz: proprietär
quelle: https://www.codeandweb.com/texturepacker/documentation/texture-settings | https://www.codeandweb.com/texturepacker | https://www.codeandweb.com/texturepacker/download
abruf: 2026-12-26
beleg: stark
fallstricke: Lizenzpflichtig; für Build-Server nennt der Anbieter eine eigene CI-Lizenz.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-18
art: arbeitsweg
was: Extrude wiederholt die Randpixel eines Sprites nach außen und kann laut Anbieter in manchen Fällen Flackern verringern, wenn Sprites aneinanderstoßen; Abstand zwischen den Sprites (shape padding) soll Fehler durch Nachbar-Sprites vermeiden.
wofuer: Atlanten und aneinandergesetzte Kacheln.
quelle: https://www.codeandweb.com/texturepacker/documentation/texture-settings | https://www.codeandweb.com/texturepacker/knowledgebase/sprite-extrude
abruf: 2026-12-26
beleg: stark
fallstricke: Die Größe des Sprites ändert sich durch Extrude nicht; der Anbieter rät davon ab, den Wert auf 0 zu setzen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-19
art: werkzeug
was: free-tex-packer ist ein freier Atlas-Packer (Web und Desktop) mit Drehen, Trimmen, Multipack und Ausgabeformaten unter anderem für PixiJS, Phaser, Godot und cocos2d.
wofuer: Atlanten ohne Kaufpreis.
version: 0.6.7
versionsdatum: 2021-04-29
lizenz: MIT
quelle: https://github.com/odrick/free-tex-packer | https://api.github.com/repos/odrick/free-tex-packer/releases/latest | https://registry.npmjs.org/free-tex-packer-core
abruf: 2026-12-26
beleg: stark
fallstricke: Die letzte Desktop-Veröffentlichung ist von 2021; das npm-Paket free-tex-packer-core (0.5.0) ist von 2026-11.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-20
art: werkzeug
was: free-tex-packer-cli baut aus einer Projektdatei des free-tex-packer den Atlas auf der Kommandozeile.
wofuer: Atlas im Build-Skript.
version: 0.4.1
versionsdatum: 2026-11-24
lizenz: MIT
quelle: https://github.com/odrick/free-tex-packer-cli | https://registry.npmjs.org/free-tex-packer-cli
abruf: 2026-12-26
beleg: stark
fallstricke: Die Projektdatei wird laut Anleitung mit der Desktop-App erstellt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-21
art: werkzeug
was: maxrects-packer ist eine JavaScript-Bibliothek, die Rechtecke (Bilder oder Schriftzeichen) auf eine oder mehrere Atlas-Seiten verteilt.
wofuer: Eigener Atlas-Schritt im Build oder zur Laufzeit.
version: 3.0.0
versionsdatum: 2026-10-15
lizenz: MIT
quelle: https://registry.npmjs.org/maxrects-packer | https://github.com/soimy/maxrects-packer
abruf: 2026-12-26
beleg: stark
fallstricke: Sie ordnet nur an; das Zeichnen ins Bild und die Randbehandlung bleiben Aufgabe des Aufrufers (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-22
art: arbeitsweg
was: PixiJS lädt einen Atlas über die JSON-Datendatei und stellt Einzel-Texturen und Animationen daraus bereit.
wofuer: Web-2D-Spiele mit PixiJS.
quelle: https://pixijs.download/release/docs/assets.Spritesheet.html
abruf: 2026-12-26
beleg: stark
fallstricke: Das Datenformat führt Ausschnitt, Quellgröße und Anker je Bild; der gewählte Packer muss ein passendes Format schreiben (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-23
art: erkenntnis
was: Für die Grafikkarte komprimierte Texturformate brauchen weniger Grafikspeicher als JPG oder PNG, die in der Übertragung meist kleiner sind.
wofuer: Speicherbudget bei vielen Atlanten, besonders auf Handys.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/WebGL_API/WebGL_best_practices | https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_images.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Bildqualität ist schlechter als bei JPG, und die Formate unterscheiden sich je Gerät; Godot rät für Pixel-Art von VRAM-Kompression ab.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Skelett-Animation

```spielwissen
kennung: SW-T07-24
art: erkenntnis
was: Godot bringt Cutout-Animation (Figur aus beweglichen Einzelteilen) und 2D-Skelette mit verformbaren Polygonen selbst mit; laut Doku lassen sich dort auch Effekte, Töne und Skript-Aufrufe mit animieren.
wofuer: Wahl zwischen Engine-Bordmitteln und externem Animationswerkzeug.
quelle: https://docs.godotengine.org/en/stable/tutorials/animation/2d_skeletons.html | https://docs.godotengine.org/en/stable/tutorials/animation/cutout_animation.html
abruf: 2026-12-26
beleg: stark
fallstricke: Beide Seiten (2D-Skelette, Cutout-Animation) sind selbst als noch nicht auf Godot 4.8 nachgeführt markiert.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-25
art: werkzeug
was: Spine ist ein kommerzieller Editor für 2D-Skelett-Animation mit Laufzeit-Bibliotheken; die Kauffassung Professional kostet laut Kaufseite 379 US-Dollar (dort neben durchgestrichen 449).
wofuer: Figuren mit vielen Bewegungen, die sich Teile teilen.
version: 4.3.17 (spine-core)
versionsdatum: 2026-12-24
lizenz: proprietär (Spine Editor License, Spine Runtimes License)
quelle: https://esotericsoftware.com/spine-purchase | https://registry.npmjs.org/@esotericsoftware/spine-core | https://esotericsoftware.com/spine-editor-license | https://esotericsoftware.com/spine-runtimes-license
abruf: 2026-12-26
beleg: stark
fallstricke: Ab 500.000 US-Dollar Jahresumsatz oder Finanzierung ist Spine Enterprise (Jahreslizenz) vorgeschrieben. Die Version oben ist die des npm-Pakets spine-core, nicht des Editors.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-26
art: fallstrick
was: Wer die Spine-Laufzeit in ein Spiel einbaut, braucht dafür eine Spine-Editor-Lizenz, sonst müsste jeder Nutzer des Spiels eine eigene haben; die Testfassung reicht dafür nicht.
wofuer: Vor dem ersten Einbau einer Spine-Laufzeit klären.
quelle: https://esotericsoftware.com/spine-runtimes-license | https://esotericsoftware.com/spine-editor-license
abruf: 2026-12-26
beleg: stark
fallstricke: Der Lizenztext muss mitgeliefert werden; der Stand der Lizenz (laut Seite 2026-11-14) kann sich ändern.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-27
art: fallstrick
was: Haupt- und Nebenversion des Spine-Editors, der die Daten ausgibt, müssen zur Spine-Laufzeit passen, sonst kann die Laufzeit sie nicht lesen.
wofuer: Versionen von Editor und Spiel gemeinsam festschreiben.
quelle: https://esotericsoftware.com/spine-versioning | https://registry.npmjs.org/@esotericsoftware/spine-phaser | https://registry.npmjs.org/@esotericsoftware/spine-core
abruf: 2026-12-26
beleg: stark
fallstricke: Die npm-Pakete stehen nicht alle auf gleichem Stand: spine-phaser hatte beim Abruf als neueste Version 4.1.56, spine-core 4.3.17.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-28
art: werkzeug
was: Rive ist ein Editor für interaktive Animationen mit Zustandsautomaten; eine .riv-Datei läuft in offenen Laufzeiten für Web, Mobil und Spiel-Engines (unter anderem Unity und Unreal).
wofuer: Animierte Oberflächen und Figuren mit Zustandswechseln.
version: 2.61.0 (@rive-app/canvas)
versionsdatum: 2026-12-17
lizenz: MIT (Web-Laufzeit @rive-app/canvas)
quelle: https://registry.npmjs.org/@rive-app/canvas | https://rive.app/docs/runtimes/getting-started | https://rive.app/docs/editor/exporting
abruf: 2026-12-26
beleg: stark
fallstricke: MIT ist hier nur für das Web-Paket @rive-app/canvas abgelesen; der Editor ist ein Dienst mit Tarifen (SW-T07-29).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-29
art: fallstrick
was: Im kostenlosen Rive-Tarif zeigen ausgegebene Dateien einen Rive-Startbildschirm; ohne ihn geht es laut Preisseite der Doku ab Cadet (108 US-Dollar je Platz und Jahr oder 17 im Monat).
wofuer: Kosten vor der Wahl von Rive prüfen.
quelle: https://rive.app/docs/account-admin/pricing.md | https://rive.app/docs/editor/exporting | https://rive.app/blog/rive-s-new-9-mo-plan
abruf: 2026-12-26
beleg: stark
fallstricke: Widerspruch zwischen Anbieter-Seiten: die Ankündigung vom Oktober 2025 sagte, Exporte brauchten einen bezahlten Tarif; die Doku nennt jetzt Export mit Startbildschirm auch kostenlos.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-30
art: erkenntnis
was: DragonBones wird von seinem Nachfolge-Angebot als LoongBones weitergeführt, ein Online-Werkzeug für 2D-Skelett-Animation mit Spine-Daten-Unterstützung, Konto, monatlichem Kontingent für den eingebauten KI-Helfer und VIP-Stufe.
wofuer: Bestand mit DragonBones-Daten oder Suche nach einer Spine-Alternative.
quelle: https://www.loongbones.com/ | https://forum.defold.com/t/hope-defold-can-continue-to-support-the-new-loongbones/81757
abruf: 2026-12-26
beleg: schwach
fallstricke: Ein Forenbeitrag von 2025 nennt LoongBones völlig kostenlos, die Seite zeigt jetzt eine 7-Tage-Probe und VIP; Laut Seite lässt sich nach der Probe ohne Bezahlung zwar öffnen und bearbeiten, aber nicht neu anlegen, speichern oder exportieren (Tarif mit 16,7 Yuan je Monat bei Jahreszahlung 199,9); die Lizenz des Werkzeugs ist nicht erhoben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-31
art: werkzeug
was: DragonBonesJS ist die freie JavaScript-Laufzeit für DragonBones-Daten (unter anderem für PixiJS und Phaser).
wofuer: Vorhandene DragonBones-Animationen im Browser abspielen.
version: 3.0.1
versionsdatum: 2015-01-06
lizenz: MIT
quelle: https://github.com/DragonBones/DragonBonesJS | https://api.github.com/repos/DragonBones/DragonBonesJS/releases/latest | https://api.github.com/repos/DragonBones/DragonBonesJS/commits | https://api.github.com/repos/DragonBones/Tools
abruf: 2026-12-26
beleg: stark
fallstricke: Die letzte als Release markierte Version ist von 2015, das Repository hatte aber 2025 und 2026 noch Änderungen; die separate Werkzeug-Sammlung DragonBones/Tools wurde zuletzt 2022 geändert.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-32
art: werkzeug
was: DB Reborn wandelt alte DragonBones-JSON-Dateien (v3.3) in das Spine-JSON-Format um.
wofuer: Altbestand in Engines übernehmen, die Spine-Daten lesen.
version: nicht erhoben
versionsdatum: nicht erhoben
lizenz: Freeware, Quelltext nicht offen (Berichtigung des Autors im selben Thema; der erste Beitrag nennt das Werkzeug noch quelloffen)
quelle: https://forum.defold.com/t/db-reborn-convert-old-dragonbones-json-to-spinejson-files/82479
abruf: 2026-12-26
beleg: schwach
fallstricke: Vorstellung durch den Autor selbst; Kurven werden laut Beitrag nur versuchsweise erhalten. Das Abspielen von Spine-Daten unterliegt der Spine-Lizenz (eigener Schluss, SW-T07-26).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Kachel-Karten

```spielwissen
kennung: SW-T07-33
art: werkzeug
was: Tiled ist ein freier Editor für Kachel-Karten (Level aus gleich großen Feldern) mit Ausgabe unter anderem als JSON, Lua und CSV.
wofuer: Level für 2D-Spiele unabhängig von der Engine bauen.
version: 1.12.2
versionsdatum: 2026-05-27
lizenz: GPL (Editor), BSD-2-Clause (libtiled)
quelle: https://api.github.com/repos/mapeditor/tiled/releases/latest | https://doc.mapeditor.org/en/stable/manual/export-generic/ | https://raw.githubusercontent.com/mapeditor/tiled/master/COPYING
abruf: 2026-12-26
beleg: stark
fallstricke: Der CSV-Export enthält nur Kachelebenen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-34
art: arbeitsweg
was: Das JSON-Format von Tiled deckt laut Doku alle Tiled-Funktionen ab; Kacheldaten liegen als Zahlenliste oder als base64-Text vor, der mit zlib, gzip oder zstd gepackt sein kann, bei unbegrenzten Karten in Blöcken (chunks).
wofuer: Eigenen Kartenlader schreiben oder einen vorhandenen prüfen.
quelle: https://doc.mapeditor.org/en/stable/reference/json-map-format/ | https://doc.mapeditor.org/en/stable/manual/export-generic/ | https://doc.mapeditor.org/en/stable/reference/tmx-map-format/
abruf: 2026-12-26
beleg: stark
fallstricke: Ein Lader muss genau die Kodierung und Packung können, die die Karte benutzt (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-35
art: fallstrick
was: In Tiled-Karten stecken Spiegel- und Dreh-Markierungen in den obersten vier Bits der Kachelnummer; man muss sie auslesen und löschen, bevor die Nummer die Kachel bezeichnet.
wofuer: Jeder selbst geschriebene Lader für Tiled-Karten.
quelle: https://doc.mapeditor.org/en/stable/reference/global-tile-ids/
abruf: 2026-12-26
beleg: stark
fallstricke: Kachelnummern gelten nur innerhalb einer Karte; dieselbe Kachel kann in einer anderen Karte eine andere Nummer haben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-36
art: arbeitsweg
was: Tiled wählt mit dem Terrain-Pinsel passende Übergangskacheln selbst: ein vollständiger Ecken- oder Kanten-Satz für zwei Gelände hat 16 Kacheln, ein vollständiger gemischter 256, wobei auch der verkleinerte 47er-Satz („Blob“) nutzbar ist.
wofuer: Aufwand für Übergangsgrafik vor dem Zeichnen abschätzen.
quelle: https://doc.mapeditor.org/en/stable/manual/terrain/
abruf: 2026-12-26
beleg: stark
fallstricke: Die Kacheln müssen im Editor erst mit ihren Gelände-Angaben versehen werden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-37
art: erkenntnis
was: Beim Autotiling (automatische Kachelwahl nach den Nachbarn) braucht das Ecken-Verfahren „Marching Squares“ 16 Kacheln; der „Blob“-Satz mit 47 Kacheln plus einer leeren deckt alle unterscheidbaren Fälle der acht Nachbarn ab, wenn eine Ecke nur zählt, falls beide angrenzenden Kantennachbarn belegt sind.
wofuer: Kachelsatz planen, auch für selbst geschriebene Kachelwahl.
quelle: https://www.boristhebrave.com/2013/07/14/tileset-roundup/ | https://www.boristhebrave.com/permanent/24/06/cr31/stagecast/wang/blob.html
abruf: 2026-12-26
beleg: mittel
fallstricke: Laut Autor lässt sich der Blob-Satz aus 20 Viertelkacheln plus Leerkachel zusammensetzen, wenn man bereit ist, jede Kachel aus vier Vierteln zu montieren.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-38
art: arbeitsweg
was: Automapping in Tiled ersetzt oder setzt Kacheln nach eigenen Regelkarten, auch während des Zeichnens.
wofuer: Wiederkehrende Verzierungen und Korrekturen im Level automatisieren.
quelle: https://doc.mapeditor.org/en/stable/manual/automapping/
abruf: 2026-12-26
beleg: stark
fallstricke: Seit Tiled 1.9 verhält sich das System anders als früher; alte Regeln sollen sich laut Doku weiter gleich verhalten, ein Blick auf die Hinweise zum Umstellen wird dennoch empfohlen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-39
art: werkzeug
was: LDtk ist ein freier 2D-Level-Editor mit Auto-Ebenen nach Regeln, typisierten Objekten, JSON-Ausgabe, direktem Laden von .aseprite-Dateien und wahlweisem Tiled-Export.
wofuer: Level für Seitenansicht und Draufsicht.
version: 1.5.3
versionsdatum: 2024-01-15
lizenz: MIT
quelle: https://ldtk.io/ | https://api.github.com/repos/deepnight/ldtk/releases/latest | https://raw.githubusercontent.com/deepnight/ldtk/master/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Anbieter keine isometrischen Karten; die letzte Veröffentlichung ist vom Januar 2024.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-40
art: fallstrick
was: Das JSON-Format von LDtk ändert sich mit dem Programm; wer einen eigenen Importer schreibt, soll laut Doku die Liste der brechenden Änderungen verfolgen.
wofuer: Eigener LDtk-Lader.
quelle: https://ldtk.io/docs/game-dev/json-overview/
abruf: 2026-12-26
beleg: stark
fallstricke: Ein Update des Editors kann den Lader brechen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-41
art: fallstrick
was: Zwischen Kacheln können Linien oder falsche Farben an den Rändern erscheinen; Godot legt dagegen mit „Use Texture Padding“ intern 1 Pixel Rand um jede Kachel an.
wofuer: Jedes Spiel mit Kachel-Karten, besonders mit Texturfilterung.
quelle: https://docs.godotengine.org/en/stable/classes/class_tilesetatlassource.html | https://docs.godotengine.org/en/stable/tutorials/2d/using_tilesets.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Doku empfiehlt, die Einstellung an zu lassen, solange sie keine Darstellungsfehler macht.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T07-42
art: werkzeug
was: tile-extruder (Web-App, Kommandozeile, Bibliothek) verbreitert die Ränder jeder Kachel eines Kachelbilds, gegen durchscheinende Nachbarfarben („Bleeding“).
wofuer: Kachelbilder für Engines ohne eingebauten Randschutz.
version: 3.0.0
versionsdatum: 2026-11-22
lizenz: ISC
quelle: https://github.com/sporadic-labs/tile-extruder | https://registry.npmjs.org/tile-extruder
abruf: 2026-12-26
beleg: stark
fallstricke: Durch die Verbreiterung ändern sich Abstand und Rand im Kachelbild; die Angaben in Karte oder Lader anpassen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```
