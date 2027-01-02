"""MW9-E2: real native stream -> cmd_run -> run_adapter -> classification/merker.

Only process boundaries are fake; all persistence is in tmp_path. No CLI starts.
V5: neighbour/load probe belongs to the router per the build brief.
Nearest tests, traceability and uncovered boundaries: e2_BAUBERICHT.md.
"""
import contextlib
import io
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

import adapter_puls
import cli_adapter as ca
import eskalation
import gegencheck as gc
import pruefer_rotation

REPO = Path(__file__).resolve().parents[1]
BELEG = "rate_limit_event status=rejected (hartes Limit erreicht)"


def _limit(**info):
    # Native schema: test_cli_adapter::test_e3_rate_limit_event_status_bewusst.
    return {"type": "rate_limit_event", "session_id": "s1", "uuid": "u2",
            "rate_limit_info": info}


def _antwort(text="VERDIKT GO"):
    return [{"type": "assistant", "session_id": "s1", "message": {
        "content": [{"type": "text", "text": text}], "stop_reason": "end_turn"}},
        {"type": "result", "session_id": "s1", "subtype": "success",
         "is_error": False, "stop_reason": "end_turn", "result": text}]


class _Prozess:
    """EOF-complete child exercises the race where the immediate kill is missed."""
    pid = 4242  # synthetic only, never passed to a real kill function
    returncode = 0

    def __init__(self, rows):
        self.stdin = io.BytesIO()
        self.stdout = io.BytesIO((chr(10).join(json.dumps(r) for r in rows) + chr(10)).encode())
        self.stderr = io.BytesIO()

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        return self.returncode


@pytest.fixture
def lauf(monkeypatch, tmp_path):
    for key in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(key, str(tmp_path))
    monkeypatch.setenv("KS_SPUREN_AN", "0")
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    monkeypatch.setattr(ca, "_LETZTER_LAUF", {})
    monkeypatch.setattr(ca, "_KIND_TELEMETRIE", {})
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fixture-claude")
    # Hard guard: unexpected foreign/auxiliary starts fail, not reach the host.
    monkeypatch.setattr(ca.subprocess, "Popen", lambda *a, **k: pytest.fail("real Popen"))
    def git_ort(argv, **kwargs):
        # Import-time read-only Git discovery is also a foreign-process boundary.
        assert argv == ["git", "-C", REPO.as_posix(), "rev-parse",
                        "--path-format=absolute", "--git-common-dir", "--show-toplevel"]
        git = REPO / ".git"
        if git.is_file():
            git = Path(git.read_text(encoding="utf-8").strip().removeprefix("gitdir: "))
            git = git.parent.parent
        return subprocess.CompletedProcess(argv, 0, f"{git.as_posix()}{chr(10)}{REPO.as_posix()}{chr(10)}", "")

    monkeypatch.setattr(ca.subprocess, "run", git_ort)
    monkeypatch.setattr(ca, "_kill_tree", lambda p: pytest.fail("unexpected process kill"))
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Offline-Auftrag, keine echte Arbeit.", encoding="utf-8")
    spawn = ca._spawn

    def run(rows, zeitgrenze=False):
        proc = _Prozess(rows)
        monkeypatch.setattr(ca.lastsicht, "starte", lambda *a, **k: proc)
        huelle = {}

        def spawn_mit_zeitgrenze(*args, **kwargs):
            # V3: inject the OS-boundary exception after the real parser, no sleep.
            out, err, _ = spawn(*args, **kwargs)
            raise subprocess.TimeoutExpired(args[0], args[2], output=out, stderr=err)

        monkeypatch.setattr(ca, "_spawn", spawn_mit_zeitgrenze if zeitgrenze else spawn)

        def adapter_prozess(argv, puls_datei, **kwargs):
            # Only replace the adapter subprocess, not its envelope reader.
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                # cmd_run is the requested adapter entry; main's unrelated Git
                # kernel watcher is outside this offline integration boundary.
                code = ca.cmd_run(SimpleNamespace(
                    cli=argv[argv.index("--cli") + 1],
                    model=argv[argv.index("--model") + 1],
                    lauf_rolle=argv[argv.index("--lauf-rolle") + 1],
                    prompt_file=str(prompt),
                    effort=None, timeout=1 if zeitgrenze else 0,
                    workspace_root=str(tmp_path), control_root=str(REPO),
                    set_id="ticket-2657", welle_id="W-MW-9"))
            huelle.update(json.loads(out.getvalue()))
            return code, out.getvalue(), err.getvalue()

        monkeypatch.setattr(adapter_puls, "warte_beobachtet", adapter_prozess)
        finding = gc.run_adapter("claude", "sonnet", prompt, 1 if zeitgrenze else None,
                                 set_id="ticket-2657", welle_id="W-MW-9")
        finding["verdict"] = None  # same failure finding consumed by classify
        return huelle, finding
    return run


def _lage(finding, code=gc.EX_RUN_ERROR):
    return eskalation.classify({}, {"exit_code": code, "findings": [finding]})


