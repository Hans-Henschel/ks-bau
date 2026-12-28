"""W-PI-1b: E0 1.2.0 contract, no live Pi/model calls."""
import json
import os
import subprocess
import sys
import types
from pathlib import Path

import pytest


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Tests starten cli_adapter.py als echten Kindprozess gegen eine Fake-Pi-CLI und lesen Umschlag und Spur von stdout; der Prozess- und Umschlag-Vertrag liesse sich mit einer Attrappe im Testprozess nicht belegen",
    zustaendig="ticket-1301",
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import cli_adapter as ca
import adapter_puls as ap
from _ort_hilfe import PROBE_ORT
from test_pi_beispiele import _adapter, _fake_env, _strom, _umschlag

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="die Tests starten scripts/cli_adapter.py als echten Kindprozess (direkt bzw. ueber den Helfer _adapter) mit Fake-CLI-Umgebung; geprueft wird der stdout-Umschlag an der Prozessgrenze",
    zustaendig="SYS-PI-01",
)


def event(typ, **kw):
    return ca._pi_ereignis_aus_zeile(json.dumps({"type": typ, **kw}))


def _usage_event(stop="stop", n=10, **extra):
    return {"type": "message_end", "message": {"role": "assistant", "stopReason": stop,
        "content": [{"type": "text", "text": "fertig"}],
        "usage": {"input": n, "cacheRead": n * 2, "cacheWrite": n * 3,
                  "output": n * 4, "totalTokens": n * 10}, **extra}}


def _verbrauch_huelle(tmp_path, events):
    ws = tmp_path / "work"
    ws.mkdir()
    strom = "\n".join(json.dumps(e) for e in events)
    cp, _ = _adapter(tmp_path, strom + '\n{"type":"agent_settled"}\n', ws)
    return _umschlag(cp)["meta"]["pi_verbrauch"]


def test_pi_verbrauch_envelope(tmp_path):
    events = [_usage_event("toolUse"), _usage_event(n=20), _usage_event("length", 5),
        _usage_event("error", 0, errorMessage='400: {"message":"request (196990 tokens) '
                     'exceeds the available context size"}'),
        {"type": "compaction_start", "reason": "threshold"},
        {"type": "compaction_end", "willRetry": True, "result": {
            "tokensBefore": 200, "summary": "NICHT-SPEICHERN",
            "usage": {"input": 1, "cacheRead": 2, "cacheWrite": 3, "output": 4,
                      "totalTokens": 9999}}},
        {"type": "compaction_end", "reason": "overflow", "willRetry": False},
        {"type": "auto_retry_start"},
        {"type": "message_update", "message": _usage_event(n=999)["message"]},
        {"type": "message_end", "message": {"role": "user", "usage": None}}]
    v = _verbrauch_huelle(tmp_path, events)
    assert {k: v[k] for k in ("anfragen", "eingabe", "cache_lesen", "cache_schreiben",
                              "ausgabe")} == {"anfragen": 4, "eingabe": 36, "cache_lesen": 72,
                                              "cache_schreiben": 108, "ausgabe": 144}
    assert v["spitze_kontext"] == 200 and v["spitze_prompt"] == 60
    assert v["stop_gruende"] == {"toolUse": 1, "stop": 1, "length": 1, "error": 1}
    for k in ("laenge_stopps", "ueberlauf_fehler", "fehler_ohne_usage", "wiederholungen",
              "verdichtung_usage_fehlt", "verdichtung_laeufe"):
        assert v[k] == 1
    for k, n in (("eingabe", 1), ("cache_lesen", 2), ("cache_schreiben", 3), ("ausgabe", 4)):
        assert v["verdichtung_" + k] == n
    assert v["ueberlauf_prompt_max"] == 196990
    assert v["verdichtungen"] == [
        {"grund": "threshold", "ergebnis": "ok", "tokens_vorher": 200, "wiederholt": True},
        {"grund": "overflow", "ergebnis": "fehler", "wiederholt": False}]
    assert not v["token_vollstaendig"]
    assert v["token_luecken"] == ["verdichtung_ohne_usage", "fehler_ohne_usage"]
    assert "NICHT-SPEICHERN" not in json.dumps(v)


def test_pi_verbrauch_verdichtungs_retry(tmp_path):
    v = _verbrauch_huelle(tmp_path, [
        {"type": "summarization_retry_scheduled"},
        {"type": "summarization_retry_attempt_start"},
        {"type": "compaction_end", "result": {"usage": _usage_event()["message"]["usage"]}},
        _usage_event()])
    assert v["verdichtung_wiederholungen"] == 2
    assert v["token_luecken"] == ["verdichtung_wiederholt"]
    assert not v["token_vollstaendig"]


def test_pi_verbrauch_fehler_retry(tmp_path):
    v = _verbrauch_huelle(tmp_path, [_usage_event("error", 0),
        {"type": "auto_retry_start"}, _usage_event()])
    assert v["anfragen"] == 2 and v["wiederholungen"] == 1
    assert v["eingabe"] == 10 and v["ueberlauf_fehler"] == 0
    assert v["token_luecken"] == ["fehler_ohne_usage"]


def test_pi_verbrauch_429_abgewiesen_keine_luecke(tmp_path):
    # #3583 probe7b, 2026-12-25: HTTP 429 erzeugt keine Antwort und keine Token.
    v = _verbrauch_huelle(tmp_path, [
        _usage_event("error", 0, errorMessage='429: {"error":"rate limit"}'),
        {"type": "auto_retry_start"}, _usage_event()])
    assert v["abgewiesen_429"] == 1 and v["fehler_ohne_usage"] == 0
    assert v["token_vollstaendig"] and v["token_luecken"] == []
    assert v["anfragen"] == 2 and v["wiederholungen"] == 1


@pytest.mark.parametrize("meldung", [
    '500: {"error":"server"}',
    None,
    "Warte wegen 429 auf den naechsten Versuch"])
def test_pi_verbrauch_fehler_ohne_429_bleibt_luecke(tmp_path, meldung):
    extra = {} if meldung is None else {"errorMessage": meldung}
    v = _verbrauch_huelle(tmp_path, [_usage_event("error", 0, **extra)])
    assert v["abgewiesen_429"] == 0 and v["fehler_ohne_usage"] == 1
    assert v["token_luecken"] == ["fehler_ohne_usage"]
    assert not v["token_vollstaendig"]


def test_pi_verbrauch_429_ohne_usage_bleibt_unvollstaendig(tmp_path):
    v = _verbrauch_huelle(tmp_path, [_usage_event(
        "error", 0, errorMessage='429: {"error":"rate limit"}', usage=None)])
    assert v["abgewiesen_429"] == 0 and v["fehler_ohne_usage"] == 0
    assert v["usage_unvollstaendig"] == 1
    assert v["token_luecken"] == ["usage_unvollstaendig"]
    assert not v["token_vollstaendig"]


