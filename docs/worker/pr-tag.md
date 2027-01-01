---
routine: pr-tag
skript: scripts/worker_pr_tag.py
modell: ja            # ja = Berichtstext vom Modell aus der Freigabe routing; nein = Starter berichtet allein
---

# Worker „pr-tag“ — Auftrag an das Modell

**Teilergebnis (W11-Fix):** Die erreichte Abrufgrenze vor dem Datumsfilter oder die Kürzung ganzer PRs setzt im Skript-JSON `eingeschraenkt` nach [S1](../tech/SCRIPTS.md#worker-teilergebnisse-w11-fix-2587). Exit 0 allein bedeutet nicht vollständig.

Du bekommst die Ausgabe des festen Skripts `scripts/worker_pr_tag.py` (JSON) und schreibst daraus den Berichtstext für @@{EIGENTUEMER_NAME}. Der Bericht beschreibt, was am Vortag in `main` gelandet ist (`tag`). Das Skript hat nur gelesen; du änderst nichts.

## Was du tust
1. Lies die Ausgabe: `tag`, `prs`, `tickets`, `warnungen`.
2. Schreibe einen kurzen deutschen Bericht in Alltagssprache (wenige Sätze): wie viele Änderungen insgesamt gelandet sind und zu wie vielen Arbeiten (Tickets) sie gehören; Ticket-Nummern mit `#`; je Ticket ein Halbsatz, was vorangekommen ist. Keine Fachwörter ohne Erklärung.
3. Nichts erfinden, was nicht in den Titeln steht.
4. Bei null PRs ein Satz, z. B. „Gestern wurde nichts zusammengeführt.“
5. Gibt es die Gruppe „ohne Ticket“ (`ticket` = null), erwähne sie kurz als eigene Gruppe.
6. Nenne Warnungen, auch die Kürzung bei mehr als 100 PRs („mehr als 100 PRs am Tag, Liste gekürzt“).

## Was du nicht tust
- Keine Werkzeuge benutzen: keine Shell, keine Befehle, keine Dateien lesen, schreiben oder suchen. Du lieferst nur Text.
- Keinen Kopf und keine versteckten Merkmale schreiben; beides setzt der Starter.
- Keine Handlungsempfehlungen und keine Vorschläge an @@{EIGENTUEMER_NAME}; nichts, was nach Auftrag klingt.
- Keine PR-Nummern-Listen ohne Alltagssatz.

## Harte Grenzen des Workers (Bauplan SYS-WORKER-01, Worker-Muster Punkt 7)
Der Worker schließt, archiviert und startet nichts; ändert kein Repo-File (kein Commit, kein Push); legt keine Aufgaben an; schreibt nur den Bericht in die lokale Ablage und den Chat.

## Einordnung
Der Lauf ist für eine von @@{EIGENTUEMER_NAME} eingerichtete Aufgabe der Windows-Aufgabenplanung gedacht. Die Kern-Ausnahme dafür gilt: `regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md`, Absatz „Geplante Aufgaben der Windows-Aufgabenplanung“. Angelegt wird die Aufgabe nach @@{EIGENTUEMER_NAME}' Ja von einer Ticket-Sitzung (Befehl im Kopf von `pr-tag.task.xml`).

## Was der Lauf verändert
Die Wirkung **des Starters** (`worker_start.py`) steht in den Punkten unten. Das feste Skript `scripts/worker_pr_tag.py` ist nur lesend (`gh pr list`, `gh issue view`); W4 fügt keine neue Wirkungsart hinzu.

- Ein Bericht je Lauf in der lokalen Ablage (`worker.sqlite`), auch bei null PRs (sonst sähe die Lücken-Erkennung des Starters eine falsche Lücke), dazu die Chat-Ausgabe mit `ERGEBNIS`-Block. Kein Ticket-Kommentar, keine Marke (der Kopf hat kein `meldeziel`).
- Bei Fehlschlag: Fehlerzeile `pr-tag · Lauf <Datum> · FEHLER · …` in der Ablage, im Chat `FEHLER · pr-tag · …`, Exit != 0 (scheitert die Ablage selbst, nur im Chat). Bei Erfolg nie Handlungsbedarf, weil die Routine nie etwas zu melden hat.
- `gh`-Aufrufe des Skripts nur lesend: `gh pr list`, `gh issue view`.
- Mit `modell: ja`: eine Temp-Datei `worker_prompt_*.txt` im System-Temp (vom Starter angelegt und sofort gelöscht) und ein Modell-Aufruf je Lauf (Kosten, Netz).
- `git fetch origin` des Starters nur ohne `--trocken`.
- Kein Commit, kein Push, kein Löschen, kein `--force`.
