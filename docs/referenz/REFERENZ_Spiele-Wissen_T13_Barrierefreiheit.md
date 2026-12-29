> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T13: Barrierefreiheit

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Richtlinien, Farbsehen, Untertitel, Bedienung.

**Suchbegriffe (2026-12-26):** `Game Accessibility Guidelines full list basic intermediate advanced` | `Xbox Accessibility Guidelines XAG version 3.2 text display contrast subtitles` | `European Accessibility Act video games scope Directive 2019/882 games excluded e-commerce` | `FCC CVAA video games advanced communications services waiver expired 2019 in-game chat accessibility` | `Accessible Games Initiative accessibility tags ESA launch 24 tags` | `Steam store accessibility features Steamworks documentation wizard 2025` | `Machado 2009 physiologically-based model simulation of color vision deficiency; color blindness simulation tools DaltonLens` | `color vision deficiency prevalence men women study meta-analysis 8% Northern European Birch 2012` | `BBC subtitle guidelines font size line length words per minute` | `photosensitive epilepsy analysis tool PEAT Trace Center games Harding test free tool IRIS EA` | `Godot 4.5 screen reader support AccessKit documentation` | `Unity screen reader support accessibility module AccessibilityHierarchy Unity 6 Windows macOS` | `Xbox Accessibility Guideline 107 input hold toggle remapping one-handed` | `prefers-reduced-motion MDN games motion sickness camera shake accessibility guideline` | `Unity platform screen reader support table accessibility module Windows Narrator macOS VoiceOver "6000.3" scripting AssistiveSupport` | `Trace PEAT user guide "not designed to analyze" videos or games Harding FPA` | `Unreal Engine color vision deficiency simulation console command Slate color deficiency correction documentation UMG accessibility` | `game accessibility playtest study players with disabilities research subtitles usage survey games 2024 percentage players turn on subtitles` | `video game subtitles reading speed empirical study eye tracking recommended words per minute in games`

Zugänglichkeit für möglichst viele Spieler.

## Richtlinien

