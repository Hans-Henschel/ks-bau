"""Env-Test #2171 (Abnahme-Kriterium A10): Kind-Umgebung bei `--ohne-werkzeuge`.

Eine kleine eigene Attrappe (in tmp_path) protokolliert die Umgebung des
Kindes und reicht danach an `tests/fake_claude_stream.py` weiter (ohne diese
Datei zu aendern). Test-Naht `KS_FAKE_CLI`; kein echter Modell-Lauf.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Adapter wird schwarzkastig als Subprozess mit "
    "Attrappe getestet, weil die Beispiele das Verhalten ueber "
    "Prozessgrenzen pruefen (Start, stdin-Strom, Beenden des Kindprozesses).",
    zustaendig="ticket-2171 / SYS-WORKER-01")

_REPO = Path(__file__).resolve().parent.parent
_ADAPTER = _REPO / "scripts" / "cli_adapter.py"
_FAKE = Path(__file__).resolve().parent / "fake_claude_stream.py"
_NAME = "ENABLE_CLAUDEAI_MCP_SERVERS"

_WRAPPER = '''\
import json, os, runpy, sys
args = sys.argv[1:]
datei = args[args.index("--env-datei") + 1]
with open(datei, "a", encoding="utf-8") as fh:
    fh.write(json.dumps({"wert": os.environ.get(%(name)r)}) + chr(10))
sys.argv = [%(fake)r] + args
runpy.run_path(%(fake)r, run_name="__main__")
'''


def _lauf(tmp_path, extra_args, aufrufer_wert=None):
    """Startet den Adapter mit der Wrapper-Attrappe; gibt die Env-Werte zurueck,
    die das Kind gesehen hat (Liste, je Start ein Eintrag)."""
    wrapper = tmp_path / "wrapper_attrappe.py"
    wrapper.write_text(_WRAPPER % {"name": _NAME, "fake": str(_FAKE)},
                       encoding="utf-8")
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("ENV-FRAGE", encoding="utf-8")
    env_datei = tmp_path / "kind_env.jsonl"
    env = dict(os.environ)
    env["KS_FAKE_CLI"] = str(wrapper)
    env["KS_FAKE_CLI_ARGS"] = "--modus leer --env-datei %s" % (
        str(env_datei).replace("\\", "/"))
    env.pop(_NAME, None)
    if aufrufer_wert is not None:
        env[_NAME] = aufrufer_wert
    cmd = [sys.executable, str(_ADAPTER), "run", "--cli", "claude",
           "--model", "attrappe-modell", "--prompt-file", str(prompt),
           "--lauf-rolle", "worker"] + list(extra_args)
    subprocess.run(cmd, capture_output=True, text=True, env=env,
                   cwd=str(_REPO), timeout=120, encoding="utf-8",
                   errors="replace")
    if not env_datei.exists():
        return []
    return [json.loads(z)["wert"]
            for z in env_datei.read_text(encoding="utf-8").splitlines()
            if z.strip()]


def test_a10_kind_sieht_mcp_dienste_aus_mit_schalter(tmp_path):
    werte = _lauf(tmp_path, ["--ohne-werkzeuge"])
    assert werte == ["false"]


def test_a10_schalter_ueberschreibt_aufrufer_wert(tmp_path):
    werte = _lauf(tmp_path, ["--ohne-werkzeuge"], aufrufer_wert="true")
    assert werte == ["false"]


def test_a10_ohne_schalter_kein_false_gesetzt(tmp_path):
    werte = _lauf(tmp_path, [])
    assert len(werte) == 1
    assert werte[0] != "false"


def test_a10_ohne_schalter_aufrufer_wert_unveraendert(tmp_path):
    # Wird der Wert durchgereicht, bleibt er unveraendert; wird er von der
    # Env-Allowlist verworfen, sieht das Kind nichts. In keinem Fall "false".
    werte = _lauf(tmp_path, [], aufrufer_wert="true")
    assert len(werte) == 1
    assert werte[0] in (None, "true")
