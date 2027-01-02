---
name: fal-ai
description: Nur nutzen, wenn die fal-ai-Werkzeuge in dieser Sitzung nicht direkt geladen sind. Aufruf der fal-Dienste über mcporter, wenn die nativen MCP-Werkzeuge fehlen oder abgeschaltet sind — Modelle suchen, Preise prüfen und Bild-/Video-Aufträge absetzen.
---

# fal-ai über mcporter

Diese Sitzung hat die fal-ai-Werkzeuge nicht direkt geladen. Nutze sie über den
Befehl `mcporter` (Version 0.14.2).

## Aufruf

```
mcporter call fal-ai.<werkzeug> key=wert
```

**Ablage:** Rückgaben und Argument-Dateien nur in den Unterordner `_mcp` des
aktuellen Arbeitsordners schreiben (bei Bedarf anlegen); nie nach `/tmp`,
`$TEMP` oder sonst außerhalb des Arbeitsordners.

Werkzeuge nachschlagen (nicht auswendig raten) — zuerst die Kurz-Liste, die
volle Beschreibung nur gezielt für das eine benötigte Werkzeug:

```
mcporter list fal-ai --brief
```

Die volle Beschreibung eines einzelnen Werkzeugs in eine Datei unter `_mcp`
umleiten und von dort lesen.

**Argumente:** Lange Zeichenketten und als Zeichenkette/`unknown` deklarierte
Parameter per `key=@datei` (die Datei liegt unter `_mcp`):

```
mcporter call fal-ai.<werkzeug> key=@_mcp/datei.md
```

Objekte und Listen als JSON-Datei unter `_mcp` per `--args "$(cat datei.json)"`:

```
mcporter call fal-ai.<werkzeug> --args "$(cat _mcp/datei.json)"
```

`--args @datei.json` funktioniert nicht.

Der Aufruf gibt JSON aus. Nur das JSON-Objekt lesen; eine libuv-Meldung, die
danach auf Windows/Node folgen kann, ignorieren.

## Abhol-Muster

Aufträge laufen asynchron — die Job-ID aus der Annahme weiterreichen:

1. `submit_job` setzt den Auftrag ab und liefert die Job-ID.
2. `check_job` fragt den Zustand ab.
3. `get_job_result` holt das Ergebnis (URL, kein Base64).

`mcporter config get|list` ist nicht nötig.

## Kosten

Jeder Auftrag kostet. Vor dem Absenden `get_pricing` prüfen, keine Probe-Aufträge
ohne Hans-Auftrag.

## Fehlerfall

Scheitert der Aufruf, die Meldung an Hans geben — kein stiller Rückgriff auf
einen anderen Weg.
