"""RV-3: Form der Rechner-Daten (config/rechner.json) und lauter Fehler an der Dateigrenze.

Laien-Ebene: Rechner-Besonderheiten stehen als Daten in einer Datei; fehlt sie oder ist sie kaputt,
meldet das System es laut, statt mit alten Festwerten weiterzumachen.
"""
import json
import re
import sys
from pathlib import Path

import pytest
import yaml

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


# --- #5324 Startbremse je Rechner: start_grenze_prozent + Pflicht-Begleitfeld start_grenze_grund ---

_GRUND = "Hans 2026-12-22, #5324: Lastgrenze Mini 90 statt 80"


def _fall_roh(**aend):
    """Wie _fall, aber NaN bleibt NaN (json.dumps schreibt das Wort NaN, json.loads liest es)."""
    return _fall(**aend)


@pytest.mark.parametrize("wert", ["90", True, 0, 101, float("nan"), -5, float("inf"), None,
                                  pytest.param(10**400, id="riesenzahl")])
def test_start_grenze_prozent_ungueltig_laut(tmp_path, wert):
    """Beispiel 4. Faengt: eine ungueltige Grenze (Text, bool, <= 0, > 100, NaN, unendlich) wird still
    angenommen; NaN wuerde die Bremse still ausschalten. Faengt nicht: ob 90 fachlich passt."""
    pfad = tmp_path / "rechner.json"
    pfad.write_text(_fall_roh(start_grenze_prozent=wert, start_grenze_grund=_GRUND), encoding="utf-8")
    with pytest.raises(ValueError, match=r"a\.start_grenze_prozent"):
        runner_namen.lade_rechner(pfad)


@pytest.mark.parametrize("grund", [None, "", "   ", 5, ["x"]])
def test_start_grenze_ohne_grund_laut(tmp_path, grund):
    """Beispiel 8 (Z2: Abweichung nur mit Begruendung). Faengt: eine Grenze ohne nichtleeren Text im
    Begleitfeld start_grenze_grund wird angenommen."""
    pfad = tmp_path / "rechner.json"
    aend = {"start_grenze_prozent": 90}
    if grund is not None:
        aend["start_grenze_grund"] = grund
    pfad.write_text(_fall(**aend), encoding="utf-8")
    with pytest.raises(ValueError, match=r"a\.start_grenze_grund"):
        runner_namen.lade_rechner(pfad)


def test_start_grenze_gueltig_und_ohne_feld_braucht_keinen_grund(tmp_path):
    """Beispiel 8, Gegenprobe. Faengt: der Grund wird auch ohne Grenze verlangt, oder eine gueltige
    Grenze (int, float, genau 100) wird abgelehnt."""
    for wert in (90, 90.5, 100):
        pfad = tmp_path / f"r{wert}.json"
        pfad.write_text(_fall(start_grenze_prozent=wert, start_grenze_grund=_GRUND), encoding="utf-8")
        assert runner_namen.lade_rechner(pfad)["a"]["start_grenze_prozent"] == wert
    pfad = tmp_path / "ohne.json"
    pfad.write_text(_fall(), encoding="utf-8")
    assert "start_grenze_prozent" not in runner_namen.lade_rechner(pfad)["a"]


def test_echte_datei_hans_mini_90_mit_grund_andere_ohne():
    """Beispiel 1/2 an der echten Datei. Faengt: hans-mini ohne 90 oder ohne Grund; ein anderer
    Rechner mit eigener Grenze (Z1: alle anderen bleiben bei 80)."""
    rechner = runner_namen.lade_rechner(DATEI)
    assert rechner["hans-mini"]["start_grenze_prozent"] == 90
    assert rechner["hans-mini"]["start_grenze_grund"].strip()
    for name, eintrag in rechner.items():
        if name != "hans-mini":
            assert "start_grenze_prozent" not in eintrag


# --- RV-6-W2 E5 (#4648): optionales Feld runner_org ---

@pytest.mark.parametrize("aend, gueltig", [
    ({}, True),
    ({"runner_org": ["ks-mini-org-1"]}, True),
    ({"runner_org": None}, False),
    ({"runner_org": 5}, False),
    ({"runner_org": "ks-x"}, False),
    ({"runner_org": ["ks-x", ""]}, False),
    ({"runner_org": ["ks-x", "   "]}, False),
    ({"runner_org": ["ks-x", 5]}, False),
])
def test_runner_org_form(tmp_path, aend, gueltig):
    """Festlegung 5. Faengt: eine kaputte Form von runner_org wird still angenommen oder das fehlende Feld
    verlangt; _VOLL traegt das Feld nicht. Faengt nicht: ob die Namen am echten Rechner stimmen."""
    assert "runner_org" not in _VOLL
    pfad = tmp_path / "rechner.json"
    pfad.write_text(_fall(**aend), encoding="utf-8")
    if gueltig:
        assert runner_namen.lade_rechner(pfad)["a"].get("runner_org") == aend.get("runner_org")
    else:
        with pytest.raises(ValueError, match=r"a\.runner_org"):
            runner_namen.lade_rechner(pfad)


def test_prometheus_regex_gleich_quelle():
    """Festlegung 3 (E5b, #4648). Faengt: der Runner-Regex in ks_gruppen.rules.yml und
    runner_namen.erfassung_regex() laufen auseinander (etwa nach einem Namenswechsel in
    config/rechner.json). Faengt nicht: ob Prometheus die geaenderte Regel geladen hat."""
    regeln = yaml.safe_load(
        (ROOT / "tools" / "monitoring" / "prometheus" / "ks_gruppen.rules.yml").read_text(encoding="utf-8"))
    gruppe = next(g for g in regeln["groups"] if g["name"] == "ks_testbaum")
    regel = next(r for r in gruppe["rules"] if r["record"] == "ks:testbaum_cpu_kerne")
    treffer = re.search(r'runner=~"([^"]+)"', regel["expr"])
    assert treffer is not None
    assert treffer.group(1) == runner_namen.erfassung_regex()
