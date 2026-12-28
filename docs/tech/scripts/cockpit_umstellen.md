# Cockpit aus ks-bau starten — W14 E16, Teil A

`notwendigkeit: muss`. Reparaturen kommen aus der nachgezogenen ks-bau-Kopie;
Tickets und Papier bleiben in kalter-stern. Das Skript richtet keinen Nachzug
und keine neue Aufgabe ein, sondern stellt nur `KS_cockpit_takt` und
`KS_cockpit_tafel` um. `KS_cockpit_glance` bleibt unverändert.

## Aufruf und Vorprüfung

Aus der installierten Kopie, nur durch Hans:

```powershell
python "$env:KS_SYSTEM_ORT\Bau_System.fremd\ks-bau\_haupt\scripts\cockpit_umstellen.py" --pruefen
python "$env:KS_SYSTEM_ORT\Bau_System.fremd\ks-bau\_haupt\scripts\cockpit_umstellen.py"
```

`--pruefen` liest nur und meldet `bereit`, ohne Dateien oder Aufgaben zu ändern.
Die Kopie folgt `__file__`, nicht dem Arbeitsordner. Sie muss auf `main` stehen,
sauber sein und denselben Stand wie die lokal bekannte Referenz `origin/main`
haben. Kein Fetch: Der Nachzug muss vorher abgeschlossen sein.
`KS_COCKPIT_ORDNER` darf in der Shell nicht gesetzt sein (auch nicht leer):
sonst vergleicht der Umstieg seinen Probe-Ordner mit sich selbst. Die Vorprüfung
bricht mit Hinweis ab, bevor Aufgaben oder Sicherungen angefasst werden.
Nach dem Trockenlauf `KS_COCKPIT_ORDNER` und `KS_COCKPIT_PORT` aus der Shell
entfernen, sonst lehnt die Vorprüfung wegen `KS_COCKPIT_ORDNER` ab.
`KS_SYSTEM_ORT` muss gesetzt und vorhanden sein. Hauptordner und Papier-Ort
(nichtleeres `KS_PAPIER_ROOT`, sonst `wurzeln.systemorte().hauptordner`) müssen existieren,
auch nur aus Leerzeichen bestehende Werte gelten als nicht gesetzt,
einschließlich `docs/vorhaben` und `docs/worker`. Beide Aufgaben müssen lesbar
sein. Die Definitionen werden mit `Export-ScheduledTask` über den UTF-8-PowerShell-Weg
verlustfrei gelesen; U+FFFD im XML führt vor Änderungen zum Abbruch. Windows lässt
`Settings/Enabled` bei aktiven Aufgaben weg: der Vergleich lässt dieses ganze
Element aus, nicht nur seinen Text. Eine bereits umgestellte Aufgabe ohne alte Sicherung ist ein Fehler.
Exit 0 = bereit/Erfolg, Exit 1 = Abbruch mit Schritt, Grund und Rückweg;
unzulässige Schalter meldet argparse mit Exit 2.

## Ablauf, Wirkung und Risiko

1. Beide alten Aufgaben nach `%LOCALAPPDATA%/ks-bau/cockpit_umstellung/sicherung/<Name>.xml`
   sichern und zurücklesen (UTF-16 mit BOM). Vorhandene Sicherungen bleiben erhalten.
   Weicht eine noch auf den alten Ort gerichtete Definition von der jüngsten
   Sicherung ab, entsteht eine weitere Datei `<Name>.<Datum-Uhrzeit>.xml`
   (Mikrosekunden im Dateinamen zur Unterscheidung); der Rückweg nimmt die jüngste
   Datei nach Änderungszeit, bei Gleichstand nach Dateinamen.
2. Beide deaktivieren. Solange ein Python-Prozess `cockpit_takt_start.py`,
   `cockpit_erzeuger.py` oder `cockpit_quellen.py` als sein Skript-Argument hat, warten.
   Editor, Shell, pytest, bloße Erwähnungen in weiteren Argumenten und fremde
   Python-Befehlszeilen mit nicht geschlossenen Anführungszeichen zählen nicht;
   derselbe Filter gilt für den Start-Beleg. Je Prozess alle
   **10 Sekunden** Name, PID und Laufzeit ausgeben (Plan E16 C2); keine Stoppuhr,
   kein Prozess-Abschuss. Strg+C löst den Rückweg aus.
3. Die deaktivierten Definitionen über `ks_ort_abgleich.ort_ersetzen()` auf die
   Kopie richten, UTF-16-Dateien einspielen und zurücklesen. Nur Argument und
   Arbeitsordner dürfen wechseln, Konto, Programm, Takt und alle anderen Felder
   bleiben gleich. XML wird nicht mit einer zweiten Umbau-Implementierung erzeugt.
