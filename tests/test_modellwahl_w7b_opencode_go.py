"""W7b: replay of anonymized provider stderr, no live provider call."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import adapter_puls as ap  # noqa: E402
import build  # noqa: E402
import cli_adapter as ca  # noqa: E402
import eskalation as es  # noqa: E402
import gegencheck as gc  # noqa: E402
import pruefer_rotation as rotation  # noqa: E402

LINES = (ROOT / "tests/fixtures/opencode_go_limit_stderr.txt").read_text(
    encoding="utf-8").splitlines()


@pytest.fixture(autouse=True)
def _heim_ohne_opencode_einstellung(tmp_path_factory, monkeypatch):
    """W-LADELAST-1: opencode-Laeufe lesen die globale opencode-Einstellung —
    hier zeigt das Heim auf einen leeren Ordner, nie auf die echte Datei."""
    heim = tmp_path_factory.mktemp("heim_ohne_opencode")
    monkeypatch.setattr(ca, "_opencode_global_dir",
                        lambda: heim / ".config" / "opencode", raising=False)


def _puls(line, started=False):
    puls = ap.Puls(cli="opencode")
    puls.antwort_begonnen = started
    puls.fuettere("stderr", line + "\n", kind=ap.KIND_STRUKTURIERT_STDERR)
    return puls.pruefe()


def _finding(line, adapter_exit=4):
    return {"cli": "opencode", "model": "opencode-go/glm-5.3",
            "adapter_exit": adapter_exit, "returncode": None,
            "abbruch_grund": "kontingent_erschoepft", "abbruch_beleg": line,
            "stderr_tail": line}


def test_e1_e2_provider_line_main_model_only():
    for line in LINES:
        assert es._MUSTER_LIMIT.search(line)
        assert _puls(line).grund_code == "kontingent_erschoepft"
    assert _puls(LINES[0], started=True).grund_code == "kontingent_erschoepft"
    assert _puls(LINES[1], started=True) is None
    assert _puls(LINES[0].replace("small=false ", ""), started=True) is None
    assert _puls('level=INFO error.error="usage limit exceeded" small=false', True) is None
    assert _puls('info: checking usage limits in docs', True) is None
    assert _puls('usage limit may be exceeded in tests', True) is None
    p = ap.Puls(cli="opencode")
    p.fuettere("stdout", LINES[0] + "\n", kind=ap.KIND_UNSTRUKTURIERT)
    assert p.pruefe() is None


@pytest.mark.parametrize("abschluss", ["\n", ""])
def test_e2a_other_permanent_signal_does_not_stop_after_answer(abschluss):
    signale = ap.SIGNALE + (
        (r"OTHER_PERMANENT_TEST", "anderer_bleibender_grund",
         ap.KLASSE_BLEIBEND, "Testsignal"),)
    zeile = 'level=ERROR error.error="OTHER_PERMANENT_TEST" small=false'
    anlauf = ap.Puls(cli="opencode", signale=signale)
    anlauf.fuettere("stderr", zeile + abschluss,
                   kind=ap.KIND_STRUKTURIERT_STDERR)
    assert anlauf.pruefe().grund_code == "anderer_bleibender_grund"

    nach_antwort = ap.Puls(cli="opencode", signale=signale)
    nach_antwort.antwort_begonnen = True
    nach_antwort.fuettere("stderr", zeile + abschluss,
                         kind=ap.KIND_STRUKTURIERT_STDERR)
    assert nach_antwort.pruefe() is None
    assert _puls(LINES[0], started=True).grund_code == "kontingent_erschoepft"


@pytest.mark.parametrize("text,expected", [
    (LINES[2], 8 * 86400), (LINES[3], 12 * 86400),
    (LINES[4], 40140), (LINES[5], 13686),
    ("Weekly usage limit reached, resets in 3 days", 259200),
    ("Resets in 1 day", 86400), ("reset at 2026-09-22 06:33:21", None),
    ("5-hour usage limit reached", None), ("Resets in 0 days", None),
    ("Resets in " + "9" * 5000 + " days", None),
])
def test_e4_reset_parser(text, expected):
    assert ap.reset_dauer_s(text) == expected


def test_e4_merker_duration_and_cap(tmp_path):
    # #6084 W-MW-12c: Anbieterzeit ungekappt, ohne Messwert kein Zeitersatz.
    for index, (line, duration) in enumerate(((LINES[2], 8 * 86400),
                                               (LINES[4], 40140), (LINES[5], 13686),
                                               (LINES[0], None))):
        # A fresh file per case to avoid existing longer locks masking durations.
        pfad = str(tmp_path / ("rotation_%d.json" % index))
        finding = _finding(line)
        before = __import__("time").time()
        gc._merke_kontingent_sperren([finding], pfad=pfad, melder=lambda _: None)
        until = rotation.lies_sperren(pfad)["opencode-go"]["bis"]
        if duration is None:
            assert until is None
        else:
            assert abs(until - before - duration) < 5
        if index == 0:
            # #6084 W-MW-12c: neue Anbieterzeit ersetzt den normalen Limit-Merker.
            gc._merke_kontingent_sperren([_finding(LINES[5])], pfad=pfad,
                                          melder=lambda _: None)
            assert abs(rotation.lies_sperren(pfad)["opencode-go"]["bis"] - before - 13686) < 5


def test_e3_limit_before_timeout_only_with_evidence():
    def classify(**kw):
        f = {"adapter_exit": 4, "returncode": None, **kw}
        return es.classify({}, {"exit_code": gc.EX_RUN_ERROR,
                                "findings": [f]}, "pruefung")
    assert classify(stderr_tail=LINES[2]) == es.Situation.PRUEF_INFRA_LIMIT
    assert classify(abbruch_grund="kontingent_erschoepft") == es.Situation.PRUEF_INFRA_LIMIT
    assert classify(stderr_tail="Failed to export span batch code: 429, reason: Too Many Requests") == es.Situation.PRUEF_INFRA_TIMEOUT
    assert classify(stderr_tail="usage limit exceeded") == es.Situation.PRUEF_INFRA_TIMEOUT
    assert classify() == es.Situation.PRUEF_INFRA_TIMEOUT


def test_e2b_timeout_preserves_only_account_hit(monkeypatch, tmp_path, capsys):
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("hello", encoding="utf-8")
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-bin")

    def fake_spawn(argv, text, timeout, puls=None, **kwargs):
        puls.antwort_begonnen = True
        puls.fuettere("stderr", LINES[0] + "\n", kind=ap.KIND_STRUKTURIERT_STDERR)
        raise subprocess.TimeoutExpired(argv, timeout, output="partial", stderr=LINES[0])

    monkeypatch.setattr(ca, "_spawn", fake_spawn)
    from types import SimpleNamespace
    rc = ca.cmd_run(SimpleNamespace(cli="opencode", model="opencode-go/glm-5.3-flash",
                                    prompt_file=str(prompt), effort=None, timeout=3))
    meta = json.loads(capsys.readouterr().out)["meta"]
    assert rc == ca.EX_TIMEOUT
    assert meta["abbruch_grund"] == "kontingent_erschoepft"
    assert meta["abbruch_beleg"] == LINES[0]


def test_e2b_timeout_without_account_keeps_time_reason(monkeypatch, tmp_path, capsys):
    from types import SimpleNamespace
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("hello", encoding="utf-8")
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-bin")

    def fake_spawn(argv, text, timeout, puls=None, **kwargs):
        puls.antwort_begonnen = True
        puls.fuettere("stderr", "level=INFO debugging\n",
                     kind=ap.KIND_STRUKTURIERT_STDERR)
        raise subprocess.TimeoutExpired(argv, timeout, output="partial", stderr="debug")

    monkeypatch.setattr(ca, "_spawn", fake_spawn)
    rc = ca.cmd_run(SimpleNamespace(cli="opencode", model="opencode-go/glm-5.3-flash",
                                    prompt_file=str(prompt), effort=None, timeout=3))
    meta = json.loads(capsys.readouterr().out)["meta"]
    assert rc == ca.EX_TIMEOUT
    assert meta["abbruch_grund"] == "notbremse"
    assert meta["abbruch_beleg"] == ""


def test_e2_pruefer_uses_different_account_and_remembers(tmp_path):
    failed = _finding(LINES[2])
    ok = {"cli": "claude", "model": "anthropic/claude-sonnet-4-6",
          "adapter_exit": 0, "returncode": 0}
    reserve = [{"cli": "opencode", "model": "opencode-go/kimi-k3",
                "konto": "opencode-go", "familie": gc.familie(failed["model"])},
               {"cli": "opencode", "model": "zai-coding-plan/glm-5.3",
                "konto": "zai-coding-plan", "familie": gc.familie("zai-coding-plan/glm-5.3")}]
    picked = []

    def run(pair, efforts, nr, final):
        picked.extend(pair)
        return [{"cli": pair[0][0], "model": pair[0][1],
                 "adapter_exit": 0, "returncode": 0, "raw_output": "GO"}]

    final, rejected, history = gc._ersatz_kette(
        "claude", [(failed["cli"], failed["model"]), (ok["cli"], ok["model"])],
        [None, None], [failed, ok], reserve, run, None, melder=lambda _: None)
    assert picked == [("opencode", "zai-coding-plan/glm-5.3")]
    assert len(history) == len(rejected) == 1
    assert final[0]["adapter_exit"] == 0
    pfad = str(tmp_path / "rotation.json")
    gc._merke_kontingent_sperren(rejected, pfad=pfad, melder=lambda _: None)
    assert "opencode-go" in rotation.lies_sperren(pfad)


def test_e2c_e6_build_exit7_and_shared_merker(monkeypatch, tmp_path):
    import types
    import model_registry
    # Gegenstand ist der Kontingent-Exit, nicht die Zugangsliste: ohne diese Attrappe haengt der
    # Test an der Live-Registry der Maschine (WSL fuehrt `opencode-go/...` nicht) (W5 L4).
    monkeypatch.setattr(model_registry, "pruefe_modellname", lambda cli, modell: (True, ""))
    prompt = tmp_path / "job.txt"
    prompt.write_text("task", encoding="utf-8")
    out = tmp_path / "output"
    out.mkdir()
    pfad = str(tmp_path / "rotation.json")
    original = gc._merke_kontingent_sperren
    calls = []

    def remember(findings, **kw):
        calls.append(findings)
        return original(findings, pfad=pfad, melder=lambda _: None)

    monkeypatch.setattr(gc, "_merke_kontingent_sperren", remember)
    res = _finding(LINES[2])
    res["model"] = "opencode-go/deepseek-v4.1-flash"
    res.update(raw_output="", error="", run_status="abgebrochen", zustand=None)
    monkeypatch.setattr(build, "run_adapter", lambda *a, **kw: dict(res))
    args = types.SimpleNamespace(cli="opencode", model=res["model"],
                                 task_file=str(prompt), out_dir=str(out),
                                 effort=None, timeout=3)
    assert build.cmd_build(args) == build.EX_KONTINGENT
    assert calls and "opencode-go" in rotation.lies_sperren(pfad)
    calls.clear()
    write_calls = []
    monkeypatch.setattr(rotation, "merke_sperre",
                        lambda *a, **kw: write_calls.append(a))
    res["abbruch_beleg"] = "plain usage limit exceeded"
    res["stderr_tail"] = "plain usage limit exceeded"
    assert build.cmd_build(args) == build.EX_KONTINGENT
    assert calls and not write_calls  # same gate invoked; no provider evidence
