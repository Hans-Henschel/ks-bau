> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T12: Sprachen und Text

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Lokalisierung, Schriften, Text-Werkzeuge.

**Suchbegriffe (2026-12-26):** `Godot docs internationalizing games gettext PO pseudolocalization` | `game localization best practices string concatenation text expansion` | `Steam supported languages statistics Steam Hardware Survey language; Steamworks localization languages documentation` | `CJK font file size subsetting game, Han unification locale font variant` | `Godot Dialogue Manager OR Yarn Spinner localisation line ids CSV export voice over translation docs` | `Unreal Engine localization dashboard gather text export PO files import compile documentation` | `game localization postmortem indie mistakes fonts hardcoded strings translators context lessons learned` | `ink inkle localisation translating ink story text no built-in support`

Texte, Schriften und Übersetzungen.

## Lokalisierung

```spielwissen
kennung: SW-T12-01
art: luecke
was: Eigene Erprobung einer Lokalisierung fehlt noch (im eigenen Spiel stehen die Texte fest im Code); gesucht mit ⟨i18n, locale, lokalis⟩ in einem eigenen Spiel, nichts gefunden. Belegte Wege stehen in den übrigen Einträgen dieses Themas.
wofuer: Spiele, die mehrsprachig erscheinen sollen.
quelle: eigene Erfahrung, nicht öffentlich
abruf: 2026-12-04
beleg: schwach
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-04
```

