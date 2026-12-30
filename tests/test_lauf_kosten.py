"""W-MW-1a E1: Rohangaben je Lauf, keine Dienst- oder Modell-Aufrufe.

Verify RED: die bestehende Huelle verliert Konto/Kostenart/Startstand;
test_huelle_traegt_konto_kostenart_und_stand prueft genau diesen Verlust.
"""
from argparse import Namespace
from pathlib import Path
import sys
import types

import cli_adapter
import pytest

from lauf_kosten import BAU_LAUF_GESTARTET, kontingent_stand, kostenart
from utils import atomic_write_json


def _huelle(monkeypatch):
    gesehen = {}
    def traceable(**kw):
        def deko(kern):
            def lauf(**felder):
                gesehen.update(felder)
                gesehen["ergebnis"] = kern(**{k: v for k, v in felder.items()
                                              if k != "langsmith_extra"})
            return lauf
        return deko
    monkeypatch.setitem(sys.modules, "langsmith", types.SimpleNamespace(traceable=traceable))
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    monkeypatch.setattr(cli_adapter, "_trace_versand_nutzbar", lambda: True)
    monkeypatch.setattr(cli_adapter, "_traceparent", lambda: None)
    monkeypatch.setattr(cli_adapter, "_verbrauch_in_spur", lambda *a: None)
    monkeypatch.setattr(cli_adapter, "_LETZTER_LAUF", {})
    return gesehen


def test_huelle_traegt_konto_kostenart_und_stand(monkeypatch, tmp_path):
    # Naechster Bestand: TestE1a1Metadaten.test_metadaten_tragen_set_welle_anlass;
    # dort fehlt die Konten-/Kosten-Zusicherung.
    import cockpit_orca_limits as limits
    pfad = tmp_path / "verlauf.json"
    atomic_write_json(pfad, {"version": 1, "series": {
        "local|codex|test|weekly": {"points": [[100, 25, 300]]}}})
    monkeypatch.setattr(limits, "VERLAUF_PFAD", pfad)
    gesehen = _huelle(monkeypatch)
    args = Namespace(cli="pi", model="openai/test", lauf_rolle="bauer")
    assert cli_adapter._mit_trace(lambda a: 4, args) == 4
    assert gesehen["konto"] == "openai"
    assert gesehen["kostenart"] == "abo"
    assert gesehen["kontingent_start"] == "test:weekly=25@100/300"
    for feld in ("konto", "kostenart", "kontingent_start"):
        assert gesehen["langsmith_extra"]["metadata"][feld] == gesehen[feld]


def test_kontingent_stand_nur_eigener_anbieter(tmp_path):
    # Bestand: test_cockpit_orca_limits testet den Parser, nicht Konto->Anbieter.
    pfad = tmp_path / "verlauf.json"
    series = {}
    for provider, ident, fenster in (("codex", "test", "weekly"),
            ("claude", "alph", "weekly"), ("claude", "beta", "weekly"),
            ("opencode-go", "test", "weekly"), ("opencode-go", "test", "monthly"),
            ("antigravity", "test", "gemini-weekly")):
        series[f"local|{provider}|{ident}|{fenster}"] = {
            "points": [[90, 10, 300], [200, 99, 400], [100, 25, 300]]}
    atomic_write_json(pfad, {"version": 1, "series": series})
    assert kontingent_stand("openai", pfad, 150) == "test:weekly=25@100/300"
    assert kontingent_stand("claude:anthropic", pfad, 150) == (
        "alph:weekly=25@100/300;beta:weekly=25@100/300")
    assert kontingent_stand("opencode-go", pfad, 150) == (
        "test:monthly=25@100/300;test:weekly=25@100/300")
    assert kontingent_stand("agy", pfad, 150) == "test:gemini-weekly=25@100/300"
    assert kontingent_stand("openai", pfad, 80) == ""
    assert kontingent_stand("commandcode", pfad, 150) == ""


