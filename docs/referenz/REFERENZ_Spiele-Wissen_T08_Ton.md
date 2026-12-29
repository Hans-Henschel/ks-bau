> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T08: Ton

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Musik, Effekte, Ton-Middleware, Formate.

**Suchbegriffe (2026-12-26):** adaptive music game vertical layering horizontal resequencing | seamless loop music gap MP3 encoder delay padding game | Web Audio API autoplay policy user gesture AudioContext resume game | jsfxr sfxr ChipTone sound effects generator license | FMOD licensing indie tier revenue budget 2026 | FMOD EULA indie license development budget $600k credit splash screen requirement qa.fmod.com 2026 | Wwise pricing indie license free budget threshold | game loudness LUFS guideline ASWG-R001 portable console | Freesound license CC0 CC-BY CC-BY-NC game attribution FAQ; Sonniss GameAudioGDC bundle license; Kenney audio CC0 | game audio repetition fatigue sound variation pitch randomization concurrency voice limit best practice | Unity Unreal MetaSounds Quartz adaptive music documentation; voice limit concurrency priority game engine documentation | iOS Safari Web Audio muted by ringer silent switch webkit bug AudioContext interrupted state game | Xbox accessibility guideline 105 audio customization separate volume sliders music effects speech mute background games. Ohne Websuche direkt an Doku, Register und Repositorien nachgeschlagen: Howler.js, Tone.js, miniaudio, SoLoud, Godot audio buses, Unity audio mixer, Ogg Vorbis/Opus (caniuse, MDN), Import-Einstellungen.

Werkzeuge und Wege für Ton im Spiel.

## Musik

