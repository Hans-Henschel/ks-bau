# -*- coding: utf-8 -*-
"""Tests fuer T6 Etappe 2 (SYS-TESTGATE-01): scripts/tor_metrik.py.

Gemessen wird die FORM (promtool-kompatible Prometheus-Textfile-Zeilen),
die Atomaritaet (*.prom.tmp -> os.replace, kein Temp-Rest), das Abschalten
ohne KS_TOR_TEXTFILE_DIR (genau eine Log-Zeile je Prozess), das best-effort
Verhalten an kaputten Zielen und die prozessuebergreifende Serialisierung der
Zaehler-Fortschreibung (NB1 + NB3).

NB3 (Audit R3 2/2 NO-GO): die Sperre ist eine permanente Datei mit
Bytebereichs-Sperre (Windows ``msvcrt.locking``, POSIX ``fcntl.flock``;
Vorbild ``scripts/bench_live_record.py``); das Betriebssystem gibt die Sperre bei
Prozess-Ende frei, kein Raeumen. Tests (b)/(c) starten einen Halter-Prozess
(multiprocessing, NICHT Threads -- Threads teilen den File-Handle, da kann
die Bytebereichs-Sperre ueber denselben Handle nichts wegnehmen).

Der fruehere Tor-Schreiber (``schreibe_tor_prom``, ``ks_tor_<set>.prom``) ist
entfernt (GL-23 E1); die Sperr- und Schreibweg-Tests laufen ueber
``schreibe_start_zaehler`` (``ks_last_<set>.prom``), den einzigen Verbraucher.
"""

from __future__ import annotations

import multiprocessing
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (_REPO, os.path.join(_REPO, "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import tor_metrik  # noqa: E402
from _warten import warte_bis  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="die Datei-Sperre wird von einem zweiten Prozess gehalten (multiprocessing); Threads teilen den Datei-Griff und bewiesen die Sperre nicht",
    zustaendig="SYS-SCHLANK-01",
)


# --- Multiprocessing-Helfer (top-level wegen spawn-Pickle) --------------------


def _prozess_increment(ordner_str: str, set_id: str, idx: int) -> bool:
    """Schreibt im Unterprozess genau +1 auf ``set_id``. ``idx`` dient nur
    dazu, dass ``starmap`` unterschiedliche Args hat; das eigentliche Set-ID
    steht im Argument."""
    os.environ["KS_TOR_TEXTFILE_DIR"] = ordner_str
    import tor_metrik as tm  # lokaler Re-Import ist im Subprozess frisch
    return tm.schreibe_start_zaehler(set_id, {"git": {"erfolg": 1}})


def _halter_lock(ordner_str: str, set_id: str, halt_seconds: float,
                 ready_pfad: str) -> None:
    """Haelt die OS-Sperre fuer ``halt_seconds``; schreibt ``ready_pfad`` als
    Synchronpunkt fuer den Elternprozess, sobald die Sperre erworben ist.
    Blockierend (Windows ``LK_LOCK``, POSIX ``flock``) -- ein Parallel-Prozess
    kann hier nur nicht-blockierend scheitern (das ist genau, was die Tests
    messen)."""
    import tor_metrik as tm
    pfad = tm._sperre_name(ordner_str, set_id, "ks_last")
    tm._sperre_anlegen(pfad)
    fh = open(pfad, "r+b")
    try:
        tm._os_lock_blocking(fh)
        with open(ready_pfad, "w", encoding="ascii") as rf:
            rf.write("ready")
        try:
            time.sleep(halt_seconds)
        finally:
            try:
                tm._os_unlock(fh)
            except OSError:
                pass
    finally:
        fh.close()


def _warte_auf_ready(ready_pfad: Path, max_sekunden: float = 60.0) -> None:
    """Wartet (``warte_bis``), bis ``ready_pfad`` existiert; bricht nach Deckel ab.

    Deckel 60 s statt 5 s -- Quelle: Lauf 40973019595 scheiterte an den 5 s, weil
    der Start eines Unterprozesses (spawn, Import) auf dem belasteten Runner laenger
    dauerte. Konsequenz: ein bereiter Halter wird im Takt von ``warte_bis`` sofort
    bemerkt, der Deckel kostet nur im Fehlerfall Zeit.
    """
    warte_bis(ready_pfad.exists, max_sekunden,
              f"Halter-Prozess nicht rechtzeitig bereit: {ready_pfad}")


# --- Fixtures ----------------------------------------------------------------

_DELTA = {"git": {"erfolg": 1}}  # ein erfolgreicher git-Start -> ks_prozessstart_total


@pytest.fixture()
def tor_dir(tmp_path: Path, monkeypatch) -> Path:
    ordner = tmp_path / "textfile"
    ordner.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(ordner))
    return ordner


