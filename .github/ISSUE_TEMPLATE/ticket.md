---
name: Ticket (Sitzung)
about: Arbeitsauftrag für eine Ticket-Sitzung (SYS-SCHLANK-01)
title: ""
labels: ""
---

## Ziel
<!-- Was soll am Ende anders sein? Zwei Sätze, ohne Fachjargon. -->

## Stand
<!-- Wird von der Sitzung als Kommentar nachgetragen (kein PROT). Form: regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md, Absatz „Ticket nicht geschafft“. Anfangs: "nichts begonnen". -->

## Wartet auf Hans
<!-- Leer lassen, solange nichts offen ist. Ist etwas offen: Frage im Wortlaut + Empfehlung,
     Label `wartet-auf-hans` setzen und den Grund angeben: Label `grund:<wert>` mit
     wert = sperre | konflikt | landung | ziel | aktivierung (oder als Kommentar).
     Ticket-Text: Abschnitt nur als Lesequelle; HTML-Kommentare wie dieser zählen nicht.
     Stand-Zeile im Kommentar: Wartet auf Hans: <Inhalt>; jüngste Kommentar-Zeile vor Ticket-Text.
     Grund-Zeile im Kommentar: Wartet auf Hans: [<kennung>] <Inhalt>; Kennung aus [A-Za-z0-9_.:-], mindestens ein Zeichen.
     Graph-Grund-Zeile: Wartet auf Hans: [halt-<Stempel>] …; alte Graph-Abbruch <Stempel>: … bleiben als halt-<Stempel> lesbar.
     Erledigung: Erledigt: <kennung>[, <kennung> ...]; Wieder offen: Wieder offen: <kennung>[, <kennung> ...].
     Erledigt: und Wieder offen: schreibt die Sitzung als eigene Zeilen in eine Stand-Notiz (Kommentar mit Kopf ## Stand und Wartet auf Hans:); gelesen werden sie in jedem Kommentar.
     Alt-Erledigung: Wartet auf Hans: Nichts erledigt nur die Stand-Zeile, nie benannte Gründe; je Kennung gilt die jüngste Status-Zeile. -->

<!--
Labels (einmalig angelegt, von Werkzeug/Sitzung gesetzt):
- wartet-auf-hans   Sitzung hält an und braucht Hans; immer mit grund:<wert>.
- grund:<wert>      Warum gehalten wird: sperre | konflikt | landung | ziel | aktivierung.
- weg:schlank / weg:alt   PR-Marke: aus welchem Weg des Sets die PR stammt (Messquelle).
- dringlichkeit:d1|d2|d3   Wurzel-Ticket: Dringlichkeit (Skala: regel_ticket_start_auftrag_mini, „Dringlichkeit“).
- notwendigkeit:muss|soll|kann   Unter-Ticket: Wert aus dem Plan des Eltern-Tickets. Regel: regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md.
- rebase:<n>        Wie oft der Zweig vor dem Landen neu aufgesetzt wurde (n = Wiederholungen
                    nach dem ersten Rebase; Messquelle für die Auswertung).
-->