```spielwissen
kennung: SW-T08-02
art: erkenntnis
was: Adaptive (auf das Spielgeschehen reagierende) Musik lässt sich in zwei Grundtechniken einteilen: vertikales Schichten (Tonspuren werden zugeschaltet, weggenommen oder ersetzt) und horizontales Umordnen (kurze Abschnitte werden geloopt, verzweigt oder in anderer Reihenfolge gespielt).
wofuer: Spiele, deren Musik auf Zustände reagieren soll; die Technik beeinflusst, wie die Musik komponiert und geliefert werden muss (eigener Schluss).
quelle: https://etheses.whiterose.ac.uk/27365/1/Chapters/Chapter%203/Chapter%203.html | https://dev.epicgames.com/documentation/fortnite/horizontal-composition
abruf: 2026-12-26
beleg: stark
fallstricke: Die Einteilung stammt aus einer Hochschularbeit, die je Gruppe weitere Unterarten nennt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-03
art: arbeitsweg
was: Godot bringt für adaptive Musik eigene Stream-Typen mit: AudioStreamSynchronized spielt Teilspuren gleichzeitig gestartet ab, AudioStreamInteractive wechselt zwischen Clips nach einer Übergangstabelle (etwa am nächsten Schlag oder Takt).
wofuer: Godot-Spiele mit reagierender Musik ohne zusätzliche Middleware.
quelle: https://docs.godotengine.org/en/stable/classes/class_audiostreamsynchronized.html | https://docs.godotengine.org/en/stable/classes/class_audiostreaminteractive.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Web-Ausgabe hat eigene Ton-Einschränkungen (siehe Eintrag zum Godot-Web-Ton); ob diese Stream-Typen dort voll laufen, wurde nicht geprüft.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-04
art: fallstrick
was: Getrennt kodierte MP3-Dateien enthalten Füll-Stille (Padding) an Anfang und Ende, die zu hörbaren Aussetzern führt; wie viel, hängt von Encoder und Inhalt ab.
wofuer: Jede geloopte Musik oder nahtlos aneinandergereihte Abschnitte.
quelle: https://web.dev/articles/mse-seamless-playback | https://lame.sourceforge.io/tech-FAQ.txt | https://compuphase.com/mp3/mp3loops.htm
abruf: 2026-12-26
beleg: stark
fallstricke: Abhilfe laut Quellen: Metadaten auswerten und die Stille abschneiden, oder die Datei eigens vorbereiten; ob ein bestimmter Player das tut, je Ziel prüfen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-05
art: fallstrick
was: Bei Unity-Web-Builds kann eine geloopte Datei an der Schleifenstelle knacken, weil Unity dort nach AAC (verlustbehaftetes Format) wandelt und der Encoder die ersten 1024 Samples verändern kann.
wofuer: Unity-Spiele mit Web-Ausgabe und geloopter Musik.
quelle: https://docs.unity3d.com/Manual/webgl-audio.html
abruf: 2026-12-26
beleg: stark
fallstricke: Unity rät: WAV als Quelle, mindestens 1024 Samples Stille davor und den Schleifenpunkt in der WAV-Datei hinter die Stille setzen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-06
art: arbeitsweg
was: Godot liest Schleifen-Angaben aus WAV-Dateien und erlaubt beim Import, Schleifenart sowie Anfang und Ende in Samples festzulegen.
wofuer: Musik mit Vorspiel und anschließender Schleife in Godot-Spielen.
quelle: https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_audio_samples.html
abruf: 2026-12-26
beleg: stark
fallstricke: Bei geloopten Sounds sendet AudioStreamPlayer am Dateiende kein finished-Signal.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-07
art: fallstrick
was: Ton startet in Godot nicht sofort beim Aufruf von play(), sondern erst mit dem nächsten Mischblock; Spiele, die Aktionen an den Takt binden, müssen Misch- und Ausgabe-Verzögerung einrechnen.
wofuer: Rhythmus-Spiele und alles, was Bild oder Eingabe genau an Musik koppelt.
quelle: https://docs.godotengine.org/en/stable/tutorials/audio/sync_with_audio.html
abruf: 2026-12-26
beleg: stark
fallstricke: Zu kleine Ton-Puffer senken die Verzögerung, erhöhen aber CPU-Last und Knackser-Risiko. Die Godot-Seite sagt von sich, sie sei noch nicht auf Version 4.8 nachgeführt und könne veraltet sein.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Effekte

```spielwissen
kennung: SW-T08-08
art: werkzeug
was: jsfxr erzeugt Retro-Soundeffekte aus Vorlagen (Münze, Laser, Explosion, Sprung u. a.), als Webseite sfxr.me oder als JavaScript-Bibliothek.
wofuer: Prototypen, Game-Jams und Spiele im 8-Bit-Klang.
version: 1.4.1
versionsdatum: 2026-05-05
lizenz: Unlicense (laut Repository)
quelle: https://registry.npmjs.org/jsfxr | https://github.com/chr15m/jsfxr | https://sfxr.me
abruf: 2026-12-26
beleg: stark
fallstricke: Die Webseite wirbt zusätzlich für eine kostenpflichtige Pro-Fassung; das Register nennt keine Lizenz, das Repository enthält die Unlicense.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-09
art: werkzeug
was: ZzFX ist ein sehr kleiner Code-Soundgenerator (laut README unter 1 KB komprimiert), der Effekte ohne Tondateien zur Laufzeit erzeugt.
wofuer: Größenbegrenzte Web-Spiele (Game-Jams) und Platzhalter-Effekte.
version: 1.4.0
versionsdatum: 2026-10-01
lizenz: MIT
quelle: https://registry.npmjs.org/zzfx | https://github.com/KilledByAPixel/ZzFX | https://github.com/KilledByAPixel/ZzFX/releases
abruf: 2026-12-26
beleg: stark
fallstricke: Das neueste GitHub-Release heißt v1.3.0, das Register führt 1.4.0.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-10
art: werkzeug
was: jfxr ist ein Browser-Werkzeug für Retro-Effekte; laut README darf man die erzeugten Töne frei und ohne Namensnennung auch kommerziell nutzen.
wofuer: Effekte ohne Lizenzpflicht für 2D- und Retro-Spiele.
version: 0.13.0 (npm)
versionsdatum: 2019-08-04
lizenz: BSD-3-Clause (Code)
quelle: https://registry.npmjs.org/jfxr | https://github.com/ttencate/jfxr | https://github.com/ttencate/jfxr/tags
abruf: 2026-12-26
beleg: stark
fallstricke: Die letzte Register-Version ist von 2019; das Repository führt einen Tag v0.14.2, dessen Datum nicht erhoben wurde.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-11
art: werkzeug
was: rFXGen ist ein Generator nach dem Vorbild sfxr, als Web-Werkzeug und als Programm mit Kommandozeile, das Parameterdateien stapelweise in WAV wandelt.
wofuer: Effekte, die sich im Bau-Ablauf aus kleinen Parameterdateien neu erzeugen lassen sollen.
version: 5.0
versionsdatum: 2025-11-13
lizenz: zlib
quelle: https://github.com/raysan5/rfxgen | https://github.com/raysan5/rfxgen/releases/tag/5.0
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-12
art: fallstrick
was: Auf Freesound gilt je Klang eine eigene Lizenz: CC0 (frei), Namensnennung (Urheber nennen) oder Namensnennung-nichtkommerziell (kein Geldverdienen mit dem Werk).
wofuer: Jedes Spiel, das Klänge von dort übernimmt; Lizenz und Urheber je Datei beim Herunterladen festhalten (eigener Schluss).
quelle: https://freesound.org/help/faq
abruf: 2026-12-26
beleg: stark
fallstricke: Die Seite erwähnt außerdem die ältere Lizenz Sampling+ aus der ersten Freesound-Fassung; die Zusammenfassung dort ist laut Seite keine Rechtsberatung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-13
art: arbeitsweg
was: Kenney bietet Ton-Pakete (etwa Oberflächen-, Einschlag- und Sci-Fi-Klänge); die Assets auf den Asset-Seiten sind laut Kenney CC0, also auch kommerziell ohne Namensnennung nutzbar.
wofuer: Prototypen und kleine Spiele ohne Ton-Budget.
quelle: http://web.archive.org/web/20261215025521/https://kenney.nl/assets/category:Audio | http://web.archive.org/web/20261222000029/https://kenney.nl/support
abruf: 2026-12-26
beleg: stark
fallstricke: Die beigelegte Lizenzdatei je Paket prüfen und aufbewahren (eigener Schluss). kenney.nl wies den direkten automatischen Zugriff beim Abruf ab (HTTP 403); gelesen wurden die Kopien im Internet Archive vom 2026-12-15 und 2026-12-22.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-14
art: arbeitsweg
was: Godots AudioStreamRandomizer wählt aus mehreren Aufnahmen zufällig aus (in der Grundeinstellung möglichst ohne direkte Wiederholung) und kann Tonhöhe und Lautstärke zufällig verändern.
wofuer: Oft wiederholte Effekte wie Schritte, Treffer oder Klicks in Godot-Spielen.
quelle: https://docs.godotengine.org/en/stable/classes/class_audiostreamrandomizer.html
abruf: 2026-12-26
beleg: stark
fallstricke: Mit nur einer Datei im Vorrat wiederholt sich trotz Einstellung immer dieselbe.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-15
art: arbeitsweg
was: Engines begrenzen gleichzeitige Stimmen: Unity schaltet bei Überschreiten die unwichtigsten Quellen stumm (Priorität, dann Lautstärke), Unreal regelt mit Sound Concurrency Höchstzahl und Verhalten bei voller Gruppe.
wofuer: Spiele, in denen viele gleiche Effekte zugleich ausgelöst werden.
quelle: https://docs.unity3d.com/ScriptReference/AudioSource-priority.html | https://dev.epicgames.com/documentation/unreal-engine/sound-concurrency-reference-guide
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Unity-Doku wirkt die Stimmen-Einstellung in WebGL nicht, weil es dort keine Begrenzung gibt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Ton-Middleware

