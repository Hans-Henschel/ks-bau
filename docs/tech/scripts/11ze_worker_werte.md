# Worker-Texte mit eigenen Werten — `scripts/worker_werte.py`

## Für den Betrieb

Vorlagen können Lücken wie `@@{EIGENTUEMER_NAME}` tragen. Beim Lesen werden die
eigenen Werte eingesetzt; fehlt etwas, bricht der Aufruf mit allen fehlenden Namen,
der betroffenen Vorlage und dem Ort zum Eintragen ab, statt halbfertigen Text zu liefern.
Ohne Lücken bleibt der Text unverändert; die Orts-Wahl prüft trotzdem den Rechner-Schalter.

Unter `docs/worker/` dieses Repos liegen ausgelieferte Muster. Ohne Schalter
liest der Betrieb weiterhin die Werkstatt. Die bloße Installation schaltet nichts um.

## Text-Ort je Rechner: vorbereiten, prüfen, zurückschalten

`text_ort` steht **neben** `werte` in `worker_werte_rechner.json`, nicht darin.
Die Datei gilt je Windows-Konto, nicht fuer alle Konten desselben Rechners.
Ablage: `%LOCALAPPDATA%\ks-bau`, bei gesetztem `KS_ABLAGE_ORDNER` dort
(`ablage_zustand.pfad('worker_werte_rechner.json')`). Fehlende Datei, fehlendes
Feld oder `"text_ort": "werkstatt"` bedeuten wie bisher. `"werkzeug"` wählt das
Repo des laufenden Skripts mit `docs/worker`; jeder andere Wert oder eine kaputte
Datei bricht laut ab. Bei falschem Wert nennt der Fehler Datei, Feld und beide erlaubten Werte.

1. Vor dem Anlegen prüfen, ob die Rechner-Datei schon existiert. Eine vorhandene
   Datei zuerst sichern, nie blind überschreiben. Keine Zugangsdaten eintragen.
2. Die eigenen Werte **einmalig** aus `config/worker_werte_werkstatt.json` der
   eigenen Werkstatt kopieren (Objekt mit `version: 1` und `werte`). Für einen
   fremden Betrieb sind das dessen eigene Angaben; keine fremden Werte übernehmen.
   Zuerst ohne Schalter ablegen. Es gibt keinen automatischen Werte-Abgleich:
   spätere Änderungen selbst nachtragen; fehlende Namen treffen nur die benutzende Routine.
3. Mit `gleichlauf --werkstatt <Werkstatt-Repo>` prüfen (Muster vorher im Git-Index),
   zusätzlich die `werte`-Objekte der beiden Dateien direkt vergleichen: gleiche
   Namen und Inhalte. Einseitige Muster-Dateien gesondert lesen, nicht übergehen.
4. Erst danach `"text_ort": "werkzeug"` neben `werte` eintragen. Im neuen Prozess
   `python -c "import sys; sys.path.insert(0, 'scripts'); from worker_werte import text_wurzel, werkstatt_wurzel; print(text_wurzel(werkstatt_wurzel()))"`
   aus dem Werkzeug-Repo ausführen: erwartet dessen Wurzel. Mit `ausgeben <Anleitung.md>`
   den fertigen Text prüfen. Das startet keine Routine und legt keinen Wecker an.
5. Rückweg: `"text_ort": "werkstatt"` eintragen und die Orts-Ausgabe wiederholen:
   erwartet Werkstatt. Wirkt beim nächsten Aufruf, ohne Neustart. Alte Texte bis
   zur Betriebsabnahme behalten. Der Bau selbst legt keine Rechner-Datei an und schaltet keinen Rechner um.

Zeitplan und die drei eigenen Listen (`routinen_ausserhalb.json`, `newsfeed.repos.json`,
`newsfeed.quellen.json`) bleiben immer in der Werkstatt; Arbeitsordner und Protokolle ebenso.
Anleitungen, Beobachtungsliste, Newsfeed-Prosa, Rollen-Quellen, Aufgaben-Vorlagen und
`programm_quellen.json` folgen dem Text-Ort. Installierte Bot-Rollen und Rechte
ändern sich dadurch nicht von selbst. Bot-Prompts im Wecker-Text bleiben unverändert.
Liegt der Text-Ort bei `werkzeug` in einem Ticket-Ordner, verweigern
`soul-angleichen --schreiben` und `einrichten_freigabe.ps1` das Einspielen vor dem
Schreiben; nur Anzeigen (`soul-angleichen` ohne `--schreiben`, Einrichtung mit
`-Trockenlauf`) bleibt erlaubt. Die Einrichtung gibt den benutzten Text-Ort aus.

