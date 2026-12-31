# Lastwächter — `scripts/lastwaechter.py` (GL-17C, #3458)

Der Wächter macht schwere Rechenarbeit ohne passenden Platz in der Startreihe
sichtbar. Er meldet nur: kein Abbruch, keine Prioritätsänderung, kein Einlass.
Die Behebung bleibt bei den Startstellen (GL-17B). Zusätzlich warnt er den
Manager #867 vor knappem Platz auf D: und nennt danach die größten Messordner
(B10-E1, #5401). Er räumt nichts auf. `11r` ist bereits durch
`11r_mutations_start.md` belegt; deshalb steht diese Anleitung unter `11s`.

## Aufruf und Verbraucher

```text
python scripts/lastwaechter.py lauf
python scripts/lastwaechter.py status
python scripts/lastwaechter.py schleife
```

`lauf` misst einmal und gibt Gruppen als JSON aus; für CPU-Zuwächse braucht
derselbe Wächter mindestens eine Baseline und zwei weitere Messungen. Einzelne
CLI-Aufrufe teilen keine CPU-Baseline. `lauf` ist nur Diagnose: keine
Platzprüfung, keine Plattenwarnung, kein Zählfaden und keine Änderung der
Platten-Meldehistorie. So kann er neben dem Dauerwächter keine zusätzliche
Warnung auslösen oder dessen Nachtrag verbrauchen. `schleife` beobachtet ohne
Zeitbegrenzung und übernimmt allein die Plattenwarnungen.
`status` prüft das Lebenszeichen, nicht die Vollständigkeit aller Rechnerlast.
Exit 0 bedeutet frisch/messbar, 1 veraltet oder nicht messbar, 2 fehlt/unlesbar.
Ein unmessbarer `lauf` endet mit Exit 2. Fehlendes psutil beendet den Start laut.

Technisch: `scan()` liest mit psutil zuerst nur PID/Namen, dann Kandidaten unter
`oneshot()`. `art_nachgeschaerft()` ergänzt `lastsicht.art_aus_befehl()` um
`py.test`, den exakten execnet-Bootstrap und pytest-Vorfahren.
`startkoordination.vorfahr_halter_stellen(prozess)` nimmt fremde Prozesse an und
liefert alle Halterstellen, einschließlich des Prozesses selbst, nächster zuerst.
Eine taktlokale Prozesssicht reicht ihr dieselbe Elternkette und Startzeiten
weiter, cached nach PID/Startzeit; `parent()` statt wiederholtem `parents()`
vermeidet systemweite Windows-Prozesstabellen je Kandidat. Der psutil-Iterator-
Cache wird zwischen Takten geleert, damit wiedervergebene PIDs frisch gelesen
werden (psutil 7.2.2 prüft das beim Iterieren nicht mehr selbst).
pytest ist nur unter `ci`, `graph_pytest` oder `landen` geregelt; andere Arten
unter jedem Halter. Die Quelldateien bleiben unverändert.

Der Chef liest die Übergabe-Kommentare an `ZIELE` über `chef_lage.py` und bildet bei wiederholtem Fund einen Kandidaten (#4085). GL-43: Schlüssel in `chef_lage` unverändert (Rechner, Programm, Art, Skript); das Suffix hinter Herkunft wird beim Lesen ignoriert.

## Werte, Grenzen und Dateien

- **60 s Takt — ⚠ BAUCH**, Plan GL-17C: gemessene Kandidatenscans 0,5–8 s.
  Folge: verzögerte Sichtbarkeit, weniger Eigenlast als der 2-s-Kurzlastbeobachter.
  Kein paralleler Scan: dauert ein Takt länger, beginnt der nächste erst danach.
- **1,0 Kern zweimal hintereinander — ⚠ BAUCH**, an den dauerhaften
  Einlass-Vorgriffen orientiert. CPU-Zuwachs/monotone Messzeit, pro Prozess mit
  PID plus Startzeit; Summe je unreguliertem Kandidatenbaum. Niedrigere und kurze
  Last bleibt unsichtbar. Kinder von `claude` können Gruppen bilden, `claude`
  selbst bleibt immer Container. Eigener Prozess und Vorfahren sind ausgenommen.
- **7200 s je Zielticket — ⚠ BAUCH**, wegen der Weckwirkung des Herzschlags:
  höchstens zwölf Sammelkommentare täglich an das Sammel-Ticket #4101
  (`ZIELE`; Herkunft: #4102, Übergabe vom Chef #867; früher #1321/#867). Neue Fälle warten im
  Speicher bis zur nächsten Sammelmeldung. Ein Fall wird je PID/Startzeit und
  Ticket einmal gemeldet; erfolgreiche Zustellungen werden beim Neustart aus
  dem Protokoll nachgeladen. Nach Versandfehler frühestens im übernächsten Takt.
- **300 s Lebenszeichen-Alter**, Plan-Restlücke: `status` meldet danach veraltet.
  Keine Stoppuhr beendet einen lebendigen Scan. Uhrabweichungen sind nicht grün.
- Namen aus `lastsicht._MODELL_CLIS`, zusätzlich `python*`, `pytest`, `py.test`,
  `llama-server`, `ffmpeg`. `git` fällt weg; unbekannte Namen bleiben unsichtbar.
- **Engine-Prozesse und Speicher (GL-45, #4951):** zusätzliche Kandidaten (exakte Namen,
  `ENGINE_NAMEN`): `unity`, `unrealeditor`, `unrealeditor-cmd`, `shadercompileworker`,
  `unrealpak`, `cl`, `link`, `lib`, `rc`, `mt`, `ispc` (aus RTS-BR `w0.py`, nicht live
  gemessen). Offen: UBT-Prozess, `UnrealTraceServer`, Unity-Hilfsprozesse; eine Gruppe aus
  lauter unbekannten Namen bleibt unsichtbar, bis der Name nachgetragen ist.
  `Messung` trägt `rss` (Arbeitssatz) und `vms` (privater Commit) in Bytes
  (`psutil.memory_info()`, nur für Engine-Namen), `engine` und `interaktiv`; Gruppen
  tragen `rss_summe`/`vms_summe` (Momentwert je Takt), `geregelt` und `interaktiv`
  (Wert der Gruppenwurzel) im Protokoll `gruppe`. Der Fund-Kommentar nennt bei
  Engine-Gruppen „Speicher privat X,X GiB, Arbeitssatz Y,Y GiB“; Melde-Kriterium bleibt
  CPU (kein Speicher-Tor, keine Speicher-Grenze; geparkt P1/P2).
- **Batch-Marke:** `interaktiv` = Programm `unity`/`unrealeditor` ohne `-batchmode`/
  `-unattended`: nur Protokoll, nie Kommentar (Hans' Editor). Alle anderen Engine-Gruppen
  (auch `cl`/`link` ohne Marke) werden gemeldet; ein von Hand gestarteter IDE-/UBT-Bau
  kann dadurch gemeldet werden, der Kommentar bremst nie.
- **Geregelte Engine-Gruppen** (Halter `engine`) werden gemessen und protokolliert, kommen
  aber nie in `offen` und nie in den Kommentar. Vorgemerkte Funde prüft `fund_gueltig()` in
  jedem Takt vor dem Senden gegen die aktuellen Prozesse (Mitglieder-Identitäten
  `(pid, create_time)`; `interaktiv` nur an der Wurzel, `geregelt` an jeder Identität;
  nur Funde mit Engine-Mitglied). **Reißleine (Plan, NICHT gebaut):** liest der Wächter `cmdline` weiterhin
  für jeden Kandidaten. Der Plan sieht als Reaktion vor: übersteigt `scan_dauer` (aus
  `lastwaechter_lauf.json`) beim ersten echten Engine-Lauf 30 s, wird `cmdline` danach nur noch
  für `unity`/`unrealeditor*` gelesen, nicht für `cl`/`link` — dann nachbauen. Ungemessen mit
  echtem Engine-Lauf.
- Ordner: `startkoordination.ordner()`, normalerweise
  `%ProgramData%\ks_startkoordination`. `KS_START_DIR` ausschließlich für Proben
  im Wegwerf-Ordner, nie als zweite produktive Reihe.
- **Vorfahren-Tiefe 6 — ⚠ BAUCH**, GL-43: in einer Stichprobe mit 45 Prozessen
  hatten 43 höchstens sechs Vorfahren. Folge: höchstens sechs normalisierte
  Programmnamen, nächster zuerst; tiefere Ketten werden abgeschnitten. Nur noch
  lebende Eltern sind sichtbar: eine leere Liste belegt keinen fehlenden Starter.
- `lastwaechter.jsonl`: Gruppen (einschließlich `skript`: geprüfter Skript-Basisname
  oder `-m`-Modulname der Gruppenwurzel, sonst leer), unlesbare Prozesse (zählbare Einzelzeilen),
  Fehler und Zustellbelege. Nur Fund-Zeilen (`schwer: true`) tragen `vorfahren`,
  `gesamtlast` und bei Zuordnung `testdateien`. `vorfahren` ist die Namensliste
  der Gruppenwurzel; `gesamtlast` ist die Gesamt-CPU des Rechners in Prozent,
  auf eine Nachkommastelle gerundet (`host_cpu_prozent`, Prometheus-1m-Rate über
  `lastsicht.ressourcen_lesen()`, vorhandene Abfragegrenze 2,0 s). Nur Takte mit
  mindestens einer schweren Gruppe fragen einmal nach dem Scan ab. Quellfehler:
  `gesamtlast: null` plus eine Fehlerzeile `quelle: gesamtlast`, nie ein erfundener
  Nullwert. Standard `Waechter(last=None)` fragt nicht ins Netz und setzt kein
  Feld; `schleife()` und `main()` übergeben ausdrücklich `gesamtlast_lesen`.
  `testdateien` zählt verschiedene Testdateien nach der Riegel-Regel; ohne
  zugeordnete Laufzeile fehlt das Feld (kein `null`, keine erfundene `0`). Bei
  mehreren zugeordneten Gruppenmitgliedern gilt das Maximum, nicht die Summe.
  Die Rückgabe von `schritt()` enthält Vorfahren bei jeder Gruppe, Testdateien
  nur bei Zuordnung, Gesamtlast nur im Takt einer Lastabfrage (dann auch in
  nicht schweren Gruppen). `lauf` ist ein einzelner, nie schwerer Takt und
  enthält daher kein `gesamtlast`. `lastwaechter_lauf.json`: Zeitpunkt, reine Scan-Dauer,
  Scan-Eigen-CPU in Sekunden, Gruppen-/Fehlerzahl und Messbarkeit.
- Keine Befehle, Umgebungen oder Zugangsdaten in diesen Dateien oder Meldungen.
  Die Kopfzeile nennt den Rechner (`rechner()`, Hostname; bei leerem Ergebnis oder
  Fehler `unbekannt`); der Hostname ist kein Befehl, keine Umgebung, kein Zugangsdatum.
  Alt-Einträge des Protokolls an andere Tickets (#1321/#867) überspringt der Neustart.
  `skript` folgt nur der `ks_skript`-Regel der Prometheus-Vorlage: nach Python
  erlaubte Interpreter-Optionen, dann `[A-Za-z0-9_.-]+\.py` als Basisname oder
  nach `-m` ein Modulname `[A-Za-z0-9_.]+`; `-c` und andere Formen bleiben leer.
  Nie Code-Text, Pfade oder weitere Argumente. Der Kommentar nennt das Etikett
  hinter der Art; Herkunft `unbekannt` bleibt unverändert (GL-17B B9).
  Vorfahren sind ausschließlich geprüfte Programmnamen: `name_normal()` nimmt
  den Basisnamen, schreibt klein und entfernt `.exe`; danach gilt fest
  `[a-z0-9_.-]{1,24}`, sonst `?` (24 als Puffer über dem gemessenen längsten
  Namen 18: ⚠ BAUCH). Höchstens sechs, nächster zuerst, nie Pfade, Befehlstext
  oder Argumente. Der Kommentar hängt in derselben Zeile hinter Herkunft
  `, Vorfahren bash>claude>orca` an (leere Liste: `Vorfahren -`), danach
  `, Gesamtlast 91.2 %` und nur bei pytest `, Testdateien 4`; unbekannte Werte
  erscheinen als `Gesamtlast ?` bzw. `Testdateien ?`.
  `_kommentar_senden()` nutzt nur Vormerkung und `ticket_sitzung._gh`; dessen
  vorhandene Netzgrenze `GH_ZEITLIMIT = 60 s` bleibt unverändert. Fremdes stderr
  in einer Ausnahme wird nicht übernommen (es könnte Geheimnisse enthalten),
  stattdessen Fehlerkopf oder ausdrücklich unterdrückter Text plus Ausnahmetyp.
  Der maximal 200 Zeichen lange sichere Fehlerkopf ersetzt daher bewusst den
  ungefilterten Ausnahme-Auszug des Plans.

### Anhänge-Datei der kleinen pytest-Läufe (GL-43 E4)

`scripts/pytest_lastriegel.py` hängt im selben Ordner an `pytest_laeufe.jsonl`
je regulärem lokalem seriellem Kleinlauf (höchstens 20 verschiedene Testdateien)
eine Zeile an, höchstens einmal am Riegel des Prozesses. **Nur Zahlen**:
`pid`, Prozess-Startzeit `start`, `dateien`, `crc`. Sammlung und Entscheidung
verwenden dieselbe einmal materialisierte Dateimenge, auch beim Generator aus
`conftest.py`. Keine Zeile bei Komplettlauf (Halter `ci`), CI/Worker,
Informationsaufruf, leerer Sammlung, `KS_START_KOORDINATION=aus`, nicht ladbarem
Tor oder bestehendem Ticket. Schreibfehler bleiben laut (`[lastriegel]`), ohne
den Lauf abzubrechen. **Nie gelöscht oder überschrieben**, auch nicht beim
Freigeben; keine Rotation. Vergleichsmessung im GL-43-Plan: rund 77 Bytes und
0,140 ms mittleres Anhängen je Zeile (Wegwerf-Ordner, keine Garantie), rund
27 KB/Tag bei der abgeleiteten Untergrenze von 350 Läufen/Tag.

Die Prüfsumme ist `zlib.crc32(f"{pid}:{start!r}:{dateien}".encode("ascii"))`.
Der Wächter nimmt nur genau diese vier Schlüssel und Zahlen an (`bool` ist
keine Zahl), mit nicht negativer ganzzahliger Dateizahl und stimmender CRC.
Gleichzeitiges Anhängen ist unter Windows nicht verlustfrei: zerstörte oder
fehlende Zeilen führen zu `Testdateien ?`. Eine Mischzeile mit falscher oder
fehlender Prüfsumme wird verworfen; Restfall ist eine zufällige 32-Bit-Kollision
(rund 2⁻³² je Mischzeile, Annahme gleichverteilter Prüfsummen, kein Schutz gegen
absichtliche Fälschung).

Nur bei pytest liest `laeufe_lesen()` die letzten **65536 Bytes** (⚠ BAUCH:
rund 851 Zeilen, bei 350 Läufen/Tag rund 2,4 Tage); eine angeschnittene erste
Zeile wird ohne Zählung verworfen. Ältere Zeilen sind nicht zuordenbar.
Gleiche Identität mehrfach: letzte gültige Zeile gilt. Zuordnung nur bei gleicher
PID und Startzeit-Differenz unter `START_TOLERANZ = 0,01 s` (vorhandene Regel
in `startkoordination`), über jedes Gruppenmitglied. Unlesbare Zeilen werden
nur gezählt: höchstens eine Zeile `ereignis: unlesbar`, `quelle: pytest_laeufe`,
`anzahl` je Takt. Fehlende Datei ist normal; andere Lesefehler ergeben leeres
Ergebnis und eine Fehlerzeile mit Ausnahmetyp, niemals fremden Text.

B8-Lesehilfe: Ein Fund mit höchstens 20 Testdateien, mindestens 1 Kern und
Gesamtlast ab 80 % belegt den Auslöser gemessen statt abgeleitet. `Testdateien ?`
ist nicht „klein“: Sammlung noch offen, Ausschalter, fehlendes Tor, anderer
Aufrufweg, verlorene/ungültige Zeile oder außerhalb des Fensters. Review
2026-12-30 liest die `unlesbar`-Zähler mit. Die Ausnahme kleiner Läufe bleibt;
GL-43 misst nur und ändert weder Einlass noch Schwellen.

Unlesbare Ketten erzeugen `unlesbar`, nie einen Verdacht oder eine Freigabe.
Eine unlesbare Halterquelle verwirft den ganzen Takt einschließlich ausstehender
Meldungen; auch der Status nennt dann „NICHT messbar“. Fehler beim Protokoll oder
Lebenszeichen stehen auf stderr. Eine beschädigte Meldehistorie verhindert den
Neustart laut, statt die Entprellung still zurückzusetzen. Ausnahme sind Nullzeichen
nach einem Rechner-Absturz: Sie und der davor abgerissene Teil werden mit Meldung auf
stderr übergangen, höchstens die letzten Einträge fehlen und eine Meldung kann doppelt
kommen.

Review nach zwei Wochen anhand von Scan-Dauern, Eigen-CPU und Fehlalarmen.
Nicht enthalten: GPU, zusätzliche Programmnamen, Prometheus-Metrik, Eingreifen,
windows_exporter-Umstieg oder neue Prüfung der bewusst offenen Restlücken.

## Platz auf D: (B10-E1, #5401)

`Waechter.schritt()` prüft im Dauerlauf unabhängig von der CPU-Messbarkeit
einmal je Takt `shutil.disk_usage("D:/")`, noch vor dem CPU-Scan. Der
CLI-Einzelaufruf `lauf` setzt `platte_pruefung=False` und lässt die gesamte
Plattenprüfung samt Nachträgen aus. Werte und Folgen aus
`BAUPLAN_SYS-ENTRUEMPELN-01_B10_messdaten-d.md`, „Gewählte Werte“:

- **Unter 300 GB**: Warnung, abgeleitet aus 268 GB Schwund in 24 h.
- **Unter 150 GB**: „dringend“, abgeleitet aus 156 GB Schwund in 6 h.
- **Erholung +100 GB**: erst ab 400 bzw. 250 GB kann dieselbe Stufe erneut
  melden (Rückrechnung der 150er-Stufe: drei statt vier Meldungen bei +50 GB).
- **GB = 1e9 Byte**, nicht GiB; vorhandener **60-s-Takt**, keine zweite Uhr.
- **Größte drei** Messordner: kurzer Nachtrag gemäß Beispiel 1 im Plan,
  nur `Bau_System.fremd/*/*/messprotokoll`, Ort einschließlich Ticket und GB.

Empfänger ausschließlich `PLATTE_ZIEL = 867`; CPU-`ZIELE = (4101,)` bleiben
unverändert. Sofortige Warnung mit freiem und gesamtem Platz, Stufe und
„vor dem nächsten großen Messlauf räumen“. Sind beide Stufen neu, geht nur
„dringend“ raus und beide werden als gemeldet gespeichert. Eigener Kopf
`Übergabe von lastwaechter (#3458) an ticket-867 (Rechner …): Platte D: …`,
kein CPU-Fundmuster und keine Sitzungsmarke: Der Herzschlag weckt die
Manager-Sitzung. Bei Versandfehler wird frühestens im übernächsten Takt erneut
versucht; erst erfolgreicher Versand zählt als gemeldet.

Zustand nur im vorhandenen `lastwaechter.jsonl`: `platte_gemeldet` mit
`warnung` (laufende Nummer), `stufen`, `frei`, `gesamt`; `platte_erholt` mit
`stufe`; `platte_nachtrag` mit `warnung`. `_nachladen()` spielt diese Ereignisse
wieder ein, damit Schwankungen und Neustarts keine Doppelwarnung auslösen.
Nach Neustart ohne Nachtragsbeleg wird die ausstehende Zählung neu begonnen.

Nach erfolgreicher Warnung zählt ein Hintergrund-Faden mit `os.scandir`;
Wurzel aus `wurzeln.systemorte().fremd_ordner`. Keine Symlinks/Junctions
(`is_junction()`, Python 3.12), auch nicht auf Projekt-, Ticket-, Messordner-
oder Wurzelebene. Er sendet niemals selbst: Über eine Queue holt ein späterer
Takt das Ergebnis und sendet genau einen Nachtrag. Nur eine Zählung gleichzeitig,
kein Timeout im Produkt und kein Warten der Schleife auf den Faden. Nachtrags-
Sendefehler behalten das Ergebnis für den erneuten Versuch.

**Belegter Platz (B10-E2/E3, #5401):** `_ordner_bytes()` zählt den Platz auf
der Platte statt `st_size`, über die gemeinsame Funktion `belegter_platz()`
hier im Modul (auch von `ticket_sitzung.py` genutzt): unter Windows
`GetCompressedFileSizeW` mit Fehlerkennung über `GetLastError`, sonst
`st_blocks * 512`. Mehrfach verknüpfte Dateien (gleiche Kennung
`(st_dev, st_ino)`) zählen je Messordner einmal; die Kennung wird nur bei
`st_nlink > 1` gemerkt. Für `st_nlink`/`st_ino` gilt `os.stat`, weil
`DirEntry.stat()` unter Windows beide als 0 liefert. Der Nachtrag schreibt
„GB belegt". Lässt sich der belegte Platz nicht lesen, gilt die Regel für
unlesbare Stellen (`FileNotFoundError` zählt nicht, andere `OSError` schon).

Rechnerlast/Zeit: Platzabruf **0,026 ms laut E1-Auftrag** (Plan-Messung
0,016 ms); Zählung nur beim Auslösen, warm unter 1 s, kalt für vier parallele
Ordner bis rund 50 s laut Plan. Der gebaute einzelne Hintergrund-Faden zählt
nacheinander; dessen kalte Gesamtdauer ist ungemessen. Folge: nur der Nachtrag
kann später kommen, nie wartet die Warnung auf die Zählung.

Jeder `OSError` beim Öffnen, Iterieren oder Metadaten-Lesen überspringt nur
die betroffene Stelle; bereits gezählte Bytes und andere Ordner bleiben erhalten.
Das gilt auch auf Wurzel-, Projekt- und Ticket-Ebene. Ein defekter Verzeichnisstrom
beendet nur dessen Auflistung, nicht die benachbarten Ordner. Verschwundene Stellen
(`FileNotFoundError`) zählen nicht als unlesbar; alle anderen Lesefehler, auch
`PermissionError` bei gerade entfernten Ordnern, werden gezählt. Der Nachtrag
kommt auch bei leerem Teilergebnis und nennt dann ausdrücklich
„unvollständig, <n> Stellen nicht lesbar“. Zusätzlich steht die Anzahl als
`unlesbar`, `quelle: messordner`, `warnung`, `anzahl` im Protokoll.
Die Zählung ist keine atomare Momentaufnahme eines laufenden Messlaufs.

Platten-Lesefehler: `fehler`, `quelle: platte`, nur Ausnahmetyp, CPU läuft
weiter. Unerwarteter Ausfall des gesamten Zählers (nicht die oben behandelten
Dateisystem-Lesefehler): `platte_zaehlfehler` mit Warnungsnummer und Typ, kein
Nachtrag und keine erneute Zählung derselben Warnung (auch nach Neustart).
Versandfehler zusätzlich `quelle: platte_versand` bzw.
`platte_nachtrag_versand`; die vorhandene sichere Versandgrenze bleibt bestehen.
Für Tests hineinreichbar: `Waechter(platz=…, zaehler=…, messwurzel=…,
sender=…, platte_pruefung=True)`; `platz()` liefert `free`/`total` in Bytes, `zaehler(wurzel)` die
Top-3 als Liste von `(relativer_Ort, Bytes)`. Der echte Zähler liefert
`MessordnerGroessen` (Listentyp) mit zusätzlichem Zähler `unlesbar`; einfache
hineingereichte Listen bedeuten eine vollständige Zählung.

Grenzen: keine anderen Verbraucher auf D:, keine Löschung, kein neuer Dienst
oder Zustandsspeicher. Ohne Manager-Sitzung steht die Meldung nur am Ticket;
hängt der Wächter selbst, schweigt auch diese Warnung. Tests prüfen Stufen,
Erholung/Neustart, Sendefehler, unlesbare Platte, asynchronen Nachtrag und
Verknüpfungen, nicht die echte GitHub-Zustellung.

Nach dem Landen ist ein Neustart der Windows-Aufgabe nötig, weil sie das
Skript aus dem Hauptordner lädt: `schtasks /end /tn KS_lastwaechter`, danach
`schtasks /run /tn KS_lastwaechter`. Im Bau wird der laufende Wächter nicht
angefasst. Bei verweigertem Neustart ist dies ein Handgriff für Hans. Unter
150 GB folgt nach dem Neustart erwartungsgemäß sofort eine dringende Meldung,
sofern diese Stufe noch nicht im Protokoll gemeldet ist.

Nach der Umstellung mit [`aufgaben_umstellen.py`](16_2_aufgaben_umstellen.md) (#5849) lädt die Aufgabe das
Skript aus dem `ks-bau`-Klon; der Arbeitsordner bleibt. Neuer Code wirkt auch dort erst nach einem Neustart.
Die Anleitung unten ist die Ersteinrichtung vor der Umstellung.

## Handgriff für Hans: Aufgabe `\KS_lastwaechter`

**Eingerichtet 2026-12-09 durch Hans**, Kontrolle über `python scripts/lastwaechter.py status`.
Kein Bauhelfer legt diese Aufgabe an. Muster: `tools/monitoring/README.md`,
Kurzlebig-Beobachter, S4U/BootTrigger im Benutzerkonto. Der Block verwendet den
Hauptordner als Arbeits- und Skriptordner und einen festen Python-Pfad. Grund:
Der Ticket-Ordner verschwindet beim Schließen des Tickets, der Hauptordner trägt
den gelandeten Stand und wird nur gelesen und ausgeführt, nie von Hand editiert.
Das Anlegen braucht eine Administrator-PowerShell (Aufgabe mit Start-Auslöser
beim Hochfahren). Stand 2026-12-09: Aufgabe läuft, `status` meldet „frisch“.

In der Administrator-PowerShell zuerst in den Hauptordner dieses Rechners wechseln (`Set-Location <Hauptordner>`).

```powershell
$ErrorActionPreference = 'Stop'
$git = git rev-parse --path-format=absolute --git-common-dir
if ($LASTEXITCODE -ne 0 -or -not $git) { throw 'Nicht im Repo-Ordner: zuerst Set-Location <Hauptordner>' }
$wurzel = Split-Path -Parent $git
$py = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
$skript = Join-Path $wurzel 'scripts\lastwaechter.py'
if (-not (Test-Path -LiteralPath $skript)) { throw 'Lastwaechter fehlt: Abbruch' }
$action = New-ScheduledTaskAction -Execute $py -Argument "`"$skript`" schleife" -WorkingDirectory $wurzel
$trigger = New-ScheduledTaskTrigger -AtStartup
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType S4U
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'KS_lastwaechter' -TaskPath '\' -Action $action -Trigger $trigger -Principal $principal -Settings $settings
Start-ScheduledTask -TaskName 'KS_lastwaechter' -TaskPath '\'
```

Kein `-Force`, kein Kennwort im Block, keine Administrator-Eskalation im Bau.
S4U kann den Netz-/Anmeldungsweg einschränken; dann steht der Versandfehler laut
im Protokoll. Die Aufgabe greift auf dieselbe vorhandene Halterreihe zu, sie
registriert keine eigene Last. Hans prüft anschließend unter seinem echten
Aufgabenkonto `status` und die Fehlerzeilen. Der Router legt die Handgriff-Zeile
ab. Der erste echte Abend bleibt als Betriebsabnahme offen: Lebenszeichen und
Meldungen nachlesen. Ein Nachweis vollständiger CPU-Deckung ist GL18-E5, nicht
dieser Wächter.

## Probe und Rückweg

Gezielt `python -m pytest tests/test_lastwaechter.py -q -s` ausführen. Die Datei
trägt `schwer`: sie startet einen eigenen Rechenprozess und lokale gh-Attrappen.
`KS_GH_BIN` zeigt ausschließlich auf diese Attrappen; echte Kommentare und
Netzaufrufe gibt es nicht. Probe: Schwelle 0,2 Kern, Polltakt 2 s, zunächst ohne
Halter (zwei Kommentare an Attrappen), anschließend unter `einlass("ci", ...)`
(keine weiteren Kommentare). Die Probe startet den echten Interpreter
(`sys._base_executable`), weil ein venv-Launcher unter Windows keine CPU zählt.
Die Schwelle bleibt 0,2 Kern: Abstand zur Leerlauf-Messung 0,0 genügt für die
Absicht „echter Prozess wird in zwei Takten erkannt“. Der ungestörte Spinner
wurde mit rund 0,63 Kern gemessen (GL-17C, Z. 89); 0,5 ließe auf dem
2-Kern-Runner unter `-n 2` wenig Abstand (ungemessen, daher Vorsicht).
Die frühere Begründung „0,5 auf CI nicht gesichert“ war eine Hypothese;
Ursache der 0,0-Messung im CI-Lauf 47705106799 war der venv-Launcher.
Produktions-Schwelle 1,0 unverändert. Nur der gehaltene eigene Prozess wird beendet.

Rückweg durch Hans: Aufgabe stoppen und deaktivieren; Protokoll bei Bedarf
verschieben statt löschen. Kein Eingriff in fremde Prozesse. Im Bau wurden
weder Aufgabe noch Dauerlauf installiert, noch echte Kommentare gesendet.
