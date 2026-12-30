"""W-MW-9 RED tests: main -> replay child -> parser -> envelope/build.
Affected: this file, fixtures/mw9_e1. Production dependencies read-only:
cli_adapter.py, build.py, adapter_puls.py. Other changed dependencies: none.
Necessity: muss. Router budget <60 s/file, sequential EOF-driven replays.
H6: timeout=10 s is a hung-child safeguard, not synchronization.
V5: load probe deferred to landing, this delivery is intentionally RED.
Nearest tests and traceability: fixtures/mw9_e1/HERKUNFT.md.
"""
import contextlib
import copy
import io
import json
import shlex
import subprocess
import threading
from pathlib import Path

import pytest
import cli_adapter
import build

FIX = Path(__file__).parent / "fixtures" / "mw9_e1"
PROGRAMME = ("opencode", "pi", "claude")
FELDER = ("werkzeug_aufrufe", "geaenderte_dateien", "ende")
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Native JSONL replays require the real pipe/parser/envelope boundary.",
    zustaendig="Ticket #2657")


def _rows(cli, fall="A"):
    return [json.loads(z) for z in (FIX / f"{cli}_{fall}.jsonl").read_text(
        encoding="utf-8").splitlines()]


def _strom(rows):
    return "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n"


def _tools(rows, cli):
    """Independent fixture oracle: native begin and receipt, not parser output."""
    tools = []
    for i, r in enumerate(rows):
        if cli == "opencode" and r["type"] == "tool_use":
            p = r["part"]
            tools.append((p["id"], p["tool"], p["state"]["input"], i, i))
        elif cli == "pi" and r["type"] == "tool_execution_start":
            end = next(j for j, x in enumerate(rows) if x["type"] ==
                       "tool_execution_end" and x["toolCallId"] == r["toolCallId"])
            tools.append((r["toolCallId"], r["toolName"], r["args"], i, end))
        elif cli == "claude" and r["type"] == "assistant":
            for b in r["message"]["content"]:
                if b["type"] == "tool_use":
                    end = next(j for j, x in enumerate(rows) if x["type"] == "user"
                               and any(c.get("tool_use_id") == b["id"]
                                       for c in x["message"]["content"]))
                    tools.append((b["id"], b["name"], b["input"], i, end))
    return tools


def _expected(rows, cli, fall="A"):
    calls = [{"id": ident, "name": name,
              "status": "fehler" if fall == "B" and i == 0 else "ok",
              "pfade": [args["file_path" if cli == "claude" else "path"]]}
             for i, (ident, name, args, _, _) in enumerate(_tools(rows, cli))]
    edit = next(c for c in calls if c["name"].lower() == "edit")
    return calls, [{"pfad": edit["pfade"][0], "quelle": edit["id"],
                    "beleg": "werkzeug_abschluss"}]


def _final(rows, cli):
    if cli == "opencode":
        return next(r["part"] for r in reversed(rows) if r["type"] == "step_finish")
    if cli == "pi":
        return next(r["message"] for r in reversed(rows) if r["type"] == "message_end")
    return next(r for r in reversed(rows) if r["type"] == "result")


def _ende(cli, grund=None):
    return {"programm": cli, "grund": grund or ("end_turn" if cli == "claude" else "stop")}


def _without_end(rows, cli):
    if cli == "opencode":
        return [r for r in rows if not (r["type"] == "step_finish" and
                                       r["part"]["reason"] == "stop")]
    if cli == "pi":
        return [r for r in rows if r["type"] != "agent_settled" and not (
            r["type"] == "message_end" and r["message"]["stopReason"] == "stop")]
    return [r for r in rows if r["type"] != "result"]


def _tool_change(rows, cli, mode):
    _, _, args, start, end = _tools(rows, cli)[-1]
    begin, receipt = rows[start], rows[end]
    if mode == "offen":
        if cli == "opencode":
            s = begin["part"]["state"]
            s["status"] = "running"
            s.pop("output", None)
            s["time"].pop("end", None)
        else:
            rows.pop(end)
    elif mode == "fehler":
        if cli == "opencode":
            receipt["part"]["state"].update(status="error", error="Test: edit failed")
            receipt["part"]["state"].pop("output", None)
        elif cli == "pi":
            receipt["isError"] = True
        else:
            receipt["message"]["content"][0]["is_error"] = True
    else:
        name = "read" if mode == "lesen" else "bash"
        if mode == "shell":
            args.clear()
            args["command"] = "echo notiz.txt"
        if cli == "opencode":
            begin["part"]["tool"] = name
        elif cli == "pi":
            begin["toolName"] = receipt["toolName"] = name
        else:
            begin["message"]["content"][0]["name"] = name.capitalize()


@pytest.fixture
def lauf(monkeypatch, tmp_path):
    # Only foreign CLI boundary replaced: no parser/verdict/transport mocks.
    for key in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(key, str(tmp_path))
    monkeypatch.setenv("KS_TRACE", "0")
    monkeypatch.setenv("PYTHONIOENCODING", "utf-8")
    monkeypatch.setenv("KS_FAKE_CLI", str(FIX / "wiedergabe.py"))
    monkeypatch.delenv("KS_FAKE_CLI_ARGS", raising=False)
    for key in ("_LETZTER_LAUF", "_KIND_TELEMETRIE"):
        monkeypatch.setattr(cli_adapter, key, {})  # H4: restore mutable slots.
    roles = tmp_path / ".opencode" / "agent"
    roles.mkdir(parents=True)
    (roles / "ks-maschine.md").write_text(
        (FIX.parents[2] / ".opencode/agent/ks-maschine.md").read_text(encoding="utf-8"),
        encoding="utf-8")
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Offline replay, keine echte Arbeit.", encoding="utf-8")

    def run(cli, rows, rc=0, chunks=False, newline=True, via_build=False, pruef_art=None):
        payload = tmp_path / "strom.jsonl"
        text = rows if isinstance(rows, str) else _strom(rows)
        payload.write_text(text if newline else text.rstrip("\n"), encoding="utf-8")
        # The child environment is intentionally allowlisted; transport test data
        # over argv, not custom environment variables stripped by that boundary.
        monkeypatch.setenv("KS_FAKE_CLI_ARGS", shlex.join([
            payload.as_posix(), str(rc), "1" if chunks else "0"]))
        papier_args = []
        if pruef_art == "treue":
            for name in ("soll.md", "ist.md"):
                papier = tmp_path / name
                papier.write_text("Fachpapier für Offline-Treue.", encoding="utf-8")
                papier_args += ["--papier-datei", str(papier)]
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            if via_build:
                result = build.run_adapter(cli, "fixture/model", prompt, 10,
                    workspace_root=str(tmp_path), control_root=str(FIX.parents[2]))
                return result, err.getvalue()
            code = cli_adapter.main(["run", "--cli", cli, "--model", "fixture/model",
                "--prompt-file", str(prompt), "--timeout", "10",
                "--workspace-root", str(tmp_path), "--control-root", str(FIX.parents[2]),
                *(["--pruef-art", pruef_art] if pruef_art else []), *papier_args])
        assert out.getvalue().strip(), ("no envelope", code, err.getvalue())
        envelope = json.loads(out.getvalue())
        assert set(envelope) == {"cli", "model", "raw_output", "meta"}
        return code, envelope, err.getvalue()
    return run


