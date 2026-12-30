"""Agy E1/E3: native sanitized replays, no real agy/model invocation.
Affected: cli_adapter.py, this file, agy_A/B.jsonl, test_mw9_e1_e3.py,
10b_cli_adapter.md. Read-only consumers: build.run_adapter, adapter_puls.
necessity: muss. Replay timeout=10s inherited from lauf: hung-child guard.
V5: load probe belongs to landing; no landing/parallel workers in this brief.
Synthetic cases below derive from native streams, not native failure captures.
"""
import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import cli_adapter
from test_mw9_e1_e3 import lauf as _shared_lauf, _prozessgrenze

FIX = Path(__file__).parent / "fixtures" / "mw9_e1"
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Real replay pipe, adapter entry and build consumer.",
    zustaendig="Ticket #2657")


@pytest.fixture(name="lauf")
def _replay_lauf(monkeypatch, tmp_path):
    return _shared_lauf.__wrapped__(monkeypatch, tmp_path)


def _rows(fall="B"):
    return [json.loads(z) for z in (FIX / f"agy_{fall}.jsonl").read_text(
        encoding="utf-8").splitlines()]


def _expected(rows):
    # Independent native oracle: first observed step, last native state, Path only.
    calls = {}
    for row in rows:
        su = row.get("step_update", {})
        if su.get("step_type") != "tool" or type(su.get("step_index")) is not int:
            continue
        index = su["step_index"]
        calls[index] = {"id": f"schritt-{index}", "name": su["tool_name"],
                        "status": {"ACTIVE": "offen", "DONE": "ok", "ERROR": "fehler"}[su["state"]],
                        "pfade": [su["tool_info"]["parameters"]["Path"]]
                        if "Path" in su["tool_info"]["parameters"] else []}
    changed = {}
    for call in calls.values():
        if call["name"] == "edit_file" and call["status"] == "ok":
            for path in call["pfade"]:
                changed.setdefault(path, {"pfad": path, "quelle": call["id"],
                                          "beleg": "werkzeug_abschluss"})
    return list(calls.values()), list(changed.values())


def _assert_facts(meta, rows, reason="SUCCESS"):
    calls, changed = _expected(rows)
    assert meta.get("werkzeug_aufrufe") == calls
    assert meta.get("geaenderte_dateien") == changed
    assert meta.get("ende") == {"programm": "agy", "grund": reason}
    # Exact shape above excludes outputs, commands, contents and error texts.


@pytest.mark.parametrize("fall", ("A", "B"))
@pytest.mark.parametrize("via_build", (False, True))
def test_mitschnitt_nennt_werkzeug_und_aenderung(lauf, fall, via_build):
    rows = _rows(fall)
    assert _expected(rows)[1], "native fixture must contain confirmed writing"
    if via_build:
        result, err = lauf("agy", rows, via_build=True)
        assert result["run_status"] == "ok", err
        _assert_facts(result, rows)
    else:
        code, env, err = lauf("agy", rows, chunks=True, newline=False)
        assert code == 0 and env["meta"]["run_status"] == "ok", err
        assert env["raw_output"] == ("fertig.\n" if fall == "A" else "fertig\n")
        _assert_facts(env["meta"], rows)


@pytest.mark.parametrize("via_build", (False, True))
def test_fehler_nach_aenderung_zeigt_beides(lauf, via_build):
    # SYNTHETIC native-derived result failure after the real successful edit.
    rows = _rows()
    rows[-1]["result"].update(status="ERROR", error="synthetic failure after edit")
    if via_build:
        result, err = lauf("agy", rows, rc=9, via_build=True)
        assert result["run_status"] == "run_error", err
        assert result["abbruch_grund"] == "agy_result_error"
        _assert_facts(result, rows, "ERROR")
    else:
        code, env, err = lauf("agy", rows, rc=9)
        assert code == 1 and env["meta"]["run_status"] == "run_error", err
        assert env["meta"]["returncode"] == 9
        assert env["meta"]["abbruch_grund"] == "agy_result_error"
        _assert_facts(env["meta"], rows, "ERROR")


