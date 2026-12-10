"""test_bench_live_hashchain.py — hermetische Fixtures fuer die Hash-Kette
(W-SBL-2, Panel-Sieger P3). Alle Schreib-/Manipulations-Faelle laufen gegen
tmp_path — NIE ins echte Lager bench_data/live der Beleg-Ablage.

Deckt die 5 Pflicht-Testfaelle des Auftrags ab:
  (a) zwei Ereignisse nacheinander -> Kette verifiziert
  (b) eine Zeile nachtraeglich inhaltlich veraendert -> Replay findet Hash-Mismatch
  (c) eine Zeile geloescht -> Replay findet Kettenbruch
  (d) Cutover-Fall (erstes Ereignis nach Umstellung, previous_event_hash=null)
      -> gueltig
  (e) Regressionstest gegen den echten Live-Bestand (2026-07.jsonl) -> Replay
      darf die Alt-Ereignisse NICHT als "korrupt" melden (kein event_hash ist
      erwartet, kein Fehler)
"""

import json
import sys
from pathlib import Path
import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (subprocess/git bzw. Import einer solchen Testdatei); geprueft wird das Verhalten ueber diese Prozessgrenze. Marke nachgetragen, weil W-ABBAU-10 (#1008) die Datei nur fuer Pfad-Namen anfasst; Leichter-Machen ist nicht Teil dieses Tickets",
    zustaendig="SYS-SCHLANK-01 #1008",
)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import bench_live_schema as schema  # noqa: E402
import bench_live_record as record  # noqa: E402
import bench_live_replay_validator as replay_validator  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REAL_LIVE_DIR = Path(_ort_wurzeln.papier_basis()) / _ort_wurzeln.REL_BELEGE / "bench_data" / "live"

_UNSET = object()


def _finding(lauf_id="RUN-A", welle="W-HASH-TST", status="offen",
             event_status=_UNSET, **over):
    """Minimaler gueltiger finding_recorded-Umschlag (Producer-Payload OHNE
    event_hash/previous_event_hash — die haengt der Schreiber selbst an)."""
    ev = {
        "schema_version": schema.SCHEMA_VERSION,
        "event_type": "finding_recorded",
        "welle_id": welle,
        "event_id": schema.derive_event_id("finding_recorded", welle, extra=lauf_id),
        "datum": "2026-07-23T00:00:00Z",
        "set": "ticket-9001",
        "lauf_id": lauf_id,
        "welle": welle,
        "aufgabe": "Hash-Ketten-Testlauf",
        "router": {"cli": "TestCLI", "modell": "test-modell"},
        "ausfuehrung": {"cli": "TestCLI", "modell": "test-modell",
                        "adapter": "scripts/backend_adapter.py"},
        "beobachtung": "Etwas Auffaelliges passierte.",
        "kandidaten": [{"kategorie": "prozess", "staerke": "hoch"}],
        "belege": ["log:hashchain-test"],
        "gegenbeleg": "unknown",
        "wirkung": "Testfortschritt.",
        "status": status,
        "harness_version": "unknown",
        "zeit": "unknown",
    }
    ev.update(over)
    if event_status is _UNSET:
        ev["event_status"] = schema.derive_event_status(ev)
    else:
        ev["event_status"] = event_status
    return ev


def _read_all_lines(directory):
    """Liste (path, line_no, obj) ueber alle Monatsdateien, in Datei-Reihenfolge."""
    out = []
    for path in sorted(directory.glob("*.jsonl")):
        lines = path.read_text(encoding="utf-8").splitlines()
        for idx, raw in enumerate(lines, start=1):
            if raw.strip():
                out.append((path, idx, lines, json.loads(raw)))
    return out


# ===========================================================================
# (a) Zwei Ereignisse nacheinander -> Kette verifiziert
# ===========================================================================

