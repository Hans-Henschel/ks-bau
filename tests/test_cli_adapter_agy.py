import json
import os
import sys
import types

import pytest

_SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import cli_adapter as ca  # noqa: E402


# SYS-HERKUNFT-01 E3 (Teil 2): agy laeuft jetzt ueber `--output-format stream-json`
# + den strukturierten JSONL-Zweig (`_agy_ereignis_aus_zeile`). Der fruehere
# End-JSON-Weg (`_agy_json_auspacken`, `--output-format json`) ist ABGELOEST; seine
# Fail-closed-/Doppel-Antwort-/Erfolgs-Tests leben jetzt im E3-agy-Block von
# test_cli_adapter.py (echte Stream-Fixturen). Hier bleiben die argv-Bau-Tests und
# der stdin-Leer-Invariant (agy liest stdin nicht, B1).


def _args(prompt_file, cli="agy", model="agy/gemini-3.6-flash-low", effort=None,
          timeout=60):
    return types.SimpleNamespace(cli=cli, model=model, prompt_file=str(prompt_file),
                                 effort=effort, timeout=timeout)


def _prompt(tmp_path, text="Pruefe.\n"):
    pf = tmp_path / "prompt.txt"
    pf.write_text(text, encoding="utf-8")
    return pf


def _allow_read_file_settings(tmp_path):
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({
        "permissions": {"allow": ["read_file(*)"]}
    }), encoding="utf-8")
    return settings


def _lese_satz():
    """#6530: Profil `lese` samt den Geheimnis-Sperren des Arbeitsordners."""
    satz = ca._agy_inline_settings("lese")
    satz["permissions"]["deny"] += ca._agy_ort_sperren("lese", os.getcwd(), ca._REPO_ROOT)
    return json.dumps(satz)


def test_agy_argv_grundform_stream_format():
    """E3 Teil 2: agy startet mit `--output-format stream-json` (nicht mehr `json`);
    die Auftrags-Uebergabe bleibt UNVERAENDERT `-p` (agy liest stdin nicht, B1)."""
    argv = ca._agy_argv("agy", "gemini-3.6-flash-low", prompt_text="Hallo", timeout=60)
    assert argv == ["agy", "--model", "gemini-3.6-flash-low", "--output-format",
                    "stream-json", "--settings", _lese_satz(),
                    "--print-timeout", "60s", "-p", "Hallo"]


def test_agy_argv_zeitgrenze_immer_ausdruecklich_null():
    """W-HOLDOUT-LEBENSZEICHEN-1 E1: `--print-timeout` steht IMMER in der Zeile.
    Ohne Adapter-Uhr (`timeout` 0/None) heisst das `0s` — laut `agy --help` 1.4.6
    „0 waits until the turn completes (default 0s)". Keine Hinweis-Zeile, kein
    CLI-Standard als stille Grenze."""
    for wert in (0, None):
        argv = ca._agy_argv("agy", "m", prompt_text="Hallo", timeout=wert)
        assert argv == ["agy", "--model", "m", "--output-format", "stream-json",
                        "--settings", _lese_satz(),
                        "--print-timeout", "0s", "-p", "Hallo"]


def test_agy_argv_praefix_schnitt():
    argv = ca._agy_argv("agy", "agy/gemini-3.6-flash-low", prompt_text="Hallo", timeout=60)
    assert argv[argv.index("--model") + 1] == "gemini-3.6-flash-low"


def test_agy_argv_leerer_name_nach_schnitt():
    with pytest.raises(ValueError):
        ca._agy_argv("agy", "agy/", prompt_text="Hallo", timeout=60)


def test_agy_effort_validierung():
    argv = ca._agy_argv("agy", "m", effort="medium", prompt_text="Hallo", timeout=60)
    assert argv[argv.index("--effort") + 1] == "medium"
    assert "--effort" not in ca._agy_argv("agy", "m", prompt_text="Hallo", timeout=60)
    with pytest.raises(ValueError):
        ca._agy_argv("agy", "m", effort="max", prompt_text="Hallo", timeout=60)


def test_agy_rolle_abgewiesen():
    with pytest.raises(ValueError):
        ca._agy_argv("agy", "m", rolle="irgendwas", prompt_text="Hallo", timeout=60)


