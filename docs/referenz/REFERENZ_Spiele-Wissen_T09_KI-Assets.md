> ⬆ **Übersicht:** [Spiele-Wissen](REFERENZ_Spiele-Wissen.md)

# REFERENZ — Spiele-Wissen T09: KI-erzeugte Assets

**Stand:** dauerhaft gültig als Nachschlagewerk (Referenz — kein Datum; Abruf- und Prüfdatum stehen je Eintrag).

**Unterthemen:** Bild, 3D, Ton, Stil-Drift, Herkunft und Protokoll je Asset.

**Suchbegriffe (2026-12-26):** ⟨Steam AI content disclosure 2026 pre-generated content survey rules update⟩ · ⟨Hunyuan3D license territory excludes EU community license game assets⟩ · ⟨FLUX.1 dev non-commercial license outputs commercial use FLUX.2 klein Apache license⟩ · ⟨pixel art diffusion sprite sheet generation consistency problems practitioner grid alignment palette⟩ · ⟨AI generated 3D mesh game ready problems retopology UV fragmented baked lighting study 2026⟩ · ⟨Meshy help center commercial use free plan CC BY 4.0 assets license⟩ · ⟨AI music generation license commercial game 2026 Suno Udio downloads settlement terms change⟩ · ⟨style consistency LoRA reference image IP-Adapter game asset pipeline style drift practitioner report⟩ · ⟨asset provenance manifest prompt seed model version sidecar file generative AI game assets tracking⟩ · ⟨AI generated sound effects game loop loudness problems developer experience⟩

Wie mit KI erzeugte Assets geführt und nachvollzogen werden. Kein Stil eines Spiels.

## Bild

