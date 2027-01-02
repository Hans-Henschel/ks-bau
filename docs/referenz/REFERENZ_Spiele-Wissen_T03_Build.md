> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T03: Projekt-Gerüst, Bau und Export

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Build-Werkzeuge, Ausgabe für Web, Desktop-Hüllen, Mobil, Konsolen.

**Suchbegriffe (2026-12-26):** „Godot docs exporting for the Web threads cross-origin isolation SharedArrayBuffer limitations“ | „Unity manual Web build compression Content-Encoding server headers decompression fallback“ | „itch.io HTML5 game upload limits zip 1000 files 500MB SharedArrayBuffer support“ | „Steamworks SteamPipe upload depot steamcmd run_app_build documentation“ | „Google Play target API level requirement 2026 games“ | „Godot console export docs Nintendo Switch PlayStation Xbox third-party publishers NDA“ | „Apple upcoming requirements 2026 minimum SDK Xcode App Store Connect uploads“ | „ID@Xbox register game developer program; Nintendo developer portal registration; PlayStation Partners register“ | „Unity command line arguments batchmode -executeMethod -quit build player documentation“ | „Unreal Engine build operations cooking packaging command line BuildCookRun RunUAT documentation“ | „Unity console platforms Pro license required closed platform PlayStation Nintendo Switch platform approval“ | „game project template starter Phaser vite TypeScript official template create-game“ | „Electron game Steam overlay not working in-process-gpu steamworks“ | „Electron vs Tauri game WebGL performance Linux WebKitGTK“ | „Capacitor game Android iOS WebView performance games guide“ | „game project scaffolding bundler“

Womit ein Spiel gebaut, gestartet und ausgeliefert wird.

## Build-Werkzeuge

