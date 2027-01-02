"""Beispiel-Tests der Welle SYS-RECHNERFREI-01 Start-Bremse (#6172): Pause nach erwarteter Last.

Quelle: Abschnitt "Beispiele zur Abnahme" in BAUPLAN_SYS-RECHNERFREI-01_Start-Bremse.md
(Beispiele 1 bis 3).

WICHTIG: Diese Datei ist VOR dem Bau geschrieben. Beispiel 1 ist vor dem Bau erwartet rot,
2 und 3 halten bestehendes Verhalten fest. Der Bauer aendert diese Datei nicht.

Das Modul wird frisch mit 32 Kernen geladen; Buchungen und Zuschlag entstehen damit auf dem
Produktweg. Die Grenze 90 der Beispiele setzt der Test. Soll-Zahlen stehen als feste Zahlen da.
Ersetzt sind sonst nur CPU und Uhr; Dateisperre und Entscheidungskette laufen echt auf einem
Wegwerf-Ordner.
"""
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SKRIPT = Path(__file__).resolve().parents[1] / "scripts" / "startkoordination.py"
STELLEN = ["helfer", "landen", "gegencheck", "build", "cli_adapter", "ci", "graph_pytest", "wecker", "engine"]


@pytest.fixture
def welt(tmp_path, monkeypatch):
    for name in ("KS_START_KOORDINATION", "KS_TOR_TEXTFILE_DIR", "RUNNER_NAME", "KS_START_VORRANG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("KS_START_DIR", str(tmp_path))
    monkeypatch.setenv("KS_KERNE_GESAMT", "32")
    monkeypatch.setenv("KS_RECHNER_NAME", "test-neutral")
    name = "_start_bremse_32_kerne"
    spec = importlib.util.spec_from_file_location(name, SKRIPT)
    sk = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, sk)
    spec.loader.exec_module(sk)
    monkeypatch.setattr(sk, "SCHWELLE", 90.0)
    assert sk.KERNE_GESAMT == 32

    uhr = SimpleNamespace(jetzt=1000.0, pausen=[], nach_pause=lambda: None)

    def schlafen(sekunden):
        uhr.pausen.append(sekunden)
        uhr.jetzt += sekunden
        assert len(uhr.pausen) < 50, "wartet ohne Ende"
        uhr.nach_pause()

    monkeypatch.setattr(sk, "time", SimpleNamespace(time=lambda: uhr.jetzt, sleep=schlafen))
    return SimpleNamespace(sk=sk, verz=tmp_path, uhr=uhr)


def _einlaesse(verz):
    zeilen = [json.loads(z) for z in (verz / "ereignisse.jsonl").read_text(encoding="utf-8").splitlines()]
    return [z for z in zeilen if z.get("ereignis", "einlass") == "einlass"]


def test_beispiel_1_naechster_bau_startet_bei_60_prozent_sofort(welt):
    erster = welt.sk.anfragen("build", "erster", messer=lambda: 60.0)
    assert erster.grund == "frei" and erster.wartezeit == 0

    naechster = welt.sk.anfragen("build", "naechster", messer=lambda: 60.0)

    assert naechster.grund == "frei"
    assert naechster.wartezeit == 0 and welt.uhr.pausen == []


def test_beispiel_2_naechster_bau_wartet_bei_80_prozent_bis_75_sekunden(welt):
    erster = welt.sk.anfragen("build", "erster", messer=lambda: 80.0)
    assert erster.grund == "frei" and erster.wartezeit == 0

    naechster = welt.sk.anfragen("build", "naechster", messer=lambda: 80.0)

    assert naechster.grund == "frei"
    assert naechster.eingelassen - erster.eingelassen == 75
    assert set(_einlaesse(welt.verz)[-1]["warte_gruende"]) == {"einschwingen"}


@pytest.mark.parametrize("stelle", STELLEN)
def test_beispiel_3_bei_90_prozent_wartet_jeder_lauf(welt, stelle):
    cpu = SimpleNamespace(wert=90.0)

    def last_faellt():
        if len(welt.uhr.pausen) == 3:
            cpu.wert = 20.0

    welt.uhr.nach_pause = last_faellt
    lauf = welt.sk.anfragen(stelle, "wartet", messer=lambda: cpu.wert)

    assert lauf.grund == "frei" and len(welt.uhr.pausen) == 3
    assert _einlaesse(welt.verz)[-1]["warte_gruende"] == {"grenze": 3}


def test_beispiel_3_wer_weiter_vorn_steht_kommt_zuerst(welt):
    """Der Hintere fragt nach dem Lastabfall zuerst an und muss trotzdem den Vorderen abwarten."""
    sk, uhr = welt.sk, welt.uhr
    cpu = SimpleNamespace(wert=90.0)
    vorderer = {"nr": 1, "stelle": "build", "set": "vorn", "zustand": "wartet", "eintritt": uhr.jetzt,
                **sk._ident(), "rang": 5, "vorgriff": 100 / 32, "vorrang": ""}
    (welt.verz / "nr_000001.json").write_text(json.dumps(vorderer), encoding="ascii")

    def ablauf():
        if len(uhr.pausen) == 2:
            cpu.wert = 20.0
        if len(uhr.pausen) == 3:  # erst jetzt sieht der Vordere die freie Leistung
            assert sk._zyklus(welt.verz, 1, vorderer, 90.0, 75.0, lambda: cpu.wert, {}).grund == "frei"

    uhr.nach_pause = ablauf
    hinterer = sk.anfragen("graph_pytest", "hinten", messer=lambda: cpu.wert)

    assert hinterer.grund == "frei"
    assert [z["set"] for z in _einlaesse(welt.verz)] == ["vorn", "hinten"]
    assert _einlaesse(welt.verz)[-1]["warte_gruende"] == {"nicht_vorne": 3}
