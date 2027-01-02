"""Independent C5 examples; Soll: C5 plan:60-62, never current implementation.
Real build entry point, format prompt, parsers and diagnostics; fake external edges.
"""
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess

import pytest


@pytest.fixture
def bau(tmp_path, monkeypatch):
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    monkeypatch.syspath_prepend(str(scripts))
    spec = importlib.util.spec_from_file_location("c5_build_under_test", scripts / "build.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # Documented fake-CLI mode: no live registry or model approval-card access.
    monkeypatch.setenv("KS_FAKE_CLI", "c5-controlled-adapter")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(module, "_rohausgabe_pfad",
                        lambda stempel=None: tmp_path / "raw_output.txt")

    # Beim ersten Laden ruft wurzeln Git auf; das gehoert nicht zum geprueften Ablauf.
    importlib.import_module("scripts.wurzeln")

    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected external process/network/adapter call")

    monkeypatch.setattr(module, "run_adapter", forbidden)
    # SYS-FIXDIENST-01 (#4768): der Kern-Wächter liest die Git-Config des Ziels mit einem eigenen Git-Start.
    # Dieser Test sperrt jeden externen Prozess ausser dem einen erwarteten `git status`; der Wächter ist
    # hier ersetzt, seine Pruefung deckt tests/test_build_core_worktree_waechter.py ab.
    monkeypatch.setattr(module, "_kern_waechter_anlegen", lambda ziel: None)
    monkeypatch.setattr(subprocess, "run", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    return module


def _lauf(bau, tmp_path, monkeypatch, capsys, raw, git_rc, git_text, write_files):
    work = tmp_path / "work"
    work.mkdir()
    task = tmp_path / "task.txt"
    task_text = f"Schreibe nur a.py und b.md im eigenen Arbeitsordner {work}."
    task.write_text(task_text, encoding="utf-8")
    calls = []
    git_calls = []

    class git:
        # Mock OS/Git, not its real classification or the diagnosis. Since
        # W-TESTGATE-LASTSICHT-1 R1 git starts through the Popen start seam
        # (lastsicht.run); same answer, Popen contract.
        def __init__(self, argv, **kwargs):
            expected = ["git", "-C", os.path.realpath(work), "status",
                        "--porcelain", "--ignored", "--", os.path.realpath(work)]
            assert argv == expected, "Git evidence must be scoped to the actual output directory"
            git_calls.append(argv)
            self.args, self.returncode, self.pid = argv, None, 0

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def communicate(self, input=None, timeout=None):
            self.returncode = git_rc
            return git_text, "synthetic git unavailable"

        def poll(self):
            return self.returncode

        def kill(self):
            pass

    def adapter(cli, model, prompt_file, timeout, effort, **kwargs):
        assert cli == "opencode" and model == "synthetic/c5"
        assert kwargs["workspace_root"] == str(work)
        prompt = Path(prompt_file).read_text(encoding="utf-8")
        assert prompt.startswith(task_text)
        assert f"Schreibe die Dateien selbst nach: {work}" in prompt
        assert f"Pfade IMMER relativ zu {work}" in prompt
        inner = prompt.split("<<<KS_BUILD_BEGIN>>>", 1)[1].split("<<<KS_BUILD_END>>>", 1)[0]
        exemplar = json.loads(inner)
        assert exemplar["files"] == [{"path": "relativer/pfad.py"}]
        assert "optional" in prompt and '"bericht"' in prompt
        calls.append(prompt)
        if write_files:
            (work / "a.py").write_text("VALUE = 1\n", encoding="utf-8")
            (work / "b.md").write_text("# Controlled fake result\n", encoding="utf-8")
        return {"adapter_exit": 0, "returncode": 0, "raw_output": raw,
                "error": "", "run_status": "ok", "cli": cli, "model": model}

    monkeypatch.setattr(subprocess, "Popen", git)
    monkeypatch.setattr(bau, "run_adapter", adapter)
    rc = bau.main(["--cli", "opencode", "--model", "synthetic/c5",
                   "--task-file", str(task), "--out-dir", str(work),
                   "--workspace-root", str(work)])
    captured = capsys.readouterr()
    assert len(calls) == 1
    assert git_calls, "No directory-scoped Git evidence was requested"
    return rc, captured, work


@pytest.mark.parametrize("bericht", [None, 'Gueltiger Bericht: "fertig".\nZweite Zeile.'],
                         ids=["ohne_bericht", "mit_maskiertem_bericht"])
def test_beispiel_1_gemeinsamer_ort_und_pfadquittung(bau, tmp_path, monkeypatch, capsys, bericht):
    payload = {"files": [{"path": "a.py"}, {"path": "b.md"}]}
    if bericht is not None:
        payload["bericht"] = bericht
    raw = "<<<KS_BUILD_BEGIN>>>" + json.dumps(payload) + "<<<KS_BUILD_END>>>"
    rc, output, work = _lauf(bau, tmp_path, monkeypatch, capsys, raw, 0, "", True)
    assert rc == 0, output.err
    assert json.loads(output.out)["gemeldet"] == payload["files"]
    assert (work / "a.py").read_text(encoding="utf-8") == "VALUE = 1\n"
    assert (work / "b.md").read_text(encoding="utf-8") == "# Controlled fake result\n"
    assert "2 Datei(en) gemeldet" in output.err
    if bericht is not None:
        assert 'Gueltiger Bericht: "fertig".' in output.err
        assert "Zweite Zeile." in output.err


@pytest.mark.parametrize("git_rc,git_text", [(128, ""), (0, "?? a.py\n")],
                         ids=["nicht_pruefbar", "sichtbare_datei"])
def test_beispiel_2_stringliste_schemafehler_nicht_fehlend(
        bau, tmp_path, monkeypatch, capsys, git_rc, git_text):
    raw = '<<<KS_BUILD_BEGIN>>>{"files":["a.py","b.md"]}<<<KS_BUILD_END>>>'
    rc, output, work = _lauf(bau, tmp_path, monkeypatch, capsys, raw,
                             git_rc, git_text, False)
    assert rc == 3, output.err
    assert output.out == "", "Malformed receipt must not produce a success report"
    assert "files[0]" in output.err and "path" in output.err
    assert "Envelope-JSON nicht parsbar" not in output.err
    saved = (tmp_path / "raw_output.txt").read_text(encoding="utf-8")
    assert raw in saved and "files[0]" in saved and "path" in saved
    if git_rc != 0:
        assert "NICHT pruefbar" in output.err and "UNBESTAETIGT" in output.err
        assert "git zeigt KEINE Aenderung" not in output.err
        assert "hat NICHTS geschrieben" not in output.err
        assert "zeigt Dateien" not in output.err
    else:
        assert "zeigt Dateien" in output.err and "unter --out-dir" in output.err
        assert "?? a.py" in output.err
        assert "hat NICHTS geschrieben" not in output.err
    assert not (work / "a.py").exists()  # Synthetic Git status is not attribution to this run.
    assert "Envelope fehlt" not in output.err, output.err


def test_beispiel_3_jsonbruch_keine_reparatur_kein_schreiblosigkeitsbeweis(
        bau, tmp_path, monkeypatch, capsys):
    raw = ('<<<KS_BUILD_BEGIN>>>{"files":[{"path":"a.py"},{"path":"b.md"}],'
           '"bericht":"Auch offen" bleibt ein Punkt"}<<<KS_BUILD_END>>>')
    rc, output, work = _lauf(bau, tmp_path, monkeypatch, capsys, raw, 128, "", True)
    assert rc == 3, output.err
    assert output.out == "", "No repair into an accepted receipt"
    assert "Envelope-JSON nicht parsbar" in output.err
    assert "Expecting ',' delimiter" in output.err
    assert "files[0] fehlt" not in output.err
    assert "NICHT pruefbar" in output.err and "UNBESTAETIGT" in output.err
    assert "git zeigt KEINE Aenderung" not in output.err
    assert "hat NICHTS geschrieben" not in output.err
    assert (work / "a.py").exists() and (work / "b.md").exists()
    saved = (tmp_path / "raw_output.txt").read_text(encoding="utf-8")
    assert saved.endswith(raw), "Original malformed JSON must remain unrepaired"
    assert "Envelope fehlt" not in output.err, output.err
