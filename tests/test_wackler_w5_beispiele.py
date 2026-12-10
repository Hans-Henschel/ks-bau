"""Bauplan SYS-WACKLER-01, Welle W5: Beispiele 1 bis 6.

V1: Beispiel 6 verlangt ausdrücklich 20 getrennte pytest-Prozesse.
Der lokale Lasttest belegt keine Wirkung auf GitHub (ungemessen).
"""
import json
import os
import re
import subprocess
import sys
import threading
from datetime import timedelta
from pathlib import Path

import pytest

import test_graph_stopp as graph
from start_hilfe import verborgen_kwargs

_Windows = graph._Windows
_aufruf = graph._aufruf
module = graph.module
qfix = graph.quittung

_REPO = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 6 verlangt 20 echte Stopp-Läufe und parallele Last",
    zustaendig="ticket-2670",
)


def _lauf(qfix, monkeypatch, listen, fehler, status, eintrag):
    gs, pk, q, pfad, schreiben = qfix
    schreiben()
    start = pk._exakte_stopp_startzeit(q["started_at"])
    tick = int((start - pk._FILETIME_EPOCHE) / timedelta(microseconds=1)) * 10
    welt = _Windows(pk, monkeypatch, listen, {600: tick, 700: tick + 100}, {700: 600})
    welt.listen_anzahl = 0
    welt.wartezeiten = []
    liste = welt.liste
    warten = welt.WaitForSingleObject

    def zaehle_liste():
        welt.listen_anzahl += 1
        return liste()

    def zaehle_warten(handle, ms):
        welt.wartezeiten.append((handle, ms))
        return warten(handle, ms)

    monkeypatch.setattr(pk, "_win_prozessliste", zaehle_liste)
    welt.WaitForSingleObject = zaehle_warten
    if fehler is not None:
        welt.oeffnen_fehler[700] = fehler
    monkeypatch.setattr(pk, "_win_letzter_ntstatus", status, raising=False)
    monkeypatch.setattr(pk, "_win_prozess_eintrag", eintrag, raising=False)
    befunde = []

    def stopp(pid, _started):
        befund = pk._stoppe_baum_windows(pid, start, {
            "mitglieder": [], "beendet": [], "ueberlebt": [], "verworfen": [],
            "schon_beendet": [], "ergebnis": "unsicher", "grund": "",
            "grenze": pk._STOPP_GRENZE, "runden": 0, "tod_ms": {}})
        befunde.append(befund)
        return befund

    monkeypatch.setattr(pk, "_stoppe_baum", stopp)
    rc = _aufruf(gs)
    return rc, befunde[0], welt, json.loads(pfad.read_text(encoding="utf-8"))


def _fehlerfall(qfix, monkeypatch, status, eintrag):
    return _lauf(qfix, monkeypatch, [{700: 600}] * 4, 5, status, eintrag)


def _unsicher(resultat, capsys):
    rc, befund, welt, quittungsdaten = resultat
    assert rc == 3
    assert befund["ergebnis"] == "tod_nicht_nachweisbar"
    assert [x["pid"] for x in befund["ueberlebt"]] == [700]
    assert 700 not in welt.kills
    assert "stopp" not in quittungsdaten
    assert "Tod nicht nachweisbar" in capsys.readouterr().out
    text = befund["ueberlebt"][0]["grund"]
    assert text.startswith("Kind-Handle nicht zu öffnen (Win32-Fehler 5)")
    return text


def test_w5_b1_prozess_endet(qfix, monkeypatch, capsys):
    """Beispiel 1: Endender Prozess bleibt ohne Todesnachweis Überlebender."""
    text = _unsicher(_fehlerfall(qfix, monkeypatch, lambda: 0xC000010A,
                                 lambda pid: (600, "python.exe", 2)), capsys)
    for wert in ("0xC000010A", "Prozess endet gerade", "600", "python.exe"):
        assert wert in text
    assert re.search(r"\b2\b", text)


def test_w5_b2_zugriff_verweigert(qfix, monkeypatch, capsys):
    """Beispiel 2: Der Grundcode Zugriff verweigert bleibt ein Überlebender."""
    text = _unsicher(_fehlerfall(qfix, monkeypatch, lambda: 0xC0000022,
                                 lambda pid: (600, "python.exe", 2)), capsys)
    assert "0xC0000022" in text and "Zugriff verweigert" in text


@pytest.mark.parametrize("ausfall", ["beide", "status", "eintrag"])
def test_w5_b3_auskuenfte_unlesbar(qfix, monkeypatch, capsys, ausfall):
    """Beispiel 3: Fehlende Auskünfte sind ausdrücklich nicht lesbar."""
    def fehler(*_args):
        raise OSError("Auskunft nicht verfügbar")
    status = fehler if ausfall == "status" else lambda: None
    eintrag = fehler if ausfall == "eintrag" else lambda pid: None
    text = _unsicher(_fehlerfall(qfix, monkeypatch, status, eintrag), capsys)
    assert text.count("nicht lesbar") >= 2