## Zweck und Schnittstellen

`lesen(rel, wurzel=None)` liest UTF-8 als Bytes und erhält die Zeilenenden;
`rel` zählt ab `docs/worker/`, nicht ab der Repo-Wurzel. Absolute Pfade und `..`
sind verboten. Ohne ausdrückliche Wurzel wählt `text_wurzel(werkstatt_wurzel())`
den Text-Ort; `werkstatt_pruefen()` aus `scripts/worker_tafel.py` prüft `docs/worker`.
`text_wurzel(bisher)` gibt bei `werkstatt` unverändert `bisher` zurück, bei `werkzeug`
die geprüfte Code-Wurzel. Eine ausdrückliche Wurzel überstimmt den Schalter und wird ebenfalls geprüft. `einsetzen(text, herkunft)` ersetzt in schon gelesenem Text;
die Herkunft bestimmt außerdem die Maskierung für XML oder JSON.

```text
python scripts/worker_werte.py ausgeben zeitplan.json --wurzel <Werkstatt>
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
Vorgemerkte Dateien ohne Gegenstück in der Werkstatt werden mit vollem Namen als
„nur im Produkt“ genannt und sind kein Fehler; auch Tippfehler im Namen bleiben so sichtbar.
Exit **0**: alle verglichenen Muster gleich; **1**: Abweichung (Datei und erste Zeile)
oder Muster nicht im Index; **2**: Abbruch oder „nichts verglichen“ (auch wenn nur Produkt-Dateien vorliegen),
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
Zusätzlich wird nach dem Einsetzen der ganze XML-Text geparst: Auch eine Naht wie
`@@{NAME}-Wahl` mit einem auf `-` endenden Wert oder ungültige XML-Zeichen führen
zum lauten Abbruch vor der Ausgabe. Ohne Lücken bleibt XML ungeprüft wie bisher.

**Neutrale Vorgabe oder Abbruch:** Eine Vorgabe ist nur für harmlose Angaben wie
Zeitzone oder neutralen Eigentümer sinnvoll. Tickets, Meldeziele, Konten, Repos
und Pfade bekommen `null`: Ein geratener Wert könnte an ein fremdes Ziel schreiben.
**Keine Zugangsdaten** in diese Dateien eintragen.

## Aufträge der Wachen

Acht Anleitungen liegen als Muster vor: `wackler.md`, `runner.md`, `schlange.md`,
`prueftermin.md`, `fixdienst.md`, `orte-bericht.md`, `orte-raeumen.md` und `spielwissen.md`.
`auftrag_lesen()` in `scripts/worker_start.py` setzt Werte auf beiden Lesewegen
(`git show origin/main` und Arbeitsbaum) vor dem Kopf-Parser ein. Ohne Lücken
bleibt der Auftrag unverändert, auch ohne Werte-Datei. `meldeziel` bleibt Text
wie beim bisherigen Parser; ein fehlender Wert beendet den Start laut vor Skript,
Modell oder Kommentar.
Zusätzlich ohne Vorgabe: `SPIELWISSEN_TICKET` (Ticketnummer der Quellenprüfung)
und `TEMP_RAEUM_ORT` (fester Temp-Ordner der zweiten Räum-Mechanik, Windows-Pfad).
Die Aufträge benutzen außerdem `FIXDIENST_TICKET`, `MANAGER_TICKET`,
`WERKSTATT_NAME` (alle ohne Vorgabe) und `EIGENTUEMER_NAME` (neutraler Name).
Herkunfts-Nummern und Produktnamen bleiben Text. Feste Ticket-/Repo-Werte der
Skripte werden hier nicht umgestellt; erst der Rechner-Schalter wählt die neuen Texte.

## Aufträge der Berichte

Sieben Bericht-Anleitungen liegen ebenfalls als Muster vor: `deadcode.md`,
`systemzustand.md`, `pakete.md`, `pr-tag.md`, `regeln.md`, `regeln-paare.md`
und `vorschlaege.md`. Sie benutzen nur `EIGENTUEMER_NAME` (neutraler Name)
und `BERICHT_TICKET` (ohne Vorgabe, nur noch in `regeln.md` für den
lesenden Alt-Eingang der Neuerungen-Berichte). Die sechs Anleitungen mit
Starter-Kopf beschreiben den heutigen Stand: Bericht in lokaler Ablage und
Chat, kein Ticket-Kommentar und keine Marke ohne `meldeziel`. Der Alt-Eingang
in `regeln.md` ist weiterhin beschrieben, liefert aber keine neuen Berichte.
Leser: `auftrag_lesen()` in `scripts/worker_start.py` (deadcode, systemzustand,
pakete, pr-tag, regeln, vorschlaege), `Aussen.lesen()` in
`scripts/worker_pakete.py` (nur `pakete.md`, beide Lesewege; Paketlisten werden
nie eingesetzt) und der gemeinsame Auftrag-Leser in `scripts/worker_regeln.py`
(`regeln-urteil.md`, `regeln-paare.md`). Fehlender Wert: lauter Abbruch mit
Name und Ort zum Eintragen, bei `worker_regeln` vor dem ersten Modell-Aufruf.
Herkunfts-Nummern, der Runner-Pfad `C:\ks-runner-py\Scripts\python.exe`
(ausgelieferte Vorgabe `RUNNER_PYTHON`) und die festen Format-Texte
`Wartet auf Hans`/`wartet-auf-hans` sowie die zitierten Ticket-Sätze bleiben Text.

## Feed-Aufträge und Bot-Prompts

`newsfeed.md` und `neuerungen.md` liegen als Muster mit Starter-Kopf vor;
`morgen-briefing.md`, `neuerungen-prompt.md` und `spiele-ernte.md` sind
Bot-Prompts ohne diesen Kopf. Sie benutzen die vorhandenen Namen für Eigentümer,
Tickets, Repos und `BOT_ORT_BASH` (jeder frühere feste Bash-Ort). Die feste
Ortsstruktur darunter (`Bau_System`, `Bau_System.fremd`, `ks-bau-installiert`)
bleibt wie bei den Bot-Rollen bestehen.
Zusätzlich ohne Vorgabe: `WERKZEUG_REPO` (Konto/Name des Werkzeug-Repos),
`SPIEL_TITEL_2` (abweichender Anzeigename), `ERNTE_STAND_SPIEL_1`,
`ERNTE_STAND_SPIEL_2` und `ERNTE_STAND_PAPIER` (Start-Commits der Erststand-Tabelle),
`ERNTE_PROJEKTE` (einzeilige Projekt-Liste samt Backticks für den Fall,
dass der Bot die Projekte nicht auflisten kann) sowie `IDEEN_EINGANG_ORT`
(Ablage-Ordner des Ideen-Eingangs als `X:/Beispiel/Ideen-Eingang` für
`morgen-briefing.md`; passend zu `IDEEN_EINGANG_RECHTE` als `//x/Beispiel/Ideen-Eingang`). Nur im jeweiligen Muster
benutzte Namen müssen beim Einsetzen gefüllt sein. Produktnamen, Herkunfts-Nummern
und feste Ausgabe-Zeilen bleiben Text.

