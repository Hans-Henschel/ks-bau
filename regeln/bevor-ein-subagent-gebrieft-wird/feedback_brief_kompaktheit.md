---
name: Briefing-Kompaktheit — Pointer statt Volltext, Bericht-Hygiene bei 🟢
description: "Subagent-Briefs nutzen Pointer und Pflicht-Lese-Bestätigung statt Volltext-Einpacken; bei 🟢-Berichten die kompakte Smoke-Test-Form — ohne Disziplin-Verlust."
type: feedback
lagen:
  - Bevor ein Subagent gebrieft wird
bindung: P2
maschinell geprüft: ""
---

Briefs an Subagents packen nicht den Volltext von Domain-Manifest (⚠ BAUCH, ~200 Zeilen) + Pflicht-Reminder (256 Zeilen, `wc -l agents/_subagent_briefing_reminder.md`) + 3-4 Memory-Volltexten (⚠ BAUCH, ~150 Zeilen) ein — der Subagent hat File-Read und liest alles selbst. Briefs werden kompakter ohne Qualitätsverlust wenn Pointer + Pflicht-Lese-Bestätigung greifen.

**How to apply:**

### Brief-Aufbau (kompakt)

1. **Identitäts-Zeile + Welle-ID + Klasse:**
   ```
   Du agierst als ks-<domain>. WELLE-ID: <id> (Klasse N).
   ```

2. **Manifest als Pointer + Kern-Auszug (5-10 Zeilen):**
   ```
   # MANIFEST
   Lies `.opencode/agent/ks-<domain>.md` vollständig zu Beginn. Im Bericht bestätigen: „Manifest gelesen ✓".
   Kern-Schreibrechte: <kompakte Aufzählung>
   Kern-Verbote: <kompakte Aufzählung>
   ```