@pytest.mark.parametrize("cli", PROGRAMME)
@pytest.mark.parametrize("fall", ("A", "B"))
def test_erfolg_nennt_werkzeug_und_aenderung(lauf, cli, fall):
    rows = _rows(cli, fall)
    calls, changed = _expected(rows, cli, fall)
    code, env, err = lauf(cli, rows)
    assert code == 0 and env["meta"]["run_status"] == "ok", err
    assert env["meta"].get("werkzeug_aufrufe") == calls, "Werkzeugspur fehlt/verfaelscht"
    assert env["meta"].get("geaenderte_dateien") == changed, "Aenderungsbeleg fehlt"
    assert env["meta"].get("ende") == _ende(cli)


@pytest.mark.parametrize("cli", PROGRAMME)
@pytest.mark.parametrize("abschluss", (True, False))
def test_fehler_nach_aenderung_zeigt_beides(lauf, cli, abschluss):
    rows = _rows(cli, "B")
    calls, changed = _expected(rows, cli, "B")
    if not abschluss:
        rows = _without_end(rows, cli)
    code, env, err = lauf(cli, rows, rc=9)
    # Contract: inner nonzero with answer may still have adapter exit 0.
    assert code in (0, 1), err
    assert env["meta"]["returncode"] == 9
    assert env["meta"]["run_status"] == "run_error"
    assert env["meta"].get("werkzeug_aufrufe") == calls, "Fehler verliert Werkzeugspur"
    assert env["meta"].get("geaenderte_dateien") == changed, "Fehler verschweigt Aenderung"
    if abschluss:
        assert env["meta"].get("ende") == _ende(cli)
    else:
        assert env["meta"].get("ende") == {"programm": cli, "grund": None}


@pytest.mark.parametrize("grund", ("length", "deferred", "toolUse"))
def test_abgeschnitten_oder_verweigert_ist_kein_erfolg(lauf, grund):
    # Pi docs/message-types.md AssistantMessage: other providers unproved.
    rows = _rows("pi")
    _final(rows, "pi")["stopReason"] = grund
    code, env, err = lauf("pi", rows)
    assert code == 1 and env["meta"]["run_status"] == "run_error", err
    assert env["meta"]["abbruch_grund"] == "pi_unvollstaendig"
    # Native pi_A.jsonl message_end: "fertig."; router release, no weaker check.
    assert env["raw_output"].strip() == "fertig."
    # Router: toolUse is an intermediate step, not a native end (contract E1).
    erwartet = {"programm": "pi", "grund": None} if grund == "toolUse" else _ende("pi", grund)
    assert env["meta"].get("ende") == erwartet, "Ende-Grund fehlt"


@pytest.mark.parametrize("cli", PROGRAMME)
@pytest.mark.parametrize("position", ("anfang", "werkzeug", "rand"))
def test_harmloser_zusatz_stoert_nicht(lauf, cli, position):
    rows = _rows(cli)
    calls, changed = _expected(rows, cli)
    typ = f"wetterballon_{cli}_{position}_271"
    index = {"anfang": 1, "werkzeug": _tools(rows, cli)[-1][3] + 1,
             "rand": len(rows) - 1}[position]
    rows.insert(index, {"type": typ, "hinweis": "nebensaechlich"})
    code, env, err = lauf(cli, rows)
    assert code == 0 and env["meta"]["run_status"] == "ok", err
    assert env["raw_output"].strip() in ("fertig", "fertig.")
    assert env["meta"].get("werkzeug_aufrufe") == calls
    assert env["meta"].get("geaenderte_dateien") == changed
    assert any(typ in z or "zusatz" in z.lower() or "geduld" in z.lower()
               for z in err.splitlines()), "Duldung muss auf stderr sichtbar sein"


@pytest.mark.parametrize("cli", PROGRAMME)
@pytest.mark.parametrize("defekt", ("fehler_feld", "werkzeug_feld", "steuer_feld",
    "antwort_feld", "andere_sitzung", "andere_sitzung_voran", "kein_type", "leerer_type", "json",
    "kein_abschluss", "offenes_werkzeug", "leere_antwort", "innerer_fehler"))
def test_beschaedigter_strom_bleibt_fehler(lauf, cli, defekt):
    rows = _rows(cli)
    zusatz = {"type": f"kometenpost_{cli}_{defekt}_819"}
    rc = 0
    if defekt == "fehler_feld":
        zusatz["error"] = {"message": "kaputt"}
    elif defekt == "werkzeug_feld":
        zusatz["toolCallId"] = "unerwarteter-aufruf"
        zusatz["args"] = {"command": "tool_payload_never_export_2657"}
    elif defekt == "steuer_feld":
        zusatz["command"] = "resume"
    elif defekt == "antwort_feld":
        zusatz["text"] = "unerwartete Antwort"
    elif defekt in ("andere_sitzung", "andere_sitzung_voran"):
        zusatz["sessionID" if cli == "opencode" else "session_id"] = "FREMDE_SITZUNG"
    elif defekt == "kein_type":
        zusatz.pop("type")
    elif defekt == "leerer_type":
        zusatz["type"] = ""
    elif defekt == "kein_abschluss":
        rows = _without_end(rows, cli)
    elif defekt == "offenes_werkzeug":
        _tool_change(rows, cli, "offen")
    elif defekt == "leere_antwort":
        if cli == "opencode":
            rows = [r for r in rows if r["type"] != "text"]
        elif cli == "pi":
            _final(rows, cli)["content"] = []
        else:
            rows = [r for r in rows if not (r["type"] == "assistant" and
                    r["message"]["content"][0]["type"] == "text")]
            _final(rows, cli)["result"] = ""
    elif defekt == "innerer_fehler":
        rc = 9
    text = _strom(rows[:-1]) + ("{kaputt\n" if defekt == "json" else _strom([zusatz]))
    text += _strom(rows[-1:])
    if defekt == "andere_sitzung_voran":
        # An unknown extra must never establish the authoritative session.
        text = _strom([zusatz]) + _strom(rows)
    code, env, err = lauf(cli, text, rc=rc)
    assert code == 1, err
    assert env["meta"]["run_status"] == "run_error", env
    assert env["meta"]["abbruch_grund"], "Beschaedigung braucht benannten Grund"
    # Runde 4 keeps Pi's existing toolUse-incomplete verdict ahead of E3.
    erwartet = ("pi_unvollstaendig" if cli == "pi" and defekt == "kein_abschluss"
                else cli + "_unbekanntes_ereignis")
    assert env["meta"]["abbruch_grund"] == erwartet
    # The bounded diagnostic prefix is unchanged; only the new fields must
    # exclude payloads (contract Nachtrag Runde 2).
    assert "tool_payload_never_export_2657" not in json.dumps(
        {key: env["meta"][key] for key in FELDER})


@pytest.mark.parametrize("cli,folge", (("opencode", "json"), ("claude", "json"),
                                         ("pi", "json"), ("pi", "ueberlang")))
