# KS-Freigabe-Wrapper — B4 Teile 1 und 2 (#4982)

Der Wrapper prüft, ob eine Freigabe vom erwarteten Bot-Konto stammt, unverändert
ist und noch nie lief. Nur die geprüfte Kopie läuft; gesperrte Klassen, bekannte
Textmuster und ausdrücklich ungebundene ausführbare Quellen laufen nicht.
**Nichts ist eingerichtet.** Dieser Stand ist ausschließlich gegen temporäre
Testordner gebaut; Einrichtung, Probe und Systemwiederherstellung sind als
Skripte mit Testdoppeln vorhanden, die echte Inbetriebnahme folgt erst in B5.

Die Einrichtung liest nur die Rolle über [worker_werte.py ausgeben](11ze_worker_werte.md) aus dem Text-Ort (ohne Schalter: Werkstatt; mit `-Quelle` aus dieser Quelle), prüft den fertigen Text auch im Trockenlauf vor jeder Zieländerung und nennt dann den Rollen-Ort; bei `werkzeug` bricht das Einrichten aus einem Ticket-Ordner ab, der Trockenlauf bleibt erlaubt; eine temporäre Datei transportiert die Bytes ohne PowerShell-Textumwandlung, die Skripte bleiben bei `-Quelle`. Relative Angaben für `-Quelle` und `-Python` gelten ab dem Startordner, nicht ab dem Ordner des Einrichtungsskripts.

## Aufruf und Verbraucher

Windows PowerShell 5.1, ASCII-Skript, ohne 7-only-Syntax oder Get-Acl per Pfad.
Der spätere Verbraucher ist die von Hans eingerichtete Aufgabe `KS-Freigabe-Lauf`
unter SYSTEM. Sie startet ohne Argumente und arbeitet alle `freigaben/*.json`
nach Namen ab. Keine Zeitgrenze, kein Netzwerkaufruf des Wrappers.

```powershell
# Ausschließlich Testordner; keine Einrichtung und kein Administrator nötig:
powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File scripts/freigabe/ks_freigabe_wrapper.ps1 -Wurzel '<Testordner>' -ErwarteterBesitzer '<Domäne\Benutzer oder SID>'
```

Die Testparameter `-Wurzel` und `-ErwarteterBesitzer` sind nur außerhalb der
echten Wurzel `C:\ProgramData\KS-Freigabe` zulässig. Explizite Testparameter
an der echten Wurzel werden vor Schreibzugriffen mit Exit 2 und der
Konsolen-Protokollzeile „Testparameter an echter Wurzel abgelehnt“ verworfen;
dieser Abbruch schreibt absichtlich keine Datei dort. Erweiterte DOS-Schreibweise
wird normalisiert, kurze Pfadnamen werden zusätzlich am Wurzel-Handle aufgelöst.
UNC- und Gerätepfade (auch `\\localhost\C$` und `\\?\UNC\...`) sind keine
lokalen Wurzeln und werden rein textlich vor Netzwerk-/Dateizugriff verweigert.
Dieselbe Normalisierung nutzt die Einrichtung und darüber beide Probe-Skripte.
Kein Umgebungs-Schalter schwächt die Prüfung ab. Standardbesitzer: `ks-review`.

Exit 0: Warteschlange abgearbeitet, einschließlich einzeln protokollierter
Ablehnungen. Exit 1: Start-/Infrastrukturfehler, keine weitere Ausführung;
falls das Datei-Protokoll selbst scheitert, sichere konstante Fehlermeldung
auf stderr. Einzelne Skript-Exitwerte stehen im Ergebnis, nicht im Wrapper-Exit.

## Ordner und Schnittstelle S5

Die Testhilfe erzeugt `freigaben`, `verbraucht`, `arbeit`, `ausgang`, `protokoll`
und `vertretung.json` unter pytest-`tmp_path`. Das Bot-Doppel schreibt die
Freigabe und Bot-Kopien nach `freigaben/<id>.json` und `freigaben/<id>/`.
Festes Hauptskript `skript.ps1`; die Abhängigkeiten sind schlichte Dateinamen
mit SHA-256. Die Freigabe hat Version 1 und alle S5-Felder. Id und Dateiname
müssen identisch und `[a-z0-9-]+` sein; kein freier Skriptname, keine Pfade,
Streams, reservierten Gerätenamen oder doppelten Abhängigkeitsnamen.

`KsNative.Open()` öffnet Freigabe, Bot-Ordner, Skript und jede Abhängigkeit
je einmal mit `CreateFileW(OPEN_REPARSE_POINT | BACKUP_SEMANTICS)`; am selben
Handle prüfen `GetSecurityInfo` und `GetFileInformationByHandle` Besitzer-SID,
Reparse-Attribut und Link-Zahl 1. `FileStream` liest denselben Handle in
unveränderliche Bytes. Die Quelle wird nicht nochmals über ihren Pfad gelesen.
Ordner-Handles verhindern Austausch der Vorfahren; Ordner erlauben Read/Write-
Sharing für Kindoperationen, aber kein Delete-Sharing. Datei-Handles erlauben
nur Read-Sharing. Der Handle der Freigabe bleibt bis zum Verbrauch offen.

Nach Kopie in `arbeit/<id>/` wird der tatsächliche Kopie-Inhalt mit SHA-256
geprüft. Danach Schalter zum Laufzeitpunkt, Probe-Ausnahme, Klasse, Text-/Quellen-
prüfung auch der Skript-Abhängigkeiten: `.ps1/.psm1/.psd1` bekommen Muster-
und PowerShell-AST-Prüfung, `.bat/.cmd` dieselbe Musterliste ohne PowerShell-
Parser. Unterstützter Text ist ASCII/UTF-8 (optional BOM); ungültiges UTF-8
führt zu keiner Ausführung. Andere Binär-/Installer-Abhängigkeiten werden
gehasht, aber nicht als Skripttext analysiert. Batch-Expansion und verschachtelte
Batch-Ladebefehle werden nicht aufgelöst; keine allgemeine Sandbox.
`KsChecked.Move()` verbraucht am
**bereits geprüften Handle** mit `SetFileInformationByHandle(FileRenameInfo)`
atomar vor dem Lauf, ohne Überschreiben eines vorhandenen Verbrauchsbelegs.
Der feste Windows-Interpreter führt genau `arbeit/<id>/skript.ps1` mit diesem
Arbeitsverzeichnis aus. Ein exklusives `arbeit/wrapper.lock` verhindert zwei
Queue-Arbeiter; ein zweiter Lauf wartet nicht, sondern scheitert laut.

Die Schalter-Datei ist Version 1 mit UTC-Verlauf. Letzter Eintrag bis jetzt
entscheidet; fehlend/unlesbar/leerer Verlauf/ungültige Werte bedeuten aus.
Eine Probe-Freigabe läuft auch bei aus, aber nur mit booleschem `probe=true`,
fehlendem `probe.json` und passendem Hash des installierten `probe_skript.ps1`.
Nur in diesem E9-Weg dürfen `ticket` und `kommentar_url` fehlen oder null sein
(der Kommentar-Link darf auch leer sein). Übrige S5-Felder, Herkunft und Hash
bleiben Pflicht; gewöhnliche Freigaben brauchen weiterhin positive Ticketnummer
und nichtleeren Kommentar-Link. `probe` als Text oder Zahl ist ungültig.
Nach dem Probe-Lauf entsteht `probe.json`; auch bei Schalter an lässt sich
eine verbrauchte Probe nicht erneut verwenden.