def test_agy_kurzer_auftrag_direkt_im_argv():
    text = "kurzer Auftrag"
    argv = ca._agy_argv("agy", "m", prompt_text=text, timeout=60)
    assert argv[-2:] == ["-p", text]


def test_agy_langer_auftrag_datei_und_absoluter_pfad(monkeypatch, tmp_path):
    monkeypatch.setattr(ca, "AGY_PROMPT_DIR", tmp_path / "agy")
    monkeypatch.setattr(ca, "AGY_SETTINGS_PATH", _allow_read_file_settings(tmp_path))
    text = "x" * (ca.AGY_ARGV_MAX_ZEICHEN + 1)
    argv = ca._agy_argv("agy", "m", prompt_text=text, timeout=60)
    verweis = argv[-1]
    assert text not in " ".join(argv)
    assert "read_file" in verweis
    datei = next(tmp_path.rglob("auftrag_*.txt"))
    assert str(datei.resolve()) in verweis
    assert os.path.isabs(str(datei.resolve()))
    assert datei.read_text(encoding="utf-8") == text


def test_agy_langer_auftrag_ohne_home_datei_nutzt_inline_erlaubnis(monkeypatch, tmp_path):
    """#3126 E1b: die Inline-Einstellung (`--settings`) ist zweite Quelle der read_file-
    Erlaubnis; eine Home-Datei ohne Regel stoppt den Lauf nicht mehr."""
    monkeypatch.setattr(ca, "AGY_PROMPT_DIR", tmp_path / "agy")
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"permissions": {"allow": []}}), encoding="utf-8")
    monkeypatch.setattr(ca, "AGY_SETTINGS_PATH", settings)
    text = "x" * (ca.AGY_ARGV_MAX_ZEICHEN + 1)
    argv = ca._agy_argv("agy", "m", prompt_text=text, timeout=60)
    assert "--settings" in argv


def test_agy_fake_cli_naht_nutzt_leeren_stdin(monkeypatch, capsys, tmp_path):
    """E3 Teil 2: agy bekommt den Auftrag ueber `-p` (argv), NICHT ueber stdin (B1).
    Die Fake-CLI schreibt einen Erfolgs-Stream (init/agent_response/result SUCCESS)
    und prueft, dass stdin leer bleibt; raw_output = die zusammengesetzten
    `agent_response`-`text_delta`, EINMAL (result.response dupliziert nicht)."""
    fake = tmp_path / "fake_agy.py"
    fake.write_text(
        "import json, sys\n"
        "stdin = sys.stdin.read()\n"
        "sys.stdout.reconfigure(encoding='utf-8')\n"
        "print(json.dumps({'event':'init','init':{'model':'m'}}))\n"
        "print(json.dumps({'event':'step_update','step_update':"
        "{'step_type':'agent_response','text_delta':'OK\\nVERDIKT: GO\\n'}}))\n"
        "print(json.dumps({'event':'result','result':"
        "{'status':'SUCCESS','response':'OK\\nVERDIKT: GO\\n'}}))\n"
        "assert stdin == ''\n",
        encoding="utf-8")
    monkeypatch.setenv("KS_FAKE_CLI", str(fake))
    pf = _prompt(tmp_path, "Dieser Text darf nicht per stdin zu agy.\n")
    code = ca.cmd_run(_args(pf))
    out = capsys.readouterr().out.strip()
    assert code == ca.EX_OK
    env = json.loads(out)
    assert env["raw_output"] == "OK\nVERDIKT: GO\n"
    assert env["raw_output"].count("OK\nVERDIKT: GO\n") == 1   # keine Doppel-Antwort
    assert "agy" not in env["meta"]                            # kein End-JSON-meta.agy mehr


def test_opencode_und_claude_prompt_text_nicht_regressiv():
    assert ca._opencode_argv("opencode", "glm") == ca._opencode_argv(
        "opencode", "glm", prompt_text="IGNORIERT")
    assert ca._opencode_argv("opencode", "glm", effort="high") == ca._opencode_argv(
        "opencode", "glm", effort="high", prompt_text="IGNORIERT")
    assert ca._claude_argv("claude", "sonnet") == ca._claude_argv(
        "claude", "sonnet", prompt_text="IGNORIERT")
    assert ca._claude_argv("claude", "sonnet", effort="high") == ca._claude_argv(
        "claude", "sonnet", effort="high", prompt_text="IGNORIERT")


