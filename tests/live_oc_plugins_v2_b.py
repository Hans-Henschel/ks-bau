"""#575: each real V2 plugin effect, part b (split from live_oc_plugins_v2.py).

Plugins 4/5 and the adapter-style overlay combination; bodies in oc_v2_live_hilfen.
"""
import pytest
from oc_v2_live_hilfen import (
    opencode, NAMES, plugin_effect, all_plugins_gate_and_no_double_load,  # noqa: F401  (pytest-Fixture)
)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Actual OpenCode 2.4.4 host/model and production JS effects',
    zustaendig='Ticket #575',
)


@pytest.mark.parametrize('name', NAMES[3:])
def test_plugin_effect(opencode, tmp_path, name):
    plugin_effect(opencode, tmp_path, name)


@pytest.mark.parametrize('loader', ['auto-and-overlay'])
def test_all_plugins_gate_and_no_double_load(opencode, tmp_path, loader):
    all_plugins_gate_and_no_double_load(opencode, tmp_path, loader)
