> ⬆ **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md) · **Konzept:** [KONZEPT_SYS-NEUTRAL-01](../../_archive/vorhaben/KONZEPT_SYS-NEUTRAL-01.md) · **Enforcement-Matrix:** [REFERENZ_Enforcement-Matrix](./REFERENZ_SYS-NEUTRAL-01_Enforcement-Matrix.md) · **CLI-Landkarte:** [REFERENZ_CLI-Landkarte](./REFERENZ_SYS-NEUTRAL-01_CLI-Landkarte.md)

# REFERENZ — `ks_gate.py`, der neutrale Enforcement-Kern (SYS-NEUTRAL-01)

> **Status:** Enforcement-Architektur-Referenz. Kern-Wellen **W-NEU-2/-3/-4a ✅ auf main** (Check-Kerne isoliert · Commit-Backstop · native-deny v1); **offen:** 4b (Codex+Antigravity OS-ACL, an 1b-Infra gekoppelt) · 5 · PERM-PROJ. Die §1–§8-Architektur unten ist **geltend**; die Rev.2-Prüf-Korrekturen sind eingearbeitet.
> **⚠ Beim Bau:** die genauen Entrypoints/Failure-Policies der bestehenden `scripts/hooks/*.py` erneut verifizieren.

## Kurswechsel-Historie (Rev.3/Rev.4 — archiviert)

> Die Rev.3-„Käfig"-Richtung (gemeinsamer Container + Netz-Egress-Allowlist als Haupt-Weg) und die Rev.4-Verfeinerung (Spend-Loop / localhost-Confused-Deputy / Gateway-Cap) sind **Konzept-Historie** — voller Verlauf → [RENOVATION_ARCHIV](../vorhaben/RENOVATION_ARCHIV.md) (§ SYS-NEUTRAL-01).
>
> **Geltend seit Reframing 2026-07-11** (autoritativ → [BAUPLAN_SYS-NEUTRAL-01](../../_archive/vorhaben/BAUPLAN_SYS-NEUTRAL-01.md)): Die Käfig-/Egress-Linien (API-Cap · Tokens · Egress = Bau-Linien 2/3/4) sind aus dem **Neutralitäts-Scope ausgegliedert** (Runtime-Sicherheit der Film-/Medien-Produktion, eigene Initiative). **Neutralitäts-relevant bleibt Linie 1:** die **OS-User-Trennung (1b, infra-gated)** als Primär-Pfeiler gegen das Secret-**Lese**-Loch + Env-Scrub (1a ✅). Der Git-Backstop bleibt **Commit-Integritätsriegel** (kein Secret-Lese-Schutz); native-deny/Pre-Tool-Hook sind **Defense-in-depth-Aufsatz**. Die folgende Architektur (§1–§8) ist der geltende Enforcement-Kern und trägt die offenen Wellen 4b/5/PERM-PROJ.

## Hans-Übersicht (Laien)

**Ein gemeinsamer Wächter (`ks_gate.py`), den jedes Werkzeug an dieselben Türen stellt.** Er entscheidet „darf diese Aktion?" (Secret lesen · Persona überschreiben · Hauptordner anfassen · ohne Claim bauen). Die Prüf-*Regeln* existieren größtenteils schon (in `scripts/hooks/*.py`) — aber **nur eine davon (Persona) ist wirklich fertig herauslösbar**; die anderen fünf sind heute mit dem Claude-Teil verwoben und müssen erst sauber getrennt werden (ehrliche Korrektur aus der Prüf-Runde). Es ist also **etwas mehr als bloßes Umverdrahten**, aber immer noch kein Neubau der Sicherheit — die *Erkennungs-Logik* bleibt dieselbe.

**Der schnellste, sicherste erste Schutz ist NICHT der Türsteher-vor-jeder-Tür, sondern ein Wächter am Ausgang (Git-Commit).** Er sichert mit *einer* Installation sofort *alle* fremden Werkzeuge (Codex/OpenCode/Gemini) gegen die schlimmsten Fälle — und für Persona + Hauptordner sogar *sauberer* als der Vor-Tür-Wächter, weil am Commit der neue Datei-Inhalt fertig vorliegt (kein Raten). Den fummeligen Türsteher-vor-jeder-Tür braucht es nur noch für **einen** Fall, den der Ausgang nicht sieht: heimlich ein Passwort lesen und wegschicken (`cat .env | curl` hinterlässt keine Git-Spur).