def test_punkt_ohne_reset_verdeckt_keine_andere_messung(tmp_path, capsys):
    """Fehler: fehlender Reset wirft und verliert auch andere Konten/Fenster.
    Nachbar: test_kontingent_stand_nur_eigener_anbieter hat nur bekannte Resets.
    Grenze: echter Verlaufsparser, keine Orca-Formatveraenderung.
    """
    pfad = tmp_path / "verlauf.json"
    atomic_write_json(pfad, {"version": 1, "series": {
        "local|opencode-go|alph|weekly": {"points": [[90, 10, 300], [100, 25, None]]},
        "local|opencode-go|alph|monthly": {"points": [[100, 40, 400]]},
        "local|opencode-go|beta|weekly": {"points": [[100, 50, 300]]}}})
    assert kontingent_stand("opencode-go", pfad, 150) == (
        "alph:monthly=40@100/400;alph:weekly=25@100/unbekannt;beta:weekly=50@100/300")
    assert capsys.readouterr().err == ""


def test_kontingent_stand_ohne_datei_oder_defekt_leer(tmp_path, capsys, monkeypatch):
    pfad = tmp_path / "fehlt.json"
    assert kontingent_stand("openai", pfad, 150) == ""
    assert capsys.readouterr().err == ""
    for roh in ({"version": 2}, {"version": 1, "series": {
            "local|codex|test|weekly": {"points": "falsch"}}}):
        atomic_write_json(pfad, roh)
        assert kontingent_stand("openai", pfad, 150) == ""
        err = capsys.readouterr().err
        assert len(err.splitlines()) == 1
        assert "test" not in err and str(pfad) not in err
    def unlesbar(*a, **k):
        raise PermissionError("privat")
    monkeypatch.setattr(Path, "read_text", unlesbar)
    assert kontingent_stand("openai", pfad, 150) == ""
    assert len(capsys.readouterr().err.splitlines()) == 1


def test_kostenart_unbelegt_ist_ungewiss():
    for konto in ("", "opencode", "opencode:opencode", "unbelegt", "agy:agy"):
        assert kostenart(konto) == "ungewiss"
    for konto in ("claude:anthropic", "openai", "opencode-go", "commandcode", "agy"):
        assert kostenart(konto) == "abo"


def test_kontingent_ende_steht_am_ergebnis(monkeypatch, tmp_path, capsys):
    import cockpit_orca_limits as limits
    import lauf_kosten
    pfad = tmp_path / "verlauf.json"
    monkeypatch.setattr(limits, "VERLAUF_PFAD", pfad)
    def speichern(prozent, zeit):
        atomic_write_json(pfad, {"version": 1, "series": {
            "local|codex|test|weekly": {"points": [[zeit, prozent, 300]]}}})
    speichern(25, 100)
    gesehen = _huelle(monkeypatch)
    args = Namespace(cli="pi", model="openai/test")
    lesungen = []
    def messen(konto, modell=None):
        lesungen.append((konto, modell))
        return kontingent_stand(konto, modell=modell)
    monkeypatch.setattr(lauf_kosten, "kontingent_stand", messen)
    def lauf(a):
        cli_adapter._kind_merkmale(a)
        speichern(30, 101)
        return 4
    assert cli_adapter._mit_trace(lauf, args) == 4
    assert lesungen == [("openai", "openai/test")] * 2  # Kind-Merkmale lesen nicht erneut
    assert gesehen["kontingent_start"] == "test:weekly=25@100/300"
    assert gesehen["ergebnis"]["kontingent_ende"] == "test:weekly=30@101/300"
    assert cli_adapter._LETZTER_LAUF["kontingent_ende"] == gesehen["ergebnis"]["kontingent_ende"]
    def defekt(*a, **kw):
        raise RuntimeError("privat")
    monkeypatch.setattr(lauf_kosten, "kontingent_stand", defekt)
    assert cli_adapter._mit_trace(lambda a: 4, args) == 4
    assert "kontingent_ende" not in gesehen["ergebnis"]
    err = capsys.readouterr().err
    assert "Start fehlgeschlagen" in err and "Ende fehlgeschlagen" in err
    assert "privat" not in err
    monkeypatch.delenv("KS_SPUREN_AN")
    capsys.readouterr()
    assert cli_adapter._mit_trace(lambda a: 2, args) == 2
    cli_adapter._trace_felder(args)
    assert capsys.readouterr().err == ""  # keine Datei-Lesung ohne Spur