```spielwissen
kennung: SW-T03-01
art: werkzeug
was: vite ist Entwicklungsserver und Build-Werkzeug für Web-Projekte.
wofuer: Browser-Spiele mit JavaScript oder TypeScript.
version: 8.4.1
versionsdatum: 2026-12-02
lizenz: MIT
quelle: https://registry.npmjs.org/vite | https://github.com/vitejs/vite
abruf: 2026-12-29
beleg: stark
fallstricke: Verlangt Node ≥ 20.19 bzw. ≥ 22.12.
erprobt_in: ein eigenes Spiel (nicht öffentlich)
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T03-02
art: arbeitsweg
was: Engine-Starts (Unity, Unreal) holen sich vorher bei der Startkoordination (Einlass-Skript von ks-bau, das rechenlastige Läufe bei hoher Last warten lässt und nach Rang und Ankunft einlässt) Einlass, mit `einlass("engine", "<kennung>")` um den ganzen Engine-Schritt.
wofuer: Spiel-Projekte mit schweren Engine-Läufen auf gemeinsam genutzten Rechnern.
quelle: https://github.com/Hans-Henschel/ks-bau/blob/05d29c6366dc63a2520eca453a09b01b220d34cb/docs/tech/scripts/11p_startkoordination.md (Abschnitt „Fremd-Projekte“)
abruf: 2026-12-29
beleg: stark
fallstricke: Die Koordination ist fail-open: abgeschaltet oder gestört läuft der Start ohne Platz.
erprobt_in: ein eigenes Spiel (nicht öffentlich)
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T03-03
art: werkzeug
was: create-vite legt aus einer Vorlage ein neues Vite-Projekt an (Gerüst: fertige Ordner und Startdateien), mit `npm create vite@latest`, auch ohne Rückfragen (`--no-interactive`).
wofuer: Start eines Web-Spiels mit JavaScript oder TypeScript ohne Spiele-Rahmenwerk.
version: 9.4.2
versionsdatum: 2026-12-21
lizenz: MIT
quelle: https://registry.npmjs.org/create-vite | https://vite.dev/guide/
abruf: 2026-12-26
beleg: stark
fallstricke: Manche Vorlagen verlangen ein höheres Node als Vite selbst.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-04
art: werkzeug
was: `@phaserjs/create-game` ist das offizielle Werkzeug, das ein Phaser-Projekt aus Vorlagen für verschiedene Bundler (Werkzeug, das Quelldateien zu wenigen Auslieferungs-Dateien packt) anlegt.
wofuer: Start eines 2D-Web-Spiels mit Phaser.
version: 1.3.2
versionsdatum: 2026-04-21
lizenz: MIT
quelle: https://registry.npmjs.org/@phaserjs/create-game | https://github.com/phaserjs/create-game
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-05
art: fallstrick
was: Die Vorlage `template-vite-ts` von Phaser ruft bei `npm run dev` und `npm run build` über `log.js` eine Adresse des Herstellers auf (Vorlagenname, dev oder prod, Phaser-Version).
wofuer: Projekte aus Hersteller-Vorlagen; Start-Skripte vor dem ersten Lauf lesen.
quelle: https://raw.githubusercontent.com/phaserjs/template-vite-ts/main/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Abschalten: `dev-nolog` und `build-nolog` nutzen oder `log.js` samt Aufruf entfernen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-06
art: werkzeug
was: esbuild ist ein sehr schneller Bundler für Web-Projekte mit eingebauter Unterstützung für JavaScript, TypeScript, CSS und JSX.
wofuer: Web-Spiele, die nur einen Bundler ohne Entwicklungs-Umgebung darum brauchen.
version: 0.28.2
versionsdatum: 2026-08-08
lizenz: MIT
quelle: https://registry.npmjs.org/esbuild | https://esbuild.github.io/ | https://esbuild.github.io/content-types/
abruf: 2026-12-26
beleg: stark
fallstricke: esbuild prüft keine Typen; `tsc -noEmit` muss daneben laufen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-07
art: arbeitsweg
was: Godot exportiert ohne Oberfläche mit `godot --headless --export-release <Vorlage> <Pfad>`; der Vorlagenname muss in `export_presets.cfg` stehen und die Export-Schablonen (vorgebaute Engine je Plattform) müssen installiert sein (oder eine eigene Schablone ist in der Vorlage angegeben).
wofuer: Automatische Builds von Godot-Spielen, etwa in CI (automatischer Prüf- und Baulauf).
quelle: https://docs.godotengine.org/en/stable/tutorials/editor/command_line_tutorial.html
abruf: 2026-12-26
beleg: stark
fallstricke: Ein relativer Zielpfad gilt ab dem Projektordner, nicht ab dem Startordner.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-08
art: fallstrick
was: Godot trennt `export_presets.cfg` (kann in die Versionsverwaltung) von `.godot/export_credentials.cfg` (Passwörter und Schlüssel, gehört nicht hinein).
wofuer: Godot-Projekte mit signierten Builds oder CI.
quelle: https://docs.godotengine.org/en/stable/tutorials/export/exporting_projects.html | https://raw.githubusercontent.com/abarichello/godot-ci/master/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Fehlt die Zugangsdatei auf einem neuen Rechner, fehlen Export-Einstellungen; Signier-Schlüssel nie einchecken.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-09
art: werkzeug
was: godot-ci ist ein Docker-Abbild (fertig eingerichtete Laufumgebung), das Godot-Spiele exportiert und nach GitHub Pages, GitLab Pages oder itch.io ausliefert.
wofuer: Godot-Spiele mit automatischem Bau und Ausliefern.
version: 4.8-stable
versionsdatum: 2026-12-11
lizenz: MIT
quelle: https://github.com/abarichello/godot-ci | https://raw.githubusercontent.com/abarichello/godot-ci/master/README.md | https://github.com/abarichello/godot-ci/releases/latest
abruf: 2026-12-26
beleg: stark
fallstricke: Die Namen der Export-Vorlagen im CI-Skript müssen genau, auch in Groß- und Kleinschreibung, zu `export_presets.cfg` passen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-10
art: arbeitsweg
was: Unity baut ohne Oberfläche mit `-batchmode -quit -executeMethod Klasse.Methode`; die statische Methode liegt in einem `Editor`-Ordner, ein Fehler wird über eine Ausnahme oder `EditorApplication.Exit` als Fehlercode gemeldet.
wofuer: Automatische Builds von Unity-Spielen.
quelle: https://docs.unity.com/en-us/engine/6000.0/manual/unity-editor/command-line-arguments/editor
abruf: 2026-12-26
beleg: stark
fallstricke: Dasselbe Projekt lässt sich im Batch-Modus nicht öffnen, solange der Editor es offen hat; `-quit` kann bei nebenläufigem Code hängen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-11
art: werkzeug
was: game-ci/unity-builder ist eine GitHub-Action (fertiger CI-Baustein), die Unity-Projekte für verschiedene Zielplattformen baut.
wofuer: Unity-Spiele mit Bau auf GitHub.
version: v6.0.1
versionsdatum: 2026-12-11
lizenz: MIT
quelle: https://github.com/game-ci/unity-builder | https://game.ci/docs/github/builder | https://github.com/game-ci/unity-builder/releases/latest
abruf: 2026-12-26
beleg: stark
fallstricke: Braucht Unity-Zugangsdaten als CI-Geheimnisse; die Personal-Lizenz verlangt einmal eine Aktivierung von Hand.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-12
art: arbeitsweg
was: Unreal packt ein Spiel über das Automation Tool mit dem Befehl `BuildCookRun` (`RunUAT.bat`), in Stufen wie Kompilieren, „Cooken“ (Inhalte ins Plattform-Format wandeln) und Bereitstellen.
wofuer: Automatische Builds von Unreal-Spielen.
quelle: https://dev.epicgames.com/documentation/unreal-engine/build-operations-cooking-packaging-deploying-and-running-projects-in-unreal-engine
abruf: 2026-12-26
beleg: stark
fallstricke: Die Doku rät, die Befehlszeile über ein eigenes Start-Profil erzeugen zu lassen statt sie von Hand zu schreiben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-13
art: fallstrick
was: GitHub warnt bei Dateien über 50 MiB und weist Dateien über 100 MiB ab; größere Dateien brauchen Git LFS (Ablage großer Dateien neben Git).
wofuer: Spiele mit großen Ton-, Bild- oder Modell-Dateien; vor dem ersten großen Commit klären.
quelle: https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github | https://git-lfs.com/
abruf: 2026-12-26
beleg: stark
fallstricke: Eine einmal eingecheckte große Datei bleibt in der Historie.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Ausgabe für Web

```spielwissen
kennung: SW-T03-14
art: fallstrick
was: Ein Vite-Build zielt ohne Einstellung (Stand Vite 8) auf Chrome und Edge ab 111, Firefox ab 114 und Safari ab 16.4 und wandelt nur Syntax um, ohne fehlende Browser-Funktionen nachzurüsten (Polyfills).
wofuer: Web-Spiele, die auch ältere Geräte erreichen sollen.
quelle: https://vite.dev/guide/build.html
abruf: 2026-12-26
beleg: stark
fallstricke: Für ältere Browser braucht es `build.target` und gegebenenfalls `@vitejs/plugin-legacy`.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-15
art: fallstrick
was: Liegt ein Vite-Build in einem Unterordner, muss `base` passend gesetzt sein, sonst zeigen die Datei-Pfade ins Leere; bei unbekanntem Ort geht `./` (relativ).
wofuer: Auslieferung auf GitHub Pages, Portalen oder in Unterordnern.
quelle: https://vite.dev/guide/build.html | https://vite.dev/guide/static-deploy.html
abruf: 2026-12-26
beleg: stark
fallstricke: Zur Laufzeit zusammengesetzte Pfade brauchen `import.meta.env.BASE_URL`.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-16
art: fallstrick
was: Godot-4-Projekte in C# lassen sich laut Doku derzeit nicht fürs Web exportieren.
wofuer: Godot-Spiele, bei denen Web ein Ziel ist; vor der Sprachwahl prüfen.
quelle: https://docs.godotengine.org/en/stable/tutorials/export/exporting_for_web.html
abruf: 2026-12-26
beleg: stark
fallstricke: Stand der stabilen Doku am Abrufdatum; vor Projektstart neu prüfen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-17
art: erkenntnis
was: Godot 4 läuft im Web nur mit WebGL 2.0 und dem Renderer „Compatibility“, nicht mit Forward+ oder Mobile.
wofuer: Godot-Spiele mit Web-Ziel; Grafik früh im Web-Export ansehen.
quelle: https://docs.godotengine.org/en/stable/tutorials/export/exporting_for_web.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Doku nennt Probleme von Safari mit WebGL 2.0.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-18
art: erkenntnis
was: Godot exportiert fürs Web seit 4.3 bevorzugt und standardmäßig ohne Threads; mit Threads braucht die Seite besondere Server-Header (Cross-Origin-Isolation), was Werbung und fremde Einbindungen ausschließt.
wofuer: Godot-Web-Spiele auf Portalen oder eigenen Seiten.
quelle: https://docs.godotengine.org/en/stable/tutorials/export/exporting_for_web.html
abruf: 2026-12-26
beleg: stark
fallstricke: GDExtensions (native Erweiterungen) müssen eigens für das Web gebaut werden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-19
art: fallstrick
was: Im Godot-Web-Export läuft Ton standardmäßig als „Sample“: AudioEffects, Hall, Doppler und zur Laufzeit erzeugter Ton gehen dabei nicht.
wofuer: Godot-Web-Spiele, deren Klang an Effekten hängt.
quelle: https://docs.godotengine.org/en/stable/tutorials/export/exporting_for_web.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Wiedergabe als „Stream“ bringt die Funktionen zurück, mit mehr Verzögerung; manche Browser schränken das automatische Abspielen ein, dann startet Ton erst nach einer Eingabe.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-20
art: erkenntnis
was: Cross-Origin-Isolation (Voraussetzung für `SharedArrayBuffer`, gemeinsamen Speicher zwischen Threads) braucht `Cross-Origin-Opener-Policy: same-origin` und `Cross-Origin-Embedder-Policy: require-corp` oder `credentialless`.
wofuer: Web-Spiele mit Threads, egal mit welcher Engine.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/Window/crossOriginIsolated | https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Cross-Origin-Embedder-Policy
abruf: 2026-12-26
beleg: stark
fallstricke: Mit `require-corp` werden fremde Dateien ohne Freigabe (CORS oder CORP) blockiert.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-21
art: werkzeug
was: coi-serviceworker stellt die Cross-Origin-Isolation über einen Service Worker (Skript zwischen Seite und Netz) her, wenn man die Server-Header nicht setzen kann, etwa auf GitHub Pages.
wofuer: Web-Spiele mit Threads auf einfachem Datei-Hosting.
version: 0.1.7
versionsdatum: 2023-07-09
lizenz: MIT
quelle: https://registry.npmjs.org/coi-serviceworker | https://raw.githubusercontent.com/gzuidhof/coi-serviceworker/master/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Lädt die Seite beim ersten Besuch neu, muss vom eigenen Ursprung kommen und braucht HTTPS oder localhost; letzte Version von 2023.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-22
art: fallstrick
was: Ein Unity-Web-Build mit Kompression braucht vom Server den passenden `Content-Encoding`-Header (gzip oder br); ohne Server-Zugriff hilft „Decompression Fallback“, mit größerem Lader und langsamerem Laden.
wofuer: Unity-Spiele im Browser.
quelle: https://docs.unity.com/en-us/engine/6000.0/manual/platform-specific/webgl/building-distribution/deploying
abruf: 2026-12-26
beleg: stark
fallstricke: Brotli entpacken Chrome und Firefox nur über HTTPS selbst; vorhandene Server-Kompression kann stören.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-23
art: fallstrick
was: WebAssembly (`.wasm`, vorkompilierter Programmcode im Browser) muss mit dem Typ `application/wasm` ausgeliefert werden, damit der Browser schon beim Laden übersetzen kann.
wofuer: Web-Spiele mit Unity, Godot oder anderem WebAssembly.
quelle: https://docs.unity.com/en-us/engine/6000.0/manual/platform-specific/webgl/building-distribution/deploying | https://docs.godotengine.org/en/stable/tutorials/export/exporting_for_web.html
abruf: 2026-12-26
beleg: stark
fallstricke: Mit Unitys „Decompression Fallback“ entfällt dieses Übersetzen beim Laden trotzdem.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-24
art: fallstrick
was: itch.io nimmt ein HTML5-ZIP nur bis 1000 Dateien, 240 Zeichen je Pfad, 500 MB entpackt und 200 MB je Datei an; Dateinamen beachten Groß- und Kleinschreibung.
wofuer: Web-Spiele auf itch.io; Grenzen beim Bau-Zuschnitt mitdenken.
quelle: https://itch.io/docs/creators/html5
abruf: 2026-12-26
beleg: stark
fallstricke: Die Seite nennt Kontakt zu itch.io für Ausnahmen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-25
art: erkenntnis
was: itch.io bietet unter „Embed Options“ eine als experimentell angekündigte Option „SharedArrayBuffer support“; dabei scheitern fremde Anfragen und eingebettete Rahmen, und alte lokale Spielstände können unerreichbar werden.
wofuer: Web-Spiele mit Threads auf itch.io.
quelle: https://itch.io/t/2025776/sharedarraybuffer-enabled
abruf: 2026-12-26
beleg: schwach
fallstricke: Forum-Beitrag von 2022; die Aussagen zu Browsern (direktes Laden auf der Projektseite damals nur in Chrome, Firefox später nachgezogen) können überholt sein.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-26
art: werkzeug
was: butler ist das Befehlszeilen-Werkzeug von itch.io, das Ordner oder ZIP in einen Kanal hochlädt und bei weiteren Läufen nur die Änderungen überträgt.
wofuer: Wiederholtes Ausliefern an itch.io, auch aus CI.
version: v15.32.0
versionsdatum: 2026-10-06
lizenz: MIT
quelle: https://github.com/itchio/butler | https://itch.io/docs/butler/pushing.html | https://github.com/itchio/butler/releases/latest
abruf: 2026-12-26
beleg: stark
fallstricke: Der Stand ist gleich nach dem Hochladen live; „im Browser spielbar“ muss nach dem ersten Hochladen auf der Projektseite gesetzt werden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-27
art: fallstrick
was: GitHub Pages begrenzt eine Seite auf 1 GB und weich auf 100 GB Verkehr je Monat und ist nicht als Hosting für ein Online-Geschäft erlaubt.
wofuer: Web-Demos und Testbuilds auf GitHub Pages.
quelle: https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits
abruf: 2026-12-26
beleg: stark
fallstricke: Veröffentlichungen brechen nach 10 Minuten ab.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Desktop-Hüllen