def test_pi_verbrauch_vollstaendig(tmp_path):
    v = _verbrauch_huelle(tmp_path, [_usage_event(),
        {"type": "turn_end", "message": _usage_event()["message"]},
        {"type": "agent_end", "messages": [_usage_event()["message"]]}])
    assert v["token_vollstaendig"] and v["token_luecken"] == []
    assert v["anfragen"] == 1 and v["eingabe"] == 10


@pytest.mark.parametrize("usage", [None, "ungueltig", {}])
@pytest.mark.parametrize("stop", ["length", "error"])
def test_pi_verbrauch_stopp_ohne_usage(tmp_path, usage, stop):
    v = _verbrauch_huelle(tmp_path, [_usage_event(stop, usage=usage,
        errorMessage='400: {"message":"request (196990 tokens) '
                     'exceeds the available context size"}')])
    assert v["anfragen"] == 1
    assert v["stop_gruende"] == {stop: 1}
    assert v["usage_unvollstaendig"] == 1
    assert v["token_luecken"] == ["usage_unvollstaendig"]
    assert not v["token_vollstaendig"]
    assert v["spitze_kontext"] is None and v["spitze_prompt"] is None
    assert v["eingabe"] == v["ausgabe"] == 0
    assert v["laenge_stopps"] == (stop == "length")
    assert v["ueberlauf_fehler"] == (stop == "error")
    assert v["ueberlauf_prompt_max"] == (196990 if stop == "error" else None)


def test_pi_verbrauch_unlesbar_und_fehlende_zahlen():
    v = ca.PiVerbrauch()
    for z in ("kein json", "[]", "null", '{}'):
        v.zeile(z)
    assert v.ergebnis()["anfragen"] == 0 and v.ergebnis()["spitze_prompt"] is None
    e = _usage_event()
    del e["message"]["usage"]["cacheRead"]
    v.zeile(json.dumps(e))
    assert v.ergebnis()["usage_unvollstaendig"] == 1
    assert v.ergebnis()["token_luecken"] == ["usage_unvollstaendig"]


def test_pi_verbrauch_letzte_zeile_ohne_newline(tmp_path):
    ws = tmp_path / "work"
    ws.mkdir()
    strom = '{"type":"agent_settled"}\n' + json.dumps(_usage_event())
    cp, _ = _adapter(tmp_path, strom, ws)
    assert _umschlag(cp)["meta"]["pi_verbrauch"]["anfragen"] == 1


def test_nicht_pi_ohne_pi_verbrauch(tmp_path):
    ws = tmp_path / "work"
    ws.mkdir()
    prompt = tmp_path / "prompt.md"
    prompt.write_text("Attrappe", encoding="utf-8")
    env, _ = _fake_env(tmp_path, json.dumps({"type": "result", "subtype": "success",
                                            "result": "fertig", "is_error": False}) + "\n")
    cp = subprocess.run([sys.executable, str(ROOT / "scripts/cli_adapter.py"), "run",
        "--cli", "claude", "--model", "claude-sonnet-5-5", "--prompt-file", str(prompt),
        "--workspace-root", str(ws)], env=env, capture_output=True, text=True, encoding="utf-8",
        check=False)
    assert "pi_verbrauch" not in _umschlag(cp)["meta"]


def test_pi_werkzeug_spur_envelope(tmp_path):
    """Notwendig: echte Huelle via vorhandenem Fake-CLI, ohne Papier-Modus."""
    ws = tmp_path / "work"
    ws.mkdir()
    events = []
    erwartet = []
    for tool, args in (("read", {"path": "../a.txt"}),
                       ("grep", {"path": PROBE_ORT + "/repo", "pattern": "NICHT-SPEICHERN"}),
                       ("find", {"path": "../", "pattern": "*.md"}), ("ls", {})):
        events.append(json.dumps({"type": "tool_execution_start", "toolName": tool,
                                  "toolCallId": tool, "args": args}))
        erwartet.append({"werkzeug": tool, "pfad": args.get("path", ".")})
        # W-MW-9 contract: successful runs need matched, closed calls.
        # Native shape: fixtures/mw9_e1/pi_A.jsonl tool_execution_end.
        events.append(json.dumps({"type": "tool_execution_end", "toolName": tool,
                                  "toolCallId": tool, "isError": False,
                                  "result": {"content": "NICHT-SPEICHERN"}}))
    cp, _ = _adapter(tmp_path, "\n".join(events) + "\n" + _strom("fertig"), ws)
    meta = _umschlag(cp)["meta"]
    assert cp.returncode == 0
    assert meta["pi_werkzeug_spur"] == erwartet
    assert "NICHT-SPEICHERN" not in json.dumps(meta["pi_werkzeug_spur"])
    assert "lese_nachweis" not in meta


def test_pi_werkzeug_spur_bash_edit_write_unbekannt():
    """R15: jeder tool_execution_start steht in der Spur; Inhalte/Suchtexte nie."""
    spur = ca.PiWerkzeugSpur()
    for ereignis in (
        {"type": "tool_execution_start", "toolName": "bash",
         "args": {"command": "cat /tmp/x", "timeout": 30}},
        {"type": "tool_execution_start", "toolName": "edit",
         "args": {"path": "a.py", "edits": [{"oldText": "GEHEIM_ALT",
                                                "newText": "GEHEIM_NEU"}]}},
        {"type": "tool_execution_start", "toolName": "write",
         "args": {"path": "b.py", "content": "DATEI_INHALT"}},
        {"type": "tool_execution_start", "toolName": "unbekannt",
         "args": {"suchtext": "SUCH_TEXT"}},
        {"type": "tool_execution_start", "toolName": "bash", "args": {}},
        {"type": "tool_execution_start", "toolName": "bash", "args": {"command": 5}},
    ):
        spur.zeile(json.dumps(ereignis))
    assert spur.spur == [
        {"werkzeug": "bash", "befehl": "cat /tmp/x"},
        {"werkzeug": "edit", "pfad": "a.py"},
        {"werkzeug": "write", "pfad": "b.py"},
        {"werkzeug": "unbekannt"},
        {"werkzeug": "bash", "befehl": None},
        {"werkzeug": "bash", "befehl": None},
    ]
    roh = json.dumps(spur.spur)
    for geheim in ("GEHEIM_ALT", "GEHEIM_NEU", "DATEI_INHALT", "SUCH_TEXT"):
        assert geheim not in roh


@pytest.mark.parametrize("typ", sorted(ca.PI_STRUKTUR_TYPEN))
def test_pi_each_measured_structure_event(typ):
    e = event(typ)
    assert e.kind == ap.KIND_ACTIVITY
    assert not e.ist_modellantwort()


@pytest.mark.parametrize("typ", ["tool_execution_start", "tool_execution_update", "tool_execution_end"])
def test_pi_tools_never_answer(typ):
    e = event(typ, result={"content": [{"type": "text", "text": "not answer"}]})
    assert e.kind == ap.KIND_TOOL and not e.text


def test_pi_session_id_native_field_only():
    assert event("session", id="sid", cwd="x").session_id == "sid"
    assert event("agent_start").session_id is None