**Zur früheren Debatte:** Die Claude-Durchsetzung bleibt gleich stark — aber das ist **erst bewiesen, wenn Golden-Tests** (identische Blocks *und* identische Durchlässe) es zeigen. „Gleich stark ohne Test" gilt nur als Absicht, nicht als Beweis. Für die fremden CLIs ist die Härte die Qualität *neuer* Adapter + des Git-Backstops, **keine** automatische Eigenschaft der wiederverwendeten Kerne.

## Grundsatz

- **Scope-Grenze (wichtig):** `ks_gate.py` ist **nur die Blocker-Familie** (Action-Gate + Repo-Gate → ALLOW/DENY). Die **Reminder-/Injektions-Familie** (Disziplin-Reminder pro Turn, Start-Instruktion) läuft **bewusst NICHT** über `ks_gate` — eigener, non-blocking Track (Konzept §2b + §6.8). Nicht vermischen.
- `ks_gate.py` ist der **neutrale Prüfer**. Modell und Runtime sind **Eingaben**, nicht die Regelquelle.
- Er **erfindet keine neuen Checks** und **ändert keine Erkennungs-Logik** — aber er muss die **unterschiedlichen Failure-Policies pro Check bewahren** (Policy-Landkarte, §2), nicht pauschal vereinheitlichen.
- Er bleibt **hart** (blockiert wirklich), nicht bloß beratend — via Verteidigung in der Tiefe (zwei Schichten).
- **`actor`/`set` werden NICHT vom Adapter frei injiziert** (fälschbar) — sie werden hart aus `welle_locks`/Worktree abgeleitet (§7).

## 1. Architektur — drei Schichten

```
[CLI-Hook-Event]                 (harness-spezifisch: Claude PreToolUse / Codex PreToolUse /
   │                              Gemini BeforeTool / OpenCode ctx.tool.hook("execute.before") / Git pre-commit)
   ▼
[Adapter pro Runtime]  ── übersetzt Payload rein + Verdikt raus (DÜNN, harness-spezifisch)
   │   normalisiert {actor,set,op,path,proposed_content}   ◄── das einzig CLI-Eigene
   ▼
[ks_gate.py Kern]      ── op-Router + Policy-Landkarte → ruft die passenden Checks (NEUTRAL, ein Ort)
   │
   ▼
[Check-Funktionen]     ── die geteilten Erkennungs-Kerne (scripts/hooks/checks/)
       persona (schon evaluate()) · secret · mainfolder · shell-scan
```

**Die Trennlinie ist real, aber nur zu 1/6 fertig gezogen** (Befund Härte-Auditor + Codex):

| Hook | Kern schon herauslösbar? | Was beim Bau zu tun ist |
|---|---|---|
| `persona_protect_block.py` | ✅ echtes IO-freies `evaluate()` (Z. 109–129) + `reconstruct()` (Z. 89–106) | direkt wiederverwenden; fail-closed-Zweig für „Vorversion unlesbar" sitzt aber in `main()` (Z. 192–195) → **mit herauslösen**, sonst verloren |
| `secret_read_block.py` | 🟡 `reads_secret()` (Z. 125–182) rein, aber **kein `evaluate()`** — Grund inline in `main()` | Reason-Wrapper ergänzen; Policy = fail-**open** heute (Z. 203) |
| `mainfolder_protect_block.py` | 🔴 **NICHT IO-frei** — `is_main_target()` nutzt `realpath`/`getcwd`/`CLAUDE_PROJECT_DIR` (Z. 64–77) | **kontext-explizites, realpath-freies Auflösungsmodell** bauen (sonst am Git-Backstop mit anderem `cwd` false-negative/positive) |
| `_shell_write_scan.py` | ✅ bewusst rein, keine IO, Prädikate injiziert (Klasse `ShellWriteScan`) | sauberster Fall; direkt nutzbar |
| `persona_write_block.py` | 🟡 `writes_persona()` rein, aber `_SCAN` zur Import-Zeit gebaut → fail-**open** bei Import-Fehler | Import-Härtung + Reason-Wrapper |
| `mainfolder_write_block.py` | 🟡 `writes_main()` rein, nutzt aber `is_main_path` (Segment) **ohne** cwd-Resolve — dokumentierte Asymmetrie zu #3 | Asymmetrie bewusst halten oder auflösen |