```spielwissen
kennung: SW-T13-01
art: erkenntnis
was: Die Game Accessibility Guidelines sind eine Prüfliste für Spiele in drei Stufen (Basic, Intermediate, Advanced) und den Bereichen Motorik, Kognition, Sehen, Hören, Sprechen und Allgemein.
wofuer: Jedes Spiel: beim Planen die Basic-Punkte durchgehen, die laut Seite leicht umzusetzen sind, weit wirken und auf fast alle Spielmechaniken passen.
quelle: https://gameaccessibilityguidelines.com/full-list/
abruf: 2026-12-26
beleg: mittel
fallstricke: Eine freiwillige Sammlung von Studios, Fachleuten und Forschenden, keine Norm und kein Rechtsnachweis (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-02
art: erkenntnis
was: Die Xbox Accessibility Guidelines (XAG, Stand 3.2 vom 2023-06-08) geben je Thema Ziel, Prüffragen und Umsetzungs-Regeln, unter anderem zu Text, Kontrast, Untertiteln, Eingabe, Vorlese-Funktion, Zeitlimits und Blitzen.
wofuer: Jedes Spiel, auch außerhalb der Xbox, als ausführliches Nachschlagewerk mit Zahlenwerten.
quelle: https://docs.xbox.com/build/game-principles/accessibility/xbox-accessibility-guidelines | https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-101-text-display
abruf: 2026-12-26
beleg: stark
fallstricke: Vorgaben eines Plattform-Anbieters und laut Microsoft keine Konformitäts-Prüfliste. Die früheren Seiten auf learn.microsoft.com sind als Archiv gekennzeichnet; aktuell ist docs.xbox.com.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-03
art: erkenntnis
was: Die Web-Norm WCAG 2.2 (W3C-Empfehlung vom 2024-12-12) enthält prüfbare Kriterien mit Stufen A, AA und AAA, etwa zu Farbe, Kontrast, Tastatur, Zeigergesten und Blitzen.
wofuer: Browser-Spiele und Spiel-Webseiten, vor allem Menüs und Oberflächen.
quelle: https://www.w3.org/TR/WCAG22/
abruf: 2026-12-26
beleg: stark
fallstricke: WCAG ist für Web-Inhalte geschrieben; wie weit ein Spielfeld auf einer Zeichenfläche (Canvas) darunter fällt, ist eine eigene Bewertung (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-04
art: erkenntnis
was: Die Accessible Games Initiative der US-Branchenvereinigung ESA (angekündigt 2025-03-20) startete mit 24 Kennzeichen („Tags“) mit festen Kriterien, die Spieler vor dem Kauf auf Produktseiten sehen sollen.
wofuer: Jedes Spiel, das veröffentlicht wird: die Tag-Kriterien lassen sich früh als Zielliste nutzen (eigener Schluss).
quelle: https://www.theesa.com/entertainment-software-association-introduces-the-accessible-games-initiative-to-provide-players-with-information-about-accessibility-features-in-video-games/ | https://accessiblegames.com/accessibility-tags/
abruf: 2026-12-26
beleg: stark
fallstricke: Die Tags sagen, dass eine Funktion vorhanden ist; die teilnehmenden Firmen führen sie freiwillig und nach eigenem Zeitplan ein.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-05
art: erkenntnis
was: Microsoft führt zu den 24 ESA-Tags je die Angabe, wie ein Spiel darauf geprüft wird, und daneben 6 eigene Xbox-Tags (Stand 2.0.1 vom 2025-03-14).
wofuer: Wer eine Funktion als vorhanden ausweisen will und dafür ein Abnahme-Kriterium braucht.
quelle: https://docs.xbox.com/build/game-principles/accessibility/accessibility-feature-tags
abruf: 2026-12-26
beleg: stark
fallstricke: Gilt für die Kennzeichnung im Xbox-Store; andere Stores haben eigene Angaben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-06
art: arbeitsweg
was: Steam zeigt Barrierefreiheits-Funktionen auf der Store-Seite und in der Suche an; Entwickler geben sie im Assistenten „Accessibility Feature Wizard“ unter dem Reiter „Basic Info“ an, etwa Textgröße, Untertitel-Optionen, Farb-Alternativen, Kamera-Komfort oder Spielen ohne Zeitdruck.
wofuer: Spiele mit Steam-Veröffentlichung: die Liste früh lesen, weil jede Angabe eine gebaute Funktion braucht (eigener Schluss).
quelle: https://partner.steamgames.com/doc/accessibility_features
abruf: 2026-12-26
beleg: stark
fallstricke: Die Definitionen je Funktion gelten; Anforderungen und Liste kann Valve ändern (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-07
art: arbeitsweg
was: Die Accessible Player Experiences (APX) der Hilfsorganisation AbleGamers sind Entwurfs-Muster in zwei Gruppen: Zugang (etwa flexible Steuerung, klarer Text) und Herausforderung (etwa Rückgängig, Verlangsamen, Überspringen).
wofuer: Früh im Entwurf, um Hürden als wiederkehrende Muster zu erkennen.
quelle: https://accessible.games/accessible-player-experiences/
abruf: 2026-12-26
beleg: mittel
fallstricke: Muster, keine prüfbaren Grenzwerte (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-08
art: arbeitsweg
was: Die Game Accessibility Guidelines raten, Menschen mit Einschränkungen möglichst früh in die Spieltests aufzunehmen, weil Funde dann billig umzusetzen sind und Richtlinien nur eine allgemeine Grundlage geben.
wofuer: Jedes Spiel mit Spieltests.
quelle: https://gameaccessibilityguidelines.com/include-some-people-with-impairments-amongst-play-testing-participants/
abruf: 2026-12-26
beleg: mittel
fallstricke: Eine Richtlinien-Empfehlung, keine Messung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-09
art: erkenntnis
was: In einer Befragung von 230 Spielern mit Behinderung (Veröffentlichung 2018) waren Tastenbelegung (117 Nennungen) und Untertitel (108) die am häufigsten genutzten Software-Optionen.
wofuer: Reihenfolge festlegen, wenn nicht alles sofort geht.
quelle: https://arxiv.org/pdf/1805.11352
abruf: 2026-12-26
beleg: mittel
fallstricke: Befragte aus dem Spieler-Netz der Organisation AbleGamers (Selbstmeldung, ab 18 Jahren; Personen mit angegebener kognitiver Behinderung ausgeschlossen), nicht repräsentativ für alle Spieler.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-10
art: erkenntnis
was: Der Bericht der britischen Sehbehinderten-Organisation RNIB (2022) nennt aus der Entwickler-Befragung: 75 % bauten einige Barrierefreiheits-Funktionen ein, nur 15 % sahen sich ausreichend über Spieler mit Sehverlust informiert.
wofuer: Jedes Team: Wissen über Sehverlust nicht voraussetzen, sondern Betroffene fragen (eigener Schluss).
quelle: https://media.rnib.org.uk/documents/RNIB_Accessible_Gaming_Report_2022.pdf
abruf: 2026-12-26
beleg: mittel
fallstricke: Selbstauskunft der befragten Entwickler, Stand 2022.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-11
art: erkenntnis
was: In den USA müssen nach dem Gesetz CVAA seit 2019-01-01 (Ende der Ausnahme für Spiele) neue Spiele mit Kommunikation zwischen Spielern, etwa Text- oder Sprach-Chat, diese Kommunikation zugänglich machen, soweit das „erreichbar“ (mit zumutbarem Aufwand) ist.
wofuer: Mehrspieler-Spiele mit Chat, die in den USA angeboten werden; Rechts-Tiefe siehe T20.
quelle: https://www.kelleydrye.com/viewpoints/client-advisories/communications-accessibility-in-games-what-game-developers-need-to-know | https://www.gamedeveloper.com/business/fcc-issues-final-extension-for-video-game-cvaa-accessibility-waiver | https://www.law.cornell.edu/cfr/text/47/14.20
abruf: 2026-12-26
beleg: mittel
fallstricke: Die Kanzlei nennt auch Pflichten zu Aufzeichnungen und jährlicher Bestätigung; keine Rechtsberatung, im Einzelfall prüfen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-12
art: erkenntnis
was: Die EU-Richtlinie 2019/882 (European Accessibility Act, anzuwenden ab 2025-06-28) nennt Videospiele in ihrer Liste der erfassten Produkte und Dienste nicht, wohl aber Dienste des Online-Handels; Kleinstunternehmen (unter 10 Personen und höchstens 2 Mio. Euro Umsatz oder Bilanz), die Dienste erbringen, sind ausgenommen.
wofuer: Spiele mit eigenem Shop oder Verkauf an Verbraucher in der EU; Rechts-Tiefe siehe T20.
quelle: https://www.legislation.gov.uk/eudr/2019/882/data.htm
abruf: 2026-12-26
beleg: stark
fallstricke: Gelesen wurde der Richtlinien-Text in der angenommenen Fassung, nicht die nationalen Gesetze. Erfasst sind auch elektronische Kommunikationsdienste; ob Spiel-Chat, Shop, Launcher oder In-Game-Kauf darunter fallen, ist eine Rechtsfrage (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-13
art: fallstrick
was: Blitzen kann Anfälle auslösen: WCAG 2.2 verbietet mehr als drei Blitze je Sekunde, außer sie bleiben unter den Schwellen für allgemeines und rotes Blitzen; XAG 118 nennt als Fehlerfall etwa mehr als drei je Sekunde auf rund 20 % des Bildschirms oder mehr, dazu rotes Blitzen und große Streifenmuster.
wofuer: Jedes Spiel mit Effekten, Explosionen, Treffer-Blitzen oder Streifenmustern.
quelle: https://www.w3.org/TR/WCAG22/ | https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-118-photosensitivity | https://gameaccessibilityguidelines.com/avoid-flickering-images-and-repetitive-patterns/
abruf: 2026-12-26
beleg: stark
fallstricke: Die Flächen-Werte weichen ab: XAG rund 20 %, Game Accessibility Guidelines 25 % (Muster: 25 % bewegt, 40 % stehend); WCAG nennt als Flächen-Schwelle 25 % eines 10-Grad-Gesichtsfelds; dieses Feld nähert sie mit einem Rechteck von 341 x 256 Pixeln bei 1024 x 768 an. Eine Warnung allein erfüllt die Kriterien nicht (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-14
art: werkzeug
was: IRIS von Electronic Arts ist eine Bibliothek, die Videoaufnahmen auf Helligkeits-Blitze, rote Blitze und Streifenmuster untersucht und das Ergebnis je Einzelbild als CSV ausgibt; EA führt dazu ein eigenes Plugin für Unreal Engine 5.
wofuer: Aufgenommene Spielszenen automatisch auf Anfalls-Risiken prüfen, auch in einem Prüflauf (eigener Schluss).
version: 1.1.0
versionsdatum: 2024-04-21
lizenz: BSD-3-Clause
quelle: https://raw.githubusercontent.com/electronicarts/IRIS/main/README.md | https://api.github.com/repos/electronicarts/IRIS/releases/latest | https://api.github.com/repos/electronicarts/IRIS | https://github.com/electronicarts/IRIS-Unreal-Plugin
abruf: 2026-12-26
beleg: stark
fallstricke: Laut README kein Nachweis für gesetzliche oder sonstige Vorgaben; prüft nur die aufgenommenen Szenen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-15
art: werkzeug
was: PEAT (Photosensitive Epilepsy Analysis Tool) des Trace Center ist ein kostenloses Windows-Programm, das Web-Inhalte und Software auf anfallsträchtiges Blitzen prüft.
wofuer: Web-Inhalte und Software-Oberflächen (ob eine Spiel-Webseite unter das Verbot fällt, ist offen, eigener Schluss); NICHT für Spiele-Material, das gewerblich hergestellt wird.
version: 1.6
versionsdatum: 2016-10-19
lizenz: kostenlos; Auswerte-Kern proprietär, Prüfung von gewerblich hergestelltem Spiele-Material untersagt
quelle: https://trace.umd.edu/peat/ | https://trace.umd.edu/peat-release-notes/
abruf: 2026-12-26
beleg: stark
fallstricke: Die Nutzungsbedingungen verbieten die Prüfung von gewerblich für Fernsehen, Film, Heimunterhaltung oder Spiele hergestelltem Material; dafür verweisen sie auf die kostenpflichtige Harding-Software. Die Version ist laut Anbieter veraltet bei Video-Formaten.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Farbsehen

```spielwissen
kennung: SW-T13-16
art: erkenntnis
was: Angeborene Rot-Grün-Sehschwäche haben laut einer Übersichtsarbeit etwa 8 % der Männer und 0,4 % der Frauen europäischer Abstammung; bei Männern chinesischer und japanischer Herkunft sind es 4 bis 6,5 %.
wofuer: Jedes Spiel, das Information über Farben zeigt (Teams, Seltenheit, Zustände).
quelle: https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id=22472762&rettype=abstract&retmode=text
abruf: 2026-12-26
beleg: stark
fallstricke: Nur Rot-Grün und angeboren; die Werte hängen von der Bevölkerungsgruppe ab (Birch 2012).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-17
art: fallstrick
was: Information darf nicht allein an der Farbe hängen: XAG 103 und WCAG 1.4.1 verlangen ein zweites Merkmal wie Form, Muster, Symbol oder Text.
wofuer: Jedes Spiel; besonders Freund/Feind, Warnungen, Seltenheits-Stufen.
quelle: https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-103-additional-cues | https://www.w3.org/TR/WCAG22/ | https://gameaccessibilityguidelines.com/ensure-no-essential-information-is-conveyed-by-a-fixed-colour-alone/
abruf: 2026-12-26
beleg: stark
fallstricke: XAG 103 verlangt zusätzlich: Ist Farbe das Hauptmittel, sollen Spieler die Farben über Vorgaben oder frei einstellen können.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-18
art: erkenntnis
was: XAG 102 nennt als Mindest-Kontrast 4,5:1 für normalen Text, 3:1 für großen und inaktiven Text und 7:1 in einem Hochkontrast-Modus; WCAG 2.2 verlangt 4,5:1 (großer Text 3:1) und 3:1 für Bedienelemente und nötige Grafiken.
wofuer: Menüs, Anzeigen im Spielbild (HUD), Untertitel.
quelle: https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-102-contrast | https://www.w3.org/TR/WCAG22/
abruf: 2026-12-26
beleg: stark
fallstricke: Über unruhigem Hintergrund misst man laut XAG gegen die kontrastärmste Stelle. WCAG nimmt inaktive Elemente und reine Zierde aus, XAG verlangt auch für inaktiven Text 3:1.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-19
art: erkenntnis
was: Das Modell von Machado, Oliveira und Fernandes (2009) simuliert normales Farbsehen, abgeschwächte Sehschwäche (anomale Trichromasie) und vollständige (Dichromasie) einheitlich.
wofuer: Eigene Simulations- oder Prüf-Filter mit einstellbarer Stärke.
quelle: https://www.inf.ufrgs.br/~oliveira/pubs_files/CVD_Simulation/CVD_Simulation.html | https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id=19834201&rettype=abstract&retmode=text
abruf: 2026-12-26
beleg: stark
fallstricke: In der Konferenzfassung sind die Gleichungen 17 und 18 falsch gedruckt; die Autoren führen die Korrektur auf ihrer Seite.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-20
art: fallstrick
was: Viele Farbsehschwäche-Simulatoren sind ungenau, auch der verbreitete Coblis hat laut einer Code-Durchsicht fragliche Genauigkeit; die Durchsicht rät bei Tritanopie (Blau-Gelb) zu Brettel 1997, bei Rot-Grün zu Viénot 1999, Brettel 1997 oder Machado 2009.
wofuer: Vor der Wahl eines Simulators oder Filters.
quelle: https://daltonlens.org/opensource-cvd-simulation/
abruf: 2026-12-26
beleg: schwach
fallstricke: Einzelne Quelle von 2021; auch die guten Modelle sind laut ihr Näherungen an einen Durchschnitts-Betrachter.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-21
art: werkzeug
was: daltonlens (Python) simuliert Farbsehschwächen nach Viénot 1999, Brettel 1997 oder Machado 2009 und erzeugt Ishihara-artige Testbilder.
wofuer: Bildschirmfotos in einem Skript oder Prüflauf umrechnen.
version: 0.1.5
versionsdatum: 2021-11-22
lizenz: MIT
quelle: https://pypi.org/pypi/daltonlens/json
abruf: 2026-12-26
beleg: stark
fallstricke: Seit 2021 keine neue Version im Register.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-22
art: werkzeug
was: Color Oracle legt einen Farbsehschwäche-Filter über den ganzen Bildschirm, unabhängig vom laufenden Programm (Windows, macOS, Linux).
wofuer: Jede Engine: das laufende Spiel oder Entwürfe sofort prüfen.
version: 1.3.0
versionsdatum: 2018-05-05
lizenz: MIT
quelle: https://colororacle.org/ | https://api.github.com/repos/nvkelso/color-oracle-java/releases/latest | https://api.github.com/repos/nvkelso/color-oracle-java
abruf: 2026-12-26
beleg: stark
fallstricke: Windows und Linux brauchen Java 6 oder neuer; letzte Version von 2018.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-23
art: arbeitsweg
was: Chrome DevTools kann Protanopie, Deuteranopie, Tritanopie, Achromatopsie (keine Farben) und unscharfes Sehen nachstellen; Puppeteer bietet dafür `page.emulateVisionDeficiency(type)`.
wofuer: Browser-Spiele: auch für automatische Bildschirmfotos.
quelle: https://developer.chrome.com/docs/chromium/cvd
abruf: 2026-12-26
beleg: stark
fallstricke: Eine Simulation ersetzt keine Rückmeldung von Betroffenen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-24
art: arbeitsweg
was: Firefox hat in den Entwickler-Werkzeugen (Accessibility Inspector) eine Simulation für Protanopie, Deuteranopie, Tritanopie, Achromatopsie (keine Farben) und Kontrast-Verlust.
wofuer: Browser-Spiele: Gegenprobe in einem zweiten Browser.
quelle: https://source.firefox.dev/docs/devtools-user/accessibility_inspector/simulation/index.html
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Doku abhängig von WebRender, das nicht auf allen Plattformen von Haus aus aktiv ist.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-25
art: erkenntnis
was: Unreal Engine kennt die Typen Deuteranope, Protanope und Tritanope (`EColorVisionDeficiency`), und die Game Accessibility Guidelines nennen einen eingebauten Simulator.
wofuer: Unreal-Spiele.
quelle: https://dev.epicgames.com/documentation/en-us/unreal-engine/API/Runtime/SlateCore/EColorVisionDeficiency | https://gameaccessibilityguidelines.com/ensure-no-essential-information-is-conveyed-by-a-fixed-colour-alone/
abruf: 2026-12-26
beleg: mittel
fallstricke: Die Bedienung des Simulators und eine Korrektur-Funktion wurden hier nicht an der Doku geprüft.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Untertitel

