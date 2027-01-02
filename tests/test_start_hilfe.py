"""SYS-FENSTER-01 E2 / Beispiel 3: Start-Hilfe, ohne Prozessstart."""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import start_hilfe  # noqa: E402

NO_WINDOW = 0x08000000
NEW_GROUP = 0x00000200


@pytest.fixture
def windows(monkeypatch):
    monkeypatch.setattr(start_hilfe, "_NT", True)


@pytest.fixture
def posix(monkeypatch):
    monkeypatch.setattr(start_hilfe, "_NT", False)


def test_konstante_ist_microsoft_wert():
    assert start_hilfe.CREATE_NO_WINDOW == NO_WINDOW


def test_windows_ohne_bestehende_flags(windows):
    assert start_hilfe.flags_verborgen() == NO_WINDOW


def test_windows_mit_prozessgruppe_behaelt_beide(windows):
    erg = start_hilfe.flags_verborgen(NEW_GROUP)
    assert erg & NO_WINDOW
    assert erg & NEW_GROUP
    assert erg == NO_WINDOW | NEW_GROUP


def test_windows_subprocess_konstante_wird_verstanden(windows):
    if not hasattr(subprocess, "CREATE_NEW_PROCESS_GROUP"):
        pytest.skip("nur unter Windows vorhanden")
    erg = start_hilfe.flags_verborgen(subprocess.CREATE_NEW_PROCESS_GROUP)
    assert erg == NO_WINDOW | NEW_GROUP


def test_nicht_windows_ist_leer(posix):
    assert start_hilfe.flags_verborgen() == 0
    assert start_hilfe.flags_verborgen(NEW_GROUP) == 0
    assert start_hilfe.verborgen_kwargs() == {}
    assert start_hilfe.verborgen_kwargs(NEW_GROUP) == {}


@pytest.mark.parametrize("flag", [0x8, 0x10, 0x8 | 0x10, NEW_GROUP | 0x8])
def test_detached_oder_neue_konsole_wirft_immer(windows, flag):
    with pytest.raises(ValueError):
        start_hilfe.flags_verborgen(flag)
    with pytest.raises(ValueError):
        start_hilfe.verborgen_kwargs(flag)


def test_detached_wirft_auch_nicht_windows(posix):
    with pytest.raises(ValueError):
        start_hilfe.flags_verborgen(0x8)
    with pytest.raises(ValueError):
        start_hilfe.verborgen_kwargs(0x10)


def test_kwargs_windows(windows):
    assert start_hilfe.verborgen_kwargs() == {"creationflags": NO_WINDOW}
    assert start_hilfe.verborgen_kwargs(NEW_GROUP) == {"creationflags": NO_WINDOW | NEW_GROUP}