```spielwissen
kennung: SW-T12-02
art: arbeitsweg
was: Texte, die Spieler sehen, lassen sich über eine eindeutige Kennung je Text in Übersetzungs-Dateien auslagern; laut Godot-Doku nutzen Spiele im Allgemeinen diesen Weg statt des englischen Satzes als Schlüssel.
wofuer: Jedes Spiel, das später in weiteren Sprachen erscheinen könnte.
quelle: https://docs.godotengine.org/en/stable/tutorials/assets_pipeline/importing_translations.html
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Doku ist der englische Satz als Schlüssel wahrscheinlich bequemer, wenn das Spiel zuerst auf Englisch erscheint, bei vielen Sprachen zugleich aber sehr mühsam.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-03
art: fallstrick
was: Sätze aus Bruchstücken zusammenzusetzen ist in anderen Sprachen schwer oder unmöglich zu übersetzen, weil Wortstellung und Übereinstimmung (etwa Geschlecht oder Zahl) abweichen.
wofuer: Spiele mit zusammengebauten Meldungen wie „X hat Y aufgehoben“.
quelle: https://www.w3.org/International/articles/composite-messages/
abruf: 2026-12-26
beleg: stark
fallstricke: Der Artikel zeigt auch Platzhalter, die sich nicht umstellen lassen; nummerierte oder benannte Platzhalter vermeiden das.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-04
art: fallstrick
was: Übersetzter Text ist oft länger als die Vorlage, besonders bei kurzen Texten: Die W3C-Seite gibt nach IBM für Englisch in europäische Sprachen 200 bis 300 % bei bis zu 10 Zeichen und 130 % bei über 70 Zeichen als erwartete Länge an.
wofuer: Jede Oberfläche mit festen Knopf- oder Kästchen-Breiten.
quelle: https://www.w3.org/International/articles/article-text-size
abruf: 2026-12-26
beleg: stark
fallstricke: Es sind Durchschnittswerte aus IBM-Richtlinien, für ein bestimmtes Spiel nicht gemessen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-05
art: arbeitsweg
was: Pseudolokalisierung ersetzt die Texte vor der Übersetzung automatisch durch verlängerte, akzentuierte und eingerahmte Fassungen und zeigt so abgeschnittene, fest eingebaute und zusammengesetzte Texte.
wofuer: Jedes Spiel mit geplanter Mehrsprachigkeit, ab den ersten Menüs.
quelle: https://learn.microsoft.com/en-us/globalization/methodology/pseudolocalization | https://docs.godotengine.org/en/stable/tutorials/i18n/pseudolocalization.html
abruf: 2026-12-26
beleg: stark
fallstricke: Microsoft nennt 40 % Verlängerung als Faustregel für englische Vorlagen, Godot hält 30 % für die meisten Fälle für ausreichend; die Prüfung mit echter Übersetzung ersetzt sie nicht.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-06
art: arbeitsweg
was: Godot hat Pseudolokalisierung eingebaut, mit Akzenten, Vokal-Verdopplung, Verlängerung, vorgetäuschtem Rechts-nach-links-Text und Vorschau im Editor.
wofuer: Godot-Spiele.
quelle: https://docs.godotengine.org/en/stable/tutorials/i18n/pseudolocalization.html | https://docs.godotengine.org/en/stable/tutorials/i18n/internationalizing_games.html
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Doku taugt sie nicht als Prüfung, ob eine Schrift CJK (Chinesisch, Japanisch, Koreanisch) oder Rechts-nach-links-Schriften abdeckt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-07
art: werkzeug
was: pseudo-localization ist ein JavaScript-Paket, das Texte in eine Pseudosprache umwandelt, auch laufend bei Änderungen an der Webseite (DOM).
wofuer: Web-Spiele mit HTML-Oberfläche.
version: 3.1.3
versionsdatum: 2026-09-24
lizenz: MIT
quelle: https://registry.npmjs.org/pseudo-localization | https://raw.githubusercontent.com/tryggvigy/pseudo-localization/master/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die DOM-Umwandlung erfasst Text in der Webseite; auf eine Leinwand (Canvas) gezeichneten Text erreicht sie nicht (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-08
art: erkenntnis
was: Mehrzahlformen unterscheiden sich je Sprache: Das Unicode-Datenwerk CLDR kennt die Kategorien zero, one, two, few, many und other; Arabisch nutzt laut Tabelle sechs, Polnisch bei Zahlen one, few, many und other.
wofuer: Jedes Spiel, das Mengen in Texten anzeigt.
quelle: https://cldr.unicode.org/index/cldr-spec/plural-rules | https://www.unicode.org/cldr/charts/49/supplemental/language_plural_rules.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Kategorie-Namen sind Kürzel; „one“ heißt nicht in jeder Sprache genau die Zahl 1.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-09
art: arbeitsweg
was: Die Browser-Schnittstelle Intl.PluralRules liefert zu Sprache und Zahl die passende Mehrzahl-Kategorie, auch für Ordnungszahlen.
wofuer: Web-Spiele ohne eigene Übersetzungs-Bibliothek.
quelle: https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Intl/PluralRules
abruf: 2026-12-26
beleg: stark
fallstricke: Die Schnittstelle wählt die Kategorie, die Texte je Kategorie muss das Spiel selbst bereitstellen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-10
art: arbeitsweg
was: Die ICU-Doku empfiehlt, wenn möglich Auswahl nach Mehrzahl oder Geschlecht (plural, select) als äußerste Ebene einer Nachricht zu schreiben, mit ganzen Sätzen in jedem Zweig.
wofuer: Spiele mit Nachrichten, die von Zahl oder Geschlecht abhängen.
quelle: https://unicode-org.github.io/icu/userguide/format_parse/messages/
abruf: 2026-12-26
beleg: stark
fallstricke: Das ältere Argument „choice“ wird dort abgeraten, weil es die Mehrzahlregeln vieler Sprachen nicht abbildet.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-11
art: erkenntnis
was: Unicode MessageFormat (auch MessageFormat 2.0) ist laut Arbeitsgruppe ein stabiler Teil von CLDR und zur Umsetzung empfohlen; es löst die früheren ICU-Nachrichten-Formate ab.
wofuer: Entscheidung über das Nachrichten-Format eines neuen Spiels.
quelle: https://raw.githubusercontent.com/unicode-org/message-format-wg/main/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Einige Standard-Funktionen und der Namensraum „u:“ sind dort noch als Entwurf geführt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-12
art: werkzeug
was: i18next ist eine JavaScript-Bibliothek für Übersetzungen, die Mehrzahlformen je Sprache über Intl.PluralRules auswählt.
wofuer: Web-Spiele in JavaScript oder TypeScript.
version: 27.2.17
versionsdatum: 2026-12-25
lizenz: MIT
quelle: https://registry.npmjs.org/i18next | https://www.i18next.com/translation-function/plurals
abruf: 2026-12-26
beleg: stark
fallstricke: Fehlt Intl.PluralRules, werden laut Doku allein _one und _other aufgelöst; Französisch, Spanisch, Italienisch und Portugiesisch haben in aktuellen CLDR-Daten zusätzlich die Form „many“ für glatte Millionen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-13
art: werkzeug
was: FormatJS (Paket intl-messageformat) formatiert Nachrichten in ICU-Schreibweise mit Zahl-, Datums-, plural- und select-Platzhaltern.
wofuer: Web-Spiele, deren Übersetzer mit ICU MessageFormat arbeiten.
version: 13.0.0
versionsdatum: 2026-12-19
lizenz: BSD-3-Clause
quelle: https://registry.npmjs.org/intl-messageformat | https://formatjs.github.io/docs/core-concepts/icu-syntax/
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-14
art: werkzeug
was: messageformat ist ein JavaScript-Paket mit Parser, Laufzeit und Nachbau (Polyfill) für Unicode MessageFormat 2.
wofuer: Web-Spiele, die den neuen Unicode-Standard verwenden wollen.
version: 4.1.0
versionsdatum: 2026-10-12
lizenz: Apache-2.0
quelle: https://registry.npmjs.org/messageformat
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-15
art: werkzeug
was: Fluent von Mozilla ist ein Übersetzungs-System mit eigener Datei-Syntax (FTL); die JavaScript-Fassung heißt fluent.js, außerdem gibt es Fassungen für Python und Rust.
wofuer: Spiele, deren Sätze je Sprache stark unterschiedlich gebaut werden müssen.
version: 0.19.1
versionsdatum: 2025-04-02
lizenz: Apache-2.0
quelle: https://registry.npmjs.org/@fluent/bundle | https://raw.githubusercontent.com/projectfluent/fluent/main/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Version des JavaScript-Pakets @fluent/bundle; sie liegt unter 1.0.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-16
art: werkzeug
was: Lingui ist eine Übersetzungs-Bibliothek für JavaScript, die markierte Texte per Werkzeug aus dem Code in PO-Kataloge zieht und die übersetzten Kataloge in kleine Module für die Laufzeit kompiliert.
wofuer: Web-Spiele mit React, Vue oder ähnlicher Oberfläche.
version: 6.13.0
versionsdatum: 2026-12-11
lizenz: MIT
quelle: https://registry.npmjs.org/@lingui/core | https://lingui.dev/introduction
abruf: 2026-12-26
beleg: stark
fallstricke: Die Text-Kennungen entstehen aus dem Ausgangstext, ein geänderter Text gilt als neu (laut Doku helfen dagegen ausdrücklich gesetzte Kennungen); die Doku gehört zum Anbieter.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-17
art: arbeitsweg
was: gettext-Dateien (PO) sind ein Text-Format mit eigener Datei je Sprache, das Übersetzungs-Plattformen wie Weblate und Transifex lesen; Godot lädt PO und MO und erzeugt die Vorlage (POT) aus ausgewählten Szenen und GDScript-Dateien.
wofuer: Godot-Spiele und Projekte mit Versionsverwaltung der Übersetzungen.
quelle: https://docs.godotengine.org/en/stable/tutorials/i18n/localization_using_gettext.html
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Godot-Doku kann PO für Neulinge schwerer zu verstehen sein als CSV, und die Vorlage muss nach Textänderungen neu erzeugt werden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-18
art: arbeitsweg
was: PO-Dateien tragen die Mehrzahl-Regel der Sprache in der Kopfzeile Plural-Forms (Anzahl der Formen und Rechenformel).
wofuer: Projekte mit gettext.
quelle: https://raw.githubusercontent.com/autotools-mirror/gettext/master/gettext-tools/doc/gettext.texi
abruf: 2026-12-26
beleg: stark
fallstricke: Fehlt die Zeile, muss man sie ergänzen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-19
art: arbeitsweg
was: Derselbe Ausgangstext kann in der Zielsprache zwei Übersetzungen brauchen („Close“ als schließen oder nah); ein Übersetzungs-Kontext am Aufruf trennt die Fälle.
wofuer: Spiele, die ganze Sätze oder Wörter als Schlüssel verwenden.
quelle: https://docs.godotengine.org/en/stable/tutorials/i18n/internationalizing_games.html
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-20
art: arbeitsweg
was: Die Godot-Doku empfiehlt, die Sprache des Systems vorzuwählen und den Spieler sie im Spiel ändern zu lassen.
wofuer: Jedes mehrsprachige Spiel.
quelle: https://docs.godotengine.org/en/stable/tutorials/i18n/internationalizing_games.html | https://www.w3.org/International/questions/qa-when-lang-neg
abruf: 2026-12-26
beleg: stark
fallstricke: Die W3C-Seite betrifft Webseiten und hält es dort für wichtig, dass Besucher die automatische Wahl überschreiben können.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-21
art: werkzeug
was: Das Unity-Paket Localization verwaltet übersetzte Texte und Dateien und bietet Pseudolokalisierung als eigene Test-Sprache.
wofuer: Unity-Spiele.
version: 1.5.14
versionsdatum: 2026-11-05
lizenz: Unity Companion License
quelle: https://packages.unity.com/com.unity.localization | https://docs.unity3d.com/Packages/com.unity.localization@1.5/manual/Pseudo-Localization.html | https://docs.unity3d.com/Packages/com.unity.localization@1.5/license/LICENSE.html
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Register hängt es vom Paket Addressables ab.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-22
art: arbeitsweg
was: „Smart Strings“ im Unity-Paket Localization decken Mehrzahl, Geschlecht, Listen und Bedingungen in einem übersetzbaren Text ab.
wofuer: Unity-Spiele mit veränderlichen Sätzen.
quelle: https://docs.unity3d.com/Packages/com.unity.localization@1.5/manual/Smart/SmartStrings.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Funktion wird je Eintrag in der Tabelle eingeschaltet.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-23
art: arbeitsweg
was: Unreal sammelt Texte aus Code und Assets, exportiert sie als PO-Dateien, importiert sie zurück und kompiliert sie in LocRes-Dateien; das Localization Dashboard führt diese Schritte.
wofuer: Unreal-Spiele.
quelle: https://dev.epicgames.com/documentation/en-us/unreal-engine/localization-overview-for-unreal-engine | https://dev.epicgames.com/documentation/en-us/unreal-engine/localization-tools-in-unreal-engine
abruf: 2026-12-26
beleg: stark
fallstricke: Änderungen wirken erst nach dem Kompilieren; das Dashboard wird von Epic noch als experimentell eingestuft, aber zugleich als stabil und empfohlen beschrieben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-24
art: erkenntnis
was: Steam führt 29 Sprachen mit voller Plattform-Unterstützung und eine weitere Liste, die Entwickler allein zur Angabe der Spielsprachen wählen; im Spiel wird je Sprache zwischen Untertiteln, Oberfläche und voller Sprachausgabe unterschieden.
wofuer: Planung der Sprachen für eine Steam-Veröffentlichung.
quelle: https://partner.steamgames.com/doc/store/localization | https://partner.steamgames.com/doc/store/localization/languages
abruf: 2026-12-26
beleg: stark
fallstricke: Sprachen der zweiten Liste werden von den Steamworks-Schnittstellen nicht unterstützt; Arabisch ist laut Doku ein Sonderfall ohne übersetzte Steam-Oberfläche.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-25
art: erkenntnis
was: In der Steam-Hardware-Umfrage (Stand beim Abruf: November 2026) nutzten 39,50 % Englisch, 21,90 % vereinfachtes Chinesisch und 10,22 % Russisch.
wofuer: Grobe Reihenfolge bei der Sprachwahl für PC-Spiele.
quelle: https://store.steampowered.com/hwsurvey
abruf: 2026-12-26
beleg: stark
fallstricke: Die Umfrage zählt Teilnehmer in einem Monat, nicht die Käufer eines bestimmten Spiels; die Werte ändern sich monatlich.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-26
art: erkenntnis
was: Ein Entwickler-Rückblick (Ghost of a Tale) berichtet: Geschlecht einer Figur ließ sich in manchen Sprachen nicht verschweigen, sodass eine Dialogstelle umgeschrieben wurde; Übersetzer bekamen Dialogbäume, Figuren-Beschreibungen und ein Wörterverzeichnis.
wofuer: Erzähl-lastige Spiele, schon beim Schreiben der Texte.
quelle: https://www.gamedeveloper.com/business/localizing-an-80-000-word-indie-rpg-ghost-of-a-tale
abruf: 2026-12-26
beleg: schwach
fallstricke: Einzelbericht eines Spiels.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-27
art: fallstrick
was: Text, der von Hand in Bilder gesetzt ist, und Zeichenketten direkt in Daten-Dateien machen eine spätere Übersetzung zum Umbau: Der Entwickler von Papers, Please beschreibt genau diesen Nachrüst-Aufwand.
wofuer: Spiele mit Dokumenten, Schildern oder Pixel-Schrift in Grafiken.
quelle: https://dukope.com/devlogs/papers-please/localizing-1/
abruf: 2026-12-26
beleg: schwach
fallstricke: Einzelbericht; der Autor begründet auch, warum frühes Auslagern beim schnellen Ausprobieren gebremst hätte.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-28
art: fallstrick
was: Großschreibung hängt von der Sprache ab: Im Türkischen wird aus „istanbul“ „İSTANBUL“ mit Punkt auf dem I.
wofuer: Spiele, die Texte oder Spielernamen im Code groß- oder kleinschreiben und vergleichen.
quelle: https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/String/toLocaleUpperCase
abruf: 2026-12-26
beleg: stark
fallstricke: Die Sprach-abhängige Fassung der Funktion verwenden, wenn der Text angezeigt wird; für interne Kennungen die neutrale (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-29
art: fallstrick
was: Gleich aussehende Zeichen können aus verschiedenen Codepunkten bestehen (ñ als ein oder zwei Zeichen) und gelten im Vergleich als ungleich, bis man sie mit normalize() vereinheitlicht.
wofuer: Spielernamen, Suche, Cheat- oder Chat-Eingaben.
quelle: https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/String/normalize
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-30
art: arbeitsweg
was: Die Sortier-Reihenfolge unterscheidet sich je Sprache (etwa „ä“ im Deutschen und Schwedischen); Intl.Collator sortiert nach der gewählten Sprache.
wofuer: Bestenlisten, Inventare und Namenslisten in Web-Spielen.
quelle: https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Intl/Collator
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Schriften

```spielwissen
kennung: SW-T12-31
art: werkzeug
was: Noto Sans CJK ist eine frei lizenzierte Schrift für Chinesisch, Japanisch und Koreanisch, als Gesamt-Sammlung, je Sprache oder als Regions-Ausschnitt ladbar.
wofuer: Spiele mit ostasiatischen Sprachen.
version: 2.004
versionsdatum: 2022-01-27
lizenz: SIL Open Font License 1.1
quelle: https://raw.githubusercontent.com/notofonts/noto-cjk/main/Sans/README.md | https://raw.githubusercontent.com/notofonts/noto-cjk/main/Sans/LICENSE | https://api.github.com/repos/notofonts/noto-cjk/releases
abruf: 2026-12-26
beleg: stark
fallstricke: Version und Datum gelten für die Sans-Fassung (Release „Sans2.004“); die Regions-Ausschnitte decken laut README die Zeichen einer Region ab.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-32
art: erkenntnis
was: Größe der Schrift-Dateien (Noto Sans CJK, Schnitt Regular, laut GitHub-Verzeichnis): japanischer Ausschnitt 4.533.028 Byte, vereinfacht-chinesischer 8.331.336 Byte, Sammeldatei aller Sprachen (TTC) 19.484.784 Byte.
wofuer: Abschätzen der Download-Größe, vor allem bei Web-Spielen.
quelle: https://api.github.com/repos/notofonts/noto-cjk/contents/Sans/SubsetOTF/JP | https://api.github.com/repos/notofonts/noto-cjk/contents/Sans/SubsetOTF/SC | https://api.github.com/repos/notofonts/noto-cjk/contents/Sans/OTC
abruf: 2026-12-26
beleg: stark
fallstricke: Es sind unkomprimierte Dateigrößen je Schnitt; jeder weitere Schnitt (etwa Bold) kommt dazu.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-33
art: fallstrick
was: Unicode gibt verwandten chinesischen, japanischen und koreanischen Zeichen einen gemeinsamen Codepunkt, obwohl die Zeichenform je Region abweicht; die richtige Form braucht eine Schrift für die Region oder eine Schrift mit mehreren Regions-Formen samt Sprach-Angabe, die das Programm auswerten muss.
wofuer: Spiele mit mehr als einer ostasiatischen Sprache.
quelle: https://www.unicode.org/faq/han_cjk.html | https://raw.githubusercontent.com/notofonts/noto-cjk/main/Sans/README.md | https://www.w3.org/International/questions/qa-css-lang
abruf: 2026-12-26
beleg: stark
fallstricke: Bei HTML hilft die Sprach-Angabe (lang-Attribut) mit passender Schrift per :lang; die Unicode-FAQ rät für Japanisch zu einer japanischen Schrift.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-34
art: fallstrick
was: Schriften, die für das Lateinische reichen, können Zeichen anderer Sprachen fehlen: Die Godot-Standardschrift deckt laut Doku nur einen Teil von Latin-1 ab, und das Team von Ghost of a Tale fand nach der Veröffentlichung Schriften ohne Kyrillisch.
wofuer: Jedes Spiel vor dem Festlegen der Schrift.
quelle: https://docs.godotengine.org/en/stable/tutorials/i18n/internationalizing_games.html | https://www.gamedeveloper.com/business/localizing-an-80-000-word-indie-rpg-ghost-of-a-tale
abruf: 2026-12-26
beleg: mittel
fallstricke: Jede Schrift mit jeder Zielsprache im Spiel prüfen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-35
art: arbeitsweg
was: Godot nutzt Ersatzschriften (Fallback): Fehlt ein Zeichen, wird es aus einer weiteren Schrift oder (auf Windows, macOS, Linux, Android und iOS) einer Systemschrift geholt, auch für CJK und Emoji.
wofuer: Godot-Spiele mit mehreren Schriftsystemen oder Chat.
quelle: https://docs.godotengine.org/en/stable/tutorials/ui/gui_using_fonts.html
abruf: 2026-12-26
beleg: stark
fallstricke: Systemschriften haben je Plattform andere Maße und Aussehen und werden nicht auf jeder Plattform geladen (auf Android laut Doku unzuverlässig); Platz-Reserve in Feldern einplanen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-36
art: arbeitsweg
was: TextMesh Pro in Unity durchsucht bei fehlenden Zeichen eine Kette von Ersatz-Schriften und Sprite-Assets.
wofuer: Unity-Spiele mit mehreren Sprachen oder Symbolen im Text.
quelle: https://docs.unity3d.com/Packages/com.unity.textmeshpro@4.0/manual/FontAssetsFallback.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Reihenfolge der Kette bestimmt, welche Schrift ein Zeichen liefert; die gelesene Seite (Paket 4.0) gilt als veraltet, seit Unity 2023.2 gehört TextMesh Pro zum Paket Unity UI.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-37
art: arbeitsweg
was: Die Unity-Doku beschreibt Schrift-Ausschnitte (Subsetting): bei dynamischen Schrift-Assets enthalten Builds dann nur die gewählten Zeichen statt der ganzen Schrift-Datei.
wofuer: Unity-Spiele mit großen Schriften, laut der gelesenen Doku-Fassung 6000.7.
quelle: https://docs.unity3d.com/Manual/UIE-font-subsetting.html
abruf: 2026-12-26
beleg: stark
fallstricke: Fehlende Zeichen werden in Ersatz-Schriften gesucht, sonst erscheinen Platzhalter; Spieler-Eingaben und Chat liegen oft außerhalb des Ausschnitts (eigener Schluss). System- und eingebaute Schriften lassen sich laut Doku nicht so verkleinern.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-38
art: arbeitsweg
was: Unreal setzt „Composite Fonts“ aus einer Standard-Schrift und Unter-Familien für bestimmte Zeichenbereiche zusammen, etwa Japanisch aus einer anderen Schrift als Latein.
wofuer: Unreal-Spiele mit mehreren Schriftsystemen.
quelle: https://dev.epicgames.com/documentation/en-us/unreal-engine/font-asset-and-editor-in-unreal-engine
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-39
art: werkzeug
was: subset-font erzeugt in JavaScript aus TTF, OTF, WOFF oder WOFF2 eine kleinere Schrift mit den angegebenen Zeichen; es nutzt HarfBuzz als WebAssembly.
wofuer: Web-Spiele, deren Zeichen-Bestand beim Bauen bekannt ist.
version: 2.10.0
versionsdatum: 2026-12-01
lizenz: BSD-3-Clause
quelle: https://registry.npmjs.org/subset-font | https://raw.githubusercontent.com/papandreou/subset-font/master/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Der HarfBuzz-Ausschnitt entfernt standardmäßig die meisten zusätzlichen Namens-Einträge der Schrift.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-40
art: werkzeug
was: fontTools ist eine Python-Sammlung zur Schrift-Bearbeitung; ihr Befehl „fonttools subset“ erzeugt Schrift-Ausschnitte.
wofuer: Bau-Schritte, die Schriften verkleinern.
version: 4.69.1
versionsdatum: 2026-11-25
lizenz: MIT
quelle: https://api.github.com/repos/fonttools/fonttools/releases/latest | https://fonttools.readthedocs.io/en/latest/subset/ | https://raw.githubusercontent.com/fonttools/fonttools/main/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-41
art: erkenntnis
was: Die CSS-Angabe unicode-range lädt eine Schrift-Datei erst, wenn die Seite ein Zeichen aus dem Bereich braucht, dann aber ganz.
wofuer: Web-Spiele mit HTML-Text in mehreren Schriftsystemen: Schrift in Teil-Dateien je Bereich legen.
quelle: https://developer.mozilla.org/en-US/docs/Web/CSS/Reference/At-rules/@font-face/unicode-range
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-42
art: fallstrick
was: Eine per Adresse angelegte FontFace wird nicht von selbst geladen und muss vor dem Zeichnen in die Schrift-Liste der Seite aufgenommen sein.
wofuer: Canvas- und WebGL-Spiele, die eigene Schriften selbst zeichnen.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/CSS_Font_Loading_API
abruf: 2026-12-26
beleg: stark
fallstricke: Vor dem ersten Zeichnen auf das Laden warten; sonst kann eine Ersatzschrift erscheinen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-43
art: erkenntnis
was: Die SIL Open Font License erlaubt, Schriften mit Software zu bündeln und zu verkaufen (die FAQ nennt Spiele), wenn Urheber-Vermerk und Lizenz mitgehen; allein verkauft werden darf die Schrift nicht.
wofuer: Auswahl freier Schriften für jedes Spiel (Lizenz-Tiefe: Thema T20).
quelle: https://openfontlicense.org/open-font-license-official-text/ | https://openfontlicense.org/ofl-faq/
abruf: 2026-12-26
beleg: stark
fallstricke: FAQ 1.10 nennt für im Programm gebündelte Schriften eine Ausnahme vom Mitliefern des Volltexts, der Lizenztext verlangt Vermerk und Lizenz je Kopie; den Text mitzuliefern ist der vorsichtige Weg (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-44
art: fallstrick
was: Ein Schrift-Ausschnitt gilt laut OFL-FAQ (für Webschriften) als Veränderung; trägt die Schrift einen reservierten Namen (Reserved Font Name), darf die veränderte Fassung ihn im Regelfall nicht führen.
wofuer: Spiele, die OFL-Schriften verkleinern oder ins Format WOFF wandeln.
quelle: https://openfontlicense.org/ofl-faq/
abruf: 2026-12-26
beleg: stark
fallstricke: Reservierte Namen sind freiwillig; im Urheber-Vermerk der Schrift nachsehen. Eine WOFF-Fassung lässt sich laut FAQ auch so erzeugen, dass sie nicht als Veränderung gilt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-45
art: werkzeug
was: msdf-atlas-gen erzeugt Schrift-Atlanten mit Abstandsfeldern (SDF, MSDF: ein Bild je Zeichensatz, aus dem Text in vielen Größen gerechnet wird; scharfe Ecken halten MSDF und MTSDF).
wofuer: Spiele mit eigenem Text-Zeichnen und skalierbarer Schrift.
version: 1.4
versionsdatum: 2026-03-05
lizenz: MIT
quelle: https://api.github.com/repos/Chlumsky/msdf-atlas-gen/releases/latest | https://raw.githubusercontent.com/Chlumsky/msdf-atlas-gen/master/README.md | https://raw.githubusercontent.com/Chlumsky/msdf-atlas-gen/master/LICENSE.txt | https://registry.npmjs.org/msdf-atlas-gen
abruf: 2026-12-26
beleg: stark
fallstricke: Das gleichnamige npm-Paket ist laut Register eine Hülle mit eigener Version (1.0.0 vom 2024-02-09).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-46
art: werkzeug
was: msdf-bmfont-xml erzeugt aus einer Schrift-Datei eine BMFont-kompatible Bitmap-Schrift mit Abstandsfeldern.
wofuer: Web-Spiele, deren Renderer BMFont-Dateien liest.
version: 2.8.0
versionsdatum: 2025-08-25
lizenz: MIT
quelle: https://registry.npmjs.org/msdf-bmfont-xml
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-47
art: fallstrick
was: MSDF-Schrift sieht bei kleinen Größen weniger klar aus als gerasterte, kostet mehr Grundleistung (laut Doku am Desktop meist nicht spürbar, auf schwachen Mobilgeräten möglich) und stellt Schriften mit sich selbst schneidenden Umrissen falsch dar.
wofuer: Godot-Spiele; als Prüfpunkt auch für andere Abstandsfeld-Schriften (eigener Schluss).
quelle: https://docs.godotengine.org/en/stable/tutorials/ui/gui_using_fonts.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Godot-Doku nennt als Vorteil scharfe große Schrift und weniger Ruckeln beim ersten Zeichnen großer Zeichen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-48
art: fallstrick
was: Vorgerechnete Bitmap-Schriften (PixiJS BitmapText) sind laut Doku bei großen Zeichensätzen wie CJK, Arabisch oder vielen Emoji unpraktisch (Grenzen für Texturgröße und Speicher); fehlende Zeichen werden still übersprungen.
wofuer: Web-Spiele mit PixiJS und mehreren Sprachen.
quelle: https://pixijs.com/8.x/guides/components/scene-objects/text/bitmap
abruf: 2026-12-26
beleg: stark
fallstricke: Die Doku verweist für solche Texte auf Text oder HTMLText.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-49
art: werkzeug
was: troika-three-text zeichnet Text in Three.js, liest die Schrift-Datei direkt, erzeugt das Abstandsfeld zur Laufzeit und unterstützt Kerning, Ligaturen und Rechts-nach-links-Text.
wofuer: 3D-Web-Spiele mit Three.js.
version: 0.54.0
versionsdatum: 2026-11-25
lizenz: MIT
quelle: https://registry.npmjs.org/troika-three-text | https://raw.githubusercontent.com/protectwise/troika/main/packages/troika-three-text/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Fehlende Zeichen holt es standardmäßig von einem fremden Netzdienst (jsDelivr); WOFF2 wird nicht gelesen; der Text erscheint zeitversetzt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-50
art: fallstrick
was: Emoji-Schriften sind laut Godot-Doku groß, und das Emoji-Format von iOS (EMJC) liest Godot nicht.
wofuer: Spiele mit Chat oder Spielernamen.
quelle: https://docs.godotengine.org/en/stable/tutorials/ui/gui_using_fonts.html
abruf: 2026-12-26
beleg: stark
fallstricke: Eine Systemschrift spart Größe, sieht aber je Plattform anders aus und lässt sich nicht auf allen Plattformen laden.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Text-Werkzeuge

```spielwissen
kennung: SW-T12-51
art: erkenntnis
was: Textformung (Shaping) wandelt Zeichen in die richtigen Glyphen (Zeichenbilder) und deren Lage um; manche Schriftsysteme verlangen dafür Verbinden und Umordnen.
wofuer: Spiele mit eigenem Text-Zeichnen, die Arabisch oder indische Schriften zeigen.
quelle: https://harfbuzz.github.io/why-do-i-need-a-shaping-engine.html
abruf: 2026-12-26
beleg: stark
fallstricke: Wer eine fertige Text-Anzeige nutzt, braucht HarfBuzz laut Doku meist nicht selbst.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-52
art: werkzeug
was: HarfBuzz ist eine Bibliothek für Textformung.
wofuer: Eigene Text-Darstellung in nativen Spielen und Engines.
version: 15.2.0
versionsdatum: 2026-11-19
lizenz: „Old MIT“ (Teile abweichend)
quelle: https://api.github.com/repos/harfbuzz/harfbuzz/releases/latest | https://harfbuzz.github.io/what-harfbuzz-doesnt-do.html | https://raw.githubusercontent.com/harfbuzz/harfbuzz/main/COPYING
abruf: 2026-12-26
beleg: stark
fallstricke: Sie erledigt weder die Rechts-nach-links-Umordnung noch Zeilenumbruch, Silbentrennung oder Blocksatz.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-53
art: werkzeug
was: harfbuzzjs ist HarfBuzz als WebAssembly-Paket für JavaScript.
wofuer: Web-Spiele, die Text selbst in Grafik setzen.
version: 1.6.4
versionsdatum: 2026-10-22
lizenz: MIT
quelle: https://registry.npmjs.org/harfbuzzjs | https://raw.githubusercontent.com/harfbuzz/harfbuzzjs/main/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: keine bekannt
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-54
art: erkenntnis
was: Der Unicode Bidirectional Algorithm (UAX #9) ordnet gemischten Links-nach-rechts- und Rechts-nach-links-Text; Satzzeichen sind richtungsneutral und können ohne passende Grundrichtung an der falschen Stelle landen.
wofuer: Spiele mit Arabisch oder Hebräisch, auch bei eingesetzten Namen und Zahlen.
quelle: https://www.unicode.org/reports/tr9/ | https://www.w3.org/International/articles/inline-bidi-markup/uba-basics
abruf: 2026-12-26
beleg: stark
fallstricke: Eingesetzte Spielernamen in anderer Schreibrichtung gesondert prüfen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-55
art: werkzeug
was: bidi-js setzt den Unicode Bidirectional Algorithm in JavaScript um.
wofuer: Web-Spiele mit eigenem Text-Zeichnen und Rechts-nach-links-Sprachen.
version: 1.1.0
versionsdatum: 2026-09-06
lizenz: MIT
quelle: https://registry.npmjs.org/bidi-js
abruf: 2026-12-26
beleg: stark
fallstricke: Das Paket ordnet Text; die Textformung ist ein eigener Schritt (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-56
art: arbeitsweg
was: Godot spiegelt für Rechts-nach-links-Sprachen Anker, Ränder und die Reihenfolge in Containern selbst und tauscht links- und rechtsbündige Ausrichtung.
wofuer: Godot-Spiele mit Arabisch oder Hebräisch.
quelle: https://docs.godotengine.org/en/stable/tutorials/i18n/internationalizing_games.html
abruf: 2026-12-26
beleg: stark
fallstricke: Koordinatensystem und Nicht-Oberflächen-Knoten (etwa Sprites) werden laut Doku nicht gespiegelt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-57
art: fallstrick
was: Für Sprachen ohne Leerzeichen braucht Godot Umbruch-Daten (ICU), die im exportierten Spiel standardmäßig fehlen (etwa 4 MB, Einstellung „Include Text Server Data“).
wofuer: Godot-Spiele mit solchen Sprachen: im Export prüfen, nicht allein im Editor.
quelle: https://docs.godotengine.org/en/stable/tutorials/i18n/internationalizing_games.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Angabe gilt für die gelesene Stable-Doku (4.8).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-58
art: arbeitsweg
was: Intl.Segmenter trennt Text sprachabhängig in Zeichen (Grapheme), Wörter oder Sätze; das Trennen an Leerzeichen versagt bei Japanisch, Chinesisch oder Thai.
wofuer: Web-Spiele mit eigenem Zeilenumbruch oder Schreibmaschinen-Effekt.
quelle: https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Intl/Segmenter
abruf: 2026-12-26
beleg: stark
fallstricke: Für den Schreibmaschinen-Effekt nach Graphemen statt nach Code-Einheiten vorgehen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-59
art: fallstrick
was: Canvas-Text über fillText() mit maxWidth bricht nicht um (Zeilenumbrüche werden zu Leerzeichen), sondern passt zu breiten Text durch Unterschneidung, schmalere Schrift oder kleinere Schriftgröße ein.
wofuer: Canvas-Spiele mit längeren Übersetzungen.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/CanvasRenderingContext2D/fillText | https://html.spec.whatwg.org/multipage/canvas.html
abruf: 2026-12-26
beleg: stark
fallstricke: Zeilenumbruch selbst rechnen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-60
art: fallstrick
was: Bei Eingabe über eine Eingabemethode (IME, etwa Pinyin für Chinesisch) läuft eine Zusammensetzung, die der Browser mit dem Ereignis compositionstart anzeigt.
wofuer: Spiele mit Texteingabe oder Tastenkürzeln, während ein Textfeld aktiv ist.
quelle: https://developer.mozilla.org/en-US/docs/Web/API/Element/compositionstart_event
abruf: 2026-12-26
beleg: stark
fallstricke: Tasten während der Zusammensetzung nicht als Spielbefehl werten (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-61
art: werkzeug
was: Yarn Spinner ist ein Dialog-System mit eigener Skript-Sprache; in Unity exportiert es Dialogzeilen mit Zeilen-Kennung als CSV zum Übersetzen und kann Sprachaufnahmen zuordnen.
wofuer: Unity-Spiele mit verzweigten Dialogen.
version: 3.3.2
versionsdatum: 2026-11-17
lizenz: MIT
quelle: https://api.github.com/repos/YarnSpinnerTool/YarnSpinner-Unity/releases/latest | https://docs.yarnspinner.dev/yarn-spinner-for-unity/assets-and-localization/inbuilt-localisation | https://raw.githubusercontent.com/YarnSpinnerTool/YarnSpinner-Unity/main/LICENSE.md | https://raw.githubusercontent.com/YarnSpinnerTool/YarnSpinner-Unity/main/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Version des Unity-Pakets; das README empfiehlt, es im Itch.io- oder Unity-Asset-Store zu kaufen, um das Team zu unterstützen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-62
art: werkzeug
was: ink von inkle ist eine Skript-Sprache für verzweigte Erzählungen; für JavaScript gibt es die Portierung inkjs (2.4.1).
wofuer: Erzähl-Spiele in Unity (C#) oder im Web.
version: 1.2.1
versionsdatum: 2026-05-05
lizenz: MIT
quelle: https://api.github.com/repos/inkle/ink/releases/latest | https://raw.githubusercontent.com/inkle/ink/master/LICENSE.txt | https://registry.npmjs.org/inkjs | https://raw.githubusercontent.com/inkle/ink/master/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Zur Übersetzung siehe den folgenden Eintrag.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-63
art: fallstrick
was: ink hat laut einem inkle-Mitglied keinen offiziell erprobten Weg zur Übersetzung.
wofuer: Vor der Wahl eines Dialog-Werkzeugs für ein mehrsprachiges Spiel.
quelle: https://github.com/inkle/ink/issues/98
abruf: 2026-12-26
beleg: mittel
fallstricke: Die Aussage stammt aus dem Juni 2016, aus einer noch offenen Diskussion im Fehler-Verzeichnis; den heutigen Stand prüfen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-64
art: werkzeug
was: Godot Dialogue Manager ist ein Dialog-Zusatz für Godot, dessen Zeilen über tr() übersetzt werden, mit festen Zeilen-Kennungen, Export als PO-Vorlage oder CSV und Notizen für Übersetzer.
wofuer: Godot-Spiele mit verzweigten Dialogen.
version: 4.3.0
versionsdatum: 2026-12-19
lizenz: MIT
quelle: https://api.github.com/repos/nathanhoad/godot_dialogue_manager/releases/latest | https://raw.githubusercontent.com/nathanhoad/godot_dialogue_manager/main/docs/translations.md | https://raw.githubusercontent.com/nathanhoad/godot_dialogue_manager/main/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Ohne feste Kennung oder bei abgeschalteter Einstellung dafür dient der Zeilentext als Schlüssel; die Doku stammt vom Hauptzweig.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-65
art: werkzeug
was: Weblate ist eine freie Web-Plattform zum gemeinsamen Übersetzen, die unter anderem gettext PO, XLIFF, Fluent und i18next-JSON liest und Übersetzungen automatisch prüft (etwa Platzhalter).
wofuer: Projekte mit freiwilligen oder mehreren Übersetzern.
version: 2026.12.2
versionsdatum: 2026-12-11
lizenz: GPL-3.0
quelle: https://api.github.com/repos/WeblateOrg/weblate/releases/latest | https://docs.weblate.org/en/latest/formats.html | https://docs.weblate.org/en/latest/user/checks.html | https://raw.githubusercontent.com/WeblateOrg/weblate/main/LICENSE | https://raw.githubusercontent.com/WeblateOrg/weblate/main/README.rst
abruf: 2026-12-26
beleg: stark
fallstricke: Selbst betreiben heißt eigenen Server pflegen (eigener Schluss); das Projekt bietet auch ein gehostetes Angebot.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T12-66
art: werkzeug
was: Crowdin ist eine gehostete Übersetzungs-Plattform mit Gratis-Stufe für öffentliche Projekte.
wofuer: Projekte, die keinen eigenen Übersetzungs-Server betreiben wollen.
version: nicht erhoben
versionsdatum: nicht angegeben
lizenz: nicht angegeben; gehosteter, proprietärer Dienst (eigener Schluss)
quelle: https://crowdin.com/pricing | https://crowdin.com/product/for-open-source
abruf: 2026-12-26
beleg: schwach
fallstricke: Anbieter-Angaben; laut Preisseite spenden Gratis-Nutzer ihre Übersetzungen an Crowdins Übersetzungs-Speicher.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```
