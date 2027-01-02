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
