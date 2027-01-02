---
name: Runner-/Modell-Wahl für Subagent-Dispatches — über die Auswahl-Engine
description: "Runner-Wahl: die Auswahl-Engine entscheidet nach Aufgabe und Fähigkeit; leichte Läufe brauchen keinen schweren Runner; Versand-Modell immer ausdrücklich setzen."
type: feedback
lagen:
  - Bei Modell-, Runner- und Prüfer-Wahl
bindung: P2
maschinell geprüft: ""
---

Der Runner einer Welle wird nicht fest pro Set oder Welle-Typ gepinnt: die Auswahl-Engine (`scripts/eskalation.py` `kandidaten`) setzt Modell und Werkzeug je Auftrag — Helfer immer; `scripts/cli_adapter.py` (`build.py` für Datei-Bau) und der eingebaute Helfer stehen gleichberechtigt in der Kandidaten-Menge (Kern `AGENTS.md` §„Arbeitsmodus“), beim eingebauten Helfer wird das Modell immer ausdrücklich gesetzt; secret-exponierte Aufträge nur an secret-gehärtete Runner. Aufgaben-Zuordnung und ausdrückliches Versand-Modell folgen der Papier-Hintergrund-Regel (`regeln/bei-modell-runner-und-pruefer-wahl/feedback_papier_hintergrund_kleine_modelle_2026-10-10.md`). Was die Engine steuert, ist die Schwere der Aufgabe: Persona-, Architektur- und Konzept-Arbeit braucht Reasoning-Tiefe, Auditor-Routine, Mini-Wellen und Mechanik brauchen Form-Disziplin und Reichweite, keine Tiefe.

**Why:** Wellen unterscheiden sich in Reasoning-Schwere — die Anforderung, nicht ein fester Modellname, wählt den Runner (`AGENTS.md` Arbeitsmodus, Runner-Wahl).

Das Pattern ist orthogonal zu allen Disziplin-Regeln (Anti-Pflaster, Audit-Tor `WFB-AUDIT-02` bei Kern-Audit-Auslöser — kein Audit für reinen Stand-Nachzug, Kern `AGENTS.md` §„Prozess-Gates (P1 — zwingend am Trigger; Skript-Moment siehe Skript-Kette unten)“ —, Brief-Build) — die bleiben absolut, das Modell wird nur an die Aufgaben-Schwere angepasst.

**How to apply:**

### Anforderungs-Profil je Welle-Typ

| Welle-Typ / Klasse | Anforderung an den Runner |
|---|---|
| Hauptchat-Router (dieser Chat) | Reasoning-zentral, Multi-Domain, kreative Entscheidungen |
| Persona-Bau Klasse 3 (Hauptagent-Persona, Spezialist voll) | Sprachliche Tiefe, Direktiven-Konsistenz, Kreativ-Bezug |
| KONZEPT-Bau Klasse 4 (Architektur-Vorabklärung) | Konsequenz-Räsonnement |
| Tool/Backend-Code Klasse 3 (neue Tools, Multi-File) | Cross-Domain-Reasoning, Schema-Konsistenz |
| Recherche-Subagent (Capabilities, API-Doku) | Erste-Hand-Lesen + Zusammenfassung; Tiefe, wenn Bewertung dazukommt |
| **Block-Audit (Audit-Tor `WFB-AUDIT-02`)** | Disziplin-Anwendung, kein tiefes Reasoning nötig; Audit bei Kern-Auslöser nach `regeln/bei-modell-runner-und-pruefer-wahl/feedback_papier_hintergrund_kleine_modelle_2026-10-10.md` |
| **Mini-Welle Klasse 0 (PERSONA_FILE-Switch)** | 1-Zeilen-Edit, Form-Disziplin reicht |
| **Pre-Welle-Cross-Grep durch Subagent (4 Greps + Tabelle)** | mechanisch, Schema folgt |
| **Tier-1-Pre-Live-Smoke (8 Sandbox-Checks)** | Schema-Smoke, deterministisch |
| Bestand-Code-Read (Doppelpack-B vor Konzept) | Lese-Aufgabe + Befund-Tabelle |
| **Reine Inventar-/Grep-Tasks ohne Edits** | mechanisch, keine Interpretation |
| **Bericht-Format-Verifikation (Limit-Check post-hoc)** | reine Form-Prüfung |

### Wann ESKALIEREN auf höheres Modell

Sub darf jederzeit per 🟡 melden: „Aufgabe braucht Reasoning das mein Modell nicht liefert." Router eskaliert dann auf höhere Klasse.

**Konkrete Eskalations-Trigger auf einen schwereren Runner:**
- Persona-Verschärfung wo Wording-Nuance entscheidet
- Anti-Pflaster-Diagnose wenn die Wurzel mehrere Schichten tief liegt
- Architektur-Konflikt zwischen Direktiven (Brief vs. Manifest vs. Memory)
- Kreative Entscheidung (Stil, Direktiv-Wording, Beispiel-Wahl)

**Konkrete Eskalations-Trigger von einem leichten auf einen mittleren/stärkeren Runner:**
- Greps liefern unerwartete Treffer die Klassifikation brauchen
- Tabellen-Cross-Check legt Inkonsistenzen offen die Beurteilung brauchen

### Wann NICHT eskalieren

- „Sicherheitshalber" — wenn Aufgabe mechanisch ist, bleibt sie mechanisch
- Routine-Audit ohne 🟡-Befund — Disziplin-Anwendung, kein schwerer Runner nötig; die Wahl trifft die Engine; Stand-Nachzug klein und audit-frei
- Form-Disziplin-Anwendung (Limit-Check, Pflicht-Lese-Bestätigung-Verifikation) — leichter Lauf, Form-Disziplin reicht

