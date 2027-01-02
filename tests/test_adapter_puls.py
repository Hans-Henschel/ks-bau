#!/usr/bin/env python3
"""Nachweise fuer scripts/adapter_puls.py (W-NEU-ADAPTER-ZUSTAND-1, Etappe 1).

KEIN Test wartet in Echtzeit auf eine Schwelle: die Zeit kommt ueber einen
injizierten Zeitgeber (`Uhr`), damit "900 s Stille" in Millisekunden pruefbar
ist. Die Fixture-Tests raffen die archivierte Zeitachse zusaetzlich per
`--raffung`, laufen also im Sekundenbruchteil.
"""
import json
from contextlib import contextmanager
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet echte Kindprozesse (subprocess/git bzw. Import einer solchen Testdatei); geprueft wird das Verhalten ueber diese Prozessgrenze. Marke nachgetragen, weil W-ABBAU-10 (#1008) die Datei nur fuer Pfad-Namen anfasst; Leichter-Machen ist nicht Teil dieses Tickets",
    zustaendig="SYS-SCHLANK-01 #1008",
)

_REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO / "scripts"))

import adapter_puls as ap  # noqa: E402
from scripts.start_hilfe import flags_verborgen  # noqa: E402

FIXTURES = _REPO / "tests" / "fixtures"

# Die belegte Zeile aus dem archivierten Mitschnitt (Massstab §3b).
LIMIT_ZEILE = ('timestamp=2026-07-24T21:03:39.700Z level=ERROR run=4f301276 '
               'message="stream error" providerID=openai modelID=gpt-5.6-sol '
               'error.error="AI_RetryError: Failed after 3 attempts. Last error: '
               'The usage limit has been reached"')

# ⚠ ATTRAPPE — es existiert im Repo kein belegtes transientes Fehlermuster
# (siehe Beleg-Luecke im Modul-Docstring von adapter_puls). Fuer den Nachweis des
# MECHANISMUS wird darum eine eigene Tabelle injiziert, statt ein Muster in die
# Produktiv-Tabelle zu erfinden.
TRANSIENT_ZEILE = ('timestamp=2026-07-24T21:04:00.000Z level=ERROR '
                   'error.error="AI_APICallError: 503 upstream overloaded"')

SIGNALE_MIT_TRANSIENT = ap.SIGNALE + (
    (r"503 upstream overloaded", "ueberlast", ap.KLASSE_TRANSIENT,
     "ATTRAPPE (Test) — kein belegtes Muster"),
)


class Uhr:
    """Injizierbarer Zeitgeber. `tick(s)` springt vorwaerts, ohne zu warten."""

    def __init__(self, t=1000.0):
        self.t = float(t)

    def __call__(self):
        return self.t

    def tick(self, sekunden):
        self.t += float(sekunden)


def _puls(uhr=None, **kw):
    kw.setdefault("time_fn", uhr or Uhr())
    return ap.Puls(**kw)


def _bleibend_grund_code():
    return [e[1] for e in ap.SIGNALE if e[2] == ap.KLASSE_BLEIBEND][0]


def _ohne_anbieter_merkmale(zeile):
    for merkmal in ap._ANBIETER_KANAL:
        zeile = zeile.replace(merkmal, merkmal.replace("=", " = "))
    return zeile


# --------------------------------------------------------------------------- #
# Riegel 1 — Signal
# --------------------------------------------------------------------------- #

def test_signal_riegel_bleibend_greift_sofort_mit_benanntem_grund():
    """Der belegte Vorfall endet beim ERSTEN Treffer — mit Grund, nicht 'Timeout'."""
    p = _puls()
    assert p.pruefe() is None
    p.fuettere("stderr", LIMIT_ZEILE + "\n")
    t = p.pruefe()
    assert t is not None
    assert t.grund_code == "kontingent_erschoepft"
    assert t.klasse == ap.KLASSE_BLEIBEND
    assert t.riegel == "signal"
    assert "usage limit has been reached" in t.belegzeile
    # Der Grund heisst NICHT "Timeout" und kein Riegel hat die Gesamtdauer gelesen.
    assert "timeout" not in t.grund_code.lower()


def test_signal_riegel_greift_nicht_beim_ersten_transienten_treffer():
    """D2: kurz ueberlastet und danach weiterarbeiten ist gesund."""
    p = _puls(signale=SIGNALE_MIT_TRANSIENT)
    p.fuettere("stderr", TRANSIENT_ZEILE + "\n")
    assert p.pruefe() is None
    assert p.zustand() == ap.ZUSTAND_ARBEITET


def test_bleibende_absage_mit_anbieter_merkmalen_rastet_sofort():
    p = _puls()
    p.fuettere("stderr", LIMIT_ZEILE + "\n")
    t = p.pruefe()
    assert t is not None
    assert t.grund_code == _bleibend_grund_code()
    assert t.klasse == ap.KLASSE_BLEIBEND
    assert t.riegel == "signal"


def test_bleibende_absage_als_fliess_text_rastet_nicht():
    p = _puls(wiederholung_max=4)
    p.fuettere("stdout", "Diagnose: " + _ohne_anbieter_merkmale(LIMIT_ZEILE) + "\n")
    assert p.pruefe() is None
    assert p.zustand() == ap.ZUSTAND_ARBEITET


def test_bleibende_absage_als_protokollzeile_ohne_merkmale_rastet_nicht():
    p = _puls(wiederholung_max=4)
    p.fuettere("stderr", _ohne_anbieter_merkmale(LIMIT_ZEILE) + "\n")
    assert p.pruefe() is None
    assert p.zustand() == ap.ZUSTAND_ARBEITET


def test_zitierte_absage_mit_mitzitierten_merkmalen_rastet_weiterhin():
    p = _puls()
    p.fuettere("stdout", "> " + LIMIT_ZEILE + "\n")
    t = p.pruefe()
    assert t is not None
    assert t.grund_code == _bleibend_grund_code()
    assert t.riegel == "signal"


def test_uebersehene_absage_vor_erster_modellantwort_nutzt_anlauf_budget():
    uhr = Uhr()
    p = _puls(uhr=uhr, stille_max=ap.STILLE_MAX,
              anlauf_stille_max=ap.ANLAUF_STILLE_MAX)
    p.fuettere("stderr", _ohne_anbieter_merkmale(LIMIT_ZEILE) + "\n")
    assert p.pruefe() is None
    uhr.tick(max(ap.ANLAUF_STILLE_MAX, ap.STILLE_MAX) - 1.0)
    assert p.pruefe() is None
    uhr.tick(1.0)
    t = p.pruefe()
    assert t is not None
    assert t.grund_code == ap.GRUND_STILL
    assert t.riegel == "stille"
    assert "Anlauf" in t.belegzeile


def test_transienter_signal_eintrag_bleibt_unveraendert():
    p = _puls(signale=SIGNALE_MIT_TRANSIENT)
    p.fuettere("stdout", TRANSIENT_ZEILE + "\n")
    assert p.pruefe() is None
    assert p.zustand() == ap.ZUSTAND_ARBEITET


def test_stdout_wird_genauso_gefuettert_wie_stderr():
    p = _puls()
    p.fuettere("stdout", "hallo\n")
    p.fuettere("stderr", "welt\n")
    assert p.bytes_stdout == 6 and p.bytes_stderr == 5
    with pytest.raises(ValueError):
        p.fuettere("stdxyz", "x\n")


# --------------------------------------------------------------------------- #
# Riegel 2 — Wiederholung mit Fortschritts-Merkmal (Bau-Auflage A1)
# --------------------------------------------------------------------------- #

def test_endlos_laeufer_nur_transient_ohne_fortschritt_endet_als_kreist():
    """A1: der Fall, den nach D1+D2 sonst KEIN Riegel mehr faengt.

    Nur transiente Fehler, kein Fortschritt dazwischen, es fliessen Bytes, die
    Zeit-Notbremse ist aus. Er endet trotzdem — als `kreist`, mit benanntem
    Grund, und zwar erst an der HOEHEREN transienten Grenze.
    """
    p = _puls(signale=SIGNALE_MIT_TRANSIENT, wiederholung_max=4,
              wiederholung_transient_max=20)
    for i in range(19):
        p.fuettere("stderr", TRANSIENT_ZEILE + "\n")
        assert p.pruefe() is None, "zu frueh abgebrochen nach %d Runden" % (i + 1)
    p.fuettere("stderr", TRANSIENT_ZEILE + "\n")
    t = p.pruefe()
    assert t is not None
    assert t.grund_code == ap.GRUND_KREIST
    assert t.klasse == ap.KLASSE_TRANSIENT
    assert t.riegel == "wiederholung"
    assert p.zustand() == ap.ZUSTAND_BLOCKIERT


def test_gegenprobe_transient_mit_ANDEREM_fehler_dazwischen_laeuft_durch():
    """Fortschritt = ein ANDERER Fehler, nicht irgendeine harmlose Ausgabe.

    NACHGEZOGEN am 2026-07-28 (Gegencheck-Blocker F1). Vorher fuetterte dieser
    Test eine harmlose Fortschrittszeile zwischen die transienten Fehler und
    erwartete, dass sie den Zaehler zuruecksetzt.

    Das ist am echten Mitschnitt widerlegt: im gemessenen Vorfall
    (`MESSUNG_2026-07-24_gpt56sol_limit.log`) standen zwischen den ERROR-Zeilen
    durchgehend harmlose INFO-Zeilen — der Prozess war trotzdem krank. Wuerden
    harmlose Zeilen zuruecksetzen, haette der Riegel den ECHTEN Vorfall nie
    gefangen. Harmlose Ausgabe ist also KEIN Gesundheitsbeweis; sie wird fuer
    diesen Riegel schlicht ignoriert (weder gezaehlt noch zuruecksetzend).

    Was weiterhin als Fortschritt zaehlt: eine noch nie dagewesene FEHLER-
    Signatur — das Werkzeug scheitert an etwas Neuem statt sich im Kreis zu
    drehen. Genau das prueft dieser Test jetzt."""
    p = _puls(signale=SIGNALE_MIT_TRANSIENT, wiederholung_transient_max=20)
    for i in range(60):
        p.fuettere("stderr", TRANSIENT_ZEILE + "\n")
        # Meldungsform-Achse (Weg A): die Fortschritts-Zeile zaehlt nur als neue
        # Fehler-Signatur, wenn sie eine echte Werkzeug-Meldung ist (timestamp=
        # + level=ERROR). Die wachsende x-Kette haelt jede Runde eindeutig.
        p.fuettere("stderr",
                   'timestamp=2026-07-24T21:04:00.000Z level=ERROR '
                   'message="neuer eigener fehler nummer %s"\n' % ("x" * (i + 1)))
        assert p.pruefe() is None
    assert p.zustand() == ap.ZUSTAND_ARBEITET


def test_harmlose_zeile_dazwischen_setzt_den_zaehler_NICHT_zurueck():
    """Die Kern-Entscheidung des F1-Fixes, explizit abgesichert.

    Test-Luecke, die Gegencheck-Runde 3 benannt hat: das Verhalten folgte zwar
    aus dem Code, war aber nirgends direkt geprueft.

    Harmlose Zeilen werden vom Wiederholungs-Riegel IGNORIERT — weder gezaehlt
    noch zuruecksetzend. Wuerden sie zuruecksetzen, haette der Riegel den ECHTEN
    Vorfall nie gefangen: im archivierten Mitschnitt standen zwischen den
    ERROR-Zeilen durchgehend INFO-Zeilen. Genau das baut dieser Test nach."""
    uhr = Uhr()
    p = _puls(uhr=uhr, wiederholung_max=4, wiederholung_fenster_s=60.0)
    for i in range(3):
        uhr.tick(5.0)
        p.fuettere("stderr", 'timestamp=2026-07-24T21:03:39.700Z level=ERROR '
                             'message="immer derselbe wackler"\n')
        # dazwischen harmlose Ausgabe — wie im echten Mitschnitt
        p.fuettere("stderr", "level=INFO message=loading path=x%d\n" % i)
        p.fuettere("stdout", "fortschritt %d\n" % i)
        assert p.pruefe() is None
    uhr.tick(5.0)
    p.fuettere("stderr", 'timestamp=2026-07-24T21:03:39.700Z level=ERROR '
                         'message="immer derselbe wackler"\n')
    t = p.pruefe()
    assert t is not None and t.grund_code == ap.GRUND_KREIST, (
        "harmlose Zwischenzeilen haben den Zaehler zurueckgesetzt — dann waere "
        "der gemessene Vorfall nie gefangen worden")


def test_ai_retryerror_allein_ist_transient_nicht_bleibend():
    """Gegencheck-Befund (gpt-5.6-sol, 2026-07-28), korrigiert.

    `AI_RetryError: Failed after N attempts` sagt woertlich nur "nach N
    Versuchen gescheitert" — die Ursache steht erst im "Last error:"-Teil.
    Stand vorher als BLEIBEND mit dem Grund `kontingent_erschoepft` in der
    Tabelle: ein voruebergehender Netz-Wackler haette den Lauf SOFORT beendet,
    mit dem FALSCHEN Grund.

    Jetzt transient: er bricht nicht sofort ab. Der belegte Limit-Fall wird vom
    Eintrag `usage limit has been reached` gefangen — im selben Text."""
    p = _puls()
    p.fuettere("stderr", "level=ERROR AI_RetryError: Failed after 3 attempts. "
                         "Last error: connection reset\n")
    assert p.pruefe() is None, "ein Retry-Fehler ohne Limit-Text darf nicht sofort abbrechen"
    # Die belegte Limit-Zeile faengt weiterhin sofort.
    p2 = _puls()
    p2.fuettere("stderr", LIMIT_ZEILE + "\n")
    t = p2.pruefe()
    assert t is not None and t.grund_code == "kontingent_erschoepft"
    assert t.klasse == ap.KLASSE_BLEIBEND


def test_strg_c_beim_warten_killt_das_fremde_werkzeug():
    """Waisen-Schutz (Gegencheck-Folgepunkt Aufrufer-Runde, 2026-07-28).

    Bricht der WARTENDE Prozess ab -- Strg-C, KeyboardInterrupt --, lief das
    gestartete Fremd-CLI bisher unbeaufsichtigt WEITER und hielt sein
    Modell-Kontingent besetzt. Genau der Zustand, gegen den diese Welle gebaut
    wurde, nur eine Ebene hoeher.

    Geprueft wird beides: das Kind stirbt UND die Ausnahme wird
    durchgereicht (der Abbruch darf nicht verschluckt werden)."""
    gekillt = {"ja": False}

    class _Proc:
        def __init__(self):
            self.stdin = self.stdout = self.stderr = None
            self.returncode = None

        def poll(self):
            return None          # laeuft noch

        def kill(self):
            gekillt["ja"] = True

    def _schlaf(_):
        raise KeyboardInterrupt()

    with pytest.raises(KeyboardInterrupt):
        ap.warte_beobachtet(["egal"], "egal.json",
                            popen_fn=lambda *a, **kw: _Proc(),
                            sleep_fn=_schlaf)
    assert gekillt["ja"], "Fremd-Prozess lief nach dem Abbruch weiter (Waisenkind)"


def test_kill_fn_erlaubt_dem_aufrufer_einen_baum_kill():
    """Der Aufrufer darf einen eigenen Kill mitgeben.

    `panel_plan_dispatch` braucht das: es startet `cli_adapter`, das SEINERSEITS
    das Fremd-CLI startet -- ein Kill nur auf das direkte Kind liesse das
    Fremd-CLI verwaisen. Mit `kill_fn` wird der ganze Baum gekillt."""
    gerufen = {"eigener": False, "standard": False}

    class _Proc:
        def __init__(self):
            self.stdin = self.stdout = self.stderr = None
            self.returncode = None

        def poll(self):
            return None

        def kill(self):
            gerufen["standard"] = True

    def _schlaf(_):
        raise KeyboardInterrupt()

    def _eigener():
        gerufen["eigener"] = True

    with pytest.raises(KeyboardInterrupt):
        ap.warte_beobachtet(["egal"], "egal.json",
                            popen_fn=lambda *a, **kw: _Proc(),
                            sleep_fn=_schlaf, kill_fn=_eigener)
    assert gerufen["eigener"], "kill_fn des Aufrufers wurde nicht benutzt"
    assert not gerufen["standard"], "Standard-Kill lief zusaetzlich"


# --------------------------------------------------------------------------- #
# kill_baum — der FEHLSCHLAG-Pfad (Fix-Runde 3, Gegencheck-Blocker 2026-07-28).
#
# Bis Fix-Runde 3 gab `kill_baum` IMMER `True` zurueck: der `taskkill`-Rueckgabe-
# wert wurde nicht geprueft, und auf POSIX galt auch der reine `proc.kill()`-
# Rueckfall als gelungener Baum-Kill. Weil dieselbe Welle die harte Zeitgrenze
# entfernt hat (`DEFAULT_TIMEOUT` 0), fuehrt ein gescheiterter Kill seither in
# einen UNBEGRENZTEN Haenger — waehrend die Meldung "gekillt" behauptete.
#
# `plattform`/`run_fn`/`killpg_fn`/`getpgid_fn` sind Test-Naehte, damit alle vier
# Pfade auf JEDEM Betriebssystem laufen (sonst waeren die POSIX-Pfade auf der
# Windows-Maschine dieses Repos ungeprueft).
# `nachpruef_s=0` heisst "genau einmal pollen" — kein Test wartet in Echtzeit.
# --------------------------------------------------------------------------- #

class _KillProc:
    """Prozess-Attrappe mit `pid`/`kill`/`poll`.

    `stirbt_bei_kill=False` = der Prozess ueberlebt den Kill (genau der Fall,
    den die alte Fassung als Erfolg meldete)."""

    def __init__(self, stirbt_bei_kill=True, lebt=True, pid=4711):
        self.pid = pid
        self.stirbt_bei_kill = stirbt_bei_kill
        self._lebt = lebt
        self.kill_gerufen = 0

    def kill(self):
        self.kill_gerufen += 1
        if self.stirbt_bei_kill:
            self._lebt = False

    def poll(self):
        return None if self._lebt else -9


class _LaufErgebnis:
    def __init__(self, returncode, stderr=b""):
        self.returncode = returncode
        self.stderr = stderr
        self.stdout = b""