```spielwissen
kennung: SW-T08-16
art: werkzeug
was: FMOD (Ton-Middleware: Zusatzsoftware zwischen Engine und Tonausgabe) ist in der Indie-Lizenz bei Entwicklungsbudget unter 600.000 US-Dollar nutzbar und kostenlos, wenn zusätzlich der Jahresumsatz einschließlich Finanzierung unter 200.000 US-Dollar liegt; die Seite nennt „Free or $2,000/title“.
wofuer: Spiele mit aufwendiger reagierender Musik und vielen Effekten.
version: nicht erhoben
versionsdatum: nicht erhoben
lizenz: proprietär (FMOD EULA)
quelle: https://www.fmod.com/licensing | https://www.fmod.com/legal | https://www.fmod.com/bundle.js
abruf: 2026-12-26
beleg: stark
fallstricke: Umsatz zählt für die ganze Firma vor Ausgaben einschließlich Entwicklungspartnern; die Seiten laden ihren Text per Skript, gelesen wurde er in bundle.js. Die EULA nennt weitere Bedingungen, für die kostenlose Nutzung etwa: nur eingebaut in ein Spiel, nicht als Teil einer Engine oder eines Werkzeugsatzes, nicht zur kommerziellen Verwertung durch eine andere Firma oder Einrichtung, Projekt im FMOD-Profil angemeldet, Nennung nach Klausel 3.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-17
art: fallstrick
was: FMOD verlangt eine Nennung im Spiel und ein FMOD-Logo beim Start vor jeder Bedienung; der Logo-Verzicht ist gegen Aufpreis nur bei den Lizenzen Basic und Premium möglich.
wofuer: Jedes Spiel mit FMOD, auch mit kostenloser Lizenz; früh in Startbildschirm und Abspann einplanen.
quelle: https://www.fmod.com/attribution | https://www.fmod.com/licensing | https://www.fmod.com/bundle.js
abruf: 2026-12-26
beleg: stark
fallstricke: Die EULA verlangt die Wörter „FMOD“ und „Firelight Technologies Pty Ltd“, die Nennungs-Seite „FMOD Studio“; die strengere Form erfüllt beides (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-18
art: werkzeug
was: Wwise (Ton-Middleware) hat laut einem Fachblog eine kostenlose Indie-Stufe für Projekte mit Produktionsbudget unter 250.000 US-Dollar, mit allen Plattformen und ohne Begrenzung der Klang-Zahl, aber ohne vollen Quellcode-Zugang und mit Support nur gegen Bezahlung.
wofuer: Größere Ton-Vorhaben im Vergleich zu FMOD.
version: nicht erhoben
versionsdatum: nicht erhoben
lizenz: proprietär (Indie-Stufe)
quelle: https://gamefromscratch.com/wwise-now-free-for-indie-developers/ | http://web.archive.org/web/20240229205646/https://www.audiokinetic.com/en/pricing/for-games/
abruf: 2026-12-26
beleg: schwach
fallstricke: Bericht vom 2023-02-01; die Preisseite von Audiokinetic wies den automatischen Abruf ab (HTTP 403), den heutigen Stand dort selbst prüfen. Eine Archiv-Kopie der Herstellerseite vom 2024-02-29 nennt die Stufe kostenlos „bis 250.000 US-Dollar“, mit einer Lizenz je Plattform.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-19
art: werkzeug
was: howler.js ist eine JavaScript-Tonbibliothek, die Web Audio nutzt und sonst auf HTML5-Audio ausweicht, mit Audio-Sprites (mehrere Klänge in einer Datei) und räumlichem Ton.
wofuer: Browser-Spiele mit vielen kurzen Effekten und Musik.
version: 2.2.4
versionsdatum: 2023-09-19
lizenz: MIT
quelle: https://registry.npmjs.org/howler | https://howlerjs.com | https://github.com/goldfire/howler.js
abruf: 2026-12-26
beleg: stark
fallstricke: Die letzte Version ist von 2023; welche Formate wirklich spielen, hängt vom Browser ab.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-20
art: werkzeug
was: Tone.js ist ein Web-Audio-Rahmenwerk für interaktive Musik mit gemeinsamem Taktgeber (Transport), Synthesizern und Effekten.
wofuer: Browser-Spiele mit erzeugter oder taktgenau geschalteter Musik.
version: 15.1.22
versionsdatum: 2025-04-27
lizenz: MIT
quelle: https://registry.npmjs.org/tone | https://tonejs.github.io | https://github.com/Tonejs/Tone.js/releases
abruf: 2026-12-26
beleg: stark
fallstricke: Vor dem ersten Ton muss Tone.start() aus einer Nutzeraktion aufgerufen werden; Register-Datum (2025-04-27) und GitHub-Release-Datum derselben Version (2026-07-12) weichen ab.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-21
art: werkzeug
was: miniaudio ist eine Bibliothek in C für Wiedergabe und Aufnahme, die aus einer einzigen Quelldatei besteht.
wofuer: Eigene Engines oder native Spiele in C und C++.
version: 0.11.26
versionsdatum: 2026-10-31
lizenz: wahlweise Public Domain (Unlicense) oder MIT No Attribution
quelle: https://miniaud.io | https://github.com/mackron/miniaudio/releases/tag/0.11.26 | https://raw.githubusercontent.com/mackron/miniaudio/master/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-22
art: werkzeug
was: SoLoud ist eine Ton-Engine in C++ für Spiele.
wofuer: Native Spiele, die eine einfache Ton-Schicht suchen.
version: RELEASE_20200207
versionsdatum: 2020-02-07
lizenz: zlib/libpng
quelle: https://solhsa.com/soloud/ | https://github.com/jarikomppa/soloud/releases/tag/RELEASE_20200207 | https://raw.githubusercontent.com/jarikomppa/soloud/master/LICENSE | https://github.com/jarikomppa/soloud/commits/master.atom
abruf: 2026-12-26
beleg: stark
fallstricke: Das neueste Release ist von 2020, der letzte Stand im Repository von 2024; eingebundene Fremdteile haben eigene, laut LICENSE sehr freie Lizenzen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-23
art: arbeitsweg
was: Misch-Kanäle (Busse bzw. Gruppen) gehören in Godot und Unity zur Engine: Signale werden gebündelt, geregelt und mit Effekten versehen; Unity kann zusätzlich gespeicherte Einstellungs-Stände überblenden und eine Gruppe abhängig von einer anderen absenken (Ducking).
wofuer: Getrennte Regler für Musik, Effekte und Sprache von Anfang an.
quelle: https://docs.godotengine.org/en/stable/tutorials/audio/audio_buses.html | https://docs.unity3d.com/Manual/AudioMixer.html
abruf: 2026-12-26
beleg: stark
fallstricke: In Godot soll der Master-Kanal 0 dB nicht überschreiten, sonst entsteht Verzerrung; für Web gelten Einschränkungen (eigene Einträge).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-24
art: fallstrick
was: Im Web kann Unity beim Audio Mixer nur die Lautstärke ändern; andere Eigenschaften und Effekte werden nicht unterstützt.
wofuer: Unity-Spiele mit Web-Ziel, deren Mix auf Effekten beruht.
quelle: https://docs.unity3d.com/Manual/webgl-audio.html
abruf: 2026-12-26
beleg: stark
fallstricke: Unity nutzt dort statt FMOD eine eigene Lösung auf Web Audio mit nur grundlegenden Funktionen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-25
art: fallstrick
was: Godot-Web-Ausgaben spielen Ton standardmäßig im Sample-Modus, in dem unter anderem Audio-Effekte, Hall und Doppler nicht unterstützt sind.
wofuer: Godot-Spiele mit Web-Ziel.
quelle: https://docs.godotengine.org/en/stable/tutorials/export/exporting_for_web.html | https://docs.godotengine.org/en/stable/tutorials/audio/audio_buses.html
abruf: 2026-12-26
beleg: stark
fallstricke: Der Stream-Modus als Ausweg erhöht die Verzögerung, besonders ohne Thread-Unterstützung. Der Sample-Modus gilt laut Godot-Doku seit Version 4.3.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-26
art: arbeitsweg
was: Xbox rät in Richtlinie 105, Tonarten wie Musik, Sprache und Effekte getrennt regel- oder stummschaltbar zu machen und eine Umschaltung von Stereo auf Mono anzubieten.
wofuer: Einstellungs-Menü jedes Spiels, auch außerhalb von Xbox.
quelle: https://learn.microsoft.com/en-us/gaming/accessibility/xbox-accessibility-guidelines/105
abruf: 2026-12-26
beleg: stark
fallstricke: Es ist eine Richtlinie eines Plattform-Anbieters; ob sie für eine Veröffentlichung Pflicht ist, wurde nicht geprüft.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-27
art: arbeitsweg
was: Für die Gesamtlautheit (gemessen in LUFS) nennt Meta für VR-Apps höchstens -16 LUFS eigenständig und -18 LUFS für PC-VR.
wofuer: Meta-VR-Spiele; für andere Ziele nur ein Anhaltspunkt (eigener Schluss).
quelle: https://developers.meta.com/horizon/documentation/unity/audio-loudness-meter-using/
abruf: 2026-12-26
beleg: stark
fallstricke: Gilt nach der Quelle für Meta-VR, nicht allgemein. Die Seite gibt an, nicht mehr gepflegt zu werden und zur Entfernung vorgesehen zu sein; die Werte sind als Empfehlung formuliert.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-28
art: luecke
was: Primärquelle für Lautheits-Vorgaben an Konsolen- und Mobil-Spiele (Sony ASWG-R001) — gesucht mit ⟨game loudness LUFS guideline ASWG-R001 portable console⟩, nichts gefunden, was sich als Primärquelle öffnen ließ.
wofuer: Spiele für Konsole oder Handheld.
quelle: https://developers.meta.com/horizon/documentation/unity/audio-loudness-meter-using/ (einzige geöffnete Herstellerangabe, betrifft VR)
abruf: 2026-12-26
beleg: schwach
fallstricke: Zahlen aus Zweitquellen sind hier bewusst nicht übernommen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Formate

```spielwissen
kennung: SW-T08-01
art: luecke
was: Eigene Erprobung einer Ton-Pipeline fehlt noch; gesucht mit ⟨Bestandsaufnahme eigener Spiele, „Asset-Pipeline Audio“, Ton-Dateien⟩ in eigenen Spielen, nichts gefunden. Belegte Wege stehen in den übrigen Einträgen dieses Themas.
wofuer: Jedes Spiel mit Musik oder Effekten.
quelle: eigene Erfahrung, nicht öffentlich
abruf: 2026-12-04
beleg: schwach
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-04
```

```spielwissen
kennung: SW-T08-29
art: fallstrick
was: Browser mit Autoplay-Regel (etwa Chrome seit Version 71) lassen Web Audio in der Regel nicht ohne Nutzeraktion starten: Ein vorher erzeugter AudioContext steht dann auf „suspended“ und wird nach Klick oder Taste mit resume() gestartet.
wofuer: Jedes Browser-Spiel; einen Start-Klick einplanen.
quelle: https://developer.chrome.com/blog/web-audio-autoplay | https://developer.mozilla.org/en-US/docs/Web/API/Web_Audio_API/Best_practices | https://docs.unity3d.com/Manual/webgl-audio.html
abruf: 2026-12-26
beleg: stark
fallstricke: Auch Unity-Web-Builds spielen Hintergrundmusik unter dieser Regel erst nach einer Aktion. Chrome kennt Ausnahmen, etwa für Seiten, auf denen der Nutzer früher oft Ton laufen ließ; darauf nicht bauen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-30
art: fallstrick
was: Ein AudioContext kann von außen in den Zustand „interrupted“ geraten (etwa durch Telefon- oder Konferenz-App oder Zuklappen des Geräts), nicht nur in „suspended“.
wofuer: Browser-Spiele auf Mobilgeräten und Laptops; Ton nach Unterbrechung prüfen.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/BaseAudioContext/state
abruf: 2026-12-26
beleg: stark
fallstricke: Eine Abfrage nur auf „suspended“ erfasst diesen Zustand nicht (eigener Schluss). Wodurch der Zustand ausgelöst wird, kann laut MDN je Browser verschieden sein.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-31
art: fallstrick
was: Unter iOS ist Web Audio standardmäßig als „ambient“ eingestuft und damit bei stummgeschaltetem Klingelton stumm; ein Kommentar im WebKit-Fehlerbericht nennt seit iOS 17 navigator.audioSession.type = "playback" als Abhilfe.
wofuer: Browser-Spiele mit iPhone als Ziel; auf echtem Gerät mit Stummschalter testen.
quelle: https://bugs.webkit.org/show_bug.cgi?id=237322 | https://github.com/swevans/unmute
abruf: 2026-12-26
beleg: mittel
fallstricke: Die Abhilfe wurde nicht auf einem Gerät erprobt; die Bibliothek unmute nutzt stattdessen eine stille HTML-Tonspur.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-32
art: fallstrick
was: Ogg Vorbis und Opus gehen in Safari erst in neueren Versionen uneingeschränkt: laut Apple spielt Safari Ogg Opus und Ogg Vorbis seit Version 18.4 auf iOS 18.4, iPadOS 18.4, visionOS 2.4 und macOS Sequoia 15.4 (am Mac also nicht auf älterem macOS).
wofuer: Browser-Spiele; Zweitformat (MP3 oder AAC) vorsehen, wenn ältere Apple-Geräte zählen (eigener Schluss).
quelle: https://github.com/Fyrd/caniuse/blob/main/features-json/ogg-vorbis.json | https://github.com/Fyrd/caniuse/blob/main/features-json/opus.json | https://developer.mozilla.org/en-US/docs/Web/Media/Guides/Formats/Audio_codecs | https://developer.apple.com/tutorials/data/documentation/safari-release-notes/safari-18_4-release-notes.md | https://webkit.org/blog/16574/webkit-features-in-safari-18-4/
abruf: 2026-12-26
beleg: stark
fallstricke: Widerspruch bleibt: Die MDN-Seite beschreibt Opus in Safari noch als auf CAF-Verpackung beschränkt; Apple, WebKit und caniuse nennen neueren Stand. Die caniuse-Angaben gelten nur für das audio-Element, nicht für andere Wege wie Web Audio.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-33
art: arbeitsweg
was: Godot empfiehlt WAV für kurze, oft wiederholte Effekte und Ogg Vorbis für Musik, Sprache und lange Effekte; MP3 ist für Mobil- und Web-Projekte mit knapper CPU nützlich.
wofuer: Format-Wahl in Godot-Spielen; als Ausgangspunkt auch anderswo (eigener Schluss).
quelle: https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_audio_samples.html
abruf: 2026-12-26
beleg: stark
fallstricke: WAV braucht viel Speicherplatz, Ogg Vorbis beim Abspielen mehr CPU als MP3.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-34
art: arbeitsweg
was: Unity kennt drei Ladearten: beim Laden entpacken (für kleinere Klänge), komprimiert im Speicher lassen und Streaming (wenig Speicher, laufendes Dekodieren); für häufige, geräuschhafte Effekte nennt die Doku ADPCM.
wofuer: Import-Einstellungen in Unity-Spielen.
quelle: https://docs.unity3d.com/Manual/class-AudioClip.html
abruf: 2026-12-26
beleg: stark
fallstricke: Vorbis beim Laden zu entpacken braucht etwa zehnmal so viel Speicher wie komprimiert.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-35
art: arbeitsweg
was: Laut Godot-Doku bringt mehr als 48 kHz keinen hörbaren Gewinn, solange der Ton nicht verlangsamt wird; viele Effekte können mono sein und Sprache meist auf 22 kHz sinken.
wofuer: Download-Größe und Speicher klein halten.
quelle: https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_audio_samples.html
abruf: 2026-12-26
beleg: stark
fallstricke: Sehr hohe Stimmen leiden unter 22 kHz; die Godot-Importoptionen dafür gibt es nur für WAV.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-36
art: erkenntnis
was: Ogg-Opus-Dateien tragen im Kopf ein Feld „pre-skip“, das angibt, wie viele Samples am Anfang nach dem Dekodieren verworfen werden sollen.
wofuer: Loops und nahtlose Übergänge mit Opus; Player, die das Feld beachten, vorausgesetzt.
quelle: https://www.rfc-editor.org/rfc/rfc7845
abruf: 2026-12-26
beleg: stark
fallstricke: Ob eine bestimmte Engine oder ein Browser damit lückenlos loopt, wurde nicht geprüft.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T08-37
art: erkenntnis
was: Web Audio rechnet beim Dekodieren mit decodeAudioData auf die Abtastrate des AudioContext um und braucht dafür die vollständige Datei.
wofuer: Speicher- und Ladeplanung für lange Musik in Browser-Spielen.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/BaseAudioContext/decodeAudioData
abruf: 2026-12-26
beleg: stark
fallstricke: Für lange Stücke ist deshalb Abspielen als Strom zu erwägen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```
