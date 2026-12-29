"""#6048: Reminder gelesen/bestaetigt; CWD ist Ticket-Worktree.
Muss-Abhaengigkeiten: ks_gate.js -> _pi_fakten/meta -> run_adapter/cmd_build
-> build_node -> classify/entscheide. Neue Abhaengigkeiten: leer.
Nachbesserung: build_node/plan_fp_bau -> plan_wurzel/_plan_pruefwert;
mit Plan-Papieren unveraendert, ohne Plan-Papiere keine Papier-Abhaengigkeit.
Bestehende Quittungs-Tests bleiben unveraendert; docs/tech: BAU_MELDUNG leer.
Vorab/Verify RED: alter Waechter blockiert ohne Urteil nach einem Aufruf;
test_gate_zweiter_versuch_erlaubt verlangt Wiederholung und Durchlass.
V1: echtes Node fuer den Subprozess-Vertrag. V3/V8: nur Kopie mit 2000/4000 ms
(Router: gesunder Start 0,1 s, Last bis 0,6 s). Attrappe haengt 30 s.
Node-Grenze 15 s beendet defekten Testlauf. V5-Lastprobe beim Landen offen.
"""
import contextlib
import io
import json
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
import build
import cli_adapter as ca
import eskalation as es
import graph_prototype_w_graph2 as gp
from test_quittung_1528_beispiele import (
    _state, _eskalieren, _situation, _build_node_mit_stdout,
)

ROOT = Path(__file__).resolve().parents[1]
MARKE = "KS-GATE-AUSFALL Versuch 1: ETIMEDOUT, 5000 ms; Versuch 2: ETIMEDOUT, 20000 ms"


@pytest.fixture(autouse=True)
def _aussengrenzen(monkeypatch, tmp_path):
    # V4: Papier-Arbeitsbaum und Anbieter-Zugangsliste sind Systemgrenzen;
    # kein Zugriff auf echten Papier-Baum oder echte Modell-CLI im Kettentest.
    import model_registry
    monkeypatch.setattr(gp, "plan_wurzel", lambda state: tmp_path)
    monkeypatch.setattr(model_registry, "pruefe_modellname", lambda *a, **k: (True, ""))


def _gate(tmp_path, antworten):
    ext = tmp_path / ".pi/extensions"
    hooks = tmp_path / "scripts/hooks"
    ext.mkdir(parents=True)
    hooks.mkdir(parents=True)
    source = (ROOT / ".pi/extensions/ks_gate.js").read_text(encoding="utf-8")
    assert source.count("= 5000;") == 1
    source = source.replace("= 5000;", "= 2000;")
    if "= 20000;" in source:  # im alten Stand fuer Verify RED noch nicht da
        assert source.count("= 20000;") == 1
        source = source.replace("= 20000;", "= 4000;")
        assert "= 4000;" in source
    assert "= 2000;" in source and "= 5000;" not in source
    assert "= 20000;" not in source
    (ext / "ks_gate.mjs").write_text(source, encoding="utf-8")
    adapter = """
import json
import pathlib
import time
p = pathlib.Path(__file__).with_name('anzahl')
n = int(p.read_text()) if p.exists() else 0
p.write_text(str(n + 1))
antworten = json.loads(pathlib.Path(__file__).with_name('antworten.json').read_text())
antwort = antworten[min(n, len(antworten) - 1)]
if antwort == 'HAENGT':
    # H2: die Wartezeit IST der gepruefte Fehler, keine Synchronisation.
    time.sleep(30)
else:
    print(antwort)
    if antwort.startswith('{') and json.loads(antwort).get('erlaubt') is False:
        raise SystemExit(2)  # echtes DENY-Protokoll, nicht nur Exit 0 mit false
"""
    (hooks / "pi_gate_adapter.py").write_text(adapter, encoding="utf-8")
    (hooks / "antworten.json").write_text(json.dumps(antworten), encoding="utf-8")
    runner = ext / "runner.mjs"
    runner.write_text("""
import gate from './ks_gate.mjs';
let handler;
gate({on: (name, fn) => {handler = fn;}});
console.log(JSON.stringify((await handler(
    {toolName:'read',input:{path:'normal.txt'}}, {cwd:process.cwd()})) ?? null));
""", encoding="utf-8")
    result = subprocess.run(["node", str(runner)], capture_output=True, text=True,
                            stdin=subprocess.DEVNULL, timeout=15, cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout), int((hooks / "anzahl").read_text())


