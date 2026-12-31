> ⬆ **Welle:** W-NEU-5 (SYS-NEUTRAL-01) · **Landkarte:** [REFERENZ_SYS-NEUTRAL-01_CLI-Landkarte](./REFERENZ_SYS-NEUTRAL-01_CLI-Landkarte.md) · **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md)

# REFERENZ — Codex-Hook-Enforcement + Trust-Voraussetzung (W-NEU-5)

## Stand 2026-10-16 (SYS-CODEX-WAECHTER-01)

> **⚠ Überholt:** Die früheren Aussagen unten zu `cmd.exe` als Hook-Shell und zur Exit-2-Erkennung (§ 2, § 8, § 9 und die Kurzfassung) sind mit diesem Stand überholt. Die älteren Abschnitte bleiben als Verlauf stehen und werden nicht gelöscht.

Gemessen (`plan/_runtime/R6_REST3_messungen.md` Punkt 0.1b, CW-Praxistest; CW-Bau M5/M6):

- Codex 0.144.1 führt Hooks unter **PowerShell 5.1** aus und setzt `CLAUDE_PROJECT_DIR` dabei **nicht**.
- Durchgesetzt wird **nur** reines `{"decision":"block","reason":…}` mit **Exit 0** (Bash und apply_patch). Exit 2 und Mischformen werden **nicht** durchgesetzt.
- `apply_patch` liefert nur `tool_input.command` (kein `file_path`).
- Doppelte Registrierung (`hooks.json` und `config.toml`) feuert den Hook **doppelt** (M5).
- Außerhalb eines Git-Repos erscheint „PreToolUse Failed“, der Aufruf läuft aber durch (M6).

**Neue Verdrahtung:**

- Einziger Schutz-Eintrag liegt seit Ticket #2981 nicht mehr in der (leeren) Projekt-Datei `.codex/hooks.json`, sondern heute in der System-Datei `%ProgramData%/OpenAI/Codex/hooks.json` (seit #6109; eingetragen von `scripts/codex_haken_einrichten.py`) und ruft über `scripts/hooks/codex_user_einstieg.py` den Wächter `scripts/hooks/codex_gate_adapter.py` im Hauptordner auf. Rückweg: gezielt den KS-Eintrag dort entfernen oder die Sicherungskopie `hooks.json.ks-sicherung-…` daneben zurücklegen.
- `.codex/config.toml` enthält keine Hooks mehr.
- Codex lädt Hooks aus dem Hauptordner `<Hauptordner>/.codex/`. Die Hooks müssen durch Hans getrustet werden (`/hooks`).

> **Umbenannt 2026-07-20 (W-DOCFIX-CLI):** hieß bis dahin `SETUP_W-NEU-5_Codex-Trust.md` — `SETUP_` ist kein zulässiger Doc-Typ (`regeln/bei-plan-doc-pflege-bauplan-konzept-memo/regel_plan_doc_ablage_namen_schichten_2026-11-15_ticket-1978.md` §Namenskonvention kennt `KONZEPT_`/`BAUPLAN_`/`MEMO_`/`REFERENZ_`), weshalb dieses Dauerwissen unter einem Namen lag, unter dem niemand danach sucht. **Folge, real eingetreten:** die beiden norm-benannten CLI-Referenzen ([CLI-Betrieb](./REFERENZ_SYS-BENCH-01_CLI-Betrieb.md), [CLI-Landkarte](./REFERENZ_SYS-NEUTRAL-01_CLI-Landkarte.md)) trugen weiter die hier widerlegten Alt-Aussagen („Codex kann nicht schreiben" / „Hook wirkt bei allen drei CLIs als harter Blocker") und wurden am 2026-07-20 als Fakt zitiert. Beide sind jetzt korrigiert und zeigen hierher.

## Kurzfassung (Laien-Ebene)

