> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T10: Eingabe

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Tastatur und Maus, Controller, Touch, Umbelegung.

**Suchbegriffe (2026-12-26):** `Gamepad API standard mapping browser support non-standard controllers pitfalls web game` | `Microsoft GameInput vs XInput recommendation new games documentation` | `Steamworks Steam Input API action sets getting started controller glyphs` | `virtual joystick javascript library touch game npm nipplejs` | `IME composition keydown game text input pitfall isComposing SDL_StartTextInput Steam Deck on-screen keyboard` | `game loses focus key stuck keyup never fires browser game blur reset input state` | `Ctrl+W browser game crouch closes tab cannot preventDefault keyboard lock WASD web game` | `input buffering jump button pressed between physics ticks missed input FixedUpdate documentation input lost polling rate` | `Unreal Engine Enhanced Input User Settings player key remapping save UEnhancedInputUserSettings experimental` | `SDL_GameControllerDB gamepad wrong button mapping controller GUID community database` | `mobile web game touch controls pitfalls iOS Safari multi-touch long press callout text selection double tap zoom canvas`

Wie Spieler ein Spiel bedienen: Geräte, Zuordnung, Umbelegung.

## Tastatur und Maus

```spielwissen
kennung: SW-T10-01
art: arbeitsweg
was: Für Bewegungstasten wie WASD nimmt man im Browser `KeyboardEvent.code` (Lage der Taste) statt `KeyboardEvent.key` (erzeugtes Zeichen), weil sich `code` nicht mit dem Tastatur-Layout oder den Umschalttasten ändert.
wofuer: Jedes Browser-Spiel mit Tastatursteuerung.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/keyboardevent/code/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: `code` darf nicht als Beschriftung dienen: `KeyQ` ist auf AZERTY (französisches Layout) die A-Taste und auf Dvorak die Apostroph-Taste.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-02
art: arbeitsweg
was: SDL (Bibliothek für Fenster und Eingabe in nativen Spielen) unterscheidet Scancode (Lage der Taste, für Bewegung) und Keycode (benannte Taste, etwa Escape oder „I für Inventar“).
wofuer: Native Spiele mit SDL oder Engines darauf.
quelle: https://raw.githubusercontent.com/libsdl-org/sdlwiki/main/SDL3/BestKeyboardPractices.md
abruf: 2026-12-26
beleg: stark
fallstricke: Scancodes sind nach dem US-QWERTY-Layout benannt, auch wenn die Tastatur des Spielers anders beschriftet ist.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-03
art: fallstrick
was: Godot unterscheidet bei Tasten drei Tastencodes (daneben das erzeugte Zeichen `unicode`): `physical_keycode` (Lage, für Spieleingaben), `keycode` (lateinische Beschriftung, für Kürzel) und `key_label` (lokale Beschriftung, für Anzeige-Hinweise).
wofuer: Godot-Spiele mit Tastatursteuerung oder Tasten-Anzeigen.
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/4.8/classes/class_inputeventkey.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Eine Belegung sollte laut Doku nur eines von `keycode`, `physical_keycode` oder `unicode` setzen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-04
art: fallstrick
was: Eine gedrückt gehaltene Taste erzeugt Wiederhol-Ereignisse in Abständen, die das Betriebssystem vorgibt; Bewegung aus diesen Ereignissen ruckelt und setzt verzögert ein, deshalb fragt man für Dauer-Eingaben den Tastenzustand je Bild ab (im Browser markiert `repeat` die Wiederholungen).
wofuer: Jedes Spiel, bei dem eine gehaltene Taste dauerhaft wirken soll.
quelle: https://raw.githubusercontent.com/libsdl-org/sdlwiki/main/SDL3/BestKeyboardPractices.md | https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/keyboardevent/repeat/index.md | https://raw.githubusercontent.com/godotengine/godot-docs/4.8/tutorials/inputs/controllers_gamepads_joysticks.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Godot meldet dagegen beim gehaltenen Controller-Knopf keine Wiederholungen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-05
art: fallstrick
was: Verliert das Fenster den Fokus, kann das Loslassen einer Taste ausbleiben und die Taste bleibt im Spiel „gedrückt“; Abhilfe ist, den Tastenzustand bei `blur` (Fokusverlust) und beim Unsichtbarwerden der Seite zu leeren.
wofuer: Browser-Spiele mit eigenem Tastenzustand.
quelle: https://bugzilla.mozilla.org/rest/bug/997534/comment | https://forum.playcanvas.com/t/no-key-up-when-focus-lost-character-keeps-moving/14125 | https://raw.githubusercontent.com/playcanvas/engine/main/src/platform/input/keyboard.js | https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/window/blur_event/index.md
abruf: 2026-12-26
beleg: mittel
fallstricke: Im Fehlerbericht bei Mozilla traten trotz `blur` und `focus` weiter Sonderfälle auf.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-06
art: fallstrick
was: Tasten wie Escape, Alt+Tab oder Ctrl+N gehören standardmäßig dem Browser oder Betriebssystem; die Keyboard-Lock-Schnittstelle kann sie im Vollbild an die Seite geben (soweit das Betriebssystem die Taste freigibt), ist laut Kompatibilitätsdaten aber auf Chromium-Browser beschränkt (Firefox und Safari ohne Unterstützung).
wofuer: Browser-Spiele, die Steuerungstaste, Escape oder Kürzel belegen wollen.
quelle: https://wicg.github.io/keyboard-lock/ | https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/keyboard/lock/index.md | https://unpkg.com/@mdn/browser-compat-data@8.1.14/data.json
abruf: 2026-12-26
beleg: stark
fallstricke: Bei gesperrtem Escape sieht die Spezifikation „Escape gedrückt halten“ zum Verlassen vor; Belegungen mit Ctrl meiden (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-07
art: arbeitsweg
was: Pointer Lock (Maus im Spielfeld festhalten, nur Bewegungswerte liefern) braucht eine Benutzer-Aktion; wird er zusammen mit Vollbild angefordert, muss er zuerst kommen, und in einem `iframe` mit Sandbox braucht es `allow-pointer-lock`.
wofuer: 3D-Spiele und Dreh-Steuerung im Browser, auch eingebettet auf Spiele-Seiten.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/element/requestpointerlock/index.md | https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/pointer_lock_api/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: Hat der Spieler die Sperre mit der Standard-Geste verlassen, schlägt ein sofortiger neuer Versuch fehl; auf `pointerlockerror` hören und eine Schaltfläche zum Wiedereinstieg anbieten (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-08
art: fallstrick
was: Die Option `unadjustedMovement: true` schaltet beim Pointer Lock die Maus-Beschleunigung des Betriebssystems ab; laut Kompatibilitätsdaten gibt es sie am Desktop ab Chrome 88, Firefox 152 und Safari 18.4, in Chrome für Android ab 144, aber nicht in Firefox für Android und nicht auf iOS, wo auch Pointer Lock selbst fehlt.
wofuer: Browser-Spiele, in denen die Maus zielt oder die Kamera dreht.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/element/requestpointerlock/index.md | https://unpkg.com/@mdn/browser-compat-data@8.1.14/data.json | https://web.dev/articles/disable-mouse-acceleration
abruf: 2026-12-26
beleg: stark
fallstricke: Manche Plattformen lehnen die Option mit `NotSupportedError` ab, dann ohne Option erneut anfordern; der web.dev-Artikel (Stand Oktober 2020) nennt noch allein Chromium und ist damit überholt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-09
art: erkenntnis
was: Windows-Programme können mit Raw Input (rohe Gerätedaten, Nachricht `WM_INPUT`) Tastatur, Maus und andere Eingabegeräte selbst lesen, statt die vom System aufbereiteten Fenster-Nachrichten zu nehmen.
wofuer: Native Windows-Spiele ohne Engine oder mit eigener Eingabeschicht.
quelle: https://learn.microsoft.com/en-us/windows/win32/inputdev/about-raw-input
abruf: 2026-12-26
beleg: stark
fallstricke: Die Geräte, von denen man Daten will, müssen vorher angemeldet werden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-10
art: arbeitsweg
was: Für Texteingaben (Name, Chat) nutzt man nicht Tastendrücke, sondern den Texteingabe-Weg des Systems (in SDL `SDL_StartTextInput` und das Ereignis `SDL_EVENT_TEXT_INPUT`), damit Eingabemethoden anderer Sprachen und Bildschirmtastaturen funktionieren.
wofuer: Jedes Spiel mit Namensfeld, Chat oder Speicherstand-Namen.
quelle: https://raw.githubusercontent.com/libsdl-org/sdlwiki/main/SDL3/BestKeyboardPractices.md | https://raw.githubusercontent.com/libsdl-org/sdlwiki/main/SDL3/SDL_StartTextInput.md
abruf: 2026-12-26
beleg: stark
fallstricke: Eine eingeblendete Bildschirmtastatur kann das Spielbild stören; das Layout muss damit rechnen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-11
art: fallstrick
was: Während einer IME-Eingabe (Eingabemethode, etwa für Japanisch oder Chinesisch) feuern auch `keydown`-Ereignisse; man verwirft sie, wenn `isComposing` wahr oder `keyCode` 229 ist.
wofuer: Browser-Spiele, die auf Enter oder Buchstaben-Tasten reagieren und Textfelder haben.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/element/keydown_event/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: Beim ersten und letzten Zeichen kann `isComposing` falsch sein, obwohl die Taste zur Eingabe gehört; deshalb beides prüfen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-12
art: fallstrick
was: Ein Rechtsklick öffnet im Browser das Kontextmenü, solange die Seite das `contextmenu`-Ereignis nicht mit `preventDefault()` abbricht; ebenso kann das Mausrad die Seite scrollen oder zoomen, was man beim `wheel`-Ereignis mit einem nicht passiven Lauscher abbricht.
wofuer: Browser-Spiele, die rechte Maustaste oder Mausrad belegen.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/element/contextmenu_event/index.md | https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/element/wheel_event/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: In manchen Browsern lässt sich bei einer Folge von `wheel`-Ereignissen allein das erste abbrechen; die `delta`-Werte geben die Scroll-Richtung nicht verlässlich an.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-13
art: fallstrick
was: Laut Unity-Unterlagen: Wer einzelne Tastendrücke (gerade gedrückt, gerade losgelassen) im falschen Takt abfragt, verliert Eingaben oder zählt sie doppelt, wenn Bildtakt und fester Physik-Takt verschieden schnell sind.
wofuer: Jedes Spiel mit festem Rechenschritt, das Sprung, Schuss oder Bestätigen abfragt; in Unity gilt: Abfrage in dem Takt, auf den der Update-Modus eingestellt ist.
quelle: https://docs.unity3d.com/Packages/com.unity.inputsystem@1.20/manual/timing-missed-duplicate-events.html | https://docs.unity3d.com/Packages/com.unity.inputsystem@1.20/manual/timing-optimize-fixed-update.html
abruf: 2026-12-26
beleg: stark
fallstricke: Der feste Takt in Unity bringt laut Doku zusätzliche Verzögerung; die Verarbeitung je Bild ist schneller, verlangt aber eigene Vorsorge gegen verlorene Drücke. Die Übertragung auf andere Engines ist nicht belegt (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-14
art: fallstrick
was: Godot fasst mit `use_accumulated_input` ähnliche Eingabe-Ereignisse eines Bildes zusammen und liefert sie erst am Ende des Bildes; `flush_buffered_events` reicht gepufferte Ereignisse früher durch.
wofuer: Godot-Spiele, die jede Mausbewegung oder sehr genaue Zeitpunkte brauchen.
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/4.8/classes/class_input.rst | https://raw.githubusercontent.com/godotengine/godot-docs/4.8/classes/class_projectsettings.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Das frühere Leeren des Puffers (`agile_event_flushing`) ist laut Doku derzeit allein auf Android umgesetzt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Controller

```spielwissen
kennung: SW-T10-15
art: arbeitsweg
was: Im Browser ist die Knopf-Anordnung eines Controllers dann festgelegt, wenn `Gamepad.mapping` einen bekannten Wert meldet (`standard`, für XR-Geräte `xr-standard`); ein leerer Wert heißt, dass keine Zuordnung angewandt wurde.
wofuer: Browser-Spiele mit Controller-Unterstützung.
quelle: https://w3c.github.io/gamepad/ | https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/gamepad/mapping/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: Für Geräte ohne Standard-Zuordnung eine eigene Belegung zum Durchdrücken anbieten (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-16
art: fallstrick
was: Die Gamepad-Schnittstelle zeigt der Seite einen beim Laden schon angeschlossenen Controller erst, nachdem der Spieler einen Knopf gedrückt oder eine Achse bewegt hat, und die Werte liest man je Bild neu mit `navigator.getGamepads()` statt über ein altes Objekt.
wofuer: Browser-Spiele; Start-Bildschirm mit „Knopf drücken“.
quelle: https://w3c.github.io/gamepad/ | https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/gamepad_api/using_the_gamepad_api/index.md | https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/navigator/getgamepads/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: Plätze in der Liste können nach dem Abziehen `null` sein, und ein neues Gerät kann die alte Nummer wiederbekommen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-17
art: fallstrick
was: Vibration ist im Browser lückenhaft: `vibrationActuator` des Controllers fehlt laut Kompatibilitätsdaten in Firefox und auf iOS, und `navigator.vibrate` fehlt in Safari und wurde aus Firefox für Desktop entfernt.
wofuer: Spiele, die Rückmeldung über Rütteln geben.
quelle: https://unpkg.com/@mdn/browser-compat-data@8.1.14/data.json | https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/gamepad/vibrationactuator/index.md | https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/navigator/vibrate/index.md | https://raw.githubusercontent.com/godotengine/godot-docs/4.8/tutorials/inputs/controllers_gamepads_joysticks.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Rütteln nie als einzigen Hinweis nutzen (eigener Schluss); Godot rät, es abschaltbar oder regelbar zu machen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-18
art: arbeitsweg
was: Analoge Sticks und Trigger ruhen nicht genau bei null; man verwirft kleine Ausschläge in einer Totzone, bei Sticks am besten kreisförmig; den Rest danach auf 0 bis 1 umzurechnen, kann nützlich sein.
wofuer: Jedes Spiel mit Analog-Eingabe.
quelle: https://learn.microsoft.com/en-us/windows/win32/xinput/getting-started-with-xinput | https://raw.githubusercontent.com/godotengine/godot-docs/4.8/tutorials/inputs/controllers_gamepads_joysticks.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Geräte streuen; Microsoft rät, mit mehreren Controllern zu testen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-19
art: fallstrick
was: Die Godot-Unterlagen nennen zwei Vorgabewerte für die Totzone: Das Controller-Tutorial sagt 0,5 je Aktion, die Klassen-Referenz gibt `InputMap.add_action` den Vorgabewert 0,2.
wofuer: Godot-Spiele mit Sticks oder Triggern.
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/4.8/tutorials/inputs/controllers_gamepads_joysticks.rst | https://raw.githubusercontent.com/godotengine/godot-docs/master/classes/class_inputmap.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Totzone je Aktion ausdrücklich setzen und nicht auf die Vorgabe bauen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-20
art: fallstrick
was: Godot nutzt seit 4.5 auf Windows, macOS und Linux SDL 3 für Controller, auf Android und im Web aber weiter eigenen Code, sodass Fehler allein auf diesen Plattformen auftreten können.
wofuer: Godot-Spiele für mehrere Plattformen.
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/4.8/tutorials/inputs/controllers_gamepads_joysticks.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Dieselbe Seite nennt für Windows eine Grenze von 4 Controllern wegen XInput, was zur SDL-3-Angabe nicht recht passt; vor lokalem Mehrspieler nachmessen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-21
art: fallstrick
was: Laut Godot sehen alle Fenster des Systems die Controller-Eingaben, auch solche ohne Fokus; Godot hat dafür die Einstellung `ignore_joypad_on_unfocused_application`, die laut Tutorial bei Projekten ab 4.8 eingeschaltet ist, während SDL 3 Ereignisse im Hintergrund als Vorgabe abschaltet und sie per Schalter zulässt.
wofuer: Desktop-Spiele mit Controller.
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/4.8/tutorials/inputs/controllers_gamepads_joysticks.rst | https://raw.githubusercontent.com/libsdl-org/sdlwiki/main/SDL3/SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS.md
abruf: 2026-12-26
beleg: stark
fallstricke: Ältere Godot-Projekte bekommen die neue Vorgabe nicht von selbst (eigener Schluss aus „ab 4.8 angelegt“).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-22
art: erkenntnis
was: Controller halten den Rechner nicht wach: Ohne Gegenmaßnahme kann sich der Bildschirm beim reinen Spielen mit Controller abschalten; Godot verhindert das bei laufendem Projekt als Vorgabe.
wofuer: Spiele, die lange allein mit Controller bedient werden.
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/4.8/tutorials/inputs/controllers_gamepads_joysticks.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Eigene Engines oder Hüllen müssen das selbst klären (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-23
art: werkzeug
was: SDL 3 liest Controller mit einer einheitlichen Belegung; die Gesichtsknöpfe heißen nach ihrer Lage (Süd, Ost, West, Nord), die Beschriftung des Geräts fragt man mit `SDL_GetGamepadButtonLabel` ab.
wofuer: Native Spiele ohne eigene Controller-Schicht.
version: 3.4.22
versionsdatum: 2026-12-01
lizenz: Zlib
quelle: https://raw.githubusercontent.com/libsdl-org/sdlwiki/main/SDL3/SDL_GamepadButton.md | https://raw.githubusercontent.com/libsdl-org/sdlwiki/main/SDL3/SDL_GetGamepadButtonLabel.md | https://api.github.com/repos/libsdl-org/SDL/releases/latest | https://api.github.com/repos/libsdl-org/SDL
abruf: 2026-12-26
beleg: stark
fallstricke: Bestätigen liegt oft auf Süd und Abbrechen auf Ost, je nach Region und Gerät aber vertauscht; die Doku rät zu Umbelegung und Vorgabe nach Gerätetyp und Region.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-24
art: werkzeug
was: SDL_GameControllerDB ist eine von der Gemeinschaft gepflegte Liste von Controller-Zuordnungen für SDL 2 und 3, die man als Datei mitliefert und beim Start lädt.
wofuer: Spiele mit SDL (oder Engines darauf), die auch seltene Controller erkennen sollen.
version: nicht angegeben (GitHub führt kein Release)
versionsdatum: nicht angegeben
lizenz: Zlib
quelle: https://raw.githubusercontent.com/mdqinc/SDL_GameControllerDB/master/README.md | https://raw.githubusercontent.com/mdqinc/SDL_GameControllerDB/master/LICENSE | https://raw.githubusercontent.com/libsdl-org/sdlwiki/main/SDL3/SDL_AddGamepadMappingsFromFile.md | https://discourse.libsdl.org/t/duplicated-conflicting-guids-for-the-dragonrise-pc-twin-shock-controllers/24112 | https://api.github.com/repos/mdqinc/SDL_GameControllerDB/releases
abruf: 2026-12-26
beleg: stark
fallstricke: Verschiedene Geräte können dieselbe Kennung (GUID) melden und dann die falsche Zuordnung erhalten (Einzelbericht im SDL-Forum); bei gleicher GUID überschreibt die später geladene Zuordnung die frühere.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-25
art: erkenntnis
was: XInput (ältere Windows-Schnittstelle für Xbox-artige Controller) erlaubt höchstens vier Geräte, und wer allein XInput unterstützt, erkennt ältere DirectInput-Geräte nicht.
wofuer: Native Windows-Spiele, besonders mit lokalem Mehrspieler.
quelle: https://learn.microsoft.com/en-us/windows/win32/xinput/getting-started-with-xinput | https://learn.microsoft.com/en-us/windows/win32/xinput/xinput-and-directinput
abruf: 2026-12-26
beleg: stark
fallstricke: Liest man ein XInput-Gerät über DirectInput, wirken die beiden Trigger als eine gemeinsame Achse.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-26
art: werkzeug
was: GameInput ist die Eingabe-Schnittstelle von Microsoft für Tastatur, Maus, Gamepads und weitere Geräte; Microsoft rät für neuen Code auf allen Microsoft-Plattformen dazu, auf dem PC als NuGet-Paket.
wofuer: Native Spiele für Windows und Xbox.
version: 4.1.327 (NuGet)
versionsdatum: 2026-12-16
lizenz: Microsoft Software License Terms (GameInput Redistributable)
quelle: https://learn.microsoft.com/en-us/gaming/gdk/docs/features/common/input/overviews/input-overview | https://api.nuget.org/v3/registration5-semver1/microsoft.gameinput/index.json | https://www.nuget.org/packages/Microsoft.GameInput/4.1.327/license
abruf: 2026-12-26
beleg: stark
fallstricke: Die gelesene Doku-Seite ist eine nicht mehr gepflegte Kopie; laut ihrem Hinweis steht der aktuelle Stand auf docs.xbox.com.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-27
art: werkzeug
was: Steam Input lässt das Spiel Aktionen (etwa „Springen“) statt Knöpfen lesen, gruppiert in Aktions-Sätze (je Gerät ist einer aktiv, etwa Menü oder Fahren); der Spieler belegt sie in Steam, und das Spiel fragt die passenden Knopf-Bilder ab.
wofuer: Spiele auf Steam, besonders mit Steam Deck oder vielen Controller-Arten.
version: nicht angegeben
versionsdatum: nicht angegeben
lizenz: nicht erhoben
quelle: https://partner.steamgames.com/doc/features/steam_controller/concepts?l=english | https://partner.steamgames.com/doc/features/steam_controller/getting_started_for_devs?l=english
abruf: 2026-12-26
beleg: stark
fallstricke: Die Aktionen und Sätze müssen in einer Datei (In-Game Actions) beschrieben und eine offizielle Belegung veröffentlicht werden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-28
art: fallstrick
was: Ohne Steam-Input-Anbindung kann Steam einen Controller als Xbox-Controller vortäuschen: Zusatzknöpfe erscheinen dann doppelt belegt und das Spiel zeigt ohne Abfrage die falschen Knopf-Bilder.
wofuer: Spiele auf Steam mit normaler Controller-Unterstützung.
quelle: https://partner.steamgames.com/doc/features/steam_controller/steam_input_gamepad_emulation_bestpractices?l=english | https://partner.steamgames.com/doc/features/steam_controller/getting_started_for_devs?l=english
abruf: 2026-12-26
beleg: stark
fallstricke: Den Gerätetyp bei Steam abfragen; wer SDL nutzt, soll laut Steam möglichst mindestens 2.0.8 verwenden, gegen doppelte Eingaben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-29
art: fallstrick
was: Für die beste Einstufung („Verified“) auf Steam Deck muss unter anderem die Standard-Belegung alle Inhalte erreichbar machen (ohne Einstellung im Spiel), die Knopf-Bilder müssen zum benutzten Gerät passen, und nötige Texteingabe muss mit dem Controller gehen.
wofuer: Spiele, die auf Steam und Steam Deck erscheinen sollen; schon beim ersten Menü mitdenken.
quelle: https://partner.steamgames.com/doc/steamdeck/compat?l=english | https://partner.steamgames.com/doc/api/ISteamUtils?l=english
abruf: 2026-12-26
beleg: stark
fallstricke: Auch ein vorgeschalteter Starter muss vollständig mit dem Controller bedienbar sein; für die Texteingabe gibt es `ShowGamepadTextInput` und `ShowFloatingGamepadTextInput`.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-30
art: werkzeug
was: Kenney „Input Prompts“ ist ein freies Bilder-Paket mit Knopf- und Tasten-Zeichen für Xbox, PlayStation, Nintendo Switch, Steam Deck, Tastatur, Maus und Touch-Gesten.
wofuer: Prototypen und Spiele, die Eingabe-Hinweise anzeigen.
version: 1.5a
versionsdatum: 2026-07-11
lizenz: CC0
quelle: https://kenney.nl/assets/input-prompts
abruf: 2026-12-26
beleg: stark
fallstricke: Die Bilder selbst zeigen nicht, welches Gerät gerade benutzt wird; die Auswahl macht das Spiel (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-31
art: arbeitsweg
was: Auf Apple-Plattformen sollen Bedienhinweise die Zeichen des tatsächlich benutzten Controllers zeigen, in Menüs (außerhalb des eigentlichen Spielens) bestätigt A und B geht zurück, und ein Spiel mit Controller-Unterstützung soll auch ohne ihn bedienbar bleiben.
wofuer: Spiele für iOS, macOS und tvOS.
quelle: https://developer.apple.com/tutorials/data/design/human-interface-guidelines/game-controls.json
abruf: 2026-12-26
beleg: stark
fallstricke: In tvOS und visionOS darf ein Controller vorausgesetzt werden, dann muss die App sein Fehlen erkennen und darauf hinweisen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-32
art: fallstrick
was: Android meldet das Steuerkreuz je nach Controller als Achsen (`AXIS_HAT_X`, `AXIS_HAT_Y`) oder als Tasten-Codes; ein Spiel muss beides gleich behandeln.
wofuer: Android-Spiele mit Controller.
quelle: https://developer.android.com/games/sdk/game-controller/controller-input | https://developer.android.com/games/sdk/game-controller
abruf: 2026-12-26
beleg: stark
fallstricke: Für native Spiele bietet Android die Bibliothek Paddleboat (Game Controller Library) an.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Touch

```spielwissen
kennung: SW-T10-33
art: arbeitsweg
was: Pointer Events behandeln Maus, Finger und Stift mit denselben Ereignissen; über `pointerId` und `isPrimary` unterscheidet man mehrere gleichzeitige Finger.
wofuer: Browser-Spiele, die auf Rechner und Handy laufen.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/pointer_events/index.md | https://w3c.github.io/pointerevents/
abruf: 2026-12-26
beleg: stark
fallstricke: Der Browser kann aus Finger-Eingaben zusätzlich nachgebildete Maus-Ereignisse erzeugen; wer beide Ereignisarten hört, reagiert doppelt (eigener Schluss); `preventDefault()` auf `pointerdown` des ersten Fingers unterbindet einen Teil davon.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-34
art: fallstrick
was: Ohne `touch-action` übernimmt der Browser Wischen und Zoomen selbst und bricht die Eingabe mit `pointercancel` ab; auf dem Spielfeld setzt man `touch-action: none`.
wofuer: Jedes Browser-Spiel mit Touch-Steuerung.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/css/reference/properties/touch-action/index.md | https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/element/pointercancel_event/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: `none` kann das Zoomen für Menschen mit Sehschwäche verhindern, deshalb eng auf das Spielfeld begrenzen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-35
art: fallstrick
was: `pointercancel` kommt auch beim App-Wechsel, beim Drehen des Geräts, bei als versehentlich erkannter Berührung und bei zu vielen Fingern; der gehaltene virtuelle Knopf sollte dann losgelassen werden (eigener Schluss).
wofuer: Touch-Spiele mit gehaltenen Knöpfen oder virtuellem Stick.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/element/pointercancel_event/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: Wer allein auf `pointerup` hört, behält hängende Eingaben (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-36
art: erkenntnis
was: Damit auf iOS ein Antippen ohne Wartezeit zählt, nimmt man eine an die Bildschirmbreite angepasste Seite (`width=device-width`) oder `touch-action: manipulation` (auch eine nicht zoombare Seite wirkt so, WebKit hält zoombare Seiten aber für besser); sonst wartet WebKit 350 Millisekunden auf ein zweites Tippen (Doppeltipp-Zoom).
wofuer: Browser-Spiele auf iPhone und iPad.
quelle: https://webkit.org/blog/5610/more-responsive-tapping-on-ios/
abruf: 2026-12-26
beleg: stark
fallstricke: Der Beitrag ist von 2015; die schnelle Behandlung bei `width=device-width` gilt laut ihm bei nicht gezoomter Seite.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-37
art: fallstrick
was: Langes Halten auf einem Link öffnet in iOS-Safari eine Einblendung mit Angaben zum Link; die nicht standardisierte CSS-Eigenschaft `-webkit-touch-callout` schaltet sie ab.
wofuer: Browser-Spiele auf iOS mit gehaltenen Knöpfen.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/css/reference/properties/-webkit-touch-callout/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die Seite beschreibt Links als Ziel; ob Textauswahl und Lupe zusätzlich abzuschalten sind, am echten Gerät prüfen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-38
art: arbeitsweg
was: Bedienflächen brauchen Mindestgrößen: Apple nennt mindestens 44×44 Punkte für häufig genutzte und 28×28 für weniger wichtige virtuelle Steuerelemente (etwa Menüs), Android 48×48 dp, und WCAG 2.2 verlangt als Untergrenze 24×24 CSS-Pixel (mit Ausnahmen).
wofuer: Jedes Spiel mit Touch-Bedienung, auch Menüs.
quelle: https://developer.apple.com/tutorials/data/design/human-interface-guidelines/game-controls.json | https://developer.android.com/guide/topics/ui/accessibility/apps | https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Einheiten (Punkt, dp, CSS-Pixel) sind nicht dasselbe; 24 ist eine Untergrenze für alle Zeigergeräte und kein Komfortmaß für den Daumen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-39
art: arbeitsweg
was: Apple rät bei virtuellen Steuerelementen: Bewegung links und Kamera rechts, den Stick dort erscheinen lassen, wo der Daumen aufsetzt, Knöpfe in Daumen-Nähe mit sichtbarem Druck-Zustand, Ränder und Systemflächen freihalten.
wofuer: Touch-Spiele mit Bildschirm-Steuerung.
quelle: https://developer.apple.com/tutorials/data/design/human-interface-guidelines/game-controls.json
abruf: 2026-12-26
beleg: stark
fallstricke: Apple rät zugleich, wenn möglich direkt auf Spielobjekte zu tippen, statt Knöpfe über das Bild zu legen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-40
art: fallstrick
was: Ränder und Ecken gehören teils dem System: Im Browser gibt `env(safe-area-inset-*)` die Abstände an, und unter Android-Gestensteuerung löst ein Wischen vom linken oder rechten Rand „Zurück“ aus.
wofuer: Handy-Spiele mit Knöpfen oder Wischgesten am Rand.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/css/reference/values/env/index.md | https://developer.android.com/develop/ui/views/touch-and-input/gestures/gesturenav
abruf: 2026-12-26
beleg: stark
fallstricke: Android erlaubt, Bereiche mit `setSystemGestureExclusionRects` von der Zurück-Geste auszunehmen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-41
art: arbeitsweg
was: Ob ein Gerät grob (Finger) oder fein (Maus) zeigt, fragt man mit der CSS-Abfrage `pointer` oder `any-pointer` ab; `navigator.maxTouchPoints` nennt die höchste Zahl gleichzeitiger Berührungspunkte, die das Gerät unterstützt.
wofuer: Browser-Spiele, die Bildschirm-Knöpfe passend ein- und ausblenden.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/css/reference/at-rules/@media/pointer/index.md | https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/navigator/maxtouchpoints/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: `pointer` prüft allein das Haupt-Zeigegerät; Geräte mit Maus und Touch brauchen zusätzlich den Wechsel nach der letzten Eingabe (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-42
art: werkzeug
was: nipplejs ist eine JavaScript-Bibliothek für virtuelle Joysticks auf Touch-Bildschirmen.
wofuer: Browser-Spiele ohne Engine-eigenen Stick.
version: 1.0.4
versionsdatum: 2026-05-26
lizenz: MIT
quelle: https://registry.npmjs.org/nipplejs | https://api.github.com/repos/yoannmoinet/nipplejs/releases/latest
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-43
art: werkzeug
was: phaser3-rex-plugins enthält für die Spiele-Bibliothek Phaser einen virtuellen Joystick, der Berührungen als Richtungstasten ausgibt.
wofuer: Browser-Spiele mit Phaser.
version: 1.80.20
versionsdatum: 2026-03-31
lizenz: MIT
quelle: https://registry.npmjs.org/phaser3-rex-plugins | https://rexrainbow.github.io/phaser3-rex-notes/docs/site/virtualjoystick/
abruf: 2026-12-26
beleg: stark
fallstricke: Die gelesene Anleitung beschreibt inzwischen auch Phaser 4 mit eigenem Paket-Namen; vor dem Einbau Phaser-Version und Paket abgleichen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-44
art: werkzeug
was: Godot hat einen eingebauten Knoten `VirtualJoystick`, der Zieh-Eingaben auf Aktionen für oben, unten, links und rechts abbildet.
wofuer: Godot-Spiele mit Touch-Steuerung.
version: 4.8 (Godot)
versionsdatum: 2026-12-10
lizenz: MIT
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/4.8/classes/class_virtualjoystick.rst | https://raw.githubusercontent.com/godotengine/godot-docs/4.7/classes/class_virtualjoystick.rst | https://api.github.com/repos/godotengine/godot/releases/latest | https://raw.githubusercontent.com/godotengine/godot/master/LICENSE.txt | https://api.github.com/repos/godotengine/godot-docs/git/trees/d8b2866c5c3c724c35d76b1ebef24ae69da523dc
abruf: 2026-12-26
beleg: stark
fallstricke: Die Klassen-Seite gibt es im Doku-Zweig 4.7, im Zweig 4.6 nicht; die Vorgabe-Totzone des Knotens ist 0.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-45
art: fallstrick
was: Godot erzeugt als Vorgabe aus Berührungen zusätzlich Maus-Ereignisse (`emulate_mouse_from_touch`), umgekehrt aus Mausklicks keine Berührungen.
wofuer: Godot-Spiele mit Maus- und Touch-Logik.
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/4.8/classes/class_projectsettings.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Wer beide Ereignisarten auswertet, reagiert auf eine Berührung doppelt (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-46
art: arbeitsweg
was: Unity kann mit On-Screen Controls Bildschirm-Knöpfe und -Sticks als Gamepad- oder Tastatur-Eingaben ausgeben, sodass die Spiellogik dieselben Aktionen lesen kann (eigener Schluss).
wofuer: Unity-Spiele, die auch auf Touch laufen.
quelle: https://docs.unity3d.com/Packages/com.unity.inputsystem@1.14/manual/OnScreen.html
abruf: 2026-12-26
beleg: stark
fallstricke: Je nach Zielpfad entsteht ein virtuelles Gerät (etwa Gamepad und zugleich Tastatur), was eine Anzeige nach „zuletzt benutztem Gerät“ verfälschen kann (eigener Schluss); gelesen wurde die Doku 1.14.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Umbelegung

```spielwissen
kennung: SW-T10-47
art: arbeitsweg
was: Spiel-Logik liest benannte Aktionen statt fester Tasten; dann lassen sich Tastatur, Controller und Touch je Aktion zuordnen und später ändern (für Touch über Bildschirm-Steuerelemente).
wofuer: Jedes Spiel, von Beginn an.
quelle: https://raw.githubusercontent.com/libsdl-org/sdlwiki/main/SDL3/BestKeyboardPractices.md | https://raw.githubusercontent.com/godotengine/godot-docs/4.8/tutorials/inputs/controllers_gamepads_joysticks.rst | https://dev.epicgames.com/documentation/en-us/unreal-engine/enhanced-input-in-unreal-engine | https://raw.githubusercontent.com/godotengine/godot-docs/4.8/classes/class_virtualjoystick.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Nachträglich eingebaut kostet es das Anfassen jeder Abfrage-Stelle (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-48
art: arbeitsweg
was: Im Browser speichert man Belegungen am besten als `code`-Werte (eigener Schluss) und holt die Beschriftung der Taste, wo vorhanden, mit `navigator.keyboard.getLayoutMap()`.
wofuer: Browser-Spiele mit Umbelegungs-Menü.
quelle: https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/keyboardevent/code/index.md | https://raw.githubusercontent.com/mdn/content/main/files/en-us/web/api/keyboard/getlayoutmap/index.md | https://unpkg.com/@mdn/browser-compat-data@8.1.14/data.json
abruf: 2026-12-26
beleg: stark
fallstricke: Die Abfrage gibt es laut Kompatibilitätsdaten nicht in Firefox und Safari und sie braucht eine sichere Verbindung (HTTPS); als Ersatz kann man beim Umbelegen das `key` des gedrückten Ereignisses merken (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-49
art: fallstrick
was: In Godot werden Änderungen an der `InputMap` zur Laufzeit nicht gespeichert; das Spiel muss die Belegung selbst sichern und beim Start wieder setzen.
wofuer: Godot-Spiele mit Umbelegungs-Menü.
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/4.8/tutorials/inputs/inputevent.rst | https://raw.githubusercontent.com/godotengine/godot-docs/4.8/classes/class_inputmap.rst
abruf: 2026-12-26
beleg: stark
fallstricke: `load_from_project_settings` stellt die Projekt-Vorgabe wieder her und eignet sich als „Zurücksetzen“ (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-50
art: werkzeug
was: Das Unity Input System bindet Aktionen an Geräte, bietet ein Warten auf die nächste Eingabe zum Umbelegen (`PerformInteractiveRebinding`, mit Ausschluss und Abbruch-Taste) und speichert die Änderungen als JSON (`SaveBindingOverridesAsJson`).
wofuer: Unity-Spiele mit Umbelegung.
version: 1.20.2
versionsdatum: 2026-12-03
lizenz: Unity Companion License
quelle: https://docs.unity3d.com/Packages/com.unity.inputsystem@1.20/manual/interactive-rebinding.html | https://docs.unity3d.com/Packages/com.unity.inputsystem@1.14/api/UnityEngine.InputSystem.InputActionRebindingExtensions.html | https://docs.unity3d.com/Packages/com.unity.inputsystem@1.20/license/LICENSE.html | https://packages.unity.com/com.unity.inputsystem
abruf: 2026-12-26
beleg: stark
fallstricke: Die Umbelege-Operation muss mit `Dispose()` freigegeben werden; das Register nennt 1.20.2, die JSON-Methoden wurden in der API-Doku 1.14 gelesen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-51
art: werkzeug
was: Unreal Enhanced Input ordnet Aktionen über Mapping Contexts zu, die man zur Laufzeit tauschen kann, und hat für vom Spieler änderbare Belegungen die Klasse `UEnhancedInputUserSettings` (ein Spielstand-Objekt).
wofuer: Unreal-Spiele mit Umbelegung.
version: 5.9 (Stand der API-Doku)
versionsdatum: nicht erhoben
lizenz: nicht erhoben
quelle: https://dev.epicgames.com/documentation/en-us/unreal-engine/enhanced-input-in-unreal-engine | https://dev.epicgames.com/documentation/unreal-engine/API/Plugins/EnhancedInput/UEnhancedInputUserSettings
abruf: 2026-12-26
beleg: stark
fallstricke: Für ein eigenes Verhalten leitet man die Klasse ab und trägt sie in den Projekt-Einstellungen ein.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-52
art: werkzeug
was: tinykeys ist eine kleine JavaScript-Bibliothek für Tastenkürzel und Tastenfolgen, die Belegungen gegen `key` oder `code` prüft.
wofuer: Web-Spiele und Editor-Werkzeuge mit Kürzeln.
version: 4.0.1
versionsdatum: 2026-09-25
lizenz: MIT
quelle: https://registry.npmjs.org/tinykeys
abruf: 2026-12-26
beleg: stark
fallstricke: Für gehaltene Bewegungstasten ersetzt eine Kürzel-Bibliothek den eigenen Tastenzustand nicht (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T10-53
art: fallstrick
was: Für „volle Unterstützung“ von Steam Input verlangt Steam unter anderem, dass das Spiel die Anpassung nicht einschränkt und jede Mischung aus Maus-, Tastatur- und Gamepad-Eingaben gleichzeitig annimmt.
wofuer: Spiele auf Steam.
quelle: https://partner.steamgames.com/doc/features/steam_controller/getting_started_for_devs?l=english | https://partner.steamgames.com/doc/features/steam_controller/concepts?l=english
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Steam sind Spiele, die annehmen, Gamepad und Maus seien nie zugleich aktiv, ohne eigene Steam-Input-Anbindung (alter Modus) für allerlei Fehler bekannt, sobald die Belegung des Spielers diese Annahme verletzt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```