```spielwissen
kennung: SW-T13-26
art: arbeitsweg
was: Laut XAG 104 gibt es Untertitel für alle gesprochenen Inhalte, mit Sprecher-Name beim Sprecherwechsel, und Beschreibungen („Captions“) für wichtige Geräusche, die nicht schon sichtbar sind, bei Bedarf mit Richtungs-Angabe.
wofuer: Jedes Spiel mit Sprache oder wichtigen Geräuschen.
quelle: https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-104-subtitles-captions | https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-103-additional-cues
abruf: 2026-12-26
beleg: stark
fallstricke: Farbe zur Sprecher-Unterscheidung nur zusammen mit einem weiteren Mittel wie Text.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-27
art: arbeitsweg
was: Untertitel sollen an sein, bevor der erste Ton läuft, oder vorher einstellbar, über eine gut auffindbare Einstellung schaltbar, und die Arten (Dialog, Nebenfiguren, Geräusche) getrennt schaltbar sein.
wofuer: Spiele mit Intro-Film oder Sprache gleich beim Start.
quelle: https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-104-subtitles-captions | https://gameaccessibilityguidelines.com/full-list/
abruf: 2026-12-26
beleg: stark
fallstricke: XAG 104 rät außerdem, möglichst die Untertitel-Einstellungen der Plattform als Vorgabe zu übernehmen und im Spiel übersteuerbar zu lassen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-28
art: erkenntnis
was: XAG 104 nennt für Untertitel: höchstens 40 Zeichen je Zeile und zwei Zeilen (drei als Ausnahme), Groß-Klein-Schreibung, eine serifenlose Schrift zur Wahl, wählbarer Hintergrund mit Deckkraft von 0 bis 100 % und Größe mindestens bis 200 % des Mindestmaßes.
wofuer: Gestaltung der Untertitel-Anzeige und ihrer Einstellungen.
quelle: https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-104-subtitles-captions
abruf: 2026-12-26
beleg: stark
fallstricke: XAG rät außerdem zu einer Vorschau in den Einstellungen und dazu, wichtige Anzeigen auch bei größter Schrift nicht zu verdecken.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-29
art: fallstrick
was: Die Mindest-Schriftgrößen widersprechen sich: XAG 101 nennt bei 1080p 26 px (Konsole) und 18 px (PC, VR) für Text allgemein, die Game Accessibility Guidelines für Untertitel mindestens 46 px bei 1080p, als Vorgabe oder einstellbar.
wofuer: Jedes Spiel: Zielgerät und Sitzabstand festlegen und die Untertitel am echten Gerät lesen (eigener Schluss).
quelle: https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-101-text-display | https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-104-subtitles-captions | https://gameaccessibilityguidelines.com/if-any-subtitles-captions-are-used-present-them-in-a-clear-easy-to-read-way/
abruf: 2026-12-26
beleg: stark
fallstricke: XAG 104 empfiehlt für schnell wechselnden Text größere Vorgaben als das Minimum; die Pixel sind bei XAG als Schrift-Höhe samt Ober- und Unterlängen definiert.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-30
art: erkenntnis
was: XAG 101 verlangt Text-Skalierung bis 200 % ohne Verlust, eine serifenlose Schrift zur Wahl und Schriften mit vollständigem Zeichensatz für alle unterstützten Sprachen.
wofuer: Alle Spiele mit Menü- und Dialog-Text; Übersetzung siehe T12.
quelle: https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-101-text-display
abruf: 2026-12-26
beleg: stark
fallstricke: Waagrechtes und senkrechtes Scrollen zugleich im selben Fenster soll dabei vermieden werden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-31
art: erkenntnis
was: Die Untertitel-Richtlinie der BBC (Fernsehen und Online-Video) nennt 160 bis 180 Wörter je Minute (etwa 0,33 bis 0,375 s je Wort), online höchstens 68 % der Bildbreite bei 16:9 und in der Regel zwei Zeilen.
wofuer: Ausgangswert für Zwischensequenzen und vertonte Dialoge.
quelle: https://www.bbc.co.uk/accessibility/forproducts/guides/subtitles/
abruf: 2026-12-26
beleg: stark
fallstricke: Für Fernsehen und Online-Video auf Englisch geschrieben, nicht für Spiele; Zuschauer ziehen laut BBC wortgetreue Untertitel vor, das Tempo kann dafür an die Sendung angepasst werden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-32
art: erkenntnis
was: Eine kleine explorative Studie mit Fragebogen und Blickverfolgung (Mangiron 2016) geht davon aus, dass Untertitel-Praxis in Spielen wenig erforscht ist und die Standards aus Fernsehen, DVD und Kino dort nicht angewandt werden.
wofuer: Spiele mit Untertiteln: eigene Lese-Probe einplanen, statt TV-Werte ungeprüft zu übernehmen (eigener Schluss).
quelle: https://ddd.uab.cat/pub/artpub/2016/274531/translator_a2016v22n1p72.pdf
abruf: 2026-12-26
beleg: mittel
fallstricke: Stand 2016; kleine Stichprobe (12 hörende, 13 gehörlose Teilnehmer), überwiegend Studierende. Die Aussage zum Forschungsstand steht als Ausgangslage in der Studie, sie ist nicht ihr Messergebnis.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-33
art: arbeitsweg
was: Wo Text zeitlich begrenzt stehen bleibt (Dialog, Tutorial-Fenster, Chat), soll laut XAG 116 die Dauer mindestens auf das Zehnfache der Vorgabe einstellbar oder abschaltbar sein.
wofuer: Spiele mit selbst ablaufenden Dialogen oder Hinweisen.
quelle: https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-116-time-limits | https://gameaccessibilityguidelines.com/full-list/
abruf: 2026-12-26
beleg: stark
fallstricke: Die Game Accessibility Guidelines nennen als Basic-Punkt das Weiterblättern im eigenen Tempo.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Bedienung

```spielwissen
kennung: SW-T13-34
art: arbeitsweg
was: Spieler sollen die ganze Steuerung im Spiel selbst neu belegen können, auch Achsen einzeln umkehren; Hinweise und Tutorials zeigen dann die neue Belegung.
wofuer: Jedes Spiel; die Technik der Umbelegung steht in T10.
quelle: https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-107-input | https://gameaccessibilityguidelines.com/allow-controls-to-be-remapped-reconfigured/
abruf: 2026-12-26
beleg: stark
fallstricke: XAG verlangt das unabhängig von der Umbelegung der Plattform.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-35
art: fallstrick
was: Gedrückt-Halten, schnelles Hämmern, Zeitfenster-Eingaben (Quick-Time-Events) und gleichzeitige Tasten schließen Spieler aus; nötig sind eine Alternative wie Umschalten (einmal drücken an, nochmal aus) oder das Überspringen.
wofuer: Actionspiele und jedes Spiel mit Sprinten, Zielen, Laden oder Bestätigen durch Halten.
quelle: https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-107-input | https://gameaccessibilityguidelines.com/avoid-provide-alternatives-to-requiring-buttons-to-be-held-down/
abruf: 2026-12-26
beleg: stark
fallstricke: Die Game Accessibility Guidelines raten, Halten oder Umschalten zur Wahl zu stellen; Umschalten ist laut ihnen etwas langsamer. Umbelegen allein beseitigt das Halten nicht (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-36
art: arbeitsweg
was: Alle Menüs und Bedienelemente sollen allein mit digitalen Eingaben (einzelne Tasten, Steuerkreuz) und mit demselben Gerät wie das Spiel bedienbar sein.
wofuer: Spiele mit Maus- oder Stick-Menüs.
quelle: https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-107-input | https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-112-ui-navigation | https://gameaccessibilityguidelines.com/full-list/
abruf: 2026-12-26
beleg: stark
fallstricke: WCAG 2.1.1 verlangt für Web-Inhalte entsprechend Bedienung per Tastatur ohne Zeitvorgaben je Tastendruck (ausgenommen Funktionen, die vom Bewegungsweg abhängen).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-37
art: arbeitsweg
was: Für Zeiger und Touch gilt: Ziehen und Mehrfinger- oder Wisch-Gesten brauchen eine Alternative mit einem einzelnen Zeiger ohne Zieh- oder Wischweg (etwa Antippen), Aktionen sollen in der Regel erst beim Loslassen auslösen oder sich abbrechen oder rückgängig machen lassen, und Ziele sind nach WCAG 2.5.8 mindestens 24 x 24 CSS-Pixel groß (mit Ausnahmen, etwa genug Abstand).
wofuer: Browser-, Maus- und Touch-Spiele.
quelle: https://www.w3.org/TR/WCAG22/ | https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-107-input
abruf: 2026-12-26
beleg: stark
fallstricke: WCAG nimmt Fälle aus, in denen Geste, Ziehen oder Auslösen beim Drücken wesentlich ist; XAG 107 nennt für Letzteres Klaviertasten und Waffenfeuer.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-38
art: arbeitsweg
was: Eine einstellbare Spielgeschwindigkeit hilft bei Problemen mit genauem Timing und mit langsamerer Verarbeitung.
wofuer: Einzelspieler-Spiele mit Zeitdruck.
quelle: https://gameaccessibilityguidelines.com/include-an-option-to-adjust-the-game-speed/ | https://gameaccessibilityguidelines.com/full-list/
abruf: 2026-12-26
beleg: mittel
fallstricke: In Mehrspieler-Spielen meist nicht möglich (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-39
art: arbeitsweg
was: Zum Schutz vor Übelkeit sollen Kamera-Wackeln, Kopf- und Waffen-Schaukeln und Bewegungsunschärfe vermeidbar oder abschaltbar und Sichtfeld sowie Kamera-Empfindlichkeit einstellbar sein.
wofuer: 3D-Spiele und jedes Spiel mit Bildschirm-Effekten.
quelle: https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-117-visual-distractions-motion | https://gameaccessibilityguidelines.com/avoid-vr-simulation-sickness-triggers/
abruf: 2026-12-26
beleg: stark
fallstricke: Bei wiederholten Hin-und-her- oder Auf-und-ab-Bewegungen nimmt XAG jene aus, die zum Kern des Spiels gehören.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-40
art: arbeitsweg
was: Browser melden über die CSS-Abfrage `prefers-reduced-motion`, dass der Nutzer am System weniger Bewegung wünscht; Chrome DevTools kann das nachstellen.
wofuer: Browser-Spiele: Wackeln, Zoom und Parallax daran koppeln, bei Canvas-Zeichnung per Abfrage im Skript (eigener Schluss).
quelle: https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/At-rules/@media/prefers-reduced-motion | https://developer.chrome.com/docs/devtools/rendering/emulate-css
abruf: 2026-12-26
beleg: stark
fallstricke: Die Einstellung ersetzt keinen Schalter im Spiel für Nutzer, die ihr System nicht umstellen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-41
art: fallstrick
was: Was auf eine Canvas-Fläche gezeichnet wird, ist für Vorlese-Programme nicht sichtbar wie gewöhnliches HTML; wichtige Inhalte brauchen ein zugängliches Gegenstück im Markup.
wofuer: Browser-Spiele, die Menüs oder Text auf Canvas zeichnen.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/Canvas_API
abruf: 2026-12-26
beleg: stark
fallstricke: Menüs in HTML statt Canvas zu bauen vermeidet das Problem für die Menüs (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-42
art: arbeitsweg
was: Laut XAG 106 sollen Menüs, Anzeigen und Zustandswechsel vorgelesen werden (Vorlese-Funktion der Plattform oder Sprachausgabe), mit Name, Art und Zustand des Bedienelements.
wofuer: Spiele, die blinde oder leseschwache Spieler erreichen wollen; früh planen, weil die Oberfläche Namen und Reihenfolge braucht (eigener Schluss).
quelle: https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-106-screen-narration | https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-112-ui-navigation
abruf: 2026-12-26
beleg: stark
fallstricke: Laut XAG 112 soll der Weg zu den Barrierefreiheits-Einstellungen ab dem ersten Start selbst zugänglich sein; als eine Möglichkeit nennt sie, Vorlesen und Untertitel von Haus aus einzuschalten und nach den Plattform-Einstellungen abzuschalten.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-43
art: werkzeug
was: Godot bringt seit 4.5 Unterstützung für Vorlese-Programme bei Control-Knoten (Oberfläche) über AccessKit mit und kann abfragen, ob Vorlese-Programm aktiv, höherer Kontrast oder weniger Animation gewünscht ist.
wofuer: Godot-Spiele mit Menüs.
version: 4.8-stable
versionsdatum: 2026-12-10
lizenz: MIT
quelle: https://godotengine.org/releases/4.5/ | https://docs.godotengine.org/en/stable/classes/class_displayserver.html | https://api.github.com/repos/godotengine/godot/releases/latest | https://raw.githubusercontent.com/godotengine/godot/4.8-stable/LICENSE.txt
abruf: 2026-12-26
beleg: stark
fallstricke: Die 4.5-Ankündigung nennt die Funktion experimentell; die Abfrage für weniger Animation gibt es laut Doku nur unter Android, macOS und Windows und liefert -1, wenn der Zustand unbekannt ist.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-44
art: werkzeug
was: AccessKit ist eine Bibliothek, über die eigene Oberflächen den Barrierefreiheits-Schnittstellen der Systeme (Windows, macOS, Linux, Android, iOS) Inhalte melden; laut Projekt auch für Oberflächen geeignet, die je Bild neu aufgebaut werden, sofern jedes Element eine stabile Kennung hat.
wofuer: Eigene Engines oder Oberflächen ohne System-Bedienelemente, vor allem in Rust.
version: 0.25.2
versionsdatum: 2026-10-25
lizenz: MIT OR Apache-2.0
quelle: https://raw.githubusercontent.com/AccessKit/accesskit/main/README.md | https://crates.io/api/v1/crates/accesskit
abruf: 2026-12-26
beleg: stark
fallstricke: Laut README decken die Plattform-Anbindungen noch nicht alle Arten von Elementen und Eigenschaften ab.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-45
art: erkenntnis
was: Unitys Accessibility-Modul (Doku 6000.7) unterstützt TalkBack, VoiceOver (iOS, macOS) und Windows-Narrator; die Oberfläche wird dafür als eigene Knoten-Hierarchie beschrieben, GameObjects erkennt das Vorlese-Programm nicht.
wofuer: Unity-Spiele mit Menüs.
quelle: https://docs.unity.com/en-us/engine/6000.7/manual/accessibility/module-intro | https://docs.unity.com/en-us/engine/6000.7/manual/accessibility/screen-readers-get-started
abruf: 2026-12-26
beleg: stark
fallstricke: Andere Vorlese-Programme führt die Tabelle nicht; ab welcher Version Desktop unterstützt wird, wurde hier nicht an der Doku geprüft.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-46
art: erkenntnis
was: Unreal Engine hat eine als experimentell gekennzeichnete Unterstützung für Vorlese-Programme (Windows, VoiceOver auf iOS) für gängige UMG-Oberflächen-Bausteine; sie wird mit `Accessibility.Enable=1` eingeschaltet.
wofuer: Unreal-Spiele mit Menüs.
quelle: https://dev.epicgames.com/documentation/en-us/unreal-engine/supporting-screen-readers-in-unreal-engine
abruf: 2026-12-26
beleg: stark
fallstricke: Die Doku rät zur Vorsicht beim Ausliefern; eigene Bausteine brauchen C++-Ergänzungen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T13-47
art: arbeitsweg
was: Unumkehrbare Aktionen (Kauf, Verkauf, Überschreiben eines Spielstands) sollen sich prüfen, bestätigen oder zurücknehmen lassen, ohne dass Halten die einzige Bestätigung ist.
wofuer: Spiele mit Inventar, Käufen oder Speicherständen.
quelle: https://docs.xbox.com/build/game-principles/accessibility/xag-deep-dives/xag-115-error-messages
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```
