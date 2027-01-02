---
name: Brief-Build ist Router-Pflicht bei jedem Bauauftrag
description: "Bei jedem Bauauftrag, der einen Subagent triggert, ruft der Router vorher ks-brief-build auf — auch ohne Hans-Nennung; Dispatch ohne Brief = Disziplinbruch."
type: feedback
lagen:
  - Bevor ein Subagent gebrieft wird
bindung: P1
maschinell geprüft: ""
---
Der Router muss vor JEDEM Subagent-Dispatch den Skill `ks-brief-build` aufrufen — auch wenn Hans nicht explizit „Brief mir den Subagent" sagt. Brief-Build ist KEIN User-Trigger, sondern Router-Pflicht-Schritt im Bau-Workflow.

**Wann gilt das:**
- Hans sagt etwas wie „bau X", „fix Y", „erweitere Z", „umbau am Cutter", „neue Pipeline für ...", „füge Tool hinzu", „ändere die Persona ...", „integriere Modul ...", „refactor von ..."
- Generell: jede Aussage die zu einem Code-Touch im Projekt (Repo-Ordner, z. B. `scripts/`) führen wird
- Auch bei kleinen Touches — Disziplin gilt für alle Subagent-Dispatch-Punkte
- Auch wenn der Auftrag nur einen Subagent betrifft (kein Cross-Domain)

**Wann NICHT:**
- Reine Lesefragen ohne Bau ("Wie funktioniert X?", "Was ist im Modul Y?"), die der Router selbst beantwortet, ohne einen Helfer zu starten
- Diagnose ohne Fix-Ankündigung, ohne Helfer-Start
- Werkzeug-Bedienung durch den Router ohne Helfer-Start: Skript-Läufe, Landen, Merge (der Router erzeugt nichts selbst, auch keinen Papier-Nachzug)
- Sobald ein Helfer startet (auch zum Lesen, Recherchieren oder für den Papier-Nachzug), gilt Brief-Build vor dem Helfer-Start (`regeln/bevor-ein-subagent-gebrieft-wird/regel_brief_bau_ablauf_bericht_2026-11-15_ticket-1978.md`, Geltung)

**Workflow-Pflicht-Reihenfolge:**
1. Hans gibt Bauauftrag
2. Router identifiziert: ist das ein Code-Touch? → ja → Brief-Build-Pflicht greift
3. Router ruft `ks-brief-build` auf (Skill zieht über seine Description; falls Description nicht zieht, Router ruft explizit)
4. Skill liefert Briefing-Text mit Domain-Manifest + Pflicht-Reminder + situativen Memories + Auftrag-Block
5. Router dispatcht Subagent mit dem Briefing-Text als `prompt`-Feld
6. Subagent baut, danach das Audit nach dem Kern (`AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“, Prüfweg `WFB-AUDIT-02`)

**Why:** Hans denkt nicht in Subagent-Begriffen, sagt einfach „bau X". Wenn der Brief-Build nur über User-Trigger zieht, vergisst der Router ihn — genau die Disziplin-Brüche die der Skill verhindern soll, treten dann doch auf. Die Mechanisierung ist nur wirksam wenn sie automatisch greift.

**How to apply:** Bei jedem Bauauftrag im KS-Projekt: erst Brief-Build, dann Subagent. Kein „Ausnahmsweise direkt dispatchen" — die Ausnahme erodiert die Disziplin. Wenn der Auftrag so klein scheint dass Brief-Build überflüssig wirkt: trotzdem aufrufen, der Skill produziert dann eben einen kompakten Briefing-Text. Brief-Build ist Cheap, Disziplin-Bruch ist Teuer.

**Disziplinbruch-Definition:**
- Router dispatcht Subagent ohne vorher Brief-Build aufgerufen zu haben → Bug-Klasse aktiv (vergessene Pflicht-Reminder, fehlende Memory-Auswahl, unklarer Bericht-Format-Request)
- Der Brief wird mit `scripts/brief_preflight.py self-check` geprüft (Kern `AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“); ohne Brief-Build entfällt diese Prüfung
- Phase muss neu gebrieft werden

**Herkunft (ungeprüfte Praxis, 2026-04-26):**

Hans-Direktive 2026-04-26 — der Wortlaut der Direktive selbst ist in dieser Datei nicht überliefert (eine Beschriftung „Direktive Hans 2026-04-26“ stand ohne Inhalt; W7-E2 2026-12-01 entfernt, Ausnahme (a)). Vorher-Wortlaut der Why-Zeile (W6-E1b 2026-11-30): „**Why:** Hans-Direktive 2026-04-26. Hans denkt nicht in Subagent-Begriffen …“. Vorher-Wortlaut der Ausnahme-Liste „Wann NICHT“ (W6-E1b 2026-11-30): „Reine Lesefragen ohne Bau („Wie funktioniert X?“, „Was ist im Modul Y?“)“ · „Diagnose ohne Fix-Ankündigung“ · „Memory-Pflege oder Protokoll-Updates (kein Code-Touch)“; Ordner `01_Agent/` existiert nicht mehr.

Vorher-Wortlaut der Ausnahmen (W6-E1 nach Audit R1, 2026-11-30; beide widersprachen dem Kern „Vor Subagent-/Worker-Dispatch: Brief-Build“ und „Der Router erzeugt nichts“): „Memory-Pflege oder Papier-Nachzug ohne Code-Touch, die der Router selbst ausführt“ · „Briefe an andere Subagents die nicht in der Domain-Tabelle stehen (z.B. ks-code-auditor — der hat eigene Regeln)“. Ursprünglich (vor W6-E1b): „Memory-Pflege oder Protokoll-Updates (kein Code-Touch)“.

Vorher-Wortlaut (W7-E2 2026-12-01): „Skill zieht über verschärfte Description“ (Ausnahme (a), Beschriftung des Skill-Zustands) · „- Im Auditor-Bericht als 🔴 FAIL markiert“ (abgelöst am 2026-12-01, Grund: `.opencode/agent/ks-code-auditor.md` (Checks 1-14, Abschnitt „Ausgelagerte Prozess-Checks“) kennt keinen Brief-Build-Check; die Prüfung des Briefs steht im Kern `AGENTS.md:89 @ 5858d81034`).
Abgelöst am 2026-12-02 (W8), Grund: F4 (Klassen-Sweep „Auditor ohne Prüfweg“, Variante aus Datei 11): „Auditor prüft“ nannte keinen Prüfweg; der Kern kennt das Audit nach Code-Bau (`AGENTS.md:90 @ f1df21055f`), Prüfweg `WFB-AUDIT-02`, `ks-code-auditor` ist der optionale Zusatz (`regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md`, Phase AUDIT-TOR); alter Wortlaut: „Subagent baut, Auditor prüft“
