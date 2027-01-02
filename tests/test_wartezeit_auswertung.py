"""GL-7b: echte DuckDB-Abfrage, kleine Logs; nur tmp_path wird beschrieben."""
import builtins
import json
import re
from pathlib import Path

import pytest


@pytest.fixture
def modul(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import wartezeit_auswertung
    return wartezeit_auswertung


def log_schreiben(tmp_path, zeilen):
    pfad = tmp_path / "ereignisse.jsonl"
    pfad.write_text("\n".join(json.dumps(z) if isinstance(z, dict) else z
                              for z in zeilen) + ("\n" if zeilen else ""), encoding="utf-8")
    return pfad


def einlass(**werte):
    return {"zeit": "2026-11-26T12:00:00Z", "ereignis": "einlass", "form": 2,
            "nr": 1, "stelle": "build", "modus": "scharf", "grund": "frei",
            "wartezeit_sekunden": 240.3, "warte_gruende": {"nicht_vorne": 16}, **werte}


def freigabe(**werte):
    return {"zeit": "2026-11-26T12:01:00Z", "ereignis": "freigabe", "form": 2,
            "nr": 1, "stelle": "build", "laufzeit_sekunden": 30, **werte}


def ausgabe(modul, log, capsys):
    assert modul.main(["--log", str(log), "--seit-tage", "0", "--json"]) == 0
    return json.loads(capsys.readouterr().out)


def test_beispiel_7_text_json_prom_atomar(modul, tmp_path, capsys, monkeypatch):
    log = log_schreiben(tmp_path, [einlass(), freigabe()])
    prom = tmp_path / "werte.prom"
    ersetzt = []
    original = modul.os.replace

    def replace(src, dst):
        assert Path(src).parent == prom.parent
        assert Path(src).suffix != ".prom"  # Collector liest nie eine halbe Datei
        ersetzt.append(Path(dst))
        original(src, dst)

    monkeypatch.setattr(modul.os, "replace", replace)
    assert modul.main(["--log", str(log), "--seit-tage", "0", "--prom-datei", str(prom)]) == 0
    text = capsys.readouterr().out
    assert "Wartezeit: 240.300 / 240.300 / 240.300" in text
    assert "Laufzeit: 30.000 / 30.000 / 30.000" in text
    assert "Bilanz: Einlass gesamt 1 = scharf 1" in text
    s = ausgabe(modul, log, capsys)["stellen"][0]
    assert s["wartezeit_median"] == 240.3 and s["laufzeit_median"] == 30
    assert s["s_rangfolge"] == 240 and s["s_rest"] == pytest.approx(0.3)
    assert s["n_mit_rangfolge_warten"] == 1 and s["n_unplausibel"] == 0
    metrics = prom.read_text(encoding="utf-8")
    assert 'ks_wartezeit_sekunden{stelle="build",statistik="median"} 240.3' in metrics
    assert 'ks_laufzeit_sekunden{stelle="build",statistik="median"} 30' in metrics
    assert 'ks_wartezeit_grund_sekunden{stelle="build",grund="rangfolge"} 240' in metrics
    assert 'ks_wartezeit_laeufe{stelle="ci",art="gesamt"} 0' in metrics
    assert not any('stelle="ci"' in z for z in metrics.splitlines() if "_sekunden{" in z)
    assert ersetzt == [prom]
    assert not list(tmp_path.glob("*.tmp"))
    assert set(re.findall(r'^# TYPE (\S+) gauge$', metrics, re.MULTILINE)) == set(modul.METRIKEN)
    for zeile in metrics.splitlines():
        if not zeile.startswith("#"):
            assert re.fullmatch(r'ks_[a-z_]+(?:\{[a-z_]+="[a-z_0-9]+"'
                                r'(?:,[a-z_]+="[a-z_0-9]+")*\})? [0-9.e+\-]+', zeile)


@pytest.mark.parametrize("gruende,warte,unplausibel,rang,last,rest", [
    ({"grenze": 16}, 240.3, 0, 0, 240, 0.3),
    ({"nicht_vorne": 3}, 240, 1, 0, 0, 195),
    ({"nicht_vorne": 1}, 14, 1, 0, 0, -1),
])
def test_gruende_und_unplausibel(modul, tmp_path, capsys, gruende, warte,
                               unplausibel, rang, last, rest):
    log = log_schreiben(tmp_path, [einlass(wartezeit_sekunden=warte, warte_gruende=gruende)])
    ergebnis = ausgabe(modul, log, capsys)
    s = ergebnis["stellen"][0]
    assert s["wartezeit_max"] == warte
    assert s["s_rangfolge"] == rang and s["s_last"] == last
    assert s["n_unplausibel"] == unplausibel
    assert s["s_rest_unplausibel" if unplausibel else "s_rest"] == pytest.approx(rest)
    assert s["n_ohne_laufzeit"] == 1 and s["laufzeit_max"] is None
    if unplausibel:
        assert not any(z.startswith("ks_wartezeit_grund_sekunden{")
                       for z in modul.prom_text(ergebnis).splitlines())


def test_einlass_mit_quelle_wird_gelesen(modul, tmp_path, capsys):
    # E7.12e (a), #2678: das Zusatzfeld `quelle` (Helfer-Lauf ueber cli_adapter,
    # Stelle `helfer`, Rang 2) ist nicht Teil der festen Spaltenliste — die Zeile
    # bleibt lesbar und wird scharf gezaehlt, nicht unlesbar.
    log = log_schreiben(tmp_path, [einlass(stelle="helfer", rang=2,
                                           quelle="cli_adapter"), freigabe()])
    result = ausgabe(modul, log, capsys)
    s = result["stellen"][0]
    assert s["stelle"] == "helfer" and s["n"] == 1
    assert s["wartezeit_median"] == 240.3 and s["laufzeit_median"] == 30
    assert result["bilanz"]["scharf"] == 1
    assert result["bilanz"]["ausgelassen"]["unlesbar"] == 0


def test_form1_bilanz_vorrang_fremde_spalten_und_rang(modul, tmp_path, capsys):
    form1 = {"zeit": "2026-11-26T11:00:00Z", "stelle": "build", "grund": "frei",
             "wartezeit_sekunden": 30.2, "warte_gruende": {"ueber_schwelle": 2}}
    zeilen = [form1, einlass(rang=2, fremd={"beliebig": ["bleibt ignoriert"]}),
              freigabe(), einlass(nr=2, rang=5, grund="vorrang", wartezeit_sekunden=0,
                                 warte_gruende={}),
              {**form1, "grund": "beobachtung"},
              {**form1, "grund": "messung_unbekannt"},
              {**form1, "grund": "fehler"}, "kein json"]
    result = ausgabe(modul, log_schreiben(tmp_path, zeilen), capsys)
    assert len(result["stellen"]) == 1
    s = result["stellen"][0]
    assert s["n"] == 3 and s["n_laufzeit_nicht_zuordenbar"] == 1
    assert s["n_ohne_laufzeit"] == 1
    assert s["s_last"] == 30 and s["laufzeit_median"] == 30
    b = result["bilanz"]
    assert b == {"einlass_gesamt": 7, "scharf": 3, "ausgelassen": {
        "Beobachtung": 1, "messung_unbekannt": 1, "Fehler": 1, "unlesbar": 1}}
    assert b["einlass_gesamt"] == b["scharf"] + sum(b["ausgelassen"].values())


def test_leer_und_keine_sekunden(modul, tmp_path, capsys):
    log = log_schreiben(tmp_path, [])
    assert modul.main(["--log", str(log)]) == 0
    assert "keine Laeufe" in capsys.readouterr().out
    result = ausgabe(modul, log, capsys)
    assert result["bilanz"]["einlass_gesamt"] == 0
    text = modul.prom_text(result)
    assert not any(z.startswith(("ks_wartezeit_sekunden{", "ks_laufzeit_sekunden{",
                                 "ks_wartezeit_grund_sekunden{")) for z in text.splitlines())


def test_fenster_filtert_einlass_nicht_freigabe(modul, tmp_path):
    # Feste Uhr: 2026-11-26T12:00Z, kein Assert auf aktuelle Maschinenzeit.
    jetzt = 1795694400.0
    log = log_schreiben(tmp_path, [einlass(), freigabe(zeit="2026-11-27T12:00:00Z"),
                                 einlass(nr=2, zeit="2026-11-01T00:00:00Z")])
    s = modul.auswerten(log, 1, jetzt)["stellen"][0]
    assert s["n"] == 1 and s["laufzeit_median"] == 30


def test_fehler_sind_laut(modul, tmp_path, capsys, monkeypatch):
    assert modul.main(["--log", str(tmp_path / "fehlt")]) == 2
    assert "Log fehlt:" in capsys.readouterr().err
    log = log_schreiben(tmp_path, [einlass()])
    for wert in ("-1", "nan", "inf"):
        assert modul.main(["--log", str(log), "--seit-tage", wert]) == 2
        assert "endlich und >= 0" in capsys.readouterr().err
    importer = builtins.__import__

    def ohne_duckdb(name, *args, **kwargs):
        if name == "duckdb":
            raise ImportError("Test: nicht installiert")
        return importer(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", ohne_duckdb)
    assert modul.main(["--log", str(log)]) == 2
    assert "python -m pip install duckdb" in capsys.readouterr().err


def test_mehrdeutige_nummer_kein_stiller_fanout(modul, tmp_path, capsys):
    log = log_schreiben(tmp_path, [einlass(), freigabe(), freigabe()])
    assert modul.main(["--log", str(log), "--seit-tage", "0"]) == 2
    assert "Mehrdeutige nr" in capsys.readouterr().err


def test_echtes_log_nur_lesend(modul, capsys, monkeypatch):
    # conftest lenkt KS_START_DIR fuer schreibende Tests um; hier explizit nur lesen.
    monkeypatch.delenv("KS_START_DIR", raising=False)
    log = modul.standard_log()
    if not log.is_file():
        pytest.skip(f"bewusst: Echtes Einlass-Log fehlt (nur lesende Probe): {log}")
    # V4: bewusst echte Systemgrenze; keine Behauptung fester Umgebungszahlen.
    result = ausgabe(modul, log, capsys)
    b = result["bilanz"]
    assert b["einlass_gesamt"] == b["scharf"] + sum(b["ausgelassen"].values())
    assert sum(s["n"] for s in result["stellen"]) == b["scharf"]
    for s in result["stellen"]:
        assert 0 <= s["wartezeit_median"] <= s["wartezeit_p95"] <= s["wartezeit_max"]
        if s["laufzeit_median"] is not None:
            assert 0 <= s["laufzeit_median"] <= s["laufzeit_p95"] <= s["laufzeit_max"]


def test_sperre_wartezeit_zaehlt_nicht_als_rest(modul, tmp_path, capsys):
    # Audit cr-455444268de6-294421a-2: 150 s Last + 34 s belegte Sperre = 184 s gesamt ist plausibel.
    log = log_schreiben(tmp_path, [einlass(wartezeit_sekunden=184, warte_gruende={"grenze": 10},
                                           sperre_wartezeit_sekunden=34)])
    s = ausgabe(modul, log, capsys)["stellen"][0]
    assert s["s_last"] == 150 and s["n_unplausibel"] == 0
    assert s["s_sperre"] == 34 and s["s_rest"] == pytest.approx(0)


def test_ohne_sperrfeld_zaehlt_wie_bisher(modul, tmp_path, capsys):
    log = log_schreiben(tmp_path, [einlass(wartezeit_sekunden=240.3, warte_gruende={"grenze": 16})])
    s = ausgabe(modul, log, capsys)["stellen"][0]
    assert s["s_last"] == 240 and s["n_unplausibel"] == 0 and s["s_rest"] == pytest.approx(0.3)
    assert s["s_sperre"] == 0


@pytest.mark.parametrize("sperre", [-1, 151])
def test_ungueltige_sperre_wartezeit_ist_unplausibel(modul, tmp_path, capsys, sperre):
    # negativ oder groesser als die Gesamtwartezeit (150 s)
    log = log_schreiben(tmp_path, [einlass(wartezeit_sekunden=150, warte_gruende={"grenze": 10},
                                           sperre_wartezeit_sekunden=sperre)])
    s = ausgabe(modul, log, capsys)["stellen"][0]
    assert s["n_unplausibel"] == 1
