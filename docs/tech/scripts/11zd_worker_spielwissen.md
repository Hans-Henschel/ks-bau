# Spielwissen-Abgleich — `scripts/worker_spielwissen.py` (W8-E1, #5820)

- **Zweck:** vergleicht Versionsangaben aus `spielwissen`-Blöcken mit ihren Quellen. Die Sammlung wird ausschließlich gelesen. Eine neuere Version ist ein Hinweis zur Quellenprüfung durch eine Ticket-Sitzung, kein automatischer Nachzug. Tags ohne Release und fehlerhafte Anbieterangaben können weiterhin Falschmeldungen erzeugen.
- **Ort:** `werkstatt_wurzel()` aus `scripts/worker_tafel.py` bestimmt Sammlung und Zuordnungsdatei: `docs/referenz/REFERENZ_Spiele-Wissen*.md` und `docs/worker/spielwissen_quellen.json`. Kein fester Benutzerpfad. Ein fehlender oder unlesbarer Zuordnungsbestand beendet den Lauf laut.
- **Aufruf:** `python scripts/worker_spielwissen.py [--json] [--nur-pruefen] [--stand '<JSON>']`. Einrichtung durch die zuständige Sitzung: `python -m pip install -r requirements-worker.txt`, nicht durch dieses Skript. Es nutzt das Python des Starters (`sys.executable`) für `nvchecker`.
- **Trockenlauf:** `--nur-pruefen` führt die Quellenabfragen weiterhin aus, schreibt aber wie der normale Direktaufruf weder Sammlung noch Ablage noch Kommentare. Es übernimmt die empfangene Frist-Kennung, schließt nichts und gibt ohne empfangene Kennung bei überfälligen Einträgen die Kennung des laufenden Monats aus. Ein Direktaufruf ist kein Offline-Modus.
- **Beispiel:** `python scripts/worker_spielwissen.py --json --nur-pruefen --stand '{"frist":"Frist 180 Tage, Stand 2026-12"}'`. Unter PowerShell die JSON-Zeichenfolge als ein Argument übergeben. Ausgabe: genau ein JSON-Objekt auf stdout, Fehlerhinweis auf stderr.
- **Ergebnis:** `melden`, `uebersprungen`, `warnungen`, `klartext`, `eingeschraenkt`, `staende`, `schliessen`, `nicht_pruefbar`, `ueberfaellig`, `zaehler`. Jede Versionsmeldung nennt Eintragskennung, alte und neue Version, ursprüngliche Quelle, `abruf` und Lauf-Abrufdatum. Die Fall-Kennung trägt die neue Version, nicht das Laufdatum. Aktuelle Werte bleiben still; kleinere oder nicht vergleichbare Werte stehen unter „nicht prüfbar“. Fehlende Versionen haben keine Versionsprüfung, unterliegen aber der Frist.
- **Frist:** strikt mehr als 180 Tage seit `geprueft`, Quelle: Plan Entscheid 4 (⚠ BAUCH). Eine Sammel-Meldung pro Monat: `Frist 180 Tage, Stand JJJJ-MM`. Kennungen stehen kompakt im Klartext, nicht in tausend Einzelfällen. `staende.frist` geht über den Starter zum nächsten Lauf; ein abweichender früherer Stand wird in `schliessen` genannt, niemals der aktuelle. Ohne Überfällige ist `staende` leer (im Prüflauf bleibt ein empfangener Stand erhalten).
- **Quellen:** zuerst ausdrückliche Zuordnung, sonst Adressenreihenfolge aus `quelle:`; nackte GitHub-Repos zuletzt. npm, Unity-Register (`jq`), PyPI, crates.io, NuGet (`jq`) und GitHub-Tags. NuGet-Namen werden kleingeschrieben, Vorabfassungen herausgefiltert. Für Git-Tags bestimmt das passende stabile Tag der Bestandsversion Vor-/Nachsatz. Expliziter Tag-Link gewinnt, sonst kürzestes Tag. Ein Vorab-Tag wird nie Form-Tag. Bei mindestens zwei Zahlenabschnitten zählen einteilige Zeiger-Tags nicht; die übrige Abschnittszahl bleibt frei.
- **Nummern:** erstes Wort; bei eingebettetem `Schema X` oder `Unreal Engine X` das X. `v`, `-stable`, abschließende Satzzeichen werden entfernt. Numerische Abschnitte mit höchstens einem Buchstaben-Anhang samt Ziffern (etwa Unity `6000.7.0f1`) bleiben zulässig. Vorabfassungen sind nicht vergleichbar. Die neueste Version wählt `nvchecker`; auch der Paarvergleich verwendet dessen `sort_version_keys['parse_version']`, nicht einen eigenen Sortierer. Am Ende angehängte Nullen zählen bei regulären Versionsnummern nicht.
- **Grenzen (Wert · Quelle · Folge):** 60 s je Tag-Vorabruf und HTTP-Abfrage · Plan „Wo die Vorlagen nicht gelten“ und `nvchecker_source.cmd.run_cmd` 2.21 · hängende Quellen werden als Ausfall genannt. 20 parallele Abrufe · Messvorlage `nm_gen_frei.py.txt` und `nvchecker.core` 2.21 · begrenzt Last, nicht Eintragszahl. `GIT_HTTP_LOW_SPEED_LIMIT=1` und `GIT_HTTP_LOW_SPEED_TIME=60` · derselbe Plan · Git bricht nach ausbleibendem Datenfluss ab (Wirkung bei echtem Stillstand ungemessen). Kein Gesamt-Timeout für lebende `nvchecker`-Läufe.
- **Prozessschutz:** vorhandene Helfer `prozessgruppe_kwargs()`, `kill_baum()` und `verborgen_kwargs()`. Ein Timeout des Tag-Vorabrufs beendet den Prozessbaum, nicht nur den direkten Prozess. Unbestätigtes Baum-Ende ist ein lauter Gesamtabbruch. Temporäre Ausgabedateien vermeiden gehaltene PIPEs. Unter Windows laufen auch die von `nvchecker` über asyncio gestarteten Kinder ohne sichtbares Fenster. Beide Werkzeuge bekommen nichtinteraktive Git-Umgebung, leeren Credential-Helfer und leeres askPass; `GIT_ASKPASS`/`SSH_ASKPASS` werden entfernt. UTF-8 für Ein-/Ausgabe und temporäre Dateien.
- **Keine Zugangsdaten:** kein GitHub-Token, kein Keyfile. Ergänzender Schutz am Fremdwerkzeug: `nvchecker.util.KeyManager(None)` liest in Version 2.21 trotzdem `~/.netrc`. Der Python-Adapter deaktiviert genau diesen Leser vor dem Aufruf, mit explizit leeren Hosts; kein Wegwerf-HOME, keine Zugangsdaten werden geöffnet. Beleg: offizielle Quelle `https://raw.githubusercontent.com/lilydjwg/nvchecker/v2.21/nvchecker/util.py`, Abschnitt `KeyManager` (beim Bau abgerufen).
- **Ausfälle/Exit:** 0 = verwertbarer Lauf, auch bei Abweichungen oder einzelnen Ausfällen; 1 = fehlendes Pflichtpaket, Zuordnungsdatei unlesbar, kein Block, keine Quelle mit einem Wert oder nicht auswertbarer Werkzeugstand. Einzelne Abruf-Ausfälle stehen mit genau `quelle`, `grund`, `auswirkung` in `eingeschraenkt` und unter „nicht prüfbar“. Einträge ohne Nummer/Quelle oder ohne Form-Tag erzeugen allein keine Einschränkung. Fehlender Regex-Treffer wird als leerer Abruf ausgewiesen. Die gelieferten Werte entscheiden über Teilerfolg, nicht allein der Exit-Code von `nvchecker`.
- **Risiko:** lesende Netzlast und Quellenfehler, nicht Sammlungsschreibzugriff. Tag-Listen werden vorab und erneut durch `nvchecker` gelesen (bewusste Planentscheidung). Keine lokale Meldungsdatenbank, kein Zeitplaner, kein Versand. Der Starter prüft die Kommentargrenze von 65536 Zeichen laut; das Skript kürzt keine Befunde still.
- **Rückweg:** diese Code-/Dokuwelle zurücknehmen; kein Rückschreiben in die Sammlung erforderlich. Die Routine anzuschließen oder einzuschalten ist W8-E2 und nicht Bestandteil dieses Skripts.
- **Test:** `python -m pytest tests/test_worker_spielwissen.py --durations=10`; offline mit temporärer Sammlung, ersetzt wird `nvchecker` an der Aufrufgrenze. Enthält echten Prozessbaum-Test und die echten Ergebnisprüfer von Starter/Ablage. Kein Live-Quellennachweis.