@contextmanager
def _echter_windows_baum(tmp_path, tiefe=1, selbst_ende=False, mit_job=True):
    """V1/H6: echte Baumgrenze; stdin ist ein Test-Steuerkanal, kein Terminal.

    Deckel 10 s: Aufbau/Abbau eines lokalen Python-Baums, kein Produktbudget.
    Die 60 s im Kind sind der ruhende Testreiz, keine Synchronisationswartezeit.
    """
    import prozess_kennung as pk
    from _prozess import LEBT, TOT, griffe_bis_testende, halte_kopie
    from _warten import warte_bis

    code = (
        "import subprocess,sys,time,os\n"
        "from pathlib import Path\n"
        "i,n=int(sys.argv[1]),int(sys.argv[2])\n"
        "c=None\n"
        "if i<n:\n"
        " c=subprocess.Popen([sys.executable,'-u','-c',sys.argv[5],str(i+1),"
        "str(n),sys.argv[3],sys.argv[4],sys.argv[5]],stdin=subprocess.PIPE,"
        # DETACHED_PROCESS verhindert eigene conhost-Mitglieder je Test-Nachkomme;
        # die Anzahl wird streng geprueft, nicht nachtraeglich gelockert (V7).
        "creationflags=subprocess.DETACHED_PROCESS)\n"
        "Path(sys.argv[3],str(i)).write_text(str(os.getpid()))\n"
        "if sys.argv[4]=='True':\n"
        " sys.stdin.read()\n"
        " if c is not None:\n"
        "  c.stdin.close()\n"
        "  c.wait(timeout=10)\n"
        "else:\n"
        " time.sleep(60)\n"
    )
    from scripts.job_messung import Job
    from scripts.fenster_messen import CREATE_SUSPENDED
    import psutil

    with griffe_bis_testende():
        job = Job.anlegen() if mit_job else None
        proc = None
        griffe = []
        try:
            proc = subprocess.Popen(
                [sys._base_executable, '-u', '-c', code, '0', str(tiefe),
                 str(tmp_path), str(selbst_ende), code], stdin=subprocess.PIPE,
                creationflags=flags_verborgen(CREATE_SUSPENDED if job is not None else 0))
            if job is not None:
                job.prozess_zuweisen(proc._handle)
                psutil.Process(proc.pid).resume()
            for i in range(tiefe + 1):
                pfad = tmp_path / str(i)
                warte_bis(lambda: pfad.exists() and pfad.stat().st_size > 0,
                          10, 'Baum meldet keine PID')
                nummer = int(pfad.read_text())
                handle = pk._win_handle(
                    nummer, pk._PROCESS_TERMINATE | pk._SYNCHRONIZE
                    | pk._PROCESS_QUERY_LIMITED_INFORMATION)
                assert handle, f'Kein Testgriff fuer PID {nummer}'
                try:
                    griff = halte_kopie(handle)
                finally:
                    pk._win_api()['k'].CloseHandle(handle)
                griffe.append(griff)
                assert griff.zustand() == LEBT, griff.meldung()
            yield proc, griffe, job
        finally:
            try:
                for griff in griffe:
                    assert griff.beenden(0) in (LEBT, TOT), griff.meldung()
                if proc is not None:
                    proc.kill()  # eigenes Popen-Handle, niemals nackte PID
                    for griff in griffe:
                        warte_bis(lambda g=griff: g.zustand() == TOT, 10, griff.meldung())
                    warte_bis(lambda: proc.poll() is not None, 10, 'Wurzel lebt')
                    proc.stdin.close()
            finally:
                if job is not None:
                    job.schliessen()


@pytest.mark.skipif(os.name != 'nt', reason='Windows-Job und Prozessgriffe')
def test_kill_baum_windows_rc255_job_leer_ist_bestaetigt(tmp_path):
    """Fehler: Selbst-Ende waehrend taskkill gilt trotz totem Baum als unbestaetigt.

    Naechster: test_kill_baum_windows_erfolg_wird_am_prozess_gegengeprueft;
    jener faengt nur rc=0, nicht den belegten Selbst-Ende-Wettlauf bei rc=255.
    """
    from _prozess import TOT
    from _warten import warte_bis

    with _echter_windows_baum(tmp_path, selbst_ende=True) as (proc, griffe, job):
        def taskkill(*args, **kwargs):
            proc.stdin.close()  # Baum endet selbst, innerhalb des taskkill-Aufrufs
            warte_bis(lambda: all(g.zustand() == TOT for g in griffe),
                      10, 'Selbst-Ende des Baums fehlt')
            return _LaufErgebnis(255, b'Von dieser Aufgabe wird momentan keine Instanz ausgefuehrt')

        # V7/V8: geprueft wird das Ergebnis, nicht die 0,5-s-Frist (der Job zaehlt Tote kurz weiter);
        # bei leerem Job kehrt kill_baum sofort zurueck.
        erg = ap.kill_baum(proc, run_fn=taskkill, job=job, nachpruef_s=10,
                           zusatz_pids=[griffe[-1].pid])
        assert erg.voll_bestaetigt, repr(erg)
        assert erg.weg == 'taskkill_rc_job_leer', repr(erg)
        assert erg.enkel_status == ap.ENKEL_ABGEDECKT
        assert all(g.zustand() == TOT for g in griffe)


@pytest.mark.skipif(os.name != 'nt', reason='Windows-Job und Prozessgriffe')
def test_kill_baum_windows_rc255_wurzel_lebt_noch_job_danach_leer(tmp_path):
    """Fehler: Nachkommen tot, Wurzel lebt bis proc.kill(), Job wird nicht nachgeprueft.

    Naechster: test_kill_baum_windows_rc255_job_leer_ist_bestaetigt;
    dort ist auch die Wurzel schon vor proc.kill() tot, hier noch nicht.
    V1/V4: echte Windows-Griffe und Job-Mitgliedschaft sind die gepruefte Grenze.
    """
    from _prozess import LEBT, TOT
    from _warten import warte_bis

    with _echter_windows_baum(tmp_path) as (proc, griffe, job):
        def taskkill(*args, **kwargs):
            griffe[-1].beenden(0)  # Einspritzer beendet nur den Nachkommen
            warte_bis(lambda: griffe[-1].zustand() == TOT,
                      10, 'Nachkomme lebt noch')
            assert griffe[0].zustand() == LEBT, griffe[0].meldung()
            assert proc.poll() is None
            return _LaufErgebnis(255)

        # V7/V8: geprueft wird das Ergebnis, nicht die 0,5-s-Frist (der Job zaehlt Tote kurz weiter);
        # bei leerem Job kehrt kill_baum sofort zurueck.
        erg = ap.kill_baum(proc, run_fn=taskkill, job=job, nachpruef_s=10)
        assert erg.voll_bestaetigt, repr(erg)
        assert erg.weg == 'taskkill_rc_job_leer', repr(erg)
        assert proc.poll() is not None
        assert all(g.zustand() == TOT for g in griffe)


@pytest.mark.skipif(os.name != 'nt', reason='Windows-Job und Prozessgriffe')
@pytest.mark.parametrize('tiefe', [1, 2])
def test_kill_baum_windows_rc255_lebender_nachkomme_bleibt_unbestaetigt(tmp_path, tiefe):
    """Fehler: rc!=0 pauschal verziehen; Enkel hinter totem Zwischenprozess lebt.

    Naechster: test_kill_baum_windows_rc0_aber_kind_lebt_ist_kein_erfolg;
    jener sieht nur das direkte Kind, nicht lebende Nachkommen hinter toten Eltern.
    """
    from _prozess import LEBT, TOT
    from _warten import warte_bis

    with _echter_windows_baum(tmp_path, tiefe=tiefe) as (proc, griffe, job):
        if tiefe == 2:
            griffe[1].beenden(0)
            warte_bis(lambda: griffe[1].zustand() == TOT, 10, griffe[1].meldung())
            # Schon VOR kill_baum verwaist; kein Listen-Nachweis kann ihn garantieren.
        def taskkill(*args, **kwargs):
            for griff in griffe[:-1]:
                griff.beenden(0)
            warte_bis(lambda: all(g.zustand() == TOT for g in griffe[:-1]),
                      10, 'Zwischenprozesse leben')
            assert griffe[-1].zustand() == LEBT
            # Der Job zaehlt Tote kurz weiter: erst abwarten, bis er sie abgemeldet hat (10 s wie oben).
            warte_bis(lambda: job.lebende_prozesse() == 1, 10, 'Job meldet Tote nicht ab')
            return _LaufErgebnis(255)

        erg = ap.kill_baum(proc, run_fn=taskkill, job=job)
        assert not erg.voll_bestaetigt, repr(erg)
        assert erg.weg == 'taskkill_rc', repr(erg)
        assert '1 lebende Prozesse' in erg.grund, erg.grund
        assert griffe[-1].zustand() == LEBT, griffe[-1].meldung()


@pytest.mark.skipif(os.name != 'nt', reason='Windows-Job und Prozessgriffe')
@pytest.mark.parametrize('fehler', ['kein_job', 'abfrage'])
def test_kill_baum_windows_rc255_ohne_job_nachweis_bleibt_unbestaetigt(tmp_path, monkeypatch, fehler):
    """Fehler: fehlender Job oder gescheiterte Abfrage gilt als leerer Baum.

    Naechster: test_kill_baum_windows_taskkill_gescheitert_meldet_nicht_bestaetigt;
    jener nutzt eine Attrappe, hier ist der echte Baum schon tot und kein Beweis da.
    """
    from scripts.job_messung import MessFehler
    from _prozess import TOT
    from _warten import warte_bis

    with _echter_windows_baum(tmp_path, selbst_ende=True,
                              mit_job=fehler != 'kein_job') as (proc, griffe, job):
        if fehler == 'abfrage':
            def kaputt(*args):
                raise MessFehler('Job-Abfrage absichtlich nicht lesbar')
            monkeypatch.setattr(job, '_abfragen', kaputt)

        def taskkill(*args, **kwargs):
            proc.stdin.close()
            warte_bis(lambda: all(g.zustand() == TOT for g in griffe),
                      10, 'Baum lebt')
            return _LaufErgebnis(255)

        # Ohne Job auch gegen Runde 1 ausfuehrbar: prueft Verhalten, nicht Signatur.
        kw = {} if job is None else {'job': job}
        erg = ap.kill_baum(proc, run_fn=taskkill, **kw)
        assert not erg.voll_bestaetigt, repr(erg)
        assert erg.weg == 'taskkill_rc'
        assert all(g.zustand() == TOT for g in griffe)


def test_kill_baum_windows_taskkill_gescheitert_meldet_nicht_bestaetigt():
    """(1) `taskkill` gibt rc != 0 OHNE belegtes Baum-Ende -> NICHT bestaetigt;
    `proc.kill()` wird nachgeschoben, damit der wartende Aufrufer freikommt.

    Der Haenger ist der schlimmere Schaden als der Zombie: der Aufrufer sitzt
    sonst ohne Zeitgrenze in `shutdown(wait=True)` fest.
    ZAHN-PROBE 2026-07-28 (alte Fassung: `subprocess.run(...)` ohne Auswertung,
    danach `return True`): ROT — sie meldet Erfolg und schiebt nichts nach.
    """
    proc = _KillProc()
    erg = ap.kill_baum(proc, nachpruef_s=0, plattform="nt",
                       run_fn=lambda *a, **kw: _LaufErgebnis(
                           1, b"FEHLER: Zugriff verweigert"))
    assert not erg, "gescheiterter taskkill wurde als Erfolg gemeldet"
    assert erg.baum is False and erg.weg == "taskkill_rc", repr(erg)
    assert proc.kill_gerufen == 1, "proc.kill() wurde NICHT nachgeschoben"
    assert erg.bestaetigt is True, ("das direkte Kind ist tot -> der Aufrufer "
                                    "kommt frei; nur der BAUM bleibt unbelegt")
    assert "Zugriff verweigert" in erg.grund, erg.grund
    assert "Nachkommen UNBEKANNT" in erg.grund, erg.grund
    assert "NICHT bestaetigt" in erg.text(), erg.text()


def test_kill_baum_windows_erfolg_wird_am_prozess_gegengeprueft():
    """(2) rc == 0 UND `poll()` liefert einen Code -> voll bestaetigt.

    ⚠ WAECHTER fuer den Erfolgsfall: die alte Fassung war hier auch "gruen"
    (sie gab immer True). Der Zahn sitzt im Gegenstueck darunter.

    UMGEBAUT in Fix-Runde 4: die Attrappe war frueher schon VOR dem Aufruf tot
    (`proc._lebt = False`) und der Test erwartete trotzdem ein `taskkill` —
    also genau der gefaehrliche Fall aus Blocker 3 als Erfolgstest. Jetzt lebt
    sie beim Aufruf, und `taskkill` selbst laesst sie sterben (run_fn-Seite).
    """
    proc = _KillProc()

    def _taskkill(*a, **kw):
        proc._lebt = False                  # taskkill wirkt WAEHREND des Laufs
        return _LaufErgebnis(0)

    erg = ap.kill_baum(proc, nachpruef_s=0, plattform="nt", run_fn=_taskkill)
    assert erg and erg.voll_bestaetigt, repr(erg)
    assert erg.weg == "taskkill_baum" and erg.baum is True, repr(erg)
    assert proc.kill_gerufen == 0, "im Erfolgsfall wird nichts nachgeschoben"
    assert "bestaetigt tot" in erg.text(), erg.text()


def test_kill_baum_ruft_taskkill_NICHT_mit_der_pid_eines_toten_prozesses():
    """(2c) BLOCKER 3, Fix-Runde 4: bereits toter Prozess -> KEIN `taskkill`.

    Stirbt der Prozess zwischen dem letzten Blick und dem Abbruch und Windows
    hat seine PID neu vergeben, killt `taskkill /T /F /PID` einen FREMDEN,
    gesunden Prozessbaum — und `poll()` am alten Handle quittiert den Fehlkill
    danach brav als Erfolg. Deshalb wird VOR jedem PID-basierten Kill gepollt;
    ist der Prozess schon weg, geht die PID nirgends mehr hin.

    Das Ergebnis heisst "war schon weg", nicht "gekillt": das direkte Kind ist
    bestaetigt tot (`bestaetigt=True`), ein Baum-Kommando lief aber nicht
    (`baum=False`).

    ZAHN-PROBE 2026-07-28 (den `poll()`-Vorcheck in `_kill_direkt`
    auskommentiert): ROT — `taskkill` wird mit PID 4711 gerufen und das
    Ergebnis meldet `taskkill_baum`.
    """
    proc = _KillProc(lebt=False)            # schon tot, bevor irgendwer killt
    gerufen = []

    def _taskkill(argv, **kw):
        gerufen.append(argv)
        return _LaufErgebnis(0)

    erg = ap.kill_baum(proc, nachpruef_s=0, plattform="nt", run_fn=_taskkill)
    assert gerufen == [], ("taskkill wurde mit einer moeglicherweise neu "
                           "vergebenen PID gerufen: %r" % gerufen)
    assert erg.weg == "war_schon_weg", repr(erg)
    assert erg.bestaetigt is True and erg.baum is False, repr(erg)
    assert not erg, "'war schon weg' ist kein bestaetigter Baum-Kill"
    assert proc.kill_gerufen == 0, "auch proc.kill() ist hier unnoetig"
    assert "bereits beendet" in erg.grund, erg.grund

    # POSIX derselbe Grundsatz: kein killpg auf eine tote PID.
    tot = _KillProc(lebt=False)

    def _killpg(pgid, sig):
        raise AssertionError("killpg auf eine bereits tote PID")

    erg2 = ap.kill_baum(tot, nachpruef_s=0, plattform="posix",
                        killpg_fn=_killpg,
                        getpgid_fn=lambda pid: 900 if pid else 1)
    assert erg2.weg == "war_schon_weg", repr(erg2)


def test_kill_baum_windows_rc0_aber_kind_lebt_ist_kein_erfolg():
    """(2b) `taskkill` meldet rc == 0, das Kind lebt danach trotzdem weiter.

    Genau das kann die reine rc-Pruefung nicht sehen — deshalb die Gegenprobe
    per `poll()`.
    ZAHN-PROBE 2026-07-28 (Gegenprobe entfernt, nur rc geprueft): ROT.
    """
    proc = _KillProc(stirbt_bei_kill=False)
    erg = ap.kill_baum(proc, nachpruef_s=0, plattform="nt",
                       run_fn=lambda *a, **kw: _LaufErgebnis(0))
    assert not erg, repr(erg)
    assert erg.weg == "taskkill_ohne_wirkung", repr(erg)
    assert erg.bestaetigt is False and erg.baum is False, repr(erg)
    assert proc.kill_gerufen == 1, "proc.kill() wurde nicht versucht"
    assert "lebt weiter" in erg.grund, erg.grund


def test_kill_baum_posix_killpg_trifft_die_gruppe_des_direkten_kindes():
    """(3a) POSIX: eigene Prozessgruppe -> `killpg` auf die Gruppe des DIREKTEN
    Kindes.

    ⚠ ETIKETT KORRIGIERT (Fix-Runde 4, Fund K1): dieser Test hiess
    "...ist_ein_echter_baum_kill" und galt als Beleg, dass der Baum wirklich
    faellt. Das ist er NICHT: die Attrappe hat gar keinen Enkel, geprueft wird
    allein der `killpg`-Aufruf auf die Gruppe des direkten Kindes. GENAU der
    reale Fehler — ein Enkel in EIGENER Session, den dieses `killpg`
    strukturell nie erreicht — blieb hier gruen. Der Fall steht jetzt im Test
    darunter.
    """
    proc = _KillProc()
    gesehen = {}

    def _killpg(pgid, sig):
        gesehen["pgid"] = pgid
        proc._lebt = False

    erg = ap.kill_baum(proc, nachpruef_s=0, plattform="posix",
                       killpg_fn=_killpg,
                       getpgid_fn=lambda pid: 900 if pid else 1)
    assert erg and erg.weg == "killpg_baum" and erg.baum is True, repr(erg)
    assert gesehen["pgid"] == 900, gesehen
    assert proc.kill_gerufen == 0, repr(proc.kill_gerufen)