→ **Konsequenz:** Schritt „Check-Kerne isolieren" ist echte Arbeit mit Verhaltens-Risiko (v. a. mainfolder), **nicht** gratis. Deshalb Golden-Tests VORHER (§5).

## 2. Der neutrale Kern (`ks_gate.py`) — mit Policy-Landkarte

**Eine normalisierte Anfrage → ein Verdikt.** Vorschlag (Bau verfeinert):

```
ks_gate.check(
  op:        "read" | "write" | "shell" | "commit",
  path:      str,                 # Ziel-Datei (write/read) oder betroffene Pfade (commit)
  proposed:  str | None,          # neuer Datei-Inhalt (write) — None wenn nicht rekonstruierbar
  actor:     str,                 # abgeleitet, NICHT frei injiziert (§7)
  set:       str,                 # aus welle_locks/Worktree, NICHT frei injiziert (§7)
) -> Verdict(decision: ALLOW|DENY, reason: str)
```

- **op-Router:** `read`→Secret-Check · `write`→Persona- + Hauptordner-Check (Pre-Tool/native-deny-Ebene) · `shell`→`shell-scan` (sed -i / echo> / cp) · `commit`→**Secret + Persona** über die gestagten Dateien. **B1-Revision:** die Hauptordner-Prüfung läuft **nicht** im commit-Zweig (am Commit wirkungslos) → sie sitzt in der native-deny-Schicht W-NEU-4/-5.
- **Failure-Policy-Landkarte (Korrektur Rev.2):** Die heutigen Hooks haben **bewusst unterschiedliche** Failure-Policies — Persona = fail-**closed** (bei erkanntem Ziel), Secret/Mainfolder/Shell = fail-**open**. Der Kern trägt eine **Policy-Map pro Check** und **spiegelt jede 1:1** — er darf **nicht** pauschal „alles fail-closed" machen (das *änderte* das heutige Mainfolder-Verhalten). Eine Verschärfung Richtung fail-closed ist eine **bewusste, getestete** Entscheidung pro Check, kein Nebeneffekt.
- **Zwei-Leck-Ebenen (Korrektur Rev.2):** Das Design-Leck ist nicht primär `proposed=None`, sondern **`path` nicht bestimmbar** (Phase-1-Identifikation ist heute überall fail-open: `is_persona_target(None)=False`, `is_main_target(None)=False`). Der Kern muss beide Ebenen kennen: unbestimmbarer **Pfad bei potenziell geschütztem Ziel** UND unrekonstruierbarer **Inhalt** → beide fail-closed für geschützte Ziele.
- **Exit-Konvention (kompatibel zu Codex/Gemini):** `0` = ALLOW · `2` = DENY (Grund auf stderr) · alles andere = interner Fehler → **fail-closed nur für die Checks, deren Policy-Map fail-closed sagt** (nicht pauschal). Optional strukturiertes JSON auf stdout, das der Adapter ins CLI-Format überträgt.
- **Kern bleibt CLI-agnostisch:** kein CLI-spezifisches JSON im Kern; das macht der Adapter.

## 3. Die harness-spezifische Schicht (Adapter pro Runtime)

