> ⬆ **Konzept:** [KONZEPT_SYS-BENCH-01](../vorhaben/bau-system/920-sys-bench-01/KONZEPT_SYS-BENCH-01_Modell-Wertungsmatrix.md) · **Wertungs-Ebene (Scores/Kosten):** [REFERENZ_SYS-BENCH-01_CLI-Modell-Kosten](./REFERENZ_SYS-BENCH-01_CLI-Modell-Kosten.md) · **Ausfuehrungsbefunde:** [REFERENZ_SYS-BENCH-01_Ausfuehrungsbefunde](./REFERENZ_SYS-BENCH-01_Ausfuehrungsbefunde.md) · **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md)

# REFERENZ — CLI-Betrieb (SYS-BENCH-01, Achse A · technische Ebene)

> **Stand:** 2026-07-28 (W-NEU-ADAPTER-RESTVERWEIS-1 set-r: Restverweise auf den stillgelegten `backend_adapter.py` korrigiert — §1 Nachtrag + Weg-Korrektur, §Adapter-Lifecycle als ⛔ LEGACY markiert; dabei belegt, dass es für **Codex** keinen KS-Adapter-Bauweg mehr gibt — per Hans-Klarstellung 2026-07-28 gewollt, Codex ist Legacy); 2026-07-13 (2026-07-12 Erst-Anlage set-r-1 aus Bau-/Review-Harness + Läufen B/v3/v4; 2026-07-13 Nachträge set-r: §2 `--pure`-Korrektur + Spike-Form + Diagnose-Marker + §4 `--format json`-Zeile [OpenCode-stdin-Diagnose]; §4 Codex-Windows-`workspace-write`-Runbook + set-r-Test-Stand [`helper_unknown_error`, read-only bleibt hier der Weg]).
> **Zweck — die TECHNISCHE Ebene, getrennt von der Wertung:** *Wie* rufe ich jede CLI headless optimal auf, *wie* füttere ich sie, *was bricht sie*, *welche Reißleinen* es gibt. Die **Wertungs-Ebene** (welches Modell ist gut) lebt im [Kosten-/Modell-Doc](./REFERENZ_SYS-BENCH-01_CLI-Modell-Kosten.md); hier steht nur die **Bedienung**. Beides sind zwei Ebenen desselben SYS-BENCH-01 (KONZEPT §Achsen: A = techn. Bedienung).
> **Einfach gesagt:** Das Betriebshandbuch für die vier CLIs — der Werkzeugkasten-Zettel „so hält man jedes Werkzeug richtig, so geht es kaputt".

## 1. Aufruf pro CLI (headless, belegt)

> **⚠ In Gebrauch sind nur zwei (Hans-Klarstellung 2026-07-28):** **OpenCode** und **Claude Code**. Alles Übrige läuft direkt über OpenCode. **Codex ist Legacy** und wird nicht mehr genutzt; **agy** steht hier ohne aktiven Einsatzweg. Die vier Zeilen bleiben als Bedienungs-Wissen stehen (so ruft man sie auf, so gehen sie kaputt) — sie sind **keine Werkzeug-Auswahl**. Wer ein Werkzeug wählt, nimmt eines der beiden oberen.
>
> Alle vier laufen headless. Pfade unter Windows als **volle `.cmd`/`.exe`** aufrufen (nicht `cmd /c name`).

| CLI | Basis-Aufruf (headless) | Denk-Stufe setzen | Modell-ID-Quelle (nie raten) |
|---|---|---|---|
| **Codex** | `codex exec --skip-git-repo-check -c sandbox_mode="read-only" -c model="<id>" -c model_reasoning_effort="<eff>"` | `-c model_reasoning_effort=medium\|high\|xhigh\|max` (luna nur bis xhigh) | `~/.codex/models_cache.json` |
| **Claude** | `claude -p --model <id> --effort <eff> --output-format json` | `--effort medium\|xhigh\|max` | opus/sonnet/haiku (fix) |
| **OpenCode** | `opencode run --standalone -m <prov/id> --format json [--variant high]` | `--variant minimal\|low\|high\|max` (default = ohne Flag) | `opencode models` (models.dev-Cache) |
| **agy** (Antigravity) | `agy --model "<Name>" -p "<prompt>"` | Stufe **steckt im Modellnamen** (Low/Med vs High-Variante) | `agy models` |

