# -*- coding: utf-8 -*-
"""Beispiel-Tests Welle W2 (SYS-WACKLER-01, #2670): Stopp-Test b6, Fehlentscheid beheben.

Bauplan: BAUPLAN_SYS-WACKLER-01.md (Archiv),
Ebene A, W2, "Beispiele zur Abnahme" (Beispiele 1 bis 3). Geschrieben VOR dem Bau.

Nachgestelltes Windows: die Attrappe `_Windows` aus tests/test_graph_stopp.py (kein echter Prozess,
kein Kill). Der Stopp laeuft ueber `graph_starter stopp` mit dem echten Windows-Kern
`prozess_kennung._stoppe_baum_windows`; nur die Betriebssystem-Aufrufe sind ersetzt.

Heute rot: Beispiel 1 (Fehler 5, Kind fehlt in der frischen Liste -> heute "ueberlebt", Exit 3) und
Beispiel 3 Teil 1 (Meldung ohne Fehlercode). Heute gruen (Bestandsverhalten, das der Bau halten muss):
Beispiel 2 (Kind steht noch in der Liste -> Exit 3) und Beispiel 3 Teil 2 (Fehler 87 ohne zweite
Abfrage).
"""
import sys
from datetime import timedelta
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO / "scripts"))
sys.path.insert(0, str(_REPO / "tests"))

# Fixtures und Attrappe der bestehenden Stopp-Tests wiederverwenden (nicht aendern).
from test_graph_stopp import _Windows, _aufruf, module, quittung  # noqa: E402,F401

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="nutzt die Windows-Attrappe und den echten `stopp`-Befehl aus tests/test_graph_stopp.py (Kindprozess-Datei); die Datei-Marke dort gilt wegen echter Dummy-Prozesse, hier ist es dieselbe Befehlskette",
    zustaendig="ticket-2670 (SYS-WACKLER-01)",
)


class _ZaehlWelt(_Windows):
    """`_Windows` plus Zaehler: wie oft wurde die Prozess-Liste gelesen."""

    def __init__(self, *args, **kwargs):
        self.listen_lesungen = 0
        super().__init__(*args, **kwargs)

    def liste(self):
        self.listen_lesungen += 1
        return super().liste()


def _stopp_mit_attrappe(quittung, monkeypatch, listen, fehlercode):
    """Stellt Windows nach: Wurzel 600 laesst sich oeffnen, das Kind 700 (Eltern 600) scheitert
    beim Oeffnen mit `fehlercode`. `listen` = nacheinander gelesene Prozess-Listen.
    Rueckgabe (Exit-Code von `stopp`, Befund des Windows-Kerns, Attrappe)."""
    gs, pk, q, _pfad, _schreiben = quittung
    start = pk._exakte_stopp_startzeit(q["started_at"])
    ticks = {600: int((start - pk._FILETIME_EPOCHE) / timedelta(microseconds=1)) * 10}
    welt = _ZaehlWelt(pk, monkeypatch, listen, ticks, {})
    welt.oeffnen_fehler[700] = fehlercode
    befunde = []

    def stoppe(pid, started_at):
        befund = pk._stoppe_baum_windows(pid, start, {
            "mitglieder": [], "beendet": [], "ueberlebt": [], "verworfen": [],
            "schon_beendet": [], "ergebnis": "unsicher", "grund": "",
            "grenze": pk._STOPP_GRENZE, "runden": 0, "tod_ms": {}})
        befunde.append(befund)
        return befund

    monkeypatch.setattr(pk, "_stoppe_baum", stoppe)
    rc = _aufruf(gs)
    return rc, befunde[0], welt


def test_w2_b1_fehler5_kind_fehlt_in_frischer_liste_ist_schon_beendet(quittung, monkeypatch, capsys):
    """Beispiel 1: Oeffnen scheitert mit Fehler 5, das Kind fehlt in der frischen Liste: es ist
    "schon beendet", kein Ueberlebender, der Stopp endet mit "gestoppt" (Exit 0)."""
    # Liste 1: Kind 700 unter Wurzel 600 gefunden; Liste 2: die EINE frische Nachweis-Liste (leer);
    # Liste 3: Nach-Snapshot der naechsten Runde.
    rc, befund, _welt = _stopp_mit_attrappe(quittung, monkeypatch, [{700: 600}, {}, {}], 5)
    assert befund["schon_beendet"] == [700], befund
    assert befund["ueberlebt"] == [], befund
    assert befund["ergebnis"] == "gestoppt", befund
    assert rc == 0, capsys.readouterr().out


def test_w2_b2_fehler5_kind_steht_noch_in_frischer_liste_bleibt_ueberlebt(quittung, monkeypatch, capsys):
    """Beispiel 2: Fehler 5, das Kind steht in der frischen Liste noch (gleicher Elternprozess):
    es bleibt "ueberlebt", der Stopp endet mit "Tod nicht nachweisbar" (Exit 3).
    Heute gruen (Bestandsverhalten); muss nach dem Bau gruen bleiben."""
    rc, befund, _welt = _stopp_mit_attrappe(quittung, monkeypatch, [{700: 600}, {700: 600}, {700: 600}], 5)
    assert [u["pid"] for u in befund["ueberlebt"]] == [700], befund
    assert befund["schon_beendet"] == [], befund
    assert befund["ergebnis"] == "tod_nicht_nachweisbar", befund
    assert rc == 3
    assert "Tod nicht nachweisbar" in capsys.readouterr().out


def test_w2_b3a_ueberlebt_meldung_nennt_den_fehlercode(quittung, monkeypatch, capsys):
    """Beispiel 3, Teil 1: Wird das Kind als "ueberlebt" gemeldet, steht der Fehlercode in der
    Meldung ("Win32-Fehler 5")."""
    rc, befund, _welt = _stopp_mit_attrappe(quittung, monkeypatch, [{700: 600}, {700: 600}, {700: 600}], 5)
    assert rc == 3
    assert "Win32-Fehler 5" in befund["ueberlebt"][0]["grund"], befund
    assert "Win32-Fehler 5" in capsys.readouterr().out


def test_w2_b3b_fehler87_bleibt_schon_beendet_ohne_zweite_abfrage(quittung, monkeypatch, capsys):
    """Beispiel 3, Teil 2: Fehler 87 bleibt wie heute "schon beendet" ohne zweite Abfrage: genau
    zwei Listen-Lesungen (Runde 1 und Nach-Snapshot), keine zusaetzliche frische Liste.
    Heute gruen (Bestandsverhalten); muss nach dem Bau gruen bleiben."""
    rc, befund, welt = _stopp_mit_attrappe(quittung, monkeypatch, [{700: 600}, {}], 87)
    assert befund["schon_beendet"] == [700], befund
    assert befund["ueberlebt"] == [], befund
    assert rc == 0, capsys.readouterr().out
    assert welt.listen_lesungen == 2, welt.listen_lesungen
