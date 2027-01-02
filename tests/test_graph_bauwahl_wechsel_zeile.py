"""SYS-GRAPH-PFLEGE-01 W-BAUWECHSEL-ZEILE (#3582) — eine Log-Zeile je echtem
Bauer-Wechsel.

Deckt die drei abgenommenen Beispiele aus
BAUPLAN_SYS-GRAPH-PFLEGE-01_W-BAUWECHSEL-ZEILE-3582.md ab:
- ein Wechsel (Art `modell` oder `konto`), der ein ANDERES Paar zieht,
  schreibt auf stderr GENAU EINE Zeile
  `[BAU-WAHL] Bauer gewechselt: <alt-cli>/<alt-modell> -> <neu-cli>/<neu-modell> (Ausschluss <art>)`,
  auch wenn der Modell-Lauf danach scheitert (der Wahl-Bericht entsteht VOR
  dem Modell-Lauf);
- kein Wechsel (fester Bau), `kein_modell_frei` oder die Wahl zieht das
  ausgefallene Paar selbst wieder -> KEINE solche Zeile (im dritten Fall
  bleibt die vorhandene "kein Modellwechsel"-Zeile);
- die Zeile ist ASCII/cp1252-kodierbar (ASCII-Pfeil `->`), damit sie auf der
  Windows-Konsole nicht bricht.

Muster/Helfer aus tests/test_graph_bauwahl_normalbetrieb.py; die vorhandene
Datei bleibt unveraendert. Wegwerf-main_root, kein echter Unterprozess, kein
Netz, kein Modell-Lauf.

Testgrenzen: zaehlt Zeilen nur in stderr des Knotens — faengt fehlende,
doppelte und falsch geformte Zeile im Wechsel-Pfad; faengt NICHT, ob eine
echte build.py-Wahl real ein anderes Paar zieht (build.py ist hier eine
Attrappe) und nicht das Verhalten der Windows-Konsole selbst.
"""
import json
import os
import subprocess
import sys
from unittest.mock import patch

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

import graph_prototype_w_graph2 as gp  # noqa: E402


# ---------------------------------------------------------------------------
# Helfer (Muster: tests/test_graph_bauwahl_normalbetrieb.py)
# ---------------------------------------------------------------------------

class _Fertig:
    def __init__(self, returncode, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def _gezogen(cli="opencode", model="rotation-modell"):
    """Der Bericht, den build.py nach einer erfolgreichen Wahl schreibt."""
    return {gp.WAHL_BERICHT_FELD_WAHL: gp.WAHL_GEZOGEN,
            gp.WAHL_BERICHT_FELD_CLI: cli,
            gp.WAHL_BERICHT_FELD_MODEL: model}


def _kein_modell_frei():
    return {gp.WAHL_BERICHT_FELD_WAHL:
            gp.eskalation.BAU_WAHL_KEIN_MODELL_FREI}


def _state(**over):
    st = {
        "welle_id": "TEST-bauwahl-wechsel-zeile",
        "set_id": "ticket-9001",
        "build_cli": "opencode",
        "build_model": "start-modell",
        "build_task_file": "task.md",
        "build_out_dir": "out",
        "build_returncode": None,
        "test_path": "tests/some_test.py",
        "test_returncode": None,
        "test_commit_sha": None,
        "native": "claude",
        "prompt_file": "prompt.md",
        "pruefen_returncode": None,
        "pruefen_verdict": None,
        "stufe": 0,
        "versuche_inhalt": 0,
        "versuche_infra": 0,
        "versuche_stale": 0,
        "versuche_kontingent": 0,
        "modell_wechsel": 0,
        "fingerprint_historie": [],
        "pruefer_override": [],
        "wechsel_vermerk": [],
        "effort_override": [],
        "bau_modell_override": None,
        "bau_cli_override": None,
        "bau_wahl_lage": None,
        "bau_wechsel_ausschluss": None,
        "pruefen_report": None,
        "eskalation_log": [],
        "abbruch_grund": None,
        "lauf_start_ts": None,
        "eskalation_aktiv": True,
        "letzte_quelle": "",
        "naechstes_ziel": "",
        "test_gate_ok": None,
        "test_output_tail": [],
        "main_root": None,
    }
    st.update(over)
    return st


@pytest.fixture(autouse=True)
def _lauf_umgebung(monkeypatch, tmp_path_factory):
    """Wegwerf-Hauptordner + Determinismus: kein echter Unterprozess-Inhalt
    zaehlt, keine echte Policy-Datei, kein git, keine echte Sperrliste."""
    root = tmp_path_factory.mktemp("wegwurf-hauptordner-bauwahl-zeile")
    monkeypatch.setattr(gp, "DEFAULT_MAIN_ROOT", str(root))
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd=None: "deadbeef")
    monkeypatch.setattr(gp, "_check_test_gate", lambda st: (True, ""))
    monkeypatch.setattr(gp.eskalation, "lade_policy",
                        lambda: gp.eskalation.DEFAULT_POLICY)
    return str(root)