Die eigenen Feed- und Repo-Listen bleiben Werkstatt-Dateien. Dieses Repo liefert
nur `newsfeed.quellen.beispiel.json` (drei öffentliche Feeds) und
`newsfeed.repos.beispiel.json` (Kunstkonto, Kunst-Repo und Kunst-Ticket).
Beide erfüllen `pruefe_konfig()` in `scripts/worker_newsfeed.py` ohne Netz;
die drei Zahlen `14`, `60`, `40` sind dessen feste Vertragswerte, keine Vorgaben
für eigene Konten. Zum Einrichten beide Beispiele kopieren, das `.beispiel`
aus dem Namen entfernen und Feeds sowie Konto/Repo/Ticket anpassen
(siehe `11n_worker_newsfeed.md`). Die Beispiele werden nicht automatisch geladen.
Ohne Rechner-Schalter liest der Betrieb weiter die Werkstatt. Der Schalter ändert
weder installierte Rollen und Rechte noch die im Wecker gespeicherten Bot-Prompts.

## Vier eigene Listen und Zeitplan

Für einen eigenen Betrieb die vier Dateien `zeitplan.beispiel.json`,
`routinen_ausserhalb.beispiel.json`, `newsfeed.quellen.beispiel.json` und
`newsfeed.repos.beispiel.json` aus `docs/worker/` in den eigenen Worker-Ordner
kopieren, jeweils `.beispiel` aus dem Namen entfernen und anpassen:
Chat-Tickets, Termine, Modelle, Feeds, Konten und Repos sowie Einträge der
Außen-Liste durch eigene Angaben ersetzen. Der Platzhalter `<Hauptordner>` bleibt
stehen; die Skripte setzen ihn selbst ein (`aufgaben_dateien()` in
`scripts/ks_ort_abgleich.py`, `soll_wecker()` in `scripts/worker_automationen.py`).
Im Zeitplan sind alle Routinen, Wachen und externen Aufgaben ausdrücklich aus;
erst nach dem Anpassen die gewünschten Routinen, Wachen und externen Aufgaben
einschalten und ihre Wecker nach der jeweiligen Anleitung einrichten. Beim
Einschalten einer Routine oder externen Aufgabe `seit` auf den Tag des ersten erwarteten Termins setzen
(sonst meldet die Tafel einen Ausfall; Wachen haben kein `seit`); Ablauf wie
unter „Wieder ein, je Routine“ (Abschnitt 11h-3, „Pausieren und wieder einschalten“)
in `11h_worker_start.md`. Die Kunst-Aufgabe der Außen-Liste ist nur angekündigtes Inventar;
sie legt keine Windows-Aufgabe an. Die Beispiele werden nicht automatisch gelesen;
die vier Betriebsdateien bleiben in der Werkstatt unverändert. Wer eine Routine
hinzufügt oder entfernt, zieht das Zeitplan-Beispiel im selben Antrag nach;
der Namenstest prüft die Anleitungs-Köpfe und die gekapselten Routinen, nicht
veraltete Takte, Wachen oder externe Einträge ohne Anleitung.
Der Block `quellen` ist freiwillig; wer eine Routine nach `11h_worker_start.md`
pausiert, legt ihn dabei selbst an.

