---
name: BAUKLASSEN — Master-Dokument
description: "Acht Bau-Klassen (0 Trivial-Edit bis 4 Architektur+Auditor+Brainstorming, plus R/D/C) mit Sicherheits-Mechanismen und Eskalation; bei Widerspruch gilt der Kern."
lagen:
  - Bevor ein Subagent gebrieft wird
  - Bei Konzept- und Planungsarbeit
bindung: P2
maschinell geprüft: ""
---
# Kalter Stern — Bauklassen-System

> Master-Dokument für Workflow-Disziplin. Die Bau-Klassen stufen Aufwand und Prüf-Tiefe ab — die Pflichten (Go-Linie, Delegation, Brief, Audit bei Kern-Auslöser) gelten in jeder Klasse. Höhere Klasse = mehr Sicherheit. Niedrigere Klasse = weniger Reibung.
>
> **Bei Widerspruch gilt der Kern (`AGENTS.md`).** Diese Klassifikation ist ein nachgeordnetes Hilfsmittel; sie hebt keine Kern-Pflicht auf.

---

## Bau-Klassen

Die Zeilen-Schwellen und die Minuten-Werte der Klassen sind ⚠ BAUCH (kein Messweg; Kern `AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“): Sie ordnen ein, sie sind keine Messwerte. Ebenso ⚠ BAUCH sind die Iterations-Schwellen (0–1, 2, ≥3) unter „Reparatur-Häufigkeit“. Beispiele zu Frontend, Vite, Persona, Knowledge und Tool-Schema stammen aus dem Produkt-Projekt (in diesem Repo: kein `vite` in `package.json`, keine Persona-Datei außerhalb von `_archive/`); für die Einstufung zählen die Merkmale (Zeilen, Files, Schnittstelle, Domain). „Auditor“ steht hier für das Audit nach dem Bau (Kern `AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“): Prüfweg `WFB-AUDIT-02` (Regel „Audit-Tor, Landung und Abschluss“, Phase AUDIT-TOR).

### Klasse 0 — Trivial-Edit
- **Schwellen:** ≤5 Zeilen, **keine Logik-Änderung**, 1 File
- **Was:** Code-Reihenfolge-Tausch, Konstant-Wert-Korrektur, Symbol-Rename, Tippfehler, Komment-Update im Code
- **Bau-Akteur:** Subagent (auch beim Einzeiler) mit Edit + `validate_code_write`, erst nach der Go-Linie (Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist.)
- **Brief:** Kurzer Brief (wenige Zeilen, auf die geänderte Stelle bezogen)
- **Verifikation:** Pyflakes / Vite-Build / Import-Smoke (mind. eines)
- **Auditor:** Nach dem Bau (knapp, auf die geänderte Stelle bezogen)
- **Eskalations-Trigger:** Logik-Auswirkung beim Edit erkannt → STOP, hochstufen auf Klasse 1

### Klasse 1 — Mini-Bug-Fix
- **Schwellen:** 5–30 Zeilen, 1 File, klar lokalisiert, Wurzel klar
- **Was:** Type-Bug, fehlender Import, vergessener Funktions-Call, Off-by-One
- **Bau-Akteur:** Subagent
- **Brief:** Kompakt ~20 Zeilen — Wurzel + Fix + Verifikation
- **Verifikation:** Cross-Check (Read + Pyflakes + Sandbox-Test)
- **Auditor:** Nach dem Bau
- **Eskalations-Trigger:** Bug an mehreren Stellen → Klasse 2 (Bug-Klassen-Sweep)

### Klasse 2 — Mini-Feature
- **Schwellen:** 10–50 Zeilen, 1–2 Files, neue Logik aber lokal
- **Was:** Helper-Funktion, DIAG-Logs, Pattern-Übertragung von Vorbild
- **Bau-Akteur:** Subagent
- **Brief:** Kompakt ~30–40 Zeilen mit Pattern-Vorbild-Pointer
- **Verifikation:** Cross-Check + Sandbox-Test mit Edge-Cases
- **Auditor:** Nach dem Bau
- **Eskalations-Trigger:** Cross-File-Schnittstelle nötig → Klasse 3

