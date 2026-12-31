"""Tests der Startkoordination (SYS-PCLAST-01 W7 E1+E2). Nur Tempordner, nie echtes Prometheus.

Die Zeitgrenzen in ``_warte`` sind ausschliesslich Test-Schutz gegen haengende Tests
(Produktcode hat keine Warte-Frist).
"""
from contextlib import contextmanager
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="prueft prozessuebergreifende Eigenschaften der Startkoordination (FIFO ueber mehrere echte Prozesse, Lebenszeichen ueber PID+Startzeit eines beendeten Prozesses, Kind-Erkennung ueber die echte Elternkette mit psutil); das geht nur mit echten Kindprozessen, ein Mock wuerde genau die gepruefte Eigenschaft ersetzen",
    zustaendig="SYS-PCLAST-01 W7 #1669",
)

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import lastsicht  # noqa: E402
import startkoordination as sk  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

QUELLE = (SCRIPTS / "startkoordination.py")
TEST_SCHUTZ_SEKUNDEN = 60  # Test-Schutz, kein Produktwert
MESSWERT_TEST = 12.5       # eingespielter host_cpu_prozent im Beobachtungsmodus


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    zustand = tmp_path / "zustand"
    export = tmp_path / "export"
    export.mkdir()
    monkeypatch.setenv("KS_START_DIR", str(zustand))
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(export))
    monkeypatch.delenv("KS_START_KOORDINATION", raising=False)
    monkeypatch.delenv("RUNNER_NAME", raising=False)  # auf ks-pc/ks-pc-2 gesetzt; Tests legen ihn selbst fest
    monkeypatch.delenv("KS_START_VORRANG", raising=False)
    monkeypatch.setattr(sk, "_export_aus_gemeldet", False)
    monkeypatch.setattr(sk, "SCHWELLE", None)  # Rueckfall-Beobachtung bewusst weiter pruefen

    def keine_echte_messung(*a, **k):
        raise AssertionError("echte Messung im Test")
    monkeypatch.setattr(lastsicht, "ressourcen_lesen", keine_echte_messung)
    # Beobachtungsmodus misst einmal je Einlass; im Test ein fester Wert (nie echtes Prometheus).
    messen = sk.messen
    monkeypatch.setattr(sk, "messen", lambda: MESSWERT_TEST)
    return {"zustand": zustand, "export": export, "tmp": tmp_path, "messen": messen}


def _warte(bedingung, was):
    ende = time.monotonic() + TEST_SCHUTZ_SEKUNDEN  # Test-Schutz
    while time.monotonic() < ende:
        if bedingung():
            return
        time.sleep(0.05)
    raise AssertionError(f"Test-Schutz abgelaufen: {was}")


def _ereignisse(env, ereignis="einlass"):
    pfad = env["zustand"] / "ereignisse.jsonl"
    if not pfad.exists():
        return []
    zeilen = [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines() if z]
    return [z for z in zeilen if z.get("ereignis", "einlass") == ereignis]


def _prom(env):
    # Windows sperrt Lesen bei os.replace; 60 s laut TEST_SCHUTZ_SEKUNDEN, danach sichtbarer Fehler.
    ende = time.monotonic() + TEST_SCHUTZ_SEKUNDEN
    while time.monotonic() < ende:
        try:
            return (env["export"] / sk.PROM_DATEI).read_text(encoding="ascii")
        except PermissionError:
            time.sleep(0.05)
    raise AssertionError("Test-Schutz abgelaufen: ks_start_queue.prom gesperrt")


def test_ohne_warten_gibt_nummer_zurueck(umgebung):
    """Ein echter erster Pruefzyklus bei voller Last hinterlaesst keinen Platz."""
    t = sk.anfragen('cli_adapter', 'verteiler-test', schwelle=80,
                    messer=lambda: 99, ohne_warten=True, eingereicht=10.0)
    assert t is None
    assert list(umgebung['zustand'].glob('nr_*.json')) == []
    # Ein freier Versuch behaelt dagegen seinen Platz bis zur Freigabe.
    t = sk.anfragen('cli_adapter', 'verteiler-test', schwelle=80,
                    messer=lambda: 0, ohne_warten=True)
    assert t is not None and t.nr is not None
    sk.freigeben(t)


@pytest.mark.parametrize('belegter_zyklus', [False, True])
def test_ablehnung_entfernt_ihre_nummer_unter_der_sperre(umgebung, monkeypatch, belegter_zyklus):
    """Nachbar test_ohne_warten_gibt_nummer_zurueck prueft keine Leser-Sperre."""
    gesperrt = sk._gesperrt
    entfernen = sk._eigene_datei_entfernen
    zyklus = sk._zyklus
    unter_sperre = False
    abgelehnt = False
    belegt = False
    entfernt = []
    pausen = []

    class PollEnde(BaseException):
        pass

    def pause(sekunden):
        pausen.append(sekunden)
        assert list(umgebung['zustand'].glob('nr_*.json')), 'Nummer vor Sperre verloren'
        if len(pausen) > 3:
            raise PollEnde('Ablehnung endet nicht')

    @contextmanager
    def sperre(verz):
        nonlocal unter_sperre, belegt
        # OS-Grenze: beim ersten Aufraeumversuch ist die Sperre belegt.
        if abgelehnt and not belegt:
            belegt = True
            raise sk._SperreBelegt('Test belegt', 'belegt')
        with gesperrt(verz):
            unter_sperre = True
            try:
                yield
            finally:
                unter_sperre = False

    def pruefen(*args, **kwargs):
        nonlocal abgelehnt
        if belegter_zyklus:
            abgelehnt = True
            raise sk._SperreBelegt('Test Zyklus belegt', 'belegt')
        ergebnis = zyklus(*args, **kwargs)
        assert not isinstance(ergebnis, sk.Ticket), 'Test muss an voller Last ablehnen'
        abgelehnt = True
        return ergebnis

    def raeumen(verz, nr):
        assert unter_sperre, 'Nummer ohne Sperre entfernt: Leser koennte fail-open starten'
        # Echter Leser unter derselben Sperre muss alle Dateien lesen koennen.
        assert any(e['nr'] == nr for e in sk._eintraege(verz))
        entfernen(verz, nr)
        entfernt.append(nr)

    monkeypatch.setattr(sk, '_gesperrt', sperre)
    monkeypatch.setattr(sk, '_zyklus', pruefen)
    monkeypatch.setattr(sk, '_eigene_datei_entfernen', raeumen)
    monkeypatch.setattr(sk.time, 'sleep', pause)
    assert sk.anfragen('cli_adapter', 'verteiler-test', schwelle=80,
                       messer=lambda: 99, ohne_warten=True) is None
    assert belegt and pausen, 'Belegte Aufraeum-Sperre muss erneut versucht werden'
    assert len(entfernt) == 1
    assert not list(umgebung['zustand'].glob('nr_*.json'))
    assert not _ereignisse(umgebung), 'Ablehnung darf keinen Fail-open-Einlass erzeugen'


def test_eingereicht_zieht_vor_spaetere_wartende():
    """Keine neue Nummer nach Ablehnung darf einen alten Fernauftrag verdraengen."""
    def e(nr, eintritt, **extra):
        return dict(nr=nr, rang=5, stelle='build', zustand='wartet',
                    eintritt=eintritt, **extra)
    lokal = [e(1, 100), e(2, 200), e(3, 300)]
    assert sk._reihe(lokal) == [1, 2, 3]
    assert sk._reihe(lokal + [e(4, 400, eingereicht=150)]) == [1, 4, 2, 3]
    assert sk._reihe(lokal + [e(4, 400, eingereicht=50)]) == [4, 1, 2, 3]


