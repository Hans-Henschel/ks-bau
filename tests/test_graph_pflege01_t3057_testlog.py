#!/usr/bin/env python3
"""Ticket #3057: das Test-Tor schreibt bei rotem pytest die Fehlerzeilen ins Lauf-Log."""
import types

import graph_prototype_w_graph2 as g
import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="geprueft wird der echte pytest-Aufruf ueber die Prozessgrenze (ein echter Kindprozess)",
    zustaendig="Ticket #3057",
)

KOPF = "[TEST] ⛔ pytest rot (returncode={}) — Fehlerzeilen:"


@pytest.fixture(autouse=True)
def _ohne_tor_und_git(monkeypatch):
    monkeypatch.setattr(g, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(g, "_current_head_sha", lambda p: "abc")


def _lauf(monkeypatch, capsys, returncode, stdout="", stderr=""):
    """Faehrt `test_node` gegen eine pytest-Attrappe; Rueckgabe und stderr."""
    ergebnis = types.SimpleNamespace(returncode=returncode, stdout=stdout,
                                     stderr=stderr)
    monkeypatch.setattr(g.subprocess, "run", lambda cmd, **kw: ergebnis)
    rueck = g.test_node({"welle_id": "TEST-T3057", "test_path": "tests"})
    return rueck, capsys.readouterr().err


def _block(err):
    """Die Zeilen ab der Kopfzeile."""
    zeilen = err.splitlines()
    start = next(i for i, z in enumerate(zeilen) if z.startswith("[TEST] ⛔"))
    return zeilen[start:]


def test_rot_mit_failed_zeile(monkeypatch, capsys):
    zeile = "FAILED tests/a.py::test_x - assert 1 == 2"
    _, err = _lauf(monkeypatch, capsys, 1, stdout=f"x\n{zeile}\ny\n")
    assert _block(err) == [KOPF.format(1), zeile]
    assert err.endswith("\n")


def test_error_zeile_aus_stderr(monkeypatch, capsys):
    _, err = _lauf(monkeypatch, capsys, 2, stderr="ERROR tests/b.py\n")
    assert KOPF.format(2) in err
    assert "ERROR tests/b.py" in _block(err)


def test_sammelfehler_nennt_alle_ursachen(monkeypatch, capsys):
    e1 = "E   ModuleNotFoundError: No module named 'x1'"
    e2 = "E   ModuleNotFoundError: No module named 'x2'"
    stdout = "\n".join(
        [e1] + [f"fuell-{i}" for i in range(25)]
        + [e2, "ERROR tests/b1.py", "ERROR tests/b2.py"])
    _, err = _lauf(monkeypatch, capsys, 2, stdout=stdout)
    assert _block(err) == [
        KOPF.format(2), "ERROR tests/b1.py", "ERROR tests/b2.py",
        "(Ursache aus dem Bericht, E-Zeilen, höchstens 30:)", e1, e2]


def test_obergrenze_der_ursachen_zeilen(monkeypatch, capsys):
    stdout = "\n".join([f"E   ursache-{i}" for i in range(1, 41)]
                       + ["ERROR tests/b.py"])
    _, err = _lauf(monkeypatch, capsys, 2, stdout=stdout)
    block = _block(err)
    assert [z for z in block if z.startswith("E ")] == [
        f"E   ursache-{i}" for i in range(1, 31)]
    assert "... und 10 weitere E-Zeilen (nicht gedruckt, Obergrenze 30)" in block


def test_rueckfall_ohne_failed_oder_error(monkeypatch, capsys):
    stdout = "\n\n".join(f"zeile-{i}" for i in range(1, 16))
    stderr = "\n\n".join(f"zeile-{i}" for i in range(16, 31))
    _, err = _lauf(monkeypatch, capsys, 5, stdout=stdout, stderr=stderr)
    assert _block(err) == [
        KOPF.format(5),
        "(keine FAILED/ERROR-Zeile; letzte 20 nicht-leere Zeilen:)",
        *[f"zeile-{i}" for i in range(11, 31)]]


def test_error_mit_doppelpunkt_loest_den_rueckfall_aus(monkeypatch, capsys):
    zeile = "ERROR: file or directory not found: gibtsnicht"
    _, err = _lauf(monkeypatch, capsys, 4, stderr=zeile + "\n")
    assert _block(err) == [
        KOPF.format(4),
        "(keine FAILED/ERROR-Zeile; letzte 1 nicht-leere Zeilen:)",
        zeile]


def test_obergrenze_der_fehler_zeilen(monkeypatch, capsys):
    fehler = [f"FAILED tests/a.py::test_{i} - boom" for i in range(1, 61)]
    _, err = _lauf(monkeypatch, capsys, 1, stdout="\n".join(fehler))
    assert _block(err) == [
        KOPF.format(1), *fehler[:g.TEST_LOG_FEHLER_MAX],
        "... und 10 weitere FAILED/ERROR-Zeilen (nicht gedruckt, Obergrenze 50)"]


def test_gruen_bleibt_stumm(monkeypatch, capsys):
    _, err = _lauf(monkeypatch, capsys, 0,
                   stdout="FAILED steht nur im Text\n1 passed\n")
    assert "[TEST] ⛔" not in err
    assert "FAILED" not in err


def test_fingerabdruck_und_rueckgabe_unveraendert(monkeypatch, capsys):
    stdout = "\n".join(
        [f"  zeile-{i}  " for i in range(1, 8)]
        + ["FAILED tests/a.py::test_x - boom", ""])
    rueck, _ = _lauf(monkeypatch, capsys, 1, stdout=stdout,
                     stderr="ERROR tests/b.py\naus-stderr\n")
    assert rueck["test_output_tail"] == [
        "zeile-4", "zeile-5", "zeile-6", "zeile-7",
        "FAILED tests/a.py::test_x - boom"]
    # V7: E2 verlangt das additive Feld; Schluesselmenge bleibt exakt, Wert leer.
    assert rueck["test_fremd_rot"] == []
    assert set(rueck) == {
        "test_fremd_rot",
        "test_returncode", "test_commit_sha", "test_output_tail", "rot_tor_exit",
        "test_gelaufen_anzahl", "test_uebersprungen_anzahl",
        "test_beleg_art", "letzte_quelle", "test_rot_namen", "test_rot_block"}
    # #4779 W-FIX-2: eindeutige IDs aus FAILED-/ERROR-Zeilen (stdout dann stderr),
    # Text nach " - " abgeschnitten; stderr "ERROR tests/b.py" -> "tests/b.py".
    assert rueck["test_rot_namen"] == ["tests/a.py::test_x", "tests/b.py"]
    assert rueck["rot_tor_exit"] is None  # pytest schon rot: kein Rot-Beleg-Aufruf


def test_echter_pytest_lauf(monkeypatch, capsys, tmp_path):
    (tmp_path / "test_rot.py").write_text(
        "def test_rot():\n    assert 1 == 2\n", encoding="utf-8")
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    rueck = g.test_node({"welle_id": "TEST-T3057", "test_path": "test_rot.py",
                         "workspace_root": str(tmp_path)})
    err = capsys.readouterr().err
    assert rueck["test_returncode"] == 1
    assert "FAILED test_rot.py::test_rot" in err


def test_konstanten():
    assert g.TEST_LOG_FEHLER_MAX == 50
    assert g.TEST_LOG_URSACHE_MAX == 30
    assert g.TEST_LOG_REST_ZEILEN == 20
    assert g.TEST_TAIL_ZEILEN == 5