def test_fremde_sitzung_voran_haftet_nicht_an_folgezeile(lauf, monkeypatch, cli, folge):
    # Variant of test_beschaedigter_strom_bleibt_fehler[andere_sitzung_voran]:
    # insert a line bypassing fakten.zeile(), so stale native session data leaks.
    original_fakten = cli_adapter._LaufFakten
    instances, observed = [], []

    def faktory(programm):
        facts = original_fakten(programm)
        instances.append(facts)
        return facts

    original_parser = cli_adapter._ereignis_aus_zeile

    def parser(programm, zeile, *args, **kwargs):
        result = original_parser(programm, zeile, *args, **kwargs)
        if zeile.strip() == "{kaputt":
            observed.append(kwargs["fakten"].zeilen_sitzung)
        return result

    monkeypatch.setattr(cli_adapter, "_LaufFakten", faktory)
    monkeypatch.setattr(cli_adapter, "_ereignis_aus_zeile", parser)
    unknown = {"type": "kometenpost_2657", "sessionID" if cli == "opencode"
               else "session_id": "FREMDE_SITZUNG"}
    if folge == "json":
        middle = "{kaputt\n"
    else:
        middle = _strom([{"type": "agent_end", "padding": "x" * cli_adapter.PI_ZEILE_MAX}])
    code, env, err = lauf(cli, _strom([unknown]) + middle + _strom(_rows(cli)))
    assert code == 1, err
    assert env["meta"]["abbruch_grund"] == cli + "_unbekanntes_ereignis"
    if folge == "json":
        assert observed == [None], "unknown session survives into an unparseable line"
    else:
        # The following native session event must establish ITS id (fixture
        # schema: type=session, id), not inherit the unknown line's foreign id.
        assert instances and instances[-1].sitzung == _rows(cli)[0]["id"], (
            "overlong heartbeat adopts foreign session")


@pytest.mark.parametrize("cli", PROGRAMME)
@pytest.mark.parametrize("art", ("offen", "fehler", "lesen", "shell"))
def test_ohne_beleg_keine_aenderung(lauf, cli, art):
    rows = _rows(cli)
    calls, _ = _expected(rows, cli)
    _tool_change(rows, cli, art)
    call = calls[-1]
    if art in ("offen", "fehler"):
        call["status"] = "offen" if art == "offen" else "fehler"
    else:
        call["name"] = ("Read" if cli == "claude" else "read") if art == "lesen" else (
            "Bash" if cli == "claude" else "bash")
        if art == "shell":
            call["pfade"] = []
    code, env, err = lauf(cli, rows)
    assert env["meta"].get("geaenderte_dateien") == [], "Absicht/Lesen/Shell ist keine Aenderung"
    assert env["meta"].get("werkzeug_aufrufe") == calls
    assert code == 0 and env["meta"]["run_status"] == "ok", err
    assert env["meta"]["abbruch_grund"] is None


@pytest.mark.parametrize("cli", PROGRAMME)
@pytest.mark.parametrize("art", ("quittung", "gleicher_pfad"))
def test_doppelte_belege_verdoppeln_nichts(lauf, cli, art):
    rows = _rows(cli)
    calls, changed = _expected(rows, cli)
    ident, name, args, start, end = _tools(rows, cli)[-1]
    if art == "quittung":
        rows.insert(end + 1, copy.deepcopy(rows[end]))
    else:
        extra = copy.deepcopy(rows[start:end + 1])
        extra = json.loads(json.dumps(extra).replace(ident, "zweite_edit_id"))
        rows[end + 1:end + 1] = extra
        calls.append({"id": "zweite_edit_id", "name": name, "status": "ok",
                      "pfade": [args["file_path" if cli == "claude" else "path"]]})
    code, env, err = lauf(cli, rows)
    assert code == 0, err
    assert env["raw_output"].strip() in ("fertig", "fertig.")
    assert env["meta"].get("werkzeug_aufrufe") == calls
    actual = env["meta"].get("geaenderte_dateien")
    assert isinstance(actual, list) and len(actual) == 1, "Pfad doppelt/Belege fehlen"
    assert actual[0]["pfad"] == changed[0]["pfad"]
    assert actual[0]["beleg"] == "werkzeug_abschluss"
    assert actual[0]["quelle"] == ident  # Runde 3: first successful call per path.


@pytest.mark.parametrize("cli", PROGRAMME)
def test_letzter_endegrund_und_restzeile(lauf, cli):
    rows = _rows(cli)
    code, env, err = lauf(cli, rows, chunks=True, newline=False)
    assert code == 0 and env["meta"]["run_status"] == "ok", err
    assert env["meta"].get("ende") == _ende(cli)
    assert env["meta"].get("geaenderte_dateien") == _expected(rows, cli)[1]


@pytest.mark.parametrize("letzter_grund", ("stop", "toolUse"))
@pytest.mark.parametrize("via_build", (False, True))
def test_pi_neuversuch_mit_erholung(lauf, letzter_grund, via_build):
    rows = _rows("pi")
    retry = copy.deepcopy(_final(rows, "pi"))
    retry.update(stopReason="error", content=[], errorMessage="529 overloaded")
    # Installed Pi json.md, auto_retry_start/end documented shapes; no sleep.
    rows[1:1] = [{"type": "message_end", "message": retry},
                 {"type": "auto_retry_start", "attempt": 1, "maxAttempts": 3,
                  "delayMs": 2000, "errorMessage": "529 overloaded"},
                 {"type": "auto_retry_end", "success": True, "attempt": 2}]
    _final(rows, "pi")["stopReason"] = letzter_grund
    if via_build:
        meta, err = lauf("pi", rows, via_build=True)
        code, raw = meta["adapter_exit"], meta["raw_output"]
    else:
        code, env, err = lauf("pi", rows)
        meta, raw = env["meta"], env["raw_output"]
    assert code == (0 if letzter_grund == "stop" else 1), err
    assert meta["run_status"] == ("ok" if letzter_grund == "stop" else "run_error")
    assert meta["abbruch_grund"] == (None if letzter_grund == "stop" else "pi_unvollstaendig")
    # Native pi_A.jsonl message_end: "fertig."; router release, no weaker check.
    assert raw.strip() == "fertig."
    assert meta["ende"] == {"programm": "pi", "grund": "stop" if letzter_grund == "stop" else None}


@pytest.mark.parametrize("cli", PROGRAMME)
@pytest.mark.parametrize("rc", (0, 9))
def test_build_reicht_fakten_weiter(lauf, cli, rc):
    rows = _rows(cli, "B")
    calls, changed = _expected(rows, cli, "B")
    payload = rows if rc == 0 else _strom(rows) + "{kaputt\n"
    result, err = lauf(cli, payload, rc=rc, via_build=True)
    assert result["adapter_exit"] == (0 if rc == 0 else 1), (result, err)
    assert result["returncode"] == rc, (result, err)
    assert result["run_status"] == ("ok" if rc == 0 else "run_error")
    assert result.get("werkzeug_aufrufe") == calls, "build verliert Werkzeugfakten"
    assert result.get("geaenderte_dateien") == changed, "build verliert Aenderungsfakten"
    assert result.get("ende") == _ende(cli)


