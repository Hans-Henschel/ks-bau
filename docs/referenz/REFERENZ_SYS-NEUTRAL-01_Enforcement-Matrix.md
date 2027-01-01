> ⬆ **Konzept:** [KONZEPT_SYS-NEUTRAL-01](../../_archive/vorhaben/KONZEPT_SYS-NEUTRAL-01.md) · **CLI-Seite:** [REFERENZ_CLI-Landkarte](./REFERENZ_SYS-NEUTRAL-01_CLI-Landkarte.md) · **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md)

# Enforcement-Lückenkarte — SYS-NEUTRAL-01

> **Status:** Mechanismus-Inventar (geltend). **⚠ Vor Bau die aktuelle `.claude/settings.json`-Verdrahtung + `scripts/hooks/*` erneut selbst verifizieren.**
> **Zweck:** Die *ehrliche* Karte — welche KS-Sicherung lebt heute NUR im Claude-Harness, wo liegt ihre neutrale Logik schon, und wie wird sie harness-neutral **UND hart**. Ergänzt die CLI-Landkarte (die die Fremd-CLI-Mechanik zeigt) um die **KS-Seite**.
>
> **🔭 Reframing 2026-07-11 (geltend):** Die Rev.3-„Käfig"-Idee (gemeinsamer Container + Netz-Egress-Allowlist als Haupt-Weg) ist **ausgegliedert** (Runtime-Sicherheit, eigene Initiative) — Historie → [RENOVATION_ARCHIV](../vorhaben/RENOVATION_ARCHIV.md). Neutralitäts-relevant für Secret bleibt die **OS-User-Trennung (1b, infra-gated)**; die Spalte „Neutraler Weg" unten (native-deny/Hook + Backstop) ist der **Aufsatz**. Diese Fünf-Sicherungen-Matrix ist als Mechanismus-Inventar geltend.

## Kernaussage

Die Prüf-**Logik** liegt größtenteils schon neutral in `scripts/hooks/*.py`. **Claude-spezifisch ist nur die Auslösung** (`settings.json`-Events + `.sh`-Wrapper). Neutralisierung = die Logik in einen gemeinsamen `ks_gate.py`-Kern bündeln + pro CLI ein dünner Auslöse-Adapter + Git-`pre-commit` als werkzeug-unabhängiger Backstop.

## Die fünf Sicherungen

| # | Sicherung | Härte heute | Wo lebt sie heute | Logik schon neutral? | Neutraler Weg |
|---|---|---|---|---|---|
| 1 | **Secret-Riegel** (kein `.env`/`*.key`/`*.pem` lesen/senden) — **⚠ Grenze siehe „Was der Geheimnis-Kern NICHT deckt" unter der Tabelle** | HART | Claude `deny Read(...)` + `PreToolUse(Bash)` → `secret_read_block.sh` | ✅ `scripts/hooks/secret_read_block.py` + `secret_scan` | `ks_gate.py secret` im Pre-Tool-Hook je CLI + Git-Backstop; nativ spiegeln (Codex execpolicy, OpenCode `deny read(.env)`, Gemini `excludeTools`) |
| 2 | **Persona-Schutz** (P0 HARTER STOP; `prompts/*.md` nie in-place / >50%-Cut / fehlender YAML) | HART | Claude `PreToolUse(Edit\|Write)` → `persona_protect_block.sh`/`persona_write_block.sh` | ✅ `scripts/hooks/persona_protect_block.py` + `persona_write_block.py` + `_shell_write_scan.py` | `ks_gate.py persona` im Pre-Tool-Hook je CLI + Git-Backstop (OpenCode 2.6.7: Vor-Haken greift auch im Helfer; Rollenrechte werden nicht vererbt) |
| 3 | **Hauptordner-Sperre** (`<Hauptordner>` nie direkt schreiben) | HART | Claude `PreToolUse(Edit\|Write\|Bash)` → `mainfolder_protect_block.sh`/`mainfolder_write_block.sh` | ✅ `scripts/hooks/mainfolder_protect_block.py` + `mainfolder_write_block.py` | `ks_gate.py mainfolder` im Pre-Tool-Hook je CLI + Git-Backstop |
| 4 | **Claim-Gate** (kein Bau ohne Claim; `exit 2`) | HART | `welle_claim_preflight.py` — **als Script**, set-scoped | ✅ **schon harness-neutral** (jeder Router ruft das Script) | keine Neutralisierung nötig — nur pro CLI verlässlich vor dem Claim aufrufen |
| 5 | **Disziplin-Reminder** (Verhaltens-Kern) | WEICH (Reminder) | `disziplin_hook_ks.sh` @ Claude `UserPromptSubmit` | ✅ Substanz kanonisch in `CLAUDE.md`; Hook trägt nur Titel | pro CLI: Codex `UserPromptSubmit` · Gemini `BeforeAgent` · OpenCode `session.created` (schwach, kein Prompt-Event) |

## Was der Geheimnis-Kern NICHT deckt — und der Nebenbefund am Persona-Wächter

> **Herkunft:** `docs/renovation/bauplaene/BAUPLAN_SYS-SEC0_waechter-wirksam.md` (`:12`, `:14`, `:65-68`). **Jenes Papier wird in Welle R (`SYS-DOCARCHIV-01`) archiviert** — deshalb steht die Substanz ab hier hier, als Pfad-Zitat statt als Link (die Archiv-Buchhaltung biegt Verweise nicht um). *Gerettet 2026-08-28, am Bestand nachgemessen.* Diese drei Punkte sind die **einzige** inhaltliche Grundlage der beiden ruhenden Sicherheits-Tickets `SYS-SEC-SECRET-TIEF-01` und `SYS-SEC-ISO-01`, deren Konzept-Dateien nur Stümpfe sind.
>
> **Laien-Ebene:** Der Geheimnis-Wächter erkennt eine Datei am Namen, nicht daran, wohin sie wirklich zeigt — und er schaut nur auf Kommandozeilen, nicht auf Datei-Werkzeuge. Zwei Türen bleiben also offen. Das ist bekannt und benannt, nicht übersehen.

