"""test_bench_live_review_record.py — hermetische Fixtures fuer den
Review-Wettbewerb-Producer (W-SBL-5, art="review").

Alle Schreib-Faelle laufen gegen tmp_path — NIE ins echte Lager
bench_data/live der Beleg-Ablage. Deckt die im Panel-Plan geforderten Faelle
ab: (1) Precision-Tie-Break-Reihenfolge (Qualitaet -> Kosten -> Latenz ->
Reissleine), (2) winner_scope-Uebergang operational -> final NUR ueber
close_review_ground_truth, nie direkt, (3) art != "review" mit
verifikation/funde/winner_scope/recall_status gesetzt -> Abweisung
(Struktur-Guard), (4) Recall wird vor close_review_ground_truth nirgends
berechnet/gespeichert (recall_status=pending erzwungen), (5) Idempotenz/Dedup
nach bestehendem event_id-Muster.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import bench_live_record as record  # noqa: E402
import bench_live_review_record as review  # noqa: E402
import bench_live_schema as schema  # noqa: E402


def _candidate(kid, provider="openai", status="success", funde=None,
               netto=1.0, latency=1000, reissleine=False):
    c = {
        "kandidat_id": kid,
        "modell": "m-" + kid,
        "provider": provider,
        "cli": "cli-" + kid,
        "cli_version": "1.0",
        "modell_version": "1.0",
        "reasoning_stufe": {"angefordert": "hoch", "bedient": "hoch"},
        "angefordert": {"modell": "m-" + kid, "provider": provider, "cli": "cli-" + kid,
                        "reasoning_stufe": "hoch"},
        "bedient": {"modell": "m-" + kid, "provider": provider, "cli": "cli-" + kid,
                    "reasoning_stufe": "hoch", "evidence_ref": "log:" + kid},
        "candidate_status": status,
        "score_urteil": None,
        "kosten": {"brutto": netto, "nacharbeit": 0.0, "netto": netto,
                   "waehrung": "USD", "ermittlung": "gemessen"},
        "latency_ms": latency,
        "reissleine_flag": reissleine,
    }
    if funde is not None:
        c["funde"] = funde
    return c


def _fund(ort_ref, status, verifiziert_durch="router_triage:PROT_test.md#round",
          zeitpunkt="2026-07-24T09:00:00Z"):
    return {
        "ort_ref": ort_ref,
        "verifikation": {
            "status": status,
            "verifiziert_durch": verifiziert_durch,
            "zeitpunkt": zeitpunkt,
        },
    }


def _record_round(tmp_path, welle_id="W-TST-REVIEW", round_index=1, kandidaten=None,
                   ausnahmegrund="2_kandidaten_test", **over):
    kwargs = dict(
        welle_id=welle_id,
        kandidaten=kandidaten,
        round_index=round_index,
        code_snapshot_ref="commit:deadbeef",
        set_id="ticket-9002",
        quelle="test",
        gate_version="sys-panel-01",
        prompt_version="unknown",
        datum="2026-07-24T10:00:00Z",
        ausnahmegrund=ausnahmegrund,
        live_dir=tmp_path,
    )
    kwargs.update(over)
    return review.record_review_round(**kwargs)


# --- 1) Precision -> Kosten -> Latenz -> Reissleine Tie-Break -------------

def test_tie_break_precision_wins_over_cost(tmp_path):
    """Kandidat mit hoeherer Precision gewinnt, obwohl teurer/langsamer."""
    a = _candidate("a", funde=[
        _fund("f.py:1", "verified_true"),
        _fund("f.py:2", "verified_false"),
    ], netto=1.0, latency=100)  # precision 0.5, billig+schnell
    b = _candidate("b", funde=[
        _fund("f.py:3", "verified_true"),
    ], netto=100.0, latency=9999)  # precision 1.0, teuer+langsam
    r = _record_round(tmp_path, kandidaten=[a, b])
    ev = record.find_event(r.event_id, live_dir=tmp_path)
    assert ev["gewinner"] == "b"


def test_tie_break_cost_breaks_precision_tie(tmp_path):
    """Gleiche Precision -> niedrigere Kosten gewinnen."""
    a = _candidate("a", funde=[_fund("f.py:1", "verified_true")], netto=5.0)
    b = _candidate("b", funde=[_fund("f.py:2", "verified_true")], netto=1.0)
    r = _record_round(tmp_path, kandidaten=[a, b])
    ev = record.find_event(r.event_id, live_dir=tmp_path)
    assert ev["gewinner"] == "b"


def test_tie_break_latency_breaks_cost_tie(tmp_path):
    """Gleiche Precision + Kosten -> niedrigere Latenz gewinnt."""
    a = _candidate("a", funde=[_fund("f.py:1", "verified_true")], netto=1.0, latency=500)
    b = _candidate("b", funde=[_fund("f.py:2", "verified_true")], netto=1.0, latency=100)
    r = _record_round(tmp_path, kandidaten=[a, b])
    ev = record.find_event(r.event_id, live_dir=tmp_path)
    assert ev["gewinner"] == "b"


def test_tie_break_reissleine_flag_is_last_resort(tmp_path):
    """Gleiche Precision/Kosten/Latenz -> Kandidat OHNE Reissleine-Flag gewinnt."""
    a = _candidate("a", funde=[_fund("f.py:1", "verified_true")], netto=1.0, latency=100,
                   reissleine=True)
    b = _candidate("b", funde=[_fund("f.py:2", "verified_true")], netto=1.0, latency=100,
                   reissleine=False)
    r = _record_round(tmp_path, kandidaten=[a, b])
    ev = record.find_event(r.event_id, live_dir=tmp_path)
    assert ev["gewinner"] == "b"


def test_no_eligible_candidate_gewinner_none(tmp_path):
    """Kein Kandidat mit candidate_status='success' -> kein Gewinner."""
    a = _candidate("a", status="timeout")
    b = _candidate("b", status="abbruch")
    r = _record_round(tmp_path, kandidaten=[a, b])
    ev = record.find_event(r.event_id, live_dir=tmp_path)
    assert ev["gewinner"] == "none"
    assert ev["event_status"] == "no_winner"


def test_fewer_than_two_kandidaten_rejected(tmp_path):
    with pytest.raises(ValueError, match=">=2 Kandidaten"):
        _record_round(tmp_path, kandidaten=[_candidate("a")])


# --- 2) winner_scope operational -> final NUR ueber close_review_ground_truth --

def test_erst_write_is_always_operational_pending(tmp_path):
    a = _candidate("a", funde=[_fund("f.py:1", "verified_true")])
    b = _candidate("b", funde=[_fund("f.py:2", "verified_false")])
    r = _record_round(tmp_path, kandidaten=[a, b])
    ev = record.find_event(r.event_id, live_dir=tmp_path)
    assert ev["winner_scope"] == "operational"
    assert ev["recall_status"] == "pending"


def test_direct_final_via_raw_schema_event_rejected(tmp_path):
    """winner_scope='final' auf einem Erst-Write (kein correction-Nachtrag)
    ist strukturell verboten -- geprueft direkt gegen das Schema, weil der
    Producer selbst diesen Pfad gar nicht anbietet (Aufgabe 2: 'nie direkt')."""
    a = _candidate("a", funde=[_fund("f.py:1", "verified_true")])
    b = _candidate("b", funde=[_fund("f.py:2", "verified_false")])
    event = {
        "schema_version": schema.SCHEMA_VERSION,
        "event_type": "competition_recorded",
        "welle_id": "W-TST-DIRECT",
        "competition_id": schema.derive_competition_id("W-TST-DIRECT"),
        "event_id": schema.derive_event_id(
            "competition_recorded", "W-TST-DIRECT", extra="review-round-1"
        ),
        "datum": "2026-07-24T10:00:00Z",
        "set": "ticket-9002",
        "art": "review",
        "prompt_version": "unknown",
        "gate_version": "sys-panel-01",
        "quelle": "test",
        "modelle": [a, b],
        "gewinner": "a",
        "ausnahmegrund": "2_kandidaten_test",
        "score_urteil": None,
        "kosten": {"brutto": None, "nacharbeit": None, "netto": None,
                   "waehrung": None, "ermittlung": "unknown"},
        "latency_ms": None,
        "budget": None,
        "datenschutzklasse": "T1",
        "comparison_eligible": False,
        "eval_version": None,
        "competition_basis": "review_live_gate",
        "fairness_class": "review_verified_fund_precision",
        "input_fingerprint": None,
        "winner_scope": "final",  # verboten ohne close_review_ground_truth
        "recall_status": "closed",
        "round_index": 1,
        "event_status": None,
    }
    event["event_status"] = schema.derive_event_status(event)
    with pytest.raises(ValueError, match="winner_scope"):
        schema.validate_event(event)


def test_close_review_ground_truth_flips_to_final(tmp_path):
    a = _candidate("a", funde=[_fund("f.py:1", "verified_true"), _fund("f.py:2", "verified_true")])
    b = _candidate("b", funde=[_fund("f.py:3", "verified_true")])
    r = _record_round(tmp_path, kandidaten=[a, b])
    closed = review.close_review_ground_truth(
        welle_id="W-TST-REVIEW", round_index=1,
        ground_truth_ort_refs=["f.py:1", "f.py:3"],
        verifiziert_durch="auditor:PROT_test.md#final-gate",
        zeitpunkt="2026-07-24T12:00:00Z",
        set_id="ticket-9002", quelle="test", gate_version="sys-panel-01",
        live_dir=tmp_path,
    )
    ev = record.find_event(closed.event_id, live_dir=tmp_path)
    assert ev["winner_scope"] == "final"
    assert ev["recall_status"] == "closed"
    # a hat 1 von 2 Ground-Truth-Treffern (f.py:1), b hat 1 von 2 (f.py:3)
    recalls = {c["kandidat_id"]: c["recall"] for c in ev["modelle"]}
    assert recalls["a"] == 0.5
    assert recalls["b"] == 0.5
    # Das Erst-Write-Ereignis bleibt selbst UNVERAENDERT (append-only)
    original = record.find_event(r.event_id, live_dir=tmp_path)
    assert original["winner_scope"] == "operational"
    assert original["recall_status"] == "pending"


def test_close_without_prior_round_raises(tmp_path):
    with pytest.raises(ValueError, match="noch nicht"):
        review.close_review_ground_truth(
            welle_id="W-NEVER-RECORDED", round_index=1,
            ground_truth_ort_refs=["f.py:1"],
            verifiziert_durch="auditor:x", zeitpunkt="2026-07-24T12:00:00Z",
            set_id="ticket-9002", quelle="test", gate_version="sys-panel-01",
            live_dir=tmp_path,
        )


def test_double_close_with_different_ground_truth_rejected(tmp_path):
    a = _candidate("a", funde=[_fund("f.py:1", "verified_true")])
    b = _candidate("b", funde=[_fund("f.py:2", "verified_true")])
    _record_round(tmp_path, welle_id="W-TST-DBLCLOSE", kandidaten=[a, b])
    review.close_review_ground_truth(
        welle_id="W-TST-DBLCLOSE", round_index=1,
        ground_truth_ort_refs=["f.py:1"],
        verifiziert_durch="auditor:x", zeitpunkt="2026-07-24T12:00:00Z",
        set_id="ticket-9002", quelle="test", gate_version="sys-panel-01",
        live_dir=tmp_path,
    )
    with pytest.raises(ValueError, match="bereits final geschlossen"):
        review.close_review_ground_truth(
            welle_id="W-TST-DBLCLOSE", round_index=1,
            ground_truth_ort_refs=["f.py:2"],  # andere Ground-Truth
            verifiziert_durch="auditor:x", zeitpunkt="2026-07-24T13:00:00Z",
            set_id="ticket-9002", quelle="test", gate_version="sys-panel-01",
            live_dir=tmp_path,
        )


# --- 3) art != "review" mit review-Feldern gesetzt -> Abweisung (Struktur-Guard) --

@pytest.mark.parametrize("art", ["plan", "bau", "einzellauf"])
def test_review_only_envelope_fields_rejected_for_other_art(tmp_path, art):
    a = _candidate("a")
    b = _candidate("b")
    event = {
        "schema_version": schema.SCHEMA_VERSION,
        "event_type": "competition_recorded",
        "welle_id": "W-TST-GUARD",
        "competition_id": schema.derive_competition_id("W-TST-GUARD"),
        "event_id": schema.derive_event_id("competition_recorded", "W-TST-GUARD"),
        "datum": "2026-07-24T10:00:00Z",
        "set": "ticket-9002",
        "art": art,
        "prompt_version": "unknown",
        "gate_version": "sys-panel-01",
        "quelle": "test",
        "modelle": [a, b],
        "gewinner": "none",
        "ausnahmegrund": "2_kandidaten_test",
        "score_urteil": None,
        "kosten": {"brutto": None, "nacharbeit": None, "netto": None,
                   "waehrung": None, "ermittlung": "unknown"},
        "latency_ms": None,
        "budget": None,
        "datenschutzklasse": "T1",
        "comparison_eligible": False,
        "eval_version": None,
        "competition_basis": "n/a",
        "fairness_class": "n/a",
        "input_fingerprint": None,
        "winner_scope": "operational",  # NUR bei art=review erlaubt
        "recall_status": "pending",
        "event_status": None,
    }
    if art == "plan":
        event["eval_version"] = None
        event["comparison_eligible"] = False
        event["matrix_write_blocked_reason"] = schema.PLAN_MATRIX_WRITE_BLOCKED_REASON
        event["competition_basis"] = schema.PLAN_COMPETITION_BASIS
        event["fairness_class"] = schema.PLAN_FAIRNESS_CLASS
    event["event_status"] = schema.derive_event_status(event)
    with pytest.raises(ValueError, match="nur bei art='review' erlaubt"):
        schema.validate_event(event)


def test_review_only_candidate_fields_rejected_for_other_art(tmp_path):
    a = _candidate("a", funde=[_fund("f.py:1", "verified_true")])  # candidate.funde
    b = _candidate("b")
    event = {
        "schema_version": schema.SCHEMA_VERSION,
        "event_type": "competition_recorded",
        "welle_id": "W-TST-GUARD2",
        "competition_id": schema.derive_competition_id("W-TST-GUARD2"),
        "event_id": schema.derive_event_id("competition_recorded", "W-TST-GUARD2"),
        "datum": "2026-07-24T10:00:00Z",
        "set": "ticket-9002",
        "art": "bau",
        "prompt_version": "unknown",
        "gate_version": "sys-panel-01",
        "quelle": "test",
        "modelle": [a, b],
        "gewinner": "none",
        "ausnahmegrund": "2_kandidaten_test",
        "score_urteil": None,
        "kosten": {"brutto": None, "nacharbeit": None, "netto": None,
                   "waehrung": None, "ermittlung": "unknown"},
        "latency_ms": None,
        "budget": None,
        "datenschutzklasse": "T1",
        "comparison_eligible": False,
        "eval_version": None,
        "competition_basis": "n/a",
        "fairness_class": "n/a",
        "input_fingerprint": None,
        "event_status": None,
    }
    event["event_status"] = schema.derive_event_status(event)
    with pytest.raises(ValueError, match="candidate-Feld"):
        schema.validate_event(event)


# --- 4) Recall nirgends berechnet/gespeichert vor close_review_ground_truth --

def test_recall_field_absent_before_close(tmp_path):
    a = _candidate("a", funde=[_fund("f.py:1", "verified_true")])
    b = _candidate("b", funde=[_fund("f.py:2", "verified_true")])
    r = _record_round(tmp_path, kandidaten=[a, b])
    ev = record.find_event(r.event_id, live_dir=tmp_path)
    for cand in ev["modelle"]:
        assert "recall" not in cand
    assert ev["recall_status"] == "pending"


def test_recall_set_before_close_rejected_by_schema(tmp_path):
    """Ein Kandidat mit `recall` gesetzt, aber winner_scope noch 'operational'
    -- schema-seitig abgewiesen (Ehrlichkeits-Tuersteher: keine Recall-Zahl
    vor dem Ground-Truth-Abschluss)."""
    a = _candidate("a", funde=[_fund("f.py:1", "verified_true")])
    a["recall"] = 0.5
    b = _candidate("b", funde=[_fund("f.py:2", "verified_true")])
    event = {
        "schema_version": schema.SCHEMA_VERSION,
        "event_type": "competition_recorded",
        "welle_id": "W-TST-RECALL",
        "competition_id": schema.derive_competition_id("W-TST-RECALL"),
        "event_id": schema.derive_event_id(
            "competition_recorded", "W-TST-RECALL", extra="review-round-1"
        ),
        "datum": "2026-07-24T10:00:00Z",
        "set": "ticket-9002",
        "art": "review",
        "prompt_version": "unknown",
        "gate_version": "sys-panel-01",
        "quelle": "test",
        "modelle": [a, b],
        "gewinner": "none",
        "ausnahmegrund": "2_kandidaten_test",
        "score_urteil": None,
        "kosten": {"brutto": None, "nacharbeit": None, "netto": None,
                   "waehrung": None, "ermittlung": "unknown"},
        "latency_ms": None,
        "budget": None,
        "datenschutzklasse": "T1",
        "comparison_eligible": False,
        "eval_version": None,
        "competition_basis": "review_live_gate",
        "fairness_class": "review_verified_fund_precision",
        "input_fingerprint": None,
        "winner_scope": "operational",
        "recall_status": "pending",
        "round_index": 1,
        "event_status": None,
    }
    event["event_status"] = schema.derive_event_status(event)
    with pytest.raises(ValueError, match="recall"):
        schema.validate_event(event)


# --- Graft 1: ort_ref ausschliesslich datei:zeile-Pointer ------------------

def test_ort_ref_rejects_volltext(tmp_path):
    a = _candidate("a", funde=[_fund("def foo(): pass  # kein Pointer", "verified_true")])
    b = _candidate("b", funde=[_fund("f.py:2", "verified_true")])
    with pytest.raises(ValueError, match="datei:zeile-Pointer"):
        _record_round(tmp_path, kandidaten=[a, b])


def test_ort_ref_accepts_range_pointer(tmp_path):
    a = _candidate("a", funde=[_fund("scripts/foo.py:10-15", "verified_true")])
    b = _candidate("b", funde=[_fund("f.py:2", "verified_true")])
    r = _record_round(tmp_path, kandidaten=[a, b])
    assert r.status == "appended"


# --- Graft 2: verifiziert_durch muss exakte Gate-Lauf-Referenz sein --------

@pytest.mark.parametrize("bad_label", ["der Auditor", "Codex", "auditor", "auditor ", ""])
def test_verifiziert_durch_rejects_generic_label(tmp_path, bad_label):
    a = _candidate("a", funde=[_fund("f.py:1", "verified_true", verifiziert_durch=bad_label)])
    b = _candidate("b", funde=[_fund("f.py:2", "verified_true")])
    with pytest.raises(ValueError, match="Gate-Lauf-Referenz"):
        _record_round(tmp_path, kandidaten=[a, b])


@pytest.mark.parametrize("good_label", [
    "auditor:PROT_2026-07-24_" + "set" + "-c.md#w-sbl-5",
    "codex_post:scripts/bench_live_review_record.py",
    "router_triage:PROT_2026-07-24_" + "set" + "-c.md#triage-1",
    "gegencheck:scripts/gegencheck.py:278",
])
def test_verifiziert_durch_accepts_known_gate_prefixes(tmp_path, good_label):
    a = _candidate("a", funde=[_fund("f.py:1", "verified_true", verifiziert_durch=good_label)])
    b = _candidate("b", funde=[_fund("f.py:2", "verified_true")])
    r = _record_round(tmp_path, kandidaten=[a, b])
    assert r.status == "appended"


# --- 5) Idempotenz/Dedup nach bestehendem event_id-Muster ------------------

def test_record_review_round_idempotent(tmp_path):
    a = _candidate("a", funde=[_fund("f.py:1", "verified_true")])
    b = _candidate("b", funde=[_fund("f.py:2", "verified_true")])
    r1 = _record_round(tmp_path, kandidaten=[a, b])
    r2 = _record_round(tmp_path, kandidaten=[a, b])
    assert r1.status == "appended"
    assert r2.status == "noop"
    assert r1.event_id == r2.event_id


def test_two_rounds_of_same_welle_get_distinct_event_ids(tmp_path):
    a = _candidate("a", funde=[_fund("f.py:1", "verified_true")])
    b = _candidate("b", funde=[_fund("f.py:2", "verified_true")])
    r1 = _record_round(tmp_path, round_index=1, kandidaten=[a, b])
    r2 = _record_round(tmp_path, round_index=2, kandidaten=[a, b])
    assert r1.event_id != r2.event_id


def test_close_review_ground_truth_idempotent(tmp_path):
    a = _candidate("a", funde=[_fund("f.py:1", "verified_true")])
    b = _candidate("b", funde=[_fund("f.py:2", "verified_true")])
    _record_round(tmp_path, welle_id="W-TST-IDEMP-CLOSE", kandidaten=[a, b])
    c1 = review.close_review_ground_truth(
        welle_id="W-TST-IDEMP-CLOSE", round_index=1,
        ground_truth_ort_refs=["f.py:1"],
        verifiziert_durch="auditor:x", zeitpunkt="2026-07-24T12:00:00Z",
        set_id="ticket-9002", quelle="test", gate_version="sys-panel-01",
        live_dir=tmp_path,
    )
    c2 = review.close_review_ground_truth(
        welle_id="W-TST-IDEMP-CLOSE", round_index=1,
        ground_truth_ort_refs=["f.py:1"],
        verifiziert_durch="auditor:x", zeitpunkt="2026-07-24T12:00:00Z",
        set_id="ticket-9002", quelle="test", gate_version="sys-panel-01",
        live_dir=tmp_path,
    )
    assert c1.status == "appended"
    assert c2.status == "noop"


# --- Kennung-Validierung (Fail-closed, kein Raten) -------------------------

def test_invalid_set_id_rejected(tmp_path):
    a = _candidate("a")
    b = _candidate("b")
    with pytest.raises(ValueError, match="nur ticket-<nr>"):
        _record_round(tmp_path, kandidaten=[a, b], set_id="set-nonsense")


def test_empty_ground_truth_rejected(tmp_path):
    a = _candidate("a", funde=[_fund("f.py:1", "verified_true")])
    b = _candidate("b", funde=[_fund("f.py:2", "verified_true")])
    _record_round(tmp_path, welle_id="W-TST-EMPTYGT", kandidaten=[a, b])
    with pytest.raises(ValueError, match="darf nicht leer sein"):
        review.close_review_ground_truth(
            welle_id="W-TST-EMPTYGT", round_index=1,
            ground_truth_ort_refs=[],
            verifiziert_durch="auditor:x", zeitpunkt="2026-07-24T12:00:00Z",
            set_id="ticket-9002", quelle="test", gate_version="sys-panel-01",
            live_dir=tmp_path,
        )


# --- Fix-Runde 1 (W-SBL-5 Gegencheck, Direct-CLI GLM-5.2): P1-1 + P1-2 -----

def test_close_review_ground_truth_rejects_generic_verifiziert_durch_label(tmp_path):
    """P1-1 (live nachgestellt): der Ground-Truth-Bezugsanker
    `verifiziert_durch` liegt in `score_urteil` (schema-frei, any-Feld) und
    umging den Graft-2-Regex bisher komplett -- ein generisches Label ('der
    Auditor', genau das was Graft 2 verhindern soll) wurde klaglos
    uebernommen. Nach dem Fix muss `close_review_ground_truth` denselben
    Formatvertrag wie `funde[].verifikation.verifiziert_durch` erzwingen,
    BEVOR irgendetwas geschrieben wird."""
    a = _candidate("a", funde=[_fund("f.py:1", "verified_true")])
    b = _candidate("b", funde=[_fund("f.py:2", "verified_true")])
    _record_round(tmp_path, welle_id="W-TST-P11", kandidaten=[a, b])
    with pytest.raises(ValueError, match="Gate-Lauf-Referenz"):
        review.close_review_ground_truth(
            welle_id="W-TST-P11", round_index=1,
            ground_truth_ort_refs=["f.py:1"],
            verifiziert_durch="der Auditor",  # generisches Label, kein Gate-Bezug
            zeitpunkt="2026-07-24T12:00:00Z",
            set_id="ticket-9002", quelle="test", gate_version="sys-panel-01",
            live_dir=tmp_path,
        )
    # Nichts geschrieben -- das Erst-Write-Ereignis bleibt unveraendert offen.
    original_id = schema.derive_event_id(
        "competition_recorded", "W-TST-P11", extra="review-round-1"
    )
    original = record.find_event(original_id, live_dir=tmp_path)
    assert original["winner_scope"] == "operational"
    assert original["recall_status"] == "pending"
    assert record.find_event(
        schema.derive_correction_id(original_id, 1), live_dir=tmp_path
    ) is None


def test_review_correction_cannot_supersede_non_review_event(tmp_path):
    """P1-2 (live nachgestellt): eine rohe correction mit
    correction_target_type='review_competition_recorded' supersedete
    klaglos ein art='plan'-Ereignis -- der Schreiber prueft fuer diesen
    Zieltyp nur die Existenz von supersedes_event_id, nicht dass das Ziel
    wirklich ein art='review'-Wettbewerb der Wettbewerbs-Familie ist
    (asymmetrisch zum bestehenden finding_recorded-Typ-Tor). Nach dem Fix
    muss der Schreiber das Ziel-Ereignis pruefen und fail-closed abweisen."""
    # Echtes, gueltiges art='plan'-Ereignis -- KEIN Review-Wettbewerb.
    plan_a = _candidate("a", status="not_selected")
    plan_b = _candidate("b", status="winner")
    plan_event = {
        "schema_version": schema.SCHEMA_VERSION,
        "event_type": "competition_recorded",
        "welle_id": "W-TST-P12-PLAN",
        "competition_id": schema.derive_competition_id("W-TST-P12-PLAN"),
        "event_id": schema.derive_event_id("competition_recorded", "W-TST-P12-PLAN"),
        "datum": "2026-07-24T09:00:00Z",
        "set": "ticket-9002",
        "art": "plan",
        "prompt_version": "unknown",
        "gate_version": "sys-panel-01",
        "quelle": "test",
        "modelle": [plan_a, plan_b],
        "gewinner": "b",
        "ausnahmegrund": "2_kandidaten_test",
        "score_urteil": None,
        "kosten": {"brutto": None, "nacharbeit": None, "netto": None,
                   "waehrung": None, "ermittlung": "unknown"},
        "latency_ms": None,
        "budget": None,
        "datenschutzklasse": "T1",
        "comparison_eligible": False,
        "eval_version": None,
        "competition_basis": schema.PLAN_COMPETITION_BASIS,
        "fairness_class": schema.PLAN_FAIRNESS_CLASS,
        "matrix_write_blocked_reason": schema.PLAN_MATRIX_WRITE_BLOCKED_REASON,
        "input_fingerprint": None,
        "event_status": None,
    }
    plan_event["event_status"] = schema.derive_event_status(plan_event)
    plan_result = record.append_event(plan_event, live_dir=tmp_path)
    assert plan_result.status == "appended"

    # Ein gueltiger Review-Wettbewerb separat -- nur um review-foermige
    # Kandidaten/Envelope-Felder wiederzuverwenden, wird selbst NICHT das
    # Angriffsziel.
    a = _candidate("a", funde=[_fund("f.py:1", "verified_true")])
    b = _candidate("b", funde=[_fund("f.py:2", "verified_true")])
    _record_round(tmp_path, welle_id="W-TST-P12-REVIEW", kandidaten=[a, b])
    original_id = schema.derive_event_id(
        "competition_recorded", "W-TST-P12-REVIEW", extra="review-round-1"
    )
    original = record.find_event(original_id, live_dir=tmp_path)

    kandidaten_final = []
    for cand in original["modelle"]:
        cand = dict(cand)
        cand["recall"] = 1.0
        kandidaten_final.append(cand)

    # Rohe correction: BEHAUPTET review_competition_recorded, zeigt aber via
    # supersedes_event_id auf das art='plan'-Ereignis oben -- genau der
    # live nachgestellte Angriff.
    malicious = dict(original)
    malicious["event_type"] = "correction"
    malicious["supersedes_event_id"] = plan_event["event_id"]
    malicious["korrektur_index"] = 1
    malicious["correction_target_type"] = "review_competition_recorded"
    malicious["event_id"] = schema.derive_correction_id(plan_event["event_id"], 1)
    malicious["modelle"] = kandidaten_final
    malicious["winner_scope"] = "final"
    malicious["recall_status"] = "closed"
    malicious["score_urteil"] = dict(original.get("score_urteil") or {})
    malicious["score_urteil"]["ground_truth_ort_refs"] = ["f.py:1"]
    malicious["score_urteil"]["ground_truth_verifiziert_durch"] = "auditor:x"
    malicious.pop("event_hash", None)
    malicious.pop("previous_event_hash", None)
    malicious["event_status"] = schema.derive_event_status(malicious)

    with pytest.raises(ValueError, match="verlangt ein Ziel-Ereignis mit"):
        record.append_event(malicious, live_dir=tmp_path)


# --- Fix-Runde 2 (W-SBL-5 Gegencheck Runde 2, Direct-CLI GLM-5.2): REPRO B + D --

def _finding_event(welle_id="W-TST-REPROB", lauf_id="RUN-REPROB"):
    """Minimaler, gueltiger finding_recorded-Erst-Write (Form nach
    bench_live_schema._validate_finding_payload, analog
    test_bench_live_finding.py::_finding -- hier lokal/self-contained
    dupliziert, damit dieses Testmodul keinen Cross-Import zum
    Finding-Testmodul braucht)."""
    ev = {
        "schema_version": schema.SCHEMA_VERSION,
        "event_type": "finding_recorded",
        "welle_id": welle_id,
        "event_id": schema.derive_event_id("finding_recorded", welle_id, extra=lauf_id),
        "datum": "2026-07-24T00:00:00Z",
        "set": "unknown",
        "lauf_id": lauf_id,
        "welle": welle_id,
        "aufgabe": "Testlauf",
        "router": {"cli": "OpenCode", "modell": "openai/gpt-5.6-terra"},
        "ausfuehrung": {"cli": "Codex CLI", "modell": "gpt-5.6-sol",
                        "adapter": "scripts/backend_adapter.py"},
        "beobachtung": "Etwas Auffaelliges passierte.",
        "kandidaten": [{"kategorie": "prozess", "staerke": "hoch"}],
        "belege": ["log:precheck-protokoll"],
        "gegenbeleg": "unknown",
        "wirkung": "Planfortschritt blockiert.",
        "status": "offen",
        "harness_version": "unknown",
        "zeit": "unknown",
        "kosten_quota": "?",
    }
    ev["event_status"] = schema.derive_event_status(ev)
    return ev


def test_repro_b_competition_correction_cannot_supersede_finding(tmp_path):
    """REPRO B (Gegencheck Runde 2, live bestaetigt: ACCEPTED statt REJECTED).
    Der Schreiber bewacht bisher NUR correction_target_type='finding_recorded'
    und 'review_competition_recorded' gegen falsche Ziel-Events --
    correction_target_type='competition_recorded' (die normale Bau-/Plan-
    Correction-Art) hatte KEINE Ziel-Typ-Pruefung. Eine rohe
    competition_recorded-Correction durfte darum ein finding_recorded-Ereignis
    superseden (Familien-uebergreifende Typ-Verwechslung). Nach dem Fix muss
    der Schreiber das fail-closed abweisen."""
    finding = _finding_event()
    assert record.append_event(finding, live_dir=tmp_path).status == "appended"

    a = _candidate("a", status="not_selected")
    b = _candidate("b", status="winner")
    malicious = {
        "schema_version": schema.SCHEMA_VERSION,
        "event_type": "correction",
        "welle_id": "W-TST-REPROB",
        "competition_id": schema.derive_competition_id("W-TST-REPROB"),
        "supersedes_event_id": finding["event_id"],
        "korrektur_index": 1,
        "correction_target_type": "competition_recorded",
        "event_id": schema.derive_correction_id(finding["event_id"], 1),
        "datum": "2026-07-24T09:00:00Z",
        "set": "ticket-9002",
        "art": "bau",
        "prompt_version": "unknown",
        "gate_version": "sys-panel-01",
        "quelle": "test",
        "modelle": [a, b],
        "gewinner": "b",
        "ausnahmegrund": "2_kandidaten_test",
        "score_urteil": None,
        "kosten": {"brutto": None, "nacharbeit": None, "netto": None,
                   "waehrung": None, "ermittlung": "unknown"},
        "latency_ms": None,
        "budget": None,
        "datenschutzklasse": "T1",
        "comparison_eligible": False,
        "eval_version": None,
        "competition_basis": "model_parallel",
        "fairness_class": "model_comparable",
        "input_fingerprint": None,
        "event_status": None,
    }
    malicious["event_status"] = schema.derive_event_status(malicious)
    assert schema.validate_event(malicious) is None  # Form allein ist gueltig

    with pytest.raises(ValueError, match="darf nur ein Ereignis der Familie"):
        record.append_event(malicious, live_dir=tmp_path)


def test_repro_d_second_review_correction_with_different_ground_truth_rejected(tmp_path):
    """REPRO D (Gegencheck Runde 2, live bestaetigt): `close_review_ground_truth`
    prueft nur, ob korrektur_index=1 bereits verwendet wurde -- das Schema
    selbst erlaubt aber korrektur_index>=1 beliebig. Eine rohe zweite
    review_competition_recorded-Correction mit korrektur_index=2 und ANDERER
    Ground-Truth ging bisher am Producer vorbei durch den Schreiber (zwei
    konkurrierende final/closed-Abschluesse derselben Runde moeglich). Nach
    dem Fix muss der Schreiber JEDE weitere review_competition_recorded-
    Correction auf dasselbe Ziel abweisen, unabhaengig vom korrektur_index."""
    a = _candidate("a", funde=[_fund("f.py:1", "verified_true")])
    b = _candidate("b", funde=[_fund("f.py:2", "verified_true")])
    _record_round(tmp_path, welle_id="W-TST-REPROD", kandidaten=[a, b])
    original_id = schema.derive_event_id(
        "competition_recorded", "W-TST-REPROD", extra="review-round-1"
    )

    # Regulaerer Erst-Abschluss (korrektur_index=1) -- muss weiterhin klappen.
    r1 = review.close_review_ground_truth(
        welle_id="W-TST-REPROD", round_index=1,
        ground_truth_ort_refs=["f.py:1"],
        verifiziert_durch="auditor:x", zeitpunkt="2026-07-24T12:00:00Z",
        set_id="ticket-9002", quelle="test", gate_version="sys-panel-01",
        live_dir=tmp_path,
    )
    assert r1.status == "appended"

    original = record.find_event(original_id, live_dir=tmp_path)
    kandidaten_final = []
    for cand in original["modelle"]:
        cand = dict(cand)
        cand["recall"] = 1.0
        kandidaten_final.append(cand)

    # Roher zweiter Abschluss derselben Runde: ANDERE Ground-Truth,
    # korrektur_index=2 (umgeht die im Producer hart geprueften index=1).
    second = dict(original)
    second["event_type"] = "correction"
    second["supersedes_event_id"] = original_id
    second["korrektur_index"] = 2
    second["correction_target_type"] = "review_competition_recorded"
    second["event_id"] = schema.derive_correction_id(original_id, 2)
    second["modelle"] = kandidaten_final
    second["winner_scope"] = "final"
    second["recall_status"] = "closed"
    second["score_urteil"] = dict(original.get("score_urteil") or {})
    second["score_urteil"]["ground_truth_ort_refs"] = ["f.py:2"]  # ANDERE Ground-Truth
    second["score_urteil"]["ground_truth_verifiziert_durch"] = "auditor:y"
    second.pop("event_hash", None)
    second.pop("previous_event_hash", None)
    second["event_status"] = schema.derive_event_status(second)
    assert schema.validate_event(second) is None  # Form allein ist gueltig

    with pytest.raises(ValueError, match="hoechstens eine"):
        record.append_event(second, live_dir=tmp_path)