- **Codex `sandbox_mode="read-only"`** ist Pflicht bei reinen Frage-/Review-/Bau-Text-Läufen → das Modell kann in diesem Modus keine Datei schreiben, kann aber trotzdem Code-Text zurückgeben.
  - **⚠ KORREKTUR 2026-07-20 (W-DOCFIX-CLI), zwei Gründe die vorher vermischt waren — sauber getrennt:**
    - **(1) Technisch — überholt:** Ein Windows-Schreibfehler (fehlende `WRITE_DAC`-ACL, §4-Runbook unten) verhinderte Codex-Schreibzugriffe. **Dieser Grund trägt nicht mehr:** Codex schreibt unter `-s workspace-write` nachweislich Dateien (mehrfach live belegt, [W-NEU-5-Befunde](./REFERENZ_W-NEU-5_Codex-Hook-Enforcement.md) §2/§8, 2026-07-19+20).
    - **(2) Governance — betrifft den PLUGIN-Pfad, NICHT das Bauen:** `regeln/feedback_codex_workflow.md` regelt den Codex-**Plugin-/Subagent**-Zugriff (`/codex:rescue`) — über den wird nicht gebaut. **Bauen mit Codex ist ausdrücklich zulässig** und war gelebte Praxis: Codex war registriertes Bau-Backend (`backend_adapter.py` → `BACKENDS["codex"]`) und hat produktiv gebaut (Bench 2026-07-12, `bau_v4_2026-07-12.tsv`, 15/15), über `start → collect → apply`, wo KS schreibt und alle Wächter greifen.
      **⚠ Nachtrag 2026-07-28 (W-NEU-ADAPTER-RESTVERWEIS-1) — der genannte Weg existiert nicht mehr:** `backend_adapter.py` ist seit W-NEU-ARCHIV-1 (2026-07-24) **stillgelegt und archiviert** (`scripts/_archive/`), kein Skript ruft ihn noch auf. Die **Erlaubnis-Aussage bleibt gültig** (Codex darf bauen, die Governance-Regel meint den Plugin-Pfad), der **Beleg-Pfad ist Historie**. **Kein offener Punkt (Hans-Klarstellung 2026-07-28):** Die beiden lebenden Adapter-Skripte kennen Codex nicht — `build.py:597` und `cli_adapter.py:240` lassen nur `opencode` und `claude` zu. Das ist **so gewollt: Codex ist Legacy und wird nicht mehr genutzt.** In Gebrauch sind nur **OpenCode und Claude Code**, alles Übrige läuft direkt über OpenCode. Die Erlaubnis-Aussage oben bleibt als Governance-Klarstellung stehen (die Regel meinte den Plugin-Pfad), hat aber keinen Bau-Weg mehr hinter sich.
      **⚠ Selbst-Korrektur (2026-07-20, gleicher Tag):** Eine frühere Fassung dieser Zeile behauptete, es gebe eine gültige Hans-Direktive „Codex baut nicht". Das war **falsch** — die Regel meint den Plugin-Pfad, und die Zuschreibung an Hans war ein KI-geschriebener Protokollsatz, kein Hans-Wort (Hans-Klarstellung 2026-07-20). Anker: `feedback_akten_zitat_keine_hans_autoritaet`.
  - **Der heute gültige Grund ist ein anderer und wiegt schwerer:** Ein **`cmd.exe`-sicherer Marker-Hook** feuert und sein Deny-Exit wird von Codex korrekt erkannt (sichtbar als `hook: PreToolUse Failed`) — aber `codex exec` (nicht-interaktiv) **setzt den Block nicht durch**: das Tool läuft trotzdem, die Datei wird geschrieben (codex-cli 0.144.1, Windows).
  - **⚠ Genauigkeits-Vorbehalt (Codex-Gegencheck-Auflage, nicht wegkürzen):** Das gilt für den **vereinfachten Marker-Hook**. Für den **echten KS-Adapter** ist das Feuern **nicht** belegt — dessen Kommando in `.codex/config.toml` nutzt POSIX-Substitution (`$(git rev-parse …)`), und genau diese Syntax scheitert unter `cmd.exe` nachweislich lautlos (Testakte §8). Der reale Adapter-Pfad kann also **gar nicht erst anlaufen**; das ist ein eigener, offener Defekt (s. Testakte §9), nicht dieselbe Aussage. **Ungetestet** bleibt außerdem der **interaktive** Codex-Modus — die Aussage gilt ausschließlich für `codex exec`.
  - **Konsequenz (unverändert vom Vorbehalt):** ein schreibender Codex-Lauf ist von den KS-Vor-Wächtern (Persona-Schutz, Secret-Riegel, Hauptordner-Sperre) **nicht** geschützt — ob der Hook durchgesetzt-aber-ignoriert oder gar nicht erst gestartet wird, ändert am Schutzniveau nichts. Wirksam sind erst der `ks_gate.py`-Backstop (Stand dieser Messung: Git-`pre-commit`; seit W-ABBAU-11 läuft er nur noch im Pull-Request-Job `ks-gate`) und der Push-Gate (post-hoc). Re-Test-Trigger bei jedem Codex-CLI-Update.
    - **⚠ Weg-Korrektur 2026-07-28 (W-NEU-ADAPTER-RESTVERWEIS-1):** Hier stand bis heute „Empfohlener Weg bleibt daher: Codex als Generator über `backend_adapter.py` (`start → collect → apply`)". Dieser Weg ist **stillgelegt** (W-NEU-ARCHIV-1, 2026-07-24) und darf nicht mehr empfohlen werden. **Heute gültig:** Delegation an ein fremdes Modell läuft über `scripts/build.py --cli {opencode,claude} --model M --task-file F --out-dir D` (das Fremd-Werkzeug schreibt selbst in den Zielordner, build.py wertet nur die Pfad-Quittung aus) bzw. `scripts/cli_adapter.py run --cli {opencode,claude} --model M --prompt-file F` (ebenfalls das Fremd-Werkzeug, das selbst schreibt). Bei **beiden** Wegen schreibt das Fremd-Werkzeug; `build.py` gibt zusaetzlich den Zielordner (`--out-dir`) vor und verlangt eine Quittung — frueher hiess es hier „KS schreibt die Dateien", das ist seit SYS-BUILD-ENVELOPE-01 nicht mehr zutreffend. Verbindlich → [`regeln/bevor-ein-subagent-gebrieft-wird/regel_bau_phasen_start_preflight_dispatch_2026-11-15_ticket-1978.md`](../../regeln/bevor-ein-subagent-gebrieft-wird/regel_bau_phasen_start_preflight_dispatch_2026-11-15_ticket-1978.md) `WFB-DISPATCH-01/02`. **Für Codex gibt es keinen Adapter-Weg mehr** — das ist kein Verlust, sondern Absicht (Codex ist Legacy, s. Nachtrag oben).
