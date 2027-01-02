"""Ticket #1528 (SYS-GRAPH-PFLEGE-01-A): Bau ohne Quittung zaehlt nicht als Infra-Panne.

Beispiel-Tests zu den Beispielen 1-7 aus `BAUPLAN_SYS-GRAPH-PFLEGE-01-A.md` (Archiv)
(Abschnitt "Beispiele zur Abnahme"). Geschrieben VOR dem Bau; der Bauer behandelt
diese Datei als schreibgeschuetzt. Keine Netz- oder Modell-Aufrufe: `run_adapter`
und `subprocess.run` sind Attrappen, die Test-Gate-Pruefung ebenso.

Beispiele 1, 2, 4, 6 gehoeren zu E1 (Ergebnis der Runde schlaegt fehlende
Quittung), 3, 5, 7 zu E2 (Bauer-Meldung als eigener Ausgang).
"""

import contextlib
import io
import json
import subprocess
import sys
import types
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import build  # noqa: E402
import eskalation as es  # noqa: E402
import graph_prototype_w_graph2 as gp  # noqa: E402

BERICHT_3 = ("Nichts zu ändern: der Einwand zu x.py ist unbegründet, weil "
             "Zeile 12 den Fall schon abdeckt.")
BERICHT_7 = ("Beispiel 2 nicht erfüllbar: der Test verlangt Exit 0, die Regel "
             "verlangt Exit 2.")


# --------------------------------------------------------------------------- #
# Hilfen
# --------------------------------------------------------------------------- #
def _state(**kw):
    """Zustand einer Wegwerf-Welle mit eingeschalteter Eskalation."""
    state = dict(
        welle_id="TEST-quittung-1528", set_id="ticket-1528", native="claude",
        build_cli="opencode", build_model="gescheitert",
        build_task_file="task.md", build_out_dir="out",
        build_returncode=3, test_returncode=0, test_gate_ok=True,
        test_commit_sha="abc", test_path="tests", prompt_file="audit.md",
        eskalation_aktiv=True, letzte_quelle="test",
        versuche_inhalt=0, versuche_infra=0, versuche_stale=0,
        bau_commits_vor_runde=0, bau_commits=1,
    )
    state.update(kw)
    return state


def _eskalieren(monkeypatch, state):
    """`eskalation_node` mit gruenem Test-Gate (kein Git-Aufruf)."""
    monkeypatch.setattr(gp, "_check_test_gate", lambda s: (True, "ok"))
    return gp.eskalation_node(state)


def _situation(updates):
    return updates["eskalation_log"][-1]["situation"]


def _modell_output(envelope_json):
    """Roher Modell-Output mit Markern um ein Envelope."""
    return "Ich habe geprueft.\n%s\n%s\n%s\nfertig." % (
        build.BUILD_BEGIN, envelope_json, build.BUILD_END)


def _build_laufen(tmp_path, roh):
    """`build.cmd_build` mit Attrappen-Adapter (Exit 0, returncode 0).

    Rueckgabe: (Exit-Code, stdout, stderr).
    """
    def fake_run_adapter(cli_, model_, prompt_file, timeout, effort=None, **kw):
        return {"adapter_exit": 0, "raw_output": roh, "returncode": 0,
                "error": "", "cli": cli_, "model": model_}

    aufgabe = tmp_path / "task.txt"
    aufgabe.write_text("Baue eine Datei.\n", encoding="utf-8")
    out_dir = tmp_path / "out"
    out_dir.mkdir(exist_ok=True)
    args = types.SimpleNamespace(
        cli="opencode", model="openai/gpt-6.1-sol", task_file=str(aufgabe),
        out_dir=str(out_dir), effort=None, timeout=5)
    out, err = io.StringIO(), io.StringIO()
    orig = build.run_adapter
    build.run_adapter = fake_run_adapter
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = build.cmd_build(args)
    finally:
        build.run_adapter = orig
    return code, out.getvalue(), err.getvalue()


def _build_node_mit_stdout(monkeypatch, state, rc, stdout):
    """`build_node` mit Attrappe fuer den Unterprozess `build.py`."""
    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, rc, stdout, "")

    monkeypatch.setattr(gp.subprocess, "run", fake_run)
    monkeypatch.setattr(gp, "_current_head_sha", lambda *a: "abc")
    return gp.build_node(state)