@pytest.mark.parametrize("art", ("lesen", "fehler", "offen", "shell", "kein_index",
                                  "bool_index", "text_index", "falscher_pfad",
                                  "falscher_typ", "nur_abschluss", "doppelt"))
def test_ohne_beleg_keine_aenderung(lauf, art):
    # SYNTHETIC: failed writing/pruefer capture does not exist; do not claim one.
    rows = _rows()
    edits = [r for r in rows if r.get("step_update", {}).get("tool_name") == "edit_file"]
    for row in edits:
        su = row["step_update"]
        if art == "lesen":
            su["tool_name"] = "read_file"
        elif art == "fehler" and su["state"] == "DONE":
            su["state"] = "ERROR"
        elif art == "shell":
            su["tool_name"] = "run_command"
            su["tool_info"]["parameters"]["CommandLine"] = "echo secret-content"
        elif art == "kein_index":
            su.pop("step_index")
        elif art == "bool_index":
            su["step_index"] = True
        elif art == "text_index":
            su["step_index"] = "9"
        elif art == "falscher_pfad":
            su["tool_info"]["parameters"] = {"path": "not-native.txt", "content": "secret-content"}
        elif art == "falscher_typ":
            su["step_type"] = "agent_response"
    if art == "offen":
        rows.remove(edits[-1])
    elif art == "nur_abschluss":
        rows.remove(edits[0])
    elif art == "doppelt":
        rows.insert(rows.index(edits[-1]) + 1, copy.deepcopy(edits[-1]))
    code, env, err = lauf("agy", rows)
    assert code == 0 and env["meta"]["run_status"] == "ok", err
    meta = env["meta"]
    if art in ("nur_abschluss", "doppelt"):
        _assert_facts(meta, rows)
    else:
        assert meta.get("geaenderte_dateien") == []
        assert meta.get("ende") == {"programm": "agy", "grund": "SUCCESS"}
        calls = meta["werkzeug_aufrufe"]
        if art in ("kein_index", "bool_index", "text_index", "falscher_typ"):
            assert all(c["name"] != "edit_file" for c in calls)
        else:
            edit = next(c for c in calls if c["id"] == "schritt-9")
            assert edit["status"] == ("offen" if art == "offen" else "fehler" if art == "fehler" else "ok")
            if art == "falscher_pfad":
                assert edit["pfade"] == []


@pytest.mark.parametrize("name", (
    "edit_file", "write_file", "write_to_file", "replace_file_content",
    "multi_replace_file_content", "notebook_edit", "sed_file"))
@pytest.mark.parametrize("state,mit_path", (
    ("DONE", True), ("DONE", False), ("ERROR", True), ("ERROR", False)))
def test_belegte_schreibnamen_zaehlen(lauf, name, state, mit_path):
    # SYNTHETIC native-derived: mutate the captured edit_file step, not a
    # native capture proving that every listed tool actually supplies Path.
    # Nearest: test_ohne_beleg_keine_aenderung only varies edit_file evidence;
    # this test catches dropped receipts for the other evidenced write names.
    rows = _rows()
    edits = [r["step_update"] for r in rows
             if r.get("step_update", {}).get("tool_name") == "edit_file"]
    path = edits[-1]["tool_info"]["parameters"]["Path"]
    for step in edits:
        step["tool_name"] = name
        step["tool_info"]["name"] = name
        if not mit_path:
            # Lowercase path is deliberately NOT the native Path field.
            step["tool_info"]["parameters"] = {"path": path}
        if step["state"] == "DONE":
            step["state"] = state
    code, env, err = lauf("agy", rows)
    meta = env["meta"]
    assert code == 0 and meta["run_status"] == "ok", err
    call = next(c for c in meta["werkzeug_aufrufe"] if c["id"] == "schritt-9")
    assert call == {"id": "schritt-9", "name": name,
                    "status": "ok" if state == "DONE" else "fehler",
                    "pfade": [path] if mit_path else []}
    expected = [{"pfad": path, "quelle": "schritt-9",
                 "beleg": "werkzeug_abschluss"}] if state == "DONE" and mit_path else []
    assert meta["geaenderte_dateien"] == expected
    if state == "DONE" and not mit_path:
        assert meta.get("werkzeug_fakten_luecke") == "schreibwerkzeug_ohne_pfad"
    else:
        assert "werkzeug_fakten_luecke" not in meta