def test_kill_baum_posix_enkel_in_eigener_session_wird_mitgekillt():
    """(3a2) BLOCKER 1, Fix-Runde 4 — der tragende Fund der Runde.

    Die Lage im Betrieb: der Aufrufer startet `cli_adapter` (direktes Kind,
    Gruppe 900). `cli_adapter` startet das Fremd-CLI mit
    `start_new_session=True` (`cli_adapter.py:327-333`) — der Enkel bekommt
    eine EIGENE Session/Gruppe, hier PID 5555 in Gruppe 5555. Ein `killpg(900)`
    erreicht ihn STRUKTURELL NIE. Er lief nach Strg-C weiter und verbrannte
    Kontingent, waehrend die Meldung "Prozessbaum bestaetigt tot" sagte.

    Genau diese Attrappe fehlte den bisherigen POSIX-Tests (Fund K1): sie
    hatten keinen Enkel, also konnte der Fehler nicht rot werden.

    ZAHN-PROBE 2026-07-28 (Fix zurueckgenommen: `zusatz_pids` in `kill_baum`
    ignoriert / `_zusatz_kill` nicht gerufen): ROT — 5555 wird nie gekillt und
    `enkel_status` bleibt `unbekannt`.
    """
    proc = _KillProc()                      # PID 4711, Gruppe 900
    enkel_pid = 5555                        # eigene Session -> pgid == pid
    getroffen = []

    def _killpg(pgid, sig):
        getroffen.append(pgid)
        if pgid == 900:
            proc._lebt = False

    def _getpgid(pid):
        if pid == 0:
            return 1                        # Gruppe des Aufrufers
        if pid == enkel_pid:
            return enkel_pid                # Gruppenfuehrer (start_new_session)
        return 900

    erg = ap.kill_baum(proc, nachpruef_s=0, plattform="posix",
                       killpg_fn=_killpg, getpgid_fn=_getpgid,
                       zusatz_pids=[enkel_pid])
    assert 900 in getroffen, getroffen
    assert enkel_pid in getroffen, ("die EIGENE Gruppe des Enkels wurde nicht "
                                    "gekillt: %r" % getroffen)
    assert erg.enkel_status == ap.ENKEL_GEKILLT, repr(erg)
    assert "5555" in erg.text(), erg.text()


def test_kill_baum_posix_enkel_pid_ohne_eigene_gruppe_wird_NICHT_gekillt():
    """(3a3) Gegenprobe zu (3a2): die Enkel-PID ist nicht Fuehrer ihrer Gruppe.

    Wer mit `start_new_session=True` gestartet wurde, IST Gruppenfuehrer
    (`pgid == pid`). Stimmt das nicht, wurde die PID sehr wahrscheinlich neu
    vergeben — dann wird NICHT gekillt (derselbe Grundsatz wie Blocker 3, nur
    mit dem einzigen Beleg, den POSIX ohne Prozess-Handle hergibt).
    """
    proc = _KillProc()
    getroffen = []

    def _killpg(pgid, sig):
        getroffen.append(pgid)
        if pgid == 900:
            proc._lebt = False

    def _getpgid(pid):
        if pid == 0:
            return 1
        if pid == 5555:
            return 4242                     # fremde Gruppe -> PID neu vergeben?
        return 900

    erg = ap.kill_baum(proc, nachpruef_s=0, plattform="posix",
                       killpg_fn=_killpg, getpgid_fn=_getpgid,
                       zusatz_pids=[5555])
    assert getroffen == [900], ("es wurde in eine fremde Gruppe gekillt: %r"
                                % getroffen)
    assert erg.enkel_status == ap.ENKEL_FEHLSCHLAG, repr(erg)
    assert "nicht Fuehrer" in erg.enkel_grund, erg.enkel_grund


def test_kill_baum_windows_enkel_ist_vom_baum_kommando_abgedeckt():
    """(3a4) Windows: `taskkill /T` laeuft die Eltern-Kind-Kette ab und
    adressiert den Enkel mit — es darf KEIN zweiter Kill auf dieselbe PID
    abgesetzt werden (Doppel-Kill-Risiko).

    Deshalb faellt der reale Fehler auf dieser Maschine nicht auf; er ist ein
    POSIX-Fehler.
    """
    proc = _KillProc()
    aufrufe = []

    def _taskkill(argv, **kw):
        aufrufe.append(list(argv))
        proc._lebt = False
        return _LaufErgebnis(0)

    erg = ap.kill_baum(proc, nachpruef_s=0, plattform="nt", run_fn=_taskkill,
                       zusatz_pids=[5555])
    assert len(aufrufe) == 1, ("zweiter Kill auf den Enkel abgesetzt: %r"
                               % aufrufe)
    assert "4711" in aufrufe[0] and "5555" not in aufrufe[0], aufrufe
    assert erg.enkel_status == ap.ENKEL_ABGEDECKT, repr(erg)


def test_kill_baum_ohne_enkel_pid_behauptet_nichts_ueber_den_enkel():
    """(3a5) Ist die Enkel-PID nicht bekannt (Puls noch leer, Lauf gerade
    gestartet), ist das kein Fehler — aber ein NICHT belegbarer Fall.

    Dann darf das Ergebnis erst recht nicht "Baum bestaetigt tot" heissen.
    """
    proc = _KillProc()

    def _taskkill(*a, **kw):
        proc._lebt = False
        return _LaufErgebnis(0)

    erg = ap.kill_baum(proc, nachpruef_s=0, plattform="nt", run_fn=_taskkill)
    assert erg.voll_bestaetigt, repr(erg)
    assert erg.enkel_status == ap.ENKEL_UNBEKANNT, repr(erg)
    assert "nicht einzeln quittiert" in erg.text(), erg.text()


def test_erfolgsmeldung_behauptet_keinen_bestaetigten_prozessbaum():
    """(3a6) BLOCKER 2, Fix-Runde 4 (beide Pruefer unabhaengig).

    Belegt ist: das Baum-Kommando lief und das DIREKTE Kind ist tot. Der Enkel
    ist ADRESSIERT, nicht quittiert — die `kill_baum`-Docstring sagt das selbst,
    die Meldung sagte "Prozessbaum bestaetigt tot" und widersprach ihr.

    ZAHN-PROBE 2026-07-28 (alter Wortlaut `"Prozessbaum bestaetigt tot (%s)"`
    wieder eingesetzt): ROT.
    """
    proc = _KillProc()

    def _taskkill(*a, **kw):
        proc._lebt = False
        return _LaufErgebnis(0)

    text = ap.kill_baum(proc, nachpruef_s=0, plattform="nt",
                        run_fn=_taskkill).text()
    assert "Prozessbaum bestaetigt tot" not in text, text
    assert "direktes Kind bestaetigt tot" in text, text
    assert "nicht einzeln quittiert" in text, text


def test_kill_baum_posix_fallback_ist_kein_baum_kill():
    """(3b) Das Kind haengt in der Prozessgruppe des AUFRUFERS: `killpg` waere
    Selbstmord, es bleibt beim direkten `proc.kill()`.

    Der Fallback ist KEIN Baum-Kill und wird auch nicht als solcher gemeldet —
    Enkel (das Fremd-CLI unter `cli_adapter`) ueberleben ihn.
    ZAHN-PROBE 2026-07-28 (alte Fassung: derselbe Zweig, danach `return True`):
    ROT — sie meldet den Fallback als gelungenen Baum-Kill.
    """
    proc = _KillProc()

    def _killpg(pgid, sig):                 # darf hier gar nicht gerufen werden
        raise AssertionError("killpg auf die EIGENE Gruppe = Selbstmord")

    erg = ap.kill_baum(proc, nachpruef_s=0, plattform="posix",
                       killpg_fn=_killpg, getpgid_fn=lambda pid: 42)
    assert not erg, "der Fallback wurde als Baum-Kill gemeldet"
    assert erg.baum is False and erg.weg == "direkt_fallback", repr(erg)
    assert erg.bestaetigt is True, "das direkte Kind ist tot"
    assert proc.kill_gerufen == 1, repr(proc.kill_gerufen)
    assert "prozessgruppe_kwargs" in erg.grund, erg.grund


def test_kill_baum_posix_killpg_wirft_faellt_zurueck_und_meldet_es():
    """(3c) `killpg` wirft (Rechte, Gruppe schon weg) -> Fallback + ehrliche
    Meldung statt stillem `return True`."""
    proc = _KillProc()

    def _killpg(pgid, sig):
        raise PermissionError("nicht erlaubt")

    erg = ap.kill_baum(proc, nachpruef_s=0, plattform="posix",
                       killpg_fn=_killpg,
                       getpgid_fn=lambda pid: 900 if pid else 1)
    assert not erg and erg.weg == "killpg_fehler", repr(erg)
    assert proc.kill_gerufen == 1, repr(proc.kill_gerufen)
    assert "PermissionError" in erg.grund, erg.grund


def test_kill_baum_ohne_prozess_und_ohne_wirkung_ist_niemals_wahr():
    """(4) Die beiden Rand-Faelle luegen ebenfalls nicht.

    `proc=None` -> kein Erfolg. Und ein Prozess, den auch `proc.kill()` nicht
    loswird, wird als "lebt weiter" gemeldet — DAS ist der Zustand, in dem der
    Aufrufer unbegrenzt haengt.
    """
    leer = ap.kill_baum(None)
    assert not leer and leer.weg == "kein_prozess", repr(leer)

    zaeh = _KillProc(stirbt_bei_kill=False)
    erg = ap.kill_baum(zaeh, nachpruef_s=0, plattform="nt",
                       run_fn=lambda *a, **kw: _LaufErgebnis(1))
    assert not erg and erg.bestaetigt is False, repr(erg)
    assert "lebt weiter" in erg.grund, erg.grund


def test_puls_traegt_die_fremd_pid_durch_die_datei():
    """(9) BLOCKER 1, Transportweg: die PID des Fremd-CLI reist ueber den
    BESTEHENDEN Kanal — die Puls-Datei — vom Adapter zum Aufrufer.

    Ohne diesen Weg kann der Killer den Enkel gar nicht erst adressieren.
    ZAHN-PROBE 2026-07-28 (Feld `fremd_pid` aus `Puls.als_dict` entfernt): ROT.
    """
    p = _puls()
    assert p.als_dict()["fremd_pid"] is None, "PID vor dem Start nicht leer"
    p.setze_fremd_pid(4711)
    ordner = tempfile.mkdtemp(prefix="pulspid_")
    pfad = os.path.join(ordner, "puls.json")
    try:
        assert ap.schreibe_puls(pfad, p)
        gelesen = ap.lies_puls(pfad)
        assert gelesen["fremd_pid"] == 4711, gelesen
        assert ap.puls_fremd_pid(gelesen) == 4711, gelesen
    finally:
        shutil.rmtree(ordner, ignore_errors=True)

    # TOLERANT wie der Rest des Puls-Lesens: Unsinn/Fehlen -> None, nie Absturz.
    for kaputt in (None, {}, {"fremd_pid": None}, {"fremd_pid": "abc"},
                   {"fremd_pid": 0}, {"fremd_pid": -3}):
        assert ap.puls_fremd_pid(kaputt) is None, kaputt


def test_cli_adapter_legt_die_fremd_pid_in_den_puls():
    """(10) ⚠ VERDRAHTUNGS-WAECHTER: `cli_adapter._spawn` meldet die PID des
    gestarteten Fremd-CLI an den Puls.

    Der Enkel-Kill haengt komplett daran; faellt diese eine Zeile weg, ist die
    ganze Kette wieder blind — und zwar still.
    ZAHN-PROBE 2026-07-28 (`puls.setze_fremd_pid(proc.pid)` entfernt): ROT.
    """
    import cli_adapter

    class _FakeStrom:
        def read(self, n):
            return b""

        def write(self, b):
            return len(b)

        def flush(self):
            pass

        def close(self):
            pass

    class _FakeProc:
        pid = 31337

        def __init__(self):
            self.stdin = _FakeStrom()
            self.stdout = _FakeStrom()
            self.stderr = _FakeStrom()
            self.returncode = 0

        def poll(self):
            return 0

    puls = ap.Puls()
    orig = cli_adapter.subprocess.Popen
    cli_adapter.subprocess.Popen = lambda *a, **kw: _FakeProc()
    try:
        cli_adapter._spawn(["egal"], "", 0, puls=puls)
    finally:
        cli_adapter.subprocess.Popen = orig
    assert puls.fremd_pid == 31337, puls.fremd_pid
    assert puls.als_dict()["fremd_pid"] == 31337


def test_anbieter_zeilen_vor_kanalbedingung():
    """LIVE gemessener Zweitvorfall, 2026-07-28.

    Waehrend der Gegencheck-Runde 4 lief auch Kimis Kontingent leer — mit einer
    ANDEREN Formulierung als OpenCode/OpenAI:
        OpenCode: "... The usage limit has been reached"
        Kimi:     "You've reached your usage limit for this billing cycle"
    Dieselbe Sache, andere Wortstellung. Das alte, enge Muster erkannte den
    Kimi-Fall NICHT — genau das Risiko, das der Sieger-Entwurf vorhergesagt
    hatte ("jeder neue Anbieter bringt seinen eigenen Wortlaut mit").

    Das Muster ist deshalb aus einem ECHTEN Vorfall gewachsen, nicht aus einer
    Annahme (Beleg: MESSUNG_2026-07-28_kimi_limit.log)."""
    signal = next(e for e in ap.SIGNALE if e[2] == ap.KLASSE_BLEIBEND)
    for zeile in ("Error: You've reached your usage limit for this billing cycle.",
                  'error.error="AI_RetryError: Failed after 3 attempts. '
                  'Last error: The usage limit has been reached"'):
        assert re.search(signal[0], zeile), zeile


def test_anbieter_merkmale_grenzen_nackte_formulierung_aus():
    """Die nackte Formulierung rastet NICHT mehr — der dokumentierte Preis.

    Was dieser Test festhaelt, ist kein Nebeneffekt, sondern die bewusste
    Verhaltensaenderung von SYS-PULS-KANAL-01 W2: Eine Anbieter-Absage OHNE die
    Kanal-Merkmale loest den Sofort-Abbruch nicht mehr aus. **Im isolierten Fall
    -- nur diese eine Zeile, keine begleitende Protokollzeile -- bleibt eine
    ECHTE Absage damit fuer den Signal-Riegel unsichtbar** und wird erst ueber
    den Stille-Riegel abgeraeumt: 900 s (15 min), wenn das Modell schon
    geantwortet hatte, sonst 1800 s (30 min) ueber das Anlauf-Budget. Der
    Kommentar an der Bedingung in `adapter_puls._klassifiziere` fuehrt denselben
    Preis; er wird hier nicht verschwiegen (Audit-Blocker, 2026-08-15).

    Entschaerft wird das im REALEN Fall, nicht im Test: Im Mitschnitt
    MESSUNG_2026-07-28_kimi_limit.log traf das Muster drei Zeilen (4, 5 und 6),
    davon trug Zeile 4 die Anbieter-Merkmale. Jener Lauf waere also weiterhin
    abgebrochen worden, nur ueber eine andere Zeile. Das ist ein Beleg fuer
    EINEN Anbieter -- kein Beweis, dass jede kuenftige Absage eine solche
    Begleitzeile mitbringt.
    """
    mit_anbietermerkmalen = LIMIT_ZEILE
    nackte_formulierung = (LIMIT_ZEILE.replace("level=ERROR", "level=INFO")
                            .replace("error.error=", "detail="))

    p = _puls()
    p.fuettere("stderr", mit_anbietermerkmalen + "\n")
    t = p.pruefe()
    assert t is not None and t.grund_code == "kontingent_erschoepft"

    p = _puls()
    p.fuettere("stderr", nackte_formulierung + "\n")
    assert p.pruefe() is None


def test_limit_muster_faengt_harmlose_erwaehnung_NICHT():
    """Gegenprobe: das erweiterte Muster darf nicht zu breit werden.

    Ein blosses "usage limit" haette auch "info: checking usage limits in docs"
    gefangen und einen gesunden Lauf sofort abgebrochen (nachgemessen, bevor es
    eingebaut wurde). Deshalb verlangt das Muster BEIDE Bestandteile in derselben
    Zeile: das Limit UND dass es erreicht ist."""
    for harmlos in ("info: checking usage limits in docs",
                    "debug: usage limit configured to 500",
                    "note: reached step 3 of 5"):
        p = _puls()
        p.fuettere("stderr", harmlos + "\n")
        assert p.pruefe() is None, "harmlose Erwaehnung als Limit gedeutet: %s" % harmlos


def test_gesunder_lauf_mit_WARNUNG_je_datei_laeuft_durch():
    """Triage-Blocker 2026-07-28: der F1-Fix reichte nicht.

    Er nahm harmlose Zeilen aus dem Riegel — aber ein Lauf, der pro Datei eine
    WARNUNG ausgibt (Lint, Parser, Migration: der Normalfall), liefert lauter
    fehler-artige Zeilen, die sich NUR in der Nummer unterscheiden. Die alte
    Normalisierung tilgte jede Ziffer, machte sie alle gleich und schoss den
    Lauf nach der VIERTEN Datei ab.

    Wurzel-Fix: getilgt wird nur noch nachweisliches Rauschen (Zeitstempel,
    Dauern, IDs) — Inhalts-Zahlen bleiben stehen und unterscheiden die Zeilen,
    genau wie im Text."""
    uhr = Uhr()
    p = _puls(uhr=uhr, wiederholung_max=4)
    for i in range(200):
        uhr.tick(2.0)
        p.fuettere("stderr", "warning: failed to parse file %d of 500\n" % (i + 1))
        assert p.pruefe() is None, (
            "gesunder Lauf nach %d Warnungen abgebrochen" % (i + 1))


def test_kreisel_mit_wechselndem_zeitstempel_wird_weiter_erkannt():
    """Gegenprobe zum Fix darueber: die Tilgung darf den Riegel nicht stumpf
    machen. Dieselbe Fehlermeldung mit JEDES MAL anderem Zeitstempel muss
    weiterhin als dieselbe Ausgabe gelten — sonst faengt der Riegel nie einen
    echten Kreisel, denn Log-Zeilen tragen praktisch immer eine Uhrzeit."""
    uhr = Uhr()
    p = _puls(uhr=uhr, wiederholung_max=4, wiederholung_fenster_s=60.0)
    for i in range(3):
        uhr.tick(5.0)
        p.fuettere("stderr", "timestamp=2026-07-24T21:0%d:39.700Z level=ERROR "
                             "run=4f301276 unbekannter dauerfehler\n" % i)
        assert p.pruefe() is None
    uhr.tick(5.0)
    p.fuettere("stderr", "timestamp=2026-07-24T21:09:39.700Z level=ERROR "
                         "run=4f301276 unbekannter dauerfehler\n")
    t = p.pruefe()
    assert t is not None and t.grund_code == ap.GRUND_KREIST, (
        "wechselnde Zeitstempel haben den Riegel stumpf gemacht")


def test_fehlertext_ohne_zeilenumbruch_wird_vom_signal_riegel_gesehen():
    """Triage-Folgepunkt 2026-07-28 (Befund gpt-5.6-sol).

    Ein CLI, das seinen Fehlertext OHNE abschliessendes '\\n' ausgibt und danach
    haengt, wurde vom Signal-Riegel nie gesehen — im Kernfall dieser Welle haette
    dann erst der Stille-Riegel nach 15 Minuten `still` gemeldet statt sofort
    `kontingent_erschoepft`."""
    p = _puls()
    p.fuettere("stderr", LIMIT_ZEILE)  # kein \n
    t = p.pruefe()
    assert t is not None and t.grund_code == "kontingent_erschoepft"
    assert t.riegel == "signal"