def test_w5_b4_erste_beobachtung_bleibt(qfix, monkeypatch, capsys):
    """Beispiel 4: Drei Runden mit wechselnder Diagnose behalten den ersten Text."""
    with monkeypatch.context() as patch:
        erster_text = _unsicher(_lauf(qfix, patch, [{700: 600}] * 2, 5,
                                      lambda: 0xC000010A,
                                      lambda pid: (600, "python.exe", 2)), capsys)
    codes = iter([0xC000010A, 0xC0000022, 0xC0000022])
    eintraege = iter([(600, "python.exe", 2), (600, "python.exe", 7),
                      (600, "python.exe", 8)])
    # Zwei neue Mitglieder erzwingen drei Suchrunden; Kind 700 bleibt Kandidat.
    gs, pk, q, pfad, schreiben = qfix
    schreiben()
    start = pk._exakte_stopp_startzeit(q["started_at"])
    tick = int((start - pk._FILETIME_EPOCHE) / timedelta(microseconds=1)) * 10
    listen = [{700: 600, 800: 600}, {700: 600}, {700: 600, 900: 800},
              {700: 600}, {700: 600}, {700: 600}]
    welt = _Windows(pk, monkeypatch, listen, {600: tick, 800: tick + 100, 900: tick + 200},
                    {800: 600, 900: 800})
    welt.oeffnen_fehler[700] = 5
    monkeypatch.setattr(pk, "_win_letzter_ntstatus", lambda: next(codes), raising=False)
    monkeypatch.setattr(pk, "_win_prozess_eintrag", lambda pid: next(eintraege), raising=False)
    befunde = []

    def stopp(pid, _started):
        b = pk._stoppe_baum_windows(pid, start, {"mitglieder": [], "beendet": [],
            "ueberlebt": [], "verworfen": [], "schon_beendet": [], "ergebnis": "unsicher",
            "grund": "", "grenze": pk._STOPP_GRENZE, "runden": 0, "tod_ms": {}})
        befunde.append(b)
        return b

    monkeypatch.setattr(pk, "_stoppe_baum", stopp)
    rc = _aufruf(gs)
    text = _unsicher((rc, befunde[0], welt, json.loads(pfad.read_text(encoding="utf-8"))), capsys)
    assert welt.reihenfolge.count(("open_fehler", 700)) == 3
    assert "0xC000010A" in text and "Prozess endet gerade" in text
    assert "python.exe" in text and re.search(r"\b2\b", text)
    assert "0xC0000022" not in text
    assert text == erster_text


def test_w5_b5_erfolg_und_fehler87_ohne_diagnose(qfix, monkeypatch):
    """Beispiel 5: Erfolg und Fehler 87 führen keine Zusatzdiagnose aus."""
    for code in (87, None):
        with monkeypatch.context() as patch:
            aufrufe = []
            def verboten(*args):
                aufrufe.append(args)
                pytest.fail("Zusatzdiagnose darf nicht laufen")
            rc, befund, welt, _ = _lauf(qfix, patch, [{700: 600}, {}], code,
                                         verboten, verboten)
            assert rc == 0 and befund["ergebnis"] == "gestoppt"
            assert not aufrufe and not befund["ueberlebt"]
            assert befund["schon_beendet"] == ([700] if code == 87 else [])
            assert welt.kills == ([600] if code == 87 else [600, 700])
            assert welt.listen_anzahl == 2
            assert welt.wartezeiten == [(pid, ms) for pid in welt.kills
                                        for ms in (0, qfix[1]._STOPP_TOD_WARTE_MS)]


@pytest.mark.skipif(os.name != "nt", reason="Der echte Stopp-Lasttest benötigt Windows")
def test_w5_b6_bestand_und_20_laeufe_mit_last():
    """Beispiel 6: Lokale Wiederholung und Last beweisen nichts über GitHub."""
    basis = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    # H6: 300 s je Prozess ist ein großzügiger Hängerschutz, kein Leistungsziel.
    def lauf(*ziele):
        return subprocess.run(basis + list(ziele), cwd=_REPO, stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, timeout=300, **verborgen_kwargs())
    bestand = lauf("tests/test_wackler_w2_beispiele.py", "tests/test_graph_stopp.py")
    assert bestand.returncode == 0, bestand.stdout + bestand.stderr
    ende = threading.Event()
    bereit = threading.Event()
    last_fehler = []
    aktiver_lauf = []

    def lastschleife():
        while not ende.is_set():
            last = subprocess.Popen(basis + ["tests/test_befunde.py"], cwd=_REPO,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, **verborgen_kwargs())
            aktiver_lauf[:] = [last]
            bereit.set()
            try:
                if last.wait(timeout=300) != 0:
                    last_fehler.append("Last-pytest fehlgeschlagen")
                    return
            except subprocess.TimeoutExpired:
                last.kill()
                last.wait()
                last_fehler.append("Last-pytest Zeitüberschreitung")
                return

    thread = threading.Thread(target=lastschleife)
    thread.start()
    ueberschnitt = False
    try:
        assert bereit.wait(timeout=300)
        for nummer in range(20):
            wiederholung = subprocess.Popen(
                basis + ["tests/test_graph_stopp.py::test_b6_kinder_waehrend_stopp"],
                cwd=_REPO, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True, **verborgen_kwargs())
            if aktiver_lauf and aktiver_lauf[0].poll() is None and wiederholung.poll() is None:
                ueberschnitt = True
            try:
                stdout, stderr = wiederholung.communicate(timeout=300)
            except subprocess.TimeoutExpired:
                wiederholung.kill()
                wiederholung.communicate()
                raise
            assert wiederholung.returncode == 0, f"Lauf {nummer + 1}: {stdout}\n{stderr}"
            assert "1 passed" in stdout, stdout
        assert ueberschnitt, "Kein laufender Last-pytest beim Start eines Wiederholungslaufs"
    finally:
        ende.set()
        thread.join(timeout=300)
    assert not thread.is_alive(), "Last-pytest nicht beendet"
    assert not last_fehler, last_fehler
