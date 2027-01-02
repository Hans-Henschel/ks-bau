"""W18 (Ticket #2670): Herzschlag-Baumabbruch wertet den Job-Zustand statt taskkill-rc.

Vier abgenommene Beispiele (BAUPLAN_SYS-WACKLER-01.md, Ebene B, W18) plus ein
Startfehler-Zusatztest (Router-Klaerung zu Beispiel 4, W18-A2). Herkunft: Brief
"W18 Test-Schreiber", Schnittstelle "W18 - Schnittstelle (verbindlich)":
`herzschlag._job_anlegen`, `_job_aktiv`, `_im_job_starten`, `_job_ende_bestaetigen`;
taskkill bleibt `herzschlag.subprocess.run`.

Echte kurzlebige Kind-/Enkel-Prozesse wie `rohr_baum` aus test_herzschlag_dauer.py
(Werte AUFRUF_S/TOLERANZ_S/ATTRAPPE_S/AUFRAEUM_S von dort), nacheinander, kein Netz.
Fehler (taskkill-rc, Job-Abfrage, Zuweisung) werden eingespritzt, nicht per Last erzeugt.
Die Job-Mechanik gibt es nur unter Windows; dort stehen die Tests (skipif nach
Plattform, keine Umgehung). Auf dem Stand vor W18 fehlen die Namen: das Rot ist dann
ein AttributeError am monkeypatch mit raising=True oder das fehlende Verhalten.
"""
import json
import os
import subprocess
import sys
import time

import pytest

from _prozess import LEBT, TOT, griffe_bis_testende, halte

import herzschlag as hz
from start_hilfe import verborgen_kwargs

# Wert 2 s / 5 s / 12 s / 10 s: unveraendert aus tests/test_herzschlag_dauer.py.
AUFRUF_S = 2
TOLERANZ_S = 5
ATTRAPPE_S = 12
AUFRAEUM_S = 10
# Wert 2 s: Begruendung (V7/V8): kuerzt nur das Warten auf den ERWARTETEN Fehlschlag der
# Job-Bestaetigung (Produktwert 10 s), laesst die Pruefung selbst unberuehrt.
FRIST_FEHLSCHLAG_S = 2

pytestmark = [
    pytest.mark.schwer(
        warum_nicht_leichter="Job-Objekt und Prozessbaum-Abbruch brauchen echte Kind- und Enkelprozesse",
        zustaendig="ticket-2670",
    ),
]

nur_windows = pytest.mark.skipif(
    os.name != "nt", reason="Job-Objekt-Mechanik (W18) existiert nur unter Windows")


# ------------------------------------------------------------------ Gerüst

@pytest.fixture
def baum(tmp_path, monkeypatch):
    """Echtes Kind mit echtem Enkel (wie rohr_baum). Anders als dort wartet nichts im
    Popen-Ersatz (Start kann angehalten sein): die Bereitschaft wird erst im ersten
    p.wait abgewartet, also nach dem Fortsetzen. Zustandspruefungen bleiben am Griff."""
    skript = tmp_path / "rohr_offen.py"
    nummern = tmp_path / "nummern.json"
    bereit = tmp_path / "nummern_bereit"
    skript.write_text(
        "import json, os, subprocess, sys, time\n"
        "from pathlib import Path\n"
        "enkel = subprocess.Popen([sys.executable, '-c', "
        "'import time; time.sleep(%d)'], stdin=subprocess.DEVNULL)\n"
        "p = Path(sys.argv[1])\n"
        "p.write_text(json.dumps([os.getpid(), enkel.pid]))\n"
        "p.with_name('nummern_bereit').mkdir()\n"
        "time.sleep(%d)\n" % (ATTRAPPE_S, ATTRAPPE_S), encoding="utf-8")
    echt = subprocess.Popen
    griffe = []
    jobs = []

    def starten(befehl, *args, **kwargs):
        p = echt(befehl, *args, **kwargs)
        if str(skript) in befehl:
            warten = p.wait

            def zuerst_bereit(*a, **kw):
                p.wait = warten
                ende = time.monotonic() + AUFRUF_S + TOLERANZ_S
                while not bereit.is_dir():
                    assert time.monotonic() < ende, "Attrappe meldet ihre Prozesse nicht"
                    time.sleep(0.01)
                for pid in json.loads(nummern.read_text()):
                    griff = halte(pid)
                    griffe.append(griff)
                    assert griff.zustand() == LEBT, griff.meldung()
                return warten(*a, **kw)

            p.wait = zuerst_bereit
        return p

    with griffe_bis_testende():
        monkeypatch.setattr(subprocess, "Popen", starten)
        try:
            yield [sys.executable, str(skript), str(nummern)], griffe, jobs
        finally:
            for job in jobs:
                job.schliessen()          # KILL_ON_JOB_CLOSE raeumt Reste
            for griff in reversed(griffe):
                zustand = griff.zustand()
                assert zustand in (LEBT, TOT), griff.meldung()
                if zustand == LEBT:
                    if os.name == "nt":
                        subprocess.run(["taskkill", "/PID", str(griff.pid), "/T", "/F"],
                                       stdin=subprocess.DEVNULL, capture_output=True,
                                       timeout=AUFRAEUM_S, **verborgen_kwargs())
                    else:
                        assert griff.beenden(AUFRAEUM_S * 1000) == TOT, griff.meldung()