## Aufgaben-Vorlagen für einen anderen Rechner

Alle `*.task.xml` unter `docs/worker/` (ohne `fixdienst`) werden als Muster
mitgeliefert. Die drei Aufgaben-Namen ohne Vorgabe sind `BERICHT_TICKET`, `NEWSFEED_TICKET`
(nur Ziffern, nur Anzeige in den Aufgaben-Vorlagen; Skript-Meldeziele folgen separat)
und `ORCA_BIN` (voller Pfad ohne Anführungszeichen). Sie gehören in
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
`zeitplan.json` aus der Werkstatt; für einen eigenen Betrieb liegt
`zeitplan.beispiel.json` zum Kopieren und Anpassen bei.
Ohne Rechner-Schalter bleibt der Vorlagen-Ort die Werkstatt; bei `werkzeug`
kommen nur die XML-Vorlagen aus dem Skript-Repo, der Zeitplan bleibt Werkstatt-Datei.

Die Start-Vorgaben übernehmen die StartBoundary der jeweiligen Werkstatt-Vorlage
als frei änderbare Vorschlagszeiten (JJJJ-MM-TTThh:mm:ss, Ortszeit), nicht die
Bauzeit dieser Muster. Liegt das Datum in der Vergangenheit, holt Windows einen
verpassten Start nach, falls `StartWhenAvailable` an ist. Für `START_NEUERUNGEN`
und `WOCHENTAG_NEUERUNGEN` stehen bewusst
`DATUM_T_UHRZEIT` und `WOCHENTAG_ERSETZEN`: Das ist lesbares XML, aber noch kein
registrierbarer Zeitplan. Vor dem Registrieren Termine und Wochentag wählen,
Konto-/Interpreter-Platzhalter und den Orts-Abgleich laut Aufgaben-Anleitung
behandeln. `WERKZEUG_ORDNER` hat die neutrale Vorgabe `Bau_System`; er betrifft
nur die zehn Worker-Aufgaben. Er muss dem Hauptordner des System-Orts entsprechen
(`HAUPTORDNER_NAME` in `scripts/wurzeln.py`) oder ab dem Umschalten der Werkzeug-Kopie,
nicht einem beliebigen Ordner. Beim Herzschlag bleibt die Werkzeug-Kopie fest.

## Bot-Rollen und Rechte-Dateien