_AGY_FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures",
                            "cli_struct_20260901_agy_stream_stdout.jsonl")


def _agy_leser(zeilen):
    v = ca.AgyVerbrauch()
    for z in zeilen:
        v.zeile(z)
    return v


def test_agy_verbrauch_aus_fixture():
    """W6 E3: nur `result.usage` zaehlt (die step_update-Teilwerte nicht)."""
    with open(_AGY_FIXTURE, encoding="utf-8") as f:
        v = _agy_leser(f.read().splitlines())
    assert v.ergebnis() == {"vorhanden": True, "input_tokens": 13767, "output_tokens": 1,
                            "thinking_tokens": 0, "cache_read_tokens": 0,
                            "total_tokens": 13768}
    assert v.zahlen() == {"input_tokens": 13767, "output_tokens": 1, "cache_read": 0}


def test_agy_ohne_cache_feld_keine_cache_details_nicht_null():
    """Audit R2: fehlt `cache_read_tokens`, wird es NICHT mit 0 vorbelegt."""
    v = _agy_leser(['{"event":"result","result":{"usage":{"input_tokens":10,'
                    '"output_tokens":4,"total_tokens":14}}}'])
    assert v.zahlen() == {"input_tokens": 10, "output_tokens": 4}


def test_agy_ohne_usage_keine_zahlen():
    zeilen = ['{"event":"result","result":{"status":"SUCCESS","response":"x"}}',
              "kein json",
              '{"event":"step_update","step_update":{"usage":{"input_tokens":9}}}']
    v = _agy_leser(zeilen)
    assert v.ergebnis() == {"vorhanden": False}
    assert v.zahlen() is None


def test_agy_denk_tokens_nur_ohne_beleg_in_total():
    getrennt = _agy_leser(['{"event":"result","result":{"usage":{"input_tokens":10,'
                           '"output_tokens":4,"thinking_tokens":6,"total_tokens":20}}}'])
    assert getrennt.zahlen()["output_tokens"] == 10      # total belegt: getrennt gezaehlt
    schon = _agy_leser(['{"event":"result","result":{"usage":{"input_tokens":10,'
                        '"output_tokens":4,"thinking_tokens":6,"total_tokens":14}}}'])
    assert schon.zahlen()["output_tokens"] == 4          # steckt schon in output


def test_agy_ohne_zahlen_keine_generation_merkmal_fehlt(monkeypatch):
    """Ohne Zahlen: keine Generation, Huelle traegt `fehlt`."""
    monkeypatch.setenv(ca.TRACE_SCHALTER_VAR, "true")
    modul = types.ModuleType("langsmith")

    def _nie(**kw):
        raise AssertionError("keine Generation ohne Zahlen")

    modul.trace = _nie
    monkeypatch.setitem(sys.modules, "langsmith", modul)
    ca._LETZTER_LAUF.clear()
    assert ca._verbrauch_in_spur("agy", "m", _agy_leser([]).zahlen()) == "fehlt"
    assert ca._LETZTER_LAUF["verbrauch_quelle"] == "fehlt"


def _agy_cmd_run(monkeypatch, tmp_path, usage, antwort="OK\n"):
    """Echter Weg: `cmd_run` in-process mit Fake-agy (Strom mit `result.usage`)."""
    ergebnis = {"status": "SUCCESS", "response": antwort}
    if usage is not None:
        ergebnis["usage"] = usage
    fake = tmp_path / "fake_agy.py"
    fake.write_text(
        "import json, sys\n"
        "sys.stdout.reconfigure(encoding='utf-8')\n"
        "print(json.dumps({'event':'init','init':{'model':'m'}}))\n"
        "print(json.dumps({'event':'result','result':%r}))\n" % (ergebnis,),
        encoding="utf-8")
    monkeypatch.setenv("KS_FAKE_CLI", str(fake))
    monkeypatch.setenv(ca.TRACE_SCHALTER_VAR, "true")
    monkeypatch.setattr(ca, "_collector_sicherstellen", lambda: None)
    monkeypatch.setattr(ca, "_langfuse_pruefen", lambda: None)
    return ca.cmd_run(_args(_prompt(tmp_path)))


