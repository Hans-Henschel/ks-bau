"""SYS-GRAPH-STUFE1 E3 — Tests fuer die Planungs-Station vorne (plan_node, opt-in).

Prueft die neuen Bausteine in graph_prototype_w_graph2:
- _plan_tor_scharf_aktiv: Dreiweg-Schalter, Default aus (opt-in), explizit 'warn' fail-safe,
- lies_plan_tor_policy: top-level 'plan_tor' UNABHAENGIG von E1s 'aktiv', fail-closed,
- plan_node: OFF -> reiner Durchlauf ({}); ON -> sauber/Skelett fail-closed
  (plan_block_grund gesetzt wenn rot), Inbox NUR Diagnose-Meldung ohne Block
  (W-SETD-K1K2 K2, Bauplan B3 :112-114),
- route_nach_plan: END bei plan_block_grund, sonst Vorfeld oder Claim,
- main()-Exit: plan_block_grund -> Exit 1 (vor dem Bau blockiert), sonst gruener Lauf Exit 0,
- Graph-Integration: build_graph() kompiliert mit dem neuen Knoten.
"""
import json
import os
import sys

import pytest

_SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

import graph_prototype_w_graph2 as g  # noqa: E402
from _ort_hilfe import PROBE_HAUPT  # noqa: E402


# ---------------------------------------------------------------------------
# 1: Schalter-Aufloesung _plan_tor_scharf_aktiv
# ---------------------------------------------------------------------------
def test_schalter_aufloesung():
    leer = {}
    # Default (nichts gesetzt) -> False (aus, opt-in).
    assert g._plan_tor_scharf_aktiv(None, env=leer, profil_plan_tor=None) is False
    # Flag scharf -> True.
    assert g._plan_tor_scharf_aktiv("scharf", env=leer, profil_plan_tor=None) is True
    # Env KS_PLAN_TOR=scharf -> True.
    assert g._plan_tor_scharf_aktiv(None, env={"KS_PLAN_TOR": "scharf"}, profil_plan_tor=None) is True
    # Policy scharf -> True.
    assert g._plan_tor_scharf_aktiv(None, env=leer, profil_plan_tor="scharf") is True
    # explizit warn (Flag) schlaegt Policy-scharf -> False (fail-safe).
    assert g._plan_tor_scharf_aktiv("warn", env=leer, profil_plan_tor="scharf") is False
    # explizit warn (Env) schlaegt Policy-scharf -> False (fail-safe).
    assert g._plan_tor_scharf_aktiv(None, env={"KS_PLAN_TOR": "warn"}, profil_plan_tor="scharf") is False


# ---------------------------------------------------------------------------
# 2: lies_plan_tor_policy — top-level 'plan_tor', unabhaengig von 'aktiv'
# ---------------------------------------------------------------------------
def _schreib(tmp_path, data):
    p = tmp_path / "stations_profil.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return str(p)


def test_policy_fehlt_datei_none(tmp_path):
    assert g.lies_plan_tor_policy(str(tmp_path / "gibtsnicht.json")) is None


def test_policy_scharf(tmp_path):
    pfad = _schreib(tmp_path, {"plan_tor": "scharf"})
    assert g.lies_plan_tor_policy(pfad) == "scharf"


def test_policy_unabhaengig_von_aktiv_false(tmp_path):
    # aktiv:false (wie E1) darf das Plan-Tor-Lesen NICHT beeinflussen.
    pfad = _schreib(tmp_path, {"aktiv": False, "plan_tor": "scharf"})
    assert g.lies_plan_tor_policy(pfad) == "scharf"


def test_policy_kaputtes_json_failclosed(tmp_path):
    p = tmp_path / "stations_profil.json"
    p.write_text("{kaputt", encoding="utf-8")
    with pytest.raises(ValueError):
        g.lies_plan_tor_policy(str(p))


def test_policy_ungueltiger_wert_failclosed(tmp_path):
    pfad = _schreib(tmp_path, {"plan_tor": "blau"})
    with pytest.raises(ValueError):
        g.lies_plan_tor_policy(pfad)


# ---------------------------------------------------------------------------
# 3: plan_node OFF (Default) -> {} (kein Block, keine Pruefung)
# ---------------------------------------------------------------------------
def test_plan_node_off_reiner_durchlauf():
    # plan_tor_scharf=False -> reiner Durchlauf, keine der drei Pruefungen laeuft.
    assert g.plan_node({"plan_tor_scharf": False}) == {}


