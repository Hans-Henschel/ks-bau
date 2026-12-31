# 11y — Orte-Bericht (`scripts/orte_bericht.py`)

## Zweck

Neue Eintraege ganz oben erkennen, mit Ort, Anlagezeit und belegtem Verursacher
oder „unbekannt“ samt Konto. Kein Raeumprogramm.

## Aufruf und Vertrag

`python scripts/orte_bericht.py --json --nur-pruefen`

`--trocken` ist gleichbedeutend. `--stand '<JSON-Objekt>'` kommt vom
Worker-Starter. Listen `melden`, `warnungen`, `uebersprungen`, Klartext in
`klartext`, Kennung in `staende.schnappschuss`. Funktionen:
`schnappschuss(liste)`, `vergleich(alt, neu)`, `verursacher(eintrag)`,
`bericht_text(funde, protokoll, *, seit=None, bis=None)`. Uhr, Laufwerks-Liste und Mitschriften-Wurzeln
sind an `laufen()` einspritzbar.
Der eingespritzte Wurzel-Leser bekommt die Lesefehler-Liste als Argument.

Nur Standardbibliothek, `orte` und `ablage_zustand`. Kein eingebauter
Ersatz fuer das Orts-Modul. Die Liste liefert `orte.laden()`, die aufgeloesten
Zonen liefert ausschliesslich `orte.zonen(liste)` (auch fuer die Laufwerks-Zaehlung).
`<Ort>` und `%TEMP%` bleiben Aufgabe des Lesers; fehlende Laufwerke laesst er weg.

## Wirkung, Fehler, Rueckweg

Nur lesend an geregelten Orten und Mitschriften. Zwei Ablagen:
`orte_schnappschuss.json` (bestaetigt/Kandidat mit Kennung) und
`orte_funde.json` (bestaetigte Funde). Test-Umlenkung: `KS_ABLAGE_ORDNER`.
Versand und Worker-Ablage sind Aufgabe des unveraenderten Starters.
Prueflauf schreibt nichts. Exit 0: Bericht erzeugt; Exit 1: Ausfuehrung
gescheitert. `OrteFehler` und der eigene Abbruch „Vergleichsstand verloren“
nennen auch den Grund; andere Ausnahmen nur ihre Klasse, nie Rohtext.
Verlorener Vergleichsstand steht im normalen Lauf vor allen Funden, auch bei
erreichter Obergrenze. Sein Text nennt das Schliessen frueher gemeldeter Faelle
auf der Tafel von Hand.

