"""T6109 E1 - Regel-Melder `scripts/hooks/disziplin_melder.py`."""
import importlib.util
import io
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
QUELLE = REPO / "regeln" / "disziplin_kern_titel.txt"


@pytest.fixture
def melder(monkeypatch):
    monkeypatch.delenv("KS_SELBSTLAUF_STILL", raising=False)
    spec = importlib.util.spec_from_file_location("disziplin_melder",
                                                  REPO / "scripts" / "hooks" / "disziplin_melder.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _lauf(modul, monkeypatch, capsys, roh=b'{"prompt": "Frage"}'):
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(roh), encoding="utf-8"))
    assert modul.main() == 0
    return capsys.readouterr()


def _block(aus):
    daten = json.loads(aus.out)
    assert daten["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
    return daten["hookSpecificOutput"]["additionalContext"]


def test_melder_gibt_titeldatei_wortgleich_aus(melder, monkeypatch, capsys):
    soll = [z for z in QUELLE.read_text(encoding="utf-8").splitlines()
            if z.strip() and not z.startswith("#")]
    assert melder.TITEL_DATEI == QUELLE
    zeilen = _block(_lauf(melder, monkeypatch, capsys)).splitlines()
    assert zeilen[0] == "DISZIPLIN-KERN (Reaktivierung; verbindlich: AGENTS.md):"
    assert zeilen[1:] == soll


def test_melder_ohne_feste_zahl(melder, monkeypatch, capsys, tmp_path):
    kurz = tmp_path / "titel.txt"
    kurz.write_text("# Kopf\n1. EINS\n\n2. ZWEI\n3. DREI\n", encoding="utf-8")
    monkeypatch.setattr(melder, "TITEL_DATEI", kurz)
    assert _block(_lauf(melder, monkeypatch, capsys)).splitlines()[1:] == ["1. EINS", "2. ZWEI", "3. DREI"]


def test_melder_still_bei_ereignis_und_kindlauf(melder, monkeypatch, capsys):
    for text in ("<task-notification>\nx", '  <agent-message from="h">x'):
        aus = _lauf(melder, monkeypatch, capsys, json.dumps({"prompt": text}).encode())
        assert aus.out == "", text
    assert _block(_lauf(melder, monkeypatch, capsys, b"{kaputt"))   # im Zweifel einspielen
    monkeypatch.setenv("KS_SELBSTLAUF_STILL", "1")
    assert _lauf(melder, monkeypatch, capsys).out == ""


def test_melder_fehler_ist_leeres_objekt(melder, monkeypatch, capsys, tmp_path):
    kaputt = tmp_path / "titel.txt"
    kaputt.write_text("GEHEIMER-INHALT\n", encoding="utf-8")
    for quelle, typ in ((kaputt, "ValueError"), (tmp_path / "fehlt.txt", "FileNotFoundError")):
        monkeypatch.setattr(melder, "TITEL_DATEI", quelle)
        aus = _lauf(melder, monkeypatch, capsys)
        assert aus.out == "{}\n"
        assert aus.err == "disziplin_melder: Ausfall (%s)\n" % typ


def test_melder_setzt_keinen_titel(melder, monkeypatch, capsys):
    daten = json.loads(_lauf(melder, monkeypatch, capsys).out)
    assert set(daten) == {"hookSpecificOutput"}
    assert set(daten["hookSpecificOutput"]) == {"hookEventName", "additionalContext"}
