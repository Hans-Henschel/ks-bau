"""Ticket #1528: build_node setzt Marke und Meldung (Attrappen, kein Netz)."""
import subprocess
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import graph_prototype_w_graph2 as gp  # noqa: E402


def _state(**kw):
    st = dict(welle_id="ticket-1528", set_id="ticket-1528", native="claude",
              build_cli="opencode", build_model="m", build_task_file="t.md",
              build_out_dir="out", bau_commits=2)
    st.update(kw)
    return st


def _lauf(monkeypatch, state, rc, stdout):
    # W8-E2: die Modell-Liste kommt aus der Attrappe, nie aus einem echten `opencode models`-Start.
    import model_registry
    monkeypatch.setattr(model_registry, "_lauf_opencode_models", lambda runner=None: "opencode/m\n")
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(
        gp.subprocess, "run",
        lambda cmd, **kw: subprocess.CompletedProcess(cmd, rc, stdout, ""))
    monkeypatch.setattr(gp, "_current_head_sha", lambda *a: "abc")
    return gp.build_node(state)


def test_build_node_setzt_bau_commits_vor_runde(monkeypatch):
    up = _lauf(monkeypatch, _state(), 0, "")
    assert up["bau_commits_vor_runde"] == 2


def test_build_node_meldung_aus_letzter_stdout_zeile(monkeypatch):
    up = _lauf(monkeypatch, _state(), 3,
               'vorab\n{"gemeldet": [], "meldung": "nichts zu aendern"}\n')
    assert up["bau_meldung"] == "nichts zu aendern"


def test_build_node_unlesbares_stdout_ist_keine_meldung(monkeypatch):
    up = _lauf(monkeypatch, _state(), 3, "kein json")
    assert not up.get("bau_meldung")


def test_build_node_setzt_alte_meldung_zurueck(monkeypatch):
    up = _lauf(monkeypatch, _state(bau_meldung="alt"), 0, "")
    assert up["bau_meldung"] is None


def test_build_node_transportiert_adapter_abbruch_aus_letzter_zeile(monkeypatch):
    up = _lauf(monkeypatch, _state(), 1,
               'vorab\n{"adapter_exit": 1, "abbruch_grund": "still"}\n\n')
    assert up["bau_adapter_abbruch"] == "still"
    assert up["build_returncode"] == 1


def test_build_node_loescht_alten_adapter_abbruch_bei_ungueltiger_zeile(monkeypatch):
    for stdout in ("", "kein json", "[]", '{"abbruch_grund": 1}', '{}'):
        up = _lauf(monkeypatch, _state(bau_adapter_abbruch="still"), 1, stdout)
        assert up["bau_adapter_abbruch"] is None


def test_build_node_exit3_transportiert_meldung_aber_keinen_adapter_abbruch(monkeypatch):
    up = _lauf(monkeypatch, _state(bau_adapter_abbruch="still"), 3,
               '{"meldung": "keine Dateien", "abbruch_grund": "still"}')
    assert up["bau_meldung"] == "keine Dateien"
    assert up["bau_adapter_abbruch"] is None


def test_build_node_umfang_einmal_je_erfolg_nicht_bei_fehler(monkeypatch, tmp_path):
    import bau_umfang
    messungen, nachtraege = [], []
    snapshot = {"erststand": {"a.py": "vorher"}}
    monkeypatch.setattr(bau_umfang, "vorher", lambda *a: snapshot)
    monkeypatch.setattr(bau_umfang, "messen", lambda *a, **k: messungen.append((a, k)) or {"leerfall": False})
    monkeypatch.setattr(bau_umfang, "nachtragen", lambda *a, **k: nachtraege.append((a, k)))
    monkeypatch.setattr(gp, "_bau_start_stand", lambda *a: {})
    brief = tmp_path / "brief.md"
    brief.write_text("<!-- reno:dateien -->\n- a.py\n<!-- /reno:dateien -->", encoding="utf-8")
    monkeypatch.setattr(gp, "_pfad_fingerabdruck", lambda *a: "vorher")
    state = _state(workspace_root=str(tmp_path), build_task_file=str(brief))
    up1 = _lauf(monkeypatch, state, 1, "")
    assert not messungen and not nachtraege
    assert up1["umfang_erststand"] == snapshot["erststand"]
    state.update(up1)
    up2 = _lauf(monkeypatch, state, 0, "")
    assert len(messungen) == len(nachtraege) == 1
    assert messungen[0][0][3] is state["umfang_erststand"]
    assert "umfang_erststand" not in up2
    assert nachtraege[0][1]["t0"].tzinfo is not None
    assert up2["build_returncode"] == 0


def test_build_node_messfehler_aendert_bau_exit_nie(monkeypatch, capsys):
    import bau_umfang
    def kaputt(*a, **k):
        raise RuntimeError("Messung kaputt")
    monkeypatch.setattr(bau_umfang, "vorher", kaputt)
    monkeypatch.setattr(bau_umfang, "messen", kaputt)
    up = _lauf(monkeypatch, _state(), 0, "")
    assert up["build_returncode"] == 0
    assert "[UMFANG] nicht gemessen: Messung kaputt" in capsys.readouterr().err
