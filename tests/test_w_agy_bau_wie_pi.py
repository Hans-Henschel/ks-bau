"""Ticket #3126: agy baut auf pi-Stufe (Hans-Wort 2026-12-07).

Der Bau-Lauf traegt die Erlaubnis inline (`--settings`): read_file(*), write_file(*),
command(*). Keine Home-Datei, kein Haken-Zwang. Keine agy-Laeufe.
"""
import json
import os
import sys
import types

import pytest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SCRIPTS = os.path.join(_ROOT, "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import cli_adapter as ca  # noqa: E402

BAU_SATZ = {"permissions": {"allow": ["read_file(*)", "write_file(*)", "command(*)"],
                            "deny": []}}  # orts-abhaengige Sperren kommen erst im argv dazu
MODELL = "agy/gemini-4-neon-medium"


def _ohne_home_datei(monkeypatch, tmp_path):
    fehlt = tmp_path / "home_fehlt" / "settings.json"
    monkeypatch.setattr(ca, "AGY_SETTINGS_PATH", fehlt)
    return fehlt


def _args(prompt_file, bau):
    a = types.SimpleNamespace(cli="agy", model=MODELL, prompt_file=str(prompt_file),
                              effort=None, timeout=60)
    if bau:
        a.erlaube_datei_schreiben = True
    return a


def _fake_spawn(monkeypatch, gesehen):
    monkeypatch.setattr(ca, "_resolve_bin", lambda cli: "fake-agy")
    monkeypatch.delenv("KS_FAKE_CLI", raising=False)

    def fake(argv, text, timeout, **kw):
        gesehen["argv"] = list(argv)
        gesehen["extra_env"] = dict(kw.get("extra_env") or {})
        return "", "", 0

    monkeypatch.setattr(ca, "_spawn", fake)


def test_b1_bau_argv_traegt_genau_ein_settings_ohne_home_datei(monkeypatch, tmp_path):
    fehlt = _ohne_home_datei(monkeypatch, tmp_path)
    ws = tmp_path / "ws"
    ws.mkdir()
    argv = ca._agy_argv("agy", MODELL, prompt_text="x", bau_modus=True,
                        workspace_root=str(ws))
    assert argv.count("--settings") == 1
    satz = json.loads(argv[argv.index("--settings") + 1])
    assert set(satz) == {"permissions"}
    assert satz["permissions"]["allow"] == BAU_SATZ["permissions"]["allow"]
    assert "--dangerously-skip-permissions" not in argv
    assert not fehlt.exists()


def test_b2_dispatcher_bau_aktiviert_riegel_nicht_pruefer_modus(monkeypatch, tmp_path):
    _ohne_home_datei(monkeypatch, tmp_path)
    gesehen = {}
    _fake_spawn(monkeypatch, gesehen)
    pf = tmp_path / "p.txt"
    pf.write_text("Baue.\n", encoding="utf-8")
    ca.cmd_run(_args(pf, bau=True))
    assert "argv" in gesehen
    assert "--settings" in gesehen["argv"]
    env = gesehen["extra_env"]
    assert env.get("AGY_CLI_DISABLE_AUTO_UPDATE") == "true"
    assert "KS_AGY_PRUEFER" not in env
    assert set(env) == {"AGY_CLI_DISABLE_AUTO_UPDATE"}, "keine Pruefer-Git-Haertung im Bau"


def test_b2_dispatcher_pruefer_unveraendert(monkeypatch, tmp_path):
    _ohne_home_datei(monkeypatch, tmp_path)
    gesehen = {}
    _fake_spawn(monkeypatch, gesehen)
    pf = tmp_path / "p.txt"
    pf.write_text("Pruefe.\n", encoding="utf-8")
    ca.cmd_run(_args(pf, bau=False))
    assert gesehen["extra_env"].get("KS_AGY_PRUEFER") == "1"
    assert "AGY_CLI_DISABLE_AUTO_UPDATE" not in gesehen["extra_env"]


def test_b3_langer_bau_auftrag_ohne_kein_terminal_satz(monkeypatch, tmp_path):
    _ohne_home_datei(monkeypatch, tmp_path)
    monkeypatch.setattr(ca, "AGY_PROMPT_DIR", tmp_path / "agy")
    ws = tmp_path / "ws"
    ws.mkdir()
    text = "x" * (ca.AGY_ARGV_MAX_ZEICHEN + 1)
    argv = ca._agy_argv("agy", MODELL, prompt_text=text, bau_modus=True,
                        workspace_root=str(ws))
    assert "KEIN Terminal, KEIN run_command" not in argv[-1]
    assert "read_file" in argv[-1]
    assert text not in " ".join(argv)
    assert list((tmp_path / "agy").glob("auftrag_*.txt"))


def test_b4_unbekanntes_profil_valueerror():
    with pytest.raises(ValueError):
        ca._agy_inline_settings("blind")


def test_profil_bau_ist_gebaut():
    assert ca._agy_inline_settings("bau") == BAU_SATZ


def test_bau_erlaubnis_typfest_fail_closed():
    """E4 (#3126): kaputte Satz-Typen liefern (False, grund), kein AttributeError."""
    for satz in (None, [], {"permissions": None}, {"permissions": {"allow": None}}):
        ok, grund = ca._agy_bau_erlaubnis(satz)
        assert not ok and grund, "satz=%r" % (satz,)


def test_bau_erlaubnis_prueft_nur_den_uebergebenen_satz(monkeypatch, tmp_path):
    _ohne_home_datei(monkeypatch, tmp_path)
    assert ca._agy_bau_erlaubnis(BAU_SATZ) == (True, None)
    ok, grund = ca._agy_bau_erlaubnis({"permissions": {"allow": ["read_file(*)"]}})
    assert not ok and "write_file" in grund


def test_bau_ohne_haken_laeuft_trotzdem(monkeypatch, tmp_path):
    """Haken ist im Bau keine Pflicht (kein .agents/hooks.json im Arbeitsordner)."""
    _ohne_home_datei(monkeypatch, tmp_path)
    ws = tmp_path / "ws"
    ws.mkdir()
    argv = ca._agy_argv("agy", MODELL, prompt_text="x", bau_modus=True, workspace_root=str(ws))
    assert "command(*)" in json.loads(argv[argv.index("--settings") + 1])["permissions"]["allow"]