@pytest.mark.parametrize("cli", PROGRAMME)
def test_erhalt_leere_antwort_ist_fehler(lauf, cli):
    code, env, err = lauf(cli, "")
    assert code == 1, err
    assert env["raw_output"] == ""
    assert env["meta"]["run_status"] != "ok"


@pytest.mark.parametrize("cli", PROGRAMME)
def test_erhalt_teiltext_bleibt_raw_output(lauf, cli):
    rows = _rows(cli)
    code, env, err = lauf(cli, _strom(rows) + "{kaputt\n")
    assert code == 1 and env["meta"]["run_status"] == "run_error", err
    assert env["raw_output"].strip() in ("fertig", "fertig.")


@pytest.mark.parametrize("cli", PROGRAMME)
def test_ohne_abschluss_ist_kein_erfolg(lauf, cli):
    code, env, err = lauf(cli, _without_end(_rows(cli, "B"), cli))
    assert code == 1 and env["meta"]["run_status"] == "run_error", err


@pytest.mark.parametrize("cli", PROGRAMME)
def test_unbekannter_endegrund_ist_fehler(lauf, cli):
    rows = _rows(cli)
    key = {"opencode": "reason", "pi": "stopReason", "claude": "stop_reason"}[cli]
    _final(rows, cli)[key] = "nicht_dokumentiertes_ende_582"
    code, env, err = lauf(cli, rows)
    assert code == 1 and env["meta"]["run_status"] == "run_error", err


# Pi's separate incomplete-response verdict remains unchanged (contract rounds 6/8).
@pytest.mark.parametrize("cli", ("opencode", "claude"))
@pytest.mark.parametrize("via_build", (False, True))
@pytest.mark.parametrize("grund", ("fehlt", None, "", False, 0, [], {}))
def test_grund_fehlt_ist_kein_eigener_fehler(lauf, cli, via_build, grund):
    # Round 8: absent, empty and non-text native reasons all mean null.
    rows = _rows(cli)
    key = {"claude": "stop_reason", "opencode": "reason", "pi": "stopReason"}[cli]
    if grund == "fehlt":
        _final(rows, cli).pop(key)
    else:
        _final(rows, cli)[key] = grund
    if via_build:
        meta, err = lauf(cli, rows, via_build=True)
        assert meta["adapter_exit"] == 0 and meta["run_status"] == "ok", (meta, err)
    else:
        code, env, err = lauf(cli, rows)
        assert code == 0 and env["meta"]["run_status"] == "ok", err
        meta = env["meta"]
    assert meta["ende"] == {"programm": cli, "grund": None}
    assert meta["werkzeug_aufrufe"] == _expected(rows, cli)[0]
    assert meta["geaenderte_dateien"] == _expected(rows, cli)[1]


@pytest.mark.parametrize("rc", (0, 9))
@pytest.mark.parametrize("cli,grund,fehler", (
    ("claude", "max_tokens", "antwort_abgeschnitten"),
    ("claude", "refusal", "antwort_verweigert"),
    ("opencode", "length", "antwort_abgeschnitten"),
    ("opencode", "content-filter", "antwort_verweigert"),
))
def test_max_tokens_und_refusal_sind_kein_erfolg(lauf, cli, grund, fehler, rc):
    # Native enum semantics: Anthropic Stop reasons / AI SDK generateText;
    # fetched sources and exact field mapping are recorded in HERKUNFT.md.
    rows = _rows(cli)
    _final(rows, cli)["stop_reason" if cli == "claude" else "reason"] = grund
    code, env, err = lauf(cli, rows, rc=rc)
    assert code == 1 and env["meta"]["run_status"] == "run_error", err
    assert env["meta"]["abbruch_grund"] == fehler
    assert env["raw_output"].strip() in ("fertig", "fertig.")
    assert env["meta"]["ende"] == _ende(cli, grund)
    assert env["meta"]["geaenderte_dateien"] == _expected(rows, cli)[1]


def _prozessgrenze(monkeypatch, rows, *, fehler=None, vor_lesen=None, stderr=b"", haengt=False):
    """Existing lastsicht.starte seam (3d7abff): only OS bytes/status replaced, not parser."""
    fertig = threading.Event()
    stderr_fertig = threading.Event()

    class FehlerStrom(io.BytesIO):
        def close(self):
            super().close()
            stderr_fertig.set()

    class Strom(io.BytesIO):
        def read(self, size=-1):
            if vor_lesen is not None and (self.tell() == 0 or
                    self.getvalue()[self.tell() - 1:self.tell()] == b"\n"):
                vor_lesen()
            # One line per OS read makes virtual event timing deterministic;
            # real pipes may split/coalesce. No assumption on native scheduling.
            return self.readline(size)

        def close(self):
            super().close()
            fertig.set()

    class Prozess:
        pid = 123456789  # Synthetic handle; no process starts or gets killed.
        returncode = 0

        def __init__(self):
            self.stdin = io.BytesIO()
            self.stderr = FehlerStrom(stderr)
            self.stdout = Strom(_strom(rows).encode("utf-8"))

        def poll(self):
            assert fertig.wait(10), "Reader did not reach EOF"  # H6 hang safeguard.
            assert stderr_fertig.wait(10), "stderr reader did not reach EOF"
            if fehler is not None:
                raise fehler
            return None if haengt else self.returncode

    monkeypatch.setattr(cli_adapter.lastsicht, "starte", lambda *a, **k: Prozess())


@pytest.mark.parametrize("cli", PROGRAMME)
@pytest.mark.parametrize("art", ("zeitgrenze", "io"))
def test_fakten_ueberleben_ausnahme_nach_stromstart(lauf, monkeypatch, cli, art):
    # Popen/poll fault after EOF: real _spawn, real parser and real cmd_run.
    # This proves exception-envelope behaviour, not the kernel timeout/kill path.
    rows = _rows(cli, "B")
    fehler = (subprocess.TimeoutExpired("replay", 10) if art == "zeitgrenze"
              else OSError("fixture: process status failed after receipts"))
    _prozessgrenze(monkeypatch, rows, fehler=fehler)
    calls, changed = _expected(rows, cli, "B")
    code, env, err = lauf(cli, rows)
    assert code == (4 if art == "zeitgrenze" else 1), err
    assert env["meta"]["run_status"] == ("abgebrochen" if art == "zeitgrenze" else "run_error")
    if art == "zeitgrenze":
        assert env["meta"]["abbruch_grund"] == "notbremse"
    else:
        assert env["meta"]["abbruch_grund"], "Stromfehler braucht einen benannten Grund"
    assert env["meta"]["werkzeug_aufrufe"] == calls
    assert env["meta"]["geaenderte_dateien"] == changed
    assert env["meta"]["ende"] == _ende(cli)
    assert env["raw_output"].strip() in ("fertig", "fertig.")


