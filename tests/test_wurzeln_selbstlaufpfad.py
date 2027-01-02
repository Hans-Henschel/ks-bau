"""Die Zustands-Adressen sind weg: weder die Stellung (W-RG-9, #1415) noch die Sperrtafel
(W-ABBAU-11, #1009) haben noch eine Adresse in `wurzeln`."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import wurzeln  # noqa: E402


def test_stellungs_adresse_gibt_es_nicht_mehr():
    # W-RG-9: den Schalter "Selbstlauf" und seinen Pfad gibt es nicht mehr.
    assert not hasattr(wurzeln, "selbstlauf" + "pfad")
    assert not hasattr(wurzeln, "SELBSTLAUF" + "_DATEI")


def test_sperrtafel_adresse_gibt_es_nicht_mehr():
    assert not hasattr(wurzeln, "tafel" + "pfad")
    assert not hasattr(wurzeln, "TAFEL" + "_DATEI")
