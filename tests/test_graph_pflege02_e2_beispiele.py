#!/usr/bin/env python3
"""E2 (SYS-GRAPH-PFLEGE-02, Bauplan 35): der Adapter duldet jetzt auch eine
ueberlange claude-`assistant`-Zeile — Beispiel 5 in drei Faellen, mit
Gegenproben (bestehende `user`-Faelle, Rueckgabewert 0, enges Muster) und dem
Rohtext-Beleg mit der Länge 135168 aus Akte 35 (MEMO_Graph-Betriebsbefunde.md
Eintrag 35). Alle Faelle laufen ueber den ECHTEN cmd_run-`_spawn`-Weg mit
KS_FAKE_CLI, wie in tests/test_cli_adapter.py.

Lauffaehig ohne pytest:  python tests/test_graph_pflege02_e2_beispiele.py
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import cli_adapter as ca  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 5 prueft Lauf-Ende, Exit-Code, stderr-Zeile "
    "und den Verdikt-Kanal ueber echte Kindprozesse (KS_FAKE_CLI); ein Mock des "
    "Subprozesses wuerde den JSONL-Stream-Dekodierweg nicht pruefen",
    zustaendig="SYS-GRAPH-PFLEGE-02",
)


def _lauf_echt_claude_jsonl_rc(jsonl_text, rc=0):
    """Echter cli_adapter-Subprozess mit `--cli claude`; der Fake-CLI (KS_FAKE_CLI)
    schreibt das stream-json byte-getreu und endet mit `rc`→"""
    fake = tempfile.NamedTemporaryFile("w", suffix="_pflege02_e2_fake.py",
                                       delete=False, encoding="utf-8")
    fake.write("import sys\n"
               "sys.stdout.reconfigure(encoding='utf-8')\n"
               "sys.stdout.write(%r)\n"
               "sys.exit(%d)\n" % (jsonl_text, rc))
    fake.close()
    tp = tempfile.NamedTemporaryFile("w", suffix="_pflege02_e2_prompt.txt",
                                     delete=False, encoding="utf-8")
    tp.write("Hauptstadt?\n")
    tp.close()
    env = dict(os.environ)
    env["KS_FAKE_CLI"] = fake.name
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        return subprocess.run(
            [sys.executable, str(_REPO / "scripts" / "cli_adapter.py"), "run",
             "--cli", "claude", "--model", "sonnet", "--prompt-file", tp.name],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            env=env, timeout=60)
    finally:
        os.unlink(fake.name)
        os.unlink(tp.name)


def _ueberlange_assistant_zeile(text):
    """Eine gueltige claude-`assistant`-Zeile, die JSONL_RESTPUFFER_MAX reisst
    (Akte 35: `type=assistant`); ihr erstes Schluessel-Wert-Paar ist
    `"type":"assistant"`."""
    zeile = ('{"type":"assistant","message":{"content":[{"type":"text",'
             '"text":"%s"}]},"session_id":"s1"}\n' % text)
    assert len(zeile.encode("utf-8")) > ca.JSONL_RESTPUFFER_MAX
    return zeile


def _result_ok(text):
    return ('{"type":"result","subtype":"success","is_error":false,'
            '"result":"%s","session_id":"s1"}\n' % text)


def _meta(cp):
    return json.loads(cp.stdout.strip().splitlines()[-1])["meta"]


def test_beispiel_5_sauber_assistant_zeile_endet_als_erfolg():
    """Beispiel 5 (Fall 1): überlange `assistant`-Zeile mit sauberem `result`
    ohne Fehler und Rückgabewert 0 → Erfolg (Exit 0, run_status ok, kein Beleg)
    mit der lauten Meldung „überlange Zeile geduldet“."""
    cp = _lauf_echt_claude_jsonl_rc(
        _ueberlange_assistant_zeile("X" * 140000) + _result_ok("Paris"))
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-400:])
    meta = _meta(cp)
    assert meta["run_status"] == "ok", meta
    assert meta["abbruch_grund"] is None
    assert meta["abbruch_beleg"] == ""
    assert "[adapter]" in cp.stderr and "geduldet" in cp.stderr, cp.stderr
    # Die laute Meldung nennt beide geduldeten Typen (Plangemäß „user/assistant“).
    assert "user/assistant" in cp.stderr, cp.stderr[-300:]
    # Akte-35-Kennzahl: der beim Bruch gehaltene Rest misst 135168 Byte
    # (33 × 4096 LESE_CHUNK-Portionen) — der Wert aus dem Akte-Beleg.
    assert "135168 Bytes" in cp.stderr, cp.stderr[-300:]


def test_beispiel_5_rohtext_kommt_vollstaendig_aus_dem_result_ereignis():
    """Beispiel 5 (Rohtext-Beleg): die überlange geduldete Zeile (Länge 135168
    wie im Akte-Beleg, MEMO_Graph-Betriebsbefunde.md Eintrag 35) liefert den
    Rohtext trotzdem vollständig — aus dem `result`-Ereignis. Beide Ereignisse
    tragen dieselbe volle Antwort; Metadaten machen die assistant-Zeile lang."""
    antwort = "Vollstaendige Antwort: " + "X" * 100000
    muster = ('{"type":"assistant","message":{"content":[{"type":"text",'
              '"text":"' + antwort + '"}]},"session_id":"s1","padding":"%s"}\n')
    leere = muster % ""
    n_leer = len(leere.encode("utf-8"))
    text = "X" * (135168 - n_leer)
    zeile = muster % text
    assert len(zeile.encode("utf-8")) == 135168
    assert len(zeile.encode("utf-8")) > ca.JSONL_RESTPUFFER_MAX
    cp = _lauf_echt_claude_jsonl_rc(
        zeile + _result_ok(antwort))
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-400:])
    env = json.loads(cp.stdout.strip().splitlines()[-1])
    assert env["raw_output"] == antwort
    # Vollstaendig heisst vollstaendig: kein Abschneiden, kein Teiltext.
    assert len(env["raw_output"]) == len(antwort)
    assert env["meta"]["run_status"] == "ok"


def test_beispiel_5_result_ersetzt_abweichende_zwischenmeldung():
    """Beispiel 5 (Fall 1, Befund 1): eine kurze `assistant`-Zwischenmeldung ist
    KEIN Praefix der Endantwort; das saubere `result` (Rueckgabewert 0) ist die
    massgebliche Antwort und ersetzt sie vollstaendig."""
    antwort = "Endantwort: " + "Y" * 100000
    cp = _lauf_echt_claude_jsonl_rc(
        '{"type":"assistant","message":{"content":[{"type":"text",'
        '"text":"Ich pruefe das."}]},"session_id":"s1"}\n'
        + _ueberlange_assistant_zeile("X" * 140000)
        + _result_ok(antwort))
    assert cp.returncode == ca.EX_OK, cp.stderr[-400:]
    env = json.loads(cp.stdout.strip().splitlines()[-1])
    assert env["raw_output"] == antwort
    assert len(env["raw_output"]) == len(antwort)
    assert "Ich pruefe das." not in env["raw_output"]
    assert env["meta"]["run_status"] == "ok"
    assert "geduldet" in cp.stderr


@pytest.mark.parametrize("textfeld", [{}, {"result": ""}, {"result": "   "},
                                     {"result": None}])
def test_beispiel_5_result_ohne_antworttext_endet_als_zeile_zu_lang(textfeld):
    result = {"type": "result", "subtype": "success", "is_error": False,
              **textfeld}
    cp = _lauf_echt_claude_jsonl_rc(
        '{"type":"assistant","message":{"content":[{"type":"text",'
        '"text":"Zwischenmeldung"}]}}\n'
        + _ueberlange_assistant_zeile("X" * 140000)
        + json.dumps(result) + "\n")
    assert cp.returncode == ca.EX_RUN_ERROR, cp.stderr[-400:]
    meta = _meta(cp)
    assert meta["run_status"] == "run_error"
    assert meta["abbruch_grund"] == "claude_unbekanntes_ereignis"
    assert "art=zeile_zu_lang" in meta["abbruch_beleg"]
    assert "geduldet" not in cp.stderr


def test_beispiel_5_kein_result_endet_als_zeile_zu_lang():
    """Beispiel 5 (Fall 2): folgt kein sauberes `result`, endet der Lauf wie
    heute mit Fehler `zeile_zu_lang` (abbruch_grund
    `claude_unbekanntes_ereignis`)."""
    cp = _lauf_echt_claude_jsonl_rc(_ueberlange_assistant_zeile("B" * 140000))
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-400:])
    meta = _meta(cp)
    assert meta["run_status"] == "run_error"
    assert meta["abbruch_grund"] == "claude_unbekanntes_ereignis"
    beleg = meta["abbruch_beleg"]
    assert "art=zeile_zu_lang" in beleg, beleg
    assert "type=assistant" in beleg, beleg


def test_beispiel_5_result_is_error_ist_kein_sauberes_ergebnis():
    """Beispiel 5 (Fall 3): ein `result` mit `is_error:true` ist getyptes
    Fehlerereignis → run_error mit `claude_result_is_error` (Bedingung 2 gilt
    unverändert — dies ist kein sauberes Ergebnis)."""
    fehler_result = ('{"type":"result","subtype":"error","is_error":true,'
                     '"result":"kaputt","session_id":"s1"}\n')
    cp = _lauf_echt_claude_jsonl_rc(
        _ueberlange_assistant_zeile("B" * 140000) + fehler_result)
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-400:])
    meta = _meta(cp)
    assert meta["run_status"] == "run_error"
    assert meta["abbruch_grund"] == "claude_result_is_error", meta


def test_pflege02_e2_gegenprobe_rueckgabewert_ungleich_null_ist_fehler():
    """Gegenprobe Bedingung 3: überlange `assistant`-Zeile + sauberes `result`,
    aber Rückgabewert != 0 → run_error (Beleg der geduldeten Zeile
    `zeile_zu_lang`), wie bei `user`."""
    cp = _lauf_echt_claude_jsonl_rc(
        _ueberlange_assistant_zeile("B" * 140000) + _result_ok("Paris"),
        rc=1)
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-400:])
    meta = _meta(cp)
    assert meta["run_status"] == "run_error"
    assert "art=zeile_zu_lang" in meta["abbruch_beleg"]


def test_pflege02_e2_gegenprobe_user_duldung_faellt_resulttext_nicht_doppelt():
    """Gegenprobe `user` (bestehende Fälle): die überlange `user`-Zeile wird
    weiter geduldet, und der clean `result`-Text wird NICHT zusätzlich
    angehängt — nur die assistant-Duldung braucht den result-Ersatztext."""
    user_zeile = ('{"type":"user","message":{"role":"user","content":[{"type":'
                  '"tool_result","content":"%s"}]},"session_id":"s1"}\n'
                  % ("A" * 140000))
    cp = _lauf_echt_claude_jsonl_rc(
        '{"type":"assistant","message":{"content":[{"type":"text","text":'
        '"Paris"}]},"session_id":"s1"}\n'
        + user_zeile + _result_ok("Paris"))
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-400:])
    env = json.loads(cp.stdout.strip().splitlines()[-1])
    assert env["raw_output"] == "Paris", env["raw_output"][:120]
    assert "geduldet" in cp.stderr


def test_pflege02_e2_stueckweise_antwort_wird_ohne_doppelung_zusammengesetzt():
    """Komposition wie in Akte 35: Claude liefert die Antwort stückweise und die
    geduldete assistant-Zeile war ihr Ende. Der Result-Text ERSETZT dann den
    getragenen Praefix komplett — keine Doppelung des getragenen Teils, nichts
    wird erraten."""
    gross_text = "Paris" + "Y" * 100000
    cp = _lauf_echt_claude_jsonl_rc(
        '{"type":"assistant","message":{"content":[{"type":"text","text":'
        '"Paris"}]},"session_id":"s1"}\n'
        + _ueberlange_assistant_zeile("X" * 140000)
        + _result_ok(gross_text))
    assert cp.returncode == ca.EX_OK, (cp.returncode, cp.stderr[-400:])
    env = json.loads(cp.stdout.strip().splitlines()[-1])
    # Der Text kommt belegt aus dem `result` („Paris“ + der verworfene Rest):
    assert env["raw_output"] == gross_text


def test_pflege02_e2_muster_bleibt_eng_nicht_erster_schluessel():
    """Gegenprobe `assistant`: das Erkennungsmuster bleibt eng — steht
    `"type":"assistant"` NICHT an erster Stelle, greift die Duldung nicht →
    Fehler `zeile_zu_lang`."""
    zeile = ('{"message":{"content":[{"type":"text","text":"%s"}]},"type":'
             '"assistant","session_id":"s1"}\n' % ("D" * 140000))
    cp = _lauf_echt_claude_jsonl_rc(zeile + _result_ok("Paris"))
    assert cp.returncode == ca.EX_RUN_ERROR, (cp.returncode, cp.stderr[-400:])
    meta = _meta(cp)
    assert meta["abbruch_grund"] == "claude_unbekanntes_ereignis"
    assert "art=zeile_zu_lang" in meta["abbruch_beleg"]


def test_pflege02_e2_jsonl_restpuffer_max_deckel_unveraendert():
    """Abnahme A3 (Bauplan 35): der Deckel JSONL_RESTPUFFER_MAX bleibt bei
    131072 (128 KiB) — hier ist nur die Duldung von assistant erweitert."""
    assert ca.JSONL_RESTPUFFER_MAX == 131072

if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