Vier Rollen und drei Rechte-Dateien unter `docs/worker/bots/` werden als Muster
mitgeliefert; der Review-Bot hat keine solche Rechte-Datei. Zusätzlich ohne Vorgabe:
`TICKET_REPO` (Konto/Name), `TICKET_KONTO` (nur Konto), `WERKSTATT_NAME`,
`FIXDIENST_TICKET`, `MANAGER_TICKET`, `IDEEN_TICKET`, `ERNTE_TICKET`,
`SPIEL_REPO_1`, `SPIEL_REPO_2` (Spiel-Ordner bzw. Repo-Namen),
`BOT_ORT_BASH` (System-Ort als `X:/Beispiel`), `BOT_ORT_RECHTE`
(derselbe Ort als `//x/Beispiel`), `BOT_SCHREIBSPERRE_ORT_RECHTE`
(übergeordneter gesperrter Schreibbereich), `BOT_GESPERRTE_KONFIG_RECHTE`
(zusätzlich gegen Lesen gesperrter Einzelpfad) und `IDEEN_EINGANG_RECHTE`
(Ablage-Ordner des Ideen-Eingangs als `//x/Beispiel/Ideen-Eingang`; zugehöriger
Prompt-Pfad `IDEEN_EINGANG_ORT` als `X:/Beispiel/Ideen-Eingang`). Pfade ohne abschließenden Schrägstrich
und ohne Anführungszeichen eintragen; die übrigen Pfadteile stehen im Muster.
`einsetzen()` prüft jeden benutzten Namen mit Endung `_RECHTE`: genau ein
kleiner Laufwerksbuchstabe in `//x/Ordner`, nur Schrägstriche, nicht am Ende,
keine leeren Pfadteile, kein Teilstück `.` oder `..`, kein Leerzeichen am
Teilstück-Rand und kein End-Punkt (Windows schneidet End-Punkte ab, die Sperre
liefe ins Leere); ein Leerzeichen mitten in einem Teilstück bleibt erlaubt.
`BOT_ORT_BASH` verlangt entsprechend `X:/Ordner` mit großem Laufwerksbuchstaben
und **ohne jedes Leerzeichen**, weil der Pfad unzitiert in Bash-Regeln steht.

`BOT_HAUPT_ORDNER` (Hauptordner) und `BOT_KOPIE_ORDNER` (Werkzeug-Kopie) sind
Pfade **unter** dem System-Ort mit Vorwärts-Schrägstrichen und stehen in den
Mustern hinter `BOT_ORT_BASH` bzw. `BOT_ORT_RECHTE`. `einsetzen()` berechnet sie,
wenn ein Text sie benutzt, allein mit `grundkopien()` aus
`scripts/wurzeln.py` (unverändert `Bau_System` und
`Bau_System.fremd/ks-bau/_haupt`, nach dem Umzug `kalter-stern/_haupt` und
`ks-bau/_haupt`). Jeder Eintrag dafür in der Rechner-Datei, auch ein leerer oder ein
gleicher, bricht beim Einsetzen eines Texts, der den Namen benutzt, laut ab.
Handgriff: den Eintrag entfernen.

**Voraussetzung:** `KS_SYSTEM_ORT` ist im laufenden Fenster gesetzt. Nur daraus und aus
der Regel alt/neu entstehen die Orte; `KS_MAIN_ROOT`, `MAIN_ROOT`, `REPO_ROOT` und
`KS_FREMD_ABLAGE` zählen nicht. Fehlt die Variable, sind beide Orte derselbe oder steht
an einem kein Klon, bricht der Aufruf laut ab. Handgriff: `KS_SYSTEM_ORT` als
Benutzer-Variable setzen und ein neues Fenster öffnen. Dieselbe Regel liefert die
Quell-Orte für `umstellen` der Wecker und die Aufgaben- und Cockpit-Umsteller.
`gleichlauf` berechnet die beiden Werte ebenso: Nach einem Umzug meldet er
Werkstatt-Texte, die noch den alten Ordner nennen.

### Nach einem Umzug der Grundkopien

In dieser Reihenfolge, auf dem Rechner mit Bots und Weckern:

