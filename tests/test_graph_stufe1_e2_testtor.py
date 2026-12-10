"""SYS-GRAPH-STUFE1 E2 — Tests fuer das scharfe Test-/Pruef-Tor (opt-in).

Prueft die neuen Bausteine in graph_prototype_w_graph2:
- _test_tor_scharf_aktiv: Dreiweg-Schalter, Default warn (opt-in), explizit 'warn' fail-safe,
- lies_test_tor_policy: top-level 'test_tor' UNABHAENGIG von E1s 'aktiv', fail-closed,
- main()-Exit-Tor: scharf blockt rot/veraltet (Exit 1), warn bleibt heutiges Verhalten (Exit 0),
  Alt-Aufrufer ohne Feld = konservativ warn, abbruch_grund gewinnt weiter (N3-Regel bleibt).
"""
import json
import os
import sys

import pytest

_SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import graph_prototype_w_graph2 as g  # noqa: E402


# ---------------------------------------------------------------------------
# 1: Schalter-Aufloesung _test_tor_scharf_aktiv
# ---------------------------------------------------------------------------
def test_schalter_aufloesung():
    leer = {}
    # Default (nichts gesetzt) -> False (warn, opt-in).
    assert g._test_tor_scharf_aktiv(None, env=leer, profil_test_tor=None) is False
    # Flag scharf -> True.
    assert g._test_tor_scharf_aktiv("scharf", env=leer, profil_test_tor=None) is True
    # Env KS_TEST_TOR=scharf -> True.
    assert g._test_tor_scharf_aktiv(None, env={"KS_TEST_TOR": "scharf"}, profil_test_tor=None) is True
    # Policy scharf -> True.
    assert g._test_tor_scharf_aktiv(None, env=leer, profil_test_tor="scharf") is True
    # explizit warn (Flag) schlaegt Policy-scharf -> False (fail-safe).
    assert g._test_tor_scharf_aktiv("warn", env=leer, profil_test_tor="scharf") is False
    # explizit warn (Env) schlaegt Policy-scharf -> False (fail-safe).
    assert g._test_tor_scharf_aktiv(None, env={"KS_TEST_TOR": "warn"}, profil_test_tor="scharf") is False


# ---------------------------------------------------------------------------
# 2: lies_test_tor_policy — top-level 'test_tor', unabhaengig von 'aktiv'
# ---------------------------------------------------------------------------
def _schreib(tmp_path, data):
    p = tmp_path / "stations_profil.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return str(p)


def test_policy_fehlt_datei_none(tmp_path):
    assert g.lies_test_tor_policy(str(tmp_path / "gibtsnicht.json")) is None


def test_policy_scharf(tmp_path):
    pfad = _schreib(tmp_path, {"test_tor": "scharf"})
    assert g.lies_test_tor_policy(pfad) == "scharf"


def test_policy_unabhaengig_von_aktiv_false(tmp_path):
    # aktiv:false (wie E1) darf das Test-Tor-Lesen NICHT beeinflussen.
    pfad = _schreib(tmp_path, {"aktiv": False, "test_tor": "scharf"})
    assert g.lies_test_tor_policy(pfad) == "scharf"


def test_policy_kaputtes_json_failclosed(tmp_path):
    p = tmp_path / "stations_profil.json"
    p.write_text("{kaputt", encoding="utf-8")
    with pytest.raises(ValueError):
        g.lies_test_tor_policy(str(p))


def test_policy_ungueltiger_wert_failclosed(tmp_path):
    pfad = _schreib(tmp_path, {"test_tor": "blau"})
    with pytest.raises(ValueError):
        g.lies_test_tor_policy(pfad)


# ---------------------------------------------------------------------------
# 3-8: main()-Exit-Tor. Fake-run liefert final_state; _current_head_sha patchen.
# ---------------------------------------------------------------------------
_HEAD = "deadbeef"


def _argv(test_tor="scharf"):
    return _argv_ohne_flag() + ["--test-tor", test_tor]


def _argv_ohne_flag():
    """argv OHNE das --test-tor-Flag (Env/Policy sollen dann entscheiden).
    Deckt den Regressions-Bug: mit default='warn' war der CLI-Einstieg immer
    'warn' und Env/Policy tot."""
    return [
        "--welle-id", "TEST-e2", "--set-id", "ticket-9001",
        "--vorfeld-tor", "aus",  # TEST-Exit-Probe, keine Plan-Pruefung.
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", "t.md", "--build-out-dir", "out",
        "--test-path", "tests/some_test.py",
        "--native", "claude", "--prompt-file", "p.md",
    ]


def _fake_run(**overrides):
    """Baut ein fake gp.run, das ein final_state liefert (defaults = gruen)."""
    def runner(state_in, state_out_path=None, *, vorfeld_alias=None):
        assert vorfeld_alias == "aus"
        final = dict(state_in)
        final.update({
            "build_returncode": 0,
            "test_returncode": 0,
            "test_commit_sha": _HEAD,   # == HEAD -> nicht stale
            "pruefen_returncode": 0,
            "pruefen_verdict": "GO",
            "abbruch_grund": None,
        })
        final.update(overrides)
        return final
    return runner


