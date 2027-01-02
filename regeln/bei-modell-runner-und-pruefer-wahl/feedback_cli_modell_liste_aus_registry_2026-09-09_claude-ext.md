---
name: feedback_cli_modell_liste_aus_registry
description: "Modell-/Fähigkeits-Listen einer CLI IMMER aus deren autoritativer Quelle ziehen, nie aus einer Schwester-CLI ableiten/raten"
lagen:
  - Bei Modell-, Runner- und Prüfer-Wahl
bindung: P2
maschinell geprüft: ""
---

Beim Enumerieren der Modelle (oder Fähigkeiten) eines Werkzeugs die **autoritative Quelle genau dieses Werkzeugs** lesen — nicht von einer anderen CLI ableiten oder raten. Belegte Quellen (2026-07-11): OpenCode → `opencode models` · agy → `agy models` · **Codex → `~/.codex/models_cache.json`** (Codex hat KEINE `models`-Listenfunktion — genau die Lücke, die zum Raten verführt).

**Why:** Wer die Liste aus einer Schwester-CLI ableitet statt aus der Quelle des Werkzeugs zu lesen, erfindet Phantom-IDs; eine Benchmark, die Phantom-IDs testet, misst Phantome.

**How to apply:** Vor jedem CLI-Fähigkeits-/Modell-Test zuerst die werkzeug-eigene Registry/Listen-Quelle finden und lesen; fehlt ein `list`-Befehl, den Config-/Cache-Ort suchen (`models_cache.json` o.ä.). Erst DANN testen. Fehler-Interpretation ebenso: Live-API-Fehlertext der jeweiligen CLI lesen, nicht den einer anderen übertragen (OpenCodes „ChatGPT-Account-Sperre" galt NICHT für Codex). Spezialfall der Regeln [[feedback_recherche_first_bei_api_specs]] und [[feedback_subagent_berichte_grep_verifizieren]].

**Herkunft (ungeprüfte Praxis, 2026-07-11):**
Datum = Stand der belegten Quellen im Regelteil; das Datum des Falls ist nicht belegt.
Aus dem Regelteil hierher verschoben, alte Why-Zeile:
**Why:** Bei SYS-BENCH-01 Phase 1 habe ich die Codex-Testliste aus OpenCodes `openai/*`-Namen **abgeleitet** und dabei `gpt-5.6`/`gpt-5.6-pro` erfunden — die es in Codex nicht gibt (echte 5.6-Familie = `gpt-5.6-sol`/`-terra`/`-luna`). Ergebnis: „5.6 gesperrt" als Fehlschluss an Hans gemeldet, obwohl Codex 5.4–5.6 komplett kann (6/6). Hans hat's am eigenen Picker sofort widerlegt. Eine Benchmark, die Phantom-IDs testet, misst Phantome.
Verweis auf eine archivierte Regel (c), aus dem Regelteil hierher verschoben (W7-E2 2026-12-01; archiviert 2026-11-15, `regeln/_archive/feedback_modellkarte_einzige_faehigkeits_quelle_2026-09-11_claude-ext.md`): „verwandt mit [[feedback_modellkarte_einzige_faehigkeits_quelle]]“.
