#!/usr/bin/env python3
"""Beispiel-Tests W-GRAPH-RECLAIM-NACH-TOD-1 (Initiative SYS-GRAPH-PLANPHASE-01).

Quelle: Bauplan
`BAUPLAN_SYS-GRAPH-PLANPHASE-01_W-RECLAIM-NACH-TOD.md` (Archiv),
Abschnitt "Beispiele zur Abnahme". Anlass: Betriebsbefund 17
(Befund-Akte `MEMO_Graph-Betriebsbefunde.md:519-533`).

W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: der Graph laeuft nur noch im Ticket-Ordner und
fasst die Sperrtafel nicht mehr an; die Graph-Teile der Beispiele sind entfernt.
W-ABBAU-4D (#1004): der Hand-Weg (Beispiele 1, 3 bis 6 ueber die fruehere Sperrtafel,
das fruehere Anmelde-Skript, `welle_claim`) entfiel mit dem Loeschen dieser Module. Es bleibt
Beispiel 7 als Auswertung von `graph_starter status` ohne Tafel-Teil.

Aufbau (ohne Netz, ohne Modell, ohne Bau-Unterprozess): tote Lauf-Reservierung =
Quittung auf eine nachweislich beendete PID.
"""
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="eine nachweislich tote PID entsteht nur aus einem echten, beendeten Kindprozess; eine erfundene PID koennte zufaellig leben",
    zustaendig="SYS-GRAPH-PLANPHASE-01",
)

REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = str(REPO_ROOT / "scripts")
for _p in (str(REPO_ROOT), _SCRIPTS):
    if _p not in sys.path:
        sys.path.insert(0, _p)


WELLE = "TEST-RECLAIM-NACH-TOD-1"
SET_KENNUNG = "ticket-9001"
RUN_ID = "lauf-tot-1"


# ---------------------------------------------------------------------------
# Hilfen
# ---------------------------------------------------------------------------
_TOTE_PROZESSE = []     # haelt das Prozess-Objekt (Windows: PID bleibt belegt)


def _tote_pid():
    """PID eines nachweislich beendeten Prozesses (Muster tests/test_graph_starter.py:818-834)."""
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait(timeout=60)
    _TOTE_PROZESSE.append(p)
    return p.pid


def _iso(dt):
    return dt.isoformat()


def _ausgabe(capsys):
    got = capsys.readouterr()
    return got.out + got.err


# ===========================================================================
# E1 — erst abbrechen, dann anmelden (Beispiele 1–3)
# ===========================================================================


# ===========================================================================
# E3 — Neuanmeldung ohne stillen Verlust (Beispiele 4–6)
# ===========================================================================


# ===========================================================================
# E4(a) — letzter Schritt ehrlich (Beispiel 7)
# ===========================================================================
def test_beispiel7_fehlende_startzeit_wird_laut_auswertung_bricht_nicht_ab(
        tmp_path, monkeypatch, capsys):
    """Gegeben eine spaetere Quittung derselben Welle ohne lesbare Startzeit,
    wenn die Abfrage den letzten Schritt zuordnet, dann nennt sie die Datei und
    "Startzeit nicht lesbar — nicht als Grenze verwendet"; weil die obere Grenze
    dann unbestimmt ist, nennt sie den letzten Schritt "nicht sicher zuordenbar"
    und keinen womoeglich fremden Knoten. Erwartet: die Zeile mit Dateinamen,
    "letzter Schritt: nicht sicher zuordenbar", plus der bisherige Zustand (tot,
    Exit 1). (W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: `status` liest die Sperrtafel nicht
    mehr, der Tafel-Teil — Vermerk und Raeumung — entfaellt.)"""
    import sqlite3

    import graph_prototype_w_graph2 as gp
    import graph_starter as gs
    from langgraph.checkpoint.sqlite import SqliteSaver
    from langgraph.graph import END, START, StateGraph

    monkeypatch.setattr(gs, "_LAUF_DIR", str(tmp_path / "graph_laeufe"))
    db = str(tmp_path / "faden.sqlite")
    # Echter Faden (thread_id = welle_id, Muster
    # test_graph_starter._faden_schreiben): `status` liest ihn wie im Betrieb.
    g = StateGraph(gp.GraphState)
    g.add_node("plan_node", lambda state: {"welle_id": WELLE})
    g.add_edge(START, "plan_node")
    g.add_edge("plan_node", END)
    conn = sqlite3.connect(db, check_same_thread=False)
    try:
        g.compile(checkpointer=SqliteSaver(conn)).invoke(
            {"welle_id": WELLE}, config={"configurable": {"thread_id": WELLE}})
    finally:
        conn.close()
    stand = gp.checkpoint_stand(db, WELLE)
    assert not stand["fehler"] and stand["vorhanden"], stand
    assert stand["letzter_knoten"], "Vorbedingung: ein Knoten, der fremd sein koennte"

    def quittung(run_id, **felder):
        pfad = gs._lauf_dateiname(WELLE, run_id, "json")
        gs._schreibe_json_atomar(pfad, {
            "run_id": run_id, "welle_id": WELLE, "set_id": SET_KENNUNG, "log": None,
            "checkpoint_db": db, **felder})
        return pfad

    quittung(RUN_ID, pid=_tote_pid(),
             started_at=_iso(datetime.now(timezone.utc) - timedelta(hours=1)))
    dateiname = Path(quittung("lauf-spaeter-2", pid=None, started_at=None)).name
    capsys.readouterr()

    rc = gs.main(["status", "--welle-id", WELLE, "--set-id", SET_KENNUNG,
                  "--checkpoint-db", db, "--run-id", RUN_ID])
    text = _ausgabe(capsys)

    probleme = []
    if rc != 1:
        probleme.append("Exit nicht 1 (bisheriger Zustand 'tot'): %s" % rc)
    if "Zustand: tot" not in text:
        probleme.append("bisheriger Zustand 'tot' fehlt")
    meldung = [z for z in text.splitlines() if dateiname in z]
    if not meldung:
        probleme.append("Dateiname %s nicht genannt" % dateiname)
    elif not any("Startzeit nicht lesbar — nicht als Grenze verwendet" in z
                 for z in meldung):
        probleme.append("Zeile mit Dateiname sagt nicht 'Startzeit nicht lesbar — "
                        "nicht als Grenze verwendet': %r" % meldung)
    if "letzter Schritt: nicht sicher zuordenbar" not in text:
        probleme.append("'letzter Schritt: nicht sicher zuordenbar' fehlt")
    if stand["letzter_knoten"] in text:
        probleme.append("womoeglich fremder Knoten genannt: %s" % stand["letzter_knoten"])
    assert not probleme, "; ".join(probleme) + " | Ausgabe: " + text

# W-GRAPH-ABSCHLUSS-KNOTEN-1: entfallene Graph-Tests sind per Commit-Zeile Test-entfernt abgemeldet.