- **OpenCode `--standalone`** nutzt einen privaten Server statt des gemeinsamen Hintergrunddienstes (Hersteller-Hilfe: „Run with a private server instead of the background service“, [gesicherter Hilfetext](../vorhaben/bau-system/575-sys-opencode2-01/MESSUNG_E3_roh/run-help.txt)). GL-43 ergänzt den Schalter an den drei Bench-Aufrufen; kein echter Modell-Bench-Lauf zur Abnahme.
- **OpenCode `-m` erwartet `provider/model`** (z.B. `zai-coding-plan/glm-5.2`, `openai/gpt-5.6-sol`, `opencode/big-pickle`) — der bloße Modellname reicht nicht.
- **agy:** die setzbaren Stufen sind keine Flags, sondern **eigene Modellnamen** (mit exakten Klammern); `--print-timeout` gehört NACH den Prompt bzw. mit `=`.

## Adapter-Lifecycle (W-AH-4) — ⛔ LEGACY, nicht mehr bedienen

> **⚠ Stillgelegt seit 2026-07-24 (W-NEU-ARCHIV-1), als Legacy markiert 2026-07-28 (W-NEU-ADAPTER-RESTVERWEIS-1).** Der hier beschriebene Generator-Bauadapter ist `scripts/_archive/backend_adapter.py`; kein Skript ruft ihn mehr auf, und **keiner der unten genannten Befehle ist heute ein gültiger Bau-Weg**. Der Abschnitt bleibt als Bau-Record stehen (er erklärt, warum die Zustandsmaschine `start → status → collect → apply` einmal existierte), ist aber **keine Betriebsanleitung** mehr.
> **Heutiger Weg:** `scripts/build.py` (Fremd-Werkzeug schreibt selbst; build.py gibt `--out-dir` vor und wertet die Pfad-Quittung aus) bzw. `scripts/cli_adapter.py run` (Fremd-Werkzeug schreibt selbst) — beide nur für `opencode`/`claude`. Bei beiden Wegen schreibt das Fremd-Werkzeug; der Unterschied ist nur, dass `build.py` zusaetzlich den Zielordner vorgibt und eine Quittung verlangt. Verbindlich → [`regeln/bevor-ein-subagent-gebrieft-wird/regel_bau_phasen_start_preflight_dispatch_2026-11-15_ticket-1978.md`](../../regeln/bevor-ein-subagent-gebrieft-wird/regel_bau_phasen_start_preflight_dispatch_2026-11-15_ticket-1978.md) `WFB-DISPATCH-00/01/02`.