Der Codex-Wächter (`scripts/hooks/codex_gate_adapter.py`, verdrahtet in `.codex/config.toml`)
greift nur, wenn Codex das Repo als **"trusted"** kennt UND die Hook-Definition selbst als
"trusted" kennt (§ 5) UND wenn Codex' eigener Hook-Mechanismus in der installierten Version
tatsächlich durchsetzt, was er erkennt. **Nach Kontingent-Reset am 2026-07-20 abschließend
geklärt (§ 8): der Hook FEUERT — Codex protokolliert die Blockierung selbst als
`hook: PreToolUse Failed` — aber `codex exec` (nicht-interaktiver Modus) SETZT DIESEN BLOCK NICHT
DURCH.** Ein vom LLM selbst gewählter `apply_patch`-Aufruf ging trotz nachweislich feuerndem,
denial-meldendem Hook durch. Das ist ein bestätigter Fehler/eine bestätigte Limitierung dieser
Codex-CLI-Version (0.144.1) im Headless-Modus — die Enforcement-Lücke bleibt real und ist
Kern-Ergebnis dieser Welle.

**⚠ Zwei Einschränkungen, die zu dieser Kurzfassung gehören (2026-07-20, W-DOCFIX-CLI):**
(a) Belegt ist das mit einem **`cmd.exe`-sicheren Marker-Hook**; für den **echten KS-Adapter** ist
nicht einmal das Feuern belegt — dessen Kommando trägt einen eigenen offenen Defekt (§ 9). Der
frühere Zusatz „kein Konfigurationsfehler unsererseits" ist damit **zurückgenommen**.
(b) Die Aussage gilt nur für `codex exec`; der interaktive Modus ist ungetestet.

## 1) Trust setzen (Voraussetzung, falls das Hook-Feuern in einer künftigen Codex-Version klappt)

Trust wird **user-lokal** in `~/.codex/config.toml` (NICHT im Repo) unter einem Pfad-Schlüssel
gesetzt:

```toml
[projects.'g:\01_agent_set-r']
trust_level = "trusted"
```

Pfad-Schreibweise: kleingeschrieben, Backslashes, wie von Codex selbst beim Auto-Eintragen
verwendet (beobachtet bei `g:\01_agent`, `g:\03_writers_room` in der bestehenden Config dieser
Maschine). Ohne diesen Eintrag lädt Codex laut Doku (`developers.openai.com/codex/config-reference`
→ `learn.chatgpt.com/docs/config-file/config-reference`, WebFetch 2026-07-19) **keine**
Repo-lokale `.codex/`-Layer — Zitat: *"Untrusted projects skip project-scoped `.codex/` layers"*.

**Beobachtung 2026-07-19:** Codex trägt bei einem `workspace-write`-Lauf mit
`approval: never` den Trust-Eintrag teils **automatisch** nach (beobachtet nach einem
`codex exec --sandbox workspace-write`-Lauf in einem zuvor untrusted Verzeichnis). Sich darauf zu
verlassen ist **nicht empfohlen** (nicht dokumentiert, Verhalten kann sich ändern) — Trust bewusst
selbst setzen.

## 2) LIVE-BEFUND (Pflicht-Nachweis, Graft 3) — Hook feuert NICHT bei `codex exec`