# --- reine Entscheidung ---------------------------------------------------------
def test_schnappschuss_steuert_ordner_schalter_und_fehlerweg(umgebung, monkeypatch):
    a = umgebung["tmp"] / "schnappschuss"
    snapshot = {"KS_START_DIR": str(a), "KS_START_VORRANG": "Testgrund"}
    monkeypatch.setenv("KS_START_KOORDINATION", "aus")
    t = sk.anfragen("ci", "3458", umgebung=snapshot, quelle="pytest_lokal")
    assert t.nr is not None and t.vorrang == "Testgrund"
    assert sk.ordner(snapshot) == a
    assert not umgebung["zustand"].exists()
    sk.freigeben(t, a)
    aus = dict(snapshot, KS_START_KOORDINATION="aus")
    assert sk.anfragen("ci", "3458", umgebung=aus).grund == "aus"
    log = [json.loads(z) for z in (a / "ereignisse.jsonl").read_text().splitlines()]
    assert log[-1]["vorrang"] == "Testgrund" and log[-1]["grund"] == "aus"


def test_vorfahr_halter_stellen_und_rangregel(umgebung):
    p = sk.psutil.Process()
    eltern = p.parents()
    assert len(eltern) >= 2, "Probe braucht zwei reale Vorfahren"
    verz = umgebung["zustand"]
    verz.mkdir()
    assert sk.vorfahr_halter_stellen(p) == ()
    for nr, (prozess, stelle) in enumerate([(eltern[1], "build"),
                                            (eltern[0], "graph_pytest")], 1):
        eintrag = {"nr": nr, "pid": prozess.pid, "start": prozess.create_time(),
                   "stelle": stelle, "set": "probe", "zustand": "eingelassen",
                   "eintritt": time.time()}
        sk._atomar(sk._nr_pfad(verz, nr), json.dumps(eintrag))
    assert sk.vorfahr_halter_stellen(p) == ("graph_pytest", "build")
    t = sk.anfragen("ci", "3458", kind_von=("ci", "graph_pytest", "landen"))
    assert t.grund == sk.GRUND_KIND and t.nr is None
    sk._nr_pfad(verz, 2).unlink()
    t = sk.anfragen("ci", "3458", kind_von=("ci", "graph_pytest", "landen"))
    assert t.nr is not None and t.rang == 6
    assert sk.vorfahr_halter_stellen()[0] == "ci"  # Selbst ist oeffentlich enthalten.
    assert sk.anfragen("ci", "3458", kind_von=("ci", "graph_pytest", "landen")).grund == sk.GRUND_KIND
    sk.freigeben(t)


@pytest.mark.parametrize("stelle,befreit", [("wecker", False), ("helfer", True)])
def test_wecker_befreit_modell_kind_nicht(umgebung, stelle, befreit):
    """Anders als die Rangregel-Gegenprobe: Standard-kind_von am echten Tor."""
    eltern = sk.psutil.Process().parent()
    verz = umgebung["zustand"]
    verz.mkdir()
    eintrag = {"nr": 1, "pid": eltern.pid, "start": eltern.create_time(),
               "stelle": stelle, "set": "probe", "zustand": "eingelassen",
               "eintritt": time.time()}
    sk._atomar(sk._nr_pfad(verz, 1), json.dumps(eintrag))
    with sk.einlass("cli_adapter", "3458") as ticket:
        assert (ticket.grund == sk.GRUND_KIND) is befreit
        assert (ticket.nr is None) is befreit
    assert sk.vorfahr_halter_stellen() == (stelle,)


def test_vorfahr_halter_stellen_nutzt_schnappschuss(umgebung, monkeypatch):
    snapshot = {"KS_START_DIR": str(umgebung["zustand"])}
    with sk.einlass("ci", "probe", kind_von=("ci",)):
        monkeypatch.setenv("KS_START_DIR", str(umgebung["tmp"] / "anderer_ordner"))
        assert sk.vorfahr_halter_stellen(umgebung=snapshot) == ("ci",)
        assert sk.vorfahr_halter_stellen() == ()
        monkeypatch.setenv("KS_START_DIR", snapshot["KS_START_DIR"])


def test_vorfahr_halter_stellen_unlesbar(umgebung, monkeypatch):
    sk.anfragen("build", "3458")

    def unlesbar(self):
        raise sk.psutil.AccessDenied(self.pid)

    monkeypatch.setattr(sk.psutil.Process, "parents", unlesbar)
    with pytest.raises(sk.psutil.Error):
        sk.vorfahr_halter_stellen()


@pytest.mark.parametrize("reihe,eigene,wert,schwelle,letzter,jetzt,erwartet", [
    ([1], 1, 10.0, 50.0, None, 1000.0, (True, "frei")),
    ([1], 1, 80.0, 50.0, None, 1000.0, (False, "grenze")),
    ([1], 1, 50.0, 50.0, None, 1000.0, (False, "grenze")),  # "unter der Schwelle": strikt
    ([1], 1, None, 50.0, None, 1000.0, (False, "grenze")),
    ([1, 2], 2, 10.0, 50.0, None, 1000.0, (False, "nicht_vorne")),
    ([1], 1, 10.0, 50.0, 990.0, 1000.0, (True, "frei")),
    ([1], 1, 10.0, 80.0, 990.0, 1000.0, (True, "frei")),
    ([1], 1, 50.0, 80.0, 990.0, 1000.0, (False, "einschwingen")),
    ([1], 1, 50.0, 80.0, 925.0, 1000.0, (True, "frei")),
    ([1], 1, 80.0, 80.0, None, 1000.0, (False, "grenze")),
    ([1], 1, 10.0, 50.0, 900.0, 1000.0, (True, "frei")),
    ([1, 2], 2, 99.0, None, 999.0, 1000.0, (True, "beobachtung")),   # Beobachtungsmodus ignoriert alles
])
def test_entscheiden(reihe, eigene, wert, schwelle, letzter, jetzt, erwartet):
    e = sk.entscheiden(reihe, eigene, wert, schwelle, 75.0, letzter, jetzt, hub=32.4)
    assert (e.einlassen, e.grund) == erwartet


def test_hans_schwelle_und_gemessene_zeitwerte():  # GL-2d loest W7-A9 ab
    assert sk.SCHWELLE == 80.0
    assert sk.EINSCHWING_SEKUNDEN == 75.0
    assert sk.ZYKLUS_SEKUNDEN == 15.0


# --- Beobachtungsmodus (Beispiel 7) ---------------------------------------------------
def test_beobachtungsmodus_laesst_sofort_ein_und_haelt_die_cpu_fest(umgebung):
    start = time.monotonic()
    with sk.einlass("build", "ticket-1") as t:
        assert t.grund == "beobachtung" and t.cpu == MESSWERT_TEST and t.nr == 1
        assert "eingelassen" in _prom(umgebung)
        assert 'ks_start_eingelassen{stelle="build",set="ticket-1",runner=""} 1' in _prom(umgebung)
    assert time.monotonic() - start < 5
    log = _ereignisse(umgebung)
    assert len(log) == 1
    assert log[0]["stelle"] == "build" and log[0]["set"] == "ticket-1"
    assert log[0]["grund"] == "beobachtung" and log[0]["cpu_prozent"] == MESSWERT_TEST
    assert log[0]["wartezeit_sekunden"] < 5
    assert 'ks_start_eingelassen{stelle="build",set="",runner=""} 0' in _prom(umgebung)  # nach Freigabe weg
    zaehler = json.loads((umgebung["zustand"] / "zaehler.json").read_text(encoding="utf-8"))
    assert zaehler["einlass_total"] == {"build": {"beobachtung": 1}}


def test_unbekannte_stelle_wird_laut_abgelehnt(umgebung):
    with pytest.raises(ValueError):
        sk.anfragen("git_status", "x")


# --- Ausschalter und Fehlerwege ------------------------------------------------------------
def test_ausschalter_laeuft_laut_und_gezaehlt(umgebung, monkeypatch, capsys):
    monkeypatch.setenv("KS_START_KOORDINATION", "aus")
    t = sk.anfragen("gegencheck", "ticket-2")
    assert t.grund == "aus" and t.nr is None
    assert "aus" in capsys.readouterr().err
    assert _ereignisse(umgebung)[0]["grund"] == "aus"
    assert 'ks_start_einlass_total{stelle="gegencheck",grund="aus"} 1' in _prom(umgebung)


