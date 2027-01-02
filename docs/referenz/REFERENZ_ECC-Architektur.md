# ECC — Referenzarchitektur (read-only Spiegel)

> ⬆ **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md)

> **Status:** Referenz-Doku, kein Bau-Dokument. **read-only — kein Install/Import/Merge/Hook-Aktivierung.**
> ECC wird laut RENOVATION_PLAN §2.6.3 **bei jedem Sicherheits-/Struktur-Ticket als Grundlage konsultiert** (just-in-time Look-in). Diese Datei ist der sichtbare Anker dafür + das Konsultations-Log.

## Quellen (kanonisch, von Hans 2026-06-11)

| Link | Was es ist |
|---|---|
| https://github.com/affaan-m/ECC | **ECC = „Everything Claude Code"** (Autor affaan-m). Die industrialisierte Mega-Version unseres eigenen Systems: 64 Agenten · ~262 Skills · 84 Commands · Auto-Skill-Generierung · Cross-Harness-Adapter (Claude Code / OpenCode / Codex / Cursor / Antigravity). |
| https://nevercodealone.de/de/glossare/ki-tools-2026/everything-claude-code-ecc-skills-claude-code-opencode-2026 | **NCA-Glossar (Roland Golla / NeverCodeAlone)** — erfahrener Praktiker, Tipps zur Nutzung/Reduktion von ECC. Inspiration, kein Paket. |

**Haltung:** beide Autoren haben deutlich mehr Claude-Code-Erfahrung als wir → **als Inspiration extrem relevant**, aber ECC ist selbst die Krankheit, die wir kurieren (Bloat). Wir **stehlen Schnitte, übernehmen kein Paket.**

## ECC-Grundgerüst (Struktur)

```
agents/ skills/ commands/ legacy-command-shims/ hooks/ scripts/ rules/
.claude-plugin/ .cursor/ .codex/ .opencode/ mcp-configs/ contexts/ tests/
```
Hook-Verdrahtung in `hooks/hooks.json`; Hook-Skripte in `scripts/hooks/` (Node.js, cross-platform).

## Geheimnis-Schutz in ECC — verifiziert gegen die echten Dateien (SYS-02-Look-in, 2026-06-11)

> ⚠️ **Verifikations-Lehre:** Die ECC-README/Übersicht behauptete einen Claude-Code-PreToolUse-`.env`-Lese-Block. Gegen die **echten Dateien** geprüft stimmt das **nicht** — der Datei-Lese-Block ist Cursor-only. Belege unten. (Schwester-Disziplin: Behauptungen vor Übernahme verifizieren.)

| Schicht | Wo (verifiziert) | Mechanismus | für uns? |
|---|---|---|---|
| **1. Datei-Lese-Block** `.env`/`.key`/`.pem`/`credentials` | **nur Cursor-Adapter** `.cursor/hooks.json` → `before-tab-file-read.js` (`beforeTabFileRead`) | Block vor Tab-Lesen | **Konzept + Block-Set** stehlen; Claude-Code-Wiring selbst bauen (CC kennt `beforeTabFileRead` nicht). |
| **1b. CC-Security-Hook** | `.claude/settings.json` Matcher `Bash\|Write\|Edit\|MultiEdit` → `scripts/hooks/insaits-security-monitor.py` | PreToolUse, `sys.exit(2)` bei `CRITICAL`, Feedback nach stdout | **Wiring-Muster + `exit 2`** stehlen; aber zielt auf Bash/Write (nicht Read) **und braucht externes `insAItsMonitor`-SDK** → NICHT 1:1 übernehmen. |
| **2. Prompt-Sanitizer** | `beforeSubmitPrompt` | Secret-**Muster** (`sk-`, `ghp_`, `AKIA`) in Eingaben | **= Vorbild SYS-03a** (bereits gebaut). |
| **3. AgentShield** | `/security-scan` | Statik-Scanner, 102 Regeln, 14 Secret-Muster, CI-fähig `exit 2` | breiter Config-Audit → vgl. geparktes SYS-SAAS-SEC-001. |

**Weitere Hook-Events:** `beforeShellExecution` (Git-Push-Review → SYS-03-nah) · `beforeMCPExecution` (MCP-Audit).

