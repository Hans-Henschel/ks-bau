---
name: Bugs gehören in Baupläne/Memos, nicht in Fahrplan
description: "Keine Bug-Liste im Fahrplan: Bugs in `BAUPLAN_<Initiative>.md` (zugeordnet) oder `MEMO_<Initiative>.md` (unzugeordnet); reine Code-Cleanups → eigenes Ticket."
lagen:
  - Bei Plan-Doc-Pflege (Bauplan, Konzept, Memo)
bindung: P2
maschinell geprüft: ""
---
# Bugs gehören in Baupläne und Memos, nicht in den Fahrplan

Bugs gehören in die Baupläne oder Memos, nicht in den Fahrplan; eine zentrale Bug-Liste im Fahrplan gibt es nicht. Der Fahrplan liegt seit #1289 im Archiv (siehe Herkunft).

## Was das praktisch heißt

Eine zentrale Bug-Liste macht jede Übersicht unlesbar, weil:
- Bugs entstehen ständig (Live-Test-Befunde, Codex-Drift, Auditor-Cross-Cuts)
- jeder Bug braucht Kontext um zu zeigen wozu er gehört

## Wohin Bugs konkret gehören

| Bug-Typ | Zielort |
|---|---|
| Bug der zu einer laufenden Initiative gehört | `docs/vorhaben/<bereich>/<nr>-<name>/BAUPLAN_<Initiative>.md` — als Welle-Eintrag oder Nebenbefund unter der relevanten Welle-Karte |
| Bug der noch nicht klar zugeordnet werden kann (die Ablage entscheidet das Set, Kern `AGENTS.md` §„Streng in der Disziplin, nicht vorsichtig“) | `docs/vorhaben/<bereich>/<nr>-<name>/MEMO_<Initiative>.md` (offene Klärungs-Punkte) |
| Bug der gar keine Initiative berührt (z.B. Tooling, Skill-Bug) | eigenes Memo `docs/vorhaben/<bereich>/<nr>-<name>/MEMO_<Topic>.md` ODER neue Initiative wenn der Bug Architektur-Charakter hat |
| Reiner Code-Cleanup (Pyflakes, Doku-Drift, tote Funktion) | eigenes Ticket |
| Live-Test-Folge-Bug während einer aktiven Welle | bleibt in der Welle-Mechanik (Verlauf in Git und PR-Text, Stand am Issue, ggf. Mini-Heilung), wandert bei Welle-Abschluss in den jeweiligen Bauplan |

## Verbot

**Keine zentrale `Aktive_Bugs.md` oder Fahrplan-§-Bug-Sektion mehr.** Wenn ein Bug auftaucht und keine Initiative klar zuständig ist → eher neue Initiative starten oder im passenden bestehenden Memo verankern als zentrale Bug-Liste neu aufbauen.

## Bezug

- Verwandt: `feedback_durchziehen_nicht_aufschieben.md` (Vorhaben in derselben Session durchziehen statt aufschieben — gilt während Welle, dieses Memo greift nach Welle-Ende)

**Herkunft (Entscheidung mit Begründung, 2026-05-25):**
**Hans-Direktive 2026-05-25 nach W-Disz-FP-1 Fahrplan-Diagnose:**

> „Bugs wird es immer geben. Die gehören in die Baupläne oder Memos, nicht in den Fahrplan."
- Kommt aus W-Disz-FP-1 (Fahrplan-Heilung, 2026-05-25)
Vorher-Wortlaut des überholten Wegs (W6-E2 2026-11-30; der Fahrplan liegt seit #1289 im Archiv, den Verlauf tragen Git und PR-Text, den Status das Issue): „bleibt in der Welle-Mechanik (PROT + ggf. Mini-Heilung), wandert bei Welle-Abschluss in den jeweiligen Bauplan“
Abgelöster Zustand aus „Bezug“ (W6-E2 2026-11-30; der Fahrplan liegt seit #1289 im Archiv, die Ablösung ist vollzogen): „Ablöse-Anker: Fahrplan v25 §1 „Aktive Bugs" wird in v26 nicht mehr existieren“
Alter Wortlaut (W6-E3b 2026-11-30; Ablage heute `docs/vorhaben/<bereich>/<nr>-<name>/`, Ziel-Regel `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md` Zeile 18, Pfade unter `plan/` beendet): Tabellenzellen „`plan/bauplaene/BAUPLAN_<Initiative>.md`“, „`plan/memos/MEMO_<Initiative>.md`“, „`plan/memos/MEMO_<Topic>.md`“.
Alter Wortlaut der Fahrplan-Chronik im Abschnitt „Was das praktisch heißt“: „Der Fahrplan war Hans' Übersichts-Tool und liegt seit #1289 im Archiv. Eine zentrale Bug-Liste machte ihn unlesbar, und das gilt für jede Übersicht, weil:“ · „der Fahrplan war historisch §1 „Aktive Bugs"-Sammler — die Sektion blieb dauerhaft halb-leer oder gar-leer“
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:58 @ 184bf1bb82` (Fragen zur Ablage gehen nie an Hans) und `regel_plan_doc_ablage_namen_schichten…:30` (MEMO führt „offene Klärungs-Punkte“; einen Abschnitt „Hans-Klärungs-Punkte“ gibt es unter `docs/vorhaben/` nicht, `git grep` 0), alter Wortlaut: „(Hans-Klärung nötig)“ · „§ Hans-Klärungs-Punkte“.
Abgelöst am 2026-12-01, Grund: das Ziel `feedback_durchziehen_nicht_aufschieben` trägt den Satz „Folge-Bugs hereinziehen“ nicht mehr im Regelteil, alter Wortlaut: „(Folge-Bugs in laufende Welle hereinziehen statt aufschieben“.
Zusatz am 2026-12-02 (W8), Grund: Titel und Verbot nennen den Fahrplan, den es als lebendes Papier nicht mehr gibt (`git ls-files | grep -i fahrplan` ohne die Pfade `_archive/`, `_veraltet/` und `tests/fixtures/`: 0 Treffer; Herkunft nennt #1289); ein Satz angefügt, kein Satz ersetzt, `description` unverändert (gepinnt in `tests/test_regelkarte_w_rk_2_beispiele.py:60`).
