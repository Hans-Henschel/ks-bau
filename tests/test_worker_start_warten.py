"""#3028 / #1846: Ergebnis-Abholung ohne reale Wartezeit, Netz oder Worker-Start.

Seit #1846 fragt `warten` zusaetzlich die Seitendatei neben dem Log (PID + Startzeit)
und die Prozess-Kennung; beides ist hier gefakt, die Ablage liegt auf `tmp_path`.
"""
import importlib
import json
from pathlib import Path

import pytest

START = "2026-12-01T06:00:00+00:00"


@pytest.fixture
def umgebung(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    ws = importlib.import_module("worker_start")
    ablage_zustand = importlib.import_module("ablage_zustand")
    pk = importlib.import_module("prozess_kennung")
    # Ablage (SQLite + JSON) auf den Wegwerf-Ort: nie die echte worker.sqlite.
    monkeypatch.setattr(ablage_zustand, "pfad", lambda name: str(tmp_path / "ablage" / name))
    logs = tmp_path / "_runtime" / "worker_laeufe"
    logs.mkdir(parents=True)
    # Naht: Log-Ordner auf den Wegwerf-Ort (die Werkstatt selbst bleibt der eigene Baum, `docs/worker` wird gebraucht);
    # dass `_log_ordner` der Werkstatt-Wurzel folgt, prueft tests/test_worker_automationen.py.
    monkeypatch.setattr(ws, "_log_ordner", lambda: logs)
    zeit = [0.0]
    monkeypatch.setattr(ws.time, "monotonic", lambda: zeit[0])
    monkeypatch.setattr(ws.time, "sleep", lambda sek: zeit.__setitem__(0, zeit[0] + sek))
    # Standard der Prozess-Pruefung: der Prozess lebt, seine Startzeit passt zur Seitendatei.
    # Ohne Seitendatei wird sie gar nicht gefragt (siehe test_ohne_seitendatei_...).
    monkeypatch.setattr(pk, "_pid_alive", lambda pid: True)
    monkeypatch.setattr(pk, "_pid_start_time_iso", lambda pid: START)

    def kein_start(*args, **kwargs):
        pytest.fail("warten darf keinen Prozess starten")

    monkeypatch.setattr(ws.subprocess, "Popen", kein_start)
    return ws, logs, zeit


def _seitendatei(log, pid=4242, start=START):
    """Seitendatei neben das Log legen (wie `_abgekoppelt_starten` sie schreibt)."""
    pfad = log.with_name(log.stem + ".pid.json")
    pfad.write_text(json.dumps({"pid": pid, "start": start}), encoding="utf-8")
    return pfad


def _ablage_zeilen():
    import worker_ablage
    return worker_ablage.lage_lesen()["laeufe"]


@pytest.mark.parametrize("rc", [0, 1, 7])
def test_fertiges_ergebnis_woertlich_mit_exit(umgebung, capsys, rc):
    ws, logs, zeit = umgebung
    block = "ERGEBNIS · go-nachpruefung · Exit %d · Lauf 17\nFertig: äöü\nNoch eine Zeile" % rc
    (logs / "go-nachpruefung_20261201-000000.log").write_text(
        "vorheriger Lauf-Strom\n" + block + "\n", encoding="utf-8")
    assert ws.main(["warten", "go-nachpruefung"]) == rc
    assert capsys.readouterr().out == block + "\n"
    assert zeit == [0]


def test_laeuft_noch_mit_einer_minute_und_lebenszeichen(umgebung, capsys):
    """Fall (e) Default: ein Aufruf ohne Parameter endet nach 60 s Fake-Zeit, nicht nach 540."""
    ws, logs, zeit = umgebung
    assert ws.WARTEN_MINUTEN == 1
    (logs / "go-nachpruefung_20261201-000000.log").write_text("Start\n", encoding="utf-8")
    assert ws.main(["warten", "go-nachpruefung"]) == 3
    zeilen = capsys.readouterr().out.splitlines()
    assert zeit == [60]
    assert len([z for z in zeilen if z.startswith("LEBENSZEICHEN ·")]) == 1
    assert zeilen[-1] == "WARTEN · go-nachpruefung · läuft noch · 1 min"
    assert not any(z.startswith("ERGEBNIS ·") for z in zeilen)


def test_hilfetext_nennt_die_120_sekunden_grenze(umgebung, capsys):
    """Fall (e) Hilfetext: die alte 10-min-Quelle ist ersetzt, der Rest der Hilfe bleibt."""
    ws, _, _ = umgebung
    with pytest.raises(SystemExit) as exc:
        ws.main(["warten", "--help"])
    assert exc.value.code == 0
    aus = capsys.readouterr().out
    assert "120" in aus and "Vorgabe 9" not in aus
    assert "Exit 3: erneut abholen, Worker laeuft weiter." in " ".join(aus.split())


def test_fertig_waehrend_warten_auch_am_fristende(umgebung, monkeypatch, capsys):
    ws, logs, zeit = umgebung
    log = logs / "go-nachpruefung_20261201-000000.log"
    log.write_text("Start\n", encoding="utf-8")
    block = "ERGEBNIS · go-nachpruefung · Exit 0 · Lauf 18\nEnde\n"

    def weiter(sek):
        zeit[0] += sek
        log.write_text(block, encoding="utf-8")

    monkeypatch.setattr(ws.time, "sleep", weiter)
    assert ws.main(["warten", "go-nachpruefung", "--bis-min", "1"]) == 0
    aus = capsys.readouterr().out
    assert aus.endswith(block) and "WARTEN ·" not in aus and zeit == [60]


def test_neuester_lauf_nicht_altes_ergebnis(umgebung, capsys):
    ws, logs, _ = umgebung
    (logs / "go-nachpruefung_20261130-000000.log").write_text(
        "ERGEBNIS · go-nachpruefung · Exit 0 · ALTER LAUF\n", encoding="utf-8")
    (logs / "go-nachpruefung_20261201-000000.log").write_text("Start\n", encoding="utf-8")
    assert ws.main(["warten", "go-nachpruefung", "--bis-min", "1"]) == 3
    assert "ALTER LAUF" not in capsys.readouterr().out


def test_toter_worker_wird_fehler_statt_laeuft_noch(umgebung, monkeypatch, capsys):
    """Fall (a): Seitendatei da, PID tot, kein ERGEBNIS-Block -> Fehler, Exit 1, EINE Ablage-Zeile."""
    ws, logs, zeit = umgebung
    pk = importlib.import_module("prozess_kennung")
    monkeypatch.setattr(pk, "_pid_alive", lambda pid: False)
    log = logs / "go-nachpruefung_20261201-060000-000000.log"
    log.write_text("Start\n", encoding="utf-8")
    _seitendatei(log, pid=4242)

    rc = ws.main(["warten", "go-nachpruefung"])
    aus = capsys.readouterr().out
    assert rc == ws.EXIT_FEHLSCHLAG and rc != ws.EXIT_WARTEN
    assert "FEHLER · go-nachpruefung · Worker beendet ohne Ergebnis" in aus
    assert "ERGEBNIS · go-nachpruefung · Exit 1 ·" in aus
    assert "läuft noch" not in aus
    zeilen = _ablage_zeilen()
    assert len(zeilen) == 1 and zeilen[0]["art"] == "fehler" and zeilen[0]["exit_code"] == 1
    assert "Worker beendet ohne Ergebnis" in zeilen[0]["body"]
    assert zeit == [0]     # kein Warten, kein Lebenszeichen
    assert log.read_text(encoding="utf-8") == "Start\n"    # kein Anhaengen ans tote Log


def test_lebender_worker_mit_passender_startzeit_wartet_weiter(umgebung, capsys):
    """Fall (b): PID lebt, Startzeit passt -> Exit 3 nach der Frist, keine Ablage-Zeile."""
    ws, logs, zeit = umgebung
    (logs / "go-nachpruefung_20261201-060000-000000.log").write_text("Start\n", encoding="utf-8")
    _seitendatei(logs / "go-nachpruefung_20261201-060000-000000.log", pid=4242)

    assert ws.main(["warten", "go-nachpruefung"]) == ws.EXIT_WARTEN
    zeilen = capsys.readouterr().out.splitlines()
    assert zeilen[-1] == "WARTEN · go-nachpruefung · läuft noch · 1 min"
    assert not any(z.startswith("FEHLER ·") for z in zeilen)
    assert _ablage_zeilen() == []
    assert zeit == [60]


def test_wiederverwendete_pid_gilt_als_tot(umgebung, monkeypatch, capsys):
    """Fall (c): PID lebt, Startzeit weicht um 2 s ab (PID wiederverwendet) -> tot wie (a)."""
    ws, logs, _ = umgebung
    pk = importlib.import_module("prozess_kennung")
    monkeypatch.setattr(pk, "_pid_start_time_iso", lambda pid: "2026-12-01T06:00:02+00:00")
    log = logs / "go-nachpruefung_20261201-060000-000000.log"
    log.write_text("Start\n", encoding="utf-8")
    _seitendatei(log, pid=4242, start=START)

    rc = ws.main(["warten", "go-nachpruefung"])
    aus = capsys.readouterr().out
    assert rc == ws.EXIT_FEHLSCHLAG
    assert "Worker beendet ohne Ergebnis" in aus
    zeilen = _ablage_zeilen()
    assert len(zeilen) == 1 and zeilen[0]["art"] == "fehler"


def test_ohne_seitendatei_kein_todesurteil(umgebung, monkeypatch, capsys):
    """Fall (d): keine Seitendatei -> die PID-Pruefung wird gar nicht gefragt, Exit 3."""
    ws, logs, zeit = umgebung
    pk = importlib.import_module("prozess_kennung")

    def gefragt(pid):
        pytest.fail("ohne Seitendatei darf die PID-Pruefung nicht gefragt werden")

    monkeypatch.setattr(pk, "_pid_alive", gefragt)
    (logs / "go-nachpruefung_20261201-060000-000000.log").write_text("Start\n", encoding="utf-8")

    assert ws.main(["warten", "go-nachpruefung"]) == ws.EXIT_WARTEN
    zeilen = capsys.readouterr().out.splitlines()
    assert zeilen[-1] == "WARTEN · go-nachpruefung · läuft noch · 1 min"
    assert _ablage_zeilen() == []
    assert zeit == [60]


@pytest.mark.parametrize("fall", ["pid_unbekannt", "startzeit_fehlt"])
def test_unklarer_prozesszustand_ist_kein_todesurteil(umgebung, monkeypatch, capsys, fall):
    """Fall (g): Pruefung gescheitert oder Startzeit None -> laute Zeile EINMAL, kein Urteil, Exit 3."""
    ws, logs, _ = umgebung
    pk = importlib.import_module("prozess_kennung")
    if fall == "pid_unbekannt":
        monkeypatch.setattr(pk, "_pid_alive", lambda pid: None)
    else:
        monkeypatch.setattr(pk, "_pid_start_time_iso", lambda pid: None)
    log = logs / "go-nachpruefung_20261201-060000-000000.log"
    log.write_text("Start\n", encoding="utf-8")
    _seitendatei(log, pid=4242)

    assert ws.main(["warten", "go-nachpruefung", "--bis-min", "2"]) == ws.EXIT_WARTEN
    zeilen = capsys.readouterr().out.splitlines()
    assert len([z for z in zeilen if "kein Todes-Urteil" in z]) == 1
    assert not any(z.startswith("FEHLER ·") for z in zeilen)
    assert zeilen[-1] == "WARTEN · go-nachpruefung · läuft noch · 2 min"
    assert _ablage_zeilen() == []


def test_ergebnis_zwischen_lesen_und_pid_pruefung_gilt(umgebung, monkeypatch, capsys):
    """Fall (f): der Block erscheint waehrend der PID-Pruefung -> Block-Exit, kein Fehler."""
    ws, logs, _ = umgebung
    pk = importlib.import_module("prozess_kennung")
    log = logs / "go-nachpruefung_20261201-060000-000000.log"
    log.write_text("Start\n", encoding="utf-8")
    _seitendatei(log, pid=4242)
    block = "ERGEBNIS · go-nachpruefung · Exit 0 · Lauf 19\nEnde\n"

    def tot_aber_block_da(pid):
        log.write_text(block, encoding="utf-8")
        return False

    monkeypatch.setattr(pk, "_pid_alive", tot_aber_block_da)
    assert ws.main(["warten", "go-nachpruefung"]) == 0
    aus = capsys.readouterr().out
    assert aus == block
    assert "FEHLER ·" not in aus and _ablage_zeilen() == []


@pytest.mark.parametrize("routine", ["unbekannt", "../go-nachpruefung"])
def test_unbekannte_routine(umgebung, capsys, routine):
    ws, _, zeit = umgebung
    assert ws.main(["warten", routine]) == ws.EXIT_AUFRUF
    assert "unbekannte Routine" in capsys.readouterr().out and zeit == [0]


def test_kein_lauf_vorhanden(umgebung, capsys):
    ws, _, zeit = umgebung
    assert ws.main(["warten", "go-nachpruefung"]) == ws.EXIT_FEHLSCHLAG
    assert "kein abgekoppelter Lauf vorhanden" in capsys.readouterr().out and zeit == [0]


@pytest.mark.parametrize("minuten", ["0", "-1"])
def test_ungueltige_wartefrist(umgebung, capsys, minuten):
    ws, _, _ = umgebung
    assert ws.main(["warten", "go-nachpruefung", "--bis-min", minuten]) == ws.EXIT_AUFRUF
    assert "muss positiv sein" in capsys.readouterr().out


