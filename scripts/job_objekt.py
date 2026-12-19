#!/usr/bin/env python3
"""Windows-Job fuer geschlossene Prozessbaeume; ohne Repo-Abhaengigkeiten."""
import ctypes
import threading
from ctypes import wintypes

# Job-Objekt (ctypes). Quellen: Microsoft "Job Objects" und "Nested Jobs"
# (https://learn.microsoft.com/en-us/windows/win32/procthread/nested-jobs: verschachtelte Jobs ab Windows 8,
# der Treiber darf selbst schon in einem Job liegen), JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
# JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000, JobObjectExtendedLimitInformation = 9, CREATE_SUSPENDED = 0x4.
# KEIN Breakaway-Recht (kein BREAKAWAY_OK): Nachfahren erben den Job und koennen ihn nicht verlassen.
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
JOB_OBJECT_EXTENDED_LIMIT_INFO = 9
CREATE_SUSPENDED = 0x00000004
PROCESS_SET_QUOTA = 0x0100
PROCESS_TERMINATE = 0x0001
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


class _JobBasis(ctypes.Structure):
    _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD)]


class _JobIo(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint64) for n in ("ReadOperationCount", "WriteOperationCount",
                                                "OtherOperationCount", "ReadTransferCount",
                                                "WriteTransferCount", "OtherTransferCount")]


class _JobErweitert(ctypes.Structure):
    _fields_ = [("BasicLimitInformation", _JobBasis), ("IoInfo", _JobIo),
                ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


class Job:
    """Windows-Job-Objekt fuer den Zielbaum. Abbruch = `TerminateJobObject` (erreicht auch Waisen, deren Eltern
    schon tot sind). Schliessen beendet verbliebene Prozesse (KILL_ON_JOB_CLOSE): nach dem Lauf werden auch
    absichtlich ueberlebende Waisen des Tests beendet (Messhygiene, die Pruefung des Ueberlebens ist Sache des
    Tests selbst, nicht des Treibers).
    Rest-Risiko (benannt): zwischen `CreateProcess` und `AssignProcessToJobObject` ist der Prozess per
    CREATE_SUSPENDED angehalten, er startet in dieser Zeit kein Kind; das Anhalten per `NtResumeProcess`
    (psutil `resume`) auf einen mit CREATE_SUSPENDED erzeugten Prozess ist auf diesem Rechner UNGEMESSEN."""

    def __init__(self):
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        k.CreateJobObjectW.restype = wintypes.HANDLE
        k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD]
        k.SetInformationJobObject.restype = wintypes.BOOL
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.OpenProcess.restype = wintypes.HANDLE
        k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k.AssignProcessToJobObject.restype = wintypes.BOOL
        k.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k.TerminateJobObject.restype = wintypes.BOOL
        k.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
        k.IsProcessInJob.restype = wintypes.BOOL
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        self._k = k
        self._sperre = threading.Lock()
        self._h = k.CreateJobObjectW(None, None)
        if not self._h:
            raise ctypes.WinError(ctypes.get_last_error())
        info = _JobErweitert()
        info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not k.SetInformationJobObject(self._h, JOB_OBJECT_EXTENDED_LIMIT_INFO, ctypes.byref(info),
                                         ctypes.sizeof(info)):
            raise ctypes.WinError(ctypes.get_last_error())

    def zuweisen(self, pid):
        k = self._k
        ph = k.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, pid)
        if not ph:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            if not k.AssignProcessToJobObject(self._h, ph):
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            k.CloseHandle(ph)

    def enthaelt(self, pid):
        """Gehoert der Prozess zu diesem Job? (billig; nicht oeffenbarer/beendeter Prozess -> False)"""
        k = self._k
        ph = k.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not ph:
            return False
        try:
            drin = wintypes.BOOL(0)
            with self._sperre:
                if not self._h or not k.IsProcessInJob(ph, self._h, ctypes.byref(drin)):
                    return False
            return bool(drin.value)
        finally:
            k.CloseHandle(ph)

    def beenden(self):
        with self._sperre:                  # Hook-Thread und Haupt-Thread: kein Zugriff auf geschlossenen Handle
            if self._h and not self._k.TerminateJobObject(self._h, 1):
                raise ctypes.WinError(ctypes.get_last_error())

    def schliessen(self):
        with self._sperre:                  # danach ist beenden() ein No-op
            if self._h:
                self._k.CloseHandle(self._h)
                self._h = None