1. **Rechte** für Chef, Späher und Wächter neu ausgeben und einspielen (`ausgeben`, siehe unten).
2. **Rollen** angleichen: `python scripts/worker_automationen.py soul-angleichen --bot <name> --schreiben`.
3. **Wecker:** aus der neuen Werkzeug-Kopie `worker_automationen.py umstellen` (Trockenlauf),
   dann mit `--ausfuehren`. Quelle sind alle alten und neuen Orte beider Grundkopien außer
   dem Ziel. Ist das Ziel nicht die Werkzeug-Kopie, für die die Rechte gelten (etwa wenn
   alte und neue Kopie nebeneinander stehen), bricht `umstellen` vor jeder Änderung mit beiden
   Pfaden ab; `--zurueck` nicht. Zeilen „nennt einen Ort, den es nicht gibt“ (Exit 1) von Hand klären.
   `umstellen --zurueck` lässt einen Wecker aus, dessen Sicherung an diesen Orten Skripte nennt,
   die es nicht gibt (genannt, Exit 1, die Sicherung bleibt).
4. **Cockpit:** `python scripts/cockpit_umstellen.py` aus der neuen Kopie. `--zurueck` ändert nichts,
   wenn Skript oder Arbeitsordner einer Sicherung fehlen (genannt, Exit 1).
5. **Aufgaben:** `python scripts/aufgaben_umstellen.py` (Trockenlauf), dann `--ausfuehren`
   im Administrator-Fenster. Ein Arbeitsordner unter einem alten Ort zieht mit: vom Hauptordner
   zum jetzigen Hauptordner, von der Werkzeug-Kopie zur jetzigen Kopie (Details in 16.2).

Quelle der Muster ist der Text-Ort: Steht `text_ort` auf `werkstatt`, kommen Schritt 1 und 2
aus den Werkstatt-Texten; dort müssen die neuen Ordner selbst stehen.

Die Prompts aus `morgen-briefing.md`, `neuerungen-prompt.md` und `spiele-ernte.md`, die in
Weckern gespeichert sind, erneuert keiner dieser Schritte.
Falsche Form: lauter `WorkerFehler` mit Name und erwarteter Form, vor Ausgabe.
Die Formprüfung gilt nur für die Namen im jeweiligen Text; ein unbenutzter
falsch geformter Pfad blockiert keinen anderen Auftrag. Sie prüft nicht,
ob der gewählte Ordner inhaltlich der richtige Sperrbereich ist.
`EIGENTUEMER_NAME` benutzt weiter die neutrale Vorgabe. Produktnamen wie `KS`,
`ks-bau` und `ks-bau-installiert` bleiben Text.

`soul-angleichen` setzt die Werte vor Vergleich und Schreiben der Rolle ein;
fehlende Werte lassen die installierte Rolle unverändert. Ohne Lücken bleiben
Bytes und Meldungen unverändert, auch ohne Werte-Datei. `<Hauptordner>` wird
weiterhin erst beim Angleichen aus den System-Orten bestimmt.
Rechte-Dateien werden **nicht** von `soul-angleichen` installiert. Zuerst erzeugen:

```text
python scripts/worker_werte.py ausgeben bots/ks-spaeher.settings.json --wurzel . --ziel _runtime/ks-spaeher.settings.json
```

Das Ergebnis als JSON prüfen und von Hand als `.claude/settings.json` in den
jeweiligen Bot-Ordner einspielen; für Chef und Wächter entsprechend.
Nie das Muster mit offenen Lücken kopieren. Der Einspielweg ändert keine
Rechte automatisch. Die sechs Muster für Chef, Späher und Wächter folgen dem
aktuellen Werkstatt-Stand (Starter auch aus der Werkzeug-Kopie erlaubt);
ohne Rechner-Schalter liest der Betrieb weiter die Werkstatt-Texte.

## Risiko, Rückweg und Grenzen

Lesen und Gleichlauf verändern keine Quellen. `ausgeben --ziel` schreibt nur das
benannte Ziel; ein bestehendes Ziel wird bei Erfolg ersetzt. Rückweg: eigene
Codeänderung zurücknehmen; erzeugte Texte bei Bedarf aus gesicherter Fassung ersetzen.
Die Worker-Leser folgen dem Rechner-Schalter; ohne ihn bleibt ihr bisheriger Ort
unverändert. `einsetzen()` allein öffnet bei Text ohne Lücken keine Werte-Datei.

Tests: `python -m pytest tests/test_worker_werte.py` und separat
`python -m pytest tests/test_worker_werte_beispiele.py`; Kunstwerte und temporäre Repos,
keine echten Konten oder Windows-Aufgaben.
