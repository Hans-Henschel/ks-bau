---
routine: vorschlaege
skript: scripts/worker_vorschlaege.py
modell: ja            # ja = ein Modell aus der Freigabe routing urteilt (je Vorschlag eine Classifier-Frage); der Starter schreibt den Bericht selbst
urteile: ja           # ja = Urteilsstufe: Starter stellt je Vorschlag eine Frage an scripts/classifier.py und prueft die Antwort mechanisch
---

# Worker „vorschlaege“ — Auftrag und Prüfliste

**Teilergebnis (W11-Fix):** nicht gesammelte Wurzeln und nicht lesbare Tickets setzen im Skript-JSON `eingeschraenkt` nach [S1](../tech/SCRIPTS.md#worker-teilergebnisse-w11-fix-2587). Nicht bewertete Vorschläge ergänzt der Starter aus dem Zähler der Urteilsstufe. Exit 0 allein bedeutet nicht vollständig; das Feld wird mechanisch verarbeitet, nicht vom Modell gesetzt.

Das feste Skript `scripts/worker_vorschlaege.py` sammelt alle Vorschläge „Ticket schließen und archivieren?“ und „Ticket starten?“ über alle offenen Bäume und legt zu jedem das Material bereit (Ticket-Text, Kommentare, PRs, Baum-Liste, Hinweise). Der Starter stellt je Vorschlag **eine** Frage an das Modell und wertet die Antwort streng aus. Das Modell urteilt; **es schließt, archiviert und startet nichts**.

## Was das Modell je Vorschlag tut
Es bekommt genau einen Block und liefert **eine** JSON-Zeile: `wert` (`ja`, `nein` oder `unklar`), `sicherheit`, bei `nein` zusätzlich `pruefpunkt` (Kennung) und `beleg` (ein Satz, der **wörtlich im Block steht**). Der Prompt trägt das Werkzeug-Verbot selbst. Die Frage stellt der Starter; die Kriterium-Sätze stehen in `worker_vorschlaege.kriterien()` und sind die Prüfliste unten.

## Feste Prüfliste der Gegenprobe
Jeder Prüfpunkt ist eine **Frage an den Text**, kein Zahlenwert. Die Liste ist aus 44 Messfällen abgeleitet und nicht erschöpfend: ein Fehlerbild, das die Messung nicht enthielt, wird als `ja` gemeldet, also sichtbar, nicht verschluckt.

**öffnen** („Ticket jetzt starten?“)
- `Ö1` Steht im Ticket-Text oder in den letzten Kommentaren ein Vorgänger („nach W…“, „wartet auf …“, „Voraussetzung“), und ist dieser nach Baum-Liste oder `#nr`-Hinweis noch offen? → `nein`
- `Ö2` Nennt der Text einen Start- oder Beginn-Termin, der nach heute liegt (Hinweis (ii))? → `nein`. Ein Review-, Prüf- oder Verfallsdatum ist **kein** Starttermin (geschärft nach dem Probelauf 2026-11-15, Beleg #493 und #494; Abweichung vom Plantext, der „ein Datum“ sagte).
- `Ö3` Sagt der Text, dass die Arbeit in einer anderen Sitzung läuft („Kein eigener Ordner“, „Sitzung #…“)? → `nein`
- `Ö4` Verlangt der Text eine noch offene @@{EIGENTUEMER_NAME}-Entscheidung als Voraussetzung? → `unklar`
- Der Satz „Startet nur auf Hans' Wort“ oder „wartet auf Start durch Hans“ ist **kein** Gegengrund (gilt für jedes Angebot).

**schließen** („Ticket schließen und archivieren?“)
- `S1` Teil-Landung: Nennt das Ticket mehrere Etappen oder Beispiele, und sagt der letzte Stand, dass nur ein Teil gelandet ist? → `nein`
- `S2` Offener @@{EIGENTUEMER_NAME}-Entscheid: Steht im letzten Stand-Kommentar „Wartet auf Hans“ mit einem Inhalt außer „Nichts“, oder hat @@{EIGENTUEMER_NAME} geschrieben, das Ticket bleibe offen? → `nein`. Diese Prüffrage in `scripts/worker_vorschlaege.py` bleibt unverändert; sie ersetzt nicht die gemeinsame Lesung aller Gründe aus `Wartet auf Hans:` vor dem Schließen. Eine Grund-Zeile `Wartet auf Hans: [<kennung>] <Inhalt>` (Graph: `[halt-<Stempel>]`) bleibt trotz `Wartet auf Hans: Nichts` offen; `Erledigt: <kennung>` oder `Wieder offen: <kennung>` schreibt die Sitzung in eine Stand-Notiz mit Kopf `## Stand …` und `Wartet auf Hans:` (Träger für die Schließen-Gegenprobe); gelesen werden sie in jedem Kommentar, je Kennung gilt die jüngste Status-Zeile.
- `S3` Steht im letzten Stand-Kommentar ein Abschnitt „Als Nächstes“ oder „Offen“ mit Inhalt? → `nein`
- `S4` Offene Messung: „Messung offen“, ein Ablese-Termin in der Zukunft, „ruht“? → `nein`
- `S5` Fehlt ein Abschluss-Stand ganz (PR gemergt, aber kein Kommentar, der „nichts Offenes“ sagt)? → `unklar`
- Trifft keiner zu und der letzte Stand sagt „Wartet auf Hans: Nichts“: `ja` als Worker-Vorschlag, nicht als Schließfreigabe; `Nichts` erledigt nur die Stand-Zeile, nie benannte Gründe. Die Gegenprobe vor dem Schließen liest auch diese offenen Gründe.

## Wie der Starter die Antwort auswertet (mechanisch, nicht nach dem Modell)
- `nein` gilt **nur**, wenn (1) die Kennung zur Art des Vorschlags gehört, (2) der Beleg wörtlich im Block steht und (3) der Block nicht „GEKÜRZT“ ist (Kommentare weggelassen, Text oder Kommentar auf die Zeichengrenze gekürzt, mehr als 5 PRs, mehr als 60 Baum-Zeilen). Sonst gilt `unklar` und meldet.
- **Werkzeug-Sperre je CLI (offen ausgewiesen):** Der Classifier reicht die Sperre wie der Starter bei W1 durch, soweit der Adapter sie kennt: claude ohne eingebaute Werkzeuge (`--claude-werkzeuge ""`), pi nur lesend (`read,grep,find,ls`). **opencode und agy haben im Adapter keinen Werkzeug-Schalter**: dort sperrt nur der Prompt-Text („Keine Werkzeuge“); das ist eine Toleranz bis zur Überarbeitung des Adapters, keine technische Sperre.
- Ist der fertige Prompt für `agy` länger als 16000 Zeichen (`cli_adapter.AGY_ARGV_MAX_ZEICHEN`), geht er **nicht** ans Modell: der Adapter würde sonst eine Datei `plan/temp_reports/agy/auftrag_<uuid>.txt` im Arbeitsbaum anlegen (ohne sie zu löschen) und das Modell mit `read_file` lesen lassen, was dem Werkzeug-Verbot und „verändert keine Datei“ widerspricht. Der Vorschlag gilt dann als `unklar` (meldet; Grund im Bericht). Gemessen: im Probelauf 2026-11-15 hatten #495, #1588, #2065 und weitere Blöcke diese Länge, und es entstanden solche Dateien; die Sperre vermeidet das.
- Die Warnungen des festen Skripts (auch stderr, z. B. abgeschnittene `gh`-Listen) stehen im Bericht. PRs werden gezielt für die offenen Baum-Knoten je Wurzel und einmal gesammelt für alle Vorschlags-Tickets gelesen (GraphQL, `ticket_sitzung._lage_prs_der_tickets`: Suche, Gegenzählung gegen Register-Lücken, Zustand direkt); ein Beweis-Verstoß endet laut statt mit Teilliste, ein Fehler des Vorschlags-Sammelabrufs mit Exit 1.
- Fällt die Antwort für einen Vorschlag aus, steht er als „nicht bewertet (Ausfall: …), nächster Lauf“ im Bericht; kein Handlungsbedarf, kein Merkmal.
- Handlungsbedarf meldet der Starter genau dann, wenn mindestens ein **neuer** Vorschlag `ja` oder `unklar` trägt. Das Modell kann nur entmelden, nie still etwas verschwinden lassen.
- Ein Vorschlag mit gleichem Material wie im letzten Bericht wird weder neu bewertet noch erneut gemeldet (Prüfsumme im versteckten Merkmal des Berichts). `nein` mit Kennung `Ö1`, `Ö2`, `Ö3` oder `S4` hängt an Zeit oder an einem anderen Ticket und wird deshalb bei jedem Lauf neu bewertet.

## Harte Grenzen des Workers (Bauplan SYS-WORKER-01, Worker-Muster Punkt 7)
Der Worker schließt, archiviert und startet nichts; fasst Ungesichertes (nicht committete oder fremde Dateien) nie an, sondern meldet es nur; ändert kein Repo-File (kein Commit, kein Push) und legt keine weiteren Aufgaben an. Das Modell benutzt keine Werkzeuge: keine Shell, keine Befehle, keine Dateien lesen, schreiben oder suchen. @@{EIGENTUEMER_NAME} entscheidet jeden Vorschlag selbst.

## Einordnung
Der Lauf ist für eine von @@{EIGENTUEMER_NAME} eingerichtete Aufgabe der Windows-Aufgabenplanung gedacht (Z7); die Aufgabe wird **nicht** vom Worker oder vom Bau angelegt (@@{EIGENTUEMER_NAME}-Wahlen 1, 2 und 9 offen). Die Kern-Ausnahme dafür steht in `regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md`, Absatz „Geplante Aufgaben der Windows-Aufgabenplanung“; ihre Bedingung (4) nennt für „was der Lauf verändert“ nur `aufraeumen.md` (liegt seit E7.11d unter `_archive/worker/aufraeumen.md`). Ob die Kern-Zeile allgemein gefasst werden muss, ist @@{EIGENTUEMER_NAME}-Wahl 9 (Halt 4). Handstart zum Prüfen: `python scripts/worker_start.py vorschlaege --trocken` (keine Ablage).

## Was der Lauf verändert
Der Lauf **verändert keine Datei im Arbeitsbaum** und stößt nichts an. Immer gilt: kein Push, kein Remote-Löschen, kein Commit, kein `--force`, kein Schließen, Archivieren oder Starten eines Tickets.

**Lesend (immer, auch mit `--trocken`)**
- `git fetch origin` (nur Referenzen, nur ohne `--trocken`), `git rev-parse` für den Skriptstand.
- GitHub-Abrufe nur lesend: `gh issue list` (offen; alle Zustände), je Wurzel `ticket_sitzung._lage_baum_gesammelt` (Issues und PRs ihrer offenen Knoten), danach einmal PRs aller Vorschlags-Tickets, je PR-Abruf `gh repo view` und `gh api graphql` (Suche in Blöcken zu 30 Tickets, Gegenzählung mit 3600-s-Fenster, Zustand direkt in Blöcken zu 100 Nummern; Werte und Folgen: Bauplan #3344 „Grenzwerte“), je Vorschlag ein `gh issue view`. Kein Rückfall auf den Vollabruf. Die Merk-Datei des Planer-Hooks wird nie berührt.
- Je Vorschlag ein Modell-Aufruf über `scripts/classifier.py` und `scripts/cli_adapter.py` (Kosten, Netz; Prompt-Datei nur im System-Temp, sofort gelöscht). Das Modell kommt aus der Rotation (`routing`), jede CLI des Adapters ist erlaubt. Prompts über 16000 Zeichen werden bei `agy` nicht gesendet (siehe oben), damit der Adapter nichts im Arbeitsbaum ablegt.

**Schreibend (nur ohne `--trocken`)**
- Ein Bericht je Lauf in der lokalen Ablage (`worker.sqlite`), mit Kopfzeile und verstecktem Merkmal, dazu die Chat-Ausgabe mit `ERGEBNIS`-Block. Kein Ticket-Kommentar (der Kopf hat kein `meldeziel`).
- Keine Marke. Handlungsbedarf nur bei einem neuen Vorschlag mit `ja` oder `unklar`; bei einem Fehler des Starters eine Fehlerzeile in Ablage und Chat (scheitert die Ablage selbst, nur im Chat).
