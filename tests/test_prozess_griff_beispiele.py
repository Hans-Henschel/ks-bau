#!/usr/bin/env python3
"""Beispiel-Tests W-TESTBAU-PROZESS-1 (Test-Schreiber, Ticket #1017).

Quelle: Auftrag des Test-Schreibers, Abschnitt "Beispiele (schreibgeschuetzt)".
Jeder Beispiel-Test traegt den Beispiel-Satz als Docstring. Die Laeufe kommen aus
`tests/test_graph_lauf_ueberlebt_beispiele.py` (echter Starter, echte Probe); das
Aufraeumen ist dessen echtes `_Umg.aufraeumen`, keine Kopie.

Eine Nummern-Neuvergabe laesst sich nicht erzwingen. Sie wird darum mit einem
echten fremden Kind nachgestellt, dessen Nummer an die Stelle der toten tritt:
im Griff (`griff.pid`) oder in der Lauf-Quittung. Kein Test hofft auf Timing.
"""
import ctypes
import json
import subprocess
import sys
import threading
from datetime import datetime, timedelta

import pytest

import _prozess
import test_graph_lauf_ueberlebt_beispiele as lu
import test_graph_runner_rot_beispiele as rr
from _prozess import (LEBT, TOT, UNBESTIMMBAR, griffe_bis_testende, halte,
                      tote_nummer_mit_griff, tote_nummern_ohne_griff)

pytestmark = [
    pytest.mark.skipif(sys.platform != "win32", reason="Windows-Griffe"),
    pytest.mark.schwer(
        warum_nicht_leichter="die Beispiele starten echte fremde Programme und halten deren Prozess-Griffe; nur so ist pruefbar, dass der Griff eine wiederverwendete Nummer schuetzt",
        zustaendig="SYS-TESTBAU-01",
    ),
]

#: Wert 6 Faeden / Quelle: Last der Praxisprobe
#: plan/_runtime/W-TESTBAU-PROZESS-1_probe/last.py (rund 250 Starts/s) / Folge:
#: die Abfrage laeuft waehrend echter Prozess-Starts, dauert aber laenger.
STURM_FAEDEN = 6
#: Wert 50 Starts / Quelle: Festlegung, ein Bruchteil einer Sekunde der
#: gemessenen Last / Folge: die Abfrage beginnt erst, wenn der Sturm belegt
#: laeuft; kommt er nicht in Gang, wird der Test nach WARTE_KAPPE_S rot.
STURM_MINDESTENS = 50
#: Wert 30 s / Quelle: Zeitgrenze in last.py / Folge: haengt ein Sturm-Kind, wird
#: es beendet; ein Sturm-Faden kehrt spaetestens nach zwei Kappen zurueck.
STURM_KIND_KAPPE_S = 30


@pytest.fixture(autouse=True)
def _griffe_zu():
    with griffe_bis_testende():
        yield


@pytest.fixture
def u(tmp_path):
    umg = lu._Umg(tmp_path)
    try:
        yield umg
    finally:
        umg.aufraeumen()


class _Sturm:
    """Echte Prozess-Starts im Hintergrund (Muster last.py). `nummern` sammelt
    jede vergebene Nummer, damit ein Test sie gegen die gehaltene pruefen kann."""

    def __init__(self):
        self.halt = threading.Event()
        self.nummern = []
        self.faeden = [threading.Thread(target=self._starten, daemon=True)
                       for _ in range(STURM_FAEDEN)]

    def _starten(self):
        while not self.halt.is_set():
            kind = subprocess.Popen(["cmd", "/c", "exit"], stdin=subprocess.DEVNULL)
            self.nummern.append(kind.pid)
            try:
                kind.wait(timeout=STURM_KIND_KAPPE_S)
            except subprocess.TimeoutExpired:
                kind.kill()
                kind.wait(timeout=STURM_KIND_KAPPE_S)

    def __enter__(self):
        # Ein Fehler hier ruft __exit__ nicht auf: Die Faeden liefen sonst weiter.
        try:
            for faden in self.faeden:
                faden.start()
            assert lu._warte(lambda: len(self.nummern) >= STURM_MINDESTENS), \
                "Sturm kam nicht in Gang: %d Starts" % len(self.nummern)
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        self.halt.set()
        for faden in self.faeden:
            if faden.ident is not None:
                faden.join(timeout=2 * STURM_KIND_KAPPE_S + 1)
        assert not any(f.is_alive() for f in self.faeden), "Sturm-Faden haengt"


