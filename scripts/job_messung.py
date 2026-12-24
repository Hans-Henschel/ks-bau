#!/usr/bin/env python3
"""KS Job-Messer (SYS-PCLAST-01 GL-18 E1): CPU-Sekunden und aktueller Speicher
des ganzen Prozessbaums ueber ein Windows Job Object.

Nur Standardbibliothek (``ctypes``), kein pywin32. Beim Import keine Systemarbeit
und keine Windows-Bindung: die DLL-Bindung geschieht erst beim ersten Aufruf von
``Job.anlegen()``; unter anderen Plattformen wirft dieser Aufruf
``NichtUnterstuetzt`` (nicht der Import).

Bewusst KEINE Limits am Job: kein ``KILL_ON_JOB_CLOSE`` (das Verhalten der Kinder
bleibt unveraendert) und kein ``BREAKAWAY_OK`` (es entliesse Kinder aus der
Zaehlung). Das Job-Accounting enthaelt auch bereits beendete Mitglieder.

Belege (Labor, Windows 11): pclast/gl18 (Beleg-Ablage): acc.py, mem.py, selbst.py.
Klasse 28 (``JobObjectMemoryUsageInformation``, Feld ``JobMemory``) stammt aus
``winnt.h`` und ist nur im Labor belegt (mem.py, out_mem.txt).
"""

from __future__ import annotations

import sys

# Informationsklassen von QueryInformationJobObject (winnt.h).
KLASSE_BASIC_ACCOUNTING = 1
KLASSE_MEMORY_USAGE = 28

_EINHEIT_SEKUNDEN = 1e-7  # TotalUserTime/TotalKernelTime zaehlen 100-ns-Einheiten


class NichtUnterstuetzt(RuntimeError):
    """Job Objects gibt es nur unter Windows (Plattform-Grenze)."""


class MessFehler(RuntimeError):
    """Eine Betriebssystem-Abfrage am Job ist fehlgeschlagen."""


_api = None


def _bindung():
    """Bindet kernel32 einmal; nur unter Windows."""
    global _api
    if _api is not None:
        return _api
    if sys.platform != "win32":
        raise NichtUnterstuetzt("Job Objects nur unter Windows")
    import ctypes
    from ctypes import wintypes

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.GetCurrentProcess.argtypes = []
    k.AssignProcessToJobObject.restype = wintypes.BOOL
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    k.QueryInformationJobObject.restype = wintypes.BOOL
    k.QueryInformationJobObject.argtypes = [
        wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD)]
    k.CloseHandle.restype = wintypes.BOOL
    k.CloseHandle.argtypes = [wintypes.HANDLE]

    class BasicAccounting(ctypes.Structure):
        _fields_ = [("TotalUserTime", ctypes.c_int64),
                    ("TotalKernelTime", ctypes.c_int64),
                    ("ThisPeriodTotalUserTime", ctypes.c_int64),
                    ("ThisPeriodTotalKernelTime", ctypes.c_int64),
                    ("TotalPageFaultCount", wintypes.DWORD),
                    ("TotalProcesses", wintypes.DWORD),
                    ("ActiveProcesses", wintypes.DWORD),
                    ("TotalTerminatedProcesses", wintypes.DWORD)]

    class MemoryUsage(ctypes.Structure):
        _fields_ = [("JobMemory", ctypes.c_uint64),
                    ("PeakJobMemoryUsed", ctypes.c_uint64)]

    _api = (ctypes, wintypes, k, BasicAccounting, MemoryUsage)
    return _api


class Job:
    """Ein Job Object ohne Limits; ein Handle je Werkzeug-Prozess."""

    def __init__(self, handle) -> None:
        self._h = handle

    @classmethod
    def anlegen(cls) -> "Job":
        ctypes, _wt, k, _ba, _mu = _bindung()
        handle = k.CreateJobObjectW(None, None)
        if not handle:
            raise MessFehler(f"CreateJobObjectW fehlgeschlagen (Fehler {ctypes.get_last_error()})")
        return cls(handle)

    def eigenen_prozess_zuweisen(self) -> None:
        """Der aufrufende Prozess wird Mitglied; spaetere Kinder erben das."""
        ctypes, _wt, k, _ba, _mu = _bindung()
        if not k.AssignProcessToJobObject(self._h, k.GetCurrentProcess()):
            raise MessFehler(
                f"AssignProcessToJobObject fehlgeschlagen (Fehler {ctypes.get_last_error()})")

    def prozess_zuweisen(self, prozess_handle) -> None:
        """Fremden Prozess am vom Aufrufer gehaltenen Griff zuweisen.

        Der Griff bleibt Eigentum des Aufrufers. Vor dem Fortsetzen zuweisen,
        damit auch alle spaeteren Nachkommen (einschliesslich Waisen) erben.
        """
        ctypes, _wt, k, _ba, _mu = _bindung()
        if not k.AssignProcessToJobObject(self._h, prozess_handle):
            raise MessFehler(
                f"AssignProcessToJobObject fehlgeschlagen (Fehler {ctypes.get_last_error()})")

    def lebende_prozesse(self) -> int:
        """Aktive Job-Mitglieder, auch hinter beendeten Zwischenprozessen.

        Nur Klasse 1; kein Speicher-Messaufruf. Abfragefehler sind MessFehler,
        niemals ein leerer Job.
        """
        _ctypes, _wt, _k, basic, _speicher = _bindung()
        return int(self._abfragen(KLASSE_BASIC_ACCOUNTING, basic()).ActiveProcesses)

    def _abfragen(self, klasse: int, struktur):
        ctypes, wt, k, _ba, _mu = _bindung()
        n = wt.DWORD()
        if not k.QueryInformationJobObject(self._h, klasse, ctypes.byref(struktur),
                                           ctypes.sizeof(struktur), ctypes.byref(n)):
            raise MessFehler(f"QueryInformationJobObject Klasse {klasse} fehlgeschlagen "
                             f"(Fehler {ctypes.get_last_error()})")
        return struktur

    def lesen(self) -> tuple:
        """``(cpu_sekunden, speicher_bytes, aktiv, gesamt)``: CPU = User + Kernel
        aller Mitglieder inkl. beendeter; Speicher = aktuell belegter Job-Speicher
        (Klasse 28, ``JobMemory``). Wirft ``MessFehler`` -- kein stiller Ersatz."""
        _ctypes, _wt, _k, basic, speicher = _bindung()
        b = self._abfragen(KLASSE_BASIC_ACCOUNTING, basic())
        m = self._abfragen(KLASSE_MEMORY_USAGE, speicher())
        cpu = (b.TotalUserTime + b.TotalKernelTime) * _EINHEIT_SEKUNDEN
        return cpu, int(m.JobMemory), int(b.ActiveProcesses), int(b.TotalProcesses)

    def schliessen(self) -> None:
        if self._h:
            _ctypes, _wt, k, _ba, _mu = _bindung()
            k.CloseHandle(self._h)
            self._h = None
