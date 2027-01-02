# Produkt/Papier-Sortierung — `scripts/ks_bau_sortierung.py`

W-KSBAU-3.1, Ticket #3545. Eingabe: `config/ks_bau_sortierung.json` und Git-Dateinamen; Konsument: die spätere Export-Etappe 3.2 und Abnahme A3. Bestehende Schreiber, Hooks und Settings: nicht betroffen. Dieser Katalogtext ist wegen der Aufteilung des Katalogs in Einzeldokumente eine eigene Datei.

## Zweck

Prüft die versionierte Sortier-Liste und gibt den Export-Satz aus; eine Datei ist Produkt, außer es gibt einen Grund dagegen (Regel: `regeln/bei-konzept-und-planungsarbeit/regel_oeffentlich_ist_der_normalfall_2026-12-29_ticket-5942.md`). Kein Export, keine Dateiänderung, kein Geheimnis-Scan (3.2/3.3 bleiben getrennt). Jede Datei bekommt genau eine Seite, damit Werkstatt-Unterlagen nicht versehentlich als Produkt weitergegeben werden.

## Aufruf / Dry-run

```sh
python scripts/ks_bau_sortierung.py pruefen
python scripts/ks_bau_sortierung.py liste --seite produkt
python scripts/ks_bau_sortierung.py liste --seite papier
python scripts/ks_bau_sortierung.py liste --wurzel <repo> --seite papier --art umzug_offen
python scripts/ks_bau_sortierung.py pruefen --wurzel <repo> --revision <rev> --regeln <json>
```

Alle Befehle sind rein lesend. `--wurzel` ersetzt die Wurzel aus `git rev-parse --show-toplevel`; `--regeln` ersetzt die Liste (relative Pfade gelten ab Repo-Wurzel). `--revision` liest Dateinamen mit `git ls-tree -r --name-only -z`, sonst `git ls-files -z`. Die Regeln stammen auch bei `--revision` aus der angegebenen JSON-Datei im Arbeitsbaum: ältere Revisionen brauchen eine zu ihrer Dateimenge passende Liste. Optionen sind vor und nach dem Unterbefehl erlaubt.

Neue Dateien vor der Repo-Selbstprüfung über den Ticket-Weg in den Index aufnehmen; nicht getrackte Einzelzuordnungen sind absichtlich Befunde. Das Programm ergänzt niemals still die Git-Dateimenge um unversionierte Dateien.

## Sortiervertrag / Ausgabe

Wurzelverankerte, gitignore-artige positive Globs: `*`, `?`, `[]` je Pfadkomponente; `**` als ganze Komponente für null oder mehr Komponenten; keine Negation. Fester Ausschluss vor Ausschluss der Liste vor Einzelzuordnung vor Produkt: Eine Datei ohne Muster und Zeile ist Produkt. Breite Produkt-Muster dürfen Ausschlüsse überdecken, aber niemals effektiv Produkt liefern. Mehrere Produkt-Muster sind dieselbe Seite. Ein ausdrückliches Produkt-Einzelurteil unter einem Ausschluss ist ein Befund.

Doppelte/widersprüchliche Zeilen, nicht getrackte Einzelpfade und tote Muster werden gemeldet; ohne Treffer bleiben darf nur ein `muell`-Ausschlussmuster, dessen Dateien der feste Ausschluss ohnehin trifft. Ein Produktmuster mit ausschließlich ausgeschlossenen oder einzeln als Papier zugeordneten Treffern meldet „ohne wirksamen Produkt-Treffer“.

Feste Ausschlüsse, die die JSON-Liste nicht abschalten kann: jeder `_archive`-Ordner, `docs/vorhaben`, `docs/befunde`, `docs/belege`, `_runtime`, lokale Claude-Settings sowie die Wegwerf-Formen `_wegwerf/**`, `_tmp/**` und in der obersten Ebene `graph_state*.json`, `Uebergabe.md`, `Auftrag.md`. `.claude/settings.local.json` wird der nicht exportierbaren Papier-Seite zugerechnet; das legitimiert nicht ihre Versionierung.

### Art eines Eintrags

Jeder Ausschluss und jede `papier`-Zeile trägt `art`:

| art | Bedeutung | Muster ohne Treffer |
|---|---|---|
| `muell` | wird nie ausgeliefert: Plan, Akte, Beleg, Archiv, Verlauf | erlaubt, wenn der feste Ausschluss greift; sonst Befund |
| `werkstatt` | eigene Werte und Prüfläufe der Werkstatt | Befund |
| `umzug_offen` | kommt nach `ks-bau`, ist noch nicht dort; darf vorher nicht entfernt werden | Befund |

