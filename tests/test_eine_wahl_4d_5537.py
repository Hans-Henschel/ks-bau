"""4d: echte Starter-Vorfluege, Wahl/Prozess nur an ihren Systemgrenzen.

V5: statt zusaetzlicher CPU-Last laufen die unabhaengigen Nachbardateien
parallel (maximal vier); kein Modell, Netz oder echter Graph-Start.
"""
import pytest

import build
import graph_starter as gs
from test_graph_starter import (
    _basis_args, _ohne_schalter, _run, _wert,
    _zugangsliste_isoliert as _zugangsliste_isoliert,
    _steuer_ordner_mit_testpapieren as _steuer_ordner_mit_testpapieren,
    _lauf_dir_isoliert as _lauf_dir_isoliert,
    _ticket_kennung_fest as _ticket_kennung_fest,
)

# Re-exportierte autouse-Fixtures: pytest nutzt diese Namen bei der Sammlung.
__all__ = ["_zugangsliste_isoliert", "_steuer_ordner_mit_testpapieren",
           "_lauf_dir_isoliert", "_ticket_kennung_fest"]


@pytest.mark.parametrize("bereich", [[], ["--von", "bau", "--bis", "bau"], ["--von", "plan", "--bis", "plan"]])
@pytest.mark.parametrize("lage", ["frei", "leer", "vorflug", "doppelstart", "plan_modell", "lauf_ordner", "quittung", "interpreter", "startfehler", "erbe_cli", "erbe_modell", "fortsetzen_halbpaar", "fortsetzen_ohne_faden", "fortsetzen_faden_halb", "fortsetzen_plan_modell", "antwort_halt", "kern_form", "regel_form", "beispiel_form", "state_ordner"])
def test_start_ohne_angabe_zieht_bauer_mit_grund(tmp_path, monkeypatch, capsys, bereich, lage):
    argv = _ohne_schalter(_ohne_schalter(_basis_args(tmp_path), "--build-cli"), "--build-model") + bereich
    if bereich and bereich[1] == "plan":
        auftrag = tmp_path / "plan_auftrag.md"
        auftrag.write_text("Schreibe den Plan.", encoding="utf-8")
        argv = _ohne_schalter(argv, "--plan-modell") + ["--plan-auftrag", str(auftrag)]
    if lage == "plan_modell":
        auftrag = tmp_path / "plan_auftrag.md"
        auftrag.write_text("Schreibe den Plan.", encoding="utf-8")
        if "--plan-auftrag" in argv:
            argv = _ohne_schalter(argv, "--plan-auftrag")
        if "--plan-modell" in argv:
            argv = _ohne_schalter(argv, "--plan-modell")
        argv += ["--plan-auftrag", str(auftrag), "--plan-modell", "probe"]
    if lage.startswith(("erbe_", "fortsetzen_")):
        gespeichert = (["--build-cli", "pi"] if lage != "erbe_modell"
                       else ["--build-model", "probe"])
        monkeypatch.setattr(gs, "_lade_quittung", lambda *a: {
            "run_id": "quelle", "start_angaben": gespeichert})
        if lage.startswith("fortsetzen_"):
            for flag in ("--von", "--bis"):
                if flag in argv:
                    argv = _ohne_schalter(argv, flag)
            argv += ["--fortsetzen", "go"]
            if lage == "fortsetzen_plan_modell":
                auftrag = tmp_path / "plan_fortsetzen.md"
                auftrag.write_text("Plan-Auftrag", encoding="utf-8")
                if "--plan-modell" in argv:
                    argv = _ohne_schalter(argv, "--plan-modell")
                if "--plan-auftrag" in argv:
                    argv = _ohne_schalter(argv, "--plan-auftrag")
                argv += ["--plan-auftrag", str(auftrag), "--plan-modell",
                         "opencode-go/deepseek-v4.1-flash"]
            monkeypatch.setattr(gs, "_teil_aus_faden", lambda *a: None)
            monkeypatch.setattr(gs._gp(), "faden_steuere_stand", lambda *a: {
                "fehler": "Lesefehler" if lage == "fortsetzen_ohne_faden" else None,
                "vorhanden": lage != "fortsetzen_ohne_faden", "werte": {
                    "build_cli": "opencode", "build_model": (
                        None if lage == "fortsetzen_faden_halb" else "opencode-go/deepseek-v4.1-flash"),
                    "wahl_grund": "Fadengrund"}})
        elif not bereich:
            argv += ["--von", "bau"]
    zuege = []
    grund = "Wahl bauer: pi/probe · Konto probe · Denkstufe Vorgabe · weil bau, Platz 1 von 1, 0 übersprungen (keine)"

    def wahl(*, wahl_info):
        zuege.append(True)
        if lage == "leer":
            wahl_info["kontingent_bis"] = "morgen 12:00"
            return None
        wahl_info["wahl_grund"] = grund
        return "pi", "probe"

    monkeypatch.setattr(build, "_waehle_bau_modell", wahl)
    if lage == "antwort_halt":
        import types
        gp = gs._gp()
        snapshot = types.SimpleNamespace(
            values={"steuer_profil_halt_vor": ["build_node"]},
            next=("build_node",), tasks=())
        compiled = types.SimpleNamespace(checkpointer=True, get_state=lambda c: snapshot)
        grund_halt = gp._wartender_halt_grund(
            compiled, {"configurable": {"thread_id": "ticket-42"}})
        assert grund_halt
        monkeypatch.setattr(gp, "faden_steuere_stand", lambda *a: {
            "fehler": None, "vorhanden": True, "werte": snapshot.values,
            "wartender_halt_grund": grund_halt})
    if lage in {"kern_form", "regel_form"}:
        argv += ["--kern-budget-go" if lage == "kern_form" else "--regel-go", "ja"]
    if lage == "beispiel_form":
        argv += ["--beispiel-test", "tests/test_probe.py"]
    if lage == "state_ordner":
        block = tmp_path / "kein_state_ordner"
        block.write_text("belegt", encoding="utf-8")
        argv += ["--state-out", str(block / "state.json")]
    if lage == "vorflug":
        argv += ["--build-task-file", str(tmp_path / "fehlt.md")]
    if lage == "doppelstart":
        monkeypatch.setattr(gs, "_lebender_lauf", lambda *a: (
            {"run_id": "vorlauf", "pid": 123}, "confirmed_same"))
    if lage == "lauf_ordner":
        block = tmp_path / "kein_ordner"
        block.write_text("belegt", encoding="utf-8")
        monkeypatch.setattr(gs, "_LAUF_DIR", str(block))
    if lage == "quittung":
        original = gs._lauf_dateiname
        monkeypatch.setattr(gs, "_lauf_dateiname", lambda w, l, e:
                            str(tmp_path) if e == "json" else original(w, l, e))
    if lage == "interpreter":
        argv += ["--python", str(tmp_path / "python_fehlt")]
    if lage == "startfehler":
        def startfehler(*a):
            raise gs.StartFehler("Prozessstart fehlgeschlagen", aufraeumen=True)
    rc, rec = _run(monkeypatch, argv, recorder=startfehler if lage == "startfehler" else None)
    ausgabe = capsys.readouterr()
    if lage == "plan_modell":
        assert rc == 2 and not rec.calls and zuege == []
        assert "erst nach der Wahl" in ausgabe.err
        assert "--plan-modell weglassen" in ausgabe.err
        assert "widerspricht" not in ausgabe.err
        assert "ausstehende Bau-Wahl" not in ausgabe.err
    elif lage in {"fortsetzen_halbpaar", "fortsetzen_plan_modell"}:
        assert rc == 0 and not zuege
        cmd = rec.call_for("graph")
        assert (_wert(cmd, "--build-cli"), _wert(cmd, "--build-model")) == ("opencode", "opencode-go/deepseek-v4.1-flash")
        assert _wert(cmd, "--wahl-grund") == "Fadengrund"
        assert "einmalige Bau-Wahl" not in ausgabe.out
    elif lage in {"fortsetzen_ohne_faden", "fortsetzen_faden_halb"}:
        assert rc == 2 and not rec.calls and not zuege
        assert "Faden" in ausgabe.err and "keine neue Wahl" in ausgabe.err
    elif lage == "antwort_halt":
        assert rc == 2 and not rec.calls and not zuege
        assert grund_halt in ausgabe.err
    elif lage in {"vorflug", "doppelstart", "lauf_ordner", "quittung", "interpreter", "kern_form", "regel_form", "beispiel_form", "state_ordner"}:
        assert rc == 2 and not rec.calls and zuege == []
    elif lage == "startfehler":
        assert rc == 2 and len(zuege) == 1
    elif lage == "leer":
        assert rc == 2 and not rec.calls and len(zuege) == 1
        assert "kein_modell_frei" in ausgabe.err and "morgen 12:00" in ausgabe.err
    else:
        assert rc == 0 and len(zuege) == 1
        cmd = rec.call_for("graph")
        assert (_wert(cmd, "--build-cli"), _wert(cmd, "--build-model")) == ("pi", "probe")
        assert _wert(cmd, "--wahl-grund") == grund and grund in ausgabe.out
        if lage.startswith("erbe_") or lage == "fortsetzen_halbpaar":
            assert "quelle" in ausgabe.out and "unvollstaendig" in ausgabe.out
        else:
            quittung = gs._lade_quittung("ticket-42", "ticket-42", None)
            assert quittung["wahl_grund"] == grund
            assert "--wahl-grund" not in quittung["start_angaben"]


