> ⬆ **Konzept:** [KONZEPT_SYS-NEUTRAL-01](../../_archive/vorhaben/KONZEPT_SYS-NEUTRAL-01.md) · **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md) · **Betriebsvertrag zur `agy`-Zeile:** [REFERENZ_agy-Betriebsvertrag](./REFERENZ_agy-Betriebsvertrag.md)

# REFERENZ — CLI-Neutralisierungs-Landkarte (SYS-NEUTRAL-01)

> **Stand:** Web-Recherche 2026-07-09 + **Tief-Doku-Nachschärfung 2026-07-09** (§ „Tief-Doku-Parität" unten, drei dedizierte Doku-Späher). **⚠ Vor Adapter-Bau die exakten Hook-I/O-Verträge pro CLI erneut an der Live-Doku verifizieren** — Doku ändert sich schnell.
>
> **🔭 Reframing 2026-07-11 (geltend):** Diese Landkarte inventarisiert die **CLI-nativen** Mechanismen (native-deny/Hook = **Aufsatz**). Die Rev.3-„Käfig"-Idee als Haupt-Weg ist **ausgegliedert** (Runtime-Sicherheit, eigene Initiative). Für das Secret-**Lese**-Loch — das native Read-Deny jeder CLI deckt nur das **eigene Read-Tool** ab, nicht Shell-`cat`/Interpreter-Reads (§ „Tief-Doku-Parität") — greift jetzt die **OS-User-Trennung (1b, infra-gated)**. Historie → [RENOVATION_ARCHIV](../vorhaben/RENOVATION_ARCHIV.md); Bau-Stand → [BAUPLAN_SYS-NEUTRAL-01](../../_archive/vorhaben/BAUPLAN_SYS-NEUTRAL-01.md).
>
> **⚠ Spalten-Korrektur:** Die Matrix-Spalte **„Gemini CLI"** unten meint Googles Open-Source-`gemini`-CLI (geminicli.com). Hans' tatsächlicher Router-Kandidat läuft über **Antigravity CLI (`agy`)** — ein **anderes** Produkt (installiert unter `%USERPROFILE%\AppData\Local\agy\bin\`). Für Antigravity gilt die eigene Zeile im § „Tief-Doku-Parität", **nicht** die alte Gemini-CLI-Spalte.

## Kernbefund (eine Zeile)

Alle drei Ziel-CLIs (Codex, OpenCode, Antigravity) haben einen Pre-Tool-Hook, in den sich das `ks_gate.py`-Muster **einhängen** lässt. Aber jedes hat eine **andere Interceptions-Lücke**; genau dort greift als Backstop der Pull-Request-Job `ks-gate` (der lokale Git-`pre-commit`-Haken ist mit W-ABBAU-11 entfallen). *(Der **4., Claude CLI selbst**, ist die **Referenz**, an der die drei gemessen werden — bekam bisher keine eigene Spalte, nur Adjektiv-Erwähnungen; nachgetragen unten. Es sind vier CLIs, nicht drei.)*

> **⚠ KORREKTUR 2026-07-20 (W-DOCFIX-CLI):** Die frühere Fassung dieser Zeile behauptete, der Hook könne bei allen dreien als **HARTER Blocker** wirken. Für **Codex ist das durch Live-Test widerlegt:** ein `cmd.exe`-sicherer Marker-Hook feuert und sein Deny-Exit wird erkannt, aber `codex exec` (nicht-interaktiv) **setzt ihn nicht durch** — der Schreibzugriff läuft trotzdem (codex-cli 0.144.1). **Zwei Vorbehalte, die nicht wegfallen dürfen:** (a) belegt ist das für den *vereinfachten* Marker-Hook; für den **echten KS-Adapter** ist nicht einmal das Feuern belegt, weil sein Kommando POSIX-Substitution nutzt, die unter `cmd.exe` lautlos scheitert (offener Defekt, Testakte §8/§9); (b) der **interaktive** Codex-Modus ist ungetestet, die Aussage gilt nur für `codex exec`. Für Codex ist der Pre-Tool-Hook damit heute **nicht als bindende Sicherung einsetzbar**; wirksame Durchsetzung liefern erst Git-`pre-commit` (`ks_gate.py`) + Push-Gate. Für **OpenCode** ist die harte Blockade dagegen live bewiesen (Persona-Cut + Hauptordner-Schreibversuch blockiert). Antigravity: ungetestet. Volle Test-Akte + Re-Test-Trigger: [`REFERENZ_W-NEU-5_Codex-Hook-Enforcement`](./REFERENZ_W-NEU-5_Codex-Hook-Enforcement.md).

