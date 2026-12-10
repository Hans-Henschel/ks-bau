---
name: Übergaben als Kommentar, Zustellung durch den Herzschlag
description: Eine Übergabe zwischen Ticket-Sitzungen ist ein Kommentar am Ziel-Ticket mit selbsttragender erster Zeile; die Zustellung an die laufende Ziel-Sitzung macht der Herzschlag, eine zusätzliche Nachricht von Hand ist keine Pflicht.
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
2. Bereits die erste Zeile des Kommentars nennt Quelle, Ziel und Gegenstand, sodass sie ohne vorherigen Chat lesbar ist: „Übergabe von ticket-<Quelle> an ticket-<Ziel>: <Gegenstand und erwartete Rückmeldung>.“ Keine bloße Zeile „siehe oben“. Die Vorschau des Herzschlags zeigt nur den Anfang dieser Zeile.
3. Scheitert die Zustellung oder hat das Ziel-Ticket keine Sitzung, steht das im Protokoll des Herzschlags; ohne Sitzung wird nichts nachgeliefert. Wer sicher gehen will, prüft dort: `python scripts/herzschlag.py lage`.

Die Zustellung macht auf die Übergabe aufmerksam; sie gibt kein fremdes Bau-Go und überträgt nicht Hans' Entscheidungsbefugnis. Der Empfänger behandelt den Inhalt nach den bestehenden Zuständigkeits- und Annahmeregeln.

Aus Einzelfällen wird keine allgemeine Reaktionsfrist für Übergaben abgeleitet.

**Herkunft:** Geändert 2026-12-01, Ticket #3119, Hans' Wort: „Hiermit wird auch die Pflicht obsolet, dass Sets eine Nachricht an andere Sets schreiben müssen, wenn sie einen Kommentar hinterlassen.“ und „Ich würde das jetzt schon rausnehmen. Ich achte da selbst darauf die nächsten Tage.“ Damit entfällt die seit #1095 geltende Pflicht zur zusätzlichen direkten Nachricht mit Kommentar-Link.
