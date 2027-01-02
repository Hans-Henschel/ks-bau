# REFERENZ — Spiele-Wissen: Werkzeuge, Arbeitswege und Fallstricke

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

## Zweck

Eine breite Nachschlage-Sammlung für Spiele-Projekte, die neben Recherche und Ideen steht, weil am Anfang eines Spiels schnell etwas übersehen wird. Sie ist ein **Angebot, keine Pflicht**: Kein Spiel muss einen Eintrag übernehmen. Sie enthält Wissen, keinen Spiel-Code, keine vorgefertigte Schicht und keine Entwurfs-Entscheidungen (Mechanik, Spielfluss, Wirtschaft, Stil), und sie wählt keine Engine für ein Spiel.

## Nutzung

- **Basis-Abgleich:** Beim Start eines Spiels wird die Sammlung neben dem Spiel-Plan gelesen: was passt, was der Plan übersieht, welche Spielprobe zuerst kommt. Übernommen, verworfen und ergänzt wird sichtbar.
- **Nachschlagen:** Über die Themenkarte; jede Datei lässt sich einzeln lesen. Einträge werden mit ihrer Kennung (`SW-Txx-nn`) zitiert.

## Themenkarte

Spalte „Einträge / Lücken“: belegte Einträge / Lücken-Einträge (`art: luecke`). „offen“ heißt, das Thema ist noch nicht recherchiert. Jedes Unterthema ist abgedeckt.

| Nr | Thema | Unterthemen | Einträge / Lücken |
|---|---|---|---|
| T01 | [Engines und Frameworks](REFERENZ_Spiele-Wissen_T01_Engines.md) | Web 2D, Web 3D, native Engines, Fantasy-Konsolen und Mini-Engines, Auswahl-Kriterien | 52 / 1 |
| T02 | [Prototyp- und Minispiel-Weg](REFERENZ_Spiele-Wissen_T02_Prototyp.md) | Starter-Vorlagen, Game-Jam-Praxis, Pilot vor Vollbau, Wegwerf-Regeln | 33 / 1 |
| T03 | [Projekt-Gerüst, Bau und Export](REFERENZ_Spiele-Wissen_T03_Build.md) | Build-Werkzeuge, Ausgabe für Web, Desktop-Hüllen, Mobil, Konsolen | 56 / 1 |
| T04 | [Tests und Prüftore](REFERENZ_Spiele-Wissen_T04_Tests.md) | Einheits-Tests, Browser-Tests, Wiedergabe und Determinismus, Bild-Vergleich, CI auf eigenem Runner | 45 / 0 |
| T05 | [Grafik und Physik](REFERENZ_Spiele-Wissen_T05_Grafik-Physik.md) | Renderer, Shader und Effekte, Physik-Bibliotheken, 2D-Kollision | 54 / 0 |
| T06 | [Asset-Pipeline 3D](REFERENZ_Spiele-Wissen_T06_Assets-3D.md) | Formate, Prüfer, Optimierung, Import in Engines | 37 / 0 |
| T07 | [Asset-Pipeline 2D und Animation](REFERENZ_Spiele-Wissen_T07_Assets-2D.md) | Sprites, Atlanten, Skelett-Animation, Kachel-Karten | 42 / 0 |
| T08 | [Ton](REFERENZ_Spiele-Wissen_T08_Ton.md) | Musik, Effekte, Ton-Middleware, Formate | 35 / 2 |
| T09 | [KI-erzeugte Assets](REFERENZ_Spiele-Wissen_T09_KI-Assets.md) | Bild, 3D, Ton, Stil-Drift, Herkunft und Protokoll je Asset | 41 / 1 |
| T10 | [Eingabe](REFERENZ_Spiele-Wissen_T10_Eingabe.md) | Tastatur und Maus, Controller, Touch, Umbelegung | 53 / 0 |
| T11 | [Speichern und Einstellungen](REFERENZ_Spiele-Wissen_T11_Speichern.md) | Spielstand-Formate, Versionierung von Spielständen, Einstellungs-Muster | 60 / 2 |
| T12 | [Sprachen und Text](REFERENZ_Spiele-Wissen_T12_Sprachen.md) | Lokalisierung, Schriften, Text-Werkzeuge | 65 / 1 |
| T13 | [Barrierefreiheit](REFERENZ_Spiele-Wissen_T13_Barrierefreiheit.md) | Richtlinien, Farbsehen, Untertitel, Bedienung | 47 / 0 |
| T14 | [Mehrspieler und Netz](REFERENZ_Spiele-Wissen_T14_Netz.md) | Netzmodelle, Dienste, Synchronität | 54 / 0 |
| T15 | [KI im Spiel](REFERENZ_Spiele-Wissen_T15_KI-im-Spiel.md) | Gegner-Logik, Wegfindung, Modelle im Spiel (etwa im Browser) | 55 / 0 |
| T16 | [Leistung und Messung](REFERENZ_Spiele-Wissen_T16_Leistung.md) | Profiler, feste Messaufbauten, Telemetrie | 59 / 1 |
| T17 | [Arbeiten mit KI-Helfern](REFERENZ_Spiele-Wissen_T17_KI-Helfer.md) | Grenzen von Agenten, kurze Schleifen, Prüfbarkeit | 30 / 0 |
| T18 | [Phasen und Umfang](REFERENZ_Spiele-Wissen_T18_Phasen.md) | Prototyp, Vertical Slice, Fertig-Kriterien, Streichen | 39 / 1 |
| T19 | [Veröffentlichung und Stores](REFERENZ_Spiele-Wissen_T19_Stores.md) | Steam, itch.io, Web-Portale, Store-Seite, Demo | 59 / 0 |
| T20 | [Lizenzen und Recht](REFERENZ_Spiele-Wissen_T20_Recht.md) | Engine-Lizenzen, Asset-Lizenzen, KI-Offenlegung, Urheberrecht | 59 / 0 |
| T21 | [Versions-Pflege](REFERENZ_Spiele-Wissen_T21_Versionen.md) | Pins, Lockfiles, Update-Werkzeuge, Lebensende von Versionen | 27 / 0 |
| T22 | [Fallstricke und Rückblicke](REFERENZ_Spiele-Wissen_T22_Fallstricke.md) | Post-Mortems, wiederkehrende Fehler, Zahlen ohne Primärquelle | 42 / 0 |

