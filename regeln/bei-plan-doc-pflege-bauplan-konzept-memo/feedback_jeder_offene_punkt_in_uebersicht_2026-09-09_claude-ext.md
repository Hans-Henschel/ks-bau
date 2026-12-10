---
name: feedback_jeder_offene_punkt_in_uebersicht
description: "Jeder offene Punkt steht im Plan: Hauptplan grob je Welle einschließlich Park/kann, Etappen im Wellen-Bauplan, offene Entscheidungen kurz nummeriert unter Bei Dir ohne feste Zeilenzahl; bei eigenem Wellenplan im Hauptplan nur Anzahl+Link."
lagen:
  - Bei Plan-Doc-Pflege (Bauplan, Konzept, Memo)
bindung: P2
maschinell geprüft: ""
---

Wenn ein Bauplan-Abschnitt (Ebene B) oder der Issue-Stand einen belegten offenen Folge-Punkt nennt, MUSS er im Plan sichtbar sein: im Hauptplan grob als Welle mit einer Zeile, auch für Park und `kann`, oder als offene Entscheidung unter „Bei Dir". Nicht jedes Detail bekommt eine Tabellenzeile. Bei eigenem Wellen-Bauplan stehen die offenen Punkte und Etappen mit eigener `notwendigkeit` dort. Eine Hauptplan-Zeile ist dann keine Pflicht, unabhängig davon, ob der Hauptplan eingefroren ist; eine vorhandene Zeile mit Link ist zulässig, höchstens eine je Wellen-Plan. Der Rück-Link im Wellen-Plan bleibt Pflicht. Keine Entscheid-Zeilen, keine Unter-Unter-Pläne.

**How to apply:** Bei jedem Welle-Abschluss und Bauplan-Nachzug die Wellen einschließlich Park/`kann` in **derselben** chronologischen Hans-Tabelle führen. Jede offene Entscheidung steht als kurze nummerierte Zeile unter „Bei Dir", ohne feste Zeilenzahl; Entschiedenes geht nach unten oder in einen ADR oder PR-Text. Hat die Welle einen eigenen Wellen-Bauplan, stehen dort ihre Etappen und ihr Bei-Dir-Feld; eine Hauptplan-Zeile ist unabhängig vom Einfrieren des Hauptplans optional, höchstens eine je Wellen-Plan und mit Link. Der Rück-Link im Wellen-Plan bleibt Pflicht; wird im Hauptplan unter „Bei Dir" darauf verwiesen, dort nur Anzahl offener Entscheidungen+Link, keine Detail-Doppelung (`regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md` §Plan-Form). Zuständigkeit folgt dem offenen Ticket. Ein bloßer Vorschlag ist kein Go; maßgeblich bleibt der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"). Marker (Wortlaut der Legende nach `regel_plan_doc_ablage_namen_schichten…`, kanonische Schicht-1-Tabelle): 🔶 wartet auf Dich, ⭕ Lauf beendet, Ziel nicht erreicht. Grund: Ein offener Punkt, der nur im Chat oder Issue steht, geht verloren; der Kern lässt geparkte Punkte nur mit Artefakt gelten, „nie nur im Chat“ (`AGENTS.md:48`).

**Reihenfolge:** Offene Punkte stehen nicht irgendwo in der Zelle/Zeile, sondern **immer am Ende** — sowohl innerhalb einer Zellen-Beschreibung (Erledigtes zuerst, offener Rest als letzter Satz/Klausel) als auch als Zeilen-Reihenfolge in der Tabelle selbst. Die Reihenfolge ist **chronologisch nach dem, was als nächstes ansteht** (nicht alphabetisch, nicht nach Entstehungsdatum des Punktes).

**Herkunft (Entscheidung mit Begründung, 2026-07-23):**
Reihenfolge-Ergänzung (Hans 2026-07-23, Set-B W-Ref-Whitelist-Nachtrag).
Vorher-Wortlaut des überholten Wegs (W6-E2 2026-11-30; der Fahrplan liegt seit #1289 im Archiv, den Verlauf tragen Git und PR-Text, den Status das Issue): „Wenn ein Bauplan-Abschnitt (Ebene B) oder ein PROT einen belegten offenen Folge-Punkt nennt“
Alter Wortlaut (W6-E3b 2026-11-30, Besitz-Etikett gehört nicht in den Regeltext): „Zuständigkeit folgt dem offenen Ticket, nicht einem Set-D-Owner.“
Beschriftung im Regelteil (W7-E2 2026-12-01, Ausnahme (a)): „**Reihenfolge-Ergänzung:**“ (Absatz zur Reihenfolge offener Punkte); Verweis „§Bauplan-Form“ auf `regel_plan_doc_ablage_namen_schichten` zeigte auf eine Überschrift, die es dort nicht gibt (Abschnitt heißt „Plan-Form — der Vertrag“), Ausnahme (c).
Abgelöst am 2026-12-02 (W8), Grund: Eine Akte entsteht nicht mehr (`regel_plan_doc_ablage_namen_schichten…:55`), Entschiedenes steht nach der Plan-Regel „unten bei den Entscheiden oder in einem ADR oder PR-Text“ (`:73`); alter Wortlaut: „Jede offene Entscheidung steht als kurze nummerierte Zeile unter „Bei Dir", ohne feste Zeilenzahl; Entschiedenes geht nach unten oder in die Akte.“
Abgelöst am 2026-12-02 (W8), Grund: Die Legende der Plan-Regel lautet „🔶 wartet auf Dich · ⭕ Lauf beendet, Ziel nicht erreicht“ (`regel_plan_doc_ablage…:85`); die Docwacht prüft die Legende (R3, `:57`), abweichende Marker-Texte führen beim Abschreiben zu einem Befund; alter Wortlaut: „Marker: 🔶 wartet auf Hans, ⭕ Lauf beendet ohne Ziel.“
