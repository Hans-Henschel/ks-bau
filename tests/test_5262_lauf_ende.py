"""#5262: Kind-Ende ist nicht Leitungsende; Prozess-Griff bewahrt Exit-Code.

Nur kurze Python-Kinder und Wegwerf-Logs, kein Docker/echter Sicherungslauf.
15 s sind ausschliesslich Haenger-Schutz im Test, keine Laufzeitgrenze im Produkt.
"""
import datetime
import json
import subprocess
import sys
import threading
from pathlib import Path

import pytest

import worker_start as ws
from _warten import warte_bis


def test_a_kind_ende_vor_leitungsende(tmp_path, capsysbinary):
    """Faengt falsche Todeszeit bei offener Enkel-Leitung; nicht den Beender."""
    frei = tmp_path / "frei"
    enkel = ("import pathlib,time; p=pathlib.Path(%r); "
             "\nwhile not p.exists(): time.sleep(0.01)" % str(frei))
    kind = ("import subprocess,sys; subprocess.Popen([sys.executable,'-c',%r], "
            "stdin=subprocess.DEVNULL); print('letzter Schritt', flush=True); sys.exit(23)" % enkel)
    aussen = ws.Aussen(tmp_path)
    ergebnis, fehler = [], []

    def starten():
        try:
            ergebnis.append(aussen.durchreichen([sys.executable, "-c", kind]))
        except BaseException as exc:
            fehler.append(exc)

    faden = threading.Thread(target=starten)
    faden.start()
    try:
        warte_bis(lambda: getattr(aussen, "kind_ende", None), 15, "Kind-Ende fehlt")
        assert faden.is_alive(), "Leitung muss noch offen sein"
        code, ende = aussen.kind_ende
        assert code == 23 and ende.tzinfo is not None
        assert ende <= datetime.datetime.now().astimezone()
    finally:
        frei.touch()
        faden.join(timeout=15)
    assert not faden.is_alive() and not fehler
    assert ergebnis == [23]
    assert aussen.kind_ende[1] < datetime.datetime.now().astimezone()
    assert "letzter Schritt" in capsysbinary.readouterr().out.decode("utf-8")


@pytest.mark.parametrize("schreibfehler", [False, True])
@pytest.mark.parametrize("rc", [23, 0])
@pytest.mark.parametrize("abschluss", ["", "2026-01-01 10:00:01 Ende: OK\n",
                                       "2026-01-01 10:00:01 Ende: FEHLER: Test\n"])