# --- W-TESTGATE-T6-MON-7: Suite-Umlenkung weg vom echten Messordner ---------


def _unter(kind: str, eltern: str) -> bool:
    kind_n = os.path.normcase(os.path.abspath(kind))
    eltern_n = os.path.normcase(os.path.abspath(eltern))
    try:
        return os.path.commonpath([kind_n, eltern_n]) == eltern_n
    except ValueError:  # verschiedene Laufwerke -> sicher nicht darunter
        return False


def test_suite_lenkt_tor_textfile_dir_auf_wegwerf_ordner():
    """tests/conftest.py setzt KS_TOR_TEXTFILE_DIR unbedingt auf einen
    mkdtemp-Ordner -- nie der systemweit gesetzte echte Messordner."""
    wert = os.environ.get("KS_TOR_TEXTFILE_DIR", "")
    assert wert, "conftest muss KS_TOR_TEXTFILE_DIR setzen"
    assert os.path.normcase(os.path.abspath(wert)) != os.path.normcase(
        r"C:\prometheus\textfile")
    assert _unter(wert, tempfile.gettempdir()), wert
    assert os.path.basename(wert).startswith("ks_tor_textfile_test_")


def test_schreibaufruf_ohne_setenv_landet_im_wegwerf_ordner():
    """Start-Zaehler OHNE eigenes setenv -> Datei entsteht im Wegwerf-Ordner der Suite."""
    ordner = Path(os.environ["KS_TOR_TEXTFILE_DIR"])
    set_id = f"mon7-pruefling-{os.getpid()}"
    assert tor_metrik.schreibe_start_zaehler(set_id, _DELTA) is True
    datei = ordner / f"ks_last_{set_id}.prom"
    assert datei.is_file()
    assert _unter(str(datei), tempfile.gettempdir())


# --- Form: Prometheus-Textfile-Zeilen ----------------------------------------


def test_format_zaehler_zeilen_ascii_zeilenende(tor_dir: Path):
    assert tor_metrik.schreibe_start_zaehler("ticket-9001", _DELTA) is True
    text = (tor_dir / "ks_last_ticket-9001.prom").read_text(encoding="ascii")
    assert text.endswith("\n")
    assert "\r" not in text
    assert "# TYPE ks_prozessstart_total counter" in text
    messzeile = 'ks_prozessstart_total{set="ticket-9001",art="git",ergebnis="erfolg"} 1.0'
    assert messzeile in text
    # HELP kommt vor TYPE, TYPE vor der Messzeile (Reihenfolge je Block).
    zeilen = text.splitlines()
    kopf = next(z for z in zeilen if z.startswith("# HELP ks_prozessstart_total "))
    assert zeilen.index(kopf) < zeilen.index("# TYPE ks_prozessstart_total counter") \
        < zeilen.index(messzeile)


def test_label_werte_werden_escaped(tor_dir: Path):
    assert tor_metrik.schreibe_start_zaehler('set"x', _DELTA) is True
    # Dateiname: " wird im Dateinamen ersetzt -> ks_last_set_x.prom
    text = (tor_dir / "ks_last_set_x.prom").read_text(encoding="ascii")
    assert 'set="set\\"x"' in text
    assert tor_metrik.schreibe_start_zaehler("a\nb", _DELTA) is True
    text = (tor_dir / "ks_last_a_b.prom").read_text(encoding="ascii")
    assert 'set="a\\nb"' in text
    # Nicht-ASCII wird ersetzt, nie geworfen.
    assert tor_metrik.schreibe_start_zaehler("s\u00e9\u00e4t", _DELTA) is True


# --- Atomaritaet -------------------------------------------------------------