@pytest.mark.parametrize("cli", PROGRAMME)
def test_geduldete_ueberlange_quittung_bleibt_erfolg(lauf, cli):
    rows = _rows(cli)
    calls, _ = _expected(rows, cli)
    _, _, _, start, end = _tools(rows, cli)[-1]
    receipt = rows[end]
    # Existing limits, not new production limits. Force a line across multiple
    # read chunks, so the real streaming overlong-line path is exercised.
    if cli == "opencode":
        begin = copy.deepcopy(receipt)
        begin["part"]["state"]["status"] = "running"
        begin["part"]["state"].pop("output", None)
        rows.insert(start, begin)
        receipt["part"]["state"]["output"] = "x" * (3 * cli_adapter.JSONL_RESTPUFFER_MAX)
    elif cli == "claude":
        receipt["message"]["content"][0]["content"] = "x" * (3 * cli_adapter.JSONL_RESTPUFFER_MAX)
    else:
        receipt["result"] = {"content": "x" * (3 * cli_adapter.PI_ZEILE_MAX)}
    calls[-1]["status"] = "offen"
    code, env, err = lauf(cli, rows)
    assert env["meta"]["werkzeug_aufrufe"] == calls
    assert env["meta"]["geaenderte_dateien"] == []
    assert env["meta"]["werkzeug_fakten_luecke"] == "zeile_zu_lang"
    assert env["meta"]["ende"] == _ende(cli)
    if cli == "pi":
        # Contract round 9 follows main: discarded tool receipts remain success.
        assert code == 0 and env["meta"]["run_status"] == "ok", err
        assert any("verworfen" in line and "tool_execution_end" in line
                   for line in err.splitlines()), err
    else:
        assert code == 0 and env["meta"]["run_status"] == "ok", err
        assert "geduldet" in err


@pytest.mark.parametrize("cli", PROGRAMME)
@pytest.mark.parametrize("position", ("vor_abschluss", "rest_am_ende"))
def test_unbekanntes_objekt_behaelt_heutigen_grund(lauf, cli, position):
    import kontra
    rows = _rows(cli)
    antwort = "| Ziel | Befund |\n| Z5 | unveraendert |\nLückenliste: keine."
    if cli == "opencode":
        next(r for r in rows if r["type"] == "text")["part"]["text"] = antwort
    elif cli == "pi":
        _final(rows, cli)["content"] = [{"type": "text", "text": antwort}]
    else:
        next(r for r in rows if r["type"] == "assistant" and
             r["message"]["content"][0]["type"] == "text")["message"]["content"][0]["text"] = antwort
        _final(rows, cli)["result"] = antwort
    rows.insert(1 if position == "vor_abschluss" else len(rows),
                {"type": "neues_format_2657", "status": "unbekannt"})
    code, env, err = lauf(cli, rows, newline=position != "rest_am_ende")
    assert code == 1 and env["meta"]["run_status"] == "run_error", err
    assert env["meta"]["abbruch_grund"] == cli + "_unbekanntes_ereignis"
    assert env["raw_output"].strip() == antwort
    assert kontra.ist_adapter_ende_mit_antwort(dict(env["meta"], raw_output=env["raw_output"]))
    # Runde 4: open calls are reported facts; an unsafe extra stays unknown.
    _tool_change(rows, cli, "offen")
    code, env, err = lauf(cli, rows, newline=position != "rest_am_ende")
    assert code == 1 and env["meta"]["abbruch_grund"] == cli + "_unbekanntes_ereignis", err
    assert env["meta"]["werkzeug_aufrufe"][-1]["status"] == "offen"
    assert env["meta"]["geaenderte_dateien"] == []
    assert kontra.ist_adapter_ende_mit_antwort(dict(env["meta"], raw_output=env["raw_output"]))


@pytest.mark.parametrize("cli", PROGRAMME)
def test_ueberlanger_aufruf_mit_kurzer_quittung_bleibt_erfolg(lauf, cli):
    rows = _rows(cli)
    _, _, args, start, _ = _tools(rows, cli)[-1]
    # Really cross the existing line limit, not a mock of the facts collector.
    args["content"] = "x" * (3 * (cli_adapter.PI_ZEILE_MAX if cli == "pi"
                                else cli_adapter.JSONL_RESTPUFFER_MAX))
    assert len(_strom([rows[start]]).encode()) > cli_adapter.JSONL_RESTPUFFER_MAX
    code, env, err = lauf(cli, rows)
    assert env["meta"]["werkzeug_fakten_luecke"] == "zeile_zu_lang"
    if cli == "pi":
        # Pi tolerates selected overlong events, but not tool starts.
        assert code == 1 and env["meta"]["abbruch_grund"] == "pi_antwort_zu_lang", err
    else:
        assert code == 0 and env["meta"]["run_status"] == "ok", err
        assert "geduldet" in err
        assert env["meta"]["geaenderte_dateien"] == []
        assert env["meta"]["werkzeug_fakten_luecke"] == "zeile_zu_lang"


@pytest.mark.parametrize("cli", PROGRAMME)
@pytest.mark.parametrize("via_build", (False, True))
def test_luecke_nach_ueberlanger_zeile_sichtbar(lauf, cli, via_build):
    rows = _rows(cli)
    _, _, _, _, end = _tools(rows, cli)[-1]
    if cli == "claude":
        rows[end]["message"]["content"][0]["content"] = "x" * (3 * cli_adapter.JSONL_RESTPUFFER_MAX)
    elif cli == "opencode":
        rows[end]["part"]["state"]["output"] = "x" * (3 * cli_adapter.JSONL_RESTPUFFER_MAX)
    else:
        # Native agent_end is one tolerated Pi overlong event; discarding
        # any overlong line marks potentially incomplete facts (Nachtrag 6).
        rows.insert(len(rows) - 1, {"type": "agent_end", "messages": ["x" * (3 * cli_adapter.PI_ZEILE_MAX)]})
    if via_build:
        meta, err = lauf(cli, rows, via_build=True)
        assert meta["adapter_exit"] == 0, (meta, err)
    else:
        code, env, err = lauf(cli, rows)
        assert code == 0, err
        meta = env["meta"]
    assert meta.get("werkzeug_fakten_luecke") == "zeile_zu_lang", meta
    # Normal-sized replays must not claim missing facts.
    if not via_build:
        _, normal, _ = lauf(cli, _rows(cli))
        assert "werkzeug_fakten_luecke" not in normal["meta"]


@pytest.mark.parametrize("cli,grund", (
    *(("opencode", g) for g in (None, "other", "unknown", "length", "content-filter")),
    ("claude", "max_tokens"), ("claude", "refusal"), ("pi", "length")))
def test_leerer_lauf_bleibt_leerlauf(lauf, cli, grund):
    import gegencheck
    if cli == "opencode":
        rows = [{"type": "step_start", "part": {}}]
        if grund is not None:
            rows.append({"type": "step_finish", "part": {"reason": grund}})
    elif cli == "claude":
        rows = [{"type": "result", "subtype": "success", "is_error": False,
                 "stop_reason": grund, "result": ""}]
    else:
        rows = [{"type": "message_end", "message": {"role": "assistant",
                 "stopReason": grund, "content": []}},
                {"type": "agent_settled", "aborted": False}]
    code, env, err = lauf(cli, rows)
    # Nachtrag 6 restores Pi length/deferred/toolUse at 3d7abff, even empty.
    pi_unvollstaendig = cli == "pi" and grund in ("length", "deferred", "toolUse")
    assert code == 1 and env["meta"]["run_status"] == ("run_error" if pi_unvollstaendig else "empty"), err
    assert env["meta"]["abbruch_grund"] == ("pi_unvollstaendig" if pi_unvollstaendig else None)
    assert env["meta"]["ende"] == {"programm": cli, "grund": grund}
    # Follow the real reader, without changing its code or replacing its verdict.
    assert gegencheck.ist_pruefer_leerlauf(dict(env["meta"], raw_output=env["raw_output"])) is not pi_unvollstaendig


