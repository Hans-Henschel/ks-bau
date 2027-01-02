---
name: klingai
description: Nur nutzen, wenn die Kling-Werkzeuge in dieser Sitzung nicht direkt geladen sind. Aufruf der Kling-Dienste über mcporter, wenn die nativen MCP-Werkzeuge fehlen oder abgeschaltet sind — Konto und Guthaben prüfen und Video-Aufträge absetzen.
---

# Kling über mcporter

Diese Sitzung hat die Kling-Werkzeuge nicht direkt geladen. Nutze sie über den
Befehl `mcporter` (Version 0.14.2).

> **Warnung:** Jede Erzeugung kostet. Kein Preis-Werkzeug vorhanden. Vor jedem
> Auftrag Guthaben prüfen (`query_membership_and_credits`); bei Guthaben 0 nicht
> absenden, an Hans melden.

## Aufruf

```
mcporter call klingai.<werkzeug> key=wert
```

**Ablage:** Rückgaben und Argument-Dateien nur in den Unterordner `_mcp` des
aktuellen Arbeitsordners schreiben (bei Bedarf anlegen); nie nach `/tmp`,
`$TEMP` oder sonst außerhalb des Arbeitsordners.

Werkzeuge nachschlagen (nicht auswendig raten) — zuerst die Kurz-Liste, die
volle Beschreibung nur gezielt für das eine benötigte Werkzeug:

```
mcporter list klingai --brief
```

Die volle Beschreibung eines einzelnen Werkzeugs in eine Datei unter `_mcp`
umleiten und von dort lesen.

**Argumente:** Lange Zeichenketten und als Zeichenkette/`unknown` deklarierte
Parameter per `key=@datei` (die Datei liegt unter `_mcp`):

```
mcporter call klingai.<werkzeug> key=@_mcp/datei.md
```

Objekte und Listen als JSON-Datei unter `_mcp` per `--args "$(cat datei.json)"`:

```
mcporter call klingai.<werkzeug> --args "$(cat _mcp/datei.json)"
```

`--args @datei.json` funktioniert nicht.

Der Aufruf gibt JSON aus. Nur das JSON-Objekt lesen; eine libuv-Meldung, die
danach auf Windows/Node folgen kann, ignorieren.

## Abhol-Muster

Aufträge laufen asynchron — die Job-ID aus der Annahme weiterreichen:

1. Die Annahme liefert die Job-ID.
2. `query_tasks` fragt den Zustand der Aufgabe ab.

`mcporter config get|list` ist nicht nötig.

## Kosten

Jeder Auftrag kostet. Kein Preis-Werkzeug vorhanden — vor dem Absenden Guthaben
prüfen, keine Probe-Aufträge ohne Hans-Auftrag.

## Fehlerfall

Scheitert der Aufruf, die Meldung an Hans geben — kein stiller Rückgriff auf
einen anderen Weg.