@pytest.mark.parametrize("erste", ["", "HAENGT", "kein JSON"])
def test_gate_zweiter_versuch_erlaubt(tmp_path, erste):
    result, anzahl = _gate(tmp_path, [erste, '{"erlaubt":true}'])
    assert result is None
    assert anzahl == 2


@pytest.mark.parametrize("erlaubt", [False, True])
def test_gate_verbot_wird_nicht_wiederholt(tmp_path, erlaubt):
    result, anzahl = _gate(tmp_path, [json.dumps({"erlaubt": erlaubt, "grund": "verboten"})])
    if erlaubt:
        assert result is None
    else:
        assert result["block"] is True
        assert "verboten" in result["reason"]
    assert anzahl == 1


@pytest.mark.parametrize("antwort", ["kein Urteil", "HAENGT"])
def test_gate_ausfall_sperrt_mit_marke(tmp_path, antwort):
    result, anzahl = _gate(tmp_path, [antwort])
    assert result["block"] is True
    assert result["reason"].startswith("KS-GATE-AUSFALL")
    for i in (1, 2):
        assert re.search(rf"Versuch {i}: .*\d+ ms", result["reason"])
    assert result["reason"].count("ETIMEDOUT" if antwort == "HAENGT" else "Exit 0") == 2
    assert anzahl == 2


def _ende(fakten, text=MARKE, tool="read", **kw):
    ca._pi_fakten(dict(type="tool_execution_end", toolCallId="a", toolName=tool,
                      result={"content": [{"type": "text", "text": text}]}, **kw), fakten)


def _build(monkeypatch, tmp_path, fakten, extra_meta=None):
    roh = build.BUILD_BEGIN + json.dumps({"files": [], "bericht": MARKE,
        "meldung_art": "blockiert", "werkzeug_ausfall": MARKE}) + build.BUILD_END
    meta = dict(fakten.meta(), returncode=0)
    if extra_meta:
        meta.update(extra_meta)
    envelope = json.dumps({"raw_output": roh, "meta": meta})
    task = tmp_path / "task.txt"
    task.write_text("Reparatur", encoding="utf-8")
    args = SimpleNamespace(cli="pi", model="testmodell", task_file=str(task),
                           out_dir=str(tmp_path), effort=None, timeout=5,
                           bau_freigabe_override="Test-Attrappe ohne Modellaufruf")
    out = io.StringIO()
    with monkeypatch.context() as patch:
        patch.setattr(build.adapter_puls, "warte_beobachtet", lambda *a, **k: (0, envelope, ""))
        res = build.run_adapter("pi", "testmodell", task, 5)
        patch.setattr(build, "run_adapter", lambda *a, **k: res)
        with contextlib.redirect_stdout(out):
            rc = build.cmd_build(args)
    assert rc == 3
    return json.loads(out.getvalue())


def test_beleg_nur_aus_geblocktem_aufruf(monkeypatch, tmp_path):
    fakten = ca._LaufFakten("pi")
    assert "werkzeug_ausfall" not in _build(monkeypatch, tmp_path, fakten)
    _ende(fakten, isError=True, durationMs=1)
    assert "werkzeug_ausfall" not in fakten.meta()
    _ende(fakten, isError=False)
    assert "werkzeug_ausfall" not in fakten.meta()
    _ende(fakten, isError=True, text="anderer Fehler")
    assert "werkzeug_ausfall" not in fakten.meta()
    _ende(fakten, isError=True, text="Sperrgrund: " + MARKE)
    assert fakten.meta()["werkzeug_ausfall"] == MARKE
    assert _build(monkeypatch, tmp_path, fakten)["werkzeug_ausfall"] == MARKE
    _ende(fakten, isError=False, durationMs=1, tool="grep")
    assert fakten.meta()["werkzeug_ausfall"] == MARKE
    for tool in ("write", "edit", "bash", "powershell", "read"):
        _ende(fakten, isError=True)
        _ende(fakten, isError=False, durationMs=1, tool=tool)
        assert "werkzeug_ausfall" not in fakten.meta()
    assert "werkzeug_ausfall" not in _build(monkeypatch, tmp_path, fakten)
    for falsch in (True, [], {}, 42):
        assert "werkzeug_ausfall" not in _build(
            monkeypatch, tmp_path, fakten, {"werkzeug_ausfall": falsch})


