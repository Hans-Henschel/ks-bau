#!/usr/bin/env python3
"""Prozess-Identitaet in Tests (W-TESTBAU-PROZESS-1, Entwurf Regel H7).

Eine Prozess-Nummer allein belegt nichts: Windows vergibt sie unter Last binnen
Sekunden neu, und dann wirkt ein toter Prozess lebendig. Das Prozess-OBJEKT
bleibt dagegen bestehen, solange ein Griff (Handle) darauf offen ist, und mit
ihm die Nummer ("the objects themselves exist until all open handles to them are
closed", Microsoft Learn, "Terminating a Process"; Probe im Kommentar
`tests/test_graph_starter.py:761-773`).

Darum haelt ein Test einen `Griff` und fragt ihn. `zustand()` kennt genau drei
Antworten:

  lebt          der Griff ist nicht signalisiert
  tot           der Griff ist signalisiert (einziger Todesbeweis)
  unbestimmbar  kein Griff zu bekommen oder nicht lesbar; das ist NIE "tot"

`halte` wirft bei einem Oeffnungsfehler nicht, denn sonst gaebe es den dritten
Zustand gar nicht zu fragen: der Griff traegt den Fehler, `meldung()` nennt ihn
mit Nummer und Fehlercode. Bei `unbestimmbar` raeumt der Test nichts still auf,
er wird rot. Dieses Modul faellt nie auf die Nummer zurueck.

Griffe leben bis zum Ende von `griffe_bis_testende()`; ohne diesen Rahmen
verweigert `halte` den Griff laut, damit keiner liegen bleiben kann. Bauart im
Test:

    @pytest.fixture(autouse=True)
    def _griffe_zu():
        with griffe_bis_testende():
            yield

Der Rahmen gilt je Test: Eine Fixture mit Scope `module` oder `class` darf keinen
Griff halten, er ginge beim ersten Testende zu und antwortete dann
`unbestimmbar`.

Nur Windows und Linux: der Windows-Zweig haelt ein Prozess-Handle
(`_winapi`), der POSIX-Zweig einen `pidfd` (`os.pidfd_open`, Python >= 3.9).
Beide halten DASSELBE Prozess-Objekt; der POSIX-Zweig ist damit kein
Nummern-Rueckfall, sondern derselbe Beleg wie unter Windows. Importiert die
fruehere Sperrtafel bewusst nicht: Der Griff soll genau die
Produkt-Nummernpruefung ersetzen, nicht auf ihr stehen.
"""
import os
import select
import signal
import subprocess
import sys
from contextlib import contextmanager

if os.name == "nt":
    import _winapi
else:                                     # POSIX: pidfd statt Prozess-Handle
    _winapi = None

LEBT = "lebt"
TOT = "tot"
UNBESTIMMBAR = "unbestimmbar"

#: PROCESS_QUERY_LIMITED_INFORMATION (Windows-SDK). `_winapi` fuehrt den Wert
#: nicht; SYNCHRONIZE erlaubt das Warten am Griff.
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_RECHTE = ((_winapi.SYNCHRONIZE | _PROCESS_QUERY_LIMITED_INFORMATION)
           if _winapi is not None else None)

#: Wert 60 s / Quelle: gleiche Kappe wie `_tote_pid` in
#: tests/test_graph_starter.py:821, dort seit 2026-10-20 ohne Ausfall / Folge:
#: ein Kind, das `-c pass` nicht beendet, macht den Test nach 60 s rot.
KIND_KAPPE_S = 60

# Griffe des laufenden Rahmens; None heisst: kein Rahmen offen.
_offen = None