def test_bau_versuch_reist_vom_graphen_bis_zur_huelle(monkeypatch, tmp_path):
    import build
    import graph_prototype_w_graph2 as gp
    gesehen = _huelle(monkeypatch)
    import cockpit_orca_limits as limits
    monkeypatch.setattr(limits, "VERLAUF_PFAD", tmp_path / "fehlt.json")
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(gp, "_bau_start_stand", lambda *a: {})
    monkeypatch.setattr(gp, "plan_wurzel", lambda *a: tmp_path)
    monkeypatch.setattr(gp, "_wahl_bericht_pfad_frisch", lambda: str(tmp_path / "wahl.json"))
    monkeypatch.setattr(build, "_git_stand", lambda *a: {})
    monkeypatch.setattr(cli_adapter, "cmd_run", lambda a: 4)
    adapter_argv = []
    def warte(argv, *a, **kw):
        adapter_argv.append(argv)
        sys.stderr.write(BAU_LAUF_GESTARTET + "\n")
        assert cli_adapter.main(argv[2:]) == 4
        return 4, "", ""
    monkeypatch.setattr(build.adapter_puls, "warte_beobachtet", warte)
    def bau(args):
        # Modell-Wahl ist eine eigene Grenze; der Transport bleibt echt.
        args.cli, args.model = "pi", "openai/test"
        return build._cmd_build_inner(args, "Auftrag", tmp_path, None, None, None)
    monkeypatch.setattr(build, "cmd_build", bau)
    cmds = []
    class Erreicht(Exception):
        pass
    def starten(cmd, **kw):
        cmds.append(cmd)
        build.main(cmd[2:])
        raise Erreicht  # keine Nachbereitung am fremden Graph-/Dateizustand
    monkeypatch.setattr(gp, "subprocess", types.SimpleNamespace(run=starten))
    state = dict(welle_id="TEST-5533", set_id="TEST-5533", native="claude",
                 build_cli="pi", build_model="openai/test", build_task_file="task.md",
                 build_out_dir=str(tmp_path), versuche_inhalt=1, versuche_infra=2,
                 versuche_stale=3, versuche_kontingent=4, bau_laeufe=1, stufe=2,
                 bau_wechsel_ausschluss={"art": "konto", "cli": "pi", "model": "openai/test"})
    with pytest.raises(Erreicht):
        gp.build_node(state)
    for feld, wert in (("bau_versuch", "1"), ("bau_stufe", "2"), ("bau_wechsel", "konto")):
        assert gesehen[feld] == wert
        assert gesehen["langsmith_extra"]["metadata"][feld] == wert
        assert cmds[0][cmds[0].index("--" + feld.replace("_", "-")) + 1] == wert
        assert adapter_argv[0][adapter_argv[0].index("--" + feld.replace("_", "-")) + 1] == wert
    gesehen.clear()
    state.update(versuche_inhalt=0, versuche_infra=0, versuche_stale=0,
                 versuche_kontingent=0, bau_laeufe=0, stufe=0, bau_wechsel_ausschluss=None)
    with pytest.raises(Erreicht):
        gp.build_node(state)
    for feld in ("bau_versuch", "bau_stufe", "bau_wechsel"):
        assert feld not in gesehen
        assert "--" + feld.replace("_", "-") not in cmds[1]
        assert "--" + feld.replace("_", "-") not in adapter_argv[1]
    for cli_main, prefix in ((cli_adapter.main, ["run", "--cli", "pi", "--model", "openai/test",
                                              "--prompt-file", "task.md"]),
                             (build.main, ["--cli", "pi", "--model", "openai/test",
                                           "--task-file", "task.md", "--out-dir", str(tmp_path)])):
        for schalter, wert in (("--bau-versuch", "0"), ("--bau-weiterzug", "0"), ("--bau-stufe", "-1"),
                                ("--bau-wechsel", "falsch")):
            with pytest.raises(SystemExit) as exc:
                cli_main(prefix + [schalter, wert])
            assert exc.value.code == 2