@pytest.mark.parametrize("cli", PROGRAMME)
@pytest.mark.parametrize("zusatz", (
    *({"type": "prefix_" + word + "_extra"} for word in
      ("answer", "response", "tool", "text", "message", "content", "chunk",
       "delta", "output", "body", "summary", "verdict")),
    *({"type": "notice", "nested": {"prefix_" + word + "_extra": "value"}}
      for word in ("answer", "response", "tool", "text", "message", "content",
                   "chunk", "delta", "output", "body", "summary", "verdict")),
    *({"type": "prefix_" + word + "_extra"} for word in
      ("reject", "block", "truncat", "stopped", "overflow", "exhaust")),
    {"type": "policy_notice", "decision": "rejected"},
    {"type": "context_notice", "truncated": True},
    {"type": "step_check", "ok": False},
    {"type": "notice", "nested": [{"flag": False}]},
    {"type": "notice", "nested": [False]},
    {"type": "provider_failure", "errorMessage": "kaputt"},
    {"type": "provider_failure"},
    {"type": "extra", "nested": {"api_error_status": 529}},
    {"type": "extra", "nested": [{"error_message": "kaputt"}]},
    {"type": "extra", "success": True},
    {"type": "extra", "code": 0},
    {"type": "extra", "exit": 0},
    *({"type": "notice", "nested": {key: 0}} for key in
      ("status_code", "exit_code", "result-code", "httpStatus", "EXIT-reason")),
    *({"type": "notice", "nested": {key: True}} for key in
      ("timed_out", "provider_exception", "killed", "interrupted", "terminated",
       "overloaded", "crashed", "panic", "timeout")),
    *({"type": "provider_" + word} for word in
      ("timeout", "timed_out", "exception", "killed", "interrupted", "terminated",
       "overloaded", "crash", "panic")),
    *({"type": "notice", "nested": ["Provider " + word]} for word in
      ("TIME OUT", "Timed_Out", "ex-ception", "ki ll", "inter_rupt",
       "ter-minated", "over load", "cr ash", "pa nic")),
    *({"type": "notice", "nested": {key: "Bash"}} for key in
      ("tool_name", "TOOL-NAME", "tool_calls", "toolCall", "data", "response",
       "answer", "level", "severity", "response_delta", "tool_call_id")),
    {"type": "notice", "nested": ["provider failure"]},
    {"type": "notice", "note": "quota reached"},
    *({"type": "extra", "nested": {key: True}} for key in
      ("denied", "refusal", "aborted", "cancelled", "quota", "limitReached")),
))
def test_zusatz_mit_fehlerhinweis_ist_nicht_harmlos(lauf, cli, zusatz):
    rows = _rows(cli)
    rows.insert(1, zusatz)
    code, env, err = lauf(cli, rows)
    assert code == 1 and env["meta"]["run_status"] == "run_error", err
    assert env["meta"]["abbruch_grund"] == cli + "_unbekanntes_ereignis"


@pytest.mark.parametrize("cli", PROGRAMME)
def test_zusatz_zaehlt_als_lebenszeichen(lauf, monkeypatch, cli):
    # Existing Puls time_fn seam: virtual 5-second event gaps, budget 8;
    # no sleep, no model, no real-time kill or newly extended deadline.
    ap = cli_adapter.adapter_puls
    echt_puls = ap.puls_aus_args
    zeit, pulse, treffer = [0.0], [], []

    def puls(args):
        p = echt_puls(args, time_fn=lambda: zeit[0])
        p.stille_max = p.anlauf_stille_max = 8
        pulse.append(p)
        return p

    def vor_lesen():
        # Time gaps surround the three extras, not unrelated native events that
        # some CLIs intentionally ignore (e.g. Claude rate_limit_event).
        if len(treffer) < 5:
            zeit[0] += 5
        treffer.append(pulse[0].pruefe())

    monkeypatch.setattr(ap, "puls_aus_args", puls)
    rows = _rows(cli)
    rows[1:1] = [{"type": "lebenszeichen_2657", "elapsed_seconds": i} for i in range(3)]
    _prozessgrenze(monkeypatch, rows, vor_lesen=vor_lesen)
    code, env, err = lauf(cli, rows)
    assert len(treffer) >= len(rows)  # Actual reader reached every supplied event.
    assert all(t is None for t in treffer), "Geduldete Ereignisse frischen die Stille-Uhr nicht"
    assert code == 0 and env["meta"]["run_status"] == "ok", err


def test_notizbuch_zaehlt_als_aenderung(lauf):
    rows = _rows("claude")
    _, _, args, start, _ = _tools(rows, "claude")[-1]
    rows[start]["message"]["content"][0]["name"] = "NotebookEdit"
    path = args.pop("file_path")
    args["notebook_path"] = path
    code, env, err = lauf("claude", rows)
    assert code == 0, err
    call = env["meta"]["werkzeug_aufrufe"][-1]
    assert call["name"] == "NotebookEdit" and call["pfade"] == [path]
    assert env["meta"]["geaenderte_dateien"] == [
        {"pfad": path, "quelle": call["id"], "beleg": "werkzeug_abschluss"}]


@pytest.mark.parametrize("ident", ("callID", None))
def test_opencode_alte_oder_fehlende_aufruf_id(lauf, ident):
    rows = _rows("opencode")
    for r in rows:
        if r["type"] == "tool_use":
            value = r["part"].pop("id")
            if ident is not None:
                r["part"][ident] = value
    code, env, err = lauf("opencode", rows)
    assert code == 0 and env["meta"]["run_status"] == "ok", err
    if ident is None:
        assert env["meta"]["werkzeug_aufrufe"] == []
    else:
        assert env["meta"]["werkzeug_aufrufe"] == _expected(_rows("opencode"), "opencode")[0]


@pytest.mark.parametrize("cli,grund", (("claude", "pause_turn"),
    ("claude", "model_context_window_exceeded"), ("opencode", "other"),
    ("opencode", "unknown"), ("opencode", "error"), ("opencode", "interrupted")))
def test_dokumentierter_endegrund(lauf, cli, grund):
    rows = _rows(cli)
    _final(rows, cli)["stop_reason" if cli == "claude" else "reason"] = grund
    code, env, err = lauf(cli, rows)
    assert env["meta"]["ende"] == _ende(cli, grund)
    if cli == "claude" or grund in ("error", "interrupted"):
        assert code == 1 and env["meta"]["abbruch_grund"] == "antwort_abgeschnitten", err
    else:
        assert code == 0 and env["meta"]["run_status"] == "ok", err


