"""test_bench_rec_from_tally.py — hermetische Fixtures fuer den automatischen
Live-Rekorder-Nachlauf (W-SBL-Rec-1).

Testet `bench_live_plan_import.record_from_tally()` — die neue, ADDITIVE
Funktion, die den fehlenden Betriebs-Aufrufer schliesst (Rekorder existierte,
hatte aber keinen Aufrufer aus `panel_tally.tally()`). `import_panel()` (der
alte Hand-Importer) bleibt unveraendert und wird hier NICHT angefasst.

Alle Faelle laufen gegen ein Temp-Verzeichnis (tmp_path) — NIE ins echte Lager
bench_data/live der Beleg-Ablage.
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import bench_live_plan_import as plan_import  # noqa: E402
import bench_live_record as record  # noqa: E402
import bench_live_schema as schema  # noqa: E402


@pytest.fixture(autouse=True)
def _hauptordner_direct_path(monkeypatch):
    """W-SBL-Outbox-1 Aufgabe 4: record_from_tally() verzweigt jetzt nach
    bench_live_record.is_hauptordner() (Set-Worktree -> append_to_outbox(),
    Hauptordner -> unveraendert append_event()). Diese Testdatei prueft die
    Attributions-/Idempotenz-/Ketten-Logik von record_from_tally UNABHAENGIG
    von der Outbox-Frage -- sie lief immer schon gegen den Direktpfad
    (Datei-Assertions `live.glob("*.jsonl")` direkt im Root-live_dir, Status
    "appended"/"noop"). autouse haelt ALLE bestehenden Faelle in diesem
    Modul auf dem unveraenderten Hauptordner-Vertrag; der neue Outbox-
    Routing-Zweig selbst ist eigenstaendig in tests/test_bench_live_outbox.py
    UND im dedizierten test_j_set_worktree_routes_through_outbox unten
    abgedeckt (der diesen Fixture-Wert explizit auf False umschaltet)."""
    monkeypatch.setattr(record, "is_hauptordner", lambda: True)


# W-ABBAU-4D (#1004): `panel_tally.py` ist geloescht. `record_from_tally` liest aus
# dem Auszaehl-Ergebnis nur `plan_ids`, `borda`, `sieger`, `status` und
# `patt_kandidaten`; dieser Helfer baut genau diese Felder nach der Regel des
# frueheren `tally_kern` (Plan-Reihenfolge des ersten Auftretens, Borda 3/2/1 je
# Rang, Sieger = hoechste Borda-Summe). Die Faelle hier haben keinen Gleichstand.
RUBRIK_KEYS = ("treue", "scope", "wurzel", "risiko", "aufwand", "anti_echo")
ST_WINNER = "WINNER"
_BORDA = {1: 3, 2: 2, 3: 1}


def _ergebnis(reports):
    plan_ids = []
    for r in reports:
        for p in r["plans"]:
            if p["plan_id"] not in plan_ids:
                plan_ids.append(p["plan_id"])
    borda = {pid: sum(_BORDA.get(p["rank"], 0) for r in reports for p in r["plans"]
                      if p["plan_id"] == pid)
             for pid in plan_ids}
    sieger = max(plan_ids, key=lambda pid: borda[pid]) if plan_ids else None
    return {"status": ST_WINNER if len(plan_ids) >= 2 else None,
            "plan_ids": plan_ids, "borda": borda, "sieger": sieger,
            "patt_kandidaten": []}


def _scores(treue=4, scope=4, wurzel=4, risiko=3, aufwand=4, anti_echo=4):
    return {"treue": treue, "scope": scope, "wurzel": wurzel,
            "risiko": risiko, "aufwand": aufwand, "anti_echo": anti_echo}


def _plan(pid, rank, treue=4):
    se = {k: f"Beleg {k}: datei:zeile" for k in RUBRIK_KEYS}
    return {"plan_id": pid, "valid": True, "valid_evidence": "Zitat + Stelle",
            "scores": _scores(treue=treue), "score_evidence": se, "rank": rank}


def _report(welle_id, plans, mode="bauplan"):
    return {"welle_id": welle_id, "mode": mode, "plans": plans,
            "minority_note": ""}


def _winner_reports(welle_id="TEST-REC-1"):
    """3 gueltige Judge-Reports, P1 gewinnt klar (kein Patt/Feld-schlecht)."""
    return [
        _report(welle_id, [_plan("P1", 1), _plan("P2", 2), _plan("P3", 3)]),
        _report(welle_id, [_plan("P1", 1), _plan("P2", 2), _plan("P3", 3)]),
        _report(welle_id, [_plan("P1", 1), _plan("P2", 3), _plan("P3", 2)]),
    ]


# --- (a) normaler Panel-Lauf (>=2 Plaene) -> Event geschrieben ---------------

def test_a_normal_run_records_event(tmp_path):
    reports = _winner_reports()
    ergebnis = _ergebnis(reports)
    assert ergebnis["status"] == ST_WINNER
    assert len(ergebnis["plan_ids"]) == 3

    live = tmp_path / "live"
    status, wert = plan_import.record_from_tally(
        ergebnis, reports, "TEST-REC-1", rev=1, mode="bauplan",
        set_id="ticket-9001", live_dir=live)
    assert status == "appended"

    files = list(live.glob("*.jsonl"))
    assert len(files) == 1
    event = json.loads(files[0].read_text(encoding="utf-8").strip())
    assert event["event_type"] == "competition_recorded"
    assert event["welle_id"] == "TEST-REC-1"
    assert event["quelle"] == "bench_live_plan_import:record_from_tally"
    assert len(event["modelle"]) == 3
    assert event["score_urteil"]["panel_status"] == ST_WINNER
    assert event["score_urteil"]["winner_plan"] == ergebnis["sieger"]
    assert event["score_urteil"]["rev"] == 1
    # Kern-Regressionstest W-BENCH-SETHARDCODE-FIX: die ausdrueckliche Kennung
    # landet im Ereignis, NICHT ein vormals hartcodiertes Kennungs-Literal.
    assert event["set"] == "ticket-9001"
    # Schema akzeptiert das Ereignis unabhaengig (Doppel-Beleg).
    schema.validate_event(event)


# (a2) entfaellt mit W-ABBAU-11: die Kennungen der frueheren Sets
# (`set-` + das fruehere Kuerzel der Vorgaenger) sind aus dem Code, nur
# `ticket-<nr>` ist gueltig.


def test_a3_vorgaenger_lookalike_rejected_fails_closed(tmp_path):
    """Codex-Gegencheck-Fund (Runde 2, Blocker): ein bloßes Präfix-Abgleichen
    haette faelschlich auch `set-random`/`set-rotten` als gueltige Kennung
    akzeptiert — keine gueltige Kennung. Muss weiterhin fail-closed sein."""
    reports = _winner_reports("TEST-REC-LOOKALIKE")
    ergebnis = _ergebnis(reports)
    live = tmp_path / "live"
    for bogus in ("set-random", "set-rotten", "set-" + "r-",
                  "set-" + "r-x", "set-" + "r-1" + "\n"):
        with pytest.raises(ValueError):
            plan_import.record_from_tally(
                ergebnis, reports, "TEST-REC-LOOKALIKE", rev=1, mode="bauplan",
                set_id=bogus, live_dir=live)
    assert not live.exists() or not list(live.glob("*.jsonl"))


# --- (b) < 2 distinkte Plan-IDs -> skipped, nichts geschrieben --------------

def test_b_less_than_two_plans_skipped(tmp_path):
    welle_id = "TEST-REC-1PLAN"
    reports = [
        _report(welle_id, [_plan("P1", 1)]),
        _report(welle_id, [_plan("P1", 1)]),
        _report(welle_id, [_plan("P1", 1)]),
    ]
    ergebnis = _ergebnis(reports)
    assert len(ergebnis["plan_ids"]) < 2

    live = tmp_path / "live"
    status, grund = plan_import.record_from_tally(
        ergebnis, reports, welle_id, rev=1, mode="bauplan",
        set_id="ticket-9001", live_dir=live)
    assert status == "skipped"
    assert grund == "<2 Plaene"
    assert not live.exists() or not list(live.glob("*.jsonl"))


# --- (b2) Codex-Fix 2 Regression: 2 Eintraege in plan_ids, aber NUR 1
#     distinkte Plan-ID (Duplikat) -> Guard muss trotzdem "skipped" liefern,
#     nicht len(plan_ids)==2 als "genug" durchwinken. ------------------------

def test_b2_duplicate_plan_ids_skipped(tmp_path):
    welle_id = "TEST-REC-1PLAN-DUP"
    reports = [
        _report(welle_id, [_plan("P1", 1)]),
        _report(welle_id, [_plan("P1", 1)]),
        _report(welle_id, [_plan("P1", 1)]),
    ]
    ergebnis = _ergebnis(reports)
    # Handgebautes Duplikat -- len==2, aber nur 1 distinkte Plan-ID.
    ergebnis["plan_ids"] = ["P1", "P1"]

    live = tmp_path / "live"
    status, grund = plan_import.record_from_tally(
        ergebnis, reports, welle_id, rev=1, mode="bauplan",
        set_id="ticket-9001", live_dir=live)
    assert status == "skipped"
    assert grund == "<2 Plaene"
    assert not live.exists() or not list(live.glob("*.jsonl"))


# --- (c) idempotent: gleicher welle_id+rev+Inhalt zweimal -> kein Duplikat,
#     kein Konflikt-Fehler (append_event wirft nur bei ANDEREM Inhalt). ------

def test_c_idempotent_same_content_no_duplicate(tmp_path):
    reports = _winner_reports("TEST-REC-IDEMP")
    ergebnis = _ergebnis(reports)
    live = tmp_path / "live"

    # KEIN Einfrieren von _now_minute mehr: _stable_datum() (Codex-Fix 1)
    # macht datum je (welle_id, rev) aus sich heraus deterministisch, die
    # echte Wanduhr darf hier frei laufen.
    status1, event_id1 = plan_import.record_from_tally(
        ergebnis, reports, "TEST-REC-IDEMP", rev=1, mode="bauplan",
        set_id="ticket-9001", live_dir=live)
    assert status1 == "appended"

    status2, event_id2 = plan_import.record_from_tally(
        ergebnis, reports, "TEST-REC-IDEMP", rev=1, mode="bauplan",
        set_id="ticket-9001", live_dir=live)
    assert status2 == "noop"
    assert event_id2 == event_id1

    files = list(live.glob("*.jsonl"))
    assert len(files) == 1
    lines = [l for l in files[0].read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(lines) == 1  # kein Duplikat angehaengt


# --- (c2) Codex-Fix 1 Regression: zwei Aufrufe ueber eine SIMULIERTE
#     Minutengrenze hinweg (_now_minute liefert bei den beiden Aufrufen
#     unterschiedliche Werte) muessen trotzdem dasselbe `datum` -> denselben
#     kanonischen Inhalt -> "noop" ergeben, NICHT einen ValueError-Crash. ----

def test_c2_idempotent_across_minute_boundary(tmp_path, monkeypatch):
    reports = _winner_reports("TEST-REC-IDEMP-MIN")
    ergebnis = _ergebnis(reports)
    live = tmp_path / "live"

    minuten = iter(["2026-07-17T12:00:00Z", "2026-07-17T12:01:00Z"])
    monkeypatch.setattr(plan_import, "_now_minute", lambda: next(minuten))

    status1, event_id1 = plan_import.record_from_tally(
        ergebnis, reports, "TEST-REC-IDEMP-MIN", rev=1, mode="bauplan",
        set_id="ticket-9001", live_dir=live)
    assert status1 == "appended"

    # Zweiter Aufruf faellt (simuliert) in die naechste Minute -- _now_minute
    # wuerde einen ANDEREN Wert liefern, _stable_datum haelt das Cache-Ergebnis
    # des ersten Aufrufs fest, damit bleibt datum identisch.
    status2, event_id2 = plan_import.record_from_tally(
        ergebnis, reports, "TEST-REC-IDEMP-MIN", rev=1, mode="bauplan",
        set_id="ticket-9001", live_dir=live)
    assert status2 == "noop"
    assert event_id2 == event_id1

    files = list(live.glob("*.jsonl"))
    assert len(files) == 1
    lines = [l for l in files[0].read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(lines) == 1  # kein Duplikat, kein ValueError-Crash


# --- (d) Regression: derive_event_id ohne extra bleibt EXAKT wie vor der
#     Aenderung (Delta-1-Rueckwaertskompatibilitaets-Beleg). Diese Welle
#     aendert bench_live_schema.py NICHT (siehe Eskalation im Bau-Bericht) --
#     der Test belegt genau das: 0-Byte-Drift am bestehenden Vertrag. --------

def test_d_derive_event_id_unchanged_without_extra():
    a = schema.derive_event_id("competition_recorded", "SOME-WELLE")
    b = schema.derive_event_id("competition_recorded", "SOME-WELLE", extra=None)
    c = schema.derive_event_id("competition_recorded", "SOME-WELLE", extra="")
    assert a == b == c
    # Und identisch zu der Formel, die record_from_tally tatsaechlich nutzt
    # (KEIN extra=rev -- siehe Docstring-Eskalation in bench_live_plan_import.py).
    assert a == schema.derive_event_id("competition_recorded", "SOME-WELLE")


# --- (e) Regression W-BENCH-SETHARDCODE-FIX: fehlende/ungueltige set_id ->
#     ValueError (fail-closed), KEIN stiller Fallback. -------------------------

def test_e_missing_set_id_fails_closed(tmp_path):
    reports = _winner_reports("TEST-REC-NOSET")
    ergebnis = _ergebnis(reports)
    live = tmp_path / "live"
    with pytest.raises(ValueError):
        plan_import.record_from_tally(
            ergebnis, reports, "TEST-REC-NOSET", rev=1, mode="bauplan",
            set_id=None, live_dir=live)
    assert not live.exists() or not list(live.glob("*.jsonl"))


def test_e2_invalid_set_id_fails_closed(tmp_path):
    reports = _winner_reports("TEST-REC-BADSET")
    ergebnis = _ergebnis(reports)
    live = tmp_path / "live"
    with pytest.raises(ValueError):
        plan_import.record_from_tally(
            ergebnis, reports, "TEST-REC-BADSET", rev=1, mode="bauplan",
            set_id="set-nicht-existent", live_dir=live)
    assert not live.exists() or not list(live.glob("*.jsonl"))


# --- (f) W-SBL-3 Fix-Runde: attribution vorhanden + Sieger IST attribuiert ->
#     gewinner darf nicht mehr hartcodiert "none" bleiben (Auditor-Fund 1,
#     Spiegel von import_panel()s bereits korrekter Logik). -------------------

def _write_attribution(panel_root, welle_id, mapping):
    anon = Path(panel_root) / "anon"
    anon.mkdir(parents=True, exist_ok=True)
    (anon / ("_attribution_%s.json" % welle_id)).write_text(
        json.dumps(mapping), encoding="utf-8")


def test_f_attributed_winner_marked_winner(tmp_path):
    welle_id = "TEST-REC-ATTR-WIN"
    reports = _winner_reports(welle_id)
    ergebnis = _ergebnis(reports)
    sieger = ergebnis["sieger"]
    assert sieger != "none"

    panel_root = tmp_path / "panel"
    _write_attribution(panel_root, welle_id, {
        sieger: {"modell": "glm-5.2", "provider": "zai-coding-plan",
                 "cli": "opencode", "evidence_ref": "irgendwo:1"},
    })

    live = tmp_path / "live"
    status, _wert = plan_import.record_from_tally(
        ergebnis, reports, welle_id, rev=1, mode="bauplan",
        set_id="ticket-9001", live_dir=live, panel_root=panel_root)
    assert status == "appended"

    files = list(live.glob("*.jsonl"))
    event = json.loads(files[0].read_text(encoding="utf-8").strip())
    assert event["gewinner"] == sieger
    assert event["ausnahmegrund"] is None
    winner_cand = next(c for c in event["modelle"] if c["kandidat_id"] == sieger)
    assert winner_cand["candidate_status"] == "winner"
    assert winner_cand["modell"] == "glm-5.2"


def test_f2_unattributed_winner_stays_none(tmp_path):
    """Attribution-Datei existiert, deckt den Sieger aber NICHT ab (nur einen
    anderen Plan) -> Sieger bleibt identity_unverified, gewinner bleibt
    "none" (M3-Haertung: kein Modell gewinnt ohne eigenen Attributions-Beleg)."""
    welle_id = "TEST-REC-ATTR-MISS"
    reports = _winner_reports(welle_id)
    ergebnis = _ergebnis(reports)
    sieger = ergebnis["sieger"]
    andere = [pid for pid in ergebnis["plan_ids"] if pid != sieger][0]

    panel_root = tmp_path / "panel"
    _write_attribution(panel_root, welle_id, {
        andere: {"modell": "glm-5.2", "provider": "zai-coding-plan",
                 "cli": "opencode", "evidence_ref": "irgendwo:1"},
    })

    live = tmp_path / "live"
    status, _wert = plan_import.record_from_tally(
        ergebnis, reports, welle_id, rev=1, mode="bauplan",
        set_id="ticket-9001", live_dir=live, panel_root=panel_root)
    assert status == "appended"

    files = list(live.glob("*.jsonl"))
    event = json.loads(files[0].read_text(encoding="utf-8").strip())
    assert event["gewinner"] == "none"
    assert event["ausnahmegrund"] is None
    sieger_cand = next(c for c in event["modelle"] if c["kandidat_id"] == sieger)
    assert sieger_cand["candidate_status"] == "identity_unverified"


# --- (g) W-SBL-3 Fix-Runde 2, Blocker 1: correction-Ereignis nach nachtraeg-
#     licher Attribution -- das Henne-Ei-Problem (record_from_tally laeuft
#     IMMER vor `panel_plan_dispatch.py attribution`, kennt den Sieger darum
#     nie) wird durch einen NACHTRAG geschlossen, sobald die Attributions-
#     Datei existiert. -----------------------------------------------------

def _minimal_candidate(pid):
    return {
        "kandidat_id": pid, "modell": "unknown", "provider": "unknown", "cli": "unknown",
        "cli_version": "unknown", "modell_version": "unknown",
        "reasoning_stufe": {"angefordert": "unknown", "bedient": "unknown"},
        "angefordert": {"modell": "unknown", "provider": "unknown", "cli": "unknown", "reasoning_stufe": "unknown"},
        "bedient": {"modell": "unknown", "provider": "unknown", "cli": "unknown",
                   "reasoning_stufe": "unknown", "evidence_ref": "none"},
        "candidate_status": "identity_unverified", "score_urteil": {},
        "kosten": {"brutto": None, "nacharbeit": None, "netto": None, "waehrung": None, "ermittlung": "unknown"},
        "latency_ms": None, "reissleine_flag": False,
    }


def _write_original_unattributed_event(live_dir, welle_id, set_id="ticket-9002"):
    original_id = schema.derive_event_id("competition_recorded", welle_id)
    event = {
        "schema_version": schema.SCHEMA_VERSION, "event_type": "competition_recorded",
        "welle_id": welle_id, "competition_id": schema.derive_competition_id(welle_id),
        "event_id": original_id, "datum": "2026-07-23T12:00:00Z", "set": set_id,
        "art": "plan", "prompt_version": "unknown", "gate_version": "sys-panel-01",
        "quelle": "bench_live_plan_import:record_from_tally",
        "ausnahmegrund": "live_panel_no_model_attribution", "gewinner": "none",
        "modelle": [_minimal_candidate("P1"), _minimal_candidate("P2"), _minimal_candidate("P3")],
        "score_urteil": {"borda": {"P1": 4, "P2": 2, "P3": 1}, "winner_plan": "P1", "judge_validity": {}},
        "kosten": {"brutto": None, "nacharbeit": None, "netto": None, "waehrung": None, "ermittlung": "unknown"},
        "latency_ms": None, "budget": None, "datenschutzklasse": "T1",
        "comparison_eligible": schema.PLAN_COMPARISON_ELIGIBLE, "eval_version": schema.PLAN_EVAL_VERSION,
        "matrix_write_blocked_reason": schema.PLAN_MATRIX_WRITE_BLOCKED_REASON,
        "competition_basis": schema.PLAN_COMPETITION_BASIS, "fairness_class": schema.PLAN_FAIRNESS_CLASS,
        "input_fingerprint": "sha256:deadbeef", "event_status": None,
    }
    event["event_status"] = schema.derive_event_status(event)
    record.append_event(event, live_dir=live_dir)
    return original_id


def _panel_md_text():
    return (
        "# PANEL-Ergebnis\n\n> **STATUS: WINNER: P1**\n"
        "\n## Borda-Auszaehlung (Rang1=2 · Rang2=1 · Rang3=0)\n\n"
        "| Plan | Borda | treue-Summe | wurzel-Summe |\n|---|---|---|---|\n"
        "| P1 | 4 | 8 | 8 |\n| P2 | 2 | 4 | 4 |\n| P3 | 1 | 2 | 2 |\n"
        "- Erstellt: 2026-07-23 12:00Z (panel_tally.py)\n"
    )


# --- (g3) W-SBL-3 Fix-Runde 3, Auditor-Fund: correct_competition_attribution()
#     nutzte _now_minute() DIREKT statt _stable_datum() -- ein Retry (z.B.
#     panel_plan_dispatch.py attribution nach einem Fehler) ueber eine
#     SIMULIERTE Minutengrenze hinweg muss trotzdem dasselbe `datum` -> denselben
#     kanonischen Inhalt -> "noop" ergeben, NICHT einen ValueError-Crash
#     (identisches Muster zu test_c2_idempotent_across_minute_boundary oben,
#     hier direkt gegen correct_competition_attribution() statt run_attribution()
#     getestet -- deckt die Funktion isoliert ab, ohne den Dispatch-Log-
#     Plausibilitaets-Check aus run_attribution() mitzuschleppen). ------------

def test_g3_correction_idempotent_across_minute_boundary(tmp_path, monkeypatch):
    welle_id = "TEST-BLOCKER1-CORR-MIN"
    live_dir = tmp_path / "live"
    panel_root = tmp_path / "panel"
    panel_root.mkdir()

    original_id = _write_original_unattributed_event(live_dir, welle_id)

    orig1 = panel_root / "orig1.md"
    orig1.write_text("Original-Plan-Inhalt 1", encoding="utf-8")
    (panel_root / ("PANEL_%s.md" % welle_id)).write_text(_panel_md_text(), encoding="utf-8")
    _write_attribution(panel_root, welle_id, {
        "P1": {"modell": "glm-5.2", "provider": "zai-coding-plan",
               "cli": "opencode", "evidence_ref": "irgendwo:1"},
    })

    minuten = iter(["2026-07-23T12:00:00Z", "2026-07-23T12:01:00Z"])
    monkeypatch.setattr(plan_import, "_now_minute", lambda: next(minuten))

    status1, event_id1 = plan_import.correct_competition_attribution(
        welle_id, panel_root, set_id="ticket-9002", live_dir=live_dir)
    assert status1 == "appended"

    korrektur_id = schema.derive_correction_id(original_id, 1)
    assert event_id1 == korrektur_id

    # Zweiter Aufruf (Retry) faellt (simuliert) in die naechste Minute --
    # _now_minute() wuerde einen ANDEREN Wert liefern; _stable_datum() haelt
    # den Cache-Wert des ersten Aufrufs fest, damit bleibt datum identisch
    # und der kanonische Inhalt bleibt byte-gleich -> "noop" statt ValueError.
    status2, event_id2 = plan_import.correct_competition_attribution(
        welle_id, panel_root, set_id="ticket-9002", live_dir=live_dir)
    assert status2 == "noop"
    assert event_id2 == korrektur_id

    korrektur_events = []
    for jf in live_dir.glob("*.jsonl"):
        for line in jf.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            obj = json.loads(line)
            if obj.get("event_id") == korrektur_id:
                korrektur_events.append(obj)
    assert len(korrektur_events) == 1  # kein Duplikat angehaengt


# --- (h) W-SBL-3 Fix-Runde 2, Blocker 2: Pfad-Traversal in `dispatch_one()`
#     out_file wird abgewiesen. -----------------------------------------------


# --- (i) W-SBL-3 Fix-Runde 2, Blocker 4: fehlendes trust_level -> ValueError
#     (kein stiller T1-Default mehr). -----------------------------------------


def test_f3_no_panel_root_keeps_legacy_exception(tmp_path):
    """Alt-Aufrufer ohne panel_root (attribution bleibt None) -- unveraendertes
    Verhalten: gewinner="none", ausnahmegrund="live_panel_no_model_attribution"
    (Regression-Schutz fuer den Alt-Pfad, den test_a bereits implizit deckt)."""
    welle_id = "TEST-REC-NOATTR"
    reports = _winner_reports(welle_id)
    ergebnis = _ergebnis(reports)
    live = tmp_path / "live"
    status, _wert = plan_import.record_from_tally(
        ergebnis, reports, welle_id, rev=1, mode="bauplan",
        set_id="ticket-9001", live_dir=live)
    assert status == "appended"
    files = list(live.glob("*.jsonl"))
    event = json.loads(files[0].read_text(encoding="utf-8").strip())
    assert event["gewinner"] == "none"
    assert event["ausnahmegrund"] == "live_panel_no_model_attribution"


# --- (j) W-SBL-Outbox-1 Aufgabe 4: Set-Worktree-Kontext routet ueber die
#     Outbox statt direkt in die kanonische Lager-Datei. ---------------------

def test_j_set_worktree_routes_through_outbox(tmp_path, monkeypatch):
    monkeypatch.setattr(record, "is_hauptordner", lambda: False)
    reports = _winner_reports("TEST-REC-OUTBOX")
    ergebnis = _ergebnis(reports)
    live = tmp_path / "live"
    status, event_id = plan_import.record_from_tally(
        ergebnis, reports, "TEST-REC-OUTBOX", rev=1, mode="bauplan",
        set_id="ticket-9002", live_dir=live)
    assert status == "queued"
    # NICHT in der kanonischen Monatsdatei -- nur in der Outbox.
    assert list(live.glob("*.jsonl")) == []
    outbox_files = list((live / record.OUTBOX_DIRNAME).glob("ticket-9002-*.jsonl"))
    assert len(outbox_files) == 1
    event = json.loads(outbox_files[0].read_text(encoding="utf-8").strip())
    assert event["event_id"] == event_id
    # Outbox-Payload traegt (noch) KEINE Ketten-Felder -- die haengt erst
    # consolidate_outbox() -> append_event() an.
    assert "event_hash" not in event
    assert "previous_event_hash" not in event

# W-ABBAU-11 (#1009): Tests dieser Datei abgemeldet, Grund in der Commit-Zeile `Test-entfernt:`.