### Klasse 3 — Mittel-Feature
- **Schwellen:** 50–150 Zeilen, 2–4 Files, Cross-File-Schnittstelle
- **Was:** Frontend↔Backend-Touch, Helper + Aufrufer-Update, Schema-Erweiterung
- **Bau-Akteur:** Subagent
- **Brief:** Voller Brief mit Schnittstellen-Spec, Pflicht-Lektüre
- **Verifikation:** Cross-Check + Sandbox + Frontend-Build (Vite)
- **Auditor:** Nach dem Bau (bei Cross-Domain oder Architektur-Hauch breiter)
- **Eskalations-Trigger:** Architektur-Frage taucht auf → Klasse 4 + Hans-Brainstorming (mit den Ausnahmen von „Brainstorming-First“ unten)

### Klasse 4 — Architektur-Bau
- **Schwellen:** >150 Zeilen, ODER Multi-Domain, ODER neue Schnittstelle, ODER Persona/Knowledge/Tool-Schema-Touch
- **Was:** Neue Pipeline, Persona-Version, Provider-aware-Schicht, Schema-Migration
- **Bau-Akteur:** Subagent (Helfer an getrennten Dateien parallel, gemeinsame Schnittstelle festlegen; abhängige Bauten nacheinander)
- **Brief:** `ks-brief-build`-Skill **Pflicht** + Plan-File; Bau nach der Go-Linie des Kerns (`AGENTS.md`, P0 „Go nur am echten Halt“), ohne eigene Hans-Bestätigung
- **Verifikation:** Volle Sandbox + Cross-Check + Frontend-Build + **Auditor-Lauf**
- **Auditor:** **Pflicht**
- **Brainstorming-First:** Bei Architektur-Knoten, die nur grob formuliert sind (Initiative, neue Fähigkeit, grobe Idee), erst Hans-Brainstorming (`feedback_brainstorming_vor_feature`), dann Plan, dann Bau; es entfällt bei einer Reparatur oder einem Fehler mit klarem Ziel, bei einem Unter-Ticket, das ein schon geprüftes Stück des Eltern-Plans ausführt, bei der Sitzung einer Initiative mit von Hans abgenommener Ziel-Karte und wenn Hans es ausdrücklich so sagt (`regeln/vor-jedem-bau-schritt-ueberhaupt/regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md`, Absatz „Richtung vor Plan“; `regeln/bei-schnittstellen-architektur-bauten/feedback_brainstorming_vor_feature.md:20`)

### Klasse R — Recherche
- **Was:** Externe API-Spec lesen, Wurzel-Diagnose, Code-Read für Verständnis
- **Bau-Akteur:** read-only Subagent (WebFetch / Read / Grep); der Router wertet das Befundmaterial aus und entscheidet
- **Brief:** Kurzer Brief mit Recherche-Auftrag (was zu lesen/zu prüfen ist)
- **Verifikation:** Quellen-Pointer im Bericht
- **Regelfall:** Bei externen API-Specs WebFetch der offiziellen Provider-Doku **vor** jedem Mapping/Adapter-Brief, damit die Felder zur echten API passen (`feedback_recherche_first_bei_api_specs`)

### Klasse D — Doku/Memory
- **Was:** Markdown-Files (Memory, Protokoll, BAUKLASSEN, KONZEPT-Docs)
- **Bau-Akteur:** Subagent für Entwurf und Spuren-Arbeit; beim Router bleiben die Absichts-Sätze (`AGENTS.md` Arbeitsmodus)
- **Brief:** Kurzer Brief mit Umfang und Nachweisort
- **Verifikation:** Stand-Nachzug: Read-Stichprobe durch kleine Helfer, kein Audit; neuer Inhalt/Konzept: Auswahl-Engine mit ihren Freigaben und Audit; Form-Verträge bleiben.
- **Notiz:** Doku-Pflege ist Arbeit am Zustands-Papier: Spuren-Arbeit (Prüfstand · Messungen · Belege · Commit-Bilanz) geht an einen Subagent, Absichts-Sätze (Hans-Wortlaut · Begründung einer Entscheidung · was offen bleibt und warum) schreibt der Router (`docs/referenz/REFERENZ_SYS-NEUTRAL-01_Router-Vertrag.md` A5)

### Klasse C — Cleanup
- **Was:** Pflaster entfernen, Dead-Code, verteilte kleine Edits gleichen Patterns
- **Schwellen:** mehrere kleine Edits an verschiedenen Stellen, gleicher Cleanup-Charakter
- **Bau-Akteur:** Subagent (wegen Verteilung)
- **Brief:** Anti-Fallback-fokussiert, mit Pattern-Liste
- **Verifikation:** Anti-Fallback-Grep über alle Files + Build
- **Auditor:** Nach dem Bau (bei größerem Cleanup mit Side-Effect-Risiko breiter)

