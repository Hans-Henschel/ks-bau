"""E13: Der Rundenbrief-Self-Check bekommt nur fuer Punkt 19 gueltige Papiere."""

from pathlib import Path
from subprocess import CompletedProcess


def test_self_check_uebergibt_nur_bauplan(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import graph_prototype_w_graph2 as g

    auftrag = tmp_path / "auftrag.md"
    auftrag.write_text("## Auftrag\nBau X.\n", encoding="utf-8")
    konzept = tmp_path / "KONZEPT_E13.md"
    bauplan = tmp_path / "BAUPLAN_E13.md"
    state = {
        "welle_id": "TEST-E13", "set_id": "ticket-2231",
        "build_cli": "opencode", "build_model": "m",
        "build_task_file": str(auftrag), "build_out_dir": str(tmp_path / "out"),
        "plan_docs": [str(konzept), str(bauplan)],
        "letzte_quelle": "pruefung",
        "pruefen_report": {"exit_code": 2, "findings": [{
            "cli": "opencode", "model": "m", "verdict": "NO-GO",
            "blockers": [], "raw_output": "1. Zeile 41: Test fehlt."}]},
        "e2_rueckkanal_scharf": True, "e2_maengel": [], "e2_task_file": None,
    }
    cmds = []

    def run(cmd, **kwargs):
        cmds.append([str(teil) for teil in cmd])
        assert "self-check" in cmd or any(str(t).endswith("build.py") for t in cmd)
        return CompletedProcess(cmd, 0, stdout="", stderr="")

    # Nur die Prozess-Grenze ersetzen; Ableitung und argv-Bau laufen echt.
    monkeypatch.setattr(g.subprocess, "run", run)
    monkeypatch.setattr(g, "_require_test_welle", lambda *a, **k: None)
    updates = g.build_node(state)

    assert updates["e2_task_file"] != state["build_task_file"]
    assert len(cmds) == 2, cmds
    preflight, build = cmds
    assert any("brief_preflight.py" in teil for teil in preflight)
    assert "self-check" in preflight
    plan_papiere = [preflight[i + 1] for i, teil in enumerate(preflight)
                    if teil == "--plan-papier"]
    assert plan_papiere == [str(bauplan)]
    assert str(konzept) not in preflight
    assert any(teil.endswith("build.py") for teil in build)
