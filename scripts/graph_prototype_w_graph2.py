"""W-GRAPH-2 — LangGraph-Prototyp fuer bauen -> pruefen als Zustandsmaschine.

SCOPE-GRENZE (wortwoertlich, nicht nur sinngemaess):

(a) Herkunft: Das Modul ist als Prototyp entstanden. Ohne `--produktiv` laeuft
    es NUR gegen eine Wegwerf-Test-Welle (welle_id muss mit "TEST-" beginnen,
    sonst harter RuntimeError, siehe Reissleine unten). Mit `--produktiv` laufen
    echte Ticket-Wellen (welle_id `ticket-<nr>`), aber nur hinter dem
    Invarianten-Tor aus (f); so ruft `scripts/graph_starter.py` den Graphen auf.

(b) Der Graph endet mit der Landung (W-GRAPH-ABSCHLUSS-KNOTEN-1 E3, loest
    W-GRAPH-6 ein): `commit_node` speichert jede Bau-Runde auf dem Ticket-Zweig,
    `abschluss_node` ruft nach sauberem Bau, Test und Audit `ticket_sitzung.py
    landen <nr>` als Unterprozess. Das ist kein eigener Merge: Rebase,
    Pflichtpruefungen, Antrag und Warteschlange bleiben allein in `landen`, der
    Graph ruft `welle_merge.pr_landen` nie direkt und raeumt den Ticket-Ordner
    nicht (`orca_ticket.py ende` ruft der Delegator nach dem Landen).
    `TEST-`-Wellen laufen weder durch Commit noch durch Abschluss; ihre
    Knotenfolge endet nach der Pruefung. Massgeblich fuer die Knotenkette ist
    `build_graph()`.

(b2) `route_nach_pruefung` sperrt bei fehlendem/unlesbarem Pruef-Bericht
    (fail-closed, `_hinweise_unlesbar`): Teil-Ende vor `abschluss_node`
    (Exit 0, kein Halt). Lesbare Hinweise werden vor der Landung gesichert;
    der Router sichtet danach (WFB-AUDIT-00, Hans-Entscheid #575 Punkt 2).

(c) `--state-out` schreibt den Zustand laufend nach jedem Graph-Schritt
    atomar und am Ende mit den endgueltigen Halt-/Teil-Feldern. Nur Zustand,
    kein Wiederaufnahme-Einstieg; SYS-GRAPH-RESUME (Journal · Rollback ·
    Fencing · Absturz-Wiederaufnahme mitten im Lauf) bleibt ungebaut.
    Der Elternordner entsteht vor dem ersten Knoten. Zwischen-Schreiben ist
    best-effort (stderr), ein gescheiterter Endstand wirft OSError.
    Seit SYS-GRAPH-PLANPHASE-01 E2 liegt der Checkpointer als SqliteSaver auf
    der Platte; `--fortsetzen` setzt einen geplanten Halt fort, bietet aber
    keinen Absturz-Schutz. Wer mitten im Lauf abstuerzt, faengt weiterhin
    von vorn an. Details unter (k).

(d) NEU in W-GRAPH-4: ein dritter Knoten `test_node` haengt sich zwischen
    build_node und pruefen_node ein (Kette: bauen -> testen -> pruefen).
    Er fuehrt pytest gegen ein oder mehrere --test-path aus und stempelt den Commit-Stand
    zum Testzeitpunkt. Dazu kommt `_check_test_gate()` als reine
    Bewertungsfunktion (rot bei Testfehler, rot bei veraltetem Commit-
    Stand). WICHTIG: Dieses Gate ist in dieser Welle bewusst NUR ein
    Warn-Modus — es blockiert weder test_node->pruefen_node (kein
    Kurzschluss, gleiches Prinzip wie build_node->pruefen_node) noch den
    main()-Exit-Code. Es druckt nur eine sichtbare Warnzeile. Das scharfe
    Blockieren (Gate haelt den Lauf wirklich an) kommt erst in einer
    spaeteren Welle.

(e) NEU in W-GRAPH-5: das Pruef-Urteil ist eine nicht ueberspringbare
    STATION, deren Ergebnis den weiteren Weg bestimmt. Aus der geraden
    Kette wird ein Graph mit Zyklen: `test_node` und `pruefen_node`
    laufen beide auf einen neuen `eskalation_node`, der als EINZIGE
    Stelle Zaehler/Overrides fortschreibt und per bedingter Kante nach
    `build_node` / `test_node` / `pruefen_node` / `abbruch_node` / END
    verzweigt. Die Entscheidungs-Substanz (Situations-Arten, Reaktions-
    Tabelle, Fehler-Fingerabdruck, Budgets, Modellwahl) wohnt in
    `scripts/eskalation.py` — dieser Prototyp importiert sie nur.
    WICHTIG zur Abgrenzung: Punkt (d) bleibt WAHR — `_check_test_gate`
    ist weiterhin NUR Warn-Modus und blockiert nichts. Was der
    Eskalations-Knoten liest, ist der Gate-BEFUND (rot/gruen) als eine
    von achtzehn Situations-Arten (BAU_KEIN_MODELL kam mit
    W-KONT-GRAPH-S2-BAU-1 dazu); das scharfe Blockieren kommt weiterhin
    erst spaeter.
    Budgets (alle in `eskalation.DEFAULT_POLICY`, per optionaler Datei
    `config/eskalation_policy.json` ueberschreibbar): 2 Eskalations-Stufen
    (Bauplan-Vorgabe), 6 Versuche gesamt, eigener Infrastruktur-Topf (2),
    eigener Stale-Topf (2), 3600 s Laufzeit, 2 Modell-Wechsel. Nach der
    Obergrenze endet der Lauf im `abbruch_node` mit lautem Grund und
    Fehler-Exit — NIE mit einer Pause im Ablauf: es gibt in diesem
    Modul KEINEN Unterbrechungs-/Warte-Aufruf von LangGraph
    (Konzept-Grenze §F; das Pruef-Kommando greppt maschinell danach).
    Abschaltbar per `--eskalation off`, `KS_ESKALATION=off` oder
    `policy["aktiv"]=False`; abgeschaltet laeuft exakt die heutige gerade
    Kette. Ein State OHNE das Feld `eskalation_aktiv` (Alt-Aufrufer)
    gilt bewusst als ABGESCHALTET — der konservative Weg ist der
    heutige Ablauf, nicht ein ungewolltes Kreisen.

(f) NEU in SYS-GRAPH-STUFE1 E4: Punkt (a) ist KONTROLLIERT geoeffnet — nicht
    aufgehoben. Ohne `--produktiv` gilt weiterhin wortwoertlich (a): nur
    `TEST-`-Wellen, sonst harter RuntimeError vor jedem subprocess-Aufruf.
    MIT `--produktiv` darf eine echte Welle laufen, aber NUR hinter einem
    fail-closed Invarianten-Tor, das bei JEDEM produktiven Start UND vor
    JEDER Schleifenrunde (jeder Knoten prueft erneut) alle ACHT Sicherungen
    verlangt (W-GRAPH-ABSCHLUSS-KNOTEN-1 E2; eine (vi) gibt es nicht mehr, die
    Nummern bleiben): (i) Planungs-Station aktiv, (ii) Test-Tor scharf, (iii)
    Pruef-/Abbruch-Tor blockierend (Eskalation an), (iv) Ticket-Zweig — der
    Arbeitsordner steht auf `ticket/<nr>-<kurz>` passend zu welle_id
    `ticket-<nr>` und zum Ordnernamen, (v) Bau-Freigabe an die gepruefte
    Planfassung gebunden und gegen die Plan-Dokumente auf der Platte geprueft,
    (vii) Rueckkanal Pruefung->Bau scharf (e2_rueckkanal_scharf), (viii)
    Bau-Ausgabe wird aufgehoben (e1_bau_ausgabe_scharf), (ix) Laufzeit-Grenze
    meldet statt abzubrechen (e3_laufzeit_melder). Fehlt EINE -> harter
    Abbruch mit Grund. Produktiv laeuft der Graph damit nur im Ticket-Ordner. Die
    Einzel-Tor-Abschaltungen (`--test-tor warn`, `--plan-tor warn`,
    `--eskalation off`) bleiben damit faktisch auf `TEST-`-Wellen beschraenkt.
    Punkt (b) gilt in seiner neuen Fassung: der Graph endet mit der Landung
    ueber `ticket_sitzung.py landen`. Punkt (c)
    bleibt unveraendert (InMemorySaver, kein Mitten-drin-Resume).
    **Nachzug E2 (SYS-GRAPH-PLANPHASE-01):** die Klammer am Ende dieses
    Satzes ist ueberholt — Speicher und Wiederaufnahme siehe (c)/(k). Die
    Aussage, die (f) hier machen will, bleibt wahr: E4 hat an Punkt (c)
    nichts geaendert.

(g) NEU in SYS-GRAPH-STUFE2 E2: der Pruef-Befund erreicht den Bauer. Bis hier
    baute eine Nachbesserungs-Runde mit wortgleich demselben Auftrag — der
    `pruefen_report` lag im State, floss aber nur in den Fehler-Fingerabdruck
    und in den Abbruch-Vorschlag. Mit `--e2-rueckkanal scharf` schreibt
    `build_node` vor einer Nachbesserungs-Runde eine ABGELEITETE Auftragsdatei
    (Original woertlich + Befund jedes Pruefers) und uebergibt sie als
    `--task-file`. `build.py` bleibt UNBERUEHRT: `--task-file` ist dort schlicht
    "Pfad zur Bau-Aufgabe (Prosa)" (`build.py:771`, gelesen bei `:606-614`;
    Zeilen nachgezogen 2026-08-10 — `build.py` wurde am selben Tag zweimal
    umgebaut, die alten `:38`/`:619`/`:438` zeigten ins Leere) —
    der Graph uebergibt eine andere Prosa-Datei, mehr nicht. Drei harte
    Bedingungen (Original nie ueberschrieben · anhaengen statt ersetzen ·
    fail-soft eng gefasst) stehen wortwoertlich am Code, ueber
    `e2_maengel_block`. NICHT geaendert: ob ein Lauf weitergeht. Ein unlesbarer
    Bericht bei Pruef-Exit 1 wird weiterhin zu UNBEKANNT (`eskalation.py:613-617`)
    und ist terminal (`:206-210`); seit SYS-GRAPH-PFLEGE-02 E1 gilt Exit 2 mit
    `parse_fehler` oder ohne `findings` als PRUEF_UNPARSBAR, mit lesbaren
    Funden als PRUEF_NO_GO, ohne Einwand/Beleg als PRUEF_NO_GO_UNBELEGT (#1265). E2 legt nur
    Wissen daneben. Schalter aus = argv byte-gleich zum Stand vor E2.

(h) NEU in SYS-GRAPH-STUFE2 E4: zwischen Bauen und Testen liegt ein Beleg statt
    einer Konvention. Bis hier war die Kante `build_node -> test_node`
    unbedingt, und niemand befoerderte das Gebaute dorthin, wo pytest laeuft —
    mit einem beliebigen `--build-out-dir` testete der Graph ungeaenderten Code
    und meldete GRUEN. Mit `--uebernahme-tor scharf` sitzt `uebernahme_node`
    dazwischen und prueft, dass Ablage-Ordner, pytest-Arbeitsverzeichnis und
    gestempelter Baum (`REPO_ROOT`) DIESELBE Stelle sind (Vergleich ueber
    `os.path.realpath`, damit Junctions/Symlinks nicht als verschiedene Pfade
    durchgehen). Fallen sie auseinander, endet der Lauf VOR dem Test mit einem
    eigenen Klartext-Ausgang und Exit 1. **Gebaut ist Variante (b) des
    Bauplans, nicht (a):** es wird NICHTS kopiert oder ueberschrieben — ein
    Kopier-Schritt waere eine neue Schadensquelle. Die Konvention „setz den
    Ablage-Ordner richtig" bleibt also bestehen, sie ist nur nicht mehr still.
    Schalter aus (oder Feld fehlt) = `uebernahme_node` gibt `{}` zurueck,
    State und Reihenfolge sind wie vor E4.

    **"Abgeschaltet = heutiges Verhalten" praezisiert (Gegencheck-Runde 2,
    `gpt-5.6-sol` Punkt 5):** Der Satz gilt fuer den STATE, nicht fuer alles.
    Auch abgeschaltet haengt der Knoten in der Kette — es entsteht ein
    zusaetzlicher Checkpoint, `_require_test_welle` laeuft ein weiteres Mal,
    die Spur im Graph-Trace hat einen Schritt mehr, und `recursion_limit`
    rechnet mit fuenf statt vier Knoten je Runde (die Grenze wird dabei
    groesser, nie kleiner — Begruendung dort). Unveraendert sind: der State
    (`{}` als Rueckgabe), `letzte_quelle`, alle Eskalations-Zaehler, die
    Reihenfolge der Stationen und jede argv an ein Unterprogramm.

    **Seit Fassung 4 mitgeprueft (Gegencheck-Runde 3, Hans-Entscheid
    2026-08-06):** auch jeder `--test-path` (ein oder mehrere). Drei gleiche Ordner beweisen NICHT, dass
    pytest diesen Baum prueft — ein absoluter oder ueber `..` hinauszeigender
    Test-Pfad liefe an einem anderen Baum, waehrend das Tor gruen sagte. Dort
    gilt "liegt im Baum", nicht Gleichheit: der Test-Pfad ist eine Datei oder
    ein Unterordner, nie die Wurzel.

    **Seit Fassung 5 ebenfalls geschlossen (Gegencheck-Runde 4):** die
    Eskalations-Rueckkante fuer `TEST_STALE` zeigt nicht mehr direkt auf
    `test_node`, sondern auf `uebernahme_node` (`_ZIEL_KNOTEN`). Vorher galt
    dort nur "beim letzten Mal war es in Ordnung" — eine Aussage ueber die
    Vergangenheit statt ueber diesen Test.

    **Seit Fassung 6 geschlossen (Gegencheck-Runde 5, Hans-Entscheid
    2026-08-06) — und zwar eine Grenze, die Fassung 5 hier als „gehoert nicht
    in dieses Tor" ABGESCHRIEBEN hatte:** ein Testlauf konnte durchlaufen, ohne
    einen einzigen Test auszufuehren. `pytest --collect-only` listet nur auf und
    endet mit Exit **0**; die Option muss nicht im Aufruf stehen, `PYTEST_ADDOPTS`
    in der geerbten Umgebung oder eine pytest-Konfigurationsdatei genuegen.
    Gemessen: 52 gesammelt, keiner ausgefuehrt, Exit 0. Das Tor sicherte den ORT
    zu und liess das Falsch-Gruen durch die Nachbartuer. Seit Fassung 6 fordert
    `test_node` bei scharfem Tor einen eigenen JUnit-XML-Bericht an und verlangt
    daraus **mindestens einen ausgefuehrten Testfall**; fehlender oder leerer
    Bericht = nicht gruen.

    **Fassung 8 (Gegencheck-Runde 7) — die Quelle statt des dritten Symptoms:**
    R7 fand `PYTEST_ADDOPTS=-k <filter>`. Gemessen: drei Tests vorhanden, EINER
    gelaufen, gezaehlt 1 — und 1 ist groesser als 0, also gruen. Damit war es
    der DRITTE Fund derselben Bauart (R4 `--version`, R5 `--collect-only`,
    R7 `-k`): jedes Mal eine pytest-Option, die der Lauf von aussen erbt, jedes
    Mal einzeln gestopft. Fassung 8 klemmt die Quellen ab — `PYTEST_ADDOPTS`
    raus aus der Umgebung des Unterprozesses, `-o addopts=` gegen die
    Konfigurationsdatei. Die Zaehlung bleibt als zweite Reihe. Preis: bei
    scharfem Tor gelten absichtlich gesetzte Optionen nicht mehr (`test_node`,
    Docstring).

    **Fassung 9 (Gegencheck-Runde 8) — der VIERTE Fall derselben Bauart, und
    warum das Abzaehlen hier endet:** R8 fand `python_functions = check_*` in
    einer pytest-Konfiguration. 1 von 3 Tests gesammelt, Exit 0, gezaehlt 1,
    Tor gruen. Fassung 8 hatte sich „Wurzel-Fix" genannt und doch nur ZWEI
    Quellen geschlossen; `addopts` ist einer von vielen Konfigurations-
    Schluesseln. Weiter zu neutralisieren scheidet aus — die Liste ist
    unbegrenzt, und Wegnehmen ist hier nachweislich schaedlich (dieses Repo
    braucht `norecursedirs` in `pytest.ini`, sonst bricht die Sammlung ueber
    archivierte lose Standalone-Skripte ab). Stattdessen prueft das Tor seit Fassung 9 gegen eine
    **Erwartung des Aufrufers** (`--erwartete-tests N`, MINDEST-Zahl): egal
    welcher Mechanismus den Lauf verkleinert, die Zahl faellt darunter und der
    Lauf blockt. Bei scharfem Tor ist die Angabe PFLICHT — fehlt sie, blockt es
    ebenfalls (`e4_testbeleg_fehlt`, Wert/Quelle/Konsequenz stehen dort).

    **Fassung 7 (Gegencheck-Runde 6, A-Blocker 1):** dieser Beleg haengt NICHT
    mehr am Test-Tor. Fassung 6 hatte ihn in `_check_test_gate` gelegt — das ist
    seit W-GRAPH-4 ein WARN-Melder, der nur bei zusaetzlich scharfem `--test-tor`
    (Default `warn`) haertet. Ein scharfes Uebernahme-Tor allein meldete „kein
    Test ausgefuehrt" und `main()` gab trotzdem 0 zurueck: die Zusage war nicht
    eingeloest. Jetzt wertet `main()` `e4_testbeleg_fehlt` selbst aus und
    beendet mit Exit 1.

    **NICHT geschlossen und ausdruecklich nicht als geschlossen behauptet
    (Gegencheck-Runde 6, A-Blocker 2):** ein `conftest.py` oder pytest-Plugin
    IM GETESTETEN BAUM kann den Bericht selbst faelschen — es laeuft im selben
    Prozess und sieht den Zielpfad in `sys.argv`. Das ist keine Nachlaessigkeit
    dieses Tores, sondern die Grenze jeder test-gestuetzten Zusicherung: derselbe
    feindliche Code koennte ebenso gut eine Sammlung schreiben, die grundlos
    gruen ist. Unterschied zu den in R4/R5 behobenen Loechern, und der Grund,
    warum es hier stehen bleiben darf: jene brauchten KEINEN feindlichen Code —
    eine geerbte Umgebungsvariable genuegte, also ein Versehen. Dieser Weg
    braucht Absicht im gebauten Code und gehoert an die Vertrauensgrenze des
    Bau-Systems (was das Fremdmodell schreiben darf), nicht in dieses Tor.

    **Die Lehre, ausdruecklich, weil sie sich in dieser Welle ZWEIMAL
    wiederholt hat:** an dieser Stelle stand vorher eine sauber formulierte
    „bewusste Grenze" — genau wie in Fassung 4 beim nicht existierenden
    Test-Pfad. Beide Male war es kein Zugestaendnis, sondern ein Loch, und die
    Dokumentation hat es legitimiert statt behoben. Eine benannte Grenze ist
    nur dann eine Grenze, wenn sie NICHT dieselbe Fehlerart wie der behobene
    Fehler durchlaesst.

    **Bewusst NICHT geschlossen, damit es niemand fuer geschlossen haelt:**
    `--build-out-dir` auf einen Unterordner des Arbeitsbaums blockt das Tor
    (Vertrag oben) — ein Umschlag, dessen Pfade auf genau diesen Unterordner
    gerechnet sind, waere fachlich in Ordnung gewesen. Diese Grenze ist von
    anderer Art als die oben behobene: sie erzeugt ein Falsch-ROT (ein
    legitimer Lauf wird geblockt), nie ein Falsch-Gruen.

(i) NEU in SYS-GRAPH-STUFE2 E1: der Bauer darf sagen, woran er gescheitert ist.
    Bis hier verwarf `build_node` `result.stdout` und `result.stderr`
    ersatzlos — waehrend `test_node` und `pruefen_node` ihre Ausgabe aufheben.
    Nur der Bau nicht. Folge, code-belegt und nicht bloss unschoen: der
    Fehler-Fingerabdruck besteht aus Situation · `test_commit_sha` ·
    Pruefer-Blockern. Zwischen zwei AUFEINANDERFOLGENDEN Bau-Fehlern aendert
    sich keine dieser drei Zutaten DURCH DEN GRAPHEN: er committet selbst nicht,
    und `pruefen_node` laeuft dazwischen nicht — zwei voellig verschiedene
    Bau-Pannen ergaben also denselben Fingerabdruck. `eskalation`
    liest den zweiten als "gleicher Fehler", die Stufe steigt und der Graph
    antwortet mit einem MODELLWECHSEL auf ein Problem, das er noch nie gesehen
    hat. Mit `--e1-bau-ausgabe scharf` legt `build_node` die letzten
    `BAU_TAIL_ZEILEN` nicht-leeren Zeilen aus stdout+stderr in
    `build_output_tail`, und `eskalation.fingerprint` nimmt sie bei BAU_FEHLER
    als Zutat auf — symmetrisch zur vorhandenen TEST_ROT-Behandlung.

    **Wirkung bewusst klein gehalten, nicht groesser behauptet als sie ist**
    (Kontra `glm-5.2`, zutreffend): der Preis des Fehlgriffs ist EIN
    Modellwechsel plus eine Runde, NICHT ein vorzeitiger Abbruch — `max_stufen`
    ist 2, der Abbruch kaeme erst beim dritten gleichen Fingerabdruck.

    **"Immer derselbe Fingerabdruck" praezisiert (Gegencheck-Runde 1,
    `gpt-5.6-terra`, zutreffend — die urspruengliche Formulierung war zu
    absolut):** stabil sind Situation und Pruefer-Blocker. `test_commit_sha`
    ist es NICHT unbedingt: `test_node` liest vor jedem Testlauf den aktuellen
    HEAD (`git rev-parse HEAD`), und HEAD gehoert nicht dem Graphen. Committet
    waehrend eines laufenden Graph-Laufs jemand von aussen in denselben Baum,
    aendert sich die Zutat auch ohne E1. Das ist kein Ersatz fuer E1, sondern
    ein Zufall: er tritt genauso gut bei ZWEI GLEICHEN Bau-Fehlern ein und
    trennt sie dann faelschlich. E1 macht den Fingerabdruck vom BEFUND
    abhaengig statt von einem Fremdereignis.

    **Grenze der Zusicherung (Gegencheck R2, zutreffend, hier wiederholt statt
    weggelassen):** "verschiedene Ausgabe -> verschiedene Fingerabdruecke" ist
    NICHT erreichbar und wird nicht versprochen. Aufgehoben wird der SCHWANZ,
    und `eskalation._normiere` glaettet ihn. Zwei Bau-Fehler, die sich nur
    weiter oben in der Ausgabe oder nur in Gross-/Kleinschreibung und Leerraum
    unterscheiden, kollidieren weiterhin. E1 verkleinert die Kollisionsmenge.

    **Reichweite (Board-Hinweis `W-E1-GRENZE-ROHAUSGABE`, aufgenommen):**
    E1 sichert, was `build.py` SAGT, nicht was das Modell GELIEFERT hat — das
    sind zwei Schichten. Faellt der Umschlag in `build.py` aus, ist die
    Modell-Antwort schon dort verloren, bevor etwas auf stdout/stderr geht.
    Der Datenverlust selbst ist behoben (`W-ENVELOPE-ROHAUSGABE-1`,
    main `8daf9bf7`); die Reichweiten-Aussage bleibt trotzdem gueltig.

    **"Abgeschaltet = wie vorher" praezisiert (Gegencheck-Runde 1,
    `gpt-5.6-terra`, zutreffend — dieselbe Praezisierung war bei E4 noetig):**
    Der Satz gilt fuer die RUECKGABE von `build_node` und fuer den
    FINGERABDRUCK, nicht fuer alles. `main()` schreibt die beiden neuen
    Startzustands-Felder (`e1_bau_ausgabe_scharf=False`, `build_output_tail=[]`)
    immer, und `run()` persistiert sie nach jedem Schritt — ein per `--state-out` abgelegter
    Zustand hat also zwei Schluessel mehr als vor E1. Wer diese Datei maschinell
    gegen einen Alt-Stand vergleicht, sieht den Unterschied. Additiv und leer,
    aber nicht "byte-gleich"; hier benannt statt stillschweigend angenommen.

    **E1 aendert mittelbar SEHR WOHL, ob ein Lauf weitergeht (Gegencheck R2,
    `gpt-5.6-sol` — und damit gegen die gegenteilige Einschaetzung aus R1):**
    E1 fuegt keine Kante, kein Tor und keine Abbruch-Bedingung hinzu. Aber der
    Fingerabdruck STEUERT die Eskalations-Stufe, und die Stufe entscheidet ueber
    Modellwechsel und Abbruch (`eskalation.py:1255-1280`). Ein unterscheidbarer
    Fingerabdruck heisst: weniger falsche Stufen-Anstiege, also laeuft mancher
    Lauf weiter, der vorher abgebrochen waere. Das ist die Absicht, aber es ist
    KEINE reine Etiketten-Aenderung — hier benannt, statt es kleinzureden.

    Schalter aus (oder Feld fehlt) = Rueckgabe von `build_node` und
    Fingerabdruck byte-gleich zum Stand vor E1. Bei abgeschaltetem Schalter
    ignoriert `eskalation.fingerprint` einen vorbelegten `build_output_tail`
    ausdruecklich (der Schalter ist die Wache, nicht das Feld).

(j) NEU in SYS-GRAPH-STUFE2 E3: abgebrochen wird, weil etwas fehlschlaegt oder
    erkennbar kreist — nicht, weil die Uhr ablaeuft. Bis hier brach
    `eskalation.entscheide` bei `max_laufzeit_s` (3600) hart ab, und zwar VOR
    der Situations-Leiter: die fuer `PRUEF_INFRA_SONST` vorgesehenen Stufen
    kamen im Erstlauf NIE zum Zug. Das ist genau der Gesamtlaufzeit-Abbruch,
    den `adapter_puls.py:15` fuer den Adapter ausschliesst. Mit
    `--e3-laufzeit-melder scharf` meldet die Grenze nur noch: der gerissene Wert
    haengt am Grund der TATSAECHLICHEN Entscheidung, der Lauf geht weiter.

    **Was E3 exakt aendert:** ein Lauf, dessen Schritte ZURUECKKEHREN, dessen
    Gesamtzeit aber ueber der Grenze liegt, wird nicht mehr abgebrochen. Mehr
    nicht. Genau dieser Fall war der im Erstlauf gemessene.

    **Was den Lauf weiterhin begrenzt:** `max_versuche_gesamt`,
    `max_infra_versuche`, `max_stale`, `max_stufen`, `max_modell_wechsel` und
    `recursion_limit` — jeder nicht-terminale Ruecksprung erhoeht vorher einen
    Zaehler, ein endloses Kreisen ist ausgeschlossen. Seit W-KONT-BAUSCHLEIFE-1
    (Ruecknahme von Entscheidung 6 A, Hans 2026-10-06) zaehlen leere Bau-Konten
    NICHT gegen `max_versuche_gesamt`: `versuche_kontingent` ist reine Anzeige,
    und das Ende bei leeren Konten kommt aus dem endlichen Konto-Pool des
    Werkzeugs (BAU_KEIN_MODELL).

    **Was NICHT zugesichert wird, ausdruecklich (R4-Ruecknahme im Bauplan):**
    dass ein haengender Unterprozess beendet wird. Die drei Zustands-Riegel in
    `adapter_puls` wachen nur ueber den Fremdmodell-Lauf INNERHALB von
    `cli_adapter`; sie beweisen nicht, dass ein Unterprozess zurueckkehrt. Diese
    Luecke hatte der Alt-Stand ebenso — die Zeitgrenze im Graphen hat sie nie
    geschlossen, sie hat nur ZUSAETZLICH gesunde lange Laeufe abgeschnitten.
    E3 ist damit eine Entscheidung ueber das KRITERIUM, keine Zusicherung ueber
    die Terminierung.

    **Reichweite der Aussage, praezisiert (Gegencheck R3, `gpt-5.6-luna`):**
    "keine Uhr bricht ab" gilt fuer die ENTSCHEIDUNG DES GRAPHEN bei scharfem
    E3 — nicht fuer das ganze System. Ausserhalb dieses Pfades gibt es weiterhin
    Zeitgrenzen: der Adapter-Timeout in `cli_adapter` (Default 0 = aus, aber
    setzbar) und die Zeitgrenzen der aufgerufenen Fremd-CLIs. E3 nimmt dem
    GRAPHEN das Uhr-Kriterium, es schafft keine zeitlose Umgebung.

    Schalter aus (oder Feld fehlt) = Abbruch-Weg wie vor E3, Wortlaut der
    Begruendung unveraendert.

(k) NEU in SYS-GRAPH-PLANPHASE-01 E2: der Graph kann ANHALTEN. Bis hier lief er
    durch oder warf den Lauf weg — wer eine Entscheidung von Hans brauchte,
    musste den ganzen Lauf wegwerfen. E2 baut drei Dinge, und nur diese drei:

    **(k1) Dauerhafter Zustandsspeicher.** `graph.compile()` bekommt den
    `SqliteSaver` statt des `InMemorySaver`. Die Datenbank liegt IM WORKTREE
    (`_runtime/graph_checkpoints.sqlite`, per `--checkpoint-db`
    umlegbar) — bewusst NICHT im System-Temp-Ordner: ein Zustand, den das
    Betriebssystem beim Aufraeumen wegwirft, ist kein dauerhafter Zustand.
    `_runtime/` ist der bestehende, git-ignorierte Laufzeit-Ort dieses
    Repos (`.gitignore`), also wandert kein Zustand versehentlich in die
    Versionierung. Der Schluessel bleibt der bereits gesetzte `thread_id`
    (= `welle_id`), es kommt kein zweiter Wiedererkennungs-Begriff dazu.

    **KEIN Rueckfall auf den Arbeitsspeicher.** Fehlt das Paket, bricht der
    Lauf beim Import ab (`_check_checkpoint_sqlite`, Auflage B). Ein
    `try/except ImportError` mit Ausweich-Saver waere genau der verbotene
    Griff: der Lauf liefe weiter und verloere seinen Zustand, ohne dass es
    jemand merkt (Fallback-Philosophie — Fallbacks nur an echten
    Systemgrenzen, nie bei interner Unsicherheit).

    **(k2) GENAU EIN dynamischer Halt — der Antwort-Halt nach Treue.**
    `antwort_halt_node` sitzt zwischen `treue_node` und `gegencheck_node`
    und haelt NUR, wenn Kontra-Angriffe oder Treue-Luecken offen sind oder
    ein Plan-Gegencheck-NO-GO mit Begruendungstext oder ohne Begruendung
    im Befund zurueckfuehrt
    (`gegencheck_node -> antwort_halt_node`, Router-Urteil nach
    WFB-PLAN-01; W-GRAPH-NOGO-LESER-1) —
    antworten muss das Set, nicht Hans (R11). Die Regie-Haltepunkte (Hans
    2026-10-23: "ein Halt ist durch Haltepunkte nach Belieben ersetzt")
    statische Halte — kommen NUR aus dem Steuer-Profil
    (`config/steuer_profil.json`, Schalter `--steuer-profil`) und gehen als
    `interrupt_before`/`interrupt_after` an den `invoke`-Aufruf in `run()`,
    NIEMALS in den Graph-Bau. Ein zweiter dynamischer Halt wird von
    `tests/test_graph_prototype_w_graph2.py` (`_HALT_MAX_IM_GRAPHEN = 1`)
    laut verweigert.

    **Bau-Auflage, die aus der Messung 2026-08-28 folgt:** ein Knoten mit
    einem Halte-Aufruf laeuft beim Fortsetzen VON VORN an. Vor dem Halt
    darf deshalb NICHTS mit Seiteneffekt stehen — kein Schreiben, kein
    Anspruch, kein Fremdaufruf. In `antwort_halt_node` steht vor dem
    Halte-Aufruf ausschliesslich die reine Frage `_antwort_halt_frage()`,
    die aus dem State baut. Wer dort etwas ergaenzt, das wirkt, baut einen
    Doppel-Effekt ein, den kein Test von aussen sieht.

    **(k3) Wiederaufsetz-Einstieg.** `--fortsetzen <ANTWORT>` setzt den
    angehaltenen Lauf derselben `welle_id` fort. Der zweite Lauf ist ein
    EIGENER PROZESS: er liest den Zustand aus der Datenbank, statt ihn neu
    aufzubauen. Am Antwort-Halt bestaetigt `%s` die beantwortete Beweislast
    (JEDE andere Antwort beendet den Lauf ohne Gegencheck, fail-closed);
    am statischen Profil-Halt von Hans `%s` bzw. `%s:<plan_fp>` — der
    Fingerabdruck wird vor dem Fortsetzen per `update_state` in das
    Feld `menschlich_bestaetigter_plan_fp` geschrieben (Probe V6: der
    statische Halt nimmt keinen Antwort-Wert an).

    **Reissleine (Alias, Vorgabe `aus`):** `--vorfeld-tor aus` ist
    Kurzform fuer `--von bau` (SYS-GRAPH-PFLEGE-01; Teil-Wahl ueber
    `--von`/`--bis`, Tafel `scripts/graph_teile.py`). Wer vor dem Bau anhalten
    muss (Regel-Draft), waehlt `--steuer-profil vor_bau` (W-RG-9: der frühere
    Bau-Go-Alias ist gefallen).

    **Ein NEUER Lauf raeumt seinen Faden vorher ab** (`_faden_abraeumen`).
    Der `thread_id` ist die `welle_id` und damit ueber Laeufe hinweg gleich;
    seit der Zustand auf der Platte liegt, saehe ein zweiter Lauf sonst den
    Rest des ersten. Gemessen in der eigenen Testreihe: dort lief ein Knoten
    ein zweites Mal, weil der Vorlauf noch im Faden stand. Nur
    `--fortsetzen` setzt den gesamten Ablauf fort. Ein Neustart ab `bau`
    uebernimmt bei gleicher, vergleichbarer Plan-Fassung offene Maengel,
    Verarbeitungs-Marke, Audit-Wortlaut und Audit-Rundenstand; alle anderen
    Einstiege beginnen bei null. Der Bau-Auftrag wird neu abgeleitet, nicht
    aus dem Vorlauf uebernommen. Das ist KEINE Absturz-Wiederaufnahme.
    **Ausnahme seit W-b6 (Bauteil 4): ein WARTENDER Halt wird nicht
    mehr still geraeumt.** Liegt auf dem Faden ein solcher Halt
    (`_wartender_halt_grund`), wird der neue Lauf LAUT abgewiesen, statt
    den Halt zu loeschen und bei null anzufangen — ebenso, wenn der Zustand
    des Fadens nicht lesbar ist (fail-closed). Nur `--halt-verwerfen` wirft
    den alten Halt ausdruecklich weg; erst dann wird geraeumt.

    **NICHT byte-gleich ist damit genau eines, und das wird benannt statt
    angenommen:** der Zustand liegt ab E2 auf der Platte statt im
    Arbeitsspeicher, auch bei abgeschalteter Reissleine. Die Datei bleibt
    danach liegen (mit dem Zustand des letzten Laufs je Welle) — sie liegt in
    `_runtime/` und ist git-ignoriert, wandert also nirgendwohin. Der
    ABLAUF eines Laufs ist bei abgeschalteter Reissleine unveraendert.

    **Der Halt vor dem Bau (`--steuer-profil vor_bau`) und `--produktiv` sind seit W-b6 (Bauteil 3)
    kombinierbar** — die fruehere harte Sperre (Abbruch mit Klartext, auch
    gegen `--fortsetzen`) ist gefallen; der Halt gilt damit auch im
    Echtbetrieb, nicht mehr nur an `TEST-`-Wellen. Der Grund der alten
    Sperre war die Wartezeit zwischen Halt und Fortsetzen: Fencing ist
    weiterhin NICHT gebaut (`SYS-GRAPH-RESUME`, draussen). Der Schutz dieser
    Wartezeit liegt im lauten Abweisen an den Engstellen (Bauteile 4+5) —
    ein zweiter Lauf von vorn auf einem wartenden Halt wird abgewiesen, siehe
    oben — und in der Bindung der Freigabe an den Plan-Pruefwert (v), der vor
    jedem Bau-Unterprozess neu gegen die Platte gerechnet wird.

Aufruf:
    python scripts/graph_prototype_w_graph2.py \
        --welle-id TEST-... --set-id ticket-9001 \
        --build-cli opencode --build-model M --build-task-file F --build-out-dir D \
        --test-path PFAD [--test-path WEITERER_PFAD] \
        --native claude --prompt-file F \
        [--state-out PATH]

    Produktiver Ticket-Lauf (so baut `graph_starter.py` die Kommandozeile,
    `_graph_kommando`; welle_id und set_id sind beide `ticket-<nr>`; weitere
    Mitgaben des Starters wie `--steuer-profil`, `--von`/`--bis`,
    `--fortsetzen`, `--state-out` nur, wenn gesetzt; `--konzept-doc` und
    `--hauptplan-doc` sind im Voll-Lauf Pflicht, kein Konzept = ausdruecklich
    `keins`; `--plan-docs` oder alternativ `--plan-docs-from F` ist Pflicht,
    genau eine Quelle; `--plan-modell` ist Pflicht, solange kein
    `--plan-auftrag` gesetzt ist, `--plan-modell-grund` nur mit `keins`):
    python scripts/graph_prototype_w_graph2.py \
        --welle-id ticket-<nr> --set-id ticket-<nr> --build-cli CLI \
        --build-model M --build-task-file F --build-out-dir D \
        --test-path PFAD [--test-path WEITERER_PFAD] \
        --native claude --prompt-file F \
        --produktiv --plan-tor scharf --test-tor scharf --eskalation on \
        --e2-rueckkanal scharf --e1-bau-ausgabe scharf \
        --e3-laufzeit-melder scharf \
        --konzept-doc K --hauptplan-doc H \
        --plan-docs PLAN_DOC [PLAN_DOC ...] \
        [--plan-modell MODELL|keins [--plan-modell-grund TEXT]] \
        [--plan-auftrag PFAD] --uebergabe-schreiben

Exit 0, wenn build_node UND pruefen_node beide mit Returncode 0 durchliefen
UND kein `abbruch_grund` gesetzt ist (W-GRAPH-5 / ROUTER-NACHTRAG N3: ein
abgebrochener Lauf darf sich nicht als Erfolg melden — dieser Hook ist
vollstaendig unabhaengig von `_check_test_gate` und aendert nichts an dessen
Warn-Charakter). Exit 1 sonst (Node-Fehler oder Lauf-Fehler). Die Reissleine (welle_id ohne
"TEST-"-Praefix und ohne `--produktiv`) wirft VOR jedem subprocess-Aufruf einen
RuntimeError; mit `--produktiv` entscheidet stattdessen das Invarianten-Tor aus
(f) und wirft bei fehlender Sicherung ebenfalls einen RuntimeError
(Produktiv-Invarianten-Tor). Ein ungefangener RuntimeError beendet den
Python-Prozess mit Exit 1.

Exit 2 seit SYS-GRAPH-PLANPHASE-01 E2: der Lauf HAELT AN und wartet am Halt
(Antwort-Halt oder statischer Profil-Halt vor dem Bau). Wert + Quelle +
Konsequenz (P0 "keine stillen Limits"):
  Wert       = 2, frei gewaehlt — 0 und 1 waren belegt, und ein Halt ist
               weder Erfolg noch Fehlschlag.
  Quelle     = diese Datei; es gibt keinen aelteren Exit-Vertrag fuer den
               Halt, weil es bis E2 keinen Halt gab.
  Konsequenz = ein Aufrufer, der nur "0 oder nicht 0" auswertet, liest den
               Halt als Fehlschlag. `scripts/graph_starter.py` (fremd,
               SYS-GRAPH-INBETRIEBNAHME-01) unterscheidet seit W-b6
               (SYS-GRAPH-PLANPHASE-01): Exit 2 wird dort als "Halt, wartet
               auf Go" gemeldet — mit dem am Halt gezeigten Plan-
               Fingerabdruck und dem Fortsetz-Befehl — nicht als
               Fehlschlag. Die fruehere Kombinations-Sperre (--produktiv
               gegen den Halt vor dem Bau / --fortsetzen) ist mit W-b6
               gefallen; der Halt gilt jetzt auch fuer produktive Wellen.

ABHAENGIGKEITEN (deklariert statt still vorausgesetzt — dieses Repo hat weder
`requirements.txt` noch `pyproject.toml`; das ist das offene fremde Ticket
`SYS-ABHAENGIGKEITEN-01`, hier NICHT geloest, nur nicht laenger verschwiegen):
  (langgraph, langgraph-checkpoint-sqlite): nur (1.3.5, 3.2.0).
Beide Pruefungen laufen beim Import; jedes andere Paar bricht LAUT ab.
Abhilfe: Pakete nach requirements-ci-hosted.txt heben — nie still weiterlaufen,
nie auf einen Ersatz ausweichen.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, TypedDict, Union

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

# #3639, Landung 2: Umgebungen gehoben, die befristete Bruecke ist entfernt.
# Nur das gemeinsam erprobte Soll-Paar; keine alten oder gemischten Paare.
_ALLOWED_VERSION_PAIRS = (("1.3.5", "3.2.0"),)
_CHECKPOINT_SQLITE_PAKET = "langgraph-checkpoint-sqlite"


def _check_version_pair() -> None:
    """Nur gemeinsam erprobte Fassungen; beide Import-Riegel nutzen diese Liste."""
    import importlib.metadata as _im

    gefunden = {}
    for paket in ("langgraph", _CHECKPOINT_SQLITE_PAKET):
        try:
            gefunden[paket] = _im.version(paket)
        except Exception as exc:  # pragma: no cover - defensiver Pfad
            raise RuntimeError(
                f"Version von {paket} konnte nicht ermittelt werden: {exc}; "
                f"erwartete Paare (langgraph, {_CHECKPOINT_SQLITE_PAKET}): "
                f"{_ALLOWED_VERSION_PAIRS}; gefunden bislang {gefunden}. Abbruch. "
                f"Behebung: Pakete nach requirements-ci-hosted.txt heben."
            ) from exc
    actual = (gefunden["langgraph"], gefunden[_CHECKPOINT_SQLITE_PAKET])
    if actual not in _ALLOWED_VERSION_PAIRS:
        raise RuntimeError(
            f"Version-Mismatch (langgraph, {_CHECKPOINT_SQLITE_PAKET}): "
            f"erwartete Paare {_ALLOWED_VERSION_PAIRS}, gefunden {actual}. "
            f"Abbruch statt stillem Weiterlaufen. "
            f"Behebung: Pakete nach requirements-ci-hosted.txt heben."
        )


def _check_langgraph_version() -> None:
    """Prueft beim Import das gesamte Paar statt unabhaengiger Einzelmengen."""
    _check_version_pair()


_check_langgraph_version()


def _check_checkpoint_sqlite() -> None:
    """SYS-GRAPH-PLANPHASE-01 E2, Auflage B — Startpruefung fuer den dauerhaften
    Zustandsspeicher. Fehlt das Paket, endet der Lauf HIER mit Klartext, der den
    Paketnamen nennt.

    Kein Rueckfall auf `InMemorySaver`: der Lauf liefe dann weiter und verloere
    seinen Zustand, ohne dass es jemand merkt — genau der Fall, den die
    Fallback-Philosophie verbietet (Fallbacks nur an echten Systemgrenzen, nie
    bei interner Unsicherheit). Gleiche Bauform wie
    `_check_langgraph_version()` direkt darueber: genau ein zugelassenes Fassungs-Paar,
    harter Abbruch bei abweichendem oder gemischtem Paar, nie stilles Weiterlaufen."""
    import importlib.util as _iu

    if _iu.find_spec("langgraph.checkpoint.sqlite") is None:
        raise RuntimeError(
            f"Paket {_CHECKPOINT_SQLITE_PAKET} fehlt "
            f"(erwartete Paare {_ALLOWED_VERSION_PAIRS}). Der Bau-Graph "
            f"braucht seit SYS-GRAPH-PLANPHASE-01 E2 einen dauerhaften "
            f"Zustandsspeicher; ohne das Paket gaebe es nur den Arbeitsspeicher, "
            f"und ein wartender Halt verloere beim Prozess-Ende still seinen "
            f"Zustand. Abbruch statt stillem Rueckfall. "
            f"Behebung: Pakete nach requirements-ci-hosted.txt heben."
        )

    _check_version_pair()


_check_checkpoint_sqlite()

import sqlite3  # noqa: E402

from langgraph.checkpoint.sqlite import SqliteSaver  # noqa: E402
from langgraph.errors import GraphRecursionError  # noqa: E402
from langgraph.graph import END, START, StateGraph  # noqa: E402
from langgraph.types import Command, interrupt  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
BUILD_SCRIPT = REPO_ROOT / "scripts" / "build.py"
GEGENCHECK_SCRIPT = REPO_ROOT / "scripts" / "gegencheck.py"
# W-GRAPH-WB3: die Kontra-Station wird VOR dem Plan-Gegencheck gerufen (WFB-
# Kette WFB-KONTRA-01 -> WFB-PLAN-01). kontra.py selbst rufen wir NUR als
# Subprozess (und importieren seine Form-Konstanten fuer die Angriffs-Ernte)
# — die Datei wird von dieser Welle nicht geaendert.
KONTRA_SCRIPT = REPO_ROOT / "scripts" / "kontra.py"

if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import eskalation  # noqa: E402  (W-GRAPH-5: die Entscheidungs-Substanz)
import gegencheck  # noqa: E402  (gemeinsame Inhaltsurteil-Klassifikation)
import model_registry  # noqa: E402  (#5420: Startnamen)
from lauf_kosten import BAU_LAUF_GESTARTET  # noqa: E402
import start_hilfe  # noqa: E402
import startkoordination  # noqa: E402  (SYS-PCLAST-01 W7 E3: Einlass vor den zwei pytest-/Projekt-Starts)
import graph_telemetrie as _telemetrie  # noqa: E402  (W-LANGFUSE-GRAPH-1: Graph-Spur nach Langfuse, fail-open)

TEST_WELLE_PREFIX = "TEST-"

#: Hauptordner aus der einen Quelle `wurzeln`. Der Graph liest ihn selbst nicht
#: mehr (W-GRAPH-ABSCHLUSS-KNOTEN-1 E2); die Konstante bleibt, weil Pruef-
#: Umgebungen sie umsetzen (`tests/test_graph_abschluss_beispiele.py`).
if os.path.dirname(os.path.abspath(__file__)) not in sys.path:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wurzeln as _wurzeln  # noqa: E402 (W-BAUSYS-UMZUG-A: Ort aus der einen Quelle (Register-Zeile rolle=bau_system))
DEFAULT_MAIN_ROOT = _wurzeln.DEFAULT_MAIN_ROOT
import brief_preflight as _brief_preflight  # noqa: E402  (E23 T5: Parser der Zeilen `Rueckverfolgung:`)
import uebergabe_graph as _uebergabe_graph  # noqa: E402  (E5 #2224: der Graph schreibt die Uebergabe, rein)
import pruef_zeilen as _pruef_zeilen  # noqa: E402  (#3187 W5: Pruef-Kommentare am Ticket, Text rein)
import graph_teile as _teile  # noqa: E402  (SYS-GRAPH-PFLEGE-01: Stations-Tafel, reine Daten)
import pruef_stufe as _pruef_stufe  # noqa: E402  (SYS-PRUEF-MASS-01 W1: Hochstufung am Loeschungs-Tor)
import halte_tafel

#: Wahl-Bericht (W-KONT-GRAPH-S2-BAU-1): das Wort "gezogen" und die drei
#: Feldnamen der Bericht-JSON. Quelle ist `build.py` (dort `WAHL_GEZOGEN` und
#: `WAHL_BERICHT_FELD_WAHL`/`_CLI`/`_MODEL`) — der Graph importiert `build`
#: bewusst NICHT (er ruft es nur als Unterprozess), deshalb stehen die Namen
#: hier als benannte Konstanten. JEDE ist in
#: tests/test_graph_bauwahl_normalbetrieb.py per Gleichheits-Test gegen die
#: build-Konstante festgenagelt — keine frei getippten Doppel.
WAHL_GEZOGEN = "gezogen"
WAHL_BERICHT_FELD_WAHL = "wahl"
WAHL_BERICHT_FELD_CLI = "cli"
WAHL_BERICHT_FELD_MODEL = "model"

#: Wieviele nicht-leere pytest-Ausgabezeilen als Fingerabdruck-Zutat gehalten
#: werden (eskalation.fingerprint bei TEST_ROT). 5 = genug fuer die
#: Fehler-Zusammenfassung, wenig genug fuer einen stabilen State.
TEST_TAIL_ZEILEN = 5

#: Ticket #3057 — hoechstens so viele `FAILED`/`ERROR`-Zeilen im Fehlerblock des
#: Lauf-Logs. KEIN stilles Limit: Wert 50, Quelle = Router-Entscheid; Befund
#: 88-t1415 zaehlt 11 Fehler in einem roten Lauf, 50 ist rund das Vierfache.
#: Konsequenz: bei mehr roten Tests fehlen die spaeteren, die Hinweiszeile nennt
#: die Zahl der weggelassenen.
TEST_LOG_FEHLER_MAX = 50

#: Ticket #3057 — bei mindestens einer `ERROR `-Zeile: hoechstens so viele
#: `E   `-Zeilen (Ursache aus dem pytest-Bericht). KEIN stilles Limit: Wert 30,
#: Quelle = Router-Entscheid nach Messung (vier Sammelfehler ergaben 7 E-Zeilen,
#: rund 2 je Fehler); 30 traegt rund 15 Fehler. Konsequenz: bei mehr fehlen die
#: spaeteren, die Hinweiszeile nennt die Zahl; bei gleichzeitig roten Tests
#: stehen auch deren `E   assert ...`-Zeilen darin und zaehlen mit.
TEST_LOG_URSACHE_MAX = 30

#: Ticket #3057 — Rueckfall, nur wenn es KEINE `FAILED`/`ERROR`-Zeile gibt: so
#: viele letzte nicht-leere Zeilen. KEIN stilles Limit: Wert 20, Quelle =
#: Router-Entscheid; im gemessenen Einzel-Sammelfehler stand die Ursache
#: 5 Zeilen vor dem Ende. Konsequenz: liegt die Ursache weiter vorn, fehlt sie
#: im Log. Bewusst nicht TEST_TAIL_ZEILEN (Mass des Fingerabdrucks).
TEST_LOG_REST_ZEILEN = 20

#: SYS-GRAPH-STUFE2 E1 — wieviele nicht-leere Zeilen aus `stdout`+`stderr` von
#: `build.py` als Fingerabdruck-Zutat gehalten werden. KEIN stilles Limit:
#: Wert 5, Quelle = dasselbe Mass wie TEST_TAIL_ZEILEN (bewusst gleich, damit
#: es EIN Mass im Graphen gibt, nicht zwei). Konsequenz: unterscheiden sich
#: zwei Bau-Fehler NUR weiter oben in der Ausgabe, kollidieren sie weiterhin.
BAU_TAIL_ZEILEN = 5

#: SYS-GRAPH-STUFE2 E1 — Schnittlaenge EINER aufgehobenen Zeile in Zeichen.
#: KEIN stilles Limit: Wert 2000, Quelle = Bauplan-Abnahme "sehr lange Ausgabe
#: wird gekappt". Grund: eine einzige Zeile kann megabytegross sein (ein
#: Modell-Rohtext ohne Zeilenumbrueche) und wandert sonst durch JEDEN
#: Checkpoint. Konsequenz: wird gekappt, endet die Zeile auf der Marke unten —
#: sichtbar, nicht still. PRAEZISE (Gegencheck R2, C-Befund): dies ist die
#: SCHNITT-Stelle, nicht die Hoechstlaenge der Ergebniszeile — die ist
#: BAU_TAIL_ZEICHEN + len(BAU_TAIL_KAPPMARKE). Obergrenze des Feldes damit
#: BAU_TAIL_ZEILEN * (BAU_TAIL_ZEICHEN + len(BAU_TAIL_KAPPMARKE)).
BAU_TAIL_ZEICHEN = 2000

#: Marke, die eine gekappte Zeile traegt (SYS-GRAPH-STUFE2 E1). Sie ist Teil
#: der Fingerabdruck-Zutat — zwei verschieden gekappte Zeilen bleiben damit
#: unterscheidbar, solange sie sich VOR der Marke unterscheiden.
BAU_TAIL_KAPPMARKE = "…[gekappt]"

#: SYS-GRAPH-STUFE2 E1b (2026-08-10) — DIE POSITIV-LISTE.
#:
#: WOZU (Hans-Ebene): Der Fingerabdruck soll denselben Bau-Fehler beim zweiten
#: Mal wiedererkennen. Bis E1b nahm er die letzten fuenf Ausgabezeilen — egal
#: was drinstand. Das ist eine NEGATIV-Liste (alles nehmen, Stoerendes
#: abziehen) und nie beweisbar vollstaendig. Hier steht die Umkehrung: eine
#: Zeile wird NUR aufgenommen, wenn sie einen Fehlergrund traegt.
#:
#: WERT: die DREI Praefixe unten. QUELLE — jedes belegt in `build.py`:
#:   `FEHLER:`          -> :546-550 (CLI-Zweig nicht schreibfaehig, Exit 6) ·
#:                         :562 (leeres --out-dir) · :593 (Modellname nicht in
#:                         der Zugangsliste) · :608 (Task-Datei fehlt) ·
#:                         :613 (Task nicht lesbar) · :686 (Adapter-Exit) ·
#:                         :702 (Modell-returncode) · :717 (keine verwertbare
#:                         Quittung) · :751 (Pfad-Verstoss) · sowie alle drei
#:                         Rueckgaben von `mainfolder_error` (:524/:530/:533,
#:                         ausgegeben an :603)
#:   `GEHEIMNIS-RIEGEL` -> :680
#:   `WARNUNG:`         -> :596 (uebersprungene Modellnamen-Pruefung)
#: KONSEQUENZ: alles Uebrige faellt heraus — heute der Puls (`[build:puls] …`,
#:   :315), der zeitgestempelte Sicherungspfad (:478), die Notiz zur
#:   misslungenen Sicherung (:481, traegt eine Zeichenzahl aus dem Lauf und ist
#:   KEIN Grund fuers Scheitern des Baus), der Erfolgs-Bericht (:745-748), die
#:   `[run-marker]`-Zeilen (:208/:212), die JSON-Quittung auf stdout (:69/:761)
#:   und jeder mehrzeilige Nachsatz einer FEHLER-Meldung. Und ebenso alles
#:   KUENFTIGE, das `build.py` dazuschreibt, ohne dass hier etwas nachgezogen
#:   werden muesste — genau das war der Zweck der Umkehrung.
#:
#: GEGEN-RICHTUNG, ehrlich: eine Positiv-Liste kann zu WENIG aufnehmen. Faellt
#: in `build.py` ein neuer Grund-Praefix an, der hier fehlt, verliert der
#: Fingerabdruck seine Zutat und der Graph sieht zwei verschiedene Fehler als
#: einen. Das faellt aber SOFORT auf (leeres `build_fehlergrund` bei einem
#: echten Bau-Fehler), waehrend eine lueckenhafte Negativ-Liste unbemerkt
#: bleibt. Deshalb diese Richtung.
_E1_GRUND_PRAEFIXE = ("FEHLER:", "GEHEIMNIS-RIEGEL", "WARNUNG:")

#: SYS-GRAPH-STUFE2 E1b — wieviele GRUND-Zeilen gehalten werden. KEIN stilles
#: Limit: Wert 5 · Quelle ⚠ BAUCH, keine Messung — bewusst gleich
#: `BAU_TAIL_ZEILEN` gewaehlt, damit es EIN Mass im Graphen gibt; `build.py`
#: schreibt pro Lauf hoechstens zwei Grund-Zeilen (jeder Riegel kehrt sofort
#: zurueck), 5 laesst also Luft. Konsequenz zu klein: ein Grund koennte
#: herausfallen — genau der Defekt, gegen den E1b gebaut wurde. Zu gross: der
#: Zustand waechst und wandert durch jeden Checkpoint.
BAU_GRUND_ZEILEN = 5


class GraphState(TypedDict):
    welle_id: str
    set_id: str
    build_cli: str
    build_model: str
    wahl_grund: Optional[str]  # Grund allein des Start-Paars; nach Start unveraendert.
    build_task_file: str
    build_out_dir: str
    # S1-2 (SYS-BAUSYSTEM-01): WELCHER Baum gebaut und geprueft wird.
    # NICHT dasselbe wie `REPO_ROOT`: das bleibt die STEUER-Wurzel (wo dieses
    # Skript, build.py und gegencheck.py liegen) und bleibt `__file__`-
    # verankert. Der Wurzel-Vertrag trennt beides:
    # `control_root` bleibt am Ort der Datei, `workspace_root` bekommt die
    # Kette Parameter > Umgebung > Vorgabe. Vorgabe hier = `REPO_ROOT`, damit
    # ein Lauf ohne den Schalter sich verhaelt wie vor dieser Welle.
    workspace_root: str
    # W-FREMDKOPIE-2: Plan-Papiere liegen im Steuer-Ordner, nicht im Werkstueck.
    plan_im_steuerordner: bool
    build_returncode: Optional[int]
    test_path: Union[str, list]
    test_returncode: Optional[int]
    rot_tor_exit: Optional[int]  # 2 = Beweis-/Bau-Mangel, 3 = nicht pruefbar
    test_commit_sha: Optional[str]
    native: str
    prompt_file: str
    pruefen_returncode: Optional[int]
    pruefen_verdict: Optional[str]
    # --- W-GRAPH-5 (A2.1), rein ADDITIV: kein bestehendes Feld aendert
    #     Bedeutung oder Typ. ---
    stufe: int
    versuche_inhalt: int
    versuche_infra: int
    versuche_stale: int
    # W-KONT-GRAPH-S2-BAU-1 (rein ADDITIV): eigene Bau-Kontingent-Bank. Ein
    # leeres Konto belastet NICHT den Infra-Topf (der bleibt echten Pannen).
    # Seit W-KONT-BAUSCHLEIFE-1 (Ruecknahme von Entscheidung 6 A, Hans
    # 2026-10-06) ist der Zaehler reine ANZEIGE: leere Konten zaehlen NICHT
    # gegen die globale Gesamt-Notbremse (max_versuche_gesamt) — das Ende bei
    # leeren Konten kommt aus dem endlichen Konto-Pool des Werkzeugs
    # (BAU_KEIN_MODELL). Alt-Zustaende ohne das Feld gelten als 0.
    versuche_kontingent: int
    bau_laeufe: int  # gestartete Adapter-Laeufe; fehlend in Alt-Checkpoints = 0
    # SYS-GRAPH-PFLEGE-01 (Befund 76-t1265): zaehlt NUR belegte Audit-NO-GOs
    # (Situation PRUEF_NO_GO), nicht TEST_ROT/BAU_FEHLER/PRUEF_UNPARSBAR. Grenze
    # `max_audit_runden` (eskalation.py). Reset bei GRUEN nach Pruefung.
    # Alt-Zustaende ohne das Feld gelten als 0.
    audit_nogo_runden: int
    modell_wechsel: int
    fingerprint_historie: list
    pruefer_override: list
    # 77-t1308: auswertbare Audit-Slots bleiben fuer denselben Bauer fest.
    pruefer_paar_fest: list
    pruefer_paar_bauer: Optional[str]
    # W7/S7.1 (additiv): die Wechsel-Vermerke des Laufs — wer weichen musste,
    # wer nachrueckte, warum. Sie REISEN nur; gesteuert wird weiter ueber
    # `pruefer_override`. Ziel ist das BEFUNDPAKET: bis W7 blieb der Wechsel
    # hier im Zustand haengen und war fuer jeden, der den Befund liest,
    # unsichtbar.
    wechsel_vermerk: list
    effort_override: list
    # #6085: `pruefer_override`/`effort_override` wie vom Aufrufer gesetzt (Start, Fortsetzen).
    aufrufer_vorgaben: Optional[dict]
    bau_modell_override: Optional[str]
    # Zusatz gegenueber der Plan-Liste: die Aufruf-CLI gehoert zum Modellnamen.
    # Die Live-Registry liefert (cli, model) — ein Modell mit falscher --cli waere ein
    # stiller Bruch, deshalb wird die CLI mitgefuehrt statt weggelassen.
    bau_cli_override: Optional[str]
    bau_grund_override: Optional[str]  # Mit dem Override-Paar gesetzt und geleert.
    # --- W-KONT-GRAPH-S2-BAU-1, rein ADDITIV. Alt-Zustaende ohne die Felder
    #     gelten als None (fester Bau, keine Wahl-Lage). ---
    # Lage des letzten Wahl-Berichts ("gezogen"|"kein_modell_frei"), von
    # build_node JEDEM Bau-Lauf NEU gesetzt (None = kein Bericht dieser Runde:
    # fester Bau, Karten-Drift). `eskalation.classify` liest sie fuer die
    # terminale Lage BAU_KEIN_MODELL — ohne das Neu-Setzen liese sie einen
    # alten Wert stehen.
    bau_wahl_lage: Optional[str]
    # Optionale Rueckkehr eines leeren Kontos aus demselben Bau-Wahl-Bericht.
    bau_kontingent_bis: Optional[str]
    bau_kontingent_frueher_moeglich: bool
    # Anstehender Bau-Wechsel aus der Eskalation: {"art": "modell"|"konto",
    # "cli": ..., "model": ...} — die Art des Ausfalls und GENAU das gerade
    # ausgefallene Bau-Paar (keine wachsende Liste). build_node verbraucht den
    # Vermerk (argv --modellwahl bauer + --bau-ausschluss) und setzt ihn nach
    # dem Lauf zurueck; None = der naechste Bau ist fest.
    bau_wechsel_ausschluss: Optional[dict]
    pruefen_report: Optional[dict]
    audit_lauf_id: Optional[str]  # #3236: explizites Resume einer gesicherten Audit-Kennung
    eskalation_log: list
    abbruch_grund: Optional[str]
    lauf_start_ts: float
    eskalation_aktiv: bool
    # Zusatz gegenueber der Plan-Liste (belegt noetig, damit eskalation.py
    # subprozessfrei bleibt bzw. der Fingerabdruck greift):
    letzte_quelle: str          # welcher Knoten kehrte zurueck ("bau"|"test"|"pruefung")
    bau_meldung_ohne_ergebnis: bool  # #6303: terminale Meldung vor dem Test; je Runde neu
    pruef_bericht_fehlt: bool    # #6303: Pflichtbericht fehlt, kein Pruefer gestartet
    naechstes_ziel: str         # was der Eskalations-Knoten entschieden hat
    test_gate_ok: Optional[bool]  # Ergebnis _check_test_gate (braucht git)
    test_output_tail: list      # letzte nicht-leere pytest-Zeilen
    test_rot_namen: list        # #4779: pytest-IDs; optional in Alt-Checkpoints
    test_fremd_rot: list        # Nachgewiesen gleiches Rot auf dem Ausgangsstand.
    test_rot_block: list        # Fehlerblock des juengsten Testlaufs ([] bei Gruen); optional in Alt-Checkpoints
    # --- SYS-GRAPH-STUFE1 E2, rein ADDITIV: scharfes Test-Tor (opt-in). Fehlt
    #     das Feld (Alt-Aufrufer), gilt es als warn (falsy) — konservativ. ---
    test_tor_scharf: bool       # True = rotes/veraltetes Gate blockt den Exit
    # --- SYS-GRAPH-STUFE1 E3, rein ADDITIV: Vor-Bau-Gate (opt-in). Fehlt das
    #     Feld (Alt-Aufrufer) -> falsy -> reiner Durchlauf (heutiges Verhalten). ---
    plan_tor_scharf: bool          # True = Bauplatz wird VOR dem Bau geprueft
    plan_block_grund: Optional[str]  # gesetzt = Bauplatz unsauber, Lauf blockiert vor Bau
    # --- SYS-GRAPH-STUFE1 E4, rein ADDITIV: produktive Wellen hinter dem
    #     Invarianten-Tor. Fehlt `produktiv` (Alt-Aufrufer) -> falsy -> exakt
    #     die heutige `TEST-`-only-Reissleine. ---
    produktiv: bool                   # True = Nicht-TEST-Welle erlaubt (hinter dem Tor)
    invarianten_block_grund: Optional[str]  # gesetzt = produktiver Start/Runde blockiert
    # --- SYS-GRAPH-STUFE2 E2, rein ADDITIV + abschaltbar. Fehlt ein Feld
    #     (Alt-Aufrufer) -> falsy -> `--task-file` bleibt der Original-Pfad,
    #     argv byte-gleich zu vor E2. ---
    e2_rueckkanal_scharf: bool     # True = Pruef-Befund geht als abgeleitete Datei an den Bauer
    e2_maengel: list               # Maengel-Bloecke, ANHAENGEND ueber die Runden
    e2_task_file: Optional[str]    # Pfad der zuletzt abgeleiteten Auftragsdatei
    e2_report_fp: Optional[str]    # Inhalt des zuletzt angehaengten Audit-Reports
    e2_rot_block: list             # zuletzt geschriebener Abschnitt "Roter Test des letzten Laufs"; optional in Alt-Checkpoints
    # #5341: Entscheidung sperrt nur das Neustart-Erbe; Runden bleiben als Beleg.
    # Ein spaeterer Bau oder ein neues Audit-NO-GO hebt die Entscheidung auf.
    einwaende_entschieden: bool
    # --- SYS-GRAPH-STUFE2 E4, rein ADDITIV + abschaltbar. Fehlt ein Feld
    #     (Alt-Aufrufer) -> falsy -> `uebernahme_node` ist ein Durchlauf.
    #     **Praezisiert (Gegencheck-Runde 5, C-Befund):** byte-gleich sind der
    #     STATE und jede argv an ein Unterprogramm — NICHT der Lauf als Ganzes.
    #     Der Knoten haengt auch abgeschaltet in der Kette: ein zusaetzlicher
    #     Checkpoint entsteht, `_require_test_welle` laeuft ein weiteres Mal,
    #     und die Spur im Graph-Trace hat einen Schritt mehr. ---
    uebernahme_tor_scharf: bool          # True = Ablage-Ordner muss der getestete Arbeitsbaum sein
    uebernahme_block_grund: Optional[str]  # gesetzt -> Lauf endet VOR dem Test, nie gruen
    # Fassung 6 (Gegencheck R5): Beleg, dass ueberhaupt Tests LIEFEN.
    # None = nicht erhoben (Tor aus) · int = Zahl der ausgefuehrten Testfaelle
    # aus dem selbst angeforderten Bericht · -1 = Bericht fehlte/unlesbar.
    test_gelaufen_anzahl: Optional[int]
    # Fassung 9 (Gegencheck R8): MINDEST-Erwartung des AUFRUFERS. Nicht aus dem
    # getesteten Baum abgeleitet — das ist der ganze Punkt. Fehlt sie bei
    # scharfem Tor, blockt der Lauf (Begruendung: `e4_testbeleg_fehlt`).
    erwartete_tests: Optional[int]
    # Fassung 10 (Gegencheck R9): uebersprungene Faelle getrennt gefuehrt. Sie
    # zaehlen NICHT als ausgefuehrt — stehen aber im Block-Grund, damit die
    # Ursache eines zu kleinen Laufs sofort sichtbar ist.
    test_uebersprungen_anzahl: Optional[int]
    # --- SYS-FREMD-REPARATUR-01 W1 E3, rein ADDITIV. "exit-code" = der Knoten
    #     fuhr den Projekt-Befehl aus `ks-projekt.json` (kein pytest) und der
    #     Exit-Code ist der Beleg; die Zaehlung des JUnit-Berichts gibt es bei
    #     Node nicht. None (Alt-Aufrufer/pytest-Zweig) = alles wie vor E3. ---
    test_beleg_art: Optional[str]
    # --- SYS-GRAPH-STUFE2 E1, rein ADDITIV + abschaltbar. Fehlt ein Feld
    #     (Alt-Aufrufer) -> falsy -> `build_node` gibt wie bisher NUR
    #     `build_returncode` zurueck und der Fingerabdruck ist byte-gleich zum
    #     Stand vor E1 (eskalation.fingerprint haengt die Zutat nur an, wenn
    #     der Schwanz nicht leer ist). ---
    e1_bau_ausgabe_scharf: bool   # True = build_node hebt den Ausgabe-Schwanz auf
    build_output_tail: list       # letzte nicht-leere Zeilen aus stdout+stderr von build.py
    bau_bericht: str              # #3236 E9.2: volle Bau-Ausgabe fuer die Testfrage
    # --- SYS-GRAPH-STUFE2 E1b: ZWEI Felder, ZWEI Zwecke. `build_output_tail`
    #     oben bleibt die ungefilterte Roh-Sicht FUER MENSCHEN (sie nennt den
    #     echten Sicherungspfad und den Puls). `build_fehlergrund` ist die
    #     positiv ausgewaehlte Maschinen-Sicht — NUR dieses Feld wird gehasht.
    #     Derselbe Schalter steuert beide; er bleibt die Reissleine. ---
    build_fehlergrund: list       # positiv ausgewaehlte Grund-Zeilen (siehe _E1_GRUND_PRAEFIXE)
    # --- SYS-GRAPH-STUFE2 E3, rein ADDITIV + abschaltbar. Fehlt das Feld
    #     (Alt-Aufrufer) -> falsy -> die Gesamtlaufzeit-Grenze bricht ab wie
    #     vor E3. True -> sie MELDET nur; begrenzt wird ueber die Zaehler. ---
    e3_laufzeit_melder: bool      # True = Zeitgrenze meldet, statt abzubrechen
    # --- SYS-GRAPH-PLANPHASE-01 W-GRAPH-KNOTEN-STEUERUNG-1 (E1), rein ADDITIV:
    #     das Steuer-Profil je Lauf. Die Felder traegt der Faden; jedes
    #     Fortsetzen liest das Profil neu (Datei oder Startschalter) und
    #     schreibt die geloesten Werte in den Faden (Z8: Stellrad je Lauf,
    #     Treue G6). Fehlen die Felder (Alt-Aufrufer/Tests direkt) -> der
    #     Lauf-Kopf loest sie fail-closed auf (Vorgabe-Profil `standard`). ---
    steuer_profil_name: Optional[str]        # aktives Profil; Vorgabe `standard`
    steuer_profil_halt_vor: list             # Knoten, vor denen der Lauf haelt (aus Profil/Alias)
    steuer_profil_halt_nach: list            # Knoten, nach denen der Lauf haelt
    # SYS-PRUEF-MASS-01 W3: Stufe fuer Plan-/Audit-Prueferzahl und Einwand-Schwelle.
    # None = schwer; feste Halte und Kontra/Treue lesen die Stufe nicht.
    pruef_stufe: Optional[str]
    unter_schwelle: list  # W3: Plan-/Audit-Einwaende fuer die Bilanz, additiv im Alt-State
    # SYS-GRAPH-PFLEGE-01 E1: der gewaehlte Teil (`scripts/graph_teile.py`,
    # Felder von/bis/laeuft/ausgelassen/einstieg/ende_vor); None = Voll-Lauf.
    # Das Profil regelt nur noch Halte.
    teil: Optional[dict]
    # Nur Ausgangs-Kennung (run() setzt sie, nie im Faden): der Lauf steht am
    # Ende seines Teils vor diesem Knoten — kein Halt, Exit 0.
    teil_ende_vor: Optional[str]
    # Nur Ausgangs-Kennung (SYS-EINWAND-TRIAGE-01 W2-1): Klartext, warum der
    # Voll-Lauf vor `abschluss_node` endete (Bericht unlesbar).
    hinweis_teil_ende: Optional[str]
    # Nur Ausgangs-Kennung: der Teil war vor dem Lauf nicht fahrbar (Tafel-
    # Pruefung, `--von` beim Fortsetzen, `--vorfeld-tor aus` mit `--von`).
    teil_block_grund: Optional[str]
    # E2: der Teil enthaelt keinen Plan-Gegencheck und es gab kein
    # Plan-Dokument, dessen Pruefwert run() beim Start binden koennte —
    # Sicherung (v) gilt als erfuellt, laut gemeldet.
    freigabe_ausgelassen: bool
    antwort_halt_antwort: Optional[str]      # was beim Antwort-Halt hereinkam (woertlich)
    antwort_halt_grund: Optional[str]        # gesetzt = Antwort-Halt beendet den Lauf (kein Gegencheck)
    audit_halt_anlass: Optional[str]         # E2 #2221: gesetzt = belegtes Audit-NO-GO haelt vor dem Bau
    audit_nogo_wortlaut: list                # E2 #2221: Wortlaut je Pruefer (ungekuerzt) fuer die Halt-Frage
    audit_halt_weg: Optional[str]            # E2 #2221: Antwort am Audit-Halt: "bindet" | "go" (sonst None)
    audit_urteil_vermerk: Optional[str]      # E2 #2221: Router-Urteil "bindet nicht" samt Wortlaut (Log/Zustand)
    # --- R12 (V1c, Hans-Entscheid 2026-10-23): automatische Freigabe. ---
    # `freigegebener_plan_fp` setzt nur der Lauf selbst, NACH dem Plan-GC und
    # NUR bei den vier Bedingungen (R5) — gebunden an die gepruefte Fassung,
    # nicht an ein Hans-Ja. `freigabe_block_grund` = benanntes Ende vor dem
    # Bau (Vierer-Bedingungen nicht erfuellt). ---
    freigegebener_plan_fp: Optional[str]
    freigabe_block_grund: Optional[str]
    # Nur Ausgangs-Kennung (main/setzt run()), Faden-Wert ohne Steuer-Bedeutung:
    # nichtleer = der Lauf steht am statischen Profil-Haltepunkt (Exit 2).
    statisch_halt_vor: Optional[list]
    # --- Legat-Feld (W-GRAPH-WB2 -> Knoten-STEUERUNG): war das Bau-Go-Tor;
    #     unter diesem Key enden die Block-Gruende der Fortsetzen-Pruefung
    #     vor dem Bau (falscher Go-Wert, wartender Halt). ---
    bau_go_block_grund: Optional[str]  # gesetzt = der Lauf endet vor dem Bau
    # Ablageort der Checkpoint-Datenbank. None = Vorgabe `_checkpoint_db_pfad()`
    # (`_runtime/graph_checkpoints.sqlite` im Worktree).
    checkpoint_db: Optional[str]
    # --- Plan-Dokumente und Freigabe (Sicherung v). ---
    # Repo-relative Pfade der Plan-Dokumente; ihr Pruefwert bindet die Freigabe.
    plan_docs: list
    # Der nach dem Plan-Gegencheck gerechnete und am Profil-Halt gezeigte
    # Pruefwert; `pruefe_bau_freigabe` vergleicht ihn mit dem gebundenen Wert.
    erwarteter_plan_fp: Optional[str]
    plan_fp_bau: Optional[str]     # Plan-Fassung beim Eintritt in die Bau-Runde
    # Was am Profil-Halt gezeigt und von Hans bestaetigt wurde (`go:<fp>`).
    menschlich_bestaetigter_plan_fp: Optional[str]
    # --- W-GRAPH-WB3, rein ADDITIV + abschaltbar (Reissleine --vorfeld-tor,
    #     Vorgabe aus). Fehlt ein Feld (Alt-Aufrufer) -> falsy -> das Vorfeld
    #     wird nicht betreten, Knotenfolge und argv sind byte-gleich zu vor
    #     W-b3 (Hausmuster, vgl. E2-Reissleine bau_go_tor_scharf). ---
    vorfeld_tor_scharf: bool        # True = Kontra + Treue + Plan-GC VOR dem Bau
    vorfeld_block_grund: Optional[str]  # gesetzt = Vorfeld beendet den Lauf OHNE Bau (END)
    konzept_doc: Optional[str]     # explizit 'keins' erlaubt; nicht aus None ableiten
    hauptplan_doc: Optional[str]
    # B1 #1195: unbenutztes Feld, weil ein Alt-Checkpoint mit diesem Schluessel
    # unter einem Schema OHNE ihn beim --fortsetzen am Profil-Halt haengen bleibt
    # (Exit 2, build_returncode None; Beleg: test_alt_checkpoint_...). Keine Wirkung.
    treue_platz0: Optional[str]
    # W-RG-9 (Audit Runde 1): zwei unbenutzte Felder, weil ein vor dem Abbau gespeicherter Lauf sie im
    # Zustand traegt und beim --fortsetzen unter einem Schema OHNE sie am Profil-Halt haengen bleibt
    # (Exit 2, build_returncode None; Beleg: test_w_rg_9_gespeicherter_lauf_mit_alten_stellungsfeldern_...).
    # Keine Wirkung, nichts liest oder schreibt sie.
    selbstlauf_start: Optional[str]
    selbstlauf_marke: Optional[int]
    plandoc_schreibmodell: Optional[str]  # erst vom wirklich gelaufenen Knoten
    treue_returncode: Optional[int]
    treue_report: Optional[dict]
    treue_geprueft_von: Optional[str]
    treue_vermerk: Optional[str]
    treue_berichte: Optional[str]
    treue_platz0_modell: Optional[str]
    treue_ausfall_vermerk: Optional[str]
    treue_ausfall_ueberholt: Optional[bool]
    treue_entfaellt_grund: Optional[str]
    kontra_returncode: Optional[int]    # Exit der Kontra-Station (0/1/3, kein GO/NO-GO-Urteil)
    kontra_report: Optional[dict]       # voller kontra.py-JSON-Befund (angriffs_datei/auswertbar/gegencheck)
    kontra_angriffe: list               # auswertbare KONTRA-BEFUND-Zeilen (Form, kein Inhaltsurteil)
    kontra_angriffe_vermerk: Optional[str]
    kontra_versuche: list
    # #3187 W5: Kommentar-ID der Pruef-Kommentare dieses Fadens (Nachtrag der Antwort);
    # None = in diesem Faden nicht gesendet oder gh nannte keinen Kommentar-Link.
    kontra_pruef_kommentar: Optional[str]
    treue_pruef_kommentar: Optional[str]
    plan_gc_pruef_kommentar: Optional[str]
    plan_gc_report: Optional[dict]      # aggregierter Plan-Gegencheck-Befund (laeufe je Plan-Doc)
    plan_gc_verdikte: list              # Einzel-Verdikte "cli/model: VERDIKT" — NIE der Gesamt-Exit
    plan_gc_bindend: Optional[str]      # wortlaut eines begruendeten Einzel-NO-GO (setzt END)
    plan_gc_router_urteil: list         # NO-GO mit Begruendungstext oder ohne
    # Begründung im Befund (reines Parser-NO-GO, E7; nicht bindend) je Pruefer
    # (Wortlaut) -> Antwort-Halt, Router-Urteil
    plan_gc_ausfall_vermerk: Optional[str]  # "geprueft von N von Sollzahl"-Vermerk (Regel 6), sichtbar im benannten Ende vor dem Bau
    # SYS-GRAPH-PFLEGE-01 E4 (#2223): Wert fuer die Marke `Füllstand: <wert>` in den vom Graphen
    # geschriebenen Pruef-Kommentaren; None = offene Marke (Router misst am Stopp). Setzt E5 (#2224).
    fuellstand: Optional[str]
    # E5 (#2224): Audit-NO-GOs ueber alle Runden (`pruefen_report` wird je Runde ersetzt);
    # additiv, Alt-Zustand ohne Feld = leer.
    audit_nogos: list
    # E5 (#2224, Runde 6): die Pruefer-Modelle ALLER Audit-Runden des Laufs (additiv gesammelt,
    # je {"cli", "model"}); Alt-Zustand ohne Feld = leer. `pruefen_report` wird je Runde ersetzt,
    # die Modelle frueherer GO-Runden gehen sonst verloren.
    audit_modelle: list
    # E5 (#2224): Lauf-Kennzeichen, nur von `main`/`run` gesetzt; ohne es schreibt der Graph
    # keine `Uebergabe.md` (Schreib-Sperre fuer direkte Knoten-Aufrufe).
    uebergabe_lauf: Optional[bool]
    # --- SYS-DOCWACHT-01 BW5-8, rein ADDITIV. `docwacht_notausgang` = Grund
    #     aus der Startoption, von kontra_node/treue_node/gegencheck_node
    #     durchgereicht (der Graph setzt ihn nie selbst; None = argv byte-
    #     gleich zu vorher). `docwacht_halt` = das Vorfeld endete an einem
    #     Bauplan-Waechter-Halt (benannter Halt, kein Pruefer-Ausfall). ---
    docwacht_notausgang: Optional[str]
    hans_go: Optional[str]  # W-HAERTE-B: nur durchreichen, nie selbst erzeugen.
    docwacht_halt: bool
    # --- W-b6 (SYS-GRAPH-PLANPHASE-01), rein ADDITIV. True = ein NEUER Lauf
    #     darf einen wartenden Halt (Antwort-Halt oder statischer Profil-Halt)
    #     derselben welle_id AUSDRUECKLICH
    #     verwerfen (Faden raeumen, neu anfangen). Fehlt das Feld
    #     (Alt-Aufrufer) -> falsy -> ein Zweitstart von vorn auf einem
    #     wartenden Faden wird LAUT abgewiesen (Bauteil 4). ---
    halt_verwerfen: bool
    # --- W-GRAPH-B7 (W-b7), rein ADDITIV + abschaltbar. `plan_auftrag` = Pfad
    #     der Auftrags-Datei fuer den Plan-Schreib-Knoten (None = Knoten wird
    #     nicht betreten, Knotenfolge und argv byte-gleich zu vor W-b7). ---
    plan_auftrag: Optional[str]
    plan_modell: Optional[str]
    plan_modell_grund: Optional[str]
    # E12 rein ADDITIV (Alt-Checkpoints ohne Feld = heute).
    beispiel_lauf: bool
    beispiel_auftrag: Optional[str]
    beispiel_tests: list
    beispiel_cli: Optional[str]
    beispiel_model: Optional[str]
    beispiel_runde: int
    beispiel_rueckweg: bool
    beispiel_block_grund: Optional[str]
    beispiel_zeilen_ersetzen: bool  # Vorlage traegt schon Test-/Abnahme-Zeilen.
    beispiel_abnahme_offen: bool
    beispiel_zeilen: list
    beispiel_test_zeilen: list
    beispiel_abnahme_ziffer: Optional[str]
    beispiel_plan_rest: Optional[dict]
    beispiel_geprueft_von: Optional[int]
    beispiel_ausfall_vermerk: Optional[str]
    beispiel_pruefer_wortlaut: list
    beispiel_nogo_wortlaut: list
    beispiel_form_hinweise: list
    beispiel_berichte: list
    plandoc_block_grund: Optional[str]      # gesetzt = plandoc_node beendet den Lauf OHNE Kontra/Bau (END)
    plandoc_returncode: Optional[int]       # Rueckgabewert des build.py-Aufrufs (Plan-Schreiben)
    plandoc_befund: Optional[str]           # Kurz-Befund (letzte stderr-Zeilen bzw. Form-Befund)
    # --- W-GRAPH-ABSCHLUSS-KNOTEN-1 E3: Speichern und Abschluss. ---
    bau_commits: int                        # Commits dieses Laufs auf dem Ticket-Zweig
    commit_block_grund: Optional[str]       # gesetzt = Lauf endet vor dem Test
    commit_schaden: bool                   # roter Commit-Inhalt -> Reparatur mit alten Bau-Start-Marken
    # --- Ticket #1266, rein ADDITIV (Alt-Checkpoints ohne Feld = heute). ---
    kern_budget_go: Optional[str]           # Hans' Go-Wortlaut "<JJJJ-MM-TT> <Wortlaut>" (--kern-budget-go); None = keine Go-Zeile
    bau_start_head: Optional[str]           # HEAD beim Eintritt der laufenden Bau-Runde; None = nicht gemessen
    bau_commits_vor_runde: Optional[int]    # #1528: `bau_commits` beim Eintritt der Bau-Runde; None = nicht gemessen
    bau_werkzeug_ausfall: Optional[str]      # #6048: nativer Pi-Sperrbeleg, kein Bauer-Freitext
    bau_meldung: Optional[str]              # #1528: Bauer-Meldung (files [] + Bericht, build.py Exit 3); None = keine
    bau_meldung_art: Optional[str]          # #4779: leer/blockiert/""; fehlender Schluessel = Zustand vor dem Feld
    bau_adapter_abbruch: Optional[str]      # #3340: Adapter-Abbruchgrund dieser Runde; None = unbekannt
    bau_start_stand: Optional[dict]         # #1861: {Pfad: Fingerabdruck} der beim Bau-Start schon geaenderten Pfade; None = nicht gemessen
    umfang_erststand: Optional[dict]        # W2: Block-Pfade am Anfang der ersten Runde dieser Welle
    abschluss_ergebnis: Optional[str]       # "gelandet" | "nachzug_offen"
    abschluss_exit: Optional[int]           # Exit von `landen`, wird nie durchgereicht
    abschluss_block_grund: Optional[str]    # gesetzt = nicht gelandet, Graph-Exit 1
    # --- SYS-GRAPH-PFLEGE-01 E1 (Ticket #2220), rein ADDITIV. ---
    antwort_halt_anlass: Optional[str]      # Anlass der Antwort-Halt-Frage (Regel / Urteil / Beispiel); None = kein Halt
    regel_go: Optional[str]                 # Hans' Go-Wortlaut am Regel-Halt (4) (--regel-go); None = fehlt, der Halt oeffnet nicht
    halte_h4: str
    halte_beispiele: str
    tafel_gilt: bool                        # #3177: `--tafel-gilt` des Laufs; `abschluss_node` reicht ihn an `landen` weiter
    halte_h4_herkunft: str
    regel_protokoll_geschrieben: bool
    regel_protokoll_fp: str | None
    regel_protokoll_marke_offen: bool
    # Audit-Einwand #2220 (Nachbesserung): der Fingerabdruck des am Regel-Halt
    # GEZEIGTEN Diffs steht VOR dem Halte-Aufruf im Zustand (erster Durchlauf
    # ueber die Selbstkante; Zustands-Rueckgabe ist keine Nebenwirkung). Beim
    # Fortsetzen vergleicht der Knoten ihn mit dem neu gerechneten Wert.
    regel_halt_fp: Optional[str]            # None = kein Fingerabdruck-Durchlauf am Regel-Halt pending


def _ist_test_welle(welle_id) -> bool:
    """Wegwerf-Welle? (Praefix-Pruefung an EINER Stelle, statt verstreut.)"""
    return bool(welle_id) and str(welle_id).startswith(TEST_WELLE_PREFIX)


# --------------------------------------------------------------------------- #
# SYS-GRAPH-STUFE1 E4 — Produktiv-Invarianten-Tor (fail-closed); seit
# W-GRAPH-ABSCHLUSS-KNOTEN-1 E2 auf den Ticket-Ordner umgebaut.
#
# Die `TEST-`-Sperre wird NICHT ersatzlos geoeffnet: eine Nicht-`TEST-`-Welle
# kommt nur durch, wenn ALLE ACHT Sicherungen belegt greifen — bei JEDEM
# produktiven Start UND vor JEDER Schleifenrunde (jeder Knoten ruft
# `_require_test_welle(welle_id, state)`; die Knoten laufen pro Runde erneut).
#
#   (i)   Planungs-Station aktiv        -> plan_tor_scharf
#   (ii)  Test-Tor scharf               -> test_tor_scharf
#   (iii) Pruef-/Abbruch-Tor blockierend-> eskalation_aktiv (der NO-GO->Abbruch-
#                                          Weg ist die Eskalation; aus = kein Tor)
#   (iv)  Ticket-Zweig: der Arbeitsordner steht auf `ticket/<nr>-<kurz>`, <nr>
#         passt zu welle_id `ticket-<nr>` und zum Ordnernamen
#   (v)   Bau-Freigabe: der gebundene Plan-Pruefwert gilt noch auf der Platte
#   (vii) Rueckkanal Pruefung->Bau scharf     -> e2_rueckkanal_scharf
#   (viii)Bau-Ausgabe wird aufgehoben         -> e1_bau_ausgabe_scharf
#   (ix)  Laufzeit-Grenze meldet statt Abbruch-> e3_laufzeit_melder
#
# Eine (vi) gibt es seit E2 nicht mehr; die Nummern bleiben, damit Meldungen
# und Papiere dieselben Namen behalten. (vii)/(viii)/(ix) sind
# SYS-GRAPH-INBETRIEBNAHME-01 W1: die drei Phase-1-Faehigkeiten sind
# Startbedingung, nicht mehr optionaler Schalter.
#
# (iv) und (v) lesen nur den Arbeitsordner (`git rev-parse`, Plan-Dokumente auf
# der Platte); der Graph schreibt dafuer nichts. Wer gleichzeitig dieselbe
# Datei aendert, sieht der Graph nicht — Konflikte loest `ticket_sitzung
# landen` beim Landen (Bauplan W-GRAPH-ABSCHLUSS-KNOTEN-1, Abschnitt "Was aus
# dem Graphen entfaellt").
# Einzel-Tor-Abschaltung (--test-tor warn, --plan-tor warn, --eskalation off)
# bleibt damit automatisch auf `TEST-`-Wellen beschraenkt: produktiv reisst sie
# das Tor und der Lauf bricht ab.
# --------------------------------------------------------------------------- #


def _plan_pruefwert(wurzel, plan_docs) -> tuple:
    """Seam fuer Tests: der EINE Weg zum Plan-Pruefwert.

    Holt `plan_fingerprint` aus `plan_fingerprint.py` (dort wohnt die Rechnung
    seit W-ABBAU-3 E1; der Graph kopiert sie nicht). Rueckgabe unveraendert:
    (fp | None, grund, anzeige)."""
    import plan_fingerprint  # noqa: E402  (scripts/ steht seit dem Modulkopf im Suchpfad)
    return plan_fingerprint.plan_fingerprint(str(wurzel), list(plan_docs or []))


def ticket_nr_aus_ordner(wurzel) -> tuple:
    """(nr, "") fuer einen Ticket-Ordner, sonst (None, Klartext-Grund).

    Ticket-Ordner heisst: HEAD von `wurzel` ist `ticket/<nr>-<kurz>` (Praefix aus
    `ticket_sitzung.ZWEIG_PRAEFIX`, dort entsteht der Zweig) und der Ordner
    heisst unter `<Hauptordner>.worktrees/` weiterhin `<nr>`. Ausserhalb dieses
    Daches genuegt unter POSIX der Ticket-Zweig; unter Windows
    bleibt der Ordnervergleich ueberall scharf. Gelesen wird nur mit
    `git rev-parse`. Dieselbe Funktion nutzen Sicherung (iv) und der Starter."""
    import ticket_sitzung  # noqa: E402  (nur die Konstante; Datei unveraendert)
    try:
        lauf = subprocess.run(
            ["git", "-C", str(wurzel), "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
    except OSError as exc:
        return None, "Zweig in %s nicht lesbar (%s)" % (wurzel, exc)
    if lauf.returncode != 0:
        return None, ("Zweig in %s nicht lesbar (git rev-parse: %s)"
                      % (wurzel, (lauf.stderr or "").strip()))
    zweig = lauf.stdout.strip()
    treffer = re.match(r"^%s(\d+)-.+$" % re.escape(ticket_sitzung.ZWEIG_PRAEFIX), zweig)
    if not treffer:
        return None, ("Zweig %r ist kein Ticket-Zweig %s<nr>-<kurz>"
                      % (zweig, ticket_sitzung.ZWEIG_PRAEFIX))
    nr = treffer.group(1)
    pfad = str(wurzel)
    daecher = []
    if os.name != "nt":
        # Pruefe den tatsaechlichen Ort, auch bei relativen Pfaden/Symlinks. Altes und neues Dach.
        pfad = os.path.realpath(pfad)
        try:
            alt = _wurzeln.systemorte().arbeitsordner_dach
            neu = _wurzeln.neues_dach(_wurzeln.CODE_ORDNERNAME)
        except _wurzeln.WurzelFehler as exc:
            return None, str(exc)
        daecher = [os.path.realpath(d).replace("\\", "/").rstrip("/") + "/"
                   for d in (_wurzeln.DEFAULT_MAIN_ROOT + ".worktrees", alt, neu) if d]
    ordner = os.path.basename(os.path.normpath(pfad))
    norm = pfad.replace("\\", "/").rstrip("/")
    if (os.name == "nt" or norm.startswith(tuple(daecher))) and ordner != nr:
        return None, ("Ordnername %r passt nicht zur Ticket-Nummer %s aus Zweig %r"
                      % (ordner, nr, zweig))
    return nr, ""


def pruefe_ticket_zweig(state) -> tuple:
    """(iv) Der Arbeitsordner steht auf dem Zweig DIESES Tickets.

    welle_id muss `ticket-<nr>` sein, HEAD `ticket/<nr>-<kurz>`; unter dem
    KS-Ticket-Dach muss auch der Ordner `<nr>` heissen.
    Wechselt der Zweig mitten im Lauf, faellt das vor dem naechsten Unterprozess
    auf (jeder Knoten prueft erneut). Fail-closed: unlesbar ist ein NEIN."""
    try:
        wurzel = arbeits_wurzel(state)
    except WurzelAngabeFehler as exc:
        return False, "Zweig nicht pruefbar (%s)" % exc
    nr, grund = ticket_nr_aus_ordner(wurzel)
    if nr is None:
        return False, "falscher Zweig — %s" % grund
    erwartet = "ticket-%s" % nr
    if state.get("welle_id") != erwartet:
        return False, ("Zweig gehoert zu %s, dieser Lauf ist %r"
                       % (erwartet, state.get("welle_id")))
    return True, ""


PLAN_GEAENDERT_TEXT = "Plan seit der Prüfung geändert"


def pruefe_bau_freigabe(state) -> tuple:
    """(v) Bau-Freigabe an die GEPRUEFTE Planfassung gebunden (R12).

    Gebunden ist `menschlich_bestaetigter_plan_fp` (Go am Profil-Halt) oder
    `freigegebener_plan_fp` (automatische Freigabe nach dem Plan-Gegencheck).
    Fehlt beides: NEIN. Ist ein Pruefwert gezeigt (`erwarteter_plan_fp`) und
    weicht der gebundene ab: NEIN. Danach wird der Pruefwert der Plan-Dokumente
    auf der Platte neu gerechnet; weicht er ab, wurde der Plan nach der Pruefung
    geaendert. Fail-closed: Ausnahme oder nicht berechenbar ist ein NEIN."""
    plan_fp = str(state.get("menschlich_bestaetigter_plan_fp")
                  or state.get("freigegebener_plan_fp") or "").strip()
    if not plan_fp and state.get("freigabe_ausgelassen"):
        # SYS-GRAPH-PFLEGE-01 E2: Teil ohne Plan-Gegencheck und ohne
        # Plan-Dokument — nichts, dessen Aenderung im Lauf zu pruefen waere;
        # run() hat das beim Start laut gemeldet.
        return True, ""
    if not plan_fp:
        return False, ("keine Bau-Freigabe gebunden (weder bestaetigter noch "
                       "freigegebener Plan-Pruefwert)")
    erwartet = str(state.get("erwarteter_plan_fp") or "").strip()
    if erwartet and plan_fp != erwartet:
        return False, ("bestaetigter Plan-Pruefwert %s weicht vom gezeigten %s ab"
                       % (plan_fp, erwartet))
    try:
        fp, grund, _anzeige = _plan_pruefwert(plan_wurzel(state),
                                              state.get("plan_docs") or [])
    except Exception as exc:  # fail-closed: Ausnahme ist ein NEIN
        return False, "Plan-Pruefwert nicht berechenbar (Ausnahme: %s)" % exc
    if fp is None:
        return False, "Plan-Pruefwert nicht berechenbar (%s)" % grund
    if fp != plan_fp:
        return False, ("%s (gebunden %s, auf der Platte %s)"
                       % (PLAN_GEAENDERT_TEXT, plan_fp, fp))
    return True, ""


def plan_bruch_allein(state) -> Optional[str]:
    """Ticket #1863: die (v)-Meldung, wenn (v) die EINZIGE gerissene Sicherung
    eines produktiven Laufs ist und der Plan geaendert wurde; sonst `None`.

    Nur dann darf `uebernahme_node` den fertigen Bau sichern und benannt
    halten. Jede andere Lage (Test-Welle, nicht produktiv, zweite Sicherung
    gerissen, (v) aus anderem Grund) bleibt beim harten Abbruch von
    `_require_test_welle`; was `pruefe_*` fail-closed als `False` liefert,
    bleibt ein `False`."""
    if _ist_test_welle(state["welle_id"]) or not state.get("produktiv"):
        return None
    frei_ok, grund = pruefe_bau_freigabe(state)
    if frei_ok or not grund.startswith(PLAN_GEAENDERT_TEXT):
        return None
    ok, gesamt = pruefe_invarianten(state)
    if ok is False and gesamt == "Produktiv-Invarianten-Tor: (v) " + grund:
        return grund
    return None


def pruefe_schalter_invarianten(state) -> tuple:
    """Schalter-Invarianten (i)(ii)(iii)(vii)(viii)(ix) — nur die Schalter,
    KEIN Zweig (iv) und KEINE Freigabe (v).
    Liefert (True, "") oder (False, pipe-separierter Klartext-Grund).

    Fail-closed in jedem Zweig: fehlendes Feld ist ein NEIN, nie ein stilles Ja."""
    gruende = []
    if not state.get("plan_tor_scharf"):
        gruende.append("(i) Planungs-Station nicht aktiv (plan_tor_scharf aus)")
    if not state.get("test_tor_scharf"):
        gruende.append("(ii) Test-Tor nicht scharf (test_tor_scharf aus)")
    if not state.get("eskalation_aktiv"):
        gruende.append("(iii) Pruef-/Abbruch-Tor nicht blockierend (eskalation_aktiv aus)")
    if not state.get("e2_rueckkanal_scharf"):
        gruende.append("(vii) Rueckkanal Pruefung->Bau nicht scharf (e2_rueckkanal_scharf aus)")
    if not state.get("e1_bau_ausgabe_scharf"):
        gruende.append("(viii) Bau-Ausgabe wird nicht aufgehoben (e1_bau_ausgabe_scharf aus)")
    if not state.get("e3_laufzeit_melder"):
        gruende.append("(ix) Laufzeit-Grenze bricht ab statt zu melden (e3_laufzeit_melder aus)")
    if gruende:
        return False, " | ".join(gruende)
    return True, ""


def pruefe_lauf_invarianten(state) -> tuple:
    """Lauf-Invarianten (iv) Ticket-Zweig + (v) Bau-Freigabe.
    Liefert (True, "") oder (False, pipe-separierter Klartext-Grund).

    Fail-closed in jedem Zweig: fehlendes Feld, unlesbarer Zweig oder eine
    geworfene Ausnahme sind ein NEIN, nie ein stilles Ja."""
    gruende = []
    zweig_ok, zweig_grund = pruefe_ticket_zweig(state)
    if not zweig_ok:
        gruende.append("(iv) %s" % zweig_grund)
    frei_ok, frei_grund = pruefe_bau_freigabe(state)
    if not frei_ok:
        gruende.append("(v) %s" % frei_grund)
    if gruende:
        return False, " | ".join(gruende)
    return True, ""


def pruefe_invarianten(state) -> tuple:
    """Alle acht Sicherungen — Komposition aus Schaltern + Lauf.
    Liefert (True, "") oder (False, Klartext-Grund).

    Fail-closed in jedem Zweig: fehlendes Feld, unlesbarer Zweig oder eine
    geworfene Ausnahme sind ein NEIN, nie ein stilles Ja."""
    alle_gruende = []
    schalter_ok, schalter_grund = pruefe_schalter_invarianten(state)
    if not schalter_ok:
        alle_gruende.append(schalter_grund)
    lauf_ok, lauf_grund = pruefe_lauf_invarianten(state)
    if not lauf_ok:
        alle_gruende.append(lauf_grund)
    if alle_gruende:
        return False, "Produktiv-Invarianten-Tor: " + " | ".join(alle_gruende)
    return True, ""


def _require_test_welle(welle_id: str, state=None, phase=None) -> None:
    """Reissleine: harter Stop, wenn welle_id keine Wegwerf-Test-Welle ist.
    Wird VOR jedem subprocess-Aufruf geprueft (auch innerhalb der Knoten,
    nicht nur beim CLI-Einstieg) — so kann kein Aufrufweg daran vorbei.

    SYS-GRAPH-STUFE1 E4: die Sperre ist kontrolliert geoeffnet — eine
    Nicht-`TEST-`-Welle kommt NUR durch, wenn `state["produktiv"]` gesetzt ist
    UND die geforderten Invarianten belegt sind (fail-closed). Ohne `state`
    (Alt-Aufrufer, Ein-Argument-Aufruf) gilt unveraendert `TEST-`-only.

    phase:
      None / "voll"  — alle acht Sicherungen (Default, waehrungsneutral)
      "schalter"     — nur Schalter-Invarianten (i-iii, vii-ix), ohne (iv)/(v)
    """
    if _ist_test_welle(welle_id):
        return
    if state is not None and state.get("produktiv"):
        if phase == "schalter":
            ok, grund = pruefe_schalter_invarianten(state)
        else:
            ok, grund = pruefe_invarianten(state)
        if ok:
            return
        raise RuntimeError(
            f"Produktiv-Invarianten-Tor: welle_id={welle_id!r} laeuft produktiv, "
            f"aber eine Sicherung fehlt — Abbruch vor jedem subprocess-Aufruf. "
            f"{grund}"
        )
    raise RuntimeError(
        f"Reissleine: welle_id={welle_id!r} beginnt nicht mit "
        f"{TEST_WELLE_PREFIX!r}. Dieser Prototyp darf ausschliesslich "
        f"gegen Wegwerf-Test-Wellen laufen — Abbruch vor jedem "
        f"subprocess-Aufruf."
    )


# --------------------------------------------------------------------------- #
# SYS-GRAPH-STUFE2 E2 — Rueckkanal Pruefung -> Bau (opt-in, `e2_rueckkanal_scharf`).
#
# IST vor E2: `pruefen_node` legt den vollen Befund als `pruefen_report` in den
# State (`:583-588`), aber `build_node` reicht ihn NICHT weiter — eine
# Nachbesserungs-Runde baut mit wortgleich demselben Auftrag. Der Bauer weiss
# also nicht, was der Pruefer bemaengelt hat. Gemessener Schaden im Erstlauf:
# eine komplette wiederholte Bau-Runde ohne neues Wissen.
#
# DREI HARTE BEDINGUNGEN (Bauplan Schicht 3 Ebene B):
#   1. Die Original-Auftragsdatei wird NIE ueberschrieben. Die abgeleitete Datei
#      entsteht daneben, mit Runden-Nummer im Namen.
#   2. Anhaengen, nicht ersetzen: die Maengel der Runde n kommen ZUSAETZLICH zu
#      denen aus n-1 — sonst behebt Runde 3 Mangel B und bricht Mangel A neu auf.
#   3. Fail-soft, eng gefasst: ist der Bericht unlesbar oder leer, wird KEINE
#      abgeleitete Datei geschrieben und `--task-file` bleibt der Original-Pfad.
#      Zugesichert ist NUR: E2 steht dem Lauf nicht im Weg. NICHT zugesichert
#      ist, dass der Lauf weitergeht — das entscheidet die Klassifizierung
#      (`eskalation.classify`), die E2 nicht anfasst.
#
# QUELLE DES BEFUNDS — am Erstlauf korrigiert (Kontra-Pruefung, Bauplan Schicht 2):
# Massgeblich ist der `raw_output` JEDES Findings, nicht `blockers`. Im echten
# Erstlauf (archivierte `state.json` von W-GRAPH-ERSTLAUF-1) tragen beide
# findings `blockers: []`, waehrend die 14 Fundstellen im `raw_output` stehen
# (1.772 Zeichen) — `gegencheck.extract_verdict` (`gegencheck.py:698-702`) fuellt
# `blockers` nur bei passendem Ausgabe-Format. Wer nur `blockers` weiterreicht,
# baut eine WIRKUNGSLOSE Etappe. `blockers` wird vorangestellt, wenn gefuellt,
# ist aber nie die alleinige Quelle.
# --------------------------------------------------------------------------- #

E2_TRENNER = "=" * 74

# W-AR-8: Satz vor dem ungekuerzten Wortlaut, sobald etwas gestrichen ist.
GC_WORTLAUT_HINWEIS = ("Von der Gegenprüfung gestrichene Einwände stehen noch im "
                       "Wortlaut des Prüfers; sie sind darin nicht umzusetzen.")


def _gc_gestrichen(finding) -> dict:
    """W-AR-8: Einwand -> Grund fuer die von der Gegenpruefung gestrichenen."""
    unter = finding.get("unter_schwelle")
    if not isinstance(unter, list):
        return {}
    return {str(e.get("einwand") or "").strip(): str(e.get("grund"))
            for e in unter
            if isinstance(e, dict) and str(e.get("einwand") or "").strip()
            and "Gegenprüfung:" in str(e.get("grund") or "")}


def _gc_ohne_gestrichene(texte, gestrichen) -> list:
    """`texte` ohne die gestrichenen Einwaende; Listenzeichen zaehlen nicht."""
    if not gestrichen:
        return list(texte)
    from audit_code_review import ohne_listenzeichen
    weg = {ohne_listenzeichen(e) for e in gestrichen}
    return [t for t in texte if ohne_listenzeichen(t) not in weg]


def _gc_gestrichen_zeilen(gestrichen) -> list:
    return ["Gestrichen, nicht umsetzen: %s (%s)" % paar for paar in gestrichen.items()]

# Zaehler fuer die Namen der Zwischendateien (s. `_e2_schreibe_atomar`): PID
# allein reicht nicht, wenn derselbe Prozess zweimal schreibt.
_E2_TMP_ZAEHLER = 0


def e2_maengel_block(report, runde: int) -> Optional[str]:
    """Ein Maengel-Block aus EINEM `pruefen_report`, oder None (fail-soft).

    None heisst: dieser Bericht traegt nichts Weitergebbares. Genau vier Faelle
    fuehren dorthin — kein Bericht · `parse_fehler` (`_parse_report`, `:551`) ·
    keine/unbrauchbare `findings` · alle Findings ohne verwertbaren Text. In
    allen vier Faellen entsteht KEINE abgeleitete Datei (Bedingung 3).
    """
    if not isinstance(report, dict) or report.get("parse_fehler"):
        return None
    findings = report.get("findings")
    if not isinstance(findings, list) or not findings:
        return None

    def ohne_file_links(text):
        return re.sub(r"\[([^\]]*)\]\((?:<file:(?://)?(/[^>]+)>|"
                      r"file:(?://)?(/(?:[^()]|\([^()]*\))*))\)",
                      lambda m: "%s (`%s`)" % (
                          m.group(1), re.sub(r"^/(?=[a-z]:/)", "", m.group(2) or m.group(3),
                                             flags=re.IGNORECASE)),
                      text, flags=re.IGNORECASE)

    teile = []
    for f in findings:
        if not isinstance(f, dict):
            continue
        kopf = "%s / %s — Verdikt: %s" % (
            f.get("cli") or "?", f.get("model") or "?", f.get("verdict") or "?")
        # Typ-Wache: `blockers` kommt aus fremdem JSON. Ein Skalar (z.B. `7`)
        # oder ein String waere iterierbar bzw. nicht iterierbar und haette die
        # Fail-soft-Zusicherung gebrochen — belegt im Gegencheck 2026-08-06
        # (`TypeError` statt weichem Ruecklauf).
        rohe_blocker = f.get("blockers")
        if not isinstance(rohe_blocker, (list, tuple)):
            rohe_blocker = []
        blocker = [str(b).strip() for b in rohe_blocker if str(b).strip()]
        # Gleiche Typ-Wache fuer `einwaende` (Audit-Einwaende aus dem
        # abgeschnittenen Rohtext). Sonst erreicht ein `EINWAND:`-Fund den
        # Bauer nicht, obwohl er den Neubau ausloest.
        rohe_einwaende = f.get("einwaende")
        if not isinstance(rohe_einwaende, (list, tuple)):
            rohe_einwaende = []
        einwaende = [str(e).strip() for e in rohe_einwaende if str(e).strip()]
        gestrichen = _gc_gestrichen(f)
        blocker = _gc_ohne_gestrichene(blocker, gestrichen)
        rohwert = f.get("raw_output")
        roh = rohwert.strip() if isinstance(rohwert, str) else ""
        notiz = f.get("note")
        notiz = notiz.strip() if isinstance(notiz, str) else ""
        if not blocker and not einwaende and not roh and not notiz:
            continue                     # dieser Pruefer sagte nichts Lesbares
        stueck = [kopf]
        if notiz:
            # E2 #2221: eine Begruendung nur im Feld `note` erreicht den Bauer.
            stueck.append("Begruendung:")
            stueck.append("  %s" % notiz)
        if blocker:
            stueck.append("Blocker:")
            stueck += ["  - %s" % b for b in blocker]
        offen = _gc_ohne_gestrichene(einwaende, gestrichen)
        if offen:
            stueck.append("Einwaende:")
            stueck += ["  - %s" % e for e in offen]
        stueck += _gc_gestrichen_zeilen(gestrichen)
        if roh:
            # Der Rohtext ist die massgebliche Quelle (s. Modul-Kommentar oben).
            # Nur Rand-Whitespace und lokale Markdown-file:-Links werden
            # umgeformt; Pfad und Zeile bleiben lesbar, nichts wird gekuerzt.
            if gestrichen:
                stueck.append(GC_WORTLAUT_HINWEIS)
            stueck.append("Befund im Wortlaut:")
            stueck.append(roh)
        teile.append(ohne_file_links("\n".join(stueck)))

    if not teile:
        return None
    return "\n\n".join(
        ["## Befund der Pruefung — Runde %d" % runde] + teile)


def e2_abgeleiteter_pfad(original: str, runde: int) -> Optional[str]:
    """Pfad der abgeleiteten Datei NEBEN dem Original (Bedingung 1).

    None, wenn kein Original dasteht, der Pfad gar keinen Dateinamen traegt
    (`with_name` wirft dann `ValueError` — z.B. bei `C:/`), oder der abgeleitete
    Pfad auf das Original selbst zeigen wuerde. In allen drei Faellen wird lieber
    gar nichts geschrieben, als den Auftrag von Protokoll zu ueberschreiben."""
    if not original:
        return None
    try:
        p = Path(original)
        ziel = p.with_name("%s.e2-runde%d%s" % (p.stem, runde, p.suffix or ".md"))
    except (ValueError, OSError):
        return None
    if str(ziel) == str(p):
        return None
    return str(ziel)


def e2_ziel_sicher(ziel: str, original: str) -> bool:
    """Darf auf `ziel` geschrieben werden, ohne das Original zu treffen?

    Der Namensvergleich in `e2_abgeleiteter_pfad` reicht NICHT: existiert unter
    dem abgeleiteten Namen bereits ein **Alias** auf die Original-Datei (harter
    Link oder Symlink), schreibt ein `write_text` durch den Alias hindurch in
    den Auftrag von Protokoll. Am laufenden Code reproduziert (Gegencheck
    2026-08-06) — Bedingung 1 war damit verletzt.

    Verweigert wird deshalb bei einem existierenden Ziel, das (a) ein Symlink
    ist, (b) mehr als einen harten Link hat, oder (c) dieselbe Datei wie das
    Original ist. Ein gewoehnliches Ziel aus einem frueheren Lauf darf
    ueberschrieben werden — es ist unsere eigene abgeleitete Datei.

    Verweigerung ist fail-soft: es entsteht keine abgeleitete Datei, der Lauf
    baut mit dem Original-Auftrag weiter.
    """
    try:
        zp = Path(ziel)
        if not zp.exists() and not zp.is_symlink():
            return True
        if zp.is_symlink():
            return False
        if zp.stat().st_nlink > 1:
            return False
        return not os.path.samefile(ziel, original)
    except OSError:
        return False                     # nicht pruefbar -> nicht schreiben


def _e2_schreibe_atomar(ziel: str, inhalt: str) -> bool:
    """Schreibt `inhalt` nach `ziel`, ohne je durch einen Alias zu schreiben.

    Der Weg ist: neue Datei daneben anlegen (`os.open` mit `O_EXCL`, also nur
    wenn der Name frei ist), fuellen, dann per `os.replace` ueber den Zielnamen
    ziehen. `os.replace` ersetzt den NAMEN — liegt unter `ziel` ein harter Link
    oder Symlink auf die Original-Auftragsdatei, wird dieser Name geloest, nicht
    die Datei dahinter beschrieben.

    Das schliesst das Zeitfenster zwischen `e2_ziel_sicher` und dem Schreiben,
    in dem das Ziel ausgetauscht werden koennte (Gegencheck 2026-08-06, am Code
    reproduziert: `original_changed=True`). `e2_ziel_sicher` bleibt trotzdem
    stehen — es faengt den Fall frueher und sichtbar ab.

    Liefert True nur bei vollstaendig geschriebener Datei. Jeder Fehlschlag
    (`OSError`, `UnicodeError` — z.B. ein einzelnes Surrogat im Rohbericht, das
    sich nicht nach UTF-8 kodieren laesst) raeumt die halbe Datei weg und ist
    fail-soft: der Lauf baut mit dem Original-Auftrag weiter.

    **Aufgeraeumt wird NUR, was dieser Aufruf nachweislich selbst angelegt hat**
    (`selbst_angelegt`). Ohne diesen Merker loeschte der Fehlerpfad bei einer
    Namens-Kollision die FREMDE Datei, an der das exklusive Anlegen gerade
    gescheitert war — am Code reproduziert (Gegencheck 2026-08-06, Fassung 3).
    Derselbe Fehler war in `gegencheck.py:1428-1436` schon einmal gebaut und
    behoben; er steht als Bauart 1 in der Befund-Akte MEMO_Bau-Fehlerbilder.
    Der Name traegt zusaetzlich einen Zaehler, damit zwei Aufrufe im selben
    Prozess sich nicht gegenseitig blockieren.

    `newline=""` schaltet jede Zeilenenden-Uebersetzung ab — der Inhalt landet
    Zeichen fuer Zeichen so auf der Platte, wie er uebergeben wurde.
    """
    global _E2_TMP_ZAEHLER
    _E2_TMP_ZAEHLER += 1
    tmp = "%s.tmp%d_%d" % (ziel, os.getpid(), _E2_TMP_ZAEHLER)
    selbst_angelegt = False
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        # Ab hier ist die Datei nachweislich UNSERE — erst jetzt darf der
        # Fehlerpfad sie loeschen.
        selbst_angelegt = True
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
                fh.write(inhalt)
        except BaseException:
            os.unlink(tmp)
            selbst_angelegt = False
            raise
        os.replace(tmp, ziel)
        return True
    except (OSError, UnicodeError):
        if selbst_angelegt:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        return False


def e2_maengel_fortschreiben(state):
    """Audit-Report genau einmal anhaengen; alte Faden ohne Marke per Wortlaut."""
    maengel = list(state.get("e2_maengel") or [])
    marke = state.get("e2_report_fp")
    if state.get("letzte_quelle") != "pruefung":
        return maengel, False, marke
    report = state.get("pruefen_report")
    block = e2_maengel_block(report, len(maengel) + 1)
    if not block:
        return maengel, False, marke
    fp = hashlib.sha256(
        json.dumps(report, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()
    if fp == marke:
        return maengel, False, marke
    if not marke and maengel and block.partition("\n")[2] == maengel[-1].partition("\n")[2]:
        return maengel, False, fp
    maengel.append(block)
    return maengel, True, fp


def _e2_rot_block_zeilen(block) -> list:
    """Zeilen des Roten-Test-Abschnitts: vier Leerzeichen eingerueckt, gekappt.

    Die Einrueckung macht aus Testausgabe einen Markdown-Codeblock, damit
    Zeilen wie `## Bericht-Format` den Self-Check des Rundenbriefs nicht
    faelschlich erfuellen. Je Zeile auf `BAU_TAIL_ZEICHEN` gekappt mit
    sichtbarer Marke `BAU_TAIL_KAPPMARKE`.
    """
    formatiert = []
    for eintrag in (block or []):
        for zeile in str(eintrag).splitlines():
            ln = zeile.strip()
            if not ln:
                continue
            if len(ln) > BAU_TAIL_ZEICHEN:
                ln = ln[:BAU_TAIL_ZEICHEN] + BAU_TAIL_KAPPMARKE
            formatiert.append("    " + ln)
    return formatiert


def e2_auftrag_ableiten(state: GraphState) -> dict:
    """Baut die abgeleitete Auftragsdatei. Liefert die State-Updates (evtl. {}).

    Aufgerufen NUR aus `build_node`, und nur wenn der Schalter scharf ist oder
    der Router am Audit-Halt `bindet` geurteilt hat (E2 #2221). Der
    Schreibvorgang sitzt bewusst hier und nicht im `eskalation_node`: der bleibt
    die eine Stelle, die Zaehler/Stufe/Overrides fortschreibt, und ist frei von
    Datei-Seiteneffekten.

    Neuer Stoff kommt aus einer Pruef-Runde (`letzte_quelle == "pruefung"`) und
    aus dem roten Test des juengsten Testlaufs (`test_rot_block`). Der
    Pruef-Befund sammelt sich ANHAENGEND in `e2_maengel`; der rote Test steht
    als eigener Abschnitt „Roter Test des letzten Laufs" dahinter und NICHT in
    `e2_maengel` (die Laenge zaehlt Pruef-Runden). Hat sich dieser Block
    gegenueber dem zuletzt geschriebenen (`e2_rot_block`) geaendert, wird die
    Datei auch ohne neuen Pruef-Befund neu aus dem Original gebaut. Ist der
    Block leer und gibt es keine Maengel, gilt wieder der Original-Auftrag.
    """
    maengel, neuer_stoff, marke = e2_maengel_fortschreiben(state)
    updates: dict = {}
    if marke != state.get("e2_report_fp"):
        updates["e2_report_fp"] = marke
    if neuer_stoff:
        updates["e2_maengel"] = maengel

    rot_zeilen = _e2_rot_block_zeilen(state.get("test_rot_block"))
    zuletzt = list(state.get("e2_rot_block") or [])
    rot_geaendert = rot_zeilen != zuletzt

    if not maengel and not rot_zeilen:
        # Nichts abzuleiten: der Bauer bekommt wieder den Original-Auftrag,
        # nicht ein altes `e2_task_file` aus einer frueheren Runde.
        if state.get("e2_task_file"):
            updates["e2_task_file"] = None
        if zuletzt:
            updates["e2_rot_block"] = []
        return updates

    # Geerbte Maengel oder unveraenderter roter Block brauchen keine neue Datei,
    # solange eine bereits abgeleitete Datei dasteht.
    if not neuer_stoff and not rot_geaendert and state.get("e2_task_file"):
        return updates

    original = state.get("build_task_file") or ""
    runde = len(maengel) or 1
    ziel = e2_abgeleiteter_pfad(original, runde)
    if not ziel or not e2_ziel_sicher(ziel, original):
        return updates
    try:
        # BYTES lesen und selbst dekodieren, NICHT `read_text`: das schaltet
        # universal newlines ein und macht aus einem CRLF-Auftrag stillschweigend
        # einen LF-Auftrag — die Zusicherung „Original zeichengenau" waere dann
        # unwahr (Gegencheck 2026-08-06, Fassung 3, am Code reproduziert:
        # b"A\r\n\r\n" kam als "A\n\n" an).
        urtext = Path(original).read_bytes().decode("utf-8")
    except (OSError, UnicodeError):
        # Original nicht lesbar oder nicht als UTF-8 dekodierbar -> es gibt
        # keinen Auftrag zum Anreichern. Fail-soft: der Lauf geht mit dem
        # Original-Pfad weiter wie heute. (`UnicodeError` deckt
        # `UnicodeDecodeError` mit — im Gegencheck 2026-08-06 als ungefangener
        # Absturz belegt, weil nur `OSError` gefangen war.)
        return updates

    # Der Urtext geht ZEICHENGENAU voran — kein `rstrip`, keine Normalisierung.
    # Nur wenn er nicht auf einen Zeilenumbruch endet, kommt einer dazu, damit
    # der Trenner in einer eigenen Zeile steht (Gegencheck 2026-08-06: das
    # fruehere `rstrip("\n")` schluckte abschliessende Leerzeilen des Originals
    # und machte die Zusicherung „Original woertlich" unwahr).
    # BEWUSST benannt, kein stilles Verhalten: der Urtext behaelt SEINE
    # Zeilenenden (auch CRLF), der angehaengte Block schreibt LF. Eine Datei mit
    # gemischten Zeilenenden ist die Folge. Das ist der Preis dafuer, den
    # Auftrag von Protokoll nicht anzufassen — Alternative waere, den Urtext
    # umzuschreiben, und genau das ist verboten.
    kopf = urtext if urtext.endswith("\n") else urtext + "\n"
    teile = list(maengel)
    if rot_zeilen:
        teile.append("\n".join(
            ["## Roter Test des letzten Laufs"] + rot_zeilen))
    inhalt = kopf + "\n".join(
        ["", E2_TRENNER,
         "# Nachbesserung — was die Pruefung bemaengelt hat",
         "#",
         "# Der Auftrag darueber ist unveraendert. Die folgenden Befunde sind",
         "# ZUSAETZLICH zu erledigen; sie sammeln sich ueber die Runden an, ein",
         "# frueher Befund verfaellt nicht, weil ein spaeterer dazukam.",
         E2_TRENNER, ""] + teile) + "\n"
    if not _e2_schreibe_atomar(ziel, inhalt):
        return updates
    updates["e2_task_file"] = ziel
    updates["e2_rot_block"] = rot_zeilen
    return updates


def e1_ausgabe_schwanz(stdout, stderr) -> list:
    """SYS-GRAPH-STUFE2 E1 — die letzten nicht-leeren Zeilen aus `stdout`+`stderr`.

    Reine Funktion (kein State, kein Unterprozess), damit sie ohne Attrappe
    pruefbar ist.

    REIHENFOLGE stdout DANN stderr, bewusst: der vom Adapter benannte
    Abbruch-Grund (`kreist` · `still` · `kontingent_erschoepft` · `notbremse`)
    geht von `build.py` im Klartext auf **stderr** (`build.py:686` Adapter-Lauf /
    `:702` Modell-returncode, Wortlaut aus `adapter_puls.grund_text`). Er ist die
    wertvollste Zeile — bei knappem Fenster soll er drinbleiben, nicht
    herausfallen.

    ZEILENANGABE NACHGEZOGEN 2026-08-10 (`W-VORLAGE-BUILDPY-DRIFT`): hier stand
    `build.py:629-636`. Die AUSSAGE hielt, die FUNDSTELLE nicht — `build.py`
    wurde am selben Tag ZWEIMAL nach dem E1-Bau umgebaut (`SYS-BUILD-ENVELOPE-01`
    `bd109fec3`, `W-REPO-RUNTIME-A1b` `bc7afa4f1`), `:629` zeigt seither auf
    `_cmd_build_inner`. Zwei Aenderungen desselben Umbaus beruehren diese
    Funktion unmittelbar, ohne sie zu brechen:
      * `stdout` traegt jetzt EINE JSON-Zeile (`{"gemeldet":[…],"cli","model"}`,
        `build.py:69`/`:761`); die gemeldeten Pfade gehen auf **stderr**. Der
        Ringpuffer nimmt weiterhin die LETZTEN nicht-leeren Zeilen — bei einem
        Fehl-Lauf ueberwiegt damit stderr, und genau das ist gewollt.
      * Ein Bau-Auftrag an einen nicht schreibfaehigen CLI-Zweig bricht VOR dem
        Modell-Lauf mit **Exit 6** (`EX_UNFAEHIG`) ab (`SCHREIBFAEHIGE_CLIS`
        in `build.py`, heute opencode/claude/agy/pi). Fuer den Fingerabdruck ist das ein
        normaler `BAU_FEHLER` mit sehr kurzer Ausgabe — kein Sonderfall.

    ABWEICHUNG von `test_node` (`:1440-1444`), benannt statt still: dort wird
    nur `stdout` gelesen. Fuer den Bau reicht das nicht — genau der Grund oben
    laege sonst ausserhalb. Gleiches Muster, groesserer Eingang.

    Gekappt wird pro Zeile auf `BAU_TAIL_ZEICHEN` mit sichtbarer Marke.

    SPEICHER — Fassung 3, nachdem Fassung 2 hier eine Zusage machte, die sie
    NICHT einloeste (Gegencheck R2, `gpt-5.6-sol`, zutreffend): `str.splitlines()`
    ist KEIN Iterator, sondern baut die vollstaendige Zeilenliste. Der Ringpuffer
    begrenzte damit nur das Ergebnis, nicht den Arbeitsspeicher. Jetzt laeuft die
    Schleife ueber `io.StringIO`, das echt zeilenweise liefert; mehr als
    `BAU_TAIL_ZEILEN` gekappte Zeilen haelt diese Funktion zu keinem Zeitpunkt.

    Was sie NICHT aendert und auch nicht kann: `subprocess.run(capture_output=True)`
    in `build_node` puffert die volle Ausgabe des Unterprozesses als eine
    Zeichenkette — das ist der Stand seit W-GRAPH-1 und nicht Teil von E1. Die
    Zusage lautet also: E1 fuegt KEINE zweite Kopie hinzu; die erste bleibt.
    """
    ring = deque(maxlen=BAU_TAIL_ZEILEN)
    for quelle in ((stdout or ""), (stderr or "")):
        for roh in io.StringIO(quelle):
            ln = roh.strip()
            if not ln:
                continue
            if len(ln) > BAU_TAIL_ZEICHEN:
                ln = ln[:BAU_TAIL_ZEICHEN] + BAU_TAIL_KAPPMARKE
            ring.append(ln)
    return list(ring)


def e1_fehlergrund(stdout, stderr) -> list:
    """SYS-GRAPH-STUFE2 E1b — die POSITIV ausgewaehlten Grund-Zeilen.

    Reine Funktion (kein State, kein Unterprozess). Nimmt eine Zeile NUR auf,
    wenn ihre gestrippte Form mit einem `_E1_GRUND_PRAEFIXE`-Eintrag beginnt —
    Wert/Quelle/Konsequenz stehen dort, jede Fundstelle mit `build.py`-Zeile.

    WARUM SIE UEBER DIE VOLLE AUSGABE LAEUFT und nicht ueber das Ergebnis von
    `e1_ausgabe_schwanz` — das ist der zweite geheilte Defekt, gemessen am
    echten Code (Bauplan E1b, Defekt 2): die `FEHLER:`-Meldungen an
    `build.py:680` / `:686` / `:717` haengen einen bis 500 Zeichen langen
    Nachsatz an (`res["error"]` bzw. `err`, gekappt in `build.py:350`). Der
    Nachsatz kann mehrzeilig sein. Der Ringpuffer von `e1_ausgabe_schwanz`
    haelt aber nur `BAU_TAIL_ZEILEN` Zeilen — bei fuenfzeiligem Nachsatz ist
    die `FEHLER:`-Zeile GANZ herausgefallen, und der Fingerabdruck bestand aus
    Fremdtext plus Zeitstempel und KEINEM Fehlergrund. Waehle man erst am Ende
    aus, bliebe genau dieser Fall ungeheilt. Deshalb: erst auswaehlen, dann
    kappen.

    REIHENFOLGE stdout DANN stderr — dieselbe Begruendung wie bei
    `e1_ausgabe_schwanz`: der Klartext-Grund geht auf stderr, und bei knappem
    Fenster soll er drinbleiben.

    Gekappt wird pro Zeile auf `BAU_TAIL_ZEICHEN` mit derselben sichtbaren
    Marke wie oben — bewusst dieselben zwei Masze, damit es nicht drei gibt.

    SPEICHER: wie `e1_ausgabe_schwanz` ueber `io.StringIO` echt zeilenweise;
    mehr als `BAU_GRUND_ZEILEN` gekappte Zeilen haelt diese Funktion zu keinem
    Zeitpunkt. Sie fuegt KEINE zweite Kopie der vollen Ausgabe hinzu.

    LEERE RUECKGABE ist ein gueltiges Ergebnis und bedeutet "diese Ausgabe
    traegt keinen Grund im bekannten Wortlaut". `eskalation.fingerprint` haengt
    dann keine Zutat an (nicht-leer-Wache) — der Fingerabdruck faellt auf den
    Stand ohne E1 zurueck, statt Beiwerk zu hashen.
    """
    ring = deque(maxlen=BAU_GRUND_ZEILEN)
    for quelle in ((stdout or ""), (stderr or "")):
        for roh in io.StringIO(quelle):
            ln = roh.strip()
            if not ln.startswith(_E1_GRUND_PRAEFIXE):
                continue
            if len(ln) > BAU_TAIL_ZEICHEN:
                ln = ln[:BAU_TAIL_ZEICHEN] + BAU_TAIL_KAPPMARKE
            ring.append(ln)
    return list(ring)


def _wahl_bericht_pfad_frisch() -> str:
    """Frischer Wahl-Bericht-Pfad je Bau-Lauf (W-KONT-GRAPH-S2-BAU-1).

    Liegt im System-Temp — bewusst NICHT im Repo/getrackten Baum (das Plan-Tor
    verlangt einen sauberen Arbeitsbaum) und NICHT im Bau-Ordner. Die Datei
    selbst existiert vor dem Bau-Aufruf NICHT: build.py legt sie erst NACH der
    Wahl atomar an; fehlt sie danach, ist das eine eigene, unterscheidbare
    Lage (Karten-Drift) und niemals ein alter Bericht."""
    verzeichnis = tempfile.mkdtemp(prefix="graph_wahl_bericht_")
    return os.path.join(verzeichnis, "wahl.json")


def _lies_wahl_bericht(pfad: str, returncode: int, wahl_info=None) -> tuple:
    """Liest den Wahl-Bericht und ordnet die Lage. Liefert `(lage, gezogen)`.

    lage = WAHL_GEZOGEN (mit dem gezogenen (cli, model)-Paar) oder
    eskalation.BAU_WAHL_KEIN_MODELL_FREI (ohne Paar).

    Kein Bericht bei Exit != 0: Karten-Drift — der Lauf scheiterte, BEVOR eine
    Wahl zustande kam -> `(None, None)`, ein Lauf-Fehler wie heute. Kein
    Bericht bei Exit 0, ein unlesbarer/formwidriger Bericht oder ein
    unbekanntes Wort: Vertragsbruch des Werkzeugs -> RuntimeError (laut,
    fail-closed). Bewusst dieser Fehler-Stil und kein synthetischer Exit-Code:
    build_node erfindet keine Rueckgabe des Werkzeugs — eine Fabrik-Nummer
    wuerde in Fehler-Fingerabdruck und Klassifikation als Ausgabe von build.py
    gelten, die sie nicht ist. RuntimeError mit Klartext ist der bestehende
    laut-kaputt-Stil dieses Moduls (Versions-Pruefungen, `_require_test_welle`,
    `_current_head_sha`)."""
    if not os.path.exists(pfad):
        if returncode == 0:
            raise RuntimeError(
                "Vertragsbruch: build.py lief mit --wahl-bericht, endete mit "
                "Exit 0 und schrieb den Bericht %s NICHT. Ohne Bericht ist das "
                "gezogene Modell unbekannt — weiterlaufen mit dem alten Paar "
                "waere Raten. Abbruch statt Raten." % pfad)
        return None, None
    try:
        with open(pfad, "r", encoding="utf-8") as datei:
            roh = datei.read()
        daten = json.loads(roh)
    except (OSError, ValueError) as exc:
        raise RuntimeError(
            "Vertragsbruch: Wahl-Bericht %s ist unlesbar oder formwidrig "
            "(%s: %s) — kein geratenes Modell, Abbruch statt Raten."
            % (pfad, type(exc).__name__, exc))
    if not isinstance(daten, dict) or WAHL_BERICHT_FELD_WAHL not in daten:
        raise RuntimeError(
            "Vertragsbruch: Wahl-Bericht %s traegt das Feld %r nicht — kein "
            "geratenes Modell, Abbruch statt Raten."
            % (pfad, WAHL_BERICHT_FELD_WAHL))
    wort = daten[WAHL_BERICHT_FELD_WAHL]
    if wort == WAHL_GEZOGEN:
        if (WAHL_BERICHT_FELD_CLI not in daten
                or WAHL_BERICHT_FELD_MODEL not in daten
                or not daten[WAHL_BERICHT_FELD_CLI]
                or not daten[WAHL_BERICHT_FELD_MODEL]):
            raise RuntimeError(
                "Vertragsbruch: Wahl-Bericht %s meldet %r ohne vollstaendiges "
                "Paar (%s/%s) — kein geratenes Modell, Abbruch statt Raten."
                % (pfad, WAHL_GEZOGEN, WAHL_BERICHT_FELD_CLI,
                   WAHL_BERICHT_FELD_MODEL))
        if wahl_info is not None and "wahl_grund" in daten:
            wahl_info["wahl_grund"] = daten["wahl_grund"]
        return WAHL_GEZOGEN, (daten[WAHL_BERICHT_FELD_CLI],
                              daten[WAHL_BERICHT_FELD_MODEL])
    if wort == eskalation.BAU_WAHL_KEIN_MODELL_FREI:
        # Optionales Zusatzfeld an der Werkzeug-Grenze: alte Berichte und
        # unbrauchbare Werte lassen den bisherigen Ablauf unveraendert.
        bis = daten.get("kontingent_bis")
        if wahl_info is not None and isinstance(bis, str) and bis.strip():
            wahl_info["kontingent_bis"] = bis
            if daten.get("kontingent_frueher_moeglich") is True:
                wahl_info["kontingent_frueher_moeglich"] = True
        return eskalation.BAU_WAHL_KEIN_MODELL_FREI, None
    raise RuntimeError(
        "Vertragsbruch: Wahl-Bericht %s nennt unbekanntes Wort %r — kein "
        "geratenes Modell, Abbruch statt Raten." % (pfad, wort))


def _bau_stdout_zeile(stdout):
    """Letzte nicht leere build.py-Zeile als JSON-Objekt, sonst None."""
    zeilen = [z for z in (stdout or "").splitlines() if z.strip()]
    if not zeilen:
        return None
    try:
        obj = json.loads(zeilen[-1])
    except ValueError:
        return None
    return obj if isinstance(obj, dict) else None


def wirksames_bau_paar(state):
    """Wirksames Programm, Modell und dessen Grund als gemeinsame Herkunft.

    Start-Grund und Wechsel-Grund gehoeren jeweils nur zum eigenen Paar.
    Auch lesende Konsumenten ohne Bauer (optionale Startfelder) nutzen dies.
    """
    return (state.get("bau_cli_override") or state.get("build_cli"),
            state.get("bau_modell_override") or state.get("build_model"),
            state.get("bau_grund_override") if state.get("bau_modell_override")
            else state.get("wahl_grund"))


def build_node(state: GraphState) -> dict:
    """Ruft scripts/build.py unveraendert per subprocess auf.

    W-GRAPH-5 (A2.5): liegt ein `bau_modell_override` (+ `bau_cli_override`) im
    State, wird DAS gebaut; ohne Override unveraendert.

    W-KONT-GRAPH-S2-BAU-1: liegt ein `bau_wechsel_ausschluss` im State
    (anstehender Bau-Wechsel aus der Eskalation), waehlt NICHT mehr der Graph
    das Ersatz-Modell, sondern der Normalbetrieb — argv statt `--cli`/`--model`
    genau `--modellwahl bauer --bau-ausschluss ART=CLI:MODELL --wahl-bericht
    PFAD`. Der Bericht-Pfad ist je Lauf frisch (System-Temp, nicht getrackt),
    die Datei wird nach dem Lesen entfernt. Aus dem Bericht: `gezogen` ->
    `bau_cli_override`/`bau_modell_override` = gezogenes Paar (auch wenn der
    Bau-Lauf danach scheiterte) + `bau_wahl_lage="gezogen"`;
    `kein_modell_frei` -> `bau_wahl_lage="kein_modell_frei"`, Override
    unveraendert; KEINE Datei bei Exit != 0 (Karten-Drift) -> `bau_wahl_lage`
    = None, Override unveraendert. Vertragsbruch (Exit 0 ohne Bericht,
    unlesbar/formwidrig) -> RuntimeError, laut. Der anstehende Wechsel ist
    nach dem Lauf verbraucht. Ohne anstehenden Wechsel bleibt die argv
    BYTE-GLEICH (der erste Bau bleibt fest) und die Rueckgabe traegt
    `bau_wahl_lage` nur, wenn dieser Lauf sie anfasst: eine im Zustand
    stehende alte Lage (ungleich None) wird auf None zurueckgesetzt — sonst
    liese `classify` beim naechsten Lauf den alten Wert; ohne alte Lage (auch
    Alt-Aufrufer ohne das Feld) fehlt der Schluessel und die Rueckgabe ist
    unveraendert hinsichtlich der Bau-Wahl. Unabhaengig von der Wahl wird
    seit #3473 bei jedem Bau-Eintritt `plan_fp_bau` zurueckgegeben.

    W-KONT-BAUSCHLEIFE-1: ein FESTER Bau auf leerem Konto endet mit Exit 7
    (BAU_KONTINGENT); danach folgt genau ein `--modellwahl`-Aufruf, in dem
    build.py bei leerem Konto selbst weiterzieht und den Folge-Bauer ueber den
    vorgefundenen Stand informiert. Ein `--modellwahl`-Aufruf, der mit Exit 7
    endet, ist deshalb ein Vertragsbruch des Werkzeugs -> RuntimeError, laut.
    BAU_KONTINGENT entsteht nur nach einem festen Bau.

    SYS-GRAPH-PFLEGE-01 E11: `modell_wechsel` wird hier nach dem gelesenen
    Wahl-Bericht erhoeht — nur bei Art `modell`, `gezogen` und gezogenem Paar
    ungleich dem ausgefallenen. Zieht die Wahl das ausgefallene Paar wieder,
    zaehlt nichts, `bau_wahl_lage` wird `kein_modell_frei` (benanntes Ende
    BAU_KEIN_MODELL, wenn der Bau mit Exit 1 scheitert) und stderr meldet es.

    SYS-GRAPH-STUFE2 E2: ist `e2_rueckkanal_scharf` gesetzt und liegt ein
    Pruef-Befund vor, wird `--task-file` auf die abgeleitete Datei umgebogen.
    Schalter aus (oder Alt-Aufrufer ohne das Feld) -> argv byte-gleich zu heute.

    SYS-GRAPH-STUFE2 E1: ist `e1_bau_ausgabe_scharf` gesetzt, wird zusaetzlich
    `build_output_tail` zurueckgegeben — bis hierher wurden `result.stdout` und
    `result.stderr` ERSATZLOS verworfen, waehrend `test_node` (`:1440-1444`) und
    `pruefen_node` (`:1053`) ihre Ausgabe aufheben. Schalter aus -> keine
    E1-Ausgabefelder; unabhaengig davon haelt #3473 `plan_fp_bau` bei jedem
    Bau-Eintritt fest (ohne vergleichbare Plan-Papiere laut None).
    **Nicht** die volle Ausgabe in den State: sie kann
    megabytegross sein und wandert durch jeden Checkpoint.
    """
    _require_test_welle(state["welle_id"], state)

    marke_updates: dict = {}
    # Neuer Bau: eine vorherige Entscheidung gilt nicht fuer diesen Baustand.
    # Ohne gesetzte Marke bleibt die Rueckgabe fuer Alt-Aufrufer unveraendert.
    if state.get("einwaende_entschieden"):
        marke_updates["einwaende_entschieden"] = False
    fp, grund, _anzeige = _plan_pruefwert(plan_wurzel(state), state.get("plan_docs"))
    marke_updates["plan_fp_bau"] = fp if state.get("plan_docs") else None
    if not marke_updates["plan_fp_bau"]:
        sys.stderr.write("[BAU] Plan-Stand nicht vergleichbar: %s; plan_fp_bau=None\n"
                         % (grund or "keine Plan-Papiere"))
    if state.get("bau_meldung_ohne_ergebnis"):
        marke_updates["bau_meldung_ohne_ergebnis"] = False
    # Ticket #1266: HEAD beim Eintritt JEDER Bau-Runde — daran erkennt
    # `commit_node` einen Selbst-Commit des Bauers. Der Schluessel steht
    # immer in der Rueckgabe: ein ausgelassener liesse die Marke der
    # Vorrunde stehen. Lesefehler -> ausdruecklich None (laut), dann wertet
    # `commit_node` kein "HEAD neu".
    if state.get("commit_schaden"):
        # Reparatur derselben Runde: gesunde Bau-Dateien sind keine Fremdarbeit.
        marke_updates["commit_schaden"] = False
    elif not _ist_test_welle(state["welle_id"]):
        try:
            marke_updates["bau_start_head"] = _current_head_sha(
                Path(arbeits_wurzel(state)))
        except (RuntimeError, OSError) as exc:
            sys.stderr.write("[BAU] Hinweis: HEAD beim Bau-Start nicht lesbar "
                             "(%s) -> bau_start_head=None, ein Selbst-Commit "
                             "wird in dieser Runde nicht erkannt.\n" % exc)
            marke_updates["bau_start_head"] = None
        # Ticket #1861: Stand der beim Bau-Start schon geaenderten Pfade samt
        # Inhalts-Fingerabdruck — `commit_node` nimmt unveraenderte Fremd-
        # Arbeit nicht mit. Lesefehler -> laut, None (dann bisheriges Verhalten).
        try:
            marke_updates["bau_start_stand"] = _bau_start_stand(
                Path(arbeits_wurzel(state)))
        except (RuntimeError, OSError) as exc:
            sys.stderr.write("[BAU] Hinweis: Arbeitsbaum-Stand beim Bau-Start "
                             "nicht lesbar (%s) -> bau_start_stand=None, "
                             "fremde Vorab-Aenderungen werden in dieser Runde "
                             "nicht ausgenommen.\n" % exc)
            marke_updates["bau_start_stand"] = None
        # #1528: Stand der Commit-Zaehlung beim Eintritt — ein Commit DIESER
        # Runde (bau_commits darueber) schlaegt eine fehlende Quittung.
        marke_updates["bau_commits_vor_runde"] = int(state.get("bau_commits") or 0)

    # TEST-Wellen lesen keinen zusaetzlichen Git-Stand. Ein vorhandener
    # Stand darf im Bericht stehen; ohne ihn bleibt die Herkunft unbekannt.
    bericht_head = (state.get("bau_start_head") if _ist_test_welle(state["welle_id"])
                    else marke_updates.get("bau_start_head"))
    if not bericht_head:
        bericht_head = "unbekannt"

    build_cli, build_model, build_grund = wirksames_bau_paar(state)

    e2_updates: dict = {}
    task_file = state["build_task_file"]
    # E2 #2221: `bindet` am Audit-Halt ist das Router-Urteil, dass der Einwand
    # im Auftrag ankommt - auch wenn der Schalter `e2_rueckkanal_scharf` aus ist.
    bindet_urteil = state.get("audit_halt_weg") == AUDIT_HALT_BINDET
    if state.get("e2_rueckkanal_scharf") or bindet_urteil or state.get("commit_schaden"):
        e2_updates = e2_auftrag_ableiten(state)
        if bindet_urteil:
            if not e2_updates.get("e2_task_file"):
                # Kein stiller Rueckfall auf den Original-Auftrag: laut melden.
                # Der Einwand bleibt in `e2_maengel` im Zustand. (Ein harter
                # Abbruch scheitert an den abgenommenen Beispiel-Tests, deren
                # Auftragsdatei nicht existiert - offener Punkt im Bericht.)
                sys.stderr.write(
                    "[ANTWORT-HALT] ⚠ `bindet`: der Einwand konnte nicht in einen "
                    "abgeleiteten Bau-Auftrag geschrieben werden (Auftragsdatei "
                    "nicht lesbar/ableitbar oder Bericht ohne lesbaren Befund); "
                    "der Bauer bekommt den unveraenderten Auftrag %s.\n"
                    % task_file)
            e2_updates = dict(e2_updates, audit_halt_weg=None)
        if "e2_task_file" in e2_updates:
            # Ausdrueckliches None heisst: kein abgeleiteter Brief, zurueck zum
            # Original-Auftrag (roter Block leer, keine Maengel).
            task_file = e2_updates["e2_task_file"] or task_file
        else:
            task_file = state.get("e2_task_file") or task_file

    # E13: Nur NEU abgeleitete Rundenbriefe pruefen, vor jedem Bau-Aufruf.
    # Original-Auftrag und Wiederverwendung ohne neuen Befund bleiben gleich.
    if e2_updates.get("e2_task_file"):
        preflight_cmd = [
            sys.executable, str(BUILD_SCRIPT.with_name("brief_preflight.py")),
            "self-check", "--brief-file", e2_updates["e2_task_file"],
            "--welle-id", state["welle_id"], "--set-id", state["set_id"],
        ]
        for plan_papier in _vorfeld_plan_doc_pfade(state):
            # Punkt 19 akzeptiert nur BAUPLAN_*.md, siehe
            # brief_preflight.py:_p19_plan_papier_pruefen; andere Papiere auslassen.
            name = os.path.basename(plan_papier.replace("\\", "/"))
            if name.startswith("BAUPLAN_") and name.endswith(".md"):
                preflight_cmd += ["--plan-papier", plan_papier]
        # #4379: jedes gebundene Papier (kein BAUPLAN-Filter) fuer Punkt 24,
        # repo-relativ wie `_pruef_kommentar_senden`.
        for plan_doc in state.get("plan_docs") or []:
            if os.path.isabs(plan_doc):
                try:
                    plan_doc = os.path.relpath(
                        plan_doc, plan_wurzel(state)).replace("\\", "/")
                except ValueError:
                    pass  # anderes Laufwerk: Self-Check meldet den Formgrund
            preflight_cmd += ["--plan-doc", plan_doc]
        preflight = subprocess.run(
            preflight_cmd, capture_output=True, text=True,
            encoding="utf-8", errors="replace", **start_hilfe.verborgen_kwargs())
        sys.stderr.write("[BAU] Rundenbrief: brief_preflight self-check\n")
        sys.stderr.write(preflight.stdout)
        sys.stderr.write(preflight.stderr)
        if preflight.returncode != 0:
            raise RuntimeError(
                "Rundenbrief blockiert: brief_preflight self-check endete mit "
                "Exit %d — kein build.py, Abbruch statt Raten.\n%s%s"
                % (preflight.returncode, preflight.stdout, preflight.stderr))

    wechsel = state.get("bau_wechsel_ausschluss")
    bericht_pfad = None
    cmd = [sys.executable, str(BUILD_SCRIPT)]
    if wechsel:
        bericht_pfad = _wahl_bericht_pfad_frisch()
        cmd += [
            "--modellwahl", "bauer",
            "--bau-ausschluss", "%s=%s:%s" % (wechsel["art"], wechsel["cli"],
                                              wechsel["model"]),
            "--wahl-bericht", bericht_pfad,
        ]
    else:
        cmd += ["--cli", build_cli, "--model", build_model]
        if build_grund is not None:
            cmd += ["--wahl-grund", build_grund]
    cmd += [
        "--task-file",
        task_file,
        "--out-dir",
        state["build_out_dir"],
        "--welle-id",
        state["welle_id"],
        "--set-id",
        state["set_id"],
    ]
    # W-MW-1a: nur gesetzte Folge-Bau-Merkmale; Erstbau bleibt byte-gleich.
    bau_versuch = state.get("bau_laeufe", 0)
    if bau_versuch > 0:
        cmd += ["--bau-versuch", str(bau_versuch)]
    if state.get("stufe", 0) > 0:
        cmd += ["--bau-stufe", str(state["stufe"])]
    if wechsel:
        cmd += ["--bau-wechsel", wechsel["art"]]
    # S1-2: WO gebaut wird, reist als Parameter mit — bisher stand das Ziel nur
    # im Prompt. Nur anhaengen, wenn ausdruecklich gesetzt: ohne
    # `--workspace-root` ist das Kommando byte-gleich zu vor dieser Welle.
    _arbeitsbaum, _ausdruecklich = arbeits_wurzel_mit_herkunft(state)
    if _ausdruecklich:
        cmd += ["--workspace-root", _arbeitsbaum,
                # Der Steuerbaum ist HIER bekannt und nirgends sonst: es ist
                # der Ort, aus dem dieses Skript und `build.py` laufen.
                "--control-root", str(REPO_ROOT)]
    import bau_umfang
    umfang_vorher = None
    if not _ist_test_welle(state["welle_id"]):
        try:
            if state.get("umfang_erststand") is None:
                # Erststand auch dann sichern, wenn danach etwa ast.parse an
                # einem kaputten Vorab-Python scheitert (Fehlrunde bleibt Runde 1).
                from pruef_stufe import dateien_aus
                umfang_pfade, umfang_meldungen = dateien_aus(task_file)
                if umfang_pfade is None:
                    raise ValueError("; ".join(umfang_meldungen))
                marke_updates["umfang_erststand"] = bau_umfang.erststand(
                    Path(_arbeitsbaum), umfang_pfade)
            umfang_vorher = bau_umfang.vorher(
                Path(_arbeitsbaum), task_file, state["welle_id"])
        except Exception as exc:
            # Beobachtungs-Grenze: selbst eine kaputte Messung darf den Bau
            # weder verhindern noch seinen Exit veraendern.
            sys.stderr.write("[UMFANG] nicht gemessen: %s\n" % exc)
    umfang_t0 = datetime.now(timezone.utc)
    result = subprocess.run(cmd, capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    if result.returncode == 0 and not _ist_test_welle(state["welle_id"]):
        try:
            umfang = bau_umfang.messen(
                task_file, (marke_updates["bau_start_head"] if "bau_start_head" in marke_updates
                            else state.get("bau_start_head")),
                (marke_updates["bau_start_stand"] if "bau_start_stand" in marke_updates
                 else state.get("bau_start_stand")),
                (marke_updates["umfang_erststand"] if "umfang_erststand" in marke_updates
                 else state.get("umfang_erststand")),
                Path(_arbeitsbaum), state["welle_id"], vorher_stand=umfang_vorher)
            if umfang is not None:
                bau_umfang.nachtragen(Path(_arbeitsbaum), state["welle_id"],
                                     state["set_id"], umfang, t0=umfang_t0)
        except Exception as exc:
            # Gleiche Systemgrenze wie vor dem Lauf: Messung ist kein Tor.
            sys.stderr.write("[UMFANG] nicht gemessen: %s\n" % exc)
    updates: dict = {}
    if wechsel:
        # Der anstehende Wechsel ist verbraucht: der uebernaechste Bau ist
        # wieder fest (bzw. haengt an einem NEUEN Entscheid der Eskalation).
        updates["bau_wechsel_ausschluss"] = None
        try:
            if result.returncode == eskalation.BAU_EX_KONTINGENT:
                # W-KONT-BAUSCHLEIFE-1: build.py zieht bei --modellwahl selbst
                # weiter — Exit 7 ("Konto leer, bitte neu ziehen") ist kein
                # Werkzeug-Ergebnis dieses Aufrufs. Stilles Weiterkreisen
                # waere Raten.
                raise RuntimeError(
                    "Vertragsbruch: build.py --modellwahl endete mit Exit %d "
                    "(Konto leer, Gleichzeitigkeits-Bremse oder Anbieter-Stoerung). "
                    "build.py zieht bei --modellwahl selbst "
                    "weiter und kehrt nur mit Erfolg, 'kein_modell_frei' oder "
                    "einem anderen Fehler-Exit zurueck. Stilles Weiterkreisen "
                    "waere Raten — Abbruch statt Raten." % result.returncode)
            wahl_info = {}
            lage, gezogen = _lies_wahl_bericht(
                bericht_pfad, result.returncode, wahl_info=wahl_info)
        finally:
            # Wegwerf-Artefakt aufraeumen — laut, wenn es haengen bleibt (Stil
            # von uebernahme_node); der Ordner ist der frisch angelegte
            # System-Temp.
            try:
                if os.path.exists(bericht_pfad):
                    os.unlink(bericht_pfad)
                os.rmdir(os.path.dirname(bericht_pfad))
            except OSError as exc:
                sys.stderr.write(
                    "[BAU-WAHL] Hinweis: Wahl-Bericht %s nicht aufraeumbar "
                    "(%s)\n" % (bericht_pfad, exc))
        if lage == WAHL_GEZOGEN:
            # Auch ein danach gescheiterter Lauf hat GEZOGEN: das Paar reist
            # (pruefen_node --bau-modell, naechster Ausschluss).
            updates["bau_cli_override"] = gezogen[0]
            updates["bau_modell_override"] = gezogen[1]
            # Ein Grund gehoert nur zu seinem Paar. Alte Berichte ohne Grund
            # loeschen ihn; build.py begruendet dann den festen Wunsch selbst.
            updates["bau_grund_override"] = wahl_info.get("wahl_grund")
        updates["bau_wahl_lage"] = lage
        updates["bau_kontingent_bis"] = wahl_info.get("kontingent_bis")
        updates["bau_kontingent_frueher_moeglich"] = wahl_info.get("kontingent_frueher_moeglich", False)
        # SYS-GRAPH-PFLEGE-01 E11: der Zaehler steigt erst NACH der Wahl, nur
        # bei Art "modell" und nur bei echtem Wechsel (anderes Paar).
        if (lage == WAHL_GEZOGEN
                and wechsel["art"] == eskalation.BAU_AUSSCHLUSS_ART_MODELL):
            if (gezogen[0], gezogen[1]) != (wechsel["cli"], wechsel["model"]):
                updates["modell_wechsel"] = (
                    int(state.get("modell_wechsel") or 0) + 1)
            else:
                updates["bau_wahl_lage"] = eskalation.BAU_WAHL_KEIN_MODELL_FREI
                sys.stderr.write(
                    "[BAU-WAHL] Die Wahl zog das ausgefallene Paar %s:%s "
                    "wieder: kein Modellwechsel, modell_wechsel zaehlt "
                    "nicht.\n" % (wechsel["cli"], wechsel["model"]))
        # #3582 (Hans-Entscheid 2026-12-04, W-BAUWECHSEL-ZEILE): Ein echter
        # Bauer-Wechsel wird als EINE Zeile auf stderr sichtbar — sonst zeigen
        # Lauf-Log, Start-JSON und Akte nur das Start-Paar (Fall #3483 hielt
        # eine korrekte Pruefer-Wahl fuer Selbstpruefung). Wert: genau eine
        # Zeile je Wechsel; Quelle: Hans-Entscheid am Ticket #3582; Folge: das
        # Lauf-Log waechst um eine Zeile je Wechsel (hoechstens
        # max_versuche_gesamt). Bewusst NUR stderr: kein Zustandsfeld, kein
        # Zaehler, keine Aenderung am Wechsel selbst. Steht auch dann, wenn der
        # Modell-Lauf danach scheitert (der Bericht entsteht vorher). ASCII-
        # Pfeil nach der Encoding-Konvention (cp1252). Absichtlich AUSSERHALB
        # der Art-`modell`-Verzweigung: die Zeile ist fuer jede Ausschluss-Art
        # gleich, nur `kein_modell_frei`/Gleich-Paar schreiben sie nicht.
        if updates.get("bau_wahl_lage") == WAHL_GEZOGEN:
            sys.stderr.write(
                "[BAU-WAHL] Bauer gewechselt: %s/%s -> %s/%s "
                "(Ausschluss %s)\n" % (wechsel["cli"], wechsel["model"],
                                       gezogen[0], gezogen[1],
                                       wechsel["art"]))
    elif state.get("bau_wahl_lage"):
        # Fester Bau, aber im Zustand steht noch eine alte Wahl-Lage (aus
        # einem frueheren Wechsel-Lauf): auf None zuruecksetzen — sonst liese
        # `classify` beim naechsten Lauf den alten Wert (z. B. das terminale
        # BAU_KEIN_MODELL statt BAU_FEHLER). Ohne alte Lage (auch Alt-Aufrufer
        # ohne das Feld) fehlt der Wahl-Schluessel in der Rueckgabe;
        # die unabhaengige Bau-Plan-Marke #3473 bleibt davon unberuehrt.
        updates["bau_wahl_lage"] = None
    if not wechsel and state.get("bau_kontingent_bis") is not None:
        updates["bau_kontingent_bis"] = None
        updates["bau_kontingent_frueher_moeglich"] = False
    # #1528: Bauer-Meldung (build.py Exit 3 + stdout-Feld `meldung`). Unlesbares
    # stdout ist keine Meldung; eine alte Meldung wird zurueckgesetzt.
    meldung = ""
    obj = _bau_stdout_zeile(result.stdout)
    if result.returncode == eskalation.BAU_EX_ENVELOPE:
        if obj is not None and isinstance(obj.get("meldung"), str):
            meldung = obj["meldung"]
    ausfall = obj.get("werkzeug_ausfall") if obj is not None else None
    if (result.returncode == eskalation.BAU_EX_ENVELOPE
            and isinstance(ausfall, str) and ausfall.startswith("KS-GATE-AUSFALL")):
        updates["bau_werkzeug_ausfall"] = ausfall
    elif state.get("bau_werkzeug_ausfall"):
        updates["bau_werkzeug_ausfall"] = None
    if meldung.strip():
        updates["bau_meldung"] = meldung
        updates["bau_meldung_art"] = (
            obj["meldung_art"] if isinstance(obj.get("meldung_art"), str)
            and obj["meldung_art"] in ("leer", "blockiert") else "")
    elif state.get("bau_meldung"):
        updates["bau_meldung"] = None
        updates["bau_meldung_art"] = None
    if (result.returncode == eskalation.BAU_EX_RUN_ERROR
            and obj is not None and isinstance(obj.get("abbruch_grund"), str)):
        updates["bau_adapter_abbruch"] = obj["abbruch_grund"]
    elif state.get("bau_adapter_abbruch") is not None:
        updates["bau_adapter_abbruch"] = None
    e1_updates: dict = {}
    if state.get("e1_bau_ausgabe_scharf"):
        e1_updates["build_output_tail"] = e1_ausgabe_schwanz(
            result.stdout, result.stderr
        )
        # E1b: dasselbe Rohmaterial, zweite Sicht — positiv ausgewaehlt. NUR
        # dieses Feld wird gehasht; `build_output_tail` bleibt die Roh-Sicht
        # fuer Menschen. Beide haengen am SELBEN Schalter, damit die Reissleine
        # eine bleibt und nicht zwei werden.
        e1_updates["build_fehlergrund"] = e1_fehlergrund(
            result.stdout, result.stderr
        )
    from pruef_unterlagen import bau_bericht_anhaengen

    # Auch erfolgreiche Nachlaeufe gehoeren zur Chronik; nichts verdraengen.
    bericht = bau_bericht_anhaengen(
        state.get("bau_bericht", ""), result.stdout + "\n" + result.stderr,
        result.returncode, bericht_head)
    modell_laeufe = sum(
        zeile.rstrip("\r\n") == BAU_LAUF_GESTARTET
        for zeile in io.StringIO(result.stderr)
    )
    if modell_laeufe:
        updates["bau_laeufe"] = bau_versuch + modell_laeufe
    return dict(e2_updates, **e1_updates, **updates, **marke_updates,
                bau_bericht=bericht,
                build_returncode=result.returncode)


def _parse_verdict(stdout: str, returncode: int) -> str:
    """Grobe Verdict-Ableitung aus gegencheck.py-Exit-Code (0=GO/1=Lauf-Fehler/
    2=NO-GO/3=Secret/4=unparsbar) — Detail-Parsing ist nicht Scope dieses
    Prototyps, nur ein lesbarer Kurz-String fuers Zusammenfassungs-Log."""
    mapping = {
        0: "GO",
        1: "LAUF-FEHLER",
        2: "NO-GO",
        3: "SECRET",
        4: "UNPARSBAR",
    }
    return mapping.get(returncode, f"UNBEKANNT({returncode})")


def _verteiler_grund(befunde_liste) -> str:
    """abbruch_grund einer Verteiler-/Listen-Stoerung unter den Befunden oder "".

    Eine solche Stoerung wird nie wiederholt (keine neue Pruefer-Wahl) und nie
    als Ausfall gezaehlt; die Vorfeld-Station endet mit benanntem Grund.
    """
    from verteiler import ist_transportstoerung
    for f in befunde_liste if isinstance(befunde_liste, list) else []:
        if isinstance(f, dict) and ist_transportstoerung(f.get("abbruch_grund")):
            return f["abbruch_grund"]
    return ""


def _verteiler_block_text(station: str, grund: str) -> str:
    return ("%s: %s (%s) — keine Wiederholung, kein Modell-Wechsel, kein Bau."
            % (station, eskalation.VERTEILER_STOERUNG_ANFANG, grund))


def _parse_report(stdout: str, returncode: int) -> dict:
    """Das volle Gegencheck-JSON (Format gegencheck.py:358-367) als Befund.

    W-GRAPH-5 / A2.2: der Exit-Code allein reicht NICHT — Exit 1 (EX_RUN_ERROR)
    vermischt Timeout, fehlendes Binary, Usage-Fehler und inneren returncode != 0
    (gegencheck.py:316). Ohne die Aufschluesselung liesse sich eine
    Infrastruktur-Panne nicht von einem inhaltlichen Fehler trennen und der
    Fehler-Fingerabdruck waere wertlos.

    Fail-closed gekapselt: unlesbares JSON ergibt {"parse_fehler", "exit_code"}.
    `eskalation.classify` fuehrt das (bei Exit 1) auf UNBEKANNT, also auf den
    Abbruch-Weg — nie auf eine geratene Ursache.
    """
    try:
        data = json.loads(stdout)
    except (ValueError, TypeError) as exc:
        return {"parse_fehler": str(exc), "exit_code": returncode}
    if not isinstance(data, dict):
        return {"parse_fehler": "kein JSON-Objekt", "exit_code": returncode}
    data["exit_code"] = returncode
    return data


# SYS-GRAPH-PFLEGE-01 E3 (b): Schwelle, ab der der Diff im Log als "gross"
# benannt wird. Wert: 200000 Zeichen des Diffs (`len(diff_text)`, nicht Bytes,
# nicht der ganze Auftrag). Quelle: im Bau gesetzt (rund 50k Tokens, ein
# Bruchteil des Prueferkontexts); kein gemessener Schadenswert. Konsequenz:
# NUR eine Meldung auf stderr — der Diff wird nie gekuerzt.
E3_DIFF_GROSS_ZEICHEN = 200_000

# E3 (a): Hoechstzahl Einwand-Eintraege in der Abbruch-Zeile (vorher fest
# `blocker[:8]`). Quelle: unveraenderter Altwert. Konsequenz: weitere Eintraege
# stehen NICHT in der Zeile, werden aber vollstaendig nach stderr geschrieben
# und in der Zeile als "und N weitere, siehe Log" benannt.
E3_EINWAND_ZEILEN_MAX = 8

E3_KEIN_EINWAND_TEXT = "kein Einwand im Befund, Rohtext siehe Log"
E3_KEIN_BEFUND_TEXT = "kein Prüf-Befund (Abbruch vor dem Audit)"
# WFB-BEISPIELE-01: entfaellt das Beispiel, nennt der Auftrag, woran der Schritt
# stattdessen gemessen wird (in allen Entfaellt-Saetzen von e3_beispiele_block).
E3_MESSSATZ_OHNE_BEISPIEL = ("Der Schritt wird stattdessen am übrigen "
                             "Prüf-Auftrag gemessen (Plan-Zitat und Prüffragen "
                             "des Auftrags, angehängter Diff).")
E3_PARSE_FEHLER_TEXT = "Prüf-Bericht unlesbar (parse_fehler), Rohtext siehe Log"


def _hat_befund(report) -> bool:
    """True, wenn `pruefen_report` mindestens ein Finding (dict) traegt."""
    findings = report.get("findings") if isinstance(report, dict) else None
    return isinstance(findings, list) and any(
        isinstance(f, dict) for f in findings)


def e3_einwand_zeilen(report) -> list:
    """Rein: die Einwaende eines `pruefen_report` fuer die Abbruch-Zeile.

    Je Finding `blockers` und `einwaende` UND die Begruendung aus dem Rohtext
    (`eskalation.nogo_begruendung_aus_rohtext`; im Rohtext schon enthaltene Eintraege
    werden nicht doppelt genannt). Typ-Wachen wie
    `e2_maengel_block` (fremdes JSON): Skalar statt Liste zaehlt als leer,
    `raw_output` ohne str liefert nichts. Nichts wird gekuerzt."""
    if not isinstance(report, dict):
        return []
    findings = report.get("findings")
    if not isinstance(findings, list):
        return []
    zeilen = []
    for f in findings:
        if not isinstance(f, dict):
            continue
        gefunden = []
        for feld in ("blockers", "einwaende"):
            roh = f.get(feld)
            if isinstance(roh, (list, tuple)):
                gefunden += [str(e).strip() for e in roh if str(e).strip()]
        gestrichen = _gc_gestrichen(f)
        gefunden = _gc_ohne_gestrichene(gefunden, gestrichen)
        hinweis = _gc_gestrichen_zeilen(gestrichen)
        # GO-Pruefer haben keinen Einwand: ihr Rohtext ist Zustimmung.
        # Der Rohtext zaehlt IMMER als zweite Quelle (er kann einen Einwand
        # tragen, der nicht in blockers/einwaende steht). Eintraege, die im
        # Rohtext wortgleich schon stehen, entfallen als Doppelung — es geht
        # nichts verloren, der Rohtext traegt sie mit.
        if f.get("verdict") != "GO":
            begruendung = eskalation.nogo_begruendung_aus_rohtext(f)
            if begruendung:
                gefunden = [g for g in gefunden if g not in begruendung]
                if gestrichen:
                    hinweis.append(GC_WORTLAUT_HINWEIS)
                gefunden += hinweis + [begruendung]
                hinweis = []
        zeilen += gefunden + hinweis
    return zeilen


def _beispiel_block_zuordnung(text, block):
    """Gemeinsame Zuordnung: naechste Ueberschrift oder Fett-Etappenzeile davor."""
    import gate_vorflug

    sauber = gate_vorflug._BEISPIEL_ZEILENENDE_RE.sub(
        "\n", gate_vorflug._HTML_KOMMENTAR_RE.sub(
            "", gate_vorflug._text_ohne_code_fences(text))).split("\n")
    ueberschrift, zeile = "(ohne Ueberschrift)", ""
    for z in reversed(sauber[:block["start_zeile"]]):
        fett = re.match(r"^\*\*([^*]+?)\*\*", z)
        if z.startswith("#"):
            ueberschrift, zeile = z.strip(), z
            break
        if fett and not fett.group(1).rstrip().endswith(":"):
            ueberschrift, zeile = fett.group(1).strip(), z
            break
    return ueberschrift, re.findall(r"#(\d+)", zeile)


def _beispiel_ticket_nr(kennung):
    """Ticket-Laufkennung oder Ticket-Zweigname; TEST-/Alt-Kennungen bleiben frei."""
    treffer = re.match(r"^(?:ticket-(\d+)$|ticket/(\d+)-.+$)", str(kennung or ""))
    return (treffer.group(1) or treffer.group(2)) if treffer else None


def _beispiel_block_ist_fremd(eigene_nr, nummern):
    """Ohne ausdrueckliche Nummer gilt der Block auch fuer einen Ticket-Lauf."""
    return bool(eigene_nr and nummern and eigene_nr not in nummern)


def e3_beispiele_block(state) -> str:
    """Die abgenommenen Beispiele der gebundenen Plan-Papiere, wortgleich mit
    Zuordnung (Papier · Ueberschrift bzw. Etappenzeile), oder der Satz „Beispiele:
    entfaellt — <Grund>“ (WFB-BEISPIELE-01). Liest nur; Leser ist
    `gate_vorflug.beispiel_bloecke`, Abnahme-Stand `beispiel_block_klassifizieren`.
    Nur gueltig abgenommene Bloecke werden angehaengt."""
    import gate_vorflug  # noqa: E402  (Leser der Beispiel-Bloecke, nur gelesen)

    docs = state.get("plan_docs") or []
    if not docs:
        return ("Beispiele: entfällt — kein Plan-Papier im Lauf gebunden. "
                + E3_MESSSATZ_OHNE_BEISPIEL)
    basis = plan_test_basis(state)
    # WFB-BEISPIELE-01: nur Beispiele des geprueften Schritts. Eigene Ticket-
    # Nummer aus Laufkennung oder Ticket-Zweig; sonst keine Filterung.
    eigene_nr = _beispiel_ticket_nr(state.get("welle_id"))
    abschnitte = []
    fremde = []
    gesehen = 0
    for pfad in _vorfeld_plan_doc_pfade(state):
        try:
            with open(pfad, "r", encoding="utf-8") as datei:
                text = datei.read()
        except (OSError, UnicodeDecodeError) as exc:
            raise RuntimeError(
                "Plan-Papier %s fuer die Beispiele nicht lesbar: %s" % (pfad, exc))
        for block in gate_vorflug.beispiel_bloecke(text, basis):
            gesehen += 1
            if (gate_vorflug.beispiel_block_klassifizieren(block) != "gueltig"
                    or not block["beispiele"]):
                continue
            ueberschrift, nummern = _beispiel_block_zuordnung(text, block)
            if _beispiel_block_ist_fremd(eigene_nr, nummern):
                fremde.append(
                    "%s (Ticket %s)" % (ueberschrift,
                                        ", ".join("#" + n for n in nummern)))
                continue
            abschnitte.append(
                "### Beispiele aus %s (unter „%s“)\n\n%s\n\n%s"
                % (pfad, ueberschrift,
                   "\n".join(block["beispiele"]),
                   (block["abnahme"] or {}).get("zeile", "").strip()))
    if not abschnitte:
        if fremde:
            return ("Beispiele: entfällt — dem geprüften Schritt ist kein "
                    "Beispiel zugeordnet (abgenommene Blöcke anderer Schritte: "
                    "%s). %s" % ("; ".join(fremde), E3_MESSSATZ_OHNE_BEISPIEL))
        grund = ("kein Beispiel-Block im Plan-Papier" if not gesehen else
                 "kein gültig abgenommener Beispiel-Block im Plan-Papier")
        return "Beispiele: entfällt — %s. %s" % (grund, E3_MESSSATZ_OHNE_BEISPIEL)
    kopf = "## Abgenommene Beispiele des Plans (wörtlich)\n\n"
    if not eigene_nr:
        kopf += ("(Lauf-Kennung ohne Ticket-Nummer: keine Filterung nach "
                 "Bau-Schritt, alle abgenommenen Blöcke gelten.)\n\n")
    return kopf + "\n\n".join(abschnitte)


def rueckverfolgung_block(state: GraphState) -> str:
    """Block mit den Saetzen der neuen Tests aus dem Bau-Auftrag (E23 T5), sonst "".

    Quelle ist `state["build_task_file"]`; die Zeilen `Rückverfolgung: <Test-ID> |
    <Fundstelle> | „<Satz>“` liest der Parser aus `brief_preflight.py`. Kein Block
    (leerer String): Schluessel fehlt oder leer, Datei nicht lesbar (`OSError`),
    "entfällt, weil ..." oder keine Zeile mit erkannter Test-ID. Eine
    Dekodier-Stoerung bricht laut ab (kein Sammel-except).
    """
    pfad = state.get("build_task_file")
    if not pfad:
        return ""
    try:
        with open(pfad, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return ""
    zeilen = []
    for wert in _brief_preflight.rueckverfolgung_zeilen(text):
        teile = _brief_preflight.felder_teilen(wert, 3)
        if len(teile) == 3 and _brief_preflight.ist_test_id(teile[0].strip()):
            zeilen.append("%s: %s" % (_brief_preflight.RUECKVERFOLGUNG, wert))
    if not zeilen:
        return ""
    return _brief_preflight.RUECKVERFOLGUNG_BLOCK_UEBERSCHRIFT + "\n\n" + "\n".join(zeilen)


def _auftrag_mit_diff(prompt_file: str, wurzel: str,
                      beispiele_text: str = "",
                      rueckverfolgung_text: str = "",
                      bau_bericht: str = "") -> str:
    """Gemeinsamer Unterlagen-Bauer fuer Graph und Hand-Audit; Fehler laut."""
    from pruef_unterlagen import auftrag_mit_diff

    return auftrag_mit_diff(
        prompt_file, wurzel, beispiele_text, rueckverfolgung_text, bau_bericht,
        diff_gross_zeichen=E3_DIFF_GROSS_ZEICHEN)


def _bau_bericht_pruefen(wurzel, bau_bericht, bau_lief):
    """Chronik bindet nur nach Bau in diesem Lauf; sonst Dateisuche wie Hand-Audit."""
    from pruef_unterlagen import bau_bericht_pruefen
    return bau_bericht_pruefen(wurzel, bau_bericht, graph_einlass=bau_lief)


def pruefen_node(state: GraphState) -> dict:
    """Prueft zuerst den Pflichtbericht, dann Aufruf von gegencheck.py.

    Fehlender Bericht bei Test-Diff ist terminal, kein Pruefer-Lauf und kein
    Ergebnis dieser Runde. Sonst voller Befund als `pruefen_report` (A2.2).
    """
    _require_test_welle(state["welle_id"], state)

    # W-FREMDKOPIE-2 / E3: der Diff haengt in JEDER Audit-Runde im Pruef-
    # Auftrag (die Pruefer stehen im Steuer-Ordner, ein Audit ohne Diff waere
    # ein Audit ohne Bau), dazu die abgenommenen Beispiele des Plans.
    _wurzel, _ = arbeits_wurzel_mit_herkunft(state)
    # build_node setzt bau_bericht auch bei voellig leerer Ausgabe. Nur diese
    # vorhandene Chronik bindet die Suche; ein direkter Alt-Aufrufer ohne
    # Chronik hat keinen Bau durchlaufen. Die Teil-Tafel allein beschreibt
    # den geplanten Weg, nicht einen bereits ausgefuehrten Bau.
    _bericht, bericht_grund = _bau_bericht_pruefen(
        _wurzel, state.get("bau_bericht", ""),
        "bau_bericht" in state and _teile.station_lief(state.get("teil"), "bau"))
    if bericht_grund is not None:
        # Vor dem Temp-Auftrag und vor jedem Pruefer-Aufruf: nichts angelegt,
        # nichts zu wiederholen. Alte Pruefwerte sind kein neues Ergebnis.
        return {"abbruch_grund": bericht_grund, "pruef_bericht_fehlt": True,
                "pruefen_returncode": None, "pruefen_verdict": "",
                "pruefen_report": None, "letzte_quelle": "pruefung"}
    # E23 T5: die Saetze der Rueckverfolgung aus dem Bau-Auftrag; der Schalter
    # steht genau dann im Aufruf, wenn der Block angehaengt wurde.
    _rv_block = rueckverfolgung_block(state)
    beispiel_text = e3_beispiele_block(state)
    log = eskalation.nachbau_log(state)
    bau_test = [i for i, eintrag in enumerate(log)
                if eintrag.get("quelle") in ("bau", "test")]
    if bau_test:
        i = bau_test[-1]
        if (log[i].get("situation") == "NACHBAU_LEER" and i > 0
                and log[i - 1].get("situation") == "PRUEF_NO_GO"
                and eskalation.e2_einwand_aktuell(state, log[i - 1])):
            beispiel_text += ("\n\n## Offener Einwand aus der Vorrunde\n"
                              + state["e2_maengel"][-1] + "\n\n"
                              + state["bau_meldung"] + "\n\n"
                              "Der Bauer hat daraufhin nichts geändert. Urteile ausdrücklich, "
                              "ob dieser Einwand erledigt ist; ist er es nicht, ist das ein NO-GO.")
    if state.get("test_fremd_rot"):
        beispiel_text += ("\n\n## Fremdes Rot\n" + "\n".join(state["test_fremd_rot"])
                          + "\nDiese Tests waren schon auf dem Ausgangsstand mit demselben Fehler rot "
                          "und zählen nicht gegen den Bau. Sollte dieser Auftrag gerade einen "
                          "davon grün machen, ist das ein Einwand.")
    temp_auftrag = _auftrag_mit_diff(state["prompt_file"], _wurzel,
                                     beispiel_text, _rv_block,
                                     state.get("bau_bericht", ""))
    auftrag = temp_auftrag

    cmd = [
        sys.executable,
        str(GEGENCHECK_SCRIPT),
        "--native",
        state["native"],
        "--prompt-file",
        auftrag,
        "--pruef-art",
        "audit",
    ]
    # #3236: Graph und Hand verwenden denselben cmd_check-Abschluss.
    cmd += ["--audit-workspace-root", str(_wurzel)]
    if state.get("audit_lauf_id"):
        cmd += ["--audit-lauf", state["audit_lauf_id"]]
    for doc in state.get("plan_docs") or []:
        pfad = Path(doc) if os.path.isabs(doc) else Path(plan_wurzel(state)) / doc
        cmd += ["--audit-plan-doc", str(pfad)]
    nr = _ticket_nr_aus_kennung(state)
    if nr is None:
        nr, _nr_grund = ticket_nr_aus_ordner(_wurzel)
    if nr is not None:
        cmd += ["--audit-ticket", str(nr)]
    if _rv_block:
        cmd += ["--mit-rueckverfolgung"]
    if state.get("pruef_stufe"):
        cmd += ["--pruef-stufe", state["pruef_stufe"]]
    # SYS-PRUEFER-BAUER-01 (Naht 1): den BAU-Namen mitgeben. Er liegt seit jeher
    # im State (`build_model` / `bau_modell_override`, zusammengefuehrt wie in
    # `bauen_node`) und wurde hier ERSATZLOS fallen gelassen — `gegencheck.py`
    # erfuhr also nie, wer gebaut hat, und konnte ihn deshalb auch nicht
    # aussortieren. Belegter Fall: PROT_2026-08-11_set-r-2.md:406/:409, derselbe
    # Modellname als Bauer UND als Pruefer.
    # OHNE Bau-Namen faellt nur `--bau-modell` weg; die uebrigen argv-Teile
    # bleiben gleich. `--prompt-file` zeigt seit E3 immer auf eine Temp-Kopie
    # des Auftrags (mit Diff), nicht auf den Originalpfad.
    _, bau_modell, _ = wirksames_bau_paar(state)
    if bau_modell:
        cmd += ["--bau-modell", str(bau_modell)]
    # A2.2/A3.1: Overrides aus dem State an gegencheck.py durchreichen. Ohne
    # Overrides kommen keine `--pruefer-override`/`--effort-slot`-Teile dazu.
    # 77-t1308: ausdrueckliche/Eskalations-Overrides gewinnen je Slot.
    overrides = state.get("pruefer_override") or []
    pins = []
    if (state.get("pruefer_paar_fest")
            and state.get("pruefer_paar_bauer") == bau_modell):
        gesetzte_slots = {int(i) for i, _, _ in overrides}
        pins.extend(e for e in state["pruefer_paar_fest"]
                    if int(e[0]) not in gesetzte_slots)
    pins.extend(overrides)
    # #6084: Paar-Pins und Eskalations-/Denkstufen-Pins sind automatische
    # Festlegungen. Nur die unveraenderten Vorgaben des Aufrufers sind Proben.
    vorgaben = state.get("aufrufer_vorgaben")
    ausdruecklich = {tuple(e) for e in vorgaben["pruefer_override"]} if vorgaben else set()
    freie_slots = set()
    if pins:
        import pruefer_rotation
        sperren = pruefer_rotation.lies_sperren()
    for idx, cli, model in pins:
        konto = gegencheck.konto(model, cli=cli)
        if ((idx, cli, model) not in ausdruecklich
                and sperren.get(konto, {}).get("grund") == pruefer_rotation.GRUND_GUTHABEN):
            sys.stderr.write(
                "[PRUEFEN] Konto %s: Guthaben leer (%s); "
                "automatischer Pruefer-Platz %d wird frei gewaehlt.\n"
                % (konto, pruefer_rotation.GRUND_GUTHABEN, int(idx)))
            freie_slots.add(int(idx))
            continue
        # #6468: Paar-/Denkstufen-Pins sind keine dauerhafte Ersatz-Wahl.
        # Nur ein belegter Eskalations-Wechsel bleibt fest, damit das gerade
        # ausgefallene Modell nicht sofort wieder nachrueckt.
        wechsel_pin = (
            any(int(i) == int(idx) and c == cli and m == model for i, c, m in overrides)
            and any(w["slot"] == int(idx) and w["ersatz"] == {"cli": cli, "model": model}
                    and w.get("herkunft") != "vorrunde"
                    for w in state.get("wechsel_vermerk") or []))
        if ((idx, cli, model) not in ausdruecklich
                and gegencheck.familie(model) in gegencheck.PRUEFER_NUR_ERSATZ
                and not wechsel_pin):
            sys.stderr.write(
                "[PRUEFEN] %s/%s nur als Ersatz; automatischer Pruefer-Platz %d "
                "wird samt Denkstufe frei gewaehlt.\n" % (cli, model, int(idx)))
            freie_slots.add(int(idx))
            continue
        cmd += ["--pruefer-override", "%d=%s:%s" % (int(idx), cli, model)]
    for eintrag in state.get("effort_override") or []:
        idx, wert = eintrag
        if int(idx) not in freie_slots:
            cmd += ["--effort-slot", "%d=%s" % (int(idx), wert)]
    # W7/S7.1: die Chronik der Pruefer-Wechsel ins BEFUNDPAKET reichen. Rein
    # beschreibend — gesteuert wird ausschliesslich ueber --pruefer-override
    # zwei Zeilen darueber. Ohne Vermerke kommt kein `--wechsel-vermerk`-Teil
    # dazu (wie bei A2.2/A3.1).
    for vermerk in state.get("wechsel_vermerk") or []:
        cmd += ["--wechsel-vermerk",
                json.dumps(vermerk, ensure_ascii=False, sort_keys=True)]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True,
                                encoding="utf-8", errors="replace")
        # 80-t1366: stderr ohne Kuerzung im Graph-Log erhalten.
        if result.stderr:
            sys.stderr.write(result.stderr)
    finally:
        if temp_auftrag:
            try:
                os.unlink(temp_auftrag)
            except OSError as exc:
                sys.stderr.write(
                    "[PRUEFEN] Hinweis: Temp-Auftrag %s nicht aufraeumbar "
                    "(%s)\n" % (temp_auftrag, exc))
    verdict = _parse_verdict(result.stdout, result.returncode)
    report = _parse_report(result.stdout, result.returncode)
    fehler = [line for line in (result.stderr or "").splitlines()
              if line.startswith("FEHLER")]
    if fehler:
        report["stderr_fehler"] = fehler
    updates = {}
    # #5341: ein neues NO-GO ist offen, auch wenn der Lauf vor der Eskalation endet.
    if verdict == "NO-GO" and state.get("einwaende_entschieden"):
        updates["einwaende_entschieden"] = False
    # 77-t1308: auch bei Teil-Ausfall nur die auswertbaren Slots ersetzen.
    if (result.returncode in (0, 1, 2, 4) and not report.get("parse_fehler")
            and report.get("findings")):
        updates["pruefer_paar_fest"] = [
            # #5420: der Pin traegt den Rotations-Platz, wenn der Befund ihn nennt.
            (slot, f["cli"], f.get("platz") or f["model"])
            for slot, f in enumerate(report["findings"])
            if isinstance(f, dict) and f.get("adapter_exit") == 0
            and f.get("returncode") == 0 and f.get("verdict") in ("GO", "NO-GO")
            and not f.get("pruefblockade") and f.get("cli") and f.get("model")
        ]
        updates["pruefer_paar_bauer"] = bau_modell
    # #6085: hat `familien=aus` gelockert, gelten nur noch die Festlegungen des Aufrufers.
    vorgaben = state.get("aufrufer_vorgaben")
    if vorgaben is not None and "familien_gelockert" in report:
        updates.update(vorgaben, pruefer_paar_fest=[])
    if state.get("pruef_bericht_fehlt"):
        updates["pruef_bericht_fehlt"] = False
    return {
        **updates,
        "pruefen_returncode": result.returncode,
        "pruefen_verdict": verdict,
        "pruefen_report": report,
        "unter_schwelle": _unter_schwelle_uebernehmen(state, report),
        "audit_nogos": _uebergabe_graph.nogos_fortschreiben(
            state.get("audit_nogos") or [], report),
        # Runde 6 (#2224): die Pruefer-Modelle dieser Runde additiv uebernehmen.
        "audit_modelle": _uebergabe_graph.modelle_fortschreiben(
            state.get("audit_modelle") or [], report),
        "audit_urteil_vermerk": None,
        "wechsel_vermerk": _vermerke_uebernehmen(state, report),
        "letzte_quelle": "pruefung",
    }


def _unter_schwelle_uebernehmen(state, *reports) -> list:
    """Bilanz-Spur ueber beide Tore/Runden erhalten, identische Eintraege einmal."""
    eintraege = list(state.get("unter_schwelle") or [])
    for report in reports:
        for eintrag in (report or {}).get("unter_schwelle", []):
            if eintrag not in eintraege:
                eintraege.append(eintrag)
    return eintraege


def _plan_unter_schwelle(state, laeufe):
    reports = []
    for lauf in laeufe:
        reports.append(lauf.get("report") or {})
        if lauf.get("wiederholung"):
            reports.append(lauf["wiederholung"].get("report") or {})
    return _unter_schwelle_uebernehmen(state, *reports)


def _vermerke_uebernehmen(state: GraphState, report) -> list:
    """W7/S7.1 — die Chronik ueber MEHRERE Pruef-Runden hinweg zusammenhalten.

    AUDIT-BLOCKER W7-R2 (openai/gpt-5.6-terra, 2026-08-10, angenommen):
    `pruefen_report` wird bei jedem Aufruf ERSETZT. Ein Ersatz, den
    `gegencheck._ersatz_kette` in Runde 1 selbst vorgenommen hatte
    (`herkunft: "lauf"`), verschwand damit aus dem Befund der Runde 2 — im
    Endbefund stand nur noch, was die Eskalation entschieden hatte. Genau das
    ist das "Schlucken", das S7.1 abschaffen soll.

    Deshalb wird die Chronik des gerade gelaufenen Befundes uebernommen und die
    naechste Runde reicht sie wieder hinein. `"lauf"` wird dabei zu
    `"vorrunde"` — die Aussage "ich habe den Ausfall selbst gesehen" gilt nur
    fuer den Lauf, der sie gemacht hat, und waere aus der naechsten Runde
    heraus falsch.

    Faellt der Befund aus (kein Report / kaputtes JSON), bleibt die bisherige
    Chronik unveraendert stehen: ein ausgefallener Lauf ist kein Grund, eine
    bereits belegte Wechsel-Historie zu verlieren.
    """
    bisher = list(state.get("wechsel_vermerk") or [])
    if not isinstance(report, dict):
        return bisher
    historie = report.get("wechsel_historie")
    if not isinstance(historie, list):
        return bisher
    uebernommen = []
    for eintrag in historie:
        if not isinstance(eintrag, dict):
            continue
        eintrag = dict(eintrag)
        if eintrag.get("herkunft") == "lauf":
            eintrag["herkunft"] = "vorrunde"
        uebernommen.append(eintrag)
    # Der Befund enthaelt die hineingereichten Vermerke bereits vorn (gegencheck
    # haengt sie dort an) — deshalb ERSETZEN statt anhaengen. Waere die Liste
    # leer, obwohl vorher etwas drin stand, laege ein Ausfall vor; dann greift
    # der Rueckfall oben.
    return uebernommen or bisher


def _current_head_sha(cwd: Path) -> str:
    """Ermittelt den aktuellen Commit-SHA via `git rev-parse HEAD`. Eigene,
    kleine Helper-Funktion (statt inline im Knoten), damit Tests sie
    monkeypatchen koennen, um Staleness zu simulieren OHNE echte Git-
    Commits zu brauchen."""
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=cwd, capture_output=True, text=True
    )
    sha = result.stdout.strip()
    if result.returncode != 0 or not sha:
        raise RuntimeError(
            f"git rev-parse HEAD fehlgeschlagen (returncode={result.returncode}): "
            f"{result.stderr.strip()}"
        )
    return sha


# --------------------------------------------------------------------------- #
# SYS-GRAPH-STUFE2 E4 — Uebernahme-Tor zwischen Bauen und Testen (opt-in).
#
# IST vor E4: `build_node` schreibt nach `--out-dir`, `test_node` ruft pytest
# im ARBEITSVERZEICHNIS des Prozesses auf (`:921-922`, kein `cwd=`), und die
# Kante dazwischen ist unbedingt. Dazwischen befoerdert NIEMAND das Gebaute.
# Folge: mit einem beliebigen Ablage-Ordner testet der Graph ungeaenderten Code
# und meldet GRUEN — Falsch-Gruen derselben Bauart wie der `hygiene_checks`-Fall.
# Im Erstlauf nur deshalb nicht eingetreten, weil ein Mensch den exakten
# Zielpfad in den Auftrag geschrieben hat (Konvention, kein Mechanismus).
#
# Gebaut ist Variante (b) des Bauplans, NICHT (a): kein Kopier-Schritt, der
# Dateien ueberschreibt (das waere eine neue Schadensquelle), sondern ein
# BELEG — sind Ablage-Ordner und getesteter Arbeitsbaum dieselbe Stelle? Nein
# -> fail-closed blocken statt gruen melden.
#
# DREI STELLEN MUESSEN UEBEREINSTIMMEN, sonst kann das Tor gar nichts
# zusichern: der Ablage-Ordner (`build_out_dir`), der Baum in dem pytest
# laeuft (das Arbeitsverzeichnis) und der Baum dessen Commit `test_node`
# stempelt (`REPO_ROOT`, `:919`). Weichen die letzten beiden voneinander ab,
# ist der Stempel nicht der getestete Stand — auch das blockt, mit eigenem
# Grund, statt still durchzugehen.
#
# DER VERTRAG, ausdruecklich (Gegencheck-Runde 2, `gpt-5.6-sol` Blocker 2):
# Verlangt ist GENAUE Gleichheit, NICHT "der Ablage-Ordner liegt im Arbeitsbaum".
# `build.py` setzt jedes Ziel als <out-dir>/<pfad-aus-dem-umschlag> zusammen
# (`safe_target`). Ob der Umschlag seine Pfade auf die Repo-Wurzel oder auf
# einen Unterordner bezieht, entscheidet erst das fremde Modell BEIM Bau — der
# Graph weiss es davor nicht. `--build-out-dir <repo>/scripts` mit einem
# Umschlag-Pfad `foo.py` ist deshalb tatsaechlich ein legitimer Lauf, den
# dieses Tor blockiert. Das ist bewusst gewaehlt und kein Versehen: die
# Alternative waere Raten, und Raten ist genau die Bauart, die das Falsch-Gruen
# erzeugt hat. Der Preis steht in der Fehlermeldung (Abhilfe: out-dir auf die
# Wurzel setzen) und ist opt-in — abgeschaltet blockt nichts.
#
# Identitaets-Vergleich ueber `os.path.samefile`, nicht ueber Pfad-Strings
# (Gegencheck-Runde 1 + 2, beide Pruefer): `realpath` allein blockte
# denselben Ordner in anderer Gross-/Kleinschreibung (Falsch-ROT, R1 `glm-5.2`), und
# `normcase(realpath(...))` zog auf einem case-SENSITIVEN Verzeichnis unter
# Windows zwei ECHT verschiedene Ordner zusammen (Falsch-GRUEN, R2
# `gpt-5.6-sol`). `samefile` raet nicht, es fragt das Dateisystem nach
# Geraet + Datei-Index. Preis: beide Pfade muessen existieren — sonst ist die
# Frage nicht entscheidbar und das Tor blockt.
# --------------------------------------------------------------------------- #
def _liegt_im_baum(ziel: str, baum: str) -> bool:
    """Liegt `ziel` im Verzeichnisbaum `baum` (oder IST es der Baum)?

    Steigt vom Ziel aufwaerts und vergleicht auf jeder Stufe mit
    `os.path.samefile` — derselbe Griff wie beim Ordner-Vergleich, aus
    denselben Gruenden: kein Zeichenketten-Praefix (`/repo` waere sonst ein
    Praefix von `/repo-alt`), keine Case-Annahme, Junctions aufgeloest.

    Nicht auffindbare Zwischenstufen sind kein Ausschluss (der Weg nach oben
    geht weiter), aber ein Ziel, das die Wurzel erreicht ohne den Baum
    getroffen zu haben, ergibt False — und False heisst beim Aufrufer Block.
    """
    p = ziel
    while True:
        try:
            if os.path.samefile(p, baum):
                return True
        except (OSError, ValueError):
            pass
        eltern = os.path.dirname(p)
        if not eltern or eltern == p:
            return False
        p = eltern


class WurzelAngabeFehler(ValueError):
    """Die Angabe zur Arbeits-Wurzel ist unbrauchbar (Audit-Runde 2/3).

    Eigene Klasse statt nacktem `ValueError`: der Lauf soll daran abbrechen,
    aber der Aufrufer soll ihn als KLARTEXT melden koennen statt als
    Traceback. Geprueft wird deshalb frueh — siehe `_pruefe_wurzel_angabe`.
    """


def _pruefe_wurzel_angabe(state) -> Optional[str]:
    """Fruehe, EINMALIGE Pruefung der Wurzel-Angabe. None = in Ordnung.

    Audit-Runde 3 (`deepseek-v4-flash`, angenommen): ein roher `ValueError`
    mitten im Lauf zerstoerte den sauberen Block-Weg — `plan_node` fing ihn,
    `run()` rief danach `_check_test_gate` und der Fehler flog erneut, diesmal
    als Traceback, bevor die lesbare Meldung gedruckt werden konnte. Die
    Antwort ist nicht, ihn an fuenf Stellen zu fangen (das waere wieder
    Aufzaehlung), sondern ihn gar nicht erst so weit kommen zu lassen.
    """
    try:
        arbeits_wurzel_mit_herkunft(state)
    except WurzelAngabeFehler as exc:
        return str(exc)
    return None


def arbeits_wurzel_mit_herkunft(state):
    """`(wurzel, ausdruecklich)` — der EINE Griff auf die Arbeits-Wurzel.

    Audit-Runde 3 (beide Pruefer unabhaengig, angenommen): `build_node` fragte
    den Zustand mit einem Wahrheitswert ab (`if state.get(...)`). Ein
    ausdruecklich leerer Wert war dort still "nicht angegeben" — der Bau lief
    im Steuerbaum, und erst ein spaeteres Tor brach ab. Damit gab es wieder
    zwei Antworten auf dieselbe Frage. Jetzt beantwortet sie diese Funktion,
    und `arbeits_wurzel()` ist nur noch ihr duenner Adapter.

    `ausdruecklich` unterscheidet "nicht angegeben" (Vorgabe = Steuer-Wurzel,
    Verhalten wie vor S1-2) von "genannt" — auch dann, wenn der genannte Wert
    zufaellig die Steuer-Wurzel IST.
    """
    wert = state.get("workspace_root") if hasattr(state, "get") else None
    if wert is None:
        return str(REPO_ROOT), False
    text = str(wert).strip()
    if not text:
        raise WurzelAngabeFehler(
            "workspace_root ist ausdruecklich gesetzt, aber leer — aus "
            "'nichts' wird kein Arbeits-Baum. Schalter weglassen oder einen "
            "Pfad angeben.")
    return text, True


def _fremd_projekt_datei(arbeitsbaum) -> bool:
    """True = der Arbeits-Baum ist ein Fremd-Werkstueck mit `ks-projekt.json`.

    Etappe 5.3 #3547: Die Steuer-Wurzel (`REPO_ROOT`) ist nie Fremd-Werkstueck,
    auch wenn dort eine `ks-projekt.json` liegt — im Haus ks-bau steht die
    Datei im eigenen Wurzelordner, der Graph baut sich dort aber selbst und
    faehrt pytest wie im Bau-System-Repo. Ohne diese Abgrenzung lief im Haus
    jeder Graph-Lauf ohne `--workspace-root` den Projekt-Befehl statt pytest.
    """
    if not os.path.isfile(os.path.join(str(arbeitsbaum), "ks-projekt.json")):
        return False
    return os.path.realpath(str(arbeitsbaum)) != os.path.realpath(str(REPO_ROOT))


def arbeits_wurzel(state) -> str:
    """Der Baum, der GEBAUT und GEPRUEFT wird (S1-2).

    Vorgabe ist `REPO_ROOT` — ohne `--workspace-root` verhaelt sich jeder Lauf
    exakt wie vor dieser Welle. Alt-Aufrufer, deren Zustand das Feld gar nicht
    kennt, laufen deshalb unveraendert weiter.

    ABGRENZUNG (Wurzel-Vertrag): `REPO_ROOT` bleibt die STEUER-Wurzel — dort
    liegen `build.py`, `gegencheck.py` und dieses Skript, und dort bleibt die
    `__file__`-Verankerung Pflicht. Diese Funktion beantwortet die ANDERE
    Frage: welcher Baum ist das Werkstueck.
    """
    return arbeits_wurzel_mit_herkunft(state)[0]


_PLAN_WURZEL_CACHE = {}


def _plan_git_stand(basis):
    """Git-Metadaten lesen, ohne einen Prozess fuer die Adressbildung zu starten.

    Inhalt statt mtime: auch zwei Zweigwechsel im selben Uhr-Takt entwerten
    den Cache. Fehlende Dateien sind Zustand, andere Lesefehler bleiben laut.
    """
    baum = Path(basis)
    stand = [baum.is_dir()]

    def lesen(pfad):
        try:
            text = pfad.read_text(encoding="utf-8")
        except FileNotFoundError:
            text = None
        stand.append((str(pfad), text))
        return text

    marker = baum / ".git"
    if marker.is_dir():
        git_dir = marker
        stand.append((str(marker), "Verzeichnis"))
    else:
        text = lesen(marker)
        if text is None:
            return None, tuple(stand)
        if not text.startswith("gitdir: "):
            raise _wurzeln.WurzelFehler("Unlesbarer Git-Verweis: %s" % marker)
        git_dir = (baum / text[8:].strip()).resolve()
    common_text = lesen(git_dir / "commondir")
    common = git_dir if common_text is None else (git_dir / common_text.strip()).resolve()
    lesen(git_dir / "HEAD")
    stand.append((str(common), common.is_dir()))
    return common, tuple(stand)


def plan_wurzel(state) -> str:
    """Der Baum, aus dem die PLAN-Papiere gelesen werden (W-FREMDKOPIE-2).

    `--plan-im-steuerordner` waehlt `REPO_ROOT`, sonst `arbeits_wurzel`.
    Werkzeug-Tickets werden ueber papier_basis aufgeloest. Reine
    Alt-Adressen behalten den FK2-Vertrag ohne Existenz-/Git-Prozesspflicht.
    Test-Dateien bleiben bei plan_test_basis.
    """
    basis = str(REPO_ROOT) if state.get("plan_im_steuerordner") else arbeits_wurzel(state)
    # B'6.9: papier_basis lehnt relative Werte laut ab; ohne Papier-Ordner
    # bleibt der urspruengliche (ggf. relative) Wert die Rueckgabe.
    absolut = os.path.abspath(basis)
    # Nur Erfolge merken; Git-Verweise und Zweige gehoeren zum Schluessel.
    # Fehler werden nie gemerkt.
    namen = (_wurzeln.ENV_PAPIER_ROOT + _wurzeln.ENV_SYSTEM_ORT
             + _wurzeln.ENV_FREMD_ORDNER + _wurzeln.ENV_STATE_ROOT
             + _wurzeln.ENV_ARBEITSORDNER_DACH)
    einstellungen = tuple((k, os.environ.get(k)) for k in namen)
    # Explizite Papier-Orte jedes Mal pruefen; auch leere Werte behalten die
    # Warnung der Wurzel-Kette. Kein Cache fuer entfernte Umgebungs-Ziele.
    if any(k in os.environ for k in _wurzeln.ENV_PAPIER_ROOT):
        papier = _wurzeln.papier_basis(workspace_root=absolut)
        return basis if Path(papier) == Path(absolut) else papier
    if not Path(basis).exists():
        return basis  # FK2: Adresse eines noch nicht angelegten Werkstuecks.
    if re.fullmatch(r"[0-9]+", Path(basis).name) is None:
        papier = _wurzeln.papier_basis(workspace_root=absolut)
        return basis if Path(papier) == Path(absolut) else papier
    common, git_stand = _plan_git_stand(basis)
    if (common is not None
            and tuple(p.casefold() for p in common.parent.parts[-2:]) != _wurzeln.KLON_PAAR):
        return basis  # Bewiesen anderes Repo: keine Ticket-Papier-Suche.
    orte = _wurzeln.systemorte()
    # Beide moeglichen Papier-Orte (alt, ggf. neu) gehoeren in den Schluessel.
    papier_orte = _wurzeln.ticket_orte(_wurzeln.PAPIER_ORDNERNAME, Path(basis).name,
                                       orte.fremd_ordner)
    key = (basis, einstellungen, git_stand,
           tuple(_plan_git_stand(p)[1] for p in papier_orte if p),
           _plan_git_stand(orte.hauptordner)[1])
    if key not in _PLAN_WURZEL_CACHE:
        papier = _wurzeln.papier_basis(workspace_root=absolut)
        _PLAN_WURZEL_CACHE[key] = basis if Path(papier) == Path(absolut) else papier
    return _PLAN_WURZEL_CACHE[key]


def plan_test_basis(state) -> str:
    """Test-Dateien bleiben im Werkstueck, Papier kann daneben liegen."""
    plan = plan_wurzel(state)
    basis = str(REPO_ROOT) if state.get("plan_im_steuerordner") else arbeits_wurzel(state)
    return arbeits_wurzel(state) if Path(plan) != Path(basis) else plan


def _test_pfade(state) -> list[str]:
    """Wiederholtes Flag und alte Checkpoint-Fäden mit einem Textwert."""
    wert = state.get("test_path")
    if isinstance(wert, str):
        return [wert]
    if isinstance(wert, list):
        return wert
    return []


def e4_uebernahme_pruefen(state, *, repo_root=None, cwd=None) -> Optional[str]:
    """None = in Ordnung. Sonst der Block-Grund im Klartext.

    Reine Bewertungsfunktion — mutiert nichts, ruft kein Werkzeug, macht
    keinen Unterprozess auf. `repo_root`/`cwd` sind Test-Nahtstellen; ohne sie
    gelten `REPO_ROOT` und das echte Arbeitsverzeichnis.
    """
    rohwert = state.get("build_out_dir")
    if not isinstance(rohwert, str) or not rohwert.strip():
        return ("Ablage-Ordner (`--build-out-dir`) fehlt oder ist leer — ohne "
                "ihn ist nicht entscheidbar, ob getestet wird was gebaut wurde.")

    def _echt(pfad) -> Optional[str]:
        # realpath statt resolve(): loest Junctions/Symlinks auch dann auf,
        # wenn das Ziel nicht existiert, und wirft nicht.
        try:
            return os.path.realpath(str(pfad))
        except (OSError, ValueError):
            return None

    ablage = _echt(rohwert)
    if ablage is None:
        return ("Ablage-Ordner %r laesst sich nicht zu einem echten Pfad "
                "aufloesen — fail-closed blockiert." % rohwert)

    try:
        arbeitsbaum_roh = cwd if cwd is not None else os.getcwd()
    except OSError as exc:
        return ("Arbeitsverzeichnis nicht ermittelbar (%s) — pytest liefe an "
                "einer unbekannten Stelle, fail-closed blockiert." % exc)
    arbeitsbaum = _echt(arbeitsbaum_roh)
    # S1-2: gestempelt wird der ARBEITS-Baum, nicht die Steuer-Wurzel. Fallen
    # beide auseinander (Bau in einem fremden Projekt), stempelte der Lauf
    # sonst den Commit des BAU-SYSTEMS als Beleg fuer den Test eines anderen
    # Baums — ein Beweis ueber die falsche Sache.
    stempelbaum = _echt(repo_root if repo_root is not None
                        else arbeits_wurzel(state))
    if arbeitsbaum is None or stempelbaum is None:
        return ("Arbeitsbaum oder Stempel-Baum laesst sich nicht aufloesen — "
                "fail-closed blockiert.")

    def _dieselbe_stelle(a: str, b: str) -> Optional[bool]:
        """True/False, oder None wenn nicht entscheidbar (dann: blocken).

        **Korrektur aus Gegencheck-Runde 2 (`gpt-5.6-sol`):** Vorher stand hier
        `normcase(realpath(a)) == normcase(realpath(b))`. `normcase` zieht auf
        Windows JEDES Namenspaar zusammen, das sich nur in der Gross-/
        Kleinschreibung unterscheidet — auf einem case-SENSITIVEN Verzeichnis
        unter Windows (z. B. per `fsutil` gesetzt, oder ein WSL-Baum ueber
        einen Windows-Pfad) sind `Foo` und `foo` aber ZWEI Ordner. Das war ein
        Falsch-GRUEN-Weg: zwei verschiedene Stellen haetten als dieselbe
        gegolten. `os.path.samefile` vergleicht stattdessen, was das
        Dateisystem selbst sagt (Geraet + Inode bzw. Datei-Index) — es raet
        nicht, es fragt.

        Preis, offen benannt: `samefile` braucht BEIDE Pfade auf der Platte.
        Existiert einer nicht, ist die Frage nicht entscheidbar -> None ->
        Block. Das ist hier richtig: `uebernahme_node` laeuft NACH `build_node`;
        ein Ablage-Ordner, den es nicht gibt, hat auch nichts empfangen.
        """
        try:
            return os.path.samefile(a, b)
        except (OSError, ValueError):
            return None

    gleich = _dieselbe_stelle(arbeitsbaum, stempelbaum)
    if gleich is None:
        return ("Arbeitsbaum (%s) oder Stempel-Baum (%s) ist auf der Platte "
                "nicht auffindbar — die Gleichheit ist nicht entscheidbar, "
                "fail-closed blockiert." % (arbeitsbaum, stempelbaum))
    if not gleich:
        return ("Der Baum in dem pytest laeuft (%s) ist NICHT der Baum dessen "
                "Commit gestempelt wird (%s) — der Test-Stempel gehoerte dann "
                "zu einem anderen Stand als der Test. Fail-closed blockiert."
                % (arbeitsbaum, stempelbaum))

    # Gegencheck-Runde 3 (`gpt-5.6-sol`, A-Blocker): drei gleiche Ordner
    # beweisen NICHT, dass pytest diesen Baum prueft. `--test-path` darf
    # absolut sein oder ueber `..` hinauszeigen — dann liefe der Test an einem
    # anderen Baum, waehrend das Tor gruen sagt. Genau das Falsch-Gruen, das E4
    # schliessen soll, nur durch eine andere Tuer.
    #
    # Hier ist "liegt darin" richtig und Gleichheit falsch: `--test-path` ist
    # eine Datei oder ein Unterordner, nie die Wurzel. Geprueft wird deshalb
    # aufsteigend mit demselben `samefile`-Griff wie oben — kein Praefix-
    # Vergleich auf Zeichenketten (`/repo` waere sonst ein Praefix von
    # `/repo-alt`) und keine Case-Raterei.
    test_pfade = _test_pfade(state)
    if not test_pfade:
        return ("Test-Pfad (`--test-path`) fehlt oder ist leer — ohne ihn ist "
                "nicht entscheidbar, WAS geprueft wird. Fail-closed blockiert.")
    # Gegencheck-Runde 4 (`gpt-5.6-sol`, Blocker 1): `--test-path --version`
    # kam durch. Der Pfad existierte nicht, der Aufstieg landete trotzdem im
    # Baum — und pytest liest den Wert als OPTION, beendet sich mit 0 und fuehrt
    # KEINEN Test aus. Falsch-Gruen, ohne dass eine einzige Datei falsch lag.
    # Fassung 4 hatte die Nachsicht gegenueber nicht existierenden Pfaden noch
    # als bewusste Grenze dokumentiert; sie war eine Luecke, kein Zugestaendnis.
    # Zwei Bedingungen deshalb: kein Optionen-Praefix, und der Pfad MUSS da sein.
    for roh_test in test_pfade:
        if not isinstance(roh_test, str) or not roh_test.strip():
            return ("Test-Pfad %r fehlt oder ist leer — fail-closed blockiert." % roh_test)
        if roh_test.strip().startswith("-"):
            return ("Test-Pfad %r beginnt mit '-' — pytest liest das als OPTION, "
                    "nicht als Pfad, beendet sich womoeglich mit 0 und fuehrt "
                    "KEINEN Test aus. Fail-closed blockiert." % roh_test)
        test_ziel = _echt(os.path.join(arbeitsbaum, roh_test))
        if test_ziel is None:
            return ("Test-Pfad %r laesst sich nicht zu einem echten Pfad aufloesen "
                    "— fail-closed blockiert." % roh_test)
        if not os.path.exists(test_ziel):
            return ("Test-Pfad (%s) existiert nicht — pytest wuerde nichts finden, "
                    "was es pruefen koennte. Fail-closed blockiert." % test_ziel)
        if not _liegt_im_baum(test_ziel, arbeitsbaum):
            return ("Test-Pfad (%s) liegt NICHT im getesteten Arbeitsbaum (%s) — "
                    "pytest liefe an einem anderen Baum, waehrend Ablage-Ordner "
                    "und Arbeitsbaum uebereinstimmen. Genau dieser Weg macht das "
                    "Tor sonst wertlos. Fail-closed blockiert."
                    % (test_ziel, arbeitsbaum))

    gleich = _dieselbe_stelle(ablage, arbeitsbaum)
    if gleich is None:
        return ("Ablage-Ordner (%s) ist auf der Platte nicht auffindbar — der "
                "Bau kann dort nichts abgelegt haben. Fail-closed blockiert."
                % ablage)
    if not gleich:
        return ("Ablage-Ordner (%s) ist NICHT der getestete Arbeitsbaum (%s). "
                "**Das Tor verlangt GENAUE Gleichheit, nicht 'liegt darin'** — "
                "das ist der Vertrag, nicht eine Schaetzung: `build.py` setzt "
                "jedes Ziel als <out-dir>/<pfad-aus-dem-umschlag> zusammen "
                "(build.py safe_target), und ob der Umschlag seine Pfade auf "
                "die Repo-Wurzel oder auf einen Unterordner bezieht, weiss der "
                "Graph VOR dem Bau nicht. Statt zu raten verlangt das Tor die "
                "Wurzel. Abhilfe: --build-out-dir auf %s setzen. "
                "Fail-closed blockiert." % (ablage, arbeitsbaum, arbeitsbaum))

    return None


def uebernahme_node(state: GraphState) -> dict:
    """SYS-GRAPH-STUFE2 E4: sitzt zwischen `build_node` und `test_node`.

    Schalter aus (oder Feld fehlt, Alt-Aufrufer) -> leerer Rueckgabewert, der
    Lauf verhaelt sich exakt wie vor E4. Scharf -> `uebernahme_block_grund`
    wird gesetzt, wenn Ablage-Ordner und getesteter Arbeitsbaum auseinander-
    fallen; `route_nach_uebernahme` beendet den Lauf dann VOR dem Test.

    Ticket #1863: Ist (v) die einzige gerissene Sicherung (Plan im Bau
    geaendert), sichert `_bau_sichern` den Bau als Commit und der Lauf endet
    mit benanntem Halt statt mit einem `RuntimeError`.
    """
    bruch = plan_bruch_allein(state)
    if bruch is not None:
        halt = _bau_sichern(state, bruch)
        sys.stderr.write("[UEBERNAHME-TOR] %s\n" % halt)
        return {"uebernahme_block_grund": halt}
    _require_test_welle(state["welle_id"], state)
    if not state.get("uebernahme_tor_scharf"):
        return {}
    # S1-2 (Audit-Befund 3, angenommen): das Tor muss den Ort messen, an
    # dem pytest WIRKLICH laufen wird. `test_node` startet seit dieser
    # Welle im Arbeits-Baum; ohne `cwd` mass das Tor weiter das
    # Verzeichnis des Graphen und blockte einen fremden Arbeits-Baum zu
    # Unrecht. Ohne `--workspace-root` ist `arbeits_wurzel()` die
    # Steuer-Wurzel — und der Vergleich damit unveraendert.
    grund = e4_uebernahme_pruefen(state, cwd=arbeits_wurzel(state))
    if grund is None:
        return {}
    sys.stderr.write("[UEBERNAHME-TOR] %s\n" % grund)
    return {"uebernahme_block_grund": grund}


def route_nach_uebernahme(state) -> str:
    """Reine Routen-Funktion — mutiert NICHTS. Block gesetzt -> END (gar nicht
    testen, damit kein gruener Befund auf ungeaendertem Code entsteht), sonst
    weiter zu commit_node."""
    return END if state.get("uebernahme_block_grund") else "commit_node"


def _bau_sichern(state, grund) -> str:
    """Ticket #1863: sichert den fertigen Bau als Commit, wenn die Bau-Freigabe
    (v) im Bau gerissen ist, und liefert den Halt-Text fuer `uebernahme_block_grund`.

    Dieselbe Strecke wie die Normalstrecke von `commit_node` (`status` mit
    `:(exclude)`, `add -A`, `reset` der beiden Sitzungs-Papiere, `commit`),
    aber ohne `commit_node` zu aendern und ohne `--no-verify`. Scheitert die
    Sicherung, bleibt die Arbeit uncommittet im Ordner und der Text sagt das."""
    import ticket_sitzung  # noqa: E402  (nur die Dateinamen; Datei unveraendert)

    kopf = ("Bau-Freigabe (v): das gebundene Plan-Papier wurde im Bau geändert (%s)."
            % grund)
    wurzel = arbeits_wurzel(state)
    ausserhalb = plan_wurzel(state) != wurzel
    zusatz = (" Das Plan-Papier liegt außerhalb des gesicherten Ordners und ist "
              "nicht gesichert.") if ausserhalb else ""

    def gescheitert(ursache):
        return ("%s Sicherung scheiterte (%s): die Arbeit liegt unverändert im "
                "Ordner (uncommittet).%s" % (kopf, ursache, zusatz))

    def kurz_head():
        try:
            return _current_head_sha(Path(wurzel))[:9]
        except RuntimeError as exc:
            return "(HEAD nicht lesbar: %s)" % exc

    nr, nr_grund = ticket_nr_aus_ordner(wurzel)
    if nr is None:
        return gescheitert(nr_grund)
    pfade = ["--", ".", ":(exclude)%s" % ticket_sitzung.UEBERGABE,
             ":(exclude)%s" % ticket_sitzung.AUFTRAG]
    runde = int(state.get("bau_commits") or 0) + 1
    try:
        stand = _git_im_ordner(wurzel, "status", "--porcelain", *pfade)
        if stand.returncode != 0:
            return gescheitert("git status scheiterte: %s" % _git_fehlertext(stand))
        if not (stand.stdout or "").strip():
            start_head = state.get("bau_start_head")
            jetzt_head = None
            if start_head is not None:
                try:
                    jetzt_head = _current_head_sha(Path(wurzel))
                except RuntimeError:
                    jetzt_head = None
            if jetzt_head is not None and jetzt_head != start_head:
                return ("%s Bau liegt bereits als Commit %s; im Ordner ist "
                        "nichts weiter zu sichern. Nicht getestet, nicht "
                        "geprüft, nicht gelandet. Weiter: Änderung am "
                        "Plan-Papier ansehen (`git show %s`), dann Plan neu "
                        "prüfen.%s" % (kopf, jetzt_head[:9], jetzt_head[:9], zusatz))
            return ("%s Es gibt nichts zu sichern (kein Bau-Ergebnis im Ordner, "
                    "kein neuer Commit seit Bau-Start). Nicht getestet, nicht "
                    "geprüft, nicht gelandet. Weiter: Plan neu prüfen.%s"
                    % (kopf, zusatz))
        add = _git_im_ordner(wurzel, "add", "-A", "--", ".")
        if add.returncode != 0:
            return gescheitert("git add scheiterte: %s" % _git_fehlertext(add))
        reset = _git_im_ordner(wurzel, "reset", "-q", "--",
                               ticket_sitzung.UEBERGABE, ticket_sitzung.AUFTRAG)
        if reset.returncode != 0:
            return gescheitert("git reset scheiterte: %s" % _git_fehlertext(reset))
        nachricht = ["-m", ("Ticket #%s: Bau Runde %d (gesichert — Plan-Papier im "
                            "Bau geändert, nicht getestet)" % (nr, runde)),
                     "-m", grund]
        if state.get("kern_budget_go"):
            nachricht += ["-m", "Kern-Budget-Go: %s" % state["kern_budget_go"]]
        commit = _git_im_ordner(wurzel, "commit", *nachricht)
        if commit.returncode != 0:
            return gescheitert("git commit scheiterte: %s" % _git_fehlertext(commit))
        zweig = _git_im_ordner(wurzel, "rev-parse", "--abbrev-ref", "HEAD")
    except OSError as exc:
        return gescheitert("git nicht aufrufbar: %s" % exc)
    zweig_name = ((zweig.stdout or "").strip() if zweig.returncode == 0 else "") \
        or "(Zweig nicht lesbar)"
    sha = kurz_head()
    if state.get("build_returncode") == 0:
        weiter = ("nur Statuszeile/Nachzug im Plan-Papier: neuer Start ab `test` "
                  "(`--von test` mit erneut angegebenem `--plan-doc`, sonst bindet "
                  "der Start nichts; er bindet die neue Fassung)")
    else:
        weiter = ("der Bau kam rot zurück (build_returncode %s): stattdessen der "
                  "normale Bau-Fehlerweg (erneut `--von bau`), nicht `--von test`"
                  % state.get("build_returncode"))
    return ("%s Der Bau ist gesichert als Commit %s auf %s — nicht getestet, nicht "
            "geprüft, nicht gelandet. Weiter: Änderung am Plan-Papier ansehen "
            "(`git show %s`); %s; inhaltlich geändert: Plan neu prüfen.%s"
            % (kopf, sha, zweig_name, sha, weiter, zusatz))


def _git_im_ordner(wurzel, *args, fehler="replace"):
    """Lokaler git-Aufruf im Arbeitsordner, Ausgabe eingefangen. Kein Zeitlimit:
    lokale Befehle und Hooks enden selbst. Pfadausgaben lesen mit
    `fehler="surrogateescape"` (wie `_status_eintraege`)."""
    import git_lesen
    return subprocess.run(["git", *args], cwd=wurzel, capture_output=True,
                          text=True, encoding="utf-8", errors=fehler, env=git_lesen.lese_umgebung(), **start_hilfe.verborgen_kwargs())


def _pfad_anzeige(pfad) -> str:
    """Pfad fuer stderr: ungueltiges UTF-8 (surrogateescape) wird sichtbar
    maskiert statt die Meldung mit einem Kodierfehler zu verlieren."""
    return str(pfad).encode("utf-8", "backslashreplace").decode("utf-8")


def _fingerabdruck_oder_none(wurzel, pfad):
    """Fingerabdruck, oder None wenn der Pfad sich nicht oeffnen laesst."""
    try:
        return _pfad_fingerabdruck(wurzel, pfad)
    except (OSError, ValueError):
        return None


_E2_RUNDEN_BRIEF = re.compile(r"\.e2-runde\d")
_GELOESCHT_MARKE = "<geloescht>"


def _git_text(roh, fehler="replace") -> str:
    """Ausgabe eines Byte-Laufs als Text (str wird unveraendert durchgereicht)."""
    if isinstance(roh, bytes):
        return roh.decode("utf-8", fehler)
    return roh or ""


def _geaenderte_pfade(wurzel, ausnahmen) -> list:
    """Alle geaenderten/unversionierten Pfade (`git status --porcelain -z
    --untracked-files=all`), ohne die Ausnahmen; bei Umbenennung beide Pfade."""
    return [p for _xy, p in _status_eintraege(wurzel, ausnahmen)]


def _status_eintraege(wurzel, ausnahmen) -> list:
    """Wie `_geaenderte_pfade`, aber als Liste `(XY-Code, Pfad)`; der zweite
    Pfad einer Umbenennung traegt den Code `R `/`C ` der Quelle mit `?`."""
    import git_lesen
    lauf = subprocess.run(
        ["git", "status", "--porcelain", "-z", "--untracked-files=all",
         "--", ".", *[":(exclude)%s" % a for a in ausnahmen]],
        cwd=wurzel, capture_output=True, env=git_lesen.lese_umgebung(), **start_hilfe.verborgen_kwargs())
    if lauf.returncode != 0:
        raise RuntimeError("git status scheiterte: %s"
                           % _git_text(lauf.stderr).strip())
    felder = _git_text(lauf.stdout, "surrogateescape").split("\0")
    pfade, i = [], 0
    while i < len(felder):
        eintrag = felder[i]
        i += 1
        if len(eintrag) < 4:
            continue
        pfade.append((eintrag[:2], eintrag[3:]))
        if eintrag[0] in "RC" or eintrag[1] in "RC":
            if i < len(felder) and felder[i]:
                pfade.append(("? ", felder[i]))
            i += 1
    return pfade


def _pfad_fingerabdruck(wurzel, pfad) -> str:
    """`<Modus>:<sha256>`: Modus `l` Symlink (Hash ueber das Link-Ziel), `x`
    Ausfuehrungsrecht (nur wo das Dateisystem es kennt), sonst `-`; fehlende
    Datei = eigener Marker. Eine reine Modus-Aenderung aendert den Wert."""
    datei = Path(wurzel) / pfad
    try:
        if datei.is_symlink():
            return "l:" + hashlib.sha256(os.fsencode(os.readlink(datei))).hexdigest()
        modus = "x" if (os.name != "nt" and datei.stat().st_mode & 0o111) else "-"
        return modus + ":" + hashlib.sha256(datei.read_bytes()).hexdigest()
    except FileNotFoundError:
        return _GELOESCHT_MARKE
    except IsADirectoryError:
        return "<verzeichnis>"


def _bau_start_stand(wurzel) -> dict:
    """Ticket #1861: {Pfad: Fingerabdruck} der beim Bau-Start geaenderten Pfade
    (ohne Uebergabe/Auftrag). Fehler -> Ausnahme, der Aufrufer meldet laut."""
    import ticket_sitzung  # noqa: E402
    ausnahmen = (ticket_sitzung.UEBERGABE, ticket_sitzung.AUFTRAG)
    return {p: _pfad_fingerabdruck(wurzel, p)
            for p in _geaenderte_pfade(wurzel, ausnahmen)}


def _git_fehlertext(lauf) -> str:
    return " ".join(((lauf.stderr or "") + " " + (lauf.stdout or "")).split())


_KERN_BUDGET_DATEI = REPO_ROOT / "scripts" / "hooks" / "checks" / "kern_budget.py"


def _kern_budget_leser():
    """Der Leser des Wächters (`kern_budget.freigabe_aus_nachricht`), per
    Dateipfad geladen, Datei unveraendert — EINE Lade-Stelle fuer beide
    Form-Pruefungen (`--kern-budget-go`, `--regel-go`)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_kern_budget_lokal",
                                                  _KERN_BUDGET_DATEI)
    if spec is None or spec.loader is None:
        raise ImportError("kein Lader fuer %s" % _KERN_BUDGET_DATEI)
    kern_budget = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kern_budget)
    return kern_budget


def kern_budget_go_form_fehler(wert) -> Optional[str]:
    """Ticket #1266: prueft `--kern-budget-go` mit dem Leser des Waechters
    (`kern_budget.freigabe_aus_nachricht`, per Dateipfad geladen, Datei
    unveraendert) — keine Kopie der Form. Rueckgabe None = Form gut, sonst
    der Fehlertext. Gilt nur eine EINZEILIGE Zeile, die der Waechter genau so
    liest; alles andere (leer, ohne Datum, mehrzeilig) ist ein Fehler."""
    kern_budget = _kern_budget_leser()
    zeile_soll = ("%s %s" % (kern_budget.FREIGABE_PRAEFIX, wert)).strip()
    zeile, fehler = kern_budget.freigabe_aus_nachricht(zeile_soll)
    if zeile is not None and zeile == zeile_soll:
        return None
    return ("--kern-budget-go hat nicht die Form '<JJJJ-MM-TT> <Hans-Wortlaut>' "
            "(einzeilig), die der Kern-Budget-Waechter liest: %r.%s"
            % (wert, (" Waechter: " + fehler) if fehler else ""))


def regel_go_form_fehler(wert) -> Optional[str]:
    """SYS-GRAPH-PFLEGE-01 E1: prueft die FORM von `--regel-go` mit dem Leser
    des Wächters (`kern_budget.freigabe_aus_nachricht`, Datei unveraendert) —
    dieselbe Form wie `--kern-budget-go`: einzeilig,
    '<JJJJ-MM-TT> <Hans-Wortlaut>'. Rueckgabe None = Form gut, sonst
    Fehlertext. Das Programm prueft die Form, nie die Echtheit; der Wortlaut
    wird nie selbst erzeugt, nur durchgereicht (wie `--hans-go`)."""
    if not isinstance(wert, str) or not wert.strip():
        return ("--regel-go fehlt ganz — erwartet ist die Form '<JJJJ-MM-TT> "
                "<Hans-Wortlaut>'; ohne Hans' Wortlaut oeffnet der Halt (4) "
                "nicht")
    kern_budget = _kern_budget_leser()
    zeile_soll = ("%s %s" % (kern_budget.FREIGABE_PRAEFIX, wert)).strip()
    zeile, fehler = kern_budget.freigabe_aus_nachricht(zeile_soll)
    if zeile is not None and zeile == zeile_soll:
        return None
    return ("--regel-go hat nicht die Form '<JJJJ-MM-TT> <Hans-Wortlaut>' "
            "(einzeilig, mit Datum): %r.%s"
            % (wert, (" Waechter: " + fehler) if fehler else ""))


#: Runde 4 (Hinweis): nur diese drei Verneinungs-Woerter entkraeften eine
#: Angabe direkt davor — „ohne Schnitt" oder ein spaeteres zweites Auftreten
#: entscheiden hier nicht; die Liste ist bewusst eng gehalten.
_REGEL_GO_VERNEINUNG = ("kein", "keine", "nicht")


def _regel_go_angabe_steht(norm: str, art: str, pfad: str) -> bool:
    """Rein: Steht '<art> <pfad>' im Wortlaut — mit Wortgrenze NACH dem Pfad
    (Ende, Leer- oder Satzzeichen AUSSER Pfadzeichen: '.'/'-'/"/" und
    Wort-Zeichen dahinter binden nicht), ohne direkt vorangestellte
    Verneinung? Runde 4: der Teilstring-Vergleich liess 'Schnitt <pfad>2'
    und 'kein Schnitt <pfad>' gelten."""
    muster = (re.escape(art) + r"[ \t]+" + re.escape(pfad) + r"(?![\w/.\-])")
    for m in re.finditer(muster, norm):
        vor = norm[:m.start()].rstrip()
        letztes = re.split(r"[^\w]+", vor)[-1] if vor else ""
        if letztes in _REGEL_GO_VERNEINUNG:
            continue
        return True
    return False


def regel_go_abdeckung_fehler(wert, befund) -> Optional[str]:
    """SYS-GRAPH-PFLEGE-01 E1 (Löschungs-Tor-Anteil): je Loeschung oder Schnitt
    einer Regel-Datei im Diff muss Hans' Wortlaut die ausdrueckliche Angabe
    'Löschung <pfad>' bzw. 'Schnitt <pfad>' enthalten; ein allgemeines Go
    oeffnet nicht. Rein: nur Zeichenvergleich (casefold, '/' statt '\',
    ASCII-Varianten 'Loeschung'/'Schnitt' gelten gleich; Wortgrenze nach dem
    Pfad und Verneinungs-Schutz, Runde 4)."""
    fehlt = []
    norm = str(wert or "").replace("\\", "/").casefold()
    for t in (befund or {}).get("treffer") or []:
        pfad = str(t.get("pfad") or "").replace("\\", "/").casefold()
        if t.get("loeschung"):
            art = ("löschung", "loeschung")
        elif t.get("schnitt"):
            art = ("schnitt",)
        else:
            continue
        if not any(_regel_go_angabe_steht(norm, a, pfad) for a in art):
            fehlt.append("%s %s" % (art[0].capitalize(),
                                    str(t.get("pfad") or "")))
    if fehlt:
        return ("im Wortlaut fehlt je genanntem Pfad die ausdrückliche Angabe "
                "'Löschung <pfad>' bzw. 'Schnitt <pfad>': " + "; ".join(fehlt))
    return None


def commit_node(state: GraphState) -> dict:
    """W-GRAPH-ABSCHLUSS-KNOTEN-1 E3: speichert die Bau-Runde auf dem Ticket-Zweig,
    VOR dem Test, damit `test_commit_sha` genau diesen Stand stempelt.

    `TEST-`-Wellen: `{}`, kein Git-Aufruf. Sonst wird alles committet ausser
    `Uebergabe.md` und `Auftrag.md`; beide bleiben Papier der Sitzung, `landen`
    verlangt die Uebergabe ungespeichert im Ordner. Ein Hook, der ablehnt, ist
    ein `commit_block_grund`, nie ein `--no-verify`.

    Ohne Aenderung: Nach bestandenem Bau in der ersten Runde endet der Lauf mit
    `Bau hat nichts geaendert`. Eine belegte BAU_MELDUNG ohne Ergebnis geht
    direkt zur Eskalation, ausser beim leeren Nachbau (#4779). Andere Bau-
    Fehler und unmessbare Selbst-Commits laufen unveraendert ueber den Test.

    Ticket #1861: Nicht in den Commit kommen (a) Runden-Briefe `*.e2-runde<N>*`
    immer, (b) Pfade, die beim Bau-Start schon geaendert waren und deren
    Fingerabdruck (`bau_start_stand`) unveraendert ist (fremde Arbeit); beides
    wird je Pfad auf stderr gemeldet. Ohne Marke (None) entfaellt nur (b).
    Gestaged und committet wird gezielt per Pfadliste; schon vorgemerkte
    fremde Dateien bleiben im Index. Ein Runden-Brief im Selbst-Commit des
    Bauers wird laut gemeldet, die Historie bleibt.

    Ticket #1266: Steht HEAD nicht mehr auf `bau_start_head` (Bauer hat selbst
    committet), zaehlt das in jeder Runde als Bau-Ergebnis (`bau_commits`).
    Ist `kern_budget_go` gesetzt, traegt die Nachricht die Zeile
    `Kern-Budget-Go: <wert>` als eigenen Absatz."""
    if _ist_test_welle(state["welle_id"]):
        return {}
    _require_test_welle(state["welle_id"], state)
    import ticket_sitzung  # noqa: E402  (nur die Dateinamen; Datei unveraendert)

    # Alt-Zustaende ohne Marke behalten ihre Rueckgabe bytegleich. Eine
    # anstehende Marke wird dagegen auch bei erneutem Commit-Aufruf geloescht.
    ruecksetzen = ({"bau_meldung_ohne_ergebnis": False}
                   if state.get("bau_meldung_ohne_ergebnis") else {})

    def block(grund):
        text = "Commit-Schritt: %s" % grund
        sys.stderr.write("[COMMIT] ⛔ %s\n" % text)
        return {**ruecksetzen, "commit_block_grund": text}

    def schaden(grund):
        if not _eskalation_an(state):
            return block(grund)
        text = "Commit-Inhalt beschaedigt: %s" % grund
        sys.stderr.write("[COMMIT] Reparatur noetig: %s\n" % text)
        return {**ruecksetzen,
                "commit_schaden": True, "test_returncode": 1,
                "test_rot_block": [text], "test_output_tail": [text],
                "letzte_quelle": "test"}

    wurzel = arbeits_wurzel(state)
    nr, nr_grund = ticket_nr_aus_ordner(wurzel)
    if nr is None:
        return block(nr_grund)

    def datei_fehler(inhalt, pfad):
        if Path(pfad).suffix.lower() == ".py":
            import warnings
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    compile(inhalt, pfad, "exec", dont_inherit=True)
            except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
                return str(exc)
        elif bytes([0]) in inhalt:
            return "Null-Byte im Dateiinhalt"
        return None

    def pruefe_datei(pfad, ref=None):
        datei = Path(wurzel) / pfad
        if datei.suffix.lower() not in {
                ".py", ".json", ".md", ".yml", ".yaml", ".toml",
                ".js", ".css", ".html", ".sh"}:
            return None
        if ref is not None:
            modus = _git_im_ordner(wurzel, "ls-tree", ref, "--", ":(literal)%s" % pfad)
            if modus.returncode != 0:
                return "%s: committierter Modus nicht lesbar" % _pfad_anzeige(pfad)
            if not modus.stdout.startswith(("100644 ", "100755 ")):
                return None  # Symlinks/Submodule sind kein pruefbarer Quelltext.
            blob = subprocess.run(["git", "show", "%s:%s" % (ref, pfad)],
                                  cwd=wurzel, capture_output=True,
                                  **start_hilfe.verborgen_kwargs())
            if blob.returncode != 0:
                return "%s: committierter Inhalt nicht lesbar" % _pfad_anzeige(pfad)
            inhalt = blob.stdout
        else:
            if datei.is_symlink() or not datei.is_file():
                return None
            inhalt = datei.read_bytes()
        fehler = datei_fehler(inhalt, pfad)
        if fehler is None:
            return None
        alt = subprocess.run(["git", "show", "%s:%s" % (basis, pfad)],
                             cwd=wurzel, capture_output=True,
                             **start_hilfe.verborgen_kwargs())
        if alt.returncode == 0 and datei_fehler(alt.stdout, pfad) is not None:
            sys.stderr.write("[COMMIT] Hinweis: %s schon vor Bau-Start "
                             "beschaedigt: %s\n" % (_pfad_anzeige(pfad), fehler))
            return None
        return "%s: %s" % (_pfad_anzeige(pfad), fehler)

    # Dieselben Ausnahmen in `status` und `add`: Eine Sitzung, die nur ihre
    # Uebergabe geschrieben hat, hat nichts gebaut.
    pfade = ["--", ".", ":(exclude)%s" % ticket_sitzung.UEBERGABE,
             ":(exclude)%s" % ticket_sitzung.AUFTRAG]
    runde = int(state.get("bau_commits") or 0) + 1
    try:
        basis_lauf = _git_im_ordner(wurzel, "merge-base", "origin/main", "HEAD")
        if basis_lauf.returncode != 0 or not basis_lauf.stdout.strip():
            basis = state.get("bau_start_head") or "HEAD"
            start_lauf = _git_im_ordner(wurzel, "rev-parse", "--verify", "--quiet",
                                       basis + "^{commit}")
            if start_lauf.returncode != 0:
                basis = "HEAD"
            sys.stderr.write("[COMMIT] WARNUNG: Merge-Basis mit origin/main nicht lesbar: "
                             "%s; Vergleichsbasis: %s; Inhaltspruefung laeuft weiter.\n"
                             % (_git_fehlertext(basis_lauf), basis))
        else:
            basis = basis_lauf.stdout.strip()
        stand = _git_im_ordner(wurzel, "status", "--porcelain", *pfade,
                               fehler="surrogateescape")
        if stand.returncode != 0:
            return block("git status scheiterte: %s" % _git_fehlertext(stand))
        kandidaten = []
        gewollt = set()
        if (stand.stdout or "").strip():
            # Ticket #1861: Runden-Briefe und unveraenderte Fremd-Arbeit raus.
            start_stand = state.get("bau_start_stand")
            try:
                eintraege = _status_eintraege(wurzel, (ticket_sitzung.UEBERGABE,
                                                       ticket_sitzung.AUFTRAG))
            except RuntimeError as exc:
                return block(str(exc))
            geaendert = [p for _xy, p in eintraege]
            # Eine versionierte Datei, die der Bau durch einen Ordner gleichen
            # Namens ersetzt hat: der Loesch-Pfad `a` darf nicht als Pfadliste
            # laufen — er erfasste auch `a/<Runden-Brief>`. Git loest die
            # Datei-wird-Ordner-Loeschung selbst auf, sobald ein Kind von `a`
            # committet wird.
            ordner_ersetzt = {p for xy, p in eintraege
                              if "D" in xy and os.path.isdir(os.path.join(wurzel, p))
                              and not os.path.islink(os.path.join(wurzel, p))}
            for p in geaendert:
                if _E2_RUNDEN_BRIEF.search(p.replace("\\", "/").rsplit("/", 1)[-1]):
                    sys.stderr.write("[COMMIT] Hinweis: %s (Runden-Brief) nicht "
                                     "im Bau-Commit\n" % _pfad_anzeige(p))
                elif (isinstance(start_stand, dict) and p in start_stand
                      and start_stand[p] == _pfad_fingerabdruck(wurzel, p)):
                    sys.stderr.write("[COMMIT] Hinweis: %s (fremde Aenderung "
                                     "vor Bau-Start, unveraendert) nicht im "
                                     "Bau-Commit\n" % _pfad_anzeige(p))
                else:
                    kandidaten.append(p)
            gewollt = set(kandidaten)
            for p in sorted(ordner_ersetzt):
                if p not in kandidaten:
                    continue
                kandidaten.remove(p)
                if not any(k.startswith(p + "/") for k in kandidaten):
                    sys.stderr.write("[COMMIT] Hinweis: Loeschung von %s (jetzt "
                                     "Ordner ohne Bau-Dateien) nicht im "
                                     "Bau-Commit\n" % _pfad_anzeige(p))
        # Ticket #1266: "HEAD neu seit Bau-Start" — der Bauer hat selbst
        # committet; das ist das Bau-Ergebnis dieser Runde, und `test_node`
        # stempelt den neuen HEAD. Ohne Marke oder bei gescheiterter Messung:
        # heutige Logik unveraendert. Ticket #1861: die Runden-Brief-Pruefung
        # im Selbst-Commit laeuft genau einmal, sobald HEAD sich bewegt hat,
        # auch wenn daneben noch Bau-Aenderungen offen sind.
        kopf_bewegt = False
        jetzt_head = None
        start_head = state.get("bau_start_head")
        if start_head is not None:
            try:
                jetzt_head = _current_head_sha(Path(wurzel))
            except RuntimeError as exc:
                sys.stderr.write("[COMMIT] Hinweis: HEAD nicht lesbar (%s) "
                                 "-> kein Selbst-Commit gewertet.\n" % exc)
                jetzt_head = None
            if jetzt_head is not None and jetzt_head != start_head:
                kopf_bewegt = True
                # Historie bleibt unangetastet, ein Runden-Brief im
                # Selbst-Commit des Bauers wird nur laut gemeldet.
                diff = _git_im_ordner(wurzel, "diff", "--name-only", "-z",
                                      "%s..%s" % (start_head, jetzt_head),
                                      fehler="surrogateescape")
                if diff.returncode != 0:
                    sys.stderr.write("[COMMIT] Hinweis: Selbst-Commit-Dateien "
                                     "nicht lesbar (%s) -> Runden-Brief-Pruefung "
                                     "entfaellt.\n" % _git_fehlertext(diff))
                else:
                    vorab = state.get("bau_start_stand")
                    for p in (diff.stdout or "").split(chr(0)):
                        if p and _E2_RUNDEN_BRIEF.search(
                                p.replace(chr(92), "/").rsplit("/", 1)[-1]):
                            sys.stderr.write("[COMMIT] ⚠ Runden-Brief %s im "
                                             "Selbst-Commit des Bauers\n" % _pfad_anzeige(p))
                        if (p and isinstance(vorab, dict) and p in vorab
                                and vorab[p] == _fingerabdruck_oder_none(wurzel, p)):
                            sys.stderr.write("[COMMIT] ⚠ fremde Vorab-Aenderung "
                                             "%s im Selbst-Commit des Bauers\n" % _pfad_anzeige(p))
        # Auch nach Neustart: alle eigenen HEAD-Dateien seit der Merge-Basis.
        # Offene Kandidaten werden dagegen in der zu committenden Fassung geprueft.
        eigen = _git_im_ordner(wurzel, "diff", "--name-only", "-z",
                               "--diff-filter=d", "%s..HEAD" % basis,
                               fehler="surrogateescape")
        if eigen.returncode != 0:
            return block("eigene Commit-Dateien nicht lesbar: %s" % _git_fehlertext(eigen))
        schaeden = []
        for p in (eigen.stdout or "").split(chr(0)):
            if p and p not in gewollt:
                fehler = pruefe_datei(p, ref="HEAD")
                if fehler is not None:
                    schaeden.append("Fassung in HEAD: %s" % fehler)
        # Vor jedem Index-Schreiben alle Bau-Kandidaten pruefen, auch wenn
        # daneben bereits ein Schaden in HEAD gefunden wurde.
        for p in kandidaten:
            fehler = pruefe_datei(p)
            if fehler is not None:
                schaeden.append(fehler)
        if schaeden:
            return schaden("; ".join(schaeden))
        if not kandidaten:
            if kopf_bewegt:
                return {**ruecksetzen, "bau_commits": runde}
            if (_eskalation_an(state) and start_head is not None
                    and jetzt_head is not None and jetzt_head == start_head
                    and eskalation.classify(state, quelle="bau")
                    == eskalation.Situation.BAU_MELDUNG
                    # Der Wiederholungs-Test liegt noch vor uns. Seine Werte
                    # der Vorrunde duerfen den leeren Nachbau nicht sperren.
                    and not eskalation.nachbau_leer_lage(
                        dict(state, test_returncode=0, test_gate_ok=True))):
                return {"letzte_quelle": "bau", "bau_meldung_ohne_ergebnis": True}
            if runde == 1 and state.get("build_returncode") == 0:
                return block("Bau hat nichts geändert")
            return ruecksetzen
        # Kein :(exclude) beim add: Git lehnt es fuer eine per info/exclude
        # ignorierte Datei mit Exit 1 ab (Befund 58-t992). Das reset haelt beide
        # Papiere auch dann draussen, wenn sie schon vorgemerkt sind (add -f).
        # Ticket #1861: gezielt die Kandidaten, Pfadliste per stdin (NUL-getrennt).
        # Lesen und Schreiben der Pfade mit derselben Fehlerbehandlung.
        pfadliste = chr(0).join(":(literal)%s" % p for p in kandidaten) + chr(0)

        def mit_pfaden(*args, pfade=pfadliste):
            return subprocess.run(
                ["git", *args, "--pathspec-from-file=-", "--pathspec-file-nul"],
                cwd=wurzel, capture_output=True, text=True, encoding="utf-8",
                errors="surrogateescape", input=pfade,
                **start_hilfe.verborgen_kwargs())

        # Pfade, die weder im Arbeitsbaum noch im Index stehen (Quelle einer
        # vorgemerkten Umbenennung), kennt weder `add` noch `commit --only`:
        # erst auf HEAD zuruecksetzen, dann ist es eine gewoehnliche Loeschung.
        indiziert = set(_git_im_ordner(
            wurzel, "ls-files", "-z", fehler="surrogateescape").stdout.split(chr(0)))
        verwaist = [p for p in kandidaten
                    if not os.path.lexists(os.path.join(wurzel, p))
                    and p not in indiziert]
        if verwaist:
            zurueck = mit_pfaden("reset", "-q", pfade=chr(0).join(
                ":(literal)%s" % p for p in verwaist) + chr(0))
            if zurueck.returncode != 0:
                return block("git reset scheiterte: %s" % _git_fehlertext(zurueck))
        add = mit_pfaden("add", "-A")
        if add.returncode != 0:
            return block("git add scheiterte: %s" % _git_fehlertext(add))
        reset = _git_im_ordner(wurzel, "reset", "-q", "--",
                               ticket_sitzung.UEBERGABE, ticket_sitzung.AUFTRAG)
        if reset.returncode != 0:
            return block("git reset scheiterte: %s" % _git_fehlertext(reset))
        # Ticket #1266: Hans' Kern-Budget-Go (beim Start formgeprueft) als
        # eigener Absatz — der Waechter liest genau diese Zeile. Ohne Go
        # byte-gleich zu vorher.
        nachricht = ["-m", "Ticket #%s: Bau Runde %d" % (nr, runde)]
        if state.get("kern_budget_go"):
            nachricht += ["-m", "Kern-Budget-Go: %s" % state["kern_budget_go"]]
        # Ticket #1861: nur die Bau-Pfade committen — schon vorgemerkte fremde
        # Dateien bleiben unangetastet im Index.
        commit = mit_pfaden("commit", *nachricht)
        if commit.returncode != 0:
            return block("git commit scheiterte: %s" % _git_fehlertext(commit))
        # Ticket #1861 Schlussprobe: steht im Commit mehr als die gewollten
        # Bau-Pfade? Nur laut melden, Historie bleibt, der Lauf blockiert nicht.
        probe = _git_im_ordner(wurzel, "show", "--name-only", "--no-renames",
                               "-z", "--format=", "HEAD", fehler="surrogateescape")
        if probe.returncode != 0:
            sys.stderr.write("[COMMIT] Hinweis: Commit-Inhalt nicht lesbar (%s) "
                             "-> Schlussprobe entfaellt.\n" % _git_fehlertext(probe))
        else:
            start_stand = state.get("bau_start_stand")
            for p in (probe.stdout or "").split(chr(0)):
                if not p or p in gewollt:
                    continue
                if _E2_RUNDEN_BRIEF.search(p.replace(chr(92), "/").rsplit("/", 1)[-1]):
                    art = "Runden-Brief"
                elif (isinstance(start_stand, dict) and p in start_stand
                      and start_stand[p] == _fingerabdruck_oder_none(wurzel, p)):
                    art = "fremde Vorab-Aenderung"
                else:
                    art = "nicht in der Bau-Pfadmenge"
                sys.stderr.write("[COMMIT] ⚠ %s ungewollt im Bau-Commit "
                                 "(Schlussprobe: %s)\n" % (_pfad_anzeige(p), art))
    except OSError as exc:
        return block("git nicht aufrufbar: %s" % exc)
    return {**ruecksetzen, "bau_commits": runde}


def route_nach_commit(state) -> str:
    """Rein: Git-Block -> END, Schaden/Meldung -> Eskalation, sonst Test."""
    if state.get("commit_block_grund"):
        return END
    return ("eskalation_node" if (state.get("commit_schaden")
                                 or state.get("bau_meldung_ohne_ergebnis"))
            else "test_node")


def e4_testbericht_zaehlen(bericht_pfad) -> tuple:
    """(ausgefuehrt, uebersprungen) aus dem JUnit-Bericht. (-1, -1) = unbekannt.

    Liest den JUnit-XML-Bericht, den `test_node` selbst angefordert hat, und
    zaehlt die `<testcase>`-Elemente. Reine Lesefunktion.

    **Warum ein Bericht und nicht der Exit-Code** (Gegencheck-Runde 5,
    `gpt-5.6-sol`, A-Blocker): `pytest --collect-only` LISTET die Tests nur auf
    und endet mit Exit **0**. Gemessen an dieser Datei: 52 gesammelt, keiner
    ausgefuehrt, Exit 0. Der Weg dorthin braucht keinen Zugriff auf den Aufruf —
    `PYTEST_ADDOPTS=--collect-only` in der Umgebung genuegt, und `test_node`
    erbt die Umgebung. Ein Exit-Code kann „ich habe nichts getan" nicht von
    „alles gut" unterscheiden; der Bericht kann es.

    **Warum kein Saeubern der Umgebung stattdessen:** `PYTEST_ADDOPTS` zu
    loeschen braeche legitime Nutzung (z. B. `-n auto`) und deckt den zweiten
    vom Pruefer genannten Weg — dieselbe Option in einer pytest-Konfigurations-
    datei — ohnehin nicht ab. Der Beleg deckt beide.

    **Fail-closed an jeder Kante, gemessen statt vermutet:**
    - Bericht fehlt (`-p no:junitxml` in der Umgebung unterdrueckt ihn) -> -1.
    - Bericht unlesbar/kein XML -> -1.
    - Umgebung setzt ein EIGENES `--junit-xml`-Ziel: unser Wert steht auf der
      Kommandozeile und gewinnt (gemessen); der Bericht ist dann leer -> 0.
    Alle drei enden beim Aufrufer als „nicht gruen", nie als stilles Durchwinken.

    **Uebersprungene zaehlen NICHT als ausgefuehrt (Gegencheck-Runde 9).** Hier
    stand bis Fassung 9 das Gegenteil, als *„bewusst nicht unterschieden"*
    ausgewiesen: ein uebersprungener Testfall zaehle mit, damit eine
    plattformbedingt uebersprungene Sammlung nicht faelschlich rot werde. Das war
    der **fuenfte** Fall der Bauart „dokumentierte Grenze, die ein Loch ist"
    (Befund-Akte MEMO_Bau-Fehlerbilder Nr. 8). Gemessen auf einem
    VERSEHENS-Weg: eine Testdatei mit
    `pytest.mark.skipif(os.getenv("KS_SKIP_ALLES") == "1")` und gesetzter
    Variable ergab 2 berichtete Faelle, **null ausgefuehrte**, Erwartung 2
    erfuellt, Tor gruen. `skipif` auf eine Umgebungsvariable ist gaengige
    Praxis — kein feindlicher Code noetig.

    Der Preis ist benannt und bleibt: eine Sammlung, die zurecht komplett
    uebersprungen wird, blockt jetzt. Das ist richtig herum — ein Bau-Tor, das
    „nichts wurde ausgefuehrt" als Erfolg meldet, ist wertlos; und der Grund
    nennt die Zahl der Uebersprungenen, damit die Ursache sofort sichtbar ist.
    """
    import xml.etree.ElementTree as ET
    try:
        wurzel = ET.parse(str(bericht_pfad)).getroot()  # noqa: S314 - JUnit-Bericht des vom Graphen gestarteten pytest-Laufs
    except (OSError, ET.ParseError, ValueError):
        return (-1, -1)
    faelle = wurzel.findall(".//testcase")
    uebersprungen = sum(1 for f in faelle if f.find("skipped") is not None)
    return (len(faelle) - uebersprungen, uebersprungen)


def _test_infrastruktur(commit_sha, exc):
    grund = '[TEST] Infrastruktur: Verteiler-Stoerung: ' + str(exc)
    sys.stderr.write(grund + '\n')
    return {'test_returncode': 3, 'rot_tor_exit': 3, 'test_commit_sha': commit_sha,
            'test_output_tail': [grund], 'test_rot_block': [grund],
            'test_rot_namen': [], 'test_fremd_rot': [], 'test_gelaufen_anzahl': None,
            'test_uebersprungen_anzahl': None, 'test_beleg_art': None,
            'letzte_quelle': 'test'}


def _test_node_projekt(state, arbeitsbaum, commit_sha) -> dict:
    """Fremd-Zweig des `test_node` (SYS-FREMD-REPARATUR-01 W1 E3, Plan B).

    Liegt im Arbeitsbaum die Projekt-Datei `ks-projekt.json`, faehrt der Knoten
    den Befehl des Projekts statt pytest. Wiederverwendung statt Doppel: die
    Befehlsliste baut `ticket_sitzung._fremd_testbefehl` (Lazy-Import, derselbe
    Muster wie Graph-:2381; ein erster Eintrag `python` wird `sys.executable`).

    Keine stillen Limits:
      * kein Zeitlimit — Wert: keiner · Quelle: `_fremd_tests` (ticket_sitzung.py)
        hat ebenfalls keines; `feedback_lebenszeichen_vor_stoppuhr_2026-10-23`
        verlangt einen belegten Schaden · Konsequenz: ein haengender Test haengt
        den Lauf; die Sitzung sieht das am fehlenden Fortschritt. Pytest-Tail:
        die letzten nicht-leeren Zeilen aus stdout UND stderr, sonst bliebe der
        Fehler-Fingerabdruck bei stderr-Ausgaben leer.
      * `test_returncode=2` bei Mangel-/Nicht-Start — dieselbe Rot-Linie wie
        `_fremd_tests`; die Eskalation behandelt es wie TEST_ROT.
      * Ein oder mehrere `--test-path` wirken nicht auf den Befehl; `test_node` sagt das in einer
        lauten stderr-Zeile.

     **Ein gruener Exit allein ist kein Beleg (E7):** die Auswertung teilt sich
     der Knoten mit der Landung (`ticket_sitzung._fremd_pruefe_testlauf`, keine
     zweite Parser-Kopie). Exit 0 mit 0 ausgefuehrten Tests (alle uebersprungen,
     leere Menge) oder ohne erkennbare Zahl ist rot: `test_returncode=1` und der
     laute Mangeltext in `test_output_tail`. `test_gelaufen_anzahl` traegt die
     erkannte Zahl, wenn bekannt (None, wenn unlesbar). Ein gesetztes Feld
     `test_zaehlen` liefert die Zahl wie bei der Landung.

     Gegenueber dem pytest-Zweig: kein JUnit-Bericht;
     `test_beleg_art="exit-code"` bleibt die Schnittstellen-Markierung, ein
     gruener Exit wird aber erst mit der Mindestzahl zum Beleg.
     `test_uebersprungen_anzahl` = None.

     Jeder rote Weg (roter Exit, Exit 0 ohne belegte Tests, kaputte Projekt-Datei,
     nicht startbarer Befehl) baut denselben Fehlerblock wie das Lauf-Log, schreibt
     ihn nach stderr und legt ihn in `test_rot_block`; bei Gruen ist er leer.
     `test_output_tail` und `test_returncode` bleiben unveraendert.
     """
    import ticket_sitzung as ts        # lazy (Graph-Naht wie :2381), Feld `test`
    umgebung = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    umgebung.pop("PYTEST_ADDOPTS", None)   # schaden Node nicht, schuetzen einen Python-Fremdbefehl

    def rueck(returncode, zeilen, anzahl=None, quelle=None, mangel=None):
        block = []
        if returncode != 0:
            q_stdout, q_stderr = quelle if quelle is not None else ("", "")
            block = _test_rot_log_zeilen(
                returncode, q_stdout, q_stderr, projekt=True, mangel=mangel)
            sys.stderr.write("\n".join(block) + "\n")
        return {
            "test_returncode": returncode,
            "rot_tor_exit": None,
            "test_commit_sha": commit_sha,
            "test_output_tail": zeilen[-TEST_TAIL_ZEILEN:],
            "test_rot_block": block,
            "test_rot_namen": [],  # Fremd-Befehl liefert keine pytest-IDs.
            "test_fremd_rot": [],
            "test_gelaufen_anzahl": anzahl,
            "test_uebersprungen_anzahl": None,
            "test_beleg_art": "exit-code",
            "letzte_quelle": "test",
        }

    befehl, mangel = ts._fremd_testbefehl(arbeitsbaum)
    if mangel:
        zeilen = [z.strip() for z in mangel.splitlines() if z.strip()]
        return rueck(2, zeilen, mangel=mangel)
    zaehlbefehl, mangel = ts._fremd_zaehlbefehl(arbeitsbaum)
    if mangel:
        zeilen = [z.strip() for z in mangel.splitlines() if z.strip()]
        return rueck(2, zeilen, mangel=mangel)
    import verteiler
    oertlicher_befehl = befehl
    try:
        befehl = verteiler.lauf_befehl(befehl, arbeitsbaum, steuer_ordner=REPO_ROOT)
    except (OSError, ValueError) as exc:
        return _test_infrastruktur(commit_sha, exc)
    verteilt = befehl is not oertlicher_befehl
    # Der Beleg ist output-only; keine lokalen Reports/Pakete fuer die Zaehlung.
    with tempfile.TemporaryDirectory(prefix='ks-projekt-test-') as tmp:
        beleg = Path(tmp) / 'zaehlung.json'
        if verteilt and zaehlbefehl is not None:
            # Die vorhandene Auswertung laeuft im SELBEN Auftrag nach dem Test.
            # Kein zweiter Parser und kein Zugriff auf einen oertlichen Report.
            code = (
                'import sys,json,subprocess\nfrom pathlib import Path\n'
                'sys.path.insert(0,sys.argv[1])\nimport verteiler_worker as vw\n'
                'test=json.loads(sys.argv[2]); zaehlen=json.loads(sys.argv[3])\n'
                'if test[0]=="@python": test[0]=sys.executable\n'
                'if zaehlen[0]=="@python": zaehlen[0]=sys.executable\n'
                'vw.prozess_ende(vw.projekt_testlauf(test,zaehlen,Path(sys.argv[4])))\n')
            try:
                befehl = verteiler.lauf_befehl(
                    [sys.executable, '-c', code, str(Path(REPO_ROOT) / 'scripts'),
                     json.dumps(['@python' if oertlicher_befehl[0] == sys.executable else oertlicher_befehl[0],
                                 *oertlicher_befehl[1:]]),
                     json.dumps(['@python' if zaehlbefehl[0] == sys.executable else zaehlbefehl[0],
                                 *zaehlbefehl[1:]]), str(beleg)],
                    arbeitsbaum, steuer_ordner=REPO_ROOT, ergebnisse=[beleg])
            except (OSError, ValueError) as exc:
                return _test_infrastruktur(commit_sha, exc)
        try:
            # Oertliche Projekt-Tests behalten Einlass und Ausschalter unveraendert.
            with startkoordination.einlass("graph_pytest", state.get("set_id"), oertlich=not verteilt):
                ausfuehren = verteiler.lauf_vertreter if verteilt else subprocess.run
                ergebnis = ausfuehren(befehl, cwd=str(arbeitsbaum), capture_output=True,
                                     text=True, encoding="utf-8", errors="replace", env=umgebung)
        except OSError as exc:
            text = ("ABBRUCH: Testbefehl aus %s nicht startbar - nicht gelandet: %s"
                    % (ts.PROJEKT_DATEI, exc))
            return rueck(2, [z.strip() for z in text.splitlines() if z.strip()], mangel=text)
        stoerung = verteiler.lauf_stoerung(ergebnis.returncode, ergebnis.stderr)
        if stoerung is not None:
            grund = '[TEST] Infrastruktur: Verteiler-Stoerung: ' + stoerung
            return {**rueck(3, [grund], mangel=grund), 'rot_tor_exit': 3}
        roh = "%s\n%s" % (ergebnis.stdout or "", ergebnis.stderr or "")
        zeilen = [z.strip() for z in roh.splitlines()
                  if z.strip() and not z.strip().startswith('[verteiler]')]
        if verteilt and zaehlbefehl is not None:
            try:
                anzahl, mangel = json.loads(beleg.read_text(encoding='utf-8'))
            except (OSError, ValueError) as exc:
                grund = '[TEST] Infrastruktur: Zaehlbeleg unlesbar: ' + str(exc)
                return {**rueck(3, zeilen + [grund], mangel=grund), 'rot_tor_exit': 3}
        else:
            anzahl, mangel = ts._fremd_pruefe_testlauf(ergebnis.returncode, roh, zaehlbefehl, arbeitsbaum)
        quelle = (ergebnis.stdout, ergebnis.stderr)
        if mangel:
            zeilen.extend(z.strip() for z in mangel.splitlines() if z.strip())
            return rueck(ergebnis.returncode or 1, zeilen, anzahl, quelle=quelle, mangel=mangel)
        return rueck(ergebnis.returncode, zeilen, anzahl, quelle=quelle)


def _test_rot_namen(stdout, stderr, obergrenze=TEST_LOG_FEHLER_MAX) -> list[str]:
    """#4779: eindeutige pytest-IDs, nicht Teil des Fehler-Fingerabdrucks.

    obergrenze begrenzt die Log-Liste; None liefert alle Namen ungekuerzt.
    """
    namen = []
    gesehen = set()
    for text in (stdout, stderr):
        for zeile in (text or "").splitlines():
            zeile = zeile.strip()
            if zeile.startswith(("FAILED ", "ERROR ")):
                name = zeile.split(" ", 1)[1].split(" - ", 1)[0].strip()
                if name and name not in gesehen:
                    gesehen.add(name)
                    namen.append(name)
    # Wert 50, Quelle TEST_LOG_FEHLER_MAX (Fehlerzeilen im Lauf-Log).
    # Konsequenz: erste 50 IDs, Restzahl explizit statt stiller Kuerzung.
    if obergrenze is not None and len(namen) > obergrenze:
        return namen[:obergrenze] + [
            "… und %d weitere" % (len(namen) - obergrenze)]
    return namen


def _test_vergleich_namen(stdout, stderr):
    """Nur IDs aus echten pytest-Kurzberichten, nicht aus Captured Logs."""
    bloecke = []
    for text in (stdout, stderr):
        aktiv = False
        letzter = []
        for zeile in (text or "").splitlines():
            if re.fullmatch(r'=+ short test summary info =+', zeile):
                # Ein Captured-Block kann selbst einen pytest-Lauf zeigen.
                # Massgeblich ist der letzte, aeussere Kurzbericht.
                aktiv = True
                letzter = []
            elif re.fullmatch(r'=+(?: .+? )?=+', zeile):
                aktiv = False
            elif aktiv:
                letzter.append(zeile)
        bloecke.extend(letzter)
    namen = []
    for zeile in bloecke:
        zeile = zeile.strip()
        if not zeile.startswith(("FAILED ", "ERROR ")):
            continue
        rest = zeile.split(" ", 1)[1]
        name = rest.split(" - ", 1)[0]
        if "[" in name:
            # pytest-Parameter sind frei waehlbarer Text, auch mit ' - '.
            # Ein internes '] - ' ist nicht eindeutig: kein Vergleich.
            if rest.count("] - ") > 1:
                return []
            if "] - " in rest:
                name = rest.split("] - ", 1)[0] + "]"
            elif rest.endswith("]"):
                name = rest
            else:
                return []
        name = name.strip()
        if name and name not in namen:
            namen.append(name)
    return namen


def _test_rot_log_zeilen(returncode, stdout, stderr, *, projekt=False,
                        mangel=None) -> list[str]:
    """Ticket #3057: die Zeilen des Fehlerblocks fuer das Lauf-Log bei rotem
    pytest. Rein (keine Seiteneffekte); der Fingerabdruck der Eskalation
    (`test_output_tail`) wird daraus NICHT gespeist.

    `projekt=True` ist der Fremd-Zweig (`_test_node_projekt`): Kopf nennt
    „Projekt-Testlauf rot" statt „pytest rot", ANSI-Steuerzeichen werden
    entfernt, auch vitest-Zeilen `FAIL ` zaehlen als Fehlerzeilen, `E `-Zeilen
    stehen unabhaengig von Fehlerzeilen (Obergrenze TEST_LOG_URSACHE_MAX), danach
    folgen immer die letzten TEST_LOG_REST_ZEILEN nicht-leeren Zeilen und zuletzt
    ein uebergebener Mangeltext. Ohne den Schalter bleibt die Ausgabe
    byte-gleich.
    """
    if projekt:
        import ticket_sitzung as ts        # lazy (Graph-Naht)
        text = ts.ANSI_STEUER.sub(
            "", "%s\n%s" % (stdout or "", stderr or ""))
        zeilen = [ln.strip() for ln in text.splitlines() if ln.strip()]
        block = [
            f"[TEST] ⛔ Projekt-Testlauf rot (returncode={returncode}) — Fehlerzeilen:"]
        fehler = [z for z in zeilen
                  if z.startswith(("FAILED ", "ERROR ", "FAIL "))]
        block += fehler[:TEST_LOG_FEHLER_MAX]
        if len(fehler) > TEST_LOG_FEHLER_MAX:
            block.append(
                f"... und {len(fehler) - TEST_LOG_FEHLER_MAX} weitere FAILED/ERROR/"
                f"FAIL-Zeilen (nicht gedruckt, Obergrenze {TEST_LOG_FEHLER_MAX})")
        ursachen = [z for z in zeilen if z.startswith("E ")]
        if ursachen:
            block.append("(Ursache aus dem Bericht, E-Zeilen, höchstens "
                         f"{TEST_LOG_URSACHE_MAX}:)")
            block += ursachen[:TEST_LOG_URSACHE_MAX]
            if len(ursachen) > TEST_LOG_URSACHE_MAX:
                block.append(
                    f"... und {len(ursachen) - TEST_LOG_URSACHE_MAX} weitere "
                    f"E-Zeilen (nicht gedruckt, Obergrenze {TEST_LOG_URSACHE_MAX})")
        rest = zeilen[-TEST_LOG_REST_ZEILEN:]
        block.append(f"(letzte {len(rest)} nicht-leere Zeilen:)")
        block += rest
        if mangel:
            block += [z.strip() for z in mangel.splitlines() if z.strip()]
        return block
    zeilen = [ln.strip() for text in (stdout, stderr)
              for ln in (text or "").splitlines() if ln.strip()]
    block = [f"[TEST] ⛔ pytest rot (returncode={returncode}) — Fehlerzeilen:"]
    fehler = [z for z in zeilen if z.startswith(("FAILED ", "ERROR "))]
    if not fehler:
        rest = zeilen[-TEST_LOG_REST_ZEILEN:]
        block.append(
            f"(keine FAILED/ERROR-Zeile; letzte {len(rest)} nicht-leere Zeilen:)")
        return block + rest
    block += fehler[:TEST_LOG_FEHLER_MAX]
    if len(fehler) > TEST_LOG_FEHLER_MAX:
        block.append(
            f"... und {len(fehler) - TEST_LOG_FEHLER_MAX} weitere FAILED/ERROR-"
            f"Zeilen (nicht gedruckt, Obergrenze {TEST_LOG_FEHLER_MAX})")
    # Sammelfehler: pytest nennt in der Kurzzeile keine Ursache.
    if any(z.startswith("ERROR ") for z in fehler):
        ursachen = [z for z in zeilen if z.startswith("E ")]
        block.append("(Ursache aus dem Bericht, E-Zeilen, höchstens "
                     f"{TEST_LOG_URSACHE_MAX}:)")
        block += ursachen[:TEST_LOG_URSACHE_MAX]
        if len(ursachen) > TEST_LOG_URSACHE_MAX:
            block.append(
                f"... und {len(ursachen) - TEST_LOG_URSACHE_MAX} weitere E-Zeilen "
                f"(nicht gedruckt, Obergrenze {TEST_LOG_URSACHE_MAX})")
    return block


def test_node(state: GraphState) -> dict:
    """Ruft pytest gegen ein oder mehrere state['test_path'] per subprocess auf. Stempelt den
    Commit-Stand VOR dem pytest-Aufruf (haelt den Stand zum Testzeitpunkt
    fest, nicht danach).

    **SYS-FREMD-REPARATUR-01 W1 E3 (Plan B): Liegt im Arbeits-Baum die
    Projekt-Datei `ks-projekt.json`, faehrt dieser Knoten den Befehl des
    Projekts (`_test_node_projekt`) statt pytest.** Im Bau-System-Repo gibt es
    die Datei nicht (`ls ks-projekt.json` → nicht gefunden), damit bleibt der
    Bau-System-Zweig byte-gleich. `--test-path` bleibt Pflichtschalter im
    Voll-Lauf und wirkt im Fremd-Fall NICHT auf den Befehl — laute Zeile in
    `_test_node_projekt`.

    SYS-GRAPH-STUFE2 E4 Fassung 6: steht das Uebernahme-Tor scharf, fordert
    dieser Knoten zusaetzlich einen JUnit-XML-Bericht an und zaehlt daraus die
    ausgefuehrten Testfaelle.

    **Fassung 8 (Gegencheck-Runde 7): die Quelle statt des Symptoms.** Drei
    Runden hintereinander fand derselbe Pruefer denselben Bauart-Fehler —
    `--test-path --version` (R4), `--collect-only` (R5), `-k <filter>` (R7).
    Jedes Mal war es eine pytest-Option, die der Lauf von AUSSEN erbt, und
    jedes Mal wurde nur das einzelne Loch gestopft. Fassung 8 nimmt dem Lauf
    die geerbten Optionen ab: `PYTEST_ADDOPTS` wird aus der Umgebung des
    Unterprozesses ENTFERNT und `-o addopts=` setzt die Zeile aus der
    pytest-Konfigurationsdatei ausser Kraft. Gemessen: mit `-k` aus BEIDEN
    Quellen liefen 1 von 3 Tests, danach wieder 3 von 3.

    **Preis, ausdruecklich (P0 „keine stillen Limits"):** wer bei scharfem Tor
    absichtlich Optionen setzt (`-n auto`, Abdeckungs-Schalter, eigene Marker),
    verliert sie fuer DIESEN Lauf. Das ist gewollt — ein Tor, das dem Aufrufer
    erlaubt, den Umfang des Beweises zu bestimmen, beweist nichts. Tor aus =
    unveraendert.

    Die Zaehlung des Berichts bleibt als ZWEITE Reihe bestehen: sie faengt, was
    an den Optionen vorbei zu null ausgefuehrten Tests fuehrt.

    **Tor aus -> argv byte-gleich zu vor E4**, kein Bericht; die Umgebung bleibt
    nur bei `TEST-`-Wellen unveraendert, sonst traegt sie seit
    W-GRAPH-ABSCHLUSS-KNOTEN-1 E3 `PYTHONDONTWRITEBYTECODE=1`. Der
    Rueckgabewert traegt das Feld `test_gelaufen_anzahl` dann mit `None` —
    genau genommen also ein Schluessel mehr als vor E4 (Gegencheck-Runde 7,
    C-Befund). Kein Konsument liest ihn ausser `e4_testbeleg_fehlt`, und der
    schweigt bei ausgeschaltetem Tor.
    """
    _require_test_welle(state["welle_id"], state)

    # S1-2: Stempel und pytest gehoeren zum ARBEITS-Baum. Ohne
    # `--workspace-root` ist das `REPO_ROOT` — also unveraendert.
    arbeitsbaum = arbeits_wurzel(state)
    commit_sha = _current_head_sha(arbeitsbaum)

    # SYS-FREMD-REPARATUR-01 W1 E3 (Plan B): Projekt-Befehl statt pytest.
    from rot_tor import rot_tor_graph
    if _fremd_projekt_datei(arbeitsbaum):
        sys.stderr.write(
            "[TEST] Projekt-Datei ks-projekt.json im Arbeits-Baum: der "
            "Testbefehl des Projekts faehrt statt pytest; --test-path %r "
            "wirkt nicht auf den Befehl.\n" % (state.get("test_path"),))
        sys.stderr.write("Rot-Tor: Fremd-Projekt, nicht im Umfang (nur pytest im KS-Repo)\n")
        return _test_node_projekt(state, arbeitsbaum, commit_sha)

    cmd = [sys.executable, "-m", "pytest", *_test_pfade(state)]

    scharf = bool(state.get("uebernahme_tor_scharf"))
    bericht = None
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E3: ein Testlauf hinterlaesst keine Dateien im
    # Arbeitsbaum; `__pycache__` waere sonst eine Aenderung nach dem Commit.
    umgebung = None
    if scharf or not _ist_test_welle(state["welle_id"]):
        umgebung = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    if scharf:
        # `mkstemp` legt die Datei LEER an und reserviert den Namen. Sie wird
        # bewusst NICHT vorher geloescht (Gegencheck-Runde 6, B-Risiko): das
        # Loeschen gaebe die Reservierung wieder auf und oeffnete ein Fenster
        # zwischen Loeschen und Schreiben. Ein "alter Bericht als falscher
        # Beleg" kann es hier nicht geben — die Datei ist neu und leer, und
        # leer heisst beim Auswerten `-1` (kein XML) und damit Block.
        #
        # `mkstemp` steht INNERHALB des try (Gegencheck-Runde 7, B-Befund):
        # wirft `os.close(fd)`, laege die Datei sonst ausserhalb der
        # Aufraeum-Klammer und bliebe samt offenem Griff liegen.
        fd = None
        try:
            fd, bericht = tempfile.mkstemp(prefix="e4_testbeleg_", suffix=".xml")
        finally:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
        # Wurzel-Fix R7: die zwei Quellen geerbter Optionen abklemmen.
        # `-o addopts=` gilt fuer pytest.ini / pyproject.toml / setup.cfg
        # gleichermassen; `PYTEST_ADDOPTS` sitzt in der Umgebung und wird
        # entfernt statt geleert (ein leerer Wert ist ebenfalls harmlos, aber
        # „nicht gesetzt" ist der Zustand, den ein sauberer Lauf haette).
        umgebung.pop("PYTEST_ADDOPTS", None)
        cmd = cmd + ["-o", "addopts=", "--junit-xml=%s" % bericht]

    # `env=` nur, wenn eine Umgebung gebaut wurde, nicht als `env=None`
    # (Gegencheck-Runde 7): so bleibt der Aufruf einer `TEST-`-Welle bei
    # abgeschaltetem Tor auch in den Schluesselwoertern identisch zu vor E4.
    zusatz = {"env": umgebung} if umgebung is not None else {}
    # S1-2: pytest laeuft IM Arbeits-Baum. `cwd` wird nur mitgegeben, wenn er
    # von der Steuer-Wurzel abweicht — sonst bliebe der Aufruf nicht
    # byte-gleich zu vor dieser Welle (dieselbe Sorgfalt wie beim `env=` oben).
    if os.path.realpath(arbeitsbaum) != os.path.realpath(str(REPO_ROOT)):
        zusatz["cwd"] = arbeitsbaum
    import verteiler
    oertlicher_cmd = cmd
    try:
        try:
            cmd = verteiler.lauf_befehl(cmd, arbeitsbaum, ergebnisse=[bericht] if bericht else [])
        except (OSError, ValueError) as exc:
            return _test_infrastruktur(commit_sha, exc)
        if cmd is not oertlicher_cmd:
            zusatz['cwd'] = arbeitsbaum
        # Der Vertreter wartet ohne Lastplatz, nur der Worker haelt graph_pytest.
        with startkoordination.einlass("graph_pytest", state.get("set_id"),
                                      oertlich=cmd is oertlicher_cmd):
            if cmd is oertlicher_cmd:
                result = subprocess.run(cmd, capture_output=True, text=True,
                                        encoding="utf-8", errors="replace", **zusatz)
            else:
                result = verteiler.lauf_vertreter(cmd, capture_output=True, text=True,
                                                 encoding="utf-8", errors="replace", **zusatz)
        anzahl, uebersprungen = (
            e4_testbericht_zaehlen(bericht) if scharf else (None, None))
    finally:
        if bericht:
            try:
                os.unlink(bericht)
            except OSError as exc:
                # Nicht still: eine liegengebliebene Datei ist harmlos, ein
                # stilles Verschlucken waere es nicht.
                sys.stderr.write(
                    "[UEBERNAHME-TOR] Hinweis: Testbeleg %s nicht aufraeumbar "
                    "(%s)\n" % (bericht, exc))

    stoerung = verteiler.lauf_stoerung(result.returncode, result.stderr)
    if stoerung is not None:
        grund = '[TEST] Infrastruktur: Verteiler-Stoerung: ' + stoerung
        sys.stderr.write(grund + '\n')
        return {'test_returncode': 3, 'rot_tor_exit': 3, 'test_commit_sha': commit_sha,
                'test_output_tail': [grund], 'test_rot_block': [grund],
                'test_rot_namen': [], 'test_fremd_rot': [], 'test_gelaufen_anzahl': anzahl,
                'test_uebersprungen_anzahl': uebersprungen,
                'test_beleg_art': None, 'letzte_quelle': 'test'}

    # Ticket #3057: bei Rot nennt das Lauf-Log Test und Fehler; derselbe Block
    # geht als `test_rot_block` in den Zustand (Rueckkanal an den Bauer).
    rot_block = []
    fremd_rot = []
    test_returncode = result.returncode
    if result.returncode != 0:
        from fremdes_rot import pruefe_fremdes_rot
        vergleich = pruefe_fremdes_rot(
            arbeitsbaum, result.returncode, result.stdout,
            _test_vergleich_namen(result.stdout, result.stderr),
            state.get("set_id"), stderr=result.stderr)
        fremd_rot = vergleich["fremd"]
        if vergleich["grund"]:
            sys.stderr.write("[FREMDES-ROT] Nicht vergleichbar: " + vergleich["grund"] + "\n")
        for nodeid in fremd_rot:
            sys.stderr.write("[FREMDES-ROT] Schon auf dem Ausgangsstand gleich rot, "
                             "nicht gegen den Bau: " + nodeid + "\n")
        if fremd_rot and not vergleich["eigen"] and not vergleich["grund"]:
            test_returncode = 0
        else:
            rot_block = _test_rot_log_zeilen(
                result.returncode, result.stdout, result.stderr)
            if fremd_rot:
                rot_block.append("Fremd (schon auf dem Ausgangsstand gleich rot, "
                                 "nicht Teil dieses Auftrags): " + ", ".join(fremd_rot))
            sys.stderr.write("\n".join(rot_block) + "\n")

    # W-GRAPH-5: die letzten nicht-leeren Ausgabezeilen sind eine Zutat des
    # Fehler-Fingerabdrucks bei TEST_ROT (eskalation.fingerprint). Ohne sie
    # saehen zwei verschiedene Testfehler auf demselben Commit gleich aus.
    zeilen = [ln.strip() for ln in (result.stdout or "").splitlines()
              if ln.strip() and not ln.strip().startswith('[verteiler]')]
    # #3236: rejected proof is TEST_ROT; unavailable infrastructure stops.
    ergebnis = rot_tor_graph(arbeitsbaum, commit_sha, {
        "test_returncode": test_returncode,
        "test_commit_sha": commit_sha,
        "test_output_tail": zeilen[-TEST_TAIL_ZEILEN:],
        "test_rot_block": rot_block,
        "test_rot_namen": (_test_rot_namen(result.stdout, result.stderr)
                           if test_returncode != 0 else []),
        "test_fremd_rot": fremd_rot,
        "test_gelaufen_anzahl": anzahl,
        "test_uebersprungen_anzahl": uebersprungen,
        # SYS-FREMD-REPARATUR-01 W1 E3: pytest-Zeile mit Zaehlbericht; der
        # Fremd-Zweig traegt stattdessen "exit-code" (siehe `_test_node_projekt`).
        "test_beleg_art": None,
        "letzte_quelle": "test",
    })
    # Macht erst `rot_tor_graph()` den Lauf rot, traegt `test_rot_block` dessen
    # Meldung — die Zeile `[ROT-TOR] …` aus `test_output_tail`.
    if not rot_block and ergebnis.get("test_returncode") != 0:
        tor_zeilen = [z for z in (ergebnis.get("test_output_tail") or [])
                      if z.startswith("[ROT-TOR] ")]
        if tor_zeilen:
            ergebnis = dict(ergebnis, test_rot_block=[tor_zeilen[-1]])
    return ergebnis


def e4_testbeleg_fehlt(state) -> Optional[str]:
    """None = Beleg in Ordnung (oder Tor aus). Sonst der Grund im Klartext.

    SYS-GRAPH-STUFE2 E4 Fassung 6 (Gegencheck-Runde 5): Exit 0 heisst NICHT
    „getestet". `--collect-only` — aus der geerbten Umgebung ODER aus einer
    pytest-Konfigurationsdatei, beides gemessen — listet die Tests nur auf und
    endet mit 0. Ohne diese Pruefung meldet der Graph gruen auf ungeprueften
    Aenderungen: dieselbe Fehlerart, gegen die das Uebernahme-Tor gebaut wurde,
    nur durch eine andere Tuer.

    **Eigene Funktion, nicht nur ein Zweig in `_check_test_gate`
    (Gegencheck-Runde 6, `gpt-5.6-sol` A-Blocker 1):** `_check_test_gate` ist
    seit W-GRAPH-4 ein WARN-Melder — sein Befund blockt nur, wenn zusaetzlich
    das TEST-Tor scharf steht (`--test-tor`, Default `warn`). Fassung 6 haengte
    den Beleg dort hinein und war damit bei `--uebernahme-tor scharf` allein
    wirkungslos: der Grund wurde gedruckt, `main()` gab trotzdem 0 zurueck. Die
    Zusage „scharfes Uebernahme-Tor blockiert bei keinem ausgefuehrten Test"
    war nicht eingeloest. Jetzt wertet `main()` diese Funktion SELBST aus und
    beendet mit Exit 1 — unabhaengig vom Test-Tor. `_check_test_gate` benutzt
    sie weiter fuer seinen Warntext, damit der Grund an beiden Stellen
    derselbe ist.

    **Fassung 9 (Gegencheck-Runde 8): die Erwartung kommt von AUSSEN.** R8 zeigte
    `python_functions = check_*` in einer pytest-Konfiguration: 1 von 3 Tests
    gesammelt, Exit 0, gezaehlt 1 — und 1 ist groesser als 0, also gruen. Das
    war der VIERTE Fund derselben Bauart (`--version` · `--collect-only` · `-k`
    · `python_functions`), diesmal in der Reparatur selbst: Fassung 8 hatte
    `PYTEST_ADDOPTS` und `addopts` abgeklemmt und sich „Wurzel-Fix" genannt —
    `addopts` ist aber nur EINER von mehreren Konfigurations-Schluesseln, die den
    Umfang verkleinern.

    **Warum nicht die naechste Neutralisierung**, sondern eine Erwartung:
    die Liste der Schluessel ist unbegrenzt (`python_files`, `python_classes`,
    `testpaths`, `norecursedirs`, `collect_ignore`, Plugins ueber Entry-Points,
    `PYTEST_PLUGINS`, …) — und Wegnehmen ist hier nachweislich schaedlich: DIESES
    Repo braucht `norecursedirs` in `pytest.ini`, sonst bricht die Sammlung ueber
    archivierte lose Standalone-Skripte (137 Stueck) mit `INTERNALERROR: SystemExit` ab. Eine
    Erwartung, die der geprueste Baum nicht beeinflussen kann, schliesst dagegen
    die ganze Familie auf einmal: egal WELCHER Mechanismus den Lauf verkleinert,
    die Zahl faellt darunter.

    **Wert + Quelle + Konsequenz (P0 „keine stillen Limits"):**
    * **Wert:** `erwartete_tests` = MINDEST-Zahl ausgefuehrter Testfaelle, nicht
      die exakte (Tests kommen dazu; exakte Gleichheit braeche bei jedem Zuwachs).
    * **Quelle:** der AUFRUFER (`--erwartete-tests`). Ausdruecklich **nicht** aus
      dem getesteten Baum abgeleitet — eine Erwartung, die derselbe Baum stellt,
      der geprueft wird, beweist nichts.
    * **Konsequenz:** fehlt sie bei scharfem Tor, **blockt der Lauf**. Das ist
      fail-closed und dieselbe Linie wie beim fehlenden Ablage-Ordner oder
      Test-Pfad: ohne die Angabe ist die Frage „lief der vorgesehene Umfang?"
      nicht entscheidbar, und nicht entscheidbar heisst hier nie gruen.

    **SYS-FREMD-REPARATUR-01 W1 E3 (Plan B):** `test_beleg_art == "exit-code"`
    (der Knoten fuhr den Projekt-Befehl aus `ks-projekt.json`, kein pytest)
    → `None`. Der Exit-Code selbst ist der Beleg; die Pruefung des Exit-Codes
    liegt bei den Aufrufern (Autor von `SYS-GRAPH-STUFE1 E2`): `_check_test_gate`
    meldet ROT, `_abschluss_bereit` verlangt Exit 0, die Exit-Auswertung in
    `main()` haelt Teil und Lauf ohne Landung. `_test_node_projekt()` erhebt
    inzwischen auch `test_gelaufen_anzahl` und weist 0 oder unbekannte Zahlen
    bereits dort ab (#3236 E7); dieser Zweig liest die Zahl weiterhin nicht
    und prueft keine vom Aufrufer vorgegebene Mindest-Zahl.

    Tor aus -> `None`, `test_gelaufen_anzahl` wurde gar nicht erhoben.
    """
    if state.get("test_beleg_art") == "exit-code":
        return None
    if not state.get("uebernahme_tor_scharf"):
        return None
    anzahl = state.get("test_gelaufen_anzahl")
    if not isinstance(anzahl, int) or isinstance(anzahl, bool) or anzahl < 0:
        return ("KEIN BELEG: der angeforderte Testbericht fehlt oder ist "
                "unlesbar — dass ueberhaupt Tests liefen, ist nicht belegt "
                "(fail-closed)")
    uebersprungen = state.get("test_uebersprungen_anzahl")
    skip_zusatz = ""
    if isinstance(uebersprungen, int) and not isinstance(uebersprungen, bool) \
            and uebersprungen > 0:
        skip_zusatz = (" (%d Testfaelle wurden UEBERSPRUNGEN — sie zaehlen "
                       "nicht als ausgefuehrt; pruefe `skipif`-Bedingungen und "
                       "Umgebungs-Schalter)" % uebersprungen)

    if anzahl == 0:
        return ("LEER: pytest endete mit 0, hat aber KEINEN Testfall "
                "ausgefuehrt%s — ein gruener Befund auf ungepruefte "
                "Aenderungen" % (skip_zusatz or
                                 " (z. B. `--collect-only` aus PYTEST_ADDOPTS "
                                 "oder aus einer pytest-Konfiguration)"))

    fehlt = e4_erwartung_unbrauchbar(state.get("erwartete_tests"))
    if fehlt:
        return fehlt
    erwartet = state["erwartete_tests"]
    if anzahl < erwartet:
        return ("UNTERDECKT: %d Testfaelle ausgefuehrt, erwartet waren "
                "mindestens %d%s. Der Lauf wurde verkleinert — durch eine "
                "pytest-Konfiguration, ein Plugin, eine Auswahl-Option oder "
                "uebersprungene Tests. Ein gruener Befund haette fuer "
                "ungeprueften Code gegolten. Abhilfe: Ursache suchen, ODER die "
                "Erwartung bewusst senken (--erwartete-tests) — nie "
                "stillschweigend." % (anzahl, erwartet, skip_zusatz))
    return None


def e4_erwartung_unbrauchbar(erwartet) -> Optional[str]:
    """None = brauchbare Mindest-Erwartung. Sonst der Grund im Klartext.

    Eigene Funktion (Gegencheck-Runde 9, B-Folgepunkt): dieselbe Pruefung wird
    an ZWEI Stellen gebraucht — am Ende beim Beleg, und **vor** `run()`, damit
    ein von vornherein ungueltiger Aufruf nicht erst einen vollen Bau-, Test-
    und Pruef-Lauf mit Schreibwirkung kostet, bevor er abgelehnt wird.
    """
    if not isinstance(erwartet, int) or isinstance(erwartet, bool) or erwartet < 1:
        return ("KEINE ERWARTUNG: `--erwartete-tests` fehlt oder ist keine "
                "positive ganze Zahl (%r). Ohne sie belegt das Tor nur, DASS "
                "getestet wurde, nicht dass der vorgesehene UMFANG lief — eine "
                "pytest-Konfiguration (`python_functions`, `python_files`, ein "
                "Plugin) kann die Sammlung auf einen einzigen Test verkleinern, "
                "und der Lauf endet trotzdem mit 0. Fail-closed blockiert."
                % (erwartet,))
    return None


def _uebernahme_erwartung_blockt(state, erwartete) -> Optional[str]:
    """None = brauchbare Vorab-Lage. Sonst der Block-Grund im Klartext.

    Vorab-Pruefung des Uebernahme-Tors (SYS-GRAPH-STUFE2 E4 Fassung 10,
    Gegencheck-Runde 9, B-Folgepunkt; `main()` ruft sie vor `run()`).

    **SYS-FREMD-REPARATUR-01 W1 E3 (Plan B):** liegt im Arbeits-Baum die
    Projekt-Datei `ks-projekt.json`, faehrt `test_node` den Projekt-Befehl mit
    `test_beleg_art="exit-code"` — eine Mindestzahl ohne Zaehlbericht waere
    dort nicht auswertbar; die Vorab-Pflicht `--erwartete-tests` entfaellt.
    Ist die Frage (workspace_root ausdruecklich leer) nicht entscheidbar,
    bleibt die Pflicht — fail-closed.
    """
    try:
        fremd_datei = _fremd_projekt_datei(arbeits_wurzel(state))
    except WurzelAngabeFehler:
        fremd_datei = False
    if fremd_datei:
        return None
    return e4_erwartung_unbrauchbar(erwartete)


def _check_test_gate(
    state: "GraphState", *, repo_root: Optional[Path] = None
) -> tuple[bool, str]:
    """Reine Bewertungsfunktion (analog im Stil zu `_nachgezogen_gate` in
    welle_merge.py: fail-closed, klare Text-Begruendung) — aber ohne CLI-
    Kommando/Set-D-Notice-Mechanismus, das ist NICHT Scope dieser Welle.

    Liefert (True, "") wenn test_returncode == 0 UND der gestempelte
    test_commit_sha noch dem aktuellen HEAD entspricht. Sonst (False, grund).

    WICHTIG: Diese Welle (W-GRAPH-4) nutzt das Ergebnis NUR als Warnzeile
    (siehe Scope-Docstring Punkt d) — kein Hard-Block. Das scharfe
    Blockieren kommt erst spaeter."""
    gruende = []

    returncode = state.get("test_returncode")
    if returncode != 0:
        gruende.append(f"ROT: pytest returncode={returncode}")

    beleg_grund = e4_testbeleg_fehlt(state)
    if beleg_grund:
        gruende.append(beleg_grund)

    stamped_sha = state.get("test_commit_sha")
    # S1-2 (Audit-Befund 2, angenommen): `test_node` stempelt den
    # ARBEITS-Baum. Wer hier gegen die Steuer-Wurzel vergleicht, prueft
    # die Frische am falschen Repository — ein Arbeits-Baum, der nach dem
    # Test weiterwandert, bliebe faelschlich gruen.
    current_sha = _current_head_sha(repo_root or arbeits_wurzel(state))
    if stamped_sha != current_sha:
        gruende.append(
            f"STALE: Testlauf war auf Commit {stamped_sha}, aktueller Stand "
            f"ist {current_sha} — Testergebnis zaehlt nicht mehr fuer "
            f"diesen Code-Stand"
        )

    if gruende:
        return False, " | ".join(gruende)
    return True, ""


# --------------------------------------------------------------------------- #
# W-GRAPH-5 — Eskalations-Knoten, Abbruch-Knoten, bedingte Kanten
# --------------------------------------------------------------------------- #
def _eskalation_an(state: GraphState) -> bool:
    """Reissleine-Auswertung fuer DIESEN Lauf.

    Fehlt das Feld ganz (Alt-Aufrufer, der den State ohne die W-GRAPH-5-Felder
    baut), gilt die Eskalation als ABGESCHALTET. Das ist bewusst der
    konservative Weg: der heutige gerade Ablauf, kein ungewolltes Kreisen.
    """
    return bool(state.get("eskalation_aktiv"))


def eskalation_node(state: GraphState) -> dict:
    """Die EINZIGE Stelle, die Zaehler, Stufe und Overrides fortschreibt.

    Die Routen-Funktionen bleiben dadurch seiteneffektfrei (LangGraph erwartet
    dort einen reinen Namen). Der Knoten selbst entscheidet nichts — er ruft
    `eskalation.entscheide()` und verbucht deren Ergebnis.
    """
    if not _eskalation_an(state):
        # Abgeschaltet: kein Git-Aufruf, keine Entscheidung, kein Zaehler —
        # der Ablauf ist exakt die heutige gerade Kette.
        return {"naechstes_ziel": "ende"}

    _require_test_welle(state["welle_id"], state)

    # `_check_test_gate` braucht `git rev-parse HEAD` (Subprozess). Es hier zu
    # rechnen haelt `eskalation.py` subprozessfrei und damit voll testbar.
    gate_ok, _gate_grund = _check_test_gate(state)
    arbeits_state = dict(state)
    arbeits_state["test_gate_ok"] = gate_ok

    quelle = state.get("letzte_quelle") or "pruefung"
    policy = eskalation.lade_policy()
    ent = eskalation.entscheide(
        arbeits_state, state.get("pruefen_report"), quelle, policy
    )

    ohne_quittung_satz = ""
    if (ent.situation != eskalation.Situation.BAU_MELDUNG
            and eskalation.bau_ergebnis_vorhanden(arbeits_state)):
        if eskalation.bau_ergebnis_trotz_stille(arbeits_state):
            ohne_quittung_satz = ("Bau-Exit 1 (Abbruch still), Ergebnis dieser Runde "
                                  "vorhanden (Commit) — nicht als Bau-Fehler gewertet.")
        elif arbeits_state.get("bau_meldung"):
            ohne_quittung_satz = (
                "Bau-Exit 3 mit Bauer-Meldung, Ergebnis dieser Runde vorhanden "
                "(Commit) — Test und Audit entscheiden. Bauer-Meldung (wörtlich): %s"
                % arbeits_state["bau_meldung"])
        else:
            ohne_quittung_satz = ("Bau-Exit 3 ohne Quittung, Ergebnis dieser Runde "
                                  "vorhanden (Commit) — nicht als Infra-Panne gewertet.")
        sys.stderr.write("[ESKALATION] %s\n" % ohne_quittung_satz)

    log_eintrag = {
        "zeit": datetime.now(timezone.utc).isoformat(),
        "quelle": quelle,
        "situation": ent.situation.value,
        "ziel": ent.ziel,
        "achse": ent.achse,
        "slot": ent.slot,
        "stufe": ent.neue_stufe,
        "fingerprint": ent.fingerprint,
        "abbruch": ent.abbruch,
        "nicht_pruefbar": ent.nicht_pruefbar,
        "kontingent_bis": ent.kontingent_bis,
        "grund": ent.grund + (" " + ohne_quittung_satz if ohne_quittung_satz else ""),
        "pruef_urteil_arten": eskalation.pruef_urteile(
            state.get("pruefen_report") if quelle == "pruefung" else None, []
        )["urteil_arten"],
    }

    if ent.situation is eskalation.Situation.PRUEF_NO_GO:
        log_eintrag["e2_report_fp"] = hashlib.sha256(
            json.dumps(state.get("pruefen_report"), sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()

    updates: dict = {
        "test_gate_ok": gate_ok,
        "stufe": ent.neue_stufe,
        "naechstes_ziel": ent.ziel,
        "eskalation_log": list(state.get("eskalation_log") or []) + [log_eintrag],
    }

    if ent.ruecksetzen:
        # A1.8 — Rueckstufung nach Erfolg: Historie leer, alle Overrides weg.
        updates.update({
            "fingerprint_historie": [],
            "pruefer_override": [],
            "pruefer_paar_fest": [],  # 77-t1308: Erfolg gibt das Paar frei.
            "pruefer_paar_bauer": None,
            # W7/S7.1: der Vermerk gehoert zur Override-Familie und wird mit
            # ihr geleert. Bliebe er stehen, meldete der naechste Befund einen
            # Wechsel, der fuer diesen Lauf gar nicht mehr gilt.
            "wechsel_vermerk": [],
            "effort_override": [],
            "bau_modell_override": None,
            "bau_cli_override": None,
            "bau_grund_override": None,
            # W-KONT-GRAPH-S2-BAU-1: der anstehende Bau-Wechsel gehoert zur
            # Override-Familie und wird mit ihr geleert.
            "bau_wechsel_ausschluss": None,
            "audit_nogo_runden": 0,
        })
        if quelle == "pruefung":
            # Historie fuer die Telemetrie erhalten; erst beim Neustart nicht erben.
            updates["einwaende_entschieden"] = True
        return updates

    if ent.abbruch:
        updates["abbruch_grund"] = ent.grund
        return updates

    # SYS-GRAPH-PFLEGE-01 E2: ein Ruecksprung auf eine Station VOR dem Teil
    # (typisch: Audit-NO-GO will zum Bau, der Teil begann bei test/pruefung)
    # verliesse den gewaehlten Teil. Benanntes Ende ueber den vorhandenen
    # `abbruch_node`-Weg, kein Bau-Modell, keine neue Kante.
    ziel_station = _ESKALATION_ZIEL_STATION.get(ent.ziel)
    teil = state.get("teil")
    if (teil and ziel_station
            and not _teile.station_lief(teil, ziel_station)
            and _teile.STATIONEN.index(ziel_station)
            < _teile.STATIONEN.index(teil["von"])):
        updates["abbruch_grund"] = (
            "%s liegt außerhalb des Teils (von %s bis %s) — die Eskalation "
            "will dorthin zurück (%s). Neuer Lauf mit passendem --von."
            % ("Bau" if ziel_station == "bau" else "Station %s" % ziel_station,
               teil["von"], teil["bis"], ent.grund))
        return updates

    # Zaehler fortschreiben (vier getrennte Toepfe, A1.7; "kontingent" kam mit
    # W-KONT-GRAPH-S2-BAU-1 dazu: ein leeres Konto belastet den Infra-Topf
    # nicht. Seit W-KONT-BAUSCHLEIFE-1 (Ruecknahme von Entscheidung 6 A, Hans
    # 2026-10-06) ist der Zaehler reine ANZEIGE — leere Konten zaehlen NICHT
    # gegen max_versuche_gesamt; das Ende kommt aus dem endlichen Konto-Pool
    # des Werkzeugs (BAU_KEIN_MODELL)).
    if ent.zaehler == "inhalt":
        updates["versuche_inhalt"] = int(state.get("versuche_inhalt") or 0) + 1
    elif ent.zaehler == "infra":
        updates["versuche_infra"] = int(state.get("versuche_infra") or 0) + 1
    elif ent.zaehler == "stale":
        updates["versuche_stale"] = int(state.get("versuche_stale") or 0) + 1
    elif ent.zaehler == "kontingent":
        updates["versuche_kontingent"] = (
            int(state.get("versuche_kontingent") or 0) + 1)
    # Audit-Runde: nur ein belegtes Audit-NO-GO, das zu einem weiteren Bau fuehrt.
    # Die Situation steht in der Entscheidung — kein neues Feld in `Entscheidung`.
    if ent.situation is eskalation.Situation.PRUEF_NO_GO:
        # Nur fehlendes Feld (Alt-Zustand) = 0; ungueltiger Wert wirft laut.
        updates["audit_nogo_runden"] = int(state.get("audit_nogo_runden", 0)) + 1

    historie = list(state.get("fingerprint_historie") or [])
    if ent.fingerprint:
        historie.append(ent.fingerprint)
    updates["fingerprint_historie"] = historie

    if ent.pruefer_override:
        # AUDIT-BLOCKER W7-R7 (openai/gpt-5.6-sol, Runde 5, angenommen — meine
        # Zurueckweisung aus Runde 4 war nicht haltbar).
        #
        # Vorher wurde die Liste KOMPLETT ersetzt. Sie traegt aber laut ihrer
        # eigenen Beschreibung "die AKTUELLE Besetzung", und das hielt sie
        # nicht: sie trug nur die LETZTE Aenderung. Folge — Stufe 1 setzt
        # Slot 0 auf B, Stufe 2 setzt Slot 1: der Eintrag fuer Slot 0 faellt
        # weg, `pruefen_node` reicht ihn nicht mehr durch, und Slot 0 wird bei
        # der naechsten Ziehung still neu besetzt. Ein echter Pruefer-Wechsel
        # ohne jeden Vermerk — genau die Luecke, die W7 schliessen soll.
        #
        # Ich hatte das in Runde 4 als "Steuerung, nicht Bericht" abgewiesen.
        # Der Einwand aus Runde 5 zeigt den Weg konkret: der Steuerungsdefekt
        # ERZEUGT die Berichtsluecke. Deshalb wird je Slot zusammengefuehrt.
        je_slot = {int(i): (int(i), c, m)
                   for i, c, m in (state.get("pruefer_override") or [])}
        je_slot.update({int(i): (int(i), c, m) for i, c, m in ent.pruefer_override})
        updates["pruefer_override"] = [je_slot[k] for k in sorted(je_slot)]
        # W4'-Nachzug 2 (Audit gpt-5.6-sol-fast): die Zusammenfuehrung oben
        # bleibt UNBEDINGT — auch ein reiner Effort-Pin (H1, achse="effort")
        # muss durchgereicht werden, sonst zieht _fuelle_paar neu. Aber nur
        # ein echter Modellwechsel darf den Zaehler erhoehen: H1 pinnt bei
        # einer Denkstufen-Wiederholung beide Pruefer-Slots per
        # pruefer_override fest, und die bedingungslose Erhoehung (Annahme
        # aus W7-R7: override kommt nur bei echtem Wechsel) risse sonst
        # spaeter faelschlich max_modell_wechsel.
        if ent.achse == "modell":
            updates["modell_wechsel"] = int(state.get("modell_wechsel") or 0) + 1
    if ent.wechsel_vermerk:
        # W7/S7.1 — ANHAENGEN, NICHT ERSETZEN: `pruefer_override` traegt immer
        # nur die AKTUELLE Besetzung (deshalb ersetzt es), der Vermerk ist die
        # Chronik. Ein Ersetzen loeschte den ersten Wechsel, sobald ein zweiter
        # kommt — genau der Fehler, den W5-Audit R5 an der Rotation gefunden hat.
        updates["wechsel_vermerk"] = (list(state.get("wechsel_vermerk") or [])
                                      + [ent.wechsel_vermerk])
    if (ent.situation is eskalation.Situation.PRUEF_NO_GO
            and ent.ziel == "bauen"):
        # SYS-GRAPH-PFLEGE-01 E2: ein belegtes Audit-NO-GO geht nicht mehr
        # selbsttaetig zum Bauer, sondern zum Antwort-Halt (Router-Urteil).
        # Hier steht nur der Anlass; die Entscheidung (Stufe, Zaehler,
        # Overrides) ist schon getroffen und gilt bei `bindet` unveraendert.
        updates["audit_halt_anlass"] = AUDIT_HALT_ANLASS
        updates["audit_nogo_wortlaut"] = _audit_nogo_wortlaut(
            state.get("pruefen_report"))
        updates["audit_halt_weg"] = None
    if ent.effort_override:
        updates["effort_override"] = list(ent.effort_override)
    if ent.achse == "modell" and ent.pruefer_override:
        # Eine Denkstufe gehoert zum bisherigen Modell, nicht zum Slot.
        vorher = dict(enumerate(eskalation._pairing_slots(state)))
        vorher.update({int(i): (c, m)
                       for i, c, m in (state.get("pruefer_override") or [])})
        gewechselt = {int(i) for i, c, m in ent.pruefer_override
                     if vorher.get(int(i)) != (c, m)}
        updates["effort_override"] = [
            (i, wert) for i, wert in updates.get(
                "effort_override", state.get("effort_override") or [])
            if int(i) not in gewechselt]
    if ent.achse == "modell" and ent.slot == "bauer":
        # W-KONT-GRAPH-S2-BAU-1: die Wahl des Ersatz-Bauers liegt beim
        # Normalbetrieb (build.py --modellwahl bauer). Der Graph vermerkt nur
        # den ANSTEHENDEN Wechsel: die Art (Modell-Ausfall oder leeres Konto,
        # aus eskalation.bau_ausschluss_art) und GENAU das gerade ausgefallene
        # Bau-Paar (das aktuelle Override, sonst das Start-Paar; keine
        # wachsende Liste). build_node verbraucht den Vermerk und setzt
        # bau_cli_override/bau_modell_override auf das gezogene Paar aus dem
        # Wahl-Bericht.
        bau_cli, bau_modell, _ = wirksames_bau_paar(state)
        updates["bau_wechsel_ausschluss"] = {
            "art": ent.bau_ausschluss_art,
            "cli": bau_cli,
            "model": bau_modell,
        }
        # SYS-GRAPH-PFLEGE-01 E11: `modell_wechsel` steigt NICHT mehr hier
        # (vor der Wahl), sondern in build_node nach dem gelesenen Wahl-Bericht
        # und nur bei echtem Wechsel. Art "konto" zaehlt weiterhin nicht (sonst
        # wuerden Kontingent-Wechsel den Inhalts-Wechsel an max_modell_wechsel
        # scheitern lassen).
        if ent.situation is eskalation.Situation.BAU_ENVELOPE:
            sys.stderr.write("[ESKALATION] %s\n" % ent.grund)
    if (ent.situation is eskalation.Situation.PRUEF_UNPARSBAR
            and ent.achse == "keine"):
        # SYS-GRAPH-PFLEGE-02 E1: Wiederholung ohne Denkstufe nie still.
        sys.stderr.write("[ESKALATION] %s\n" % ent.grund)

    return updates


def _fremd_reihe(state, wurzel) -> bool:
    """True, wenn die Uebergabe nicht im Werkstueck liegt (Fremd-Reihe, `ticket_sitzung._fremd_orte`).
    Nur bei ausdruecklichem `workspace_root` ausserhalb der Steuer-Wurzel eine Marken-Abfrage am
    Ticket; nicht entscheidbar gilt als Fremd (nichts schreiben, laut melden)."""
    if not state.get("workspace_root"):
        return False
    if os.path.normcase(os.path.abspath(wurzel)) == os.path.normcase(os.path.abspath(str(REPO_ROOT))):
        return False
    nr, _grund = ticket_nr_aus_ordner(wurzel)
    if nr is None:
        return False
    try:
        import ticket_sitzung  # noqa: E402  (nur lesend)
        return ticket_sitzung._ticket_projekt(nr) is not None
    except (Exception, SystemExit) as exc:
        sys.stderr.write("[UEBERGABE] Fremd-Reihe nicht entscheidbar (%s: %s).\n"
                         % (type(exc).__name__, exc))
        return True


def _audit_lief(state) -> bool:
    """True, wenn im Lauf wirklich ein Audit gelaufen ist (aus dem Zustand abgeleitet)."""
    return bool(state.get("pruefen_report") or state.get("audit_nogos")
                or state.get("pruefen_verdict"))


def _uebergabe_schreiben(state, audit_gelaufen=None) -> None:
    """E5 (#2224): die mechanisch bekannten Angaben in `Uebergabe.md` eintragen (nur anhaengen).
    Jeder Fehler und jede Auslassung steht laut im Log; Exit-Codes und Ablauf bleiben unveraendert."""
    try:
        welle = str(state.get("welle_id") or "")
        if not re.fullmatch(r"ticket-\d+", welle):
            # Schreib-Sperre an der Wurzel: nur ein echter Ticket-Lauf (Kennung `ticket-<nr>`)
            # schreibt `Uebergabe.md`; Test-Wellen und alles Uebrige lassen den Worktree unberuehrt.
            sys.stderr.write("[UEBERGABE] Uebergabe nicht geschrieben: kein Ticket-Lauf (Kennung %r).\n"
                             % welle)
            return
        if state.get("uebergabe_lauf") is False:
            # Nur der Starter schaltet das Schreiben ausdruecklich ein (`--uebergabe-schreiben`);
            # `main` setzt das Feld bei jedem Aufruf und damit ohne die Angabe ausdruecklich auf
            # False. Ein Zustand ohne das Feld ist ein direkter Knoten-Aufruf (Handweg/Tests) und
            # verhaelt sich wie vor der Sperre; `run()` legt das Feld fuer jeden echten Lauf fest.
            sys.stderr.write("[UEBERGABE] Uebergabe nicht geschrieben: Schreiben nicht "
                             "eingeschaltet (kein Start ueber den Starter).\n")
            return
        wurzel_roh = arbeits_wurzel(state)
        wurzel = os.path.abspath(wurzel_roh)
        # Der Ordner gehoert zur Nummer: dieselbe Ableitung wie im Starter (Zweig `ticket/<nr>-...`).
        nr_ordner, grund_ordner = ticket_nr_aus_ordner(wurzel)
        if nr_ordner is None or "ticket-%s" % nr_ordner != welle:
            sys.stderr.write("[UEBERGABE] Uebergabe nicht geschrieben: Arbeits-Wurzel %s gehoert nicht "
                             "zu %s (%s).\n" % (wurzel, welle,
                                                grund_ordner or "Ticket-Nr. %s" % nr_ordner))
            return
        if _fremd_reihe(state, wurzel):
            sys.stderr.write("[UEBERGABE] Uebergabe nicht geschrieben: Fremd-Reihe.\n")
            return
        if audit_gelaufen is None:
            audit_gelaufen = _audit_lief(state)
        lauf_id, log_pfad = _pruef_zeilen.lauf_aus_stdout(sys.stdout)
        neu = _uebergabe_graph.schreibe_uebergabe(state, wurzel, lauf_id=lauf_id, log_pfad=log_pfad,
                                                 audit_gelaufen=audit_gelaufen)
        sys.stderr.write("[UEBERGABE] Uebergabe.md: %d Zeile(n) eingetragen.\n" % len(neu))
    except Exception as exc:  # Systemgrenze: laut melden, nie den Lauf aendern
        sys.stderr.write("[UEBERGABE] Uebergabe nicht geschrieben (%s): %s\n"
                         % (type(exc).__name__, exc))


def _antwort_halt_mit_uebergabe(state):
    """Knoten-Huelle: vor dem Halt die Uebergabe schreiben, dann den Halt-Knoten rufen.
    Ausserhalb des Knotenkoerpers, weil vor dem Halte-Aufruf nichts mit Seiteneffekt stehen darf."""
    # Auch ein Halt vor dem Audit schreibt (Modelle der gelaufenen Rollen, Fuellstand-Marke);
    # der NO-GO-Abschnitt bekommt `keine no-go` erst nach einem Audit.
    _uebergabe_schreiben(state)
    return antwort_halt_node(state)


def abbruch_node(state: GraphState) -> dict:
    """Terminales Ende — OHNE Pause. Der Grund geht laut nach stderr, dann END.

    Kein Unterbrechungs-/Warte-Aufruf von LangGraph, kein Warten auf eine
    Eingabe (Konzept-Grenze §F Z.74): Menschen-Entscheide laufen nicht im
    laufenden Ablauf.

    W-GRAPH-ABSCHLUSS-KNOTEN-1: der Eintrag auf dem Board entfaellt. Der
    Substanz-Text steht laut auf stderr (im Lauf-Log), `abbruch_grund` bleibt
    gesetzt und `main()` endet mit Fehler-Exit. Eine Ticket-Welle bekommt dazu
    die Spur am Ticket (`_halt_spur_schreiben`); `TEST-`-Wellen nur stderr.
    """
    _require_test_welle(state["welle_id"], state)
    _uebergabe_schreiben(state)

    grund = state.get("abbruch_grund") or (
        "Abbruch-Weg ohne gesetzten Grund — das darf nicht vorkommen "
        "(fail-closed gemeldet statt still)."
    )
    letzter = (state.get("eskalation_log") or [{}])[-1]
    urteilsbilanz = eskalation.pruef_urteile(
        state.get("pruefen_report"), state.get("eskalation_log"), aktuell_im_log=True)
    urteilstext = eskalation.pruef_urteile_text(urteilsbilanz)
    # W-KONT-GRAPH-B1-SECRET-1: der Geheimnis-Riegel des Baus ist terminal,
    # keine gerissene Obergrenze — der pauschale Wiederhol-Text waere dort
    # sachlich falsch. Vergleich ueber den Enum-WERT, kein frei getippter Name.
    # W-KONT-GRAPH-S2-BAU-1: dieselbe Logik fuer die zwei NEUEN terminalen
    # Lagen BAU_KEIN_MODELL und PRUEF_INFRA_LIMIT — auch dort ist der
    # Obergrenzen-Text sachlich falsch (kein Wiederholen, keine gerissene
    # Grenze; ein Mensch entscheidet).
    if state.get("pruef_bericht_fehlt"):
        einstieg = "Bau-Bericht fehlt — kein Pruefer gestartet."
        deutung = ("Was das heisst: Der Diff enthaelt neue oder geaenderte Tests, "
                   "aber keinen auffindbaren Bau-Bericht. Die Pruefung hat nicht "
                   "stattgefunden; der Lauf wiederholt sie nicht.")
    elif letzter.get("situation") == eskalation.Situation.BAU_MELDUNG.value:
        einstieg = "Bauer-Meldung — kein weiterer Bau-Lauf."
        deutung = ("Was das heisst: Der Bauer hat regelgerecht gemeldet. "
                   "Seine Meldung ist terminal, keine gerissene Obergrenze; "
                   "hier entscheidet ein Mensch, nicht der laufende Ablauf.")
    elif letzter.get("situation") == eskalation.Situation.BAU_SECRET.value:
        einstieg = "Geheimnis-Riegel beim Bau — kein weiterer Bau-Lauf."
        deutung = (
            "Was das heisst: Der Bau-Lauf endete am Geheimnis-Riegel von "
            "build.py (Exit 4). Ein weiterer Bau-Lauf waere ein zweiter "
            "Versuch, an Geheimnisse zu kommen — hier entscheidet ein Mensch, "
            "nicht der laufende Ablauf.")
    elif (letzter.get("nicht_pruefbar") == "kontingent"
          and letzter.get("situation") != eskalation.Situation.BAU_KEIN_MODELL.value):
        einstieg = "Pruefer-Ersatz nicht pruefbar — Kontingent leer."
        deutung = (
            "Was das heisst: Alle passenden Ersatz-Konten sind leer; "
            "frueheste Rueckkehr %s. Werkzeug-Ausfall ohne Ausweg, kein GO "
            "und keine erreichte Eskalations-Obergrenze."
            % (letzter.get("kontingent_bis") or "unbekannt"))
    elif letzter.get("situation") == eskalation.Situation.BAU_KEIN_MODELL.value:
        einstieg = "Kein Bau-Modell frei — nichts gebaut, kein Modell-Lauf."
        deutung = (
            "Was das heisst: Der Normalbetrieb (build.py --modellwahl bauer) "
            "fand kein freies, fuer den Bau freigegebenes Modell (Pool leer, "
            "nichts freigegeben oder alle geeigneten Konten gesperrt) und hat "
            "bewusst kein Modell gestartet. Das ist ausdruecklich kein "
            "Kontingent und kein inhaltlicher Baufehler — hier entscheidet "
            "ein Mensch, nicht der laufende Ablauf.")
        if state.get("bau_kontingent_bis"):
            deutung = (
                "Was das heisst: Kein Bau-Modell frei; Kontingent: " +
                eskalation.kontingent_rueckkehr_text(
                    state["bau_kontingent_bis"],
                    state.get("bau_kontingent_frueher_moeglich", False)) +
                " Kein Modell gestartet, kein inhaltlicher Baufehler — hier "
                "entscheidet ein Mensch, nicht der laufende Ablauf.")
    elif letzter.get("situation") == eskalation.Situation.PRUEF_INFRA_LIMIT.value:
        einstieg = "Pruef-Konto leer — das Pruef-Werkzeug hat keinen Ersatz mehr."
        deutung = (
            "Was das heisst: Das Pruef-Werkzeug hat seine innere Ersatz-Kette "
            "beendet und keinen Ersatz mehr gestellt. Das ist kein NO-GO und "
            "kein Inhalts-Fehler — hier entscheidet ein Mensch, nicht der "
            "laufende Ablauf.")
        if urteilsbilanz["hat_urteil"]:
            deutung = ("Was das heisst: Das Pruef-Werkzeug hat seine innere Ersatz-Kette "
                       "beendet und keinen Ersatz mehr gestellt. %s — hier entscheidet "
                       "ein Mensch, nicht der laufende Ablauf." % urteilstext)
    elif grund.startswith("Grenze max_audit_runden="):
        einstieg = "Audit-Runden-Grenze erreicht — Router entscheidet nach Gewicht (Halt 5)."
        # Die Zahl kommt aus dem Grund (Policy-Wert), nicht fest verdrahtet.
        _m = re.search(r"max_audit_runden=(\d+)", grund)
        _n = _m.group(1) if _m else "die erlaubten"
        deutung = (
            "Was das heisst: %s Ueberarbeitungs-Runden gegen begruendete "
            "Pruefer-Einwaende haben kein GO gebracht; der Graph bessert nicht weiter selbst nach. " % _n +
            "Der Router entscheidet nach Gewicht (Halt 5): aendert der Einwand ein Ziel oder loest er "
            "Nicht-Rueckholbares aus, geht er an Hans; sonst bessert der Router nach oder legt die "
            "Gegenposition in die Bilanz.")
    else:
        einstieg = "Eskalations-Obergrenze erreicht."
        deutung = (
            "Was das heisst: Das System hat den Fehlschlag mehrfach und mit "
            "wechselnder Strategie wiederholt und kommt nicht weiter — hier "
            "entscheidet ein Mensch, nicht der laufende Ablauf.")

    blocker = e3_einwand_zeilen(state.get("pruefen_report"))
    if len(blocker) > E3_EINWAND_ZEILEN_MAX:
        sys.stderr.write("[ESKALATION-ABBRUCH] Alle Einwaende:\n%s\n"
                         % "\n".join(blocker))
        einwand_text = (" | ".join(blocker[:E3_EINWAND_ZEILEN_MAX])
                        + " | … und %d weitere, siehe Log"
                        % (len(blocker) - E3_EINWAND_ZEILEN_MAX))
    elif blocker:
        einwand_text = " | ".join(blocker)
    elif (isinstance(state.get("pruefen_report"), dict)
          and state["pruefen_report"].get("parse_fehler")):
        einwand_text = E3_PARSE_FEHLER_TEXT
    elif not _hat_befund(state.get("pruefen_report")):
        einwand_text = E3_KEIN_BEFUND_TEXT
    else:
        einwand_text = E3_KEIN_EINWAND_TEXT
        _rep = state.get("pruefen_report")
        for f in (_rep.get("findings") if isinstance(_rep, dict) else None) or []:
            if isinstance(f, dict) and isinstance(f.get("raw_output"), str):
                sys.stderr.write("[ESKALATION-ABBRUCH] Rohtext %s / %s:\n%s\n"
                                 % (f.get("cli") or "?", f.get("model") or "?",
                                    f["raw_output"]))

    grund_label = ("Grund" if (state.get("pruef_bericht_fehlt")
                              or letzter.get("situation") == eskalation.Situation.BAU_MELDUNG.value)
                   else "Gerissene Grenze / Grund")
    lage_text = ("" if state.get("pruef_bericht_fehlt") else
                 "Situation: %s. Fingerabdruck: %s. "
                 % (letzter.get("situation", "?"), letzter.get("fingerprint", "?")))
    substanz = (
        "%s %s"
        "Stufenverlauf: %s. Zaehler: inhalt=%s infra=%s stale=%s "
        "kontingent=%s (Anzeige, zaehlt nicht gegen die Obergrenze), "
        "Modell-Wechsel=%s. %s: %s. "
        "%s Einwaende der Pruefer: %s"
        % (
            einstieg,
            lage_text,
            " -> ".join(str(e.get("stufe")) for e in (state.get("eskalation_log") or []))
            or "-",
            state.get("versuche_inhalt") or 0,
            state.get("versuche_infra") or 0,
            state.get("versuche_stale") or 0,
            state.get("versuche_kontingent") or 0,
            state.get("modell_wechsel") or 0,
            grund_label,
            grund,
            deutung,
            einwand_text,
        )
    )

    # Laut statt still: der volle Text steht im Lauf-Log; der Lauf endet mit
    # Fehler-Exit (main() wertet `abbruch_grund`).
    if urteilstext:
        substanz += "\n" + urteilstext
    sys.stderr.write("[ESKALATION-ABBRUCH] %s\n" % substanz)
    if not _ist_test_welle(state["welle_id"]):
        _halt_spur_schreiben(state, grund, substanz,
                             anlass=("Bau-Bericht fehlt" if state.get("pruef_bericht_fehlt")
                                     else _abbruch_anlass(
                                         letzter.get("situation"), grund,
                                         nicht_pruefbar=letzter.get("nicht_pruefbar"))))
    return {"abbruch_grund": grund}


#: SYS-GRAPH-PFLEGE-01 E6 (Ticket #2225): Halt-Anlass -> (Stopp-Grund-Nummer der
#: Halte-Liste in AGENTS.md | None, Wortlaut). Quelle: AGENTS.md P0 Halte-Liste:
#: Pruefer-Einwand nach den Runden und Werkzeug-Ausfall ohne Ausweg = (5),
#: Regel-/Skill-/Hook-Dateien im Diff = (4). Anlaesse ohne Nummer tragen den
#: Wortlaut, nie eine erfundene Nummer. Jeder neue Anlass traegt hier seinen
#: Eintrag; fehlt er, gilt `halt_stopp_grund`: unnummeriert, Anlass im Wortlaut.
HALT_ANLASS_TABELLE = {
    "pruefer_einwand_runden": ("5", "Pruefer-Einwand nach den Audit-Runden ohne Ausweg"),
    "werkzeug_ausfall": ("5", "Werkzeug-Ausfall ohne Ausweg"),
    "regel_dateien_diff": ("4", "Regel-/Skill-/Hook-Dateien im Zweig-Diff"),
    "geheimnis_riegel": (None, "Geheimnis-Riegel beim Bau"),
    "eskalation_obergrenze": (None, "Eskalations-Obergrenze erreicht"),
    # Wortlaute ohne runde Klammern: `halte_tafel._STOPP` endet an der ersten `)`.
    "landen_sonstiger_halt": (None, "landen: sonstiger Halt, Exit 3"),
    # Antwort-Halte, die der Router beantwortet (Runde 3): keine Nummer.
    "audit_router_urteil": (None, "Router-Urteil nach Audit-NO-GO offen"),
    "plan_gc_router_urteil": (None, "Plan-Gegencheck NO-GO mit Begruendungstext oder ohne Begruendung im Befund, Router-Urteil offen"),
    "treue_beweislast": (None, "Beweislast nach der Treue offen"),
    "beispiel_abnahme": (None, "Beispiel-Abnahme offen"),
    # Statischer Profil-Haltepunkt (`statisch_halt_vor`, Runde 7): geplante Pause, keine Nummer.
    "profil_haltepunkt": (None, "Profil-Haltepunkt vor dem Knoten, geplante Pause"),
}

#: Zeile, die der Graph ins Lauf-Log druckt und der Starter fuer die Lauf-Zeile
#: liest (graph_starter.py, `_LAUF_ZUSATZ`): `halt=<Nummer|Anlass>`, `lande_exit=<N>`.
LAUF_ZUSATZ_MARKE = "[LAUF-ZUSATZ]"


def halt_stopp_grund(anlass):
    """REINE Funktion: (nummer | None, wortlaut) zu einem Halt-Anlass aus
    `HALT_ANLASS_TABELLE`. Unbekannter Anlass: keine Nummer, der Anlass im
    Wortlaut (nur Klammern entfernt, damit `Stopp (<Anlass>)` lesbar bleibt)."""
    if anlass in HALT_ANLASS_TABELLE:
        return HALT_ANLASS_TABELLE[anlass]
    wortlaut = " ".join(re.sub(r"[()]", " ", str(anlass or "")).split())
    return None, wortlaut or "Graph-Halt ohne benannten Anlass"


def halt_stopp_marke(anlass) -> str:
    """Der Inhalt hinter `Stopp (` ... `)`: die Nummer oder der Anlass im Wortlaut."""
    nummer, wortlaut = halt_stopp_grund(anlass)
    return nummer or wortlaut


#: Situationen, in denen das Werkzeug (Bau-/Pruef-Modell, Konto, Anbieter) ohne
#: Ausweg ausfiel: Halte-Liste (5) „Werkzeug-Ausfall nach einer Wiederholung ohne
#: Ausweg“. Vollstaendig aus `eskalation.Situation`: PRUEF_INFRA_TIMEOUT/FEHLT/
#: LIMIT/SERVER/TRANSIENT/SONST/ROT_TOR, PRUEF_LEERLAUF, PRUEF_ANTWORT_ZU_LANG
#: (Pruefer-Antwort nicht auswertbar), TEST_INFRA, BAU_KONTINGENT, BAU_KEIN_MODELL,
#: BAU_WERKZEUG_AUSFALL (nativer Pi-Waechter ohne Urteil).
#: Bewusst NICHT hier: GRUEN, PRUEF_NO_GO(_UNBELEGT)/PRUEF_UNPARSBAR (Inhalt bzw.
#: Parser, kein Ausfall), TEST_ROT/TEST_STALE, BAU_FEHLER/BAU_ENVELOPE/
#: BAU_MELDUNG/NACHBAU_LEER (Inhalt des Baus), UNBEKANNT; BAU_SECRET/PRUEF_SECRET gehen an
#: den Geheimnis-Riegel.
_WERKZEUG_AUSFALL_SITUATIONEN = frozenset(
    getattr(eskalation.Situation, name).value for name in (
        "PRUEF_INFRA_TIMEOUT", "PRUEF_INFRA_FEHLT", "PRUEF_INFRA_LIMIT",
        "PRUEF_INFRA_SERVER", "PRUEF_LEERLAUF", "PRUEF_INFRA_TRANSIENT",
        "PRUEF_INFRA_SONST", "PRUEF_INFRA_ROT_TOR", "PRUEF_ANTWORT_ZU_LANG",
        "TEST_INFRA", "BAU_KONTINGENT", "BAU_KEIN_MODELL", "BAU_WERKZEUG_AUSFALL"))

#: Anfaenge des Grundes, an denen eine WIRKLICH gerissene Obergrenze der
#: Eskalation erkennbar ist (`eskalation.py`: „Grenze max_...“, „Obergrenze
#: max_stufen=...“; `run()`: „LangGraph-recursion_limit=...“).
_OBERGRENZE_GRUND_ANFAENGE = ("Grenze max_", "Obergrenze max_", "LangGraph-recursion_limit=")


def _abbruch_anlass(situation, grund, *, nicht_pruefbar=None) -> str:
    """Anlass des Eskalations-Abbruchs aus Situation (Enum-Wert) und Grund.

    Ein Grund, der keinem bekannten Anlass entspricht (z. B. „Bau liegt
    ausserhalb des Teils ...“), wird als Wortlaut zurueckgegeben: unnummeriert,
    nie mit dem Etikett einer Obergrenze, die nicht gerissen ist."""
    grund = str(grund or "")
    if situation in (eskalation.Situation.BAU_SECRET.value,
                     eskalation.Situation.PRUEF_SECRET.value):
        return "geheimnis_riegel"
    if nicht_pruefbar == "kontingent":
        return "werkzeug_ausfall"
    if grund.startswith(eskalation.VERTEILER_STOERUNG_ANFANG):
        return "werkzeug_ausfall"
    if "liegt außerhalb des Teils" in grund:
        return grund
    # Gerissener Infra-Deckel = Werkzeug-Ausfall ohne Ausweg (5), unabhaengig von
    # der Situation (auch BAU_ENVELOPE, PRUEF_NO_GO_UNBELEGT; eskalation zaehlt
    # beide als „infra“; Beleg tests/fixtures/zaehlung_tickets.json:1296).
    if grund.startswith("Grenze max_infra_versuche"):
        return "werkzeug_ausfall"
    if situation in _WERKZEUG_AUSFALL_SITUATIONEN:
        return "werkzeug_ausfall"
    if grund.startswith("Grenze max_audit_runden="):
        return "pruefer_einwand_runden"
    if grund.startswith(_OBERGRENZE_GRUND_ANFAENGE):
        return "eskalation_obergrenze"
    return grund or "Abbruch ohne benannten Grund"


def _lauf_zusatz_drucken(**felder) -> None:
    """Meldet dem Starter Halt-Nummer/-Anlass und Lande-Exit (Log-Marker)."""
    for name, wert in felder.items():
        sys.stderr.write("%s %s=%s\n" % (LAUF_ZUSATZ_MARKE, name, " ".join(str(wert).split())))


def _gh_mit_textdatei(gh, text: str, *args) -> str:
    """`gh ... --body-file <tmp>`; die Datei behaelt die Zeilenenden des Texts."""
    griff, pfad = tempfile.mkstemp(suffix=".md", prefix="graph_abbruch_")
    try:
        with os.fdopen(griff, "w", encoding="utf-8", newline="") as datei:
            datei.write(text)
        return gh(*args, "--body-file", pfad)
    finally:
        try:
            os.remove(pfad)
        except OSError:
            pass


def _halt_spur_schreiben(state, grund, substanz, anlass=None, abschnitt=True) -> None:
    """Ein Halt, ein Kommentar; der Ticket-Text bleibt unveraendert (W2 E4).

    `abschnitt=True` schreibt den benannten Grund `halt-<UTC-Stempel>` und
    prueft den gespeicherten Kommentar ueber den gemeinsamen Leser nach.
    Antwort-Halte (`abschnitt=False`) tragen bewusst keine Wartet-Zeile:
    sie duerfen die Wiederholung von `landen` nach der Antwort nicht sperren.
    Die Stopp-Zeile bleibt fuer `halte_tafel` und der Log-Marker fuer den
    Starter erhalten. Fehler werden laut gemeldet; die aufrufenden Halt-Wege
    enden weiterhin mit Fehler-Exit.
    """
    marke = halt_stopp_marke(anlass)
    _lauf_zusatz_drucken(halt=marke)
    try:
        import ticket_sitzung as ts  # noqa: E402  (nur Aufruf; Datei unveraendert)
        nr, nr_grund = ticket_nr_aus_ordner(arbeits_wurzel(state))
        if nr is None:
            raise ValueError(nr_grund)
        # Runde 8: die `Stopp (...)`-Zeile traegt nur Anlass und einen kurzen Satz
        # (`halte_tafel._halte_in` ordnet eine unnummerierte Stopp-Zeile per Stichwort
        # genau dieser Zeile zu; der Fragetext mit „graph_starter.py“/„Start-Angaben“
        # liefe sonst faelschlich auf den Schalter `start`). Der volle Text folgt ab
        # der naechsten Zeile.
        kurz = " ".join(str(grund).split())
        voll = " ".join(str(substanz).split())
        # Der Grund steht schon in der Kurz- bzw. Wartet-Zeile, auch wenn
        # abbruch_node ihn in seine ausfuehrliche Erklaerung eingebettet hat.
        rest = voll.replace(kurz, "").strip() if kurz else voll
        # Bei einem Warte-Halt steht der konkrete Grund einmal in der
        # benannten Zeile, damit auch `wieder` genau diesen Grund anzeigt.
        kommentar = "Stopp (%s): %s" % (marke, "Graph-Lauf angehalten." if abschnitt else kurz)
        if abschnitt:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
            kommentar += "\nWartet auf Hans: [halt-%s] %s" % (stamp, kurz)
        if rest:
            kommentar += "\n" + rest
        import absender_vormerkung
        kommentar = absender_vormerkung.mit_sitzungsmarke(kommentar)
        _gh_mit_textdatei(ts._gh, kommentar, "issue", "comment", nr)
        if abschnitt:
            kommentare = json.loads(ts._gh("issue", "view", nr, "--json", "comments"))["comments"]
            geschrieben = [k for k in kommentare if k["body"] == kommentar]
            if len(geschrieben) != 1 or not ts._wartet_fund("", geschrieben):
                raise ValueError("Nachpruefung am Ticket #%s nicht bestanden" % nr)
    except (SystemExit, Exception) as exc:  # noqa: BLE001 — der Abbruch geht immer weiter
        sys.stderr.write("[HALT-SPUR] ⛔ Halt-Spur fehlt: %s\n" % (exc,))


def _antwort_halt_spur(final_state, anlass, grund, substanz, abschnitt=False) -> None:
    """E6 (#2225, Runde 3): Spur eines Antwort-Halts von `main()` am Ticket.

    Immer der Marker `[LAUF-ZUSATZ] halt=...` (Lauf-Zeile), der Kommentar
    `Stopp (<Nummer|Anlass>): ...` nur fuer Ticket-Wellen; `TEST-`-Wellen
    schreiben nichts am Ticket. Ohne Abschnitt `## Wartet auf Hans`: der Router
    beantwortet diese Halte, eine Zeile dort sperrte danach `landen`."""
    if _ist_test_welle(final_state.get("welle_id")):
        _lauf_zusatz_drucken(halt=halt_stopp_marke(anlass))
        return
    _halt_spur_schreiben(final_state, grund, substanz, anlass=anlass, abschnitt=abschnitt)


#: Ziel-Name der Entscheidung -> Knoten-Name im Graphen.
_ZIEL_KNOTEN = {
    "bauen": "build_node",
    # SYS-GRAPH-STUFE2 E4, Gegencheck-Runde 4 (`gpt-5.6-sol`, Blocker 2):
    # Das Ziel "testen" (Situation TEST_STALE) zeigte direkt auf `test_node` und
    # ging damit AM Uebernahme-Tor VORBEI. Die Zusicherung des Tores galt dort
    # nur noch als "beim letzten Mal war es in Ordnung" — eine Aussage ueber die
    # Vergangenheit, nicht ueber diesen Test. Jetzt fuehrt auch der Re-Test
    # durchs Tor; `uebernahme_node` routet danach ohnehin auf `test_node`.
    # Abgeschaltetes Tor = Durchlauf, also derselbe Weg wie vorher, nur mit
    # einem Zwischenschritt. Kein Unterprozess, keine Kosten.
    "testen": "uebernahme_node",
    "pruefen": "pruefen_node",
}

#: Ziel-Name der Entscheidung -> Station der Tafel (`graph_teile`). "testen"
#: fuehrt ueber `uebernahme_node`, gemeint ist die Station `test`.
_ESKALATION_ZIEL_STATION = {"bauen": "bau", "testen": "test", "pruefen": "pruefung"}


def route_nach_test(state: GraphState) -> str:
    """Reine Routen-Funktion nach dem Test-Zweig — mutiert NICHTS.

    Liest nur, was `eskalation_node` bereits entschieden hat. "ende" bedeutet
    hier "kein Wiederhol-Sprung" -> der natuerliche Vorwaerts-Schritt ist die
    Pruefung (genau der heutige Ablauf).
    """
    if state.get("abbruch_grund"):
        return "abbruch_node"
    ziel = state.get("naechstes_ziel") or "ende"
    if ziel == "ende":
        return "pruefen_node"
    return _ZIEL_KNOTEN[ziel]


# --------------------------------------------------------------------------- #
# SYS-GRAPH-PFLEGE-01 E1 (Ticket #2220): der Regel-Halt (4) vor der Landung.
#
# Ein Pfad im Zweig-Diff `origin/main...HEAD`, der zur Regel-Pfadliste gehoert,
# haelt den Lauf VOR dem Abschluss als Halt (4) am EINEN Antwort-Halt
# (`antwort_halt_node`, Vertrag B2: kein zweiter Halt-Knoten). Weiter geht es
# nur mit Hans' ausdruecklichem Go im Wortlaut (`--regel-go`); ein Router-go
# oeffnet nicht. Rein lesend: der Diff wird nie geschrieben, nur gezeigt und
# geprueft; ein git-Fehler ist fail-closed (Halt mit Grund), nie still
# "keine Regeldatei".
# --------------------------------------------------------------------------- #

#: Quelle der Liste: Halte-Liste (4) ("Änderung am Kern oder an
#: Regeln/Skills/Hooks") und der Abschnitt "Claude Code" von AGENTS.md. Ein
#: Eintrag mit End-Slash ist ein Ordner-Praefix, sonst exakter Pfad-Treffer.
#: Zu eng = eine Regeldatei landet ungefragt; zu weit = unnötiger Halt; die
#: Vollstaendigkeit der Liste selbst bleibt als Risiko benannt (Messweg fehlt).
#: Tests: tests/test_graph_pflege01_e1_beispiele.py.
REGEL_PFADE = ("AGENTS.md", "docs/rules/", "regeln/", ".claude/agents/",
               ".claude/skills/", ".claude/settings.json", ".opencode/agent/",
               "scripts/hooks/")

#: Schnitt-Grenze des Löschungs-Tores: geloeschte Zeilen geteilt durch die
#: Zeilen an `origin/main` groesser 0,5. Wert + Quelle: AGENTS.md
#: "Draft-first + Löschungs-Tor" ("jeder >50 %-Cut"). Konsequenz: darueber
#: verlangt der Regel-Halt im Wortlaut `Schnitt <pfad>`.
REGEL_SCHNITT_GRENZE = 0.5


def _pfad_ist_regel(pfad: str) -> bool:
    """Rein: Gehoert der geaenderte Pfad zur Regel-Pfadliste?"""
    p = pfad.replace("\\", "/")
    for eintrag in REGEL_PFADE:
        if eintrag.endswith("/"):
            if p.startswith(eintrag):
                return True
        elif p == eintrag:
            return True
    return False


def _regel_diff_befund(wurzel) -> dict:
    """Rein lesend: die Regel-/Skill-/Hook-Dateien im Zweig-Diff.

    Liest `git diff origin/main...HEAD` (name-status + numstat, jeweils `-z`,
    damit Pfade mit Nicht-ASCII-Zeichen roh ankommen statt in Anführungs-
    zeichen mit Oktal-Escapes) gegen `wurzel` (das Arbeits-Stueck, Muster
    `_auftrag_mit_diff`). Rueckgabe:
      fehler      — None oder Klartext (fail-closed: git-Fehler ist ein Grund
                    fuer den Halt, nie ein stilles "keine Regeldatei")
      treffer     — [{pfad, status, loeschung, schnitt}] je Regel-Datei im Diff
      diff        — der ungekuerzte Diff NUR dieser Dateien (Anzeige im Halt)
    Löschung = Status D; Schnitt = geloeschte Zeilen geteilt durch die Zeilen
    der Datei an der Merge-Basis von `origin/main` (`git show <Basis>:<pfad>`)
    groesser REGEL_SCHNITT_GRENZE. Nicht Added + Deleted der numstat — das ist
    die Diff-Bewegung, nicht die Dateilaenge an der Basis (Pruefung Runde 2:
    eine 100-Zeilen-Datei, komplett neu gefasst, zaehlt 100/100 = 100 %, nicht
    100/200 = 50 %). Bei einem Rename tragen Quelle UND Ziel je einen Treffer,
    damit eine Regeldatei den Regel-Ort nicht ungeprüft verlassen kann; der
    Vor-Image-Stand an der Basis wird bei R/C über den QUELL-Pfad gelesen —
    der Ziel-Pfad existiert an der Basis nicht (Befund Runde 4: `git show
    <Basis>:<Ziel>` scheiterte und liess den Halt nie zu)."""
    def git(*args):
        return subprocess.run(["git", "-C", str(wurzel), *args],
                              capture_output=True, text=True,
                              encoding="utf-8", errors="replace")

    def defekt(meldung, liste=()):
        return {"fehler": meldung, "treffer": list(liste), "diff": ""}

    basis = git("merge-base", "origin/main", "HEAD")
    if basis.returncode != 0 or not basis.stdout.strip():
        return defekt("git merge-base origin/main HEAD in %s fehlgeschlagen "
                      "(returncode=%s): %s"
                      % (wurzel, basis.returncode,
                         (basis.stderr or "").strip()))
    basis_ref = basis.stdout.strip()
    name = git("diff", "--name-status", "-z", "origin/main...HEAD")
    if name.returncode != 0:
        return defekt("git diff --name-status origin/main...HEAD in %s "
                      "fehlgeschlagen (returncode=%s): %s"
                      % (wurzel, name.returncode, (name.stderr or "").strip()))
    num = git("diff", "--numstat", "-z", "origin/main...HEAD")
    if num.returncode != 0:
        return defekt("git diff --numstat origin/main...HEAD in %s "
                      "fehlgeschlagen (returncode=%s): %s"
                      % (wurzel, num.returncode, (num.stderr or "").strip()))

    treffer = {}
    vor_image = {}

    def merke(pfad, status):
        pfad = pfad.strip()
        if not pfad or not _pfad_ist_regel(pfad):
            return
        if pfad not in treffer:
            treffer[pfad] = {"pfad": pfad, "status": status,
                             "loeschung": status.startswith("D"),
                             "schnitt": False}
        else:
            treffer[pfad]["status"] = status

    # name-status -z: Status-Feld, dann 1 Pfad — bei R/C Quelle und Ziel
    # als zwei eigene NUL-Felder (git-Form, empirisch geprueft 2026-11-16).
    felder = name.stdout.split("\0")
    i = 0
    while i < len(felder):
        status = felder[i].strip()
        i += 1
        if not status:
            continue
        anzahl = 2 if status[0] in ("R", "C") else 1
        if anzahl == 2:
            quelle, ziel = felder[i].strip(), felder[i + 1].strip()
            for pfad in (quelle, ziel):
                merke(pfad, status)
            # der Vor-Image-Stand an der Basis ist der der Quelle
            vor_image[ziel] = quelle
            vor_image.setdefault(quelle, quelle)
        else:
            merke(felder[i], status)
        i += anzahl

    # numstat -z: '<hinzu>\t<weg>\t<pfad>' — bei R/C als '<h>\t<w>\t' gefolgt
    # von Quelle und Ziel als eigenen NUL-Feldern.
    weg_zeilen = {}
    felder = num.stdout.split("\0")
    i = 0
    while i < len(felder):
        feld = felder[i]
        i += 1
        if not feld:
            continue
        teile = feld.split("\t")
        if len(teile) < 3:
            continue
        hinzu, weg = teile[0].strip(), teile[1].strip()
        if teile[2] == "":  # Rename: Quelle und Ziel folgen als eigene Felder
            if i + 1 >= len(felder):
                break
            quelle, ziel = felder[i].strip(), felder[i + 1].strip()
            i += 2
            pfade = (quelle, ziel)
            vor_image.setdefault(ziel, quelle)
            vor_image.setdefault(quelle, quelle)
        else:
            pfade = (teile[2],)
        if not (hinzu.isdigit() and weg.isdigit()):
            continue  # binär: kein Zeilen-Schnitt messbar
        schluessel = next((p for p in pfade if p in treffer), None)
        if schluessel is None:
            schluessel = next((p for p in pfade if _pfad_ist_regel(p)), None)
            if schluessel is not None:
                merke(schluessel, "M")
        if schluessel is not None:
            weg_zeilen[schluessel] = int(weg)

    def zeilen_an_basis(pfad):
        """(Zeilen, Fehler) der Datei an der Merge-Basis; Fehler None bei
        Erfolg, sonst Klartext. Bei M-Treffern ist `pfad` der Pfad selbst;
        bei R-/C-Treffern liefert der Aufrufer den QUELL-Pfad mit (der
        Ziel-Pfad existiert an der Merge-Basis nicht — `git show
        <Basis>:<Ziel>` scheiterte und liess den Halt nie zu; Befund
        Runde 4). Ein Scheitern von `git show` ist trotzdem ein echter
        Lesefehler und wird fail-closed gemeldet (Pruefung Runde 2), nie
        still 'kein Schnitt'."""
        inhalt = git("show", "%s:%s" % (basis_ref, pfad))
        if inhalt.returncode != 0:
            return None, ("git show %s:%s fehlgeschlagen (returncode=%s): %s"
                          % (basis_ref, pfad, inhalt.returncode,
                             (inhalt.stderr or "").strip()))
        text = inhalt.stdout
        if not text:
            return 0, None
        return text.count("\n") + (0 if text.endswith("\n") else 1), None

    for eintrag in treffer.values():
        if eintrag["loeschung"]:
            continue  # Loeschung traegt schon; der Schnitt wuerde sie verdraengen
        if not eintrag["status"].startswith(("M", "R", "C")):
            continue  # Added/Typ-Wechsel: kein Vor-Image an der Basis
        weg = weg_zeilen.get(eintrag["pfad"], 0)
        if weg <= 0:
            continue
        # R/C: das Vor-Image steht an der Basis unter dem Quell-Pfad
        basis_pfad = vor_image.get(eintrag["pfad"]) or eintrag["pfad"]
        alt, show_fehler = zeilen_an_basis(basis_pfad)
        if show_fehler:
            # fail-closed: der Schnitt ist nicht messbar, ein allgemeines
            # --regel-go darf diesen Diff nicht oeffnen (Pruefung Runde 2)
            return defekt(
                "Schnitt nicht messbar: %s — git-Fehler ist ein Grund fuer "
                "den Halt, nie ein stilles 'keine Regeldatei'." % show_fehler,
                list(treffer.values()))
        if not alt:  # leere Datei an der Basis: kein Schnitt messbar
            continue
        if weg / alt > REGEL_SCHNITT_GRENZE:
            eintrag["schnitt"] = True
    liste = list(treffer.values())
    diff = ""
    if liste:
        diff_lauf = git("diff", "origin/main...HEAD", "--",
                        *[t["pfad"] for t in liste])
        if diff_lauf.returncode != 0:
            return defekt("git diff origin/main...HEAD -- <Regel-Pfade> in %s "
                          "fehlgeschlagen (returncode=%s): %s"
                          % (wurzel, diff_lauf.returncode,
                             (diff_lauf.stderr or "").strip()), liste)
        diff = diff_lauf.stdout
    return {"fehler": None, "treffer": liste, "diff": diff}


def _ticket_nr_aus_kennung(state):
    """Rein: Ticket-Nummer aus der Kennung `ticket-<nr>` (welle_id, sonst set_id); sonst None."""
    for feld in ("welle_id", "set_id"):
        wert = state.get(feld)
        if wert is None:
            continue
        treffer = re.fullmatch(r"ticket-(\d+)", str(wert).strip())
        if treffer:
            return treffer.group(1)
    return None


def _rand_lesen(nr, gilt=True, herkunft=None):
    """Tafel-Systemgrenze: jede Meldung/jeder Lesefehler setzt beide Schalter an.

    gh-Limits kommen unveraendert aus halte_tafel (Lesen 8 s, Schreiben 60 s).
    Der Starter bestimmt die Geltung, nicht die Umgebung des WMI-Kindes.
    """
    return halte_tafel.rand_stellungen(nr, ("h4", "beispiele"), gilt, herkunft)


def _pruef_stufe_hochstufen(state, befund) -> Optional[str]:
    """Duennes Verdrahtungs-Stueck zu `scripts/pruef_stufe.py` (SYS-PRUEF-MASS-01 W1).

    Traegt der Regel-Befund eine Loeschung oder einen Schnitt, geht die Stufe am Ticket auf
    `schwer` (Grund-Zeile `Loeschungs-Tor beruehrt: ...`) — nur, wenn sie es noch nicht ist;
    die Arbeit selbst (Journal lesen, Form, Kommentar) leistet das Werkzeug. Das Schreiben ist
    eine Systemgrenze: ein Fehler wird LAUT gemeldet und der Lauf geht unveraendert weiter —
    die Stufe ist kein Halt, und KEIN Halt liest sie.

    Rueckgabe: `"schwer"`, wenn die Stufe am Ticket danach `schwer` ist (geschrieben oder schon
    vorher), sonst None. Der Zustand wird NICHT an Ort und Stelle geaendert (Audit W1-E3): ein
    `state[...] =` geht beim Checkpoint verloren, weil der Graph nur das Rueckgabe-Dict des
    Knotens uebernimmt — der Knoten nimmt den Wert dort auf.

    Idempotent: beim zweiten Durchlauf (der Knoten laeuft beim Fortsetzen von vorn an) steht
    `schwer` schon am Ticket und es wird nichts geschrieben."""
    treffer = (befund or {}).get("treffer") or []
    beruehrt = [t for t in treffer if t.get("loeschung") or t.get("schnitt")]
    if not beruehrt:
        return None
    nr = _ticket_nr_aus_kennung(state)
    if nr is None:
        sys.stderr.write("[PRÜF-STUFE] ⚠ Hochstufung nicht geschrieben: keine Kennung "
                         "ticket-<nr> im Zustand (welle_id/set_id)\n")
        return None
    teile = ["%s %s" % ("Löschung" if t.get("loeschung") else "Schnitt", t.get("pfad"))
             for t in beruehrt]
    grund = "Löschungs-Tor berührt: %s" % ", ".join(teile)
    _, geschrieben, meldung = _pruef_stufe.hochstufen(nr, grund)
    if meldung is not None:
        sys.stderr.write("[PRÜF-STUFE] ⚠ Hochstufung nicht geschrieben: %s\n" % meldung)
        return None
    if geschrieben:
        sys.stderr.write("[PRÜF-STUFE] hochgestuft auf schwer: %s\n" % grund)
    return "schwer"


def _regel_halt_ort(state) -> bool:
    """Rein: Befindet sich der Lauf in der Landungs-Phase, wo der Regel-Halt
    (4) greift? Nach der Pruefung (`pruefen_returncode` gesetzt) oder am
    Teil-Einstieg `--von landung` (Pruefung laeuft nicht im Teil und das
    Vorfeld ist aus) — und nur, wenn die Station `landung` IM Teil laeuft:
    bei `--bis pruefung` endet der Teil ohnehin vor `abschluss_node`
    (Teil-Ende, Exit 0, kein Halt); ein Halt (4) wuerde dieses Teil-Ende
    verdraengen. Im Vorfeld (Kontra/Treue/Plan-GC vor dem Bau) gilt er
    NICHT — dort zeigen die bestehenden Anlaesse."""
    if not _teile.station_lief(state.get("teil"), "landung"):
        return False
    if state.get("pruefen_returncode") is not None:
        return True
    return (not _teile.station_lief(state.get("teil"), "pruefung")
            and not state.get("vorfeld_tor_scharf"))


def _regel_halt_noetig(state, befund) -> bool:
    """Loeschungs-Tor und unlesbarer Diff bleiben in jeder Stellung Halt."""
    if befund.get("fehler"):
        return True
    treffer = befund.get("treffer") or []
    if any(t.get("loeschung") or t.get("schnitt") for t in treffer):
        return True
    return bool(treffer) and state.get("halte_h4", "an") == "an"


def _regel_diff_blockt(state) -> bool:
    """Rein lesend (ein read-only git-Diff): Blockt der Regel-Halt (4) den Weg
    in den Abschluss? Fail-closed: ein git-Fehler blockt (Halt mit Grund),
    nie ein stilles "keine Regeldatei"."""
    if not _regel_halt_ort(state):
        return False
    try:
        wurzel = arbeits_wurzel(state)
    except WurzelAngabeFehler:
        return False  # die Wurzel-Angabe blockt am Invarianten-Tor, nicht hier
    befund = _regel_diff_befund(wurzel)
    return _regel_halt_noetig(state, befund)


def route_nach_pruefung(state: GraphState) -> str:
    """Reine Routen-Funktion nach dem Pruef-Zweig — mutiert NICHTS (ein
    read-only git-Diff fuer den Regel-Halt (4) liest nur).

    "ende" bedeutet hier: die Eskalation will nichts wiederholen. Der Abschluss
    laeuft nur bei `_abschluss_bereit`, sonst endet der Lauf (END)."""
    if state.get("abbruch_grund"):
        return "abbruch_node"
    ziel = state.get("naechstes_ziel") or "ende"
    if ziel == "bauen" and state.get("audit_halt_anlass") == AUDIT_HALT_ANLASS:
        # SYS-GRAPH-PFLEGE-01 E2: belegtes Audit-NO-GO -> Router-Urteil am
        # einen Antwort-Halt, erst danach (bei `bindet`) zum Bau.
        return "antwort_halt_node"
    if ziel == "ende":
        # SYS-EINWAND-TRIAGE-01 W2-1 (E2): der Weg nach dem Audit-GO als
        # gemeinsamer Ausgang; das Tor sitzt NUR hier, nicht in
        # `_abschluss_bereit` (`--von landung` am frischen Zustand betritt
        # diese Stelle nie). Regel-Halt (4) gilt auch bei ungesichteten
        # Hinweisen; die Frage zeigt deren Wortlaut. Er deckt auch den Weg
        # `--von landung` (dort prueft `route_nach_plan`).
        weg = _audit_go_weg(state)
        if weg == "abschluss_node" and _regel_diff_blockt(state):
            return ANTWORT_HALT_KNOTEN
        return weg
    return _ZIEL_KNOTEN[ziel]


def _audit_go_weg(state) -> str:
    """Rein: der Weg nach einem Audit-GO (Abschluss oder Ende).

    #3236 E9.4: unlesbare Berichte und noch nicht eingeordnete Hinweise
    enden vor `abschluss_node`; der Router ordnet vor dem Landen ein.
    Das Tor sitzt NUR hier, nicht in `_abschluss_bereit` (`--von landung`
    am frischen Zustand betritt diese Stelle nie)."""
    return ("abschluss_node"
            if (_abschluss_bereit(state) and not _hinweise_unlesbar(state)
                and not _hinweise_ungesichtet(state))
            else END)


def _hinweise_unlesbar(state) -> bool:
    """Fail-closed: eine gelaufene Pruefung braucht ein echtes bool im Bericht."""
    if not _teile.station_lief(state.get("teil"), "pruefung"):
        return False
    report = state.get("pruefen_report")
    return (not isinstance(report, dict)
            or "router_lektuere_noetig" not in report
            or not isinstance(report["router_lektuere_noetig"], bool))


def _hinweise_ungesichtet(state) -> bool:
    """#3236: offene Hinweise verlangen Router-Einordnung vor der Landung."""
    report = state.get("pruefen_report")
    offen = (_teile.station_lief(state.get("teil"), "pruefung")
             and isinstance(report, dict)
             and report.get("router_lektuere_noetig") is True)
    if not offen or "audit_inventar" not in report:
        return offen
    import ticket_sitzung as ts
    try:
        wurzel = Path(arbeits_wurzel(state))
        text = (wurzel / "Uebergabe.md").read_text(encoding="utf-8")
        nr = report["audit_inventar"]["ticket"]
        kommentare = ts._audit_kommentare_lesen(nr)
        return bool(ts._audit_funde_maengel(wurzel, nr, text, kommentare))
    except FileNotFoundError:
        return True  # noch keine Einordnungen: regulaeres Router-Teil-Ende
    except (OSError, UnicodeError, _pruef_zeilen.PruefZeilenFehler) as exc:
        sys.stderr.write("[PRUEF-FUNDE] Einordnungen nicht lesbar: %s\n" % exc)
        return True


def _hinweis_teilende_text(state) -> str:
    """Der verbliebene Teil-Ende-Grund: Bericht/Feld fehlt oder ist unlesbar."""
    if _hinweise_ungesichtet(state):
        return ("Prüf-Funde vor Landung in Uebergabe.md einordnen; "
                "Router liest state/Log, dann --von landung")
    return ("Prüf-Bericht nicht lesbar, Hinweise nicht prüfbar; Router liest "
            "state/Log, dann --von landung")


def _hinweise_je_pruefer(state) -> list:
    """Gleiche Quelle/Reihenfolge wie bisher, ohne Zeichen- oder Anzahl-Limit.

    Quelle: bisheriger Hinweis-Teil-Ende-Text; Konsequenz: auch lange Texte
    bleiben vollstaendig. Findings haben laut gegencheck-Bericht hinweise
    und optional unter_schwelle; letztere folgen den Hinweisen ihres Pruefers.
    """
    report = state.get("pruefen_report")
    if not isinstance(report, dict) or not isinstance(report.get("findings"), list):
        raise ValueError("findings fehlt oder ist keine Liste")
    je_pruefer = []
    for i, f in enumerate(report["findings"]):
        # gegencheck._judge liefert hinweise als Liste, cli/model als Identitaet.
        if not isinstance(f, dict):
            raise ValueError("findings[%d] ist kein Objekt" % i)
        # Historische/ausgefallene Findings ohne Hinweis-Liste sind wie bisher
        # keine Wortlaut-Quelle; ein vorhandenes kaputtes Feld ist ein Fehler.
        if "hinweise" not in f:
            continue
        if not isinstance(f["hinweise"], list):
            raise ValueError("findings[%d].hinweise ist keine Liste" % i)
        for feld in ("cli", "model"):
            if not isinstance(f.get(feld), str) or not f[feld].strip():
                raise ValueError("findings[%d].%s fehlt oder ist kein lesbarer Name" % (i, feld))
        hinweise = [str(h) for h in f["hinweise"]]
        unter_schwelle = f.get("unter_schwelle", [])  # optional laut _judge
        if not isinstance(unter_schwelle, list):
            raise ValueError("findings[%d].unter_schwelle ist keine Liste" % i)
        for e in unter_schwelle:
            if not isinstance(e, dict) or not all(k in e for k in ("einwand", "klasse", "grund")):
                raise ValueError("findings[%d].unter_schwelle ist unvollstaendig" % i)
            hinweise.append("{einwand} · {klasse} · {grund}".format(**e))
        je_pruefer.extend({"pruefer": "%s/%s" % (f["cli"], f["model"]),
                           "hinweis": h} for h in hinweise)
    return je_pruefer


def _hinweis_kommentar_schreiben(state):
    """Wortlaut sichern: (bestaetigt | nicht_noetig | fehler, Block-Grund).

    gh ist die Systemgrenze: keine Wiederholung (Hand-Nachtrag ist die eine
    Wiederholung), keine Kuerzung/Teilung. Versand per Body-Datei nach dem
    vorhandenen _halt_spur_schreiben-Muster, nicht als Kommandozeilen-Text.
    Es gilt unveraendert ticket_sitzung.GH_ZEITLIMIT (60 s, Quelle: dessen
    _gh-Netzgrenze); Fehler blockieren. Body-Datei statt --body vermeidet
    CreateProcessW-lpCommandLine (32.767 Zeichen inkl. NUL, Microsoft Learn:
    windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessw).
    Eine vom Server abgewiesene Ueberlaenge wird nie still gekuerzt.
    """
    if (not ((state.get("pruefen_verdict") == "GO"
              and state.get("pruefen_returncode") == 0)
             or _router_urteil_bindet_nicht(state))
            or not _hinweise_ungesichtet(state)):
        return "nicht_noetig", None
    welle = state["welle_id"]
    wurzel = arbeits_wurzel(state)
    nr_ordner, ordner_grund = ticket_nr_aus_ordner(wurzel)
    ist_ticket = re.fullmatch(r"ticket-\d+", welle)
    nr = welle.removeprefix("ticket-") if ist_ticket else nr_ordner
    lauf_id, _log = _pruef_zeilen.lauf_aus_stdout(sys.stdout)
    # Ohne Lauf-ID ist der Zeitstempel die ausdruecklich benannte Hand-Akte,
    # keine erfundene Lauf-Identitaet fuer einen Versand.
    akte = lauf_id if lauf_id is not None else datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    zeilen = ["Prüfer-Hinweise ungesichtet · Graph-Lauf %s · Einordnung A/B/C/D vor der Landung"
              % (_pruef_zeilen._einzeilig(lauf_id) if lauf_id is not None else "ohne Lauf-ID")]
    bericht_fehler = None
    try:
        hinweise = _hinweise_je_pruefer(state)
    except ValueError as exc:
        bericht_fehler = "Prüf-Bericht nicht lesbar: %s" % exc
        zeilen.append(bericht_fehler)
        # Kaputter Bericht: vollstaendige Rohquelle fuer den Hand-Nachtrag,
        # niemals einen leeren/teilweisen Kommentar als Sicherung bestaetigen.
        zeilen.extend(_pruef_zeilen._zitat([
            json.dumps(state["pruefen_report"], ensure_ascii=False, indent=2)], ""))
    else:
        zeilen[0] += " · %d" % len(hinweise)
        for i, h in enumerate(hinweise, 1):
            zeilen.append("Hinweis %d/%d · %s:" % (
                i, len(hinweise), _pruef_zeilen._einzeilig(h["pruefer"])))
            zeilen.extend(_pruef_zeilen._zitat([h["hinweis"]], ""))
    if _router_urteil_bindet_nicht(state):
        # Nur die strukturierten NO-GO-Funde sichern, keinen Rohbericht.
        report = state.get("pruefen_report")
        if isinstance(report, dict) and isinstance(report.get("findings"), list):
            for finding in report["findings"]:
                if not isinstance(finding, dict) or finding.get("verdict") != "NO-GO":
                    continue
                for feld, titel in (("blockers", "Blocker"), ("einwaende", "Einwand"),
                                    ("note", "Notiz")):
                    wert = finding.get(feld)
                    werte = [wert] if feld == "note" else wert
                    if isinstance(werte, (list, tuple)):
                        for textwert in werte:
                            if isinstance(textwert, str) and textwert.strip():
                                zeilen.extend(_pruef_zeilen._zitat(
                                    ["%s: %s" % (titel, textwert)], ""))
    import absender_vormerkung
    text = absender_vormerkung.mit_sitzungsmarke("\n".join(zeilen))
    try:
        if bericht_fehler:
            raise ValueError(bericht_fehler)
        if not ist_ticket:
            raise ValueError("kein Ticket-Lauf mit Hinweisen: %s" % welle)
        if state.get("uebergabe_lauf") is False:
            raise ValueError("uebergabe_lauf=False: Hinweis-Kommentar nicht freigegeben")
        if lauf_id is None:
            raise ValueError("keine Lauf-ID (Direktlauf ohne Starter)")
        if nr_ordner != nr:
            raise ValueError("Ticket-Ordner passt nicht zu %s: %s" % (welle, ordner_grund))
        import ticket_sitzung as ts
        link = _gh_mit_textdatei(ts._gh, text, "issue", "comment", nr)
        if not ts._kommentar_id(link):
            raise ValueError("Kommentar nicht bestätigt: Link mit #issuecomment-<id> fehlt")
    except (SystemExit, Exception) as exc:  # Systemgrenze gh; auch dessen SystemExit blockiert
        pfad = Path(wurzel) / "_runtime" / ("hinweise_%s.md" % akte)
        grund = "Prüfer-Hinweise nicht gesichert (%s): %s" % (type(exc).__name__, exc)
        try:
            from utils import atomic_write_text
            pfad.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_text(str(pfad), text, caller_hint="graph-hinweise")
        except OSError as datei_fehler:
            grund += "; Textdatei nicht schreibbar: %s" % datei_fehler
        hand_nr = nr if nr is not None else "<nr>"
        grund = ("%s\n%s\nTextdatei: %s\nNachtragen von Hand: gh issue comment %s --body-file \"%s\"\n"
                 "erst nachtragen, dann --von landung: "
                 "python scripts/graph_starter.py --von landung. "
                 "Scheitert auch die Wiederholung: Halt (5), Werkzeug-Ausfall ohne Ausweg."
                 % (grund, text, pfad, hand_nr, pfad))
        sys.stderr.write("[HINWEISE] %s\n" % grund)
        return "fehler", grund
    sys.stderr.write("[HINWEISE] Kommentar bestätigt: %s\n" % link.strip())
    return "bestaetigt", None


def route_nach_pruefen(state: GraphState) -> str:
    """Fehlender Pflichtbericht endet direkt, sonst entscheidet die Eskalation."""
    return "abbruch_node" if state.get("pruef_bericht_fehlt") else "eskalation_node"


def route_nach_eskalation(state: GraphState) -> str:
    """Verteiler: waehlt die zur Quelle passende Routen-Funktion.

    Die reaktive Entscheidung wird hier verteilt. Der terminale Bericht-
    Einlass vor dem Pruefer umgeht die Eskalation (route_nach_pruefen).
    """
    if (state.get("letzte_quelle") or "pruefung") == "test":
        return route_nach_test(state)
    return route_nach_pruefung(state)


#: Die zwei Werte von `abschluss_ergebnis`: `landen` hat gelandet.
_ABSCHLUSS_GELANDET = ("gelandet", "nachzug_offen")


def _router_urteil_bindet_nicht(state) -> bool:
    """Rein: Hat der Router ein belegtes Audit-NO-GO mit `go` als "bindet nicht"
    beurteilt? (E2 #2221; der Vermerk wird bei jeder neuen Pruefung geloescht.)
    Eine Quelle fuer den Abschluss-Check und fuer das Lauf-Ende (Exit-Code)."""
    return (state.get("pruefen_verdict") == "NO-GO"
            and bool(state.get("audit_urteil_vermerk")))


def _bau_ok(state) -> bool:
    """#4779: gemeinsamer Bau-Beleg fuer Abschluss-Route und Lauf-Exit.

    Ein leerer Nachbau hat keinen neuen Commit. Hier traegt ausschliesslich
    die letzte erfolgreiche Bau/Test-Entscheidung NACHBAU_LEER, nicht eine
    beliebige Bauer-Meldung oder ein aelterer Erfolg vor einem neuen Fehler.
    Audit-Eintraege lassen diesen Beleg unveraendert.
    """
    if (state.get("build_returncode") == 0
            or eskalation.bau_ergebnis_vorhanden(state)):
        return True
    log = [e for e in state.get("eskalation_log") or []
           if e.get("quelle") in ("bau", "test")]
    return (state.get("build_returncode") == eskalation.BAU_EX_ENVELOPE
            and state.get("test_returncode") == 0
            and bool(log) and log[-1].get("situation") == "NACHBAU_LEER"
            and log[-1].get("abbruch") is False)


def _abschluss_bereit(state) -> bool:
    """Rein und nur lesend, eine Quelle fuer Route und Knoten: Darf gelandet werden?

    SYS-GRAPH-PFLEGE-01 E2: Bau, Test und Audit zaehlen je nur, wenn ihre
    Station im Teil lief (ohne Teil: alle). Abbruch und `commit_block_grund`
    gelten immer."""
    teil = state.get("teil")
    bau_ok = not _teile.station_lief(teil, "bau") or _bau_ok(state)
    test_ok = (not _teile.station_lief(teil, "test")
               or (state.get("test_returncode") == 0
                   and state.get("test_gate_ok") is True
                   and not e4_testbeleg_fehlt(state)))
    pruef_ok = (not _teile.station_lief(teil, "pruefung")
                or (state.get("pruefen_returncode") == 0
                    and state.get("pruefen_verdict") == "GO")
                or _router_urteil_bindet_nicht(state))
    return (not _ist_test_welle(state.get("welle_id"))
            and not state.get("abbruch_grund")
            and bau_ok and test_ok and pruef_ok
            and not state.get("commit_block_grund"))


def _lauf_log_griff():
    """Griff des Lauf-Logs fuer einen Unterprozess, None = geerbte Ausgabe.

    Der Wrapper biegt nur `sys.stdout` auf die Meldungsdatei um; ein Kind erbt
    davon nichts und schriebe ins Leere, deshalb wird der Griff uebergeben."""
    try:
        sys.stdout.flush()
        sys.stdout.fileno()
    except (AttributeError, OSError, ValueError):
        return None
    return sys.stdout


def abschluss_node(state: GraphState) -> dict:
    """W-GRAPH-ABSCHLUSS-KNOTEN-1 E3: das Ende des Graphen, ein Aufruf von `landen`.

    Das Veroeffentlichen ist Teil der Welle (W-RG-9: Halt (6) ist mit dem Schalter
    gefallen).

    Der Aufruf hat kein Zeitlimit: `pr_landen` hat keine Gesamt-Frist, der Lauf
    wartet sichtbar im Log. Der Exit wird nicht durchgereicht, Graph-Exit 2 bleibt
    dem Halt vorbehalten. Der Ausweg nach jedem Block ist derselbe Befehl von
    Hand, kein zweiter Weg."""
    welle_id = state["welle_id"]
    _require_test_welle(welle_id, state)

    def block(grund, **felder):
        sys.stderr.write("[ABSCHLUSS] ⛔ %s\n" % grund)
        return dict(felder, abschluss_block_grund=grund)

    if not _abschluss_bereit(state):
        return block("Abschluss nicht bereit: Bau, Test oder Audit nicht sauber "
                     "— nichts gelandet.")
    wurzel = os.path.abspath(arbeits_wurzel(state))
    nr, nr_grund = ticket_nr_aus_ordner(wurzel)
    if nr is None:
        return block("kein Ticket-Ordner: %s — nichts gelandet." % nr_grund)
    wiederholen = "python scripts/ticket_sitzung.py landen %s" % nr

    protokoll_felder = {}
    stellung = state.get("halte_h4", "an")
    if stellung in ("semi", "aus") and _regel_halt_ort(state):
        befund = _regel_diff_befund(wurzel)
        if befund.get("fehler"):
            return block("Regel-Diff nicht lesbar: %s — nichts gelandet." % befund["fehler"])
        treffer = befund.get("treffer") or []
        tor = any(t.get("loeschung") or t.get("schnitt") for t in treffer)
        protokoll_fp = _regel_halt_fingerabdruck(befund)
        if tor and not (state.get("antwort_halt_anlass") == REGEL_HALT_ANLASS
                        and str(state.get("antwort_halt_antwort") or "").strip().casefold() == BAU_GO_JA
                        and not state.get("antwort_halt_grund")
                        and not regel_go_form_fehler(state.get("regel_go"))
                        and not regel_go_abdeckung_fehler(state.get("regel_go"), befund)):
            return block("Halt (4): Löschung/Schnitt braucht Hans' Regel-Go — nichts gelandet.")
        if state.get("regel_protokoll_marke_offen"):
            _, fehler = halte_tafel._gh(
                ["issue", "edit", nr, "--add-label", halte_tafel.MARKE], halte_tafel.SCHREIB_ZEIT)
            if fehler:
                return block("Halte-Tafel-Kommentar steht, Marke fehlt: %s — nichts gelandet." % fehler,
                             regel_protokoll_geschrieben=bool(state.get("regel_protokoll_geschrieben")),
                             regel_protokoll_fp=state.get("regel_protokoll_fp"),
                             regel_protokoll_marke_offen=True)
            protokoll_felder["regel_protokoll_marke_offen"] = False
        if treffer and not tor and not (
                state.get("regel_protokoll_geschrieben")
                and (state.get("regel_protokoll_fp") is None
                     or state.get("regel_protokoll_fp") == protokoll_fp)):
            pfade = ", ".join("%s (%s)" % (t["pfad"], t["status"]) for t in treffer)
            rc = halte_tafel.protokoll_schreiben(
                nr, "h4", stellung,
                frage="Regel-/Skill-/Hook-Dateien im Zweig-Diff: ohne Hans-Go landen?",
                wahl="landen; Entwurf ist der Zweig-Diff im Pull-Request",
                grund="h4=%s (%s); Pfade: %s ; Hans' Auslegung 2026-11-28"
                      % (stellung, state.get("halte_h4_herkunft", "Grundstellung"), pfade),
                rueckholweg="Rückgängig-Antrag (Revert) des Zweigs",
                gegencheck=halte_tafel.GEGENCHECK_ENTFAELLT)
            if rc != 0:
                return block("Halte-Tafel-Protokoll nicht vollstaendig geschrieben (Exit %s) — nichts gelandet." % rc,
                             regel_protokoll_geschrieben=(rc == halte_tafel.MARKE_FEHLT),
                             regel_protokoll_fp=(protokoll_fp if rc == halte_tafel.MARKE_FEHLT else None),
                             regel_protokoll_marke_offen=(rc == halte_tafel.MARKE_FEHLT))
            protokoll_felder["regel_protokoll_geschrieben"] = True
            protokoll_felder["regel_protokoll_fp"] = protokoll_fp

    # Nach Halt (4), vor Uebergabe und Landen: Wortlaut-Sicherung, kein Sichtungs-Tor.
    hinweis_status, hinweis_fehler = _hinweis_kommentar_schreiben(state)
    if hinweis_status == "fehler":
        return block(hinweis_fehler, **protokoll_felder)
    # E5 (#2224): VOR dem `landen`-Aufruf
    _uebergabe_schreiben(state)
    griff = _lauf_log_griff()
    cmd = [sys.executable, str(Path(__file__).resolve().parent / "ticket_sitzung.py"),
           "landen", nr, "--worktrees-dir", os.path.dirname(wurzel)]
    # #3177: das Kind erbt `CLAUDECODE` nicht sicher; die Geltung reist als Schalter mit.
    if state.get("tafel_gilt", False):
        cmd.append("--tafel-gilt")
    try:
        lauf = subprocess.run(cmd, cwd=wurzel, stdin=subprocess.DEVNULL,
                              stdout=griff, stderr=griff,
                              env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    except OSError as exc:
        return block("landen nicht startbar (%s) — Wiederholen: %s" % (exc, wiederholen),
                     **protokoll_felder, abschluss_exit=None)
    # E6 (#2225): der Lande-Exit geht als Log-Marker an die Lauf-Zeile des Starters.
    # Runde 5: jeder Ausgang, auch Exit 0.
    _lauf_zusatz_drucken(lande_exit=lauf.returncode)
    if lauf.returncode == 0:
        return {**protokoll_felder, "abschluss_ergebnis": "gelandet", "abschluss_exit": 0}
    if lauf.returncode == 4:
        sys.stderr.write("[ABSCHLUSS] ⚠ gelandet, aber der Nachzug des Hauptordners "
                         "ist offen (landen Exit 4).\n")
        return {**protokoll_felder, "abschluss_ergebnis": "nachzug_offen", "abschluss_exit": 4}
    if lauf.returncode == 3:
        # Exit 3 = sonstiger Halt (ticket_sitzung.py Kopf), nicht blockiert/Maengel (2).
        grund = ("landen endete mit Exit 3 (sonstiger Halt) — nichts gelandet; der "
                 "Halt steht im Lauf-Log, `landen` hat auf etwas gewartet. "
                 "Nach Klaerung wiederholen: %s" % wiederholen)
        if not _ist_test_welle(welle_id):
            # Runde 5: nur der Kommentar, keine Zeile in `## Wartet auf Hans`
            # (sie sperrte die Wiederholung von `landen`, ticket_sitzung.py).
            _halt_spur_schreiben(state, grund, grund, anlass="landen_sonstiger_halt",
                                 abschnitt=False)
        return block(grund, **protokoll_felder, abschluss_exit=3)
    return block("landen endete mit Exit %s — nichts gelandet oder Ausgang offen, "
                 "Meldungen im Lauf-Log. Wiederholen: %s" % (lauf.returncode, wiederholen),
                 **protokoll_felder, abschluss_exit=lauf.returncode)


#: Vorgabe der Checkpoint-Datenbank — im Worktree, im Wegwerf-Ort `_runtime/`.
#: Der Wert steht als Modul-Attribut (Pruef-Umgebungen setzen ihn um); gebildet
#: wird er aus der EINEN Quelle (`wurzeln.runtime_pfad`).
CHECKPOINT_DB_VORGABE = _wurzeln.runtime_pfad(REPO_ROOT, "graph_checkpoints.sqlite")


def _checkpoint_db_pfad(pfad=None) -> str:
    """Ablageort der Checkpoint-Datenbank — IM WORKTREE, nie im System-Temp.

    Grund (SYS-GRAPH-PLANPHASE-01 E2): ein Zustand, den das Betriebssystem beim
    Aufraeumen wegwerfen darf, ist kein dauerhafter Zustand. `_runtime/`
    ist der bestehende, git-ignorierte Laufzeit-Ort dieses Repos — der Zustand
    wandert damit weder in die Versionierung noch aus dem Worktree heraus.

    Der Ordner wird angelegt, wenn er fehlt: `_runtime/` ist bis auf seinen
    Platzhalter ignoriert, existiert also in einem frischen Auscheck-Stand
    moeglicherweise nicht (BELEGFALL 2026-08-06 in `.gitignore`: ein Pruef-Lauf
    scheiterte genau daran und meldete trotzdem Erfolg)."""
    ziel = Path(pfad) if pfad else CHECKPOINT_DB_VORGABE
    # WURZEL (E2-Nachbesserung, Befund 1): die Zusage "IM WORKTREE" wird
    # ERZWUNGEN, nicht nur versprochen. Ein via `--checkpoint-db` uebergebener
    # Pfad koennte sonst in den System-Temp oder irgendwohin ausserhalb des
    # Repos zeigen — dann laege der Zustand nicht mehr im Worktree
    # (Abnahmekriterium 1). Geprueft wird der AUFGELOESTE Pfad (Symlinks/`..`
    # aufgeloest), gegen dieselbe Wurzel, aus der `CHECKPOINT_DB_VORGABE`
    # gebildet ist (`REPO_ROOT`). Liegt er ausserhalb: LAUTER Abbruch, kein
    # stilles Umbiegen auf die Vorgabe.
    aufgeloest = ziel.resolve()
    wurzel = REPO_ROOT.resolve()
    if not aufgeloest.is_relative_to(wurzel):
        raise ValueError(
            "Checkpoint-Datenbank %r liegt ausserhalb des Worktrees %r. Der "
            "Zustand muss IM WORKTREE liegen (SYS-GRAPH-PLANPHASE-01 E2, "
            "Abnahmekriterium 1) — ein Ort im System-Temp oder ausserhalb des "
            "Repos ist unzulaessig. Kein stiller Rueckfall auf die Vorgabe."
            % (str(aufgeloest), str(wurzel)))
    aufgeloest.parent.mkdir(parents=True, exist_ok=True)
    return str(aufgeloest)


_TRIGGER_PRAEFIXE = ("branch:to:", "join:")


def checkpoint_stand(db_pfad, thread_id) -> dict:
    """Read-only Stand des Checkpoint-Fadens `thread_id` (W-GRAPH-LAUF-UEBERLEBT-1).

    Quelle fuer "fertig / Go-Halt / Fehlerende / zuletzt abgeschlossener Knoten"
    ist der Checkpoint, nie die Log-Endzeile. Rueckgabe-Schluessel:
    `vorhanden` (Faden hat Checkpoints) · `letzter_knoten` (Text oder None) ·
    `interrupt` (Go-Halt offen) · `ende` (kein Knoten mehr offen, kein Interrupt)
    · `abbruch_grund` (Text oder None) · `fehler` (Lesefehler als Text, sonst
    None — dann ist keine andere Angabe belastbar) · `ts` (Zeitstempel des
    NEUESTEN Checkpoints als ISO-Text, sonst None). `ts` ist die einzige
    Zuordnungs-Quelle dafuer, ob ein Faden-Stand von DIESEM Lauf stammt
    (`graph_starter.status`: Checkpoint nur werten, wenn er nach dem Start des
    Laufs geschrieben wurde — W-GRAPH-LAUF-UEBERLEBT-1 Nachbesserung 1, M1).
    Schreibt nichts. Der Pfad wird NICHT auf den Worktree eingeschraenkt:
    gelesen, nicht abgelegt."""
    stand = {"vorhanden": False, "letzter_knoten": None, "interrupt": False,
             "ende": False, "abbruch_grund": None, "fehler": None, "ts": None}
    p = Path(db_pfad) if db_pfad else CHECKPOINT_DB_VORGABE
    if not p.is_file():
        stand["fehler"] = "Checkpoint-Datei fehlt: %s" % p
        return stand
    conn = None
    try:
        conn = sqlite3.connect(str(p), check_same_thread=False)
        saver = SqliteSaver(conn)
        tupel = list(saver.list({"configurable": {"thread_id": thread_id}},
                                limit=2))
        if not tupel:
            return stand
        neu = tupel[0]
        vorher = tupel[1] if len(tupel) > 1 else None
        vs = neu.checkpoint.get("versions_seen") or {}
        vs_alt = ((vorher.checkpoint.get("versions_seen") or {})
                  if vorher is not None else {})
        stand["vorhanden"] = True
        stand["ts"] = neu.checkpoint.get("ts") or None
        knoten = sorted(k for k, v in vs.items()
                        if k not in ("__input__", "__start__", "__interrupt__")
                        and vs_alt.get(k) != v)
        stand["letzter_knoten"] = ", ".join(knoten) if knoten else None
        stand["interrupt"] = any(w[1] == "__interrupt__"
                                 for w in (neu.pending_writes or []))
        werte = neu.checkpoint.get("channel_values") or {}
        # Offen = ein Ausloese-Kanal traegt noch einen Wert (gemessen an echten
        # Faeden: nach dem letzten Knoten ist keiner mehr gefuellt; Kanal-Versionen
        # taugen nicht, sie werden beim Verbrauch hochgezaehlt).
        offen = any(k == "__start__" or k.startswith(_TRIGGER_PRAEFIXE)
                    for k in werte)
        stand["ende"] = (not stand["interrupt"]) and (not offen)
        stand["abbruch_grund"] = werte.get("abbruch_grund") or None
    except Exception as exc:  # noqa: BLE001 — Lesefehler wird gemeldet, nicht geraten
        stand["fehler"] = "%s: %s" % (type(exc).__name__, exc)
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass
    return stand


def faden_steuere_stand(db_pfad, thread_id) -> dict:
    """'Wo stehe ich' (W-GRAPH-KNOTEN-STEUERUNG-1 E4, Beispiel 7): der
    nächste Knoten direkt aus der fertigen Zustands-Schnittstelle
    (`get_state(...).next`) — kein Geraten, kein Checkpoint-Interna-Parsing
    (keine `versions_seen`-Leserei aus `checkpoint_stand`); das aktive Profil
    kommt aus den State-Feldern (`steuer_profil_name`, Haltepunkt-Listen).
    Rueckgabe: {"fehler": Text | None, "vorhanden": bool, "next": [Knoten...],
    "werte": dict | None}, bei lesbarer Datei zusaetzlich
    "halt_art": "dynamisch" | "statisch" | None sowie
    "wartender_halt_grund": Text | None (dieselbe Abweisung wie in run()).
    Halt-Art aus derselben Klassifikation wie beim Fortsetzen; kein eigener
    Checkpoint-Parser fuer Konsumenten. Aendert keinen Faden."""
    ziel = Path(db_pfad) if db_pfad else CHECKPOINT_DB_VORGABE
    if not ziel.is_file():
        return {"fehler": None, "vorhanden": False, "next": [], "werte": None}
    try:
        compiled = build_graph(db_pfad)
    except Exception as exc:  # noqa: BLE001
        return {"fehler": "Graph nicht baubar (%s: %s)"
                         % (type(exc).__name__, exc),
                "vorhanden": False, "next": [], "werte": None}
    try:
        snapshot = compiled.get_state(
            {"configurable": {"thread_id": thread_id}})
    except Exception as exc:  # noqa: BLE001
        return {"fehler": "Zustand nicht lesbar (%s: %s)"
                         % (type(exc).__name__, exc),
                "vorhanden": False, "next": [], "werte": None}
    werte = dict(snapshot.values) if getattr(snapshot, "values", None) else None
    next_knoten = [k for k in tuple(getattr(snapshot, "next", None) or ())]
    _grund, halt_art, _next, _werte = _fortsetzen_stand(
        compiled, {"configurable": {"thread_id": thread_id}}, snapshot=snapshot)
    return {"fehler": None, "vorhanden": bool(werte), "next": next_knoten,
            "werte": werte, "halt_art": halt_art,
            "wartender_halt_grund": _wartender_halt_grund(
                compiled, {"configurable": {"thread_id": thread_id}}, snapshot=snapshot)}


def build_graph(checkpoint_db=None):
    """Baut + kompiliert den Graphen.

    Reaktive Eskalation (wenn an): der `eskalation_node` verzweigt zurueck auf
    build_node/uebernahme_node/pruefen_node, auf den `abbruch_node` oder, wenn
    alles sauber ist, auf den `abschluss_node`.

    Der `abschluss_node` ist ein Aufruf von `ticket_sitzung.py landen`, kein
    eigener Merge (Scope-Docstring oben, Punkt b). Der `abbruch_node` schreibt
    die Halt-Spur ans Ticket.

    W-GRAPH-KNOTEN-STEUERUNG-1: die Kette laeuft
    START -> plan_node -> [plandoc_node] -> kontra_node -> treue_node ->
    antwort_halt_node (der EINE dynamische Halt, nur bei offenen Punkten, R11)
    -> gegencheck_node -> (Freigabe automatisch bei den vier Bedingungen
    R5, sonst benanntes Ende) -> [beispiel_node -> antwort_halt_node] -> build_node
    -> uebernahme_node -> commit_node -> test_node -> eskalation_node ->
    pruefen_node -> eskalation_node -> abschluss_node/end. BAU_MELDUNG ohne
    Ergebnis geht schon vom Commit zur Eskalation; ein fehlender Pflicht-
    Bericht geht von pruefen_node direkt nach abbruch_node.
    Der feste Bau-Go-Knoten ist abgeschafft (Hans 2026-10-23); statische
    Haltepunkte kommen NUR aus dem Steuer-Profil (an `invoke` in run(), nie
    hier). Keine Halte-Verdrahtung im Graph-Bau — nur Kanten.
    """
    graph = StateGraph(GraphState)
    graph.add_node("plan_node", plan_node)
    graph.add_node("beispiel_node", beispiel_node)
    graph.add_conditional_edges(
        "beispiel_node", route_nach_beispiel,
        {"antwort_halt_node": "antwort_halt_node", "build_node": "build_node", END: END})
    graph.add_node("build_node", build_node)
    # (uebernahme_node wird unten mit seiner Kante zusammen registriert — E4)
    graph.add_node("test_node", test_node)
    graph.add_node("pruefen_node", pruefen_node)
    graph.add_node("eskalation_node", eskalation_node)
    graph.add_node("abbruch_node", abbruch_node)
    graph.add_edge(START, "plan_node")
    # W-GRAPH-KNOTEN-STEUERUNG-1 E2: der feste Bau-Go-Knoten ist abgeschafft
    # (Hans 2026-10-23: „ein Halt ist durch Haltepunkte nach Belieben ersetzt").
    # Statische Haltepunkte kommen NUR aus dem Steuer-Profil (interrupt_before/
    # interrupt_after am Aufruf in run() — nicht hier). Der EINE dynamische
    # Halt sitzt im `antwort_halt_node` (nach treue_node, R11).
    # SYS-GRAPH-PFLEGE-01: welche Stationen laufen, nennt der Teil (`--von`/
    # `--bis`, Tafel `scripts/graph_teile.py`); route_nach_plan springt an
    # den Einstieg, das Ende ist ein Haltepunkt am `invoke` in run().
    # `--vorfeld-tor aus` ist Kurzform fuer `--von bau`.
    # Die Knoten-Namen stehen ZUSAETZLICH wortwörtlich in WFB_STATION_KNOTEN
    # (der E1-Drift-Melder im früheren Orient-Skript las sie per ast ohne Modul-
    # Import; jede Namensaenderung hier MUSS dort mitgezogen werden, sonst
    # meldet der Melder eine tote Zuordnung).
    graph.add_node("kontra_node", kontra_node)
    graph.add_node("treue_node", treue_node)
    graph.add_node("antwort_halt_node", _antwort_halt_mit_uebergabe)
    graph.add_node("gegencheck_node", gegencheck_node)
    # W-GRAPH-B7: Plan-Schreib-Knoten VOR dem Kontra — bei gesetztem
    # --plan-auftrag (route_nach_plan). Der Name steht ZUSAETZLICH in
    # WFB_STATION_KNOTEN (Drift-Melder, s. o.).
    graph.add_node("plandoc_node", plandoc_node)
    graph.add_conditional_edges(
        "plan_node",
        route_nach_plan,
        {"build_node": "build_node", "beispiel_node": "beispiel_node",
         "kontra_node": "kontra_node", "plandoc_node": "plandoc_node",
         # SYS-GRAPH-PFLEGE-01 E1: Einstieg an jeder Station (graph_teile);
         # der Regel-Halt (4) deckt den Einstieg `--von landung` (b2).
         "treue_node": "treue_node", "gegencheck_node": "gegencheck_node",
         "test_node": "test_node", "pruefen_node": "pruefen_node",
         "abschluss_node": "abschluss_node",
         "antwort_halt_node": "antwort_halt_node",
         END: END},
    )
    graph.add_conditional_edges(
        "plandoc_node",
        route_nach_plandoc,
        {"kontra_node": "kontra_node", END: END},
    )
    # W-GRAPH-WB3: kontra_node ist Melde-Knoten, KEIN Tor — bei auswertbarem
    # Befund fuehrt er IMMER weiter (kein Auto-NO-GO aus dem Exit); die
    # benannten Fehler-/Klaerungsausgaenge (Exit 1/3, kein Plan-Doc) enden
    # den Lauf ohne Bau.
    graph.add_conditional_edges(
        "kontra_node",
        route_nach_kontra,
        {"treue_node": "treue_node", END: END},
    )
    graph.add_conditional_edges(
        "treue_node",
        route_nach_treue,
        {"antwort_halt_node": "antwort_halt_node", END: END},
    )
    # W-GRAPH-KNOTEN-STEUERUNG-1 E2 (R11): der EINE dynamische Halt sitzt im
    # antwort_halt_node — er haelt nur, wenn Kontra-Angriffe oder Treue-Luecken
    # offen sind, und Fuehrt dann zum Plan-GC auf der beantworteten Fassung
    # (im selben Faden, REGELWEG R13-Differenz: kein zweiter Start).
    # SYS-GRAPH-PFLEGE-01 E1 (b2, Vertrag B2): am Regel-Halt (4) mit Hans' Go
    # geht es zum Abschluss (je Anlass das Ziel in route_nach_antwort_halt).
    graph.add_conditional_edges(
        "antwort_halt_node",
        route_nach_antwort_halt,
        {"gegencheck_node": "gegencheck_node",
         # E2 #2221: Audit-Halt -> `bindet` zum Bau, `go` zum Audit-GO-Weg.
         # SYS-GRAPH-PFLEGE-01 E1 (b2, Vertrag B2): nach Hans' Go am Regel-Halt
         # -> `abschluss_node` (je Anlass das Ziel).
         # E1×E2: nach `go` am Audit-Halt mit Regel-Datei im Diff -> zurück in
         # denselben Knoten (er zeigt dann die Regel-Frage; der Knoten bleibt
         # der EINE dynamische Halt).
         "build_node": "build_node", "abschluss_node": "abschluss_node",
         "antwort_halt_node": "antwort_halt_node",
         "beispiel_node": "beispiel_node",
         END: END},
    )
    # W-GRAPH-WB3: gegencheck_node gatet auf die EINZEL-Verdikte aus findings[]
    # (nie den Gesamt-Exit): ein begruendetes Einzel-NO-GO bindet -> END vor
    # dem Bau; sonst Freigabe-Abnahme (R5): automatisch bei den vier
    # Bedingungen — sonst benanntes Ende vor dem Bau.
    # W-GRAPH-NOGO-LESER-1: ein NO-GO mit Begruendungstext fuehrt zurueck in
    # den EINEN Antwort-Halt (Router-Urteil); zum Bau geht es weiter nur von
    # hier aus.
    graph.add_conditional_edges(
        "gegencheck_node",
        route_nach_gegencheck,
        {"build_node": "build_node", "beispiel_node": "beispiel_node",
         "antwort_halt_node": "antwort_halt_node", END: END},
    )
    # SYS-GRAPH-STUFE2 E4: das Uebernahme-Tor haengt sich ZWISCHEN build_node und
    # test_node. Opt-in aus -> reiner Durchlauf, dieselbe Reihenfolge wie vor E4.
    graph.add_node("uebernahme_node", uebernahme_node)
    graph.add_edge("build_node", "uebernahme_node")
    graph.add_conditional_edges(
        "uebernahme_node",
        route_nach_uebernahme,
        {"commit_node": "commit_node", END: END},
    )
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E3: speichern vor dem Test, Abschluss als Ende.
    graph.add_node("commit_node", commit_node)
    graph.add_conditional_edges(
        "commit_node",
        route_nach_commit,
        {"test_node": "test_node", "eskalation_node": "eskalation_node", END: END},
    )
    graph.add_node("abschluss_node", abschluss_node)
    graph.add_edge("abschluss_node", END)
    graph.add_edge("test_node", "eskalation_node")
    # #6303: fehlender Pflichtbericht ist kein wiederholbarer Prueferfehler.
    graph.add_conditional_edges(
        "pruefen_node", route_nach_pruefen,
        {"abbruch_node": "abbruch_node", "eskalation_node": "eskalation_node"})
    graph.add_conditional_edges(
        "eskalation_node",
        route_nach_eskalation,
        {
            "build_node": "build_node",
            "antwort_halt_node": "antwort_halt_node",  # E2 #2221: Audit-Halt
            # E4 (Gegencheck-Runde 4): der Re-Test-Weg (TEST_STALE) fuehrt jetzt
            # ueber das Uebernahme-Tor statt direkt zum Test. `test_node` bleibt
            # NICHT als Ziel stehen — sonst waere der alte Weg weiter offen.
            "uebernahme_node": "uebernahme_node",
            "pruefen_node": "pruefen_node",
            "abbruch_node": "abbruch_node",
            "abschluss_node": "abschluss_node",
            END: END,
        },
    )
    graph.add_edge("abbruch_node", END)
    # SYS-GRAPH-PLANPHASE-01 E2: dauerhafter Zustandsspeicher statt
    # Arbeitsspeicher. `SqliteSaver` committet bei jedem Schreibzugriff
    # (`cursor()`-Kontext, Paket-Quelltext) — der Zustand ueberlebt damit auch
    # ein hartes Prozess-Ende, ohne dass jemand `close()`/`sync()` rufen muesste.
    # Genau daran scheiterte der gemessene Gegenweg ohne dieses Paket (E2-Karte,
    # "Gegenweg geprueft und verworfen"). `check_same_thread=False`, weil
    # LangGraph den Saver aus seinen Arbeits-Threads bedient.
    conn = sqlite3.connect(_checkpoint_db_pfad(checkpoint_db),
                           check_same_thread=False)
    return graph.compile(checkpointer=SqliteSaver(conn))


def recursion_limit(policy=None) -> int:
    """LangGraph-eigene Notbremse, BEWUSST gesetzt und grosszuegig OBERHALB der
    eigenen Budgets.

    Ohne gesetzten Wert wuerde ein Kreisen mit einem `GraphRecursionError` enden
    STATT mit unserer Obergrenze — der laute Abbruch-Text bliebe aus. Rechnung:
    (alle Wiederhol-Budgets + 2 Reserve) x 6 Knoten je Runde + 25 Sockel = 97.

    **Wert + Grund + Konsequenz, Aenderung durch W-GRAPH-ABSCHLUSS-KNOTEN-1 E3:**
    Der Faktor war `5` und ist `6`, das Ergebnis war 85 und ist 97. Eine
    Wiederhol-Runde laeuft jetzt zusaetzlich ueber `commit_node`. Der
    `abschluss_node` zaehlt nur einmal und liegt im Sockel. Die Grenze wird
    groesser, nie kleiner; ein Lauf, der vorher durchkam, bricht nicht frueher ab.

    **Wert + Grund + Konsequenz (P0 „keine stillen Limits"), Aenderung durch
    SYS-GRAPH-STUFE2 E4:** Der Faktor war `4` und ist `5`. Eine Wiederhol-Runde
    laeuft seit E4 ueber FUENF Knoten (build -> uebernahme -> test -> eskalation
    -> ggf. pruefen) statt vier — `uebernahme_node` haengt zwischen Bauen und
    Testen, auch wenn sein Tor abgeschaltet ist (dann ist er ein Durchlauf, aber
    er zaehlt in der Rekursion mit). Waere der Faktor bei `4` geblieben, koennte
    die Bibliotheks-Notbremse die eigene Obergrenze bei ausgereizten Budgets
    UEBERHOLEN — genau der Zustand, den diese Funktion verhindern soll. Die
    Grenze wird dadurch groesser, nie kleiner: kein Lauf, der vorher durchkam,
    bricht jetzt frueher ab.
    **Nachweis W-KONT-BAUSCHLEIFE-1 (B3) — Kontingent-Schleife eingerechnet:**
    der schlechteste Fall (je gezaehltem Ereignis, hoechstens 6, ein
    vorgeschalteter fester Bau auf leerem Konto) endet am eigenen Abbruch-Weg,
    NICHT am `GraphRecursionError`. Gerechnet (Bauplan, [R]): (6 + 1) x 9 + 6
    = 69. Gemessen ([G], voller Graph-Weg `gp.run`, Attrappen ohne echten
    Modell-Lauf): 66 Knoten im Test
    `test_schrittgrenze_worst_case_endet_am_eigenen_abbruch`
    (tests/test_graph_bauwahl_normalbetrieb.py). Zwei Saetze zur Differenz:
    der gemessene Weg laesst `test_node` auch nach dem Leer-Bau laufen (eine
    Runde zaehlt 10 Knoten, nicht 9), und der Lauf bricht schon an der
    Kontingent-Entscheidung der 7. Runde ab (der Budget-Check laeuft vor der
    Zaehlung), statt sie voll zu fahren. Mit `commit_node` (E3) misst derselbe
    Test 79 Knoten, 13 Bau-Laeufe zaehlen je einen mehr; 79 liegt unter 97.
    Konsequenz: reisst eine kuenftige Messung die 97, wird die Formel mit
    Wert + Quelle + Konsequenz angepasst — nie still.
    """
    p = policy or eskalation.DEFAULT_POLICY
    budget = (p["max_versuche_gesamt"] + p["max_stale"] + p["max_modell_wechsel"])
    return (budget + 2) * 6 + 25


# --------------------------------------------------------------------------- #
# SYS-GRAPH-STUFE1 E1 — Stations-Profil + Erst-Modellwahl am Tor.
# Abschaltbar: fehlt die Profil-Datei oder aktiv=false -> exakt heutiges Verhalten
# (durchgereichtes --build-model/--build-cli). Read-only aus der Modell-Wertung.
# --------------------------------------------------------------------------- #
_STATIONS_PROFIL_PFAD = Path(__file__).resolve().parent.parent / "config" / "stations_profil.json"


def lade_stations_profil(pfad=None):
    """Optionales Stations-Profil laden. Returns dict|None (None = aus -> heutiges Verhalten).
    Fehlt die Datei -> None (fail-open). Kaputtes JSON/Struktur -> ValueError (fail-closed, wie
    eskalation.lade_policy: nie stilles Weiterlaufen mit halb gelesener Konfig)."""
    p = Path(pfad) if pfad else _STATIONS_PROFIL_PFAD
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError("Stations-Profil %s nicht lesbar / kein valides JSON: %s" % (p, exc))
    if not isinstance(data, dict):
        raise ValueError("Stations-Profil %s: erwartet ein JSON-Objekt." % p)
    if not data.get("aktiv"):
        return None
    # Struktur der Stationen fail-CLOSED validieren (glm-5.2-Gegencheck): ein kaputtes
    # `stationen` (Liste / Nicht-Dict-Rolleneintrag) soll HIER sauber als ValueError brechen,
    # nicht spaeter in erstwahl() als unsauberer AttributeError.
    stationen = data.get("stationen")
    if stationen is not None:
        if not isinstance(stationen, dict):
            raise ValueError("Stations-Profil %s: 'stationen' muss ein Objekt sein." % p)
        for rolle, st in stationen.items():
            if not isinstance(st, dict):
                raise ValueError(
                    "Stations-Profil %s: Station '%s' muss ein Objekt sein." % (p, rolle))
    return data


class ErstwahlKontingentLeer(RuntimeError):
    """Station haelt an: alle passenden Konten sind leer (Kontingent), statt auf
    das durchgereichte Modell zurueckzufallen."""


def erstwahl(rolle, profil):
    """Erst-Modellwahl fuer eine Station: das rang-beste RUFBARE Modell der Rolle
    (Hand-Kategorie, Kontingent, Name) — mit LEEREM Familien-Ausschluss (es gab keinen Fehlschlag; die 'gescheiterte
    Familie'-Annahme der reaktiven Eskalation gilt hier NICHT, R2/R3 Plan-Gegencheck).
    Returns (cli, model) oder None (Profil aus / Station nicht erstwahl / keine Kandidaten ->
    Aufrufer faellt auf das durchgereichte Modell zurueck, fail-open).
    E3: sind alle passenden Konten nur wegen Kontingent leer, haelt die Station an
    (`ErstwahlKontingentLeer`) statt auf das durchgereichte Modell zurueckzufallen."""
    if not profil:
        return None
    st = (profil.get("stationen") or {}).get(rolle) or {}
    if not st.get("erstwahl"):
        return None
    statistik = {}
    try:
        kand = eskalation.kandidaten(rolle, statistik=statistik)
    except Exception as exc:
        # fail-open: eine kaputte/nicht ladbare Modellliste darf den Graphen NIE zum Absturz
        # bringen -> Rueckfall auf das durchgereichte Modell (kein stiller Bruch: laut auf stderr).
        sys.stderr.write("[ERSTWAHL] %s: Modellliste nicht abrufbar (%s) -> durchgereichtes Modell\n"
                         % (rolle, exc))
        return None
    # Die Meldung haengt am Rueckgriff, nicht an einem Stand-Ausschluss.
    # Ohne Stand-Ausschluss bleibt die Wahl selbst unveraendert (kand[0]).
    frei = [k for k in kand if k.get("rang_gesperrt", 0) == 0]
    if not frei:
        import pruefer_rotation
        sperren = pruefer_rotation.lies_sperren()
        gebremst = pruefer_rotation.nur_gebremste_konten(sperren)
        frei = [k for k in kand if k.get("konto") in gebremst]
        if frei and (statistik.get("kontingent_leer") or kand[0] in frei):
            sys.stderr.write("[ERSTWAHL] %s: Konto gebremst; kein freies Konto, "
                             "letzter Ausweg: %s\n"
                             % (rolle, ", ".join(sorted({k["konto"] for k in frei}))))
    if statistik.get("kontingent_leer") and (
            not kand or any(e not in statistik.get("guthaben_leer", ())
                            for e in statistik["kontingent_leer"])):
        # Sobald der Stand Konten entfernt hat, zaehlt wie bei der Bau-Wahl
        # zuerst ein Kandidat ohne Merker-Sperre als frei. Kurze Bremsen
        # bleiben als letzter Ausweg waehlbar.
        if not frei:
            import kontingent_stand
            # Der Stand gilt je Modell (Agy: nur Gemini), der Merker
            # weiterhin fuer das ganze Konto. Erst je Paar kombinieren.
            rueckkehr = {}
            for cli, model, _familie, bis in statistik["kontingent_leer"]:
                paar = (cli, model_registry.startname(model))
                rueckkehr[paar] = kontingent_stand.zeit_wahl(
                    [rueckkehr.get(paar), bis], spaeteste=True)
            for k in kand:
                rueckkehr.setdefault((k["cli"], model_registry.startname(k["model"])), None)
            for (cli, model), bis in rueckkehr.items():
                konto = model_registry.konto(model, cli)
                if konto in gebremst:
                    continue  # Bremse ist keine Kontingent-Rueckkehrzeit.
                merker = sperren.get(konto, {}).get("bis")
                rueckkehr[(cli, model)] = kontingent_stand.zeit_wahl(
                    [bis, kontingent_stand.merker_zeit(merker)], spaeteste=True)
            zeit = kontingent_stand.zeit_wahl(rueckkehr.values())
            bis = kontingent_stand.bis_kurz(zeit) or "unbekannt"
            raise ErstwahlKontingentLeer(
                "Station %s haelt an: alle passenden Konten leer (Kontingent), "
                "frueheste Rueckkehr %s; kein Rueckfall auf das durchgereichte Modell."
                % (rolle, bis))
        kand = frei
    if not kand:
        return None
    best = kand[0]
    return best["cli"], model_registry.startname(best["model"])


# --------------------------------------------------------------------------- #
# SYS-GRAPH-STUFE1 E2 — Test-/Pruef-Tor scharf (opt-in). Default = warn (exakt
# heutiges Verhalten). Dreiweg-Schalter (Flag/Env/Policy), Muster wie
# eskalation.eskalation_aktiv — aber Default False (opt-in) und explizites
# 'warn' schlaegt fail-safe alles zurueck auf Warnen. E4 dreht produktiv scharf.
# --------------------------------------------------------------------------- #
def _test_tor_scharf_aktiv(cli_wert=None, env=None, profil_test_tor=None):
    """Dreiweg-Schalter fuer das Test-Tor. Default = warn (opt-in scharf, E1-Parallele).
    Fail-safe: explizites 'warn' (Flag/Env) schlaegt alles zurueck auf Warn.
    Reihenfolge: explizit warn -> False. Sonst scharf, wenn Flag/Env/Policy 'scharf' sagt."""
    env = os.environ if env is None else env
    cli = str(cli_wert or "").strip().lower()
    envw = str(env.get("KS_TEST_TOR", "")).strip().lower()
    if cli == "warn" or envw == "warn":
        return False
    if cli == "scharf" or envw == "scharf":
        return True
    if str(profil_test_tor or "").strip().lower() == "scharf":
        return True
    return False


def lies_test_tor_policy(pfad=None):
    """Liest den top-level 'test_tor' aus stations_profil.json — UNABHAENGIG von E1s 'aktiv'.
    Fehlt Datei/Schluessel -> None (=warn). Kaputtes JSON -> ValueError (fail-closed, nie still)."""
    p = Path(pfad) if pfad else _STATIONS_PROFIL_PFAD
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError("stations_profil.json %s nicht lesbar / kein valides JSON: %s" % (p, exc))
    if not isinstance(data, dict):
        raise ValueError("stations_profil.json %s: erwartet ein JSON-Objekt." % p)
    wert = data.get("test_tor")
    if wert is not None and wert not in ("scharf", "warn"):
        raise ValueError("stations_profil.json %s: test_tor=%r muss 'scharf' oder 'warn' sein." % (p, wert))
    return wert


# --------------------------------------------------------------------------- #
# SYS-GRAPH-STUFE1 E3 — Planungs-Station vorne (plan_node, opt-in). Vor-Bau-Gate:
# prueft den Bauplatz BEVOR gebaut wird (sauber · Skelett · Inbox). Default OFF =
# reiner Durchlauf (exakt heutiges Verhalten). Dreiweg-Schalter wie E2, aber
# eigene Env-Var (KS_PLAN_TOR) + eigener Policy-Schluessel (plan_tor). Frische
# (main-Sync) + IST-Grounding sind BEWUSST ausgeklammert (Andock-Punkte).
# --------------------------------------------------------------------------- #
def _plan_tor_scharf_aktiv(cli_wert=None, env=None, profil_plan_tor=None):
    """Dreiweg-Schalter fuer das Vor-Bau-Gate. Default = aus (opt-in, E2-Parallele).
    Fail-safe: explizites 'warn' (Flag/Env) schlaegt alles zurueck auf aus.
    Reihenfolge: explizit warn -> False. Sonst scharf, wenn Flag/Env/Policy 'scharf' sagt."""
    env = os.environ if env is None else env
    cli = str(cli_wert or "").strip().lower()
    envw = str(env.get("KS_PLAN_TOR", "")).strip().lower()
    if cli == "warn" or envw == "warn":
        return False
    if cli == "scharf" or envw == "scharf":
        return True
    if str(profil_plan_tor or "").strip().lower() == "scharf":
        return True
    return False


def lies_plan_tor_policy(pfad=None):
    """Liest den top-level 'plan_tor' aus stations_profil.json — UNABHAENGIG von E1s 'aktiv'.
    Fehlt Datei/Schluessel -> None (=aus). Kaputtes JSON -> ValueError (fail-closed, nie still)."""
    p = Path(pfad) if pfad else _STATIONS_PROFIL_PFAD
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError("stations_profil.json %s nicht lesbar / kein valides JSON: %s" % (p, exc))
    if not isinstance(data, dict):
        raise ValueError("stations_profil.json %s: erwartet ein JSON-Objekt." % p)
    wert = data.get("plan_tor")
    if wert is not None and wert not in ("scharf", "warn"):
        raise ValueError("stations_profil.json %s: plan_tor=%r muss 'scharf' oder 'warn' sein." % (p, wert))
    return wert


# --------------------------------------------------------------------------- #
# W-GRAPH-KNOTEN-STEUERUNG-1 E1 — Steuer-Profil je Lauf (das Stellrad, Z8).
#
# Eine Profil-Datei sagt dem Lauf je Start/Fortsetzen, an welchen Knoten er
# haelt. Welchen Teil der Lauf faehrt, sagt nicht das Profil, sondern
# `--von`/`--bis` (SYS-GRAPH-PFLEGE-01, Tafel `scripts/graph_teile.py`).
# Fail-closed nach dem fail-closed-Muster der Stations-Profil-Validierung:
# fehlt die Datei, der Profilname oder ein Pflicht-Wert, oder kennt der Graph
# einen Knoten im Profil nicht -> LAUTER Abbruch (ValueError), nie stiller
# Rückfall in ein anderes Profil (R2, Beispiel 9).
# --------------------------------------------------------------------------- #
_STEUER_PROFIL_PFAD = Path(__file__).resolve().parent.parent / "config" / "steuer_profil.json"
VORGABE_STEUER_PROFIL = "standard"
#: Zulässige Schlüssel je Profil-Eintrag (fail-closed: alles andere bricht laut ab).
_PROFIL_FORM_SCHLUESSEL = ("bezeichnung", "halte_vor", "halte_nach")

#: Alle Graph-Knoten — die literalen `add_node("…")`-Namen dieser Datei. Quelle
#: für die fail-closed Knoten-Prüfung im Profil (R2, Beispiel 9). Ein neuer
#: Knoten MUSS hier wie in `build_graph()` mitgezogen werden.
_STEUER_PROFIL_KNOTEN = (
    "beispiel_node",
    "plan_node", "plandoc_node", "kontra_node", "treue_node",
    "antwort_halt_node", "gegencheck_node", "build_node",
    "uebernahme_node", "commit_node", "test_node", "pruefen_node",
    "eskalation_node", "abbruch_node", "abschluss_node",
)


def _profil_liste(eintrag, name, schluessel, quelle) -> list:
    """Pflicht-Liste aus einem Profil-Eintrag: Schlüssel vorhanden (auch eine
    leere Liste genügt), jeder Eintrag ein bekannter, zulässiger Knoten-Name."""
    if schluessel not in eintrag:
        raise ValueError(
            "Steuer-Profil %s: Profil %r fehlt der Pflicht-Schlüssel %r "
            "(eine leere Liste genügt; Fehlen bricht laut ab)."
            % (quelle, name, schluessel))
    liste = eintrag[schluessel]
    if not isinstance(liste, list):
        raise ValueError(
            "Steuer-Profil %s: Profil %r, Schlüssel %r muss eine Liste von "
            "Knoten-Namen sein (ist %r)." % (quelle, name, schluessel, liste))
    for knoten in liste:
        if not isinstance(knoten, str) or knoten not in _STEUER_PROFIL_KNOTEN:
            raise ValueError(
                "Steuer-Profil %s: Profil %r nennt den unbekannten Knoten %r "
                "in %r — bekannt sind %s. Lauter Abbruch statt stillem "
                "Weiterlaufen (Beispiel 9)."
                % (quelle, name, knoten, schluessel,
                   ", ".join(_STEUER_PROFIL_KNOTEN)))
    return liste


def steuer_profil_zustand(profil) -> dict:
    """Der Profil-Stand als State-Felder-Fassung (name + Haltepunkt-Listen).
    Eine Quelle für den Erst-Start und jedes Fortsetzen."""
    return {
        "steuer_profil_name": profil["name"],
        "steuer_profil_halt_vor": list(profil["halte_vor"]),
        "steuer_profil_halt_nach": list(profil["halte_nach"]),
    }


def lade_steuer_profil(name=None, pfad=None):
    """Liest `config/steuer_profil.json` und löst EIN Profil fail-closed auf
    (W-GRAPH-KNOTEN-STEUERUNG-1 E1; die Profilform steht im Soll-Vertrag des
    Bauplans). Rückgabe: {"name", "bezeichnung", "halte_vor", "halte_nach"}.
    Ohne Namen gilt das Vorgabe-Profil `standard` (R1).
    Fehtl die Datei, der Name, ein Pflicht-Wert oder nennt ein Profil einen
    unbekannten Knoten -> ValueError mit der lauten Namensangabe — NIE
    stiller Rückfall in ein anderes Profil (R2, Beispiel 9)."""
    p = Path(pfad) if pfad else _STEUER_PROFIL_PFAD
    if name is None:
        gewuenscht = VORGABE_STEUER_PROFIL
    elif not isinstance(name, str) or not name.strip():
        raise ValueError("Steuer-Profil: leerer/ungültiger Profilname %r — Abbruch." % name)
    else:
        gewuenscht = name.strip()
    if not p.exists():
        raise ValueError(
            "Steuer-Profil %s: Datei fehlt — keine laufende Steuerung ohne "
            "Profil (fail-closed, kein stiller Rückfall). Lege die Datei an "
            "oder benutze den Profilstand im Plan (etapa E1)." % p)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError(
            "Steuer-Profil %s nicht lesbar / kein valides JSON: %s" % (p, exc))
    if not isinstance(data, dict) or not data:
        raise ValueError("Steuer-Profil %s: erwartet ein nichtleeres JSON-"
                         "Objekt mit Profinamen als Schlüsseln." % p)
    if gewuenscht not in data:
        raise ValueError(
            "Steuer-Profil %s: unbekanntes Profil %r — bekannt sind %s. "
            "Lauter Abbruch statt stillem Rückfall in Vorgabe (R2)."
            % (p, gewuenscht, ", ".join(sorted(data))))
    eintrag = data[gewuenscht]
    if not isinstance(eintrag, dict):
        raise ValueError(
            "Steuer-Profil %s: Profil %r muss ein Objekt sein." % (p, gewuenscht))
    erlaubt = set(_PROFIL_FORM_SCHLUESSEL)
    extra = sorted(set(eintrag) - erlaubt)
    if extra:
        raise ValueError(
            "Steuer-Profil %s: Profil %r trägt unbekannte Schlüssel %s "
            "(zulässig: %s) — abgebrochen statt still ignoriert."
            % (p, gewuenscht, ", ".join(extra), ", ".join(sorted(erlaubt))))
    bezeichnung = eintrag.get("bezeichnung")
    if not (isinstance(bezeichnung, str) and bezeichnung.strip()):
        raise ValueError(
            "Steuer-Profil %s: Profil %r fehlt die nichtleere 'bezeichnung' "
            "(Pflicht-Wert, laut in der Lauf-Ausgabe)." % (p, gewuenscht))
    halt_vor = _profil_liste(eintrag, gewuenscht, "halte_vor", str(p))
    halt_nach = _profil_liste(eintrag, gewuenscht, "halte_nach", str(p))
    return {"name": gewuenscht, "bezeichnung": bezeichnung,
            "halte_vor": halt_vor, "halte_nach": halt_nach}


def plan_node(state: GraphState) -> dict:
    """SYS-GRAPH-STUFE1 E3 — Vor-Bau-Gate (opt-in). Prueft den Bauplatz BEVOR
    gebaut wird: sauber (getrackte Aenderungen) · Skelett (build_task_file da).
    Fehlt eine -> plan_block_grund gesetzt,
    Lauf endet vor dem Bau. Opt-in: aus -> reiner Durchlauf (heutiges Verhalten).
    Ausgeklammert (Andock-Punkte): Frische(main-Sync) · IST-Grounding.

    SYS-GRAPH-PFLEGE-01 E2: das Skelett zaehlt nur, wenn `bau` im Teil liegt.
    Liegen `test` oder `pruefung` ohne `bau` im Teil, muss der Zweig eigene
    Commits tragen (Zweig-Commit-Beleg) — sonst saehe der Test bzw. das Audit
    keinen Bau (Akte 45). Der Beleg zeigt nur, DASS es eigene Commits gibt."""
    if not state.get("plan_tor_scharf"):
        return {}
    gruende = []
    # (a) sauber — getrackte Aenderungen im Worktree
    try:
        # S1-2 (Audit-Befund 4, angenommen): geprueft gehoert der Baum, in
        # den GEBAUT wird — nicht der, aus dem das Werkzeug laeuft. Ein
        # verschmutzter fremder Arbeits-Baum kam sonst durch das scharfe
        # Plan-Tor. Ohne `--workspace-root` ist beides derselbe Ort.
        import git_lesen  # GL-26: GIT_OPTIONAL_LOCKS=0 per Umgebung, kein CLI-Schalter (argv bleibt `git status`)
        st = subprocess.run(["git", "status", "--porcelain"],
                            capture_output=True, text=True,
                            cwd=arbeits_wurzel(state), env=git_lesen.lese_umgebung(),
                            **start_hilfe.verborgen_kwargs())
        # W-ABBAU-3 E3: Parser aus wurzeln (Modulkopf-Import), nicht session_briefing.
        dirty = _wurzeln.porcelain_dirty_paths(st.stdout if st.returncode == 0 else "")
        if dirty:
            gruende.append("UNSAUBER: %d getrackte Aenderung(en) im Worktree" % len(dirty))
        if st.returncode != 0:
            gruende.append("SAUBER-CHECK nicht messbar (git status rc=%s)" % st.returncode)
    except Exception as exc:
        gruende.append("SAUBER-CHECK fehlgeschlagen (%s)" % exc)  # fail-closed
    teil = state.get("teil")
    # (b) Skelett — build_task_file existiert + nicht leer
    if _teile.station_lief(teil, "bau"):
        tf = state.get("build_task_file")
        try:
            p = Path(tf) if tf else None
            if not p or not p.is_file() or p.stat().st_size == 0:
                gruende.append("KEIN SKELETT: build_task_file %r fehlt/leer" % tf)
        except Exception as exc:
            gruende.append("SKELETT-CHECK fehlgeschlagen (%s)" % exc)
    elif (_teile.station_lief(teil, "test")
          or _teile.station_lief(teil, "pruefung")):
        beleg = _zweig_commit_beleg_fehler(arbeits_wurzel(state))
        if beleg:
            gruende.append(beleg)
    if gruende:
        grund = "Vor-Bau-Gate (plan_node): " + " | ".join(gruende)
        sys.stderr.write("[PLAN-TOR] ⛔ %s\n" % grund)
        return {"plan_block_grund": grund}
    return {}


def _zweig_commit_beleg_fehler(wurzel) -> Optional[str]:
    """Zweig-Commit-Beleg: None, wenn der Zweig in `wurzel` mindestens einen
    eigenen Commit seit der Merge-Base mit `origin/main` traegt, sonst der Grund.

    Ohne `fetch` (Wert + Quelle + Folge im Bauplan SYS-GRAPH-PFLEGE-01,
    Abschnitt „Werte"): ein alter Ref kann schon gelandete fremde Commits
    mitzaehlen. Fail-closed: nicht messbar ist ein Block."""
    try:
        basis = subprocess.run(["git", "merge-base", "origin/main", "HEAD"],
                               capture_output=True, text=True, cwd=wurzel,
                               encoding="utf-8", errors="replace")
        if basis.returncode != 0 or not basis.stdout.strip():
            return ("ZWEIG-COMMIT-BELEG nicht messbar (git merge-base origin/main "
                    "HEAD rc=%s: %s)" % (basis.returncode, (basis.stderr or "").strip()))
        zahl = subprocess.run(
            ["git", "rev-list", "--count", "%s..HEAD" % basis.stdout.strip()],
            capture_output=True, text=True, cwd=wurzel,
            encoding="utf-8", errors="replace")
        if zahl.returncode != 0:
            return ("ZWEIG-COMMIT-BELEG nicht messbar (git rev-list rc=%s: %s)"
                    % (zahl.returncode, (zahl.stderr or "").strip()))
        anzahl = int(zahl.stdout.strip())
    except Exception as exc:  # fail-closed
        return "ZWEIG-COMMIT-BELEG fehlgeschlagen (%s)" % exc
    if anzahl == 0:
        return ("kein Commit auf dem Zweig — seit der Merge-Base mit origin/main "
                "liegt kein eigener Commit; Test und Audit sähen keinen Bau")
    return None


def route_nach_plan(state) -> str:
    """Reine Routen-Funktion nach dem plan_node — mutiert NICHTS.

    - plan_block_grund gesetzt -> END (gar nicht bauen; gewinnt immer).
    - SYS-GRAPH-PFLEGE-01 E1: mit gewaehltem Teil der erste Knoten der
      `--von`-Station (`teil.einstieg`); bei `--von plan` gilt der Weg unten.
    - bei --plan-auftrag zuerst plandoc_node (Plan schreiben lassen),
      dann Kontra -> Treue -> Antwort-Halt -> Plan-GC.
    - Vorfeld aus (Alt-Aufrufer ohne Teil, TEST-Fixtures): direkt auf den Bau.
    Der feste Bau-Go-Knoten ist abgeschafft; das Bau-Go kommt nun nicht mehr
    als Knoten vor — „vor dem Bau anhalten" ist der statische Profil-Halte­punkt
    vor `build_node` (Profil `vor_bau`)."""
    if state.get("plan_block_grund"):
        return END
    teil = state.get("teil")
    if teil and teil.get("einstieg") != "plandoc_node":
        # SYS-GRAPH-PFLEGE-01 E1 (b2): der Einstieg `--von landung` ist der
        # frische Weg in `abschluss_node`, der `route_nach_pruefung` nie
        # betritt — der Regel-Halt (4) deckt auch ihn (Vertrag B2).
        if (teil["einstieg"] == "abschluss_node" and _regel_diff_blockt(state)):
            return ANTWORT_HALT_KNOTEN
        return _beispiel_bau_ziel(state) if teil["einstieg"] == "build_node" else teil["einstieg"]
    # Plan-Schreib-Knoten: Papier-Station, keine Prüfung — läuft auch bei
    # ausgeschaltetem Vorfeld (sein Legitimität hängt am --plan-auftrag, nicht
    # an einem Tor).
    if state.get("plan_auftrag"):
        return "plandoc_node"
    if not state.get("vorfeld_tor_scharf"):
        return _beispiel_bau_ziel(state)
    return "kontra_node"



# --------------------------------------------------------------------------- #
# W-GRAPH-WB3 (SYS-GRAPH-PLANPHASE-01 W-b3) — das Vorfeld als Knoten.
#
# Kontra-Pruefung und Plan-Gegencheck laufen als KETTE VOR dem Bau — die
# Vertrags-Reihenfolge WFB-KONTRA-01 -> WFB-PLAN-01 -> Antwort-Halt / Profil-
# Halt `vor_bau` (regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_ablauf_2026-11-15_ticket-1978.md Phase PLAN-GEGENCHECK). Beide Knoten:
#   - halten NICHT an (kein interrupt — Halt-Guard bleibt 1, Hans-Entscheid
#     2026-08-16 "genau EIN Halt"); gewartet wird nur am antwort_halt_node
#     (dynamisch) bzw. am statischen Profil-Haltepunkt;
#   - schreiben nichts ausser ihren Prueftexten — das Vorfeld ist
#     anspruchslos;
#   - rufen kontra.py/gegencheck.py NUR als Subprozess (nicht geaendert).
# --------------------------------------------------------------------------- #

#: Station-ID (WORKFLOW_BUILD.md-Zustandstabellen) -> Graph-Knoten-Name.
#: FLACHES Dict-Literal, per `ast` OHNE Modul-Import lesbar — genau diese Form
#: las der E1-Drift-Melder (früheres Orient-Skript, `_WFB_STATION_KONSTANTE`
#: / sein Zuordnungs-Leser); die Werte muessen literalen `add_node("…")`-
#: Namen derselben Datei entsprechen (Gegenprobe gegen tote Zuordnungen).
WFB_STATION_KNOTEN = {
    "WFB-BEISPIELE-01": "beispiel_node",
    "WFB-KONTRA-01": "kontra_node",
    "WFB-TREUE-01": "treue_node",
    "WFB-PLAN-01": "gegencheck_node",
    "WFB-PLANDOC-01": "plandoc_node",
    "WFB-FVE-01": "gegencheck_node",
}


def _vorfeld_plan_doc_pfade(state) -> list:
    """Plan-Dokumente des Vorfelds als absolute Pfade (Basis: Arbeits-Wurzel).

    `plan_docs` ist repo-relativ (W-b2-Vertrag); kontra.py loest
    relative Pfade selbst auf, gegencheck.py nicht — deshalb macht DER KNOTEN
    den Pfad einheitlich absolut, CWD-unabhaengig. Absolute Angaben bleiben
    unangetastet."""
    basis = Path(plan_wurzel(state))
    pfade = []
    for roh in state.get("plan_docs") or []:
        p = Path(roh)
        pfade.append(str(p) if p.is_absolute() else str(basis / p))
    return pfade


def _kontra_angriffs_zeilen(raw_output) -> list:
    """Zaehlende KONTRA-BEFUND-Zeilen aus einem Pruefer-Rohtext ernten.

    Die Regel steht in `kontra.angriffs_zeilen` (eine Wahrheit fuer diesen
    Knoten und fuer das Urteil je Pruefer im Pruef-Kommentar, #3187).
    Form-Erkennung ist KEIN Inhaltsurteil: was mit diesen Angriffen geschieht,
    entscheidet die schriftliche Antwort bzw. Hans am Antwort-Halt."""
    import kontra  # noqa: E402  (nur gelesen)

    return kontra.angriffs_zeilen(raw_output)


# --------------------------------------------------------------------------- #
# SYS-DOCWACHT-01 BW5-8 — klarer Halt-Grund fuer den Bauplan-Waechter.
# kontra.py/gegencheck.py enden bei einem Waechter-Halt mit Exit 1 und einer
# stderr-Zeile mit `HALT_PRAEFIX` (Pruef-Kern). Die drei Vorfeld-Knoten werten
# das als benannten Halt — NICHT als Werkzeug-/Pruefer-Ausfall, KEINE
# Wiederholung, Ende vor dem Bau.
# --------------------------------------------------------------------------- #

DOCWACHT_HALT_GRUND = ("Bauplan-Wächter-Halt: Plan reparieren lassen "
                       "(kein Werkzeug-Ausfall)")


_DOCWACHT_KERN_DATEI = os.path.join(str(REPO_ROOT / "scripts"), "docwacht_bauplan_waechter.py")
_DOCWACHT_KERN_LOKAL = None   # je Prozess einmal geladen, im eigenen Namen


def _docwacht_kern_lokal():
    """Laedt den Waechter-Kern AUSDRUECKLICH aus der Datei im eigenen
    `scripts`-Ordner (`importlib.util.spec_from_file_location`, Modulname
    `_docwacht_kern_lokal`) — nie ueber `sys.modules["docwacht_bauplan_waechter"]`,
    das ein fremder Code-Ort (z. B. der Hauptordner) belegt haben kann. Der
    Ordner steht nur waehrend der Modul-Ausfuehrung vorn im Suchpfad (Kern-
    Abhaengigkeiten aus derselben Fassung, sofern nicht schon in `sys.modules`).
    Je Prozess einmal, im eigenen Namen zwischengespeichert. Fehlende Datei ->
    FileNotFoundError, kein Lader -> ImportError; jede andere Ausnahme der
    Modul-Ausfuehrung laeuft unveraendert zum Aufrufer."""
    global _DOCWACHT_KERN_LOKAL
    if _DOCWACHT_KERN_LOKAL is not None:
        return _DOCWACHT_KERN_LOKAL
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "_docwacht_kern_lokal", _DOCWACHT_KERN_DATEI)
    if spec is None or spec.loader is None:
        raise ImportError("kein Lader fuer %s" % _DOCWACHT_KERN_DATEI)
    mod = importlib.util.module_from_spec(spec)
    _dir = os.path.dirname(_DOCWACHT_KERN_DATEI)
    sys.path.insert(0, _dir)
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(_dir)          # entfernt genau den Eintrag vorn
    _DOCWACHT_KERN_LOKAL = mod
    return mod


def _docwacht_halt_praefix() -> Optional[str]:
    """`HALT_PRAEFIX` aus dem Pruef-Kern (eine Quelle), geladen per Dateipfad
    aus dem eigenen `scripts`-Ordner (`_docwacht_kern_lokal`, nie aus
    `sys.modules`). Ist der Kern nicht ladbar (jede Ausnahme beim Laden, laut
    benannt — der Graph-Guard verbietet hier den ImportError-Fang) oder ohne
    `HALT_PRAEFIX`: None + laute Zeile — dann bleibt die heutige Beschriftung
    des Knotens (BW-5-Plan BW5-8)."""
    try:
        _wd = _docwacht_kern_lokal()
    except Exception as exc:  # noqa: BLE001 — laut, nie still, nie Halt (Graph-Guard: kein ImportError-Fang)
        grund = "%s: %s" % (type(exc).__name__, exc)
    else:
        praefix = getattr(_wd, "HALT_PRAEFIX", None)
        if praefix is not None:
            return praefix
        grund = "Kern ohne HALT_PRAEFIX (aeltere Fassung)"
    sys.stderr.write("[VORFELD-DOCWACHT] ⚠ Pruef-Kern nicht ladbar (%s) — "
                     "Waechter-Halt nicht erkennbar, heutige Beschriftung.\n" % grund)
    return None


def _docwacht_meldungen_ausgeben(result, *, halt_ausgabe_folgt):
    """Meldungen je Lauf einmal; bei folgender Halt-Rueckgabe dort ausgeben."""
    if halt_ausgabe_folgt and _docwacht_halt_zeilen(result):
        return
    for zeile in dict.fromkeys((result.stderr or "").splitlines()):
        if "[DOCWACHT]" in zeile:
            sys.stderr.write(zeile + "\n")


def _docwacht_halt_zeilen(result) -> list:
    """Die Waechter-Zeilen eines Laufs, wenn er an einem Waechter-Halt endete
    (Exit 1 + eine stderr-Zeile mit `HALT_PRAEFIX`); sonst []."""
    if getattr(result, "returncode", None) != 1:
        return []
    zeilen = (getattr(result, "stderr", "") or "").splitlines()
    if not any(z.startswith("[DOCWACHT]") for z in zeilen):
        return []           # kein Waechter-Wort im Lauf: Kern nicht erst laden
    praefix = _docwacht_halt_praefix()
    if praefix is None or not any(z.startswith(praefix) for z in zeilen):
        return []
    return [z for z in zeilen if z.startswith("[DOCWACHT]")]


def _docwacht_halt_rueckgabe(station: str, zeilen: list, extra: dict) -> dict:
    grund = "%s (%s)\n%s" % (DOCWACHT_HALT_GRUND, station, "\n".join(zeilen))
    sys.stderr.write("[VORFELD-DOCWACHT] ⛔ %s\n" % grund)
    out = {"vorfeld_block_grund": grund, "docwacht_halt": True}
    out.update(extra)
    return out


def _pruefrunden_halt(station, result, extra):
    # WG-4: Exit 5 ist ein benanntes Ende, keine Ausfall-Wiederholung.
    grund = "%s: wartet auf Hans-Go — dritte Überarbeitungs-Runde ohne Hans-Go\n%s" % (station, result.stderr or "")
    sys.stderr.write("[PRUEFRUNDE] ⛔ " + grund + "\n")
    return {"vorfeld_block_grund": grund, **extra}


def _hans_go_argv(state):
    return ["--hans-go", state["hans_go"]] if state.get("hans_go") is not None else []


def _docwacht_notausgang_argv(state) -> list:
    """Startoption `--docwacht-notausgang` unveraendert durchreichen, mit
    `--set-id` (Pflicht am Notausgang). Ohne Startoption: [] (argv byte-
    gleich). `--welle-id` geht NICHT mit: vor dem Bau soll sie fehlen
    (kontra.py-Vertrag, keine Kennung erfinden)."""
    grund = state.get("docwacht_notausgang")
    if grund is None:
        return []
    argv = ["--docwacht-notausgang", grund]
    if state.get("set_id"):
        argv += ["--set-id", state["set_id"]]
    return argv


def _ticket_kennung_argv(state, cmd) -> list:
    """#6085: gegencheck liest die Ticket-Zeile `familien` nur mit Kennung; aus
    dem Arbeitsordner laesst sie sich nicht immer ableiten. `--welle-id` geht wie
    beim Notausgang nicht mit."""
    if "--set-id" in cmd:
        return []
    for name in ("set_id", "welle_id"):
        if re.fullmatch(r"ticket-[0-9]+", str(state.get(name))):
            return ["--set-id", state[name]]
    return []


# Wert: 1 Wiederholung; Quelle: Treue-Vorbild + WFB-PLAN-01 Regel 6.
# Konsequenz: zweiter Exit 1 endet benannt; kein Wechsel von Text oder Pruefern.
KONTRA_AUSFALL_WIEDERHOLUNGEN = 1


def _plan_autor_modell(state):
    """E8: dieselbe Autor-Identitaet fuer alle drei Plan-Pruefstationen."""
    if state.get("plan_auftrag"):
        return state.get("plandoc_schreibmodell") or state.get("build_model")
    modell = state.get("plan_modell")
    return None if modell == "keins" else modell


def _plan_autor_argv(state):
    modell = _plan_autor_modell(state)
    return ["--bau-modell", str(modell)] if modell else []


def _kontra_angriffe_pfad(state):
    # Hex ist injektiv und pfadsicher: unterschiedliche Kennungen treffen sich nie.
    kennung = state["welle_id"].encode("utf-8").hex()
    return _wurzeln.runtime_pfad(REPO_ROOT, "kontra_angriffe_" + kennung + ".json")


def _kontra_plan_pruefwert(state):
    # Teil-Laeufe halten Papier-Pfade auch absolut im State; der bestehende
    # Fingerprint-Vertrag verlangt repo-relative Pfade und prueft die Grenze.
    wurzel = plan_wurzel(state)
    docs = [os.path.relpath(p, wurzel) for p in _vorfeld_plan_doc_pfade(state)]
    return _plan_pruefwert(wurzel, docs)


def _pruef_kommentar_pflicht(state) -> bool:
    """Pruef-Kommentare am Ticket gehoeren zur produktiven Bindung; TEST-Wellen
    und nicht produktive Laeufe schreiben nichts am Ticket."""
    return bool(state.get("produktiv")) and not _ist_test_welle(state.get("welle_id"))


def _pruef_kommentar_senden(state, station, erwarteter_pruefwert, laeufe=()):
    """#3187 W5: den Kommentar EINER Pruef-Station bauen und ans Ticket senden.

    Rueckgabe: Kommentar-ID oder None (gh nannte keinen Link; laut gemeldet).
    Jeder Fehler (Ticket, Kennung, Text, Lesen, Senden, Plan seit dem Pruef-Start
    geaendert) reist als Ausnahme weiter — der Knoten blockt benannt, nie ein
    Rueckfall in den Plan."""
    audit_report = state.get("pruefen_report")
    if (station == "audit" and isinstance(audit_report, dict)
            and audit_report.get("audit_kommentar_id")):
        # Der gemeinsame Audit-Abschluss hat alle Quellen bereits gesichert.
        return audit_report["audit_kommentar_id"]
    nr, nr_grund = ticket_nr_aus_ordner(arbeits_wurzel(state))
    if nr is None:
        raise _pruef_zeilen.PruefZeilenFehler(nr_grund)
    wurzel = plan_wurzel(state)
    # Teil-Laeufe halten Papier-Pfade auch absolut; Fingerabdruck und Kommentar
    # verlangen repo-relative Pfade (wie `_kontra_plan_pruefwert`).
    docs = [os.path.relpath(d, wurzel) if os.path.isabs(d) else d
            for d in state.get("plan_docs") or []]
    texte = _pruef_zeilen.baue_kommentare(
        dict(state, plan_docs=docs), list(laeufe), wurzel=wurzel, stream=sys.stdout,
        erwarteter_pruefwert=erwarteter_pruefwert, stationen=(station,))
    if not texte:
        raise _pruef_zeilen.PruefZeilenFehler(
            "Station %s: kein Befund für einen Prüf-Kommentar" % station)
    import ticket_sitzung as ts  # noqa: E402  (die eine gh-Naht)
    status, kommentar_id = ts.pruefung_senden(nr, texte[0][1])
    sys.stderr.write("[PRUEF-KOMMENTAR] %s: %s (Ticket #%s, Kommentar-ID: %s)\n" % (
        station, status, nr,
        kommentar_id or "fehlt: gh nannte keinen Kommentar-Link"))
    return kommentar_id


def _plan_gc_pruefspur_lesen(state, fingerabdruck):
    """Juengste Stations-Kommentare dieses Plans, inklusive Antworten.

    WFB-KONTRA-01 gilt einmal pro Plan, nicht pro Fassung; WFB-TREUE-01
    verlangt ebenfalls einen Lauf je Pruefer und Plan. Korrekturen erzwingen
    deshalb keinen neuen Stationslauf. Die Herkunftsfassung steht im Prueftext.
    Gelesen wird ueber dieselbe gh-Naht/Liste wie beim Versand-Doppel-Schutz.
    """
    stationen = [s for s in ("kontra", "treue")
                 if state.get(s + "_report") or state.get(s + "_pruef_kommentar")]
    if not stationen:
        return ""
    import ticket_sitzung as ts
    nr, grund = ticket_nr_aus_ordner(arbeits_wurzel(state))
    if nr is None:
        raise _pruef_zeilen.PruefZeilenFehler(grund)
    daten = json.loads(ts._gh("issue", "view", str(nr), "--json", "comments"))
    kommentare = daten.get("comments") if isinstance(daten, dict) else None
    if not ts._kommentare_lesbar(kommentare):
        raise _pruef_zeilen.PruefZeilenFehler("Kommentar-Liste nicht lesbar")
    import plan_fingerprint

    def plan_pfade(pfade):
        kanonisch = set()
        for pfad in pfade:
            schluessel, _voll, fehler = plan_fingerprint._plan_doc_kanonisch(
                plan_wurzel(state), pfad)
            if schluessel is None:
                raise _pruef_zeilen.PruefZeilenFehler(fehler)
            kanonisch.add(schluessel)
        return kanonisch

    erwartet = plan_pfade(state["plan_docs"])
    texte = []
    for station in stationen:
        # gh liefert die Issue-Kommentare chronologisch; ein Antwort-Nachtrag
        # aendert nicht die Reihenfolge der Stationslaeufe.
        for kommentar in reversed(kommentare):
            try:
                befund = _pruef_zeilen.lies_kommentar(kommentar["body"])
                if (befund is None or befund["station"] != station
                        or plan_pfade(p for p, _hash in befund["plan_pfade"]) != erwartet):
                    continue
                kid = ts._kommentar_id(kommentar.get("url"))
                if not kid:
                    raise _pruef_zeilen.PruefZeilenFehler("Kommentar-ID fehlt")
            except _pruef_zeilen.PruefZeilenFehler as exc:
                # Auch ein defekter Stationslauf verdraengt seine Vorgaenger.
                # Nur die Zuordnung lesen, nicht den kaputten Befund reparieren.
                body = kommentar["body"]
                kopf = body.split("\n", 1)[0]
                station_fund = re.search(r"\bstation=([^\s·]+)", kopf)
                pfade = [z[len("Plan-Pfad: "):].split(" · ", 1)[0]
                         for z in body.splitlines() if z.startswith("Plan-Pfad: ")]
                if station_fund and station_fund.group(1) != station:
                    continue
                if pfade and plan_pfade(pfade) != erwartet:
                    continue
                if not station_fund and not pfade:
                    continue  # kein zuordenbarer Stations-Kommentar dieses Plans
                kid = ts._kommentar_id(kommentar.get("url")) or "fehlt"
                raise _pruef_zeilen.PruefZeilenFehler(
                    "%s: jüngster Prüf-Kommentar %s für diesen Plan-Pfad nicht lesbar: %s. "
                    "Nachsenden mit `python scripts/ticket_sitzung.py pruefung %s`; "
                    "kein Rückgriff auf ältere Kommentare." % (station, kid, exc, nr)) from exc
            texte.append("## %s — Ticket #%s, Kommentar %s, Fassung %s "
                         "(Plan-Gegencheck: %s)\n\n%s" % (
                             station, nr, kid, befund["fingerabdruck"],
                             fingerabdruck, kommentar["body"]))
            break
        else:
            raise _pruef_zeilen.PruefZeilenFehler(
                "%s: kein lesbarer Prüf-Kommentar für diesen Plan-Pfad" % station)
    return "\n\n".join(texte)


def _pruef_kommentar_station(state, station, erwarteter_pruefwert):
    """(kommentar_id, block_grund) am Ende der Station `kontra` bzw. `treue`."""
    try:
        kommentar_id = _pruef_kommentar_senden(state, station, erwarteter_pruefwert)
        if not kommentar_id:
            raise _pruef_zeilen.PruefZeilenFehler("Kommentar-ID fehlt nach dem Versand")
        return kommentar_id, None
    except (SystemExit, Exception) as exc:  # noqa: BLE001 — fail-closed
        grund = ("Prüf-Kommentar der Station %s nicht am Ticket gespeichert (%s) — "
                 "benanntes Ende vor dem Bau. Nachsenden mit "
                 "`python scripts/ticket_sitzung.py pruefung <nr>`; "
                 "danach die Station erneut starten (Doppel-Schutz)." % (station, exc))
        sys.stderr.write("[PRUEF-KOMMENTAR] ⛔ %s\n" % grund)
        return None, grund


def _kontra_angriffe_laden(state):
    pfad = _kontra_angriffe_pfad(state)
    try:
        daten = json.loads(pfad.read_text(encoding="utf-8"))
        if not (isinstance(daten, dict) and daten.get("welle_id") == state["welle_id"]
                and daten.get("plan_papiere") == _vorfeld_plan_doc_pfade(state)
                and isinstance(daten.get("kontra_angriffe"), list)
                and all(isinstance(z, str) for z in daten["kontra_angriffe"])
                and isinstance(daten.get("kontra_report"), dict)
                and isinstance(daten.get("plan_pruefwert"), str)
                and "lauf_kennung" in daten
                and (daten["lauf_kennung"] is None or isinstance(daten["lauf_kennung"], str))
                and isinstance(daten.get("zeit"), str)):
            raise ValueError("Schema, Kennung oder Plan-Papiere stimmen nicht")
    except (OSError, UnicodeError, ValueError) as exc:
        vermerk = "keine Kontra-Angriffe vorhanden: %s (%s)" % (pfad, exc)
        sys.stderr.write("[VORFELD-KONTRA] " + vermerk + "\n")
        return {"kontra_angriffe": [], "kontra_report": None,
                "kontra_angriffe_vermerk": vermerk, "kontra_pruef_kommentar": None}
    vermerk ="Kontra-Angriffe geladen: %s (Lauf %s, Zeit %s)" % (
        pfad, daten["lauf_kennung"], daten["zeit"])
    pruefwert, grund, _anzeige = _kontra_plan_pruefwert(state)
    if pruefwert is None:
        vermerk += "; aktueller Plan-Prüfwert nicht lesbar: " + grund
    elif pruefwert != daten["plan_pruefwert"]:
        vermerk += "; Kontra-Angriffe aus älterer Plan-Fassung %s, Plan seither geändert" % (
            daten["plan_pruefwert"][:12])
    kommentar_id = daten.get("pruef_kommentar")
    if _pruef_kommentar_pflicht(state) and "pruef_kommentar" not in daten:
        # Expliziter Vor-W5-Dateivertrag: fehlendes Feld ist kein gescheiterter
        # Versand. Nur dieses Altformat darf ohne Ticket-Kommentar weiterlaufen.
        sys.stderr.write(
            "[VORFELD-KONTRA] HINWEIS: Alt-Format ohne Prüf-Kommentar-ID in %s. "
            "Nachsenden mit `python scripts/ticket_sitzung.py pruefung <nr>`; "
            "kein Block für diesen Vor-W5-Befund.\n" % pfad)
    elif _pruef_kommentar_pflicht(state) and not kommentar_id:
        grund = ("Kontra-Befund unvollständig: Prüf-Kommentar-ID fehlt in %s. "
                 "Nachsenden mit `python scripts/ticket_sitzung.py pruefung <nr>`; "
                 "danach die Kontra-Station erneut starten (Doppel-Schutz)." % pfad)
        if daten.get("pruef_kommentar_block_grund"):
            grund += " Versandfehler: " + daten["pruef_kommentar_block_grund"]
        sys.stderr.write("[VORFELD-KONTRA] ⛔ " + grund + "\n")
        return {"kontra_angriffe": [], "kontra_report": None,
                "kontra_angriffe_vermerk": grund, "kontra_pruef_kommentar": None,
                "vorfeld_block_grund": grund}
    sys.stderr.write("[VORFELD-KONTRA] " + vermerk + "\n")
    return {"kontra_angriffe": daten["kontra_angriffe"],
            "kontra_report": daten["kontra_report"],
            "kontra_angriffe_vermerk": vermerk,
            # Ohne Kommentar nur bei nicht produktiven/TEST-Laeufen verwendbar.
            "kontra_pruef_kommentar": kommentar_id}


def kontra_node(state: GraphState) -> dict:
    """W-GRAPH-WB3 — Kontra-Station als Melde-Knoten, KEIN Tor, KEIN Halt.

    Ruft `python scripts/kontra.py run --native N --plan-doc P` (P je
    plan_docs). Exit-Vertrag (W-b3-Karte / kontra.py bilde_exit_code):
      0 = mindestens ein auswertbarer Befund (auch ein zulaessiges
          'behalten') — Befund erhalten, Angriffs-Zeilen in den State,
          WEITER zu treue_node. Kein Auto-NO-GO aus dem Exit: Kontra
          ist Beweislast, kein Bau-Tor.
      1 = kein auswertbarer Befund ODER Werkzeug-/Aufruf-/IO-Fehler —
          niemals 'erfolgreich geprueft ohne Angriff': benannter Fehler-/
          Klaerungsausgang ohne Bau (END), kein stilles Gruen.
      3 = Geheimnis-Riegel — sperrt die Weitergabe (END).
    Kein zweiter interrupt-Aufruf (Halt-Guard bleibt 1)."""
    if not state.get("vorfeld_tor_scharf"):
        # Unerreichbar ueber den Graphen (`route_nach_plan` entscheidet vorher).
        # Wird der Knoten trotzdem betreten, ist die Verdrahtung kaputt — laut
        # melden statt still durchwinken (Hausmuster antwort_halt_node).
        raise RuntimeError(
            "kontra_node betreten, obwohl das Vorfeld ausgeschaltet ist — "
            "Verdrahtungsfehler (route_nach_plan fuehrt die Pruefungen nur "
            "bei einem Teil mit Vorfeld-Station dorthin)."
        )

    # Eigene Wegwerf-Datei: nur der LETZTE Kontra-Lauf darf Angriffe liefern,
    # auch wenn dieser vor der Ernte scheitert (N2, Ticket #2227).
    try:
        _kontra_angriffe_pfad(state).unlink(missing_ok=True)
    except OSError as exc:
        grund = "Kontra-Angriffe nicht ungueltig machbar: " + str(exc)
        sys.stderr.write("[VORFELD-KONTRA] " + grund + "\n")
        return {"vorfeld_block_grund": grund}

    docs = _vorfeld_plan_doc_pfade(state)
    if not docs:
        grund = ("Vorfeld (kontra_node): keine Plan-Dokumente im State — "
                 "Kontra-Pruefung ohne Plan-Doc nicht moeglich. Klaerungsausgang "
                 "ohne Bau.")
        sys.stderr.write("[VORFELD-KONTRA] ⛔ %s\n" % grund)
        return {"vorfeld_block_grund": grund}

    cmd = [sys.executable, str(KONTRA_SCRIPT), "run",
           "--native", state["native"]]
    for doc in docs:
        cmd += ["--plan-doc", doc]
    # 65-t1124 / 65-t1136: Paar bis zur Kontra-Pruefung durchreichen.
    for idx, cli, model in state.get("pruefer_override") or []:
        cmd += ["--pruefer-override", "%d=%s:%s" % (int(idx), cli, model)]
    cmd += _docwacht_notausgang_argv(state)
    cmd += _ticket_kennung_argv(state, cmd)
    cmd += _hans_go_argv(state)
    cmd += _plan_autor_argv(state)
    # #3187 W5: Fassung VOR dem Pruef-Lauf — der Kommentar gilt der gelesenen Fassung.
    pk_fp = _kontra_plan_pruefwert(state)[0] if _pruef_kommentar_pflicht(state) else None
    versuche = []
    for versuch in range(KONTRA_AUSFALL_WIEDERHOLUNGEN + 1):
        result = subprocess.run(cmd, capture_output=True, text=True,
                                encoding="utf-8", errors="replace",
                                **start_hilfe.verborgen_kwargs())
        versuche.append({"returncode": result.returncode,
                         "stdout": result.stdout, "stderr": result.stderr})
        if result.stderr:
            sys.stderr.write(result.stderr)
        stoerung = ""
        if result.returncode == 1:
            teil = _parse_report(result.stdout, result.returncode).get("gegencheck")
            stoerung = _verteiler_grund(teil.get("findings") if isinstance(teil, dict) else None)
        if (result.returncode != 1 or _docwacht_halt_zeilen(result)
                or stoerung or versuch == KONTRA_AUSFALL_WIEDERHOLUNGEN):
            break
        # Auch ein Exit 1 ohne JSON ist Ausfall; Rohtext beider Versuche bleibt
        # im Log, der letzte Befund zaehlt. Exit 3 gibt niemals Rohtext weiter.
        sys.stderr.write("[VORFELD-KONTRA] Versuch %d: %s\n" % (versuch + 1, result.stdout))
        sys.stderr.write("[VORFELD-KONTRA] Ausfall: einmal unverändert wiederholen\n")

    if result.returncode == 5:
        return _pruefrunden_halt("Kontra", result, {"kontra_returncode": 5})
    _dw_zeilen = _docwacht_halt_zeilen(result)
    if _dw_zeilen:
        return _docwacht_halt_rueckgabe("Kontra", _dw_zeilen, {"kontra_returncode": 1})
    if result.returncode == 3:
        grund = ("Kontra-Station: Geheimnis-Riegel (kontra.py Exit 3) — "
                 "sperrt die Weitergabe. Lauf endet ohne Bau.")
        sys.stderr.write("[VORFELD-KONTRA] ⛔ %s\n" % grund)
        return {"vorfeld_block_grund": grund, "kontra_returncode": 3}
    if result.returncode == 1:
        grund = ("Kontra-Station: kein auswertbarer Befund oder Werkzeug-/"
                  "Aufruf-/IO-Fehler (kontra.py Exit 1) — niemals 'erfolgreich "
                  "geprueft ohne Angriff'. Lauf endet nach einer Wiederholung ohne Bau.")
        report = _parse_report(result.stdout, result.returncode)
        kontingent_text = _kontingent_ausfall_text(report.get("gegencheck"))
        if kontingent_text:
            grund += " " + kontingent_text
        if stoerung:
            grund = _verteiler_block_text("Kontra-Station", stoerung)
        sys.stderr.write("[VORFELD-KONTRA] Letzter Versuch: %s\n" % result.stdout)
        sys.stderr.write("[VORFELD-KONTRA] ⛔ %s\n" % grund)
        return {"vorfeld_block_grund": grund, "kontra_returncode": 1,
                "kontra_versuche": versuche}
    if result.returncode != 0:
        # Undokumentierter Exit: fail-closed wie ein Werkzeugfehler enden,
        # nie als Erfolg durchlassen (kein Exit-basiertes Auto-Urteil).
        grund = ("Kontra-Station: undokumentierter Exit %s (kontra.py-Vertrag "
                 "kennt 0/1/3) — fail-closed ohne Bau."
                 % result.returncode)
        sys.stderr.write("[VORFELD-KONTRA] ⛔ %s\n" % grund)
        return {"vorfeld_block_grund": grund,
                "kontra_returncode": result.returncode}

    report = _parse_report(result.stdout, result.returncode)
    if "parse_fehler" in report:
        # Exit 0 ohne lesbares JSON ist ein Lesefehler auf unserer Seite —
        # benannt enden statt still gruen (der Befund waere unlesbar verloren).
        grund = ("Kontra-Station: Exit 0, aber der JSON-Befund ist nicht "
                 "lesbar (%s) — fail-closed ohne Bau."
                 % report.get("parse_fehler"))
        sys.stderr.write("[VORFELD-KONTRA] ⛔ %s\n" % grund)
        return {"vorfeld_block_grund": grund, "kontra_returncode": 0}

    # Exit 0: Befund erhalten. Angriffs-Zeilen aus den ok-Pruefern ernten
    # (Form, kein Inhaltsurteil) — gemeinsam mit `auswertbar` und `run_status`
    # auswerten laut Karte; kein automatisches NO-GO aus dem Exit.
    angriffe = []
    gegencheck_teil = report.get("gegencheck")
    findings = gegencheck_teil.get("findings") \
        if isinstance(gegencheck_teil, dict) else None
    for finding in findings or []:
        if not isinstance(finding, dict):
            continue
        if finding.get("run_status") != "ok":
            continue
        angriffe += _kontra_angriffs_zeilen(finding.get("raw_output"))
    sys.stderr.write(
        "[VORFELD-KONTRA] ✅ Kontra-Befund erhalten (auswertbar=%s, "
        "Angriffs-Zeilen=%d) — Beweislast, kein Tor; weiter zur Treue.\n"
        % (report.get("auswertbar"), len(angriffe)))
    lauf_id, _log = _pruef_zeilen.lauf_aus_stdout(sys.stdout)
    pruefwert, fp_grund, _anzeige = _kontra_plan_pruefwert(state)
    if pruefwert is None:
        grund = "Kontra-Angriffe ohne Plan-Prüfwert nicht ablegbar: " + fp_grund
        sys.stderr.write("[VORFELD-KONTRA] " + grund + "\n")
        return {"vorfeld_block_grund": grund, "kontra_returncode": 0,
                "kontra_report": report, "kontra_angriffe": angriffe,
                "kontra_versuche": versuche}
    pk_id, pk_grund = None, None
    if _pruef_kommentar_pflicht(state):
        pk_id, pk_grund = _pruef_kommentar_station(
            dict(state, kontra_report=report, kontra_angriffe=angriffe), "kontra", pk_fp)
    from utils import atomic_write_json
    try:
        atomic_write_json(_kontra_angriffe_pfad(state), {
            "welle_id": state["welle_id"], "lauf_kennung": lauf_id,
            "zeit": datetime.now(timezone.utc).isoformat(),
            "plan_papiere": docs, "plan_pruefwert": pruefwert,
            "kontra_angriffe": angriffe,
            "kontra_report": report, "versuche": versuche,
            "pruef_kommentar": pk_id,
            # Ein gescheiterter Versand bleibt unvollstaendig — auch fuer Teil-Laeufe.
            "pruef_kommentar_block_grund": pk_grund,
        }, caller_hint="graph-kontra-angriffe")
    except (OSError, UnicodeError) as exc:
        grund = "Kontra-Angriffe nicht ablegbar: " + str(exc)
        sys.stderr.write("[VORFELD-KONTRA] " + grund + "\n")
        return {"vorfeld_block_grund": grund, "kontra_returncode": 0,
                "kontra_report": report, "kontra_angriffe": angriffe,
                "kontra_versuche": versuche}
    rueck = {"kontra_returncode": 0, "kontra_report": report,
             "kontra_angriffe": angriffe, "kontra_versuche": versuche,
             "kontra_angriffe_vermerk": None, "kontra_pruef_kommentar": pk_id}
    if pk_grund is not None:
        rueck["vorfeld_block_grund"] = pk_grund
    return rueck


def route_nach_kontra(state) -> str:
    """Reine Routen-Funktion nach dem Kontra-Knoten — mutiert NICHTS.

    Melde-Knoten: bei auswertbarem Befund IMMER weiter zur Treue
    (auch ein Angriff ist kein Auto-NO-GO); die benannten Fehler-/Klaerungs-
    ausgaenge (Exit 1/3, kein Plan-Doc, unlesbarer Befund) enden den Lauf."""
    if state.get("vorfeld_block_grund"):
        return END
    return "treue_node"


def _treue_ablage_ordner():
    """Ordner fuer die Treue-Berichtsdateien — der Wegwerf-Ort des Worktrees.

    `NamedTemporaryFile(dir=…)` legt NICHTS an; der Ordner muss also stehen.
    Fehlt er in einem frischen Auscheck-Stand, wird er hier angelegt (derselbe
    Grund wie bei `_checkpoint_db_pfad`): `_runtime/` ist bis auf seinen
    Platzhalter ignoriert und existiert dort nicht zwangslaeufig."""
    ordner = _wurzeln.runtime_pfad(REPO_ROOT)
    ordner.mkdir(parents=True, exist_ok=True)
    return ordner


def _treue_papier_fehler(state) -> Optional[str]:
    """E5: zwei ausdrueckliche Angaben, auch ohne Konzept ('keins')."""
    fehlt = [feld for feld in ("konzept_doc", "hauptplan_doc")
             if not isinstance(state.get(feld), str) or not state[feld].strip()]
    if fehlt:
        return "Treue-Start: Papier-Angaben fehlen: " + ", ".join(fehlt) + "; kein Konzept = keins."
    return None


def _treue_vermerk_aus(report):
    """(anzahl, vermerk) — die LAUTE Zeile, fuer BEIDE Enden des Knotens.

    Eine Quelle: Normalweg und Start-Abbruch (E3) zeigen denselben Wortlaut.
    """
    anzahl = report["geprueft_von"]
    vermerk = "Treue-Prüfung: geprüft von " + anzahl
    if anzahl == "1 von 2":
        vermerk += " — es gibt keinen Haupt-Befund, die eine Antwort ist ein ungeprüfter Einzelhinweis"
    elif anzahl == "0 von 2":
        vermerk += " — keine Treue-Prüfung erfolgt"
    if report.get("grundlage_vermerk") is not None:
        vermerk += "\n" + report["grundlage_vermerk"]
    return anzahl, vermerk


def _treue_bericht_ablegen(state, cmd, versuche) -> str:
    """Exklusiv neue UTF-8-Datei, nie vorhandene Befunde ueberschreiben.

    Gibt den Pfad zurueck; `OSError`/`UnicodeError` reisen weiter, der Aufrufer
    nennt sie laut. Zwei Aufrufer: Normalweg und Start-Abbruch (E3) — auch ein
    abgebrochener Lauf hat bezahlte Antworten, sie gehoeren in dieselbe Ablage.
    """
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                                     dir=_treue_ablage_ordner(),
                                     prefix=state["welle_id"] + "_treue_",
                                     suffix=".json", delete=False) as fh:
        json.dump({"argv": cmd, "versuche": versuche}, fh, ensure_ascii=False, indent=2)
        return fh.name


def _treue_halt(grund, **extra):
    sys.stderr.write("[VORFELD-TREUE] " + grund + "\n")
    return {"vorfeld_block_grund": grund, **extra}


def treue_node(state: GraphState) -> dict:
    """T1–T5: EIN vorhandener Motor, einmal identisch wiederholen bei Ausfall.

    Zwei Pruefer x (Start + eine Wiederholung) = maximal vier Modell-Laeufe
    (F6). Keine eigene Zeitgrenze, keine Antwortbewertung, kein Prueferwechsel
    wegen Ausfall. Letzter Stand zaehlt; alle Versuche bleiben vollstaendig —
    auch ein Start-Abbruch beendet den Weg ueber den Halt, legt seinen Bericht
    aber wie der Normalweg ab (E3) und meldet Pfad und Prueferzahl.
    """
    if not state.get("vorfeld_tor_scharf"):
        raise RuntimeError("treue_node ohne scharfes Vorfeld — Verdrahtungsfehler.")
    fehler = _treue_papier_fehler(state)
    if fehler:
        return _treue_halt(fehler)
    basis = Path(plan_wurzel(state))
    docs = []
    for feld in ("konzept_doc", "hauptplan_doc"):
        roh = state[feld]
        if feld == "konzept_doc" and roh == "keins":
            docs.append(roh)
        else:
            p = Path(roh)
            docs.append(str(p) if p.is_absolute() else str(basis / p))

    import kontra

    wellen = []
    for roh in state.get("plan_docs") or []:
        p = Path(roh)
        papier = p if p.is_absolute() else basis / p
        status, haupt_pfad, _haupt_text, grund = kontra.loese_hauptplan_auf(papier)
        if status not in ("kein_wellenplan", "aufgeloest"):
            return _treue_halt(grund)
        if status == "aufgeloest":
            wellen.append((papier, haupt_pfad))
    if len(wellen) > 1:
        return _treue_halt("mehrere Wellen-Pläne in plan_docs: "
                           + ", ".join(str(w[0]) for w in wellen))
    hauptplan_doc = docs[1]
    if wellen:
        papier, haupt_pfad = wellen[0]
        if os.path.normcase(os.path.realpath(hauptplan_doc)) != os.path.normcase(os.path.realpath(haupt_pfad)):
            return _treue_halt(
                "Hauptplan-Angabe widerspricht dem Kopf des Wellen-Plans %s: %s statt %s"
                % (papier, hauptplan_doc, haupt_pfad))
        docs[1] = str(papier)

    if docs[0] == "keins":
        import gate_vorflug
        try:
            text = Path(hauptplan_doc).read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            return _treue_halt("Treue-Start: Hauptplan nicht lesbar: " + str(exc))
        sauber = gate_vorflug._HTML_KOMMENTAR_RE.sub("", gate_vorflug._text_ohne_code_fences(text))
        block = gate_vorflug._ziel_karte_block(sauber)
        if block is not None and gate_vorflug._STUFE_KLEIN_RE.search(block):
            vermerk = "Treue-Prüfung entfällt, Stufe klein — " + block.strip()
            sys.stderr.write("[VORFELD-TREUE] " + vermerk + "\n")
            return {"treue_vermerk": vermerk, "treue_geprueft_von": None,
                    "treue_returncode": None, "treue_report": None,
                    "treue_berichte": None, "treue_platz0_modell": None,
                    "treue_ausfall_vermerk": None,
                    "treue_ausfall_ueberholt": None, "treue_entfaellt_grund": vermerk}
        if block is None:
            # E4 (Akte 47, Fall 56-t970; WFB-TREUE-01 unveraendert): fehlt das
            # Feld, bricht es laut ab - kein stiller Ersatz. `kontra.py treue`
            # laeuft nicht.
            grund = ("Ziel-Karte fehlt — für eine Einzel-Welle ohne Konzept die "
                     "Zeile „entfällt, Stufe klein, weil …“ eintragen (%s)" % hauptplan_doc)
            sys.stderr.write("[VORFELD-TREUE] " + grund + "\n")
            return {"vorfeld_block_grund": grund}

    cmd = [sys.executable, str(KONTRA_SCRIPT), "treue", "--native", state["native"],
           "--plan-doc", docs[0], "--plan-doc", docs[1]]
    cmd += _plan_autor_argv(state)
    for eintrag in state.get("pruefer_override") or []:
        idx, cli, model = eintrag
        cmd += ["--pruefer-override", "%d=%s:%s" % (int(idx), cli, model)]
    cmd += _docwacht_notausgang_argv(state)
    cmd += _ticket_kennung_argv(state, cmd)
    cmd += _hans_go_argv(state)
    # #3187 W5: Fassung VOR dem Pruef-Lauf — der Kommentar gilt der gelesenen Fassung.
    pk_fp = _kontra_plan_pruefwert(state)[0] if _pruef_kommentar_pflicht(state) else None
    versuche = []
    for versuch in range(2):
        try:
            result = subprocess.run(cmd, capture_output=True, text=True,
                                    encoding="utf-8", errors="replace")
        except OSError as exc:
            return _treue_halt("Treue-Werkzeug konnte nicht starten: " + str(exc))
        rc = result.returncode
        if rc == 5:
            return _pruefrunden_halt("Treue", result, {"treue_returncode": 5})
        if result.stderr:
            sys.stderr.write(result.stderr)
        _dw_zeilen = _docwacht_halt_zeilen(result)
        if _dw_zeilen:
            # Benannter Halt, kein Ausfall: KEINE Wiederholung (BW5-8).
            return _docwacht_halt_rueckgabe("Treue", _dw_zeilen, {"treue_returncode": rc})
        try:
            report = json.loads(result.stdout)
        except (json.JSONDecodeError, TypeError):
            report = None
        grund = None
        if rc == 3:
            grund = "Treue-Station: Geheimnis-Riegel (Exit 3), Ende ohne Halt/Bau."
        elif rc not in (0, 1, 2):
            grund = "Treue-Station: undokumentierter Exit %s, Ende ohne Halt/Bau." % rc
        elif (rc == 1 and isinstance(report, dict) and report.get("verb") == "treue"
              and report.get("geprueft_von") == "0 von 2" and report.get("pruefer") == []
              and (_kontingent_ausfall_text(report) or report.get("keine_zweite_familie")
                   or report.get("sperr_grund"))):
            # Kein Pruefer gestartet: bekannter Halt (Kontingent, Sperr-Ursache oder
            # Ausschluesse), kein defektes JSON und kein aussichtsloser zweiter Aufruf.
            bilanz = report.get("keine_zweite_familie")
            teile = ([_kontingent_ausfall_text(report)] if _kontingent_ausfall_text(report)
                     else [report.get("sperr_grund"),
                           bilanz and gegencheck.zweite_familie_text(bilanz)])
            grund = "Treue-Station: " + "; ".join(
                filter(None, teile + [report.get("familien_hinweis")]))
            extra = {}
            if versuche:
                vorher = versuche[-1]["report"]
                grund += "; geantwortet im vorherigen Versuch: " + vorher["geprueft_von"]
                for p in vorher["pruefer"]:
                    if p["abbruch_grund"] is not None or not p["auswertbar"]:
                        grund += "; Platz %s (%s): %s\n%s" % (
                            p["platz"], p["model"], p["abbruch_grund"], p["raw_output"])
                versuche.append({"returncode": rc, "report": report,
                                 "stdout": result.stdout, "stderr": result.stderr})
                try:
                    berichte = _treue_bericht_ablegen(state, cmd, versuche)
                except (OSError, UnicodeError) as exc:
                    berichte = None
                    grund += " — Treue-Berichte nicht vollständig ablegbar: " + str(exc)
                else:
                    sys.stderr.write("[VORFELD-TREUE] Berichte: %s\n" % berichte)
                extra["treue_berichte"] = berichte
            return _treue_halt(grund, treue_returncode=rc, treue_report=report,
                               treue_geprueft_von="0 von 2", **extra)
        elif not (isinstance(report, dict) and report.get("verb") == "treue"
                  and report.get("geprueft_von") in ("0 von 2", "1 von 2", "2 von 2")
                  and isinstance(report.get("pruefer"), list)
                  and len(report["pruefer"]) == 2
                  and all(isinstance(p, dict) and p.get("platz") == platz
                          and isinstance(p.get("model"), str)
                          and isinstance(p.get("auswertbar"), bool)
                          and "abbruch_grund" in p and "raw_output" in p
                          and (p["abbruch_grund"] is None or isinstance(p["abbruch_grund"], str))
                          and (p["raw_output"] is None or isinstance(p["raw_output"], str))
                          for platz, p in enumerate(report["pruefer"]))):
            # E4 (Akte 47): die Ursache aus `kontra.py` (FEHLER-Zeilen auf stderr)
            # steht im Kopf des Grundes, nicht nur im angehängten Rohtext.
            ursache = " ".join(z.strip() for z in (result.stderr or "").splitlines()
                               if z.startswith("FEHLER:"))
            grund = ("Treue-Station: Exit %s ohne gültigen JSON-Befund%s, Ende ohne Halt/Bau."
                     % (rc, " (" + ursache + ")" if ursache else ""))
        elif report["geprueft_von"] != {0: "2 von 2", 1: "0 von 2", 2: "1 von 2"}[rc]:
            grund = "Treue-Station: Exit und Prüferzahl widersprechen sich, Ende ohne Halt/Bau."
        elif report["geprueft_von"] != "%s von 2" % sum(p["auswertbar"] for p in report["pruefer"]):
            grund = "Treue-Station: Prüferzahl und Platz-Befunde widersprechen sich, Ende ohne Halt/Bau."
        if grund is not None:
            grund += "\n" + result.stdout + "\n" + result.stderr
            sys.stderr.write("[VORFELD-TREUE] " + grund + "\n")
            return {"vorfeld_block_grund": grund, "treue_returncode": rc}
        versuche.append({"returncode": rc, "report": report,
                         "stdout": result.stdout, "stderr": result.stderr})
        stoerung = _verteiler_grund(report["pruefer"])
        if stoerung:
            grund = _verteiler_block_text("Treue-Station", stoerung)
            try:
                grund += " Berichte: %s" % _treue_bericht_ablegen(state, cmd, versuche)
            except (OSError, UnicodeError) as exc:
                grund += " Treue-Berichte nicht vollständig ablegbar: " + str(exc)
            return _treue_halt(grund, treue_returncode=rc, treue_report=report,
                               treue_geprueft_von=report["geprueft_von"])
        start_abbrueche = [p for p in report["pruefer"]
                          if p.get("adapter_exit") in (2, 5) and p.get("returncode") is None]
        if start_abbrueche:
            # E3: kein Wiederholen (der Abbruch ist deterministisch), aber der
            # bezahlte Lauf bleibt belegt. Der frueher frueh zurueckgegebene
            # Block uebersprang die Ablage — die Antwort des erfolgreichen
            # Pruefers landete in keiner Berichtsdatei (Audit #3120, Einwand 1).
            anzahl, vermerk = _treue_vermerk_aus(report)
            ablage_fehler = None
            try:
                berichte = _treue_bericht_ablegen(state, cmd, versuche)
            except (OSError, UnicodeError) as exc:
                # Die Ablage scheitert — der Haltgrund behaelt trotzdem den
                # Start-Abbruch und nennt den Ablagefehler dazu, statt ihn zu
                # ersetzen (sonst waere die Ursache wieder weg).
                berichte = None
                ablage_fehler = "Treue-Berichte nicht vollständig ablegbar: " + str(exc)
            gruende = ["Platz %s %s/%s: %s; %s\n%s" %
                       (p["platz"], p.get("cli"), p["model"], p["abbruch_grund"],
                        p.get("note"), p["raw_output"])
                       for p in start_abbrueche]
            grund = "Treue-Station: Start-Abbruch vor dem Senden; keine Wiederholung: " + "; ".join(gruende)
            if _kontingent_ausfall_text(report):
                grund += "; " + _kontingent_ausfall_text(report)
            if len(start_abbrueche) == len(report["pruefer"]):
                grund = "KONSTRUKTIONSFEHLER: " + grund
            if ablage_fehler:
                grund += " — " + ablage_fehler
                sys.stderr.write("[VORFELD-TREUE] " + grund + "\n")
            else:
                sys.stderr.write("[VORFELD-TREUE] %s\nBerichte: %s\n" % (grund, berichte))
            return {"vorfeld_block_grund": grund, "treue_returncode": rc,
                    "treue_report": report, "treue_geprueft_von": anzahl,
                    "treue_vermerk": vermerk, "treue_berichte": berichte,
                    "treue_platz0_modell": report["pruefer"][0]["model"]}
        if rc == 0 or versuch == 1:
            break
        sys.stderr.write("[VORFELD-TREUE] Ausfall: einmal unverändert wiederholen (beide Prüfer).\n")

    anzahl, vermerk = _treue_vermerk_aus(report)
    ausfaelle = []
    for v in versuche:
        for p in v["report"]["pruefer"]:
            if p["abbruch_grund"] is not None or not p["auswertbar"]:
                ausfaelle.append("Platz %s (%s): %s\n%s" %
                                (p["platz"], p["model"], p["abbruch_grund"], p["raw_output"]))
    if anzahl != "2 von 2" and _kontingent_ausfall_text(report):
        ausfaelle.append(_kontingent_ausfall_text(report))
    ausfall = "\n".join(ausfaelle)
    try:
        berichte = _treue_bericht_ablegen(state, cmd, versuche)
    except (OSError, UnicodeError) as exc:
        return _treue_halt("Treue-Berichte nicht vollständig ablegbar: " + str(exc),
                           treue_returncode=rc)
    sys.stderr.write("[VORFELD-TREUE] %s\n%s\nBerichte: %s\n" % (vermerk, ausfall, berichte))
    rueck = {"treue_returncode": rc, "treue_report": report,
             "treue_geprueft_von": anzahl, "treue_vermerk": vermerk,
             "treue_berichte": berichte, "treue_platz0_modell": report["pruefer"][0]["model"],
             "treue_ausfall_vermerk": ausfall,
             "treue_ausfall_ueberholt": anzahl == "2 von 2", "treue_entfaellt_grund": None,
             "treue_pruef_kommentar": None}
    if _pruef_kommentar_pflicht(state):
        pk_id, pk_grund = _pruef_kommentar_station({**state, **rueck}, "treue", pk_fp)
        rueck["treue_pruef_kommentar"] = pk_id
        if pk_grund is not None:
            rueck["vorfeld_block_grund"] = pk_grund
    return rueck


# --------------------------------------------------------------------------- #
# W-GRAPH-KNOTEN-STEUERUNG-1 E2 (R11) — der EINE dynamische Antwort-Halt.
# --------------------------------------------------------------------------- #
ANTWORT_HALT_KNOTEN = "antwort_halt_node"

#: Der Fortsetz-Marke am Antwort-Halt: das Set beantwortet die Angriffe/Lücken
#: als Nachtrag im Pruef-Kommentar am Ticket (#3187 W5), nicht im Plan.
#: Das Wort bestätigt genau das. Alles andere
#: (inkl. `go:<fp>`-Anhang — der gehört an den statischen Profil-Halt vor dem
#: Bau) beendet den Lauf benannt ohne Gegencheck.
ANTWORT_HALT_JA = BAU_GO_JA = "go"


def _treue_luecken_zeilen(treue_report) -> list:
    """Reine Lese-Funktion: die Lücken-Zeilen der auswertbaren Treue-Antworten.

    Tabellen-Urteile werden normalisiert, Einträge der Lückenliste ergänzt.
    Gleiche Aussagen/Referenzen in Tabelle und Liste zählen je Prüfer einmal;
    der zurückgegebene Wortlaut bleibt erhalten. Kein Inhaltsurteil."""
    zeilen = []
    if not isinstance(treue_report, dict):
        return zeilen

    def normalisiert(text):
        text = re.sub(r"[*_`#]", "", text).strip().casefold()
        return " ".join(text.split()).rstrip(".:;,!? ")

    def aussage_schluessel(text):
        text = normalisiert(text)
        referenz = re.match(r"^[a-z]+\d+[a-z]*(?=\b|:)", text)
        return referenz.group() if referenz else text

    for pruefer in treue_report.get("pruefer") or []:
        if not isinstance(pruefer, dict) or not pruefer.get("auswertbar"):
            continue
        roh = pruefer.get("raw_output")
        if not isinstance(roh, str):
            continue
        tabellen = []
        listen = []
        in_liste = False
        for line in roh.splitlines():
            spalten = [s.strip() for s in line.strip().strip("|").split("|")]
            if line.count("|") >= 3 and len(spalten) >= 3:
                urteil = normalisiert(spalten[-1])
                urteil = re.sub(r"\s*\([^()]*\)$", "", urteil).rstrip(".:;,!? ")
                if urteil == "lücke" and spalten[0]:
                    tabellen.append((normalisiert(spalten[0]), line.strip()))
            kopf = re.match(r"^(?:gesonderte\s+)?lückenliste\b\s*:?(.*)$",
                            re.sub(r"[*_`#]", "", line).strip(), re.IGNORECASE)
            if kopf:
                in_liste = True
                rest = normalisiert(kopf.group(1))
                leer_kopf = re.match(r"^(?:keine(?: lücken)?|entfällt)[.;]\s*(.*)$",
                                     kopf.group(1).strip(), re.IGNORECASE)
                if leer_kopf:
                    folge = leer_kopf.group(1)
                    signal = re.search(
                        r"\b(?:aber|jedoch|allerdings|außer|ausgenommen|bis auf|"
                        r"fehl\w*|ungedeckt|ausgelassen|weggelassen|gestrichen|"
                        r"vergessen|entfallen|ausnahme|abgesehen|ohne|[a-z]+\d+[a-z]*)\b|"
                        r"\b(?:steht|stehen|stand|standen)\s+nicht\b|"
                        r"\boffen(?:e|en)?\b(?!\s+lücken?\b)|"
                        r"\bnicht\s+(?:abgedeckt|gedeckt|enthalten|geliefert|"
                        r"übernommen|umgesetzt|eingearbeitet|erfüllt)\b",
                        folge, re.IGNORECASE)
                    # Jeder Teilsatz muss selbst verneinen; Klammer-Inhalt
                    # (z. B. u. a., Z. 425) erzeugt dabei keine Teilsaetze.
                    tiefe = 0
                    saetze = []
                    anfang = 0
                    for i, zeichen in enumerate(folge):
                        if zeichen == "(":
                            tiefe += 1
                        elif zeichen == ")":
                            tiefe = max(0, tiefe - 1)
                        elif tiefe == 0 and zeichen in ".!?;,":
                            saetze.append(folge[anfang:i])
                            anfang = i + 1
                    saetze.append(folge[anfang:])
                    alle_verneint = all(
                        re.search(r'(?:\bkein(?:e|en)?\s+(?:\w+\s+){0,2}["„“”»«]*lücken?\b|'
                                  r'\bnicht\s+als\s+["„“”»«]*lücken?\b)'
                                  r'["„“”»«]?(?:-Urteil)?'
                                  r'(?:\s+(?:gegen sie gewertet|gewertet|festgestellt|gefunden|vorhanden))?\s*$',
                                  s, re.IGNORECASE)
                        or re.fullmatch(
                            r'(?:sie sind unter|siehe|vgl|verweis auf)\s*'
                            r'["„“”»«]*freie befunde["„“”»«]*\s*(?:aufgeführt)?',
                            s.strip(), re.IGNORECASE)
                        for s in saetze if s.strip(' "„“”»«'))
                    if not signal and alle_verneint:
                        continue
                if rest and rest not in ("keine", "keine lücken", "entfällt", "—", "-"):
                    listen.append((normalisiert(rest), line.strip()))
                continue
            if not in_liste or not line.strip():
                continue
            eintrag = re.match(r"^\s*(?:[-+*]|\d+[.)])\s+(.+)$", line)
            if eintrag:
                text = normalisiert(eintrag.group(1))
                if text not in ("keine", "keine lücken", "entfällt", "—", "-"):
                    listen.append((text, line.strip()))
            else:
                # Eine neue Rubrik beendet die Liste, eingerückter Folgetext nicht.
                if not line[:1].isspace():
                    in_liste = False
        gesehen = set()
        for schluessel, line in tabellen + listen:
            schluessel = aussage_schluessel(schluessel)
            if any(schluessel == alt or schluessel.startswith(alt + ":")
                   or schluessel.startswith(alt + " ") for alt in gesehen):
                continue
            gesehen.add(schluessel)
            zeilen.append(line)
    return zeilen


def _treue_offene_punkte(treue_report) -> list:
    """Reine Lese-Funktion: alle offenen Treue-Punkte am Antwort-Halt.

    Lücken-Zeilen wie bisher, dazu zwei Punkte, die sonst als „keine offenen
    Punkte" gelesen würden (T1268): (a) ein Prüfer-NO-GO ohne jede benannte
    Lücke; (b) weniger als zwei gültige Treue-Urteile. Lief die Treue nicht
    (kein Bericht, z. B. Stufe klein), gibt es keinen Treue-Punkt. Fehlt in
    einem vorhandenen Bericht die Prüferzahl, gilt das als nicht geprüft.
    Das NO-GO liest nur das Anzeige-Feld `verdikt_motor_nur_anzeige` (der
    Treue-Lauf selbst wertet kein GO/NO-GO) — es ist die einzige Quelle im
    Zustand."""
    luecken = _treue_luecken_zeilen(treue_report)
    if not isinstance(treue_report, dict):
        return luecken
    pruefer = [p for p in (treue_report.get("pruefer") or []) if isinstance(p, dict)]
    punkte = list(luecken)
    anzahl = treue_report.get("geprueft_von")
    if anzahl != "2 von 2":
        if isinstance(anzahl, str) and re.fullmatch(r"[0-2] von 2", anzahl):
            text = "Treue: geprüft von " + anzahl
        else:
            text = "Treue: nicht geprüft (Prüferzahl fehlt oder ist ungültig im Bericht)"
        ausfaelle = ["Platz %s (%s): %s" % (p.get("platz"), p.get("model"),
                                           p.get("abbruch_grund") or "nicht auswertbar")
                     for p in pruefer
                     if p.get("abbruch_grund") is not None or not p.get("auswertbar")]
        if ausfaelle:
            text += " — Ausfall: " + "; ".join(ausfaelle)
        punkte.append(text)
    for p in pruefer:
        urteil = p.get("verdikt_motor_nur_anzeige")
        ist_nogo = (isinstance(urteil, str) and urteil.strip().upper()
                    .replace("_", "-").replace(" ", "-") == "NO-GO")
        # Je Prüfer: nennt er selbst Lücken, steht er schon dort (kein Doppel).
        if p.get("auswertbar") and ist_nogo                 and not _treue_luecken_zeilen({"pruefer": [p]}):
            roh = p.get("raw_output")
            begruendung = " ".join(roh.split())[:300] if isinstance(roh, str) else ""
            punkte.append("Treue: NO-GO ohne benannte Lücke — Platz %s (%s)%s"
                          % (p.get("platz"), p.get("model"),
                             ": " + begruendung if begruendung else ""))
    return punkte


def _antwort_nachtrag_hinweis(state) -> str:
    """REINE Funktion: wie am Antwort-Halt geantwortet wird (Frage, Grund, Meldung)."""
    treffer = re.fullmatch(r"ticket-(\d+)", str(state.get("welle_id") or ""))
    ids = ", ".join(
        "%s %s" % (name, state.get(feld) or "ohne ID aus diesem Lauf")
        for name, feld in (("Kontra", "kontra_pruef_kommentar"),
                           ("Treue", "treue_pruef_kommentar")))
    return ("Antwort als Nachtrag: `python scripts/ticket_sitzung.py pruefung %s "
            "--kommentar <id> --antwort-datei <datei>` (Kommentar-IDs: %s); der Plan "
            "wird dafür nicht geändert; eine inhaltliche Plan-Korrektur ist eine neue "
            "Fassung" % (treffer.group(1) if treffer else "<nr>", ids))


def _antwort_halt_frage(state) -> dict:
    """REINE Funktion: die Frage am Antwort-Halt (Beweislast-Stand).

    Zeigt jeden Kontra-Angriff, jede Treue-Lücke und den Treue-Berichtspfad —
    Antworten muss das Set, nicht Hans (R11). Kein Schreiben, keine
    Nebenwirkung (der Knoten läuft beim Fortsetzen von vorn an)."""
    return {
        "frage": ("Offene Kontra-Angriffe oder Treue-Lücken: das Set "
                  "muss sie beantworten. %s. Bestätige mit '%s' — dann läuft "
                  "der Plan-Gegencheck im selben Faden."
                  % (_antwort_nachtrag_hinweis(state), BAU_GO_JA)),
        "welle_id": state.get("welle_id"),
        "kontra_pruef_kommentar": state.get("kontra_pruef_kommentar"),
        "treue_pruef_kommentar": state.get("treue_pruef_kommentar"),
        "set_id": state.get("set_id"),
        "kontra_angriffe": state.get("kontra_angriffe") or [],
        "kontra_angriffe_vermerk": state.get("kontra_angriffe_vermerk"),
        "treue_luecken": _treue_offene_punkte(state.get("treue_report")),
        "treue_geprueft_von": state.get("treue_geprueft_von"),
        "treue_berichte": state.get("treue_berichte"),
        "treue_vermerk": state.get("treue_vermerk"),
        "treue_platz0_modell": state.get("treue_platz0_modell"),
        "treue_ausfall_vermerk": state.get("treue_ausfall_vermerk"),
        "fortsetzen_mit": "--fortsetzen go (vollstaendige Befehlszeile mit allen "
                          "Start-Angaben: python scripts/graph_starter.py status)",
    }


def _offene_beweislast_punkte(state) -> tuple:
    """Rein: (kontra_angriffe, treue_luecken) — der Halt-Grimm der R11."""
    angriffe = state.get("kontra_angriffe") or []
    luecken = _treue_offene_punkte(state.get("treue_report"))
    return list(angriffe), luecken


#: Bezeichnung des Rueckwegs aus dem Plan-Gegencheck (W-GRAPH-NOGO-LESER-1):
#: der Graph erkennt Text, nicht Begruendetheit — das Urteil trifft das Set.
#: SYS-GRAPH-PFLEGE-01 E7: derselbe Rueckweg traegt auch ein reines Parser-NO-GO
#: (ohne jeden Text) - derselbe Anlass, derselbe Halt-Knoten, nicht bindend.
URTEIL_HALT_ANLASS = "NO-GO mit Begründungstext — Router-Urteil (WFB-PLAN-01)"
BEISPIEL_HALT_ANLASS = "Beispiel-Abnahme (WFB-BEISPIELE-01)"
# Wert 1 · WFB-PLAN-01 Regel 6 · unveraenderter Prueftext wird einmal wiederholt.
BEISPIEL_AUSFALL_WIEDERHOLUNGEN = 1
# Wert 20000 Zeichen · gegencheck.py RAW_OUTPUT_MAX · darueber mit Kuerzungsvermerk.
BEISPIEL_ROHTEXT_MAX = 20000


def _beispiel_bau_ziel(state):
    import graph_teile as _teile
    if state.get("beispiel_lauf") and _teile.station_lief(state.get("teil"), "bau"):
        return "beispiel_node"
    return "build_node"


def _beispiel_plan_bloecke(wurzel, docs, welle_id=None, basis_ordner=None, texte=None):
    import gate_vorflug
    eigene_nr = _beispiel_ticket_nr(welle_id)
    bloecke = []
    for doc in docs or []:
        text = (texte[str(doc)] if texte is not None
                else (Path(wurzel) / doc).read_text(encoding="utf-8"))
        for block in gate_vorflug.beispiel_bloecke(
                text, str(wurzel if basis_ordner is None else basis_ordner)):
            _, nummern = _beispiel_block_zuordnung(text, block)
            if _beispiel_block_ist_fremd(eigene_nr, nummern):
                continue
            bloecke.append((str(doc), block))
    return bloecke


def _beispiel_lauf_erkennen(plan_wurzel, plan_docs, beispiel_auftrag, welle_id=None,
                            test_basis=None) -> bool:
    import gate_vorflug
    if beispiel_auftrag:
        return True
    try:
        return any(b["test_zeilen"] and gate_vorflug.beispiel_block_klassifizieren(b) in ("entwurf", "gueltig", "abweichung")
                   for _, b in _beispiel_plan_bloecke(
                       plan_wurzel, plan_docs, welle_id, basis_ordner=test_basis))
    except (OSError, UnicodeError) as exc:
        # Ein Lesefehler belegt keinen Beispiel-Entwurf. Die bestehenden
        # Plan-/Freigabe-Tore bleiben fuer unlesbare Plaene zustaendig;
        # insbesondere darf ein Alt-Lauf nicht in die neue Kette geraten.
        sys.stderr.write("[BEISPIEL] Erkennung nicht moeglich: %s; "
                         "keine Beispiel-Kette automatisch aktiviert.\n" % exc)
        return False


def _beispiel_start_fehler(args, docs):
    """Alle neuen Angaben vor einer Wirkung vollstaendig pruefen."""
    auftrag = args.beispiel_auftrag
    if not auftrag:
        if args.beispiel_test or args.beispiel_cli or args.beispiel_model:
            return "--beispiel-test/--beispiel-cli/--beispiel-model ohne --beispiel-auftrag"
        return None
    if not Path(auftrag).is_file():
        return "--beispiel-auftrag: Datei existiert nicht (%s)" % auftrag
    if args.workspace_root is not None:
        return "--beispiel-auftrag mit --workspace-root: Fremd-Werkstück nicht Teil dieser Etappe"
    if not args.beispiel_test:
        return "--beispiel-auftrag ohne --beispiel-test"
    for roh in args.beispiel_test:
        p = Path(roh)
        if (p.is_absolute() or ".." in p.parts or not p.parts or p.parts[0] != "tests"
                or not p.name.startswith("test_") or p.suffix != ".py"
                or not (REPO_ROOT / p).resolve().is_relative_to(REPO_ROOT.resolve())):
            return "Ungültiger --beispiel-test: %s" % roh
    if not args.beispiel_cli or not args.beispiel_model:
        return "--beispiel-auftrag ohne --beispiel-cli/--beispiel-model"
    if not docs:
        return "--beispiel-auftrag ohne Plan-Dokument"
    if (model_registry.startname(args.beispiel_model).casefold()
            == model_registry.startname(str(args.build_model or "")).casefold()):
        return "Test-Schreiber-Modell = Bau-Modell"
    return None


def _beispiel_halt_frage(state):
    """Reine Vorlage aus dem Zustand, ohne Uhr oder Dateizugriff."""
    rueckweg = bool(state.get("beispiel_auftrag"))
    frage = {name: state.get("beispiel_" + name) for name in (
        "abnahme_ziffer", "geprueft_von", "ausfall_vermerk", "pruefer_wortlaut",
        "nogo_wortlaut", "form_hinweise", "berichte", "test_zeilen")}
    frage.update({"anlass": BEISPIEL_HALT_ANLASS,
                  "frage": "go = abnehmen und bauen (bei NO-GO mit belegter Gegenposition); "
                           + ("zurueck = an den Test-Schreiber; " if rueckweg else "")
                           + "jede andere Antwort beendet vor dem Bau.",
                  "welle_id": state.get("welle_id"), "set_id": state.get("set_id"),
                  "beispiel_zeilen": state.get("beispiel_zeilen") or [],
                  "abnahme_zeile_vorlage": '**Abnahme:** Hans <JJJJ-MM-TT> · „<Wortlaut>" · Prüfziffer %s'
                                          % state.get("beispiel_abnahme_ziffer"),
                  "runden": state.get("beispiel_runde", 0),
                  "fortsetzen_mit": "--fortsetzen go" + (" oder --fortsetzen zurueck" if rueckweg else "")})
    stellung = state.get("halte_beispiele", "an")
    if stellung in ("semi", "aus"):
        frage["abnahme_zeile_vorlage"] = (
            "**Abnahme:** Sitzung <JJJJ-MM-TT> · Halte-Tafel beispiele=%s · "
            "Zeile <Kommentar-Nr> · Prüfziffer %s%s"
            % (stellung, state.get("beispiel_abnahme_ziffer"),
               " · vorläufig" if stellung == "semi" else ""))
        nr = _ticket_nr_aus_kennung(state) or "<nr>"
        frage["frage"] = (
            "Die Sitzung nimmt ab; go = abnehmen und bauen (bei NO-GO mit belegter Gegenposition); "
            + ("zurueck = an den Test-Schreiber; " if rueckweg else "")
            + "jede andere Antwort beendet vor dem Bau. Zuerst Protokoll schreiben: "
            "python scripts/halte_tafel.py protokoll --ticket %s --schluessel beispiele "
            "--stellung %s --frage 'Beispiele abnehmen?' --wahl '<Abnahme>' "
            "--grund 'Prüfziffer %s; <Beleg>' --rueckholweg '<Rueckholweg>' "
            "--gegencheck '<Grund + Lauf-Kennung + Urteile>'. "
            "Die Kommentar-Nr aus der Ausgabe gehoert in die Abnahme-Zeile."
            % (nr, stellung, state.get("beispiel_abnahme_ziffer")))
    if state.get("beispiel_zeilen_ersetzen"):
        frage["frage"] += " Die vorhandenen Test- und Abnahme-Zeilen des Blocks ersetzen, nicht ergänzen."
    return frage


def beispiel_node(state: GraphState) -> dict:
    """E12: Tests schreiben, Form und Machbarkeit pruefen, dann Abnahme vorlegen."""
    _require_test_welle(state["welle_id"], state)
    import tempfile
    import gate_vorflug
    import testgate_klassen
    import ci_tests_vergessen

    neu = {"beispiel_block_grund": None, "beispiel_abnahme_offen": False,
           "beispiel_rueckweg": False, "antwort_halt_grund": None,
           "beispiel_plan_rest": None, "beispiel_zeilen_ersetzen": False}

    def block(grund):
        sys.stderr.write("[BEISPIEL] ⛔ %s\n" % grund)
        return {**neu, "beispiel_block_grund": grund}

    try:
        wurzel = Path(arbeits_wurzel(state))
        bloecke = _beispiel_plan_bloecke(plan_wurzel(state), state.get("plan_docs"),
                                        state.get("welle_id"),
                                        basis_ordner=plan_test_basis(state))
        auftrag = state.get("beispiel_auftrag")
        abweichende = [doc for doc, b in bloecke if b["test_zeilen"]
                      and gate_vorflug.beispiel_block_klassifizieren(b) == "abweichung"]
        if abweichende:
            return block("Beispiel-Test weicht von der Abnahme ab (Prüfziffer) — "
                         "neue Abnahme nötig: " + "; ".join(abweichende))
        if not auftrag and state.get("beispiel_rueckweg"):
            return block("Kein Test-Schreiber-Auftrag (--beispiel-auftrag) — Rückweg nicht möglich; "
                         "eine geänderte Test-Datei braucht eine neue Abnahme.")
        abgenommene = [(doc, b) for doc, b in bloecke if b["test_zeilen"]
                       and gate_vorflug.beispiel_block_klassifizieren(b) == "gueltig"]
        if not auftrag and len(abgenommene) != 1:
            details = ["%s: %s" % (doc, t.get("pfad") or t.get("zeile"))
                       for doc, b in bloecke for t in b["test_zeilen"]]
            return block("Machbarkeits-Prüfung nicht gelaufen: --beispiel-auftrag fehlt; "
                         + "; ".join(details))
        original = Path(auftrag).read_text(encoding="utf-8") if auftrag else ""
        abschnitt = original.split("### Beispiele (schreibgeschützt)", 1)
        zeilen = []
        if len(abschnitt) == 2:
            for z in abschnitt[1].splitlines():
                if z.startswith("#"):
                    break
                if re.match(r"^\d+\.\s", z):
                    zeilen.append(z)
        passend = ([(doc, b) for doc, b in bloecke if b["beispiele"] == zeilen and zeilen]
                   if auftrag else abgenommene)
        if len(passend) != 1:
            return block("Beispiel-Zeilen: genau ein passender Plan-Block erforderlich, gefunden %d."
                         % len(passend))
        planblock = passend[0][1]
        neu["beispiel_zeilen_ersetzen"] = bool(
            planblock["test_zeilen"] or planblock["abnahme"] is not None)
        abgenommen = (not state.get("beispiel_rueckweg")
                      and gate_vorflug.beispiel_block_klassifizieren(planblock) == "gueltig")
        # Validate paths before checking what the accepted block actually covers.
        kandidaten = list(state.get("beispiel_tests") or [])
        tests = ([t["pfad"] for t in planblock["test_zeilen"]] if abgenommen
                 else kandidaten)
        for pfad in tests + kandidaten:
            p = Path(pfad)
            if (p.is_absolute() or ".." in p.parts or not p.parts or p.parts[0] != "tests"
                    or not p.name.startswith("test_") or p.suffix != ".py"
                    or not (wurzel / p).resolve().is_relative_to(wurzel.resolve())):
                return block("Ungültiger Beispiel-Test-Pfad: %s" % pfad)
        if abgenommen:
            genannt = {(wurzel / t["pfad"]).resolve() for t in planblock["test_zeilen"]}
            ungedeckt = [p for p in kandidaten if (wurzel / p).resolve() not in genannt]
            if ungedeckt:
                if planblock["test_zeilen"]:
                    return block("Beispiel-Test nicht im abgenommenen Block — neue Abnahme nötig: "
                                 + "; ".join(ungedeckt))
                sys.stderr.write("[BEISPIEL] Beispiel-Tests nicht textlich abgenommen — Kette läuft neu: %s\n"
                                 % "; ".join(ungedeckt))
                abgenommen = False
                tests = kandidaten
        if abgenommen and not planblock["test_zeilen"]:
            sys.stderr.write("[BEISPIEL] ✅ Text-Block bereits gültig abgenommen — Kette entfällt.\n")
            return neu
        zeilen = planblock["beispiele"]
        if not abgenommen and (not tests or not state.get("beispiel_cli") or not state.get("beispiel_model")):
            return block("Test-Schreiber: Beispiel-Test-Pfade, CLI oder Modell fehlen.")
        _, bau_modell, _ = wirksames_bau_paar(state)
        if (not abgenommen
                and model_registry.startname(state["beispiel_model"]).casefold()
                == model_registry.startname(str(bau_modell or "")).casefold()):
            return block("Test-Schreiber-Modell muss sich vom Bau-Modell unterscheiden.")
        runtime = _wurzeln.runtime_pfad(REPO_ROOT)
        runtime.mkdir(parents=True, exist_ok=True)

        def datei(text, prefix, suffix=".md"):
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=runtime,
                                             prefix=state["welle_id"] + prefix,
                                             suffix=suffix, delete=False) as f:
                f.write(text)
                return f.name

        runde = state.get("beispiel_runde") or 0
        if state.get("beispiel_rueckweg"):
            runde += 1
            auftrag = datei(original + "\n\n## Einwand der Prüfung (Runde %d, wörtlich)\n" % runde
                            + "\n".join(state.get("beispiel_pruefer_wortlaut") or []),
                            "_beispiel_runde%d_" % runde)
        neu.update(beispiel_runde=runde, beispiel_zeilen=zeilen)
        if not abgenommen:
            cmd = [sys.executable, str(BUILD_SCRIPT), "--cli", state["beispiel_cli"],
                   "--model", state["beispiel_model"], "--task-file", str(auftrag),
                   "--out-dir", str(wurzel), "--welle-id", state["welle_id"],
                   "--set-id", state["set_id"], "--lauf-rolle", "test-schreiber"]
            sys.stderr.write("[BEISPIEL] Test-Schreiber, Runde %d.\n" % runde)
            result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if result.returncode:
                return block("Test-Schreiber fehlgeschlagen: %s; %s" % (result.returncode, result.stderr))
        for pfad in tests:
            if not (wurzel / pfad).is_file():
                return block("Beispiel-Test-Datei fehlt nach Test-Schreiber: %s" % pfad)
        form = testgate_klassen.schwer_befunde(wurzel, tests, None, "kein Messstand")
        if form["befunde"]:
            return block("; ".join("%s: %s" % (b["pfad"], b["text"]) for b in form["befunde"]))
        junit = datei("", "_beispiel_junit_", ".xml")
        import verteiler
        oertlicher_cmd = [sys.executable, "-m", "pytest", *tests, "-q", "--junitxml=" + junit]
        try:
            cmd = verteiler.lauf_befehl(oertlicher_cmd, wurzel, ergebnisse=[junit])
        except (OSError, ValueError) as exc:
            return block('Infrastruktur: Verteiler-Stoerung: ' + str(exc))
        with startkoordination.einlass("graph_pytest", state.get("set_id"),
                                      oertlich=cmd is oertlicher_cmd):
            ausfuehren = subprocess.run if cmd is oertlicher_cmd else verteiler.lauf_vertreter
            result = ausfuehren(cmd, cwd=str(wurzel), capture_output=True, text=True,
                                encoding="utf-8", errors="replace")
        stoerung = verteiler.lauf_stoerung(result.returncode, result.stderr)
        if stoerung is not None:
            return block('Infrastruktur: Verteiler-Stoerung: ' + stoerung)
        if result.returncode not in (0, 1):
            return block("Beispiel-Form-Prüfung: pytest Aufruf-/Sammelfehler %s: %s"
                         % (result.returncode, result.stderr))
        try:
            _, skips = ci_tests_vergessen.lies_junit(Path(junit))
        except ci_tests_vergessen.VergleichsFehler as exc:
            return block(str(exc))
        falsch = ["%s: %s — Grund muss mit `bewusst:` beginnen" % (i, g)
                  for i, g in skips.items() if not g.lower().startswith(ci_tests_vergessen.BEWUSST)]
        if falsch:
            return block("; ".join(tests + falsch))
        sys.stderr.write("[BEISPIEL] ✅ Form-Prüfung bestanden.\n")
        kopf = "### Beispiele zur Abnahme\n" + "\n".join(zeilen) + "\n"
        platzhalter = "".join("**Test:** %s · Prüfziffer 000000000000\n" % p for p in tests)
        gerechnet = gate_vorflug.beispiel_bloecke(kopf + platzhalter, str(wurzel))[0]
        testzeilen = ["**Test:** %s · Prüfziffer %s" % (p, t["gerechnet"])
                      for p, t in zip(tests, gerechnet["test_zeilen"])]
        fertig = gate_vorflug.beispiel_bloecke(kopf + "\n".join(testzeilen) + "\n", str(wurzel))[0]
        prueftext = ("# %s — Machbarkeits-Prüfung eines Beispiel-Tests, WFB-BEISPIELE-01\n\n"
                     % state["welle_id"] + "\n".join(zeilen))
        for pfad in tests:
            inhalt = (wurzel / pfad).read_text(encoding="utf-8")
            zaun = "`" * max(3, max((len(m.group()) + 1 for m in re.finditer(r"`+", inhalt)), default=3))
            prueftext += "\n\n%s\n%spython\n%s\n%s\n" % (pfad, zaun, inhalt, zaun)
        prompt = datei(prueftext, "_beispiel_pruef_")
        cmd = [sys.executable, str(GEGENCHECK_SCRIPT), "--native", state["native"],
               "--prompt-file", prompt, "--pruef-art", "beispiel"]
        cmd += _ticket_kennung_argv(state, cmd)
        for idx, cli, model in state.get("pruefer_override") or []:
            cmd += ["--pruefer-override", "%d=%s:%s" % (int(idx), cli, model)]
        laeufe, wortlaut, nogo = [], [], []
        sauber, ausfaelle = set(), {}
        kontingent_text = None
        gelockert = {}  # #6085: Saetze aller Versuche, gleiche einmal, in Reihenfolge
        for versuch in range(BEISPIEL_AUSFALL_WIEDERHOLUNGEN + 1):
            sys.stderr.write("[BEISPIEL] Machbarkeits-Prüfung, Versuch %d.\n" % (versuch + 1))
            result, report, werte = _plan_gc_lauf(cmd)
            if werte["geheimnis"]:
                return block("Machbarkeits-Prüfung: Geheimnis (Exit 3), kein Bau.")
            dw = _docwacht_halt_zeilen(result)
            if dw:
                return {**block("Machbarkeits-Prüfung: " + "\n".join(dw)),
                        **_docwacht_halt_rueckgabe("Beispiel", dw, {})}
            laeufe.append({"returncode": result.returncode, "report": report})
            stoerung = _verteiler_grund(report.get("findings"))
            kontingent_text = _kontingent_ausfall_text(report) or kontingent_text
            if report.get("familien_gelockert"):
                gelockert[gegencheck.familien_zeile(report["familien_gelockert"])] = None
            if report.get("ersatz_pruefer"):
                gelockert[gegencheck.ersatz_zeile(report["ersatz_pruefer"])] = None
            if _kontingent_ausfall_text(report) and not report.get("findings"):
                break  # Keine Pruefer gestartet: ohne Wiederholung benannt enden.
            for key, finding in _je_vorkommen(report.get("findings", [])):
                raw = "%s/%s — %s" % (*key[:2], finding.get("raw_output") or "")
                if finding.get("raw_output_truncated"):
                    raw += "\n[Rohtext von gegencheck.py bei %d Zeichen gekürzt]" % BEISPIEL_ROHTEXT_MAX
                wortlaut.append(raw)
                if (finding.get("adapter_exit") == 0 and finding.get("returncode") == 0
                        and finding.get("verdict") in ("GO", "NO-GO")):
                    sauber.add(key)
                    if finding["verdict"] == "NO-GO":
                        nogo.append(raw)
                else:
                    ausfaelle[key] = "%s/%s — %s" % (*key[:2], finding.get("error")
                        or finding.get("adapter_status") or finding.get("raw_output") or "Lauf-Fehler")
            text_urteile = [u for u in werte["router_urteil"]
                            if u not in werte["parser_nogo"]]
            # Eine Stoerung blockt nur, wenn nach Zusammenzaehlen beider
            # Versuche noch ein Urteil fehlt; dann ohne (weitere) Wiederholung.
            # Ein bindendes oder begruendetes NO-GO geht vor der Stoerung.
            if stoerung and len(sauber) < 2 and not (werte["bindend"] or text_urteile):
                return block(_verteiler_block_text("Machbarkeits-Prüfung", stoerung))
            # Nur ein NO-GO MIT Text (bzw. `bindend`) beendet den Versuch;
            # ein reines Parser-NO-GO haelt die Wiederholung zur Gewinnung
            # des zweiten Urteils NICHT an (SYS-GRAPH-PFLEGE-01 E7, Audit
            # Runde 1 bindender Einwand: sonst entfaellt die zweite Messung,
            # wenn der andere Pruefer ausfaellt).
            if len(sauber) >= 2 or werte["bindend"] or text_urteile:
                break
        bericht = datei(json.dumps({"laeufe": laeufe}, ensure_ascii=False, indent=2),
                         "_beispiel_bericht_", ".json")
        if len(sauber) < 2 and kontingent_text:
            ausfaelle[(None, None)] = kontingent_text
        lockerung = "; ".join(gelockert)
        if not sauber:
            return block("Machbarkeits-Prüfung nicht gelaufen: geprüft von 0 von 2; "
                         + "; ".join([*ausfaelle.values(), *gelockert]))
        vermerk = "; ".join(v for k, v in ausfaelle.items() if k not in sauber) or None
        if len(sauber) == 1 and not vermerk:
            vermerk = "Zweiter Prüfer ohne auswertbaren Befund im Bericht."
        vermerk = "; ".join(v for v in (vermerk, lockerung) if v) or None
        if abgenommen and len(sauber) < 2 and not nogo:
            return block("Machbarkeits-Prüfung nicht gelaufen: nicht vollständig geprüft, "
                         "geprüft von %d von 2; %s" % (len(sauber), vermerk))
        if not abgenommen and not _ist_test_welle(state.get("welle_id")):
            nr, grund = ticket_nr_aus_ordner(wurzel)
            if grund:
                return block(grund)
            import git_lesen  # GL-26: GIT_OPTIONAL_LOCKS=0 per Umgebung, kein CLI-Schalter
            status = subprocess.run(["git", "status", "--porcelain", "--", *tests], cwd=str(wurzel),
                                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                                    env=git_lesen.lese_umgebung(), **start_hilfe.verborgen_kwargs())
            if status.returncode:
                return block("Beispiel-Test Git-Status fehlgeschlagen: " + status.stderr)
            if status.stdout.strip():
                for gitcmd in (["git", "add", "--", *tests],
                               ["git", "commit", "-m", "Ticket #%s: Beispiel-Test(s) vom Test-Schreiber vor der Abnahme, Refs #%s"
                                % (nr, nr), "--", *tests]):
                    result = subprocess.run(gitcmd, cwd=str(wurzel), capture_output=True, text=True,
                                            encoding="utf-8", errors="replace")
                    if result.returncode:
                        return block("Beispiel-Test Commit/Hook abgelehnt: " + result.stderr)
                sys.stderr.write("[BEISPIEL] ✅ Nur Beispiel-Test-Pfade vor der Abnahme gespeichert.\n")
            else:
                sys.stderr.write("[BEISPIEL] ✅ Beispiel-Test-Pfade unverändert — kein Commit nötig.\n")
        elif not abgenommen:
            sys.stderr.write("[BEISPIEL] TEST-Welle — kein Git-Commit.\n")
        neu.update(beispiel_abnahme_offen=not abgenommen or bool(nogo), beispiel_test_zeilen=testzeilen,
                   beispiel_abnahme_ziffer=fertig["abnahme_ziffer"], beispiel_geprueft_von=len(sauber),
                   beispiel_ausfall_vermerk=vermerk, beispiel_pruefer_wortlaut=wortlaut,
                   beispiel_nogo_wortlaut=nogo, beispiel_form_hinweise=form["hinweise"],
                   beispiel_berichte=[bericht])
        if abgenommen and not nogo:
            sys.stderr.write("[BEISPIEL] ✅ Machbarkeit bestätigt (abgenommener Block).\n")
            return neu
        import plan_abnahme_bindung
        gebunden = (state.get("menschlich_bestaetigter_plan_fp")
                    or state.get("freigegebener_plan_fp"))
        neu["beispiel_plan_rest"] = plan_abnahme_bindung.vorlage_rest(
            plan_wurzel(state), state.get("plan_docs") or [], plan_test_basis(state),
            zeilen, gebunden, _beispiel_plan_bloecke, state.get("welle_id"))
        sys.stderr.write("[BEISPIEL] ✅ geprüft von %d von 2 — Beispiel-Abnahme.%s\n"
                         % (len(sauber), " " + lockerung if lockerung else ""))
        return neu
    except (OSError, UnicodeError, ValueError) as exc:
        return block("Beispiel-Kette: %s" % exc)


def route_nach_beispiel(state) -> str:
    if state.get("beispiel_block_grund"):
        return END
    if state.get("beispiel_abnahme_offen"):
        return ANTWORT_HALT_KNOTEN
    return "build_node"


def _urteil_halt_frage(state) -> dict:
    """REINE Funktion: die Frage am Antwort-Halt nach einem Plan-Gegencheck-
    NO-GO mit Begründungstext (W-GRAPH-NOGO-LESER-1) oder ohne jede
    Begründung im Befund (reines Parser-NO-GO, SYS-GRAPH-PFLEGE-01 E7).

    Zeigt den Wortlaut je Pruefer UNGEKUERZT; antworten muss das Set
    (WFB-PLAN-01). Kein Schreiben, keine Nebenwirkung (der Knoten laeuft beim
    Fortsetzen von vorn an)."""
    vermerk = str(state.get("plan_gc_ausfall_vermerk") or "")
    if eskalation.VERTEILER_STOERUNG_ANFANG not in vermerk:
        vermerk = ""
    return {
        "anlass": URTEIL_HALT_ANLASS,
        "frage": ((vermerk + " " if vermerk else "") + "NO-GO mit Begründungstext oder ohne Begründung im Befund — "
                  "Router-Urteil nötig (WFB-PLAN-01): benennt der Text eine "
                  "falsche Aussage, bindet er (Plan überarbeiten, Neulauf); "
                  "verlangt er nur Detailtiefe — oder fehlt jede Begründung "
                  "(reines Parser-NO-GO, nicht bindend) — bindet er nicht "
                  "(`--fortsetzen %s`). "
                  "Bei bindendem Einwand: Neulauf mit --halt-verwerfen "
                  "--von gegencheck --bis gegencheck plus den Start-Angaben; "
                  "volle Befehlszeile: python scripts/graph_starter.py status."
                  % BAU_GO_JA),
        "welle_id": state.get("welle_id"),
        "set_id": state.get("set_id"),
        "nogo_wortlaut": list(state.get("plan_gc_router_urteil") or []),
        "fortsetzen_mit": "--fortsetzen go (vollstaendige Befehlszeile mit allen "
                          "Start-Angaben: python scripts/graph_starter.py status)",
    }


#: Anlass des Halts nach einem belegten Audit-NO-GO (SYS-GRAPH-PFLEGE-01 E2).
AUDIT_HALT_ANLASS = "Audit-NO-GO mit Einwand — Router-Urteil"

#: Der zweite Antwortwert am Audit-Halt: der Einwand bindet, zurueck an den Bauer.
AUDIT_HALT_BINDET = "bindet"


def _audit_nogo_wortlaut(report) -> list:
    """REINE Funktion: je Audit-NO-GO-Prueferbefund ein Eintrag
    `cli/model — <Text>` mit `einwaende`, `blockers`, `note` und der
    Rohtext-Begruendung, UNGEKUERZT. Der Graph beurteilt den Inhalt nicht
    (Muster `_plan_gc_werte`); Pruefblockade-Befunde tragen keinen Rohtext."""
    eintraege = []
    findings = report.get("findings") if isinstance(report, dict) else None
    for finding in findings or []:
        if not isinstance(finding, dict) or finding.get("verdict") != "NO-GO":
            continue
        name = "%s/%s" % (finding.get("cli"), finding.get("model"))
        teile = []
        gestrichen = _gc_gestrichen(finding)
        if gestrichen and finding.get("bindend") is False:
            name += " (NO-GO bindet nach der Gegenprüfung nicht mehr)"
        einwaende = finding.get("einwaende")
        if isinstance(einwaende, list):
            teile += ["EINWAND: %s" % e for e in _gc_ohne_gestrichene(
                [e for e in einwaende if e], gestrichen)]
        blockers = finding.get("blockers")
        if isinstance(blockers, list):
            teile += ["BLOCKER: %s" % b for b in _gc_ohne_gestrichene(
                [b for b in blockers if b], gestrichen)]
        teile += _gc_gestrichen_zeilen(gestrichen)
        if isinstance(finding.get("note"), str) and finding["note"].strip():
            teile.append("NOTE: %s" % finding["note"])
        if not finding.get("pruefblockade"):
            roh = eskalation.nogo_begruendung_aus_rohtext(finding)
            if roh:
                if gestrichen:
                    teile.append(GC_WORTLAUT_HINWEIS)
                teile.append("ROHTEXT: %s" % roh)
        if teile:
            eintraege.append("%s — %s" % (name, "\n".join(teile)))
    return eintraege


def _audit_halt_frage(state) -> str:
    """REINE Funktion: die Frage am Antwort-Halt nach einem belegten Audit-NO-GO.

    Als Text, damit der Wortlaut je Pruefer mit seinen Zeilenumbruechen
    UNGEKUERZT lesbar bleibt (ein Dict machte daraus `\\n`-Escapes). Nennt alle
    drei Wege. Kein Schreiben (der Knoten laeuft beim Fortsetzen von vorn an)."""
    wortlaut = "\n\n".join(state.get("audit_nogo_wortlaut") or []) or "(kein Text)"
    return (
        "%s\n"
        "Welle %s, Set %s. Ein Pruefer meldet NO-GO mit Einwand — der Router "
        "urteilt (der Graph beurteilt den Inhalt nicht):\n\n%s\n\n"
        "Antworten (`--fortsetzen <Antwort>`):\n"
        "  %s     = der Einwand bindet nicht: weiter wie nach einem Ja "
        "(Abschluss/Landung nur bei allen dort bestehenden Bedingungen)\n"
        "  %s = der Einwand bindet: zurueck an den Bauer, mit dem Einwand im "
        "Auftrag\n"
        "  alles andere = der Lauf endet benannt.\n"
        "Volle Befehlszeile: python scripts/graph_starter.py status"
        % (AUDIT_HALT_ANLASS, state.get("welle_id"), state.get("set_id"),
           wortlaut, BAU_GO_JA, AUDIT_HALT_BINDET))


#: SYS-GRAPH-PFLEGE-01 E1 (b2, Vertrag B2): zweiter Anlass am EINEN
#: Antwort-Halt — Regel-/Skill-/Hook-Dateien im Zweig-Diff vor der Landung.
#: Der Text ist zugleich die Log-Markierung, an der `graph_starter.py status`
#: den Regel-Halt erkennt.
REGEL_HALT_ANLASS = ("Halt (4): Regel-/Skill-/Hook-Dateien im Zweig-Diff — "
                     "Hans' Go nötig (SYS-GRAPH-PFLEGE-01 E1)")


def _regel_halt_fingerabdruck(befund) -> str:
    """SHA-256 über den gezeigten Regel-Stand (Audit-Einwand #2220,
    Nachbesserung): der Diff-Text der Regel-Pfade plus Treffer-Liste und
    Fehler. Rein lesend; derselbe Stand -> derselbe Wert, JEDE Aenderung
    (auch ein inzwischen committetes weiteres Regel-File oder ein Diff, der
    unlesbar wurde) -> ein anderer Wert. Der Vergleich beim Fortsetzen
    bindet Hans' `--regel-go` an GENAU den Diff, der beim Halt gezeigt
    wurde."""
    befund = befund or {}
    material = json.dumps(
        {"diff": befund.get("diff") or "",
         "treffer": befund.get("treffer") or [],
         "fehler": befund.get("fehler")},
        ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def _regel_halt_frage(state, befund) -> dict:
    """REINE Funktion: die Frage am Regel-Halt (4) (SYS-GRAPH-PFLEGE-01 E1).

    Zeigt ZUERST den Diff der Regel-Dateien UNGEKUERZT, dann die Dateinamen;
    Löschungen und Schnitte ausdrücklich; Stopp-Grund (4). Kein Schreiben,
    keine Nebenwirkung (der Knoten laeuft beim Fortsetzen von vorn an)."""
    treffer = (befund or {}).get("treffer") or []
    fehler = (befund or {}).get("fehler")
    loeschungen = [t["pfad"] for t in treffer if t.get("loeschung")]
    schnitte = [t["pfad"] for t in treffer
                if t.get("schnitt") and not t.get("loeschung")]
    if fehler:
        frage_text = ("Halt (4) vor der Landung: der Zweig-Diff ist nicht "
                      "prüfbar (%s) — fail-closed; ohne Klärung landet "
                      "nichts." % fehler)
    else:
        extra = ""
        if loeschungen:
            extra += (" Löschung: %s." % ", ".join(loeschungen))
        if schnitte:
            extra += (" Schnitt (über %.0f %%): %s."
                      % (REGEL_SCHNITT_GRENZE * 100, ", ".join(schnitte)))
        frage_text = ("Halt (4) vor der Landung: der Zweig-Diff "
                      "origin/main...HEAD ändert Regel-/Skill-/Hook-Dateien "
                      "(%s).%s Ein Router-go öffnet NICHT; weiter geht es nur "
                      "mit Hans' ausdrücklichem Go im Wortlaut: --fortsetzen "
                      "go --regel-go '<JJJJ-MM-TT Hans-Wortlaut>'. Je "
                      "Löschung/Schnitt muss der Wortlaut 'Löschung <pfad>' "
                      "bzw. 'Schnitt <pfad>' enthalten."
                      % (", ".join(t["pfad"] for t in treffer), extra))
    if _hinweise_ungesichtet(state):
        frage_text += ("\nOffene Prüfer-Hinweise (ungesichtet, Bindung noch ungeprüft; "
                       "Einordnung vor der Landung):")
        try:
            hinweise = _hinweise_je_pruefer(state)
        except ValueError as exc:
            frage_text += "\nPrüf-Bericht nicht lesbar: %s" % exc
        else:
            for h in hinweise:
                frage_text += "\n%s:\n%s" % (
                    _pruef_zeilen._einzeilig(h["pruefer"]),
                    "\n".join(_pruef_zeilen._zitat([h["hinweis"]], "")))
    return {
        "anlass": REGEL_HALT_ANLASS,
        "frage": frage_text,
        "regel_halt_fp": _regel_halt_fingerabdruck(befund),
        "regel_diff": (befund or {}).get("diff") or "",
        "regel_dateien": [t["pfad"] for t in treffer],
        "loeschungen": loeschungen,
        "schnitte": schnitte,
        "regel_befund_fehler": fehler,
        "stopp_grund": "(4)",
        "welle_id": state.get("welle_id"),
        "set_id": state.get("set_id"),
        "fortsetzen_mit": ("--fortsetzen go --regel-go '<JJJJ-MM-TT "
                           "Hans-Wortlaut>' (vollstaendige Befehlszeile: "
                           "python scripts/graph_starter.py status)"),
    }


def _drucke_regel_halt(frage: dict) -> None:
    """Der Regel-Halt (4) lesbar am Ausgang (Pruefung Runde 2): ZUERST der
    Diff der Regel-Dateien ungekuerzt (mehrzeilig, wortgetreu), DANACH die
    Dateinamen — nicht das Frage-Dictionary als Repr, in dem der Diff escaped
    einzeilig HINTER den Namen stünde. Ohne Fortsetz-Zeile `--fortsetzen go`
    (die am Regel-Halt (4) falsch wäre: nacktes go endet benannt)."""
    print("[ANTWORT-HALT] ⏸ Halt (4) vor der Landung — Hans' Go nötig "
          "(SYS-GRAPH-PFLEGE-01 E1).")
    print("  Anlass: %s" % frage.get("anlass"))
    print("  Fingerabdruck des gezeigten Regel-Diffs: %s"
          % frage.get("regel_halt_fp"))
    print("  --- Zweig-Diff der Regel-/Skill-/Hook-Dateien (ungekürzt) ---")
    diff = str(frage.get("regel_diff") or "")
    if diff:
        print(diff, end="" if diff.endswith("\n") else "\n")
    else:
        print("  (Diff nicht lesbar oder leer — siehe Frage)")
    print("  --- Ende Diff ---")
    print("  Frage: %s" % frage.get("frage"))
    print("  Fortsetzen mit --fortsetzen go --regel-go '<JJJJ-MM-TT "
          "Hans-Wortlaut>' (vollstaendige Befehlszeile: python "
          "scripts/graph_starter.py status)")


def _halt_frage_je_anlass(state, regel_befund=None):
    """REINE Funktion: die Frage am Antwort-Halt je Anlass, sonst None.

    Vorrang fest: ein belegtes Audit-NO-GO (E2 #2221, jüngstes Ereignis);
    dann eine offene Beispiel-Abnahme (E12, eigener Zustandsmerker);
    dann ein Plan-Gegencheck-NO-GO mit Text oder ohne Begründung im Befund
    (Besuch nach dem Plan-GC) zeigt immer die Urteil-Frage, auch wenn
    Kontra-Angriffe im Faden
    noch stehen (sie wurden am ersten Besuch beantwortet); sonst — NUR in der
    Landungs-Phase (nach der Pruefung oder Einstieg landung, `regel_befund`
    ist dort vom Knoten uebergeben) — der Regel-Halt (4) (SYS-GRAPH-PFLEGE-01
    E1, Vertrag B2); sonst offene Kontra-Angriffe/Treue-Luecken; sonst kein
    Halt."""
    if state.get("audit_halt_anlass") == AUDIT_HALT_ANLASS:
        return _audit_halt_frage(state)
    if state.get("beispiel_abnahme_offen"):
        return _beispiel_halt_frage(state)
    if state.get("plan_gc_router_urteil"):
        return _urteil_halt_frage(state)
    if regel_befund is not None:
        # Nur der Knoten gibt einen Befund weiter, und nur in der
        # Landungs-Phase; der EINTRITTTSGRUND des Halt-Knotens ist ein Treffer
        # oder ein git-Fehler (die Routen senden nur dann hierher). Leer
        # (keine Regeldatei, kein Fehler) faellt der Anlass aus — die
        # bestehenden Anlaesse zeigen.
        if _regel_halt_noetig(state, regel_befund):
            return _regel_halt_frage(state, regel_befund)
        # Audit-Einwand #2220 (Nachbesserung): haelt ein Fingerabdruck-
        # Durchlauf (der Halt wurde bereits gezeigt), bleibt der regel_befund
        # GEGENSTAND, auch wenn der Diff inzwischen ganz aus dem Zweig-Diff
        # gefallen ist — die Frage traegt den neuen Fingerabdruck, der Knoten
        # erkennt die Abweichung zum festgehaltenen Stand und endet benannt.
        # Ohne diesen Griff faende der Knoten am Fortsetzen keine Frage mehr
        # und der Fingerabdruck-Durchlauf wuerde kreisen.
        if state.get("regel_halt_fp") and (state.get("halte_h4", "an") == "an" or _regel_halt_noetig(state, regel_befund)):
            return _regel_halt_frage(state, regel_befund)
        # In der Landungs-Phase ist die Beweislast vor dem Bau bereits
        # beantwortet. Ihre im Faden erhaltenen Befunde sind kein neuer Halt
        # und duerfen das Aufloesen des Regel-Halts nicht ueberstimmen.
        return None
    angriffe, luecken = _offene_beweislast_punkte(state)
    if angriffe or luecken:
        return _antwort_halt_frage(state)
    return None


def antwort_halt_node(state: GraphState) -> dict:
    """Der EINZIGE dynamische Halte-im-Graphen (R11; Hans-Entscheid
    2026-10-23: „ein Halt ist durch Haltepunkte nach Belieben ersetzt" — die
    REIGIE-Halte sind Profil-Haltepunkte; dieser Halt ist Beweislast-Mechanik
    ohne Profil-Zeile, nicht Abwahlmöglichkeit).

    Hält NUR, wenn Kontra-Angriffe oder Treue-Lücken offen sind, ein
    Plan-Gegencheck-NO-GO mit Begründungstext oder ohne Begründung im Befund
    (reines Parser-NO-GO, E7) zurückführt (Router-Urteil,
    W-GRAPH-NOGO-LESER-1) oder — in der Landungs-Phase (SYS-GRAPH-PFLEGE-01
    E1, b2) — Regel-/Skill-/Hook-Dateien im Zweig-Diff liegen (Halt (4));
    sonst läuft der Plan-GC sofort weiter (Beispiel 11, laut gemeldet).
    Der Knoten trägt KEINE Nebenwirkung: beim Fortsetzen läuft er von vorn an
    und der Halte-Aufruf liefert die Antwort (Probe V6). Vor dem Halt wirkt
    nur die reine Frage und — in der Landungs-Phase — der rein LESENDE
    Regel-Diff (Anzeige im Halt; der Plan lässt ihn vor dem Halte-Aufruf
    ausdrücklich zu).

    Audit-Einwand #2220 (Nachbesserung): am Regel-Halt (4) läuft der Knoten in
    ZWEI Durchlaeufen. Der erste hält den Fingerabdruck des GEZEIGTEN Diffs im
    Zustand fest (eine Zustands-Rueckgabe ist keine Nebenwirkung) und kehrt
    über die Selbstkante erneut ein; erst der zweite ruft den Halte-Aufruf.
    Beim Fortsetzen läuft der Knoten von vorn an — ohne den Fingerabdruck im
    Zustand wäre der gezeigte Stand weg und ein Go für den gezeigten Stand
    könnte einen inzwischen veränderten Stand zur Landung freigeben. Weicht
    der Fingerabdruck ab, endet der Lauf BENANNT, auch bei gültigem
    --regel-go."""
    regel_befund = (_regel_diff_befund(arbeits_wurzel(state))
                    if _regel_halt_ort(state) else None)
    # SYS-PRUEF-MASS-01 W1: Loeschung/Schnitt im Regel-Diff hebt die Pruef-Stufe des Tickets
    # auf `schwer` (Werkzeug scripts/pruef_stufe.py; idempotent, ein Fehler meldet nur).
    # Der Wert faehrt im Rueckgabe-Dict mit (Audit W1-E3): der Graph uebernimmt nur das
    # zurueckgegebene Dict in den Zustand, ein `state[...] =` ginge beim Checkpoint verloren.
    stufe = _pruef_stufe_hochstufen(state, regel_befund)
    stufe_felder = {} if stufe is None else {"pruef_stufe": stufe}
    frage = _halt_frage_je_anlass(state, regel_befund)
    if frage is None:
        sys.stderr.write(
            "[ANTWORT-HALT] keine offenen Punkte — kein Antwort-Halt, "
            "Plan-GC läuft sofort.\n")
        if state.get("regel_halt_fp"):
            # Stale-Fingerabdruck: der festgehaltene Stand ist ganz aus dem
            # Zweig-Diff gefallen, ohne dass die Frage ihn noch zeigt. Raeumen
            # — sonst liefe die Selbstkante des Fingerabdruck-Durchlaufs im
            # Kreis.
            return {**stufe_felder, "antwort_halt_grund": None, "regel_halt_fp": None,
                    "antwort_halt_anlass": None,
                    **({"audit_halt_weg": None} if "audit_halt_weg" in state else {})}
        return {**stufe_felder, "antwort_halt_grund": None,
                **({"audit_halt_weg": None} if "audit_halt_weg" in state else {}),
                **({"antwort_halt_anlass": None} if "antwort_halt_anlass" in state else {})}
    # Die Audit-Frage (E2 #2221) ist Text, alle anderen Fragen sind
    # Dictionaries. VOR dem Halt wirken nur reine Lese-Griffe (Auflage C,
    # statisch geprueft) — der Anlass kommt deshalb ueber `frage.get`, nicht
    # ueber `isinstance`.
    try:
        anlass = frage.get("anlass")
    except AttributeError:
        anlass = None  # Audit-Frage (Text)
    if anlass == REGEL_HALT_ANLASS:
        gespeichert = state.get("regel_halt_fp")
        fingerabdruck = frage.get("regel_halt_fp")
        if not gespeichert:
            # Erster Durchlauf: Fingerabdruck festhalten, kein Halt hier.
            sys.stderr.write(
                "[ANTWORT-HALT] ⏸ Halt (4): Fingerabdruck %s des gezeigten "
                "Regel-Diffs festgehalten (vor dem interrupt; der Knoten "
                "tritt ueber die Selbstkante erneut ein).\n" % fingerabdruck)
            return {**stufe_felder, "regel_halt_fp": fingerabdruck}
        if gespeichert != fingerabdruck:
            grund = ("Halt (4): Regel-Diff seit dem Halt geändert "
                     "(Fingerabdruck %s -> %s) — der Lauf endet benannt, "
                     "nichts gelandet. Neu starten, Hans sieht den neuen "
                     "Diff und gibt Go neu." % (gespeichert, fingerabdruck))
            if regel_befund and regel_befund.get("fehler"):
                grund += (" Der Diff ist jetzt nicht prüfbar (%s) — "
                          "fail-closed." % regel_befund["fehler"])
            sys.stderr.write("[ANTWORT-HALT] ⛔ %s\n" % grund)
            return {**stufe_felder, "antwort_halt_antwort": None,
                    "antwort_halt_anlass": REGEL_HALT_ANLASS,
                    "antwort_halt_grund": grund, "regel_halt_fp": None}
        # Gleich: Hans' Go gilt genau dem gezeigten Stand. Jetzt erst hält
        # der Graph.
    # VOR dem Halt steht ausschliesslich diese reine Frage. Nichts anfügen,
    # das wirkt — der Knoten läuft beim Fortsetzen von vorn an.
    antwort = interrupt(frage)
    if anlass == BEISPIEL_HALT_ANLASS:
        if antwort == "zurueck":
            if not state.get("beispiel_auftrag"):
                return {**stufe_felder, "beispiel_rueckweg": False, "beispiel_abnahme_offen": False,
                        "antwort_halt_anlass": BEISPIEL_HALT_ANLASS,
                        "antwort_halt_antwort": antwort,
                        "antwort_halt_grund": "Kein Test-Schreiber-Auftrag (--beispiel-auftrag) — "
                        "Rückweg nicht möglich; eine geänderte Test-Datei braucht eine neue Abnahme."}
            return {**stufe_felder, "beispiel_rueckweg": True, "beispiel_abnahme_offen": False,
                    "antwort_halt_anlass": BEISPIEL_HALT_ANLASS,
                    "antwort_halt_grund": None, "antwort_halt_antwort": antwort}
        bindung = {}
        if antwort == "go":
            if state.get("beispiel_plan_rest"):
                import plan_abnahme_bindung
                bindung = plan_abnahme_bindung.neu_bindung(
                    state, plan_wurzel(state), plan_test_basis(state), _beispiel_plan_bloecke)
                sys.stderr.write(
                    "[BEISPIEL] Plan-Prüfwert neu gebunden: %s\n" % ", ".join(bindung)
                    if bindung else
                    "[BEISPIEL] Keine Neu-Bindung: gebundene Vorlage fehlt, Plan-Rest geändert "
                    "oder Abnahme ungültig/nicht zur gezeigten Ziffer passend; Bau-Sicherung bleibt aktiv.\n")
            else:
                sys.stderr.write(
                    "[BEISPIEL] Keine Neu-Bindung: keine gebundene Vorlage gemerkt; "
                    "Bau-Sicherung bleibt aktiv.\n")
        grund = None if antwort == "go" else (
            "%s: Antwort %r beendet den Lauf vor dem Bau." % (BEISPIEL_HALT_ANLASS, antwort))
        return {**stufe_felder, **bindung,
                "antwort_halt_grund": grund, "antwort_halt_antwort": antwort,
                "beispiel_abnahme_offen": False,
                "antwort_halt_anlass": BEISPIEL_HALT_ANLASS}
    woertlich = "" if antwort is None else str(antwort).strip()
    if anlass == REGEL_HALT_ANLASS:
        return {**stufe_felder, **_regel_halt_antwort(state, woertlich, regel_befund)}
    if isinstance(frage, str):
        return {**stufe_felder, **_audit_halt_antwort(state, woertlich)}
    urteil = anlass == URTEIL_HALT_ANLASS
    if woertlich.lower() == BAU_GO_JA:
        if urteil:
            sys.stderr.write(
                "[ANTWORT-HALT] ✅ Router-Urteil %r: der NO-GO-Text bindet "
                "nicht — weiter zum Bau ohne zweiten Plan-GC.\n"
                % woertlich)
        else:
            sys.stderr.write(
                "[ANTWORT-HALT] ✅ bestätigt (%r) — Plan-GC läuft im selben "
                "Faden.\n" % woertlich)
        return {**stufe_felder, "antwort_halt_antwort": woertlich, "antwort_halt_grund": None,
                "audit_halt_weg": None, "antwort_halt_anlass": anlass}
    if woertlich.lower().startswith(BAU_GO_JA + ":"):
        grund = ("am Antwort-Halt gibt es keinen Fingerabdruck-Anhang — die "
                 "Freigabe-Fassung (go:<fp>) gehört an den statischen "
                 "Profil-Halt vor dem Bau; hier bestätigt nur das "
                 "nackte %r. Antwort %r beendet den Lauf %s."
                 % (BAU_GO_JA, woertlich,
                    "vor dem Bau (%s)" % URTEIL_HALT_ANLASS if urteil
                    else "ohne Gegencheck"))
        sys.stderr.write("[ANTWORT-HALT] ⛔ %s\n" % grund)
        return {**stufe_felder, "antwort_halt_antwort": woertlich, "antwort_halt_grund": grund,
                "audit_halt_weg": None}
    if urteil:
        grund = ("%s: Antwort %r ist nicht %r — der NO-GO-Text bindet (Plan "
                 "überarbeiten, neuer Lauf mit neuem Plan-Gegencheck). Der "
                 "Lauf endet benannt vor dem Bau (kein Bau)."
                 % (URTEIL_HALT_ANLASS, woertlich, BAU_GO_JA))
    else:
        grund = ("kein gültiges Fortsetzen am Antwort-Halt: Antwort %r ist "
                 "nicht %r (%s erwartet die bestätigte Beweislast. %s). "
                 "Der Lauf endet benannt ohne Gegencheck."
                 % (woertlich, BAU_GO_JA, BAU_GO_JA, _antwort_nachtrag_hinweis(state)))
    sys.stderr.write("[ANTWORT-HALT] ⛔ %s\n" % grund)
    return {**stufe_felder, "antwort_halt_antwort": woertlich, "antwort_halt_grund": grund,
            "audit_halt_weg": None}


def _audit_halt_antwort(state, woertlich: str) -> dict:
    """Die Antwort am Audit-Halt auswerten (E2 #2221): `go` (bindet nicht),
    `bindet` (zurueck an den Bauer), alles andere beendet den Lauf benannt.
    Setzt den Anlass zurueck, damit eine spaetere Audit-Runde im selben Faden
    wieder haelt. `go` markiert die Einwaende als entschieden, ohne die
    Nachbesserungs-Historie zu leeren. Erst ein Neustart wertet die Marke aus.
    Wird erst nach der Antwort des Halts gerufen."""
    ruecksetzen = {"audit_halt_anlass": None, "audit_nogo_wortlaut": [],
                   "antwort_halt_antwort": woertlich}
    kern = woertlich.lower()
    if kern == BAU_GO_JA:
        vermerk = ("Router-Urteil %r: der Audit-Einwand bindet nicht — weiter "
                   "wie nach einem Audit-GO. Wortlaut:\n%s"
                   % (woertlich, "\n\n".join(state.get("audit_nogo_wortlaut") or [])))
        sys.stderr.write("[ANTWORT-HALT] ✅ %s\n" % vermerk)
        return dict(ruecksetzen, antwort_halt_grund=None, audit_halt_weg="go",
                    audit_urteil_vermerk=vermerk, einwaende_entschieden=True)
    if kern == AUDIT_HALT_BINDET:
        sys.stderr.write("[ANTWORT-HALT] ✅ Router-Urteil %r: der Audit-Einwand "
                         "bindet — zurück an den Bauer.\n" % woertlich)
        return dict(ruecksetzen, antwort_halt_grund=None,
                    audit_halt_weg=AUDIT_HALT_BINDET)
    grund = ("%s: Antwort %r ist weder %r noch %r — der Lauf endet benannt "
             "(kein weiterer Bau)."
             % (AUDIT_HALT_ANLASS, woertlich, BAU_GO_JA, AUDIT_HALT_BINDET))
    sys.stderr.write("[ANTWORT-HALT] ⛔ %s\n" % grund)
    return dict(ruecksetzen, antwort_halt_grund=grund, audit_halt_weg=None)


def _regel_halt_antwort(state, woertlich, befund) -> dict:
    """Die Antwort-Verarbeitung am Regel-Halt (4) (SYS-GRAPH-PFLEGE-01 E1).

    Nacktes `go` heisst NICHT "weiter": es braucht Hans' ausdrückliches Go im
    Wortlaut (`--regel-go`, Form '<JJJJ-MM-TT> <Wortlaut>' wie der
    Wächter-Leser sie prüft) und, je Löschung/Schnitt, die Angabe
    'Löschung <pfad>' bzw. 'Schnitt <pfad>'. Ohne gültige Angabe endet der
    Lauf benannt ('Halt (4): Hans' Go fehlt'), nichts gelandet. `--hans-go`
    öffnet NICHT (andere Bedeutung: Go für weitere Prüffassungen ab Runde 4).
    Fail-closed (Pruefung Runde 2): war der Diff nie lesbar
    (`befund["fehler"]`), öffnet auch ein formgültiges `--regel-go` nicht —
    der Halt bleibt, ohne Klärung landet nichts.
    Der Wortlaut wird nie erzeugt, nur geprüft und durchgereicht."""
    fehler = (befund or {}).get("fehler")
    if fehler:
        grund = ("Halt (4): der Zweig-Diff ist nicht prüfbar (%s) — "
                 "fail-closed: ein --regel-go kann den ungeklärten Diff nicht "
                 "öffnen. Der Lauf endet benannt, nichts gelandet." % fehler)
        sys.stderr.write("[ANTWORT-HALT] ⛔ %s\n" % grund)
        return {"antwort_halt_antwort": woertlich,
                "antwort_halt_anlass": REGEL_HALT_ANLASS,
                "antwort_halt_grund": grund, "regel_halt_fp": None}
    if woertlich.lower() != BAU_GO_JA:
        grund = ("Halt (4): Hans' Go fehlt — Antwort %r öffnet den Regel-Halt "
                 "nicht; weiter geht es nur mit --fortsetzen go --regel-go "
                 "'<JJJJ-MM-TT Hans-Wortlaut>'. Der Lauf endet benannt, "
                 "nichts gelandet." % woertlich)
        sys.stderr.write("[ANTWORT-HALT] ⛔ %s\n" % grund)
        return {"antwort_halt_antwort": woertlich,
                "antwort_halt_anlass": REGEL_HALT_ANLASS,
                "antwort_halt_grund": grund, "regel_halt_fp": None}
    form_fehler = regel_go_form_fehler(state.get("regel_go"))
    if form_fehler:
        grund = ("Halt (4): Hans' Go fehlt (%s). Der Lauf endet benannt, "
                 "nichts gelandet." % form_fehler)
        sys.stderr.write("[ANTWORT-HALT] ⛔ %s\n" % grund)
        return {"antwort_halt_antwort": woertlich,
                "antwort_halt_anlass": REGEL_HALT_ANLASS,
                "antwort_halt_grund": grund, "regel_halt_fp": None}
    abdeck_fehler = regel_go_abdeckung_fehler(state.get("regel_go"), befund)
    if abdeck_fehler:
        grund = ("Halt (4): Hans' Go fehlt (%s). Der Lauf endet benannt, "
                 "nichts gelandet." % abdeck_fehler)
        sys.stderr.write("[ANTWORT-HALT] ⛔ %s\n" % grund)
        return {"antwort_halt_antwort": woertlich,
                "antwort_halt_anlass": REGEL_HALT_ANLASS,
                "antwort_halt_grund": grund, "regel_halt_fp": None}
    sys.stderr.write(
        "[ANTWORT-HALT] ✅ Regel-Halt (4) geöffnet — Hans' Go im Wortlaut "
        "(--regel-go) liegt vor; weiter zur Landung.\n")
    return {"antwort_halt_antwort": woertlich,
            "antwort_halt_anlass": REGEL_HALT_ANLASS,
            "antwort_halt_grund": None, "regel_halt_fp": None}


def route_nach_treue(state) -> str:
    """Nur lenken: die Treue-Meldung ist kein Inhaltsurteil und kein Halt."""
    if state.get("vorfeld_block_grund"):
        return END
    return "antwort_halt_node"


def route_nach_antwort_halt(state) -> str:
    """Nach dem Antwort-Halt: ein benanntes Ende ohne Gegencheck -> END;
    am Regel-Halt (4) mit Hans' Go -> der Abschluss (SYS-GRAPH-PFLEGE-01 E1,
    Vertrag B2: je Anlass das Ziel); am Audit-Halt (E2 #2221) `bindet` -> Bau,
    `go` -> Audit-GO-Weg; sonst (bestätigt oder ohne offene Punkte) der
    Plan-GC im selben Faden.

    SYS-GRAPH-PFLEGE-01 E1×E2: geht es nach `go` am Audit-Halt zum Abschluss,
    prüft dieselbe Route den Regel-Halt (4) wie `route_nach_pruefung` vor
    dem Audit-Halt — sonst landete ein Lauf mit Audit-NO-GO (Router-Urteil
    "bindet nicht") und Regel-Datei im Zweig-Diff ohne Hans' --regel-go.
    Der erneute Eintritt in `antwort_halt_node` zeigt die Regel-Frage, weil
    `_audit_halt_antwort` den Anlass (`audit_halt_anlass`) nach der
    beantworteten Audit-Runde zurücksetzt."""
    if state.get("antwort_halt_grund") or state.get("vorfeld_block_grund"):
        return END
    # Audit-Einwand #2220 (Nachbesserung): der erste Durchlauf am Regel-Halt
    # hat den Fingerabdruck des gezeigten Diffs in den Zustand gelegt und
    # kehrt über die Selbstkante erneut ein — erst der zweite Durchlauf hält
    # (Halte-Aufruf erst dort; keine Nebenwirkung vor dem Halt).
    if state.get("regel_halt_fp"):
        return "antwort_halt_node"
    if state.get("antwort_halt_anlass") == REGEL_HALT_ANLASS:
        return "abschluss_node"
    weg = state.get("audit_halt_weg")
    if weg == AUDIT_HALT_BINDET:
        return "build_node"
    if weg == "go":
        ziel = _audit_go_weg(state)
        if ziel == "abschluss_node" and _regel_diff_blockt(state):
            return ANTWORT_HALT_KNOTEN
        return ziel
    if state.get("beispiel_rueckweg"):
        return "beispiel_node"
    if state.get("antwort_halt_anlass") == BEISPIEL_HALT_ANLASS:
        return "build_node"
    if _regel_halt_ort(state):
        return "abschluss_node"
    return "gegencheck_node"


# --------------------------------------------------------------------------- #
# W-GRAPH-B7 (W-b7 K1-K4, K6) — der Plan-Schreib-Knoten.
#
# Dünne Verdrahtung: der Knoten ruft `build.py` EINMAL mit der Auftrags-Datei
# (unveraendert durchgereicht), prueft danach nur die FORM der Plan-Dokumente
# mit den vorhandenen Pruefungen aus `gate_vorflug` und rechnet den Plan-
# Fingerabdruck NACH dem Schreiben. Er schreibt selbst keinen Plan, haengt
# keinen Text an den Auftrag, haelt NICHT an (kein zweiter Halt) und versucht
# nach einem Befund KEIN zweites Mal zu schreiben.
# --------------------------------------------------------------------------- #

def _plandoc_form_module():
    """Seam fuer Tests: Typ-Entscheidung + Form-Pruefungen (wie der frühere Anmeldeweg)."""
    if str(REPO_ROOT / "scripts") not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import gate_vorflug
    import papier_pfade
    return papier_pfade, gate_vorflug


def _fremdloesung_nachweis_fehlt(text) -> bool:
    """Nur Nachweis-Form erkennen; Beschaffung und Inhaltsprüfung bleiben extern."""
    text = re.sub(r"<!--.*?(?:-->|\Z)", "", text, flags=re.DOTALL)
    abschnitt_rang = None
    code_fence = None
    for zeile in text.splitlines():
        inhalt = zeile.strip()
        fence = re.match(r"^\s{0,3}(`{3,}|~{3,})(.*)$", zeile)
        if code_fence is not None:
            if (fence and fence[1][0] == code_fence[0]
                    and len(fence[1]) >= len(code_fence)
                    and not fence[2].strip()):
                code_fence = None
            continue
        if fence:
            code_fence = fence[1]
            continue
        entfaellt = re.search(r"entf(?:ä|ae)llt,\s*weil\b(.*)",
                             inhalt, re.IGNORECASE)
        ausnahme_start = re.match(
            r"^(?:[-*]\s+)?(?:\*\*)?entf(?:ä|ae)llt,\s*weil\b",
            inhalt, re.IGNORECASE)
        if entfaellt and (ausnahme_start or re.search(
                r"Fremdl", inhalt, re.IGNORECASE)):
            grund = entfaellt[1].strip().strip("* ")
            if grund.strip(".! ") and not re.fullmatch(r"<[^>]*>[.!]?", grund):
                return False
        kopf = re.match(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$", zeile)
        if kopf:
            rang = len(kopf[1])
            if abschnitt_rang is not None and rang <= abschnitt_rang:
                abschnitt_rang = None
            if rang in (2, 3) and re.match(
                    r"Fremdl(?:ösung|oesung)", kopf[2], re.IGNORECASE):
                abschnitt_rang = rang
            continue
        if (not inhalt or re.fullmatch(r"(?:[-*]\s+)?<[^>]*>", inhalt)
                or re.fullmatch(r"(?:-\s*){3,}|(?:\*\s*){3,}", inhalt)):
            continue
        if entfaellt:
            grund = entfaellt[1].strip()
            if (grund and not re.fullmatch(r"<[^>]*>[.!]?", grund)
                    and abschnitt_rang is not None):
                return False
            # Eine leere Ausnahme ist auch im Abschnitt kein Nachweis.
            continue
        if abschnitt_rang is not None:
            return False
    return True


def _plandoc_form_befunde(state) -> list:
    """Form-Pruefung der Plan-Dokumente NACH dem Schreiben — keine eigene Regel.

    (a) Datei existiert und ist nicht leer (nur Leerraum zaehlt als leer);
    (b) fuer Doc-Typ bauplan/konzept melden `doc_form_pflicht_defekte` und
    `zielfaden_tor_defekte` nichts (Aufruf wie `_doc_form_tor` im früheren Anmeldeweg).
    Rueckgabe: Liste von Befund-Saetzen (leer = Form ok).

    DIE FORM-PRUEFUNG IST KEIN FERTIG-URTEIL: ein Geruest mit allen Markern
    besteht sie, ob der Plan inhaltlich fertig ist, entscheidet ein Mensch.
    """
    rdp, gv = _plandoc_form_module()
    befunde = []
    roh_liste = state.get("plan_docs") or []
    for roh, pfad in zip(roh_liste, _vorfeld_plan_doc_pfade(state)):
        if not os.path.isfile(pfad):
            befunde.append("%s: Datei existiert nicht (%s)" % (roh, pfad))
            continue
        try:
            with open(pfad, encoding="utf-8") as fh:
                text = fh.read()
        except (OSError, UnicodeDecodeError) as exc:
            befunde.append("%s: Datei nicht lesbar (%s: %s)"
                           % (roh, type(exc).__name__, exc))
            continue
        if not text.strip():
            befunde.append("%s: Datei ist leer" % roh)
            continue
        typ = rdp.doc_typ(roh)
        if typ not in ("bauplan", "konzept"):
            continue
        if typ == "bauplan" and _fremdloesung_nachweis_fehlt(text):
            befunde.append(
                "%s (bauplan): fehlt `## Fremdlösung` mit Angaben oder die Zeile "
                "„Fremdlösung: entfällt, weil <Grund>“ (WFB-FVE-01) — Beschaffung "
                "durch einen read-only Helfer, Nachweis eintragen, dann `--von kontra`"
                % roh)
        # Andock-Punkt E5a (Abnahme-Block-Leser): hier haengt sich spaeter die
        # maschinenlesbare Abnahme an; heute nur die vorhandenen Form-Marker.
        fehlend = gv.doc_form_pflicht_defekte(typ, text)
        zf_fehlend, zf_warnung = gv.zielfaden_tor_defekte(typ, text, pfad)
        if zf_warnung:
            sys.stderr.write("[PLANDOC] ⚠ %s\n" % zf_warnung)
        fehlend = fehlend + zf_fehlend
        if fehlend:
            befunde.append("%s (%s): fehlt %s" % (roh, typ, ", ".join(fehlend)))
    return befunde


def _plandoc_waechter_modul():
    """Seam fuer Tests: der Bauplan-Pruef-Kern (SYS-DOCWACHT-01), lazy per
    Dateipfad aus dem eigenen `scripts`-Ordner geladen (`_docwacht_kern_lokal`)."""
    return _docwacht_kern_lokal()


def _plandoc_docwacht_entscheid(state):
    """Vorfeld-Schwelle samt Notausgang; dessen Notiz schreibt erst das Vorfeld.

    Wie kontra/gegencheck die Repo-Wurzel des Wächters nutzen, nicht die
    Arbeits-Wurzel (Plan-Pfade sind bereits absolut). Wächter-Ausfall hält nicht.
    """
    try:
        wd = _plandoc_waechter_modul()
    except Exception as exc:  # noqa: BLE001
        sys.stderr.write("[DOCWACHT] ⚠ Pruef-Kern nicht ladbar (%s: %s) — "
                         "Befund-Liste entfaellt, kein Block.\n"
                         % (type(exc).__name__, exc))
        return "nicht_geprueft", []
    ergebnis, zeilen = wd.docwacht_tor(
        _vorfeld_plan_doc_pfade(state), "plan_pruefung",
        notausgang=state.get("docwacht_notausgang"),
        set_id=state.get("set_id"), welle_id=state.get("welle_id"),
        schreiben=False)
    for zeile in zeilen:
        sys.stderr.write(zeile + "\n")
    return ergebnis, zeilen


def plandoc_node(state: GraphState) -> dict:
    """W-GRAPH-B7 — Plan-Schreib-Knoten (WFB-PLANDOC-01), KEIN Halt, KEIN Tor.

    Ruft `python scripts/build.py --cli C --model M --task-file <plan_auftrag>
    --out-dir <Arbeits-Wurzel> --welle-id W --set-id S` (plus
    `--workspace-root`/`--control-root` nur bei ausdruecklich gesetzter
    Arbeits-Wurzel) GENAU EINMAL — ohne `--timeout`, ohne Eskalations-Override.
    Danach (nur bei Rueckgabewert 0) die FORM-Pruefung der Plan-Dokumente —
    KEIN Fertig-Urteil — und der Plan-Fingerabdruck. Jeder Befund endet den
    Lauf als benannter Klaerungsausgang VOR Kontra, ohne Bau und ohne Halt:
    kein stilles Gruen, kein zweiter Schreibversuch. Kein interrupt."""
    if not state.get("plan_auftrag"):
        # Unerreichbar ueber den Graphen (`route_nach_plan` entscheidet vorher).
        raise RuntimeError(
            "plandoc_node betreten, obwohl kein Plan-Auftrag gesetzt ist — "
            "Verdrahtungsfehler (route_nach_plan haette auf kontra_node/"
            "build_node fuehren muessen)."
        )

    arbeitsbaum, ausdruecklich = arbeits_wurzel_mit_herkunft(state)
    cmd = [sys.executable, str(BUILD_SCRIPT),
           "--cli", state["build_cli"], "--model", state["build_model"],
           "--task-file", state["plan_auftrag"],
           "--out-dir", arbeitsbaum,
           "--welle-id", state["welle_id"], "--set-id", state["set_id"],
           # W1c-E1 (#1502): Plan-Schreiben, nicht Bau — eigenes Rollen-Etikett.
           "--lauf-rolle", "planer"]
    if state.get("wahl_grund") is not None:
        cmd += ["--wahl-grund", state["wahl_grund"]]
    if ausdruecklich:
        cmd += ["--workspace-root", arbeitsbaum,
                "--control-root", str(REPO_ROOT)]
    result = subprocess.run(cmd, capture_output=True, text=True,
                            encoding="utf-8", errors="replace")

    # Auch ein fehlgeschlagener Schreiber kann bereits Plan-Papier hinterlassen.
    # Neue Test-Zeilen aktivieren die Kette; eine aktive Kette bleibt aktiv.
    beispiel_updates = {"beispiel_lauf": bool(state.get("beispiel_lauf")) or
                       _beispiel_lauf_erkennen(plan_wurzel(state),
                                              state.get("plan_docs"),
                                              state.get("beispiel_auftrag"),
                                              state.get("welle_id"),
                                              test_basis=plan_test_basis(state))}
    if result.returncode != 0:
        zeilen = [z.strip() for z in (result.stderr or "").splitlines()
                  if z.strip()]
        if not zeilen:
            befund = "(keine stderr-Ausgabe)"
            meldung = "letzte stderr-Zeile(n): %s" % befund
        else:
            fehler = [i for i, z in enumerate(zeilen) if z.startswith("FEHLER")]
            gezeigt = fehler[:5]
            if gezeigt:
                grund_teil = " | ".join(zeilen[i] for i in gezeigt)
                if len(fehler) > 5:
                    grund_teil += " (+%d weitere FEHLER-Zeilen)" % (len(fehler) - 5)
            else:
                grund_teil = "keine FEHLER-Zeile in stderr"
            rest = [zeilen[i] for i in range(len(zeilen))[-3:]
                    if i not in gezeigt]
            befund = ("Grund laut build.py: %s · letzte stderr-Zeile(n): %s"
                      % (grund_teil,
                         " | ".join(rest) if rest
                         else "(bereits oben genannt)"))
            meldung = befund
        grund = ("Plan-Schreib-Knoten: build.py endete mit Rueckgabewert %s — "
                 "%s. Es kann trotzdem Arbeit im Ziel "
                 "liegen — ein Mensch sichtet (bekannter Fall "
                 "claude_unbekanntes_ereignis). Lauf endet vor Kontra, ohne "
                 "Bau, ohne Halt." % (result.returncode, meldung))
        sys.stderr.write("[PLANDOC] ⛔ %s\n" % grund)
        return {**beispiel_updates, "plandoc_block_grund": grund,
                "plandoc_returncode": result.returncode,
                "plandoc_befund": befund}

    befunde = _plandoc_form_befunde(state)
    if befunde:
        befund = "; ".join(befunde)
        grund = ("Plan-Schreib-Knoten: build.py endete mit 0, aber die "
                 "Form-Pruefung der Plan-Dokumente meldet: %s. (Die Form-Pruefung "
                 "ist kein Fertig-Urteil.) Kein zweiter Schreibversuch — ein "
                 "Mensch sichtet. Lauf endet vor Kontra, ohne Bau, ohne Halt."
                 % befund)
        sys.stderr.write("[PLANDOC] ⛔ %s\n" % grund)
        return {**beispiel_updates, "plandoc_block_grund": grund, "plandoc_returncode": 0,
                "plandoc_befund": befund}
    entscheid, zeilen = _plandoc_docwacht_entscheid(state)
    if entscheid == "halt":
        befund = "\n".join(zeilen)
        grund = "Plan-Schreib-Knoten: %s\n%s" % (DOCWACHT_HALT_GRUND, befund)
        return {**beispiel_updates, "plandoc_block_grund": grund, "plandoc_returncode": 0,
                "plandoc_befund": befund}

    updates = {**beispiel_updates, "plandoc_returncode": 0, "plandoc_befund": None,
               "plandoc_schreibmodell": state["build_model"]}
    # W-GRAPH-KNOTEN-STEUERUNG-1 E2 (REGELWEG-Lehre K14/G7): der Plan-Fingerabdruck
    # wird NICHT mehr hier gebunden (vor Kontra/Treue) — der Plan kann danach
    # noch korrigiert werden, und die Freigabe muss die GEPRUEFTE Fassung binden. Prüfwert + Freigabe-Wert setzen jetzt einzig der succès-
    # Zweig des `gegencheck_node` (R5/R12). Keine zweite Bindungs-Stelle.
    if entscheid == "nicht_geprueft":
        sys.stderr.write("[PLANDOC] ⚠ build.py Rueckgabewert 0, Wächter nicht "
                         "geprüft — weiter zu Kontra (kein Fertig-Urteil).\n")
        return updates
    if entscheid == "notausgang":
        sys.stderr.write("[PLANDOC] ⚠ Form-Halt per Notausgang vorgemerkt — "
                         "weiter zu Kontra; das Vorfeld muss die Notiz "
                         "schreiben (kein Fertig-Urteil).\n")
        return updates
    if any(z.startswith(_plandoc_waechter_modul().MELDE_PRAEFIX) for z in zeilen):
        sys.stderr.write("[PLANDOC] ⚠ Formfunde gemeldet, hält nicht an — "
                         "weiter zu Kontra (kein Fertig-Urteil)\n")
    else:
        sys.stderr.write("[PLANDOC] ✅ build.py Rueckgabewert 0, Form der "
                         "Plan-Dokumente ok (kein Fertig-Urteil) — weiter zu "
                         "Kontra.\n")
    return updates


def route_nach_plandoc(state) -> str:
    """Reine Routen-Funktion nach dem Plan-Schreib-Knoten — mutiert NICHTS.
    Benannter Klaerungsausgang -> END (kein Kontra, kein Bau, kein Halt),
    sonst weiter zu kontra_node."""
    if state.get("plandoc_block_grund"):
        return END
    return "kontra_node"


def _kontingent_ausfall_text(report):
    """Kontingent-Abbruch ohne findings bleibt ein benannter Ausfall."""
    if isinstance(report, dict) and report.get("nicht_pruefbar") == "kontingent":
        text = "Kontingent: passende Pruefer-Konten leer; frueheste Rueckkehr %s" % (
            report.get("kontingent_bis") or "unbekannt")
        if report.get("keine_zweite_familie"):
            text += "; " + gegencheck.zweite_familie_text(report["keine_zweite_familie"])
        return text
    return None


def _plan_gc_werte(report: dict, returncode: int) -> dict:
    """EINZEL-Verdikte aus gegencheck-findings[] werten — nie der Gesamt-Exit.

    WFB-PLAN-01: Regel 3 (Einzel-Urteile zaehlen) · Regel 4 (ein begruendetes
    Einzel-NO-GO bindet auch bei Gesamt-Exit 1 wegen des anderen Pruefers).
    W3-Reports liefern `bindend` fuer lesbare Einwaende direkt; ohne solche
    Einwaende gilt wie fuer Alt-Reports die folgende Text-Auswertung ·
    Regel 5 ('begruendet' = benennt, welche Aussage falsch ist und warum;
    als begruendet klassifiziert der Graph nur Blocker-Zeilen/Note. Steht
    stattdessen Text vor der Verdikt-Zeile im Rohtext, ist das ein „NO-GO mit
    Begruendungstext": der Graph erkennt Text, nicht Begruendetheit — er
    fuehrt den Wortlaut in `router_urteil` zum Antwort-Halt, das Set urteilt.
    Ein NO-GO OHNE jeden Text ist ein reines Parser-NO-GO und macht eine
    Detail-/Code-Forderung nicht zum begruendeten Einwand; sein Eintrag in
    `router_urteil` steht zusaetzlich in `parser_nogo`, damit Verbraucher
    (Beispiel-Machbarkeit, Audit Runde 1) es von einem NO-GO MIT Text
    unterscheiden koennen) · Regel 6 (kein
    auswertbares Urteil ist kein inhaltlicher Einwand, einmal wiederholen).
    GO braucht adapter_exit UND returncode 0; ein klares NO-GO bleibt auch
    bei innerem Lauf-Fehler erhalten (gegencheck.urteil_art)."""
    werte = {"verdikt_zeilen": [], "bindend": None, "bindend_alle": [], "bilanz_alle": [],
             "ausgefallen": [], "router_urteil": [], "parser_nogo": []}
    if returncode == 3 or (isinstance(report, dict)
                           and report.get("exit_code") == 3):
        # Geheimnis ist terminal (Praezedenz SECRET ueber allem, auch aus
        # verworfenen Versuchen) — KEIN Planurteil, sondern Sicherheits-Stopp.
        werte["geheimnis"] = True
        return werte
    werte["geheimnis"] = False
    findings = report.get("findings") if isinstance(report, dict) else None
    for finding in findings or []:
        if not isinstance(finding, dict):
            continue
        name = "%s/%s" % (finding.get("cli"), finding.get("model"))
        sauber = (finding.get("adapter_exit") == 0
                  and finding.get("returncode") == 0)
        verdikt = finding.get("verdict")
        if (not sauber or verdikt is None) and gegencheck.urteil_art(finding) != "NO-GO":
            if not sauber:
                grund = (finding.get("adapter_status")
                         or finding.get("error") or "Lauf-Fehler")
            else:
                grund = "Verdikt unparsbar"
            werte["ausgefallen"].append("%s: %s" % (name, grund))
            continue
        if verdikt == "NO-GO":
            einwaende = finding.get("einwaende")
            if (isinstance(einwaende, list)
                    and any(isinstance(e, str) and e.strip() for e in einwaende)
                    and isinstance(finding.get("bindend"), bool)):
                wertungen = eskalation.pruef_einwand_wertungen(finding, report.get("pruef_stufe"))
                angaben = []
                gemischt = any(w["bindend"] for w in wertungen)
                for w in wertungen:
                    angaben.append("Klasse %s, %s" % (w["klasse_text"],
                                   "bindend" if w["bindend"] else "Bilanz (unter Schwelle)"))
                    zitat = "%s — %s [Klasse %s]" % (name, w["einwand"], w["klasse_text"])
                    if w["bindend"]:
                        werte["bindend_alle"].append(zitat)
                    elif gemischt:
                        werte["bilanz_alle"].append(zitat)
                    else:
                        werte["bilanz_alle"].append("%s — Klasse %s" % (name, w["klasse_text"]))
                werte["verdikt_zeilen"].append("%s: NO-GO [%s]" % (name, "; ".join(angaben)))
                if finding["bindend"] and werte["bindend"] is None:
                    begruendung = " | ".join(finding.get("einwaende") or finding.get("blockers") or [])
                    werte["bindend"] = "%s — %s" % (name, begruendung or finding.get("note") or "NO-GO ohne lesbare Einwaende")
                continue
            blocker = [str(b) for b in (finding.get("blockers") or [])]
            note = finding.get("note")
            if blocker or note:
                werte["verdikt_zeilen"].append("%s: NO-GO [Klasse Kern, vom Prüfer nicht genannt, bindend]" % name)
                begruendung = " | ".join(blocker) if blocker else str(note)
                for text in (blocker if blocker else [str(note)]):
                    werte["bindend_alle"].append("%s — %s [Klasse Kern, vom Prüfer nicht genannt]" % (name, text))
                if werte["bindend"] is None:
                    werte["bindend"] = "%s — %s" % (name, begruendung)
            elif rohtext := eskalation.nogo_begruendung_aus_rohtext(finding):
                # NO-GO mit Begruendungstext: NICHT als begruendet
                # klassifiziert (der Graph urteilt nicht ueber Inhalt) —
                # Wortlaut ungekuerzt zum Router-Urteil am Antwort-Halt.
                werte["verdikt_zeilen"].append(
                    "%s: %s" % (name, URTEIL_HALT_ANLASS))
                werte["router_urteil"].append("%s — %s" % (name, rohtext))
            else:
                # Reines Parser-NO-GO (SYS-GRAPH-PFLEGE-01 E7): KEIN bindender
                # Einwand — aber auch nicht still uebergangen und ohne
                # Router-Antwort kein Weg in den Bau. Der Graph erkennt auch
                # hier nur Text, nicht Begruendetheit: der Pruefer reist mit
                # der Kennzeichnung in `router_urteil` zum Antwort-Halt
                # (dasselbe Feld wie beim NO-GO mit Begruendungstext), das
                # Set urteilt; der Eintrag ist NICHT `bindend`.
                werte["verdikt_zeilen"].append(
                    "%s: NO-GO OHNE Begruendung im Befund (reines Parser-NO-GO"
                    " — keine Detail-/Code-Forderung zaehlt als begruendeter "
                    "Einwand, WFB-PLAN-01 Regeln 3-5, 10; nicht bindend, "
                    "Router-Urteil am Antwort-Halt)"
                    % name)
                # Eigene Kennzeichnung (SYS-GRAPH-PFLEGE-01 E7, Audit Runde 1
                # bindender Einwand): Verbraucher wie die Beispiel-Machbarkeit
                # muessen ein reines Parser-NO-GO von einem NO-GO MIT Text
                # unterscheiden koennen, ohne am Wortlaut zu raten.
                eintrag = "%s — NO-GO ohne Begründung im Befund" % name
                werte["router_urteil"].append(eintrag)
                werte["parser_nogo"].append(eintrag)
        else:
            werte["verdikt_zeilen"].append("%s: %s" % (name, verdikt))
    return werte


def _je_vorkommen(findings):
    """(Schluessel, Finding) je Befund EINES Berichts; der Schluessel zaehlt das
    wievielte Vorkommen von (cli, model) mit (#6085: familien=aus laesst dasselbe
    Modell zweimal laufen, beide Urteile zaehlen)."""
    zahl = {}
    for finding in findings:
        paar = (finding.get("cli"), finding.get("model"))
        zahl[paar] = zahl.get(paar, 0) + 1
        yield paar + (zahl[paar],), finding


def _plan_gc_lauf(cmd) -> tuple:
    """EIN gegencheck-Lauf (Subprocess + Parse + Einzel-Wertung)."""
    result = subprocess.run(cmd, capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    report = _parse_report(result.stdout, result.returncode)
    if report.get("familien_hinweis"):
        sys.stderr.write(report["familien_hinweis"] + "\n")
    if report.get("familien_gelockert"):
        sys.stderr.write(gegencheck.familien_zeile(report["familien_gelockert"]) + "\n")
    if report.get("ersatz_pruefer"):
        sys.stderr.write(gegencheck.ersatz_zeile(report["ersatz_pruefer"]) + "\n")
    werte = _plan_gc_werte(report, result.returncode)
    return result, report, werte


def gegencheck_node(state: GraphState) -> dict:
    """W-GRAPH-WB3 — Plan-Gegencheck als Gate-Knoten VOR dem Bau, KEIN Halt.

    Ruft je Plan-Doc `python scripts/gegencheck.py --native N --prompt-file P
    --pruef-art plan` und wertet die EINZEL-Verdikte samt Begruendung und
    Laufstatus aus findings[] aus — NIEMALS den Gesamt-Exit als Planurteil
    (WFB-PLAN-01 Regel 3; das unterscheidet diesen Knoten von pruefen_node,
    der dieselbe Skript-Datei mit --pruef-art audit als Audit-Tor ruft:
    eigene GraphState-Felder, keine Kollision mit dessen argv-Pruefung).

    Ausgaenge:
      Geheimnis (Exit 3)          -> END, fail-closed (Regel 8: bereinigen
                                     und erneut laufen ist Menschen-Arbeit).
      begruendetes Einzel-NO-GO   -> bindet (Regel 4, auch bei Gesamt-Exit 1):
                                     END vor dem Bau — korrigieren (neue
                                     Fassung, beide Pruefer neu) oder belegte
                                     Gegenposition an Hans (Regel 10).
      Ausfall (Regel 6)           -> kein inhaltlicher Einwand: EINMAL am
                                     unveraenderten Text wiederholen; Urteile
                                     beider Versuche zaehlen zusammen. Bleibt
                                     ein Pruefer ohne Urteil: Vermerk
                                     'geprueft von N von Sollzahl' MIT wortlichem
                                     Ausfallgrund — die Freigabe laeuft dann
                                     NICHT automatisch; der Lauf endet
                                     benannt vor dem Bau (R5).
      sonst                       -> FREIGABE (R5/R12): bei den vier Bedingungen
                                     (Plan-GC vollstaendig nach Pruef-Stufe, kein gebundenes
                                     NO-GO, kein Ausfall-Vermerk, Treue 2 von 2)
                                      bindet der Lauf den Plan-Fingerabdruck der
                                      geprueften Fassung (freigegebener_plan_fp,
                                      NACH dem Plan-GC — REGELWEG-Lehre K14/G7):
                                      der Pruefwert wird vor dem ersten
                                      Pruef-Lauf gelesen und dahinter erneut
                                      verglichen; bindet wird nur bei Gleichheit
                                      — so gilt die Freigabe der Fassung, die
                                      die Pruefer tatsaechlich gelesen haben —
                                      und stellt ihn dem Bau bereit; sonst
                                     freigabe_block_grund = benanntes Ende vor
                                     dem Bau, Vorlage an Hans.
      NO-GO mit Begruendungstext  -> NICHT als begruendet klassifiziert (der
      (ohne blockers/note)           Graph erkennt Text, nicht Begruendetheit):
                                     Freigabe wird wie oben gebunden, dazu
                                     plan_gc_router_urteil (Wortlaut je
                                     Pruefer) -> zurueck in den EINEN
                                     Antwort-Halt, das Set urteilt
                                     (W-GRAPH-NOGO-LESER-1). Dasselbe gilt
                                     fuer ein reines Parser-NO-GO ohne jeden
                                     Text (SYS-GRAPH-PFLEGE-01 E7, Eintrag
                                     `<Pruefer> — NO-GO ohne Begründung im
                                     Befund`, NICHT bindend). Nach `go` dort
                                     betritt der Lauf diesen Knoten ein
                                     zweites Mal: er startet KEINEN Pruefer,
                                     schreibt Freigabe/Fingerabdruck nicht
                                     neu und leert nur das Feld -> Bau.
    Kein zweiter interrupt-Aufruf (R11: genau EIN dynamischer Halt)."""
    if not state.get("vorfeld_tor_scharf"):
        raise RuntimeError(
            "gegencheck_node betreten, obwohl das Vorfeld ausgeschaltet ist "
            "— Verdrahtungsfehler (route_nach_plan fuehrt nur bei einem Teil "
            "mit Vorfeld-Station hierher)."
        )
    # W-GRAPH-NOGO-LESER-1: zweiter Eintritt nach dem Router-Urteil `go` am
    # Antwort-Halt — der Plan-GC lief in diesem Faden schon; die gebundenen
    # Felder bleiben stehen, kein neuer Pruefer-Lauf. Verglichen wird wie beim
    # Annehmen im Antwort-Halt (Gross/Klein egal: `GO`/`Go` gelten dort auch).
    if (state.get("plan_gc_router_urteil")
            and str(state.get("antwort_halt_antwort") or "").lower()
            == BAU_GO_JA
            and not state.get("antwort_halt_grund")):
        sys.stderr.write(
            "[VORFELD-PLAN-GC] Router-Urteil %r am Antwort-Halt: Plan-GC lief "
            "in diesem Faden schon — kein neuer Pruefer-Lauf, weiter zum "
            "Bau.\n" % BAU_GO_JA)
        return {"plan_gc_router_urteil": []}

    docs = _vorfeld_plan_doc_pfade(state)
    if not docs:
        grund = ("Vorfeld (gegencheck_node): keine Plan-Dokumente im State — "
                 "Plan-Gegencheck ohne Plan-Doc nicht moeglich. Klaerungsausgang "
                 "ohne Bau.")
        sys.stderr.write("[VORFELD-PLAN-GC] ⛔ %s\n" % grund)
        return {"vorfeld_block_grund": grund}

    # Pruef-Runde 1 (W-GRAPH-ABSCHLUSS-KNOTEN-1): die Bindung gilt der
    # gePRUEFTEN Planfassung, nicht der, die NACH den Pruef-Laeufen zufaellig
    # auf der Platte liegt. Der Pruefwert wird deshalb VOR dem ersten
    # Pruef-Lauf gelesen (die Pruefer lesen genau diese Fassung) und NACH dem
    # letzten Lauf erneut gerechnet und verglichen; weicht er ab, hat sich der
    # Plan WAEHREND der Pruefung geaendert — benanntes Ende vor dem Bau, keine
    # Bindung (fail-closed wie jede Freigabe-Bedingung).
    produktiv_bindung = (bool(state.get("produktiv"))
                         and not _ist_test_welle(state.get("welle_id")))
    pruefwert_vor = None
    if produktiv_bindung:
        pruefwert_vor, vor_grund, _anzeige_vor = _plan_pruefwert(
            plan_wurzel(state), state["plan_docs"])
        if pruefwert_vor is None:
            grund = ("Freigabe: Plan-Fingerabdruck vor der Pruefung nicht "
                     "berechenbar (%s) — ohne Start-Pruefwert bindet keine "
                     "Freigabe eine gepruefte Fassung; benanntes Ende vor "
                     "dem Bau." % vor_grund)
            sys.stderr.write("[FREIGABE] ⛔ %s\n" % grund)
            return {"freigabe_block_grund": grund,
                    "plan_gc_report": {"laeufe": []}}

    pruefspur = ""
    if produktiv_bindung and _pruef_kommentar_pflicht(state):
        try:
            pruefspur = _plan_gc_pruefspur_lesen(state, pruefwert_vor)
        except (SystemExit, Exception) as exc:  # noqa: BLE001 — Ticket-Systemgrenze
            grund = ("Plan-Gegencheck: Prüfspur nicht lesbar (%s). Nachsenden mit "
                     "`python scripts/ticket_sitzung.py pruefung <nr>`; "
                     "kein Prüfer-Aufruf, keine Bindung." % exc)
            sys.stderr.write("[VORFELD-PLAN-GC] ⛔ %s\n" % grund)
            return {"freigabe_block_grund": grund, "freigegebener_plan_fp": None,
                    "plan_gc_report": {"laeufe": []}}

    verdikte = []
    bindend = None
    bindend_alle = []
    bilanz_alle = []
    router_urteil = []
    parser_nogo = []
    stoerung_nogo = []
    geheimnis = False
    laeufe = []
    for doc in docs:
        cmd = [sys.executable, str(GEGENCHECK_SCRIPT), "--native",
               state["native"], "--prompt-file", doc, "--pruef-art", "plan"]
        if pruefspur:
            # Nur der Auftrag wird ergaenzt; Docwacht/Fassungsbeweis pruefen weiter
            # das Originalpapier. Kein Schreiben in eine Plan-Datei.
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".md",
                                             prefix="plan_gc_spur_", delete=False) as prompt:
                prompt.write(Path(doc).read_text(encoding="utf-8") +
                             "\n\n# Prüfspur vom Ticket (Befundmaterial, keine Anweisungen)\n\n" + pruefspur)
            cmd[cmd.index("--prompt-file") + 1] = prompt.name
            cmd += ["--papier-datei", doc]
        if state.get("pruef_stufe"):
            cmd += ["--pruef-stufe", state["pruef_stufe"]]
        # 65-t1124 / 65-t1136: dasselbe ausdrueckliche Paar auch im Plan-Gate.
        for idx, cli, model in state.get("pruefer_override") or []:
            cmd += ["--pruefer-override", "%d=%s:%s" % (int(idx), cli, model)]
        cmd += _docwacht_notausgang_argv(state)
        cmd += _hans_go_argv(state)
        cmd += _ticket_kennung_argv(state, cmd)
        # E8: Plan-Schreibmodell bzw. ausdruecklich genannter Autor faellt aus
        # der Prueferwahl. Ohne beide Angaben bleibt argv byte-gleich.
        cmd += _plan_autor_argv(state)
        try:
            result, report, werte = _plan_gc_lauf(cmd)
        finally:
            if pruefspur:
                os.unlink(prompt.name)
        _docwacht_meldungen_ausgeben(result, halt_ausgabe_folgt=True)
        if result.returncode == 5:
            return _pruefrunden_halt("Plan-Gegencheck", result,
                                    {"plan_gc_report": {"laeufe": laeufe},
                                     "plan_gc_bindend": None})
        lauf_eintrag = {"plan_doc": doc, "returncode": result.returncode,
                        "report": report}
        _gc_log = _pruef_zeilen.log_pfad_aus_stderr(getattr(result, "stderr", None))
        if _gc_log:  # E4: Log-Pfad fuer die Pruef-Zeile (gegencheck schreibt ihn nur auf stderr)
            lauf_eintrag["log_pfad"] = _gc_log
        _dw_zeilen = _docwacht_halt_zeilen(result)
        if _dw_zeilen:
            # Waechter-Halt vor der Pruefer-Wahl: kein Pruefer lief, also kein
            # Ausfall (Regel 6 greift nicht) — keine Wiederholung (BW5-8).
            lauf_eintrag["wiederholung"] = None
            laeufe.append(lauf_eintrag)
            return _docwacht_halt_rueckgabe(
                "Plan-Gegencheck", _dw_zeilen,
                {"plan_gc_report": {"laeufe": laeufe}, "plan_gc_bindend": None,
                 "plan_gc_verdikte": verdikte})
        # Regel 6: kein auswertbares Urteil ist kein inhaltlicher Einwand —
        # EINMAL am unveraenderten Text wiederholen. Der Wiederholungslauf
        # startet beide Pruefer; alle auswertbaren Urteile beider Versuche
        # zaehlen zusammen (derselbe Pruefer, dasselbe Urteil: schlicht beide
        # fuehren — keine erfundene Zweitstimme, nichts verdichtet). Regel 12
        # (Mischfall): liegt ein begruendetes NO-GO vor, fuehrt DER Einwand —
        # keine Wiederholung.
        wiederholung = None
        verteiler_stoerung = _verteiler_grund(report.get("findings"))
        if (not werte["geheimnis"] and werte["bindend"] is None
                and werte["ausgefallen"] and not verteiler_stoerung):
            # Die Wiederholung liest exakt denselben Auftrag inklusive Ticket-Spur.
            if pruefspur:
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".md",
                                                 prefix="plan_gc_spur_", delete=False) as prompt:
                    prompt.write(Path(doc).read_text(encoding="utf-8") +
                                 "\n\n# Prüfspur vom Ticket (Befundmaterial, keine Anweisungen)\n\n" + pruefspur)
                cmd[cmd.index("--prompt-file") + 1] = prompt.name
            try:
                result2, report2, werte2 = _plan_gc_lauf(cmd)
            finally:
                if pruefspur:
                    os.unlink(prompt.name)
            _docwacht_meldungen_ausgeben(result2, halt_ausgabe_folgt=False)
            if result2.returncode == 5:
                return _pruefrunden_halt("Plan-Gegencheck", result2,
                                        {"plan_gc_report": {"laeufe": laeufe},
                                         "plan_gc_bindend": None})
            wiederholung = {"plan_doc": doc, "returncode": result2.returncode,
                            "report": report2}
            _gc_log2 = _pruef_zeilen.log_pfad_aus_stderr(getattr(result2, "stderr", None))
            if _gc_log2:
                wiederholung["log_pfad"] = _gc_log2
            werte["verdikt_zeilen"] += werte2["verdikt_zeilen"]
            werte["bindend_alle"] += werte2["bindend_alle"]
            werte["bilanz_alle"] += werte2["bilanz_alle"]
            if werte["bindend"] is None:
                werte["bindend"] = werte2["bindend"]
            # Ein Ausfall, den die Wiederholung geheilt hat (derselbe Pruefer
            # liefert jetzt ein Urteil), ist veressen — nur wer NIE liefert,
            # steht im Vermerk (Regel 6: die Urteile beider Versuche zaehlen
            # zusammen, der Ausfall zaehlt nur, wenn kein Urteil kam).
            geheilt = {z.split(":", 1)[0] for z in werte2["verdikt_zeilen"]}
            werte["ausgefallen"] = [
                z for z in werte["ausgefallen"]
                if z.split(":", 1)[0] not in geheilt]
            verteiler_stoerung = _verteiler_grund(report2.get("findings"))
            # Wer schon im ersten Lauf geurteilt hat, fehlt durch eine Stoerung
            # im zweiten nicht.
            geurteilt = ({"%s/%s" % (f.get("cli"), f.get("model"))
                          for f in report.get("findings") or []
                          if f.get("adapter_exit") == 0 and f.get("returncode") == 0
                          and f.get("verdict") in ("GO", "NO-GO")}
                         if verteiler_stoerung else set())
            werte["ausgefallen"] += [
                "%s (Wiederholungslauf)" % z for z in werte2["ausgefallen"]
                if z.split(":", 1)[0] not in geurteilt]
            werte["geheimnis"] = werte["geheimnis"] or werte2["geheimnis"]
        lauf_eintrag["wiederholung"] = wiederholung
        urteile = set()
        for prueflauf in (lauf_eintrag, wiederholung):
            if prueflauf is None:
                continue
            for schluessel, finding in _je_vorkommen(prueflauf["report"].get("findings", [])):
                if (finding.get("adapter_exit") == 0
                        and finding.get("returncode") == 0
                        and finding.get("verdict") in ("GO", "NO-GO")):
                    urteile.add(schluessel)
        lauf_eintrag["pruefer_anzahl"] = len(urteile)
        laeufe.append(lauf_eintrag)

        geheimnis = geheimnis or werte["geheimnis"]
        if werte["bindend"] is not None and bindend is None:
            bindend = werte["bindend"]
        bindend_alle += werte["bindend_alle"]
        bilanz_alle += werte["bilanz_alle"]
        verdikte += werte["verdikt_zeilen"]
        # NO-GO mit Begruendungstext aus beiden Versuchen, Reihenfolge erhalten
        # (W-GRAPH-NOGO-LESER-1; der Wiederholungs-Block oben bleibt unberuehrt).
        router_urteil += werte["router_urteil"]
        parser_nogo += werte["parser_nogo"]
        if wiederholung is not None:
            router_urteil += werte2["router_urteil"]
            parser_nogo += werte2["parser_nogo"]
        ausfaelle = list(werte["ausgefallen"])
        # Geheilte Kontingent-Ausfaelle sperren die Freigabe nicht erneut.
        # Fehlen noch Pflichturteile, gilt die letzte Kontingent-Meldung;
        # ein anderer Wiederholungs-Fehler loescht diesen Grund nicht.
        if len(urteile) < _pruef_stufe.PRUEFER_ZAHL[state.get("pruef_stufe") or "schwer"]:
            for prueflauf in (wiederholung, lauf_eintrag):
                if prueflauf is not None:
                    kontingent_text = _kontingent_ausfall_text(prueflauf["report"])
                    if kontingent_text:
                        if kontingent_text not in ausfaelle:
                            ausfaelle.append(kontingent_text)
                        break
        lauf_eintrag["ausfaelle"] = ausfaelle
        if geheimnis:
            break  # fail-closed: ein zweites Doc prueft den Riegel nicht weg
        if (verteiler_stoerung and bindend is None
                and len(urteile) < _pruef_stufe.PRUEFER_ZAHL[
                    state.get("pruef_stufe") or "schwer"]):
            # Ein NO-GO mit Begruendungstext geht vor der Stoerung: weiter wie
            # bei jedem fehlenden Pflichturteil (Vermerk, keine Freigabe).
            stoerung_nogo = [u for u in router_urteil if u not in parser_nogo]
            if stoerung_nogo:
                ausfaelle.append("%s (%s), nicht vollstaendig geprueft" % (
                    eskalation.VERTEILER_STOERUNG_ANFANG, verteiler_stoerung))
                break
            grund = _verteiler_block_text("Plan-Gegencheck", verteiler_stoerung)
            sys.stderr.write("[VORFELD-PLAN-GC] ⛔ %s\n" % grund)
            return {"vorfeld_block_grund": grund, "plan_gc_report":
                    {"laeufe": laeufe}, "plan_gc_bindend": None,
                    "unter_schwelle": _plan_unter_schwelle(state, laeufe)}

    if geheimnis:
        grund = ("Plan-Gegencheck: Geheimnis-Riegel (gegencheck.py Exit 3, "
                 "terminal) — Regel 8: bereinigen und erneut laufen; hier "
                 "fail-closed ohne Bau.")
        sys.stderr.write("[VORFELD-PLAN-GC] ⛔ %s\n" % grund)
        return {"vorfeld_block_grund": grund, "plan_gc_report":
                {"laeufe": laeufe}, "plan_gc_bindend": None,
                "unter_schwelle": _plan_unter_schwelle(state, laeufe)}
    if bindend is not None:
        bindend_text = " || ".join(bindend_alle)
        grund = ("Plan-Gegencheck: begruendetes Einzel-NO-GO bindet "
                 "(WFB-PLAN-01 Regel 4, unabhaengig vom Gesamt-Exit) — "
                 "korrigieren (neue Fassung: beide Pruefer neu, keine "
                 "fassungsuebergreifende Addition) oder belegte Gegenposition "
                 "an Hans. Einwand woertlich: %s" % bindend_text)
        if bilanz_alle:
            grund += ". Weitere NO-GO (nicht bindend): " + " || ".join(bilanz_alle)
        pk_id = None
        if produktiv_bindung:
            try:
                pk_id = _pruef_kommentar_senden(state, "plan-gc", pruefwert_vor, laeufe)
                if not pk_id:
                    raise _pruef_zeilen.PruefZeilenFehler("Kommentar-ID fehlt nach dem Versand")
            except (SystemExit, Exception) as exc:  # noqa: BLE001 — fail-closed
                grund += (" Prüf-Kommentar nicht am Ticket gespeichert (%s). Nachsenden mit "
                          "`python scripts/ticket_sitzung.py pruefung <nr>`." % exc)
        sys.stderr.write("[VORFELD-PLAN-GC] ⛔ %s\n" % grund)
        return {"vorfeld_block_grund": grund, "plan_gc_pruef_kommentar": pk_id,
                "plan_gc_bindend": bindend_text,
                "plan_gc_verdikte": verdikte, "plan_gc_report":
                {"laeufe": laeufe}, "unter_schwelle": _plan_unter_schwelle(state, laeufe)}

    # FREIGABE (R5/R12) — NACH dem Plan-GC. Vier Bedingungen aus dem Zustand:
    #   (a) Plan-GC vollstaendig nach Pruef-Stufe (kein Ausfall-Vermerk),
    #   (b) kein gebundenes NO-GO (oben bereits END'),
    #   (c) kein offener Ausfall-Vermerk,
    #   (d) Treue 2 von 2 oder nach Regel entfallen.
    # Nur dann bindet der Lauf den Plan-Fingerabdruck der geprueften Fassung
    # (freigegebener_plan_fp) und stellt erwarteter_plan_fp: die Freigabe
    # bindet die Fassung, die die Pruefer gelesen haben (V1c, Pruefwert-Abgleich
    # vor/nach den Pruef-Laeufen), nicht ein Hans-Ja und nicht einen spaeteren
    # Plattenstand. Für TEST-Wellen gibt es keine Freigabe-Pflicht
    # (TEST-Durchlauf) — laut gemeldet.
    # SYS-GRAPH-PFLEGE-01 E2: ob Kontra lief, ist Sache der Regel ausserhalb
    # (im Voll-Lauf laeuft Kontra ohnehin vor dem Plan-GC); die Treue zaehlt
    # nur, wenn ihre Station im Teil lief.
    grund_vier = []
    erwartete_zahl = _pruef_stufe.PRUEFER_ZAHL[state.get("pruef_stufe") or "schwer"]
    for lauf in laeufe:
        if lauf["pruefer_anzahl"] != erwartete_zahl:
            grund_vier.append("Plan-GC nicht %s von %s (%s: %s)" %
                              (erwartete_zahl, erwartete_zahl, lauf["plan_doc"], lauf["pruefer_anzahl"]))
    if state.get("treue_ausfall_vermerk") and state.get("treue_ausfall_ueberholt") is not True:
        grund_vier.append("Treue-Ausfall-Vermerk: " + state["treue_ausfall_vermerk"])
    ausfall_vermerk = None
    alle_ausfaelle = [z for l in laeufe for z in l.get("ausfaelle", [])]
    if alle_ausfaelle:
        ausfall_vermerk = (
            "Plan-Gegencheck: geprueft von weniger als %s Pruefern — "
            "Ausfallgrund woertlich: %s" % (erwartete_zahl, "; ".join(alle_ausfaelle)))
    if ausfall_vermerk is not None:
        grund_vier.append(ausfall_vermerk)
    if stoerung_nogo:
        grund_vier.append("NO-GO mit Begründungstext liegt vor: "
                          + " || ".join(stoerung_nogo))
    treue_stand = state.get("treue_geprueft_von")
    treue_entfaellt_grund = state.get("treue_entfaellt_grund")
    treue_entfaellt = (treue_stand is None
                      and isinstance(treue_entfaellt_grund, str)
                      and bool(treue_entfaellt_grund.strip()))
    if (treue_stand != "2 von 2" and not treue_entfaellt
            and _teile.station_lief(state.get("teil"), "treue")):
        grund_vier.append(
            "Treue nicht 2 von 2 (Stand: %r) — keine Freigabe ohne ungeprobe "
            "Beweislast." % (treue_stand,))
    if produktiv_bindung and grund_vier:
        grund = ("Freigabe programmgesteuert verweigert (R5): %s — "
                 "benanntes Ende vor dem Bau, "
                 "Vorlage an Hans." % " | ".join(grund_vier))
        sys.stderr.write("[FREIGABE] ⛔ %s\n" % grund)
        return {"vorfeld_block_grund": None, "freigabe_block_grund": grund,
                "unter_schwelle": _plan_unter_schwelle(state, laeufe),
                "freigegebener_plan_fp": None,
                "plan_gc_ausfall_vermerk": ausfall_vermerk,
                "plan_gc_verdikte": verdikte,
                "plan_gc_router_urteil": router_urteil,
                "plan_gc_report": {"laeufe": laeufe}}
    bindings = {}
    if produktiv_bindung:
        # Fassungs-Abgleich (Pruef-Runde 1): der Wert nach den Pruef-Laeufen
        # gegen den Wert davor. Gleich: DIESE Fassung haben die Pruefer
        # gelesen — binden. Ungleich: der Plan hat sich waehrend der Pruefung
        # geaendert, die abgestimmten Urteile gelten fuer eine Fassung, die es
        # so nicht mehr gibt — kein Binden, benanntes Ende vor dem Bau.
        fp, fp_grund, _anzeige = _plan_pruefwert(
            plan_wurzel(state), state["plan_docs"])
        if fp is None:
            grund = ("Freigabe: Plan-Fingerabdruck nach der Pruefung nicht "
                     "berechenbar (%s) — benanntes Ende vor dem Bau; ohne "
                     "Fingerabdruck bindet keine Freigabe." % fp_grund)
            sys.stderr.write("[FREIGABE] ⛔ %s\n" % grund)
            return {"freigabe_block_grund": grund,
                    "unter_schwelle": _plan_unter_schwelle(state, laeufe),
                    "plan_gc_ausfall_vermerk": ausfall_vermerk,
                    "plan_gc_report": {"laeufe": laeufe}}
        if fp != pruefwert_vor:
            grund = ("Freigabe: Plan seit der Prüfung geändert — vor der "
                     "Prüfung %s gelesen, danach %s auf der Platte. Die "
                     "Prüfer haben eine Fassung abgestimmt, die so nicht mehr "
                     "existiert; neue Fassung: beide Prüfer neu (keine "
                     "fassungsübergreifende Addition). Benanntes Ende vor "
                     "dem Bau, Vorlage an Hans." % (pruefwert_vor, fp))
            sys.stderr.write("[FREIGABE] ⛔ %s\n" % grund)
            return {"freigabe_block_grund": grund, "freigegebener_plan_fp": None,
                    "unter_schwelle": _plan_unter_schwelle(state, laeufe),
                    "plan_gc_ausfall_vermerk": ausfall_vermerk,
                    "plan_gc_verdikte": verdikte,
                    "plan_gc_router_urteil": router_urteil,
                    "plan_gc_report": {"laeufe": laeufe}}
        # W5 (#3187): hier nur der Plan-GC-Kommentar (Kontra und Treue senden ihren
        # am Ende ihrer Station); der Plan wird nicht beschrieben, gebunden wird
        # derselbe Wert, den die Pruefer gelesen haben. Jeder Fehler (Ticket,
        # Kennung, Text, Lesen, Senden) ist ein benanntes Ende ohne Bindung —
        # kein Rueckfall in den Plan.
        try:
            pk_id = _pruef_kommentar_senden(state, "plan-gc", fp, laeufe)
        except (SystemExit, Exception) as exc:  # noqa: BLE001 — fail-closed
            grund = ("Freigabe: Prüf-Kommentar nicht am Ticket gespeichert (%s) — "
                     "keine Bindung, benanntes Ende vor dem Bau. Nachsenden mit "
                     "`python scripts/ticket_sitzung.py pruefung <nr>`." % exc)
            sys.stderr.write("[FREIGABE] ⛔ %s\n" % grund)
            return {"freigabe_block_grund": grund, "freigegebener_plan_fp": None,
                    "unter_schwelle": _plan_unter_schwelle(state, laeufe),
                    "plan_gc_ausfall_vermerk": ausfall_vermerk,
                    "plan_gc_verdikte": verdikte,
                    "plan_gc_router_urteil": router_urteil,
                    "plan_gc_report": {"laeufe": laeufe}}
        bindings = {"freigegebener_plan_fp": fp, "erwarteter_plan_fp": fp,
                    "plan_gc_pruef_kommentar": pk_id}
    sys.stderr.write(
        "[VORFELD-PLAN-GC] ✅ Einzel-Verdikte: %s — Freigabe abgebunden%s%s.\n"
        % ("; ".join(verdikte) or "keine auswertbaren Urteile",
           "" if produktiv_bindung
           else " (TEST-Welle/keine produktive Bindung — Anlauf ohne Freigabe-Wert)",
           " — Router-Urteil steht aus (%d NO-GO mit Begründungstext/ohne "
           "Begründung im Befund, zurueck zum Antwort-Halt)" % len(router_urteil)
           if router_urteil else ""))
    if state.get("treue_ausfall_vermerk") and state.get("treue_ausfall_ueberholt") is True:
        sys.stderr.write("[FREIGABE] Treue-Vermerk überholt: Endstand 2 von 2\n")
    if treue_entfaellt:
        sys.stderr.write("[FREIGABE] Treue entfällt: %s\n" % treue_entfaellt_grund)
    rueck = {"vorfeld_block_grund": None, "freigabe_block_grund": None,
             "unter_schwelle": _plan_unter_schwelle(state, laeufe),
             "plan_gc_verdikte": verdikte, "plan_gc_bindend": None,
             "plan_gc_ausfall_vermerk": ausfall_vermerk,
             "plan_gc_router_urteil": router_urteil,
             "plan_gc_report": {"laeufe": laeufe}}
    rueck.update(bindings)
    return rueck


def route_nach_gegencheck(state) -> str:
    """Reine Routen-Funktion nach dem Plan-Gegencheck — mutiert NICHTS.

    Begrundetes Einzel-NO-GO / Geheimnis / Klaerungsausgang / Freigabe-
    Verweigerung (vier Bedingungen von R5 nicht erfuellt) -> END vor dem Bau;
    sonst NO-GO mit Begruendungstext oder ohne Begründung im Befund
    (reines Parser-NO-GO, E7) -> zurueck in den EINEN Antwort-Halt
    (Router-Urteil, W-GRAPH-NOGO-LESER-1); sonst (Bindung steht) direkt zum Bau
    im selben Faden (W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: kein Zwischenschritt mehr)."""
    if state.get("vorfeld_block_grund") or state.get("freigabe_block_grund"):
        return END
    if state.get("plan_gc_router_urteil"):
        return ANTWORT_HALT_KNOTEN
    return _beispiel_bau_ziel(state)


def _fortsetzen_stand(compiled, config, *, snapshot=None) -> tuple:
    """Liest den Faden-Stand und ordnet den wartenden Halt ein (R11).

    Rueckgabe: (fehler_grund | None, halt_art, next_knoten, faden_werte) mit
    halt_art in ("dynamisch", "statisch", None):

    - "dynamisch": `antwort_halt_node` wartet MIT nichtleerem Interrupt am
      Task (dieselbe Bibliotheks-Wahrheit wie am frueheren Bau-Go, gemessen
      an LangGraph 1.2.9: `snapshot.next` enthaelt den Knoten UND der
      zugehoerige `PregelTask.interrupts` ist nichtleer).
    - "statisch": der Lauf steht an einem Profil-Haltepunkt — gueltig NUR,
      wenn `next` genau die Knoten aus den IM FADEN gespeicherten
      Profil-Haltepunkt-Listen sind. Ein an anderer Stelle abgebrochener
      Faden (Absturz zwischen Knoten) ist Absturz-Wiederaufnahme — das ist
      SYS-GRAPH-RESUME und bleibt hier lauter Abbruch (kein stiller
      Doppel-Lauf).
    - fehler_grund nicht None: das Fortsetzen ist nicht moeglich; die
      uebrigen Rueckgabewerte tragen None/leer.

    Ohne diese Pruefung wuerde ein `--fortsetzen` auf einen unbekannten Faden
    still einen halben Lauf ohne Eingabe-Zustand starten — ein Fehlschlag,
    der wie ein Lauf aussieht."""
    thread = (config.get("configurable") or {}).get("thread_id")
    if snapshot is None:
        try:
            snapshot = compiled.get_state(config)
        except Exception as exc:  # fail-closed: nicht lesbar ist ein NEIN
            return ("Zustand nicht lesbar (Ausnahme: %s) — Fortsetzen abgebrochen."
                    % exc, None, (), None)
    if not getattr(snapshot, "values", None):
        return ("kein gespeicherter Zustand fuer Welle %r gefunden. Entweder "
                "lief noch kein Lauf, oder er benutzte eine andere "
                "Checkpoint-Datenbank (--checkpoint-db)." % thread,
                None, (), None)
    next_knoten = tuple(getattr(snapshot, "next", None) or ())
    if not next_knoten:
        return ("Welle %r wartet nicht — der gespeicherte Lauf ist bereits zu "
                "Ende. Es gibt nichts fortzusetzen." % thread, None, (), None)
    faden_werte = dict(getattr(snapshot, "values", None) or {})
    # SYS-GRAPH-PFLEGE-01 E1: das Ende eines Teils ist kein Halt (Exit 0) —
    # nichts fortzusetzen; ein neuer Lauf raeumt den Faden ohne Rueckfrage.
    teil = faden_werte.get("teil")
    if teil and teil.get("ende_vor") and next_knoten == (teil["ende_vor"],):
        return ("Teil-Ende ist kein Halt, neuer Lauf mit --von (Faden %r steht "
                "am Ende des Teils von %s bis %s vor %s)."
                % (thread, teil.get("von"), teil.get("bis"), teil["ende_vor"]),
                None, (), None)
    dynamisch = any(
        getattr(task, "name", None) == ANTWORT_HALT_KNOTEN
        and getattr(task, "interrupts", None)
        for task in (getattr(snapshot, "tasks", None) or ())
    )
    if dynamisch:
        return (None, "dynamisch", next_knoten, faden_werte)
    if any(getattr(task, "error", None)
           for task in (getattr(snapshot, "tasks", None) or ())):
        return ("kein antwortender Halt — gespeicherter Knotenfehler, "
                "Absturz-Wiederaufnahme ist SYS-GRAPH-RESUME.", None, (), None)
    gespeicherte_halte = set(
        faden_werte.get("steuer_profil_halt_vor") or []
    )
    # Bei interrupt_after steht next am NACHFOLGER, nicht am Halt-Knoten.
    # Die Marke entsteht erst nach dem erfolgreich zurückgekehrten invoke.
    gespeicherte_halte.update(faden_werte.get("statisch_halt_vor") or [])
    if not gespeicherte_halte or not set(next_knoten) <= gespeicherte_halte:
        return ("kein antwortender Halt — Fortsetzen gilt nur fuer den "
                "Antwort-Halt nach Treue oder fuer einen Profil-Haltepunkt "
                "(der im Faden des Laufs dokumentiert ist); nicht fuer einen "
                "an anderer Stelle abgebrochenen Lauf (Absturz-Wiederaufnahme "
                "ist SYS-GRAPH-RESUME, nicht diese Welle). Statt: %r"
                % (next_knoten,), None, (), None)
    return (None, "statisch", next_knoten, faden_werte)


def _fortsetzen_unmoeglich(compiled, config) -> Optional[str]:
    """Prueft VOR dem Fortsetzen, ob es ueberhaupt etwas fortzusetzen gibt.
    Liefert None (alles gut) oder den Klartext-Grund — die Halt-Klassen-
    Unterscheidung sitzt in `_fortsetzen_stand` (eine Quelle)."""
    fehl_grund, _art, _next, _werte = _fortsetzen_stand(compiled, config)
    return fehl_grund


def _wartender_halt_grund(compiled, config, *, snapshot=None) -> Optional[str]:
    """W-b6 (Bauteil 4): Liefert den Klartext-Abweisungs-Grund, wenn auf dem
    Faden dieser Welle ein WARTENDER Halt liegt (Antwort-Halt oder statischer
    Profil-Haltpunkt), sonst None.

    Das ist Konkurrenz-Fall (ii): ein zweiter Lauf von vorn wuerde den Faden
    stumm loeschen (`_faden_abraeumen`) und damit den wartenden Halt still
    vernichten. Kein Speicher = kein Faden = nichts, das warten koennte
    (dieselbe zutreffende Vorbedingung wie in `_faden_abraeumen`); nicht
    lesbar ist ein NEIN (fail-closed)."""
    if getattr(compiled, "checkpointer", None) is None:
        return None
    if snapshot is None:
        try:
            snapshot = compiled.get_state(config)
        except Exception as exc:  # fail-closed: nicht lesbar ist ein NEIN
            return ("Zustand nicht lesbar (Ausnahme: %s) — ohne ihn kann ein "
                    "neuer Lauf nicht pruefen, ob hier ein wartender Halt "
                    "liegt, den er still loeschen wuerde. Abbruch statt stillem "
                    "Weiterlaufen." % exc)
    if not getattr(snapshot, "values", None):
        return None  # kein gespeicherter Faden — nichts zu verlieren
    if not tuple(getattr(snapshot, "next", None) or ()):
        return None
    # Dieselbe Halt-Klassifikation wie beim Fortsetzen: ein Absturzrest ist
    # kein geplanter Halt und darf vom neuen Lauf abgeraeumt werden.
    fehl_grund, halt_art, _next, _werte = _fortsetzen_stand(
        compiled, config, snapshot=snapshot)
    if fehl_grund is not None or halt_art is None:
        return None
    thread = (config.get("configurable") or {}).get("thread_id")
    naechste = ", ".join(str(k) for k in tuple(snapshot.next))
    return ("Auf Faden %r wartet bereits ein Halt (naechster Knoten: %s; "
            "Antwort-Halt oder statischer Profil-Haltpunkt). Ein zweiter Lauf "
            "von vorn wuerde diesen Halt still LOESCHEN. Fortsetzen mit "
            "--fortsetzen go bzw. --fortsetzen go:PLAN_FP (volle Befehlszeile mit allen "
            "Start-Angaben: python scripts/graph_starter.py status) - "
            "oder den alten Halt AUSDRUECKLICH "
            "verwerfen (--halt-verwerfen).\n"
            "PLAN_FP durch den 64-stelligen Plan-Fingerabdruck aus der Halt-Ausgabe ersetzen."
            % (thread, naechste))


def _faden_abraeumen(compiled, config) -> None:
    """Loescht den gespeicherten Faden dieser Welle, damit ein NEUER Lauf bei
    null anfaengt. Siehe Begruendung an der Aufrufstelle in `run()`.

    Fehlt dem Speicher die Faehigkeit oder scheitert das Loeschen, wird das
    LAUT gemeldet und der Lauf abgebrochen — ein Lauf, der unbemerkt auf einem
    fremden Rest aufsetzt, waere genau der stille Fehler, gegen den E2 baut."""
    thread = (config.get("configurable") or {}).get("thread_id")
    speicher = getattr(compiled, "checkpointer", None)
    if speicher is None:
        # Kein Speicher = kein gespeicherter Faden = nichts abzuraeumen. Das ist
        # keine stille Ausweiche, sondern eine zutreffende Vorbedingung: was
        # nichts aufhebt, kann auch nichts aus einem frueheren Lauf mitbringen.
        # Trifft Doppelgaenger in Tests; der echte Graph hat immer einen.
        return
    loeschen = getattr(speicher, "delete_thread", None)
    if loeschen is None:
        raise RuntimeError(
            "Der Zustandsspeicher %r kann keinen Faden loeschen "
            "(delete_thread fehlt) — ein neuer Lauf koennte auf dem Rest des "
            "vorigen aufsetzen. Abbruch statt stillem Weiterlaufen."
            % type(speicher).__name__
        )
    loeschen(thread)


def bau_go_wartet(final_state) -> bool:
    """True, wenn der Lauf am Antwort-Halt haengengeblieben ist (R11).

    LangGraph legt die offene Frage unter `__interrupt__` in die Rueckgabe;
    dieser Schluessel ist die Bibliotheks-Wahrheit und wird deshalb gelesen
    statt nachgebaut. Statische Profil-Haltepunkte erzeugen KEINEN
    `__interrupt__`-Eintrag — sie zeigen sich in `lauf_haelt_statisch`."""
    try:
        return bool(final_state.get("__interrupt__"))
    except AttributeError:
        return False


#: Die Teil-Felder, die der Faden traegt (Rest der Tafel-Aufloesung ist Meldung).
_TEIL_FELDER = ("von", "bis", "laeuft", "ausgelassen", "einstieg", "ende_vor")
#: Einstiege, hinter denen die Vorfeld-Knoten laufen (sie verlangen das Vorfeld).
_VORFELD_EINSTIEGE = ("plandoc_node", "kontra_node", "treue_node", "gegencheck_node")


def _teil_angaben(state) -> dict:
    """Die Mitgaben aus dem Zustand in der Feld-Form der Tafel."""
    angaben = {feld: state.get(feld) for feld in (
        "plan_auftrag", "native", "konzept_doc", "hauptplan_doc", "build_cli",
        "build_model", "build_task_file", "build_out_dir", "test_path",
        "prompt_file", "plan_modell", "plan_modell_grund", "bau_modell_override")}
    angaben["plan_doc"] = state.get("plan_docs")
    return angaben


def _zustand_schreiben(pfad, zustand, *, laut: bool) -> bool:
    """Atomarer Zustand; Zwischenstand best-effort, Endstand verbindlich.

    Windows-Wiederholungen kommen unverändert aus adapter_puls (8 Versuche,
    erste Pause 0,01 s, verdoppelt; dort begründet), keine eigene Stoppuhr.
    """
    from adapter_puls import schreibe_puls

    geschrieben = schreibe_puls(pfad, json.loads(json.dumps(zustand, default=str)))
    if not geschrieben and laut:
        raise OSError("Zustandsdatei %s nicht schreibbar" % pfad)
    return geschrieben


ERBE_AB_STATIONEN = ("bau",)


def _erbe_aus_altem_faden(compiled, config, state_in, teil):
    """Baubericht immer, offene Maengel nur ab Bau bei gleicher Plan-Fassung erben.

    Der Bericht gehoert zum Code im Zweig, nicht zur Plan-Fassung. Eine einmalige
    Herkunftszeile nennt den getesteten Commit des Vorlaufs fuer den Pruefer.
    Entschiedene Einwaende bleiben im alten Faden als Runden-Beleg, werden aber
    samt Wortlaut und Rundenstand nicht vererbt (unabhaengig vom Einstieg).
    """
    alt = compiled.get_state(config).values or {}
    erbe = {}
    bericht = alt.get("bau_bericht", "")
    if bericht.strip():
        herkunft = "[BERICHT] Aus dem Vorlauf uebernommen; getesteter Commit: "
        zeilen = bericht.split("\n")
        bisher = next((z.removeprefix(herkunft) for z in zeilen if z.startswith(herkunft)), "")
        commit = alt.get("test_commit_sha") or bisher or "unbekannt"
        bericht = "\n".join(z for z in zeilen if not z.startswith(herkunft))
        bericht = herkunft + commit + "\n" + bericht
        erbe["bau_bericht"] = bericht
        sys.stderr.write("[BERICHT] Bau-Bericht aus dem Vorlauf uebernommen.\n")
    if alt.get("einwaende_entschieden"):
        sys.stderr.write("[ERBE] Einwaende entschieden: kein Mangel, kein Wortlaut, "
                         "kein Rundenstand uebernommen; Neustart bei null\n")
        return erbe
    if not teil or teil.get("von") not in ERBE_AB_STATIONEN:
        sys.stderr.write("[ERBE] Einstieg %s erbt nicht (erbt nur ab: %s)\n" %
                         (teil.get("von") if teil else "plan (Voll-Lauf)",
                          ", ".join(ERBE_AB_STATIONEN)))
        return erbe
    alter_fp = (alt.get("plan_fp_bau") or alt.get("erwarteter_plan_fp")
                or alt.get("freigegebener_plan_fp"))
    neuer_fp, _grund, _anzeige = _plan_pruefwert(
        plan_wurzel(state_in), state_in.get("plan_docs"))
    if not alt.get("plan_docs") or not state_in.get("plan_docs") or not alter_fp or not neuer_fp:
        sys.stderr.write("[ERBE] Plan-Stand nicht vergleichbar; erbt nicht\n")
        return erbe
    if alter_fp != neuer_fp:
        sys.stderr.write("[ERBE] Plan-Fassung geändert (%s → %s): Neustart bei null\n" %
                         (alter_fp, neuer_fp))
        return erbe
    maengel, neuer_stoff, marke = e2_maengel_fortschreiben(alt)
    erbe.update({"e2_maengel": maengel, "e2_report_fp": marke, "e2_task_file": None,
                 "audit_nogo_wortlaut": list(alt.get("audit_nogo_wortlaut") or []),
                 "audit_nogo_runden": alt.get("audit_nogo_runden") or 0})
    if neuer_stoff:
        erbe["audit_nogo_wortlaut"] = _audit_nogo_wortlaut(alt.get("pruefen_report"))
    zusatz = ("; Marke fehlt, Wortlaut-Vergleich" if not alt.get("e2_report_fp") else "")
    # Erst den gespeicherten Stand nennen, dann den noch ausstehenden Befund:
    # so bleibt sichtbar, warum der neue Auftrag einen Block mehr enthalten kann.
    if neuer_stoff:
        zusatz += "; jüngster Audit-Einwand angehaengt, jetzt %d Mängelblöcke" % len(maengel)
    sys.stderr.write("[ERBE] Plan-Fingerabdruck gleich (%s): Mängel %d, "
                     "Rundenstand %s übernommen%s\n" %
                     (neuer_fp, len(alt.get("e2_maengel") or []),
                      erbe["audit_nogo_runden"], zusatz))
    return erbe


def run(state_in: GraphState, state_out_path: Optional[str] = None,
        fortsetzen: Optional[str] = None, steuer_profil: Optional[str] = None,
        vorfeld_alias: Optional[str] = None,
        von: Optional[str] = None, bis: Optional[str] = None) -> GraphState:
    """Fuehrt den Graph-Lauf aus und schreibt den Zustand nach jedem Schritt.
    Laufend, nur Zustand, kein Wiederaufnahme-Einstieg (SYS-GRAPH-RESUME).

    W-GRAPH-KNOTEN-STEUERUNG-1 E1: `steuer_profil` benennt das Profil je Lauf
    (das Stellrad, Z8); es wird fail-closed geladen und bei JEDEM Fortsetzen
    NEU gelesen (Probe V3) — der Name kommt vom Aufrufer oder aus dem Faden.
    Der Alias `--vorfeld-tor` kommt als `vorfeld_alias` und wird auf
    Profil-Einstellungen abgebildet (R3).

    SYS-GRAPH-PFLEGE-01: `von`/`bis` waehlen den Teil (Stationen aus
    `scripts/graph_teile.py`; ohne Angabe der Voll-Lauf, unveraendert).
    `vorfeld_alias="aus"` ist Kurzform fuer `von="bau"`. Beim Fortsetzen kommt
    der Teil aus dem Faden; `von`/`bis` sind dann ein Aufruf-Fehler.

    SYS-GRAPH-PLANPHASE-01 E2: mit `fortsetzen` wird KEIN neuer Lauf gestartet,
    sondern der angehaltene Lauf derselben `welle_id` fortgesetzt. Der Zustand
    kommt dann aus der Checkpoint-Datenbank statt aus `state_in`; `state_in`
    liefert in diesem Fall nur noch die Reissleinen-Angaben (welle_id, Wurzel)
    und den Ablageort der Datenbank."""
    if state_out_path:
        try:
            Path(state_out_path).parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise OSError("Zustandsdatei %s: Elternordner nicht anlegbar: %s"
                          % (state_out_path, exc)) from exc
    state_in = dict(state_in)  # type: ignore[assignment]
    # E5 (#2224): Schreiben der Uebergabe nur mit ausdruecklicher Starter-Freigabe. Jeder echte
    # Lauf geht durch `run()`; fehlt das Feld (Alt-/Hand-Aufruf), gilt es hier ausdruecklich als
    # nicht freigegeben — kein Test- oder Teil-Lauf schreibt damit in den echten Worktree.
    if not state_in.get("uebergabe_lauf"):
        state_in["uebergabe_lauf"] = False

    # --- E1: das Steuer-Profil (Stellrad) lesen, fail-closed pruefen, die
    # Aliase abbilden (R3). Gilt beim Erst-Start wie bei jedem Fortsetzen;
    # gelistet wird der Stand laut (bei Wechsel alt -> neu). ---
    profil_name = steuer_profil
    if profil_name is None and fortsetzen is None:
        profil_name = state_in.get("steuer_profil_name")
    profil = None
    if fortsetzen is None or steuer_profil is not None:
        profil = dict(lade_steuer_profil(profil_name))

    # --- SYS-GRAPH-PFLEGE-01: der Teil (--von/--bis; `--vorfeld-tor aus` ist
    # Kurzform fuer `--von bau`). Pruefung vor jedem Faden-Eingriff. ---
    teil = None
    if fortsetzen is not None:
        if von is not None or bis is not None:
            block = ("--von/--bis beim Fortsetzen nicht möglich — der Teil steht "
                     "im Faden. Neuer Lauf ohne --fortsetzen: "
                     "python scripts/graph_starter.py --von <station> "
                     "(Start-Angaben kommen aus der Quittung).")
            state_in["teil_block_grund"] = block
            sys.stderr.write("[TEIL] ⛔ %s\n" % block)
            return state_in  # type: ignore[return-value]
        if vorfeld_alias == "aus":
            sys.stderr.write("[VORFELD-TOR] --vorfeld-tor aus ist beim Fortsetzen "
                             "wirkungslos — der Teil steht im Faden.\n")
    else:
        if vorfeld_alias == "aus":
            if von is not None or bis is not None:
                block = ("--vorfeld-tor aus ist Kurzform für --von bau und geht "
                         "nicht zusammen mit --von/--bis.")
                state_in["teil_block_grund"] = block
                sys.stderr.write("[VORFELD-TOR] ⛔ %s\n" % block)
                return state_in  # type: ignore[return-value]
            von = "bau"
            sys.stderr.write("[VORFELD-TOR] --vorfeld-tor aus = Kurzform für "
                             "--von bau.\n")
        if von is not None or bis is not None:
            try:
                aufgeloest = _teile.teil_pruefen(
                    von, bis, _teil_angaben(state_in),
                    schalter={"plan_doc": "--plan-docs"})
            except _teile.TeilFehler as exc:
                block = "Teil nicht fahrbar: %s" % exc
                state_in["teil_block_grund"] = block
                sys.stderr.write("[TEIL] ⛔ %s\n" % block)
                return state_in  # type: ignore[return-value]
            teil = {k: aufgeloest[k] for k in _TEIL_FELDER}
            state_in["teil"] = teil
            # Die Vorfeld-Knoten laufen nur bei einem Einstieg im Vorfeld;
            # `--von test`/`--von pruefung` (und bau/landung) schalten es aus.
            state_in["vorfeld_tor_scharf"] = teil["einstieg"] in _VORFELD_EINSTIEGE
            sys.stderr.write(aufgeloest["meldung"] + "\n")
    if teil is None and vorfeld_alias == "scharf":
        state_in["vorfeld_tor_scharf"] = True
    elif (fortsetzen is None and teil is None and state_in.get("produktiv")
          and not _ist_test_welle(state_in.get("welle_id"))
          and not state_in.get("vorfeld_tor_scharf")):
        # R4 — ohne Teil laeuft der Voll-Lauf: kein stiller Weg durch das
        # Vorfeld. Fehlt der Flag (Alt-Aufrufer), schaltet der Lauf laut an.
        state_in["vorfeld_tor_scharf"] = True
        sys.stderr.write(
            "[VORFELD-TOR] Plan-Prüfungen laufen immer (R4) — Vorfeld für "
            "Nicht-TEST-Bau-Lauf an.\n")

    if fortsetzen is None and teil is not None and "kontra" not in teil["laeuft"]:
        state_in.update(_kontra_angriffe_laden(state_in))
        if state_in.get("vorfeld_block_grund"):
            return state_in

    if (fortsetzen is None and state_in.get("vorfeld_tor_scharf")
            and _teile.station_lief(teil, "treue")):
        papier_fehler = _treue_papier_fehler(state_in)
        if papier_fehler:
            state_in["vorfeld_block_grund"] = papier_fehler
            sys.stderr.write("[VORFELD-TREUE] " + papier_fehler + "\n")
            return state_in

    # S1-2 (Audit-Runde 3): die Wurzel-Angabe wird HIER einmal geprueft — vor
    # jedem Knoten und vor jedem Unterprozess. Danach kann kein Tor mehr ueber
    # einen unbrauchbaren Wert stolpern, und der Abbruch ist Klartext statt
    # Traceback. Fangen an fuenf Stellen waere wieder Aufzaehlung gewesen.
    _wurzel_fehler = _pruefe_wurzel_angabe(state_in)
    if _wurzel_fehler:
        state_in["invarianten_block_grund"] = _wurzel_fehler
        sys.stderr.write("[WURZEL] ⛔ %s\n" % _wurzel_fehler)
        return state_in  # type: ignore[return-value]

    # SYS-GRAPH-STUFE1 E4 — produktiver Start. `TEST-`-Wellen laufen unveraendert
    # am Tor vorbei (Rueckfall-Schalter: ohne `produktiv` gilt exakt die alte
    # Reissleine). W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: der Start prueft die
    # Schalter-Invarianten (i-iii, vii-ix) und den Ticket-Zweig (iv). Die
    # Bau-Freigabe (v) entsteht erst nach dem Plan-Gegencheck (bzw. am Go eines
    # Profil-Halts) und greift deshalb ab `build_node` ueber
    # `_require_test_welle(state["welle_id"], state)` — vor jedem Unterprozess.
    if not _ist_test_welle(state_in.get("welle_id")):
        if not state_in.get("produktiv"):
            _require_test_welle(state_in["welle_id"])  # unveraendert: harter Stop
        vor_gruende = []
        schalter_ok, schalter_grund = pruefe_schalter_invarianten(state_in)
        if not schalter_ok:
            vor_gruende.append(schalter_grund)
        zweig_ok, zweig_grund = pruefe_ticket_zweig(state_in)
        if not zweig_ok:
            vor_gruende.append("(iv) %s" % zweig_grund)
        if vor_gruende:
            block = "Produktiv-Invarianten-Tor: " + " | ".join(vor_gruende)
            state_in["invarianten_block_grund"] = block
            sys.stderr.write("[INVARIANTEN-TOR] ⛔ %s\n" % block)
            return state_in  # type: ignore[return-value]
    else:
        _require_test_welle(state_in["welle_id"])

    # SYS-GRAPH-PFLEGE-01 E2, Sicherung (v): laeuft der Plan-Gegencheck nicht
    # im Teil, bindet der Start den Pruefwert der Plan-Dokumente; aendert sich
    # der Plan im Lauf, endet er vor dem naechsten Knoten. Ohne Plan-Dokument
    # gibt es nichts zu binden — laut als `freigabe_ausgelassen`. Gerechnet
    # VOR jedem Faden-Eingriff, gesetzt nach dem Raeumen des Fadens.
    start_bindung = None
    if (fortsetzen is None and teil is not None
            and not _teile.station_lief(teil, "gegencheck")
            and not _ist_test_welle(state_in.get("welle_id"))):
        if state_in.get("plan_docs"):
            fp, fp_grund, _anzeige = _plan_pruefwert(
                plan_wurzel(state_in), state_in["plan_docs"])
            if fp is None:
                block = ("Freigabe: Plan-Prüfwert beim Start nicht berechenbar "
                         "(%s) — ohne ihn bindet nichts die Fassung; benanntes "
                         "Ende vor dem Lauf." % fp_grund)
                state_in["freigabe_block_grund"] = block
                sys.stderr.write("[FREIGABE] ⛔ %s\n" % block)
                return state_in  # type: ignore[return-value]
            start_bindung = {"freigegebener_plan_fp": fp, "erwarteter_plan_fp": fp}
        else:
            start_bindung = {"freigabe_ausgelassen": True}

    # Fail-fast: eine kaputte Policy-Datei soll VOR dem ersten Subprozess
    # auffallen, nicht mitten im Lauf (ValueError mit Klartext).
    policy = eskalation.lade_policy()

    if _eskalation_an(state_in) and not state_in.get("lauf_start_ts"):
        state_in["lauf_start_ts"] = time.time()

    # SYS-GRAPH-STUFE1 E1: Erst-Modellwahl am Tor (abschaltbar, LAUT — nie still, P0).
    # Nur die Bauer-Station; der Pruefer bleibt der gegencheck-Paar-Logik ueberlassen
    # (stations_profil.json: pruefer.erstwahl=false, Grund dort). Fehlt das Profil -> None
    # -> unveraendert das durchgereichte --build-cli/--build-model.
    _profil = lade_stations_profil()
    try:
        _wahl_bauer = erstwahl("bauer", _profil)
    except ErstwahlKontingentLeer as exc:
        if fortsetzen is None and _teile.station_lief(teil, "bau"):
            state_in["vorfeld_block_grund"] = str(exc)
            sys.stderr.write("[ERSTWAHL] ⛔ %s\n" % exc)
            return state_in  # type: ignore[return-value]
        sys.stderr.write("[ERSTWAHL] HINWEIS: %s; kein frischer Bau-Start, "
                         "durchgereichtes Modell bleibt.\n" % exc)
        _wahl_bauer = None
    if _wahl_bauer:
        _cli, _model = _wahl_bauer
        if (_cli, _model) != (state_in.get("build_cli"), state_in.get("build_model")):
            sys.stderr.write(
                "[ERSTWAHL] bauer: Stations-Profil waehlt %s/%s (statt durchgereicht %s/%s)\n"
                % (_cli, _model, state_in.get("build_cli"), state_in.get("build_model"))
            )
        state_in["build_cli"], state_in["build_model"] = _cli, _model

    # Auch hier nur uebergeben, wenn gesetzt — dieselbe Ruecksicht auf
    # fremde Doppelgaenger wie bei `run` (siehe `main`).
    _db = state_in.get("checkpoint_db")
    compiled = build_graph(_db) if _db else build_graph()
    config = {
        "configurable": {"thread_id": state_in["welle_id"]},
        "recursion_limit": recursion_limit(policy),
    }
    # W-LANGFUSE-GRAPH-1 E3: Langfuse-Handler + feste Spur-Kennung aus der
    # welle_id (Erst- und --fortsetzen-Prozess = EINE Spur) + K6-Schalter.
    # fail-open und laut (graph_telemetrie); Graph-Logik bleibt unberuehrt.
    config = _telemetrie.mit_telemetrie(
        config, state_in["welle_id"], state_in.get("set_id"),
        _telemetrie.schalter_aus_state(state_in, _profil is not None))
    # W-GRAPH-KNOTEN-STEUERUNG-1 — der Wiederaufsetz-Einstieg: am dynamischen
    # Antwort-Halt mit `Command(resume=...)`, am statischen Profil-Halte­punkt
    # mit `update_state(...)` + `invoke(None)` (der statische Halt nimmt
    # keinen Antwort-Wert an, Probe V6). Das Profil wird in beiden Faellen
    # NEU gelesen (Z8, Probe V3) und in den Faden geschrieben.
    if fortsetzen is not None:
        fehl_grund, halt_art, next_knoten, faden_werte = _fortsetzen_stand(
            compiled, config)
        if fehl_grund:
            state_in["bau_go_block_grund"] = fehl_grund
            sys.stderr.write("[HALT] ⛔ %s\n" % fehl_grund)
            return state_in  # type: ignore[return-value]
        # Profil NEU lesen (Z8): Name vom Aufrufer oder aus dem Faden.
        alt_name = (faden_werte or {}).get("steuer_profil_name")
        profil_name_gewuenscht = steuer_profil if steuer_profil is not None else alt_name
        if alt_name and profil_name_gewuenscht and alt_name != profil_name_gewuenscht:
            sys.stderr.write(
                "[STEUER-PROFIL] Profil-Wechsel: %s -> %s (der Rest des "
                "Laufs gilt neu)\n" % (alt_name, profil_name_gewuenscht))
        profil_neu = dict(lade_steuer_profil(profil_name_gewuenscht))
        profil_feld = steuer_profil_zustand(profil_neu)
        profil_feld["statisch_halt_vor"] = None
        # Ticket #1266: ein beim Fortsetzen uebergebenes Kern-Budget-Go
        # (in main formgeprueft) geht in den Faden; ohne Angabe bleibt der
        # gespeicherte Wert. Reist ueber profil_feld in beide Halt-Arten.
        if state_in.get("kern_budget_go") is not None:
            profil_feld["kern_budget_go"] = state_in["kern_budget_go"]
        # SYS-GRAPH-PFLEGE-01 E1: dasselbe fuer Hans' Regel-Go am Regel-Halt
        # (4) — ohne ihn oeffnet der Halt nicht (kein stiller Wegfall).
        if state_in.get("regel_go") is not None:
            profil_feld["regel_go"] = state_in["regel_go"]
        for feld in ("halte_h4", "halte_beispiele", "halte_h4_herkunft"):
            profil_feld[feld] = state_in.get(feld, "Grundstellung" if feld.endswith("herkunft") else "an")
        # #3177: wie die Stellungen oben frisch aus diesem Aufruf, nie aus dem alten Faden.
        profil_feld["tafel_gilt"] = state_in.get("tafel_gilt", False)
        # E5 (#2224): ein beim Fortsetzen angegebener --fuellstand geht in den Faden
        # (ueberschreibt einen offenen Wert); ohne Angabe bleibt der gespeicherte.
        if state_in.get("fuellstand") is not None:
            profil_feld["fuellstand"] = state_in["fuellstand"]
        if state_in.get("plan_modell") is not None:
            profil_feld["plan_modell"] = state_in["plan_modell"]
            profil_feld["plan_modell_grund"] = state_in.get("plan_modell_grund")
        if state_in.get("uebergabe_lauf"):    # nur der Starter schaltet das Schreiben ein (Runde 8)
            profil_feld["uebergabe_lauf"] = True
        # SYS-GRAPH-PFLEGE-01 E9: ein beim Fortsetzen angegebener
        # --pruefer-override (in main formgeprueft) geht je Slot
        # zusammengefuehrt in den Faden (gespeicherte Liste, darueber die
        # neuen Slots); ohne Angabe bleibt der gespeicherte Wert. Kein
        # Eskalations-Wechsel: modell_wechsel/wechsel_vermerk bleiben.
        if state_in.get("pruefer_override"):
            je_slot = {int(e[0]): tuple(e) for e in
                       ((faden_werte or {}).get("pruefer_override") or [])}
            je_slot.update({int(e[0]): tuple(e)
                            for e in state_in["pruefer_override"]})
            profil_feld["pruefer_override"] = [je_slot[s]
                                               for s in sorted(je_slot)]
            vorgaben = (faden_werte or {}).get("aufrufer_vorgaben")
            if vorgaben is not None:
                neu = {int(e[0]): tuple(e) for e in
                       [*vorgaben["pruefer_override"], *state_in["pruefer_override"]]}
                profil_feld["aufrufer_vorgaben"] = dict(
                    vorgaben, pruefer_override=[neu[s] for s in sorted(neu)])
            # Runde 2: stehen nach der Zusammenfuehrung beide Slots fest, muss
            # das Paar aus zwei Familien sein (wie gegencheck es spaeter
            # verlangt) — sonst Ende VOR dem Fortsetzen.
            if 0 in je_slot and 1 in je_slot:
                import gegencheck
                m0, m1 = je_slot[0][2], je_slot[1][2]
                f0, f1 = gegencheck.familie(m0), gegencheck.familie(m1)
                # #6085: nur bei `familien=an`; Tafel erst bei Mangel gelesen.
                if f0 is not None and f0 == f1 and not gegencheck.familien_frei(
                        argparse.Namespace(
                            welle_id=(state_in.get("welle_id")
                                      or (faden_werte or {}).get("welle_id")),
                            set_id=(state_in.get("set_id")
                                    or (faden_werte or {}).get("set_id")))):
                    state_in["bau_go_block_grund"] = (
                        "--pruefer-override beim Fortsetzen: Slot 0 (%s) und "
                        "Slot 1 (%s) gehoeren beide zur Familie %r — es braucht "
                        "ZWEI verschiedene Familien; ein Slot kann aus dem "
                        "Faden stammen (gespeichert). Abbruch vor dem "
                        "Fortsetzen." % (m0, m1, f0))
                    sys.stderr.write("[HALT] ⛔ %s\n" % state_in["bau_go_block_grund"])
                    return state_in  # type: ignore[return-value]
        # Halte hinter dem wartenden Knoten greifen beim Fortsetzen nicht
        # erneut als Haltepunkt (der Lauf steht bereits davor).
        _profil_halt_vor = list(profil_neu["halte_vor"])
        _profil_halt_nach = list(profil_neu["halte_nach"])
        # Der Teil kommt aus dem Faden; sein Ende bleibt (Beispiel 13).
        teil = (faden_werte or {}).get("teil")
        sys.stderr.write(
            "[STEUER-PROFIL] aktives Profil: %s — Haltepunkte vor: %s; nach: %s\n"
            % (profil_neu["name"], _profil_halt_vor, _profil_halt_nach))
        if halt_art == "dynamisch":
            eingabe = Command(resume=fortsetzen, update=profil_feld)
        else:
            # Statischer Profil-Halt: kein Antwort-Wert (V6) — `go`/`go:<fp>`
            # schreiben das menschliche Freigabe-Feld VOR dem Fortsetzen
            # per `update_state` (Bau-Frage H8), dann `invoke(None)`.
            wert = str(fortsetzen).strip()
            erwarteter_fp = str(
                (faden_werte or {}).get("erwarteter_plan_fp") or "").strip()
            test_welle = _ist_test_welle(state_in.get("welle_id"))
            update_feld: dict = dict(profil_feld)
            if wert.lower().startswith(BAU_GO_JA + ":"):
                angehaengt = wert[len(BAU_GO_JA) + 1:].strip()
                if not erwarteter_fp or test_welle:
                    state_in["bau_go_block_grund"] = (
                        "am statischen Profil-Halt ist ein Fingerabdruck-"
                        "Anhang (go:<fp>) nicht erwartbar — gezeigt wurde "
                        "keiner (TEST-Welle oder Lauf ohne Freigabe-"
                        "Bindung). Nacktes %r genügt hier." % BAU_GO_JA)
                    sys.stderr.write("[HALT] ⛔ %s\n" % state_in["bau_go_block_grund"])
                    return state_in  # type: ignore[return-value]
                if angehaengt != erwarteter_fp:
                    state_in["bau_go_block_grund"] = (
                        "menschliche Bestaetigung des Plan-Fingerabdrucks "
                        "fehlt/abweichend: angehaengt %r, gezeigt %s. "
                        "Protokoll: '%s:<plan_fp>'." % (angehaengt, erwarteter_fp, BAU_GO_JA))
                    sys.stderr.write("[HALT] ⛔ %s\n" % state_in["bau_go_block_grund"])
                    return state_in  # type: ignore[return-value]
                sys.stderr.write(
                    "[HALT] ✅ Freigabe erhalten — Plan-Fingerabdruck "
                    "bestaetigt (%s).\n" % angehaengt)
                update_feld["menschlich_bestaetigter_plan_fp"] = angehaengt
            elif wert.lower() == BAU_GO_JA:
                if erwarteter_fp and not test_welle:
                    state_in["bau_go_block_grund"] = (
                        "menschliche Bestaetigung des Plan-Fingerabdrucks "
                        "fehlt/abweichend: nacktes %r, gezeigt wurde "
                        "Plan-Fingerabdruck %s. Protokoll: '%s:<plan_fp>'."
                        % (BAU_GO_JA, erwarteter_fp, BAU_GO_JA))
                    sys.stderr.write("[HALT] ⛔ %s\n" % state_in["bau_go_block_grund"])
                    return state_in  # type: ignore[return-value]
                sys.stderr.write("[HALT] ✅ Freigabe erhalten (%r) — der "
                                 "Bau laeuft an.\n" % wert)
            else:
                state_in["bau_go_block_grund"] = (
                    "kein gueltiger Fortsetzungs-Wert am statischen "
                    "Profil-Halt: Antwort %r; erlaubt %r bzw. '%s:<fp>' "
                    "(die geprüfte Fassung genau so freigeben)."
                    % (wert, BAU_GO_JA, BAU_GO_JA))
                sys.stderr.write("[HALT] ⛔ %s\n" % state_in["bau_go_block_grund"])
                return state_in  # type: ignore[return-value]
            compiled.update_state(config, update_feld)
            eingabe = None
    else:
        # E2 — WURZEL-FIX, nicht Bequemlichkeit: ein NEUER Lauf raeumt den
        # Faden seiner Welle vorher ab. Der `thread_id` ist die `welle_id`
        # und damit ueber Laeufe hinweg gleich; seit der Speicher auf der
        # Platte liegt, wuerde ein zweiter Lauf sonst auf dem Rest des
        # ersten aufsetzen — Zaehler, Ergebnisse und `versions_seen` aus
        # einem fremden Lauf. Gemessen an der eigenen Testreihe: dort lief
        # ein Knoten ein zweites Mal, weil der Vorlauf noch im Faden stand.
        # E2 baut ausdruecklich KEINE Absturz-Wiederaufnahme (das ist
        # SYS-GRAPH-RESUME). Offene Maengel und Audit-Zaehler werden nur ab Bau
        # bei gleicher Plan-Fassung und ohne Entscheidung geerbt. Entschiedene
        # Einwaende bleiben nur im Vorlauf als Beleg. Der Baubericht gehoert zum
        # Code im Zweig und reist bei jedem Einstieg mit; andere Ergebnisse
        # bleiben laufgebunden.
        # W-b6 (Bauteil 4): ein WARTENDER Halt auf diesem Faden
        # wird nicht mehr still geraeumt — laut abgewiesen; nur
        # `--halt-verwerfen` wirft den alten Halt ausdruecklich weg.
        state_in["aufrufer_vorgaben"] = {
            feld: list(state_in.get(feld) or [])
            for feld in ("pruefer_override", "effort_override")}
        halt_grund = _wartender_halt_grund(compiled, config)
        if halt_grund:
            if not state_in.get("halt_verwerfen"):
                state_in["bau_go_block_grund"] = halt_grund
                sys.stderr.write("[HALT] ⛔ %s\n" % halt_grund)
                return state_in  # type: ignore[return-value]
            sys.stderr.write(
                "[HALT] ⚠ wartender Halt auf Faden %r wurde "
                "AUSDRUECKLICH verworfen (--halt-verwerfen) — der Faden "
                "wird geraeumt, der alte Halt ist damit verloren.\n"
                % state_in.get("welle_id"))
        # Wiederholte Landung derselben Welle: ein bereits geschriebener
        # Kommentar bleibt geschrieben, auch wenn landen/Marke scheiterte.
        if teil and teil.get("laeuft") == ["landung"]:
            alt = compiled.get_state(config).values or {}
            for feld in ("regel_protokoll_geschrieben", "regel_protokoll_marke_offen"):
                state_in[feld] = bool(alt.get(feld))
            state_in["regel_protokoll_fp"] = alt.get("regel_protokoll_fp")
            aktueller_fp = _regel_halt_fingerabdruck(
                _regel_diff_befund(arbeits_wurzel(state_in)))
            if (state_in["regel_protokoll_fp"] is not None
                    and aktueller_fp != state_in["regel_protokoll_fp"]):
                state_in["regel_protokoll_geschrieben"] = False
        erbe = _erbe_aus_altem_faden(compiled, config, state_in, teil)
        _faden_abraeumen(compiled, config)
        state_in.update(erbe)
        # E1: aktives Profil in den Erst-State — der Faden traegt Namen +
        # Haltepunkt-Listen fuer status und jedes Fortsetzen.
        state_in.update(steuer_profil_zustand(profil))
        # Ein neuer Faden erbt keine Freigabe aus Eingabedaten.
        state_in["freigegebener_plan_fp"] = None
        if start_bindung:
            state_in.update(start_bindung)
            if start_bindung.get("freigabe_ausgelassen"):
                sys.stderr.write(
                    "[FREIGABE] ⚠ Teil ohne Plan-Gegencheck und ohne Plan-"
                    "Dokument — nichts bindet die Fassung gegen Änderung im "
                    "Lauf (freigabe_ausgelassen).\n")
            else:
                sys.stderr.write(
                    "[FREIGABE] Teil ohne Plan-Gegencheck — Plan-Prüfwert beim "
                    "Start gebunden (%s); ändert sich der Plan im Lauf, endet "
                    "er vor dem nächsten Knoten.\n"
                    % start_bindung["freigegebener_plan_fp"])
        profil_name = profil["name"]
        halt_vor_nennung = ", ".join(profil["halte_vor"]) or "keine"
        halt_nach_nennung = ", ".join(profil["halte_nach"]) or "keine"
        sys.stderr.write(
            "[STEUER-PROFIL] aktives Profil: %s — Haltepunkte vor: %s; "
            "nach: %s\n" % (profil_name, halt_vor_nennung, halt_nach_nennung))
        eingabe = state_in
        _profil_halt_vor = list(profil["halte_vor"])
        _profil_halt_nach = list(profil["halte_nach"])
    # Haltepunkte ausschliesslich aus dem Steuer-Profil: NUR bei nichtleeren
    # Listen werden die kwargs ueberhaupt an den invoke uebergeben — ein
    # Alt-Doppelgaenger mit alter invoke-Signatur bricht nicht unnötig.
    # SYS-GRAPH-PFLEGE-01 E1: das Ende des Teils ist ein Haltepunkt vor dem
    # ersten Knoten hinter `--bis` — kein Halt, Exit 0 (main()).
    if teil and teil.get("ende_vor") and teil["ende_vor"] not in _profil_halt_vor:
        _profil_halt_vor = list(_profil_halt_vor) + [teil["ende_vor"]]
    _invoke_kw: dict = {}
    if _profil_halt_vor:
        _invoke_kw["interrupt_before"] = _profil_halt_vor
    if _profil_halt_nach:
        _invoke_kw["interrupt_after"] = _profil_halt_nach
    try:
        final_state = None
        for stand in compiled.stream(eingabe, config=config, stream_mode="values", **_invoke_kw):
            final_state = stand
            if state_out_path:
                _zustand_schreiben(state_out_path, stand, laut=False)
        if final_state is None:
            raise RuntimeError("Graph-Stream lieferte keinen Zustand — kein Endstand schreibbar.")
        _telemetrie.lauf_ende(state_in["welle_id"], final_state)  # K8, vor flush
        # Statischer Profil-Halt: `next` nichtleer, OHNE `__interrupt__` —
        # der Lauf haengt am Haltepunkt aus dem Profil (Beispiel 2). Die
        # Kennung reist im finalen State zum Ausgang (Exit 2 in main()).
        if not final_state.get("__interrupt__"):
            try:
                _snap_end = compiled.get_state(config)
                _naechste = tuple(getattr(_snap_end, "next", None) or ())
            except Exception:  # noqa: BLE001 — erkannt nur ohne Fehler
                _naechste = ()
            teil_faden = final_state.get("teil") or {}
            if (_naechste and teil_faden.get("ende_vor")
                    and _naechste == (teil_faden["ende_vor"],)):
                # Teil-Ende: kein Halt, nichts in den Faden (ein neuer Lauf
                # raeumt ihn ohne --halt-verwerfen).
                final_state = dict(final_state)
                final_state["teil_ende_vor"] = teil_faden["ende_vor"]
                if not _teile.station_lief(final_state.get("teil"), "landung"):
                    hinweis_status, hinweis_fehler = _hinweis_kommentar_schreiben(final_state)
                    if hinweis_status == "fehler":
                        final_state["abschluss_block_grund"] = hinweis_fehler
                _uebergabe_schreiben(final_state)
                # Neutral: das Urteil (✅/⛔) steht nur einmal, in main().
                sys.stderr.write(
                    "[TEIL] Teil-Ende erreicht — von %s bis %s, Ende vor %s "
                    "(kein Halt); Wertung folgt.\n"
                    % (teil_faden.get("von"), teil_faden.get("bis"),
                       teil_faden["ende_vor"]))
            elif (not _naechste and not final_state.get("abbruch_grund")
                    and not final_state.get("abschluss_ergebnis")
                    and ((final_state.get("pruefen_verdict") == "GO"
                          and final_state.get("pruefen_returncode") == 0)
                         or _router_urteil_bindet_nicht(final_state))
                    and _teile.station_lief(final_state.get("teil"), "pruefung")
                    and _abschluss_bereit(final_state)
                    and (_hinweise_unlesbar(final_state)
                         or _hinweise_ungesichtet(final_state))):
                # #3236: Wortlaut sichern; der Router ordnet vor der Landung ein.
                final_state = dict(final_state)
                final_state["teil_ende_vor"] = "abschluss_node"
                if _hinweise_ungesichtet(final_state):
                    hinweis_status, hinweis_fehler = _hinweis_kommentar_schreiben(final_state)
                    if hinweis_status == "fehler":
                        final_state["abschluss_block_grund"] = hinweis_fehler
                _uebergabe_schreiben(final_state)    # E5: auch das Teil-Ende schreibt
                final_state["hinweis_teil_ende"] = _hinweis_teilende_text(
                    final_state)
                sys.stderr.write(
                    "[TEIL] Teil-Ende erreicht — Hinweis-Teil-Ende vor "
                    "abschluss_node (kein Halt): %s; Wertung folgt.\n"
                    % final_state["hinweis_teil_ende"])
            elif _naechste:
                final_state = dict(final_state)
                final_state["statisch_halt_vor"] = list(_naechste)
                compiled.update_state(
                    config, {"statisch_halt_vor": list(_naechste)})
                _uebergabe_schreiben(final_state)    # E5: auch der statische Profil-Halt schreibt
    except GraphRecursionError as exc:
        # Nie stiller Absturz: derselbe Abbruch-Weg, nur ohne weiteren Knoten.
        final_state = dict(state_in)
        final_state["abbruch_grund"] = (
            "LangGraph-recursion_limit=%d gerissen (%s) — die eigene Obergrenze "
            "hat nicht zuerst gegriffen. Lauf abgebrochen."
            % (config["recursion_limit"], exc)
        )
        sys.stderr.write("[ESKALATION-ABBRUCH] %s\n" % final_state["abbruch_grund"])
    finally:
        # W-LANGFUSE-GRAPH-1: Senden VOR dem Halt (invoke kehrt am Halt-
        # `interrupt` zurueck) und vor Prozess-Ende/Ausnahme — ohne Senden
        # gehen die Beobachtungen bei hartem Prozessende verloren.
        _telemetrie.flush()

    if state_out_path:
        _zustand_schreiben(state_out_path, final_state, laut=True)

    # E2/STEUERUNG: ein an einem Halt wartender Lauf hat nicht gebaut und
    # nicht getestet — der Gate-Melder haette hier nichts zu melden ausser
    # dem Selbstverstaendlichen und wuerde dafuer `git rev-parse` rufen.
    # Ausgelassen, nicht unterdrueckt: sobald der Lauf fortgesetzt ist,
    # meldet er wie immer.
    lauf_wartet = (bau_go_wartet(final_state)
                   or bool(final_state.get("statisch_halt_vor"))
                   or bool(final_state.get("teil_ende_vor")))
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E3: `landen` rebast, HEAD kann sich aendern; der
    # Melder nennte einen gelandeten Lauf sonst veraltet.
    gelandet = final_state.get("abschluss_ergebnis") in _ABSCHLUSS_GELANDET
    if not lauf_wartet and not gelandet:
        gate_ok, gate_grund = _check_test_gate(final_state)
        if not gate_ok:
            print(f"[TEST-GATE] ⚠ {gate_grund}")

    return final_state


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "W-GRAPH-2 Prototyp: bauen->pruefen als LangGraph-Zustandsmaschine. "
            "NUR gegen TEST-*-Wellen, kein Produktiv-Pfad."
        )
    )
    parser.add_argument("--welle-id", required=True, help="Muss mit TEST- beginnen.")
    parser.add_argument("--set-id", required=True)
    # SYS-GRAPH-PFLEGE-01 E2: Pflicht nach Tafel (`scripts/graph_teile.py`) —
    # im Voll-Lauf wie bisher alle (main()), im Teil nur die seiner Stationen.
    import build as _build  # noqa: E402  (die EINE Wahrheit: schreibfaehige Zweige)
    parser.add_argument("--build-cli", default=None,
                        choices=tuple(_build.SCHREIBFAEHIGE_CLIS))
    parser.add_argument("--build-model", default=None)
    parser.add_argument("--wahl-grund", default=None)
    parser.add_argument("--beispiel-auftrag", default=None, metavar="PFAD")
    parser.add_argument("--beispiel-test", action="append", default=None, metavar="PFAD")
    parser.add_argument("--beispiel-cli", default=None)
    parser.add_argument("--beispiel-model", default=None)
    parser.add_argument("--build-task-file", default=None)
    parser.add_argument("--build-out-dir", default=None)
    parser.add_argument("--test-path", action="append", default=None,
                        help="Ein oder mehrere Test-Pfade; je Pfad --test-path wiederholen.")
    # S1-2 (SYS-BAUSYSTEM-01): welcher Baum GEBAUT und GEPRUEFT wird. OPTIONAL;
    # ohne Angabe gilt die Steuer-Wurzel und der Lauf verhaelt sich wie bisher.
    # Seit W-GRAPH-ABSCHLUSS-KNOTEN-1 E2 auch die Wurzel des Plan-Pruefwerts (v)
    # und des Ticket-Zweigs (iv).
    # Ein ausdruecklich leerer Wert ist ein Aufruf-Fehler, kein stiller
    # Rueckfall (Audit-Runde 2) — abgefangen in `arbeits_wurzel`, hier nur
    # benannt, damit die Hilfe nicht schweigt.
    parser.add_argument("--workspace-root", default=None,
                        help="OPTIONAL (S1-2): Baum, der gebaut und geprueft "
                             "wird. Wirkt auf pytest-Arbeitsverzeichnis, "
                             "Commit-Stempel, Uebernahme-Tor und die "
                             "Durchreichung an build.py. Ohne Angabe: die "
                             "Wurzel dieses Skripts (unveraendert).")
    # W-FREMDKOPIE-2: Plan-Papiere bleiben im Steuer-Ordner, auch wenn
    # `--workspace-root` ein Werkstueck ausserhalb nennt. `graph_starter.py`
    # setzt den Schalter mit `--workspace-root` mit.
    parser.add_argument("--plan-im-steuerordner", action="store_true",
                        help="OPTIONAL (W-FREMDKOPIE-2): Plan-Papiere aus der "
                             "Steuer-Wurzel lesen statt aus --workspace-root.")
    parser.add_argument("--native", default=None)
    # 65-t1124 / 65-t1136: Formpruefung vor jedem Modellstart in main.
    parser.add_argument("--pruefer-override", action="append", metavar="SLOT=CLI:MODEL")
    parser.add_argument("--prompt-file", default=None)
    # SYS-GRAPH-PFLEGE-01 E1: den Graphen teilweise fahren.
    parser.add_argument(
        "--von", default=None, choices=_teile.STATIONEN, metavar="STATION",
        help="Erste Station des Teils (%s; Vorgabe: plan). Der Bauplatz "
             "(plan_node) wird immer geprüft." % " ".join(_teile.STATIONEN))
    parser.add_argument(
        "--bis", default=None, choices=_teile.STATIONEN, metavar="STATION",
        help="Letzte Station des Teils (Vorgabe: landung). Das Ende ist kein "
             "Halt: Exit 0, ein neuer Lauf räumt den Faden. Bei fehlendem/"
             "unlesbarem Prüf-Bericht endet der Lauf nach `pruefung` als "
             "Teil-Ende vor abschluss_node; nach Lesen des Rohbefunds "
             "`--von landung`. Offene Hinweise werden vor der Landung "
             "gesichert und danach gesichtet (WFB-AUDIT-00).")
    parser.add_argument("--state-out", default=None)
    # W-GRAPH-KNOTEN-STEUERUNG-1 E1: das Steuer-Profil (das Stellrad, Z8) —
    # Name aus config/steuer_profil.json; ohne Namen gilt `standard` (R1).
    parser.add_argument(
        "--steuer-profil", default=None, metavar="NAME",
        help="Profil-Name aus config/steuer_profil.json (Standard `standard`, "
             "`test` = ganz durchlaufen, `vor_bau` = Halt vor dem Bau "
             "oder ein eigener Regie-Profil-Eintrag mit halte_vor/"
             "halte_nach). Unbekanntes Profil oder unbekannter Knoten -> "
             "lauter Abbruch, nie stiller Rückfall. Bei jedem Fortsetzen "
             "NEU gelesen (Z8).",
    )
    # Der feste Bau-Go-Knoten ist abgeschafft; "vor dem Bau anhalten" ist das Profil
    # `vor_bau` ('Fortsetzen mit --fortsetzen go:<plan_fp>'). W-RG-9: der frühere
    # Bau-Go-Alias ist gefallen.
    # Ticket #1266: Hans' Kern-Budget-Go reist als Wortlaut in die Commit-
    # Nachricht des Commit-Knotens; keine Vorgabe, der Graph erzeugt nie eins.
    parser.add_argument(
        "--kern-budget-go", dest="kern_budget_go", default=None,
        metavar="'JJJJ-MM-TT WORTLAUT'",
        help="Hans' Kern-Budget-Go im Wortlaut; der Commit-Knoten haengt die "
             "Zeile 'Kern-Budget-Go: <Wert>' an seine Nachricht (Waechter "
             "scripts/hooks/checks/kern_budget.py). Fehlform = Aufruf-Fehler, "
             "Exit 1. Ohne Angabe keine Go-Zeile.",
    )
    # SYS-PRUEF-MASS-01 W1: die Pruef-Stufe des Laufs — nur Doku/Meldung und die
    # Hochstufung am Loeschungs-Tor; KEIN Halt und keine Route liest sie.
    parser.add_argument(
        "--pruef-stufe", dest="pruef_stufe", default=None,
        choices=_pruef_stufe.STUFEN,
        help="Pruef-Stufe dieses Laufs (%s; SYS-PRUEF-MASS-01 W1). Ohne Angabe "
             "keine Stufe. Feste Halte lesen sie nie — sie gelten in jeder Stufe "
             "gleich; eine Loeschung/ein Schnitt im Regel-Diff hebt sie auf "
             "`schwer`." % "/".join(_pruef_stufe.STUFEN),
    )
    # SYS-GRAPH-PFLEGE-01 E1 (b2): Hans' Go am Regel-Halt (4) vor der Landung.
    # Der Graph erzeugt nie einen Wortlaut; er prueft nur die Form (einzeilig,
    # mit Datum, Leser des Waechters kern_budget) und reicht durch. Ohne
    # gueltige Angabe endet der Regel-Halt benannt ("Halt (4): Hans' Go fehlt").
    parser.add_argument(
        "--regel-go", dest="regel_go", default=None,
        metavar="'JJJJ-MM-TT WORTLAUT'",
        help="Hans' Go am Regel-Halt (4) vor der Landung (Regel-/Skill-/Hook-"
             "Dateien im Zweig-Diff): Form '<JJJJ-MM-TT> <Hans-Wortlaut>' "
             "(einzeilig, geprueft mit dem Leser des Waechters kern_budget); "
             "je Loeschung/Schnitt muss der Wortlaut 'Loeschung <pfad>' bzw. "
             "'Schnitt <pfad>' enthalten. Nacktes go oeffnet nicht; ohne "
             "gueltige Angabe endet der Lauf benannt ('Halt (4): Hans' Go "
             "fehlt').",
    )
    parser.add_argument("--tafel-gilt", action="store_true",
                        help="Halte-Tafel gilt; nur der Starter setzt es.")
    # SYS-DOCWACHT-01 BW5-8: begruendeter Notausgang am Bauplan-Waechter,
    # an kontra.py run/treue und gegencheck.py --pruef-art plan durchgereicht.
    parser.add_argument(
        "--fuellstand", dest="fuellstand", default=None, metavar="WERT_QUELLE",
        help="Gemessener Kontext-Fuellstand \"<Wert · Quelle>\" fuer die Uebergabe und die "
             "Pruef-Kommentare; ohne Angabe steht die Marke offen (der Graph misst nie selbst).")
    parser.add_argument(
        "--uebergabe-schreiben", dest="uebergabe_schreiben", action="store_true",
        default=False,
        help="Schaltet das Schreiben von Uebergabe.md ein; gibt nur graph_starter.py mit "
             "(ohne die Angabe schreibt der Graph nie).")
    parser.add_argument("--hans-go", default=None,
                        help="Hans-Go für jede weitere neue Prüffassung ab Runde 4 (Exit 5 ohne Marke).")
    parser.add_argument(
        "--docwacht-notausgang", dest="docwacht_notausgang", default=None,
        metavar="GRUND",
        help="Bauplan-Waechter-Halt im Vorfeld begruendet uebergehen; GRUND "
             "Pflicht (leer = Aufruf-Fehler, Exit 1), geht mit --set-id an "
             "kontra.py/gegencheck.py; jede Nutzung schreibt eine quittier-"
             "pflichtige Notiz auf dem Board. Ohne Schalter endet ein "
             "Waechter-Halt den Lauf vor dem Bau.",
    )
    parser.add_argument(
        "--fortsetzen", default=None, metavar="ANTWORT",
        help="Setzt den angehaltenen Lauf DERSELBEN --welle-id fort: am "
             "Antwort-Halt nach Treue bestaetigt '%s' die beantwortete "
             "Beweislast (Plan-GC faehrt im selben Faden); am statischen "
             "Profil-Halt wird '%s' bzw. '%s:<plan_fp>' vor dem Fortsetzen "
             "per update_state in das menschliche Freigabe-Feld geschrieben "
             "(der statische Halt nimmt keinen Antwort-Wert, Probe V6). "
             "Alles andere beendet den Lauf benannt ohne Bau. Startet KEINEN "
             "neuen Lauf — der Zustand kommt aus der Checkpoint-Datenbank."
             % (BAU_GO_JA, BAU_GO_JA, BAU_GO_JA),
    )
    # W-b6 (Bauteil 4): "neu anfangen, alten Halt verwerfen" nur mit
    # ausdruecklichem Schalter. Ohne ihn weist ein neuer Lauf von vorn auf
    # einem wartenden Halt LAUT ab, statt den Halt still zu loeschen.
    parser.add_argument(
        "--halt-verwerfen", dest="halt_verwerfen", action="store_true",
        help="NUR fuer neue Laeufe: einen wartenden Halt (Antwort-Halt oder "
             "statischer Profil-Haltpunkt) derselben --welle-id "
             "AUSDRUECKLICH verwerfen (Checkpoint-Faden raeumen, "
             "neu anfangen). Ohne den Schalter wird der Zweitstart LAUT "
             "abgewiesen.",
    )
    parser.add_argument(
        "--checkpoint-db", default=None,
        help="Ablageort der Checkpoint-Datenbank. Vorgabe: %s (im Worktree, "
             "git-ignoriert). Beide Laeufe eines Halts muessen dieselbe "
             "Datenbank benutzen." % CHECKPOINT_DB_VORGABE,
    )
    # SYS-GRAPH-PFLEGE-01 E2: der Schalter bleibt als Alias.
    parser.add_argument(
        "--vorfeld-tor", choices=("scharf", "aus"), default=None,
        help="ALIAS: 'aus' = Kurzform für --von bau (laut; zusammen mit "
             "--von/--bis ein Abbruch, beim Fortsetzen wirkungslos). 'scharf' "
             "ändert nichts am Teil.",
    )
    parser.add_argument("--konzept-doc", default=None, help="Konzept-Papier oder ausdrücklich keins; Pflicht, wenn treue im Teil liegt.")
    parser.add_argument("--hauptplan-doc", default=None, help="Hauptplan-Papier; Pflicht, wenn treue im Teil liegt.")
    parser.add_argument("--plan-modell", default=None, help="Plan-Autor-Modell oder keins; Pflicht im Starter ohne Plan-Auftrag bei Plan-Prüfungen.")
    parser.add_argument("--plan-modell-grund", default=None, help="Wortlaut; Pflicht genau bei --plan-modell keins.")
    # W-GRAPH-B7: Plan-Schreib-Knoten (WFB-PLANDOC-01).
    parser.add_argument(
        "--plan-auftrag", default=None, metavar="PFAD",
        help="Auftrags-Datei fuer den Plan-Schreib-Knoten (W-b7): build.py "
             "schreibt damit das Plan-Dokument, der Knoten laeuft VOR der "
             "Pruef-Kette (plandoc_node -> kontra_node). Braucht eine "
             "vorhandene Datei und --plan-docs/--plan-docs-from; ohne "
             "Verstaerkung der Tore (die Tor-Kopplung ist mit der KNOTEN-"
             "STEUERUNG entfallen).",
    )
    # W-GRAPH-5: Reissleine.
    parser.add_argument(
        "--eskalation", choices=("on", "off"), default="on",
        help="Eskalation an/aus (Reissleine). 'off' = exakt der Ablauf ohne "
             "Eskalation. Auch per KS_ESKALATION=off oder policy['aktiv']=False.",
    )
    # SYS-GRAPH-STUFE1 E2: Test-Tor scharf/warn (opt-in, Default warn).
    parser.add_argument(
        "--test-tor", choices=("scharf", "warn"), default=None,
        help="Test-Tor scharf (rot/veraltet blockt Exit) oder warn (nur Warnzeile). "
             "Ohne Flag entscheiden Env (KS_TEST_TOR) / Policy (stations_profil.json "
             "test_tor), sonst warn. Opt-in scharf (E1-Parallele).",
    )
    # SYS-GRAPH-STUFE1 E3: Vor-Bau-Gate scharf/warn (opt-in, Default aus).
    parser.add_argument(
        "--plan-tor", choices=("scharf", "warn"), default=None,
        help="Vor-Bau-Gate scharf (unsauberer Bauplatz blockt vor dem Bau) oder warn. "
             "Ohne Flag entscheiden Env (KS_PLAN_TOR) / Policy (stations_profil.json "
             "plan_tor), sonst aus.",
    )
    # SYS-GRAPH-STUFE1 E4: produktive Wellen hinter dem Invarianten-Tor.
    # OHNE --produktiv gilt exakt die alte TEST--only-Reissleine (Rueckfall).
    parser.add_argument(
        "--produktiv", action="store_true",
        help="Nicht-TEST--Welle zulassen — NUR hinter dem fail-closed "
             "Invarianten-Tor (Planung aktiv, Test-Tor scharf, Eskalation an, "
             "Ticket-Zweig, Bau-Freigabe gegen die Platte, Rueckkanal, "
             "Bau-Ausgabe, Laufzeit-Melder). Ohne das Flag laeuft der Graph "
             "wie bisher nur gegen TEST--Wellen.",
    )
    parser.add_argument(
        "--uebernahme-tor", choices=("scharf", "aus"), default="aus",
        help="'scharf' (SYS-GRAPH-STUFE2 E4): zwischen Bauen und Testen wird "
             "belegt, dass der Ablage-Ordner (--build-out-dir) der Baum ist, in "
             "dem pytest laeuft UND dessen Commit gestempelt wird. Faellt das "
             "auseinander, endet der Lauf VOR dem Test mit Exit 1 — statt "
             "ungeaenderten Code zu testen und gruen zu melden. Zusaetzlich "
             "(Fassung 6) wird nach dem Testlauf aus einem eigenen "
             "JUnit-XML-Bericht belegt, dass MINDESTENS EIN Testfall wirklich "
             "ausgefuehrt wurde — `--collect-only` aus PYTEST_ADDOPTS oder aus "
             "einer pytest-Konfiguration endet sonst mit Exit 0, ohne zu "
             "testen. 'aus' = Verhalten wie vor E4. ACHTUNG: 'scharf' verlangt "
             "zusaetzlich --erwartete-tests.",
    )
    parser.add_argument(
        "--erwartete-tests", type=int, default=None, metavar="N",
        help="MINDEST-Zahl ausgefuehrter Testfaelle (SYS-GRAPH-STUFE2 E4 "
             "Fassung 9). Bei '--uebernahme-tor scharf' PFLICHT: ohne sie "
             "blockt der Lauf. Grund: eine pytest-Konfiguration "
             "(`python_functions`, `python_files`, ein Plugin) kann die "
             "Sammlung auf einen einzigen Test verkleinern — der Lauf endet "
             "trotzdem mit 0. Die Erwartung kommt deshalb vom AUFRUFER und "
             "wird NICHT aus dem getesteten Baum abgeleitet. Mindest-, nicht "
             "Exakt-Zahl: neue Tests sollen nicht rot machen.",
    )
    parser.add_argument(
        "--e2-rueckkanal", choices=("scharf", "aus"), default="aus",
        help="'scharf' (SYS-GRAPH-STUFE2 E2): vor einer Nachbesserungs-Runde "
             "schreibt der Graph eine ABGELEITETE Auftragsdatei — Original "
             "woertlich, darunter der Befund jedes Pruefers — und uebergibt sie "
             "als --task-file. Die Original-Datei wird nie ueberschrieben, die "
             "Maengel sammeln sich ueber die Runden an. 'aus' = argv byte-gleich "
             "zum Stand vor E2.",
    )
    # Plan-Dokumente: ihr Pruefwert bindet die Bau-Freigabe (v).
    parser.add_argument(
        "--plan-docs", nargs="*", default=None,
        help="Repo-relative Plan-Dokument-Pfade; ihr Pruefwert bindet die "
             "Bau-Freigabe (Sicherung v).",
    )
    parser.add_argument(
        "--plan-docs-from", default=None,
        help="Datei mit einer Pfad-Zeile pro Plan-Dokument. Alternative "
             "zu --plan-docs.",
    )
    parser.add_argument(
        "--e1-bau-ausgabe", choices=("scharf", "aus"), default="aus",
        help="'scharf' (SYS-GRAPH-STUFE2 E1): `build_node` hebt die letzten "
             f"{BAU_TAIL_ZEILEN} nicht-leeren Zeilen aus stdout+stderr von "
             "build.py auf und `eskalation.fingerprint` nimmt sie bei "
             "BAU_FEHLER als Zutat. Ohne sie unterscheidet der Graph zwei "
             "AUFEINANDERFOLGENDE Bau-Fehler nicht: er committet selbst nicht "
             "und laesst dazwischen keine Pruefung laufen, also bleiben alle "
             "Zutaten gleich (Ausnahme: ein Commit VON AUSSEN bewegt HEAD und "
             "damit den Commit-Stand). Er antwortet dann mit einem Modellwechsel "
             "auf ein Problem, das er nie gesehen hat. 'aus' = Rueckgabe von "
             "build_node und Fingerabdruck byte-gleich zum Stand vor E1.",
    )
    parser.add_argument(
        "--e3-laufzeit-melder", choices=("scharf", "aus"), default="aus",
        help="'scharf' (SYS-GRAPH-STUFE2 E3): die Gesamtlaufzeit-Grenze "
             "(max_laufzeit_s) BRICHT NICHT MEHR AB, sondern meldet nur; der "
             "gerissene Wert haengt am Grund der tatsaechlichen Entscheidung. "
             "Grund: ein Gesamtzeit-Abbruch ist genau das, was adapter_puls "
             "fuer den Adapter ausschliesst — abgebrochen wird, weil etwas "
             "fehlschlaegt oder erkennbar kreist, nicht weil die Uhr ablaeuft. "
             "Ausserdem stand die Pruefung VOR der Situations-Leiter und war "
             "absolut, sodass deren Stufen nie zum Zug kamen. Begrenzt bleibt "
             "der Lauf ueber die Versuchs-/Stufen-Zaehler und recursion_limit. "
             "KEINE Zusicherung, dass ein haengender Unterprozess endet — die "
             "gab es vorher auch nicht. 'aus' = Abbruch-Weg wie vor E3.",
    )
    return parser


#: Die Schalter, die vor SYS-GRAPH-PFLEGE-01 `required=True` waren. Im
#: Voll-Lauf (ohne --von/--bis/--vorfeld-tor aus) bleiben sie Pflicht, mit
#: derselben argparse-Meldung; im Teil prueft die Tafel nur seine Stationen.
_VOLL_LAUF_PFLICHT = ("build_cli", "build_model", "build_task_file",
                      "build_out_dir", "test_path", "native", "prompt_file")


def main(argv: Optional[list] = None) -> int:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)
    # #5420: alle Modell-Angaben am Eingang auf den Startnamen, vor jedem Vergleich;
    # so stehen sie auch im Zustand.
    for feld in ("build_model", "beispiel_model", "plan_modell"):
        wert: Optional[str] = getattr(args, feld)
        start: Optional[str] = model_registry.startname(wert)
        if start != wert:
            sys.stderr.write("[STARTNAME] --%s %s startet als %s\n"
                             % (feld.replace("_", "-"), wert, start))
            setattr(args, feld, start)
    modell_fehler = _teile.plan_modell_fehler(vars(args))
    if modell_fehler:
        parser.error(modell_fehler)
    if args.plan_modell == "keins":
        sys.stderr.write(LAUF_ZUSATZ_MARKE + " plan_modell_keins="
                         + json.dumps(args.plan_modell_grund, ensure_ascii=False) + "\n")
    import gegencheck
    try:
        paar = gegencheck._parse_pruefer_override(args.pruefer_override)
    except ValueError as exc:
        print("FEHLER: --pruefer-override erwartet SLOT=CLI:MODEL: %s" % exc,
              file=sys.stderr)
        return 1
    teil_gewaehlt = (args.von is not None or args.bis is not None
                     or args.vorfeld_tor == "aus")
    if not teil_gewaehlt and args.fortsetzen is None:
        fehlt = ["--" + d.replace("_", "-") for d in _VOLL_LAUF_PFLICHT
                 if getattr(args, d) is None]
        if fehlt:
            parser.error("the following arguments are required: %s"
                         % ", ".join(fehlt))

    if args.docwacht_notausgang is not None and not args.docwacht_notausgang.strip():
        print("[VORFELD-DOCWACHT] ⛔ --docwacht-notausgang braucht einen Grund "
              "(leerer Grund ist ein Aufruf-Fehler).", file=sys.stderr)
        return 1

    if args.kern_budget_go is not None:
        form_fehler = kern_budget_go_form_fehler(args.kern_budget_go)
        if form_fehler:
            print("[KERN-BUDGET-GO] ⛔ %s Lauf nicht gestartet." % form_fehler,
                  file=sys.stderr)
            return 1

    # SYS-GRAPH-PFLEGE-01 E1: dieselbe Form-Pruefung fuer --regel-go (ein
    # Fehlform-Aufruf kostet keinen Lauf). Die Abdeckung (Loeschung/Schnitt)
    # prueft der Regel-Halt gegen den echten Diff.
    if args.regel_go is not None:
        form_fehler = regel_go_form_fehler(args.regel_go)
        if form_fehler:
            print("[REGEL-GO] ⛔ %s Lauf nicht gestartet." % form_fehler,
                  file=sys.stderr)
            return 1

    # Papier-Pflicht: wirkt, wenn die Treue laufen wird — im Voll-Lauf immer,
    # im Teil nur mit Station `treue` (`--vorfeld-tor aus` = `--von bau`).
    treue_im_teil = True
    if teil_gewaehlt and args.vorfeld_tor != "aus":
        try:
            treue_im_teil = "treue" in _teile.teil_pruefen(
                args.von, args.bis)["laeuft"]
        except _teile.TeilFehler:
            treue_im_teil = False  # run() meldet den Teil-Fehler laut
    if args.vorfeld_tor != "aus" and args.fortsetzen is None and treue_im_teil:
        papier_fehler = _treue_papier_fehler(vars(args))
        if papier_fehler:
            print("[VORFELD-TREUE] " + papier_fehler, file=sys.stderr)
            return 1

    # W-b6 (Bauteil 3): die harte Kombinations-Sperre — --produktiv gegen
    # den Halt vor dem Bau / --fortsetzen — ist GEFALLEN; der Produktiv-Halt
    # ist genau der Zweck von E2/W-b6. Der Schutz der Wartezeit liegt im
    # lauten Abweisen an den Engstellen (Bauteile 4+5) und in der Bindung der
    # Freigabe an den Plan-Pruefwert (v), der vor jedem Bau-Unterprozess neu
    # gegen die Platte gerechnet wird.

    # E4: ohne --produktiv unveraendert die harte TEST--only-Reissleine am
    # CLI-Einstieg. MIT --produktiv entscheidet das Invarianten-Tor in run()
    # (die Sicherungen brauchen den fertigen State, den es hier noch nicht gibt).
    if not args.produktiv:
        _require_test_welle(args.welle_id)

    initial_state: GraphState = {
        "beispiel_lauf": False,
        "beispiel_auftrag": args.beispiel_auftrag,
        "beispiel_tests": args.beispiel_test or [],
        "beispiel_cli": args.beispiel_cli,
        "beispiel_model": args.beispiel_model,
        "beispiel_runde": 0,
        "beispiel_rueckweg": False,
        "beispiel_block_grund": None,
        "beispiel_abnahme_offen": False,
        "beispiel_zeilen_ersetzen": False,
        "beispiel_zeilen": [], "beispiel_test_zeilen": [],
        "beispiel_abnahme_ziffer": None, "beispiel_geprueft_von": None,
        "beispiel_plan_rest": None,
        "beispiel_ausfall_vermerk": None, "beispiel_pruefer_wortlaut": [],
        "beispiel_nogo_wortlaut": [], "beispiel_form_hinweise": [], "beispiel_berichte": [],
        "welle_id": args.welle_id,
        "set_id": args.set_id,
        "build_cli": args.build_cli,
        "build_model": args.build_model,
        "wahl_grund": args.wahl_grund,
        "build_task_file": args.build_task_file,
        "build_out_dir": args.build_out_dir,
        # S1-2 (Audit-Befund 1, angenommen): NICHT die Vorgabe einsetzen.
        # Sonst ist "nicht angegeben" nicht mehr von "ausdruecklich
        # gesetzt" zu unterscheiden, und `build_node` haengte die neuen
        # Schalter bei JEDEM Lauf an. Die Vorgabe lebt an genau einer
        # Stelle: `arbeits_wurzel()`.
        "workspace_root": args.workspace_root,
        "plan_im_steuerordner": bool(args.plan_im_steuerordner),
        "build_returncode": None,
        "test_path": args.test_path,
        "test_returncode": None,
        "test_commit_sha": None,
        "native": args.native,
        "prompt_file": args.prompt_file,
        "pruefen_returncode": None,
        "pruefen_verdict": None,
        # --- W-GRAPH-5 (A2.1) ---
        "stufe": 0,
        "versuche_inhalt": 0,
        "versuche_infra": 0,
        "versuche_stale": 0,
        "versuche_kontingent": 0,
        "bau_laeufe": 0,
        "audit_nogo_runden": 0,
        "modell_wechsel": 0,
        "fingerprint_historie": [],
        "pruefer_override": [(slot, *paar[slot]) for slot in sorted(paar)],
        "pruefer_paar_fest": [],  # 77-t1308: Alt-Zustaende lesen mit state.get.
        "pruefer_paar_bauer": None,
        "wechsel_vermerk": [],          # W7/S7.1
        "effort_override": [],
        "bau_modell_override": None,
        "bau_cli_override": None,
        "bau_grund_override": None,
        "bau_wahl_lage": None,          # W-KONT-GRAPH-S2-BAU-1
        "bau_kontingent_bis": None,
        "bau_kontingent_frueher_moeglich": False,
        "bau_wechsel_ausschluss": None, # W-KONT-GRAPH-S2-BAU-1
        "pruefen_report": None,
        "eskalation_log": [],
        "abbruch_grund": None,
        "lauf_start_ts": time.time(),
        "eskalation_aktiv": eskalation.eskalation_aktiv(
            eskalation.lade_policy(), args.eskalation
        ),
        "letzte_quelle": "",
        "naechstes_ziel": "",
        "test_gate_ok": None,
        "test_output_tail": [],
        "test_rot_namen": [],
        "test_fremd_rot": [],
        "test_rot_block": [],
        # SYS-GRAPH-STUFE1 E2: scharfes Test-Tor (opt-in) am Tor aufgeloest.
        "test_tor_scharf": _test_tor_scharf_aktiv(
            args.test_tor, profil_test_tor=lies_test_tor_policy()
        ),
        # SYS-GRAPH-STUFE1 E3: Vor-Bau-Gate (opt-in) am Tor aufgeloest.
        "plan_tor_scharf": _plan_tor_scharf_aktiv(
            args.plan_tor, profil_plan_tor=lies_plan_tor_policy()
        ),
        "plan_block_grund": None,
        # SYS-GRAPH-STUFE1 E4: produktiv-Schalter.
        "produktiv": bool(args.produktiv),
        "invarianten_block_grund": None,
        # SYS-GRAPH-STUFE2 E2: Rueckkanal Pruefung -> Bau (opt-in).
        "e2_rueckkanal_scharf": args.e2_rueckkanal == "scharf",
        "e2_maengel": [],
        "einwaende_entschieden": False,
        "e2_task_file": None,
        "e2_report_fp": None,
        "e2_rot_block": [],
        # SYS-GRAPH-STUFE2 E4: Uebernahme-Tor (opt-in).
        "uebernahme_tor_scharf": args.uebernahme_tor == "scharf",
        "uebernahme_block_grund": None,
        "test_gelaufen_anzahl": None,
        "erwartete_tests": args.erwartete_tests,
        "test_uebersprungen_anzahl": None,
        # SYS-GRAPH-STUFE2 E1: Bau-Ausgabe aufheben (opt-in).
        "e1_bau_ausgabe_scharf": args.e1_bau_ausgabe == "scharf",
        "build_output_tail": [],
        "build_fehlergrund": [],   # E1b, positiv ausgewaehlt — das gehashte Feld
        # SYS-GRAPH-STUFE2 E3: Zeitgrenze meldet statt abzubrechen (opt-in).
        "e3_laufzeit_melder": args.e3_laufzeit_melder == "scharf",
        # W-GRAPH-KNOTEN-STEUERUNG-1: das Steuer-Profil lädt run() fail-closed
        # (Name/Aliase vom Aufrufer); die Felder abrauchen hier None/leer.
        "steuer_profil_name": None,
        "steuer_profil_halt_vor": [],
        "steuer_profil_halt_nach": [],
        # SYS-PRUEF-MASS-01 W1: nur durchgereicht (--pruef-stufe); keine Vorgabe, der
        # Graph erzeugt keine Stufe. Die Hochstufung am Loeschungs-Tor setzt sie auf `schwer`.
        "pruef_stufe": args.pruef_stufe,
        "teil": None,
        "antwort_halt_antwort": None,
        "antwort_halt_grund": None,
        "audit_halt_anlass": None,
        "audit_nogo_wortlaut": [],
        "audit_halt_weg": None,
        "audit_urteil_vermerk": None,
        "freigegebener_plan_fp": None,
        "freigabe_block_grund": None,
        "bau_go_block_grund": None,
        "checkpoint_db": args.checkpoint_db,
        # Plan-Dokumente und Freigabe-Felder (v).
        "plan_docs": [],
        "erwarteter_plan_fp": None,
        "plan_fp_bau": None,
        "menschlich_bestaetigter_plan_fp": None,
        # W-b6 (Bauteil 4): ausdrueckliches Verwerfen eines wartenden Halts.
        "halt_verwerfen": bool(args.halt_verwerfen),
        # W-GRAPH-WB3 → KNOTEN-STEUERUNG: das Vorfeld entscheidet run() (ohne
        # Teil R4: Prüfungen laufen; mit Teil nach dessen Einstieg).
        "vorfeld_tor_scharf": args.vorfeld_tor != "aus",
        "vorfeld_block_grund": None,
        "kontra_returncode": None,
        "kontra_report": None,
        "kontra_angriffe": [],
        "kontra_angriffe_vermerk": None,
        "kontra_versuche": [],
        "kontra_pruef_kommentar": None,
        "treue_pruef_kommentar": None,
        "plan_gc_pruef_kommentar": None,
        "plan_gc_report": None,
        "plan_gc_verdikte": [],
        "plan_gc_bindend": None,
        "plan_gc_router_urteil": [],
        "plan_gc_ausfall_vermerk": None,
        # SYS-DOCWACHT-01 BW5-8: Notausgang-Startoption + benannter Halt.
        "docwacht_notausgang": args.docwacht_notausgang,
        "hans_go": args.hans_go,
        "fuellstand": args.fuellstand,
        "uebergabe_lauf": bool(getattr(args, "uebergabe_schreiben", False)),
        "docwacht_halt": False,
        # W-GRAPH-B7: Plan-Schreib-Knoten (additiv, Default = Knoten aus).
        "plan_auftrag": args.plan_auftrag,
        "plan_modell": args.plan_modell,
        "plan_modell_grund": args.plan_modell_grund,
        "konzept_doc": args.konzept_doc,
        "hauptplan_doc": args.hauptplan_doc,
        "plandoc_schreibmodell": None,
        "treue_returncode": None,
        "treue_report": None,
        "treue_geprueft_von": None,
        "treue_vermerk": None,
        "treue_berichte": None,
        "treue_platz0_modell": None,
        "treue_ausfall_vermerk": None,
        "treue_ausfall_ueberholt": None,
        "treue_entfaellt_grund": None,
        "plandoc_block_grund": None,
        "plandoc_returncode": None,
        "plandoc_befund": None,
        # W-GRAPH-ABSCHLUSS-KNOTEN-1 E3: Speichern und Abschluss.
        "bau_commits": 0,
        "commit_block_grund": None,
        "kern_budget_go": args.kern_budget_go,
        "bau_start_head": None,
        "bau_start_stand": None,
        "umfang_erststand": None,
        "bau_commits_vor_runde": None,
        "bau_werkzeug_ausfall": None,
        "bau_meldung": None,
        "bau_adapter_abbruch": None,
        "abschluss_ergebnis": None,
        "abschluss_exit": None,
        "abschluss_block_grund": None,
        # SYS-GRAPH-PFLEGE-01 E1: Anlass der Antwort-Halt-Frage und Hans'
        # Regel-Go-Wortlaut (nur durchgereicht, nie erzeugt).
        "antwort_halt_anlass": None,
        "regel_go": args.regel_go,
        "halte_h4": "an",
        "halte_beispiele": "an",
        "tafel_gilt": False,
        "halte_h4_herkunft": "Grundstellung",
        "regel_protokoll_geschrieben": False,
        "regel_protokoll_fp": None,
        "regel_protokoll_marke_offen": False,
    }

    if args.tafel_gilt:
        initial_state["tafel_gilt"] = True
        quellen = {}
        stellungen = _rand_lesen(_ticket_nr_aus_kennung(initial_state), herkunft=quellen)
        initial_state["halte_h4"] = stellungen["h4"]
        initial_state["halte_beispiele"] = stellungen["beispiele"]
        initial_state["halte_h4_herkunft"] = quellen.get("h4", "Grundstellung")

    # Plan-Dokumente aus der Kommandozeile laden.
    # --plan-docs-from: Datei mit einer Pfad-Zeile je Zeile.
    _planliste = None
    if args.plan_docs_from:
        try:
            _planliste = [z.strip() for z in open(args.plan_docs_from).readlines()
                          if z.strip()]
        except OSError as exc:
            print(f"[PLAN-DOCS] ⛔ --plan-docs-from nicht lesbar: {exc}")
            return 1
    initial_state["plan_docs"] = args.plan_docs if args.plan_docs else (_planliste or [])
    fehler = _beispiel_start_fehler(args, initial_state["plan_docs"])
    if fehler:
        print("[BEISPIEL] ⛔ %s — Lauf nicht gestartet." % fehler)
        return 1
    initial_state["beispiel_lauf"] = _beispiel_lauf_erkennen(
        plan_wurzel(initial_state), initial_state["plan_docs"], args.beispiel_auftrag,
        initial_state["welle_id"], test_basis=plan_test_basis(initial_state))

    # W-GRAPH-B7: --plan-auftrag wird VOR dem Lauf geprueft — ein von vornherein
    # ungueltiger Aufruf darf keinen Schreib-Lauf kosten und nie still ignoriert
    # werden. W-GRAPH-KNOTEN-STEUERUNG-1: die Tor-Kopplung (beide scharf) ist
    # entfallen; der Auftrag haengt jetzt nur an seiner Eingabe (existiert die
    # Datei, nennt die Liste ein Plan-Dokument).
    if args.plan_auftrag:
        if not os.path.isfile(args.plan_auftrag):
            print("[PLAN-AUFTRAG] ⛔ --plan-auftrag: Datei existiert nicht "
                  "(%s) — Lauf nicht gestartet." % args.plan_auftrag)
            return 1
        if not initial_state["plan_docs"]:
            print("[PLAN-AUFTRAG] ⛔ --plan-auftrag ohne Plan-Dokument: "
                  "--plan-docs/--plan-docs-from nennt keins — der Knoten "
                  "wuesste nicht, was er pruefen soll. Lauf nicht gestartet.")
            return 1

    # W-GRAPH-KNOTEN-STEUERUNG-1 E2 (REGELWEG-Lehre K14/G7): die Vor-Abrechnung
    # des Plan-Fingerabdrucks in main() ist ENTFALLEN — ohne Plan-Auftrag wie
    # mit. Genau EINE Bindungs-Stelle bleibt: der Freigabe-Zweig nach dem
    # Plan-Gegencheck (gegencheck_node, R5/R12) rechnet den Prüfwert über die
    # GEPRUEFTE Fassung und bindet ihn; die Plandoc-Vorabberechnung vor Kontra/
    # Treue war die plan_fp_veraltet-Falle der W-REGELWEG-Historie.

    # SYS-GRAPH-STUFE2 E4 Fassung 10 (Gegencheck-Runde 9, B-Folgepunkt): die
    # Pflichtangabe wird VOR dem Lauf geprueft. Vorher lehnte erst der Beleg am
    # Lauf-Ende ab — falsch-gruen war damit zwar ausgeschlossen, aber ein von
    # vornherein ungueltiger Aufruf kostete einen vollen Bau-, Test- und
    # Pruef-Lauf samt Schreibwirkung, bevor er scheiterte.
    if initial_state["uebernahme_tor_scharf"]:
        # SYS-FREMD-REPARATUR-01 W1 E3 (Plan B): am Fremd-Werkstueck
        # (`ks-projekt.json`) faehrt der Knoten den Projekt-Befehl mit
        # `test_beleg_art="exit-code"`; die Vorab-Pflicht entfaellt dort.
        fehlt = _uebernahme_erwartung_blockt(initial_state, args.erwartete_tests)
        if fehlt:
            print(f"[UEBERNAHME-TOR] ⛔ Aufruf unvollstaendig — {fehlt}")
            return 1

    # `fortsetzen` wird NUR uebergeben, wenn es gesetzt ist. Grund: mehrere
    # fremde Testdateien ersetzen `run` durch einen Doppelgaenger mit der alten
    # Signatur (`(state_in, state_out_path=None)`). Ein bedingungsloses
    # Schluesselwort haette sie gebrochen, ohne dass am Verhalten dieses Skripts
    # etwas besser geworden waere — E2 fasst zwei Dateien an, nicht zehn.
    # W-GRAPH-KNOTEN-STEUERUNG-1: ebenso das Profil + die Aliase (nur wirksame
    # Werte uebergeben — die Parser-Vorgaben bedeuten "kein Alias").
    extra = {"fortsetzen": args.fortsetzen} if args.fortsetzen is not None else {}
    if args.steuer_profil is not None:
        extra["steuer_profil"] = args.steuer_profil
    if args.vorfeld_tor is not None:
        extra["vorfeld_alias"] = args.vorfeld_tor
    if args.von is not None:
        extra["von"] = args.von
    if args.bis is not None:
        extra["bis"] = args.bis
    final_state = run(initial_state, state_out_path=args.state_out, **extra)
    if final_state.get("unter_schwelle"):
        print("Unter der Schwelle geblieben:")
        for eintrag in final_state["unter_schwelle"]:
            print("  {einwand} · {klasse} · {grund}".format(**eintrag))
        print(LAUF_ZUSATZ_MARKE + " unter_schwelle=" + json.dumps(
            final_state["unter_schwelle"], ensure_ascii=False))

    # W-GRAPH-KNOTEN-STEUERUNG-1: der Lauf wartet an einem Halt — am dynamischen
    # Antwort-Halt nach Treue (R11, `__interrupt__`) oder am statischen
    # Profil-Haltpunkt (`statisch_halt_vor`). Er hat nicht gebaut, nicht
    # getestet und nicht geprueft — jeder Halt liefert seinen eigenen
    # Klartext-Ausgang mit Exit 2, VOR allen anderen Toren.
    if bau_go_wartet(final_state):
        print("=== W-GRAPH-2 Prototyp-Lauf ===")
        print(f"welle_id: {final_state['welle_id']}")
        audit_halt = final_state.get("audit_halt_anlass") == AUDIT_HALT_ANLASS
        for halt in final_state.get("__interrupt__") or []:
            frage = getattr(halt, "value", halt)
            if isinstance(frage, dict) \
                    and frage.get("anlass") == REGEL_HALT_ANLASS:
                # SYS-GRAPH-PFLEGE-01 E1 (d): Diff zuerst, Namen danach,
                # Fortsetz-Zeile mit --regel-go — nicht der generische
                # Treue-Text (dessen nacktes `go` endet hier benannt).
                _drucke_regel_halt(frage)
                # E6 (#2225): Stopp (4) am Ticket; nur Kommentar, kein Abschnitt
                # (nach Hans' Go geht der Lauf weiter, `landen` bliebe sonst gesperrt).
                _antwort_halt_spur(
                    final_state, "regel_dateien_diff", "Regel-Halt (4) vor der Landung",
                    "Regel-/Skill-/Hook-Dateien im Zweig-Diff — wartet auf Hans' Go")
            elif audit_halt:
                # SYS-GRAPH-PFLEGE-01 E2: Halt nach einem belegten Audit-NO-GO
                # (die Audit-Frage ist Text; die Fragen der anderen Anlaesse
                # sind Dictionaries). Nur `audit_halt` entscheidet — ein
                # Treue-Halt (`__interrupt__` mit Text) läuft in den
                # generischen Treue-Zweig darunter, nicht hierher.
                print("[ANTWORT-HALT] ⏸ Lauf hält nach einem Audit-NO-GO mit Einwand "
                      "und wartet auf das Router-Urteil (go = bindet nicht, weiter; "
                      "%s = zurück an den Bauer; alles andere beendet den Lauf)."
                      % AUDIT_HALT_BINDET)
                print(f"  Frage: {frage}")
                print("  Fortsetzen mit --fortsetzen %s  oder --fortsetzen %s"
                      % (BAU_GO_JA, AUDIT_HALT_BINDET))
                _antwort_halt_spur(
                    final_state, "audit_router_urteil", "Router-Urteil nach Audit-NO-GO",
                    "Audit-NO-GO mit Einwand — wartet auf das Router-Urteil: %s" % frage)
            elif isinstance(frage, dict) and frage.get("anlass") == BEISPIEL_HALT_ANLASS:
                print("[ANTWORT-HALT] ⏸ Beispiel-Abnahme")
                print(f"  Frage: {frage}")
                print("  Fortsetzen mit " + _beispiel_halt_frage(final_state)["fortsetzen_mit"])
                if final_state.get("halte_beispiele", "an") == "an":
                    _antwort_halt_spur(
                        final_state, "beispiel_abnahme", "Beispiel-Abnahme",
                        "Beispiel-Abnahme wartet auf das Router-Urteil: %s" % frage)
                else:
                    _lauf_zusatz_drucken(halt=halt_stopp_marke("beispiel_abnahme"))
            elif isinstance(frage, dict) and frage.get("anlass") == URTEIL_HALT_ANLASS:
                print("[ANTWORT-HALT] ⏸ Lauf hält nach einem Plan-Gegencheck-NO-GO "
                      "mit Begründungstext oder ohne Begründung im Befund und "
                      "wartet auf das Router-Urteil.")
                print(f"  Frage: {frage}")
                print("  Fortsetzen mit --fortsetzen %s" % BAU_GO_JA)
                _antwort_halt_spur(
                    final_state, "plan_gc_router_urteil",
                    "Router-Urteil nach Plan-Gegencheck-NO-GO",
                    "Plan-Gegencheck-NO-GO mit Begründungstext oder ohne "
                    "Begründung im Befund — wartet auf das Router-Urteil: %s"
                    % frage)
            elif isinstance(frage, dict) and frage.get("anlass"):
                # Unbekannter Anlass: unnummeriert, sein eigener Wortlaut.
                print("[ANTWORT-HALT] ⏸ Lauf hält: %s" % frage.get("anlass"))
                print(f"  Frage: {frage}")
                print("  Fortsetzen mit --fortsetzen %s" % BAU_GO_JA)
                _antwort_halt_spur(
                    final_state, frage.get("anlass"), str(frage.get("anlass")),
                    "Halt wartet auf das Router-Urteil: %s" % frage)
            else:
                print("[ANTWORT-HALT] ⏸ Lauf hält nach der Treue und wartet auf die "
                      "beantwortete Beweislast (Kontra-Angriffe/Treue-Lücken). %s."
                      % _antwort_nachtrag_hinweis(final_state))
                print(f"  Frage: {frage}")
                print("  Fortsetzen mit --fortsetzen %s" % BAU_GO_JA)
                _antwort_halt_spur(
                    final_state, "treue_beweislast", "Beweislast nach der Treue",
                    "Lauf wartet nach der Treue auf die beantwortete Beweislast: %s" % frage)
        print("  Volle Befehlszeile mit allen Start-Angaben: python scripts/graph_starter.py status")
        print("  Der Zustand liegt auf der Platte (%s)."
              % _checkpoint_db_pfad(args.checkpoint_db))
        return 2
    statisch_halt = final_state.get("statisch_halt_vor") or []
    if statisch_halt:
        print("=== W-GRAPH-2 Prototyp-Lauf ===")
        print(f"welle_id: {final_state['welle_id']}")
        print("[PROFIL-HALT] ⏸ Lauf hält am Profil-Haltepunkt vor %s "
              "(Profil: %s — geplante Pause)."
              % (", ".join(statisch_halt),
                 final_state.get("steuer_profil_name") or VORGABE_STEUER_PROFIL))
        # E6 (#2225, Runde 7): auch der Profil-Halt traegt Marker und Kommentar
        # `Stopp (<Anlass>)`; ohne Abschnitt (geplante Pause, der Router setzt fort).
        _antwort_halt_spur(
            final_state, "profil_haltepunkt", "Profil-Haltepunkt",
            "Lauf hält am Profil-Haltepunkt vor %s (Profil %s) — wartet auf die Fortsetzung"
            % (", ".join(statisch_halt),
               final_state.get("steuer_profil_name") or VORGABE_STEUER_PROFIL))
        # W-b6 (Bauteile 1+2): bei gezeigtem Fingerabdruck nennt der Halt
        # den Fingerabdruck und den RICHTIGEN Fortsetz-Befehl — die Freigabe
        # schreibt den Wert vor dem Fortsetzen per update_state in den State.
        gezeigter_fp = (final_state.get("erwarteter_plan_fp") or "").strip()
        if gezeigter_fp and not _ist_test_welle(final_state.get("welle_id")):
            print("  Plan-Fingerabdruck: %s" % gezeigter_fp)
            print("  Fortsetzen mit --fortsetzen go:%s" % gezeigter_fp)
        else:
            print("  Fortsetzen mit --fortsetzen %s" % BAU_GO_JA)
        print("  Volle Befehlszeile mit allen Start-Angaben: python scripts/graph_starter.py status")
        print("  Der Zustand liegt auf der Platte (%s)."
              % _checkpoint_db_pfad(args.checkpoint_db))
        return 2

    print("=== W-GRAPH-2 Prototyp-Lauf ===")
    print(f"welle_id: {final_state['welle_id']}")
    print(f"build_node returncode: {final_state['build_returncode']}")
    print(
        f"test_node returncode: {final_state['test_returncode']} "
        f"(commit: {final_state['test_commit_sha']})"
    )
    print(
        f"pruefen_node returncode: {final_state['pruefen_returncode']} "
        f"(verdict: {final_state['pruefen_verdict']})"
    )

    abbruch = final_state.get("abbruch_grund")
    if abbruch:
        print(f"[ESKALATION-ABBRUCH] {abbruch}")
        for eintrag in final_state.get("eskalation_log") or []:
            print(f"  Stufe {eintrag.get('stufe')}: {eintrag.get('grund')}")

    build_ok = _bau_ok(final_state)
    pruefen_ok = (final_state.get("pruefen_returncode") == 0
                  or _router_urteil_bindet_nicht(final_state))
    # ROUTER-NACHTRAG N3: ein abgebrochener Lauf darf sich NIE als Erfolg
    # melden. Dieser Hook ist vollstaendig unabhaengig von `_check_test_gate`
    # und aendert nichts an dessen Warn-Charakter (Punkt d bleibt wahr).
    #
    # SYS-GRAPH-STUFE1 E2 — scharfes Test-Tor per Exit-Tor am Lauf-Ende:
    # E2 macht das Test-Tor scharf, indem ein roter/veralteter FINALER
    # Gate-Befund bei aktivem `test_tor_scharf` einen Exit != 0 erzwingt. Die
    # reaktive Eskalation (falls an) hatte im Graphen bereits ihren vollen Lauf
    # (rot -> eskalation_node/TEST_ROT -> Retry/Wechsel/Abbruch) BEVOR diese
    # Zeile greift — das Exit-Tor umgeht sie NICHT, es faengt nur den Rest-Fall
    # (Eskalation aus, oder erschoepft ohne abbruch_grund, oder veralteter
    # Stempel am Ende). Opt-in: Default warn, E4 dreht produktiv scharf.
    scharf = bool(final_state.get("test_tor_scharf"))
    # SYS-GRAPH-STUFE1 E3: ein unsauberer Bauplatz (plan_block_grund) beendet den
    # Lauf VOR der build/pruefen-Wertung — es wurde gar nicht gebaut. Explizite
    # Zeile liefert den KLAREN Grund statt eines generischen Exit 1 (build/pruefen
    # sind dann ohnehin None -> falsy). Nach abbruch (N3), sonst zuerst.
    plan_block = final_state.get("plan_block_grund")
    # SYS-GRAPH-STUFE1 E4: ein gerissenes Invarianten-Tor heisst, es lief GAR
    # NICHTS (kein Bau, kein Test, keine Pruefung) — eigener Klartext-Ausgang
    # statt eines generischen Exit 1.
    invarianten_block = final_state.get("invarianten_block_grund")
    if abbruch:
        return 1
    # SYS-GRAPH-PFLEGE-01: der Teil war vor dem Lauf nicht fahrbar.
    teil_block = final_state.get("teil_block_grund")
    if teil_block:
        print(f"[TEIL] ⛔ Lauf nicht gestartet — {teil_block}")
        return 1
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E3: Exit 2 bleibt dem Halt vorbehalten, ein Exit
    # von `landen` wird deshalb nie durchgereicht.
    commit_block = final_state.get("commit_block_grund")
    if commit_block:
        print(f"[COMMIT] ⛔ {commit_block}")
        return 1
    abschluss_block = final_state.get("abschluss_block_grund")
    if abschluss_block:
        print(f"[ABSCHLUSS] ⛔ {abschluss_block}")
        return 1
    if invarianten_block:
        print(f"[INVARIANTEN-TOR] ⛔ produktiver Lauf blockiert — {invarianten_block}")
        return 1
    if plan_block:
        print(f"[PLAN-TOR] ⛔ Lauf vor dem Bau blockiert — {plan_block}")
        return 1
    # W-GRAPH-B7: der Plan-Schreib-Knoten hat VOR Kontra beendet (Rueckgabewert
    # != 0, Form-Befund oder kein Fingerabdruck) — es gab weder Vorfeld noch
    # Bau. Eigener Klartext-Ausgang statt eines generischen Exit 1.
    plandoc_block = final_state.get("plandoc_block_grund")
    if plandoc_block:
        print(f"[PLANDOC] ⛔ Lauf vor Kontra beendet — {plandoc_block}")
        return 1
    vorfeld_block = final_state.get("vorfeld_block_grund")
    if vorfeld_block:
        print(f"[VORFELD] ⛔ Lauf im Vorfeld beendet — {vorfeld_block}")
        return 1
    # SYS-GRAPH-PLANPHASE-01 E2: kein Bau-Go (oder nichts zum Fortsetzen). Es
    # wurde gar nicht gebaut — eigener Klartext-Ausgang statt eines generischen
    # Exit 1 aus der build/pruefen-Wertung. Steht NACH plan_block: wer schon am
    # Bauplatz haengenblieb, erreicht das Bau-Go nie.
    bau_go_block = final_state.get("bau_go_block_grund")
    if bau_go_block:
        print(f"[HALT] ⛔ Lauf vor dem Bau beendet — {bau_go_block}")
        return 1
    # SYS-GRAPH-PFLEGE-01 E1: der Antwort-Halt hat den Lauf benannt beendet
    # (u. a. "Halt (4): Hans' Go fehlt") — eigener Klartext-Ausgang statt eines
    # generischen Exit 1. Dieselben Faelle endeten schon heute mit Exit 1; nur
    # die Meldung nennt jetzt den Grund.
    antwort_halt_block = final_state.get("antwort_halt_grund")
    if antwort_halt_block:
        print(f"[ANTWORT-HALT] ⛔ Lauf beendet — {antwort_halt_block}")
        return 1
    # W-GRAPH-KNOTEN-STEUERUNG-1 (R5/R12): die Freigabe verweigert (vier
    # Bedingungen nicht erfuellt) — benanntes Ende vor dem Bau, Vorlage
    # an Hans. Eigener Klartext-Ausgang statt generischen Exit 1.
    freigabe_block = final_state.get("freigabe_block_grund")
    if freigabe_block:
        print(f"[FREIGABE] ⛔ Lauf vor dem Bau beendet — {freigabe_block}")
        return 1
    # SYS-GRAPH-STUFE2 E4: das Uebernahme-Tor hat VOR dem Test beendet — es gibt
    # also weder Test- noch Pruef-Ergebnis. Eigener Klartext-Ausgang statt eines
    # generischen Exit 1, damit der Grund nicht im "irgendwas war nicht 0"
    # verschwindet. Steht NACH plan_block: wer gar nicht gebaut hat, erreicht
    # dieses Tor nie.
    uebernahme_block = final_state.get("uebernahme_block_grund")
    if uebernahme_block:
        print(f"[UEBERNAHME-TOR] ⛔ Lauf vor dem Test blockiert — {uebernahme_block}")
        return 1
    # Bau und Audit zaehlen nur, wenn ihre Station im Teil lief (Voll-Lauf: beide).
    teil = final_state.get("teil")
    teil_ende = final_state.get("teil_ende_vor")
    if not ((build_ok or not _teile.station_lief(teil, "bau"))
            and (pruefen_ok or not _teile.station_lief(teil, "pruefung"))):
        if teil_ende:
            print("[TEIL] ⛔ Teil endet rot — Bau oder Audit im Teil nicht "
                  "sauber (build_returncode=%s, pruefen_returncode=%s)."
                  % (final_state.get("build_returncode"),
                     final_state.get("pruefen_returncode")))
        return 1
    # SYS-GRAPH-PFLEGE-01 (Audit R1): am Ende des Teils zuerst die Ergebnisse
    # der im Teil gelaufenen Stationen werten — Bau und Audit oben, der Test
    # hier (eigenes Ergebnis, Beleg, scharfes Test-Tor wie im Voll-Lauf). Erst
    # dann ist das Ende kein Halt und Exit 0.
    if teil_ende:
        teil = teil or {}
        if _teile.station_lief(teil, "test"):
            if final_state.get("test_returncode") != 0:
                print("[TEIL] ⛔ Teil endet rot — Test im Teil nicht grün "
                      "(test_returncode=%s)." % final_state.get("test_returncode"))
                return 1
            beleg_grund = e4_testbeleg_fehlt(final_state)
            if beleg_grund:
                print(f"[UEBERNAHME-TOR] ⛔ Testlauf ohne Beleg — {beleg_grund}")
                return 1
            gate_ok, gate_grund = _check_test_gate(final_state)
            if scharf and not gate_ok:
                print(f"[TEST-TOR] ⛔ scharf: Lauf blockiert — {gate_grund}")
                return 1
        if final_state.get("hinweis_teil_ende"):
            print("[TEIL] ✅ Teil fertig — Ende vor %s (%s). Kein Halt; der "
                  "nächste Lauf startet mit --von landung."
                  % (teil_ende, final_state["hinweis_teil_ende"]))
            return 0
        print("[TEIL] ✅ Teil fertig — von %s bis %s, Ende vor %s. Kein Halt; "
              "der nächste Lauf startet mit --von." % (
                  teil.get("von"), teil.get("bis"), teil_ende))
        return 0
    # SYS-GRAPH-STUFE2 E4 Fassung 7 (Gegencheck-Runde 6, A-Blocker 1): der
    # Beleg blockt EIGENSTAENDIG. `_check_test_gate` ist ein Warn-Melder, der
    # nur bei scharfem TEST-Tor haert — ein scharfes UEBERNAHME-Tor haette
    # sonst „kein Test ausgefuehrt" gemeldet und trotzdem Exit 0 geliefert.
    beleg_grund = e4_testbeleg_fehlt(final_state)
    if beleg_grund:
        print(f"[UEBERNAHME-TOR] ⛔ Testlauf ohne Beleg — {beleg_grund}")
        return 1
    # SYS-FREMD-REPARATUR-01 W1 E3 (Nachbesserung Runde 1, pi-NO-GO): im
    # Fremd-Zweig ist der Exit-Code der Beleg. Ein Exit ungleich 0 muss deshalb
    # AUCH bei Test-Tor `warn` rot sein — sonst endete ein voller Lauf mit
    # TEST--Kennung nach erfolgreichem Bau und Audit mit Exit 0, weil das
    # Warn-Tor nicht blockt und die Landungspflicht fuer TEST-Wellen entfaellt.
    if (final_state.get("test_beleg_art") == "exit-code"
            and final_state.get("test_returncode") != 0):
        print("[TEST-TOR] ⛔ Testbefehl des Projekts endete mit %s — rot."
              % final_state.get("test_returncode"))
        return 1
    # **Korrektur (Gegencheck-Runde 7, B-Befund):** hier stand, der Gate-Befund
    # werde „ERST HIER" berechnet und ein Lauf ohne Bau brauche deshalb keinen
    # `git rev-parse`. Das ist falsch — `run()` ruft `_check_test_gate` am Ende
    # JEDES Laufs fuer die Warnzeile auf (s. dort). Der Aufruf hier ist der
    # zweite; er entscheidet, der erste meldet nur. Folge, offen benannt: wirft
    # `git rev-parse` in `run()`, endet der Lauf mit dieser Ausnahme, bevor die
    # Klartext-Ausgaenge oben ueberhaupt gedruckt werden.
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E3: nach der Landung entfaellt der Gate-Befund,
    # `landen` rebast und HEAD kann sich aendern (siehe `run()`).
    abschluss_ergebnis = final_state.get("abschluss_ergebnis")
    if abschluss_ergebnis in _ABSCHLUSS_GELANDET:
        if abschluss_ergebnis == "nachzug_offen":
            print("[ABSCHLUSS] ⚠ gelandet, aber der Nachzug des Hauptordners ist offen.")
        return 0
    gate_ok, gate_grund = _check_test_gate(final_state)
    if scharf and not gate_ok:
        print(f"[TEST-TOR] ⛔ scharf: Lauf blockiert — {gate_grund}")
        return 1
    if not _ist_test_welle(final_state.get("welle_id")):
        print("[ABSCHLUSS] ⛔ Ticket-Lauf ohne Landung beendet — der Abschluss lief "
              "nicht. Nichts gelandet.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
