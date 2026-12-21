"""Golden-Test — W-NEU-ADAPTER-REASON-1 (Adapter reicht den Fehlergrund durch).

Friert ein, was Welle 1 der Eskalations-Dynamik liefert: `cli_adapter.cmd_run`
gibt in der Envelope-`meta` jetzt ZWEI reine Lauf-Fakten mit, damit der Aufrufer
(gegencheck.py / Set-r-2-Wechsel-Politik) 'Modell am Limit / Provider-Fehler' von
'kurzer Wackler' unterscheiden kann, statt dasselbe tote Modell zu retryen:

  * meta.run_status  — 'ok' | 'empty' | 'run_error' (quelle-nah aus returncode+Leere)
  * meta.stderr_tail — begrenzter Fehler-Kanal-Auszug (der WARUM-Text)

Hart abgesichert werden dabei drei Dinge, die sonst still kippen koennten:
  (A) der Fehlergrund reist WIRKLICH mit (Kimi-Fall: Provider-Serverfehler);
  (B) stderr verschmutzt NICHT den Verdikt-Kanal raw_output (alte Design-Sorge);
  (C) seit E1b-B ist der Geheimnis-Riegel abgebaut — Secret-artiger Text im
      Fehler-Kanal wird nicht mehr geblockt, stderr_tail traegt ihn (kein Exit 3).
"""
import json
import os
import sys
import types

import pytest

_SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import cli_adapter as ca  # noqa: E402


def test_pi_named_fail_closed_reasons():
    assert ca._GRUND_STRUKTURIERTER_FEHLER["pi"] == "pi_assistant_error"
    assert ca._GRUND_UNAUSWERTBAR["pi"] == "pi_unbekanntes_ereignis"


@pytest.fixture(autouse=True)
def _heim_ohne_opencode_einstellung(tmp_path_factory, monkeypatch):
    """W-LADELAST-1: opencode-Laeufe lesen die globale opencode-Einstellung —
    hier zeigt das Heim auf einen leeren Ordner, nie auf die echte Datei."""
    heim = tmp_path_factory.mktemp("heim_ohne_opencode")
    monkeypatch.setattr(ca, "_opencode_global_dir",
                        lambda: heim / ".config" / "opencode", raising=False)


def _args(prompt_file, cli="opencode", model="opencode-go/glm-5.3-flash",
          effort=None, timeout=60):
    return types.SimpleNamespace(cli=cli, model=model, prompt_file=str(prompt_file),
                                 effort=effort, timeout=timeout)


def _run(monkeypatch, capsys, tmp_path, spawn_ret, prompt="hallo", stderr_erwartet=None):
    """cmd_run mit gemocktem _spawn + Binary laufen lassen; Envelope zurueckgeben.

    spawn_ret = (stdout, stderr, returncode). Gibt (exit_code, envelope_or_None)."""
    pf = tmp_path / "prompt.txt"
    pf.write_text(prompt, encoding="utf-8")
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-bin")
    monkeypatch.setattr(ca, "_spawn", lambda argv, text, timeout, **kw: spawn_ret)
    exit_code = ca.cmd_run(_args(pf))
    ausgabe = capsys.readouterr()
    if stderr_erwartet is not None:
        assert stderr_erwartet in ausgabe.err
    out = ausgabe.out.strip()
    env = json.loads(out) if out else None
    return exit_code, env


# --- (A) der Fehlergrund reist mit ----------------------------------------

def test_run_status_ok(monkeypatch, capsys, tmp_path):
    code, env = _run(monkeypatch, capsys, tmp_path, ("PONG\n", "", 0))
    assert code == ca.EX_OK
    assert env["meta"]["run_status"] == "ok"
    assert env["meta"]["returncode"] == 0
    assert env["meta"]["stderr_tail"] == ""
    assert env["raw_output"] == "PONG\n"


