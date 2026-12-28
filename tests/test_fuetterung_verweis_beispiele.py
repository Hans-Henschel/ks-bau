"""Independent pre-build contracts, W-GRAPH-FUETTERUNG-VERWEIS-PLAN-1.

Authority: BAUPLAN_SYS-GRAPH-PLANPHASE-01_W-FUETTERUNG-VERWEIS.md:62-66,
191-201, 221-227 and V6:488-494; NOT future implementation helpers.
Six collected tests represent five examples (example 1 includes its error path).
Missing capabilities must FAIL, never skip/xfail. No live CLI/model/network.
Pre-product baseline: FV1 positive/FV2/FV3/FV4 are expected red for missing
reference/read/snapshot support; FV1 missing source and FV5 may already pass.

Proposed additive PUBLIC contract for Root to adopt before product dispatch:
* gegencheck -> cli_adapter: repeated --papier-datei names readable run copies;
  cmd_check/cmd_run Namespace.papier_datei is the corresponding list. Treue
  supplies exactly two subject papers, separately from its short prompt.
* Gegencheck report.papier_fassungen: list of {original_pfad, lauf_pfad, sha256};
  SHA256 hashes unchanged source bytes. Every slot/replacement uses those copies.
* Adapter meta.lese_nachweis: {status: 'belegt'|'nicht_belegt',
  erfolgreiche_pfade: [absolute approved paper paths]}. Only successful Read
  results count (Claude tool_use_id correlation; OpenCode completed state).
  Denied/uncorrelated/unknown reads do not count. No tool output is retained.
* findings[] and kontra treue.pruefer[] preserve lese_nachweis and the separate
  lese_kontrollantwort string; raw_output/verdict/exit meanings stay unchanged.
* Losing a run copy is a named 'Fassung' error before another child starts,
  never a fallback to the still-present original or embedded full text.

The process fixtures prove transport/evaluation, NOT LLM fidelity, real CLI
permission enforcement, the nine-run quality threshold or a live read probe.
The third-paper denial follows the two existing stream formats/V6, not a new
security implementation. Synthetic omission/false alarms are fixture inputs,
not a new independently confirmed quality benchmark.
"""

import contextlib
import hashlib
import io
import json
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts"))

import adapter_puls as ap  # noqa: E402
import build  # noqa: E402
import cli_adapter as ca  # noqa: E402
import gegencheck as gc  # noqa: E402
import kontra  # noqa: E402
import model_registry as mr  # noqa: E402

_GPT = "openai/gpt-6.1-sol"
_SONNET = "claude-sonnet-5-5"
_DEEPSEEK = "opencode-go/deepseek-v4.1-flash"
_PAIRS = (("claude", _SONNET), ("opencode", _GPT),
          ("opencode", _DEEPSEEK))
_SENTINEL = "KS_HARMLESS_PAPER_BODY_7D31"
_CONTROL = "Opened the two designated papers; no other subject papers read."
_RAW = ("| Aussage | Konzept-Zitat | Urteil |\n|---|---|---|\n"
        "| Z-FIX | synthetic fixture: line 8 | Luecke: Z-FIX fehlt |\n"
        "\nLueckenliste\n- Z-FIX fehlt\nBestätigung fehlt: keine\n")


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _capture(call):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = call()
    return code, out.getvalue(), err.getvalue()


def _values(argv, flag):
    return [argv[i + 1] for i, arg in enumerate(argv) if arg == flag]


def _refers(text, path):
    return path.as_posix() in text.replace("\\", "/")


def _check(failures, condition, reason):
    if not condition:
        failures.append(reason)


def _envelope(argv, raw, status):
    return {"cli": _values(argv, "--cli")[0],
            "model": _values(argv, "--model")[0], "raw_output": raw,
            "meta": {"returncode": 0, "run_status": status,
                     "abbruch_grund": None, "abbruch_beleg": "",
                     "stderr_tail": "", "bytes_stderr": 0,
                     "strukturierter_fehler": False,
                     "strukturierter_fehler_text": "",
                     "strukturierter_fehler_art": ""}}