def _kette(monkeypatch, state, belegt=True, art="blockiert"):
    obj = {"meldung": MARKE, "meldung_art": art}
    if belegt:
        obj["werkzeug_ausfall"] = MARKE
    state.update(_build_node_mit_stdout(monkeypatch, state, 3, json.dumps(obj)))
    return _eskalieren(monkeypatch, state)


def test_ausfall_ohne_commit_genau_eine_wiederholung(monkeypatch):
    state = _state(bau_commits=0, build_cli="pi")
    first = _kette(monkeypatch, state)
    assert _situation(first) == "BAU_WERKZEUG_AUSFALL"
    assert first["naechstes_ziel"] == "bauen"
    assert first["versuche_infra"] == 1
    assert not first.get("bau_wechsel_ausschluss")
    assert not first.get("modell_wechsel")
    state.update(first)
    state["eskalation_log"].append({"situation": "TEST_ROT"})
    second = _kette(monkeypatch, state)
    assert MARKE in second["abbruch_grund"]
    assert _situation(second) == "BAU_WERKZEUG_AUSFALL"
    assert gp._abbruch_anlass(_situation(second), second["abbruch_grund"]) == "werkzeug_ausfall"


@pytest.mark.parametrize("testcode, erwartet", [(0, "GRUEN"), (1, "TEST_ROT")])
@pytest.mark.parametrize("belegt,art", [(True, "blockiert"), (False, "leer")])
def test_ausfall_mit_commit_geht_zum_test(monkeypatch, testcode, erwartet, belegt, art):
    state = _state(bau_commits=1, test_returncode=testcode)
    result = _kette(monkeypatch, state, belegt=belegt, art=art)
    assert _situation(result) == erwartet
    assert not result.get("abbruch_grund")
    assert es.classify(state, quelle="bau") is es.Situation.GRUEN


@pytest.mark.parametrize("plan_docs", [None, ["plan.md"]])
def test_quittung_ohne_plan_braucht_keinen_papierbaum(monkeypatch, plan_docs):
    # Nearest: test_build_node_meldung_aus_letzter_stdout_zeile prueft die
    # Meldung, nicht die optionale Papier-Abhaengigkeit. Verify RED: ohne
    # Plan scheiterte build_node vor der Quittung an plan_wurzel().
    # Mit Plan muss ein Wurzelfehler weiterhin laut bleiben (kein Fallback).
    def papier_fehlt(state):
        raise gp._wurzeln.WurzelFehler("Papier fehlt")

    monkeypatch.setattr(gp, "plan_wurzel", papier_fehlt)
    state = _state(plan_docs=plan_docs, plan_fp_bau="alte Fassung")
    if plan_docs:
        with pytest.raises(gp._wurzeln.WurzelFehler, match="Papier fehlt"):
            _build_node_mit_stdout(monkeypatch, state, 3, '{"meldung":"Inhalt"}')
    else:
        result = _build_node_mit_stdout(monkeypatch, state, 3, '{"meldung":"Inhalt"}')
        assert result["bau_meldung"] == "Inhalt"
        assert result["plan_fp_bau"] is None


@pytest.mark.parametrize("art", ["blockiert", ""])
def test_inhaltliche_meldung_bleibt_terminal(monkeypatch, art):
    state = _state(bau_commits=1, bau_werkzeug_ausfall=MARKE)
    result = _kette(monkeypatch, state, belegt=False, art=art)
    assert state.get("bau_werkzeug_ausfall") is None
    assert _situation(result) == "BAU_MELDUNG"
    assert result["abbruch_grund"]
