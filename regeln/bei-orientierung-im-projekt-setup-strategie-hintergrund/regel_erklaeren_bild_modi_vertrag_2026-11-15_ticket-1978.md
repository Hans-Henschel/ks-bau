---
name: Erklären mit Bild — Modi, Darstellung, Ablauf und Verbote
description: "[P2] Fragt Hans „erklär …“, antwortet das Modell in Text; ein Bild (Nerd, Überblick, Frei) im Regelfall nach Hans' Ja; Nerd und Überblick aus dem Zieher scripts/code_bild.py, ein Frei-Schema ohne Zieher und als solches gekennzeichnet. Bild-Modi, Darstellung, Ablauf, Belegpflicht, Grenzen."
type: regel
lagen:
  - Bei Orientierung im Projekt (Setup, Strategie, Hintergrund)
bindung: P2
maschinell geprüft: ""
---
# Erklären mit Bild — Regel

Fragt Hans „erklär …“, antwortet das Modell in Text; ein Bild (Nerd, Überblick, Frei) kommt im Regelfall nach Hans' Ja; Nerd und Überblick kommen aus dem Zieher `scripts/code_bild.py`, ein Frei-Schema ohne Zieher und als solches gekennzeichnet. **Geltung:** jedes Werkzeug; der Claude-Code-Skill `ks-erklaeren` ist nur der Auslöser und zeigt auf diese Regel.

## Regel

Fragt Hans „erklär …“, antwortet das Modell standardmäßig in Text. Macht ein Bild die Antwort spürbar leichter, nennt es in einem Satz Modus und Bild (siehe „Bild-Modi“) und fragt Hans als Text; damit Hans kein ungewolltes Bild bekommt, wird im Regelfall nach seinem Ja gezogen oder gezeichnet; fragt Hans selbst nach einem Bild, gilt das als Ja. Damit jede Linie belegt bleibt, kommt in Nerd- und Überblick-Bildern im Regelfall jede Linie aus `scripts/code_bild.py`; das Modell wählt Aufruf und Ausschnitt, ergänzt im Regelfall keine Linie, lässt den erzeugten Bildtext des Nerd-Bildes unverändert und zeichnet bei fehlendem Zieher-Ergebnis im Regelfall kein Code-Bild. Ein Frei-Schema trägt keine Code-Herkunft und sagt das im Bild.

## Auslöser

- Löst die Abwägung aus: „erklär mir …“, „erklär …“ mit einem Gegenstand im Code, im Ablauf, in einem Lauf oder in einem Ticket (Nerd, Überblick) oder mit einem Konzept, einem Plan oder etwas, das es als Code noch nicht gibt (Frei).
- Löst nicht aus: „erklär kurz in einem Satz“ (Antwort in einem Satz, ohne Bild), reine Status-Fragen („Wo stehen wir?“), Fragen ohne Gegenstand, den ein Bild darstellen kann.
- Die Frage entscheidet, nicht das Wort: Kennt der Zieher den Gegenstand nicht und hat er keinen Code, geht die Frage auf Frei; ist es Code, den der Zieher nicht kennt, gibt es Frei nur auf Hans' Wunsch. Kommt kein Frei-Schema in Frage (Code ohne Hans' Wunsch), hilft es nicht oder lehnt Hans es ab, antwortet das Modell in Text und sagt, dass kein Bild möglich ist.
- Fragt Hans selbst nach einem Bild („mit Bild“, „zeichne“, „zeig mir den Ablauf als Bild“), entfallen Abwägen und Frage; der Ablauf beginnt bei Schritt 1.

## Bild-Modi

| Modus | Wofür | Quelle |
|---|---|---|
| **Nerd** | so genau und tief wie möglich, das heutige Verhalten | Zieher, alle Linien, Bild-Rahmen `*.widget.html` im Regelfall unverändert |
| **Überblick** | Abhängigkeiten und grobe Struktur (Vorgabe bei Gegenstand im Code) | derselbe Zieher-Aufruf, das Modell vereinfacht |
| **Frei** | Gegenstand ohne Code: Konzept, Plan, noch kein Code | keine; die Herkunft steht im Bild |