Der Generator-Bauadapter hatte keinen Ein-Schritt-Write mehr: `start` startet den
read-only Backendlauf, `status` zeigt nur Lebenszeichen, `collect` versiegelt
das Paket und `apply --package-sha256` schreibt exakt dieses Paket. `cancel`,
`reconcile` und terminales `cleanup` sind Recovery-Werkzeuge; `build` ist eine
laute Sperre und startet kein Backend. Der Adapter setzt keine Gesamtlaufzeit
und keine Auto-Retries; die Entscheidung ueber einen ruhigen Lauf bleibt beim
Router/Hans.

## 2. Liefer-Mechanik — der wichtigste Betriebs-Trick

> **Zwei Zustell-Wege, NICHT mischen.** Falsche Zustellung = Hänger oder abgeschnittener Prompt, kein Modell-Versagen.

| Weg | CLIs | Wie | Warum |
|---|---|---|---|
| **stdin (inline)** | Codex, Claude | Prompt über `stdin` (`Popen(..., stdin=PIPE)` + `communicate(input=…)`) | Datei-Lesen hängt headless (Codex-Sandbox Unix-only); stdin ist der robusteste Fütter-Weg. |
| **einzeiliger Inline-Arg** | OpenCode, agy | Prompt als **ein einzelnes Arg** an `run`/nach `-p`, **alle Umbrüche → Leerzeichen** | Diese CLIs *lesen agentisch das Dateisystem* — man startet sie in einem **leeren cwd**, damit sie nichts Fremdes finden. Multi-Zeilen-Arg **schneidet auf Windows am ersten `\n` ab**. |

