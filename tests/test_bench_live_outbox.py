"""test_bench_live_outbox.py -- W-SBL-Outbox-1 Aufgabe 6 (Panel-Sieger-Plan
P2 "wellenspezifisch"). Hermetische Fixtures fuer den strukturellen Outbox-
Schreibweg (append_to_outbox) + die Konsolidierung (consolidate_outbox) --
alle Schreib-Faelle laufen gegen tmp_path, NIE ins echte Lager
bench_data/live der Beleg-Ablage.

Deckt den strukturellen Kern ab (Fertig-Kriterium 3 der Aufgabe):
  (a) zwei isolierte "Worktree"-Verzeichnisse schreiben je ein Event ueber
      append_to_outbox() -- ein consolidate_outbox()-Aufruf gegen ein
      drittes "main"-Verzeichnis liefert eine einzige valide Kette,
      UNABHAENGIG von der Outbox-Dateireihenfolge beim Merge.
  (b) Guard: append_to_outbox() nur ausserhalb des Hauptordners.
  (c) set_id ist Pflicht.
  (d) Ketten-Felder in der Producer-Payload werden abgewiesen.
  (e) Noop-Idempotenz + Inhalts-Konflikt in der Outbox.
  (f) consolidate_outbox() ohne Outbox-Verzeichnis -> leere Liste.
  (g) consolidate_outbox() ist idempotent bei einer bereits konsolidierten,
      aber (simuliert) nicht geloeschten Outbox-Datei.

Die bereits bestehende bench_live_replay_validator-Testabdeckung (siehe
test_bench_live_hashchain.py) + der Merge-Gate-Test aus W-SBL-Ledger-1
(test_welle_merge_ledger_gate.py) decken den Rest bereits ab -- keine
Dopplung (Panel-Sieger-Plan Aufgabe 6).
"""

import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import bench_live_schema as schema  # noqa: E402
import bench_live_record as record  # noqa: E402
import bench_live_replay_validator as replay_validator  # noqa: E402


def _finding(lauf_id, welle="W-OUTBOX-TST", datum="2026-07-24T00:00:00Z", **over):
    """Minimaler gueltiger finding_recorded-Umschlag (Producer-Payload OHNE
    event_hash/previous_event_hash), identisches Muster zu
    test_bench_live_hashchain.py::_finding."""
    ev = {
        "schema_version": schema.SCHEMA_VERSION,
        "event_type": "finding_recorded",
        "welle_id": welle,
        "event_id": schema.derive_event_id("finding_recorded", welle, extra=lauf_id),
        "datum": datum,
        "set": "ticket-9002",
        "lauf_id": lauf_id,
        "welle": welle,
        "aufgabe": "Outbox-Testlauf",
        "router": {"cli": "TestCLI", "modell": "test-modell"},
        "ausfuehrung": {"cli": "TestCLI", "modell": "test-modell",
                        "adapter": "scripts/backend_adapter.py"},
        "beobachtung": "Etwas Auffaelliges passierte.",
        "kandidaten": [{"kategorie": "prozess", "staerke": "hoch"}],
        "belege": ["log:outbox-test"],
        "gegenbeleg": "unknown",
        "wirkung": "Testfortschritt.",
        "status": "offen",
        "harness_version": "unknown",
        "zeit": "unknown",
    }
    ev.update(over)
    ev["event_status"] = schema.derive_event_status(ev)
    return ev


def _merge_outbox_files(*outbox_files, into_live_dir):
    """Simuliert den Git-Merge-Schritt: kopiert Outbox-Dateien aus
    verschiedenen 'Worktree'-Lagern in ein gemeinsames Ziel-Lager -- ohne
    Konflikt, weil die Dateinamen (set_id-event_id) kollisionsfrei sind."""
    target_outbox = into_live_dir / record.OUTBOX_DIRNAME
    target_outbox.mkdir(parents=True, exist_ok=True)
    for f in outbox_files:
        shutil.copy(f, target_outbox / Path(f).name)