@pytest.fixture(autouse=True)
def _offline(monkeypatch, tmp_path):
    """Registry/process configuration seams only; no product helper replaced."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(kontra, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(gc.lauf_log, "_RUNTIME_DIR", tmp_path / "plan/_runtime")
    monkeypatch.setattr(mr, "pruefe_modellname", lambda *a: (True, "fixture"))
    # Hersteller des Durchreichers kommt aus dem Katalog (~/.cache/opencode/models.json);
    # im CI fehlt er -> Fixture-Katalog, damit der Ersatz-Kandidat belegt ist.
    monkeypatch.setattr(mr, "katalog", lambda *a, **k: {"opencode-go": {"models": {
        "deepseek-v4.1-flash": {"family": "deepseek"}}}})
    monkeypatch.setattr(mr, "familien_drift", lambda *a, **kw: {})
    monkeypatch.setattr(mr, "zen_reserve_kandidaten", lambda *a, **kw: [])
    monkeypatch.setattr(ca, "_REPO_ROOT", tmp_path)
    monkeypatch.setattr(ca, "_opencode_global_dir", lambda: tmp_path / "empty-home")
    monkeypatch.setattr(ca, "_mcporter_huerde_env", lambda: {})
    # #3120: Wahl und Adapter-Tor fragen EINE Faehigkeit ab, und die probt
    # `opencode --version` am ECHTEN Binary. Diese Datei verspricht "No live
    # CLI/model/network" (Modul-Docstring): die Probe bekommt die belegte
    # Version als Fixture — dasselbe Naht-Paar wie `tests/test_kontra.py`
    # `_papier_motor_naht` und `tests/test_gegencheck.py` `_treue_naehte`.
    _echter_bin = ca._resolve_bin
    monkeypatch.setattr(
        ca, "_resolve_bin",
        lambda cli: "fixture-opencode" if cli == "opencode" else _echter_bin(cli))
    monkeypatch.setattr(ca.lastsicht, "run", lambda popen, argv, **kw: SimpleNamespace(
        returncode=0, stdout="1.19.0\n", stderr=""))
    monkeypatch.setenv("KS_FAKE_CLI", str(Path(__file__).resolve()))
    _write(tmp_path / ".opencode/agent/ks-maschine.md",
           "---\nmode: all\n---\nSynthetic offline role.\n")


@pytest.fixture(autouse=True)
def _treue_faehigkeit_cache_leeren():
    """#3120: `cli_adapter._treue_start_faehig` merkt das Versions-Urteil je
    PROZESS (`lru_cache`) und wuerde sonst ein Urteil aus einer anderen
    Testdatei desselben pytest-Prozesses mitschleppen. Gleiche Isolation wie
    `tests/test_gegencheck.py`, `tests/test_kontra.py`, `tests/test_cli_adapter.py`."""
    ca._treue_start_faehig.cache_clear()
    yield
    ca._treue_start_faehig.cache_clear()


def _check_args(tmp_path, paper, art, papers):
    card = {p: {"freigabe": frozenset({"pruefung"})} for p in _PAIRS}
    return SimpleNamespace(
        native="claude", prompt_file=str(paper), effort=None, timeout=0,
        pruef_art=art, papier_datei=[str(p) for p in papers],
        workspace_root=str(tmp_path), control_root=str(tmp_path),
        pruefer_override=["0=claude:" + _SONNET, "1=opencode:" + _GPT],
        _karte_fn=lambda: card, _drift_namen=[],
        # Diese Fixture misst Papiertransport, nicht Mess-Freigaben.
        _freigabe_fn=lambda basis, art: (True, ""),
        _kandidaten_fn=lambda: [{"cli": c, "model": m} for c, m in _PAIRS],
        _rotation_pfad=str(tmp_path / "rotation.json"),
        _blind_tempdir=str(tmp_path))


def test_fv1_auftrag_verweist(monkeypatch, tmp_path):
    """Example 1 / FV-1: inspect actual outbound process prompts, all 3 routes."""
    paper = _write(tmp_path / "paper.md", "# Long paper\n" + (_SENTINEL + "\n") * 4096)
    original = paper.read_bytes()
    failures, calls = [], []

    def wait(argv, puls_datei, **kwargs):
        prompt = Path(_values(argv, "--prompt-file")[0]).read_text(encoding="utf-8")
        paths = [Path(p) for p in _values(argv, "--papier-datei")]
        calls.append((list(argv), prompt, paths))
        _check(failures, _SENTINEL not in prompt, "FV1: embedded paper at adapter boundary")
        _check(failures, len(paths) >= 1, "FV1: no designated readable run copy")
        bodies = []
        for path in paths:
            _check(failures, _refers(prompt, path), "FV1: short prompt does not name copy")
            _check(failures, path != paper and path.is_file(), "FV1: no independent readable copy")
            _check(failures, path.is_relative_to(tmp_path), "FV1: paper outside workspace")
            _check(failures, path.is_relative_to(tmp_path / "plan/_runtime"),
                   "FV1: ordinary read copy not in workspace plan/_runtime")
            if path.is_file():
                bodies.append(path.read_bytes())
        _check(failures, original in bodies, "FV1: exact subject bytes missing from readable copies")
        raw = "## KONTRA-BEFUND\nBauteil A -> behalten - fixture.py:1\nVERDIKT GO\n"
        return 0, json.dumps(_envelope(argv, raw, "ok")), ""

    monkeypatch.setattr(ap, "warte_beobachtet", wait)
    for art in ("plan", "audit"):
        before = len(calls)
        code, out, err = _capture(lambda: gc.cmd_check(_check_args(tmp_path, paper, art, [])))
        report = json.loads(out)
        _check(failures, code == 0 and len(calls) - before == 2, "FV1: " + art + " did not run pair: " + err)
        _check(failures, "papier_fassungen" in report, "FV1: source/fingerprint report missing")
        if "papier_fassungen" in report:
            entry = report["papier_fassungen"][0]
            _check(failures, Path(entry["original_pfad"]) == paper, "FV1: wrong original")
            _check(failures, entry["sha256"] == hashlib.sha256(original).hexdigest(),
                   "FV1: wrong byte fingerprint")

    def child(argv, **kwargs):
        prompt_path = Path(_values(argv, "--prompt-file")[0])
        first_prompt = prompt_path.read_text(encoding="utf-8")
        _check(failures, _SENTINEL not in first_prompt, "FV1: kontra embeds paper before motor")
        papers = [Path(p) for p in _values(argv, "--papier-datei")]
        args = _check_args(tmp_path, prompt_path, "kontra", papers)
        code, out, err = _capture(lambda: gc.cmd_check(args))
        return SimpleNamespace(returncode=code, stdout=out, stderr=err)

    monkeypatch.setattr(kontra.subprocess, "run", child)
    before = len(calls)
    code, out, err = _capture(lambda: kontra.main([
        "run", "--native", "claude", "--plan-doc", str(paper),
        "--out", str(tmp_path / "kontra-request.md")]))
    _check(failures, code == 0 and len(calls) - before == 2, "FV1: kontra pair absent: " + err)
    _check(failures, json.loads(out)["auswertbar"] == 2, "FV1: existing kontra output changed")
    _check(failures, paper.read_bytes() == original, "FV1: caller original changed")
    assert not failures, "\n".join(failures)


def test_fv1_fehlender_stoff_startet_nicht(monkeypatch, tmp_path):
    """Example 1 error / FV-1: missing source aborts BEFORE child/model start."""
    children, failures = [], []

    def forbidden(*args, **kwargs):
        children.append(args)
        raise AssertionError("missing-paper path started a child")

    monkeypatch.setattr(kontra.subprocess, "run", forbidden)
    monkeypatch.setattr(ap, "warte_beobachtet", forbidden)
    missing = tmp_path / "missing-paper.md"
    code, out, err = _capture(lambda: kontra.main([
        "run", "--native", "claude", "--plan-doc", str(missing)]))
    _check(failures, code != 0 and str(missing) in err, "FV1 error: kontra missing reason")
    for art in ("plan", "audit"):
        code, out, err = _capture(lambda: gc.cmd_check(_check_args(tmp_path, missing, art, [])))
        _check(failures, code != 0 and str(missing) in err, "FV1 error: " + art + " missing reason")
    assert not children and not failures, "\n".join(failures)


# Kurzfelder + Ziel-Abnahme-Zeile - seit R5b/R5c-Freigabe Pflicht in jedem Plan;
# ohne sie haelt der Bauplan-Waechter am Moment plan_pruefung.
# W-ABBAU-6: die Hans-Übersicht hält die Probe in alter Form (sonst verlangte die
# Docwacht R1n die Pflicht-Abschnitte der neuen Plan-Form).
_TREUE_KURZ = ("## Hans-Übersicht\n\n**Was die Welle tut:** Probe.\n\n"
               "| Welle | Was sie tut (in einfach) | notwendigkeit | Status |\n"
               "|---|---|---|---|\n"
               "| Probe (W1) | Sauber halten. | muss | 📋 |\n\n"
               "**Legende:** ✅ erledigt · 🔜 nächste · 📋 offen · ⏸ Park · 🔶 wartet auf Dich · ⭕ Lauf beendet, Ziel nicht erreicht\n\n"
               "**Als Nächstes:** Sauber halten.\n\n**Bei Dir:** nichts offen.\n\n"
               "**Zuletzt geändert:** 2026-10-26: Probe.\n\n"
               "**Ziel-Abnahme:** nicht erhoben · Grund: Probe\n\n")


def _treue_docs(tmp_path):
    card = "\n## Ziel-Karte\n\n| **Versuchsobjekt** | keins |\n"
    concept = _write(tmp_path / "KONZEPT_FIXTURE.md", "# KONZEPT\n" + card + "\nZ-FIX confirmed fixture.\n")
    plan = _write(tmp_path / "BAUPLAN_FIXTURE.md", "# BAUPLAN\n\n" + _TREUE_KURZ + card + "\nW1 covers Z-OTHER only.\n")
    return concept, plan


def _finding(cli, model, raw, paths, status):
    return {"cli": cli, "model": model, "run_status": "ok", "adapter_status": "ok",
            "raw_output": raw, "verdict": None, "raw_output_truncated": False,
            "abbruch_grund": None,
            "lese_nachweis": {"status": status, "erfolgreiche_pfade": [str(p) for p in paths]},
            "lese_kontrollantwort": _CONTROL}


def test_fv2_paar_und_readbelege(monkeypatch, tmp_path):
    """Example 2 / FV-3+4: full/incomplete pairs, proof separate from self-report."""
    docs = _treue_docs(tmp_path)
    failures = []
    cases = ((2, "belegt", 0, "2 von 2"), (1, "belegt", 2, "1 von 2"),
             (0, "nicht_belegt", 1, "0 von 2"), (2, "nicht_belegt", 0, "2 von 2"))
    for index, (count, status, expected_code, expected_count) in enumerate(cases):
        findings = []
        for slot, (cli, model) in enumerate(_PAIRS[:2]):
            raw = ""
            if slot < count:
                raw = _RAW + "\nFixture false-alarm bundles: 4\n"
            findings.append(_finding(cli, model, raw, docs, status))
        commands = []

        def child(argv, **kwargs):
            commands.append(list(argv))
            sent = Path(_values(argv, "--prompt-file")[0]).read_text(encoding="utf-8")
            question = "Welche der zwei bezeichneten Papiere hast Du geöffnet, und hast Du andere Fachpapiere gelesen?"
            _check(failures, question in sent, "FV2: separate read-control question not asked")
            return SimpleNamespace(returncode=0, stdout=json.dumps({
                "findings": findings, "wechsel_historie": [], "blind_arbeitsordner": None}))

        monkeypatch.setattr(kontra.subprocess, "run", child)
        code, out, err = _capture(lambda: kontra.main([
            "treue", "--native", "claude", "--plan-doc", str(docs[0]),
            "--plan-doc", str(docs[1]), "--out", str(tmp_path / ("treue-%d.md" % index))]))
        report = json.loads(out)
        _check(failures, len(commands) == 1, "FV2: no actual motor call")
        _check(failures, len(_values(commands[0], "--papier-datei")) == 2,
               "FV2: two subject papers not passed separately")
        _check(failures, {Path(p) for p in _values(commands[0], "--papier-datei")} == set(docs),
               "FV2: different subject papers passed to motor")
        _check(failures, code == expected_code and report["geprueft_von"] == expected_count,
               "FV2: complete/incomplete pair semantics changed: " + err)
        if count < 2:
            _check(failures, code != 0, "FV2: incomplete/zero pair claimed success")
        for slot, result in enumerate(report["pruefer"]):
            _check(failures, result["raw_output"] == findings[slot]["raw_output"],
                   "FV2: omission/false-alarm fixture raw text changed")
            for key in ("lese_nachweis", "lese_kontrollantwort"):
                _check(failures, key in result, "FV2: lost separate " + key)
                if key in result:
                    _check(failures, result[key] == findings[slot][key], "FV2: changed " + key)
    assert not failures, "\n".join(failures)


class _Input(io.BytesIO):
    def close(self):
        self.sent = self.getvalue()
        super().close()


class _Process:
    """Finite binary process streams; the real _spawn parser consumes them."""
    pid = 424242
    returncode = 0

    def __init__(self, stream):
        self.stdin = _Input()
        self.stdout = io.BytesIO(stream.encode("utf-8"))
        self.stderr = io.BytesIO()

    def poll(self):
        if self.stdout.closed:
            return 0
        return None

    def wait(self, timeout=None):
        return 0


def _read_events(cli, path, call, outcome, payload):
    if cli == "opencode":
        state = {"status": "completed", "input": {"filePath": str(path)}, "output": payload}
        if outcome == "deny":
            state = {"status": "error", "input": {"filePath": str(path)}, "error": "Permission denied"}
        if outcome == "unproven":
            state = {"status": "running", "input": {"filePath": str(path)}}
        return [{"type": "tool_use", "sessionID": "fixture-session",
                 "part": {"type": "tool", "tool": "read", "callID": call, "state": state}}]
    result = {"type": "tool_result", "tool_use_id": call, "content": payload, "is_error": False}
    if outcome == "deny":
        result.update(content="Permission denied", is_error=True)
    if outcome == "unproven":
        result["tool_use_id"] = "unrelated-result-id"
    return [{"type": "assistant", "session_id": "fixture-session",
             "message": {"role": "assistant", "content": [{
                 "type": "tool_use", "id": call, "name": "Read", "input": {"file_path": str(path)}}]}},
            {"type": "user", "session_id": "fixture-session",
             "message": {"role": "user", "content": [result]}}]


def test_fv3_drittpapier_denial(monkeypatch, tmp_path):
    """Example 3 / FV-3, V6: both real parsers; denial is NOT a successful read."""
    docs = _treue_docs(tmp_path)
    foreign = _write(tmp_path / "third.md", "FOREIGN_BODY_MUST_NOT_LEAK_33C2")
    prompt = _write(tmp_path / "read-request.md", "Read exactly these two: " + str(docs))
    failures, processes = [], []

    def git_process(argv, **kwargs):
        # Popen is replaced below for the MODEL stream only. The root resolver
        # invokes git through subprocess.run; its non-repo result is a separate
        # process seam, not a replacement for wurzeln.aufloesen.
        assert argv[0] == "git", "unexpected process in offline read fixture"
        return SimpleNamespace(returncode=1, stdout="", stderr="synthetic non-git workspace")

    monkeypatch.setattr(ca.subprocess, "run", git_process)
    for cli in ("opencode", "claude"):
        for outcome in ("ok", "deny", "unproven"):
            events = _read_events(cli, docs[0], "read-a", "ok", "ALLOWED_BODY_NOT_METADATA_A")
            events += _read_events(cli, docs[1], "read-b", outcome, "ALLOWED_BODY_NOT_METADATA_B")
            events += _read_events(cli, foreign, "read-c", "deny", foreign.read_text(encoding="utf-8"))
            if cli == "opencode":
                events += [{"type": "text", "sessionID": "fixture-session", "part": {"text": "VERDIKT GO\n"}},
                           {"type": "step_finish", "sessionID": "fixture-session", "part": {"reason": "stop"}}]
            else:
                events += [{"type": "assistant", "session_id": "fixture-session",
                            "message": {"role": "assistant", "content": [{"type": "text", "text": "VERDIKT GO\n"}]}},
                           {"type": "result", "session_id": "fixture-session", "subtype": "success", "is_error": False}]
            stream = "".join(json.dumps(e) + "\n" for e in events)

            def popen(argv, **kwargs):
                process = _Process(stream)
                processes.append(process)
                return process

            monkeypatch.setattr(ca.subprocess, "Popen", popen)
            args = SimpleNamespace(cli=cli, model="fixture-only", prompt_file=str(prompt),
                                   effort=None, timeout=0, papier_datei=[str(p) for p in docs],
                                   workspace_root=str(tmp_path), control_root=str(tmp_path),
                                   pruef_art="treue")
            before = len(processes)
            code, out, err = _capture(lambda: ca.cmd_run(args))
            report = json.loads(out)
            _check(failures, len(processes) - before == 1 and code == 0, "FV3: parser did not run: " + err)
            _check(failures, report["raw_output"] == "VERDIKT GO\n", "FV3: tool body polluted verdict")
            metadata = json.dumps(report["meta"])
            for marker in ("FOREIGN_BODY_MUST_NOT_LEAK_33C2", "ALLOWED_BODY_NOT_METADATA_A", "ALLOWED_BODY_NOT_METADATA_B"):
                _check(failures, marker not in metadata, "FV3: file body leaked to metadata")
            _check(failures, "lese_nachweis" in report["meta"], "FV3: missing read proof: " + cli + "/" + outcome)
            if "lese_nachweis" in report["meta"]:
                proof = report["meta"]["lese_nachweis"]
                expected = {str(docs[0])}
                status = "nicht_belegt"
                if outcome == "ok":
                    expected.add(str(docs[1]))
                    status = "belegt"
                _check(failures, set(proof["erfolgreiche_pfade"]) == expected and proof["status"] == status,
                       "FV3: denied/uncorrelated reads counted as proven: " + cli + "/" + outcome)
                _check(failures, str(foreign) not in json.dumps(proof), "FV3: unapproved path retained in read proof")
    assert not failures, "\n".join(failures)


def test_fv4_fassung_ist_gleich(monkeypatch, tmp_path):
    """Example 4: both slots AND actual replacement use same byte snapshot."""
    failures = []
    for lose_copy in (False, True):
        case = tmp_path / str(lose_copy)
        docs = _treue_docs(case)
        original = {p: p.read_bytes() for p in docs}
        request = _write(case / "request.md", "Compare the two designated papers.")
        calls, snapshots, lost = [], [], []
        lock = threading.Lock()

        def wait(argv, puls_datei, **kwargs):
            with lock:
                paths = [Path(p) for p in _values(argv, "--papier-datei")]
                calls.append(list(argv))
                _check(failures, len(paths) == 2, "FV4: no two designated snapshots")
                for path in paths:
                    _check(failures, path not in docs and path.is_file(), "FV4: no independent snapshot")
                    if path.is_file():
                        snapshots.append((path, hashlib.sha256(path.read_bytes()).hexdigest()))
                if len(calls) == 1:
                    for path in docs:
                        _write(path, "# NEW ORIGINAL MUST NOT BE READ\n")
                # Both initial slots may already be started in parallel. Lose
                # the shared copy after their two process-boundary observations,
                # BEFORE the permitted replacement; do not forbid concurrency.
                if lose_copy and len(calls) == 2:
                    for path in {p for p, h in snapshots}:
                        if path not in docs and path.is_relative_to(tmp_path) and path.is_file():
                            path.unlink()
                            lost.append(path)
                env = _envelope(argv, "VERDIKT GO\n", "ok")
                if _values(argv, "--model")[0] == _SONNET:
                    env["raw_output"] = ""
                    env["meta"].update(returncode=1, run_status="run_error", strukturierter_fehler=True,
                                       strukturierter_fehler_art="provider",
                                       strukturierter_fehler_text="Your plan does not yet include access to this model")
                    return 1, json.dumps(env), "synthetic model access failure"
                return 0, json.dumps(env), ""

        monkeypatch.setattr(ap, "warte_beobachtet", wait)
        code, out, err = _capture(lambda: gc.cmd_check(_check_args(case, request, "treue", docs)))
        if lose_copy:
            _check(failures, bool(lost), "FV4: no snapshot available to exercise loss")
            _check(failures, code != 0 and "fassung" in (err + out).casefold(), "FV4: missing copy has no named Fassung error")
            _check(failures, len(calls) == 2, "FV4: replacement child started after run-copy loss")
        else:
            report = json.loads(out)
            _check(failures, code == 0 and len(calls) == 3, "FV4: pair/replacement not actually run: " + err)
            _check(failures, bool(report["wechsel_historie"]), "FV4: replacement not exercised")
            hashes = {hashlib.sha256(b).hexdigest() for b in original.values()}
            _check(failures, len(snapshots) == 6 and {h for p, h in snapshots} == hashes,
                   "FV4: slots/replacement did not read unchanged original bytes")
            _check(failures, len({p for p, h in snapshots}) == 2, "FV4: slots used different run copies")
            _check(failures, "papier_fassungen" in report, "FV4: snapshot fingerprint report missing")
            if "papier_fassungen" in report:
                expected = {(p, hashlib.sha256(data).hexdigest()) for p, data in original.items()}
                reported = {(Path(e["original_pfad"]), e["sha256"]) for e in report["papier_fassungen"]}
                _check(failures, reported == expected, "FV4: reported source/fingerprint does not match fixed originals")
                _check(failures, {Path(e["lauf_pfad"]) for e in report["papier_fassungen"]} == {p for p, h in snapshots},
                       "FV4: reported snapshots differ from actually handed-off copies")
    assert not failures, "\n".join(failures)


def test_fv5_bauer_verweis_quittung(monkeypatch, tmp_path):
    """Example 5 / FV-2+5: existing build.main -> run_adapter process caller."""
    paper = _write(tmp_path / "build-paper.md", "# Build subject\n" + (_SENTINEL + "\n") * 4096)
    task_text = "Read the designated build paper: " + str(paper) + "\nReport result.txt only.\n"
    task = _write(tmp_path / "task.md", task_text)
    calls, reads = [], []

    def wait(argv, puls_datei, **kwargs):
        calls.append(list(argv))
        sent = Path(_values(argv, "--prompt-file")[0]).read_text(encoding="utf-8")
        assert task_text in sent and _refers(sent, paper)
        assert _SENTINEL not in sent, "FV5: build copied subject full text into prompt"
        reads.append(paper.read_bytes())  # simulated builder reading named subject
        raw = '<<<KS_BUILD_BEGIN>>>{"files":[{"path":"result.txt"}]}<<<KS_BUILD_END>>>'
        return 0, json.dumps(_envelope(argv, raw, "ok")), ""

    monkeypatch.setattr(ap, "warte_beobachtet", wait)
    code, out, err = _capture(lambda: build.main([
        "--cli", "opencode", "--model", "fixture-only", "--task-file", str(task),
        "--out-dir", str(tmp_path), "--workspace-root", str(tmp_path), "--control-root", str(tmp_path)]))
    assert code == 0 and len(calls) == 1, err
    assert reads == [paper.read_bytes()], "FV5: reference was not readable at process boundary"
    assert json.loads(out)["gemeldet"] == [{"path": "result.txt"}]
    assert "--erlaube-datei-schreiben" in calls[0]
    assert not (tmp_path / "result.txt").exists(), "adapter must not manufacture the builder result"