@pytest.mark.parametrize("stop", sorted(ca.PI_STOP_GRUENDE - {"pending"}))
def test_pi_measured_stop_reasons(stop):
    # Known intermediate reasons (notably toolUse) are parseable, not proof of
    # successful completion: the envelope tests below assert the final verdict.
    e = event("message_end", message={"role": "assistant", "content": [], "stopReason": stop})
    assert e.kind != ap.KIND_UNKNOWN
    assert e.assistant
    assert e.aborted == (stop == "aborted")
    assert ca._ist_fehler_ereignis(e) == (stop == "error")


@pytest.mark.parametrize("raw", ["broken", "[]", "{}", '{"type":"future"}',
    '{"type":[]}', '{"type":"message_end","message":{"role":"assistant","stopReason":{}}}',
    '{"type":"message_end","message":{"role":"assistant","stopReason":"future"}}',
    '{"type":"message_end","message":{"role":"assistant","stopReason":"pending"}}',
    '{"type":"agent_settled","aborted":"false"}'])
def test_pi_unknown_fail_closed(raw):
    assert ca._pi_ereignis_aus_zeile(raw).kind == ap.KIND_UNKNOWN


@pytest.mark.parametrize("rolle", sorted(ca.PI_FREMDE_ROLLEN))
def test_pi_message_end_roles_are_activity_not_answer(rolle):
    """W-PI-1.4-NACHZUG-1: dokumentierte message_end-Rollen (Pi 1.4.0) sind
    Aktivität — nie Modellantwort, nie Fehler, nie fail-closed."""
    e = event("message_end", message={"role": rolle})
    assert e.kind == ap.KIND_ACTIVITY
    assert not e.ist_modellantwort() and not e.text and not e.assistant
    assert not ca._ist_fehler_ereignis(e)


def test_pi_invented_message_end_role_stays_unknown():
    """Gegenprobe: eine erfundene Rolle bleibt fail-closed unbekannt."""
    e = event("message_end", message={"role": "erfundene-rolle"})
    assert e.kind == ap.KIND_UNKNOWN


def test_pi_text_only_at_message_end():
    text = event("message_end", message={"role": "assistant", "stopReason": "stop",
        "content": [{"type": "text", "text": "one"}, {"type": "thinking", "thinking": "hidden"},
                    {"type": "text", "text": "two"}], "thinkingLevel": "low"})
    assert text.text == "onetwo" and text.ist_modellantwort()
    delta = event("message_update", assistantMessageEvent={"type": "text_delta", "delta": "one"})
    assert not delta.text and not delta.ist_modellantwort()


@pytest.mark.parametrize("case,reason,status", [
    ("error", "pi_assistant_error", "run_error"),
    # W-MW-9 / kontra: these are failures, not tolerated unknown-event answers.
    ("unknown", "pi_unbekanntes_ereignis", "run_error"),
    ("stop_unknown", "pi_endegrund_unbekannt", "run_error"),
    ("unsettled", "pi_strom_unvollstaendig", "run_error"),
    ("aborted", "pi_abgebrochen", "abgebrochen"),
    ("length", "pi_unvollstaendig", "run_error"),
    ("deferred", "pi_unvollstaendig", "run_error"),
    ("toolUse", "pi_unvollstaendig", "run_error"),
    ("pending", "pi_unbekanntes_ereignis", "run_error"),
    ("stop_aborted", "pi_abgebrochen", "abgebrochen")])
def test_pi_envelope_end_states(tmp_path, case, reason, status):
    ws = tmp_path / "work"
    ws.mkdir()
    strom = _strom("answer", stop="error" if case == "error" else
                   "unknown" if case == "stop_unknown" else
                   "aborted" if case == "stop_aborted" else
                   case if case in ("length", "deferred", "toolUse", "pending") else "stop",
                   fehler="provider failure", settle=case != "unsettled", aborted=case == "aborted")
    if case == "unknown":
        strom += '{"type":"new_event"}\n'
    cp, _ = _adapter(tmp_path, strom, ws)
    meta = _umschlag(cp)["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR
    assert meta["returncode"] == 0
    assert meta["abbruch_grund"] == reason and meta["run_status"] == status
    if case in ("length", "deferred", "toolUse"):
        assert meta["stop_reason"] == case
        assert meta["abbruch_beleg"] == "stopReason=" + case
        assert "Antwort nicht vollstaendig: stopReason=" + case in cp.stderr


def test_pi_tool_use_then_final_stop_is_ok(tmp_path):
    ws = tmp_path / "work"
    ws.mkdir()
    strom = _strom("calling tool", stop="toolUse", settle=False)
    # Native receipt ID must join a real start; an orphan is a broken stream.
    strom += json.dumps({"type": "tool_execution_start", "toolName": "read",
                         "toolCallId": "read_1", "args": {"path": "a.txt"}}) + "\n"
    strom += json.dumps({"type": "tool_execution_end", "toolName": "read",
                         "toolCallId": "read_1", "isError": False}) + "\n"
    strom += _strom("finished", stop="stop")
    cp, _ = _adapter(tmp_path, strom, ws)
    env = _umschlag(cp)
    assert cp.returncode == ca.EX_OK
    assert env["meta"]["run_status"] == "ok"
    assert env["meta"]["stop_reason"] == "stop"
    assert env["meta"]["abbruch_grund"] is None
    assert "finished" in env["raw_output"]
    assert "Antwort nicht vollstaendig" not in cp.stderr


def test_pi_error_retry_success_is_ok_no_early_kill(tmp_path):
    ws = tmp_path / "work"
    ws.mkdir()
    strom = _strom("", stop="error", fehler="transient overload", settle=False)
    strom += '{"type":"auto_retry_start","attempt":1}\n'
    strom += _strom("recovered")
    cp, _ = _adapter(tmp_path, strom, ws)
    env = _umschlag(cp)
    assert cp.returncode == 0
    assert env["raw_output"] == "recovered"
    assert env["meta"]["run_status"] == "ok"
    assert not env["meta"]["strukturierter_fehler"]


def test_pi_extension_error_is_not_cleared_by_assistant_success(tmp_path):
    ws = tmp_path / "work"
    ws.mkdir()
    strom = '{"type":"extension_error","error":"extension broke"}\n' + _strom("answer")
    cp, _ = _adapter(tmp_path, strom, ws)
    assert cp.returncode == ca.EX_RUN_ERROR
    assert _umschlag(cp)["meta"]["strukturierter_fehler"]


@pytest.mark.parametrize("length", [2000, 10000, 50000])
def test_pi_stdin_not_split_or_truncated(tmp_path, length):
    ws = tmp_path / "work with 'quote'"
    ws.mkdir()
    text = ("hello 'quotes' \"double\"\n" * length)[:length]
    cp, zeuge = _adapter(tmp_path, _strom("ok"), ws, auftrag=text)
    assert cp.returncode == 0
    assert json.loads(zeuge.read_text(encoding="utf-8"))["stdin"] == ca.PI_HELFER_STARTSATZ + "\n\n" + text


def _antwort_text(laenge):
    """Realistischer Antworttext (kein Gleichklang: der Secret-Scanner ist auf
    niederentropischen Wiederholungen superlinear — eigener Befund, nicht Pi)."""
    stueck = ("Antwortzeile %06d: Inhalt der Pi-Antwort mit wechselndem Text.\n")
    out = []
    gesamt = 0
    n = 0
    while gesamt < laenge:
        zeile = stueck % n
        out.append(zeile)
        gesamt += len(zeile)
        n += 1
    return "".join(out)[:laenge]


def test_pi_long_message_end_answer_is_read_completely(tmp_path):
    """D5: Pi schickt die ganze Antwort in EINER Zeile — >128 KiB bleibt gueltig."""
    ws = tmp_path / "work"
    ws.mkdir()
    text = _antwort_text(200000)
    assert len(text.encode("utf-8")) > ca.JSONL_RESTPUFFER_MAX
    cp, _ = _adapter(tmp_path, _strom(text), ws)
    env = _umschlag(cp)
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-400:])
    assert env["meta"]["run_status"] == "ok"
    assert env["raw_output"] == text