**Lehre für SYS-02-deny (B = Hook-Weg, Hans-Go 2026-06-11):** ECC liefert das **bestätigte Konzept** (PreToolUse + `exit 2` + Block-Set `.env/.key/.pem/credentials` + Verdrahtung in `.claude/settings.json`), aber **keine 1:1-Vorlage für Claude Code** (Read-Block ist Cursor-only, CC-Hook braucht Fremd-SDK). → Wir bauen **selbst, stdlib-only**: nativer Read-Block (Deny) + Bash-Kanal-Hook (`exit 2`, fail-open). Defense-in-Depth wie ECC, aber ohne Fremd-Abhängigkeit.

## NCA-Praktiker-Tipps (Golla)

- **Erst voll installieren, dann gezielt zurückbauen** auf wirklich genutzte Skills/Rules (Profile: minimal/core/developer/full).
- **Kontext-Bloat tötet Leistung** — zu viele Rules verschlechtern den Agenten nach ~20 min; nur sprach-spezifische Rules laden.
- **Hook-Strenge zur Laufzeit** steuern: `ECC_HOOK_PROFILE=minimal|standard|strict`, einzelne Hooks via `ECC_DISABLED_HOOKS` abschalten — ohne Neuinstallation.
- **Skills chirurgisch einzeln kopieren** statt Voll-Verteilung (vermeidet Hook-Konflikte + Token-Verschwendung).
- **Integration sofort testen:** `/quality-gate` nach Installation.

## 5 stehlen / 5 ablehnen (aus §2.6.3)

**Stehlen:** kurzes Skill-Format (YAML + Ziel/Trigger/Stop) · blockierende Security-Hooks (`exit 2`) · DRY-Adapter (1 Logik, pro-Harness-Übersetzer) · selektive Installation/Profile · Antigravity-Adapter als Vorlage.
**Ablehnen:** 262-Skill-Katalog · Auto-Skill-Generierung (Bloat-Maschine) · 64-Agenten-Flotte · „alles"-Maximalismus · Auto-Instinct-Import.

## Retro-Check SYS-05 / SYS-07 / SYS-02b gegen ECC (read-only Look-in, 2026-06-11)

Der „1× Architektur-Pass" wurde **nachträglich** ausgeführt — SYS-05 + SYS-07 waren bei Ausführung schon gebaut (beide ✅ 2026-06-11) → **Retro-Verifikation gegen echte ECC-Dateien** (nicht README-Behauptungen; Lehre aus dem SYS-02-Übersicht-Irrtum).

| Achse | ECC (an echten Dateien verifiziert) | KS-Stand | Verdikt |
|---|---|---|---|
| **Skill-Format (SYS-05)** | Frontmatter nur `name`/`description`/`origin`; „When to Activate" + Checkliste als **Body-Sektionen**, kein `allowed-tools`/`trigger`/`stop` im Frontmatter (`skills/api-design/SKILL.md`) | Schlank-Skills: knappes Frontmatter + Trigger/Stop als Body | **✅ bestätigt.** ECC ist sogar leaner im Frontmatter → unsere Body-Trigger/Stop-Struktur deckt sich. Mini-Steal: `origin:`-Provenienz-Tag (C, geringer Nutzen bei Single-Origin). |
| **Agent-Least-Privilege (SYS-02b)** | **inkonsistent:** `code-reviewer.md` read-only `["Read","Grep","Glob","Bash"]` — aber `security-reviewer.md` trägt `["Read","Write","Edit","Bash","Grep","Glob"]` (Write/Edit trotz Prüfer-Rolle) | ks-code-auditor + ks-plan-skeptiker beide read-only `Read,Grep,Glob,Bash` | **✅ bestätigt + wir konsistenter.** Unsere Grant = exakt ECCs read-only-Muster; ECC selbst lässt einen Prüfer mit Schreibrecht stehen (genau der Smell, den SYS-02b geheilt hat). |
| **Portabilität/Namespace (SYS-07)** | 1 Quelle (`scripts/`, `skills/`, `agents/*.md`, `rules/common/`) + per-Harness-Adapter-Dirs (`.claude-plugin/`, `.cursor/`, `.codex/`…) + `adapter.js` (stdin-Transform); `plugin.json`: `agents`-Feld **nicht** unterstützt, `version` Pflicht, Felder müssen Arrays sein (`PLUGIN_SCHEMA_NOTES.md`) | `agents/<rolle>.md` = 1 Quelle, Plugin = dünner Adapter | **✅ bestätigt** (gleiche Architektur in klein). Steal: ECC-`adapter.js`-Muster = **direkte SYS-08-Vorlage** (Codex/Antigravity). Quick-Verify offen: unser `plugin.json` gegen ECCs Validator-Fallen (C). |
| **Schicht-Trennung (Architektur-Pass)** | Skills = primäre Workflow-Fläche (Neues landet hier zuerst); Commands = **Legacy-Kompatibilitäts-Schicht** (wird zurückgebaut); Agents = limitierte Delegation; Hooks dünn → referenzieren `scripts/` (keine Duplikat-Logik) | KS: keine Command-Schicht, Skills direkt; Hooks/Skills rufen Scripts (SYS-03/05) | **✅ bestätigt.** ECC behandelt Commands als Auslauf-Modell → validiert, dass KS keine separate Command-Schicht baut. „Hooks referenzieren Scripts" = genau SYS-03/05-Linie. |