@pytest.mark.parametrize("station,herkunft", [("fortsetzen", None), ("fortsetzen", "aufrufer"), ("test_plan", None), ("test", None), ("pruefung", "autor"), ("pruefung", "gespeichert"), ("pruefung", "anderer"), ("pruefung", None), ("landung", None), ("gegencheck", None), ("gegencheck", "halbes_paar")])
def test_teil_ohne_bau_zieht_kein_modell(tmp_path, monkeypatch, capsys, station, herkunft):
    argv = _ohne_schalter(_ohne_schalter(_basis_args(tmp_path), "--build-cli"), "--build-model")
    if station == "fortsetzen":
        argv = _ohne_schalter(argv, "--plan-modell")
        argv += ["--fortsetzen", "go"]
        monkeypatch.setattr(gs, "_teil_aus_faden", lambda *a: {
            "laeuft": ["test"], "von": "test", "bis": "test"})
        monkeypatch.setattr(gs._gp(), "faden_steuere_stand", lambda *a: {
            "fehler": None, "vorhanden": True, "werte": {}})
        if herkunft == "aufrufer":
            argv += ["--build-cli", "pi"]
    elif station == "test_plan":
        auftrag = tmp_path / "plan.md"
        auftrag.write_text("Plan-Auftrag", encoding="utf-8")
        argv += ["--von", "test", "--bis", "test", "--plan-auftrag", str(auftrag)]
    else:
        argv += (["--bis", station] if herkunft == "halbes_paar" else
                 ["--von", station, "--bis", station])
    if herkunft == "halbes_paar":
        monkeypatch.setattr(gs, "_lade_quittung", lambda *a: {
            "run_id": "quelle", "start_angaben": [
                "--build-cli", "pi", "--wahl-grund", "alter Grund"]})
    if herkunft in {"gespeichert", "anderer"}:
        monkeypatch.setattr(gs, "_lade_quittung", lambda *a: {
            "run_id": "quelle", "start_angaben": [
                "--build-cli", "pi", "--build-model", "gespeichert",
                "--wahl-grund", "Grund zum gespeicherten Modell"]})
    if herkunft is not None and herkunft not in {"halbes_paar", "aufrufer"}:
        argv += ["--build-model", herkunft]
    monkeypatch.setattr(build, "_waehle_bau_modell",
                        lambda **kw: pytest.fail("Teil ohne Bau darf nicht ziehen"))
    rc, rec = _run(monkeypatch, argv)
    if station == "test_plan":
        assert rc == 2 and not rec.calls
        fehler = capsys.readouterr().err
        assert "erst nach der Wahl" not in fehler
        assert "Plan-Schreib-Knoten" in fehler
    elif station == "pruefung" and herkunft is None:
        assert rc == 2 and not rec.calls
        assert "--build-model" in capsys.readouterr().err
    else:
        assert rc == 0
        cmd = rec.call_for("graph")
        assert "--wahl-grund" not in cmd
        if herkunft in {"gespeichert", "halbes_paar"}:
            assert _wert(cmd, "--build-cli") == "pi"
        else:
            assert "--build-cli" not in cmd
        if herkunft is None or herkunft in {"halbes_paar", "aufrufer"}:
            assert "--build-model" not in cmd
        else:
            assert _wert(cmd, "--build-model") == herkunft
        ausgabe = capsys.readouterr().out
        assert "einmalige Bau-Wahl" not in ausgabe
        if station == "fortsetzen":
            assert "Fortsetzen mit Bau-Paar" not in ausgabe
            assert "wird nicht angewendet" not in ausgabe
