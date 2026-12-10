---
name: run_in_background als Default für Subagent-Dispatches
description: Helfer laufen parallel, Wellen eines Sets nacheinander; Helfer immer, über scripts/cli_adapter.py bzw. scripts/build.py oder den eingebauten Helfer (gleichberechtigt, Modell ausdrücklich gesetzt); Papier-Pflege ist Helfer-Arbeit, nicht Router-Eigenarbeit
type: feedback
originSessionId: fa535e37-de7d-440d-a706-a33567320e76
lagen:
  - Bevor ein Subagent gebrieft wird
bindung: P2
maschinell geprüft: ""
---
Helfer werden immer eingesetzt und standardmäßig mit `run_in_background: true` gestartet — auch wenn der Router das Ergebnis für den nächsten Schritt braucht. `scripts/cli_adapter.py` (für Datei-Bau `scripts/build.py`) und der eingebaute Helfer des Werkzeugs stehen gleichberechtigt in der Kandidaten-Menge (Kern `AGENTS.md:82`); beim eingebauten Helfer wird das Modell immer ausdrücklich gesetzt. Papier-Pflege ist Helfer-Arbeit, nicht Router-Eigenarbeit (Kern `AGENTS.md:81`, `AGENTS.md:83`).

**How to apply:**
- Default-Modus für jeden Helfer-Aufruf: `run_in_background: true`
- Foreground nur wenn:
  - Hans hat explizit „warte auf Resultat bevor weiter" gesagt
  - Der Resultat ist trivial-kurz (Recherche unter 30s, ⚠ BAUCH) und keine andere Arbeit denkbar

**Mess-Stab:** Hans soll während laufender Subagents normal weiterschreiben können. Wenn ein Subagent läuft und Hans sagt „noch ein Punkt" — Router muss Antworten können, ohne dass der Subagent dazwischen abgebrochen werden muss.

**Herkunft (Entscheidung mit Begründung, 2026-05-03):** Hans-Direktive 2026-05-03.

Alter Wortlaut (W6-E3b 2026-11-30): Beginn der Beschreibung „Hans-Direktive 2026-05-03 — Helfer laufen parallel, Wellen eines Sets nacheinander; …“
Abgelöst am 2026-12-01, Grund: Kern `AGENTS.md:82` („das Kommandozeilen-Programm des Herstellers steht gleichberechtigt in der Kandidaten-Menge“), alter Wortlaut: „Bevorzugter Weg ist `scripts/cli_adapter.py`, für Datei-Bau `scripts/build.py`; der eingebaute Helfer des Werkzeugs ist ebenso erlaubt, sein Modell wird dabei immer ausdrücklich gesetzt.“ · Beschreibung: „bevorzugt über scripts/cli_adapter.py bzw. scripts/build.py, der eingebaute Helfer erlaubt mit ausdrücklich gesetztem Modell“.
Zahl (W7-E2 2026-12-01): „unter 30s“ trägt jetzt ⚠ BAUCH (kein Messweg).
