"""#3236: zentrale Test-Isolation, ohne das echte Tor abzuschalten.

Naechster Test: test_rot_tor.test_checker_exit_and_merge_base_contract.
Nur diese Tests erkennen eine fehlende zentrale Attrappe bzw. ein ignoriertes
rot_tor_echt; der Nachbar prueft stattdessen den Pruefer-Vertrag selbst.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

import rot_tor
from scripts.start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter=("startet einen echten Kind-pytest; nur zwei Tests in einem "
                          "frischen Prozess zeigen die Aufbau- und Rueckbaureihenfolge der "
                          "conftest-Fixtures zwischen zwei Tests"),
    zustaendig="#5385",
)

_REPO = Path(__file__).resolve().parent.parent
# H6: grosszuegig, nur damit ein haengender Kind-pytest als roter Test endet.
_KIND_ZEITGRENZE_S = 300


def test_ablauf_tests_verwenden_zentrale_attrappe(capsys):
    assert rot_tor.rot_tor_pruefen("kein-repo", "base", "head") == (
        0, "Rot-Tor: im Test ersetzt")
    result = rot_tor.rot_tor_graph("kein-repo", "head", {
        "test_returncode": 0, "test_output_tail": [],
    })
    assert result["rot_tor_exit"] == 0
    assert "Rot-Tor: im Test ersetzt" in capsys.readouterr().err


def test_eigene_attrappe_hat_vorrang(monkeypatch):
    monkeypatch.setattr(rot_tor, "rot_tor_pruefen", lambda *a: (2, "kein neuer Test"))
    result = rot_tor.rot_tor_graph("kein-repo", "head", {
        "test_returncode": 0, "test_output_tail": [],
    })
    assert result["rot_tor_exit"] == 2
    assert result["test_returncode"] == 2
    monkeypatch.undo()
    assert rot_tor.rot_tor_pruefen("kein-repo", "base", "head") == (
        0, "Rot-Tor: im Test ersetzt")


def test_vorgaenger_ersetzt_tor_ohne_undo(monkeypatch):
    """Kind-Vorgaenger fuer test_attrappe_ohne_undo_bleibt_nicht_stehen (#5385).

    Ersetzt `rot_tor.rot_tor_pruefen` per monkeypatch und ruft bewusst kein
    `monkeypatch.undo()`: der Rueckbau allein durch pytest muss die zentrale
    Attrappe von `_rot_tor_isoliert` hinterlassen, nicht hier stehen lassen.
    """
    monkeypatch.setattr(rot_tor, "rot_tor_pruefen", lambda *a, **k: (2, "kein neuer Test"))
    assert rot_tor.rot_tor_pruefen("kein-repo", "base", "head") == (2, "kein neuer Test")


@pytest.mark.rot_tor_echt
def test_marke_laesst_echte_funktion_aktiv(monkeypatch):
    def git_fehlt(*args):
        raise FileNotFoundError("Git absichtlich nicht verfuegbar")

    # Nur die externe Prozessgrenze ersetzen, nicht die gepruefte Tor-Funktion.
    monkeypatch.setattr(rot_tor, "_run", git_fehlt)
    code, message = rot_tor.rot_tor_pruefen("kein-repo", "base", "head")
    assert code == 3
    assert "Git absichtlich nicht verfuegbar" in message


def test_attrappe_ohne_undo_bleibt_nicht_stehen(tmp_path):
    """#5385: ein Test, der `rot_tor_pruefen` per monkeypatch ohne undo() ersetzt, darf
    danach keinen Test mit der Marke rot_tor_echt vergiften.

    Grenzen: faengt die stehen gebliebene zentrale Attrappe nach einem Test mit
    eigener Ersetzung ohne undo(); faengt nicht Lecks anderer Module oder
    Fixtures (z. B. _e9_altwelt_eingaben). Der Kind-Lauf faehrt genau zwei Tests
    in dieser Reihenfolge: Vorgaenger, dann test_marke_laesst_echte_funktion_aktiv.
    """
    datei = Path(__file__).resolve().relative_to(_REPO).as_posix()
    knoten = [
        f"{datei}::{test_vorgaenger_ersetzt_tor_ohne_undo.__name__}",
        f"{datei}::{test_marke_laesst_echte_funktion_aktiv.__name__}",
    ]
    temp = tmp_path / "kind_temp"
    temp.mkdir()
    env = dict(os.environ)
    env.update({"TEMP": str(temp), "TMP": str(temp), "TMPDIR": str(temp)})
    lauf = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-p", "no:xdist",
         "-q", "--basetemp", str(tmp_path / "basetemp"), *knoten],
        cwd=str(_REPO), env=env, capture_output=True, text=True, encoding="utf-8",
        errors="replace", stdin=subprocess.DEVNULL, timeout=_KIND_ZEITGRENZE_S,
        **verborgen_kwargs(),
    )
    ausgabe = lauf.stdout + lauf.stderr
    assert lauf.returncode == 0, ausgabe
    assert "2 passed" in ausgabe, ausgabe
