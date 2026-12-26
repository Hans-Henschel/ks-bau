# Bau-Platz-Sperre — `scripts/bauplatz.py`

Herkunft: SYS-BAUPLATZ-01, #4833, E1/E1b/E1c/E2/E8. Bauplan:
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
- **6:** eigener Warteplatz eines laufenden `belegen`-Aufrufs wurde per
  `--warteplatz` gelöst; der Aufruf reiht sich nicht neu ein und meldet
  „Warteplatz wurde von #<Aufrufer> geloest: <Grund>“.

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
  `ereignisse.jsonl` oder `fehler.jsonl`, bleibt es bei Exit 1 (fail-closed).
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
- `fehler.jsonl`: Versand-/Protokoll-/Ablagefehler, soweit die Ablage noch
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

`tests/test_bauplatz.py`, T1–T18, T22 und Regressionen aus Prüfrunde 1/2/3: echte kurze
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
(⚠ BAUCH, keine Laufzeit-Abnahme, keine Startkoordination nötig). Stand des
Laufs: 46 Tests in 66,7 s (E8 Runde 3; die 5 neuen Fälle zusammen 1,3 s;
zuvor 41 Tests in 58,9 s in E8 Runde 2, 40 Tests in 53,4 s in E8 und 43
Tests in 62,6 s in E1c; ⚠ BAUCH um das 60-s-Ziel; Vergleichslauf 27–43 s für
vier Szenarien).