def test_b_abbruch_zeile_genau_einmal(tmp_path, monkeypatch, capsys, abschluss, rc, schreibfehler):
    """Faengt fehlendes/doppeltes ABBRUCH-Ende und verlorene Berichtsdaten."""
    log = tmp_path / "sicherung.log"
    log.write_text("2026-01-01 09:00:00 Start: alt\n2026-01-01 09:00:01 Ende: OK\n",
                   encoding="utf-8")
    monkeypatch.setattr(ws, "sicherung_ablage", lambda: str(tmp_path))
    monkeypatch.setattr(ws, "_hauptordner_scripts", lambda: tmp_path)
    monkeypatch.setattr(ws.shutil, "which", lambda _: "nur-test-pwsh")
    monkeypatch.setattr(ws, "_nachtragen_melden", lambda: None)
    monkeypatch.setattr(ws, "_marke_steht", lambda: True)
    ende = datetime.datetime(2026, 1, 1, 10, 0, 2).astimezone()
    texte = []
    original_open = Path.open

    def log_oeffnen(pfad, mode="r", *args, **kwargs):
        if schreibfehler and pfad == log and mode == "r+":
            raise PermissionError("Test: Schreibzugriff verweigert")
        return original_open(pfad, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", log_oeffnen)

    class Aussen:
        letzte_zeilen = ["letzter Schritt"]
        aeltere_zeilen = 0
        kind_ende = (rc, ende)

        def durchreichen(self, argv):
            assert argv[0] == "nur-test-pwsh"
            # Neuer Start erst im Kind; der zweite Aufruf darf ihn nicht doppelt schliessen.
            if "Start: neu" not in log.read_text(encoding="utf-8"):
                with log.open("a", encoding="utf-8") as strom:
                    strom.write("2026-01-01 10:00:00 Start: neu\nletzter Schritt\n" + abschluss)
            return rc

    def eintragen(aussen, tafel, routine, rc, st, text, **kwargs):
        texte.append(text)
        return rc

    monkeypatch.setattr(ws, "_lauf_eintragen", eintragen)
    for _ in range(2):
        assert ws.langfuse_sicherung(Aussen()) == rc
    inhalt = log.read_text(encoding="utf-8")
    assert inhalt.count("Ende: ABBRUCH Exit 23 um 10:00:02") == (0 if abschluss or rc == 0 or schreibfehler else 1)
    if rc:
        assert ("23" in texte[0] and "0x00000017" in texte[0]
                and ende.isoformat() in texte[0] and "letzter Schritt" in texte[0])
        if schreibfehler:
            assert "nicht schreibbar" in capsys.readouterr().err
            assert "WARNUNG" in texte[0]
    else:
        assert texte == ["letzter Schritt", "letzter Schritt"]
        assert "ABBRUCH" not in inhalt


def _griff_naht(monkeypatch, kind):
    """Windows echt; POSIX testet denselben Ablauf mit Popen als API-Grenze.

    Keine POSIX-Exit-Code-Zusage fuer fremde Prozesse: Produkt ist Windows-spezifisch.
    """
    if sys.platform == "win32":
        return
    import ctypes
    from types import SimpleNamespace

    monkeypatch.setattr(ws, "beobachten", ws._beobachten_windows)

    class Filetime(ctypes.Structure):
        _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]

    class ExitLesen:
        def __call__(self, handle, adresse):
            adresse._obj.value = handle.returncode & 0xFFFFFFFF
            return True

    class Kernel:
        GetExitCodeProcess = ExitLesen()

        def WaitForSingleObject(self, handle, zeit):
            handle.wait(timeout=15)
            return ws.prozess_kennung._WAIT_OBJECT_0

        def GetProcessTimes(self, handle, *zeiten):
            ticks = int((datetime.datetime.now(datetime.timezone.utc)
                         - ws.prozess_kennung._FILETIME_EPOCHE).total_seconds() * 10000000)
            zeiten[1]._obj.dwLowDateTime = ticks & 0xFFFFFFFF
            zeiten[1]._obj.dwHighDateTime = ticks >> 32
            return True

        def CloseHandle(self, handle):
            return True

    monkeypatch.setattr(ws.prozess_kennung, "_win_api", lambda: {
        "k": Kernel(), "c": ctypes, "w": SimpleNamespace(
            DWORD=ctypes.c_uint32, HANDLE=ctypes.c_void_p, BOOL=ctypes.c_int, FILETIME=Filetime)})
    monkeypatch.setattr(ws.prozess_kennung, "_win_handle", lambda *a: kind)
    start = ws.prozess_kennung._pid_start_time_iso(kind.pid)
    ticks = int((datetime.datetime.fromisoformat(start) - ws.prozess_kennung._FILETIME_EPOCHE)
                .total_seconds() * 10000000)
    monkeypatch.setattr(ws.prozess_kennung, "_win_start_filetime", lambda _: ticks)


def test_c_beobachter_haelt_exit_code_fest(tmp_path, monkeypatch):
    """Faengt verlorenen Exit-Code beim harten Ende; kein Docker-Verhalten."""
    kind = subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"],
                            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log = tmp_path / "lauf.log"
    log.write_text("Start\nletzter Schritt\n", encoding="utf-8")
    start = ws.prozess_kennung._pid_start_time_iso(kind.pid)
    ws._pid_seitendatei(log).write_text(json.dumps({"pid": kind.pid, "start": start}), encoding="utf-8")
    _griff_naht(monkeypatch, kind)
    offen = threading.Event()
    original = ws.prozess_kennung._win_start_filetime

    def startzeit(handle):
        wert = original(handle)
        offen.set()
        return wert

    monkeypatch.setattr(ws.prozess_kennung, "_win_start_filetime", startzeit)
    ergebnis = []
    faden = threading.Thread(target=lambda: ergebnis.append(ws.main(["beobachten", str(log)])))
    try:
        faden.start()
        assert offen.wait(15), "Beobachter hat keinen Griff geoeffnet"
        kind.kill()
        code = kind.wait(timeout=15)
        faden.join(timeout=15)
        assert not faden.is_alive() and ergebnis == [0]
        daten = json.loads(log.with_suffix(".ende.json").read_text(encoding="utf-8"))
        assert daten["pid"] == kind.pid and daten["exit_code"] == code & 0xFFFFFFFF
        assert daten["letzte_zeile"] == "letzter Schritt"
        assert datetime.datetime.fromisoformat(daten["ende"]).tzinfo is not None
    finally:
        if kind.poll() is None:
            kind.kill()
        kind.wait(timeout=15)
        kind.stdin.close()
        if faden.ident is not None:
            faden.join(timeout=15)


