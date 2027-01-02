"""#575: each real V2 plugin effect, SDK-free disposable source tree.

Python transport endpoints are replaced at the external-notification boundary:
no Mini messages, real credentials, ticket mutation or report content leave the test.
Nearest existing test: live_oc_gate_v2 (only gate); this detects unregistered

Split (rot-vor-gruen 300 s limit per file): first three plugins + auto-only here,
remaining plugins + auto-and-overlay in live_oc_plugins_v2_b.py; bodies in
oc_v2_live_hilfen (plugin_effect, all_plugins_gate_and_no_double_load).
"""
import pytest
from oc_v2_live_hilfen import (
    opencode, NAMES, plugin_effect, all_plugins_gate_and_no_double_load,  # noqa: F401  (pytest-Fixture)
)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter='Actual OpenCode 2.4.4 host/model and production JS effects',
    zustaendig='Ticket #575',
)


@pytest.mark.parametrize('name', NAMES[:3])
def test_plugin_effect(opencode, tmp_path, name):
    plugin_effect(opencode, tmp_path, name)


@pytest.mark.parametrize('loader', ['auto-only'])
def test_all_plugins_gate_and_no_double_load(opencode, tmp_path, loader):
    all_plugins_gate_and_no_double_load(opencode, tmp_path, loader)
