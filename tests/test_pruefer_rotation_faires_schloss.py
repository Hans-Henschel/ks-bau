"""W11.3.4b (4)-(8): echte OS-Sperren in temporaeren Ordnern.

V1/V3-Abweichung: Prozesse und echte Zeit sind hier das gepruefte Verhalten.
Kind-Grenze 120 s: Haenger-Schutz wie im benachbarten W11-Prozesstest.
Windows-API-Tests werden nur auf Windows gesammelt (keine POSIX-API vorhanden).
"""
import ctypes
import gc
import json
import multiprocessing
import sys
import time
from ctypes import wintypes
from pathlib import Path

import pruefer_rotation as rot
import pytest


SCHWER = pytest.mark.schwer(
    warum_nicht_leichter='echte konkurrierende Prozesse und OS-Schloss-Zeitgrenze',
    zustaendig='ticket-3119',
)


def _halten(ziel, bereit, ende):
    with rot._Schloss(ziel) as schloss:
        assert schloss.hat
        bereit.set()
        assert ende.wait(120), 'Freigabe fehlt'


def _frei_pruefen(ziel):
    with rot._Schloss(ziel, timeout=1.0) as schloss:
        assert schloss.hat


@pytest.fixture
def gehalten(tmp_path):
    ziel = str(tmp_path / 'probe.jsonl')
    ctx = multiprocessing.get_context('spawn')
    bereit, ende = ctx.Event(), ctx.Event()
    kind = ctx.Process(target=_halten, args=(ziel, bereit, ende))
    kind.start()
    try:
        assert bereit.wait(120), 'Halter nicht bereit'
        yield ziel, ende, kind
    finally:
        ende.set()
        kind.join(120)
        if kind.is_alive():
            kind.terminate()
            kind.join(120)
        assert kind.exitcode == 0
        kind.close()


@SCHWER
def test_w11b_zeitgrenze(gehalten):
    ziel, ende, kind = gehalten
    start = time.monotonic()
    with rot._Schloss(ziel, timeout=1.0) as schloss:
        assert not schloss.hat
    dauer = time.monotonic() - start
    print('W11b Zeitgrenze s:', dauer)
    assert 1.0 <= dauer <= 1.5
    assert schloss.fh is None and not schloss.hat
    ende.set()
    kind.join(120)
    assert kind.exitcode == 0
    with rot._Schloss(ziel) as neu:
        assert neu.hat


def test_w11b_kurz_schloss(tmp_path):
    ziel = str(tmp_path / 'probe.jsonl')
    with rot._Schloss(ziel) as halter:
        assert halter.hat
        start = time.monotonic()
        with rot._Schloss(ziel, timeout=0.0) as kurz:
            assert not kurz.hat
        assert time.monotonic() - start < 0.5
        assert kurz.fh is None


def _schreiben(ziel, nummer, bereit, start):
    bereit.put(nummer)
    assert start.wait(120)
    for i in range(200):
        with rot._Schloss(ziel) as schloss:
            assert schloss.hat
            with open(ziel, 'a', encoding='ascii') as fh:
                fh.write(json.dumps([nummer, i, time.monotonic()]) + '\n')
            # Haltezeit ist Teil des Geprueften: die anderen reihen sich ein, bevor freigegeben wird; ohne sie
            # entscheidet auf langsamen Rechnern der Startversatz ueber die Verteilung (#5658). Schwelle unveraendert.
            time.sleep(0.001)


@SCHWER
def test_w11b_reihenfolge(tmp_path):
    ziel = str(tmp_path / 'probe.jsonl')
    ctx = multiprocessing.get_context('spawn')
    bereit, start = ctx.Queue(), ctx.Event()
    kinder = [ctx.Process(target=_schreiben, args=(ziel, n, bereit, start)) for n in range(4)]
    try:
        for kind in kinder:
            kind.start()
        assert {bereit.get(timeout=120) for _ in kinder} == set(range(4))
        anfang = time.monotonic()
        start.set()
        for kind in kinder:
            kind.join(120)
            assert kind.exitcode == 0
        zeilen = [json.loads(z) for z in Path(ziel).read_text().splitlines()]
        assert len(zeilen) == 800
        ende = max(z[2] for z in zeilen)
        mitte = (anfang + ende) / 2
        zaehler = [sum(z[0] == n and z[2] <= mitte for z in zeilen) for n in range(4)]
        print('W11b Reihenfolge bei 50%:', zaehler, 'Dauer s:', ende - anfang)
        for n in range(4):
            assert sorted(z[1] for z in zeilen if z[0] == n) == list(range(200))
        assert max(zaehler) - min(zaehler) <= 10
    finally:
        start.set()
        for kind in kinder:
            if kind.is_alive():
                kind.terminate()
            if kind.pid is not None:
                kind.join(120)
                kind.close()
        bereit.close()
        bereit.join_thread()


