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
sie führt alle in den ausgelieferten Mustern benutzten Namen. Beispiel der Form:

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
Ein Wert mit `--` bricht für `.xml` vor der Ausgabe mit Name und Herkunft ab, weil `--` in XML-Kommentaren verboten ist; in `.md` und `.json` bleibt es erlaubt.

**Neutrale Vorgabe oder Abbruch:** Eine Vorgabe ist nur für harmlose Angaben wie
Zeitzone oder neutralen Eigentümer sinnvoll. Tickets, Meldeziele, Konten, Repos
und Pfade bekommen `null`: Ein geratener Wert könnte an ein fremdes Ziel schreiben.
**Keine Zugangsdaten** in diese Dateien eintragen.

## Aufgaben-Vorlagen für einen anderen Rechner

Elf `*.task.xml` unter `docs/worker/` (ohne `fixdienst`) werden als Muster
mitgeliefert. Die drei Namen ohne Vorgabe sind `BERICHT_TICKET`, `NEWSFEED_TICKET`
(nur Ziffern) und `ORCA_BIN` (voller Pfad). Sie gehören in
`worker_werte_rechner.json` in der rechnerweiten Ablage: standardmäßig
`%LOCALAPPDATA%\ks-bau`, bei gesetztem `KS_ABLAGE_ORDNER` dort. Kunstbeispiel:

```json
{"version": 1, "werte": {"BERICHT_TICKET": "4711", "NEWSFEED_TICKET": "4712", "ORCA_BIN": "C:\\Beispiel\\orca.exe"}}
```

Für die Ausgabe einer Aufgabe (Zielordner vorher anlegen):

```text
python scripts/worker_werte.py ausgeben deadcode.task.xml --wurzel . --ziel _runtime/aufgaben/deadcode.task.xml
```

Für die anderen Aufgaben denselben Befehl mit ihrem Dateinamen aufrufen.
Dies setzt die eigenen Werte ein, legt aber keine Windows-Aufgabe an.
`{KS_SYSTEM_ORT}` und `KS_CURRENT_USER_PLACEHOLDER` bleiben absichtlich erhalten.
Der Orts-Abgleich setzt später den System-Ort ein; er braucht zusätzlich
`zeitplan.json` aus der Werkstatt, die erst in U5 als Muster mitgeliefert wird.
Bis U6 bleibt der Vorlagen-Ort im Betrieb die Werkstatt.

Die Start-Vorgaben übernehmen die StartBoundary der jeweiligen Werkstatt-Vorlage
als frei änderbare Vorschlagszeiten (JJJJ-MM-TTThh:mm:ss, Ortszeit), nicht die
Bauzeit dieser Muster. Liegt das Datum in der Vergangenheit, holt Windows einen
verpassten Start nach, falls `StartWhenAvailable` an ist. Für `START_NEUERUNGEN`
und `WOCHENTAG_NEUERUNGEN` stehen bewusst
`DATUM_T_UHRZEIT` und `WOCHENTAG_ERSETZEN`: Das ist lesbares XML, aber noch kein
registrierbarer Zeitplan. Vor dem Registrieren Termine und Wochentag wählen,
Konto-/Interpreter-Platzhalter und den Orts-Abgleich laut Aufgaben-Anleitung
behandeln. `WERKZEUG_ORDNER` hat die neutrale Vorgabe `Bau_System`; er betrifft
nur die zehn Worker-Aufgaben. Beim Herzschlag bleibt die Werkzeug-Kopie fest.

## Risiko, Rückweg und Grenzen

Lesen und Gleichlauf verändern keine Quellen. `ausgeben --ziel` schreibt nur das
benannte Ziel; ein bestehendes Ziel wird bei Erfolg ersetzt. Rückweg: eigene
Codeänderung zurücknehmen; erzeugte Texte bei Bedarf aus gesicherter Fassung ersetzen.
Die übrigen Worker-Leser werden erst mit ihren jeweiligen Texten umgestellt;
dieses Werkzeug allein verändert noch keinen Platzhalter-freien Auftrag.

Tests: `python -m pytest tests/test_worker_werte.py` und separat
`python -m pytest tests/test_worker_werte_beispiele.py`; Kunstwerte und temporäre Repos,
keine echten Konten oder Windows-Aufgaben.