1. **Der Kern ist ein Basename-Match, ohne `realpath`, und kennt nur die Shell-Befehls-Form.** `scripts/hooks/checks/secret.py` prüft das **letzte Pfad-Segment** eines Tokens gegen die Muster aus `scripts/hooks/deny_policy.json` (`_basename:78`, `_is_secret:86`) und tokenisiert dafür einen **Shell-Befehl** (`reads_secret:122`, `evaluate:182`). **Nicht gedeckt sind damit: Symlink-Tarnung** (das Ziel heißt geheim, das benutzte Segment nicht) **und jeder Geheimnis-Zugriff über ein Datei-Werkzeug** statt über die Shell. Die Matrix versteht sich als die ehrliche Karte — eine ungenannte Lücke widerspräche ihrem eigenen Anspruch. Das ist der Gegenstand von `SYS-SEC-SECRET-TIEF-01` (Zustand `ruht`). *Die frühere Annahme, dieser Kern habe Pfad-Auflösung, ist belegt falsch und wurde 2026-07-31 korrigiert.*
2. **Die Isolations-Aussage „global lädt heute nichts Fremdes" ist ein Einmal-Befund und altert.** Der Verzicht auf eine dauerhafte Durchsetzung wurde bewusst getroffen (Hans, 2026-07-31) und ruht seither unter diesem Namen: **Allowlist mit Verhinderung zur Lade-Zeit** (ein fremdes Plugin darf gar nicht erst initialisieren) · **MCP-Werkzeuge als zweiter Kanal** · **Nicht-Überschreibbarkeit der Allowlist zur Laufzeit**. Solange das nicht gebaut ist, trägt die Isolation nur so weit wie der letzte Blick in die globale Konfiguration. Das ist der Gegenstand von `SYS-SEC-ISO-01` (Zustand `ruht`).
3. **Nebenbefund, kostet Bedienung statt Sicherheit:** Der Persona-Shell-Wächter liest `>` als Redirect und blockt deshalb auch **harmlosen Text**, in dem ein Pfeil auf eine Persona-Datei zeigt. **Nachgemessen 2026-08-28** (`scripts/hooks/persona_write_block.py` · `_shell_write_scan.py:97`): eine **unquotierte** Commit-Nachricht der Form `git commit -m Regie -> prompts/<datei>.md` wird blockiert; dieselbe Nachricht **in Anführungszeichen** nicht. **Umgehung:** `git commit -F <datei>`. Kein Sicherheitsleck, sondern Übervorsicht — aber wer sie nicht kennt, hält den Wächter für kaputt. *(Die Quell-Angabe nannte den Fall pauschal für „Text mit `-> prompts/…`"; die Einschränkung auf die unquotierte Form ist beim Retten gemessen und berichtigt worden.)*

## Wo Neutralität heute in einen HARTEN Verlust liefe (ohne Gegenmaßnahme)

Läuft ein Modell außerhalb Claude Code, fallen 1–3 (die harten Schlösser) weg, bis `ks_gate.py` + die CLI-Adapter stehen. **Die Interceptions-Lücken je CLI** (aus der [CLI-Landkarte](./REFERENZ_SYS-NEUTRAL-01_CLI-Landkarte.md)) bestimmen, wo zusätzlich der Git-Backstop zwingend ist:

- **Codex:** komplexe Shell-Ketten, WebSearch, `unified_exec` → nicht vom Pre-Hook erfasst → Git-Backstop.
- **OpenCode:** SDK-Deny-Bypass (#6396); kein OS-Sandbox → Git-Backstop bleibt. **2.6.7, live in #6066:** `execute.before` greift auch im Helfer (`git stash push` angehalten); keine belegte Subagent-Vor-Haken-Lücke für diesen Stand. Rechte der aufrufenden Rolle werden jedoch nicht vererbt: der allgemeine Helfer kann trotz Leser-Rolle schreiben und Shell ausführen. Deshalb `task: deny` für Rollen ohne Schreibrecht und den Bauer; damit fehlt dort das Werkzeug. Bei `ks-pruefer` steht das Verbot unter `agent.ks-pruefer.permission.task` in `opencode.json` statt in der für R1 festgehaltenen Rollen-Datei (2.6.7 führt beide Rechte-Quellen zusammen). Detail in [CLI-Landkarte](./REFERENZ_SYS-NEUTRAL-01_CLI-Landkarte.md) „Interceptions-Lücken".
- **Gemini:** vermutlich vollständigster Pre-Hook (DOC schweigt zu Ausnahmen) → dennoch Git-Backstop als Gürtel.

## Zwei-Schichten-Regel (verbindlich fürs `ks_gate.py`-Design)

1. **Schicht 1 — Pre-Tool-Hook je CLI → `ks_gate.py`** (harter Blocker, wo die Runtime es kann).
2. **Schicht 2 — Git-`pre-commit` mit demselben `ks_gate.py`-Kern** (werkzeug-unabhängiger Backstop für alle Lücken).
3. **Belt & Suspenders:** statische Policy zusätzlich nativ im CLI spiegeln (deny-Rules/execpolicy/excludeTools).

**Reihenfolge-Hinweis:** Schreibende Fremd-Router erst freigeben, wenn für ihr CLI beide Schichten stehen. Bis dahin: Fremd-Router = read-only (Recon/Audit/Plan), wo Output = Befund und kein Schreibrecht nötig ist.