def test_d_falsche_startzeit_kein_urteil(tmp_path, monkeypatch, capsys):
    """Faengt PID-Verwechslung: fremde Startzeit darf kein Ende-Urteil liefern."""
    with subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"],
                          stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as kind:
        try:
            log = tmp_path / "lauf.log"
            log.write_text("Start\n", encoding="utf-8")
            falsch = datetime.datetime(2000, 1, 1, tzinfo=datetime.timezone.utc).isoformat()
            ws._pid_seitendatei(log).write_text(json.dumps({"pid": kind.pid, "start": falsch}), encoding="utf-8")
            _griff_naht(monkeypatch, kind)
            assert ws.main(["beobachten", str(log)]) != 0
            assert not log.with_suffix(".ende.json").exists()
            assert "Startzeit" in capsys.readouterr().err
        finally:
            kind.kill()
            kind.wait(timeout=15)
            kind.stdin.close()


def test_e_beobachter_schreibt_nicht_ins_lauf_log(tmp_path, monkeypatch):
    """Faengt konkurrierende Schreib-Griffe und einen als Lauf gefundenen Beobachter."""
    monkeypatch.setattr(ws, "_log_ordner", lambda: tmp_path)
    monkeypatch.setattr(ws, "_repo", lambda: tmp_path)
    monkeypatch.setattr(ws, "_echt_start", lambda *a, **kw: None)
    monkeypatch.setattr(ws, "start_marke_schreiben", lambda *a, **kw: None)
    monkeypatch.setattr(ws.prozess_kennung, "_pid_start_time_iso", lambda _: "2026-01-01T10:00:00+00:00")
    logs = []

    def starten(argv, **kwargs):
        strom = kwargs["stdout"]
        strom.write("WARNUNG Beobachter\n" if "beobachten" in argv else "ROUTINE Start\n")
        strom.flush()
        logs.append(Path(strom.name))
        return type("Kind", (), {"pid": 123})()

    monkeypatch.setattr(ws.subprocess, "Popen", starten)
    assert ws._abgekoppelt_starten("test-routine", ausgabe=lambda *a, **kw: None) == 0
    lauf, beobachter = logs
    assert beobachter == lauf.with_suffix(".beobachter.txt")
    assert lauf.read_text(encoding="utf-8") == "ROUTINE Start\n"
    assert beobachter.read_text(encoding="utf-8") == "WARNUNG Beobachter\n"
    # Beide Lauf-Leser (warten, log_zu_kennung) verwenden genau dieses Suchmuster.
    assert list(tmp_path.glob("test-routine_*.log")) == [lauf]
    assert ws.log_zu_kennung("test-routine", "ohne-kennung", "2026-01-01T00:00:00+00:00", 0) is None


@pytest.fixture
def sicherungsfall(tmp_path, monkeypatch):
    """Echter Sicherungs-Starter, nur Prozess- und Ablage-Grenzen ersetzt."""
    log = tmp_path / "sicherung.log"
    monkeypatch.setattr(ws, "sicherung_ablage", lambda: str(tmp_path))
    monkeypatch.setattr(ws, "_hauptordner_scripts", lambda: tmp_path)
    monkeypatch.setattr(ws.shutil, "which", lambda _: "nur-test-pwsh")
    monkeypatch.setattr(ws, "_nachtragen_melden", lambda: None)
    monkeypatch.setattr(ws, "_marke_steht", lambda: True)
    texte = []

    def eintragen(aussen, tafel, routine, rc, st, text, **kwargs):
        texte.append(text)
        return rc

    monkeypatch.setattr(ws, "_lauf_eintragen", eintragen)

    def lauf(zeilen, *, neuer_start=True, abschluss="", aeltere=0):
        class Aussen:
            letzte_zeilen = zeilen
            aeltere_zeilen = aeltere
            kind_ende = (23, datetime.datetime(2026, 1, 1, 10, 0, 2).astimezone())

            def durchreichen(self, argv):
                assert argv[0] == "nur-test-pwsh"
                if neuer_start:
                    with log.open("a", encoding="utf-8") as strom:
                        strom.write("2026-01-01 10:00:00 Start: neu\n" + abschluss)
                return 23

        assert ws.langfuse_sicherung(Aussen()) == 23
        return texte[-1]

    return log, lauf