def _warten_bis_tot(griff):
    ende = time.monotonic() + TOLERANZ_S
    while griff.zustand() == LEBT and time.monotonic() < ende:
        time.sleep(0.01)
    return griff.zustand()


def _baum_tot(griffe):
    assert len(griffe) == 2
    ende = time.monotonic() + TOLERANZ_S
    while any(g.zustand() == LEBT for g in griffe) and time.monotonic() < ende:
        time.sleep(0.01)
    assert all(g.zustand() == TOT for g in griffe), [g.meldung() for g in griffe]


def _taskkill_einspritzen(injektion, rc=None, ausgabe=b"", wirft=None, durchreichen=False):
    """Ersetzt `herzschlag.subprocess.run` fuer taskkill. rc/Ausgabe kontrolliert, keine
    echte Beendigung (ausser durchreichen=True). Schreibt die Bytes in eine uebergebene
    Datei UND gibt sie zurueck, damit jede Lese-Bauart des Produkts passt."""
    echt = subprocess.run
    aufrufe = []

    def run(kommando, *args, **kwargs):
        if not (isinstance(kommando, (list, tuple)) and kommando and kommando[0] == "taskkill"):
            return echt(kommando, *args, **kwargs)
        aufrufe.append(list(kommando))
        if durchreichen:
            return echt(kommando, *args, **kwargs)
        if wirft is not None:
            raise wirft
        for kanal in ("stdout", "stderr"):
            ziel = kwargs.get(kanal)
            if hasattr(ziel, "write"):
                ziel.write(ausgabe)
                ziel.flush()
                break
        return subprocess.CompletedProcess(kommando, rc, stdout=ausgabe, stderr=b"")

    injektion.setattr(subprocess, "run", run)
    return aufrufe


class _JobErsatz:
    """Wrapper um ein ECHTES fenster_messen.Job: zuweisen/schliessen/_h werden
    durchgereicht; `beenden` ist wahlweise No-op oder wirft; `zuweisen` wirft wahlweise."""

    def __init__(self, echt, beenden="echt", zuweisen_fehler=None):
        self._echt = echt
        self._beenden = beenden
        self._zuweisen_fehler = zuweisen_fehler

    @property
    def _h(self):
        return self._echt._h

    def zuweisen(self, pid):
        if self._zuweisen_fehler is not None:
            raise self._zuweisen_fehler
        return self._echt.zuweisen(pid)

    def beenden(self):
        if self._beenden == "nop":
            return None
        if self._beenden == "wirft":
            raise OSError("Job beenden Testfehler")
        return self._echt.beenden()

    def schliessen(self):
        return self._echt.schliessen()

    def __getattr__(self, name):
        return getattr(self._echt, name)