def test_restpuffer_loest_den_wiederholungs_riegel_NICHT_aus():
    """Gegenprobe: nur der SIGNAL-Riegel sieht den Restpuffer.

    Ein wachsender Restpuffer ist EINE Ausgabe, keine wiederholte. Zaehlte ihn
    der Wiederholungs-Riegel mit, wuerde jeder Chunk erneut zaehlen und ein
    langsam tropfender Fortschrittsbalken als `kreist` enden."""
    p = _puls(wiederholung_max=4)
    for i in range(50):
        p.fuettere("stdout", "unbekannter dauerfehler tropft")  # nie ein \n
        assert p.pruefe() is None, "Restpuffer hat den Wiederholungs-Riegel ausgeloest"


def test_strom_kommt_bei_zeile_und_restpuffer_an():
    """W2-a (SYS-PULS-KANAL-01): `fuettere` reicht die Herkunft durch.

    Zwei Wege, ein Nachweis: eine vollstaendige Zeile landet in `_zeile`
    MIT Kanal (Zeilen-Schleife), ein Rest ohne Umbruch landet in
    `_klassifiziere` MIT Kanal (Restpuffer-Pfad, nur Signal-Riegel).
    `_klassifiziere` wird auch aus `_zeile` heraus aufgerufen — derselbe
    Kanal muss dort ebenfalls ankommen. Ohne Durchreichung waere die
    Herkunft hinter `fuettere` verloren; die Bedingung aus W2-b koennte
    dann nie an der Herkunft entscheiden."""
    p = _puls()
    gesehen = []
    orig_zeile = p._zeile
    orig_klassifiziere = p._klassifiziere

    def zeile_spy(text, strom):
        gesehen.append(("_zeile", strom))
        return orig_zeile(text, strom)

    def klassifiziere_spy(text, strom):
        gesehen.append(("_klassifiziere", strom))
        return orig_klassifiziere(text, strom)

    p._zeile = zeile_spy
    p._klassifiziere = klassifiziere_spy

    p.fuettere("stdout", "eine vollstaendige zeile\n")  # Zeilen-Schleife
    p.fuettere("stderr", "rest ohne umbruch")           # Restpuffer-Pfad

    assert ("_zeile", "stdout") in gesehen, "Zeilen-Schleife ohne Kanal"
    assert ("_klassifiziere", "stdout") in gesehen, (
        "_klassifiziere bekam den Kanal der Zeilen-Schleife nicht")
    assert ("_klassifiziere", "stderr") in gesehen, "Restpuffer-Pfad ohne Kanal"


def test_gesunder_bau_mit_nummerierten_zeilen_laeuft_durch():
    """WURZEL-NACHWEIS zu Gegencheck-Blocker F1.

    `normalisiere()` ersetzt jede Ziffer durch '#'. Damit kollabieren
    "compiling module 1 of 500", "... 2 of 500", "... 3 of 500" zu EINER
    Signatur. Vor dem Fix wurde ein voellig gesunder Bau deshalb nach der
    VIERTEN Datei als `kreist` abgeschossen — bei praktisch jedem echten
    Bau-Lauf, der nummerierten Fortschritt ausgibt.

    Faellt `_ist_fehlerartig` weg, wird dieser Test rot."""
    uhr = Uhr()
    p = _puls(uhr=uhr, wiederholung_max=4)
    for i in range(200):
        uhr.tick(3.0)
        p.fuettere("stdout", "compiling module %d of 500\n" % (i + 1))
        assert p.pruefe() is None, (
            "gesunder nummerierter Bau nach %d Zeilen abgebrochen" % (i + 1))
    assert p.zustand() == ap.ZUSTAND_ARBEITET


def test_wiederholungs_riegel_greift_auch_bei_unbekannter_signatur():
    """Textunabhaengig: kein SIGNALE-Eintrag noetig. Zeitstempel/Zahlen werden
    wegnormalisiert, die Zeilen gelten trotzdem als dieselbe Ausgabe."""
    p = _puls(wiederholung_max=4)
    for i in range(3):
        p.fuettere("stderr", 'timestamp=2026-07-25T10:0%d:00Z level=ERROR '
                             'message="voellig unbekannter dauerfehler"\n' % i)
        assert p.pruefe() is None
    p.fuettere("stderr", 'timestamp=2026-07-25T10:09:00Z level=ERROR '
                         'message="voellig unbekannter dauerfehler"\n')
    t = p.pruefe()
    assert t is not None and t.grund_code == ap.GRUND_KREIST
    assert t.klasse == ap.KLASSE_UNBEKANNT


def test_lange_zeilen_die_sich_erst_spaet_unterscheiden_sind_nicht_dieselbe():
    """Wurzel-Fix: die Signatur ist eine Pruefsumme ueber die GANZE Zeile, nicht
    ein gekuerzter Anfang — sonst gaelten zwei verschiedene lange Log-Zeilen als
    Wiederholung und ein gesunder Lauf wuerde abgebrochen."""
    kopf = "timestamp=2026-07-25T10:00:00Z level=INFO " + ("rahmen=x " * 40)
    p = _puls(wiederholung_max=4)
    for i, schwanz in enumerate(("alpha", "beta", "gamma", "delta", "epsilon",
                                 "zeta", "eta", "theta")):
        p.fuettere("stderr", kopf + "message=" + schwanz + "\n")
        assert p.pruefe() is None, "Zeile %d faelschlich als Wiederholung" % i
    assert len(kopf) > ap.SIGNATUR_HASH_LEN * 10   # die Zeilen sind wirklich lang
    assert ap.signatur(kopf + "a") != ap.signatur(kopf + "b")


def test_gedaechtnis_deckel_bricht_nichts_faelschlich_ab():
    """GESEHEN_MAX begrenzt den Speicher eines Vier-Stunden-Laufs. Das Leeren
    darf den Riegel NIE faelschlich ausloesen — nur verzoegern."""
    def wort(n):                       # kurz + eindeutig, ohne Ziffern
        s = ""
        while True:
            s = chr(97 + n % 26) + s
            n = n // 26
            if not n:
                return s

    p = _puls(gesehen_max=10, wiederholung_max=4)
    for i in range(200):
        p.fuettere("stdout", "einmalige zeile %s\n" % wort(i))
        assert p.pruefe() is None
    assert len(p._gesehen) <= 10
    # Nach dem Leeren faengt der Riegel weiterhin einen echten Kreisel.
    for _ in range(4):
        p.fuettere("stderr", 'timestamp=2026-07-25T10:00:00Z level=ERROR '
                             'message="immer derselbe kaputte fehler"\n')
    assert p.pruefe().grund_code == ap.GRUND_KREIST


def test_teilzeile_ohne_umbruch_loest_wiederholung_nicht_aus():
    """Ein Fortschritts-Byte ohne Zeilenumbruch ist Aktivitaet, aber keine
    Signatur — der gesunde Langlaeufer (fake_cli_ruhig) darf nicht kreisen."""
    p = _puls(wiederholung_max=4)
    for _ in range(500):
        p.fuettere("stdout", ".")
    assert p.pruefe() is None
    assert p.bytes_stdout == 500


# --------------------------------------------------------------------------- #
# Riegel 2b — das ZEITFENSTER (Etappe 1b). Kreisen ist eine Dichte, keine Menge.
# Die vier Faelle, die zusammen stimmen muessen: Fall 2 und 3 sind die Zange.
# --------------------------------------------------------------------------- #

# Der gemessene Vorfall taktete 4,0 / 2,5 / 4,6 / 8,6 s (Massstab §3b,
# MESSUNG_2026-07-24_gpt56sol_limit.log) — 5 Zeilen in 45 s, davon die ersten
# vier in ~11 s. Hier bewusst als UNBEKANNTE Zeile, damit der Wiederholungs- und
# nicht der Signal-Riegel geprueft wird — sie traegt aber (Weg A) die echte
# Vorfall-Meldungsform (timestamp=… level=ERROR, wie im Mitschnitt), ohne ein
# bekanntes SIGNALE-Muster zu erfuellen, sonst wuerde die Meldungsform-Achse sie
# gar nicht mehr zaehlen.
VORFALL_ABSTAENDE = (0.0, 4.0, 2.5, 4.6, 8.6)


def test_fall1_gemessener_vorfall_dicht_bleibt_kreist():
    """Fall 1: der Riegel darf durch das Fenster NICHT stumpf werden — die
    gemessene Fehler-Dichte des realen Vorfalls wird weiterhin gefangen."""
    uhr = Uhr()
    p = _puls(uhr=uhr, wiederholung_max=4, wiederholung_fenster_s=60.0)
    t0 = uhr.t
    treffer = None
    for i, abstand in enumerate(VORFALL_ABSTAENDE):
        uhr.tick(abstand)
        p.fuettere("stderr", 'timestamp=2026-07-24T21:03:39.700Z level=ERROR '
                             'message="irgendein wiederkehrender dauerfehler"\n')
        treffer = p.pruefe()
        if treffer is not None:
            break
    assert treffer is not None, "der gemessene Vorfall wird nicht mehr gefangen"
    assert treffer.grund_code == ap.GRUND_KREIST
    assert treffer.riegel == "wiederholung"
    # Er faellt beim 4. Vorkommen, und das liegt klar innerhalb des Fensters.
    assert i == 3
    assert uhr.t - t0 < 60.0


def test_fall2_gesunder_heartbeat_alle_30s_laeuft_durch():
    """Fall 2 (der Befund): ein Werkzeug, das rechnet und dabei alle 30 s
    dieselbe Lebenszeichen-Zeile schreibt, ist GESUND. Frueher wurde es nach dem
    4. Lebenszeichen (2 min) abgeschossen — Bruch von Massstab §6.2.

    Perfide daran: genau dieser Heartbeat schuetzt vor dem Stille-Riegel und
    lieferte den Lauf dadurch dem Wiederholungs-Riegel aus.
    """
    uhr = Uhr()
    p = _puls(uhr=uhr, wiederholung_max=4, wiederholung_fenster_s=60.0,
              stille_max=900.0)
    for i in range(200):                      # 200 * 30 s = 100 min
        uhr.tick(30.0)
        p.fuettere("stderr", "still working...\n")
        assert p.pruefe() is None, "Heartbeat nach %d Zeichen abgeschossen" % (i + 1)
        assert p.zustand() == ap.ZUSTAND_ARBEITET
    assert uhr.t - p.started_at > 5000.0       # der Lauf war wirklich lang


def test_fall3_transienter_endloskreis_alle_5s_kreist_weiterhin():
    """Fall 3 = Bau-Auflage A1: sie darf durch das Fenster NICHT wieder
    aufreissen. 20 transiente Fehler alle 5 s = 95 s, liegt im 600-s-Fenster."""
    uhr = Uhr()
    p = _puls(uhr=uhr, signale=SIGNALE_MIT_TRANSIENT, stille_max=0,
              wiederholung_transient_max=20,
              wiederholung_transient_fenster_s=600.0)
    for i in range(19):
        uhr.tick(5.0)
        p.fuettere("stderr", TRANSIENT_ZEILE + "\n")
        assert p.pruefe() is None, "zu frueh abgebrochen nach %d Runden" % (i + 1)
    uhr.tick(5.0)
    p.fuettere("stderr", TRANSIENT_ZEILE + "\n")
    t = p.pruefe()
    assert t is not None, "der transiente Endloskreis (A1) ist wieder aufgerissen"
    assert t.grund_code == ap.GRUND_KREIST
    assert t.klasse == ap.KLASSE_TRANSIENT


def test_fall4_gesunder_transienter_retry_alle_60s_laeuft_durch():
    """Fall 4: derselbe transiente Fehler alle 60 s ist ein gesunder, langsamer
    Retry — im 600-s-Fenster liegen nur ~10 Vorkommen, nie 20."""
    uhr = Uhr()
    p = _puls(uhr=uhr, signale=SIGNALE_MIT_TRANSIENT, stille_max=0,
              wiederholung_transient_max=20,
              wiederholung_transient_fenster_s=600.0)
    for i in range(100):                      # 100 * 60 s = 100 min
        uhr.tick(60.0)
        p.fuettere("stderr", TRANSIENT_ZEILE + "\n")
        assert p.pruefe() is None, "gesunder Retry nach %d Runden abgebrochen" % (i + 1)


def test_zeitfenster_deckelt_den_speicher_je_signatur():
    """Die Stempel-Liste je Signatur darf nicht unbegrenzt wachsen — weder durch
    das Fenster noch durch die zusaetzliche Deckelung an der Grenze."""
    uhr = Uhr()
    p = _puls(uhr=uhr, wiederholung_max=4, wiederholung_fenster_s=60.0)
    # Fehler-artige Zeile in Meldungsform noetig: nur solche zaehlt der Riegel
    # ueberhaupt (Gegencheck-Blocker F1 + Weg A). Mit 30 s Abstand und 60-s-
    # Fenster laufen nie mehr als zwei Stempel gleichzeitig auf -> kein Abbruch,
    # aber die Liste muss trotzdem gedeckelt bleiben.
    for _ in range(500):
        uhr.tick(30.0)
        p.fuettere("stderr", 'timestamp=2026-07-25T10:00:00Z level=ERROR '
                             'message="immer derselbe wackler"\n')
        assert p.pruefe() is None
    assert len(p._zaehler) == 1
    assert all(len(v) <= 4 for v in p._zaehler.values()), p._zaehler


def test_fenster_null_schaltet_den_zeitbezug_ab():
    """fenster=0 = kein Zeitbezug (Verhalten vor Etappe 1b) — bleibt bewusst
    erreichbar, ist aber nicht der Standard."""
    uhr = Uhr()
    p = _puls(uhr=uhr, wiederholung_max=4, wiederholung_fenster_s=0)
    for _ in range(3):
        uhr.tick(3600.0)
        p.fuettere("stderr", 'timestamp=2026-07-25T10:00:00Z level=ERROR '
                             'message="immer derselbe fehler"\n')
        assert p.pruefe() is None
    uhr.tick(3600.0)
    p.fuettere("stderr", 'timestamp=2026-07-25T10:00:00Z level=ERROR '
                         'message="immer derselbe fehler"\n')
    assert p.pruefe().grund_code == ap.GRUND_KREIST


# --------------------------------------------------------------------------- #
# Riegel 3 — Stille (misst Untaetigkeit, NICHT Gesamtdauer)
# --------------------------------------------------------------------------- #

def test_t5175_8_wartezeit_vor_dem_start_zaehlt_nicht_als_stille():
    """Auftrag #5175, Kontext: Wartezeit vor dem Start zaehlt nicht als Stille."""
    uhr = Uhr()
    p = _puls(uhr=uhr)
    budget = max(ap.ANLAUF_STILLE_MAX, ap.STILLE_MAX)
    uhr.tick(budget + 1.0)  # Warteschlange vor dem echten Prozess-Start.
    p.setze_fremd_pid(4711)
    assert p.pruefe() is None, "Wartezeit vor dem Start wurde als Stille gezaehlt"
    assert p.started_at == p.last_activity_at == uhr.t
    uhr.tick(budget - 1.0)
    assert p.pruefe() is None
    uhr.tick(2.0)  # Jetzt echte Stille seit Prozess-Start ueber dem Budget.
    treffer = p.pruefe()
    assert treffer is not None
    assert treffer.grund_code == ap.GRUND_STILL
    assert treffer.riegel == "stille"
    assert "Anlauf" in treffer.belegzeile


def test_stille_riegel_greift():
    """Abriss-Fall (W-RIEGEL-1 / E4): Modellantwort begonnen, dann Stille ->
    bricht nach STILLE_MAX ab. grund_code und riegel unveraendert.

    Seit E4 waehlt `antwort_begonnen` die Phase (nicht `bytes_stdout`): ein echtes
    model_text-Ereignis schaltet auf Abriss. Ohne die Kennung galte der
    ANLAUF-Fall (Budget ANLAUF_STILLE_MAX) und der Riegel schluege bei 900 s
    NICHT mehr zu. Die Antwort-Variante steht im belegzeile-Feld."""
    uhr = Uhr()
    p = _puls(uhr=uhr, stille_max=900.0)
    p.fuettere("stdout", "modell antwortet\n")  # Antwort-Bytes zaehlen
    p.notiere_ereignis(ap.LaufEreignis(kind=ap.KIND_MODEL_TEXT))  # E4: Antwort begonnen -> Abriss
    uhr.tick(899.0)
    assert p.pruefe() is None
    uhr.tick(1.0)
    t = p.pruefe()
    assert t is not None and t.grund_code == ap.GRUND_STILL
    assert t.riegel == "stille"
    assert "Abriss" in t.belegzeile, t.belegzeile


def test_ruhiger_langlauf_ueber_vielfaches_der_stille_schwelle_laeuft_durch():
    """§6.2: Zeit allein ist niemals ein Fehler — 5x STILLE_MAX Gesamtdauer,
    kein Riegel greift, weil durchgehend Bytes fliessen."""
    uhr = Uhr()
    p = _puls(uhr=uhr, stille_max=900.0)
    for i in range(75):          # 75 * 60 s = 4500 s = 5x STILLE_MAX
        uhr.tick(60.0)
        p.fuettere("stdout", "zeile %s\n" % ("y" * (i + 1)))
        assert p.pruefe() is None
    assert uhr.t - p.started_at >= 5 * 900.0
    assert p.zustand() == ap.ZUSTAND_ARBEITET


def test_stille_max_null_schaltet_den_riegel_ab():
    uhr = Uhr()
    p = _puls(uhr=uhr, stille_max=0)
    uhr.tick(10_000_000.0)
    assert p.pruefe() is None
    assert p.zustand() == ap.ZUSTAND_ARBEITET