def test_f_alter_offener_start_bleibt_unberuehrt(sicherungsfall):
    """Faengt Zuordnung des heutigen Endes zu einem alten offenen Start."""
    log, lauf = sicherungsfall
    alt = "\ufeff2026-01-01 09:00:00 Start: alt mit Umlaut ä\n"
    log.write_text(alt, encoding="utf-8")
    text = lauf(["Fehler vor Start"], neuer_start=False)
    assert log.read_text(encoding="utf-8") == alt
    assert "Exit 23" in text and "Fehler vor Start" in text


@pytest.mark.parametrize("zeilen,erwartet", [
    (["vorher", "\x1b[31mletzter\x00 Schritt\x1b[0m"], "letzter Schritt"),
    (["-----BEGIN " + "PRIVATE KEY-----", "nur-testmaterial", "-----END " + "PRIVATE KEY-----"], ws.GESCHWAERZT),
    (["-----BEGIN " + "PRIVATE KEY-----", "nur-testmaterial-ohne-ende"], ws.GESCHWAERZT),
    (["vorher", "x" * 40000], "x" * (500 - len("… [gekürzt]")) + "… [gekürzt]"),
], ids=["nul-farbe", "block-mit-ende", "block-ohne-ende", "ueberlaenge"])
def test_g_letzte_zeile_geschwaerzt_bereinigt_gekuerzt(sicherungsfall, zeilen, erwartet):
    """Faengt Rohtext/NUL, verlorenen Block-Kontext und ungekappte letzte Zeile."""
    log, lauf = sicherungsfall
    text = lauf(zeilen, aeltere=7)
    letzte = text.split("letzte Ausgabe: ", 1)[1].splitlines()[0]
    assert letzte == erwartet
    assert len(letzte) <= 500
    assert "\x00" not in text and "\x1b" not in text
    assert "ältere Ausgabezeilen" in text
    assert "Ende: ABBRUCH Exit 23" in log.read_text(encoding="utf-8")


def test_h_regulaerer_fehler_heisst_nicht_abbruch(sicherungsfall):
    """Faengt falsche Abbruch-Aussage trotz eigenem regulaerem Ende."""
    log, lauf = sicherungsfall
    log.write_text("2026-01-01 09:00:00 Start: alt\n2026-01-01 09:00:01 Ende: OK\n", encoding="utf-8")
    text = lauf(["regulaerer Fehler"], abschluss="2026-01-01 10:00:01 Ende: FEHLER: Test\n")
    assert "Fehlerende Exit 23" in text
    assert "ABBRUCH" not in text
    assert "ABBRUCH" not in log.read_text(encoding="utf-8")


def test_i_fehlende_sicherung_log_ohne_schreibwarnung(sicherungsfall, capsys):
    """Faengt Schreibwarnung ohne Start; nicht echtes Docker-Verhalten."""
    log, lauf = sicherungsfall
    assert not log.exists()
    text = lauf(["Fehler vor Start"], neuer_start=False)
    assert not log.exists()
    assert "Exit 23" in text and "Fehler vor Start" in text
    assert "WARNUNG" not in text
    assert "nicht schreibbar" not in capsys.readouterr().err


@pytest.mark.parametrize("fehlerart", [PermissionError, OSError])
def test_j_zugriffsfehler_vor_start_haelt_sicherung_nicht_auf(
        sicherungsfall, monkeypatch, capsys, fehlerart):
    """Faengt Abbruch vor Start/unsichere Zuordnung; nicht Docker-Verhalten."""
    log, lauf = sicherungsfall
    alt = "2026-01-01 09:00:00 Start: alt\n"
    log.write_text(alt, encoding="utf-8")
    original_stat, original_open = Path.stat, Path.open
    messungen, schliessversuche = [], []

    def messen(pfad, *args, **kwargs):
        if pfad == log:
            messungen.append(pfad)
            raise fehlerart("Test: Groesse nicht lesbar")
        return original_stat(pfad, *args, **kwargs)

    def oeffnen(pfad, mode="r", *args, **kwargs):
        if pfad == log and mode == "r+":
            schliessversuche.append(pfad)
        return original_open(pfad, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", messen)
    monkeypatch.setattr(Path, "open", oeffnen)
    text = lauf(["letzter Schritt"])
    assert len(messungen) == 1
    assert log.read_text(encoding="utf-8") == alt + "2026-01-01 10:00:00 Start: neu\n"
    assert not schliessversuche
    assert "Exit 23" in text and "letzter Schritt" in text
    warnung = capsys.readouterr().err
    assert "WARNUNG" in warnung and "sicherung.log" in warnung
    assert "Test: Groesse nicht lesbar" in warnung
