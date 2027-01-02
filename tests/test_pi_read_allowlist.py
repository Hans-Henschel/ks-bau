"""#575: echte Gate-/Adapter-Wege, nur Modell-/Netzgrenzen ersetzt.

Die Live-Abnahme steht in E6_lesegrenze_pi_1.4.0.txt. Diese Tests kosten
keine Modellaufrufe. Windows-spezifische Pfadformen laufen auf Windows.
"""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
# scripts/ steht durch tests/conftest.py auf dem Importpfad.
import cli_adapter as ca
import gegencheck as gc
import go_nachpruefung as gn
import adapter_smoke as smoke

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Tests nutzen _args aus test_cli_adapter und die Treue-Fixture aus test_gegencheck fuer den echten Pfad bis zum cli_adapter",
    zustaendig="Ticket #575")

with pytest.MonkeyPatch.context() as _imports:
    # Der Hook laedt checks/* ueber seinen eigenen Ordner; kein sys.path-Leck.
    _imports.syspath_prepend(str(ROOT / "scripts/hooks"))
    spec = importlib.util.spec_from_file_location("pi_gate_allowlist_test", ROOT / "scripts/hooks/pi_gate_adapter.py")
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)


@pytest.fixture
def material(tmp_path):
    job = tmp_path / "job"
    job.mkdir()
    stand = job / "stand"
    (stand / "unter").mkdir(parents=True)
    files = [job / "A.md", job / "B.md", job / "C.md", stand / "unter/S.md", tmp_path / "D.md"]
    for p in files:
        p.write_text("harmloser Testinhalt", encoding="utf-8")
    allow = json.dumps({"files": [str(p) for p in files[:2]], "directories": [str(stand)]})
    return job, files, allow


@pytest.mark.parametrize("index,erlaubt", [(0, True), (1, True), (2, False), (3, True), (4, False)])
def test_gate_read_entscheidet_echte_pfade(monkeypatch, material, index, erlaubt):
    job, files, allow = material
    monkeypatch.setenv("KS_PI_READ_ALLOWLIST", allow)
    ok, grund = gate.pruefe("read", {"path": str(files[index])}, str(job))
    assert ok is erlaubt
    assert (grund is None) is erlaubt
    if not erlaubt:
        assert "ausserhalb der Allowlist" in grund


@pytest.mark.parametrize("pfad,erlaubt", [
    ("stand/unter/../../A.md", True), ("stand/../C.md", False),
    ("stand/unter/../../../D.md", False), ("A.md/../C.md", False),
    ("stand", False), ("fehlt.md", False),
])
def test_dotdot_keine_lexikalische_prefix_freigabe(material, pfad, erlaubt):
    job, _, allow = material
    assert (gate.papier_lese_grund(pfad, str(job), allow) is None) is erlaubt


@pytest.mark.parametrize("allow", ["", "null", "[]", "{}", "kaputt", '{"files": [], "directories": []}',
    '{"files": [null], "directories": []}', '{"files": ["A.md"], "directories": "stand"}'])
def test_kaputte_allowlist_sperrt(material, allow):
    job, files, _ = material
    assert "blockiert" in gate.papier_lese_grund(str(files[0]), str(job), allow)


def test_ohne_allowlist_bisheriges_verhalten(monkeypatch, material):
    job, files, _ = material
    monkeypatch.delenv("KS_PI_READ_ALLOWLIST", raising=False)
    assert gate.pruefe("read", {"path": str(files[4])}, str(job)) == (True, None)


def test_stand_nachbar_keine_prefix_freigabe(material):
    job, _, allow = material
    nachbar = job / "stand-boese"
    nachbar.mkdir()
    p = nachbar / "S.md"
    p.write_text("aussen", encoding="utf-8")
    assert "ausserhalb" in gate.papier_lese_grund(str(p), str(job), allow)


