"""#6048: Reminder gelesen/bestaetigt; CWD ist Ticket-Worktree.
Nachbesserung Review -2/-3: Notwendigkeit muss. Betroffen ausschliesslich:
scripts/cli_adapter.py und diese Tests. Abhaengigkeiten: Pi-Start/Ende ->
_LaufFakten -> meta; _spawn/Zeilenlimit -> gemeinsame Gate-Loeschregel.
Gate, Build und Klassifizierung unveraendert; neue Abhaengigkeiten: leer.
Vorab/Verify RED: frueher erlaubtes Ende loescht spaeteren Ausfall;
verworfene ueberlange Endzeile laesst beantworteten Ausfall stehen.
Neue Tests: reine Zustaende/BytesIO-Prozessgrenze, keine Wartezeit.
Muss-Abhaengigkeiten: ks_gate.js -> _pi_fakten/meta -> run_adapter/cmd_build
-> build_node -> classify/entscheide. Neue Abhaengigkeiten: leer.
Runde 4: Notwendigkeit muss. Betroffen: .pi/extensions/ks_gate.js,
scripts/cli_adapter.py, scripts/build.py, scripts/eskalation.py und diese Tests.
Abhaengigkeiten: Gate -> _pi_fakten/meta -> run_adapter/cmd_build ->
build_node (sauber, unveraendert) -> classify/entscheide/nachbau_leer_lage.
Neue externe Abhaengigkeiten: leer. Reminder gelesen und bestaetigt.
Verify RED vor Fix: Erlaubnis ohne Exit 0 verhindert Wiederholung (Fund 5);
Gate-Antwort mit Werkzeugfehler/Verbot laesst alten Beleg stehen (Fund 1);
read loescht Schreibausfall bzw. verdraengt ihn (Fund 4); fehlende Meldung
verliert Beleg und wechselt Modell (Fund 3); Ausfall verdeckt TEST_ROT und
bricht leeren Nachbau ab (Fund 2). Neue Warteprobe: einmal 2 s Timeout,
Attrappe druckt Erlaubnis vor 30 s Schlaf; sonst reine Zustandsproben.
Runde 3, betroffene Dateien: scripts/cli_adapter.py, scripts/eskalation.py,
scripts/graph_prototype_w_graph2.py, tests/test_gate_ausfall_6048.py.
Abhaengigkeiten: _pi_fakten -> Werkzeug-Beleg; build_node -> Plan-Pruefwert;
eskalation_node -> entscheide/Commit-Zaehler/test_commit_sha -> Log/Abbruch.
Gate/Kette unveraendert; weitere Abhaengigkeiten: leer. Notwendigkeit: muss.
Neue Tests: reine Zustaende, keine Wartezeit, unter 1 s (BAUCH vor Messung).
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
elif antwort == 'ERLAUBT_HAENGT':
    print('{"erlaubt":true}', flush=True)
    time.sleep(30)  # H2: gerade das fehlende saubere Ende wird geprueft.
elif antwort == 'ERLAUBT_EXIT_1':
    print('{"erlaubt":true}', flush=True)
    raise SystemExit(1)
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
    result = subprocess.run(["node", str(runner)], capture_output=True, encoding="utf-8",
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


def _start(fakten, ident, tool="read"):
    ca._pi_fakten(dict(type="tool_execution_start", toolCallId=ident,
                      toolName=tool, args={}), fakten)


def _ende(fakten, text=MARKE, tool="read", ident=None, **kw):
    if ident is None:
        ident = f"aufruf-{fakten.zeilennr}"
        _start(fakten, ident, tool)
    ca._pi_fakten(dict(type="tool_execution_end", toolCallId=ident, toolName=tool,
                      result={"content": [{"type": "text", "text": text}]}, **kw), fakten)


def _build(monkeypatch, tmp_path, fakten, extra_meta=None, roh=None):
    if roh is None:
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
    return json.loads(out.getvalue()) if out.getvalue().strip() else None


@pytest.mark.parametrize("erste,zweite", [
    ("ERLAUBT_HAENGT", '{"erlaubt":true}'),
    ("ERLAUBT_EXIT_1", '{"erlaubt":true}'),
    ("ERLAUBT_EXIT_1", '{"erlaubt":false,"grund":"verboten"}'),
])
def test_erlaubnis_ohne_sauberes_ende_wird_wiederholt(tmp_path, erste, zweite):
    result, anzahl = _gate(tmp_path, [erste, zweite])
    assert anzahl == 2
    if json.loads(zweite)["erlaubt"]:
        assert result is None
    else:
        assert result["block"] is True
        assert result["reason"].startswith("KS-Pi-Wächter:")
        assert "verboten" in result["reason"]


@pytest.mark.parametrize("antwort", [
    {"isError": True, "durationMs": 1, "text": "pytest rot"},
    {"isError": True, "text": "KS-Pi-Wächter: verboten"},
    {"isError": False, "text": "ok"},
])
@pytest.mark.parametrize("tool", ["write", "edit", "bash", "powershell", "read"])
def test_gate_antwort_loescht_beleg(tool, antwort):
    fakten = ca._LaufFakten("pi")
    _ende(fakten, tool=tool, isError=True)
    assert fakten.meta()["werkzeug_ausfall"] == MARKE
    _ende(fakten, tool=tool, **antwort)
    assert "werkzeug_ausfall" not in fakten.meta()


@pytest.mark.parametrize("tool", ["write", "edit", "bash", "powershell"])
@pytest.mark.parametrize("read_ausfall_zuerst", [False, True])
def test_read_loescht_schreib_ausfall_nicht(tool, read_ausfall_zuerst):
    fakten = ca._LaufFakten("pi")
    if read_ausfall_zuerst:
        _ende(fakten, text=MARKE + " read", isError=True)
    _ende(fakten, text=MARKE + " schreiben", tool=tool, isError=True)
    if not read_ausfall_zuerst:
        _ende(fakten, text=MARKE + " read", isError=True)
    assert fakten.meta()["werkzeug_ausfall"] == MARKE + " schreiben"
    _ende(fakten, text="ok", isError=False, durationMs=1)
    assert fakten.meta()["werkzeug_ausfall"] == MARKE + " schreiben"
    _ende(fakten, text="ok", tool=tool, isError=False, durationMs=1)
    assert "werkzeug_ausfall" not in fakten.meta()


@pytest.mark.parametrize("tool", ["read", "write", "edit", "bash", "powershell"])
@pytest.mark.parametrize("fall", ["parallel", "ohne_start", "ausfaelle_umgekehrt"])
def test_frueher_erlaubter_aufruf_loescht_beleg_nicht(tool, fall):
    # Naechster: test_gate_antwort_loescht_beleg; dort nur serielle Aufrufe.
    fakten = ca._LaufFakten("pi")
    if fall != "ohne_start":
        _start(fakten, "frueh", tool)
    _start(fakten, "spaet", tool)
    _ende(fakten, tool=tool, ident="spaet", isError=True)
    if fall == "ausfaelle_umgekehrt":
        _ende(fakten, text=MARKE + " alt", tool=tool, ident="frueh", isError=True)
    else:
        _ende(fakten, text="ok", tool=tool, ident="frueh", isError=False, durationMs=1)
    assert fakten.meta()["werkzeug_ausfall"] == MARKE
    _ende(fakten, text="ok", tool=tool, isError=False, durationMs=1)
    assert "werkzeug_ausfall" not in fakten.meta()


@pytest.mark.parametrize("tool", ["read", "write"])
@pytest.mark.parametrize("kopf", ["spaeter", "frueher", "ohne_start", "unlesbar"])
def test_ueberlange_gate_antwort_loescht_beleg(monkeypatch, tool, kopf):
    # Naechster: test_gate_antwort_loescht_beleg; nur hier echter _spawn-Leser
    # mit verworfener Endzeile. V4: nur Fremdprozess durch BytesIO ersetzt.
    fakten = ca._LaufFakten("pi")
    if kopf == "frueher":
        _start(fakten, "antwort", tool)
    _ende(fakten, tool=tool, isError=True)
    if kopf == "spaeter":
        _start(fakten, "antwort", tool)
    end = dict(type="tool_execution_end", toolCallId="antwort", toolName=tool,
               result={"content": [{"type": "text", "text": "x" * ca.PI_ZEILE_MAX}]},
               isError=False, durationMs=1)
    if kopf == "unlesbar":
        end = dict(type=end.pop("type"), result=end.pop("result"), **end)
    roh = (json.dumps(end) + "\n").encode()
    proc = SimpleNamespace(pid=123456, stdin=io.BytesIO(), stdout=io.BytesIO(roh),
                           stderr=io.BytesIO(), returncode=0, poll=lambda: 0,
                           wait=lambda **kw: 0)
    monkeypatch.setattr(ca.subprocess, "Popen", lambda *a, **kw: proc)
    puls = ca.adapter_puls.Puls()
    puls.lauf_fakten = fakten
    _, _, rc = ca._spawn(["fake-pi"], "", 0, puls=puls, cli="pi")
    assert rc == 0
    assert puls.pi_verworfen_anzahl == 1
    if kopf == "spaeter":
        assert "werkzeug_ausfall" not in fakten.meta()
    else:
        assert fakten.meta()["werkzeug_ausfall"] == MARKE


@pytest.mark.parametrize("commits", [0, 1])
def test_ausfall_ohne_bauer_meldung_wird_wiederholt(monkeypatch, tmp_path, commits):
    fakten = ca._LaufFakten("pi")
    roh = "Ich kann nicht schreiben, die Werkzeuge sind blockiert."
    assert _build(monkeypatch, tmp_path, fakten, roh=roh) is None
    _ende(fakten, tool="write", isError=True)
    obj = _build(monkeypatch, tmp_path, fakten, roh=roh)
    assert obj["werkzeug_ausfall"] == MARKE
    assert "meldung" not in obj
    state = _state(bau_commits=commits, build_cli="pi", test_returncode=0)
    state.update(_build_node_mit_stdout(monkeypatch, state, 3, json.dumps(obj)))
    assert not state.get("bau_meldung")
    result = _eskalieren(monkeypatch, state)
    if commits:
        assert _situation(result) == "GRUEN"
        assert not result.get("abbruch_grund")
    else:
        assert _situation(result) == "BAU_WERKZEUG_AUSFALL"
        assert result["naechstes_ziel"] == "bauen"
        assert result["versuche_infra"] == 1
        assert not result.get("bau_wechsel_ausschluss")
        assert not result.get("modell_wechsel")
        state.update(result)
        second = _eskalieren(monkeypatch, state)
        assert _situation(second) == "BAU_WERKZEUG_AUSFALL"
        assert MARKE in second["abbruch_grund"]


@pytest.mark.parametrize("vorrunde", [
    {"situation": "TEST_ROT"}, {"situation": "BAU_FEHLER", "quelle": "test"},
])
def test_leerer_nachbau_nach_ausfall(monkeypatch, vorrunde):
    state = _state(bau_commits=0, versuche_inhalt=1, test_returncode=0,
                   eskalation_log=[vorrunde])
    first = _kette(monkeypatch, state)
    assert _situation(first) == "BAU_WERKZEUG_AUSFALL"
    state.update(first)
    result = _kette(monkeypatch, state, belegt=False, art="leer")
    assert es.nachbau_leer_lage(state)
    assert _situation(result) == "NACHBAU_LEER"
    assert not result.get("abbruch_grund")
    # Wie test_wfix2_beispiele: ende ist kein Ruecksprung; echte Route pruefen.
    assert result["naechstes_ziel"] == "ende"
    state.update(result)
    assert gp.route_nach_test(state) == "pruefen_node"


def test_beleg_nur_aus_geblocktem_aufruf(monkeypatch, tmp_path):
    fakten = ca._LaufFakten("pi")
    assert "werkzeug_ausfall" not in _build(monkeypatch, tmp_path, fakten)
    _ende(fakten, isError=True, durationMs=1)
    assert "werkzeug_ausfall" not in fakten.meta()
    _ende(fakten, isError=False)
    assert "werkzeug_ausfall" not in fakten.meta()
    _ende(fakten, isError=True, text="anderer Fehler")
    assert "werkzeug_ausfall" not in fakten.meta()
    _ende(fakten, isError=True, text=MARKE)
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


def test_marke_mitten_im_text_belegt_nichts(monkeypatch, tmp_path):
    # Verify RED: ein echter Sperrgrund mit Marken-Pfad wird zum Ausfall-Beleg.
    # Nearest: test_beleg_nur_aus_geblocktem_aufruf prueft keine eingebettete Marke.
    fakten = ca._LaufFakten("pi")
    _ende(fakten, isError=True,
          text="Sperrgrund: Zugriff auf /regeln/KS-GATE-AUSFALL.md verboten")
    assert "werkzeug_ausfall" not in fakten.meta()
    assert "werkzeug_ausfall" not in _build(monkeypatch, tmp_path, fakten)


@pytest.mark.parametrize("vor,nach", [(0, 1), (1, 1), (0, 0)])
def test_stopp_mit_commit_nennt_commit_und_weg(monkeypatch, capsys, vor, nach):
    # Verify RED: terminaler Grund verschweigt Runden-Commit und --von test.
    # Nearest: test_inhaltliche_meldung_bleibt_terminal prueft nur den Stopp.
    state = _state(bau_commits_vor_runde=vor, bau_commits=nach,
                   test_commit_sha="runden-commit-6048")
    result = _kette(monkeypatch, state, belegt=False)
    assert _situation(result) == "BAU_MELDUNG"
    grund = result["abbruch_grund"]
    log_grund = result["eskalation_log"][-1]["grund"]
    assert MARKE in grund
    assert "ohne Quittung" not in log_grund
    assert "nicht als Infra-Panne gewertet" not in log_grund
    assert "nicht als Infra-Panne gewertet" not in capsys.readouterr().err
    for text in (grund, log_grund):
        if nach > vor:
            assert "runden-commit-6048" in text
            assert "graph_starter.py --von test" in text
        else:
            assert "runden-commit-6048" not in text
            assert "graph_starter.py --von test" not in text


@pytest.mark.parametrize("belegt,art", [(True, "blockiert"), (False, "leer")])
@pytest.mark.parametrize("testcode,erwartet", [(0, "GRUEN"), (1, "TEST_ROT")])
def test_commit_weg_behaelt_bauer_meldung(monkeypatch, belegt, art, testcode, erwartet):
    # Verify RED: Commit-Weg loggt nur "ohne Quittung", verschluckt die Meldung.
    # Nearest: test_ausfall_mit_commit_geht_zum_test prueft nur die Klassifikation.
    meldung = "Bauer meldet:  genauer Wortlaut\nmit zweiter Zeile."
    obj = {"meldung": meldung, "meldung_art": art}
    if belegt:
        obj["werkzeug_ausfall"] = MARKE
    state = _state(bau_commits=1, test_returncode=testcode)
    state.update(_build_node_mit_stdout(monkeypatch, state, 3, json.dumps(obj)))
    result = _eskalieren(monkeypatch, state)
    assert _situation(result) == erwartet
    assert not result.get("abbruch_grund")
    grund = result["eskalation_log"][-1]["grund"]
    assert meldung in grund
    assert "ohne Quittung" not in grund


def test_ausfall_feld_nur_bei_bedarf(monkeypatch):
    """Nachbesserung a43b3d9, Notwendigkeit: muss; reine Zustandsprobe.

    Betroffen: build_node in scripts/graph_prototype_w_graph2.py, diese Datei,
    Ausfall-Liste in tests/test_graph_pflege01_e6_beispiele.py.
    Abhaengigkeiten: build.py-stdout -> build_node-Updates -> GraphState ->
    eskalation.classify; Alt-Aufrufer E1/E2/Bauwahl erwarten unveraenderte Keys.
    Gate/Adapter/Klassifizierung: sauber, unveraendert. Neue Abhaengigkeiten: leer.
    Verify RED: ohne Beleg liefert build_node unerwartet einen None-Schluessel.
    Naechster: test_inhaltliche_meldung_bleibt_terminal prueft das Ruecksetzen,
    nicht das Fehlen des Schluessels bei einem Alt-Aufrufer ohne alten Beleg.
    """
    state = _state(bau_commits=0)
    ohne_beleg = json.dumps({"meldung": "Reparatur blockiert", "meldung_art": "blockiert"})
    updates = _build_node_mit_stdout(monkeypatch, state, 3, ohne_beleg)
    assert "bau_werkzeug_ausfall" not in updates

    mit_beleg = json.dumps({"werkzeug_ausfall": MARKE})
    updates = _build_node_mit_stdout(monkeypatch, state, 3, mit_beleg)
    assert updates["bau_werkzeug_ausfall"] == MARKE
    state.update(updates)

    updates = _build_node_mit_stdout(monkeypatch, state, 3, ohne_beleg)
    assert "bau_werkzeug_ausfall" in updates
    assert updates["bau_werkzeug_ausfall"] is None
    state.update(updates)
    updates = _build_node_mit_stdout(monkeypatch, state, 3, ohne_beleg)
    assert "bau_werkzeug_ausfall" not in updates


@pytest.mark.parametrize("art", ["blockiert", ""])
def test_inhaltliche_meldung_bleibt_terminal(monkeypatch, art):
    state = _state(bau_commits=1, bau_werkzeug_ausfall=MARKE)
    result = _kette(monkeypatch, state, belegt=False, art=art)
    assert state.get("bau_werkzeug_ausfall") is None
    assert _situation(result) == "BAU_MELDUNG"
    assert result["abbruch_grund"]
