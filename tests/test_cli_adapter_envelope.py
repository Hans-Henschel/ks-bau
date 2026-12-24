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
import gegencheck  # noqa: E402


def test_pi_named_fail_closed_reasons():
    assert ca._GRUND_STRUKTURIERTER_FEHLER["pi"] == "pi_assistant_error"
    assert ca._GRUND_UNAUSWERTBAR["pi"] == "pi_unbekanntes_ereignis"


@pytest.fixture(autouse=True)
def _heim_ohne_opencode_einstellung(tmp_path_factory, monkeypatch):
    """W-LADELAST-1: opencode-Laeufe lesen die globale opencode-Einstellung —
    hier zeigt das Heim auf einen leeren Ordner, nie auf die echte Datei."""
    # E7-30: die Messprobe startet neutral; Adapter-Vertraege brauchen den Code-Baum.
    monkeypatch.chdir(os.path.dirname(_SCRIPTS))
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


def test_stderr_tail_ohne_bruchstueck_einer_protokollzeile(monkeypatch, capsys, tmp_path):
    # #5345: der Tail schnitt mitten in eine INFO-Protokollzeile; dem Rest fehlte
    # `level=INFO`, `ausfall_rohtext` lieferte das Bruchstueck als Ursache statt
    # `abbruch_grund`.
    zeile = ('timestamp=2026-12-17T03:56:47.903Z level=INFO run=306eeeaa '
             'message="watcher started" role=server')
    stderr = "\n".join([zeile] * 40)
    code, env = _run(monkeypatch, capsys, tmp_path, ("", stderr, 1))
    tail = env["meta"]["stderr_tail"]
    assert tail.startswith("timestamp="), "Rest einer angeschnittenen INFO-Zeile steht am Tail-Anfang"
    assert gegencheck.ausfall_rohtext(
        {"stderr_tail": tail, "abbruch_grund": "still"}) == "still"


def test_stderr_tail_schnitt_zwischen_cr_und_lf_unveraendert(monkeypatch, capsys, tmp_path):
    # #5345 Runde 2: Windows-stderr traegt \r\n. Liegt der Schnitt genau zwischen
    # \r und \n, ist die Zeile davor vollstaendig und der Tail bleibt zeichengleich
    # (Nachbar test_stderr_tail_ohne_bruchstueck_einer_protokollzeile schneidet
    # mitten in die Zeile, mit \n).
    zeile = 'timestamp=2026-12-17T03:56:47.903Z level=INFO run=306ee role=server'
    assert len(zeile) == 67, "67 Zeichen: 69er-Schritt trifft STDERR_TAIL_MAX glatt"
    stderr = "\r\n".join([zeile] * 40)
    start = len(stderr) - ca.STDERR_TAIL_MAX
    assert stderr[start - 1] == "\r" and stderr[start] == "\n", (
        "Vorbedingung: Schnitt nicht zwischen CR und LF")
    code, env = _run(monkeypatch, capsys, tmp_path, ("", stderr, 1))
    tail = env["meta"]["stderr_tail"]
    assert tail == stderr[-ca.STDERR_TAIL_MAX:], "ganze CRLF-Protokollzeile am Schnitt entfallen"


@pytest.mark.parametrize("trenner", ["\n", "\r\n"])
def test_stderr_tail_schnitt_vor_zeilentrenner_unveraendert(
        monkeypatch, capsys, tmp_path, trenner):
    # #5345 R2-Nachbesserung (Einwand Klasse Rand): beginnt der Auszug unmittelbar
    # VOR dem Zeilentrenner einer vollstaendigen INFO-Zeile, ist kein
    # Zeileninhalt angeschnitten und der Zeilentrenner darf nicht entfallen.
    # Nachbar test_stderr_tail_schnitt_zwischen_cr_und_lf_unveraendert schneidet
    # IM Trenner; hier liegt der Schnitt davor.
    zeile = 'level=INFO message="done"'
    stderr = zeile + trenner + "E" * (ca.STDERR_TAIL_MAX - len(trenner))
    start = len(stderr) - ca.STDERR_TAIL_MAX
    assert start == len(zeile), "Vorbedingung: Zeile davor ist vollstaendig"
    assert stderr[start:start + len(trenner)] == trenner, (
        "Vorbedingung: Auszug beginnt unmittelbar vor dem Zeilentrenner")
    code, env = _run(monkeypatch, capsys, tmp_path, ("", stderr, 1))
    tail = env["meta"]["stderr_tail"]
    assert tail == stderr[-ca.STDERR_TAIL_MAX:], (
        "Zeilentrenner vor vollstaendiger Protokollzeile entfallen")


def test_stderr_tail_behaelt_bruchstueck_einer_fehlerzeile(monkeypatch, capsys, tmp_path):
    # #5345 Absicherung: eine angeschnittene FEHLERZEILE ist keine Protokollzeile
    # und bleibt zeichengleich stehen; nur der reine Protokoll-Rest darf wegfallen.
    info = ('timestamp=2026-12-17T03:56:47.903Z level=INFO run=306eeeaa '
            'message="watcher started" role=server')
    fehler = ('timestamp=2026-12-17T03:56:48.001Z level=ERROR run=306eeeaa '
              'message="' + "z" * 2000 + '" error=boom-marker')
    stderr = "\n".join([info] * 30 + [fehler])
    cut = len(stderr) - ca.STDERR_TAIL_MAX
    assert stderr[cut - 1] != "\n" and stderr.find("\n", cut) == -1
    code, env = _run(monkeypatch, capsys, tmp_path, ("", stderr, 1))
    tail = env["meta"]["stderr_tail"]
    assert tail == stderr[-ca.STDERR_TAIL_MAX:]
    assert "boom-marker" in tail, "angeschnittene Fehlerzeile ging verloren"


# --- (C) kein Geheimnis-Riegel mehr (E1b-B); Testname historisch -----------

def test_secret_im_stderr_blockt_und_gibt_keine_envelope(monkeypatch, capsys, tmp_path):
    # AKIA-Attrappe zur Laufzeit zusammensetzen (kein statischer Datei-Treffer).
    fake_key = "AKIA" + "IOSFODNN7" + "EXAMPLE"
    code, env = _run(monkeypatch, capsys, tmp_path, ("", "leak: " + fake_key, 1))
    # E1b-B: Ausgabe-Riegel abgebaut — kein Exit 3, Envelope kommt zurueck.
    assert code != ca.EX_SECRET
    assert env is not None and fake_key in env["meta"]["stderr_tail"]