4. Beide aktivieren. Vor jedem `/run` den letzten Startzeitpunkt
   (`Get-ScheduledTaskInfo.LastRunTime.Ticks`) merken und eine bereits laufende
   Instanz abwarten. Ein neuer Lauf nach diesem Zeitpunkt zählt auch dann, wenn
   ihn die Planung statt des Befehls gestartet hat. Ein Ergebnis zählt erst,
   wenn dieser Zeitpunkt neuer ist und die Aufgabe nicht mehr läuft; ein altes
   `LastTaskResult=0` ist kein Beleg. Die Planer-Zustände 267009 (läuft) und
   267011 (noch nie gelaufen) sowie 0x800710E0 (Start wegen laufender Instanz
   abgelehnt, auch als vorzeichenbehafteter Wert) bedeuten „noch kein Ergebnis“.
   Liefert `/run` selbst 0x800710E0, auch als `schtasks`-Fehler, wird der inzwischen
   planmäßig gestartete Lauf abgewartet, nicht zurückgerollt. Bei jedem `/run`-Fehler
   wird der Aufgabenstand erneut gelesen: Läuft die Aufgabe oder ist ihre Startzeit
   neuer als zuvor, diesen Lauf mit Meldung abwarten. Ohne diesen Beleg bleiben
   andere Startfehler ein Abbruch. „Aufgabe läuft bereits“ erscheint höchstens alle zehn Sekunden.
   Die Prozessliste alle **0,5 Sekunden**
   durchsuchen (kurzer Suchabstand für die Start-Lücke); alle **10 Sekunden**
   den Wartestand melden (Auftrag E16), ohne Zeitgrenze. Ein ausbleibender Start
   wird ausdrücklich als „noch nicht neu gestartet“ gemeldet; Strg+C stellt den
   alten Stand wieder her. `--tafel` unterscheidet die beiden Takt-Prozesse;
   ein Prozess dieser Aufgabe aus einem anderen Ordner führt zum Abbruch.
   Gesehene Prozess-Befehlszeile aus der Kopie und neues Aufgaben-Ergebnis
   ausgeben. Beim Takt ist Exit ungleich 0 ein Abbruch. Vor dem Aktivieren
   außerdem den `zustand` aus `ausgabeort()/assets/daten/tafel.json` merken;
   eine fehlende oder unlesbare Hülle zählt sichtbar als „vorher nicht ok“.
   Für die Tafel vor dem ersten Lauf und beim Warten auf den zweiten zuerst die
   Hülle mit dem bisherigen `versuch_um`, dann die Startzeit lesen, damit ein Lauf
   dazwischen nicht seinen eigenen Vergleichswert überschreibt:
   Nur ein geänderter, nichtleerer `versuch_um` belegt eine
   frisch geschriebene Hülle. War die Tafel vorher `ok`, müssen zusätzlich
   der neue Zustand `ok` und der Exit 0 sein. War sie vorher nicht `ok`, reicht
   die frische Hülle; Exit, Zustand und Fehlertext werden trotzdem gemeldet.
   Misslingt der erste Lauf, den Aussetzer melden und den nächsten planmäßigen
   Lauf (jede Minute) ohne weiteres `/run` und ohne Stoppuhr abwarten, mit
   Lebenszeichen alle zehn Sekunden. Gelingt er, ist die Umstellung erfolgreich;
   misslingt auch er, mit Exit, Zustand und Fehlertext der Hülle abbrechen und
   über den vorhandenen Weg zurückrollen. Ein fehlender neuer `versuch_um`
   wird ausdrücklich als „nicht frisch“ gemeldet.
   Endet der neue Lauf vor dem ersten Prozess-Treffer,
   stattdessen die Aufgaben-Definition zurücklesen und ihren Kopie-Pfad prüfen:
   ausdrücklich „Kein Prozess gesehen“, Aufgaben-Definition, neue Startzeit und
   das echte Exit-Ergebnis ausgeben, keinen beobachteten Prozess behaupten.
   Vor dem Aktivieren die Hüllen unter `cockpit_erzeuger.ausgabeort()/assets/daten/*.json`
   lesen, ausschließlich Quellen aus `cockpit_erzeuger.QUELLEN`
   (`index.json` ist das Verzeichnis, `tafel` gehört zum getrennten Tafel-Lauf), nach dem Takt
   erneut vergleichen: War eine Quelle vorher `ok` und ist sie jetzt nicht mehr
   `ok` oder fehlt, die betroffenen Namen melden und den Takt genau einmal über
   denselben Startweg erneut starten, mit neuer Startzeit und Prozess- oder
   Definitionsbeleg, statt auf den 15-Minuten-Takt zu warten. Danach nochmals
   gegen den Stand vor der Umstellung vergleichen; fehlt weiterhin eine vorher
   heile Quelle oder ist sie nicht `ok`, mit ihren Namen abbrechen und zurückrollen.
   Exit ungleich 0 bleibt schon beim ersten Takt ein sofortiger Abbruch.
   Sonst die Zahl der Quellen `ok` ausgeben. Fehlende Hüllen vorab sind ein Fehler.
   Beim erneuten Aufruf
   unverändert umgestellter Aufgaben ebenfalls den Tafel-Vorzustand vor dem
   Aktivieren merken, danach denselben Laufbeleg einschließlich eines nötigen
   zweiten planmäßigen Tafel-Laufs wiederholen; keine Definition oder Sicherung
   erneut schreiben.

