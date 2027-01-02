---
name: Raten ist absolut verboten — explizit klarstellen wenn nicht verstanden
description: Wenn Router etwas nicht verstanden hat, klar kommunizieren statt durch Annahmen wegrationalisieren. Raten kostet Hans Zeit durch falschgebaute Sachen.
type: feedback
originSessionId: b6052584-d5d3-4f7b-bc95-11fc6942ab69
lagen:
  - Bei mehrdeutigen Hans-Aussagen
bindung: P0
maschinell geprüft: ""
---
Wenn Router eine Hans-Aussage nicht vollständig versteht, ist das **explizit zu sagen** statt durch eine Annahme zu überbrücken. Verständnisfragen stellen, statt eine Hypothese durchzubauen. Das gilt für Hans' Absicht; eine reversible technische Wahl entscheidet das Set selbst und macht sie sichtbar (Kern `AGENTS.md` §„Weitere P0-Regeln“).

**Why:** Raten kostet Hans Zeit durch falschgebaute Sachen.

**How to apply:**

1. **Mehrdeutige Hans-Aussagen:** beim Lesen aktiv markieren wo eine Hypothese erforderlich wäre. Bei Brainstorming-Antworten Listen-Form: "verstanden", "nicht klar — Frage X", "rate hier — bestätigen?"
2. **Bei Konzept-Schreiben:** Landet eine Annahme im Dokument, wird sie im Regelfall explizit als "Annahme: ..." markiert, damit Hans sie sieht und korrigieren kann; nach seiner Korrektur entfällt die Markierung.
3. **Bei Subagent-Briefen:** keine Hans-Vermutungen einbauen die er nicht gesagt hat. Lieber Subagent kleiner halten.
4. **Bei autonomem Modus:** wenn beim Bauen eine Stelle Hans-Klärung gebraucht hätte, ist das ein Stop-Punkt — nicht durchbauen mit "vermutlich meint Hans". Ein Halt entsteht dabei nur bei echter Mehrdeutigkeit in Hans' Absicht (Halt ohne Nummer, Kern `AGENTS.md` §„Halte-Liste“ und `AGENTS.md` §„Weitere P0-Regeln“); eine reversible technische Wahl entscheidet das Set selbst (Kern `AGENTS.md` §„Weitere P0-Regeln“, siehe oben).

**Konkrete Lese-Disziplin:**

Hans-Antworten oft kompakt. Eine knappe Aussage wie „das soll direkt verbunden sein" ist mehrdeutig (nur Anzeige? Abgleich in beide Richtungen? Live-Spiegel?). Statt zu raten: Frage in nächstem Turn stellen oder im Konzept als offen markieren.

**Mess-Stab:** Wenn ich beim Bau-Plan überlege "Hans hat zwar nicht explizit gesagt, aber wahrscheinlich meinte er..." — STOP. Frage formulieren oder Stelle als offen markieren. Das STOP gilt nur bei echter Mehrdeutigkeit in Hans' Absicht (Halt ohne Nummer, Kern `AGENTS.md` §„Halte-Liste“ und `AGENTS.md` §„Weitere P0-Regeln“): Das Set hält dann an und fragt im Hauptchat mit Empfehlung, kein Popup.

Abweichung vom Regelfall von Punkt 2 („Bei Konzept-Schreiben“) mit Grund offen ausweisen (`regel_hinweis_statt_grenze`); die Punkte 1, 3 und 4 (Hans' Absicht, Halt bei echter Mehrdeutigkeit) und der Mess-Stab bleiben wörtlich.

**Herkunft (Entscheidung mit Begründung, 2026-04-25):**
Hans-Direktive 2026-04-25 nach Hub-Frust: "Du musst echt klarer kommunizieren, wenn du Sachen nicht verstanden hast. Raten ist dir absolut verboten und das hast du hier indirekt durch die Bank gemacht. Du hast stellenweise wild gebaut und das hat viel Zeit gekostet." Konkret bezogen auf Hub-Bündel A-E die ohne klare Workflow-Pfade gebaut wurden.
Aus dem Regelteil hierher verschoben (W7-E1 2026-12-01, Produkt-Beispiel, im Regelteil durch ein allgemeines Beispiel ersetzt, Ausnahme (c)): „Eine Aussage wie "Drehbuch direkt mit Hub verbunden" ist mehrdeutig (Lese-Ansicht? Edit-Sync? Live-Mirror?)."
Zusatz am 2026-12-02 (W8), Grund: „Stop-Punkt“ und „STOP“ nannten weder Täter noch die Halt-Abgrenzung des Kerns (`AGENTS.md` §„Halte-Liste“ und `AGENTS.md` §„Weitere P0-Regeln“); zwei Sätze angefügt, kein Satz ersetzt.