class Griff:
    """Griff auf ein Prozess-Objekt. `pid` ist nur Beschriftung, nie Beweis."""

    def __init__(self, pid):
        self.pid = pid
        self.fehlercode = None
        self._fehler = None
        self._handle = None
        try:
            self._handle = _winapi.OpenProcess(_RECHTE, False, pid)
        except OSError as exc:
            self.fehlercode = exc.winerror
            self._fehler = "OpenProcess: %s" % exc

    def zustand(self):
        """Genau `LEBT`, `TOT` oder `UNBESTIMMBAR`."""
        if self._handle is None:
            return UNBESTIMMBAR
        try:
            ergebnis = _winapi.WaitForSingleObject(self._handle, 0)
        except OSError as exc:
            self.fehlercode = exc.winerror
            self._fehler = "WaitForSingleObject: %s" % exc
            return UNBESTIMMBAR
        if ergebnis == _winapi.WAIT_OBJECT_0:
            return TOT
        if ergebnis == _winapi.WAIT_TIMEOUT:
            return LEBT
        self._fehler = "WaitForSingleObject lieferte %s" % ergebnis
        return UNBESTIMMBAR

    def meldung(self):
        """Lauter Satz fuer Assert und Aufraeumen: Nummer, Zustand, Fehler."""
        text = "Prozess %s: %s" % (self.pid, self.zustand())
        return "%s (%s)" % (text, self._fehler) if self._fehler else text

    def beenden(self, kappe_ms):
        """Beendet den Prozess AM GRIFF und wartet bis `kappe_ms` auf den Tod;
        gibt danach `zustand()` zurueck. Braucht das Recht PROCESS_TERMINATE, das
        nur eine Kopie (`halte_kopie`) eines solchen Handles traegt; ein Griff aus
        `halte` hat es nicht, dann bleibt der Fehler in `meldung()`. Ein Griff,
        der nicht `lebt`, wird nicht angefasst."""
        if self.zustand() != LEBT:
            return self.zustand()
        try:
            _winapi.TerminateProcess(self._handle, 1)
        except OSError as exc:
            # Kein Rueckfall: der Zustand danach entscheidet, der Fehler bleibt
            # in der Meldung stehen.
            self.fehlercode = exc.winerror
            self._fehler = "TerminateProcess: %s" % exc
        try:
            _winapi.WaitForSingleObject(self._handle, kappe_ms)
        except OSError as exc:
            self.fehlercode = exc.winerror
            self._fehler = "WaitForSingleObject: %s" % exc
            return UNBESTIMMBAR
        return self.zustand()

    def schliessen(self):
        """Gibt den Griff frei; mehrfach aufrufbar. Danach `unbestimmbar`."""
        handle, self._handle = self._handle, None
        if handle is not None:
            self._fehler = "Griff geschlossen"
            _winapi.CloseHandle(handle)


class _GriffPosix:
    """Griff auf ein Prozess-Objekt ueber `pidfd` (Linux >= 5.3, Python >= 3.9).

    Der `pidfd` bleibt gueltig, wenn der Prozess endet, und wird dann lesbar --
    genau der Todesbeweis, den unter Windows das Handle liefert. `pid` ist nur
    Beschriftung, nie Beweis.
    """

    def __init__(self, pid):
        self.pid = pid
        self.fehlercode = None
        self._fehler = None
        self._fd = None
        try:
            oeffnen = getattr(os, "pidfd_open", None)
            if oeffnen is None:
                raise OSError("pidfd_open fehlt (Python < 3.9)")
            self._fd = oeffnen(pid)
        except OSError as exc:
            self.fehlercode = exc.errno
            self._fehler = "pidfd_open: %s" % exc

    def zustand(self):
        """Genau `LEBT`, `TOT` oder `UNBESTIMMBAR`."""
        if self._fd is None:
            return UNBESTIMMBAR
        try:
            lesbar, _, _ = select.select([self._fd], [], [], 0)
        except (OSError, ValueError) as exc:
            self.fehlercode = getattr(exc, "errno", None)
            self._fehler = "select: %s" % exc
            return UNBESTIMMBAR
        if lesbar:
            return TOT
        return LEBT

    def meldung(self):
        """Lauter Satz fuer Assert und Aufraeumen: Nummer, Zustand, Fehler."""
        text = "Prozess %s: %s" % (self.pid, self.zustand())
        return "%s (%s)" % (text, self._fehler) if self._fehler else text

    def beenden(self, kappe_ms):
        """Beendet den Prozess AM GRIFF und wartet bis `kappe_ms` auf den Tod;
        gibt danach `zustand()` zurueck. `signal.pidfd_send_signal` trifft
        dasselbe Objekt wie der Griff, nie eine neu vergebene Nummer."""
        if self.zustand() != LEBT:
            return self.zustand()
        try:
            sender = getattr(signal, "pidfd_send_signal", None)
            if sender is None:
                os.kill(self.pid, signal.SIGKILL)
            else:
                sender(self._fd, signal.SIGKILL)
        except OSError as exc:
            self.fehlercode = exc.errno
            self._fehler = "pidfd_send_signal: %s" % exc
        try:
            select.select([self._fd], [], [], max(0.0, kappe_ms / 1000.0))
        except (OSError, ValueError) as exc:
            self.fehlercode = getattr(exc, "errno", None)
            self._fehler = "select: %s" % exc
            return UNBESTIMMBAR
        return self.zustand()

    def schliessen(self):
        """Gibt den Griff frei; mehrfach aufrufbar. Danach `unbestimmbar`."""
        fd, self._fd = self._fd, None
        if fd is not None:
            self._fehler = "Griff geschlossen"
            os.close(fd)


