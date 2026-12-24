"""Waechter-Test (W8): die Fixtur `_ablage_ordner_isoliert` (conftest) lehnt Ablage-Zugriffe ausserhalb des Test-Ordners ab."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

import ablage_zustand

_SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="geprueft wird gerade die Vererbung der Umgebung ueber die Prozessgrenze (ein echter Kindprozess)",
    zustaendig="SYS-PCLAST-01 #1864",
)


def test_schreiben_im_testordner_ist_ok(tmp_path):
    assert ablage_zustand.aendere("x.json", lambda e: dict(e, a=1)) is True
    assert ablage_zustand.lies("x.json") == {"a": 1}
    assert Path(ablage_zustand.pfad("x.json")).is_relative_to(tmp_path)


def test_schreiben_ausserhalb_ist_fehler(tmp_path, monkeypatch):
    fremd = tmp_path.parent / (tmp_path.name + "_fremd")             # Geschwister des Test-Ordners, ausserhalb
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(fremd))
    with pytest.raises(pytest.fail.Exception) as exc:
        ablage_zustand.aendere("x.json", lambda e: dict(e, a=1))
    assert str(fremd) in str(exc.value)
    assert not fremd.exists()                                          # nichts angelegt


def test_echter_standardordner_ist_fehler(monkeypatch, tmp_path):
    konto = tmp_path / "konto" / "ks-bau"
    monkeypatch.setattr(ablage_zustand, "konto_standardpfad", lambda: str(konto))
    monkeypatch.setenv("LOCALAPPDATA", str(konto.parent))
    monkeypatch.delenv("KS_ABLAGE_ORDNER")                             # wie nach `monkeypatch.undo()`
    with pytest.raises(RuntimeError) as exc:
        ablage_zustand.lies("x.json")
    assert str(konto) in str(exc.value)


def test_kindprozess_erbt_ablage_ordner(tmp_path):
    code = "import sys; sys.path.insert(0, sys.argv[1]); import ablage_zustand; print(ablage_zustand.ordner())"
    aus = subprocess.run([sys.executable, "-c", code, str(_SCRIPTS)], env=dict(os.environ),
                         capture_output=True, text=True, check=True).stdout.strip()
    assert aus == str(tmp_path / "ablage_zustand")
