---
name: Regeln schreiben — Schreibweise, Kopf einer Regel-Datei, Kern-Aufnahme
description: "[P1] Wie eine Regel formuliert wird (Geltung, Handlung, Ausnahmen; keine Chronik), der Pflicht-Kopf jeder Regel-Datei, wann aus einer Erfahrung eine Regel wird, der Ausmist-Ablauf und die Aufnahme-Reihenfolge in den Kern."
metadata:
  type: regel
lagen:
  - Bei Regel-, Kern- und Memory-Pflege
bindung: P1
maschinell geprüft: ""
---

# Regeln schreiben

Für alle Sitzungen und jedes Werkzeug gilt diese Schreibweise im Kern, in `regeln/**`, in `.opencode/agent/*.md`; dort ist die `Why:`-Zeile Inhalt des Gedächtnis-Formats, nicht automatisch Chronik. Jede Regel liegt zentral in `regeln/` und ist über `scripts/regeln_index.py lookup` auffindbar.

Eine Regel nennt den heutigen Geltungsbereich und Auslöser, die gebotene Handlung sowie nötige Ausnahmen und Stopps. Ein knapper kausaler Grund bleibt, wenn er die Anwendung erklärt.

Vor der Bindung stellt der Schreiber die Prüffrage aus `regel_hinweis_statt_grenze`: Eine neue Regel trägt harte Wörter und P0 oder P1 nur in einer festen Klasse (Unrückholbares, Zugangsdaten, Halt, Ziel-Hoheit, stehendes Prozess-Tor, eindeutig Prüfbares); jede andere trägt P2 und die Hinweis-Form (Zweck, Anlass). Die Klasse „eindeutig Prüfbares“ braucht ein durchsetzendes Programm, das den Ausweg nennt.

Bevor eine bestehende Regel angewendet, geändert oder gestrichen wird, gilt der Konflikt-Weg in `regeln/bei-regel-kern-und-memory-pflege/regel_regelhaltung_hinterfragen_halt4_2026-11-15_ticket-1978.md`: Sinn · Profi-Weg · Ausnahme · streichen — bei Konflikt und bei Skepsis.

Nicht in den Regeltext gehören alte Fassungen, abgelöste Zustände, Änderungs- und Belegfall-Chroniken, der Weg zur Entscheidung sowie Besitz- und Sperr-Etiketten (wem etwas gehört, was gesperrt ist — das setzen die Werkzeuge selbst durch). Datum, Version oder Herkunft bleiben, wenn sie heute selbst Bedingung oder nötiger Vertragswert sind.

Der wörtliche Vorher/Nachher-Stand liegt in Git-Diff und Commit; Hans-Wortlaut und Entscheidungen am Ticket (Issue-Kommentar), nach Abschluss im Archiv. Befund-Akten folgen ihren eigenen Aufnahme-Regeln, nicht jeder Fall wird dort eingetragen. Die aktuelle Wirkung eines Hans-Entscheids steht in der Regel, sein Entscheid bleibt am bestehenden Nachweisort auffindbar.

In `regeln/*.md` steht die Regel vorn: Der erste Satz sagt, was gilt. Die Entstehung (Datum, Set, Anlass, Hans-Wortlaut) steht, wenn sie bleiben soll, nur als letzter Block der Datei unter der Beschriftung `**Herkunft (Entscheidung mit Begründung, <Datum>):**` oder `**Herkunft (ungeprüfte Praxis, <Datum>):**` (genau eine Art je Datei). Dieser Block zählt nicht als Regeltext; er ist die Ausnahme dazu, dass Herkunft nicht in den Regeltext gehört und Hans-Wortlaut am Ticket steht (beide vorige Absätze). Vor der Regel steht keine Herkunft.

**Kopf einer Regel-Datei.** Jede Datei unter `regeln/` (auch in Lage- und Art-Ordnern) außer `MEMORY.md` beginnt mit einem YAML-Kopf in dieser Form; `regeln/_archive/` und der erzeugte Ordner `regeln/_wegweiser/` sind ausgenommen. **Ort:** Eine Regel liegt in `regeln/<ordner>/`; der Ordner ist die ASCII-Kurzform ihrer ersten Lage (`lagen`, erster Eintrag; dieselbe Kurzform wie der Dateiname ihres Wegweisers), ein Werkzeug-Papier liegt in `regeln/<art>/`. Der Ort folgt dem Kopf: `python scripts/regeln_index.py ordnen` legt die Dateien dorthin, `check` meldet jede Abweichung. Dateinamen sind über alle Ordner eindeutig; Verweise nennen den Pfad ab `regeln/`.