def test_ordnerfehler_laeuft_sofort_laut(umgebung, monkeypatch, capsys):
    blockade = umgebung["tmp"] / "datei"
    blockade.write_text("x", encoding="utf-8")
    monkeypatch.setenv("KS_START_DIR", str(blockade / "unter"))  # Ordner nicht anlegbar
    t = sk.anfragen("build", "ticket-3")
    assert t.grund == "fehler" and t.nr is None
    err = capsys.readouterr().err
    assert "fehler" in err and "nicht moeglich" in err


def test_sperrfehler_laeuft_sofort_laut(umgebung, monkeypatch, capsys):
    # GL-47 (T13): Naht heisst jetzt _sperre_erwerben_mit_grund; Bedeutung gleich (gestoerte Sperre).
    monkeypatch.setattr(sk.tor_metrik, "_sperre_erwerben_mit_grund",
                        lambda *a, **k: (None, sk.tor_metrik.SPERRE_GESTOERT))
    t = sk.anfragen("build", "ticket-4")
    assert t.grund == "fehler"
    assert "Sperre" in capsys.readouterr().err


def test_messung_unbekannt_wartet_laut_und_gezaehlt(umgebung, capsys, monkeypatch):
    werte = iter([None, None, 10.0])
    monkeypatch.setattr(sk.time, "sleep", lambda _: None)
    t = sk.anfragen("cli_adapter", "ticket-5", schwelle=50.0, messer=lambda: next(werte))
    assert t.grund == "frei" and t.cpu == 10.0
    assert "FEHLER messung" in capsys.readouterr().err
    assert _ereignisse(umgebung)[0]["warte_gruende"] == {"grenze": 2}
    fehler = [json.loads(z) for z in (umgebung["zustand"] / "fehler.jsonl").read_text().splitlines()]
    assert len([z for z in fehler if z["art"] == "messung"]) == 1
    assert sk.status()["fehler_total"]["messung"] == 1
    assert "messquelle" not in _ereignisse(umgebung)[0]  # reine Mess-Attrappe


def test_messausfall_protokolliert_beide_langen_gruende_vollstaendig(umgebung, monkeypatch, capsys):
    # Systemgrenze Messquellen ersetzen; anfragen, messen und Fehlerprotokoll bleiben echt.
    prom_grund = "Verbindung verweigert: " + "Prometheus nicht erreichbar; " * 20
    psutil_grund = "psutil kaputt: " + "Betriebssystem meldet Lesefehler; " * 20
    unbekannt = {"prozent": None, "quelle": "keine", "prometheus_prozent": None,
                 "grund_prometheus": prom_grund, "grund_psutil": psutil_grund}
    gesund = {"prozent": 10.0, "quelle": "prometheus", "prometheus_prozent": 10.0,
              "grund_prometheus": "", "grund_psutil": ""}
    befunde = iter([unbekannt, unbekannt, gesund])
    monkeypatch.setattr(lastsicht, "host_cpu_lesen", lambda: next(befunde))
    for name in ("_LETZTE_MESSQUELLE", "_LETZTE_PROMETHEUS_FEHLT", "_LETZTE_MESSGRUND"):
        monkeypatch.setattr(sk, name, getattr(sk, name))
    monkeypatch.setattr(sk.time, "sleep", lambda _: None)
    ticket = sk.anfragen("cli_adapter", "lange-messgruende", schwelle=50.0,
                         messer=umgebung["messen"])
    try:
        assert ticket.grund == "frei" and ticket.cpu == 10.0
    finally:
        sk.freigeben(ticket)
    fehler = [json.loads(z) for z in
              (umgebung["zustand"] / "fehler.jsonl").read_text(encoding="ascii").splitlines()]
    messfehler = [z for z in fehler if z["art"] == "messung"]
    assert len(messfehler) == 1
    assert messfehler[0]["text"] == f"Prometheus: {prom_grund}; psutil: {psutil_grund}"
    assert messfehler[0]["text"] in capsys.readouterr().err
    assert sk.status()["fehler_total"]["messung"] == 1
    ereignis = _ereignisse(umgebung)[0]
    assert ereignis["warte_gruende"] == {"grenze": 2}
    assert ereignis["messquelle"] == "prometheus"


def test_messen_liest_nur_host_cpu_lesen(monkeypatch, capsys):
    for name in ("_LETZTE_MESSQUELLE", "_LETZTE_PROMETHEUS_FEHLT", "_LETZTE_MESSGRUND"):
        monkeypatch.setattr(sk, name, getattr(sk, name))
    befund = {"prozent": 42.5, "quelle": "psutil", "prometheus_prozent": None,
              "grund_prometheus": "fehlt", "grund_psutil": ""}
    monkeypatch.setattr(lastsicht, "host_cpu_lesen", lambda: befund)
    assert sk.messen() == 42.5
    assert sk._LETZTE_MESSQUELLE == "psutil" and sk._LETZTE_PROMETHEUS_FEHLT
    assert "Prometheus ohne Wert, psutil 42.5 %" in capsys.readouterr().err
    befund.update(prozent=None, quelle="keine", grund_psutil="kaputt")
    assert sk.messen() is None
    assert sk._LETZTE_MESSGRUND == "Prometheus: fehlt; psutil: kaputt"


# --- Quelltext-Vertraege (Beispiele 3 und 5) ----------------------------------------------------
def test_quelltext_ohne_beenden_oder_signal():  # W7-A4
    text = QUELLE.read_text(encoding="utf-8").lower()
    for verboten in ("kill", "signal", "taskkill", "terminate"):
        assert verboten not in text, verboten


def test_quelltext_einzige_messquelle_host_cpu_lesen():  # W7-A6 / GL-12
    text = QUELLE.read_text(encoding="utf-8")
    assert text.count("lastsicht.host_cpu_lesen(") == 1
    for verboten in ("cpu_percent", "cpu_times", "virtual_memory", "9090", "/api/v1", "urlopen"):
        assert verboten not in text, verboten


# --- echte Prozesse: FIFO, Tod, Kind -------------------------------------------------------------------
KIND_CODE = """
import os, sys, time
sys.path.insert(0, sys.argv[4])
import startkoordination as s
name, cpu_file, frei_ordner = sys.argv[1:4]
def messer():
    try:
        return float(open(cpu_file).read())
    except ValueError:
        return None
t = s.anfragen("build", name, schwelle=50.0, einschwing=0.0, zyklus=0.1, messer=messer)
open(os.path.join(frei_ordner, "ein_" + name), "w").write(t.grund)
while not os.path.exists(os.path.join(frei_ordner, "frei_" + name)):
    time.sleep(0.05)
s.freigeben(t)
"""