3. **Pflicht-Reminder als Pointer + Kern-Auszug (10-15 Zeilen):**
   ```
   # PFLICHT-REMINDER (BINDEND)
   Lies `agents/_subagent_briefing_reminder.md` vollständig zu Beginn. Im Bericht bestätigen: „Reminder gelesen ✓".
   Kern (kompakt):
   - Atomarer Write für ALLE Code-Writes: `utils.atomic_write_text` (Full-File) bzw. natives Edit-Tool (In-Place), danach `validate_code_write`. Out-of-Scope: State-JSONs (`atomic_write_json`), `.auto-memory/*`, `temp_reports/*`, `outputs/*` (so nennt sie der Reminder §1, `agents/_subagent_briefing_reminder.md:30`).
   - Pfad: ${CLAUDE_PROJECT_DIR}/... portabel; native Windows OK wenn via Path-API; Linux-Style /g/... ist auf Windows Phantom-Pfad.
   - Anti-Pflaster: KEIN `field or default`, `data.get(k, default)`, `?? `, parallele Lookups, Helper mit internem Default.
   - Im Bericht: `validate_code_write`-Return-Dict wörtlich (erste komplett, danach 2-N analog „alle ok=True, null_bytes=0, ast_parse=True").
   - Pyflakes + Runtime-Smoke Pflicht (Methoden-Call mit Mock-Inputs).
   - Schema-Reading-Pflicht: zuerst die formale Spec lesen (Tool-Schema, Pydantic-Modell, API-Doku des Drittsystems, bestehende Konsumenten-Stelle; Reminder §4.6, `agents/_subagent_briefing_reminder.md:182`).
   - Eskalations-Format: 🟡 + Datei:Zeile + Pattern + Kontext + Frage + 2-3 Vorschläge.
   ```

4. **Memory als Index-Bullets (1 Bullet pro Memory):**
   ```
   # SITUATIVE MEMORIES
   - feedback_keine_pflaster_niemals_still.md — kein Pflaster, alles bis zur Wurzel
   - feedback_fallback_philosophie.md — Fallbacks nur an externen Systemgrenzen
   - feedback_anti_raten.md — bei Mehrdeutigkeit fragen, nicht annehmen
   ```
   Volltext nur wenn die Memory mehrfach welle-zentral ist (z.B. Knowledge-Diff-Pflicht bei Knowledge-Welle, Löschungs-Tor (Kern, Halt bei Kürzung über 50 %) bei Persona-Welle).

5. **Auftrag-Block** wie gehabt: Was / Kontext / Schritte / harte Regeln / Verifikation / Bericht-Format.

### Was NICHT gespart wird (Qualitäts-Anker)

- Atomarer-Write-/`validate_code_write`-Pflicht + erstes Return-Dict wörtlich
- Anti-Pflaster-Greps Pflicht
- Knowledge-Diff-Pflicht (wörtlich ALT/NEU bei jedem Knowledge-Edit)
- Pyflakes + Runtime-Smoke Pflicht
- Schema-Reading-Pflicht
- Auditor-Pflicht: Nach dem Kern gilt das Audit nach Code-Bau in jeder Klasse (`AGENTS.md`, Prozess-Gates; Tiefe je Klasse: `BAUKLASSEN.md`)
- Eskalations-Format-Pflicht
- Welle-Inhalt: was tatsächlich geändert wurde, gehört wörtlich in den Bericht (Diff-Tabelle bei Code-Änderungen, ALT/NEU bei Knowledge)

### Mess-Stab + Verifikation

- **Pflicht-Lese-Bestätigung:** Der Bericht beginnt mit der Bestätigung, dass Rolle, Reminder und Memories gelesen sind (Form: `regeln/bevor-ein-subagent-gebrieft-wird/regel_brief_bau_ablauf_bericht_2026-11-15_ticket-1978.md`, „Bericht-Format im Brief“). Das Audit nach dem Bau (`WFB-AUDIT-02`) prüft sie nicht.
- **Token-Vergleich:** Ein Pointer-Brief ist deutlich kürzer als ein Volltext-Brief. Die Pflichten oben gelten unabhängig vom Spar-Effekt.
- **Qualitäts-Stichprobe:** Verschlechtern sich bei Pointer-Briefen Pflaster-Verstöße, Eskalations-Disziplin oder Schema-Reading-Disziplin, geht der Brief zurück zu mehr Volltext (siehe unten).

**Volltext-Einpacken (alter Stil) bleibt zulässig** wenn Brief gewollt redundant ist (z.B. neuer Subagent-Typ, kritische Klasse-4-Welle mit Architektur-Knoten). Pointer-Pattern ist die empfohlene Form.

**Output-Token-Disziplin:**
- Bericht ist Output. Jede überflüssige Zeile ist volle Output-Last — streichen statt schreiben; über die Pflicht-Eval (Zeile darunter) gemessen.
- Pflicht-Eval pro Welle: Bericht-Länge gegen das Bericht-Format des Briefs. Überschreitung = Form-Mahnung des Routers beim Lesen des Berichts (`AGENTS.md` §„Der Router erzeugt nichts“); das Audit nach dem Bau (`WFB-AUDIT-02`) prüft das Bericht-Größen-Limit nicht.
- Persona-/Knowledge-Versions-Sprünge: cp + natives Edit-Tool, nicht Full-File-`atomic_write_text`.
- Hauptchat-Antworten kompakter: 1-2 Zeilen Status statt 5-10; es gilt die Antwort-Disziplin des Kerns (kürzeste Fassung, keine Tabelle für drei Werte, `AGENTS.md` §„Kürzeste Fassung, die die Frage beantwortet“).

**Verwandt:** `feedback_effizienz_disziplin.md`. `regeln/bevor-ein-subagent-gebrieft-wird/regel_brief_bau_ablauf_bericht_2026-11-15_ticket-1978.md`. ks-brief-build Skill. `feedback_modell_mix.md`.

**Herkunft (Entscheidung mit Begründung, 2026-11-29):** Entfernt 2026-11-29 (Hans' Go, Löschungs-Tor #664): `feedback_persona_versions_cp_pattern.md` (Zeile 77: „(Memory `feedback_persona_versions_cp_pattern.md`)“; Zeile 80: Eintrag unter „Verwandt“) — Ziel existiert nicht mehr.

Entstehung der Fassung (Vorher-Wortlaut, W6-E1a 2026-11-30): Beschreibung „Spart ~30-40% Token pro Welle-Block ohne Disziplin-Verlust.“ · Zeile „Briefs an Subagents enthielten bisher Volltext von Domain-Manifest (~200 Zeilen) + Pflicht-Reminder (~217 Zeilen) + 3-4 Memory-Volltexten (~150 Zeilen) — selbst wenn der Subagent File-Read hat und alles selbst lesen kann.“ · Überschrift „Brief-Aufbau neu (kompakt)“ · Satzteil „Persona-Schutz bei Persona-Welle“ (Name des Halts bei Kürzung über 50 %, heute Löschungs-Tor im Kern, `AGENTS.md:65 @ 38953c07e2`) · „Auditor Check 14 (NEU)“ · „Token-Vergleich (Messung 2026-05-05_b, datierter Anlass der Pflichten): alter Brief-Stil ~3500 Token/Brief, neuer Stil ~1500-2000 Token/Brief; bei 3 parallelen Subagents ~5000 Token/Block auf Brief-Seite, ~6000 auf Bericht-Seite. Die Pflichten oben gelten unabhängig von dieser Messung.“ · „Pointer-Pattern ist neue empfohlene Form“ · „Output-Token-Disziplin (neu 2026-05-05_b)“.

Alter Wortlaut (W6-E3b 2026-11-30): „Lies `01_Agent/.opencode/agent/ks-<domain>.md` vollständig zu Beginn.“ · „- Pfad: ${CLAUDE_PROJECT_DIR}/01_Agent/... portabel;“ (der Ordner `01_Agent/` existiert nicht; Spec unter `.opencode/agent/`, Pfad-Form wie `agents/_subagent_briefing_reminder.md` Abschnitt 1) · „- Auditor-Pflicht bei Klasse 2-4“ (der Kern verlangt das Audit nach Code-Bau klassen-unabhängig, `AGENTS.md` Prozess-Gates) · „**Verwandt:** Archiv-Lehre 11i (Effizienz-Disziplin) — erweitert um Brief-Kompaktheit + Bericht-Hygiene-bei-🟢. Auditor-Manifest Check 14. ks-brief-build Skill (gepatcht für Pointer-Pattern). `feedback_modell_mix.md`.“

Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): „Pointer-Pattern ist die empfohlene Form (Archiv-Lehre 11i erweitert, `regeln/_archive/STRATEGIE_HINWEISE_ARCHIV.md`).“ (Ausnahme (ii), Herkunftsangabe) · „**Verwandt:** Archiv-Lehre 11i (Effizienz-Disziplin).“ · Qualitäts-Stichprobe, Vorher-Wortlaut: „nach 2-3 Welle-Blöcken im neuen Stil prüfen ob Pflaster-Verstöße / Eskalations-Disziplin / Schema-Reading-Disziplin sich verschlechtern. Wenn ja → zurückrudern. Wenn nein → Memory verankert.“ (Probezeit-Formulierung, Ausnahme (ii)).
Abgelöst am 2026-12-01, Grund: `.opencode/agent/ks-code-auditor.md:189` (Check 14 ist heute „Mockup-Treue“; die Pflicht-Lese-Bestätigung ist ausgelagert, `:271`), alter Wortlaut: „**Auditor Check 14:** prüft Pflicht-Lese-Bestätigung. Bei Fehlen → 🟡 mit Notiz. Systematischer Verstoß (Bestätigung fehlt + sichtbare Disziplin-Lücken im Code) → 🔴.“ · „**Verwandt:** … Auditor-Manifest Check 14.“
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:112 @ 5858d81034` („keine Tabelle für drei Werte“), alter Wortlaut: „Tabellen statt Prosa wo möglich.“
Zahlen (W7-E2 2026-12-01, Ausnahme (d)): Reminder-Länge war „~217 Zeilen“, gemessen 256 (`wc -l`); „~200 Zeilen“ (Manifest) und „~150 Zeilen“ (Memories) tragen jetzt ⚠ BAUCH (kein Messweg).
Toten Verweis umgebogen (W7-E2 2026-12-01, Ausnahme (c)): „Out-of-Scope: State-JSONs (`atomic_write_json`), .auto-memory/, temp_reports/.“ (`temp_reports/` und `plan/` gibt es nicht mehr; Wegwerf-Ort ist `_runtime/`, `regeln/plan_doc_hausordnung.md:24`).
Nachbesserung nach Audit R1 (W7-E2 2026-12-01): Die Fassung „.auto-memory/, `_runtime/`.“ nahm `_runtime/` pauschal aus der Schreib-Pflicht aus, die der Reminder nicht nennt; zurück auf die Ausnahmen des Reminders. (Der Reminder nennt weiter `temp_reports/*`, einen Ordner, den es nicht mehr gibt: Rest, Reminder liegt außerhalb der Schreibrechte.)
Berichtigt im Regelteil (Audit E2 Abschluss, 2026-12-01, Ausnahme (c)): Zeilenanker `agents/_subagent_briefing_reminder.md:31` → `:30` (Zeile „Out-of-Scope …“, `sed -n 29,32p` geprüft).
Abgelöst am 2026-12-02 (W8), Grund: F2/F8: `refs/<api_doc>.md` gibt es im Repo nicht (`ls refs` fehlt, `git ls-files | grep -c ^refs/` = 0; Dauerwissen liegt in `docs/referenz/`, siehe Herkunft von `regeln/bei-schnittstellen-architektur-bauten/feedback_recherche_first_bei_api_specs.md:72`), und „authoritativ“ ist weiter als der Reminder: er verlangt, zuerst die formale Spec zu lesen (`agents/_subagent_briefing_reminder.md:182`, §4.6); alter Wortlaut: „Schema-Reading-Pflicht: refs/<api_doc>.md / Pydantic / Tool-Schema authoritativ.“
Abgelöst am 2026-12-02 (W8), Grund: F2/F4: der Auditor prüft das Bericht-Größen-Limit nicht mehr (`.opencode/agent/ks-code-auditor.md:271`, Abschnitt „Ausgelagerte Prozess-Checks“; dieselbe Datei sagt in Zeile 68 schon, dass er die Pflicht-Lese-Bestätigung nicht mehr prüft); Täter der Mahnung ist der Router, der Berichte überwacht (`AGENTS.md:80 @ f1df21055f`); alter Wortlaut: „Überschreitung = Form-Mahnung im Auditor.“
Abgelöst am 2026-12-30 (#3639 W-AR-7), Grund: die Auditor-Rolle liegt im Archiv des Papier-Repos, Prüfweg nach dem Bau ist das Audit-Tor `WFB-AUDIT-02`; alter Wortlaut: „Der Auditor prüft sie nicht mehr (`.opencode/agent/ks-code-auditor.md`, „Ausgelagerte Prozess-Checks“).“ · „der Auditor prüft das Bericht-Größen-Limit nicht mehr (`.opencode/agent/ks-code-auditor.md:271`).“
