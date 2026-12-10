---
name: Bauphase-Rehydrate-Pflicht — KONZEPT/BAUPLAN/MEMO selektiv nachladen nach Compact + Phasenwechsel
description: Nach /compact mit aktiver Bauphase, bei Phasen-Wechsel und bei längerer Pause innerhalb einer Phase MUSS der Router die Initiative-Dokumente selektiv nachladen (Sektions-Index + aktiver Block + Anti-Halluzinations-Sektionen) bevor der erste Brief / Codex-Dispatch / Plan-Edit dieser Phase passiert. Den Sektions-Index zieht der Router selbst (Überschriften per Grep), die Lage der Ticket-Sitzung nennt `python scripts/ticket_sitzung.py wieder`; die selektive Lesung bleibt Router-Arbeit.
type: feedback
originSessionId: 2026-05-15-block-b
lagen:
  - Bei Kontext-Füllstand und Compact
bindung: P1
maschinell geprüft: ""
---

Nach jedem `/compact` mit aktiver Bauphase + bei jedem Phasen-Wechsel + bei Wiederaufnahme einer Phase nach > 1 h Pause (⚠ BAUCH): `KONZEPT_<Initiative>.md` + `BAUPLAN_<Initiative>.md` + `MEMO_<Initiative>*.md` **selektiv über den Sektions-Index** nachladen (Sektions-Index · aktiver Block volltext · Anti-Halluzinations-Sektionen gezielt), bevor der nächste Brief, Prüfer-Dispatch oder Plan-Edit passiert.

