# -*- coding: utf-8 -*-
"""Abnahme W-KSBAU-2 (#3544), Beispiel 2 mit einem ECHTEN Papier-Konsumenten.

Konsument: `scripts/befunde.py zeigen --akte ausfall` (liest die Befund-Akte ueber
`wurzeln.papier_basis`). Die Ort-Einstellung `KS_SYSTEM_ORT` zeigt auf einen
Wegwerf-Ort mit vorbereitetem Papier; das Werkzeug laeuft als Kindprozess.
Faengt: ein Werkzeug, das die Einstellung ignoriert und Papiere am Code-Ort liest.
Faengt nicht: alle uebrigen Konsumenten (die Messlatte deckt die Literale ab).
"""
import os
import subprocess
import sys

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 2 verlangt ein echtes Werkzeug im eigenen Prozess: die Papier-Wurzel wird beim Laden des Werkzeugs aus der Einstellung gelesen; eine Attrappe belegte den Konsumenten nicht",
    zustaendig="ticket-3544",
)

_HIER = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HIER)
_SCRIPTS = os.path.join(_REPO, "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

from start_hilfe import verborgen_kwargs  # noqa: E402

_AKTE_REL = ("docs", "befunde", "MEMO_Pruefer-Ausfaelle.md")


def _lauf(env_zusatz, cwd):
    env = {k: v for k, v in os.environ.items()
           if k not in ("KS_SYSTEM_ORT", "KS_PAPIER_ROOT", "KS_BEFUNDE_DIR")}
    env.update(env_zusatz)
    env["PYTHONIOENCODING"] = "utf-8"
    return subprocess.run(
        [sys.executable, "-B", os.path.join(_SCRIPTS, "befunde.py"),
         "zeigen", "--akte", "ausfall"],
        capture_output=True, text=True, encoding="utf-8", env=env, cwd=str(cwd),
        stdin=subprocess.DEVNULL, timeout=120, **verborgen_kwargs())


def _ort_mit_papier(tmp_path, name):
    akte = tmp_path / name / "Bau_System"
    akte = akte.joinpath(*_AKTE_REL)
    akte.parent.mkdir(parents=True)
    akte.write_text("# Papier-von-%s\n" % name, encoding="utf-8")
    return tmp_path / name


def test_befunde_liest_papier_am_ort_der_einstellung(tmp_path, monkeypatch):
    """Beispiel 2: Ort aendern -> das Werkzeug findet die Papiere dort."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    ohne_git = tmp_path / "arbeit"
    ohne_git.mkdir()
    texte = {}
    for name in ("ort1", "ort2"):
        ort = _ort_mit_papier(tmp_path, name)
        out = _lauf({"KS_SYSTEM_ORT": str(ort),
                     "GIT_CEILING_DIRECTORIES": str(tmp_path)}, ohne_git)
        assert out.returncode == 0, out.stderr
        assert "# Papier-von-%s" % name in out.stdout
        texte[name] = out.stdout
    assert texte["ort1"] != texte["ort2"]
    assert "Papier-von-ort2" not in texte["ort1"]


