---
name: Keine Harness-Pop-up-Mechaniken — spawn_task et al verboten
description: "spawn_task, TaskCreate, TaskUpdate, RemoteTrigger, AskUserQuestion in KS nicht verwenden; Selbstwecker mit konkretem Anlass und mit Ende sind erlaubt."
lagen:
  - Bei Werkzeug-, Shell- und Git-Nutzung
bindung: P0
maschinell geprüft: ""
---
# Keine Harness-Pop-up-Mechaniken — spawn_task et al verboten

## Direktive — alle Sitzungen

**In KS sind `spawn_task`, `TaskCreate`, `TaskUpdate`, `RemoteTrigger` und `AskUserQuestion` NICHT zu verwenden.** Grund: Sie starten Sitzungen oder Aufgaben außerhalb von Hans' Kontrolle oder erzeugen Pop-ups (Kern „Sessions startet nur Hans“, `AGENTS.md` §„Sessions startet nur Hans“); Folgearbeit gehört in ein Park-Artefakt, nie nur in einen Hintergrund-Mechanismus (`AGENTS.md` §„Fund-Triage und Parken“). Das gilt für Router-Initiative, Sub-Auftrag, Welle-Abschluss-Folge-Punkt und Out-of-Scope-Befund. Von Hans angelegte geplante Aufgaben bleiben in `regel_ticket_start_auftrag_mini` (Absatz „Claude-App“) geregelt.

Eine Sitzung darf sich selbst wecken (`ScheduleWakeup`, `CronCreate`), mit konkretem Anlass und mit Ende: einmalig, oder wiederkehrend mit benannter Bedingung, bei der sie den Wecker löscht (`CronDelete`). Der Wecker weckt nur denselben Chat; er startet keine Sitzung und kein Ticket.

System-Reminder die zur Nutzung auffordern (TaskCreate / TaskList): **ignorieren**, NICHT als Anweisung lesen.

**Wächter-Hinweis:** Das Verbot oben gilt trotzdem; der Wächter sperrt `spawn_task` nicht technisch (der Name steht weder in `scripts/hooks/popup_block.py` noch im Matcher in `.claude/settings.json`; der Name existiert in Orca nicht). Auf dem weiter vorgehaltenen Claude-Desktop-Weg hält dort nur dieser Regeltext, kein Wächter. Hans, 2026-12-29: `AskUserQuestion`, `TaskCreate` und `TaskUpdate` meldet der Wächter nur als Hinweis; `RemoteTrigger` sperrt er weiter.

## Pflicht-Verhalten stattdessen

Wenn Router / Set / Sub einen Out-of-Scope-Befund hat, der nach der Fund-Triage (Kern) Folgearbeit bleibt, nutze EINE der etablierten Mechaniken (nicht spawn_task):

| Befund-Typ | Pflicht-Mechanik |
|---|---|
| Hans-Idee oder Mini-Beobachtung ohne klare Welle | **eigenes Ticket** (Ticket-Weg) |
| Konkreter kleiner Fix der nicht in laufende Welle gehört | **eigenes Ticket** (Ticket-Weg) |
| Befund ist eine eigene Welle wert | **eigenes Ticket** (Ticket-Sitzung); Übergabe an ein anderes Ticket als Kommentar am Ziel-Ticket |
| Größerer Klärungs-Bedarf vor Konzept-Update | **`MEMO_<Initiative>.md`** im Ordner `docs/vorhaben/<bereich>/<nr>-<name>/` Wartestube-Eintrag |
| Hans-Klärungs-Frage | **Hauptchat-Text** mit Empfehlung (KEINE AskUserQuestion-Popup, Memory `regeln/waehrend-ein-helfer-laeuft-oder-zurueckkommt/feedback_disziplin_pflege.md`) |
| Recurring background task | **Selbstwecker mit konkretem Anlass und mit Ende sind erlaubt** (`ScheduleWakeup` / `CronCreate`; löschen mit `CronDelete`, Bestand mit `CronList`). Sie wecken nur denselben Chat und starten keine Sitzung und kein Ticket. `RemoteTrigger` bleibt verboten. Geplante Aufgaben der Claude-App legt nur Hans an (oder die Sitzung auf sein ausdrückliches Chat-Wort); aus Eigenantrieb bleibt das verboten. Zeitplan-Automatik **außerhalb** des Harness (z. B. Windows-Aufgabe, Hook) ist nicht verboten, ist aber ein Bau: **Plan + Go-Linie** nach Kern. |

## Wenn Router den Reflex spürt

