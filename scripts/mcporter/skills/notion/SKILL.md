---
name: notion
description: Nur nutzen, wenn die Notion-Werkzeuge in dieser Sitzung nicht direkt geladen sind. Aufruf der Notion-Dienste über mcporter, wenn die nativen MCP-Werkzeuge fehlen oder abgeschaltet sind — Seiten suchen, lesen, anlegen und Inhalte aktualisieren.
---

# Notion über mcporter

Diese Sitzung hat die Notion-Werkzeuge nicht direkt geladen. Nutze sie über den
Befehl `mcporter` (Version 0.14.2).

## Aufruf

```
mcporter call notion.<werkzeug> key=wert
```

**Ablage:** Rückgaben und Argument-Dateien nur in den Unterordner `_mcp` des
aktuellen Arbeitsordners schreiben (bei Bedarf anlegen); nie nach `/tmp`,
`$TEMP` oder sonst außerhalb des Arbeitsordners.

Werkzeuge nachschlagen (nicht auswendig raten) — zuerst die Kurz-Liste, die
volle Beschreibung nur gezielt für das eine benötigte Werkzeug:

```
mcporter list notion --brief
```

Die volle Beschreibung eines einzelnen Werkzeugs in eine Datei unter `_mcp`
umleiten und von dort lesen.

**Argumente:** Lange Zeichenketten und als Zeichenkette/`unknown` deklarierte
Parameter per `key=@datei` (die Datei liegt unter `_mcp`):

```
mcporter call notion.<werkzeug> key=@_mcp/datei.md
```

Objekte und Listen als JSON-Datei unter `_mcp` per `--args "$(cat datei.json)"`:

```
mcporter call notion.<werkzeug> --args "$(cat _mcp/datei.json)"
```

`--args @datei.json` funktioniert nicht.

Der Aufruf gibt JSON aus. Nur das JSON-Objekt lesen; eine libuv-Meldung, die
danach auf Windows/Node folgen kann, ignorieren.

## Datenbanken abfragen

Zwei Wege sind erlaubt: per Abfrage (`mode` = `sql`) — zählen, summieren, wenige
Spalten, auch über mehrere Tabellen — oder im Ansichts-Modus (`mode` = `view`)
über eine gespeicherte Ansicht; dort über `has_more`/`next_cursor` blättern.
Die Ansicht ist der zweite Weg und der Rückfall: meldet Notion bei einer
Abfrage ein Kontingent, auf die Ansicht ausweichen und das laut an Hans melden
— nie still. Der Modus `rows` wird nicht verwendet. Regel, Ansichts-Kennungen
und die Lese-Hinweise je Weg (eine Abfrage-Antwort hat eine andere Form als
eine Ansichts-Antwort) stehen im Merkzettel `references/notion_quellen.md` der
Produktions-Skills.

`notion-query-data-sources` nimmt alle Argumente als **ein** Objekt im Parameter
`data` (die Kurz-Liste zeigt nur `data: unknown`); das Objekt als JSON-Datei
unter `_mcp` ablegen und mit `data=@datei` übergeben:

```
mcporter call notion.notion-query-data-sources data=@_mcp/abfrage.json
```

Die Datei enthält z. B. `{"mode":"view","view_url":"view://<kennung>","page_size":5}`;
die Folgeseite über `start_cursor` aus der Rückgabe. Für eine Abfrage steht
`mode` auf `sql`; die übrigen Felder dafür aus der vollen Beschreibung des
Werkzeugs lesen (siehe Aufruf), nicht raten.

## Abhol-Muster

Notion antwortet synchron — kein Polling. Nach einem Schreib-Aufruf das
Ergebnis-Objekt prüfen (Seiten-ID, Erfolg), bevor der nächste Schritt folgt.
`mcporter config get|list` ist nicht nötig.

## Fehlerfall

Scheitert der Aufruf, die Meldung an Hans geben — kein stiller Rückgriff auf
einen anderen Weg.
