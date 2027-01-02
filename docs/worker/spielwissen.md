---
routine: spielwissen
skript: scripts/worker_spielwissen.py
modell: nein
meldeziel: @@{SPIELWISSEN_TICKET}
wecken: ja
---

# Spiele-Wissen — Versionsangaben gegen ihre Quellen prüfen

Das feste Skript liest die Spiele-Wissens-Sammlung in `ks-bau`
(`docs/referenz/REFERENZ_Spiele-Wissen*.md`) und vergleicht jede Versionsangabe
mit ihrer Quelle. Die Sammlung ändert es nie. Sonderfälle der Zuordnung stehen in
`ks-bau` unter `config/spielwissen_quellen.json` (Kennung → `nvchecker`-Felder).

Der Starter kommentiert neue Fälle am Ticket #@@{SPIELWISSEN_TICKET}. Ein Fall ist eine neuere
Version (Kennung wie `SW-T04-01: 1.65.2 → 1.66.1`) oder die Sammel-Meldung
`Frist 180 Tage, Stand JJJJ-MM` für Einträge, deren `geprueft` älter als 180 Tage
ist; welche Einträge das sind, steht im Bericht. Was nicht prüfbar ist, steht mit
Grund im Bericht. Der Bericht nennt bei jedem Lauf alle Abweichungen.

## Nachzug durch eine Ticket-Sitzung

Eine Meldung ist ein Hinweis zum Nachsehen, kein Beweis: In der Messung waren
2 von 7 falsch. Die Sitzung geht je Fall so vor:

1. Die Meldung an der Quelle prüfen.
2. Stimmt sie, die Sammlung in `ks-bau` nachziehen (samt `versionsdatum`, das der Lauf nicht
   liefert).
3. Den Fall schließen, mit der Kennung wörtlich aus der Meldung:
   `python scripts/worker_tafel.py fall-erledigt spielwissen --kennung "<Kennung>"`
4. Ist die Meldung bestätigt falsch, die Quelle als Zeile in
   `config/spielwissen_quellen.json` in `ks-bau` berichtigen. Sonst öffnet der nächste
   Lauf den geschlossenen Fall erneut.

Ein Versions-Fall bleibt offen, bis er so geschlossen wird; das gilt auch, wenn
er schon nachgezogen oder durch eine neuere Version überholt ist.

## Betrieb

Probe: `python scripts/worker_start.py spielwissen --trocken` (keine Ablage, kein
Kommentar). Die Routine steht in `docs/worker/zeitplan.json` auf `aktiv: false`
und wird nur auf @@{EIGENTUEMER_NAME}' Wort eingeschaltet
(`docs/tech/scripts/11h_worker_start.md`, Abschnitt 11h-3).

Skript, Sammlung und Zuordnung liegen in `ks-bau`, dieser Auftrag nur hier. Der heutige Starter sucht
beide an derselben Wurzel (`starten()` in `scripts/worker_start.py`). Vor dem
Einschalten und vor jeder Probe über den Starter muss er deshalb Auftrag und Skript
aus getrennten Orten lesen können; bis dahin endet der Lauf mit einem Fehlerbericht.
