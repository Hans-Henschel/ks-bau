"""Beispiel-Tests W1 (SYS-SCHLANK-01, Karte W1, Beispiele 1-3 und 5).

Geschrieben vor dem Bau (Test-Schreiber, nicht Bauer). Bis `scripts/set_schalter.py`
gebaut ist, laufen sie ROT - das ist erwartet. Alle Zustands-Writes bleiben in
tmp_path (Naht KS_TAFEL_ROOT, wie tests/test_selbstlauf.py).

Beispiel 4 (Aufruf aus Ticket-Ordner 42 im Arbeitsordner-Dach) ist hier bewusst NICHT
abgedeckt: es braucht den echten Ordner ausserhalb von tmp_path; der Pruefer
prueft es von Hand.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="prueft den Weg ueber einen echten Kindprozess (subprocess.run): "
                         "scripts/set_schalter.py laeuft als eigener Python-Prozess",
    zustaendig="SYS-SCHLANK-01",
)

WURZEL = Path(__file__).resolve().parents[1]
SCHALTER = WURZEL / "scripts" / "set_schalter.py"
SET_ID = "ticket-9001"


@pytest.fixture
def ort(tmp_path):
    return tmp_path, tmp_path / "selbstlauf.json"


def lauf(skript, argumente, ort):
    env = dict(os.environ, KS_TAFEL_ROOT=str(ort[0]), PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, str(skript), *argumente], env=env,
                          capture_output=True, text=True, encoding="utf-8",
                          cwd=str(ort[0]), timeout=60)


def test_1_ohne_weg_block_ist_alt_quelle_ordner(ort):
    # Ein explizites --set ersetzt keinen erkannten Ticket-Arbeitsort.
    ort[1].write_text(json.dumps(
        {"standard": "aus", "sets": {SET_ID: "aus"}}), encoding="utf-8")
    vorher = ort[1].read_bytes()
    p = lauf(SCHALTER, ["zeigen", "--set", SET_ID], ort)
    assert p.returncode == 2, p.stderr
    assert p.stdout == ""
    assert p.stderr.strip() == "SET_SCHALTER ABBRUCH: keine Ticketnummer im Arbeitsordner: " + str(ort[0].resolve())
    assert ort[1].read_bytes() == vorher


def test_2_schlank_setzen_gibt_es_nicht_mehr_datei_byte_gleich(ort):
    # L7 E1: der Befehl `schlank` ist weg; die Datei bleibt unberuehrt.
    ort[1].write_text(json.dumps({"standard": "an", "kontext": {"melden": 42}}),
                      encoding="utf-8")
    vorher = ort[1].read_bytes()
    p = lauf(SCHALTER, ["schlank", "--set", SET_ID, "--bis", "2026-11-30"], ort)
    assert p.returncode != 0
    assert ort[1].read_bytes() == vorher


def test_3_altlast_block_weg_hat_keine_wirkung(ort):
    ort[1].write_text(json.dumps({"weg": {"standard": "alt", "sets": {
        SET_ID: {"stellung": "schlank", "bis": "2020-01-01",
                 "gesetzt": "2019-12-01"}}}}), encoding="utf-8")
    vorher = ort[1].read_bytes()
    p = lauf(SCHALTER, ["zeigen", "--set", SET_ID], ort)
    assert p.returncode == 2, p.stderr
    assert p.stdout == ""
    assert p.stderr.strip() == "SET_SCHALTER ABBRUCH: keine Ticketnummer im Arbeitsordner: " + str(ort[0].resolve())
    assert "abgelaufen" not in p.stdout
    assert ort[1].read_bytes() == vorher


def test_5_kaputte_datei_weg_ist_alt_und_bleibt_unveraendert(ort):
    # Die kaputte Altlast wird weder gelesen noch veraendert.
    ort[1].write_text("{kaputt", encoding="utf-8")
    p = lauf(SCHALTER, ["zeigen", "--set", SET_ID], ort)
    assert p.returncode == 2, p.stderr
    assert p.stdout == ""
    assert p.stderr.strip() == "SET_SCHALTER ABBRUCH: keine Ticketnummer im Arbeitsordner: " + str(ort[0].resolve())
    assert ort[1].read_text(encoding="utf-8") == "{kaputt"
