"""#575 audit: final standalone contract, points 03/05/08 (split from live_oc_e3_adapter.py).

Only disposable canaries; body in oc_v2_live_hilfen.final_standalone_contract.
"""
import pytest
from oc_v2_live_hilfen import opencode, final_standalone_contract  # noqa: F401  (pytest-Fixture)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Actual cli_adapter command, production overlay and model tool states",
    zustaendig="Ticket #575",
)


@pytest.mark.parametrize("point", ["03", "05", "08"])
def test_final_standalone_contract(opencode, tmp_path, point, monkeypatch):
    """One serial real run per point, using the final production argv builder."""
    final_standalone_contract(opencode, tmp_path, point, monkeypatch)