@pytest.mark.parametrize("umgekehrt", (False, True))
def test_schritte_fremder_sitzung_bleiben_getrennt(lauf, umgekehrt):
    # SYNTHETIC native-derived: no capture proves mixed subagent streams exist.
    # Nearest: test_ohne_beleg_keine_aenderung[offen] has only one session;
    # only this case catches a foreign DONE confirming the main ACTIVE step.
    # Affected: _agy_fakten, this test, 10b_cli_adapter.md, agy_BAUBERICHT.md.
    # Read-only: _LaufFakten, build.run_adapter, shared replay, agy_B fixture.
    # Other production files/hooks/settings: empty. notwendigkeit: muss.
    rows = _rows()
    edits = [r for r in rows
             if r.get("step_update", {}).get("tool_name") == "edit_file"]
    active, done = copy.deepcopy(edits[0]), copy.deepcopy(edits[-1])
    main_sid = rows[0]["conversation_id"]
    foreign_sid = "synthetic-subagent"
    active["step_update"]["conversation_id"] = main_sid
    active["step_update"]["tool_info"]["parameters"] = {"Path": "A.txt"}
    done["step_update"]["conversation_id"] = foreign_sid
    done["step_update"]["tool_info"]["parameters"] = {"Path": "B.txt"}
    index = active["step_update"]["step_index"]
    assert done["step_update"]["step_index"] == index
    assert active["step_update"]["state"] == "ACTIVE"
    assert done["step_update"]["state"] == "DONE"
    rows = [r for r in rows if r not in edits]
    pair = [done, active] if umgekehrt else [active, done]
    rows[-1:-1] = pair  # init fixes main session before either tool order.
    code, env, err = lauf("agy", rows)
    assert code == 0 and env["meta"]["run_status"] == "ok", err
    main_id = f"schritt-{index}"
    foreign_id = f"{main_id}@{foreign_sid}"
    calls = [c for c in env["meta"]["werkzeug_aufrufe"]
             if c["name"] == "edit_file"]
    expected = [
        {"id": main_id, "name": "edit_file", "status": "offen", "pfade": ["A.txt"]},
        {"id": foreign_id, "name": "edit_file", "status": "ok", "pfade": ["B.txt"]},
    ]
    assert calls == (list(reversed(expected)) if umgekehrt else expected)
    assert env["meta"]["geaenderte_dateien"] == [
        {"pfad": "B.txt", "quelle": foreign_id, "beleg": "werkzeug_abschluss"}]


def _variant(art):
    rows = _rows()
    rc = 0
    reason = "SUCCESS"
    expected = (0, "ok", None)
    if art == "ohne_ende":
        rows.pop()
        reason = None
    elif art == "leer":
        for row in rows:
            row.get("step_update", {}).pop("text_delta", None)
        expected = (1, "empty", None)
    elif art == "innerer_exit":
        rc = 9
        expected = (0, "run_error", None)
    elif art in ("result_fehler", "kontingent"):
        reason = "ERROR"
        rows[-1]["result"].update(status=reason, error=(
            "Individual quota reached" if art == "kontingent" else "synthetic failure"))
        # Existing agy keeps this reason; quota is recognized via provider facts.
        expected = (1, "run_error", "agy_result_error")
    elif art in ("unbekannt", "kaputt"):
        rows.insert(-1, {"event": "synthetic-extra", "type": "heartbeat"})
        expected = (1, "run_error", "agy_unbekanntes_ereignis")
        if art == "kaputt":
            text = "\n".join(json.dumps(r) for r in rows)
            return text + "\n{broken\n", rc, reason, expected
    elif art == "fremder_grund":
        reason = "length"
        rows[-1]["result"]["status"] = reason
        expected = (1, "run_error", "agy_result_error")
    return rows, rc, reason, expected


@pytest.mark.parametrize("art", ("normal", "ohne_ende", "leer", "innerer_exit",
                                  "result_fehler", "kontingent", "unbekannt",
                                  "kaputt", "fremder_grund"))