def _beendeter_lauf(u):
    """Echter Lauf, hart beendet, Griff zeigt tot. Quittung traegt die PID."""
    u.modus("ende")
    info, _ = lu._start(u)
    assert lu._warte(lambda: "probe: wartet an Schranke" in lu._lies(info["log"]))
    assert lu._warte(lambda: lu._quittung_pid(info) == info["pid"])
    lu._hart_beenden(info["pid"])
    assert lu._warte(lambda: lu._tot(info), lu.NACH_KILL_KAPPE_S)
    return info


@pytest.fixture
def fremdes_kind(tmp_path):
    """Echtes fremdes Programm. Es heisst wie die Probe, damit `_ist_probe` es
    nicht rettet: nur der Griff schuetzt es. Es endet, wenn der Test sein Stdin
    schliesst."""
    skript = tmp_path / "probe_graph.py"
    skript.write_text("import sys\nsys.stdin.read()\n", encoding="utf-8")
    kind = subprocess.Popen([sys.executable, str(skript)], stdin=subprocess.PIPE)
    try:
        yield kind
    finally:
        kind.stdin.close()
        try:
            kind.wait(timeout=_prozess.KIND_KAPPE_S)
        except subprocess.TimeoutExpired:
            kind.kill()
            kind.wait(timeout=_prozess.KIND_KAPPE_S)


# ===========================================================================
# Beispiel 1
# ===========================================================================
def test_beispiel_1_beendeter_lauf_heisst_unter_prozess_starts_tot(u):
    """Gegeben ein Test hat einen Lauf beendet und der PC startet gerade sehr
    viele andere Programme, wenn der Test den Stand dieses Laufs abfragt, dann
    heißt die Antwort tot und nie „nicht sicher bestimmbar“."""
    info = _beendeter_lauf(u)
    with _Sturm() as sturm:
        rc, stand = lu._status(u, info["run_id"])
        griff_sagt = info["griff"].zustand()
    assert griff_sagt == TOT, info["griff"].meldung()
    assert lu._hat(stand, r"\btot\b"), stand
    assert not lu._hat(stand, r"nicht sicher bestimmbar"), stand
    assert info["pid"] not in sturm.nummern, \
        "gehaltene Nummer wurde neu vergeben, der Griff schuetzt sie nicht"


# ===========================================================================
# Beispiel 2
# ===========================================================================
def test_beispiel_2_griff_zeigt_tot_und_fremdes_programm_bleibt_unberuehrt(
        u, fremdes_kind):
    """Gegeben die Nummer eines beendeten Prozesses gehört inzwischen einem
    fremden Programm, wenn der Test nachsieht und aufräumt, dann gilt sein
    eigener Prozess als tot, weil der gehaltene Griff das zeigt, und das fremde
    Programm wird nicht angefasst."""
    griff = halte(tote_nummer_mit_griff())
    griff.pid = fremdes_kind.pid                 # Neuvergabe, nachgestellt
    u.griffe.append(griff)
    fremd = halte(fremdes_kind.pid)

    assert lu._tot({"griff": griff}), griff.meldung()
    u.aufraeumen()

    assert griff.zustand() == TOT, griff.meldung()
    assert fremd.zustand() == LEBT, "fremdes Programm wurde angefasst"
    assert fremdes_kind.poll() is None, "fremdes Programm wurde angefasst"


@pytest.mark.parametrize("nummer, fehlercode, ersatz", [
    (0, 87, None),                               # echt: Nummer 0 oeffnet niemand
    (424242, 5, PermissionError(13, "Zugriff verweigert", None, 5)),
], ids=["falscher_parameter_87", "zugriff_verweigert_5"])
def test_beispiel_2_oeffnungsfehler_heisst_unbestimmbar_und_nichts_wird_aufgeraeumt(
        u, fremdes_kind, monkeypatch, nummer, fehlercode, ersatz):
    """Gegeben die Nummer eines beendeten Prozesses gehört inzwischen einem
    fremden Programm, wenn der Test nachsieht und aufräumt, dann […] lässt sich
    ein Prozess gar nicht öffnen, heißt die Antwort unbestimmbar, nie tot, und
    der Test meldet das, statt still aufzuräumen."""
    def verweigert(*_):
        raise ersatz

    with monkeypatch.context() as ersetzt:
        if ersatz is not None:
            # Systemgrenze (V4): Zugriff verweigert haengt sonst am Dienst-Konto.
            ersetzt.setattr(_prozess._winapi, "OpenProcess", verweigert)
        griff = halte(nummer)
    assert griff.zustand() == UNBESTIMMBAR
    assert griff.fehlercode == fehlercode

    griff.pid = fremdes_kind.pid
    u.griffe.append(griff)
    fremd = halte(fremdes_kind.pid)
    spur = u.lauf_dir / "spur.txt"
    spur.write_text("bleibt", encoding="utf-8")

    with pytest.raises(pytest.fail.Exception) as laut:
        lu._tot({"griff": griff})
    assert UNBESTIMMBAR in str(laut.value) and str(fehlercode) in str(laut.value)

    with pytest.raises(pytest.fail.Exception) as laut:
        u.aufraeumen()
    assert UNBESTIMMBAR in str(laut.value), laut.value
    assert spur.exists(), "unbestimmbar, aber still aufgeraeumt"
    assert fremd.zustand() == LEBT, "fremdes Programm wurde angefasst"
    u.griffe.remove(griff)                       # der Fixture-Abbau bleibt still