Keine Art ist eine Löschfreigabe. `muell` heißt nur „wird nie ausgeliefert“; auch dort liegen Bestände, in die Werkzeuge noch schreiben. Fest ausgeschlossene Dateien ohne Zeile und ohne Muster mit Art gelten als `muell`.

Die exakte Einzelzeile geht vor Mustern; treffen mehrere Muster, gewinnt die schützende Art (`umzug_offen` vor `werkstatt` vor `muell`). Fehlende oder unbekannte `art` ist ein Befund von `pruefen`; `seite()` und das Landen verlangen sie nicht. `liste --seite papier --art <art>` nennt nur die Dateien dieser Art (mit `--seite produkt` Exit 2). Bei Befunden gibt `liste` nichts aus und endet mit Exit 1: Eine leere Ausgabe heißt dann nicht „nichts gesperrt“.

`pruefen` nennt Befunde und bei sauberer Prüfung Produkt-/Papier-/Gesamtzahl. `liste` liefert ausschließlich sortierte UTF-8-Dateinamen mit `/` auf stdout, Zahlen auf stderr; bei Befunden keinen partiellen Export-Satz. Bei ungeklärten Seiten werden keine freigegebenen Seitenzahlen behauptet.

## Exit-Codes

- 0: sauber.
- 1: Sortier-Befunde.
- 2: Aufruf-/Git-/JSON-/Lese-/Schemafehler. Fehlende Liste ist Exit 2, kein Ersatzwert.

Keine Zeitgrenze, Trefferdeckel oder automatische Wiederholung im Produktpfad. Git-Starts verwenden die vorhandene Stdlib-Start-Hilfe `scripts/start_hilfe.py` für `CREATE_NO_WINDOW` unter Windows.

## Risiko / Rückweg

Nur Git-Dateinamen und Regeldatei werden gelesen, keine Produkt-/Papierinhalte (insbesondere keine lokalen Settings). Die Liste ist ein Urteil, keine Geheimnisfreigabe. Inhaltlich falsche Einzelurteile werden nicht automatisch erkannt; auch eine neue Messung außerhalb von `docs/belege/` und `docs/befunde/` gilt als Produkt.

Rückweg: versionierte Sortierliste über den Ticket-Weg korrigieren und erneut prüfen; keine verschobenen, gelöschten oder erzeugten Export-Dateien zurückzuholen.

## Tests

```sh
python -m pyflakes scripts/ks_bau_sortierung.py tests/test_ks_bau_sortierung.py
python -m pytest tests/test_ks_bau_sortierung.py --durations=10 -q
```

Künstliche Dateimengen, CLI im Prozess und ein rein lesender Repo-Rauchtest `test_eigene_liste_ist_ohne_befund`, der im eigenen Repo Exit 0 und damit keinen Befund verlangt; die Datei trägt wegen der Git-Kindprozesse die begründete Marke `schwer`. Zusätzliche Regressionen prüfen Fenster-Schutz an der Prozessgrenze, doppelte Einzelzeilen, Git-Fehler → Exit 2 und vollständig verdeckte Produktmuster. Fängt nicht die inhaltliche Richtigkeit der Einzelurteile, Geheimnisse/Benutzerpfade oder die Lauffähigkeit aller Tests im späteren Export. Der Testprozess-Schutz von 120 Sekunden stammt aus Testbau H6 und beendet hängende Tests rot; er ist kein Limit des Werkzeugs.

Bekannte Export-Grenzen (Befunde, keine stillen Ausnahmen): `tests/test_ks_ort_abgleich.py::vorlagen_repo` und `tests/test_ks_umzugs_probe.py::baue_system` verwenden standardmäßig die Test-Vorlagen unter `tests/fixtures/worker_vorlagen/docs/worker`, nicht die ausgelieferten Muster. Beide Dateien bleiben als gemischte W8-Produktdateien in der Liste ausdrücklich benannt; das Vorhandensein von `docs/worker` im Repo ist für diese Test-Vorlagen keine Export-Grenze. In `ks-bau` ist `pruefen` ohne Befund: Die eigene Liste enthält nur Einzelzeilen zu hier getrackten Dateien. Jede Einzelzeile ohne Datei ist ein echter Befund, keine erwartete Export-Ausnahme. Dateien, die noch nicht hier liegen, führt die Liste der Quellkopie; deren Einträge bleiben dort erhalten. In der Liste der Quellkopie bleibt auch `REFERENZ_Park-Register.md` Papier, obwohl `park_wiedervorlage.py` und `hygiene_checks.py` es lesen; der echte Konsumentenpfad ohne Werkstatt ist hier nicht geprüft. Diese Grenzen sind vor der Export-Abnahme zu klären, nicht durch Skip oder stilles Entfernen von Tests.