50 Meldungen je Lauf; 35 Tage Historie; 10/1 Minuten Zuordnungsfenster,
alle ⚠ BAUCH, Quelle Hauptplan W-C. Der Rest bleibt fuer den Folgelauf
offen. Fehlende oder nicht vollstaendig gelesene Zonen behalten ihren Stand
und den Zeitpunkt ihrer letzten vollstaendigen Lesung. Neue Zonen sind Bestand.
Offene Funde behalten `seit`/`bis` auch bei gescheitertem Versand, beim
50er-Rest und ueber Zonenausfaelle. Fenster und vollstaendige Metadaten liegen
gemeinsam in `offen`, getrennt von der Versandquittung. Verschwindet ein
unversendeter Fund aus einer lesbaren Zone, kommt er mit „schon wieder weg“,
bis er quittiert ist. Bei fehlender Zone wartet er auf deren Rueckkehr.
Wird der offene Eintrag inzwischen gelistet, bleibt der Fund mit aktuellem
Listen-Status erhalten. Bei neuem Anlagezeitpunkt ersetzt der neue Fund den
alten; der alte wird dabei nicht als verschwunden gemeldet.
Ein neuer Anlagezeitpunkt hat eine eigene Kennung. Alte Staende bleiben lesbar;
fuer ihre erste Zonenzeit gilt die bisherige Schnappschuss-Zeit.
Mitschrift-Dateien werden per `os.scandir` und Aenderungszeit ausgewaehlt,
nur bei Funden; kein `glob`. Keine Befehlstexte in Berichten oder Ablage.
Jeder `OSError` beim Lesen der Profil-Liste oder eines ihrer Eintraege zaehlt
als „Mitschriften-Profile nicht lesbar“. Andere Profile und die Home-Wurzel
werden weiter gelesen.
Anlegende Ziele unterhalb eines neuen obersten Pfades zaehlen mit
(Pfadgrenze beachten: `neu2` ist nicht `neu`). Genau eine Sitzung mit
hoechstens einem Helfer ist eindeutig. Der Helfer steht nur dann auch im
Klartext, wenn alle Treffer von ihm stammen; sonst steht nur die Sitzung da.
Mehrere Sitzungen oder Helfer bleiben „unbekannt“ mit Besitzer-Konto.
Nachgereichte Gruende gelten nur ab Beginn des Zeitfensters des Fundes;
ein aelterer Grund fuer denselben Pfad erklaert keinen neuen Eintrag.
Skript-Texte fuer Ursachen-Hinweise werden nur bei Funden einmal je Lauf
gelesen, nicht je Fund. Eine unlesbare Suche oder Skript-Datei bleibt ohne
passenden Text-Hinweis als „Ursache offen (Skriptsuche nicht lesbar)“ sichtbar.
Fehler werden mit `meldung`, sonst `grund`, sonst „Fehler ohne Meldung“ gebuendelt.
Je Meldung und Tag zaehlt ein Buendel nur noch nicht bestaetigte Zeilen.
Seine Kennung enthaelt den Zeilenbereich; beim Versandfehler bleibt das
vorbereitete Buendel unveraendert, auch wenn weitere Zeilen hinzukommen.
Nach seiner Quittierung werden diese als eigenes Buendel gemeldet.
Buendel hinter der 50er-Grenze bleiben unbestaetigt. Zaehler und offene
Buendel liegen ebenfalls in der Schnappschuss-Ablage; kein weiterer Dateilauf.
Protokollzeilen ohne lesbare `zeit` werden ausgelassen und als Anzahl
„Protokoll-Zeile ohne lesbare Zeit“ gemeldet, ohne ihren Rohtext auszugeben.

Warnungen gelten nur seit dem letzten bestaetigten Schnappschuss bis zur
Lauf-Uhr; beim Erstlauf fuer die letzten 24 Stunden. Gezählt wird jeder Pfad
einmal (ohne Gross/Klein und unabhaengig vom Schraegstrich).
Hoechstens 50 verschwundene Pfade stehen als Zeile im Bericht, weitere als Zahl
(Quelle: Nachbesserungsauftrag Runde 2; Folge: begrenzte Warnliste).
Warnpfade auf nicht erreichbaren Laufwerken heissen „nicht pruefbar“.
Auch diese Liste zeigt hoechstens 50 Pfade, den Rest als Zahl (gleiche
Warnpfad-Grenze; Quelle: Nachbesserungsauftrag Runde 6).
Unbestaetigte Laeufe verschieben das Fenster nicht. Wochen- und 14-Tage-Zahlen
bleiben davon unabhaengig. Ohne uebergebenes Fenster verwendet `bericht_text()`
die letzten 24 Stunden.

## Nachbesserung Runde 5

Eine gesperrte oder sonst durch `OSError` nicht lesbare Ablage beendet den Lauf
mit Exit 1 vor dem Schreiben. Kaputter Inhalt wird weiterhin gezaehlt und
bei fehlender Quittung als „Vergleichsstand verloren“ gemeldet.

Freie Anzeigefelder werden nach 512 Zeichen mit `[gekuerzt]` begrenzt.
Ueberlange Kennungen behalten einen lesbaren Anfang und den Digest des vollen
Textes; Funddaten bleiben vollstaendig. Die Auswahl rechnet auch die sichtbare
Fallliste, JSON-/HTML-Escapes und das Fall-Merkmal des Starters ein.
65536 Zeichen stammen aus `worker_start.KOMMENTAR_ZEICHEN`; 4096 Zeichen
Reserve fuer Kopf, Zaehler und Zusammenfassung sind ⚠ BAUCH (Runde-5-Auftrag).
Folge: hoechstens 50 Eintraege, bei langen Inhalten weniger; mindestens einer.
Der Rest steht als Zahl im Bericht und bleibt unbestaetigt.