@pytest.mark.parametrize("griff_von", [
    lambda: halte(tote_nummer_mit_griff()),
    lambda: halte(0),
], ids=["griff_tot", "griff_unbestimmbar"])
def test_aufraeumen_der_runner_datei_trifft_kein_fremdes_programm(
        tmp_path, fremdes_kind, griff_von):
    """Wie Beispiel 2, fuer `_aufraeumen` der Runner-Rot-Datei: Es beendet nur,
    was der Griff als lebend zeigt; unbestimmbar beendet nichts und wird rot."""
    griff = griff_von()
    griff.pid = fremdes_kind.pid                 # Neuvergabe, nachgestellt
    fremd = halte(fremdes_kind.pid)
    stop = tmp_path / "stop"
    kennung = str(tmp_path / "marker")
    if griff.zustand() == TOT:
        rr._aufraeumen(str(stop), [griff], kennung)
    else:
        with pytest.raises(pytest.fail.Exception, match=UNBESTIMMBAR):
            rr._aufraeumen(str(stop), [griff], kennung)
    assert fremd.zustand() == LEBT, "fremdes Programm wurde angefasst"


def test_griff_auf_fremdes_lebendes_programm_ohne_beleg_kein_kill_und_laut(
        tmp_path, fremdes_kind, monkeypatch):
    """Griff erst nach dem Tod der Probe genommen, die Nummer gehoert schon einem
    Fremden: Der Griff sagt lebt, der Kill-Pfad laeuft, der Beleg fehlt. Das Kind
    lebt danach, der Test meldet es laut. Nur die Frist ist abgekuerzt."""
    griff = halte(fremdes_kind.pid)
    monkeypatch.setattr(rr, "_warte_tot", lambda griff: False)
    with pytest.raises(pytest.fail.Exception, match="nicht belegbar"):
        rr._aufraeumen(str(tmp_path / "stop"), [griff], str(tmp_path / "marker"))
    assert griff.zustand() == LEBT, "fremdes Programm wurde beendet"
    assert fremdes_kind.poll() is None, "fremdes Programm wurde beendet"


def test_griff_mit_beleg_wird_beendet(tmp_path, fremdes_kind, monkeypatch):
    """Gegenstueck: Nennt die Kommandozeile die Kennung, greift der Kill."""
    griff = halte(fremdes_kind.pid)
    original = rr._warte_tot
    antworten = iter([False])
    monkeypatch.setattr(rr, "_warte_tot",
                        lambda griff: next(antworten, None) is None and original(griff))
    rr._aufraeumen(str(tmp_path / "stop"), [griff], fremdes_kind.args[1])
    assert griff.zustand() == TOT, griff.meldung()


# ===========================================================================
# Status bei fremder Nummer (kein Nachweis fuer Plan-Kriterium W4)
# ===========================================================================
def test_status_meldet_fremde_nummer_laut_statt_tot(u, fremdes_kind):
    """Zeigt nur `scripts/graph_starter.py:1644-1648`: Ein toter Lauf antwortet
    `tot`; traegt seine Quittung eine lebende fremde Nummer mit abweichender
    Startzeit, heisst die Antwort "nicht sicher bestimmbar". Die Quittung ist von
    Hand umgeschrieben, ohne Last und mit offenem Griff. Der Test zeigt also nicht,
    dass der Griff den Status-Fehler unter Last verhindert; W4 belegt er nicht."""
    info = _beendeter_lauf(u)
    rc, eigene_nummer = lu._status(u, info["run_id"])
    assert lu._hat(eigene_nummer, r"\btot\b"), eigene_nummer
    assert not lu._hat(eigene_nummer, r"nicht sicher bestimmbar"), eigene_nummer

    quittung = json.loads(lu._lies(info["quittung"]))
    quittung["pid"] = fremdes_kind.pid
    # Fester Abstand statt Zufall des Startmoments: die Toleranz ist 0,5 s.
    quittung["started_at"] = (datetime.fromisoformat(quittung["started_at"])
                              - timedelta(hours=1)).isoformat()
    with open(info["quittung"], "w", encoding="utf-8") as f:
        json.dump(quittung, f)
    rc, fremde_nummer = lu._status(u, info["run_id"])
    assert lu._hat(fremde_nummer, r"nicht sicher bestimmbar"), fremde_nummer
    assert lu._hat(fremde_nummer, r"Startzeit weicht ab"), fremde_nummer


