#!/usr/bin/env python3
"""Beispiel-Tests (WFB-BEISPIELE-01) zur Welle `W-KONT-ADAPTER-1`.

Jeder Test traegt einen der fuenf Saetze „Beispiele zur Abnahme" der Karte
`W-KONT-ADAPTER-1` (Bauplan SYS-KONTINGENT-ROBUST-01, EBENE A, Liste 1-5)
woertlich im Docstring.

Die Beispiele 1 und 4 werden hier auf ADAPTER-Ebene geprobt (Umschlag `ok`,
Exit 0): der echte Weg ueber `build.py` bzw. `gegencheck.py` wird getrennt mit
echten Laeufen geprobt (Karte (i), Entscheidung 5). Die Beispiele 2, 3 und 5
proben den Adapter-Ausgang direkt.

Die Eingaben werden im Test selbst erzeugt; der Mitschnitt
`plan/_runtime/W-KONT-ADAPTER-PLAN-1_probe3_stream.jsonl` liegt in einem
ignorierten Laufzeit-Ordner und wird NICHT als Eingabe benutzt.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import cli_adapter as ca  # noqa: E402


def _run_claude(jsonl_text, rc=0):
    """Echten cli_adapter-Subprozess mit `--cli claude` fahren; der Fake
    (KS_FAKE_CLI-Naht) schreibt `jsonl_text` byte-getreu auf stdout und endet
    mit `rc`. Kein Popen-Mock -> echter cmd_run-/`_spawn`-Weg."""
    fake = tempfile.NamedTemporaryFile("w", suffix="_fake_claude.py", delete=False,
                                       encoding="utf-8")
    fake.write("import sys\n"
               "sys.stdout.reconfigure(encoding='utf-8')\n"
               "sys.stdout.write(%r)\n"
               "sys.exit(%d)\n" % (jsonl_text, rc))
    fake.close()
    p = tempfile.NamedTemporaryFile("w", suffix="_prompt.txt", delete=False,
                                    encoding="utf-8")
    p.write("Hauptstadt?\n")
    p.close()
    env = dict(os.environ)
    env["KS_FAKE_CLI"] = fake.name
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        return subprocess.run(
            [sys.executable, str(_REPO / "scripts" / "cli_adapter.py"), "run",
             "--cli", "claude", "--model", "sonnet", "--prompt-file", p.name],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=env, timeout=60)
    finally:
        os.unlink(fake.name)
        os.unlink(p.name)


def _envelope(cp):
    return json.loads(cp.stdout.strip().splitlines()[-1])


_ASSISTANT = ('{"type":"assistant","message":{"content":[{"type":"text",'
              '"text":"fertig"}]},"session_id":"s1"}\n')
_RESULT_OK = ('{"type":"result","subtype":"success","is_error":false,'
              '"result":"fertig","session_id":"s1"}\n')


def _grosse_user_zeile():
    """Eine gueltige claude-`user`-Zeile ueber 131.072 Bytes (der gemessene
    P3-Fall: das Bearbeiten-Werkzeug schickt den ganzen Datei-Inhalt mit)."""
    return ('{"type":"user","message":{"role":"user","content":[{"type":'
            '"tool_result","content":"%s"}]},"session_id":"s1"}\n'
            % ("A" * 140000))


def test_beispiel1_grosse_datei_bau_lauf_endet_ok():
    """Gegeben ein Bau-Auftrag, der in einer Datei über 131.072 Bytes ein Wort
    ersetzt, wenn Claude mit „fertig, kein Fehler" und Rückgabewert 0 endet,
    dann liest `build.py` die Quittung wie bei jedem sauberen Lauf, statt
    „Adapter-Lauf fehlgeschlagen" zu melden. (gilt für die Wege (i) und (ii) aus
    Entscheidung 1; unter (ii) nur, solange die Rückmeldung des
    Bearbeiten-Werkzeugs an ihrem Anfang als solche erkennbar ist — so gemessen;
    sonst bleibt der Lauf ein Fehler wie heute. F3-Zusatz.)

    Hier auf ADAPTER-Ebene geprobt (Umschlag `ok`, Exit 0): der echte Weg ueber
    `build.py` wird getrennt mit echten Laeufen geprobt."""
    cp = _run_claude(_ASSISTANT + _grosse_user_zeile() + _RESULT_OK)
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-400:])
    env = _envelope(cp)
    assert env["meta"]["run_status"] == "ok"
    assert env["meta"]["abbruch_grund"] is None
    assert env["raw_output"] == "fertig"


def test_beispiel2_fehlermeldung_nennt_art_laenge_anfang():
    """Gegeben ein Lauf, in dem das Aufruf-Werkzeug eine Zeile nicht auswerten
    kann, wenn es den Lauf als Fehler beendet, dann nennt die Fehlermeldung die
    Fall-Art, die Länge in Bytes und den Anfang der Zeile, statt leer zu
    bleiben."""
    cp = _run_claude("nicht mal json\n")
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-400:])
    beleg = _envelope(cp)["meta"]["abbruch_beleg"]
    assert "art=json_unlesbar" in beleg, beleg
    assert "bytes=%d" % len(b"nicht mal json") in beleg, beleg
    assert "anfang=nicht mal json" in beleg, beleg


def test_beispiel3_ueberlange_zeile_ohne_sauberes_ende_bleibt_fehler():
    """Gegeben eine überlange Zeile, wenn danach kein Schluss-Ereignis kommt
    oder das Schluss-Ereignis einen Fehler meldet, dann bleibt der Lauf ein
    Fehler."""
    cp = _run_claude(_ASSISTANT + _grosse_user_zeile())   # kein Schluss-Ereignis
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-400:])
    assert _envelope(cp)["meta"]["run_status"] == "run_error"


def test_beispiel4_pruef_lauf_mit_derselben_zeile_zaehlt():
    """Gegeben ein Prüf-Lauf mit derselben überlangen Zeile und sauberem Ende,
    wenn der Prüfer ein Urteil schreibt, dann zählt dieses Urteil, statt dass
    der Prüfer als ausgefallen gilt.

    Hier auf ADAPTER-Ebene geprobt (Umschlag `ok`, Exit 0): der echte Weg ueber
    `gegencheck.py` wird getrennt mit echten Laeufen geprobt."""
    cp = _run_claude(_ASSISTANT + _grosse_user_zeile() + _RESULT_OK)
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-400:])
    env = _envelope(cp)
    assert env["meta"]["run_status"] == "ok"
    assert env["raw_output"] == "fertig"


def test_beispiel5_unlesbares_json_bleibt_fehler():
    """Gegeben eine Zeile, die gar kein lesbares JSON ist, wenn der Lauf sonst
    sauber endet, dann bleibt der Lauf ein Fehler wie heute."""
    cp = _run_claude(_ASSISTANT + "gar kein json\n" + _RESULT_OK)
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-400:])
    meta = _envelope(cp)["meta"]
    assert meta["run_status"] == "run_error"
    assert "art=json_unlesbar" in meta["abbruch_beleg"]
