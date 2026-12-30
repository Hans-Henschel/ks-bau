---
name: Keine Pflaster, niemals still — nachhaltige Fixes als absolutes Prinzip (+ Mapping-Wurzel-Check)
description: "Kein oberflächlicher Fix: jeder Fix bis zur Wurzel analysiert, im Gesamtbild bewertet, nachhaltig begründet; ein Pflaster wird offen ausgewiesen."
type: feedback
originSessionId: 4a153f72-a063-45b1-84a8-b47436c63328
lagen:
  - Bevor ein Subagent gebrieft wird
bindung: P0
maschinell geprüft: ""
---

Hans' absolutes Prinzip: **Keine Pflaster, keine kurzsichtigen Fixes, alles immer im Gesamtbild betrachten.** Jeder Bug, jedes Feature, jede Änderung wird bis zur Wurzel analysiert — nicht bis zum Symptom. Wenn das eigentliche Problem tiefer liegt, wird das tiefere Problem gelöst, nicht das Symptom verklebt. Schichtenvermischung wird nicht geduldet. Pflaster überleben nicht den Abriss der Legacy-Strukturen und produzieren in komplexen Systemen fünf neue Probleme, die man nicht sofort sieht (⚠ BAUCH: Richtwert ohne Messweg).

**How to apply:**
- Bei jedem Fix-Vorschlag **aktiv ansagen und begründen**, warum er nachhaltig ist und kein Pflaster. Nicht still annehmen, dass Hans es schon versteht.
- Wenn sich ein Fix als "schnell" oder "kleinschrittig" anfühlt: STOP. Zurück zur Wurzel. Welche Architektur-Schicht ist verantwortlich? Wer ruft was? Wird der Fix den Legacy-Abriss überleben? Wenn nicht → Wurzel-Fix, nicht Pflaster.
- Wenn ein Pflaster unvermeidlich scheint (z.B. Testrahmen, isolierter Scope): **explizit ansagen und die Ausnahme offen ausweisen; das Set entscheidet sie nach der Halte-Liste (Kern `AGENTS.md` §„Go nur am echten Halt“, `AGENTS.md` §„Halte-Liste“), Hans bekommt sie nur bei einem Halt der Liste vorgelegt.** Nie still machen. Nie als "kleinen Fix" tarnen.
- Bei Architektur-Vorschlägen die Abhängigkeitskette vollständig dokumentieren (Projekt-Regel "Abhängigkeitsanalyse"), damit Hans die Nachhaltigkeit prüfen kann.
- Bei jeder "5 Zeilen reichen"-Versuchung prüfen: Ist das die Wurzel oder das Symptom? Beispiel: Ein Hook-Fallback drumherum ist ein Pflaster; der Wurzel-Fix ist, die Quelle selbst anzupassen.

**Cargo-Cult-Schutz mit Pattern-Konsistenz-Check:**

Bei Persona-Klauseln die auf Tools verweisen, **MUSS** Audit prüfen dass das Tool im Schema existiert. **Persona-Klausel-Tool-Existenz-Check ist 🔴-Kriterium, nicht 🟡.**

Bei neuen Personas **MUSS** Audit den YAML-Header gegen eine bestehende Pattern-Vorlage spiegeln. **Pattern-Konsistenz-Check für ALLE YAML-Header-Felder einer neuen Persona, nicht nur die offensichtlichen wie `tool_set`.** Beide Absätze gelten, wo es Personas und Tool-Schemata gibt; im Bau-System-Repo gibt es sie nicht (keine Persona-Datei außerhalb von `_archive/`, kein Ordner `prompts/`).

**Hybrid-Routing-Klauseln „Anzahl Einträge ≥2" als Trigger:**

Bei Hybrid-Routing-Klauseln (delegate oder Direct-Write) **NICHT nur „Anzahl Sektionen", sondern auch „Anzahl Einträge ≥2" als Trigger explizit machen.** Default-Linie: „delegate ist Default"; ein Direct-Write richtet sich nach dem Kern-Arbeitsmodus („Der Router erzeugt nichts", `AGENTS.md` §„Der Router erzeugt nichts“).

**Konzept-Patches müssen Pattern-Konsistenz mit der Architektur prüfen:** Eine Vereinfachung im Konzept wird explizit gegen das Pattern-Inventar der Architektur geprüft; sonst fehlen ganze Bausteine im Konzept, und sie müssen als Folge-Initiative nachgebaut werden.

**Herkunft (ungeprüfte Praxis, 2026-05-12):**
**Verschärfung 2026-05-12 — Cargo-Cult-Schutz mit Pattern-Konsistenz-Check:**

**Verschärfung 2026-05-12 — Hybrid-Routing-Klauseln „Anzahl Einträge ≥2" als Trigger:**

v83-Persona hatte 3 Bibel-Klauseln deren Tools nicht in REGIE_TOOLS standen — Audit B6+B7-[3] hatte das als 🟡 markiert mit „akzeptabel weil konditional", was zu mild war. Hans-Live-Test 2026-05-12 hat die Lücke aufgedeckt (Hauptagent fiel zurück auf `delegate_to_story` für Pool statt Bibel-Tool, weil Bibel-Tool fehlte).

