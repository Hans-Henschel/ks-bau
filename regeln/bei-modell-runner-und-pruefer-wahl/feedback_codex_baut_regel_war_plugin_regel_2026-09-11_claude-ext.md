---
name: feedback-codex-baut-regel-war-plugin-regel
description: "Es gibt keine Direktive „Codex darf nicht bauen“; nur der Plugin-/Subagent-Pfad wird nicht zum Bauen genutzt. Gebaut wird über den Bau-Adapter mit einem Werkzeug aus `CLIS`."
metadata: 
  node_type: memory
  type: feedback
  originSessionId: b4483ef1-800f-429c-b6bd-31e8b632688b
  modified: 2026-07-20T18:42:05.767Z
lagen:
  - Bei Modell-, Runner- und Prüfer-Wahl
bindung: P2
maschinell geprüft: ""
---

**Ob Codex heute baut, ist nicht belegt:** das Codex-CLI steht nicht in `CLIS` (`CLIS` in `scripts/cli_adapter.py:1994` mit den Werkzeugen `pi`, `opencode`, `claude`, `agy`; `choices=sorted(CLIS)` mit Hilfetext `opencode | claude | agy | pi` in `scripts/cli_adapter.py:5375`, Stand 2026-12-02). Gültiger Bau-Weg heute: `scripts/build.py` bzw. `scripts/cli_adapter.py run` mit einem Werkzeug aus `CLIS` (Skript-Kette, `AGENTS.md`, Abschnitt „Skript-Kette"); welche Werkzeuge und Modelle bauen, zeigt `scripts/eskalation.py kandidaten`.

**Es gibt KEINE Hans-Direktive „Codex darf nicht bauen."**

**How to apply:**
1. **Bei „laut Direktive X darf nicht Y" IMMER erst am Code prüfen, ob Y längst passiert.** Hier hätte ein Grep im Bau-Adapter und in der Messreihe gereicht. Doku kann veralten; verdrahteter Code und Messreihen belegen den Stand zu ihrem Datum (ihr Datum mitlesen).
2. **Verallgemeinerungs-Riecher:** Wenn eine Index-/Kurzfassung enger klingende Ur-Regeln breiter macht (hier: „Plugin" → weg), am Ur-Text prüfen, welcher Gegenstand wirklich gemeint war.
3. Geltend ist: der **Plugin-/Subagent-Pfad** wird nicht zum Bauen genutzt. Gebaut wird über den Bau-Adapter `scripts/build.py` (bzw. `scripts/cli_adapter.py run`) — dort schreibt KS selbst, alle Wächter greifen.

**Herkunft (Entscheidung mit Begründung, 2026-07-20):**
Beleg im Code, nicht in Doku: der damalige `scripts/backend_adapter.py` trug `BACKENDS["codex"]` (gleichrangig neben `opencode`) — seit 2026-07-24 archiviert (`scripts/_archive/backend_adapter.py`, W-NEU-ARCHIV-1).
Hans wörtlich 2026-07-20: „ich hab nie gesagt, dass Codex nicht bauen darf. Diese scheiß Direktive baust du immer wieder ein." und „vor allem ist doch schon lange klar, dass Codex baut."
Aus dem Regelteil hierher verschoben, Archiv-Hinweis aus „Geltend ist“ Punkt 3: „der damalige `backend_adapter.py` mit `start → collect → apply` ist seit 2026-07-24 archiviert“ (Beleg steht oben: `scripts/_archive/backend_adapter.py`).
Aus dem Kopf (description) hierher verschoben (W7-E2 2026-12-01): „Die Regel 'Codex baut nie' war eine KI-Verallgemeinerung der Plugin-Regel — Hans hat das nie gesagt (Klarstellung 2026-07-20)“ · „registriertes Bau-Backend“.
Abgelöst am 2026-12-01, Grund: gemessener Ist-Zustand (`scripts/cli_adapter.py:5341` `choices=sorted(CLIS)`, Hilfetext `opencode | claude | agy | pi`; `grep -n -i codex scripts/build.py` 0 Treffer), alter Wortlaut: „Codex ist ein registriertes Bau-Backend und baut produktiv.“ · „Bauen mit Codex läuft über den Bau-Adapter“.
Aus dem Regelteil hierher verschoben (W7-E2 2026-12-01): „Hier hätte ein 30-Sekunden-Grep auf `BACKENDS` gereicht.“ (`BACKENDS` stand im archivierten `scripts/_archive/backend_adapter.py`).
Aus dem Regelteil hierher verschoben (Audit R1 2026-12-01, Fall, Stand 2026-07-12): „Codex baut produktiv.“ — Empirie `docs/belege/bench_data/bau_v4_2026-07-12.tsv`: `codex`/`gpt-5.6-sol`, mehrere Aufgaben/Stufen, 15/15 bestanden, exit 0.
Abgelöst am 2026-12-01, Grund: description „Codex baut (Bench-belegt)“ ist als heutiger Zustand unbelegt (`scripts/cli_adapter.py:1983,5341`).
Abgelöst am 2026-12-02 (W8), Grund: dieselbe Datei zeigt das Gegenteil (oben „Ob Codex heute baut, ist nicht belegt“; Herkunft: `BACKENDS["codex"]` in `scripts/_archive/backend_adapter.py` und die Messreihe `bau_v4_2026-07-12.tsv` galten zu ihrem Stand, nicht heute); alter Wortlaut: „Doku kann veralten, verdrahteter Code und Messreihen nicht.“
Abgelöst am 2026-12-02 (W8), Grund: Zeilenangaben veraltet (`sed -n 1983p scripts/cli_adapter.py` ist ein Kommentar, `sed -n 5341p` leer; `grep -n "opencode | claude | agy | pi" scripts/cli_adapter.py` = :5375, `CLIS = {` = :1994); alter Wortlaut: „(`scripts/cli_adapter.py:1983,5341`: `opencode | claude | agy | pi`)“