def test_stille_max_negativ_bleibt_aus_wie_vor_der_welle():
    """W-RIEGEL-1 Nachbesserung, Blocker A (Gegencheck gpt-5.6-terra):

    Vor der Welle pruefte der Code `stille_max > 0`; negative Werte schalteten
    den Riegel damit AUS. Das neue `not stille_max` liess -1 als truthy durch
    und lieferte per max() den ANLAUF-Floor (1800 s) -- ein Aufruf, der die
    Bremse abschaltete, schaltete sie damit versehentlich EIN. Ein negativer
    Wert bedeutet weiterhin 'aus', in BEIDEN Phasen."""
    # Anlauf (stdout leer): -1 darf NICHT den 1800-s-Floor aktivieren
    uhr_a = Uhr()
    pa = _puls(uhr=uhr_a, stille_max=-1.0)
    uhr_a.tick(10_000_000.0)              # weit jenseits ANLAUF_STILLE_MAX
    assert pa.pruefe() is None, "Anlauf: negativer Wert darf Riegel nicht aktivieren"
    assert pa.zustand() == ap.ZUSTAND_ARBEITET
    # Abriss (stdout gefuellt): -1 darf auch hier den Riegel nicht setzen
    uhr_b = Uhr()
    pb = _puls(uhr=uhr_b, stille_max=-1.0)
    pb.fuettere("stdout", "antwort begonnen\n")
    uhr_b.tick(10_000_000.0)
    assert pb.pruefe() is None, "Abriss: negativer Wert darf Riegel nicht aktivieren"
    assert pb.zustand() == ap.ZUSTAND_ARBEITET


def test_stille_max_null_bleibt_aus_in_beiden_phasen():
    """W-RIEGEL-1 Nachbesserung: Vertrag-Regression fuer '0 = aus'. Die
    Aus-Bedeutung darf nie wieder still kippen — gesichert in BEIDEN Phasen,
    weil der Fehler an der Phasen-Logik _stille_budget() sass."""
    # Anlauf
    uhr_a = Uhr()
    pa = _puls(uhr=uhr_a, stille_max=0)
    uhr_a.tick(10_000_000.0)
    assert pa.pruefe() is None
    assert pa.zustand() == ap.ZUSTAND_ARBEITET
    # Abriss
    uhr_b = Uhr()
    pb = _puls(uhr=uhr_b, stille_max=0)
    pb.fuettere("stdout", "antwort begonnen\n")
    uhr_b.tick(10_000_000.0)
    assert pb.pruefe() is None
    assert pb.zustand() == ap.ZUSTAND_ARBEITET


def test_stille_max_nan_bleibt_aus_in_beiden_phasen():
    """W-RIEGEL-1 Nachbesserung, Blocker B (Gegencheck gpt-5.6-luna, bindend):

    `--stille-max nan` ist ueber die CLI erreichbar (argparse type=float nimmt
    "nan" an). Unter der `<= 0`-Bedingung fiel nan DURCH (`nan <= 0` ist False,
    `not nan` ist False) und aktivierte im Anlauf per max(1800, nan) = 1800
    versehentlich den Riegel — derselbe Fehler wie Blocker A, andere Eingabe.
    math.isfinite faengt nan/inf/-inf. Der Vertrag 'abschalten = aus' gilt
    ausdruecklich auch fuer nicht-endliche Werte, in BEIDEN Phasen."""
    nan = float("nan")
    # Anlauf (stdout leer): nan darf NICHT den 1800-s-Floor aktivieren
    uhr_a = Uhr()
    pa = _puls(uhr=uhr_a, stille_max=nan)
    uhr_a.tick(10_000_000.0)              # weit jenseits ANLAUF_STILLE_MAX
    assert pa.pruefe() is None, "Anlauf: nan darf Riegel nicht aktivieren"
    assert pa.zustand() == ap.ZUSTAND_ARBEITET
    # Abriss (stdout gefuellt): nan darf auch hier den Riegel nicht setzen
    uhr_b = Uhr()
    pb = _puls(uhr=uhr_b, stille_max=nan)
    pb.fuettere("stdout", "antwort begonnen\n")
    uhr_b.tick(10_000_000.0)
    assert pb.pruefe() is None, "Abriss: nan darf Riegel nicht aktivieren"
    assert pb.zustand() == ap.ZUSTAND_ARBEITET


def test_stille_max_inf_wird_ehrlich_aus_gedeutet():
    """W-RIEGEL-1 Nachbesserung, Blocker B: inf bedeutete vorher 'Riegel
    praktisch nie' (inf > 0 war wahr, die Schwelle wurde nie erreicht). Mit
    math.isfinite wird daraus ausdruecklich 'aus' — dasselbe beobachtbare
    Verhalten, nur ehrlicher benannt. Gesichert in BEIDEN Phasen."""
    inf = float("inf")
    # Anlauf
    uhr_a = Uhr()
    pa = _puls(uhr=uhr_a, stille_max=inf)
    uhr_a.tick(10_000_000.0)
    assert pa.pruefe() is None, "Anlauf: inf darf Riegel nicht aktivieren"
    assert pa.zustand() == ap.ZUSTAND_ARBEITET
    # Abriss
    uhr_b = Uhr()
    pb = _puls(uhr=uhr_b, stille_max=inf)
    pb.fuettere("stdout", "antwort begonnen\n")
    uhr_b.tick(10_000_000.0)
    assert pb.pruefe() is None, "Abriss: inf darf Riegel nicht aktivieren"
    assert pb.zustand() == ap.ZUSTAND_ARBEITET


def test_anlauf_stille_max_nicht_endlich_verfaelscht_das_budget_nicht():
    """W-RIEGEL-1 Nachbesserung, Blocker B (Auftrag Punkt 2): auch
    anlauf_stille_max braucht den Finite-Schutz.

    max() faengt nicht-endliche Werte NICHT ab: max(nan, 900) liefert nan
    (Python order-abhaengig), max(inf, 900) liefert inf -- beides verfaelscht
    das Anlauf-Budget. Ein nicht-endlicher Anlauf-Wert faellt auf stille_max
    zurueck (derselbe Gedanke wie bei negativen Werten, nur fuer
    Nicht-Endlichkeit statt Vorzeichen). Das bedeutet: der Anlauf-Floor ist
    weg, aber der Riegel greift weiterhin bei stille_max -- er wird weder
    stumpf (nan/inf-Budget nie-ausloesend) noch korrupt (nan als Budget)."""
    nan = float("nan")
    inf = float("inf")
    # nan: faellt auf stille_max (900) zurueck -> bricht bei 900 ab, NICHT
    # "nie" (wie max(nan, 900) = nan es getan haette: X >= nan ist False).
    uhr_a = Uhr()
    pa = _puls(uhr=uhr_a, stille_max=900.0, anlauf_stille_max=nan)
    uhr_a.tick(899.0)
    assert pa.pruefe() is None, "Anlauf nan: 899 s < 900 s (stille_max-Fallback)"
    uhr_a.tick(1.0)                       # 900 s erreicht
    t = pa.pruefe()
    assert t is not None and t.grund_code == ap.GRUND_STILL, (
        "Anlauf nan: Riegel muss bei stille_max (900 s) greifen")
    # inf: faellt ebenfalls auf stille_max (900) zurueck -> bricht bei 900 ab,
    # NICHT "nie" (wie max(inf, 900) = inf es getan haette).
    uhr_b = Uhr()
    pb = _puls(uhr=uhr_b, stille_max=900.0, anlauf_stille_max=inf)
    uhr_b.tick(899.0)
    assert pb.pruefe() is None, "Anlauf inf: 899 s < 900 s (stille_max-Fallback)"
    uhr_b.tick(1.0)                       # 900 s erreicht
    t = pb.pruefe()
    assert t is not None and t.grund_code == ap.GRUND_STILL, (
        "Anlauf inf: Riegel muss bei stille_max (900 s) greifen")


# --------------------------------------------------------------------------- #
# W-RIEGEL-1 — Stille-Riegel: Anlauf von Abriss trennen (2026-08-11).
#
# Der Stille-Riegel konnte 'arbeitet leise' nicht von 'haengt' unterscheiden
# und tötete gesunde Lang-Denker kurz vor der ersten Antwort. Die Trennung
# laeuft am Antwort-Kanal stdout: ist er noch leer (Anlauf), gilt Geduld
# (ANLAUF_STILLE_MAX); hat er schon Bytes geführt (Abriss), gilt wie bisher
# STILLE_MAX.
#
# Kern der Abnahme ist Fall (i): der BELEGTE Verlauf, kein synthetischer
# Null-Byte-Fall. Genau er waere unter dem ersten Entwurf (Trennung an
# 'irgendeinem Byte' beider Stroeme) gestorben — denn 93 Bytes stderr-Banner
# haetten als 'hat geredet' gezaehlt.
# --------------------------------------------------------------------------- #

def test_stille_anlauf_belegter_fable_verlauf_laeuft_durch():
    """W-RIEGEL-1 Fall (i): der BELEGBTE Verlauf (2026-08-11, PC-129).

    93 Bytes stderr in den ersten Sekunden (Start-Banner des CLI), danach
    1170 s Stille auf BEIDEN Stroemen, NULL Bytes stdout. Vor der Welle starben
    zwei Laeufe dieses Modells bei 904,77 s / 902,65 s an der 900-s-Reissleine;
    die Gegenprobe mit --stille-max 3600 lief mit returncode 0 durch
    (1169,96 s). Jetzt muss er DURCHLAUFEN, weil stdout (der Antwort-Kanal)
    noch leer ist -> Anlauf-Phase mit 1800-s-Budget.

    Unter dem ERSTEN Entwurf (Trennung an 'irgendeinem Byte' beider Stroeme)
    waere bytes_stderr=93 > 0 als 'hat geredet' gezaehlt und der Lauf am
    selben Punkt gestorben — genau dieser Test ist die Abnahme jenes Fehlers.
    """
    uhr = Uhr()
    p = _puls(uhr=uhr, stille_max=900.0)       # Standardwerte
    p.fuettere("stderr", "x" * 92 + "\n")      # 93 Bytes stderr (Start-Banner)
    assert p.bytes_stdout == 0                  # Antwort-Kanal leer -> Anlauf
    assert p.bytes_stderr == 93                 # stderr zaehlt NICHT als Antwort
    uhr.tick(905.0)                             # der alte Todespunkt (~900 s)
    assert p.pruefe() is None, "Anlauf: 905 s < ANLAUF_STILLE_MAX (1800)"
    uhr.tick(265.0)                             # belegter Lieferpunkt (~1170 s)
    assert p.pruefe() is None, "belegter fable-Verlauf stirbt vorzeitig"
    # Erst bei ANLAUF_STILLE_MAX (1800 s) greift der Riegel im Anlauf:
    uhr.tick(630.0)
    t = p.pruefe()
    assert t is not None and t.grund_code == ap.GRUND_STILL
    assert t.riegel == "stille"
    assert "Anlauf" in t.belegzeile, t.belegzeile


def test_stille_abriss_antwort_begonnen_dann_stille_bricht_ab():
    """W-RIEGEL-1 Fall (ii): stdout hat Bytes (Antwort begonnen), dann Stille
    > STILLE_MAX -> bricht weiterhin nach 900 s ab. grund_code unveraendert.

    Der Abriss-Fall bleibt beim alten Budget — der Lauf hat seine
    Arbeitsfaehigkeit bewiesen, der Haenger-Verdacht ist berechtigt.

    E4: die Phase haengt an der Kennung `antwort_begonnen` (echtes model_text),
    nicht mehr am rohen stdout-Byte."""
    uhr = Uhr()
    p = _puls(uhr=uhr, stille_max=900.0)
    p.fuettere("stdout", "modell hat begonnen zu antworten\n")  # Antwort-Bytes
    p.notiere_ereignis(ap.LaufEreignis(kind=ap.KIND_MODEL_TEXT))  # E4: Antwort begonnen -> Abriss
    uhr.tick(899.0)
    assert p.pruefe() is None
    uhr.tick(1.0)                               # 900 s erreicht
    t = p.pruefe()
    assert t is not None and t.grund_code == ap.GRUND_STILL
    assert t.riegel == "stille"
    assert "Abriss" in t.belegzeile, t.belegzeile


def test_stille_explicit_stille_max_wirkt_weiterhin():
    """W-RIEGEL-1 Fall (iii): ein ausdruecklich gesetztes --stille-max wirkt
    weiterhin. Im Abriss-Fall ist es das Budget; im Anlauf-Fall gilt
    max(ANLAUF_STILLE_MAX, stille_max) — ein bewusst hochgesetzter Wert wird nie
    kleiner als vorher, ein bewusst niedriger senkt den Anlauf-Floor nicht."""
    # stille_max=3600 (bewusst hoch): Abriss=3600, Anlauf=max(1800, 3600)=3600
    uhr = Uhr()
    p = _puls(uhr=uhr, stille_max=3600.0)
    p.fuettere("stdout", "antwort\n")            # Abriss
    uhr.tick(900.0)                              # alter Default reicht hier NICHT
    assert p.pruefe() is None, "Abriss mit --stille-max 3600: 900 < 3600"
    uhr.tick(2700.0)                             # 3600 erreicht
    assert p.pruefe() is not None

    # stille_max=600 (bewusst niedrig): Abriss=600, Anlauf=max(1800, 600)=1800.
    # Der Anlauf-Floor schuetzt einen Lang-Denker vor einem zu niedrigen Wert.
    uhr2 = Uhr()
    p2 = _puls(uhr=uhr2, stille_max=600.0)
    p2.fuettere("stderr", "banner\n")            # stdout leer -> Anlauf
    uhr2.tick(600.0)                             # Abriss-Grenze, aber Anlauf
    assert p2.pruefe() is None, (
        "Anlauf-Floor 1800 schuetzt vor zu niedrig gesetztem --stille-max")
    uhr2.tick(1200.0)                            # 1800 erreicht
    assert p2.pruefe() is not None


def test_stille_anlauf_und_abriss_unterscheiden_sich_im_protokoll():
    """W-RIEGEL-1: der grund_code bleibt 'still', aber die Belegzeile nennt den
    Fall — damit ist der Grund im Protokoll unterscheidbar (Pflicht des
    Auftrags: 'Nie still — der Grund muss im Protokoll unterscheidbar sein')."""
    # Anlauf
    uhr = Uhr()
    pa = _puls(uhr=uhr, stille_max=900.0, anlauf_stille_max=1000.0)
    uhr.tick(1000.0)
    ta = pa.pruefe()
    assert ta is not None and ta.grund_code == ap.GRUND_STILL
    assert "Anlauf" in ta.belegzeile and "Abriss" not in ta.belegzeile
    # Abriss (E4: Kennung setzt die Phase, nicht das rohe stdout-Byte)
    uhr2 = Uhr()
    pb = _puls(uhr=uhr2, stille_max=900.0)
    pb.fuettere("stdout", "x\n")
    pb.notiere_ereignis(ap.LaufEreignis(kind=ap.KIND_MODEL_TEXT))
    uhr2.tick(900.0)
    tb = pb.pruefe()
    assert tb is not None and tb.grund_code == ap.GRUND_STILL
    assert "Abriss" in tb.belegzeile and "Anlauf" not in tb.belegzeile


# --------------------------------------------------------------------------- #
# zustand() — die maschinelle Unterscheidung (Massstab §2.4)
# --------------------------------------------------------------------------- #

def test_zustand_arbeitet_steht_blockiert():
    uhr = Uhr()
    p = _puls(uhr=uhr, stille_max=900.0)
    p.fuettere("stdout", "los\n")
    p.notiere_ereignis(ap.LaufEreignis(kind=ap.KIND_MODEL_TEXT))  # E4: Antwort begonnen -> Abriss
    assert p.zustand() == ap.ZUSTAND_ARBEITET
    uhr.tick(500.0)                       # > 1/2 STILLE_MAX (Abriss 900 -> steht ab 450)
    assert p.zustand() == ap.ZUSTAND_STEHT
    p.fuettere("stderr", LIMIT_ZEILE + "\n")
    p.pruefe()
    assert p.zustand() == ap.ZUSTAND_BLOCKIERT


# --------------------------------------------------------------------------- #
# Puls-Datei — atomar schreiben, TOLERANT lesen
# --------------------------------------------------------------------------- #

def test_puls_datei_roundtrip(tmp_path):
    p = _puls()
    p.fuettere("stdout", "abc\n")
    ziel = tmp_path / "unter" / "lauf.puls.json"
    assert ap.schreibe_puls(ziel, p) is True
    gelesen = ap.lies_puls(ziel)
    assert gelesen["zustand"] == ap.ZUSTAND_ARBEITET
    assert gelesen["bytes_stdout"] == 4
    assert gelesen["treffer"] is None
    # kein temporaerer Rest liegen geblieben
    assert [f.name for f in ziel.parent.iterdir()] == [ziel.name]


def test_lies_puls_ist_tolerant(tmp_path):
    """Halb geschriebene Datei -> None, KEIN Crash beim Leser."""
    fehlt = tmp_path / "gibtsnicht.json"
    assert ap.lies_puls(fehlt) is None

    halb = tmp_path / "halb.json"
    halb.write_text('{"zustand": "arbei', encoding="utf-8")
    assert ap.lies_puls(halb) is None

    leer = tmp_path / "leer.json"
    leer.write_text("   \n", encoding="utf-8")
    assert ap.lies_puls(leer) is None

    kein_dict = tmp_path / "liste.json"
    kein_dict.write_text("[1, 2, 3]", encoding="utf-8")
    assert ap.lies_puls(kein_dict) is None

    ordner = tmp_path / "ordner"
    ordner.mkdir()
    assert ap.lies_puls(ordner) is None


def test_schreibe_puls_ist_atomar_leser_sieht_nie_halb(tmp_path):
    """Dauerhaftes Schreiben + gleichzeitiges Lesen: der Leser bekommt entweder
    einen vollstaendigen Stand oder None — nie eine Ausnahme."""
    ziel = tmp_path / "lauf.puls.json"
    p = _puls()
    stop = threading.Event()
    fehler = []

    def schreiber():
        i = 0
        while not stop.is_set():
            i += 1
            p.fuettere("stdout", "x" * i + "\n")
            ap.schreibe_puls(ziel, p)

    def leser():
        while not stop.is_set():
            try:
                d = ap.lies_puls(ziel)
            except Exception as exc:       # darf NIE passieren
                fehler.append(exc)
                return
            if d is not None and "bytes_stdout" not in d:
                fehler.append(AssertionError("halber Stand: %r" % d))
                return

    threads = [threading.Thread(target=schreiber), threading.Thread(target=leser)]
    for t in threads:
        t.start()
    time.sleep(0.5)
    stop.set()
    for t in threads:
        t.join(timeout=10)
    assert not fehler, fehler
    assert ap.lies_puls(ziel) is not None


def test_loesche_puls(tmp_path):
    ziel = tmp_path / "weg.json"
    ap.schreibe_puls(ziel, {"zustand": "arbeitet"})
    assert ap.loesche_puls(ziel) is True
    assert ap.loesche_puls(ziel) is False       # zweites Mal still


# --------------------------------------------------------------------------- #
# warte_beobachtet — der AUFRUFENDE Prozess liest den Zustand waehrend des Laufs
# --------------------------------------------------------------------------- #

