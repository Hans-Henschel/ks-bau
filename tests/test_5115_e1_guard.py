"""E1: ein expliziter Unterordner der Konto-Ablage darf nicht beschrieben werden."""
import pytest

import ablage_zustand


def test_unterordner_der_kontoablage_ist_gesperrt(tmp_path, monkeypatch):
    konto = tmp_path / "ablage_zustand"
    monkeypatch.setattr(ablage_zustand, "konto_standardpfad", lambda: str(konto), raising=False)
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(konto / "kind"))
    with pytest.raises(RuntimeError):
        ablage_zustand.ordner()
