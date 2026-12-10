"""GL5-E15: YAML-Vertrag des Cache-Fuell-Workflows auf `main`.

Der hosted Vortest findet den `main`-Cache nur mit denselben Eingaben wie `ks-vortest.yml`; deshalb prueft der Test
die Gleichheit beider Dateien. Ob ein PR-Lauf den Cache wirklich trifft, belegt er nicht (Messung nach der Landung).
"""
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/ks-cache-main.yml"
VORTEST = ROOT / ".github/workflows/ks-vortest.yml"


@pytest.fixture(scope="module")
def workflow():
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def vortest():
    return yaml.safe_load(VORTEST.read_text(encoding="utf-8"))


def _schritt_mit_aktion(schritte, aktion):
    treffer = [s for s in schritte if s.get("uses") == aktion]
    assert len(treffer) == 1, aktion
    return treffer[0]


