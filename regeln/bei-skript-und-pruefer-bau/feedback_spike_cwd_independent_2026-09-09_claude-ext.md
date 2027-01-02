---
name: spike-cwd-independent
description: Spike-/scripts-Throwaways müssen CWD-unabhängig sein (Pfade auf __file__ ankern) — sie laufen auch aus dem scripts/-Ordner
lagen:
  - Bei Skript- und Prüfer-Bau
bindung: P2
maschinell geprüft: ""
---

Spike-/Throwaway-Skripte in `scripts/` müssen ihre Datei-Pfade auf das Skript selbst ankern (`os.path.dirname(os.path.abspath(__file__))`), NICHT auf `os.path.abspath("scripts/...")` (= CWD-relativ). Skripte laufen auch **aus dem `scripts/`-Ordner** (`cd scripts` → `py x.py`), wodurch CWD-relative Pfade zu `scripts/scripts/...` verdoppeln → `FileNotFoundError`.

**How to apply:** In JEDEN Spike-Brief an den Bau-Sub die Zeile aufnehmen: „Datei-Pfade auf `__file__` ankern, nicht CWD-relativ — Skript muss aus jedem Verzeichnis laufen." Gilt für alle `scripts/`-Throwaways. Siehe auch [[feedback_run_in_background_default]] (Spike-Dispatch-Mechanik).

**Herkunft (ungeprüfte Praxis, 2026-06-21):**
**Why:** Zweimal in Folge blockiert (MJ-Treue-Spike + MJ-Omni-Diagnose-Spike, 2026-06-21) — je ein verlorener Test-Round-Trip, während Hans' MJ-Chrome schon lief.
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01, Ausnahme (a)): „Hans führt Skripte gewohnheitsmäßig aus dem `scripts/`-Ordner aus“ und „— Hans läuft sie aus dem scripts/-Ordner“ (Gewohnheit von Hans als Anlass, ohne Beleg im Repo; die Wirkung „auch aus `scripts/` lauffähig“ bleibt im Regelteil).