if sys.platform == 'win32':
    @pytest.mark.parametrize('zeitpunkt', ['nach_open', 'vor_write'])
    def test_w11b_platzhalter_rennen(tmp_path, monkeypatch, zeitpunkt):
        """Ein inzwischen initialisiertes/gesperrtes Byte ist kein Schlossfehler.

        Naechster Test: test_w11b_reihenfolge; dort ist das Rennen zufaellig.
        Hier wird es an der OS-Grenze ohne Schlafen erzwungen (Audit Runde 1).
        """
        ziel = str(tmp_path / 'probe.jsonl')
        sidecar = ziel + '.lock'
        echtes_open, echtes_write = open, rot.os.write
        halter = echtes_open(sidecar, 'a+')
        geoeffnet = []
        wartend = []
        lock = rot._k32.LockFileEx

        def sperren():
            halter.write('L')
            halter.flush()
            assert rot._os_lock_try(halter)

        def gesperrt_schreiben(daten):
            # Interleaving: CRT hat EOF=0 gesucht, dann schreibt/sperrt der
            # Konkurrent. Ohne O_APPEND den anschliessenden Kernel-Write bei
            # Offset 0 ausfuehren: echtes EACCES statt erfundener Ausnahme.
            fd = rot.os.open(sidecar, rot.os.O_WRONLY)
            try:
                return echtes_write(fd, daten)
            finally:
                rot.os.close(fd)

        class InitialDatei:
            def __init__(self, fh):
                self.fh = fh

            def __getattr__(self, name):
                return getattr(self.fh, name)

            def flush(self):
                if zeitpunkt == 'vor_write':
                    sperren()
                return gesperrt_schreiben(b'L')

        def oeffnen(*args, **kwargs):
            fh = echtes_open(*args, **kwargs)
            geoeffnet.append(fh)
            assert fh.tell() == 0
            if zeitpunkt == 'nach_open':
                sperren()
            return InitialDatei(fh)

        def schreiben(fd, daten):
            assert zeitpunkt == 'vor_write'
            assert fd == geoeffnet[0].fileno()
            sperren()
            return gesperrt_schreiben(daten)

        def einreihen(*args):
            ok = lock(*args)
            fehler = ctypes.get_last_error()
            wartend.append(True)
            rot._os_unlock(halter)
            ctypes.set_last_error(fehler)
            return ok

        monkeypatch.setattr(rot, 'open', oeffnen, raising=False)
        monkeypatch.setattr(rot.os, 'write', schreiben)
        monkeypatch.setattr(rot._k32, 'LockFileEx', einreihen)
        try:
            with rot._Schloss(ziel) as schloss:
                assert schloss.hat, 'Initialisierungsrennen darf keine Zeile verlieren'
                Path(ziel).write_text('geschrieben', encoding='ascii')
            assert wartend == [True], 'nach Konkurrenz muss die OS-Schlange greifen'
            assert Path(ziel).read_text() == 'geschrieben'
            assert Path(sidecar).read_bytes() == b'L'
            assert all(fh.closed for fh in geoeffnet)
            assert schloss.fh is None and schloss._wartend is None
            # Handle-Zahl separat in (7): dort 50 Wiederholungen nach Warm-up,
            # nicht zusammen mit dem Aufbau einer erstmals leeren Sidecar.
        finally:
            rot._os_unlock(halter)
            halter.close()
            for fh in geoeffnet:
                if not fh.closed:
                    fh.close()

    @pytest.fixture
    def schloss_griffe(monkeypatch):
        # Lauf 52378573758 Teil 5: fremde Freigaben veraendern die Prozesssumme.
        # Vollstaendige Schloss-Grenze: CreateFileW/CreateEventW -> CloseHandle;
        # CRT-Dateien aus open() separat. Auch wiederverwendete Handle-Werte
        # sind je Oeffnung eine eigene Ressource, Doppel-Schliessen wird rot.
        k32 = rot._k32
        offen, ressourcen, dateien = {}, [], []
        oeffnen, ereignis, schliessen = k32.CreateFileW, k32.CreateEventW, k32.CloseHandle
        datei_open = open

        def merken(api, *args):
            griff = api(*args)
            fehler = ctypes.get_last_error()
            if griff and griff != wintypes.HANDLE(-1).value:
                assert griff not in offen, 'Handle erneut geoeffnet, obwohl noch offen'
                eintrag = [griff, 0]
                offen[griff] = eintrag
                ressourcen.append(eintrag)
            ctypes.set_last_error(fehler)
            return griff

        def schliessen_pruefen(griff):
            assert griff in offen, 'Handle fremd oder doppelt geschlossen'
            ok = schliessen(griff)
            fehler = ctypes.get_last_error()
            assert ok, 'CloseHandle gescheitert'
            offen.pop(griff)[1] += 1
            ctypes.set_last_error(fehler)
            return ok

        def datei_oeffnen(*args, **kwargs):
            fh = datei_open(*args, **kwargs)
            dateien.append(fh)
            return fh

        monkeypatch.setattr(k32, 'CreateFileW', lambda *a: merken(oeffnen, *a))
        monkeypatch.setattr(k32, 'CreateEventW', lambda *a: merken(ereignis, *a))
        monkeypatch.setattr(k32, 'CloseHandle', schliessen_pruefen)
        monkeypatch.setattr(rot, 'open', datei_oeffnen, raising=False)

        def pruefen():
            assert ressourcen and dateien, 'keine Schloss-Ressourcen erfasst'
            assert not offen, f'Schloss-Handles nicht geschlossen: {list(offen)}'
            assert all(anzahl == 1 for _, anzahl in ressourcen)
            assert all(fh.closed for fh in dateien), 'Schloss-Datei noch offen'
            # Auch geschlossene Dateiobjekte halten je einen Griff, solange sie
            # leben: nach der Pruefung loslassen, sonst zaehlt _handles() die Messung.
            # Beide Listen leeren: ein weiterer Aufruf prueft nur neu Erfasstes.
            dateien.clear()
            ressourcen.clear()

        return pruefen

    def _handles():
        k32 = ctypes.WinDLL('kernel32', use_last_error=True)
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.GetProcessHandleCount.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        anzahl = wintypes.DWORD()
        assert k32.GetProcessHandleCount(k32.GetCurrentProcess(), ctypes.byref(anzahl))
        return anzahl.value

    # Prozesssumme faengt ein Leck je Durchgang auch ueber nicht abgefangene Wege;
    # ein einmaliges Leck ueber einen nicht abgefangenen Weg faengt sie nicht.
    # Halbe Durchgangszahl als Schwelle: einzelne fremde Griffe duerfen schwanken
    # (Lauf 52378573758 Teil 5), ohne ein Leck je Durchgang zu verdecken.
    DURCHGAENGE = 50

    @SCHWER
    def test_w11b_keine_handle_lecks(gehalten, schloss_griffe):
        ziel, _, _ = gehalten
        # Warm-up vor der Messung: nur Ressourcen des Schlosses vergleichen.
        with rot._Schloss(ziel, timeout=0.01) as schloss:
            assert not schloss.hat
        schloss_griffe()  # prueft das Warm-up und laesst dessen Datei los
        gc.collect()
        vorher = _handles()
        for _ in range(DURCHGAENGE):
            with rot._Schloss(ziel, timeout=0.01) as schloss:
                assert not schloss.hat
            assert schloss.fh is None
        schloss_griffe()
        gc.collect()
        nachher = _handles()
        print('W11b Handles vorher/nachher:', vorher, nachher)
        assert nachher - vorher < DURCHGAENGE // 2

    @pytest.mark.parametrize('abbruch_erfolg', [False, True])
    @SCHWER
    def test_w11b_asynchrones_ergebnis(tmp_path, monkeypatch, abbruch_erfolg, schloss_griffe):
        # Naht _os_lock_warte bleibt echt; nur die Windows-Systemgrenze ersetzt.
        # RED im Bestand: kein Warteschlangenpfad/keine Ergebnispruefung vorhanden.
        assert callable(getattr(rot, '_os_lock_warte', None)), 'Warteschlangenpfad fehlt'
        ziel = str(tmp_path / 'probe.jsonl')
        monkeypatch.setattr(rot, '_os_lock_try', lambda fh: False)
        k32 = rot._k32
        lock, result = k32.LockFileEx, k32.GetOverlappedResult
        aufrufe = []

        def pending(*args):
            assert lock(*args)  # echte Sperre; nach aussen asynchron ausstehend
            ctypes.set_last_error(997)
            return 0

        def ergebnis(*args):
            aufrufe.append('result')
            assert args[-1] is True
            assert result(*args)
            return int(abbruch_erfolg)

        def abbrechen(*args):
            aufrufe.append('cancel')
            return 0  # ERROR_NOT_FOUND: Sperre im Rennen bereits erteilt

        monkeypatch.setattr(k32, 'LockFileEx', pending)
        monkeypatch.setattr(k32, 'WaitForSingleObject', lambda *args: 258 if abbruch_erfolg else 0)
        monkeypatch.setattr(k32, 'CancelIoEx', abbrechen)
        monkeypatch.setattr(k32, 'GetOverlappedResult', ergebnis)
        with rot._Schloss(ziel, timeout=1.0) as schloss:
            assert schloss.hat is abbruch_erfolg
            if schloss.hat:
                Path(ziel).write_text('geschrieben', encoding='ascii')
        assert not schloss.hat and schloss.fh is None
        assert Path(ziel).exists() is abbruch_erfolg
        assert aufrufe == (['cancel', 'result'] if abbruch_erfolg else ['result'])
        schloss_griffe()
        ctx = multiprocessing.get_context('spawn')
        kind = ctx.Process(target=_frei_pruefen, args=(ziel,))
        try:
            kind.start()
            kind.join(120)
            assert kind.exitcode == 0
        finally:
            if kind.is_alive():
                kind.terminate()
                kind.join(120)
            kind.close()
