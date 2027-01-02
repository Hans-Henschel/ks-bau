"""test_bench_backfill_aggregate.py — hermetische Fixtures fuer den Panel-
Aggregat-Nachtrag (W-SBL-Backfill-1).

Testet `bench_live_plan_import.import_panel_aggregate()` — die neue,
ADDITIVE Funktion, die den historischen Rueckstand deckt: fuer 14 der 16
Alt-Panels existieren die Judge-Rohdaten (anon/_mapping_*.json, anon/P1-3.md,
JUDGE_J1-3.json) nicht mehr, aber die PANEL_<welle>.md selbst traegt noch das
Aggregat (Sieger, Borda, Zeitstempel). `import_panel()` (der Voll-Importer
mit Judge-Pflichtquellen) bleibt hier UNVERAENDERT und wird nicht angefasst.

Alle Faelle laufen gegen ein Temp-Verzeichnis (tmp_path) — NIE ins echte
Lager bench_data/live der Beleg-Ablage. Die Fehlerfaelle nutzen eigene
Fixture-Panel-Verzeichnisse (keine echten Panel-Dateien werden veraendert).
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import bench_live_plan_import as plan_import  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REAL_PANEL_ROOT = Path(_ort_wurzeln.papier_basis()) / _ort_wurzeln.ARCHIV_ORDNER / "plan" / "temp_reports" / "panel"


def _write_panel_md(root, welle_id, body):
    root.mkdir(parents=True, exist_ok=True)
    (root / ("PANEL_%s.md" % welle_id)).write_text(body, encoding="utf-8")


# --- (a) echtes Panel importieren + Event pruefen ---------------------------


# --- (b) zweiter Aufruf gleiche welle_id -> noop ----------------------------


# --- (c) nicht-existente welle_id -> FileNotFoundError ----------------------

def test_c_missing_panel_file_raises(tmp_path):
    live = tmp_path / "live"
    try:
        plan_import.import_panel_aggregate(
            "WELLE-DIE-ES-NICHT-GIBT", panel_root=tmp_path, live_dir=live, set_id="ticket-9001"
        )
        assert False, "FileNotFoundError erwartet"
    except FileNotFoundError:
        pass
    assert not live.exists() or not list(live.glob("*.jsonl"))


# --- (d) Borda hat < 2 distinkte Plan-IDs -> ValueError ---------------------

def test_d_borda_less_than_two_distinct_raises(tmp_path):
    panel_root = tmp_path / "panel_d"
    body = (
        "# PANEL-Ergebnis FIXTURE-D — Rev 1\n\n"
        "> **STATUS: WINNER: P1**\n\n"
        "- Erstellt: 2026-07-17 12:00Z (panel_tally.py)\n\n"
        "## Borda-Auszaehlung (Rang1=2 · Rang2=1 · Rang3=0)\n\n"
        "| Plan | Borda | treue-Summe | wurzel-Summe |\n"
        "|---|---|---|---|\n"
        "| P1 | 3 | 12 | 12 |\n"
    )
    _write_panel_md(panel_root, "FIXTURE-D", body)

    live = tmp_path / "live"
    try:
        plan_import.import_panel_aggregate("FIXTURE-D", panel_root=panel_root, live_dir=live,
                                            set_id="ticket-9001")
        assert False, "ValueError erwartet"
    except ValueError as exc:
        assert "Borda" in str(exc)
    assert not live.exists() or not list(live.glob("*.jsonl"))


# --- (e) WINNER nicht in Borda -> ValueError --------------------------------

def test_e_winner_not_in_borda_raises(tmp_path):
    panel_root = tmp_path / "panel_e"
    body = (
        "# PANEL-Ergebnis FIXTURE-E — Rev 1\n\n"
        "> **STATUS: WINNER: P9**\n\n"
        "- Erstellt: 2026-07-17 12:00Z (panel_tally.py)\n\n"
        "## Borda-Auszaehlung (Rang1=2 · Rang2=1 · Rang3=0)\n\n"
        "| Plan | Borda | treue-Summe | wurzel-Summe |\n"
        "|---|---|---|---|\n"
        "| P1 | 3 | 12 | 12 |\n"
        "| P2 | 0 | 12 | 11 |\n"
        "| P3 | 6 | 14 | 15 |\n"
    )
    _write_panel_md(panel_root, "FIXTURE-E", body)

    live = tmp_path / "live"
    try:
        plan_import.import_panel_aggregate("FIXTURE-E", panel_root=panel_root, live_dir=live,
                                            set_id="ticket-9001")
        assert False, "ValueError erwartet"
    except ValueError as exc:
        assert "WINNER" in str(exc) or "P9" in str(exc)
    assert not live.exists() or not list(live.glob("*.jsonl"))


# --- (f) WINNER_KNAPP wird als echter Sieger erfasst (Codex-Fix 1) ----------

def test_f_winner_knapp_is_recognized_as_winner(tmp_path):
    panel_root = tmp_path / "panel_f"
    body = (
        "# PANEL-Ergebnis FIXTURE-F — Rev 1\n\n"
        "> **STATUS: WINNER_KNAPP: P2 (Tie-Break — 1/3 Judges nicht auf Rang 1)**\n\n"
        "- Erstellt: 2026-07-17 12:00Z (panel_tally.py)\n\n"
        "## Borda-Auszaehlung (Rang1=2 · Rang2=1 · Rang3=0)\n\n"
        "| Plan | Borda | treue-Summe | wurzel-Summe |\n"
        "|---|---|---|---|\n"
        "| P1 | 3 | 12 | 12 |\n"
        "| P2 | 4 | 14 | 15 |\n"
        "| P3 | 2 | 10 | 9 |\n"
    )
    _write_panel_md(panel_root, "FIXTURE-F", body)

    live = tmp_path / "live"
    result = plan_import.import_panel_aggregate("FIXTURE-F", panel_root=panel_root, live_dir=live,
                                                 set_id="ticket-9001")
    assert result.status == "appended"

    files = list(live.glob("*.jsonl"))
    event = json.loads(files[0].read_text(encoding="utf-8").strip())
    assert event["score_urteil"]["winner_plan"] == "P2"


# --- (g) PATT_HANS bleibt "none" (Regressionsschutz) -------------------------

def test_g_patt_hans_stays_none(tmp_path):
    panel_root = tmp_path / "panel_g"
    body = (
        "# PANEL-Ergebnis FIXTURE-G — Rev 1\n\n"
        "> **STATUS: PATT_HANS (Kandidaten: P1, P2 — Hans waehlt)**\n\n"
        "- Erstellt: 2026-07-17 12:00Z (panel_tally.py)\n\n"
        "## Borda-Auszaehlung (Rang1=2 · Rang2=1 · Rang3=0)\n\n"
        "| Plan | Borda | treue-Summe | wurzel-Summe |\n"
        "|---|---|---|---|\n"
        "| P1 | 3 | 12 | 12 |\n"
        "| P2 | 3 | 12 | 12 |\n"
        "| P3 | 0 | 5 | 4 |\n"
    )
    _write_panel_md(panel_root, "FIXTURE-G", body)

    live = tmp_path / "live"
    result = plan_import.import_panel_aggregate("FIXTURE-G", panel_root=panel_root, live_dir=live,
                                                 set_id="ticket-9001")
    assert result.status == "appended"

    files = list(live.glob("*.jsonl"))
    event = json.loads(files[0].read_text(encoding="utf-8").strip())
    assert event["score_urteil"]["winner_plan"] == "none"


# --- (h) doppelte Borda-Zeile fuer dieselbe Plan-ID -> ValueError (Codex-Fix 2)

def test_h_duplicate_borda_row_raises(tmp_path):
    panel_root = tmp_path / "panel_h"
    body = (
        "# PANEL-Ergebnis FIXTURE-H — Rev 1\n\n"
        "> **STATUS: WINNER: P1**\n\n"
        "- Erstellt: 2026-07-17 12:00Z (panel_tally.py)\n\n"
        "## Borda-Auszaehlung (Rang1=2 · Rang2=1 · Rang3=0)\n\n"
        "| Plan | Borda | treue-Summe | wurzel-Summe |\n"
        "|---|---|---|---|\n"
        "| P1 | 3 | 12 | 12 |\n"
        "| P2 | 0 | 12 | 11 |\n"
        "| P1 | 6 | 14 | 15 |\n"
    )
    _write_panel_md(panel_root, "FIXTURE-H", body)

    live = tmp_path / "live"
    try:
        plan_import.import_panel_aggregate("FIXTURE-H", panel_root=panel_root, live_dir=live,
                                            set_id="ticket-9001")
        assert False, "ValueError erwartet"
    except ValueError as exc:
        assert "P1" in str(exc) and "mehrfach" in str(exc)
    assert not live.exists() or not list(live.glob("*.jsonl"))


# --- (i) Regression W-BENCH-SETHARDCODE-FIX: set_id ist PFLICHT. Ohne Angabe
#     bricht der Aufruf laut (TypeError), nichts wird geschrieben und es gibt
#     KEINEN stillen Fallback. (W-ABBAU-11: die frueher moegliche
#     Ermittlung aus der Sperrtafel ist mit ihr entfallen.) ------------------

def test_i_set_id_ist_pflicht_kein_stiller_fallback(tmp_path):
    panel_root = tmp_path / "panel_i"
    body = (
        "# PANEL-Ergebnis FIXTURE-I \u2014 Rev 1\n\n"
        "> **STATUS: WINNER: P1**\n\n"
        "- Erstellt: 2026-07-17 12:00Z (panel_tally.py)\n\n"
        "## Borda-Auszaehlung (Rang1=2 \u00b7 Rang2=1 \u00b7 Rang3=0)\n\n"
        "| Plan | Borda | treue-Summe | wurzel-Summe |\n"
        "|---|---|---|---|\n"
        "| P1 | 3 | 12 | 12 |\n"
        "| P2 | 0 | 12 | 11 |\n"
    )
    _write_panel_md(panel_root, "FIXTURE-I", body)

    live = tmp_path / "live"
    with pytest.raises(TypeError):
        plan_import.import_panel_aggregate("FIXTURE-I", panel_root=panel_root, live_dir=live)
    assert not live.exists() or not list(live.glob("*.jsonl"))

# W-ABBAU-11 (#1009): Tests dieser Datei abgemeldet, Grund in der Commit-Zeile `Test-entfernt:`.