## Form der Zuordnungsdatei

Ein JSON-Objekt `Kennung -> nvchecker-Felder`, keine zweite Merkliste. Die neun Sonderfälle aus Entscheid 2 liegen als Übergabedatei `_runtime/5820/spielwissen_quellen.json` bereit und werden erst bei der Landung im anderen Repo nach `docs/worker/spielwissen_quellen.json` übernommen. Dieses Skript legt die Datei dort nicht an und ersetzt eine fehlende Datei nicht durch Standardwerte.

```json
{
  "SW-T03-28": {
    "source": "jq",
    "url": "https://registry.npmjs.org/electron",
    "filter": ".\"dist-tags\".latest"
  },
  "SW-T03-09": {
    "source": "httpheader",
    "url": "https://github.com/abarichello/godot-ci/releases/latest",
    "header": "Location",
    "regex": "releases/tag/([0-9.]+)(?:-stable)?$",
    "follow_redirects": false
  }
}
```

Felder werden unverändert in temporäre TOML geschrieben. Das ist vertrauenswürdige Projektkonfiguration, keine ausführbare Eingabe aus der Sammlung. Die mitgelieferten Sonderfälle verwenden nur `regex`, `jq` und `httpheader`. Zusätzliche `git`-Zuordnungen müssen auf ein nacktes HTTPS-GitHub-Repo zeigen; Shell-Zusätze sind unzulässig.