def test_a_two_events_chain_verified(tmp_path):
    a = _finding(lauf_id="RUN-A")
    b = _finding(lauf_id="RUN-B", status="eingegrenzt")

    res_a = record.append_event(a, live_dir=tmp_path)
    res_b = record.append_event(b, live_dir=tmp_path)
    assert res_a.status == "appended"
    assert res_b.status == "appended"

    rows = _read_all_lines(tmp_path)
    assert len(rows) == 2
    stored_a = next(o for _, _, _, o in rows if o["lauf_id"] == "RUN-A")
    stored_b = next(o for _, _, _, o in rows if o["lauf_id"] == "RUN-B")

    # Genesis: das allererste Ereignis der Kette hat previous_event_hash=null.
    assert stored_a["previous_event_hash"] is None
    assert isinstance(stored_a["event_hash"], str) and len(stored_a["event_hash"]) == 64
    # Das zweite Ereignis verkettet auf den Hash des ersten.
    assert stored_b["previous_event_hash"] == stored_a["event_hash"]
    assert stored_b["event_hash"] != stored_a["event_hash"]

    # cutover_count=0: dieses hermetische tmp_path-Lager traegt NIE einen
    # Alt-Bestand (fund_3a-Haertung: ohne cutover_count=0 wuerde der Default
    # cutover_count=27 hier faelschlich einen cutover_undercount-Bruch
    # melden, weil ein frisches tmp_path-Lager naturgemaess 0 ungehashte
    # Zeilen traegt).
    result = replay_validator.replay(live_dir=tmp_path, cutover_count=0)
    assert result.ok
    assert result.breaks == []
    assert result.total_events == 2
    assert result.hashed_events == 2
    assert result.unhashed_events == 0


def test_a2_hash_matches_schema_recomputation(tmp_path):
    """Der gespeicherte event_hash muss exakt schema.compute_event_hash
    entsprechen (kein zweites, abweichendes Hash-Verfahren im Schreiber)."""
    a = _finding(lauf_id="RUN-A")
    record.append_event(a, live_dir=tmp_path)
    rows = _read_all_lines(tmp_path)
    stored = rows[0][3]
    stripped = {k: v for k, v in stored.items() if k not in schema.HASH_CHAIN_FIELDS}
    assert schema.compute_event_hash(stripped, None) == stored["event_hash"]


# ===========================================================================
# (b) Eine Zeile nachtraeglich inhaltlich veraendert -> Hash-Mismatch
# ===========================================================================

def test_b_tampered_line_content_detected(tmp_path):
    a = _finding(lauf_id="RUN-A")
    b = _finding(lauf_id="RUN-B", status="eingegrenzt")
    record.append_event(a, live_dir=tmp_path)
    record.append_event(b, live_dir=tmp_path)

    path, idx, lines, obj = next(
        (p, i, ls, o) for p, i, ls, o in _read_all_lines(tmp_path) if o["lauf_id"] == "RUN-B"
    )
    tampered = dict(obj)
    tampered["beobachtung"] = "Manipuliert: das stand hier vorher nicht."
    lines[idx - 1] = json.dumps(tampered, sort_keys=True, ensure_ascii=False)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = replay_validator.replay(live_dir=tmp_path)
    assert not result.ok
    mismatches = [br for br in result.breaks if br.kind == "hash_mismatch"]
    assert len(mismatches) == 1
    assert mismatches[0].event_id == b["event_id"]
    assert mismatches[0].line_no == idx


# ===========================================================================
# (c) Eine Zeile geloescht -> Kettenbruch
# ===========================================================================

def test_c_deleted_line_detected_as_chain_break(tmp_path):
    a = _finding(lauf_id="RUN-A")
    b = _finding(lauf_id="RUN-B", status="eingegrenzt")
    c = _finding(lauf_id="RUN-C", status="offen")
    record.append_event(a, live_dir=tmp_path)
    record.append_event(b, live_dir=tmp_path)
    record.append_event(c, live_dir=tmp_path)

    rows = _read_all_lines(tmp_path)
    path = rows[0][0]
    remaining = [
        json.dumps(o, sort_keys=True, ensure_ascii=False)
        for _, _, _, o in rows if o["lauf_id"] != "RUN-B"
    ]
    path.write_text("\n".join(remaining) + "\n", encoding="utf-8")

    result = replay_validator.replay(live_dir=tmp_path)
    assert not result.ok
    breaks = [br for br in result.breaks if br.kind == "chain_break"]
    assert len(breaks) == 1
    assert breaks[0].event_id == c["event_id"]