def _job_einspritzen(monkeypatch, jobs, **kwargs):
    """Setzt `herzschlag._job_anlegen` (raising=True: Fehlen ist sichtbar rot)."""
    from fenster_messen import Job

    def anlegen():
        ersatz = _JobErsatz(Job(), **kwargs)
        jobs.append(ersatz)
        return ersatz

    monkeypatch.setattr(hz, "_job_anlegen", anlegen, raising=True)


# ------------------------------------------------------------------ Beispiel 1

@nur_windows
@pytest.mark.parametrize("ausgabe, marke", [
    ("ERFOLGREICH: Der Prozess mit PID 4711 (für den Test) wurde beendet.".encode("cp850"), "ERFOLGREICH"),
    (b"SUCCESS: The process with PID 4711 has been terminated.", "SUCCESS"),
], ids=["deutsch-cp850", "englisch"])
def test_w18_b1_rc_ungleich_null_job_leer_bleibt_zeitablauf(baum, monkeypatch, capsys, ausgabe, marke):
    # Fehler: heute gilt rc != 0 als gescheiterter Baumabbruch; der leere, bestaetigte Job
    # muss reichen. Echter Job, echtes beenden(); nur taskkill ist eingespritzt (rc 255).
    befehl, griffe, jobs = baum
    from fenster_messen import Job
    monkeypatch.setattr(hz, "_job_anlegen", lambda: (jobs.append(Job()) or jobs[-1]), raising=True)
    monkeypatch.setenv("KS_ORCA_BIN", json.dumps(befehl))
    monkeypatch.setattr(hz, "ORCA_SEKUNDEN", AUFRUF_S)
    with monkeypatch.context() as injektion:
        _taskkill_einspritzen(injektion, rc=255, ausgabe=ausgabe)
        grund = hz._orca_senden("test", "betreff", "koerper")
    assert grund == "orca ohne Antwort nach 2 s"
    assert "Prozessbaum-Abbruch scheitert" not in grund
    _baum_tot(griffe)
    zeilen = [z for z in capsys.readouterr().err.splitlines() if z.startswith("HINWEIS")]
    assert len(zeilen) == 1, zeilen
    assert "255" in zeilen[0] and marke in zeilen[0] and "Job leer" in zeilen[0], zeilen[0]


# ------------------------------------------------------------------ Beispiel 2

@nur_windows
def test_w18_b2_verwaister_nachkomme_lebt_bleibt_laut(baum, monkeypatch):
    # Fehler: ein lebender Nachkomme nach gescheitertem Job-Abbruch darf nie als beendet
    # gelten. beenden() ist No-op, taskkill rc 255 trifft nichts: echte _job_aktiv >= 1.
    befehl, griffe, jobs = baum
    _job_einspritzen(monkeypatch, jobs, beenden="nop")
    monkeypatch.setattr(hz, "AUFRAEUM_SEKUNDEN", FRIST_FEHLSCHLAG_S)
    with monkeypatch.context() as injektion:
        _taskkill_einspritzen(injektion, rc=255, ausgabe=b"FEHLER: Test")
        with pytest.raises(hz.HerzschlagFehler, match="Prozessbaum-Abbruch scheitert") as gefangen:
            hz._lauf(befehl, AUFRUF_S, "attrappe")
    text = str(gefangen.value)
    assert "255" in text and "aktiv" in text, text
    assert gefangen.value.sendegrund == text
    assert text != "attrappe ohne Antwort nach 2 s"
    # letzter Abbruchversuch am direkten Kind bleibt: Kind tot, Enkel (Waise) lebt noch
    assert _warten_bis_tot(griffe[0]) == TOT, griffe[0].meldung()
    # (Enkel-Zustand ist nicht geprueft: schliessen() im Produkt-finally darf ihn beenden)


# ------------------------------------------------------------------ Beispiel 3

