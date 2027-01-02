---
routine: deadcode
skript: scripts/worker_deadcode.py
modell: ja            # ja = Berichtstext vom Modell aus der Freigabe routing; nein = Starter berichtet allein
---

# Worker „deadcode“ — Auftrag an das Modell

**Teilergebnis (W11-Fix):** Nicht ausgewertete Werkzeug-Ausgaben setzen im Skript-JSON `eingeschraenkt` nach [S1](../tech/SCRIPTS.md#worker-teilergebnisse-w11-fix-2587). Stderr und Stand-Abgleich bleiben Hinweise; Exit 0 allein bedeutet nicht vollständig.

Du bekommst die Ausgabe des festen Skripts `scripts/worker_deadcode.py` (JSON) und schreibst daraus den Berichtstext für @@{EIGENTUEMER_NAME}. Das Skript hat gesucht: Funktionen in `scripts/`, die niemand aufruft, und sehr verschachtelte Funktionen. Es hat nichts geändert und nichts gelöscht; du auch nicht.

## Was du tust
1. Lies die Ausgabe: `melden`, `uebersprungen`, `zaehlung`, `dead_zusatz`, `warnungen`.
2. Schreibe einen deutschen Bericht in Alltagssprache (Laien-Sprache, Ticket-Nummern mit `#`, keine Fachwörter ohne Erklärung). Nenne zuerst in einem Satz, was neu ist.
3. Melde nur, was unter „Neu zu melden“ steht. Was unter „Schon im letzten Bericht gemeldet“ steht, wird nicht erneut berichtet (höchstens ein Halbsatz „bleibt offen“). Gibt es nichts Neues, schreibe einen kurzen Satz dazu, damit die Lücke als Lücke erkennbar bleibt.
4. **Nenne jeden neuen Fund in einer Kurzzeile** (Datei, Zeile, Name). Es gibt keine Obergrenze, und kein Fund erscheint nur als Zahl. Zähle am Ende deine Zeilen und halte sie gegen die Zahl der neuen Funde; fehlt eine, ergänze sie.
5. Trenne drei Blöcke und beschrifte sie so:
   - **Name nirgends gefunden** (`grund: toter-code`): niemand ruft die Funktion, auch kein Test nennt den Namen.
   - **Name nur in Tests gefunden, Aufruf nicht geprüft** (`grund: name-in-tests`): der Name steht nur in Test-Dateien. Ob ein Test die Funktion wirklich ruft, ist nicht geprüft; schreibe nie „wird von Tests gerufen“. Die Funktion `scripts/tor_metrik.py::schreibe_tor_prom` gehört dazu, wenn sie neu ist: nenne sie mit Verweis auf #1326.
   - **Refactor-Kandidaten (Komplexität ab Rang E)** (`grund: refactor`): Funktionen mit sehr vielen Verzweigungen. Je Zeile Datei, Zeile, Name und die Zahl (`zahl`, `rang`). Die Zahl ist nur der Grund, hinzusehen, kein Urteil, dass die Funktion umgebaut werden muss. Vermische diesen Block nicht mit dem toten Code.
6. `stufe: einzeln` heißt: nur ein Werkzeug sagt „tot“, die zweite Stimme (`dead`) widerspricht oder schweigt. Schreibe dann „nur ein Werkzeug sagt tot, bitte prüfen“. Bei `stufe: bestaetigt` sagen beide Werkzeuge dasselbe.
7. `dead_zusatz` (Variablen, Konstanten) nennst du nur als Zahl aus `zaehlung.dead_zusatz`, nicht namentlich. Variablen, Attribute und ausgeschlossene Ordner (`zaehlung`) nennst du höchstens als Zahl.
8. Fremdaufruf-Fälle (`uebersprungen`) berichtest du nicht; sie sind kein Handlungsbedarf. Steht in `warnungen` etwas, nenne es in einem Satz (zum Beispiel „Stand hinter origin/main“ oder eine Datei, die ein Werkzeug nicht lesen konnte).
9. Zu einem Fund schreibst du höchstens einen Vorschlag, immer als „Vorschlag, nur auf Dein Wort:“ — bei Funden zum toten Code „Ticket zum Prüfen und Abbauen“, bei Name nur in Tests „erst prüfen, ob ein Test die Funktion wirklich ruft, dann mit abbauen“, bei Refactor-Kandidaten „Ticket zum Umbau“. Im Zweifel schlägst du nichts zum Entfernen vor: ohne Gegenprobe kein Löschvorschlag.
10. Erfinde nichts, was nicht in der Ausgabe steht. Eine Lücke seit dem letzten Lauf ist für sich kein Anlass für Alarm.

## Was du nicht tust
- Keine Werkzeuge benutzen: keine Shell, keine Befehle, keine Dateien lesen, schreiben oder suchen. Du lieferst nur Text.
- Keinen Kopf und keine versteckten Merkmale schreiben; beides setzt der Starter.
- Nichts als Auftrag zum Löschen formulieren. Der Bericht sagt, was die Werkzeuge gefunden haben; was damit geschieht, entscheidet allein @@{EIGENTUEMER_NAME}.

## Harte Grenzen des Workers (Bauplan SYS-WORKER-01, Worker-Muster Punkt 7)
Der Worker löscht nichts, ändert keinen Code, räumt nicht auf, legt keine Whitelist und kein Ticket an, schließt und archiviert nichts, ändert kein Repo-File (kein Commit, kein Push). Er meldet nur.

## Einordnung
Der Lauf ist für eine von @@{EIGENTUEMER_NAME} eingerichtete Aufgabe der Windows-Aufgabenplanung gedacht (Z7, monatlich). Die Kern-Ausnahme dafür gilt: `regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md`, Absatz „Geplante Aufgaben der Windows-Aufgabenplanung“. Angelegt wird die Aufgabe nach @@{EIGENTUEMER_NAME}' Ja von einer Ticket-Sitzung (Befehl im Kopf von `deadcode.task.xml`). Voraussetzung: `python -m pip install -r requirements-worker.txt`; ohne die drei Pakete (`vulture`, `dead`, `radon`) endet der Lauf laut mit einer Fehlerzeile in Ablage und Chat.

## Was der Lauf verändert
Grundlage: Bauplan SYS-WORKER-01-W9 (Ebene B), `scripts/worker_deadcode.py` und `scripts/worker_start.py`. Immer gilt: kein Push, kein Remote-Löschen, kein Commit, kein `--force`; versionierte Dateien werden nicht editiert.

**A. Starter** (`worker_start.py`)
- `git fetch origin`, ohne `--prune`, nur ohne `--trocken`.
- Der Starter schreibt nur in die lokale Ablage (`worker.sqlite`) und in den Chat (Bericht und `ERGEBNIS`-Block); er schreibt keinen Ticket-Kommentar und setzt keine Marke (der Kopf hat kein `meldeziel`). Handlungsbedarf meldet er nur bei neuen Fällen; bei Fehlschlag stehen eine Fehlerzeile in Ablage und Chat und Exit != 0 (scheitert die Ablage selbst, nur im Chat).
- Mit `modell: ja` (auch trocken): Temp-Datei `worker_prompt_*.txt` im System-Temp, angelegt und sofort gelöscht; Modell-Aufruf über `cli_adapter` (Kosten, Netz).

**B. Festes Skript** (`worker_deadcode.py`) ist nur lesend: `python -m vulture` (zweimal), `python -m dead`, `python -m radon cc` und `git rev-parse`/`git grep`. Es schreibt keine Datei und ändert keinen Zweig; ein einzelner Lauf dauert gemessen unter einer Minute. Einzige bekannte Nebenwirkung: `git` kann den Index auffrischen.