| Runtime | Trigger | Payload-Normalisierung (rein) | Verdikt-Ausgabe (raus) |
|---|---|---|---|
| **Git (Backstop)** | `pre-commit` (alle Runtimes) | gestagte Blobs vs. `HEAD` → {op:"commit", paths, proposed=Blob} | `exit ≠ 0` bricht Commit ab |
| **Claude Code** | `PreToolUse(Edit\|Write\|Bash\|Read)` | `tool_name`/`tool_input` (`file_path`,`content`,`old_string/new_string`) → {op,path,proposed} | `exit 2` + `hookSpecificOutput.permissionDecision:"deny"` (heutiger `_emit_block`) |
| **Codex** | `PreToolUse` (hooks.json `command`) | stdin-JSON (`cwd`,`hook_event_name`, apply_patch/Edit-Args) → {op,path,proposed} | `exit 2` + `hookSpecificOutput.permissionDecision:"deny"` |
| **Gemini** | `BeforeTool` (settings.json hook) | stdin-JSON (`cwd`,`hook_event_name`, tool-args) → {op,path,proposed} | `exit 2` + `{"decision":"deny","reason":...}` |
| **OpenCode 2.4.4** | `ctx.tool.hook("execute.before")` (Verzeichnis-Plugin) | JS-Shim ruft `opencode_gate_adapter.py` mit `{tool:event.tool,args:event.input,cwd}` (einschließlich `shell.workdir`) | bei Exit ≠ 0 → `throw new Error(reason)`; bei eigenem Prüf-Ausfall nur Schlüssel-Lesen und die betroffenen Löschen-/Stash-/Verwerfen-Wörter sperren, sonst Exit 0 mit `meldung`, jede Meldung in jedem Modellaufruf der betroffenen Sitzung bis Zug-Ende (`experimental.idle`) über `session.hook("context")` als Systemtext, bei einer Sperre auch im Sperr-Text; gesunde Treffer sperren weiter. JS-/Python-Transportausfall und `execute` bleiben fail-closed (innere Schreib-/Shell-Hooks unbelegt) |

**⚠ Der Eingriffspunkt sitzt IM Werkzeug-Prozess — und ein Start-Schalter kann ihn entfernen.** *(Gerettet 2026-08-28 aus `docs/renovation/bauplaene/BAUPLAN_SYS-SEC0_waechter-wirksam.md` `:36-49`; **jenes Papier wird in Welle R / `SYS-DOCARCHIV-01` archiviert** — deshalb als Pfad-Zitat statt als Link.)* Die OpenCode-Zeile oben ist keine bloße Verdrahtungs-Variante, sondern die **Existenzbedingung** von Schicht 1 auf diesem Weg: `.opencode/plugins/ks_gate_hook/index.js` fängt die Tool-Aufrufe ab und ruft `scripts/hooks/opencode_gate_adapter.py`, der die Prüf-Kerne `checks/mainfolder.py`, `checks/git_stash.py`, `checks/secret.py` und `_shell_write_scan.py` fährt (Persona-Schutz war bereits vor V2 entfernt, W-SPERRABRISS-E3A1). Daraus folgen zwei dauerhaft geltende Sätze:

1. **`--pure` entfernt ALLE Plugins, auch die projekteigenen Wächter.** Ein Adapter-Startbefehl mit diesem Schalter lässt Persona-, Hauptordner-, git-stash- und Geheimnis-Schutz auf dem gesamten Adapter-Weg (jeder `gegencheck.py`- und `build.py`-Lauf) **komplett ausfallen** — still, ohne Fehler. Deshalb trägt der Startbefehl ihn nicht; die Begründung steht als Kommentar an der Stelle selbst (`scripts/cli_adapter.py:903-908`, nachgemessen 2026-08-28: kein `--pure` mehr im Startbefehl).
2. **Der scheinbar naheliegende Aufrufer-Weg kann das nicht ersetzen.** Ruft der *Aufrufer* die Prüf-Kerne selbst auf, deckt er Eingriffe **während** des Laufs grundsätzlich nicht ab — der Eingriffspunkt sitzt im Werkzeug-Prozess, nicht im Aufrufer. Nur ein geladenes Plugin fängt die Live-Tool-Aufrufe. Ebenso unvollständig ist der reine Rechte-Weg der Runtime: er deckt Datei-Ziele, aber keine Kommandozeilen-Muster und kein `git stash`.

**`proposed`-Rekonstruktion ist meist VERMEIDBAR (Korrektur Rev.2):** Am **Git-Backstop** liegt der neue Inhalt als gestagter Blob vor — **null Rekonstruktion**, CLI-agnostisch, ein Ort. Deshalb steht der Backstop in der Tabelle **oben** und wird **zuerst** gebaut. Die schwierige Pro-CLI-Rekonstruktion (Claude `old/new_string`, Codex `apply_patch`-Diff, …) braucht es **nur** dort, wo der Backstop nicht greift: **Secret-*Lesen*** (keine Git-Spur) und **Früh-Block vor Platten-Write**. **Regel:** wo der Adapter `proposed` für ein *geschütztes* Ziel nicht rekonstruieren kann → `proposed=None` → Kern fail-closed. Für unbekannte/irrelevante Ziele → fail-open (stört normale Arbeit nie).

