# Startkoordination — `scripts/startkoordination.py`

Schwere Starts warten ab der Einlass-Grenze (Grundwert 80 % Last, je Rechner einstellbar;
hans-mini 90 %, Hans 2026-12-22, #5324) nach Einlass nach Rang, dann Ankunft:
Helfer 2, Landen 3, Prüfläufe 4, Bau/Modell-CLI 5, Tests/Wecker 6
(Rangfolge Hans 2026-11-24; Wecker-Zuordnung GL-17B B6, Router-Entscheid).
Die Lastsicht liest nur; die Einlass-Stelle wartet, ohne laufende Arbeit anzufassen.

## Zweck und Verbraucher

Gemeinsame Reihe für `helfer`, `landen`, `gegencheck`, `build`, `cli_adapter`, `ci`
und `graph_pytest` (GL-2e, #2860), außerdem `wecker` (GL-17B B6).
Hans (Rang 1) fragt nie an. Ohne `kind_von` befreit `_kind_von_halter()` nur
Kinder von Haltern, deren Stelle in `STELLEN` steht und nicht in
`KINDER_NICHT_BEFREIT`. `wecker` ist damit vom Standard-Durchlass ausgenommen,
damit Modell-Kinder weiter einzeln anfragen. Kinder einer unbekannten Startart
reihen sich ein und werden gezählt: die sichere Seite ist hier Bremsen, denn der
Halter ist schon eingelassen, das Kind wartet nur auf Rang und Last, nicht auf ihn.
Ein ausdrücklich gesetztes `kind_von` bleibt unverändert. Helfer melden sich über den Helferstart-Hook an.
`worker_start._echt_start()` hält den Wecker-Platz nach der Doppellauf-Sperre bis
zum Laufende; die abgekoppelte Eltern-Vorprüfung und `--trocken` fragen nicht an.
Helfer-Läufe über `cli_adapter.py` (`run --helfer-lauf`, E7.12e a, #2678; Hans 2026-12-02)
melden sich ebenfalls an Stelle `helfer` (Rang 2) an, im Log mit dem Zusatzfeld
`quelle: cli_adapter`; Bau-/Modell-CLI-Läufe ohne den Schalter bleiben an Stelle
`cli_adapter`/`build` (Rang 5).
Plan: [GL-2e Rangfolge](../../vorhaben/bau-system/1321-sys-pclast-01/BAUPLAN_SYS-PCLAST-01_GL-2e.md).

Stelle `engine` (GL-45, #4951): Engine-Läufe (Unity/Unreal) eines Fremd-Projekts, Rang 5
(⚠ BAUCH; Ziel-Karte Rang 5 „Bau-Läufe“), Vorgriff 6 Kerne = 25,0 Punkte bei 24 Kernen
für 75 s (⚠ BAUCH; Quelle Editor-Compile 6 bis 8 von 24 Kernen, RTS-BR `w0.py:2881`,
GL-17B F4b 5,18 Kerne). Plan: [GL-45](../../vorhaben/bau-system/1321-sys-pclast-01/BAUPLAN_SYS-PCLAST-01_GL-45.md).

## Verteiler-Einlass (SYS-RECHNERFREI-01 E1)

Bei eingeschaltetem `config/verteiler.json` gibt `einlass()` ausschließlich für
`build` und `gegencheck` auf dem Steuerrechner sofort frei, ohne Anfrage und
Freigabe einer Warteschlangen-Nummer. Der Vertreter braucht dort keinen
Modell-Platz. Auf dem Worker (`KS_VERTEILER_WORKER`) bleibt die bisherige Reihe
wirksam; dessen Adapter erkennt den vom Worker gehaltenen Platz.
`graph_pytest`, `ci`, `helfer`, `cli_adapter` und `engine` bleiben unverändert.
Packbare Projekt-Aufträge laufen verteilt; ihr ungelandeter Projekt-Stand
reist nur an den privaten Transport-Server, nie an das Projekt-`origin`.
Nur nicht packbare und git-freie Projekte bleiben örtlich und holen ihren Platz
am Adapter-Eingang, auch wenn der äußere Bau schon frei gegeben wurde.

`anfragen(..., ohne_warten=True)` lehnt nach dem ersten Prüfzyklus mit `None`
ab und entfernt seine Nummer ausschließlich unter `_gesperrt()`. Das gilt auch,
wenn schon der Prüfzyklus an einer belegten Sperre scheitert. Ist die Sperre
beim Aufräumen belegt, bleibt die Nummer bis zum nächsten Versuch bestehen;
die vorhandene Zykluspause (`zyklus`, Vorgabe 15 s, Quelle Prometheus-Scrape-
Intervall) und die vorhandenen Sperr-Lebenszeichen werden weiterverwendet.
Keine neue Frist, kein erneuter Last-Einlass und kein ungesperrtes Entfernen.
Ohne `ohne_warten` bleibt der bisherige Warteweg unverändert. Beleg:
`tests/test_startkoordination.py::test_ablehnung_entfernt_ihre_nummer_unter_der_sperre`
prüft beide Ablehnungswege mit echter Sperre/Leser und einmal belegter
Aufräum-Sperre; Test-Pausen enden nötigenfalls mit `BaseException`.

Grundstellung aus: bisheriger Einlass. Rückweg: Verteiler ausschalten; keine
Warteschlangen-Datei löschen. Der örtliche Start darf bei fehlender Auftragsliste
nicht still übernehmen. Weg, Rückgabe und Kosten stehen in
[9c Verteiler](9c_verteiler.md); Anschluss-Test:
`test_einlass_gibt_nur_bau_und_pruefung_frei` in `tests/test_verteiler_anschluss.py`.

## Fremd-Projekte (GL-45)

Ein Fremd-Projekt holt Einlass über den vorhandenen `einlass()`, per Import (kein
Befehlszeilen-Starter; der ist als P4 geparkt). Beispiel (Python im PATH mit `psutil`):

```python
import sys
sys.dont_write_bytecode = True            # Hauptordner wird nur gelesen
sys.path.insert(0, r"<Bau-System>/scripts")
import startkoordination as sk
with sk.einlass("engine", "RTS-BR-4137"):  # um den ganzen Engine-Schritt, vor Messbeginn und Popen
    ...  # Engine-Prozess starten, bis zum Ende abwarten
```

- Halter ist der aufrufende Prozess; seine Engine-Kinder sind Nachfahren (Grund `kind`,
  nie erneut Wartende) und für den Lastwächter „geregelt“. Der Exit-Code des Kindes
  bleibt beim Aufrufer. Der Platz wird im `finally` freigegeben; stirbt der Halter,
  verschwindet er über `_bereinigen()`.
- Wartet ohne Frist; alle 300 s (`LEBENSZEICHEN_S`) „wartet weiter auf Einlass“ auf
  stderr des Aufrufers.
- Fail-open: `KS_START_KOORDINATION=aus`, ein gestörter Zustandsordner oder eine
  gestörte Sperre lassen den Block laut laufen, ohne Platz. Eine nur belegte
  Sperre lässt reguläre scharfe Anfragen dagegen warten und ihren Platz behalten (GL-47).
- Bau-System finden (Vorschlag, umstellen macht das Fremd-Projekt): `KS_SYSTEM_ORT` +
  `Bau_System`; sonst Geschwister von `Bau_System.fremd`; sonst die bisherige feste
  Konstante (`w0.py` :5124 `LANDE_STEUER_BEWERTUNG`, Bau-System-Ordner daraus) als letzter Weg; nichts gefunden oder
  `ImportError` (kein `psutil`): laute Warnung, Start ohne Einlass.
- Kosten: Import 0,09 bis 0,13 s und 127 Module einmal je Prozess (Messung GL-45 Runde 2);
  nicht Standardbibliothek: `startkoordination` selbst, `lastsicht`, `runner_namen`, `tor_metrik`, `psutil`.
  Nicht belegt: andere Rechner, Verbraucher ohne Python/`psutil`, Strg-C-Verhalten.
- Probe: `tests/test_startkoordination_engine.py` (Sonde aus fremdem Ordner, `KS_START_DIR`
  im Wegwerf-Ordner, nie gegen `%ProgramData%\ks_startkoordination`).

## Versions-Mischung (GL-47)

Alte und neue Ordner teilen dieselbe Reihe. Nummern-Dateien von `engine` tragen
`stelle: build` und `stelle_echt: engine` (Tabelle `ALT_MASKE`); Rang, Vorgriff,
Ticket und Ereignis bleiben echt. Neue Leser stellen beim Lesen `engine` wieder her.
`_eintraege()` ersetzt `stelle` nur durch ein dem Leser bekanntes `stelle_echt`
(in `STELLEN`); sonst bleibt die Maske, während `stelle_echt` erhalten und seine
Form weiter geprüft wird. So behandeln Kinder-Befreiung,
`vorfahr_halter_stellen()` und Export eine künftige maskierte Startart wie Leser
vor GL-47 (T25).
Die Maske ist nur zulässig, wenn Rang und Kind-Befreiung verhaltensgleich sind.
`wecker` hat keine solche Maske (`KINDER_NICHT_BEFREIT`): ein lebender Wecker-Platz
lässt Leser ohne Wecker-Code weiterhin ausfallen (Fail-open).

`zaehler.json` trägt `engine` und `wecker` in `einlass_total_zusatz`,
`zaehler_rang.json` in `einlass_rang_total_zusatz`. Beide Zusatzschlüssel fehlen,
wenn leer. Alte Leser behalten sie beim Schreiben; neue Leser addieren sie zu
den Hauptzählern und zerlegen beim Schreiben wieder ohne Doppelzählung.
`_total_zerlegen()` legt jede Stelle außerhalb von `STELLEN_BASIS` in den
Zusatzschlüssel, auch formgerechte unbekannte Stellen künftiger Stände; das gilt
für beide Zählerdateien. So geraten sie nicht zurück in die Hauptzähler alter Leser. Setzt
ein alter Schreiber `engine`/`wecker` erneut in die Hauptzähler, fallen alte Leser
bis zum nächsten neuen Zugriff weiterhin aus. Die Exporte enthalten die Summen.

Leser ab GL-47 behalten formgerechte unbekannte Stellen (Muster
`^[a-z][a-z0-9_]{0,23}$`, 24 Zeichen, Plan E6: ⚠ BAUCH), melden sie einmal je
Prozess, Ort und Name und exportieren sie nicht als neue Metrik-Labels.
Nummern-Dateien unbekannter Stellen brauchen zusätzlich `rang` (2 bis 6) und
`vorgriff`; Rang 1 ist Hans' eigene Arbeit und fragt nie an. Ein ungültiger oder
fehlender Rang führt wie ein fehlender Vorgriff zu
„Feld stelle unbekannt und ohne rang/vorgriff“ (bei `stelle_echt` entsprechend).
Für bekannte Stellen bleibt der Rangbereich 1 bis 6 unverändert.
Echte Formfehler bleiben Fehler mit neuem Text statt „nicht aus der festen Menge“.

**Neue Startart:** Zähler in `ZAEHLER_AUSGELAGERT`, dazu entweder Maske in
`ALT_MASKE` (verhaltensgleich) oder Eintrag in `OHNE_MASKE`, beides durch T9 geprüft.
Eine Startart in `OHNE_MASKE` kommt erst in die Reihe, wenn kein Ordner mit
Leser-Code vor GL-47 mehr da ist, oder ihre Einführung weist diese Ausfälle offen
aus (Hans-Übersicht und Bilanz). Zähl-Aufruf (Soll 0; den alten Klon G: zusätzlich
mit seinem Pfad aufnehmen):

```sh
grep -L CODE_STAND <Worktrees>/*/scripts/startkoordination.py <Hauptordner>/scripts/startkoordination.py | wc -l
```

### Sperre und Betriebsnachweis (A7)

`_gesperrt()` unterscheidet belegt und gestört, wartet aber nicht selbst.
`anfragen()` wiederholt bei belegter Sperre die Anmeldung (ohne zusätzliche Pause,
Sperr-Versuch selbst bis 2,0 s), danach den ganzen Prüfzyklus (Pause 15 s).
Dadurch wird eine vor der belegten Sperre genommene Lastmessung verworfen und neu
gemessen. Bei Starts, die warten dürfen, beginnt die Wartezeit vor der Anmeldung;
bei Sofortstarts erst nach Messung und Sperre. Lebenszeichen sofort beim ersten
Belegt-Fall, dann alle 300 s, geteilt mit den Platz-Meldungen. Warten bleibt
unbegrenzt. Ausnahme zur nicht wartenden Last-Anfrage: Muss `ohne_warten` eine
bereits gezogene Nummer zurückgeben, wartet es nur für diese gesperrte Rückgabe
mit der vorhandenen Zykluspause weiter. Vorrang, Ausschalter, Beobachtung und
reguläre Freigabe warten nicht; gestörte
Sperre bleibt Fail-open (Hans, #1321).

Nach Sperr-Warten trägt das Einlass-Ereignis `sperre_wartezeit_sekunden`, gemessen
mit `time.time`. `sperre_wartezeit_sekunden` ist festgelegt als Zeit aller wegen belegter Sperre verworfenen Versuche und Durchläufe, samt der dabei verworfenen Messung und der Pause. Ohne die Messzeit läge sie im Rest, und `wartezeit_auswertung.py` ließe den Lauf als unplausibel aus (T18).
Ohne solches Warten fehlt das Feld.
Endet der Start danach im Fehlerweg, behält das Ticket seine Wartezeit; ein
schreibbares Fehler-Einlass-Ereignis trägt auch die Sperrwartezeit. Bei gestörter
Anmeldung entsteht wie bisher kein Einlass-Ereignis.
`warte_gruende` bleibt unverändert. Die [Wartezeit-Auswertung](11q_wartezeit_auswertung.md)
zieht diese Zeit vom Rest ab und gibt sie getrennt als `s_sperre` aus.

Jede neue Fehler- und Ereigniszeile trägt `stand: gl47`. Sperrfehler tragen
zusätzlich `sperrgrund` (`belegt`/`gestoert`) und `warten` (bool). Der folgende
A7-Aufruf liest nur; drittes Argument ist der Beginn des auszuwertenden Zeitraums
(Beispieldatum durch Landetag ersetzen):

```sh
python -c "import json,sys;L=lambda p:[json.loads(l) for l in open(p,errors='replace') if l.startswith('{') and '\"gl47\"' in l];s=sys.argv[3];z=[x for x in L(sys.argv[1]) if x.get('zeit','')>=s];e=[x for x in L(sys.argv[2]) if x.get('zeit','')>=s and x.get('ereignis','einlass')=='einlass'];a=[x for x in z if x.get('stand')=='gl47' and 'Sperre nicht erhaeltlich' in x['text'] and (x.get('sperrgrund') is None or (x['sperrgrund']=='belegt' and x.get('warten') is True))];b=[x for x in z if x.get('stand')=='gl47' and 'nicht aus der festen Menge' in x['text']];n=sum(1 for x in e if x.get('stand')=='gl47');print(len(a),len(b),n);sys.exit(1 if a or b else (0 if n else 2))" C:/ProgramData/ks_startkoordination/fehler.jsonl C:/ProgramData/ks_startkoordination/ereignisse.jsonl 2026-12-22
```

Ausgabe: unerlaubte Sperr-Zeilen, alter Formfehler-Text, Zahl der GL-47-Einlässe.
Exit 0: beide Fehlerzahlen null und mindestens ein Einlass; Exit 1: unerlaubte
Zeile; Exit 2: kein Nachweis (kein GL-47-Einlass im Zeitraum), nicht grün.
Belegte Sofortstarts mit `warten=false`, gestörte Sperren und echte Formfehler sind
erlaubt. Einlässe mit Grund `fehler` mit ihrer Ursache aus `fehler.jsonl` ausweisen.
Zeilen aus alten Ordnern ohne `stand` werden nicht GL-47 zugerechnet und bleiben
möglich; A7 ist kein Nachweis für deren Fehlerfreiheit. T16 prüft den wörtlichen
Filter gegen Proben einschließlich unerlaubter Zeilen.

## Befehle

```text
python scripts/startkoordination.py status
python scripts/startkoordination.py status --json
python scripts/startkoordination.py rechteprobe
```

`status` zeigt Modus, Wartende, Halter, Exportziel sowie Einlass-/Fehlerzähler;
beim Lesen werden tote Plätze bereinigt. `rechteprobe` prüft Anlegen, Schreiben,
OS-Sperre und Entfernen einer eigenen Probedatei unter dem echten Konto; Fehler
stehen laut in stderr und im Ergebnis (`alles_ok`), der Exit bleibt 0.

## Werte und Zustand

- `SCHWELLE = 80.0`: Hans 2026-11-20, #1321/7047707061; ab diesem Wert wartet
  der nächste Start (Messwert + frische + eigene Vorgriffe). Gemeinsame Lesung:
  `lastsicht.host_cpu_lesen()` liest immer Prometheus (`host_cpu_prozent`) und
  die direkte Rechnerlast (psutil, Fenster 0,5 s; Messbeleg GL-12). Der höhere
  gültige Wert gilt, bei Gleichstand Prometheus; eine lesbare Quelle genügt.
  Fallen beide aus, wartet der Vorderste mit `grenze`, ohne Wartefrist;
  die übrigen warten mit `nicht_vorne`. Jeder Zyklus misst neu. Pro Anfrage
  wird einmal Fehler-Art `messung` mit beiden Gründen auf stderr und in
  `fehler.jsonl` gezählt (`status().fehler_total`). Vorrang und Beobachtung
  bleiben unverändert; `messung_unbekannt` gilt nur noch bei Beobachtung.
  Das Direktfenster kostet zusätzlich 0,5 s je Lesung; der Prometheus-Timeout
  bleibt 2,0 s. Quelle: `docs/belege/pclast/gl12_lastquellen_vergleich.md`.
- `EINSCHWING_SEKUNDEN = 75.0`: E0, Plateau nach 60 s plus 15-s-Zyklus.
  Pause nur nahe der Grenze: CPU + frische Vorgriffe + eigener Vorgriff +
  `EINSCHWING_HUB_PROZENT` ≥ Schwelle. Der Zuschlag ist `100 * STREUUNG_KERNE / KERNE_GESAMT`
  mit `STREUUNG_KERNE = 2.2` (#6172; p90 +3,2 Kerne minus 1 gebuchter Kern, Messung #1671,
  Rohausgabe nicht gefunden; für `ci`, `engine`, `wecker` ohne eigenen Beleg): 9,2 Punkte bei
  24 Kernen, 6,9 bei 32, 18,3 bei 12. Nach einem Bau-Lauf pausiert der nächste bei
  32 Kernen/90 % ab 76,9 % CPU, bei 24 Kernen/80 % ab 62,5 %. Bewusst strenger als der frühere
  Pauschalwert von 32,4 Punkten ist die Regel, wo Buchungen und Zuschlag zusammen darüber liegen:
  12 Kerne Bau nach Bau 35,0 Punkte, 24 Kerne `ci` nach Bau 34,2, `engine` nach Bau 38,3. Derselbe
  Lauf braucht auf einem kleineren Rechner einen größeren Teil der Leistung. Rang 2/3/4: Pause 0 s,
  Rang 5/6: 75 s nach gleichem oder höherem Rang (GL-2e, bisherige Pausen je Stelle).
  Das Einlass-Ereignis trägt den Zuschlag als `einschwing_hub_prozent`.
- Grenze je Rechner (#5324): `config/rechner.json`, Feld `start_grenze_prozent` des
  Rechners (Zahl, nicht bool, endlich, > 0 und ≤ 100) mit Pflicht-Begleitfeld
  `start_grenze_grund` (nichtleerer Text). Rechnername: `socket.gethostname()`, Vergleich
  ohne Groß-/Kleinschreibung; `KS_RECHNER_NAME` nur für Tests (leer = `ValueError`,
  `tests/conftest.py` setzt `test-neutral`). Kein Feld oder unbekannter Rechner: 80
  (`GRENZE_GRUNDWERT`). Ungültiger Wert oder fehlender Grund: `ValueError` beim Import,
  nie still. Rückweg: beide Felder löschen. Gilt je Checkout ab diesem Code-Stand;
  ältere Checkouts bleiben bei 80. `VORGRIFF_MAX_PROZENT` bleibt 40. Auf hans-mini
  (32 Kerne) liegt 90 über der Reserve-Grenze 87,5 (nur Prüfwert).
- Vorgriff Helfer 0,7 Kerne = 70/24 Prozentpunkte (Messung #1671, obere Schranke),
  `ci` 5 Kerne = 500/24, `wecker` 2 Kerne = 200/24 (F1-Spitze 1,72 Kerne,
  GL-17B B6; ⚠ BAUCH bis Wirkungsmessung), übrige 1 Kern = 100/24;
  frische Einlässe zählen 75 s (E0),
  auch nach Freigabe. Jede Stelle setzt Marken und Vorgriffe, kein Helfer-Sonderweg.
- `ZYKLUS_SEKUNDEN = 15.0`: Prometheus-Scrape-Intervall; keine Warte-Frist.
- `_atomar()` wiederholt nur das Ersetzen bei `PermissionError` (einschließlich
  WinError 5/32): `_ERSETZ_PAUSE_S = 0.02` s, höchstens bis zur Restfrist;
  `_ERSETZ_KAPPE_S = 10.0` s ab erstem Ersetzversuch, mit unabhängig von der
  Rang-Testuhr gebundener monotoner Uhr. Quelle: Bauplan SYS-WACKLER-01, W12,
  Bestandsmuster `_schreibe_json_atomar()` in `scripts/graph_starter.py`;
  beide Werte **⚠ BAUCH**, echte Sperrdauer ungemessen. Konsequenz: kurze
  Leser-Konflikte brechen den Schreiber nicht sofort ab; dauerhafte Konflikte
  verzögern ihn bis zur Kappe (gegebenenfalls unter der Einlass-Sperre), danach
  wird derselbe zuletzt gefangene Fehler weitergereicht, kein weiterer Versuch.
  OS-/Schedulerzeit ist keine harte Echtzeitgarantie. Kleinere Pausen erzeugen
  mehr Versuche und Meldungen, größere mehr Start-Latenz. Die vollständig
  vorbereitete Hilfsdatei wird nur einmal geschrieben; Leser sehen alt oder neu,
  nie Teilinhalt. Konfliktversuche, Kappe und Erfolg nach Konflikten werden über
  `_meldung()` sichtbar. Andere Fehler und Vorbereitungsfehler bleiben sofort
  hart; Aufräumfehler verdecken den Originalfehler nicht. Freier Erfolg bleibt
  ohne Pause und Zusatzmeldung; Rang-/Einlassregeln sind unverändert.
- Zustand: `%ProgramData%\ks_startkoordination`; `KS_START_DIR` nur für Tests
  auf einen Wegwerf-Ordner setzen, nie für eine zweite produktive Reihe.
- `zaehler.json` bleibt für alte Leser lesbar (Zusatzschlüssel siehe Versions-Mischung).
  `zaehler_zusatz.json`
  trägt ausschließlich die scharfe Einlass-Marke `letzter_einlass_scharf`.
  `ereignisse.jsonl` schreibt `warte_gruende` je Einlass (Zyklen je Grund),
  zusätzlich `messquelle` (`prometheus`, `psutil`, `keine`) und
  `prometheus_fehlt` bei echter Messung. Einlass-Zeilen tragen `grenze_prozent`
  (`null` bei Beobachtung); ältere Zeilen haben das Feld nicht. Log-Form 2 bleibt unverändert.
- Grafana: `ks_start_queue.prom` im vorhandenen `KS_TOR_TEXTFILE_DIR`;
  ohne Teilnehmer steht nur der letzte Stand, Stand-Alter mitlesen.

## Kleine lokale pytest-Läufe (GL-43)

Die Ausnahme bleibt: höchstens 20 verschiedene Testdateien ohne xdist fragen
nicht am Tor an. Der Riegel hängt bei regulärem Kleinlauf lediglich eine
Zahlenzeile (`pid`, `start`, `dateien`, `crc`) an `pytest_laeufe.jsonl` im selben
Ordner an, nie gelöscht oder überschrieben. Keine Zeile bei `aus`, fehlendem
Tor, CI/Worker oder Komplettlauf. Der Lastwächter ordnet die Zahl per PID,
Startzeit und Prüfsumme zu; fehlender Beleg heißt `Testdateien ?`, nicht „klein“.
Felder, Lesefenster und Grenzen: [Lastwächter](11s_lastwaechter.md#anhänge-datei-der-kleinen-pytest-läufe-gl-43-e4).

## Auswertung (GL-7b)

`python scripts/wartezeit_auswertung.py` liest das Ereignis-Log ohne Änderungen
und zeigt Wartezeit getrennt von Laufzeit je Stelle. Text, `--json` und optional
`--prom-datei`: [Aufrufe, Werte und Grenzen](11q_wartezeit_auswertung.md).
Die Auffrischung alle 5 Minuten braucht Hans' Handgriff im Monitoring-README.

## Dry-run / Notausgang

`KS_START_KOORDINATION=aus` ist der Weg ohne Warten (kein nebenwirkungsfreier
Dry-run): sofortiger Start mit lauter Meldung, Einlass-Zähler und Ereignis-Log
(`grund=aus`), ohne scharfe Marke. Nur auf Hans' Wort, nur für den einzelnen
Aufruf setzen und danach zurückbauen; **nie in die Sitzung exportieren**.
`KS_START_VORRANG=<Grund>` lässt auf Hans' Wort genau einen Start ohne Messung
an Reihe, Grenze und Pause vorbei; laut, im Log und separat gezählt.

## Risiko und Rollback

Wartende belegen den Hauptthread bis Einlass oder Prozessende; CI-Wartezeit
zählt gegen das vorhandene Job-Limit. Laufende Prozesse bleiben unberührt.
Ein Doppel-Ausfall der Lastmessung hält das scharfe Tor geschlossen (Fail-closed);
der Start wartet bis zur nächsten lesbaren Messung, gegebenenfalls unbegrenzt.
Ordnerfehler oder gestörte Sperren lassen weiterhin laut weiterlaufen (Fail-open);
eine belegte Sperre lässt reguläre scharfe Anfragen warten. Fehlende oder
alte Zustandsdateien können die Koordination umgehen. Ein Lastsenkungs-Beleg steht aus.
Die Hook-Zeitgrenze steht seit Hans' Go vom 2026-11-24 auf 600 s (Commit `0921a1eab`);
der Spinner zeigt „Helfer wartet auf Einlass (Last ab 80 %)“ (fester Text, nennt auf hans-mini nicht die
wirksame Grenze 90). Nach Ablauf startet
der Helfer weiterhin ungezählt. Vermutlich wirkt die Änderung erst in neu gestarteten
Sitzungen; das Nachladen der Settings im laufenden Betrieb ist ungeprüft.
Alte Wartende behalten ihren gespeicherten Rang bis Einlass oder Prozessende;
alte Rang-Marken wirken höchstens 75 s. Kein Umschreiben beim Ausrollen.

Rollback in einer Zeile: `SCHWELLE = None` im Modul stellt neue Prozesse auf
Beobachtung zurück (sofortiger Einlass, Messung und Zählung bleiben). Die
Default-Schwelle wird bei jeder Anfrage zur Laufzeit gelesen; bereits laufende
Prozesse aus anderen Ständen brauchen Neustart oder Rebase. Keine Zustandsdatei
löschen und keine laufende Arbeit beenden.
