# Worker-Texte mit eigenen Werten — `scripts/worker_werte.py`

## Für den Betrieb

Vorlagen können Lücken wie `@@{EIGENTUEMER_NAME}` tragen. Beim Lesen werden die
eigenen Werte eingesetzt; fehlt etwas, bricht der Aufruf mit allen fehlenden Namen,
der betroffenen Vorlage und dem Ort zum Eintragen ab, statt halbfertigen Text zu liefern.
Ohne Lücken bleibt der Text unverändert, auch ohne Werte-Dateien.

Unter `docs/worker/` dieses Repos liegen ausgelieferte Muster. Bis zum Umschalten
liest der Betrieb weiterhin die Werkstatt; der neue Ordner allein ändert den
von `werkstatt_wurzel()` gewählten Ort nicht.

## Zweck und Schnittstellen

`lesen(rel, wurzel=None)` liest UTF-8 als Bytes und erhält die Zeilenenden;
`rel` zählt ab `docs/worker/`, nicht ab der Repo-Wurzel. Absolute Pfade und `..`
sind verboten. Nur `werkstatt_wurzel()` und `werkstatt_pruefen()` aus
`scripts/worker_tafel.py` bestimmen und prüfen den Ort. Eine ausdrückliche Wurzel
wird ebenfalls geprüft. `einsetzen(text, herkunft)` ersetzt in schon gelesenem Text;
die Herkunft bestimmt außerdem die Maskierung für XML oder JSON.

```text
python scripts/worker_werte.py ausgeben zeitplan.json
python scripts/worker_werte.py ausgeben bots/ks-review.SOUL.md --wurzel <Werkstatt> --ziel <fertige-Datei>
python scripts/worker_werte.py gleichlauf --werkstatt <Werkstatt-Repo> --muster <Muster-Repo> --werte <Werte-Datei> --stand origin/main
```

`ausgeben` schreibt fertige UTF-8-Bytes nach stdout oder nach `--ziel`, ohne
Umwandlung der Zeilenenden. Das Ziel wird erst geöffnet, wenn der gesamte Text
fertig ist; bei einem fehlenden Wert bleibt auch eine bestehende Zieldatei unverändert.
Exit **0**: ausgegeben; **2**: Eingabe-, Datei- oder Wertefehler, nichts ausgegeben.
Ein Schreibfehler am Ziel ist ebenfalls Exit 2; ein Dateisystemfehler während des
Schreibens ist keine Zusicherung eines atomaren Austauschs.

`gleichlauf` liest Muster und Namensliste aus dem **Git-Index** des Muster-Repos,
nicht aus dessen Arbeitsbaum. Jede Datei unter `docs/worker/` ist ein Muster,
auch ohne Platzhalter. Ohne `@@{` werden die Bytes direkt verglichen, auch bei
Nicht-UTF-8-Dateien; mit Platzhalter erfordert der Text UTF-8, sonst nennt der
`WorkerFehler` die Datei. Geerbte Git-Ortsvariablen wie `GIT_DIR` oder
`GIT_INDEX_FILE` werden über `ks_ort_git.git_umgebung()` entfernt, damit jeder
Git-Aufruf wirklich das angegebene Repo liest.
Nicht vorgemerkte Dateien werden ebenfalls gemeldet;
ist der Index dort leer, bleibt das Ergebnis Exit 2 („nichts verglichen“). Ohne `--muster` gilt das Repo dieses Skripts.
Verglichen wird mit `git show <stand>:<pfad>` der Werkstatt, ohne Zeilenenden
umzuwandeln; der Git-Inhalt hat gewöhnlich LF. `--werte` ersetzt nur die Rechner-Datei.
Exit **0**: alle Muster gleich; **1**: Abweichung (Datei und erste Zeile), Datei nur
im Muster oder Muster nicht im Index; **2**: Abbruch oder „nichts verglichen“,
auch bei fehlender Namensliste. Die Ausgabe zählt verglichene Dateien und die
Werkstatt-Dateien, die noch nicht als Muster vorliegen. Keine Änderungen an Repos.

## Form der Dateien

Die öffentliche Liste `config/worker_werte.json` liegt neben dem Skript-Repo;
sie wird zunächst mit einer leeren Namensliste ausgeliefert. Beispiel einer späteren Liste:

```json
{"version": 1, "werte": {"EIGENTUEMER_NAME": {"zweck": "Name im Text", "vorgabe": "Erika Beispiel"}, "TICKET_REPO": {"zweck": "Meldeziel", "vorgabe": null}}}
```

Eigene Werte stehen in `worker_werte_rechner.json` in der rechnerweiten Ablage,
bestimmt durch `ablage_zustand.pfad()`, oder für den Gleichlauf in `--werte`:

```json
{"version": 1, "werte": {"EIGENTUEMER_NAME": "Erika Beispiel", "TICKET_REPO": "team/tickets"}}
```

Rechner-Wert geht vor Vorgabe. Ein fehlender oder leerer Wert (auch nur Leerraum)
führt beim Einsetzen einer genutzten Lücke zum Abbruch. Ein unbekannter Name,
eine kaputte Datei oder ein mehrzeiliger Wert führt beim Laden zum Abbruch. Namen bestehen nur aus
Großbuchstaben, Ziffern und `_`; ein anderes `@@{...}` ist ein Fehler, sonstiges
`@@` bleibt stehen. Werte mit `@@{` werden schon beim Laden abgelehnt,
auch in neutralen Vorgaben; es darf keine offene Lücke durch einen Wert entstehen.
In XML werden `&`, `<`, `>` maskiert, in JSON die Zeichen eines JSON-Strings
(Platzhalter stehen dort innerhalb der Anführungszeichen).

**Neutrale Vorgabe oder Abbruch:** Eine Vorgabe ist nur für harmlose Angaben wie
Zeitzone oder neutralen Eigentümer sinnvoll. Tickets, Meldeziele, Konten, Repos
und Pfade bekommen `null`: Ein geratener Wert könnte an ein fremdes Ziel schreiben.
**Keine Zugangsdaten** in diese Dateien eintragen.

## Risiko, Rückweg und Grenzen

Lesen und Gleichlauf verändern keine Quellen. `ausgeben --ziel` schreibt nur das
benannte Ziel; ein bestehendes Ziel wird bei Erfolg ersetzt. Rückweg: eigene
Codeänderung zurücknehmen; erzeugte Texte bei Bedarf aus gesicherter Fassung ersetzen.
Die übrigen Worker-Leser werden erst mit ihren jeweiligen Texten umgestellt;
dieses Werkzeug allein verändert noch keinen Platzhalter-freien Auftrag.

Tests: `python -m pytest tests/test_worker_werte.py` und separat
`python -m pytest tests/test_worker_werte_beispiele.py`; Kunstwerte und temporäre Repos,
keine echten Konten oder Windows-Aufgaben.