```spielwissen
kennung: SW-T03-28
art: werkzeug
was: Electron verpackt eine Web-Anwendung mit eigenem Chromium und Node.js zum Desktop-Programm (Desktop-Hülle).
wofuer: Web-Spiele als Windows-, macOS- oder Linux-Programm mit gleichem Browser-Kern überall.
version: 45.8.2
versionsdatum: 2026-12-18
lizenz: MIT
quelle: https://registry.npmjs.org/electron | https://www.electronjs.org/docs/latest/why-electron | https://www.electronjs.org/docs/latest/tutorial/electron-timelines
abruf: 2026-12-26
beleg: stark
fallstricke: Die meisten Electron-Programme sind über 100 MB groß; gepflegt werden nur die drei neuesten Hauptversionen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-29
art: werkzeug
was: Tauri verpackt eine Web-Oberfläche mit dem WebView (eingebauter Browser-Baustein) des Betriebssystems statt mit eigenem Browser: WebView2 unter Windows, WebKit unter macOS und Linux.
wofuer: Web-Spiele als kleines Desktop- oder Mobil-Programm.
version: 2.13.1
versionsdatum: 2026-12-12
lizenz: Apache-2.0 OR MIT
quelle: https://registry.npmjs.org/@tauri-apps/cli | https://v2.tauri.app/concept/process-model/ | https://v2.tauri.app/reference/webview-versions/ | https://v2.tauri.app/start/prerequisites/
abruf: 2026-12-26
beleg: stark
fallstricke: Das Verhalten unterscheidet sich je Plattform; der Bau braucht Rust, unter Windows auch die C++-Build-Tools. Die Versionsangabe ist die der Befehlszeile `@tauri-apps/cli`.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-30
art: fallstrick
was: Unter Linux kann Tauri (WebKitGTK), am häufigsten mit NVIDIA-Grafik, ein leeres Fenster zeigen; außerdem kann WebGL unbemerkt auf einem langsamen Weg laufen, und der gemeldete Grafikchip taugt nicht zur Erkennung.
wofuer: Grafik-lastige Spiele mit Tauri und Linux-Ziel.
quelle: https://v2.tauri.app/develop/debug/linux-graphics/
abruf: 2026-12-26
beleg: stark
fallstricke: Auf echter Linux-Hardware testen (eigener Schluss); Umgehungen über Umgebungsvariablen kosten zum Teil Tempo.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-31
art: werkzeug
was: Electron Forge ist das offizielle Werkzeug-Paket, um Electron-Programme zu bauen, zu verpacken und zu signieren.
wofuer: Desktop-Builds mit Electron.
version: 8.1.2
versionsdatum: 2026-12-17
lizenz: MIT
quelle: https://registry.npmjs.org/@electron-forge/cli | https://www.electronjs.org/docs/latest/tutorial/code-signing
abruf: 2026-12-26
beleg: stark
fallstricke: Diese Version verlangt Node ab 22.13.0.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-32
art: werkzeug
was: electron-vite baut Haupt-, Vorlade- und Anzeige-Teil eines Electron-Programms mit einer gemeinsamen Vite-Einstellung.
wofuer: Electron-Spiele, deren Web-Teil mit Vite gebaut wird.
version: 6.0.0
versionsdatum: 2026-10-14
lizenz: MIT
quelle: https://registry.npmjs.org/electron-vite | https://electron-vite.org/guide/
abruf: 2026-12-26
beleg: stark
fallstricke: Verlangt Node ab 20.19 bzw. 22.12; das Paket-Register nennt für Version 6.0.0 Vite 6, 7 oder 8 (die Anleitung sagt noch Vite ab 5.0).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-33
art: fallstrick
was: Electron rät, für fremde (nachgeladene) Inhalte keine Node-Rechte zu geben und Kontext-Trennung und Sandbox (abgeschotteter Prozess) eingeschaltet zu lassen.
wofuer: Electron-Spiele, die etwas aus dem Netz anzeigen oder ausführen (auch Mods).
quelle: https://www.electronjs.org/docs/latest/tutorial/security
abruf: 2026-12-26
beleg: stark
fallstricke: `nodeIntegration: true` schaltet auch die Sandbox dieses Prozesses ab.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-34
art: werkzeug
was: steamworks.js bindet Funktionen von Steam (Steamworks) in Node- und Electron-Programme ein.
wofuer: Electron-Spiele auf Steam mit Erfolgen oder Overlay (Steam-Fenster über dem Spiel).
version: 0.4.0
versionsdatum: 2024-08-06
lizenz: MIT
quelle: https://registry.npmjs.org/steamworks.js | https://raw.githubusercontent.com/ceifa/steamworks.js/main/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die Anleitung verlangt im Anzeige-Teil `contextIsolation: false` und `nodeIntegration: true`, gegen den Sicherheitsrat von Electron (eigener Schluss); letzte Version im Register von 2024.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-35
art: fallstrick
was: Das Steam-Overlay braucht ein Spiel, das laufend ganze Bilder zeichnet; ein Spiel in einem Browser unterstützt das laut Valve nicht.
wofuer: Web-Spiele in einer Desktop-Hülle auf Steam; Overlay früh mit Start über Steam prüfen.
quelle: https://partner.steamgames.com/doc/features/overlay
abruf: 2026-12-26
beleg: stark
fallstricke: Bei reiner Software-Darstellung ist das Overlay nicht aktiv.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-36
art: erkenntnis
was: Ein Praxisbericht bringt das Steam-Overlay in Electron erst mit den Startoptionen `--in-process-gpu --disable-direct-composition` zum Laufen.
wofuer: Electron-Spiele auf Steam, wenn das Overlay fehlt oder weiß bleibt.
quelle: https://raw.githubusercontent.com/JamesMoulang/electron-steam-notes/master/README.md
abruf: 2026-12-26
beleg: schwach
fallstricke: Einzelne Notizen ohne Datum; genannt ist Electron 11.4.0 (alter Stand); selbst nachprüfen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-37
art: arbeitsweg
was: Steam-Builds werden mit `steamcmd` und einem Build-Skript (`+run_app_build`) als Depots (Dateipakete) hochgeladen; `Preview` prüft ohne Upload, der Standard-Zweig wird von Hand in der Verwaltung live gesetzt.
wofuer: Desktop-Spiele auf Steam, auch aus CI.
quelle: https://partner.steamgames.com/doc/sdk/uploading
abruf: 2026-12-26
beleg: stark
fallstricke: Für CI muss die Datei `config.vdf` mit dem Anmelde-Token erhalten bleiben; sie ist wie ein Zugangsdatum zu schützen (Schutz-Hinweis: eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-38
art: erkenntnis
was: Wer ein Desktop-Programm außerhalb eines Stores verteilt, soll es signieren; macOS verlangt zusätzlich die Notarisierung (Prüfung durch Apple) mit kostenpflichtigem Entwickler-Konto und einem Mac mit Xcode.
wofuer: Alle Desktop-Spiele mit eigenem Download.
quelle: https://www.electronjs.org/docs/latest/tutorial/code-signing | https://v2.tauri.app/distribute/
abruf: 2026-12-26
beleg: stark
fallstricke: Unter Windows und macOS lassen sich unsignierte Programme nur über Umwege starten.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-39
art: fallstrick
was: Auch ein signiertes neues Windows-Programm kann eine SmartScreen-Warnung zeigen, bis Datei oder Herausgeber genug Ruf gesammelt haben; ein teures EV-Zertifikat umgeht das laut Microsoft nicht mehr.
wofuer: Windows-Spiele mit eigenem Download; Wochen Vorlauf einplanen (⚠ BAUCH).
quelle: https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation | https://www.electronjs.org/docs/latest/tutorial/code-signing
abruf: 2026-12-26
beleg: stark
fallstricke: Die Electron-Doku sagt noch, EV sei seit 2023 nötig und Azure-Signieren beseitige die Warnung; Microsofts Seite widerspricht.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-40
art: erkenntnis
was: Valve rät für Windows-Spiele, die unter Linux über Proton (Übersetzungsschicht) laufen, von eigenen Startern mit .NET oder WPF ab und empfiehlt Video-Codecs wie VP9 oder AV1 statt Media Foundation.
wofuer: Windows-Spiele auf Steam, die auch auf Linux-Geräten laufen sollen.
quelle: https://partner.steamgames.com/doc/steamhardware/proton
abruf: 2026-12-26
beleg: stark
fallstricke: Anti-Cheat-Software im Kern des Betriebssystems wird unter Proton derzeit nicht unterstützt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Mobil

```spielwissen
kennung: SW-T03-41
art: werkzeug
was: Capacitor verpackt eine Web-Anwendung als Android- und iOS-App.
wofuer: Web-Spiele, die in die App-Stores sollen.
version: 9.2.1
versionsdatum: 2026-12-22
lizenz: MIT
quelle: https://registry.npmjs.org/@capacitor/core | https://capacitorjs.com/docs/getting-started/environment-setup | https://capacitorjs.com/docs/guides/games
abruf: 2026-12-26
beleg: stark
fallstricke: Diese Version verlangt Node ab 24, Xcode ab 27 und Android Studio ab 2026.1.4.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-42
art: fallstrick
was: Die Hauptversionen 8 und 9 von Capacitor haben die Mindestwerte angehoben: Version 9 verlangt iOS ab 16 und Android ab API 26 (Version 8: iOS 15, API 24).
wofuer: Capacitor-Spiele; vor einem Versionssprung prüfen, welche Geräte wegfallen.
quelle: https://capacitorjs.com/docs/updating/9-0 | https://capacitorjs.com/docs/updating/8-0
abruf: 2026-12-26
beleg: stark
fallstricke: Mit dem Sprung steigen auch die Anforderungen an Node und Xcode.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-43
art: fallstrick
was: Für iOS-Apps braucht es laut Capacitor und Godot macOS mit Xcode; Capacitor nennt Cloud-Baudienste als Weg ohne eigenen Mac.
wofuer: Jedes Spiel mit iPhone- oder iPad-Ziel; Mac früh einplanen.
quelle: https://capacitorjs.com/docs/getting-started/environment-setup | https://docs.godotengine.org/en/stable/tutorials/export/exporting_for_ios.html
abruf: 2026-12-26
beleg: stark
fallstricke: In Godot ist der iOS-Export von C#-Projekten noch experimentell.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-44
art: fallstrick
was: Apple nimmt seit dem 28.04.2026 nur Uploads an, die mit Xcode 26 oder neuer und dem SDK 26 gebaut sind; seit dem 09.09.2026 muss das Mindest-System iOS 13 oder neuer sein.
wofuer: iOS-Spiele; auch Updates alter Spiele.
quelle: https://developer.apple.com/news/upcoming-requirements/
abruf: 2026-12-26
beleg: stark
fallstricke: Die Werte ändern sich regelmäßig; vor jeder Einreichung neu lesen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-45
art: fallstrick
was: Apple verlangt beim Upload eine Begründung für bestimmte Systemschnittstellen, die die App nutzt, auch für die aus fremden Bausteinen.
wofuer: iOS-Spiele mit Fremd-Bibliotheken oder Plug-ins.
quelle: https://developer.apple.com/news/upcoming-requirements/
abruf: 2026-12-26
beleg: stark
fallstricke: Gilt seit dem 01.05.2024.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-46
art: fallstrick
was: Google Play verlangt seit dem 31.08.2026 für neue Apps und Updates das Ziel-API-Level 36 (Android 16), mit niedrigeren Werten für Wear OS, Android Automotive, TV und XR; bestehende Apps brauchen mindestens 35, um neuen Nutzern neuerer Geräte angeboten zu werden.
wofuer: Android-Spiele; jährlich eine Anpassung einplanen (eigener Schluss).
quelle: https://developer.android.com/google/play/requirements/target-sdk
abruf: 2026-12-26
beleg: stark
fallstricke: Eine Fristverlängerung war nur bis 01.11.2026 vorgesehen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-47
art: fallstrick
was: Bei Google Play müssen Apps mit Ziel Android 15 (API-Level 35) oder höher auf 64-Bit-Geräten 16-KB-Speicherseiten unterstützen; umzubauen ist, wer nativen Code nutzt (C oder C++, auch über fremde SDKs).
wofuer: Android-Spiele mit Engine oder nativen Plug-ins.
quelle: https://developer.android.com/guide/practices/page-sizes
abruf: 2026-12-26
beleg: stark
fallstricke: Ab dem 01.02.2027 lassen sich Updates ohne diese Unterstützung nicht mehr veröffentlichen; prüfen lässt sich das mit dem APK Analyzer in Android Studio.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-48
art: erkenntnis
was: Neue Apps kommen seit August 2021 nur als Android App Bundle (AAB) zu Google Play; der komprimierte Download ist auf 4 GB begrenzt, große Inhalte laufen über Play Asset Delivery.
wofuer: Android-Spiele; Größe und Bau-Format früh festlegen.
quelle: https://developer.android.com/guide/app-bundle | https://docs.godotengine.org/en/stable/tutorials/export/exporting_for_android.html
abruf: 2026-12-26
beleg: stark
fallstricke: Godot braucht für AAB den Gradle-Build (Gradle: Bau-Werkzeug von Android).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-49
art: fallstrick
was: Ein Upload zu Google Play muss mit einem eigenen Schlüssel statt dem Test-Schlüssel signiert sein; Schlüsseldatei und Passwort müssen sicher aufbewahrt werden.
wofuer: Alle Android-Spiele.
quelle: https://docs.godotengine.org/en/stable/tutorials/export/exporting_for_android.html
abruf: 2026-12-26
beleg: stark
fallstricke: Schlüssel nicht in die Versionsverwaltung legen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-50
art: erkenntnis
was: Unter Android nutzt Tauri den WebView des Geräts, dessen Version vom eingestellten Anbieter abhängt und nicht mit der App kommt.
wofuer: WebView-Spiele auf Android; auf mehreren echten Geräten testen (eigener Schluss).
quelle: https://v2.tauri.app/reference/webview-versions/
abruf: 2026-12-26
beleg: stark
fallstricke: Die Quelle beschreibt Tauri; für andere WebView-Hüllen ist die Übertragung ein eigener Schluss.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Konsolen