# --------------------------------------------------------------------------- #
# E1 — Beispiele 1, 2, 4, 6
# --------------------------------------------------------------------------- #
def test_beispiel_1_commit_ohne_quittung_wird_nach_gruenem_test_gewertet(
        monkeypatch, capsys):
    """Beispiel 1 (wörtlich): Gegeben `build_returncode=3`,
    `bau_commits_vor_runde=0`, `bau_commits=1` (Commit in dieser Runde),
    `test_returncode=0`, Test-Gate grün, `letzte_quelle="test"`, Eskalation an ·
    wenn `eskalation_node` entscheidet · dann Situation `GRUEN`,
    `naechstes_ziel="ende"` (weiter zur Prüfung), kein `versuche_infra`, kein
    `bau_wechsel_ausschluss`, kein `modell_wechsel`, und stderr enthält „ohne
    Quittung, Ergebnis dieser Runde vorhanden“."""
    state = _state(build_returncode=3, bau_commits_vor_runde=0, bau_commits=1,
                   test_returncode=0)
    updates = _eskalieren(monkeypatch, state)
    assert _situation(updates) == "GRUEN"
    assert updates["naechstes_ziel"] == "ende"
    assert "versuche_infra" not in updates
    assert "bau_wechsel_ausschluss" not in updates or \
        updates["bau_wechsel_ausschluss"] is None
    assert "modell_wechsel" not in updates
    assert "abbruch_grund" not in updates
    assert "ohne Quittung, Ergebnis dieser Runde vorhanden" in capsys.readouterr().err


def test_beispiel_2_commit_ohne_quittung_roter_test_zaehlt_als_inhalt(
        monkeypatch):
    """Beispiel 2 (wörtlich): Gegeben wie 1, aber `test_returncode=1` · wenn
    `eskalation_node` entscheidet · dann Situation `TEST_ROT`, Zähler
    `versuche_inhalt` steigt, `versuche_infra` bleibt unverändert."""
    state = _state(build_returncode=3, bau_commits_vor_runde=0, bau_commits=1,
                   test_returncode=1)
    updates = _eskalieren(monkeypatch, state)
    assert _situation(updates) == "TEST_ROT"
    assert updates["versuche_inhalt"] == 1
    assert updates.get("versuche_infra", 0) == 0
    assert "modell_wechsel" not in updates


def test_beispiel_4_ohne_runden_commit_bleibt_exit3_eine_infra_panne(
        monkeypatch, capsys):
    """Beispiel 4 (wörtlich): Gegeben `build_returncode=3`, keine Meldung,
    `bau_commits_vor_runde=1`, `bau_commits=1` (kein Commit in dieser Runde),
    Test grün · wenn `eskalation_node` zweimal hintereinander entscheidet ·
    dann beide Male `BAU_ENVELOPE` mit Modell-Wechsel (`versuche_infra` 1, dann
    2), beim dritten Mal Abbruch „Grenze max_infra_versuche=2 gerissen“ — wie
    heute."""
    state = _state(build_returncode=3, bau_commits_vor_runde=1, bau_commits=1,
                   test_returncode=0)
    for wechsel in range(2):
        updates = _eskalieren(monkeypatch, state)
        assert _situation(updates) == "BAU_ENVELOPE"
        assert updates["bau_wechsel_ausschluss"] == {
            "art": "modell", "cli": "opencode", "model": "gescheitert",
        }
        # E11: der Zaehler steigt erst in build_node nach der Wahl.
        assert "modell_wechsel" not in updates
        assert updates["versuche_infra"] == wechsel + 1
        assert "abbruch_grund" not in updates
        capsys.readouterr()
        state.update(updates)
    dritter = _eskalieren(monkeypatch, state)
    assert "Grenze max_infra_versuche=2 gerissen" in dritter["abbruch_grund"]


def test_beispiel_6_abschluss_bereit_mit_commit_ohne_quittung(monkeypatch):
    """Beispiel 6 (wörtlich): Gegeben `build_returncode=3`,
    `bau_commits_vor_runde=0`, `bau_commits=1`, `test_returncode=0`,
    `test_gate_ok=True`, `pruefen_returncode=0`, `pruefen_verdict="GO"`,
    Ticket-Welle, kein Abbruch, kein `commit_block_grund` · wenn
    `_abschluss_bereit` gelesen wird · dann `True`. Gegenprobe: `bau_commits=0`
    → `False`."""
    # Der Test-Beleg (pytest-Umfang) ist nicht Gegenstand dieses Beispiels.
    monkeypatch.setattr(gp, "e4_testbeleg_fehlt", lambda s: None)
    state = dict(
        welle_id="ticket-1528", build_returncode=3, bau_commits_vor_runde=0,
        bau_commits=1, test_returncode=0, test_gate_ok=True,
        pruefen_returncode=0, pruefen_verdict="GO",
    )
    assert gp._abschluss_bereit(state) is True
    gegenprobe = dict(state, bau_commits=0)
    assert gp._abschluss_bereit(gegenprobe) is False


