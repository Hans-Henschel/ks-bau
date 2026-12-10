"""SYS-GRAPH-STUFE1 E1 — Tests fuer Stations-Profil + Erst-Modellwahl am Tor.

Prueft die zwei neuen Funktionen in graph_prototype_w_graph2 (lade_stations_profil, erstwahl):
- abschaltbar (fehlt / aktiv=false -> None -> heutiges Verhalten),
- fail-closed bei kaputtem JSON,
- Erst-Wahl == rang-bestes rufbares Modell der Rolle (kandidaten[0], leerer Familien-Ausschluss),
- Pruefer bewusst NICHT erstwahl (Paar-Logik bleibt gegencheck),
- fail-open, wenn die Wertung nicht abrufbar ist.
"""
import json
import os
import sys

import pytest

_SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import eskalation  # noqa: E402
import graph_prototype_w_graph2 as g  # noqa: E402


def _schreib(tmp_path, data):
    p = tmp_path / "stations_profil.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return str(p)


def test_lade_fehlt_datei_none(tmp_path):
    assert g.lade_stations_profil(str(tmp_path / "gibtsnicht.json")) is None


def test_lade_aktiv_false_none(tmp_path):
    pfad = _schreib(tmp_path, {"aktiv": False, "stationen": {"bauer": {"erstwahl": True}}})
    assert g.lade_stations_profil(pfad) is None


def test_lade_kaputtes_json_failclosed(tmp_path):
    p = tmp_path / "stations_profil.json"
    p.write_text("{kaputt", encoding="utf-8")
    with pytest.raises(ValueError):
        g.lade_stations_profil(str(p))


def test_lade_kein_objekt_failclosed(tmp_path):
    pfad = _schreib(tmp_path, ["kein", "objekt"])
    with pytest.raises(ValueError):
        g.lade_stations_profil(pfad)


def test_lade_stationen_keine_dict_failclosed(tmp_path):
    pfad = _schreib(tmp_path, {"aktiv": True, "stationen": ["keine", "map"]})
    with pytest.raises(ValueError):
        g.lade_stations_profil(pfad)


def test_lade_station_eintrag_kein_dict_failclosed(tmp_path):
    pfad = _schreib(tmp_path, {"aktiv": True, "stationen": {"bauer": "kein-dict"}})
    with pytest.raises(ValueError):
        g.lade_stations_profil(pfad)


def test_lade_aktiv_true_dict(tmp_path):
    pfad = _schreib(tmp_path, {"aktiv": True, "stationen": {"bauer": {"erstwahl": True}}})
    prof = g.lade_stations_profil(pfad)
    assert isinstance(prof, dict) and prof.get("aktiv") is True


def test_erstwahl_profil_none_gibt_none():
    assert g.erstwahl("bauer", None) is None


def test_erstwahl_station_nicht_erstwahl_none():
    prof = {"aktiv": True, "stationen": {"pruefer": {"erstwahl": False}}}
    assert g.erstwahl("pruefer", prof) is None


def test_erstwahl_bauer_ist_rangbestes_rufbares_modell():
    prof = {"aktiv": True, "stationen": {"bauer": {"erstwahl": True}}}
    wahl = g.erstwahl("bauer", prof)
    kand = eskalation.kandidaten("bauer")  # leerer Familien-Ausschluss (Default)
    assert kand, "Testvoraussetzung: die Wertung liefert mindestens einen bauer-Kandidaten"
    assert wahl == (kand[0]["cli"], kand[0]["model"])


def test_erstwahl_fail_open_bei_kaputter_wertung(monkeypatch):
    prof = {"aktiv": True, "stationen": {"bauer": {"erstwahl": True}}}

    def _boom(*a, **k):
        raise RuntimeError("Wertung kaputt")

    monkeypatch.setattr(eskalation, "kandidaten", _boom)
    assert g.erstwahl("bauer", prof) is None  # fail-open -> durchgereichtes Modell


def test_committed_profil_ist_abschaltbar_default():
    """Das eingecheckte config/stations_profil.json darf NICHT still jeden Lauf umschalten:
    Default = aktiv:false (opt-in). Reissleine E1."""
    prof = g.lade_stations_profil()  # der echte, committete Pfad
    assert prof is None, "committed stations_profil.json soll aktiv:false sein (opt-in)"