def test_pruefer_wiederholung_erhoeht_bau_versuch_nicht(monkeypatch, tmp_path):
    # Verify RED: Eskalationsversuche sind keine Bau-Laeufe. Bestand:
    # test_bau_versuch_reist_vom_graphen_bis_zur_huelle treibt keine Eskalation.
    import graph_prototype_w_graph2 as gp
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(gp, "plan_wurzel", lambda *a: tmp_path)
    monkeypatch.setattr(gp, "_check_test_gate", lambda st: (True, ""))
    monkeypatch.setattr(gp.eskalation, "lade_policy", lambda: gp.eskalation.DEFAULT_POLICY)
    cmds = []
    def starten(cmd, **kw):
        cmds.append(cmd)
        return types.SimpleNamespace(returncode=0, stdout="", stderr=BAU_LAUF_GESTARTET + "\n")
    monkeypatch.setattr(gp, "subprocess", types.SimpleNamespace(run=starten))
    # Alter Checkpoint ohne bau_laeufe: der erste echte Bau beginnt bei 0.
    state = dict(welle_id="TEST-5533", set_id="TEST-5533", native="claude",
                 build_cli="pi", build_model="openai/test", build_task_file="task.md",
                 build_out_dir=str(tmp_path), eskalation_aktiv=True)
    state.update(gp.build_node(state))
    assert "--bau-versuch" not in cmds[0]
    state.update(letzte_quelle="pruefung", pruefen_returncode=1,
                 pruefen_report={"findings": [{"adapter_exit": 1}]})
    state.update(gp.eskalation_node(state))
    assert state["naechstes_ziel"] == "pruefen"
    state.update(letzte_quelle="test", test_returncode=-4048)
    state.update(gp.eskalation_node(state))
    assert state["naechstes_ziel"] == "testen"
    assert state["versuche_infra"] == 2  # bestehender Eskalationszaehler bleibt
    state.update(gp.build_node(state))
    assert cmds[1][cmds[1].index("--bau-versuch") + 1] == "1"
    assert state["bau_laeufe"] == 2
    # Auch gestartete Fehler- und Kontingent-Laeufe zaehlen.
    for code in (1, gp.eskalation.BAU_EX_KONTINGENT):
        monkeypatch.setattr(gp, "subprocess", types.SimpleNamespace(
            run=lambda *a, **k: types.SimpleNamespace(
                returncode=code, stdout="", stderr=BAU_LAUF_GESTARTET + "\n")))
        vorher = state["bau_laeufe"]
        state.update(gp.build_node(state))
        assert state["bau_laeufe"] == vorher + 1


