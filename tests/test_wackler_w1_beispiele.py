# -*- coding: utf-8 -*-
"""Beispiel-Tests Welle W1 (SYS-WACKLER-01, #2670): Starter-Test r5 reparieren.

Bauplan: BAUPLAN_SYS-WACKLER-01.md (Archiv),
Ebene A, W1, "Beispiele zur Abnahme" (Beispiele 1 bis 3). Geschrieben VOR dem Bau.

Die Tests rufen den echten Test `test_r5_fremder_aufrufer_cwd_kind_arbeitet_im_starter_repo`
(tests/test_graph_starter.py) als Funktion auf. Das Kind ist echt (WMI-Start); nur die
Lebend-Abfrage `prozess_kennung._pid_alive` wird NACH dem Start nachgestellt (Testweiche).
Heute (Fassung mit sofortiger Abfrage `assert gs._pk()._pid_alive(start.pid) is False`):
Beispiel 2 und 3 rot; Beispiel 1 rot nur, wenn das Rennen im Lauf zufaellig trifft.
Nach dem Bau (Wartebedingung `warte_bis`): alle drei gruen.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts"))
sys.path.insert(0, str(_REPO / "tests"))

from start_hilfe import verborgen_kwargs  # noqa: E402
import graph_starter as gs  # noqa: E402
import test_graph_starter as tgs  # noqa: E402

pytestmark = [
    pytest.mark.skipif(os.name != "nt", reason="echter Windows-WMI-Start"),
    pytest.mark.schwer(
        warum_nicht_leichter="r5 startet ein echtes Kind ueber WMI; das Rennen zwischen Endmarke und Prozessende "
                             "laesst sich nur mit einem echten Kindprozess belegen",
        zustaendig="ticket-2670"),
]

# Toleranz zur 5-s-Kappe von `tests/_warten.py` (Takt 0,05 s plus Aufruf-Overhead).
# Wert 1,5 s · Quelle: Mess-Toleranz der Probe, keine Produktgrenze · Folge: ein
# Rot nach mehr als 6,5 s gilt als "Kappe nicht erreicht".
KAPPE_S = 5.0
TOLERANZ_S = 1.5


def _r5(tmp_path, monkeypatch):
    tgs.test_r5_fremder_aufrufer_cwd_kind_arbeitet_im_starter_repo(tmp_path, monkeypatch)


class _Nachbildung:
    """Stellt die Lebend-Abfrage NACH dem Start nach: bis `verzoegerung_s` nach der
    Rueckkehr von `_starte_lauf` meldet sie 'lebt' (True); `None` = nie beendet."""

    def __init__(self, monkeypatch, verzoegerung_s):
        self.pk = gs._pk()
        self.verzoegerung_s = verzoegerung_s
        self.t_rueck = None
        self.pid = None
        self.letzte_abfrage = None
        original_start = gs._starte_lauf
        original_alive = self.pk._pid_alive

        def start(*args, **kwargs):
            lauf = original_start(*args, **kwargs)
            self.pid = lauf.pid
            self.t_rueck = time.monotonic()
            return lauf

        def alive(pid):
            if self.pid is not None and pid == self.pid:
                self.letzte_abfrage = time.monotonic()
                if (self.verzoegerung_s is None
                        or time.monotonic() < self.t_rueck + self.verzoegerung_s):
                    return True
            return original_alive(pid)

        monkeypatch.setattr(gs, "_starte_lauf", start)
        monkeypatch.setattr(self.pk, "_pid_alive", alive)


# Zeitgrenze fuers Beenden des zweiten Testlaufs. Wert 30 s · Quelle: Schaetzung (kein Messwert),
# grosszuegig fuer ein Ende per terminate auf Windows (H6: Wert da, darf grosszuegig sein) ·
# Folge: danach kill; ein haengender Last-Lauf blockiert den Test nie laenger.
LAST_ENDE_S = 30


# Last-Datei: tests/test_befunde.py (61 reine Python-Tests, ca. 41 s Eigenlaufzeit, gemessen).
# Begruendung: startet selbst keine Kindprozesse (kein subprocess/Popen/os.system, keine schwer-Marke;
# `testgate_klassen.schwer_befunde` leer, scripts/befunde.py ohne subprocess). So raeumt terminate() des
# pytest-Elternprozesses unter Windows nichts Verwaistes zurueck (die frueher gewaehlte
# tests/test_graph_stopp.py startete endlose Dummy-Prozesse).
LAST_DATEI = "tests/test_befunde.py"


def _starte_zweiten_testlauf():
    """Echter zweiter pytest-Lauf als Hintergrund-Last (reine Python-Testdatei ohne Kindprozesse, keine
    gemeinsamen Dateien mit r5); stdin/stdout/stderr nie am Terminal."""
    return subprocess.Popen(
        [sys.executable, "-m", "pytest", LAST_DATEI, "-q", "-p", "no:cacheprovider"],
        cwd=str(_REPO), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        **verborgen_kwargs())


def test_w1_b1_zwanzig_laeufe_hintereinander_unter_last_kein_rot(tmp_path):
    """Beispiel 1: 20 Laeufe hintereinander, dazu ein echter zweiter Testlauf als Last, keiner rot.

    Heute rot nur, wenn das Rennen trifft (Wirkung ungemessen); die verlaesslich rote
    Probe ist Beispiel 2."""
    last = _starte_zweiten_testlauf()
    starts = 1
    last_lief_je_durchgang = 0
    try:
        for i in range(20):
            if last.poll() is not None:        # zweiter Lauf fertig: neu starten, Last bleibt ueber alle 20
                last = _starte_zweiten_testlauf()
                starts += 1
            if last.poll() is None:
                last_lief_je_durchgang += 1
            lauf_dir = tmp_path / ("lauf%02d" % i)
            lauf_dir.mkdir()
            mp = pytest.MonkeyPatch()
            try:
                _r5(lauf_dir, mp)
            finally:
                mp.undo()
    finally:
        last.terminate()
        try:
            last.wait(timeout=LAST_ENDE_S)
        except subprocess.TimeoutExpired:
            last.kill()
            last.wait(timeout=LAST_ENDE_S)
    # Nachweis: der zweite Lauf war echt da (mindestens ein Start) und lief bei Beginn der Durchgaenge
    assert starts >= 1
    assert last_lief_je_durchgang >= 1, "der zweite Testlauf lief in keinem Durchgang"


def test_w1_b2_kind_endet_eine_sekunde_spaeter_test_haelt_stand(tmp_path, monkeypatch):
    """Beispiel 2: Das Kind endet ca. 1 s nach der Rueckkehr des Starters. Die neue Fassung wartet
    und ist gruen; die alte fragt sofort und ist rot ("assert True is False")."""
    _Nachbildung(monkeypatch, verzoegerung_s=1.0)
    _r5(tmp_path, monkeypatch)


def test_w1_b3_kind_endet_nie_rot_nach_hoechstens_fuenf_sekunden_mit_meldung(tmp_path, monkeypatch):
    """Beispiel 3: Das Kind endet nie. Der Test wird nach hoechstens 5 s (plus Toleranz) rot, mit
    der Meldung des Warte-Helfers (`tests/_warten.py`) und dem letzten Wert der Lebend-Abfrage."""
    nach = _Nachbildung(monkeypatch, verzoegerung_s=None)
    with pytest.raises(AssertionError) as exc:
        _r5(tmp_path, monkeypatch)
    meldung = str(exc.value)
    dauer = time.monotonic() - nach.t_rueck
    assert "Deckel %s s" % KAPPE_S in meldung, meldung       # Meldung des Warte-Helfers
    assert "letzter Wert: True" in meldung, meldung          # letzter Wert der Lebend-Abfrage
    assert dauer <= KAPPE_S + TOLERANZ_S, dauer