def test_warte_beobachtet_liest_zustand_waehrend_des_laufs(tmp_path):
    """Ein anderer Prozess schreibt den Puls, der Wartende liest ihn mit —
    maschinell, ohne dass ein Mensch in ein Log sieht (Massstab §2.4)."""
    puls_datei = tmp_path / "lauf.puls.json"
    kind = (
        "import sys,time\n"
        "sys.path.insert(0, %r)\n"
        "import adapter_puls as ap\n"
        "p=sys.argv[1]\n"
        "for i in range(6):\n"
        "    ap.schreibe_puls(p, {'zustand':'arbeitet','runde':i})\n"
        "    time.sleep(0.05)\n"
        "sys.stdout.write('fertig')\n"
    ) % str(_REPO / "scripts")
    gesehen = []
    rc, out, err = ap.warte_beobachtet(
        [sys.executable, "-c", kind, str(puls_datei)],
        puls_datei, on_tick=gesehen.append, intervall=0.02)
    assert rc == 0, err
    assert out.strip() == "fertig"
    assert err == ""
    assert any(z is not None and z.get("zustand") == "arbeitet" for z in gesehen)


def test_warte_beobachtet_reicht_exitcode_und_stderr_durch(tmp_path):
    puls_datei = tmp_path / "nie.json"
    rc, out, err = ap.warte_beobachtet(
        [sys.executable, "-c",
         "import sys; sys.stderr.write('kaputt'); sys.exit(3)"],
        puls_datei, on_tick=lambda z: None, intervall=0.02)
    assert rc == 3
    assert "kaputt" in err


# --------------------------------------------------------------------------- #
# Fixtures — der deterministische Nachweisweg (Massstab §6.1)
# --------------------------------------------------------------------------- #

def _fuettere_bis_treffer(argv, puls, wanduhr_max=25.0):
    """Startet eine Fake-CLI, reicht ihr stderr Zeile fuer Zeile in den Puls und
    gibt (Treffer|None, verbrauchte Sekunden) zurueck. Killt den Prozess danach."""
    proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace")
    t0 = time.monotonic()
    treffer = None
    try:
        for zeile in proc.stderr:
            puls.fuettere("stderr", zeile)
            treffer = puls.pruefe()
            if treffer is not None:
                break
            if time.monotonic() - t0 > wanduhr_max:
                break
    finally:
        proc.kill()
        try:
            proc.communicate(timeout=10)
        except Exception:
            pass
    return treffer, time.monotonic() - t0


def test_fixture_limit_endet_in_sekunden_mit_benanntem_grund():
    """§6.1 deterministisch: die archivierte Sequenz, gerafft nachgespielt —
    kein echtes erschoepftes Kontingent noetig."""
    p = _puls(uhr=Uhr(), stille_max=0)     # nur Signal-/Wiederholungs-Riegel
    treffer, dauer = _fuettere_bis_treffer(
        [sys.executable, str(FIXTURES / "fake_cli_limit.py"), "--raffung", "200"], p)
    assert treffer is not None, "Signal-Riegel hat nicht gegriffen"
    assert treffer.grund_code == "kontingent_erschoepft"
    assert treffer.riegel == "signal"
    assert dauer < 20.0


def test_fixture_limit_transient_ist_der_endlos_laeufer_aus_a1():
    """Die --transient-Schaltung liefert genau den Fall der Bau-Auflage A1:
    nur transiente Fehler, KEINE andere Ausgabe dazwischen -> `kreist`."""
    p = _puls(uhr=Uhr(), signale=SIGNALE_MIT_TRANSIENT, stille_max=0,
              wiederholung_transient_max=20)
    treffer, dauer = _fuettere_bis_treffer(
        [sys.executable, str(FIXTURES / "fake_cli_limit.py"),
         "--transient", "--raffung", "500"], p)
    assert treffer is not None, "der Endlos-Laeufer wurde von KEINEM Riegel gefangen"
    assert treffer.grund_code == ap.GRUND_KREIST
    assert treffer.klasse == ap.KLASSE_TRANSIENT
    assert dauer < 25.0


