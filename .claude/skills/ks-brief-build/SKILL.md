---
name: ks-brief-build
description: "Router-Pflicht vor jedem Helfer-Start (Subagent, Fremd-CLI-Lauf) im KS-Projekt — zieht bei jedem Bauauftrag ('bau X', 'fix Y', 'erweitere Z', 'refactor von …') auch ohne ausdrückliche Briefing-Nennung, und bei 'brief mir den Subagent' / 'Subagent vorbereiten'. Baut den kompakten Brief nach regeln/bevor-ein-subagent-gebrieft-wird/regel_brief_bau_ablauf_bericht_2026-11-15_ticket-1978.md und prüft ihn mit scripts/brief_preflight.py self-check."
---

# ks-brief-build — Zeiger

Lies `regeln/bevor-ein-subagent-gebrieft-wird/regel_brief_bau_ablauf_bericht_2026-11-15_ticket-1978.md` und folge ihr. Kurz:

1. Input klären: Rolle, Auftrag in einer Zeile, Datei-Touches, Welle-ID + Klasse, Grenzen.
2. Ab Klasse 2: Konzept-Zitate wörtlich; bei Zweifel Späher (`ks-recon-schema`, `ks-recon-existenz`).
3. `python scripts/brief_preflight.py memory-lookup --touches <…>` und `brief-skelett --klasse <N> --touches <…>`; Platzhalter füllen, Rolle und Reminder als Zeiger, Beispiele wörtlich.
4. `python scripts/brief_preflight.py self-check --brief-file <f> --welle-id <id> --set-id <kennung>`; erst bei grünem Self-Check den Helfer starten.

Codex nur als Direct-CLI (`scripts/gegencheck.py`, `scripts/cli_adapter.py`).
