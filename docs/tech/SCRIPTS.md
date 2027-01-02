# Standard-Scripts / Checks — Katalog

## Abo-Preise und Aufladungen — `scripts/cockpit_abo_dienst.py` (W13 E8c, #6114)

### Windows-Aufgabe für den Abo-Dienst (E8c-4)

`tools/cockpit/abo_dienst_einrichten.ps1` richtet ausschließlich die Aufgabe
`\KS_cockpit_abo` für das aktuelle interaktive Windows-Konto ein. Pfade kommen
aus dem Skriptort, nicht aus dem Arbeitsordner. `pythonw.exe` muss im PATH liegen;
sein benachbartes `python.exe` löst Ausgabeort und Ports über den bestehenden
Sammler-Vertrag auf. Stehen mehrere `pythonw.exe` im PATH, gilt der erste
Treffer, neben dem ein `python.exe` liegt, das auch startet (`python.exe -c ""`,
Rückgabe 0); sonst der nächste. Kein Dienststart während dieser Auflösung, kein Zugriff
auf die Preisliste. Vor der echten Einrichtung die Preisliste sichern.

```powershell
# Vorschau: keine Aufgabenänderung, kein Start, keine HTTP-Anfrage
& ./tools/cockpit/abo_dienst_einrichten.ps1 -NurZeigen
# Einrichten und starten; anschließend Antwort prüfen
& ./tools/cockpit/abo_dienst_einrichten.ps1
# Nur vorhandene Aufgabe und Dienstantwort prüfen, nichts starten
& ./tools/cockpit/abo_dienst_einrichten.ps1 -Pruefen
# Nur diese Aufgabe stoppen und entfernen, andere Aufgaben bleiben bestehen
& ./tools/cockpit/abo_dienst_einrichten.ps1 -Entfernen
```

Start bei Anmeldung und jede **Minute**, `IgnoreNew` verhindert zweite Instanzen,
`Limited` statt erhöhter Rechte, interaktive Anmeldung, **0 Sekunden**
Laufzeitgrenze bedeutet unbegrenzt. Quelle: geprüfter Plan E8c-4 und Muster
Ideen-Eingang. **1.440 Startversuche pro Tag**, bei laufendem Dienst verworfen;
die Last wird erst bei der echten Einrichtung gemessen. Keine Kopie von
Zugangsdaten in Aufgabenargumente, Skript oder Protokoll.

Ist die Aufgabe schon vorhanden, wird sie vor dem Neuanlegen gestoppt und ihr
Ende abgewartet (**EndeFristSekunden = 20**, Probe alle **500 ms**, beides wie im
Muster). Läuft sie dann noch: Exit **1**, nichts wird neu eingetragen.
Nach Registrierung folgt `Start-ScheduledTask`, dann `GET /stand` mit dem
passenden `Origin` für den konfigurierten Glance-Port. Nur HTTP 200 mit einem
nichtleeren Dienstmerkmal gilt als Antwort; dessen Wert wird nie ausgegeben.
**AntwortFristSekunden = 20** wie im Muster `tools/ideen_eingang/einrichten.ps1`;
**ProbeTaktMillisekunden = 100** (BAUCH, begrenzt erneute HTTP-Proben).
PowerShell 5.1 rundet die verbleibende HTTP-Frist auf ganze Sekunden auf,
also weniger als eine Sekunde Überhang. Keine Antwort: Exit **1** mit
Protokollort, keine Erfolgsmeldung. Die Aufgabe bleibt zur Fehlersuche bestehen.
Protokoll: `<Ausgabeort>/abo_dienst_<JJJJ-MM>.jsonl`, je UTC-Monat;
Ausgabeort über `cockpit_erzeuger.ausgabeort()` wie beim Dienst.

Langfuse-Status nennt ausschließlich **gesetzt** oder **nicht gesetzt**:
Geprüft werden nur registrierte Variablennamen der Benutzer-/Maschinenumgebung
(`LANGFUSE_BASE_URL`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`), niemals
Werte. Beide Cockpit-Aufgaben müssen unter demselben Konto laufen. Die Präsenz
von Namen beweist weder nichtleere Werte noch die bereits vom Aufgabenplaner
geerbte Umgebung; reine Terminal-Variablen reichen nicht. Bei der echten
Einrichtung deshalb die Umgebung gegenüber `KS_cockpit_takt`, Langfuse-Nachlauf,
bytegleiche Preisliste und Rückkehr nach Dienstende prüfen/messen. Das ist
hier nicht durchgeführt. Entfernen stoppt zuerst die eigene Aufgabe; die Seite
bleibt als Leseansicht mit Ausfallhinweis erhalten. Fehlende Aufgabe beim
Prüfen ergibt einen Fehler; `-Entfernen` ohne Aufgabe meldet „war nicht
eingerichtet“ mit Exit 0. Jeder andere Fehler der Aufgabenplanung ergibt Exit 1.

Tests: `python -m pytest tests/test_cockpit_abo_einrichten.py --durations=10`.
Der echte PowerShell-Kontrollfluss läuft mit ersetzter Aufgabenplaner- und
HTTP-Grenze; kein Test legt Aufgaben an oder startet den Dienst dauerhaft.

### Lokaler Abo-Dienst (E8c-2)

- Zweck: `scripts/cockpit_abo_dienst.py` liefert den Stand für „Was Du zahlst“
  und nimmt genau neun feste Aktionen an. Schreiben der Liste ausschließlich
  über `cockpit_realkosten.ausfuehren()`. Der vollständige JSON-Vertrag steht
  im Modul-Kopf; Browser-Seite siehe E8c-3 unten. Windows-Aufgabe siehe E8c-4.
- Start: `python scripts/cockpit_abo_dienst.py` (auch `pythonw` möglich).
  Ausgabeort wie der Sammler über `KS_COCKPIT_ORDNER`, Preisliste über den
  vorhandenen Ablagevertrag (`KS_ABLAGE_ORDNER` nur in Tests umlenken).
  Nur `127.0.0.1`, Dienst-Port **47932**, über `KS_ABO_PORT` änderbar;
  Glance-Port **8080** (Vorgabe aus `cockpit_erzeuger.PORT`), über `KS_COCKPIT_PORT` änderbar. Ungültig oder belegt:
  Exit **1** mit Grund in `abo_dienst_<JJJJ-MM>.jsonl`, kein Ersatz-Port.
  Leere Port-Variablen gelten als ungesetzt. Der Vorgabe-Dienst-Port steht nur
  in `cockpit_erzeuger.ABO_PORT`; ein falscher Port meldet im Sammler einen
  Seiten-Schreibfehler, ohne andere Quellen anzuhalten.
  Orca-Pfad wie im Takt über `orca_fuer_kind()`; keine eigene Orca-Abfrage
  des Diensts, `konten_orca` stammt aus der letzten Quellenhülle (optional,
  unbekannt ist `null`, nie eine erfundene 0).
- Schutz: Host genau einmal, exakt `127.0.0.1:<Dienst-Port>`; Origin genau
  einmal und exakt `http://127.0.0.1:<Glance-Port>` oder `http://localhost:<Glance-Port>`,
  auch beim Lesen. Freigabe nur dieser Herkunft, nie `*`. Pro Start neues
  Merkmal, nur in `GET /stand`, Pflicht in `X-KS-Merkmal` bei `POST /eingabe`.
  `OPTIONS` nur für diese beiden Pfade. Nur JSON, höchstens **2048 Byte**
  und **80 Zeichen je Feld** (W13 Schutz-Wertetabelle, BAUCH; längere Eingaben
  abgewiesen). Hängende Verbindung endet nach **10 s** (W13, BAUCH, Schaden:
  aufgestaute Verbindungen); die Frist umfasst Kopf und Körper insgesamt,
  auch bei tröpfelnden Bytes (Leserichtung am Socket wird beendet). Eine laufende
  Speicherung und ihre Antwort werden nicht abgeschnitten. Parallele Anfragen
  laufen unabhängig. Vor frühen
  Ablehnungen wird der Körper bis zur Bytegrenze gelesen und verworfen,
  innerhalb derselben Verbindungsfrist, auch bei getrenntem Kopf und Körper.
- Wirkung: je Eingabe ein Zeitpunkt für Vorprüfung, Berlin-Tag und Journal;
  Kennung bleibt unter dem Ablage-Schloss eindeutig. Gleiche Zahlung fragt
  nach, zukünftiger Zahltag wird abgewiesen. Die Antwort enthält den neuen
  Stand und die letzten **acht** Eingaben (Entwurf A), ohne Journal-Snapshots.
  Die eigene Bestätigung kommt unter dem Schreibschloss aus `ausfuehren(…,
  bestaetigung=…)`, nicht aus einer späteren fremden Eingabe. Alte, nicht
  deutbare Journal-Einträge erscheinen neutral ohne Rückgängig; erst kürzen,
  dann formulieren. Eine defekte Übersicht sperrt die Eingabe nicht; nur eine
  unlesbare Preisliste wird als solche gemeldet. Unbekannte Fehlertexte ergeben
  eine neutrale Meldung und ein festes Protokoll-Ereignis, nie rohe Befehle.
  Abo-Zeilen: heute laufender, sonst nächster geplanter, sonst jüngster beendeter
  Preis; weitere Wechsel im Monat, Pläne, Lücken und Ende stehen dabei
  (`abo_zeile()`). Erstpreis-Aufgaben tragen den Abschnittsbeginn (`ab`,
  beim Senden leer für ohne Beginn); unter dem Schloss wird geprüft, dass
  genau dort noch der Preis fehlt. Neues Abo mit gleichem Namen wird nur bei
  überschneidender Laufzeit abgewiesen. Aufladungs-Aufgaben und Monatsrechnung
  verwenden gemeinsam `aufladungen_erwartet()`. `keine` sendet den angezeigten
  Monat als `monat` (JJJJ-MM); der laufende und vergangene Monate werden
  gespeichert, ein kommender wird unter dem Schloss abgewiesen (`art=monat`),
  die Seite liest dann neu. Anbieter-Schreibweisen
  werden im Dienst unter demselben Schloss gegen alle bekannten Anbieter abgeglichen.
  Ein vorhandenes Konto ohne Preis erzeugt nur die Erstpreis-, keine Neu-Aufgabe.
  Kontenvergleich (`konten_vergleich()`, nur laufender Monat, bekannte Zahl):
  Zählt Orca mehr Claude-Konten, als Abos laufen, aber höchstens so viele wie
  laufende plus nicht laufende Bezeichnungen (beendet, pausiert, erst geplant;
  je Bezeichnung einmal), kommt keine Preis-Frage, sondern `konten_hinweis`: Die
  Seite nennt diese Abos und „Neues Abo“ statt „Alles eingetragen.“. Darüber
  bleibt die Frage, mit der Zahl der fehlenden Konten. Kacheln und Rechenkern
  vergleichen weiter nur Konten und Preise.
  Verlauf: `ruecknehmbar` und `zurueckgenommen` sind unabhängige Felder; nur sicher
  zurückgenommene Zeilen tragen diesen Text. `anzeigezeit` ist ISO mit Zone oder
  null („Zeit unbekannt“); `zeit` bleibt die unveränderte Kennung. Abhängige
  Rücknahmen liefern `blockierende_eingabe` mit `zeit`, `eingabe`, `art` aus
  `ausfuehren(abweisung_details=...)`, dazu Alltagstext mit Eingabetag.
  Entfernte Preisabschnitte aus `verworfene_abos` werden in der Speicherbestätigung
  genannt; ein erstmals gefüllter leerer Preis zählt nicht als entfernt.
  Der Fehler-Vorsatz entsteht ausschließlich im Dienst.
  Ein Betrag über **2.000 €** (`RUECKFRAGE_AB_EUR`, BAUCH, Tippfehler-Schutz)
  wird mit 409 `art=hoch` einmal nachgefragt; bestätigt wird mit dem wahlfreien
  Feld `betrag_bestaetigt=ja`. Ein Ende vor dem Beginn eines Abos hat eine eigene
  Meldung. Ein erst geplantes Abo trägt `absage_bis` (Tag vor dem Beginn der
  Reihe, sonst `null`): „Doch nicht“ sendet damit die Aktion `absagen`
  (Felder `anbieter`, `name`, `bis`), auch nach späteren Preisänderungen. Der
  Dienst prüft unter dem Schloss, dass die Reihe noch ganz in der Zukunft
  liegt, sonst 422 „Dieses Abo läuft inzwischen. Bitte neu ansehen.“ ohne
  Schreiben; geschrieben wird der Befehl `ende`. Meldung „Abgesagt: <Abo>“, im
  Verlauf „<Abo> abgesagt“. `aufladbar` ändert die Absage nicht: Ein nicht
  bekannter Anbieter ohne jedes Abo und jede Aufladung zählt weder in
  `monatskosten()` noch in `aufladungen_erwartet()` (kein fehlender Preis, keine
  Aufgabe); eine Aufladung bleibt möglich und macht ihn wieder sichtbar.
  `ende` trägt je Zeile das Ende der ganzen Reihe (sonst `null`).
  Bei `preis` steht ein Preis desselben Abos mit demselben Beginn als
  „(vorher 29 €)“ hinter der Bestätigung; „Dabei weggefallen“ nennt nur Preise,
  die der neue nicht genau ersetzt (anderer Zeitraum oder anderes Abo).
  Rücknahmen nennen im Verlauf ihr Ziel („Zurückgenommen: …“,
  „Wiederhergestellt: …“). Die Seite liest unmittelbar vor jedem Senden den Stand:
  kommt keine Verbindung zustande, ist nichts gesendet („Nicht gespeichert“).
  Fehler davor: „Nicht gespeichert“; Abbruch während Schreiben: „Unklar, ob
  gespeichert, bitte unter Letzte Eingaben nachsehen“; bestätigter Erfolg mit
  Anzeigefehler: „Gespeichert, aber die Anzeige ließ sich nicht erneuern“.
  Nur eine ausdrückliche Merkmal-Abweisung darf die spätere Seite einmal
  wiederholen; andere Fehler niemals still wiederholen. Kommt „gespeichert“ ohne
  neuen Stand, liest die Seite nach wie bei „unklar“. Während des Speicherns
  meldet derselbe Auftrag von derselben Stelle (Doppelklick) nur „Speichern läuft
  noch.“, die Meldung verschwindet mit dem Ende des Speicherns; jeder andere, auch
  gleicher Inhalt aus einem anderen Formular, wird als noch nicht gespeicherte
  zweite Eingabe gemeldet. Ist eine solche vorgemerkt, ersetzt ein Doppelklick
  deren Meldung nicht, und sie wird auch bei Feldfehler oder Rückfrage genannt.
  Trifft die Aktion `preis` einen Abschnitt ohne Preis, auf den ein schon
  begonnener mit eigenem Preis folgt, gilt der Preis ab dessen Beginn; der leere
  bleibt als Frage offen. Der Befehl `preis` und die Aktion `erstpreis` bleiben.
- Übersicht: sofort nur `preisliste` und `rk_zahlt` mit `preisteil()` /
  `preiskachel()` nachziehen, an `rk_bringt` „neuer Preis wird noch eingerechnet“
  anhängen. Dann höchstens ein laufender und ein folgender Quellenlauf über
  `sammeln_quelle('realkosten', ...)`; unveränderte Quellgrenze **120 s**
  (Erzeuger V2). Dieselbe `realkosten.lock` schützt nur Lesen, Zusammenführen
  und Schreiben der Datei, im Takt wie im Dienst; nie den Quellprozess.
  Vor jedem Austausch setzt der Sammler den Preisteil aus der jetzt gültigen
  Liste mit `preisteil()` / `preiskachel()` neu ein, auch im Quellenfehlerweg.
  Ein Lauf gilt nur als überholt, wenn der gespeicherte `versuch_um` nach seinem
  Beginn und nicht nach „jetzt“ liegt (zurückgestellte Uhr friert nichts ein).
  Scheitert schon der erste Preisschritt, startet der Quellenlauf nicht.
  Ohne Langfuse erledigt der nächste geglückte Sofortschritt einen früheren
  Übersichts-Fehler.
  Hat sich die Liste seit Laufbeginn geändert, bleibt an `rk_bringt` der Hinweis
  „neuer Preis wird noch eingerechnet“. Ein erfolgreicher Folgelauf mit seit
  Beginn unveränderter Liste entfernt ihn. Ein Ausfall allein behauptet keinen
  neuen Preis: im Fehlerweg wird mit dem Preisstand der letzten guten Hülle
  verglichen und ein schon ausstehender Hinweis erhalten. Ein defekter Preisschritt
  macht nur diese Quelle zu „ausgefallen“ und bewahrt ihre letzte gute Hülle;
  der Gesamtindex läuft weiter. Die Kontenzahl-Abfrage liegt außerhalb des
  eigenen Langfuse-Budgets. Eine beim Zusammenführen unlesbare
  Liste ergibt wie beim Quellenleser einen unlesbaren Preisteil, keine Summe.
  Ausnahme: Stammen die zusammengeführten Daten aus der letzten guten Hülle
  (Quellenfehler oder überholter Lauf), sagt nur `rk_zahlt`, dass die Liste
  nicht lesbar ist; `preisliste`, Verhältnisse, Annahme und `rk_bringt`, also
  der Ertrag, bleiben stehen.
  Dienst-Stand, Takt und Quellenlauf lesen die Preisliste unter dem
  Schreib-Schloss (`lade_preisliste_gesperrt()`), damit kein offener Leser eine
  Eingabe scheitern lässt.
  Sind alle Anbieter eingetragen, läuft aber im Monat kein Abo und ist nichts
  aufgeladen, nennt `/stand` **0 €** (Summe und Abo-Zwischensummen); `null`
  („noch offen“) bleibt, solange ein Preis oder Eintrag fehlt.
  Der Sofortschritt schreibt die neue Summe vor der Antwort; er wartet weiterhin
  **0 s** auf die kurze Dateisperre (`SOFORT_SPERR_WARTEN_S`; Nachbesserung 1:
  höchstens 1 s). Nur im Störfall einer belegten Dateisperre meldet die Antwort
  „Die Übersicht rechnet gerade nach“. Der vorgemerkte Arbeiter holt den
  Preisschritt nach, auch ohne Langfuse.
  `eingabe_sperre` umfasst nur das Schreiben. `index.json` bleibt unberührt.
  Ohne Langfuse-Zugang kein voller Lauf und keine Überschreibung guter
  Ertragszahlen; Hinweis „Was das Abo bringt rechnet in spätestens 15 Minuten
  nach.“, wenn der letzte Lauf der Quelle (`versuch_um`) höchstens einen Takt alt
  ist, sonst „rechnet später nach“.
  Beim geordneten Ende wartet der Dienst auf den Nachzug höchstens die
  Quellgrenze plus **10 s** (`NACHZUG_ENDE_S`, BAUCH; Schaden: eine gehaltene
  Dateisperre ließe ihn nie enden) und protokolliert sonst
  `nachzug_ende_unbestimmt`.
- Protokoll: `abo_dienst_<JJJJ-MM>.jsonl` im Ausgabeort, nur Zeit und feste
  Ereignisse/Statuscodes (beim Startfehler zusätzlich ein fester Grund), keine
  Namen, Beträge, Merkmale oder Anfrageinhalte. Ist das Protokoll nicht
  schreibbar, melden folgende HTTP-Antworten das im Feld `hinweise`; eine
  Speicherantwort reißt deswegen nicht ab, es gibt keinen stillen Ersatzort.
  Änderungen der geladenen Dienst-Dateien beenden den Dienst geordnet nach
  laufenden Anfragen/Nachzug; Prüfung alle **0,5 s** (Python-
  `serve_forever`-Standard, keine Anfrage wird dafür abgebrochen).
- Rückweg: Dienst nicht mehr starten/beenden; Leseseite und Preisliste bleiben.
  Kein Installieren einer Aufgabe, keine Anmeldung, kein Löschen von Daten.
  Tests: die vier Dateien `test_cockpit_{abo_dienst,erzeuger,realkosten,realkosten_quelle}.py`,
  unabhängige Dateien mit höchstens drei Prozessen. Browser und Windows-Betrieb
  sind damit ausdrücklich nicht abgenommen.

- Gezeigter Monat (E8c-8): `GET /stand` und `POST /eingabe` nehmen die
  Kopfzeile `X-KS-Monat: JJJJ-MM`, die `OPTIONS`-Vorabfrage erlaubt sie. Sie
  wählt nur die Anzeige, nie das Geschriebene; falsche Form oder doppelt ergibt
  400 vor jedem Schreiben. Fehlt sie oder liegt der Monat außerhalb der
  Reichweite, kommt der laufende. Reichweite: Vormonat oder der frühere erste
  Monat mit Eintrag (Abo-Beginn, Aufladung, „Es gab keine“) bis Folgemonat; Abos
  ohne Beginn verschieben sie nicht. Die Felder `gezeigt`, `lage`, `zurueck`,
  `vor` samt Namen stehen im Modul-Kopf. Die Summe eines Monats kommt aus
  `monatskosten()`, für den kommenden Monat ohne Aufladungen (auch künftig
  datierte); die Abo-Zeilen anderer Monate (`monats_zeile()`) zeigen den
  Abschnitt, den diese zählt. Jede angefangene Eingabe gehört zu dem Monat, in
  dem sie begonnen wurde; zeigt die Seite einen anderen, bleibt sie nur lesbar
  mit „Diese Eingabe gehört zu …“ und „Verwerfen“. Ein anderer Monat heißt nur
  vollständig, wenn `monatskosten()` keine Lücke meldet (vergangen: `belastbar`,
  kommend: kein Anbieter ohne `abo_eur`). In einem vergangenen Monat steht jeder
  aufladbare Anbieter mit irgendeinem Abo oder irgendeiner Aufladung mit seiner
  Aufladungs-Zeile (`nachtragbar`); wird keine erwartet (`erwartet`), steht dort
  „keine eingetragen“. Ein geleertes Feld der Preis-Frage gilt nicht als
  angefangen. Wechselt der laufende Monat, gilt der Rechenweg als veraltet („Stand vom
  Vormonat“; nach einer Eingabe bleibt „Stand vor Deiner letzten Eingabe“).
  Stecken in der Summe eines vergangenen Monats Abos ohne eingetragenen Beginn,
  nennt die Seite sie statt „Alles eingetragen.“ („Ohne eingetragenen Beginn
  mitgezählt: …“, bei Lücken nach „Mindestens, …“). Ein Pfeil schickt immer den
  angeklickten Monat mit, auch den laufenden; nur „Heute“ lässt die Kopfzeile weg.
  Monatsnamen in Meldung und Verlauf tragen ein fremdes Jahr. Gemessen am Dienst mit Wegwerf-Liste (40 Läufe,
  Median): Vorabfrage **1,3 ms**, Leseabfrage **3 ms**; im laufenden Monat
  entsteht keine Vorabfrage fürs Lesen. Kein Lauf im Hintergrund.

### Abo-Eingabe im Cockpit (E8c-3)

- Auf `/rk_zahlt-detail` zeichnet `assets/abo_eingabe.js` Entwurf A innerhalb
  der echten Navigation; die bisherige Leseansicht bleibt unter „Alle Einträge
  und Rechenweg“. Nach einer Änderung trägt das Fach sichtbar „Stand vor Deiner
  letzten Eingabe“ (nach einem Monatswechsel der Uhr „Stand vom Vormonat“),
  ohne Neuladen und ohne Getipptes zu verwerfen.
  Auf jeder anderen Seite endet das Skript vor jedem Zugriff.
  `glance.yml::document.head` bindet Skript, `data-dienst` und eigenen Stil ein;
  Erzeuger ersetzt Port und Asset-Hashes wie bei den übrigen Assets.
- Betrag anklicken, tippen, Enter; Esc verwirft und gibt den Fokus zurück.
  Vier Anliegen: Aufladen, Preis, Beenden/Doch behalten (geplant: Doch nicht),
  neues Abo. Vorgewählter Tag beim Preis, für jedes Abo gleich: der Erste des
  laufenden Monats (beendet: des Endmonats), nie vor dem Beginn des gezeigten
  Abschnitts, auch nach einer Lücke; der Knopf nennt diesen Tag („Ab Dezember“,
  sonst „Ab Beginn (…)“). Bei einem beendeten Abo werden Monate nach dem Ende
  der Reihe nicht angeboten. Ist der Dienst beim Öffnen aus, sagt der Hinweis, dass er
  binnen etwa einer Minute von selbst startet und die Seite dann nachlädt, sonst
  den Rechner neu anmelden. Aufgaben
  kommen vollständig aus `/stand`, Erstpreis mit seinem Abschnittsbeginn.
  Summen und neue Preise kommen ausschließlich aus der Dienstantwort.
  Fehlender Preis, Doppelzahlung, Monatsmeldung „Es gab keine“, letzte Zahlung
  als Vorgabe, „heute“/„gestern“ und gezieltes Rückgängig gehören zum Feld.
  Rücknahme nennt die ursprüngliche Eingabe; Konflikte bleiben sichtbar.
  Nach unklarem Ausgang verschwindet die Doppelzahlungs-Bestätigung, die Seite
  liest zuerst neu und öffnet „Letzte Eingaben“. Nach „unklar“, Merkmal-Abweisung
  oder Monatswechsel bleibt die Eingabe bis zum gelesenen Stand beschäftigt (der
  Takt bricht dieses Lesen nicht ab); gelingt das Lesen nicht, ist Speichern mit
  sichtbarem Satz gesperrt, bis wieder ein Stand da ist. Dasselbe gilt nach
  bestätigtem Speichern ohne lesbaren Stand: Das abgeschickte Formular bleibt
  mit dem Gesendeten gesperrt als „gespeichert“ stehen, alles Übrige ist als
  letzter Stand gekennzeichnet; die Seite rechnet nichts nach. Takt und
  Quellenlauf lesen die Preisliste unter dem Schreib-Schloss.
- Gezeichnet wird durch Angleichen des vorhandenen DOM (`Idiomorph.morph`,
  `morphStyle: 'innerHTML'`), nicht durch Austausch: Elemente mit `data-k` oder
  `data-act` tragen eine feste `id` aus Schlüssel und Rolle, Knöpfe, Felder,
  Cursor und Auswahl überleben jeden neuen Stand. Nichts wird aufgeschoben.
  Bibliothek: Idiomorph **0.9.0** (bigskysoftware), unverändert aus dem
  npm-Paket (`dist/idiomorph.min.js`, `LICENSE` als `idiomorph.LICENSE`, 0BSD
  laut beiliegendem Lizenztext; Paket-Prüfsumme gegen die Registry geprüft).
  SHA-256 der Dateien mit LF-Zeilenenden:
  `idiomorph.min.js` `37253342afcd1dbe82ff3537a8d09d5352992f995890f730b7060af157e92b56`,
  `idiomorph.LICENSE` `d3d2456f76414f2456104660ebd65aff1c04cd7966b942bdabd63f3cdb316a38`.
  `glance.yml` bindet sie vor `abo_eingabe.js` mit `@@IDIO_JS_V@@` ein; kein
  Netzzugriff zur Laufzeit, der allgemeine Z5-Scan gilt ohne Ausnahme.
- Während einer Anfrage veränderter Text bleibt einschließlich Cursor
  erhalten; ein zweites Absenden meldet die laufende Speicherung. Erledigt ein
  neu gelesener Stand die Aufgabe, bleibt ihr noch offenes Formular sichtbar.
  „Jetzt eintragen“ ersetzt kein schon begonnenes neues Abo.
- Werte aus W13/Entwurf A: Lesen **60 s**, nur bei sichtbarer Seite (Probe
  **2 ms** pro Lesen); ohne Inhaltsänderung kein Neuzeichnen. Schreiben wartet
  **8 s**, danach unbekannter Ausgang, niemals automatisch wiederholen.
  Nur ausdrückliche Merkmal-Abweisung erlaubt genau einen Wiederholversuch
  nach neuem Lesen. Rückgängig-Meldung **10 s**, sonstige Meldung **4 s**;
  Hover/Fokus hält die Meldung sichtbar (erneute Prüfung **2 s**, Entwurf A).
  Verlauf: die letzten **acht**, ältere bleiben im Journal. Eingabefelder
  höchstens **80 Zeichen**, identisch mit dem Dienstvertrag.
- Monat wechseln (E8c-8): Pfeile neben der Überschrift (am Rand
  `aria-disabled`, Fokus bleibt), außerhalb des laufenden Monats „Heute“.
  Abos, Preise, Beenden und neues Abo gibt es nur im laufenden Monat; ein
  vergangener erlaubt Aufladung (Tag dieses Monats, ohne Vorgabe) und „Es gab
  keine“, der kommende ist reine Vorschau. Angefangene Eingaben, laufendes
  Speichern und fehlender Stand verhindern den Wechsel; unveränderte Formulare
  schließen sich. Ohne Antwort bleibt der alte Monat. Fällt er aus der
  Reichweite, zeigt die Seite den laufenden und sagt es; Neuladen auch.
  „Alle Einträge und Rechenweg“ bleibt beim laufenden Monat und nennt das.
- `cockpit.js::erneuern()` schützt diese Seite am gemeinsamen Einstieg vor
  Takt, Sichtbarwerden und Fenster-Schließen: kein Neuladen bei Verbindung
  **oder** offenen/veränderten Feldern, auch während eines Ausfalls.
  Ohne Dienst beim Öffnen bleibt die Leseansicht mit Hinweis. Nach Ausfall
  bleiben Text und Fokus erhalten; ohne Verbindung und offene Eingabe gilt
  wieder das normale Neuladen. Meldungen werden als Status/Alarm angesagt.
- `pruefen_e15.py::z5_abo_ausnahme()` ist die einzige Z5-Ausnahmeregel, auch
  in Seitentests. Sie prüft ausschließlich die Struktur, keine Fingerabdrücke:
  einen `fetch(DIENST + pfad)`, ein POST, genau den lokalen Zielplatzhalter und
  die festen Aktionen/`data-act`-Werte. Keine dynamischen Knöpfe oder `data-act`-
  Attribute, kein eval/Function/import, keine weiteren Netzwege (XHR, Beacon,
  WebSocket, EventSource, Formular, location-Zuweisung). Die Dienst-Aktionsliste
  wird per AST gelesen; nachträgliche Erweiterungen fallen auf. Kommentare
  brauchen keinen Nachzug. Alle übrigen Dateien behalten die strengen Muster.
- Tests: `test_cockpit_abo_seite.py` mit echtem Glance/Edge, gestellter Uhr,
  freien Ports, einem Glance-/Browser-Start je Datei und echter Wegwerf-Ablage;
  `test_cockpit_pruefen.py` mit veränderten Kopien und unverändertem Original;
  aus `test_cockpit_seite.py` die Z5-Fälle. Programme über
  `KS_COCKPIT_GLANCE_EXE` und `KS_COCKPIT_BROWSER`, keine festen Rechnerpfade.
  Bildtreue/Verständlichkeit durch fremden Helfer (E8c-5) und Windows-Aufgabe
  (E8c-4) sind damit nicht abgenommen. Ohne die benannten ausführbaren Programme
  werden nur die Browser-Fälle sichtbar übersprungen (wie W14); mit Runtime
  laufen sie vollständig. E8c-3-Nachbesserung ändert auch den Dienst-Vertrag.

### Speicher-Befehle (E8c-1)

Die Preisliste wird ausschließlich über `cockpit_realkosten.ausfuehren()`
geschrieben.
`ausfuehren(argv, *, ablage_meldungen=None, verworfene_abos=None, vorpruefung=None, zeitpunkt=None, bestaetigung=None, abweisung_details=None)`
liefert Code, Ausgabe- und Fehlerzeilen; `ablage_meldungen` erhält
Ablage-Hinweise getrennt. `verworfene_abos` erhält nur bei Erfolg die unter dem
Schloss entfernten Preis-Einträge. Die CLI-Ausgabe von
`cockpit_realkosten.main()` bleibt bei Code 0/2/3 unverändert.
Ein neuer Abo-Name ohne Beginn gilt von Anfang an, auch rückwirkend.
Die Monats-Kachel berücksichtigt Zahlungen im laufenden Monat; im Verhältnis
zählt heute Gezahltes erst ab morgen (30 abgeschlossene Tage).
Tests setzen `KS_ABLAGE_ORDNER` auf Wegwerf-Ablagen; keine echte Preisliste.

`scripts/cockpit_realkosten.py` bietet zusätzlich:

- `preis <Anbieter> <Name> <Betrag> ab <JJJJ-MM-TT>` ersetzt ab diesem Tag
  schon wirksame Preise, auch hinter einer Laufzeit-Lücke; die Lücke, ein Ende
  und geplante Preise bleiben. Ein Tag vor Beginn wird auf den wirklichen
  Beginn begrenzt und so ausgegeben. Ersetzte Beträge erscheinen als
  `Verworfen:` und in `verworfene_abos`. Ein nur am Ende gekürztes, weiter
  vorhandenes Segment gilt nicht als verworfen. Ausnahme (Router E8c-2):
  Fehlt dem getroffenen Abschnitt der Betrag und ist der Tag sein Beginn
  (oder hat er keinen Beginn), füllt `preis` nur diesen Abschnitt, ohne Beginn,
  Ende oder spätere Abschnitte mit eigenem Preis zu ändern.
- `weiter <Anbieter> <Name>` entfernt nur das Ende des jüngsten beendeten
  Abo-Eintrags; verworfene geplante Preise kommen dadurch nicht zurück.
  Steht als jüngster Eintrag ein noch offener geplanter Preis in der Zukunft,
  wird `weiter` abgewiesen („Kein beendetes Abo“), statt den Plan zu verändern.
- `keine-aufladung <Anbieter> <JJJJ-MM>` meldet den Monat vollständig ohne
  Aufladung. Eine doppelte Marke wird ohne Journal-Eintrag abgewiesen
  („ist schon so eingetragen“). Das optionale Feld `keine_aufladung` fehlt
  bis zur ersten Marke; Lesen füllt nichts auf. Eine Aufladung löst die Marke
  im selben Monat ab; ohne Marken verschwindet das Feld wieder. Im Verhältnis
  zählt jeder berührte Monat mit Marke oder eingetragener Zahlung als gemeldet,
  auch bei Zahlung außerhalb des Fensters; Zahlungen ergeben höchstens einen
  Schätzwert. Älterer Code lehnt Listen ab der ersten Marke laut ab.
- `zuruecknehmen <Zeit>` nimmt gezielt eine Journal-Eingabe zurück und nennt
  sie in der Ausgabe. Wirksam ist ein Eintrag, solange keine wirksame spätere
  Rücknahme auf ihn zeigt; eine Rücknahme ist selbst rücknehmbar. Der Speicher
  spielt alle wirksamen Befehle ab dem Snapshot vor dem frühesten Eintrag neu
  ab, dessen Wirkung sich jetzt ändert; zeigt eine Rücknahme ab dort auf ein
  früheres Ziel, beginnt es vor diesem Ziel. Ältere Rücknahmen und spätere
  Handkorrekturen der Liste sperren so kein neues Rückgängig. Abgespielt wird
  mit dem jeweiligen Eingabedatum in
  `ANZEIGE_ZONE`, nicht dem heutigen Tag. Zuerst muss das Abspielen der bisher
  wirksamen Eingaben den heutigen Zustand ergeben (Abo-/Zahlungs-Reihenfolge
  zählt beim Vergleich nicht), sonst wird ohne Schreiben abgewiesen.
  Eine spätere wirksame Änderung desselben Abo-Preises oder Kurses sperrt die
  Rücknahme wie bisher. Für Zahlungen, Marken und `aufladbar` gelten allein die
  normalen Befehlsregeln beim Abspielen. Braucht eine spätere Eingabe die
  zurückgenommene, lautet die Abweisung: „Eine spätere Eingabe baut darauf auf:
  <Eingabe>. Bitte zuerst diese zurücknehmen.“ Scheitert dagegen eine bisher
  unwirksame, gerade wiederherzustellende Eingabe, nennt die Meldung deren
  fehlende Voraussetzung und rät, zuerst deren Rücknahme aufzuheben (nicht die
  bereits unwirksame Eingabe nochmals zurückzunehmen). Ein nicht bestimmbares
  Journal-Datum wird laut abgewiesen, nie durch heute ersetzt. Bestehende Listen
  bleiben lesbar. Zeit-Kennungen sind unter dem Schloss eindeutig; Journal-Form
  und `zurueck` bleiben unverändert.

`vorpruefung(daten)` ist wahlfrei und läuft unter dem Schreibschloss auf dem
frischen Stand vor der Änderung. Sie kann mit `EingabeAbgewiesen` abbrechen
(Code 2, nichts geschrieben), etwa für eine Doppelzahlungs-Nachfrage im Dienst.
Ohne Vorprüfung bleibt der Set-Befehl ohne Nachfrage.

Beginnt die ganze Reihe eines Abos erst nach heute, sagt
`ende <Anbieter> <Name> <Tag vor dem Beginn>` sie ab: Alle geplanten Abschnitte
fallen als ein Journal-Eintrag weg (`Verworfen:`), rücknehmbar und neu
abspielbar. Jedes andere Ende vor dem Beginn wird abgewiesen. `abo`, `zurueck`
bleiben bestehen.

## Runden je Welle — `scripts/pruef_runden.py` (W13 E8a)

`runden_je_plan()` liest das Prüf-Buch über einen abgeleiteten Zwischenspeicher
`.git/ks_pruef_runden_verdichtet.json`, neben (nicht in) `ks_pruef_runden/`.
Je Buchdatei werden Größe und `st_mtime_ns` vor dem Öffnen erfasst; unveränderte
Dateien werden nicht erneut geöffnet, gelöschte fallen heraus. Der Speicher
enthält den Buch-Beginn je Datei und nur die benötigten Plan-Felder. Das Buch
bleibt Wahrheit; andere Buch-Leser und `Buch.schreiben()` bleiben unverändert.
Fehlender Speicher, ungültiger Inhalt oder fremde Form-Nummer bedeutet
Neuaufbau. Andere Lesefehler (etwa eine kurzzeitige Zugriffssperre) bleiben
Fehler dieses Takts; der gesunde Speicher wird nicht überschrieben.
Unbekannte Stufentexte bleiben wie beim Voll-Lesen erhalten, auch dessen
Rechenfehler bleiben sichtbar. Ungültige oder zwischen Liste und Öffnen
verschwundene Buchdateien bleiben Fehler des Takts.

Lesezeit: `RUNDEN_LESEZEIT_S = 20` Sekunden (⚠ BAUCH, W13: 30 Sekunden
Quellenfrist minus Reserve). Der Cockpit-Aufruf begrenzt diese Lesezeit zusätzlich
auf seine eigene verbleibende Wartezeit minus `LF_BUCH_RESERVE_S = 1` Sekunde
(⚠ BAUCH, W13 E8a Runde 3: Reserve für Sichern und Thread-Rückgabe).
Die Zeitprüfung gilt auch beim Abgleich unveränderter Einträge in jeder Runde.
Fortschritt sichern: `RUNDEN_SICHERN_S = 5` Sekunden (⚠ BAUCH, W13).
Bei Zeitende erscheint ausschließlich
„Buch wird eingelesen: x von y“, keine halbe Zahl; der nächste Takt setzt fort.
Schreiben nur bei Änderungen, über eine eigene Zwischendatei je Schreiber und
`os.replace`; Schreibfehler werden auf stderr gemeldet, das Leseergebnis gilt.
Ein verspäteter paralleler Schreiber kann den Aufbau um mehrere Takte
zurückwerfen. Vor jeder Zahl wird trotzdem der ganze Bestand abgeglichen:
kein Schloss, keine Teilzahl. Gleiche Größe und Änderungszeit bei verändertem
Inhalt werden nicht erkannt. Tests lenken `git_orte()` in Wegwerf-Orte um;
die Laufzeit am echten Buch ist erst nach der Landung zu prüfen.

## Review-Bot-Vertretung — `scripts/vertretung_schalter.py` (#4979, B2)

Zweck: geschützten Schalter-Verlauf und Bot-Abnahmen lokal prüfen (S1/S4/S5).
`python scripts/vertretung_schalter.py zeigen` liest nur, fehlend/unlesbar heißt `aus`.
`python scripts/vertretung_schalter.py an|aus` ist nur für Hans im eigenen Terminal:
ruft ausschließlich das installierte `C:\ProgramData\KS-Freigabe\schalter_schreiben.ps1`
per UAC auf, schreibt niemals selbst in den geschützten Ordner. Kein Dry-run für
Umstellungen; `zeigen` ist der sichere Lese-Aufruf. `an` braucht unter
`docs/belege/4928-reviewbot/` mindestens eine JSON-Zeile in `vorher_messung.jsonl`
und `probe_protokoll.json` mit Version 1 und Ergebnissen a–e jeweils `bestanden`
(Bauplan B1/E9; Betriebssperre, kein Schutz gegen gefälschte Repo-Belege).
Gesucht wird im Papier-Ordner der Wurzel-Kette; läuft das Skript aus der Grundkopie
`ks-bau/_haupt` (`wurzeln.code_grundkopie`) und ist `KS_PAPIER_ROOT` nicht gesetzt, im Hauptordner.
Aus der abgelösten Kopie `ks-bau-installiert` bleibt es bei der Verweigerung; die Meldung nennt die Grundkopie.
Exit 0: angezeigt/bestätigt, 1: UAC/Schreib-Skript/Datei-Bestätigung oder
Journal-Nachzug fehlgeschlagen, 2: Betriebssperre oder Aufruffehler. Nach dem
UAC-Lauf neu lesen; nur ein tatsächlich geänderter Stand erzeugt eine globale
Journal-Anzeige. Das Journal ist nie Schalter-Wahrheit.

`stand_zu(zeit)` vergleicht zeitzonenbewusste Zeiten in UTC, letzter Eintrag bis t;
`beleg_finden(url, sha12)` liest `abnahmen/*.json` ohne Netz und prüft am selben
Windows-Handle Besitzer-SID des lokalen Kontos `ks-review`, Reparse-Flag und
Linkzahl 1. `bot_abnahme_gilt()` verbindet den Beleg mit dem historischen Stand.
`ziel_karte_block(text)` ist der gemeinsame S4-Schnitt für Treue und Hook:
Code-Fences und HTML-Kommentare entfernen, erster Ziel-Karten-Block bis zur
nächsten `## `-Sektion. `karte_sha12(block)` entfernt danach ganze Zeilen, die
nach führenden Leerzeichen/Tabulatoren mit `**Von Hans abgenommen am` oder
`**Vom Review-Bot abgenommen am` beginnen (Nachtrag #4980), normalisiert
CRLF/CR nach LF und liefert die ersten 12 Hex-Zeichen von SHA-256 auf UTF-8.
Am Blockende entfallen Leerzeilen, Trennlinien (`---`) und Leerzeichen/Tabulatoren;
Go-Zeilen und sonstiger Leerraum bleiben im S4-Hash erhalten. `review_lage.karte_sha12`
rechnet gleich. Der historische
Hans-Go-Abdruck bleibt separat und unverändert. Bot-Weg im Hook nutzt denselben
bereits gelesenen GitHub-Kommentar, kein Zusatz-Netz; Erwähnungen oder Markdown-
Zitate der Bot-Formel ändern die Gültigkeit eines Hans-Go-Kommentars nicht.
`KS_FREIGABE_WURZEL` lenkt ausschließlich Lesungen für Tests/Proben um, nie das
installierte Schreib-Skript. Nicht-Windows erkennt echte Belege nicht an.
Bei `GITHUB_ACTIONS=true` bleibt die Standard-Wurzel auch auf einem lokalen
Runner `aus`; nur ausdrücklich angegebene Test-/Probe-Wurzeln werden gelesen.
Risiko: Einschalten erlaubt dem Bot Abnahmen; bei `an` entstandene belegte
Abnahmen bleiben nach `aus` gültig. Rücknahme Betrieb: `aus` mit UAC; Code:
`git revert` der Welle, keine Belege oder Verlaufsdateien löschen. Echte ACL,
Bot-Konto und Secure Desktop sind erst durch B5 zu belegen.

## KS-Freigabe-Wrapper — `scripts/freigabe/ks_freigabe_wrapper.ps1` *(SYS-REVIEWBOT-01, #4982)*

Text: [docs/tech/scripts/11zb_ks_freigabe_wrapper.md](scripts/11zb_ks_freigabe_wrapper.md) — Bot-Freigaben am Handle prüfen, gehashte Kopie einmalig ausführen und Ablehnungen protokollieren; B4 nur Test-Wurzel, keine Einrichtung.

## Audit-Testfrage und Prüf-Funde — #3236, E9

`gegencheck.py --pruef-art audit --prompt-file <auftrag>` enthält den eigenen
Block **Testfrage im Audit**: je neuem Test nächstliegender vorhandener Test
und zusätzlicher Fehler. Fehlendes Pflichtfeld oder echte Doppelung verlangt
einen begründeten Einwand mit NO-GO; fehlendes Prüfmaterial eine PRUEFBLOCKADE.
Der Hand-Auftrag nennt Basis, Kopf, Bericht-Fundort und Plan-Abgrenzung.
Der Graph transportiert die build-Anzeige, gegebenenfalls einen gekappten
Auszug mit Volltext-Zeiger, als Bau-Bericht
und benennt den örtlichen Diff-Bereich. Andere Prüf-Arten erhalten den Block nicht.

Der Adapter-Schalter `--claude-setting-sources user` reicht die explizite
Quellenwahl an Claude weiter; ohne Angabe bleibt der Aufruf unverändert.
`user` schließt Projekt-/Local-Einstellungen aus, nicht Benutzer-Hooks.
Bei anderen CLIs wird der Schalter laut abgelehnt.

`landen`, auch `--nur-pruefen`, liest alle Seiten der Issue-Kommentare
(`gh api --paginate --slurp`) vor fetch/Rebase/PR. Der Abschnitt
`## Prüf-Funde` in `Uebergabe.md` trägt:

`<quelle> · <fund-id> · <einordnung A|B|C|D|G> · <beleg>`

`G` bedeutet belegte Gegenposition: Das Beleg-Feld braucht eine Fundstelle
`<pfad-mit-Dateiendung>:<zeile>`, eine Commit-Kennung oder einen GitHub-Link;
sonst entsteht der Mangel „G ohne Beleg der Gegenposition“.
Nach echter eigener Landung wird jede gültige Zeile bei `KS_SPUREN_AN`
als idempotenter Langfuse-Wert `fund_einordnung` geschrieben. Fehler sind
laut, halten die Landung nicht an und lassen die übrigen Funde weiterlaufen.
Einzelheiten und Bericht „Einwand-Enden je Prüfer“: Blatt `14_langfuse_bewertung.md`.

Sollmenge ist die Vereinigung aller `E9-AUDIT-INVENTAR v1`-Blöcke in
`Antwort:` der vorhandenen `KS-PRUEFUNG v1 · station=audit`-Kommentare,
auch aus früheren NO-GO-Läufen. Die letzte vollständige Runde belegt
zusätzlich den aktuellen Code-/Test-Baum im benannten Bereich; reine
Markdown-Nachträge ändern diesen Inhaltsabdruck nicht. Ist der Abdruck
verschieden, entscheidet der Papier-Zweig (unten). Fehlende, doppelte,
unbekannte oder unlesbare Einordnungen sowie kaputte Inventare sind
Formmängel (Exit 2). Antwortnachträge erhalten das Inventar.
Die Formprüfung bestätigt nicht die Wahrheit der Triage-Belege.

**Papier-Zweig nach gelandetem Code (#5261):** Nach den Vorprüfungen (Lauf
abgeschlossen, `code-review` vorhanden) wird der Abdruck immer gegen den
ganzen Baum `["."]` verglichen, nicht gegen `letztes["bereich"]`. Mit
abgeschlossenem Inventar liest `landen` die Dateiliste des ganzen Patches
einmal (vier lokale Namenslisten, Pfade ab der Repo-Wurzel: `git diff
--name-only -z --no-renames --merge-base origin/main --`, `git diff
--cached --name-only -z --no-renames --merge-base origin/main --`, `git diff
--name-only -z --no-renames --merge-base origin/main HEAD --` und `git
ls-files --others --exclude-standard --full-name -z`). Ist der Abdruck gleich
und der Vertrag aktuell, entfällt der Code-Vergleich; die Regel-Papier-Prüfung
läuft trotzdem. Sonst (Abdruck verschieden, Vertrag veraltet oder engeres
Inventar): Nicht-Markdown → Mangel wie heute plus `Code/Test im Patch:
<Dateien>`; unlesbare Dateiliste → Mangel (fail-closed); nur reines sonstiges
Markdown geht frei und druckt eine sichtbare Zeile mit allen Papieren und der
Grenze (erkannt wird nur Regel-Papier am Pfad; neue Entscheidung oder Befund
in einem Plan entscheidet die Sitzung). **Regel-Papier-Prüfung (Schritt 4,
unabhängig vom Abdruck):** Markdown unter `REGEL_PFADE` (nur über
`scripts/pruef_stufe.py`; Kandidaten aus denselben vier Namenslisten, geprüft
als Wurzel-Pfad und bei `ordner` unter der Wurzel zusätzlich ohne dessen
Präfix) muss mit seinem Inhalt dem Text des letzten Audits gleichen: für jede
Regel-Datei R gilt Blob an `kopf` == Blob an HEAD == Blob im Index == Inhalt
im Arbeitsstand (`git rev-parse --show-toplevel --show-prefix`, ein `git
cat-file --batch-check` für `<kopf>:<R>`, `HEAD:<R>`, `:0:<R>`, `git
hash-object` für den Arbeitsstand; Pfade ab der Wurzel, `git
--literal-pathspecs -C <Wurzel>`). Verglichen wird der Inhalt, nicht der
Patch (`git patch-id` ignoriert Zeilennummern und sieht den Index nicht);
sonst Mangel `Regel-Papier: <Pfade>; erst committen, dann neues Audit (git
fetch origin, dann erneut)` (auch bei unversionierter Datei, verschobener
Zeile, nur im Index oder nur in HEAD geänderter Datei, unlesbarem
`kopf`/Arbeitsstand, unlesbarer Regel-Pfadliste oder Pfadliste; nie frei).
Uncommittetes oder unversioniertes Regel-Papier bleibt nach dem Audit
gesperrt: erst committen, dann neues Audit. **Rebase-Folge:** `landen` prüft
die Regel-Papier-Prüfung vor Fetch und Rebase und wiederholt sie danach
nicht; ein konfliktfreier Rebase mit fremder Änderung derselben Regel-Datei
(andere Zeile) spielt nur die eigenen, auditierten Zeilen neu ein. Bricht
ein Konflikt ab, prüft der nächste Aufruf den von Hand gelösten Blob:
Mangel, die gelöste Regel-Datei braucht ein neues Audit. Ein späterer
Aufruf nach einem konfliktfreien Rebase mit fremder Änderung derselben
Regel-Datei meldet ebenfalls Mangel (fail-closed, selten). Kein Modellaufruf,
`--nur-pruefen` bleibt ohne Netz und Schreiben; Mehraufwand je `landen` etwa
0,24 s (kein Markdown) bis 0,43 s (Markdown ohne Regel-Treffer) bis 0,52 s
(mit Regel-Treffer), unter einer Sekunde.

Der Abdruck aus `_audit_baum()` erfasst nur den eigenen Ticket-Patch:
`git diff <merge-base origin/main HEAD>..HEAD` im benannten Quellbereich,
ohne Markdown und mit null Kontextzeilen (`--unified=0 --inter-hunk-context=0`),
ausgewertet mit `git patch-id --verbatim` (Git ≥ 2.39). Laut
`git help patch-id` impliziert `--verbatim` die stabile Dateireihenfolge;
beide Schalter zusammen sind nicht zulässig (lokal Git 2.54: Exit 129 in
beiden Reihenfolgen). `--verbatim` allein liefert die stabile Reihenfolge.
Fremde main-Änderungen
mit sauberem Rebase ändern ihn nicht; veränderte eigene Code-Zeilen aus einer
Konfliktlösung oder einem neuen Commit verlangen ein neues Audit. Es startet
kein Review beim Landen. Leerraum, insbesondere Python-Einrückung, bleibt
erhalten; Git ignoriert weiterhin Zeilennummern, kein bytegenauer Gesamtbaumvergleich.
Nicht committierte Änderungen werden im effektiven Patch ab Basis mit erfasst,
neue, nicht ignorierte Dateien zusätzlich nach Inhalt. Staging oder Commit
desselben versionierten Inhalts verändern ihn nicht. Ein Lesefehler ist ein
Vertragsfehler. Das Inventarfeld `baum_vertrag` nennt `E9-TICKET-PATCH-v4`.
Ältere Inventare ohne diese Kennung (auch `E9-ARBEITSBAUM-v2` und
`E9-TICKET-PATCH-v3`) verlangen laut
ein reguläres neues Audit, keine Umdeutung ihrer Funde.
Die historischen Fund-IDs bleiben unabhängig davon einzuordnen.
Vor dem Quellenstart verlangt das Audit committierten Code: Änderungen im
Index/Arbeitsbaum und neue, nicht ignorierte Nicht-Markdown-Dateien sind ein
lauter Vertragsfehler. So enthält der Review-Bereich `basis..kopf` den ganzen
bestätigten Bau; reine Markdown-Nachträge bleiben zulässig.
Ohne Audit-Inventar gilt „entfällt, weil …“ nur ohne Audit-Kommentar und
ohne eigenen Code-/Test-Patch gegen dieselbe Merge-Basis im selben Bereich.
Andernfalls meldet Landen „Code-Bau ohne Audit-Inventar“.

`cmd_check()` sichert jede gelieferte fremde Quelle vor der Ersatz-Kette und
vor dem zusätzlichen Review im Audit-Prüf-Kommentar. Weitere Quellen ergänzen
denselben Kommentar. Schreibfehler verhindern den Abschluss. Der Graph liest aus dem Abschluss
nur das Inventar (Ticket-Nummer) für die Einordnungsprüfung vor dem Landen;
die Kommentar-ID nutzt er nicht. Der Hand-Weg verwendet denselben Abschluss.
Hand-Aufruf: `--bau-modell <bauer> --audit-ticket <nr>
--audit-workspace-root <werkstueck> --audit-plan-doc <plan>`.
Ohne Werkstückangabe gilt CWD; der Plan wird gegen den Steuerordner gerechnet.
Mit `--audit-workspace-root` arbeiten auch Ersatz-Prüfer im Werkstück.
Ausnahme agy bei fremdem Werkstück: Es startet im Steuerbaum, prüft dessen
Schutz-Haken und liest das Werkstück nur über absolute Pfade. Das Werkstück
wird weder Arbeits- noch Zusatz-Ordner (`--add-dir`), weil agy aus beiden
Haken ausführt (Messung 2026-12-30). Diff und Dateipfade müssen im Auftrag stehen;
der Schutz-Haken erlaubt kein Auflisten und kein git im fremden Werkstück.
Liegt das Werkstück außerhalb des Steuerbaums, stammen beim Audit Rolle und Schutz
für opencode, pi und claude vom Steuerbaum, auch bei eigenen Rollen oder Einstellungen
des Werkstücks (agy ohne Rollen-Schalter, mit obiger Arbeitsordner-Ausnahme):
opencode erhält die Lauf-Einstellung samt `temperature`, dessen `AGENTS.md`
und sämtliche `instructions` aus dessen `opencode.json` als absolute Dateipfade
sowie `OPENCODE_DISABLE_PROJECT_CONFIG=1` am Kindprozess; seine Dienst-Sperre wird
aus dem Steuerbaum abgeleitet, nicht aus dem Werkstück. Jeder global bekannte
Dienst ohne eingeschalteten Steuerbaum-Eintrag erhält dabei eine `mcp.use`-Sperre,
auch bei `enabled: false`. Der An-Bericht nennt nur global bekannte, im Steuerbaum
eingeschaltete Dienste; nur im Steuerbaum bekannte eingeschaltete Dienste werden
als „im Fremd-Audit nicht verfügbar“ gemeldet, nicht als an.
Der gesendete Lauf-Auftrag nennt einmal den absoluten Regel-Ordner des Steuerbaums
und den absoluten Werkstück-Ordner, mit dem Hinweis, dessen Dateien bei abweichendem
Arbeitsordner über absolute Pfade zu lesen;
gleichnamige Dateien im Werkstück sind Prüfgegenstand, keine Regel. Prüfer und
Urteil-Ernte erhalten denselben Text; im selben Baum und außerhalb von Audit
bleibt der Auftrag unverändert. pi erhält den Rollentext
und zusätzlich `--no-approve --no-skills`, damit Projekt-Freigaben und Skills ausbleiben.
claude (außer `/code-review`) lädt nur Nutzer-Einstellungen sowie ausdrücklich
die Sperren und alle `PreToolUse`-Haken des Steuerbaums, einschließlich dortiger
Melde-Haken. Weggelassen sind nur die Haken außerhalb von `PreToolUse`.
Jeder Haken-Befehl setzt auch `CLAUDE_PROJECT_DIR` auf den Steuerbaum, damit
Hüllen ihre Skripte nicht im Werkstück suchen; der Treue-Weg bleibt unverändert.
Fehlende oder unlesbare Steuer-Dateien brechen vor dem Start mit Exit 2 ab;
unbekannte Kopf-Felder der opencode-Audit-Rolle werden laut abgewiesen.
Fehlende Kern-Regeldateien nennen ihren Pfad und führen zu Exit 2 vor dem Start.
Bei einer ausdrücklich genannten opencode-Audit-Rolle führen fehlende
`permission`-/`tools`-Blöcke ebenfalls zu Exit 2 vor dem Start, mit Rolle und Block
in der Meldung. Die implizite Standard-Rolle ohne diese Blöcke läuft allein mit
den Rechten aus der `opencode.json` des Steuerbaums.
Im Steuerbaum selbst bleibt der bisherige Weg erhalten; ins Werkstück wird keine Rolle geschrieben.
Ausfall-Akten bleiben bei jedem Audit im Bau-System, unabhängig von CWD und `REPO_ROOT`:
`befunde.py --akten-baum <Steuerbaum> <Befehl>` wählt dafür ausdrücklich den Aktenbaum.
Fehlt dort die Ausfall-Akte (etwa im Haupt-Klon), gilt die vorhandene Akte des
Aufrufer-Ordners, mit Hinweis auf stderr. Dafür wird auch aus Unterordnern zuerst
dessen Git-Wurzel aufgelöst, weiterhin ohne `REPO_ROOT` als Ersatz-Ort.
Auch der Review startet den Akten-Befehl
mit dem Aufrufer-Ordner als CWD; der Steuerbaum bleibt im Schalter gebunden.
Das Werkstück wird nie eigenständig zum Ersatz-Ort; es kommt nur infrage, wenn
der Aufrufer selbst darin steht und es die Akte trägt. Fehlt auch die Aufrufer-Akte,
bleibt der Fehler laut. Für die Ausfall-Zeile geht das bereits ermittelte Audit-Ticket
(einschließlich `--welle-id ticket-<nr>`) vor `--set-id`; ohne Audit-Ticket gilt
weiter `--set-id`, eine nackte Nummer wird zu `ticket-<nr>`, zuletzt gilt `set-?`.
Auch ohne auflösbare Papier-Wurzel des Aufrufers bleibt der Import möglich;
ein Zugriff ohne ausdrücklichen Ort meldet den ursprünglichen Wurzelfehler laut.
`KS_BEFUNDE_DIR` gilt weiterhin, der Marker-Wächter `check` bleibt an der echten Papier-Wurzel.
Belege aus fremden Werkstücken tragen absolute Pfade;
der mit dem Urteil gespeicherte Code-Stand stammt aus dem geprüften Werkstück.
Ohne Planangabe (`--audit-plan-doc` oder `--ketten-papier`) bricht der Audit
laut ab; eine temporäre Auftragsdatei ist kein Plan.
Das Bau-Modell muss bekannt und mindestens ein Pflichtprüfer eines anderen
Herstellers sein, auch bei Prüf-Stufe leicht.
Ein explizites Resume im Hand-Weg nennt `--audit-lauf <vorhandene-kennung>`;
es übernimmt Kommentar-ID und gesicherte Fund-IDs aus dem Issue.
Die Fremdprüfer starten dabei erneut; widersprüchliche Rohbelege brechen laut ab.
Der Graph-Starter bietet dafür keinen Startschalter; ein erneuter Graph-Aufruf
startet ein neues Audit. Ein reguläres neues Audit erhält ohne den Hand-Schalter
eine neue Kennung.
Bereits gesichertes CR-Ergebnis wird beim Resume nicht erneut bezahlt.

`holdout_probe.py` bestätigt einzelne Holdout-Fälle über die bestehende
Prüf-Art `holdout`, ausdrücklich als „Holdout-Fundbestätigung, kein Bau-Audit,
ohne Ticket-Fund-Inventar“. Sein Aufrufer übergibt weder Audit-Ticket noch
konkretes Bau-Modell/Plan-Papier; die Auswahlfamilie `native` ist kein
Bau-Modell-Nachweis. Dieser Weg verwendet weiter auditfreigegebene Prüfer,
aber einen eigenen Prüfauftrag für den Einzelfund, weder die Bau-Testfrage
noch die Beispiel-Test-Prüffragen. Er ersetzt kein reguläres Audit.

`audit_code_review.py` schreibt Bericht und vollständigen Adapter-Umschlag nach
`_runtime/audit/<ticket>/<lauf>/`. `--claude-code-review` am Adapter setzt die
in E9.0 gemessenen Rechte und erhält den vollständigen Review-Stream.
Der vollständige Umschlag einschließlich stderr wird vor jeder Rohablage auf
Secret-Muster geprüft; gesperrter Text wird durch einen Ausfallbeleg ersetzt.
Fundquelle ist ausschließlich die letzte Antwort mit
`parent_tool_use_id=forked-command-code-review`, nie die äußere Zusammenfassung.
Fund-IDs enthalten Laufkennung und Kopf. Leerer Diff und reiner Papier-Audit
erhalten ausdrücklich den Status „nicht anwendbar“ mit Grund und Bereich.
Die Syntax fordert `/code-review medium --max-findings all <basis>..<kopf>` an.
Die lokale Probe lieferte trotz `medium` ein `high`-Rezept; der Anschluss
behauptet deshalb keine gemessene medium-Ausführung. Messakte:
[lokale Probe](../belege/sys-test-reno-01/messung_code_review_lokal_2026-12-19.md).
Kein Ersatzprompt und kein weiterer kostenpflichtiger Versuch.

Der Zielvertrag sieht bei CR-Ausfall einen ausdrücklichen Ausfallbericht
und eine Akte über `befunde.py add-ausfall` vor; dieser zusätzliche Ausfall
sperrt allein nicht und ist niemals „0 Funde“. Das fremde Pflichturteil
bleibt unverändert bindend. Auch ein fehlgeschlagener Aktenversuch steht im Bericht.
`landen` startet kein Audit-Modell und keine End-Diff-Prüfung nach dem Rebase; der Praxis-Lauf nach `LANDED` ist davon getrennt.
Die geparkte Endprüfung ist nicht Teil dieses Anschlusses.

## Rot-Tor und Verschiebungs-Erkennung — `scripts/rot_vor_gruen.py` · `scripts/rot_tor.py` · `scripts/verschiebung_erkennen.py` *(#3236, E4/E5/E25)*

Text: `docs/tech/scripts/8f_rot_pruefer_verschiebung.md` — ein neuer Test muss auf der Basis rot und auf dem Kopf grün sein (Exit 0/2/3); läuft in `landen` vor dem PR und im Graph-Test-Knoten, nicht in `landen --nur-pruefen`. Im Rot-Tor gelten verschobene, unveränderte Tests nicht als neu (`_drop_moved()` in `scripts/rot_vor_gruen.py`).

## Gegenprobe der Tests — `scripts/gegenprobe_test.py` *(#3646, E23 T2)*

Text: `docs/tech/scripts/10f_brief_preflight.md` (Absatz `scripts/gegenprobe_test.py`) — lässt neue Tests auf einer abweichenden, korrekten Umsetzung laufen (Exit 0 / 2 Verdacht „überspezifiziert“ / 3 nicht prüfbar / 4 Aufruf); Gegenstück im Audit: `gegencheck.py --mit-rueckverfolgung` (`docs/tech/scripts/8_gegencheck.md`).

## Orca-Ticket und Praxis-Lauf — `scripts/orca_ticket.py` · `scripts/praxis_lauf.py` *(#3236, E10/E10b/E10c/E11)*

Planer-Einzel-`ende` erinnert nach dem letzten geschlossenen Unter-Ticket an Zielprüfung und Schließangebot für die Initiative; rein lesend, auch fern auf der Aufrufer-Seite, Lesefehler warnen bei weiter Exit 0. Vertrag und Grenzen: [Bedienblatt, Punkt „Abschluss-Hinweis“](scripts/11c_8_orca_ticket.md#bestehender-start--und-abschluss-vertrag) (#5445, V-3b).

`orca_ticket.py einhaengen <kind>` hängt ausschließlich einen vorhandenen Kind-Ordner unter seinen frisch gelesenen GitHub-Eltern-Ordner, oder, wenn das Eltern-Ticket keinen Ordner hat, unter den des nächsten Vorfahren bis zum Planer (#6593) (Exit 0 gesetzt/schon richtig, 1 Abbruch, 2 Aufruffehler). Örtliche Kind- und Eltern-Ordner zählen unabhängig vom Repo, auch als gemischtes Paar: seit der Vorgabe `ks-bau` liegen bestehende Tickets in zwei Repos, die Vorgabe bestimmt deshalb nicht die Ordnersuche. Dieselbe repo-unabhängige Suche gilt für `auf`, `einhaengen` und `kinder_nachhaengen`, ohne Repo-Id-Suchargument oder `naht.repo_id()`-Platzhalter (#5444, V-3a-2). Vor der Suche müssen am Pfad `<basis>/<nr>` Plattenpfad, `hostId: local` und ein Ticket-Zweig genau dieser Nummer belegt sein; ein ungültiger Eintrag oder Plattenordner ohne Orca-Eintrag stoppt laut mit Nummer, Pfad, Grund und „nichts gesetzt“, auch bei fernem Namensvetter. `kind_einhaengen()` erlaubt gemischte Repos; Vorfahren-Kreisprüfung, Fremd-Schutz und Gegenlesen bleiben (`angelegt=False`). Je örtlichem Pfad ein `os.path.lexists`, bei zwei belegten örtlichen Ordnern keine Repo-Abfrage, keine zusätzliche GitHub- oder Listen-Abfrage; unvollständige Kind-Suche bleibt als Hinweis sichtbar. Ein Klon-Platzhalter wird nur beim Aufruf von einem anderen Rechner ersetzt; auf dem Rechner des Kindes gilt er als fremd und der Befehl bricht laut ab. Fehlt auch ein nutzbarer Vorfahren-Ordner, wird das Kind beim späteren Eltern-Start nachgehängt, sofern es dann keinen anderen Eltern-Eintrag trägt. Hängt es schon unter einem Vorfahren-Ordner über dem Ziel (alle belegten bis einschließlich des ersten Planers), ziehen es der Start des Eltern-Tickets, `einhaengen` und `auf` von dort um; jeder andere Eintrag bleibt. Ablauf, Klon-Platzhalter, Grenzen und Rückweg: [Bedienblatt, Punkt `einhaengen`](scripts/11c_8_orca_ticket.md#bestehender-start--und-abschluss-vertrag).

`auf` legt bei fehlenden/unlesbaren/mehrdeutigen GitHub-Eltern ohne Eltern-Eintrag an (auch Worker/Fernstart); nur belegtes `parent:null` behält den Starter. Ausnahme Rolle `manager` (#6243): nie ein Eltern-Ordner, Widersprüche nur als `WARNUNG:` mit Handgriff. Eine Zeile `## Rolle` im Ticket-Text steht in `Auftrag.md` als `### Rolle`. Genau ein frischer zweiter Auflösungsversuch bei unklarer Lesung, sonst laute Zeile mit `einhaengen <kind>`. Vor `--rolle planer` prüft `auf`/`neustart` Planer ober-/unterhalb vor jeder Wirkung. Ein ferner Klon mit altem Code legt weiter den Klon-Eintrag an; `einhaengen <kind>` von einem anderen Rechner aus ersetzt ihn. Vertrag, Last und Grenzen: [Bedienblatt, V-3a-2 bei `auf`, Rollenprüfung und Fern-Start](scripts/11c_8_orca_ticket.md#bestehender-start--und-abschluss-vertrag) (#5444).

Text: `docs/tech/scripts/11c_8_orca_ticket.md` (Abschnitt „Praxis-Lauf“) — `praxis_lauf.py <nr> [--art code|papier]` prüft nach dem Merge die echte Ticket-Kette (Exit 0 grün · 1 rot oder nicht prüfbar · 2 Aufruf · 3 abgebrochen) und schreibt die Marke `PRAXIS-LAUF GRUEN|ROT|NICHT-PRUEFBAR`; `landen` startet ihn nach `LANDED`, `ende` meldet eine fehlende, rote, nicht prüfbare oder zu alte Marke (`praxis_freigabe()`) statt Marken-Halt: in der Ausgabe vor Protokoll, Schließen und Räumen sowie zusätzlich im Schließ-Kommentar. Hart bleiben Hans' Wort bzw. Tafel-Stellung `abschluss`, ungelandete Zweige, unsaubere Ordner, eine nicht als leer belegte Code-Seite und eine arbeitende Sitzung. Ohne brauchbare Marke werden die Landungsbelege direkt gegen `origin/main` geführt; mit gültiger grüner Marke bleibt deren Merge-Abdeckung maßgeblich. Bei ausgefallener Prüfung schließt `ende` mit geschriebenem und frisch gegengelesenem Vermerk, ohne Räumen; eine danach lesbare Prüfung ohne harten Fund gibt das Räumen frei, auch mit gemeldeter Marke. `ende --verworfen` hält bei Ausfall weiter ganz an. Der Praxis-Lauf nach der Landung bleibt unverändert; ein Fehler wird weiter zur Befund-Akte; im Alt-Weg ohne Ticket-Ordner, ohne gemergten PR und ohne Marke bei vollständig gelesenen Kommentaren, und bei verworfenen Alt-Tickets ohne Landungsbeleg und ohne gemergten PR, entfällt das Tor (Blatt `11c_8_orca_ticket.md`).

## Abnahme-Sperre — `scripts/abnahme_sicht.py` *(SYS-COCKPIT-01 W17-1, #6117)*

Hat ein Ticket eine **sichtbare** Cockpit-Änderung gelandet, gehen `FERTIG` (`nachzug.py --bericht`) und `ende` (auch `--pruefen`, `--verworfen`) erst mit gültiger Abnahme durch; `landen` ist unberührt. **Sichtbar:** `tools/cockpit/**`, `scripts/cockpit_*.py`, `config/uebersetzer_freigabe.json`; ausgenommen `*_start.py`, `cockpit_umstellen.py`, `pruefen_e15.py`, `messung_detailseiten.py`, `vergleich_*`. Gelesen wird die Merge-Historie von `origin/main` im `ks-bau`-Klon (`ende` holt vorher, `--pruefen` und `FERTIG` nicht; scheitert das Holen, sperrt ein lokal belegter Fund trotzdem); auch eine aus den sichtbaren Pfaden hinaus verschobene Datei zählt (`--no-renames`). Bei `--verworfen` (mit oder ohne Ordner) entscheidet der Ticket-Zustand, nicht die Verworfen-Marke: ein geschlossenes Ticket prüft die Abnahme nicht (nur noch Räumen), offene Tickets bleiben gesperrt. Die Abnahme ist **ein** Kommentar am Ticket; es zählt der jüngste, er muss jünger als der Merge sein:

```
ABNAHME COCKPIT #<nr> stand=ks-bau#<pr der jüngsten sichtbaren Landung>
Ja: „<Wortlaut mit ja>“ · <JJJJ-MM-TT> · <Link zum Kommentar oder „Chat ticket-<nr>“>
Foto: <Link oder Pfad>, Stand mit Live-Daten nach der Landung
Kachel: <Name>
Sagt: <Satz>
Tue: <Satz>
Laie: <Satz>
Kachel: <Name> · Sätze: <Fundstelle>
Nicht gezeigt: keine
```

`Ja:` gilt, wenn der Wortlaut mit „ja“ als eigenem Wort beginnt („ja, kein Einwand“), sonst wenn er „ja“ als eigenes Wort ohne nein/nicht/kein enthält. **Jede** genannte Kachel braucht einen Namen und dazu `Sagt:`, `Tue:`, `Laie:` oder `· Sätze: <Fundstelle>`. Ein Codezaun (drei Backticks oder drei Tilden) irgendwo im Kommentar macht ihn ungültig.

Reine Reparatur ohne sichtbare Wirkung: erste Zeile mit Zusatz ` ohne-sicht`, dann `Ja:` und `Grund: <Satz>`. Nie gültig mit „durch die Sitzung“, „Halte-Tafel“ oder „vorläufig“ **in irgendeiner Zeile**, außer in Zeilen, die mit `Kachel:`, `Sagt:`, `Tue:` oder `Laie:` beginnen. **Ausfall:** ohne sichtbare Landung wird das Ticket nicht gelesen; sichtbare Landung und unlesbare Kommentare sperren („Abnahme nicht lesbar, erneut versuchen“); unlesbare Historie (Git, Fetch, kein Klon) ist laut: `FERTIG` geht mit der Vorzeile „Abnahme ungeprüft: <Ausnahmeart>“ hinaus (auch in der Formfehler-Meldung; der volle Text steht nur im Protokoll; der Merker gegen Doppelversand zählt die Vorzeile nicht mit), `ende` schließt mit Ausfall-Vermerk und räumt nichts, `--verworfen` bleibt gesperrt. Die Echtheit des „ja“ und von „Nicht gezeigt“ prüft das Skript nicht.

## JSONL-Anhängen — `scripts/ablage_zustand.py` (W11.3.4, #3119)

Herzschlag #5448: [örtlicher Planer-Zusatzweg, Ablage und Betriebsnachweis](scripts/16_herzschlag.md#5448--kommentare-zusätzlich-an-den-örtlichen-planer).

`anhaengen(name, zeile, melder=None, timeout=None) -> bool` ergänzt die JSON-Ablage (`lies`/`aendere`): eine ASCII-sichere JSON-Zeile unter dem Bestandsschloss, inklusive Heilung eines fehlenden Zeilenendes, ohne Rotation oder Gesamtdatei-Lesen. Ort `KS_ABLAGE_ORDNER`, sonst Benutzer-Ablage `ks-bau`; Sidecar `<datei>.lock`. Jeder Fehler meldet eine Zeile und `False`, auch ein defekter Melder wirft nicht. Default-Schloss 5,0 s aus `pruefer_rotation`; Poll 0,05 s nur außerhalb von Windows, unter Windows OS-Warteschlange; Hook setzt 0 s, um vom 10-s-Hook-Timeout kein Wartebudget zu verbrauchen (Konflikt: stderr, keine Log-Zeile, Versand unverändert). Aufrufer: `herzschlag._protokoll_schreiben()` und Claude-Hook (`absender_hook.jsonl`). Keine CLI, kein Dry-run; Risiko: eine zusätzliche Datei je Protokoll und ungekürztes Wachstum. Rücknahme: `git revert`, vorhandene Protokolle nicht löschen. Details/Grenzen: [Herzschlag](scripts/16_herzschlag.md#W1134--hook-abgleich-und-gesperrtes-anhängen).

## Kontingent-Stand — `scripts/kontingent_stand.py` (#5534, E1/E3; #5540, 6a)

W-MW-6/6a: Text zeigt `rest_text()` (freier Prozentrest, Erneuerungszeit und Rest je Stunde);
JSON ergänzt `menge` (`bekannt`, `unvollstaendig`, `fehlend`), `rest_je_stunde`, `rest_prozent`
und `rest_bis`. Die Rechnung nimmt das Minimum der langen Fenster aus `Restprozent / max(0,25,
Stunden bis Reset)`. Erreichter Reset und fehlende Werte bleiben unbekannt, nie null oder 100 %
frei; unvollständige Zahlen dienen nur der Anzeige. Claude-Konto-Zuordnung bleibt in PR 1 offen;
agy-Zahlen gelten nur für Gemini. Die gemeinsame Betriebswahl (`pruefer_rotation.sortiere()`)
nutzt einen Bewertungszeitpunkt je Wahl und einen gelesenen Stand, ohne zusätzliche Abfrage:
Konto-Schutz und Freigaben, Hand-Einstufung bei hoch (bei normal nur Bau/Prüfung), dann bekannte
Menge, Rest je Stunde, klein, Pi vor OpenCode und Name. Keine Reihum-Drehung, keine nachgelagerte
zweite Ordnung. Normale Zugänge bleiben vor der Zen-Reserve, je Gruppe dieselbe Ordnung.
Details: [Prüfer-Wahl](scripts/8_gegencheck.md), [Bau-Wahl](scripts/9_build.md).
`rang_sperre` gilt je Programm/Modell; `kandidaten()` berechnet ihn aus demselben Messwert
und Zeitpunkt wie den Rest. Der Snapshot aus `wahl_reihe()` wird mitgereicht; `sortiere()`
füllt den Rang nur bei fehlendem Feld aus Konto-Sperren. Keine Rang-Nachsortierung.
Der Grund-Satz jeder automatischen Wahl (auch Folgeplatz/Einzelkandidat) nennt fehlende
Eignungsnachweise und die Einstufung von Hand als ungemessenen Ersatz, ohne die Ordnung
zu ändern. Die vorhandene Rest-Angabe nennt ein ungemessenes Kurzfenster ausdrücklich;
ein jüngerer freier Langstand wird dadurch weder gesperrt noch vollständig frei behauptet.

W-MW-12c (#6084) ersetzt W-MW-12b: Zeigt eine Messung nach der Absage Rest, zählt der Leer-Merker für diese Wahl nicht. Eine ältere oder fehlende Messung lässt das Konto nur hinten stehen, auch beim Bauen und bei Smoke. Zeigt die Messung leer, gilt genau ihr Reset; ein Merker verlängert ihn nicht. Anbieterzeiten bleiben ungekappt, ohne Anbieterzeit gilt `bis=None`; jede Absage trägt `seit`. Ein erfolgreicher Endbefund entfernt den Leer-Merker unter Schloss, auch nach verworfenen Absagen; eine Absage unter den Endbefunden hat Vorrang. Melde- und Aktenfelder bleiben erhalten. Erfolg melden auch Bau, GO-Nachprüfung und Prüfgut, Holdout bleibt ohne Meldung. Auftragsgedächtnis, Gleichzeitigkeits-Bremse und Familien-/Freigaberegeln bleiben. 24 Stunden gelten nur für Meldedoppel unbekannter Fenster, nicht für die Wahl. Rückweg: zusammenhängende Code-Änderung zurücknehmen, keine Merkerdatei löschen. Tests: `tests/test_guthaben_leer_6084.py`, `tests/test_guthaben_leer_vertraege_6084.py`, `tests/test_bremse_kurz_merken_6187.py` (simulierte Konten und Uhr, kein Beleg für echtes Auffüllen).

Zweck: vorhandenen Orca-Stand je freigegebenem Konto bewerten (`ok`, `leer` mit Rückkehr, `ungewiss`, `fehler`), Konten ohne Zahl auflisten und die Modellwahl speisen: alle Wege (Prüfer-Paar, Prüfer-Ersatz, Bau-Wahl, `erstwahl`) überspringen `leer` und nennen Konto, Quelle, Stand und Rückkehr (`[kontingent] HINWEIS:`, einmal je Konto je Auswahl); `ungewiss`+`hinten` bleibt wählbar, nur hinten (`kontingent_hinten`). Reicht die Wahl nur wegen `leer` nicht, wird ohne Leer-Filter gegengerechnet: kein Zen-Griff, Bericht `nicht_pruefbar: "kontingent"` und `kontingent_bis` (früheste Zeit für die nötige Zahl Familien), Exit `EX_RUN_ERROR`. `--pruefer-override` startet auch auf leerem Konto mit lautem Hinweis. Ein `lesen()` je Auswahl vor dem Schloss, kein Cache; Leser-Ausfall läuft wie bisher mit dem Merker. Aufruf: `python scripts/kontingent_stand.py [--json]`; Exit 0 Quelle lesbar, 1 nicht gelesen/lesbar, 2 Aufruf. Zeiten Europe/Berlin. E5: derselbe Leser-Aufruf liest zusätzlich die 5-Stunden-Fenster von ChatGPT/Codex und opencode-go (`session`) sowie Agy/Gemini (`gemini-5h`, Orca `windowMinutes=300`). Eigene Leser-Liste `kurze_fenster`, Bewertung/Anzeige je Konto in `kurz`; Cockpit-Werte und Kosten-Trace bleiben unverändert. Ein volles langes oder kurzes Fenster mit bekanntem künftigem Reset sperrt bis zu diesem Reset, unabhängig vom Messalter; bei mehreren leeren Fenstern gilt die späteste Rückkehr. Nicht volle Messungen bleiben bis zum Reset `ok` und liefern Rest-Obergrenzen, auch nach mehr als 24 Stunden. Fehlender oder zukünftiger Messzeitpunkt bleibt ungewiss; das Stand-Alter bleibt in der Anzeige sichtbar, ist aber keine Wahlgrenze. Voll ohne Reset bleibt `ungewiss`+`hinten`. Fehlende Zahlen, erreichte Resets oder sonst ungewisse kurze Fenster ohne `hinten` ändern keinen Status; kurzer Rest verbessert keinen ungewissen langen Stand. Je Konto ohne kurze Zahl steht in Text und JSON „5-Stunden-Fenster unbekannt“, auch bei Claude (hier nicht gelesen). `fenster` und die Liste ohne Zahl beziehen sich weiterhin auf die langen Fenster. Risiko: lesende Orca-/Inventar-Aufrufe, keine Schreiboperation; fehlende Zahlen bedeuten nie freien Rest, alte Zahlen im laufenden Resetfenster nur Rest-Obergrenzen. Rückweg: `KS_KONTINGENT_LESEN=aus` verhindert den Leser-Aufruf, dauerhafte Rücknahme per Revert. Tests: `python -m pytest tests/test_kontingent_stand.py tests/test_kontingent_wahl.py --durations=10` (Orca ersetzt).

W-MW-2b (#5535): `scripts/commandcode_kontingent.py [--json]` liest einmal `pi /commandcode-quota` per RPC (Exit 0 gelesen, 1 nicht gelesen); `kontingent_stand.lies()` ruft diesen Leser neben Orca auf. Quelle für Command Code ist `pi /commandcode-quota`, keine Kontonamen oder Rohtexte, kein Cache. Start mit `--no-tools`: ein unbekannter Slash-Befehl darf keine Werkzeuge erhalten. RPC-`response` fuer `id=q` mit `disposition=started` oder `queued` bedeutet Modellauftrag statt Kontingent-Befehl und fuehrt sofort zum Abbruch; `handled` ist der Normalfall (pi 1.4.0, `docs/rpc-commands.md`, `prompt`). Ebenso sofort abbrechen bei `success=false` fuer `q`, `extension_error` sowie `notify` mit `error`/`warning`. Andere `info`-Meldungen ohne bekannte Zeile (`Credits`, `Usage`, `Usage (billing period)`, `Usage windows:` oder `Plan:`) werden ignoriert. Der Befehl rundet: ab 99,5 Prozent gilt das Guthaben als voll. Fehlen credits oder usage oder fehlt die Ueberschrift `Usage (billing period)` (blosses `Usage` reicht nicht), wird die Monatsprozentzahl verworfen. Auch ein Topf von 0 (`Remaining: $0.00 of $0.00`) liefert Monatsprozent `None`, niemals scheinbar freie 0 Prozent; die Fenster bleiben separat lesbar. Reset konservativ: `renews ... (today)` ist bereits erreicht und bleibt ohne Reset. Bei `(Nd)` muss der genannte Kalendertag zu Stand plus N-1 oder N Tagen passen; dieser Tag liefert das Jahr und sein UTC-Tagesende den Reset, sonst unbekannt (auch ein unpassender 29. Februar). Stunden/Minuten ab Stand, `in N days` plus N+1 Tage; `renewed` ohne Reset. Unbenutzte rollende Fenster ohne Reset/mit `soon` erhalten die volle Länge ab Stand (5 Stunden/7 Tage; Hersteller: https://commandcode.ai/docs/resources/pricing-limits, „Both windows roll from first use“); `soon` bei Verbrauch bleibt unbekannt. Wartezeit 30 s ab Aufrufbeginn einschliesslich stdin-Schreiben und Lesen: 15 s Hersteller-Netzgrenze `QUOTA_TIMEOUT_MS` plus 15 s pi-Startreserve, sonst kann die Modellwahl hängen. Schreiben und Lesen laufen gemeinsam in einem Daemon, damit auch blockiertes stdin den Aufrufer nicht festhaelt; nach Meldung/Fehler wird der Prozessbaum beendet. Das gesamte Aufraeumen hat zusaetzlich hoechstens 5 s (`AUFRAEUMZEIT_S`, Wert ⚠ BAUCH, Schaden ohne Grenze: jede Modellwahl kann haengen), somit insgesamt 30 s plus 5 s Aufraeumen. Zuerst laeuft der vorhandene Prozessbaum-Helfer in einem Daemon mit halbem Restbudget als Warteanteil. Nur falls noetig startet danach ein zweiter Daemon fuer direkten `proc.kill()`; Reaping, E/A-Join und Schliessen bleiben innerhalb des Restbudgets. Rohre werden nur bei beendetem E/A-Thread geschlossen. Eine schon gelesene Antwort bleibt auch bei langsamem oder fehlerhaftem Aufraeumen gueltig; dann nur die neutrale stderr-Zeile `Prozess-Ende nicht bestaetigt`, kein Fremdtext. Ein blockierter OS-/E/A-Helfer kann als Daemon zurueckbleiben. Ein pi-Start je Abfrage, gemessen 1,7 s am 2026-12-31; parallel mit Orca rund 3 s Anzeige. Ausfall nur dieses Lesers: neutraler Hinweis, Command Code ungewiss, andere Konten unverändert; Orca-Ausfall wie bisher. Rückweg: `KS_KONTINGENT_LESEN=aus` verhindert beide Aufrufe, vollständig Revert. Die Test-Naht `lesen` ersetzt beide Quellen; `commandcode_lesen` ersetzt nur pi. Tests: `python -m pytest tests/test_commandcode_kontingent.py tests/test_kontingent_stand.py tests/test_kontingent_wahl.py --durations=10` (pi und Orca ersetzt).

E3-Audit-Nachzug: `run()` hält wegen leerer Bauer-Konten nur beim frischen Start eines Teils mit `bau`; Fortsetzen und Teile ohne Bau behalten das durchgereichte Modell mit Hinweis. Ein abgelehnter Prüfer-Override ist kein Kontingent-Grund: die Gegenrechnung muss mit unveränderten Freigabe-/Familien-/Bau-Ausschlüssen ein gültiges Paar liefern, ohne neuen Abruf oder Reservierung. Bei `smoke` und der Bau-Rückkehr gilt je Konto nur der gemessene Reset; ein Merker verlängert ihn nicht. Auch Importfehler des erst in `lies()` geladenen Lesers und unerwartete Leser-Ausnahmen ergeben `lesbar=False` mit neutralem Grund ohne Rohtext; `aus` lädt den Leser nicht. Ohne `tzdata` bleibt die Bewertung ladbar und verwendet explizite UTC statt Europe/Berlin. Nachprüfung, Holdout und Worker nennen bei leerer Auswahl durch passende leere Konten Kontingent und früheste Rückkehr; je Auswahl bleibt es bei einem frischen Leser-Aufruf. Worker berücksichtigen dabei die `routing`-Freigabe und ausdrückliche Ausschlüsse auch dann, wenn noch unpassende Modelle übrig sind. Nach dem Zen-Reserve-Zug wird die Gegenrechnung für den erweiterten Topf neu geprüft (ohne Abruf oder Reservierung). Ein Bericht `nicht_pruefbar: "kontingent"` bleibt im Graph ein Werkzeug-Ausfall (`PRUEF_INFRA_LIMIT`), mit Rückkehr-Zeit im Abbruchgrund, niemals GO. Auch die Prüfgut-Rotation nimmt `kontingent_hinten` mit und stellt es nach `reihum()` stabil hinten an.

## Weck-Weiche und Warteliste — `scripts/weck_weiche.py`, `scripts/weck_warten.py` (#6007)

Der Herzschlag legt reine Kenntnisnahmen am Ticket ab statt zu wecken, und ein Chat kann auf einen PR warten. Befehle: `python scripts/weck_weiche.py schalter an|aus|zeigen`; `python scripts/weck_warten.py eintragen|zurueckziehen <eigene-nr> --auf pr|ticket --repo <owner/name> --nr <n>` (`eintragen` mit `--frist-stunden h`) und `zeigen`. Kein Dry-run. Risiko: ein falsches „ablegen“ liegt bis zum nächsten Lesen. Rücknahme: `schalter aus` je Rechner, vollständig `git revert`; Ablage-Dateien bleiben liegen. Details, Werte und Grenzen: [Herzschlag](scripts/16_herzschlag.md#6007--weck-weiche-ablage-liste-und-warteliste).

## Modell-Hinweise — Windows-Vorlage (W11.2a, #3119)

`docs/worker/modell_hinweise.task.xml` bereitet `KS-Modell-Hinweise` vor: täglich 08:30 Ortszeit Europe/Berlin (Router R5, ⚠ BAUCH), `python scripts/langfuse_modell_bericht.py --hinweise-schreiben --ohne-kosten` im Hauptordner. `ks_ort_abgleich.py erzeugen` rendert `{KS_SYSTEM_ORT}`; `AUFGABEN_NAMEN` und `routinen_ausserhalb.json` binden denselben Namen. `StartWhenAvailable`, `IgnoreNew`, `InteractiveToken`, `LeastPrivilege`, `PT0S` (keine Stoppuhr) folgen dem vorhandenen Aufgaben-Muster. Schreibfehler: stderr `NICHT geschrieben`, Exit 1; Erfolg/ohne Schreibflag: Exit 0. Cockpit-Fehlermeldung nennt die Aufgabe, der Detail-Link führt zur Routinen-Liste. Prüfer `pruefen_e15.py` liest die Karte unverändert. Kein Anlegen, Deaktivieren oder Probelauf durch diesen Bau; Workflow und Tests bleiben liegen. Aktivierung und Nachweis-Tor folgen nach der Landung (siehe [Langfuse](scripts/14_langfuse_bewertung.md) und [Herzschlag](scripts/16_herzschlag.md)); Rücknahme des Baus: `git revert`.

## Späher-Adapter und Deny-Policy — Generatoren

- `scripts/generate_deny_policy.py`: projiziert `scripts/hooks/deny_policy.json` in die Harness-Konfigurationen; `python scripts/generate_deny_policy.py [--write]`; Default prüft, Exit 0 synchron, 1 Abweichung.
- `scripts/generate_recon_adapter.py`: erzeugt `.claude/agents/ks-recon-*.md` aus `.opencode/agent/ks-recon-*.md` einschließlich sichtbarer Reißleinen. `python scripts/generate_recon_adapter.py [--check | --write] [--quelle-dir DIR] [--ziel-dir DIR]`; Default nur Vergleich nach Zeilenende-Angleichung (CRLF = LF) (Kopf und Rumpf), Exit 0 synchron, 1 Abweichung/fehlendes Erzeugnis, 2 Quell-/Format-/Dateifehler. `--check` prüft auch die Quellen `.opencode/agent/ks-recon-*.md` auf `task: deny`; mehrere `task`-Einträge ergeben Exit 2. `--write` schreibt auch diese Quellen mit `task: deny` und ersetzt pro Datei atomar mit LF, danach prüft es selbst; keine gemeinsame Transaktion. Die Erzeugnisse tragen keinen Marker; `--check` meldet Handänderungen. Risiko: Handänderungen werden ersetzt, auch die Quellen können geändert werden; Rollback über den Git-Diff.

- `scripts/recon_abweichung.py`: prüft Späher-Spec ↔ Claude-Adapter mit dem Generatorvergleich sowie Beleg-Klammer, §-Verweise und Regelwerk-Pfad gegen das Späher-Papier; sichtbare Rollenformat-Ausnahmen in `ROLLEN_KLAMMER`. `python scripts/recon_abweichung.py [--spec-dir DIR] [--adapter-dir DIR] [--papier DATEI]`; Exit 0 synchron (still), 1 Abweichung mit Reparaturzeile auf stdout, 2 fehlende/unlesbare/ungültige Eingabe mit Grund auf stderr. Nur lesend, keine Reparatur; als eigener Hinweis-Schritt mit `continue-on-error: true` in `ks-papier`, blockiert keinen PR.

## Orca-Profilfreigabe — `scripts/orca_profil_freigabe.py` (GL-32)

Zweck: gesperrte Darstellungs-Schalter eines Orca-Profils freigeben. Dry-run:
`python scripts/orca_profil_freigabe.py zeigen [--db PFAD]`. Einschalten:
`python scripts/orca_profil_freigabe.py setzen --db PFAD [--mit-dashboard]`.
Risiko: schreibt in die Orca-Profil-Datenbank; nur bei geschlossener App.
Vorher wird eine SQLite-Sicherung im Profilordner angelegt und ihr Pfad angezeigt.
Rollback: `python scripts/orca_profil_freigabe.py zurueck --db PFAD --sicherung SICHERUNG`.
Ohne `--db` wird bei mehreren Profilen die Auswahl verweigert.

## strace-Pfad-Auswertung — `scripts/ks_bau_strace_auswertung.py` (#3543)

`notwendigkeit: muss` · SYS-KSBAU-01 W-KSBAU-1 Etappe 1.5, Konsument 6.4.
Zweck: Werkstatt-/Koeder-Zugriffe aus einer vorhandenen Datei von
`strace -f -y -e trace=%file` erkennen; reines Python/Stdlib, keine Prozessstarts.
Aufruf: `python scripts/ks_bau_strace_auswertung.py --protokoll strace.txt --erlaubt /produkt --koeder /ks-koeder-werkstatt-x7 --json`.
`--erlaubt <praefix>` und `--muster <text>` sind wiederholbar; eigene Muster
ersetzen die Konstante `STANDARD_MUSTER` (Quelle: Plan-Abnahme A2, Bauauftrag).
Praefixe gelten an Verzeichnisgrenzen, nicht fuer gleichnamige Nachbarn;
der Koeder und seine Unterpfade sind auch innerhalb erlaubter Praefixe Treffer.
Ausgabe: `treffer` je normalisiertem Pfad/Syscall mit `zeile`, `syscall`, `pfad`,
`muster`; `nicht_auswertbar` mit Zeile/Grund, `zeilen`, `exit_code`.
Strings werden C-/Oktal-dekodiert (Oktalbytes als UTF-8 mit surrogateescape),
aufgeloeste dirfd-Verzeichnisse mit relativen Pfaden verbunden. Rueckgabe-fd-
Aufloesungen erfassen auch Aliase; identische Pfade je Syscall zaehlen einmal.
PID-bezogene unfinished/resumed-Paare zaehlen einmal an ihrer Anfangszeile.
Exit **0** = keine Treffer/Fehler; **1** = Treffer (auch bei zusaetzlichen
Diagnosen); **2** = Aufruf-/Lesefehler, leere Datei oder nicht auswertbare
Zeilen ohne Treffer. Kein stilles Gruen bei kaputtem Protokoll; erkennbare
Pfade kaputter Zeilen bleiben im Ergebnis. Keine Mengen-/Zeitkappen.
Je Syscall zaehlen nur Eingabepfad-Argumente (Tabelle `PFAD_ARGUMENTE`, Quelle `man 2`);
Ausgabepuffer (readlink-Zieltext, getcwd) sind keine Zugriffe. Syscall ausserhalb der
Tabelle: alle Strings zaehlen, Name unter `unbekannte_syscalls` (Text: eigene Zeile).
Pfadargument ohne lesbaren String (z. B. Adresse `0x...`, EFAULT) und gekuerzte Pfade
(strace `-s`, Punkte nach dem Schlussanfuehrungszeichen) sind "nicht auswertbar" (Exit 2
ohne Treffer). `<unfinished ...>` gilt nur als Markierung am Zeilenende ausserhalb von
Anfuehrungszeichen; `+++ exited +++` und `--- SIG... ---` werden uebersprungen.
Grenzen: nur Dateisyscalls aus `trace=%file`, kein Netz und keine Exec-Argumente
oder Umgebung ausser den eigentlichen Pfaden; kein eigener strace-Start.
Nicht aufgeloeste relative Pfade bleiben relativ (kein erfundener Prozess-CWD),
Symlinks nur soweit strace sie aufloest. Der vorhandene WSL2-Container-Beleg
enthaelt sechs benannte Probe-Zugriffe plus fuenf weitere Werkstatt-Zugriffe
(Vorbereitung/Verzeichnis-open): insgesamt elf; ubuntu-latest noch nicht belegt.

## GitHub-Lese-Programm Phase je Set — `scripts/set_phase_prom.py` (GL-23 E2b)

`notwendigkeit: muss` · SYS-PCLAST-01 GL-23. Zweck: liest nur lesend von GitHub (`gh issue list --label wartet-auf-hans`,
`gh run list --limit 100`) und schreibt `ks_set_extern.prom` in `%KS_TOR_TEXTFILE_DIR%` (atomar, ASCII). Reihen:
`ks_set_wartet_auf_hans{set}`, `ks_set_ci_laeuft{set}`, `ks_set_extern_stand_zeitpunkt_sekunden`.
Aufruf: `python scripts/set_phase_prom.py schreiben` (ein Lauf, geplant alle 120 s) oder `... trocken` (zeigt, schreibt nichts).
Exit 0 ok · 1 Abfrage fehlgeschlagen (Datei unveraendert, eine Logzeile) · 2 `KS_TOR_TEXTFILE_DIR` fehlt.
Skript-Doku: `docs/tech/scripts/11q_wartezeit_auswertung.md` (Abschnitt „Phase je Set“).

## Dynamische KS-Bau-Messlatte — `scripts/ks_bau_lauf_messung.py` (#3543)

`notwendigkeit: muss` · SYS-KSBAU-01 W-KSBAU-1, Etappen 1.2/1.3 (nur dynamisch)/1.4.
Zweck: Werkstatt-Zugriffe durch Python aus frischen, leeren Temp-Arbeitsordnern
erkennen und sperren. Aufruf/Beispiel: `python scripts/ks_bau_lauf_messung.py probe --json`.
`--repo-root <Code-Ort>`, wiederholtes `--blocked-prefix <Pfad>` (ersetzt die sechs
Standard-Praefixe), `--log-dir <frischer-Ordner>` passen Quelle/Sperre/Ablage an.
`--result-file <json>` und `--summary-file <txt>` legen Ergebnis und Kurzbilanz
zusaetzlich ab (Ausgangswert: `_runtime/3543/ausgangswert_probe.{json,txt}`).
Standard-Ablage: `<System-Temp>/ks-bau-probe-<zufall>/` (bleibt zur Diagnose erhalten,
keine Ticket-Nummer/Repo-Kopplung); je Kommando JSONL mit Pfad,
Audit-Ereignis, Probe-Kommando und PID sowie getrennte stdout/stderr-Dateien.
Selbsttest-Protokolle sind separat und zaehlen nicht zum Ergebnis.
Selbsttest und Probe verlangen `ready` UND `exit` genau der direkt gestarteten
Interpreter-PID;
der Koeder-open-Treffer muss ebenfalls von dieser PID stammen. Unter Windows-venv
wird der Basis-Interpreter direkt gestartet, mit `__PYVENV_LAUNCHER__` wie im
CPython-Redirector (`PC/launcher.c`); venv-Paketumgebung und `sys.executable`
bleiben erhalten, statt die Redirector-PID mit der Interpreter-PID zu verwechseln.
Bei fehlendem Nachweis nennt Exit 3 die fehlende Pruefung, erwartete/beobachtete
PID, Kommando-Exit und vollstaendige stderr-Diagnose samt Log-Pfad.
Nur die exakt selbst angelegten Probe-Temp-Ordner sind von Mustern ausgenommen,
auch unter einem Werkstatt-Muster im Temp-Vorfahren; explizite Sperrpraefixe
(einschliesslich Koeder) und Secret-Sperren gelten dort weiterhin.
Zaehlung: ein normalisierter Pfad je Probe, aggregiert je Art und Sperrpraefix;
ein Pfad kann mehrere Praefixe/Muster treffen. Jeder Kommando-Exit wird ausgewiesen.
`denied` zaehlt verweigerte Effekt-Ereignisse getrennt von Werkstatt-Pfaden;
`denied_by_reason` nennt Schreib-, Secret-, Prozess- und Netz-Riegel. Kopfzeile:
Anzahl fehlgeschlagener/abgebrochener Kommandos und verweigerter Effekte sowie
`nicht_python_kinder` mit Programmnamen (`nicht_python_programme`).
`process_start`-JSONL-Zeilen protokollieren in allen Probe-Arten Programm und
Argumente auditierter Kindstarts; `unmonitored_children` nennt je Kommando/Art
und insgesamt nur Python-Startversuche ohne gesicherten Hook-Weg oder ohne
eigenen `ready`-Nachweis. `ready` enthaelt eigene PID und Eltern-PID (`ppid`).
`python_child_starts` zaehlt Python-Startversuche; `missing_child_ready` nennt
die fehlenden eigenen Nachweise: jeder als sicher eingestufte Python-Start traegt
eine eindeutige Start-Kennung (PID + Zaehler + Zufall) in seiner `process_start`-
Zeile und in der Umgebung des Kindes; die `ready`-Zeile des Kindes muss genau
diese Kennung tragen. Die Zuordnung laeuft bewusst NICHT ueber die Eltern-PID:
unter einem Windows-venv schiebt der Redirector (`PC/launcher.c`) einen
Zwischenprozess ein, dessen PID dann als `ppid` der `ready`-Zeile steht (CI-Lauf
47365701901). Doppelte `ready`-Zeilen und ein Start ohne Kennung gleichen keine
Luecke aus; bereits verweigerte unsichere Starts werden nicht doppelt gezaehlt.
Beide Zaehler stehen je Kommando, Art und insgesamt sowie in der Kopfzeile.
Ein vorderer PYTHONPATH-Eintrag allein ist kein Nachweis: ein ueberdeckendes
`sitecustomize.py` kann den Hook verhindern.
Fehlt ein Nachweis, hat `nicht_messbar`/Exit 2 auch bei Treffern Vorrang.
Auch ein vom Betriebssystem abgelehnter sicher eingestufter Startversuch ohne
`ready` gilt konservativ als Messluecke.
Jeder gehakte Prozess schreibt beim Start `ready` und beim Ende `exit`;
`python_children_without_exit` zaehlt ueberwachte Kinder, die bei der Auswertung
noch liefen (`ready` ohne `exit`, je PID). Auch das ist Exit 2, nie gruen oder rot:
ein noch laufendes Kind kann danach zugreifen. Ein solches Kind laesst den
Probe-Temp-Ordner unter Windows liegen (er ist gesperrt, solange das Kind laeuft);
der Pfad steht dann in der Fehlermeldung.
`nicht_python_kinder` zaehlt getrennt je Kommando/Art und insgesamt die nicht als
Python erkannten Startversuche; `nicht_python_programme` nennt Programme mit Anzahl.
Dieser Zaehler aendert das Urteil nicht: Nicht-Python-Zugriffe bleiben die bekannte
Grenze 1.4, der volle Nachweis kommt erst mit strace in Etappe 6.4.
`failure_causes` je Art/Kommando unterscheidet Werkstattzugriff, Schutz-Abbruch
und Kommando-Fehler ohne Audit-Treffer (Ursachen sind nicht exklusiv).
`collection_errors`/`pytest_collection_errors` zaehlen die pytest-ERROR-Summary;
`exception_lines_by_type` und `diagnostics` erhalten Fehlerarten und Diagnosezeilen
ohne Kappe; dies ist keine Behauptung, jeder Abbruch sei Werkstatt-Kopplung.

Exit **0** = gruen, keine Treffer, null verweigerte Effekte, null unueberwachte
Python-Kindstarts, keine noch laufenden ueberwachten Kinder (`ready` ohne `exit`)
und alle Kommandos der Sammel-/Teilprobe erfolgreich (kein Volltest-Nachweis); **1** = rot,
mindestens ein Treffer (auch bei zusaetzlichen Kommando-Fehlern); **2** = Aufruf-/
Lauf-Fehler ohne messbares Rot oder Python-Kindstarts ohne gesicherten Hook-Weg
(diese Messluecke hat auch bei Treffern Vorrang vor Exit 1);
unerwartete Ausnahmen am CLI-Einstieg werden mit Fehlerart als Exit 2 gemeldet;
**3** = Selbsttest/Hook-Nachweis gescheitert,
„Probe erkennt Öffnungen nicht sicher“. Kein stilles Gruen bei ausgefallener Probe.
Menge: alle `scripts/*.py` mit echtem argparse-Import (AST, auch lokale Imports),
keine Namens-/Import-Whitelist und keine Selbst-Freigabe. Jedes wird mit `--help`
unter Effekt-Schutz gestartet: Schreiben ausserhalb des eigenen Probe-Temp,
Netz und auditierte Prozessstarts werden vor dem Effekt verweigert und gezaehlt:
`os.startfile`/`os.startfile/2`, `os.system`, `os.exec`, `os.spawn`,
`os.posix_spawn`, `pty.spawn`, `os.fork`/`os.forkpty`. `subprocess.Popen`
erlaubt nur denselben Python-Interpreter mit vererbtem Hook-Weg;
Python-Kinder ohne diesen Weg (z.B. `-I`/`-S`/`-E`) werden ebenso verweigert.
Auch in Collection/Teiltests werden Python-Starts mit `-I`/`-S`/`-E`, fehlendem
eigenem PYTHONPATH-Eintrag an erster Stelle oder fehlender Hook-Konfiguration verweigert und
als Messluecke gezaehlt (Exit 2, nie gruen). `os.spawn`, `os.exec` und
`os.posix_spawn` pruefen ebenfalls Argumente/Umgebung. Shell-, Dateizuordnungs-,
pty- und fork-Starts haben keinen sicheren argv-/Umgebungsnachweis: erkennbar als
Python gestartete Programme zaehlen als `unmonitored_children`, andere als
`nicht_python_kinder` (bei opaken fork-Ereignissen ist der Ereignisname statt eines
unbekannten Programmnamens angegeben). Das Protokoll erfasst
Startversuche, auch wenn sie verweigert werden oder das Betriebssystem sie ablehnt;
es behauptet keine vollstaendige Beobachtung aller Nachfahren.
Syntaxdefekte und AST-belegte Tk-Fensterstarts ohne Parser-Aufruf werden mit
Datei/Zeile/Grund in `skipped_help` ausgelassen (Tk ist nativ; `--help` wird dort
nicht ausgewertet und kann auf ein Fenster warten); `help_coverage`
nennt geplante Proben/Auslassungen. Reine argparse-Erwaehnung ist kein Import.
Dazu `pytest --collect-only -q tests/` und die drei festen Dateien
`test_ks_paths.py`, `test_doc_paths.py`, `test_cli_adapter_envelope.py`
(Pfadbildung, Dokumentzugang, CLI-Fehlerweitergabe). Eigene Messlatten-Metatests
sind ausgeschlossen: ihre verschachtelten Proben ersetzen die Hook-Konfiguration
und wuerden die aeussere Probe strukturell nicht messbar machen.
Keine Stoppuhr im Produkt: stdin DEVNULL, Fortschrittsmeldungen je Kommando auf
stderr, Roh-Ausgaben fortlaufend in Dateien; Cache-Plugin und Bytecode-Schreiben aus.
`--confcutdir` = Code-Wurzel verhindert das Einsammeln der Elternverzeichnisse
aus neutraler CWD; `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` schliesst fremde installierte
Auto-Plugins aus (keine SDK-Telemetrie vor Collection), Projekt-conftest bleibt aktiv.
TEMP/TMP/TMPDIR zeigen je Kommando auf dessen eigenen Probe-Temp, nicht auf den
globalen Temp-Ordner. Explizite Sperren greifen auch dort immer; Muster greifen
vor jeder pauschalen Temp-Freigabe. Nur eigene Probe-Ordner sind musterfrei;
beim Code-Ort wird dessen absoluter Standort ausgeblendet, relative Datenpfade
bleiben messbar. Muster sind Pfadkomponenten, keine Modulnamen-Teilwoerter.
Sperrpraefixe und Muster pruefen sowohl den angeforderten absoluten Namen als
auch das aufgeloeste Ziel: ein Symlink aus gesperrtem Papier auf ein neutrales
Ziel bleibt ein Treffer.
Im `--help`-Lauf werden relative Mutationspfade mit gesetztem `dir_fd` bzw.
`src_dir_fd`/`dst_dir_fd` als `write-guard` verweigert und gezaehlt: ihr Ziel ist
nicht gegen die CWD aufloesbar. Dies gilt fuer die auditierten fd-Felder von
mkdir/remove/rmdir/rename/link/symlink/chmod/chown/utime; `None` und der CPython-
Sentinel `-1` bedeuten kein fd. Das `open`-Audit-Ereignis enthaelt kein dir_fd;
auch hier besteht kein allgemeines Sandbox-Versprechen.

**Dry-run:** keiner (dies ist selbst ein echter Messlauf).
**Risiko:** Collection importiert vorhandene Testmodule; Python-Schreibzugriffe
ausserhalb des eigenen Probe-Temp und die gesperrten Datenzugriffe werden verweigert,
Fehler bleiben sichtbar. Secret-Pfade werden vor dem Oeffnen gesperrt: komponentenweise
und ohne Beachtung der Gross-/Kleinschreibung `.env*`, `*.key`, `*.pem`, `id_rsa*`,
`*.p12`/`*.pfx`, `credentials*`/`.credentials*` sowie `.ssh`/`.aws`/`.azure`;
zusaetzlich `G:/config.txt` (Datei laut Hans (2026-12-18) laengst geloescht; der Sperre-Eintrag bleibt als Schutz, falls sie wieder entsteht) und Home-Anmeldungen von Codex, Claude, OpenCode, pi,
gcloud, gh/hub, Docker, npm, netrc und git-credentials. Angeforderter Pfad und
aufgeloestes Ziel werden geprueft, auch innerhalb eigener Probe-Ordner.
Dies ist eine benannte Muster-/Pfadsperre, keine Erkennung beliebiger Geheimnisse.
Collection/
Test erlauben lokale Loopback-Testserver und Nicht-Python-Kinder (unten genannte
Blindstelle), aber keine Python-Netzverbindungen nach aussen. Kein Sandbox-Versprechen.
**Rueckweg:** nicht mehr aufrufen; keine Installation oder Konfigurationsaenderung;
eigene unversionierte Messdateien bleiben erhalten, keine automatische Loeschung.
**Grenze (1.4):** Audit-Hook + `sitecustomize` sehen nur Python nach Hook-Installation.
`ctypes.dlopen`/`ctypes.call_function` werden nicht gesperrt: bereits das Laden
nativer Bibliotheken gehoert zu legitimen Python-Imports. Prozessstarts ueber
ctypes oder andere native Erweiterungen sind daher nicht abgedeckt; der
Prozessschutz gilt nur fuer die oben benannten Audit-Ereignisse.
Bash, git und andere Nicht-Python-Kinder, fruehe Interpreter-/`.pth`-Zugriffe,
Dateideskriptoren ohne Pfad und Python mit `-I`/`-S` oder entferntem PYTHONPATH
sind nicht vollstaendig erfasst; fehlender Hook im direkten Kind bricht laut ab:
`ready` und `exit` muessen dessen beim Start erfasste PID tragen, ein Enkel-Nachweis reicht nicht.
Ein `sitecustomize.py` im Skript-/Arbeitsordner des Kindes kann den Messhaken
ueberdecken; das bleibt nur als fehlender `ready` sichtbar. Startet ein solches
Kind selbst ein gehaktes Enkelkind, das die geerbte Start-Kennung traegt, gilt der
Start als belegt — die Zugriffe des ueberdeckten Kindes selbst sieht die Probe dann nicht.
`os.stat`/`os.lstat`, `os.path.exists`, `Path.is_file`/`Path.stat` und `os.access`
erzeugen keinen passenden Audit-Event und sind eine ausdrueckliche Blindstelle.
Ein verweigerter Zugriff kann eine echte Werkstatt-Abhaengigkeit beim Import
sichtbar machen und damit Collection/Test schon vor der Testausfuehrung abbrechen;
ein roter Ausgangswert ist deshalb kein bestandener oder vollstaendiger Testlauf.
Nur Sammel- und Teilprobe (`--help`, Sammeln, kleine Testmenge), **kein Vollbetrieb**.
Der volle dynamische Nachweis kommt erst mit strace in Etappe **6.4**;
der strace-Auswerte-Baustein (1.5) ist eigenstaendig (`scripts/ks_bau_strace_auswertung.py`, eigener Katalog-Abschnitt) und in `ks_bau_lauf_messung.py` nicht eingebunden; er wertet das Protokoll aus 6.4 aus. Der statische
Zaehler (1.1) ist unten als eigener Unterbefehl dokumentiert.
Katalog-Ablageabweichung: der Auftrag begrenzt Schreibrechte ausdruecklich auf
diesen Index statt des sonst vorgesehenen neuen Katalog-Blatts.

**Statischer Zaehler (Etappe 1.1, SYS-KSBAU-01 W-KSBAU-1): `zaehler`.**
`python scripts/ks_bau_lauf_messung.py zaehler [--json] [--wurzel <git-repo>]
[--semgrep <pfad>]`. Ziel: rot/Exit **1**, wenn eine rote Kopplungs-Art Treffer
hat; gruen/Exit **0**, wenn alle roten Arten 0 sind und alles messbar war;
nicht messbar/Exit **2**, wenn keine rote Art Treffer hat, aber eine Art nicht
messbar ist (z.B. fehlendes semgrep) — nie still gruen. Rote Arten (je Art
Dateien und Treffer, eigene Ergebnisse): `werkstatt_literal` (C3
`git grep -lIE 'G:[/\\]'`, C23 `git grep -lIF '//g/'`, C24
`git grep -lIE '"G:"'`, jeweils mit den neun Ausschluessen, wörtlich aus dem
Plan, Abschnitt „Zaehlbefehle“; Teilzahlen C3/C23/C24 separat, Dateien als
Vereinigung, Treffer als Summe der Zeilentreffer je Muster — dieselbe Zeile
kann fuer mehrere Muster zaehlen), `papier_verweis` (C5
`docs/(vorhaben|befunde|belege)|_archive/`, wörtlich aus demselben Plan-Abschnitt,
Quelle berichtigt durch Router Z3), `self_hosted` (`self-hosted`, Ausschluesse
wie C3, Beleg 1.0 Satz SH), `hook_werkstatt` (jeder `command`-Aufruf unter
`hooks` in getrackten JSON/TOML-Harness-Konfigurationen von Claude, Codex,
Pi und OpenCode, der `$CLAUDE_PROJECT_DIR` mit Pfadfortsetzung oder ein festes
Werkstatt-Literal enthaelt; die Variable bindet den Aufruf an den Projektbaum
und zaehlt ausdruecklich rot, Plan 1.1/Tabelle (b), Router Z2).
Hook-Treffer sind Aufrufe, nicht Zeilen: mehrere Aufrufe auf einer Zeile zaehlen
einzeln; Dokumentation, Kommentare und andere Felder zaehlen nicht als Hooks.
`je_datei` weist die Aufrufe je Konfiguration aus (Erwartung fuer
`.claude/settings.json`: 19). JSONC ist nicht unterstuetzt.
Weitere rote Art: `file_wurzel_als_papier_ort` (semgrep, Regel `probe_c.yml`
v2 wörtlich aus `docs/belege/3543_vergleich_1_0/probe_c.yml`, je Lauf in einen
Temp-Ordner geschrieben; Befehl wörtlich aus dem Beleg, Abschnitt 2, inklusive
`--x-ignore-semgrepignore-files`, sonst ueberspringt semgrep `tests/`).
Information (nie Rot): `file_wurzel` (C4 `__file__`-Wurzeln, `*.py`, wörtlich
aus dem Plan) — legitimer Code-Ort, nur Migrations-Zaehler. `--wurzel` Vorgabe:
`git rev-parse --show-toplevel` im aktuellen Arbeitsordner, nie fest verdrahtet;
schlaegt das fehl, Exit 2 statt geratenem Ort. `--semgrep` Vorgabe: Suche auf
PATH; fehlt semgrep, ist `file_wurzel_als_papier_ort` nicht_messbar und das
Urteil hoechstens Exit 2, nie still gruen. Rot (Exit 1) hat Vorrang, auch wenn
eine andere Art nicht messbar ist: die gemessenen Treffer sind echte Kopplung.
Das Gesamturteil der Messlatte liefert `messen`: `zaehler` + `probe` in einem
Lauf (rot, wenn einer rot; sonst nicht_messbar, wenn einer nicht messbar ist,
Exit 3 behaelt die Bedeutung Selbsttest-Scheitern; sonst gruen), Optionen von
beiden Unterbefehlen (`--repo-root`, `--semgrep`, `--blocked-prefix`,
`--log-dir`), Ergebnis-JSON mit den Feldern `statisch` und `dynamisch`.
Grenzen: git grep liest nur versionierte (getrackte) Dateien (Beleg 1.0,
Abschnitt 1); alle git-grep-Muster sind zeilenbasiert, Kommentare auf derselben
Zeile zaehlen mit; semgrep scannt nur `scripts/` und `tests/` als Python (Beleg
1.0, Abschnitt 2), ohne Login nennt der JSON-Zeilentext 'requires login' — der
Zaehler liest nur results/Zaehlfelder und bleibt davon unabhaengig; Startkosten
von semgrep rund 20 s (Beobachtung aus dem Beleg, kein Produkt-Timeout: keine
Stoppuhr); die eigenen Suchmuster-Literale der Messlatte selbst
(`scripts/ks_bau_lauf_messung.py`) zaehlen wie jede andere Datei mit — keine
Selbst-Freigabe. strace-Auswertung (Etappe 1.5) bleibt ausgesperrt.
Ausgangswert (Etappe 1.3, statischer Teil, Messstand des Zaehler-Baus):
`_runtime/3543/ausgangswert_zaehler.{json,txt}` — **rot, Exit 1**, Zahlen je
rote Art und Information getrennt.

### Cockpit W3 — Audit Runde 2: unabhängiges P-Test-Soll (#2818)

`notwendigkeit: muss`. Betroffene Dateien und Abhängigkeiten: `tools/cockpit/pruefen_e15.py` (`Probe.vergleich` → Quarantäne-Rohtext A/B, Hülle und Browser-DOM), `tests/test_cockpit_pruefen.py` (direkter Ablauf plus opt-in Browser-Konsument), `docs/belege/cockpit_w3/e15/bericht.md` (Messstand-Abgrenzung), dieser Katalog (falsche Nachlauf-Aussage). Änderungsbedarf bei Produktcode, `worker_tafel.lage()`/Textausgabe samt #1846, Regeln, Wellen-Papier, `Uebergabe.md`, Hauptordner und Windows-Aufgaben: **leer**. Die früheren Skips, dynamische Halte-Grundstellung und Quarantäne-Diagnose sind im Ausgangsstand `3d1060dc1` bereits umgesetzt.

P-Test zählt unabhängig vom Produkt-Parser alle nicht leeren Rohzeilen ohne `#`-Anfang (nach Entfernen führenden Leerraums). Die Zahl muss der Summe aus gerenderten Einträgen und `defekte_anzahl` der Hülle entsprechen; Defekte zählen nur mit exakt sichtbarer Anzahlmeldung der Kachel. Der Detailvergleich DOM gegen Quell-Datei bleibt erhalten. Regressionen treiben `Probe.vergleich` ohne Glance: gültiger Bestand, still verlorene defekte/doppelte Zeile, verborgene Diagnose und sichtbar ausgewiesene Defekte. Keine neuen Zeit- oder Mengengrenzen.

**Kein sofortiger Sammler-Nachlauf bei HTTP 5xx.** Der Prüfer ruft den Sammler einmal auf und weist ausgefallene Vergleiche als nicht auswertbar aus (`test_sammler_wiederholt_5xx_nicht_still_sofort`). E15-Ergebnisse sind historische Messungen; auf dem nachgebesserten Endstand sind **alle zwölf ungemessen**. Neumessung und Wellen-Papier-Nachzug bleiben beim Router, insbesondere §4-Zusatzfelder und die Quellbindung von `ht_tafel` in §5/V19. Der bekannte Navigations-Abbruch der Zeitproben bleibt offen. Der nachstehende Abschlussnachweis gilt nur für den dort datierten historischen Lauf.

### Cockpit W3 E15 — zweite Audit-Nachbesserung (#2818)

2026-11-29, `notwendigkeit: muss`. Betroffene Dateien/Abhängigkeiten vor Änderung: `tools/cockpit/pruefen_e15.py` → direkte Quellaufrufe, Sammler, gerenderte Glance-Fakten, Edge und lokale Belegdateien; `tests/test_cockpit_pruefen.py` → echter DOM-Vergleich, Auswertung, Metadaten und CLI; dieser Katalog → Nachweis. Produktionscode, `worker_tafel.lage()` samt Konsumenten/Textausgabe, #1846, Regeln, Wellen-Papier, Hauptordner und Windows-Aufgaben: Änderungsbedarf **leer**. CWD bestätigt: `G:/00_AI_Projekte/01_Bau_System/Bau_System.worktrees/2818`. Ausfall-Isolation ist bereits im vorherigen Commit umgesetzt: abgeschlossene Wiedervorlagen-Hülle statt zweiter verschachtelter 120-s-Abfrage; Prometheus-Vertrag bleibt unverändert.

Wurzel-Fixes der Prüflogik: P-Ampel liest exakt die vier getrennten gerenderten Listen (auch zusätzliche/veraltete Einträge und falsche Gruppenzuordnung sind Fehler). P-Test liest Zählung, Ergebnis, Zeit, Titel und URL aller CI-Läufe sowie den jüngsten aussagekräftigen Lauf aus dem DOM; die vollständigen Quarantäne-Details bleiben geprüft. P-Browser akzeptiert nach Navigation ausschließlich den aktuellen Wert der Probe-Datei, nicht einen früheren Attrappenwert. `--nur <Kennung>` erlaubt wiederholbare Teil-Läufe; jedes Einzel-Ergebnis (auch „nicht auswertbar“) trägt `code_sha256`, `probe`, `cwd`. Die Hash-Bindung umfasst Sammler, Leser, Prüfer, Worker, Glance-Konfiguration und Seiten-Assets; Veränderung während der Messung verwirft den Abschlussbeleg. Keine neuen Produktgrenzen. **Korrigiert: kein sofortiger Sammler-Nachlauf bei HTTP 5xx**; bleibt die Quelle ausgefallen, ist ihr Vergleich nicht auswertbar, nicht fälschlich eine DOM-Verfehlung. Unabhängige Ausfallproben werden vor einer eventuell wegen fehlender Daten nicht messbaren Fensterzählung ausgeführt. Der nicht bindende Dienst-Ausfallversuch gehört nicht zu den zwölf E15-Prüfungen und wird nicht zusätzlich im Hauptlauf gefahren.

**Korrektur der früher unvollständigen Historie:** Der neue Bericht erzeugt eine Tabelle aus **allen** archivierten Haupt- und Teil-Ergebnisdateien, ohne frühere Werte oder fehlende Metadaten nachträglich umzuschreiben. Auch `archiv/20261129-104131` (P-Ampel/P-Test/P-Ausfall verfehlt, P-gh-Last nicht auswertbar) und `archiv/20261129-104251` (elf Prüfungen nach `wartet_liste.py`-Abbruch nicht auswertbar) gehören dazu. Die damaligen Prüferkorrekturen betrafen Textabgrenzung der Ampel, DOM-/Whitespace-Vergleich und null-Attribute bei f1/f2; `104251` ist kein fachlich bestandener Lauf. `113752`, `113934`, `115636`, `115947`, der bisher letzte Hauptlauf und alle `wiedervorlagen-fix*`/`ausfall-nachpruefung`-Ergebnisse bleiben mit ihrem Ergebnis in dieser Tabelle. `115636`: f7/f8-Probewrapper ohne UTF-8, danach korrigiert; `115947` und bisher letzter Hauptlauf: **Halte und Wartende** ausgefallen (unter anderem HTTP 504), nicht nur Halte. Alte gezielte Ausfallbelege hatten keine Code-/Probe-Metadaten; das wird nicht als vorhandener Hash-Nachweis ausgegeben. Die nachfolgenden älteren Katalogeinträge sind historische Teilstände, keine aktuelle Abnahme.

Reproduktion (V9: Ausgabe ausschließlich eigener Probe-Unterordner, `KS_ABLAGE_ORDNER` ungesetzt): `python tools/cockpit/pruefen_e15.py --glance <LOCALAPPDATA>/ks-bau/cockpit/glance/glance.exe --browser "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"`. Für eine gezielte Wiederholung zusätzlich `--nur P-Ausfall --belege <Ticket>/_runtime/w3/belege/e15/<eigener-Nachlauf>`; frischen `--probe <Ticket>/_runtime/w3/probe/<eigener-Ort>` verwenden. Der jeweils vorherige Hauptlauf wird verschoben, nicht gelöscht. API-Beleg: Context7 `/microsoft/playwright-python`, `locator.evaluate_all`, Sync-API und Navigationsereignisse, Abruf 2026-11-29.

**Abschlussnachweis:** Rolle/Brief gelesen ✓ · Reminder gelesen ✓ · Memories (`feedback_keine_pflaster_niemals_still.md`, `feedback_fallback_philosophie.md`, `feedback_bugfixes_immer_delegieren.md`) ✓ · Konzept-Zitat reproduziert: „E15 Prüfläufe (ohne echte Windows-Aufgabe)“ ✓. Auf endgültigem ausführendem Code-Stand vollständiger Hauptlauf **2026-11-29 11:26–11:37 UTC**, Probe `_runtime/w3/probe/e15-20261129-122642`, Port **8081**, echte Quellenablagen mit ungesetztem `KS_ABLAGE_ORDNER`: **12/12 bestanden und komplett, keine BAUCH-Verfehlung**. Belege (versioniert, nur Text, ohne Screenshots und Rohdumps) `docs/belege/cockpit_w3/e15/{bericht.md,ergebnis.json}` sowie Einzel-Ergebnisse `docs/belege/cockpit_w3/e15/<P-*>/ergebnis.json` mit identischem Code-Hash und Probe-Pfad; die Rohdumps bleiben im nicht versionierten Arbeitsordner `_runtime/w3/belege/e15/`. Prüfer-SHA256 `24aa64151e537ae0236a534935055a99b8e8cecc60223c1b0ca5be640c4e3f77`; danach nur Tests-Kommentar/Katalog nachgezogen, kein ausführender Code geändert. Alle 13 echten Quellen `ok`, keine HTTP-5xx-Wiederholung nötig. Der für f7 beabsichtigte Park-CLI-Exit erscheint laut im Protokoll und ist kein ungewollter Quellfehler.

Messwerte: P-Z2 A=B=Seite **28/29/15/123**; P-Ampel vier DOM-Listen exakt; P-Test sämtliche CI-/Quarantänefelder exakt. P-Ausfall **f1–f8 bestanden**, f8 echter V2-Hänger **120,281 s**, Vergessen bleibt `ok`, nur Wiedervorlagen-Kacheln rot. P-Treue **12/55 ohne Platzhalter**; P-145/P-Esc **380=380**, alle Fenster geöffnet/geschlossen, Tab und Fokus zurück; HTML-load **0,0116 s**, dynamisches DOM **0,1156 s** (nicht miteinander verwechselt). P-Reload a **300,387 s**, c2 **300,550 s** nach Laden, c1 Navigationsauftrag **0,0076 s** und DOM **1,044 s** nach Schließen; c2 kein Auftrag vor V5. Alter **5→7 min in 120,688 s**, voller Minutensprung innerhalb 75 s; alle drei Browser-Proben zeigen exakt den aktuellen Wert **150027**. P-Chip alle **55** um und zurück, Auswahl nach manuell/auto gleich. GitHub je Eimer: **core +54, graphql +9, search 0**. Z5-Mustersuche: **0** Browser-/Python-Schreibaufrufe.

Lokale Verifikation: Python **3.12.10**, pytest **9.1.1**, zwölf xdist-Worker, `python -m pytest tests/test_cockpit_erzeuger.py tests/test_cockpit_quellen.py tests/test_cockpit_pruefen.py tests/test_cockpit_seite.py tests/test_worker_tafel.py -n auto --durations=10` → **391 passed, 2 skipped in 28,52 s**, echte Glance-/Edge-Läufe; Skips sind unveränderte opt-in Zusatz-Belegerzeugungen. Neue Mutationsfälle beweisen Fehlererkennung für zusätzliche/verschobene/fehlende Routinen-Meldungen sowie falsches CI-Ergebnis/Zeit/URL/jüngsten Lauf. Zusätzliche Tests: genau ein 5xx-Retry, kein alter Browserwert, Einzel-Metadaten, `--nur`-CLI und vollständige Historie. Vorlauf Prüfer allein **25 passed in 27,14 s**; ein vorgeschalteter PowerShell-Parserfehler startete keine Tests und wurde korrigiert. Pyflakes über beide Cockpit-Skripte, Prüfer, vier Cockpit-Testdateien und Worker-Test: **stdout/stderr leer, Exit 0**. Anti-Pflaster-Suche und abschließende Prüfungen unten; `git diff --check` sauber. Schreibweg `apply_patch` + `validate_code_write`, AST gültig, 0 Null-Bytes.

Keine neue Plan-Abweichung; die bereits offen ausgewiesene technische §3-Abweichung (Abhängigkeitsreihenfolge/Hüllenübergabe) bleibt unverändert. Keine offenen E15-Prüfpunkte. **Bereit für Auditor: ja**; Audit und Hans' visuelle Z1-Abnahme werden nicht als erledigt behauptet, E16/E17 nicht ausgeführt. Glance-Probe per gehaltenem Prozess beendet (`infrastruktur/glance-ende.json`); Browser im `finally` geschlossen, nichts dauerhaft gestartet. Kein Push/Landen, keine Zugangsdaten oder Schlüssel-Dateien, keine Windows-Aufgabe. Modelle je Rolle: Bau `openai/gpt-6.1-sol`; Kontra/Treue/Plan-Gegencheck laut geprüftem Brief (hier nicht neu ausgeführt), Audit ausstehend. Kontext: nicht messbar, `kontext_fuellstand.py` meldet „kein Harness erkannt“ (Exit 2), keine Schätzung.

Endkontrolle nach reinem Test-Kommentar-/Katalog-Nachzug: nochmals **391 passed, 2 skipped in 22,61 s**, Pyflakes unverändert leer/Exit 0, `git diff --check` sauber. Anti-Pflaster-Grep in `tools/cockpit/*.py`: keine Treffer für `except Exception`, `except BaseException`, nacktes `except`, `except …: pass`, `or 0` oder `.get(…, 0)`. Port 8081 hat nach dem Lauf keinen Listener. Letzte Code-Validierung wörtlich: `{'ok': True, 'null_bytes': 0, 'ast_parse': True, 'size': 53573, 'path': 'tools\\cockpit\\pruefen_e15.py', 'error': None}` und `{'ok': True, 'null_bytes': 0, 'ast_parse': True, 'size': 15973, 'path': 'tests\\test_cockpit_pruefen.py', 'error': None}`. Runtime-Belege sind git-ignoriert und bleiben vor Ort erhalten; versioniert werden ausschließlich Prüfer, dessen Tests und dieser Katalog.

### Cockpit W3 E15 — Audit-Nachbesserung Ausfall-Isolation und Prüfer (#2818)

2026-11-29, `notwendigkeit: muss`. Betroffene Stellen und Abhängigkeiten: `cockpit_erzeuger.sammeln` → abgeschlossene Hülle `wiedervorlagen.json` → `cockpit_quellen.vergessen`/CLI → nullable Feld `faellige_wiedervorlagen` samt `hinweise` → unveränderte Glance-Vorlage. Konsumenten des geänderten Sammlers: dessen CLI sowie Cockpit-Quell-/Sammler-Tests und E15-Prüfer. Prüfer-Konsumenten: E15-CLI und `test_cockpit_pruefen.py`. Tests und dieser Katalog sind Nachweise. `worker_tafel.lage()`/Textausgabe und #1846, `halte_tafel.py`, `wartet_liste.py`, `park_wiedervorlage.py`, Seiten-Assets/Vorlagen, Prometheus-Vertrag, Regeln, Wellen-Papier, Aufgabenplanung und Hauptordner: Änderungsbedarf **leer**. CWD durch `git rev-parse --show-toplevel` bestätigt: `G:/00_AI_Projekte/01_Bau_System/Bau_System.worktrees/2818`.

Wurzel-Fix V2/V3: eine Wiedervorlagen-Abfrage innerhalb eines anderen 120-s-Quellprozesses kann nicht vor dessen früher gestarteter Außengrenze auslaufen. Der Sammler reiht deshalb Wiedervorlagen zuerst ein und startet Vergessen nach deren abgeschlossener Hülle; er übergibt sie ausdrücklich per `--wiedervorlagen-datei`. Auch eine Einzelauswahl `vergessen` sammelt die Abhängigkeit mit. Kein Pool-Slot wartet auf die Abhängigkeit; unverändert höchstens vier Prozesse und vier V2-Wellen für 13 Quellen. Fehlerhafte Wiedervorlagen ergeben nur den ausdrücklich nullable Einzelwert und den Hinweis „Quelle Wiedervorlagen ausgefallen“; deren letzte gute Zahl wird nicht als aktuelle Zahl in Vergessen ausgegeben. Direkter Quell-CLI-Aufruf ohne übergebene Hülle bleibt die unmittelbare lesende Abfrage. Keine neue Zeitgrenze/kein Retry/kein erfundener Wert. **Technische Abweichung zu §3 „ruft je Quelle … als eigenen Prozess“:** weiter ein Prozess je Quelle, aber eine explizite Reihenfolge/Datenübergabe statt doppelter Park-Abfrage. §4-Schema und Ausfallvertrag bleiben unverändert; das Plan-Papier wurde nicht geöffnet/geändert.

Prüfer-Wurzelfixes: V13 wiederholt nur unentschiedene Prüfungen, ein stabiles `verfehlt` bleibt stehen. P-Test vergleicht alle Felder/Zeilen der Quarantäne-Detailfenster statt bloßer Pfad-Teilstrings. P-Treue zählt nur tatsächlich gerenderte Teile/deren Bereiche und verwirft `data-fehlt`-Platzhalter und doppelte Kennungen. P-Reload beobachtet Hauptframe-Navigationsanforderungen, nicht nur die unmittelbar nach Esc noch alte Dokument-Uhr: c2 darf vor dem V5-Termin keine Navigation anfordern; c1 muss nach Schließen und vor dem nächsten periodischen Termin anfordern. Das Eintreten im DOM hat separat volle 2×V5 nach dem Schließen (Messfenster bis 330+600 s); 5 s bleibt ausschließlich BAUCH-Soll. Regressionen verwerfen „immer“/„nie neu laden“ und lassen ein korrekt angefordertes, erst 599 s nach Schließen eintretendes DOM zu. P-145 nennt zusätzlich die Zeit bis zum dynamischen DOM; `loadEventEnd` misst nur das Skelett. Ergebnisse enthalten SHA256 der drei ausführenden Code-Dateien. Playwright-API-Beleg: Context7 `/microsoft/playwright-python`, `Request.is_navigation_request`, `Request.frame`, Ereignis-/Sync-API, Abruf 2026-11-29.

Messstand **nicht als Gesamtabnahme lesen**: `_runtime/w3/belege/e15/ausfall-nachpruefung/P-Ausfall/ergebnis.json` besteht mit **f1–f8**. f7 simuliert Park-Exit, f8 einen echten Hänger bis V2 (120,313 s, kein sofort geworfener Test-Timeout). Jeweils genau die drei Wiedervorlagen-Kacheln rot, **0** andere verfärbt, Vergessen `ok`, alle unabhängigen Werte unverändert und abhängiger Wert `null` mit DOM-Hinweis. Im längeren Nachlauf `archiv/20261129-115636` bestanden die anderen elf E15-Prüfungen einschließlich neuer Reload-/Treue-/Quarantäne-Auswertung; nur f7/f8 verfehlten damals wegen fehlendem UTF-8 im Probehilfe-Prozess. Dieser Prüfprogrammfehler wurde behoben und f1–f8 erneut real gemessen. Vorherige f7-Historie bleibt ausdrücklich erhalten: `wiedervorlagen-fix` verfehlt (verdeckter DOM-Hinweis mit innerText gelesen), Nachläufe 2/3 bestanden.

Weitere Fehlläufe sind **nicht überschrieben/verschwiegen**: `archiv/20261129-113934` hatte GitHub-HTTP-504 bei Tickets und keine Fenster-Messung; `archiv/20261129-115947` hatte eine fehlerhafte gh-JSON-Antwort bei Wartenden; der letzte Hauptlauf (`ergebnis.json`/`bericht.md`) hat eine ausgefallene Halte-Quelle, P-Z2 verfehlt und nachfolgende Prüfungen nicht auswertbar. Seine Gesamtwertung bleibt **nicht komplett**. Kein weiterer Hauptlauf nach wiederholtem externem Quellfehler; Router muss eine neue vollständige Messung bei verfügbaren Quellen entscheiden. Akten nur über `befunde.py add-ausfall`: `t2818_20261129T110823Z_f9fcc8`, `t2818_20261129T110824Z_f4dc3c`, `t2818_20261129T110824Z_fbb778`, `t2818_20261129T110824Z_cd4c94` unter `docs/befunde/ausfaelle/` (Pflicht-Nachweis außerhalb der Produktdateien).

Lokale Verifikation: Python 3.12.10 / pytest 9.1.1, zwölf xdist-Worker, **378 passed, 2 skipped in 23.13 s** (alle vier Cockpit-Testdateien und `test_worker_tafel.py`, echte Glance-/Edge-Seitentests). Skips betreffen nur die zwei opt-in Zusatz-Beleg-/Abgleich-Erzeugungen ohne zusätzlich gesetzten Belegort. Vorlauf: 376 bestanden/2 fehlgeschlagen/2 übersprungen; Ursache der zwei neuen Prozess-Regressionen war ebenfalls fehlendes explizites UTF-8 im `python -c`-Test-Wrapper, nicht V2. Wrapper korrigiert; vollständiger Nachlauf oben grün. Ein Shell-Syntaxfehler startete vorher gar keine Tests und wurde korrigiert. Pyflakes über beide Cockpit-Skripte, E15-Prüfer, alle vier Cockpit-Testdateien und Worker-Test: stdout/stderr **leer, Exit 0**. Runtime-Smoke über echte Sammler-/Quellprozesse, Port 8081 und Edge; f8 beendet die gehaltene hängende Prozessgruppe. Breites except/pass und stille numerische Defaults im Änderungsdiff: **0**; bestehendes `warnings`-Default ist optionales Fremd-API-Feld, vorhandener breiter Graph-Status-Fehlerpfad unverändert. Alle eigenen Glance-/Browser-Prozesse beendet; keine Windows-Aufgaben, kein Push/Landen. **Bereit für Auditor: ja (Code-Nachbesserung); E15-Gesamtabnahme: nein.**

Endnachlauf nach Präzisierung der c1-Frist auf das **tatsächliche** Schließen (statt nominell 330 s): erneut vollständige Tests **378 passed, 2 skipped in 21.75 s**, Pyflakes leer/Exit 0. Die realen vorigen Messungen werden dadurch nicht als neuer Hauptlauf ausgegeben; SHA256 im jeweiligen Ergebnis kennzeichnet dessen exakten Code-Stand. Runtime-Belege sind lokale, git-ignorierte Messdateien, nicht Teil des Commits; ihre Fundorte und alle Fehlläufe stehen hier und im lokalen `bericht.md`.

### Cockpit W3 — Audit-Nachbesserung Zähleinheit und fehlende Texte (#2818)

2026-11-29, `notwendigkeit: muss`, Abhängigkeiten vor Änderung: `scripts/cockpit_quellen.py` (Wiedervorlagen aus dem unveränderten `park_wiedervorlage.py --json --alle`) → unverändertes Sammler-Schema → `tools/cockpit/glance.yml` → beide Seiten; `tests/test_cockpit_quellen.py` und `tests/test_cockpit_seite.py` prüfen Quellzählung und echte Darstellung. Dieser Katalog und der neu erzeugte Teile-Abgleich sind Nachweise. Änderungen an Sammler/Schema, JS/CSS, E4/`worker_tafel.lage()` samt Aufrufern/Textausgabe, Bestandsskripten, Regeln, Plan, Aufgaben und Hauptordner: **leer**.

Wurzel-Fix: Park-Anzahl und Befund-Anzahl sind verschiedene Einheiten. „Sonstige“ zählt ausschließlich die übrigen Befund-Arten aus `nach_art`, nicht Parks minus überlappende Befunde. Beide Gesamtzahlen werden getrennt beschriftet; keine neue Schema-Erweiterung. Ein fehlender Auslöser aus dem Fremdskript wird als ausdrücklicher Text „Quelle fehlt: Auslöser“ im bestehenden String-Feld sichtbar, nicht als Ersatz-Auslöser; das §4-Schema bleibt erhalten. `gl_aus` bekommt den verlangten Hinweis zur fehlenden zentralen Lauf-Liste und zu „ohne Ende“. Null-Werte in Routinen-Meldungen und Detailfenstern werden als Quellenlücke ausgegeben, echte Exit-0-Werte bleiben 0. Keine neue Pipeline-Grenze; V7/V8/V9 und alle Takte unverändert.

Verifikation: `python -m pytest tests/test_cockpit_quellen.py tests/test_cockpit_erzeuger.py tests/test_cockpit_seite.py tests/test_worker_tafel.py --durations=10` → **357 bestanden in 97,51 s**, keine Skips, mit echtem Glance v0.8.8 und Edge headless; zusätzliche Browser-Nachprobe auf **8081**, zwei Screenshots unter `_runtime/w3/belege/`. Neu erzeugter Abgleich: 55 Ja-Zeilen, 0 Nein-Zeilen. Sechs neue Fälle: fehlender Auslöser über echten Fremdskript-Parser, drei Park-/Befund-Konstellationen einschließlich Überlappung und Parks ohne Befund, Routine nie gelaufen sowie echter Exit 0. Der erste Gesamtlauf ergab 356 bestanden/1 fehlgeschlagen: identische Summen waren noch im Widget-Cache, während die Tabelle alt war; die Probe wartet jetzt zusätzlich auf den konkreten Tabelleninhalt (V8), nicht auf eine feste Zeit. Danach obiger vollständiger grüner Lauf. Ein vorgeschalteter Shell-Aufruf hatte einen PowerShell-Syntaxfehler und startete keine Tests; korrigiert. Pyflakes: keine Ausgabe, Exit 0 (beide Cockpit-Skripte und alle vier Testdateien); `git diff --check` sauber; Anti-Pflaster-/Z5-Suche ohne Treffer für Schluckmuster, stille numerische Defaults oder Browser-Schreib-/Netzaufrufe. Post-Write-Prüfung aller geänderten Textdateien: ok, 0 Null-Bytes, Python-AST gültig.

Echte lesende Wiedervorlagen-Nachprobe: Schema gültig, 248 Parks / 248 Befunde / 15 fällig / 192 Messweg fehlt / 41 sonstige Befunde. Die zufällig gleichen Gesamtzahlen sind kein Beweis für gleiche Einheiten; die Attrappen trennen sie ausdrücklich. Keine neue Schema-Abweichung, keine neue Grenze, keine Zugangsdaten, keine Aufgaben, kein Push/Landen. Probe-Prozesse per `finally` beendet. API-Beleg: Context7 `/glanceapp/glance` v0.8.8, `docs/custom-api.md` (String/Int/Array), Abruf 2026-11-29. E15–E17-Gesamtabnahme und P-Bindung nicht erneut behauptet. Bereit für Auditor: **ja**.

### Cockpit W3 E1/E10–E14 — aktueller Nachlauf nach vollständigem Teile-Abgleich (#2818)

2026-11-29, `notwendigkeit: muss`. Der erweiterte Bauauftrag erlaubt jetzt ausdrücklich additive Quellenfelder. Abhängigkeiten: `cockpit_quellen.py` → `cockpit_erzeuger.SCHEMATA` → `tools/cockpit/glance.yml` (beide Seiten), `assets/cockpit.js` (eigene Ansicht), `.css` (lesbare Listen), die drei Cockpit-Testdateien und dieser Nachweis. `worker_tafel.py`/`lage()` samt Aufrufern und Textausgabe, `test_worker_tafel.py`, Halte-/Wartet-/Wiedervorlagen-Bestandsskripte, Regeln, Plan-Papier, Aufgabenplanung und Hauptordner: Änderungsbedarf **leer**. E4 wird nicht erneut gebaut. Wurzel-Fix: vorhandene Quellzeilen vollständig auswerten und fehlende Entwurf-Größen an der lesenden Quelle ergänzen; keine Ersatzwerte und keine aus dem Browser nachgeladenen Daten.

Additiv zum §4-Schema: `wiedervorlagen.parks_nach_quelle`, `quellen_gelesen`, `nach_art` und je Eintrag `datei`/`zeile` (GitHub hat keine Dateizeile, daher nullable); `system.cpu_ohne_zuordnung_prozent`, `zeit_ueber_90_7t_prozent`, `freier_ram_gb`, `wartende_starts`, `prometheus_serien`, `laufwerke[]`, `prometheus_jobs[]` mit tatsächlichem Scrape-Intervall und -Dauer; `vergessen.ideen[]` mit Nummer/Titel/Angelegt/Alter/Link und `aelteste_idee_tage`; `hooks_skripte.python_dateien`, `hook_dateien`, `eintraege_gesamt`. Skriptliste enthält zusätzlich dokumentierte Namen außerhalb der Python-Dateiliste; `skripte_gesamt` bleibt die Zahl der gelieferten Skriptzeilen. Keine bestehenden Felder entfernt/umbenannt. Die Health-Info enthält jetzt auch den tatsächlich gelesenen Antworttext. API-Belege: Context7 `/glanceapp/glance` v0.8.8, `docs/custom-api.md` (Template-Auswertung); `/websites/prometheus_io`, HTTP-API `/api/v1/targets?state=active` (Job, Health, Intervall, Scrape-Dauer), Abruf 2026-11-29. V2/V5/V6/V7/V8/V9/V11/V15/V17/V19/V20 unverändert, keine neue Pipeline-Grenze.

Darstellung: Altersverteilungen, älteste Tickets/Protokolle, Marken-/Gruppensummen, Wiedervorlagen-Arten und Herkunft, vollständige Routinen-Falltexte samt `seit`, Programm-Gesamtzahl, System-/Skript-/Ideen-Größen. Lange Listen belegen eine ganze Faktenzeile, damit Falltexte nicht in schmale Zahlenspalten gedrängt werden. Bereichszustand liegt nur im eigenen Browser unter `ks_w3_bereiche_v1`; `#gN` öffnet den Bereich beim Laden und bei Ankerwechsel. Quellenlücken bleiben sichtbar: Test-Quittungen haben kein verlässliches Test-Merkmal; für „geschlossen seit Stichtag“ legt das bindende Schema keinen aktuellen Stichtag fest (2026-11-17 ist der historische Entwurf); Ideen-Sichtung hat kein belegtes strukturiertes Feld. Kein stilles Übernehmen historischer Annahmen. Vorhandene Fälligkeits-/Meldungszeilen der Routinen werden vollständig angezeigt, ohne offenen Fälligkeitseintrag ausdrücklich ein Quellenhinweis.

Verifikation: **351 Tests bestanden in 115,44 s**, alle drei Cockpit-Testdateien und unverändert `tests/test_worker_tafel.py`, `--durations=10`, echte Glance-/Edge-Läufe, keine Skips. Dazu **191 bestanden in 16,78 s mit `-n auto`** (Quellen/Sammler/Worker). 55 zusätzliche echte Render-Feldfälle und drei unabhängige Altersauswertungen prüfen auch konkrete Verteilungen, unbekanntes Alter, Links, Maxima und Markensummen. Edge headless auf **8081** prüft zusätzlich gespeicherte Bereiche nach Auto-Erneuern sowie `#g8` beim Laden und `#g3` beim Ankerwechsel; Screenshots und neu erzeugter Abgleich unter `_runtime/w3/belege/`. Der Abgleich bewahrt die alte Soll-Spalte, prüft den aktuellen Renderer und hat **0 Nein-Zeilen**; „ja“ schließt den ausdrücklich verlangten Quellenlücken-Hinweis ein. Beleg-Erzeugung opt-in mit `KS_COCKPIT_BELEGE` im eigenen Wegwerf-Belegort. Pyflakes über beide Skripte und alle vier Testdateien: keine Ausgabe, Exit 0; `git diff --check` ohne Befund. Z5-Tests grün, keine Browser-Netz-/System-Schreibwege; kein neuer Fallback. Echte nur lesende Nachprobe der erweiterten Quellen `wiedervorlagen`, `system`, `vergessen`, `hooks_skripte`: jeweils Schema gültig. Alle Probe-Prozesse durch `finally` beendet; keine Aufgaben, kein Push/Landen. E15–E17-Gesamtabnahme, P-Bindung und Folge-Audit werden nicht als erneut bestanden behauptet. Bereit für Auditor: **ja**.

Die folgenden Nachläufe dokumentieren frühere Teilstände, nicht die aktuelle Dateifreigabe oder das aktuelle Ergebnis.

### Cockpit-Seite W3 E1/E10–E14 — Betroffene Stellen vor Bau (#2818)

Audit-Runde 2, Abhängigkeiten vor Änderung (`notwendigkeit: muss`): `tools/cockpit/glance.yml` → beide Glance-Seiten, `assets/cockpit.js` → Uhr/Listenalter, `tests/test_cockpit_seite.py` → Feldverträge und echte Glance-/Edge-Proben; dieser Katalog und `docs/belege/cockpit_w3/teile_abgleich.md` → Nachweis. Vorhandene Quellenfelder `system.zeit_ueber_90_24h_prozent`, `tests_quarantaene.liste_geaendert` und `hooks_skripte.skripte_gesamt` werden in der Darstellung verwendet, nicht neu erhoben. Dienst-Grep: ausschließlich `sy_dienste` (`daten.dienste[].lage`) und `le_dienste` (`daten.ziele[].oben`); Dienst-Ausfallfarbe sowie ALL-Wartebedingung sind im Ausgangsstand schon gebaut. E4/`worker_tafel.lage()` samt Aufrufern, Leser, Sammler, CSS, Bestandsskripte, Regeln, Plan-Papier, Aufgaben und Hauptordner: Änderungsbedarf im freigegebenen Dateiumfang **leer**. Der vollständige Entwurf-Abgleich trennt fehlende Darstellung von fehlenden Quelldaten: zusätzliche Erhebungen in `scripts/cockpit_quellen.py` sind durch die harte Dateifreigabe dieses Briefs nicht gedeckt und werden nicht still eingebaut. Wurzel-Fix: Messgröße in ihrer Kachel richtig zuordnen und Listenstand getrennt vom Sammler-Alter anzeigen. Keine Ersatzwerte.

Ergebnis Audit-Runde 2 (2026-11-29): **Teilstand, nicht bereit zur Gesamtabnahme.** `le_tacho` zeigt CPU und Überlast-Zeit 24 h; `te_quar` zeigt Listenstand/Listenalter getrennt vom Sammler-Alter (null ausdrücklich als fehlender Listenstand), beide Quarantäne-Zahlen und weiterhin die Details. Skriptgesamtzahl und fehlende Dienst-/CI-/Ideen-/Dashboard-Links ergänzt; Grafana-UIDs gegen `tools/monitoring/grafana/dashboards/*.json:2` geprüft. Grundstellung der Halte-Tafel wird ohne Import-Nebenwirkungen gegen die Bestandskonstanten getestet. Der Abgleich aller 55 Kennungen liegt in `docs/belege/cockpit_w3/teile_abgleich.md`: **22 abweichende Kacheln vorher, 19 nachher**, nicht der geforderte Wert 0. Darunter fehlen auch Quellfelder, deren Ergänzung `scripts/cockpit_quellen.py`/Schema beträfe und der harten Dateifreigabe widerspricht; vorhandene Daten haben zusätzlich offene Darstellungsdifferenzen. Diese Befunde bleiben offen, werden weder verworfen noch als erledigt bezeichnet.

Verifikation dieses Teilstands: `python -m pytest tests/test_cockpit_quellen.py tests/test_cockpit_erzeuger.py tests/test_cockpit_seite.py tests/test_worker_tafel.py --durations=10` → **291 bestanden in 67,31 s**, davon 100 Seiten-Tests, echte Glance-/Edge-Proben mit gesetzten `KS_COCKPIT_GLANCE_EXE` und `KS_COCKPIT_BROWSER`, **keine Skips**. 55 neue kennungsbezogene Feldverträge sichern die verfügbaren §4-Felder, behaupten aber keine Entwurf-Gleichheit für die offenen Befunde. Neue Runtime-Fälle unterscheiden CPU/Commit/Überlast mit verschiedenen Zahlen, prüfen Listenstand gesetzt/null, Listenalter auch bei offenem Fenster und die Links auf beiden Seiten. Die drei ALL-Kacheln-Quellausfallfälle **5× nacheinander grün** (8,53 / 8,45 / 10,60 / 7,15 / 7,07 s); Wert/Quelle/Konsequenz des Wartens unverändert: V8 1 s je Widget, W2-Messung, daher Pollen bis alle Kacheln denselben Stand tragen, großzügiger V2-Testdeckel 120 s. Pyflakes über beide Cockpit-Skripte und alle vier Testdateien: keine Ausgabe, Exit 0. Anti-Pflaster-/Z5-Suche in Produktdateien ohne verbotene Schreib-/Schluckmuster; kein neuer Fallback. Probeprogramme durch `finally` beendet, keine Aufgaben angelegt. Glance-Template-API gegen Context7 `/glanceapp/glance` v0.8.8 `docs/custom-api.md` abgerufen. Keine neue LAN-/Dauer-/echte Takt-Messung und kein Audit-GO behauptet.

Audit-Nachbesserung (2026-11-29, `notwendigkeit: muss`): betroffen sind `tools/cockpit/glance.yml` und `tests/test_cockpit_seite.py` sowie dieser Nachzug. Abhängigkeiten: feste Glance-v0.8.8-Konfiguration → gerendertes HTML/Glance-Themenauswahl → beide Browser-Seiten; `halte.json` darf nur die Halte-Teile speisen, `mo_kz` bleibt gemäß §5 ein quellenloser Hinweis. Wurzel-Fixes: Themenauswahl über die offizielle Option `theme.disable-picker` abschalten (Z5), keine Stichwort-Heuristik als Konto-Quelle. Die bereits gebauten Dienst-Farben (`sy_dienste`, `le_dienste`, Grep aller `lage`-/`oben`-Felder) und die ALL-Kacheln-Wartebedingung werden erneut geprüft. Randbefunde: Zahlen lesbar runden, Top-5 nur in der Darstellung gemäß Entwurf (keine Sammler-Kappe), Halte-Alter sortieren/anzeigen und vorhandene Detailfelder in Fenstern ergänzen. CSS/JS, Leser, Sammler/Port-Ersetzung, E4/`lage()` samt Aufrufern und Textausgabe, Bestandsskripte, Regeln, Plan, Aufgaben und Hauptordner: Änderungsbedarf **leer**. V8-Cache bleibt 1 s; Tests pollen zustandsabhängig bis V2 = 120 s statt fest zu schlafen. Beleg der Glance-Option: Context7 `/glanceapp/glance`, `docs/configuration.md` v0.8.8, Abruf 2026-11-29.

Verifikation dieses Nachlaufs: `python -m pytest tests/test_cockpit_quellen.py tests/test_cockpit_erzeuger.py tests/test_cockpit_seite.py tests/test_worker_tafel.py --durations=10` → **233 bestanden in 63,14 s**, einschließlich 42 Seiten-Tests mit echtem Glance v0.8.8 und Edge headless, keine Skips. Die drei Quellausfall-Fälle separat **fünfmal hintereinander**: jeweils 3 bestanden (7,35 / 8,30 / 10,36 / 7,10 / 7,09 s). Dienst-Farbe: beide per Grep gefundenen Kacheln (`sy_dienste`, `le_dienste`), je sieben Fälle auf beiden Seiten. Neue Regressionen prüfen fehlende Glance-Themenauswahl und leere Cookies im echten Browser sowie den quellenlosen Konto-Hinweis bei frischer/alter/ausgefallener Halte-Quelle. Anzeigepräzision: zwei Nachkommastellen, reine Darstellungswahl ohne Änderung gespeicherter Messwerte; Top-5 je CPU-/RAM-Liste gemäß Entwurf, keine Kappung der Quelllisten. Modelle-/Hook-Fenster enthalten bereits alle Felder ihrer §4-Zeilen; der Test belegt diese Vollständigkeit, es wird keine zusätzliche Quelle erfunden. Pyflakes über beide Cockpit-Skripte und alle vier Testdateien: keine Ausgabe, Exit 0. Z5-Tests grün; Anti-Pflaster-Suche: nur bestehende boolesche `||`-Verknüpfungen, keine stillen Ersatzwerte/neuen Fallbacks. Probe-Prozesse über Fixture-Teardown beendet; keine Aufgaben angelegt. E15–E17-Gesamtmessungen wurden nicht wiederholt.

`notwendigkeit: muss`. Neu: `tools/cockpit/glance.yml`, `tools/cockpit/assets/cockpit.js`, `cockpit.css`, `tests/test_cockpit_seite.py`. Konsumenten: Glance **v0.8.8**, Browser, `cockpit_erzeuger.vorlagen_kopieren` und die 13 Hüllen von `cockpit_quellen.py` (§4 des Briefs, einschließlich der bereits gebauten optionalen Ticket-Einschränkung und Graph-Diagnose). Sammler-Port-/Assets-Ersetzung ist bereits vorhanden; Änderungsbedarf dort zunächst **leer**. Abhängigkeiten: abgenommener Entwurf 5 a/b, W2-Vergleich, lokales Release im V9-Ausgabeort, Prometheus/Grafana/Langfuse nur über die bestehenden Quellen. Änderungen an `worker_tafel.lage()` (E4 gehört nicht zu diesem Auftrag), dessen Aufrufern/Textausgabe, Halte-/Wartet-/Wiedervorlagen-Skripten, Regeln, Settings, Aufgabenplanung, Plan-Papier und Hauptordner: **leer**. Die Seite schreibt ausschließlich ihre eigene Ansicht in Browser-localStorage; sämtliche Datenzugriffe sind GET. V5/V6/V15/V19 werden im Browser umgesetzt, V7/V8/V9 in der festen Konfiguration. Keine neue fachliche Quelle und keine erfundenen Zahlen.

Seiten: `/uebersicht` und `/mein-dashboard`, je 55 Teile; Bereiche und Baukasten werden nach Glances Inhalts-Einfügung geordnet. Programm ausschließlich im V9-Ausgabeort unter `glance/glance.exe`; Start: `glance.exe --config <Ausgabeort>/glance/glance.yml`. Browser-Tests setzen `KS_COCKPIT_GLANCE_EXE` und `KS_COCKPIT_BROWSER` ausdrücklich, verwenden eigene temporäre Daten/Profile und beenden beide Programme. Ohne diese Programme bleiben die Integrationstests als **übersprungen** sichtbar, nicht als geprüft. API-Belege: gepinnte offizielle Glance-v0.8.8-Dokumentation (`configuration.md`, `custom-api.md`, `widget-custom-api.go`), Abruf 2026-11-29; PyYAML 6.0.3 `safe_load` über Context7. Kein neues Skript und kein neuer Katalog-Blatt-Umzug in diesem Seitenbau; der historische lange E2–E9-Eintrag unten bleibt außerhalb dieses Auftrags.

Nachbesserung E1/E10–E14 (notwendigkeit: muss): betroffen sind `tools/cockpit/glance.yml` (typisierte Listen/Tabellen/Links und Auswertungen), `assets/cockpit.js`/`.css` (Kopf außerhalb der begrenzenden Widget-Hülle und Ampel-Alter), `tests/test_cockpit_seite.py` (Entwurf-Vertrag und echter Browser). Abhängigkeiten: dieselben 13 Quell-Hüllen → Glance-Vorlagen → DOM-Montage → beide Seiten/Baukasten; Titel und Typen werden gegen das unveränderte Entwurf-HTML geprüft. Sammler/Port-Ersetzung, Quell-Leser/Schema, `worker_tafel.lage()` und alle E4-Aufrufer/Textausgaben, andere Bestandsskripte, Aufgaben, Regeln, Plan und Hauptordner: Änderungsbedarf **leer**. Gruppierungen werden aus den bereits vorhandenen Zeilen berechnet, kein Schema-Zuwachs. Wurzel-Fix: strukturierte Daten an der Darstellungsschicht auswerten statt JSON-Text auszugeben; Kopf am Viewport befestigt mit gemessenem Platzhalter (Glance begrenzt auch den body), statt Sticky in einer begrenzten Hülle. Verweise auf Tickets außerhalb des offenen Ticket-Schnappschusses tragen einen sichtbaren Datenlücken-Hinweis, keinen toten Fenster-Anker; der GitHub-Link bleibt. Vollständiger Ticket-Inhalt für solche Verweise bleibt eine Quell-Lücke, keine erfundene Ersatz-Hülle und keine Erweiterung der Fensterzahl nach P-145.

Audit-Runde 1, Dienste-Farbe (`notwendigkeit: muss`): betroffen vor Änderung sind `tools/cockpit/glance.yml`, `tools/cockpit/assets/cockpit.js`, `tests/test_cockpit_seite.py` und dieser Nachzug. Abhängigkeit: §4 `leistung.ziele[].oben` → Glance-Datenattribut → zentrale Uhr-/Farbberechnung → Übersicht und geklonte Dashboard-Kacheln. Wurzel: der fachliche Dienst-Ausfall fehlt bislang in der Farbberechnung; ihn dort zusätzlich zu Quellausfall/Alter berücksichtigen, nicht Tabellen-Text parsen oder eine zweite Färbung daneben setzen. Rot hat Vorrang vor Gelb, Erholung entfernt Dienst-Rot nur bei sonst frischer/gesunder Quelle. Schema-/Leser-/Sammler-/CSS-Änderungen sowie E4-Aufrufer, Plan, Regeln, Aufgaben und Hauptordner: **leer**. Keine neue Grenze oder Ersatzwerte.

Verifikation Dienste-Farbe (2026-11-29): **217 Tests bestanden in 40,99 s**, davon 26 Seiten-Tests mit echtem Glance v0.8.8 und Edge headless; sieben neue Fälle prüfen beide Seiten und wiederholte Uhr-Takte (gemischte Ziele, alle oben, leere Liste, 35/65 min, Quellausfall). Vor Produkt-Fix reproduziert die Browser-Regression ausdrücklich `rot: false` statt `true`. Pyflakes für `test_cockpit_seite.py`: keine Ausgabe, Exit 0; Z5-/Anti-Pflaster-Suche ohne Treffer. API-Beleg: Context7 `/glanceapp/glance`, v0.8.8 `docs/custom-api.md`, `Array`/`Bool`, Abruf 2026-11-29. Keine neue Plan-Abweichung; echte 8081-Sammler-/Screenshot-Gesamtmessung und E15–E17 wurden in dieser zusätzlichen Dienste-Korrektur nicht wiederholt und sind damit kein neuer Messbeleg dieses Laufs.

## Cockpit-Übersetzer — SYS-COCKPIT-01 W15 E4/E5 (#5209)

- `python scripts/cockpit_uebersetzer.py lauf`: eigener Übersetzer-Lauf; liest die Sammler-Dateien, sendet nur neue/geänderte Einträge freigegebener Sorten über den abgeschirmten Adapter und schreibt Cache sowie `uebersetzer_<JJJJ-MM>.jsonl` atomar bzw. anhängend. Eigene wartende Sperre `uebersetzer.lock`; ein zweiter Start wartet sichtbar und liest danach den aktuellen Cache (kein zweiter Modellaufruf für bereits übersetzte Texte). Ohne neue Einträge 0 Aufrufe. `uebersetzer_technik.json` im Ausgabeort speichert atomar `serie` und `pause`: unmittelbar vor dem ersten Adapter-Aufruf wird `serie` um 1 erhöht und die passende Pause von 1, 2, 4, 8, danach jeweils 16 Läufen vorgemerkt (bis zu 4 Stunden bei 15 Minuten, ⚠ BAUCH). Scheitert diese Speicherung, gibt es keinen Versand; Abbruch, Neustart und spätere Schreibfehler hinterlassen den vorgemerkten Zustand. Ruhende Läufe senden nichts, zählen die Technikpause herunter und protokollieren einen Hinweis. Sie speichern auch den Verwerfungs-Speicher (heruntergezählte Eintrags-Pausen und neue Riegel-Ausschlüsse): neuer Riegel-Fund Exit 1, bekannte Ausschlüsse nur Hinweis und sonst Exit 0. Ohne Versandbedarf bleiben Technikzustand und Technikpause unverändert, ohne Technikpause-Hinweis. Erst nach erfolgreichem Speichern von Cache und Verwerfungs-Speicher setzt ein Lauf mit Aufrufen ohne technischen Fehler beide Technikwerte auf 0; verworfene Einzelantworten behalten ihre eigene Pause. Unlesbarer Technikzustand stoppt vor Versand; Stichproben lesen/schreiben ihn nicht. Fehler stehen ohne Eintragstext im Laufprotokoll, Exit ungleich 0; feste Probe-Meldungen behalten ihre Verneinung. `--stichprobe <sorte> --anzahl 10` ist der getrennte Belegweg, schreibt nie den Cache; echte Modellaufrufe gehören nicht zum lokalen Test. Freigegeben ist nur die Sorte `handgriff`.
- `pythonw scripts/cockpit_uebersetzer_start.py`: wartender fensterloser Start von `python.exe scripts/cockpit_uebersetzer.py lauf`, gemeinsamer Startcode `cockpit_takt_start.wartend_starten()`. Gibt den Kind-Exit-Code weiter, gibt den absolut aufgelösten Ausgabeort `KS_COCKPIT_ORDNER` ans Kind und schreibt stdout/stderr in `uebersetzer_ausgabe_<JJJJ-MM>.log` im Ausgabeort (nicht unter den ausgelieferten Assets), anhängend mit Kopf-/Endzeile. Kein Zeitlimit, keine Kappung; Öffnungs-/Startfehler bleiben laut, kein Ersatzweg. Der Skriptpfad ist relativ zur installierten Repo-Fassung, nie zum Arbeitsordner der Aufgabe. Die Vorlage `docs/worker/cockpit_uebersetzer.task.xml` bereitet die Aufgabe `KS_cockpit_uebersetzer` alle **15 Minuten** vor (Hans' Ja vom 2026-12-31, Kommentar 8257098244; ohne neue Einträge kein Modellaufruf), Rückweg: `schtasks /delete /tn KS_cockpit_uebersetzer /f`. Anlege-Schritte stehen im Kopf der Vorlage: direkt aus dem nachgezogenen Klon als `[xml]` lesen, `Command` auf den vollen `pythonw.exe`-Pfad, `UserId` auf das aktuelle Konto und `{KS_SYSTEM_ORT}` in `WorkingDirectory` auf `$env:KS_SYSTEM_ORT` setzen; fehlende Variable oder verbleibende Platzhalter in XML-Werten brechen mit `throw` ab (Kopf-Kommentar nicht durchsuchen). Mit UTF-16-Kopfzeile die `OuterXml` anmelden und danach die angemeldete Aufgabe per `Get-ScheduledTask` gegen die aufgelöste Vorlage abgleichen: alle gesetzten Felder einschließlich Beschreibung (Regel-Bedingung 2). Vor dem Anlegen muss die Aufgabe in der Routinen-Karte der Werkstatt stehen (`docs/worker/routinen_ausserhalb.json`, gelesen von `scripts/routinen_karte.py`), sonst meldet das Cockpit sie als unbekannt. `ks_ort_abgleich.py erzeugen --repo <ks-bau-Klon>` ist hier derzeit kein Anlege-Weg: im Klon fehlt `docs/worker/zeitplan.json`. Keine Aufgabe wird angelegt oder geändert; Aufruf nach Landung aus dem nachgezogenen ks-bau-Klon `ks-bau/_haupt`, nicht aus einem Ticket-Ordner.
- `cockpit_kurz.anreichern()` ergänzt im Sammler `hooks_skripte.hooks`, `tickets.zuletzt`, `wartende.eintraege` und `vergessen.ideen` um nullable `kurz_text`/`kurz_aktuell`. Die zentrale Zuordnung `cockpit_kurz.QUELLEN` gilt auch für den Übersetzer; gesperrt ergibt null, exakter Cache-Treffer true, älterer Rohtext false. Der Sammler ruft nie ein Modell; Ausfälle ohne Daten bleiben unverändert.

**Kosten vor regelmäßigem Betrieb (W15 „Kosten“, Modell `claude-sonnet-5-6` seit Hans' Entscheid vom 2026-12-24):** gemessen am 2026-12-24 mit drei Aufrufen zu je acht Handgriffen: **0,025, 0,025 und 0,037 USD je Aufruf** (`total_cost_usd` der claude-CLI, Beleg `docs/belege/cockpit_w15/kosten_sonnet.md`). Erst-Füllung der Handgriffe daraus gerechnet 0,20–0,30 USD (61 Einträge, 8 Aufrufe). Ein Lauf ohne neue Einträge kostet nichts; ein einzelner neuer Eintrag kostet fast so viel wie ein voller Stapel, weil der feste Anteil überwiegt. Zählt gegen Hans' Claude-Kontingent. Neueinträge pro Tag und echte Aufgaben-Last ungemessen. Freigegeben ist nur die Sorte `handgriff`; Aufgaben-Anlage und Praxis-Abnahme stehen aus.

## Cockpit — SYS-COCKPIT-01 W3 E2–E9 (#2818)

**Audit-Nachbesserung, Betroffene Stellen und Abhängigkeiten (vor Änderung):** `notwendigkeit: muss`. Änderungen: `scripts/cockpit_quellen.py` (Graph-Fehlergrenze, Freigabe-Matrix, Hook-Zweck, wartende Stelle), `tests/test_cockpit_quellen.py` (Regressionen), dieser Eintrag. Konsumenten: `cockpit_erzeuger.py` (Schema/Hülle), dessen Tests und spätere Glance-Vorlagen; Schema-Felder bleiben gleich. Graph liest Quittungsdateien und vorhandene Checkpoint-/Faden-Leser, Modelle lesen Tabelle A/B samt Freigabe-Spalte, Hooks lesen Datei-Köpfe; Leistung liest dieselben Prometheus-Reihen. Wurzel-Fixes: Fehler am einzelnen Graph-Datensatz begrenzen und laut ausweisen; Freigaben statt Einsatz-Empfehlungen lesen; Hook-Zweck nicht mit Wartetext verwechseln. Sammler/Merkzettel, Katalog-Blätter und `body:null` sind im Ausgangsstand bereits korrigiert und werden erneut getestet. Weitere Änderungen an `worker_tafel.py`/`lage()` (E4), fremden Skripten, Regeln, Settings, Plan-Papier und Hauptordner: **leer**. Die Testprozess-Zählung und der geprüfte E8-Reißleinen-Weg bleiben unverändert.

- `python scripts/worker_tafel.py lage --json`: dieselbe nur lesende Lage wie `lage`, mit typisiertem `handlung`, Listen und Gesamt-Ampel (Fehler/fehlendes Ergebnis rot; sonst Handlungsbedarf, Ausbleiben oder Verspätung gelb; nur laufende Routinen grün). Die Text-Ausgabe bleibt unverändert.
- E21 Routinen-Kacheln: `routinen()` liest weiterhin `worker_tafel.py lage --json` und zusätzlich `routinen_karte.py` als Kindprozess. `KS_KARTE_SKRIPT` ist die Probe-Naht (Pfad eines Ersatz-Python-Skripts, ungesetzt die echte Karte). Der Sammler reicht `KS_ORCA_BIN` (Pfad der Orca-Programmdatei) an den Karten-Prozess weiter, damit die Karte Orca auch unter dem Takt-Konto (`KS_cockpit_takt`) ohne Orca im PATH findet. **90 s** Karten-Grenze (V27, BAUCH; 120 s Quellbudget minus 30 s für Tafel/Aufbau): bei Ausfall bleiben Tafel und Ampel, die Karte zeigt nicht messbar mit Grund. `erreichbar` ist additiv dreiwertig (nur exakt boolesches `runtime.reachable` belegt wahr/falsch). `verspaetet_offen` ersetzt `verspaetet`; `offen_chats` entfällt. `nachgeholt` stammt ausschließlich aus Karten-Terminen mit Erfolg; gleiche Routine und UTC-Minute werden vor der Ampel aus `verspaetet_offen` abgezogen. `alle_routinen` zeigt Orca und Außerhalb-Karte, `nachholen_7d` zählt die vier Zustände plus die ausdrücklich ausgewiesenen nicht messbaren Termine (R8); bei gelesener Karte sind alle fünf Zählfelder einschließlich `nicht_messbar` Pflicht. Fenster **7 Tage**, Pünktlichkeit **10 min** bleiben allein in der Karte gesetzt (V29). `ro_alle` und `ro_nachholen` erhöhen die Seite auf **59 Teile**, ohne weitere Quelle oder Klick-Fenster. `lage`/`lage --kurz` bleiben Tafel-Sicht ohne Abgleich, Kopf **VERSPÄTET (NICHT BESTÄTIGT)**, keine OFFEN-Zeilen; Rest-Risiko-Fußzeile unverändert. Alt-Hülle: erster Lauf ausgefallen/ungueltig, zweiter lesbar (V31); nach Landung zweimal nur Routinen sammeln. Echte Orca-Schließung bleibt ungemessen (P-Routinen (n)), echte gh-Last ist ein Messbefund, keine Zusicherung. Prüfpunkt: `tools/cockpit/pruefen_e15.py --nur P-Routinen`.
- `python scripts/cockpit_umstellen.py [--pruefen|--zurueck]` (W14 E16): beide Cockpit-Aufgaben gesichert umstellen; Zweck, Vorprüfung, Risiken, Rückweg und Tests: [cockpit_umstellen.md](scripts/cockpit_umstellen.md).
- `python scripts/cockpit_quellen.py <quelle>`: nur lesende JSON-Quellen `wartende`, `halte`, `tafel`, `wiedervorlagen`, `routinen`, `tests_quarantaene`, `tests_ci`; W9-A: `tafel` liest ausschließlich `halte_tafel.py zeigen <TAFEL_TICKET>` (Ticket-Nummer per AST aus dem Bestand), sieben Stellungen mit Herkunft und feste Halte. Nicht lesbare Tafel **oder** nicht lesbares Ticket liefern einen lauten Fehler, nie Ersatz-Stellungen „alle an“. `halte` liefert weiterhin Zahlen/Zeilen samt Ticket-Zustand (unbekannt = `null`), Kurzliste höchstens fünf offene/unbekannte Zeilen und getrennte Zahlen geschlossener Tickets. `handgriffe` ist ein Lese-Alias von `halte`, keine zusätzliche Datei/Quelle im Index. Wartenden-Alter ist eine **Näherung** seit letzter Ticket-Änderung. `test --fall gut|muell|haengt|fehlt` liefert lokale Attrappen ohne Netz. Lesefehler bleiben laut; fehlerhafte Daten liefern absichtlich kein gültiges Quell-Schema.
- `system` enthält vor den Health-Zeilen die Zeile „Mini-Job“ (RV-6-W3 E1): eine Prometheus-Rohreihen-Abfrage `windows_mini_process_start_time_seconds_timestamp{job="windows_mini",process=~"Runner\\.(Worker|Listener)"}`; `Runner.Worker` älter als **100 min** (`MINI_JOB_VERDACHT_S`, Plan-Schwelle aus 90-min-Zeitgrenze plus Nachlauf, Abstand ⚠ BAUCH) meldet `unten` als Verdacht (kein Beweis), sonst `unbekannt` bei fehlender Reihe, 0 Listenern oder unvollständiger/zu großer Liste und `oben` nur bei genau der erwarteten Listener-Zahl aus `runner_test` + `runner_vortest` + `runner_gate` + `runner_org` des Eintrags `hans-mini` in `config/rechner.json`.
- `python scripts/cockpit_erzeuger.py [quellen ...] [--ausloeser takt|hand] [--tafel]`: W9-A: der eigene Einstieg `--tafel` schreibt ausschließlich `assets/daten/tafel.json` atomar sowie eine Zeile in `tafel_laeufe_<JJJJ-MM>.jsonl`, unter eigener Sperre `tafel.lock`; keine Vorlagen, kein `index.json` und kein Gesamtprotokoll. Quelle `tafel` steht nicht in `QUELLEN` und darf nicht im Gesamtlauf mitlaufen (nur ein Schreiber). Zeitgrenze **20 s**, Quelle: W9-A Runde 7 (zwei gh-Lesungen à 8 s plus 4 s Start, ⚠ BAUCH); jeder Fehler ersetzt alte Stellungen durch `zustand: ausgefallen`, bei Zeitüberschreitung `fehler.art: zeitgrenze`, Text „Zeitgrenze 20 s“. Ohne `--tafel`: Sammler mit eigenem Prozess je Quelle (V2: 120 s), höchstens vier gleichzeitig (V3), Schema-Prüfung, atomaren Hüllen unter `assets/daten/` und Laufende in `index.json`. Bei Quellausfall bleibt die letzte gute Zahl samt Erzeugungszeit stehen; ohne guten Lauf beide `null`. Kopiert `tools/cockpit/assets/` und `glance.yml` (Voraussetzung aus den anderen Etappen), ersetzt `@@PORT@@`/`@@ASSETS@@` sowie `@@JS_V@@`/`@@CSS_V@@` (je 12 Hex SHA-256 der kopierten Bytes von `cockpit.js`/`cockpit.css`, als `?v=` an die Asset-Adresse gehängt, damit der Browser eine neue Fassung sofort holt; die CSS-Datei wird per `<link>` in `document.head` geladen, nicht über `theme.custom-css-file`). Ausgabeort nach V9: `KS_COCKPIT_ORDNER`, sonst `ablage_zustand.ordner()/cockpit`; Port `KS_COCKPIT_PORT`, sonst 8080 (V7/V9). Proben ändern **nicht** `KS_ABLAGE_ORDNER`. Keine Installation, Windows-Aufgaben oder GitHub-Schreibaufrufe; Rücknahme durch Nicht-Aufrufen, keine automatische Löschung vorhandener Daten. E16/V23–V26: je Lauf eine angehängte Zeile in `laeufe_<JJJJ-MM>.jsonl` im Ausgabeort (Monat des lokalen Starts), mit Start, Ende, Dauer, Auslöser und Quellzuständen. Nur exakt `--ausloeser takt` ergibt `takt`, sonst einschließlich unbekanntem Wert `hand`. Exklusive Sperre `laeufe.lock`, Warten ohne Abbruch mit stderr-Lebenszeichen; nie Kürzung, Überschreiben oder Löschen alter Monate. Protokoll-Schreibfehler brechen den Lauf nicht ab: stderr und `index.json.hinweise` nennen den Fehler (sonst `[]`).
- `pythonw scripts/cockpit_takt_start.py [--tafel]`: W9-A: `--tafel` reicht den gleichnamigen Schalter an den Erzeuger weiter; vorbereiteter Befehl für eine **eigene, von Hans/Router nach Landung einzurichtende Aufgabe jede 1 Minute** (Plan W9-A W1). Die bestehende 15-Minuten-Aufgabe bleibt unverändert. Tafel-Starterausgabe steht separat in `tafel_takt_ausgabe_<JJJJ-MM>.log`, anhängend. Kein Anlegen/Ändern einer Aufgabe durch das Skript. Ohne `--tafel`: E16/V22/V25-Starter für die von Hans anzulegende Aufgabe `KS_cockpit_takt`; startet ausschließlich den Sammler als `python.exe` mit `--ausloeser takt` (beim Tafel-Teillauf zusätzlich `--tafel`), wartet auf ihn und gibt seinen Exit-Code weiter. stdout und stderr des Sammlers landen in der Monatsdatei `takt_ausgabe_<JJJJ-MM>.log` im Ausgabeort (Wurzel neben `laeufe_<JJJJ-MM>.jsonl`, anhängend, je Lauf Start- und Endzeile mit Exit-Code, nie gekappt; unter `pythonw.exe` gibt es keine Konsole); der Starter gibt dem Sammler den einmal absolut aufgelösten Ausgabeort als `KS_COCKPIT_ORDNER` mit; lässt sie sich nicht öffnen, endet der Starter mit Fehler. Fensterschutz über `start_hilfe.verborgen_kwargs()`, kein `cmd /c`, WMI-Start oder Graph-Import. Der Sammlerpfad wird relativ zur Starterdatei im jeweiligen Repository aufgelöst; die echte Aufgabe muss nach der Landung die Hauptordner-Fassung rufen, nie den Wegwerf-Ticketordner. Kein Ziel- oder Produktionsschalter, keine Aufgaben-Anlage; Rücknahme durch Nicht-Aufrufen.

**W9-A / Ticket #4052, Audit-Nachzug Runde 3 (2026-12-12):** `ausfall_halte()` prüft den neuen `.nolese`-Kasten „Zum Abhaken nicht lesbar“ und das Fehlen alter halte-Zähler/Zeilen; unabhängige Tafel-Stellungen und deren Stand bleiben sichtbar. Die E15-Probe startet den Gesamt- und den getrennten `--tafel`-Lauf je einmal. Z2/Top-5 und vollständige Detail-Prüfung kennen beide Quellen und prüfen die sieben Schalter ohne Kappung sowie alle Detail-Zeilen samt Befehlstext. Ein Rest von null rendert keinen „weitere 0“-Link. Betroffen: Prüfer, Glance-Vorlage, Prüfer-/Seiten-Tests und dieser Katalog; Änderungen an Quellen, Erzeuger, Starter, CSS, JS, Regeln, Aufgaben, Port 8080 und Hauptordner: **leer**. Bestehender Echt-Lese-Nachweis: `docs/belege/cockpit_w9/w9_a_echtlauf_4052.json`.

Verify RED vor Produktänderung: neuer echter Glance-/Edge-Test `test_tafel_halte_ausfall_e15_echter_dom` scheitert nach 124,99 s mit „V8: Halte-Ausfall nicht übernommen“; `test_tafel_weitere_nur_bei_rest` meldet 3 fehlgeschlagen (0/3/5 Zeilen), 1 bestanden (12 Zeilen). Danach alle 75 Tafel-/Entwurf-Seitentests bestanden, einschließlich Z2-Mutation eines Schalter-Namens; weitere Seiten-Teilläufe: 32 bestanden und 169 bestanden/2 bewusst ausgelassene optionale Belegerzeugungen. Jeder Seiten-Teillauf unter fünf Minuten, Glance/Edge explizit gesetzt. Quellen/Erzeuger: 433 bestanden. Prüfer: 186 bestanden/1 fehlgeschlagen; **kein vollständiges Grün behauptet**: `test_p_routinen_ersatzskripte_und_folgefenster_echter_dom` fällt bereits im unveränderten Routinen-Fall d1 aus. Einzel-Nachprobe ebenfalls rot; read-only Basisvergleich mit `HEAD`-Fassung des Prüfers (dcc96b780b, nur im Modul-Loader ausgetauscht, keine Datei geändert) zeigt denselben d1-Ausfall. Keine Zeitgrenze oder Prüfung dafür gelockert. Die rohe YAML-Vorlage ist vor Ersetzung von `@@PORT@@` kein parsebares YAML; geprüft wird wie im Sammler die ersetzte Konfiguration. Aufgaben-Takt, Live-Frische und Gesamt-E15 sind in dieser Nachbesserung nicht neu abgenommen.

- E6–E9 ergänzen `system`, `leistung`, `graph`, `tickets`, `vergessen`, `modelle`, `hooks_skripte`: damit besitzen alle 13 Index-Quellen Leser. System/Leistung lesen ausschließlich Prometheus-GET und die öffentlichen lokalen Health-Adressen (Prometheus `/-/healthy`, Grafana `/api/health`, Langfuse `/api/public/health`). `--zeit <ISO mit Zone>` bindet alle Prometheus-Abfragen an denselben Zeitpunkt; der Sammler setzt ihn gleich `erzeugt_um` (E6/V13). Leere Reihe bleibt `null`, kaputte Antwort/Ausfall ist laut. Query-Vertrag: offizieller Prometheus-API-Doku-Abruf via Context7 am 2026-11-29, `/api/v1/query?query=…&time=…`; Metriken aus den versionierten Grafana-Abfragen. Aktive Tests werden mit `count(windows_process_info{ks_rolle="tests"})` gezählt, nicht mit dem booleschen `ks:testlauf_aktiv`. `leistung.ziele` zeigt alle Jobs aus `min by (job) (up)` (ein ausgefallenes Ziel macht seinen Job unten) sowie Grafana/Langfuse per Health, keine doppelte Prometheus-Health-Zeile. Alle Last-Gruppen werden sortiert ausgegeben, ohne neue Top-N-Kappe. Health-Unterbudget: V2 / (3 Dienste + 1) = je 30 s (BAUCH, abgeleitet aus V2); alle drei blockierten Dienste brauchen höchstens 90 s, 30 s bleiben für Prometheus. So kann ein hängender Dienst als `unten` erscheinen. Tor P2 bleibt ausdrücklich eine Messlücke (`liefert: false`); persistierte Tor-Endmarken allein beweisen keine laufende Messung, ihr Vorhandensein wird im Hinweis genannt, ohne neue willkürliche Frische-Grenze.
- `graph` liest Quittungen aus allen Arbeitsordnern **und** `wurzeln.DEFAULT_MAIN_ROOT`; Prozess-Kennung einschließlich Startzeit wie `graph_starter status` (0,5 s Toleranz). Ohne sichere eigene Endmarke kein erfundenes Ende. Exit 2 zählt nur bei laufzugehörigem Checkpoint (Start ≤ Checkpoint ≤ eigene Endmarke) und offenem nächsten Knoten als `wartet_am_halt`, nicht allein wegen einer Log-Zeile. Exit 0 mit eigenem Checkpoint ohne Graph-Ende oder geordnetes Teil-Ende ist `fehler`, nicht pauschal `beendet`. Dafür laufen die bestehenden Checkpoint-/Faden-Leser auf einer SQLite-Sicherung ausschließlich im V9-Ausgabeort; die Originaldatenbank wird mit `mode=ro` geöffnet. Das vermeidet den Schreibweg des Schema-Setups in `build_graph`. Fehlender/unlesbarer Checkpoint oder Faden (einschließlich SQLite-Fehler) bleibt nur für diesen Lauf ungeprüft. Der Status gehört der jüngsten Quittung **je Ordner/Welle**; zusätzlich bleibt jeder nachweislich lebende ältere Lauf sichtbar, der Ordner steht im Text. Historische Endmarken werden nicht gegen aktuelle Checkpoints ausgewertet. `worktrees` zählt die Arbeitsordner, ohne Hauptordner. Für „gestoppt“ besitzt das feste Schema keinen eigenen Wert: ohne eigene Endmarke ausdrücklich `ohne_ende_ungeprueft`.
- `tickets`: ein Listen-Abruf (`--limit 1000`, voller Abruf ungültig, V17); V11 kürzt Text auf 1500 und drei jüngste Kommentare auf je 500 Zeichen. Ab 100 Listen-Kommentaren sequenzielle vollständige Nachlese (V20); Fehler, falsches Ticket oder kürzere Liste sind `ungueltig`. `P-Ticketlast/V20` auf stderr nennt Listen-/Ausgabegröße, Gesamtdauer und Nachlesedauer/-zahl.
  - E8-Reißleine: ab V2 (120 s) oder 5.000.000 Bytes **gekürzter JSON-Ausgabe** (5 MB, BAUCH) bleibt die Einschränkung aktiv, bis eine vollständige Messung unter beiden Grenzen liegt. Kommentare für Tickets mit `wartet-auf-hans`, `halte-offen` oder `laeuft` werden weiterhin **seriell per `gh issue view <nr> --json number,comments`** gelesen; nur andere Tickets lassen Kommentare mit Hinweis aus. Jeder aktive Einzelaufruf bekommt die verbleibende Zeit aus V2 (120 s minus bereits gemessene Dauer); keine neue Zeitgrenze und keine fragile GraphQL-Sammelsuche. Metadaten kommen aus `gh api --method GET --paginate --slurp repos/{owner}/{repo}/issues?state=open&per_page=100` (REST-Seitengröße 100, alle Seiten, PRs ausgeschlossen, V17 auf die Gesamtzahl angewendet). Quelle bleibt aktuell, fehlende Kommentare werden nicht als „keine vorhanden“ ausgegeben.
  - `tickets_messung.json` liegt nur in V9. `vollprobe_um` wird vor der Vollprobe geschrieben; die automatische nächste Vollprobe kommt frühestens nach **24 h** (E8/V2, Router-Setzung, ⚠ BAUCH; verhindert dauerhaftes Pendeln). Auch `--tickets-vollprobe` unterschreitet diesen Abstand nicht. Bei alten Timeout-Merkzetteln ohne Zeitpunkt beginnt der Abstand beim ersten Lesen. Ein Fehler im eingeschränkten Abruf wird `ausgefallen` mit letzter guter Zahl; er verschiebt den Vollproben-Termin nicht und sperrt die Erholung nicht dauerhaft. Ein erfolgreicher eingeschränkter Lauf setzt die Reißleine ausdrücklich nicht zurück.
  - Einschränkung im gespeicherten JSON: `kommentare_eingeschraenkt: true` in der **Hülle**, außerdem im eingeschränkten Datenobjekt und `kommentare_hinweis` je ausgelassenem Ticket. Der Schema-Prüfer verlangt diese Hinweise für alle ausgelassenen Kommentare, nicht für aktive Tickets mit gelesenen Kommentaren. Auch die Fehlerhülle zeigt die aktive Reißleine. Der spätere Seiten-Konsument muss den Hinweis anzeigen; Seiten-Bau ist nicht Teil dieser Nachbesserung. Ein kaputter oder unvollständiger Merkzettel (auch `{}`, falscher Typ oder kaputter Zeitpunkt) fällt ausschließlich als ungültige Ticket-Quelle aus; auch nach einem Timeout oder beim Nachlesen des vom Kindprozess geschriebenen Merkzettels bleibt der Fehler auf diese Quelle begrenzt. V2 bleibt die äußere Grenze. CLI-Beleg: Context7, `cli.github.com/manual/gh_api` (`--paginate --slurp`), `gh_issue_list` (`--limit`, `--label`) und `gh_issue_view` (`--json`), Abruf 2026-11-29; nur lesende Aufrufe, kein API-POST (Z5).
- Eine beschädigte alte Quellenhülle wird als `ungueltig` ausschließlich für diese Quelle gespeichert (ohne erfundene letzte gute Daten). Andere Quellen laufen weiter und `index.json` wird erneuert; der folgende Lauf kann die reparierte Hülle regulär lesen.
- `vergessen`: offene Fälle `vorschlaege`/`aufraeumen` aus Worker-Ablage (SQLite nur lesend), geparkte Tickets und fällige Wiedervorlagen aus ihren Fachpfaden. Offene Ideen kommen aus `gh issue list --label idee --state open --limit 1000 --json number`, dem auf #2618 ausdrücklich genannten Listenweg (Ticket nur lesend gegengeprüft am 2026-11-29); V17 bleibt laut geprüft. `alte_handgriffe` bleibt `null`: nicht fehlende Altersdaten, sondern eine noch nicht abgenommene Schwelle für „alt“ verhindert die Zählung; der Hinweis nennt diese Lücke ausdrücklich.
- `modelle`: Tabelle A/B der Modell-Referenz und `eskalation.kandidaten` im isolierten Quellprozess (Import-Hang durch V2 begrenzt). `matrix` enthält ausschließlich Modelle mit Freigabe; `rollen` sind die Komma-Tokens der Spalte `freigabe`, nicht die Einsatz-Empfehlungen. Registry-Dateicache ist währenddessen ausgeschaltet; eine mögliche Rotations-Migration läuft nur auf einer Kopie im V9-Ausgabeort, nie auf der echten Rotation. Keine Ausfall-Ersatzliste. `hooks_skripte` liest Settings, prüft referenzierte Hüllen, zählt `.sh`-Hüllen und **alle** vorhandenen `scripts/*.py` (je Name einmal). Zweck: eigener Abschnitt über Index-Überschrift und Unterüberschriften **aller** Blätter in `docs/tech/scripts/`, auch unverlinkter; jede `- **Zweck:** …`-Zeile und jeder Absatz unter `## Zweck …` gehört nur seinem Abschnitt. Auch Einträge mit `scripts/x.py` ohne `python`-Präfix zählen. Die eigene Einzel-Fundstelle im Index geht vor einer Teilfunktion im fremden Blatt (z. B. Ticket-Sitzung vor Lande-Messung), eigene Unterabschnitte vor einem gemeinsamen Gruppen-Zweck. Beiläufige Dateinamen erhalten nie den Zweck des fremden Blatts. Hooks lesen Kopf-Docstring/Kopf-Kommentare der referenzierten Hülle; `statusMessage` ist Wartetext und kein Zweck. Ohne Dokumentation steht genau `Zweck nicht dokumentiert`. `zweck` ist strikt `str` nach §4, kein `null`, Dateiname oder Rohbefehl als Ersatz.
- `herzschlag` (E18, Kachel `ro_herz`, 14. Quelle): nur lesend. Runner mit Label `ks-herzschlag` über `worker_runner.Leser.liste` (alle Seiten), wartende Läufe über `herzschlag._wartende_laeufe` (bei 100 gekürzt), Zustell-Protokoll `herzschlag.jsonl` mit eigener toleranter Zeilenlesung (beschädigte `
`-Zeile gezählt, Endzeile ohne `
` still, ab 120 s Alter sichtbar), Empfang über einen Aufruf `orca orchestration inbox --limit 1000 --full --json` (Zeitgrenze 8 s). `gh` und `orca` über die Nähte `KS_GH_BIN` und `KS_ORCA_BIN` von `scripts/herzschlag.py`; `scripts/herzschlag.py` und `worker_runner.py` bleiben unverändert (nur importiert). Fenster: `ZAEHL_FENSTER_S` 24 h, `FEHLER_FENSTER_S` 3 h. 15 Quellen (mit E20) = 4 V2-Wellen (V3 bleibt gültig). Prüfung: `tools/cockpit/pruefen_e15.py --nur P-Herzschlag`.
- `mutation_trend` (E20, Kachel `te_mut`, 15. Quelle): nur lesend. Jüngstes nicht abgelaufenes Artefakt `mutation-trend` über `gh api repos/{owner}/{repo}/actions/artifacts?name=mutation-trend&per_page=100` (1 Liste) und `gh run download <lauf> -n mutation-trend -D <Arbeitsordner>` (1 Abruf), je Aufruf Zeitgrenze 30 s (`MUTATION_GH_SEKUNDEN`); Programm über die Naht `KS_GH_BIN` von `scripts/herzschlag.py`. Rechnen nur über `scripts/mutation_trend.py` (`verlauf_lesen`, `_prozent`, `_delta`, `FENSTER`), das unverändert bleibt; die Zeilenauswahl je Ziel ist die eine wiederholte Stelle und per Test gegen `tabelle` abgesichert. Arbeitsordner unter `<Ausgabeort>/.cockpit_arbeit/` wird nach dem Lauf gelöscht. Ausfall (kein/abgelaufenes Artefakt, Liste unvollständig, gh-Fehler, Verlauf beschädigt) endet als Quelle ausgefallen mit Grund und letzter guter Zahl; leerer Verlauf ist kein Ausfall. Höchstens 4 `core` und 1 `graphql` je Lauf (Messung 2026-12-08). 15 Quellen = 4 V2-Wellen (V3 bleibt gültig). Prüfung: `tools/cockpit/pruefen_e15.py --nur P-Mutation`.

Dieser Eintrag steht entsprechend dem auf diese Datei begrenzten E2–E9-Auftrag hier; der übrige eingefrorene Katalog wird nicht umgebaut.

**Aktueller Audit-Nachzug, 2026-11-29:** Checkpoint-/Faden-Ausnahmen werden an der Leser-Grenze mit Fehlerklasse im Text als `ohne_ende_ungeprueft` nur dem betroffenen Lauf zugeordnet (kein Ersatz-Erfolg). Ein zuordenbarer Quittungs-Formfehler bleibt ebenfalls ungeprüft. Nicht zuordenbare kaputte/unlesbare Dateien und unlesbare Verzeichnisse bleiben laut auf stderr und im zusätzlichen Diagnosefeld `graph.nicht_lesbar`; keine erfundene Welle oder Startzeit. Andere lesbare Läufe bleiben erhalten. **Schnittstellen-Ergänzung zum wörtlichen §4:** dieses optionale Diagnosefeld muss der spätere Seiten-Konsument als unvollständige Bestandsaufnahme zeigen; die festen Schema-Felder sind unverändert. Eine völlig kaputte JSON-Datei kann keinem Lauf zugeordnet werden. Die Kommentare überholter Quittungen werden weiterhin nicht gegen heutige Checkpoints geprüft. Vollabruf-Fehler der Ticket-Quelle werden bewusst nicht als Erfolg abgefangen: Regression fährt Leser → `main` → Sammler und belegt Ausfall nur von `tickets` bei weiterlaufender anderer Quelle und erneuertem Index. Sammler-Merkzettel-Behandlung, `body:null`, unverlinkte Katalog-Blätter und Testprozess-Zählung waren bereits gebaut und bleiben durch Regressionen abgedeckt. `leistung.stelle` ist bei gemessenen null wartenden Starts `null`, nicht eine beliebige Stelle mit leerer Queue; die gemessene Altersreihe bleibt unverändert.

Verifikation: **191 Tests bestanden in 7,16 s**, Python 3.12.10 / pytest 9.1.1; alle vorhandenen Cockpit-Testdateien plus `test_worker_tafel.py`, `--durations=10`. Pyflakes für beide Skripte und `test_cockpit_quellen.py`: **keine Ausgabe, Exit 0**. Echte Lese-Messung direkt vor/nach dieser Änderung: „Zweck nicht dokumentiert“ **79 → 79** (die Katalog-Korrektur war bereits im Ausgangscommit vorhanden); `hooks_skripte` 0,022 → 0,028 s, 17 Hooks. `graph` **2,716 → 3,108 s**, 63 Arbeitsordner, 389 → 390 Quittungen (Bestandsdrift, kein kontrollierter Leistungsvergleich); nachher keine Lesediagnosen. `modelle` echt: 60 Basismodelle, 10 Freigaben, **10 Matrix-Zeilen**, Gemini 3.8 Flash ausschließlich `recon,routing` (Stand 2026-11-29; Gemini 3.8 Flash am 2026-12-04 ausgetragen, Ticket #3126). `leistung` über echten Quellenprozess und Sammler: `ok`, 0 wartende Starts, `stelle:null`, 3 Testprozesse. Proben schreiben ausschließlich in V9 (Nachprobe: eigener Ausgabeort `_runtime/cockpit_audit_followup`); kein Push, kein Landen. Registry-Hinweise bleiben sichtbar. Anti-Pflaster-Suche: kein `except Exception: pass`, kein nacktes `except: pass`; der breite Checkpoint-Guard liefert ausdrücklich Ungeprüft samt Fehlerklasse. Kein neues Zeit-/Mengenlimit. E8-Reißleinen-Laufzeit und `testlaeufe_aktiv` (0 bei erreichbarem Exporter, sonst `null`) gemäß Router-Gegenposition unverändert. Hook-Hüllen bleiben volle Befehlszeilen und Kopftexte ungekürzt: kein neuer, unbegründeter Kürzungswert. Browser-Anzeige und Folge-Audit sind nicht als bestanden behauptet. Bereit für Auditor: **ja**, mit ausdrücklich ausgewiesener Diagnosefeld-Ergänzung.

**Nachprüfung Runde 3, 2026-11-29 (historischer Befund, durch diese Nachbesserung ersetzt):** Der eingeschränkte GraphQL-Kommentar-Sammelabruf scheiterte zweimal mit HTTP 502. Dieser Pfad ist entfernt; seine behauptete automatische Erholung war falsch. Health-Unterbudget, kaputte alte Hülle und SQLite-/Exit-0-Graphprüfung waren im Ausgangsstand bereits korrigiert und sind erneut durch Regressionstests geprüft.

**Nachbesserung nach erneuter Prüfung, 2026-11-29:** 168 lokale Tests bestanden (alle Cockpit-Tests und `test_worker_tafel.py`, letzter Lauf 9,04 s); Pyflakes für beide Skripte und den geänderten Test: keine Ausgabe, Exit 0. Ein erster Testaufruf mit dem nicht vorhandenen Pfad `test_cockpit_schema.py` sammelte keine Tests; der vollständige Aufruf mit den tatsächlich vorhandenen Dateien wurde danach ausgeführt. Echte nur lesende Quellenprozesse unter `_runtime/cockpit_audit_r2` (eigener V9-Probeort, `KS_ABLAGE_ORDNER` nicht umgestellt): Vollabruf um 04:44 +01:00: 138 Tickets, 327.710 Bytes Ausgabe, 29,016 s, sieben Nachlesen mit 12,625 s. Eingeschränkt um 04:46 +01:00: 138 Tickets, 288.367 Bytes, 63,953 s, **63 aktive Tickets einzeln nachgelesen** (61,828 s), 60 davon mit Kommentaren, gültige Hülle mit Einschränkungsfeld. Beide unter V2/5 MB; der eingeschränkte Weg ist hier langsamer, aber korrekt und ohne Sammelsuche. Keine Schlussfolgerung über dauerhafte Laufzeit oder GitHub-Last aus einem Lauf. `hooks_skripte` gültig: 17 Hook-Einträge, 136 Skripte, alle Zwecke Strings, kein Hook ohne Dokumentation. Die vier CI-Skripte haben jeweils ihren eigenen Zweck, `park_wiedervorlage.py` wird aus der Unterüberschrift gefunden; `ticket_sitzung.py` aus seinem eigenen Blatt, nicht aus Lande-Messung/Code-Bild. `leistung` gültig: otelcol/prometheus/windows sowie Grafana/Langfuse oben, aktive Tests als Anzahl 1 (Regression prüft auch 3). `vergessen` gültig: neun offene Ideen aus der Marke der Sammelstelle.

**Abhängigkeiten dieser Nachbesserung:** geändert nur `scripts/cockpit_quellen.py`, `scripts/cockpit_erzeuger.py`, `tests/test_cockpit_quellen.py`, dieser Eintrag. Konsumenten: Sammler-Schemata/Hüllen, `tests/test_cockpit_erzeuger.py`, späterer Seitenbau; externe Grenzen sind `gh list/view/api GET`, Prometheus/Health, Hook-Köpfe und Skriptkatalog. `worker_tafel.py`/`lage()` und seine Textausgabe bleiben unangetastet (E4 wird nicht erneut gebaut); `test_worker_tafel.py` läuft unverändert mit. Weitere Änderungen/Regeln/Settings/Hauptordner: **leer**. Wurzel-Fixes: Kommentar-Auswahl folgt der aktiven Marke, Zweck folgt dem eigenen Dokument-Abschnitt, Zahlen folgen den tatsächlich zählenden Reihen; kein Ersatzwert verdeckt diese Fehler.

**Nachbesserung Runde 2, 2026-11-29 (ersetzt die frühere Gegenposition zur E8-Zuordnung):** Die aktuelle Router-Vorgabe verlangt beide echten Datenvergleiche **jetzt**. V13-Klammer am 2026-11-29, Sammler-Laufende `05:01:44.965655+01:00`: unabhängige `gh api -X GET search/issues -f q='repo:Hans-Henschel/kalter-stern is:issue is:open'`-Gesamtzahl A = B = Datei = **138**, unter V17 (1000). P-Nachlese: **7 von 138** Listen-Tickets mit mindestens 100 Kommentaren, #2678 (119), #2670 (100), #1358 (107), #1321 (114), #1123 (119), #903 (136), #867 (221). Für **alle sieben** sind die drei jüngsten IDs in gleicher Reihenfolge **A = B = Datei**, bereits in der ersten Klammer. Ablauf: unabhängige Quell-Aufrufe A → echter Sammler-Prozess der Ticket-Quelle → Quell-Aufrufe B → erst danach Datei lesen. Kein GitHub-Fehler, keine Wiederholung nötig. Damit sind die beiden E8-Datengegenproben nicht mehr offen; die spätere Darstellung im Browser wird hier ausdrücklich nicht als geprüft behauptet.

Rohbelege (nur im eigenen, nicht versionierten Ausgabeort): `_runtime/w3/belege/audit_nachprobe/v13_runde1/` enthält `liste_A.json`, `zahl_A.json`, `zahl_B.json`, je `ticket_<nr>_A.json`/`ticket_<nr>_B.json`, `tickets_datei.json`, `messung.json` und stderr der Einzelaufrufe. `_runtime/w3/belege/audit_nachprobe/ergebnis.json` hält Vergleiche einschließlich aller IDs und Laufzeiten; der lesende Messlauf steht in `_runtime/w3/belege/audit_nachprobe.py`. P-Ticketlast: **29,781 s**, **328.195 Bytes** gekürzte Daten-Ausgabe, 3.432.083 Bytes Listen-Antwort; sieben V20-Nachlesen mit **14,047 s** Zusatzdauer einschließlich Kommentar-Verarbeitung. Unter V2 (120 s) und E8 (5 MB); Reißleine bleibt aus. Gegenposition zum Laufzeit-Einwand bleibt gemäß Router 3b: der eingeschränkte serielle Weg ist bei vielen aktiven Tickets nicht zwingend schneller; die frühere Messung 63,953 s gegen 29,016 s bleibt ein belegter Randbefund, kein Anlass für eine Abweichung vom geprüften E8-Weg.

Weitere Wurzel-Fixes dieser Runde (`notwendigkeit: muss`, Router 3c): `leistung` unterscheidet eine leere Testprozess-Zählung bei nachweislich erreichbarem Windows-Exporter (`min(up{job="windows"}) == 1`, gleicher V13-Zeitpunkt) als **0** von fehlendem/ausgefallenem Exporter als **null**. Gezählt werden Prozesse der Rolle `tests`, nicht eine behauptete Zahl unabhängiger Test-Kommandos. Live: 0, Quelle `ok`; Ziele otelcol/prometheus/windows/Grafana/Langfuse oben. GitHub-`body: null` wird als leerer Text gelesen. Katalog-Listeneinträge mit `scripts/x.py` **ohne** `python`-Präfix liefern ihren dokumentierten Zweck. `graph` wählt die jüngste Quittung **je Arbeitsordner und Welle**, behält zusätzlich jeden nachweislich lebenden älteren Lauf sichtbar und nennt den Ordner im Text; gleichnamige Wellen in verschiedenen Ordnern verdecken einander nicht mehr. Nur die jüngste benötigt den Checkpoint-Blick; überholte Endmarken (z. B. ohne `finished_at`) werden nicht ausgewertet. Regression deckt Hauptordner + Arbeitsordner + älteren lebenden Lauf + fehlerhafte historische Endmarke ab. Echter Graph-Lauf: **3,250 s**, 63 Arbeitsordner, 344 Quittungen; der frühere 36-s-Befund ist kein kontrollierter Benchmark, die neue Laufzeit ist ein Einzelmesswert.

Verifikation dieser Runde: **175 Tests bestanden in 9,26 s** (`python -m pytest tests/test_cockpit_quellen.py tests/test_cockpit_erzeuger.py tests/test_worker_tafel.py --durations=10`, Python 3.12.10, pytest 9.1.1). `python -m pyflakes scripts/cockpit_quellen.py scripts/cockpit_erzeuger.py tests/test_cockpit_quellen.py`: **keine Ausgabe, Exit 0**. Anti-Pflaster-Suche: kein `except Exception: pass`, kein nacktes `except: pass`, keine boolesche Testzählung und keine Kommentar-Sammelsuche. Echte Quellenprozesse: `hooks_skripte` 0,172 s, `graph` 3,250 s, `system` 0,266 s, `leistung` 0,281 s, `vergessen` 3,203 s, `modelle` 5,875 s, alle Hüllen `ok` (Wanduhr einschließlich Hüllen-Schreiben; Rohdateien unter `audit_nachprobe/sammler/assets/daten/`). Registry-Hinweise einschließlich unwirksamer Familien-Freigabe bleiben auf stderr sichtbar, keine Ausfall-Ersatzliste. API-Beleg: Context7 `/websites/prometheus_io`, offizieller Instant-Query-Vertrag mit GET und `time`, Abruf 2026-11-29. Nur die zwei Leser-/Testdateien und dieser Katalogeintrag wurden weiter geändert; Sammler bereits korrekt, daher diesmal unberührt. Plan-Papier, Worker-Lage/Textausgabe, fremde Skripte, Settings und Hauptordner bleiben unverändert. Abweichungen vom geprüften Plan: keine neue; kein Abschlussurteil für die gesamte Welle. Bereit für Auditor: **ja**.

> Kanonischer Katalog der **operativen / Bau-System-Skripte** (Wartung, Integrität, Sicherheit, Git-Mechanik). Der Kern (`AGENTS.md`) führt nur einen Kurzindex und verweist hierher.
>
> **Eingefrorener Index (W2, #2304):** Dieser Katalog ist nur noch Inhaltsverzeichnis; der Text je Abschnitt steht in `docs/tech/scripts/<nr>_<skript>.md`. **Neues Skript = neue Datei in `docs/tech/scripts/`, keine Zeile hier.** Die Überschriften (auch `§1`, `§4`, `§12` aus `AGENTS.md`) bleiben unverändert.
>
> **Abgrenzung:** Die ~180 Python-Dateien im Repo-Wurzelordner (`routes_*`, `regie_*`, `pipeline_*`, Provider-Module …) sind die **App selbst** und gehören NICHT hierher → siehe Skill `ks-project-structure`.

## Chef-Lage — `scripts/chef_lage.py` *(#4085, E1–E4)*

Text: [docs/tech/scripts/11za_chef_lage.md](scripts/11za_chef_lage.md) — Chef-Lage-Werkzeug:
lesende Kandidaten, Rückstand, Meldestand und Precheck; keine Live-Umstellung (E5).

## Rechner-Soll laden und prüfen — `scripts/ks_abgleich_rechner.py` *(RV-4-W2-1, #4646)*

- **Laien-Ebene:** Zwei Listen sagen, wie jeder Rechner sein soll und wo einer mit Grund anders ist. Der Befehl liest beide und meldet jede kaputte, doppelte oder unbegründete Zeile; `pruefen` misst nichts. `abgleich` vergleicht die Listen mit dem Stand der Rechner und meldet jede Abweichung als begründet oder unbegründet.
- **Zweck:** Lader und Prüfer für `config/rechner_soll.json` und `config/rechner_abweichungen.json` (samt `feste_stellen` und Pfad-Zeilen `rechner.<name>.pfade`); `lade_soll()`, `lade_abweichungen()`, `pruefe()` liefern strukturierte Fehler (Art, Datei, Rechner, id, Text), nie einen `KeyError`; geprüft werden auch leere oder falsch typisierte `soll`-Werte, unbekannte Schicht- und Block-Namen, doppelte JSON-Schlüssel, `bis`, ein Rechner ohne Eintrag in der Abweichungs-Liste und ein relativer `klon`; die Ausgabe bleibt unter cp1252 lesbar (UTF-8, Exit 5).
- **Rollen (RV-6-W1, #4648):** `rechner.<name>.rollen` ist eine nicht leere Liste aus `server` und `worker` ohne Doppelte; Fehlformen liefern die feste Fehlerart `rollen` (Exit 5). Fehlt das Feld, gilt keine Server-Rolle. `soll_zeilen()` liefert `grund`, `verbund`, nur bei Rolle `server` zusätzlich die Schicht `server`, danach die eigenen Rechner-Blöcke; Rollen sind keine Soll-Zeilen. Die Server-Schicht ist ohne Server-Rolle optional, sonst als Objekt Pflicht (`schicht`, Exit 5); ihre Blöcke und Zeilen werden wie die anderen Schichten geprüft. `_schema` bleibt 1; keine Schicht `worker`, keine Änderung der JSON-Ausgabe, keine Einrichtung oder Abschaltung.
- **autoCompactWindow (RV-6-W2 E2, #4648):** `sammle()` liest `CLAUDE_CODE_AUTO_COMPACT_WINDOW` aus der Prozess-Umgebung (gesetzt und nicht leer) über `lese_schwelle()` (`scripts/kontext_fuellstand.py`, erst im Umgebungs-Zweig importiert); eine ungültige Form dort ist nicht messbar (nie „fehlt“). Sonst liest er den Schlüssel `autoCompactWindow` der Einstellungs-Datei unverändert als Ist (`int`, Text, `bool`), nur andere Typen sind nicht messbar (nie „fehlt“); der Vergleich urteilt nach Typ und Wert. Der `env`-Block der Datei wird nicht gelesen. Der Fern-Befehl bleibt unter der Windows-Grenze 32766 Zeichen (Test in `tests/test_ks_abgleich_rechner_fern.py`). **Codex-Fenstergröße (T6109 E9, #6109):** `einstellung:model_context_window` und `einstellung:model_auto_compact_token_limit` liest `sammle()` mit `tomllib` (BOM erlaubt) aus der System-Datei `%ProgramData%/OpenAI/Codex/config.toml`; ohne Wert dort `fehlt`. Weicht der System-Wert vom Soll ab, ist er das Ist. Stimmt er, zählen die abweichenden Werte aus den `config.toml` neben den Dateien aus `codex_dateien()`: ein einziger ist das Ist, mehrere verschiedene stehen alle darin (ein Text, als Text sortiert, mit `, ` getrennt), ein Eintrag der Abweichungs-Liste begründet dann nur genau diesen Stand. Ausgegeben werden nur Ganzzahlen und Typnamen; unlesbare oder kaputte Datei, gesperrter Orca-Ordner, Python ohne `tomllib` und leeres `ProgramData` sind nicht messbar. Grenze: Projekt-`.codex/config.toml`, Profile und `-c` werden nicht gelesen, und „gleich“ heißt gleiche Einstellung, nicht gleiches wirksames Fenster.
- **Befehle und Langfuse-Sammler (RV-6-W2 E3, #4648):** Die Art `befehl:<name>` misst mit `shutil.which` (Standardbibliothek, kein Unterprozess) `vorhanden`/`fehlt`; Grenze: es zählt der PATH des sammelnden Prozesses, eine Fassung wird nicht geprüft. Die Zeile `pfad:otelcol` (art `datei`, `soll_aus: "scripts/otel_collector.py:_exe"`) misst über `otel_collector._exe()` aus dem Klon und `os.stat`; fehlt `config/otel_collector.yaml` im Klon oder scheitert der Import, ist die Zeile nicht messbar (nie „fehlt“), und `KS_MAIN_ROOT` steht nur für den Import auf dem Klon und wird samt vorherigem Wert wiederhergestellt; Grenze: geprüft wird nur, ob das Programm da ist (über `_exe()`, also `KS_OTELCOL_EXE` vor Standardpfad), kein Dienst, keine Version, kein Lauf.
- **Python-Pakete (RV-6-W2 E4, #4648):** Die Zeile `pypaket:requirements-worker.txt` (`soll: vorhanden`) liest beim Fragen die Anforderungs-Datei `requirements-*.txt` aus dem Wurzelordner (nur `name` oder `name==version`, ganze Kommentarzeilen und Leerzeilen; falscher Dateiname, fehlende, unlesbare, leere oder fremd geformte Datei sind nicht messbar, nie „vorhanden“) und `sammle()` vergleicht je Paket `importlib.metadata.version()` mit dem Pin (kein Unterprozess); Ist ist `vorhanden` oder `fehlt: …; anders: name version` (eine unsaubere Version erscheint nicht), ein anderer Fehler als „Paket nicht gefunden“ macht nur diese Zeile mit dem Typnamen nicht messbar. Grenze: es zählt das `python` im PATH des sammelnden Prozesses; ist es nicht `sys.executable`, ist die Zeile nicht messbar, und ob sich die Pakete laden lassen oder ihre Abhängigkeiten passen, wird nicht geprüft.
- **Runner-Namen (RV-6-W2 E5, #4648):** Die Zeile `runner:namen` (`soll: vorhanden`, `schichten.verbund.zusaetze`) vergleicht die Namen aus `config/rechner.json` (`runner_test`, `runner_vortest`, `runner_gate`, `runner_org`) mit den Diensten `actions.runner.*` (Teil nach dem letzten Punkt, ohne Groß/klein) und meldet `vorhanden` oder `fehlt: <Namen sortiert>`; ein Abfragefehler ist nicht messbar (nie „fehlt“), Grenze: geprüft wird nur, ob der Dienst vorhanden ist, nicht sein Laufzustand oder eine Anmeldung an GitHub. Sind alle Namenslisten eines Rechners leer (ein fehlendes `runner_org` zählt als leer), meldet der Sammler ohne PowerShell-Aufruf `vorhanden` mit Lage gemessen; fehlt der Rechner-Eintrag, bleibt die Zeile nicht messbar.
- **Anmeldungen (RV-6-W4 E1, #4648):** `sammle()` fragt sieben Programme (`gh`, `claude`, `codex`, `opencode`, `pi`, `agy`, `tailscale`), jedes nur lesend über seinen Status-Befehl und mit den Standard-Ordnern (ohne `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `PI_CODING_AGENT_DIR`; bei `claude` auch ohne die drei Claude-Schlüssel und mit `DISABLE_AUTOUPDATER=1`, bei `gh` ohne `GH_TOKEN`, `GITHUB_TOKEN` und `GH_CONFIG_DIR`, bei `opencode` ohne `XDG_CONFIG_HOME` und `XDG_DATA_HOME`; `pi` mit `PI_OFFLINE=1` und `--no-refresh`). Grenze: `opencode auth list` kann einen fast abgelaufenen OAuth-Zugang des Anbieters `opencode` selbst erneuern und speichern (Wellen-Plan RV-6-W4, b2). Drei Zustände je Programm: `vorhanden` (Zugang liegt da, Gültigkeit nicht geprüft), `Anmeldung offen` (nur mit ausdrücklichem Abmelde-Merkmal, bei `claude` und `pi` auch bei Exit 0; kein Fehler-Exit) und nicht messbar (Programm fehlt, Antwort passt nicht oder Dienst aus, Exit 4; fehlendes Programm mit „Programm nicht gefunden“, bei `gh` mit „Programm nicht startbar“). Keine Ausgabe wird gespeichert, angezeigt oder weitergegeben. Die Text-Ausgabe sammelt offene, nicht messbare und nicht erhobene Anmeldungen einmal am Ende vor `Exit`, darüber der Satz „vorhanden = Zugang liegt da, Gültigkeit nicht geprüft“ und die feste Zeile „Nicht gemessen, von Hand prüfen: …“ (nicht in `--json`); `--json` trägt je Rechner `rollen` (Liste aus der Soll-Datei, leer wenn keine).
- **Haken (T6109, #6109):** Die Zeile `haken:codex` (`schichten.verbund.haken`, `soll: vorhanden`) prüft die System-Datei (`ort`) gegen die Liste aus `ks_gruppen()` in `scripts/codex_haken_einrichten.py`; in den Benutzer-Dateien aus `codex_dateien()` (`auch_suchen_in`) darf kein KS-Haken stehen. Ist ist `vorhanden` oder `fehlt: <Namen>` (bei fehlender Datei mit `(Datei fehlt)`) und/oder `anders: <Name> (Filter | doppelt | Zeitgrenze | Ort | Skript fehlt | Wortlaut)` und/oder `anders: unbekannter KS-Haken` (KS-Eintrag mit nicht erwartetem Namen) und/oder `anders: Haken abgeschaltet` (nur Codex: je Benutzer-Ordner wird die Tabelle `[features]` aus der `config.toml` neben der System-Datei und der neben der Benutzer-Datei gemischt, der Benutzer-Wert ersetzt denselben Schlüssel; darin gilt `hooks` vor dem alten Namen `codex_hooks`, sonst an; gemeldet wird, wenn dieser Wert `false` ist; unlesbare `config.toml` dort: nicht messbar), bei Orca-Dateien mit Gattung davor. `Ort` heißt: anderes Skript oder Ziel, oder der Eintrag steht nur in einer Benutzer-Datei; eine größere Zeitgrenze zählt nicht. Ausgegeben werden nur Haken-Namen; Lesefehler, fremde Form (auch ein `command`, das kein Text ist, oder bei Codex ein nicht zerlegbarer KS-Befehl), gesperrter Ordner und unbestimmbarer Ort (auch: der abgeleitete Hauptordner ist der Werkzeug-Klon) sind nicht messbar (nie „fehlt“). Die Art kennt auch Claude-Haken (`erwartet_aus: ".claude/settings.json:<Skript>"`, `ort` `.claude/settings.json` = Hauptordner oder `werkzeug:.claude/settings.json` = `<Fremd-Ablage>/ks-bau/_haupt`; fehlt der Eintrag in der eigenen Projekt-Datei: Datenfehler, Exit 5); dafür stehen die Zeilen `haken:claude-papier` und `haken:claude-code` (Skript `disziplin_melder.sh`) in der Soll-Datei. **Klon-Orte (E6):** `KS_FREMD_ABLAGE` gilt zuerst (`<KS_SYSTEM_ORT>/ks-bau/_haupt` dann nur zur abgeleiteten Ablage `<KS_SYSTEM_ORT>/Bau_System.fremd`); sonst gilt die Vorrang-Regel des Einrichters (`wurzeln.grundkopie_ort`): der Klon in der abgeleiteten Ablage, auch wenn beide stehen; `<KS_SYSTEM_ORT>/ks-bau/_haupt` nur, wenn allein dort ein Klon steht; der Hauptordner ebenso (`<KS_SYSTEM_ORT>/kalter-stern/_haupt` nur ohne Klon in `<KS_SYSTEM_ORT>/Bau_System`, `KS_MAIN_ROOT`/`MAIN_ROOT` gehen vor). Der gefundene Klon-Ort wird aufgelöst (Verknüpfungen), und der Sammler lädt dafür `ticket_sitzung` nicht. **Persönliche Dateien (E6):** `haken:claude-persoenlich` (`ort: claude_dateien`) prüft `~/.claude/settings.json` (Pflicht) und jede vorhandene `%APPDATA%/orca/claude-profiles/*/home/settings.json` (Liste aus `claude_haken_einrichten.py`): Ist `vorhanden` oder je Datei `<Gattung>: fehlt: …` bzw. `<Gattung>: anders: … (Wortlaut | doppelt | Ort | Filter | Zeitgrenze | Skript fehlt)`, Gattung `Claude-Benutzer` oder `Orca-Profil` (bei mehreren mit Zahl); `Ort` heißt hier: unter anderem Ereignis; unlesbar oder gesperrt: nicht messbar. `Skript fehlt` heißt: der Eintrag stimmt, aber im Werkzeug-Klon (Klon-Ort wie bei `haken:claude-code`) fehlt `scripts/hooks/disziplin_melder.sh`; ist der Ort nicht bestimmbar: nicht messbar. Als Eintrag zählt nur, was `_ist_melder()` des Claude-Einrichters als Melder erkennt; ein fremder Befehl, der den Pfad nur nennt, zählt nicht. Grenze: geprüft wird der Eintrag, nicht der Lauf. Bei Codex zählen Programm vor dem Skript, `async` und Meldungstext nicht; die Claude-Zeilen werden dagegen Zeichen für Zeichen mit dem Befehlstext der eigenen Projekt-Datei verglichen (statt `Ort`: `anders: <Name> (Wortlaut)`, auch bei nicht zerlegbarer Zeile; der Befehlstext erscheint nie). Alte Ticket-Ordner werden nicht gesehen.
- **Fern-Befehl (T6109, #6109):** Der mitgesendete Sammler-Text geht zlib-gepackt und base64-kodiert über `python -c`, damit er unter der Windows-Grenze 32766 Zeichen bleibt. Die feste Zeile „Nicht gemessen, von Hand prüfen: …“ nennt zusätzlich „Claude-Start im Unterordner: die anderen Projekt-Haken laufen dort nicht, die Regeln kommen über die persönliche Datei“.
- **Aufruf:** `python scripts/ks_abgleich_rechner.py pruefen [--soll DATEI] [--abweichungen DATEI]`
- **Exit-Codes:** 0 Daten gültig · 5 Daten ungültig (Fehlerzeilen auf der Standardausgabe) · 2 Bedienfehler (`argparse`).
- **Aufruf Abgleich:** `python scripts/ks_abgleich_rechner.py abgleich [--rechner NAME ... | --nur-ich] [--ich NAME] [--soll DATEI] [--abweichungen DATEI] [--json]` — Vorgabe alle Rechner der Soll-Datei; `--rechner` wiederholbar, nicht zusammen mit `--nur-ich`; `--ich` nennt den eigenen Rechner (sonst `COMPUTERNAME`); braucht `config/rechner.json`.
- **Exit-Codes Abgleich:** 0 gleich oder nur begründet · 1 unbegründete Abweichung · 2 Bedienfehler · 3 nicht erreichbar · 4 nicht messbar (auch Strg-C) · 5 Daten ungültig (nichts wird gemessen). Bei mehreren Rechnern gilt die Rangfolge 5 vor 1 vor 4 vor 3 vor 0.
- **Messweg:** eigener Rechner direkt (`winget`, `powershell`, `gh`, `claude`, `codex`, `opencode`, `pi`, `agy`, `tailscale`, `orca`, Einstellungs-Datei), jeder andere über Orca: ein Terminal am Ziel anlegen, mitgesendeten Sammler lesend ausführen, Ausgabe lesen, Terminal schließen. Keine Zeitkappe; Abbruch mit Strg-C, der unter Windows den ganzen Prozessbaum beendet (auch Enkel hinter `.cmd`-Startern).
- **Dauer und Grenze:** etwa eine Minute für drei Rechner (61 s und 51 s, [Probelauf](../belege/rechnerverbund/rv4_w2/probelauf_w2-5.md)); mit den Anmelde-Abfragen 88 s ([Lauf 2026-12-25](../belege/rechnerverbund/rv6/abfrage_s0/e2/)). Nicht zweimal zugleich gegen denselben Rechner laufen lassen: im Probelauf standen dann am hans-mini fünf `winget`-Zeilen auf „nicht messbar“ (Ursache in `winget` vermutet).
- **Risiko:** nur lesend (`pruefen` liest die beiden Dateien und für `soll_aus` `config/rechner.json`); kein Schreiben, kein Fremdprogramm, kein Netz. **Rollback:** `git revert` des Bau-Commits. **Tests:** `python -m pytest -q tests/test_ks_abgleich_rechner.py tests/test_ks_abgleich_rechner_vergleich.py tests/test_ks_abgleich_rechner_fern.py tests/test_ks_abgleich_rechner_werkstatt.py tests/test_rechner_soll_form.py`.

## Lastwächter — `scripts/lastwaechter.py` *(GL-17C, #3458)*

Text: [docs/tech/scripts/11s_lastwaechter.md](scripts/11s_lastwaechter.md) — meldet
schwere Prozesse ohne passenden Halter; kein Eingreifen. Enthält den vorbereiteten
Handgriff für `\KS_lastwaechter` (nicht installiert). GL-45 (#4951): zählt auch
Engine-Prozesse (Unity/Unreal) samt Speicher; Stelle `engine` und Import-Weg für
Fremd-Projekte siehe [11p_startkoordination.md](scripts/11p_startkoordination.md).

## Ort-Unabhängigkeit und Umzugs-Probe — sechs Skripte *(W-KSBAU-8, #3608)*

Ablauf des echten Umzugs (#3517) als Schritt-Liste: `docs/referenz/REFERENZ_Umzug_KS_SYSTEM_ORT.md`. Je Skript Zweck, Dry-run, Risiko, Rollback, Beispiel:

- `scripts/ks_aussen_bindungen.py` (Außen-Zähler, 8.1): [docs/tech/scripts/11t_ks_aussen_bindungen.md](scripts/11t_ks_aussen_bindungen.md)
- `scripts/ks_ort_git.py` (Git-Schicht, 8.2): [docs/tech/scripts/11u_ks_ort_git.md](scripts/11u_ks_ort_git.md)
- `scripts/ks_ort_abgleich.py` (Abgleich, 8.3 bis 8.7): [docs/tech/scripts/11v_ks_ort_abgleich.md](scripts/11v_ks_ort_abgleich.md)
- `scripts/ks_claude_verlauf.py` (Claude-Verlauf, 8.8): [docs/tech/scripts/11w_ks_claude_verlauf.md](scripts/11w_ks_claude_verlauf.md)
- `scripts/ks_umzugs_probe.py` (Umzugs-Probe, 8.9): [docs/tech/scripts/11x_ks_umzugs_probe.md](scripts/11x_ks_umzugs_probe.md)
- `scripts/ks_struktur_migration.py` (Ort neuer Ticket-Ordner umschalten, mit Rückweg, W-KSBAU-6 B′8.2a; `verschieben` zieht ruhende Ticket-Ordner um, B′8.2b-V; `umbenennen` bringt eine Grundkopie samt Git-Verweisen an den neuen Ort und zurück, B′8.2b): [docs/tech/scripts/11zf_ks_struktur_migration.md](scripts/11zf_ks_struktur_migration.md)

## Produkt/Papier-Sortierung — `scripts/ks_bau_sortierung.py` *(W-KSBAU-3.1, #3545)*

Text (Zweck, Aufruf, Exit-Codes, Risiko, Rückweg und Tests): [docs/tech/scripts/11y_ks_bau_sortierung.md](scripts/11y_ks_bau_sortierung.md)

## Probe-Export — `scripts/ks_bau_export.py` *(W-KSBAU-3.2, #3545)*

Text (Zweck, Aufruf, Exit-Codes, Risiko, Rückweg und Tests): [docs/tech/scripts/11z_ks_bau_export.md](scripts/11z_ks_bau_export.md)

## Programme einrichten — `scripts/ks_einrichten.ps1` *(RV-5-W1 E3/E4 und RV-5-W2 E2, #4647)*

Zweck: nur `schichten.grund.programme` aus `config/rechner_soll.json` lesen, Fehlendes mit winget installieren und jedes Programm durch Starten prüfen. Aufruf: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts\ks_einrichten.ps1 [-Soll <pfad>] [-Winget <pfad>]`. Windows PowerShell ab 5.1; Skript ausschließlich ASCII. Kein Dry-run. Vorprüfung ohne Scope, dann Installation mit `--scope user`, bei Fehler genau ein angekündigter zweiter Versuch ohne Scope; nicht nach Ablehnung/Abbruch (`0x8A15010C`, `0x8A150006`, `0x800704C7`) und nicht bei „schon da“ (`0x8A150061`). Auch die Neustart-Exits lösen keinen zweiten Versuch aus: `0x8A150109` (Neustart zum Abschließen nötig) und `0x8A15010B` (Neustart eingeleitet) ergeben „installiert, Neustart noetig“ mit anschließender Start-Prüfung; scheitert sie, Fehler mit Aufforderung, nach dem Neustart den Befehl noch einmal zu starten. `0x8A15010A` bedeutet Installation fehlgeschlagen: erst neu starten, dann erneut versuchen (Fehler). Quelle: [`microsoft/winget-cli`, v1.30.320, `returnCodes.md`, Zeilen 173–175](https://github.com/microsoft/winget-cli/blob/v1.30.320/doc/windows/package-manager/winget/returnCodes.md#L173-L175). `0x8A150006` heißt allgemeiner Installer-Fehler oder abgebrochene Administrator-Abfrage. Maschinen-/Benutzer-Pfad und portable WinGet-Verweise werden nur im eigenen Prozess neu gelesen. Git wird angekündigt und direkt vor Python versucht; Windows kann nach dem Administrator fragen. Kein Versprechen eines Laufs ohne Eingriff.

**winget bereitstellen (RV-5-W1 E2):** Nach allen Eingabe-Prüfungen und dem Hinweis auf erhöhte Rechte läuft `Initialize-Winget()`, erst danach die Programm-Schleife. Z0: Ein ausdrücklich mit `-Winget` genannter Name/Pfad wird wie bisher über `Get-Command` geprüft, nie registriert oder repariert. Z1: Vorhandenes winget verwenden; fehlt es im Pfad, `%LOCALAPPDATA%\Microsoft\WindowsApps` nur hinten an den Prozess-Pfad hängen und erneut suchen. Z2: Sonst einmal `Add-AppxPackage -RegisterByFamilyName -MainPackage Microsoft.DesktopAppInstaller_8wekyb3d8bbwe`; ist winget danach da, normal mit der Suche weiter (Fall B bleibt möglich). Das gilt auch bei Registrierungsfehler: Fehlertext als Hinweis, keine Paket-Abfrage und keine feste Reparatur. Z3/Fall A: Nur wenn winget weiter nicht zu finden ist, Registrieren scheitert und `Get-AppxPackage -Name Microsoft.DesktopAppInstaller` fehlerfrei kein Paket nennt, wird repariert. Z4: Bei vorhandenem Paket, fehlerhafter Abfrage oder erfolgreichem Registrieren ohne auffindbares winget Exit 1 ohne Reparatur; Rat: App-Ausführungsalias einschalten oder App-Installer im Microsoft Store aktualisieren, Befehl neu starten. Vorhandenes winget wird nicht ersetzt oder zurückgestuft.

Die Vorprobe ist `winget search --id Git.Git --exact --source winget --accept-source-agreements --disable-interactivity`, gelesen mit `Invoke-NativeUtf8()`. Exit 0 läuft weiter. Bei `0x8A15000F` und automatischer winget-Wahl wird zuerst `winget --version` geprüft; nur Exit 0 erlaubt Fall B (Quellpaket reparieren ohne `-Version` und ohne `-Latest`). Ein anderer Versions-Exit oder eine Ausnahme endet mit Exit 1 und Rat. Bei ausdrücklich genanntem winget gilt auch `0x8A15000F` nur als Such-Hinweis. Alle anderen Such-Exits und Startfehler werden mit Code/Fehlertext gemeldet, ohne Download; die Programm-Schleife entscheidet danach je Programm. Höchstens eine Reparatur je Aufruf: Fehlt winget danach oder kommt erneut `0x8A15000F`, endet der Befehl mit Schritt, Fehlertext, Rat und Exit 1, ohne Programm-/KS-Schritt.

`Import-WingetWerkzeug()` lädt nach Ankündigung Microsoft.WinGet.Client **1.30.320** direkt von `https://www.powershellgallery.com/api/v2/package/Microsoft.WinGet.Client/1.30.320` (E0c: 22 398 006 Byte). Nur in dieser Funktion gilt `ProgressPreference=SilentlyContinue` (gemessener Bezugsweg, kein Zeitlimit). Vor Entpacken muss `Get-FileHash -Algorithm SHA512` genau `DD22BB5834D4BAC15DAD00C678B005126B3A1A50E2B3C5662C9ADDC117FFA6774D3CE9F6FF312031C64A65DC5F9A85D047EA6F3F6BD0F88FF42874D940DCC36B` ergeben; vor Import müssen `Microsoft.WinGet.Client.psd1`, `net48\Microsoft.WinGet.Client.Cmdlets.dll`, `net48\DirectDependencies\Microsoft.WinGet.Client.Engine.dll` und `net48\SharedDependencies\Microsoft.WinGet.SharedLib.dll` eine gültige Authenticode-Signatur mit erstem CN-Feld genau `CN=Microsoft Corporation` haben. Abweichungen enden vor Import mit Exit 1. Der neue Ordner unter `%TEMP%` bleibt stehen und wird genannt, nichts wird gelöscht. Fall A ruft `Repair-WinGetPackageManager -Version v1.30.320` auf (das `v` ist erforderlich), Fall B ohne Versionsvorgabe; anschließend Prozess-Pfad neu lesen, winget suchen und für `Microsoft.DesktopAppInstaller` sowie `Microsoft.Winget.Source` je genau ein Paket mit erstem Publisher-Feld genau `CN=Microsoft Corporation` verlangen. Weitere Felder nach dem CN sind erlaubt. Falscher Herausgeber, fehlendes Paket oder fehlerhafte Abfrage: Exit 1 mit Rat, winget nicht zu benutzen und den Befehl nicht noch einmal zu starten, bevor das Paket geprüft ist. Dazu stehen `Get-AppxPackage -Name <Paketname> | Select-Object Name, Publisher, PackageFullName` und der erwartete Herausgeber `CN=Microsoft Corporation`; kein Neustart-, Alias-, Store- oder GitHub-Rat. Diese Herausgeberprüfung gilt nur nach Reparatur, nicht für schon vorhandenes winget oder spätere Aufrufe. Quellen/Werte: geprüfter E2-Plan und E0c, `modul_laden_pruefen_importieren`/Nachmessung.

Unmittelbar vor jedem Modul-Download prüft der Befehl ausschließlich mit `Test-Path Env:` das Vorhandensein von `GH_TOKEN` und `GITHUB_TOKEN`, nie deren Wert. Ist eine vorhanden: kein Download, Import oder Reparieren; Exit 1, Variablenname und Rat zum Neustart ohne sie, einschließlich `Remove-Item Env:GH_TOKEN` beziehungsweise `Remove-Item Env:GITHUB_TOKEN` nur für dieses Fenster. Nichts wird automatisch entfernt oder gesetzt. Gesundes winget und Registrieren bleiben davon unberührt. Ohne Variablen arbeitet das Modul anonym; bei sonstigen Fall-A-Fehlern (nicht bei den Halten wegen Herausgeber, Token oder PowerShell 7) nennt die Meldung GitHubs Grenze von 60 Anfragen je Stunde und den Rat, bei 403/429 später neu zu starten. Registrieren und Reparieren sind nur unter Windows PowerShell 5.1 vorgesehen; bei Ausgabe „Core“ vorher Exit 1 mit kopierbarer `powershell -NoProfile -ExecutionPolicy Bypass -File ...`-Zeile. Bei Token- und PowerShell-7-Halten steht nur der passende Rat, ohne Lade-Ankündigung, Alias-, Store- oder GitHub-Rat. Die Lade-Ankündigung folgt erst nach diesen Prüfungen. Gesundes winget bleibt auch unter PowerShell 7 nutzbar. Tests ersetzen sämtliche Download-, Hash-, Entpack-, Signatur-, Import-, Reparatur- und Appx-Grenzen; geprüft sind Zweig-Wahl, Vertrauen, Exits und Meldungen, nicht das echte Modul oder echte App-Pakete (E5).

Python 3.12 kommt als letztes Programm, danach folgt der KS-Schritt. Vor und nach einer nötigen Installation werden `HKCU`, dann `HKLM` unter `Software\Python\PythonCore\3.12\InstallPath` gelesen (`ExecutablePath` und Standardwert als Ordner mit `python.exe`). Nur eine vorhandene Datei außerhalb von `WindowsApps`, deren `-X utf8 -c`-Probe Version 3.12 und `import venv, ensurepip` erfolgreich ausführt, zählt als vorhanden; dann kein winget-Aufruf für Python. Andernfalls gilt dieselbe gemeinsame Installations-Versuchsregel wie für die übrigen Programme. Vorher steht der Hinweis: eigenes englisches Fenster, rund 20 Minuten, Fenster offen lassen und nicht abbrechen (E0b: 1270,27 s, kein Zeitlimit). Ein winget-Erfolg ohne startenden Interpreter bleibt ein Fehler. Fehlerausgabe: beide winget-Exits, Probe-Ergebnis, neuestes `Python.Python.3.12*.log` zuerst unter `%LOCALAPPDATA%\Packages\Microsoft.DesktopAppInstaller_8wekyb3d8bbwe\LocalState\DiagOutputDir`, ohne Treffer danach unter `%TEMP%`, jeweils samt Unterordnern (winget-Ort belegt in `rv5_stufe0/roh/a2_lauf2/winget/`, Namensbeleg auch `rv5_stufe0/roh/a1/bundle_zeitmarken.txt`). Unlesbare Ordner werden zusätzlich genannt; lesbare Treffer bleiben nutzbar, ohne Treffer steht ausdrücklich „kein Python-Installer-Protokoll gefunden“. Um die Python-Probe mit `2>&1` gilt örtlich `ErrorActionPreference=Continue` (danach wiederhergestellt), damit Windows PowerShell 5.1 eine stderr-Warnung nicht zum Abbruch macht. Erfolg verlangt Exit 0 und die Version auf stdout; bei Fehlschlag wird stderr vollständig mit ausgegeben. Die anderen Programmproben und winget-Aufrufe leiten stderr nicht mit `2>&1` um; Warnungen führen dort nicht zum Abbruch (durch Attrappen-Tests geprüft). Programm- und winget-Suche verwenden bei mehreren Pfad-Treffern nur den ersten. `winget install` und die Start-Proben schreiben direkt ins Fenster, ohne `Out-Host` und ohne Zuweisung oder Bedingung um die aufrufenden Funktionen; Ergebnisse gehen über Skript-Variablen zurück. Vor jeder Programm-Version steht „Probe: <Programm> startet“. `winget list`, `winget search`, die Versions-Vorprobe vor Reparatur und die Python-Probe werden gelesen, gemeinsam über `Invoke-NativeUtf8`: `Console.OutputEncoding` wird örtlich auf UTF-8 gesetzt und in `finally` wiederhergestellt, auch bei Fehlern. Das Umstellen ist freiwillig: nur `IOException` mit HRESULT `0x80070006` (ungültiges Konsolen-Handle, etwa ISE/Fernsitzung) wird mit einer einmaligen Hinweiszeile gemeldet; andere Ausnahmen bleiben Fehler. Ohne Konsole liest derselbe Helfer die Leitungen über `ProcessStartInfo` ausdrücklich als UTF-8, ohne ein zusätzliches Konsolenfenster zu öffnen (`CreateNoWindow=true`), weil PowerShell 5.1 dann seine native Lesekodierung nicht ändern kann; stdout und gegebenenfalls stderr werden getrennt gelesen, der echte Exit bleibt erhalten. Nur die Lese-Aufrufe benutzen diesen Weg, nicht Installer oder direkte Programmproben. Python erhält `-X utf8`, damit auch seine Fehlertexte in der Leitung UTF-8 liefern. Die Python-Probe kündigt das Lesen von Version und Modulen ausdrücklich an.

**KS ablegen (RV-5-W2 E2):** Quelle ist die Kopie, in der das Skript liegt. Ort ist `KS_SYSTEM_ORT`, sonst `%USERPROFILE%\KS`; kein neuer Parameter und keine dauerhafte Umgebungsänderung. Quelle und Ort werden genannt. Nur bei einer ganzen Kopie gelten die Orts-Prüfungen: Relative Orte (auch `C:relativ` und `\relativ`) und Orte innerhalb der Quelle brechen vor jeder Installation ab. Quelle oder Ort auf einer Netzwerk-Freigabe (`\\server\…`, auch mit Schrägstrichen) oder einem verbundenen Netzlaufwerk mit Buchstaben ergeben vor der ersten Aktion Exit 2 mit derselben Meldung: die Kopie zuerst auf ein eigenes Laufwerk legen und dort einen Ort wählen. `Get-KSLaufwerkTyp()` fragt dafür `[IO.DriveInfo]` nach `DriveType`; `Network` zählt wie eine Freigabe. Fehlt der Laufwerksbuchstabe des Orts, hält eine Prüfung der Laufwerkswurzel vor jeder Aktion mit Exit 2 an und nennt `KS_SYSTEM_ORT` als Ausweg (nur ganze Kopie). Die Halte zum Ort (relativ, innerhalb der Quelle, Verknüpfung, belegt, Freigabe) nennen `KS_SYSTEM_ORT` als Weg zu einem anderen Ort. Auch ein belegtes/falsches Ziel und eine fremde Umgebung werden nur bei einer ganzen Kopie vorab abgelehnt: `<Ort>\Bau_System` muss fehlen, leer sein oder `.git`, `integrity_check.py`, `requirements-adapter.txt` und einen mit `git cat-file -e HEAD~0` lesbaren Commit enthalten. `HEAD~0` prüft das Commit-Objekt selbst statt nur den Ref-Namen; es enthält kein an cmd verlorengehendes `^`. Die drei Dateien werden vor der Git-Suche geprüft. Erst danach wird der Pfad des eigenen Prozesses um Maschinen-/Benutzer-Pfad und WinGet-Verweise ergänzt, damit ein zweiter Aufruf im selben Fenster das inzwischen installierte Git findet. Der Fenster-Pfad bleibt immer zuerst erhalten; das gilt auch für die Auffrischung nach jeder Programm-Installation und für die anschließende winget-Suche. Jeder Eintrag wird höchstens einmal behalten (Groß-/Kleinschreibung und abschließender Rückstrich sind für den Vergleich egal), auch bei wiederholter Auffrischung. Fehlt Git weiterhin, bleibt es vorab bei der Datei-Prüfung: Der Programm-Schritt installiert Git selbst, erst danach prüft der KS-Schritt den HEAD. Das gilt auch, wenn die gestartete Kopie schon unter `<Ort>\Bau_System` liegt (Quelle gleich Ziel). Fehlende Dateien ergeben weiterhin Exit 2 vor der ersten Aktion. Die lesende HEAD-Probe verwendet `git -c safe.directory=<Ziel> -C <Ziel> --git-dir=<Ziel>/.git cat-file -e HEAD~0`: Das Repository ist ausdrücklich das `.git` im Ziel, nie ein umgebendes Repository, auch bei leerem oder kaputtem `.git`. `safe.directory` nennt weiterhin den Arbeitsordner mit Schrägstrichen, nicht `<Ziel>/.git`; der Zusatz gilt nur für den jeweiligen Aufruf. Die HEAD-Probe zeigt keinen nackten Hash; Fehlertext von git bleibt sichtbar. Nach den erfolgreichen Vorab-Prüfungen benennt bei erhöhten Rechten eine Hinweiszeile zuerst die erhöhten Rechte dieses Fensters und empfiehlt dann ein normales Fenster, ohne abzubrechen; vor einem Vorab-Halt erscheint sie nicht. Eine echte Verknüpfung am Ziel (`LinkType` ist `Junction` oder `SymbolicLink`, auch auf einen leeren Ordner) hält vor der ersten Aktion mit Exit 2 und Ordner-Angabe an; sie bleibt stehen. Ein Cloud-Ordner mit `ReparsePoint`, aber ohne einen dieser Link-Typen, wird nicht als Verknüpfung abgelehnt. Ein leerer `<Ort>\venv` zählt wie keiner. Ein nicht leerer darf nur übernommen werden, wenn `pyvenv.cfg` genau die Kennungszeile `prompt = 'ks-bau-system'` enthält. Andernfalls nennt der Halt den Ordner und den Ausweg: prüfen und, wenn nicht gebraucht, selbst entfernen. Vor dem KS-Schreiben werden diese Prüfungen erneut ausgeführt.

Der KS-Schritt läuft nach Python auch bei Fehlern in gh, gitleaks oder Claude Code; der Gesamtfehler bleibt bestehen. Bei einem winget-Fehler für Git sucht der KS-Schritt Git erneut im aufgefrischten Prozess-Pfad und startet `--version`: Exit 0 reicht für KS, die fehlerhafte Programm-Zeile und Gesamt-Exit 1 bleiben. Git oder Python ohne erfolgreiche Startprobe: KS wird mit Grund übersprungen (Exit 1). Git verwendet genau den Programmpfad seiner Startprobe, Python den Interpreterpfad aus `Test-Python`, nicht einen Interpreter aus PATH oder einer aktiven Umgebung. Klon: `git -c safe.directory=<Quelle>/.git clone <Quelle> <Ort>\KSneu-<4 Zeichen>` (Quelle mit Schrägstrichen, vier Zeichen einer neuen GUID; bei belegtem Namen neu ziehen). Der Zwischenname ist genau so lang wie `Bau_System`, damit beim Klonen kein Pfad länger ist als am Ziel; der Zusatz gilt nur für diesen Aufruf, keine git-Einstellung wird geschrieben, `origin` bleibt erhalten. Erst nach Exit 0 und erfolgreichem `Test-KSKopie` im Zwischenordner wird er auf `<Ort>\Bau_System` umbenannt. Fehlen KS-Dateien oder ein lesbarer HEAD, bleibt der Zwischenordner stehen; die Meldung nennt ihn, die unvollständige Quelle und den Ausweg zum eigenen Entfernen. Ein vorhandener leerer Zielordner wird unmittelbar davor ausschließlich mit `[IO.Directory]::Delete(<Ziel>, $false)` entfernt; inzwischen hineingekommener Inhalt führt zum Fehler, wird nie gelöscht. Vor dem Umbenennen wird der Verknüpfungs-Schutz erneut geprüft. Ein Umbenennungsfehler nennt beide Ordner und ergibt Exit 1. Reste früherer Läufe (`KSneu-*`) bleiben stehen und werden mit Ordner und Hinweis zum eigenen Entfernen genannt; ein fehlgeschlagener Klon liegt nie als vermeintlich fertige Kopie am Ziel. Eine vorhandene KS-Kopie bleibt unverändert („schon da“), ohne `pull`, `reset`, `checkout` oder Darüberkopieren. Eine Umgebung ist vollständig, wenn `Scripts\python.exe` startet, `-m pip --version` Exit 0 liefert und `Scripts\Activate.ps1` vorhanden ist. Fehlt die Umgebung oder einer dieser Teile, läuft `<Python> -m venv --prompt ks-bau-system <Ort>\venv`, bei vorhandener Kennung mit Hinweis als Wiederholung ohne `--clear`. Danach werden Kennung und alle drei Teile erneut geprüft. Scheitert die Reparatur, folgt ein Fehler mit Exit, soweit ein Prozess gestartet wurde, sowie dem Ordner `<Ort>\venv` und dem Ausweg: prüfen und selbst entfernen; nichts wird gelöscht. Anschließend `<Ort>\venv\Scripts\python.exe -m pip install -r <Ziel>\requirements-adapter.txt` und `… <Ziel>\integrity_check.py --check`. Jeder Aufruf muss Exit 0 liefern; Ausgaben bleiben direkt im Fenster. Für git, venv, pip, Umgebungs-Proben und Prüfung gilt örtlich `ErrorActionPreference=Continue` mit Wiederherstellung, damit stderr-Text auch in einem weiterreichenden PS5.1-Host kein Fehlschlag ist; allein der Exit zählt. Ein nicht gestartetes Programm erbt keinen alten Erfolgs-Exit. Nur wenn die Umgebung vor diesem Lauf schon nicht leer vorhanden war, steht vor pip, dass abweichende KS-Pakete auf die feste Version zurückgesetzt werden; zusätzliche eigene Pakete bleiben. Kein Löschen von Inhalten, kein automatisches Zurückrollen. Ein Klon-/venv-/pip-/Prüfungsfehler nennt Schritt und Exit, soweit ein Prozess gestartet wurde.

Auszug ohne `integrity_check.py`: „KS NICHT abgelegt: nur der Auszug, ganze Kopie noetig“; Exit 0 bedeutet dort nur Programme da. Ganze Kopie ohne `.git`: Fehler „der git-Ordner fehlt“, Exit 1. Schluss-Liste: immer `gh auth login`, Anmeldung in Claude Code und git-Identität (`git config --global user.name` und `git config --global user.email`). Nur nach einem erfolgreichen KS-Schritt in diesem Lauf kommen der volle KS-Ordner `<Ort>\Bau_System` und zwei beschriftete Einschaltbefehle dazu (neue Shell danach `(ks-bau-system)`, dort gilt das Python der Umgebung): In PowerShell `powershell -NoExit -ExecutionPolicy Bypass -File '<Ort>\venv\Scripts\Activate.ps1'` (Hochkommas im Pfad verdoppelt), in cmd stattdessen `powershell -NoExit -ExecutionPolicy Bypass -File "<Ort>\venv\Scripts\Activate.ps1"`. Jeder Befehl steht allein in seiner Zeile, ohne Erklärung oder Satzzeichen dahinter. Damit bleiben auch `$`, Gravis, Hochkomma, Leerzeichen und Umlaut im Pfad erhalten; `Bypass` gilt nur im neuen Prozess, keine Richtlinie wird dauerhaft geändert. Diese Einstellungen/Anmeldungen liest oder setzt das Skript nicht. Ohne fertigen KS-Schritt nennt die Schluss-Liste weder KS-Ordner noch Einschaltzeile: Bei ganzer Kopie fordert sie dazu auf, nach Behebung denselben Befehl noch einmal zu starten; beim Auszug sagt sie stattdessen, dass man für KS die ganze Kopie braucht. War `KS_SYSTEM_ORT` gesetzt, steht bei jedem Rat zum erneuten Start (auch bei winget-Fehlen und den Neustart-Exits) die Zeile `$env:KS_SYSTEM_ORT = '<Ort>'` mit dem gewählten Ort; Hochkommas im Pfad werden verdoppelt. Die Zeile steht immer allein, ohne Punkt oder weiteren Text dahinter; auch beim Vorab-Fehler und vor nachfolgenden Python-Probe-Hinweisen. Sie wird nur ausgegeben, nie dauerhaft gesetzt. Ohne die Variable bleibt der Rat unverändert. Der Zwei-Dateien-Auszug prüft keinen KS-Ort und richtet unabhängig von dessen Wert nur die Programme ein.

Exit **0**: alle angeforderten Programme und bei ganzer Kopie der KS-Schritt erfolgreich; **1**: winget-Bereitstellung fehlgeschlagen (keine Programm-/KS-Schritte), oder mindestens eine Programm-/KS-Zeile fehlgeschlagen (unabhängige Schritte laufen weiter); **2**: Eingabe-Prüfung vor der ersten schreibenden Aktion abgebrochen, nichts verändert (ungültige/unlesbare Soll-Datei, unbekannte ID, zu alte PowerShell, ausdrücklich mit `-Winget` genanntes und nicht gefundenes winget, ungültiger Ort, belegtes/falsches Ziel oder fremde Umgebung). Ausgabe je Programm mit Status und beiden Installations-Exits, ohne leere Felder; der `list`-Exit erscheint nur bei fehlgeschlagener Vorprüfung, nicht bei „noch nicht vorhanden“. Wird das ausdrücklich mit `-Winget` genannte winget nicht gefunden, nennt eine eigene Meldung den App-Installer aus dem Microsoft Store und fordert zum erneuten Start des Einrichtungs-Befehls auf (Exit 2, keine rohe PowerShell-Meldung). Am Schluss: für die Anmeldungen zuerst ein neues Fenster öffnen; nach fertigem KS-Schritt stehen die vier offenen Punkte oben, sonst nur die drei Anmelde-/Identitäts-Punkte und der passende Hinweis zur fehlenden KS-Einrichtung (keine Anmeldung wird gelesen). Keine Zeitgrenze. Risiko: echte Installer und gegebenenfalls Administrator-Abfrage; Rückweg: installierte Programme über Windows entfernen, kein automatisches Zurückrollen. Tests: `python -B -m pytest -q -p no:cacheprovider --durations=10 tests/test_ks_einrichten.py tests/test_integrity_repo_only.py` (KS-Schritt mit echtem Git an Mini-Quelle, drei echte venv/pip-Läufe mit leerer Paketliste ohne Netz, zusätzlich ein echtes venv ohne pip für die Heilungsprobe und eines für die wirklich ausgeführte Einschaltzeile aus PowerShell und cmd mit `PSExecutionPolicyPreference=Restricted` nur im Prozess; sonst venv-Attrappe; Git-Eigentumsprüfung über `GIT_TEST_ASSUME_DIFFERENT_OWNER=1` mit echter Ablehnung ohne und Erfolg mit aufrufbezogenem Zusatz; winget immer Attrappe; Skriptkopie, USERPROFILE, KS_SYSTEM_ORT, Programmpfad und TEMP isoliert; Testtreiber ersetzt `Get-ItemProperty` an den Python-Schlüsseln durch JSON-Dateien im Wegwerf-Ordner; `test_e2_02` lenkt HKCU im Kindprozess per `RegOverridePredefKey` auf einen mit `RegLoadAppKey` erzeugten Hive im Testordner um. Der dortige Benutzer-PATH wird vorgegeben und nach dem Skript verglichen; Schreibzugriffe sowohl über `Environment.SetEnvironmentVariable(..., 'User')` als auch über `HKCU:\Environment` machen den Test rot. Der echte Benutzer-PATH wird davor und danach nur verglichen, nie geschrieben oder ausgegeben). Ohne-Konsole-Test: `DETACHED_PROCESS` beendete Windows PowerShell 5.1 auf dem Prüfrechner vor dem ersten Skript-Befehl mit Exit 0; deshalb trennt der Test nach dem Host-Start die echte Konsole über `FreeConsole` ab und prüft `GetConsoleCP() == 0`. Geprüft sind Weiterlauf, einmaliger Hinweis, Rückstellung der Kodierung nach Fehler-Exits beider Lesepfade und Python-Umlaute auf stderr mit und ohne Konsole. Weitere Randfall-Tests prüfen die eindeutige Pfad-Ergänzung, unbenutzte KS-Orte beim Auszug, Klon-Erfolg ohne KS-Dateien/HEAD, UNC-Stopps, gleich lange Zwischenpfade mit Namenskollision und die Schluss-Liste ohne fertiges KS. Ein leerer `.git`-Ordner im Ziel innerhalb eines echten Eltern-Repositories wird mit Exit 2 vor jedem winget-Aufruf abgelehnt. Netzlaufwerke mit Buchstaben werden für Quelle und Ort über die ersetzte Funktion `Get-KSLaufwerkTyp()` geprüft; beim Auszug wird sie nicht aufgerufen. UNC-Quellen werden nur an der Dateisystem-Grenze dargestellt, keine echte Netzwerk-Freigabe und kein echtes verbundenes Netzlaufwerk werden angesprochen. R7 prüft außerdem Cloud-ReparsePoints mit ersetztem `Get-Item` (kein echter OneDrive-Ordner), fehlende Commit-Objekte im echten Mini-Repository, weiterlaufendes KS bei winget-Fehler für startendes Git, die tatsächlich ausgeführten Einschalt-/Ortszeilen mit Sonderzeichen sowie einen echten fehlenden Laufwerksbuchstaben (beim Auszug ohne Orts-Prüfung). Grenzen: echte ISE-Anzeige nicht geprüft; die Bewertung eines Ordners der Gruppe Administratoren durch Git unter einem nicht erhöhten Konto ist nicht gemessen (benötigt eingeschaltete Administrator-Abfrage); echte Installer, Anzeige während Python und erneuter Aufruf auf sauberem Windows erst in E5; echte winget-Registrierung/-Reparatur und Verhalten der App-Pakete erst in E5. Die E3-Absicherung `test_python_bleibt_offen_und_zuletzt` wird durch E4-Start-, Fehler- und Reihenfolge-Tests ersetzt; die Git-Reihenfolge prüft nun auch den letzten Python-Installationsaufruf. Der Weitergabe-Ordner entsteht mit `ks_bau_export.py auszug`, siehe [Export-Dokumentation](scripts/11z_ks_bau_export.md).

## Daten-Umzug C: nach D: — `scripts/ks_daten_umzug.py` *(GL-19 E5/E5b, #3517)*

Text (Zweck, Aufruf, Ablauf, Risiko, Rückweg, Beispiel): [docs/tech/scripts/11za_ks_daten_umzug.md](scripts/11za_ks_daten_umzug.md)

## Ablage-Reparatur — `scripts/worker_ablage_reparatur.py` *(#5115 E2)*

Text: [docs/tech/scripts/11zc_worker_ablage_reparatur.md](scripts/11zc_worker_ablage_reparatur.md) — Trockenlauf · `--ausfuehren` · `--zurueck` für die vom Test-Leck verfälschte `worker.sqlite`

## Ereignisse — `scripts/ereignis.py` *(SYS-KOMMUNIKATION-01 KO-2 / KO-4a / KO-4b / KO-6, #5614 / #5616 / #5617 / #5619)*

Text (Zweck, Aufruf, Exit-Codes, Risiko, Beispiel und Grenzen): [docs/tech/scripts/11zd_ereignis.md](scripts/11zd_ereignis.md) — `anhaengen --trocken`, `pruefen`, `lesen [--vorfahren]`, `etikett <nr> [--json]`; eigener nur lesender Orca-Journal-Adapter, getrennte Zitate und Lesarten, laute Bearbeitungsprüfung. Etiketten ohne Zitat und Fundstelle: modellfreier Hinweis beim Anhängen/Kind-Start, kein Halt; `etikett` Exit 0 auch mit Befunden, 1 bei Lesefehler, 2 bei ungültiger Nummer. Etikettenliste, Belege und Grenzen im Detailtext. `treue-abgleich <nr> --ereignis E<n> [--kind <nr>] [--trocken]` (KO-4b): Haiku hält Lesart oder Kind-Ziel gegen das Zitat und schreibt einen Folge-Kommentar „Abgleich zu E<n>“; läuft auch beim Anhängen (gewichtig, nie bei „keine Deutung“ oder Abnahme-Lesart; bloße Zustimmung als Zitat geht nie ans Modell) und beim Kind-Start, danach prüft `auf` erneut auf eine laufende Sitzung; Hinweis-Betrieb ohne Sperre; 60 s je Aufruf, je Kind-Start nach 60 s kein weiterer Aufruf, Ausfall heißt „nicht gelaufen“; Exit 0 auch bei Abweichung, 1 nicht gelaufen/Netzfehler, 2 Formfehler. `stand <nr> [--json]` (KO-6) liest nur: geltende/ersetzte Ereignisse aus maßgeblicher Fassung, offene/abgenommene Abweichungen (mit Hans' Abnahme-Wortlaut), ungeprüfte Abgleiche, nicht berührte oder ungeprüfte Kinder, ungültige Fassungen und nicht prüfbare Quellen; Exit 0 auch mit Befunden oder nicht mehr zuordenbaren Abgleichen, 1 bei Lesefehler, 2 bei Formfehler (alle Kommentar-IDs, übrige JSON-Listen einschließlich `abgenommen` dann null). Geteilte Erstfassungen: höchstens ein Verlaufs-Abruf je bearbeitetem Kommentar, gültige Erstfassung auch bei sekundengleichen Zeitstempeln maßgeblich; Ersetzt-Warnungen wie bei `lesen` auf stderr. Vor dem letzten bearbeiteten Kommentar ohne belegte Erstfassung zählt keine Entlastung (`treu` oder Abnahme); Abweichungen und `nicht berührt` bleiben, neuere Urteile/Abnahmen zählen wieder. Unbelegte Nummer immer `id: null`, daher nie durch Ersetzen ausgeblendet; umgeschriebene Notizen laut ungültig. Auch Altform und Kleinigkeit mit Lesart-Urteil sind abnehmbar. Doppelnummer: früherer Kommentar gilt, späterer laut `ungueltig` mit `id: null`, `massgeblich: false` und Nummer im Grund, Exit 0; weitere Formmängel sperren weiterhin. Bei echtem Formfehler hilft heute nur Löschen des Kommentars durch Hans. Der jüngste gespeicherte Ausfallgrund geht vor; Ungeklärt-Grund nur bei tatsächlich verworfenem Urteil (auch für Kinder). Altform: `offene_lesart` als eigenes JSON-Feld (sonst null) und Textzeile, gültiges `Gilt für` wird verwendet, unlesbares bleibt null. Kind-Repository wie Vorfahren mit `casefold()` vergleichen. Nur Rechnen im Speicher, keine zusätzlichen Abrufe. Ob Hans' zitierter Satz die Lesart inhaltlich abnimmt, urteilt nicht dieser Befehl, deshalb zeigt er den Wortlaut. `stand` selbst: kein Modell, keine Dateien, kein GitHub-Schreiben; Abgleich-/Abnahme-Form, Grenzen und Messwerte im Detailtext.

## Spielwissen-Abgleich — `scripts/worker_spielwissen.py` *(SPIELE-BASIS-01 W8-E1, #5820)*

Text: [docs/tech/scripts/11zd_worker_spielwissen.md](scripts/11zd_worker_spielwissen.md) — lesender Quellenvergleich mit `nvchecker` · `--json` · `--nur-pruefen` · `--stand` · Monats-Sammelfall nach 180 Tagen

## Worker-Werte — `scripts/worker_werte.py`

Text (Zweck, Aufrufe, Exit-Codes, Dateiformen, Risiken und Grenzen): [docs/tech/scripts/11ze_worker_werte.md](scripts/11ze_worker_werte.md) — `ausgeben <rel> [--wurzel <Ordner>] [--ziel <Datei>]`, `gleichlauf --werkstatt <Repo> [--muster <Repo>] [--werte <Datei>] [--stand origin/main]`; fehlende Werte führen zum Abbruch, keine Zugangsdaten.

## Abnahme-Seiten — `scripts/abnahme_seite.py` *(SYS-KOMMUNIKATION-01 AB-2, #6418)*

Text: [docs/tech/scripts/11zg_abnahme_seite.md](scripts/11zg_abnahme_seite.md) — `text` · `eintragen` · `entfernen` · `abnehmen` · `pruefen` (liest nur); führt die Seiten auf dem Zweig `abnahme` in kalter-stern, Form ist Vertrag mit #6288.

## 1. Standard-Checks (Befehle, keine Skripte)

Text: `docs/tech/scripts/1_standard_checks_befehle_keine_skripte.md`

W13-C1c: Integrität meldet Ledger-Brüche als WARN und nicht gelaufene pyflakes-/Ledger-Prüfung als AUSFALL (Exit 3 ohne FAIL); FAIL bleibt Exit 1. Der Vortest übersetzt nur Exit 3 von `secret` und `integritaet` in Warnung und Exit 0, mit Annotation und Job-Zusammenfassung; Kleber-Ausfälle bleiben hart. Secret-Ausfall im Prüf-Kern blockiert (Exit 1). Kern-Wachstum hält an (Auswege: Kürzen oder Go-Zeile), feste Obergrenze und lokale Kette bleiben hart; Zeilenlänge und Budget-Ausfall melden nur (Ausfall mit Exit 3). `ks_einrichten.ps1` verlangt weiter Exit 0.

## 1c. Code-Bilder — `scripts/code_bild.py` *(SYS-CODEBILD-01, ZIEHER-1)*

Text: `docs/tech/scripts/1c_code_bild.md`

## 2. Secret-Scan — `scripts/secret_scan.py` *(SYS-03a, neu)*

Text: `docs/tech/scripts/2_secret_scan.md`

## 3. Hook-Verifikation — `scripts/check_hooks.sh` *(SYS-03a, neu; Prüfumfang seit W-SPERRABRISS-E4N und W-ABBAU-11)*

Text: `docs/tech/scripts/3_check_hooks.md`

## 3c. Helfer-Start-Erinnerung (PreToolUse) — `scripts/hooks/helferstart_erinnerung.py` + Anlasser `helferstart_erinnerung.sh` *(SYS-PAPIERLAST-01 REST-3 E1)*

Text: `docs/tech/scripts/3c_helferstart_erinnerung.md`
Einlass `helfer` (GL-2e #2860): meldet sich als Rang 2 im Einlass und wartet ab 80 % wie jede Stelle; fail-open bei Zählfehlern. Tests isolieren `KS_START_DIR` und `KS_TOR_TEXTFILE_DIR` in Wegwerf-Ordnern.

## 3d. Einordnungs-Wächter (PreToolUse) — `scripts/hooks/einordnung_waechter.py` + `einordnung_waechter.sh` *(W-RG-4, #1308)*

Text: `docs/tech/scripts/3d_einordnung_waechter.md`
Prüft und schreibt nur `loeschen`, `kern_regel_pfad` und `ziel_karte_feld` (sichere Treffer), dazu Lücken-Meldungen, Feld-Störungen und Abstürze; der Regel-Kern (`scripts/einordnung.py`) trägt seit #2916 nur noch diese drei Regeln. Ein sicherer Treffer sperrt (Hook-Ausgabe `deny`, Exit 0; `kern_regel_pfad` nur bei Halte-Tafel `h4 = an`), berechtigte Aktionen laufen über eine Handgriff-Zeile, Fehler lassen durch.

## 3f. Sperren-Abgleich — `scripts/sperren_abgleich.py` *(#5569 W11-B, #5801 W11-C)*

Text: `docs/tech/scripts/3f_sperren_abgleich.md`
Aufruf: `python scripts/sperren_abgleich.py [--wurzel <Repo>] [--link-pruefen]`; vergleicht Sperren-Verzeichnis, Quelltext und Einstellungen, in `ks-gate` mit der Skript-Kopie aus `refs/remotes/origin/main` (fehlt sie: rot). Go-Regel: Gegenüber der Merge-Basis braucht jede neue/geänderte oder gestrichene Sperren-Zeile, zugeordnete Haken-/Verbots-/Job-Zeile und Zeile unbekannter Listen genau eine passende neue `Sperren-Go`-Zeile, reines Inventar nicht; alte Freigaben bleiben erhalten. Exit 0 sauber, 1 Abweichung (R1/R2 oder R3 für Go), 2 Eingabe unlesbar/ungültig; ohne Link-Prüfung laute Warnung, voller Vertrag im Detail-Text.

## 3g. Regel-Melder und Haken-Einrichter — `scripts/hooks/disziplin_melder.py` + `disziplin_melder.sh`, `scripts/codex_haken_einrichten.py`, `scripts/claude_haken_einrichten.py` *(T6109 E1, E4)*

Text: `docs/tech/scripts/3g_regel_melder_codex_einrichter.md`
Melder gibt die Titel aus `regeln/disziplin_kern_titel.txt` als Hinweis aus (UserPromptSubmit; gerufen vom Projekt-Haken in `.claude/settings.json` und vom Codex-Haken `disziplin`). Zwei Einrichter: `codex_haken_einrichten.py` für die Codex-Haken, `claude_haken_einrichten.py` für den Melder-Eintrag in den persönlichen Claude-Einstellungen (beide: Trockenlauf standardmäßig, `--schreiben` nur aus dem Werkzeug-Klon und mit gesetztem `KS_SYSTEM_ORT`).

## 3h. Kommentar-Sperre — `scripts/kommentar_sperre.py` *(#5842 FS-6)*

Zweck: die Kommentar-Sperre von `ks-bau` (`collaborators_only`) rechtzeitig verlängern. Aufruf: `python scripts/kommentar_sperre.py [--ausfuehren] [--json]`. Ohne `--ausfuehren` (Dry-run) nur lesen und berichten; mit `--ausfuehren` eine Sperre mit weniger als 150 Tagen Rest für sechs Monate erneuern und nachlesen. Exit 0: Sperre reicht, wurde erneuert oder würde im Trockenlauf erneuert. Exit 1 mit Grund: ein Schritt scheiterte, oder die Sperre fehlt bzw. ist abgelaufen; dann setzt das Skript sie nicht selbst, zuerst wird Hans gefragt. Steht eine gültige Sperre auf einer anderen Art als `collaborators_only`, endet es ebenso mit Exit 1, egal wie lange sie noch gilt: Es überschreibt nichts, die Meldung nennt die gefundene Art, und zuerst wird Hans gefragt. Nutzt die vorhandene Anmeldung von `gh` (Recht „Administration: write“, [GitHub-Doku](https://docs.github.com/en/rest/interactions/repos)); je `gh`-Aufruf 30 s Zeitgrenze. Die Routine `orte-raeumen` ruft es täglich mit `--ausfuehren` ([11p](scripts/11p_worker_orte_raeumen.md)). Risiko: ein Schreibaufruf an den Repo-Einstellungen, etwa einmal im Monat. **Rollback:** Aufruf in `worker_orte_raeumen.py` entfernen; die Sperre läuft dann von selbst aus. **Tests:** `python -m pytest -q tests/test_kommentar_sperre.py`.

## 4. Git-/Merge-/Lock-Orchestrierung *(SYS-03b = SYS-05b-3, gebaut 2026-06-10)*

Text: `docs/tech/scripts/4_git_merge_lock_orchestrierung_sys_03b_sy.md`

`welle_merge.py` prüft den Vortest vor dem Einreihen; bei `KS_VORTEST=aus` setzt es `ks-notweg` für die Mergify-Regel `notweg`. Beide Regeln (`default` und `notweg`) verlangen zusätzlich den Commit-Status `ks-einordnung` oder eines der Label `weg:schlank` und `ks-burst` (W-FIX-14 E3, #6052); `ks-notweg` allein ersetzt diese Bedingung nicht. `landen` setzt den Status weiter nicht. Das ist der Notweg für `landen`: bei `an` nimmt es ein von Hand gesetztes Label wieder ab; von Hand wirkt das Label nur beim Einreihen von Hand (`@mergifyio queue`). Auch Burst nutzt die Vorprüfung.

Änderungen an den Prüfungen (die `-files ~=`-Muster in `.mergify.yml`) brauchen das Label `ks-pruefweg`; `landen --pruefweg "<Grund>"` setzt es (Einzelheiten: `docs/tech/scripts/11c_ticket_sitzung.md`).

## 5. Hygiene-Checks 2–26 (ohne 4, 7, 9, 14, 15, 16, 23) — `scripts/hygiene_checks.py` *(SYS-05b-1, neu; Checks 7, 9 und 15 entfallen (W-ABBAU-9, W-ABBAU-6); Checks 1 und 16 entfallen (W-ABBAU-5b); Checks 17–19 = SYS-DOCGUARD-01; Check 20 = SYS-NEUTRAL-CHOREO; Check 21 = SYS-NEUTRAL-SKILLS; Check 23 = SYS-DOCFLUSS-VERTRAG-01; Check 24 = SYS-BETRIEBSBELEG-01; Check 25 = SYS-GRAPH-PLANPHASE-01 E5a; Check 26 = SYS-DOCWACHT-01 BW5-5)*

Text: `docs/tech/scripts/5_hygiene_checks.md`

## 6. Doc-Sweep-Engine *(entfernt mit W-ABBAU-4C)*

Text: `docs/tech/scripts/6_doc_sweep_engine_entfernt_mit_w_abbau_4c.md`

## 7. Ledger-Schnitt *(entfernt mit R6, #1980)*

Text: `docs/tech/scripts/7_ledger_schnitt_entfernt_mit_r6_1980.md`

## 8. Gegencheck-Adapter (modellneutral) — `scripts/gegencheck.py` *(W-NEU-WIRING-1, 2026-07-23; loest den Codex-Review-Adapter ab)*

Text: `docs/tech/scripts/8_gegencheck.md`

**Prüf-Unterlagen (#5815)** — `python scripts/pruef_unterlagen.py --prompt-file <Prüftext> --wurzel <Werkstück> --out <Datei>`: derselbe Unterlagen-Bauer wie im Graphen, mit Bau-Berichten nur aus dem Werkstück und dessen Quittungs-Pfaden (`ausgabe`), vollständigem Diff und Commit-Liste; Exit 0 bei Erfolg, sonst lauter Fehler und Exit 1 (Aufruffehler: 2). Schreibt die bezeichnete Ausgabe; am Werkstück schreibt es sonst nur den Wortlaut gelandeter Bau-Runden nach `_runtime/bau_berichte/gelandet_*.md`. Details und Grenzen: `docs/tech/scripts/8_gegencheck.md`, „Prüf-Unterlagen“.

## 8b. Kontra-Station — `scripts/kontra.py` *(W-KONTRA-1 / SYS-KONTRA-01, 2026-08-05)*

Text: `docs/tech/scripts/8b_kontra.md`

## 8e. Verborgene Abschluss-Probe — `scripts/holdout_probe.py`

Text: `docs/tech/scripts/8e_holdout_probe.md`

## 9. Bau-Adapter (modellneutral) — `scripts/build.py` + `scripts/cli_adapter.py` *(W-NEU-ADAPTER-SLIM-1 / W-NEU-WIRING-1)*

Text: `docs/tech/scripts/9_build.md`

`scripts/bau_umfang.py`: `vorher()`/`messen()` beobachten den einzelnen erfolgreichen Bau-Lauf; `nachtragen(..., t0=...)` ergänzt nur dessen Bau-Bericht-Zeile um `umfang`, Erststand im GraphState, ohne Block Leerfall, Fehler nur auf stderr (kein Bau-Tor, keine neue Zustandsdatei).
Append (`build.py`) und Ersetzen (`bau_umfang.nachtragen`) verwenden dieselbe `bericht_sperre()` auf dem vorhandenen Berichtsordner: Windows benannter Kernel-Mutex, POSIX `flock` des Ordners, keine Sperrdatei. Wartewert: ohne Zeitlimit (`WaitForSingleObject(INFINITE)` laut Win32-Dokumentation bzw. `LOCK_EX`); Folge: konkurrierende kurze Datei-Transaktionen warten auf Freigabe, nicht auf eine Stoppuhr. `brief-skelett --touches scripts` schreibt Modulnamen als `scripts/`, damit der vorhandene Block-Leser sie erkennt.

**Ausgabe-Vertrag bei Adapter-Abbruch (#3340):** Im Zweig `adapter_exit != 0`
schreibt `build.py` vor Exit 1 nur beim Grund `still` (`adapter_puls.GRUND_STILL`)
als letzte nicht leere stdout-Zeile ein JSON-Objekt mit `adapter_exit` (int),
`abbruch_grund` (`"still"`), `abbruch_beleg` (str), `cli` und `model`. Bei allen
anderen Gründen (`notbremse`, `kreist`, Anbieter-Fehler, Exit 4/5) schreibt
`build.py` keine JSON-Zeile auf stdout (Vertrag `tests/test_build_pi_a6_beispiele.py`
Beispiel 2: "Fehlerwege bleiben Fehler, keine Erfolgs-JSON-Zeile"). Statuszeilen
der Ausfallzählung (`[befunde] …`, `scripts/build.py:2141`, `scripts/befunde.py:1622`)
können dort stehen; Leser dürfen nur die JSON-Zeile auswerten. Die stderr-Fehlermeldung bleibt unverändert;
Geheimnis-Riegel, Kontingent-Ende (Exit 7), Exit 3 und Erfolgsausgabe bleiben
unverändert.
Der Graph transportiert den Grund als `bau_adapter_abbruch`: nur Exit 1 mit
`still` und einem Commit dieser Runde zählt wie Exit 3 mit Runden-Commit als
Bau-Ergebnis; Test und Audit entscheiden weiter. Fehlender/unlesbarer Grund
oder fehlender Runden-Commit behält die bisherige Fehlerwertung.

## 9b. Anbieter-Handweg stillgelegt (#3360, 2026-12-02)

Text: `docs/tech/scripts/9b_anbieter_handweg_stillgelegt.md`

## 9c. Verteiler-Werkzeug — `scripts/verteiler.py` + `scripts/verteiler_worker.py` *(SYS-RECHNERFREI-01 E1, Teil 1)*

Text: `docs/tech/scripts/9c_verteiler.md`

## 10. Sitzungs-Programm *(entfällt)*

Text: `docs/tech/scripts/10_sitzungs_programm_entfaellt.md`

## 10e. Gedächtnis-Index + Regel-Lookup — `scripts/regeln_index.py` *(SYS-NEUTRAL-REST B3; Verb `lookup` = SYS-SKILL-SKRIPT-01 W3, 2026-08-16)*

Text: `docs/tech/scripts/10e_regeln_index.md`

## 10f. Brief-Preflight-Tore — `scripts/brief_preflight.py` *(W-GH-2a = SYS-GATE-HARD-01 Phase 2; `memory-lookup`/`brief-skelett`/`self-check` = SYS-SKILL-SKRIPT-01 W5b-1a; `cross-grep`/`mockup-check` = W5b-1b, 2026-08-20; verkleinert W-SPERRABRISS-E5, W-ABBAU-3, W-ABBAU-9)*

Text: `docs/tech/scripts/10f_brief_preflight.md`

`brief-skelett --klasse <N> --touches <…>` (oder ENV `TOUCHES`) schreibt den Block „Berührte Dateien“; `self-check` Punkt 23 meldet fehlende/leere Blöcke als `⟳ BEDINGT`, ohne den Exit zu verschärfen.

`self-check` Punkt 22 (BLOCK, Exit 2) prüft seit GL-37 #4261 als weiteres Feld von `TEST_PFLICHT_FELDER` die Auftrags-Pflichtzeile `Rechnerlast/Zeit: <Wert + Quelle + Konsequenz> | entfällt, weil <Grund>` (Präsenz, kein Platzhalter; nur Gruppe „Auftrag“, `bericht_check()` nimmt sie aus). Dieselbe Feldprüfung läuft als Vorflug `_vorflug_rechnerlast_zeit()` in `graph_starter.py starte()` für jeden `--build-task-file`, wenn die Station `bau` läuft (Abbruch über `_fail()`, kein Starter-Override). Regel: `regel_rechnerlast_zeit_pflichtfrage`.

## 10b. Ziel-Verzeichnis am Bau-Adapter — `scripts/cli_adapter.py run` *(SYS-BAUSYSTEM-01 S1-1, 2026-08-15)*

Text: `docs/tech/scripts/10b_cli_adapter.md` (mit den Grenzwerten für strukturierte CLI-Ereignisse)

## 8g. Feld-Vertrag Ausführungsbefunde — `scripts/bench_live_schema.py`

Text: `docs/tech/scripts/8g_bench_live_befunde.md`

## 10d. Ziel-Verzeichnis an Bau und Ablauf-Graph *(SYS-BAUSYSTEM-01 S1-2, 2026-08-15)*

Text: `docs/tech/scripts/10d_ziel_verzeichnis_an_bau_und_ablauf_graph.md`

## 10d-2. Welle-Start über den Graphen — `scripts/graph_starter.py` *(Eintrag neu 2026-10-24)*

Start-Angaben: Ohne `--plan-auftrag` ist `--plan-modell MODELL|keins` bei Kontra, Treue oder Plan-Gegencheck im Teil (auch Voll-Lauf) Pflicht; `keins` braucht `--plan-modell-grund "Wortlaut"`, der in der Lauf-Zeile erscheint. Mit Plan-Auftrag ist eine zusätzliche Modell-Angabe nur bei Gleichheit mit dem Schreib-Modell erlaubt; ein Grund ohne `keins` wird abgewiesen.

Text: `docs/tech/scripts/10d_2_graph_starter.md`

## 10c-3. Projekt einrichten — `scripts/projekt_einrichten.py` *(SYS-ZIELBILD-01 W-FREMDKOPIE-3, 2026-11-01)*

Text: `docs/tech/scripts/10c_3_projekt_einrichten.md`

## 10c-4. Papier-Umzug — `scripts/papier_umzug.py` *(SYS-SCHLANK-01 E3b, Ticket #1397, neu 2026-11-08)*

Text: `docs/tech/scripts/10c_4_papier_umzug.md`

## 11. Wurzel-Auflöser — `scripts/wurzeln.py` *(SYS-BAUSYSTEM-01 S0-2, neu 2026-08-15)*

Text: `docs/tech/scripts/11_wurzeln.md`

Seit W-KSBAU-2 (#3544): `python scripts/wurzeln.py` zeigt fünf `[wurzeln]`-Zeilen (neu `papier_root`) und fünf `[ort]`-Zeilen; neue Schalter `--papier-root`, `--system-ort` (`KS_SYSTEM_ORT`). Vertrag: `docs/referenz/REFERENZ_Wurzel-Vertrag.md` §7.

## 11b. Weg-Leser und Ticket-Erkennung — `scripts/set_schalter.py` *(Weg-Schalter je Set abgebaut, SYS-SCHLANK-01 L7; Graph-Schalter abgebaut, W-ABBAU-11)*

Text: `docs/tech/scripts/11b_set_schalter.md`

## 11c. Ticket-Sitzung — `scripts/ticket_sitzung.py` *(SYS-SCHLANK-01 W3, E3.2, neu 2026-10-20)*

Text: `docs/tech/scripts/11c_ticket_sitzung.md`

`landen` fährt im Bau-System keinen lokalen Vortest oder Kern-Test mehr; Fremd-Projekte behalten ihren lokalen Testlauf. Das Rot-Tor (Abschnitt „Rot-Tor und Verschiebungs-Erkennung“, `scripts/rot_tor.py`) läuft weiter in `landen` nach dem Rebase und vor dem PR (Exit 2 oder 3 halten an), nicht in `--nur-pruefen`; nach `LANDED` startet `landen` den Praxis-Lauf (Abschnitt „Orca-Ticket und Praxis-Lauf“).

In ks-bau läuft der PR-Workflow `.github/workflows/ks-vortest.yml` an jedem Antrag aus diesem Repo (nicht im Prüfzweig der Warteschlange, nicht für Forks), auf GitHub-Rechnern; eigene Rechner nur, solange die Repo-Variable `KS_RUNNER_VORTEST` oder `KS_RUNNER` gesetzt ist. Eine Weg-Wahl über `ci_testweg.py` gibt es hier nicht. Er führt eine **Prüfreihe** aus: `python -m pre_commit run --hook-stage manual --from-ref origin/main --to-ref <Kopf-SHA> -v` (Hooks `vortest-*`, ruff/Großdatei, bandit B602 und die anlassgebundenen Paket-/Typprüfungen in `.pre-commit-config.yaml`, Kleber `scripts/vortest_hook.py`; Summe der Prüfschritte ohne Auslöser höchstens rund eine Minute; Kern-Test und Testlisten-Vergleich laufen nur bei Auslöser, dann darüber und in `vortest_zeiten.py` gesondert ausgewiesen). Die Prüfreihe besteht, auch im Job `ks-gate`, aus zwei Aufrufen mit den Listen `KS_WEICH`/`KS_HART`: weich sind neun Haken (`ruff-erweitert`, `bandit`, `osv-scanner`, `typ-tor`, `vortest-schwer`, `vortest-fenster`, `check-added-large-files`, `vortest-testlisten`, `vortest-testliste`), die nur melden; hart sind alle übrigen, die das Ergebnis bestimmen. Der zusätzliche Schritt `Fenster-Pruefung` in `ks-gate` meldet Funde (Exit 1) und Ausfälle (Exit 3) als Warnung und läuft mit Exit 0 weiter; alle anderen Exit-Codes bleiben unverändert. `vortest-testlisten` und `vortest-testliste` melden auch Funde, ohne anzuhalten. Ihre Rückgabecodes bleiben unverändert; nur Ausfall-Code 3 wird wie bisher Exit 0. Beim Testlisten-Vergleich warnen auch leere Listen nach erfolgreichem Sammeln, ungültige Node-IDs und unerwartete `git log`-Satzformen (Exit 2, `::warning::`); pytest-Exit 5 beim Sammeln bleibt ein Fund (leere Liste, Hook-Exit 1, `::warning::`), selbst neben einem Sammel-Fehler der anderen Seite. Andere Sammel-Fehler warnen weiter. Die Repo-Variable `KS_VORTEST` schaltet den Lauf nicht: sie wirkt nur auf `landen` (fehlt sie oder ist sie `aus`, setzt es das Label `ks-notweg`, und die Warteschlange verlangt dann keinen grünen Vortest; auch `notweg` verlangt aber `ks-einordnung` oder eines der Label `weg:schlank` und `ks-burst`, wie `default`; ein von Hand gesetztes Label nimmt `landen` bei `an` wieder ab, es wirkt nur beim Einreihen von Hand mit `@mergifyio queue`). Auf GitHub-Rechnern stellt der Workflow das venv-Python über `GITHUB_PATH` voran und prüft es (PyYAML); pip- und pre-commit-Zwischenspeicher füllt `.github/workflows/ks-cache-main.yml` auf `main` (Messung Lauf 52275774747: ohne Speicher 3 min 58 s, mit Speicher 2 min 28 s, je ein Lauf). `python scripts/vortest_zeiten.py summe --log <datei>` rechnet die Sekunden je Prüfung zusammen (Job-Zusammenfassung), `python scripts/vortest_zeiten.py zeiten --laeufe 20` wertet die letzten Läufe über die Jobs-Schnittstelle aus; `python scripts/befunde_schutz.py --ohne-tests ...` ist die Befund-Schutz-Fassung der Reihe.

`scripts/pruef_sammlung.py` hält bewiesene Funde und Ausfälle der vier Papier-Prüfer bis zur äußeren Entscheidung fest, auch wenn Diagnose oder Ausgabe abstürzt (#6065).

**Papier-Prüfer für andere Bäume (E1):** `python scripts/vortest_hook.py <Prüfung> --baum <Ordner>` gilt nur für `docwacht`, `papier-check`, `kernanker`, `befund-schutz`, `secret`, `schrumpf`, `gitleaks`. Git und Kindprozesse prüfen den gewählten Baum; Programme, Testdateien und Import-Pfade bleiben im eigenen Programm-Baum (Python `-P`). „Prüf-Programm“ zeigt deren Herkunft, bei Docwacht das geladene `__file__`. `kernanker` braucht keinen Bereich, ist aber ohne `--baum` ein Aufruffehler. `befund-schutz --mit-tests` ist nur mit `--baum` erlaubt. Alle Kleber-Ausfälle mit `--baum` enden mit 1. Kindcode 3 von `docwacht`, `papier-check`, `kernanker` und `befund-schutz` wird mit und ohne `--baum` zu Exit 0 mit Warnung und allen Ausgabezeilen in der Job-Zusammenfassung. Nur bei Docwacht wird zusätzlich Code 4 (R6/R7/R8 gemeldet) warnend zu 0; Fundcode 2 bleibt hart. Nicht-UTF-8-Prüfdateien sind bei `papier_check --gate`/`--kernanker` und `befunde.py check` Fund 2 mit Datei und Ausweg „als UTF-8 speichern“; System-Lesefehler (`OSError`) und nicht dekodierbare `--files-from`-Listen bleiben Ausfall 3. Docwacht bleibt dabei unverändert. Alle anderen Kindcodes und die Secret-Budget-Ausnahme Code 3 → 0 bleiben unverändert. Befund-Test-Rot sowie Start-/Sammelfehler bleiben hart, auch nach ausgefallener Form-Prüfung. Befund-Schutz kann auch direkt `--repo <Ordner>` erhalten (§12a), Docs-Erkennung `--mit-archiv` (§15b). `--baum` und dieses `--repo` verlangen eine nichtleere Git-Wurzel (aufgelöster Pfad, unter Windows ohne Groß-/Kleinschreibung); Aufruffehler enden mit 1. Git-Umgebungsvariablen werden über die gemeinsame Bereinigung in `wurzeln` entfernt, `PYTEST_ADDOPTS` und `PYTEST_PLUGINS` nicht an Kinder vererbt. Bei `gitleaks --baum` wird der Programmpfad vor dem Start absolut aufgelöst; ein Programm innerhalb des geprüften Baums ist ein Fehler (Exit 1). Tests: `tests/test_papier_pruefung_von_aussen.py`.

#5578 nimmt schnelle Bestands-Tests über `vortest-bestand` auf. In ks-bau ruft `ks-vortest.yml` die Vortest-Reihe an jedem Antrag aus diesem Repo auf. Von Hand: `PRE_COMMIT_FROM_REF` und `PRE_COMMIT_TO_REF` setzen, dann `python -X utf8 scripts/vortest_hook.py bestand`. Die zwei dateiweisen Suchen `finde_benutzerpfade(wurzel, dateien=None)` und `nicht_utf8_dateien(root, dateien=None)` erhalten im Hook nur A/C/M/R aus merge-base..Kopf (bei Kopie/Umbenennung den neuen Namen, `core.quotePath=false`). Dieselben Funktionen und Auswahlregeln prüfen mit `None` weiterhin den ganzen Bestand in der Warteschlange; die begrenzte UTF-8-Suche läuft nicht durch den ganzen Baum. Unveränderte Altlasten oder durch geänderte Suchfunktionen neu auffällige alte Dateien fängt erst die Warteschlange. Funde werden ausgegeben, danach läuft immer der markierte pytest-Teil; jeder rote Teil macht den Hook rot, Git-Fehler sind `HookFehler`.

Die Bestands-Auswahl verwendet `@pytest.mark.bestand` am Test (`pytest.ini`) innerhalb der Dateien aus `testgate_klassen.bau_auswahl(repo)`: gültige Datei-Zeilen der Ausnahme-Liste laufen auch hier nicht. `bau_auswahl` liest nur Listen und Dateinamen, keine Testinhalte; erst der Kleber sucht in den ausgewählten Dateien nach `mark.bestand` und startet genau einen seriellen pytest-Lauf mit `-m bestand -q -p no:cacheprovider --durations=15`, ohne Sammeln der ganzen Reihe. `ListenFehler`, keine markierte Datei oder pytest Exit 5 wird laut rot; rote Tests zeigen Testname und Fundstelle. Test-Zeilen einzelner Tests behandelt weiterhin `tests/conftest.py` als xfail. Die beiden Vollbestands-Tests für Benutzerpfade/UTF-8 und der Markenform-Test laufen ohne diese Marke unverändert in der Warteschlange. Aufnahme: nur den Dateibestand absuchen, Marke setzen und den echten Hook seriell messen. Gemessen in kalter-stern (22 markierte Tests), Lauf 51706816060 auf eigenem Runner bei 58 % Last: Hook 22,06 s, ganze Reihe 52,85 s. In ks-bau (11 markierte Tests) dauerte der Hook am 2026-12-28 lokal 16,8 s einschließlich Start (davon pytest 9,6 s); auf GitHub-Rechnern (Lauf 52275774747) dauerten die Prüfschritte der ganzen Reihe 8,2 und 14,7 s; mit `vortest-bestand` (Lauf 52280041075) 21,11 s, davon der Bestands-Haken 10,89 s. Mit dem zwölften Bestands-Test (Zähler-Stand, `test_wksbau6_b7_u3.py`, einzeln 1,0 s) lokal unter 75 bis 90 % Last: Hook vorher 35 und 21 s, nachher 24 und 21 s. Grenze 60 s (Hans 2026-11-24); ein neuer Bestands-Test muss das einhalten. `vortest_zeiten.lies_pruefungen()` ordnet auch durch Beobachter-Zeilen getrennte Ergebnisse und Dauern ihrem eigenen Schritt zu. Kein Laufzeit-Tor; Kern-Test und Testlisten-Vergleich bleiben benannte Ausnahmen; Warteschlange vollständig und unverändert.

Typprüfung: Hook `typ-tor` prüft die zwei Kernskripte bei Änderungen an `scripts/{gegencheck,ticket_sitzung,typ_tor,start_hilfe}.py`, `config/typ_altfehler.txt` oder `.pre-commit-config.yaml`. Fehlender Kleber oder fehlende Liste werden zusätzlich vom stets laufenden Hook-Vertragstest erkannt; eine leere Liste ist gültig. Aufruf im Ticket-Ordner: `python -m pre_commit run typ-tor --hook-stage manual --files scripts/gegencheck.py`. Neue Fehler: beheben. Nur behobene Altfehler: denselben Aufruf mit `KS_TYP_NACHZIEHEN=1` davor (Git Bash); er entfernt nur Behobenes, neue Einträge brechen ohne Listenänderung ab. Nach einer Versions-Hebung erlaubt `KS_TYP_NACHZIEHEN=alles` ausdrücklich neue Einträge und nennt jede Aufnahme. Der Nachzug vergleicht eine Temp-Liste und ersetzt erst danach atomar; andere Werte sind Aufruf-Fehler, in CI/PR ist jeder Nachzug gesperrt. Fehlende mypy-Schlusszeile und Werkzeugfehler sind im Handaufruf rot; im PR meldet der weiche Schritt sie als Warnung, ohne anzuhalten. Liste nachgezogen: pre-commit zeigt hier „Failed“, weil sich die Datei geändert hat; jetzt ohne Variable erneut laufen lassen.

Bibliotheks-Lücken: Hook `osv-scanner` prüft alle fünf `requirements*.txt` der Wurzel mit `--no-resolve` auf bekannte Lücken, nur wenn eine Paketliste oder `osv-scanner.toml` geändert wurde (Stufe `manual` im Vortest). Bei Rot: Paket heben oder in `osv-scanner.toml` eine Ausnahme mit Grund, Eintragsdatum und Ablauf (höchstens 90 Tage) begründen; Werkzeug-/Netzfehler bleiben im Handaufruf rot; im PR meldet der weiche Schritt sie als Warnung, ohne anzuhalten. Handaufruf: `python -m pre_commit run osv-scanner --hook-stage manual --files requirements-ci-hosted.txt`. Unveränderten Bestand prüft weiter der Wochen-Worker `pakete` mit pip-audit. Wert: 8 s je Lauf, einmalig 203 s Einrichtung je Rechner ohne Go | Quelle: Hook-Probe 2026-12-21 (#3639) | Folge: nur bei Paket-/Ausnahme-Liste, 60-s-Grenze im Regelfall; keine eigene Stoppuhr.

pre-commit verwaltet die exakt gepinnte Umgebung des Typ-Tors; Paketliste und Runner-venv bleiben für dieses unverändert. mypy läuft aus `scripts/`, folgt Importen still, ignoriert fehlende Imports und prüft für Python 3.12/win32; UTF-8 und Fenster-Schutz gelten für Kindprozesse. Cache: System-Temp unter `ks-typ-tor`, nach Worktree-Pfad gehasht. Grenze: nur zwei Skripte, reine Änderungen an anderen Importen lösen nichts aus. Wert: 2,7 s kalt / 0,4 s warm | Quelle: Messung 2026-12-21 auf `b16a7686ec` | Folge: tragbar unter der 60-s-PR-Grenze, keine eigene Stoppuhr.

Kern-Test: Hook `vortest-kerntest` (`files: ^AGENTS\.md$`, ohne `always_run`) startet `tests/test_kernumbau_beispiele.py` nur, wenn `AGENTS.md` im Bereich geändert ist (Hans 2026-11-25; Laufzeit 12 s, Auslöser 25 von 346 PRs), sonst „Skipped“.

Testlisten-Vergleich: Hook `vortest-testliste` (`always_run`, Vorfilter `ci_testliste_vergleich.testliste_verdacht`) vergleicht die Testlisten von Basis und Kopf samt `Test-entfernt:`-Trailern nur, wenn der PR Tests entfernt oder umbenennt (sonst „übersprungen“, 0,4 s); mit Verdacht 63–155 s (155 s im kalten Erstlauf; Klon-Messung 2026-11-25). Merge-Basis-, Vorfilter-, Wegwerf-Baum- und Sammel-Ausfälle sowie Vergleichs-Code 3 warnen als `::warning::` und in der Job-Zusammenfassung, ohne anzuhalten. Stehen beim Vergleich schon fehlende IDs fest, nennt das Log jede ID; die Warnung nennt ihre Zahl und dass die Abmeldung nicht geprüft ist. Ungültige UTF-8-Bytes aus dem Sammeln werden ersetzt; nur ein Datei-Lesefehler (`OSError`) ist ein Listen-Ausfall. Leere Listen nach erfolgreichem Sammeln, ungültige Node-IDs und unerwartete `git log`-Satzformen bleiben Eingabe-Fehler (Code 2, `::warning::`). Auch pytest-Exit 5 beim Sammeln meldet eine leere Liste (Hook-Exit 1, `::warning::`), selbst wenn die andere Seite mit einem Sammel-Fehler endet. Funde, fehlende Umgebung, nicht bildbare Auswahl und Import-/sonstige Laufzeitfehler behalten ihre Codes; der weiche Schritt meldet sie ohne Halt. `testgate_klassen.py auswahl` bleibt unverändert hart. Bei Funden steht genau eine `::warning::`-Annotation mit Anzahl und den ersten drei fehlenden Namen; alle fehlenden IDs, ungültigen Abmelde-Zeilen und Kopier-Zeilen stehen vollständig im Log und in `GITHUB_STEP_SUMMARY`, ebenso Eingabe-Fehler wie „Testliste leer“. Bei `vortest-testlisten` Code 2 übernimmt der Kleber die vollständige `check`-Ausgabe in die Job-Zusammenfassung und meldet eine Annotation mit Befundzahl. Details und Kopier-Zeilen bleiben in Log und Zusammenfassung unverändert UTF-8; nur die Annotation ist ASCII. Summary-Details stehen wörtlich in einem Codeblock, dessen Backtick-Zaun länger als jede Backtick-Folge im Inhalt ist. Fehlende oder nicht beschreibbare Zusammenfassung ändert keinen Rückgabecode.

Von Hand: in einem Wegwerf-Ordner `git reset --soft <Basis>`, dann der obige Befehl mit `--to-ref <Kopf-SHA>` (Schrumpf-Prüfung, Fenster-Verbot und Secret-Datei-Schutz lesen den Index; der Kleber bricht sonst mit Exit 1 ab). `landen --nur-pruefen` startet diese Prüfer nicht.

Schließen-Gegenprobe (#5107): `ticket_sitzung.py luecke <nr>` liest nur und nennt Anker, ungeklärte Kommentare (URL) und `Geklärt:`-/`Erledigt:`-Vorlagen; `nachzug.py` schreibt bei FERTIG den Auto-Stand. `PRAXIS-LAUF GRUEN commit=…` wird dabei nicht gegen den gelandeten Commit geprüft (harmlos: GRUEN öffnet nichts, es fällt nur als Träger weg).

## 11c-2. Messweg der Ziel-Karte — `scripts/schlank_messung.py` *(SYS-SCHLANK-01 E4.2, neu 2026-10-22)*

Text: `docs/tech/scripts/11c_2_schlank_messung.md`

## 11c-3. Board-Abgleich — `scripts/board_abgleich.py` *(W-TS-10 / Ticket #970, neu 2026-11-01)*

Text: `docs/tech/scripts/11c_3_board_abgleich.md`

## 11c-4. Nachzug von main (Chef und Mini) — `scripts/nachzug.py` *(SYS-NACHZUG-02, 2026-11-17)*

Text: `docs/tech/scripts/11c_4_nachzug.md`

Beiblatt 11c-4b (Link für Hans, `scripts/link_fuer_hans.py`, SYS-RECHNERVERBUND-01 RV-10, Z7, #4930, neu 2026-12-18): Datei `11c_4b_link_fuer_hans.md` im selben Ordner. Der Index ist eingefroren (`tests/test_t2304_w2_beispiele_werkstatt.py`), darum keine eigene `##`-Überschrift.

## 11c-5. Tempo-Ableitung — `scripts/tempo_ableitung.py` *(SYS-ZEITGEFUEHL-01 W-ZG-1 / Ticket #1556, neu 2026-11-08)*

Text: `docs/tech/scripts/11c_5_tempo_ableitung.md`

## 11c-6. Neutaktung der Parks — `scripts/park_neutaktung.py` *(SYS-ZEITGEFUEHL-01 W-ZG-3 / Ticket #1558, Einmal-Werkzeug, neu 2026-11-10)*

Text: `docs/tech/scripts/11c_6_park_neutaktung.md`

## 11c-7. Halte-Tafel — `scripts/halte_tafel.py` *(SYS-HALTE-TAFEL-01 W-HT-2 / Ticket #1866, neu 2026-11-13)*

Text: `docs/tech/scripts/11c_7_halte_tafel.md`

E1 #5574: `handgriff --ticket <nr> --handgriff "<Aufgabe>" --vorbereitet "<Stand>" --warum "<Grund>"` verlangt genau einen Nachweis: `--versuch "<Befehl>" --fehler "<Meldung wörtlich>"` oder `--fester-halt <loeschung|nachricht|zugang|geld|geraet|urteil>`. Sperrt die Rechteprüfung der Sitzung, erst im Chat mit Befehl und Wirkung fragen und nach Hans' Ja selbst ausführen; bleibt die Sperre, `--nach-ja "<Hans' Wort>"` ergänzen. Installation/Download und fester Halt werden getrennt. Keine neuen Prozesse oder Laufzeitgrenzen; reine Argument-Prüfung.

## 11d. Testgate-Schalter *(entfernt mit W-TESTGATE-LOKAL-ABBAU-1, 2026-10-30)*

Text: `docs/tech/scripts/11d_testgate_schalter_entfernt_mit_w_testgat.md`

## 11e. Bauplan-Wächter: Halt und Notausgang — `scripts/docwacht_bauplan_waechter.py` *(SYS-DOCWACHT-01 BW-5, W-DOCWACHT-BW5-BAU-1, 2026-10-24)*

Text: `docs/tech/scripts/11e_docwacht_bauplan_waechter.md`

## 11f. Kontext-Schwellen und Sitzungs-Kennung — `scripts/kontext_fuellstand.py --schwellen` *(Halt 7 des Kerns; W-RG-9)*

Text: `docs/tech/scripts/11f_kontext_fuellstand.md`

## 11g0. Programm-Inventar und Neuerungen — W10-E4 (#1858)

Text: `docs/tech/scripts/11g0_programm_inventar_und_neuerungen.md`

## 11g. Worker-Routine Aufräumen — `scripts/worker_aufraeumen.py` *(SYS-WORKER-01 W1-E2, #1840, neu 2026-11-13)*

Text: `docs/tech/scripts/11g_worker_aufraeumen.md` — archiviert (E7.11d), #2678: `_archive/scripts/worker_aufraeumen.py` (Stand vor dem Archivieren; Routine in `docs/worker/zeitplan.json` abgeschaltet)

## 11h. Worker-Starter — `scripts/worker_start.py` *(SYS-WORKER-01 W1, #1840, neu 2026-11-13)*

Text: `docs/tech/scripts/11h_worker_start.md` — darin Abschnitt 11h-3: Orca-Bot-Wecker `scripts/worker_automationen.py` (#3028)

## 11m. Worker-Routine Vorschläge — `scripts/worker_vorschlaege.py` *(SYS-WORKER-01 W2-E2, #1845, neu 2026-11-15)*

Text: `docs/tech/scripts/11m_worker_vorschlaege.md`

## 11i. Worker-Routine PR-Tag — `scripts/worker_pr_tag.py` *(SYS-WORKER-01 W4, #1899, neu 2026-11-14)*

Text: `docs/tech/scripts/11i_worker_pr_tag.md`

## 11j. Worker-Routine Systemzustand — `scripts/worker_systemzustand.py` *(SYS-WORKER-01 W6-E1, #1901, neu 2026-11-14)*

Text: `docs/tech/scripts/11j_worker_systemzustand.md`

## 11k. Worker-Routine Toter Code — `scripts/worker_deadcode.py` *(SYS-WORKER-01 W9, #1904, neu 2026-11-14)*

Text: `docs/tech/scripts/11k_worker_deadcode.md`

## 11l. Worker-Routine Wackler — `scripts/worker_wackler.py` *(SYS-WORKER-01 W3, #1898, neu 2026-11-14)*

Text: `docs/tech/scripts/11l_worker_wackler.md`

W13 (#2807): additive Tabellen `wackler_lauf`, `wackler_test`, `wackler_fix` in `worker.sqlite` (Schema bleibt 2) und Tafel-Befehl `python scripts/worker_tafel.py fall-fix <test> <commit>` (Fix-Zeitpunkt für die Nachmessung); Einzelheiten im Text oben.

## 11m. Worker-Routine Pakete — `scripts/worker_pakete.py` *(SYS-WORKER-01 W5-E1, #1900, neu 2026-11-15)*

Text: `docs/tech/scripts/11m_worker_pakete.md`

## 11n. Worker-Newsfeed Schritt 0 — `scripts/worker_newsfeed.py` *(SYS-WORKER-01 W7-E2, #1902)*

Text: `docs/tech/scripts/11n_worker_newsfeed.md`

## 11o. Worker-Routine Regeln — `scripts/worker_regeln.py` *(SYS-WORKER-01 W8, #1903, neu 2026-11-15)*

Text: `docs/tech/scripts/11o_worker_regeln.md`

W14 (#2974): getrennte Paar-Prüfung (gleiche erste Lage ∪ zwei gemeinsame Pfade), Auftrag `docs/worker/regeln-paare.md`; Programm-Rangfolge Kern/Bindung vor Modell-Rangfolge, auch bei wiederholten Modell-Stufen 1/2 bleibt der belegte Widerspruch erhalten. Offene Paar-Fälle vor allen Modell-Aufrufen einmal nur lesend laden; Lesefehler beendet den Lauf vor der Modell-Arbeit. Ungültige Paar-Antworten nur als Abdeckungszahl, keine Warnliste je Paar. Einzel-Auftrag und Starter-Vertrag bleiben getrennt; keine automatische Schließung.

## 12. Befund-Akten-Werkzeug — `scripts/befunde.py` *(SYS-BEFUNDAKTEN-01; `loesen`/`archiv --geloest` = W4-Rest, 2026-08-28)*

Text: `docs/tech/scripts/12_befunde.md`

## 12a. Befund-Schutz der schnellen Text-Spur — `scripts/befunde_schutz.py` *(SYS-MERGE-RUND-01 W1 E1, #2304, neu 2026-11-16)*

Text: `docs/tech/scripts/12a_befunde_schutz.md`

## 12b. Prüfreihe 2 — Mess-Läufer, Abdichtung und lokaler Server — `scripts/bench/gobias/gobias_messung.py` + `scripts/bench/pruefreihe2/lokal_server_start.ps1` *(W-PR2-ABDICHTUNG-AGLEICH-1 E4–E5, 2026-10-30)*

Text: `docs/tech/scripts/12b_gobias_messung.md`

## 12c. Tempo-Messreihe lokale Modelle — `scripts/bench/tempo_1169/tempo_lauf.py` *(Ticket #1169, 2026-11-04)*

Text: `docs/tech/scripts/12c_tempo_lauf.md`

## 13. Kontext-Füllstand — `scripts/kontext_fuellstand.py` *(W-KONTEXT-MESSWEG-1, neu 2026-10-22)*

Text: `docs/tech/scripts/13_kontext_fuellstand.md`

## 14. Bewertung der Spuren — `scripts/langfuse_bewertung.py` *(W-LANGFUSE-BEWERTUNG-1 E1, neu 2026-10-26)*

Text: `docs/tech/scripts/14_langfuse_bewertung.md`

## 15. CI-Skripte des GitHub-Testlaufs — `ci_teststufe.py` · `ci_nur_docs.py` · `ci_testliste_vergleich.py` · `ci_tests_vergessen.py` *(SYS-SCHLANK-01 W3b E3b.3a / E3b.4b / E3b.4d)*

Text: `docs/tech/scripts/15_ci_skripte_des_github_testlaufs.md`

`scripts/runner_zustand.py ist|abgleich` (#3127 E5): Runner-Metadaten und Soll-Abgleich,
nur meldend, Exit immer 0; Aufrufe, Grenzen und Rückweg in §15g der Detail-Datei.

## 16.2 Geplante Aufgaben umstellen — `scripts/aufgaben_umstellen.py` *(SYS-WORKER-01 #5849, E1)*

Text: `docs/tech/scripts/16_2_aufgaben_umstellen.md`

## 16.3 Sammel-Dienst abgleichen — `scripts/otel_collector.py abgleichen` *(SYS-WORKER-01 #5849, E2)*

Text: `docs/tech/scripts/16_3_sammel_dienst_abgleichen.md`

## Wartezeit-Zählung — `scripts/zu_hans.py` *(SYS-REVIEWBOT-01 B1, #4978)*

`python scripts/zu_hans.py --stunden [--seit ISO] [--bericht DATEI.jsonl]` zählt nur lesend Wartestunden je ISO-Woche (Europe/Berlin) und Grund (`zielkarte|admin|sonst`, Zuordnung `STUNDEN_ZUORDNUNG` in `scripts/zu_hans_zaehlung.py`) als JSONL (`{"woche","grund","stunden","faelle","offen"}`; offene Halte zählen bis zum Zählzeitpunkt und stehen unter `offen`); jede Abfrage-Obergrenze endet sichtbar als `unvollstaendig` mit Exit 2, nie still gekürzt.

## Review-Bot — `scripts/review_antrag.py` · `scripts/review_lage.py` *(SYS-REVIEWBOT-01 B3, #4980)*

**Zweck:** Antragsweg und Bot-Seite des Review-Bots (Bauplan `docs/vorhaben/bau-system/4928-sys-reviewbot-01/BAUPLAN_SYS-REVIEWBOT-01.md`, S1–S6, E1–E3, E9). Nur Stdlib; `review_lage.py` importiert `review_antrag.py` aus demselben Ordner (B4 installiert beide nach `bot\`). **Installation:** beide Skripte laden `absender_vormerkung.py` (Marke `sitzungsmarke`) und `review_antrag.py` zusätzlich `herzschlag.py` (Marken-Abtrennung); B4 kopiert `absender_vormerkung.py` und `herzschlag.py` mit nach `bot\`. Rolle: `docs/worker/bots/ks-review.SOUL.md`. Ohne Eintrag in `zeitplan.json`.

**Wurzel:** `C:\ProgramData\KS-Freigabe\`; übersteuerbar nur über die Umgebungsvariable `KS_FREIGABE_WURZEL` (Tests: `tmp_path`). Kein anderer Ersatzort.

**`python scripts/review_antrag.py`** (Sitzungsseite)
- `einreichen --ticket N --art zielkarte|admin --kennung <[a-z0-9-]+> --gegenstand <Satz>` plus bei `zielkarte` `--karte <Kommentar-Link|Ticket-Link|Text>` (kein lokaler Pfad), bei `admin` `--klasse --skript <lokale .ps1> [--abhaengigkeit <Datei>]… --begruendung --rueckgaengig`. Prüft die Form lokal vor jedem gh-Aufruf, rechnet die Hashes selbst, legt `eingang\<N>-<kennung>\` an (besteht er schon: Fehler, kein Überschreiben), postet den Kommentar `## Antrag an Review-Bot` mit Sitzungsmarke und setzt danach das Label `antrag-an-bot` (das Label muss im Repo existieren). Scheitert der Kommentar, wird der eben angelegte Ordner wieder entfernt; scheitert nur das Label, bleibt der Eingang (der Kommentar steht) und der Fehler nennt es. Exit 0 · 1 gh-Fehler · 2 formwidrig (Fehlerliste auf stderr).
- `offen`: Anträge ohne Spur des Bots zur selben Antrag-Id. „Erledigt“ ist ein Antrag nur mit der Datei `stempel\entscheide\<id>.json` (`antrag_id`, `urteil`, `grund`, `zeit`, `kommentar_url`), die nur der Arbeiter schreibt; ein `## Bot-Entscheid`-Kommentar allein zählt nie (auch ein Sitzungs-Kommentar mit diesem Kopf nicht). Bei `freigegeben` gehört die Beleg-Datei `abnahmen\<id>.json`/`freigaben\<id>.json` dazu, oder `verbraucht\<id>.json` (vom Wrapper verschoben: ausgeführt oder endgültig abgelehnt; `<id>.abgelehnt.*.json` zählt nicht); fehlt sie, bleibt der Antrag offen und wird im nächsten Lauf neu entschieden (eine gh-Abfrage: Issues mit Label samt Kommentaren, `--limit 100`, ⚠ BAUCH; ab 100 Kommentaren je Ticket eine vollständige Einzel-Abfrage dazu). Ein Antrag ohne gültige Id bekommt die abgeleitete Id `<ticket>-kommentar-<nr>`.

**`python scripts/review_lage.py`** (Bot-Seite, Konto `ks-review`)

**Direktstart-Riegel (W-MW-4f):** `scripts/cli_adapter.py run --cli C --model M --prompt-file F --lauf-rolle helfer` prüft die lokale Modellkarte vor Transport und Modellstart. Fehlende Freigabe oder unlesbare Karte endet mit Exit `2` und benannter Rolle, Modell und freigegebenen Modellen (bei Lese-Ausfall nicht bestimmbar). Ohne `--lauf-rolle` wird als `bauer` geprüft, mit `--helfer-lauf` als `helfer`. `--freigabe-ausnahme "Grund"` braucht nicht-leeren Text, wird laut gemeldet und mit der Spur transportiert; eine Prüf-Rolle öffnet sie nie. `build.py --bau-freigabe-override` reicht seinen Text durch. Ausnahme und Wahl-Grund zählen im Verteiler nicht zur Identität eines Adapter-Aufrufs. `KS_FAKE_CLI` fährt keinen echten Modellstart und nimmt diesen Riegel aus.

**Modell und Grund (W-MW-4, 4e):** `claude_lauf()` übergibt das feste `REVIEW_MODELL = "claude-sonnet-5-6"` als `--model`; Zweck und Abdruck stehen in Tabelle C der Modellkarte. Keine Wahl und keine neuen Importe in der installierten Vier-Dateien-Kopie. Ein Gleichheitstest hält das Modell gleich mit `waehle("pruefer", dauerhaft=True)`, auf Claude beschränkt, mit festen Karten-Kandidaten; den Grund vergleicht er gegen die feste Form aus `modellkarte.wahl_grund()` mit Zweck „Review-Bot“. `modell_urteil().fragen()` schreibt vor jedem Aufruf (auch nach Kontowechsel) über `tor_log()` eine Zeile „Modell-Aufruf“ samt `WAHL_GRUND` nach `stempel/tor.log`: `Wahl pruefer: claude/claude-sonnet-5-6 · Konto claude:anthropic · Denkstufe Vorgabe · weil Review-Bot, Platz 1 von 1, 0 übersprungen (keine)`. Das bleibt beim abgekoppelten Arbeiter sichtbar, dessen stdout/stderr auf DEVNULL liegen; `--probe` zeigt den Grund zusätzlich auf der Konsole. Die installierte Kopie übernimmt die Änderung erst nach erneutem Einrichten durch Hans; das ist kein Schritt dieses Baus.
- ohne Befehl = **Tor** (ohne Modell, im Takt): Schalter nicht sicher `an` → Ende ohne gh und Modell; „Läuft ein Arbeiter?“ = ein nicht-blockierender Sperrversuch auf `stempel\arbeiter.lock` (sofort wieder freigegeben; nicht prüfbar → Exit 1, kein Wecken). Ist die Sperre gehalten, liest das Tor PID, Startzeit und Zeit aus `stempel\lebenszeichen.json`: frisches Lebenszeichen → Ende („Arbeiter läuft“); Lebenszeichen unlesbar oder PID nicht lebend → Zeile in `tor.log`, nichts getan (Exit 1); Lebenszeichen älter als die Schwelle → Zeile „Arbeiter hängt“, Arbeiter-Baum beendet (`taskkill /PID <pid> /T /F`), der nächste Takt bearbeitet neu. Ist die Sperre frei: eine gh-Abfrage (je Ticket ab 100 Kommentaren eine weitere), bei offenem Antrag `review_lage.py arbeiter` abgekoppelt starten (Zeile „Arbeiter gestartet“). **Überlappungsschutz** ist die Betriebssystem-Dateisperre (Windows `msvcrt.locking` nicht-blockierend, sonst `fcntl.flock`), die der Arbeiter für seine ganze Laufzeit hält; bekommt er sie nicht (zweites Tor, zweiter Arbeiter), endet er sofort ohne Arbeit (Zeile „Arbeiter endet sofort“). Die Sperre endet mit dem Prozess; es gibt keine Räum-Logik für verwaiste Sperren. gh-Fehler weckt nie (Zeile „gh-Fehler“). Schwelle `--schwelle-min`, **Wert 30 Minuten · Quelle: Messung 2027-01-01 (1622 Abstände zwischen zwei Zeilen in `tor.log` bei Fehlläufen: Median 6 s, 99 % unter 64 s, längster 274 s; Probe (e) 4,5 s) · Konsequenz: ein Arbeiter ohne Lebenszeichen länger wird beendet, ein Hänger endet nach 30 bis 45 Minuten.** Es gibt keine Stoppuhr um den `claude -p`-Aufruf.
- `arbeiter`: je offenem Antrag (der Reihe nach, Schalter vor jedem Antrag neu gelesen) Stempel „Antrag gelesen“ → Vor-Schicht ohne Modell (Formfehler, Hash-Abweichung oder fehlende Datei → `form-rueckweisung`; deklarierte gesperrte Klasse → `liegen-gelassen`/`sperrliste`) → sonst Kontowechsel (unten) und ein `claude -p --model claude-sonnet-5-6`-Aufruf ohne Werkzeuge (`--tools ""`, Rolle als `--system-prompt`, `--output-format json`, `--json-schema`; Antrag, Karte und Skript als abgegrenzte DATEN) → Antwort streng geprüft (Fehler → keine Entscheidung, Zeile „Arbeiter-Fehler“, der nächste Takt wiederholt) → bei `admin`+`freigegeben` Kopie nach `freigaben\<id>\` aus denselben geprüften Bytes, Stempel „Skript kopiert“ → Schalter erneut gelesen (nicht `an`: nichts posten, Zeile „Schalter nicht an“, Antrag bleibt offen) → S3-Kommentar (mit Zeile `Protokoll:`) → Spur `stempel\entscheide\<id>.json` (bei jedem Urteil) → Schalter erneut gelesen (nicht `an`: keine Beleg-Datei, auch keine S4-Zeile) → Beleg-Datei mit der `kommentar_url` des Kommentars (`freigaben\<id>.json` bzw. `abnahmen\<id>.json`), Stempel „Beleg geschrieben“. Scheitert das Anhängen der S4-Zeile, entsteht keine Abnahme-Datei (Zeile „S4-Zeile nicht angehängt“, „Arbeiter-Fehler“; der Antrag bleibt offen). Bei `zielkarte`+`freigegeben` hängt der Arbeiter die S4-Zeile `**Vom Review-Bot abgenommen am JJJJ-MM-TT** · Beleg <Link>` per Kommentar-Änderung an (der Link ist der des eigenen Kommentars). `karte_sha12` = erste 12 Hex-Zeichen SHA-256 über den **Ziel-Karten-Block ohne Abnahme-Zeilen** (am Blockende entfallen außerdem Leerzeilen, Trennlinien (`---`) und Leerzeichen/Tabulatoren; nach dem Block-Schnitt entfällt jede Zeile, die nach führenden Leerzeichen/Tabulatoren mit `**Von Hans abgenommen am` oder `**Vom Review-Bot abgenommen am` beginnt, dann Zeilenenden normalisieren und hashen; so bleibt der Hash gleich, wenn die Sitzung die Bot-Zeile einsetzt; der Block = Text nach der ersten `## Ziel-Karte…`-Überschrift bis zur nächsten `## `-Sektion; Schnitt wie `kontra.treue_ersatzgrundlage`: ohne Code-Zäune, ohne HTML-Kommentare; in `review_lage.ziel_karte_block` nachgebildet, Paritäts-Test gegen `gate_vorflug`), `\r\n` und `\r` zu `\n`; dem Modell wird derselbe Block übergeben; ohne Block `form-rueckweisung` („Karte ohne Abschnitt ## Ziel-Karte“). Der Beleg trägt die Zeit seines Schreibens (nicht die des Kommentars). Der Bot entfernt das Label `antrag-an-bot` nie (Wurzel-Fix des Label-Rennens); offen/erledigt bestimmt allein die Spur `stempel\entscheide\<id>.json`. Folge: Tickets mit Label bleiben in der Abfrage, bis das Ticket geschlossen wird (Grenze `ISSUE_LIMIT` 100, ⚠ BAUCH). `einreichen` setzt das Label erst nach dem Kommentar. Exit 0 · 1 mindestens ein Antrag nicht entschieden.
- **Kontowechsel** (claude-swap im Bot-Konto; `cswap` aus dem Suchpfad, sonst `%APPDATA%\Python\Python*\Scripts\cswap.exe`, höchste Version): vor dem ersten Modell-Aufruf je Lauf (auch bei `--probe`) `cswap switch --strategy best --json`. Lehnt Claude wegen Limit oder Anmeldung ab (`api_error_status` 401/403/429, ohne Status `You've hit your`, `/login`, `Not logged in` in `result`), folgt `--strategy next-available`; nur nach `switched: true` wird derselbe Antrag genau einmal neu gefragt. Anträge ohne Modell lösen nichts aus. `tor.log`: „Konto gewechselt · 2 -> 4“, „Konto bleibt · <reason>“, „Kontowechsel nicht möglich · <Grund>“ (dann geht es mit dem aktiven Konto weiter); ins Protokoll gehen nur `number`, `reason`, `error.type`. Ist eine Variable gesetzt, die jede Konto-Anmeldung übergeht (z. B. `CLAUDE_CODE_OAUTH_TOKEN`), steht ihr Name als „Kontowechsel wirkungslos“ da. Kein Zeitlimit für `cswap` (eigene Netzgrenzen; ein Hänger endet über die Schwelle).
- **Fehlertext:** bei Exit ungleich 0 stehen `api_error_status` und `result` aus stdout (sonst „stdout kein JSON, <n> Bytes“) und stderr im Protokoll; Adressen werden `<mail>`, `sk-ant-…` und hinter `Bearer` jedes erste Wort, das kein Satzwort ist (`token`, `expired`, `invalid` …, auch nach `:`, `=` oder Anführungszeichen), `<geheim>`, je Teil höchstens 300 Zeichen.
- **Ausfall-Meldung:** `stempel\ausfall.json` (`zaehler`, `beginn`, `ticket`, `meldung`, `offen`) schreibt nur der Halter der Arbeiter-Sperre. Der Zähler steigt beim Start, ein fehlerfreies Ende setzt zurück (Ende durch Schalter `aus` ohne Fehler zählt nicht). Ab 3 Läufen in Folge (⚠ BAUCH, rund 30 Minuten) schreibt der Bot einmal je Ausfall `## Bot-Ausfall` mit `Wartet auf Hans: [bot-ausfall-<JJJJMMTT-HHMMSS>]` an ein Ticket: am Ende eines Fehllaufs an das des ersten gescheiterten Antrags; nach abgebrochenen Läufen gleich beim Start, nur zu einem noch offenen Antrag (der aus dem vorigen Lebenszeichen, sonst der erste offene; keiner oder Abfrage gescheitert: nicht beim Start). Ein fehlerfreier Lauf setzt den Zähler zurück, legt den Abschluss in `offen` ab und schreibt dann `Erledigt: <Kennung>`; ein offener Abschluss wird beim nächsten Arbeiter-Start nachgeholt, ein neuer Ausfall zählt davon unabhängig. Hat das gespeicherte Ticket keinen offenen Antrag und keine Meldung mehr, wechselt das Ziel auf das des gescheiterten Antrags (vor dem Posten gespeichert). Vor jedem dieser Kommentare durchsucht der Bot das Ticket (eigener Kommentar laut `viewerDidAuthor`, Kopfzeile, Kennung, Marke `bot-review-…`) und übernimmt einen vorhandenen; scheitert die Suche oder steht der Schalter nicht auf `an`, wird nichts gepostet und später erneut versucht.
- `--probe`: liest `bot\probe_antrag.json`, läuft ohne Tor, ohne gh, auch bei Schalter `aus`, ruft das Modell einmal, schreibt `freigaben\<id>.json` (mit `"probe": true`, `ticket` null) samt Kopie und `stempel\probe_e.json` (`start`, `ende`, `dauer_s`, `urteil`). Exit 0 freigegeben · 1 Modell-Fehler oder anderes Urteil · 2 Probe-Antrag formwidrig.

**Dateien (unter der Wurzel):** `vertretung.json` (nur lesen), `eingang\`, `freigaben\`, `abnahmen\`, `bot\ks-review.SOUL.md` (Rolle, nur diese Kopie), `stempel\arbeiter.lock` (leer; nur Träger der Betriebssystem-Dateisperre), `stempel\lebenszeichen.json` (`{"zeit","schritt","antrag_id","pid","start"}`), `stempel\entscheide\<id>.json` (Spur je Entscheid), `stempel\tor.log` (nur anhängen: `<ISO-UTC> · <Was> · <Detail>`), `stempel\probe_e.json`, `stempel\ausfall.json`.

**Dateinamen (Router-Entscheid 5k):** Abhängigkeits-Dateinamen nur nach `^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$`, ohne `..`, ohne Endpunkt, ohne reservierte Windows-Namen (CON, PRN, AUX, NUL, COM1–9, LPT1–9); `einreichen` und der Arbeiter prüfen gleich, der Arbeiter liest und kopiert nur Pfade, die nach `resolve()` innerhalb von `eingang\<antrag-id>\` bzw. `freigaben\<antrag-id>\` liegen; Symlink/Reparse-Punkt → `form-rueckweisung`.

**Probe-Antrag-Format** (`bot\probe_antrag.json`): `{"probe": true, "antrag_id": "probe-<[a-z0-9-]+>", "gegenstand", "klasse": <freigebbar>, "skript": "<Dateiname.ps1 im Wurzel-Ordner, z. B. probe_skript.ps1>", "begruendung", "rueckgaengig"}`; kein Ticket, keine Abhängigkeiten.

**Tests:** `python -m pytest tests/test_review_antrag.py tests/test_review_lage.py tests/test_review_konsument.py -q` (ohne Netz und Modell). Nicht abgedeckt: echte Windows-Rechte und Besitzer (B4/B5), echtes `claude -p` und GitHub (B5 E4).

**Konsumentenpfad (E4):** `tests/test_review_konsument.py` spielt die ganze Kette gegen die Test-Wurzel durch: `review_antrag.py einreichen` (Befehlszeile) → Tor → Arbeiter (Modell und gh gestubbt) → Entscheid-Kommentar, Beleg-Datei, Spur → Abnahme-Prüfung; dazu Schalter `aus` (kein Beleg, kein Modell-Aufruf) und Sperrliste/X2 (bleibt liegen). **Offen ausgewiesen:** Die echte Abnahme-Erkennung (`kontra.py`, `einordnung_waechter.py`) ist B2 und noch nicht auf `main`; der Test prüft gegen eine test-lokale Nachbildung der S4-Bedingungen (Beleg-Datei, `kommentar_url`, `karte_sha12`, Beleg-`zeit` bei Schalter `an`; nicht nachgebildet: Besitzer `ks-review`, Reparse-Punkt). Der echte Konsumenten-Aufruf-Pfad liegt in B5 E4. Der Bot schreibt kein Repo: die Sitzung übernimmt die S4-Zeile aus dem Bot-Entscheid selbst neben die Hans-Zeile (Router-Entscheid 2; die Nachbildung rechnet `karte_sha12` über den Block ohne die beiden Abnahme-Zeilen, B2 muss dasselbe tun, sonst ändert die Zeile ihre eigene Prüfsumme).

**Sweep (E5):** `python scripts/worker_automationen.py soul-angleichen --bot ks-review` (ohne `--schreiben`, 2026-12-19) endet mit Exit 2 und der Meldung `FEHLER · Rollen-Quelle fehlt: D:/00_AI_Projekte/01_Bau_System/Bau_System/docs/worker/bots/ks-review.SOUL.md`: der Sweep liest die Rolle aus dem Hauptordner, wo sie bis zur Landung von B3 nicht liegt. Kein Eingriff in `worker_automationen.py` oder `zeitplan.json`; der Lauf ist nach der Landung zu wiederholen (Fund-Triage beim Router).

## Ideen-Eingang — `tools/ideen_eingang/ideen_eingang.py` *(IDEEN-EINGANG-01 W1, #5795)*

**Zweck:** Link-Dateien (`.txt`, höchstens 4 KB, mit ganzem Instagram-Link) im Drive-Hauptordner oder in `Ideen-Eingang/` werden zu Beitrags-Ordnern `Ideen-Eingang/fertig/` bzw. `unvollstaendig/` (Video oder Bilder, 10 Einzelbilder je Video, Text, Ton als Text in `inhalt.md`); Übersicht `Ideen-Eingang/VERZEICHNIS.md`. Ohne Anmeldung und Cookies. Seiten samt Weiterleitungen nur von `instagram.com`, Medien nur von `*.cdninstagram.com`/`*.fbcdn.net` (sonst Fehlschlag mit Grund); Bild-Endung (jpg, png, webp) nach Inhalt.

**Aufruf:** `python tools/ideen_eingang/ideen_eingang.py lauf [--probe] [--einstellung DATEI]` — ein Durchgang, dann Ende; `--probe` nennt nur, was geschähe. Auf einem anderen Rechner als `rechner` in `einstellung.json` tut er nichts (Exit 0). Exit 1: Drive-Pfad fehlt oder Lauf abgebrochen.

**Einrichten:** `tools/ideen_eingang/einrichten.ps1 [-NurZeigen]` aus der Grundkopie `Bau_System.fremd/ks-bau/_haupt` (die Aufgaben zeigen auf den Ordner, aus dem eingerichtet wird): Umgebung und Modell unter `%LOCALAPPDATA%\ideen-eingang`, Windows-Aufgaben `Ideen-Eingang` und `Ideen-Auswertung` alle 15 Minuten sowie `Ideen-Ansicht` (dauerhaft; eine laufende wird beim Einrichten beendet und neu gestartet). Braucht Python 3.12 und ffmpeg. Der Drive-Ordner steht nicht im Repo, sondern in `%LOCALAPPDATA%\ideen-eingang\ort.json` (Feld `drive`, geht einem `drive` der Einstellung vor); `einrichten.ps1 -Drive <Pfad>` legt die Datei an und ist nötig, solange sie fehlt.

**Lokale Dateien:** `zustand.json` (Versuche, Zeitpunkte, Gründe, `gebremst_bis`; kaputt: wird als `zustand_defekt.json` beiseitegelegt), `protokoll.log`, `sperre` (nur ein Lauf zugleich), `arbeit/` (Wegwerf-Ordner je Versuch). **Grenzen:** 3 Versuche (sofort, +1 h, +24 h), erneutes Teilen startet neu; 60 s Pause zwischen Beiträgen; Werte in `einstellung.json`. `/share/`-Links werden nicht aufgelöst und bleiben liegen.

**Bremse:** 401/403/429 beim Seiten-Abruf oder 429 bei Medien beenden den Lauf; danach `bremse_sperrzeit_stunden` (6, ⚠ BAUCH) kein Abruf. Eine Login-Umleitung ist nur ein Fehlschlag des Beitrags; erst bei zwei Beiträgen nacheinander im selben Lauf gilt sie als Bremse. Jeder Versuch zählt, auch der gebremste; je Lauf kommen Beiträge mit den wenigsten Versuchen zuerst, dann die ältesten. 401/403 an einer einzelnen Medien-Datei ist nur ein fehlendes Medium. **Ohne Verbindung zu instagram.com** (Namensauflösung, kein Verbindungsaufbau) endet der Lauf mit Protokollzeile, ohne Versuch und ohne Sperrzeit; ist nur ein Medien-Host unerreichbar, fehlt das Medium und der Versuch zählt. ffmpeg bricht je Einzelbild nach 120 s ab (Mangel).

**Sichern und Nachholen:** Geladene Medien, Beschreibung und Mitschrift stehen in `daten.json` und im Beitrags-Ordner und werden von späteren Versuchen nur ergänzt; ein Ordner in `fertig/` wird nicht mehr angefasst. Fehler bei Einzelbildern (ffmpeg) oder Mitschrift (Modell) sind ein Mangel und werden beim nächsten Versuch nachgeholt. Liefert ffmpeg ohne Fehler weniger als 10 Einzelbilder, steht die Zahl in `inhalt.md`; bei 0 ist der Beitrag unvollständig. Ein nicht lesbares Video und ein unvollständiges Bild (Dateiende, strenges Dekodieren) gelten als fehlendes Medium (eine schon gesicherte solche Datei wird zu `defekt_…`). `fertig` nur, wenn die Zahl der Medien bekannt und erreicht ist. Lässt sich ein Ordner nicht verschieben, holt der nächste Lauf das nach. Link-Dateien werden nur verschoben (in den Beitrags-Ordner bzw. `doppelt/`); eine Datei mit mehreren Links erst, wenn alle Beiträge fertig sind, und keine, die sich seit Laufbeginn geändert hat.

**Tests:** `python -m pytest tests/test_ideen_eingang.py -q` (ohne Netz, Modell, ffmpeg). Nicht abgedeckt: Änderungen bei Instagram, Güte des Transkripts, Drive-Synchronisation.

Zusatz am 2026-12-30 (#5826 E1, W13-D4), Grund: Hans' Ja zu g macht Praxis-Marken-Mängel zu Hinweisen, harte Landungs- und Räum-Belege bleiben. Alter Wortlaut im Abschnitt „Orca-Ticket und Praxis-Lauf“: „`ende` schließt ein offenes Ticket mit gemergtem PR mit grüner Marke (`praxis_freigabe()`) oder bei ausgefallener Prüfung mit geschriebenem und gegengelesenem Vermerk, dann ohne Räumen, bis die Prüfung frei gibt“.

## Ideen-Auswertung — `tools/ideen_eingang/auswerten.py` *(IDEEN-EINGANG-01 W3b, #5795)*

**Zweck:** Jeder Beitrag unter `Ideen-Eingang/fertig/` ohne `auswertung.json` wird mit einem KI-Aufruf ausgewertet (`scripts/cli_adapter.py run --cli claude --ohne-werkzeuge`, Modell `auswertung_modell` in `einstellung.json`). Mitgeschickt werden `inhalt.md` (höchstens 20.000 Zeichen) und höchstens 20 Bilder (Fotos und Einzelbilder, lange Seite 768 Pixel). Felder: `titel`, `kern`, `haken`, `fuer_dich`, `thema`, `vorschlag`, `namen`, `bild`, `unsicher`, dazu `konto` und `link` aus `inhalt.md`. `stand.json` wird nie geschrieben.

**Aufruf:** `python tools/ideen_eingang/auswerten.py [--einstellung DATEI]` — ein Lauf; ohne offenen Beitrag kein KI-Aufruf. `… neu <ordner>` ersetzt eine Auswertung und setzt die Versuche zurück (Ordnername unter `fertig/` oder Pfad). Braucht das System-Python 3.12 mit `psutil` und ffmpeg.

**Örtliche Dateien** (`%LOCALAPPDATA%\ideen-eingang`): `profil.json` (`wofuer`: ein Satz, `themen`: Liste; fehlt sie, gilt ein neutraler Satz und nur `Sonstiges`), `auswertung_zustand.json` (je Kennung Versuche, letzter Versuch, Grund), `auswertung_sperre`, Meldungen in `protokoll.log`.

**Ausfall:** Versuche sofort, nach 1 h, nach 24 h, danach höchstens einer je Tag. Kontingent, Anmeldung und kein Netz zählen nicht und beenden den Lauf, auch wenn schon die Probe-Nachricht des werkzeuglosen Laufs daran scheitert (der Adapter reicht den getypten Fehler in `meta` durch; der Lauf bleibt `run_error`). Ein stiller Aufruf wird von der Lebenszeichen-Erkennung des Adapters beendet; der Auswerter hat dafür keine Stoppuhr.

**Tests:** `python -m pytest -q tests/test_ideen_auswertung.py` (Adapter und ffmpeg ersetzt).

## Ideen-Ansicht — `tools/ideen_eingang/ansicht.py` *(IDEEN-EINGANG-01 W3c bis W3e, #5795)*

**Zweck:** Seite `http://127.0.0.1:47931/` mit allen fertigen Beiträgen als Karten oder Liste (Aussehen des Entwurfs aus Ticket #5795: Suche, Filter-Knöpfe für Thema und Stand mit Anzahl, in der Liste Sortieren über die Spaltenköpfe Titel, Thema, Stand, Datum; Thema und Stand direkt auf Karte und Zeile wählbar, Kern, Haken, Video mit Vorspringen, Fotos und „Ähnliche“ unter „Mehr“). Stände: neu, ausprobieren, merken, erledigt, weg. Die Seite baut sich je Aufruf aus den Ordnern und liest dabei `ort.json` neu; die Suche behandelt Groß/Klein gleich und „ß“ wie „ss“. Geschrieben wird allein `stand.json` (Thema, Stand, Zeit) im Beitrags-Ordner. Verlinkt aus dem Cockpit (Karte „Ideen unter #2618“).

**Aufruf:** `python tools/ideen_eingang/ansicht.py [--einstellung DATEI] [--port N]` — läuft, bis der Prozess endet; im Betrieb als Windows-Aufgabe `Ideen-Ansicht` (`einrichten.ps1`). Auf einem anderen Rechner als `rechner` tut er nichts (Exit 0). Exit 1: Port belegt oder `ort.json` nicht lesbar. Nur Standardbibliothek.

**Schutz:** nur Loopback, `Host` genau `127.0.0.1:<port>` oder `localhost:<port>`, Speichern nur per `POST` mit eigener `Origin` und JSON, keine CORS-Freigabe. Programme auf demselben Rechner sind nicht Ziel des Schutzes.

**Meldungen:** `%LOCALAPPDATA%\ideen-eingang\ansicht.log` (je Abruf eine Zeile; wird nicht gekürzt). „Ähnliche“: ein gemeinsamer Name in höchstens `aehnlich_hoechstens` Beiträgen (`einstellung.json`). Unlesbare `stand.json` oder eine weitere Datei `stand*.json` wird auf der Karte gemeldet und nicht überschrieben.

**Tests:** `python -m pytest -q tests/test_ideen_ansicht.py` (echter Dienst auf freiem Port). Nicht abgedeckt: Aussehen und Wiedergabe im Browser, das Seiten-Skript.