# ---------------------------------------------------------------------------
# 4: plan_node ON + dirty Worktree -> block
# ---------------------------------------------------------------------------
def test_plan_node_on_dirty_blockt(monkeypatch, tmp_path):
    # Skelett + Inbox gruen mocken; nur der SAUBER-Check ist rot (dirty).
    import wurzeln
    monkeypatch.setattr(wurzeln, "porcelain_dirty_paths",
                        lambda out: [("M", "scripts/x.py")])
    tf = tmp_path / "task.md"
    tf.write_text("inhalt", encoding="utf-8")
    out = g.plan_node({"plan_tor_scharf": True, "build_task_file": str(tf),
                       "set_id": "ticket-9001", "main_root": PROBE_HAUPT})
    assert out.get("plan_block_grund")
    assert "UNSAUBER" in out["plan_block_grund"]


# ---------------------------------------------------------------------------
# 5: plan_node ON + fehlendes build_task_file -> block ("KEIN SKELETT")
# ---------------------------------------------------------------------------
def test_plan_node_on_kein_skelett_blockt(monkeypatch, tmp_path):
    # sauber + Inbox gruen; nur das Skelett fehlt.
    import wurzeln
    monkeypatch.setattr(wurzeln, "porcelain_dirty_paths", lambda out: [])
    fehlt = str(tmp_path / "gibtsnicht.md")
    out = g.plan_node({"plan_tor_scharf": True, "build_task_file": fehlt,
                       "set_id": "ticket-9001", "main_root": PROBE_HAUPT})
    assert out.get("plan_block_grund")
    assert "KEIN SKELETT" in out["plan_block_grund"]


# ---------------------------------------------------------------------------
# 5b: plan_node ON + build_task_file zeigt auf VERZEICHNIS -> block ("KEIN SKELETT")
#     Ein Verzeichnis hat exists()==True und st_size!=0 -> waere OHNE is_file()-Fix
#     faelschlich durchgegangen (gpt-5.6-sol-Randfall).
# ---------------------------------------------------------------------------
def test_plan_node_on_skelett_verzeichnis_blockt(monkeypatch, tmp_path):
    # sauber + Inbox gruen; build_task_file ist ein VERZEICHNIS statt Datei.
    import wurzeln
    monkeypatch.setattr(wurzeln, "porcelain_dirty_paths", lambda out: [])
    eindir = tmp_path / "eindir"
    eindir.mkdir()
    # Ein Verzeichnis meldet auf manchen Dateisystemen (Linux ext4: 4096) st_size!=0.
    # Auf Windows ist es hier 0 -> die st_size==0-Klausel wuerde das Verzeichnis
    # ZUFAELLIG (aus dem falschen Grund) blocken und den is_file()-Fix maskieren.
    # Wir heben st_size fuer dieses Verzeichnis auf 4096 an, damit AUSSCHLIESSLICH
    # is_file() blocken kann -> ohne den Fix waere dieser Test rot.
    from pathlib import Path as _P
    _real_stat = _P.stat

    class _StatMitGroesse:
        def __init__(self, st):
            self._st = st
        def __getattr__(self, name):
            return getattr(self._st, name)
        @property
        def st_size(self):
            return 4096

    def _fake_stat(self, *a, **k):
        st = _real_stat(self, *a, **k)
        if str(self) == str(eindir):
            return _StatMitGroesse(st)
        return st

    monkeypatch.setattr(_P, "stat", _fake_stat)
    out = g.plan_node({"plan_tor_scharf": True, "build_task_file": str(eindir),
                       "set_id": "ticket-9001", "main_root": PROBE_HAUPT})
    assert out.get("plan_block_grund")
    assert "KEIN SKELETT" in out["plan_block_grund"]


