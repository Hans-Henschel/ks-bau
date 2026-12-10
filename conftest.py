"""Lokale pytest-Last vor tests/conftest.py erfassen (GL-17, #3458)."""
import pytest

from scripts.pytest_lastriegel import Riegel, deckeln, xdist_aktiv

_riegel = Riegel()


@pytest.hookimpl(tryfirst=True)
def pytest_cmdline_main(config):
    deckeln(config.option, _riegel.umgebung)


def pytest_configure(config):
    abweisung = _riegel.poodle_pruefen(config.option)
    if abweisung:
        pytest.exit(abweisung, returncode=3)
    if xdist_aktiv(config.option):
        _riegel.einlassen(config.option)


def pytest_collection_modifyitems(config, items):
    if not xdist_aktiv(config.option):
        _riegel.einlassen(config.option, (str(item.path) for item in items))


def pytest_unconfigure(config):
    _riegel.freigeben()
