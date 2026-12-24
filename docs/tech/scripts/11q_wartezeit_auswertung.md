# Wartezeit getrennt von Laufzeit — `scripts/wartezeit_auswertung.py`

## Zweck und Aufrufe

Wie lange wartete ein Start, wie lange arbeitete er danach? GL-7b zeigt beides
je lokaler Einlass-Stelle getrennt, zusätzlich die Wartezeit wegen Rangfolge,
Last, Einschwingen und eine belegte Sperre. GitHub-Läufe stehen nicht im lokalen Einlass-Log.

```text
python scripts/wartezeit_auswertung.py
python scripts/wartezeit_auswertung.py --json
python scripts/wartezeit_auswertung.py --seit-tage 0 --log PFAD
python scripts/wartezeit_auswertung.py --prom-datei C:\prometheus\textfile\ks_wartezeit.prom
```

Ohne `--prom-datei` rein lesend (Dry-run). Vorgabe: 7 Tage, `--seit-tage 0`
liest alle Zeiten. Das Fenster gilt für Einlässe, nicht für deren Freigaben.
DuckDB muss installiert sein (`python -m pip install duckdb`; Bestand 1.5.5,
Freeze in `requirements-ci-hosted.txt`). Fehlt es oder fehlt das Log, Exit 2 mit
Grund auf stderr; leeres Log: Exit 0, „keine Laeufe“. Keine Ersatzrechnung.

## Datenvertrag und Werte

- Log-Pfad aus `startkoordination.ordner() / 'ereignisse.jsonl'`:
  `%ProgramData%\ks_startkoordination\ereignisse.jsonl`, nur gelesen.
  `KS_START_DIR` ist wie beim Erzeuger ausschließlich eine Test-Umlenkung.
- Feste DuckDB-Spalten (`read_json`, `auto_detect=false`,
  `format='newline_delimited'`, `ignore_errors=true`), unbekannte Spalten
  ignoriert, ein Snapshot pro Auswertung. Quelle: Form 1/2 des Erzeugers,
  Plan GL-7 E1. Kaputte oder nicht einordenbare Zeilen zählen als unlesbar.
  Zeilen ohne lesbaren Zeitpunkt können keinem Fenster zugeordnet werden und
  zählen deshalb im Bericht immer als ausgelassen (unlesbar).
- Scharf: `modus='scharf'` oder fehlender Modus und `grund` frei/vorrang;
  Fehler nie. Form 1 mit frei zählt vollständig zur Wartezeit.
  Bilanz: Einlass gesamt = scharf + ausgelassen (Beobachtung,
  messung_unbekannt, Fehler, unlesbar); Freigaben zählen nicht als Einlass.
- Gruppen nach `stelle`, nie nach historisch wechselndem `rang`.
  Je Gruppe Anzahl, Median, kontinuierliches p95 und Maximum in Sekunden.
  Quelle: Plan Werte und Grenzen, Quantile 0,5/0,95. Bei weniger als 20 Läufen
  liegt p95 nahe am Maximum; Anzahl mitlesen.
- Laufzeiten ausschließlich per `LEFT JOIN` über `nr` mit Form-2-Freigaben.
  NULL-Laufzeiten fehlen in den Laufzeit-Quantilen. Form 1 ohne nr:
  `n_laufzeit_nicht_zuordenbar`; nummerierter Einlass ohne Laufzeit:
  `n_ohne_laufzeit`. Doppelte nr brechen laut ab, statt Werte zu vervielfachen.
- Grund-Sekunden = Zyklen × importiertes `ZYKLUS_SEKUNDEN` (15 s,
  `startkoordination.py:101/:827/:835`); `ueber_schwelle` (Form 1) zählt wie
  `grenze`. Fehlender Grund-Key bedeutet kein solcher Zyklus.
  Ab GL-47 kommt optional `sperre_wartezeit_sekunden` hinzu, gemessen mit `time.time`.
  `sperre_wartezeit_sekunden` ist festgelegt als Zeit aller wegen belegter Sperre verworfenen Versuche und Durchläufe, samt der dabei verworfenen Messung und der Pause. Ohne die Messzeit läge sie im Rest, und `wartezeit_auswertung.py` ließe den Lauf als unplausibel aus (T18).
  Ohne Feld zählt die Sperrwartezeit als 0; ältere Zeilen werden wie bisher ausgewertet.
  Text und JSON geben die Summe plausibler Sperrwartezeiten als `s_sperre` aus,
  Prometheus als `ks_wartezeit_grund_sekunden{stelle,grund="sperre"}`.
  Rest = gemessene Wartezeit minus Zyklus-Summen minus Sperrwartezeit,
  nicht auf Gründe verteilt. Negative, nicht endliche oder die Gesamtwartezeit
  übersteigende Sperrwartezeit macht die Grund-Zerlegung ebenfalls unplausibel.
  Rest < 0 oder > 15 s: `n_unplausibel`, aus **allen** Grund-Summen entfernt,
  Wartezeit-Quantile bleiben erhalten. Der rohe Rest dieser Läufe bleibt als
  `s_rest_unplausibel` im Text/JSON sichtbar. Auch negative Zykluswerte gelten
  als unplausibel. Keine scheinpräzise Sekunden-Aufteilung.

