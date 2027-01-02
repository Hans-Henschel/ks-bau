> ⬆ **Konzept:** [KONZEPT_SYS-BENCH-01](../vorhaben/bau-system/920-sys-bench-01/KONZEPT_SYS-BENCH-01_Modell-Wertungsmatrix.md) · **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md)

# REFERENZ — CLI-Bedienung + Modell-Kosten/Fähigkeit (SYS-BENCH-01)

> **Zweck:** Die dauerhafte, autoritative Grundlage der Wertungsmatrix — **Achse A (technische Bedienung)** + **Kosten/Fähigkeit je Modell**. Kein Raten: Bedienung live-getestet (2026-07-11), Kosten/Fähigkeit aus dem **models.dev-Cache** (`~/.cache/opencode/models.json`), Codex-Modelle aus `~/.codex/models_cache.json`.
> **Frische:** `opencode models --verbose --refresh` (models.dev neu ziehen). Modellnamen/Preise ändern schnell — vor Wertung prüfen.

## Vier CLIs — Achse A (technische Bedienung), live belegt

> Es sind **vier** autonome CLIs, nicht drei — Claude ist auch nur ein Adapter.
> **Voll-Betriebshandbuch (Aufruf · Liefer-Mechanik · Fehler-Katalog/Reißleinen · Effort-Realität · App≠headless):** [REFERENZ_SYS-BENCH-01_CLI-Betrieb](./REFERENZ_SYS-BENCH-01_CLI-Betrieb.md). Die Tabelle unten ist die Kurz-Übersicht; die Betriebs-Details leben getrennt dort.

| CLI | Headless-Aufruf | Sub-Muster | Modelle (Quelle) | Gotchas (belegt) |
|---|---|---|---|---|
| **OpenCode** | `opencode run -m <prov/model> "…"` (`--format json`) | agentisches **Datei-Lesen** | `opencode models` (**+3 Kimi neu 2026-07-23**, s.u.) | volle `.cmd`-Pfad statt `cmd /c`; retry-hängt bei Dauerfehlern → harter Timeout nötig; `opencode models` listet auch Phantome/nicht-freigeschaltete |
| **Codex** | `codex exec --sandbox read-only` (Prompt via **stdin**) | **inline-stdin** (File-Read hängt headless auf Windows) | 6 (`~/.codex/models_cache.json`) | Modell-IDs NUR aus models_cache (nie raten); Datei-Lesen hängt (Sandbox Unix-only) → inline füttern |
| **agy** (Antigravity) | `agy --model "<Name>" -p "…"` | agentisches Datei-Lesen | 8 (`agy models`) | `--print-timeout` NACH dem Prompt/mit `=`; Namen mit Klammern exakt |
| **Claude** | `claude -p "…" --model <m> --output-format json` | agentisches Datei-Lesen | opus/sonnet/haiku | keine `<>`-Zeichen im Prompt (cmd-Umleitung); stdin = robustester Fütter-Weg für alle |

