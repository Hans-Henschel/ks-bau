"""#3236: zentrale Test-Isolation, ohne das echte Tor abzuschalten.

Naechster Test: test_rot_tor.test_checker_exit_and_merge_base_contract.
Nur diese Tests erkennen eine fehlende zentrale Attrappe bzw. ein ignoriertes
rot_tor_echt; der Nachbar prueft stattdessen den Pruefer-Vertrag selbst.
"""

import pytest

import rot_tor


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


@pytest.mark.rot_tor_echt
def test_marke_laesst_echte_funktion_aktiv(monkeypatch):
    def git_fehlt(*args):
        raise FileNotFoundError("Git absichtlich nicht verfuegbar")

    # Nur die externe Prozessgrenze ersetzen, nicht die gepruefte Tor-Funktion.
    monkeypatch.setattr(rot_tor, "_run", git_fehlt)
    code, message = rot_tor.rot_tor_pruefen("kein-repo", "base", "head")
    assert code == 3
    assert "Git absichtlich nicht verfuegbar" in message