> **⚠ KORREKTUR 2026-08-28 (W-DOCARCHIV-R1) — für Antigravity (`agy`) ist der Kernbefund oben durch Messung überholt.** Die Kernbefund-Zeile sagt, der Pre-Tool-Hook lasse sich bei **allen drei** Ziel-CLIs einhängen, und die Korrektur von 2026-07-20 führt Antigravity als *„ungetestet"*. **Beides trägt für den Kopfmodus (`agy -p …`) nicht mehr:** ein `PreToolUse`-Haken mit `matcher: "*"` und `decision: "deny"` in `.agents/hooks.json` **feuert dort gar nicht** — die verbotene Datei wird gelesen. Zweimal gemessen: 2026-08-15 an `agy` 1.1.11 (Messung **O3**) und **2026-08-28 an `agy` 1.1.22 nachgemessen** (Datei trotz `deny` gelesen, 4,8 s; Programm-Zeichenkette *„prompt hooks are not currently supported"* weiterhin im Programmabbild). Der Haken ist bei `agy` also **nicht** „ausgesprochen, aber ignoriert" wie bei Codex, sondern **wirkungslos ab Konfiguration**. Die einzige Schranke, die im Kopfmodus greift, ist die Rechte-Liste `permissions` in `settings.json` (`deny` vor `allow`) — eine Pfad-Sperre ohne Inhalts-Prüfung. **Bewusster Rest-Vorbehalt:** gemessen ist ausschließlich der **Kopfmodus**; der **interaktive** `agy`-Modus ist unverändert ungetestet, die Kernbefund-Zeile wird deshalb nicht gestrichen, sondern hier eingeschränkt. Vollständiges Betriebsbild, Rechte-Profil und Nachmess-Trigger: [`REFERENZ_agy-Betriebsvertrag`](./REFERENZ_agy-Betriebsvertrag.md).

**Laien:** Der zentrale Wächter lässt sich bei allen drei Werkzeugen einhängen, bevor sie schreiben. Bei OpenCode hält sein „Nein" auch wirklich. Bei Codex wird das „Nein" ausgesprochen, aber ignoriert — dort fängt erst die zweite Absicherung beim Speichern in die Versionsverwaltung. **Bei Antigravity ist es seit der Messung von 2026-08-28 noch eine Stufe schlechter: dort wird das „Nein" gar nicht erst ausgesprochen** — der Wächter lässt sich zwar eintragen, läuft im Kopfmodus aber nie an.

## Vergleichs-Matrix (Mechanismus × CLI)