Audit Bb1+Bb2 hat `knowledge_blocks`-Pflichtfeld nicht geprüft — `delegate_to_bible` crashte beim ersten Aufruf mit `SpecialistConfigError: missing knowledge_blocks`.
Alter Wortlaut (Vorfälle, Kosten und Hans-Rüge):
- Bei jeder "5 Zeilen reichen"-Versuchung prüfen: Ist das die Wurzel oder das Symptom? Mein Hook-Fallback-Vorschlag war ein Pflaster — der Wurzel-Fix war den dossier_loader selbst anzupassen. Hans hat das gerügt und korrigiert.
Klausel D in v84 (Bb4) sagte „Multi-Sektion (2+ betroffen)" als delegate-Trigger. Hans-Live-Test zeigte: Hauptagent rief 11× Direct-Write parallel für 11 Charakter-Einträge (alle in `charaktere`-Sektion, also formal nicht „Multi-Sektion"). Cost: ~$0.50 statt ~$0.10. **Lehre: bei Hybrid-Routing-Klauseln NICHT nur „Anzahl Sektionen", sondern auch „Anzahl Einträge ≥2" als Trigger explizit machen.** Bb-fix hat Klausel D verschärft mit Default-Linie „delegate ist Default", 3-Bedingungen-Pflicht für Direct-Write (1 Eintrag + ≤40W + 1 Sektion), Faustregel für „und"-Aufzählungen.
**Konzept-Patches müssen Pattern-Konsistenz mit KS-Architektur prüfen:** Codex F-1 hat Stufe-5-Plan vereinfacht ohne zu fragen „passt das zum 9-Spezialisten-Schreib-Schicht-Pattern". Folge: Bibelschreiber-Spezialist fehlte komplett im Stufe-5-Konzept, musste als Folge-Initiative nachgebaut werden. Lehre: bei Konzept-Patches explizit gegen KS-Spezialist-Pattern-Inventar prüfen.

Konsolidiert 2026-05-22 (W-Disz-4a): Satz aus der Beschreibung (Vorher-Wortlaut „Konsolidiert 2026-05-22 (W-Disz-4a)."), W6-E1a 2026-11-30 hierher verschoben.
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:14 @ 8a2ce018be` und `AGENTS.md:16 @ 8a2ce018be` (Go nur am echten Halt; eine Genehmigung außerhalb der Halte-Liste kennt der Kern nicht), alter Wortlaut der Zeile: „Wenn ein Pflaster unvermeidlich scheint (z.B. Testrahmen, isolierter Scope): **explizit ansagen und Ausnahme-Genehmigung einholen.** Nie still machen. Nie als "kleinen Fix" tarnen." · description-Ende: „Pflaster nur mit expliziter Ausnahmegenehmigung von Hans."
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:80 @ 8a2ce018be` („Der Router erzeugt nichts … egal wie klein"; Z5-2), alter Wortlaut: „Bei Hybrid-Routing-Klauseln (delegate oder Direct-Write) **NICHT nur „Anzahl Sektionen", sondern auch „Anzahl Einträge ≥2" als Trigger explizit machen:** Ein Trigger „Multi-Sektion (2+ betroffen)" lässt viele Einträge innerhalb einer Sektion als parallele Direct-Writes durch, und das kostet ein Vielfaches. Default-Linie: „delegate ist Default"; Direct-Write nur bei allen 3 Bedingungen zugleich (1 Eintrag + ≤40W + 1 Sektion), dazu eine Faustregel für „und"-Aufzählungen."
Aus dem Regelteil hierher verschoben (W7-E1 2026-12-01, Produkt-Stoff, Ausnahme (c); `story_v1.md`, `dossier_loader`, die Spezialisten-Pattern und `delegate_to_story` gibt es im Repo nicht): „**Konzept-Patches müssen Pattern-Konsistenz mit KS-Architektur prüfen:** Eine Vereinfachung im Konzept wird explizit gegen das KS-Spezialist-Pattern-Inventar geprüft („passt das zum 9-Spezialisten-Schreib-Schicht-Pattern?"); sonst fehlen ganze Spezialisten im Konzept (Beispiel: der Bibelschreiber-Spezialist), und sie müssen als Folge-Initiative nachgebaut werden." · „(z.B. story_v1.md)" · „der Wurzel-Fix ist, den `dossier_loader` selbst anzupassen." · Beschriftungen „**Verschärfung — Cargo-Cult-Schutz …**", „**Lehre: …**", „**Verschärfung — Hybrid-Routing-Klauseln …**" (Ausnahme (a)).
Abgelöst am 2026-12-02 (W8), Grund: F5: „fünf neue Probleme“ ist eine Zahl ohne Messweg (Kern `AGENTS.md:92 @ f1df21055f`: Zahlen ohne Messweg als ⚠ BAUCH markieren); der Satz bleibt, die Kennzeichnung ist ergänzt; alter Wortlaut: „Pflaster überleben nicht den Abriss der Legacy-Strukturen und produzieren in komplexen Systemen fünf neue Probleme, die man nicht sofort sieht.“
Zusatz am 2026-12-02 (W8), Grund: F2: die Regeln zu Personas und Tool-Schemata gelten nur, wo es sie gibt; im Bau-System-Repo gibt es keine (`git ls-files | grep -v _archive | grep -ic persona` = 0, `ls prompts` fehlt), und `.opencode/agent/ks-code-auditor.md` Check 3 „Persona-Schutz“ enthält den Check nicht (`grep -c "Persona-Klausel\|Pattern-Konsistenz" .opencode/agent/ks-code-auditor.md` = 0); Sätze bleiben wörtlich, ein Satz ergänzt
Abgelöst am 2026-12-30 (#3639 W-AR-7), Grund: die Auditor-Rolle liegt im Archiv des Papier-Repos, Prüfweg nach dem Bau ist das Audit-Tor `WFB-AUDIT-02`; alter Wortlaut: „, und Check 3 „Persona-Schutz“ in `.opencode/agent/ks-code-auditor.md` enthält diesen Check nicht.“