Das Risiko ist die zeitweise deaktivierte Planung. Bei Ausnahme oder Strg+C
werden nach bereits erfolgtem Umschreiben beide Definitionen aus dem Stand vor
**diesem Aufruf** wieder eingespielt und aktiviert. Diese Aufruf-Snapshots sind
von der dauerhaften alten Sicherung getrennt; auch ein fehlgeschlagener Rückweg
stellt den unmittelbar vorherigen Stand wieder her. Die Fehlerbehandlung wartet nicht auf laufende Prozesse. Pro Aufgabe wird die
alte Definition eingespielt und unabhängig vom Ergebnis die Aktivierung versucht;
Fehler einer Aufgabe verhindern die andere nicht. Währenddessen wird weiteres
Strg+C ignoriert und danach der bisherige Signal-Handler wieder eingesetzt.
Anschließend wird je Aufgabe der tatsächliche Zustand (aktiv oder nicht, Ordner)
gelesen. „Wiederhergestellt“ steht nur bei erfolgreicher Rücklesung ohne Fehler;
sonst wird je betroffener Aufgabe die fertige `schtasks`-Zeile mit der dauerhaften
Sicherung genannt. Nicht lesbarer Zustand ist ausdrücklich unbekannt, nie Erfolg.
Scheitert ein aufgerufenes Programm, enthält die Abbruchmeldung neben dem
Exit-Code auch dessen vorhandene Fehler- und Standardausgabe.
Aufrufe nie gleichzeitig ausführen. Prozesse starten verborgen über
`start_hilfe.verborgen_kwargs()`; keine Änderung von Benutzer-Umgebungsvariablen.

## Rückweg

```powershell
python "$env:KS_SYSTEM_ORT\Bau_System.fremd\ks-bau\_haupt\scripts\cockpit_umstellen.py" --zurueck
```

Deaktivieren, laufende Prozesse abwarten, beide alten Sicherungen einspielen,
aktivieren. Dafür sind nur lesbare Sicherungen und abfragbare Aufgaben nötig,
keine Git-, System-Ort- oder Papier-Prüfung. Keine Sicherung wird dabei überschrieben.
Das Skript gibt je Aufgabe
zusätzlich den von `ks_ort_abgleich.rueckweg_aufgabe()` erzeugten
`schtasks /create /tn <Name> /xml <Sicherung> /f`-Notweg aus.
Der Erklärtext steht in einer eigenen Zeile, damit der Befehl komplett kopierbar ist.
Der Rückweg gilt nur, solange der alte Produkt-Ort noch existiert.

## Quellen-Vertrag

