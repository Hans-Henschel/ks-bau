---
name: Eingefrorene Modell-Fallbacks entfernt
description: Gegencheck und Eskalation halten bei Registry-Ausfall fail-closed an, statt auf feste Modellnamen zurückzufallen.
metadata:
  type: feedback
lagen:
  - Bei Modell-, Runner- und Prüfer-Wahl
bindung: P2
maschinell geprüft: ""
---

# Eingefrorene Modell-Fallbacks entfernt

## Why

Eine eingefrorene Liste kann inzwischen gesperrte, verschwundene oder nicht mehr zugängliche Modelle nennen und damit einen Registry-Ausfall durch einen zweiten, schlechter belegten Zustand verdecken.

Die lebende Registry ist die Quelle der Modellfähigkeit und Erreichbarkeit; fällt sie aus, gibt es keinen erfundenen Ersatz (verwandt: [[feedback_cli_modell_liste_aus_registry_2026-09-09_claude-ext]], autoritative Quelle des Werkzeugs).

## How to apply

- Gegencheck: Registry genau einmal erneut abrufen. Scheitert auch der Retry, laut mit leerem Paar und Quelle `ausfall-registry` anhalten; keinen Modellnamen aus Code-Konstanten einsetzen.
- Eskalation: Bei leerer oder fehlerhafter Registry eine leere Kandidatenmenge liefern. Der bestehende Leere-Kandidaten-Pfad beendet den Lauf laut und fail-closed.
- Slot-bezogene Entscheidungen nach einem Prüflauf ausschließlich aus `pruef_report.findings` ableiten. Für einen Folgelauf beide tatsächlich gelaufenen Slots als Overrides festschreiben, damit Effort und Modellidentität zusammenbleiben.
- Fehlt der Report-Beleg, keinen Namen raten und keinen leeren Effort-Override als scheinbaren Erfolg ausgeben.

**Herkunft (ungeprüfte Praxis, 2026-09-19):**
(Datum aus dem Dateinamen; Datei am Folgetag aufgenommen, `git log --follow --diff-filter=A`: `67aa9eef09` 2026-09-20.) Umbau 2026-11-30: aus dem Regelteil hierher verschoben, erster Satz der Why-Zeile: „Die W5-Konvention aus SYS-PRUEFER-AUSWEICH-01, die feste Gegencheck-Paarliste nicht zu entfernen, ist aufgehoben.“
W7-E1 2026-12-01, aus dem Regelteil hierher verschoben (Ausnahme (c), Verweis auf ein archiviertes Ziel): „Das folgt der Regel [[feedback_modellkarte_einzige_faehigkeits_quelle_2026-09-11_claude-ext]]:“ (die Regel liegt unter `regeln/_archive/`).
