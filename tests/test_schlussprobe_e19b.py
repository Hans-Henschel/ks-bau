"""Beispiel-Tests der Wegwerf-Funktion quersumme() (Schlussprobe E19b, #5181)."""

import importlib

import pytest


def _modul():
    return importlib.import_module("schlussprobe_e19b")


def test_beispiel_1_null():
    assert _modul().quersumme(0) == 0


def test_beispiel_2_vierstellig():
    assert _modul().quersumme(4711) == 13


def test_beispiel_3_negativ():
    with pytest.raises(ValueError):
        _modul().quersumme(-5)


def test_beispiel_4_bool():
    with pytest.raises(TypeError):
        _modul().quersumme(True)