```yaml
---
name: <Titel>
description: <eine Zeile: was gilt und wann>
lagen:
  - <Arbeits-Lage>
bindung: P2
maschinell geprüft: ""
---
```

- `lagen`: eine oder mehrere Arbeits-Lagen, in denen die Regel gilt.
- `bindung`: `P0` bis `P3` nach `regeln/bei-regel-kern-und-memory-pflege/regel_prioritaeten_skala_p0_p3_2026-11-15_ticket-1978.md`.
- `maschinell geprüft`: Kennung (`id`) der Kern-Zeile in `scripts/einordnung_regeln.json`, die diese Regel maschinell prüft; höchstens eine. Ohne Kern-Zeile steht dort `""`; `check` meldet ein leeres Feld (`scripts/regeln_index.py:552`, Muster `""` oder Kennung; Schema `:164`), damit die Rückprüfung den Vermerk lesen kann. Den Wert setzt, wer die Kern-Zeile anlegt; deren Feld `quelle` zeigt zurück, `tests/test_einordnung.py` prüft beide Richtungen.
- Ein Werkzeug-Papier (Datei ohne Verzeichnis-Eintrag: Vorlage, Chronik, Regelwerk für Prüf-Läufe) trägt `art: vorlage|chronik|regelwerk` statt `lagen` und `bindung`.
- Weitere Felder stören nicht.

`check` meldet einen doppelten Feldnamen im Kopf, damit jedes Feld eindeutig lesbar bleibt. Der Rück-Vermerk steht auf einer eigenen Zeile mit dem unzitierten Feldnamen `maschinell geprüft` und einer unzitierten Kennung; nur der leere Wert wird als `""` geschrieben. So bleibt jede erlaubte Kennung für die textbasierte Rückprüfung sichtbar.

Schema, das `check` prüft: `name` und `description` sind nicht-leere Zeichenketten; `description` steht vollständig auf einer Quelltext-Zeile (auch bei Anführungszeichen). `lagen` ist eine Liste mit mindestens einer nicht-leeren Zeichenkette. Für `bindung` sind genau `P0`, `P1`, `P2`, `P3` erlaubt. Die Kennung folgt `^[a-z][a-z0-9_]*$` oder ist leer (`""`). `art` ist eine Zeichenkette mit genau einem der Werte `vorlage`, `chronik`, `regelwerk`; bei Werkzeug-Papieren meldet `check` die Felder `lagen` und `bindung` und einen aktiven Verzeichnis-Eintrag, damit ein Werkzeug-Papier nicht als Regel indexiert wird. Weitere Felder bleiben erlaubt; `check` meldet sie, wenn sie oder der übrige Dateitext einen zusätzlichen Treffer des Rückverweis-Suchmusters auslösen, damit nur das eigentliche Kopf-Feld als maschineller Vermerk gelesen wird.

`python scripts/regeln_index.py check` meldet jede Abweichung mit Datei und Feld, ändert nichts und endet dann mit Exit 1.

Beim Ändern den geltenden Satz gezielt ersetzen, keinen „geändert am“-Nachsatz anhängen. Einzigartige Information vor dem Entfernen am passenden Ort sichern und vorher Konsumenten, feste Kennungen, Überschriften und Links prüfen; nötige Handlungs- und Stop-Regeln bleiben erhalten.

## Erfahrung, Wiederholung, Ausmisten

Ein Einzelfehler wird Erfahrung, erst die Wiederholung wird Regel, und was nichts mehr trägt, wird ausgemistet. Zweck: damit eine Regel von mehr als einem Fall getragen wird und nicht aus dem ersten Ärger entsteht, und damit der Wegweiser nicht mit Überholtem wächst. Anlass: ein Fehler, eine Rüge oder ein Beinahe-Fehler wird ausgewertet.

**Erfahrung und Regel.** `feedback_*` heißt Erfahrung, `regel_*` heißt Regel (Dateiname nach der Namensregel in `regeln/MEMORY.md`). Die Bindung P0 bis P3 steht davon unabhängig im Kopf und folgt der Prüffrage aus `regel_hinweis_statt_grenze`; ein neues Kopf-Feld gibt es für die Art nicht.