**Harte Betriebsregeln (belegt im Harness):**
- **Nicht-stdin-CLIs bekommen `stdin=DEVNULL`** — sonst blockieren `opencode run` / `agy` auf offenem stdin (headless-Hänger). *(Merksatz: „CLI headless hängt? Zuerst stdin schließen." — [[reference_cli_headless_stdin_devnull]].)*
  - **Manueller Spike/Review über die Shell:** dieselbe Regel als `opencode run -m <id> "PROMPT" < /dev/null` (Shell-Äquivalent zu `stdin=DEVNULL`). Ohne die Umleitung hängt schon ein Trivial-Prompt bis zum Kill.
  - **stdin ist der EINZIGE Hebel — belegt per kontrolliertem Experiment (2026-07-13):** nur diese eine Variable ändern kippt Dauer-Hang ↔ Sekunden-Antwort. **`--pure` behebt den Hänger NICHT** (der Backend-Adapter-Kommentar „--pure gegen Plugin-Hänger" ist damit als Ursache widerlegt — Nebenwirkung, nicht Fix); auch Agent-Config (`--agent ksgen`), Modell und Provider sind irrelevant (OpenAI-Modell hängt ohne stdin-Fix genauso wie glm).
  - **Diagnose-Marker:** mit `--print-logs --log-level DEBUG` bleibt der Log beim stdin-Hänger exakt bei `message=init` stehen (Config geladen, aber nie eine Modell-Anfrage) → daran erkennt man ihn, statt Modell-Unvermögen zu vermuten.
- **Leerer Arbeitsordner (`cwd=<leer>`)** für die agentischen Leser (OpenCode/agy), damit sie nicht das echte Repo durchwühlen.
- **`stderr` → `stdout` mergen**, `encoding="utf-8", errors="replace"` — sonst zerschießen Sonderzeichen/ANSI die Ausgabe.
- **Claude:** keine `<>`-Zeichen im Prompt (cmd-Umleitung).

## 3. Token-/Kosten-Auslesung (pro CLI verschieden)

| CLI | Wo stehen die Zahlen | Was messbar |
|---|---|---|
| **Claude** | `--output-format json` → `result`(=Code) + `usage.input/output_tokens` + `total_cost_usd` | voll (in/out + echte $) |
| **OpenCode** | JSONL, Zeile `type=step_finish` → `part.tokens.{input,output,reasoning,total}` + `part.cost` | voll (z.ai-Abo: cost=0) |
| **Codex** | druckt „tokens used" + Zahl in der Folgezeile | **nur Gesamt**, kein in/out-Split |
| **agy** | — | **nicht messbar → `?`** (nie erfinden) |

> **Kosten-Realität:** `total`-Tokens täuschen (Claude-`total` ist fast nur gecachter Input). Echte Kosten = **Ausgabe-Tokens × Preis**. Detail + Zahlen → Wertungs-Doc.

## 4. Fehler-Katalog / Reißleinen (was bricht, belegt)

| Symptom | Ursache | Reißleine / Fix |
|---|---|---|
| **Headless-Hänger, keine Ausgabe** | offenes stdin bei nicht-stdin-CLI | `stdin=DEVNULL` (s. §2) |
| **Prompt abgeschnitten** | Multi-Zeilen-Arg bei OpenCode/agy | Prompt einzeilig (Umbrüche → Space) |
| **OpenCode „retry-hängt" bei Dauerfehler** | interne Endlos-Retries | **harter Timeout** + Tree-Kill (`taskkill /F /T`) |
| **OpenCode liefert nur Zwischen-Erzählung, kein Schluss-Fazit** | Default-Format (`--format default`) gibt bei agentischem Multi-Schritt-Lauf die „let me read…"-Zwischensätze aus, aber nicht zuverlässig die finale Antwort (belegt: 614 Byte, RC=0, kein strukturiertes Fazit) | **`--format json`** nutzen → alle Ereignisse inkl. Schluss-Nachricht werden erfasst; für Auswertung ohnehin Pflicht |
| **`nocode` (Score 0, aber lief)** | Modell liefert keinen ```-Codeblock / kein `def` | als Reißleine werten, nicht als Fähigkeit; oft bei **xhigh** (s. §5) |
| **Codex-xhigh Timeout** | xhigh denkt auf harten Bauten >6 min | Codex-T2-Timeout auf **600 s** anheben (sonst exit -9) |
| **Kandidat friert Richter ein** | Endlosschleife im gebauten Code | Richter in eigenem Prozess, `JUDGE_T=20s`, hang→0 |
| **App läuft, headless nicht** | interaktive TUI ≠ `run`-Modus | **immer headless verifizieren** (s. §6) — Registry-Liste/App-Erfolg ≠ headless-Erfolg |
| **z.ai glm-4.7 / glm-4.5-air unzuverlässig** | headless nur ~1-2/6 Läufe Ausgabe | „unzuverlässig"-Flag; für Automatik glm-5-turbo/5.1/5.2 bevorzugen |
| **`setup refresh had errors` / `helper_unknown_error` (Codex, Windows workspace-write)** | pro Schreib-Wurzel fehlende Windows-ACL `WRITE_DAC` → Codex kann die enge Sandbox-Regel auf dem Zielordner nicht anlegen (`SetNamedSecurityInfoW failed: 5`); **kein Modell-Fehler** | **Ausweich:** `-s read-only` (Sandbox umgehen — `_archive/feedback_codex_readonly_umgeht_kaputte_sandbox_2026-09-11_claude-ext.md`). **Wurzel-Fix + Vorbehalt:** s. Runbook-Notiz unter der Tabelle |

> **Codex Windows-`workspace-write` — Runbook + Stand (2026-07-13):** Der Schreib-Bug ist *pro Schreib-Wurzel* eine fehlende Windows-ACL — Codex darf auf dem Zielordner die enge Sandbox-Regel nicht anlegen (das normale „Ändern"-Recht `M` reicht nicht, es fehlt „Berechtigungen ändern" `WRITE_DAC`). **Diagnose-/Reparatur-Folge** (belegt in `C:\tmp` + `G:\01_Agent_set-t`): (1) Sandbox-Log lesen `C:\Users\<user>\.codex\.sandbox\sandbox.<Datum>.log` → nach `SetNamedSecurityInfoW failed: 5`, `write ACE`, `errors=` + konkretem Zielpfad suchen; (2) **nur** diesen Zielordner reparieren, Admin-PowerShell `icacls <write-root> /grant:r "<user>:(WDAC)" /c` (kein pauschales Rechte-Setzen auf `C:\`/Profil/Repo); (3) Codex + PC neu starten; (4) `apply_patch`-Probe: anlegen → Inhalt lesen → löschen. **⚠ Ändert Sicherheits-ACLs → braucht bewusste Admin-Freigabe, NICHT autonom vom Router.** **Empirischer Vorbehalt (Hans-Wort-Prüfstand):** gilt pro Ziel und überträgt sich NICHT automatisch — `G:\01_Agent_set-r` **scheitert weiterhin** (2026-07-13 selbst getestet: `helper_unknown_error: setup refresh had errors`, keine Datei geschrieben), dort bleibt `-s read-only` der praktische Weg, bis dessen Schreib-Wurzel dieselbe ACL-Behandlung bekommt. Volles Runbook: Notiz [`regeln/_archive/feedback_codex_windows_workspace_write_recovery_2026-07-13.md`](../../regeln/_archive/feedback_codex_windows_workspace_write_recovery_2026-07-13.md) (aus dem abgebauten Set-T-Worktree ins Archiv gerettet).

## 5. Effort-Realität — mehr Nachdenken ≠ besser (belegt B+v3+v4+Review)

> **xhigh/high ist bei begrenzten Bau-/Review-Aufgaben dreimal in Folge netto-negativ.** Kein einziger Fall, wo xhigh eine Aufgabe rettet, die medium verpasst hätte; dafür Rückschritte + Auslieferungs-Brüche:
- gpt-5.4-mini: xhigh **Timeout** (v3) / 286s statt 25s (v4) — reiner Zeit-/Geld-Verlust
- glm-4.7: xhigh **`nocode` 15→0** (v4 Ledger) — xhigh *kippt* die Auslieferung
- haiku, gemini-3.5-flash: xhigh **15→14** (v4 Persona) — leichte Verschlechterung
- glm-4.5-air: xhigh **15→13** (v3 glob) — Verschlechterung

**Betriebs-Lehre:** medium/default ist der Default; xhigh nur bei belegt schwerer Aufgabe bewusst zuschalten, nie reflexhaft.

## 6. App ≠ headless — die Verifikations-Regel

Dass ein Modell in der **interaktiven App** (OpenCode-TUI, ChatGPT, agy-UI) läuft oder in der Modell-**Liste** steht, beweist **nicht**, dass der **headless `run`-Aufruf** durchläuft. Beispiele belegt: z.ai-Modelle interaktiv ok / headless flaky; OpenAI-OAuth in OpenCode listet gpt-5.6-sol — erst der Headless-Ping (`opencode run -m openai/gpt-5.6-sol` → exit 0) beweist die echte Erreichbarkeit. **Vor jeder Fähigkeits-Aussage: einmal headless feuern.**

---

> **Abgrenzung:** Dieses Doc = **Bedienung** (Achse A). „Welches Modell ist wie gut/teuer" (Achsen B/R/P + Kosten) → [REFERENZ_SYS-BENCH-01_CLI-Modell-Kosten](./REFERENZ_SYS-BENCH-01_CLI-Modell-Kosten.md). Rohdaten der Läufe → [`bench_data/`](../vorhaben/bench_data).


## Berührte Dateien (Etappe A2, 2026-08-05)

Betriebshandbuch fuer die vier CLIs — beschreibt die Bedienung bestehender Werkzeuge. `build.py`/`cli_adapter.py`/`ks_gate.py` sind als heute gueltiger Weg zitiert, `scripts/_archive/backend_adapter.py` als Legacy-Bau-Record.

<!-- reno:dateien -->
(keine)
<!-- /reno:dateien -->
