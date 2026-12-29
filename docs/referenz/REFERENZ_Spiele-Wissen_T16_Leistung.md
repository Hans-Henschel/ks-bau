> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T16: Leistung und Messung

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Profiler, feste Messaufbauten, Telemetrie.

**Suchbegriffe (2026-12-26):** `Chrome DevTools performance panel record runtime performance game frames documentation` | `WebGPU timestamp-query quantization Chrome developer documentation` | `PresentMon CapFrameX 1% low frame time percentile metric definition` | `Steam Deck performance profiling Steamworks documentation game developers` | `game telemetry consent GDPR analytics SDK children privacy guidance` | `benchmarking reproducibility thermal throttling laptop game performance testing multiple runs variance warm-up` | `Unity automated performance testing CI dedicated hardware baseline comparison games blog regression` | `Chrome headless GPU disabled performance benchmarking frame rate limit flags --disable-frame-rate-limit requestAnimationFrame` | `EDPB guidelines Article 5(3) ePrivacy telemetry consent video games analytics 2026` | `"object pooling" garbage collection JavaScript game stutter allocations per frame MDN OR web.dev` | `shader compilation stutter PSO precaching Unreal documentation first run hitches benchmark`

Wie Leistung gemessen wird, ohne dass die Messung sich selbst verfälscht.

## Profiler