# ===========================================================================
# Griff selbst
# ===========================================================================
def test_griff_lebt_bis_das_kind_tot_ist(fremdes_kind):
    griff = halte(fremdes_kind.pid)
    assert griff.zustand() == LEBT
    fremdes_kind.kill()
    fremdes_kind.wait(timeout=_prozess.KIND_KAPPE_S)
    assert griff.zustand() == TOT


def test_geschlossener_griff_ist_unbestimmbar_nie_tot():
    griff = halte(tote_nummer_mit_griff())
    assert griff.zustand() == TOT
    griff.schliessen()
    griff.schliessen()                           # mehrfach erlaubt
    assert griff.zustand() == UNBESTIMMBAR


def test_lesefehler_am_griff_ist_unbestimmbar(monkeypatch):
    griff = halte(tote_nummer_mit_griff())

    def kaputt(*_):
        raise OSError(22, "Ungueltiges Handle", None, 6)

    monkeypatch.setattr(_prozess._winapi, "WaitForSingleObject", kaputt)
    assert griff.zustand() == UNBESTIMMBAR
    assert griff.fehlercode == 6


def test_rahmen_schliesst_jeden_griff(monkeypatch):
    """Eigener Rahmen, gemessen nach seinem Ende: Der Test schliesst nichts
    selbst. Spielraum menge/2: Der Prozess schliesst nebenher eigene Griffe (ein
    Lauf: 197 statt 200 Zuwachs), ein Leck der ganzen Menge bleibt sichtbar."""
    menge = 200
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.GetProcessHandleCount.argtypes = [ctypes.c_void_p,
                                             ctypes.POINTER(ctypes.c_ulong)]

    def griffzahl():
        zahl = ctypes.c_ulong()
        assert kernel.GetProcessHandleCount(kernel.GetCurrentProcess(),
                                            ctypes.byref(zahl))
        return zahl.value

    with monkeypatch.context() as ersetzt:
        ersetzt.setattr(_prozess, "_offen", None)
        vorher = griffzahl()
        with griffe_bis_testende():
            griffe = [halte(_eigene_nummer()) for _ in range(menge)]
            assert griffzahl() > vorher + menge // 2, "Griffe nicht offen"
        nachher = griffzahl()
    assert nachher < vorher + menge // 2, "Griffe wurden nicht geschlossen"
    assert {griff.zustand() for griff in griffe} == {UNBESTIMMBAR}


def _eigene_nummer():
    return ctypes.WinDLL("kernel32").GetCurrentProcessId()


def test_griff_ohne_rahmen_wird_verweigert(monkeypatch):
    with monkeypatch.context() as ersetzt:
        ersetzt.setattr(_prozess, "_offen", None)
        with pytest.raises(RuntimeError, match="griffe_bis_testende"):
            halte(_eigene_nummer())


def test_sturm_fehlstart_hinterlaesst_keine_faeden(monkeypatch):
    sturm = _Sturm()
    monkeypatch.setattr(lu, "_warte", lambda bedingung: False)
    try:
        with pytest.raises(AssertionError, match="Sturm kam nicht in Gang"):
            sturm.__enter__()
        assert not any(f.is_alive() for f in sturm.faeden), "Sturm laeuft weiter"
    finally:
        sturm.halt.set()


def test_tote_nummern_ohne_griff_merken_die_startzeit_je_kind():
    gelesen = []

    def lesen(nummer):
        gelesen.append(nummer)
        return "start-%d" % len(gelesen)

    kandidaten = tote_nummern_ohne_griff(lesen, anzahl=2)
    assert [(k.pid, k.start) for k in kandidaten] == [
        (gelesen[0], "start-1"), (gelesen[1], "start-2")]


