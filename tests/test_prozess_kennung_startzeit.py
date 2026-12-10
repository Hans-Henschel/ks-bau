"""Startzeit einer PID ohne Zweitprozess (W-GRAPH-RUNNER-ROT-1 E2/E4).

Die Tests zum Anmelde-Weg (SYS-SCHEMA-PUBLISH-01 W3: `build_entry`, Lese-Vertrag,
`welle_claim_preflight`, Re-Claim, Freigabe) entfielen mit W-ABBAU-4D (#1004):
das Sperrtafel-Modul, `locks_vertrag.py` und `welle_claim_preflight.py` sind
geloescht. Es bleibt der Test der lebenden Funktion
`prozess_kennung._pid_start_time_iso` (seit W-ABBAU-3 E2 eigenes Modul, vom
Graph-Starter gerufen; das Sperrtafel-Modul holte sie nur per Rueck-Import).
"""

import os
import subprocess
import sys
from datetime import datetime

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="der Startzeit-Test braucht echte, beendete Kindprozesse (tests/_prozess.py), weil nur eine tote PID mit offenem Griff zeigt, dass ohne Zweitprozess gelesen wird",
    zustaendig="SYS-GRAPH-PLANPHASE-01",
)

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SCRIPTS = os.path.join(_REPO, "scripts")
for _p in (_REPO, _SCRIPTS):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import prozess_kennung as pk            # noqa: E402


# ---------------------------------------------------------------------------
# W-GRAPH-RUNNER-ROT-1 E2/E4: Startzeit ohne Zweitprozess
# ---------------------------------------------------------------------------
def _startzeit_toter_nummer(kandidaten):
    """H7, Muster `_startzeit_toter_nummer` in
    tests/test_graph_runner_rot_beispiele.py: fragt tote Nummern der Reihe nach.
    Griff zu (ein offener hielte die Startzeit lesbar), sofort lesen. `None` ist
    der Erfolg. Gleiche Startzeit heisst, das Prozess-Objekt lebt: Defekt, rot.
    Andere Startzeit heisst, die Nummer ist neu vergeben: naechster Kandidat.
    Sind alle neu vergeben, kommt die letzte fremde Startzeit zurueck, und
    `tote is None` wird rot (nie Skip)."""
    antwort = "keine Kandidaten"
    for kandidat in kandidaten:
        kandidat.griff_zu()
        antwort = pk._pid_start_time_iso(kandidat.pid)
        if antwort is None:
            return None
        assert antwort != kandidat.start, (
            f"Griff zu, aber Startzeit noch lesbar: {kandidat.start}")
    return antwort


@pytest.mark.skipif(os.name != "nt", reason="Prozess-Griffe (tests/_prozess.py) "
                    "gibt es nur unter Windows")
def test_pid_start_time_iso_ohne_zweitprozess(monkeypatch):
    """E2: Die Startzeit einer PID kommt ohne einen zweiten Prozess (kein
    PowerShell, kein tasklist) — lebende Nummer liefert ISO, tote Nummer None."""
    # Lokal statt oben: tests/_prozess.py braucht `_winapi` (nur Windows), die
    # uebrigen Tests dieser Datei nicht.
    from _prozess import griffe_bis_testende, tote_nummern_ohne_griff

    def verboten(*args, **kwargs):
        raise AssertionError(f"Zweitprozess gestartet: {args!r}")

    with griffe_bis_testende():
        # Kandidaten VOR dem Verbot: sie brauchen eigene Kindprozesse.
        kandidaten = tote_nummern_ohne_griff(pk._pid_start_time_iso)
        monkeypatch.setattr(subprocess, "run", verboten)
        monkeypatch.setattr(subprocess, "Popen", verboten)
        eigene = pk._pid_start_time_iso(os.getpid())
        tote = _startzeit_toter_nummer(kandidaten)
        monkeypatch.undo()
    assert eigene is not None, "eigene Nummer: keine Startzeit"
    assert datetime.fromisoformat(eigene).tzinfo is not None, eigene
    assert tote is None, f"tote Nummer muss None liefern (alle neu vergeben?): {tote}"
