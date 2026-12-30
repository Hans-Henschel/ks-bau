"""#5849 E1: Messprogramm fuer kurze Prozesse (Uhr und Prozessliste nachgestellt).

Gefangene Fehler: kurzer Prozess fehlt in der Datei, ein belegtes Ziel beendet die Messung,
ein anderer Schreibfehler wird verschluckt. Naechster Bestand: test_startmessung_dauer.py
prueft die Quelle in der Befund-Ablage, nicht diese Datei.
"""
import os
import types

import pytest

import kurzlebig_messen as km


@pytest.fixture
def uhr(monkeypatch):
    zeit = [1000.0]

    def schlaf(sekunden):
        zeit[0] += sekunden

    monkeypatch.setattr(km, "time", types.SimpleNamespace(time=lambda: zeit[0], sleep=schlaf))
    return zeit


@pytest.fixture
def ein_kurzer_prozess(monkeypatch):
    class Leser:
        def __init__(self, grenze):
            self.runde = 0

        def lies(self, jetzt):
            self.runde += 1
            return [(7, jetzt, "kurz.exe", 1.5)] if self.runde == 1 else []

    monkeypatch.setattr(km, "Leser", Leser)


def messen(ziel):
    return km.main(["--prom-datei", str(ziel), "--dauer", "40", "--schritt", "5"])


def ersetzen_scheitert(monkeypatch, ziel, fehler):
    """Der erste Schreibversuch auf `ziel` wirft; danach ersetzt os.replace wieder echt."""
    echt, versuche = os.replace, []

    def replace(quelle, nach):
        if str(nach) == str(ziel):
            versuche.append(km.time.time())
            if len(versuche) == 1:
                raise fehler
        return echt(quelle, nach)

    monkeypatch.setattr(km.os, "replace", replace)
    return versuche


def test_kurzer_lauf_schreibt_messdatei(tmp_path, uhr, ein_kurzer_prozess):
    ziel = tmp_path / "ks_kurzlebig.prom"
    assert messen(ziel) == 0
    text = ziel.read_text(encoding="utf-8")
    assert 'ks_kurzlebig_cpu_seconds_total{name="kurz.exe"} 1.5' in text
    assert 'ks_kurzlebig_starts_total{name="kurz.exe"} 1' in text


def test_belegte_zieldatei_wird_beim_naechsten_takt_geschrieben(tmp_path, uhr, ein_kurzer_prozess,
                                                                monkeypatch, capsys):
    ziel = tmp_path / "ks_kurzlebig.prom"
    versuche = ersetzen_scheitert(monkeypatch, ziel, PermissionError(13, "belegt"))
    assert messen(ziel) == 0
    assert versuche[:2] == [1015.0, 1030.0]  # naechster Schreibtakt, nicht erst am Ende
    assert "Schreiben ausgesetzt" in capsys.readouterr().err
    assert "kurz.exe" in ziel.read_text(encoding="utf-8")
    assert os.listdir(tmp_path).count(ziel.name) == 1
    assert not [n for n in os.listdir(tmp_path) if n.endswith(".tmp")]


def test_anderer_schreibfehler_wirft(tmp_path, uhr, ein_kurzer_prozess, monkeypatch):
    ziel = tmp_path / "ks_kurzlebig.prom"
    ersetzen_scheitert(monkeypatch, ziel, OSError(28, "kein Platz"))
    with pytest.raises(OSError, match="kein Platz"):
        messen(ziel)
    assert not [n for n in os.listdir(tmp_path) if n.endswith(".tmp")]
