# Startkoordination — `scripts/startkoordination.py`

Schwere Starts warten ab 80 % Last nach Einlass nach Rang, dann Ankunft:
Helfer 2, Landen 3, Prüfläufe 4, Bau/Modell-CLI 5, Tests/Wecker 6
(Rangfolge Hans 2026-11-24; Wecker-Zuordnung GL-17B B6, Router-Entscheid).
Die Lastsicht liest nur; die Einlass-Stelle wartet, ohne laufende Arbeit anzufassen.

## Zweck und Verbraucher

Gemeinsame Reihe für `helfer`, `landen`, `gegencheck`, `build`, `cli_adapter`, `ci`
und `graph_pytest` (GL-2e, #2860), außerdem `wecker` (GL-17B B6).
Hans (Rang 1) fragt nie an. Kinder eines Halters fragen nicht erneut, außer unter
`wecker`: `KINDER_NICHT_BEFREIT` nimmt diese Stelle vom Standard-Durchlass aus,
damit Modell-Kinder weiter einzeln anfragen. Ein ausdrücklich gesetztes `kind_von`
bleibt unverändert. Helfer melden sich über den Helferstart-Hook an.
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
- Fail-open: `KS_START_KOORDINATION=aus` und jeder Fehler des Zustandsordners lassen
  den Block laut laufen, ohne Platz.
- Bau-System finden (Vorschlag, umstellen macht das Fremd-Projekt): `KS_SYSTEM_ORT` +
  `Bau_System`; sonst Geschwister von `Bau_System.fremd`; sonst die bisherige feste
  Konstante (`w0.py` :5124 `LANDE_STEUER_BEWERTUNG`, Bau-System-Ordner daraus) als letzter Weg; nichts gefunden oder
  `ImportError` (kein `psutil`): laute Warnung, Start ohne Einlass.
- Kosten: Import 0,09 bis 0,13 s und 127 Module einmal je Prozess (Messung GL-45 Runde 2);
  nicht Standardbibliothek: `startkoordination` selbst, `lastsicht`, `runner_namen`, `tor_metrik`, `psutil`.
  Nicht belegt: andere Rechner, Verbraucher ohne Python/`psutil`, Strg-C-Verhalten.
- Probe: `tests/test_startkoordination_engine.py` (Sonde aus fremdem Ordner, `KS_START_DIR`
  im Wegwerf-Ordner, nie gegen `%ProgramData%\ks_startkoordination`).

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
  Pause nur nahe der Grenze: CPU + `EINSCHWING_HUB_PROZENT = 32.4` ≥ Schwelle
  (E0 L4, 62,1 → 94,5 %); bei 80 % ab 47,6 % CPU. Rang 2/3/4: Pause 0 s,
  Rang 5/6: 75 s nach gleichem oder höherem Rang (GL-2e, bisherige Pausen je Stelle).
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
- `zaehler.json` bleibt für alte Leser unverändert. `zaehler_zusatz.json`
  trägt ausschließlich die scharfe Einlass-Marke `letzter_einlass_scharf`.
  `ereignisse.jsonl` schreibt `warte_gruende` je Einlass (Zyklen je Grund),
  zusätzlich `messquelle` (`prometheus`, `psutil`, `keine`) und
  `prometheus_fehlt` bei echter Messung. Log-Form 2 bleibt unverändert.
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
Ordner-/Sperrfehler lassen weiterhin laut weiterlaufen (Fail-open); fehlende oder
alte Zustandsdateien können die Koordination umgehen. Ein Lastsenkungs-Beleg steht aus.
Die Hook-Zeitgrenze steht seit Hans' Go vom 2026-11-24 auf 600 s (Commit `0921a1eab`);
der Spinner zeigt „Helfer wartet auf Einlass (Last ab 80 %)“. Nach Ablauf startet
der Helfer weiterhin ungezählt. Vermutlich wirkt die Änderung erst in neu gestarteten
Sitzungen; das Nachladen der Settings im laufenden Betrieb ist ungeprüft.
Alte Wartende behalten ihren gespeicherten Rang bis Einlass oder Prozessende;
alte Rang-Marken wirken höchstens 75 s. Kein Umschreiben beim Ausrollen.

Rollback in einer Zeile: `SCHWELLE = None` im Modul stellt neue Prozesse auf
Beobachtung zurück (sofortiger Einlass, Messung und Zählung bleiben). Die
Default-Schwelle wird bei jeder Anfrage zur Laufzeit gelesen; bereits laufende
Prozesse aus anderen Ständen brauchen Neustart oder Rebase. Keine Zustandsdatei
löschen und keine laufende Arbeit beenden.