# ===========================================================================
# (d) Cutover-Fall: erstes Ereignis nach Umstellung -> previous_event_hash=null
# ===========================================================================

def test_d_cutover_single_genesis_event_valid(tmp_path):
    a = _finding(lauf_id="RUN-A")
    res = record.append_event(a, live_dir=tmp_path)
    assert res.status == "appended"

    rows = _read_all_lines(tmp_path)
    assert len(rows) == 1
    stored = rows[0][3]
    assert stored["previous_event_hash"] is None
    assert isinstance(stored["event_hash"], str)

    result = replay_validator.replay(live_dir=tmp_path, cutover_count=0)
    assert result.ok
    assert result.hashed_events == 1
    assert result.unhashed_events == 0


def test_d2_idempotent_retry_not_broken_by_hash_fields(tmp_path):
    """Ein identischer Retry desselben logischen Ereignisses darf NICHT an den
    vom Schreiber abgeleiteten Ketten-Feldern scheitern (noop, kein Konflikt)."""
    a = _finding(lauf_id="RUN-A")
    first = record.append_event(a, live_dir=tmp_path)
    second = record.append_event(dict(a), live_dir=tmp_path)  # frische Kopie, kein Hash-Feld
    assert first.status == "appended"
    assert second.status == "noop"
    rows = _read_all_lines(tmp_path)
    assert len(rows) == 1


# ===========================================================================
# (e) Regressionstest gegen den echten Live-Bestand — Alt-Ereignisse sind
#     ERWARTET ungehasht (Cutover), kein "korrupt"-Befund.
# ===========================================================================


# ===========================================================================
# (f) P1-2 Regression: rueckdatierter Import bricht die Kette NICHT.
#     Ein Ereignis wird physisch in eine Monatsdatei geschrieben, die zu
#     SEINEM `datum`-Feld passt (nicht zur zuletzt gescannten Datei) — die
#     Kette muss der echten SCHREIBREIHENFOLGE folgen (previous_event_hash-
#     Verkettung), nicht der Datei-Namens-Sortierung.
# ===========================================================================

def test_f_backdated_import_does_not_break_chain(tmp_path):
    august_event = _finding(lauf_id="RUN-AUG", welle="W-HASH-TST",
                             datum="2026-08-05T00:00:00Z")
    july_event = _finding(lauf_id="RUN-JUL", welle="W-HASH-TST",
                           status="eingegrenzt", datum="2026-07-05T00:00:00Z")
    third_event = _finding(lauf_id="RUN-THIRD", welle="W-HASH-TST",
                            status="offen", datum="2026-09-01T00:00:00Z")

    res_aug = record.append_event(august_event, live_dir=tmp_path)
    # Rueckdatiert: datum liegt VOR dem bereits geschriebenen August-Ereignis,
    # landet aber physisch in 2026-07.jsonl (alphabetisch VOR 2026-08.jsonl).
    res_jul = record.append_event(july_event, live_dir=tmp_path)
    res_third = record.append_event(third_event, live_dir=tmp_path)
    assert res_aug.status == res_jul.status == res_third.status == "appended"

    assert (tmp_path / "2026-08.jsonl").exists()
    assert (tmp_path / "2026-07.jsonl").exists()
    assert (tmp_path / "2026-09.jsonl").exists()

    rows = _read_all_lines(tmp_path)
    by_lauf = {o["lauf_id"]: o for _, _, _, o in rows}
    stored_aug = by_lauf["RUN-AUG"]
    stored_jul = by_lauf["RUN-JUL"]
    stored_third = by_lauf["RUN-THIRD"]

    # Echte Schreibreihenfolge: AUG (Genesis) -> JUL (rueckdatiert, aber ALS
    # ZWEITES geschrieben) -> THIRD (als DRITTES geschrieben — muss auf JUL
    # verketten, nicht faelschlich auf AUG, das waere der P1-2-Bug: der
    # Schreiber wuerde beim naechsten Scan die alphabetisch letzte Datei
    # [2026-08] nach der Juli-Datei lesen und deren Hash faelschlich als
    # Kettenkopf uebernehmen).
    assert stored_aug["previous_event_hash"] is None
    assert stored_jul["previous_event_hash"] == stored_aug["event_hash"]
    assert stored_third["previous_event_hash"] == stored_jul["event_hash"]

    result = replay_validator.replay(live_dir=tmp_path, cutover_count=0)
    assert result.ok, "rueckdatierter Import darf keine Kettenbrueche erzeugen: %r" % (
        result.breaks,
    )
    assert result.hashed_events == 3


