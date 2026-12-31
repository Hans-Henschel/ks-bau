"""#5849 E1: Messprogramm fuer kurze Prozesse (Uhr und Prozessliste nachgestellt).

Gefangene Fehler: kurzer Prozess fehlt in der Datei, ein belegtes Ziel beendet die Messung,
ein anderer Schreibfehler wird verschluckt. Naechster Bestand: test_startmessung_dauer.py
prueft die Quelle in der Befund-Ablage, nicht diese Datei.
"""
import contextlib
import json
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


# Audit 993c48b9c7f1, cr-5. Nachbar: test_belegte_zieldatei_wird_beim_naechsten_takt_geschrieben.
def test_gesperrte_zwischendatei_wird_spaeter_entfernt(tmp_path, uhr, ein_kurzer_prozess,
                                                       monkeypatch, capsys):
    ziel = tmp_path / "ks_kurzlebig.prom"
    fremde = ["anderes.tmp", ziel.name + ".x.tmp"]
    for name in fremde:
        (tmp_path / name).write_text("", encoding="utf-8")
    ersetzen_scheitert(monkeypatch, ziel, PermissionError(13, "belegt"))
    echt, gesperrt = os.unlink, []

    def unlink(pfad):
        if str(pfad).endswith(".tmp") and not gesperrt:
            gesperrt.append(pfad)
            raise PermissionError(13, "belegt")
        echt(pfad)

    monkeypatch.setattr(km.os, "unlink", unlink)
    assert messen(ziel) == 0
    assert gesperrt and "bleibt vorerst liegen" in capsys.readouterr().err
    assert sorted(os.listdir(tmp_path)) == sorted(fremde + [ziel.name])


# Audit 993c48b9c7f1, cr-7 (Uhr springt zurueck). Nachbar: test_kurzer_lauf_schreibt_messdatei.
def test_eintrag_ohne_cpu_wird_nie_gezaehlt():
    messung = km.Kurzlebig()
    messung.schritt([(7, 100.0, None, None)], 112.0)  # als alt gefuehrt, Uhr inzwischen zurueck
    messung.schritt([], 113.0)
    assert messung.cpu == {} and messung.starts == {}


# Audit 47a658496fcb, cr-4. Nachbar: test_kurzer_lauf_schreibt_messdatei (nur Dauer-Modus).
@pytest.mark.parametrize("argumente,wert", [
    (["--password", "geheim123"], "geheim123"),
    (["--token=abc"], "abc"),
    (["--token", "abc"], "abc"),
    (["Authorization:", "Bearer", "abc"], "abc"),
    (["-H", "Authorization: Bearer abc"], "abc"),
    (["-H", "Authorization: Basic abc"], "abc"),
    (["Authorization:", "Basic", "abc"], "abc"),
    (["Authorization: Basic", "abc"], "abc"),
], ids=["password_getrennt", "token_gleich", "token_getrennt", "bearer_getrennt",
        "bearer_ein_argument", "basic_ein_argument", "basic_getrennt", "basic_zwei_argumente"])
def test_kennwort_steht_nirgends_in_der_ergebnisdatei(tmp_path, uhr, monkeypatch, argumente, wert):
    class Prozess:
        def __init__(self, pid, ppid):
            self.pid, self.eltern = pid, ppid

        def oneshot(self):
            return contextlib.nullcontext()

        def cmdline(self):
            return ["prog.exe", *argumente, "rest"]

        def exe(self):
            return "prog.exe"

        def name(self):
            return "prog.exe"

        def ppid(self):
            return self.eltern

        def create_time(self):
            return 1000.0

    aufrufe = []

    def process_iter():
        aufrufe.append(1)
        return [] if len(aufrufe) == 1 else [Prozess(11, 0), Prozess(12, 11)]

    monkeypatch.setattr(km.psutil, "process_iter", process_iter)
    monkeypatch.setattr(km.subprocess, "Popen",
                        lambda *a, **kw: types.SimpleNamespace(pid=1, poll=lambda: None))
    ziel = tmp_path / "e.json"
    assert km.main(["--aus", str(ziel), "--dauer", "10", "--schritt", "5",
                    "--", "prog.exe", *argumente, "rest"]) == 0
    text = ziel.read_text(encoding="utf-8")
    assert wert not in text
    daten = json.loads(text)
    kind = daten["neue_prozesse"][1]
    assert kind["chain"] and "***" in kind["chain"][0]["cmd"]
    for liste in (daten["befehl"], kind["argv"]):
        assert liste[0] == "prog.exe" and liste[-1] == "rest" and any("***" in x for x in liste)
