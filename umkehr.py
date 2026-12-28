"""Pytest-Plugin der Messung: Tests einer Datei in umgekehrter Reihenfolge (landet nicht)."""
import pytest

@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(items):
    items.reverse()
