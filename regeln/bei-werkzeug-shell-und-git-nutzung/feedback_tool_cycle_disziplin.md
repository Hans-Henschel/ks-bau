---
name: Tool-Cycle-Disziplin — Cache-Read multipliziert sich über Cycles
description: Jeder Sub-Tool-Cycle ist ein API-Roundtrip mit voller Conversation-History als Cache-Read. Bei vielen Cycles (etwa 30-40, ⚠ BAUCH, ungemessen) summiert sich der Cache-Read zusätzlich. Bash-Heredoc-Bündelung + parallele Tool-Calls + weniger Verifikations-Cycles sind nach Erfahrung versteckte Großhebel (⚠ BAUCH, ungemessen).
type: feedback
lagen:
  - Bei Werkzeug-, Shell- und Git-Nutzung
bindung: P2
maschinell geprüft: ""
---

Jeder Tool-Call eines Subagents (oder Routers) ist ein eigener API-Roundtrip. Anthropic erhält pro Cycle die komplette bisherige Conversation als Input, generiert Output, ruft Tool, fügt Tool-Result an, nächster Cycle. Bei wachsendem Context wird Cache-Read pro Cycle größer.

**How to apply:**

### 1. Bash-Heredoc-Bündelung (größter Hebel nach Erfahrung, ⚠ BAUCH, ungemessen)

Statt N separate Tool-Cycles für N In-Place-Edits → **so wenig Cycles wie möglich**. Das native Edit-Tool ist ohnehin ein Cycle pro Edit; der Bündelungs-Hebel greift bei mehreren Full-File-Writes (`atomic_write_text`) und ihren `validate_code_write`-Läufen: **1 Bash-Call mit Python-Heredoc, das alle Full-File-Writes + Validierungen ausführt**.

**Anti-Pattern (je Write + Validierung ein eigener Cycle):**
```bash
# Cycle 1
python3 -c "from utils import atomic_write_text; print(atomic_write_text('a.md', content_a))"
# Cycle 2
python3 -c "from utils import validate_code_write; print(validate_code_write('a.md'))"
# ... je weitere Datei 2 weitere Cycles
```

**Korrekt-Pattern (1 Cycle):**
```bash
python3 << 'EOFPY'
from utils import atomic_write_text, validate_code_write
writes = [
    ('a.md', content_a),
    ('b.md', content_b),
    # ... weitere (pfad, content)-Tupel
]
for i, (pfad, content) in enumerate(writes, 1):
    n = atomic_write_text(pfad, content, caller_hint="welle-bau")  # gibt geschriebene Bytes (int)
    r = validate_code_write(pfad)
    print(f"Write {i}: bytes={n} ok={r['ok']} null_bytes={r['null_bytes']} ast_parse={r['ast_parse']} size={r['size']}")
EOFPY
```
(In-Place-Modifikationen laufen weiter über das native Edit-Tool — ein Cycle je Edit, danach `validate_code_write`.)

**Spar-Wirkung:** 9 Cycles → 1 Cycle = **8 Cycles weniger Cache-Read** für diesen Block.

### 2. Parallele Tool-Calls in einem Message-Block

Wo Tool-Calls keine Reihenfolge-Abhängigkeit haben (z.B. mehrere `Read` parallel, mehrere `Grep` parallel, ein `Bash` und ein `Read` parallel), in einem Message-Block bündeln. Anthropic-Tool-Use-Mechanik erlaubt parallele Tool-Calls pro Turn.

**Anti-Pattern:** sequenzielle Tool-Calls in separaten Turns für unabhängige Operationen.

**Korrekt:** alle unabhängigen Tool-Calls in einem Turn → 1 Cycle statt N.

### 3. Verifikations-Cycles reduzieren

Sub macht nach Erfahrung 5-10 Verifikations-Cycles (⚠ BAUCH, ungemessen; Pyflakes, import server, yaml.safe_load, mention-counts grep, anti-pattern grep). Diese in **EINEM Verifikations-Bash-Heredoc** bündeln statt 5-10 separate Cycles.

**Brief-Klausel:**
```
Verifikations-Bündelung Pflicht: Alle Smoke-Tests + Greps + Pyflakes + YAML-Parse in EINEM Bash-Heredoc am Ende, nicht 5-10 separate Cycles. Spart Cache-Read-Multiplikator.
```

### 4. Lese-Disziplin

Read-Tool zählt auch als Cycle (Tool-Result wird in Context geladen). Statt 5 separate Reads kleiner Files → 1 `cat A B C D E` via Bash (1 Cycle, alle Inhalte in einem Tool-Result). Aber: nur sinnvoll wenn die Files alle gebraucht werden — sonst Read-Limit besser.

**Herkunft (ungeprüfte Praxis, 2026-05-06):** Datum aus Git: erste Aufnahme der Datei `948033fb9b` (2026-05-06; kein Datum im Dateinamen). Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): „persona-schutz wc-l“ in der Liste der Verifikations-Cycles (Produkt-Stoff, gibt es im Repo nicht, Ausnahme (c)) · „= 8× weniger Cache-Read“ (Rechenfehler: 9 auf 1 spart 8 Cycles, jetzt „8 Cycles weniger“, Ausnahme (c)).
Abgelöst am 2026-12-02 (W8), Grund: F5: „30-40 Cycles“ ohne Messweg (`grep -rIn "30-40 Cycles" regeln docs scripts agents`: nur diese Datei); als ⚠ BAUCH markiert (Kern `AGENTS.md:92`: Empirie-Beleg nennen oder ⚠ BAUCH); alter Wortlaut: „Bei 30-40 Cycles summiert sich der Cache-Read zusätzlich.“
Abgelöst am 2026-12-02 (W8), Grund: F5: „versteckte Großhebel“ und „größter Hebel“ ohne Messung; als ⚠ BAUCH markiert (Kern `AGENTS.md:92`); alter Wortlaut: „Bash-Heredoc-Bündelung + parallele Tool-Calls + weniger Verifikations-Cycles sind versteckte Großhebel.“
Abgelöst am 2026-12-02 (W8), Grund: F5: „größter Hebel“ ohne Messung (siehe `description`); als ⚠ BAUCH markiert; alter Wortlaut: „Bash-Heredoc-Bündelung (größter Hebel)“
Abgelöst am 2026-12-02 (W8), Grund: F5: „oft 5-10 Verifikations-Cycles“ ohne Messweg (`grep -rIn "5-10 Verifikations" regeln docs scripts agents`: nur diese Datei); als ⚠ BAUCH markiert; alter Wortlaut: „Sub macht oft 5-10 Verifikations-Cycles (Pyflakes, import server, yaml.safe_load, mention-counts grep, anti-pattern grep).“