- **Erster Fall:** Das Set hält ihn als Erfahrung fest (Zweck: damit eine Regel nicht aus einem einzelnen Ärger entsteht), in der Hinweis-Form (Zweck, Anlass, Handlung), mit einer Fundstelle im Herkunfts-Block (`Herkunft (ungeprüfte Praxis, <Datum>)`; Fundstelle als `<Datei>:<Zeile> @ <Commit>` oder Ticket-Kommentar). Die Bindung folgt der Prüffrage aus `regel_hinweis_statt_grenze`, im Regelfall P2. Besteht schon eine passende Regel, ergänzt das Set dort die Fundstelle oder schärft die Regel, statt eine Datei anzulegen (`feedback_memory_konsolidierung_watchdog`). Besteht beim ersten Fall schon eine passende Erfahrung, die einen anderen Fall belegt (eigene Fundstelle, anderes Ticket oder anderer Lauf), ist das bereits der zweite Fall (Hochstufung, siehe „Zweiter Fall“); dokumentiert sie denselben Fall, ergänzt das Set nur die Fundstelle. Vor der Hochstufung prüft das Set, dass die zwei Fundstellen voneinander unabhängig sind. Aus dem ersten Fall entsteht eine Erfahrung, keine Regel (Wortlaut des Kernziels Z4, Klasse Ziel-Hoheit der Prüffrage); die festen Halte und das Löschungs-Tor gelten bei Unrückholbarem schon beim ersten Mal.
- **Zweiter Fall:** Trifft derselbe Fehler zum zweiten Mal auf die Erfahrung des ersten Falls (zwei Fundstellen aus zwei verschiedenen Fällen), ist das der Anlass für den Regel-Entwurf, Entwurf zuerst (Halt 4): Hochstufung von `feedback_*` zu `regel_*` als neue `regel_*`-Datei mit beiden Fundstellen im Herkunfts-Block (`Herkunft (Entscheidung mit Begründung, <Datum>)`). Die Erfahrung wird zum Kandidaten im Ausmist-Ablauf unten: Trägt die neue Regel ihren Inhalt ganz, wird sie nach Schritt 5 verschoben (`git mv` nach `regeln/_archive/`), nicht umbenannt (`regeln/MEMORY.md`). Besteht schon eine passende Regel, wird dort die Fundstelle ergänzt oder die Regel geschärft (keine Dublette). Die Schwelle hat dieselbe Größe wie „Konstruktionsfehler beim zweiten Mal“ in `AGENTS.md`, „Prozess-Gates“.
- **Bau-Fehler** (Prüf- oder Bau-Lauf ohne verwertbares Ergebnis, Konstruktionsfehler) gehen wie bisher in die Akten (`AGENTS.md`, „Prozess-Gates“); die Akten liefern die Zählung unten.

**Ausmisten und Wiederholung zählen.** Anlass und Prüfer: jede Änderung an einer Regel (das Set der Änderung, für die Regeln der Lage der geänderten Regel) und das Review-Datum einer Park-Welle der Initiative (der Planer, für die Lagen, die die Park-Welle berührt). Die Konsolidierungs-Welle im Watchdog (alle 10 neuen Memories, ⚠ BAUCH) bleibt ein weiterer Anlass; einen festen Zeitabstand gibt es hier nicht, er hätte keinen Messweg (⚠ BAUCH).

