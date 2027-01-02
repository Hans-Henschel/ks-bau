"""test_bench_live.py — hermetische Fixtures fuer den Live-Rekorder (W-SBL-1).

Faelle 1-18 nach BAUPLAN_SYS-BENCH-LIVE-01 Ebene B; Faelle 19-27 sind die
Haertungs-Negativtests aus dem Codex-Post-Gegencheck (Fremd-UUID, Dedup ueber
zwei Monatsdateien, incomplete-Lebenszyklus, Nicht-UTC, bool-Kosten, unbelegter
Gewinner, disqualifizierter Gewinner, partielle Attribution, correction-Vertrag).
Alle Schreib-Faelle laufen gegen ein Temp-Verzeichnis (tmp_path) — NIE ins echte
Lager bench_data/live der Beleg-Ablage.
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import bench_live_schema as schema  # noqa: E402
import bench_live_record as record  # noqa: E402
import bench_live_plan_import as plan_import  # noqa: E402

_UNSET = object()


def _cand(cid, status="not_selected", provider="openai", **over):
    c = {
        "kandidat_id": cid,
        "modell": "m-" + cid,
        "provider": provider,
        "cli": "cli-" + cid,
        "cli_version": "1.0",
        "modell_version": "1.0",
        "reasoning_stufe": {"angefordert": "high", "bedient": "high"},
        "angefordert": {
            "modell": "m-" + cid,
            "provider": provider,
            "cli": "cli-" + cid,
            "reasoning_stufe": "high",
        },
        "bedient": {
            "modell": "m-" + cid,
            "provider": provider,
            "cli": "cli-" + cid,
            "reasoning_stufe": "high",
            "evidence_ref": "log:" + cid,
        },
        "candidate_status": status,
        "score_urteil": {"q": 1},
        "kosten": {
            "brutto": 2.0,
            "nacharbeit": 0.0,
            "netto": 2.0,
            "waehrung": "USD",
            "ermittlung": "measured",
        },
        "latency_ms": 1000,
        "reissleine_flag": False,
    }
    c.update(over)
    return c


def _default_candidates():
    return [
        _cand("A", status="winner", provider="openai"),
        _cand("B", status="not_selected", provider="anthropic"),
        _cand("C", status="not_selected", provider="google"),
    ]


def _base_event(art="bau", event_type="competition_recorded",
                candidates=None, gewinner=_UNSET, welle="TEST-01", **over):
    if candidates is None:
        candidates = _default_candidates()
    if gewinner is _UNSET:
        gewinner = "A"
    ev = {
        "schema_version": schema.SCHEMA_VERSION,
        "event_type": event_type,
        "welle_id": welle,
        "competition_id": schema.derive_competition_id(welle),
        "event_id": schema.derive_event_id(event_type, welle),
        "datum": "2026-07-15T10:00:00Z",
        "set": "ticket-9003",
        "art": art,
        "prompt_version": "v1",
        "gate_version": "gate-1",
        "quelle": "test",
        "modelle": candidates,
        "gewinner": gewinner,
        "ausnahmegrund": None,
        "score_urteil": {"x": 1},
        "kosten": {
            "brutto": 4.0,
            "nacharbeit": 0.0,
            "netto": 4.0,
            "waehrung": "USD",
            "ermittlung": "measured",
        },
        "latency_ms": 2000,
        "budget": 10.0,
        "datenschutzklasse": "T1",
        "comparison_eligible": True,
        "eval_version": None,
        "competition_basis": "model_parallel",
        "fairness_class": "model_comparable",
        "input_fingerprint": "sha256:abc",
    }
    ev.update(over)
    if "event_status" not in over:
        st = schema.derive_event_status(ev)
        ev["event_status"] = st if st is not None else "recorded"
    return ev


def _correction_event(supersedes, korrektur_index=1, target="competition_recorded",
                      welle="TEST-01", candidates=None, gewinner=_UNSET, **over):
    """Baut ein korrekt geformtes correction-Ereignis mit deterministischer ID."""
    if target == "single_run_recorded":
        candidates = candidates if candidates is not None else [_cand("A", status="success")]
        gewinner = None
        art = over.pop("art", "einzellauf")
    else:
        candidates = candidates if candidates is not None else _default_candidates()
        if gewinner is _UNSET:
            gewinner = "A"
        art = over.pop("art", "bau")
    ev = _base_event(art=art, event_type="correction", candidates=candidates,
                     gewinner=gewinner, welle=welle, **over)
    ev["supersedes_event_id"] = supersedes
    ev["korrektur_index"] = korrektur_index
    ev["correction_target_type"] = target
    ev["event_id"] = schema.derive_correction_id(supersedes, korrektur_index)
    ev["event_status"] = schema.derive_event_status(ev)
    return ev


# ---------------------------------------------------------------------------
# 1 competition_recorded mit <2 Kandidaten -> Abweisung
def test_01_competition_lt2_candidates_rejected():
    ev = _base_event(candidates=[_cand("A", status="winner")], gewinner="A")
    with pytest.raises(ValueError):
        schema.validate_event(ev)


# 2 2 Kandidaten mit ausnahmegrund="quota" -> gueltig
def test_02_two_candidates_with_ausnahmegrund_valid():
    cands = [_cand("A", status="winner", provider="openai"),
             _cand("B", status="not_selected", provider="anthropic")]
    ev = _base_event(candidates=cands, gewinner="A", ausnahmegrund="quota")
    assert schema.validate_event(ev) is None


# 3 3 Kandidaten desselben Providers ohne Diversitaets-Ausnahmegrund -> Abweisung
def test_03_three_same_provider_no_ausnahme_rejected():
    cands = [_cand("A", status="winner", provider="openai"),
             _cand("B", status="not_selected", provider="openai"),
             _cand("C", status="not_selected", provider="openai")]
    ev = _base_event(candidates=cands, gewinner="A", ausnahmegrund=None)
    with pytest.raises(ValueError):
        schema.validate_event(ev)


# 4 Einzellauf -> single_run_recorded, event_status=single_run_not_competition
def test_04_single_run_recorded():
    ev = _base_event(
        event_type="single_run_recorded",
        candidates=[_cand("A", status="success")],
        gewinner=None,
        art="einzellauf",
    )
    assert schema.validate_event(ev) is None
    assert ev["event_status"] == "single_run_not_competition"


# 5 Fehlende Pflichtfelder -> Abweisung
def test_05_missing_mandatory_field_rejected():
    ev = _base_event()
    del ev["budget"]
    with pytest.raises(ValueError):
        schema.validate_event(ev)


# 6 angefordert != bedient -> served_mismatch, kann nicht gewinnen
def test_06_served_mismatch_cannot_win():
    bmm = _cand("B", status="served_mismatch", provider="anthropic")
    bmm["bedient"]["modell"] = "other-model"  # bedient != angefordert
    cands = [_cand("A", status="winner", provider="openai"),
             bmm,
             _cand("C", status="not_selected", provider="google")]
    ev_ok = _base_event(candidates=cands, gewinner="A")
    assert schema.validate_event(ev_ok) is None
    ev_bad = _base_event(candidates=cands, gewinner="B")  # mismatch als Gewinner
    with pytest.raises(ValueError):
        schema.validate_event(ev_bad)


# 7 gewinner=none (kein Kandidat geeignet) -> gueltig, event_status=no_winner
def test_07_gewinner_none_no_winner():
    cands = [_cand("A", status="success", provider="openai"),
             _cand("B", status="success", provider="anthropic"),
             _cand("C", status="success", provider="google")]
    ev = _base_event(candidates=cands, gewinner="none")
    assert schema.validate_event(ev) is None
    assert ev["event_status"] == "no_winner"


# 8 Plan-Event -> eval_version=null + comparison_eligible=false + matrix-reason
def test_08_plan_event_constants():
    ev = _base_event(
        art="plan",
        comparison_eligible=False,
        eval_version=None,
        matrix_write_blocked_reason="P_CALIBRATION_PENDING",
        competition_basis="panel_lenses",
        fairness_class="non_model_comparable",
    )
    assert schema.validate_event(ev) is None
    assert ev["eval_version"] is None and ev["comparison_eligible"] is False
    ev_bad = dict(ev)
    ev_bad["comparison_eligible"] = True
    with pytest.raises(ValueError):
        schema.validate_event(ev_bad)


# 9 datenschutzklasse T2 -> Abweisung ; T3 -> Abweisung
def test_09_datenschutz_t2_t3_rejected():
    for dk in ("T2", "T3"):
        ev = _base_event(datenschutzklasse=dk)
        with pytest.raises(ValueError):
            schema.validate_event(ev)


# 10 2. Import identischer event_id+Inhalt -> No-op
def test_10_idempotent_reimport_noop(tmp_path):
    ev = _base_event()
    r1 = record.append_event(ev, live_dir=tmp_path)
    r2 = record.append_event(ev, live_dir=tmp_path)
    assert r1.status == "appended"
    assert r2.status == "noop"
    lines = sum(
        len(f.read_text(encoding="utf-8").strip().splitlines())
        for f in tmp_path.glob("*.jsonl")
    )
    assert lines == 1


# 11 Gleiche event_id + anderer Inhalt -> Fehler
def test_11_same_id_different_content_error(tmp_path):
    ev = _base_event()
    record.append_event(ev, live_dir=tmp_path)
    ev2 = _base_event(quelle="changed")  # gleiche id (type+welle), anderer Inhalt
    with pytest.raises(ValueError):
        record.append_event(ev2, live_dir=tmp_path)


# 12 correction mit gueltigem supersedes_event_id -> neues Ereignis, altes bleibt
def test_12_correction_valid_supersedes(tmp_path):
    base = _base_event()
    record.append_event(base, live_dir=tmp_path)
    corr = _correction_event(base["event_id"])
    assert corr["event_status"] == "recorded"
    res = record.append_event(corr, live_dir=tmp_path)
    assert res.status == "appended"
    lines = sum(
        len(f.read_text(encoding="utf-8").strip().splitlines())
        for f in tmp_path.glob("*.jsonl")
    )
    assert lines == 2


# 13 correction mit fehlendem/unbekanntem supersedes_event_id -> Abweisung
def test_13_correction_missing_or_unknown_supersedes_rejected(tmp_path):
    corr = _correction_event("nicht-existent-id")
    corr_missing = dict(corr)
    del corr_missing["supersedes_event_id"]
    with pytest.raises(ValueError):  # fehlend -> validate raise
        schema.validate_event(corr_missing)
    assert schema.validate_event(corr) is None  # Form ok
    with pytest.raises(ValueError):  # unbekannt -> Schreiber raise
        record.append_event(corr, live_dir=tmp_path)


# 14 Je CANDIDATE_STATUS-Wert: Ereignis gespeichert, Kandidat kann nicht gewinnen
@pytest.mark.parametrize("st", [
    "timeout", "abbruch", "invalid_output", "gate_red", "audit_red",
    "provider_unavailable", "quota_exceeded", "budget_aborted",
    "empty_output", "identity_unverified",
])
def test_14_candidate_status_stored_cannot_win(tmp_path, st):
    bad = _cand("B", status=st, provider="anthropic")
    if st == "identity_unverified":
        bad.update(modell="unknown", provider="unknown", cli="unknown")
        bad["angefordert"].update(modell="unknown", provider="unknown", cli="unknown")
        bad["bedient"].update(modell="unknown", provider="unknown", cli="unknown")
    cands = [_cand("A", status="winner", provider="openai"),
             bad,
             _cand("C", status="not_selected", provider="google")]
    ev = _base_event(candidates=cands, gewinner="A")
    assert schema.validate_event(ev) is None
    assert ev["gewinner"] == "A"
    assert bad["candidate_status"] == st
    res = record.append_event(ev, live_dir=tmp_path)
    assert res.status == "appended"


# 15 Je EVENT_STATUS-Aggregation -> korrekte Ableitung
def test_15_event_status_aggregation():
    assert schema.derive_event_status(_base_event()) == "recorded"

    cands = [_cand("A", status="success", provider="openai"),
             _cand("B", status="success", provider="anthropic"),
             _cand("C", status="success", provider="google")]
    ev_nw = _base_event(candidates=cands, gewinner="none")
    assert schema.derive_event_status(ev_nw) == "no_winner"

    ev_sr = _base_event(
        event_type="single_run_recorded",
        candidates=[_cand("A", status="success")],
        gewinner=None,
        art="einzellauf",
    )
    assert schema.derive_event_status(ev_sr) == "single_run_not_competition"

    broken = _cand("A", status="winner")
    del broken["kosten"]
    ev_inc = _base_event(
        candidates=[broken, _cand("B", status="not_selected", provider="anthropic")],
        gewinner="A",
        event_status="recorded",
    )
    assert schema.derive_event_status(ev_inc) == "incomplete"


# 16 reissleine_flag=true -> gespeichert, Bool-Typ geprueft
def test_16_reissleine_flag_bool(tmp_path):
    c = _cand("A", status="winner")
    c["reissleine_flag"] = True
    cands = [c, _cand("B", status="not_selected", provider="anthropic"),
             _cand("C", status="not_selected", provider="google")]
    ev = _base_event(candidates=cands, gewinner="A")
    assert schema.validate_event(ev) is None
    assert record.append_event(ev, live_dir=tmp_path).status == "appended"

    c2 = _cand("A", status="winner")
    c2["reissleine_flag"] = "yes"  # kein Bool
    cands2 = [c2, _cand("B", status="not_selected", provider="anthropic"),
              _cand("C", status="not_selected", provider="google")]
    ev2 = _base_event(candidates=cands2, gewinner="A")
    with pytest.raises(ValueError):
        schema.validate_event(ev2)


def _write_panel(panel_dir, welle, omit=None, attribution=None):
    omit = omit or set()
    anon = panel_dir / "anon"
    anon.mkdir(parents=True, exist_ok=True)
    files = {
        "panel_md": panel_dir / ("PANEL_%s.md" % welle),
        "mapping": anon / ("_mapping_%s.json" % welle),
        "anon_P1": anon / "P1.md",
        "anon_P2": anon / "P2.md",
        "anon_P3": anon / "P3.md",
        "judge_J1": panel_dir / "JUDGE_J1.json",
        "judge_J2": panel_dir / "JUDGE_J2.json",
        "judge_J3": panel_dir / "JUDGE_J3.json",
    }
    panel_md = (
        "# PANEL %s\n\n> STATUS: WINNER: P1\n\n"
        "- Erstellt: 2026-07-14 11:58Z\n\n"
        "## Borda-Auszaehlung (Rang1=2)\n\n"
        "| Plan | Borda |\n|---|---|\n"
        "| P1 | 6 |\n| P2 | 2 |\n| P3 | 1 |\n\n"
        "## Ende\n" % welle
    )
    mapping = {"welle_id": welle, "mapping": {"P1": "x/P2.md", "P2": "x/P3.md", "P3": "x/P1.md"}, "ungueltig": []}

    def _judge(rank_p1):
        return {
            "welle_id": welle,
            "mode": "konzept",
            "plans": [
                {"plan_id": "P1", "valid": True,
                 "scores": {"treue": 5}, "rank": rank_p1},
                {"plan_id": "P2", "valid": True,
                 "scores": {"treue": 5}, "rank": 3},
                {"plan_id": "P3", "valid": True,
                 "scores": {"treue": 5}, "rank": 2},
            ],
        }

    content = {
        "panel_md": panel_md,
        "mapping": json.dumps(mapping),
        "anon_P1": "Plan P1 text",
        "anon_P2": "Plan P2 text",
        "anon_P3": "Plan P3 text",
        "judge_J1": json.dumps(_judge(1)),
        "judge_J2": json.dumps(_judge(1)),
        "judge_J3": json.dumps(_judge(1)),
    }
    for key, path in files.items():
        if key in omit:
            continue
        path.write_text(content[key], encoding="utf-8")
    if attribution is not None:
        (anon / ("_attribution_%s.json" % welle)).write_text(
            json.dumps(attribution), encoding="utf-8"
        )
    return panel_dir


# 17 Import mit fehlender Pflichtquelle -> fail-closed (nichts geschrieben)
def test_17_import_missing_source_fail_closed(tmp_path):
    panel = _write_panel(tmp_path / "panel", "TEST", omit={"judge_J3"})
    live = tmp_path / "live"
    with pytest.raises(FileNotFoundError):
        plan_import.import_panel("TEST", panel_root=panel, live_dir=live, set_id="ticket-9001")
    assert not live.exists() or not list(live.glob("*.jsonl"))


# 18 Import ohne Attributions-Artefakt -> alle identity_unverified + comparison_eligible=false
def test_18_import_no_attribution_identity_unverified(tmp_path):
    panel = _write_panel(tmp_path / "panel", "TEST")
    live = tmp_path / "live"
    res = plan_import.import_panel("TEST", panel_root=panel, live_dir=live, set_id="ticket-9001")
    assert res.status == "appended"
    files = list(live.glob("*.jsonl"))
    assert len(files) == 1
    event = json.loads(files[0].read_text(encoding="utf-8").strip())
    assert event["comparison_eligible"] is False
    assert event["ausnahmegrund"] == "historical_panel_no_attribution"
    assert event["gewinner"] == "none"
    assert event["event_status"] == "no_winner"
    assert len(event["modelle"]) == 3
    for c in event["modelle"]:
        assert c["candidate_status"] == "identity_unverified"
        assert c["modell"] == "unknown" and c["provider"] == "unknown"
    # Idempotenz: zweiter identischer Import = No-op
    res2 = plan_import.import_panel("TEST", panel_root=panel, live_dir=live, set_id="ticket-9001")
    assert res2.status == "noop"
    assert len(list(live.glob("*.jsonl"))) == 1


# --- Haertungs-Negativtests (Codex-Post-Gegencheck) --------------------------

# 19 Fremde (nicht-abgeleitete) event_id -> Abweisung (Blocker 3)
def test_19_foreign_event_id_rejected():
    ev = _base_event()
    ev["event_id"] = "00000000-0000-5000-8000-000000000000"
    with pytest.raises(ValueError):
        schema.validate_event(ev)


# 19b Fremde competition_id -> Abweisung (Blocker 3)
def test_19b_foreign_competition_id_rejected():
    ev = _base_event()
    ev["competition_id"] = schema.derive_competition_id("ANDERE-WELLE")
    with pytest.raises(ValueError):
        schema.validate_event(ev)


# 20 Dedup ueber ZWEI Monatsdateien -> Re-Import findet Alt-Eintrag, No-op
def test_20_dedup_across_two_month_files(tmp_path):
    june = _base_event(welle="W1", datum="2026-06-10T09:00:00Z")
    july = _base_event(welle="W2", datum="2026-07-10T09:00:00Z")
    assert record.append_event(june, live_dir=tmp_path).status == "appended"
    assert record.append_event(july, live_dir=tmp_path).status == "appended"
    names = sorted(p.name for p in tmp_path.glob("*.jsonl"))
    assert names == ["2026-06.jsonl", "2026-07.jsonl"]
    r = record.append_event(june, live_dir=tmp_path)  # Scan ueber beide Monate
    assert r.status == "noop"
    assert "2026-06.jsonl" in r.path


# 21 incomplete-Lebenszyklus als REAL speicherbares Ereignis (Blocker 9)
def test_21_incomplete_lifecycle_saveable(tmp_path):
    cands = [_cand("A", status="not_selected", provider="openai"),
             _cand("B", status="not_selected", provider="anthropic"),
             _cand("C", status="not_selected", provider="google")]
    ev = _base_event(candidates=cands, gewinner="none")
    assert ev["event_status"] == "incomplete"  # geeignet, aber kein Gewinner gekuert
    assert schema.validate_event(ev) is None
    res = record.append_event(ev, live_dir=tmp_path)
    assert res.status == "appended"
    stored = json.loads(next(tmp_path.glob("*.jsonl")).read_text(encoding="utf-8").strip())
    assert stored["event_status"] == "incomplete"


# 22 Nicht-UTC-Zeitstempel -> Abweisung (Blocker 11)
def test_22_non_utc_datum_rejected():
    ev = _base_event(datum="2026-07-15T10:00:00+02:00")
    with pytest.raises(ValueError):
        schema.validate_event(ev)


# 23 bool als Kosten-Zahl -> Abweisung (Blocker 10)
def test_23_bool_cost_rejected():
    ev = _base_event()
    ev["kosten"]["brutto"] = True  # bool ist keine Zahl
    with pytest.raises(ValueError):
        schema.validate_event(ev)


# 23b NaN/Infinity als Kosten -> Abweisung (Blocker 10)
def test_23b_nan_inf_cost_rejected():
    for bad in (float("nan"), float("inf")):
        ev = _base_event()
        ev["kosten"]["brutto"] = bad
        with pytest.raises(ValueError):
            schema.validate_event(ev)


# 24 Gewinner mit unbelegter Identitaet -> Abweisung (Blocker 1)
def test_24_unknown_identity_winner_rejected():
    w = _cand("A", status="winner", provider="unknown")
    w["angefordert"]["provider"] = "unknown"
    w["bedient"]["provider"] = "unknown"
    cands = [w,
             _cand("B", status="not_selected", provider="anthropic"),
             _cand("C", status="not_selected", provider="google")]
    ev = _base_event(candidates=cands, gewinner="A")
    with pytest.raises(ValueError):
        schema.validate_event(ev)


# 25 Disqualifizierter Kandidat als Gewinner (gewinner="B") -> Abweisung (Blocker 1)
@pytest.mark.parametrize("st", [
    "timeout", "abbruch", "invalid_output", "gate_red", "audit_red",
    "provider_unavailable", "quota_exceeded", "budget_aborted",
    "empty_output", "served_mismatch", "identity_unverified",
])
def test_25_disqualified_candidate_cannot_be_winner(st):
    bad = _cand("B", status=st, provider="anthropic")
    cands = [_cand("A", status="not_selected", provider="openai"),
             bad,
             _cand("C", status="not_selected", provider="google")]
    ev = _base_event(candidates=cands, gewinner="B")
    with pytest.raises(ValueError):
        schema.validate_event(ev)


# 26 Partielles Attributions-Artefakt: unattribuierter Kandidat wird NIE pauschal
#    befoerdert, bleibt identity_unverified (Blocker 1)
def test_26_partial_attribution_unattributed_stays_unverified(tmp_path):
    attribution = {
        "P1": {"modell": "gpt-5", "provider": "openai", "cli": "codex",
               "evidence_ref": "log:P1"},
        "P2": {"modell": "claude", "provider": "anthropic", "cli": "claude-code",
               "evidence_ref": "log:P2"},
    }
    panel = _write_panel(tmp_path / "panel", "TEST", attribution=attribution)
    live = tmp_path / "live"
    res = plan_import.import_panel("TEST", panel_root=panel, live_dir=live, set_id="ticket-9001")
    assert res.status == "appended"
    event = json.loads(next(live.glob("*.jsonl")).read_text(encoding="utf-8").strip())
    by = {c["kandidat_id"]: c for c in event["modelle"]}
    assert by["P1"]["candidate_status"] == "winner"
    assert by["P2"]["candidate_status"] == "not_selected"
    assert by["P3"]["candidate_status"] == "identity_unverified"  # NICHT befoerdert
    assert by["P3"]["modell"] == "unknown" and by["P3"]["provider"] == "unknown"
    assert event["gewinner"] == "P1"
    assert event["event_status"] == "recorded"


# 27 correction-Fremdpayload (ungueltiges correction_target_type) -> Abweisung (Blocker 5)
def test_27_correction_foreign_payload_rejected():
    corr = _correction_event("irgendeine-id")
    corr["correction_target_type"] = "not_a_valid_target"
    with pytest.raises(ValueError):
        schema.validate_event(corr)


# 27b correction mit erfundener (nicht-deterministischer) event_id -> Abweisung
def test_27b_correction_foreign_id_rejected():
    corr = _correction_event("irgendeine-id")
    corr["event_id"] = schema.derive_correction_id("irgendeine-id", 999)  # falscher Index
    with pytest.raises(ValueError):
        schema.validate_event(corr)


# 28 Import mit inkonsistentem Manifest (falsche Welle im mapping) -> fail-closed
def test_28_import_wrong_welle_fail_closed(tmp_path):
    panel = _write_panel(tmp_path / "panel", "TEST")
    # mapping traegt Welle "TEST", wir importieren aber "ANDERS"
    (panel / "PANEL_ANDERS.md").write_text(
        (panel / "PANEL_TEST.md").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (panel / "anon" / "_mapping_ANDERS.json").write_text(
        json.dumps({"welle_id": "TEST", "mapping": {"P1": "x", "P2": "y", "P3": "z"}}),
        encoding="utf-8",
    )
    live = tmp_path / "live"
    with pytest.raises(ValueError):
        plan_import.import_panel("ANDERS", panel_root=panel, live_dir=live, set_id="ticket-9001")
    assert not live.exists() or not list(live.glob("*.jsonl"))


# 29 Attribution mit bekannten Modell-Feldern aber evidence_ref="none" ->
#    Kandidat identity_unverified, unbelegter Winner-Plan gewinnt nicht (W-SBL-1)
def test_29_attribution_without_evidence_stays_unverified(tmp_path):
    attribution = {
        # P1 ist laut Panel WINNER-Plan, hat bekannte Modell-Felder, aber KEINEN
        # verifizierbaren Herkunfts-Beleg -> darf nicht als Identitaet zaehlen.
        "P1": {"modell": "gpt-5", "provider": "openai", "cli": "codex",
               "evidence_ref": "none"},
        "P2": {"modell": "claude", "provider": "anthropic", "cli": "claude-code",
               "evidence_ref": "log:P2"},
        "P3": {"modell": "gemini", "provider": "google", "cli": "opencode",
               "evidence_ref": "log:P3"},
    }
    panel = _write_panel(tmp_path / "panel", "TEST", attribution=attribution)
    live = tmp_path / "live"
    res = plan_import.import_panel("TEST", panel_root=panel, live_dir=live, set_id="ticket-9001")
    assert res.status == "appended"
    event = json.loads(next(live.glob("*.jsonl")).read_text(encoding="utf-8").strip())
    by = {c["kandidat_id"]: c for c in event["modelle"]}
    assert by["P1"]["candidate_status"] == "identity_unverified"
    assert by["P1"]["modell"] == "unknown" and by["P1"]["provider"] == "unknown"
    assert by["P1"]["bedient"]["evidence_ref"] == "none"
    # unbelegter Winner-Plan darf NICHT gewinnen
    assert event["gewinner"] == "none"


# 29b Kandidat mit belegten Modell-Feldern aber bedient.evidence_ref="none" als
#     Gewinner -> Schema weist ab (Evidence-Kopplung, Defense-in-depth) (W-SBL-1)
def test_29b_evidence_none_winner_rejected():
    w = _cand("A", status="winner", provider="openai")
    w["bedient"]["evidence_ref"] = "none"  # bekannte Identitaet, aber kein Beleg
    cands = [w,
             _cand("B", status="not_selected", provider="anthropic"),
             _cand("C", status="not_selected", provider="google")]
    ev = _base_event(candidates=cands, gewinner="A")
    with pytest.raises(ValueError):
        schema.validate_event(ev)


# 30 Netto = brutto + nacharbeit (nicht brutto - nacharbeit) (W-SBL-NettoFix-1)
def test_netto_ist_brutto_plus_nacharbeit():
    kosten_ok = {"brutto": 2.0, "nacharbeit": 1.0, "netto": 3.0,
                 "waehrung": "USD", "ermittlung": "gemessen"}
    ev_ok = _base_event(kosten=dict(kosten_ok))
    assert schema.validate_event(ev_ok) is None  # 2 + 1 = 3

    # Alte falsche Formel (2 - 1 = 1) -> Summen-Inkonsistenz
    kosten_bad = dict(kosten_ok, netto=1.0)
    ev_bad = _base_event(kosten=kosten_bad)
    with pytest.raises(ValueError):
        schema.validate_event(ev_bad)



# --- Auftrag 1 (W-SBL-4-Folge): Judge-Belege durchreichen -------------------

# 31 _judge_data liest score_evidence, filtert non-dict/fehlende Felder raus
def test_31_judge_data_reads_evidence():
    judges = {
        "J1": {"welle_id": "TEST", "mode": "konzept", "plans": [
            {"plan_id": "P1", "valid": True, "scores": {"treue": 5}, "rank": 1,
             "score_evidence": {"treue": "Beleg treue", "scope": "Beleg scope"}},
        ]},
        "J2": {"welle_id": "TEST", "mode": "konzept", "plans": [
            # Alt-Report ohne score_evidence -- muss ausgelassen werden, kein Crash.
            {"plan_id": "P1", "valid": True, "scores": {"treue": 4}, "rank": 2},
        ]},
    }
    scores, ranks, evidence = plan_import._judge_data(judges, "P1")
    assert scores == {"J1": {"treue": 5}, "J2": {"treue": 4}}
    assert ranks == {"J1": 1, "J2": 2}
    assert evidence == {"J1": {"treue": "Beleg treue", "scope": "Beleg scope"}}
    assert "J2" not in evidence  # Alt-Report ohne score_evidence -> ausgelassen


# 32 _build_candidate uebernimmt evidence_je_judge NUR wenn nicht leer, zaehlt
#    fehlende/leere Einzel-Kategorien PRO KATEGORIE (nicht den ganzen Judge-
#    Eintrag) in evidence_incomplete_count
def test_32_build_candidate_evidence_incomplete_per_category():
    judges = {
        "J1": {"welle_id": "TEST", "mode": "konzept", "plans": [
            {"plan_id": "P1", "valid": True, "scores": {"treue": 5}, "rank": 1,
             "score_evidence": {
                 "treue": "Beleg treue", "scope": "",  # leer -> incomplete
                 "wurzel": "Beleg wurzel", "risiko": None,  # kein String -> incomplete
                 "aufwand": "Beleg aufwand", "anti_echo": "Beleg anti_echo",
             }},
        ]},
        "J2": {"welle_id": "TEST", "mode": "konzept", "plans": [
            {"plan_id": "P1", "valid": True, "scores": {"treue": 4}, "rank": 2},
            # kein score_evidence -> Judge fehlt komplett in evidence, zaehlt
            # NICHT als incomplete (Alt-Report-Luecke, siehe Docstring).
        ]},
    }
    cand = plan_import._build_candidate("P1", judges, {"P1": 5}, None)
    su = cand["score_urteil"]
    assert "evidence_je_judge" in su
    assert su["evidence_je_judge"]["J1"] == {
        "treue": "Beleg treue", "wurzel": "Beleg wurzel",
        "aufwand": "Beleg aufwand", "anti_echo": "Beleg anti_echo",
    }
    assert "J2" not in su["evidence_je_judge"]
    assert cand["evidence_incomplete_count"] == 2  # scope (leer) + risiko (kein String)


# 33 _build_candidate OHNE jegliche score_evidence irgendwo -> evidence_je_judge
#    fehlt komplett im score_urteil, evidence_incomplete_count fehlt (nicht 0)
def test_33_build_candidate_no_evidence_field_absent():
    judges = {
        "J1": {"welle_id": "TEST", "mode": "konzept", "plans": [
            {"plan_id": "P1", "valid": True, "scores": {"treue": 5}, "rank": 1},
        ]},
    }
    cand = plan_import._build_candidate("P1", judges, {"P1": 5}, None)
    assert "evidence_je_judge" not in cand["score_urteil"]
    assert "evidence_incomplete_count" not in cand


# 34 Graft-Delta (Panel-Wettbewerb, zweitplatzierter Plan): expliziter Test fuer
#    den import_panel()-Pfad mit score_evidence-tragendem Judge-Report ->
#    evidence_je_judge landet im ueber import_panel() gebauten Ereignis.
def test_34_import_panel_evidence_je_judge_graft(tmp_path):
    panel_dir = tmp_path / "panel"
    anon = panel_dir / "anon"
    anon.mkdir(parents=True, exist_ok=True)
    welle = "TEST"
    panel_md = (
        "# PANEL %s\n\n> STATUS: WINNER: P1\n\n"
        "- Erstellt: 2026-07-23 09:00Z\n\n"
        "## Borda-Auszaehlung (Rang1=2)\n\n"
        "| Plan | Borda |\n|---|---|\n"
        "| P1 | 6 |\n| P2 | 2 |\n| P3 | 1 |\n\n"
        "## Ende\n" % welle
    )
    (panel_dir / ("PANEL_%s.md" % welle)).write_text(panel_md, encoding="utf-8")
    mapping = {"welle_id": welle, "mapping": {"P1": "x/P1.md", "P2": "x/P2.md", "P3": "x/P3.md"}, "ungueltig": []}
    (anon / ("_mapping_%s.json" % welle)).write_text(json.dumps(mapping), encoding="utf-8")
    for pid in ("P1", "P2", "P3"):
        (anon / ("%s.md" % pid)).write_text("Plan %s text" % pid, encoding="utf-8")

    def _judge_doc(rank_p1, with_evidence):
        se = {"treue": "Beleg treue", "scope": "Beleg scope", "wurzel": "Beleg wurzel",
              "risiko": "Beleg risiko", "aufwand": "Beleg aufwand", "anti_echo": "Beleg anti_echo"}
        p1 = {"plan_id": "P1", "valid": True, "scores": {"treue": 5}, "rank": rank_p1}
        if with_evidence:
            p1["score_evidence"] = se
        return {
            "welle_id": welle, "mode": "konzept",
            "plans": [
                p1,
                {"plan_id": "P2", "valid": True, "scores": {"treue": 5}, "rank": 3},
                {"plan_id": "P3", "valid": True, "scores": {"treue": 5}, "rank": 2},
            ],
        }

    (panel_dir / "JUDGE_J1.json").write_text(json.dumps(_judge_doc(1, True)), encoding="utf-8")
    (panel_dir / "JUDGE_J2.json").write_text(json.dumps(_judge_doc(1, True)), encoding="utf-8")
    # J3 ist ein Alt-Report OHNE score_evidence -- muss klaglos ausgelassen werden.
    (panel_dir / "JUDGE_J3.json").write_text(json.dumps(_judge_doc(1, False)), encoding="utf-8")

    attribution = {
        "P1": {"modell": "gpt-5", "provider": "openai", "cli": "codex", "evidence_ref": "log:P1"},
    }
    (anon / ("_attribution_%s.json" % welle)).write_text(json.dumps(attribution), encoding="utf-8")

    live = tmp_path / "live"
    res = plan_import.import_panel(welle, panel_root=panel_dir, live_dir=live, set_id="ticket-9001")
    assert res.status == "appended"
    event = json.loads(next(live.glob("*.jsonl")).read_text(encoding="utf-8").strip())
    by = {c["kandidat_id"]: c for c in event["modelle"]}
    p1_su = by["P1"]["score_urteil"]
    assert "evidence_je_judge" in p1_su
    assert set(p1_su["evidence_je_judge"].keys()) == {"J1", "J2"}  # J3 ausgelassen
    assert p1_su["evidence_je_judge"]["J1"]["treue"] == "Beleg treue"
    assert "evidence_incomplete_count" not in by["P1"]  # alle 6 Kategorien vollstaendig
    # Kandidaten ohne score_evidence ueberhaupt (P2/P3, keine Judge traegt es) ->
    # kein evidence_je_judge-Schluessel im score_urteil.
    assert "evidence_je_judge" not in by["P2"]["score_urteil"]
    assert "evidence_je_judge" not in by["P3"]["score_urteil"]


def test_ort_lager_vorgabe_folgt_papier_root(tmp_path, monkeypatch):
    """Faengt: Schreiber oder Replay-Validator nehmen ohne --live-dir das Lager im Code-Baum (#3544)."""
    from _ort_hilfe import frisch, ohne_orte
    ohne_orte(monkeypatch)
    monkeypatch.setenv("KS_PAPIER_ROOT", str(tmp_path))
    lager = tmp_path / "docs" / "belege" / "bench_data" / "live"
    lager.mkdir(parents=True)
    (lager / "2026-01.jsonl").write_text("{kaputt\n", encoding="utf-8")
    schreiber = frisch(monkeypatch, "scripts/bench_live_record.py")
    assert schreiber.DEFAULT_LIVE_DIR == lager
    leser = frisch(monkeypatch, "scripts/bench_live_replay_validator.py")
    ergebnis = leser.replay()
    assert not ergebnis.ok
    dateien = {Path(b.file) for b in ergebnis.breaks}
    assert lager / "2026-01.jsonl" in dateien
    assert all(tmp_path in d.parents for d in dateien), dateien


def test_ort_git_anker_prueft_gegen_den_arbeitsbaum(tmp_path, monkeypatch):
    """Faengt: der Git-Anker ohne repo_root fragt den Code-Baum statt den Arbeitsbaum (#3544)."""
    from _ort_hilfe import frisch, ohne_orte
    ohne_orte(monkeypatch)
    monkeypatch.setenv("REPO_ROOT", str(tmp_path))
    leser = frisch(monkeypatch, "scripts/bench_live_replay_validator.py")
    [bruch] = leser._verify_git_anchor({}, tmp_path / "lager", None, commit="0" * 40)
    assert "Git-Repo-Roots %s ODER" % Path(tmp_path) in bruch.detail