Bis zu 10 unterschiedliche Kandidaten bleiben erhalten, bis einer quittiert
ist (Quelle: Runde-5-Auftrag). An der Grenze bleiben der aelteste und die neun
neuesten; der Verlust eines mittleren Belegs steht als Zahl im Bericht.
Die offenen Funde bleiben erhalten. Handlaeufe ohne `--stand` sind erlaubt.
Ein Prueflauf erhaelt den passenden Beleg und liefert stets `schliessen: []`.

`schliessen` nennt Einmal-Faelle des letzten bestaetigten Laufs sowie behobene
Dauerzustaende. Nicht geregelte Laufwerke und laufend gepruefte Lesefehler bleiben bis zur
Behebung offen. Deren Lesefehler-Kennungen bestehen aus Text und Anzahl, ohne Datum;
erneut gemeldet wird bei geaenderter Anzahl oder nach zwischenzeitlicher Behebung.
Mitschrift-Lesefehler sind dagegen Einmalfaelle je Meldung und Tag mit Anzahl,
weil die Suche nur bei neuen Funden laeuft. Nicht versandte Buendel bleiben
auch ohne erneute Suche offen; ihr Schliessen behauptet keine Behebung.

Warnungen ohne Sitzung verdecken keinen belegten Mitschrift-Treffer.
Die Skriptsuche liest `.py`-Dateien samt Unterordnern einmal je Fund-Lauf,
ohne Links und ohne `orte_bericht.py`. Ein ganzer Pfadteil oder ein
vollstaendiges Literal gilt als Hinweis; Teilwoerter in Variablen nicht.

UTF-8 wird am Programmeinstieg fuer beide Ausgabestroeme gesetzt.
Die Ablage kodiert Texte und Schluessel umkehrbar als JSON-String-Inhalt
(`textkodierung: json-ascii-v1`), damit einzelne Surrogate erhalten bleiben.
Die Ausgabe an den Starter stellt solche Zeichen als `\u...` dar; ihre
Kennungen tragen einen Digest zur Unterscheidung von woertlichen Backslashes.
Damit kann auch dessen SQLite-Ablage die Faelle speichern.
Alte Dateien ohne Kennzeichen werden unveraendert gelesen. Anlagezeiten
werden ab der UTC-Epoch addiert; fehlende Zeiten nutzen ctime, fehlt auch sie,
die Epoch. Damit scheitert an alten Windows-Zeiten keine ganze Zone.
Ein schon im bestaetigten Stand vorhandener gelisteter Name bleibt bei
geaenderter Anlagezeit still; nicht gelistete Eintraege bleiben Funde.

Zeitbedarf laut Plan-Messung: je Wurzel 0,0001–0,001 s;
Zuordnung 9,3 s Suche plus 2,6 s Lesen fuer 330 Dateien
(`anhang_5416/zuordnung_echte_faelle.txt`). Keine Lauf-Stoppuhr.
Eingeschaltet seit 2026-12-27: taeglich 06:20, nach dem geplanten Ende von
`orte-raeumen`; Orca-Wecker `KS-Worker-orte-bericht`, keine Windows-Aufgabe.
Start mit `--abgekoppelt`, weil der direkte Start aus dem Wecker bei
`orte-raeumen` wiederholt scheiterte. Rueckweg: im Zeitplan `aktiv: false`
setzen und den Wecker ausschalten.

## Pruefung und Grenzen

`python -m pytest tests/test_orte_bericht.py tests/test_worker_tafel_werkstatt.py --durations=10`

Kuenstliche Ordner und Mitschriften, echter Starter mit eingespritztem
Aussen-Versand: Zustandswechsel und Deduplikation werden geprueft.
Zeitplan- und Starter-Tests mit echtem Auftragskopf stehen in
`tests/test_worker_tafel_werkstatt.py`; die Produkt-Tests dieses Skripts lesen
keinen echten Auftragskopf aus `docs/worker/`.
Nicht geprueft: echter GitHub-Versand, echte Laufwerke, fremde
Mitschriftformate. POSIX-ctime ist keine gesicherte Anlagezeit;
der Betriebsweg ist Windows. Keine Verwalter-Rechte erforderlich.