```spielwissen
kennung: SW-T09-02
art: werkzeug
was: FLUX.2 [klein] 4B ist ein Bildmodell (Text zu Bild und Bearbeitung mit mehreren Referenzbildern) mit offenen Gewichten unter Apache 2.0, laut Modellkarte lauffähig mit etwa 13 GB Grafikspeicher.
wofuer: Bilder lokal erzeugen, wenn die Modell-Lizenz gewerbliche Nutzung erlauben soll.
version: FLUX.2 [klein] 4B
versionsdatum: nicht angegeben
lizenz: Apache-2.0
quelle: https://huggingface.co/black-forest-labs/FLUX.2-klein-4B/raw/main/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die Aussage gilt für die 4B-Variante; die Karte nennt für die 9B-Varianten eine nicht-kommerzielle Lizenz. Signierte Herkunfts-Daten (C2PA, siehe Herkunft) nennt die Karte für Ausgaben der Schnittstelle des Anbieters; der mitgelieferte Code zeigt als Beispiel ein Wasserzeichen in den Bildpunkten.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-03
art: fallstrick
was: Die Lizenz der FLUX-[dev]-Modelle (v2.0, 2025-11-25) erlaubt die Nutzung des Modells nur für nicht-kommerzielle Zwecke (Umsatz, direkter Einsatz mit Wirkung auf Endnutzer und Training anderer Modelle für gewerblichen Gebrauch zählen nicht dazu), sagt zu den Ausgaben aber, sie dürften für jeden Zweck, auch gewerblich, genutzt werden, soweit die Lizenz es nicht ausdrücklich verbietet.
wofuer: Vor dem Einsatz von FLUX.1- oder FLUX.2-[dev] für Assets eines Spiels, das Geld einbringen soll.
quelle: https://bfl.ai/legal/non-commercial-license-terms
abruf: 2026-12-26
beleg: stark
fallstricke: Abschnitt 4a verbietet, das Modell, Ableitungen oder vom Modell erzeugte Daten für gewerbliche oder produktive Zwecke zu nutzen; wie das zum Ausgaben-Satz in 2d passt, ist für ein gewerbliches Spiel offen (eigener Schluss), eine gewerbliche Lizenz gibt es auf Anfrage beim Anbieter. Pflichten: Inhaltsfilter oder Prüfung der Ausgaben und eine KI-Kennzeichnung, soweit das Recht sie verlangt; Ausgaben dürfen nicht zum Trainieren eines mit [dev] konkurrierenden Modells dienen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-04
art: erkenntnis
was: Ein Sprite-Blatt (alle Bewegungsbilder einer Figur in einer Datei) verlangt gleiche Gestaltung, Proportionen und Stil über viele Einzelbilder; dafür gibt es eigene Forschung mit Diffusionsmodellen (Modelle, die ein Bild schrittweise aus Rauschen erzeugen).
wofuer: 2D-Spiele, die Figuren-Animationen erzeugen wollen.
quelle: https://arxiv.org/abs/2412.03685
abruf: 2026-12-26
beleg: schwach
fallstricke: Die Zusammenfassung beschreibt die Aufgabe und das Ziel; sie belegt nicht, dass ein Modell spielfertige Blätter ohne Nacharbeit liefert. Gelesen wurde nur die Zusammenfassung.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-05
art: werkzeug
was: PixelOE rechnet normale Bilder ohne KI-Netz in Pixelkunst um und vergrößert dabei zuerst die Umrisse wichtiger Formen.
wofuer: Nachbearbeitung erzeugter Bilder, wenn ein festes, grobes Pixelraster gebraucht wird.
version: 1.0.0
versionsdatum: 2026-09-24
lizenz: Apache-2.0
quelle: https://raw.githubusercontent.com/KohakuBlueleaf/PixelOE/main/README.md | https://pypi.org/pypi/pixeloe/json | https://github.com/KohakuBlueleaf/PixelOE
abruf: 2026-12-26
beleg: schwach
fallstricke: Die Qualitäts-Aussage stammt vom Autor selbst.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-06
art: werkzeug
was: Pixel Detector verkleinert verfälschte oder vergrößert gespeicherte Pixelkunst zurück auf ihr Raster und kann die Farben auf eine geschätzte Palette verringern.
wofuer: Reparatur erzeugter Pixel-Bilder mit verschmiertem Raster.
version: nicht erhoben (kein Release)
versionsdatum: nicht angegeben
lizenz: MIT
quelle: https://raw.githubusercontent.com/Astropulse/pixeldetector/main/README.md | https://github.com/Astropulse/pixeldetector | https://github.com/Astropulse/pixeldetector/commits
abruf: 2026-12-26
beleg: schwach
fallstricke: Kein Release; letzter Commit laut Commit-Liste 2023-07-19. Ergebnis am eigenen Bild prüfen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-07
art: werkzeug
was: rembg entfernt den Hintergrund aus Bildern, als Python-Paket oder Kommandozeile mit wählbaren Modellen.
wofuer: Freistellen erzeugter Figuren und Gegenstände für Sprites und Symbole.
version: 2.0.98
versionsdatum: 2026-12-24
lizenz: MIT
quelle: https://pypi.org/pypi/rembg/json | https://raw.githubusercontent.com/danielgatis/rembg/main/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Die MIT-Lizenz ist die des Pakets; die einzelnen Freistell-Modelle wurden hier nicht auf eigene Lizenzen geprüft.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-08
art: werkzeug
was: LayerDiffuse erzeugt Bilder mit durchsichtigem Hintergrund direkt im Diffusionsmodell, nutzbar etwa über Erweiterungen für Forge oder eine Kommandozeile.
wofuer: Alternative zum nachträglichen Freistellen, vor allem bei weichen Kanten.
version: nicht erhoben (kein Release)
versionsdatum: nicht angegeben
lizenz: Apache-2.0
quelle: https://raw.githubusercontent.com/lllyasviel/LayerDiffuse/main/README.md | https://github.com/lllyasviel/LayerDiffuse
abruf: 2026-12-26
beleg: schwach
fallstricke: Kein Release; letzter Stand laut Abfrage 2024-06-16. Ob es mit neueren Modellen läuft, wurde nicht geprüft; der Vorteil bei weichen Kanten ist eigener Schluss.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## 3D

```spielwissen
kennung: SW-T09-09
art: erkenntnis
was: Ein Überblicksartikel zur 3D-Erzeugung nennt als eine von drei Engstellen, dass zwischen einem erzeugten Objekt und einem einsatzfähigen Asset noch Neuaufbau des Netzes (Retopologie), UV-Abwicklung (Zuordnung der Textur zur Oberfläche), Trennung der Material-Werte (PBR), Skelett, Detailstufen (LOD) und Kollisionskörper liegen.
wofuer: Aufwand für erzeugte 3D-Modelle planen.
quelle: https://arxiv.org/html/2604.23629v2
abruf: 2026-12-26
beleg: mittel
fallstricke: Der Artikel ist ein Vorabdruck; er beschreibt den Forschungsstand und misst nicht den Aufwand in deinem Spiel. Kollisionsnetze, mehrstufige LOD und Physik-Werte sind laut Artikel in keinem automatischen System enthalten.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-10
art: werkzeug
was: TRELLIS.2 erzeugt laut Projektbeschreibung aus Bildern 3D-Modelle mit PBR-Material (physikalisch begründete Oberflächenwerte); Code und Modell stehen unter MIT, getestet ist der Code bisher nur unter Linux, und nötig ist eine NVIDIA-Karte mit mindestens 24 GB Speicher.
wofuer: Lokale 3D-Erzeugung aus Bildern, wenn die Hardware reicht.
version: TRELLIS.2 (kein Release)
versionsdatum: nicht angegeben
lizenz: MIT (Code und Modell); Abhängigkeiten eigene Lizenzen
quelle: https://raw.githubusercontent.com/microsoft/TRELLIS.2/main/README.md | https://github.com/microsoft/TRELLIS.2 | https://raw.githubusercontent.com/NVlabs/nvdiffrast/main/LICENSE.txt
abruf: 2026-12-26
beleg: stark
fallstricke: Die README nennt Abhängigkeiten mit eigener Lizenz (nvdiffrast, nvdiffrec). Die Lizenz von nvdiffrast (dort zum Darstellen erzeugter Modelle genutzt) erlaubt Werk und Ableitungen nur nicht-kommerziell, also für Forschung oder Bewertung ohne Gewinnabsicht; ausgenommen sind NVIDIA und verbundene Firmen. Die Lizenz von nvdiffrec wurde nicht gelesen. Ob der eigene Ablauf diese Teile braucht, wurde nicht geprüft.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-11
art: werkzeug
was: TRELLIS (Vorgänger) erzeugt aus Text oder Bild 3D-Darstellungen einschließlich Netzen; ein fester Startwert (Seed) ist im Aufruf vorgesehen.
wofuer: 3D-Erzeugung mit 16 GB Grafikspeicher.
version: TRELLIS (kein Release)
versionsdatum: nicht angegeben
lizenz: MIT (Modelle und Großteil des Codes; einzelne Untermodule eigene Lizenzen)
quelle: https://raw.githubusercontent.com/microsoft/TRELLIS/main/README.md | https://github.com/microsoft/TRELLIS | https://raw.githubusercontent.com/microsoft/TRELLIS/main/setup.sh | https://raw.githubusercontent.com/NVlabs/nvdiffrast/main/LICENSE.txt | https://raw.githubusercontent.com/JeffreyXiang/diffoctreerast/master/LICENSE | https://raw.githubusercontent.com/nv-tlabs/FlexiCubes/main/LICENSE.txt
abruf: 2026-12-26
beleg: stark
fallstricke: Laut README nur unter Linux getestet, NVIDIA-Karte ab 16 GB; die Text-Modelle liefern weniger Detail als der Weg über ein Bild. Die README-Installation (setup.sh mit --nvdiffrast) holt nvdiffrast ohne feste Fassung, und dessen Lizenz (Stand main) erlaubt die Nutzung nur nicht-kommerziell, außer für NVIDIA und verbundene Firmen (siehe SW-T09-10). Eigene Lizenzen haben laut README auch diffoctreerast (wird mitinstalliert, laut dessen Lizenz nur für Forschung und Bewertung, nicht kommerziell) und Modified Flexicubes (verlinkt ist die Apache-2.0-Lizenz des Originals).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-12
art: fallstrick
was: Die Community-Lizenz von Hunyuan3D 2.1 (wie auch 2.0) gilt ausdrücklich nicht in der EU, im Vereinigten Königreich und in Südkorea und verbietet, Modell oder Ausgaben außerhalb des Gebiets zu nutzen oder zu verteilen.
wofuer: Vor dem Einsatz für Spiele, die in der EU entstehen oder dort vertrieben werden.
quelle: https://huggingface.co/tencent/Hunyuan3D-2.1/raw/main/LICENSE | https://huggingface.co/tencent/Hunyuan3D-2/raw/main/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Die Fassungen sind vom 2025-01-21 (2.0) und 2025-06-13 (2.1). Wer am Erscheinungstag der Version im Vormonat mehr als 1 Million monatlich aktive Nutzer über alle seine Produkte hatte, muss eine eigene Lizenz anfragen. Ausgaben beansprucht Tencent nicht, die Gebiets-Grenze nennt aber ausdrücklich auch die Ausgaben.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-13
art: werkzeug
was: Hunyuan3D 2.1 ist ein Modell-Paket für Form und PBR-Textur; laut README braucht die Form 10 GB, die Textur 21 GB und beides zusammen 29 GB Grafikspeicher.
wofuer: Hardware-Bedarf einschätzen; die Gebiets-Grenze im Fallstrick-Eintrag beachten.
version: 2.1
versionsdatum: 2025-06-13
lizenz: Tencent Hunyuan 3D 2.1 Community License
quelle: https://raw.githubusercontent.com/Tencent-Hunyuan/Hunyuan3D-2.1/main/README.md | https://huggingface.co/tencent/Hunyuan3D-2.1/raw/main/LICENSE
abruf: 2026-12-26
beleg: stark
fallstricke: Nicht in der EU, im Vereinigten Königreich und in Südkorea lizenziert.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-14
art: werkzeug
was: TripoSR baut aus einem einzelnen Bild schnell ein 3D-Modell, unter MIT, mit etwa 6 GB Grafikspeicher in der Grundeinstellung.
wofuer: Schnelle Entwürfe und Platzhalter auf kleiner Hardware.
version: nicht erhoben (kein Release)
versionsdatum: nicht angegeben
lizenz: MIT
quelle: https://raw.githubusercontent.com/VAST-AI-Research/TripoSR/main/README.md | https://github.com/VAST-AI-Research/TripoSR
abruf: 2026-12-26
beleg: stark
fallstricke: Die README nennt eine Option für Textur statt Vertex-Farben; die Geschwindigkeits-Angabe gilt für eine Server-Grafikkarte.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-15
art: werkzeug
was: Stable Fast 3D baut aus einem Bild ein Netz mit UV-Abwicklung, herausgerechneter Beleuchtung in der Farbtextur und wahlweisem Neuaufbau als Dreiecks- oder Vierecks-Netz.
wofuer: Wenn eine Textur ohne eingebackenes Licht gebraucht wird.
version: nicht erhoben (kein Release)
versionsdatum: nicht angegeben
lizenz: Stability AI Community License
quelle: https://raw.githubusercontent.com/Stability-AI/stable-fast-3d/main/README.md | https://raw.githubusercontent.com/Stability-AI/stable-fast-3d/main/LICENSE.md
abruf: 2026-12-26
beleg: schwach
fallstricke: Die Qualität ist Selbstauskunft des Anbieters. Die Community License (Stand 2024-07-05) ist bis 1 Million US-Dollar Jahresumsatz kostenlos (gezählt wird der gesamte Umsatz samt verbundener Firmen, nicht nur der mit dem Modell) und verlangt bei gewerblicher Nutzung eine Anmeldung; wer das Modell, Ableitungen oder ein Produkt, das sie enthält, weitergibt, muss Lizenz und Hinweis beilegen und „Powered by Stability AI“ zeigen. Beim Vierecks-Netz wird für GLB in Dreiecke zerlegt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-16
art: arbeitsweg
was: Meshy bietet einen eigenen Neuaufbau des Netzes mit Zielzahl der Flächen und Wahl zwischen Vierecks- und Dreiecks-Netz; bei Text-zu-3D ist der Neuaufbau standardmäßig aus (bei meshy-6-lite an), und die Smart-Topology-Modelle beachten diesen Schalter nicht.
wofuer: Dienst-Erzeugnisse auf ein Flächen-Budget bringen.
quelle: https://docs.meshy.ai/en/api/remesh | https://docs.meshy.ai/en/api/text-to-3d
abruf: 2026-12-26
beleg: stark
fallstricke: Die erreichte Flächenzahl kann laut Doku je nach Geometrie vom Ziel abweichen; nach dem Neuaufbau Textur und Form prüfen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-17
art: werkzeug
was: Meshy ist ein Dienst für 3D aus Text oder Bild; die Schnittstelle (API) braucht mindestens den Pro-Tarif.
wofuer: Entscheidung, ob ein Dienst statt lokaler Modelle genutzt wird.
version: Text-to-3D-API, Standardmodell „latest“ = Meshy 7.5
versionsdatum: nicht angegeben
lizenz: Dienst-Bedingungen; Ausgabe je Tarif (CC BY 4.0 oder privat)
quelle: https://docs.meshy.ai/en/api/pricing | https://help.meshy.ai/en/articles/9992001-can-i-use-my-generated-assets-for-commercial-projects | https://www.meshy.ai/terms-of-use | https://docs.meshy.ai/en/api/text-to-3d
abruf: 2026-12-26
beleg: stark
fallstricke: Es zählt der Tarif beim Erzeugen. Gratis: laut Hilfe-Artikel unter CC BY 4.0 an den Nutzer lizenziert, gewerblich mit Nennung von Meshy; laut Nutzungsbedingungen gehört die Ausgabe dabei Meshy. Bezahlt: keine Nennung nötig, Eigentum beim Nutzer, soweit das Recht es zulässt, laut Hilfe-Artikel nur wenn nicht in der Community veröffentlicht und die Vorlagen keine fremden Rechte verletzen. Die Bedingungen nennen als Stand den 2027-01-01 (nach dem Abruftag); vor Nutzung neu lesen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-18
art: fallstrick
was: Laut einem Einzelbericht vom 2026-12-14, der die Tripo-Nutzungsbedingungen (Stand 2026-11-13, Abschnitt 5.2.1) zitiert, sind Ausgaben ohne bezahlten Tarif standardmäßig öffentlich, und der Nutzer verzichtet bei Ausgaben, über die er verfügen darf, soweit gesetzlich zulässig auf die Urheber- und verwandten Rechte zugunsten aller, weltweit, dauerhaft und auch für gewerbliche Nutzung.
wofuer: Vor Gratis-Erzeugungen für ein Spiel, dessen Modelle nicht für alle frei sein sollen.
quelle: https://marcandrews.com/tripo-commercial-use-2026-can-you-sell-a-game-with-tripo-models/
abruf: 2026-12-26
beleg: schwach
fallstricke: Die Tripo-Seiten selbst ließen sich nicht öffnen (HTTP 403), dort nachlesen. Laut Bericht: hochgeladene Vorlagen sind vom Verzicht ausgenommen; ein späterer Bezahltarif, Löschen oder Ändern der Sichtbarkeit nimmt ihn nicht zurück; bei Bezahltarif bleiben die Rechte beim Nutzer; Preisübersicht (Gratis: keine gewerbliche Nutzung) und Produkt-Doku (gewerblich mit Nennung, Eigentum bei Tripo) widersprechen den Bedingungen. Der Bericht enthält Werbe-Links.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Ton