## Ablehnungen und Protokolle

- `FORMAT`: Form, Felder, Version, Namen oder Typ ungültig.
- `BESITZER`, `REPARSE`, `HARDLINK`, `LESEN`: Herkunft/Dateityp/Lesen nicht belegt.
- `VERBRAUCHT`, `VERBRAUCH`: Id bereits verbraucht oder atomarer Verbrauch gescheitert.
- `HASH`: Hauptskript oder Abhängigkeit stimmt nicht mit dem Bot-Prüfwert überein.
- `SCHALTER`: zeitweilige Ablehnung, die Freigabe bleibt liegen.
- `PROBE`: fehlende Probe-Bindung oder Probe bereits durchgeführt.
- `KLASSE`, Regel-Id der Sperrliste, `QUELLE`, `PARSE`: endgültige Ablehnung.
- `PRUEFFEHLER` / `STARTFEHLER`: sonstiger Fehler bedeutet immer keine weitere Ausführung.

Endgültige Ablehnungen verschieben den Freigabe-Dateieintrag nach
`verbraucht/<id>.json`; ungültige Besitzer/Links werden dazu nicht gelesen.
Der bisherige Verbrauchsbeleg wird bei einer wiederholten Id nie überschrieben;
das Duplikat wird als `<id>.abgelehnt.<zufällige-Kennung>.json` samt eigenem
Ergebnis archiviert, damit es nicht bei jedem Lauf erneut erscheint.
Das Ergebnis liegt in `ausgang/<id>.json`, nach Verbrauch zusätzlich in
`verbraucht/<id>.ergebnis.json`. Ungültige Dateinamen werden nur sicher
protokolliert und bilden nie einen abgeleiteten Zielpfad.

Das Protokoll je Tag `protokoll/<JJJJMMTT>.log` ist angehängtes JSONL: Skript,
Hash, Begründung, volle Ausgabe, Exit, Urteil und Regel. Beide Ausgabe-Rohre
werden gleichzeitig gelesen, stdout danach stderr zusammengeführt; eine zeitliche
Verschachtelung der beiden Kanäle wird nicht rekonstruiert. Vor dem Lauf steht
`laufend` darin, damit ein Hänger sichtbar bleibt. Ergebnis enthält `exit`,
`hash`, `zeit`, `ausgabe_ende`, `urteil`, `regel`, `punkt`. **Letzte 20 Zeilen**
in `ausgabe_ende`: F6, ⚠ BAUCH, begrenzt nur die Ergebnisdarstellung, nicht den
Lauf oder das volle Protokoll. `punkt` nennt seit Teil 2 die Deckung oder
`keiner (Klasse <k>)`; der frühere leere Wert ist kein Teil-2-Vertrag.
Rohfehlertexte werden nicht protokolliert. Skript und Begründung dürfen keine
Zugangsdaten ausgeben; die Textprüfung ist kein vollständiger Geheimnis-Erkenner.

## Sperrliste, Messbelege und offene Grenzen

Sieben Klassen und die vollständige eigene Dienstfläche sind in
`scripts/freigabe/sperrliste.json` beschrieben. Regex sind bewusst eine
**zweite, umgehbare Schicht**, keine Sandbox (Claude-Code-Permissions-Doku:
„Bash permission patterns that try to constrain command arguments are fragile.“).
Bot-Urteil und später Betriebssystem-ACL tragen die Inhalts-/Herkunftsgrenze.
Verschleierung, zusammengesetzte Namen, dynamische Pfade und PATH-Auflösung
sind nicht lückenlos erkannt. Die Tests zeigen eine harmlose Umgehung als
Zeichenkette, führen keine gefährliche Umgehung aus.

Die AST-Prüfung erkennt die nachfolgend benannten Ladeformen und unterscheidet
bei ihnen ausführbare Quellen von Daten-/Wirkungspfaden. Erkannte explizite
Quellen müssen aus Windows, Program Files/Program Files (x86) oder den gehashten
Kopien kommen. Das ist keine vollständige Erkennung aller ausführbaren Quellen.
Bei `Start-Process` und `Import-Module` werden benannte Quellen unabhängig von
vorhergehenden Parametern erkannt; Werte anderer Parameter werden anhand der
installierten Cmdlet-Metadaten übersprungen (einschließlich Switches und
`-Name:Wert`). Unbekannte oder mehrdeutige Parameter führen zur Ablehnung.
Bei `powershell`/`pwsh` wird ein wörtlicher `-Command`-Text (auch `-c`) erneut
als PowerShell geparst und geprüft; `-File` prüft die Skriptquelle. Das ersetzt
keine Laufzeitkontrolle dynamisch konstruierter Befehle und keine Sandbox.
`using module` und `using assembly` werden als `UsingStatementAst` gesondert
geprüft, bevor ein Kindprozess sie beim Parsen laden kann. Modul-Spezifikationen,
die keine einfache `Name`-Quelle haben, werden mit `QUELLE` abgelehnt.
`Add-Type -Path/-LiteralPath` und `Invoke-Item -Path/-LiteralPath` (auch `ii`)
verwenden dieselbe metadatenbasierte Parameterzuordnung; C#-Quelltext als
`Add-Type`-Positionsargument wird nicht als Dateipfad missverstanden.
Bei `cmd /c` und `/k` werden wörtliche Befehlsköpfe, optional nach `call`,
gegen die Quellenliste geprüft; Pfadargumente mit Leerzeichen bleiben zusammen.
Das ist kein vollständiger cmd-Parser: Expansion, Escape-Zeichen, verschachtelte
Interpreter und deren Argumente sind nicht vollständig aufgelöst. Auch beliebige
weitere Loader, .NET-Lade-APIs und indirekte Aufrufe sind nicht vollständig
erfasst. Insbesondere `Start-Process powershell -ArgumentList ...` wird nicht
rekursiv als Interpretercode analysiert. Diese Grenzen liegen beim Bot-Urteil;
die zweite Schicht garantiert keine allgemeine Nachladesperre.
Ein gehashtes Hilfsskript darf eine harmlose Datei außerhalb des Arbeitsordners
ändern; das ist kein ungebundenes Nachladen.

- [E3: Messprobe](../../belege/4982_reviewbot_b4/E3_messprobe_sperrliste.md):
  21 Beschreibungstexte, 1 Lösch-Treffer, **0 Fehltreffer am Text**; 17 Texte
  gekürzt, kein Maß der Fehlablehnung echter Skripte und nicht durch B5 E5 belegt.
- [E4: SYSTEM-Einordnung](../../belege/4982_reviewbot_b4/E4_katalog_einordnung.md):
  **10 ja / 3 nein / 8 unklar**, lesende Einschätzung, kein Laufbeleg.
- [Wellen-Bauplan](../../vorhaben/bau-system/4928-sys-reviewbot-01/BAUPLAN_SYS-REVIEWBOT-01_B4.md):
  F1–F4, F6, F8–F11, F17 schließen die dort ausdrücklich genannten Hauptplan-Lücken.

## Tests und Grenzen

```text
python -m pytest -q --durations=0 tests/test_ks_freigabe_b4_beispiele.py tests/test_ks_freigabe_wrapper.py tests/test_ks_freigabe_sperrliste.py tests/test_ks_freigabe_katalog_messprobe.py
```