### Subagent-Brief-Klausel

Brief nennt die Anforderung, nicht das Modell:
```
Runner-/Modell-Wahl: über die Auswahl-Engine; Anforderung dieses Laufs: <z. B. Disziplin-Anwendung, kein tiefes Reasoning>.
Bei Reasoning-Bedarf, den der zugewiesene Runner nicht liefert → 🟡 STOP, Router eskaliert.
```

### Mechanik beim Dispatch

Für Pläne, Konzepte, Regeltexte, Papier mit neuem Inhalt, Prüfung und Bau wählt weiter die Auswahl-Engine; eine Abweichung ist eine Eskalation (🟡), kein stiller Override. Ein Model-Frontmatter eines Plugin-Subagents ändert daran nichts: das Modell wird im Aufruf ausdrücklich gesetzt (Kern `AGENTS.md` §„Helfer und Modell“: „ihr Modell immer ausdrücklich gesetzt“); im Repo trägt kein Agent in `.claude/agents/` ein Model-Frontmatter (`grep -in model .claude/agents/*.md`: 0 Treffer). Beim eingebauten Helfer des Werkzeugs wird das Modell immer ausdrücklich gesetzt, nie vom Router geerbt; für einfache Aufgaben ein kleines, schnelles Modell aus der Modell-Liste der Engine. Lässt ein Werkzeug die Modellwahl dort nicht zu, läuft die einfache Aufgabe über `scripts/cli_adapter.py`. Details: `regeln/bei-modell-runner-und-pruefer-wahl/feedback_papier_hintergrund_kleine_modelle_2026-10-10.md`.

### Mess-Stab

**Vor jedem Subagent-Dispatch:** „Was ist die schwerste Reasoning-Operation in dieser Welle?" Die Antwort gehört als Anforderung in den Brief — die Runner-Wahl selbst macht die Auswahl-Engine (`AGENTS.md` Arbeitsmodus). Mechanische Disziplin-Anwendung und Form-Verifikation sind leichte Läufe; Persona-Wording, Architektur-Konflikt und Kreativ-Entscheidung brauchen einen schweren Runner.

### Verwandte Memories + Regeln

- `feedback_brief_kompaktheit.md` — Brief-Kompaktheit-Pattern bleibt unabhängig vom Modell
- `feedback_effizienz_disziplin.md` — Bauklassen-Logik ergänzt um Modell-Mix
- `BAUKLASSEN.md` — bleibt autoritativ für Mechanik, Modell-Wahl ist orthogonale Layer (nachgeordnet zum Kern: „Bei Widerspruch gilt der Kern“, `BAUKLASSEN.md` Kopf)

**Herkunft (ungeprüfte Praxis, 2026-05-05):**
Workflow-Optimierungs-Welle 2026-05-05 (PROT_2026-05-05 Welle 16): Token-Audit; Modell-Mix als Hebel #6 bei Auditor-/Mini-Wellen ohne Disziplin-Verlust verankert.
Aus dem Regelteil hierher verschoben, Zeile der Liste „Verwandte Memories + Regeln“: „Archiv-Lehre 11i Punkt 8 (`regeln/_archive/STRATEGIE_HINWEISE_ARCHIV.md`) — verwies auf diese Regel“
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Ausnahme (c)): „, _BLOCK_FILES-Eintrag“ (`_BLOCK_FILES` gibt es im Repo nicht, `git grep` über `scripts`, `agents`, `.opencode`, `.claude`, `config`, `docs/tech`, `tests`: nur eine Archiv-Fixture) · „safe_file_ops“ in der Liste der Disziplin-Regeln (keine Regel dieses Namens unter `regeln/` außer in Herkunfts-Blöcken).
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:82 @ ed0034cdf1` („gleichberechtigt in der Kandidaten-Menge“), alter Wortlaut: „Helfer immer, bevorzugt über `scripts/cli_adapter.py` (`build.py` für Datei-Bau); der eingebaute Helfer ist erlaubt, sein Modell wird immer ausdrücklich gesetzt;“
Abgelöst am 2026-12-02 (W8), Grund: „Auditor-Pflicht“ nannte den Prüfweg nicht und ließ die Ausnahme des Kerns aus (`AGENTS.md:90 @ ae4eb260e0`: kein Audit für reinen Stand-Nachzug; Pflicht-Weg ist das Audit-Tor `WFB-AUDIT-02`, `ks-code-auditor` nur Zusatz, `regel_audit_tor_landung_abschluss:17`), alter Wortlaut: „(Anti-Pflaster, Auditor-Pflicht, Brief-Build) — die bleiben absolut,“
Zusatz am 2026-12-02 (W8), Grund: `BAUKLASSEN.md` Kopf nennt sich nachgeordnetes Hilfsmittel („Bei Widerspruch gilt der Kern“); Klammer an die Zeile „bleibt autoritativ für Mechanik“ angefügt, kein Satz ersetzt.
Abgelöst am 2026-12-02 (W8), Grund: F6/K: der Satz stand neben „Modell immer ausdrücklich gesetzt“ in derselben Zeile und widersprach dem Kern (`AGENTS.md:81 @ ad0999756e`); Messung: `grep -in model .claude/agents/*.md` gab 0 Treffer; alter Wortlaut: „Plugin-Subagent-Defaults mit eigenem Model-Frontmatter werden von der Werkzeug-Mechanik respektiert.“
Abgelöst am 2026-12-30 (#3639 W-AR-7), Grund: die Auditor-Rolle liegt im Archiv des Papier-Repos, Prüfweg nach dem Bau ist das Audit-Tor `WFB-AUDIT-02`; alter Wortlaut: „**Block-Auditor (`ks-code-auditor`)**“
