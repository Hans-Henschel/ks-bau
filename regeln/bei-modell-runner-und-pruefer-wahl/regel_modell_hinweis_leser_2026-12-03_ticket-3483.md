---
name: "Modell-Hinweise: wer sie ansieht und was daraus folgt"
description: "[P2] Hinweis-Zeilen des Modell-Berichts sind Beobachtungen (Fund-Triage C): der Router nennt sie in der Bilanz, nichts wird umgeordnet oder ausgeschlossen."
metadata:
  type: regel
lagen:
  - Bei Modell-, Runner- und Prüfer-Wahl
bindung: P2
maschinell geprüft: ""
---

# Modell-Hinweise: wer sie ansieht und was daraus folgt

## Geltung

Diese Regel gilt für jede Zeile `HINWEIS (Modell-Bericht, nur Anzeige, Reihenfolge unverändert) …`,
die `scripts/gegencheck.py` oder `scripts/eskalation.py` ausgibt, und für jeden Eintrag der
Cockpit-Kachel „Modell-Hinweise“.

## Wer sichtet

Der Router der Sitzung, die die Zeile sieht, nennt sie wörtlich in der Zeile „Modelle je Rolle“
der Welle-Bilanz (`regel_welle_bilanz_stopp_inhalt`). Hans sieht die Hinweise fortlaufend im Cockpit.

## Was folgt

Ein Hinweis ist eine Beobachtung (Fund-Triage **C** nach `AGENTS.md`) und wird nicht gleich zur
Aufgabe. **B** (Folgepunkt) wird er nur, wenn jemand belegt, dass er eine Entscheidung ändern würde,
zum Beispiel wenn derselbe Hinweis in der Bilanz mehrerer Wellen auftaucht; der Beleg ist der
Wortlaut mit `stand`. Geparkt wird nur mit Grund, Nutzen, Risiko, Trigger und Review-Datum in einem
Park-Artefakt.

## Nie

Kein Modell wird wegen eines Hinweises umgeordnet, ausgeschlossen oder bevorzugt; die Reihenfolge
entsteht allein aus `pruefer_rotation.sortiere`. Auch kein Rückschluss „Modell schlecht“: die Zeile
nennt selbst die Auswahl-Verzerrung und „kein Urteil“.

## Abgrenzung

Nachbarregeln im selben Ordner sind `feedback_pruefer_familie_router_egal_2026-10-02.md` und
`feedback_modell_mix.md`. Diese Regel ändert nichts an Runner- oder Prüfer-Wahl, sie ordnet nur das
Lesen der Hinweise. E6 (Bewertung jedes Zwischenschritts, geparkt, Teilplan W-DAUERBEWERTUNG
Zeile 508) und E7 (Eichung, bei Hans, Zeile 186) bleiben unberührt.

## Graph und Mechanik

Graph: nein, Anzeige steuert keine Kante.

Mechanik: täglicher Workflow-Lauf auf dem Runner und Cockpit-Kachel.

## Herkunft

Entwurf, Ticket #3483, 2026-12-03; Änderung an Regeln: Halt 4 steht auf aus, die Sitzung schreibt
die Protokoll-Zeile.
