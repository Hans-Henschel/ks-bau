"""Beispiele 1-4 der Welle W-SCHLANK-UMZUG-L7-1 (SYS-SCHLANK-01 L7, Etappe E1):
der Weg-Schalter je Set ist abgebaut, der Arbeitsordner bestimmt den Weg.

Alle Zustands-Writes bleiben in tmp_path (Naht KS_TAFEL_ROOT / --main-root).
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="die L7-Beispiele fahren set_schalter.py als echten Kindprozess mit eigener Umgebung (KS_TAFEL_ROOT); Exit-Code und Ausgabe der Kommandozeile sind Pruefgegenstand",
    zustaendig="SYS-SCHLANK-01",
)

from scripts import set_schalter as ss
from scripts import brief_preflight as bp  # Lese-Helfer; welle_claim fiel mit W-ABBAU-4D
from scripts import wurzeln

WURZEL = Path(__file__).resolve().parents[1]
SCHALTER = WURZEL / "scripts" / "set_schalter.py"
SET_ID = "ticket-9001"
TICKET_597 = wurzeln.DEFAULT_MAIN_ROOT + ".worktrees/597"


@pytest.fixture
def ort(tmp_path):
    return tmp_path, tmp_path / "selbstlauf.json"


def lauf(argumente, ort, cwd=None):
    env = dict(os.environ, KS_TAFEL_ROOT=str(ort[0]), PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, str(SCHALTER), *argumente], env=env,
                          capture_output=True, text=True, encoding="utf-8",
                          cwd=str(cwd or ort[0]), timeout=60)


def test_1_zeigen_alt_quelle_ordner_und_ticket_ordner_schlank(ort):
    ort[1].write_text(json.dumps({"standard": "aus", "sets": {SET_ID: "aus"}}),
                      encoding="utf-8")
    p = lauf(["zeigen", "--set", SET_ID], ort)
    assert p.returncode == 2, p.stderr
    assert p.stdout == ""
    assert p.stderr.strip() == "SET_SCHALTER ABBRUCH: keine Ticketnummer im Arbeitsordner: " + str(ort[0].resolve())
    q = lauf(["zeigen", "--cwd", TICKET_597], ort)      # aus dem Ticket-Ordner, ohne --set
    assert q.returncode == 0, q.stderr
    assert "schlank (Quelle: Ticket-Ordner)" in q.stdout


@pytest.mark.parametrize("argv", [["schlank", "--set", SET_ID, "--bis", "2026-12-01"],
                                  ["alt", "--set", SET_ID]])
def test_2_schlank_und_alt_setzen_endet_mit_fehler_datei_byte_gleich(ort, argv):
    ort[1].write_text(json.dumps({"standard": "an", "kontext": {"melden": 50}}),
                      encoding="utf-8")
    vorher = ort[1].read_bytes()
    p = lauf(argv, ort)
    assert p.returncode != 0
    assert "invalid choice" in p.stderr
    assert ort[1].read_bytes() == vorher


def test_3_altlast_block_weg_ohne_wirkung_claim_liest_alt(ort, monkeypatch):
    monkeypatch.setenv("KS_TAFEL_ROOT", str(ort[0]))
    ort[1].write_text(json.dumps({"weg": {"standard": "alt", "sets": {
        SET_ID: {"stellung": "schlank", "bis": "2999-01-01", "gesetzt": "2026-10-20"}}}}),
        encoding="utf-8")
    vorher = ort[1].read_bytes()
    p = lauf(["zeigen", "--set", SET_ID], ort)
    assert p.returncode == 2, p.stderr
    assert p.stdout == ""
    grund = "keine Ticketnummer im Arbeitsordner: " + str(ort[0].resolve())
    assert p.stderr.strip() == "SET_SCHALTER ABBRUCH: " + grund
    with pytest.raises(ValueError) as exc:
        bp._lies_weg_sicher(SET_ID, str(ort[0]), cwd=str(ort[0]))
    assert str(exc.value) == grund
    assert ort[1].read_bytes() == vorher


def test_4_graph_schalter_gibt_es_nicht_mehr_und_ticket_kennung(ort, capsys):
    # W-RG-9 (#1415): der Graph-Schalter ist abgebaut (kein Unterbefehl `graph`, kein `lies-graph`);
    # eine liegengebliebene `selbstlauf.json` mit alten Bloecken wird nicht gelesen und nicht veraendert.
    alt = json.dumps({"graph": {"standard": "aus"}, "landeweg": "pr"})
    ort[1].write_text(alt, encoding="utf-8")
    root = str(ort[0])
    with pytest.raises(SystemExit) as exit_info:
        ss.main(["graph", "zeigen", "--set", "set-" + "r-4", "--main-root", root])
    assert exit_info.value.code == 2
    capsys.readouterr()
    assert not hasattr(ss, "lies_" + "graph")
    assert ort[1].read_text(encoding="utf-8") == alt
    assert ss.ticket_kennung_aus_cwd(TICKET_597) == "ticket-597"
    assert ss.kennung_aus_cwd(TICKET_597) == "ticket-597"
