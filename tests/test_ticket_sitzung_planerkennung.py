"""#1398: Die Plan-Erkennung der Landung nutzt die eine Klassifikation `papier_pfade`.

Eine Datei unter `bauplaene/testdaten/` ist kein Plan (sonst bricht der Plan-Waechter mit
KernFehler ab); ein echter `BAUPLAN_*.md` zaehlt weiter."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import ticket_sitzung  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV = _ort_wurzeln.ARCHIV_ORDNER
_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

TESTDATEN = f"{_REL_VORHABEN}/bauplaene/testdaten/SYS-LERNSCHLEIFE-01_vergleich_ergebnis.md"
PLAN = f"{_REL_VORHABEN}/bau-system/817-sys-schlank-01/BAUPLAN_SYS-SCHLANK-01.md"


def test_testdaten_unter_bauplaene_sind_kein_plan():
    assert not ticket_sitzung._bauplan_papier(TESTDATEN)


def test_echter_bauplan_zaehlt_weiter():
    assert ticket_sitzung._bauplan_papier(PLAN)
    assert ticket_sitzung._bauplan_papier(PLAN.replace("/", "\\"))


def test_archiv_ist_kein_aktiver_plan():
    assert not ticket_sitzung._bauplan_papier(f"{_REL_VORHABEN}/{_ARCHIV}/BAUPLAN_X.md")