def test_pi_answer_over_the_pi_line_limit_is_named(tmp_path):
    """D5: ueber PI_ZEILE_MAX -> eigener Grund, nicht 'unbekanntes Ereignis'."""
    ws = tmp_path / "work"
    ws.mkdir()
    text = _antwort_text(ca.PI_ZEILE_MAX + 1000)
    cp, _ = _adapter(tmp_path, _strom(text), ws)
    meta = _umschlag(cp)["meta"]
    assert cp.returncode == ca.EX_RUN_ERROR
    assert meta["abbruch_grund"] == "pi_antwort_zu_lang"
    assert "art=pi_antwort_zu_lang" in meta["abbruch_beleg"], meta["abbruch_beleg"][:200]
    assert "bytes=" in meta["abbruch_beleg"]


def test_pi_argv_complete_tools_and_kernel_and_guard(tmp_path):
    # Schreibende Rolle als Attrappe im Arbeitsordner (die echten Bau-Rollen mit
    # Schreibrechten entfielen mit W-ABBAU-8; Werkzeug-Mapping bleibt gleich).
    rollen = tmp_path / ".opencode" / "agent"
    rollen.mkdir(parents=True)
    (rollen / "ks-bau-attrappe.md").write_text(
        "\n".join(["---", "description: Bau-Attrappe", "mode: all", "permission:", "  edit: allow",
                   "  bash: allow", "  webfetch: allow", "tools:", "  write: true", "  edit: true",
                   "  bash: true", "  webfetch: true", "---", "", "# Bau-Attrappe", ""]),
        encoding="utf-8")
    argv = ca._pi_argv("pi", "openai/gpt-6.1-sol", "max", "ks-bau-attrappe",
                       workspace_root=str(tmp_path), bau_modus=True)
    assert argv[argv.index("--tools") + 1] == "read,bash,edit,write"
    assert all(x in argv for x in ("--no-extensions", "--no-mcp", "--no-context-files", "--no-session"))
    assert str(ROOT / "AGENTS.md") in argv
    # F3a/W-PI-FREI-1: der bestehende Wächter laedt gezielt, aus dem Repo.
    argv_guard = ca._pi_argv("pi", "openai/gpt-6.1-sol", "max")
    assert argv_guard[argv_guard.index("--extension") + 1] == str(
        ROOT / ".pi" / "extensions" / "ks_gate.js")
    # Ticket #867/#4894: bei commandcode/ zwei weitere Erweiterungen, der Provider und die Session-Bruecke.
    wachter = str(ROOT / ".pi" / "extensions" / "ks_gate.js")
    erw = lambda a: [a[i + 1] for i, x in enumerate(a) if x == "--extension"]
    assert erw(argv_guard) == [wachter]  # Nicht-commandcode: nur der Waechter
    argv_cc = ca._pi_argv("pi", "commandcode/z-ai/glm-5.3-flash", "max")
    bruecke = str(ROOT / ".pi" / "extensions" / "ks_commandcode_session.js")
    assert erw(argv_cc) == [wachter, ca.PI_COMMANDCODE_ERWEITERUNG, bruecke]
    assert ca.PI_COMMANDCODE_ERWEITERUNG == "npm:pi-commandcode-provider"
    with pytest.raises(ValueError):
        ca._pi_argv("pi", "openai/gpt-6.1-sol", "invented")
    ca._pi_temp_aufraeumen()


def test_pi_guard_extension_tools_contract_unchanged():
    """F3a: das Laden des Wächters darf das Werkzeugprofil NICHT erweitern —
    lesende Rolle bleibt read,grep,find,ls, Bau bleibt read,bash,edit,write."""
    for kwargs, erwartet in (
            ({"rolle": "ks-recon-existenz"}, "read,grep,find,ls"),
            ({"bau_modus": True}, "read,bash,edit,write"),
            ({}, "read,grep,find,ls")):
        argv = ca._pi_argv("pi", "openai/gpt-6.1-sol", "max", **kwargs)
        assert argv[argv.index("--tools") + 1] == erwartet, kwargs
        assert argv[argv.index("--extension") + 1] == str(
            ROOT / ".pi" / "extensions" / "ks_gate.js")
    ca._pi_temp_aufraeumen()


def test_pi_guard_extension_follows_control_root_and_fails_loud(tmp_path):
    """F3a: abweichender Kontrollordner — der Wächter kommt DORT her, nicht aus
    dem Repo (kein stiller Rückfall); fehlt er, bricht der Auftragsweg laut ab."""
    control = tmp_path / "kontrolle"
    (control / ".pi" / "extensions").mkdir(parents=True)
    (control / "AGENTS.md").write_text("# Kontrolle\n", encoding="utf-8")
    import shutil
    shutil.copyfile(ROOT / ".pi" / "extensions" / "ks_gate.js",
                    control / ".pi" / "extensions" / "ks_gate.js")
    argv = ca._pi_argv("pi", "openai/gpt-6.1-sol", None,
                       control_root=str(control))
    assert argv[argv.index("--extension") + 1] == str(
        control / ".pi" / "extensions" / "ks_gate.js")
    assert str(control / "AGENTS.md") in argv and argv.count("--extension") == 1
    ca._pi_temp_aufraeumen()
    # Fehlender Wächter: ValueError mit Pfad, kein Lauf, kein stiller Ersatz.
    leer = tmp_path / "leer"
    leer.mkdir()
    (leer / "AGENTS.md").write_text("# Kontrolle\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Waechter"):
        ca._pi_argv("pi", "openai/gpt-6.1-sol", None, control_root=str(leer))
    ca._pi_temp_aufraeumen()


