# Mutationsläufe — `scripts/mutations_start.py` (GL-17D, #3458)

## Zweck und Regel

Mutation: GitHub zuerst; lokal nur über `mutations_start.py`, höchstens 5 Worker.
Der Starter stellt den **ganzen** poodle-Lauf einmal in die gemeinsame Warteschlange.
Ein direkter `poodle`-Start ohne passenden Halter wird im Clean-Run abgewiesen:
Das ist der unveränderte Probelauf vor der ersten absichtlichen Code-Veränderung.
Einzelne Mutanten werden nie abgewiesen, sonst zählte poodle die Abweisung als Treffer.

## Aufrufe und Voraussetzungen

```text
python scripts/mutations_start.py --konfig PFAD/poodle.toml --set-id 3458
python scripts/mutations_start.py --konfig PFAD/poodle.toml --set-id 3458 --worker 2
python scripts/mutations_start.py --konfig PFAD/poodle.toml --set-id 3458 --poodle PFAD/poodle.exe -- --only m.py
```

poodle muss vorhanden sein (Probe: Version 1.4.0); der Starter installiert nichts.
`--poodle` wählt das Programm, sonst sucht `shutil.which` im PATH.
Der Ordner der Konfiguration wird Arbeitsordner des Kindes und muss die aktuelle
Wurzel-`conftest.py` sowie `scripts/pytest_lastriegel.py` tragen. Textsuche nach
`pytest_lastriegel` beziehungsweise `poodle_pruefen`, kein Import aus der Kopie.
Fehlende Konfiguration, fehlende Regel oder fehlendes Programm: Exit 2, kein Einlass.
Andere poodle-Argumente stehen hinter `--`; die eigenen `-c` und `-w` stehen zuletzt,
damit weitergereichte Optionen weder Ordnerprüfung noch Worker-Deckel umgehen.
poodle-Exit wird durchgereicht; Startfehler ergeben laut Exit 2.

Kein Dry-run: der Aufruf startet echte Mutationen in poodles Arbeitskopien.
Für eine reine Hilfe `python scripts/mutations_start.py --help` aufrufen.
Risiko: stundenlange lokale Last und Belegung des ci-Platzes; Hauptweg bleibt GitHub
(Workflow gehört zu E16/#3399, nicht zu diesem Starter).
Rückweg: laufenden Starter mit Strg+C beenden; nicht hart abschießen (Rest-Lücke unten).

## Werte und Fehlerwege

- `DECKEL = 5` aus `scripts/pytest_lastriegel.py` (Hans 2026-11-06,
  SYS-PCLAST-01): Standard und Maximum; größere Anfrage wird laut auf 5 gedeckelt,
  Werte kleiner 1 sind Eingabefehler. Keine zweite Deckel-Konstante.
- `main()` in `scripts/mutations_start.py` nutzt `einlass("ci", ..., quelle="mutation_lokal",
  kind_von=("ci",))`: Rang 6, Buchung 5 Kerne (Bestand Startkoordination).
  Unter build/graph_pytest/landen entsteht ein eigener ci-Platz, unter ci kein Doppelplatz.
  Ereignis-Protokoll: `startkoordination.ordner() / "ereignisse.jsonl"`.
- Kein Gesamt-Zeitlimit; Platz bis zum Ende. poodle-eigene Mutanten-Zeitgrenzen
  werden nicht verändert (Standard `min_timeout=10`, `timeout_multiplier=10`).
- Tor-Grund `fehler`: laute Meldung, Kind bekommt `KS_START_KOORDINATION=aus`,
  weil ohne echten Halter sonst der Clean-Run scheitern würde. Grund `aus` wird vererbt.
- `Riegel.poodle_pruefen()` in `scripts/pytest_lastriegel.py` prüft ausschließlich
  `MUT_SOURCE_FILE == "None"` (poodle 1.4.0, eingebauter command_line-Runner).
  GitHub (`GITHUB_ACTIONS=true`), xdist-Worker und Hilfe/Sammeln sind frei.
  Ausschalter, fehlendes Tor-Modul oder unlesbare Elternkette/Tor lassen laut durch.
- Halter `ci`, `graph_pytest`, `landen` lassen durch; sonst Exit 3 durch die Wurzel-Hülle.
  Halter-Ordner und Ausschalter kommen aus dem Import-Schnappschuss, nicht aus der
  später von `tests/conftest.py` umgebogenen Umgebung.

Quellstand: gebaut auf `b01326157` mit Welle-D-Arbeitsänderungen; aktuelle Referenz
für `main()`, `Riegel.poodle_pruefen()` und `vorfahr_halter_stellen()` ist der
Welle-D-Diff. Prüfung: [gebaute Probe](../../belege/3458_mutation/probe_gebaut_2026-12-03.md).

## Benannte Rest-Lücken

- Altkopien ohne Wurzel-Regel: Starter lehnt sie ab, ein direkter Start dort bleibt
  ungebremst. Kopien neu aus aktuellem Zweig bilden. Fremde E15-Kopien bleiben unverändert.
- Andere Werkzeuge und eigene Runner ohne `MUT_SOURCE_FILE` werden nicht erkannt.
- Direkter poodle-Lauf unter ci/graph_pytest/landen darf durch, auch mit mehr als
  5 Workern; nur der Starter deckelt. Nachbau-Auslöser: beobachteter Fall.
- Hart beendeter Starter: Kind kann ohne Halter weiterlaufen; Mutant-Versuche
  bleiben aus Zählschutz frei. Nicht gemessen; Nachbau-Auslöser: beobachteter Fall.
- Fail-open-Fälle lassen direkte Läufe ungebremst durch, aber melden das laut.
- Wächter aus Welle C meldet ungebuchte Prozesse, bremst sie nicht; dessen Wirkung
  auf poodle-Worker ist hier nicht gemessen.
- Probe mit 2 Workern und 3 Mutanten belegt keine Laufzeit eines echten 5-Worker-Laufs.
  GitHub-Kerne, Kontingent und Job-Grenzen klärt E16. Bei poodle-Versionswechsel
  Clean-Run-Marke, Reihenfolge und Exit-Wertung erneut messen.

## Gezielte Prüfung

```text
python -m pytest tests/test_mutations_start.py tests/test_startkoordination_anbindung.py tests/test_pytest_lastriegel.py tests/test_startkoordination.py -q
python scripts/papier_check.py --files docs/tech/scripts/11r_mutations_start.md
```
