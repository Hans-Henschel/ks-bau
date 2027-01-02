> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T04: Tests und Prüftore

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Einheits-Tests, Browser-Tests, Wiedergabe und Determinismus, Bild-Vergleich, CI auf eigenem Runner.

**Suchbegriffe (2026-12-26):** `game unit testing vitest browser game logic` | `GUT gdUnit4 Godot unit testing framework` | `Unity Test Framework edit mode play mode tests manual` | `Unreal Engine automation test framework documentation` | `playwright canvas WebGL headless testing GPU SwiftShader` | `deterministic simulation floating point replay games "Fix your timestep"` | `self-hosted runner security GitHub Actions public repository GameCI` | `gdUnit4 command line tool headless mode not supported input events documentation` | `GameCI self-hosted runner Windows Unity test runner docker requirements` | `postmortem replay desync deterministic lockstep hash map iteration order random seed game bug` | `playwright toHaveScreenshot pixelmatch flaky screenshots canvas WebGL game`

Womit ein Spiel automatisch geprüft wird und welche Lücken dabei schon aufgefallen sind.

## Einheits-Tests

```spielwissen
kennung: SW-T04-03
art: arbeitsweg
was: Mit groupOrder lassen sich Vitest-Projekte nacheinander ausführen (gleiche Nummer gleichzeitig, Gruppen von niedrig nach hoch); Anwendung als eigener Schluss: nützlich, wenn Zeitmessungen nicht neben anderen Tests laufen sollen.
wofuer: Spiele mit Leistungs-Messungen im selben Testlauf.
quelle: https://vitest.dev/config/sequence
abruf: 2026-12-29
beleg: stark
fallstricke: Parallel rechnende Tests verfälschen Zeitmessungen.
erprobt_in: ein eigenes Spiel (nicht öffentlich)
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T04-06
art: werkzeug
was: Vitest ist ein Test-Werkzeug für JavaScript und TypeScript, das auf dem Bau-Werkzeug Vite aufsetzt; Tests laufen ohne Zusatz in Node, die Browser-Nachbildungen jsdom und happy-dom sind zuschaltbar.
wofuer: Web-Spiele: Spielregeln und Rechen-Logik ohne Grafik schnell prüfen.
version: 5.1.2
versionsdatum: 2026-11-25
lizenz: MIT
quelle: https://registry.npmjs.org/vitest | https://vitest.dev/guide/ | https://raw.githubusercontent.com/vitest-dev/vitest/main/docs/guide/environment.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die Doku verlangt Vite ab 6.4.0 und Node ab 22.12.0; happy-dom gilt dort als schneller, ihm fehlen aber einige Browser-Schnittstellen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-07
art: arbeitsweg
was: Vitest kann `setTimeout` und `setInterval` durch nachgestellte Uhren ersetzen, die der Test selbst vorstellt, statt wirklich zu warten.
wofuer: Spiele mit Abklingzeiten, Wellen oder anderen Zeitgebern in der Logik.
quelle: https://raw.githubusercontent.com/vitest-dev/vitest/main/docs/guide/mocking/timers.md
abruf: 2026-12-26
beleg: stark
fallstricke: Ohne besondere Einstellung laufen die nachgestellten Uhren nur, wenn der Test oder bestimmte Warte-Funktionen sie vorstellen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-08
art: werkzeug
was: fast-check macht Eigenschafts-Tests: Es erzeugt selbst viele Eingaben für eine Regel und verkleinert einen Fehlerfall auf die kleinste Eingabe, die ihn noch auslöst.
wofuer: Spielregeln mit vielen Kombinationen, etwa Zustandswechsel oder Rechenregeln, in JavaScript oder TypeScript.
version: 5.0.1
versionsdatum: 2026-12-17
lizenz: MIT
quelle: https://registry.npmjs.org/fast-check | https://fast-check.dev/docs/introduction/
abruf: 2026-12-26
beleg: stark
fallstricke: Version 5.0.1 verlangt laut Register Node ab 22.12.0.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-09
art: werkzeug
was: GUT (Godot Unit Test) ist ein Einheits-Test-Werkzeug für Godot: Tests werden in GDScript geschrieben, laufen auch von der Kommandozeile und geben Ergebnisse im JUnit-XML-Format aus.
wofuer: Godot-Spiele mit GDScript.
version: 9.7.1
versionsdatum: 2026-07-10
lizenz: MIT (laut README)
quelle: https://raw.githubusercontent.com/bitwes/Gut/main/README.md | https://github.com/bitwes/Gut/releases/tag/v9.7.1 | https://gut.readthedocs.io/en/latest/Command-Line.html | https://api.github.com/repos/bitwes/Gut/releases/latest
abruf: 2026-12-26
beleg: stark
fallstricke: Jede Godot-Version braucht die passende GUT-Version (laut README 9.7.1 für Godot 4.7.x, 9.6.1 für 4.6.x); GitHub führt als „neuestes Release“ 9.6.1, obwohl es 9.7.1 gibt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-10
art: werkzeug
was: GdUnit4 ist ein Test-Werkzeug für Godot 4, das GDScript, C# und ganze Szenen prüft, Ersatz-Objekte (Mocks) bietet und von der Kommandozeile läuft.
wofuer: Godot-Spiele, die auch Szenen und Eingaben automatisch prüfen wollen.
version: 6.2.3
versionsdatum: 2026-11-01
lizenz: MIT
quelle: https://raw.githubusercontent.com/MikeSchulze/gdUnit4/master/README.md | https://github.com/godot-gdunit-labs/gdUnit4/releases/tag/v6.2.3 | https://github.com/MikeSchulze/gdUnit4
abruf: 2026-12-26
beleg: stark
fallstricke: GitHub leitet die alte Adresse MikeSchulze/gdUnit4 auf die Organisation godot-gdunit-labs weiter; ältere Verweise nennen noch die alte.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-11
art: fallstrick
was: GdUnit4 6.2.3 bricht unter Godot `--headless` (ohne Fenster) ab, solange `--ignoreHeadlessMode` fehlt, und warnt, dass Eingabe-Ereignisse dort nicht ankommen; die Doku auf dem noch unveröffentlichten Hauptzweig sagt dagegen, headless werde unterstützt.
wofuer: Godot-Spiele, die GdUnit4 in der CI (automatischer Prüflauf) ohne Bildschirm starten.
quelle: https://raw.githubusercontent.com/godot-gdunit-labs/gdUnit4/v6.2.3/addons/gdUnit4/src/core/runners/GdUnitTestCIRunner.gd | https://raw.githubusercontent.com/godot-gdunit-labs/gdUnit4/master/documentation/doc/_advanced_testing/cmd.md | https://api.github.com/repos/godot-gdunit-labs/gdUnit4/releases/latest
abruf: 2026-12-26
beleg: stark
fallstricke: Die Doku immer zur eingesetzten Version lesen; Eingabe-Tests unter 6.2.3 mit (virtuellem) Bildschirm laufen lassen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-12
art: fallstrick
was: Zu häufiges automatisches Wiederholen wackeliger (mal grüner, mal roter) Tests, wie es GdUnit4 anbietet, kann echte Fehler verdecken.
wofuer: Jedes Spiel, dessen Tests von Zeitabläufen abhängen.
quelle: https://raw.githubusercontent.com/godot-gdunit-labs/gdUnit4/master/documentation/doc/_advanced_testing/flaky-tests.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die Doku rät, zuerst die Ursache zu suchen und Wiederholungen sparsam zu nutzen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-13
art: werkzeug
was: Das Unity Test Framework trennt Edit-Mode-Tests (nur im Editor) von Play-Mode-Tests (laufendes Spiel, auch als gebaute Anwendung) und lässt sich von der Kommandozeile starten.
wofuer: Unity-Spiele.
version: 1.4.6
versionsdatum: 2025-02-05
lizenz: nicht angegeben
quelle: https://packages.unity.com/com.unity.test-framework | https://docs.unity3d.com/Packages/com.unity.test-framework@2.0/manual/edit-mode-vs-play-mode-tests.html | https://docs.unity3d.com/Packages/com.unity.test-framework@2.0/manual/reference-command-line.html
abruf: 2026-12-26
beleg: stark
fallstricke: Code, den Play-Mode-Tests prüfen sollen, braucht laut Doku eine eigene Assembly-Definition (Datei, die Code zu einem Paket bündelt); das Register nennt 1.4.6 als neueste Version, die gelesene Doku-Seite trägt 2.0.1-exp.2.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-14
art: werkzeug
was: Unreal hat ein eingebautes Automation Test Framework für Einheits-, Funktions-, Last- und Bildvergleichs-Tests.
wofuer: Unreal-Spiele.
version: nicht erhoben
versionsdatum: nicht angegeben
lizenz: nicht erhoben
quelle: https://dev.epicgames.com/documentation/unreal-engine/automation-test-framework-in-unreal-engine
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Doku (Stand Unreal 5.9) hängt es an Engine-Systemen und ist für reine Einheits-Tests nicht ideal (dafür „Low-Level Tests“); Epic rät, keinen Vorzustand vorauszusetzen, weil Tests in anderer Reihenfolge oder parallel auf mehreren Rechnern laufen können.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Browser-Tests

```spielwissen
kennung: SW-T04-01
art: werkzeug
was: playwright steuert echte Browser automatisch für Tests (Klicks, Screenshots).
wofuer: Browser-Spiele, Prüftor mit echtem Browser.
version: 1.65.2
versionsdatum: 2026-12-01
lizenz: Apache-2.0
quelle: https://registry.npmjs.org/playwright | https://github.com/microsoft/playwright | https://playwright.dev/docs/intro
abruf: 2026-12-29
beleg: stark
fallstricke: Lädt eigene Browser-Dateien herunter; laut Doku Node latest 22.x, 24.x oder 26.x und unter Windows Version 11 oder neuer.
erprobt_in: nicht erprobt
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T04-02
art: arbeitsweg
was: `npm init playwright@latest` erzeugt Konfiguration und Beispiel-Test und lädt die Browser; Start mit `npx playwright test`, auch in bestehende Projekte einbaubar.
wofuer: Browser-Spiel, das Tests im echten Browser bekommen soll.
quelle: https://playwright.dev/docs/intro
abruf: 2026-12-29
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T04-15
art: arbeitsweg
was: Playwright kann die Uhr der Seite steuern, darunter `Date`, Zeitgeber, `requestAnimationFrame` (Takt für Bilder) und `performance`, und sie anhalten oder vorspulen.
wofuer: Browser-Spiele, deren Tests nicht in Echtzeit warten sollen.
quelle: https://raw.githubusercontent.com/microsoft/playwright/main/docs/src/clock.md
abruf: 2026-12-26
beleg: stark
fallstricke: `clock.install` muss vor allen anderen Uhr-Aufrufen stehen, sonst ist das Verhalten laut Doku undefiniert.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-16
art: fallstrick
was: Playwright nutzt für Chromium ohne Fenster standardmäßig eine eigene „headless shell“, die sich anders verhalten kann als der Modus mit Fenster; der neue Headless-Modus wird mit `channel: 'chromium'` eingeschaltet.
wofuer: Browser-Spiele mit Grafik, deren Testergebnis vom echten Browser abweicht.
quelle: https://raw.githubusercontent.com/microsoft/playwright/main/docs/src/browsers.md
abruf: 2026-12-26
beleg: stark
fallstricke: Wer nur die eine Variante installiert (`--only-shell` oder `--no-shell`), muss die Konfiguration dazu passend halten (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-17
art: fallstrick
was: Chromium hat den automatischen Ausweich von WebGL auf die Software-Grafik SwiftShader abgekündigt: Ohne passende Grafikkarte soll das Anlegen des WebGL-Kontexts (Zeichen-Zugang) laut Doku bald fehlschlagen, außer mit dem Schalter `--enable-unsafe-swiftshader`.
wofuer: WebGL-Spiele, die auf CI-Rechnern ohne Grafikkarte getestet werden.
quelle: https://chromium.googlesource.com/chromium/src/+/main/docs/gpu/swiftshader.md
abruf: 2026-12-26
beleg: stark
fallstricke: Der Schalter senkt laut Doku die Sicherheit und ist nicht für fremde Inhalte gedacht; ein Test sollte prüfen, ob WebGL wirklich läuft (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-18
art: arbeitsweg
was: Vitest hat einen Browser-Modus, der Tests in einem echten Browser ausführt; für CI braucht er den Anbieter playwright oder webdriverio.
wofuer: Web-Spiele, deren Tests `window`, Zeichenfläche oder echte Ereignisse brauchen.
quelle: https://raw.githubusercontent.com/vitest-dev/vitest/main/docs/guide/browser/index.md
abruf: 2026-12-26
beleg: stark
fallstricke: Der voreingestellte Anbieter „preview“ ahmt Ereignisse nur nach und kann nicht ohne Fenster laufen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Wiedergabe und Determinismus

```spielwissen
kennung: SW-T04-04
art: arbeitsweg
was: Partie aus Startwert und Befehlen aufzeichnen, wieder abspielen und den Spielstand per Prüfsumme vergleichen.
wofuer: Fehlersuche und Regressionstest bei Spielen mit deterministischer Logik.
quelle: https://kindatechnical.com/game-development/automated-testing-for-games-unit-and-integration-tests | https://www.factorio.com/blog/post/fff-47
abruf: 2026-12-29
beleg: schwach
fallstricke: Eine konkrete Umsetzung ist an den jeweiligen Spielzustand gebunden; übertragbar ist nur der Weg.
erprobt_in: ein eigenes Spiel (nicht öffentlich)
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T04-19
art: arbeitsweg
was: Fester Zeitschritt: Die Simulation rechnet immer in gleich großen Schritten, ein Sammel-Konto nimmt die verstrichene Zeit auf, und die Anzeige mischt zwischen den letzten zwei Zuständen.
wofuer: Spiele mit Bewegung oder Physik, die unabhängig von der Bildrate gleich laufen sollen.
quelle: https://gafferongames.com/post/fix_your_timestep/ | https://raw.githubusercontent.com/godotengine/godot-docs/master/tutorials/physics/interpolation/physics_interpolation_introduction.rst
abruf: 2026-12-26
beleg: mittel
fallstricke: Braucht ein Schritt länger als die Zeit, die er abbildet, schaukelt sich der Rückstand auf („spiral of death“); die Schrittzahl oder Bildzeit begrenzen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-20
art: erkenntnis
was: Gleitkomma-Rechnung (Kommazahlen im Rechner) kann auf demselben Rechner mit demselben Programm wiederholbare Ergebnisse liefern, wenn auch der Ablauf selbst deterministisch (immer gleich) ist; über verschiedene Compiler oder Prozessoren gelingt das nicht von allein.
wofuer: Wiedergaben oder Mehrspieler, die nur Eingaben übertragen.
quelle: https://gafferongames.com/post/floating_point_determinism/ | https://box2d.org/posts/2024/08/determinism/
abruf: 2026-12-26
beleg: mittel
fallstricke: Laut Box2D-Bericht kann schon Rechnen auf mehreren Kernen die Wiederholbarkeit brechen; über Plattformen hinweg brechen aggressive Rechen-Optimierungen (fast-math), verschmolzene Befehle (FMA) und unterschiedliche Winkelfunktionen die Gleichheit; der Gaffer-Text ist von 2010.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-21
art: fallstrick
was: In JavaScript ist die Genauigkeit vieler `Math`-Funktionen der jeweiligen Umsetzung überlassen; Browser, Betriebssysteme und Prozessoren können verschiedene Ergebnisse liefern.
wofuer: Web-Spiele mit Wiedergabe oder Prüfsummen über verschiedene Geräte.
quelle: https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Math | https://tc39.es/ecma262/multipage/numbers-and-dates.html
abruf: 2026-12-26
beleg: stark
fallstricke: Ein grüner Wiedergabe-Test auf einem Rechner sagt nichts über andere Geräte (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-22
art: fallstrick
was: `Math.random()` lässt sich weder mit einem Startwert belegen noch zurücksetzen.
wofuer: Web-Spiele mit Wiedergabe, wiederholbaren Tests oder gleichen Zufallswelten.
quelle: https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Math/random
abruf: 2026-12-26
beleg: stark
fallstricke: Für Wiederholbarkeit einen eigenen Zufallsgeber mit Startwert verwenden (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-23
art: fallstrick
was: `requestAnimationFrame` wird in Hintergrund-Tabs meist angehalten und folgt sonst der Bildrate des Bildschirms.
wofuer: Web-Spiele, deren Spiellogik oder Tests am Bild-Takt hängen.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/Window/requestAnimationFrame
abruf: 2026-12-26
beleg: stark
fallstricke: Bewegung über den mitgegebenen Zeitstempel rechnen, nicht je Aufruf.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-24
art: fallstrick
was: Godot sagt ausdrücklich, dass seine Physik mit keiner der Physik-Engines deterministisch (gleiche Eingabe, gleiches Ergebnis) ist.
wofuer: Godot-Spiele, die Wiedergaben oder Gleichlauf auf Physik stützen wollen.
quelle: https://raw.githubusercontent.com/godotengine/godot-docs/master/tutorials/physics/physics_introduction.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Scheinbar gleiche Lagen können verschieden ausgehen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-25
art: fallstrick
was: Bei der Physik-Bibliothek Rapier widersprechen sich die Angaben: Die Webseite nennt die JavaScript-Fassung voll plattformübergreifend deterministisch, die Paketbeschreibung von `@dimforge/rapier2d` 0.21.0 garantiert das nur für die eigenen Pakete `-deterministic`.
wofuer: Web-Spiele mit Rapier und Wiedergabe oder Mehrspieler.
quelle: https://registry.npmjs.org/@dimforge%2Frapier2d | https://rapier.rs/docs/user_guides/javascript/determinism
abruf: 2026-12-26
beleg: stark
fallstricke: Auch dann gelten gleiche Version, gleiche Reihenfolge beim Anlegen und Entfernen der Körper; `Math.sin` und `Math.cos` für Startwerte können die Gleichheit zerstören.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-26
art: erkenntnis
was: OpenTTD (ein Aufbau-Spiel) nennt als typische Ursachen für auseinanderlaufende Spielstände: unvollständig gespeicherten oder geladenen Zustand, nicht erneuerte Zwischenspeicher, unbestimmte Reihenfolgen (etwa gleiche Sortierschlüssel) und Änderungen am Zustand an den Befehlen vorbei.
wofuer: Spiele mit Wiedergabe, Speicherstand-Fortsetzung oder Gleichlauf.
quelle: https://raw.githubusercontent.com/OpenTTD/OpenTTD/master/docs/desync.md
abruf: 2026-12-26
beleg: schwach
fallstricke: Die Liste stammt aus einem einzelnen Spiel; dass sie für andere Spiele nicht vollständig sein muss, ist eigener Schluss.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-27
art: arbeitsweg
was: Um eine Abweichung zu finden, den Spielzustand je Takt als Schlüssel-Wert-Liste mitschreiben, zwei Läufe vergleichen und nur die erste Abweichung untersuchen.
wofuer: Spiele, bei denen die Prüfsumme nur sagt, dass etwas abweicht, aber nicht wo.
quelle: https://www.riotgames.com/en/news/determinism-league-legends-fixing-divergences
abruf: 2026-12-26
beleg: schwach
fallstricke: Das Mitschreiben kostet laut Bericht viel Leistung und Speicher.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Bild-Vergleich

```spielwissen
kennung: SW-T04-28
art: arbeitsweg
was: `expect(page).toHaveScreenshot()` in Playwright legt beim ersten Lauf ein Referenzbild an, vergleicht spätere Läufe damit und erneuert es mit `--update-snapshots`.
wofuer: Browser-Spiele: Menüs, Anzeigen und feste Szenen gegen ungewollte Änderungen sichern.
quelle: https://raw.githubusercontent.com/microsoft/playwright/main/docs/src/test-snapshots-js.md
abruf: 2026-12-26
beleg: stark
fallstricke: Toleranz über `maxDiffPixels` und `threshold` (voreingestellt 0.2); Referenzbilder gelten je Browser und Betriebssystem.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-29
art: fallstrick
was: Bildschirmfotos hängen von Betriebssystem, Grafiktreiber, Schriften, Browser-Version und Fenster-Modus ab; für stabile Ergebnisse sollen Referenzbilder und Vergleich aus derselben Umgebung kommen.
wofuer: Jeder Bild-Vergleich, besonders wenn lokal erzeugt und in der CI geprüft wird.
quelle: https://raw.githubusercontent.com/microsoft/playwright/main/docs/src/test-snapshots-js.md | https://raw.githubusercontent.com/vitest-dev/vitest/main/docs/guide/browser/visual-regression-testing.md
abruf: 2026-12-26
beleg: stark
fallstricke: Selbst scheinbar gleiche Umgebungen können laut Vitest gelegentlich leicht abweichen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-30
art: arbeitsweg
was: Vitest vergleicht Bildschirmfotos mit `toMatchScreenshot`; Referenzen werden mit ins Repository gelegt und in derselben Umgebung erneuert, in der geprüft wird.
wofuer: Web-Spiele, die schon mit Vitest testen.
quelle: https://raw.githubusercontent.com/vitest-dev/vitest/main/docs/guide/browser/visual-regression-testing.md
abruf: 2026-12-26
beleg: stark
fallstricke: Es gibt keine voreingestellte Toleranz für abweichende Pixel; ein Bild-Test ersetzt keine Prüfung des Verhaltens.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-31
art: werkzeug
was: pixelmatch ist eine kleine JavaScript-Bibliothek (laut README ohne Abhängigkeiten), die zwei Bilder Pixel für Pixel vergleicht und Kantenglättung erkennt; Playwright nutzt sie für seine Bild-Vergleiche.
wofuer: Eigene Bild-Vergleiche, etwa von gerenderten Zeichenflächen.
version: 8.0.0
versionsdatum: 2026-10-06
lizenz: ISC
quelle: https://registry.npmjs.org/pixelmatch | https://raw.githubusercontent.com/mapbox/pixelmatch/main/README.md | https://raw.githubusercontent.com/microsoft/playwright/main/docs/src/test-snapshots-js.md
abruf: 2026-12-26
beleg: stark
fallstricke: Das Paket-Register führt für 8.0.0 dennoch die Abhängigkeit `pngjs`; die Bibliothek hat `threshold` 0.1 voreingestellt, Playwright dagegen 0.2; Werte nicht ungeprüft übertragen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-32
art: werkzeug
was: odiff ist ein natives (nicht in JavaScript geschriebenes) Werkzeug zum pixelweisen Bild-Vergleich mit einstellbarer Farb-Schwelle und wahlweisem Überspringen geglätteter Kanten.
wofuer: Viele oder große Bilder vergleichen.
version: 4.5.1
versionsdatum: 2026-12-08
lizenz: MIT
quelle: https://registry.npmjs.org/odiff-bin | https://raw.githubusercontent.com/dmtrKovalenko/odiff/main/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die Aussage „schnellstes Werkzeug“ ist Eigenwerbung und hier nicht nachgemessen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-33
art: erkenntnis
was: Unreals Screenshot-Vergleich arbeitet mit Toleranzstufen; voreingestellt ist „Low“, weil die zeitliche Kantenglättung jedes Pixel ständig leicht ändert.
wofuer: Unreal-Spiele und allgemein Grafik mit zeitlicher Glättung.
quelle: https://dev.epicgames.com/documentation/unreal-engine/screenshot-comparison-tool-in-unreal-engine
abruf: 2026-12-26
beleg: stark
fallstricke: Ein Vergleich ganz ohne Toleranz ist dort kaum stabil (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-34
art: fallstrick
was: Godot zeichnet im Modus `--headless` nichts; Tests, die auf das gerenderte Bild schauen, brauchen einen (virtuellen) Bildschirm, etwa `xvfb-run` unter Linux.
wofuer: Godot-Spiele mit Bild-Vergleich in der CI.
quelle: https://raw.githubusercontent.com/godot-gdunit-labs/gdUnit4/master/documentation/doc/_advanced_testing/cmd.md
abruf: 2026-12-26
beleg: stark
fallstricke: Solche Tests getrennt führen oder unter headless ausdrücklich überspringen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## CI auf eigenem Runner

```spielwissen
kennung: SW-T04-05
art: fallstrick
was: Der Prüf-Rechner prüft Node nicht von selbst: Richtet eine gemeinsame Aktion nur Python ein, verlässt sich ein Node-Projekt auf Node im PATH des Runners.
wofuer: Jedes Node-Spiel auf eigenem Runner.
quelle: https://github.com/actions/setup-node (trägt nur: ohne Versionsangabe gilt das Node aus dem PATH) | eigene Erfahrung, nicht öffentlich
abruf: 2026-12-29
beleg: schwach
fallstricke: Fehlt Node auf einem Runner, fällt das erst im Lauf auf.
erprobt_in: ein eigenes Spiel (nicht öffentlich)
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T04-35
art: fallstrick
was: Ein eigener Runner (Prüf-Rechner, den man selbst betreibt) ist nicht garantiert eine frische Wegwerf-Maschine und kann durch fremden Code dauerhaft übernommen werden; GitHub rät, ihn so gut wie nie für öffentliche Repositories zu nutzen.
wofuer: Jedes Spiel mit eigenem Prüf-Rechner, vor allem Heimrechner mit privaten Daten.
quelle: https://raw.githubusercontent.com/github/docs/main/content/actions/reference/security/secure-use.md
abruf: 2026-12-26
beleg: stark
fallstricke: Auch bei privaten Repositories kann, wer forken und einen Pull-Request öffnen darf, den Rechner angreifen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-36
art: fallstrick
was: Die Freigabe-Pflicht für Fork-Pull-Requests schützt den eigenen Runner nicht vollständig: Freigegebener Code läuft dort, und `pull_request_target`-Abläufe (sie laufen im Stand des Ziel-Zweigs) starten immer ohne Freigabe.
wofuer: Öffentliche Spiel-Repositories.
quelle: https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository
abruf: 2026-12-26
beleg: stark
fallstricke: Wird nur beim ersten Beitrag gefragt, reicht laut GitHub eine harmlose angenommene Korrektur, um danach ohne Freigabe zu laufen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-37
art: erkenntnis
was: `actions/checkout` räumt das Arbeitsverzeichnis standardmäßig mit `git clean -ffdx` auf; installierte Programme und Dateien außerhalb davon bleiben auf dem eigenen Runner stehen.
wofuer: Eigene Runner: erklärt, warum ein Lauf dort grün ist und auf frischem Rechner rot.
quelle: https://raw.githubusercontent.com/actions/checkout/main/README.md | https://raw.githubusercontent.com/github/docs/main/content/actions/reference/security/secure-use.md
abruf: 2026-12-26
beleg: stark
fallstricke: Der zweite Halbsatz ist ein eigener Schluss aus beiden Quellen; `clean: true` entfernt auch Zwischenstände wie installierte Pakete im Arbeitsverzeichnis.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-38
art: werkzeug
was: Das Runner-Programm von GitHub Actions führt die Prüfläufe auf dem eigenen Rechner aus und aktualisiert sich standardmäßig selbst.
wofuer: Jeder eigene Runner.
version: 2.339.1
versionsdatum: 2026-12-16
lizenz: MIT
quelle: https://github.com/actions/runner/releases/tag/v2.339.1 | https://raw.githubusercontent.com/github/docs/main/content/actions/reference/runners/self-hosted-runners.md | https://raw.githubusercontent.com/actions/runner/main/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Mit `--disableupdate` muss man neue Versionen selbst einspielen, auf github.com laut Doku-Quelltext innerhalb von 63 Tagen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-39
art: fallstrick
was: Abläufe mit Docker-Container-Aktionen oder Dienst-Containern laufen auf eigenem Runner nur unter Linux mit installiertem Docker.
wofuer: Windows-Heimrechner als Runner.
quelle: https://raw.githubusercontent.com/github/docs/main/content/actions/reference/runners/self-hosted-runners.md
abruf: 2026-12-26
beleg: stark
fallstricke: Vor der Wahl einer Aktion prüfen, ob sie ein Container ist (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-40
art: erkenntnis
was: Ein Auftrag für den eigenen Runner wird nach 24 Stunden in der Warteschlange abgebrochen; laufen darf er bis zu 5 Tage.
wofuer: Runner, die nicht dauernd eingeschaltet sind, und Läufe, die hängen bleiben können.
quelle: https://raw.githubusercontent.com/github/docs/main/content/actions/reference/limits.md
abruf: 2026-12-26
beleg: stark
fallstricke: Ein hängender Lauf kann den einzigen Runner lange belegen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-41
art: arbeitsweg
was: Playwright empfiehlt in der CI einen einzigen gleichzeitigen Test-Arbeiter (`workers: 1`) für stabile, wiederholbare Läufe; auf kräftigen eigenen Rechnern ist parallel möglich.
wofuer: Browser-Spiele in der CI.
quelle: https://raw.githubusercontent.com/microsoft/playwright/main/docs/src/ci.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die Doku warnt am Beispiel CircleCI: mehr Arbeiter als Rechenkerne führen zu unnötigen Zeitüberschreitungen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-42
art: fallstrick
was: Nutzt man das Playwright-Docker-Abbild, muss seine Version zur Playwright-Version des Projekts passen, sonst werden die Browser nicht gefunden.
wofuer: Browser-Spiele, die im Container testen.
quelle: https://raw.githubusercontent.com/microsoft/playwright/main/docs/src/docker.md
abruf: 2026-12-26
beleg: stark
fallstricke: Das Abbild ist nur zum Testen und Entwickeln gedacht; als Benutzer root ist die Browser-Abschottung (Sandbox) aus, für fremde Seiten rät die Doku zu einem eigenen Benutzer mit seccomp-Profil (Liste erlaubter Systemaufrufe).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-43
art: werkzeug
was: GameCI unity-test-runner führt Unity-Tests als GitHub-Aktion aus (auf Ubuntu-Runnern in einem Docker-Container); „All“ umfasst Play Mode und Edit Mode, „Standalone“ muss man ausdrücklich angeben.
wofuer: Unity-Spiele in GitHub Actions.
version: 4.4.1
versionsdatum: 2026-12-11
lizenz: MIT
quelle: https://github.com/game-ci/unity-test-runner/releases/tag/v4.4.1 | https://game.ci/docs/github/test-runner | https://raw.githubusercontent.com/game-ci/unity-test-runner/main/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Die Ergebnisdateien muss man als Artefakte (gespeicherte Lauf-Dateien) hochladen, um sie später abzurufen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-44
art: fallstrick
was: Alle Unity-Aktionen von GameCI brauchen eine aktivierte Unity-Lizenz; bei persönlicher oder Profi-Lizenz werden Lizenzdaten und Kontodaten als geheime Werte (Secrets) im Repository hinterlegt, bei eigenem Lizenz-Server dessen Adresse angegeben.
wofuer: Unity-Spiele, die erstmals eine CI aufsetzen.
quelle: https://game.ci/docs/github/activation
abruf: 2026-12-26
beleg: stark
fallstricke: Eine persönliche Lizenz belegt einen Platz; laut Doku nach dem Kopieren im Unity Hub abmelden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T04-45
art: arbeitsweg
was: GameCI hat eine eigene Anleitung für Windows-Rechner als eigene Runner: mehrere Runner je Maschine mit getrennten Arbeitsordnern, Betrieb als Windows-Dienst, und Unity Hub muss in der richtigen Windows-Sitzung (angemeldeter Benutzer) laufen, sonst scheitert die Lizenzierung still.
wofuer: Unity-Spiele mit eigenem Windows-Prüfrechner.
quelle: https://game.ci/docs/self-hosting/windows-runner-setup/ | https://game.ci/docs/github/test-runner
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Doku der Test-Aktion lassen sich Unity-Pakete (`packageMode`) nur auf Linux-Runnern testen, nicht auf Windows-Runnern.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

**Siehe auch:**

- Zeitmessung allein laufen lassen: auch Thema T16.