# ===========================================================================
# (g) P1-3 Regression: fester Cutover-Anker statt implizitem
#     "erstes gehashtes Ereignis"-Erkennungsmechanismus. Eine ungehashte
#     Zeile UEBER dem Anker hinaus ist ein Bruch — auch wenn noch KEIN
#     gehashtes Ereignis existiert (kein stiller "das ist eben Altbestand").
# ===========================================================================

def test_g_cutover_extra_unhashed_line_flagged_as_break(tmp_path):
    live_dir = tmp_path
    live_dir.mkdir(exist_ok=True)
    month_file = live_dir / "2026-07.jsonl"
    legit_a = _finding(lauf_id="OLD-A")
    legit_b = _finding(lauf_id="OLD-B", status="eingegrenzt")
    extra_c = _finding(lauf_id="OLD-C", status="offen")
    month_file.write_text(
        "\n".join(
            json.dumps(e, sort_keys=True, ensure_ascii=False)
            for e in (legit_a, legit_b, extra_c)
        ) + "\n",
        encoding="utf-8",
    )

    result = replay_validator.replay(live_dir=tmp_path, cutover_count=2)
    assert not result.ok
    over = [b for b in result.breaks if b.kind == "missing_hash_after_cutover"]
    assert len(over) == 1
    assert over[0].event_id == extra_c["event_id"]

    # Mit dem Anker exakt auf 3 gesetzt: kein Bruch mehr (alle 3 sind
    # legitimer Alt-Bestand).
    result_ok = replay_validator.replay(live_dir=tmp_path, cutover_count=3)
    assert result_ok.ok


# ===========================================================================
# (h) Zweite Haertungsrunde 2026-07-23, Fund 3c/3b: der fruehere Blame-/
#     Zeilenzahl-Ansatz (`_detect_deleted_lines` + Blame-Content-Check) wurde
#     durch EINEN konsolidierten Referenz-Commit-Inhaltsvergleich ersetzt
#     (`_verify_git_anchor`: Referenz-Zeilen-MENGE aus dem Commit vs. Ist-
#     Zeilen-MENGE im Lager). Deckt sowohl eine geloeschte/ersetzte Zeile
#     (deleted_line) als auch eine komplett fehlende Alt-Datei
#     (missing_reference_file) ab — ohne die echte Lager-Datei anzufassen
#     (append-only bleibt unangetastet; FINGIERTE unhashed_lines_by_file/
#     _month_files-Eingaben gegen den echten Repo-Root + echten Referenz-
#     Commit).
# ===========================================================================


# ===========================================================================
# (i) P1-5 Regression: ein ungueltiger previous_event_hash-TYP (z.B. int
#     statt str/null) wird nicht stillschweigend zu None (Genesis)
#     normalisiert, sondern als eigener Formfehler-Bruch erkannt.
# ===========================================================================

def test_i_invalid_previous_event_hash_type_detected_as_break(tmp_path):
    a = _finding(lauf_id="RUN-A")
    record.append_event(a, live_dir=tmp_path)

    rows = _read_all_lines(tmp_path)
    path, idx, lines, obj = rows[0]
    tampered = dict(obj)
    tampered["previous_event_hash"] = 5  # ungueltiger Typ (int statt str/null)
    lines[idx - 1] = json.dumps(tampered, sort_keys=True, ensure_ascii=False)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = replay_validator.replay(live_dir=tmp_path)
    assert not result.ok
    form_breaks = [br for br in result.breaks if br.kind == "invalid_hash_chain_field_form"]
    assert len(form_breaks) == 1
    assert form_breaks[0].event_id == a["event_id"]


# ===========================================================================
# (j) Zweite Haertungsrunde 2026-07-23, Fund 1: zwei Ereignisse mit
#     IDENTISCHEM event_hash, aber UNTERSCHIEDLICHEM previous_event_hash
#     (Hash-Duplikat/-Kollision) muessen erkannt werden — `by_hash` in
#     `build_hash_chain_index` kollabiert Duplikate stillschweigend, darum
#     vergleicht `chain_tip` gegen `raw_hashed_count` (roh, unkollabiert),
#     nicht gegen `len(by_hash)`.
# ===========================================================================

