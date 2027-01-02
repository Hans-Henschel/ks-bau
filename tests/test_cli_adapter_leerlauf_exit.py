"""#5111: Exit-only-Aufrufer erkennen antwortlose Laeufe als Fehler.

V1-Abweichung: vier Prozessfaelle sind die vorgegebenen Abnahmebeispiele;
Exit und stdout/stderr werden ueber die echte Adapter-Prozessgrenze geprueft.
Nur das Fremd-CLI ist eine Attrappe; kein Modell-/Kontozugriff.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts"))
from start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="faehrt den echten cli_adapter.py-run-Prozess, weil der Exit-Code des Adapter-Prozesses selbst geprueft wird",
    zustaendig="ticket-5111",
)


def _lauf(tmp_path, antwort, kind_exit):
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Antworte PONG", encoding="utf-8")
    rolle = tmp_path / ".opencode/agent/ks-maschine.md"
    rolle.parent.mkdir(parents=True)
    rolle.write_text("---\nmode: primary\n---\nTestrolle", encoding="utf-8")
    fake = tmp_path / "fake.py"
    strom = json.dumps({"type": "text", "part": {"text": antwort}}) if antwort else ""
    # Only the successful reply needs a native completion. The partial/error
    # replay deliberately remains incomplete to preserve its exit-only check.
    if antwort and kind_exit == 0:
        strom += '\n{"type":"step_finish","part":{"reason":"stop"}}\n'
    fake.write_text("import sys\nsys.stdin.read()\nsys.stdout.write(%r)\nsys.exit(%d)\n"
                    % (strom, kind_exit), encoding="utf-8")
    env = dict(os.environ, KS_FAKE_CLI=str(fake), KS_FAKE_CLI_ARGS="",
               KS_SPUREN_AN="false", HOME=str(tmp_path), USERPROFILE=str(tmp_path),
               XDG_CONFIG_HOME=str(tmp_path / "config"))
    # 120 s wie im benachbarten Prozess-Helfer: ein Haenger wird rot,
    # kein Laufzeit-Limit fuer produktive Modell-Laeufe.
    proc = subprocess.run(
        [sys.executable, str(_REPO / "scripts/cli_adapter.py"), "run",
         "--cli", "opencode", "--model", "attrappe-modell", "--prompt-file", str(prompt),
         "--workspace-root", str(tmp_path), "--lauf-rolle", "worker"],
        cwd=_REPO, env=env, stdin=subprocess.DEVNULL, capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=120,
        **verborgen_kwargs())
    return proc, json.loads(proc.stdout)


def test_leer_kind_exit_0_gibt_exit_1(tmp_path):
    proc, huelle = _lauf(tmp_path, "", 0)
    assert proc.returncode == 1, proc.stderr
    assert huelle["meta"]["run_status"] == "empty"
    assert huelle["meta"]["returncode"] == 0
    assert huelle["raw_output"] == ""
    assert "AUSFALL: leere Modell-Antwort (run_status=empty) - kein Erfolg" in proc.stderr


def test_leer_kind_exit_7_gibt_exit_1(tmp_path):
    proc, huelle = _lauf(tmp_path, "", 7)
    assert proc.returncode == 1, proc.stderr
    assert huelle["meta"]["run_status"] == "run_error"
    assert huelle["meta"]["returncode"] == 7
    assert huelle["raw_output"] == ""
    assert "AUSFALL: Lauf-Fehler (run_status=run_error, returncode=7)" in proc.stderr


def test_teilantwort_kind_exit_7_bleibt_exit_0(tmp_path):
    proc, huelle = _lauf(tmp_path, "Teil-Antwort", 7)
    assert proc.returncode == 0, proc.stderr
    assert huelle["meta"]["run_status"] == "run_error"
    assert huelle["meta"]["returncode"] == 7
    assert huelle["raw_output"] == "Teil-Antwort"
    assert "AUSFALL:" not in proc.stderr


def test_pong_bleibt_exit_0(tmp_path):
    proc, huelle = _lauf(tmp_path, "PONG", 0)
    assert proc.returncode == 0, proc.stderr
    assert huelle["meta"]["run_status"] == "ok"
    assert huelle["meta"]["returncode"] == 0
    assert huelle["raw_output"] == "PONG"
    assert "AUSFALL:" not in proc.stderr