| Mechanismus | Codex CLI | OpenCode | Gemini CLI (OSS ≠ Router-Kandidat) |
|---|---|---|---|
| **Pre-Tool-Hook** | ✅ `PreToolUse` (Command-Hook) | ✅ `tool.execute.before` (JS-Plugin) | ✅ `BeforeTool` (Command-Hook) |
| **`ks_gate.py` als HARTER Blocker** | ⚠ **NEIN (Stand 2026-07-20, Live-Test)** — `permissionDecision:"deny"` / Exit 2 wird von `codex exec` zwar ERKANNT, aber **nicht durchgesetzt**; echter Adapter-Pfad zusätzlich unbelegt (§9). Nur Bash-simpel + apply_patch/Edit/Write + MCP wären *matchbar*, wenn es griffe | ✅ `throw new Error()` — 2.6.7: `execute.before` greift auch im Helfer; Rollenrechte werden nicht vererbt | ✅ `decision:"deny"` / Exit 2 — sauberstes Claude-Äquivalent |
| **Script-Sprache** | beliebig (`command`, stdin JSON) | JS/TS-Shim ruft `ks_gate.py` | beliebig (`command`, stdin JSON) |
| **Blockade-Signal** | Exit 2 + stderr / JSON | Exception werfen | Exit 2 + stderr / JSON |
| **SessionStart-Reminder** | ✅ `SessionStart.additionalContext` | ✅ `session.created`-Handler | ✅ `SessionStart`/`BeforeAgent.additionalContext` |
| **Prompt-Disziplin-Reminder** | ✅ `UserPromptSubmit` | ⚠ kein dediziertes Event (DOC schwach) | ✅ `BeforeAgent` |
| **Natives deny/allow** | ✅ `approval_policy` + execpolicy `rules` | ✅ `allow/ask/deny`, deny=hart, per-Agent | ✅ `coreTools`/`excludeTools` |
| **OS-Sandbox** | ✅ `sandbox_mode` (read-only/workspace-write/full) | ❌ keiner (nur Netz-Policy via SDK) — DOC SCHWEIGT | ✅ Seatbelt/Docker/Podman + Profile |
| **Netz-Kontrolle** | ✅ `network_proxy.domains` (deny wins) | ⚠ `sandbox.updateNetworkPolicy()` (SDK) | ✅ via Seatbelt-Profil |
| **Projekt-Regel-Datei** | `AGENTS.md` (+`model_instructions_file`) | `AGENTS.md` (+Instruction-Files/Remote) | `GEMINI.md` |
| **Config-Format** | `~/.codex/config.toml` + `hooks.json` | `opencode.json` | `settings.json` (`.gemini/`) |
| **PR-Job-Backstop (`ks-gate`)** | nur im Pull-Request | nur im Pull-Request | nur im Pull-Request |

> **⚠ Spalten-Stand:** Die 3. Spalte „Gemini CLI" meint noch Googles OSS-`gemini`; der reale Kandidat ist **Antigravity (`agy`)** — Detail im § „Tief-Doku-Parität". Und **Claude CLI fehlt als Spalte** — hier nachgetragen:

## Claude CLI (Referenz — der 4., an dem die anderen gemessen werden)

> Fehlte bisher als eigene Spalte (nur als Adjektiv erwähnt — „Claude-Äquivalent", „Claude-Auto-Klassifikator"). Neutralität heißt: **Claude ist auch nur ein Adapter.** Hier seine native Mechanik — sie IST der Maßstab, den Codex/OpenCode/Antigravity nachbilden müssen. Autoritativ (Claude Code selbst), Live-getestet 2026-07-11 (`claude --help`, models.dev).

| Mechanismus | Claude CLI |
|---|---|
| **Pre-Tool-Hook** | ✅ `PreToolUse` (Command-Hook, Matcher pro Tool) — **die native Heimat des `ks_gate`-Musters** |
| **`ks_gate.py` als HARTER Blocker** | ✅ Exit 2 / `permissionDecision:"deny"` — der Maßstab, kein Nachbau nötig |
| **Script-Sprache** | beliebig (`command`, stdin JSON) |
| **SessionStart-Reminder** | ✅ `SessionStart.additionalContext` |
| **Prompt-Disziplin-Reminder** | ✅ `UserPromptSubmit.additionalContext` — **Live-Beleg: der DISZIPLIN-KERN-Hook dieser Session** |
| **Natives deny/allow** | ✅ `settings.json` `permissions.allow/deny/ask` |
| **OS-Sandbox** | ❌ keiner auf Windows (Bash-Sandbox-Modus ≠ OS-Käfig) — **dieselbe Lücke wie OpenCode** |
| **Netz-Kontrolle** | ⚠ nur via Tool-Deny (WebFetch/Bash), keine Egress-Firewall |
| **Projekt-Regel-Datei** | `CLAUDE.md` |
| **Config-Format** | `.claude/settings.json` + `hooks` |
| **Headless-Aufruf** | `claude -p "…" --model <m> --output-format json` (`--agents`, `--fallback-model`) |
| **Modelle / Kosten (API-Äquiv. /Mio Tok)** | opus-4-8 `$5/$25` · sonnet-4-6 `$3/$15` · haiku-4-5 `$1/$5` |