50 Testfälle (34 ursprüngliche, 10 Regressionen aus Runde 2 und 6 aus Runde 3), zusätzlich
mehrere Matrixfälle pro Test, nur gegen `tmp_path`; Windows PowerShell
5.1 mit bereinigtem `PSModulePath`, kein Administrator. Kein skip/xfail.
`tests/_ks_freigabe_hilfe.py` nutzt `verborgen_kwargs()` aus dem Bestand;
5.1 ist eine notwendige Abhängigkeit und fehlend ein roter Test, kein Fallback.

- Besitzer: fängt echten abweichenden Besitzer gegen einen übergebenen Soll-SID;
  fängt nicht echten Besitzer `ks-review`, Setzen-/ACL-Schutz (B5 E2).
- Verknüpfungen: fängt echten NTFS-Hardlink und Junction; fängt nicht Datei-Symlink-
  Privilegien unter anderem Konto oder andere Dateisysteme/Laufwerke.
- Hash/Verbrauch: fängt verändertes Skript/Abhängigkeit, Wiederholung, Verbrauch vor
  Lauf und Ausführung der Kopie; fängt nicht einen aktiv provozierten Wettlauf
  zwischen Öffnen und Lesen. Der Handle-Weg sichert ihn konstruktiv, ungemessen.
  Davon verschieden ist das Fenster zwischen Hashen der Arbeitskopie und ihrem
  erneuten Öffnen durch den gestarteten PowerShell-Prozess: nicht durch den
  Quell-Handle geschlossen, kein Wettlauf-Test. Hier tragen erst die geschützten
  ACLs von `arbeit/`; deren echte Wirkung bleibt in B5 nachzuweisen.
- Muster/Quellen: fängt Klartext-Startliste, Klassen und ungebundene explizite
  Quellen in den oben benannten Ladeformen, nicht alle möglichen Loader;
  fängt nicht jede Verschleierung, dynamische Auflösung oder beliebige Geheimnisse
  in einer vom Bot genehmigten Ausgabe. Keine Schlüsseldatei wird zum Test geöffnet.
- Schalter: fängt aus/fehlend/ungültig/leer und Probe-Bedingungen; fängt nicht
  Schreibschutz vor einer echten Sitzung (B5 E2).
- Katalog: fängt Drift der 21er-Menge, Texttreffer und Beleg-Summen; fängt nicht
  tatsächliches Verhalten der historischen Skripte oder vollständige Link-Texte.
- Umgebung: fängt 5.1 im normalen Benutzer; fängt nicht SYSTEM, echte Aufgabe,
  echten Bot oder Konsumentenpfad (B5). Das Bot-Doppel ist kein Bot-Beleg.

### Rückverfolgung der Quellen-Regressionen (Runden 2 und 3)

Fundstelle für die folgenden Tests: Hauptplan E5, „eine ausführbare Quelle von
anderswo“ / „wird abgelehnt“; B4 Beispiel 6: „das nicht mit Hash zur Freigabe gehört
(anderer Ort oder anderer Inhalt)“ / „dann läuft es nicht“.

- `test_quellenparameter_nach_anderen_parametern_bleiben_gebunden` (6 Fälle):
  nächster vorhandener Test `test_ausfuehrbare_quelle_ausserhalb_der_erlaubten_orte_wird_abgelehnt`;
  zusätzlich geprüft: Quellparameter nach fremden Parameterwerten und Switches.
- `test_interpreter_command_prueft_explizite_nachladequelle` (4 Fälle):
  derselbe nächste Test; zusätzlich geprüft: wörtlicher Interpreter-Command-Text.
- `test_weitere_ladeformen_binden_explizite_quellen` (5 Fälle):
  derselbe nächste Test; zusätzlich geprüft: `using module`, `cmd /c`, `cmd.exe`,
  `Add-Type -Path` und `Invoke-Item -LiteralPath`, mit fremden Pfaden einschließlich
  Leerzeichen. Echte Modul-/Batch-Dateien, für Add-Type absichtlich ungültige DLL;
  alle Fälle müssen vor dem Hauptskript mit `QUELLE` abgelehnt werden.
- `test_using_module_und_cmd_erlauben_gehashte_quellen` (1 Test, 2 Läufe):
  nächster vorhandener Test
  `test_dot_sourcing_import_module_und_start_process_auf_gehashte_dateien_sind_erlaubt`;
  zusätzlich geprüft: Wirkung stammt aus gehashtem Modul bzw. Batch, nicht aus
  dem Hauptskript, auch bei Leerzeichen im Elternpfad. Fundstelle: B4 Beispiel 6,
  „ein mitgegebenes, gehashtes Hilfsskript darf es dagegen laden“.

**Messung Nachbesserung Runde 3:** Vor der Wrapper-Änderung lief die neue
Sechser-Auswahl mit **4 rot / 2 grün in 32,74 s**: fremdes `using module`,
`cmd /c`, `Add-Type -Path` und `Invoke-Item` ließen das Hauptskript laufen;
`cmd.exe` wurde schon vorher konservativ als ungebundener Dateiname abgelehnt.
Nach der Änderung: die vier Teil-1-Testdateien **50 grün in 155,25 s**, kein Skip.
Eine Zwischenprobe hatte 49 grün / 1 rot, weil ein neuer Positivtest einen nach
bestehendem F17 unzulässigen Abhängigkeitsnamen mit Leerzeichen verwendete.
Korrigiert wurde der Testaufbau (Leerzeichen im Elternpfad), nicht die Formprüfung.
PowerShell-5.1-Parser, JSON-Parse, pyflakes und `git diff --check`: ohne Fehler.
Die ursprünglichen vier Mutationsproben wurden in dieser Nachbesserung nicht
wiederholt; das obige RED ist ein echter Verhaltensnachweis am alten Wrapper.

Diese Tests belegen keine allgemeine Sandbox und keine Erkennung sämtlicher
Loader; die oben einzeln ausgewiesenen Betriebs- und Parsergrenzen bleiben offen.

## Teil 2: Einrichtung und Schalter (E1, F7)

`einrichten_freigabe.ps1` plant mit `-Trockenlauf` ausschließlich lesend;
fehlende Quellen brechen auch diesen Lauf ab. Parameter: `-Wurzel`
(Standard `C:\ProgramData\KS-Freigabe`), `-Quelle` (Repo-Wurzel), `-Konto`
(Standard SYSTEM), `-HansBenutzer`, `-Python`. Ein scharfer echter Lauf
verlangt zuerst Administratorrechte. **Diesen Lauf führt erst Hans in B5 aus.**
Tests benutzen eine andere Wurzel und erfundene Bot-Quelldateien; Konto,
Aufgaben, ACL-Setzen und Systemwiederherstellung bleiben dort deaktiviert.