---

## Sicherheits-Mechanismen die IMMER greifen (jede Klasse; Punkt 2 im Regelfall)

1. **Anti-Pflaster** — Wurzel statt Symptom (`feedback_keine_pflaster_niemals_still`)
2. **Recherche-First** bei externen API-Specs vor Mapping/Adapter-Bau, im Regelfall (`feedback_recherche_first_bei_api_specs`; Abweichung mit Grund offen ausweisen)
3. **Pflaster-vs-Wurzel-Check** vor jedem Mapping-Brief (zwei Fragen: deckt die User-Konvention alle Provider-APIs, und ist die Lösung ein verstecktes Mapping oder ein provider-bewusstes Frontend bzw. eine Schnittstelle als Wurzel-Fix?)
4. **Anti-Fallback-Grep** nach jedem Code-Bau (`feedback_fallback_philosophie`)
5. **Atomarer Write + validate_code_write** für alle Code-Writes (`agents/_subagent_briefing_reminder.md` Abschnitt 1)
6. **Parallel Tool-Calls** bei unabhängigen Operationen (`feedback_parallel_tool_calls`)
7. **Anti-Raten** bei mehrdeutigen Aussagen oder API-Specs (`feedback_anti_raten`)
8. **Go-Linie in jeder Klasse**, auch Klasse 0: Go-Linie: maßgeblich ist der Kern (`AGENTS.md`, P0 „Go nur am echten Halt"): gebaut wird ohne vorherige Frage, sobald der Plan geprüft ist und kein Halt der Halte-Liste offen ist. Ob ein Halt offen ist, entscheidet die Halte-Liste des Kerns, nicht ein Plan (`feedback_immer_go_vor_bau`).

---

## Eskalations-Regeln

- **Klasse 0 → 1:** Logik-Auswirkung beim Edit erkannt
- **Klasse 1 → 2:** Bug an mehreren Stellen (Bug-Klassen-Sweep)
- **Klasse 2 → 3:** Cross-File-Schnittstelle wird nötig
- **Klasse 3 → 4:** Architektur-Frage taucht auf, Schnittstelle braucht Design
- **Hans-Reklamation:** Automatische Aufstufung um 1 Klasse für nächsten ähnlichen Fall (mehr Vorsicht)
- **Subagent-Bericht 🟡 unklar:** Auditor-Eskalation egal welche Klasse
- **≥2 Reparatur-Iterationen** an gleicher Stelle: Klasse hochstufen (Anzeichen dafür, dass der Recherche-/Pflaster-Check fehlte; Heuristik, keine belegte Ursache)

---

## Post-Bau Selbst-Evaluation (Regelfall nach jedem Bau)

Nach jedem Bau-Schritt — egal welche Klasse — im Regelfall kurze Eval als 3-Zeilen-Block ans Ende des Status, damit die Klassen-Einstufung nachjustiert wird:

```
## Bau-Eval
- Klasse: X (passend / hätte Y sein müssen)
- Zeit: ~N Min
- Verhältnis: ✓ / ⚠ / ✗ — Begründung in 1 Zeile
```

**Symmetrisch prüfen — beide Richtungen:**

| Asymmetrie | Indikator | Konsequenz |
|---|---|---|
| Zu viel Mechanik bei Mini | Klasse 0/1 mit >3 Min, langer Brief, breites Audit | Nächster ähnlicher Fall niedriger einstufen, kürzerer Brief, knapperes Audit |
| Zu wenig Vorsicht bei Architektur | Klasse 3/4 ohne Auditor, ohne Brainstorming, mit Reparatur-Folgen | Nächster ähnlicher Fall volle Mechanik, Brainstorming-First |

**Reparatur-Häufigkeit als Indikator:**
- 0–1 Iteration: Verhältnis ✓
- 2 Iterationen: ⚠ — Anzeichen: Recherche- oder Pflaster-Check hat gefehlt
- ≥3 Iterationen: ✗ — Anzeichen: Klasse falsch eingestuft, Wurzel nicht erkannt

---

## Konsolidierung der Memory-Landschaft

Verhältnis zu den Einzel-Memories — keine Klasse hebt diese Pflichten auf:

| Memory | Status |
|---|---|
| `feedback_brief_build_pflicht.md` | **gilt in jeder Klasse:** Brief-Build vor jedem Subagent-Dispatch |

---

## Wartung

Bei jeder Session-Ende-Eval die heutigen Bauten gegen Klassen-Tabelle prüfen. Schwellen sind anpassbar wenn neue Bau-Typen entstehen — nicht in Stein gemeißelt.

**Herkunft (Entscheidung mit Begründung, 2026-04-26):** Erstellt 2026-04-26_c nach Hans-Direktive: „bei kleinen Bugs zu viel Mechanik, bei großen Bauten zu wenig Vorsicht — genau das umkehren."

Abgelöst am 2026-11-30, Grund: Kern `AGENTS.md:14 @ ae52a9afad` („Go nur am echten Halt“: gebaut wird nach der Go-Linie des Kerns, nicht nach einer Hans-Bestätigung), alter Wortlaut (Klasse 4): „- **Brief:** `ks-brief-build`-Skill **Pflicht** + Plan-File + Hans-Bestätigung vor Bau“.
Zusatz am 2026-12-02 (W8), Grund: F2/F4/F7: (a) die Beispiele zu Frontend, Vite, Persona, Knowledge und Tool-Schema gehören zum Produkt-Projekt (`grep -ci vite package.json` = 0; `git ls-files | grep -v _archive | grep -ic persona` = 0; kein Ordner `prompts/`); (b) „Auditor“ nannte keinen Prüfweg, der Kern kennt das Audit nach Code-Bau (`AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“), Prüfweg `WFB-AUDIT-02`, `ks-code-auditor` ist der optionale Zusatz (`regeln/bei-auditor-lauf-pruefung/regel_audit_tor_landung_abschluss_2026-11-15_ticket-1978.md`, Phase AUDIT-TOR); (c) die Iterations-Schwellen unter „Reparatur-Häufigkeit“ haben keinen Messweg; Sätze bleiben wörtlich, ein Absatz ergänzt
Abgelöst am 2026-12-02 (W8), Grund: F7: „Recherche-/Pflaster-Check fehlte“ setzte eine Ursache als gegeben; belegt ist nur die Zahl der Iterationen, die Deutung ist eine Heuristik (Zeile 20: Schwellen ohne Messweg); alter Wortlaut: „**≥2 Reparatur-Iterationen** an gleicher Stelle: Klasse hochstufen, Recherche-/Pflaster-Check fehlte“
Abgelöst am 2026-12-02 (W8), Grund: F7: „hat gefehlt“ setzte eine Ursache als gegeben (Heuristik ohne Messweg, Zeile 20); alter Wortlaut: „2 Iterationen: ⚠ — Recherche- oder Pflaster-Check hat gefehlt“
Abgelöst am 2026-12-02 (W8), Grund: F7: „Klasse falsch eingestuft, Wurzel nicht erkannt“ setzte eine Ursache als gegeben (Heuristik ohne Messweg, Zeile 20); alter Wortlaut: „≥3 Iterationen: ✗ — Klasse falsch eingestuft, Wurzel nicht erkannt“
Abgelöst am 2026-12-02 (W8), Grund: F1: Zeile ließ die Ausnahmen der Quelle aus (`regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md`, Absatz „Richtung vor Plan“; `feedback_brainstorming_vor_feature.md:20`); alter Wortlaut: „- **Eskalations-Trigger:** Architektur-Frage taucht auf → Klasse 4 + Hans-Brainstorming“
Abgelöst am 2026-12-02 (W8), Grund: F1: „Bei Architektur-Knoten erst Hans-Brainstorming“ ließ Pflicht-Anlass und Ausnahmen der Quelle aus (`regel_ticket_start_auftrag_mini_2026-11-15_ticket-1978.md:86`, `feedback_brainstorming_vor_feature.md:20`); alter Wortlaut: „- **Brainstorming-First:** Bei Architektur-Knoten erst Hans-Brainstorming (`feedback_brainstorming_vor_feature`), dann Plan, dann Bau“
Abgelöst am 2026-12-30 (#3639 W-AR-7), Grund: die Auditor-Rolle liegt im Archiv des Papier-Repos, Prüfweg nach dem Bau ist das Audit-Tor `WFB-AUDIT-02`; alter Wortlaut: „Phase AUDIT-TOR), `ks-code-auditor` ist der optionale Zusatz.“