def test_urteil_bleibt_wie_bisher(lauf, art):
    # SYNTHETIC mutations; expected verdicts verified on pre-change adapter (RED log).
    rows, rc, reason, expected = _variant(art)
    code, env, err = lauf("agy", rows, rc=rc)
    meta = env["meta"]
    assert (code, meta["run_status"], meta["abbruch_grund"]) == expected, err
    assert meta["returncode"] == rc
    if art == "kontingent":
        assert meta["strukturierter_fehler_art"] == "provider"
        assert "Individual quota reached" in meta["strukturierter_fehler_text"]
    assert meta.get("ende") == {"programm": "agy", "grund": reason}


@pytest.mark.parametrize("art", ("warten", "zeitgrenze_beenden"))
def test_lesefehler_nach_start_bleibt_fehler(lauf, monkeypatch, art):
    # Nearest: test_lesefehler_behaelt_grund_und_stderr excludes agy;
    # this drives agy's facts exception and the actual timeout kill branch.
    rows = _rows()
    error = OSError("fixture: agy process I/O failed after receipts")
    _prozessgrenze(monkeypatch, rows,
                   fehler=error if art == "warten" else None,
                   stderr=b"agy detail already read\n",
                   haengt=art == "zeitgrenze_beenden")
    kills = []
    if art == "zeitgrenze_beenden":
        def kill(proc):
            kills.append(proc)
            raise error

        monkeypatch.setattr(cli_adapter, "_kill_tree", kill)
        # Fixture timeout=10s, virtual elapsed=11s: reach the real timeout
        # branch immediately. Only adapter's clock changes, not Puls/threads.
        ticks = iter((0, 11))
        monkeypatch.setattr(cli_adapter, "time", SimpleNamespace(
            time=cli_adapter.time.time, monotonic=lambda: next(ticks)))
    code, env, err = lauf("agy", rows)
    assert code == 1, err
    meta = env["meta"]
    assert meta["run_status"] == "run_error"
    assert meta["abbruch_grund"] == "agy_strom_io_fehler"
    assert meta["returncode"] is None
    assert env["raw_output"] == "fertig\n"
    assert "agy detail already read" in meta["stderr_tail"]
    _assert_facts(meta, rows)
    assert len(kills) == (1 if art == "zeitgrenze_beenden" else 0)


@pytest.mark.parametrize("zeile,art,typ,subtyp", (
    ([], "kein_objekt", "-", "-"),
    ("valid scalar", "kein_objekt", "-", "-"),
    ({"type": "native-unknown", "subtype": "diagnostic"},
     "type_unbekannt", "native-unknown", "diagnostic"),
))
def test_diagnose_beleg_nennt_echte_art(lauf, monkeypatch, zeile, art, typ, subtyp):
    # Nearest: test_urteil_bleibt_wie_bisher checks verdicts, not the first
    # unknown line's decoded shape/type/subtype in the cmd_run envelope.
    rows = _rows()
    rows.insert(-1, zeile)
    _prozessgrenze(monkeypatch, rows)
    code, env, err = lauf("agy", rows)
    assert code == 1 and env["meta"]["run_status"] == "run_error", err
    assert env["meta"]["abbruch_grund"] == "agy_unbekanntes_ereignis"
    roh = json.dumps(zeile, ensure_ascii=False)
    assert env["meta"]["abbruch_beleg"] == (
        f"unauswertbare Zeile: art={art} type={typ} subtype={subtyp} "
        f"bytes={len(roh.encode('utf-8'))} anfang={roh}")
    assert env["raw_output"] == "fertig\n"
    _assert_facts(env["meta"], _rows())


def test_jede_zeile_nur_einmal_dekodiert(monkeypatch):
    original = cli_adapter.json.loads
    seen = []

    def loads(text, *args, **kwargs):
        seen.append(text)
        return original(text, *args, **kwargs)

    monkeypatch.setattr(cli_adapter.json, "loads", loads)
    facts = cli_adapter._LaufFakten("agy")
    lines = (FIX / "agy_B.jsonl").read_text(encoding="utf-8").splitlines()
    for line in lines:
        cli_adapter._ereignis_aus_zeile("agy", line, fakten=facts)
    assert seen == lines
    _assert_facts(facts.meta(), _rows())