# --------------------------------------------------------------------------- #
# E2 — Beispiele 3, 5, 7
# --------------------------------------------------------------------------- #
def _meldung_ende_zu_ende(monkeypatch, tmp_path, bericht):
    """Gemeinsamer Weg der Beispiele 3 und 7: build.py, dann Graph."""
    roh = _modell_output(json.dumps({"files": [], "bericht": bericht}))
    code, stdout, stderr = _build_laufen(tmp_path, roh)

    # --- build.py ---
    assert code == 3
    zeilen = [z for z in stdout.splitlines() if z.strip()]
    assert len(zeilen) == 1, stdout
    ausgabe = json.loads(zeilen[0])
    assert ausgabe["gemeldet"] == []
    assert ausgabe["meldung"] == bericht
    assert any(z.startswith("BAUER-MELDUNG") for z in stderr.splitlines()), stderr

    # --- Graph: build_node, dann eskalation_node ---
    state = _state(build_returncode=None, bau_commits_vor_runde=0, bau_commits=0,
                   test_returncode=0)
    build_updates = _build_node_mit_stdout(monkeypatch, state, 3, stdout)
    assert build_updates["bau_meldung"] == bericht
    state.update(build_updates)
    updates = _eskalieren(monkeypatch, state)
    assert _situation(updates) == "BAU_MELDUNG"
    assert updates["abbruch_grund"]
    assert bericht in updates["abbruch_grund"]
    assert "versuche_infra" not in updates
    assert "modell_wechsel" not in updates
    assert not updates.get("bau_wechsel_ausschluss")
    return stderr


def test_beispiel_3_bauer_meldung_nichts_zu_aendern(monkeypatch, tmp_path):
    """Beispiel 3 (wörtlich): Gegeben Modell-Ausgabe
    `<<<KS_BUILD_BEGIN>>>{"files":[],"bericht":"Nichts zu ändern: der Einwand
    zu x.py ist unbegründet, weil Zeile 12 den Fall schon
    abdeckt."}<<<KS_BUILD_END>>>`, Adapter-Exit 0, Modell-returncode 0 · wenn
    `build.py` die Quittung auswertet · dann Exit 3, stdout ist eine JSON-Zeile
    mit `"gemeldet": []` und `"meldung"` gleich dem Bericht wörtlich, stderr
    beginnt die Meldungszeile mit „BAUER-MELDUNG“; und gegeben dieser
    Exit/stdout im Graphen · wenn `build_node` und dann `eskalation_node`
    laufen · dann `bau_meldung` ist der Bericht, Situation `BAU_MELDUNG`,
    Abbruch-Weg (`abbruch_grund` gesetzt), der Grund enthält den Bericht
    wörtlich, `versuche_infra` und `modell_wechsel` bleiben unverändert, kein
    `bau_wechsel_ausschluss`."""
    _meldung_ende_zu_ende(monkeypatch, tmp_path, BERICHT_3)


def test_beispiel_5_leere_liste_ohne_bericht_bleibt_keine_quittung(
        monkeypatch, tmp_path):
    """Beispiel 5 (wörtlich): Gegeben Modell-Ausgabe
    `<<<KS_BUILD_BEGIN>>>{"files":[]}<<<KS_BUILD_END>>>` (leere Liste ohne
    Bericht) · wenn `build.py` auswertet · dann Exit 3, stdout leer, stderr
    enthält „'files' ist leer oder keine Liste“ und „keine verwertbare
    Quittung“; im Graphen `bau_meldung` nicht gesetzt, Situation
    `BAU_ENVELOPE`."""
    roh = _modell_output(json.dumps({"files": []}))
    code, stdout, stderr = _build_laufen(tmp_path, roh)
    assert code == 3
    assert stdout.strip() == ""
    assert "'files' ist leer oder keine Liste" in stderr
    assert "keine verwertbare Quittung" in stderr
    assert "BAUER-MELDUNG" not in stderr

    # Graph: ohne Meldung kein `bau_meldung`, weiter Modellwechsel wie heute.
    state = _state(build_returncode=None, bau_commits_vor_runde=0, bau_commits=0,
                   test_returncode=0)
    build_updates = _build_node_mit_stdout(monkeypatch, state, 3, stdout)
    assert not build_updates.get("bau_meldung")
    state.update(build_updates)
    updates = _eskalieren(monkeypatch, state)
    assert _situation(updates) == "BAU_ENVELOPE"
    # E11: der Zaehler steigt erst in build_node nach der Wahl.
    assert "modell_wechsel" not in updates
    assert updates["versuche_infra"] == 1


def test_beispiel_7_bauer_meldung_nicht_erfuellbar(monkeypatch, tmp_path):
    """Beispiel 7 (wörtlich): Gegeben Bericht „Beispiel 2 nicht erfüllbar: der
    Test verlangt Exit 0, die Regel verlangt Exit 2.“ mit `files: []` · wenn
    Bau und Eskalation wie in 3 laufen · dann dasselbe Ergebnis wie 3
    (`BAU_MELDUNG`, Bericht wörtlich im Grund, kein Modellwechsel)."""
    _meldung_ende_zu_ende(monkeypatch, tmp_path, BERICHT_7)


# --------------------------------------------------------------------------- #
# Weg-Beleg der Schnittstellen aus dem Bau-Auftrag (nicht ein eigenes Beispiel)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("name", ["BAU_MELDUNG"])
def test_schnittstelle_situation_bau_meldung_existiert(name):
    """Beispiel 3/7 verlangen die Situation `BAU_MELDUNG` in `eskalation.py`."""
    assert hasattr(es.Situation, name)
