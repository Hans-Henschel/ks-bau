"""RV-3: Form der Rechner-Daten (config/rechner.json) und lauter Fehler an der Dateigrenze.

Laien-Ebene: Rechner-Besonderheiten stehen als Daten in einer Datei; fehlt sie oder ist sie kaputt,
meldet das System es laut, statt mit alten Festwerten weiterzumachen.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import runner_namen  # noqa: E402

DATEI = ROOT / "config" / "rechner.json"

_VOLL = {"runner_praefix": "p", "runner_test": [], "runner_vortest": [], "runner_gate": []}


def test_rechner_json_form():
    """Faengt: config/rechner.json fehlt, ist kein gueltiges JSON oder verliert ein Pflichtfeld
    (_zweck, je Rechner runner_praefix und die drei Runner-Listen); optionale Felder werden
    nur auf ihre Form geprueft, nicht auf bestimmte Rechner verteilt. Faengt nicht: ob die Werte am
    echten Rechner stimmen (Razer-Klon/ssh: Abweichungs-Notiz, Pruefung RV-8)."""
    daten = json.loads(DATEI.read_text(encoding="utf-8"))
    assert daten["_zweck"].strip()
    rechner = runner_namen.lade_rechner(DATEI)
    for eintrag in rechner.values():
        assert eintrag["runner_praefix"]
        for feld in ("runner_test", "runner_vortest", "runner_gate"):
            assert isinstance(eintrag[feld], list)
        for feld in ("klon", "fern_zugang"):
            if feld in eintrag:
                assert isinstance(eintrag[feld], str) and eintrag[feld].strip()


def _fall(**aend):
    eintrag = dict(_VOLL)
    eintrag.update(aend)
    return json.dumps({"_zweck": "x", "rechner": {"a": eintrag}})


@pytest.mark.parametrize("inhalt", [
    None,
    "{kaputt",
    "[]",
    json.dumps({"_zweck": " ", "rechner": {"a": _VOLL}}),
    json.dumps({"_zweck": "x", "rechner": {}}),
    _fall(runner_praefix=""),
    _fall(klon=5),
    _fall(runner_test="ks-x"),
])
def test_lade_rechner_laut_bei_fehlender_oder_kaputter_datei(tmp_path, inhalt):
    """Faengt: stillen Rueckfall auf Festwerte bei fehlender/kaputter/unvollstaendiger Datei."""
    pfad = tmp_path / "rechner.json"
    if inhalt is not None:
        pfad.write_text(inhalt, encoding="utf-8")
    with pytest.raises(ValueError, match="Rechner-Daten"):
        runner_namen.lade_rechner(pfad)