if os.name != "nt":
    Griff = _GriffPosix


@contextmanager
def griffe_bis_testende():
    """Rahmen eines Tests: schliesst am Ende jeden in ihm geholten Griff."""
    global _offen
    if _offen is not None:
        raise RuntimeError("griffe_bis_testende ist schon offen")
    _offen = []
    try:
        yield
    finally:
        griffe, _offen = _offen, None
        fehler = []
        for griff in griffe:
            try:
                griff.schliessen()
            except OSError as exc:
                fehler.append("%s: %s" % (griff.pid, exc))
        if fehler:
            raise OSError("Griffe nicht geschlossen: " + "; ".join(fehler))


def halte(pid):
    """Griff auf `pid` bis zum Ende des Rahmens. Scheitert das Oeffnen, kommt ein
    Griff im Zustand `unbestimmbar` zurueck; siehe Modulkopf."""
    if _offen is None:
        raise RuntimeError("halte() ohne griffe_bis_testende(): der Griff "
                           "bliebe offen")
    griff = Griff(pid)
    _offen.append(griff)
    return griff


def _prozess_nummer(handle):
    """Nummer zum Handle (GetProcessId); None, wenn nicht lesbar. `_winapi`
    fuehrt die Funktion nicht. Unter POSIX gibt es keinen Handle->Nummer-Weg
    ohne Neuoefnen; dort bleibt die Nummer unbekannt (None)."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetProcessId.argtypes = [wintypes.HANDLE]
    k32.GetProcessId.restype = wintypes.DWORD
    return k32.GetProcessId(handle) or None


def halte_kopie(handle):
    """Griff als Kopie eines offenen Prozess-Handles (DuplicateHandle, gleiche
    Rechte), bis zum Ende des Rahmens. Unter POSIX ist die Kopie ein
    `dup` des uebergebenen `pidfd` (oder eines Griff-Objekts).

    Fuer einen Prozess, den fremder Code am eigenen Handle haelt und beendet: Die
    Kopie haelt dasselbe Prozess-Objekt, ohne die Nummer je neu zu oeffnen, und
    bleibt offen, wenn der fremde Code sein Handle schliesst. Scheitert das
    Kopieren, kommt ein Griff im Zustand `unbestimmbar` zurueck; `pid` ist dann
    None."""
    if _offen is None:
        raise RuntimeError("halte_kopie() ohne griffe_bis_testende(): der Griff "
                           "bliebe offen")
    if os.name != "nt":
        griff = _GriffPosix.__new__(_GriffPosix)
        griff.pid = None
        griff.fehlercode = None
        griff._fehler = None
        griff._fd = None
        try:
            fd = handle if isinstance(handle, int) else handle._fd
            if fd is None:
                raise OSError("kein Griff zum Kopieren")
            griff._fd = os.dup(fd)
        except (OSError, AttributeError) as exc:
            griff.fehlercode = getattr(exc, "errno", None)
            griff._fehler = "dup: %s" % exc
        _offen.append(griff)
        return griff
    griff = Griff.__new__(Griff)
    griff.pid = None
    griff.fehlercode = None
    griff._fehler = None
    griff._handle = None
    try:
        eigen = _winapi.GetCurrentProcess()
        griff._handle = _winapi.DuplicateHandle(
            eigen, handle, eigen, 0, False, _winapi.DUPLICATE_SAME_ACCESS)
    except OSError as exc:
        griff.fehlercode = exc.winerror
        griff._fehler = "DuplicateHandle: %s" % exc
    else:
        griff.pid = _prozess_nummer(griff._handle)
    _offen.append(griff)
    return griff


def _beendetes_kind():
    """Eigenes, schon beendetes Kind. Sein Prozess-Objekt lebt, bis der Griff in
    `Popen._handle` zu ist; die Nummer ist also noch ihm zugeordnet.

    SYS-FENSTER-01 E3: Der Test-Schutz startet das Kind mit CREATE_NO_WINDOW; Windows
    haengt ihm dann einen Konsolen-Host (conhost.exe) an, der das Prozess-Objekt des
    Kindes noch ca. 10 ms nach dessen Ende festhaelt (gemessen). Ein Test, der nach
    `griff_zu()` "kein Griff mehr" erwartet, sah so eine fremde Startzeit. Darum
    laeuft das Kind, bis seine Standardeingabe zu ist; die Konsolen-Hosts werden vorher
    erfasst und nach dem Ende abgewartet (Ereignis statt Wartezeit). Der Start traegt
    CREATE_NO_WINDOW fest (Schutz an oder aus): der Konsolen-Host existiert in beiden
    Modi; findet psutil keinen, ist die Liste leer.
    Leben Konsolen-Hosts nach `KIND_KAPPE_S` noch, scheitert der Aufruf laut
    (AssertionError mit PIDs), nie still. Der Konsolen-Host wird erst nach der
    Bereit-Zeile des Kindes erfasst."""
    import psutil
    kind = subprocess.Popen([sys.executable, "-c",
                             "import sys; print('bereit', flush=True); sys.stdin.read()"],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        # Bereit-Zeile: das Kind laeuft, seine Konsole ist initialisiert, der Konsolen-Host
        # ist angehaengt (Ereignis statt Wartezeit; direkt nach Popen war die Liste in 2 von
        # 50 Aufrufen noch leer). Kein Zeilenende = Kind vorzeitig beendet: laut scheitern.
        if kind.stdout.readline().strip() != b"bereit":
            raise AssertionError("Kind meldete nicht bereit (rc=%r)" % kind.poll())
        hosts = psutil.Process(kind.pid).children(recursive=True)
        kind.stdin.close()
        kind.wait(timeout=KIND_KAPPE_S)
        kind.stdout.close()
        _, lebend = psutil.wait_procs(hosts, timeout=KIND_KAPPE_S)
        if lebend:
            raise AssertionError("Konsolen-Host(s) leben nach %d s noch: PIDs %s"
                                 % (KIND_KAPPE_S, [p.pid for p in lebend]))
    except (subprocess.TimeoutExpired, psutil.Error, AssertionError):
        kind.kill()
        kind.wait(timeout=KIND_KAPPE_S)
        raise
    return kind


def tote_nummer_mit_griff():
    """Nummer eines beendeten Prozesses, die bis zum Rahmen-Ende belegt bleibt.

    Fuer Fragen, die `tot` erwarten. Der offene Griff haelt auch die Startzeit
    lesbar; wer "keine Startzeit" erwartet, nimmt `tote_nummern_ohne_griff`."""
    if os.name != "nt":
        # POSIX: pidfd VOR dem Ende oeffnen, dann beenden lassen; er wird
        # lesbar (tot) und bleibt gueltig. Danach ist die Nummer bis zum
        # Rahmen-Ende durch den Griff belegt.
        kind = subprocess.Popen([sys.executable, "-c", "pass"],
                                stdin=subprocess.DEVNULL)
        griff = halte(kind.pid)
        try:
            kind.wait(timeout=KIND_KAPPE_S)
        except subprocess.TimeoutExpired:
            kind.kill()
            kind.wait(timeout=KIND_KAPPE_S)
            raise
        if griff.zustand() != TOT:
            raise AssertionError("tote Nummer nicht herstellbar: " + griff.meldung())
        return griff.pid
    kind = _beendetes_kind()
    griff = halte(kind.pid)
    kind._handle.Close()
    if griff.zustand() != TOT:
        raise AssertionError("tote Nummer nicht herstellbar: " + griff.meldung())
    return griff.pid


class ToterKandidat:
    """Beendeter Prozess: Nummer, Startzeit und ein Griff, der die Nummer belegt,
    bis `griff_zu()` ihn unmittelbar vor der Frage schliesst."""

    def __init__(self, griff, start):
        self.griff = griff
        self.pid = griff.pid
        self.start = start

    def griff_zu(self):
        """Gibt das Prozess-Objekt frei; startet keinen Zweitprozess."""
        self.griff.schliessen()


def tote_nummern_ohne_griff(start_lesen, anzahl=5):
    """`anzahl` `ToterKandidat`e; zur Frage ist ihr Griff zu.

    Grenze: Zwischen `griff_zu()` und dem Lesen bleibt ein Fenster, in dem Windows
    die Nummer neu vergeben kann. Es ist nur kurz, weil jeder Griff bis
    unmittelbar vor seiner eigenen Frage offen bleibt; schloessen alle beim
    Aufbau, waeren die Nummern unter Last zur Frage schon vergeben.

    Vor einem Verbot von Zweitprozessen aufzurufen, in `griffe_bis_testende()`.
    `start_lesen(nummer)` liest die Startzeit, solange das Prozess-Objekt besteht.
    Der Test fragt der Reihe nach: `griff_zu()`, sofort lesen. `None` ist der
    Erfolg; gleiche Startzeit heisst, das Prozess-Objekt lebt (ein echter Defekt);
    andere Startzeit heisst, nächster Kandidat. Griffe nicht gefragter Kandidaten
    schliesst der Rahmen.

    Wert 5 / Quelle: Plan SYS-TESTBAU-01 Bau Schritt 4; gemessen waren 27 von 30
    toten Nummern neu vergeben, also nicht jede / Folge: sind alle fuenf neu
    vergeben, wird der Test rot, nie uebersprungen."""
    if os.name != "nt":
        raise RuntimeError("tote_nummern_ohne_griff ist ein Windows-Beleg "
                           "(Startzeit am Prozess-Objekt); unter POSIX gibt es "
                           "sie am toten pidfd nicht")
    kandidaten = []
    for _ in range(anzahl):
        kind = _beendetes_kind()
        griff = halte(kind.pid)
        kind._handle.Close()
        start = start_lesen(griff.pid)
        if start is None:
            raise AssertionError("Startzeit des eigenen Kindes nicht lesbar, "
                                 "Griff: " + griff.meldung())
        kandidaten.append(ToterKandidat(griff, start))
    return kandidaten


#: GL-37 #4261: Pflichtzeile jedes Bau-Auftrags; Vorflug und Self-Check #22 verlangen sie.
RECHNERLAST_ZEIT_ZEILE = "Rechnerlast/Zeit: entfällt, weil Test-Fixture ohne Rechenlauf"


def schreibe_bau_auftrag(pfad, text="Auftrag"):
    """Schreibt einen Bau-Auftrag mit der Pflichtzeile `Rechnerlast/Zeit` (UTF-8)."""
    pfad.write_text(text.rstrip("\n") + "\n" + RECHNERLAST_ZEIT_ZEILE + "\n",
                    encoding="utf-8")
    return pfad
