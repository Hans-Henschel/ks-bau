#!/usr/bin/env python3
"""E23 T5 (#3646): Transport der `Rückverfolgung:`-Zeilen in den Audit-Prüfstoff.

`_auftrag_mit_diff()` und `pruefen_node()` in `scripts/graph_prototype_w_graph2.py`.
Die Einheits-Tests laufen auf einem Wegwerf-Repo (echtes `git`); die Knoten-Tests
treiben den echten `pruefen_node()` mit ersetztem `subprocess.run` (Muster
`_lauf_pruefen()` in `tests/test_graph_pflege01_e3_beispiele.py`): `git` liefert
einen festen Diff, der `gegencheck`-Aufruf wird abgefangen und die Datei hinter
`--prompt-file` gelesen. Kein Modell-Aufruf. Das Modul steht in
`_E3_OHNE_FAKE_MODULE` (tests/conftest.py), sonst prüfte der Knoten-Test den Fake.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts"))

import brief_preflight as bp  # noqa: E402
import graph_prototype_w_graph2 as gp  # noqa: E402
import start_hilfe  # noqa: E402  (Fenster-Verbot)

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter=("die Einheits-Tests auf _auftrag_mit_diff() bauen ein echtes "
                          "Wegwerf-Git-Repo (git als Kindprozess), damit der echte Diff "
                          "entsteht; die Knoten-Tests fangen git und den gegencheck-Aufruf ab"),
    zustaendig="E23 #3646",
)

ZEILE_A = "Rückverfolgung: test_a | Plan Abschnitt 1 | „a liefert jedes Element einmal.“"
ZEILE_B = "Rückverfolgung: test_b | Plan Abschnitt 2 | „b summiert nur positive Zahlen.“"
AUFTRAG_MIT = ("# Bau-Auftrag\n\n## Was du tun sollst\nBaue es.\n\n%s\n%s\n"
               % (ZEILE_A, ZEILE_B))
AUFTRAG_ENTFAELLT = ("# Bau-Auftrag\n\nRückverfolgung: entfällt, weil kein neuer Test "
                     "geplant ist.\n")
DIFF = ("diff --git a/kern.py b/kern.py\n"
        "--- a/kern.py\n+++ b/kern.py\n@@ -1 +1 @@\n-x = 1\n+DIFF-INHALT\n")


def _git_ausgabe(cmd):
    """Inventar und Patch beschreiben dieselbe Datei, ohne Git-Aufruf."""
    if "--raw" in cmd and "--numstat" in cmd and "-z" in cmd:
        return ":100644 100644 1111111 2222222 M\0kern.py\0" + "1\t1\tkern.py\0"
    return DIFF


def _git(wurzel, *args):
    env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t.invalid",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t.invalid")
    subprocess.run(["git", "-C", str(wurzel), *args], check=True, capture_output=True, env=env,
                   **start_hilfe.verborgen_kwargs())


def _wegwerf_repo(tmp_path):
    """Repo mit Basis `origin/main` und einem Zweig-Commit, der einen neuen Test trägt."""
    wurzel = tmp_path / "repo"
    wurzel.mkdir()
    _git(wurzel, "init", "-q")
    (wurzel / "kern.py").write_text("x = 1\n", encoding="utf-8")
    _git(wurzel, "add", "-A")
    _git(wurzel, "commit", "-q", "-m", "basis")
    _git(wurzel, "update-ref", "refs/remotes/origin/main", "HEAD")
    (wurzel / "test_neu.py").write_text("def test_a():\n    assert True\n", encoding="utf-8")
    _git(wurzel, "add", "-A")
    _git(wurzel, "commit", "-q", "-m", "neu")
    return wurzel


def _dateien(tmp_path, auftrag_text):
    prompt = tmp_path / "pruef_prompt.md"
    prompt.write_text("PRUEFTEXT\n", encoding="utf-8")
    task = tmp_path / "task.md"
    task.write_text(auftrag_text, encoding="utf-8")
    return prompt, task


def _lese_und_loesche(pfad):
    text = Path(pfad).read_text(encoding="utf-8")
    Path(pfad).unlink()
    return text


def test_audit_pruefstoff_traegt_rueckverfolgung_aus_build_task_file(tmp_path):
    wurzel = _wegwerf_repo(tmp_path)
    prompt, task = _dateien(tmp_path, AUFTRAG_MIT)
    block = gp.rueckverfolgung_block({"build_task_file": str(task)})
    pfad = gp._auftrag_mit_diff(str(prompt), str(wurzel), "", block)
    stoff = _lese_und_loesche(pfad)
    assert stoff.startswith("PRUEFTEXT")
    assert "test_neu.py" in stoff                       # der echte Diff steht darin
    assert bp.RUECKVERFOLGUNG_BLOCK_UEBERSCHRIFT in stoff
    assert ZEILE_A in stoff and ZEILE_B in stoff
    assert "„a liefert jedes Element einmal.“" in stoff


def test_audit_pruefstoff_ohne_rueckverfolgung_hat_keinen_block(tmp_path):
    wurzel = _wegwerf_repo(tmp_path)
    for text in (AUFTRAG_ENTFAELLT, "# Auftrag\n\nTestliste: nur Freitext ohne Test-ID\n",
                 "# Auftrag\n\nRückverfolgung:\nRückverfolgung: Freitext | ohne Satz\n"):
        prompt, task = _dateien(tmp_path, text)
        block = gp.rueckverfolgung_block({"build_task_file": str(task)})
        assert block == "", text
        stoff = _lese_und_loesche(gp._auftrag_mit_diff(str(prompt), str(wurzel), "", block))
        assert bp.RUECKVERFOLGUNG_BLOCK_UEBERSCHRIFT not in stoff
        assert "Rückverfolgung:" not in stoff
        assert "test_neu.py" in stoff


def _lauf_knoten(monkeypatch, tmp_path, task_text, task_schluessel="datei"):
    """Echter `pruefen_node()`; liefert (cmd, Prüfstoff, den der abgefangene Aufruf las).

    task_schluessel: "datei" (Datei mit `task_text`) · "fehlt" (Schlüssel fehlt) ·
    "keine_datei" (Pfad ohne Datei).
    """
    prompt = tmp_path / "auftrag.md"
    prompt.write_text("AUFTRAG", encoding="utf-8")
    gesehen = {}

    def fake_run(cmd, **kw):
        if cmd[0] == "git":
            # #5815: Git-Grenze liefert ohne text=True Bytes; Zusicherungen bleiben gleich.
            ausgabe = _git_ausgabe(cmd)
            if not kw.get("text"):
                return subprocess.CompletedProcess(cmd, 0, ausgabe.encode("utf-8"), b"")
            return subprocess.CompletedProcess(cmd, 0, ausgabe, "")
        gesehen["cmd"] = list(cmd)
        gesehen["stoff"] = Path(cmd[cmd.index("--prompt-file") + 1]).read_text(encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "{}", "")

    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(gp.subprocess, "run", fake_run)
    state = {"welle_id": "W-X", "native": "x", "prompt_file": str(prompt),
             "workspace_root": str(tmp_path), "plan_docs": []}
    if task_schluessel == "datei":
        task = tmp_path / "task.md"
        task.write_text(task_text, encoding="utf-8")
        state["build_task_file"] = str(task)
    elif task_schluessel == "keine_datei":
        state["build_task_file"] = str(tmp_path / "gibt_es_nicht.md")
    gp.pruefen_node(state)
    return gesehen["cmd"], gesehen["stoff"]


def _ohne_pfad(cmd):
    """argv ohne den je Lauf neuen Temp-Pfad hinter `--prompt-file`."""
    i = cmd.index("--prompt-file")
    return cmd[:i + 1] + cmd[i + 2:]


def test_pruefen_node_reicht_build_task_file_rueckverfolgung_in_den_pruefstoff(monkeypatch, tmp_path):
    _, stoff = _lauf_knoten(monkeypatch, tmp_path, AUFTRAG_MIT)
    assert stoff.startswith("AUFTRAG")
    assert DIFF.strip() in stoff
    assert bp.RUECKVERFOLGUNG_BLOCK_UEBERSCHRIFT in stoff
    assert ZEILE_A in stoff and ZEILE_B in stoff


def test_pruefen_node_setzt_schalter_nur_wenn_block_angehaengt(monkeypatch, tmp_path):
    cmd_mit, stoff_mit = _lauf_knoten(monkeypatch, tmp_path, AUFTRAG_MIT)
    assert "--mit-rueckverfolgung" in cmd_mit
    assert bp.RUECKVERFOLGUNG_BLOCK_UEBERSCHRIFT in stoff_mit
    for text in (AUFTRAG_ENTFAELLT, "# Auftrag ohne Zeilen\n"):
        cmd_ohne, stoff_ohne = _lauf_knoten(monkeypatch, tmp_path, text)
        assert "--mit-rueckverfolgung" not in cmd_ohne
        assert bp.RUECKVERFOLGUNG_BLOCK_UEBERSCHRIFT not in stoff_ohne


def test_pruefen_node_ohne_build_task_file_schluessel_gibt_keinen_block(monkeypatch, tmp_path):
    cmd, stoff = _lauf_knoten(monkeypatch, tmp_path, None, task_schluessel="fehlt")
    assert "--mit-rueckverfolgung" not in cmd
    assert bp.RUECKVERFOLGUNG_BLOCK_UEBERSCHRIFT not in stoff
    assert stoff.startswith("AUFTRAG") and DIFF.strip() in stoff


def test_pruefen_node_build_task_file_nicht_vorhanden_gibt_keinen_block(monkeypatch, tmp_path):
    cmd, stoff = _lauf_knoten(monkeypatch, tmp_path, None, task_schluessel="keine_datei")
    assert "--mit-rueckverfolgung" not in cmd
    assert bp.RUECKVERFOLGUNG_BLOCK_UEBERSCHRIFT not in stoff
    assert stoff.startswith("AUFTRAG") and DIFF.strip() in stoff


def test_pruefen_node_ohne_rueckverfolgung_im_build_task_file_gleicher_pruefstoff_wie_vorher(monkeypatch, tmp_path):
    cmd_ref, stoff_ref = _lauf_knoten(monkeypatch, tmp_path, None, task_schluessel="fehlt")
    for text in (AUFTRAG_ENTFAELLT, "# Auftrag\n\nTestliste: Freitext ohne Test-ID\n"):
        cmd, stoff = _lauf_knoten(monkeypatch, tmp_path, text)
        assert stoff == stoff_ref
        assert _ohne_pfad(cmd) == _ohne_pfad(cmd_ref)