def test_bau_ohne_modell_start_zaehlt_nicht_als_versuch(monkeypatch, tmp_path, capsys):
    # Bestand: test_pruefer_wiederholung_erhoeht_bau_versuch_nicht bildet
    # nur gestartete Laeufe nach; hier laeuft build.main samt echtem Vorlauf.
    import json
    import build
    import graph_prototype_w_graph2 as gp
    import model_registry
    from utils import atomic_write_text

    task = tmp_path / "task.md"
    atomic_write_text(task, "Test-Auftrag", caller_hint="test-5533")
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)
    monkeypatch.setattr(model_registry, "pruefe_modellname", lambda *a: (True, ""))
    def kaputte_karte():
        raise OSError("Test-Karte unlesbar")
    monkeypatch.setattr(build, "_bau_karte", kaputte_karte)
    monkeypatch.setattr(build, "_git_stand", lambda *a: {})
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(gp, "_bau_start_stand", lambda *a: {})
    monkeypatch.setattr(gp, "plan_wurzel", lambda *a: tmp_path)
    cmds = []
    def starten(cmd, **kw):
        cmds.append(list(cmd))
        capsys.readouterr()
        rc = build.main(cmd[2:])
        ausgabe = capsys.readouterr()
        return types.SimpleNamespace(returncode=rc, stdout=ausgabe.out, stderr=ausgabe.err)
    monkeypatch.setattr(gp, "subprocess", types.SimpleNamespace(run=starten))
    state = dict(welle_id="TEST-5533", set_id="TEST-5533", native="claude",
                 build_cli="opencode", build_model="test", build_task_file=str(task),
                 build_out_dir=str(tmp_path), e1_bau_ausgabe_scharf=True)
    abbruch = gp.build_node(state)
    assert abbruch["build_returncode"] == build.EX_RUN_ERROR
    assert "Bau-Freigabe nicht lesbar" in abbruch["bau_bericht"]
    assert "bau_laeufe" not in abbruch
    state.update(abbruch)

    monkeypatch.setattr(build, "_bau_karte", lambda: {
        ("opencode", "test"): {"freigabe": frozenset({"bau"})}})
    # Modell-/OS-Grenze ersetzt, run_adapter samt Start-Rueckmeldung bleibt echt.
    monkeypatch.setattr(build, "_bau_job", lambda: None)
    monkeypatch.setattr(build, "_bau_aufraeumen", lambda *a: None)
    starts = []
    def prozess(*a, **kw):
        starts.append(a)
        return types.SimpleNamespace(pid=123)
    monkeypatch.setattr(build.lastsicht, "starte", prozess)
    quittung = build.BUILD_BEGIN + json.dumps({"files": [{"path": "test.txt"}]}) + build.BUILD_END
    envelope = json.dumps({"raw_output": quittung, "meta": {"returncode": 0}})
    def warte(argv, *a, **kw):
        kw["popen_fn"](argv)
        return 0, envelope, ""
    monkeypatch.setattr(build.adapter_puls, "warte_beobachtet", warte)
    gebaut = gp.build_node(state)
    assert gebaut["build_returncode"] == 0
    assert gebaut["bau_laeufe"] == 1
    assert len(starts) == 1
    assert cmds[0] == cmds[1]  # erster Bau bleibt byte-gleich trotz Vorlauf-Abbruch
    assert "--bau-versuch" not in cmds[1]
    stderr = gebaut["bau_bericht"].split("\n", 1)[1]
    assert stderr.splitlines().count(BAU_LAUF_GESTARTET) == 1
    assert gp.e1_fehlergrund("", BAU_LAUF_GESTARTET + "\n") == []
    assert gp.e1_fehlergrund("", "FEHLER: Test\n" + BAU_LAUF_GESTARTET + "\n") == ["FEHLER: Test"]
    state.update(gebaut)
    assert gp.build_node(state)["bau_laeufe"] == 2
    assert cmds[2][cmds[2].index("--bau-versuch") + 1] == "1"

    # Ganze Zeilen zaehlen; Zusatztext darf keinen Phantom-Lauf erzeugen.
    def mehrfach(cmd, **kw):
        return types.SimpleNamespace(returncode=1, stdout="", stderr=(
            BAU_LAUF_GESTARTET + "\n" + BAU_LAUF_GESTARTET + "\r\n"
            + "Zusatz " + BAU_LAUF_GESTARTET + "\n"))
    monkeypatch.setattr(gp, "subprocess", types.SimpleNamespace(run=mehrfach))
    assert gp.build_node(state)["bau_laeufe"] == 3

    # Misslingt Popen selbst, darf run_adapter keine Startzeile ausgeben.
    def startfehler(*a, **kw):
        raise OSError("Test-Startfehler")
    monkeypatch.setattr(build.lastsicht, "starte", startfehler)
    capsys.readouterr()
    assert build.run_adapter("opencode", "test", str(task), 0)["adapter_exit"] == 1
    assert BAU_LAUF_GESTARTET not in capsys.readouterr().err.splitlines()