# ===========================================================================
# (a) Zwei isolierte Worktrees -> eine valide Kette, reihenfolgen-unabhaengig
# ===========================================================================

def test_a_two_worktrees_consolidate_into_single_valid_chain(tmp_path):
    wt1 = tmp_path / "wt1"
    wt2 = tmp_path / "wt2"

    ev_a = _finding("RUN-A")
    ev_b = _finding("RUN-B")

    res_a = record.append_to_outbox(ev_a, live_dir=wt1, set_id="ticket-9004")
    res_b = record.append_to_outbox(ev_b, live_dir=wt2, set_id="ticket-9001")
    assert res_a.status == "queued"
    assert res_b.status == "queued"
    # Kollisionsfreie Dateinamen -- unterschiedliche Basenamen garantiert.
    assert Path(res_a.path).name != Path(res_b.path).name

    for order_label, (first, second) in (
        ("a-then-b", (res_a.path, res_b.path)),
        ("b-then-a", (res_b.path, res_a.path)),
    ):
        main_dir = tmp_path / ("main_" + order_label)
        _merge_outbox_files(first, second, into_live_dir=main_dir)

        results = record.consolidate_outbox(live_dir=main_dir)
        assert {r.status for r in results} == {"appended"}
        assert {r.event_id for r in results} == {ev_a["event_id"], ev_b["event_id"]}

        # Outbox nach erfolgreicher Konsolidierung leer.
        assert list((main_dir / record.OUTBOX_DIRNAME).glob("*.jsonl")) == []

        replay = replay_validator.replay(main_dir, cutover_count=0)
        assert replay.total_events == 2
        assert replay.hashed_events == 2
        assert replay.breaks == []


def test_a2_chain_content_identical_regardless_of_merge_order(tmp_path):
    """Dieselben zwei Ereignisse, in beiden Merge-Reihenfolgen konsolidiert,
    muessen im Lager BYTE-IDENTISCH landen (gleiche event_hash-Werte) --
    die deterministische Sortierung (datum, event_id) in consolidate_outbox
    entkoppelt die Ketten-Reihenfolge von der zufaelligen Dateisystem-/
    Merge-Scan-Reihenfolge."""
    wt1 = tmp_path / "wt1"
    wt2 = tmp_path / "wt2"
    ev_a = _finding("RUN-X")
    ev_b = _finding("RUN-Y")
    res_a = record.append_to_outbox(ev_a, live_dir=wt1, set_id="ticket-9004")
    res_b = record.append_to_outbox(ev_b, live_dir=wt2, set_id="ticket-9001")

    main1 = tmp_path / "main1"
    _merge_outbox_files(res_a.path, res_b.path, into_live_dir=main1)
    record.consolidate_outbox(live_dir=main1)

    main2 = tmp_path / "main2"
    _merge_outbox_files(res_b.path, res_a.path, into_live_dir=main2)
    record.consolidate_outbox(live_dir=main2)

    def _month_lines(live_dir):
        files = sorted(p for p in live_dir.glob("*.jsonl"))
        lines = []
        for p in files:
            lines.extend(l for l in p.read_text(encoding="utf-8").splitlines() if l.strip())
        return sorted(lines)

    assert _month_lines(main1) == _month_lines(main2)


# ===========================================================================
# (b) Guard: append_to_outbox() nur ausserhalb des Hauptordners
# ===========================================================================

def test_b_append_to_outbox_refuses_from_hauptordner(tmp_path, monkeypatch):
    monkeypatch.setattr(record, "is_hauptordner", lambda: True)
    with pytest.raises(ValueError, match="NUR fuer Set-Worktrees"):
        record.append_to_outbox(_finding("RUN-C"), live_dir=tmp_path, set_id="ticket-9004")
    # Nichts geschrieben.
    assert not (tmp_path / record.OUTBOX_DIRNAME).exists()


# ===========================================================================
# (c) set_id ist Pflicht
# ===========================================================================