def test_pi_argv_commandcode_session_bruecke(tmp_path):
    """#4894: fuer `commandcode/`-Modelle laedt die Session-Bruecke als dritte
    Erweiterung, aus derselben Pfad-Quelle wie der Waechter; andere Provider
    bekommen sie nicht."""
    wachter = str(ROOT / ".pi" / "extensions" / "ks_gate.js")
    bruecke = ROOT / ".pi" / "extensions" / "ks_commandcode_session.js"
    erw = lambda a: [a[i + 1] for i, x in enumerate(a) if x == "--extension"]
    assert bruecke.is_file(), bruecke
    argv_cc = ca._pi_argv("pi", "commandcode/z-ai/glm-5.3-flash", "max")
    assert erw(argv_cc) == [wachter, ca.PI_COMMANDCODE_ERWEITERUNG, str(bruecke)]
    assert erw(ca._pi_argv("pi", "openai/gpt-6.1-sol", "max")) == [wachter]
    ca._pi_temp_aufraeumen()
    # Abweichender Kontrollordner: die Bruecke kommt DORT her, nicht aus dem Repo.
    import shutil
    control = tmp_path / "kontrolle"
    (control / ".pi" / "extensions").mkdir(parents=True)
    (control / "AGENTS.md").write_text("# Kontrolle\n", encoding="utf-8")
    for name in ("ks_gate.js", "ks_commandcode_session.js"):
        shutil.copyfile(ROOT / ".pi" / "extensions" / name,
                        control / ".pi" / "extensions" / name)
    argv = ca._pi_argv("pi", "commandcode/z-ai/glm-5.3-flash", None,
                       control_root=str(control))
    assert erw(argv) == [str(control / ".pi" / "extensions" / "ks_gate.js"),
                         ca.PI_COMMANDCODE_ERWEITERUNG,
                         str(control / ".pi" / "extensions" / "ks_commandcode_session.js")]
    ca._pi_temp_aufraeumen()


def test_pi_argv_commandcode_session_bruecke_fehlt_laut(tmp_path):
    """#4894: fehlt die Bruecke im Kontrollordner, bricht `_pi_argv()` fuer ein
    `commandcode/`-Modell laut mit dem Pfad ab — kein stiller Verzicht und kein
    Rueckfall auf die Repo-Datei."""
    import shutil
    control = tmp_path / "kontrolle"
    (control / ".pi" / "extensions").mkdir(parents=True)
    (control / "AGENTS.md").write_text("# Kontrolle\n", encoding="utf-8")
    shutil.copyfile(ROOT / ".pi" / "extensions" / "ks_gate.js",
                    control / ".pi" / "extensions" / "ks_gate.js")
    fehlend = control / ".pi" / "extensions" / "ks_commandcode_session.js"
    with pytest.raises(ValueError) as fehler:
        ca._pi_argv("pi", "commandcode/z-ai/glm-5.3-flash", "max",
                    control_root=str(control))
    assert str(fehlend) in str(fehler.value)
    # Andere Provider brauchen die Bruecke nicht und laufen weiter.
    argv = ca._pi_argv("pi", "openai/gpt-6.1-sol", "max", control_root=str(control))
    assert [argv[i + 1] for i, x in enumerate(argv) if x == "--extension"] == [
        str(control / ".pi" / "extensions" / "ks_gate.js")]
    ca._pi_temp_aufraeumen()


def test_pi_read_role_is_explicit_complete_replacement():
    argv = ca._pi_argv("pi", "openai/gpt-6-luna", "low", "ks-recon-existenz", workspace_root=str(ROOT))
    assert argv[argv.index("--tools") + 1] == "read,grep,find,ls"
    assert "--no-mcp" in argv and "--no-extensions" in argv
    ca._pi_temp_aufraeumen()


