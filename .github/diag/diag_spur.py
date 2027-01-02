"""Spur je xdist-Arbeiter: Anfang/Ende jedes Tests, sofort auf Platte."""
import os, time
import pytest
W = os.environ.get("PYTEST_XDIST_WORKER", "haupt")
F = open(f"D:/diag6512/spur-{W}.txt", "a", encoding="utf-8", buffering=1)
def z(t): F.write(f"{time.strftime('%H:%M:%S')} {os.getpid()} {t}\n")
z("start")
@pytest.hookimpl(tryfirst=True)
def pytest_runtest_logstart(nodeid, location):
    if W != "haupt": z("> " + nodeid)
@pytest.hookimpl(trylast=True)
def pytest_runtest_logfinish(nodeid, location):
    if W != "haupt": z("< " + nodeid)


class DiagHalt(BaseException):
    """Diagnose: endloses Neu-Einreichen nach 6 Fehlern beenden."""


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    import sys, traceback
    v = sys.modules.get("scripts.verteiler")
    if v is None or getattr(v, "_diag6512", False): return
    v._diag6512 = True
    echt, zahl = v.einreichen, {}
    def einreichen(auftrag, angaben):
        try: return echt(auftrag, angaben)
        except OSError as exc:
            zahl[auftrag] = zahl.get(auftrag, 0) + 1
            with open("D:/diag6512/spur-fehler.txt", "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%H:%M:%S')} {W} {os.environ.get('PYTEST_CURRENT_TEST')} Nr {zahl[auftrag]}: {type(exc).__name__} {exc!r}\n")
                if zahl[auftrag] <= 2: f.write(traceback.format_exc() + "\n")
            if zahl[auftrag] >= 6: raise DiagHalt("Neu-Einreichen endlos") from None
            raise
    v.einreichen = einreichen