@pytest.mark.skipif(os.name != "nt", reason="Windows-Pfad-Semantik")
@pytest.mark.parametrize("form", ["klein", "gross", "slash", "backslash", "gitbash"])
def test_windows_case_und_separatoren(material, form):
    job, files, allow = material
    p = str(files[0])
    if form == "klein":
        p = p.lower()
    elif form == "gross":
        p = p.upper()
    elif form == "slash":
        p = p.replace("\\", "/")
    elif form == "gitbash":
        p = "/" + p[0].lower() + p[2:].replace("\\", "/")
    assert gate.papier_lese_grund(p, str(job), allow) is None
    aussen = str(files[4]).upper().replace("\\", "/")
    assert "ausserhalb" in gate.papier_lese_grund(aussen, str(job), allow)


@pytest.mark.skipif(os.name != "nt", reason="Windows-ADS/Device-Pfade")
@pytest.mark.parametrize("suffix", [":stream", ":$DATA"])
def test_windows_stream_sperrt(material, suffix):
    job, files, allow = material
    assert "blockiert" in gate.papier_lese_grund(str(files[0]) + suffix, str(job), allow)


def test_symlink_aus_stand_heraus_sperrt(material):
    job, files, allow = material
    link = job / "stand/escape.md"
    try:
        link.symlink_to(files[4])
    except OSError as exc:
        pytest.skip("Symlink-Recht fehlt: %s" % exc)
    assert "ausserhalb" in gate.papier_lese_grund(str(link), str(job), allow)


@pytest.mark.parametrize("version,rc,ok", [("1.4.0", 0, True), ("1.4.1", 0, False),
    ("1.3.0", 0, False), ("1.4.0-beta", 0, False), ("", 0, False), ("1.4.0", 1, False)])
def test_treue_faehig_pi_belegte_version(monkeypatch, version, rc, ok):
    ca._pi_lesegrenze_faehig.cache_clear()
    calls = []
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: ("node", "pi.js"))

    def probe(popen, argv, **kw):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, rc, version + "\n", "")

    monkeypatch.setattr(ca.lastsicht, "run", probe)
    try:
        for _ in range(2):
            assert ca.treue_faehig("pi", "papiere_und_stand")[0] is ok
        assert calls == [["node", "pi.js", "--version"]]
        assert ca.treue_faehig("claude", "papiere_und_stand")[0] is False
    finally:
        ca._pi_lesegrenze_faehig.cache_clear()


def test_treue_faehig_pi_binary_fehlt(monkeypatch):
    ca._pi_lesegrenze_faehig.cache_clear()
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: None)
    try:
        assert ca.treue_faehig("pi", "papiere_und_stand")[0] is False
    finally:
        ca._pi_lesegrenze_faehig.cache_clear()


@pytest.mark.parametrize("pruef_art", ["go_nachpruefung", "go_sichtung", "treue"])
def test_pi_profil_bis_zum_echten_spawn(monkeypatch, material, pruef_art):
    from test_cli_adapter import _args
    job, files, _ = material
    prompt = job / "auftrag.md"
    prompt.write_text("Messprobe", encoding="utf-8")
    args = _args(prompt, cli="pi", model="openai/gpt-6.1-sol")
    args.workspace_root = str(job)
    args.control_root = str(ROOT)
    args.pruef_art = pruef_art
    args.papier_datei = [str(p) for p in files[:2]]
    if pruef_art != "treue":
        args.stand_ordner = str(job / "stand")
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "pi")
    monkeypatch.setattr(ca, "treue_faehig", lambda *a: (True, ""))
    monkeypatch.setattr(ca, "_collector_sicherstellen", lambda: None)
    monkeypatch.setattr(ca, "_langfuse_pruefen", lambda: None)
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    calls = []

    def spawn(argv, text, timeout, **kw):
        calls.append((argv, kw))
        allow = kw["extra_env"]["KS_PI_READ_ALLOWLIST"]
        assert gate.papier_lese_grund(str(files[0]), kw["cwd"], allow) is None
        assert "ausserhalb" in gate.papier_lese_grund(str(files[2]), kw["cwd"], allow)
        assert "ausserhalb" in gate.papier_lese_grund(str(files[4]), kw["cwd"], allow)
        return "", "", 0

    monkeypatch.setattr(ca, "_spawn", spawn)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        ca.cmd_run(args)
    assert len(calls) == 1
    argv, kw = calls[0]
    assert argv[argv.index("--tools") + 1] == "read"
    allow = json.loads(kw["extra_env"]["KS_PI_READ_ALLOWLIST"])
    assert allow["files"] == [str(p.resolve()) for p in files[:2]]
    assert allow["directories"] == ([] if pruef_art == "treue" else [str(job / "stand")])