def test_run_status_empty_leerer_lauf(monkeypatch, capsys, tmp_path):
    # OpenCode-Leerlauf: rc=0, aber nichts geliefert. Muss 'empty' sein, nicht 'ok'.
    code, env = _run(monkeypatch, capsys, tmp_path, ("", "nur diagnose auf stderr", 0),
                     stderr_erwartet="AUSFALL: leere Modell-Antwort (run_status=empty) - kein Erfolg")
    assert code == ca.EX_RUN_ERROR
    assert env["meta"]["run_status"] == "empty"
    assert env["meta"]["stderr_tail"] == "nur diagnose auf stderr"


def test_run_status_run_error_traegt_grund(monkeypatch, capsys, tmp_path):
    # Kimi-Fall: Provider-Serverfehler. Frueher sah der Aufrufer nur ''+rc=1 OHNE
    # Warum. Jetzt muss der Grund im stderr_tail ankommen.
    reason = 'Error: {"name":"UnknownError","data":{"ref":"err_0a8ce813"}}'
    code, env = _run(monkeypatch, capsys, tmp_path, ("", reason, 1),
                     stderr_erwartet="AUSFALL: Lauf-Fehler (run_status=run_error, returncode=1)")
    assert code == ca.EX_RUN_ERROR
    assert env["meta"]["run_status"] == "run_error"
    assert env["meta"]["returncode"] == 1
    assert "UnknownError" in env["meta"]["stderr_tail"], "Fehlergrund ging verloren"


def test_run_error_mit_teilantwort_bleibt_exit_0(monkeypatch, capsys, tmp_path):
    pf = tmp_path / "prompt.txt"
    pf.write_text("hallo", encoding="utf-8")
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-bin")
    monkeypatch.setattr(ca, "_spawn", lambda *a, **kw: ("Teil-Antwort", "Fehler", 1))
    assert ca.cmd_run(_args(pf)) == ca.EX_OK
    ausgabe = capsys.readouterr()
    env = json.loads(ausgabe.out)
    assert env["meta"]["run_status"] == "run_error"
    assert env["meta"]["returncode"] == 1
    assert env["raw_output"] == "Teil-Antwort"
    assert env["meta"]["stderr_tail"] == "Fehler"
    assert "AUSFALL:" not in ausgabe.err


# --- (B) stderr verschmutzt den Verdikt-Kanal NICHT ------------------------

def test_stderr_bleibt_aus_raw_output(monkeypatch, capsys, tmp_path):
    marker = "STDERR-MARKER-DARF-NICHT-IN-RAW"
    code, env = _run(monkeypatch, capsys, tmp_path, ("echte antwort", marker, 0))
    assert env["raw_output"] == "echte antwort"
    assert marker not in env["raw_output"], "stderr leckte in den Verdikt-Kanal"
    assert marker in env["meta"]["stderr_tail"]


def test_stderr_tail_gedeckelt(monkeypatch, capsys, tmp_path):
    long_err = "x" * (ca.STDERR_TAIL_MAX + 500) + "ENDE"
    code, env = _run(monkeypatch, capsys, tmp_path, ("", long_err, 1))
    tail = env["meta"]["stderr_tail"]
    assert len(tail) == ca.STDERR_TAIL_MAX, "stderr_tail nicht auf Max gedeckelt"
    assert tail.endswith("ENDE"), "es muss das ENDE (Tail) sein, nicht der Anfang"


# --- (C) kein Geheimnis-Riegel mehr (E1b-B); Testname historisch -----------

def test_secret_im_stderr_blockt_und_gibt_keine_envelope(monkeypatch, capsys, tmp_path):
    # AKIA-Attrappe zur Laufzeit zusammensetzen (kein statischer Datei-Treffer).
    fake_key = "AKIA" + "IOSFODNN7" + "EXAMPLE"
    code, env = _run(monkeypatch, capsys, tmp_path, ("", "leak: " + fake_key, 1))
    # E1b-B: Ausgabe-Riegel abgebaut — kein Exit 3, Envelope kommt zurueck.
    assert code != ca.EX_SECRET
    assert env is not None and fake_key in env["meta"]["stderr_tail"]