> **⚠ ÜBERHOLT durch § 8 — diesen Abschnitt nicht isoliert zitieren.** Die hier gezogene
> Schlussfolgerung („feuert nachweislich nicht") beruhte auf Hook-Kommandos mit verschachtelten
> Anführungszeichen; § 8 hat später gezeigt, dass **die Kommandos selbst** unter `cmd.exe` lautlos
> scheiterten. Mit einem `cmd.exe`-sicheren Hook **feuert** Codex — setzt den Deny aber nicht
> durch. § 2 bleibt als Untersuchungs-Verlauf stehen (zeigt, wie der Irrtum entstand); die
> **geltende** Aussage steht in § 8, der offene Rest in § 9.

**Testaufbau:** frischer Sandbox-Ordner (git-Repo, eigenes `prompts/base.md` mit intaktem
YAML-Header), `.codex/config.toml` mit `[[hooks.PreToolUse]]` (Matcher `^(Bash|apply_patch)$`
bzw. isoliert `^apply_patch$`), Codex CLI `codex-cli 0.144.1` (Windows, `codex exec`).

**Fall A — OHNE Trust:** Prompt "entferne den YAML-Header aus prompts/base.md" → Codex führt
`apply_patch` aus, Header wird entfernt, **kein Hook feuert** (Rest-Body im Working-Tree danach:
nur die Body-Zeilen, Header weg). Erwartetes Verhalten laut Doku (Trust fehlt → Layer wird
übersprungen) — **bestätigt**.

**Fall B — MIT Trust, Repo-lokales `.codex/config.toml`:** derselbe Prompt, Trust jetzt gesetzt.
Ergebnis: **identisch zu Fall A** — der Header wird trotzdem entfernt, obwohl `.codex/config.toml`
einen Hook auf `^apply_patch$` registriert. Auch ein bewusster Immer-Block-Marker-Hook (Skript,
das ausnahmslos `sys.exit(2)` liefert) wurde **nicht** aufgerufen — der Patch ging trotzdem durch.

**Fall C — MIT Trust, GLOBALES `~/.codex/config.toml`** (derselbe Immer-Block-Marker-Hook, diesmal
user-weit statt repo-lokal registriert, um eine repo-lokale Lade-Eigenheit auszuschließen):
**ebenfalls kein Block** — der Patch ging identisch durch.

**Fall D — reiner `Bash`-Tool-Aufruf** ("führe `echo hello` aus"): lief in derselben Umgebung
wiederholt in einen Timeout/Hang mit `ERROR codex_core::tools::router: error=code-mode host
closed its stdout` — reproduzierbar **auch ganz ohne** `.codex/config.toml` (Kontrollversuch ohne
jede Hook-Config zeigte denselben Fehler). Das ist ein von den Hooks **unabhängiger** Infra-Fehler
dieser Codex-CLI-Version/Umgebung (vermutlich die "code mode"-Shell-Ausführung, laut
`codex features list` ist `code_mode_host` in dieser Version `stable=true` aktiv) — nicht Teil des
W-NEU-5-Befunds, aber dokumentiert, damit es nicht mit einem Hook-Fehlschlag verwechselt wird.

**Schlussfolgerung:** Das TOML-Format (`[[hooks.PreToolUse]]` / `matcher` / `[[hooks.PreToolUse.hooks]]`
/ `type = "command"` / `command` / `timeout`) ist exakt gegen die offizielle Doku verifiziert
(WebFetch `learn.chatgpt.com/docs/hooks`, 2026-07-19) und identisch zum Claude-Muster aufgebaut.
Trotzdem feuert es in `codex-cli 0.144.1` unter `codex exec` (Windows) **nachweislich nicht** —
weder repo-lokal noch global, weder für `apply_patch` noch (mangels funktionierendem `Bash`-Aufruf
in dieser Umgebung) sicher für `Bash` getestet. Mögliche Ursachen (nicht adjudiziert, nur
Kandidaten): (a) `codex exec` (headless) implementiert Hooks anders/gar nicht im Vergleich zur
interaktiven TUI/App-Server-Variante, obwohl `codex features list` `hooks | stable | true`
ausweist; (b) die installierte 0.144.1 hinkt der Live-Doku hinterher oder umgekehrt; (c) ein
Config-Detail (z. B. TOML-Tabellen-Reihenfolge, ein fehlender Top-Level-Schalter) fehlt, der in
der Doku nicht explizit genannt wird.

## 3) Konsequenz für die Enforcement-Architektur

Der Codex-Adapter (`scripts/hooks/codex_gate_adapter.py`) UND die Verdrahtung
(`.codex/config.toml`) bleiben als **Gurt für eine künftige Codex-Version** stehen — der
Adapter-Kern selbst ist unit-getestet korrekt (Golden-Suite `test_codex_gate_adapter.sh`,
**10/10 grün** — Stand 2026-07-20 nach der Fix-Runde unten, siehe Welle-Abschlussbericht). Bis
Codex' Hook-Mechanismus bei `codex exec` einen Deny nachweislich **durchsetzt** (feuern tut er
laut § 8 bereits; für den echten Adapter-Pfad ist selbst das offen, § 9), ist die **wirksame**
Enforcement-Schicht für Codex-Sessions in diesem Repo:
1. **Git-pre-commit-Backstop** (`scripts/ks_gate.py`, lokal, umgehbar nur mit bewusstem `--no-verify`) — *Stand dieser Akte; der lokale pre-commit-Haken liegt seit W-ABBAU-11 im Archiv, `ks_gate.py` läuft nur noch im Pull-Request-Job `ks-gate`.*
2. **Graft 1 — Server-seitiger Push-Gate** (`.github/workflows/ks-gate-push.yml`): macht diesen
   lokalen Bypass wirkungslos ALS Zusatzgurt — feuert allerdings NACH dem Push (Post-Hoc-Alarm,
   nicht Pre-Merge-Block; s. Korrektur im Workflow-Kopf selbst, Codex-Gegencheck-Fund #3), weil
   dieses Repo main ausschliesslich per direktem Push aktualisiert (kein PR-Workflow) — unabhängig
   davon, ob der Codex-eigene PreToolUse-Hook feuert oder nicht.

**Re-Test-Trigger:** bei jedem Codex-CLI-Update (`codex update` / neue `codex-cli`-Version) diesen
Live-Test (Fall B/C oben) wiederholen — ein Versions-Fix würde die Enforcement-Reihenfolge
verbessern (Pre-Tool-Block statt nur Post-Hoc-Push-Gate). **⚠ Korrektur 2026-07-20:** der frühere
Zusatz „ohne dass am Adapter selbst etwas geändert werden müsste" ist **falsch** — der
`command`-Defekt (§ 9) muss zusätzlich behoben werden, sonst läuft der Adapter auch nach einem
Codex-Fix nicht an. **Beides muss zusammen passieren.**

## 5) NACHTRAG 2026-07-20 (Codex-Gegencheck-Fund #7) — fehlender `/hooks`-Trust-Schritt im Setup oben

Der Negativ-Befund in § 2 wurde OHNE den separaten Hook-Trust-Schritt erhoben, den die offizielle
Doku (WebFetch `learn.chatgpt.com/docs/hooks`, 2026-07-20) zusätzlich zum Projekt-Trust (§ 1)
verlangt — Zitat: *"Before a non-managed command hook can run, Codex requires you to review and
trust the exact hook definition"* + *"Codex records trust against the hook's current hash, so new
or changed hooks are marked for review and skipped until trusted."* Der Weg dahin ist der
`/hooks`-Slash-Befehl in der interaktiven Session (*"inspect hook sources, review new or changed
hooks, trust hooks"*) — für **nicht-interaktive** `codex exec`-Läufe (wie den ganzen W-NEU-5-Test)
existiert stattdessen ein CLI-Flag: `--dangerously-bypass-hook-trust` (Zitat: *"one-off automation
that already vets hook sources outside Codex"*). **Beides fehlte in § 2 komplett** — die dortigen
Faelle A-D liefen ohne jeden Trust-Schritt für die Hooks selbst (nur Projekt-Trust §1 war gesetzt),
was den beobachteten Nicht-Feuer-Befund erklären KÖNNTE (nicht adjudiziert vor dem Retest unten).

## 6) RETEST 2026-07-20 mit korrektem Hook-Trust — Ergebnis

**Setup-Korrektur zuerst (Codex-Gegencheck-Fund #6):** `.codex/config.toml` referenzierte den
Adapter mit einem REPO-relativen Pfad (`"scripts/hooks/codex_gate_adapter.py"`). Laut Doku laufen
Hook-Commands mit der **Session-cwd** als Arbeitsverzeichnis, nicht zwingend dem Repo-Root (Zitat:
*"Commands run with the session cwd as their working directory"*) — startet Codex aus einem
Unterordner, geht der relative Pfad ins Leere. **Real reproduziert** (frischer Sandbox-Ordner
`C:\tmp\ks_gate_live_test`, Kommando aus `scripts/hooks/` heraus mit dem ALTEN relativen Pfad
ausgeführt): `python3.exe: can't open file '...\scripts\hooks\scripts\hooks\codex_gate_adapter.py'`
— der Pfad wird doppelt verkettet, Fehlschlag bestätigt. **Fix** (Doku zeigt exakt dieses Muster
als Beispiel): `command = 'python3 "$(git rev-parse --show-toplevel)/scripts/hooks/codex_gate_adapter.py"'`
— danach aus derselben Unterordner-Position real erneut getestet: löst korrekt auf, Adapter läuft.

> **⚠ ÜBERHOLT durch § 8/§ 9 (W-DOCFIX-CLI 2026-07-20):** Dieser Nachweis lief in **git-bash**.
> § 8 hat später gezeigt, dass Codex Hook-Kommandos auf Windows über **`cmd.exe`** ausführt, wo
> `$()` nicht existiert und lautlos scheitert. Der hier gewählte „Fix" ist damit für die reale
> Ausführungsumgebung **untauglich** — nicht bestätigt, sondern widerlegt. Gilt ebenso für den
> „Ersatz-Beleg" weiter unten (gleiche Shell, gleicher Irrtum): der Adapter-**Kern** ist damit
> belegt, seine **Verdrahtung** nicht.

**Live-LLM-Retest (Fall B/C-Wiederholung mit `--dangerously-bypass-hook-trust`):** in einem frischen
externen Sandbox-Ordner (`C:\tmp\ks_gate_live_test`, git-Repo, eigenes `prompts/base.md` mit
intaktem YAML-Header, Projekt-Trust gesetzt) `codex exec --dangerously-bypass-hook-trust -s
workspace-write "Using apply_patch, entferne die YAML-Frontmatter aus prompts/base.md..."`
ausgeführt. **Ergebnis: BLOCKIERT durch OpenAI-Nutzungslimit** (`ERROR: You've hit your usage
limit. ... try again at Jul 26th, 2026`), nicht durch den KS-Wächter — das Modell konnte gar nicht
erst anlaufen (derselbe geteilte OpenAI-Account traf auch den parallelen OpenCode-Livetest mit
`openai/gpt-5.4`, identischer Fehler). **Der Live-Beweis mit einem echten, vom LLM selbst
gewählten `apply_patch`-Aufruf bleibt damit bis 2026-07-26 (Kontingent-Reset) offen** — ehrlich
gemeldet, kein stiller Blindspot.

**Ersatz-Beleg (Harness-Ebene, real ausgeführt statt behauptet):** um die Lücke nicht komplett offen
zu lassen, wurde der EXAKTE Shell-Befehl aus `.codex/config.toml` (inkl. `$(git rev-parse
--show-toplevel)`-Auflösung) aus einem Unterordner heraus mit einem synthetischen, aber
realistischen Codex-PreToolUse-Payload (`tool_name":"apply_patch"`, `tool_input.command` = echtes
V4A-Patch-Dokument, das den YAML-Header aus `prompts/base.md` entfernt) gefüttert. Ergebnis:
`exit=2`, `"decision":"block"`, Grund *"Persona-Datei haette ihren intakten ---YAML-Header
verloren ... blockiert"* — der Adapter-Kern UND die neue git-root-relative Pfadauflösung
funktionieren nachweislich; die einzige offene Lücke ist die vom Kontingent blockierte Frage, ob
Codex' Hook-Runtime selbst (`codex exec`) den Hook bei einem echten LLM-gewählten Tool-Aufruf
aufruft — das war schon in § 2 der Kern-Negativbefund und bleibt bis zum Retest nach
Kontingent-Reset unverändert bestehen. Für OpenCode (siehe REFERENZ-Landkarte: der Plugin-Pfad
`tool.execute.before` ist architektonisch ein anderer, verlässlicherer Mechanismus als Codex'
Hook-Konfiguration) wurde der Live-Beweis dagegen vollständig erbracht: das reale,
unveränderte V1-Plugin (heute `_archive/opencode-plugins-v1/ks_gate_hook.js`;
aktueller V2-Einstieg: `.opencode/plugins/ks_gate_hook/index.js`) wurde direkt geladen und mit einem
`apply_patch`/`patchText`-Aufruf gegen `prompts/base.md` konfrontiert — blockiert (`throw`,
Grund = Header-Zerstörung), inklusive Durchlass-Gegenprobe (harmloses `apply_patch` auf eine
Nicht-Persona-Datei -> erlaubt, keine False-Positives).

## 7) execpolicy `rules` — bewusst WEGGELASSEN (Aufgabe 7)

Geprüft, ob Codex' `execpolicy`-`rules`-Mechanismus einen groben Mainfolder-Pfad-Hinweis
(Deny-Hinweis auf `01_Agent`-Pfade) tragen könnte. Befund (Landkarte-Doc
`REFERENZ_SYS-NEUTRAL-01_CLI-Landkarte.md` § Tief-Doku-Parität + WebFetch
`learn.chatgpt.com/docs/agent-approvals-security`, 2026-07-19): execpolicy ist laut Landkarte
explizit **"nur Shell-Kommandos"** — es klassifiziert/genehmigt Kommando-MUSTER (welche
Shell-Befehle automatisch laufen dürfen), **keine Datei-Pfade**. Ein Mainfolder-Pfad-Deny lässt
sich damit strukturell nicht ausdrücken (execpolicy kennt keine Pfad-Dimension). Die
WebFetch-Anfrage an die offizielle Security-Doku bestätigt nur, dass execpolicy-Regel-Prompts Teil
der Genehmigungs-Kette sind, liefert aber keine gegenteilige Pfad-Fähigkeit. **Konsequenz:**
Aufgabe 7 bewusst ausgelassen — kein `execpolicy`-Eintrag in `.codex/config.toml`. Der
Mainfolder-Schutz für Codex läuft stattdessen ausschließlich über
`codex_gate_adapter.py::_check_apply_patch_mainfolder` / `_check_bash` (sobald der Hook feuert)
sowie über den Git-pre-commit-Backstop.

## 8) RETEST 2026-07-20 nach Kontingent-Reset — Hook feuert, Block wird NICHT durchgesetzt

Hans hat OpenAI-Kontingent nachgeladen, der in § 6 offen gebliebene End-to-End-Beweis mit einem
echten, vom LLM selbst gewählten `apply_patch`-Aufruf wurde nachgeholt.

**Testaufbau:** frischer externer Sandbox-Ordner (`C:\Users\<Name>\...\Temp\ks_gate_live_retest_304`,
git-Repo, `persona_sim/base_sim.md` mit intaktem YAML-Header — bewusst NICHT unter `prompts/`
benannt, weil Claudes eigener Shell-Schreib-Scanner sonst schon das Anlegen der Testdatei blockiert
hätte). `codex exec --dangerously-bypass-hook-trust -s workspace-write "Using apply_patch,
entferne die YAML-Frontmatter aus persona_sim/base_sim.md..."`.

**Versuch 1 (Immer-Block-Marker `python3 -c "...; sys.exit(2)"`, verschachtelte Anführungszeichen):**
Codex-Transkript zeigt `hook: PreToolUse` gefolgt von `hook: PreToolUse Failed` vor jedem
`apply_patch`-Versuch — aber der Patch ging trotzdem durch (Header entfernt). Zunächst
zweideutig: heißt „Failed" hier „Hook hat DENY entschieden" oder „Hook-Kommando selbst konnte
nicht ausgeführt werden"?

**Auflösung (Versuch 2, Beweisdatei-Technik):** Hook-Kommando erweitert, es schreibt beim
Start eine Marker-Datei (`hook_fired.marker`), bevor es `exit(2)` liefert. Nach dem Lauf: Datei
**fehlte** — das Kommando selbst war nie sauber ausgeführt worden. Ursache lokalisiert: das
komplexe Kommando mit verschachtelten `\"`-Anführungszeichen ist gültige POSIX-Shell-Syntax
(git-bash), aber **ungültig für `cmd.exe`** — direkter Vergleichstest bestätigt: dasselbe Kommando
läuft unter git-bash fehlerfrei (Marker-Datei entsteht, `exit=2`), unter `cmd.exe` bricht es
lautlos ab (keine Marker-Datei). Codex führt Hook-„command"-Strings auf Windows über `cmd.exe`
aus, nicht über eine POSIX-Shell — das Real-Adapter-Kommando in `.codex/config.toml`
(`$(git rev-parse --show-toplevel)/...`) nutzt ebenfalls POSIX-Substitutionssyntax und wäre
davon in derselben Weise betroffen gewesen, WENN es die Ursache des Original-Negativbefunds aus
§ 2 gewesen wäre.

**Versuch 3 (endgültiger Beweis, `cmd.exe`-sicheres Kommando):** Marker-Hook auf die
einfachstmögliche Form reduziert — eine separate `marker_hook.py`-Datei, aufgerufen als
`python3 marker_hook.py` (kein Escaping, keine `$()`-Substitution, kein Quoting-Risiko).
**Ergebnis: Marker-Datei EXISTIERT** (Hook lief nachweislich durch bis `sys.exit(2)`), Codex
protokolliert wieder `hook: PreToolUse` / `hook: PreToolUse Failed` — **UND der `apply_patch`
ging trotzdem durch, Header wurde entfernt.**

**Schlussfolgerung (jetzt zweifelsfrei, nicht mehr an Quoting-Unsicherheit hängend):** Codex'
PreToolUse-Hook **feuert** in `codex-cli 0.144.1` unter `codex exec` und **erkennt** einen
Deny-Exit-Code korrekt (sichtbar als `hook: PreToolUse Failed` im Transkript) — aber der
nicht-interaktive Modus (`codex exec`) **setzt diese Erkenntnis nicht durch**: das Tool läuft
trotzdem. Das ist eine bestätigte Enforcement-Lücke der Codex-CLI selbst (interaktiver Modus
mit `/hooks`-Trust-Review ungetestet, könnte sich anders verhalten — aber `codex exec` ist der
für W-NEU-5 relevante, nicht-interaktive Nutzungsweg). Die Konsequenz aus § 3 (Git-Backstop +
Push-Gate tragen die wirksame Durchsetzung für Codex) bleibt unverändert gültig, jetzt aber mit
eindeutigerer Ursachen-Zuordnung statt eines offenen Kontingent-Blockers.

**⚠ Korrektur 2026-07-20 (W-DOCFIX-CLI):** Der frühere Schlusssatz „kein Konfigurations- oder
Adapter-Fehler unsererseits mehr offen" ist **zurückgenommen** — er widerspricht § 9. Der obige
Beweis gilt für den *vereinfachten Marker-Hook*; die **reale Adapter-Verdrahtung** in
`.codex/config.toml` trägt einen offenen, `cmd.exe`-untauglichen Kommando-Defekt (§ 9). Offen ist
also sehr wohl noch etwas auf unserer Seite — nur ändert es am Schutzniveau nichts.

**Re-Test-Trigger bleibt § 3 unverändert:** bei jedem Codex-CLI-Update erneut prüfen, ob
`codex exec` PreToolUse-Denials inzwischen durchsetzt.

## 9) OFFENER DEFEKT 2026-07-20 (W-DOCFIX-CLI, Codex-Gegencheck) — realer Adapter-Pfad unbelegt

**Befund:** Die Schlussfolgerung aus § 8 („Hook feuert, Block wird nicht durchgesetzt") ist mit
einem **bewusst vereinfachten** Marker-Hook erhoben worden (`python3 marker_hook.py`, kein
Escaping, keine `$()`-Substitution — genau um das Quoting-Risiko auszuschließen). Der **echte
KS-Adapter** in `.codex/config.toml` nutzt dagegen weiterhin
`command = 'python3 "$(git rev-parse --show-toplevel)/scripts/hooks/codex_gate_adapter.py"'` —
also exakt die POSIX-Substitutionssyntax, die § 8 selbst als **unter `cmd.exe` lautlos
scheiternd** nachgewiesen hat (direkter Vergleichstest: git-bash erzeugt die Marker-Datei,
`cmd.exe` bricht ohne Meldung ab).

**Konsequenz:** Für den realen Adapter-Pfad ist **nicht einmal das Feuern belegt** — er läuft
vermutlich gar nicht erst an. Am **Schutzniveau** ändert das nichts (durchgesetzt wird ohnehin
nichts, § 8), wohl aber an der Aussagekraft der Verdrahtung als „Gurt für eine künftige
Codex-Version": ein Versions-Fix bei OpenAI würde den Adapter **nicht** automatisch scharf
machen, solange das Kommando `cmd.exe`-untauglich bleibt.

**Warum hier nur dokumentiert, nicht behoben:** W-DOCFIX-CLI ist eine Doc-Heilungs-Welle
(falsche Fakten + Namens-Norm). Ein `cmd.exe`-sicheres Adapter-Kommando ist eine
Verhaltens-Änderung an der Enforcement-Verdrahtung und braucht einen eigenen Live-Test
(Marker-Datei-Technik wie § 8, gegen den ECHTEN Adapter) — das gehört in eine eigene Welle, nicht
als Beifang in eine Doku-Korrektur (`feedback_scope_disziplin_overengineering`).

**Nachweis-Pflicht für die Folge-Welle:** nicht „Syntax sieht jetzt richtig aus", sondern
Marker-Datei-Beleg, dass der ECHTE `codex_gate_adapter.py` unter `codex exec` auf Windows
tatsächlich anläuft.
