#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests zur Zeilenpufferung von scripts/welle_merge.py (B10a, SYS-PUBLISHLOCK-01 W4).

Die G-Deadline, der Board-Melder und der Publish-Kandidat (SYS-PUBLISHLOCK-01 W1)
sind mit W-ABBAU-4C entfernt, ebenso ihre Tests. Es bleibt: `import welle_merge`
setzt line_buffering=True, damit die Lebenszeichen von `pr_landen` unter
Mitschnitt sofort ankommen.

Lauffaehig:  python -m pytest tests/test_welle_merge_publish_deadline.py -q
"""

from __future__ import annotations

import os
import subprocess
import sys
import pytest  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="die Zeilenpufferung gilt nur unter einer echten Pipe eines Kindprozesses; ein Import im selben Prozess zeigte sie nicht",
    zustaendig="SYS-SCHLANK-01",
)

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _scripts_dir() -> str:
    return os.path.join(_REPO, "scripts")


def test_b10a_import_setzt_line_buffering_unter_pipe():
    """(B) Modul-Test: nach `import welle_merge` unter stdout=PIPE ist
    sys.stdout.line_buffering True (und stderr ebenso) — reconfigure steht auf
    Modul-Ebene und wirkt prozessweit."""
    code = (
        "import sys\n"
        f"sys.path.insert(0, r'{_scripts_dir()}')\n"
        "import welle_merge\n"
        "print('stdout_lb', sys.stdout.line_buffering)\n"
        "sys.stderr.write('stderr_lb %s\\n' % sys.stderr.line_buffering)\n"
    )
    r = subprocess.run([sys.executable, "-c", code], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, text=True, encoding="utf-8",
                       timeout=60)
    assert r.returncode == 0, r.stderr
    assert "stdout_lb True" in r.stdout
    assert "stderr_lb True" in r.stderr


@pytest.mark.parametrize("text", ["x" * 40_000, ""], ids=["lang", "titel-ersatz"])
def test_pr_create_body_ueber_stdin(monkeypatch, tmp_path, text):
    """Echter pr_landen/_gh-Pfad; nur Git, Schloss und Fremdprozess sind ersetzt."""
    from contextlib import nullcontext
    monkeypatch.syspath_prepend(_scripts_dir())
    import welle_merge as wm

    monkeypatch.setattr(wm, "_current_branch", lambda *_: "main")
    monkeypatch.setattr(wm, "_oid", lambda *_: "basis")
    monkeypatch.setattr(wm, "_zweig_schloss", lambda *_: nullcontext())
    monkeypatch.setattr(wm, "_gh_pr_lesen", lambda *_: None)
    monkeypatch.setattr(wm, "_gh_befehl", lambda: ["gh"])
    monkeypatch.setattr(wm, "_git", lambda args: subprocess.CompletedProcess(
        args, int("merge-base" in args and "kopf" in args), "", ""))
    aufrufe = []

    def run(args, **kwargs):
        aufrufe.append((args, kwargs))
        return subprocess.CompletedProcess(args, 1, "", "Test-Stopp")

    monkeypatch.setattr(wm.subprocess, "run", run)
    result = wm.pr_landen(str(tmp_path), str(tmp_path), "zweig", "kopf", titel="Titel", text=text)
    assert result.status == "BLOCKED" and result.message == "gh pr create gescheitert: Test-Stopp"
    assert len(aufrufe) == 1
    args, kwargs = aufrufe[0]
    assert args == ["gh", "pr", "create", "--base", "main", "--head", "zweig",
                    "--title", "Titel", "--body-file", "-"]
    assert kwargs["input"] == (text or "Titel")


def test_pr_comment_body_ueber_stdin(monkeypatch, tmp_path):
    """Auch kurze Kommentare nutzen den zentralen stdin-Weg, ohne gh-Start."""
    monkeypatch.syspath_prepend(_scripts_dir())
    import welle_merge as wm

    monkeypatch.setattr(wm, "_gh_befehl", lambda: ["gh"])
    aufrufe = []
    monkeypatch.setattr(wm.subprocess, "run", lambda args, **kwargs: aufrufe.append((args, kwargs)))
    args = ["pr", "comment", "3616", "--body", "kurz"]
    wm._gh(args, str(tmp_path))
    assert aufrufe[0][0] == ["gh", "pr", "comment", "3616", "--body-file", "-"]
    assert aufrufe[0][1]["input"] == "kurz"
    assert args == ["pr", "comment", "3616", "--body", "kurz"]