def test_pi_go_ohne_allowlist_startet_nicht(monkeypatch, material):
    from test_cli_adapter import _args
    job, _, _ = material
    p = job / "auftrag.md"
    p.write_text("Probe", encoding="utf-8")
    args = _args(p, cli="pi", model="openai/gpt-6.1-sol")
    args.pruef_art = "go_nachpruefung"
    args.stand_ordner = str(job / "stand")
    monkeypatch.setattr(ca, "_spawn", lambda *a, **k: pytest.fail("offener Pi-Start"))
    with contextlib.redirect_stderr(io.StringIO()):
        assert ca.cmd_run(args) == ca.EX_USAGE


def test_pi_stand_reads_entwerten_papier_nachweis_nicht(material):
    job, files, _ = material
    proto = ca.PapierLeseProtokoll("pi", files[:2], job, stand_ordner=job / "stand")
    for i, p in enumerate([files[0], files[1], files[3]]):
        proto.zeile(json.dumps({"type": "tool_execution_start", "toolName": "read", "toolCallId": str(i), "args": {"path": str(p)}}))
        proto.zeile(json.dumps({"type": "tool_execution_end", "toolName": "read", "toolCallId": str(i), "isError": False}))
    proof = proto.nachweis()
    assert proof["status"] == "belegt"
    assert proof["fremd_gelesen"] == []
    assert set(proof["erfolgreiche_pfade"]) == {str(files[i]) for i in (0, 1, 3)}


@pytest.mark.parametrize("freigabe,faehig,gleiche_familie,ok", [
    (True, True, False, True), (False, True, False, False),
    (True, False, False, False), (True, True, True, False)])
def test_go_wahl_pi_karte_familie_version(monkeypatch, freigabe, faehig, gleiche_familie, ok):
    k = {"cli": "pi", "model": "pruefer", "familie": "B", "konto": "Test"}
    import modellkarte
    monkeypatch.setattr(modellkarte, "kategorie_quelle", lambda: gn.gc._pruefkarte())
    monkeypatch.setattr(gn.gc, "familie", lambda m: "A" if m == "autor" or gleiche_familie else "B")
    monkeypatch.setattr(gn.eskalation, "kandidaten", lambda *a, **kw: [k])
    monkeypatch.setattr(gn.gc, "_pruefkarte", lambda: {("pi", "pruefer"): {"freigabe": ["pruefung"] if freigabe else []}})
    monkeypatch.setattr(gn.gc, "treue_faehig", lambda *a: (faehig, "unbelegt"))
    if ok:
        wahl = gn.modell_waehlen("autor")
        assert (wahl["cli"], wahl["model"]) == (k["cli"], k["model"])
        assert wahl["denkstufe"] is not None
        assert wahl["wahl_grund"].startswith("Wahl go_nachpruefung:")
    else:
        with pytest.raises(ValueError):
            gn.modell_waehlen("autor")


