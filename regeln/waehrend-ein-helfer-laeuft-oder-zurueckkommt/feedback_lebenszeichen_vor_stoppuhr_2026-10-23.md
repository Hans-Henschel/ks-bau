---
name: lebenszeichen-vor-stoppuhr
description: "[P0-Detail] Läufe mit Lebenszeichen enden über die Lebenszeichen-Erkennung, nicht über eine Stoppuhr; eine Stoppuhr braucht einen belegten Schaden, ein offen als ⚠ BAUCH genanntes Limit genügt nicht."
type: feedback
lagen:
  - Während ein Helfer läuft oder zurückkommt
bindung: P0
maschinell geprüft: ""
---

# Lebenszeichen vor Stoppuhr

Wozu: Ein Lauf mit Lebenszeichen endet über die Lebenszeichen-Erkennung oder von selbst, nicht über eine feste Uhr; die belegten Ausnahmen stehen in Punkt 2 und 3, Hans' „Halt“ bleibt der Ausweg (Punkt 6). **Kern-Zeile:** „Keine stillen Limits" (Halbsatz); diese Datei trägt die Einzelheiten.

1. Für **Läufe mit erkennbarem Lebenszeichen** ist die Lebenszeichen-Erkennung der Standard. Gemeint sind Modell-, Agenten- und CLI-Läufe über `scripts/cli_adapter.py`, `scripts/build.py` und `scripts/gegencheck.py`, auch deren Wiederholungs-Schleifen. Der Lauf endet über die Riegel in `scripts/adapter_puls.py` oder von selbst.
2. Eine **feste Wanduhr-Grenze** ist dort nur zulässig mit einem **benannten Schaden, den die Riegel nachweislich nicht fangen** (Beleg: Fundstelle oder Lauf). Ohne diesen Beleg ist sie ein Pflaster. „⚠ BAUCH, offen ausgewiesen" ist kein Beleg.
3. **Bleibt erlaubt:** (a) kurze technische Aufrufe an Systemgrenzen — git, HTTP-Health, Dateischloss, Hilfs-Subprozess, Sperr-Wartefrist; (b) das Zeitlimit eines Wegwerf-Praxistests nach `WFB-PLAN-01` Regel 1 — dort heißt „Limit erreicht" Schluss ohne Verlängerung; ein Produkt-Lauf wird so nicht abgebrochen.
4. Eine **fremde Werkzeug-Eigenfrist ausdrücklich auf „aus" zu setzen** ist keine Stoppuhr, sondern Teil der Regel.
5. **Die Riegel-Werte selbst** sind an fehlende Lebenszeichen gekoppelt, nicht an die Gesamtdauer; sie unterliegen weiter „Keine stillen Limits". Ein Fehlgriff wird zentral in `scripts/adapter_puls.py` verbessert, nicht im einzelnen Plan durch eine Stoppuhr ersetzt.
6. **Restrisiko:** Einen Lauf, der dauernd Ausgabe erzeugt, aber nie endet, fängt kein Riegel; er bleibt sichtbar (Puls `arbeitet`). Hans' „Halt" bleibt der Ausweg.
