# Bau-Platz-Sperre — `scripts/bauplatz.py`, `scripts/bauplatz_lauf.py`

Herkunft: SYS-BAUPLATZ-01, #4833, E1/E1b/E1c/E2/E8/E9. Bauplan:
[`BAUPLAN_SYS-BAUPLATZ-01.md`](../../vorhaben/bau-system/4833-sys-bauplatz-01/BAUPLAN_SYS-BAUPLATZ-01.md).

## Zweck

Vergibt auf diesem Rechner `bau`, `gui` und `mess` an jeweils eine Sitzung.
Eine zweite Sitzung wartet in ihrer Reihe; endet die Halter-Sitzung, bereinigt
spätestens der nächste Aufruf deren Platz. Keine Ablauf-Frist und kein Dienst.
Ein Warteplatz gehört der Sitzung, nicht dem einzelnen Aufruf (E1b): auch ein
beendeter Warte-Aufruf zählt weiter, solange die Sitzung lebt.
`mess` schließt `bau` und `gui` beidseitig aus; eine aktiv wartende Mess-Spitze
sperrt neue Bau-/GUI-Belegungen. Bau und GUI dürfen sonst gleichzeitig laufen.
Seit E8 (#4833) schreibt das Programm **nur noch beim erzwungenen Lösen** einen
Kommentar an #1358; den Stand fragt man mit `zeigen` ab.

Halter ist der **oberste** Elternprozess mit Bildname `claude`, `codex` oder
`opencode` (auch `.exe`), identifiziert durch PID **und** Startzeit. Der aufrufende
Befehl darf enden, ohne die Belegung zu verlieren. Ein zweiter Helfer derselben
Sitzung erhält Exit 4, nicht noch einmal Erfolg. Unlesbare Prozess-Identitäten
werden nicht als tot behandelt. Das Programm startet und beendet keine Engines.

## Befehle

```text
python scripts/bauplatz.py belegen bau [--nicht-warten] [--paket ID] [--ticket NR]
python scripts/bauplatz.py belegen gui
python scripts/bauplatz.py belegen mess
python scripts/bauplatz.py freigeben bau [--ticket NR]
python scripts/bauplatz.py freigeben bau --fuer NR [--ticket PLANER_NR]
python scripts/bauplatz.py freigeben bau --fuer NR --erzwingen --grund "Text" [--ticket PLANER_NR]
python scripts/bauplatz.py freigeben bau --fuer NR --erzwingen --grund "Text" --warteplatz [--ticket PLANER_NR]
python scripts/bauplatz.py zeigen [--json]
python scripts/bauplatz.py auswerten --seit JJJJ-MM-TT [--json]
python scripts/bauplatz.py laufen bau|gui|mess --ticket NR [--paket ID] [--env NAME]... -- <befehl ...>
python scripts/bauplatz.py nachsehen <lauf-nr>
python scripts/bauplatz.py abbrechen <lauf-nr> [--ticket NR]
```

Ticket aus `ticket_kennung_aus_cwd()`; außerhalb eines Ticket-Ordners explizit
`--ticket NR`. Optionen stehen hinter dem Unterbefehl. `--help` erläutert die
Befehle, `<befehl> --help` die Optionen. `zeigen`/`auswerten` brauchen keine
Agent-Kette. `--erzwingen` braucht `--fuer` und einen nicht leeren `--grund`.
Eine eigene Bau-/GUI-Belegung vor `belegen mess` (oder eine eigene
Mess-Belegung vor `belegen bau/gui`) ist ein Eingabefehler, Exit 2 mit
„eigene Belegung zuerst freigeben“. Es entsteht kein auf sich selbst wartender
Eintrag; Bau und GUI derselben Sitzung bleiben miteinander vereinbar. Ebenso
Exit 2, wenn eine eigene Belegung eine aktiv wartende Mess-Spitze blockiert und
dieselbe Sitzung ein weiteres `belegen bau/gui` ruft (sonst wartete sie endlos
auf sich selbst).

`--nicht-warten` lässt bei Besetzung die eigene Nummer zurück. Die Exit-3-Meldung
sagt ausdrücklich, dass der Warteplatz bleibt und der Platz dieser Sitzung
automatisch zugeteilt werden kann; nachsehen mit `zeigen` oder erneutem
`belegen`, nicht mehr gebraucht: `freigeben <stelle>`. Dieselbe Auskunft gibt die
Meldung beim Abbruch eines `belegen`-Aufrufs (Exit 2, `KeyboardInterrupt`): der
Warteplatz bleibt, statt still einem beendeten Aufruf zugeteilt zu werden. Ein
abgebrochener anderer Befehl (`freigeben`, `zeigen`, `auswerten`) meldet dagegen
neutral „Aufruf beendet; Stand mit zeigen pruefen“ und empfiehlt kein
`freigeben`. Ein Warteplatz
gehört der Sitzung: aktiv ist er, solange die Halter- bzw. Sitzungs-Kennung
lebt, auch wenn der Warte-Aufruf (z. B. am Werkzeug-Zeitlimit) beendet ist.
Wird eine Stelle frei (Freigabe, Planer-Freigabe, Tot-Bereinigung), erhält der
älteste Wartende **mit lebender Sitzung** den Platz, auch ohne laufenden
Aufruf. Der vergebende Aufruf setzt den Eintrag auf `belegt` und schreibt das
Ereignis `belegt` mit Vermerk `uebergeben: true`; eine Zeile an #1358 entsteht
dabei seit E8 nicht mehr, die Sitzung erfährt die Übergabe über `zeigen` oder
ihr nächstes `belegen` (Exit 4). Ein neuer Aufruf reiht sich immer hinter alle Wartenden mit lebender
Sitzung; ein Wartender mit toter Sitzung fällt wie bisher weg (Ereignis
`warte-ende`). Lief der Warte-Aufruf noch, endet er nach der Übergabe mit
Exit 0 (belegt); Exit 4 gilt für einen späteren, neuen `belegen`-Aufruf
derselben Sitzung. `freigeben` entfernt auch einen eigenen Warteplatz
(Ereignis `warte-ende`; seit E8 schreibt kein Routine-Ereignis mehr eine Zeile
an #1358).
Ein fremder lebender Eintrag bleibt ohne erzwungene Freigabe geschützt.
Bei mehreren Sitzungen desselben Tickets wählt `--fuer` zuerst den belegten
Platz; erst ohne Halter wird der älteste Warteplatz gewählt.

`--fuer` löst den Eintrag **DIESES** Tickets (Ticket-Nummer des Eintrags), nicht
„zugunsten von“ — der Hilfetext sagt es ausdrücklich. Trifft `--erzwingen`
einen `wartet`-Eintrag einer **fremden lebenden** Sitzung, wird der Aufruf ohne
`--warteplatz` mit Exit 2 abgewiesen; der Fehlertext nennt den getroffenen
Eintrag („Warteplatz nr X von #Y — gemeint ist vermutlich die Belegung von
#Z?“), der Warteplatz bleibt und es entsteht kein Ereignis `erzwungen`. Der
Schalter `--warteplatz` (braucht `--fuer`, sonst Exit 2) ist der ausdrückliche
Planer-Weg und löst **nur einen Eintrag im Zustand `wartet`**: er beschränkt
die Kandidaten auf `wartet`-Einträge (Ziel = kleinste Nummer) und wählt nicht
den `belegt`-Eintrag desselben Tickets an derselben Stelle. Er schreibt das
Ereignis `erzwungen` mit Grund und Vermerk `von_warteplatz: true` und die Zeile
`Rechner <r> Stelle <s> Warteplatz geloest (#<Ticket>, erzwungen: <Grund>) —
bauplatz` an #1358 (keine „frei“-Zeile); die Stelle bleibt beim Halter. Bleibt
kein `wartet`-Kandidat, existiert aber ein `belegt`-Eintrag desselben
Tickets/Stelle (Übergabe im Sekundenfenster), endet der Aufruf mit Exit 2 und
dem Hinweis „Eintrag ist inzwischen belegt — ohne --warteplatz erneut aufrufen,
wenn die Belegung geloest werden soll“ statt einer stillen Zwangs-Freigabe der
Belegung; ohne jeden Kandidaten bleibt es bei Exit 2 „kein eigener/fremder
Eintrag gefunden“. Ein laufender `belegen`-Aufruf, dessen Warteplatz
so gelöst wurde, reiht sich nicht neu ein: er erkennt das Ereignis (Eintrag
fehlt, `erzwungen` mit `von_warteplatz` für seine Nummer) und endet mit Exit 6
„Warteplatz wurde von #<Aufrufer> geloest: <Grund>“. Ein fremder Warteplatz
mit **toter** Sitzung bleibt unverändert ohne Schalter lösbar (`warte-ende`,
grund `Halter tot`).

## Exit-Codes

- **0:** belegt/freigegeben/angezeigt/ausgewertet.
- **1:** Ablage oder Ereignis-Protokoll gestört; niemals als „frei“ behandeln.
- **2:** Eingabe-, Ticket- oder Halter-Fehler, kein eigener Eintrag bei Freigabe,
  ungültiges Datum, erzwungene Freigabe ohne Pflicht-Grund, `--warteplatz` ohne
  `--fuer`, `--warteplatz` auf einen inzwischen `belegt`-Eintrag bzw.
  `--erzwingen` gegen den Warteplatz einer lebenden fremden Sitzung ohne
  `--warteplatz`; unterbrochener `belegen`-Aufruf (`Warteplatz bleibt`, der Platz
  kann der Sitzung automatisch zugeteilt werden) bzw. unterbrochener anderer
  Befehl („Aufruf beendet; Stand mit zeigen pruefen“, kein `freigeben`).
- **3:** wartet (`--nicht-warten`); Nummer bleibt erhalten. Die Meldung nennt
  Halter und eigenen Platz und sagt, dass der Warteplatz bleibt und der Platz
  dieser Sitzung automatisch zugeteilt werden kann; nachsehen mit `zeigen` oder
  erneutem `belegen`, nicht mehr gebraucht: `freigeben <stelle>`.
- **4:** schon von dieser Sitzung belegt; seit/Paket werden ausgegeben, Fall gezählt.
- **5:** fremder Halter lebt; ohne `--erzwingen` keine Freigabe (Meldung nennt
  den Zwangs-Weg `--erzwingen --grund "<Text>"`).
- **6:** eigener Warteplatz eines laufenden `belegen`-Aufrufs (auch einer
  wartenden Lauf-Hülle) ist weg: per `--warteplatz` gelöst („Warteplatz wurde von
  #<Aufrufer> geloest: <Grund>“) oder vom anderen Helfer derselben Sitzung
  freigegeben („Warteplatz nr X ist nicht mehr da (<Grund>)“, E9 Punkt 14); der
  Aufruf reiht sich nie neu ein.
- **`laufen`/`nachsehen`:** Exit-Code des Befehls (auch `0xC0000005`, über
  `ExitProcess`); 125 eigener Fehler vor/beim Start (kaputte Ablage, Job-Aufbau,
  Selbst-Verklemmung „erst freigeben“, Hülle tot ohne `ende.json`, Abbruch, eigene
  Ablage-Fehler von `laufen` und `nachsehen`), 127 Befehl nicht gefunden. Liefert der Befehl selbst 125/127, entscheidet die
  Ausgabezeile `bauplatz: lauf-ende exit=<n>`.
- **`abbrechen`:** 0 beendet (auch: war schon beendet) · 2 Lauf unbekannt · 5
  „Lauf <id> gehoert #<nr>; abbrechen nur aus dessen Sitzung oder Ticket“ · 1 Hülle
  nicht beendbar · 2 auch: `--ticket` widerspricht dem Ticket-Ordner (bei `laufen`).
  War der Befehl schon zu Ende und wurden nur noch Überlebende abgebrochen, kommt sein
  Exit-Code an (Rufer, `ende.json`, `nachsehen`) mit dem Vermerk „Ueberlebende abgebrochen“
  (E9 Runde 6); läuft der Befehl noch, bleibt es 125.

## Ablage, Werte und Ereignisse

`%ProgramData%\ks_bauplatz` ist die gemeinsame Ablage aller Konten dieses
Rechners (Muster Startkoordination). `KS_BAUPLATZ_TEST_DIR` lenkt **nur Tests** in
einen Wegwerf-Ordner um. `--ohne-zeile` unterdrückt **nur für Tests** den Versand;
seit E8 sendet `zeigen` nie eine Zeile, ein Test-Aufruf von `zeigen` braucht den
Schalter nicht (für Zwangs-Wege in Tests bleibt er nötig).

- `zustand.json`: fortlaufende Nummer je Stelle, Halter, Warteplätze **und die
  festgeschriebenen Ereignisse**. Genau ein atomarer Austausch unter
  `filelock.FileLock` (`kurz.lock`) schreibt Zustand und Ereignisse gemeinsam
  fest. Die kurze Sperre hat keine Frist. Kein Vorab-Anhängen einer Belegung,
  deren Zustandsaustausch anschließend scheitern könnte. Ein Wartetakt-Zyklus
  ohne Zustandsänderung schreibt nichts (kein Leerlauf-I/O, kurze Lock-Haltezeit).
  Fehlt `zustand.json`, während andere Ablage-Dateien (z. B. `ereignisse.jsonl`
  oder `fehler.jsonl`) liegen, endet der Aufruf mit Exit 1 und überschreibt
  nichts (fail-closed); nur eine ganz leere Ablage (ggf. mit `kurz.lock`) wird
  neu angelegt. `fehler.jsonl` zählt mit: ein `protokoll-fehler` oder
  `versand-fehler` darin beweist, dass es schon einen Zustand gab. `auswerten`
  auf einer leeren Ablage (kein `zustand.json`, kein `ereignisse.jsonl`) endet
  laut mit Exit 1 (nie mit einer Null), schreibt keinen `fehler.jsonl`-Eintrag
  und legt nichts an außer höchstens `kurz.lock`; danach bleiben `belegen`,
  `freigeben` und `zeigen` nutzbar (Exit 0). Fehlt `zustand.json` neben
  `ereignisse.jsonl` oder `fehler.jsonl`, bleibt es für `belegen`, `freigeben`
  und `zeigen` bei Exit 1 (fail-closed); zu `auswerten` siehe „Ablage nach einem
  Rechner-Absturz unlesbar“.
- `ereignisse.jsonl`: atomar erneuerte Sicht der festgeschriebenen Ereignisse:
  `belegt` (Übergaben zusätzlich mit `uebergeben: true`), `wartet`, `frei`,
  `fremd-frei`, `tot-frei`, `erzwungen`, `schon-belegt`, `warte-ende`, mit
  Rechner, UTC-Zeit und Identität. Ein
  erzwungener Eingriff gegen einen nur wartenden Eintrag (`--fuer --erzwingen
  --grund --warteplatz`) trägt `aufrufer_ticket`, `erzwungen`, `grund` und
  `von_warteplatz`; er zählt in `auswerten` als erzwungen, nicht als
  Doppelbelegung (kein Halter betroffen), und sendet die Zeile `Rechner <r>
  Stelle <s> Warteplatz geloest (#<Ticket>, erzwungen: <Grund>) — bauplatz`
  (keine „frei“-Zeile; ohne `--warteplatz` wird der Eingriff mit Exit 2
  abgewiesen und erzeugt kein Ereignis). Ein toter fremder Warteplatz ist ohne
  Schalter lösbar (`warte-ende`, keine Zeile); mit `--erzwingen --grund
  --warteplatz` sendet er die Zeile `Warteplatz geloest (#<Ticket>, erzwungen:
  <Grund>)`. Seit E8 (#4833) tragen nur noch `erzwungen`-Ereignisse ein Feld
  `zeile`; `belegt` (auch Übergabe), `wartet`, `frei`, `fremd-frei` und
  `tot-frei` schreiben keinen Kommentar mehr an #1358. Die obersten Schlüssel
  der Ablage (`nummern`, `eintraege`, `ereignisse`) sind unverändert: alte
  Ereignisse mit `zeile` bleiben für den alten Stand lesbar und werden nie
  nachgesendet. Abbruch nach
  dem Zustands-Commit und vor dem Export: der nächste Zustands-Aufruf oder
  `auswerten` stellt die Sicht aus dem Commit wieder her, ohne Doppelzählung.
  Scheitert der Protokoll-Export **nach** dem Zustands-Commit, meldet das
  Programm laut, zählt in `fehler.jsonl` (`protokoll-fehler`) und der Exit-Code
  folgt dem wirklichen Sperrzustand (kein Exit 1 bei gehaltenem/freigegebenem
  Platz). Beide Dateien behalten die vollständige Historie ohne stilles Limit;
  Lesen/Schreiben wächst daher linear mit der Ereigniszahl.
- `fehler.jsonl` (bei `laufen`/`nachsehen`/`abbrechen` nur, wenn `zustand.json` schon
  existiert; sonst „nicht gezählt“): Versand-/Protokoll-/Ablagefehler, soweit die Ablage noch
  schreibbar ist; andernfalls laute Meldung, dass auch das Zählen nicht gelungen
  ist. Fehlt `zustand.json`, gilt die Datei als vorhandene Ablage (Exit 1, siehe
  `zustand.json`); ein Eintrag darin beweist einen früheren Zustand.

Werte (Wert · Quelle · Konsequenz):

- **1 je Stelle** · Plan „Werte“, Praxis an #1358 seit 2026-12-16; GUI/Mess aus
  Paketplan · `bau` bewusst 1 statt älterem Papierwert 2; keine Doppelbelegung.
- **5 s Wartetakt** · ⚠ BAUCH, Planbezug kürzester schwerer Lauf 11,4 s ·
  Start-zu-Start höchstens 5 s (Schlafzeit = Takt minus Verarbeitungszeit),
  höchstens ein Takt Leerlauf, zwölf lokale Lesungen pro Minute je Wartendem.
- **300 s Lebenszeichen** · `startkoordination.LEBENSZEICHEN_S` · höchstens
  zwölf Puls-Zeilen pro Stunde auf stderr; keine Wartefrist.
- **0,01 s Startzeit-Toleranz** · `startkoordination._lebt` · PID-Wiedergabe
  erkennen, `AccessDenied` bleibt vorsichtig „lebt“. Die Lebend-Prüfung nutzt
  nur PID plus `create_time`, **kein** `psutil.Process.status()`: unter Windows
  gemessen 15–47 ms je `status()`-Aufruf gegen 0 ms für `create_time`; unter der
  kurzen Ordner-Sperre läuft die Prüfung je Transaktion mehrfach, deshalb kurze
  Lock-Haltezeit.
- **1358 Ziel-Ticket** · Q1 „einen Leseort“ · seit E8 nur noch eine Zeile
  beim erzwungenen Lösen (den Stand liest der Planer mit `zeigen`), kein
  periodischer Netz-Herzschlag.

Versand über `ticket_sitzung._gh()` und `absender_vormerkung.mit_sitzungsmarke()`:
seit E8 (#4833) schreibt nur noch der erzwungene Eingriff eine Zeile,
`Rechner <Name> Stelle <Stelle> frei (erzwungen: <Grund>) (#<NR>[, <Paket>]) — bauplatz`;
ein per `--warteplatz` gelöster Warteplatz sendet `Warteplatz geloest
(#<Ticket>, erzwungen: <Grund>)` (keine „frei“-Zeile). Die früheren
Routine-Zeilen für „belegt“ (auch Übergabe), „wartet“ und „frei“ (auch
fremd-frei, tot-frei) entfallen; `warte-ende` sendet keine Zeile. **Versand ist
synchron im auslösenden Aufruf, aber erst nach dem festgeschriebenen Zustand**
(Zustand → Protokoll → Zeile); je erzwungenem Eingriff entsteht genau eine
Zeile, auch wenn dieselbe Freigabe den Platz an einen Wartenden übergibt.
Ein Fehler wird laut als „Zeile an #1358 nicht geschrieben“ gemeldet und in
`fehler.jsonl` gezählt; der Exit-Code folgt dem Sperrzustand (kein Exit 1 bei
gehaltenem/freigegebenem Platz, kein Exit-Wechsel durch einen Versandfehler).
Die lokale Sperre wirkt unabhängig vom Netz.
Keine automatische Wiederholung bei bekanntem Netzfehler. Abbruch zwischen
Zustands-Commit und Zeile kann diese eine Zeile verlieren (keine
Exactly-once-/Resend-Garantie); Belegung und Messgröße bleiben eindeutig, das
Protokoll wird beim nächsten Zustands-Aufruf oder `auswerten` aus dem Commit
wiederhergestellt. stdout/stderr sind ASCII-sicher, Unicode wird escaped.

`auswerten` liest nur das lokale Ereignis-Protokoll. Ausgabe je Rechner, Stelle
und ISO-Kalenderwoche: `ueberlappungen`, `exit4`, `erzwungen`,
`doppelbelegungen`. Doppelbelegungen = paarweise überlappende halboffene
Halter-Intervalle plus erzwungene Freigaben mit `halter_lebte: true`.
Offene Intervalle reichen bis jetzt; `--seit` schneidet die Auswertung, nicht
die zur Rekonstruktion nötigen älteren Anfänge ab. UTC-Wochengrenzen.
Eine erzwungene Freigabe bei totem Halter zählt nicht als Doppelbelegung.
Fehlendes oder unlesbares Protokoll ist Fehler 1, keine erfundene Null; auch
eine leere Ablage (kein `zustand.json`, kein `ereignisse.jsonl`) endet laut mit
Exit 1, ohne `fehler.jsonl`-Eintrag und ohne angelegte Datei außer höchstens
`kurz.lock`.

## Lauf (E9, `bauplatz_lauf.py`): der Platz hängt am Lauf

`laufen <stelle> -- <befehl>` startet immer eine **losgelöste Hülle per WMI**
(Baustein `_WMI_START_PS1` aus `graph_starter.py`); Warten, Belegen und Lauf liegen
in ihr, nie im Werkzeug-Aufruf. Der Rufer nennt die Lauf-Nummer (erste Zeile),
zeigt die Ausgabe fortlaufend und endet mit dem Exit-Code des Befehls. Wird er
beendet, läuft die Hülle weiter: `nachsehen <nr>` hängt sich wieder an,
`abbrechen <nr>` beendet Hülle und Befehlsbaum **kooperativ** (E9 Runde 3): zuerst die
Abbruch-Marke; die Hülle prüft sie höchstens jede Sekunde, beendet den Job, wartet auf
dessen Prozesse, gibt frei und schreibt `ende.json` selbst und antwortet mit der Datei
`abbruch-gesehen`. Antwortet sie nicht binnen 15 s (Takt 1 s + längste Datei-Sperre 10 s
+ 4 s Reserve; zu kurz: eine arbeitende Hülle stirbt ohne Ordnung, zu lang: längeres
Warten bei hängender Hülle), wird sie samt ihren direkten Kindern hart beendet (so bleibt
auch ein zwischen Start und Job-Zuweisung angehaltener Befehl nie zurück); danach wartet
`abbrechen` auf die vorher aus dem Job in `job.json` notierten Prozesse (PID + Startzeit),
und kein anderer Aufruf gibt den Platz der toten Hülle weiter, solange `abbruch-wartet`
einen lebenden `abbrechen`-Aufruf nennt. Erst dann fällt der Eintrag. Ein Startfehler von
`laufen` (WMI) nach bereits gestarteter Hülle bricht sie auf demselben Weg ab, bevor es
„nicht gestartet“ meldet.

- **Halter ist die Hülle** (PID + Startzeit); der Eintrag trägt `art: lauf`, `lauf`
  (Lauf-Nummer), `sitzung` und, solange nur noch Überlebende halten, `ueberlebende`
  als **Zusatzfelder** — das Ablage-Format (oberste Schlüssel) bleibt, alte Stände
  lesen die Ablage weiter. Die Hülle entfernt am Ende nur ihre eigene Nummer.
- **Lauf-Ordner** `%ProgramData%\ks_bauplatz_laeufe\<nr>\` (neben der Ablage; in
  Tests `<Test-Ablage>_laeufe`): `auftrag.json`, `ausgabe.log`, `huelle.json`
  (Startbeleg, PID + Startzeit der Hülle selbst), `ende.json`, `abbruch` (Marke),
  `abbruch-gesehen` (Antwort der Hülle), `abbruch-wartet` (läuft ein `abbrechen`),
  `job.json` (Prozesse des Jobs mit PID + Startzeit). Eine beschädigte `huelle.json` in
  einem Ordner wird übersprungen und einmal gemeldet; sie sperrt nie andere Sitzungen.
  **Das Programm löscht nichts;** der Ordner steht nicht in `raeum_orte.json`
  (Räumen wäre ein Vorschlag an Hans, sobald die Messung Bedarf zeigt; Wachstum
  ungemessen, Messweg: Ordnergröße nach einer Woche). **Befehlszeile und Ausgabe
  liegen unter `%ProgramData%` und können für andere lokale Konten lesbar sein:
  keine Zugangsdaten in Befehl oder `--env`.**
- **Umgebung:** die Hülle erbt die Umgebung des Aufrufers **nicht**; Variablen einzeln
  mit `--env NAME`. Auch der `PATH` der Sitzung wird nicht geerbt: Skripte, die
  Werkzeuge daraus rufen, brauchen `--env PATH` oder volle Pfade. Dem Befehl
  werden `PYTHONUNBUFFERED=1`, `PYTHONIOENCODING=utf-8` (ein eigenes `--env` gewinnt) und
  `KS_BAUPLATZ_LAUF=<nr>` gesetzt; die Ausgabe wird als UTF-8 gelesen, was keines ist,
  zeilenweise über die lokale Codepage, und ohne doppelte Zeilenumbrüche durchgereicht; Namen gelten ohne
  Rücksicht auf Groß-/Kleinschreibung (kein doppelter Schlüssel). Das Programm wird als
  absoluter Pfad im Auftrag gespeichert.
- **Job-Objekt:** der Befehl startet angehalten (`CREATE_SUSPENDED`), liegt im Job,
  wird dann fortgesetzt; kein Job: kein Start (125). Unmittelbar vor dem Start
  prüft die Hülle noch einmal Sitzung, eigenen Eintrag und Abbruch-Marke; sonst gibt
  sie zurück und startet nichts (auch einen von einem alten Stand übergebenen Platz).
- **Normales Ende:** lebt im Job noch irgendein Prozess, der kein bekannter Dienst
  ist, bleibt der Platz gehalten; die Ausgabe nennt ihn sofort und mit jedem
  Lebenszeichen (Name, PID), `zeigen` zeigt `ueberlebende`, `abbrechen` beendet ihn.
  Die Mitglieder kommen aus der PID-Liste des Jobs (`QueryInformationJobObject`,
  Puffer wächst bei `ERROR_MORE_DATA`), nur für diese PIDs wird der Name gelesen.
  **Kein Dienst:** `Unity.Licensing.Client.exe`, `UnityPackageManager.exe`,
  `UnityCrashHandler64.exe`, `UnityAutoQuitter.exe`, `conhost.exe`,
  `UnrealTraceServer.exe`, `VBCSCompiler.exe`, `dotnet.exe` mit `VBCSCompiler.dll`
  (oder `MSBuild.dll` plus `/nodemode:`) und `MSBuild.exe` mit `/nodemode:`. Die
  Kommandozeile wird nur bei `dotnet.exe`/`MSBuild.exe` unter den eigenen
  Job-Mitgliedern gelesen, nur auf diese Kennzeichen geprüft und nie ausgegeben
  oder gespeichert; unlesbar zählt als „hält“. Leben nur noch Dienste, werden sie
  genannt, der Job entschärft (`Job.entschaerfen()`), geschlossen, freigegeben;
  beendet wird nichts. „Nichts hält mehr“ gilt erst nach einem Durchgang ohne
  verschwundene PID, sonst wird der Job erneut gefragt. Ein Fehler beim Setzen des
  Zusatzfelds `ueberlebende` wird gemeldet (kurze Datei-Sperren werden wiederholt) und
  beendet nichts; der Exit-Code des Befehls bleibt.
- **Wartende Hülle und Sperren:** eine kurze Datei-Sperre (`PermissionError`) beim Warten
  und unmittelbar vor dem Start wird bis zu 10 s wiederholt (wie beim Zusatzfeld); der
  Warteplatz bleibt. Ein fehlender Arbeitsordner heißt „Arbeitsordner fehlt“ (125), nur ein
  nicht gefundenes Programm heißt 127.
- **Fehler nach dem Befehlsstart:** die Hülle beendet erst den Job, wartet auf das Ende
  seiner Prozesse, gibt dann den Platz frei und schreibt `ende.json` (Exit 125, oder der
  schon bekannte Exit-Code des Befehls). Ist der Job nicht beendbar/abfragbar, bleibt der
  Platz gehalten, bis die Hülle endet (laut gemeldet; das Schließen des Jobs beendet den
  Baum, der nächste Aufruf bereinigt). Ein gescheitertes Schreiben der Ausgabe oder eines
  Lebenszeichens beendet nie einen Lauf; `ende.json` wird auf jedem Weg versucht.
- **Selbst-Verklemmung:** `laufen` endet mit 125 „erst freigeben“, wenn dieselbe
  Sitzung die Stelle oder eine mit `mess` unverträgliche von Hand hält oder (bau/gui)
  ein `mess` vorne wartet — in jedem Takt. Ein Hand-Warteplatz derselben Sitzung und
  Stelle wird vor dem Einreihen entfernt (`warte-ende`, „durch laufen ersetzt“). Ist der
  eigene Eintrag inzwischen belegt (Übergabe), geht er über den normalen Freigabe-Weg
  zurück (Ereignis `frei`, Übergabe an den Nächsten).
- **Aus dem Lauf heraus** (`KS_BAUPLATZ_LAUF` oder Hülle in der Elternkette): `belegen`
  der eigenen Stelle → Exit 4 „haelt der eigene Lauf schon“, andere Stelle → Exit 2
  „wird nichts belegt“ (Hinweis auf `laufen mess`), `freigeben` → „gibt der Lauf
  selbst frei“, `abbrechen` → Exit 2 „aus dem eigenen Lauf heraus wird nicht
  abgebrochen“ (nichts wird beendet), `nachsehen` auf die eigene Lauf-Nummer → Exit 125
  „wird abgelehnt“ (nichts wird in die eigene Ausgabe kopiert; fremde Nummern bleiben
  lesbar, E9 Runde 6); bei `laufen mess` zählen `bau`/`gui` als gehalten.
- **`laufen mess`** ist ein einzelner Eintrag und schließt `bau`/`gui` beidseitig aus;
  Preis: wartet, bis beide frei sind, und neue `bau`/`gui` kommen nicht vor ihm dran.
- **Sitzung stirbt:** eine wartende Hülle endet, eine laufende läuft zu Ende. Ohne
  Agent-Kette (z. B. Aufruf aus einem weiteren Shell-Skript) läuft `laufen` trotzdem,
  sagt das laut und prüft keine Sitzung; darum `laufen` direkt aufrufen, das Skript
  hinter das `--` stellen.
- **`abbrechen`** nur, wenn der Aufrufer die Sitzung oder das Ticket aus dem Auftrag
  ist (Ticket aus dem Arbeitsordner; `--ticket` zählt nur außerhalb eines
  Ticket-Ordners; `laufen` bestimmt es nach derselben Regel und lehnt ein abweichendes
  `--ticket` im Ticket-Ordner mit Exit 2 ab), sonst Exit 5; kein Zwangs-Schalter. Ein Lauf mit
  toter Hülle, auf dessen Prozesse `abbrechen` noch wartet, gilt als noch gehalten:
  `freigeben --fuer` ohne `--erzwingen` endet mit Exit 5 und sagt warum, der Eintrag bleibt,
  nichts wird übergeben; mit `--erzwingen` und Grund zählt es als Doppelbelegung
  (`halter_lebte`, E9 Runde 6). `freigeben --erzwingen` beendet
  nie einen Prozess; der Lauf arbeitet weiter (zählt als Doppelbelegung), eine nur
  wartende Hülle endet mit Exit 6.
- **Lebenszeichen** (300 s) nennen während des Laufs die Titel der sichtbaren Fenster
  aller Prozesse im Job (`user32`, `EnumWindows`); ein hängender Dialog fällt so auf,
  beendet wird nichts. Ohne Fenster keine Titel-Zeile.
- **`zeigen`:** `aktiv` = wartet und die Sitzung lebt; sagt nicht, ob etwas läuft.
  Die Meldung über früher gezählte Versandfehler („N protokollierte Versandfehler,
  zuletzt <Zeit>“) kommt nur noch hier (stderr), nicht bei `belegen`, `freigeben`,
  `laufen`, `auswerten`; ein gerade scheiternder Versand meldet weiter sofort.
- **Unterbrochenes `belegen`:** die Meldung folgt dem Stand: Warteplatz →
  Warteplatz-Hinweis; belegt → „ist von dieser Sitzung belegt“ ohne Rat zum Freigeben;
  kein Eintrag → „Stand mit zeigen pruefen“.

Werte (Wert · Quelle · Konsequenz): **Startbeleg 20 s** · `_START_BELEG_KAPPE_S` in
`graph_starter.py` · meldet sich die Hülle nicht, Abbruch-Marke und 125, eine späte
Hülle startet nichts · **WMI-Aufruf 60 s** · `graph_starter._starte_lauf` · danach 125 ·
**Ersetzen von `ende.json` 10 s, Pause 0,02 s** · `_ERSETZ_KAPPE_S`/`_ERSETZ_PAUSE_S`
dort · ein lesender Rufer blockiert unter Windows kurz, danach lauter Fehler ·
**Takt 5 s / Lebenszeichen 300 s** · `WARTETAKT_S`/`LEBENSZEICHEN_S`, der Auftrag
übernimmt die Werte des Aufrufers · Ausgabe, Ende und Überlebende höchstens 5 s
verzögert · **Ausgabe-Lesen 0,25 s, Befehls-Ende 0,1 s** · reine Datei-/Handle-Abfragen
ohne Prozess-Durchlauf · Start je `laufen` rund 0,8 s, zwei Python-Prozesse (Hülle
rund 31 MB, Rufer gleich geschätzt). **Unreal ungemessen, im Zweifel Handpaar**
(`belegen`/`freigeben`): ob `zenserver.exe` nach einem Lauf lebt und den Platz hält,
ist offen; die erste Unreal-Sitzung über `laufen` notiert die Überlebenden als
Beleg am Ticket #4833.

Grenzen: per WMI oder Aufgabenplaner aus dem Lauf gestartete Prozesse gehören nicht
zum Job (überleben den harten Tod der Hülle, zählen beim normalen Ende nicht); ein
unbekannter Dauerdienst hält den Platz länger als nötig (sicherer Fehler); ein offen
gelassener Editor oder hängender Lauf hält ihn (sichtbar in der Ausgabe, Ende mit
`abbrechen`); alte Programm-Stände erkennen die eigene Hülle nicht und warten auf sie;
`ShowWindow = 0` verbirgt Unity-Fenster nicht (ein Dialog hält den Lauf, bis jemand ihn
bedient oder `abbrechen` ruft); ein Halter kann beim Warten auf den Last-Einlass den
Platz halten. Abnahme vor dem Landen (durch den Router, nicht in den Tests): echter
Unity-Lauf ohne Fenster, harter Hüllen-Tod mit Unity, echter Unity-Lauf mit Fenster.

## Ablage nach einem Rechner-Absturz unlesbar

`zustand.json` und `ereignisse.jsonl` werden vor dem Ersetzen auf die Platte
gezwungen (flush, fsync, dann Ersetzen). Ältere Stände konnten nach einem
Absturz nur aus Nullen bestehen. Ist der **Inhalt** von `zustand.json` nicht
lesbar oder nicht gültig (oder fehlt sie bei vorhandenen anderen
Ablage-Dateien), enden `belegen`, `freigeben` und `zeigen` mit Exit 1 und der
Meldung „Ablage unlesbar in <Ordner>“ samt Verweis hierher (Beispiel 11: nie
stillschweigend „frei“, keine automatische Neuanlage). `laufen` endet mit Exit
125; denselben Hinweis schreibt die Hülle in die Ausgabe des Aufrufs.
`nachsehen` liest `zustand.json` nicht und läuft weiter. Zwei Befehle weichen ab:

- `abbrechen` endet bei einem bereits beendeten Lauf mit Exit 0 („war schon
  beendet“), ohne in `zustand.json` zu blicken. Sonst endet es mit Exit 1 und
  „Ablage gestoert: …“; beim Aufruf über `scripts/bauplatz.py` fehlt dabei der
  Hinweis mit dem Ordner.
- `auswerten` prüft das Format nicht vollständig. Es nennt den Hinweis, wenn
  `zustand.json` kein lesbares JSON ist. Fehlt die Datei, während
  `ereignisse.jsonl` da ist, oder ist sie unvollständig, kann es mit Exit 0
  enden. Ein Exit 0 von `auswerten` belegt also keine heile Ablage; dafür
  `zeigen` nehmen.

Bei Zugriffsfehlern (z. B. gesperrte Datei, `OSError`) kommt kein Hinweis: die
Datei ist heil, also erneut versuchen und nichts wegräumen, sonst verschwänden
laufende Belegungen. Ist eine andere Datei kaputt (`huelle.json`, `ende.json`,
`auftrag.json`, `fehler.jsonl`), bleibt es bei der Meldung „Ablage gestoert“
ohne Hinweis, denn der Hinweis führt zum Wegräumen und bei gesunder Ablage
entstünde eine Doppelbelegung. Vorgehen:

1. Prüfen, dass kein `laufen`-Lauf, keine Hülle **und** keine Sitzung mit
   Handpaar (`belegen`/`freigeben`) einen Platz hält oder auf einen wartet.
   Sonst verliert sie ihren Platz oder ihren Warteplatz (Punkt 3).
2. Alles im Ablage-Ordner **außer `kurz.lock`** in den Sicherungs-Ort sichern
   (`python scripts/orte.py zeigen`) und aus dem Ordner nehmen (verschieben,
   nicht löschen). Ausdrücklich dazu gehören `zustand.json`, `ereignisse.jsonl`,
   `fehler.jsonl` (jeder `zeigen`-Aufruf kann sie anlegen) und liegen gebliebene
   `*.tmp`-Zwischendateien. Bleibt eine davon liegen, endet der nächste Aufruf
   mit „zustand.json fehlt bei vorhandenen Ablage-Dateien“ statt mit der Neuanlage.
3. Das nächste `belegen` legt die Ablage neu an. Verloren gehen die
   Ereignis-Geschichte, die Warteplatz-Nummern, die laufenden Belegungen und die
   Warteplätze; wer vorher gehalten oder gewartet hat, muss neu `belegen`.

## Dry-run, Risiko und Reißleine

- **Dry-run:** kein allgemeiner Dry-run für Belegungen. `auswerten` liest nur;
  `zeigen` zeigt den Zustand und bereinigt dabei tote Einträge, übergibt auch
  freie Plätze an Wartende; seit E8 sendet es keine Zeile an #1358. Für
  isolierte Proben immer Test-Ablage **und** `--ohne-zeile` verwenden.
- **Risiko:** Belegung gilt für die ganze Sitzung, nicht einen einzelnen Befehl.
  Ein lebender Halter, der die Freigabe vergisst, hält weiter; seit E8 fällt er
  dem Planer nicht mehr von selbst auf (keine `frei`-Zeile), sichtbar ist er in
  `zeigen` und in den Lebenszeichen der Wartenden. Erzwungene Freigabe
  kann einen noch laufenden schweren Lauf mit dem nächsten überlappen lassen;
  Pflicht-Grund, Planer-Ticket und `halter_lebte` bleiben im Ereignis sichtbar.
  Das Programm verhindert keinen Engine-Start ohne vorherige Belegung.
- **Rollback/Reißleine:** Aufrufe einstellen; `%ProgramData%\ks_bauplatz` nach
  `%ProgramData%\ks_bauplatz_archiv\<Datum>` **verschieben, niemals löschen**.
  Vorher sicherstellen, dass keine Sitzung den alten Platz noch nutzt; sonst
  verliert der nächste Aufruf die Sicht auf die noch laufende Belegung.
- **Beispiel:** Sitzung ruft `belegen bau --paket E-W3-6` auf, prüft Exit 0,
  führt ihre Befehle aus und ruft anschließend `freigeben bau` auf.

## Testgrenzen

`tests/test_bauplatz.py` (T1–T22, T68 und Regressionen aus Prüfrunde 1/2/3) und
`tests/test_bauplatz_lauf.py` (E9, T23–T65 mit den Code-Review-Funden; Helfer und
Test-Läufer kommen aus `test_bauplatz.py`; `until(..., beobachte=<laufen-Aufruf>)`
bricht mit der Ausgabe des Aufrufs ab, sobald dieser schon mit einem Fehler endete, statt
die Frist auszusitzen): echte kurze
Python-Prozesse, echte Ordner und FileLock; Sitzungs-Lebensdauer mit echtem
Python-Halter, Agent-Bildnamen bzw. Halter-Suche an der OS-Grenze ersetzt. T12
prüft die Übergabe an die lebende Sitzung eines ruhenden Wartenden (Vermerk
`uebergeben`, keine Zeile an #1358), das Wegfallen einer toten Sitzung und den
Exit 0 des noch laufenden Warte-Aufrufs; T17 prüft Beispiel 14 (C wartet hinter
B, B's nächstes `belegen` endet mit Exit 4). T18 prüft Beispiel 15 (E1c,
Befund 196-t4833): `freigeben --fuer <B> --erzwingen --grund` gegen den
Warteplatz einer fremden lebenden Sitzung endet mit Exit 2 und Hinweis auf
Warteplatz-Nummer, Ticket und vermutete eigene Belegung, lässt den Warteplatz
stehen und erzeugt kein Ereignis `erzwungen`; mit `--warteplatz` gelöst
(Ereignis `erzwungen` mit Vermerk `von_warteplatz`, Zeile `Warteplatz geloest
(#<Ticket>, erzwungen: <Grund>)` statt „frei“, `auswerten`: erzwungen 1,
Doppelbelegungen 0); ein toter fremder Warteplatz bleibt ohne Schalter lösbar;
`--warteplatz` ohne `--fuer` ist Exit 2. Regressionen aus dem Code-Review E1c:
`--warteplatz` auf einen inzwischen `belegt`-Eintrag endet mit Exit 2 und
Hinweis, ohne Zwangs-Freigabe; ein laufender `belegen`-Aufruf, dessen
Warteplatz per `--warteplatz` gelöst wurde, reiht sich nicht neu ein und endet
mit Exit 6 „Warteplatz wurde von #<Aufrufer> geloest: <Grund>“. Regression aus
Audit E1c Runde 2 (cr-e24889576e8a-36c3dd6-1): hält #4505 `bau` und wartet eine
zweite Sitzung desselben Tickets (#4505) an derselben Stelle, löst
`--fuer 4505 --erzwingen --grund x --warteplatz` den Warteplatz der zweiten
Sitzung (nicht den belegten Eintrag), der Halter bleibt, Ereignis `erzwungen`
mit Vermerk Warteplatz, keine Doppelbelegung. T14
treibt eine echte verschachtelte Elternkette mit synthetischen
Codex-/opencode-Namen. Versand ist ausschließlich eine austauschbare Funktion,
kein echter GitHub-Aufruf. T2 führt unter Windows ausdrücklich
`taskkill /F /PID` aus; auf POSIX wird der dortige harte Prozessabbruch geprüft.
E8 (#4833): T1, T2, T9, T12, T17 und `test_eigener_warteplatz_freigeben_ohne_frei_zeile`
sichern `sent_lines() == []` für alle Routine-Ereignisse (belegt, wartet, frei,
fremd-frei, tot-frei, warte-ende); T15 (mit einem Wartenden, damit die Zahl auch
die Übergabe abdeckt) und T18 prüfen auf dem Zwangs-Weg genau eine Zeile; T10
prüft, dass `belegen` mit Netzausfall still bleibt und nichts zählt und dass das
erzwungene Lösen trotzdem frei gibt, laut meldet und genau einen
`versand-fehler` zählt; `test_ereignis_nicht_vor_zustandscommit` fährt den
Freigabe-Fall als erzwungenes Lösen (scheitert der Commit, geht keine Zeile
raus). T22 prüft eine Ablage im alten Format (Ereignisse mit `zeile`, ein
Halter, ein Wartender): der neue Stand gibt frei und übergibt an den lebenden
Wartenden (B erhält den Platz), die obersten Schlüssel
`nummern`/`eintraege`/`ereignisse` bleiben gleich, alte Ereignisse bleiben
unverändert lesbar und werden nie nachgesendet; eine feste Ereignisfolge ist
nicht zugesichert. Regressionen aus Code-Review E8 Runde 2:
`test_auswerten_auf_leerer_ablage_sperrt_belegen_nicht_aus` prüft, dass
`auswerten` auf leerer Ablage mit Exit 1 (keine Null) endet und `belegen` danach
mit Exit 0 funktioniert (der bestehende fail-closed-Test mit liegendem Protokoll
bleibt grün); T4 sichert an der Exit-3-Meldung und an der Meldung beim
unterbrochenen Warte-Aufruf (echter Unterprozess), dass der verbleibende
Warteplatz und die automatische Zuteilung an die Sitzung genannt werden. Audit
E8 Runde 3 (cr-e58d21c31e09-8e81144-1/-2):
`test_fehlerprotokoll_ohne_zustand_sperrt_belegen_aus` prüft, dass
`fehler.jsonl` mit einem `protokoll-fehler` ohne `zustand.json` `belegen` mit
Exit 1 abweist und keinen Zustand anlegt;
`test_unterbrochener_aufruf_empfiehlt_freigeben_nur_beim_belegen` treibt
`main()` im Prozess mit ausgelöster `KeyboardInterrupt` je Befehl und prüft,
dass nur `belegen` den Warteplatz-Hinweis gibt und `freigeben`, `zeigen`,
`auswerten` neutral „Aufruf beendet; Stand mit zeigen pruefen“ melden (kein
`freigeben`); `test_auswerten_auf_leerer_ablage_sperrt_belegen_nicht_aus` prüft
zusätzlich, dass `auswerten` auf leerer Ablage keinen `fehler.jsonl`-Eintrag
schreibt und nichts außer höchstens `kurz.lock` anlegt.
Die vier reinen Versand-Warteschleifen-Tests der E1-Zeit (langsamer Versand bei
der Übernahme, langsamer Erstversand beim Anstellen, Bereinigung durch einen
weiter Wartenden mit „frei“-Zeile im selben Takt, `--nicht-warten` mit
Versandfehler) sind mit E8 entfallen: sie prüften einen Pfad, den es nicht mehr
gibt (`_belegen()` versendet nichts mehr). Zusätzliche Regressionen:
Versandfehler laut im auslösenden Aufruf,
fehlgeschlagener Zustandsaustausch ohne falsches Ereignis, Protokollfehler nach
Commit mit Exit-Code des Sperrzustands, fehlendes `zustand.json` bei liegendem
Protokoll (Exit 1), Abbruch nach Commit mit Wiederherstellung, gleichzeitiger
Start auf leerer Ablage, Ticket-Kollision bei totem wie lebendem Halter,
Warteplatz-Freigabe ohne Zeile, Start-zu-Start-Taktzyklus und die echten
Produktwerte 5 s / 300 s.

E9 (T23–T39, Beispiele 21–34): echte Unterprozesse, **echtes Job-Objekt und echter
WMI-Start** (T23, T24 ohne Patch; die übrigen Läufe mit WMI-Hülle, Seams nur bei den
Fällen, die eine Naht brauchen: `_starte_huelle`, `_sitzung_lebt`, `_fenster_titel`,
`Job`). Hilfsprozesse sind kurze Python-Kinder; Namen der Ausnahmeliste und von
`dotnet.exe`/`MSBuild.exe` stellen Kopien von `python.exe` unter diesem Bildnamen
nach (echte Bildnamen, echte Kommandozeilen). Die Tests beenden nur selbst gestartete
Prozesse (PID + Startzeit) und räumen auch bei Fehlschlag auf. Fängt: Baum-Ende,
Exit-Code-, Reihenfolge-, Freigabe-, Selbst-Verklemmungs- und Meldungs-Fehler.
**Fängt nicht:** echte Unity-/Unreal-Läufe und echte Fenster (Abnahme vor dem Landen
durch den Router), das Stoppen durch das echte Werkzeug (Tests nutzen `taskkill`),
Sitzungs- und App-Ende, `.bat` mit Sonderzeichen, alte Programm-Stände in fremden
Ticket-Ordnern (T35 stellt den alten Stand mit `belegen` nach), echte
Codex-/opencode-Ketten.

Fängt Ausschluss-, Reihenfolge-, Tot-Halter-, Übergabe-/Ruheplatz-,
Versand-, Exit-Code- und Auswertungsfehler. Fängt **nicht** echte
Claude/Codex/opencode-
Ketten auf Hans02/hans-mini, kontenübergreifende Rechte der ProgramData-Ablage,
echte GitHub-Kommentare, alte Programmstände in anderen Ticket-Ordnern oder
einen wirklich gleichzeitig laufenden alten Prozess (T22 stellt die Ablage nach)
(E4, Beispiel 12). Test-Takte 0,2/0,08 s (Takt-Zyklustest
0,4/0,2 s) statt 5/300 s sind nur die Test-Uhr-Naht, keine Produkt-Einstellung;
die echten Konstanten pinnt ein eigener Test. Rechnerlast-Bezug:
Vergleichslauf 27–43 s für vier Szenarien; Ziel für diese Testdatei unter 60 s
(⚠ BAUCH, keine Laufzeit-Abnahme, keine Startkoordination nötig). **Stand E9:**
46 Tests in `tests/test_bauplatz.py` (49,5 s) und 50 in `tests/test_bauplatz_lauf.py`
(134,8 s, davon die E9-Tests T23–T65); zusammen mit `tests/test_marke_katalog.py` 181 Tests in
187,9 s (Stand Runde 6, gemessen 2026-12-26). Das liegt über dem 60-s-Ziel und über dem Plan-Bezug (+30 bis 90 s):
der größte Teil der Mehrzeit sind echte WMI-Starts (je Lauf rund 1–2 s, ⚠ BAUCH)
und Prozess-Starts der Abfragen; die Takte sind über die Test-Naht (der Auftrag
übernimmt 0,2 s/0,08 s des Aufrufers) schon verkürzt. Zuvor (E8): 46 Tests in 66,7 s
 (E8 Runde 3; die 5 neuen Fälle zusammen 1,3 s;
zuvor 41 Tests in 58,9 s in E8 Runde 2, 40 Tests in 53,4 s in E8 und 43
Tests in 62,6 s in E1c; ⚠ BAUCH um das 60-s-Ziel; Vergleichslauf 27–43 s für
vier Szenarien).