def _patch(monkeypatch, run_overrides):
    monkeypatch.setattr(g, "_current_head_sha", lambda cwd=None: _HEAD)
    monkeypatch.setattr(g, "run", _fake_run(**run_overrides))


def test_scharf_rotes_gate_exit_1(monkeypatch):
    # scharf + pytest returncode != 0 -> rotes Gate -> Exit 1 (rot blockt jetzt WIRKLICH).
    _patch(monkeypatch, {"test_returncode": 1, "test_commit_sha": _HEAD})
    assert g.main(_argv("scharf")) == 1


def test_scharf_veraltetes_gate_exit_1(monkeypatch):
    # scharf + returncode 0, aber SHA-Mismatch (STALE) -> Exit 1.
    _patch(monkeypatch, {"test_returncode": 0, "test_commit_sha": "oldsha"})
    assert g.main(_argv("scharf")) == 1


def test_scharf_gruenes_gate_exit_0(monkeypatch):
    # scharf + gruenes Gate -> Exit 0.
    _patch(monkeypatch, {})
    assert g.main(_argv("scharf")) == 0


def test_warn_rotes_gate_exit_0(monkeypatch):
    # warn (Default) + rotes Gate -> Exit 0 (heutiges Verhalten, zentraler Opt-in-Beweis).
    _patch(monkeypatch, {"test_returncode": 1, "test_commit_sha": _HEAD})
    assert g.main(_argv("warn")) == 0


def test_alt_aufrufer_ohne_feld_ist_warn(monkeypatch):
    # final_state OHNE test_tor_scharf-Feld + rotes Gate -> Exit 0 (konservativ warn).
    monkeypatch.setattr(g, "_current_head_sha", lambda cwd=None: _HEAD)

    def runner(state_in, state_out_path=None, *, vorfeld_alias=None):
        assert vorfeld_alias == "aus"
        final = dict(state_in)
        final.update({
            "build_returncode": 0,
            "test_returncode": 1,   # rot
            "test_commit_sha": _HEAD,
            "pruefen_returncode": 0,
            "pruefen_verdict": "GO",
            "abbruch_grund": None,
        })
        final.pop("test_tor_scharf", None)  # Alt-Aufrufer kennt das Feld nicht
        return final

    monkeypatch.setattr(g, "run", runner)
    # CLI-Flag scharf, aber der (fingierte) Alt-State traegt das Feld nicht ->
    # main() liest state.get -> falsy -> warn -> Exit 0.
    assert g.main(_argv("scharf")) == 0


def test_abbruch_grund_gewinnt_weiter(monkeypatch):
    # scharf + gruenes Gate + gesetztes abbruch_grund -> Exit 1 (N3-Regel bleibt).
    _patch(monkeypatch, {"abbruch_grund": "Obergrenze gerissen",
                         "eskalation_log": [{"stufe": 3, "grund": "Obergrenze"}]})
    assert g.main(_argv("scharf")) == 1


# ---------------------------------------------------------------------------
# 9-11: Env-/Policy-Beine des Dreiweg-Schalters DURCH main() (Regressions-Bug:
# --test-tor default='warn' machte diese Beine ueber den CLI-Einstieg tot).
# Kern: argv OHNE --test-tor-Flag.
# ---------------------------------------------------------------------------
def test_env_scharf_ohne_flag_durch_main_exit_1(monkeypatch):
    # KEIN Flag, aber KS_TEST_TOR=scharf im Env + rotes Gate -> Exit 1.
    # Beweist: Env greift jetzt durch main() (mit default='warn' war das tot).
    monkeypatch.setenv("KS_TEST_TOR", "scharf")
    monkeypatch.setattr(g, "lies_test_tor_policy", lambda pfad=None: None)
    _patch(monkeypatch, {"test_returncode": 1, "test_commit_sha": _HEAD})
    assert g.main(_argv_ohne_flag()) == 1


def test_policy_scharf_ohne_flag_durch_main_exit_1(monkeypatch):
    # KEIN Flag, KEIN Env, aber Policy test_tor=scharf + rotes Gate -> Exit 1.
    # Beweist: Policy greift jetzt durch main().
    monkeypatch.delenv("KS_TEST_TOR", raising=False)
    monkeypatch.setattr(g, "lies_test_tor_policy", lambda pfad=None: "scharf")
    _patch(monkeypatch, {"test_returncode": 1, "test_commit_sha": _HEAD})
    assert g.main(_argv_ohne_flag()) == 1


def test_kein_flag_kein_env_kein_policy_ist_warn(monkeypatch):
    # KEIN Flag, KEIN Env, KEINE Policy + rotes Gate -> Exit 0 (Default warn bleibt).
    monkeypatch.delenv("KS_TEST_TOR", raising=False)
    monkeypatch.setattr(g, "lies_test_tor_policy", lambda pfad=None: None)
    _patch(monkeypatch, {"test_returncode": 1, "test_commit_sha": _HEAD})
    assert g.main(_argv_ohne_flag()) == 0