def _eigene_griffe_auf(pid):
    """Handle-Werte DIESES Prozesses, die auf den Prozess `pid` zeigen. Gelesen
    wird die ganze Handle-Liste (NtQueryInformationProcess, Klasse 51 =
    ProcessHandleInformation); ein Fehler-Status wirft."""
    class Eintrag(ctypes.Structure):
        _fields_ = [("wert", ctypes.c_void_p), ("zaehler", ctypes.c_size_t * 2),
                    ("rest", ctypes.c_ulong * 4)]

    nt, k32 = ctypes.WinDLL("ntdll"), ctypes.WinDLL("kernel32")
    nt.NtQueryInformationProcess.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_ulong)]
    k32.GetProcessId.argtypes = [ctypes.c_void_p]
    k32.GetProcessId.restype = ctypes.c_ulong
    groesse, noetig = 1 << 16, ctypes.c_ulong()
    while True:
        puffer = ctypes.create_string_buffer(groesse)
        # -1 = Pseudo-Handle des eigenen Prozesses
        status = nt.NtQueryInformationProcess(
            -1, 51, puffer, groesse, ctypes.byref(noetig)) & 0xFFFFFFFF
        if status != 0xC0000004:  # STATUS_INFO_LENGTH_MISMATCH: groesser fragen
            break
        groesse = max(2 * groesse, noetig.value)
    if status:
        raise OSError(f"Handle-Liste nicht lesbar, NTSTATUS 0x{status:08X}")
    anzahl = ctypes.c_size_t.from_buffer(puffer).value
    eintraege = (Eintrag * anzahl).from_buffer(
        puffer, 2 * ctypes.sizeof(ctypes.c_size_t))
    return [e.wert for e in eintraege if k32.GetProcessId(e.wert) == pid]


def test_kandidat_haelt_nummer_bis_griff_zu_und_hat_zur_frage_keinen_griff_mehr():
    """Der Griff haelt die Startzeit lesbar; nach `griff_zu()` hat der Test-
    Prozess keinen Griff mehr, weder den eigenen noch den aus `Popen`. Die
    Startzeit taugt dafuer nicht: Auch ein fremder Prozess kann das Objekt
    noch halten."""
    lesen = rr.pk._pid_start_time_iso
    kandidat, = tote_nummern_ohne_griff(lesen, anzahl=1)
    assert lesen(kandidat.pid) == kandidat.start, "Griff haelt die Nummer nicht"
    assert _eigene_griffe_auf(kandidat.pid), "Suche sieht den Griff nicht"
    kandidat.griff_zu()
    assert not _eigene_griffe_auf(kandidat.pid), "Griff zur Frage noch offen"
    assert kandidat.griff.zustand() == UNBESTIMMBAR


def test_fremder_griff_gilt_nicht_als_eigener(monkeypatch):
    """Haelt ein fremder Prozess das Objekt ueber `griff_zu()` hinaus, bleibt
    die Aussage ueber die eigenen Griffe gruen."""
    skript = ("import sys, _winapi; h = _winapi.OpenProcess(0x1000, False, "
              "int(sys.argv[1])); print('haelt', flush=True); sys.stdin.read()")
    halter = []
    zu = _prozess.ToterKandidat.griff_zu

    def erst_fremd(kandidat):
        halter.append(subprocess.Popen(
            [sys.executable, "-c", skript, str(kandidat.pid)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            creationflags=subprocess.CREATE_NO_WINDOW))
        assert halter[0].stdout.readline().strip() == b"haelt"
        zu(kandidat)

    monkeypatch.setattr(_prozess.ToterKandidat, "griff_zu", erst_fremd)
    try:
        test_kandidat_haelt_nummer_bis_griff_zu_und_hat_zur_frage_keinen_griff_mehr()
        assert halter, "fremder Griff nicht hergestellt"
    finally:
        for kind in halter:
            kind.communicate(timeout=STURM_KIND_KAPPE_S)


def test_griff_zu_startet_keinen_zweitprozess(monkeypatch):
    kandidat, = tote_nummern_ohne_griff(rr.pk._pid_start_time_iso, anzahl=1)
    monkeypatch.setattr(subprocess, "run", rr._verbotener_prozess)
    monkeypatch.setattr(subprocess, "Popen", rr._verbotener_prozess)
    kandidat.griff_zu()


def test_tote_nummern_ohne_griff_unlesbare_startzeit_ist_laut():
    with pytest.raises(AssertionError, match="nicht lesbar"):
        tote_nummern_ohne_griff(lambda nummer: None, anzahl=1)