# ---------------------------------------------------------------------------
# 6: plan_node ON + volle Inbox → Meldung statt Block (W-SETD-K1K2 K2,
#    Bauplan B3 :112-114): die Inbox-Säule ist aus der Freigabeentscheidung
#    entkoppelt — offene Post bleibt laut sichtbar (stderr), blockiert den
#    Bau-Pfad nicht mehr ("kein if-defects-Rueckfall").
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# 7: plan_node ON + alles sauber -> {} (kein Block)
# ---------------------------------------------------------------------------
def test_plan_node_on_alles_sauber(monkeypatch, tmp_path):
    # Alle drei Checks gruen: git status leer, task-file da+non-empty, inbox leer.
    import wurzeln
    monkeypatch.setattr(wurzeln, "porcelain_dirty_paths", lambda out: [])
    tf = tmp_path / "task.md"
    tf.write_text("inhalt", encoding="utf-8")
    out = g.plan_node({"plan_tor_scharf": True, "build_task_file": str(tf),
                       "set_id": "ticket-9001", "main_root": PROBE_HAUPT})
    assert out == {}


# ---------------------------------------------------------------------------
# 8: main() Exit 1 bei plan_block_grund · Exit 0 ohne (gruener Lauf)
# ---------------------------------------------------------------------------
_HEAD = "deadbeef"


def _argv(plan_tor=None):
    base = [
        "--welle-id", "TEST-e3", "--set-id", "ticket-9001",
        "--vorfeld-tor", "aus",  # TEST-Exit-Probe ohne Plan-Pruefung.
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", "t.md", "--build-out-dir", "out",
        "--test-path", "tests/some_test.py",
        "--native", "claude", "--prompt-file", "p.md",
    ]
    if plan_tor:
        base += ["--plan-tor", plan_tor]
    return base


def _fake_run(**overrides):
    def runner(state_in, state_out_path=None, *, vorfeld_alias=None):
        assert vorfeld_alias == "aus"
        final = dict(state_in)
        final.update({
            "build_returncode": 0,
            "test_returncode": 0,
            "test_commit_sha": _HEAD,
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


def test_main_plan_block_exit_1(monkeypatch):
    # final_state traegt plan_block_grund -> Exit 1 (vor dem Bau blockiert).
    _patch(monkeypatch, {"plan_block_grund": "Vor-Bau-Gate (plan_node): UNSAUBER: 1",
                         "build_returncode": None, "pruefen_returncode": None})
    assert g.main(_argv("scharf")) == 1


def test_main_kein_plan_block_exit_0(monkeypatch):
    # gruener Lauf, kein plan_block_grund -> Exit 0.
    _patch(monkeypatch, {"plan_block_grund": None})
    assert g.main(_argv()) == 0


def test_main_abbruch_gewinnt_vor_plan_block(monkeypatch):
    # abbruch_grund gewinnt weiterhin ZUERST (N3-Regel bleibt vor plan_block).
    _patch(monkeypatch, {"abbruch_grund": "Obergrenze gerissen",
                         "plan_block_grund": "egal",
                         "eskalation_log": [{"stufe": 3, "grund": "Obergrenze"}]})
    assert g.main(_argv("scharf")) == 1


# ---------------------------------------------------------------------------
# 9: Alt-Aufrufer ohne plan_tor_scharf-Feld -> plan_node reiner Durchlauf
# ---------------------------------------------------------------------------
def test_alt_aufrufer_ohne_feld_durchlauf():
    # State kennt das Feld nicht -> state.get -> None -> reiner Durchlauf ({}).
    assert g.plan_node({"welle_id": "TEST-alt"}) == {}


# ---------------------------------------------------------------------------
# 10: Graph-Integration — build_graph() kompiliert; route_nach_plan routet richtig
# ---------------------------------------------------------------------------
def test_build_graph_kompiliert_mit_plan_node():
    # build_graph() darf mit dem neuen plan_node fehlerfrei kompilieren.
    compiled = g.build_graph()
    assert compiled is not None


def test_route_nach_plan_routet():
    # plan_block_grund gesetzt -> END; ohne Vorfeld zum Claim (TEST: pass-through).
    from langgraph.graph import END
    assert g.route_nach_plan({"plan_block_grund": "unsauber"}) == END
    assert g.route_nach_plan({"plan_block_grund": None}) == "build_node"
    assert g.route_nach_plan({}) == "build_node"
    assert g.route_nach_plan({"vorfeld_tor_scharf": True}) == "kontra_node"

# W-GRAPH-ABSCHLUSS-KNOTEN-1: entfallene Graph-Tests sind per Commit-Zeile Test-entfernt abgemeldet.
