# Fix-Dienst-Zählweg — `scripts/fixdienst_zaehlen.py`

Herkunft: W-FIX-7, #4783, neu 2026-12-17.

W-FIX-8 (#4829): Routine fixdienst ruft über scripts/worker_fixdienst.py (Adapter) diesen Zählweg täglich 06:30; Aufruf python scripts/worker_start.py fixdienst [--trocken].

- **Zweck:** zählt nur lesend die unsortierten Einträge der Befund-Akten und der verstreuten Fix-Tickets, den Ausfall-Zuwachs (gesamt und ohne Bild) und Park-Treffer; fehlende Größen stehen als Lücke im Bericht, nie als 0.
- **Aufruf:** `python scripts/fixdienst_zaehlen.py [--json] [--tage N] [--seit JJJJ-MM-TT]`.
- **Dry-run:** entfällt (liest nur).
- **Risiko:** gh-Abruf (nur `issue list` und `api … --paginate --slurp`), kein Schreiben; Lücken sichtbar statt 0.
- **Rollback:** entfällt (nichts geschrieben).
- **Beispiel:** `python scripts/fixdienst_zaehlen.py --json`.