def _wechsel_state(art, cli="opencode", model="start-modell", **over):
    return _state(bau_wechsel_ausschluss={
        "art": art, "cli": cli, "model": model}, **over)


def _fake_run(bericht, rc=0):
    """Attrappe: schreibt (falls gesetzt) den Wahl-Bericht in die vom Aufruf
    genannte Datei — der build.py-Vertrag, Bericht VOR dem Modell-Lauf — und
    liefert `rc`."""
    def fake_run(cmd, capture_output=True, text=True, **_kw):
        if (bericht is not None and str(gp.BUILD_SCRIPT) in cmd
                and "--wahl-bericht" in cmd):
            pfad = cmd[cmd.index("--wahl-bericht") + 1]
            with open(pfad, "w", encoding="utf-8") as datei:
                json.dump(bericht, datei)
        return _Fertig(rc)
    return fake_run


def _wechsel_zeilen(err):
    return [z for z in err.splitlines() if "Bauer gewechselt" in z]


# ---------------------------------------------------------------------------
# Beispiel 1 — Wechsel mit beiden Paaren und der Ausschluss-Art, genau einmal.
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("art", ["modell", "konto"])
def test_wechsel_schreibt_genau_eine_zeile_mit_beiden_paaren_und_art(art, capsys):
    with patch.object(subprocess, "run", side_effect=_fake_run(_gezogen(), rc=0)):
        gp.build_node(_wechsel_state(art))

    zeilen = _wechsel_zeilen(capsys.readouterr().err)
    assert len(zeilen) == 1, zeilen
    assert zeilen[0] == (
        "[BAU-WAHL] Bauer gewechselt: opencode/start-modell -> "
        "opencode/rotation-modell (Ausschluss %s)" % art)


def test_wechsel_zeile_steht_auch_wenn_der_modell_lauf_scheitert(capsys):
    """Der Bericht entsteht VOR dem Modell-Lauf: die Zeile steht auch, wenn
    der Wechsel-Bau danach mit Exit 1 scheitert — und genau einmal."""
    with patch.object(subprocess, "run", side_effect=_fake_run(_gezogen(), rc=1)):
        updates = gp.build_node(_wechsel_state("modell"))

    assert updates["bau_wahl_lage"] == "gezogen"
    zeilen = _wechsel_zeilen(capsys.readouterr().err)
    assert len(zeilen) == 1, zeilen


# ---------------------------------------------------------------------------
# Beispiel 2 — Gegenrichtung: ohne echten Wechsel KEINE Zeile.
# ---------------------------------------------------------------------------

def test_kein_wechsel_keine_zeile(capsys):
    with patch.object(subprocess, "run", side_effect=_fake_run(None, rc=0)):
        updates = gp.build_node(_state())

    # Fester Bau ohne alte Lage: der Schluessel FEHLT (Bestands-Vertrag), also
    # `get(...) is None` statt Index-Zugriff.
    assert updates.get("bau_wahl_lage") is None
    assert "Bauer gewechselt" not in capsys.readouterr().err


def test_kein_modell_frei_keine_zeile(capsys):
    with patch.object(subprocess, "run",
                      side_effect=_fake_run(_kein_modell_frei(), rc=1)):
        updates = gp.build_node(_wechsel_state("modell"))

    assert updates["bau_wahl_lage"] == gp.eskalation.BAU_WAHL_KEIN_MODELL_FREI
    assert "Bauer gewechselt" not in capsys.readouterr().err


def test_gleiches_paar_gezogen_keine_wechsel_zeile(capsys):
    """Zieht die Wahl das ausgefallene Paar selbst wieder, ist das kein
    Wechsel: keine `Bauer gewechselt`-Zeile, die vorhandene
    "kein Modellwechsel"-Zeile bleibt."""
    with patch.object(subprocess, "run",
                      side_effect=_fake_run(
                          _gezogen(cli="opencode", model="start-modell"), rc=1)):
        updates = gp.build_node(_wechsel_state("modell"))

    assert updates["bau_wahl_lage"] == gp.eskalation.BAU_WAHL_KEIN_MODELL_FREI
    err = capsys.readouterr().err
    assert "Bauer gewechselt" not in err
    assert "kein Modellwechsel" in err


# ---------------------------------------------------------------------------
# Beispiel 3 — ASCII/cp1252: kein Sonderzeichen, kein Zier-Pfeil.
# ---------------------------------------------------------------------------

def test_wechsel_zeile_ist_cp1252_kodierbar(capsys):
    with patch.object(subprocess, "run", side_effect=_fake_run(_gezogen(), rc=0)):
        gp.build_node(_wechsel_state("modell"))

    zeilen = _wechsel_zeilen(capsys.readouterr().err)
    assert len(zeilen) == 1, zeilen
    zeile = zeilen[0]
    assert zeile.encode("cp1252")            # wirft nicht
    assert all(ord(zeichen) < 128 for zeichen in zeile)