**Netto:** Kein Rebau nötig — SYS-05/07/02b durch echten ECC-Vergleich bestätigt, bei SYS-02b sind wir **konsistenter als ECC selbst**. Vorwärts-relevant nur: ECC-`adapter.js` → SYS-08-Vorlage; `plugin.json`-Validator-Fallen → kleiner Quick-Verify (C-Beobachtung, Review 2026-09-08).

## Konsultations-Log (welches Ticket hat ECC herangezogen?)

| Ticket | ECC konsultiert? | Beleg / Anmerkung |
|---|---|---|
| **SYS-03a** Secret-Scanner | ✅ ja | `beforeSubmitPrompt`-Muster als Vorlage (sys03a_secret_scan_spec.md). |
| **SYS-02b** Agenten-Rechte | ✅ **nachgeholt 2026-06-11** | Retro-Check: ECCs read-only-Muster `Read,Grep,Glob,Bash` = exakt unsere Heilung; ECC selbst inkonsistent (security-reviewer mit Write/Edit). S. §Retro-Check. |
| **SYS-02-deny** Secret-Lese-Sperre | ✅ ja (diese Session 2026-06-11) | dieser Look-in → Mechanik-Entscheidung Deny-Liste vs. Hook+`exit 2`. |
| **SYS-05** Skill-Format | ✅ **Retro 2026-06-11** | ECC-Frontmatter (`name`/`description`/`origin`, Trigger im Body) bestätigt unsere Schlank-Struktur. S. §Retro-Check. |
| **SYS-07** Portabilität/Namespace | ✅ **Retro 2026-06-11** | ECC 1-Quelle+Adapter-Dirs bestätigt `agents/<rolle>.md`+dünner-Adapter; `adapter.js` → SYS-08-Vorlage. S. §Retro-Check. |
| **1× Architektur-Überblick** (Command/Skill/Agent/Hook/Script-Trennung + DRY-Adapter) | ✅ **2026-06-11 (nachträglich)** | ausgeführt als Retro-Check (5/7 schon gebaut); Vorwärts-Speisung jetzt nur SYS-08. S. §Retro-Check. |
| **SYS-PREFLIGHT-01** Plan-Start-Preflight (Doc-Gate Plan-Start) | ✅ ja (2026-06-22, Initiative-Öffnung) | `exit 2`-Block-Hook-Muster bestätigt als harte-Stufe-Vorbild (deckt sich mit `welle_claim_preflight`); ECC-Laufzeit-Strenge (`ECC_HOOK_PROFILE`/`ECC_DISABLED_HOOKS`) = Vorlage für „Präzision vor Härte" (Melder→Schranke ohne Code-Umbau). Konzept § ECC-Konsultation. |
| **SYS-ENF-01 W-ENF-1b** Persona-Schreib-Sperre (Shell-Kanal) | ✅ ja (2026-06-27, VOR Bau) | Bestätigt: PreToolUse-`exit 2`-Block auf Bash-Kanal + stdlib-only (ECC-CC-Hook `insaits-security-monitor.py` zielt auf `Bash\|Write\|Edit`, braucht aber Fremd-SDK → NICHT 1:1). `beforeShellExecution` (ECC) bestätigt Shell-Befehl-Inspektion als Muster. Mechanik = Spiegel des erprobten `secret_read_block.py`-Parsers (Tokenizer/Wrapper/Interpreter-Rekursion), nur Schreib- statt Lese-Erkennung. **Kein neuer Import.** |
| **SYS-ENF-01 W-ENF-1c** Persona-Shell-Scanner härten (Ein-Werkzeug) | ✅ ja (2026-07-01, VOR Bau) | Befund: `persona_write_block.py` (live) ist ältere Scanner-Kopie als der gehärtete `mainfolder_write_block.py`; beide duplizieren die Scanner-Logik. ECC-Relevanz **direkt einschlägig**: „**Hooks dünn → referenzieren `scripts/`, keine Duplikat-Logik**" (§Retro-Check, Schicht-Trennung) + „**DRY-Adapter: 1 Logik, pro-Harness-Übersetzer**" (§5-stehlen, Zeile 50) — bestätigen den Ein-Werkzeug-Weg (geteiltes Modul `_shell_write_scan.py`, Prädikat-parametrisiert) als ECC-konforme Wurzel. Die duplizierte Kopie ist genau der ECC-Smell (ECC lässt selbst Duplikate stehen → wir konsistenter). Kein neuer Import, stdlib-only, `exit 2`-Muster unverändert. |
| **SYS-ENF-01 W-ENF-2b** ID-Kollisions-Blocker (⛔ Welle entfällt) | ✅ ja (2026-07-01, Pre-Welle VOR Entscheidung) | Zwei ECC-Prinzipien direkt einschlägig: „**Hooks dünn → referenzieren `scripts/`, keine Duplikat-Logik**" (§Retro-Check Schicht-Trennung) + „**Melder → Schranke ohne Code-Umbau / Präzision vor Härte**" (SYS-PREFLIGHT-01-Linie, `ECC_HOOK_PROFILE`) — bestätigten den geplanten Weg A (bestehenden Melder als Engine hinter dünnen `exit 2`-Hook) als ECC-konform + objektiv baubar. **Ergebnis: Welle trotzdem NICHT gebaut** (Hans Weg C) — nicht wegen ECC/Machbarkeit, sondern **Proportionalität**: seltener + selbstheilender Fall, schwächster Enforcement-Kandidat. ECC-Lehre „Präzision vor Härte" stützt genau das (nicht jede objektiv-prüfbare Regel MUSS ein harter Block sein). Detektions-Lücke PC/C → Set-D-Board-Vorschlag. |
| **SYS-ENF-01 W-ENF-5** DOCGUARD-01 W1 → Delta-Gate (Check 17) | ✅ ja (2026-07-01, Pre-Welle VOR Entscheidung) | Zwei ECC-Prinzipien direkt einschlägig: „**Melder → Schranke ohne Code-Umbau / Präzision vor Härte**" (SYS-PREFLIGHT-01-Linie, `ECC_HOOK_PROFILE`) — das geplante **Delta**-Gate (234 Alt-Treffer grandfathered, nur netto-neuer Müll blockt) IST „Präzision vor Härte" in Reinform; + „**Hooks dünn → referenzieren `scripts/`, keine Duplikat-Logik**" (§Retro-Check Schicht-Trennung) — Gate nutzt einen aus Check 17 herausgezogenen geteilten Helfer als Engine, exakt wie das bestehende Vision-Anker-Gate `vision_anker_status` teilt. Beide bestätigen Weg A als ECC-konform. **Aber (wie W-ENF-2b): ECC-Konformität ≠ Baupflicht** — offene Pre-Welle-Fragen sind Proportionalität, Placement (Delta passt schlecht auf Claim-Moment → eher Abschluss/Edit-Zeit) + Cross-Set-Doc-Kultur-Autorität. Verdikt hängt an Codex-Direct-CLI + `ks-plan-skeptiker` (beide 2026-07-01 parallel gelaufen). |
| **SYS-PANEL-01** Bauplan-Wettbewerb + Judge | ✅ ja (2026-07-03, Konzept-Phase VOR Bauplan-Karte; read-only Scout-Sub gegen echte Repo-Dateien, Kern-Zitate vom Router stichprobenverifiziert) | **Kern-Befund = Null-Resultat:** ECC (67 Agents / ~277 Skills, an echten Dateien geprüft) hat **keinen** Plan-Wettbewerb „N konkurrierende Pläne → Judge/Votum → Sieger" — das Muster wäre KS-Eigenbau. Nächste Verwandte + Schnitte zum Stehlen: `skills/council` (3 Perspektiv-Subs + Hauptstimme, **bewusst OHNE Votum** — „The value is not unanimity. The value is making the disagreement legible before choosing"; dafür wertvoll: **Fresh-Subagent-Isolation** „fresh subagents with only the question and relevant context" = Anti-Anchoring → deckt exakt unsere Anonymisierungs-/Anti-Echo-Anforderung) · `skills/gan-style-harness` (getrennter Evaluator ≠ Selbst-Bewertung; **gewichtete Rubrik** 30/20/30/20 + Schwellwert) · `agents/agent-evaluator` (**Beleg-Pflicht-Scoring**: „Never assign score below 5 without evidence" → Vorbild für unsere 6-Punkte-Rubrik mit datei:zeile-Pflicht) · `skills/blueprint` (Plan-Format: Context-Brief/Task-List/Verification/Exit-Criteria → maschinenlesbarer Bauplan, loop-tauglich). **Nicht übernehmen:** GAN-Browser-Harness (Playwright, 5-15 Iterationen — für Text-Pläne übertrieben) · council as-is (kein Votum) · scholar-evaluation (forschungsgebunden). |
| **SYS-PLUGIN-REG-01** Plugin-Registrierung (Skills im Panel unsichtbar) | ✅ ja (2026-06-12, Plan-Schritt) | **nicht materiell relevant:** Desktop-App-interner Panel-Sync (Sync-Registrierung vs. Live-Scan), außerhalb ECCs Spiegel-Domänen (Skill-Format/Security-Hook/DRY-Adapter). Tangential geprüft: ECC-`plugin.json`-Schema (`version` Pflicht / Felder als Arrays, `PLUGIN_SCHEMA_NOTES.md`) — KS-Manifest schema-valide (`name`+`version` vorhanden) → **nicht** die Ursache. Wurzel bleibt Cache-Install-`installPath` (FINDING). |
| **SYS-NEUTRAL-ADAPTER-HARDENING** Hintergrundbau + Snapshot-Apply | ✅ ja (2026-07-14, vor Code-Bau) | Direkt einschlägig: ECCs bestätigtes **DRY-Adapter-Muster „eine Kernlogik, pro Harness dünner Übersetzer"** stützt einen gemeinsamen Lifecycle/Paket-/Apply-Kern mit nur backend-spezifischer Prompt-Zustellung. Bewusst abgelehnt: Dienst-/Agenten-/Skill-Bloat und Paketübernahme. ECC liefert keinen fertigen Job-Supervisor; Zustandsmaschine, Prozessidentität und Crash-Reconciliation bleiben KS-Eigenbau. |
| **W-NEU-CODEX-RAUS-1** Codex-Geister-Verweise aus Kern entfernen | ✅ ja (2026-07-29, Pre-Bau) | Zwei ECC-Prinzipien einschlägig: „**DRY-Adapter: 1 Logik, pro-Harness-Übersetzer**" (§5-stehlen) + „**Hooks dünn → referenzieren scripts, keine Duplikat-Logik**" (§Retro-Check). Codex-Ausgliederung zugunsten eines modellneutralen `gegencheck.py` IST genau das ECC-Muster (ein Adapter statt pro-Harness). Kernel-Verweis von toter `feedback_codex_zombie_recovery.md` auf lebenden `gegencheck.py` (WFB-AUDIT-02) = Quellen-Aktualisierung, kein Architektur-Bruch. git-restore-Anti-Pattern aus der Zombie-Datei vorher als allgemeingültige Regel ausgegliedert (`feedback_kein_git_restore_bei_fehler.md`). |

> **Prozess-Lehre + fester Loop-Schritt (2026-06-11):** Die „immer ECC konsultieren"-Disziplin lief bisher nur sporadisch (1× bei SYS-03a; SYS-05/07 wurden ohne ECC-Blick gebaut → nachträglicher Retro-Check). **Verankert als Pflicht-Zwischenschritt im Set-R-Loop:** `docs/renovation/referenz/REFERENZ_Renovierung-Rahmen.md` + `BAUPLAN_SYS-RENO-ROLLE-01` — bei jedem Sicherheits-/Struktur-Ticket ECC read-only konsultieren **und hier eintragen**, bevor gebaut wird. Das Log macht das Überspringen sichtbar.