def test_pi_role_text_is_a_temp_file_not_argv(tmp_path):
    """D1: Rollenkoerper als Datei; argv traegt nur den Pfad (Plan :182).

    Fixture synthetisch seit #4089 (O9 kuerzte ks-code-auditor)."""
    ws = tmp_path / "work"
    (ws / ".opencode" / "agent").mkdir(parents=True)
    zeile = "Pruefpunkt: Rollentext fuer den langen Prueffall, nur Fuelltext.\n"
    text = ("---\ndescription: lange Pruefrolle\ntools:\n  write: false\n  edit: false\n"
            "permission:\n  edit: deny\n  bash: deny\n---\n# lange-rolle\n\n"
            + zeile * (20000 // len(zeile) + 1))
    (ws / ".opencode/agent/lange-rolle.md").write_text(text, encoding="utf-8")
    koerper = text.split("---", 2)[2].strip()
    assert len(koerper) > 16000, "Prueffall braucht den langen Rollentext"
    assert len(koerper) > ca.PI_CMD_ARGV_MAX, "Koerper muss die argv-Grenze sprengen"
    argv = ca._pi_argv("pi", "openai/gpt-6.1-sol", "max", "lange-rolle",
                       workspace_root=str(ws))
    pfade = [argv[i + 1] for i, a in enumerate(argv[:-1])
             if a == "--append-system-prompt"]
    assert len(pfade) == 2 and pfade[0].endswith("AGENTS.md")
    assert Path(pfade[1]).is_file()
    assert Path(pfade[1]).read_text(encoding="utf-8") == koerper
    assert koerper not in argv and "mode: all" not in " ".join(argv)
    gesamt = sum(len(str(a)) + 3 for a in ["pi"] + [str(a) for a in argv])
    assert gesamt < ca.PI_CMD_ARGV_MAX, gesamt
    ca._pi_temp_aufraeumen()
    assert not Path(pfade[1]).exists(), "Rollendatei muss nach dem Lauf weg sein"


def test_pi_role_file_lives_outside_the_workspace(tmp_path):
    ws = tmp_path / "work"
    (ws / ".opencode" / "agent").mkdir(parents=True)
    (ws / ".opencode/agent/lese.md").write_text(
        "---\ntools:\n  write: false\n  edit: false\n  bash: false\n"
        "permission:\n  edit: deny\n  bash: deny\n---\n# lese\n\nText\n",
        encoding="utf-8")
    argv = ca._pi_argv("pi", "openai/gpt-6-luna", None, "lese", workspace_root=str(ws))
    pfad = Path(argv[argv.index("--tools") - 1])
    assert pfad.is_file() and ws.resolve() not in pfad.resolve().parents
    ca._pi_temp_aufraeumen()


@pytest.mark.skipif(os.name != "nt", reason="pi.cmd/cmd.exe-Grenze (8191 Zeichen) gibt es nur unter Windows")
def test_pi_cmd_fallback_blocked_at_cmd_limit(tmp_path):
    """D1b: der pi.cmd-Rueckfall laeuft durch cmd.exe (8191 Zeichen)."""
    zu_lang = ["x" * ca.PI_CMD_ARGV_MAX]
    grund = ca._pi_cmd_grenze(str(tmp_path / "pi.cmd"), zu_lang)
    assert grund and str(ca.PI_CMD_ARGV_MAX) in grund and "gesperrt" in grund
    assert ca._pi_cmd_grenze(("node", "cli.js"), zu_lang) is None
    assert ca._pi_cmd_grenze(str(tmp_path / "pi.cmd"), ["--print"]) is None


def test_pi_no_role_tools_follow_the_build_permission():
    """Opus-Hinweis 1: ohne Rolle entscheidet --erlaube-datei-schreiben."""
    ohne = ca._pi_argv("pi", "openai/gpt-6-luna", None)
    assert ohne[ohne.index("--tools") + 1] == "read,grep,find,ls"
    mit = ca._pi_argv("pi", "openai/gpt-6-luna", None, bau_modus=True)
    assert mit[mit.index("--tools") + 1] == "read,bash,edit,write"


def test_pi_helfer_startsatz_pfade_existieren():
    """W-RK-6 E1: die im Start-Satz genannten Pfade muessen im Repo liegen
    (faengt Umbenennungen von regeln/_wegweiser/)."""
    import re
    pfade = re.findall(r"regeln/[^\s]*", ca.PI_HELFER_STARTSATZ)
    assert "regeln/_wegweiser/gilt-immer.md" in pfade
    assert "regeln/_wegweiser/" in pfade
    for pfad in pfade:
        assert (ROOT / pfad).exists(), pfad
    assert (ROOT / "regeln" / "_wegweiser" / "gilt-immer.md").is_file()
    assert (ROOT / "regeln" / "_wegweiser").is_dir()


def _rolle_anlegen(ws, name, kopf):
    ordner = ws / ".opencode" / "agent"
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / (name + ".md")).write_text(
        "---\n%s\n---\n# %s\n\nText\n" % (kopf, name), encoding="utf-8")
    return ca._pi_argv("pi", "openai/gpt-6-luna", None, name,
                       workspace_root=str(ws), bau_modus=True)


_SCHREIB_TOOLS = "tools:\n  write: true\n  edit: true\n  bash: true\n"


@pytest.mark.parametrize("kopf", [
    _SCHREIB_TOOLS + "permission:\n  edit: deny\n  bash: allow\n",
    _SCHREIB_TOOLS + "permission:\n  edit: allow\n  bash: deny\n",
    _SCHREIB_TOOLS + "permission:\n  write: deny\n  edit: allow\n  bash: allow\n",
    _SCHREIB_TOOLS + "permission:\n  edit: allow\n  bash: ask\n",
])
def test_pi_permission_deny_and_ask_never_reach_write_tools(tmp_path, kopf):
    """D4: deny sperrt; ask gilt im nicht-interaktiven Lauf als deny; write zaehlt."""
    argv = _rolle_anlegen(tmp_path, "probe", kopf)
    assert argv[argv.index("--tools") + 1] == "read,grep,find,ls"
    ca._pi_temp_aufraeumen()


def test_pi_unknown_permission_value_is_rejected(tmp_path):
    kopf = _SCHREIB_TOOLS + "permission:\n  edit: allow\n  bash: blockiert\n"
    with pytest.raises(ValueError, match="unbekannter Rechte-Wert"):
        _rolle_anlegen(tmp_path, "probe", kopf)
    ca._pi_temp_aufraeumen()


def test_pi_pattern_permission_rules_are_rejected(tmp_path):
    """D4/Opus 3: Muster-Regeln kann Pi nicht abbilden -> laut abgewiesen."""
    kopf = _SCHREIB_TOOLS + 'permission:\n  bash:\n    "git *": allow\n    "*": deny\n'
    with pytest.raises(ValueError, match="nicht abbildbar|Muster"):
        _rolle_anlegen(tmp_path, "probe", kopf)
    kopf_inline = _SCHREIB_TOOLS + 'permission:\n  bash: {"git *": allow, "*": deny}\n'
    with pytest.raises(ValueError, match="Block|Einzelregeln|abbildbar"):
        _rolle_anlegen(tmp_path, "probe", kopf_inline)


def test_pi_tools_true_without_permission_grant_is_read_only(tmp_path):
    kopf = "tools:\n  write: true\n  edit: true\n  bash: false\npermission:\n  edit: allow\n  bash: allow\n"
    argv = _rolle_anlegen(tmp_path, "probe2", kopf)
    assert argv[argv.index("--tools") + 1] == "read,grep,find,ls"
    ca._pi_temp_aufraeumen()


def test_pi_role_without_build_path_never_writes(tmp_path):
    """Fail-closed auch mit Schreib-Rolle: ohne --erlaube-datei-schreiben lesend."""
    kopf = _SCHREIB_TOOLS + "permission:\n  edit: allow\n  bash: allow\n"
    _rolle_anlegen(tmp_path, "probe3", kopf)
    ca._pi_temp_aufraeumen()
    argv = ca._pi_argv("pi", "openai/gpt-6-luna", None, "probe3",
                       workspace_root=str(tmp_path))
    assert argv[argv.index("--tools") + 1] == "read,grep,find,ls"
    ca._pi_temp_aufraeumen()


def test_pi_role_reader_needs_no_yaml_package():
    """D2: keine neue Abhaengigkeit (requirements-adapter.txt pinnt nur json5)."""
    quelle = Path(ca.__file__).read_text(encoding="utf-8")
    assert "import yaml" not in quelle



def test_pi_clamp_is_loud_and_in_meta(tmp_path):
    ws = tmp_path / "work"
    ws.mkdir()
    cp, _ = _adapter(tmp_path, _strom("ok", thinking="minimal"), ws, effort="max")
    assert "max" in cp.stderr and "minimal" in cp.stderr
    assert _umschlag(cp)["meta"]["thinking_abweichung"] == {"verlangt": "max", "gemessen": "minimal"}


def test_pi_windows_probe_abort_stream_is_unsettled(tmp_path):
    ws = tmp_path / "work"
    ws.mkdir()
    # W-PI-1a_windows_probe.md:111-116: final two native events, no settled.
    strom = (ROOT / "tests/fixtures/pi_probe/windows_abort_tail.jsonl").read_text(encoding="utf-8")
    cp, _ = _adapter(tmp_path, strom, ws)
    # Same native tail and same failure; contract gives missing completion its own reason.
    assert _umschlag(cp)["meta"]["abbruch_grund"] == "pi_strom_unvollstaendig"
    assert "agent_settled" in _umschlag(cp)["meta"]["abbruch_beleg"]


@pytest.mark.skipif(os.name != "nt", reason="Windows-specific npm shim contract")
def test_pi_resolver_node_direct_and_loud_shim(monkeypatch, tmp_path, capsys):
    shim = tmp_path / "pi.cmd"
    js = tmp_path / "node_modules/@earendil-works/pi-coding-agent/dist/bundle/cli.js"
    js.parent.mkdir(parents=True)
    js.write_text("synthetic", encoding="utf-8")
    monkeypatch.setattr(ca, "which", lambda n: str(tmp_path / "node.exe") if n == "node" else str(shim))
    resolved = ca._resolve_bin("pi")
    assert resolved == (str(tmp_path / "node.exe"), str(js))
    assert ca._pi_argv(resolved, "openai/gpt-6-luna", None)[:2] == list(resolved)
    js.unlink()
    assert ca._resolve_bin("pi") == str(shim)
    assert "FALLBACK_PI_CMD" in capsys.readouterr().err


def test_pi_fixture_e0_model_end_verbatim():
    # Selected E0 M4 raw lines, not hand-shaped text-delta fixtures.
    path = ROOT / "tests/fixtures/pi_probe/e0_m4_selected.jsonl"
    events = [ca._pi_ereignis_aus_zeile(z) for z in path.read_text(encoding="utf-8").splitlines()]
    assert all(e.kind != ap.KIND_UNKNOWN for e in events)
    assert "".join(e.text for e in events if e.ist_modellantwort()) == "E0-M4-OK"


def _pi_lese(proto, typ, call, **kw):
    obj = {"type": typ, "toolName": "read", "toolCallId": call}
    obj.update(kw)
    proto.zeile(json.dumps(obj))


def _pi_proto(tmp_path):
    erlaubt = tmp_path / "a.md"
    erlaubt.write_text("x", encoding="utf-8")
    return ca.PapierLeseProtokoll("pi", [erlaubt], tmp_path)


def test_pi_fremd_read_success_is_fremd_gelesen(tmp_path):
    p = _pi_proto(tmp_path)
    fremd = str((tmp_path / "f.md").resolve())
    _pi_lese(p, "tool_execution_start", "c1", args={"path": fremd})
    _pi_lese(p, "tool_execution_end", "c1", isError=False)
    n = p.nachweis()
    assert n["fremd_gelesen"] == [fremd]
    assert n["fremd_versucht"] == []


def test_pi_fremd_read_error_is_only_versucht(tmp_path):
    p = _pi_proto(tmp_path)
    fremd = str((tmp_path / "f.md").resolve())
    _pi_lese(p, "tool_execution_start", "c1", args={"path": fremd})
    _pi_lese(p, "tool_execution_end", "c1", isError=True)
    n = p.nachweis()
    assert n["fremd_gelesen"] == []
    assert n["fremd_versucht"] == [fremd]


def test_pi_fremd_end_order_swapped_is_matched_by_call_id(tmp_path):
    p = _pi_proto(tmp_path)
    f1 = str((tmp_path / "f1.md").resolve())
    f2 = str((tmp_path / "f2.md").resolve())
    _pi_lese(p, "tool_execution_start", "c1", args={"path": f1})
    _pi_lese(p, "tool_execution_start", "c2", args={"path": f2})
    _pi_lese(p, "tool_execution_end", "c2", isError=True)
    _pi_lese(p, "tool_execution_end", "c1", isError=False)
    n = p.nachweis()
    assert n["fremd_gelesen"] == [f1]
    assert n["fremd_versucht"] == [f2]


def test_pi_fremd_start_without_end_is_versucht(tmp_path):
    p = _pi_proto(tmp_path)
    fremd = str((tmp_path / "f.md").resolve())
    _pi_lese(p, "tool_execution_start", "c1", args={"path": fremd})
    n = p.nachweis()
    assert n["fremd_gelesen"] == []
    assert n["fremd_versucht"] == [fremd]


def test_pi_verbrauch_meta_bleibt_und_zahlen_stehen_bereit(tmp_path):
    """W6 E2: `meta.pi_verbrauch` bleibt erhalten und wird nur additiv erweitert
    (`pflicht_fehlt`, `cache_fehlt`); daraus bildet der Adapter die Zahlen fuer den Baustein."""
    ws = tmp_path / "work"
    ws.mkdir()
    strom = "\n".join(json.dumps(e) for e in (_usage_event(n=1), _usage_event(n=2)))
    cp, _ = _adapter(tmp_path, strom + '\n{"type":"agent_settled"}\n', ws)
    v = _umschlag(cp)["meta"]["pi_verbrauch"]
    assert (v["eingabe"], v["cache_lesen"], v["cache_schreiben"], v["ausgabe"]) == (
        3, 6, 9, 12)


def _pi_cmd_run(monkeypatch, tmp_path, events):
    """Echter Weg: `cmd_run` in-process (KS_FAKE_CLI-Attrappe, Spur an). Sammel-
    Dienst/Langfuse-Vorpruefung stumm (kein Netz), sonst unveraendert."""
    from test_pi_beispiele import _FAKE_PI
    ws = tmp_path / "work"
    ws.mkdir()
    strom = "\n".join(json.dumps(e) for e in events) + '\n{"type":"agent_settled"}\n'
    sf = tmp_path / "strom.jsonl"
    sf.write_text(strom, encoding="utf-8")
    pf = tmp_path / "auftrag.md"
    pf.write_text("Auftrag.", encoding="utf-8")
    monkeypatch.setenv("KS_FAKE_CLI", str(_FAKE_PI))
    monkeypatch.delenv("KS_FAKE_CLI_ARGS", raising=False)
    monkeypatch.setenv("FAKE_PI_STROM", str(sf))
    monkeypatch.setenv("FAKE_PI_ZEUGE", str(tmp_path / "zeuge.json"))
    monkeypatch.setenv(ca.TRACE_SCHALTER_VAR, "true")
    monkeypatch.setattr(ca, "_collector_sicherstellen", lambda: None)
    monkeypatch.setattr(ca, "_langfuse_pruefen", lambda: None)
    args = types.SimpleNamespace(cli="pi", model="glm-5.2", prompt_file=str(pf),
                                 effort=None, timeout=60,
                                 workspace_root=str(ws).replace("\\", "/"))
    return ca.cmd_run(args)


def test_pi_zahlen_gehen_im_cmd_run_an_den_baustein(monkeypatch, tmp_path, capsys):
    """W6 E2, echter Code-Weg: `cmd_run` ordnet die Pi-Zahlen selbst zu und ruft
    `_verbrauch_in_spur`; der Test faengt nur den Aufruf ab (keine Nachbildung der
    Zuordnung): input->input_tokens, output->output_tokens, cacheRead->cache_read,
    cacheWrite->cache_creation; Eingabe GESAMT: input_tokens = input+cacheRead+
    cacheWrite (3+6+9=18), total_tokens = input_tokens+output (18+12=30)."""
    aufrufe = []

    def _fang(kurzname, modell, zahlen):
        aufrufe.append((kurzname, modell, zahlen))
        return kurzname

    monkeypatch.setattr(ca, "_verbrauch_in_spur", _fang)
    _pi_cmd_run(monkeypatch, tmp_path, [_usage_event(n=1), _usage_event(n=2)])
    capsys.readouterr()
    assert aufrufe == [("pi", "glm-5.2", {
        "input_tokens": 18, "output_tokens": 12, "total_tokens": 30,
        "cache_read": 6, "cache_creation": 9})]


def test_pi_ohne_anfragen_keine_zahlen_an_den_baustein(monkeypatch, tmp_path, capsys):
    """Keine Anfrage im Strom -> `cmd_run` reicht `None` weiter (nie erfundene Nullen)."""
    aufrufe = []
    monkeypatch.setattr(ca, "_verbrauch_in_spur",
                        lambda k, m, z: aufrufe.append(z) or "fehlt")
    _pi_cmd_run(monkeypatch, tmp_path, [])
    capsys.readouterr()
    assert aufrufe == [None]


def test_pi_cmd_run_erzeugt_generation_mit_usage_metadata(monkeypatch, tmp_path, capsys):
    """Ganze Kette ohne Abfang: `cmd_run` -> Baustein -> `langsmith.trace`
    (Attrappe) mit Modell und `usage_metadata`."""
    gesehen = []

    class _Lauf:
        def __init__(self, kw):
            self.kw = kw

        def __enter__(self):
            return self

        def end(self, outputs=None):
            self.kw["outputs"] = outputs

        def __exit__(self, *a):
            gesehen.append(self.kw)
            return False

    modul = types.ModuleType("langsmith")
    modul.trace = lambda **kw: _Lauf(kw)
    monkeypatch.setitem(sys.modules, "langsmith", modul)
    _pi_cmd_run(monkeypatch, tmp_path, [_usage_event(n=1), _usage_event(n=2)])
    capsys.readouterr()
    assert len(gesehen) == 1
    assert gesehen[0]["outputs"]["usage_metadata"] == {
        "input_tokens": 18, "output_tokens": 12, "total_tokens": 30,
        "input_token_details": {"cache_read": 6, "cache_creation": 9}}
    assert gesehen[0]["metadata"]["ls_model_name"] == "glm-5.2"
    assert ca._LETZTER_LAUF["verbrauch_quelle"] == "pi"


def _fang_generationen(monkeypatch):
    gesehen = []

    class _Lauf:
        def __init__(self, kw):
            self.kw = kw

        def __enter__(self):
            return self

        def end(self, outputs=None):
            self.kw["outputs"] = outputs

        def __exit__(self, *a):
            gesehen.append(self.kw)
            return False

    modul = types.ModuleType("langsmith")
    modul.trace = lambda **kw: _Lauf(kw)
    monkeypatch.setitem(sys.modules, "langsmith", modul)
    return gesehen


def test_pi_fehlende_pflichtzahl_keine_generation_unvollstaendig(monkeypatch, tmp_path, capsys):
    """B2: `output` fehlt in einer Antwort -> keine Generation, keine Null als
    Messwert; die Huelle traegt `unvollstaendig` (nicht `pi`, nicht `fehlt`)."""
    gesehen = _fang_generationen(monkeypatch)
    ohne_output = {"type": "message_end", "message": {"role": "assistant",
        "stopReason": "stop", "content": [{"type": "text", "text": "x"}],
        "usage": {"input": 5}}}
    ca._LETZTER_LAUF.clear()
    _pi_cmd_run(monkeypatch, tmp_path, [_usage_event(n=1), ohne_output])
    capsys.readouterr()
    assert gesehen == []
    assert ca._LETZTER_LAUF["verbrauch_quelle"] == "unvollstaendig"


def test_pi_ohne_cachefelder_keine_cache_details_huelle_cache_fehlt(monkeypatch, tmp_path, capsys):
    """Audit R2: meldet pi nur `input`/`output` (Cache-Felder fehlen), geht die
    gemeldete Eingabe OHNE Cache-Anteil in die Generation, ohne Cache-Details
    (keine Null als Messwert); die Huelle traegt `verbrauch_cache="fehlt"`."""
    gesehen = _fang_generationen(monkeypatch)
    nur_pflicht = {"type": "message_end", "message": {"role": "assistant",
        "stopReason": "stop", "content": [{"type": "text", "text": "x"}],
        "usage": {"input": 5, "output": 3}}}
    ca._LETZTER_LAUF.clear()
    _pi_cmd_run(monkeypatch, tmp_path, [nur_pflicht])
    capsys.readouterr()
    assert len(gesehen) == 1
    assert gesehen[0]["outputs"]["usage_metadata"] == {
        "input_tokens": 5, "output_tokens": 3, "total_tokens": 8}
    assert ca._LETZTER_LAUF["verbrauch_quelle"] == "pi_unvollstaendig"
    assert ca._LETZTER_LAUF["verbrauch_cache"] == "fehlt"


def test_pi_mit_allen_feldern_traegt_kein_verbrauch_cache(monkeypatch, tmp_path, capsys):
    _fang_generationen(monkeypatch)
    ca._LETZTER_LAUF.clear()
    _pi_cmd_run(monkeypatch, tmp_path, [_usage_event(n=1), _usage_event(n=2)])
    capsys.readouterr()
    assert "verbrauch_cache" not in ca._LETZTER_LAUF


def test_pi_verbrauch_zaehlt_fehlende_cachefelder():
    v = ca.PiVerbrauch()
    v.zeile(json.dumps(_usage_event(n=1)))
    assert v.daten["cache_fehlt"] == 0
    v.zeile(json.dumps({"type": "message_end", "message": {"role": "assistant",
        "usage": {"input": 5, "output": 3, "cacheRead": 2}}}))
    assert v.daten["cache_fehlt"] == 1 and v.daten["pflicht_fehlt"] == 0


def test_pi_verbrauch_zaehlt_fehlende_pflichtzahlen():
    v = ca.PiVerbrauch()
    v.zeile(json.dumps(_usage_event(n=1)))
    assert v.daten["pflicht_fehlt"] == 0
    v.zeile(json.dumps({"type": "message_end", "message": {"role": "assistant",
                                                           "usage": {"input": 5}}}))
    assert v.daten["pflicht_fehlt"] == 1 and v.daten["anfragen"] == 2


def test_pi_exporter_bildet_eingabe_gesamt_am_attribut(monkeypatch, tmp_path, capsys):
    """Echter installierter langsmith-Exporter (offline): aus dem, was `cmd_run`
    der Generation mitgibt, bildet er `gen_ai.usage.input_tokens` = 18 und
    `total_tokens` = 30 (Cache steckt in der Eingabe, nicht daneben)."""
    from unittest.mock import MagicMock
    from langsmith._internal.otel._otel_exporter import OTELExporter
    gesehen = _fang_generationen(monkeypatch)
    _pi_cmd_run(monkeypatch, tmp_path, [_usage_event(n=1), _usage_event(n=2)])
    capsys.readouterr()
    assert len(gesehen) == 1
    exporter = OTELExporter.__new__(OTELExporter)
    span = MagicMock()
    op = types.SimpleNamespace(inputs=None, outputs=json.dumps(gesehen[0]["outputs"]).encode())
    exporter._set_io_attributes(span, op)
    attr = {c.args[0]: c.args[1] for c in span.set_attribute.call_args_list}
    assert attr["gen_ai.usage.input_tokens"] == 18
    assert attr["gen_ai.usage.output_tokens"] == 12
    assert attr["gen_ai.usage.total_tokens"] == 30