## Eintrags-Form

Jeder Eintrag ist ein Code-Zaun mit der Info-Zeichenkette `spielwissen` und `feld: wert`-Zeilen. Die Feldnamen sind ein Form-Vertrag: Spätere Läufe lesen sie maschinell, vor einer Änderung die Leser suchen.

```text
kennung: SW-T04-01
art: werkzeug | erkenntnis | fallstrick | arbeitsweg | luecke
was: <ein Satz>
wofuer: <wann nützlich, für welche Art Spiel>
version: <nur bei werkzeug; Versionsnummer>
versionsdatum: <JJJJ-MM-TT der Version>
lizenz: <nur bei werkzeug>
quelle: <https-Adresse> (<Notiz>) | eigene Erfahrung, nicht öffentlich
abruf: <JJJJ-MM-TT>
beleg: stark | mittel | schwach
fallstricke: <Satz oder „keine bekannt“>
erprobt_in: nicht erprobt | ein eigenes Spiel (nicht öffentlich) | <Name> (<https-Adresse>)
geprueft: <JJJJ-MM-TT, letzter Abgleich mit der Quelle>
```

- `beleg`: **stark** = Studie, Messung, offizielle Doku (hier auch: direkt am Code oder Paket-Register gelesen); **mittel** = mehrere unabhängige Praxisberichte; **schwach** = Einzelbericht, Anbieter, eigener Schluss. Trägt keine öffentliche Quelle die Aussage, ist `beleg` höchstens `schwach`.
- `quelle`: Teile sind durch ` | ` oder ` ; ` getrennt; jeder Teil ist eine Adresse mit höchstens einer Klammer-Notiz oder lautet genau `eigene Erfahrung, nicht öffentlich`.
- `art: luecke` nennt statt Inhalt die Suchbegriffe wörtlich: „gesucht mit ⟨…⟩, nichts gefunden“.
- Kein Eintrag ohne `quelle` und `abruf`; Zeitangaben ohne Messung tragen ⚠ BAUCH (geschätzt, nicht gemessen).
- Wo eine Quelle einen Wert nicht hergibt, steht „nicht erhoben“ oder „nicht angegeben“.

## Aufnahme-Kriterium

Ein Fund wandert in die Sammlung, wenn alle vier Fragen mit ja beantwortet sind:

1. **Entwurfsfrei:** Stimmt der Satz auch für ein Spiel einer anderen Gattung? Er sagt nichts über Mechanik, Spielfluss, Wirtschaft oder Stil eines bestimmten Spiels.
2. **Belegt:** Öffentliche Quelle oder als eigene Erfahrung benannt, mit Abrufdatum; eine Messung nur mit Messaufbau.
3. **Übertragbar:** Würde er bei einem anderen Spiel eine Werkzeug-, Arbeitsweg- oder Vorgehens-Entscheidung beeinflussen oder einen Fallstrick vermeiden?
4. **Für Fremde nutzbar:** Versteht und prüft ihn jemand, der unsere Projekte nicht kennt? Keine Projekt-, Personen- oder Rechnernamen, keine festen Pfade und Ticket-Nummern; die Quelle ist für alle erreichbar oder als eigene Erfahrung benannt.

Ein Zwei-Spiele-Kriterium gilt für Wissen nicht; wie breit etwas erprobt ist, zeigt das Feld `erprobt_in`. Aufgenommen wird gebündelt, mit einem Audit je Bündel.

## Verwandtes Dauerwissen

- [Spieleentwicklung als KI-Solo-Dev](https://github.com/Hans-Henschel/ks-bau/blob/main/docs/referenz/REFERENZ_Spieleentwicklung-KI-Solo-Dev-2026-11.md): Recherche zu Phasen, KI-Helfern und Recht (Stand 2026-11-09, wird nicht nachgeführt).
- [Vorlage Spieltest](https://github.com/Hans-Henschel/ks-bau/blob/main/docs/referenz/REFERENZ_Spieltest-Vorlage.md): Seite zum Ausfüllen für jeden Spieltest.

## Stand der Läufe

- **Ernte-Lauf** (Vorschläge aus laufenden Spielen): noch nicht eingerichtet.
- **Versions-Lauf** (Abgleich der Versionsangaben mit der Quelle): noch nicht eingeschaltet.