@pytest.mark.parametrize("cli", PROGRAMME)
def test_fehlender_abschluss_vor_offenem_werkzeug(lauf, cli):
    rows = _rows(cli)
    _tool_change(rows, cli, "offen")
    # Keep Pi's final stopReason=stop; only agent_settled is absent. Removing
    # message_end too would test its older, separate toolUse incomplete rule.
    rows = ([r for r in rows if r["type"] != "agent_settled"] if cli == "pi"
            else _without_end(rows, cli))
    code, env, err = lauf(cli, rows)
    erwartet = cli + ("_unbekanntes_ereignis" if cli == "pi" else "_strom_unvollstaendig")
    assert code == 1 and env["meta"]["abbruch_grund"] == erwartet, err

@pytest.mark.parametrize("defekt", ("json", "fehlerfeld"))
def test_pi_treue_beschaedigt_trotz_settled_zaehlt_nicht(lauf, defekt):
    import kontra
    rows = _rows("pi")
    antwort = "| Ziel | Befund |\n| Z5 | unveraendert |\nLückenliste: keine."
    _final(rows, "pi")["content"] = [{"type": "text", "text": antwort}]
    text = _strom(rows[:1]) + ("{kaputt\n" if defekt == "json" else
        _strom([{"type": "x", "error": 1}])) + _strom(rows[1:])
    code, env, err = lauf("pi", text, pruef_art="treue")
    assert code == 1 and env["meta"]["run_status"] == "run_error", err
    assert env["raw_output"].strip() == antwort
    assert env["meta"]["abbruch_grund"] == "pi_strom_unvollstaendig"
    assert not kontra.ist_adapter_ende_mit_antwort(
        dict(env["meta"], raw_output=env["raw_output"]))


@pytest.mark.parametrize("fall", ("nach_abschluss", "offenes_werkzeug", "fremde_sitzung"))
def test_pi_treue_gescheiterte_duldung_zaehlt_nicht(lauf, fall):
    import kontra
    rows = _rows("pi")
    antwort = "| Ziel | Befund |\n| Z5 | unveraendert |\nLückenliste: keine."
    _final(rows, "pi")["content"] = [{"type": "text", "text": antwort}]
    zusatz = {"type": "neu", "hinweis": "x"}
    if fall == "nach_abschluss":
        rows.append(zusatz)
    else:
        if fall == "offenes_werkzeug":
            _tool_change(rows, "pi", "offen")
        else:
            zusatz["session_id"] = "FREMDE_SITZUNG_2657"
        rows.insert(1, zusatz)
    code, env, err = lauf("pi", rows, pruef_art="treue")
    assert code == 1 and env["meta"]["run_status"] == "run_error", err
    assert env["raw_output"].strip() == antwort
    assert env["meta"]["returncode"] == 0
    assert env["meta"]["abbruch_grund"] == "pi_strom_unvollstaendig"
    assert not kontra.ist_adapter_ende_mit_antwort(
        dict(env["meta"], raw_output=env["raw_output"]))


@pytest.mark.parametrize("via_build", (False, True))
@pytest.mark.parametrize("quittiert", (False, True))
def test_unterhelfer_nach_abschluss_bricht_nichts(lauf, via_build, quittiert):
    rows = _rows("claude")
    calls, changed = _expected(rows, "claude")
    _, _, _, start, end = _tools(rows, "claude")[-1]
    begin, receipt = copy.deepcopy(rows[start]), copy.deepcopy(rows[end])
    begin["parent_tool_use_id"] = receipt["parent_tool_use_id"] = "unterauftrag_2657"
    block = begin["message"]["content"][0]
    block["id"] = "kind_edit_2657"
    block["input"]["file_path"] = "kind.txt"
    receipt["message"]["content"][0]["tool_use_id"] = block["id"]
    rows.append(begin)
    if quittiert:
        rows.append(receipt)
    if via_build:
        meta, err = lauf("claude", rows, via_build=True)
        code = meta["adapter_exit"]
    else:
        code, env, err = lauf("claude", rows)
        meta = env["meta"]
    assert code == 0 and meta["run_status"] == "ok", err
    assert meta["ende"] == _ende("claude")
    assert meta["werkzeug_aufrufe"] == calls + [{"id": "kind_edit_2657",
        "name": block["name"], "status": "ok" if quittiert else "offen",
        "pfade": ["kind.txt"]}]
    assert meta["geaenderte_dateien"] == changed + ([{"pfad": "kind.txt",
        "quelle": "kind_edit_2657", "beleg": "werkzeug_abschluss"}] if quittiert else [])


def test_opencode_nachgereichte_pfade_werden_belegt(lauf):
    rows = _rows("opencode")
    calls, changed = _expected(rows, "opencode")
    _, _, _, start, _ = _tools(rows, "opencode")[-1]
    begin = copy.deepcopy(rows[start])
    begin["part"]["state"].update(status="running", input={})
    rows.insert(start, begin)
    code, env, err = lauf("opencode", rows)
    assert code == 0, err
    assert env["meta"]["werkzeug_aufrufe"] == calls
    assert env["meta"]["geaenderte_dateien"] == changed


@pytest.mark.parametrize("cli", PROGRAMME)
@pytest.mark.parametrize("name", ("read", "edit"))
def test_wiederverwendete_id_quittiert_nur_juengsten_aufruf(lauf, cli, name):
    rows = _rows(cli)
    _, _, _, start, end = _tools(rows, cli)[-1]
    extra = copy.deepcopy(rows[start:end + 1])
    _tool_change(rows, cli, "fehler")
    if cli == "opencode":
        extra[0]["part"]["tool"] = name
        extra[0]["part"]["state"]["input"] = {"path": "neu.py"}
    elif cli == "pi":
        extra[0].update(toolName=name, args={"path": "neu.py"})
        extra[-1]["toolName"] = name
    else:
        extra[0]["message"]["content"][0].update(name=name.capitalize(),
                                                 input={"file_path": "neu.py"})
    rows[end + 1:end + 1] = extra
    code, env, err = lauf(cli, rows)
    assert code == 0, err
    calls = env["meta"]["werkzeug_aufrufe"]
    assert calls[-2]["status"] == "fehler"
    assert calls[-1]["status"] == "ok" and calls[-1]["pfade"] == ["neu.py"]
    assert calls[-1]["id"] == calls[-2]["id"]
    assert env["meta"]["geaenderte_dateien"] == ([] if name == "read" else [
        {"pfad": "neu.py", "quelle": calls[-1]["id"], "beleg": "werkzeug_abschluss"}])


@pytest.mark.parametrize("kopf", (
    {"type": "message_end", "subtype": "betroffen"},
    {"type": "message_end", "message": {"subtype": "verschachtelt"}},
    {"message": {"type": "falsch", "subtype": "verschachtelt"}},
))
def test_pi_ueberlang_diagnose_nennt_betroffene_zeile(lauf, kopf):
    rows = _rows("pi")
    # Previous line deliberately has another type/subtype. The next line crosses
    # the existing Pi limit; no changed limit or second decode is requested.
    rows[1:1] = [{"type": "message_start", "subtype": "vorher"},
        dict(kopf, padding="x" * (3 * cli_adapter.PI_ZEILE_MAX))]
    code, env, err = lauf("pi", rows)
    assert code == 1 and env["meta"]["abbruch_grund"] == "pi_antwort_zu_lang", err
    beleg = env["meta"]["abbruch_beleg"]
    if "type" in kopf:
        assert "type=message_end" in beleg
    if "subtype" in kopf:
        assert "subtype=betroffen" in beleg
    assert "type=falsch" not in beleg and "subtype=verschachtelt" not in beleg
    assert "type=message_start" not in beleg and "subtype=vorher" not in beleg