def test_atomar_kein_tmp_rest(tor_dir: Path):
    for _ in range(3):
        assert tor_metrik.schreibe_start_zaehler("ticket-9001", _DELTA) is True
        assert list(tor_dir.glob("*.tmp")) == []
    assert (tor_dir / "ks_last_ticket-9001.prom").is_file()


# --- Ohne Env aus / kaputtes Ziel best-effort --------------------------------


def test_ohne_env_aus_ohne_datei_und_ohne_wurf(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("KS_TOR_TEXTFILE_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    assert tor_metrik.schreibe_start_zaehler("s", _DELTA) is False
    assert list(tmp_path.iterdir()) == []
    assert capsys.readouterr().err == ""


def test_kaputtes_ziel_ist_kein_fehler(monkeypatch, tmp_path, capsys):
    blockierer = tmp_path / "kein-ordner"
    blockierer.write_text("x", encoding="utf-8")  # Datei, unter der kein Ordner entstehen kann
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", str(blockierer / "unter"))
    assert tor_metrik.schreibe_start_zaehler("s", _DELTA) is False
    assert "nicht geschrieben" in capsys.readouterr().err


def test_schreiber_wirft_nie(monkeypatch, tor_dir, capsys):
    # os.replace scheitert, weil das Ziel ein VERZEICHNIS ist -> geschluckt,
    # kein Temp-Rest (der unique Tempname wird aufgeraeumt).
    (tor_dir / "ks_last_s.prom").mkdir()
    assert tor_metrik.schreibe_start_zaehler("s", _DELTA) is False
    assert list(tor_dir.glob("*.tmp")) == []
    assert "nicht geschrieben" in capsys.readouterr().err


# --- Sperre: prozessuebergreifende Serialisierung (NB1, Befund 2; NB3) ------
#
# Threads teilen den File-Handle; dort kann ``msvcrt.locking`` keine
# parallelen Halter simulieren. Deshalb multiprocessing fuer die echten
# Prozess-Tests (a/b/c). Thread-Tests bleiben als schwaechere Stufe.


def test_parallele_fortschreibung_threads_zaehlt_beide(tor_dir: Path):
    """Zwei ueberlappende Threads desselben Sets verlieren keinen Lauf:
    die Sperre serialisiert Lesen-Addieren-Schreiben -> Zaehler +2."""
    ergebnisse = []

    def _lauf():
        ergebnisse.append(tor_metrik.schreibe_start_zaehler("parallel", _DELTA))

    threads = [threading.Thread(target=_lauf) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)
    assert ergebnisse == [True, True]
    text = (tor_dir / "ks_last_parallel.prom").read_text(encoding="ascii")
    assert 'ks_prozessstart_total{set="parallel",art="git",ergebnis="erfolg"} 2.0' in text


def test_parallele_fortschreibung_8_prozesse_zaehlt_8(tor_dir: Path):
    """NB3 (a): N=8 Prozesse (multiprocessing, nicht nur Threads) je +1 ->
    die OS-Sperre serialisiert ueber Prozess-Grenzen hinweg, Zaehler +8."""
    n = 8
    pool_args = [(str(tor_dir), "parallel-n", i) for i in range(n)]
    with multiprocessing.Pool(n) as pool:
        ergebnisse = pool.starmap(_prozess_increment, pool_args)
    assert ergebnisse == [True] * n
    text = (tor_dir / "ks_last_parallel-n.prom").read_text(encoding="ascii")
    assert (f'ks_prozessstart_total{{set="parallel-n",art="git",'
            f'ergebnis="erfolg"}} {float(n)}') in text


def test_sperre_gehalten_zweiter_prozess_ueberspringt(tor_dir: Path,
                                                      capsys):
    """NB3 (b): zweiter Prozess haelt die Sperre -> Aufruf endet innerhalb
    ~2,5 s mit Log-Zeile, Zaehler unveraendert, kein Wurf. Multiprocessing
    statt Thread -- Threads teilen den File-Handle und koennen die Sperre
    nicht parallel halten."""
    ready = tor_dir / "ready_held.txt"
    halter = multiprocessing.Process(
        target=_halter_lock,
        args=(str(tor_dir), "set_held", 5.0, str(ready)))
    halter.start()
    try:
        _warte_auf_ready(ready)
        start = time.monotonic()
        ergebnis = tor_metrik.schreibe_start_zaehler("set_held", _DELTA)
        dauer = time.monotonic() - start
    finally:
        halter.join(timeout=10)
        if halter.is_alive():
            halter.terminate()
            halter.join(timeout=2)
    assert ergebnis is False
    # Frist 2,0 s + Puffer fuer Log/Return/Cleanup.
    assert 2.0 <= dauer <= 2.6, f"erwartet ~2,0 s, war {dauer:.2f} s"
    assert not (tor_dir / "ks_last_set_held.prom").exists()
    err = capsys.readouterr().err
    assert err.count("Start-Zaehler-Fortschreibung uebersprungen (Sperre)") == 1


def test_sperre_nach_hartem_kill_sofort_frei(tor_dir: Path):
    """NB3 (c): Halter-Prozess wird hart beendet (terminate) -> naechster
    Aufruf erhaelt die Sperre sofort (Windows gibt sie bei Prozess-Tod frei)
    und zaehlt. Kein 2-s-Warten."""
    ready = tor_dir / "ready_killed.txt"
    halter = multiprocessing.Process(
        target=_halter_lock,
        args=(str(tor_dir), "set_kill", 30.0, str(ready)))
    halter.start()
    try:
        _warte_auf_ready(ready)
        # Halter laeuft jetzt und haelt die Sperre fest (LK_LOCK). Hart
        # beenden -- bei Windows schliesst das die Handles und gibt die
        # Sperre frei.
        halter.terminate()
        halter.join(timeout=5)
        assert not halter.is_alive(), "Halter liess sich nicht beenden"
        start = time.monotonic()
        ergebnis = tor_metrik.schreibe_start_zaehler("set_kill", _DELTA)
        dauer = time.monotonic() - start
    finally:
        if halter.is_alive():
            halter.terminate()
            halter.join(timeout=2)
    assert ergebnis is True
    # Die Sperre muss SOFORT verfuegbar sein -- kein 2-s-Warten.
    assert dauer < 1.0, f"sollte sofort klappen, war {dauer:.2f} s"
    text = (tor_dir / "ks_last_set_kill.prom").read_text(encoding="ascii")
    assert 'ks_prozessstart_total{set="set_kill",art="git",ergebnis="erfolg"} 1.0' in text


def test_rechtefehler_am_anlegen_wartet_bis_zur_frist_dann_laut(
        tor_dir: Path, monkeypatch, capsys):
    """NB3 (d), neu gefasst (W-TESTBAU-SPERRE-1 Beispiel 3): dauerhafter
    ``PermissionError`` beim Anlegen -> ``False``, kein Wurf, beide Log-Zeilen;
    er wird bis zur Frist wiederholt (mehr als ein Versuch), das Fristende ist
    laut und von "Sperre gehalten" unterscheidbar. Frist klein per monkeypatch
    (V3), kein 2-s-Warten im Test."""
    aufrufe: list = []
    frist_s = 0.32

    def _raise_oserror(pfad):
        aufrufe.append(pfad)
        raise PermissionError(13, "Permission denied", pfad)
    monkeypatch.setattr(tor_metrik, "_sperre_anlegen", _raise_oserror)
    monkeypatch.setattr(tor_metrik, "SPERRE_WARTE_SEKUNDEN", frist_s)
    start = time.monotonic()
    ergebnis = tor_metrik.schreibe_start_zaehler("set_d", _DELTA)
    ende = time.monotonic()
    assert ergebnis is False
    assert len(aufrufe) > 1, f"erwartet Wiederholung, Versuche: {len(aufrufe)}"
    dauer = ende - start
    assert dauer >= frist_s, f"Frist {frist_s} s nicht ausgeschoepft: {dauer:.2f} s"
    assert dauer < 5.0, f"Obergrenze grosszuegig 5 s, war {dauer:.2f} s"
    err = capsys.readouterr().err
    assert "nicht anlegbar" in err
    assert "Permission denied" in err
    assert "Start-Zaehler-Fortschreibung uebersprungen" in err
    # Rechtefehler ist ueber "nicht anlegbar" + Fehlertext von "Sperre gehalten"
    # (nur die Folge-Zeile) unterscheidbar.


def test_anlegen_permissionerror_kein_versuch_nach_fristende_scheinuhr(
        tor_dir: Path, monkeypatch, capsys):
    """Fristnachweis deterministisch (V3): Scheinuhr statt Echtzeit. ``sleep``
    rueckt die Scheinzeit vor, kein echtes Warten. Dauerhafter ``PermissionError``
    beim Anlegen -> mehr als ein Versuch, KEIN Versuch bei Scheinzeit >= Fristende,
    Ergebnis ``False``, laute Zeile."""

    class _Scheinuhr:
        def __init__(self):
            self.jetzt = 1000.0

        def monotonic(self):
            return self.jetzt

        def sleep(self, sekunden):
            self.jetzt += sekunden

        def __getattr__(self, name):  # uebrige ``time``-Attribute durchreichen
            return getattr(time, name)

    uhr = _Scheinuhr()
    monkeypatch.setattr(tor_metrik, "time", uhr)
    frist_s = 0.32
    monkeypatch.setattr(tor_metrik, "SPERRE_WARTE_SEKUNDEN", frist_s)
    fristende = uhr.jetzt + frist_s
    versuche: list = []

    def _verweigert(pfad):
        versuche.append(uhr.jetzt)
        raise PermissionError(13, "Permission denied", pfad)
    monkeypatch.setattr(tor_metrik, "_sperre_anlegen", _verweigert)

    ergebnis = tor_metrik.schreibe_start_zaehler("set_schein", _DELTA)
    assert ergebnis is False
    assert len(versuche) > 1, f"erwartet Wiederholung, Versuche: {len(versuche)}"
    assert all(t < fristende for t in versuche), (
        f"Versuch bei/nach Fristende {fristende}: {versuche}")
    err = capsys.readouterr().err
    assert "nicht anlegbar" in err
    assert "Permission denied" in err


def test_anderer_oserror_am_anlegen_genau_ein_versuch_kein_warten(
        tor_dir: Path, monkeypatch, capsys):
    """Nicht ``PermissionError`` (z. B. Pfad weg): genau ein Versuch, sofort
    ``False``, beide Log-Zeilen, kein Wurf -- wie vor W-TESTBAU-SPERRE-1."""
    aufrufe: list = []

    def _raise_oserror(pfad):
        aufrufe.append(pfad)
        raise OSError(5, "Input/output error", pfad)
    monkeypatch.setattr(tor_metrik, "_sperre_anlegen", _raise_oserror)
    # Frist gross: ein Warten wuerde den Test sichtbar verlaengern (Frist 30 s).
    monkeypatch.setattr(tor_metrik, "SPERRE_WARTE_SEKUNDEN", 30.0)
    start = time.monotonic()
    ergebnis = tor_metrik.schreibe_start_zaehler("set_d2", _DELTA)
    dauer = time.monotonic() - start
    assert ergebnis is False
    assert len(aufrufe) == 1
    assert dauer < 5.0, f"kein Warten erwartet, war {dauer:.2f} s"
    err = capsys.readouterr().err
    assert "nicht anlegbar" in err
    assert "Start-Zaehler-Fortschreibung uebersprungen" in err


def test_sperre_erwerben_mit_grund_gestoert_bei_oserror(
        tor_dir: Path, monkeypatch, capsys):
    """#3028 Audit: nur ein echter Mechanik-Fehler ist ``gestoert`` -- ein
    OSError beim Anlegen (kein Frist-Ablauf an einer gehaltenen Sperre)."""
    def _raise_oserror(pfad):
        raise OSError(5, "Input/output error", pfad)
    monkeypatch.setattr(tor_metrik, "_sperre_anlegen", _raise_oserror)
    monkeypatch.setattr(tor_metrik, "SPERRE_WARTE_SEKUNDEN", 30.0)
    fh, grund = tor_metrik._sperre_erwerben_mit_grund(
        str(tor_dir), "set_klass", "ks_test")
    assert fh is None and grund == tor_metrik.SPERRE_GESTOERT


def test_sperre_erwerben_mit_grund_belegt_bei_gehaltener_sperre(
        tor_dir: Path, monkeypatch):
    """#3028 Audit: Frist-Ablauf an einer von einem anderen Halter belegten
    Sperre heisst ``belegt``, nicht ``gestoert``."""
    halter = tor_metrik._sperre_erwerben(str(tor_dir), "set_klass2", "ks_test")
    assert halter is not None
    monkeypatch.setattr(tor_metrik, "SPERRE_WARTE_SEKUNDEN", 0.05)
    try:
        fh, grund = tor_metrik._sperre_erwerben_mit_grund(
            str(tor_dir), "set_klass2", "ks_test")
    finally:
        tor_metrik._sperre_freigeben(halter)
    assert fh is None and grund == tor_metrik.SPERRE_BELEGT


def test_sperre_freie_sperre_nach_stillstand_vor_erstem_versuch(
        tor_dir: Path, monkeypatch):
    """#5658 T2: steht der Prozess zwischen Frist-Beginn und erstem Sperr-Versuch
    laenger als die Frist (ueberlasteter Runner) und niemand haelt die Sperre,
    wird sie versucht und erworben, nicht ungeprueft ``belegt`` gemeldet.
    Scheinuhr statt Echtzeit (V3)."""

    class _Scheinuhr:
        def __init__(self):
            self.jetzt = 1000.0

        def monotonic(self):
            return self.jetzt

        def sleep(self, sekunden):
            self.jetzt += sekunden

        def __getattr__(self, name):  # uebrige ``time``-Attribute durchreichen
            return getattr(time, name)

    uhr = _Scheinuhr()
    monkeypatch.setattr(tor_metrik, "time", uhr)
    original = tor_metrik._sperre_anlegen

    def _anlegen_mit_stillstand(pfad):
        ergebnis = original(pfad)
        uhr.jetzt += tor_metrik.SPERRE_WARTE_SEKUNDEN + 1.0
        return ergebnis
    monkeypatch.setattr(tor_metrik, "_sperre_anlegen", _anlegen_mit_stillstand)

    fh, grund = tor_metrik._sperre_erwerben_mit_grund(
        str(tor_dir), "set_stillstand", "ks_test")
    try:
        assert grund == tor_metrik.SPERRE_ERWORBEN
        assert fh is not None
    finally:
        if fh is not None:
            tor_metrik._sperre_freigeben(fh)


def test_warte_bis_gelingt_nach_mehreren_runden_und_gibt_wahren_wert():
    """``warte_bis`` liest neu, bis die Bedingung wahr ist; Rückgabe ist der
    letzte wahre Wert."""
    runden: list = []

    def _bedingung():
        runden.append(1)
        return "fertig" if len(runden) >= 3 else None
    assert warte_bis(_bedingung, 30.0, "nie") == "fertig"
    assert len(runden) == 3


def test_warte_bis_deckel_meldung_nennt_takt_deckel_und_letzten_wert():
    from _warten import TAKT_SEKUNDEN
    with pytest.raises(AssertionError) as info:
        warte_bis(lambda: 0, 0.2, "Ereignis blieb aus")
    text = str(info.value)
    assert "Ereignis blieb aus" in text
    assert str(TAKT_SEKUNDEN) in text
    assert "0.2" in text
    assert "letzter Wert: 0" in text


def test_warte_bis_retryerror_aus_bedingung_laeuft_unveraendert_durch():
    import tenacity
    eigener = tenacity.RetryError(None)

    def _bedingung():
        raise eigener
    with pytest.raises(tenacity.RetryError) as info:
        warte_bis(_bedingung, 5.0, "egal")
    assert info.value is eigener


def test_warte_bis_ausnahme_aus_bedingung_laeuft_durch():
    def _bedingung():
        raise KeyError("aus der Bedingung")
    with pytest.raises(KeyError):
        warte_bis(_bedingung, 5.0, "egal")


def test_sperre_wird_nie_geloescht(tor_dir: Path):
    """Nach einer Schreibung bleibt ``ks_last_<set>.lock`` als Datei liegen --
    Windows gibt die Sperre ueber den schliessenden Handle frei, eine
    Loeschung waere falsch und wuerde bei einem Parallel-Prozess eine
    vermeintlich freie Sperre suggerieren."""
    assert tor_metrik.schreibe_start_zaehler("set_perm", _DELTA) is True
    lock_pfad = tor_dir / "ks_last_set_perm.lock"
    assert lock_pfad.is_file()
    # Auch nach einer zweiten Schreibung: immer noch da, nie geloescht.
    assert tor_metrik.schreibe_start_zaehler("set_perm", _DELTA) is True
    assert lock_pfad.is_file()


# --- W-TESTGATE-LASTSICHT-1: Prozessstart-Zaehler (Puls und Lauf-Live entfielen, W-ABBAU-8) ---


def test_lastsicht_startzaehler_addieren_eigene_sperre(tor_dir: Path):
    delta = {"git": {"erfolg": 2, "fehler": 1, "startspanne_anzahl": 3,
                     "laufzeit_summe": 0.5, "laufzeit_anzahl": 2, "versuche": 3}}
    assert tor_metrik.schreibe_start_zaehler("ticket-9001", delta) is True
    assert tor_metrik.schreibe_start_zaehler("ticket-9001", {"git": {"erfolg": 1}}) is True
    text = (tor_dir / "ks_last_ticket-9001.prom").read_text(encoding="ascii")
    assert 'ks_prozessstart_total{set="ticket-9001",art="git",ergebnis="erfolg"} 3.0' in text
    assert 'ks_prozessstart_total{set="ticket-9001",art="git",ergebnis="fehler"} 1.0' in text
    assert "# TYPE ks_prozessstart_total counter" in text
    assert text.count("# TYPE ks_prozessstart_total") == 1
    assert "versuche" not in text  # Summe ist aus den Ergebnissen rechenbar, kein Extra-Name
    assert (tor_dir / "ks_last_ticket-9001.lock").is_file()
    assert not list(tor_dir.glob("ks_tor_*.prom"))  # kein Tor-Schreiber mehr


# --- W-TESTGATE-LASTSICHT-1 R8: ausdrueckliches Exportziel ---------------------

def test_lastsicht_r8_export_ziel_abnehmen_an_aus_ungueltig(tmp_path: Path, monkeypatch):
    """Einmalige Abnahme im steuernden Prozess: absolut -> an; fehlend/leer ->
    aus; relativ -> ungueltig. Nie eine stille Umleitung auf einen Ersatzpfad."""
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", f"  {tmp_path / 'ziel'}  ")
    assert tor_metrik.export_ziel_abnehmen() == (os.path.normpath(str(tmp_path / "ziel")), "an")
    monkeypatch.delenv("KS_TOR_TEXTFILE_DIR")
    ziel, zustand = tor_metrik.export_ziel_abnehmen()
    assert ziel is None and zustand.startswith("aus")
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", "   ")
    ziel, zustand = tor_metrik.export_ziel_abnehmen()
    assert ziel is None and zustand.startswith("aus")
    monkeypatch.setenv("KS_TOR_TEXTFILE_DIR", "relativ/textfile")
    ziel, zustand = tor_metrik.export_ziel_abnehmen()
    assert ziel is None and zustand.startswith("ungueltig")


# --- GL-23 E1: tote Tor-Reste sind weg ----------------------------------------

_MONITORING = Path(_REPO) / "tools" / "monitoring"


def test_tor_reste_sind_weg():
    import json
    for name in ("schreibe_tor_prom", "_schreibe", "_zaehler_lesen", "_lauf_a_auswerten",
                 "_dateiname", "_GAUGES", "_ZAEHLER", "_env_geloggt"):
        assert not hasattr(tor_metrik, name), name
    assert not [n for n in dir(tor_metrik) if n.startswith(("PHASE_", "LAUF_A_"))]
    regeln = (_MONITORING / "prometheus" / "ks_gruppen.rules.yml").read_text(encoding="utf-8")
    assert "ks_tor_" not in regeln
    roh = (_MONITORING / "grafana" / "dashboards" / "ks_last_und_tor.json").read_text(encoding="utf-8")
    dashboard = json.loads(roh)

    def alle(panels):
        for p in panels:
            yield p
            yield from alle(p.get("panels", []))
    eintraege = list(alle(dashboard["panels"]))
    for p in eintraege:
        assert "Tor-Läufe" != p.get("title")
        for ziel in p.get("targets", []):
            assert "ks_tor_" not in ziel.get("expr", ""), p["id"]
    ids = {p["id"] for p in eintraege}
    assert not ({8} | set(range(11, 18))) & ids


# GL-23 (#3642): Tor-Zaehler/Phasen/Lauf-A-Tests mit schreibe_tor_prom abgebaut.
