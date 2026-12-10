# Referenz — Testbaum-Erfassung (SYS-PCLAST-01 W3-E1)

> **Stand:** dauerhaft gültig (Referenz, kein Datum) · **Quelle:** `BAUPLAN_SYS-PCLAST-01_W3-E1_Erfassung.md` (archiviert mit #1437) · **Code:** `scripts/testlast_erfassung.py`

**Laien-Kurz:** Beim lokalen Runner-Test zählt ein Beobachter die CPU-Zeit des ganzen Testbaums (Test-Wurzel und alle Kinder) mit und schreibt sie als Messwerte `ks_testbaum_*` für Prometheus. So sieht man, wie viel Last die Tests wirklich erzeugen, auch bei sehr kurzen Prozessen, die der normale Scrape verpasst.

**Technik:** Ein Beobachter hält einen nicht vererbten Windows-Job-Handle um den suspendierten pytest-Root, fragt das Job-Accounting ab und veröffentlicht einen Summenzähler je Runner.

## Warum (Diagnose)

Bei kurzlebigen Python-Prozessen ging CPU verloren: von 145 Python-Identitäten hatten 115 keinen Exporter-Scrape (Messung 2026-11-09, 88,5 s, 44 Snapshots). Quelle: Plan §Dauerhafter Diagnosebeleg.

## Werte und Grenzen

- **10^7 Ticks/s** (100 ns): `scripts/testlast_erfassung.py:40`. 1 CPU-s pro Wandsekunde = ein belegter Kern, nicht 100 % Host-Last.
- **Nur `BREAKAWAY_OK` (2048):** `scripts/testlast_erfassung.py:260`. Keine Vollständigkeit für ausbrechende Kinder (WMI/Breakaway); Anzeige nennt das: `scripts/testlast_erfassung.py:42`.
- **„final“ nur bei `ActiveProcesses==0`:** `scripts/testlast_erfassung.py:163-164,185-187`. Sonst Untergrenze, Grund `aktive_kinder_beim_rootende`. `ActiveProcesses==0` belegt nur das Ende der Job-Mitglieder, nicht die Abwesenheit ausgebrochener Kinder.
- Kein Laufzeitlimit, keine automatische Tötung (Lebenszeichen vor Stoppuhr).

## Transport- und Metrikvertrag

- **Textfile-Pfad:** `C:/prometheus/textfile` (windows_exporter 0.31.8, Textfile-Sammler); Pfad wird dem Beobachter über `--textfile-dir` übergeben (`scripts/testlast_erfassung.py:329`).
- **Persistenz:** je Runner (`ks-pc`, `ks-pc-2`) ein JSON-Snapshot `ks_testbaum_<runner>.state.json` (autoritativ, `atomic_write_json`, `scripts/testlast_erfassung.py:120`); die `.prom` wird nur daraus gerendert. Kein Delta wird zweimal addiert; negative Differenz oder fehlendes Feld ist Fehler, kein Clamp.
- **Ausgabeschema:** Counter `ks_testbaum_cpu_seconds_total` (Labels `ursprung`, `runner`, `mode=user|kernel`); Gauges `ks_testbaum_erfasst_zeitpunkt_seconds`, `ks_testbaum_generation_zeitpunkt_seconds`, `ks_testbaum_aktiv`, `ks_testbaum_erfassung_vollstaendig` (0/1; 0 heißt unvollständig, nicht null Last). Jede Datei trägt gleiche `# HELP`-Zeilen (`scripts/testlast_erfassung.py:33-39`), sonst verwirft der Exporter eine der beiden Runner-Dateien (Beleg `docs/belege/pclast/gegenprobe_a4_ergebnis.md:12`).
- **Frische-Vertrag:** Aktualisierung im vorhandenen 15-s-Takt (`scripts/testlast_erfassung.py:41`) plus Start und Ende; 60-s-Rate ist nur ein geglätteter Schätzer, die Endsumme der exakte Beleg. Nach zwei ausgebliebenen Updates (30 s, Entwurfswahl) gilt die aktive Messung als veraltet; kein TTL, keine geschätzten Zahlen.

## Falle

`utils.atomic_write_text` nie direkt auf eine `.prom`-Datei anwenden: es erzeugt `.prev.prom`, der Collector liest beide (doppelte Serien). Richtig: vollständig nach `ks_testbaum_<runner>.publish.txt` schreiben, validieren, dann `os.replace` auf die einzige `.prom` (`scripts/testlast_erfassung.py:111,129,134`).

## Job-Praxisbeleg (ein Lauf, 2026-11-09)

- Windows bewahrt die Ende-CPU beendeter Kinder; geschachtelte Jobs funktionieren (Kind weist sich vor dem Enkel einem zweiten Job zu); Enkel landen in beiden Jobs.
- Summe Job = Summe der Prozesshandles (6 093 750 Ticks, Differenz 0).
- Das Kind verbrauchte vor dem Self-Assign schon 2,5·10^6 Ticks: kein gemessener Verlust, aber die Lücke ist sichtbar.
- Ungeprüft: NetworkService/Runner-Kette, WMI- und echte Breakaway-Kinder, pytest-/xdist-Signalbehandlung, Beobachterausfall.
