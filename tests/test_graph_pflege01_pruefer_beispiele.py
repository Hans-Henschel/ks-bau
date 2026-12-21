"""ticket-1529: die neun verbindlichen Beispiele, ohne echte Modellstarts.

77-t1308 / 80-t1365 / 80-t1366 / 65-t1124 / 65-t1136.
Modellnamen sind Platzhalter; nur Prozess-/Registry-Grenzen werden gefakt.
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import gegencheck as gc
import eskalation as es
import graph_prototype_w_graph2 as gp
import graph_starter as gs
import model_registry as mr


def _state(**kw):
    # #3236 E9.3: Ticket steht im Zustand; kein Git-Subprozess zur Ticket-Suche.
    state = dict(welle_id="TEST-pruefer", set_id="ticket-9001",
                 native="claude", build_model="b1",
                 prompt_file="auftrag.md", test_gate_ok=True, stufe=0,
                 pruefer_override=[], vorfeld_tor_scharf=True,
                 plan_docs=["plan.md"], konzept_doc="konzept.md",
                 hauptplan_doc="hauptplan.md")
    state.update(kw)
    return state


def _finding(cli="opencode", model="mA", verdict="GO", **kw):
    finding = dict(cli=cli, model=model, adapter_exit=0, returncode=0,
                   verdict=verdict, pruefblockade=[], blockers=[])
    finding.update(kw)
    return finding


def _audit(monkeypatch, state, findings, code=0, stderr="", stdout=None):
    calls = []
    def fake(cmd, **kwargs):
        calls.append(cmd)
        return SimpleNamespace(returncode=code, stderr=stderr,
                               stdout=json.dumps({"findings": findings})
                               if stdout is None else stdout)
    monkeypatch.setattr(gp.subprocess, "run", fake)
    return gp.pruefen_node(state), calls


def _overrides(cmd):
    return [cmd[i + 1] for i, arg in enumerate(cmd) if arg == "--pruefer-override"]


def _judge(raw):
    return gc._judge(dict(cli="opencode", model="mA", adapter_exit=0,
                          returncode=0, raw_output=raw))


def test_beispiel_1_paar_bleibt_und_bauerwechsel_ignoriert_es(monkeypatch):
    findings = [_finding(verdict="NO-GO"), _finding("claude", "mB")]
    state = _state()
    out, _ = _audit(monkeypatch, state, findings, 2)
    state.update(out)
    _, calls = _audit(monkeypatch, state, findings, 2)
    assert _overrides(calls[0]) == ["0=opencode:mA", "1=claude:mB"]
    state.update(bau_modell_override="b2", pruefer_override=[(0, "claude", "mC")])
    _, calls = _audit(monkeypatch, state, findings, 2)
    assert _overrides(calls[0]) == ["0=claude:mC"]


def test_beispiel_2_blockade_ist_immer_ausfall():
    line = "PRUEFBLOCKADE: kein Lesezugriff auf docs/x.md"
    for verdict in ("GO", "NO-GO"):
        for einwand in ("", "EINWAND: scripts/x.py:12 — falsch\n"):
            f = _judge(line + "\n" + einwand + "VERDIKT: " + verdict)
            assert f["verdict"] is None
            assert f["pruefblockade"] == [line]
            assert f["note"] == "Prüfer-Ausfall (PRUEFBLOCKADE): kein Lesezugriff auf docs/x.md"
            assert bool(f["einwaende"]) == bool(einwand)


def test_beispiel_3_report_und_stderr_bei_blockade(monkeypatch, tmp_path, capsys):
    prompt = tmp_path / "auftrag.md"
    prompt.write_text("Bitte pruefen.", encoding="utf-8")
    monkeypatch.setattr(gc, "waehle_pairing", lambda *a, **k:
                        ([("opencode", "mA"), ("claude", "mB")], "test", []))
    monkeypatch.setattr(gc, "assert_pairing_fremd", lambda *a, **k: (True, ""))
    monkeypatch.setattr(mr, "pruefe_modellname", lambda *a, **k: (True, ""))
    monkeypatch.setattr(gc, "familie", lambda m: {"mA": "famA", "mB": "famB"}.get(m))
    def adapter(cli, model, *a, **kw):
        raw = "VERDIKT: GO"
        if model == "mA":
            raw = "PRUEFBLOCKADE: nichts ausführbar\nEINWAND: scripts/x.py:12 — falsch\n" + raw
        return dict(cli=cli, model=model, adapter_exit=0, returncode=0, raw_output=raw)
    monkeypatch.setattr(gc, "run_adapter", adapter)
    code = gc.cmd_check(SimpleNamespace(native="claude", prompt_file=str(prompt),
                                       effort=None, timeout=0))
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    assert code == gc.exit_verdict(report["findings"]) == 4
    assert report["pruefer_ausfall"] == [dict(platz=0, cli="opencode", model="mA",
                                             grund="nichts ausführbar")]
    assert any(line.startswith("[gegencheck] PRUEFER-AUSFALL") and "nichts ausführbar" in line
               for line in captured.err.splitlines())


def test_beispiel_4_blockade_tauscht_slot_mischfall_baut(monkeypatch):
    bad = _finding(verdict=None, pruefblockade=["PRUEFBLOCKADE: kein Zugriff"])
    good = _finding("claude", "mB")
    report = dict(exit_code=4, findings=[bad, good])
    monkeypatch.setattr(gc, "familie", lambda model: "famB" if model == "mB" else "famA")
    monkeypatch.setattr(gc, "kandidaten_pruefer", lambda *a, **k:
                        [dict(cli="opencode", model="mC", familie="famA")])
    ent = es.entscheide(_state(), report)
    assert es.classify(_state(), report) is es.Situation.PRUEF_NO_GO_UNBELEGT
    assert (ent.ziel, ent.achse, ent.slot, ent.zaehler) == ("pruefen", "modell", "pruefer", "infra")
    assert ent.pruefer_override == [(0, "opencode", "mC")]
    assert ent.bau_ausschluss_art is None
    good.update(verdict="NO-GO", einwaende=["EINWAND: scripts/x.py:12 — falsch"])
    assert gc.exit_verdict([bad, good]) == 2
    report["exit_code"] = 2
    assert es.classify(_state(), report) is es.Situation.PRUEF_NO_GO
    assert es.entscheide(_state(), report).ziel == "bauen"


def test_beispiel_5_vorab_fehler_bis_abbruch(monkeypatch, capsys):
    line = "FEHLER (Paar-/Freigabe-Sperre): kein zweites Modell"
    out, _ = _audit(monkeypatch, _state(), [], 1, line, stdout="")
    assert capsys.readouterr().err == line
    report = out["pruefen_report"]
    assert report["stderr_fehler"] == [line]
    ent = es.entscheide(_state(), report)
    assert ent.situation is es.Situation.UNBEKANNT and ent.abbruch
    assert line in ent.grund


def test_beispiel_6_starter_reicht_paar_unveraendert_durch():
    args = gs.build_parser().parse_args(["--von", "pruefung", "--prompt-file", "p.md"])
    args.welle_id = args.set_id = "ticket-1529"
    ohne = gs._graph_kommando(args)
    args.pruefer_override = ["0=opencode:mA", "1=claude:mB"]
    mit = gs._graph_kommando(args)
    assert _overrides(mit) == args.pruefer_override
    index = ohne.index("--native") + 2
    assert mit == ohne[:index] + ["--pruefer-override", "0=opencode:mA",
                                 "--pruefer-override", "1=claude:mB"] + ohne[index:]


def test_beispiel_7_alle_pruefknoten_und_parser(monkeypatch, capsys, tmp_path):
    calls = []
    def fake(cmd, **kw):
        calls.append(cmd)
        return SimpleNamespace(returncode=3, stdout="", stderr="")
    monkeypatch.setattr(gp.subprocess, "run", fake)
    plan = tmp_path / "BAUPLAN_X.md"
    plan.write_text("# BAUPLAN — Probe\n", encoding="utf-8")
    state = _state(plan_docs=[str(plan)],
                   pruefer_override=[(0, "opencode", "mA"), (1, "claude", "mB")])
    for node in (gp.kontra_node, gp.treue_node, gp.gegencheck_node, gp.pruefen_node):
        node(state)
        assert _overrides(calls[-1]) == ["0=opencode:mA", "1=claude:mB"]
        mit = calls[-1]
        node(dict(state, pruefer_override=[]))
        ohne = calls[-1]
        ohne_overrides = []
        i = 0
        while i < len(mit):
            if mit[i] == "--pruefer-override":
                i += 2
            else:
                ohne_overrides.append(mit[i])
                i += 1
        assert ohne == ohne_overrides
    before = len(calls)
    assert gp.main(["--welle-id", "TEST-pruefer", "--set-id", "ticket-1529",
                    "--pruefer-override", "x=y"]) == 1
    assert len(calls) == before
    err = capsys.readouterr().err
    assert "FEHLER: --pruefer-override" in err and "SLOT=CLI:MODEL" in err


def test_beispiel_8_unparsbar_ohne_blockade():
    report = dict(exit_code=4, findings=[_finding(verdict=None), _finding("claude", "mB")])
    assert es.classify(_state(), report) is es.Situation.PRUEF_UNPARSBAR


def test_beispiel_9_teilausfall_haelt_erfolgreichen_slot_fest(monkeypatch):
    findings = [_finding("claude", "mA", None, pruefblockade=["PRUEFBLOCKADE: Zugriff"]),
                _finding("opencode", "mB")]
    state = _state()
    out, _ = _audit(monkeypatch, state, findings, 4)
    assert out["pruefer_paar_fest"] == [(1, "opencode", "mB")]
    state.update(out)
    state["pruefer_override"] = [(0, "claude", "mC")]
    _, calls = _audit(monkeypatch, state, findings, 4)
    assert _overrides(calls[0]) == ["1=opencode:mB", "0=claude:mC"]