def test_agy_zahlen_gehen_im_cmd_run_an_den_baustein(monkeypatch, tmp_path, capsys):
    """W6 E3, echter Code-Weg: `cmd_run` reicht `AgyVerbrauch.zahlen()` mit Modell
    an `_verbrauch_in_spur` (Aufruf abgefangen, nichts nachgebaut)."""
    aufrufe = []
    monkeypatch.setattr(ca, "_verbrauch_in_spur",
                        lambda k, m, z: aufrufe.append((k, m, z)) or k)
    _agy_cmd_run(monkeypatch, tmp_path, {"input_tokens": 100, "output_tokens": 7})
    capsys.readouterr()
    assert aufrufe == [("agy", "agy/gemini-3.6-flash-low",
                        {"input_tokens": 100, "output_tokens": 7})]


def test_agy_ohne_usage_im_cmd_run_keine_zahlen(monkeypatch, tmp_path, capsys):
    """Ohne `result.usage` reicht `cmd_run` `None` weiter (keine Schaetzung)."""
    aufrufe = []
    monkeypatch.setattr(ca, "_verbrauch_in_spur",
                        lambda k, m, z: aufrufe.append(z) or "fehlt")
    _agy_cmd_run(monkeypatch, tmp_path, None)
    capsys.readouterr()
    assert aufrufe == [None]


def test_agy_usage_ohne_pflichtzahl_unvollstaendig():
    """B2: `result.usage` ohne `output_tokens` -> nicht `None`, sondern
    `unvollstaendig` (Anbieter lieferte etwas, aber nicht beide Pflichtzahlen)."""
    v = _agy_leser(['{"event":"result","result":{"usage":{"input_tokens":10}}}'])
    assert v.zahlen() == {"unvollstaendig": True}
    v = _agy_leser(['{"event":"result","result":{"usage":{"output_tokens":3}}}'])
    assert v.zahlen() == {"unvollstaendig": True}


def test_agy_unvollstaendig_keine_generation_merkmal(monkeypatch):
    monkeypatch.setenv(ca.TRACE_SCHALTER_VAR, "true")
    modul = types.ModuleType("langsmith")

    def _nie(**kw):
        raise AssertionError("keine Generation bei fehlender Pflichtzahl")

    modul.trace = _nie
    monkeypatch.setitem(sys.modules, "langsmith", modul)
    ca._LETZTER_LAUF.clear()
    zahlen = _agy_leser(['{"event":"result","result":{"usage":{"input_tokens":10}}}']).zahlen()
    assert ca._verbrauch_in_spur("agy", "m", zahlen) == "unvollstaendig"
    assert ca._LETZTER_LAUF["verbrauch_quelle"] == "unvollstaendig"


def test_agy_result_zeile_ueber_128kib_wird_gelesen(monkeypatch, tmp_path, capsys):
    """B4: eine `result`-Zeile > JSONL_RESTPUFFER_MAX (128 KiB) wird nicht mehr
    verworfen; die Zahlen kommen am Baustein an."""
    aufrufe = []
    monkeypatch.setattr(ca, "_verbrauch_in_spur",
                        lambda k, m, z: aufrufe.append(z) or k)
    gross = "x" * (ca.JSONL_RESTPUFFER_MAX + 70000)
    _agy_cmd_run(monkeypatch, tmp_path, {"input_tokens": 100, "output_tokens": 7}, antwort=gross)
    capsys.readouterr()
    assert aufrufe == [{"input_tokens": 100, "output_tokens": 7}]

# Ticket #3126 E1b: die zwei Tests "langer Auftrag ohne read_file-Erlaubnis stoppt/startet nicht" sind ersetzt, weil der Inline-Satz (--settings) die read_file-Erlaubnis liefert; Ersatz: test_agy_langer_auftrag_ohne_home_datei_nutzt_inline_erlaubnis und tests/test_w_agy_erlaubnis_beispiele.py (Beispiel 2).