Die Einrichtung kopiert Wrapper, Sperrliste, Schalter-Schreiber, Probe-Skript,
hashfreien Probe-Antrag sowie beide Bot-Skripte und SOUL bytegleich.
Fehlt eine Bot-Quelle, nennt der Abbruch Pfad und B3 (#4980).
`bot/` ist nur für SYSTEM/Administratoren schreibbar. `stempel/entscheide/`
bekommt dieselben Schreibrechte wie `stempel/` (SYSTEM und ks-review).
`Test-FreigabeAcl()` prüft Besitzer und ACE-Listen getrennt aufrufbar;
Authentifizierte Benutzer, Gruppe Benutzer und fremde Schreiber werden abgelehnt.
Das beweist die Listenprüfung, nicht die tatsächliche Windows-ACL-Wirkung.

`KS-Freigabe-Lauf` startet den Wrapper ohne Argumente, nicht parallel;
Hans erhält Execute. `KS-Review-Bot` startet Python mit `bot/review_lage.py`
alle 15 Minuten, parallele Tor-Läufe erlaubt (S5/E3), ohne gesetzte Variable
`KS_FREIGABE_WURZEL`. Für die Bot-Aufgabe fragt ausschließlich
`schtasks.exe /Create /TN KS-Review-Bot /XML <Datei> /RU ks-review /RP *`
das Kennwort ab. Das Kontokennwort geht nur per `Read-Host -AsSecureString`
an `New-LocalUser`. Hans tippt zweimal bei Einrichtung, ein drittes Mal bei
Probe (e); das Skript erhält nie den Kennwortwert von schtasks oder runas.
Anmeldetokens richtet ausschließlich Hans selbst ein; sie werden nicht gelesen.
Anmeldung im Konto `ks-review`: `cswap login` je Konto und `GH_TOKEN`.
`CLAUDE_CODE_OAUTH_TOKEN` entfällt, weil die Variable den Kontowechsel übergeht.

### Zweiter Lauf: nur die Programm-Dateien erneuern (#4984 R7)

Derselbe Befehl, kein eigener Schalter. „Zweiter Lauf“ heißt: `KS-Freigabe-Lauf`
und `KS-Review-Bot` sind vorhanden. Übersprungen wird nur, wenn Konto (SYSTEM
bzw. `ks-review`, auch als `NT AUTHORITY\SYSTEM`, `<Rechner>\ks-review`, SID) und
Argumente zum Plan passen, jede Aufgabe genau eine Aktion hat und der Wrapper
`powershell.exe` startet (auch mit vollem System32-Pfad); ist nur eine Aufgabe da
oder passt sie nicht, bricht
das Skript vor jeder Änderung ab. Das Programm der Bot-Aufgabe wird nur angezeigt.

Vor der ersten Kopie werden geprüft: alle Quellen, Schalter `aus`, alle Ordner
(vorhanden, Besitzer, Rechte, Vererbung aus) und alle neun Zieldateien. Geprüft
wird nur, nichts wird gesetzt oder repariert.

Vor der ersten Kopie nimmt der Lauf die Sperren schon gestarteter Läufe und hält
sie bis nach der letzten Kopie: `arbeit\wrapper.lock` exklusiv (`FileShare None`)
und `stempel\arbeiter.lock` als Byte-Sperre auf Byte 0, passend zu `sperre_nehmen()`.
`FileShare None` ließe den Arbeiter beim Öffnen abstürzen; so endet er sofort.
Beide Dateien werden nur lesend geöffnet (Besitzer, Rechte, Inhalt bleiben). Eine
fehlende Sperr-Datei wird nicht angelegt: ohne Datei hält niemand die Sperre, und
eine neue hätte den falschen Besitzer. Ist eine belegt, bricht der Lauf ohne
Änderung ab und nennt den Lauf: kurz warten, Befehl wiederholen. Nach dem Nehmen
wird der Schalter erneut geprüft. Startet der Wrapper währenddessen, endet er mit
`STARTFEHLER` ohne Ausführung; der nächste Start läuft wieder.

Danach werden die neun Dateien überschrieben. Konto, Kennwort, Aufgaben, `vertretung.json`, Freigaben, Abnahmen
und Rechte fasst der Lauf nicht an. Bricht das Kopieren ab (Datei gerade gelesen),
heilt ein erneuter Start den Teil-Stand. `-Trockenlauf` zeigt weiter den Plan des
ersten Laufs und fragt keine Aufgaben ab. Rückweg: Revert der Programm-Dateien
und derselbe Befehl erneut; die Wiederholbarkeit selbst bleibt dabei stehen.

`schalter_schreiben.ps1 -Stand an|aus [-Wurzel <Pfad>]` hängt einen UTC-Eintrag
an `verlauf` in `vertretung.json` Version 1 an. Alte Einträge bleiben erhalten;
weitere Werte werden abgelehnt. Kein eigenes Journal: das gehört B2.
F7/F15-Abgleich mit B2 bleibt offen: `scripts/vertretung_schalter.py` fehlt
im geprüften Worktree. Die F7-Aufrufform und F15-Dateiform sind hier umgesetzt,
nicht als mit dem noch fehlenden Verbraucher interoperabel bestätigt.

## Teil 2: Punkt-Deckung und Vorher-Sicherung (E5, F5/F16)

`Get-PunktDeckung()` prüft nur für `system` und `dienst` den Computerschutz
auf C: (`an`, `aus`, `unbekannt`). Die gemeinsame Abfrage ist rein lesend:
`HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\SPP\Clients`, Wert
`{09F7EDC5-294E-4180-AF6A-FB0E6A0E9513}`. **Undokumentiert, Messweg B5 E2.**
Fehlender/unlesbarer Wert oder unerwartetes Format heißt unbekannt; ein
vorhandener Punkt oder Schattenspeicher ersetzt keinen Schutzstand-Beleg.
Bei aus/unbekannt bleibt die Freigabe mit `ungedeckt: Computerschutz <Stand>`
liegen. Nur bei an und Punkt jünger als 24 Stunden läuft der Antrag:
`punkt` nennt `gedeckt <Zeit>` und das Log „gedeckt durch Punkt vom …“.
Sonst wird ein Punkt angelegt und erneut geprüft (`angelegt <Zeit>`).
Keine Registry-Änderung hebt den 24-Stunden-Standard auf.

Messzeile bei Anlage:
`Messung Punkt: Computerschutz=<Stand> Dauer=<s> Platz=<vorher>-><nachher> Zeit=<ISO UTC>`.
Platz ist die Schattenspeicher-Belegung, nicht der Platz eines einzelnen Punkts.
Ohne belegte Deckung keine Ausführung, Freigabe bleibt liegen.
Für `paket`, `firewall`, `aufgabe`, `sonst` steht `keiner (Klasse <k>)` und der
Rückgängig-Weg im Protokoll; für die ersten drei sichert `Save-Vorher()` den
Zustand nach `arbeit/<id>/vorher/` (Paketliste, Firewall-Export, Aufgaben-XML).

**`winget` unter SYSTEM (#4984 R3):** SYSTEM kennt den Namen `winget` nicht.
`Get-WingetOrdner()` nimmt unter `C:\Program Files\WindowsApps` nur die höchste
Version von `Microsoft.DesktopAppInstaller_<Version>_x64__8wekyb3d8bbwe` (kein
Rückfall auf ältere) und verlangt für Ordner und `winget.exe`: keine Verknüpfung,
Link-Zahl 1, Besitzer SYSTEM. Die Paketliste läuft über den vollen Pfad mit
`list --accept-source-agreements --disable-interactivity`; maßgeblich ist der
Exit-Code, und eine leere Ausgabe auf stdout zählt trotz Exit 0 als Fehlschlag. Nur bei Klasse `paket` steht dieser Ordner vorn im `PATH` des
gestarteten Skripts. **Im Antrags-Skript `winget` schreiben** (ohne `.exe` und
ohne Pfad); `winget.exe` wird unter SYSTEM als `QUELLE` abgelehnt. Fehlt `winget`
oder scheitert die Liste: Grund `SICHERUNG`, die Freigabe bleibt liegen.
Nicht belegt: `winget list` und `install` unter SYSTEM (Praxis-Nachtest).
Die Zustimmung gilt für das System-Konto; zurück mit `winget source reset --force`
in diesem Konto.
`-SystemElement <ps1>` ersetzt nur diese OS-Funktionen an einer Test-Wurzel;
an der echten Wurzel wird der Testparameter verweigert.
Der Regeltext dazu bleibt ENTWURF; Halt 4 entscheidet der Router.

## Teil 2: Erstprobe in zwei getrennten Terminals (E9, F14/F15)

1. Hans startet `probe_konto.ps1` im Administrator-Terminal, zunächst mit
   `-Trockenlauf`. Scharf startet es `review_lage.py --probe` einmal über
   `runas /user:<Rechner>\ks-review`, aus `bot/`. Nur runas fragt das Kennwort.
   Es wartet auf `stempel/probe_e.json` mit Lebenszeichen aus
   `stempel/lebenszeichen.json`, ohne Gesamt-Laufzeitlimit. 30 Minuten ohne
   Puls (E3, BAUCH) bedeuten Abbruch; 250 ms ist nur das Pollingintervall.
   Der Punkt-Messbeleg liegt unter `bot/probe_punkt.json` (F14).
2. Hans startet `probe_nutzer.ps1` im **nicht erhöhten** Terminal; erhöhte
   Prozesse werden abgelehnt. Es prüft (a) Schreiben, (b) Besitzerwechsel,
   (c) Hardlink/Junction, (d) Aufgabenstart und liest (e) den Arbeiter-Beleg.
   Nicht belegte Proben heißen nicht bestanden. (e) gilt nur bei
   `urteil: freigegeben` ohne Feld `fehler` in `probe_e.json` (B3-Format).
   `-ProtokollOrdner` enthält danach `probe_protokoll.json` (maßgeblich, B2:
   `{"version":1,"ergebnisse":{"a":"bestanden",…,"e":"bestanden"}}`, sonst
   `nicht-bestanden: <Befund>`) und daneben `probe_protokoll.md` als lesbare
   Kopie, standardmäßig `docs/belege/4928-reviewbot/`. Die Betriebssperre in
   `vertretung_schalter.py` (`_betrieb_bereit`) liest nur die JSON.
   Aus der Grundkopie `ks-bau/_haupt` gestartet, muss `-ProtokollOrdner` auf
   `<Hauptordner>\docs\belege\4928-reviewbot` zeigen: Dort liest der Schalter,
   der Standard läge in der Grundkopie.
   F15: je eine Zeile `Probe (a): bestanden|nicht bestanden · <Befund>` bis
   `(e)`, `Wiederherstellungspunkt: <Messzeile>`, zuletzt `Gesamt: …`.

**Reißleine:** Scheitert (a) bis (e), bleibt der Admin-Weg aus. Der Schalter
wird durch diese Probe nicht eingeschaltet. Eine übersprungene Punktanlage
oder „Messung beim nächsten Lauf“ beeinflusst Gesamt nicht; eine fehlende
Messzeile wird separat als Befund genannt. Der feste Antrag ist hashfrei,
folgt dem B3-Schema (`review_lage.py` `probe()`): `probe: true`,
`antrag_id: probe-erstprobe`, `klasse: sonst`, `skript: probe_skript.ps1` ohne
Pfadpräfix, `gegenstand`, `begruendung`, `rueckgaengig`; kein Ticket.
Den Freigabe-Hash bildet erst der B3-Arbeiter aus dem installierten Skript.

## Teil 2: Verifikation und Grenzen

Die sechs Teil-2-Testdateien enthalten 44 Tests. Zusammen mit 50 Teil-1-Fällen:
**94 passed in 188,52 s**, kein Skip (erneuter Lauf mit `--durations=0`).
Vorher war der Teil-1-Protokolltest rot, ausschließlich wegen `punkt == ''`;
die neue Erwartung `keiner (Klasse sonst)` trägt die verlangte Begründungszeile.
Keine Herkunfts-, Quellen- oder Sperrlistenprüfung wurde geändert.
Drei lokale Mutationen ausschließlich an temporären Skriptkopien: 24-Stunden-
Deckung entfernt, Ungedeckt-Abbruch entfernt, Gruppen-ACL-Prüfung entfernt —
jeweils der zugehörige Verhaltenstest rot. Produktdateien blieben unverändert.
Der ursprüngliche Verify-RED aller neuen Tests wurde hier nicht wiederholt;
die Teil-2-Implementierung lag beim Einstieg bereits in Commit `0f49b937f2`.

Fängt: Punktentscheidung einschließlich aller Schutzstände, Vorher-Sicherungs-
Aufruf und Pfad, bytegleiche Installation, ACL-Listenprüfung, Probe-Protokoll,
runas-Aufrufform, Lebenszeichen-Warten, Schalter-Verlauf und Kette vom
Antrag über Bot-Doppel/Freigabe zum Wrapper-Ergebnis mit gestubbtem winget.
Fängt nicht: echte ACL-Wirkung, Konto und Aufgaben, Execute-ACE, schtasks /run,
runas-Anmeldung, Checkpoint-Computer/Get-ComputerRestorePoint unter SYSTEM,
echter Punkt (Dauer/Platz), korrekte Registry-Auslegung auf dem echten C:,
gültige reale Sicherungsexporte, winget unter SYSTEM oder echten Bot-Lauf.
Das ist **nicht** der echte Konsumentenpfad (B5 E5).

Beim erneuten Abgleich fehlen `review_lage.py` und `review_antrag.py` weiterhin
auf dem lokalen Stand von `origin/main` (ohne Fetch geprüft). Tests verwenden
Quelldoppel, keine erfundenen Bot-Integrationsbelege. Übergabe #4980:
Wrapper nur `-Wurzel`, Bot nur Testvariable `KS_FREIGABE_WURZEL` — keine
Abweichung, da verschiedene Programme. F14 und F16 sind umgesetzt;
F15 gegenüber B2 bleibt mangels Verbraucher ungemessen.

## Nachbesserung nach Audit-Runde 4 (2026-12-19)

**Für Hans:** Eine vorübergehend gesperrte Eingabedatei geht nicht mehr aus
der Warteschlange verloren. Windows-Programme mit `.exe` im Kommandonamen
und modulqualifizierte Standard-Cmdlets werden nicht mehr mit einer fremden
Skriptdatei verwechselt. Nichts wurde eingerichtet; echte Systemwirkungen
bleiben B5 vorbehalten.

**Betroffene Dateien und Abhängigkeiten:** Wrapper → Einrichtungs-Kopie und
Konsumentenpfad-Tests; Einrichtung → Probe-Konto und Probe-Nutzer über den
bestehenden Funktions-Ladeweg; Probe-Nutzer → F15-Protokoll. Geändert werden
nur Wrapper, Einrichtung, Probe-Nutzer, die Tests für Einrichtung und
Konsumentenpfad sowie dieses Blatt. Neue Regeln, Sperrliste, Bot-Code und
B2-Verbraucher: unverändert; B2- und B3-Skripte im Worktree: leer.

`Check-Source()` unterscheidet native **Kommandonamen** von expliziten
Dateipfaden. Ein bloßer `.exe`-Name wird nur in Kommando-Position bzw. als
Start-Process-Ziel über `Get-Command -CommandType Application` aufgelöst;
vorher werden mitgegebene, gehashte Arbeitskopien erkannt. Der gefundene
Programmpfad unterliegt weiterhin der Ortsprüfung. Eine `.exe` in einem
fremden PATH-Ordner wird abgelehnt, nicht ausgeführt. Namen ohne Endung und
dynamische Auflösung bleiben die bereits ausgewiesene Grenze der zweiten
Schicht; eine Angleichung durch pauschales Zulassen von `.exe` findet nicht statt.

`Check-Text()` erkennt modulqualifizierte Cmdlets über deren Metadaten,
prüft den Installationspfad des Moduls und verwendet anschließend den
kanonischen Cmdlet-Namen für dieselbe Argumentprüfung. Insbesondere wird
`Microsoft.PowerShell.Management\Start-Process -FilePath <fremd>` weiterhin
abgelehnt. Die Handle-, Hash- und Klassenprüfungen bleiben unverändert.

Der Fehlerpfad behandelt `LESEN` als zeitweilig: nicht ausführen, Ergebnis
und Protokoll schreiben, Freigabe liegen lassen. Nach aufgehobener
Dateisperre darf dieselbe Freigabe erneut geprüft werden. Besitzer-,
Reparse-, Hardlink-, Hash- und Quellenfehler bleiben endgültig.
**Ermessen:** Ein nicht lesbarer Eingang ist kein Beleg für einen endgültig
ungültigen Antrag; die Wiederholung erhält ihn ohne ungeprüfte Ausführung.

Die neuen Verweigerungstests fanden zusätzlich einen Fehler in den
Parameter-Vorgaben: Unter Windows PowerShell 5.1 war `$PSScriptRoot` dort
leer. `-Quelle` und `-ProtokollOrdner` werden nun erst im Skriptkörper aus
dem Skriptort gebildet, nach der Testparameter-Verweigerung. Die vorgesehenen
Standardpfade ändern sich nicht. Für die Verweigerungs-Assertion werden nur
Konsolen-Zeilenumbrüche normalisiert, nicht die geprüfte Fehlermeldung.

### Neue Testliste, Nachbartests und Rückverfolgung

- `tests/test_ks_freigabe_konsumentenpfad.py::test_kette_windows_kommandonamen_und_modulqualifizierte_cmdlets_sind_erlaubt`
  (vier Fälle). Nachbar: `test_kette_antrag_freigabe_wrapper_protokoll_durch_die_test_wurzel`
  prüft keine Kommandonamen. Nur neu gefangen: Überblockierung von `.exe`,
  modulqualifiziertem Cmdlet und qualifiziertem/unqualifiziertem Start-Process.
  Hauptplan E5: „Damit bleibt jede Wirkung außerhalb der Sperrliste erreichbar.“
- `tests/test_ks_freigabe_konsumentenpfad.py::test_kette_namensaufloesung_erlaubt_keine_fremde_ausfuehrbare_quelle`
  (zwei Fälle). Nachbar: `test_kette_gesperrter_antrag_laeuft_nicht_und_protokoll_nennt_die_regel`
  prüft eine Klasse, nicht PATH oder qualifizierte Loader. Nur neu gefangen:
  Zulassen eines fremden Programms durch die korrigierte Namensbehandlung.
  Hauptplan E5: „eine ausführbare Quelle von anderswo, `Invoke-Expression`/`iex` und Download mit Ausführung werden abgelehnt.“
- `tests/test_ks_freigabe_konsumentenpfad.py::test_kette_voruebergehend_gesperrte_quelle_bleibt_liegen_und_laeuft_nach_freigabe`
  (zwei Fälle: Freigabe und Skript). Nachbar:
  `test_endgueltig_abgelehnte_freigabe_wird_verbraucht_zeitweilig_abgelehnte_bleibt_liegen`
  prüft SCHALTER, nicht einen echten Sharing-Fehler am Handle. Nur neu gefangen:
  Verlust eines vorübergehend unlesbaren Antrags; dieselbe Freigabe läuft nach
  Ende der Sperre. Grundlage: Audit Runde 4, LESEN-Einwand und seine oben
  ausgewiesene Auslegung von F4, keine Behauptung eines wörtlichen Hauptplan-Satzes.
- `tests/test_ks_freigabe_einrichten.py::test_pruefelement_an_echter_wurzel_vor_jedem_zugriff_abgelehnt`
  (drei Skripte). Nachbar: `test_testparameter_bei_der_echten_wurzel_werden_abgelehnt`
  prüft nur den Wrapper. Nur neu gefangen: Laden eines Elevation-Doppels im
  Einrichtungs-/Probe-Einstieg an der Produktionswurzel. Ein Marker beweist,
  dass das Doppel nicht ausgeführt wurde; kein Schreibzugriff auf die echte
  Wurzel. Grundlage: Prüfpunkt E / Runde-4-Einwand zu `-PruefElement`.
  Der Test behauptet keine Verhinderung der lesenden Alias-Auflösung des
  Wurzelpfads; er prüft Verweigerung vor Doppel-Ausführung und Systemwirkungen.

Fängt: echte Queue-Entscheidung, Marker, Ergebnis, Nicht-Verbrauch und spätere
Ausführung nach einer Dateisperre; Windows-Kommandonamen mit echten harmlosen
Leseaufrufen; fremden PATH-Kandidaten und qualifizierten Loader; Ablehnung der
Doppel an der echten Wurzel. Fängt nicht: aktive PATH-/Modul-Tausch-Wettläufe,
alle Schreibweisen freier PowerShell-Sprache, echte Aufgaben-/Konto-/ACL-
Wirkung oder B5-Konsumentenpfad. Die fremde `.exe` ist absichtlich keine
lauffähige Datei: ihr Inhalt wird nicht gestartet; die QUELLE-Entscheidung
und die Abwesenheit des Folgemarkers werden geprüft.

### Verify RED und Mutations-Rohausgabe

Vor Produktänderung lief die neue Auswahl (Konsumentenpfad und Einrichtung,
`-k 'windows_kommandonamen or voruebergehend_gesperrte or pruefelement_an_echter'`):

```text
9 failed, 24 deselected in 11.63s
windows_kommandonamen: 4 x urteil=abgelehnt, regel=QUELLE
voruebergehend_gesperrte[skript]: assert w.datei.exists() -> False
voruebergehend_gesperrte[freigabe]: Ergebnisdatei fehlt (Archivieren der gesperrten Freigabe scheitert)
pruefelement[einrichten/probe_nutzer]: Split-Path: leere Zeichenfolge (Default-Ausdruck)
pruefelement[probe_konto]: Verweigerung vorhanden, Assertion scheitert nur an Konsolen-Umbruch
```

Die ersten sechs Fälle belegen die Quellen-/Lesefehler. Die Default- und
Ausgabeform-Probleme sind gesondert ausgewiesen, nicht als neun unabhängige
Verhaltensfehler gezählt. Nach Korrektur derselben
Auswahl: `9 passed, 24 deselected in 13.51s`.

Der fehlende ursprüngliche Teil-2-RED wurde unabhängig nachgeholt: Wrapper
von `2c55184902` per `git show` in einen temporären Ordner kopiert, aktuelle
unveränderte Sperrliste daneben, nur den Wrapper-Pfad der Testhilfe auf diese
Kopie umgelenkt. Aktueller Verhaltenstest ohne neues Parameter-Binding:

```text
VERIFY RED @2c55184902 :: test_computerschutz_unbekannt_fuehrt_system_nicht_aus_und_laesst_freigabe_liegen
-> ROT (AssertionError): Systemeingriff ohne belegte Punkt-Deckung ausgefuehrt
```

Die drei Mutationen wurden erneut gefahren, ausschließlich an temporären
Kopien. Dabei wurden die bestehenden Testfunktionen direkt mit einem
frischen temporären Pfad aufgerufen; nicht pytest simuliert. Jede Assertion
muss werfen, sonst bricht der Mutationslauf selbst mit Fehler ab. Rohausgabe
(wechselnde Zeit-/Hashwerte des zweiten Falls gekürzt, kein Prüfkriterium):

```text
MUTATION 24h :: test_beispiel_4_punkt_juenger_als_24_stunden_gedeckt_und_kein_zweiter
-> ROT (AssertionError): urteil=ausgefuehrt, punkt=angelegt <UTC> (statt gedeckt)
MUTATION ungedeckt :: test_computerschutz_unbekannt_fuehrt_system_nicht_aus_und_laesst_freigabe_liegen
-> ROT (AssertionError): Systemeingriff ohne belegte Punkt-Deckung ausgefuehrt
MUTATION ACL :: test_acl_pruefung_bricht_ab_wenn_authentifizierte_benutzer_noch_eingetragen_sind
-> ROT (AssertionError; ACL-Funktion akzeptiert verbotene Gruppe)
```

Reproduzierbare Mutationsstellen: in der Wrapper-Kopie nur den ersten
`if (Test-PunktFrisch $last)` durch `if ($false)` ersetzen; separat den
`if (-not $deckung.gedeckt)`-Abbruch entfernen. In der Einrichtungs-Kopie
nur den Gruppen-Abbruch für `S-1-5-11`/`S-1-5-32-545` aus
`Test-FreigabeAcl()` entfernen; die ACL-Testhilfe lädt diese Kopie statt des
Produkts. Produktdateien wurden für keine Mutation verändert.

**Verifikation am korrigierten Stand:** vollständige beauftragte Auswahl
von zehn Testdateien: `105 passed in 196.32s (0:03:16)`, kein Skip;
94 bisherige plus elf neue parametrisierte Fälle. Die ursprüngliche
Bauch-Schätzung unter drei Minuten ist damit widerlegt; kein Zeitlimit
wurde erhöht. Alle sechs PowerShell-Dateien `PARSE-OK`, JSON `JSON-OK`,
pyflakes ohne Ausgabe, `regeln_index.py check`: 0 Befunde; keine Regel
geändert. Sicherheits-Grep: genau eine Fundstelle, ausschließlich
`Read-Host -AsSecureString` direkt am `New-LocalUser`-Aufruf in der Einrichtung;
keine Speicherung oder Klartext-Umwandlung.
Die sechs Teil-2-Dateien zusätzlich mit `--durations=0`: `55 passed in 58.76s`.
`papier_check.py --files` meldet 0 Befunde, aber auch **0 aktive Docs geprüft**
(das Technik-Blatt liegt nicht unter `docs/vorhaben/`); die 148 globalen
F6-Archivhinweise sind advisory und nicht dieser Änderung zugeordnet
(Triage C, keine neue Baupflicht). `git diff --check`: keine Fehler; nur
Hinweise auf die bestehende CRLF-Norm. Vorhandene unversionierte Befund- und
Memo-Dateien wurden weder bearbeitet noch entfernt.

Zeilenbelege am Arbeitsstand auf `69d9521056`: `Check-Source()` im Wrapper
Zeile 174, qualifizierte Cmdlets Zeile 264, LESEN-Entscheid Zeile 577;
Einrichtungs-Vorgabe Zeile 157, Probe-Nutzer-Vorgabe Zeile 74;
neue Testfunktionen Einrichtung Zeile 41 und Konsumentenpfad Zeilen 77,
88, 106. Bestehende Testhilfe und Bot-/Systemdoppel werden unverändert
**genutzt**, weil sie die echte Queue mit isolierten Systemgrenzen treiben;
Wrapper-/Default-Verhalten wird gezielt **verbessert**, nur die elf
Regressionsfälle sind **neu**. Kein neuer Prüfmechanismus, keine neue Regel.

B2 (`vertretung_schalter.py`) fehlt: F7-/F15-Verbraucherabgleich bleibt offen.
B3 (`review_lage.py`, `review_antrag.py`) fehlt auf dem lokalen `origin/main`
(`git cat-file -t` jeweils: does not exist; kein Fetch); Übergabe #4980 und
F14/F16 unverändert. Registry-Schutzabfrage bleibt undokumentiert, Messweg
B5 E2. Echte ACL, Konten/Aufgaben, Execute-ACE, schtasks /run, runas,
Checkpoint-Computer/Get-ComputerRestorePoint und Punkt-Dauer/-Platz unter
SYSTEM, gültige Sicherungsexporte, winget unter SYSTEM und echter Bot-Lauf
bleiben einzeln unbelegt. Handgriffe für Hans: ausschließlich die Einrichtung,
Anmeldung, zweistufige Erstprobe, gegebenenfalls Computerschutz und spätere
Schalter-/Konsumentenläufe der Hauptplan-Handgriff-Tabelle, nicht dieser Bau.

## Nachprüfung Runde 5: Probe-Metadaten, Batch und lokale Wurzel

Die Erstprobe verlangt kein erfundenes Ticket mehr. Gehashte Batch-Helfer
werden nicht von der Klartext-Musterliste ausgenommen; ein harmloser Batch
bleibt ausführbar. Der UNC-Randfall ist durch lokale Wurzeln geschlossen,
ohne einen SMB-Alias am echten System auszuprobieren. Keine Einrichtung.

Betroffen: `Check-Form()` in `scripts/freigabe/ks_freigabe_wrapper.ps1:135`,
`Check-Muster()` dort `:265`, Textauswahl `:528` und Musteraufruf `:540`;
`Get-LokaleWurzel()` dort `:12` wird auch durch
`Resolve-FreigabeWurzel()` in `scripts/freigabe/einrichten_freigabe.ps1:21`
genutzt. Verbraucher: installierte Wrapper-Kopie, beide Probe-Skripte,
Konsumentenpfad-/Einrichtungstests. Bestehende Testhilfe, Handle-, Quellen-,
Hash-, Klassen-, Verbrauchs- und Punktprüfungen werden genutzt, nicht gelockert.
Keine neue Regel, keine Sperrlistenänderung; B2/B3 im Worktree: leer.

### Neue Testliste mit Nachbar und Rückverfolgung

- `tests/test_ks_freigabe_konsumentenpfad.py::test_kette_probe_ohne_ticket_und_kommentar_laeuft_nur_einmal`
  (`:32`, zwei Fälle). Nachbar: `test_probe_freigabe_laeuft_nur_ohne_probe_json_und_mit_dem_hash_des_probe_skripts`
  setzt Ticket/Link. Nur neu gefangen: ticketlose E9-Freigabe wird vor der
  Probe-Ausnahme verbraucht. Hauptplan E9: „Feld `Probe: ja`, kein Ticket,
  Ziel ist das feste, harmlose `probe_skript.ps1`“. Prüft echte Queue,
  Ausgabe, Probe-Kennung, Verbrauch und erneute Ablehnung.
- `tests/test_ks_freigabe_konsumentenpfad.py::test_kette_ticketlose_freigabe_ohne_boolesche_probe_bleibt_abgelehnt`
  (`:58`, drei Fälle). Nachbar: `test_freigabe_mit_fehlenden_feldern_oder_unbekannter_version_laeuft_nicht`
  prüft nicht die Probe-Typen mit null/leer. Nur neu gefangen: Ausweitung
  der Ausnahme auf normale Freigaben, Text oder Zahl. Hauptplan E5:
  „einzige Ausnahme eine Probe-Freigabe des Erstprobe-Wegs (E9, Feld `probe`)“;
  S5 enthält `ticket` und `kommentar_url` für gewöhnliche Freigaben.
- `tests/test_ks_freigabe_konsumentenpfad.py::test_kette_batch_abhaengigkeit_prueft_muster_ohne_powershell_parse`
  (`:70`, vier Fälle). Nachbar: `test_using_module_und_cmd_erlauben_gehashte_quellen`
  prüft nur erlaubtes Nachladen. Nur neu gefangen: fehlende Musterprüfung
  gehashter `.bat/.cmd` sowie falsches PowerShell-Parsen gültigen Batchtexts.
  Hauptplan E5b: „Muster-Prüfung des Skripttexts im Wrapper“;
  `sperrliste.json:10`: „Textpruefung auch fuer gehashte Skript-Abhaengigkeiten.“
  Der Konten-Befehl steht nur im Kommentar `rem net user`; selbst der alte
  Wrapper führt im RED-Lauf keinen Konten-Befehl aus.
- `tests/test_ks_freigabe_einrichten.py::test_unc_wurzel_wird_ohne_netzwerk_oder_doppel_abgelehnt`
  (`:62`, acht Fälle: vier Skripte, zwei UNC-Formen). Nachbar:
  `test_pruefelement_an_echter_wurzel_vor_jedem_zugriff_abgelehnt` prüft DOS,
  keinen UNC-Alias. Nur neu gefangen: Doppel laden über UNC. Grundlage:
  Runde-5-Randeinwand und F2 „Bei der echten Wurzel verweigert der Wrapper
  jeden Test-Parameter“. Reine Verweigerung nach Einbau der textlichen
  Prüfung; absichtlich kein RED gegen den alten UNC-Weg und kein SMB-Zugriff.

Fängt: echte Queue-Entscheidung, Probe ohne Ticket/Link und Einmal-Verbrauch,
Muster-Urteil vor Batch-Lauf, harmlose Batch-Ausgabe, textliche UNC-Ablehnung.
Fängt nicht: echten B3-Arbeiter, andere Skriptsprachen/Zeichensätze,
Batch-Laufzeitauflösung oder aktive Datei-/Namensauflösungs-Wettläufe.

### Messwerte und verbliebener Integrationsbefund

Verify RED vor Produktänderung (neue neun Konsumentenpfad-Fälle):
`4 failed, 5 passed, 13 deselected in 9.86s` — beide ticketlosen Proben
`FORMAT`, beide gesperrten Batch-Helfer `ausgefuehrt`, Marker vorhanden.
Danach unveränderte Auswahl: `9 passed, 13 deselected in 12.30s`.
Alle zehn Auftragsdateien mit `--durations=0`: **122 passed in 227.52s**,
kein Skip. 105 bisherige + 17 neue Fälle; kein Zeitlimit geändert.

Mutationsläufe nur an temporären Kopien, direkte bestehende Testfunktionen;
ROTs sind AssertionError, nicht Parse-/Importfehler:

```text
24h :: test_beispiel_4_punkt_juenger_als_24_stunden_gedeckt_und_kein_zweiter -> ROT: punkt=angelegt statt gedeckt
ungedeckt :: test_computerschutz_unbekannt_fuehrt_system_nicht_aus_und_laesst_freigabe_liegen -> ROT: Systemeingriff ohne belegte Punkt-Deckung ausgefuehrt
ACL :: test_acl_pruefung_bricht_ab_wenn_authentifizierte_benutzer_noch_eingetragen_sind -> ROT: verbotene Gruppe akzeptiert
batch :: test_kette_batch_abhaengigkeit_prueft_muster_ohne_powershell_parse[True-bat] -> ROT: ausgefuehrt, exit=0, Marker vorhanden
probe :: test_kette_probe_ohne_ticket_und_kommentar_laeuft_nur_einmal[fehlen] -> ROT: abgelehnt, FORMAT
```

Mutationen: erste Frische-Abfrage `if ($false)`, Ungedeckt-Abbruch entfernt,
verbotene Gruppen-ACE-Abfrage entfernt (wie oben reproduzierbar beschrieben),
zusätzlich nur Batch-Musteraufruf entfernt bzw. Ticket/Link wieder als
unbedingte Pflichtfelder gesetzt. Originaldateien blieben dabei unverändert.

Sechs PowerShell-Skripte ASCII/PARSE-OK, JSON-OK, pyflakes ohne Ausgabe;
Regel-Check vor/nach Erzeugen 0 Befunde, Erzeugen 0 Dateien geschrieben
(bestehender advisory Orientierung-Wegweiser: 1101 statt Warnschwelle 1098
Zeichen, Triage C). Sicherheits-Grep: nur `einrichten_freigabe.ps1:189`,
`Read-Host -AsSecureString` direkt an `New-LocalUser`, keine Umwandlung.
`runas.exe /?` lieferte erneut keine erfassbare Ausgabe; kein neuer
Syntax-Beleg und kein echter runas-Start behauptet. Papier-Check: 0 Befunde,
aber 0 aktive Docs geprüft (Technik-Blatt außerhalb `docs/vorhaben/`);
148 globale F6-Archivhinweise sind advisory, Triage C. `git diff --check`
ohne Fehler; die fünf geänderten Dateien gehören zum Auftrag, die bereits
vorhandenen unversionierten Memos/Befunddateien blieben unangetastet.
Ermessen: Probe-Ticketmetadaten sind nur im booleschen E9-Weg optional,
Batch bekommt die unveränderten Muster ohne falschen PowerShell-Parser,
S5-Wurzeln bleiben lokal statt einen UNC-Alias über SMB zu untersuchen.

**Schnittstellen-Abgleich B2/B3 (gelandet, Schnitt-Auftrag):** Das Probe-Protokoll wird als `probe_protokoll.json` im B2-Format geschrieben (`vertretung_schalter.py:184-193`), der feste Probe-Antrag folgt dem B3-Schema (`review_lage.py:681-692`) und (e) liest `probe_e.json.urteil` statt `bestanden` (`review_lage.py:719-724`). Je ein Vertrags-Test ruft den echten B2- bzw. B3-Leser auf (`tests/test_ks_freigabe_probe.py`, Namen `test_vertrag_*`); nicht belegt bleibt die echte Erstprobe (B5). Offen, nicht B4: B1/B2-Dateiname der Vorher-Messung (`vorher_messung.jsonl` gegen `B1_vorher_wartestunden_2026-12-19.jsonl`). F7/F15 gegenüber B2 sind mit dem JSON-Protokoll beantwortet; F14/F16 und Wrapper-Parameter gegenüber Bot-Testvariable: unverändert.
Alle oben einzeln genannten B5-Systembelege und Hans-Handgriffe bleiben offen.

## Risiko und Rückweg

Kein Zeitlimit (Hauptplan E2, Lebenszeichen vor Stoppuhr): ein hängendes
freigegebenes Skript blockiert die Warteschlange, bis Hans den Aufgabenlauf
beendet. Ausgabe wird vollständig im Speicher und Protokoll gehalten; keine
stille Mengen- oder Zeitkappe. Installierte ACL und geschützte Zielordner werden
erst in B5 belegt, vorher keine Nutzung als Sicherheitsdienst.

Rückweg dieses Baus: die neu angelegten Dateien nach Freigabe entfernen und
den Index-Abschnitt zurücknehmen genügt; nichts wurde eingerichtet. Spätere
Betriebsdaten nicht löschen, sondern sichern/verschieben. Kein Push oder
Ticket-Kommentar durch den Bauhelfer.