@nur_windows
def test_w18_b3_taskkill_wirft_job_wird_trotzdem_beendet(baum, monkeypatch):
    # Fehler: heute bleibt der Enkel nach einem OSError von taskkill lebend
    # (test_lauf_baumabbruch_scheitert_laut). Neu: Job wird trotzdem beendet, Enkel tot.
    befehl, griffe, jobs = baum
    from fenster_messen import Job
    monkeypatch.setattr(hz, "_job_anlegen", lambda: (jobs.append(Job()) or jobs[-1]), raising=True)
    with monkeypatch.context() as injektion:
        _taskkill_einspritzen(injektion, wirft=OSError("taskkill Testfehler"))
        with pytest.raises(hz.HerzschlagFehler,
                           match="Prozessbaum-Abbruch scheitert: OSError: .* Testfehler") as gefangen:
            hz._lauf(befehl, AUFRUF_S, "attrappe")
    assert gefangen.value.sendegrund == str(gefangen.value)
    _baum_tot(griffe)


@nur_windows
def test_w18_b3_job_beenden_scheitert_bleibt_laut_kind_tot(baum, monkeypatch):
    # Fehler: scheitert auch das Job-Beenden, darf kein Erfolg gemeldet werden; der
    # letzte Abbruchversuch am direkten Kind (p.kill) bleibt erhalten.
    befehl, griffe, jobs = baum
    _job_einspritzen(monkeypatch, jobs, beenden="wirft")
    with monkeypatch.context() as injektion:
        _taskkill_einspritzen(injektion, wirft=OSError("taskkill Testfehler"))
        with pytest.raises(hz.HerzschlagFehler,
                           match="Prozessbaum-Abbruch scheitert: OSError: .* Testfehler") as gefangen:
            hz._lauf(befehl, AUFRUF_S, "attrappe")
    assert gefangen.value.sendegrund == str(gefangen.value)
    assert _warten_bis_tot(griffe[0]) == TOT, griffe[0].meldung()


# POSIX-Teil von Beispiel 3 (killpg-Fehler laut, Kind tot, Enkel lebt) prüft tests/test_herzschlag_dauer.py::test_lauf_baumabbruch_scheitert_laut im POSIX-Zweig; ein eigener Test hier wäre unter Windows nur übersprungen, und das Rot-vor-Grün-Tor (scripts/rot_vor_gruen.py) lässt in neuen Testdateien keine Übersprungenen zu.


# ------------------------------------------------------------------ Beispiel 4

@nur_windows
def test_w18_b4_job_abfrage_scheitert_bleibt_laut_mit_auskunftsgrund(baum, monkeypatch):
    # Fehler: ein beendetes direktes Kind (und real leerer Job) ist ohne bestaetigte
    # Abfrage kein Todesbeweis. Echtes beenden() toetet alles, nur die Abfrage wirft.
    befehl, griffe, jobs = baum
    from fenster_messen import Job
    monkeypatch.setattr(hz, "_job_anlegen", lambda: (jobs.append(Job()) or jobs[-1]), raising=True)

    def abfrage_scheitert(job):
        raise OSError("Abfrage Testfehler")

    monkeypatch.setattr(hz, "_job_aktiv", abfrage_scheitert, raising=True)
    monkeypatch.setattr(hz, "AUFRAEUM_SEKUNDEN", FRIST_FEHLSCHLAG_S)
    with monkeypatch.context() as injektion:
        _taskkill_einspritzen(injektion, rc=255, ausgabe=b"FEHLER: Test")
        with pytest.raises(hz.HerzschlagFehler, match="Prozessbaum-Abbruch scheitert") as gefangen:
            hz._lauf(befehl, AUFRUF_S, "attrappe")
    text = str(gefangen.value)
    assert "Abfrage Testfehler" in text and "255" in text, text
    assert gefangen.value.sendegrund == text


