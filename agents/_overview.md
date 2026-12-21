# KS Subagent-Overview — Router-Lookup

**Status:** Aktive Rollen: Code-Auditor und Recon-Fleet. Die sechs App-Rollen (Backend-Generation, Regie-Agent, Knowledge-Personas, DNA-System, Cutter-Resolve, Dossier-Composite) sind seit W-ABBAU-8 aus diesem Repo entfernt. Restliche Domänen (Quality-Stats, Story-Pipeline, Graph) bedarfsgetrieben beim ersten echten Auftrag.
**Letzte Anpassung:** 2026-04-21 (Phase-1-Learnings eingearbeitet) · W-ABBAU-8 (App-Rollen entfernt) · 2026-06-12 (SYS-DISPATCH-01: nativer `subagent_type`-Dispatch seit SYS-07, Cowork-`general-purpose`-Mechanik als Historie markiert)

Diese Datei ist der Lookup für den Router (Hauptchat). Bei jedem nicht-trivialen User-Auftrag: Domain identifizieren, die zuständige `ks-<domain>`-Rolle wählen. **Helfer immer; eingebauter Helfer erlaubt, sein Modell immer ausdrücklich gesetzt** (Aufgaben-Zuordnung und Detail: `regeln/bei-modell-runner-und-pruefer-wahl/feedback_papier_hintergrund_kleine_modelle_2026-10-10.md`): **Der Runner der Rolle wird über die Auswahl-Engine gewählt (`SYS-BAUMODELLWAHL-01` Welle B), nicht mehr fest nativ:** **Fremd-CLI, wo der Runner die Aufgabe kann** (Bau über `build.py --cli/--model`, Nicht-Bau-Rollen über `cli_adapter.py run --rolle` auf OpenCode) — **nativ (`Agent(subagent_type: "ks-<domain>")`) nur bei harness-gebundenen Aufträgen** (Claude-eigene Werkzeuge: MCP/Browser/bestimmte Skills) Die `ks-*`-Agents sind seit SYS-07 eine **native Registry** — Persona + Tool-Rechte (inkl. read-only bei `ks-code-auditor`) trägt der Agent **selbst**; KEIN Persona-Einpacken in den Prompt, KEIN `general-purpose` für Domänen-/Review-Rollen. `general-purpose` nur für echte Generik (Recherche/Bulk-Read ohne zuständigen Fach-Agent).

## Technischer Hintergrund
**Aufruf-Mechanik (seit SYS-07 nativ; Runner-Wahl seit `SYS-BAUMODELLWAHL-01` Welle B):** Claude Code kennt die `ks-*`-Agents aus `.claude/agents/` im Repo als echte Subagents. **Wo der native (Claude-)Runner zieht** — harness-gebundene Aufträge — ruft der Router `Agent(subagent_type: "ks-<domain>")` und übergibt **nur den Job** als `prompt` (Welle-Kontext, Frage-Achsen, Bericht-Format) — Persona + Tool-Rechte (read-only bei Auditor) kommen aus dem registrierten Agent selbst. **Wählt die Engine einen Fremd-Runner**, läuft dieselbe Rolle über ihre `.opencode/agent/<rolle>.md`-Spec auf dem gewählten `(cli,model)` (Bau: `build.py`; Nicht-Bau: `cli_adapter.py run --rolle`) — der native Weg wird vom **Standard** zum **Filter-Fall**, nicht abgeschafft. Helfer immer; eingebauter Helfer erlaubt, sein Modell immer ausdrücklich gesetzt. Das Manifest wird **nicht** in den Prompt gepackt; der Sub liest seine Spec selbst. Kontextisolation greift identisch (eigenes Fenster, eigene Tools, nur Bericht kommt zurück).

**Historie (Cowork-Ära, überholt):** Vor der nativen Registrierung las die Harness `agents/*.md` nicht als Subagent-Registry → der Router rief `general-purpose` mit eingepackter Persona ("Du agierst als ks-X…"). Seit SYS-07 obsolet. Review-Rollen-Spezifik: Kontra-Prüfung (`WFB-KONTRA-01`) + zwei Plan-Gegenchecks von freigegebenen Prüfern aus zwei Familien (`WFB-PLAN-01`), `regeln/bevor-ein-bau-plan-an-hans-geht/regel_plan_gegencheck_ablauf_2026-11-15_ticket-1978.md`.

