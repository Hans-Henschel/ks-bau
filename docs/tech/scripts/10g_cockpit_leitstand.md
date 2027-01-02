
# Quelle `leitstand` — `scripts/cockpit_leitstand.py` (W18 E1, #6288)

- **Zweck:** 20. Quelle von `cockpit_erzeuger.py`: Initiativen, Wartet-Aufteilung und gearbeitete Tickets. Speist die Seite `/leitstand` (W18 E2, siehe unten).
- **Abrufe:** nur lesende `gh api`-Abrufe, höchstens fünf gleichzeitig, kein Zwischenspeicher, Quellgrenze 120 s.
- **Reihenfolge:** startet nach `wartende` (auch bei Einzelauswahl) und liest deren Hülle über `--wartende-datei`; ist diese ausgefallen, nicht ersetzbar oder ohne `frage_echt` (`wartet_liste.py`: erster offener Grund, dessen Kennung nicht mit `halt-` beginnt, sonst `null` = „nur Marke“), dann sind `wartet`, `wf`, `wm` `null` mit Grund in `wartet_grund`, nie 0.
- **Schwerpunkt-Datei:** `schwerpunkte.json` auf dem Zweig `leitstand` des privaten Ticket-Repos. Alle Felder sind Pflicht, unbekannte Felder sind ein Fehler: `{"schema": 1, "delegator": <nr>, "schwerpunkte": [{"name": "<Text>", "gewicht": 0..100, "direkt": [<nr>], "rand": [<nr>]}], "bereiche": {"<Name>": [<nr>]}, "ausblenden": [<nr>], "zusaetzlich": [<nr>]}`. Fehlt sie (404), ist sie über 1 MB oder formfalsch, bleibt die Quelle `ok`, meldet `datei.fehler` und liefert keine Schwerpunkte, keinen Delegator und keine Ausnahme. Unbekannte oder geschlossene Nummern stehen in `datei.hinweise`. Andere Abruf-Fehler: Quelle ausgefallen.
- **Initiativ-Regel:** offen und (1) ohne offenes Eltern-Ticket mit Unter-Tickets oder Planer/Manager (Marke `rolle:planer` oder Titel-Zusatz), oder (2) direktes Kind des Delegators, oder (3) in `direkt`/`rand`, oder (4) in `zusaetzlich`; nie der Delegator oder `ausblenden`.
- **Zurechnung:** bei der nächsten Initiative auf dem Eltern-Weg (höchstens 8 Ebenen), sonst „außerhalb“ (`ausserhalb`, `wartet.aussen_*`). Fehlt einem zählenden Ticket (gearbeitet oder wartend) ein Vorfahr in den Listen, wird er gezielt per Nummer nachgelesen (höchstens 8 Runden, bis 100 Nummern je Abruf). Ein nicht mehr vorhandenes Ticket zählt „außerhalb“ und steht mit Anzahl in `hinweise`.
- **Zählung:** Gearbeitet = verschiedene Tickets mit gelandetem PR (`ticket/<nr>-…`) aus Ticket- und Code-Repo, je Berliner Tag: 7 Tage und 9 gleitende Wochen; PRs ohne Nummer in `ohne_nummer`. Es zählen nur PRs mit Ziel `main`. `geschlossen7` zählt nur direkte Unter-Tickets.
- **Grenzen:** Marken und `blockedBy` je 50, Unter-Tickets 100: eine Fortsetzung ist ein Quellfehler, nie abgeschnitten. Textanfang 400 Zeichen. Alle Listen werden vollständig geblättert.

## Seite `/leitstand` — `tools/cockpit/assets/leitstand.js` und `leitstand.css` (W18 E2)

- **Daten:** `glance.yml` legt die Quelle als Text in `data-daten` der Wurzel `#leitstand`; der Browser ruft nichts ab. Kein zusätzlicher Takt: die Auffrischung ist `erneuern()` aus `cockpit.js`.
- **Anzeige:** Regler je Schwerpunkt und für eigene Suchwörter, sechs vordere Karten (sieben Tage, neun Wochen), Tabellen, Wartet- und Arbeits-Spalte, Detail mit Ticket-Liste (noch ohne Abnahme-Seite; Bereichs-Ansicht ist E4).
- **Merker:** `localStorage` `leitstand-regler` (gilt nur, solange die Vorgabe-Gewichte der Datei gleich sind; sonst verfällt er samt eigener Suchwörter), `sessionStorage` `leitstand-ansicht` (Eingabetext, Fokus, Aufgeklapptes, offene Initiative, Leseposition).
- **Ausfall:** Quellen-Ausfall und Fehler der Schwerpunkt-Datei stehen sichtbar oben; ohne lesbare Daten steht „unbekannt“, nie 0.
- **Z5:** nur die in `pruefen_e15.py` (`Z5_LEITSTAND_KNOEPFE`) wortgleich gelesenen Knopf- und Handler-Zeilen sind zugelassen; jede Änderung daran ist wieder ein Fund, bis die Liste nachgelesen ist.
- **Grenzen:** Tagesbild 63 Tage (auf der Seite genannt), sechs Karten, ohne Gewichte zehn Initiativen unter „Dahinter“ und der Rest unter „Ruhiger“.
