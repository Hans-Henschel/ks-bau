---
name: magnific
description: Nur nutzen, wenn die Magnific-Werkzeuge in dieser Sitzung nicht direkt geladen sind. Aufruf der Magnific-Dienste über mcporter auf dem Konto aus dem Job-Blatt, wenn die nativen MCP-Werkzeuge fehlen oder abgeschaltet sind — Modelle suchen, Kosten simulieren und Aufträge absetzen.
---

# Magnific über mcporter

Diese Sitzung hat die Magnific-Werkzeuge nicht direkt geladen. Nutze sie über
den Befehl `mcporter` (Version 0.14.2).

## Dienst = Konto aus dem Job-Blatt

Der Dienstname ist der Wert des Job-Blatt-Felds `Magnific-Anbindung`:
`magnific-job` (Job-Konto) oder `magnific-hans` (Privatkonto). Einen Dienst
`magnific` gibt es nicht mehr.

**Stop:** Fehlt das Feld, ist es leer oder steht dort ein anderer Wert →
anhalten und Hans fragen. Kein Ausweichen auf den anderen Dienst.

## Aufruf

```
mcporter call <dienst>.<werkzeug> key=wert
```

**Ablage:** Rückgaben und Argument-Dateien nur in den Unterordner `_mcp` des
aktuellen Arbeitsordners schreiben (bei Bedarf anlegen); nie nach `/tmp`,
`$TEMP` oder sonst außerhalb des Arbeitsordners.

Werkzeuge nachschlagen (nicht auswendig raten) — zuerst die Kurz-Liste, die
volle Beschreibung nur gezielt für das eine benötigte Werkzeug in eine Datei
unter `_mcp` umleiten und von dort lesen:

```
mcporter list <dienst> --brief
```

**Konto-Beleg:** `mcporter list <name>` korrigiert einen unbekannten Namen still
auf einen ähnlichen — eine Liste belegt also nicht, dass der Dienst existiert.
Als Beleg gilt nur ein `call`, z. B. `mcporter call <dienst>.account_profile`.

**Argumente:** Lange Zeichenketten und als Zeichenkette/`unknown` deklarierte
Parameter per `key=@datei` (die Datei liegt unter `_mcp`):

```
mcporter call <dienst>.<werkzeug> key=@_mcp/datei.md
```

Objekte und Listen als JSON-Datei unter `_mcp` per `--args "$(cat datei.json)"`:

```
mcporter call <dienst>.<werkzeug> --args "$(cat _mcp/datei.json)"
```

`--args @datei.json` funktioniert nicht.

Der Aufruf gibt JSON aus. Nur das JSON-Objekt lesen; eine libuv-Meldung, die
danach auf Windows/Node folgen kann, ignorieren.

## Abhol-Muster

Aufträge laufen asynchron — die Job-ID aus der Annahme weiterreichen:

1. Die Annahme liefert die Job-ID.
2. `creation_status` fragt den Zustand ab.
3. `creations_wait` wartet höchstens **25 s** je Aufruf — bei „noch nicht
   fertig" wiederholen bis fertig, nicht still abbrechen.

`mcporter config …` ist nicht nötig und bleibt ungenutzt.

## Kosten

Jeder Auftrag kostet. Vor dem Absenden `simulate_cost` prüfen, keine
Probe-Aufträge ohne Hans-Auftrag.

## Fehlerfall

Scheitert der Aufruf, die Meldung an Hans geben — kein stiller Rückgriff auf
einen anderen Weg oder ein anderes Konto.
