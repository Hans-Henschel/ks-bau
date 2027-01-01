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
@pytest.mark.parametrize("lage", ["frei", "leer", "vorflug", "doppelstart"])
def test_start_ohne_angabe_zieht_bauer_mit_grund(tmp_path, monkeypatch, capsys, bereich, lage):
    argv = _ohne_schalter(_ohne_schalter(_basis_args(tmp_path), "--build-cli"), "--build-model") + bereich
    if bereich and bereich[1] == "plan":
        auftrag = tmp_path / "plan_auftrag.md"
        auftrag.write_text("Schreibe den Plan.", encoding="utf-8")
        argv = _ohne_schalter(argv, "--plan-modell") + ["--plan-auftrag", str(auftrag)]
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
    if lage == "vorflug":
        argv += ["--build-task-file", str(tmp_path / "fehlt.md")]
    if lage == "doppelstart":
        monkeypatch.setattr(gs, "_lebender_lauf", lambda *a: (
            {"run_id": "vorlauf", "pid": 123}, "confirmed_same"))
    rc, rec = _run(monkeypatch, argv)
    ausgabe = capsys.readouterr()
    if lage in {"vorflug", "doppelstart"}:
        assert rc == 2 and not rec.calls and zuege == []
    elif lage == "leer":
        assert rc == 2 and not rec.calls and len(zuege) == 1
        assert "kein_modell_frei" in ausgabe.err and "morgen 12:00" in ausgabe.err
    else:
        assert rc == 0 and len(zuege) == 1
        cmd = rec.call_for("graph")
        assert (_wert(cmd, "--build-cli"), _wert(cmd, "--build-model")) == ("pi", "probe")
        assert _wert(cmd, "--wahl-grund") == grund and grund in ausgabe.out
        quittung = gs._lade_quittung("ticket-42", "ticket-42", None)
        assert _wert(quittung["start_angaben"], "--wahl-grund") == grund


@pytest.mark.parametrize("station,herkunft", [("test", None), ("pruefung", "autor"), ("pruefung", None), ("landung", None), ("gegencheck", None)])
def test_teil_ohne_bau_zieht_kein_modell(tmp_path, monkeypatch, capsys, station, herkunft):
    argv = _ohne_schalter(_ohne_schalter(_basis_args(tmp_path), "--build-cli"), "--build-model")
    argv += ["--von", station, "--bis", station]
    if herkunft is not None:
        argv += ["--build-model", herkunft]
    monkeypatch.setattr(build, "_waehle_bau_modell",
                        lambda **kw: pytest.fail("Teil ohne Bau darf nicht ziehen"))
    rc, rec = _run(monkeypatch, argv)
    if station == "pruefung" and herkunft is None:
        assert rc == 2 and not rec.calls
        assert "--build-model" in capsys.readouterr().err
    else:
        assert rc == 0
        cmd = rec.call_for("graph")
        assert "--wahl-grund" not in cmd
        assert "--build-cli" not in cmd
        if herkunft is None:
            assert "--build-model" not in cmd
        else:
            assert _wert(cmd, "--build-model") == herkunft