**Claudes eigene Lücke (der Neutralitäts-Knackpunkt):** Claudes Secret-*Lese*-Schutz hängt heute am **nicht-portablen Auto-Klassifikator** (Harness-Feature), **nicht** am `PreToolUse`-Hook — genau der Teil, der bei einem Fremd-Router wegfällt. „Mach's wie Claude" reicht also nicht: der portable `ks_gate` + Käfig muss diese Lücke füllen (Rev.3). Damit steht Claude **nicht über** den anderen, sondern hat sein eigenes Loch — der Kern-Grund, warum Neutralität überhaupt gebaut wird.

## Interceptions-Lücken (dort greift NUR der Git-Backstop)

- **Codex:** komplexe Shell-Ketten, WebSearch, `unified_exec`, non-shell/non-MCP-Tools (DOC: „doesn't intercept all shell calls yet, only the simple ones").
- **OpenCode:** SDK-Invocation-Deny-Bypass (Issue #6396); **kein OS-Sandbox**. Messung der Ticket-Sitzung #6066, OpenCode **2.6.7**: `execute.before` greift auch im allgemeinen Helfer (`git stash push` angehalten). Die frühere Subagent-Vor-Haken-Lücke (#20387) ist für diesen Stand widerlegt. **Rollenrechte werden dagegen nicht vererbt:** mit `permission.task = allow` kann ein Helfer einer Leser-Rolle schreiben und Shell ausführen; mit `task: deny` im permission-Block fehlt der Rolle das Werkzeug. Deshalb haben Rollen ohne Schreibrecht und der Bauer `task: deny`; Ausnahme beim Ablageort: für die eingebaute Lese-Rolle `plan` und für `ks-pruefer` steht es unter `agent.plan.permission.task` beziehungsweise `agent.ks-pruefer.permission.task` in `opencode.json`, damit die eingebaute Rolle keinen Helfer bekommt und die R1-Rollen-Prüfsumme erhalten bleibt (2.6.7 führt die Rechte mit der unveränderten Rollen-Datei zusammen). `ks-ticket` behält den erlaubten Helfer-Weg unter ausdrücklicher Modellwahl.
- **Gemini:** keine dokumentierte Tool-Ausnahme (DOC schweigt) — vermutlich vollständigste Pre-Tool-Abdeckung der drei.

## `ks_gate.py`-Design (Empfehlung aus der Landkarte)

1. **Ein Payload-Normalizer pro CLI, ein gemeinsamer Kern.** Codex + Gemini liefern fast dasselbe stdin-JSON (`session_id`/`cwd`/`hook_event_name`) und teilen Exit-2-Block-Semantik → dünner Adapter. **⚠ Nachtrag 2026-07-20:** die Exit-2-Semantik gilt bei Codex nur für das *Erkennen* — `codex exec` **setzt** den Deny nicht durch (s. Korrektur im Kernbefund oben). Der Adapter bleibt richtig gebaut, trägt bei Codex aber keine harte Sicherung. OpenCode braucht einen JS/TS-Shim, der `ks_gate.py` als Subprozess ruft und bei Exit ≠ 0 `throw`t.
2. **Zwei-Schichten-Zwang** (kein CLI interceptet 100 %): (a) Pre-Tool-Hook → `ks_gate.py` (Secret/Hauptordner); (b) als Backstop für die Lücken der **Pull-Request-Job `ks-gate`** mit demselben `ks_gate.py`-Kern (der lokale `pre-commit`-Haken ist mit W-ABBAU-11 entfallen).
3. **Statische Policy zusätzlich nativ spiegeln** (Gürtel + Hosenträger): Codex execpolicy-`rules` + `network_proxy`, OpenCode `deny`-Rules, Gemini `excludeTools`.
4. **Reminder-Injektion:** SessionStart (alle) + UserPromptSubmit (Codex) / BeforeAgent (Gemini). OpenCode-Prompt-Reminder = schwächste Stelle.

## Tief-Doku-Parität (2026-07-09) — warum ein OS-Riegel nötig ist

> Drei dedizierte Doku-Späher, nur offizielle Docs, `DOC SCHWEIGT` statt raten. Diese Sektion **schärft** die Matrix nach und liefert den Beleg, warum das Secret-Lese-Loch nur auf OS-Ebene (1b) zu schließen ist.

**Der eine Befund, der den OS-Riegel begründet:** In **jedem** der drei Ziel-CLIs deckt das native „read-deny" nur das **eigene Read-Tool** ab — **nicht** Shell-`cat`/`type` und **nicht** Interpreter-Reads (`python -c open()`, `node`, `perl`). Diese Vektoren umgehen jede deklarative Datei-Sperre. **Dieselbe Lücke hat KS' eigener Scanner** (`scripts/hooks/checks/secret.py`: `READ_COMMANDS` listet Shell-Lese-Tools, aber kein `python`/`node`/`perl`) — heute nur maskiert durch einen **nicht portablen** Claude-Auto-Klassifikator, der bei einem Fremd-Router wegfällt. → Ein deklaratives Pfad-Deny pro Tool ist **nie** dicht; nur ein **OS-Riegel** (Router als eigener low-priv OS-User, Secret-Dateien kernel-unlesbar — **1b**, infra-gated) schließt die Lese-Vektoren an der Wurzel. *(Die frühere Rev.3-Antwort „Container-Käfig + Egress-Allowlist" ist ausgegliedert — s. Kopf-Reframing.)*

**OpenCode**
- `permission.read` mit Muster `"*.env": "deny"` ist per **Default an** — greift aber **nur fürs `read`-Tool**, nicht für `bash`/Shell.
- Client/Server-Architektur: Permissions werden **serverseitig** durchgesetzt → gleiche Policy über alle Oberflächen (inkl. Desktop-Beta), weil dieselbe Server-Instanz. „Gilt über alle Interfaces" = **Config-Anwendbarkeit**, nicht Enforcement-Dichtheit.
- `opencode.json` ist repo-versionierbar.
- Plugin-Hook `tool.execute.before` (JS) kann via `throw` **hart** blocken — der Weg, KS' Scanner einzuhängen (deckt dann auch `bash`).

**Codex**
- `sandbox_mode` blockt **keine** Reads (reguliert Schreib-/Exec-Rechte).
- Echtes Read-Deny nur über `permissions.<name>.filesystem` mit `"**/*.env"="deny"` + `default_permissions` — deklarativ, tool-scoped (vor Bau exakt verifizieren).
- execpolicy = nur Shell-Kommandos.
- Hooks laut Doku „a guardrail rather than a complete enforcement boundary"; Intercept-Liste = **Bash / apply_patch / MCP** — **kein Read-Tool**.
- Config: `-c key=value` per CLI; repo-`.codex/config.toml` lädt **nur für „trusted projects"**.
- IDE-Hook-Feuern: **DOC SCHWEIGT** (per Test klären).

**Antigravity CLI (`agy`, für gemini-3.5-flash) — KORREKTUR zur alten „Gemini CLI"-Spalte**
- **Anderes Produkt** als geminicli.com; installiert unter `%USERPROFILE%\AppData\Local\agy\bin\agy.exe`, Auto-Login aktiv.
- **Kein sauberes** Datei-Read-Deny; nur grober Toggle „Agent Gitignore Access" (Default **Off**), laut PromptArmor via `cat` umgehbar.
- **Hat** Hook-System: `PreToolCallDecideHook` (SDK) bzw. `hooks.json` unter `~/.gemini/antigravity-cli/`, projektweit `.agents/hooks.json`; Block via `{"allow_tool": false}`.
- Terminal Execution Policy **Off/Auto/Turbo** + Allow/Deny-Liste.
- **Strict Mode** = Workspace-Isolation + Netz-Deny + Sandbox ⭐ (kommt dem Käfig-Gedanken am nächsten — Spike-Kandidat).
- Permissions „sync bidirectionally" IDE↔CLI.
- Offizielle Docs sind **SPA** → nicht wörtlich abgreifbar; Befunde aus SDK-Referenz + Sekundärquellen — **vor Bau via Test verifizieren**.
- **⚠ Der verlangte Test ist gelaufen (2026-08-15 und 2026-08-28) und widerlegt die Hook-Zeile für den Kopfmodus:** eingetragene Haken feuern in `agy -p …` **nicht**, ein `deny` blockt nichts. Wirksam ist dort allein `permissions` in `settings.json` (`deny` vor `allow`). Die Doku-Befunde oben bleiben als **Doku-Stand** stehen, sind aber **kein Betriebs-Stand** — dieser steht in [`REFERENZ_agy-Betriebsvertrag`](./REFERENZ_agy-Betriebsvertrag.md) samt Rechte-Profil, Längen-Grenze und Nachmess-Trigger.

## Quellen (abgerufen 2026-07-09)

Codex: [config-reference](https://developers.openai.com/codex/config-reference) · [hooks](https://developers.openai.com/codex/hooks) · [approvals&security](https://developers.openai.com/codex/agent-approvals-security) · [sandboxing](https://developers.openai.com/codex/concepts/sandboxing) · [Issue #14754](https://github.com/openai/codex/issues/14754)
OpenCode: [plugins](https://opencode.ai/docs/plugins/) · [permissions](https://opencode.ai/docs/permissions/) · [rules](https://opencode.ai/docs/rules/) · [config](https://opencode.ai/docs/config/) · [Issue #20387](https://github.com/anomalyco/opencode/issues/20387) · [Issue #6396](https://github.com/anomalyco/opencode/issues/6396)
Gemini CLI (alte Spalte, ≠ Router-Kandidat): [hooks reference](https://geminicli.com/docs/hooks/reference/) · [hooks](https://geminicli.com/docs/hooks/) · [configuration](https://geminicli.com/docs/reference/configuration/) · [sandboxing](https://google-gemini.github.io/gemini-cli/docs/cli/sandbox.html)
Antigravity CLI (`agy`, Router-Kandidat): offizielle Antigravity-Docs (SPA, nicht wörtlich abgreifbar) + SDK-Referenz `PreToolCallDecideHook` · Sekundär: PromptArmor-Analyse „Agent Gitignore Access"-Bypass. **Vor Bau via Test verifizieren.**

**Offene DOC-Lücken (per Test zu klären):** Codex IDE-Hook-Feuern · ~~Antigravity Hook-I/O exakt~~ (**geschlossen 2026-08-28, s. unten**) · Antigravity Strict-Mode-Netzverhalten · verbindliche Git-pre-commit-Garantie (alle) · ob die OS-User-Trennung (1b) auf Windows 11 den Bau-Loop (Repo-Schreiben) unversehrt lässt → **Infra-Entscheid 1b** (Weg A `icacls` / Weg B WSL2 — Karte im [Bauplan](../../_archive/vorhaben/BAUPLAN_SYS-NEUTRAL-01.md)).
**Gelöst durch Tief-Doku-Pass:** OpenCode read-deny = nur `read`-Tool (nicht `bash`) · Codex Hooks intercepten kein Read-Tool · Antigravity ≠ Gemini CLI (eigene Zeile oben).
**Gelöst durch Messung (W-DOCARCHIV-R1, 2026-08-28):** **Antigravity Hook-I/O** — der Test, den diese Zeile verlangte, ist gelaufen und hat das Ergebnis **negativ** entschieden: im Kopfmodus feuern die Haken nicht, es gibt also kein Hook-I/O zu dokumentieren (Korrektur-Kasten im Kernbefund oben; Belege und Nachmess-Trigger in [`REFERENZ_agy-Betriebsvertrag`](./REFERENZ_agy-Betriebsvertrag.md)). **Der Punkt „Strict-Mode-Netzverhalten" bleibt offen** — er war nie Teil dieser Messung.