def test_c_append_to_outbox_requires_set_id(tmp_path):
    with pytest.raises(ValueError, match="set_id"):
        record.append_to_outbox(_finding("RUN-D"), live_dir=tmp_path, set_id=None)
    with pytest.raises(ValueError, match="set_id"):
        record.append_to_outbox(_finding("RUN-D"), live_dir=tmp_path, set_id="")


# ===========================================================================
# (d) Ketten-Felder in der Producer-Payload werden abgewiesen
# ===========================================================================

def test_d_append_to_outbox_rejects_hash_chain_fields_in_payload(tmp_path):
    ev = _finding("RUN-E")
    ev["event_hash"] = "a" * 64
    ev["previous_event_hash"] = None
    with pytest.raises(ValueError, match="event_hash"):
        record.append_to_outbox(ev, live_dir=tmp_path, set_id="ticket-9004")


# ===========================================================================
# (e) Noop-Idempotenz + Inhalts-Konflikt in der Outbox
# ===========================================================================

def test_e_append_to_outbox_noop_on_identical_retry(tmp_path):
    ev = _finding("RUN-F")
    r1 = record.append_to_outbox(ev, live_dir=tmp_path, set_id="ticket-9004")
    r2 = record.append_to_outbox(dict(ev), live_dir=tmp_path, set_id="ticket-9004")
    assert r1.status == "queued"
    assert r2.status == "noop"
    assert r1.path == r2.path


def test_e2_append_to_outbox_conflict_on_different_content(tmp_path):
    ev = _finding("RUN-G")
    record.append_to_outbox(ev, live_dir=tmp_path, set_id="ticket-9004")
    ev2 = _finding("RUN-G")
    ev2["beobachtung"] = "Etwas ANDERES passierte."
    with pytest.raises(ValueError, match="anderem Inhalt"):
        record.append_to_outbox(ev2, live_dir=tmp_path, set_id="ticket-9004")


# ===========================================================================
# (f) consolidate_outbox() ohne Outbox-Verzeichnis -> leere Liste
# ===========================================================================

def test_f_consolidate_outbox_no_outbox_dir_returns_empty(tmp_path):
    assert record.consolidate_outbox(live_dir=tmp_path) == []


# ===========================================================================
# (g) consolidate_outbox() idempotent bei simuliertem Teil-Absturz
# ===========================================================================

def test_g_consolidate_outbox_idempotent_after_partial_crash(tmp_path):
    wt1 = tmp_path / "wt1"
    main_dir = tmp_path / "main"
    ev = _finding("RUN-H")
    res = record.append_to_outbox(ev, live_dir=wt1, set_id="ticket-9004")

    outbox_file = main_dir / record.OUTBOX_DIRNAME / Path(res.path).name
    outbox_file.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(res.path, outbox_file)

    first = record.consolidate_outbox(live_dir=main_dir)
    assert [r.status for r in first] == ["appended"]

    # Simuliert einen Absturz NACH dem echten append_event, aber VOR dem
    # Loeschen der Outbox-Datei -- die Datei liegt erneut vor.
    shutil.copy(res.path, outbox_file)
    second = record.consolidate_outbox(live_dir=main_dir)
    assert [r.status for r in second] == ["noop"]
    assert not outbox_file.exists()

    replay = replay_validator.replay(main_dir, cutover_count=0)
    assert replay.total_events == 1
    assert replay.breaks == []


# ===========================================================================
# (h) Beschaedigte Outbox-Zeile (Schema-Verstoss) wird VOR dem Sortieren
#     abgewiesen -- fail-closed, kein stiller Sortier-Default.
# ===========================================================================

def test_h_consolidate_outbox_rejects_schema_broken_entry(tmp_path):
    main_dir = tmp_path / "main"
    outbox = main_dir / record.OUTBOX_DIRNAME
    outbox.mkdir(parents=True)
    broken = dict(_finding("RUN-BROKEN"))
    del broken["datum"]
    (outbox / "ticket-9004-broken.jsonl").write_text(
        __import__("json").dumps(broken), encoding="utf-8")

    with pytest.raises(ValueError, match="Schema-Verstoss"):
        record.consolidate_outbox(live_dir=main_dir)