```spielwissen
kennung: SW-T09-19
art: werkzeug
was: ElevenLabs Sound Effects erzeugt Geräusche aus Text mit 0,1 bis 30 Sekunden Länge, wahlweise als Schleife; MP3 für alle, WAV mit 48 kHz für Geräusche ohne Schleife.
wofuer: Effekte für Spiele, wenn ein Dienst genutzt werden darf.
version: eleven_text_to_sound_v3
versionsdatum: nicht angegeben
lizenz: Dienst-Bedingungen (ElevenCreative Terms, 2026-12-18)
quelle: https://elevenlabs.io/docs/overview/capabilities/sound-effects | https://elevenlabs.io/sound-effects-terms
abruf: 2026-12-26
beleg: stark
fallstricke: Modell eleven_text_to_sound_v2 ist abgekündigt (Entfernung am 2027-03-01), und laut Doku das Standardmodell, deshalb die Modell-Kennung ausdrücklich setzen. Die Doku nennt an einer Stelle Schleifen für Effekte über 30 Sekunden bei 30 Sekunden Höchstlänge; das passt nicht zusammen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-20
art: fallstrick
was: Die ElevenCreative-Bedingungen erlauben Sound-Effect-Ausgaben nur zusammen mit anderem Material (etwa in einem Spiel) und verbieten im Übrigen, sie einzeln zu verkaufen, weiterzugeben oder als Klang-Bibliothek anzubieten; gewerblich nur mit entsprechendem Tarif; ausgenommen sind das freiwillige Teilen in der Community-Bibliothek des Anbieters und schriftlich Erlaubtes.
wofuer: Spiele mit Modding-Paketen oder frei herunterladbaren Ton-Dateien prüfen.
quelle: https://elevenlabs.io/sound-effects-terms | https://elevenlabs.io/terms-of-use-eu
abruf: 2026-12-26
beleg: stark
fallstricke: Die allgemeinen Bedingungen (EWR-Fassung, 2026-10-09) beschränken Gratis-Nutzer auf nicht-kommerzielle Zwecke. Für den EWR, die Schweiz und das Vereinigte Königreich gilt eine eigene Fassung der Bedingungen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-21
art: fallstrick
was: Bei ElevenLabs Music (Bedingungen 2026-10-09) sind „Studio Games“ (veröffentlichte Spiele, die auf irgendeine Art Geld einbringen und keine Indie-Spiele sind) in den Stufen Free bis Enterprise Music Lite ausgenommen; als Indie-Spiel gilt eines mit unter 500.000 US-Dollar Erlös seit Erscheinen, dessen Entwickler oder Herausgeber im letzten Geschäftsjahr unter 1 Million US-Dollar Erlös aus allen Spielen hatte (jeweils netto, mit verbundenen Firmen).
wofuer: Vor KI-Musik von diesem Dienst in einem Spiel, das Geld verdienen kann.
quelle: https://elevenlabs.io/music-terms | https://elevenlabs.io/terms-of-use-eu
abruf: 2026-12-26
beleg: stark
fallstricke: Wächst das Spiel über die Grenze, bleiben 60 Tage für einen passenden Tarif; bis dahin verteilte Kopien dürfen die Musik behalten. Die Free-Spalte verlangt Nennung und erlaubt keinen Download, die allgemeinen Bedingungen (EWR-Fassung) erlauben Gratis-Nutzern nur nicht-kommerzielle Nutzung. Free bis Pro gelten nur für Einzelpersonen, Scale für unter 10 und Business für unter 50 Beschäftigte.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-22
art: fallstrick
was: Bei Suno (Bedingungen gültig ab 2026-09-03) dürfen Gratis-Ausgaben nur persönlich und nicht-kommerziell genutzt werden; gewerblich verwertbar ist laut Bedingungen nur eine Ausgabe, die über einen zugelassenen Download im Rahmen des Tarif-Kontingents bezogen wurde.
wofuer: Musik für Spiele von Suno.
quelle: https://suno.com/terms | https://help.suno.com/en/articles/2416769 | https://www.musicbusinessworldwide.com/warner-music-group-settles-with-suno/
abruf: 2026-12-26
beleg: stark
fallstricke: Suno sichert nicht zu, dass an der Ausgabe ein Urheberrecht entsteht. Ein Tarif allein reicht nicht; Download je Stück festhalten. Remixe dürfen in keinem Tarif gewerblich genutzt werden. Die Rechtslage rund um den Dienst ändert sich (2025 Einigung mit Warner, neue Modelle für 2026 angekündigt).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-23
art: werkzeug
was: Stable Audio 3 erzeugt Musik und Geräusche, mit kleinen Modellen für den Prozessor (bis 120 Sekunden) und einem größeren für die Grafikkarte (bis 380 Sekunden); Abschnitte lassen sich neu erzeugen oder fortsetzen.
wofuer: Lokale Ton-Erzeugung, auch ohne Grafikkarte.
version: 3 (kein Release abgefragt)
versionsdatum: nicht angegeben
lizenz: Code MIT; Gewichte Stability AI Community License
quelle: https://raw.githubusercontent.com/Stability-AI/stable-audio-3/main/README.md | https://github.com/Stability-AI/stable-audio-3 | https://stability.ai/community-license-agreement
abruf: 2026-12-26
beleg: stark
fallstricke: Die Gewichte fallen unter die Stability AI Community License: kostenlos gewerblich nur unter 1 Million US-Dollar Jahresumsatz und mit Anmeldung; wer Modell, Ableitungen oder ein Produkt, das sie enthält, weitergibt, muss Lizenz und Hinweis beilegen und „Powered by Stability AI“ zeigen. Ausgaben gehören laut Lizenz dem Nutzer, soweit das Recht es zulässt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-24
art: werkzeug
was: ACE-Step 1.5 ist ein lokales Musikmodell, laut README mit unter 4 GB Grafikspeicher lauffähig (die größeren XL-Varianten ab 12 GB) und mit eigenem Stil-Training (LoRA) aus wenigen Stücken.
wofuer: Lokale Musik mit eigenem Klang.
version: v0.1.8
versionsdatum: 2026-05-18
lizenz: MIT (Repository)
quelle: https://raw.githubusercontent.com/ace-step/ACE-Step-1.5/main/README.md | https://github.com/ace-step/ACE-Step-1.5 | https://github.com/ace-step/ACE-Step-1.5/releases/tag/v0.1.8
abruf: 2026-12-26
beleg: schwach
fallstricke: Qualitäts- und Tempo-Angaben sind Selbstauskunft; die Lizenz wurde nur für das Repository abgelesen, die der Gewichte und Trainings-Stücke vorher prüfen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-25
art: fallstrick
was: Bei AudioCraft (MusicGen, AudioGen) steht der Code unter MIT, die Gewichte aber unter CC BY-NC 4.0 (keine gewerbliche Nutzung).
wofuer: Vor lokaler Musik- oder Geräusch-Erzeugung mit diesen Modellen.
quelle: https://raw.githubusercontent.com/facebookresearch/audiocraft/main/README.md
abruf: 2026-12-26
beleg: stark
fallstricke: Code-Lizenz und Gewichts-Lizenz getrennt festhalten; das gilt für andere Modelle ebenso zu prüfen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-26
art: arbeitsweg
was: Erzeugte Musik läuft selten von selbst als Schleife; ein Praxisbericht empfiehlt, auf ganze Takte zu schneiden, das Ende in den Anfang überzublenden, die Naht zu prüfen, OGG oder WAV statt MP3 auszuliefern und der Engine einen Schleifenpunkt zu geben.
wofuer: Hintergrundmusik in Spielen.
quelle: https://hackernoon.com/how-to-turn-an-ai-generated-track-into-a-seamless-game-loop-with-ffmpeg-godot-unity-and-web-audio
abruf: 2026-12-26
beleg: schwach
fallstricke: Ein Bericht eines Anbieters eines Musik-Dienstes. MP3 fügt Stille an (Verzögerung und Auffüllung), was die Naht hörbar macht.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Stil-Drift

```spielwissen
kennung: SW-T09-27
art: werkzeug
was: IP-Adapter gibt einem Bildmodell ein Referenzbild als Vorgabe mit, ohne das Grundmodell neu zu trainieren; die Stärke ist als Zahl einstellbar.
wofuer: Gleichen Stil oder gleiche Figur über viele erzeugte Bilder halten.
version: nicht erhoben (kein Release)
versionsdatum: nicht angegeben
lizenz: Apache-2.0
quelle: https://arxiv.org/abs/2308.06721 | https://huggingface.co/docs/diffusers/main/en/using-diffusers/ip_adapter | https://github.com/tencent-ailab/IP-Adapter | https://dev.to/sm1ck/character-consistency-in-ai-image-generation-where-prompts-break-down-and-lora-helps-320b
abruf: 2026-12-26
beleg: stark
fallstricke: Kein Release, letzter Stand des Original-Repositorys laut Abfrage 2024-06-28. Ein Praxisbericht meldet, dass Licht, Kleidung und Hintergrund der Vorlage mit übertragen werden können.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-28
art: werkzeug
was: LoRA ist ein kleines Zusatz-Training, das nur wenige neue Gewichte lernt und die Grundgewichte einfriert; kohya sd-scripts ist ein Werkzeug dafür bei Bildmodellen.
wofuer: Eigenen Stil oder eine Figur dauerhaft in ein Modell bringen.
version: v0.13.1
versionsdatum: 2026-11-23
lizenz: Apache-2.0 (Großteil der Skripte; Teile eigene Lizenzen)
quelle: https://arxiv.org/abs/2106.09685 | https://raw.githubusercontent.com/kohya-ss/sd-scripts/main/README.md | https://github.com/kohya-ss/sd-scripts | https://github.com/kohya-ss/sd-scripts/releases/tag/v0.13.1
abruf: 2026-12-26
beleg: stark
fallstricke: Die Studie zu LoRA untersucht Sprachmodelle; die Nutzung für Bildmodelle zeigt das Werkzeug. Trainingsbilder und ihre Rechte festhalten (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-29
art: arbeitsweg
was: DreamBooth und Textual Inversion lernen einen Gegenstand oder Stil aus wenigen Beispielbildern (Textual Inversion: 3 bis 5) über ein eigenes Wort im Prompt.
wofuer: Alternativen zu LoRA, wenn wenige Vorlagen vorliegen.
quelle: https://arxiv.org/abs/2208.01618 | https://huggingface.co/docs/diffusers/main/en/training/dreambooth
abruf: 2026-12-26
beleg: stark
fallstricke: DreamBooth ist laut Doku sehr empfindlich gegen Trainings-Einstellungen und passt sich leicht zu eng an die Beispiele an (Overfitting).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-30
art: erkenntnis
was: Einheitlichen Stil über eine Reihe erzeugter Bilder zu halten, nennen Forschungsarbeiten als schwierig: StyleAligned teilt dafür Aufmerksamkeit zwischen den Bildern, und ConsisLoRA nennt für LoRA-Stilübertragung aus einem Bild uneinheitlichen Inhalt, verfehlten Stil und Durchsickern von Vorlagen-Inhalt als Probleme, die es verringern will.
wofuer: Vor der Annahme, ein Stil-LoRA oder ein Referenzbild löse Stil-Drift allein.
quelle: https://arxiv.org/abs/2312.02133 | https://arxiv.org/abs/2503.10614
abruf: 2026-12-26
beleg: mittel
fallstricke: Beide Arbeiten messen an eigenen Testsätzen, nicht an Spiel-Grafiksätzen. Gelesen wurden nur die Zusammenfassungen.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-31
art: arbeitsweg
was: Eigener Vorschlag: Vor der Serien-Erzeugung ein festes Referenz-Blatt (Palette, Licht, Linienstärke, Maßstab) und eine Testreihe anlegen und jedes neue Modell oder jede neue Einstellung an derselben Testreihe prüfen.
wofuer: Spiele mit vielen erzeugten Assets über lange Zeit.
quelle: https://docs.meshy.ai/en/api/deprecations
abruf: 2026-12-26
beleg: schwach
fallstricke: Eigener Schluss; die Quelle trägt nur, dass ein Nachfolge-Modell andere Ergebnisse liefern kann.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-32
art: luecke
was: Gemessene Stil-Drift über einen ganzen Spiel-Grafiksatz: gesucht mit ⟨style consistency LoRA reference image IP-Adapter game asset pipeline style drift practitioner report⟩, nichts gefunden (gefunden nur Forschung an eigenen Testsätzen und Einzelberichte).
wofuer: Wer Stil-Drift mit Zahlen begründen will, findet hier keine.
quelle: https://arxiv.org/abs/2503.10614
abruf: 2026-12-26
beleg: schwach
fallstricke: Die Suche war kurz; eine Studie kann existieren.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

## Herkunft und Protokoll je Asset

```spielwissen
kennung: SW-T09-01
art: arbeitsweg
was: Je erzeugtem Asset einen Katalog-Eintrag führen (etwa ein Bild-Katalog mit den Erzeugnissen externer Generatoren).
wofuer: Spiele, die Bilder oder Modelle mit KI erzeugen.
quelle: https://www.tripo3d.ai/blog/explore/style-guides-for-ai-generated-3d-asset-packs (trägt nur den Stil-Drift im Fallstrick) | eigene Erfahrung, nicht öffentlich
abruf: 2026-12-29
beleg: schwach
fallstricke: Weil jedes Modell unabhängig erzeugt wird, kann der Stil zwischen Sitzungen driften (nur Anbieter-Quellen).
erprobt_in: ein eigenes Spiel (nicht öffentlich)
geprueft: 2026-12-29
```

```spielwissen
kennung: SW-T09-33
art: arbeitsweg
was: Eigener Vorschlag für den Eintrag je Asset: Datei mit Prüfsumme, Werkzeug und Modell mit Version oder Commit, Prompt und Negativ-Prompt, Startwert, Einstellungen, Vorlagebilder mit Herkunft, Tarif und Lizenzstand am Erzeugungstag, Handarbeit danach, Datum.
wofuer: Jedes Spiel mit erzeugten Assets; Grundlage für Offenlegung und spätere Nacherzeugung.
quelle: https://docs.comfy.org/development/api-development/workflow-metadata | https://help.meshy.ai/en/articles/9992001-can-i-use-my-generated-assets-for-commercial-projects
abruf: 2026-12-26
beleg: schwach
fallstricke: Eigener Schluss; die Quellen tragen nur Teile: Metadaten in Ausgaben und Rechte je nach Tarif zum Erzeugungszeitpunkt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-34
art: werkzeug
was: Die eingebauten Speicher-Knoten von ComfyUI schreiben Arbeitsablauf und Prompt-Graphen standardmäßig in PNG-, WebP-, MP4-, WebM- und Latent-Dateien (in Safetensors-Dateien nur bei Knoten, die das mitschreiben); eine Datei mit Arbeitsablauf lässt sich wieder in die Oberfläche ziehen.
wofuer: Lokale Erzeugung nachvollziehbar halten.
version: v0.50.0
versionsdatum: 2026-12-23
lizenz: GPL-3.0
quelle: https://docs.comfy.org/development/api-development/workflow-metadata | https://github.com/Comfy-Org/ComfyUI/releases/tag/v0.50.0 | https://github.com/Comfy-Org/ComfyUI
abruf: 2026-12-26
beleg: stark
fallstricke: Eine Neu-Kodierung durch andere Programme kann die Daten entfernen; mit --disable-metadata fehlen sie. Metadaten vor der Auslieferung prüfen, falls Prompts nicht mitgehen sollen (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-35
art: fallstrick
was: Gleicher Startwert heißt nicht gleiches Bild: PyTorch sichert Wiederholbarkeit nicht über Versionen, Plattformen oder zwischen Prozessor und Grafikkarte zu; Diffusers empfiehlt für Wiederholbarkeit einen Zufallsgeber auf dem Prozessor.
wofuer: Wer ein Asset später nacherzeugen will.
quelle: https://docs.pytorch.org/docs/2.9/notes/randomness.html | https://huggingface.co/docs/diffusers/main/en/using-diffusers/reusing_seeds
abruf: 2026-12-26
beleg: stark
fallstricke: Das erzeugte Original sichern, nicht nur das Rezept (eigener Schluss). Deterministische Verfahren können langsamer sein.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-36
art: arbeitsweg
was: Modell-Dateien von Hugging Face mit dem vollen Commit-Hash als revision laden und diesen Hash im Asset-Eintrag vermerken.
wofuer: Lokale Erzeugung mit Modellen, die sich auf dem Hauptzweig ändern können.
quelle: https://huggingface.co/docs/huggingface_hub/main/en/guides/download
abruf: 2026-12-26
beleg: stark
fallstricke: Laut Doku muss es der volle Hash sein, nicht die Kurzform; ohne revision wird die neueste Fassung geholt.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-37
art: fallstrick
was: Dienste schalten Modelle ab: Meshy setzt meshy-7 als Erzeugungsmodell zum 2026-12-31 und meshy-6 zum 2027-01-28 außer Betrieb, und ein Nachfolger kann andere Ergebnisse liefern.
wofuer: Spiele, die über Monate Assets im selben Stil brauchen.
quelle: https://docs.meshy.ai/en/api/deprecations | https://docs.meshy.ai/en/api/asset-retention
abruf: 2026-12-26
beleg: stark
fallstricke: Ein festes Modell statt „latest“ setzen, verhindert das Abschalten nicht.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-38
art: fallstrick
was: Ergebnisse von Diensten verschwinden: Meshy hält API-Modelle 3 Tage (Studio-Team 14 Tage, Enterprise-Kunden unbegrenzt), Replicate löscht Eingaben, Ausgaben und Dateien von API-Läufen standardmäßig nach einer Stunde, und bei fal ist die Aufbewahrung auf dem Datei-Netz je Aufruf oder Konto einstellbar.
wofuer: Jede Erzeugung über eine Schnittstelle.
quelle: https://docs.meshy.ai/en/api/asset-retention | https://replicate.com/docs/topics/predictions/data-retention | https://docs.fal.ai/documentation/model-apis/media-expiration
abruf: 2026-12-26
beleg: stark
fallstricke: Original sofort herunterladen und selbst sichern; Adressen nicht als Ablage speichern.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-39
art: erkenntnis
was: C2PA (offener Standard für signierte Herkunfts-Angaben, „Content Credentials“) zeigt, ob Angaben gültig signiert und unverändert sind, bewertet aber nicht, ob sie wahr sind.
wofuer: Herkunft ausgelieferter Bilder nachweisen.
quelle: https://c2pa.org/specifications/specifications/2.2/explainer/Explainer.html
abruf: 2026-12-26
beleg: stark
fallstricke: Die Angaben lassen sich aus der Datei entfernen; die Erklärung nennt dafür Wasserzeichen oder Fingerabdruck als Zusatz. Ein eigenes Protokoll im Projekt bleibt nötig (eigener Schluss).
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-40
art: werkzeug
was: c2pa-python ist die Python-Bibliothek der Content Authenticity Initiative zum Lesen und Schreiben von C2PA-Angaben.
wofuer: Herkunfts-Angaben in der eigenen Asset-Pipeline setzen oder prüfen.
version: 0.39.2
versionsdatum: 2026-12-18
lizenz: MIT OR Apache-2.0
quelle: https://pypi.org/pypi/c2pa-python/json | https://c2pa.org/specifications/specifications/2.2/explainer/Explainer.html
abruf: 2026-12-26
beleg: stark
fallstricke: Zum gültigen Signieren braucht es ein Zertifikat; Vertrauen hängt an der Vertrauensliste des Prüfers.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-41
art: werkzeug
was: Unreal Engine dokumentiert ein Modul AssetProvenance, dessen Einträge festhalten, welches generative Modell ein Asset erzeugt oder bearbeitet hat und welcher Prompt gestellt wurde.
wofuer: Unreal-Projekte mit erzeugten Assets.
version: Unreal Engine 5.9 (Doku-Stand)
versionsdatum: nicht angegeben
lizenz: nicht erhoben
quelle: https://dev.epicgames.com/documentation/unreal-engine/API/Plugins/AssetProvenance
abruf: 2026-12-26
beleg: stark
fallstricke: Gelesen wurde nur die API-Referenz; Reife, Einschalten und Reichweite wurden nicht geprüft.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```

```spielwissen
kennung: SW-T09-42
art: erkenntnis
was: Steam verlangt in der Inhalts-Umfrage Angaben zu KI-Inhalten, die mit dem Spiel ausgeliefert und von Spielern wahrgenommen werden (etwa Grafik, Ton, Texte, Übersetzungen), getrennt nach vorab und im laufenden Spiel erzeugt; Effizienz-Gewinne durch KI-Werkzeuge in der Entwicklung sind nicht Schwerpunkt des Abschnitts.
wofuer: Veröffentlichung auf Steam; je Asset festhalten, ob es KI-erzeugt ist.
quelle: https://partner.steamgames.com/doc/gettingstarted/contentsurvey
abruf: 2026-12-26
beleg: stark
fallstricke: Gilt für Steam; die rechtliche Tiefe steht bei T20.
erprobt_in: nicht erprobt
geprueft: 2026-12-26
```