def test_weiterziehen_in_build_traegt_eigenes_merkmal(monkeypatch, tmp_path):
    # Verify RED: zweiter/dritter Zug sehen an der Spur wie der erste aus.
    # Bestand: test_a_zwei_leere_konten_dann_erfolg_ein_aufruf_drei_laeufe
    # prueft Wechsel/Exits, aber keine durch die Huelle transportierten Merkmale.
    import build
    import cockpit_orca_limits as limits
    gesehen = _huelle(monkeypatch)
    monkeypatch.setattr(limits, "VERLAUF_PFAD", tmp_path / "fehlt.json")
    monkeypatch.setattr(build, "_git_stand", lambda *a: {})
    paare = iter([("pi", "openai/test"), ("claude", "test"), ("opencode", "test")])
    monkeypatch.setattr(build, "_waehle_bau_modell", lambda **kw: next(paare))
    monkeypatch.setattr(build, "_bau_vorlauf", lambda a: (None, "Auftrag", tmp_path))
    merkmale, argv_liste = [], []
    def warte(argv, *a, **kw):
        argv_liste.append(list(argv))
        sys.stderr.write(BAU_LAUF_GESTARTET + "\n")
        cli_adapter.main(argv[2:])
        merkmale.append(dict(gesehen["langsmith_extra"]["metadata"]))
        return 4, "", ""
    monkeypatch.setattr(build.adapter_puls, "warte_beobachtet", warte)
    monkeypatch.setattr(cli_adapter, "cmd_run", lambda a: 0)
    inner = build._cmd_build_inner
    def lauf(args, *a, kontext, **kw):
        assert inner(args, *a, kontext=kontext, **kw) == build.EX_RUN_ERROR
        kontext["konto"] = args.cli
        return build.EX_KONTINGENT if len(merkmale) < 3 else 0
    monkeypatch.setattr(build, "_cmd_build_inner", lauf)
    args = Namespace(modellwahl="bauer", cli=None, model=None, timeout=0, effort=None,
                     bau_versuch=2, bau_stufe=1, bau_wechsel="modell")
    vorher = vars(args).copy()
    assert build._weiterzieh_zuege(args, None, None, set(), set(), build._Vorgaenger()) == 0
    assert "bau_weiterzug" not in merkmale[0]
    assert "--bau-weiterzug" not in argv_liste[0]
    assert merkmale[0]["bau_wechsel"] == "modell"
    for nr in (1, 2):
        assert merkmale[nr].get("bau_weiterzug") == str(nr)
        assert merkmale[nr]["bau_wechsel"] == "konto"
        assert merkmale[nr]["bau_versuch"] == "2"
        assert merkmale[nr]["bau_stufe"] == "1"
        assert argv_liste[nr][argv_liste[nr].index("--bau-weiterzug") + 1] == str(nr)
    assert vars(args) == vorher


