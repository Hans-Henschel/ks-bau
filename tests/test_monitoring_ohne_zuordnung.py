"""GL-4a: Regeln und Dashboard "Anteil ohne Zuordnung" (Prometheus/Grafana)."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="promtool test rules ist die einzige Weise, die Prometheus-Auswertung der Regeln (PromQL-Semantik) echt zu pruefen",
    zustaendig="SYS-PCLAST-01 #2682",
)

WURZEL = Path(__file__).resolve().parents[1]
if str(WURZEL / "scripts") not in sys.path:
    sys.path.insert(0, str(WURZEL / "scripts"))

from start_hilfe import verborgen_kwargs

PROM = WURZEL / "tools" / "monitoring" / "prometheus"
REGELN = PROM / "ks_gruppen.rules.yml"
REGEL_TEST = PROM / "ks_ohne_zuordnung.test.yml"
DASHBOARD = WURZEL / "tools" / "monitoring" / "grafana" / "dashboards" / "ks_last_und_tor.json"
PROMTOOL_KANDIDATEN = (Path("C:/Program Files/Prometheus/promtool.exe"),
                       Path("C:/prometheus/promtool.exe"))
PROMTOOL = next((pfad for pfad in PROMTOOL_KANDIDATEN if pfad.exists()), PROMTOOL_KANDIDATEN[0])

NAMEN = [
    "ks:cpu_gesamt_kerne",
    "ks:cpu_prozesse_kerne",
    "ks:cpu_ohne_zuordnung_kerne",
    "ks:cpu_ohne_zuordnung_prozentpunkte",
    "ks:cpu_ohne_zuordnung_anteil_prozent",
]


@pytest.mark.skipif(not PROMTOOL.exists(), reason=("bewusst: promtool fehlt (C:\\Program Files\\Prometheus\\promtool.exe und C:\\prometheus\\promtool.exe) — der Regel-Test läuft nur auf "
            "Hans' PC mit dem lokalen Prometheus-Stack"))
def test_promtool_regel_test_und_check():
    for args in (["check", "rules", str(REGELN)], ["test", "rules", str(REGEL_TEST)]):
        r = subprocess.run([str(PROMTOOL), *args], check=False,
                           capture_output=True, text=True, timeout=120, **verborgen_kwargs())
        assert r.returncode == 0, r.stdout + r.stderr


def test_regel_namen_in_yaml():
    text = REGELN.read_text(encoding="utf-8")
    assert "- name: ks_ohne_zuordnung" in text
    for n in NAMEN:
        assert f"- record: {n}\n" in text, n


def test_dashboard_nutzt_regeln_und_ids_eindeutig():
    d = json.loads(DASHBOARD.read_text(encoding="utf-8"))
    ids = [p["id"] for p in d["panels"]]
    assert len(ids) == len(set(ids))
    ausdruecke = " ".join(t["expr"] for p in d["panels"] for t in p.get("targets", []))
    for n in ("ks:cpu_prozesse_kerne", "ks:cpu_ohne_zuordnung_prozentpunkte",
              "ks:cpu_ohne_zuordnung_anteil_prozent", "ks:gruppe_cpu_kerne"):
        assert n in ausdruecke, n


def test_dashboard_gridpos_ohne_ueberlappung():
    d = json.loads(DASHBOARD.read_text(encoding="utf-8"))
    kacheln = [p["gridPos"] for p in d["panels"] if p["id"] >= 47]
    for i, a in enumerate(kacheln):
        for b in kacheln[i + 1:]:
            ueber = (a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"]
                     and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"])
            assert not ueber, (a, b)
