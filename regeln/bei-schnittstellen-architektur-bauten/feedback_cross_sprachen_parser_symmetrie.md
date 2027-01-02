---
name: Cross-Sprachen-Parser-Symmetrie
description: Bei „gemeinsamer Block-Finder"-Wurzel beide Implementierungen (z.B. JavaScript + Python) synchron fixen; Audit prüft beide Seiten.
lagen:
  - Bei Schnittstellen-/Architektur-Bauten
bindung: P2
maschinell geprüft: ""
---
# Cross-Sprachen-Parser-Symmetrie

Wenn ein Prüfer eine Wurzel als "gemeinsamer Block-Finder / shared Parser / unified Pattern" beschreibt, ist das möglicherweise ein KONZEPT-Anspruch und keine geteilte Implementierung (ein belegter Fall, siehe Herkunft).

## Pattern für Audit + Bau

- Bei "gemeinsamer X" als Wurzel-Diagnose: explizit prüfen ob X wirklich GETEILT ist (shared module, exported function, gemeinsame Bibliothek) oder nur konzeptuell parallel implementiert
- Audit-Check muss BEIDE Sprachen-Seiten verifizieren (JavaScript- und Python-Seite, falls beide den Parser haben)
- Smoke-Tests MÜSSEN gegen ECHTEN Output der ANDEREN Seite laufen:
  - JavaScript-Parser-Smoke gegen echte Ausgaben der Python-Seite
  - Python-Parser-Smoke gegen echtes, von JavaScript erzeugtes Format (falls relevant)
- Bei Sub-Welle-Brief: wenn Wurzel-Pattern auf mehrere Implementierungen zutrifft, MUSS Brief explizit beide Seiten in den Scope nehmen oder als getrennte Sub-Wellen mit Cross-Cut-Notiz dispatchen

## Pflicht für Pre-Welle-Cross-Grep

Bei Wurzel-Diagnose "Block-Finder / Parser / shared Pattern": Cross-Grep nach allen Implementierungen in beiden Sprachen:

```bash
grep -rn "<funktion-name>" --include="*.py" scripts/              # Python-Seite
grep -rn "<funktion-name>" --include="*.js" .opencode/plugins/    # JavaScript-Seite
```

Tabelle landet im Sub-Brief, klar markiert welche Sprache welche Implementierung hat + ob sie wirklich shared sind.

**Herkunft (ungeprüfte Praxis, 2026-05-11):**
Wurzel-Beispiel

W-Bibel-Live 2026-05-11: Codex Round 1 Finding F-1 "parse_section_entries gemeinsamer Block-Finder als Wurzel statt Regex-Slicing-Duplikat zwischen append/discard/edit". Beide Implementierungen (`production_bible.py` in Python, `ProductionBibleViewer.jsx` in JavaScript) wurden mit IDENTISCHER 3-Segment-Strict-Split-Logik gebaut. Bei 4-Segment-Header (Title mit em-dash-Subtitle, z.B. "Alex — Jugendlicher, Cyberpunk-Scarring") brachen BEIDE Parser auf gleiche Weise.

Frontend-Hotfix-1 fixte nur eine Seite. Backend-Bug blieb unentdeckt bis Hans-Live-Test → Hotfix-3 nötig.
Aus dem Regelteil hierher verschoben (W7-E1 2026-12-01, Zweifel B 55, Produkt-Pfade, Ausnahme (c); `01_Agent/` und `ks-frontend/` gibt es im Repo nicht, JavaScript liegt hier unter `.opencode/plugins/`): description „Frontend (JS) + Backend (Python)" · „(Frontend + Backend, falls beide den Parser haben)" · „Frontend-Parser-Smoke gegen echte Backend-Markdown-Files" · „Backend-Parser-Smoke gegen echtes Frontend-erzeugtes Format" · `grep -rn "<funktion-name>" --include="*.py" 01_Agent/        # Backend` · `grep -rn "<funktion-name>" --include="*.js" --include="*.jsx" ks-frontend/  # Frontend`
Abgelöst am 2026-12-02 (W8), Grund: Die Häufigkeitsaussage „oft“ trägt ein einziger belegter Fall (Herkunft: W-Bibel-Live 2026-05-11, Codex Round 1 Finding F-1); eine Häufigkeit ist im Repo nicht gemessen, die Aussage ist auf „möglicherweise“ begrenzt; die Handlung (beide Seiten prüfen) bleibt; alter Wortlaut: „Wenn ein Prüfer eine Wurzel als "gemeinsamer Block-Finder / shared Parser / unified Pattern" beschreibt, ist das oft ein KONZEPT-Anspruch, KEINE geteilte Implementierung.“