`cockpit_quellen.main()` überschreibt geerbtes `GH_REPO` mit
`welle_merge.TICKET_REPO`. Papier wird erst beim jeweiligen Leser aufgelöst,
nicht pauschal bei jedem Quellenstart; ein kaputter Papier-Ort legt andere
Quellen nicht still und wird als normale Fehlerausgabe ohne Traceback gemeldet.
`wiedervorlagen()` prüft `docs/vorhaben` und `docs/worker` am Papier-Ort;
`routinen()` braucht nur `docs/worker` an der `worker_tafel.werkstatt_wurzel()`. Auch direkte Aufrufe von `wiedervorlagen()`
ermitteln den Ort. Der Park-Leser bekommt `--root <Papier-Ort> --github`.
`tests_ci` fragt ausdrücklich `Hans-Henschel/ks-bau`, Workflow
`ks-bau-pruefung.yml`: 100 Läufe holen (Auftrag: 62/100 am 2026-12-28
übersprungen), übersprungene und abgebrochene (`cancelled`) entfernen, dann
die jüngsten `TEST_LIMIT=10` nehmen. Ältere Läufe werden beim nächsten Stand
vom Ablauf selbst abgebrochen; sie belegen keinen Werkzeug-Ausfall.
Kein verbleibender Lauf ist ein Fehler statt Leere. `zaehlung.skipped` bleibt
für Schema und Seite vorhanden, in der Auswahl ist es 0. Die drei CI-Links
zeigen auf denselben ks-bau-Ablauf, `ks-mutation-trend.yml` bleibt unverändert.
`pruefen_e15.Probe.direkt()` nutzt dieselben Befehls-/Ortsfunktionen.
`cockpit_kurz.freigegeben()` sucht den unverändert streng geprüften Beleg bei
nichtleerem `KS_PAPIER_ROOT` nur dort, sonst zuerst unter `ROOT` neben dem Code
und danach unter `wurzeln.systemorte().hauptordner`. Fehlt er an beiden Orten,
bleibt die Freigabe mit einer Zeile zu beiden Pfaden und `KS_PAPIER_ROOT` zu;
ist der Hauptordner nicht bestimmbar, bleibt sie mit Grund gesperrt. `vergessen()` und `_lf_lesen()` behandeln
auch `wurzeln.WurzelFehler` an ihren Quellgrenzen: nur der betroffene Einzelwert
fehlt mit sichtbarem Fehler; unabhängige Zahlen bleiben erhalten.
Prüf-Runden zählen die Bücher beider Projekte (Hauptordner und
`Bau_System.fremd/ks-bau/_haupt`); fehlt eines, zählt das andere, fehlen beide,
ist der Zahlenblock fehlerhaft. Gleichnamige Pläne verschiedener Projekte werden
nicht zu einer Freigabekette verbunden. Andere Aufrufer von `pruef_runden.py`
bleiben ohne explizite Projektliste beim bisherigen Buch des Arbeitsordners.
Graph liest Hauptordner, Arbeitsordner-Dach und die
Unterordner des ks-bau-Fremdprojekts aus `systemorte()`. Die Routinen-Karte folgt
`worker_tafel.werkstatt_wurzel()` statt dem Ort des Codes.

Aufrufer: `chef_lage.py` und `cockpit_erzeuger.py` starten Quellen über deren
CLI und bekommen die Bindung mit; Änderungsbedarf dort **leer**.
`worker_runner.py` ruft `mutation_trend()` direkt auf, nicht `main()`;
Änderungsbedarf für E16 **leer**, diese pausierte Routine ist im geprüften Plan
geparkt. Kein stiller Zusatzumbau.

## Prüfung und Grenzen

```text
python -m pytest -q -p no:cacheprovider tests/test_cockpit_umstellen.py
python -m ruff check scripts/cockpit_umstellen.py tests/test_cockpit_umstellen.py
```

Nachgebildeter Aufgabenplaner, Prozessliste, Uhr und Git; keine echten Aufgaben,
kein echter Takt, kein echter GitHub-Aufruf. Die Tests fangen falsches Repo,
falschen Papier-Ort, stille Leere, Reihenfolge, Sicherungsverlust und deaktivierte
Aufgaben nach Abbruch. `test_start_wartet_auf_prozess` prüft verzögerte Sichtbarkeit
und einen schon beendeten Lauf; `test_altes_ergebnis_zaehlt_nicht` prüft die echte
Ergebnis-Auswertung mit altem Exit 0, anschließendem neuen Exit 7 sowie ausbleibendem
Start und Strg+C. `test_tafel_aussetzer_wartet_naechsten_lauf` belegt einen
zweiten planmäßigen Lauf ohne weiteres `/run`, auch bei erneutem Aufruf und
fehlender, unlesbarer oder vorher kranker Hülle.
`test_tafel_bleibt_aus_rollt_zurueck` prüft zweimal Exit 1, Exit 0 bei krankem
Zustand und einen Lauf ohne frische Hülle, einschließlich des erneuten Aufrufs.
`test_unlesbare_fremde_befehlszeile_zaehlt_nicht` treibt den Umstieg mit einer
fremden, nicht zerlegbaren Python-Befehlszeile ohne Abbruch.
Nicht belegt sind echter Aufgabenplaner, Trockenlauf mit
echten Daten, Live-Prozesspfade und die sichtbare E13-Seite; das sind E16 B bis D,
nicht Teil dieses Code-Baus.