def _merken(finding, tmp_path):
    pfad = str(tmp_path / "nur-dieser-test-sperren.json")
    meldungen = []
    gc._merke_kontingent_sperren([finding], pfad=pfad, melder=meldungen.append,
                                jetzt=1800000000)
    assert not any("WARNUNG" in m for m in meldungen), meldungen
    return pruefer_rotation.lies_sperren(pfad, jetzt=1800000000)


@pytest.mark.parametrize("wiederholung", range(3))
@pytest.mark.parametrize("nachlauf", [False, True])
@pytest.mark.parametrize("fenster", ("five_hour", "seven_day"))
@pytest.mark.parametrize("info", [{"status": "rejected"},
                                  {"status": "rejected", "isUsingOverage": False}])
def test_harte_absage_erreicht_klassifikation_und_konto_merker(
        lauf, tmp_path, wiederholung, nachlauf, info, fenster):
    rows = [_limit(**info, rateLimitType=fenster)]
    if nachlauf:
        rows.append({"type": "result", "is_error": True,
                     "api_error_status": 500, "result": "Internal server error"})
    env, finding = lauf(rows)
    assert set(env) == {"cli", "model", "raw_output", "meta"}
    assert env["raw_output"] == ""
    assert finding["adapter_exit"] == ca.EX_RUN_ERROR
    assert finding["returncode"] == 0
    assert finding["run_status"] == "run_error"
    assert finding["strukturierter_fehler"] is True
    assert finding["strukturierter_fehler_art"] == "provider"
    assert finding["strukturierter_fehler_text"] == BELEG
    lage = _lage(finding)
    sperren = _merken(finding, tmp_path)
    # Both targets evaluated BEFORE asserting, so RED proves both missing effects.
    assert (lage, set(sperren)) == (
        eskalation.Situation.PRUEF_INFRA_LIMIT, {gc.konto("sonnet", cli="claude")})
    assert finding["abbruch_grund"] == "kontingent_erschoepft"
    assert gc.ist_anbieter_absage(finding) == (True, BELEG)


_GEGENFAELLE = [
    [_limit(status=s, overageStatus="rejected", isUsingOverage=False), *_antwort()]
    for s in ("allowed", "allowed_warning", "unbekannt")
] + [
    [_limit(overageStatus="rejected"), *_antwort()],
    [_limit(status="rejected", isUsingOverage=True, rateLimitType="five_hour")],
    _antwort('Zitat: rate_limit_event status=rejected, out of usage credits'),
    [{"type": "user", "session_id": "s1", "message": {"content": [
        {"type": "tool_result", "tool_use_id": "t1", "content":
         'rate_limit_event status=rejected, out of usage credits'}]}}, *_antwort()],
    [{"type": "result", "session_id": "s1", "subtype": "error_during_execution",
      "is_error": True, "api_error_status": 500, "result": "Internal server error"}],
] + [[_limit(status="rejected", isUsingOverage=False, rateLimitType=fenster)]
     for fenster in ("seven_day_opus", "seven_day_sonnet", "other", "", None)
] + [[_limit(status="rejected", isUsingOverage=False)]]


@pytest.mark.parametrize("rows", _GEGENFAELLE, ids=[
    "allowed", "allowed_warning", "anderer-status", "status-fehlt", "overage",
    "modellzitat", "werkzeugzitat", "provider-500", "opus", "sonnet",
    "anderes-fenster", "leeres-fenster", "null-fenster", "fenster-fehlt"])
def test_keine_sperre_ohne_harte_absage(lauf, tmp_path, rows):
    env, finding = lauf(rows)
    assert finding["abbruch_grund"] != "kontingent_erschoepft"
    assert not gc.ist_anbieter_absage(finding)[0]
    assert _merken(finding, tmp_path) == {}
    assert _lage(finding) != eskalation.Situation.PRUEF_INFRA_LIMIT
    if (rows[0]["type"] == "result"
            or rows[0].get("rate_limit_info", {}).get("status") == "rejected"):
        assert finding["abbruch_grund"] == "claude_result_is_error"
        assert finding["strukturierter_fehler_art"] == "provider"
        assert finding["adapter_exit"] == ca.EX_RUN_ERROR
    else:
        assert env["meta"]["run_status"] == "ok"
        assert finding["adapter_exit"] == ca.EX_OK


@pytest.mark.parametrize("zeitgrenze", [False, True])
def test_secret_und_zeitgrenze_behalten_vorrang(lauf, tmp_path, zeitgrenze):
    env, finding = lauf([_limit(status="rejected", rateLimitType="five_hour")],
                        zeitgrenze=zeitgrenze)
    # The report's real Secret exit has unconditional classify precedence, even
    # next to an evidenced native limit; no synthetic secret or real credentials.
    assert _lage(finding, gc.EX_SECRET) == eskalation.Situation.PRUEF_SECRET
    if zeitgrenze:
        assert finding["adapter_exit"] == ca.EX_TIMEOUT
        assert env["meta"]["abbruch_grund"] == "notbremse"
        assert env["meta"]["run_status"] == "abgebrochen"
        assert _lage(finding) == eskalation.Situation.PRUEF_INFRA_TIMEOUT
        assert _merken(finding, tmp_path) == {}