```spielwissen
kennung: SW-T03-51
art: arbeitsweg
was: Für eine Konsole meldet man sich beim Hersteller an, unterschreibt Geheimhaltungs- und Vertriebsverträge (laut Godot-Doku mit eingetragener Firma), beschafft Entwickler-Geräte, portiert und lässt das Spiel je Verkaufsregion alterseinstufen.
wofuer: Jedes Spiel mit Konsolen-Ziel; Monate Vorlauf einplanen (⚠ BAUCH).
quelle: https://docs.godotengine.org/en/4.5/tutorials/platform/consoles.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Kosten der Entwickler-Geräte sind vertraulich; viele lagern das Portieren aus.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-52
art: erkenntnis
was: Godot unterstützt offiziell von den Konsolen nur Steam Deck; für Switch, PlayStation und Xbox braucht es Export-Schablonen, die man selbst entwickelt, entwickeln lässt oder von Dritt-Firmen bezieht, zum Beispiel W4 Games.
wofuer: Godot-Spiele mit Konsolen-Ziel.
quelle: https://docs.godotengine.org/en/4.5/tutorials/platform/consoles.html | https://godotengine.org/consoles/
abruf: 2026-12-26
beleg: stark
fallstricke: Die Godot-Webseite kündigt eine gespendete Portierungs-Technik mit Einführung irgendwann 2027 an; der Stand kann sich ändern.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-53
art: erkenntnis
was: Unity verlangt für Switch, PlayStation und Xbox die Zulassung durch jeden Hersteller und ein aktives Unity Pro oder einen Schlüssel des Herstellers („Preferred Platform“).
wofuer: Unity-Spiele mit Konsolen-Ziel; Lizenzkosten einplanen.
quelle: https://unity.com/solutions/console
abruf: 2026-12-26
beleg: stark
fallstricke: Bau-Module gibt es erst nach der Zulassung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-54
art: erkenntnis
was: Die Anmeldung als Xbox-Partner und zum Programm ID@Xbox kostet keine Gebühr; verlangt werden unter anderem ein neues Microsoft-Konto und der eingetragene Firmenname.
wofuer: Spiele mit Xbox-Ziel.
quelle: https://learn.microsoft.com/en-us/gaming/game-publishing/onboarding/overview
abruf: 2026-12-26
beleg: stark
fallstricke: Ohne eingereichte Spiel-Angaben und unterschriebene Verträge bleiben Dienste gesperrt, die für die Veröffentlichung nötig sind.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-55
art: erkenntnis
was: Beim Nintendo Developer Portal kann man sich auch als Einzelperson ohne Firma registrieren.
wofuer: Erster Schritt für Spiele mit Switch-Ziel.
quelle: https://developer.nintendo.com/
abruf: 2026-12-26
beleg: stark
fallstricke: Die Registrierung ist noch kein Vertrag und keine Freigabe zum Veröffentlichen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-56
art: luecke
was: Zu den Aufnahme-Bedingungen von PlayStation Partners (Firma, Kosten, Entwickler-Geräte) gesucht mit ⟨ID@Xbox register game developer program; Nintendo developer portal registration; PlayStation Partners register⟩, nichts gefunden; die Startseite lädt nur zur Anmeldung ein.
wofuer: Spiele mit PlayStation-Ziel: Bedingungen direkt beim Hersteller erfragen.
quelle: https://partners.playstation.net/
abruf: 2026-12-26
beleg: schwach
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T03-57
art: fallstrick
was: Für „Verified“ auf Steam Deck muss ein Spiel unter anderem ohne Umstellen voll mit dem Controller bedienbar sein, passende Tasten-Symbole zeigen, eine unterstützte Auflösung haben und Schrift von mindestens 9 Pixeln bei 1280x800.
wofuer: Spiele auf Steam, die auf Handheld-Geräten gut dastehen sollen.
quelle: https://partner.steamgames.com/doc/steamdeck/compat
abruf: 2026-12-26
beleg: stark
fallstricke: Die Einstufung sperrt nicht den Verkauf, ändert aber die Darstellung; Starter-Programme müssen dieselben Regeln erfüllen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

**Siehe auch:**

- Engine-Versuche mit Werkzeugkette: SW-T01-02.