> **OpenCode-Neutralitäts-Befund (headless belegt, 2026-07-12):** OpenCode ist Mehr-Anbieter-Router-fähig — **zwei Logins gleichzeitig** (`opencode auth list`: **OpenAI `oauth`** + **Z.AI Coding Plan `api`**). Der OpenAI-OAuth erreicht **headless** auch das Frontier `openai/gpt-5.6-sol` (`opencode run -m openai/gpt-5.6-sol` → exit 0, „OK") — **kein API-Key nötig, der Abo-Login genügt** (widerlegt die frühere „ChatGPT-Abo sperrt Flaggschiffe"-Annahme für diesen Login). OpenCode hat zudem **native Agents** (`opencode agent create/list`, `run --agent`) und eine **eigene Permission-Schicht** am „build"-Agent (`allow`/`ask`/`deny`-Muster: `doom_loop: ask`, `external_directory: ask`, `question: deny`) = die **CLI-Andockstelle für KS-Enforcement** (Pendant zu Claudes `PreToolUse`-Hook). → direkt relevant für SYS-NEUTRAL-01 „OpenCode als Top-Router": Router-Gerüst + Frontier-Zugang + Enforcement-Haken existieren nativ.
>
> **Vertieft belegt (2026-07-12, lokale Typdefs + opencode.ai/docs):** (a) **Echte Subagenten** — natives `task`-Tool („Launch a new agent…", wortgleich Claude) + Agent-Modi `primary`/`subagent` (`@opencode-ai/sdk` `AgentConfig.mode`); der „build"-Router spawnt echte Subs, steuerbar per `permission.task`. (b) **Pre-Tool-Blocker** — Plugin-Haken `tool.execute.before` (Typ in `@opencode-ai/plugin/dist/index.d.ts:235`) feuert vor jedem Tool-Call und bricht ihn per `throw` ab (+ deklarativ `permission.ask`→`deny`); das **offizielle Doku-Beispiel ist wörtlich ein `.env`-Blocker** = exakt der KS-Secret-Riegel. **Folge:** Persona-Schutz + Secret-Riegel + Hauptordner-Sperre sind als reines OpenCode-Plugin nachbaubar — **kein Fork/Binary-Patch**. Der schwierigste Neutralitäts-Unbekannte („fällt Enforcement bei Fremd-CLI weg?") ist für OpenCode damit entschärft.

> **Neu 2026-07-23 — Kimi in OpenCode (belegt `opencode models --verbose` + models.dev-Cache):** OpenCode listet jetzt drei Kimi-Modelle (echte Namen aus dem Cache):
> - **`kimi-for-coding/k3` = Kimi K3** (Familie `kimi-k3`, 1M-Kontext, umschaltbares „max-effort"-Denken, `reasoning_options: effort=max`) — **Router-Kandidat** (Hans).
> - **`kimi-for-coding/kimi-for-coding` = Kimi K2.7 Code** (Familie `kimi-k2`, long-horizon agentic coding, release 2026-06-12).
> - **`kimi-for-coding/kimi-for-coding-highspeed` = Kimi K2.7 Code Fast** (schnelle K2.7-Variante).
>
> Kosten/Qualität (B·R·P) **noch nicht gebencht** → SYS-BENCH-01. Für den schlanken Adapter (W-NEU-ADAPTER-SLIM-1): Kimi ist ein weiteres **nativ-fremdes** Prüfer-/Router-Modell — `gegencheck.py`-Paarung nachgezogen (`build.py` nimmt Modell eh direkt per `--model`).

## DIE MATRIX — Modelle × (Bedienung · Kosten · Zweck · Qualität)

> **Zeilen = Modelle** (nach Rolle gruppiert), **Spalten = was belegt ist.** Kosten `$in/out` = nur Orientierung (Abos rechnen in Prompt-/Unit-Fenstern, s. u.). **Sub** = Sub-Bedienung getestet (✅ / ⚠ Auffälligkeit / ✗ / n.g. nicht getestet). **B·R·P** = Qualität Bau/Review/Plan — **R (Review) + B (Bau) gefüllt 2026-07-12** (B inkl. Härte-Nachläufe v3 synth. + v4 KS-nah) → s. Sektionen „Review-Ergebnis" + „Bau-Ergebnis" + „Bau-Härte-Nachläufe" unten; **P (Plan) noch offen (🔲)**.

### Frontier — schwerer Bau / tiefes Reasoning
| Modell | CLI | Zweck (Hersteller) | $ in/out | Sub | B·R·P | Abo-Last |
|---|---|---|---|---|---|---|
| gpt-5.6-sol | Codex/OC | frontier professional | 5/30 | ✅ | 🔲🔲🔲 | Codex-Fenster |
| claude-opus-4-8 | Claude/agy | complex agentic coding | 5/25 | ✅ | 🔲🔲🔲 | Max · Opus 4× (agy) |
| gpt-5.5 | Codex/OC | coding/professional | 5/30 | ✅ | 🔲🔲🔲 | Codex-Fenster |
| gemini-3.1-pro | agy | advanced reasoning + computer-use | 2/12 | ⏱ (High timeout P2) | 🔲🔲🔲 | Units |
| glm-5.2 | OC/zai | long-horizon project-scale eng. | 1.4/4.4 | ✅ | 🔲🔲🔲 | z.ai 3× |
| glm-5.1 | OC/zai | agentic coding (Vorgänger) | 0.97/3.04 | ✅ | 🔲🔲🔲 | z.ai Coding-Plan |
| glm-5 | OC | complex systems design | 1/3.2 | ✅ | 🔲🔲🔲 | ersetzt durch 5.2 |
| **deepseek-v4-pro** | OC | advanced reasoning, long-horizon | **0.44/0.87** | n.g. | 🔲🔲🔲 | eigene API |
| **kimi-for-coding/k3** = **Kimi K3** | OC | frontier coding, 1M-Kontext, max-effort thinking (**Router-Kandidat**, Hans) | ? | n.g. | 🔲🔲🔲 | neu 2026-07-23, benchen |
| kimi-for-coding = **Kimi K2.7 Code** | OC | long-horizon agentic coding | ? | n.g. | 🔲🔲🔲 | neu 2026-07-23, benchen |
| -highspeed = **Kimi K2.7 Code Fast** | OC | schnelle K2.7-Variante | ? | n.g. | 🔲🔲🔲 | neu 2026-07-23, benchen |

### Balanced — Alltags-Bau
| Modell | CLI | Zweck | $ in/out | Sub | B·R·P | Abo-Last |
|---|---|---|---|---|---|---|
| gpt-5.6-terra | Codex/OC | balance intelligence/cost | 2.5/15 | ✅ | 🔲🔲🔲 | Codex-Fenster |
| claude-sonnet-4-6 | Claude/agy | speed + intelligence | 3/15 | ✅ | 🔲🔲🔲 | Max (Pool m. Opus) |
| **gemini-3.5-flash** | agy | „frontier agentic/coding" (schlägt 3.1 Pro) | 1.5/9 | ✅ | 🔲🔲🔲 | Units |
| gpt-5.4 | Codex/OC | affordable professional | 2.5/15 | ✅ | 🔲🔲🔲 | Codex-Fenster |
| nemotron-3-ultra | OC | long-running agents (open) | 0.5/2.2 | ✅ | 🔲🔲🔲 | frei/OpenRouter |

### Cheap / Sub — Routing · Bulk · schnelle Helfer
| Modell | CLI | Zweck | $ in/out | Sub | B·R·P | Abo-Last |
|---|---|---|---|---|---|---|
| gpt-5.6-luna | Codex/OC | cost-sensitive high-volume | 1/6 | ✅ Codex · ⚠ OC-Phantom | 🔲🔲🔲 | Codex-Fenster |
| gpt-5.4-mini | Codex/OC | strongest mini / subagents | 0.75/4.5 | ✅ | 🔲🔲🔲 | Codex-Fenster |
| gpt-5.4-nano | OC | classification/extraction/ranking | 0.2/1.25 | n.g. | 🔲🔲🔲 | — |
| claude-haiku-4-5 | Claude | fastest, near-frontier | 1/5 | ✅ | 🔲🔲🔲 | Max |
| gemini-3.1-flash-lite | agy | low-latency high-volume | 0.25/1.5 | n.g. | 🔲🔲🔲 | Units |
| deepseek-v4-flash | OC | high-throughput | 0.14/0.28 | ✅ (free-Variante ✗ read) | 🔲🔲🔲 | eigene API |
| glm-5-turbo | OC/zai | agent execution / tool-calling | 1.2/4 | ✅ | 🔲🔲🔲 | z.ai 3× |
| glm-4.7 | OC/zai | mid-complexity, schnell | 0.6/2.2 | ✅ | 🔲🔲🔲 | z.ai 1× |
| glm-4.5-air | OC/zai | GLM-Air (kleinste) | — | ✅ | 🔲🔲🔲 | z.ai Coding-Plan |
| big-pickle | OC | deliberate analysis | **frei** | ✅ | 🔲🔲🔲 | frei |
| mimo-v2.5 / hy3 | OC | agentic / reasoning, günstig | frei/0.06+ | mimo ✅ | 🔲🔲🔲 | frei/OpenRouter |

### Raus / Spezial (nicht in den Test-Ring)
| Modell | CLI | Grund |
|---|---|---|
| glm-5v-turbo | OC | z.ai-API-belegt „**subscription plan does not yet include access to GLM-5V-Turbo**" (2026-07-11) → über OpenCode nicht nutzbar, retry-hängt. **Bestätigt: Hans selbst geprüft — geht wirklich nicht.** |
| gpt-5.6 (plain) | — | **kein offizielles Modell** (nur sol/terra/luna); BadRequest |

**z.ai Coding-Plan — empirisch belegt 2026-07-11 (alle via `opencode run -m zai-coding-plan/…`):** glm-4.5-air ✅ · glm-4.7 ✅ · glm-5-turbo ✅ · glm-5.1 ✅ · glm-5.2 ✅ — **5 von 6 laufen**; nur glm-5v-turbo verweigert (s. o.). *(Anlaufen ≠ zuverlässig: der Review-Test 2026-07-12 mit 3× belegt, dass **glm-4.7 + glm-4.5-air headless nur ~1-2 von 6 Läufen überhaupt Ausgabe liefern** — fähig, aber Reißleine „unzuverlässig". glm-5-turbo/5.1/5.2 liefern sauber.)*

*Gruppen sind grob; ein Frontier-Modell taugt auch als teurer Sub, ein Cheap-Modell reißt Frontier-Aufgaben. Genau das misst B·R·P.*

## Review-Ergebnis — R-Spalte gefüllt (Achse B · 2026-07-12)

> Erste objektiv gewertete Spalte. 15 Modelle prüfen `target_review_v2.py` (8 bekannte Bugs). **Recall** = Treffer/8, **Precision** = Treffer/Meldungen. **Zwei Intelligenz-Stufen** (mittel · xhigh/high), 3× gemessen (gegen Flakiness). Lieferung: Codex+Claude inline-stdin, agy+OpenCode agentisches Lesen aus isoliertem Ordner. **Rohdaten durable:** [`bench_data/rev_R_2026-07-12.tsv`](../belege/bench_data/rev_R_2026-07-12.tsv) + [`bench_data/rev_R_zai_2026-07-12.tsv`](../belege/bench_data/rev_R_zai_2026-07-12.tsv) (z.ai-Nachlauf).

| Modell | R mittel rec/prec | Zeit | R xhigh rec/prec | Zeit | Stabil | Urteil |
|---|---|---|---|---|---|---|
| **gemini-3.5-flash** | **1.00**/1.00 | 47s | **1.00**/1.00 | 40s | 3/3 | ⭐ Top-Qualität |
| **big-pickle** (frei) | 0.96/1.00 | 17s | 0.96/1.00 | 16s | 3/3 | ⭐ gratis + schnell |
| **glm-5-turbo** (z.ai) | 0.96/1.00 | **12s** | 0.88/1.00 | 14s | 3/3 | ⭐ schnellster starker |
| gpt-5.6-sol | 0.92/1.00 | 14s | **1.00**/1.00 | 12s | 3/3 | stark, xhigh→1.0 |
| gpt-5.6-terra | 0.92/1.00 | 9s | 0.96/1.00 | 15s | 3/3 | stark + schnell |
| gpt-5.6-luna | 0.83/0.96 | 12s | 0.96/1.00 | 24s | 3/3 | xhigh hilft klar |
| gpt-5.4-mini | 0.88/1.00 | 25s | 0.88/1.00 | **125s** ⚠ | 3/3 | xhigh nur langsamer |
| opus-4-8 | 0.88/1.00 | 24s | 0.88/1.00 | 32s | 3/3 | teuer, **kein** Vorsprung |
| sonnet-4-6 | 0.88/1.00 | 16s | 0.88/1.00 | 17s | 3/3 | = haiku |
| haiku-4-5 | 0.88/1.00 | 30s | 0.88/1.00 | 32s | 3/3 | = opus, billiger |
| glm-5.2 | 0.88/1.00 | 36s | 0.88/1.00 | 44s | 3/3 | solide |
| glm-5.1 | 0.88/1.00 | 42s | 0.88/1.00 | 58s | 3/3 | solide |
| gemini-3.1-pro | 0.88/1.00 | 109s | 0.88/1.00 | 85s | 2/3 ⚠ | schlechter+langsamer als Flash |
| glm-4.7 | FAIL (0/3) | — | 1.00/1.00 | 19s | 1/3 ⚠ | fähig, **unzuverlässig** headless |
| glm-4.5-air | FAIL (0/3) | — | 0.94/1.00 | 17s | 2/3 ⚠ | fähig, **unzuverlässig** headless |

**Befunde:** (1) **xhigh lohnt bei Reviews fast nie** — nur codex gewinnt (sol 0.92→1.0, luna 0.83→0.96); Claude/Gemini/GLM null Gewinn, codex-mini xhigh 5× langsamer umsonst. (2) **opus = sonnet = haiku = 0.88** — teuer kauft nichts. (3) **Gratis/billig schlägt Frontier**: big-pickle + gemini-flash + glm-5-turbo ≥ Opus. (4) gemini-3.1-**Pro** underperformt + flaky → **Flash** ist besser & billiger. (5) glm-4.7 / glm-4.5-air fähig aber headless-unzuverlässig → Reißleine „unzuverlässig". (6) Blinder Fleck `no_zero_guard` (Z.19) trennt Spitze vom Pulk.

> ⚠ **Schwierigkeitsstufe:** mittelschwere Datei — Qualität liegt eng (0.83-1.0). Für die *Decke* bei sehr subtilen Bugs bräuchte es eine v3. **Zeit · Verfügbarkeit · Zwei-Stufen-Vergleich** sind voll aussagekräftig.

## Bau-Ergebnis — B-Spalte (Achse B · Bau · 2026-07-12)

> Zweite objektiv gewertete Spalte. 15 Modelle bauen eine Funktion aus Spec, **versteckte Tests** werten (0–1). Zwei Aufgaben (Dauer-Parser mittel · Ausdrucks-Rechner schwer), zwei Stufen (mittel · xhigh/high), 2× gemessen. Lieferung: Codex+Claude inline-stdin, agy+OpenCode einzeilige Inline-Spec (kein Datei-Umweg). **Tokens + echte $/Aufgabe mitgemessen** (agy meldet keine → `?`). **Rohdaten durable:** [`bench_data/bau_B_2026-07-12.tsv`](../belege/bench_data/bau_B_2026-07-12.tsv) — nicht mehr per Hand nachgezogen.

| Modell | B (Fails) | Zeit Ø | out-tok | $/Aufg | Urteil |
|---|---|---|---|---|---|
| **gemini-3.5-flash** (agy) | **1.00** (0) | **12s** ⚡ | ? | Abo | ⭐ schnellster perfekt |
| gpt-5.6-terra (codex) | **1.00** (0) | 13s | ? | Abo | stark + schnell |
| gpt-5.6-sol (codex) | **1.00** (0) | 15s | ? | Abo | stark |
| gpt-5.6-luna (codex) | **1.00** (0) | 18s | ? | Abo | stark |
| opus-4-8 (claude) | **1.00** (0) | 23s | 1239 | **$0.183** | teuer, **kein** Vorsprung |
| gemini-3.1-pro (agy) | **1.00** (0) | 25s | ? | Abo | solide |
| glm-4.5-air (z.ai) | **1.00** (0) | 37s | 302 | gratis | hier stabil (Review flaky!) |
| glm-5.1 (z.ai) | **1.00** (0) | 38s | 309 | gratis | solide gratis |
| haiku-4-5 (claude) | **1.00** (0) | 45s | **4684** ⚠ | $0.046 | token-hungrig |
| glm-5.2 (z.ai) | **1.00** (0) | 64s | 364 | gratis | solide gratis |
| gpt-5.4-mini (codex) | **1.00** (0) | 81s* | ? | Abo | *ein 548s-xhigh-Ausreißer |
| big-pickle (frei) | 0.98 (1) | 20s | 307 | gratis | ⭐ gratis, fast perfekt |
| **sonnet-4-6** (claude) | 0.93 (3) | 14s | 321 | $0.100 | **teuer UND patzt** |
| glm-4.7 (z.ai) | 0.91 (1) | 42s | 319 | gratis | 🔴 einmal 4/15, headless-flaky |
| glm-5-turbo (z.ai) | 0.85 (2) | 32s | 245 | gratis | 🔴 einmal 0/15 (kein Code) |

**Befunde:** (1) **Bau-Grundkompetenz = Tischeinsatz** — 11/15 perfekt; die Trennung liegt in Ausreißern/Tempo/Kosten, nicht oben. (2) **mittel→xhigh hebt Bau-Qualität NICHT** — Perfekte auf beiden Stufen perfekt, sonnet patzt auf beiden; xhigh verbrennt nur Zeit/Tokens (wie Review). (3) **Gratis/billig = Frontier-Qualität**: gemini-flash (schnellster perfekt), z.ai-glm, big-pickle alle 1.00 zu $0 — opus 1.00 zu **$0.18** = Verschwendung. (4) **Anomalie sonnet-4-6**: Spec zu simpel gelesen — Kombi-Einheiten (`1h30m`, `10s5m`) abgelehnt, auch xhigh unbehoben → teuer **und** fehlerhaft. (5) **Reißleinen bestätigt** (deckt Review): glm-4.7 (4/15) + glm-5-turbo (0/15 nocode) headless-unzuverlässig. (6) **Kosten-Realität — tot-tok täuscht**: opus-tot ist fast nur gecachter Input; echte Kosten = **Ausgabe-Tokens × Preis** → opus $0.18, haiku $0.046 (viele Tokens, billig/Token), Flat/z.ai $0. **Router-Lehre (Hans 2026-07-12): kleine Bauten → billige/Flat-Modelle; opus nur für echt schwere Bauten.**

> ⚠ **Schwierigkeitsstufe:** beide Aufgaben für kompetente Modelle lösbar → Decke klumpt bei 1.00. Für die *Spitze* bräuchte es härtere Bauten → **erledigt in v3 + v4** (nächste Sektion). **Zeit · Verfügbarkeit · Tokens/Kosten · Zwei-Stufen-Vergleich** sind voll aussagekräftig.

## Bau-Härte-Nachläufe — v3 (synthetisch härter) + v4 (KS-nah) · 2026-07-12

> Zwei Nachläufe gegen die Decken-Klumpung der ersten B-Spalte. **v3** = härtere synthetische Bauten (`glob_match` mit `?`/`*`/Escape · `eval2` mit unärem Minus). **v4** = **echte KS-Nähte**: `evaluate` (Persona-Schutz-Kern, Referenz = realer `persona.py`-Code 1:1) + `count_live_entries` (Ledger-Schnitt-Kern). Je 15 versteckte Tests/Aufgabe, zwei Stufen (mittel · xhigh/high), 1× gemessen. Lieferung wie B. **Rohdaten durable:** [`bench_data/bau_v3_2026-07-12.tsv`](../belege/bench_data/bau_v3_2026-07-12.tsv) · [`bench_data/bau_v4_2026-07-12.tsv`](../belege/bench_data/bau_v4_2026-07-12.tsv).

**Zusammenfassung je Modell** (Σ = perfekt auf beiden Aufgaben × beiden Stufen; sonst der/die Patzer benannt):

| Modell | v3 (härter synth.) | v4 (KS-nah) | Muster |
|---|---|---|---|
| gpt-5.6-sol (codex) | ✅ 4/4 | ✅ 4/4 | makellos |
| gpt-5.6-terra (codex) | ✅ 4/4 | ✅ 4/4 | makellos + schnell (10-24s) |
| opus-4-8 (claude) | ✅ 4/4 | ✅ 4/4 | makellos, aber **$0.13-0.42/Aufg** |
| sonnet-4-6 (claude) | ✅ 4/4 | ✅ 4/4 | **rehabilitiert** (B-Patzer war Spec-Lesart, nicht Können); winziger Token-Fußabdruck |
| gemini-3.1-pro (agy) | ✅ 4/4 | ✅ 4/4 | makellos |
| gemini-3.5-flash (agy) | ✅ 4/4 | Persona xhigh 14/15 | 1 xhigh-Rückschritt |
| glm-5.2 (z.ai) | ✅ 4/4 | ✅ 4/4 | makellos gratis |
| glm-5.1 (z.ai) | ✅ 4/4 | ✅ 4/4 | makellos gratis |
| glm-5-turbo (z.ai) | ✅ 4/4 | ✅ 4/4 | **gratis + schnellster** (Ledger 7s) |
| glm-4.5-air (z.ai) | glob xhigh 13/15 | ✅ 4/4 | v3-xhigh-Rückschritt, v4 sauber |
| haiku-4-5 (claude) | ✅ 4/4 | Persona xhigh 14/15 | token-hungrig (8-11k), 1 xhigh-Rückschritt |
| gpt-5.6-luna (codex) | glob mittel 12/15 | Persona 14/15 (beide) | leichte Persona-Schwäche |
| gpt-5.4-mini (codex) | **eval xhigh TIMEOUT** (601s, exit-9) | Persona 14/15; xhigh 286s/188s | 🔴 xhigh = Zeit-/Auslieferungsrisiko |
| glm-4.7 (z.ai) | mittel-Wackler (14/12), xhigh sauber | **Ledger xhigh 0/15 (nocode)** | 🔴 headless-unzuverlässig |
| big-pickle (frei) | **eval mittel 0/15 (leer)**, xhigh ok | **Ledger 4/15 (beide Stufen)** | 🔴 echtes Ledger-Unvermögen |

**Befunde (bestätigen + verschärfen die B-Spalte):**
1. **Decke hält auch an echtem KS-Code** — 9/15 in v4 makellos 4/4, 10/15 in v3. Bau-Kompetenz an unseren eigenen Nähten ist **Grundausstattung**, kein Trennmerkmal.
2. **Genau ein echter Fähigkeits-Ausreißer:** `big-pickle` scheitert am Ledger-Schnitt (4/15, beide Stufen) — kein Zufall, echtes Unvermögen. (In v3 zusätzlich ein Leer-Output-Patzer bei mittel.)
3. **xhigh dritter Datensatz in Folge netto-negativ:** Rückschritte statt Gewinn — gpt-5.4-mini (v3 eval-TIMEOUT · v4 286s), glm-4.7 (v4 Ledger 15→0 nocode), haiku + gemini-flash (v4 Persona 15→14), glm-4.5-air (v3 glob 15→13). **Kein einziger Fall, wo xhigh eine perfekte Bau-Aufgabe rettet, die mittel verpasst hätte.**
4. **Reißleinen erneut bestätigt:** glm-4.7 + big-pickle headless-unzuverlässig (deckt Review + B).
5. **Kosten-Sieger unverändert:** glm-5-turbo / glm-4.5-air / sonnet-medium — makellos, gratis bzw. winziger Token-Fußabdruck, schnell. **opus zahlt $0.13-0.42/Aufgabe für exakt dieselben 15/15.**

> **Router-Lehre gehärtet (Hans 2026-07-12, KONZEPT §6):** kleine/mittlere Bauten → billiger Flach-Läufer (turbo/air/sonnet-medium); **niemals reflexhaft die teure Denkstufe** — sie kostet real und kann die Auslieferung kippen (nocode/Timeout). Teure Frontier-Stufe nur für echt schwere Bauten reservieren.

## Modell-Specs — Context-Fenster + Intelligenz-Leiter (models.dev / CLI-Registry, 2026-07-12)

> Beide auf Hans-Wunsch als eigene Specs. Context = **Modell**-Fenster (offiziell); Intelligenz-Leiter = die je CLI **setzbaren** Denk-Stufen (getestet: mittel + xhigh/high).

| Modell | Context (Modell) | Intelligenz-Leiter (setzbar) |
|---|---|---|
| gpt-5.6 sol/terra/luna | ~1,05M *(Codex-Session kompaktiert auf ~372k Arbeitsfenster)* | low·medium·high·xhigh·max·ultra *(luna nur bis xhigh)* |
| gpt-5.4-mini | 400k | low·medium·high·xhigh |
| opus-4-8 | **1M** | low·medium·high·xhigh·max (`--effort`) |
| sonnet-4-6 | 1M | low·medium·high·xhigh·max |
| haiku-4-5 | 200k | low·medium·high·xhigh·max |
| gemini-3.1-pro | 1M | low·high *(kein medium)* |
| gemini-3.5-flash | 1M | low·medium·high |
| glm-5.2 / 5.1 / 5-turbo | 1M / 200k / 200k | `--variant` minimal·low·high·max |
| glm-4.7 / 4.5-air | 205k / 131k | `--variant` minimal·low·high·max |
| big-pickle (frei) | 200k | high/max akzeptiert |

> **Context-Korrektur (2026-07-12):** gpt-5.6 hat **~1M** Modell-Fenster — die früher genannten „372k" waren ein Codex-internes Arbeits-/Kompaktier-Limit, nicht das Modell-Fenster.

## Kosten + Fähigkeit je Modell (models.dev, $ /Mio Token)

> `in/out` = API-Preis (= was das Abo im Hintergrund näherungsweise abrechnet). Flags: **R**easoning · **T**ool-Call · **S**tructured-Output. `ctx` = Kontextfenster.

### Quasi-gratis am Punkt (Abo-nativ) — API-Äquivalent zur Orientierung
| Modell (CLI) | in/out | ctx | Flags | Zweck (models.dev) |
|---|---|---|---|---|
| `deepseek-v4-flash-free` (OpenCode) | 0/0 (API-Äq. 0.14/0.28) | 200k | R T S | schnelles Coding/Chat |
| `big-pickle` (OpenCode) | 0/0 | 200k | R T S | Reasoning, deliberate Analyse |
| `nemotron-3-ultra-free` (OpenCode) | 0/0 | 1M | R T | größtes Open-Weight |
| `north-mini-code-free` (OpenCode) | 0/0 | 256k | R T S | Cohere Coding, praktisch |
| `glm-4.7` / `glm-5.1` (zai-Abo) | 0/0 (API-Äq. glm-5.2 1.4/4.4) | 200k | R T (S) | GLM hybrid Reasoning/Coding |

### Günstig
| Modell | in/out | ctx | Flags | Zweck |
|---|---|---|---|---|
| `deepseek-v4-flash` | 0.14/0.28 | 1M | R T S | ökonomisches Reasoning |
| `gpt-5.4-nano` | 0.2/1.25 | 400k | R T S | Routing/Extraktion, billigste Lane |
| `gemini-3.1-flash-lite` (agy) | 0.25/1.5 | 1M | R T S | Low-Latency, High-Volume |
| `gpt-5.4-mini` | 0.75/4.5 | 400k | R T S | Coding-Subagents, schnell |
| **`gpt-5.6-luna`** (Codex/OpenCode) | **1/6** | 1M | R T S | **kosten-effizientes 5.6, high-volume** |
| `claude-haiku-4-5` (Claude) | 1/5 | 200k | R T S | schneller Claude-Arbeiter |
| `glm-5.2` (OpenCode) | 1.4/4.4 | 1M | R T S | long-horizon Coding-Agent |
| `gemini-3.5-flash` (agy) | 1.5/9 | 1M | R T S | schnelles multimodales Reasoning |

### Mittel
| Modell | in/out | ctx | Flags | Zweck |
|---|---|---|---|---|
| `gemini-3.1-pro` (agy) | 2/12 | 1M | R T S | komplexes Reasoning/Coding |
| **`gpt-5.6-terra`** (Codex/OpenCode) | **2.5/15** | 1M | R T S | **balanced 5.6, everyday** |
| `claude-sonnet-4-6` (Claude/agy) | 3/15 | 1M | R T S | Coding-Agent-Arbeitspferd |

### Frontier
| Modell | in/out | ctx | Flags | Zweck |
|---|---|---|---|---|
| **`gpt-5.6-sol`** (Codex/OpenCode) | **5/30** | 1M | R T S | **frontier agentic coding** |
| `gpt-5.5` / `gpt-5.6` (OpenCode) | 5/30 | 1M | R T S | frontier default |
| `claude-opus-4-8` (Claude/agy) | 5/25 | 1M | R T S | härtestes Reasoning/Coding |

### Premium (Vorsicht Kosten)
| Modell | in/out | Zweck |
|---|---|---|
| `gpt-5.4-pro` / `gpt-5.5-pro` | 30/180 | höchste Genauigkeit, langsam |
| `claude-opus-4-1` | 15/75 | Alt-Flagship |

## Kern-Beobachtung (fürs Wertungs-Design)

- **Preis-Fächer innerhalb einer Familie ist riesig:** gpt-5.6 `luna 1/6` → `terra 2.5/15` → `sol 5/30` = **5×**. Genau hier lebt die „ausreichend zu 1/5 des Preises"-Frage.
- **API-Preis ist nur die Orientierung — die Abos rechnen anders** (s. § Abo-Abrechnung): nicht in Token, sondern in **Prompts/Compute pro Zeitfenster**, wobei starke Modelle **3–4× mehr Kontingent** fressen. „gratis im Abo" verschleiert genau das.
- **Fähigkeits-Flags sind fast überall gleich** (R/T/S) — die *Qualität* trennt models.dev NICHT; die muss **unser Test** liefern (= Achse B, Sinn der Matrix).

---

## Zweck — welches Modell wofür (Hersteller-belegt, Recherche 2026-07-11)

> Aus Anbieter-Modellkarten (OpenAI/Anthropic/Google/z.ai/DeepSeek/NVIDIA/Cohere/Tencent), Zweck-Zitate wörtlich. Quellen im PROT/Sub-Transkript.

**Frontier — schwerer Bau / tiefes Reasoning:**
- `gpt-5.6-sol` — „frontier complex professional" (einziges mit `max`-Effort)
- `claude-opus-4-8` — „complex agentic coding and enterprise"
- `gemini-3.1-pro` — „advanced reasoning across modalities" (#1-Reasoning-Claim) + Computer-Use
- `deepseek-v4-pro` — „advanced reasoning, long-horizon agent" — **auffällig billig** (~$0.44/$0.87)
- `glm-5.2` — „long-horizon tasks, project-scale engineering"
- `gpt-5.5` — „new class for coding and professional work"

**Balanced — Alltags-Bau:**
- `gpt-5.6-terra` — „balance intelligence and cost"
- `claude-sonnet-4-6` — „best combination of speed and intelligence"
- `gemini-3.5-flash` — „most intelligent for sustained frontier agentic/coding" (schlägt lt. Google 3.1 Pro auf Terminal-Bench)

**Cheap / Bulk / Sub — Routing, Extraktion, schnelle Helfer:**
- `gpt-5.6-luna` — „cost-sensitive high-volume" · `gpt-5.4-mini` — „strongest mini for coding + subagents" · `gpt-5.4-nano` — „classification, extraction, ranking, sub-agents"
- `claude-haiku-4-5` — „fastest, near-frontier" · `gemini-3.1-flash-lite` — „low latency, high-volume" · `deepseek-v4-flash` — high-throughput · `big-pickle` (gratis) — „deliberate analysis"

**Spezial:** `glm-5v-turbo` — Vision→Code / GUI-Agents (aber im z.ai-Coding-Plan **gesperrt**).

## Abo-Abrechnung — die versteckte Realität (nicht Token, sondern Fenster/Units)

> Der Token-Preis oben ist die *Orientierung*. Die Abos rechnen in **Prompts/Compute pro Zeitfenster**; stärkere Modelle fressen mehr Kontingent — das ist die echte versteckte Kost.

| Abo | Metering | Stärke-Aufschlag | Sperren |
|---|---|---|---|
| **Codex / ChatGPT** | 5-Std-Fenster, CLI+Web+IDE geteilt; Overage-Credits | — | neuestes Flaggschiff + `*-pro` auf ChatGPT-Konto generisch gesperrt (nur API-Key) — **aber `sol` läuft in Hans' Setup (gemessen)** → Auth vorhanden |
| **z.ai Coding Plan** | Prompts/5h+Woche (Lite ~80 · Pro ~400 · Max ~1600) | **glm-5.2 / 5-turbo = 3× Kontingent** in Stoßzeit; glm-4.7 = 1× | glm-5v-turbo (Vision) nicht enthalten |
| **Claude Max** | 5-Std-Fenster + 7-Tage-Cap; Opus+Sonnet teilen Pool | Opus→Sonnet Auto-Switch bei ~20–50 % | keine Overage (harte Caps) |
| **Antigravity / Google AI Pro** | Compute-„Units", 5-Std-Refresh | **Opus-4.6-Thinking ~4× Units** vs. Gemini | — |

**Folge für Netto-Kosten:** ein Frontier-Modell kostet nicht nur mehr $, es **verbrennt das begrenzte Fenster-Kontingent 3–4× schneller** → im Abo-Alltag ist „billig + ausreichend" doppelt wertvoll.

## Empfohlenes Test-Set (Kosten-Spreizung × Rolle) — „worauf einschränken"

> Nicht alle ~45 testen — ein **repräsentatives Set über die Preis-Kurve**, je Rolle + je CLI ein Vertreter, damit die Preis/Leistungs-Kurve sichtbar wird.

| CLI | Frontier | Balanced | Cheap/Sub |
|---|---|---|---|
| **Codex** | gpt-5.6-sol | gpt-5.6-terra | gpt-5.6-luna · gpt-5.4-mini |
| **Claude** | opus-4-8 | sonnet-4-6 | haiku-4-5 |
| **agy** | gemini-3.1-pro | gemini-3.5-flash | gemini-3.1-flash-lite |
| **OpenCode** | deepseek-v4-pro · glm-5.2 | glm-5.2 | deepseek-v4-flash · big-pickle (frei) |

~14 Modelle, spannen **gratis → $5/$30**. Deckt jede Rolle × jede CLI × jede Preis-Stufe ab. *(Detail-Kalibrierung + Aufgaben-Arten → KONZEPT §4.)*


## Berührte Dateien (Etappe A2, 2026-08-05)

Mess- und Kostenprotokoll (Preistabellen, Rohdaten-Verweise). Die einzige Code-Erwaehnung mit Verb berichtet ueber eine Aenderung im fremden Ticket W-NEU-ADAPTER-SLIM-1 — Zustandsbericht, keine Aenderungsabsicht dieses Docs.

<!-- reno:dateien -->
(keine)
<!-- /reno:dateien -->