- **Wahl:** Nennt Hans einen Modus („Nerd“, „genau“, „alle Details“ · „Überblick“, „grob“ · „frei“), gilt er. Sonst entscheidet der Gegenstand: Code, Ablauf, Lauf, Ticket-Entscheidungen → Überblick (kennt der Zieher den Code nicht: Text ohne Bild, Frei nur auf Hans' Wunsch, siehe „Auslöser“); Konzept, Plan oder etwas, das es als Code noch nicht gibt → Frei. Nerd wählt das Modell im Regelfall nicht von selbst (der Überblick ist die Vorgabe bei Gegenstand im Code); nach einem Überblick liegt das Nerd-Bild schon vor und wird auf Nachfrage ohne neuen Zieher-Lauf gezeigt.
- **Überblick, Vereinfachung:** Ausgangspunkt ist der Zieher-Lauf wie beim Nerd-Bild; das Modell liest dessen `.json`. Erlaubt: Linien und Kästen weglassen, mehrere Zieher-Kästen zu einer benannten Gruppe zusammenfassen, in Laien-Sprache benennen, anordnen. Damit der Überblick belegbar bleibt, unterbleiben im Regelfall: Kasten, Pfeil oder Gruppe ohne Zieher-Herkunft, geänderte Pfeilrichtung, ein Pfeil zwischen Gruppen ohne mindestens eine Zieher-Linie zwischen ihren Mitgliedern, Aussagen über Bedingungen oder Inhalte. Lücken bleiben sichtbar. Jeder Pfeil trägt die Zieher-Linien (`L…`) im Tooltip, nicht sichtbar im Bild (im Nerd-Bild bleiben sie sichtbar); wo die Anzeige keinen Tooltip hat (Markdown-Rückfall), stehen sie in einer Fußzeile. Jede Gruppe nennt ihre Mitglieder.
- **Überblick, Kopf im Bild:** „Überblick, vereinfacht · Zieher-Aufruf, Commit · n von m Linien gezeigt · Nerd-Bild: <Pfad der `*.widget.html`>“. Handzuordnung und Lücken tragen ihre Kennzeichnung wie im Nerd-Bild. Zeigt der Zieher-Aufruf nur eine Richtung (z. B. `fokus <datei>` nur ausgehende Linien), sagt Kopf oder Fußzeile, welche. Die Gruppennamen sind eine Lesart des Modells; das steht im Bild.
- **Frei, Kennzeichnung:** Kopf im Bild: „Freies Schema · kein Code-Beleg · Herkunft: <Hans' Wort | Plan-Datei:Zeile | Wissen des Modells>“. Keine `L…`-Nummern, kein `datei:zeile` an Linien, kein Commit; abgesetzte Optik (gestrichelte Kästen), damit es nicht wie ein Zieher-Bild aussieht. Hat der Gegenstand Code, gibt es Frei nur auf Hans' Wunsch.

## Darstellung

Gilt für alle drei Modi; einfache, lesbare Schemas, keine Zeichnung aus Zeichen, wenn eine andere Form geht.

1. **Im Chat**, wenn das Werkzeug es zeigt: Inline-Anzeige (`show_widget`, Claude Desktop; Nerd: der Rahmen im Regelfall unverändert) oder, wo keine Anzeige da ist, eine Markdown-Tabelle bzw. Liste mit Pfeilen. Was Chats von Codex, OpenCode und Pi rendern, ist im Repo nicht belegt.
2. **Artifact oder HTML-Datei** (Artifact: Claude Code; sonst die HTML-Datei, Pfad nennen; beim Nerd-Bild die `*.widget.html` selbst, weil ihr Skript von `esm.sh` lädt, `scripts/code_bild.py:38`, und Artifact fremde Skript-Hosts nicht zulässt): nur wenn die Komplexität es für die Lesbarkeit erfordert. Prüfbar: das Modell benennt in einem Satz, was das Chat-Bild nicht kann und Artifact/HTML kann (Zoom, Aufklappen, Filter, mehrere Ansichten), oder Hans fragt nach mehr Größe oder Zoom. Wurde Artifact/HTML wegen der Komplexität gewählt, gilt bei Überblick: oben der Überblick, darunter alle Linien (mit `datei:zeile`) zum Aufklappen je Gruppe; bei Nerd: der ursprüngliche Rahmen im Regelfall unverändert; bei Frei: oben das grobe Schema, darunter die Teile zum Aufklappen, ohne `datei:zeile` (Kennzeichnung nach „Bild-Modi“). Eine feste Zahl als Grenze gibt es nicht.
3. **ASCII** (Text-Schema im Codeblock) nur mit einem Satz zum klaren Vorteil (z. B. Dateibaum) oder wenn 1 und 2 im Werkzeug nicht verfügbar sind; dann mit dem Satz „Keine bessere Darstellung verfügbar“.

## Ablauf

0. Abwägen: Hilft ein Bild spürbar (Abläufe, Verzweigungen, Abhängigkeiten, Vergleich zweier Stände, Reihenfolge eines Laufs)? Nein: Antwort in Text, keine Frage. Ja: in der Antwort ein Satz, welcher Modus und welches Bild möglich sind, und die Frage, ob es gezogen werden soll (Text, kein Pop-up). Zieher oder Zeichnung im Regelfall nach Hans' Ja (fragt Hans selbst nach einem Bild, entfällt die Frage, siehe „Auslöser“). Hat Hans in dieser Sitzung zu demselben Gegenstand abgelehnt, fragt das Modell nicht erneut.
1. Frage auf einen Gegenstand eingrenzen (eine Komponente, ein Ablauf, ein Vergleich, ein Lauf). Im Regelfall ohne Gesamtbild des Repos.
2. Nerd und Überblick: Aufruf wählen. Frei überspringt Schritt 2 und 3 und zeichnet aus der genannten Herkunft.

| Frage | Aufruf |
|---|---|
| Wie läuft der Bau-Graph? Welche Wege gibt es von A nach B (ohne C)? | `graph` (mit `--wege`) |
| Was hängt an dieser Datei? Welche Prozesse ruft sie? | `fokus <datei>` |
| Wie läuft diese Funktion, welche Verzweigungen hat sie? | `fokus <datei> --funktion <name> --bild aktivitaet` |
| Was hat sich zwischen zwei Ständen geändert? | `diff <alt> <neu>` |
| Was ist im Lauf X passiert? | `lauf` |
| Was hat die Sitzung X getan (nur Metadaten)? | `sitzung` |
| Welche Entscheidungen standen an Ticket N? | `marken` |

3. Nerd und Überblick: Zieher aufrufen und das Ergebnis lesen: Beleg-Liste, Lücken, Kopfzeile mit Commit.
4. Nerd: den Bild-Rahmen (`*.widget.html`) im Regelfall unverändert an die Anzeige (`show_widget`) geben; fehlt `show_widget`, den Pfad zur `*.widget.html` nennen. Damit die Prüfsumme in der Fußzeile stimmt, bleibt der Rahmen im Regelfall, wie er ist (nichts umbenennen, nichts ergänzen, nichts „aufräumen“). Überblick und Frei: Darstellung nach „Darstellung“, Kennzeichnung nach „Bild-Modi“.
5. In zwei bis fünf Sätzen erklären, in einfacher Sprache, mit Fundstellen (`datei:zeile`, Commit; bei Frei die Herkunft). Lücken und Handangaben beim Namen nennen.
6. Zoom: auf Nachfrage bei Nerd und Überblick ein neuer Zieher-Aufruf mit engerem Fokus; der bisherige Fokus bleibt, nur der neue Teil kommt dazu. Bei Frei ein engeres Schema aus derselben Herkunft.

## Was im Bild und was im Text steht

- **Im Bild (Nerd, Überblick):** im Regelfall nur Linien aus dem Zieher. Jede hat die Herkunft `code`, `lauf`, `marke` oder `hand`. Grund: Nur der Zieher belegt eine Linie; Frei besteht aus Linien des Modells und ist deshalb im Bild gekennzeichnet.
- **Lücken** (`luecke`) stehen als Lücke im Bild und im Text, nicht als Linie, damit eine Lücke nicht wie ein Beleg wirkt.
- **Handangaben** (die Zuordnung Datei → Baustein) sind im Bild als „Zuordnung: Hand“ markiert; eine Datei ohne Eintrag heißt „nicht zugeordnet“.
- **Frei** besteht aus Linien des Modells und ist deshalb im Bild gekennzeichnet („Bild-Modi“).
- **Aussagen des Modells** (Nerd, Überblick) über Inhalte, die der Zieher nicht zieht (z. B. was eine Bedingung in einer Routen-Funktion prüft), stehen im Text, getrennt als „Lesung des Modells“, mit Fundstelle, und im Regelfall nicht als Linie, damit Modell-Lesung und Zieher-Beleg getrennt bleiben.
- **Soll-Ist:** im Code-Bild kommt die Ist-Seite vom Zieher; die Soll-Seite (Plan-Dokument) steht als wörtliches Zitat mit Fundstelle im Text, nicht als gezeichnete Linie.
- Die Prüfsumme in der Fußzeile des Nerd-Bildes zeigt, ob der Bildtext unverändert angekommen ist. Zeigt sie „ABWEICHUNG“, wird das Bild verworfen und der Zieher neu aufgerufen.

## Arbeitsart

- **Verstehen** (Standard): schmalste Quelle, ein kleines Bild, zwei bis fünf Sätze. Im Regelfall ohne ungefragte Sicherheitsbewertung, ohne Go oder NO-GO, ohne Ticket, ohne Revision, damit „erklär“ beim Verstehen bleibt.
- **Untersuchen** (ausdrücklich oder bei eindeutig angefragter Bewertung, z. B. „Kann `plan_node` übergangen werden?“): gleicher Ausgangspunkt, dazu Risiken, Redundanz, Alternativen. Bewiesener Defekt, plausible Hypothese und bewusste Entscheidung bleiben getrennt benannt. Kein stilles Ändern von Code.

## Verbote

Im Regelfall gilt Folgendes, jeweils mit dem Zweck dabei:

- Der Zieher wird nach Hans' Ja aufgerufen (Ausnahme: Hans fragt selbst nach einem Bild), damit kein ungewolltes Bild entsteht.
- Ein Nerd- oder Überblick-Bild entsteht aus einem Zieher-Ergebnis, damit jede Linie belegt ist. Schlägt der Zieher fehl (Exit ≠ 0), sagt die Antwort „Kein Zieher-Ergebnis, daher kein Bild“ und nennt den Grund.
- In Nerd- und Überblick-Bildern werden Verbindungen weder gezeichnet noch ergänzt noch verschoben, auch nicht „zur Verdeutlichung“, damit das Bild belegtreu bleibt: Verschieben heißt, Anfang oder Ende einer Verbindung zu ändern; die geometrische Anordnung im Überblick bleibt erlaubt. Neue Beziehungen entstehen dabei nicht. Ein Frei-Schema tritt nicht als Code-Bild auf, sondern gekennzeichnet nach „Bild-Modi“.
- Nachrichtentexte aus Sitzungen kommen nicht ins Bild: `sitzung` liefert nur Metadaten.
- Ein Bild ersetzt weder Tests noch Treue-, Kontra- oder Abnahme-Prüfung.
- Der Auslöser startet nichts anderes (kein Bau, kein Audit, keine Ticket-Anlage, keine Plan-Änderung), damit „erklär“ keine Nebenwirkung hat.

## Belegpflicht

Damit ein Bild als Beleg trägt, liest im Regelfall, wer es in einem Plan oder Review nutzt, vorher fünf Linien gegen den Quelltext am genannten Commit. Überblick und Frei zählen nicht als Beleg (sie sind Lesarten des Modells, nur das Nerd-Bild ist belegbar); beim Überblick ist das Nerd-Bild, das er nennt, der Beleg.

## Grenzen

Der Zieher kennt keine Bedingungen (nur ihre Routen-Funktion), keine dynamisch gebauten Aufrufe (sie sind Lücken), keine Wiederaufnahme ohne `source='update'` oder Halt-Zeile. Das Bild sagt das, die Antwort wiederholt es. Das gilt für Nerd und Überblick; ein Frei-Schema hat keinen Zieher.

Abweichung vom Regelfall mit Grund offen ausweisen (`regel_hinweis_statt_grenze`).

Abgelöst am 2026-12-01 (W7-E3 Audit R1), Grund: Der erste Satz nannte den Zieher als einzige Quelle auch für Frei; Frei hat nach „Bild-Modi“ und „Ablauf“ keinen Zieher; alter Wortlaut des ersten Satzes: „Fragt Hans „erklär …“, antwortet das Modell in Text; ein Bild (Nerd, Überblick, Frei) nur nach Hans' Ja und nur aus dem Zieher `scripts/code_bild.py`.“