def test_erhalt_agy_ohne_unbelegte_fakten(lauf):
    source = FIX.parent / "cli_struct_20260901_agy_stream_stdout.jsonl"
    code, env, err = lauf("agy", source.read_text(encoding="utf-8"))
    assert code == 0 and env["meta"]["run_status"] == "ok", err
    # Native stdout now supplies receipts; a text-only stream proves no tools.
    assert env["meta"]["werkzeug_aufrufe"] == []
    assert env["meta"]["geaenderte_dateien"] == []
    assert env["meta"]["ende"] == {"programm": "agy", "grund": "SUCCESS"}


@pytest.mark.parametrize("fall", ("unterhelfer", "unterhelfer_result", "neue_antwort", "letzte_antwort", "neuer_schritt"))
def test_unterhelfer_grund_zaehlt_nicht(lauf, fall):
    cli = "opencode" if fall == "neuer_schritt" else "claude"
    rows = _rows(cli)
    if cli == "opencode":
        rows.insert(1, {"type": "step_finish", "part": {"reason": "length"}})
        rows.insert(2, {"type": "step_start", "part": {}})
        _final(rows, cli).pop("reason")
        erwartet = None
    else:
        assistant = next(r for r in reversed(rows) if r["type"] == "assistant")
        final = _final(rows, cli)
        final.pop("stop_reason")
        if fall.startswith("unterhelfer"):
            assistant["message"]["stop_reason"] = "end_turn"
            extra = copy.deepcopy(assistant if fall == "unterhelfer" else final)
            extra["parent_tool_use_id"] = "unterauftrag_2657"
            if fall == "unterhelfer":
                extra["message"]["stop_reason"] = "max_tokens"
            else:
                extra["stop_reason"] = "max_tokens"
            rows.insert(len(rows) - 1, extra)
            erwartet = "end_turn"
        else:
            extra = copy.deepcopy(assistant)
            extra["message"]["stop_reason"] = "max_tokens"
            rows.insert(rows.index(assistant), extra)
            assistant["message"]["stop_reason"] = None if fall == "neue_antwort" else "end_turn"
            erwartet = assistant["message"]["stop_reason"]
    code, env, err = lauf(cli, rows)
    assert code == 0 and env["meta"]["run_status"] == "ok", err
    assert env["meta"]["ende"] == {"programm": cli, "grund": erwartet}


@pytest.mark.parametrize("cli,name", (("opencode", "apply_patch"), ("opencode", "edit"),
    ("pi", "write"), ("claude", "NotebookEdit")))
@pytest.mark.parametrize("via_build", (False, True))
@pytest.mark.parametrize("status", ("ok", "fehler", "offen"))
def test_schreibwerkzeug_ohne_pfad_zeigt_luecke(lauf, cli, name, via_build, status):
    rows = _rows(cli)
    _, _, args, start, end = _tools(rows, cli)[-1]
    args.clear()
    args["patchText"] = "*** Begin Patch\n*** Add File: geheim.py\n+INHALT\n*** End Patch"
    if cli == "opencode":
        rows[start]["part"]["tool"] = name
    elif cli == "pi":
        rows[start]["toolName"] = rows[end]["toolName"] = name
    else:
        rows[start]["message"]["content"][0]["name"] = name
    if status != "ok":
        _tool_change(rows, cli, status)
    if via_build:
        meta, err = lauf(cli, rows, via_build=True)
        assert meta["adapter_exit"] == 0, err
    else:
        code, env, err = lauf(cli, rows)
        assert code == 0, err
        meta = env["meta"]
    call = meta["werkzeug_aufrufe"][-1]
    assert call["name"] == name and call["pfade"] == [] and call["status"] == status
    assert meta["geaenderte_dateien"] == []
    if status == "ok":
        assert meta.get("werkzeug_fakten_luecke") == "schreibwerkzeug_ohne_pfad", meta
    else:
        assert "werkzeug_fakten_luecke" not in meta
    assert "INHALT" not in json.dumps({k: meta[k] for k in FELDER})


@pytest.mark.parametrize("cli,grund", (
    *(("opencode", g) for g in ("length", "content-filter", "unbekannt_2657")),
    *(("claude", g) for g in ("max_tokens", "refusal", "unbekannt_2657")),
    *(("pi", g) for g in ("length", "deferred", "toolUse", "unbekannt_2657"))))
@pytest.mark.parametrize("rc", (0, 9))
def test_ohne_text_kein_neuer_grund(lauf, cli, grund, rc):
    if cli == "opencode":
        rows = [{"type": "step_finish", "part": {"reason": grund}}]
    elif cli == "claude":
        rows = [{"type": "result", "subtype": "success", "is_error": False,
                 "stop_reason": grund, "result": ""}]
    else:
        rows = [{"type": "message_end", "message": {"role": "assistant",
                 "stopReason": grund, "content": []}},
                {"type": "agent_settled", "aborted": False}]
    code, env, err = lauf(cli, rows, rc=rc)
    pi_alt = cli == "pi" and grund in ("length", "deferred", "toolUse")
    assert code == 1, err
    assert env["raw_output"] == ""
    assert env["meta"]["returncode"] == rc
    pi_unbekannt = cli == "pi" and grund == "unbekannt_2657"  # Already unknown at 3d7abff.
    assert env["meta"]["run_status"] == ("run_error" if rc or pi_alt or pi_unbekannt else "empty")
    erwartet = "pi_unvollstaendig" if pi_alt else ("pi_unbekanntes_ereignis" if pi_unbekannt else None)
    assert env["meta"]["abbruch_grund"] == erwartet
    assert env["meta"]["ende"] == {"programm": cli, "grund": None if grund == "toolUse" else grund}
    if pi_alt:
        assert "Antwort nicht vollstaendig" in err
        # No usage/trace in this minimal replay: verbrauch_quelle is not an envelope field.


@pytest.mark.parametrize("cli,pruef_art", (("opencode", None), ("claude", None),
                                         ("pi", None), ("pi", "treue")))
def test_lesefehler_behaelt_grund_und_stderr(lauf, monkeypatch, cli, pruef_art):
    rows = _rows(cli, "B")
    _prozessgrenze(monkeypatch, rows, fehler=OSError("fixture read failed"),
                   stderr=b"provider detail already read\n")
    code, env, err = lauf(cli, rows, pruef_art=pruef_art)
    assert code == 1 and env["meta"]["run_status"] == "run_error", err
    assert env["meta"]["abbruch_grund"] == cli + "_strom_io_fehler"
    assert "provider detail already read" in env["meta"]["stderr_tail"]
    assert env["meta"]["werkzeug_aufrufe"] == _expected(rows, cli, "B")[0]
    assert env["meta"]["geaenderte_dateien"] == _expected(rows, cli, "B")[1]