**Wurzel:** Compact-Summaries komprimieren Tool-Namen / File-Pfade / Welle-Substanz-Details verlustbehaftet. Der Summary fühlt sich vollständig an, ist es aber bei diesen konkreten Symbol-Namen NICHT. Briefe an Codex/Sub die diese halluzinierten Namen enthalten, produzieren entweder Fehl-Befunde („Tools existieren nicht" 🔴) oder Fehl-Bauten (Sub baut nach erfundenen Namen).

**How to apply:**

1. **Trigger erkennen:**
   - Direkt nach `/compact` wenn der Stand am Issue eine aktive Bauphase nennt
   - Phasen-Wechsel (z.B. „jetzt Block C" nach Block-B-Abschluss)
   - Wiederaufnahme nach > 1 h Pause (⚠ BAUCH) innerhalb einer Phase
   - Hans sagt „rehydrate" / „frisch starten" / „Plan neu aufbauen"

2. **`python scripts/ticket_sitzung.py wieder` für die Lage, Sektions-Index per Grep auf die Überschriften; der Router liest selektiv nach (Bulk-Lesen geht an read-only Helfer, Kern `AGENTS.md:80`; punktuelles Lesen zur eigenen Entscheidung bleibt beim Router, `AGENTS.md:8`):**
   - Stand am Issue → aktive Initiative
   - `KONZEPT_<Initiative>.md`: Sektions-Index + §§ des aktiven Blocks
   - `BAUPLAN_<Initiative>.md`: Block-Übersicht + aktiver Block volltext, andere Blocks nur Index
   - `MEMO_<Initiative>*.md`: Sektions-Index + gezielte Anti-Halluzinations-Sektionen (Hans-Klärungen · Tool-Inventar · Anti-Pattern · offene Pre-Welle · Disziplin) — nur das Block-MEMO des aktiven Blocks
   - 3-5 Code-Stichproben auf Tool-Namen / Pfade
   - Drift-Bericht Compact-Summary vs Files (falls Compact gelaufen)
   - Lade-Last-Messlatte (eigene Zählung, Ziel 5-10k Tokens Geladenes)
   - Rehydrate-Anker im Hauptchat (max 15-20 Zeilen)

3. **Pflicht-Self-Check vor erstem Brief / Prüfer-Dispatch / Plan-Edit:**
   - [ ] KONZEPT: Index + aktiver Block gelesen
   - [ ] BAUPLAN: aktiver Block volltext gelesen
   - [ ] MEMO: Anti-Halluzinations-Sektionen gelesen
   - [ ] Code-Stichprobe auf Tool-/Pfad-Namen
   - [ ] Drift-Bericht falls Compact-Summary vorlag

**Anti-Pattern (verboten):**

- Tool-Namen aus Compact-Summary in Prüfer-/Sub-Brief übernehmen ohne MEMO/BAUPLAN-Quervergleich. Mess-Stab: wenn Tool-Name im Brief steht aber nicht via Read aus MEMO/Schema gegen-verifiziert wurde → STOP.
- File-Pfade aus Compact-Summary in Brief übernehmen ohne Glob-Verifikation.
- Versionsangaben aus Compact-Summary übernehmen ohne `ls`-Verifikation der Datei.
- „Runtime-tot"-Aussagen über Tools/Module ohne Code-Loader-Grep wiederholen.

**Mess-Stab:** Rehydrate-Kosten ~5-10 k Tokens tatsächlich Geladenes (selektives Nachladen; ⚠ BAUCH). Ein einziger Fehlbau aus Compact-Drift kostet 200-400 k Tokens (Codex/Plan-Korrektur-Welle; ⚠ BAUCH). Das Rehydrate amortisiert sich beim ersten verhinderten Fehlbau.

**Bezug:**
- Lage: `python scripts/ticket_sitzung.py wieder`; Sektions-Index per Grep (selektives Lesen bleibt Router-Arbeit).
- Komplementär: `regeln/bei-auditor-lauf-pruefung/feedback_subagent_berichte_grep_verifizieren.md` — bei jeder konkreten technischen Behauptung im Sub-Bericht Grep-Stichprobe. Rehydrate ist die analoge Disziplin für Compact-Summaries.
- Komplementär: `regeln/bei-kontext-fuellstand-und-compact/feedback_compact_safe_points_2026-09-09_claude-ext.md` (wann compacten) + `feedback_compact_disziplin.md Sektion B` (vorschlagen). Rehydrate regelt was DANACH passiert.
- Konzept-Architektur: `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md` „Dokument-Architektur (Konzept / Bauplan / Memo)" — Rehydrate operationalisiert die Triple-Disziplin nach Compact.

**Herkunft (ungeprüfte Praxis, 2026-05-15):**
Datum aus der Sitzungs-Kennung im Kopf (`2026-05-15-block-b`); der Tag der unten genannten Fälle („heute“) ist nicht belegt.
Aus dem Regelteil hierher verschoben, alter Wortlaut der drei Zeilen:
File-Pfade aus Compact-Summary in Brief übernehmen ohne Glob-Verifikation (`src/lib/client.js` vs `src/api/client.js`-Fall heute).
„Runtime-tot"-Aussagen über Personas/Tools/Module ohne Code-Loader-Grep wiederholen (heute: `_CREW_PERSONA_VERSION_MAP["director"] = "v1"` widerlegt „v1 runtime-tot"-Behauptung sofort).
Ein einziger Fehlbau aus Compact-Drift kostet 200-400 k Tokens (Codex/Skeptiker/Plan-Korrektur-Welle wie heute).
Aus dem Regelteil hierher verschoben (W7-E1 2026-12-01, Ausnahme (c)/(a)): „Persona-Versionen aus Compact-Summary übernehmen ohne `ls prompts/*v*.md`-Verifikation." (`prompts/` gibt es im Repo nicht) · „**Mess-Stab:** Skill-Kosten …  Skill amortisiert sich beim ersten verhinderten Fehlbau." (kein Skill `rehydrate` unter `.claude/skills/`).
Abgelöst am 2026-12-02 (W8), Grund: Zeile :14: im Repo gibt es keine Personas (`git ls-files | grep -v _archive | grep -ic persona` = 0 und `ls prompts` ohne Treffer (Beleg schon in `_runtime/W8/stapel9.md` und `stapel10.md`)); alter Wortlaut: „Compact-Summaries komprimieren Tool-Namen / File-Pfade / Persona-Versionen / Welle-Substanz-Details verlustbehaftet.“
Abgelöst am 2026-12-02 (W8), Grund: Zeile :14: Rolle „Skeptiker“ abgeschafft (`git ls-files .opencode/agent .claude/agents | grep -ic skept` = 0, Rolle abgeschafft mit Commit `74d3c28cd8`); alter Wortlaut: „Briefe an Codex/Skeptiker/Sub die diese halluzinierten Namen enthalten, produzieren entweder Fehl-Befunde („Tools existieren nicht" 🔴) oder Fehl-Bauten (Sub baut nach erfundenen Namen).“
Abgelöst am 2026-12-02 (W8), Grund: Zeile :29: keine Personas im Repo (`git ls-files | grep -v _archive | grep -ic persona` = 0 und `ls prompts` ohne Treffer (Beleg schon in `_runtime/W8/stapel9.md` und `stapel10.md`)); alter Wortlaut: „- 3-5 Code-Stichproben auf Tool-Namen / Persona-Versionen / Pfade“
Abgelöst am 2026-12-02 (W8), Grund: Zeile :38: keine Personas im Repo (`git ls-files | grep -v _archive | grep -ic persona` = 0 und `ls prompts` ohne Treffer (Beleg schon in `_runtime/W8/stapel9.md` und `stapel10.md`)); alter Wortlaut: „- [ ] Code-Stichprobe auf Tool-/Persona-/Pfad-Namen“
Abgelöst am 2026-12-02 (W8), Grund: Zeile :45: keine Personas und keine Versionsdateien dazu im Repo (`git ls-files | grep -v _archive | grep -ic persona` = 0 und `ls prompts` ohne Treffer (Beleg schon in `_runtime/W8/stapel9.md` und `stapel10.md`)); die Stop-Regel („Versionsangaben aus der Zusammenfassung nicht ungeprüft übernehmen“) bleibt; alter Wortlaut: „- Persona-Versionen aus Compact-Summary übernehmen ohne `ls`-Verifikation der Versionsdatei.“
Abgelöst am 2026-12-02 (W8), Grund: Zeile :46: keine Personas im Repo (`git ls-files | grep -v _archive | grep -ic persona` = 0 und `ls prompts` ohne Treffer (Beleg schon in `_runtime/W8/stapel9.md` und `stapel10.md`)); alter Wortlaut: „- „Runtime-tot"-Aussagen über Personas/Tools/Module ohne Code-Loader-Grep wiederholen.“
Abgelöst am 2026-12-02 (W8), Grund: Zeile :48: Rolle „Skeptiker“ abgeschafft (`git ls-files .opencode/agent .claude/agents | grep -ic skept` = 0, Rolle abgeschafft mit Commit `74d3c28cd8`); alter Wortlaut: „Ein einziger Fehlbau aus Compact-Drift kostet 200-400 k Tokens (Codex/Skeptiker/Plan-Korrektur-Welle; ⚠ BAUCH).“