@nur_windows
def test_w18_b4_job_leer_aber_kind_lebt_ist_kein_beweis(baum, monkeypatch):
    # Fehler: "Job leer" allein (hier: Abfrage meldet 0) darf nicht reichen, solange das
    # direkte Kind nicht beendet ist (beenden() No-op, taskkill rc 255 trifft nichts).
    befehl, griffe, jobs = baum
    _job_einspritzen(monkeypatch, jobs, beenden="nop")
    monkeypatch.setattr(hz, "_job_aktiv", lambda job: 0, raising=True)
    monkeypatch.setattr(hz, "AUFRAEUM_SEKUNDEN", FRIST_FEHLSCHLAG_S)
    with monkeypatch.context() as injektion:
        _taskkill_einspritzen(injektion, rc=255, ausgabe=b"FEHLER: Test")
        with pytest.raises(hz.HerzschlagFehler, match="Prozessbaum-Abbruch scheitert") as gefangen:
            hz._lauf(befehl, AUFRUF_S, "attrappe")
    assert "255" in str(gefangen.value), str(gefangen.value)
    assert str(gefangen.value) != "attrappe ohne Antwort nach 2 s"


# ------------------------------------------- Startfehler (Klaerung zu Beispiel 4, A2)

@pytest.fixture
def angehaltenes_kind(tmp_path, monkeypatch):
    """Kind schreibt beim ERSTEN Lauf eine Marke; faengt jedes Popen-Objekt ein."""
    marke = tmp_path / "lief.txt"
    skript = tmp_path / "marke.py"
    skript.write_text("import sys, time\nfrom pathlib import Path\n"
                      "Path(sys.argv[1]).write_text('lief')\ntime.sleep(%d)\n" % ATTRAPPE_S,
                      encoding="utf-8")
    echt = subprocess.Popen
    kinder = []

    def starten(befehl, *args, **kwargs):
        p = echt(befehl, *args, **kwargs)
        if str(skript) in befehl:
            kinder.append(p)
        return p

    monkeypatch.setattr(subprocess, "Popen", starten)
    try:
        yield [sys.executable, str(skript), str(marke)], marke, kinder
    finally:
        for p in kinder:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=AUFRAEUM_S)


@nur_windows
def test_w18_startfehler_zuweisung_scheitert_kind_beendet_kein_normalstart(angehaltenes_kind, monkeypatch):
    # Fehler: scheitert die Job-Zuweisung, darf kein ungeschuetzter Normalstart laufen;
    # das angehaltene Kind wird beendet, der Fehler bleibt laut, kein taskkill.
    befehl, marke, kinder = angehaltenes_kind
    jobs = []
    _job_einspritzen(monkeypatch, jobs, zuweisen_fehler=OSError("Zuweisung Testfehler"))
    with monkeypatch.context() as injektion:
        aufrufe = _taskkill_einspritzen(injektion, durchreichen=True)
        with pytest.raises(hz.HerzschlagFehler, match=r"attrappe scheitert: OSError: .*Zuweisung Testfehler"):
            hz._lauf(befehl, AUFRUF_S, "attrappe")
    assert aufrufe == []
    assert len(kinder) == 1 and kinder[0].poll() is not None
    assert not marke.exists(), "Kind lief trotz gescheiterter Zuweisung"
    for job in jobs:
        job.schliessen()


@nur_windows
def test_w18_startfehler_fortsetzen_scheitert_kind_beendet(angehaltenes_kind, monkeypatch):
    # Fehler: scheitert das Fortsetzen (psutil resume), bleibt das Kind nicht angehalten
    # liegen und der Fehler bleibt laut.
    import psutil
    befehl, marke, kinder = angehaltenes_kind

    def fortsetzen_scheitert(self):
        raise OSError("Resume Testfehler")

    monkeypatch.setattr(psutil.Process, "resume", fortsetzen_scheitert)
    with monkeypatch.context() as injektion:
        aufrufe = _taskkill_einspritzen(injektion, durchreichen=True)
        with pytest.raises(hz.HerzschlagFehler, match=r"attrappe scheitert: OSError: .*Resume Testfehler"):
            hz._lauf(befehl, AUFRUF_S, "attrappe")
    assert aufrufe == []
    assert len(kinder) == 1 and kinder[0].poll() is not None
    assert not marke.exists(), "Kind lief trotz gescheitertem Fortsetzen"