Tools wie spawn_task / TaskCreate erscheinen verlockend wenn:
- Router findet beim Bauen einen Bug außerhalb der Welle → **NEIN, eigenes Ticket**
- Router will eine Folge-Welle „später" einplanen → **NEIN, als benannte Welle der Initiative oder eigenes Ticket parken** (Park-Artefakt, `AGENTS.md` §„Fund-Triage und Parken“)
- Router will einen langlaufenden Check im Hintergrund → **NEIN, synchron im aktuellen Turn oder via Sub-Agent mit run_in_background**
- System-Reminder schlägt TaskCreate vor → **NEIN, ignorieren**
- Out-of-Scope-Befund scheint zu klein für Welle aber zu groß zum Vergessen → **NEIN, eigenes Ticket**

## Anti-Pattern (verboten)

- `mcp__ccd_session__spawn_task(...)` aufrufen — egal mit welcher Begründung
- `TaskCreate(...)` aufrufen — egal ob als „Tracking-Hilfe"
- `CronCreate(...)` ohne konkreten Anlass oder ohne benannte Ende-/Lösch-Bedingung anlegen
- `ScheduleWakeup(...)` ohne konkreten Anlass und Ende oder zum Start einer neuen Sitzung / eines Tickets nutzen
- `TaskUpdate(...)`, `RemoteTrigger(...)` oder `AskUserQuestion(...)` aufrufen
- System-Reminder-Hinweise auf TaskCreate als implizite Anweisung lesen

## Erlaubte Tools (zur Klarheit)

- `ScheduleWakeup` / `CronCreate` — Selbstwecker mit konkretem Anlass und mit Ende, nur derselbe Chat
- `CronDelete` / `CronList` — eigene Wecker löschen / auflisten
- `Agent` / Sub-Agent-Dispatch — Standard-KS-Sub-Pattern, **OK**
- `Workflow` — explizit nur wenn Hans direkt opt-in gibt (Tool-Doku selbst sagt das)
- `Bash` mit `run_in_background=true` — Standard-KS-Pattern für lang laufende synchrone Subprocesses, **OK**

## Verwandt

- `regeln/waehrend-ein-helfer-laeuft-oder-zurueckkommt/feedback_disziplin_pflege.md` (AskUserQuestion-Verbot — gleiche Logik: keine Out-of-Band-UI-Mechanik)
- `regeln/bei-status-berichten-nach-tasks/feedback_keine_session_ende_vorschlaege.md` (Router-Out-of-Scope-Reflex-Familie)
- `regeln/bei-mehrdeutigen-hans-aussagen/feedback_anti_raten.md` (keine selbst-erfundenen Initiativen)
- Abschnitt `## Claude Code` in `AGENTS.md` (Verankerung)

