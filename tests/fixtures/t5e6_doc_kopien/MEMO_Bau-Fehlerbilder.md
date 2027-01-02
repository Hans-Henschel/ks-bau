# MEMO — Bau-Fehlerbilder: Konstruktionsfehler, die wiederkommen

> **Zweck:** Fehler, die im KS-Bau-System **mehr als einmal** gebaut wurden. Nicht die
> Einzelbugs — die Bauart dahinter. Wer hier vor dem Bauen hineinschaut, spart eine
> Gegencheck-Runde.
> **Auslöser (2026-08-06):** Ein Prüfer fand in frisch gebautem Code einen Defekt, den
> `gegencheck.py` **zwei Wochen zuvor schon einmal hatte und behoben hatte** — das
> Wissen stand nur als Kommentar in einer einzigen Datei. Genau dafür ist dieses Memo da.
> **Bearbeitung: das eintragende Set** (Hans-Entscheid 2026-08-17 — *„Set D übernimmt
> sowas ab jetzt nicht mehr"*). Wer einen Punkt einträgt, arbeitet ihn auch ab.
> *(Bis 2026-08-17 lag die Bearbeitung bei Set-D; der Kern-Satz `agents/_kernel.md:48`
> ist mit W4 von
> [`SYS-BEFUNDAKTEN-01`](../renovation/bauplaene/BAUPLAN_SYS-BEFUNDAKTEN-01.md) am 2026-08-21 nachgezogen.)*
> **Bauarten:** die Zahl steht **nicht mehr hier**, sondern nur noch im erzeugten Block
> „Alle Bauarten auf einen Blick" weiter unten (`befunde.py sync`). *Grund: genau diese
> Kopfzeile war die zweite, von Hand geführte Stelle — sie stand bis 2026-08-14 auf
> „1-10", obwohl 11 und 12 längst da waren. Eine Menge an zwei Orten von Hand ist Bauart
> 17; sie hier stehen zu lassen hieße, den beschriebenen Fehler weiter zu bauen
> (Audit-Tor 2026-08-17).* Die Abschnitte stehen derzeit **nicht** in Nummern-Reihenfolge
> in der Datei — wer sucht, sucht den Titel, nicht die Zahl; die Ordnung ist Putz-Schritt
> P5 in [`SYS-BEFUNDAKTEN-01`](../renovation/bauplaene/BAUPLAN_SYS-BEFUNDAKTEN-01.md).
> **Verwandt:** [MEMO_Pruefer-Ausfaelle](MEMO_Pruefer-Ausfaelle.md) · [MEMO_Graph-Betriebsbefunde](MEMO_Graph-Betriebsbefunde.md) · Kern
> `agents/_kernel.md` (Prozess-Gates)

## Wie eintragen

Ein Eintrag entsteht, wenn dieselbe **Bauart** ein zweites Mal auftaucht — nicht beim
ersten Vorkommen. Pflichtfelder: die Bauart in einem Satz · **mindestens zwei**
Belegfälle mit `datei:zeile` und Datum · was der richtige Griff gewesen wäre.
Ein Einzelfall gehört ins Tages-Protokoll, nicht hierher.

### Die sechs Regeln (gelten in beiden Befund-Akten, seit 2026-08-17)

1. **Eingetragen wird über das Werkzeug**, nicht von Hand in die Datei:
   `python scripts/befunde.py add-belegfall --bauart … --datum … --set … --fundstelle datei.py:42 --was "…"`.
2. **Etiketten kommen aus dem Katalog dieser Datei** — hier die Bauart-Überschriften
   `## <Nr> · <Titel>`. Eine neue Bauart bekommt einen eigenen Abschnitt; sie entsteht
   nicht in einer Zeile nebenbei.
3. **Der Befund steht wörtlich da** — unverändert, ungekürzt.
4. **Ein Belegfall ohne `datei:zeile` ist kein Belegfall.** Das Werkzeug weist ihn ab.
   Alt-Einträge ohne Fundstelle erscheinen als Bestandshinweis, bis sie nachgetragen sind
   (oder ausdrücklich als *Fundstelle: nicht mehr ermittelbar* markiert werden).
5. **Zahlen werden gezählt, nie fortgeschrieben.** Die Bauart-Liste am Ende erzeugt
   `befunde.py sync` — genau die Doppelpflege, aus der Bauart 17 entstanden ist, entfällt
   damit.
6. **Wer einträgt, bearbeitet auch** (Hans-Entscheid 2026-08-17). Jeder offene Punkt
   trägt den Namen seines Sets.

**Prüfen:** `python scripts/befunde.py check` · **Suchen:** `python scripts/befunde.py suche "<text>"`.
Herleitung: [`KONZEPT_SYS-BEFUNDAKTEN-01`](../renovation/konzepte/KONZEPT_SYS-BEFUNDAKTEN-01.md).

### Alle Bauarten auf einen Blick — erzeugt, nicht gepflegt

<!-- befunde:bauarten -->

*Erzeugt von `scripts/befunde.py sync` — nicht von Hand aendern. Diese Liste ist vollstaendig.*

**Bauarten: 25**

| Nr | Bauart | Belegfaelle |
|---|---|---|
| 1 | Die Datei-Operation, die sich für allein im Verzeichnis hält | 4 |
| 2 | Der positionsblinde Leser | 2 |
| 3 | Die einmalige Beobachtung, die wie eine Zusicherung behandelt wird | 3 |
| 4 | Der Test, der den Wert prüft und nicht die Reihenfolge | 1 |
| 5 | Der Prüfmechanismus, der seinen eigenen Bezugspunkt verliert | 2 |
| 5a | Die halb veröffentlichte Kette — Aufrufer reist, Aufgerufener bleibt | 3 |
| 6 | Das Steuerdokument, das im eigenen Suchbereich liegt | 3 |
| 7 | Der von Hand gepflegte Zeilen-Zeiger | 6 |
| 8 | Die dokumentierte Grenze, die in Wahrheit ein Loch ist | 3 |
| 9 | Die Aussage, die ihren eigenen Zeitpunkt nicht mitführt | 2 |
| 10 | Der Pfad, an dem man gerade arbeitet, gilt als der Pfad, den alles nimmt | 3 |
| 11 | Die fortgeschriebene Kette, die als Block neu geschrieben wird | 2 |
| 12 | Der Riegel, der den Ort prüft statt die Sache — und eine andere Form sieht als der Vollzug | 0 |
| 13 | Die Regel, die sich selbst aufhebt — Absicht richtig beschrieben, Ausführung invertiert | 0 |
| 14 | Zwei Etappen desselben Plans besitzen dieselbe Änderung | 0 |
| 15 | Der Test, der seine Eingabe erfindet — und damit die eigene Erwartung prüft | 2 |
| 16 | Die Kennung, die aus Text rekonstruiert wird, obwohl die Quelle sie schon führt | 2 |
| 17 | Der Stand wird an der Stelle korrigiert, die man gerade ansieht | 4 |
| 18 | Der gutmütige Rückgabewert, den ein Tor als gültiges Ergebnis liest | 2 |
| 19 | Die Regel, die nur im Text steht — gegen eine Anweisung, die im Programm steht | 4 |
| 20 | Der Wächter, der aus Text auf Zustand schließt — und für jede Lage denselben Grund hinschreibt | 3 |
| 21 | Das Wegwerf-Verzeichnis mit Git darin wird gutmütig gelöscht — und der Rest bleibt liegen | 2 |
| 23 | Der Auftrag beschreibt den Anfangszustand, nicht den Zustand nach der fünften Benutzung | 2 |
| 22 | Die Hülle wirft den Bau-Bericht weg, wenn die Verpackung nicht stimmt | 3 |
| 24 | Der Wächter liest die gefilterte Auswahl als Bestand — und meldet Gewolltes als tot | 2 |

<!-- /befunde:bauarten -->

*Der Block darüber wird von `python scripts/befunde.py sync` gesetzt und ist
**vollständig** — im Gegensatz zum gewachsenen Schluss-Absatz am Datei-Ende, der elf von
achtzehn Bauarten nennt (das ist Bauart 17, Belegfall 8; der Putz steht als W3 im
[Bauplan](../renovation/bauplaene/BAUPLAN_SYS-BEFUNDAKTEN-01.md)).*

---

## 1 · Die Datei-Operation, die sich für allein im Verzeichnis hält

**Die Bauart:** Code legt eine Datei an oder schreibt sie, ohne zu prüfen, ob unter dem
Namen schon etwas anderes liegt — oder ob es zwischen Prüfung und Schreiben ausgetauscht
wurde. Betrifft Zwischendateien, abgeleitete Dateien, Sperr-Dateien.

**Belegfall 1 — `gegencheck.py`, Gegencheck-Runde 8 (vor 2026-08-06):** Der Fehlerpfad
löschte eine **fremde** Datei, wenn das exklusive Anlegen an ihr gescheitert war.
Behoben mit einem `selbst_angelegt`-Merker; die Begründung steht wörtlich im Code
(`scripts/gegencheck.py:1428-1436`).

**Belegfall 2 — `graph_prototype_w_graph2.py`, E2, 2026-08-06:** derselbe Fehler neu
gebaut. `_e2_schreibe_atomar` löschte bei `O_EXCL`-Kollision den fremden Pfad. Vom
Prüfer reproduziert, von mir nachgemessen (fremde Datei danach weg).

**Fundstelle:** Datei `scripts/graph_prototype_w_graph2.py`, Zeile **nicht mehr ermittelbar** — der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Belegfall 3 — dieselbe Etappe, zwei Runden früher:** Ein harter Link oder Symlink
unter dem Zielnamen ließ `write_text` **durch den Alias hindurch** in die
Original-Auftragsdatei schreiben — die Datei, die der Bauplan ausdrücklich als
unantastbar führt. Ein reiner Namensvergleich schützt nicht.

**Fundstelle:** **nicht mehr ermittelbar** — der Belegfall nennt keine Datei, die es im heutigen Stand noch gibt; der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Belegfall 4 — dieselbe Etappe, eine Runde später:** Auch die Alias-Prüfung reichte
nicht; zwischen Prüfung und Schreiben blieb ein Austausch-Fenster.

**Fundstelle:** **nicht mehr ermittelbar** — der Belegfall nennt keine Datei, die es im heutigen Stand noch gibt; der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Der richtige Griff:** In eine **frische** Datei mit eindeutigem Namen schreiben
(exklusives Anlegen), dann per `os.replace` über den Zielnamen ziehen — `os.replace`
tauscht den Verzeichniseintrag, schreibt nie durch einen Alias. Aufräumen **nur**, was
man nachweislich selbst angelegt hat.

---

## 2 · Der positionsblinde Leser

**Die Bauart:** Ein Parser greift Spalten über die Position (`cells[-1]`, `cells[3]`)
statt über den Namen aus der Kopfzeile. Er überlebt jede Spaltenänderung, ohne zu
klagen — er liest ab da nur das Falsche.

**Belegfall 1 — `reno_orient.parse_tickets`, 2026-08-05:** Die Plan-Tabelle hat acht
Spalten; `stand = cells[-1]` las die **Owner**-Spalte. Der Rückgabewert trug für alle
41 Tickets den falschen Wert. Unentdeckt, weil die Anzeige das Feld nie druckte.

**Fundstelle:** **nicht mehr ermittelbar** — der Belegfall nennt keine Datei, die es im heutigen Stand noch gibt; der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Belegfall 2 — `greifbarkeit()`, 2026-08-05/06:** Kein Positions-, sondern ein
Vollständigkeits-Loch derselben Familie: die Funktion kannte den Zustand `erledigt`
nicht und ließ ihn bis zum letzten Schritt durchfallen → Meldung `frei`. Zwei fertige
Tickets standen dadurch in einer Lagemeldung an Hans als offen.

**Fundstelle:** **nicht mehr ermittelbar** — der Belegfall nennt keine Datei, die es im heutigen Stand noch gibt; der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Der richtige Griff:** Namensbasiert über die Kopfzeile lesen, und die
Vollständigkeit der Wertemenge selbst prüfen — ein unbekannter Wert ist ein Befund,
kein Durchfall-Fall.

---

## 3 · Die einmalige Beobachtung, die wie eine Zusicherung behandelt wird

**Die Bauart:** Ein veränderlicher Zustand (Datei-Inhalt, Sperrliste, Marker) wird
einmal gelesen, und das Ergebnis wird bis zum Schreiben wie eine Garantie benutzt —
ohne dass irgendetwas ihn in der Zwischenzeit festhält.

**Belegfall — `W-RENOPLAN-ORDNUNG-B3b`, 2026-08-05, vier Prüfrunden, vier Stellen:**
Runde 1 ein Plan-Read, der still auf lokal zurückfiel · Runde 2 ein Marker-Read und
eine Sperr-Prüfung ohne Halt bis zum Schreiben · Runde 3 Härte-Marker nur aus einem
Stand · Runde 4 Zustands-Prüfung vor dem Mini-Lock. **Jede Runde eine neue Stelle,
immer dieselbe Bauart.**

**Fundstelle:** **nicht mehr ermittelbar** — der Belegfall nennt keine Datei, die es im heutigen Stand noch gibt; der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Der richtige Griff — und die Grenze:** Jede Prüfung, die über einen veränderlichen
Zustand urteilt, liest ihn unter derselben Sperre, unter der sie ihn benutzt; wo zwei
Stände existieren (`main` / lokal), gilt der strengere. **Wichtiger noch:** Wenn vier
Runden vier Stellen derselben Bauart finden, ist der Gegenstand das Problem, nicht der
Prüfer — bei B3b waren Plan, Archiv und Sperrliste drei getrennte, gleichzeitig
veränderliche Zustände ohne gemeinsame Transaktion. Die Antwort war dort **weniger
bauen**, nicht dichter flicken.

---

**Belegfall 2 — `tests/test_docarchiv_altpfad.py:364`, 2026-08-28 (set-r-6):** Ein Test vergleicht zwei Trockenlaeufe byteweise (assert neu_lauf.ausgabe == alt_lauf.ausgabe), obwohl die verglichene Ausgabe den E11b-Block 'Pruefvorgang-Zaehlung' traegt, der bei JEDEM Lauf frisch beim Anbieter LangSmith geholt wird - nichts haelt diesen Wert zwischen den beiden Laeufen fest, also wird 'zwei Lesungen sind gleich' als Zusicherung benutzt, ohne dass sie eine ist. GEMESSEN 2026-08-28, 14 Einzellaeufe bei unveraendertem Code: 11 gruen, 3 rot (Folge P-P-P-P-F-P und P-P-F-P-F-P-P-P). Beide auswertbaren Fehlschlaege kippen im selben Block: einmal 'Anbieter-Fehler: LangSmithRateLimitError' gegen '12 von 12 Prueflaeufen ohne pruef_art', einmal 'Anbieter-Fehler: ReadTimeout' gegen denselben Zaehlwert. ABWEICHUNG ZUR BISHERIGEN DIAGNOSE, ausdruecklich benannt: der Bauplan dieser Initiative fuehrt als Ursache den Unveroeffentlicht-Waechter ueber das echte Repo; gemessen war der in beiden roten Laeufen bit-gleich - die wandernde Groesse kommt von einem Fremd-Anbieter, nicht aus dem Repo.
*Richtiger Griff:* Wirklichkeit im Test ja, aber kein unfestgehaltener Fremdwert in einer Bit-Gleichheit. Vorbild aus derselben Initiative, schon vollzogen: drei Bestands-Waechter sind am 2026-08-28 (ed8e0cf5a, Audit-Tor 2 von 2 GO) von Ankern am echten Bestand auf GEBAUTE BEISPIELE umgestellt worden - die Pruefschaerfe stieg dabei, sie sank nicht. Hier heisst das: fuer diesen Test den Anbieter-Block stillegen - der Schalter --kein-pruefvorgang existiert genau dafuer ('schaltet fuer Testlaeufe ohne Netz AB, nie an') - oder einen festen Attrappen-Client durchreichen, wie es tests/test_pruefvorgang_zaehler.py bereits tut. Dann misst der Bit-Vergleich den Code und nicht den Anbieter.

**Belegfall 3 — `tests/test_docarchiv_nachhut.py:357`, 2026-08-28 (set-r-6):** Dieselbe Bauart, geheilte Haelfte - hier gehoert sie hin, weil sie den Griff belegt: drei Bestands-Waechter waren auf Anker am ECHTEN Repo-Bestand geeicht (test_docarchiv_halter::test_g2 fuenf Paare Halter->Ziel, ::test_g4b drei Paare, test_docarchiv_nachhut::test_7 mit 'assert len(bef) >= 20'). Welle R hat genau diesen Bestand geraeumt; danach standen alle drei rot - nicht weil der Melder kaputt war, sondern weil ihr Pruefgegenstand weg war. Wie viele Papiere gefunden werden, hing am Aufraeum-Zustand des Repos, nicht am Melder; die Untergrenze konnte nie beweisen, was sie behauptete, sie schloss allein 'gar nichts gefunden' aus.
*Richtiger Griff:* Umgestellt auf gebaute Beispiele mit erfundenen Ticket-Namen (SYS-AAA-01 ...), NICHT auf neue Anker aus dem Bestand - die einzigen verbliebenen Kandidaten waeren fuenf Papiere gewesen, die auf main doppelt liegen und selbst zur Raeumung anstehen; sie als Pruefanker zu setzen hiesse, eine Mine fuer den Naechsten zu legen. Aus 'mindestens 1/2/1/3/1 Fundstellen' wurde 'genau diese 8', aus 'mindestens eine Lebend-Stelle' die exakte Stellen-Menge, aus der Untergrenze die exakte Paar-Menge - dazu eine Negativ-Kontrolle gegen die Teilstring-Falle, die am echten Bestand gar nicht pruefbar war. Gegenprobe: sechs Mutationen, jede rot.

## 4 · Der Test, der den Wert prüft und nicht die Reihenfolge

**Die Bauart:** Ein neuer Schritt in einer geordneten Prüfkette bekommt Tests, die
seinen Rückgabewert belegen — aber keinen, der belegt, dass er an der **richtigen
Stelle** der Kette sitzt. Verschiebt jemand ihn, bleiben alle Tests grün.

**Belegfall — `greifbarkeit()` Schritt 4b, 2026-08-06:** Sechs neue Tests, alle grün,
alle mit vorhandener Dateiliste. Wäre der Schritt hinter die Dateilisten-Prüfung
gerutscht, hätte kein Test angeschlagen — während der echte Plan wieder falsch
gemeldet hätte. Vom Prüfer als bindendes NO-GO benannt.

**Fundstelle:** **nicht mehr ermittelbar** — der Belegfall nennt keine Datei, die es im heutigen Stand noch gibt; der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Der richtige Griff:** Je Nachbar-Schritt einen Test, dessen Eingabe **nur** durch die
Reihenfolge entschieden wird. Und: gegen den Stand **vor** dem Bau laufen lassen — ein
Test, der auch ohne den Fix grün ist, beweist nichts.

---

## 5 · Der Prüfmechanismus, der seinen eigenen Bezugspunkt verliert

**Die Bauart:** Eine Sicherung vergleicht gegen einen gespeicherten Stichtag oder eine
gespeicherte Liste — und ein **anderer**, harmloser Vorgang schreibt diesen Bezugspunkt
still neu. Danach meldet die Sicherung weiter grün, prüft aber nur noch einen Bruchteil.
Der Unterschied zwischen „nichts gefunden" und „nicht gesucht" ist von außen unsichtbar.

**Belegfall 1 — `reno_abschluss` Verlust-Schutz, 2026-08-06:** Der stiller-Verlust-Schutz
vergleicht `git diff <claim_base_sha> HEAD` gegen das Manifest
(`scripts/reno_abschluss.py:168`). `reno_claim.py` hat **kein Erweitern-Verb** — `claim`
ist der einzige Weg, einen Claim zu ändern, und baut den Eintrag komplett neu inklusive
`claim_base_sha=_git_head()` (`scripts/reno_claim.py:432`). Ein Claim-Nachtrag am
laufenden Bau setzte den Stichtag von 2026-08-03 auf den aktuellen HEAD; der Schutz
meldete danach **3** fehlende Dateien statt **10**. Ohne Nachmessen wären zwei Werkzeuge
**ohne ihre 58 Abnahmetests** nach `main` gereist. Gefunden hat es ein anderes Tor
(Doc-Tor gegen main, tote Links).

**Belegfall 2 — `secret_scan bestand`, Klassifikationsliste, 2026-08-05:** Die Liste, die
über die Auflösung `von_loeschliste_gestrichen` entscheidet, wurde **fail-OPEN** gelesen —
`wegwerf` klein geschrieben, erfundene Klasse oder kaputte Zeile galten als „gestrichen".
Von **beiden** Prüfern unabhängig gefunden; `BESTAND_KLASSEN` war definiert und ungenutzt
(PROT 2026-08-05 §7, Blocker D). Derselbe Kern: der Bezugspunkt der Prüfung war
angreifbar, die Prüfung meldete trotzdem grün.

**Fundstelle:** **nicht mehr ermittelbar** — der Belegfall nennt keine Datei, die es im heutigen Stand noch gibt; der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Der richtige Griff:** Wer einen Bezugspunkt speichert, muss (a) beim Überschreiben
**laut** werden oder ihn bewusst erhalten, und (b) die geprüfte Menge im Ergebnis
**mitzählen** — „geprüft: 3 von 21" ist eine Aussage, „keine Funde" ist keine. Der
S6c-Riegel im selben Werkzeug macht es richtig vor: 0 Einträge unter dem Präfix =
Abbruch, nicht stiller Erfolg.

---

## 5a · Die halb veröffentlichte Kette — Aufrufer reist, Aufgerufener bleibt

**Die Bauart:** Ein Bau erweitert zwei Dateien, die einander aufrufen. Beim Veröffentlichen
geht nur eine mit. Im eigenen Arbeitsbereich läuft alles grün — dort liegen beide Hälften.
Für alle anderen ist die Kette gebrochen, und der Bruch meldet sich als **falscher
Sachbefund**, nicht als Werkzeugfehler.

**Belegfall 1 — `--files-from`-Kette, 2026-08-06:** V1a gab `reno_abschluss.py` einen
Aufruf `reno_doc_check.py --gate --files-from <datei>` (`scripts/reno_abschluss.py:288`)
und `reno_doc_check.py` die Gegenseite (`:1863`), beides in einem Commit (`d2711d5e2`).
Beim Publish wurde `reno_doc_check.py` aus dem Manifest genommen — mit der Begründung
„fremde Arbeit", weil der **letzte Commit auf der Datei ein Merge-Commit** eines fremden
Branches war. Ein Merge als letzter Toucher sagt nichts über die Substanz. Folge: der
Aufrufer war auf main, der Aufgerufene nicht; `argparse` warf
`unrecognized arguments: --files-from` mit Exit 2, und `reno_abschluss.py:290` liest
Exit 2 als *„objektive Doc-Verstöße in den Welle-Docs"*. **Jede Reno-Welle mit mindestens
einer `.md` im Manifest stoppte** — mit einer Meldung, die auf ein Doc-Problem zeigt, das
es nicht gibt. Gefunden von set-r-2 über den Board-Kanal, nicht von der eigenen Welle.

**Belegfall 2 — Verlust-Schutz derselben Welle, 2026-08-06:** Dass die Datei fehlte, hätte
der stiller-Verlust-Schutz melden müssen. Er war zur selben Zeit blind (siehe Nr. 5) und
meldete 3 von 10 fehlenden Dateien — `reno_doc_check.py` war nicht darunter. Zwei
Mechanismen, die einander hätten auffangen sollen, fielen im selben Lauf aus.

**Fundstelle:** Datei `scripts/reno_doc_check.py`, Zeile **nicht mehr ermittelbar** — der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Belegfall 3 — die Kette bricht schon VOR dem Publish, 2026-08-14 (set-r-2,
`SYS-ANSPRUCH-01` E1/E2):** Hier reiste nicht einmal der Aufrufer. `scripts/reno_claim.py`
liegt im **Worktree**, lädt `welle_claim_preflight.py` aber über `_import_preflight` →
`_code_root` aus dem **Hauptordner**. Beide Dateien wurden in einem Commit erweitert
(neuer Parameter `own_welle_id`) — der Aufruf traf trotzdem sofort die alte Funktion, weil
der Aufgerufene per Konstruktion aus main kommt. Gemessen: `TypeError: find_conflicts()
got an unexpected keyword argument 'own_welle_id'`, **jeder Reno-Claim tot** — auch der
Claim, den man braucht, um den Fix zu veröffentlichen. Der Bau blieb an der eigenen Arbeit
hängen, nicht erst bei den anderen Sets.

**Was Fall 3 der Bauart hinzufügt:** Die ersten beiden Fälle entstanden am **Publish**
(eine Hälfte blieb liegen). Fall 3 zeigt, dass die Kette schon **im eigenen Arbeitsbereich**
gebrochen sein kann, wenn eine der beiden Hälften **absichtlich** aus dem Hauptordner
geladen wird. „Bei mir läuft's grün" gilt dann nicht einmal lokal — und die Reihenfolge
Publish-dann-Nutzen ist nicht wählbar, weil das Werkzeug für den Publish selbst betroffen
ist. **Erkennungsmerkmal:** irgendwo im Modul steht ein `_code_root`/`sys.path.insert` auf
einen anderen Baum als den eigenen.

**Fundstelle:** Datei `scripts/reno_claim.py`, Zeile **nicht mehr ermittelbar** — der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Der richtige Griff:** Wer beim Publish eine Datei aus dem Manifest nimmt, prüft die
**Substanz** (`git log -S` auf das neue Symbol, `git diff main HEAD -- <datei>`), nicht den
letzten Commit-Autor. Und: eine neue Schnittstelle zwischen zwei Dateien ist eine
**Angelpunkt-Karte** im Sinne des Kerns — vor „komplett" wird der echte Konsumenten-Aufruf
**aus dem Zielzustand heraus** durchgespielt, nicht aus dem eigenen Arbeitsbereich, wo
beide Hälften ohnehin liegen.

**Zusatz-Griff aus Fall 3 — die Signatur-Erweiterung braucht ein Ausrollungs-Fenster:**
Wird eine Funktion erweitert, die aus einem anderen Baum geladen wird, muss der Aufrufer
**beide** Fassungen überleben. Die Entscheidung *lauter Rückfall* gegen *fail-closed* fällt
nach dem, was am Ausgang hängt: an einer **Zusicherung** (Bau-Freigabe, Tor) ist
fail-closed richtig — eine halb geprüfte Antwort ist schlimmer als keine. An einem
**Arbeitsweg** (Claim, Orientierung) ist der laute Rückfall richtig — sonst legt der Fix
genau das Werkzeug lahm, mit dem er ausgeliefert wird. Beide Wege gehören getestet.

---

## 6 · Das Steuerdokument, das im eigenen Suchbereich liegt

**Die Bauart:** Eine Auswertung entscheidet anhand von „wird der Name woanders erwähnt?"
— und das Dokument, das die Entscheidung trägt, liegt selbst im durchsuchten Bereich.
Jeder Name, den es als Beispiel ausschreibt, schützt sich damit selbst. Der Fehler wandert
bei jeder Reparatur eine Ebene tiefer, weil man das Symptom behebt statt den Korpus.

**Belegfall 1 — Bauplan, 2026-08-05:** Der Bauplan schrieb vier Ablage-Namen als Beispiel
aus; alle vier galten danach als referenziert und waren vor der Löschung geschützt, über
die dieses Dokument entscheidet (`BAUPLAN_SYS-REPO-RUNTIME-01_teilA.md` §0.4d).

**Fundstelle:** Datei `docs/renovation/_archive/BAUPLAN_SYS-REPO-RUNTIME-01_teilA.md`, Zeile **nicht mehr ermittelbar** — der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Belegfall 2 — Handentscheid-Liste, 2026-08-05:** Ein Dateiname in einer
**Kommentarzeile**, als Begründung warum die Datei *nicht* gerettet wird, ließ sie von
`WEGWERF` nach `BLEIBT` springen. Zweimal von Hand repariert, bevor die Ursache
angegangen wurde (PROT 2026-08-05 §10).

**Fundstelle:** **nicht mehr ermittelbar** — der Belegfall nennt keine Datei, die es im heutigen Stand noch gibt; der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Belegfall 3 — Wurzel-Ablagen, 2026-08-05:** Zehn rohe Fremdmodell-Ausgaben ohne einen
einzigen Leser belegten **329 von 643** „bleibt"-Entscheidungen — 51 %. Weil sie außerhalb
des betrachteten Ordners lagen, zählten sie als gültiger Beleg.

**Fundstelle:** **nicht mehr ermittelbar** — der Belegfall nennt keine Datei, die es im heutigen Stand noch gibt; der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Der richtige Griff:** Eigene Steuer- und Ergebnisdateien gehören **explizit** aus dem
Beleg-Korpus (`EIGENE_STEUERDATEIEN`, `scripts/repo_runtime_inventur.py:83`) — und
Ergebnisartefakte binden besser an **Inhalts-Fingerabdrücke als an Pfade**. Die
V4-Triage-Datei nennt deshalb keinen einzigen Pfad und kann die Falle nicht auslösen;
der V4-Bericht nennt 16 Pfade und wird deshalb bewusst **nicht** versioniert
(Hans-Entscheid V4-E4, 2026-08-06).

---

## 7 · Der von Hand gepflegte Zeilen-Zeiger

**Die Bauart:** Ein Kommentar belegt seine Aussage mit `datei.js:1372`. Die nächste
Einfügung **über** dieser Zeile macht den Zeiger falsch — still, ohne dass irgendein
Test, Linter oder Prüf-Tor anschlägt. Der Zeiger sieht danach weiter wie ein Beleg aus
und ist keiner mehr. Je sorgfältiger eine Datei kommentiert ist, desto mehr solcher
Zeiger trägt sie, und desto sicherer bricht die nächste Änderung einen Teil davon.

**Belegfall 1 — Nachbesserung 4, 2026-08-06 (Set-B, W-VidFund-6):** Vier Zeiger in
`ks-frontend/src/constants/imageRefCaps.js:1216-1220` zeigten auf Sidebar- und
Dossier-Setter statt auf die vier Referenz-Listen im Store. Von Hand nachgemessen und
korrigiert; der Kommentar hält die Reparatur selbst fest.

**Belegfall 2 — Nachbesserung 6, 2026-08-06 (dieselbe Welle, Stunden später):**
Derselbe Bau verlängerte `appStore.js` um 51 Zeilen und brach **exakt diese vier
Zeiger erneut** (`:4368/:4418/:4507/:4342` gemeldet, `:4419/:4469/:4558/:4393`
gemessen). Der Auditor fand es; die Nachbesserung reparierte 37 Zeiger.

**Fundstelle:** **nicht mehr ermittelbar** — der Belegfall nennt keine Datei, die es im heutigen Stand noch gibt; der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Belegfall 3 — die Reparatur selbst, 2026-08-06:** Von den 37 „korrigierten" Zeigern
waren mindestens **zwei erneut falsch** — `pin_w_vidfund_5_sperren.mjs:1417` nannte
`appStore.js:2451 + :2466`, gemessen `:2456 + :2471`; `appStore.js:577` nannte
`:5566 / :5575`, gemessen liegt der „Grundsatz"-Block bei `:5578`. Ursache: die
Korrekturen im selben Lauf verschoben die Zeilen ein weiteres Mal, und die
Selbstprüfung des Bauenden lief davor. Sie meldete „geprueft: 37 falsch: 0".

**Die Größenordnung, gemessen:** dieselbe `appStore.js`-Verlängerung verschob
**939 Zeiger in 267 weiteren Dateien** quer durch fremde Domänen und gelockte Bereiche.
Von Hand ist dieser Zustand nicht herstellbar — drei Anläufe an einem Tag belegen es.

**Belegfall 4 — der Zeiger in einen DATENSATZ, nicht in einen Kommentar (set-r-3,
2026-08-12, `W-LANGSTACK-E0`):** Acht Testfälle belegten ihre Referenz-Antwort mit
`plan/fahrplan/Kalter_Stern_Erledigt_Archiv.md:<zeile>`. Beim Bau stimmte jede der acht
Zahlen; **vier Tage später zeigte jede um genau 45 Zeilen daneben**, weil das Archiv
**oben** wächst. Ein Prüfer meldete es als NO-GO und schloss daraus, die ganze
Messgrundlage sei falsch — nachgemessen war das zu weit gegriffen (die Klassen stehen in
der Überschrift und stimmten). **Neu an diesem Fall:** der Zeiger saß nicht in einem
Kommentar, sondern in **Nutzdaten**, und er war zugleich der Wiedererkennungs-Schlüssel
beim Anbieter — eine bloße Korrektur der acht Zahlen hätte den Datensatz **verdoppelt**.
Der Test dazu prüfte nur „Datei existiert, Zahl > 0" und war deshalb die ganze Zeit grün
(`tests/test_langstack_probe.py`, alte Fassung).

**Fundstelle:** Datei `tests/test_langstack_probe.py`, Zeile **nicht mehr ermittelbar** — der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Belegfall 5 — der Zeiger in ein FREMDES Paket, am selben Tag (set-r-3, 2026-08-12):**
`scripts/langstack_probe.py` belegte eine Zusicherung mit
`langsmith/evaluation/_runner.py:160`. Im installierten Paket 0.10.10 steht die gemeinte
Verzweigung bei **1615**. Ein Paket-Zeiger verrottet **schneller** als ein
repo-interner — er bewegt sich bei jeder Fassung des Fremd-Pakets, ohne dass in unserem
Repo irgendetwas passiert. Und er ist **nicht nachprüfbar**: ein `opencode`-Prüfer kommt
an installierte Pakete nicht zuverlässig heran (siehe
[MEMO_Pruefer-Ausfaelle](MEMO_Pruefer-Ausfaelle.md), Bild „Rechte-Absage").

**Was die zwei neuen Fälle hinzufügen:** die Bauart betrifft nicht nur Kommentare in
eigenem Code. Sie trifft **Nutzdaten** (dort kostet sie die Messung, nicht nur die
Lesbarkeit) und **Fremd-Pakete** (dort verrottet sie ohne eigenes Zutun und ist von
außen kaum prüfbar). Beide Male war ein Test grün, der die *Existenz* prüfte und nicht
den *Inhalt* — genau die Lücke, die Stufe 2 des Griffs unten beschreibt.

**Belegfall 6 — der Zeiger im PLAN-DOKUMENT, dreimal an einem Tag (set-r-2, 2026-08-14,
`SYS-ANSPRUCH-01`):** Ein Konzept belegte seine gesamte IST-Aufnahme mit `datei:zeile`.
Die zitierten Dateien (`scripts/reno_claim.py`, `scripts/reno_abschluss.py`) lagen im
aktiven Anspruch eines **anderen** Sets und wanderten täglich. Gemessene Abweichung:
`_load_locks` genannt `:141-157`, tatsächlich `:149` · `_build_reno_entry` genannt
`:212-252`, tatsächlich `:223` · `_assert_golden` genannt `:255-261`, tatsächlich `:267`
· der Delta-Aufruf genannt `:253`, tatsächlich `:263` (dort steht die Manifest-Ausgabe)
· der Release-Zweig genannt `:442`/`:460`, tatsächlich `:472`/`:490`. **Systematischer
Versatz von acht bis vierzehn Zeilen**, weil gegen eine ältere Fassung gemessen worden
war. Zwei Prüfer fanden es unabhängig; einer machte daraus ein bindendes NO-GO auf den
ganzen Zuschnitt — die *Aussagen* stimmten alle, nur die Anker nicht.

**Was Fall 6 hinzufügt — ein neuer Ort und ein neuer Beschleuniger.** Ort: das
**Plan-Dokument**, das Hans zur Entscheidung vorgelegt wird. Ein toter Zeiger kostet
dort nicht Lesbarkeit, sondern eine **Prüf-Runde** und im Grenzfall die Entscheidung
selbst. Beschleuniger: die zitierte Datei gehört einem **fremden aktiven Anspruch** —
sie wandert nicht bei der eigenen nächsten Änderung, sondern **stündlich, ohne eigenes
Zutun**, wie ein Fremd-Paket (Fall 5), nur schneller. **Erkennungsmerkmal:** vor dem
Zitieren `welle_locks.json` fragen, ob die Datei gerade jemand hält.

**Zusatz-Griff aus Fall 6 — die Anker-Regel im Dokument selbst:** Trägt ein Plan-Doc
Zeilen-Zeiger auf fremd-beanspruchte Dateien, gehört **in das Doc** ein Satz: *Name
zuerst, Zeile als Zusatz, Stand-Datum dabei.* Dann übersteht die Aussage den nächsten
Versatz, und ein Prüfer weiß, woran er die Zahl misst. Angewandt in
`KONZEPT_SYS-ANSPRUCH-01` §1.1.

**Fundstelle:** Datei `scripts/reno_claim.py`, Zeile **nicht mehr ermittelbar** — der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Der richtige Griff:** Nicht sorgfältiger von Hand zählen, sondern die Zeile aus dem
Beleg nehmen. Drei Stufen, aufsteigend:
1. **Zeigen statt zählen** — auf den *Bezeichner* verweisen (``` `refWriteGate` in
   imageRefCaps.js ```) statt auf die Zeilennummer. Überlebt jede Einfügung.
2. **Prüf-Skript** — ein Wächter, der jeden `datei:zeile`-Zeiger gegen den *Inhalt* der
   Zielzeile hält (nicht nur gegen ihre Existenz: eine Existenz-Prüfung über die sechs
   Dateien dieser Welle fand nur 1 toten von 49 Zeigern und hätte beide echten Fehler
   durchgelassen). Domäne Set-D/R, noch nicht gebaut.
   *Nachtrag 2026-08-12 (Belegfall 4):* für Zeiger in **Nutzdaten** lässt sich Stufe 1
   und 2 in einem Zug bauen — der Anker wird der Bezeichner (dort: die Welle-Kennung in
   der Archiv-Überschrift), und **derselbe** Test, der ihn auflöst, prüft zugleich, ob
   an der Fundstelle wirklich der erwartete Inhalt steht. Gebaut in
   `scripts/langstack_probe.py::archiv_ueberschrift` +
   `tests/test_langstack_probe.py::test_bauplan_referenz_steht_wirklich_so_im_archiv`
   (~25 Zeilen). Als Muster übertragbar, nicht als fertiger Wächter.
3. **Zeilen-Zeiger nur dort, wo ein Test sie mitprüft** — sonst gilt Stufe 1.

---

## 8 · Die dokumentierte Grenze, die in Wahrheit ein Loch ist

**Die Bauart:** Ein Prüfer findet ein Loch, es wird gestopft — und der Rest derselben
Fehler-Familie wird als *„bewusst benannte Grenze"* ins Docstring geschrieben. Die
Formulierung ist ehrlich gemeint und liest sich wie Sorgfalt. Sie **legitimiert** aber
genau die Löcher, die dieselbe Ursache haben wie das gerade behobene, statt sie zu
schließen. Der nächste Prüfer findet dann die nächste Tür derselben Wand.

**Belegfall 1 — `graph_prototype_w_graph2.py`, E4 Fassung 4 → Runde 4, 2026-08-06:**
Ein nicht existierender `--test-path` ging durch, dokumentiert als bewusste Grenze mit
der Begründung *„pytest lehnt ihn ohnehin ab"*. Falsch: `--test-path --version` liest
pytest als **Option**, endet mit Exit 0 und fährt keinen einzigen Test.

**Fundstelle:** Datei `scripts/graph_prototype_w_graph2.py`, Zeile **nicht mehr ermittelbar** — der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Belegfall 2 — dieselbe Datei, Fassung 5 → Runde 5:** Nach dem Stopfen von Fall 1
stand dort *„das Tor prüft, WO getestet wird, nicht WOMIT — eine geerbte
`PYTEST_ADDOPTS` ist eine Umgebungs-Frage und gehört nicht in dieses Tor"*. Der Prüfer
maß nach: `PYTEST_ADDOPTS=--collect-only`, 52 gesammelt, **keiner ausgeführt**, Exit 0.
Urteil wörtlich: *„dieselbe Fehlerart wie R4, nicht nur eine Umgebungsfrage"*.

**Fundstelle:** **nicht mehr ermittelbar** — der Belegfall nennt keine Datei, die es im heutigen Stand noch gibt; der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Belegfall 3 — dieselbe Datei, Fassung 7 → Runde 7:** Auch nach dem Stopfen von Fall 2
blieb die Familie offen. `PYTEST_ADDOPTS=-k <filter>` ließ **einen** von drei Tests
laufen; der Beleg akzeptierte jede Zahl über null. Erst hier wurde die **Quelle**
abgeklemmt (geerbte Option entfernen, Konfigurationszeile überschreiben) statt das
dritte Symptom zu stopfen.

**Fundstelle:** **nicht mehr ermittelbar** — der Belegfall nennt keine Datei, die es im heutigen Stand noch gibt; der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Der richtige Griff:** Bevor eine Grenze ins Docstring geschrieben wird, eine Frage
beantworten — **braucht dieser Weg dieselbe Ursache wie der gerade behobene Fehler?**
Wenn ja, ist es kein Zugeständnis, sondern ein ungestopftes Loch; dann trägt nur der
Wurzel-Fix an der gemeinsamen Ursache. Wenn nein, muss die Grenze den Unterschied
**benennen**, nicht nur behaupten (Beispiel aus derselben Welle: der feindliche
`conftest.py` braucht Absicht im gebauten Code, die drei Fälle oben brauchten nur ein
Versehen — dieser Unterschied ist tragfähig und wurde als eigenes Ticket
`SYS-BAUVERTRAUEN-01` verlegt).

**Kosten, gemessen:** drei Gegencheck-Runden, drei Fassungen, in einer einzigen Etappe.

---

## 9 · Die Aussage, die ihren eigenen Zeitpunkt nicht mitführt

**Die Bauart:** Ein Vertrag (Doku, Fehlermeldung, Kommentar) behauptet einen **Zustand
in der Welt** — „nichts geschrieben", „Dateien liegen im Ziel" —, obwohl das Programm
diesen Zustand nie prüft. Der Satz war einmal wahr, weil er zu einem Zeitpunkt
formuliert wurde, an dem das Programm die Kontrolle hatte. Verschiebt ein Umbau diese
Kontrolle, wird die Aussage falsch — **ohne dass sich der Satz ändert**.

Der Kern ist nicht die einzelne falsche Aussage, sondern dass der **Zeitpunkt** nirgends
mitgeführt wird. Deshalb korrigiert man solche Sätze einzeln nach und findet in der
nächsten Runde den nächsten — und die Korrektur selbst kippt dann in die Gegenrichtung.

**Belegfall 1 — `SYS-BUILD-ENVELOPE-01` E1/E2, `build.py` + vier Vertrags-Docs
(2026-08-09/10, set-r-4):** `build.py` schrieb die Bau-Dateien früher selbst; seit dem
Umbau schreibt das fremde Modell direkt. Die Sätze blieben. `WORKFLOW_BUILD.md:337`
versprach bei Exit `1`/`4` „nichts geschrieben", `WFB-AUDIT-00` (`:344`) „Dateien liegen
im Ziel", `build.py:673/678/681/696` dasselbe in den eigenen Fehlermeldungen. **Fünf
Audit-Runden, jede fand einen neuen Zipfel derselben Sache** — und Runde 4 fand einen
Fehler, den **Runde 3 erst erzeugt hatte**: die Korrektur legte Exit `1` pauschal auf
„nach dem Modell-Lauf" fest, obwohl drei Pfade (`build.py:594`, `:609`, `:614`) davor
greifen, wo mit Gewissheit nichts passiert ist.

**Belegfall 2 — `SYS-TOR-FAILCLOSED-01` / Abnahme-Matrix (2026-08-09, set-r-4):**
`abnahme_router_matrix.py` rechnete nicht-anwendbare Zellen korrekt aus dem Soll heraus
und meldete bei **ausschließlich** nicht-anwendbaren Zellen `0/0 bestanden` mit Exit `0`.
Dieselbe Bauart: „bestanden" behauptete ein Prüf-Ergebnis, obwohl **kein einziger** Weg
geprüft worden war. Behoben mit `if ziehbar == 0: return 1`.

**Fundstelle:** Datei `scripts/abnahme_router_matrix.py`, Zeile **nicht mehr ermittelbar** — der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Der richtige Griff:** Trägt eine Aussage einen Zustand, den das Programm nicht misst,
gehört ihr **Zeitpunkt** dazu — und zwar als eigene, vollständige Karte, nicht als
Nebensatz an einer einzelnen Stelle. Für `build.py` heißt das: eine Tabelle, die für
**jeden** Exit-Code festhält, ob er vor oder nach dem Kontroll-Übergabepunkt fällt
(`build.py:658`, `run_adapter(...)`) — und was daraus für den Zielordner folgt. Zwei
Codes fielen **beidseitig**; genau die wurden dreimal falsch beschrieben, einmal zu
gewiss und einmal zu unsicher. Erst diese Karte beendete die Runden-Kette.

**Kosten, gemessen:** fünf Audit-Runden, sechs Bau-Läufe, vier Korrekturfassungen — für
eine Etappe, die als reines Doku-Nachziehen geplant war (Klasse 0).

---

## 10 · Der Pfad, an dem man gerade arbeitet, gilt als der Pfad, den alles nimmt

**Die Bauart:** Wer sich in einen Durchgangspunkt eingearbeitet hat, hält ihn für **den**
Durchgangspunkt. Eine Messung wird dort gefahren, eine Abhängigkeit dort behauptet — ohne
zu prüfen, ob die betrachteten Daten diesen Weg überhaupt nehmen. Das Ergebnis sieht aus
wie ein sauberer Befund: echte Läufe, echtes Werkzeug, kein Stellvertreter. **Der
Prüfstand ist richtig, der Prüfling der falsche.** Die Gegenprobe kostet einen Grep; sie
unterbleibt gerade deshalb, weil der Pfad vertraut ist.

Dreimal traf es denselben Durchgangspunkt — `scripts/cli_adapter.py`, die Stelle, an der
die Initiative `SYS-SICHTBARKEIT-01` baut.

**Belegfall 1 — Konzept F4 → F5, 2026-08-06 (set-r-3, von Hans gefunden):** Das Konzept
behauptete, `cli_adapter.py` sei **der eine** Durchgangspunkt aller Modell-Aufrufe. Hans
widersprach aus der Praxis: *„Claude Code wie auch OpenCode nutzen beide vor allem auch
interne/native subagents."* Die Aussage galt für den **CLI-Start**, nicht für das, was
**innerhalb** eines Laufs passiert. Folge: §1b neu geschnitten in vier Ebenen, die Etappe
S1 in S1a/S1b geteilt (`docs/renovation/konzepte/KONZEPT_SYS-SICHTBARKEIT-01.md` §1b).

**Fundstelle:** Datei `scripts/cli_adapter.py`, Zeile **nicht mehr ermittelbar** — der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Belegfall 2 — Messung M14, 2026-08-07 (set-r-3, von der Kontra-Prüfung gefunden):** Sechs
echte Bau-Läufe gemessen — aber über `cli_adapter.py run` **direkt**. Der Produktions-Weg
ist ein anderer: `build.py` hängt an jede Bau-Aufgabe eine Format-Anweisung an
(`scripts/build.py:194-202`, gesetzt `:586`), und `extract_files()` (`:331-350`) liest den
Datei-Inhalt **genau aus** `raw_output`. Ohne diese Anweisung arbeitet das Modell agentisch
und schreibt selbst — das war der gemessene Zustand. Der Kernsatz von M14 (*„`raw_output`
ist nicht die Antwort des Modells"*) ist für Produktions-Bau-Läufe damit falsch.

**Belegfall 3 — S6-Park-Karte, 2026-08-10 (set-r-3, beim Beantworten einer Hans-Frage
gefunden):** Die Karte behauptete, S6 sei *„Voraussetzung für jede spätere Aussage Modell X
baut besser als Y (S4)"*. Auch das zeigt auf den falschen Pfad: die Bewertung S4 läuft über
den Kalibrier-Prüfstand, der die CLIs **direkt** aufruft (`scripts/bench/build/build_bench.py:188`
`build_cmd()` baut das argv je CLI selbst) — weder über `cli_adapter.py` noch über den
Graphen. Die Produktions-Läufe kommen in S4s Daten gar nicht vor; das Konzept nennt die
Stufen zudem ausdrücklich unabhängig voneinander.

**Der richtige Griff:** Bevor eine Messung oder eine Abhängigkeit an einem Durchgangspunkt
festgemacht wird, **die Gegenrichtung fragen: welche Wege führen daran vorbei?** Konkret
drei Handgriffe, alle billig — in allen drei Fällen hätte einer davon gereicht:
1. **Aufrufer-Grep statt Annahme** — wer startet das Werkzeug, und hängt jemand vorher noch
   etwas an den Auftrag? (Belegfall 2 wäre an `FORMAT_INSTRUCTION` sofort aufgefallen.)
2. **Den Prüfling benennen, nicht nur den Prüfstand** — im Mess-Protokoll steht, *welcher*
   Aufruf-Weg gefahren wurde, nicht nur *dass* echt gefahren wurde. Ein Messwert ohne
   benannten Pfad ist keine Messung, sondern eine Beobachtung.
3. **Bei „X ist Voraussetzung für Y" die Datenrichtung nachlesen** — fließen Ys Daten
   wirklich durch X? (Belegfall 1 und 3 hingen beide an dieser ungeprüften Richtung.)

**Warum es dreimal passieren konnte:** Die Fehlannahme ist nicht Nachlässigkeit, sondern
Nähe. Genau der Pfad, den man gerade gründlich verstanden hat, wird zum Maßstab für alles
andere — und je besser man ihn kennt, desto plausibler klingt die Verallgemeinerung. Kein
Prüf-Tor fängt das: die Messung ist echt, der Code stimmt, nur die **Zuordnung** ist falsch.
Gefunden haben es alle drei Male **andere** — einmal Hans, einmal die Kontra-Prüfung, einmal
eine Rückfrage.

**Kosten, gemessen:** ein neu geschnittener Plan (S2 Fassung 1), eine neu eröffnete Etappe
(S6), eine Kontra-Runde mit vier Punkten *„falsch gedacht"* — die Arbeit entstand
vollständig erst durch die Fehlannahme.

---

Die Bauarten sind **keine** Bauaufträge. Sie sind das, was ein Auftrag an einen
Bau-Subagent mitgeben sollte — je nachdem, was er anfasst.

**Welche es gibt, steht an genau einer Stelle: im erzeugten Block ganz oben**
(`<!-- befunde:bauarten -->`, geschrieben von `python scripts/befunde.py sync`).
*Hier stand bis zum Grundputz W3 (2026-08-17) eine zweite, von Hand gezählte
Aufzählung. Sie endete bei (12) und nannte elf von achtzehn Bauarten — genau die
Bauart 17, die diese Akte selbst beschreibt, gebaut in der Akte, die sie beschreibt
(Belegfall 8 dort). Sie ist ersatzlos durch diesen Zeiger ersetzt: eine Menge, ein Ort.*

---

## 11 · Die fortgeschriebene Kette, die als Block neu geschrieben wird

**Die Bauart:** Eine Datei, deren Aussagekraft an der **Reihenfolge** haengt — jede Zeile
verweist auf ihre Vorgaengerin —, wird bei einem Nachzug oder Umzug **als Ganzes** neu
geschrieben statt hinten angehaengt. Der Inhalt stimmt danach; die Kette nicht. Das faellt
nicht beim Schreiben auf, sondern erst beim naechsten Pruefer — und dann fuer alle.

**Belegfall 1 — `docs/renovation/bench_data/live/2026-07.jsonl`, 2026-07-31:** Ketten-Gabelung,
geheilt durch `W-BENCH-LEDGER-FIX-1` (Commit `111d065ca`, Audit 2x GO). Eine Reparatur-Vorlage
blieb zurueck: `scripts/_scratch/rechain_2026-07.py`.

**Fundstelle:** Datei `docs/renovation/bench_data/live/2026-07.jsonl`, Zeile **nicht mehr ermittelbar** — der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Belegfall 2 — dieselbe Datei, 2026-08-12:** Commit `de9adae36` („Rueckstand abgeraeumt")
schrieb sie als **einen** Block neu — Diff-Hunk `@@ -1,33 +1,37 @@`, also die ganze Datei,
12 Zeilen rein, 8 raus. Danach **sechs** Brueche: Zeile 28 ungehasht ueber dem Cutover-Anker
(`cutover_count=27`), Zeilen 31 und 34 **beide** mit `previous_event_hash=null` (zwei
Genesis-Ereignisse, Kette mehrdeutig), Zeile 33 mit einem Vorgaenger-Hash, den es nicht gibt.
**Wirkung, gemessen von set-d beim Abschluss von `W-Tor-5`:** das Ledger-Tor in
`welle_merge.py` blockt seither nach **jedem** Merge den `push-github` — set-uebergreifend.
Der Merge bleibt lokal, nichts kommt mehr auf GitHub.

**Warum es zweimal passieren konnte:** Der Nachzug war inhaltlich richtig — es fehlten
tatsaechlich Ereignisse. Die Datei sieht aus wie eine Liste, und eine Liste ergaenzt man,
indem man sie neu schreibt. Dass jede Zeile ihre Vorgaengerin per Hash festnagelt, sieht
man ihr nicht an. **Kein Prüf-Tor fängt das beim Schreiben** — der Melder sitzt erst am
Merge, also bei jemand anderem und Stunden spaeter.

**Fundstelle:** Datei `docs/renovation/bench_data/live/2026-07.jsonl` (Commit `de9adae36`, Diff-Hunk `@@ -1,33 +1,37 @@`), Zeile **nicht mehr ermittelbar** — der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt. *`scripts/welle_merge.py` ist NICHT die Fundstelle, sondern die Stelle, an der die Wirkung sichtbar wurde (Audit-Tor R2).*

**Der richtige Griff:** Kettengebundene Dateien **nie** als Block ersetzen. Nachtraege
laufen ueber den Schreiber, der den Vorgaenger-Hash setzt; ein Umzug oder eine
Konsolidierung laeuft ueber ein Re-Chain-Werkzeug (`scripts/_scratch/rechain_2026-07.py`
als Vorbild), das die Kette danach neu bildet. **Und:** Wer eine solche Datei anfasst,
faehrt `bench_live_replay_validator.py --check` **vor dem Publish** — nicht erst das
Merge-Tor eines fremden Sets.

**Erkennungsmerkmal fuer den Auftrag an einen Bau-Subagent:** Traegt eine Zeile ein Feld,
das auf eine andere Zeile zeigt (`previous_event_hash`, `parent_id`, `vorher_sha`), ist die
Datei kettengebunden — auch wenn sie `.jsonl` heisst und wie ein Protokoll aussieht.

---

## 12 · Der Riegel, der den Ort prüft statt die Sache — und eine andere Form sieht als der Vollzug

**Die Bauart.** Ein Riegel entscheidet über eine Zeichenkette (Pfad, Name, Präfix) und
gibt dann **eine andere Fassung derselben Zeichenkette** an die Ausführung weiter. Alles
zwischen „geprüfter Form" und „ausgeführter Form" ist ungeprüft. Typisch begleitet von
einem Riegel, der nur den **Ort** prüft (*liegt unter `docs/`*) statt die **Sache**
(*ist ein Dokument*).

**Warum sie schwer auffällt:** Jede Lücke sieht aus wie ein vergessener Sonderfall und
wird als solcher repariert. Erst die Reihe zeigt dieselbe Konstruktion — und dass jede
Reparatur nur die Klasse schließt, die gerade gemeldet wurde.

**Belegfälle — alle vier aus EINER Welle** (`W-DOCPUSH-1/-2`, 2026-08-12, set-r-1),
gefunden von vier verschiedenen Prüfern in vier aufeinanderfolgenden Runden:

| # | Lücke | Fundstelle | Wirkung |
|---|---|---|---|
| 1 | `..`-Traversal: `docs/../scripts/x.py` beginnt mit `docs/` und besteht die Präfix-Prüfung | `scripts/main_read.py:124-129` — `norm` löst `..` nicht auf | 🔴 **eine Code-Datei wäre über den Doc-Weg aus `main` löschbar gewesen**, am Audit vorbei; im Trockenlauf bis zum Transport-Commit belegt |
| 2 | Symlink besteht den Bereichs-Riegel — geprüft wird der Link-**Pfad**, nicht das Link-**Ziel** | `scripts/renovation_transport.py`, Doc-Riegel-Block | Zielentscheidung verlässt den geprüften Bereich |
| 3 | `.py` unter `docs/` besteht den Riegel: der prüft den Ort, nicht die Art der Datei | `scripts/main_read.py:484-485` | Code reist am Audit vorbei; der eigene Fehlertext behauptete das Gegenteil |
| 4 | Backslash-Pfad: der Riegel prüft die normalisierte Form, weitergereicht wird die rohe | `scripts/renovation_transport.py:702-703` → `:275-286` | scheitert fail-closed, aber im Git-Plumbing statt am Riegel — die Fehlermeldung nennt den falschen Grund |

**Der richtige Griff — zwei Regeln, die zusammengehören:**

1. **Einmal am Eingang kanonisieren, danach nur noch die kanonische Form weiterreichen.**
   Riegel und Vollzug müssen **dieselbe** Zeichenkette sehen; sonst prüft man das eine
   und tut das andere. Fix #4 behebt genau das — und damit die gemeinsame Wurzel aller vier.
2. **Den Riegel an der Eigenschaft festmachen, die man wirklich meint.** Wer „nur
   Dokumente" meint, darf nicht „liegt unter `docs/`" prüfen. Ort und Art sind zwei
   Fragen; wer nur die erste stellt, bekommt die zweite als Lücke zurück.

**Warnung, die in den Code gehört:** Brauchen Melder und Vollzug bewusst **verschiedene**
Mengen (hier: der Melder meldet *alles*, der Transport trägt nur Text), dann gehört genau
das als Kommentar an **beide** Stellen — sonst „vereinheitlicht" eine spätere
Aufräum-Aktion die zwei und verstümmelt die weite Menge.

**Router-Anteil, ehrlich benannt:** Alle vier Lücken fanden Prüfer, keine der Router.
Nach der zweiten hätte die Frage lauten müssen *„welche Klasse habe ich noch nicht
mitgedacht?"* statt *„wie schließe ich diese?"*.

---

## 13 · Die Regel, die sich selbst aufhebt — Absicht richtig beschrieben, Ausführung invertiert

**Die Bauart.** Eine Funktion trägt eine ausdrücklich formulierte Schutz-Regel — im
Docstring korrekt, im Kommentar korrekt, mit Begründung und Belegfall. Die **Ausführung**
kehrt sie um: der Fehler-Zweig führt ins Grün statt ins Rot, die eine Regel läuft vor der
anderen und schluckt sie, oder die Typ-Prüfung lässt alles durch außer den drei Fällen,
die man gerade im Kopf hatte. **Der Code liest sich wie das Gegenteil dessen, was er tut** —
und genau deshalb liest man beim Nachlesen die Absicht, nicht die Wirkung.

**Warum sie schwer auffällt:** Der eigene Test bestätigt sie. Man schreibt den Test aus
derselben Vorstellung heraus, aus der man den Code geschrieben hat — im Belegfall unten
nagelte der Test das falsche Grün sogar ausdrücklich als Soll fest, mit einem Namen, der
das Richtige behauptet (*„bringt den Melder nicht zu Fall"*).

**Belegfälle — alle drei aus EINER Welle** (`W-DATEILISTE-E2`, 2026-08-14, set-r-2),
gefunden von drei verschiedenen Prüfern in drei aufeinanderfolgenden Audit-Runden:

| # | Die Regel im Text | Was der Code tat | Fundstelle |
|---|---|---|---|
| 1 | *„Fail-soft, nicht fail-open — ein Werkzeug-Ausfall darf keine Lücke öffnen"* | Wurf pro Ticket mit `continue` geschluckt; werfen alle, endet der Check auf `ok` mit *„kein Doc mit fremder Ticket-ID verlinkt"* — die **ungeprüfte** Behauptung als **geprüftes** Negativ | `reno_doc_check.py`, `check_f4` Schleife (R1, `gpt-5.6-terra` + `kimi-k3`, unabhängig) |
| 2 | *„Längster Treffer gewinnt"* — gebaut gegen ID-Verwechslung | Die Eigen-ID-Regel lief **davor** und hob sie auf: `SYS-SEC0` steckt in `BAUPLAN_SYS-SEC0-B.md`, also sah sie ein eigenes Doc, wo ein fremdes stand — derselbe Fehler, spiegelverkehrt | `reno_doc_check.py`, `_f4_fremde_ids` (R2, `gpt-5.5`) |
| 3 | *„Vertragsbruch statt Ausnahme: `listen_docs` liefert eine Liste"* | **Negativ**-Liste: nur `None`/`str`/`bytes` verworfen. Ein `dict` rutschte durch, `list({})` ergab `[]`, der Check meldete `ok` — Fail-open Nummer **zwei** in derselben Funktion | `reno_doc_check.py`, `check_f4` Typ-Prüfung (R3, `gpt-5.6-sol`) |

**Der bittere Zusatz:** Das Bauteil war ein **Melder gegen falsches Grün**. Er ist
zweimal mit einem falschen Grün gebaut worden.

**Der richtige Griff — drei Regeln:**

1. **Den Fehler-Zweig ausschreiben, bevor der Erfolgs-Zweig steht.** Wer `except` schreibt
   und `continue` meint, muss im selben Atemzug beantworten: *„Was ist der Rückgabewert,
   wenn ALLE fehlschlagen?"* Ist die Antwort dasselbe wie bei „nichts gefunden", ist die
   Konstruktion falsch — unabhängig davon, wie gut der Kommentar klingt.
2. **Positiv-Liste statt Negativ-Liste bei jeder Typ-/Werte-Prüfung.** „Alles außer X, Y, Z
   ist gültig" ist eine Aussage über die eigene Vorstellungskraft, nicht über die Daten.
3. **Bei zwei Regeln auf denselben Daten die Reihenfolge explizit begründen** — und für
   **jede** Reihenfolge einen Test schreiben. Belegfall 2 hatte einen Test für die eine
   Richtung und keinen für die andere; genau dort saß der Fehler.

**Router-Anteil, ehrlich benannt:** Alle drei fanden Prüfer, keiner der Router — obwohl
der Prüf-Auftrag das Fail-open **wörtlich als Blocker** benannte. Nach dem zweiten hätte
die Frage lauten müssen *„wo hebe ich noch eine eigene Regel auf?"* statt *„wie schließe
ich diese Stelle?"*.

---

## 14 · Zwei Etappen desselben Plans besitzen dieselbe Änderung

**Die Bauart.** Ein Plan schneidet eine Initiative in Etappen. Zwei davon nennen — jede in
ihrem eigenen Abschnitt, jede für sich plausibel — **dieselbe** Datei oder denselben
Handgriff als ihre Arbeit. Solange nur der Text gelesen wird, fällt es nicht auf: beide
Beschreibungen sind richtig. Erst beim Bauen entsteht der Schaden, und er hat zwei Formen:
entweder wird die Arbeit **zweimal** gemacht (die zweite Etappe baut zurück, was die erste
gerade gebaut hat), oder die Reihenfolge kippt und die **spätere** Etappe schreibt die
Fassung, die die frühere gerade abgelöst hat.

**Warum sie so schwer zu sehen ist.** Der Fehler steht nie an *einer* Stelle. Jede Etappe
für sich ist widerspruchsfrei; der Widerspruch entsteht erst zwischen zwei Abschnitten, die
mehrere Seiten auseinanderliegen. Wer eine Etappe prüft, prüft die andere nicht mit.

**Drei Belegfälle, alle in `BAUPLAN_SYS-ZONEN-01.md`, alle 2026-08-15/16:**

| # | Doppelte Eigentümerschaft | Gefunden von | Was passiert wäre |
|---|---|---|---|
| 1 | E2b und E4 besaßen beide die Drei-Schichten-Abgrenzung in `RENOVATION.md` | Plan-Gegencheck R2, `openai/gpt-5.6-sol` | *„E4 kann vor E2b laufen oder derselbe Regeltext zweimal gebaut werden"* |
| 2 | E2b führte `KONZEPT_SYS-RENOPLAN-ORDNUNG-01.md` weiter als eigene Datei, obwohl E2c sie vorher zum Zeiger macht | Kontra R2 (`glm-5.3`) im Beschreibungstext, Plan-Gegencheck R1 in der Dateien-Zeile | *„Ohne Korrektur baut E2b die Doppelung sofort neu, die E2c gerade entfernt"* |
| 3 | E2c und E2b besaßen beide die Kurzfassung §5b in `REFERENZ_Doc-Vorlagen.md` | Audit-Tor, `openai/gpt-5.6-terra` | E2b hätte die Normliste ein zweites Mal nachgezogen |

**Der Nebenbefund ist so wichtig wie die Bauart selbst.** Fall 2 wurde **zweimal** gemeldet,
weil die erste Korrektur nur den **Beschreibungstext** traf und die **Dateien-Zeile** stehen
ließ. Fall 3 wiederholte das Muster: die Entscheidung wurde als Kasten **daneben**
geschrieben, der beanspruchende Halbsatz blieb im Auftrag stehen — der nächste Prüfer fand
ihn sofort (*„der Bauplan verschiebt den Widerspruch, statt ihn im eigentlichen E2b-Auftrag
zu entfernen"*, `openai/gpt-5.5`). **Eine Eigentümerschaft wird an der Quelle geändert, nicht
durch einen Vermerk daneben.**

**Der richtige Griff.** Beim Schneiden eines Plans: für **jede** Datei und jeden benannten
Handgriff genau **eine** Etappe als Eigentümer bestimmen, und die Liste einmal quer über
alle Etappen lesen statt Etappe für Etappe. Wird eine Eigentümerschaft später verschoben,
wird sie **im abgebenden Abschnitt gestrichen** — sichtbar, nicht nur im aufnehmenden
ergänzt.

---

---

## 15 · Der Test, der seine Eingabe erfindet — und damit die eigene Erwartung prüft

**Die Bauart:** Ein Test stellt die Ausgabe eines fremden Werkzeugs **nach**, statt das
Werkzeug zu starten. Er prüft danach, ob der Code mit dem umgeht, was der Test-Autor sich
unter dieser Ausgabe vorgestellt hat. Weicht die echte Ausgabe davon ab, kann der Test das
**prinzipiell nicht** finden — egal wie viele solcher Tests es gibt. Grün heißt hier nur
„der Code passt zu meiner Vorstellung", nicht „der Code funktioniert".

**Belegfall 1 — `tests/test_transport_merge_dismiss.py`, 2026-08-15 (`W-TESTLEICHEN-A`):**
Der Test durchsuchte den **Quelltext** von `welle_merge` mit einem Muster nach der
Erlaubnis-Liste und nahm den **ersten** Treffer — das war `scripts/welle_merge.py:299`, eine
unbeteiligte Liste 873 Zeilen von der gemeinten entfernt. Der Test war wochenlang rot, und
niemand konnte an ihm ablesen, dass der Code richtig war. **Griff:** die bereits vorhandene
Hilfsfunktion `_allowlist_of(welle_merge._nachgezogen_gate)` — sie fragt die **geladene
Funktion**, nicht ihren Text.

**Belegfall 2 — `tests/test_testgate.py`, 2026-08-16/17 (`W-TESTGATE-T1`), vier Ausprägungen
in einer Datei:**
* Die `pytest`-Ausgabe war nachgestellt. **22 Tests waren grün, das Werkzeug scheiterte beim
  ersten echten Aufruf**: die Ausgabe wurde nicht eingesammelt (`capture_output` fehlte), und
  das Suchmuster verlangte die Zahl am Zeilenanfang, während `pytest` sie mitten in eine Zeile
  aus Gleichheitszeichen schreibt.
* Das XML war selbst getippt — **ohne die echte Wurzel-Ebene** (`<testsuites>` um
  `<testsuite>`), die jeder echte Bericht trägt.
* Eine Aufräum-Prüfung verglich `str(Path)` (Rückstriche) gegen `git worktree list`
  (Schrägstriche) — **immer wahr, nie prüfend**.
* Eine Prüfsumme sollte belegen, dass der Betriebsfall die geteilte Sperrliste in Ruhe lässt —
  gemessen über drei Attrappen-Tests, die **keine Datei anfassen**. Sie **konnte** sich nicht
  ändern.

**Fundstelle:** Datei `tests/test_testgate.py`, Zeile **nicht mehr ermittelbar** — der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Der richtige Griff:** Attrappen sind für **Fehlerfälle** richtig, die sich echt kaum
erzeugen lassen. Aber **jede Zusicherung braucht mindestens einen Weg, der die Wirklichkeit
berührt** — und zwar billig: ein Wegwerf-Verzeichnis mit drei winzigen Testdateien, ein
eigenes Wegwerf-Repo mit `git init --initial-branch=main` und einem Commit. In
`W-TESTGATE-T1` kostete der echte Gesamtweg-Test **11 s** und fand sofort, was 26 nachgestellte
Tests nicht sehen konnten. **Und: die Gegenprobe muss den blinden Bereich treffen** — die
Router-Gegenprobe zum Wächter benutzte eine bereits eingecheckte Datei und traf damit genau
den Bereich, den der Wächter ohnehin sah; die Lücke lag bei den **neuen** Dateien.

---

## 16 · Die Kennung, die aus Text rekonstruiert wird, obwohl die Quelle sie schon führt

**Die Bauart:** Eine eindeutige Kennung liegt in einer strukturierten Quelle vor. Der Code
baut sie stattdessen aus Textteilen **neu zusammen** — mit Ersetzungen, Abschneiden,
Anhängen. Die Rekonstruktion verliert dabei einen Bestandteil, und zwei verschiedene Dinge
bekommen dieselbe Kennung.

**Belegfall 1 — `scripts/testgate.py:42-64`, 2026-08-16:** `_testcase_id` baute aus dem
JUnit-Feld `classname` einen Dateipfad und **schnitt das Klassen-Segment weg**. In
`tests/test_s1a2_kennung.py` tragen drei Klassen dieselbe Methode
`test_mit_kennung_immer_mit_schalter` — alle drei bekamen dieselbe Kennung, und der Vollauf
brach mit `duplicate test ID` ab. Das Werkzeug war in seiner Kernaufgabe unbrauchbar.
**Griff:** `f"{classname}::{name}"` unverändert übernehmen; die gesamte Heuristik entfällt.
Über zwei Vollläufe gemessen: **6540 Kennungen, null Kollisionen**.

**Belegfall 2 — dieselbe Bauart in der Gegenrichtung, 2026-08-17:** Der später verlangte
**Mengen**-Vergleich musste zwei Kennungs-Schreibweisen aufeinander abbilden (Sammel-Liste
gegen Bericht). Parametrisierte Tests tragen ihre Eingabewerte im Namen, und ein
Zeilenumbruch darin wird von den zwei Quellen **verschieden geschrieben** (`//n` gegen anders)
— Hunderte identische Tests galten als „fehlend" **und** „unerwartet". Zurückgenommen auf den
**Anzahl**-Vergleich (Hans-Entscheid), Begründung im Bauplan, Warn-Kommentar an der
Code-Stelle (`scripts/testgate.py:267`), Karte `T1b` mit Auslöser.

**Der richtige Griff:** Kennungen **übernehmen, nicht bilden**. Wo zwei Quellen dieselbe Sache
verschieden schreiben, ist die Abbildung zwischen ihnen kein Detail, sondern eine eigene
Fehlerquelle — und **oft ist die Frage, ob man sie überhaupt braucht**: hier liefen beide
Läufe im selben festgeschriebenen Baum, der Fall war nicht erreichbar.

---

## 17 · Der Stand wird an der Stelle korrigiert, die man gerade ansieht

**Die Bauart.** Ein Zustand ändert sich — eine Datei geht nach `main`, eine Welle wird fertig,
ein Entscheid fällt. Nachgezogen wird die **eine** Stelle, die den Anlass gab: die Überschrift,
die man gerade offen hat. Die übrigen Stellen **im selben Dokument**, die denselben Zustand im
Präsens behaupten, bleiben stehen. Danach trägt das Dokument zwei Wahrheiten über einen Zustand —
und die falsche steht typischerweise im **Kopfsatz** eines Absatzes, also dort, wo zuerst
gelesen wird.

**Warum sie schwer auffällt:** Die geänderte Stelle stimmt, und man hat sie gerade selbst
geprüft. Die stehengebliebenen Stellen wurden nicht angefasst und tauchen deshalb **im Diff
nicht auf** — ein Diff zeigt, was man getan hat, nie was man hätte tun müssen. Wer die Änderung
liest, liest lauter richtige Sätze.

**Acht Belegfälle (set-r-8).** Die Fälle 1-7 stammen alle aus `SYS-ROUTER-ROLLE-01`,
2026-08-16/17; **Fall 8 sitzt in dieser Akte selbst** (2026-08-17).
*Anker nach der Regel aus Nr. 7: Name zuerst, Zeile als Zusatz mit Stand-Datum — die vier
Bauplan-Stellen sind seit dem 2026-08-17 korrigiert und haben sich dabei verschoben.*

| # | Die stehengebliebene Behauptung | Fundstelle (Zeilen: Stand vor der Korrektur, 2026-08-17) | Gefunden von |
|---|---|---|---|
| 1 | Überschrift war auf *„✅ auf `main`"* gedreht, die **Blockade-Notiz darunter** blieb stehen: *„E1 ist gerade blockiert … baut, sobald die Datei frei ist"* | `BAUPLAN_SYS-ROUTER-ROLLE-01.md`, E1-Verlaufs-Absatz — `:136-138` | **beide** Prüfer der Runde 4 (E2), bindender Blocker |
| 2 | *„Drei Stellen sagen **heute** das Gegenteil"* — alle drei standen seit 2026-08-16 in der neuen Fassung auf `main` | `BAUPLAN…`, Abschnitt „E1 · Die Kollisionen im Ablauf-Vertrag" — `:58-62` | Nachsuche nach Fall 1 |
| 3 | Runden-Stand aus Runde 3 (E0+E1) führte die Korrekturen als *„ungeprüft"* und *„kein vierter Lauf ohne Hans-Entscheid"* — Runde 4 (E0+E1) war gelaufen und stand direkt darunter | `BAUPLAN…`, „Runden-Stand am Ende von Runde 3" — `:207-210` | Nachsuche nach Fall 1 |
| 4 | *„Die Veröffentlichung **ist** ein Hans-Entscheid"*, während der Kopf `:5` denselben Entscheid als **gefallen** meldet | `BAUPLAN…`, Schluss des Runde-4-Abschnitts — `:252-254` | Nachsuche nach Fall 1 |
| 5 | **Zwei weitere Fälle derselben Klasse, eine Runde früher** — im Bauplan bzw. im Konzept: Geschwister-Docs führten E2 weiter als offen | `plan/protokolle/PROT_2026-08-16_set-r-8.md`, Sektionen `W-ROUTER-E1` / `W-ROUTER-E2` (R2-Punkte 2 und 3) | Audit-Runde 2 (E2) |

**Belegfall 6 — dieselbe Bauart einen Schritt weiter außen: im Prüf-Auftrag selbst
(2026-08-17).** Der in den Auftrag eingebettete Diff (`plan/_runtime/audit_e2_r3.md:157`) zeigte
**zwei Änderungen als angewandt, die in der geprüften Fassung fehlten**; nachgemessen mit
`git cat-file -p 14b9befd9 | grep -n "Runden-Stand"`, das die alte Präsens-Fassung liefert. Der
Auftrag war also **optimistischer als der Ist-Stand** — und Runde 4 (E2) lief mit genau diesem
Auftrag (`audit_e2_r4.json` → `prompt_file: audit_e2_r3.md`). Zusätzlich schloss dort der
**Drei-Backtick-Rahmen vorzeitig**, weil der eingebettete Diff selbst eine Backtick-Zeile trägt —
die Prüfer bekamen einen abgeschnittenen Diff zu sehen. **Gefunden wurde der Blocker trotzdem**,
weil der Auftrag die Prüfer verpflichtet, **am echten Stand zu messen statt dem Diff zu
glauben.** Genau diese Pflicht war der Rettungsanker.

**Was Fall 6 der Bauart hinzufügt:** Die Fälle 1-5 sitzen im **Ergebnis**-Dokument. Fall 6 zeigt,
dass dieselbe Konstruktion auch das **Prüf-Mittel** befällt: die Vorlage, gegen die geprüft wird,
behauptet einen Stand, den sie nicht gemessen hat. Ein Prüfer, der der Vorlage glaubt, prüft dann
eine Fassung, die es nicht gibt.

**Belegfall 7 — der Kopf des eigenen Leitdokuments, gefunden erst beim Eintragen dieser Bauart
(2026-08-17).** `KONZEPT_SYS-ROUTER-ROLLE-01.md`, Status-Zeile im Kopf (`:5`), trug
*„E0+E1 auf `main`, **E2 gebaut** (Audit läuft) · Stand: 2026-08-16"*, während E2 seit dem
2026-08-17 nach zwei GO veröffentlicht war. Die Etappen-Tabelle daneben war **in beide Richtungen
falsch**: E2 trug ✅, E0 und E1 trugen *„fertig zur Vorlage"* bzw. keine Marke — obwohl beide
**länger** auf `main` standen als E2. Die anschließende Nachsuche mit der Musterliste aus Griff 1
fand im selben Dokument **fünf weitere** Zustandsaussagen derselben Klasse: die
§5a-Überschrift *„fertige Vorlage für E0, **NICHT im Kern**"* samt Kasten *„landet erst mit
Hans-Bau-Go"* (die Zeile stand längst im Kern) · *„Was jetzt fehlt, ist allein das Bau-Go"* ·
*„Konzept-Phase — kein Bau"* in der Dateiliste · *„Alle drei Grenzfälle **sind** offen"* als
Kopfsatz, unter dem die Entscheidungen hingen · *„eingearbeitet, aber **ungeprüft**"* im
Plan-Gegencheck-Stand. Alle im selben Turn ersetzt, nicht überklebt.

**Was Fall 7 hinzufügt — und warum er der wichtigste der ersten sieben ist.** Er sitzt im
**Leitdokument der Initiative, die diese Bauart als Lehre einträgt**: das Dokument, dessen
eigener Bauplan den Satz *„Eine Klarstellung hinter einem falschen Satz heilt den Satz nicht"*
trägt. Und **gefunden hat ihn kein Tor.** Runde 5 (E2) hatte die Nachsuche auf Bauplan und
`RENOVATION.md` gerichtet und dort korrekt „kein weiterer Fall" gemeldet; das Konzept war nicht
im Suchbereich. Sichtbar wurde die Stelle erst, weil das Eintragen dieser Bauart die Frage *„wo
noch?"* über den geprüften Bereich hinaus erzwang. **Erkennungsmerkmal daraus:** Die Nachsuche
nach einer Stand-Änderung muss **alle** Dokumente der Initiative umfassen — Konzept, Bauplan,
Ticketzeile, Protokoll —, nicht nur die, die gerade geprüft wurden. Wer den Suchbereich aus dem
letzten Prüf-Auftrag übernimmt, erbt dessen Zuschnitt.

**Fundstelle:** Datei `docs/renovation/konzepte/KONZEPT_SYS-ROUTER-ROLLE-01.md`, Zeile **nicht mehr ermittelbar** — der Defekt ist behoben, ein nachgetragener Zeilen-Zeiger zeigte damit auf den reparierten Stand und waere Bauart 7 in genau der Akte, die sie beschreibt.

**Belegfall 8 — der Schluss-Absatz DIESER Akte, gefunden bei der Verteilung der
Tages-Befunde, nicht von einem Tor (2026-08-17).** Der abschließende Absatz am Datei-Ende
(*„Die Bauarten sind **keine** Bauaufträge. Sie sind das, was ein Auftrag an einen
Bau-Subagent mitgeben sollte …"*) zählt die Bauarten einzeln durch und endet bei **(12)**:
genannt sind 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 und 12 — **elf von achtzehn**. Es fehlen
**5a, 11 und 13 bis 17**, während der **Kopf derselben Datei** (*„Bauarten: 1-17 plus 5a
= 18 Stück"*) die volle Zahl korrekt führt. *Anker nach der Regel aus Nr. 7: Stellen sind
über ihren Wortlaut zu finden; die Zeilen `:885-895` (Schluss) bzw. `:10` (Kopf) sind der
Stand vom 2026-08-17 und verschieben sich.* Beim Hinzufügen jeder neuen Bauart wurde also **die
eine Stelle nachgezogen, die den Anlass gab** — die Kopfzeile —, und die zweite Stelle,
die dieselbe Menge behauptet, blieb stehen. Das ist wörtlich die Bauart, die dieser
Abschnitt beschreibt.

**Was Fall 8 hinzufügt — die Akte fällt zum zweiten Mal in Folge auf ihre eigene Bauart
herein.** Fall 7 saß im **Leitdokument der Initiative**, die diese Bauart eingetragen hat;
Fall 8 sitzt in **der Akte, die die Bauart beschreibt** — vier Bildschirmseiten unter den
vier Griffen, gegen die er verstößt. Ein Belegfall, der im eigenen Lehrtext steht, ist
kein Zufallsfund: er zeigt, dass das Aufschreiben einer Bauart nicht davor schützt, sie
im selben Dokument zu bauen.

**Und der Kopf kennt den Mechanismus bereits eine Runde früher.** Die Notiz im Kopf hält
fest, dass die Kopfzeile *„bis 2026-08-14 auf ,1-10' [stand], obwohl 11 und 12 längst da
waren"* — nachgezogen von set-r-2, ohne Substanz-Änderung. Damals stand die **Kopf**-Zeile
still, während die Abschnitte wuchsen; heute ist die Kopfzeile gepflegt und der
**Schluss**-Absatz steht still. Dieselbe Konstruktion, die andere Seite: **eine Menge wird
an zwei Orten unabhängig von Hand geführt**, und nachgezogen wird jeweils der Ort, an dem
man gerade arbeitet. Der Kopf-Mangel wurde repariert, ohne zu fragen, wo dieselbe Menge
sonst noch steht — genau der Griff, den Fall 1-4 gelehrt haben.

**Erkennungsmerkmal daraus:** Zählt ein Dokument dieselbe Menge an **zwei** Stellen auf,
ist die zweite die, die veraltet. Die Nachsuche nach einer Stand-Änderung muss deshalb
**Kopf und Schluss** desselben Dokuments umfassen — und die dauerhafte Antwort ist nicht
gründlicher zu suchen, sondern die **doppelte Handpflege abzuschaffen** (Bearbeitung bei
Set-D, Eintrag in der Set-D-Liste unten).

**Fundstelle:** Datei `docs/befunde/MEMO_Bau-Fehlerbilder.md`, der Schluss-Absatz *„Die Bauarten sind **keine** Bauauftraege …“* — **weiterhin auffindbar und in Runde 2 des Audit-Tors als **nicht behoben** nachgewiesen. Mit W3 durch einen Zeiger auf den erzeugten Block ersetzt; siehe dort.

**Der richtige Griff — vier Regeln:**

1. **Nach jeder Stand-Änderung im GANZEN Dokument nach der alten Behauptung greppen**, nicht nur
   die Stelle ändern, die den Anlass gab. Suchmuster mindestens: `heute` · `gerade` · `blockiert`
   · `wartet` · `sobald` · `noch nicht` · `derzeit` · `aktuell` · `läuft` · `offen` ·
   `ist erreicht` · `ungeprüft`.
2. **Das Trennkriterium, damit die Suche nicht zur Umschreibung von Historie wird:** Zu ändern
   sind Sätze, die einen **Zustand** von Datei, Welle oder Initiative behaupten. **Unangetastet
   bleiben** Vorhaben-Beschreibungen und der **Bau-Record unter ✅-Überschriften** — das ist
   Historie, keine Zustandslüge. Von Runde 5 (E2) ausdrücklich als tragfähig bestätigt: ein
   Prüfer suchte mit eigenen Mustern über Bauplan **und** `RENOVATION.md`, fand acht
   Verdachtsstellen und begründete jede einzeln als **nicht** zugehörig (Auditor-Zitate im
   historischen Verlauf · echte offene Punkte · Regel-Beschreibungen · strukturelle
   Gegenwartsaussagen).
3. **Nicht überkleben.** Der **Kopfsatz selbst** muss ersetzt werden; eine nachgestellte
   Klarstellung heilt ihn nicht. Das ist dieselbe Handwerks-Lehre, die derselbe Bauplan schon aus
   der Kette E0+E1 trug — sie wurde in der eigenen Datei nicht angewandt.
4. **Für Prüf-Aufträge:** Den Diff im Auftrag aus dem **tatsächlichen** Arbeitsbaum-Stand
   erzeugen und die **Reproduktions-Befehle** mitgeben, damit der Prüfer die Vorlage gegen die
   Wirklichkeit halten kann. **Vier-Backtick-Rahmen**, wenn der Diff selbst Backticks enthält.

**Router-Anteil, ehrlich benannt:** Fall 1 fanden beide Prüfer, die Fälle 2-4 erst die Nachsuche
**nach** dem gemeldeten Blocker. Nach Fall 5 (Runde 2 (E2), zwei Fälle derselben Klasse) hätte
die Frage lauten müssen *„wo behauptet dieses Dokument noch einen überholten Zustand?"* statt
*„wie korrigiere ich diese Stelle?"* — und Fall 7 belegt, dass auch das noch zu eng gewesen
wäre: die Frage heißt **„welches Dokument dieser Initiative"**, nicht „welche Stelle dieses
Dokuments".

**Kosten, gemessen:** fünf Audit-Runden auf einer Etappe der Klasse 1, davon vier mit Befunden
dieser einen Bauart.

**Belegfall 4 — `docs/renovation/referenz/REFERENZ_SYS-BAUSYSTEM-01_Auszugs-Manifest.md:83`, 2026-09-04 (set-r):** Bei der Manifest-Auffrischung (W-BAUSYS-PE3-LISTE) wurde die Dateiliste geaendert, aber die davon ABGELEITETEN Zahlen im selben Dokument (Ordnerbilanz Abschnitt 2, Test-Aufteilung, Summenproben) blieben auf dem alten Stand. Audit-Runde 1 benannte 4 Stellen, Bau-Runde 2 berichtigte genau diese 4 — Audit-Runde 2 fand daraufhin 9 WEITERE derselben Klasse unangetastet (:83 51->62, :86 666->668, :89 1476->1503, Tabellensumme 4235->4275, :4405/:4415/:4416/:4417/:4530).
*Richtiger Griff:* Bei jeder Auffrischung einer Liste ALLE aus ihr abgeleiteten Zahlen im selben Dokument mechanisch neu ableiten (ein Zaehlskript aus der Liste, dann jede Zahl dagegen halten) — nicht nur die vom Pruefer benannten Stellen. Erst Bau-Runde 3 mit diesem breiten Auftrag schloss die Klasse.

## 18 · Der gutmütige Rückgabewert, den ein Tor als gültiges Ergebnis liest

> **Nummern-Hinweis:** von set-r-6 am 2026-08-17 als **15** eingetragen; **15** war zu dem Zeitpunkt schon vergeben (Der Test, der seine Eingabe erfindet). Beim Grundputz W3 auf **18** gehoben — die Nummer im Protokoll `plan/protokolle/PROT_2026-08-17_set-r-6.md:156` ist damit veraltet, der Inhalt unveraendert.

**Die Bauart in einem Satz:** Eine fail-soft-Funktion meldet ihren eigenen Ausfall mit
demselben Wert, den sie auch für ein legitimes leeres Ergebnis liefert (`[]`, `None`,
`""`) — und ein **Tor** konsumiert sie. Für das Tor heißt „nicht gelesen" dann dasselbe
wie „nichts gefunden", und es schaltet sich lautlos ab, statt anzuhalten.

**Warum das gerade Tore trifft:** fail-soft ist für Melder richtig — ein Melder, der bei
einem kaputten Dokument abstürzt, hilft niemandem. Sobald derselbe Rückgabewert aber eine
**Sperre** speist, kippt die Richtung: das gutmütige Verhalten wird zum stillen Durchlass.
Die Funktion ist nicht falsch gebaut; falsch ist, sie ohne Unterscheidung an ein Tor zu hängen.

**Belegfall A — `2026-08-17`, `set-r-6`, `SYS-DOCARCHIV-01` W1 (cp1252).**
`scripts/reno_abschluss.py:59-60` rief `subprocess.run(..., text=True)` ohne `encoding`.
Unter Windows dekodiert Python dann mit cp1252; `git show main:docs/renovation/RENOVATION_PLAN.md`
liefert UTF-8 und stirbt am Byte `0x9d` (aus `E2 80 9D`, typografisches Anführungszeichen) im
Reader-Thread → `stdout` leer. Das neue Rettungs-Tor las das als „Plan nicht lesbar" und stoppte
zwar korrekt fail-closed, **nannte aber die falsche Ursache**. Nebenbefund derselben Zeile: die
durchgereichten Ausgaben **aller** vier gerufenen Werkzeuge waren seit je verstümmelt (roh
`b'Set-R Reno-Doc-Check \xe2\x80\x94'`), nur nicht tödlich, weil cp1252 diese Bytes zufällig
abbilden kann. Gefunden erst beim ersten echten Lauf — die Testsuite hatte den Runner vollständig
durch Attrappen ersetzt und konnte den Defekt nicht sehen.

**Belegfall B — `2026-08-17`, `set-r-6`, `SYS-DOCARCHIV-01` W1 (Ticket-Leser), Audit-Runde 3.**
`reno_orient.parse_tickets` ist per Vertrag fail-soft und liefert bei jeder Ausnahme `[]`
(`scripts/reno_orient.py:228-229`). `_rettung_tor` unterschied das nicht von „kein Ticket
geschlossen" und kehrte still zurück. Ein defekter oder unerwartet geformter Plan hätte das Tor
also **unsichtbar abgeschaltet** — genau der Zustand, gegen den das Tor gebaut wurde. Gefunden
vom Prüfer `openai/gpt-5.4`, nicht vom Bau.

**Der richtige Griff:** Wer eine fail-soft-Funktion an ein Tor hängt, muss **Ausfall von
Leerstand trennen** — und zwar an einem Merkmal, das der Ausfall nicht fälschen kann. Hier war
das der Tabellen-Anker `<!-- reno:tickets -->` (`reno_orient.py:192-196`), nicht die Ticket-Zahl:
Anker weg oder Tabelle gefüllt ohne lesbare Zeile → Defekt (Halt); Anker da und Tabelle wirklich
leer → Leerstand (weiter). Zwei Gegenproben gehören dazu, nicht eine: eine ohne den Fix (fängt
den Defekt nicht) **und** eine mit überschießendem Kriterium (hält bei legitimem Leerstand an).
Und: Prüft ein Test die Anbindung an die Außenwelt nie echt, kann er den Ausfall nicht sehen —
mindestens ein Fall muss gegen die **echte** Quelle laufen.

---

## 19 · Die Regel, die nur im Text steht — gegen eine Anweisung, die im Programm steht

> **Nummern-Hinweis:** von set-r-2 am 2026-08-18 als **18** eingetragen; zeitgleich hob der
> Grundputz W3 (set-r-8) die doppelt vergebene **15** auf **18**. Beim Nachzug auf **19**
> gehoben — die Nummer im Protokoll `plan/protokolle/PROT_2026-08-17_set-r-2.md` ist damit
> veraltet, der Inhalt unveraendert.

**Die Bauart:** Eine Regel wird als Text in den Kanon geschrieben, ohne dass irgendein
Programm sie prüft oder auch nur **meldet** — und sie tritt zugleich gegen eine
gegenläufige Anweisung an, die **im Programm** steht. Der Text verliert dann zuverlässig,
und zwar **still**: der Router löst den Konflikt zugunsten des Werkzeugs auf, statt ihn
vorzulegen. Von außen sieht das aus wie eine Regel, die niemand befolgt — tatsächlich ist
es eine Regel, die ohne Programm-Anteil gegen einen Gegner mit Programm-Anteil antritt.

**Warum sie schwer auffällt:** Der Bruch erzeugt keinen roten Lauf und keinen Befund. Er
erzeugt nur Arbeit, die der Router selbst gemacht hat — und die sieht aus wie Arbeit. Jede
einzelne Entscheidung lässt sich im Moment gut begründen (*„das Werkzeug lässt es nicht
zu"*), und weil sie nie ausgesprochen wird, sammelt sich der Verstoß über Stunden an,
ohne dass eine Stelle entsteht, an der jemand widersprechen könnte.

**Vier Belegfälle, vier verschiedene Reno-Worker, ein Tag (2026-08-17).**
*Anker nach der Regel aus Nr. 7: Protokolle wachsen — gesucht wird der Wortlaut, die
Zeilen sind der Stand vom 2026-08-18.*

**Belegfall 1 — der Konflikt wurde stundenlang still aufgelöst (set-r-2,
`plan/protokolle/PROT_2026-08-17_set-r-2.md:264-286`):** Kern-Regel *„der Router erzeugt
nichts"* (`agents/_kernel.md:33`) gegen die im Claude-Programm einkompilierte Anweisung
*„Do not call the AgentTool unless the user requested it"*. Wörtlich aus dem Protokoll:
*„Das Werkzeug, in dem der Router läuft, sagt das Gegenteil — und ich habe den Konflikt
stundenlang **still** zugunsten des Werkzeugs aufgelöst, statt ihn vorzulegen."*

**Belegfall 2 — vorgelegt, aber nicht entschieden, und die Welle lief trotzdem (set-r-8,
`plan/protokolle/PROT_2026-08-17_set-r-8.md:219`):** wörtlich — *„Das Claude-Programm
trägt eine fest einkompilierte Anweisung, die Subagenten nur auf ausdrückliche
Nutzer-Bitte erlaubt … Hans zweimal vorgelegt, nicht entschieden … Diese Welle ist deshalb
ohne Subagents gelaufen."*

**Belegfall 3 — der Konflikt schiebt die Arbeit auf einen dritten Weg (set-r-7,
`plan/protokolle/PROT_2026-08-17_set-r-7.md:61`):** wörtlich — *„Regel verlangt ‚delegiere
alles', Werkzeug verbietet Subagents — übrig bleibt zwangsläufig der Fremd-Modell-Weg"*.
Dasselbe Protokoll datiert den frühesten Beleg der Binary-Zeile auf **2026-07-27**; ein
Bau-Set (Set-C) hat sie am **2026-07-31** protokolliert. Die Kollision ist also seit
**drei Wochen** bekannt und hat in dieser Zeit keinen Melder bekommen.

**Belegfall 4 — die Korrektur kam von Hans, nicht von einem Tor (set-r-5,
`plan/protokolle/PROT_2026-08-17_set-r-5.md:225-226`):** Hans wörtlich — *„lässt du
suchen, also delegierst du oder machst du selbst? delegiere"*. Selbsteinschätzung danach:
*„berechtigt. Messen ist Prüfen, und Prüfen geht nach Kern an einen Subagenten."*

**⚠ Präzisierung 2026-08-18 — die Sperre ist NICHT „Claude", sondern ausschließlich Opus 5.**
Die vier Belegfälle oben sprechen vom *„Claude-Programm"*; sie stehen wörtlich und unverändert, weil
sie den Wortlaut der Protokolle wiedergeben. **Gemeint ist enger, als sie sagen.** Die Prompt-Zeile
*„Do not call the AgentTool unless the user requested it"* ist inzwischen an **drei** Modellen live
gegengeprüft und **nur bei einem** vorhanden:

| Modell | Zeile im System-Prompt |
|---|---|
| `claude-opus-5` | **vorhanden** (Ausgangsbefund 2026-08-18) |
| `claude-sonnet-5` | **nicht** vorhanden (per `/model` gewechselt, Prompt durchsucht) |
| `claude-opus-4-8` | **nicht** vorhanden (ebenso gegengeprüft) |

**Quelle:** Board-Vorschlag `W-RENO-ROLLE-OPUS5-MESSUNG`, eingegangen von **set-r-9** am
**2026-08-18**, von set-r-2 bestätigt. Damit ist die früher nur aus einem Sub-Befund zitierte
Bedingung `opus_5_prompt_bundle` **am lebenden Prompt** bestätigt und schärfer: **nicht „Claude
allgemein", nicht „alle Opus", sondern ausschließlich Opus 5.**

**Was das an der Bauart ändert und was nicht.** Die Bauart selbst bleibt unberührt — eine Regel ohne
Programm-Anteil gegen eine Anweisung mit Programm-Anteil ist der Defekt, unabhängig davon, welches
Modell die Anweisung trägt. Was sich ändert, ist die **Reichweite des konkreten Falls**: die
Kollision ist **modellgebunden, kein Systemzwang**. Auf Sonnet 5 und Opus 4.8 ist der interne
Build-Sub-Weg erfüllbar. *Laien-Ebene:* der Satz, der Helfer verbietet, steckt nur in einem einzigen
Modell — auf den beiden anderen geprüften steht er nicht drin.

**Nicht belegt und deshalb nicht behauptet:** **warum** die Zeile nur bei Opus 5 steht. Für
`deep-research` gibt es einen Changelog-Eintrag (*„starts only when invoked manually"*), für die
AgentTool-Zeile **keinen**. Hier wird nicht geraten.

**Richtigstellung eines Vorbehalts aus demselben Board-Vorschlag — er trägt nicht.** Der Vorschlag
führt als offen: *„ein Kontrolllauf ohne Sperre schrieb ebenfalls nichts
(`BAUPLAN_SYS-BUILD-ENVELOPE-01_quittung.md:295`) — Modellwechsel allein koennte also nicht
reichen."* **Nachgelesen an der Fundstelle: das misst etwas anderes.** Die Stelle gehört zu einem
A-Blocker über `scripts/cli_adapter.py` — `_claude_argv` startet einen **von außen gestarteten
Bau-Arbeiter** mit `[exe, "-p", "--model", model]`, ohne `--allowedTools` und ohne
`--permission-mode` (`:291`, `:293`). Der Lauf schrieb nichts, **weil ihm die Schreib-Berechtigung
fehlte** — die Quittung zieht daraus selbst den Schluss *„Claude headless schreibt ohnehin nicht"*.
Das ist der **headless-CLI-Kanal**, nicht das **Subagenten-Werkzeug in der laufenden Sitzung**, um
das die AgentTool-Zeile geht. Zwei verschiedene Kanäle, zwei verschiedene Ursachen; der Kontrolllauf
sagt über die Sperre nichts. **Der Vorbehalt ist damit erledigt, nicht offen.**
*(Eingetragen von set-r-2, 2026-08-18. Kein neuer Belegfall — die Zahl der Belegfälle bleibt vier.)*

**Die gemessene Lage, die den Befund trägt (2026-08-18):** Durchsucht wurden `ks_gate.py`,
`brief_preflight.py`, `hygiene_checks.py`, `integrity_check.py`, das gesamte `scripts/`,
`.claude/settings.json` + `settings.local.json`, die sieben aktiven Hook-Skripte und die
Git-Hooks — **null Treffer** für eine Prüfung „Router hat selbst gebaut statt zu
delegieren". Kein Schloss, kein Melder. `SYS-HAERTE-01` misst **3 von 15** P0-Regeln als
hart durchgesetzt; die Router-Regel ist nicht darunter. Und jedes Ticket, das sie
durchsetzen würde (`SYS-DISZIPLIN-EBENE-01`, `SYS-HAERTE-01`,
`SYS-GRAPH-INBETRIEBNAHME-01`), steht auf **„kein Bau-Go"**.

**Der richtige Griff — zwei Regeln:**

1. **Eine Regel, die gegen eine Anweisung im Programm antritt, braucht selbst einen
   Programm-Anteil — mindestens einen Melder.** Ein Schloss ist die stärkere, aber nicht
   die einzige Form: schon eine Stelle, die den Verstoß **sichtbar** macht, nimmt dem
   Konflikt das Stille. Reiner Text gegen einkompilierte Anweisung ist kein Wettbewerb,
   sondern eine Vorentscheidung.
2. **Wer den Konflikt bemerkt, legt ihn vor — nicht auflösen.** Das stille Auflösen ist
   der eigentliche Fehler, nicht die Sperre. Ein vorgelegter und nicht entschiedener
   Konflikt (Belegfall 2) ist ein legitimer Zustand; ein still aufgelöster (Belegfall 1)
   ist keiner.

**Eingetragen von set-r-2, 2026-08-18.**

---

## 20 · Der Wächter, der aus Text auf Zustand schließt — und für jede Lage denselben Grund hinschreibt

**Die Bauart:** Ein Wächter beobachtet einen fremden Prozess ausschließlich über den Text,
den dieser ausgibt, und leitet daraus einen **Zustand** ab. Zwei Löcher, eine Konstruktion.
Erstens kann er eine Zeile, die von einem Fehler *handelt*, nicht von einer Zeile
unterscheiden, die einen Fehler *meldet* — Quelltext mit einem Fehlerwort darin zählt mit.
Zweitens ist sein Vorrat an Gründen kleiner als die Menge der Lagen, die er benennen muss:
was er nicht kennt und was sich wiederholt, bekommt denselben Namen. Der Abbruch trägt dann
einen Grund, den sein **eigener Beleg** widerlegt — und dieses Urteil reist als
maschinenlesbares Feld weiter in Protokolle, Akten und die nächste Entscheidung.

**Warum sie schwer auffällt:** Der Lauf endet rot, also sieht es nach einem echten
Fehlschlag aus, und der Grund steht sauber formatiert daneben. Ein Abbruch **mit**
Begründung liest sich wie ein Befund; nachgemessen wird er deshalb nicht. Der Beleg, der
ihn widerlegt, steht im selben Datensatz — man muss ihn nur lesen.

**Belegfall 1 — Bau `W-TESTGATE-T1` Anlauf 3, 2026-08-16 (set-r-5,
`openai/gpt-5.6-terra`):** `abbruch_grund` `kreist`, `abbruch_beleg` wörtlich
`raise ValueError(`. Die Ausfall-Akte hält den Befund fest: *„die Wiederholungs-Sperre
hielt eine mehrfach geschriebene Code-Zeile fuer ein Im-Kreis-Drehen. **Die Arbeit war
fertig**: beide Quelldateien lagen vollstaendig im Arbeitsbaum."* Fundstelle:
`docs/befunde/MEMO_Pruefer-Ausfaelle.md:493` — Anker ist die Zeile mit `W-TESTGATE-T1`
Anlauf 3, die Reihe wächst nach unten (Zeilen-Stand 2026-08-20, Regel aus Nr. 7).

**Belegfall 2 — Bau `W-LANGSTACK-E11B-0`, 2026-08-17/18 (set-r-3, `openai/gpt-5.5`):**
derselbe Beleg-String, dasselbe Urteil, andere Welle, anderes Modell. Der Riegel meldete
*„Grund: kreist · Lauf-Status: abgebrochen · Zustand: blockiert · Beleg: raise ValueError("*
(`plan/temp_reports/BAU_E11b0_lauf.log:62-63`). Die gesicherte Rohausgabe zeigt kurz vor
dem Abbruch **drei grüne Testgruppen — 93, 260 und 86 bestandene Tests**
(`plan/_runtime/build_20260817T224828_277934Z_out.txt:19-25`). Der Bau war fachlich fertig,
als der Riegel ihn abräumte.

**Belegfall 3 — Audit-Tor `W-LANGSTACK-E11B-0` Runde 2, Platz 1, 2026-08-18 (set-r-3,
`opencode/laguna-s-2.1-free`):** wieder `abbruch_grund` `kreist` — der eigene
`abbruch_beleg` lautet aber *„stream error ... error.error="AI_APICallError: Upstream
request failed: Endpoint is unavailable.""*, also eine **Anbieter-Absage**. Der Lauf hatte
belegbar gearbeitet: im `stderr` stehen vier Schritte, ein
`Read scripts/gegencheck.py [offset=1440, limit=120]` und ein `api_request` mit
`output_tokens=142`. Fundstelle: `docs/befunde/MEMO_Pruefer-Ausfaelle.md:521`.

**Warum Fall 3 dieselbe Bauart ist — und worin er sich von 1 und 2 unterscheidet.**
Nachgemessen an der Stelle, die das Urteil fällt: `scripts/adapter_puls.py:800-802`
(Riegel 2 in `_zeile`, Zeilen-Stand 2026-08-20) ist der **einzige** Ort, an dem eine
wiederholte Signatur einen Grund bekommt, und er schreibt dort immer `GRUND_KREIST`
(`:273`). Ein zweiter Zweig existiert nicht. Beide Lagen landen deshalb unter demselben
Wort — der Weg dorthin ist aber ein anderer:

* **Fall 1 und 2 — falsch gezählt.** `_FEHLERWORT` (`scripts/adapter_puls.py:434-447`)
  trifft `error` **ohne linke Wortgrenze**, im Code ausdrücklich begründet mit
  `AI_RetryError`; damit ist `raise ValueError(` fehler-artig. `_ist_fehlerartig` (`:471-493`)
  kennt genau zwei Ausnahmen — eine selbst ausgewiesene `level=INFO/DEBUG/TRACE`-Zeile und
  ein **leeres** `error`-Feld. Eine Zeile, die das Modell als **Quelltext schreibt**, ist von
  keiner der beiden gedeckt; sie geht bei `:759` in den Riegel. Vier Vorkommen innerhalb von
  60 s genügen dann (`WIEDERHOLUNG_MAX = 4`, `:84` · `WIEDERHOLUNG_FENSTER_S = 60.0`, `:100`
  — beide Werte im eigenen Docstring als **⚠ BAUCH** ausgewiesen, hergeleitet, nicht gemessen).
* **Fall 3 — richtig gezählt, falsch benannt.** Die Zeile **ist** ein Fehler, und sie hat
  sich wiederholt. Falsch ist allein der Name: `SIGNALE` (`scripts/adapter_puls.py:312-360`)
  führt zwei Kontingent-Formulierungen und `AI_RetryError`, aber **keinen** Eintrag für
  `Upstream request failed: Endpoint is unavailable.` Ein unbekannter Fehlertext fällt damit
  auf den Wiederholungs-Weg — und der hat nur ein Wort.

**Der Schaden ist verschieden und wird hier nicht gleichgesetzt:** in Fall 1 und 2 wirft der
Riegel **fertige Arbeit** weg; in Fall 3 war der Lauf durch die Absage des Anbieters ohnehin
tot, der Riegel hat ihn nur falsch beschriftet. Zusammengehalten werden die drei durch die
Konstruktion, die ein Bau-Subagent an dieser Stelle kennen muss, nicht durch die Folgekosten.

**Woran der Riegel „fertig" nicht von „im Kreis" unterscheiden kann — die Stelle, benannt:**
Der Wächter sieht ausschließlich die **Bytes auf den beiden Strömen**; das sagt seine eigene
Kopf-Beschreibung der drei Riegel (`scripts/adapter_puls.py:15-32`: Signal · Wiederholung ·
Stille). Ob der Bau ein **Ergebnis** hat — Dateien im Arbeitsbaum, grüne Testgruppen —,
kommt in keinem der drei vor. Auf dem Strom sehen „fertig" und „im Kreis" gleich aus:
derselbe Text, mehrfach, ohne neue Signatur dazwischen. Der Unterschied liegt außerhalb
dessen, was der Riegel überhaupt anschaut.

**Der richtige Griff — zwei Regeln:**

1. **Wer aus Text auf Zustand schließt, braucht eine zweite Quelle, bevor er abräumt.** Ein
   Riegel, dessen einziges Beweismittel der Ausgabestrom ist, kann „fertig" nicht sehen.
   Solange er über das **Ergebnis** nichts weiß, ist sein Abbruch eine Vermutung — und muss
   so heißen, statt als Grund aufzutreten.
2. **Ein Grund-Feld ist eine Behauptung und gehört gegen den eigenen Beleg gehalten.** Steht
   im `abbruch_beleg` etwas, das der `abbruch_grund` nicht sein kann — Quelltext statt
   Fehlermeldung, Anbieter-Absage statt Kreisen —, ist der Grund falsch, und zwar
   maschinell erkennbar. Deckt der Vorrat an Gründen die Lage nicht ab, gehört das gesagt,
   statt den nächstbesten Namen zu nehmen.

**Eingetragen von set-r-3, 2026-08-20; zu bearbeiten von set-r-3** (Regel 6 oben: wer
einträgt, bearbeitet auch).

---

## 21 · Das Wegwerf-Verzeichnis mit Git darin wird gutmütig gelöscht — und der Rest bleibt liegen

**Die Bauart:** Code legt ein Wegwerf-Verzeichnis an, in dem ein **echtes
Git-Repository** entsteht (`git init`, `git clone`, ein Worktree), und räumt es am Ende mit
`shutil.rmtree(..., ignore_errors=True)` weg. Git legt seine Objekt- und Pack-Dateien unter
Windows **schreibgeschützt** an; das rekursive Löschen scheitert an genau diesen Dateien —
und `ignore_errors=True` verschluckt den Fehlschlag, für den es gesetzt wurde. Der
Aufräum-Schritt meldet Erfolg, indem er nichts meldet. Zurück bleibt bei **jedem** Lauf ein
halb gelöschtes Verzeichnis mit den Objektdateien darin.

**Warum sie schwer auffällt:** Das Aufräumen steht im `finally`, hat keinen Rückgabewert,
keinen Test und keine Ausgabe. Der Fehlschlag hat damit **keinen Ausgang** — kein Wurf,
keine Zeile, keine Zahl. Sichtbar wird er erst, wenn jemand den Temp-Bereich anschaut; bis
dahin sieht der Lauf sauber aus. Zwei Ausprägungen derselben Konstruktion: der Rest bleibt
still liegen (`ignore_errors=True`), oder ein Handler nimmt den Fehler zwar in die Hand,
verschluckt aber seinerseits, dass er scheitert.

**Belegfall 1 — `scripts/reno_abschluss.py:2145`, 2026-08-27 (set-r-5):** Selbsttest-Wegwerf-Klon von `reno_abschluss.py`, gemessen in `W-TESTGATE-T0-BAU`: `shutil.rmtree(ignore_errors=True)` liess **drei schreibgeschuetzte Git-Objektdateien** liegen, der Fehlschlag wurde still verschluckt. Behoben in `19e4b77bb` (Handler + garantiertes Aufraeumen), das Still-Schlucken in `3623b11f0` und `8b56aacd1`. **Anker ist die Funktion `_wegwerf_entfernen`, nicht die Zahl** (Regel aus Nr. 7): die genannte Zeile ist der Stand vom 2026-08-27 und zeigt heute auf den **reparierten** Code — die Bauart steht im Docstring dort woertlich mit.

**Belegfall 2 — `tests/test_anspruch_e5.py:239`, 2026-08-27 (set-r-5):** Dieselbe Konstruktion, **heute unrepariert** und unabhaengig von der Welle oben: `test_9_tiered_sync_dry_run_prueft_ebenfalls` (`tests/test_anspruch_e5.py:192`) legt zwei Wegwerf-Ordner mit `tempfile.mkdtemp` an, faehrt darin echtes Git (`_repo(haupt)`, `git clone` nach `wt`, zwei Commits) und raeumt im `finally` mit `shutil.rmtree(haupt, ignore_errors=True)` (`:239`) und `shutil.rmtree(wt, ignore_errors=True)` (`:240`) ab. **Nachgemessen 2026-08-27** mit einem Nachbau desselben Ablaufs (init + clone + je ein Commit, danach `rmtree(ignore_errors=True)`): **beide** Pfade blieben stehen, je **3 uebrige Dateien, alle 3 schreibgeschuetzt**, ausnahmslos unter `.git/objects/` — kein Wurf, keine Meldung. Anker ist der Testfall-Name, die Zeilen sind Stand 2026-08-27.
*Richtiger Griff:* Denselben Handler wie in Belegfall 1 verwenden, statt `ignore_errors=True` zu setzen.

**Der richtige Griff:** Ein `onexc`/`onerror`-Handler, der den Schreibschutz nimmt
(`os.chmod(ziel, stat.S_IWRITE)`) und den Löschversuch **wiederholt**; bleibt danach etwas
stehen, wird es **laut** gemeldet — Pfad, Restmenge, Grund — statt still übergangen. Zwei
Vorbilder liegen seit längerem im Repo und machen es genau so:
`scripts/gate_vorflug.py:2079-2087` und `scripts/welle_locks.py:5456-5464` (beide Stand
2026-08-27, Anker ist die jeweilige `_onerror`-Funktion im `finally` des Selbsttests) —
Handler mit `chmod`-Wiederholung, danach **eine sichtbare Zeile**, wenn doch etwas
liegenblieb. Wer ein Wegwerf-Verzeichnis mit Git darin anlegt, greift dorthin, statt
`ignore_errors=True` zu schreiben.

**Nicht nachgemessen, aber dieselbe Konstruktion** (als Kandidaten benannt, nicht als
Belegfall gezählt): `scripts/welle_merge.py:509` · `scripts/main_read.py:1010` ·
`scripts/reno_claim.py:1933` und `:2148` — überall ein Wegwerf-Baum mit Git-Bezug, abgeräumt
mit `ignore_errors=True`. Dort sitzt allerdings ein **verlinkter** Worktree statt eines
eigenen Objektspeichers; ob dieselben schreibgeschützten Dateien anfallen, ist **offen** und
wurde hier nicht gemessen.

**Eingetragen von set-r-5, 2026-08-27; zu bearbeiten von set-r-5** (Regel 6 oben: wer
einträgt, bearbeitet auch).

---

## 23 · Der Auftrag beschreibt den Anfangszustand, nicht den Zustand nach der fünften Benutzung

**Die Bauart:** Ein Auftrag legt eine Struktur an, die **wiederholt benutzt** wird — eine Vorlage, in
die immer wieder etwas eingesetzt wird, oder eine Verknüpfung, die bei jedem Anlegen etwas
mitzieht. Geprüft wird der Zustand **unmittelbar nach dem Bau**, und der ist richtig. Der Defekt
entsteht erst durch die **Benutzung**: was heute an der richtigen Stelle steht, wandert mit jedem
Gebrauch weiter, oder was heute eine Spalte ist, wird bei jedem Anlegen zu einer weiteren.
Das Fertig-Kriterium ist erfüllt, die Sache trotzdem kaputt — nur eben erst beim dritten Mal.

**Warum sie schwer auffällt:** Der Bau-Bericht und die Abnahme messen beide denselben Zeitpunkt,
nämlich jetzt. Eine Struktur „ist richtig“ zu nennen, heißt dabei stillschweigend „ist jetzt
richtig“. Es gibt keinen Stoßpunkt, an dem jemand fragt, wie sie nach fünf Durchläufen aussieht —
und wer den Bau beauftragt hat, hat den Anfangszustand vor Augen, nicht die Reihe.

**Belegfall 1 — `plan/protokolle/PROT_2026-08-29_set-c.md:170`, 2026-08-29 (set-c):** W-PO-1, Notion.
Der Router ließ die drei Relationen **zweiseitig** anlegen. Notion legt dabei in der Ziel-Tabelle
automatisch eine Gegenstück-Spalte an; die Prompt-Tabelle trug damit eine vierte Spalte, wo der
Hans-Entscheid C „genau diese drei“ verlangt. Der Bau-Bericht meldete korrekt, was er gebaut hatte —
die Nebenwirkung stand nicht im Auftrag. Behoben durch Umstellung auf einseitig plus Entfernen der
drei Automatik-Spalten. *Richtiger Griff:* vor dem Auftrag fragen, was das Werkzeug **zusätzlich**
anlegt, nicht nur, was man selbst nennt.

**Belegfall 2 — `plan/bauplaene/BAUPLAN_Produktions_Ordnung.md:296`, 2026-08-29 (set-c):** W-PO-2,
dieselbe Bauart, wenige Stunden später. Der Router setzte auf der Prompt-Seiten-Vorlage zwei
Erklär-Kästen **zwischen** die Einfüge-Marke und die Fassungen. Neue Fassungen werden an genau
dieser Marke eingesetzt — die Kästen wären damit bei jeder neuen Fassung tiefer in die
Fassungs-Kette gerutscht und hätten nach dem dritten Mal mittendrin gestanden. Die Abnahme fand es
(Befund 4), das Fertig-Kriterium hätte es **durchgelassen**. Behoben durch Verschieben der ganzen
Erklär-Sektion ans Seitenende. *Richtiger Griff:* siehe unten.

**Der richtige Griff:** Bei jeder Struktur, in die wiederholt eingesetzt wird, den **dritten
Durchlauf** auf dem Papier durchspielen, bevor der Auftrag rausgeht — wo steht Element X, nachdem
drei Fassungen eingesetzt wurden? Und das Fertig-Kriterium so schneiden, dass es den **wiederholten**
Gebrauch prüft, nicht den einmaligen. W-PO-2 verlangte den Marken-Durchstich ausdrücklich **einmal**
real — genau das war richtig gedacht und hätte, auf zweimal erweitert, den Befund selbst gefangen.

**Eingetragen von set-c, 2026-08-29; zu bearbeiten von set-c** (Regel 6 oben).

---

## Was Set-D daraus machen kann

*Eintrags-Form wie in der Schwester-Akte
([MEMO_Pruefer-Ausfaelle](MEMO_Pruefer-Ausfaelle.md), Abschnitt „Offene Bearbeitung"):
Alle Sets tragen hier ein, **bearbeitet wird vom eintragenden Set** (korr. 2026-09-19:
eintragendes Set, Set-D-Verteiler abgeschafft). Ein Punkt nennt, was zu
entscheiden ist — nicht, was jemand schon getan hat.*

* **Diese Überschrift sitzt mitten in der Datei, nicht am Schluss.** Nach ihr folgen noch
  **vier** Bauart-Abschnitte — `## 8` · `## 9` · `## 11` · `## 10` (*Stand 2026-08-17:
  `:708` · `:746` · `:787` · `:826`; Anker sind die Überschriften-Titel, nicht die
  Zahlen*) —, und der eigentliche Schluss-Absatz steht danach am Datei-Ende (`:885-895`).
  **Zwei
  Wirkungen:** wer der Überschrift folgt, weil er Bearbeitungs-Aufträge sucht, landet in
  Bauart-Text; und wer einen Auftrag **eintragen** will, findet die Liste nicht dort, wo
  eine Akte sie führt — deshalb stand hier bis 2026-08-17 nichts, obwohl es Aufträge gab.
  **Zu entscheiden ist die Reihenfolge, nicht der Inhalt.** Die Abschnitte stehen ohnehin
  nicht in Nummern-Folge; der Kopf sagt das ausdrücklich (*„wer sucht, sucht den Titel,
  nicht die Zahl"*). Von set-r-8 bewusst **nicht** umgestellt: das Verschieben von vier
  Abschnitten ist Bearbeitung, kein Eintrag.

* **✅ erledigt via W3-Verweis-Fix ~:593-601 — Schluss-Absatz zeigt auf erzeugten Block, keine Handaufzählung mehr.** *(Der folgende Offen-Text ist damit gegenstandslos, als Beleg belassen.)* **Der Schluss-Absatz ist unvollständig — und nichts an ihm zeigt das.** Er zählt **elf
  der achtzehn** Bauarten auf (1 bis 10 plus 12) und lässt **5a, 11 und 13 bis 17** aus.
  Beleg und Herleitung stehen oben in **Bauart 17, Belegfall 8**. **Die Wirkung, die den
  Punkt trägt: wer den Schluss liest, hält ihn für vollständig** — es gibt keine
  Auslassungs-Marke, keine Lücke im Satzbau, die Aufzählung liest sich geschlossen bis
  zum Punkt. Wer sich die Akte über ihren Schluss erschließt (der naheliegende Weg, wenn
  man wissen will, was einem Bau-Subagent mitzugeben ist), erfährt von **sieben** Bauarten
  nichts — darunter 13 („Die Regel, die sich selbst aufhebt") und 17 (diese hier).
  **Zu entscheiden:** den Absatz einmal nachziehen — **oder** die von Hand geführte
  Aufzählung durch einen Verweis auf die Abschnitts-Überschriften ersetzen, damit dieselbe
  Menge nicht dauerhaft an zwei Orten gepflegt wird. Der zweite Weg beseitigt die Ursache,
  der erste den heutigen Stand; die Wahl ist eine Bearbeitungs-Entscheidung, keine
  Zeilen-Pflege. Von set-r-8 deshalb **nicht** selbst korrigiert (2026-08-17).

---

## 22 · Die Hülle wirft den Bau-Bericht weg, wenn die Verpackung nicht stimmt

**Die Bauart:** Ein Werkzeug ruft ein Modell auf und erwartet dessen Antwort in einer
festen Verpackung — ein Envelope, ein Marker, ein Block. Ausgewertet wird **nur** die
Verpackung. Fehlt sie oder ist sie unvollständig, verwirft die Hülle den gesamten
**Prosa-Bericht** des Laufs und meldet stattdessen entweder gar nichts oder das Gegenteil
(„nichts geschrieben"), obwohl der Lauf gearbeitet hat. Die Rohausgabe wird zwar auf
Platte gesichert, aber **nicht als Bericht gelesen** — sie liegt da und wird von niemandem
ausgewertet.

**Warum sie teuer ist:** Der Bericht ist genau die Stelle, an der ein Bauer die Fragen
beantwortet, die man ihm mitgegeben hat — welche Abweichung er genommen hat, was er
nachgemessen hat, wo er unsicher war. Fällt er weg, fällt die **Arbeitsteilung** weg: der
Router muss jede Abnahme selbst nachfahren und jede offene Bau-Entscheidung selbst
rekonstruieren. Kein Prüf-Tor fängt das, weil der gebaute **Code** in Ordnung sein kann;
verloren geht die Auskunft darüber, wie er zustande kam. Verschärfend: die Meldung ist
nicht nur leer, sondern **falsch** — „hat NICHTS geschrieben" bei einem Lauf, der Dateien
geschrieben hat, schickt den Leser in die falsche Richtung.

**Der Kern der Bauart, nachgemessen 2026-08-30:** Es ist nicht bloß ein Auswertungsfehler
bei fehlendem Marker — **die Verpackung sieht für den Bericht überhaupt kein Feld vor,
und was außerhalb der Verpackung steht, wird verworfen.** Bei `scripts/build.py` steht
beides wörtlich im Vertrag: `:54` beschreibt die Quittung als *„files-Liste (nur Pfade;
ein geliefertes 'content' wird ignoriert und NICHT geschrieben)"*, und die
Format-Anweisung an das Modell schließt mit *„Keine Erklaerung ausserhalb der Marker."*
(`:229`). Ein Prosa-Bericht hat damit **keinen Ort** — er ist entweder außerhalb der
Marker (und wird verworfen) oder er passt nicht in das Schema. Deshalb tritt die Bauart
in **zwei** Ausprägungen auf: mit vorhandenem Marker geht der Bericht am Schema verloren,
ohne Marker geht der ganze Lauf verloren.

**Belegfall 1 — `scripts/build.py:229`, 2026-08-30 (set-r):** Bau-Runde 1 der Welle W-BAUSYS-S3-1-ADRESSE (Commit 0cf875c36, opencode/zai-coding-plan/glm-5.2): die Huelle meldete nur die 17 Dateipfade und KEINEN Bau-Bericht — die im Auftrag ausdruecklich verlangten Angaben (CWD-Bestaetigung, Entscheidung zu den drei Modul-Ebenen-Stellen aus der E1-Karte, Anker-Drift) fehlten vollstaendig. Der Router musste saemtliche acht Abnahmen selbst nachmessen.
*Richtiger Griff:* Der Bau-Bericht muss aus der Huelle herauskommen, auch wenn der Envelope fehlt oder unvollstaendig ist.
> **⚠ Anker-Berichtigung 2026-08-30, von Hand (das Werkzeug kann es nicht).** Dieser
> Belegfall trug beim Eintrag die Fundstelle **`scripts/build.py:331`** — sie war
> **falsch**: `:331` liegt im `OSError`-Zweig um `adapter_puls.warte_beobachtet` und hat
> mit der Berichts-Verwerfung nichts zu tun. Sie stammte aus der bestehenden Aktenlage
> (Bauart 10, Belegfall 2 zitiert dort `extract_files()`) und war beim Eintrag **nicht
> nachgemessen** — sie stand deshalb im Bericht ausdrücklich als ungeprüft markiert.
> **Nachgemessen und richtiggestellt:** der Anker dieses Belegfalls ist
> **`scripts/build.py:229`**, das Ende der Format-Anweisung *„Keine Erklaerung ausserhalb
> der Marker."*, zusammen mit `:54` (Quittung trägt **nur Pfade**). In Runde 1 war der
> Marker nämlich **vorhanden** und die Quittung wurde verarbeitet — der Bericht fehlte
> trotzdem, weil der Envelope-Vertrag keinen Platz für ihn hat. `scripts/build.py:392-394`
> (`start = raw_output.find(BUILD_BEGIN)`; bei `-1` → `None, "Marker … fehlt in der
> Ausgabe"`) ist der Anker von **Belegfall 2**, nicht von diesem hier.
> *`befunde.py` hat kein Kommando zum Ändern eines bestehenden Belegfalls (nur `check` ·
> `sync` · `add-ausfall` · `add-belegfall` · `suche` · `loesen` · `archiv`); die
> Berichtigung ist deshalb von Hand geführt, der alte Wortlaut steht oben.*

**Belegfall 2 — `plan/_runtime/build_20260830T140744_184548Z_out.txt:1`, 2026-08-30 (set-r):** Bau-Runde 2 derselben Welle (Commit aa471b0a7, dieselbe Bauart): der Envelope-Marker <<<KS_BUILD_BEGIN>>> fehlte ganz, build.py meldete 'keine verwertbare Quittung — build.py hat NICHTS geschrieben', obwohl das Modell direkt zwei Dateien geschrieben hatte. Die gesicherte Rohausgabe bricht mitten in den Verifikationslaeufen ab und wurde nicht als Bericht ausgewertet; der Router musste erneut alles selbst nachmessen.
*Richtiger Griff:* Rohausgabe nicht nur sichern, sondern bei fehlendem Envelope als Bericht auswerten und die Meldung 'hat NICHTS geschrieben' nur aussprechen, wenn das nachgeprueft ist.
> **Code-Anker nachgetragen 2026-08-30** (die Fundstelle oben ist die Rohausgabe-Datei,
> also der Beleg — hier stehen die drei Stellen im Werkzeug, nachgemessen):
> **`scripts/build.py:392-394`** — `start = raw_output.find(BUILD_BEGIN)`; fehlt der
> Marker, liefert die Funktion `None, "Marker %s fehlt in der Ausgabe"`, und **nur** der
> Bereich zwischen den zwei Markern wird weiterverarbeitet — an dieser Stelle geht der
> gesamte Prosa-Bericht verloren. **`scripts/build.py:495`** — die Rohausgabe wird zwar
> gesichert (`Rohausgabe gesichert: …`), aber nur als Datei abgelegt, nicht als Bericht
> ausgewertet. **`scripts/build.py:901`** — die Meldung *„keine verwertbare Quittung —
> build.py hat NICHTS geschrieben"*, die in Runde 2 erschien, obwohl das Modell zwei
> Dateien geschrieben hatte.

**Der richtige Griff:** Der Bau-Bericht muss **aus der Hülle herauskommen** — und zwar
zuerst dadurch, dass die Verpackung überhaupt einen Ort für ihn hat. Vier Handgriffe,
nach Wurzel geordnet:

1. **Der Verpackung ein Berichts-Feld geben** (die Wurzel): das Envelope-Schema trägt
   neben `files` einen Prosa-Teil, und die Format-Anweisung sagt das dem Modell — heute
   verbietet sie das Gegenteil (`scripts/build.py:229` *„Keine Erklaerung ausserhalb der
   Marker."*, `:54` Quittung = nur Pfade). Ohne diesen Griff bleiben die drei anderen
   Pflaster.
2. **Bei fehlendem oder abgeschnittenem Marker die gesicherte Rohausgabe als Bericht
   auswerten** (`:392-394` liefert heute nur einen Fehlertext, `:495` legt die Rohausgabe
   nur ab), statt sie ungelesen auf Platte liegen zu lassen.
3. **Die Meldung „hat NICHTS geschrieben" (`:901`) erst aussprechen, wenn der Arbeitsbaum
   das bestätigt** — sonst lautet sie „Envelope fehlt, Rohausgabe unter `<Pfad>`".
4. **Verlangte Angaben, die fehlen, melden** — wenn der Auftrag ausdrücklich Abweichungen
   oder Nachmessungen abfragt, ist ihr Fehlen ein Befund, kein stiller Normalfall.

**Eingetragen von set-r, 2026-08-30; zu bearbeiten von set-r** (Regel 6 oben: wer
einträgt, bearbeitet auch). Herkunft beider Belegfälle: Welle `W-BAUSYS-S3-1-ADRESSE`
(E1) der Initiative `SYS-BAUSYSTEM-01` —
[Bauplan, E1-Karte](../renovation/bauplaene/BAUPLAN_SYS-BAUSYSTEM-01.md) ·
[Protokoll 2026-08-30](../../plan/protokolle/PROT_2026-08-30_set-r.md).

---

**Belegfall 3 — `scripts/build.py:392-394`, 2026-09-11 (set-r-3):** Cross-Modell/Cross-CLI-Bestaetigung: W-LANGSTACK-E2-URTEIL zog per --modellwahl bauer nacheinander opencode/gpt-5.6-sol (44 kB Protokoll, Antwort 0 kB) und opencode/glm-5.3 (72 kB Protokoll, 'Marker <<<KS_BUILD_BEGIN>>> fehlt', Rohausgabe brach bei 'Jetzt schreibe ich B2' ab) — beide 'build.py hat NICHTS geschrieben', git clean; am selben Tag traf set-r-2 (W-SESSIONLABEL-2) dasselbe Bild mit claude/claude-opus-4-8 (Rohausgabe 155 Zeichen, Marker fehlt). Drei Modelle ueber zwei CLIs, ein Bild = Envelope-Vertrag, nicht Modell-Laune; erzwang Umstieg auf nativen Bau.

---

## 24 · Der Wächter liest die gefilterte Auswahl als Bestand — und meldet Gewolltes als tot

**Die Bauart:** Ein Drift-Wächter urteilt „toter Zugang" aus der Differenz `gelistet(Karte)
− live(Bestand)`. Als „live(Bestand)" liest er aber **nicht** das Inventar (was es gibt),
sondern die **governance-gefilterte Auswahl** (was gerade wählbar ist) — dieselbe Liste, die
ein Sperr-/Positivlisten-Filter oben absichtlich verengt. Jede bewusst herausgefilterte,
aber real existierende ID erscheint dem Wächter damit als Realitäts-Defekt. Der Filter meldet
seinen Eingriff nur als `HINWEIS` (Governance), nicht als `AUSFALL`; der Wächter unterdrückt
den Diff aber nur bei `AUSFALL` — die gewollte Verengung schlägt so als Fehlalarm „tot" durch.
Betroffen ist `scripts/modellkarte_waechter.py` (`_lade_live` → `model_registry.alle_kandidaten`),
der Filter sitzt in `alle_kandidaten` (W2 `GESPERRT`, W5/W6 `KONTO_ALLOWLIST`).

**Warum sie schwer auffällt:** Wählbarkeit und Existenz sind im Normalbetrieb fast
deckungsgleich — solange niemand governance-filtert. Erst der Sperr-/Positivlisten-Eingriff
spreizt beide, und dann liest sich der Fehlalarm wie ein echter Befund. Zusätzlich verdeckt
ein CLI-Ausfall den Diff zufällig: fällt der Live-Read als `AUSFALL` aus, unterdrückt der
Wächter den Vergleich — der Fehlalarm bleibt aus, aber nur, weil gar nicht sauber gelesen
wurde. Ein grüner Wächter beweist hier nichts.

**Belegfall 1 — `docs/renovation/referenz/REFERENZ_Modell-Kategorien-v0.md:138`, 2026-09-19 (set-r-10):** W2 (gebaut, latent auf main): opencode/mimo-v2.5-free + opencode/nemotron-3-ultra-free wurden per GESPERRT aus alle_kandidaten entfernt, stehen aber weiter in der Modellkarte (REFERENZ_Modell-Kategorien-v0.md:138/139) — bei sauberem Live-Read meldet modellkarte_waechter.pruefe sie als toten Zugang, obwohl sie existieren und nur bewusst gesperrt sind. Live-Test 2026-09-19 zeigte den Diff nur deshalb NICHT, weil ein agy-CLI-Timeout den Read als AUSFALL degradierte und der Wächter den Vergleich zufällig unterdrückte.

**Belegfall 2 — `docs/renovation/referenz/REFERENZ_Modell-Kategorien-v0.md:177`, 2026-09-19 (set-r-10):** W5 (geplant, würde denselben Fehlalarm neu bauen): die Konto-Positivliste KONTO_ALLOWLIST beschränkt zai-coding-plan auf glm-5.3-flash und entfernt die übrigen zai-glm (glm-5.2/5.3/4.7/5-turbo, Modellkarte :177-181) aus alle_kandidaten. Bei sauberem Live-Read meldet der Drift-Wächter diese gewollt herausgefilterten, real existierenden IDs erneut fälschlich als toten Zugang — zweite Bauform desselben Kopplungsfehlers, jetzt über Positivliste statt Sperrliste. Deshalb ist W5 bis zum Wächter-Fix blockiert.
*Richtiger Griff:* Der Drift-Wächter liest die UNGEFILTERTE Inventarliste (was existiert) statt der governance-gefilterten Auswahl (was wählbar ist) — oder der Filter markiert Ausgeschlossene, statt sie zu entfernen, und der Wächter zieht Governance-Ausschlüsse (HINWEIS) vor dem Diff genauso ab wie AUSFall-Fälle. Betrifft scripts/modellkarte_waechter.py (_lade_live → alle_kandidaten). Solange der Wächter grün nur wegen eines zufälligen AUSFALL-Reads ist, ist sein Grün wertlos.

**Eingetragen von set-r-10, 2026-09-19; zu bearbeiten von set-r-10** (Regel 6 oben: wer
einträgt, bearbeitet auch). Herkunft: Plan-Gegencheck der Initiative
[`SYS-MODELLWAHL-01`](../renovation/bauplaene/BAUPLAN_SYS-MODELLWAHL-01.md) (W5-Blocker) ·
[Protokoll 2026-09-19](../../plan/protokolle/PROT_2026-09-19_set-r-10.md).