@pytest.mark.parametrize("fehler", [OSError, ValueError])
@pytest.mark.parametrize("stelle", ["write", "flush"])
def test_startzeile_scheitert_ohne_verwaisten_prozess(monkeypatch, fehler, stelle):
    # Bestand: test_bau_ohne_modell_start_zaehlt_nicht_als_versuch prueft
    # Popen-Fehler, nicht den Ausgabefehler NACH erfolgreichem OS-Start.
    # OS-/Stream-Grenzen sind Attrappen; run_adapter und Startfolge bleiben echt.
    import build
    ereignisse = []
    proc = types.SimpleNamespace(pid=123)
    job = types.SimpleNamespace(zuweisen=lambda pid: ereignisse.append("job"))
    monkeypatch.setattr(build, "_bau_job", lambda: job)
    if build.os.name == "nt":
        import psutil
        monkeypatch.setattr(psutil, "Process", lambda pid: types.SimpleNamespace(
            resume=lambda: ereignisse.append("resume")))
    def starten(*a, **kw):
        ereignisse.append("start")
        return proc
    monkeypatch.setattr(build.lastsicht, "starte", starten)
    aufgeraeumt = []
    monkeypatch.setattr(build, "_bau_aufraeumen", lambda p, j: aufgeraeumt.append((p, j)))
    class Stderr:
        def write(self, text):
            ereignisse.append("write")
            if stelle == "write":
                raise fehler("Test: stderr nicht beschreibbar")
        def flush(self):
            ereignisse.append("flush")
            if stelle == "flush":
                raise fehler("Test: stderr geschlossen")
    monkeypatch.setattr(sys, "stderr", Stderr())
    def warten(argv, *a, **kw):
        assert kw["popen_fn"](argv) is proc
        ereignisse.append("warten")
        return 0, '{"raw_output":"ok","meta":{"returncode":0}}', ""
    monkeypatch.setattr(build.adapter_puls, "warte_beobachtet", warten)
    assert build.run_adapter("pi", "openai/test", "task.md", 0)["adapter_exit"] == 0
    assert aufgeraeumt == [(proc, job if build.os.name == "nt" else None)]
    erwartet = ["start"] + (["job", "resume"] if build.os.name == "nt" else [])
    erwartet += ["write"] + (["flush"] if stelle == "flush" else []) + ["warten"]
    assert ereignisse == erwartet


def test_agy_fremdmodell_bekommt_keinen_gemini_stand(monkeypatch, tmp_path):
    # Bestand: test_kontingent_stand_nur_eigener_anbieter trennt Anbieter,
    # nicht Modelle desselben Kontos. Echte Start-/Endmessung in der Huelle.
    import cockpit_orca_limits as limits
    pfad = tmp_path / "verlauf.json"
    atomic_write_json(pfad, {"version": 1, "series": {
        "local|antigravity|test|gemini-weekly": {"points": [[100, 25, 300]]}}})
    monkeypatch.setattr(limits, "VERLAUF_PFAD", pfad)
    gesehen = _huelle(monkeypatch)
    for modell, gemini in (("agy/claude-sonnet-4-6", False), ("agy/gemini-3-pro", True)):
        gesehen.clear()
        assert cli_adapter._mit_trace(lambda a: 4, Namespace(cli="agy", model=modell)) == 4
        assert gesehen["konto"] == "agy"
        assert gesehen["kostenart"] == "abo"
        if gemini:
            assert gesehen["kontingent_start"] == "test:gemini-weekly=25@100/300"
            assert gesehen["ergebnis"]["kontingent_ende"] == "test:gemini-weekly=25@100/300"
        else:
            assert "kontingent_start" not in gesehen
            assert "kontingent_start" not in gesehen["langsmith_extra"]["metadata"]
            assert "kontingent_ende" not in gesehen["ergebnis"]


def test_sammel_dienst_bildet_alle_neuen_merkmale_ab():
    import yaml
    config = yaml.safe_load((Path(__file__).resolve().parents[1] /
                             "config/otel_collector.yaml").read_text(encoding="utf-8"))
    actions = config["processors"]["attributes/langfuse_ks"]["actions"]
    for name in ("konto", "wahl_grund", "kostenart", "kontingent_start", "bau_versuch", "bau_stufe", "bau_wechsel", "bau_weiterzug"):
        assert name in cli_adapter.TRACE_METADATA_FELDER
        assert {"key": "langfuse.trace.metadata." + name,
                "from_attribute": "langsmith.metadata." + name, "action": "upsert"} in actions
    assert "kontingent_ende" in cli_adapter.TRACE_ERGEBNIS_OPTIONAL