@pytest.mark.parametrize("pruef_art", ["go_nachpruefung", "go_sichtung"])
def test_gegencheck_go_pi_bis_adapter(monkeypatch, tmp_path, pruef_art):
    from test_gegencheck import _treue_args, _treue_naehte, _TERRA as _LUNA, _DSF
    _treue_naehte(monkeypatch)
    # Versionsprobe ist die externe CLI-Grenze; ihr echter Cache-/Versionsweg
    # wird oben separat gefahren. Die alte OC-Fixture kennt keine Pi-Probe.
    monkeypatch.setattr(ca, "_pi_lesegrenze_faehig", lambda: (True, ""))
    karte = {("pi", _LUNA): {"freigabe": {"pruefung"}}, ("pi", _DSF): {"freigabe": {"pruefung"}}}
    args = _treue_args(tmp_path, pruef_art=pruef_art, karte=karte,
        kandidaten=(("pi", _LUNA), ("pi", _DSF)),
        override=["0=pi:" + _LUNA, "1=pi:" + _DSF])
    args.stand_commit = "test-commit"

    def export(commit, job):
        assert commit == "test-commit"
        stand = Path(job) / "stand"
        stand.mkdir()
        (stand / "a.py").write_text("pass", encoding="utf-8")
        return stand

    monkeypatch.setattr(gc, "_stand_exportieren", export)
    calls = []

    def warte(argv, puls_datei=None, **kw):
        calls.append(argv)
        assert argv[argv.index("--cli") + 1] == "pi"
        assert argv[argv.index("--stand-ordner") + 1].endswith("stand")
        assert "--papier-datei" in argv
        assert "--control-root" not in argv  # Pi nutzt den echten Steuerbaum.
        return 0, json.dumps({"raw_output": "VERDIKT: GO\n", "meta": {
            "returncode": 0, "run_status": "ok", "lese_nachweis": {
                "status": "belegt", "fremd_gelesen": [], "fremd_versucht": []}}}), ""

    monkeypatch.setattr(gc.adapter_puls, "warte_beobachtet", warte)
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        gc.cmd_check(args)
    report = json.loads(out.getvalue())
    assert len(calls) == 2, err.getvalue() + str(report)
    assert all(f["cli"] == "pi" and f["adapter_exit"] == 0 for f in report["findings"])


def test_smoke_pi_schritte_werden_angestossen(monkeypatch, tmp_path):
    monkeypatch.setattr(smoke, "_REPO_ROOT", tmp_path)
    calls = []
    monkeypatch.setattr(smoke, "_step_cli_run", lambda *a: calls.append(("cli", a)) or smoke.StepResult(a[0], a[1]))
    monkeypatch.setattr(smoke, "_step_build", lambda *a: smoke.StepResult(a[0], a[1]))
    monkeypatch.setattr(smoke, "_step_gegencheck", lambda *a, **kw: calls.append(("gc", a, kw)) or smoke.StepResult(a[0], a[1]))
    args = types.SimpleNamespace(opencode_model="o", claude_model="c", agy_model="a", pi_model="openai/gpt-6.1-sol",
        native="claude", timeout=120, full=False, keep=False)
    steps = smoke.run_live(args)
    assert {s.step_id for s in steps} >= {"S8", "S9"}
    assert any(c[0] == "cli" and c[1][0] == "S8" and c[1][2] == "pi" for c in calls)
    assert any(c[0] == "gc" and c[1][0] == "S9" and c[2]["pi_model"] == args.pi_model for c in calls)


@pytest.mark.parametrize("echter_pi", [True, False])
def test_smoke_s9_prueft_pi_identitaet_im_befund(monkeypatch, tmp_path, echter_pi):
    model = "openai/gpt-6.1-sol"
    calls = []

    def run(argv, timeout):
        calls.append(argv)
        findings = [dict(cli="pi" if echter_pi else "opencode", model=model,
                         adapter_exit=0, returncode=0, verdict="GO"),
                    dict(cli="pi", model="commandcode/z-ai/glm-5.3-flash",
                         adapter_exit=0, returncode=0, verdict="GO")]
        return 0, json.dumps({"findings": findings}), "", 0.1

    monkeypatch.setattr(smoke, "_run", run)
    result = smoke._step_gegencheck("S9", "Pi", "claude", tmp_path, 120, pi_model=model)
    assert result.status == ("PASS" if echter_pi else "FAIL")
    assert calls[0][calls[0].index("--pruefer-override") + 1] == "0=pi:" + model
