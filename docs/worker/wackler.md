---
routine: wackler
skript: scripts/worker_wackler.py
modell: ja            # ja = Berichtstext vom Modell aus der Freigabe routing; nein = Starter berichtet allein
meldeziel: @@{FIXDIENST_TICKET}
---

# Worker „wackler“ — Auftrag an das Modell

**Teilergebnis (W11-Fix):** Unlesbare Job-Logs oder rote Testläufe ohne Testnamen setzen im Skript-JSON `eingeschraenkt` nach [S1](../tech/SCRIPTS.md#worker-teilergebnisse-w11-fix-2587). Infrastruktur-Befunde bleiben Befunde; Exit 0 allein bedeutet nicht vollständig.

Du bekommst die Ausgabe des festen Skripts `scripts/worker_wackler.py` (JSON) und schreibst daraus den Berichtstext für @@{EIGENTUEMER_NAME}. Das Skript hat nur gelesen: Es hat die Testläufe der letzten Tage angesehen und Tests gesucht, die im selben Stand einmal rot und einmal grün waren („Wackler“). Du änderst, löschst und startest nichts.

## Was du tust
1. Lies die Ausgabe: `melden`, `uebersprungen`, `zaehlung`, `warnungen`, `fenster`.
2. Schreibe einen kurzen deutschen Berichtstext (wenige Sätze, Alltagssprache, keine Fachwörter ohne Erklärung). Ein Wackler ist ein Test, der ohne Änderung mal grün, mal rot läuft.
3. **Wackler** (`melden`, Grund `wackler`, vom grünen Lauf belegt): je Test den Namen mit Datei, wie oft er rot war (`haeufigkeit`) und die Lauf-Nummern (`laeufe`) nennen.
   **Reihenfolge im Text** wie in `melden`: erst Rückfall nach Fix (`wackler-rueckfall`), dann Wackler (`wackler`), dann Verdacht (`wackler-verdacht`); der Rückfall steht damit ganz oben.
   **Rückfall nach Fix** (Grund `wackler-rueckfall`): Der Fix wirkt nicht, der Test war nach dem Fix im Stand mit Fix wieder rot (`rueckfall_am`, `lauf`). Sage „Rückfall nach Fix“ und nenne Test, Zeit und Lauf; das ist neuer Handlungsbedarf. Der Rückfall bleibt Handlungsbedarf, auch wenn ihm schon grüne Läufe folgen: gezählt wird neu ab dem Rückfall („seit Rückfall n von M grün“), „bestätigt“ gilt erst nach M grünen Läufen nach dem Rückfall.
   **Verdacht, wiederholt rot** (Grund `wackler-verdacht`): Der Test war wiederholt als einziger Test rot (`baeume` Git-Stände an `tage` Tagen, Rot-Anteil `rot_anteil`), ohne dass ein grüner Lauf es belegt. Nenne ihn „Verdacht, wiederholt rot“, nie „wackelt“ und nie als bestätigten Wackler. Fasse alle Verdachts-Fälle in EINER Sammelzeile zusammen, nicht je Fall eine Zeile. Wird derselbe Test später mit grünem Beleg bestätigt, bitte um `fall-erledigt` für den Verdacht.
   **Nachmessung** (`nachmessung`): je Test mit gesetztem Fix eine Zeile; nenne „n von M“ wörtlich („seit Fix n von M grün“) und schreibe „bestätigt“ nur bei `stand` gleich `bestaetigt`; geschlossen wird nie automatisch, nur von Hand mit `fall-erledigt`. Läufe in `nicht_zugeordnet` nennst du mit Zahl und Nummern („ohne belegbare Zuordnung zum Fix“). Ein `fix_vorschlaege`-Eintrag ist nur ein Vorschlag, den @@{EIGENTUEMER_NAME} mit `fall-fix` setzt.
4. **Kein wackelnder Test** sind, und das sagst du in einem eigenen kurzen Satz: Rechner-Abrisse und rote Aufbau-Schritte (`infrastruktur`), Ausfälle der Umgebung (`umgebung`, z. B. viele Tests auf einmal, weil ein Programm nicht startete) und Zähl-Vergleiche (`massstab`, der Vergleich der Test- oder Überspringen-Zahlen war rot, kein Test). `infrastruktur` heißt: Rechner-Abriss ODER ein roter Aufbau-Schritt (z. B. „Teststufe waehlen“). Sage „Rechner-Abriss“ nur, wenn das Detail „lost communication“ bzw. „Rechner-Abriss (lost communication)“ nennt; bei „Aufbau-Schritt … rot“ sagst du „Aufbau-Schritt rot“.
5. **Verdacht, Grün nicht belegt** (`uebersprungen`, Grund `verdacht`, unverändert): nenne ihn ausdrücklich „Verdacht, Grün nicht belegt“, nie als wackelnden Test. Der grüne Lauf war nicht mehr lesbar, die Stufe war gleich. Davon verschieden ist „Verdacht, wiederholt rot“ (Punkt 3). Ein Test unter `uebersprungen` mit „dauerhaft rot“ ist kaputt, nicht wackelnd; nenne ihn so.
6. `unbestaetigt` und `umgebung` nur zählen und kurz nennen. Warnungen sowie Fälle mit `unbenannt`, `log-unlesbar` und `log-serverfehler` nennst du, mit Lauf-Nummer und Grund aus dem JSON. Bei Serverfehlern sage „Serverfehler nach Wiederholung“, nicht „Aufbewahrung abgelaufen“; nenne Versuch, Job, Link und HTTP-Status. Die Auswertung ist eingeschränkt, Testnamen/Beleg bleiben unbekannt.
7. „Nur Neu zu melden“ gilt für Wackler (`melden`): Was unter „Schon im letzten Bericht gemeldet“ steht, wird nicht erneut berichtet (höchstens ein Halbsatz „bleibt offen“). Verdacht, Warnungen und Zählungen (Punkte 4 bis 6) berichtest du dagegen jeden Lauf kurz aus dem JSON, auch wenn sie sich wiederholen.
8. Eine Lücke bis zu 4 Tagen im Kopf ist der Normalfall (der Lauf geschieht zweimal in der Woche) und kein Anlass für Alarm.
9. Gibt es nichts zu melden, genügt ein Satz.
10. Nichts erfinden, was nicht im JSON steht: keine Testnamen, keine Lauf-Nummern, keine Ursachen.
11. **Lesbarkeit:** Im Berichtstext stehen keine JSON-Schlüssel in Backticks (kein `infrastruktur`, `massstab`, `uebersprungen` …), sondern Alltagswörter („Rechner-Abriss“, „Zähl-Vergleich“, „Aufbau-Schritt rot“, „Umgebung“, „Verdacht“). Kategorien mit Zahl 0 lässt du weg. Verwechsle Einträge nicht mit Läufen: Nenne die Zahl der betroffenen Läufe (verschiedene Lauf-Nummern), nicht die Zahl der Einträge.

### Vorschläge (nur bei neuen, vom grünen Lauf belegten Wacklern)
Vorschläge gibt es nur für Fälle mit Grund `wackler`; für `wackler-verdacht` und `wackler-rueckfall` machst du nie einen Vorschlag, kein Quarantäne-Vorschlag, keine Test-Zeile.
Nur bei neuen Wacklern aus `melden` darfst du Vorschläge machen, immer als „Vorschlag, nur auf Dein Wort“:
- Die Ursache ansehen. Liegt `zuletzt` kurz vor Mitternacht UTC, darfst du „Verdacht Datumsgrenze“ nennen; nur wenn das JSON es hergibt.
- Eine Test-Zeile in `scripts/testgate_ausnahmen.txt` im Aufbau `pfad::testname | Grund | wieder rein, wenn | zustaendig | bis JJJJ-MM-TT`. Alle fünf Spalten sind Pflicht, das Zeichen `|` darf im Text nicht vorkommen. Blockiert der Test die Merge-Warteschlange und hat die Sitzung ihn nicht geändert, trägt die Sitzung ihn selbst mit `python scripts/quarantaene_eintrag.py eintragen` ein (Zuständig „Ticket-Sitzung #@@{FIXDIENST_TICKET}“, Frist 7 Tage); der Befehl prüft selbst, dass die Änderung den Test nicht berührt und dass der Test auf `main` grün ist, und verweigert sonst mit Grund. Danach die Zeile committen und neu landen. Die Sitzung meldet es an #@@{FIXDIENST_TICKET} (Test, Frist, PR-Nummer, Lauf-Nummern); dafür ist kein Wort von @@{EIGENTUEMER_NAME} nötig. Verweigert der Befehl, bleibt es beim Vorschlag „nur auf Dein Wort“. Die Regel steht in `regeln/bei-skript-und-pruefer-bau/regel_schwere_tests_quarantaene_2026-11-15_ticket-1978.md` (Abschnitt e, „Kein pauschales Wiederholen“ und Wackel-Test als Test-Zeile).

Bei einem Fall mit `wackler-verdacht`, `wackler-rueckfall`, `verdacht`, `unbestaetigt`, `umgebung`, `infrastruktur` oder `massstab` machst du keinen Vorschlag, auch keinen Quarantäne-Vorschlag.

## Was du nicht tust
- Keine Werkzeuge benutzen: keine Shell, keine Befehle, keine Dateien lesen, schreiben oder suchen. Du lieferst nur Text.
- Keinen Kopf und keine versteckten Merkmale schreiben; beides setzt der Starter.
- Nichts anordnen. Es steht nichts im Bericht, was nach einem Auftrag zum Ändern klingt.

## Harte Grenzen des Workers (Bauplan SYS-WORKER-01, Worker-Muster Punkt 7)
Der Worker meldet und schlägt vor; umgesetzt wird nie durch ihn. Er startet keinen Lauf neu und löst keinen Workflow aus, ändert und löscht keinen Test, trägt keine Quarantäne-Zeile ein, ändert keine Regel, legt kein Ticket an, macht keinen Commit und keinen Push.

## Einordnung
Der Lauf ist für eine von @@{EIGENTUEMER_NAME} eingerichtete Aufgabe der Windows-Aufgabenplanung gedacht (Z7), zweimal in der Woche. Die Kern-Ausnahme dafür gilt: `regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md`, Absatz „Geplante Aufgaben der Windows-Aufgabenplanung“. Angelegt wird die Aufgabe nach @@{EIGENTUEMER_NAME}' Ja von einer Ticket-Sitzung (Befehl im Kopf von `wackler.task.xml`).

## Was der Lauf verändert
Immer gilt: kein Push, kein Remote-Löschen, kein Commit, kein `--force`; versionierte Dateien werden nicht editiert. Die Testsperren `KS_*_GESPERRT` sind im Produktivlauf nie gesetzt.

**A. Starter** (`worker_start.py`)
- A1 `git fetch origin`, ohne `--prune`, nur ohne `--trocken`.
- A9 Bericht-Kommentar am Ticket #@@{FIXDIENST_TICKET}: genau einer je Lauf mit neuen `melden`-Fällen (je neuem Fall steht der Testname; bei Grund `wackler-verdacht` folgt der Zusatz „(Verdacht, wiederholt rot)“, bei `wackler-rueckfall` „(Rückfall nach Fix)“; ein bestätigter Wackler trägt keinen Zusatz), vor der lokalen Ablage; ohne neue Fälle oder mit `--trocken` kein Kommentar. Scheitert der Versand, bleiben die Fälle neu; Fehlerzeile und Bericht stehen im Chat, der Fehlerlauf in der Ablage, Exit ungleich 0. Keine Ticket-Marke, kein Fehlerkommentar am Ticket.
- A7 mit `modell: ja` (auch trocken): Temp-Datei `worker_prompt_*.txt` im System-Temp, angelegt und sofort gelöscht. A8 Modell-Aufruf über `cli_adapter` (Kosten, Netz; Spuren nur bei `KS_SPUREN_AN`).

**A2. Gedächtnis (W13):** Der Starter liest das Wackler-Gedächtnis (additive Tabellen `wackler_lauf`, `wackler_test`, `wackler_fix` in `worker.sqlite`, Schema bleibt 2) und gibt es dem Skript als Temp-Datei `--gedaechtnis`; die neuen Läufe und Test-Zeilen des Skripts schreibt er im selben Vorgang wie den Bericht, nie ins Modell. Nichts wird gelöscht.

**B. Festes Skript** (`worker_wackler.py`): nur lesende `gh`-Aufrufe (`gh api` mit GET): Läufe des Workflows `ks-tests-pc`, frühere Versuche, Commits (nur der Baum-Hash), Jobs, Job-Logs, Anmerkungen, Artefakt-Liste und JUnit-Artefakt (Zip, nur im Speicher). Es schreibt keine Datei und startet keinen Workflow. Lesende Text- und Binär-Aufrufe werden nur bei HTTP 500/502/503/504 einmal nach 5 s wiederholt (zwei Gesamtversuche; Bestandswert aus `zu_hans.gh`, ⚠ BAUCH für die Erholung, kein Heilungsbeweis). Zwischenfehler, Wiederholung und Ergebnis stehen auf stderr, JSON bleibt sauber. Keine neue Gesamt-Stoppuhr; die bestehende Grenze je gh-Aufruf bleibt 60 s.

Bleibt ein einzelnes Job-Log nach Wiederholung unlesbar, läuft die übrige belegte Auswertung weiter: eigener Grund `log-serverfehler`, Zählung `log_serverfehler`, Warnung „Serverfehler nach Wiederholung“ mit Lauf, Versuch, Job, Link und Status; nie Grün ohne Beleg. Quellversuch und davon abhängiger roter Versuch samt der zugehörigen Testfälle werden nicht als abschließend bekannt exportiert und im Folgelauf erneut gelesen. HTTP 404/410 bleibt ohne Pause „Aufbewahrung abgelaufen“. Andere erschöpfte Grunddatenfehler und Authentifizierungs-/statuslose Fehler bleiben laut; der Vergleichsstand bei fehlgeschlagenem `compare` bleibt wie bisher ausdrücklich unbekannt. Der Starter zeigt harte Fehler im Chat und speichert einen Fehlerlauf ohne Ticket-Kommentar. Schreibaufrufe und ganze Routinen werden nicht wiederholt.

**Installation W17:** `python -m pip install -r requirements-worker.txt` stellt `tenacity==9.1.4` bereit. Fehlt es, endet die Routine vor jedem gh-Aufruf und jeder neuen Fall-Ablage mit Exit 1: `ABBRUCH: tenacity nicht installiert. Installation: python -m pip install -r requirements-worker.txt`. Kein Ersatzverfahren; die Starter-Fehlerablage bleibt bestehen. Lückenhinweise stehen unabhängig vom Modell ungekürzt im Bericht, Chat und bei neuen Fällen im bestehenden Kommentar; überschreitet der Kommentar 65536 Zeichen, endet der Versand laut statt zu kürzen. Ohne neue Fälle entsteht weiterhin kein Kommentar.