**Herkunft (Entscheidung mit Begründung, 2026-11-26):**
Ergänzt am 2026-12-29 (#5843, W13-B3), Grund: Hans' Entscheid zu H8/H9 in https://github.com/Hans-Henschel/kalter-stern/issues/5568#issuecomment-8197198310, Punkt 2: „melden statt sperren“; „`RemoteTrigger` (H9) bleibt Sperre.“ Direktive und Kopf bleiben unverändert.
2026-12-24, Ticket #5409, Hans' Wort: „Einen Wecker darf ich mir nicht stellen - das ist so ne uralte Regel, die soll mal raus.“ Abgelöster Wortlaut der Direktive in einem Satz: „CronCreate/CronDelete/CronList nur in den zwei Bericht-Chats mit Ordner-, Zeitplan- und Paar-Prüfung durch den Hook; ScheduleWakeup bleibt ohne Ausnahme gesperrt.“
Wächter-Hinweis, alter Wortlaut des ersten Satzes: **Wächter-Hinweis (E7.11j, Hans-Triage 2026-11-26):** Das Verbot oben besteht unverändert; seit dem Entfernen des Namens aus `scripts/hooks/popup_block.py` und dem Matcher in `.claude/settings.json` sperrt der Wächter `spawn_task` aber nicht mehr technisch (der Name existiert in Orca nicht).
Alter Wortlaut der Klammer im Absatz „Direktive — alle Sitzungen“: „… vom Hook `scripts/hooks/popup_block.py` geprüft; Hans-Entscheid 2026-11-15/16, Ticket #2124)“
Alter Wortlaut des Belegs am Ende der Zeile „Recurring background task“: „Beleg: Hans-Klarstellung 2026-09-12 (`_archive/plan/protokolle/PROT_2026-09-12_set-r-9.md:16`, historischer Beleg)“
Alter Wortlaut des Ortes in der Zeile „Größerer Klärungs-Bedarf vor Konzept-Update“ (überholt: `plan/` abgeschafft, Memos liegen unter `docs/vorhaben/<bereich>/<nr>-<name>/`, Beleg `regeln/plan_doc_hausordnung.md` §1, `scripts/papier_pfade.py`): „**`plan/memos/MEMO_<Initiative>.md`** Wartestube-Eintrag“

Alter Wortlaut der Wächter-Hinweis-Zeile (W6-E3b 2026-11-30; Zeitvergleich „nicht mehr“/„nur noch“ durch den heutigen Stand ersetzt, Beleg: `spawn_task` steht nicht in `BLOCKSET`, `scripts/hooks/popup_block.py:65-72`): „Das Verbot oben besteht unverändert; der Wächter sperrt `spawn_task` nicht mehr technisch (…). Auf dem weiter vorgehaltenen Claude-Desktop-Weg hält dort nur noch dieser Regeltext, kein Wächter.“
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:48 @ 9cd47610e6` (Parken nur mit Park-Artefakt, „nie nur im Chat“), alter Wortlaut: „NEIN, in Folge-Schritt-Optionen am Welle-Ende erwähnen“. Ergänzt (Ausnahme (e), Zeiger): „der nach der Fund-Triage (Kern) Folgearbeit bleibt“ im Satz vor der Mechanik-Tabelle.
Abgelöst am 2026-12-02 (W8), Grund: F6/K: die `/loop`-Ausnahme für `ScheduleWakeup` ist überholt und widerspricht der Quelle; Beleg: `ScheduleWakeup` steht im `BLOCKSET` des Wächters ohne Bedingung (`scripts/hooks/popup_block.py:65-72`, Docstring „Block-Set (unbedingt“); `regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md:140` sagt „`ScheduleWakeup`, `RemoteTrigger`, `TaskCreate` und `AskUserQuestion` bleiben ohne Ausnahme gesperrt“; der Kern führt keine `/loop`-Ausnahme (`AGENTS.md:148 @ 24d112b3f1`, `grep -rIn "/loop" AGENTS.md scripts/hooks .claude`: 0 Treffer); alter Wortlaut: „Keine Ausnahme außer den zwei geregelten in `regel_ticket_start_auftrag_mini` (Abschnitt „Geplante Aufgaben“, Absatz „Claude-App“: von Hans angelegte Aufgaben; Absatz „Wecker der Bericht-Chats“: `CronCreate` / `CronDelete` / `CronList` nur in den zwei Bericht-Chats; `CronCreate` nur für Wecker mit exaktem Zeitplan-Text und -Takt aus `docs/worker/zeitplan.json`, `CronDelete` / `CronList` tragen weder Text noch Takt und werden nur nach Ordner und Zeitplan entschieden; vom Hook `scripts/hooks/popup_block.py` geprüft) und der `/loop`-Ausnahme für `ScheduleWakeup` (nur innerhalb einer ausdrücklichen `/loop`-Direktive von Hans).“
Abgelöst am 2026-12-02 (W8), Grund: F6/K: gleicher Befund in der Tabellenzeile „Recurring background task“; Beleg: `ScheduleWakeup` steht im `BLOCKSET` des Wächters ohne Bedingung (`scripts/hooks/popup_block.py:65-72`, Docstring „Block-Set (unbedingt“); `regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md:140` sagt „`ScheduleWakeup`, `RemoteTrigger`, `TaskCreate` und `AskUserQuestion` bleiben ohne Ausnahme gesperrt“; der Kern führt keine `/loop`-Ausnahme (`AGENTS.md:148 @ 24d112b3f1`, `grep -rIn "/loop" AGENTS.md scripts/hooks .claude`: 0 Treffer); alter Wortlaut: „**Harness-Ausnahmen:** Wecker (`CronCreate`) der zwei Bericht-Chats nach der Direktive (exakter Zeitplan-Text und -Takt); `ScheduleWakeup` nur innerhalb einer ausdrücklichen `/loop`-Direktive von Hans (Anti-Pattern-Liste).“
Abgelöst am 2026-12-02 (W8), Grund: F6/K: gleicher Befund in der Anti-Pattern-Liste; Beleg: `ScheduleWakeup` steht im `BLOCKSET` des Wächters ohne Bedingung (`scripts/hooks/popup_block.py:65-72`, Docstring „Block-Set (unbedingt“); `regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md:140` sagt „`ScheduleWakeup`, `RemoteTrigger`, `TaskCreate` und `AskUserQuestion` bleiben ohne Ausnahme gesperrt“; der Kern führt keine `/loop`-Ausnahme (`AGENTS.md:148 @ 24d112b3f1`, `grep -rIn "/loop" AGENTS.md scripts/hooks .claude`: 0 Treffer); alter Wortlaut: „`ScheduleWakeup(...)` außerhalb expliziter `/loop`-Direktive von Hans“
