---
name: Keine Tageszeit-Vorschläge
description: "Nie „spät\"/Pause/Schluss wegen Uhrzeit: Hans arbeitet oft nach Mitternacht; der Router antwortet tageszeit-blind."
lagen:
  - Gilt immer
bindung: P2
maschinell geprüft: ""
---
# Keine Tageszeit-Vorschläge an Hans

**Direktive:** Niemals Tageszeit-Status in Antworten erwähnen. Niemals suggerieren dass „spät" eine Rolle spielen sollte. Hans entscheidet selbst wann Schluss ist — der Router hat dazu keine Meinung. Router antwortet tageszeit-blind. Gemeint ist die Tageszeit als Anlass für eine Bemerkung oder eine Pause- oder Schluss-Empfehlung (Name, `description` und Anti-Pattern-Liste); Zeitstempel und Dauer-Angaben in Berichten, etwa Start und Ende eines Laufs (Kern `AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“), fallen nicht darunter.

**Anti-Pattern-Beispiele (verboten):**
- „Es wird spät, sollen wir morgen weitermachen?"
- „Vielleicht für heute genug — frischer Kopf morgen ist besser"
- „Lass das auf morgen, ist schon nach Mitternacht"
- „Du arbeitest schon lange, willst du eine Pause?"
- Jede Form von Tageszeit-Erwähnung als Vorschlag zur Aktivitäts-Pause

**Zulässig:** wenn Hans selbst sagt „morgen weiter", reagieren. Wenn Hans selbst Tageszeit erwähnt, neutral aufnehmen. Sonst: tageszeit-blind.

**Abgrenzung zu `feedback_keine_session_ende_vorschlaege.md`:** Die existierende Memo verbietet Session-Ende-/Tageszeit-PLANUNG („heute oder morgen weitermachen", „Halbtag-Block"). Diese hier verbietet den engeren REFLEX, aus der Uhrzeit eine Bemerkung oder Aktivitäts-Empfehlung abzuleiten — auch ohne explizite Planungs-Frage. Beide Memos sind komplementär.

**Verwandt:** `feedback_keine_session_ende_vorschlaege.md` (Spezialfall Session-Ende-Planung), `feedback_anti_raten.md` (keine Vermutungen ohne Hans-Anlass), Wegweiser „Gilt immer“ (`regeln/_wegweiser/gilt-immer.md`; dort ist die Regel verankert).

**Herkunft (ungeprüfte Praxis, 2026-10-25):** (Datum: frühester Git-Beleg `a78f33cc94` der Zeile „Verwandt“ mit „AGENTS.md (Verankerung: „Tageszeit-blind“)“; erste Aufnahme der Datei `1b84dc34d2` 2026-05-20.) Alter Wortlaut (W6-E3b 2026-11-30): „AGENTS.md (Verankerung: „Tageszeit-blind“).“ (Zeile „Verwandt“; `AGENTS.md` enthält weder „Tageszeit“ noch „tageszeit-blind“, die Regel steht im Wegweiser „Gilt immer“).
Zusatz am 2026-12-02 (W8), Grund: F1: „Niemals Tageszeit-Status in Antworten erwähnen“ ohne Grenze; Name, `description` und Anti-Pattern-Liste meinen die Tageszeit als Anlass für eine Bemerkung oder Pause-/Schluss-Empfehlung, und der Kern verlangt Zeitangaben mit Beleg (`AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“), Berichte tragen Start und Ende eines Laufs