class Teilnehmer:
    def __init__(self, env):
        self.env = env
        self.cpu = env["tmp"] / "cpu.txt"
        self.cpu.write_text("99", encoding="utf-8")
        self.signal_ordner = env["tmp"] / "signale"
        self.signal_ordner.mkdir()
        self.procs = {}

    def start(self, name, plaetze_danach):
        self.procs[name] = subprocess.Popen(
            [sys.executable, "-c", KIND_CODE, name, str(self.cpu), str(self.signal_ordner), str(SCRIPTS)],
            env=os.environ.copy(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            **verborgen_kwargs())
        _warte(lambda: len(list(self.env["zustand"].glob("nr_*.json"))) >= plaetze_danach,
               f"{name} hat Nummer gezogen")

    def eingelassen(self, name):
        return (self.signal_ordner / f"ein_{name}").exists()

    def freigeben(self, name):
        (self.signal_ordner / f"frei_{name}").write_text("x", encoding="utf-8")

    def aufraeumen(self):
        for p in self.procs.values():
            if p.poll() is None:
                p.kill()  # nur Test-Aufraeumen, nicht Produktcode
            p.wait()


@pytest.fixture
def teilnehmer(umgebung):
    t = Teilnehmer(umgebung)
    yield t
    t.aufraeumen()


def test_fifo_mit_echten_prozessen_und_sicht(umgebung, teilnehmer):  # Beispiel 2 (E1/E2-Teil)
    for i, n in enumerate(("a", "b", "c"), start=1):
        teilnehmer.start(n, i)
    time.sleep(0.5)
    assert not any(teilnehmer.eingelassen(n) for n in "abc")  # CPU 99 > 50: alle warten
    prom = _prom(umgebung)
    assert 'ks_start_wartend{stelle="build",set="a",runner=""} 1' in prom
    assert 'ks_start_wartend{stelle="build",set="c",runner=""} 1' in prom
    aelteste = float(re.search(r'ks_start_aeltester_wartender_sekunden\{stelle="build"\} ([0-9.]+)', prom).group(1))
    assert aelteste > 0
    teilnehmer.cpu.write_text("10", encoding="utf-8")
    _warte(lambda: all(teilnehmer.eingelassen(n) for n in "abc"), "alle eingelassen")
    log = [e for e in _ereignisse(umgebung) if e["grund"] == "frei"]
    assert [e["set"] for e in log] == ["a", "b", "c"]  # strikt FIFO
    assert all(e["cpu_prozent"] == 10.0 for e in log)
    assert 'ks_start_wartend{stelle="build",set="",runner=""} 0' in _prom(umgebung)  # Eintraege verschwunden
    for n in "abc":
        teilnehmer.freigeben(n)
    for p in teilnehmer.procs.values():
        p.wait(timeout=TEST_SCHUTZ_SEKUNDEN)  # Test-Schutz


def test_toter_wartender_verschwindet_ohne_zeitablauf(umgebung, teilnehmer):  # Beispiel 10, W7-A11
    teilnehmer.start("a", 1)
    teilnehmer.start("b", 2)
    pid_a = teilnehmer.procs["a"].pid
    teilnehmer.procs["a"].kill()  # Test beendet den Wartenden von aussen
    teilnehmer.procs["a"].wait()
    nr_a = umgebung["zustand"] / "nr_000001.json"
    _warte(lambda: not nr_a.exists(), f"Platz von {pid_a} verschwindet beim Pruefzyklus von b")
    assert not teilnehmer.eingelassen("b")  # b wartet weiter (CPU 99), kein Zeitablauf noetig
    teilnehmer.cpu.write_text("10", encoding="utf-8")
    _warte(lambda: teilnehmer.eingelassen("b"), "b rueckt auf")
    teilnehmer.freigeben("b")


def test_laufender_halter_wird_nicht_beruehrt(umgebung, teilnehmer):  # Beispiel 3
    teilnehmer.cpu.write_text("10", encoding="utf-8")
    teilnehmer.start("a", 1)
    _warte(lambda: teilnehmer.eingelassen("a"), "a eingelassen")
    teilnehmer.cpu.write_text("99", encoding="utf-8")
    teilnehmer.start("b", 2)
    time.sleep(0.5)
    assert teilnehmer.procs["a"].poll() is None  # Halter laeuft unveraendert weiter
    assert not teilnehmer.eingelassen("b")
    teilnehmer.freigeben("a")


KIND_VON_HALTER = """
import sys
sys.path.insert(0, sys.argv[1])
import startkoordination as s
t = s.anfragen("cli_adapter", "kind", schwelle=50.0, einschwing=75.0, zyklus=0.1, messer=lambda: 99.0)
print(t.grund, t.nr)
"""


def test_kind_eines_halters_fragt_nicht_erneut(umgebung):  # Beispiel 9, W7-A11
    with sk.einlass("build", "eltern") as halter:
        assert halter.nr is not None
        start = time.monotonic()
        ergebnis = subprocess.run([sys.executable, "-c", KIND_VON_HALTER, str(SCRIPTS)],
                                  env=os.environ.copy(), capture_output=True, text=True,
                                  timeout=TEST_SCHUTZ_SEKUNDEN, **verborgen_kwargs())  # Test-Schutz
        assert ergebnis.stdout.split() == ["kind", "None"], ergebnis.stderr
        assert time.monotonic() - start < TEST_SCHUTZ_SEKUNDEN
        assert len(list(umgebung["zustand"].glob("nr_*.json"))) == 1  # keine zweite Nummer
    assert len(_ereignisse(umgebung)) == 1  # kein Ereignis fuers Kind


# --- Textfile ---------------------------------------------------------------------------
def test_textfile_inhalt_ascii_lf_ohne_pid(umgebung):
    with sk.einlass("ci", "ticket-ü"):
        pass
    roh = (umgebung["export"] / sk.PROM_DATEI).read_bytes()
    roh.decode("ascii")
    assert b"\r" not in roh and roh.endswith(b"\n")
    text = roh.decode("ascii")
    for name in sk.METRIKEN:
        assert f"# TYPE {name} " in text
    assert 'stelle="helfer"' in text and 'stelle="landen"' in text  # alle Stellen mit 0
    assert not re.search(r"pid|cmd|befehl", text, re.I)
    assert not list(umgebung["export"].glob("*.tmp"))
    assert text.count("ks_start_einlass_total{") == len(sk.STELLEN) * len(sk.GRUENDE_EINLASS)


def test_prom_text_wartend_und_alter():
    eintraege = [
        {"nr": 1, "stelle": "build", "set": "S1", "zustand": "wartet", "eintritt": 900.0},
        {"nr": 2, "stelle": "build", "set": "S2", "zustand": "wartet", "eintritt": 950.0},
        {"nr": 3, "stelle": "ci", "set": "S3", "zustand": "eingelassen", "eintritt": 800.0},
    ]
    text = sk.prom_text(eintraege, {}, 1000.0)
    assert 'ks_start_wartend{stelle="build",set="S1",runner=""} 1' in text
    assert 'ks_start_wartend{stelle="build",set="S2",runner=""} 1' in text
    assert 'ks_start_eingelassen{stelle="ci",set="S3",runner=""} 1' in text
    assert 'ks_start_aeltester_wartender_sekunden{stelle="build"} 100.000' in text
    assert "ks_start_stand_zeitpunkt_seconds 1000.000" in text


def test_export_aus_ohne_textfile_variable(umgebung, monkeypatch, capsys):
    monkeypatch.delenv("KS_TOR_TEXTFILE_DIR")
    t = sk.anfragen("build", "ticket-6")
    assert t.grund == "beobachtung"
    err = capsys.readouterr().err
    assert "Export aus" in err and "KS_TOR_TEXTFILE_DIR" in err
    assert not list(umgebung["export"].iterdir())


def test_status_json(umgebung):
    with sk.einlass("landen", "ticket-7"):
        s = sk.status()
    assert s["modus"] == "beobachtung"
    assert s["halter"] and s["halter"][0]["stelle"] == "landen"
    assert s["export"].endswith(sk.PROM_DATEI)
    ergebnis = subprocess.run([sys.executable, str(SCRIPTS / "startkoordination.py"), "status", "--json"],
                              env=os.environ.copy(), capture_output=True, text=True,
                              timeout=TEST_SCHUTZ_SEKUNDEN, **verborgen_kwargs())  # Test-Schutz
    assert ergebnis.returncode == 0
    assert json.loads(ergebnis.stdout)["einlass_total"]["landen"]["beobachtung"] == 1


# --- Runde 1: Behebung der sechs bindenden Einwaende (Audit ticket-1669) ----------------------
def _fehler_summen(env):
    return sk._fehler_summen(env["zustand"])


def _unlink_nur_nummern_scheitert(monkeypatch):
    echt = Path.unlink

    def unlink(self, *a, **k):
        if self.name.startswith("nr_"):
            raise PermissionError("gesperrt")
        return echt(self, *a, **k)
    monkeypatch.setattr(Path, "unlink", unlink)


def test_r1_beobachtung_zieht_und_laesst_im_selben_sperrabschnitt_ein(umgebung, monkeypatch):
    """Einwand 1: nie eine Nummerndatei im Zustand 'wartet' im Beobachtungsmodus."""
    geschrieben = []
    echt = sk._atomar

    def spion(pfad, text, kodierung="ascii"):
        if Path(pfad).name.startswith("nr_"):
            geschrieben.append(json.loads(text)["zustand"])
        return echt(pfad, text, kodierung)
    monkeypatch.setattr(sk, "_atomar", spion)
    t = sk.anfragen("build", "ticket-r1", schwelle=None)
    assert t.grund == "beobachtung" and geschrieben == ["eingelassen"]


def test_r1_fehlerweg_raeumt_eigene_datei_ab_und_nummer_bleibt_verbraucht(umgebung, monkeypatch):
    """Einwand 2: Zaehler zuerst; scheitert danach etwas, bleibt keine eigene Datei stehen."""
    def kaputt(*a, **k):
        raise OSError("danach")
    monkeypatch.setattr(sk, "_exportieren", kaputt)
    t = sk.anfragen("build", "ticket-r2", schwelle=50.0, messer=lambda: 1.0)
    assert t.grund == "fehler"
    assert not list(umgebung["zustand"].glob("nr_*.json"))
    z = json.loads((umgebung["zustand"] / "zaehler.json").read_text(encoding="utf-8"))
    assert z["naechste_nr"] == 2  # Nummer 1 verbraucht, wird nicht erneut vergeben


def test_r1_zaehlerfehler_laesst_keine_datei_zurueck(umgebung, monkeypatch):
    def kaputt(verz, z):
        raise OSError("zaehler")
    monkeypatch.setattr(sk, "_zaehler_schreiben", kaputt)
    t = sk.anfragen("build", "ticket-r2b", schwelle=50.0, messer=lambda: 1.0)
    assert t.grund == "fehler" and not list(umgebung["zustand"].glob("nr_*.json"))
    assert _fehler_summen(umgebung)["sperre_ordner"] == 1


def test_r1_loeschfehler_toter_platz_ist_laut_und_gezaehlt(umgebung, monkeypatch, capsys):
    """Einwand 3a."""
    verz = umgebung["zustand"]
    verz.mkdir()
    (verz / "nr_000007.json").write_text(
        json.dumps({"nr": 7, "pid": 2 ** 22 + 12345, "start": 1.0, "zustand": "wartet",
                    "stelle": "build", "set": "x", "eintritt": 1.0}),
        encoding="utf-8")
    _unlink_nur_nummern_scheitert(monkeypatch)
    sk._bereinigen(verz)
    assert "FEHLER loeschen" in capsys.readouterr().err
    assert _fehler_summen(umgebung)["loeschen"] == 1


def test_r1_freigabefehler_ist_laut_und_gezaehlt(umgebung, monkeypatch, capsys):
    """Einwand 3b."""
    t = sk.anfragen("build", "ticket-r3", schwelle=50.0, messer=lambda: 1.0)
    assert t.nr is not None
    _unlink_nur_nummern_scheitert(monkeypatch)
    sk.freigeben(t)
    assert "FEHLER loeschen" in capsys.readouterr().err
    assert _fehler_summen(umgebung)["loeschen"] >= 1


def test_r1_unlesbare_nummerndatei_wird_nicht_uebersprungen(umgebung, capsys):
    """Einwand 4: kein Vorbeilassen; eigener Start laeuft mit Grund fehler, laut + gezaehlt."""
    verz = umgebung["zustand"]
    verz.mkdir()
    (verz / "nr_000001.json").write_text("{kaputt", encoding="utf-8")
    t = sk.anfragen("build", "ticket-r4", schwelle=50.0, messer=lambda: 1.0)
    assert t.grund == "fehler" and t.nr is None
    assert "nr_000001.json" in capsys.readouterr().err
    summen = _fehler_summen(umgebung)
    assert summen["nummer_unlesbar"] == 1 and summen["sperre_ordner"] == 0  # nicht doppelt


def test_r1_elternkettenfehler_ist_laut_gezaehlt_und_fail_open(umgebung, monkeypatch, capsys):
    """Einwand 5: psutil.Error bei parents() -> Fehlerweg, nicht still 'kein Kind'."""
    h = sk.anfragen("build", "ticket-r5a", schwelle=None)
    assert h.nr is not None

    def kaputt(self):
        raise sk.psutil.AccessDenied(1)
    monkeypatch.setattr(sk.psutil.Process, "parents", kaputt)
    t = sk.anfragen("build", "ticket-r5b", schwelle=None)
    assert t.grund == "fehler" and t.nr is None
    assert "FEHLER elternkette" in capsys.readouterr().err
    assert _fehler_summen(umgebung)["elternkette"] == 1


def test_r1_exportfehler_wird_gezaehlt(umgebung, monkeypatch, capsys):
    """Einwand 6."""
    echt = sk._atomar

    def kaputt(pfad, text, kodierung="ascii"):
        if Path(pfad).name == sk.PROM_DATEI:
            raise OSError("platte voll")
        return echt(pfad, text, kodierung)
    monkeypatch.setattr(sk, "_atomar", kaputt)
    t = sk.anfragen("build", "ticket-r6", schwelle=None)
    assert t.grund == "beobachtung"
    assert "FEHLER export" in capsys.readouterr().err
    assert _fehler_summen(umgebung)["export"] >= 1


def test_r1_sperrfehler_wird_gezaehlt_ohne_sperre(umgebung, monkeypatch):
    """Hinweis 2. Pruefer: lock-freie Fehlerzaehlung (Anhaengen) geht auch ohne Sperre."""
    # GL-47 (T13): Naht heisst jetzt _sperre_erwerben_mit_grund; Bedeutung gleich (gestoerte Sperre).
    monkeypatch.setattr(sk.tor_metrik, "_sperre_erwerben_mit_grund",
                        lambda *a, **k: (None, sk.tor_metrik.SPERRE_GESTOERT))
    t = sk.anfragen("build", "ticket-r7")
    assert t.grund == "fehler"
    assert _fehler_summen(umgebung)["sperre_ordner"] == 1


def test_r1_status_zeigt_fehlerzaehlung(umgebung):
    umgebung["zustand"].mkdir()
    sk._fehler_zaehlen(umgebung["zustand"], "export", "x")
    assert sk.status()["fehler_total"]["export"] == 1


# --- Runde 2: drei weitere bindende Einwaende (Audit ticket-1669) -----------------------------
def test_r2_zaehlerfehler_loescht_keine_fremde_datei(umgebung, monkeypatch):
    """Scheitert der Zaehler, wird nur die EIGENE (exklusiv angelegte, hoehere) Nummer abgeraeumt,
    nie die fremde Nummer 1 (Runde 4: die Nummer ist > jede vorhandene Datei)."""
    verz = umgebung["zustand"]
    verz.mkdir()
    fremd = verz / "nr_000001.json"
    fremd.write_text(json.dumps({"nr": 1, "pid": os.getpid(), "start": sk._ident()["start"],
                                 "zustand": "wartet", "stelle": "build", "set": "x",
                                 "eintritt": time.time()}), encoding="utf-8")
    geloescht = []
    monkeypatch.setattr(sk, "_eigene_datei_entfernen", lambda v, n: geloescht.append(n))

    def kaputt(v, z):
        raise OSError("zaehler")
    monkeypatch.setattr(sk, "_zaehler_schreiben", kaputt)
    t = sk.anfragen("build", "ticket-r2-1", schwelle=50.0, messer=lambda: 1.0)
    assert t.grund == "fehler" and geloescht == [2]
    assert fremd.exists()


def test_r2_aufraeumen_geschieht_unter_der_sperre(umgebung, monkeypatch):
    """Einwand 1: Abraeumen der eigenen Datei, solange die Sperre gehalten wird."""
    zustand = {"gesperrt": False, "beim_loeschen": None}
    echt = sk._gesperrt

    @sk.contextlib.contextmanager
    def spion(verz):
        with echt(verz):
            zustand["gesperrt"] = True
            try:
                yield
            finally:
                zustand["gesperrt"] = False
    monkeypatch.setattr(sk, "_gesperrt", spion)
    echt_entf = sk._eigene_datei_entfernen

    def entf(v, n):
        zustand["beim_loeschen"] = zustand["gesperrt"]
        return echt_entf(v, n)
    monkeypatch.setattr(sk, "_eigene_datei_entfernen", entf)

    def kaputt(*a, **k):
        raise OSError("danach")
    monkeypatch.setattr(sk, "_exportieren", kaputt)
    t = sk.anfragen("build", "ticket-r2-1b", schwelle=50.0, messer=lambda: 1.0)
    assert t.grund == "fehler" and zustand["beim_loeschen"] is True


def test_r2_psutil_fehler_bei_ident_ist_laut_gezaehlt_fail_open(umgebung, monkeypatch, capsys):
    """Einwand 2: psutil.Error bei der Prozessabfrage bricht den Start nicht ab."""
    def kaputt(pid=None):
        raise sk.psutil.AccessDenied(1)
    monkeypatch.setattr(sk, "_ident", kaputt)
    t = sk.anfragen("build", "ticket-r2-2", schwelle=None)
    assert t.grund == "fehler" and t.nr is None
    assert "FEHLER sperre_ordner" in capsys.readouterr().err
    assert _fehler_summen(umgebung)["sperre_ordner"] == 1
    assert not list(umgebung["zustand"].glob("nr_*.json"))


def test_r2_ungueltiges_exportziel_wird_gezaehlt(umgebung, monkeypatch, capsys):
    """Einwand 3: ungueltiges Ziel = laut UND gezaehlt; fehlende Variable nur laut."""
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", "relativ/pfad")
    t = sk.anfragen("build", "ticket-r2-3", schwelle=None)
    assert t.grund == "beobachtung"
    assert "ungueltig" in capsys.readouterr().err
    assert _fehler_summen(umgebung)["export"] == 1


def test_r2_fehlende_exportvariable_wird_nicht_als_fehler_gezaehlt(umgebung, monkeypatch):
    monkeypatch.delenv("KS_TOR_TEXTFILE_DIR")
    sk.anfragen("build", "ticket-r2-3b", schwelle=None)
    assert _fehler_summen(umgebung)["export"] == 0


# --- Runde 2 (Fortsetzung): CPU im Beobachtungs-Log, inhaltlich kaputte Dateien ----------------
def test_r2b_beobachtung_misst_ausserhalb_der_sperre_und_loggt_cpu(umgebung, monkeypatch):
    """Einwand 1: Einlass-Zeile traegt die gemessene CPU; die Lesung laeuft ohne gehaltene Sperre."""
    zustand = {"gesperrt": False, "beim_messen": None}
    echt = sk._gesperrt

    @sk.contextlib.contextmanager
    def spion(verz):
        with echt(verz):
            zustand["gesperrt"] = True
            try:
                yield
            finally:
                zustand["gesperrt"] = False
    monkeypatch.setattr(sk, "_gesperrt", spion)

    def messer():
        zustand["beim_messen"] = zustand["gesperrt"]
        return 33.0
    t = sk.anfragen("build", "ticket-r2b-1", schwelle=None, messer=messer)
    assert t.grund == "beobachtung" and t.cpu == 33.0 and t.wartezeit < 5
    assert zustand["beim_messen"] is False
    assert _ereignisse(umgebung)[0]["cpu_prozent"] == 33.0


def test_r2b_beobachtung_messung_unbekannt_ist_gezaehlt(umgebung):
    t = sk.anfragen("build", "ticket-r2b-2", schwelle=None, messer=lambda: None)
    assert t.grund == "messung_unbekannt" and t.nr is not None
    assert _ereignisse(umgebung)[0]["cpu_prozent"] is None
    assert 'ks_start_einlass_total{stelle="build",grund="messung_unbekannt"} 1' in _prom(umgebung)


KIND_OHNE_MESSUNG = """
import sys
sys.path.insert(0, sys.argv[1])
import startkoordination as s
def keine_messung():
    raise AssertionError("Kind darf nicht messen")
t = s.anfragen("cli_adapter", "kind", schwelle=None, messer=keine_messung)
print(t.grund, t.nr)
"""


def test_r2b_kind_misst_nicht(umgebung):
    with sk.einlass("build", "eltern") as halter:
        assert halter.nr is not None
        ergebnis = subprocess.run([sys.executable, "-c", KIND_OHNE_MESSUNG, str(SCRIPTS)],
                                  env=os.environ.copy(), capture_output=True, text=True,
                                  timeout=TEST_SCHUTZ_SEKUNDEN, **verborgen_kwargs())  # Test-Schutz
        assert ergebnis.stdout.split() == ["kind", "None"], ergebnis.stderr


@pytest.mark.parametrize("inhalt", ["[]", "null", "42", '{"nr": 1}', '{"nr": "x", "pid": 1, "start": 1.0}',
                                    '{"nr": 1, "pid": 1, "start": 1.0, "zustand": "wartet"}'])
def test_r2b_inhaltlich_kaputte_nummerndatei_ist_fehlerweg(umgebung, capsys, inhalt):
    """Einwand 2: gueltiges JSON, falsche Form -> laut, gezaehlt, Start laeuft (kein TypeError-Abbruch)."""
    verz = umgebung["zustand"]
    verz.mkdir()
    (verz / "nr_000001.json").write_text(inhalt, encoding="utf-8")
    t = sk.anfragen("build", "ticket-r2b-4", schwelle=None)
    assert t.grund == "fehler" and t.nr is None
    assert "nr_000001.json" in capsys.readouterr().err
    assert _fehler_summen(umgebung)["nummer_unlesbar"] == 1


@pytest.mark.parametrize("inhalt", ["[]", '{"naechste_nr": "x"}', '{"naechste_nr": null}',
                                    '{"naechste_nr": 3, "einlass_total": []}'])
def test_r2b_kaputter_zaehler_ist_fehlerweg(umgebung, capsys, inhalt):
    verz = umgebung["zustand"]
    verz.mkdir()
    (verz / "zaehler.json").write_text(inhalt, encoding="utf-8")
    t = sk.anfragen("build", "ticket-r2b-5", schwelle=None)
    assert t.grund == "fehler" and t.nr is None
    assert "FEHLER sperre_ordner" in capsys.readouterr().err
    assert _fehler_summen(umgebung)["sperre_ordner"] == 1


# --- Runde 3: volle Formpruefung an der Lese-Grenze (alle eigenen Dateien) ---------------
_GUT_NR = {"nr": 1, "pid": 1, "start": 1.0, "zustand": "wartet", "stelle": "build",
           "set": "s", "eintritt": 1.0}


def _nr_mit(**ueber):
    return json.dumps({**_GUT_NR, **ueber})


@pytest.mark.parametrize("inhalt", [
    '{"naechste_nr": 1, "einlass_total": {"build": []}}',               # verschachtelt: Liste statt Objekt
    '{"naechste_nr": 1, "einlass_total": {"build": {"frei": "x"}}}',     # Zaehler kein int
    '{"naechste_nr": 1, "einlass_total": {"build": {"frei": -1}}}',      # negativ
    '{"naechste_nr": 1, "einlass_total": {"build": {"frei": true}}}',    # bool
    # GL-47 (T13): Stelle "erfunden" mit gueltigem Namen wird ab GL-47 behalten (N3, Test T10);
    # der schaerfere Formfehler-Fall (Name ausserhalb des Musters) steht in test_startkoordination_gl47.py T11.
    '{"naechste_nr": 1, "einlass_total": {"build": 5}}',                 # Zahl statt Objekt
    '{"naechste_nr": 0, "einlass_total": {}}',                           # Nummer < 1
    '{"naechste_nr": 1, "letzter_einlass": NaN, "einlass_total": {}}',   # NaN
    '[]',                                                                # falscher Typ aussen
    '{"naechste_nr": 1}',                                                # einlass_total fehlt
])
def test_r3_zaehler_jede_kaputte_form_ist_fehlerweg(umgebung, capsys, inhalt):
    verz = umgebung["zustand"]
    verz.mkdir()
    (verz / "zaehler.json").write_text(inhalt, encoding="utf-8")
    t = sk.anfragen("build", "ticket-r3-z", schwelle=None)
    assert t.grund == "fehler" and t.nr is None
    assert "FEHLER sperre_ordner" in capsys.readouterr().err
    assert _fehler_summen(umgebung)["sperre_ordner"] == 1


@pytest.mark.parametrize("inhalt", [
    _nr_mit(stelle=["x"]),            # falscher Typ: Liste (nicht hashbar)
    _nr_mit(stelle="erfunden"),       # nicht aus der festen Menge
    _nr_mit(set=["s"]),
    _nr_mit(pid=[1]),
    _nr_mit(pid=10**30),              # keine gueltige Prozess-ID (sonst OverflowError in psutil)
    _nr_mit(pid=-5),
    _nr_mit(nr=[1]),
    _nr_mit(nr=True),
    _nr_mit(start="x"),
    _nr_mit(eintritt=None),
    _nr_mit(zustand=["wartet"]),
    "[]",
    '"text"',
])
def test_r3_nummerndatei_jede_kaputte_form_ist_fehlerweg(umgebung, capsys, inhalt):
    verz = umgebung["zustand"]
    verz.mkdir()
    (verz / "nr_000001.json").write_text(inhalt, encoding="utf-8")
    t = sk.anfragen("build", "ticket-r3-n", schwelle=None)
    assert t.grund == "fehler" and t.nr is None
    assert "nr_000001.json" in capsys.readouterr().err
    assert _fehler_summen(umgebung)["nummer_unlesbar"] == 1


@pytest.mark.parametrize("zeile", ['{"art": []}', '{"art": {"a": 1}}', "[]", "42", "kein json"])
def test_r3_fehlerzaehlerdatei_kaputte_zeile_bricht_status_nicht_ab(umgebung, capsys, zeile):
    verz = umgebung["zustand"]
    verz.mkdir()
    (verz / "fehler.jsonl").write_text(zeile + '\n{"art": "export"}\n', encoding="utf-8")
    s = sk.status()
    assert s["fehler_total"]["export"] == 1
    assert "nicht mitgez" in capsys.readouterr().err


def test_r3_gueltige_formen_werden_akzeptiert():
    sk._eintrag_pruefen(json.loads(_nr_mit()))
    sk._zaehler_pruefen({"naechste_nr": 5, "letzter_einlass": 1.5,
                         "einlass_total": {"build": {"frei": 2, "fehler": 0}}})


# --- Runde 4: Nummernvergabe ohne Ueberschreiben, Zahlen-Grenze ohne OverflowError ------------
def _lebender_fremder(verz, nr, zustand="eingelassen"):
    """Legt eine Nummern-Datei fuer einen echten, lebenden Fremdprozess an (kein Vorfahr des Tests)."""
    proc = subprocess.Popen([sys.executable, "-c", f"import time; time.sleep({TEST_SCHUTZ_SEKUNDEN})"],
                            **verborgen_kwargs())
    ident = sk._ident(proc.pid)
    inhalt = json.dumps({"nr": nr, "stelle": "build", "set": "halter", "zustand": zustand,
                         "eintritt": time.time(), **ident})
    pfad = verz / f"nr_{nr:06d}.json"
    pfad.write_text(inhalt, encoding="ascii")
    return proc, pfad, inhalt


@pytest.mark.parametrize("schwelle", [None, 1000.0])
def test_r4_fehlender_zaehler_ueberschreibt_keinen_lebenden_halter(umgebung, schwelle):
    verz = umgebung["zustand"]
    verz.mkdir()
    proc, pfad, inhalt = _lebender_fremder(verz, 1)
    try:
        assert not (verz / "zaehler.json").exists()  # Zaehler weg / nie da
        t = sk.anfragen("build", "ticket-r4", schwelle=schwelle, messer=lambda: 1.0, einschwing=0.0, zyklus=0.05)
        assert t.nr is not None and t.nr > 1
        assert pfad.read_text(encoding="ascii") == inhalt  # Halter-Datei unveraendert
        sk.freigeben(t, verz)
    finally:
        proc.kill()
        proc.wait()


def test_r4_zaehler_hinter_vorhandener_nummer_wird_uebersprungen(umgebung):
    verz = umgebung["zustand"]
    verz.mkdir()
    proc, pfad, inhalt = _lebender_fremder(verz, 5)
    (verz / "zaehler.json").write_text(
        json.dumps({"naechste_nr": 2, "letzter_einlass": None, "einlass_total": {}}), encoding="utf-8")
    try:
        t = sk.anfragen("build", "ticket-r4b", schwelle=None)
        assert t.nr > 5
        assert pfad.read_text(encoding="ascii") == inhalt
        assert json.loads((verz / "zaehler.json").read_text(encoding="utf-8"))["naechste_nr"] == t.nr + 1
    finally:
        proc.kill()
        proc.wait()


def test_r4_kollision_beim_anlegen_nimmt_naechste_nummer(umgebung, monkeypatch):
    """Taucht die Datei nach der Hoechst-Pruefung doch auf, wird sie nie ueberschrieben (open "x")."""
    verz = umgebung["zustand"]
    verz.mkdir()
    proc, pfad, inhalt = _lebender_fremder(verz, 1)
    monkeypatch.setattr(sk, "_hoechste_nr", lambda v: 0)  # blind fuer vorhandene Dateien
    try:
        t = sk.anfragen("build", "ticket-r4c", schwelle=None)
        assert t.nr == 2
        assert pfad.read_text(encoding="ascii") == inhalt
    finally:
        proc.kill()
        proc.wait()


@pytest.mark.parametrize("feld", ["start", "eintritt"])
def test_r4_riesiger_integer_in_nummerndatei_ist_valueerror_und_fehlerweg(umgebung, capsys, feld):
    with pytest.raises(ValueError):
        sk._eintrag_pruefen(json.loads(_nr_mit(**{feld: 10**400})))
    verz = umgebung["zustand"]
    verz.mkdir()
    (verz / "nr_000001.json").write_text(_nr_mit(**{feld: 10**400}), encoding="utf-8")
    t = sk.anfragen("build", "ticket-r4d", schwelle=None)
    assert t.grund == "fehler" and t.nr is None
    assert _fehler_summen(umgebung)["nummer_unlesbar"] == 1


@pytest.mark.parametrize("inhalt", [
    '{"naechste_nr": %d, "einlass_total": {}}' % 10**400,
    '{"naechste_nr": 1, "letzter_einlass": %d, "einlass_total": {}}' % 10**400,
    '{"naechste_nr": 1, "letzter_einlass": 1e400, "einlass_total": {}}',
    '{"naechste_nr": 1, "einlass_total": {"build": {"frei": %d}}}' % 10**400,
])
def test_r4_riesige_zahl_in_zaehlerdatei_ist_valueerror_und_fehlerweg(umgebung, capsys, inhalt):
    with pytest.raises(ValueError):
        sk._zaehler_pruefen(json.loads(inhalt))
    verz = umgebung["zustand"]
    verz.mkdir()
    (verz / "zaehler.json").write_text(inhalt, encoding="utf-8")
    t = sk.anfragen("build", "ticket-r4e", schwelle=None)
    assert t.grund == "fehler" and t.nr is None
    assert _fehler_summen(umgebung)["sperre_ordner"] == 1


def test_r4_zahl_grenzen():
    assert sk._zahl(1.5) and sk._zahl(0) and sk._zahl(sk.ZAHL_GRENZE)
    assert not sk._zahl(sk.ZAHL_GRENZE + 1)
    assert not sk._zahl(10**400) and not sk._zahl(-10**400)
    assert not sk._zahl(float("inf")) and not sk._zahl(float("nan")) and not sk._zahl(True)


def _ci_eintrag(nr, runner=None):
    e = {"nr": nr, "stelle": "ci", "set": "ticket-1670", "zustand": "eingelassen",
         "eintritt": 1.0, "eingelassen": 1.0, "pid": 1, "start": 1.0}
    if runner is not None:
        e["runner"] = runner
    return e


def test_prom_text_trennt_runner_je_zeile():
    import startkoordination as sk
    text = sk.prom_text([_ci_eintrag(1, "ks-pc"), _ci_eintrag(2, "ks-pc-2")], {}, 5.0)
    assert 'ks_start_eingelassen{stelle="ci",set="ticket-1670",runner="ks-pc"} 1' in text.splitlines()
    assert 'ks_start_eingelassen{stelle="ci",set="ticket-1670",runner="ks-pc-2"} 1' in text.splitlines()
    ohne = sk.prom_text([_ci_eintrag(3)], {}, 5.0)
    assert 'ks_start_eingelassen{stelle="ci",set="ticket-1670",runner=""} 1' in ohne.splitlines()
    assert 'ks_start_wartend{stelle="ci",set="",runner=""} 0' in ohne.splitlines()


def test_eintrag_pruefen_runner_optional_aber_text():
    import pytest
    import startkoordination as sk
    sk._eintrag_pruefen(_ci_eintrag(1))
    sk._eintrag_pruefen(_ci_eintrag(1, "ks-pc"))
    with pytest.raises(ValueError):
        sk._eintrag_pruefen(_ci_eintrag(1, 5))


def test_rang_t17_log_leser_mit_freigabe_und_altzeile(umgebung):
    with sk.einlass("build", "form2"):
        pass
    assert len(_ereignisse(umgebung)) == 1
    assert len(_ereignisse(umgebung, "freigabe")) == 1
    with (umgebung["zustand"] / "ereignisse.jsonl").open("a", encoding="utf-8") as fh:
        fh.write('{"grund": "beobachtung", "stelle": "build"}\n')
    assert len(_ereignisse(umgebung)) == 2


RANG_KIND_CODE = r'''
import sys, time
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0, sys.argv[1])
import startkoordination as s
stelle, basis = sys.argv[2], Path(sys.argv[3])
if sys.argv[4] == "lesekonflikt":
    echt_lesen = Path.read_text
    lesungen = {"rang_uhr.txt": 0, "rang_cpu.txt": 0}
    def lesen(pfad, *args, **kwargs):
        if pfad.parent == basis and pfad.name in lesungen:
            lesungen[pfad.name] += 1
            if lesungen[pfad.name] % 2 == 1:
                print("LESEKONFLIKT " + pfad.name, file=sys.stderr, flush=True)
                raise PermissionError("erzwungener Test-Lesekonflikt")
        return echt_lesen(pfad, *args, **kwargs)
    Path.read_text = lesen

def zahl(name):
    # Windows-Lesekonflikt beim Ersetzen: bis 200 Versuche mit 10 ms Pause
    # (2 s Test-Schutz, kein Produktwert), danach letzten Fehler laut werfen.
    for versuch in range(200):
        try:
            return float((basis / name).read_text(encoding="ascii"))
        except PermissionError:
            if versuch == 199:
                raise
            time.sleep(0.01)
s.time = SimpleNamespace(time=lambda: zahl("rang_uhr.txt"), sleep=lambda _: time.sleep(0.05))
t = s.anfragen(stelle, stelle, schwelle=80, messer=lambda: zahl("rang_cpu.txt"))
(basis / (stelle + ".ein")).write_text(str(t.nr), encoding="ascii")
while not (basis / "freigeben").exists():
    time.sleep(0.05)
s.freigeben(t)
'''


def test_rang_t12_bsp2_echte_prozesse_rang_und_pause(umgebung):
    """V1: zwei echte Konkurrenten sind das Pruefziel, keine ersetzbare CLI-Huelle.

    V3: gemeinsame Test-Uhr statt 75 s realer Pause; CPU bleibt nach Freigabe bei 65.
    60 s Schutz je Synchronisation aus TEST_SCHUTZ_SEKUNDEN, kein Produkt-Limit.
    """
    _rang_und_pause(umgebung, lesekonflikt=False)


def test_rang_lesekonflikt_beendet_testkind_nicht(umgebung):
    """V1: echte Testkinder pruefen denselben Rang-/Pause-Ablauf trotz Lesefehlern."""
    _rang_und_pause(umgebung, lesekonflikt=True)
    for stelle in ("build", "gegencheck"):
        err = (umgebung["tmp"] / f"{stelle}.stderr").read_text(encoding="utf-8")
        for name in ("rang_uhr.txt", "rang_cpu.txt"):
            assert f"LESEKONFLIKT {name}" in err, (stelle, name, err)


def _rang_und_pause(env, *, lesekonflikt):
    cpu = env["tmp"] / "rang_cpu.txt"
    uhr = env["tmp"] / "rang_uhr.txt"
    cpu.write_text("86", encoding="ascii")
    uhr.write_text("1000", encoding="ascii")
    procs, logs = {}, {}
    try:
        for stelle in ("build", "gegencheck"):
            log = env["tmp"] / f"{stelle}.stderr"
            logs[stelle] = log.open("w", encoding="utf-8")
            procs[stelle] = subprocess.Popen(
                [sys.executable, "-c", RANG_KIND_CODE, str(SCRIPTS), stelle, str(env["tmp"]),
                 "lesekonflikt" if lesekonflikt else "normal"],
                env=os.environ.copy(), stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=logs[stelle], **verborgen_kwargs())
            anzahl = len(procs)
            _warte(lambda: len(list(env["zustand"].glob("nr_*.json"))) == anzahl,
                   f"{stelle} zieht seine Nummer bei CPU 86")
        assert not (env["tmp"] / "build.ein").exists()
        assert not (env["tmp"] / "gegencheck.ein").exists()
        _warte(lambda: "Platz 2 (Rang 5)" in (env["tmp"] / "build.stderr").read_text(encoding="utf-8"),
               "Build sieht hoeheren Rang vor sich")
        sk._atomar(cpu, "65")
        _warte(lambda: (env["tmp"] / "gegencheck.ein").exists(), "Gegencheck startet zuerst")
        assert not (env["tmp"] / "build.ein").exists()  # Nah-Regel: Uhr noch 1000.
        _warte(lambda: "einschwingen" in (env["tmp"] / "build.stderr").read_text(encoding="utf-8"),
               "Build meldet Pause sichtbar nach Gegencheck")
        sk._atomar(uhr, "1075")
        _warte(lambda: (env["tmp"] / "build.ein").exists(), "Build startet am 75-s-Rand")
        (env["tmp"] / "freigeben").write_text("ja", encoding="ascii")
        for p in procs.values():
            assert p.wait(timeout=TEST_SCHUTZ_SEKUNDEN) == 0
        zeilen = _ereignisse(env)
        assert [z["stelle"] for z in zeilen] == ["gegencheck", "build"]
        assert [z["rang"] for z in zeilen] == [4, 5]
        assert [z["cpu_prozent"] for z in zeilen] == [65, 65]
        assert zeilen[-1]["wartezeit_sekunden"] == 75
        assert zeilen[-1]["vorgriff_summe_prozentpunkte"] == 0
        err = (env["tmp"] / "build.stderr").read_text(encoding="utf-8")
        assert "Platz 1 (Rang 5)" in err and "wartet auf Einlass" in err
    finally:
        for p in procs.values():
            if p.poll() is None:
                p.kill()  # nur eigene Testkinder, wie im Bestands-Teilnehmer.
            p.wait(timeout=TEST_SCHUTZ_SEKUNDEN)
        for log in logs.values():
            log.close()

# GL-12 (#2986): Messquelle ist host_cpu_lesen statt ressourcen_lesen; die drei alten Tests heissen jetzt test_messen_liest_nur_host_cpu_lesen, test_quelltext_einzige_messquelle_host_cpu_lesen, test_messung_unbekannt_wartet_laut_und_gezaehlt.
