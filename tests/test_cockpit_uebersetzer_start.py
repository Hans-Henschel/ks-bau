"""E4: Start/Monatslog und echte OS-Sperre; nur Prozess-/Adaptergrenze ersetzt.
Vor Bau betroffene Dateien: cockpit_takt_start/uebersetzer_start,
cockpit_uebersetzer/kurz/quellen/erzeuger, deren Tests, SCRIPTS.md,
Inventar tests/fixtures/ks_bau_schnitt_2_2/gruppen.json, Belege E4/E5.
Abhaengigkeiten: start_hilfe, lauf_sperre, Cache/Freigabe, nullable-Schema,
Detailseiten (nur Konsument). Adapter/Frontend/Aufgabe/Regeln-Aenderung: leer.
Gefangene Fehler: fehlender wartender Uebersetzer-Start und zweiter Modelllauf.
"""
import importlib
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
import cockpit_takt_start
from start_hilfe import verborgen_kwargs


@pytest.mark.parametrize("code", [0, 7])
@pytest.mark.parametrize("wirt", ["python.exe", "pythonw.exe"])
def test_starter_wartet_und_schreibt_monatsdatei(tmp_path, monkeypatch, code, wirt):
    starter = importlib.import_module("cockpit_uebersetzer_start")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("KS_COCKPIT_ORDNER", "ausgabe")
    (tmp_path / "python.exe").touch()
    monkeypatch.setattr(starter.sys, "executable", str(tmp_path / wirt))
    aufrufe = []
    def run(argv, **kw):
        aufrufe.append(argv)
        assert argv == [str(tmp_path / "python.exe"),
                        str(Path(starter.__file__).resolve().parent / "cockpit_uebersetzer.py"), "lauf"]
        assert kw["env"]["KS_COCKPIT_ORDNER"] == str((tmp_path / "ausgabe").resolve())
        assert kw["cwd"] == Path(starter.__file__).resolve().parents[1]
        assert kw["stdin"] == subprocess.DEVNULL and kw["check"] is False
        assert kw["stderr"] is kw["stdout"]
        for k, v in verborgen_kwargs().items():
            assert kw[k] == v
        assert "timeout" not in kw  # W15: Ende ueber Lebenszeichen des Kindes.
        assert "START" in Path(kw["stdout"].name).read_text(encoding="utf-8")
        kw["stdout"].write(b"kind-ausgabe\n")
        return SimpleNamespace(returncode=code)
    monkeypatch.setattr(cockpit_takt_start.subprocess, "run", run)
    assert starter.main([]) == code
    assert starter.main([]) == code
    (datei,) = (tmp_path / "ausgabe").glob("uebersetzer_ausgabe_????-??.log")
    zeilen = datei.read_text(encoding="utf-8").splitlines()
    assert len(aufrufe) == 2
    assert len(zeilen) == 6 and zeilen[1] == zeilen[4] == "kind-ausgabe"
    assert zeilen[2].endswith(f"ENDE exit={code}") and zeilen[5].endswith(f"ENDE exit={code}")


def test_zweiter_start_ohne_zweiten_lauf(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    import builtins
    import cockpit_erzeuger as ce
    from test_cockpit_uebersetzer import Welt, freigabe_schreiben
    starter = importlib.import_module("cockpit_uebersetzer_start")
    welt = Welt(tmp_path, monkeypatch)
    freigabe_schreiben(welt.freigabe, "handgriff")
    welt.quellen(hand=["Dienst neu starten alpha"])
    drin, frei, wartet = Event(), Event(), Event()
    def adapter(argv):
        drin.set()
        # Test-Deckel 10 s: nur Haengerdiagnose, keine Produkt-Zeitgrenze.
        assert frei.wait(10), "erster Adapter wurde nicht freigegeben"
        return welt.adapter(argv)
    monkeypatch.setattr(welt.ue, "adapter_starten", adapter)
    def meldung(*args, **kw):
        if "wartet auf Sperre uebersetzer.lock" in str(args):
            wartet.set()
        builtins.print(*args, **kw)
    monkeypatch.setattr(ce, "print", meldung, raising=False)
    monkeypatch.setattr(ce, "SPERR_MELDUNG_S", 0)
    # Kindprozess-Attrappe faehrt den echten Uebersetzer samt echter OS-Sperre.
    monkeypatch.setattr(cockpit_takt_start.subprocess, "run",
                        lambda argv, **kw: SimpleNamespace(returncode=welt.ue.main(argv[2:])))
    with ThreadPoolExecutor(max_workers=2) as pool:
        erster = pool.submit(starter.main, [])
        try:
            assert drin.wait(10), "erster Lauf startet nicht"
            zweiter = pool.submit(starter.main, [])
            assert wartet.wait(10), "zweiter Lauf meldet die Sperre nicht"
        finally:
            frei.set()
        assert erster.result(timeout=10) == zweiter.result(timeout=10) == 0
    assert len(welt.aufrufe) == 1
    assert [z["aufrufe"] for z in welt.zeilen()] == [1, 0]
    assert not any(z["fehler"] for z in welt.zeilen())