```spielwissen
kennung: SW-T16-02
art: erkenntnis
was: Das Performance-Fenster der Chrome-Entwicklerwerkzeuge nimmt auf, was eine laufende Seite tut, und zeigt je Frame (ein fertiges Bild), wie lange es dauerte und ob es rechtzeitig, nur teilweise oder gar nicht dargestellt wurde.
wofuer: Web-Spiele: erster Profiler (Messwerkzeug, das zeigt, wohin die Zeit geht) ohne Installation.
quelle: https://developer.chrome.com/docs/devtools/performance/reference
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-03
art: fallstrick
was: Die CPU-Drosselung der Chrome-Entwicklerwerkzeuge bremst relativ zum eigenen Rechner und kann die Prozessoren von Mobilgeräten laut Doku nicht wirklich nachbilden.
wofuer: Web-Spiele, die auf Handys laufen sollen.
quelle: https://developer.chrome.com/docs/devtools/performance/reference
abruf: 2026-12-26
beleg: stark
fallstricke: Ergebnisse mit Drosselung sind von Rechner zu Rechner verschieden; die Doku bietet eine Kalibrierung eigener Stufen an.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-04
art: arbeitsweg
was: Eigene Messmarken mit `performance.mark` und `performance.measure` (User-Timing-Schnittstelle) benennen Abschnitte im Spiel-Code, die Browser-Werkzeuge wie das Performance-Fenster anzeigen können.
wofuer: Web-Spiele: Regel-Schritt, Zeichnen oder Laden getrennt sichtbar machen.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/Performance_API/User_timing
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-05
art: erkenntnis
was: Die Long-Animation-Frames-Schnittstelle meldet Bildaktualisierungen, die sich um mehr als 50 ms verzögern, samt Zeit, in der der Haupt-Ablauf Eingaben nicht bedienen konnte.
wofuer: Web-Spiele: Ruckler im echten Betrieb erfassen.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/Performance_API/Long_animation_frame_timing
abruf: 2026-12-26
beleg: stark
fallstricke: Die Schwelle von 50 ms liegt weit über der Dauer eines Frames bei 60 Bildern je Sekunde; kürzere Ruckler meldet die Schnittstelle nicht (eigener Schluss). Browser-Unterstützung nicht erhoben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-06
art: werkzeug
was: Spector.js zeichnet einen Frame einer WebGL-Anwendung auf und zeigt die Befehlsliste mit Zuständen, als Browser-Erweiterung oder in die Seite eingebaut.
wofuer: WebGL-Spiele: unnötige Zeichen-Befehle finden.
version: 0.9.33
versionsdatum: 2026-09-14
lizenz: MIT
quelle: https://registry.npmjs.org/spectorjs | https://raw.githubusercontent.com/BabylonJS/Spector.js/master/readme.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die Quelle beschreibt ein Werkzeug zum Untersuchen und Fehlersuchen, keine Zeitmessung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-07
art: fallstrick
was: Die WebGL-1-Erweiterung `EXT_disjoint_timer_query` (für WebGL 2: `EXT_disjoint_timer_query_webgl2`) misst die Dauer von GPU-Befehlen (GPU: Grafikprozessor), läuft laut MDN aber in manchen weit verbreiteten Browsern nicht.
wofuer: WebGL-Spiele, die GPU-Zeit selbst messen wollen.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/EXT_disjoint_timer_query
abruf: 2026-12-26
beleg: stark
fallstricke: Vor dem Einsatz abfragen, ob die Erweiterung da ist; das Feld `GPU_DISJOINT_EXT` meldet eine Störung während der Messung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-08
art: fallstrick
was: Chrome rundet WebGPU-Zeitstempel (Abfrage der GPU-Zeit) wegen möglicher Zeit-Angriffe auf 100 Mikrosekunden; der Schalter „WebGPU Developer Features“ hebt das auf und ist nur für Entwicklung und Test gedacht.
wofuer: WebGPU-Spiele, die kurze GPU-Abschnitte messen.
quelle: https://developer.chrome.com/docs/web-platform/webgpu/developer-features | https://developer.chrome.com/blog/new-in-webgpu-120
abruf: 2026-12-26
beleg: stark
fallstricke: Werte aus dem Entwickler-Modus entstehen nicht unter Spieler-Bedingungen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-09
art: werkzeug
was: RenderDoc ist ein Grafik-Debugger, der einen Frame aufzeichnet, für Vulkan, D3D11, D3D12, OpenGL und OpenGL ES unter Windows, Linux, Android und Nintendo Switch.
wofuer: Native Spiele: nachsehen, was die GPU in einem Bild tut.
version: 1.47
versionsdatum: 2026-10-31
lizenz: MIT
quelle: https://raw.githubusercontent.com/baldurk/renderdoc/v1.x/README.md | https://github.com/baldurk/renderdoc/releases/tag/v1.47 | https://api.github.com/repos/baldurk/renderdoc/license
abruf: 2026-12-26
beleg: stark
fallstricke: Laut README nur zum Untersuchen eigener Programme gedacht.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-10
art: werkzeug
was: PIX ist Microsofts Werkzeug zur Leistungs-Untersuchung und Fehlersuche für DirectX-12-Spiele unter Windows; für Xbox liegt eine eigene Fassung im Entwicklungspaket.
wofuer: Windows- und Xbox-Spiele mit DirectX 12.
version: 2612.15
versionsdatum: 2026-12-16
lizenz: nicht erhoben
quelle: https://devblogs.microsoft.com/pix/download/ | https://devblogs.microsoft.com/pix/introduction/ | https://devblogs.microsoft.com/pix/feed/
abruf: 2026-12-26
beleg: stark
fallstricke: Die Downloads auf der Seite sind nur für Windows-Geräte.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-11
art: werkzeug
was: NVIDIA Nsight Graphics ist ein Werkzeug zur Fehlersuche und Leistungs-Untersuchung von Grafik-Anwendungen, mit Downloads für Windows und Linux.
wofuer: Native Spiele auf NVIDIA-Grafikkarten.
version: nicht erhoben
versionsdatum: nicht erhoben
lizenz: nicht erhoben
quelle: https://developer.nvidia.com/nsight-graphics
abruf: 2026-12-26
beleg: stark
fallstricke: Herstellerbezogen; Werte anderer Grafikkarten deckt es nicht ab (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-12
art: werkzeug
was: Der AMD Radeon GPU Profiler zeigt, wie DirectX-12-, Vulkan-, OpenCL- und HIP-Anwendungen die GPU auf Hardware-Ebene nutzen.
wofuer: Native Spiele auf AMD-Grafikkarten.
version: 2.7.1
versionsdatum: 2026-10-06
lizenz: nicht erhoben
quelle: https://gpuopen.com/rgp/ | https://github.com/GPUOpen-Tools/radeon_gpu_profiler/releases/tag/v2.7.1
abruf: 2026-12-26
beleg: stark
fallstricke: Gilt laut Seite für AMD-Radeon-Grafik.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-13
art: erkenntnis
was: Für Metal-Spiele bietet Apple in Xcode den Metal Debugger, der Frames aufzeichnet, Leistungswerte sammelt und überlappende GPU-Durchläufe zeigt.
wofuer: Spiele für macOS und iOS mit Metal.
quelle: https://developer.apple.com/documentation/xcode/optimizing-gpu-performance | https://developer.apple.com/tutorials/data/documentation/xcode/optimizing-gpu-performance.json
abruf: 2026-12-26
beleg: stark
fallstricke: Der Leistungszustand der GPU (Wärme, Einstellungen) beeinflusst laut Apple die Werte.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-14
art: werkzeug
was: Tracy ist ein Profiler für Spiele und andere Programme, der CPU, GPU (auch WebGPU), Speicher-Anforderungen und Sperren erfasst und Messdaten auch aus der Ferne überträgt.
wofuer: Native Spiele, vor allem C und C++; Anbindungen für weitere Sprachen.
version: 0.15.1
versionsdatum: 2026-12-18
lizenz: BSD-3-Clause
quelle: https://raw.githubusercontent.com/wolfpld/tracy/master/README.md | https://github.com/wolfpld/tracy/releases/tag/v0.15.1 | https://api.github.com/repos/wolfpld/tracy/license
abruf: 2026-12-26
beleg: stark
fallstricke: Die direkte CPU-Anbindung gibt es laut README für C, C++, Lua, Python und Fortran; die übrigen Anbindungen stammen von Dritten.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-15
art: werkzeug
was: Superluminal ist ein kommerzieller CPU-Profiler für C++, Rust und .NET unter Windows, Linux und auf Spielekonsolen, der laut Anbieter ohne Code-Änderung läuft.
wofuer: Native Spiele, deren Engpass auf der CPU liegt.
version: nicht erhoben
versionsdatum: nicht erhoben
lizenz: kommerziell, kostenpflichtig
quelle: https://superluminal.eu/ | https://superluminal.eu/pricing/
abruf: 2026-12-26
beleg: schwach
fallstricke: Anbieter-Angaben; laut Preisseite 59 Euro einmalig privat (nicht kommerziell) und 289 Euro je Platz und Jahr für Firmen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-16
art: werkzeug
was: Optick ist ein C++-Profiler für Spiele mit eingebauten Messpunkten, Stichproben und GPU-Zählern, je nach Plattform in unterschiedlichem Umfang.
wofuer: C++-Spiele, vor allem unter Windows.
version: 1.4.0.0
versionsdatum: 2022-05-15
lizenz: MIT
quelle: https://raw.githubusercontent.com/bombomby/optick/master/README.md | https://github.com/bombomby/optick/releases/tag/1.4.0.0 | https://api.github.com/repos/bombomby/optick/license | https://api.github.com/repos/bombomby/optick | https://api.github.com/repos/bombomby/optick/commits
abruf: 2026-12-26
beleg: stark
fallstricke: Das letzte Release ist von 2022, auch der letzte Commit im Hauptzweig; GitHub nennt als letzten Push 2024; Pflege-Stand vor dem Einsatz prüfen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-17
art: werkzeug
was: Perfetto ist eine offene Werkzeug-Sammlung zum Aufzeichnen und Auswerten von Ablauf-Spuren (Traces), mit System-Messung unter Android und Linux und Auswertung im Browser.
wofuer: Android- und native Spiele, deren Problem im Zusammenspiel mit dem System liegt.
version: 60.0
versionsdatum: 2026-12-18
lizenz: Apache-2.0
quelle: https://perfetto.dev/docs/ | https://github.com/google/perfetto/releases/tag/v60.0 | https://api.github.com/repos/google/perfetto/license
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-18
art: werkzeug
was: Der Unity Profiler sammelt Leistungsdaten eines Spiels im Editor oder auf einem verbundenen Zielgerät.
wofuer: Unity-Spiele.
version: 6000.7 (Doku-Stand)
versionsdatum: nicht erhoben
lizenz: nicht erhoben
quelle: https://docs.unity3d.com/Manual/Profiler.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Versionsangabe ist der Stand der gelesenen Doku.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-19
art: fallstrick
was: Unitys „Deep Profiling“ (misst jeden Skript-Aufruf) bremst das Spiel deutlich, braucht viel Speicher und kann bei großen Anwendungen den Speicher erschöpfen.
wofuer: Unity-Spiele: Zeitwerte aus diesem Modus nicht als echte Laufzeit lesen.
quelle: https://docs.unity.com/en-us/engine/6000.7/manual/analysis/profiler/deep-profiling.md
abruf: 2026-12-26
beleg: stark
fallstricke: Ohne diesen Modus erfasst der Profiler vom eigenen Code die erste Aufruf-Ebene (etwa `Update`), Aufrufe in Unity-Schnittstellen mit Messpunkt und selbst gesetzte Profiler-Marker.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-20
art: werkzeug
was: Das Unity-Paket „Profile Analyzer“ fasst Daten vieler Frames zusammen und vergleicht zwei Aufnahmen nebeneinander.
wofuer: Unity-Spiele: Vorher-Nachher-Vergleich einer Optimierung.
version: 1.5.0
versionsdatum: 2026-11-20
lizenz: nicht angegeben
quelle: https://packages.unity.com/com.unity.performance.profile-analyzer | https://docs.unity3d.com/Packages/com.unity.performance.profile-analyzer@1.2/manual/index.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die `.pdata`-Datei enthält die Rohdaten nicht; Profiler-Datei mit aufheben. Gelesen ist die Doku 1.2.4, das Register nennt 1.5.0.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-21
art: werkzeug
was: Unreal Insights nimmt Ablauf-Spuren eines Unreal-Projekts mit hoher Datenrate auf und wertet sie in einer eigenen Oberfläche aus.
wofuer: Unreal-Spiele.
version: 5.9 (Doku-Stand)
versionsdatum: nicht erhoben
lizenz: nicht erhoben
quelle: https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-insights-in-unreal-engine
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-22
art: erkenntnis
was: Unreal zeigt mit `stat`-Konsolenbefehlen laufende Werte einzelner Bereiche an, etwa KI, Animation, Laden und Ton.
wofuer: Unreal-Spiele: schneller erster Blick vor einer Aufnahme.
quelle: https://dev.epicgames.com/documentation/en-us/unreal-engine/stat-commands-in-unreal-engine
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-23
art: werkzeug
was: Godot hat einen eingebauten Profiler für Frame-, Physik- und Skript-Zeiten; er ist standardmäßig aus, weil das Messen selbst Leistung kostet.
wofuer: Godot-Spiele.
version: 4.8-stable
versionsdatum: 2026-12-10
lizenz: MIT
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/stable/tutorials/scripting/debug/the_profiler.rst | https://github.com/godotengine/godot/releases/tag/4.8-stable | https://api.github.com/repos/godotengine/godot/license
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Doku misst er keine C#-Skripte.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-24
art: arbeitsweg
was: Godot-Spiele können eigene Messwerte (etwa Gegnerzahl) als eigene Monitore anlegen; sie erscheinen mit den eingebauten Werten unter Debugger > Monitors und lassen sich auch im exportierten Spiel abfragen.
wofuer: Godot-Spiele: Leistung neben Spielzustand sehen.
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/stable/tutorials/scripting/debug/custom_performance_monitors.rst | https://raw.githubusercontent.com/godotengine/godot-docs/stable/classes/class_performance.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Manche eingebauten Monitore liefern im Release-Export immer 0 und manche hinken bis zu 1 Sekunde nach.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-25
art: erkenntnis
was: Ruckeln kann von der Speicher-Bereinigung (Garbage Collection) kommen; V8, die JavaScript-Maschine von Chrome, erledigt sie heute großteils parallel und nebenläufig, pausiert dafür aber weiterhin auch den Haupt-Ablauf.
wofuer: Spiele in JavaScript: Ursache von unregelmäßigen Rucklern.
quelle: https://v8.dev/blog/trash-talk
abruf: 2026-12-26
beleg: stark
fallstricke: Die Quelle beschreibt V8, nicht andere Browser-Maschinen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-26
art: arbeitsweg
was: Objekt-Vorrat (object pooling): Objekte wiederverwenden statt ständig neu anzulegen und wegzuwerfen, um die Arbeit der Speicher-Bereinigung zu senken; Unity bringt dafür `ObjectPool<T>` mit.
wofuer: Spiele mit vielen kurzlebigen Objekten wie Geschossen oder Partikeln.
quelle: https://web.dev/articles/speed-static-mem-pools | https://docs.unity3d.com/ScriptReference/Pool.ObjectPool_1.html | https://docs.unity3d.com/Manual/performance-garbage-collection-best-practices.html
abruf: 2026-12-26
beleg: stark
fallstricke: Erst messen, ob Speicher-Bereinigung das Problem ist (eigener Schluss); Unitys Vorrat ist nicht für Hintergrund-Threads geeignet.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Feste Messaufbauten

```spielwissen
kennung: SW-T16-01
art: arbeitsweg
was: Ganze Runden in einem eigenen Messmodus messen (Zeit je Regel-Schritt, Uhr von außen), mit Start-Parametern für Startwert und Gegnerzahl und Berichten als Dateien.
wofuer: Spiele mit getrennter Regel-Logik.
quelle: eigene Erfahrung, nicht öffentlich
abruf: 2026-12-04
beleg: schwach
fallstricke: Grenzwerte sind Entscheidung des jeweiligen Spiels.
erprobt_in: ein eigenes Spiel (nicht öffentlich)
geprueft: 2026-12-04
```

```spielwissen
kennung: SW-T16-27
art: fallstrick
was: `performance.now()` ist im Browser vergröbert: 100 Mikrosekunden ohne, 5 Mikrosekunden mit „Cross-Origin-Isolation“ (abgeschottete Seite, die bestimmte Antwort-Kopfzeilen verlangt).
wofuer: Web-Spiele, die sehr kurze Abschnitte messen.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/Performance/now | https://developer.mozilla.org/en-US/docs/Web/API/Window/crossOriginIsolated
abruf: 2026-12-26
beleg: stark
fallstricke: Kurze Abschnitte viele Male messen und zusammenfassen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-28
art: fallstrick
was: `requestAnimationFrame` (Takt für das Zeichnen) folgt in der Regel der Bildwiederholrate des Bildschirms und wird in den meisten Browsern in Hintergrund-Tabs und versteckten Rahmen angehalten; alle Rückrufe eines Frames bekommen denselben Zeitstempel.
wofuer: Web-Spiele: Messläufe im sichtbaren Fenster halten und Zeit je Abschnitt mit `performance.now()` messen.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/Window/requestAnimationFrame
abruf: 2026-12-26
beleg: stark
fallstricke: Ein Abstand zwischen Zeitstempeln hängt von der Bildwiederholrate ab und sagt allein nicht, wie viel Rechenzeit übrig war (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-29
art: arbeitsweg
was: Chrome lässt sich für Messläufe mit Start-Schaltern ruhiger stellen, etwa `--disable-background-timer-throttling`, `--disable-backgrounding-occluded-windows` (verdeckte Fenster zählen nicht als Hintergrund) und `--enable-benchmarking`.
wofuer: Web-Spiele mit automatischen Messläufen.
quelle: https://raw.githubusercontent.com/GoogleChrome/chrome-launcher/main/docs/chrome-flags-for-tools.md
abruf: 2026-12-26
beleg: stark
fallstricke: Schalter-Liste eines Google-Projekts; Wirkung mit der eingesetzten Chrome-Version prüfen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-30
art: arbeitsweg
was: Chrome-Messungen im Inkognito-Fenster aufnehmen, damit Erweiterungen die Werte nicht verfälschen.
wofuer: Web-Spiele.
quelle: https://developer.chrome.com/docs/devtools/performance
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-31
art: arbeitsweg
was: Auf der Zielhardware messen: Laut Epic ersetzt nichts das Messen auf den Zielgeräten; Godot rät, die Zeiten auf mehr als einem Gerät zu messen, besonders bei Mobilgeräten.
wofuer: Jedes Spiel mit mehr als einem Zielgerät.
quelle: https://dev.epicgames.com/documentation/en-us/unreal-engine/introduction-to-performance-profiling-and-configuration-in-unreal-engine | https://raw.githubusercontent.com/godotengine/godot-docs/stable/tutorials/performance/general_optimization.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Godot räumt ein, dass man nicht jedes Gerät (etwa ein Handy) profilen kann.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-32
art: fallstrick
was: Profiliert man im Unity-Editor, fällt neben dem Spiel (`PlayerLoop`) auch Editor-Arbeit (`EditorLoop`) an, und manche Messpunkte wie Sicherheits-Prüfungen erscheinen nur beim Profilen im Editor.
wofuer: Unity-Spiele: Endwerte im gebauten Spiel messen (eigener Schluss).
quelle: https://docs.unity.com/en-us/engine/6000.7/manual/analysis/profiler/play-edit-samples.md
abruf: 2026-12-26
beleg: stark
fallstricke: Im Play-Modus sammelt der Profiler nur `PlayerLoop`; den Editor-Anteil führt das Diagramm unter „Others“.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-33
art: werkzeug
was: Das Unity-Paket „Performance Testing“ erweitert das Unity Test Framework um Messungen im Editor und im gebauten Spiel und erfasst Einstellungen mit, damit Läufe vergleichbar bleiben.
wofuer: Unity-Spiele mit festen Leistungs-Tests.
version: 3.7.0
versionsdatum: 2026-10-30
lizenz: nicht angegeben
quelle: https://packages.unity.com/com.unity.test-framework.performance | https://docs.unity3d.com/Packages/com.unity.test-framework.performance@3.1/manual/index.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Doku rät: nur eine Qualitätsstufe, VSync (Warten auf den Bildschirm) aus, HW-Reporting aus; bei Testläufen wird immer ein Entwicklungs-Build erzeugt. Gelesen ist die Doku 3.1.0, das Register nennt 3.7.0.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-34
art: arbeitsweg
was: Unity-Blog: Für feste Szenen den Median (mittlerer Wert) vieler Proben mit einer Schwelle gegen die Vergleichsbasis nehmen; bei bewegten Szenen nahm das Beispiel den Kleinstwert, weil Median oder Mittel dort laut Autor unzuverlässig wären.
wofuer: Spiele mit automatischem Vergleich gegen einen früheren Stand.
quelle: https://unity.com/blog/engine-platform/performance-benchmarking-in-unity-how-to-get-started
abruf: 2026-12-26
beleg: schwach
fallstricke: Die 15-Prozent-Schwelle im Beispiel ist eine Wahl des Autors.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-35
art: arbeitsweg
was: Godot hat Start-Schalter für Messläufe: `--disable-vsync`, `--max-fps`, `--print-fps`, `--gpu-profile` und `--fixed-fps`, das die Kopplung an die Echtzeit abschaltet.
wofuer: Godot-Spiele: wiederholbare Läufe von der Kommandozeile.
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/stable/tutorials/editor/command_line_tutorial.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Mit `--fixed-fps` läuft das Spiel nicht in Echtzeit; die Bildrate ist dann kein Leistungsmaß (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-36
art: fallstrick
was: Beim ersten Start gebaute Grafik-Zustände (PSO, Pipeline State Object) können Ruckler verursachen, die der Zwischenspeicher des Treibers bei späteren Läufen verdecken kann; Unreal empfiehlt für Glätte-Tests durchgehend `-clearPSODriverCache`.
wofuer: Unreal-Spiele; das Prinzip „erster Start getrennt messen“ gilt auch sonst (eigener Schluss).
quelle: https://dev.epicgames.com/documentation/en-us/unreal-engine/pso-precaching-for-unreal-engine
abruf: 2026-12-26
beleg: stark
fallstricke: Die Doku rät auch, auf großen Rechnern die Kernzahl mit `-corelimit` auf ein übliches Maß zu begrenzen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-37
art: erkenntnis
was: Laufzeit-Umgebungen mit Übersetzung zur Laufzeit (JIT) erreichen nach dem Aufwärmen nicht verlässlich einen gleichmäßigen Zustand, selbst bei kleinen, festen Messprogrammen in kontrollierter Umgebung.
wofuer: Spiele in JavaScript, C# oder Java: Aufwärm-Läufe verwerfen reicht nicht sicher; Verlauf ansehen (eigener Schluss).
quelle: https://arxiv.org/abs/1602.00602
abruf: 2026-12-26
beleg: stark
fallstricke: Studie an Mikro-Messprogrammen auf virtuellen Maschinen, nicht an Spielen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-38
art: arbeitsweg
was: Gegen Schwankung beim Messen: den Linux-Takt-Regler auf „performance“ stellen, Turbo abschalten, das Programm an einen Kern binden und andere Programme schließen; mehrfach wiederholen (eigener Schluss).
wofuer: Messläufe für rechenlastige Spiel-Logik auf Linux-Rechnern.
quelle: https://raw.githubusercontent.com/google/benchmark/main/docs/reducing_variance.md
abruf: 2026-12-26
beleg: stark
fallstricke: Auf Mobilgeräten greift das meiste laut Doku nicht; Kern-Bindung passt nicht zu Spielen mit vielen Threads (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-39
art: fallstrick
was: Android-Messungen können durch die Hintergrund-Übersetzung installierter Apps verfälscht werden; sie drückt jede Wiederholung ähnlich, sodass die Streuung zwischen den Wiederholungen es nicht zeigt.
wofuer: Android-Spiele.
quelle: https://raw.githubusercontent.com/google/benchmark/main/docs/reducing_variance.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die dort genannten 32 Prozent stammen von einem einzelnen Gerät und einem Speicher-Messprogramm.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-40
art: fallstrick
was: Geräte mit starker Wärme-Drosselung liefern bei aufeinanderfolgenden Läufen schlechtere Werte; UL rät zu 15 Minuten Pause, abgezogenem Ladekabel und kühler Umgebung.
wofuer: Messungen auf Handys, Handhelds und Laptops.
quelle: https://support.benchmarks.ul.com/support/solutions/articles/44001791209-my-benchmark-score-seems-to-vary-wildly-between-runs
abruf: 2026-12-26
beleg: schwach
fallstricke: Rat eines Benchmark-Anbieters zu seinen eigenen Tests.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-41
art: erkenntnis
was: Android bietet eine Thermal-Schnittstelle, mit der ein Spiel den Wärmezustand abfragen kann; die mögliche Leistung hängt laut Google von Wärmezustand und Kühlung des Geräts ab.
wofuer: Android-Spiele: Wärmezustand beim Messlauf mitschreiben (eigener Schluss).
quelle: https://developer.android.com/games/optimize/adpf/thermal
abruf: 2026-12-26
beleg: stark
fallstricke: Die Schnittstelle gibt es ab Android 11.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-42
art: werkzeug
was: PresentMon zeichnet unter Windows CPU-, GPU- und Anzeige-Zeiten je Frame von DirectX-, OpenGL- und Vulkan-Programmen auf, auch als CSV-Datei.
wofuer: Windows-Spiele jeder Engine: Messung von außen.
version: 2.6.1
versionsdatum: 2026-12-04
lizenz: MIT
quelle: https://raw.githubusercontent.com/GameTechDev/PresentMon/main/README.md | https://github.com/GameTechDev/PresentMon/releases/tag/v2.6.1 | https://api.github.com/repos/GameTechDev/PresentMon/license
abruf: 2026-12-26
beleg: stark
fallstricke: Spalten unterscheiden sich in der Bedeutung; beim Vergleich dieselbe Spalte nehmen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-43
art: werkzeug
was: CapFrameX baut auf PresentMon auf, nimmt Frame-Zeiten auf und wertet und vergleicht sie, mit Einblendung im Spiel.
wofuer: Windows-Spiele: Läufe nebeneinander vergleichen.
version: 1.9.3
versionsdatum: 2026-12-15
lizenz: MIT
quelle: https://raw.githubusercontent.com/CXWorld/CapFrameX/master/README.md | https://github.com/CXWorld/CapFrameX/releases/tag/v1.9.3 | https://api.github.com/repos/CXWorld/CapFrameX/license
abruf: 2026-12-26
beleg: stark
fallstricke: Die eingeschleuste Einblendung wird bei erkannter Anti-Cheat-Software durch eine andere ersetzt; Anti-Cheat kann laut README auch die Aufnahme blockieren.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-44
art: werkzeug
was: MangoHud blendet unter Linux bei Vulkan- und OpenGL-Spielen Bildrate, Temperaturen und CPU/GPU-Last ein und schreibt Messprotokolle mit Perzentilen.
wofuer: Linux-Spiele, auch zum Prüfen auf Linux-Handhelds.
version: 0.8.4
versionsdatum: 2026-05-27
lizenz: MIT
quelle: https://raw.githubusercontent.com/flightlessmango/MangoHud/master/README.md | https://github.com/flightlessmango/MangoHud/releases/tag/v0.8.4 | https://api.github.com/repos/flightlessmango/MangoHud/license
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-45
art: fallstrick
was: „1 % low“ hat keine einheitliche Berechnung (Mittel der langsamsten Frames, zeitgewichtete Grenze oder Perzentil, also der Wert, unter dem ein fester Anteil liegt); Werte sind nur mit genannter Methode und Werkzeug vergleichbar.
wofuer: Jedes Spiel, das Bildraten-Ziele oder Vergleiche festhält.
quelle: https://www.capframex.com/blog/post/Explanation%20of%20different%20performance%20metrics
abruf: 2026-12-26
beleg: schwach
fallstricke: Stützt sich ein 0,1-%-Wert auf wenige (2–3) Frames, können zufällige Ausreißer ihn von Lauf zu Lauf ändern; Quelle ist der Blog eines Werkzeug-Anbieters.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-46
art: erkenntnis
was: Als Mindestmaß verlangt Valve für die Steam-Deck-Prüfung eine Standard-Einstellung mit spielbarer Bildrate, dort 30 Bilder je Sekunde bei 800p.
wofuer: Spiele, die auf Steam mit Deck-Einstufung erscheinen sollen.
quelle: https://partner.steamgames.com/doc/steamdeck/compat
abruf: 2026-12-26
beleg: stark
fallstricke: Auf der Steam Machine nennt die Seite 30 Bilder je Sekunde bei 1080p.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-47
art: luecke
was: Ein spielspezifisches Protokoll mit festen Aufwärm- und Wiederholungszahlen für vergleichbare Messläufe wurde nicht gefunden; gesucht mit ⟨benchmarking reproducibility thermal throttling laptop game performance testing multiple runs variance warm-up⟩, nichts gefunden.
wofuer: Offene Stelle für eine eigene Festlegung je Spiel.
quelle: https://support.benchmarks.ul.com/support/solutions/articles/44001791209-my-benchmark-score-seems-to-vary-wildly-between-runs | https://arxiv.org/abs/1602.00602
abruf: 2026-12-26
beleg: schwach
fallstricke: Die genannten Quellen sind die nächstliegenden Funde, keine Spiele-Protokolle.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Telemetrie

```spielwissen
kennung: SW-T16-48
art: werkzeug
was: Sentry erfasst Fehler in Web-Anwendungen; das JavaScript-Paket bietet dazu Ablauf-Messung (Tracing) und Sitzungs-Aufzeichnung.
wofuer: Web-Spiele: Fehler von Spieler-Rechnern sehen.
version: 11.29.0
versionsdatum: 2026-12-21
lizenz: MIT
quelle: https://registry.npmjs.org/@sentry/browser | https://docs.sentry.io/platforms/javascript/
abruf: 2026-12-26
beleg: stark
fallstricke: Die Lizenz gilt für das Paket, nicht für den Dienst; Sitzungs-Aufzeichnung berührt den Datenschutz (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-49
art: werkzeug
was: Sentry für Godot meldet Abstürze und Skript- und Shader-Fehler für Windows, Linux, macOS, Android, iOS und Web.
wofuer: Godot-Spiele ab Godot 4.5.
version: 2.6.1
versionsdatum: 2026-12-17
lizenz: MIT
quelle: https://raw.githubusercontent.com/getsentry/sentry-godot/main/README.md | https://docs.sentry.io/platforms/godot/ | https://github.com/getsentry/sentry-godot/releases/tag/2.6.1 | https://api.github.com/repos/getsentry/sentry-godot/license
abruf: 2026-12-26
beleg: stark
fallstricke: Konsolen über W4-Forks sind laut README erst angekündigt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-50
art: werkzeug
was: Sentry für Unity erfasst C#-Fehler und auf unterstützten Plattformen native Abstürze, auch auf PlayStation, Xbox und Nintendo Switch.
wofuer: Unity-Spiele.
version: 4.14.0
versionsdatum: 2026-12-17
lizenz: MIT
quelle: https://docs.sentry.io/platforms/unity/ | https://github.com/getsentry/sentry-unity/releases/tag/4.14.0 | https://api.github.com/repos/getsentry/sentry-unity/license
abruf: 2026-12-26
beleg: stark
fallstricke: Für lesbare Absturz-Berichte müssen Debug-Symbol-Dateien (Zuordnung zum Quelltext) hochgeladen werden; unter Windows gehört `crashpad_handler.exe` mit ins Spiel.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-51
art: werkzeug
was: Sentry für Unreal erfasst Abstürze und verfolgt Sitzungen („Release Health“).
wofuer: Unreal-Spiele.
version: 1.29.0
versionsdatum: 2026-12-14
lizenz: MIT
quelle: https://docs.sentry.io/platforms/unreal/ | https://github.com/getsentry/sentry-unreal/releases/tag/1.29.0 | https://api.github.com/repos/getsentry/sentry-unreal/license
abruf: 2026-12-26
beleg: stark
fallstricke: Minidumps (Speicher-Abbilder beim Absturz) können sensible Daten enthalten; Symbol-Upload ist standardmäßig aus.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-52
art: fallstrick
was: Das Sentry-SDK für Godot sendet laut Doku standardmäßig keine Nutzer-Angaben; mit `send_default_pii` (persönliche Angaben mitsenden) leitet der Dienst die IP-Adresse des Spielers ab.
wofuer: Jedes Spiel mit Absturz-Meldung: Schalter bewusst setzen und gesendete Daten prüfen.
quelle: https://docs.sentry.io/platforms/godot/data-management/data-collected/
abruf: 2026-12-26
beleg: stark
fallstricke: Geräte-Angaben und die Godot-Logdatei werden laut Doku standardmäßig mitgesendet; die Logdatei kann sensible Inhalte enthalten und lässt sich mit `attach_log` abschalten.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-53
art: fallstrick
was: Die Steam-eigene Absturz-Meldung (Steam Error Reporting) nähert sich laut Valve dem Lebensende, wird nur eingeschränkt unterstützt und gilt nur für 32-Bit-Windows-Programme.
wofuer: Steam-Spiele: nicht darauf bauen.
quelle: https://partner.steamgames.com/doc/features/error_reporting
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-54
art: erkenntnis
was: Valve zeigt Entwicklern von „Steam Deck Verified“-Titeln Durchschnitt und Verteilung der Bildraten von Deck-Spielern, die der anonymen Übermittlung zugestimmt haben.
wofuer: Steam-Spiele mit Deck-Einstufung: Leistungsdaten ohne eigene Telemetrie.
quelle: https://gamingonlinux.com/2026/10/valve-give-game-developers-more-steam-deck-framerate-data
abruf: 2026-12-26
beleg: schwach
fallstricke: Ein Presse-Bericht; laut ihm derzeit nur für Verified-Titel.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-55
art: werkzeug
was: GameAnalytics ist ein Telemetrie-Dienst (Telemetrie: Daten aus laufenden Spielen) für Spiele mit SDKs, unter anderem für JavaScript.
wofuer: Spiele, die Spielverhalten und technische Fehler auswerten wollen.
version: 5.1.0
versionsdatum: 2026-11-26
lizenz: MIT
quelle: https://registry.npmjs.org/gameanalytics | https://docs.gameanalytics.com/
abruf: 2026-12-26
beleg: stark
fallstricke: Die Lizenz gilt für das JavaScript-SDK, nicht für den Dienst.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-56
art: arbeitsweg
was: GameAnalytics rät: Wo Einwilligung nötig ist, das SDK erst nach Zustimmung starten; es liest keine Signale von Einwilligungs-Fenstern, und schon beim Start kontaktiert es die Server, auch wenn das Senden von Ereignissen aus ist.
wofuer: Spiele mit Fremd-SDK für Telemetrie: Start-Zeitpunkt selbst steuern (eigener Schluss).
quelle: https://gameanalytics.com/developer-policy/
abruf: 2026-12-26
beleg: schwach
fallstricke: Angaben eines Anbieters zu seinem eigenen SDK; keine Rechtsberatung. Für an Kinder gerichtete Spiele verlangt er eine eigene Einstellung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-57
art: erkenntnis
was: Unity Analytics sammelt standardmäßig unter anderem IP-Adresse und eine Installations-Kennung; nach europäischem Datenschutzrecht ist der Entwickler der Verantwortliche und Unity der Auftragsverarbeiter.
wofuer: Unity-Spiele mit Analytics.
quelle: https://docs.unity.com/en-us/analytics/privacy-and-consent/privacy-overview
abruf: 2026-12-26
beleg: stark
fallstricke: Unity bittet, keine persönlichen Daten über eigene Felder zu sammeln; in Sonderfällen kann Unity selbst Verantwortlicher sein.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-58
art: erkenntnis
was: In Deutschland ist das Speichern oder Auslesen von Informationen auf dem Gerät nach § 25 TDDDG nur mit Einwilligung zulässig, außer der alleinige Zweck ist die Übertragung einer Nachricht über ein öffentliches Telekommunikationsnetz oder es ist für den ausdrücklich gewünschten digitalen Dienst unbedingt erforderlich.
wofuer: Spiele mit Telemetrie, die eine Kennung auf dem Gerät ablegt oder liest.
quelle: https://www.gesetze-im-internet.de/ttdsg/__25.html
abruf: 2026-12-26
beleg: stark
fallstricke: Ob Analyse „unbedingt erforderlich“ ist, entscheidet der Einzelfall; keine Rechtsberatung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-59
art: erkenntnis
was: Stützt sich die Verarbeitung auf Einwilligung und wird ein Online-Dienst (Dienst der Informationsgesellschaft) einem Kind direkt angeboten, braucht es laut Art. 8 DSGVO bei Kindern unter 16 Jahren die Zustimmung oder Genehmigung der Sorgeberechtigten; Staaten dürfen die Grenze senken, aber nicht unter 13.
wofuer: Spiele, die Kinder erreichen können und Daten erheben.
quelle: https://gdpr-info.eu/art-8-gdpr/
abruf: 2026-12-26
beleg: mittel
fallstricke: Gelesen auf einer nicht amtlichen Wiedergabe des Gesetzestexts; keine Rechtsberatung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T16-60
art: werkzeug
was: OpenTelemetry ist ein quelloffenes, anbieter-neutrales Framework mit Bibliotheken für Messwerte, Abläufe und Protokolle; die JavaScript-Fassung läuft in Node.js und im Browser.
wofuer: Spiele mit eigenem Server oder eigener Auswertung.
version: 1.10.0
versionsdatum: 2026-10-20
lizenz: Apache-2.0
quelle: https://opentelemetry.io/docs/what-is-opentelemetry/ | https://opentelemetry.io/docs/languages/js/ | https://registry.npmjs.org/@opentelemetry/api | https://api.github.com/repos/open-telemetry/opentelemetry-js/license
abruf: 2026-12-26
beleg: stark
fallstricke: Die Browser-Messung ist laut Doku experimentell; in JavaScript sind Protokolle (Logs) noch im Status „Development“. Die Versionsangabe gilt für das Paket `@opentelemetry/api`.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

**Siehe auch:**

- Zeitmessungen allein laufen lassen: SW-T04-03.
- Engine-Starts mit Einlass: SW-T03-02.