def test_fixture_ruhig_laeuft_sauber_durch():
    """Der gesunde Langlaeufer: Bytes fliessen, kein Riegel greift, Exit 0."""
    p = _puls(uhr=Uhr(), stille_max=900.0)
    proc = subprocess.Popen(
        [sys.executable, str(FIXTURES / "fake_cli_ruhig.py"),
         "--dauer", "1.0", "--takt", "0.05"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        encoding="utf-8", errors="replace")
    out, err = proc.communicate(timeout=60)
    p.fuettere("stdout", out)
    assert proc.returncode == 0
    assert p.pruefe() is None
    assert p.bytes_stdout > 0
    assert err == ""


def test_fixture_stumm_schreibt_nichts():
    """Der eingefrorene Prozess: kein Byte, kein Selbst-Ende."""
    proc = subprocess.Popen(
        [sys.executable, str(FIXTURES / "fake_cli_stumm.py")],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        encoding="utf-8", errors="replace")
    try:
        with pytest.raises(subprocess.TimeoutExpired):
            proc.communicate(timeout=1.5)
    finally:
        proc.kill()
        out, err = proc.communicate(timeout=10)
    assert out == "" and err == ""


# --------------------------------------------------------------------------- #
# Vertraege, die spaetere Etappen nicht still brechen duerfen
# --------------------------------------------------------------------------- #

def test_signale_tabelle_traegt_je_eintrag_eine_herkunft():
    assert SIGNALE_MIT_TRANSIENT  # Tabelle ist benutzbar
    assert ap.SIGNALE, "Signal-Tabelle darf nicht leer sein"
    for rx, code, klasse, herkunft in ap.SIGNALE:
        assert rx and code
        assert klasse in (ap.KLASSE_BLEIBEND, ap.KLASSE_TRANSIENT)
        assert herkunft and "MESSUNG" in herkunft


def test_pruefe_liefert_keinen_exitcode(tmp_path):
    """D5: Rueckgabe ist None oder ein Treffer-Objekt — nie eine Zahl."""
    p = _puls()
    assert p.pruefe() is None
    p.fuettere("stderr", LIMIT_ZEILE + "\n")
    t = p.pruefe()
    assert not isinstance(t, int)
    # `als_dict()` speist NUR die Puls-Datei und laesst die `belegzeile` bewusst
    # weg (Gegencheck-Blocker F3, 2026-07-28): sie ist Rohtext aus fremder
    # Ausgabe und wuerde ungeprueft auf die Platte wandern, weil die Puls-Datei
    # VOR dem Ausgabe-Geheimnis-Riegel geschrieben wird. Am Objekt selbst bleibt
    # sie erreichbar — cli_adapter holt sie fuer die Envelope, und DIE laeuft
    # durch den Riegel.
    assert set(t.als_dict()) == {"grund_code", "klasse", "riegel"}
    assert t.belegzeile, "am Treffer-Objekt bleibt die Belegzeile erhalten"


def test_alle_schwellen_sind_argumente_nicht_fest_verdrahtet():
    p = ap.Puls(wiederholung_max=2, wiederholung_transient_max=3,
                wiederholung_fenster_s=11.0,
                wiederholung_transient_fenster_s=13.0,
                stille_max=7.0, anlauf_stille_max=23.0, time_fn=Uhr())
    assert (p.wiederholung_max, p.wiederholung_transient_max, p.stille_max) == (2, 3, 7.0)
    assert p.anlauf_stille_max == 23.0
    assert (p.wiederholung_fenster_s, p.wiederholung_transient_fenster_s) == (11.0, 13.0)
    import argparse
    parser = argparse.ArgumentParser()
    ap.fuege_argumente_hinzu(parser)
    args = parser.parse_args(["--stille-max", "5", "--anlauf-stille-max", "77",
                              "--wiederholung-max", "9",
                              "--wiederholung-fenster-s", "42",
                              "--wiederholung-transient-fenster-s", "99"])
    p2 = ap.puls_aus_args(args, time_fn=Uhr())
    assert p2.stille_max == 5.0 and p2.wiederholung_max == 9
    assert p2.anlauf_stille_max == 77.0
    assert p2.wiederholung_fenster_s == 42.0
    assert p2.wiederholung_transient_fenster_s == 99.0


def test_cli_zeigt_schwellen_und_signale():
    cp = subprocess.run(
        [sys.executable, str(_REPO / "scripts" / "adapter_puls.py"),
         "--zeige-schwellen", "--zeige-signale"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=60)
    assert cp.returncode == 0
    assert "WIEDERHOLUNG_TRANSIENT_MAX" in cp.stdout
    assert "WIEDERHOLUNG_FENSTER_S" in cp.stdout
    assert "WIEDERHOLUNG_TRANSIENT_FENSTER_S" in cp.stdout
    # W-RIEGEL-1: der Anlauf-Wert traegt seine Messquelle (kein ⚠ BAUCH mehr).
    assert "ANLAUF_STILLE_MAX" in cp.stdout
    assert "Messung 2026-08-11" in cp.stdout, (
        "Anlauf-Wert ohne seine Quelle — '⚠ BAUCH' war durch Messung ersetzt")
    assert "kontingent_erschoepft" in cp.stdout
    assert "BAUCH" in cp.stdout
    # Die Beleg-Luecke wird laut gemeldet, nicht still gelassen.
    # Nachgezogen 2026-07-28: die transiente Haelfte ist nicht mehr leer
    # (AI_RetryError wurde von BLEIBEND auf TRANSIENT korrigiert), also
    # entfaellt der Leer-Hinweis. Geprueft wird jetzt, dass die
    # Selbstauskunft BEIDE Klassen samt Herkunft zeigt.
    assert "retry_erschoepft" in cp.stdout
    assert "bleibend" in cp.stdout and "transient" in cp.stdout
    assert "MESSUNG_2026-07-24" in cp.stdout, "Herkunft je Eintrag fehlt"


def test_cli_liest_puls_datei(tmp_path):
    ziel = tmp_path / "p.json"
    ap.schreibe_puls(ziel, {"zustand": "arbeitet"})
    cp = subprocess.run(
        [sys.executable, str(_REPO / "scripts" / "adapter_puls.py"), "--lies", str(ziel)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=60)
    assert cp.returncode == 0
    assert json.loads(cp.stdout)["zustand"] == "arbeitet"


def test_fortschritt_zeile_protokoll_ohne_antwort_zeigt_stderr_getrennt():
    """Protokoll-Bytes duerfen ohne Antwort nicht als Antwort erscheinen."""
    zeile = ap.fortschritt_zeile({"zustand": "arbeitet", "bytes_stdout": 0,
                                  "bytes_stderr": 12400})
    assert zeile == "arbeitet · Antwort 0,0 kB · Protokoll 12,4 kB"


def test_fortschritt_zeile_antwort_ohne_protokoll_zeigt_stdout_getrennt():
    """Antwort-Bytes duerfen ohne Protokoll nicht als Protokoll erscheinen."""
    zeile = ap.fortschritt_zeile({"zustand": "arbeitet", "bytes_stdout": 12400,
                                  "bytes_stderr": 0})
    assert zeile == "arbeitet · Antwort 12,4 kB · Protokoll 0,0 kB"


def test_fortschritt_zeile_zeigt_beide_kanaele_ohne_alte_summe():
    """Getrennte Kanaele ersetzen die missverstaendliche Gesamtsumme."""
    zeile = ap.fortschritt_zeile({"zustand": "arbeitet", "bytes_stdout": 12400,
                                  "bytes_stderr": 12400})
    assert zeile == "arbeitet · Antwort 12,4 kB · Protokoll 12,4 kB"


def test_fortschritt_zeile_fehlende_oder_leere_byte_werte_sind_null():
    """Fehlende Byte-Werte bleiben wie bisher fail-soft statt abzustuerzen."""
    zeile = ap.fortschritt_zeile({"zustand": "arbeitet", "bytes_stdout": None})
    assert zeile == "arbeitet · Antwort 0,0 kB · Protokoll 0,0 kB"


def test_fortschritt_zeile_behaelt_zustand_ruhe_und_grund():
    """Die Kanal-Ergaenzung darf die vorhandenen Statusfelder nicht verdraengen."""
    zeile = ap.fortschritt_zeile({"zustand": "blockiert", "bytes_stdout": 0,
                                  "bytes_stderr": 0, "ruhe_s": 7,
                                  "treffer": {"grund_code": "kontingent_erschoepft"}})
    assert zeile == ("blockiert · Antwort 0,0 kB · Protokoll 0,0 kB · 7 s still"
                     " · Grund: kontingent_erschoepft")


def test_fortschritt_zeile_ungueltige_byte_werte_bleiben_null():
    """Nicht numerische Byte-Werte duerfen die Anzeige nicht abbrechen."""
    zeile = ap.fortschritt_zeile({"zustand": "arbeitet", "bytes_stdout": "abc",
                                  "bytes_stderr": []})
    assert "Antwort 0,0 kB · Protokoll 0,0 kB" in zeile


def test_fortschritt_zeile_numerischer_string_wird_als_bytes_formatiert():
    """Numerische Strings werden wie Byte-Zahlen formatiert."""
    zeile = ap.fortschritt_zeile({"zustand": "arbeitet", "bytes_stdout": "12400"})
    assert "Antwort 12,4 kB" in zeile


def test_fortschritt_zeile_int_behaelt_bisherige_ausgabe():
    """Echte Integer behalten ihre bisherige Byte-Anzeige."""
    zeile = ap.fortschritt_zeile({"zustand": "arbeitet", "bytes_stdout": 12400})
    assert "Antwort 12,4 kB" in zeile


def test_fortschritt_zeile_nan_stdout_inf_stderr_sind_null():
    """nan stdout + inf stderr gives both 0,0 kB no exception."""
    zeile = ap.fortschritt_zeile({"zustand": "arbeitet", "bytes_stdout": float("nan"),
                                  "bytes_stderr": float("inf")})
    assert zeile == "arbeitet · Antwort 0,0 kB · Protokoll 0,0 kB"


def test_fortschritt_zeile_string_nan_ist_null():
    """string nan stdout 0,0."""
    zeile = ap.fortschritt_zeile({"zustand": "arbeitet", "bytes_stdout": "nan"})
    assert zeile == "arbeitet · Antwort 0,0 kB · Protokoll 0,0 kB"


def test_fortschritt_zeile_string_12400_bleibt_124():
    """string 12400 remains 12,4."""
    zeile = ap.fortschritt_zeile({"zustand": "arbeitet", "bytes_stdout": "12400"})
    assert "Antwort 12,4 kB" in zeile


def test_fortschritt_zeile_negative_byte_werte_sind_null():
    """Negative Byte-Zaehler beider Kanaele gelten als beschaedigt."""
    zeile = ap.fortschritt_zeile({"zustand": "arbeitet", "bytes_stdout": -1,
                                  "bytes_stderr": -12400})
    assert zeile == "arbeitet · Antwort 0,0 kB · Protokoll 0,0 kB"


def test_fortschritt_zeile_negativer_zahlen_string_ist_null():
    """Auch ein negativer Zahlen-String darf keinen Fortschritt anzeigen."""
    zeile = ap.fortschritt_zeile({"zustand": "arbeitet", "bytes_stdout": "-1"})
    assert zeile == "arbeitet · Antwort 0,0 kB · Protokoll 0,0 kB"


def test_fortschritt_zeile_null_und_positive_bytes_bleiben_unveraendert():
    """Der Negativ-Riegel darf gueltige Byte-Zaehler nicht veraendern."""
    null_zeile = ap.fortschritt_zeile({"zustand": "arbeitet", "bytes_stdout": 0})
    positiv_zeile = ap.fortschritt_zeile({"zustand": "arbeitet", "bytes_stdout": 12400})
    assert "Antwort 0,0 kB" in null_zeile
    assert "Antwort 12,4 kB" in positiv_zeile


def test_fortschritt_zeile_minus_null_wird_ohne_minus_angezeigt():
    """Minus null darf nicht als negativer Fortschritt sichtbar werden."""
    zeile = ap.fortschritt_zeile({"zustand": "arbeitet", "bytes_stdout": -0.0,
                                  "bytes_stderr": "-0"})
    assert "Antwort 0,0 kB" in zeile
    assert "Protokoll 0,0 kB" in zeile
    assert "-" not in zeile


def test_fortschritt_zeile_null_und_positive_gegenprobe_bleibt_unveraendert():
    """Die Minus-null-Korrektur darf normale Null und positive Bytes nicht aendern."""
    null_zeile = ap.fortschritt_zeile({"zustand": "arbeitet", "bytes_stdout": 0})
    positiv_zeile = ap.fortschritt_zeile({"zustand": "arbeitet", "bytes_stdout": 12400})
    assert "Antwort 0,0 kB" in null_zeile
    assert "Antwort 12,4 kB" in positiv_zeile


def test_zai_insufficient_balance_wird_als_kontingent_erschoepft_erkannt():
    """W6: Die belegte zai-Konto-leer-Zeile darf nicht mehr als Kreisen enden."""
    zeile = ('level=ERROR error.error="AI_APICallError: Insufficient balance or no '
             'resource package. Please recharge."')
    p = _puls()
    p.fuettere("stderr", zeile + "\n")
    t = p.pruefe()
    assert t is not None
    assert t.grund_code == "kontingent_erschoepft"
    assert t.klasse == ap.KLASSE_BLEIBEND


def test_zai_w6_pruefer_prosa_mit_getrennten_woertern_loest_nicht_aus():
    """W6: Beschreibende Pruefer-Prosa mit getrennten Woertern ist keine Anbieter-Absage."""
    zeile = ('level=ERROR error.error="Reviewer text says the rule looks for balance '
             'somewhere in prose and insufficient later, while resource package is only '
             'named as an example marker."')
    p = _puls()
    p.fuettere("stderr", zeile + "\n")
    assert p.pruefe() is None


def test_usage_limit_formulierung_bleibt_kontingent_erschoepft():
    """W6: Der neue zai-Eintrag darf den bestehenden usage-limit-Fall nicht drehen."""
    p = _puls()
    p.fuettere("stderr", LIMIT_ZEILE + "\n")
    t = p.pruefe()
    assert t is not None
    assert t.grund_code == "kontingent_erschoepft"
    assert t.klasse == ap.KLASSE_BLEIBEND


def test_leeres_json_error_feld_ist_nicht_fehlerartig():
    """W6: Ein leeres Fehlerfeld im GO-JSON ist ausdruecklich kein Fehler."""
    zeile = '"returncode": 0, "raw_output": "VERDIKT: GO", "error": "",'
    assert not ap._ist_fehlerartig(zeile)


def test_gefuelltes_json_error_feld_bleibt_fehlerartig():
    """W6: Nur leere Fehlerfelder werden ausgeblendet, gefuellte bleiben zaehlend."""
    zeile = '"returncode": 0, "raw_output": "VERDIKT: GO", "error": "boom",'
    assert ap._ist_fehlerartig(zeile)


def test_info_suchmuster_mit_fehlerwoertern_ist_nicht_fehlerartig():
    """W6: Fehlerwoerter in einem INFO-grep-Muster duerfen den Riegel nicht fuettern."""
    zeile = "level=INFO tool=grep pattern=FEHLER:|WARNUNG:"
    assert not ap._ist_fehlerartig(zeile)


def test_error_error_feld_mit_inhalt_bleibt_fehlerartig():
    """W6: Eine echte ERROR-Zeile mit gefuelltem Anbieter-Fehler bleibt zaehlend."""
    zeile = 'level=ERROR error.error="AI_APICallError: irgendwas"'
    assert ap._ist_fehlerartig(zeile)


def test_info_und_error_in_einer_zeile_bleibt_fehlerartig():
    """W6: INFO entschuldigt eine Zeile nicht, wenn zugleich ERROR protokolliert ist."""
    zeile = "level=INFO level=ERROR message=Fehler wiederholt sich"
    assert ap._ist_fehlerartig(zeile)


def test_zitierte_zai_absage_ohne_anbieter_merkmale_rastet_nicht():
    """Ohne diese Zusage wuerde der Riegel auf sein eigenes Pruefmaterial anspringen."""
    zeile = 'Der Anbieter meldet: "AI_APICallError: Insufficient balance or no resource package."'
    p = _puls()
    p.fuettere("stderr", zeile + "\n")
    assert p.pruefe() is None


def test_w7_opencode_absage_auf_protokoll_kanal_rastet_weiterhin():
    """W7: Bei opencode bleibt eine Anbieter-Absage auf stderr ein Sofort-Abbruch."""
    p = _puls(cli="opencode")
    p.fuettere("stderr", LIMIT_ZEILE + "\n")
    t = p.pruefe()
    assert t is not None
    assert t.grund_code == "kontingent_erschoepft"
    assert t.riegel == "signal"


def test_w7_opencode_absage_auf_antwort_kanal_rastet_nicht():
    """W7: Bei opencode ist stdout Modell-Antwort, nicht Anbieter-Protokoll."""
    p = _puls(cli="opencode")
    p.fuettere("stdout", LIMIT_ZEILE + "\n")
    assert p.pruefe() is None


def test_w7_ohne_cli_kennung_bleibt_altpfad_unveraendert():
    """W7: Ohne Werkzeug-Kennung greift die neue Kanal-Bedingung nicht."""
    p = _puls()
    p.fuettere("stdout", LIMIT_ZEILE + "\n")
    t = p.pruefe()
    assert t is not None
    assert t.grund_code == "kontingent_erschoepft"
    assert t.riegel == "signal"


def test_w4_agy_ist_kanal_getrennt_stdout_kein_abbruch():
    """W4: agy hat gemessene Kanal-Trennung; eine Absage auf dem Antwort-Kanal (stdout)
    zaehlt nicht mehr als Anbieter-Signal (geheilter Selbst-Ausloeser)."""
    p = _puls(cli="agy")
    p.fuettere("stdout", LIMIT_ZEILE + "\n")
    assert p.pruefe() is None


def test_w4_agy_stderr_absage_bricht_ab():
    """W4: Auf dem Protokoll-Kanal (stderr) zaehlt die Absage bei agy weiter — wie bei opencode."""
    p = _puls(cli="agy")
    p.fuettere("stderr", LIMIT_ZEILE + "\n")
    t = p.pruefe()
    assert t is not None
    assert t.grund_code == "kontingent_erschoepft"
    assert t.riegel == "signal"


def test_w7_wiederholungs_riegel_bei_opencode_stdout_unberuehrt():
    """W7: Ein unbekannter Dauerfehler auf stdout kreist weiterhin."""
    p = _puls(cli="opencode", wiederholung_max=4)
    for _ in range(3):
        p.fuettere("stdout", 'timestamp=2026-07-25T10:00:00Z level=ERROR '
                             'message="derselbe lokale dauerfehler"\n')
        assert p.pruefe() is None
    p.fuettere("stdout", 'timestamp=2026-07-25T10:00:00Z level=ERROR '
                         'message="derselbe lokale dauerfehler"\n')
    t = p.pruefe()
    assert t is not None
    assert t.grund_code == ap.GRUND_KREIST
    assert t.riegel == "wiederholung"


def test_wriegel2_meldungsform_achse_prosa_durch_echte_meldung_kreist():
    """Kern-Garantie von Weg A (W-RIEGEL-2), gegen stilles Zurueckdrehen gesichert.

    Der Wiederholungs-Riegel zaehlt nur noch, was fehler-artig UND Meldungsform
    ist (bzw. schon ein Signal). Diese Achse haelt zwei Seiten fest:

    A) Eine fehler-artige PROSA-Zeile OHNE Meldungsform (kein `level=`-Feld, kein
       `timestamp=`-Kopf, keine `[tag]`-/Traceback-Form) und ohne Signal laeuft
       jetzt DURCH — sie loest den Wiederholungs-Riegel nicht mehr aus. Das ist
       die bewusst getragene Luecke von Weg A: solche Prosa faengt nur noch der
       Stille-Riegel (und, falls gesetzt, die Zeit-Notbremse). Genau dieser
       Fehlalarm (Quelltext/Prosa mit Fehler-Wort) war der Anlass der Welle.
    B) Dieselbe Aussage als ECHTE Werkzeug-Meldung (`timestamp=… level=ERROR`)
       kreist wie zuvor.

    Wuerde Weg A spaeter auf die alte 'jede-fehler-artige-Zeile'-Achse
    zurueckgedreht, wuerde Teil A rot — der Regressionsschutz.
    """
    # A) Prosa ohne Meldungsform, kein Signal -> laeuft durch
    p_prosa = _puls(wiederholung_max=4)
    for _ in range(4):
        p_prosa.fuettere("stderr", "error: irgendein prosa-fehler\n")
    assert p_prosa.pruefe() is None, (
        "Prosa ohne Meldungsform darf den Wiederholungs-Riegel nicht mehr "
        "ausloesen (Weg A) — sonst ist die Meldungsform-Achse zurueckgedreht")

    # B) Dieselbe Aussage als echte Meldung -> kreist
    p_meldung = _puls(wiederholung_max=4)
    for _ in range(4):
        p_meldung.fuettere("stderr", 'timestamp=2026-07-25T10:00:00Z level=ERROR '
                                     'message="irgendein prosa-fehler"\n')
    t = p_meldung.pruefe()
    assert t is not None and t.grund_code == ap.GRUND_KREIST
    assert t.riegel == "wiederholung"


# --------------------------------------------------------------------------- #
# SYS-HERKUNFT-01 E1 — der interne Herkunftsvertrag: Ereignistyp, `unknown` bei
# fehlender Herkunft, `antwort_begonnen`, getrennte Ausgaenge, Reissleinen.
# --------------------------------------------------------------------------- #

def test_e1_fehlende_herkunft_ist_unknown_nie_geraten():
    """(b) Ein Ereignis ohne belegte Herkunft ist `unknown` — nie geraten.
    `als_dict` haelt `text` bewusst zurueck (Geheimnis-Riegel wie Treffer)."""
    e = ap.LaufEreignis()
    assert e.kind == ap.KIND_UNKNOWN
    assert e.source == ap.SOURCE_UNKNOWN
    assert e.status is None and e.exit_code is None
    assert e.session_id is None and e.parent_session_id is None
    d = e.als_dict()
    assert d["kind"] == "unknown" and d["source"] == "unknown"
    assert "text" not in d, "Rohtext darf nicht in die Beobachtungs-Struktur"


def test_e1_gleicher_wortlaut_zwei_source_getrennte_ausgaenge():
    """(d) Belegfall cli_struct_...case1_tool_stdout.jsonl:2,5 — derselbe Inhalt
    darf einmal Werkzeugblock, einmal Modelltext sein. Der Vertrag traegt beide
    getrennt: gleicher `text`, verschiedene `source`, verschiedener Ausgang.

    HINWEIS: Die Belegfall-Fixture existiert im Worktree NICHT (siehe Bericht);
    der Wortlaut wird hier aus der Bauplan-Beschreibung nachgestellt, der
    MECHANISMUS ist damit vollstaendig geprueft."""
    wortlaut = "Selbsttest meldet: error in module 3"
    als_werkzeug = ap.LaufEreignis(kind=ap.KIND_TOOL, source=ap.SOURCE_TOOL,
                                   text=wortlaut)
    als_modell = ap.LaufEreignis(kind=ap.KIND_MODEL_TEXT, source=ap.SOURCE_MODEL,
                                 text=wortlaut)
    assert als_werkzeug.text == als_modell.text
    assert als_werkzeug.source != als_modell.source
    assert als_werkzeug.ausgang() == ap.AUSGANG_ADAPTER_PULS
    assert als_modell.ausgang() == ap.AUSGANG_RAW_OUTPUT


def test_e1_antwort_begonnen_nur_erstes_model_text():
    """(c) `antwort_begonnen` setzt NUR das erste echte Modellantwort-Ereignis —
    nicht bei step_start/Protokoll/Werkzeug, nicht erst nach der Antwort, und
    keine Doppelzaehlung (idempotent)."""
    p = _puls()
    assert p.antwort_begonnen is False
    # Anlauf-/Protokoll-/Werkzeug-Ereignisse setzen sie NICHT:
    for kind in (ap.KIND_ACTIVITY, ap.KIND_TOOL, ap.KIND_PERMISSION,
                 ap.KIND_SUBAGENT, ap.KIND_UNSTRUKTURIERT, ap.KIND_UNKNOWN):
        assert p.notiere_ereignis(ap.LaufEreignis(kind=kind)) is False
        assert p.antwort_begonnen is False, kind
    # Das ERSTE model_text-Ereignis setzt sie (und meldet True):
    assert p.notiere_ereignis(
        ap.LaufEreignis(kind=ap.KIND_MODEL_TEXT, source=ap.SOURCE_MODEL)) is True
    assert p.antwort_begonnen is True
    # Ein ZWEITES model_text aendert nichts mehr (keine Doppelzaehlung):
    assert p.notiere_ereignis(ap.LaufEreignis(kind=ap.KIND_MODEL_TEXT)) is False
    assert p.antwort_begonnen is True
    assert p.als_dict()["antwort_begonnen"] is True


def test_e1_rohe_bytes_setzen_antwort_begonnen_NICHT():
    """(c/Trennung) Blosse Bytes ueber `fuettere` (unstrukturierter Notbetrieb)
    setzen `antwort_begonnen` NICHT — nur ein getyptes model_text-Ereignis tut
    das. So kann E4 die Stille-Phase spaeter sauber daran haengen."""
    p = _puls()
    p.fuettere("stdout", "irgendein rohes byte auf stdout\n")
    assert p.bytes_stdout > 0
    assert p.antwort_begonnen is False


def test_e4_stille_budget_folgt_antwort_begonnen():
    """(E4 Achsenwechsel) E4 stellt die Stille-Phase von `bytes_stdout` auf die
    E1-Kennung `antwort_begonnen` um — das kehrt die fruehere E1-Reissleine
    (die den Wechsel noch VERBOT) bewusst um. Kennung gesetzt (echtes model_text),
    stdout aber leer -> jetzt Abriss-Budget 900, NICHT mehr Anlauf 1800.

    Die Achse haengt damit am typisierten Herkunfts-Ereignis, nicht am rohen
    Byte-Zaehler: erst ohne Antwort das Anlauf-Budget, nach der Antwort das
    Abriss-Budget."""
    p = _puls(stille_max=900.0, anlauf_stille_max=1800.0)
    assert p.bytes_stdout == 0
    assert p._stille_budget() == 1800.0, "vor der Antwort: Anlauf-Budget"
    p.notiere_ereignis(ap.LaufEreignis(kind=ap.KIND_MODEL_TEXT))
    assert p.antwort_begonnen is True
    assert p.bytes_stdout == 0                      # Achse haengt NICHT am Byte
    assert p._stille_budget() == 900.0, "nach der Antwort: Abriss-Budget (E4-Achse)"


def test_e2_strukturierte_ereignisse_naehren_den_stille_riegel():
    """SYS-HERKUNFT-01 E2 (Naht-Regression zu E4): ein gesunder opencode-Langlauf,
    dessen stdout NUR ueber den strukturierten Weg (`notiere_ereignis`, NICHT
    mehr `fuettere`) laeuft, darf NICHT faelschlich still getoetet werden.

    JEDES geparste Ereignis frischt `last_activity_at` auf (den der Stille-Riegel
    in `pruefe` liest) — auch tool/activity/unknown, nicht nur model_text: ein
    geparstes Ereignis IST realer Fortschritt. KEIN stderr, damit der Riegel
    allein am Aktivitaets-Zeitstempel haengt. Ohne den Fix stuerbe der Lauf hier
    beim dritten Schritt an der Anlauf-Reissleine (kumuliert 2400 s > 1800 s),
    obwohl fortlaufend Modelltext ankommt."""
    uhr = Uhr()
    p = _puls(uhr=uhr, stille_max=900.0)               # Anlauf-Budget max(1800,900)
    start = p.last_activity_at
    kinds = [ap.KIND_MODEL_TEXT, ap.KIND_TOOL, ap.KIND_ACTIVITY, ap.KIND_UNKNOWN]
    for i in range(12):                                 # 12 * 800 s = 9600 s
        uhr.tick(800.0)                                 # < Budget, aber kumuliert weit darueber
        p.notiere_ereignis(ap.LaufEreignis(
            kind=kinds[i % len(kinds)], source=ap.SOURCE_MODEL, text="happen %d" % i))
        assert p.pruefe() is None, "gesunder Langlauf bei Schritt %d faelschlich still" % i
        assert p.last_activity_at == uhr.t              # jeder Touch steht auf 'jetzt'
    assert p.last_activity_at > start
    assert p.zustand() == ap.ZUSTAND_ARBEITET


def test_e2_unknown_naehrt_aktivitaet_ohne_antwort_begonnen():
    """SYS-HERKUNFT-01 E2 (Grenze zu Runde 1/2): ein KIND_UNKNOWN-Ereignis ZAEHLT
    als Aktivitaet (es kam ja etwas an -> `last_activity_at` frisch), setzt aber
    `antwort_begonnen` NICHT (Aktivitaet != auswertbare Modellantwort). Der
    fail-closed-Merker (`opencode_unauswertbar` -> run_error) sitzt getrennt im
    Adapter (`_verbuche_opencode_ereignis`), nicht hier — Aktivitaet weicht ihn
    also nicht auf; beide Mechanismen koexistieren unabhaengig."""
    uhr = Uhr()
    p = _puls(uhr=uhr)
    uhr.tick(123.0)
    assert p.notiere_ereignis(ap.LaufEreignis(kind=ap.KIND_UNKNOWN)) is False
    assert p.last_activity_at == uhr.t                  # Aktivitaet gezaehlt
    assert p.antwort_begonnen is False                  # aber keine Modellantwort


def test_e1_echter_anbieterfehler_bleibt_sofort_stoppbar():
    """(d) Belegfall ...opencode_error_json_nolog_stdout.jsonl:1 + Reissleine: ein
    ECHTER strukturierter Anbieterfehler bleibt sofort erkennbar/stoppbar. Der
    Signal-Riegel (unstrukturierter Notbetrieb) ist von E1 unberuehrt.

    HINWEIS: Die Belegfall-Fixture existiert im Worktree NICHT (siehe Bericht);
    die belegte Limit-Zeile aus dem archivierten Mitschnitt (LIMIT_ZEILE) steht
    stellvertretend fuer den echten Anbieterfehler."""
    p = _puls()
    p.fuettere("stderr", LIMIT_ZEILE + "\n")
    t = p.pruefe()
    assert t is not None
    assert t.grund_code == "kontingent_erschoepft"
    assert t.klasse == ap.KLASSE_BLEIBEND
    assert t.riegel == "signal"


def test_e1_unknown_diagnose_deckel_bytegenau():
    """(Grenzwert) Der Unknown-Diagnose-Deckel ist 2000 UTF-8-Bytes (Hans-Entscheid
    2026-09-01) und schneidet bytegenau an einer Zeichengrenze, nie mitten in ein
    Mehrbyte-Zeichen."""
    assert ap.UNKNOWN_DIAGNOSE_MAX_BYTES == 2000
    # Kurzer Text bleibt unveraendert:
    klein = ap.LaufEreignis(text="kurz")
    assert klein.diagnose() == "kurz"
    # 3000 Zwei-Byte-Zeichen (6000 Bytes) -> auf <= 2000 Bytes gedeckelt, gueltiges
    # UTF-8 (kein halbes Zeichen):
    gross = ap.LaufEreignis(text="ä" * 3000)
    d = gross.diagnose()
    roh = d.encode("utf-8")
    assert len(roh) <= 2000
    assert d == d.encode("utf-8").decode("utf-8"), "kein zerschnittenes Zeichen"


# --------------------------------------------------------------------------- #
# SYS-HERKUNFT-01 E4 — Stille-Phase an `antwort_begonnen`, Signal/Wiederholung
# typ-gefiltert. Werte 1800/900 unveraendert, nur die Entscheidungsquelle.
# --------------------------------------------------------------------------- #

# Der eigene Testdaten-Wortlaut aus dem Fehlalarm-Replay
# (Befund-Akte MEMO_Pruefer-Ausfaelle.md:672): der Signal-Riegel feuerte, weil
# eine `permission=bash`-Zeile die Limit-Zeichenkette als TESTDATEN trug. Unter E4
# ist das ein getyptes `permission`-Ereignis und darf nie stoppen.
PERMISSION_MIT_LIMIT_ZITAT = (
    'level=INFO message=evaluated permission=bash '
    'pattern="python -c ...AI_RetryError: Failed after 3 attempts. '
    'Last error: The usage limit has been reached..."')

# Selbsttest-Ausgabe aus dem zweiten Fehlalarm-Replay
# (MEMO_Pruefer-Ausfaelle.md:669): der Wiederholungs-Riegel raeumte einen gesunden
# Lauf ab, weil ein Projekt-Selbsttest absichtlich gleiche Fehlerzeilen ausgab.
# Unter E4 kommt dieser Werkzeug-Output als getyptes `tool`-Ereignis und darf den
# Wiederholungs-Riegel nicht mehr ausloesen.
SELFTEST_STOP_ZEILE = ("timestamp=2026-08-31T10:00:00Z level=ERROR "
                       "[anmelden] STOP sperrdatei.json nicht lesbar\n")


def test_e4_step_start_tool_vor_erstem_text_haelt_das_anlauf_budget():
    """(a) Belegfall plan/_runtime/cli_struct_20260901_case1_tool_stdout.jsonl:1-2,5
    (step_start, tool_use, erst danach text): bis zum ERSTEN echten Modelltext
    bleibt die Stille-Phase im Anlauf (1800 s). Ein step_start-/Werkzeug-Ereignis
    halbiert die Startfrist NICHT mehr (der reparierte Fehlalarm)."""
    uhr = Uhr()
    p = _puls(uhr=uhr, stille_max=900.0, anlauf_stille_max=1800.0)
    # step_start (activity) + tool_use (tool) — wie in der Fixture, VOR dem Text.
    p.notiere_ereignis(ap.LaufEreignis(kind=ap.KIND_ACTIVITY, source=ap.SOURCE_CLI))
    p.notiere_ereignis(ap.LaufEreignis(kind=ap.KIND_TOOL, source=ap.SOURCE_TOOL))
    # selbst rohe stdout-Bytes (ein CLI, das Werkzeug-Output roh ausgibt) duerfen
    # die Phase nicht mehr umschalten — die alte bytes_stdout-Achse tat genau das.
    p.fuettere("stdout", "werkzeug-rohausgabe\n", kind=ap.KIND_TOOL)
    assert p.antwort_begonnen is False
    assert p._stille_budget() == 1800.0, "vor dem ersten Text: Anlauf-Budget haelt"
    uhr.tick(905.0)                                 # der alte Todespunkt (~900 s)
    assert p.pruefe() is None, "step_start/tool_use duerfen 1800 nicht auf 900 halbieren"
    # Erst das echte Modelltext-Ereignis schaltet auf Abriss (900 s):
    p.notiere_ereignis(ap.LaufEreignis(kind=ap.KIND_MODEL_TEXT, source=ap.SOURCE_MODEL))
    assert p.antwort_begonnen is True
    assert p._stille_budget() == 900.0, "ab erstem Modelltext: Abriss-Budget"


def test_e4_ausgeschlossene_typen_loesen_keinen_signal_stopp_aus():
    """(c) tool/model_text/permission/subagent tragen zwar Fehler-/Limit-Wortlaut,
    duerfen aber KEINEN Signal-Stopp ausloesen — Werkzeug-/Modellinhalt ist kein
    Anbieter-Fehler. Belegt am Fehlalarm-Replay MEMO:672 (permission mit
    Limit-Zitat)."""
    for kind in (ap.KIND_TOOL, ap.KIND_MODEL_TEXT, ap.KIND_PERMISSION,
                 ap.KIND_SUBAGENT):
        p = _puls()
        p.fuettere("stderr", LIMIT_ZEILE + "\n", kind=kind)
        assert p.pruefe() is None, "%s darf keinen Signal-Stopp ausloesen" % kind
        assert p.zustand() == ap.ZUSTAND_ARBEITET, kind
    # Der belegte permission-Fehlalarm konkret:
    p = _puls()
    p.fuettere("stderr", PERMISSION_MIT_LIMIT_ZITAT + "\n", kind=ap.KIND_PERMISSION)
    assert p.pruefe() is None, "permission-Zeile mit Limit-Zitat darf nicht stoppen"


def test_e4_werkzeug_selbsttest_loest_keinen_wiederholungs_stopp_aus():
    """(c/e) Der Wiederholungs-Riegel darf einen getypten Werkzeug-Output nicht mehr
    als `kreist` abraeumen — Belegfall MEMO:669 (Projekt-Selbsttest gibt absichtlich
    gleiche STOP-Zeilen aus). Als `tool`-Ereignis zaehlt keiner der Vorkommen."""
    uhr = Uhr()
    p = _puls(uhr=uhr, wiederholung_max=4)
    for _ in range(8):                              # weit ueber WIEDERHOLUNG_MAX
        uhr.tick(1.0)
        p.fuettere("stderr", SELFTEST_STOP_ZEILE, kind=ap.KIND_TOOL)
    assert p.pruefe() is None, "Selbsttest-STOP-Zeilen (tool) duerfen nicht kreisen"
    # Gegenprobe: derselbe Text als unstrukturierter Notbetrieb (kein Typ) KREIST —
    # der Riegel selbst ist intakt, nur der Typ-Eingang ist gefiltert.
    q = _puls(uhr=Uhr(), wiederholung_max=4)
    for _ in range(4):
        q.fuettere("stderr", SELFTEST_STOP_ZEILE)   # Default: unstrukturiert
    t = q.pruefe()
    assert t is not None and t.grund_code == ap.GRUND_KREIST, (
        "der Wiederholungs-Riegel muss im Notbetrieb weiter greifen")


def test_e4_echter_anbieterfall_stoppt_weiter():
    """(d) Belegfall MESSUNG_2026-07-24_gpt56sol_limit.log: der echte Anbieterfehler
    kommt als unstrukturierter stderr-Rohtext (Notbetrieb) und muss weiterhin sofort
    STOPPEN — der Typ-Filter fasst nur getypte Werkzeug-/Modell-Ereignisse an."""
    p = _puls()
    p.fuettere("stderr", LIMIT_ZEILE + "\n")         # Default: unstrukturiert
    t = p.pruefe()
    assert t is not None
    assert t.grund_code == "kontingent_erschoepft"
    assert t.klasse == ap.KLASSE_BLEIBEND
    assert t.riegel == "signal"


def test_e4_werte_1800_900_unveraendert():
    """(f) E4 aendert KEINE Schwelle — nur die Entscheidungsquelle. Die
    --zeige-schwellen-Abnahme belegt dieselben Werte."""
    assert ap.ANLAUF_STILLE_MAX == 1800.0
    assert ap.STILLE_MAX == 900.0
    assert ap.WIEDERHOLUNG_MAX == 4
    assert ap.WIEDERHOLUNG_TRANSIENT_MAX == 20
    assert ap.RIEGEL_STOPP_AUSGESCHLOSSEN == frozenset({
        ap.KIND_TOOL, ap.KIND_MODEL_TEXT, ap.KIND_PERMISSION, ap.KIND_SUBAGENT,
        ap.KIND_STRUKTURIERT_STDERR})


def test_e4_strukturierter_cli_stderr_loest_keinen_signal_stopp_aus():
    """(E4-Nachzug, belegter Produktionspfad MEMO_Pruefer-Ausfaelle.md:672)

    VERENGT durch SYS-KONTINGENT-ROBUST-01 W-KONT-1 (c), NICHT aufgehoben
    (Hans-Go 2026-09-13, Option A; Beleg MEMO_Pruefer-Ausfaelle.md:136-144,
    2026-09-05): Der 2026-09-02-Kompromiss — strukturierter Debug-stderr
    ist kein Riegel-Stoff — bleibt fuer den GESUNDEN Langlaeufer bestehen: (i) NACH
    Antwortbeginn (`antwort_begonnen==True`) und (ii) OHNE erkannte Absage-Signatur
    (blosses Debug-Rauschen) stoppt strukturierter stderr weiterhin NICHT. NUR die
    eng gegatete Ausnahme — erkannte KONTO-Absage-Signatur VOR Antwortbeginn — darf
    jetzt stoppen (eigener Positiv-Test unten). Der `unstrukturiert`-Notbetrieb
    stoppt unveraendert weiter (Gegenprobe)."""
    # (i) NACH Antwortbeginn: der volle Anbieter-Absage-Wortlaut auf strukturiertem
    # stderr eines gesunden Langlaeufers darf KEINEN Signal-Stopp ausloesen.
    p = _puls(cli="opencode")
    p.notiere_ereignis(ap.LaufEreignis(kind=ap.KIND_MODEL_TEXT, source=ap.SOURCE_MODEL))
    assert p.antwort_begonnen is True
    p.fuettere("stderr", LIMIT_ZEILE + "\n",
               kind=ap.KIND_STRUKTURIERT_STDERR)     # ECHTER strukturierter Weg
    assert p.pruefe() is None, "nach Antwortbeginn: strukturierter stderr stoppt nicht"
    assert p.zustand() == ap.ZUSTAND_ARBEITET
    # (ii) OHNE Absage-Signatur (belegter permission-Fehlalarm MEMO:672, kein
    # `error.error=`-Merkmal) — auch im ANLAUF kein Stopp:
    q = _puls(cli="opencode")
    q.fuettere("stderr", PERMISSION_MIT_LIMIT_ZITAT + "\n",
               kind=ap.KIND_STRUKTURIERT_STDERR)
    assert q.pruefe() is None
    # Gegenprobe: derselbe Text im echten `unstrukturiert`-Notbetrieb STOPPT weiter
    # (der Riegel selbst ist intakt, nur der strukturierte Debug-Kanal ist gefiltert).
    r = _puls(cli="opencode")
    r.fuettere("stderr", LIMIT_ZEILE + "\n")          # Default: unstrukturiert
    t = r.pruefe()
    assert t is not None and t.grund_code == "kontingent_erschoepft"
    assert t.riegel == "signal"


def test_e4_strukturierte_konto_absage_im_anlauf_stoppt():
    """SYS-KONTINGENT-ROBUST-01 W-KONT-1 (c) — Positiv-Test der eng gegateten
    Ausnahme (Hans-Go 2026-09-13, Option A).

    Der echte stumme opencode-go-Tod kommt AUSSCHLIESSLICH als strukturierter
    stderr, stdout bleibt leer, `antwort_begonnen==False` (Beleg
    MEMO_Pruefer-Ausfaelle.md:136-144, 2026-09-05: "Monthly usage limit
    reached" nur im stderr_tail; der Sofort-Stopp-Pfad ueber ein getyptes
    stdout-error-Ereignis greift NICHT, der Stille-Riegel toetete erst nach
    1800 s). Eine erkannte KONTO-Absage-Signatur auf strukturiertem stderr VOR
    Antwortbeginn loest jetzt SOFORT einen Signal-Stopp aus — grund_code
    `kontingent_erschoepft`, Klasse bleibend, Riegel `signal` —, damit die
    bestehende Konto-Achse ihn als Infra (Klasse a) aufnimmt, statt 1800 s
    totzulaufen."""
    p = _puls(cli="opencode")
    assert p.antwort_begonnen is False               # reiner Anlauf
    p.fuettere("stderr", LIMIT_ZEILE + "\n", kind=ap.KIND_STRUKTURIERT_STDERR)
    t = p.pruefe()
    assert t is not None, "KONTO-Absage im Anlauf muss stoppen (kein 1800-s-Tod)"
    assert t.grund_code == "kontingent_erschoepft"
    assert t.klasse == ap.KLASSE_BLEIBEND
    assert t.riegel == "signal"
    assert "usage limit has been reached" in t.belegzeile


def test_e4_strukturierter_cli_stderr_loest_keinen_wiederholungs_stopp_aus():
    """(E4-Nachzug) Vier gleichartige fehlerartige Meldungszeilen in 60 s auf dem
    strukturierten stderr duerfen NICHT `kreist` ausloesen; im echten
    `unstrukturiert`-Notbetrieb stoppt genau diese Signatur weiter."""
    uhr = Uhr()
    p = _puls(uhr=uhr, cli="opencode", wiederholung_max=4)
    for _ in range(6):                                # ueber WIEDERHOLUNG_MAX
        uhr.tick(1.0)
        p.fuettere("stderr", SELFTEST_STOP_ZEILE, kind=ap.KIND_STRUKTURIERT_STDERR)
    assert p.pruefe() is None, "strukturierter stderr darf nicht kreisen"
    # Gegenprobe: echter Notbetrieb (kein Typ) KREIST weiter.
    q = _puls(uhr=Uhr(), cli="opencode", wiederholung_max=4)
    for _ in range(4):
        q.fuettere("stderr", SELFTEST_STOP_ZEILE)     # Default: unstrukturiert
    t = q.pruefe()
    assert t is not None and t.grund_code == ap.GRUND_KREIST, (
        "der Wiederholungs-Riegel muss im Notbetrieb weiter greifen")


# --------------------------------------------------------------------------- #
# SYS-HERKUNFT-01 E4 — HAENGER-WURZELFIX (2026-09-02): die Stille-Uhr
# (`last_activity_at`) reagiert bei einem STRUKTURIERT angebundenen CLI nur noch
# auf Antwort-Fortschritt (getypte stdout-Ereignisse ueber `notiere_ereignis`).
# Der reine Debug-/Protokoll-stderr (`KIND_STRUKTURIERT_STDERR`) zaehlt weiter
# Bytes, frischt die Stille-Uhr aber NICHT mehr — sonst hielte ein Lauf, der
# pausenlos nur stderr-Debug spuckt und nie antwortet, den Anlauf-Riegel (1800 s)
# endlos zurueck und haenge unbegrenzt. Werte 1800/900 unveraendert.
# --------------------------------------------------------------------------- #

def test_haenger_wurzelfix_nur_strukturierter_stderr_laeuft_in_die_stille():
    """(a) Ein strukturierter Lauf, der NUR stderr-Debug liefert und NIE ein
    stdout-Ereignis, wird nicht mehr kuenstlich am Leben gehalten: die Stille-Uhr
    laeuft, der Anlauf-Riegel (1800 s) greift, der Lauf endet `still`.

    Repliziert die EXAKTE cli_adapter._lies-Doppelnaht fuer strukturierten stderr:
    `fuettere(..., KIND_STRUKTURIERT_STDERR)` UND direkt danach
    `notiere_ereignis(LaufEreignis(kind=KIND_STRUKTURIERT_STDERR, ...))`. Beide
    Naehte muessen die Uhr in Ruhe lassen, sonst bliebe der Fix ein Pflaster."""
    uhr = Uhr()
    p = _puls(uhr=uhr, cli="opencode", stille_max=900.0, anlauf_stille_max=1800.0)
    start = p.last_activity_at
    for _ in range(5):                                # 5 * 300 s = 1500 s < 1800
        uhr.tick(300.0)
        p.fuettere("stderr", "timestamp=2026-09-02T10:00:00Z level=DEBUG heartbeat\n",
                   kind=ap.KIND_STRUKTURIERT_STDERR)
        p.notiere_ereignis(ap.LaufEreignis(
            kind=ap.KIND_STRUKTURIERT_STDERR, stream=ap.STREAM_STDERR, text="debug"))
        # Die Uhr bleibt stehen — reiner Debug-stderr ist KEIN Antwort-Fortschritt.
        assert p.last_activity_at == start, "Debug-stderr darf die Stille-Uhr nicht frischen"
    assert p.antwort_begonnen is False
    assert p._stille_budget() == 1800.0               # Anlauf-Budget haelt
    assert p.pruefe() is None, "1500 s Ruhe < 1800 s: noch nicht still"
    uhr.tick(400.0)                                   # jetzt 1900 s Ruhe > 1800
    t = p.pruefe()
    assert t is not None and t.grund_code == ap.GRUND_STILL
    assert t.riegel == "stille"
    assert "Anlauf" in t.belegzeile, "Anlauf-Variante im Protokoll"
    assert p.bytes_stderr > 0, "Bytes wurden trotzdem gezaehlt (Metrik intakt)"


def test_haenger_wurzelfix_stdout_ereignisse_halten_lauf_lebendig_trotz_stderr():
    """(b) Ein strukturierter Lauf mit echten stdout-Ereignissen dazwischen bleibt
    lebendig — kein Fehl-Stopp, auch wenn reiner Debug-stderr dazwischenliegt. Der
    E2-Herzschlag fuer getypte stdout-Ereignisse (model_text/tool/activity/unknown)
    ist intakt."""
    uhr = Uhr()
    p = _puls(uhr=uhr, cli="opencode", stille_max=900.0, anlauf_stille_max=1800.0)
    kinds = [ap.KIND_MODEL_TEXT, ap.KIND_TOOL, ap.KIND_ACTIVITY, ap.KIND_UNKNOWN]
    for i in range(12):                               # kumuliert 12 * 800 = 9600 s
        uhr.tick(500.0)
        p.fuettere("stderr", "level=DEBUG rauschen\n", kind=ap.KIND_STRUKTURIERT_STDERR)
        assert p.pruefe() is None, "Runde %d: Debug-stderr allein darf nicht stoppen" % i
        uhr.tick(300.0)                               # zusammen 800 s je Runde
        p.notiere_ereignis(ap.LaufEreignis(
            kind=kinds[i % len(kinds)], source=ap.SOURCE_MODEL, text="happen %d" % i))
        assert p.last_activity_at == uhr.t, "echtes stdout-Ereignis frischt die Uhr"
        assert p.pruefe() is None, "stdout-Ereignis muss den Lauf lebendig halten"
    assert p.zustand() == ap.ZUSTAND_ARBEITET


def test_haenger_wurzelfix_unstrukturierter_stderr_frischt_die_uhr_weiter():
    """(c) Der `unstrukturiert`-Notbetrieb ist UNVERAENDERT: dort ist stderr das
    einzige Signal und frischt die Stille-Uhr weiter. Kumuliert weit ueber dem
    Budget, aber jeder Happen frischt -> nie faelschlich still."""
    uhr = Uhr()
    p = _puls(uhr=uhr, stille_max=900.0)              # Anlauf-Budget max(1800,900)
    start = p.last_activity_at
    for _ in range(10):                               # kumuliert 10 * 400 = 4000 s
        uhr.tick(400.0)
        p.fuettere("stderr", "arbeite... noch dabei\n")   # Default: unstrukturiert
        assert p.last_activity_at == uhr.t, "Notbetrieb: stderr IST der Herzschlag"
        assert p.pruefe() is None
    assert p.last_activity_at > start
    assert p.zustand() == ap.ZUSTAND_ARBEITET


def test_haenger_wurzelfix_bytes_stderr_zaehlt_strukturierten_stderr_weiter():
    """(d) Die Byte-Zaehlung `bytes_stderr` fuer strukturierten stderr bleibt
    korrekt (Metrik/Beobachtung), waehrend die Stille-Uhr unberuehrt bleibt."""
    uhr = Uhr()
    p = _puls(uhr=uhr, cli="opencode")
    start = p.last_activity_at
    uhr.tick(50.0)
    text = "level=DEBUG mehrbyte-rauschen äöü\n"
    p.fuettere("stderr", text, kind=ap.KIND_STRUKTURIERT_STDERR)
    assert p.bytes_stderr == len(text.encode("utf-8")), "Bytes exakt gezaehlt"
    assert p.bytes_stdout == 0
    assert p.last_activity_at == start, "Uhr unberuehrt trotz gezaehlter Bytes"
