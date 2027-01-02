# -*- coding: utf-8 -*-
"""Fehlerfaelle der Welt-Vorlage in tests/_im_prozess.py (SYS-PCLAST-01 W5, Ueberarbeitungsrunde 1).

Eigene Datei, weil die 21 umgebauten Test-Dateien ihre Testnamen behalten muessen und die
Vorlage-Mechanik (`Schritt`, `_geteilt_bauen`) keiner von ihnen allein gehoert. Reine
Dateisystem-Tests: kein Git-Prozess, kein Kindprozess.
"""
import pickle

import pytest

import _im_prozess
from _im_prozess import Schritt, _geteilt_bauen, _marke_lesen


# --- Einwand 1: "unberuehrt" heisst Namen UND Inhalt ---------------------------------

def _welt_bauen(wurzel, fabrik):
    (wurzel / "g").mkdir(parents=True)
    (wurzel / "g" / "a.txt").write_text("eins", encoding="utf-8")
    (wurzel / "aus").mkdir()
    return wurzel


def _schritt(ctx):
    (ctx / "aus" / "neu.txt").write_text("delta", encoding="utf-8")


def test_delta_nicht_gelegt_wenn_git_datei_gleichen_namens_anderen_inhalt_hat(tmp_path_factory, tmp_path):
    schritt = Schritt("pruef_inhalt", _welt_bauen, _schritt, ["g"])
    ziel = tmp_path / "ziel"
    _welt_bauen(ziel, None)
    (ziel / "g" / "a.txt").write_text("zwei!", encoding="utf-8")     # gleicher Name, anderer Inhalt
    assert schritt.anwenden(tmp_path_factory, ziel) is False
    assert not (ziel / "aus" / "neu.txt").exists()


def test_delta_gelegt_wenn_git_welt_unberuehrt(tmp_path_factory, tmp_path):
    schritt = Schritt("pruef_unberuehrt", _welt_bauen, _schritt, ["g"])
    ziel = tmp_path / "ziel"
    _welt_bauen(ziel, None)
    assert schritt.anwenden(tmp_path_factory, ziel) is True
    assert (ziel / "aus" / "neu.txt").read_text(encoding="utf-8") == "delta"


# --- Einwand 2: Fertig-Marke atomar, beim Lesen geprueft ----------------------------

def _zaehlender_bau():
    aufrufe = []

    def bauen(wurzel):
        aufrufe.append(wurzel)
        (wurzel / "x").write_text("x", encoding="utf-8")
        return {"n": len(aufrufe)}
    return bauen, aufrufe


def test_vollstaendige_marke_wird_geladen_ohne_neubau(tmp_path):
    bauen, aufrufe = _zaehlender_bau()
    _geteilt_bauen(tmp_path, "v", bauen)
    _, wert = _geteilt_bauen(tmp_path, "v", bauen)
    assert len(aufrufe) == 1 and wert == {"n": 1}


@pytest.mark.parametrize("kaputt", [
    lambda roh: roh[: len(roh) // 2],          # Worker brach mitten im Schreiben ab
    lambda roh: b"",                            # leere Marke
    lambda roh: b"kein pickle",                 # Muell
    lambda roh: pickle.dumps({"wert": 1}),      # parsebar, aber ohne Kennung (alte/fremde Form)
    lambda roh: pickle.dumps([1, 2]),           # parsebar, falscher Typ
], ids=["halb", "leer", "muell", "ohne-kennung", "falscher-typ"])
def test_kaputte_marke_fuehrt_zum_neubau(tmp_path, kaputt):
    bauen, aufrufe = _zaehlender_bau()
    _geteilt_bauen(tmp_path, "v", bauen)
    marke = tmp_path / "v.fertig"
    marke.write_bytes(kaputt(marke.read_bytes()))
    wurzel, wert = _geteilt_bauen(tmp_path, "v", bauen)
    assert len(aufrufe) == 2 and wert == {"n": 2}
    assert _marke_lesen(marke, "v") == (True, {"n": 2})          # neu und vollstaendig
    assert (wurzel / "x").exists()


def test_marke_einer_anderen_vorlage_wird_nicht_geladen(tmp_path):
    bauen, _ = _zaehlender_bau()
    _geteilt_bauen(tmp_path, "a", bauen)
    assert _marke_lesen(tmp_path / "a.fertig", "b") == (False, None)


def test_abbruch_beim_schreiben_laesst_keine_halbe_marke(tmp_path, monkeypatch):
    """Bricht der Worker im Marken-Schreiben ab (hier: `os.replace` wirft), existiert die Marke
    nicht - der naechste Worker baut neu, statt eine halbe zu laden."""
    bauen, aufrufe = _zaehlender_bau()

    def abbruch(*a, **kw):
        raise OSError("Abbruch")
    with monkeypatch.context() as mp:
        mp.setattr(_im_prozess.os, "replace", abbruch)
        with pytest.raises(OSError):
            _geteilt_bauen(tmp_path, "v", bauen)
    assert not (tmp_path / "v.fertig").exists()
    _, wert = _geteilt_bauen(tmp_path, "v", bauen)
    assert len(aufrufe) == 2 and wert == {"n": 2}


# --- Runde 2: Neubau auch ueber schreibgeschuetzten Resten (git-Objekte) --------------

def _schreibgeschuetzt(pfad):
    import os
    import stat
    os.chmod(pfad, stat.S_IREAD)


def test_baum_entfernen_loescht_schreibgeschuetzte_dateien(tmp_path):
    wurzel = tmp_path / "w"
    (wurzel / "objects" / "ab").mkdir(parents=True)
    datei = wurzel / "objects" / "ab" / "cdef"
    datei.write_text("x", encoding="utf-8")
    _schreibgeschuetzt(datei)
    _im_prozess.baum_entfernen(wurzel)
    assert not wurzel.exists()
    _im_prozess.baum_entfernen(wurzel)         # fehlender Pfad ist kein Fehler


def test_neubau_ueber_unfertiger_wurzel_mit_schreibgeschuetzten_dateien(tmp_path):
    """Abgestuerzter Worker: Wurzel mit schreibgeschuetzten Dateien, keine Marke -> Neubau."""
    bauen, aufrufe = _zaehlender_bau()
    wurzel = tmp_path / "v"
    (wurzel / ".git" / "objects").mkdir(parents=True)
    rest = wurzel / ".git" / "objects" / "pack"
    rest.write_text("alt", encoding="utf-8")
    _schreibgeschuetzt(rest)
    _, wert = _geteilt_bauen(tmp_path, "v", bauen)
    assert len(aufrufe) == 1 and wert == {"n": 1}
    assert not (wurzel / ".git").exists()
