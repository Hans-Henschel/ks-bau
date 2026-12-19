---
name: "Ideen-Tickets unter #2618 — Ablage, Anleger, Sichtung, Entscheid"
description: "[P2] Ideen liegen als Unter-Tickets von #2618 mit Marke idee; wer sie anlegt, wie der Manager sie wöchentlich sichtet und wie sie zum Ticket oder verworfen werden."
metadata:
  type: regel
lagen:
  - Übergabe zwischen Ticket-Sitzungen
bindung: P2
maschinell geprüft: ""
---

# Ideen-Tickets unter #2618

Ideen liegen als Tickets unter dem Sammel-Ticket #2618 „Ideen“. Grund: Festgehalten wird in einem Park-Artefakt, nie nur im Chat (`AGENTS.md` §„Fund-Triage und Parken“). #2618 führt der Manager; es wird nie geschlossen.

## Ablage
- Jede Idee ist ein Unter-Ticket von #2618 mit den Marken `idee` und `notwendigkeit:kann` (Unter-Ticket-Marke nach `regel_ticket_start_auftrag_mini`; „kann“ heißt: verzichtbar, bis Hans entscheidet); Titel „<KENNUNG>-01: <ein Satz>“.
- Text: Herkunft (wer, wann, Anlass) · Kerninhalt in eigenen Worten · Ist-Stand, soweit bekannt.
- Vorher suchen, ob es die Idee schon gibt: `gh issue list --label idee --search …`.
- Ein halber Befund (ein konkretes Fehlerbild) ist keine Idee, er gehört in die Befund-Akte (`scripts/befunde.py`).

## Wer legt an
- Hans, der Manager und jede Ticket-Sitzung. Die Worker-Routinen legen nicht selbst an: Sie schlagen Hans Ideen in der lokalen Vorschlags-Liste vor (`python scripts/worker_tafel.py ideen`); legt Hans einen Vorschlag an (`idee-annehmen <nr>`), entsteht das Ideen-Ticket nach der Form dieser Regel (Marken, Titel-Kennung, Unter-Ticket von #2618). Abgelehnte Vorschläge werden nicht erneut vorgeschlagen, solange die lokale Ablage besteht.
- Für Ticket-Sitzungen ist das die einzige Ausnahme vom Verbot, andere Tickets zu öffnen: erlaubt ist nur ein Ideen-Ticket unter #2618. Rest-Arbeit oder ein Zuschnitt des eigenen Tickets bleibt `ENTSCHEIDUNG:` an den Planer.

## Sichtung
- Der Manager sichtet wöchentlich, zusätzlich sobald 10 offene Ideen liegen (⚠ BAUCH: Wert geschätzt, gleicher Messweg wie der Takt) (`gh issue list --label idee --state open`).
- Er legt Hans je Idee einen Vorschlag vor: Ticket · verwerfen · bleibt (mit Grund). Hans entscheidet.
- Sortieren heißt: Jede Idee bekommt eines der drei Fächer Ticket · verwerfen · bleibt; bei „Ticket“ schlägt der Manager zusätzlich Dringlichkeit und, falls passend, die Initiative vor, unter die es gehört.
- ⚠ BAUCH: Der Wochen-Takt ist geschätzt, nicht gemessen. Nach vier Wochen prüft der Manager ihn an der Zahl offener Ideen und dem Alter der ältesten je Sichtung.

## Ticket oder verwerfen
- Auf Hans' Wort wird dasselbe Ticket umgewidmet: Marke `idee` weg, Bindung an #2618 gelöst, Ziel ergänzt, bei Bedarf unter eine Initiative gehängt. Kein zweites Ticket, die Herkunft bleibt sichtbar. Die Marke wechselt mit der Ebene: als Wurzel-Ticket `dringlichkeit:*`, unter einer Initiative `notwendigkeit:*` aus deren Plan.
- Verworfen wird durch Schließen als „nicht geplant“ mit einer Grund-Zeile. Hans entscheidet; das Schließen führt der Delegator (hier der Manager) aus (Kern Halt (8), `AGENTS.md` §„Halte-Liste“).
- Übersteht eine Idee drei Sichtungen ohne Entscheid, schlägt der Manager das Verwerfen vor.
- Jede Sichtung hält der Manager als Notiz (Zahl der Ideen, Dauer, älteste Idee, Dubletten und Form-Fehler) als Kommentar am #2618 fest; das ist der Messweg des Takts.

## Bindung
- P2, weil die Sichtung eine Standard-Erwartung ist und kein Prozess-Gate; ein Verstoß blockiert keinen Bau, er lässt Ideen liegen.

## Notion
- Die Notion-Ideenbox wird nicht mehr beschrieben; nichts wird gelöscht. Historische Papiere, die sie nennen, bleiben unverändert.

**Herkunft (Entscheidung mit Begründung, 2026-11-19):**
Erster Regelsatz, alter Wortlaut: Hans' Wort 2026-11-19: Statt der Notion-Ideenbox liegen Ideen als Tickets unter dem Sammel-Ticket #2618 „Ideen“.

Alter Wortlaut (W6-E3b 2026-11-30): Der Regelteil begann mit „Statt der Notion-Ideenbox liegen Ideen als Tickets unter dem Sammel-Ticket #2618 …“; die Notion-Ideenbox steht weiter im Abschnitt „Notion“.
Zusatz am 2026-12-02 (W8), Grund: F4: „Verworfen wird durch Schließen“ nannte keinen Täter; das Schließen eines Tickets ist Sache des Delegators (Kern Halt (8), `AGENTS.md` §„Halte-Liste“), den Entscheid trifft Hans (Abschnitt „Sichtung“: „Hans entscheidet“)
