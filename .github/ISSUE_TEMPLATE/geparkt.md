---
name: Geparkt (Wiedervorlage)
about: Etwas bewusst Zurückgestelltes festhalten, mit Auslöser und Review-Datum (SYS-SCHLANK-01)
title: ""
labels: "geparkt"
---

<!-- Geparkt ≠ Baupflicht. Alle fünf Abschnitte sind Pflicht; `python scripts/park_wiedervorlage.py`
     liest sie und meldet das Ticket als fällig, sobald das Review-Datum erreicht ist.
     Die Überschriften nicht umbenennen.
     Wert-Marke setzen: Wurzel `dringlichkeit:d1|d2|d3`, Unter-Ticket `notwendigkeit:muss|soll|kann`
     (regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md). -->

## Grund
<!-- Warum wird es zurückgestellt? -->

## Nutzen
<!-- Was bringt es, wenn es später doch gebaut wird? -->

## Risiko-wenn-nicht
<!-- Was passiert, wenn es nie gebaut wird? -->

## Auslöser
<!-- Woran erkennt man, dass es wieder dran ist? Befehl, Fundstelle, Ticket oder Quelle; ist das nicht erkennbar, steht hier offen „Messweg fehlt“ plus das benötigte Bauteil; „Hans entscheidet am Review-Tag“ ist erlaubt. (Freitext, wird mit ausgegeben.) -->

## Review-Datum
<!-- Genau ein Datum der Form JJJJ-MM-TT. Ab diesem Tag meldet das Werkzeug "fällig".
     Der Abstand kommt aus dem Tempo-Werkzeug, nicht aus dem Gefühl: `python scripts/tempo_ableitung.py datum --von <heutiges Datum>`
     schlägt das Datum vor, `python scripts/tempo_ableitung.py pruefen --datum <Datum>` prüft ein genanntes Datum. -->
