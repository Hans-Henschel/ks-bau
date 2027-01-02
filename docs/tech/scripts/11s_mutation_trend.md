# Mutations-Trend — `scripts/mutation_trend.py` und `ks-mutation-trend.yml` (#3399, E16 von #3236)

## Zweck

Jeden Sonntag misst GitHub, wie viele absichtlich eingebaute Fehler die Tests ausgewählter Skripte bemerken,
und schreibt das Ergebnis als Verlauf fort. Gemessen wird nur auf GitHub-hosted Runnern; lokale
Mutationsläufe sind verboten (Hans' Wort über Chef #867, 2026-12-03).
**Kein Tor, kein Zielwert, keine Ampel:** Der Workflow blockiert nichts und steht in keiner Pflicht-Prüfung.

Technik: `.github/workflows/ks-mutation-trend.yml` fährt poodle 1.4.0 je Ziel in einem eigenen Windows-Job.
Jeder Job schreibt eine Verlaufszeile; der Job `trend` hängt die Zeilen an den Verlauf des jüngsten
früheren Laufs mit unabgelaufenem Artefakt `mutation-trend` (gleich, wie dieser Lauf ausging) und zeigt die Tabelle in der Lauf-Zusammenfassung.

## Ziele

Ein Ziel ist eine Datei `config/mutation/<ziel>.toml` (Form wie die E15-Akte
`docs/belege/sys-test-reno-01/mutation_ausgangswert_2026-12-02.md`):

- `schrumpf_pruefung`: `scripts/schrumpf_pruefung.py` gegen `tests/test_schrumpf_pruefung.py`, wöchentlich.
- `welle_merge_schmal`: `scripts/welle_merge.py` gegen die drei Testdateien der schmalen Auswahl, wöchentlich.
- `welle_merge_voll`: `scripts/welle_merge.py` gegen die 14 Testdateien; verworfen (Entscheid Mini #3236, 2026-12-04): Laufzeit über 360-min-Job-Limit, poodle ohne Aufteilung; nur noch Hand-Start auf eigenes Risiko, endet voraussichtlich als kein_bericht.
- `ticket_sitzung`: `scripts/ticket_sitzung.py` gegen die acht `tests/test_ticket_sitzung*.py`; verworfen (Entscheid Mini #3236, 2026-12-04): Laufzeit über 360-min-Job-Limit, poodle ohne Aufteilung; nur noch Hand-Start auf eigenes Risiko, endet voraussichtlich als kein_bericht.

Die zwei langen Ziele überschreiten nach der E15-Schätzung (653 min bzw. rund 55 h bei 23 Workern) das
GitHub-Job-Limit von 360 min; ein Lauf endet dann voraussichtlich als Zeile `kein_bericht`.

## Aufrufe

```text
python scripts/mutation_trend.py eintragen --ziel schrumpf_pruefung --bericht bericht.json --dauer-s 198 --commit <sha> --verlauf zeile.jsonl
python scripts/mutation_trend.py zusammenfuehren --verlauf verlauf.jsonl --neu zeile-a.jsonl zeile-b.jsonl
python scripts/mutation_trend.py zeigen --verlauf verlauf.jsonl [--md summary.md]
python scripts/mutation_trend.py eintragen --ziel schrumpf_pruefung --budget-gesperrt --commit <sha> --verlauf zeile.jsonl
python scripts/mutation_trend.py eintragen --ziel schrumpf_pruefung --job-ausgefallen --commit <sha> --verlauf zeile.jsonl
python scripts/mutation_trend.py budget --arbeit <ordner> --ausgabe $GITHUB_OUTPUT [--summary $GITHUB_STEP_SUMMARY]
python scripts/mutation_trend.py kosten --repo <owner/repo> --lauf <run-id> [--md $GITHUB_STEP_SUMMARY]
gh workflow run ks-mutation-trend.yml -f ziele=welle_merge_voll
```

Nur Standardbibliothek. Exit 0 bei Erfolg, auch wenn eine Zeile `kein_bericht` oder `unlesbar` geschrieben wird;
Exit 2 bei Aufruffehler, unlesbarem Verlauf oder Schreibfehler (Pfad und Grund auf stderr). Kein Dry-run nötig: `eintragen`, `zusammenfuehren` und `zeigen` schreiben nur in die
genannten Dateien; `budget` und `kosten` lesen über `gh` (nur lesend) und schreiben nur in `--arbeit`, `--ausgabe` und `--summary` bzw. `--md`. Rückweg: Verlaufsdatei aus dem Artefakt eines früheren Laufs holen.

## Verlaufszeile

Felder: `datum` (UTC), `commit`, `ziel`, `mutanten`, `getoetet`, `ueberlebt`, `zeitueberschreitung`, `fehler`,
`quote` (= getötet / Mutanten), `dauer_s`, `status` (`ok` · `kein_bericht` · `unlesbar` · `budget_gesperrt` · `job_ausgefallen`).
Quelle der Zahlen: `summary` des poodle-JSON-Berichts (`trials`, `found`, `not_found`, `timeout`, `errors`;
`TestingSummary` in `poodle/data_types/data.py`, poodle 1.4.0). Fehlt der Bericht oder ist er unlesbar, steht die
Zeile trotzdem da, mit leeren Zahlen und lauter Meldung auf stderr. `zusammenfuehren` nimmt eine Zeile mit gleichem
`datum`+`ziel`+`commit` nur einmal. `zeigen` zeigt je Ziel die letzten 30 Einträge und „Δ Quote zum Vorlauf“
in Prozentpunkten; hat der vorige Eintrag keine Quote, steht „–“. `budget_gesperrt` heißt: die Budget-Sperre
hat die Messung dieses Laufs verhindert; Zahlen und Dauer sind leer. `job_ausgefallen` heißt: der Mess-Job
des Ziels hat keine Zeilen-Datei hinterlassen (Runner verloren, Job abgebrochen); der Job `trend` trägt die Zeile im
Schritt „Ausgefallene Mess-Jobs vermerken“ für jedes geplante Ziel ohne angekommene Datei nach und meldet es laut
(`::warning::` und Summary). Zahlen und Dauer sind leer.

## Budget-Sperre (Mini #1321)

Der Job `vorbereiten` liest vor jeder Messung den Sperr- und Budgetstand, mit denselben Bausteinen wie
`ks-tests-pc.yml`: `scripts/ci_testweg.py` (`stand-summe`, `sperre-gegenprobe`, `sperre_zustand`, `waehle` mit Weg
`github`), derselben Variablen `vars.KS_HOSTED_BUDGET_USD` und derselben Schwelle `BUDGET_SCHWELLE` (90 %).
Die Orchestrierung (`gh`-Abrufe, Aufruf der ci_testweg-Unterbefehle) steht in `mutation_trend.py budget`, damit sie
testbar ist; eine zweite Entscheidungslogik gibt es nicht.

Weil Mutationsläufe lokal verboten sind (Chef #867), gibt es keinen Ausweichweg: kommt aus `waehle` der Weg
„lokal“, wird **nicht gemessen** und das wird laut.

| Stand | Folge |
|---|---|
| Summe ≥ 90 % von `KS_HOSTED_BUDGET_USD`; von GitHub abgelehnt (Sperre); Budget ungültig | `messen=nein`, Matrix `[]`, Job `messen` entfällt, Summary-Zeile mit Grund und `::warning::`, `trend` trägt je Ziel eine Zeile `budget_gesperrt` ein |
| Budget gesetzt, Stand nicht lesbar oder kein Stand vorhanden (`gh`-Fehler, Artefakt unlesbar, erster Lauf) | wie gesperrt (fail-safe beim Geld, wie „lokal“ bei ks-tests-pc); Grund nennt den Fehler |
| `KS_HOSTED_BUDGET_USD` leer | gemessen, mit Warnung „keine Budgetsperre“ (wie ks-tests-pc); eine von GitHub gemeldete Sperre gilt trotzdem |
| Sperrstand unbekannt (Gegenprobe nicht lesbar), Budget gesetzt und Stand ok | gemessen mit Warnung (wie ks-tests-pc bei manuellem Weg `github`) |
| Stand frei, Summe unter Schwelle, Budget gesetzt, keine Warnung aus `waehle` | gemessen, nur Summary-Zeile „Budget-Prüfung: Messung läuft“, **kein** `::warning::` |

Hinweis: Ein leeres `matrix` allein würde GitHub mit Fehler abbrechen; deshalb trägt `messen` zusätzlich
`if: needs.vorbereiten.outputs.matrix != '[]'`. Fehlt die Ausgabe des Budget-Schritts, gilt `[]` (nicht messen).
Grenze: Die Minuten dieses Workflows fließen **nicht** in die Kette `ks-hosted-stand` (`stand-sammeln` gehört zu
`ks-tests-pc.yml`); der Budgetstand sieht die Mutations-Minuten daher erst, wenn jemand sie dort einträgt (offen, nicht Teil dieser Etappe).

## Kosten je Lauf

Der letzte Schritt von `trend` (`kosten`) liest die Jobs des Laufs (`filter=all`) und schreibt in die Summary: volle
Roh-Minuten je Job (aufgerundet, `ci_testweg.rohminuten`), Kosten mit `SATZ_USD_JE_MIN` (0,010 $/min, eine Quelle, ein
Satz für alle Jobs, daher für Linux-Jobs eine Obergrenze), die Summe und die Hochrechnung „je Monat bei 4,35 Läufen“ (52,14 Wochen / 12, gerundet; wöchentlich)
(Lauf-Kosten x 4,35). Der noch laufende Job `trend` zählt bis jetzt. Kann `gh` die Jobs nicht liefern, steht
„Kosten nicht lesbar“ mit Grund in der Summary (Exit 0; ein Kosten-Fehler darf den Verlauf-Upload nie verhindern, deshalb
läuft der Schritt nach „Verlauf sichern“).

Gemessen am 2026-12-04 (Lauf 47228371770): `messen schrumpf_pruefung` 67,5 min Windows = 68 volle Minuten = 0,68 $ bei
0,010 $/min; `vorbereiten` und `trend` (ubuntu) je rund 5 min. Rechnung, keine Abrechnung.

## Werte und Grenzen

- Job-Timeout 345 min, poodle-Schritt 320 min, unter dem GitHub-Job-Limit 360 min: so wird die Zeile
  `kein_bericht` noch geschrieben, statt dass GitHub den Job hart abbricht.
- poodle-Worker = `max(1, NUMBER_OF_PROCESSORS - 1)` des Runners (Flag `-w`); die Konfigurationen tragen keine feste Zahl.
  Quelle: Annotation „The hosted runner lost communication with the server“ bei `messen schrumpf_pruefung` in den Läufen
  47345536673 und 47362130423 (mit `-w` = alle Kerne). Folge: Lauf langsamer, Messwerte gleich; ob es den Verlust
  verhindert, ist bis zum nächsten echten Lauf ungemessen.
- `file_copy_flags = 16704` (mit DOTGLOB): sonst fehlen `.github/` und `.mergify.yml` in poodles Arbeitskopien;
  `.git/**` wird bei `schrumpf_pruefung` nicht mitkopiert; `welle_merge_*` und `ticket_sitzung` kopieren `.git` mit,
  weil `scripts/wurzeln.py` in der Arbeitskopie ein eigenes Git verlangt (Lauf 47228371770).
- Verlauf-Artefakt `mutation-trend` 90 Tage: Standard-Aufbewahrung des Repos und damit Obergrenze, solange die
  Repo-Einstellung nicht erhöht ist (private Repos bis 400 Tage). Ohne Lauf mit Artefakt binnen 90 Tagen
  reißt die Kette; der Verlauf beginnt neu und die Zusammenfassung sagt es.
- Schritt „Alten Verlauf holen“ trennt zwei Fälle: Gibt es kein nicht abgelaufenes Artefakt
  `mutation-trend` aus einem früheren Lauf (Quelle: `gh api .../actions/artifacts?name=mutation-trend`, jüngstes
  `created_at`, aktueller Lauf ausgenommen), beginnt der Verlauf neu und die Summary sagt es. Scheitert
  dagegen ein `gh`-Aufruf selbst (Netz, API), scheitert der Schritt laut; der Upload eines neuen, verkürzten
  `mutation-trend` entfällt, der nächste Lauf findet den alten Verlauf noch, und die Zeilen-Artefakte
  `mutation-zeile-*` des Laufs (7 Tage) bleiben erhalten.
- `verlauf_lesen` prüft Feldnamen und Feldtypen (Texte `str`; Zahlen ganze Zahl bzw. Zahl, bei `status` ≠ `ok`
  `null`); ein Verstoß ist „Verlauf unlesbar“ mit Zeilennummer, Exit 2.
- Werkzeug-Pin: `pytest==9.2.0` (Version des E15-Ausgangswerts, `docs/belege/sys-test-reno-01/
  mutation_ausgangswert_2026-12-02.md`), `poodle==1.4.0`; so bleiben die Trend-Zahlen vergleichbar.
- Scheitert ein `messen`-Job, läuft `trend` trotzdem (`always()`), und sein Verlauf-Artefakt setzt die Kette fort;
  nur wenn `trend` selbst scheitert, fehlt der Upload und die Zeilen des Laufs fehlen im nächsten Verlauf.
- Die Zahlen schwanken zwischen Läufen (E15: zwei Mutanten bei `schrumpf_pruefung`); ein Δ ist kein Urteil.
- Das Repo ist privat: Actions-Minuten zählen, Windows-Minuten doppelt.

## Gezielte Prüfung

```text
python -m pytest tests/test_mutation_trend.py -q
python scripts/papier_check.py --files docs/tech/scripts/11s_mutation_trend.md
```