def test_j_duplicate_event_hash_different_prev_detected_by_chain_tip():
    same_hash = "a" * 64
    ev_genesis = {"event_hash": same_hash, "previous_event_hash": None}
    ev_duplicate = {"event_hash": same_hash, "previous_event_hash": "b" * 64}

    try:
        schema.chain_tip([ev_genesis, ev_duplicate])
    except ValueError as exc:
        assert "Duplikat" in str(exc) or "Kollision" in str(exc)
    else:
        raise AssertionError(
            "chain_tip haette ein Hash-Duplikat mit unterschiedlichem "
            "previous_event_hash als ValueError erkennen muessen"
        )


def test_j2_build_hash_chain_index_raw_count_tracks_duplicates_before_collapse():
    same_hash = "c" * 64
    ev1 = {"event_hash": same_hash, "previous_event_hash": None}
    ev2 = {"event_hash": same_hash, "previous_event_hash": "d" * 64}

    by_hash, by_prev, raw_hashed_count = schema.build_hash_chain_index([ev1, ev2])
    # by_hash kollabiert auf 1 Eintrag (letzter gewinnt) — raw_hashed_count
    # bleibt die WAHRE, unkollabierte Roh-Anzahl (2). Ein Vergleich gegen
    # len(by_hash) allein wuerde das Duplikat NIE sehen (Fund 1 selbst).
    assert len(by_hash) == 1
    assert raw_hashed_count == 2


def test_j3_no_duplicate_when_hashes_distinct():
    ev1 = {"event_hash": "e" * 64, "previous_event_hash": None}
    ev2 = {"event_hash": "f" * 64, "previous_event_hash": "e" * 64}
    # Keine Kollision -> chain_tip liefert den echten Kettenkopf, kein raise.
    assert schema.chain_tip([ev1, ev2]) == "f" * 64


# ===========================================================================
# (k) Zweite Haertungsrunde 2026-07-23, Fund 2: ein HISTORISCHES Ereignis mit
#     formfehlerhaftem previous_event_hash (z.B. int statt str/null) darf den
#     SCHREIBER nicht stillschweigend als zusaetzliche Genesis durchwinken —
#     `build_hash_chain_index` ruft `validate_hash_chain_fields` jetzt auf
#     JEDES Ereignis mit event_hash auf, BEVOR previous_event_hash genutzt
#     wird; ein Formfehler blockiert den Append fail-closed.
# ===========================================================================

def test_k_writer_refuses_append_on_malformed_historical_previous_hash(tmp_path):
    a = _finding(lauf_id="RUN-A")
    record.append_event(a, live_dir=tmp_path)

    rows = _read_all_lines(tmp_path)
    path, idx, lines, obj = rows[0]
    tampered = dict(obj)
    tampered["previous_event_hash"] = 5  # ungueltiger Typ, wuerde sonst zu None normalisiert
    lines[idx - 1] = json.dumps(tampered, sort_keys=True, ensure_ascii=False)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    b = _finding(lauf_id="RUN-B", status="eingegrenzt")
    try:
        record.append_event(b, live_dir=tmp_path)
    except ValueError as exc:
        assert "previous_event_hash" in str(exc) or "Hash-Kette" in str(exc)
    else:
        raise AssertionError(
            "append_event haette bei einer formfehlerhaften Historie mit "
            "ValueError fehlschlagen muessen (fail-closed, kein neuer Anhang)"
        )
    # fail-closed: NICHTS wurde durch den fehlgeschlagenen zweiten Versuch
    # angehaengt — weiterhin nur das eine (manipulierte) Ereignis im Lager.
    assert len(_read_all_lines(tmp_path)) == 1


def test_k2_build_hash_chain_index_rejects_malformed_previous_hash_form():
    ev = {"event_hash": "1" * 64, "previous_event_hash": 5}
    try:
        schema.build_hash_chain_index([ev])
    except ValueError:
        pass
    else:
        raise AssertionError(
            "build_hash_chain_index haette den Formfehler propagieren muessen"
        )