1. **Wiederholung suchen (Hochstufung).** `grep -rniI "<Stichwort>" regeln --include=feedback_*.md --exclude-dir=_archive --exclude-dir=_wegweiser` findet Erfahrungen, `python scripts/befunde.py suche "<Stichwort>"` die Akten; `python scripts/befunde.py zaehlen --akte fehlerbilder` (Belegfälle je Bauart) nur, wenn der Fehler ein Bau-Fehler der Fehlerbilder-Akte ist. Gesucht und gezählt wird nach Stichwort und Etikett; ob es derselbe Fehler ist, urteilt das Set und nennt die Fundstellen. Dieser Schritt dient dem zweiten Fall, nicht dem Erkennen überholter Regeln; dafür sind die Schritte 2 und 3 da.
2. **Köpfe lesen.** `python scripts/regeln_index.py lookup --situation "<Lage>"` (Regeln der Lage), `lookup --check` (Ziel fehlt, oder die Regel erklärt sich selbst für überholt) und `check` (Kopf und Index); der Kopf hat kein Datums-Feld, der letzte Änderungstag steht in `git log -1 --format=%cs -- <Datei>` und zeigt Pflege, nicht Gebrauch. Liegt ein Bericht der wöchentlichen Routine `regeln` (Regel-Hinterfrager, `scripts/worker_regeln.py`) vor, der nach der letzten Änderung der Regel entstanden und höchstens 8 Tage alt ist (Takt 7 Tage plus 1, ⚠ BAUCH), kommen seine Vorschläge und Widerspruchs-Fälle zur Lage (mit ihren Belegen) als Kandidaten dazu: `python -c "import sys; sys.path.insert(0, 'scripts'); import worker_ablage as w; print(w.berichte('regeln')[-1:], [(f['schluessel'], f['text']) for f in w.faelle_lesen('regeln') if f['offen']])"`.
3. **Tragfähigkeit prüfen.** Für jede Regel der betroffenen Lage(n) beantwortet das Set drei Fragen mit Fundstelle (Belege dazu liefert, falls vorhanden, der Hinterfrager-Bericht aus Schritt 2; er ersetzt keine Frage): (a) Gibt es den Gegenstand noch (Datei, Skript, Werkzeug, Ablauf, auf den sie sich bezieht)? (b) Trägt inzwischen ein Hook, ein Skript oder eine andere Regel denselben Inhalt (Doppelung)? (c) Widerspricht sie einer neueren Regel oder dem Kern? Jedes „nein“ bei (a) und jedes „ja“ bei (b) oder (c) ergibt einen Kandidaten.
4. **Vorschlagsliste.** Das Set legt in der Welle-Bilanz je Kandidat eine Zeile vor: `Regel · Zweck · Vorschlag (bleibt | verschieben | Entwurf Umbau | Hochstufung) · Grund`, dieselbe Form wie die Abweichungs-Zeile in `regel_hinweis_statt_grenze`. Jede Zeile geht vorher durch den „Halt-Prüfschritt vor jedem Streichen“ in `regel_regelhaltung_hinterfragen_halt4` („verschieben“ entspricht dort „raus“); der Grund nennt sein Ergebnis. Ohne Kandidaten entfällt die Zeile.
5. **Verschieben.** Eine Regel, die nach der Prüfung nichts mehr trägt, wird nach `regeln/_archive/` verschoben (`git mv`), die Verweise werden nachgezogen, und `python scripts/regeln_index.py erzeugen` läuft (Beispiel: Ticket #3081, `8e46c5fb3`). Gelöscht wird nichts ohne Hans' ausdrückliches Go (Löschungs-Tor). Die Änderung selbst läuft nach Halt 4, Entwurf zuerst.

## Kern-Aufnahme

Bevor ein Satz in den Kern kommt, sucht er seinen Platz in dieser Reihenfolge:
0. **Graph:** Kann das direkt als Knoten, Kante oder Zustand im Bau-Graphen laufen (`scripts/graph_prototype_w_graph2.py`)? Diese Stufe stellt die Frage; sie baut keinen Umzug in den Graphen.
1. **Mechanik:** ein Hook, Skript oder Wächter, der die Regel durchsetzt oder meldet.
2. **Detail-Doc:** `docs/tech/SCRIPTS.md` oder eine eigene Datei in `regeln/`.
3. **Kern:** nur der Grundsatz mit Zeiger auf Stufe 1 oder 2.

Jeder Entwurf, der Kern-Text ändert, trägt zwei Pflichtfelder in dieser Reihenfolge (Grund: Mechanik schlägt Disziplin; eine neue Regel sucht ihren Platz zuerst im Graphen und in Hook, Skript oder Wächter, `AGENTS.md` §„Mechanik statt Disziplin“):
- `Graph: ja → in den Graphen | nein, <Grund> | später: Park mit Trigger`
- `Mechanik: <Werkzeug> | keine, Urteil | später: Use-Case-Zeile`

Aufnahme-Test je Kern-Zeile: Sie ist Grundsatz oder Zeiger. Prosa, die ein Werkzeug oder ein Detail-Doc schon trägt, steht dort; im Kern bleibt der Zeiger. Eine Aussage steht im Kern an genau einer Stelle.

Eine neue `WFB-`-Station ohne Graph-Knoten meldet heute kein Werkzeug. Der Test `test_wb3_e_wfb_station_knoten_ast_lesbar_mit_realen_knoten` (`tests/test_graph_prototype_w_graph2.py`) sichert nur, dass jede Zuordnung in `WFB_STATION_KNOTEN` (`scripts/graph_prototype_w_graph2.py`) auf einen echten Knoten zeigt.

Hilfsmittel in Claude Code (ab v2.1.283): `/doctor prompt-audit AGENTS.md` sucht veraltete Anweisungen, Verweise auf fehlende Dateien oder Befehle und Widersprüche zwischen Dateien und schlägt Änderungen vor; es ändert nichts, bis man es ausdrücklich verlangt.

Abweichung vom Regelfall der Schreibweise (Teile ohne Klasse) mit Grund offen ausweisen (`regel_hinweis_statt_grenze`); die Pflichtfelder der Kern-Aufnahme und der Verweis auf den Konflikt-Weg bleiben wörtlich, bei den Schema-Aussagen im Abschnitt „Kopf einer Regel-Datei“ meldet `check` die Abweichung.
