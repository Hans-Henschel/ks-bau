> ⬆ **Übersicht:** [RENOVATION_PLAN](../vorhaben/RENOVATION_PLAN.md) · **Typ:** Referenz (Nachschlagewissen, kein Bauplan) ·
> **Stand:** 2026-10-12 · **Status:** **v0.1 — Vorschlag, KEIN Bau-Go.**

# REFERENZ — Modell-Kategorien v0.1 (Hand-Kategorisierung als Wertungs-Brücke)

> **Diese Datei ist eine Übergangs-Lösung.** Sie ersetzt die heutige, dünn/veraltet gewordene
> Modell-**Wertung** durch eine **von Hand pflegbare Kategorisierung** — bis eine **organische
> Wertung aus echten Läufen (LangSmith)** existiert. Sie ist keine Messung, sondern eine
> begründete Einordnung; wo eine öffentliche Quelle fehlt, steht das ausdrücklich dabei.
>
> **Kanonische Stärke-Labels:** `frontier` · `stark` · `leicht-schnell` — der Code wird bei der
> Verdrahtung (`SYS-MODELLKARTE-01`) darauf angeglichen (heute nutzt `model_scores.py:173` noch
> `frontier`/`balanced`/`cheap`; die preis-konnotierten Namen `balanced`/`cheap` fallen weg,
> weil die Achse Fähigkeit misst, nicht Preis — Hans-Entscheid 2026-08-18).

## Hans-Ebene (Ebene A) — was das hier ist

Jedes Werkzeug (Claude, OpenCode, Antigravity) kennt eine lange Liste Modell-Namen. Bisher hing an
jedem Namen eine **Wertung**, die kaum noch gepflegt wurde. Diese Datei gibt jedem Modell stattdessen
**zwei einfache Schubladen**: **wie stark** es grob ist (Spitze / solide / leicht-schnell) und **wofür**
es im Bausystem am besten taugt (Code bauen / Pläne prüfen / Code auditieren / recherchieren).

**Wichtige Trennung (v0.1):** Eine Denkstufe wie `-high`/`-low` ist **kein eigenes Modell** — es ist
**dasselbe Modell**, das mehr oder weniger nachdenken darf. Darum steht das Urteil jetzt in **zwei
verknüpften Tabellen**: **Tabelle A** trägt das Urteil **einmal je echtem Modell**; **Tabelle B**
  listet 101 Abrufnamen (die genauen Strings in dieser Handtabelle) und verweist für das
Urteil auf Tabelle A. So bleibt jeder Name auffindbar, aber die Wertung steht nur an einer Stelle.

**Die zwei Achsen (in Tabelle A):**
- **Stärke** (genau eine): `frontier` (Spitzenklasse, stärkste Reasoning-/Code-Fähigkeit, langsamer/teurer) ·
  `stark` (solide Mittelklasse, brauchbar für die meiste Arbeit) ·
  `leicht-schnell` (lightweight, schnell/günstig, für einfache/gut abgegrenzte Aufgaben).
- **Einsatz** (ein Primär-, optional ein Zweitgebiet): `bau` (Code) · `pruefung` (Plan-Gegencheck/Kontra) ·
  `audit` (Code-Audit nach Bau) · `recherche` (Bulk-Lesen/Zusammenfassen/Kartieren) · `allrounder` (nur wenn nichts dominiert).

---

## Tabelle A — Basismodelle (das Urteil, einmal je echtem Modell)