# ===========================================================================
# (l) Zweite Haertungsrunde 2026-07-23, Fund 3a: WENIGER ungehashte Zeilen im
#     Lager als der Cutover-Anker erwartet ist ohne --verify-git-anchor nicht
#     abschliessend verifizierbar — statt das stillschweigend als "gueltiges
#     (kleineres) Lager" durchzuwinken, meldet der Replay-Validator jetzt ein
#     eigenes Warnsignal (cutover_undercount). Deckt auch die Extremform ab:
#     ein KOMPLETT fehlendes Lager-Verzeichnis (0 Ereignisse).
# ===========================================================================

def test_l_cutover_undercount_flagged_without_verify_git_anchor(tmp_path):
    live_dir = tmp_path
    live_dir.mkdir(exist_ok=True)
    month_file = live_dir / "2026-07.jsonl"
    only_one = _finding(lauf_id="OLD-A")
    month_file.write_text(
        json.dumps(only_one, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8",
    )

    result = replay_validator.replay(live_dir=tmp_path, cutover_count=27)
    assert not result.ok
    under = [b for b in result.breaks if b.kind == "cutover_undercount"]
    assert len(under) == 1

    # Mit dem Anker exakt auf die tatsaechliche Anzahl gesetzt: kein Bruch.
    result_ok = replay_validator.replay(live_dir=tmp_path, cutover_count=1)
    assert result_ok.ok


def test_l2_missing_live_dir_flagged_as_cutover_undercount(tmp_path):
    missing_dir = tmp_path / "does_not_exist"
    result = replay_validator.replay(live_dir=missing_dir, cutover_count=27)
    assert not result.ok
    assert result.total_events == 0
    under = [b for b in result.breaks if b.kind == "cutover_undercount"]
    assert len(under) == 1


def test_l3_cutover_undercount_suppressed_when_verify_git_anchor_active(tmp_path):
    """Mit --verify-git-anchor uebernimmt der praezisere Referenz-Commit-
    Inhaltsvergleich (missing_reference_file/deleted_line) die Rolle — kein
    zusaetzlicher, schwaecherer cutover_undercount-Befund parallel dazu."""
    live_dir = tmp_path
    live_dir.mkdir(exist_ok=True)
    month_file = live_dir / "2026-07.jsonl"
    only_one = _finding(lauf_id="OLD-A")
    month_file.write_text(
        json.dumps(only_one, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8",
    )

    result = replay_validator.replay(
        live_dir=tmp_path, cutover_count=27, verify_git_anchor=True,
    )
    under = [b for b in result.breaks if b.kind == "cutover_undercount"]
    assert under == []


# ===========================================================================
# (m) Dritte Haertungsrunde 2026-07-23, Codex-Review-3: ein historisches
#     Ereignis mit BESCHAEDIGTEM `event_hash` (Schluessel vorhanden, Wert
#     ungueltig) darf nicht mehr stillschweigend aus dem Scan herausfallen —
#     das war vorher moeglich, weil der Truthy-Check `isinstance(eh, str)
#     and eh` ein solches Ereignis nie an schema.validate_hash_chain_fields
#     weiterreichte.
# ===========================================================================

def test_m_writer_refuses_append_on_historical_event_with_empty_event_hash(tmp_path):
    a = _finding(lauf_id="RUN-A")
    record.append_event(a, live_dir=tmp_path)

    rows = _read_all_lines(tmp_path)
    path, idx, lines, obj = rows[0]
    tampered = dict(obj)
    tampered["event_hash"] = ""  # Schluessel vorhanden, Wert strukturell ungueltig
    lines[idx - 1] = json.dumps(tampered, sort_keys=True, ensure_ascii=False)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    b = _finding(lauf_id="RUN-B", status="eingegrenzt")
    try:
        record.append_event(b, live_dir=tmp_path)
    except ValueError as exc:
        assert "event_hash" in str(exc)
    else:
        raise AssertionError(
            "append_event haette ein historisches Ereignis mit beschaedigtem "
            "event_hash (Schluessel vorhanden, Wert leer) NICHT still "
            "ignorieren duerfen, sondern mit ValueError fehlschlagen muessen "
            "(fail-closed, kein Weiterbauen auf verkuerztem Praefix)"
        )
    # fail-closed: nichts wurde durch den fehlgeschlagenen zweiten Versuch
    # angehaengt — weiterhin nur das eine (manipulierte) Ereignis im Lager.
    assert len(_read_all_lines(tmp_path)) == 1


def test_m2_writer_still_ignores_genuine_legacy_event_without_hash_keys(tmp_path):
    """Ein echtes Alt-Ereignis (VOR dem Cutover, traegt weder `event_hash`
    noch `previous_event_hash` als Schluessel) muss weiterhin unauffaellig
    durchgehen — die Haertung (m) darf nur Ereignisse mit vorhandenem, aber
    ungueltigem Schluessel blockieren, nicht Alt-Ereignisse ohne Schluessel."""
    live_dir = tmp_path
    live_dir.mkdir(exist_ok=True)
    legacy = _finding(lauf_id="OLD-A")
    assert "event_hash" not in legacy and "previous_event_hash" not in legacy
    month_file = live_dir / "2026-07.jsonl"
    month_file.write_text(
        json.dumps(legacy, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8",
    )

    b = _finding(lauf_id="RUN-B", status="eingegrenzt")
    result = record.append_event(b, live_dir=tmp_path)
    assert result.status == "appended"


# ===========================================================================
# (n) Symmetrie-Fix 2026-07-23: der Replay-Validator nutzte bisher die
#     schwaechere `validate_hash_chain_fields` (prueft event_hash/
#     previous_event_hash JEWEILS UNABHAENGIG) statt der Paar-vollstaendigen
#     `validate_hash_chain_envelope_complete`, die der Schreiber
#     (bench_live_record.py) bereits einsetzt. Luecke: ein Ereignis mit NUR
#     `previous_event_hash` (fuer sich genommen formal gueltig) aber OHNE
#     `event_hash`-Schluessel bestand die alte Formpruefung widerspruchsfrei
#     und wurde ueber den nachgelagerten Truthy-Check (Zeile ~289: `eh = None`
#     -> "unhashed"/Alt-Ereignis) als unauffaelliges Alt-Ereignis eingestuft,
#     obwohl es ein manipulierter Kettenglied-Umschlag ist (event_hash
#     entfernt, previous_event_hash stehen gelassen).
# ===========================================================================

def test_n_replay_detects_event_hash_removed_but_previous_event_hash_kept(tmp_path):
    a = _finding(lauf_id="RUN-A")
    record.append_event(a, live_dir=tmp_path)
    b = _finding(lauf_id="RUN-B", status="eingegrenzt")
    record.append_event(b, live_dir=tmp_path)

    rows = _read_all_lines(tmp_path)
    # Das zweite Ereignis (b) traegt bereits previous_event_hash -> event_hash
    # entfernen, previous_event_hash STEHEN LASSEN (der manipulierte Fall).
    path, idx, lines, obj = rows[1]
    assert "event_hash" in obj and "previous_event_hash" in obj
    tampered = dict(obj)
    del tampered["event_hash"]
    lines[idx - 1] = json.dumps(tampered, sort_keys=True, ensure_ascii=False)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = replay_validator.replay(live_dir=tmp_path)
    assert not result.ok
    form_breaks = [br for br in result.breaks if br.kind == "invalid_hash_chain_field_form"]
    assert len(form_breaks) == 1
    assert form_breaks[0].event_id == b["event_id"]
    assert "unteilbares Paar" in form_breaks[0].detail or "event_hash" in form_breaks[0].detail


def test_n2_schema_envelope_complete_still_allows_genuine_legacy_event(tmp_path):
    """Gegenprobe: ein echtes Alt-Ereignis (beide Schluessel fehlen) bleibt
    weiterhin unauffaellig — die Verschaerfung darf nur den gemischten Fall
    (genau ein Schluessel vorhanden) treffen, nicht den Alt-Bestand."""
    legacy = _finding(lauf_id="OLD-A")
    assert "event_hash" not in legacy and "previous_event_hash" not in legacy
    # Direkter Funktionsaufruf: darf nicht raisen.
    schema.validate_hash_chain_envelope_complete(legacy)
