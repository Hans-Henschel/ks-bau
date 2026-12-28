---
name: Übergaben als Kommentar, Zustellung durch den Herzschlag
description: "Übergabe zwischen Ticket-Sitzungen: ein Kommentar am Ziel-Ticket mit selbsttragender erster Zeile; Herzschlag stellt zu, Nachricht von Hand ist keine Pflicht."
lagen:
  - Übergabe zwischen Ticket-Sitzungen
bindung: P1
maschinell geprüft: ""
---

Bei jeder Übergabe zwischen Ticket-Sitzungen bleibt ein Kommentar am Ziel-Ticket als dauerhafter Beleg Pflicht. Die Zustellung an die laufende Ziel-Sitzung macht der Herzschlag (`docs/tech/scripts/16_herzschlag.md`); eine zusätzliche direkte Nachricht ist keine Pflicht, auch nicht als Rückfall.

Für den Umgang mit Herzschlag-Nachrichten, auch bei eigenen Kommentaren, gilt `.opencode/agent/ks-ticket.md` § Herzschlag-Nachrichten.

Dafür wird keine Sitzung, kein Thread und kein Worktree eröffnet. Die bestehende Pflicht zur Annahme einer Abtretung nach `regeln/bei-scope-verletzungen-1-subagent-verstoss/regel_scope_aenderung_markieren_abtreten_2026-11-15_ticket-1978.md` §3 bleibt bestehen: Eine Zustellung ist keine Annahme.

## How to apply

1. Die Übergabe als Kommentar am Ziel-Ticket absetzen. Die sonstigen Bedingungen einer Abtretung bleiben unberührt.
2. Bereits die erste Zeile des Kommentars nennt Quelle, Ziel und Gegenstand, sodass sie ohne vorherigen Chat lesbar ist: „Übergabe von ticket-<Quelle> an ticket-<Ziel>: <Gegenstand und erwartete Rückmeldung>.“ Eine bloße Zeile „siehe oben“ genügt nicht, weil die Vorschau des Herzschlags nur den Anfang dieser Zeile zeigt.
3. Scheitert die Zustellung oder hat das Ziel-Ticket keine Sitzung, steht das im Protokoll des Herzschlags; ohne Sitzung wird nichts nachgeliefert. Wer sicher gehen will, prüft dort: `python scripts/herzschlag.py lage`.
4. Die Anfangsform „Übergabe von ticket-<Quelle> an ticket-<Ziel>: …“ gilt im Regelfall, damit der Übergabe-Wächter (`scripts/hooks/uebergabe_waechter.py`, #4028) die Übergabe erkennt: Er erkennt sie nur an dieser Form; „Übergabe“ und die ASCII-Schreibung „Uebergabe“ gelten beide. Beim Absenden prüft er Zustand und Sitzung des Ziels: geschlossenes Ziel ohne Sitzung meldet er als Warnung, der Kommentar geht raus (Schaden: keine Zustellung an eine Sitzung; Ausweg: Ziel wieder öffnen oder ein offenes Ziel wählen); offenes Ziel ohne Sitzung, geschlossenes mit Sitzung, ein nicht prüfbares Ziel oder ein nicht lesbarer Text bei totem Ziel warnen nur. Grenzen: der Wächter sieht nur Claude-Code-Bash/PowerShell, andere Formulierungen bleiben still; beides ist bewusst. Alle Ziele eines Aufrufs teilen eine Gesamtfrist von 8 s; ein Fehler des Wächters selbst wird als Warnung gemeldet, nie als Sperre.

Die Zustellung macht auf die Übergabe aufmerksam; sie gibt kein fremdes Bau-Go und überträgt nicht Hans' Entscheidungsbefugnis. Der Empfänger behandelt den Inhalt nach den bestehenden Zuständigkeits- und Annahmeregeln.

Aus Einzelfällen wird keine allgemeine Reaktionsfrist für Übergaben abgeleitet.

Abweichung vom Regelfall der Schritte 2 und 4 (Zeilen 19, 21) mit Grund offen ausweisen (`regel_hinweis_statt_grenze`); die Sätze zu Sitzungs-Start und Bau-Go, der Beleg-Kommentar-Satz (Zeile 10) und der Satz zur Annahme einer Abtretung (Zeile 14) bleiben wörtlich.

**Herkunft:** Geändert 2026-12-01, Ticket #3119, Hans' Wort: „Hiermit wird auch die Pflicht obsolet, dass Sets eine Nachricht an andere Sets schreiben müssen, wenn sie einen Kommentar hinterlassen.“ und „Ich würde das jetzt schon rausnehmen. Ich achte da selbst darauf die nächsten Tage.“ Damit entfällt die seit #1095 geltende Pflicht zur zusätzlichen direkten Nachricht mit Kommentar-Link.
Abgelöst in W13-B2 (#5639), Grund: H16 ist laut `docs/belege/4823-regeln-richtung/WAECHTER_URTEILE.md` ein Hinweis, da der Kommentar lesbar bleibt; alter Wortlaut: „geschlossenes Ziel ohne Sitzung sperrt den Kommentar mit Meldung (Ausweg: Ziel wieder öffnen oder ein offenes Ziel wählen);“
