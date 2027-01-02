"""GL-23 E2a: Regeln der Gruppe ks_set_phase (Phase je Set) -- promtool check/test."""
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="promtool test rules ist die einzige Weise, die Prometheus-Auswertung der Regeln (PromQL-Semantik) echt zu pruefen",
    zustaendig="SYS-PCLAST-01 GL-23",
)

WURZEL = Path(__file__).resolve().parents[1]
if str(WURZEL / "scripts") not in sys.path:
    sys.path.insert(0, str(WURZEL / "scripts"))

from start_hilfe import verborgen_kwargs

PROM = WURZEL / "tools" / "monitoring" / "prometheus"
REGELN = PROM / "ks_gruppen.rules.yml"
REGEL_TEST = PROM / "ks_set_phase.test.yml"
PROMTOOL_KANDIDATEN = (Path("C:/Program Files/Prometheus/promtool.exe"),
                       Path("C:/prometheus/promtool.exe"))
PROMTOOL = next((pfad for pfad in PROMTOOL_KANDIDATEN if pfad.exists()), PROMTOOL_KANDIDATEN[0])

pytestmark_skip = pytest.mark.skipif(
    not PROMTOOL.exists(),
    reason=("bewusst: promtool fehlt (C:\\Program Files\\Prometheus\\promtool.exe und C:\\prometheus\\promtool.exe) — der Regel-Test läuft nur auf "
            "Hans' PC mit dem lokalen Prometheus-Stack"))


def _promtool(*args):
    return subprocess.run([str(PROMTOOL), *args], check=False, capture_output=True, text=True,
                          timeout=120, **verborgen_kwargs())


@pytestmark_skip
def test_promtool_check_und_regel_test():
    for args in (["check", "rules", str(REGELN)], ["test", "rules", str(REGEL_TEST)]):
        r = _promtool(*args)
        assert r.returncode == 0, r.stdout + r.stderr


@pytestmark_skip
def test_siebzig_kuenstliche_sets_siebzig_proben(tmp_path):
    """Belegt nur Regel-Rechnung und Kardinalitaet (70 Sets -> 70 Proben), nicht die Lesbarkeit der Spuren."""
    serien = []
    erwartet_code = []
    erwartet_jetzt = []
    for i in range(70):
        s = f"ticket-{1000 + i}"
        serien.append(f"      - {{series: 'ks_ram_bytes{{set=\"{s}\",art=\"build\"}}', values: '100x40'}}")
        serien.append(f"      - {{series: 'ks_ram_zuletzt_sekunden{{set=\"{s}\",art=\"build\"}}', values: '0+15x40'}}")
        erwartet_code.append(f"          - {{labels: 'ks:set_phase_code{{set=\"{s}\"}}', value: 4}}")
        erwartet_jetzt.append(f"          - {{labels: 'ks:set_phase_jetzt{{set=\"{s}\"}}', value: 4}}")
    text = "\n".join([
        f"rule_files: ['{REGELN.as_posix()}']",
        "evaluation_interval: 15s",
        "tests:",
        "  - interval: 15s",
        "    input_series:", *serien,
        "    promql_expr_test:",
        "      - expr: ks:set_phase_code", "        eval_time: 5m", "        exp_samples:", *erwartet_code,
        "      - expr: count(ks:set_phase_jetzt)", "        eval_time: 5m", "        exp_samples:",
        "          - {labels: '{}', value: 70}",
        "      - expr: ks:set_phase_jetzt", "        eval_time: 5m", "        exp_samples:", *erwartet_jetzt,
    ]) + "\n"
    datei = tmp_path / "siebzig.test.yml"
    datei.write_text(text, encoding="utf-8")
    r = _promtool("test", "rules", str(datei))
    assert r.returncode == 0, r.stdout + r.stderr