## Router-Regeln

**Zentrale Regel — Keine Router-Code-Änderungen (gültig ab 2026-04-21):**

Der Router (Hauptchat) schreibt oder editiert **keine Code-, Prompt-, YAML-, Config- oder sonstigen Projektdateien mehr**. Ausnahmslos jede Änderung — egal wie klein — geht an einen Subagent. Auch 2-Zeilen-Fixes, offensichtliche Alignments, Typo-Korrektionen. Die Mini-Bau-Kategorie existiert nicht mehr.

**Was bleibt Router-Aufgabe (zählt nicht als "Bauen"):**
- Eigenes Memory updaten (dieser Chat's Kontext)
- Kommunikation und Absichts-Sätze bleiben; Papier-Nachzug geht an Hintergrund-Helfer
- Aktualisierung der Subagent-Manifeste beauftragen und abnehmen (nur Struktur/Governance, nicht Project-Code); geschrieben wird sie von einem Helfer (Modell nach Auswahl-Engine, weil Manifest-Inhalt Regeltext ist)
- Subagent-Orchestrierung bei Cross-Domain-Changes

**Subagent-Aufruf:** Jede Projekt-Änderung. Helfer an getrennten Dateien parallel; gemeinsame Schnittstelle vorher festlegen; abhängige Schritte nacheinander — Router orchestriert.

**Code-Auditor-Trigger:** Audit-Auslöser nach Kern; reiner Stand-Nachzug ausgenommen. Standard-Cases (einzelne Datei, Single-Domain): schnelle Stichprobe. Kritische Cases (Persona-Touch / Knowledge+injection_registry-Touch / pipelines.yaml-Touch / Cross-Domain): vollständige Konsistenz-Prüfung. Ohne grünen Auditor-Bericht gilt nichts als deploybar.

**Brief-Build-Pflicht (gültig ab 2026-04-26):**

Vor jedem Subagent-Dispatch baut der Router den Brief nach `regeln/bevor-ein-subagent-gebrieft-wird/regel_brief_bau_ablauf_bericht_2026-11-15_ticket-1978.md` (in Claude Code über den Zeiger-Skill `ks-brief-build`) — auch wenn Hans nicht explizit „Brief mir den Subagent" sagt. Brief-Build ist Router-Pflicht, kein User-Trigger.

**Workflow-Pflicht-Reihenfolge:**
1. Hans gibt Bauauftrag (z.B. „bau X", „fix Y", „erweitere Z")
2. Router identifiziert Domain via Domain-Lookup-Tabelle (siehe unten)
3. Router ruft `ks-brief-build` auf — Skill liefert vollständigen Briefing-Text
4. Router dispatcht Subagent mit dem Briefing-Text als `prompt`
5. Subagent baut, Auditor prüft (Audit-Auslöser nach Kern; reiner Stand-Nachzug ausgenommen; siehe Code-Auditor-Trigger)

Dispatch ohne Brief-Build = 🔴 FAIL im Auditor-Bericht. Volltext der Regel: `regeln/bevor-ein-subagent-gebrieft-wird/feedback_brief_build_pflicht.md`.

**Workflow-Skills (zusätzlich zum Subagent):** Wenn der Auftrag in ein bekanntes Muster fällt wird der passende Workflow aus `workflows/` (relativ zum Projektordner) mitgeliefert; derzeit sind keine Workflows hinterlegt.

## Domain-Lookup-Tabelle

| Domain | Manifest | Trigger-Keywords | Status |
|---|---|---|---|
| **Code-Auditor** | `ks-code-auditor.md` | — (Router ruft auf Trigger) | **Aktiv** |
| **Review-Bot** (Konto `ks-review`; kein Router-Dispatch, Wecker ist das Tor `scripts/review_lage.py`) | `docs/worker/bots/ks-review.SOUL.md` | — (Anträge über `scripts/review_antrag.py einreichen`) | **Im Bau** (SYS-REVIEWBOT-01 B3; Betrieb erst nach B4/B5) |

## Rollen-Index

Jede Rolle hat **eine** kanonische Spec in `.opencode/agent/<rolle>.md` (Ausnahme Orca-Bots: `docs/worker/bots/<name>.SOUL.md`) — und **die Datei ist die Rolle**: Kopfzeilen tragen Zweck, Betriebsart (`mode: all`, sonst nicht per Namen startbar) und Rechte, der **Dateikörper ist der Auftrag**. Damit startet ein Werkzeug eine Rolle beim Namen (OpenCode: `--rolle <name>` an `cli_adapter.py`/`build.py`); für Claude Code liegt pro Rolle nur ein dünner **Adapter** in `.claude/agents/ks-*.md` (eigenes Frontmatter + Pointer hierher). Wer gegen das Repo arbeitet, liest die Spec in `.opencode/agent/` (Orca-Bots: `docs/worker/bots/<name>.SOUL.md`).

> **Kopfzeilen sind werkzeug-spezifisch, nicht neutral** (gemessen 2026-07-30): OpenCode erwartet Rechte im `permission`-Feld und die Werkzeug-Liste als Objekt; Claudes Komma-Form `tools: Read, Grep, …` lässt OpenCode die Datei **ablehnen**. Eine gemeinsame Datei für beide Werkzeuge ist deshalb nicht möglich — der Adapter in `.claude/agents/` bleibt. **Neutral ist der Körper**, nicht der Kopf.

| Rolle | Spec | Aufgabe |
|---|---|---|
| `_overview` | `agents/_overview.md` | Router-Lookup: Domain → zuständige Rolle + Cross-Cuts |
| `_subagent_briefing_reminder` | `agents/_subagent_briefing_reminder.md` | bindende Bau-Verhaltensregeln vor jedem Code-Write |
| Code-Auditor | `.opencode/agent/ks-code-auditor.md` | Post-Bau-Prüfung (read-only) |

### Recon-Fleet (SYS-RECON-01 — IST-Grounding vor Bau, read-only, ein Späher = eine Rolle)
| Rolle | Spec | Aufgabe |
|---|---|---|
| Recon Abhängigkeit | `.opencode/agent/ks-recon-abhaengigkeit.md` | findet Aufrufer/Bruch-Kandidaten vor einem Touch |
| Recon API | `.opencode/agent/ks-recon-api.md` | prüft Provider-Vertrag dreischichtig (lokal → live-Doku → Diff+Frische) |
| Recon Direktiven | `.opencode/agent/ks-recon-direktiven.md` | findet wörtlich, was zu einem Thema entschieden ist + welche P0/P1-Regel gilt |
| Recon Empirie | `.opencode/agent/ks-recon-empirie.md` | misst selbst: Test grün? Zahl frisch? Pins synchron? |
| Recon Existenz | `.opencode/agent/ks-recon-existenz.md` | prüft schichtübergreifend, ob Fähigkeit/Slot/Feld schon existiert |
| Recon Historie | `.opencode/agent/ks-recon-historie.md` | findet via Git+Archiv, ob etwas schon versucht/verworfen wurde + warum |
| Recon Kartograph | `.opencode/agent/ks-recon-kartograph.md` | kartiert, welche Pipelines/Fähigkeiten in einer Domäne existieren |
| Recon Schema | `.opencode/agent/ks-recon-schema.md` | liefert echte Feld-/Endpoint-/aktive-Persona-Namen aus der Quelle |

## Infrastruktur (selten Änderung-Kandidat)
`server.py`, `config.py`, `utils.py`, `integrity_check.py`, alle Build-/Snapshot-Skripte. Zu quer mit allem verwoben für eigene Domain. **Falls Änderungen nötig:** Auch diese gehen an einen Subagent, nicht zum Router-Mini-Bau. Die Dateigruppe ist komplex genug dass sogar kleine Änderungen Abhängigkeitsketten triggern können — zu teuer für Router-Context.

## Reporting-Format (gilt für alle Subagents)

Jeder Subagent-Bericht enthält am Ende:

```
## Bericht
- **Was geändert:** [kurz]
- **Dateien:** [Liste mit Pfaden]
- **Cross-Cuts entdeckt:** [ja/nein, wenn ja: welche Domains]
- **Regeln verletzt:** [keine / Liste]
- **Offene Punkte:** [was konnte nicht erledigt werden und warum]
- **Risiken:** [was könnte brechen]
- **Bereit für Auditor:** [ja / nein — warum]
```

Der Hintergrund-Helfer übernimmt Was, Warum, Dateien, Offen als Stand ans Issue; keine Bericht-Vollabschrift.

## Externe System-Anbindung — Capabilities zuerst (ergänzt 2026-04-21 nach Grading-SOP-Umbau)

**Regel:** Bevor eine Persona, ein Tool oder eine Bridge für ein externes System (DaVinci Resolve, Topaz, Kling, etc.) entworfen wird, **verifiziere welche API-Pfade realistisch existieren**. Recherche über offizielle Doku und Community-Projekte (GitHub, Foren) ist Pflicht — nicht Annahmen aus Erfahrung oder aus ähnlichen Systemen.

**Warum:** Persona-Parameter müssen sich am API-Vokabular orientieren, nicht umgekehrt. Wenn die Persona eine Parameter-Sprache liefert die das Zielsystem nicht nimmt (Beispiel: Lift/Gamma/Gain-Output für Resolves Color Page, die aber keine Python-Setter für Primary Wheels hat), entsteht eine Scheinschicht, die den Bug erst beim Live-Test zeigt. Der Fix ist dann ein struktureller Rewrite (Persona-Version, Tool-Schema, Bridge, Frontend — alles parallel).

**Wann anwenden:**
- Neue externe Anbindung (erstmaliger Kontakt mit einem SDK/Provider/Tool)
- Größere Erweiterung einer existierenden Anbindung (z.B. von "Upscale" auf "Color-Grading" im selben Tool)
- Wenn eine API-Funktion in der Planung vorkommt deren Signatur wir nicht aus dem eigenen Code kennen

**Wie:**
1. Router delegiert **vor** Persona/Bridge-Design einen Recherche-Auftrag (typisch an `claude-code-guide`)
2. Recherche liefert: existierende API-Methoden, deren Signaturen, Capability-Grenzen, Community-Evidence für funktionierende Wege
3. Erst auf Basis dieses Befunds wird das Persona-Schema und die Bridge-Architektur gebaut
4. Die Recherche landet als Dokument an einem **versionierten** Ort als `REFERENZ_<system>_api_capabilities.md` (Doc-Typ Referenz, `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_ziel_karte_beispiele_abnahme_2026-11-15_ticket-1978.md` §Referenz-Doc) — dient als bindende Referenz wie das Schnittstellen-Schema, gehört deshalb in den versionierten Ort. **Nicht** `plan/temp_reports/`: das ist seit SYS-REPO-RUNTIME-01/A2 ein gitignorierter Wegwerf-Ort (`.gitignore:97`); neue Dateien dort reisen nicht mit, verfolgt bleiben nur die Alt-Dateien

**Was das Scheitern-Muster konkret war:** Beim ersten Grading-Bau wurde die Persona in LGG (Lift/Gamma/Gain) formuliert, die Bridge mit `SetProperty("Lift", ...)`-Aufrufen gebaut. Der Bau war intern konsistent (Auditor 🟢), ging aber an der Resolve-API vorbei. Recherche hätte ergeben: Primary Wheels sind read-only, der funktionierende Weg ist `SetCDL` mit SOP-Parametern. Kompletter Rewrite von Persona v1 → v2, Bridge-Methode, Frontend-UI, Tool-Schema — alles weil die Capabilities nicht vorab verifiziert wurden.

## Schnittstellen-Schemas bei Parallel-Delegation (ergänzt 2026-04-21 nach Grading-Bauphase)

**Regel:** Wenn zwei Subagents parallel an verschiedenen Enden einer Schnittstelle bauen (Beispiel: einer baut JSON-Output einer Persona, der andere den Parser der diesen Output liest), muss der Router das **Schnittstellen-Schema wörtlich festlegen** und beiden als Auftrags-Bestandteil mitgeben — typischerweise als zentrales Schema-Dokument an einem **versionierten** Ort (Doc-Typ Referenz, `regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_ziel_karte_beispiele_abnahme_2026-11-15_ticket-1978.md` §Referenz-Doc; versioniert, weil bindend). **Nicht** `plan/temp_reports/`: seit A2 gitignorierter Wegwerf-Ort (`.gitignore:97`).

**Warum:** Parallel laufende Subagents wissen nichts voneinander. Jeder baut logisch konsistent für sich selbst, aber potenziell inkompatibel zum anderen. In der Grading-Bauphase produzierten zwei parallele Subagents einen Schema-Mismatch mit 4 Divergenzen (Wrapper-Struktur, Node-Identifier, Wheel-Kanal-Namen, Contrast-Format). Der Auditor hat das erwischt, aber eine Fix-Runde war nötig.

**Wann anwenden:**
- Persona-Output + Code-Parser
- Backend-Endpoint + Frontend-Client
- Tool-Spec + Tool-Handler
- Bridge-Funktion + REST-Route
- Jeder Fall wo zwei Subagents an gegensätzlichen Seiten einer API arbeiten

**Wie:** Router schreibt vor Delegation das Schema-Dokument. Beide Subagent-Aufträge enthalten:
1. Expliziter Verweis auf das Schema-Dokument ("Lies zuerst: `<Referenz-Ort>/REFERENZ_<schema>.md`")
2. Hinweis "Dieses Dokument ist bindend. Bei Widersprüchen zu anderen Annahmen gewinnt das Schema."
3. Kurz-Tabelle der kritischen Felder im Auftrag selbst (für Redundanz)

**Ohne Schema-Vorgabe:** Getrennte Dateien erlauben Parallel-Helfer; bei gemeinsamer Schnittstelle ist deren vorher festgelegter Vertrag Pflicht.

## Pflicht-Reminder bei jedem Subagent-Briefing (verankert 2026-04-22)

Bei jedem Subagent-Auftrag den der Router formuliert, muss der **Pflicht-Reminder `agents/_subagent_briefing_reminder.md`** als bindende Referenz mitgegeben werden — neben Schema-Dokument und Domain-Manifest.

**Hintergrund:** In Block-2.2-Bauphasen wurden 5+ Selbstmacht-Verstöße beobachtet — Subagents bauten Magic-String-Defaults, Coalescing-Patterns und Helper-Funktionen mit internem Default ein, trotz expliziter Direktive. Auditor erwischte sie nachträglich, aber das kostete Korrektur-Runden. Die zentrale Reminder-Datei + Verweis in jedem Manifest soll das verhindern.

**Konkret im Subagent-Auftrag:**
```
Bindende Referenzen:
- Manifest: .opencode/agent/<domain>.md
- Schema: <Referenz-Ort>/REFERENZ_<schema>.md
- Pflicht-Reminder: agents/_subagent_briefing_reminder.md  ← MUSS jedem Briefing dazu
- Regeln: `regeln/bei-skript-und-pruefer-bau/feedback_fallback_philosophie.md`
```

Auditor (`ks-code-auditor.md` Check 10) prüft Verstöße als 🔴 FAIL.

---

## Berichts-Anhänge (ergänzt 2026-04-21)

Wenn ein Subagent-Bericht wörtlichen Text enthalten würde (Persona-Diffs, Knowledge-Blöcke, größere Code-Snippets, mehrere hundert Zeilen Details), schreibt der Subagent den Detail-Text in:

`_runtime/<auftrag_slug>_<datum>.md`

und referenziert die Datei im Bericht. So bleibt der Router-Kontext schlank.

**Wegwerf-Charakter:** `_runtime/` (am Wurzel-Ordner des Arbeitsbaums) ist **unversioniert** — nichts dort ist Beleg, und nichts dort überlebt zwangsläufig bis morgen (Zweck-Beschreibung: `docs/tech/LIESMICH_runtime.md`). Es gibt **keine Aufräumpflicht am Session-Ende mehr**: Der Ort wird gar nicht erst mitversioniert, und die maschinelle Bereinigung ist als eigene Welle (A5) vorgesehen. **Was Beleg sein soll, gehört woanders hin** — ein bindendes Urteil, ein Vertrag oder ein Schema wird **wörtlich** in das Plan-, Konzept- oder Protokoll-Dokument der Welle übernommen; nur diese Fassung überlebt.

*(Geändert 2026-08-06, SYS-REPO-RUNTIME-01/A1. Der alte Wortlaut wies auf einen Ordner im Repo-Wurzelverzeichnis, den es physisch nicht gibt und der ohnehin ignoriert ist — und verlangte eine Aufräumpflicht, die seit Monaten wirkungslos war, weil jede Datei einzeln bewertet werden musste.)*

**Diese Regel ist Teil jeder Subagent-Persona** — in den Rollen-Manifesten ist sie als eigene Sektion "Berichts-Hygiene" verankert. Neue Domain-Manifeste müssen diese Sektion ebenfalls enthalten.
