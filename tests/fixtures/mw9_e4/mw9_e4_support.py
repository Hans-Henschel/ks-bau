"""Private Windows event/identity helpers, no provider or telemetry access."""
import ctypes as C
from ctypes import wintypes as W
import json
import os
from pathlib import Path

K = C.WinDLL("kernel32", use_last_error=True)
for name, args, rest in (
    ("CreateEventW", [W.LPVOID, W.BOOL, W.BOOL, W.LPCWSTR], W.HANDLE),
    ("SetEvent", [W.HANDLE], W.BOOL),
    ("WaitForSingleObject", [W.HANDLE, W.DWORD], W.DWORD),
    ("OpenProcess", [W.DWORD, W.BOOL, W.DWORD], W.HANDLE),
    ("GetCurrentProcess", [], W.HANDLE),
    ("GetProcessTimes", [W.HANDLE] + [C.POINTER(W.FILETIME)] * 4, W.BOOL),
    ("TerminateProcess", [W.HANDLE, W.UINT], W.BOOL),
    ("GetHandleInformation", [W.HANDLE, C.POINTER(W.DWORD)], W.BOOL),
    ("CloseHandle", [W.HANDLE], W.BOOL),
):
    fn = getattr(K, name)
    fn.argtypes, fn.restype = args, rest

# Source: existing replay timeout tests/test_mw9_e1_e3.py (10 s).
# Only a hung-test cap, never evidence of completion or a product deadline.
CAP = 10


def check(ok):
    if not ok:
        raise C.WinError(C.get_last_error())
    return ok


def start_time(handle):
    times = [W.FILETIME() for _ in range(4)]
    check(K.GetProcessTimes(handle, *(C.byref(t) for t in times)))
    return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime


def identity(pid=None):
    if pid is None:
        return {"pid": os.getpid(), "start": start_time(K.GetCurrentProcess())}
    h = check(K.OpenProcess(0x1000, False, pid))
    try:
        return {"pid": pid, "start": start_time(h)}
    finally:
        check(K.CloseHandle(h))


def save(folder, name, obj):
    # Fresh tmp_path files; signal only after flush/close, never read partially.
    with (Path(folder) / (name + ".json")).open("x", encoding="utf-8") as f:
        json.dump(obj, f)


def load(folder, name):
    return json.loads((Path(folder) / (name + ".json")).read_text(encoding="utf-8"))


class Event:
    def __init__(self, token, name):
        self.h = check(K.CreateEventW(None, True, False, r"Local\mw9_e4_" + token + "_" + name))

    def set(self):
        check(K.SetEvent(self.h))

    def wait(self, seconds=CAP):
        result = K.WaitForSingleObject(self.h, 0xFFFFFFFF if seconds is None else seconds * 1000)
        if result != 0:
            raise AssertionError(f"event missing: {result}")

    def close(self):
        check(K.CloseHandle(self.h))


class Process:
    """Retain OS object; validate PID + exact FILETIME before any kill."""
    def __init__(self, ident):
        self.ident = ident
        self.h = check(K.OpenProcess(0x1000 | 0x100000 | 1, False, ident["pid"]))
        if start_time(self.h) != ident["start"]:
            K.CloseHandle(self.h)
            raise AssertionError("PID reused; no kill")

    def alive(self):
        result = K.WaitForSingleObject(self.h, 0)
        if result not in (0, 0x102):
            raise AssertionError(f"process state unknown: {result}")
        return result == 0x102

    def dead(self):
        result = K.WaitForSingleObject(self.h, CAP * 1000)
        assert result == 0, ("own process survived", self.ident, result)

    def kill(self):
        if self.alive():
            assert start_time(self.h) == self.ident["start"], "identity changed; no kill"
            ok = K.TerminateProcess(self.h, 91)
            # Exit can win between the held-handle query and termination.
            # Access denied is NOT death: only a signaled retained handle is.
            if not ok:
                error = C.get_last_error()
                if K.WaitForSingleObject(self.h, CAP * 1000) != 0:
                    raise C.WinError(error)
        self.dead()

    def close(self):
        check(K.CloseHandle(self.h))