## 4. Härte-Garantien (aus Kritiker- + Prüf-Runde)

1. **Golden-Test-Matrix ZUERST** (neu Rev.2): über alle 6 Hooks **und** die verdrahteten `.sh`-Wrapper — fixiert identische *Blocks* **und** identische *Durchlässe* **und** die fail-open/closed-*Grenzen* (Wrapper-Bruch, kaputtes JSON, Import-Fehler, MultiEdit, Shell-Bypässe). „Identische Blocks" allein reicht nicht. Erst dieses Netz macht „Claude gleich stark" beweisbar.
2. **Zwei-Phasen-Failure-Policy erhalten** (heute in `persona_protect_block` Z. 176–201): Phase 1 Identifikation = fail-**open**; Phase 2 „geschütztes Ziel erkannt" = fail-**closed**. Wandert 1:1 in Kern + Policy-Map.
3. **Zwei Schichten Pflicht** (kein CLI interceptet 100 %, siehe [CLI-Landkarte](./REFERENZ_SYS-NEUTRAL-01_CLI-Landkarte.md)): Pre-Tool-Hook **und** Git-`pre-commit`-Backstop mit demselben Kern.
4. **Backstop-Blindstellen ehrlich benennen:** deckt **kein Secret-*Lesen*** (keine Git-Spur) und ist per `git commit --no-verify` umgehbar → genau dafür bleiben (a) native deny-Regeln und (b) der Pre-Tool-Hook für Secret-Read nötig. Wo eine Runtime keinen harten Vor-Block bietet (Codex komplexe Shell/WebSearch) → Actor-Modell **read-only**, bis beide Schichten stehen. OpenCode 2.6.7: `execute.before` greift auch im Helfer (live #6066, `git stash push` angehalten), aber Rollenrechte werden nicht vererbt; Rollen ohne Schreibrecht und der Bauer haben deshalb `task: deny`; bei `ks-pruefer` liegt es wegen der festgehaltenen R1-Rollen-Prüfsumme unter `agent.ks-pruefer.permission.task` in `opencode.json` statt in der Rollen-Datei (Rechte-Zusammenführung in 2.6.7 gemessen).
5. **Belt & Suspenders:** statische Policy zusätzlich nativ spiegeln (Codex execpolicy · OpenCode `deny` · Gemini `excludeTools`).

## 5. Migration (gestuft, reversibel, verhaltens-erhaltend) — REIHENFOLGE KORRIGIERT Rev.2

> **⚠ Reframing 2026-07-11 (geltend):** Der Käfig/W-NEU-CAGE-Weg (der die Rev.3-Linie hier vor die Stufen 4–5 schob) ist **ausgegliedert** (Runtime-Sicherheit, eigene Initiative). Für die Neutralität bleibt native-deny/Hook der **Aufsatz** über dem Commit-Backstop; das Secret-**Lese**-Loch schließt die OS-User-Trennung (1b, infra-gated). Historie → [RENOVATION_ARCHIV](../vorhaben/RENOVATION_ARCHIV.md) / [Bauplan](../../_archive/vorhaben/BAUPLAN_SYS-NEUTRAL-01.md).
>
> Die Reihenfolge unten stellt Backstop früh, Claude-Umhängen zuletzt — **belegt wertrichtig** (Effizienz-Skeptiker + Codex): Backstop deckt mit *einer* Installation *alle* CLIs, Claude-Umhängen bringt **null** neue Neutralität:

1. **Golden-Test-Matrix** über alle 6 Hooks + `.sh`-Wrapper einfrieren — **kein** Code-Change, reines Netz. (read-only-Klasse)
2. **Check-Kerne isolieren** in `scripts/hooks/checks/` — persona ist geschenkt; secret/persona_write/mainfolder_write brauchen Reason-Wrapper; **mainfolder ein realpath-freies, kontext-explizites Auflösungsmodell** (echte Arbeit, gegen die Golden-Tests abgesichert).
3. **Git-pre-commit-Backstop** auf den isolierten Kernen → **erster belegbarer Neutralitäts-Nutzen**: harter Persona-/Hauptordner-/Commit-Secret-Schutz für **alle** Nicht-Claude-CLIs, ohne Rekonstruktion.
4. **Native deny-Spiegel** pro CLI für die eine Backstop-Blindstelle (Secret-*Lesen*): Codex execpolicy · OpenCode `deny read(.env)` · Gemini `excludeTools`.
5. **Pro-CLI Pre-Tool-Adapter + `proposed`-Rekonstruktion** — **nur** für Secret-Read + wo Früh-Block nachweislich gebraucht wird (Kür, nicht Pflicht). Je zuerst read-only/dry-run gegen die bestehenden Skripte bewiesen.
6. **Claude-Adapter zuletzt umhängen** (`.sh` → `ks_gate.py`): **null neue Neutralität**, reiner DRY-Refactor an lebenden P0-Hooks → höchstes Risiko-ohne-Gewinn, daher zuletzt. **Gate:** die Golden-Tests aus (1) müssen **identisch** bleiben.

## 6. Akzeptanz-Kriterien

- **Golden-Tests grün VOR jedem Umbau** (Blocks + Durchlässe + Grenzen identisch).
- **Claude unverändert:** alle Golden-Tests grün mit identischem Verhalten über `ks_gate.py` (nach Stufe 6).
- **Backstop blockt live** einen bekannten Bösfall (Persona-Cut, in-Repo-Secret-**Dateiname**) über ein Fremd-CLI. *(Hauptordner-Write ist per B1-Revision **nicht** am Backstop — das prüft die native-deny-Schicht W-NEU-4/-5.)*
- **Secret-Read-Pfad** (Backstop-Blindstelle) durch native deny **und** Pre-Tool-Adapter nachweislich geblockt.
- **Fail-closed bewiesen:** Absturz/kaputtes Payload bei geschütztem Ziel → BLOCK, nicht Durchlass — **gemäß Policy-Map** (nicht pauschal).
- ~~**Mainfolder-Resolve** am Git-Backstop~~ — **gestrichen (B1):** Hauptordner-Prüfung gehört nicht an den Commit-Backstop, sondern in native-deny W-NEU-4/-5.

## 7. Offene Fragen (Bau-Zeit — teils bau-blockierend)

- **`actor`/`set`-Feststellung (sicherheitskritisch, nicht bloß offen):** frei injiziert = **fälschbar** → hart aus `welle_locks`/Worktree ableiten. Muss vor der ks_gate-Welle geklärt sein.
- **`op`-Taxonomie + Codex-`apply_patch`-Diff → `proposed`** rekonstruieren (der „schwierigste Teil"): nur für Stufe 5 nötig, dort aber bau-blockierend.
- **Mainfolder realpath-frei:** genaues kontext-explizites Auflösungsmodell (Input: expliziter Basis-Pfad statt `getcwd`).
- OpenCode-Stand #6066 (2.6.7): die frühere Subagent-Vor-Haken-Lücke (#20387) ist widerlegt; `execute.before` greift im Helfer. Fehlende Vererbung der Rollenrechte bleibt die Grenze: `task: deny` bei Leser-Rollen und Bauer (für `ks-pruefer` in `opencode.json` statt in der R1-festgehaltenen Rollen-Datei), erlaubter Helfer-Weg nur bei `ks-ticket` unter ausdrücklicher Modellwahl.
- Persona-Override-Weiche: legitime >50 %-Überarbeitung (heute pro-Fall Hans-Bestätigung) — als quittungs-basierter Override (= Anschluss W-ENF-6+).
- Git-Hook-Aktivierung **pro Worktree** (`.git/hooks/` ist nicht versioniert) + `--no-verify`-Bypass-Test.

## 8. Was NICHT

Keine neuen Checks erfinden · keine Erkennungs-Logik ändern (nur umverdrahten + Reason-Wrapper) · **keine pauschale Failure-Policy** (Policy-Map pro Check) · kein zentraler Dispatcher/Orchestrator · keine Board-Aktion · kein Verdict-Zoo (binär ALLOW/DENY bleibt) · kein Anfassen von `welle_locks`-Schema.