`klein` (`ja` oder `—`) bezeichnet die Kleinliste nach R1 (Haiku, Luna,
DeepSeek/GLM/Qwen Flash), unabhaengig von Staerke und Freigabe (#5536).
Die Registry leitet erlaubte Basisnamen aus jeder nichtleeren Freigabe in A
und den normalisierten Abrufnamen in B ab; Claude-Kurznamen bleiben ausgenommen.
Bei Freigabe mit mindestens einem Abrufnamen in Tabelle B muss `hersteller` eine kleingeschriebene Kennung der Form `[a-z][a-z0-9-]*` sein, kein Platzhalter (`unknown`, `unbekannt`, `unbelegt`, `tbd`, `offen`, `none`, `null`, `na`, `n-a`, `stealth`, `test`).
Die Karte ist dafuer die einzige Eintragsstelle. Ungueltige oder leere Tabellen,
unbekannte Freigabe-Zeichen und eine leere abgeleitete Liste brechen beim ersten
Zugriff auf die Kartenliste laut mit Dateipfad und Grund ab, nicht beim Import;
die Karte ist dann zu reparieren. Ein im Prozess ausdruecklich gesetztes
`FAMILIEN_ALLOWLIST = {}` schaltet als Notschalter nur den Familien-Filter ab.
Es ersetzt keine lesbare Karte: Die Wahl braucht weiterhin die Freigaben daraus;
eine kaputte Karte ist auch mit diesem Notschalter zu reparieren.

Die ausdrueckliche Claude-Namenspruefung akzeptiert Karten- oder Katalog-Namen;
die automatische Wahl verwendet weiter nur die Karte. Der Drift-Waechter
vergleicht Claude unabhaengig gegen `anthropic.models` im Katalog und meldet
Claude ohne Katalog als nicht pruefbar. Preiszeilen sind keine Freigaben:
fehlende Preise werden laut gemeldet und sperren nur das betroffene Modell;
alte Preiszeilen duerfen fuer die Abrechnung bestehen bleiben.

Historie der frueheren Registry-Liste (keine neue Freigabe): Hans 2026-10-01
(KADER): Sonnet 5 durch 5.5 ersetzt, Kimi-Abo beendet und Muse Spark entfernt;
Hans 2026-10-02: Kurzname sonnet aus der Wahl. Hans 2026-12-04: Gemini 3.8 Flash
und -lite entfernt. Hans #3360: DeepSeek-Direkt-Basisname entfernt.
MiniMax M3: Hans 2026-10-04 generell entfernt, 8 von 14 Bau-Einsaetzen ohne
verwertbares Ergebnis (PROT-Auszaehlung 2026-10-04;
MEMO_Pruefer-Ausfaelle.md:1274/:1290), Normal-Topf und Zen-Reserve.
Die weiteren datierten Entscheide stehen in den jeweiligen Basiszeilen.

| basismodell | hersteller | stärke | klein | einsatz_primär | einsatz_zweit | quelle | beleg/ableitung | freigabe |
|-------------|-----------|--------|-------|----------------|---------------|--------|-----------------|----------|
| Gemini 4 Neon | google | stark | — | pruefung | recherche | docs/belege/3126_pruefer_messung/agy_ergebnis.md (E4-Tabelle, agy 1.5.22, 2026-12-04); Freigabe Hans 2026-12-03 („neon/agy als Prüfer und für alles andere zulassen“), Ticket #3126 | Set-Entscheid (rückholbar): Stärke stark, nicht frontier — agy-Messung Review Recall/Precision 1.00/1.00, Fang-Quote GO-Neigung 9 von 12 (S4 verfehlt: Wilson-Untergrenze 0,47 gegen geforderte ≥ 0,60; Punkt-Quote 0,75 gegen 0,80), Urteil unklar (S6 nicht messbar); nur über agy, Command-Code-Zugang nicht erlaubt; `pruefung` (plan, audit) nach Hans' Wort 2026-12-04 zur E4-Tabelle trotz Urteil unklar; Treue zugelassen nach Hans 2027-01-02 (#6477, issuecomment-8307194572): nur die zwei Papiere, Urteil bei Wächter-Ausfall zählt nicht; `bau` nach Bau-Probe 2 (docs/belege/3126_pruefer_messung/bauprobe_neon2_2026-12-07/, agy baut wie pi mit Inline-Satz), Hans-Wort 2026-12-07; Probe lief auf high; Hans 2026-12-24: Neon überall medium, außer beim Prüfen, dort nach Tabelle E (Hans 2026-12-30), Bau-Probe auf medium = #5420; Freigabe-Verweis: plan,audit,treue: Hans-Wort 2027-01-02 | bau,pruefung,recon,routing |
| Gemini 3.7 Flash | google | stark | — | bau | recherche | https://www.datacamp.com/blog/gemini-3-7-flash (2026-08-18) | 13.08.2026; DeepSWE v1.1 65.3% (von 49.0), FrontierCode 43.6%; ~3x Durchsatz, TTFT 9.83s, günstiger; unabh. Reviews empfehlen es als Default — matcht das frühere Pro-Flaggschiff beim Coding (hochgestuft von leicht-schnell, s. Google-Einordnung) | — |
| Gemini 3.6 Flash | google | leicht-schnell | — | bau | recherche | https://9to5google.com/2026/08/13/gemini-3-7-flash-launch/ (2026-08-18) | Vorgänger von 3.7 Flash (~Juli 2026), schwächere Coding-Werte (DeepSWE v1.1 49.0%) | — |
| Gemini 3.5 Flash | google | leicht-schnell | — | recherche | bau | https://en.wikipedia.org/wiki/Google_Gemini (2026-08-18) | ältere Flash-Generation | — |
| Gemini 3.1 Pro | google | stark | — | pruefung | bau | https://discuss.ai.google.dev/t/the-2026-stability-crisis-gemini-has-become-the-most-unreliable-frontier-ai-we-need-fixes-not-new-features/145795 (2026-08-18) | Googles Pro-Flaggschiff, starke Roh-Benchmarks (SWE-Bench Verified 80.6%) ABER dokumentiert unzuverlässig (503-Fehler, TTFT bis 104s, "2026 Stability Crisis"), trailt Anthropic/OpenAI; **herabgestuft frontier→stark** (UNSICHER, Urteilsentscheid — s. Google-Einordnung) | — |
| Claude Fable 5 | anthropic | frontier | — | bau | pruefung | https://platform.claude.com/docs/en/about-claude/models/introducing-claude-fable-5-and-claude-mythos-5 (2026-08-18) | Juni 2026, Anthropics stärkstes öffentlich verfügbares Modell | — |
| Claude Opus 5 | anthropic | frontier | — | bau | pruefung | https://9to5mac.com/2026/07/24/anthropic-upgrades-claude-with-new-opus-5-model-details-here/ (2026-08-18) | 24.07.2026, "nahe Fable 5 zum halben Preis" | — |
| Claude Opus 5.6 | anthropic | frontier | — | bau | pruefung | Hans-Wort 2026-12-21 („Opus 5.6 löst Opus 5.5 bei uns ab“, Ticket #5277); Kategorie von Claude Opus 5.5 | Kategorie von Claude Opus 5.5 uebernommen; nur fuer den Code-Review, Hans 2026-12-21 #5277; `code-review` macht nicht zum Pruefer oder Bauer, die allgemeine Pruef-Freigabe bleibt entzogen (Hans 2026-11-04 #1195); Live-ID claude-opus-5-6; Probelauf 2026-12-21 modelUsage=claude-opus-5-6 (Antwort OK); https://platform.claude.com/docs/en/about-claude/models/overview (1M Kontext, Abruf 2026-12-21) | code-review |
| Claude Opus 5.5 | anthropic | frontier | — | bau | pruefung | Hans-Entscheid 2026-09-24 (Kategorie von Claude Opus 5) | Kategorie von Claude Opus 5 uebernommen; Live-ID claude-opus-5-5; alle Freigaben entzogen, Hans-Entscheid 2026-11-04 (Ticket #1195: zu teuer, andere Modelle leisten das auch) | — |
| Claude Opus 4.8 | anthropic | frontier | — | bau | audit | https://www.anthropic.com/news/claude-opus-4-8 (2026-08-18) | Mai 2026, aktuelles Opus-Tier; dieses Set läuft auf 4.8 | — |
| Claude Opus 4.7 | anthropic | frontier | — | bau | audit | https://www.philipconrod.com/claude-sonnet-4-6-released-on-february-17-2026/ (2026-08-18) | 16.04.2026, SWE-bench Verified 87.6% | — |
| Claude Opus 4.6 | anthropic | frontier | — | bau | pruefung | https://www.scriptbyai.com/anthropic-claude-timeline/ (2026-08-18) | Opus-Flaggschiff Anfang Feb 2026 | — |
| Claude Opus 4.5 | anthropic | frontier | — | bau | audit | https://en.wikipedia.org/wiki/Claude_(language_model) (2026-08-18) | Top-Opus Nov 2025; Ordnung 4.5<4.6<4.7<4.8<5 = Vermutung | — |
| Claude Sonnet 5 | anthropic | stark | — | bau | audit | https://www.anthropic.com/news/claude-sonnet-5 (2026-08-18) | 30.06.2026, nahe Opus 4.8 zu 40-60% Kosten; ausdrücklich "not frontier" | — |
| Claude Sonnet 5.6 | anthropic | stark | — | bau | audit | Hans-Wort 2026-12-21 (Ticket #5277 Ziel: Modell-Freigaben auf claude-sonnet-5-6 umstellen); Kategorie/Freigabe 1:1 von Sonnet 5.5 | Kategorie und Freigabe von Claude Sonnet 5.5 uebernommen; Live-ID claude-sonnet-5-6; Probelauf 2026-12-21 modelUsage=claude-sonnet-5-6 (Antwort OK); https://platform.claude.com/docs/en/about-claude/models/overview (1M Kontext, Abruf 2026-12-21); Freigabe-Verweis: plan,audit,treue: Hans-Wort 2026-12-21 | pruefung,bau,recon |
| Claude Sonnet 5.5 | anthropic | stark | — | bau | audit | Hans-Entscheid 2026-10-01 (Kategorie von Claude Sonnet 5) | Kategorie von Claude Sonnet 5 uebernommen; Live-ID claude-sonnet-5-5; der Alias `sonnet` zeigt seit Messung 2026-12-25 (Claude Code 2.1.356, Helfer-Laufprotokoll und CLI-modelUsage) auf claude-sonnet-5-6; die befristete Ausnahme-Freigabe aus #5277 ist damit gefallen (#5536). Aus der Kandidaten-Wahl (FAMILIEN_ALLOWLIST) ist 5.5 weiterhin raus | — |
| Claude Sonnet 4.6 | anthropic | stark | — | bau | recherche | https://www.anthropic.com/news/claude-sonnet-4-6 (2026-08-18) | 17.02.2026, Fast-Flaggschiff zu ~1/5 Preis | — |
| Claude Sonnet 4.5 | anthropic | stark | — | bau | recherche | https://en.wikipedia.org/wiki/Claude_(language_model) (2026-08-18) | Sep 2025, starker Agentic-Coder | — |
| Claude Haiku 4.5 | anthropic | leicht-schnell | ja | recherche | audit | https://en.wikipedia.org/wiki/Claude_(language_model) (2026-08-18) | Okt 2025, schnell/günstig; für seine Klasse starke Coding-Leistung; abgelöst durch Claude Haiku 5.5, Hans-Entscheid 2026-10-08 | — |
| Claude Haiku 5.5 | anthropic | leicht-schnell | ja | recherche | audit | Hans-Entscheid 2026-10-08 (Kategorie von Claude Haiku 4.5) | Kategorie von Claude Haiku 4.5 uebernommen; Live-ID claude-haiku-5-5; Pruef-Freigabe Hans-Entscheid 2026-10-08 nach Blind-Messung (BAUPLAN_SYS-BEWERTUNG-01_Haiku55 §B), entzogen Hans-Entscheid 2026-11-04 (Ticket #1195: Fehlalarme; Blind-Messung gute Plaene nur 18/60 durchgelassen, BAUPLAN_SYS-BEWERTUNG-01_Haiku55.md:47,:65) | recon,routing |
| gpt-oss-120b | openai | stark | — | recherche | audit | keine öffentliche Quelle (nicht web-geprüft; aus Modell-Wissen) | Ableitung/Wissen: OpenAI Open-Weight (Aug 2025), ~o4-mini-Klasse Reasoning, 117B/~5B aktiv | — |
| GPT-5.3-Codex-Spark | openai | leicht-schnell | — | bau |  | https://openai.com/index/introducing-gpt-5-3-codex-spark/ (2026-08-18) | 12.02.2026, Echtzeit-Coder 1000+ tok/s (Cerebras), 128k; klein, Coding-spezialisiert | — |
| GPT-5.4 | openai | stark | — | bau | pruefung | https://en.wikipedia.org/wiki/GPT-5.4 (2026-08-18) | 05.03.2026, damaliges Flaggschiff; von 5.5/5.6 überholt | — |
| GPT-5.4 mini | openai | leicht-schnell | — | recherche | bau | https://en.wikipedia.org/wiki/GPT-5.4 (2026-08-18) | 17.03.2026, kleine/schnelle 5.4-Stufe (Free-Tier) | — |
| GPT-5.5 | openai | frontier | — | bau | pruefung | https://openai.com/index/introducing-gpt-5-5/ (2026-08-18) | 23.04.2026 (Codename "Spud"), intelligenter + token-effizienter als 5.4 | — |
| GPT-5.6 Sol | openai | frontier | — | bau | pruefung | https://openai.com/index/gpt-5-6/ (2026-08-18) | 09.07.2026, neues Flaggschiff, SOTA Coding/Wissen/Security/Science | — |
| GPT-5.6 Terra | openai | stark | — | bau | recherche | https://openai.com/index/gpt-5-6/ (2026-08-18) | ausgewogene 5.6-Stufe für Alltagsarbeit (zwischen Sol und Luna) | — |
| GPT-5.6 Luna | openai | leicht-schnell | ja | recherche | bau | https://openai.com/index/gpt-5-6/ (2026-08-18) | kosteneffizienteste 5.6-Stufe; Preis 30.07. um 80% gesenkt | — |
| GPT-6 Sol | openai | frontier | — | bau | pruefung | Hans-Entscheid 2026-09-24 (Kategorie von GPT-5.6 Sol) | Kategorie von GPT-5.6 Sol uebernommen; Live-ID openai/gpt-6-sol; abgeloest durch GPT-6.1 Sol, Hans-Entscheid 2026-10-03 | — |
| GPT-6.1 Sol | openai | frontier | — | bau | pruefung | Hans-Entscheid 2026-10-03 (Kategorie von GPT-6 Sol) | Kategorie von GPT-6 Sol uebernommen; Live-ID openai/gpt-6.1-sol; [Bestand](../belege/pruefer_messung/bestand_2026-12-02.md#bestand-am-stichtag) Freigabe-Verweis: plan,audit,treue: Bestand Hans 2026-10-03 | pruefung,bau,recon |
| GPT-6.1 Terra | openai | stark | — | bau | recherche | Hans-Entscheid 2026-11-04 (Ticket #1195, „Terra darf alles"); https://developers.openai.com/api/docs/models/gpt-6.1-terra (Release 2026-10-26) | Stärke und Einsatz von GPT-5.6 Terra übernommen (Router-Wahl, rückholbar); Live-ID openai/gpt-6.1-terra; Prüf-Messung ungemessen, nachgezogen in #1201; [Bestand](../belege/pruefer_messung/bestand_2026-12-02.md#bestand-am-stichtag) Freigabe-Verweis: plan,audit,treue: Bestand Hans 2026-11-04 | pruefung,bau,recon,routing |
| GPT-6 Luna | openai | leicht-schnell | ja | recherche | bau | Hans-Entscheid 2026-09-24 (Kategorie von GPT-5.6 Luna) | Kategorie von GPT-5.6 Luna uebernommen; Live-ID openai/gpt-6-luna; Freigabe bau entzogen, Hans-Entscheid 2026-10-04 (Bau-Bilanz: 16 von 21 Bau-Einsaetzen ohne verwertbares Ergebnis); Freigabe pruefung entzogen, Hans 2026-12-01 (#3360; Langfuse 2026-10-01 bis 2026-12-01, pruefer-audit 74 % n=58) | recon,routing |
| GLM-5.1 | zai | stark | — | bau | audit | https://www.eigent.ai/blog/glm-5-2 (2026-08-18) | als Vorgänger von GLM-5.2 belegt | — |
| GLM-5.2 | zai | frontier | — | bau | audit | https://www.eigent.ai/blog/glm-5-2 (2026-08-18) | 13.06.2026, SWE-bench Pro 62.1 (> GPT-5.5 58.6), 1M Kontext, MIT; Coding-Spitze bei niedrigen Kosten | — |
| GLM-5.3 | zai | frontier | — | bau | audit | https://emergent.sh/news/glm-53-officially-launched (2026-08-18) | 14.08.2026, "Built to Code + Cyber Defense", 743B-Basis | — |
| GLM-5.3 Flash | zai | frontier | ja | bau | audit | Hans-Entscheid 2026-09-25; Prüf-Freigabe Hans 2026-10-12, Option A | UNSICHER: Stärke frontier bisher über Join von GLM-5.3 geerbt; eigenständige Leistungs-Messung fehlt; GOBIAS-Fangquote 35/76=46%; [Bestand](../belege/pruefer_messung/bestand_2026-12-02.md#bestand-am-stichtag) Freigabe-Verweis: plan,audit,treue: Bestand Hans 2026-10-12 | recon,bau-aufsicht,routing,pruefung |
| Kimi K2.6 | moonshot | stark | — | bau | recherche | https://mysummit.school/blog/en/kimi-k25-moonshot-review-2026/ (2026-08-18) | Vorgänger von K2.7-Code/K3 | — |
| Kimi K2.7-Code | moonshot | stark | — | bau | audit | https://devops.com/moonshot-ais-kimi-k2-7-code-targets-token-efficiency-in-agentic-coding/ (2026-08-18) | 12.06.2026, token-effizientes Agentic-Coding, in GitHub Copilot | — |
| Kimi K3 | moonshot | frontier | — | bau | audit | https://www.firecrawl.dev/blog/kimi-k3 (2026-08-18) | 16.07.2026, 2.8T MoE, #1 Frontend Code Arena (> Fable5, GPT-5.6 Sol), #1 SWE Marathon | — |
| DeepSeek V4 Pro | deepseek | frontier | — | bau | pruefung | https://codersera.com/blog/deepseek-v4-complete-guide-2026/ (2026-08-18) | Flaggschiff, GA 13.08.2026 (V4-Pro-0813), Reasoning-Effort low/high/max, 1M Kontext | — |
| DeepSeek V4 Flash | deepseek | stark | ja | bau | recherche | https://huggingface.co/blog/ResterChed/deepseek-v4-flash-official-release (2026-08-18) | kosteneffizient; Agent-Scores > V4-Pro-Preview | — |
| DeepSeek V4.1 Flash | deepseek | frontier | ja | — | — | Hans-Entscheid 2026-09-25; https://api-docs.deepseek.com/quick_start/pricing | Katalogname DeepSeek V4.1 Flash fuer deepseek/deepseek-flash; Staerke frontier durch Hans-Entscheid 2026-09-25 festgelegt (nicht mehr vorlaeufig); Einsatz weiter offen (Hans-Urteil ausstehend, kein Nachbar-Wert uebernommen); [Bestand](../belege/pruefer_messung/bestand_2026-12-02.md#bestand-am-stichtag) Freigabe-Verweis: plan,audit,treue: Bestand Hans 2026-09-25 | pruefung,bau,recon,routing |
| Qwen3.6-Plus | alibaba | stark | — | recherche | bau | https://en.wikipedia.org/wiki/Qwen (2026-08-18) | keine spezifische Quelle; Ableitung aus Qwen-Namenslogik (Plus=Mittelklasse), ältere Generation | — |
| Qwen3.7-Max | alibaba | stark | — | bau | pruefung | https://felloai.com/qwen-3-8/ (2026-08-18) | AAII 56.6 (5., Mai 2026), text-only; von 3.8-Max überholt | — |
| Qwen3.7-Plus | alibaba | stark | — | bau | recherche | https://en.wikipedia.org/wiki/Qwen (2026-08-18) | Ableitung aus Namenslogik (Plus=Mittelklasse unter Max), 3.7-Generation | — |
| Qwen3.8-Max | alibaba | frontier | — | bau | pruefung | https://www.marktechpost.com/2026/08/03/alibaba-qwen-releases-qwen3-8-max/ (2026-08-18) | 03.08.2026, 2.4T MoE (95B aktiv), OSWorld 86.1 (> GPT-5.6 Sol 83.2, Fable5 85.0) | — |
| Qwen 3.8 Flash | alibaba | leicht-schnell | ja | recherche | bau | Hans-Entscheid 2026-09-25 | UNSICHER: Stärke leicht-schnell als Urteils-Setzung, keine eigenständige Leistungs-Messung; H5-Bau unter Aufsicht, routing von Hans vergeben | recon,bau-aufsicht,routing |
| Grok 4.5 | xai | frontier | — | bau | pruefung | https://www.datacamp.com/blog/grok-4-5 (2026-08-18) | 08.07.2026, AAII 54 (4. gesamt), stark bei Coding/Agentic; Kanten-Frontier | — |
| MiniMax M2.7 | minimax | stark | — | bau | recherche | https://minimax-ai.chat/models/minimax-m2-7/ (2026-08-18) | Vorgänger von M3 (256K Kontext) | — |
| MiniMax M3 | minimax | stark | — | bau | recherche | https://datanorth.ai/news/minimax-launches-m3 (2026-08-18) | 01.06.2026, 428B/23B aktiv, SWE-Bench Pro 59 (> GPT-5.5/Gemini 3.1 Pro); frontier-nah, konservativ als stark (UNSICHER); alle Freigaben entzogen, Hans-Entscheid 2026-10-04 (Bau-Bilanz: 8 von 14 Bau-Einsaetzen ohne verwertbares Ergebnis) | — |
| Nemotron 3 Ultra | nvidia | stark | — | recherche | bau | https://artificialanalysis.ai/articles/nvidia-nemotron-3-ultra-released (2026-08-18) | 04.06.2026, 550B MoE, stärkstes US-Open-Modell (AAII 48), für Langhorizont-Agenten | — |
| Nemotron 3.5 Lightning | nvidia | leicht-schnell | — | recherche | audit | https://developer.nvidia.com/blog/nvidia-nemotron-3-5-lightning-delivers-fast-accurate-specialized-task-execution-for-long-running-agents/ (2026-08-18) | 11.08.2026, 30B/3B aktiv, schnelle Ausführungsschicht (Code-Review/Tool-Use). **Registry-Hinweis:** `model_registry.py` führt den Hersteller dieses Modells als `?` (fehlt in HERSTELLER_BELEGT); Web belegt NVIDIA — separater Registry-Fehler, nicht dieser Tabelle | — |
| MiMo-V2.5 | xiaomi | stark | — | bau | recherche | https://huggingface.co/XiaomiMiMo/MiMo-V2.5 (2026-08-18) | 22.04.2026, 310B/15B aktiv, Alltags-Coding nahe Frontier | — |
| MiMo-V2.5-Pro | xiaomi | stark | — | bau | recherche | https://openrouter.ai/xiaomi/mimo-v2.5-pro (2026-08-18) | AA Agentic Index 4. (hinter GPT-5.5/Opus4.7/GPT-5.4); frontier-nah | — |
| Tencent Hunyuan Hy3 | tencent | stark | — | bau | recherche | https://www.tencent.com/en-us/articles/2202386.html (2026-08-18) | 06.07.2026, 295B open MoE (21B aktiv), 74.4% SWE-bench, ~GLM-5.2/DeepSeek-V4-Klasse | — |
| Poolside Laguna S 2.1 | poolside | leicht-schnell | — | bau |  | https://venturebeat.com/infrastructure/poolside-drops-laguna-s-2-1-an-open-weight-coding-model-that-beats-rivals-10x-its-size (2026-08-18) | 22.07.2026, 118B/8B aktiv, Coding-spezialisiert, Terminal-Bench 70.2%; klein/günstig | — |
| Muse Spark 1.3 | meta | leicht-schnell | — | recherche | bau | Hans-Entscheid 2026-09-25 | UNSICHER: Stärke leicht-schnell als Urteils-Setzung; GOBIAS-Fangquote 4/31; routing von Hans vergeben | — |
| Jev | TypeSafe AI | leicht-schnell | — | — | — | Hans-Entscheid 2026-09-25 | UNSICHER: Stärke leicht-schnell als Urteils-Setzung, keine CLI-Auflösung; nur über systemone via scripts/jev_client.py, nicht CLI (W-MODELLEINSATZ-0) | routing |
| Big Pickle (Stealth) | ? | stark | — | bau |  | https://github.com/PhillipChaffee/big-pickle-swe-atlas (2026-08-18) | OpenCode-Zen-Stealth-Modell, Identität undisclosed, ~Sonnet-4.5/4.6-Coding, kostenlos+instabil. Registry (`HERSTELLER_NICHT_OFFENGELEGT`) bestätigt: Hersteller bewusst nicht offengelegt — bleibt `?` | — |

**59 Basismodelle.** Stärke-Verteilung: **frontier 20** · **stark 26** · **leicht-schnell 13**. Bau-Freigabe: **7** (5 `bau`, 2 `bau-aufsicht`). *Tabelle A, Stand 2026-12-25 (Ticket #5536): Sonnet 5.5 ohne Freigabe nach gemessenem Alias-Wechsel auf 5.6; Opus 5.6 nur `code-review` (Hans 2026-12-21 #5277), keine allgemeine Pruef- oder Bau-Freigabe. Stand 2026-12-21 (Ticket #5277): Claude Opus 5.6 (frontier, damals ohne Karten-Freigabe) und Claude Sonnet 5.6 (stark, pruefung,bau,recon) ergaenzt (+2: 57 -> 59, frontier 19 -> 20, stark 25 -> 26; 5.5 bleiben fuer Historie). Stand 2026-12-04 (Ticket #3126): Gemini 4 Neon neu (stark, pruefung/recherche, Freigabe recon,routing; Set-Entscheid nach agy-Messung, Hans 2026-12-03), Gemini 3.8 Flash ausgetragen (Hans 2026-12-04; agy 1.5.22 führt es nicht mehr): 57 − 1 + 1 = 57, frontier 20 − 1, stark 24 + 1. Stand 2026-12-02 (#3360): drei Grundmodelle ohne verbleibenden Zugang entfernt; Luna ohne Prüf-Freigabe (Hans 2026-12-01), recon und routing bleiben. GPT-6.1 Terra mit pruefung,bau,recon,routing (Hans 2026-11-04, #1195); Opus 5.5 ohne Freigabe und Haiku 5.5 ohne Prüf-Freigabe (Hans 2026-11-04). Freigabe-Token `treue` entfällt für alle Modelle (Treue prüft aus `pruefung`, Hans 2026-11-04). GPT-6 Luna ohne Bau-Freigabe, MiniMax M3 ohne Freigabe (Hans 2026-10-04); Gemini 3.8 Flash ohne Bau-Freigabe (Hans 2026-10-02); GLM-5.3 Flash behält sein eigenes frontier-Urteil (UNSICHER). Freigaben sind Hans-Zuweisungen nach H5; `routing` ist keine Leistungsmessung.*

---

## Tabelle B — Abrufnamen / Zugänge (Urteil kommt über `basismodell` aus Tabelle A)

Spalte `abo` = über welches Abo/Konto der Zugang läuft (abgeleitet aus `cli` + Präfix nach der Logik in
`scripts/model_registry.py`: `DURCHREICHER = ("opencode","opencode-go","agy","commandcode")` vs. Direkt-Konten
`openai/`). Abgeschaltete Direkt-Konten sind in `CLI_KONTO_AUSSCHLUSS` eingetragen (Hans 2026-12-01, #3360); ihre Zugänge stehen nicht mehr in Tabelle B. `denkstufe`/`speed_variante` = Modus-Suffixe desselben
Basismodells (`—` = keiner). Die vier Neon-Stufen sind Rotations-Plätze: ohne Prüf-Aufgabe startet jeder auf
`agy/gemini-4-neon-medium` (`STARTNAMEN` in `scripts/model_registry.py`, #5420);
beim Prüfen gilt stattdessen die optionale Aufgaben-Zeile aus Tabelle E.

| cli | model | basismodell | abo | denkstufe | speed_variante | abstellgleis |
|-----|-------|-------------|-----|-----------|----------------|--------------|
| agy | agy/gemini-4-neon-low | Gemini 4 Neon | Antigravity | low | — | — |
| agy | agy/gemini-4-neon-medium | Gemini 4 Neon | Antigravity | medium | — | — |
| agy | agy/gemini-4-neon-high | Gemini 4 Neon | Antigravity | high | — | — |
| agy | agy/gemini-4-neon-xhigh | Gemini 4 Neon | Antigravity | xhigh | — | — |
| agy | agy/gemini-3.7-flash-high | Gemini 3.7 Flash | Antigravity | high | — | — |
| agy | agy/gemini-3.7-flash-medium | Gemini 3.7 Flash | Antigravity | medium | — | — |
| agy | agy/gemini-3.7-flash-low | Gemini 3.7 Flash | Antigravity | low | — | — |
| agy | agy/gemini-3.6-flash-high | Gemini 3.6 Flash | Antigravity | high | — | — |
| agy | agy/gemini-3.6-flash-medium | Gemini 3.6 Flash | Antigravity | medium | — | — |
| agy | agy/gemini-3.6-flash-low | Gemini 3.6 Flash | Antigravity | low | — | — |
| agy | agy/gemini-3.5-flash-high | Gemini 3.5 Flash | Antigravity | high | — | — |
| agy | agy/gemini-3.5-flash-medium | Gemini 3.5 Flash | Antigravity | medium | — | — |
| agy | agy/gemini-3.5-flash-low | Gemini 3.5 Flash | Antigravity | low | — | — |
| agy | agy/gemini-3.1-pro-high | Gemini 3.1 Pro | Antigravity | high | — | ja |
| agy | agy/gemini-3.1-pro-low | Gemini 3.1 Pro | Antigravity | low | — | ja |
| agy | agy/claude-sonnet-4-6 | Claude Sonnet 4.6 | Antigravity | thinking | — | — |
| agy | agy/claude-opus-4-6-thinking | Claude Opus 4.6 | Antigravity | thinking | — | — |
| agy | agy/gpt-oss-120b-medium | gpt-oss-120b | Antigravity | medium | — | — |
| claude | claude-fable-5 | Claude Fable 5 | Claude-Abo | — | — | — |
| claude | claude-haiku-4-5 | Claude Haiku 4.5 | Claude-Abo | — | — | — |
| claude | claude-haiku-4-5-20251001 | Claude Haiku 4.5 | Claude-Abo | — | — | — |
| claude | claude-haiku-5-5 | Claude Haiku 5.5 | Claude-Abo | — | — | — |
| claude | claude-opus-4-5 | Claude Opus 4.5 | Claude-Abo | — | — | — |
| claude | claude-opus-4-5-20251101 | Claude Opus 4.5 | Claude-Abo | — | — | — |
| claude | claude-opus-4-6 | Claude Opus 4.6 | Claude-Abo | — | — | — |
| claude | claude-opus-4-7 | Claude Opus 4.7 | Claude-Abo | — | — | — |
| claude | claude-opus-4-8 | Claude Opus 4.8 | Claude-Abo | — | — | — |
| claude | claude-opus-5 | Claude Opus 5 | Claude-Abo | — | — | — |
| claude | claude-opus-5-5 | Claude Opus 5.5 | Claude-Abo | — | — | — |
| claude | claude-opus-5-6 | Claude Opus 5.6 | Claude-Abo | — | — | — |
| claude | claude-sonnet-4-5 | Claude Sonnet 4.5 | Claude-Abo | — | — | — |
| claude | claude-sonnet-4-5-20250929 | Claude Sonnet 4.5 | Claude-Abo | — | — | — |
| claude | claude-sonnet-4-6 | Claude Sonnet 4.6 | Claude-Abo | — | — | — |
| claude | claude-sonnet-5 | Claude Sonnet 5 | Claude-Abo | — | — | — |
| claude | claude-sonnet-5-5 | Claude Sonnet 5.5 | Claude-Abo | — | — | — |
| claude | claude-sonnet-5-6 | Claude Sonnet 5.6 | Claude-Abo | — | — | — |
| claude | fable | Claude Fable 5 | Claude-Abo | — | — | — |
| claude | haiku | Claude Haiku 5.5 | Claude-Abo | — | — | — |
| claude | opus | Claude Opus 5.6 | Claude-Abo | — | — | — |
| claude | sonnet | Claude Sonnet 5.6 | Claude-Abo | — | — | — |
| opencode | commandcode/deepseek/deepseek-v4.1-flash | DeepSeek V4.1 Flash | commandcode (Abo, Durchreicher) | — | — | — |
| opencode | commandcode/z-ai/glm-5.3-flash | GLM-5.3 Flash | commandcode (Abo, Durchreicher) | — | — | — |
| opencode | opencode/big-pickle | Big Pickle (Stealth) | opencode (Durchreicher) | — | — | ja |
| opencode | opencode/deepseek-v4.1-flash | DeepSeek V4.1 Flash | opencode (Durchreicher, Zen-Reserve) | — | — | — |
| opencode | opencode/deepseek-v4-flash-free | DeepSeek V4 Flash | opencode (Durchreicher) | — | — | — |
| opencode | opencode/hy3-free | Tencent Hunyuan Hy3 | opencode (Durchreicher) | — | — | — |
| opencode | opencode/laguna-s-2.1-free | Poolside Laguna S 2.1 | opencode (Durchreicher) | — | — | — |
| opencode | opencode/mimo-v2.5-free | MiMo-V2.5 | opencode (Durchreicher) | — | — | — |
| opencode | opencode/muse-spark-1.3-contributor-free | Muse Spark 1.3 | opencode (Durchreicher, Zen-Reserve) | — | — | — |
| opencode | opencode/nemotron-3-ultra-free | Nemotron 3 Ultra | opencode (Durchreicher) | — | — | — |
| opencode | opencode/nemotron-3.5-lightning-free | Nemotron 3.5 Lightning | opencode (Durchreicher) | — | — | — |
| opencode | opencode/qwen3.8-flash | Qwen 3.8 Flash | opencode (Durchreicher, Zen-Reserve) | — | — | — |
| opencode | opencode-go/deepseek-v4-flash | DeepSeek V4 Flash | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/deepseek-v4-pro | DeepSeek V4 Pro | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/deepseek-v4.1-flash | DeepSeek V4.1 Flash | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/glm-5.1 | GLM-5.1 | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/glm-5.2 | GLM-5.2 | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/glm-5.3 | GLM-5.3 | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/glm-5.3-flash | GLM-5.3 Flash | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/gpt-5.6-luna | GPT-5.6 Luna | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/grok-4.5 | Grok 4.5 | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/hy3 | Tencent Hunyuan Hy3 | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/kimi-k2.6 | Kimi K2.6 | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/kimi-k2.7-code | Kimi K2.7-Code | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/kimi-k3 | Kimi K3 | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/mimo-v2.5 | MiMo-V2.5 | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/mimo-v2.5-pro | MiMo-V2.5-Pro | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/minimax-m2.7 | MiniMax M2.7 | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/minimax-m3 | MiniMax M3 | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/qwen3.6-plus | Qwen3.6-Plus | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/qwen3.7-max | Qwen3.7-Max | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/qwen3.7-plus | Qwen3.7-Plus | opencode-go (Durchreicher) | — | — | — |
| opencode | opencode-go/qwen3.8-max | Qwen3.8-Max | opencode-go (Durchreicher) | — | — | — |
| opencode | openai/gpt-5.3-codex-spark | GPT-5.3-Codex-Spark | openai (Direkt) | — | — | — |
| opencode | openai/gpt-5.4 | GPT-5.4 | openai (Direkt) | — | — | — |
| opencode | openai/gpt-5.4-fast | GPT-5.4 | openai (Direkt) | — | fast | — |
| opencode | openai/gpt-5.4-mini | GPT-5.4 mini | openai (Direkt) | — | — | ja |
| opencode | openai/gpt-5.4-mini-fast | GPT-5.4 mini | openai (Direkt) | — | fast | ja |
| opencode | openai/gpt-5.5 | GPT-5.5 | openai (Direkt) | — | — | — |
| opencode | openai/gpt-5.5-fast | GPT-5.5 | openai (Direkt) | — | fast | — |
| opencode | openai/gpt-5.6-luna | GPT-5.6 Luna | openai (Direkt) | — | — | — |
| opencode | openai/gpt-5.6-luna-fast | GPT-5.6 Luna | openai (Direkt) | — | fast | — |
| opencode | openai/gpt-5.6-sol | GPT-5.6 Sol | openai (Direkt) | — | — | — |
| opencode | openai/gpt-5.6-sol-fast | GPT-5.6 Sol | openai (Direkt) | — | fast | — |
| opencode | openai/gpt-5.6-terra | GPT-5.6 Terra | openai (Direkt) | — | — | — |
| opencode | openai/gpt-5.6-terra-fast | GPT-5.6 Terra | openai (Direkt) | — | fast | — |
| opencode | openai/gpt-6-sol | GPT-6 Sol | openai (Direkt) | — | — | — |
| opencode | openai/gpt-6.1-sol | GPT-6.1 Sol | openai (Direkt) | — | — | — |
| opencode | openai/gpt-6.1-terra | GPT-6.1 Terra | openai (Direkt) | — | — | — |
| opencode | openai/gpt-6-luna | GPT-6 Luna | openai (Direkt) | — | — | — |
| pi | commandcode/deepseek/deepseek-v4.1-flash | DeepSeek V4.1 Flash | commandcode (Abo, Durchreicher) | — | — | — |
| pi | commandcode/z-ai/glm-5.3-flash | GLM-5.3 Flash | commandcode (Abo, Durchreicher) | — | — | — |
| pi | opencode/deepseek-v4.1-flash | DeepSeek V4.1 Flash | opencode (Durchreicher, Zen-Reserve) | — | — | — |
| pi | opencode/qwen3.8-flash | Qwen 3.8 Flash | opencode (Durchreicher, Zen-Reserve) | — | — | — |
| pi | opencode-go/deepseek-v4.1-flash | DeepSeek V4.1 Flash | opencode-go (Durchreicher) | — | — | — |
| pi | opencode-go/glm-5.3-flash | GLM-5.3 Flash | opencode-go (Durchreicher) | — | — | — |
| pi | openai/gpt-5.3-codex-spark | GPT-5.3-Codex-Spark | openai (Direkt) | — | — | — |
| pi | openai/gpt-5.4 | GPT-5.4 | openai (Direkt) | — | — | — |
| pi | openai/gpt-5.4-mini | GPT-5.4 mini | openai (Direkt) | — | — | ja |
| pi | openai/gpt-5.5 | GPT-5.5 | openai (Direkt) | — | — | — |
| pi | openai/gpt-5.6-luna | GPT-5.6 Luna | openai (Direkt) | — | — | — |
| pi | openai/gpt-5.6-sol | GPT-5.6 Sol | openai (Direkt) | — | — | — |
| pi | openai/gpt-5.6-terra | GPT-5.6 Terra | openai (Direkt) | — | — | — |
| pi | openai/gpt-6-luna | GPT-6 Luna | openai (Direkt) | — | — | — |
| pi | openai/gpt-6-sol | GPT-6 Sol | openai (Direkt) | — | — | — |
| pi | openai/gpt-6.1-sol | GPT-6.1 Sol | openai (Direkt) | — | — | — |
| pi | openai/gpt-6.1-terra | GPT-6.1 Terra | openai (Direkt) | — | — | — |

Pi-Zugänge: E0 M2 (`pi --list-models`, Pi 1.2.0, 2026-10-16), nur die zehn
Abrufnamen mit vorhandenem Grundmodell in Tabelle A (Ec). Keine neue Freigabe;
`model_registry.PILOT_CLIS` ist seit W-PI-FREI-1 F1 leer (2026-10-26), der Mechanismus bleibt. Die weiteren
34 inventarisierten Pi-Namen haben noch kein Grundmodell in Tabelle A und bleiben
im ungefilterten Inventar sichtbar (Wächter meldet sie als uneingeordnet).

*Alias `sonnet` / `opus`:* die Kurznamen fuehren zu `claude-sonnet-5-6` / `claude-opus-5-6` (gemessen 2026-12-25, Claude Code 2.1.356: eingebauter Helfer, Modell-ID im Laufprotokoll; CLI `claude -p --model <alias> --output-format json`, `modelUsage`; beide Wege mit gleichem Ergebnis, #5536). Claude-Kurznamen tragen wegen ihres wandernden Ziels keine eigene Freigabe und bleiben aus der Modellwahl; der Helferstart prueft weiter die durch `agent_alias()` aufgeloeste volle Kennung, waehrend Rang, Einsatz und Basismodell erhalten bleiben; `fable` wurde nicht gemessen und bleibt unveraendert.

*Alias `haiku`:* der Kurzname fuehrt zu `claude-haiku-5-5` (gemessen 2026-12-25, Claude Code 2.1.356, dieselben zwei Wege mit gleichem Ergebnis, #5536). Er bleibt wegen des wandernden Alias-Ziels aus der Modellwahl; gewaehlt wird die volle Kennung.

**107 Abrufnamen** (neu ausgezählt 2026-12-21, Ticket #5277: 50 opencode · 22 claude · 18 agy · 17 pi; #5277: +2 claude-Zugänge `claude-opus-5-6`, `claude-sonnet-5-6`; davor 105, 2026-12-04, Tickets #575 und #3126: 50 opencode · 20 claude · 18 agy · 17 pi; #575: + vier Pi-Zugänge `opencode/deepseek-v4.1-flash`, `opencode/qwen3.8-flash`, `opencode-go/deepseek-v4.1-flash`, `opencode-go/glm-5.3-flash` (Pi-Gleichstand, Hans 2026-12-04); #3126: − drei agy-Zugänge von Gemini 3.8 Flash (high, medium, low; Hans 2026-12-04) + vier Zugänge `agy/gemini-4-neon-{low,medium,high,xhigh}`; davor 100, neu ausgezählt 2026-12-02: 50 opencode · 20 claude · 17 agy · 13 pi; = 111 minus elf Direkt-Zugänge, Hans 2026-12-01, #3360). Historische Herleitung des früher notierten 81er-Standes:
`zai-coding-plan/glm-5.3-flash` [damals Join auf GLM-5.3, jetzt GLM-5.3 Flash; seit 2026-10-16 ersetzt durch `opencode-go/glm-5.3-flash`] und `opencode-go/deepseek-v4.1-flash`
[Join auf die neue Basis DeepSeek V4.1 Flash]; der 79er-Stand war gegen
`scratchpad/kandidaten.json` geprüft — vollständig, keine Dublette).
Sichtbare **Ein-Modell-über-zwei-Abos**-Fälle (was Hans sehen wollte): DeepSeek V4 Flash / Hy3 / MiMo-V2.5
(`opencode` **und** `opencode-go`), GPT-5.6 Luna (`openai (Direkt)` **und** `opencode-go`), DeepSeek V4.1 Flash und GLM-5.3 Flash (`opencode-go` **und** `commandcode`, Ticket #867; `commandcode` über opencode und pi; pi lädt die Provider-Erweiterung gezielt).

---

## Tabelle C — Feste Einzweck-Modelle

Ein Eintrag hier ist keine Freigabe. Die Skripte bleiben unveraendert; der Test
haelt ihre feste Wahl mit dieser Dokumentation gleich (#5536).

| zweck | fundstelle | cli | model |
|-------|------------|-----|-------|
| Ereignis-Abgleich | scripts/ereignis.py:ABGLEICH_MODELL | claude | claude-haiku-5-5 |
| Ideen-Auswertung | tools/ideen_eingang/einstellung.json:auswertung_modell | claude | claude-haiku-5-5 |
| Regelwirkungs-Messung (alle Provider) | scripts/bench/regelwirkung/promptfooconfig.yaml:providers/config.modell | claude | claude-haiku-5-5 |
| Bestands-Review | scripts/bench/review/review_bench.py:FULL/gpt-5.6-sol | codex | gpt-5.6-sol |
| Bestands-Review | scripts/bench/review/review_bench.py:FULL/gpt-5.6-terra | codex | gpt-5.6-terra |
| Bestands-Review | scripts/bench/review/review_bench.py:FULL/gpt-5.6-luna | codex | gpt-5.6-luna |
| Bestands-Review | scripts/bench/review/review_bench.py:FULL/gpt-5.4-mini | codex | gpt-5.4-mini |
| Bestands-Review | scripts/bench/review/review_bench.py:FULL/opus-4-8 | claude | claude-opus-4-8 |
| Bestands-Review | scripts/bench/review/review_bench.py:FULL/sonnet-4-6 | claude | claude-sonnet-4-6 |
| Bestands-Review | scripts/bench/review/review_bench.py:FULL/haiku-4-5 | claude | claude-haiku-4-5 |
| Bestands-Review | scripts/bench/review/review_bench.py:FULL/gemini-3.1-pro | agy | Gemini 3.1 Pro (High) |
| Bestands-Review | scripts/bench/review/review_bench.py:FULL/gemini-3.5-flash | agy | Gemini 3.5 Flash (Medium) |
| Bestands-Review | scripts/bench/review/review_bench.py:FULL/gemini-3.1-flite | agy | Gemini 3.1 Flash Lite |
| Bestands-Review | scripts/bench/review/review_bench.py:FULL/deepseek-v4-pro | opencode | opencode/deepseek-v4-pro |
| Bestands-Review | scripts/bench/review/review_bench.py:FULL/deepseek-v4-flash | opencode | opencode/deepseek-v4-flash |
| Bestands-Review | scripts/bench/review/review_bench.py:FULL/big-pickle | opencode | opencode/big-pickle |
| Bestands-Review 2 | scripts/bench/review/review_bench2.py:FULL/gpt-5.6-sol | codex | gpt-5.6-sol |
| Bestands-Review 2 | scripts/bench/review/review_bench2.py:FULL/gpt-5.6-terra | codex | gpt-5.6-terra |
| Bestands-Review 2 | scripts/bench/review/review_bench2.py:FULL/gpt-5.6-luna | codex | gpt-5.6-luna |
| Bestands-Review 2 | scripts/bench/review/review_bench2.py:FULL/gpt-5.4-mini | codex | gpt-5.4-mini |
| Bestands-Review 2 | scripts/bench/review/review_bench2.py:FULL/opus-4-8 | claude | claude-opus-4-8 |
| Bestands-Review 2 | scripts/bench/review/review_bench2.py:FULL/sonnet-4-6 | claude | claude-sonnet-4-6 |
| Bestands-Review 2 | scripts/bench/review/review_bench2.py:FULL/haiku-4-5 | claude | claude-haiku-4-5 |
| Bestands-Review 2 | scripts/bench/review/review_bench2.py:FULL/gemini-3.1-pro/T1 | agy | Gemini 3.1 Pro (Low) |
| Bestands-Review 2 | scripts/bench/review/review_bench2.py:FULL/gemini-3.1-pro/T2 | agy | Gemini 3.1 Pro (High) |
| Bestands-Review 2 | scripts/bench/review/review_bench2.py:FULL/gemini-3.5-flash/T1 | agy | Gemini 3.5 Flash (Medium) |
| Bestands-Review 2 | scripts/bench/review/review_bench2.py:FULL/gemini-3.5-flash/T2 | agy | Gemini 3.5 Flash (High) |
| Bestands-Review 2 | scripts/bench/review/review_bench2.py:FULL/big-pickle | opencode | opencode/big-pickle |
| Bestands-Review 2 | scripts/bench/review/review_bench2.py:FULL/big-pickle/T2 | opencode | opencode/big-pickle#high |
| Bestands-Bau | scripts/bench/build/build_bench.py:FULL/gpt-5.6-sol | codex | gpt-5.6-sol |
| Bestands-Bau | scripts/bench/build/build_bench.py:FULL/gpt-5.6-terra | codex | gpt-5.6-terra |
| Bestands-Bau | scripts/bench/build/build_bench.py:FULL/gpt-5.6-luna | codex | gpt-5.6-luna |
| Bestands-Bau | scripts/bench/build/build_bench.py:FULL/gpt-5.4-mini | codex | gpt-5.4-mini |
| Bestands-Bau | scripts/bench/build/build_bench.py:FULL/opus-4-8 | claude | claude-opus-4-8 |
| Bestands-Bau | scripts/bench/build/build_bench.py:FULL/sonnet-4-6 | claude | claude-sonnet-4-6 |
| Bestands-Bau | scripts/bench/build/build_bench.py:FULL/haiku-4-5 | claude | claude-haiku-4-5 |
| Bestands-Bau | scripts/bench/build/build_bench.py:FULL/gemini-3.1-pro/T1 | agy | Gemini 3.1 Pro (Low) |
| Bestands-Bau | scripts/bench/build/build_bench.py:FULL/gemini-3.1-pro/T2 | agy | Gemini 3.1 Pro (High) |
| Bestands-Bau | scripts/bench/build/build_bench.py:FULL/gemini-3.5-flash/T1 | agy | Gemini 3.5 Flash (Medium) |
| Bestands-Bau | scripts/bench/build/build_bench.py:FULL/gemini-3.5-flash/T2 | agy | Gemini 3.5 Flash (High) |
| Bestands-Bau | scripts/bench/build/build_bench.py:FULL/big-pickle | opencode | opencode/big-pickle |
| Bestands-Bau | scripts/bench/build/build_bench.py:FULL/big-pickle/T2 | opencode | opencode/big-pickle#high |
| Gegenprobe-Erzeuger | scripts/gegenprobe_test.py:ERZEUGER_MODELL | claude | claude-haiku-5-5 |
| Adapter-Smoke Go | scripts/adapter_smoke.py:DEFAULT_OPENCODE_MODEL | opencode | opencode-go/glm-5.3-flash |
| Adapter-Smoke Claude | scripts/adapter_smoke.py:DEFAULT_CLAUDE_MODEL | claude | claude-haiku-5-5 |
| Adapter-Smoke agy | scripts/adapter_smoke.py:DEFAULT_AGY_MODEL | agy | agy/gemini-4-neon-medium |
| Adapter-Smoke Zweitkonto | scripts/adapter_smoke.py:DEFAULT_ZWEIT_MODEL | opencode | opencode/deepseek-v4.1-flash |
| Adapter-Smoke Pi | scripts/adapter_smoke.py:DEFAULT_PI_MODEL | pi | openai/gpt-6.1-sol |
| Adapter-Smoke natives Vergleichsmodell | scripts/adapter_smoke.py:DEFAULT_NATIVE | opencode | glm-5.3-flash |
| Tempo-Messung Pi | scripts/bench/tempo_1169/tempo_lauf.py:MODELL_STANDARD/pi | pi | qwen-lokal/qwen |
| Tempo-Messung OpenCode | scripts/bench/tempo_1169/tempo_lauf.py:MODELL_STANDARD/opencode | opencode | qwen/qwen |
| Code-Review | scripts/audit_code_review.py:REVIEW_MODELL | claude | claude-opus-5-6 |
| Review-Bot | scripts/review_lage.py:REVIEW_MODELL | claude | claude-sonnet-5-6 |
| Weck-Weiche | scripts/weck_weiche.py:MODELL | claude | claude-haiku-5-5 |
| Cockpit-Kurzfassung | scripts/cockpit_kurz.py:MODELL | claude | claude-sonnet-5-6 |
| Langstack-Bau | scripts/langstack_bau.py:STANDARD_MODELL | opencode | openai/gpt-5.6-sol |
| Langstack-Probe | scripts/langstack_probe.py:STANDARD_MODELL | opencode | openai/gpt-5.6-sol |
| OpenCode-Sitzungsvorgabe | scripts/orca_ticket.py:OPENCODE_VORGABE_MODELL | opencode | openai/gpt-6.1-terra |
| Praxis-Pruefer | scripts/praxis_lauf.py:PRAXIS_PI_PRUEFER | pi | opencode-go/glm-5.3-flash |
| Praxis-Pong | scripts/praxis_lauf.py:cli_pong | claude | claude-haiku-5-5 |
| Praxis-Pong Ersatz 1 | scripts/praxis_lauf.py:cli_pong/ersatz-1 | pi | openai/gpt-6.1-terra |
| Praxis-Pong Ersatz 2 | scripts/praxis_lauf.py:cli_pong/ersatz-2 | pi | commandcode/z-ai/glm-5.3-flash |
| Abnahme-Router Opus | scripts/abnahme_router_matrix.py:ROUTERS/opus | claude | opus |
| Abnahme-Router Sol | scripts/abnahme_router_matrix.py:ROUTERS/sol | opencode | openai/gpt-6.1-sol |
| Abnahme-Helfer Terra | scripts/abnahme_router_matrix.py:SUBS/terra | opencode | openai/gpt-5.6-terra |
| Abnahme-Helfer Sonnet | scripts/abnahme_router_matrix.py:SUBS/sonnet-5.6 | claude | claude-sonnet-5-6 |
| Abnahme-Helfer Haiku | scripts/abnahme_router_matrix.py:SUBS/haiku-5.5 | claude | claude-haiku-5-5 |

## Tabelle D — Gemessene Claude-Namen, die der Katalog noch nicht führt

Die Zeile entfällt, sobald der Katalog den Namen führt. Tabelle D dokumentiert nur den gemessenen Katalog-Verzug und gibt keine Freigabe; jeder Name muss als Claude-Abrufname in Tabelle B stehen.

| model | gemessen_am | beleg |
|---|---|---|
| claude-opus-5-6 | 2026-12-21 | #5277 |
| claude-sonnet-5-6 | 2026-12-21 | #5277 |

## Tabelle E — Start je Aufgabe

Optionale Einstellung, keine Freigabe und keine neue Messung. Ohne passende
Zeile gilt der bisherige Startname; die Freigabe-Messung für Neon lief auf medium.
Eine andere gültige Stufe wird nur hier eingetragen, nicht im Code oder als Regel. Zurzeit keine Zeile: Neon prüft seit 2027-01-01 wieder auf medium (Hans, #6084; Messung #6096).

| basismodell | aufgabe | startet_als | beleg |
|---|---|---|---|

## Google-Einordnung 2026-08-18 (Hans' Hypothese belegt geprüft)

**Hypothese:** *Gemini 3.7 Flash ist stärker als Gemini 3.1 Pro; 3.1 Pro läuft generell schlecht.*
**Ergebnis: überwiegend bestätigt — mit einer Einschränkung.**

- **3.1 Pro läuft schlecht — bestätigt, gut belegt.** Unabhängige Berichte und das Google-AI-Forum führen
  3.1 Pro als **das unzuverlässigste Frontier-Modell 2026**: TTFT ~29s (Spitzen bis 104s), ~45 % 503-Fehler
  in Spitzenzeiten (Dez 2025–Feb 2026), 60–90s "thinking" selbst bei einfachen Fragen, dokumentierte
  Regressionen ("2026 Stability Crisis", Google AI Dev Forum, abgerufen 2026-08-18).
- **3.7 Flash schlägt / matcht 3.1 Pro beim Coding — bestätigt.** Auf Coding-/Agentic-Benchmarks legt
  3.7 Flash klar zu (DeepSWE v1.1 **65.3 %** von 49.0; FrontierCode 43.6 %) und ist ~3x schneller
  (340 vs. 113 tok/s), günstiger ($0.58 vs. $1.74/1M) und stabil. DataCamps Urteil: **3.7 Flash als Default
  nutzen** (datacamp.com/blog/gemini-3-7-flash, abgerufen 2026-08-18).
- **Einschränkung (ehrlich):** Auf **roher** Einzelschuss-Intelligenz hält 3.1 Pro teils noch mit oder vorn
  (SWE-Bench Verified 80.6 %). "Stärker" gilt also für **praktische/agentische** Arbeit, Stabilität, Speed
  und Kosten — nicht zwingend für jede Roh-Benchmark-Zahl.

**Folge für die Einordnung (geändert):** Gemini 3.1 Pro **frontier→`stark`** herabgestuft (dokumentierte
Unzuverlässigkeit + trailt Anthropic/OpenAI + eigenes Flash matcht es beim Coding); Gemini 3.7 Flash
**leicht-schnell→`stark`** hochgestuft (matcht das frühere Pro-Flaggschiff beim Coding). Beide stehen damit
auf `stark`, wobei Flash der bessere **Betriebs**-Griff ist. Die älteren Flash-Gen (3.6/3.5) bleiben
`leicht-schnell`. Diese Stufen-Korrektur ist ein begründeter **Urteilsentscheid**, keine Messung — als
UNSICHER markiert.

---

## Wie das rein und raus soll (Prosa, nicht gebaut)

- **Die zwei Tabellen sind die einzige Quelle.** Ein neues CLI-Modell = **eine Zeile in Tabelle A** (das Urteil)
  plus **je eine Zeile in Tabelle B** pro Abrufname/Denkstufe/Speed-Variante. Ein Modell fällt weg = Zeilen weg.
  Ausnahme Jev: nur Tabelle A (`routing`); der Anschluss läuft über systemone via `scripts/jev_client.py`, nicht über die CLI; genutzt nur über `classifier.py` für `worker_start` (seit RB #2916).
- **Die Spaltennamen sind der Vertrag.** Tabelle A: `basismodell · hersteller · stärke · einsatz_primär ·
  einsatz_zweit · quelle · beleg/ableitung · freigabe`. Tabelle B: `cli · model · basismodell · abo · denkstufe ·
  speed_variante · abstellgleis`. Wer das später maschinell liest, liest gegen diese Namen; eine Umbenennung ist Vertragsbruch.
  `abstellgleis` ∈ {`ja`, `—`}; `ja` = belegt auffälliges Modell, wird in der Sortierung ans Ende gestellt
  (nie ausgeschlossen), bis `SYS-LANGSTACK` es neu bewertet.
- **Erlaubte Werte:** `stärke` ∈ {`frontier`, `stark`, `leicht-schnell`} · `einsatz_*` ∈ {`bau`, `pruefung`,
  `audit`, `recherche`, `allrounder`} · `freigabe` = `—` oder Komma-Liste aus {`pruefung`, `bau`, `bau-aufsicht`, `recon`, `routing`, `code-review`} (unbekanntes Token = Fehler) · `denkstufe` ∈ {`xhigh`, `high`, `medium`, `low`, `thinking`, `—`} ·
  `speed_variante` ∈ {`fast`, `highspeed`, `—`}. `basismodell` in Tabelle B muss exakt einem `basismodell`
  aus Tabelle A entsprechen (das ist der Join).
- **Ablösung:** Die ehemalige Spalte `schwerbau` wurde ersetzt durch `freigabe` (W-MODELLEINSATZ-3).
- **`freigabe` — Bedeutung:** Hans' Einsatz-Erlaubnis, unabhängig von Stärke und primärem Einsatz. `bau-aufsicht` = Bauen mit sichtbarer Aufsicht; `routing` = Hans' Eigenschaft „schnell und billig", keine Leistungs-Messung und noch kein Leser in W1–W3; `pruefung` gilt für alle Prüf-Arten einschließlich der Treue-Prüfung (`--pruef-art treue`): Prüfer und jeder Ersatz kommen ausschließlich aus diesem Wert (Hans-Entscheid 2026-11-04, Ticket #1195; die frühere Freigabe `treue` ist entfallen). `code-review` erlaubt ausschliesslich den festen Code-Review (Hans 2026-12-21 #5277), nicht die allgemeine Pruefer-Wahl und nicht den Bau. `—` = keine Erlaubnis.
- **Pflege von Hand:** Ändert sich ein Modell, reicht **eine** Änderung in Tabelle A — alle Abrufnamen erben; nur die Claude-Kurznamen erben keine Freigabe.
  Neue Denkstufe/Speed-/Kontext-Variante = nur eine Zeile in Tabelle B.
- **Wichtig — kein Bau hier:** Ob und **wie** das System diese Tabellen einliest (Parser, Fallback bei
  fehlender Zeile, Verdrahtung mit Router/Prüfer-Auswahl), ist ein **eigener Bau-Schritt mit eigenem
  Hans-Go** und wird hier **nicht** entschieden. v0.1 liefert nur die **Daten**.
- **Ablösung:** Sobald die organische Wertung aus echten Läufen (LangSmith) steht, ersetzt die diese
  Handtabelle — die Kategorisierung ist die Brücke, nicht das Ziel.

## Wächter (geplant, kein Bau-Go)

Damit die Liste nicht still veraltet, ist als **späterer Bau-Schritt** ein kleiner Wächter vorgesehen: Er
fragt regelmäßig die **Live-Zugänge** über `model_registry.alle_kandidaten()` ab und vergleicht sie mit
Tabelle B. Zwei Meldungen: **(1)** jeder Abrufname aus Tabelle B, der in der Live-Abfrage **fehlt**
(toter/umbenannter Zugang), und **(2)** jedes Live-Modell, das **noch nicht** in Tabelle B steht (neuer
Zugang ohne Einordnung). Das ist nur die **Absicht** — kein Code, keine Implementierung; die Umsetzung ist
der eigene Bau-Schritt mit eigenem Go.

## Fremdheit über Durchreicher — geprüft, kein Leck (2026-08-18)

**Tech-Ebene:** Dasselbe Haus ist über mehrere Zugänge erreichbar — Anthropic direkt über die
`claude`-CLI **und** über den Durchreicher `agy` (`agy/claude-sonnet-4-6`,
`agy/claude-opus-4-6-thinking`). Frage: Kann so ein `agy/claude-*` bei einem Claude-Router
fälschlich als *fremder* Pflicht-Prüfer eingesetzt werden? **Gemessen 2026-08-18 (read-only):
nein.** Die Familienbestimmung `gegencheck.familie()` (`scripts/gegencheck.py:235-295`) fragt
**zuerst** `model_registry.hersteller()`, wo `agy/claude-sonnet-4-6` in `HERSTELLER_BELEGT`
(`scripts/model_registry.py:176-183`) als `anthropic` an der **vollen** ID steht — keine
Teilstring-Regel. Einzige Hersteller-Auskunft ist `model_registry.hersteller()`; bei Ausfall gilt die Familie laut gemeldet als unbekannt (Ablehnung).
Abgewiesen wird an zwei Stellen unabhängig: Vorfilter `kandidaten_pruefer`
(`scripts/gegencheck.py:487`, `fam == native` → raus) und Schloss `assert_pairing_fremd`
(`:341-345`); selbst bei Registry-Ausfall greift der `None`-Riegel (`:336-339`) fail-closed.
Direktaufruf gemessen: Paar mit `agy/claude-sonnet-4-6` unter `--native claude` → **abgelehnt**
(„nativ-eigener Prüfer ist verboten"), echtes Fremdpaar → durchgelassen.

**Laien-Ebene:** Ein Claude, das über Antigravity läuft, ist immer noch ein Claude — und das
System durchschaut das. Ein Claude-Router bekommt darüber keinen Claude als „fremden" Prüfer
untergeschoben. Der Zugang ändert das Herstellerhaus nicht.

*Bezug zur Abo-Spalte:* Genau die in Tabelle B sichtbaren Ein-Modell-über-zwei-Abos-Fälle sind
die Stelle, an der so etwas auffallen könnte — hier ist es für Anthropic geprüft und sauber.
Der Nebenbefund bleibt: die belegte Herstellerliste führt `agy/claude-*` korrekt, aber **nicht**
lückenlos (NVIDIA/Nemotron fehlt, siehe Tabelle A) — der geplante Wächter deckt Zugänge ab,
nicht die Herkunfts-Belege.