Quellen: [geprüfter Wellen-Plan](../../../_archive/vorhaben/BAUPLAN_SYS-PCLAST-01_GL-7.md)
E1–E5; DuckDB-Doku 1.5, abgerufen 2026-11-26:
[JSON](https://duckdb.org/docs/1.5/data/json/loading_json.html),
[Python DB API](https://duckdb.org/docs/1.5/clients/python/dbapi.html).
Context7 hatte beim Abruf kein Kontingent; diese offiziellen Seiten wurden
stattdessen abgerufen. Rechnen weiterhin ausschließlich mit DuckDB.

## Monitoring, Betrieb, Risiko und Rückweg

Metriken und Windows-Aufgaben-Anleitung stehen im
[Monitoring-README](../../../tools/monitoring/README.md#wartezeit-und-laufzeit-gl-7b).
`ks_wartezeit.prom` wird mit temporärer Datei im Zielordner und `os.replace`
atomar erneuert, der Zielordner muss vorhanden sein. Alle Metriken sind Gauges
über das rollende Fenster, keine monotonen Zähler. Ohne Läufe je Stelle gibt es
nur Anzahl 0, keine Sekunden-Reihen; ohne zuordenbare Laufzeit keine Laufzeit-Reihe.
Ohne plausible Grund-Zerlegung fehlen die Grund-Reihen ebenfalls.

Beispiel 7: Einlass 240,3 s mit 16 nicht_vorne-Zyklen und Freigabe 30 s →
Warten 240,3 s, Arbeiten 30 s, Rangfolge 240 s, Rest 0,3 s. Der Test fährt
Text, JSON und atomare Prom-Ausgabe durch den echten Programmeinstieg.

Risiko: ohne den Handgriff (Windows-Aufgabe) keine regelmäßige Auffrischung;
eine alte Prom-Datei bleibt lesbar. Alter über
`time() - ks_wartezeit_auswertung_zeitpunkt_seconds` prüfen (Abnahme < 600 s,
Quelle Plan E4; Aktualisierung alle 5 min). Keine Änderungen am Einlass-Pfad,
keine neue Recording-Regel. Rückweg: Aufgabe deaktivieren, Prom-Datei
verschieben; Log und Einlass-Verhalten bleiben unverändert.

```text
python -m pytest tests/test_wartezeit_auswertung.py tests/test_monitoring_gruppen.py -q
```

## Phase je Set — `scripts/set_phase_prom.py` (GL-23 E2b)

Schwester-Werkzeug zur Wartezeit-Auswertung: speist die Zeilen „Wartet auf Hans“ und „CI läuft“ der Dashboard-Ansicht
„Phase je Set“ (`tools/monitoring/README.md`, Abschnitt „Phase je Set (GL-23)“).

```text
python scripts/set_phase_prom.py schreiben
python scripts/set_phase_prom.py trocken
```

- Quellen (nur lesend, über `wartet_marke._gh_cli()`): offene Tickets mit der Marke `wartet-auf-hans` (Grenze
  `LISTE_GRENZE` 1000, genau 1000 Treffer = laut abbrechen) und die letzten 100 Workflow-Läufe (`CI_FENSTER`). Ein Lauf
  zählt als „CI läuft“, wenn der Zweig `ticket/<nr>-…` heißt, der Status `queued`, `in_progress` oder `waiting` ist und
  das Paar (Workflow, `event`) nicht in `CI_AUSGESCHLOSSEN` steht (`pull_request`-Läufe von `ks-tests-pc`, `ks-papier`,
  `ks-gate-push` enden auf Ticket-Zweigen übersprungen; ein Handlauf `workflow_dispatch` zählt).
- Alles oder nichts: scheitert ein `gh`-Aufruf (fehlt, 60 s Zeitlimit, Fehlercode, kein JSON), bleibt die Datei
  unverändert, Exit 1 und genau eine Logzeile `[set-phase] …`. Ohne `KS_TOR_TEXTFILE_DIR`: Exit 2.
- Tests: `tests/test_set_phase_prom.py` (die `gh`-Funktion wird als Attrappe übergeben).
