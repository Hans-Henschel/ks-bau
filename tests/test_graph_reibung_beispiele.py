#!/usr/bin/env python3
"""Beispiel-Tests W-GRAPH-REIBUNG-1 (Initiative SYS-GRAPH-PLANPHASE-01).

Geschrieben VOR dem Code-Bau vom Test-Schreiber (nicht der Bauer), nach
`WFB-BEISPIELE-01`. Quelle der vier Beispiele: Bauplan
`<Archiv>/vorhaben/BAUPLAN_SYS-GRAPH-PLANPHASE-01_W-REIBUNG.md`,
Abschnitt "Beispiele zur Abnahme" (von Hans am 2026-10-28 mit "1" abgenommen).
Jeder Test traegt als Docstring den Beispiel-Satz.

Aufbau (ohne Netz, ohne Modell, ohne echten Graph-Lauf): dieselben Seams wie
`tests/test_graph_starter.py` —
  * `status` laeuft gegen eine geschriebene
    Lauf-Quittung (`gs._lauf_dateiname`, `gs._schreibe_json_atomar`) und einen
    ECHTEN LangGraph-SqliteSaver-Faden (kein Mock des Checkpoints);
  * `starte` laeuft ueber die eine Prozess-Naht `gs._starte_lauf` (Recorder),
    es startet kein Prozess.
Die Zustaende werden so erzeugt:
  fertig      Endmarke exit_code 0 + Faden mit Graph-Ende
  Fehlerende  Endmarke exit_code 1
  Halt        Endmarke exit_code 2 + Faden mit offenem statischen Halt
  tot         tote Prozess-Nummer, keine Endmarke
  laeuft      lebende Nummer (dieser Test) mit passender OS-Startzeit
  unbestimmbar  keine Quittung bzw. lebende Nummer mit abweichender Startzeit

Anker im Wortlaut (bindend, Bauplan Z. 69): `Testphase Graph`,
`MEMO_Graph-Betriebsbefunde.md`.
"""
import ctypes
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "scripts"))
from _prozess import schreibe_bau_auftrag  # noqa: E402
import graph_starter as gs  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Der Zustand 'laeuft' braucht einen echten lebenden Prozess mit passender OS-Startzeit, und der Checkpoint ist ein echter LangGraph-SqliteSaver-Faden; ein Mock prueft Prozess-Erkennung und Faden nicht",
    zustaendig="SYS-GRAPH-PLANPHASE-01",
)

ANKER_ZEILE = "Testphase Graph"
ANKER_AKTE = "MEMO_Graph-Betriebsbefunde.md"
SET_ID = "ticket-9001"


# ---------------------------------------------------------------------------
# Fixtures / Hilfen (Seams aus tests/test_graph_starter.py)
# ---------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def _lauf_dir_isoliert(tmp_path, monkeypatch):
    """Logs/Quittungen des Starters landen im Testordner, nicht im Repo."""
    monkeypatch.setattr(gs, "_LAUF_DIR", str(tmp_path / "graph_laeufe"))


_TOTE_PID_HANDLES = []


def _prozess_handle_offen(pid):
    """Win32-Handle auf das beendete Prozessobjekt: haelt die Nummer bis zum
    Testende belegt (Windows vergibt sie sonst neu). Ausserhalb Windows None."""
    if os.name != "nt":
        return None
    k32 = ctypes.windll.kernel32
    k32.OpenProcess.restype = ctypes.c_void_p
    k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    handle = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        raise OSError(f"OpenProcess({pid}) fehlgeschlagen, Fehler {k32.GetLastError()}")
    return handle


@pytest.fixture(autouse=True)
def _tote_pid_handles_am_testende_schliessen():
    vorher = len(_TOTE_PID_HANDLES)
    try:
        yield
    finally:
        k32 = ctypes.windll.kernel32 if os.name == "nt" else None
        while len(_TOTE_PID_HANDLES) > vorher:
            popen, handle = _TOTE_PID_HANDLES.pop()
            if handle:
                k32.CloseHandle(ctypes.c_void_p(handle))
            del popen


def _tote_pid():
    """Eine nachweislich beendete Prozess-Nummer (eigener, sofort endender Prozess)."""
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait(timeout=60)
    _TOTE_PID_HANDLES.append((p, _prozess_handle_offen(p.pid)))
    return p.pid


def _iso(dt):
    return dt.isoformat()


def _echte_startzeit():
    """OS-Startzeit der eigenen (lebenden) Test-Nummer, sonst Test ueberspringen."""
    echt = gs._pk()._pid_start_time_iso(os.getpid())
    if echt is None:
        pytest.skip("OS-Startzeit des eigenen Prozesses nicht ermittelbar")
    return echt


def _versetzt(iso, sekunden):
    return _iso(gs._zeitpunkt_iso(iso) + timedelta(seconds=sekunden))


def _ticket_ordner(tmp_path, nr="4711"):
    """W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: Wegwerf-Ticket-Ordner `<tmp>/<nr>` mit Zweig
    `ticket/<nr>-probe` (der Starter laeuft nur dort)."""
    ordner = tmp_path / "tickets" / nr
    ordner.mkdir(parents=True)
    plan = ordner / _ort_wurzeln.REL_VORHABEN / "bau-system" / "2022-sys-schlank-01-e4-rest" / "BAUPLAN_SYS-GRAPH-PLANPHASE-01.md"
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text("# Plan\n", encoding="utf-8")  # #1807: Vorflug verlangt das Plan-Doc
    for befehl in (["init", "-q", "-b", f"ticket/{nr}-probe"],
                   ["add", "-A"],
                   ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q",
                    "--allow-empty", "-m", "probe"]):
        subprocess.run(["git", "-C", str(ordner)] + befehl, check=True,
                       capture_output=True)
    return ordner


def _faden_schreiben(db, welle, interrupt_=False):
    """Echten LangGraph-SqliteSaver-Faden (thread_id = welle) schreiben: fertig
    oder mit offenem statischem Halt vor `build_node`."""
    import sqlite3
    from langgraph.checkpoint.sqlite import SqliteSaver
    from langgraph.graph import END, START, StateGraph
    from graph_prototype_w_graph2 import GraphState

    def knoten(state):
        return {"welle_id": welle}

    g = StateGraph(GraphState)
    g.add_node("plan_node", knoten)
    g.add_node("build_node", knoten)
    g.add_edge(START, "plan_node")
    g.add_edge("plan_node", "build_node")
    g.add_edge("build_node", END)
    conn = sqlite3.connect(str(db), check_same_thread=False)
    try:
        c = g.compile(checkpointer=SqliteSaver(conn))
        try:
            c.invoke({"welle_id": welle, "steuer_profil_name": "vor_bau",
                      "steuer_profil_halt_vor": ["build_node"],
                      "steuer_profil_halt_nach": []},
                     config={"configurable": {"thread_id": welle}},
                     interrupt_before=["build_node"] if interrupt_ else [])
        except BaseException:  # noqa: BLE001 — der Halt ist hier das Ziel
            pass
    finally:
        conn.close()
    stand = gs._gp().checkpoint_stand(str(db), welle)
    assert not stand["fehler"], stand
    assert stand["vorhanden"] and stand["ts"], stand
    return stand


def _quittung_schreiben(welle, run_id, **felder):
    pfad = gs._lauf_dateiname(welle, run_id, "json")
    daten = {"run_id": run_id, "welle_id": welle, "set_id": SET_ID,
             "pid": _tote_pid(), "started_at": None, "log": None,
             "checkpoint_db": None}
    daten.update(felder)
    gs._schreibe_json_atomar(pfad, daten)
    return pfad


def _status_lauf(tmp_path, welle, run_id, db):
    return gs.main(["status", "--welle-id", welle, "--set-id", SET_ID,
                    "--checkpoint-db", str(db), "--run-id", run_id])


def _ende(rc, run_id):
    return {"run_id": run_id, "exit_code": rc,
            "finished_at": _iso(datetime.now(timezone.utc))}


def _ende_fall(tmp_path, welle, run_id, rc, interrupt_=False, log_text=None):
    """Lauf mit toter Nummer und eigener Endmarke `rc`; Faden vorher geschrieben
    (liegt damit in der Lebenszeit des Laufs)."""
    db = tmp_path / "cp.sqlite"
    _faden_schreiben(db, welle, interrupt_=interrupt_)
    felder = {"started_at": _iso(datetime.now(timezone.utc) - timedelta(hours=1)),
              "checkpoint_db": str(db), "ende": _ende(rc, run_id)}
    if log_text is not None:
        log = tmp_path / (run_id + ".log")
        log.write_text(log_text, encoding="utf-8")
        felder["log"] = str(log)
    _quittung_schreiben(welle, run_id, **felder)
    return db


def _tot_fall(tmp_path, welle, run_id):
    """Lauf mit toter Nummer ohne Endmarke."""
    db = tmp_path / "cp.sqlite"
    start = _iso(datetime.now(timezone.utc) - timedelta(hours=1))
    pid = _tote_pid()
    _faden_schreiben(db, welle)
    _quittung_schreiben(welle, run_id, pid=pid, started_at=start,
                        checkpoint_db=str(db))
    return db


def _reibung_zeilen(out):
    return [z for z in out.splitlines() if ANKER_ZEILE in z]


def _genau_eine_reibungs_zeile(out):
    zeilen = _reibung_zeilen(out)
    assert len(zeilen) == 1, \
        "erwartet genau eine Zeile mit %r, gefunden %d:\n%s" % (ANKER_ZEILE, len(zeilen), out)
    assert ANKER_AKTE in zeilen[0], \
        "Zeile nennt %r nicht:\n%s" % (ANKER_AKTE, zeilen[0])
    return zeilen[0]


# ===========================================================================
# Beispiel 1 - fertig
# ===========================================================================
def test_beispiel_1_fertig_zeigt_genau_eine_reibungs_zeile(tmp_path, capsys):
    """`status` bei Zustand "fertig" (Rückgabe 0) enthält neben `Zustand: fertig`
    genau eine Zeile mit `Testphase Graph` und `MEMO_Graph-Betriebsbefunde.md`."""
    welle, run_id = "W-RB-FERTIG", "fertig-1"
    db = _ende_fall(tmp_path, welle, run_id, 0)
    assert _status_lauf(tmp_path, welle, run_id, db) == 0
    out = capsys.readouterr().out
    assert "Zustand: fertig" in out, out
    _genau_eine_reibungs_zeile(out)


# ===========================================================================
# Beispiel 2 - Halt, Fehlerende, tot
# ===========================================================================
def test_beispiel_2_halt_zeigt_genau_eine_reibungs_zeile(tmp_path, capsys, monkeypatch):
    """`status` bei Zustand "Halt" (Rückgabe 2) enthält genau eine solche Zeile;
    der Rückgabewert bleibt 2."""
    welle, run_id = "W-RB-HALT", "halt-1"
    monkeypatch.setattr(gs._gp(), "REPO_ROOT", tmp_path)
    db = _ende_fall(tmp_path, welle, run_id, 2, interrupt_=True,
                    log_text="[PROFIL-HALT] Halt\n")
    monkeypatch.setattr(gs._gp(), "faden_steuere_stand", lambda d, t: {
        "fehler": None, "vorhanden": True, "next": ["knoten_x"],
        "werte": {"welle_id": welle, "steuer_profil_name": "vor_bau"},
        "halt_art": "statisch"})
    assert _status_lauf(tmp_path, welle, run_id, db) == 2
    out = capsys.readouterr().out
    assert "Zustand: Halt" in out, out
    _genau_eine_reibungs_zeile(out)


def test_beispiel_2_fehlerende_zeigt_genau_eine_reibungs_zeile(tmp_path, capsys):
    """`status` bei Zustand "Fehlerende" (Rückgabe 1) enthält genau eine solche
    Zeile; der Rückgabewert bleibt 1."""
    welle, run_id = "W-RB-FEHLER", "fehler-1"
    db = _ende_fall(tmp_path, welle, run_id, 1)
    assert _status_lauf(tmp_path, welle, run_id, db) == 1
    out = capsys.readouterr().out
    assert "Zustand: Fehlerende" in out, out
    _genau_eine_reibungs_zeile(out)


def test_beispiel_2_fehlerende_erfolg_ohne_graph_ende_zeigt_eine_zeile(tmp_path, capsys):
    """Zweite Fehlerende-Stelle (Endmarke 0, Graph hat sein Ende nicht erreicht):
    Rückgabe 1, genau eine solche Zeile."""
    welle, run_id = "W-RB-FEHLER-B", "fehler-b"
    db = _ende_fall(tmp_path, welle, run_id, 0, interrupt_=True)
    assert _status_lauf(tmp_path, welle, run_id, db) == 1
    out = capsys.readouterr().out
    assert "Zustand: Fehlerende" in out, out
    _genau_eine_reibungs_zeile(out)


def test_beispiel_2_tot_zeigt_genau_eine_reibungs_zeile(tmp_path, capsys):
    """`status` bei Zustand "tot" (Rückgabe 1) enthält genau eine solche Zeile;
    der Rückgabewert bleibt 1. (W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: ohne
    Laufreservierung, die gibt es nicht mehr.)"""
    welle, run_id = "W-RB-TOT", "tot-1"
    db = _tot_fall(tmp_path, welle, run_id)
    assert _status_lauf(tmp_path, welle, run_id, db) == 1
    out = capsys.readouterr().out
    assert "Zustand: tot" in out, out
    _genau_eine_reibungs_zeile(out)


# ===========================================================================
# Beispiel 3 - läuft, nicht sicher bestimmbar: keine Zeile
# ===========================================================================
def test_beispiel_3_laeuft_ohne_reibungs_zeile(tmp_path, capsys, monkeypatch):
    """`status` bei "läuft" (Rückgabe 0) enthält keine Zeile mit `Testphase Graph`."""
    welle, run_id = "W-RB-LAEUFT", "laeuft-1"
    # Der Steuer-Stand-Lesepfad verlangt die Checkpoint-DB im Worktree; wie
    # `_status_halt_stub` in test_graph_starter.py zeigt der Worktree auf tmp_path.
    monkeypatch.setattr(gs._gp(), "REPO_ROOT", tmp_path)
    db = tmp_path / "cp.sqlite"
    _faden_schreiben(db, welle)
    _quittung_schreiben(welle, run_id, pid=os.getpid(),
                        started_at=_echte_startzeit(), checkpoint_db=str(db))
    assert _status_lauf(tmp_path, welle, run_id, db) == 0
    out = capsys.readouterr().out
    assert "Zustand: läuft" in out, out
    assert ANKER_ZEILE not in out, out


def test_beispiel_3_nicht_sicher_bestimmbar_ohne_quittung_ohne_reibungs_zeile(
        tmp_path, capsys):
    """`status` bei "nicht sicher bestimmbar" (Rückgabe 3, keine Quittung) enthält keine Zeile mit `Testphase Graph`."""
    welle = "W-RB-UNBEKANNT"
    db = tmp_path / "cp.sqlite"
    assert _status_lauf(tmp_path, welle, "gibt-es-nicht", db) == 3
    out = capsys.readouterr().out
    assert "nicht sicher bestimmbar" in out, out
    assert ANKER_ZEILE not in out, out


def test_beispiel_3_nicht_sicher_bestimmbar_abweichende_startzeit_ohne_zeile(
        tmp_path, capsys):
    """`status` bei "nicht sicher bestimmbar" (Rückgabe 3, lebende Nummer mit
    abweichender Startzeit, keine Endmarke) enthält keine Zeile mit
    `Testphase Graph`."""
    welle, run_id = "W-RB-UNSICHER", "unsicher-1"
    db = tmp_path / "cp.sqlite"
    _faden_schreiben(db, welle)
    _quittung_schreiben(welle, run_id, pid=os.getpid(),
                        started_at=_versetzt(_echte_startzeit(), 1.5),
                        checkpoint_db=str(db))
    assert _status_lauf(tmp_path, welle, run_id, db) == 3
    out = capsys.readouterr().out
    assert "nicht sicher bestimmbar" in out, out
    assert ANKER_ZEILE not in out, out


# ===========================================================================
# Beispiel 4 - Start
# ===========================================================================
class _Recorder:
    """Ersetzt die Prozess-Naht `_starte_lauf`: es startet kein Prozess."""

    def __init__(self):
        self.calls = []

    def __call__(self, argv, python, log_pfad):
        self.calls.append(list(argv))
        return gs.LaufStart(4242, None)


def _basis_args(tmp_path):
    bau = tmp_path / "baum"
    bau.mkdir(exist_ok=True)
    testdir = bau / "tests"
    testdir.mkdir(exist_ok=True)
    task = tmp_path / "auftrag.md"
    schreibe_bau_auftrag(task)
    prompt = tmp_path / "pruef.md"
    prompt.write_text("Pruefung", encoding="utf-8")
    return [
        "--plan-doc", _REL_VORHABEN + "/bau-system/2022-sys-schlank-01-e4-rest/BAUPLAN_SYS-GRAPH-PLANPHASE-01.md",
        # SYS-HELFER-FREIGABE-01 B.5 (E2): der Starter prueft die Bau-Freigabe
        # vor dem Graph-Start; `kimi-for-coding/k3` traegt keine. Freigegeben
        # fuer CLI opencode ist `opencode-go/deepseek-v4.1-flash`.
        "--build-cli", "opencode", "--build-model", "opencode-go/deepseek-v4.1-flash",
        "--plan-modell", "claude-sonnet-5-5",
        "--build-task-file", str(task), "--prompt-file", str(prompt),
        "--build-out-dir", str(bau), "--test-path", str(testdir),
        "--konzept-doc", "keins", "--hauptplan-doc", str(prompt),
    ]


def test_beispiel_4_start_hinweis_folgt_der_gestartet_zeile(tmp_path, monkeypatch, capsys):
    """Die Start-Ausgabe eines erfolgreichen Starts enthält nach der Zeile
    `Lauf gestartet, vom Terminal geloest` einen Hinweis mit `Testphase Graph`
    und `MEMO_Graph-Betriebsbefunde.md`; Rückgabe 0, die bisherige Zeile bleibt
    unverändert."""
    rec = _Recorder()
    monkeypatch.setattr(gs, "_starte_lauf", rec)
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: der Start braucht einen Ticket-Ordner.
    monkeypatch.setattr(gs, "REPO_ROOT", _ticket_ordner(tmp_path))
    rc = gs.main(_basis_args(tmp_path))
    out = capsys.readouterr().out
    assert rc == 0, out
    assert len(rec.calls) == 1, rec.calls
    zeilen = out.splitlines()
    gestartet = [i for i, z in enumerate(zeilen)
                 if "Lauf gestartet, vom Terminal geloest" in z]
    assert len(gestartet) == 1, out
    # bisherige Zeile unveraendert (Anfang im Wortlaut des heutigen Codes)
    assert zeilen[gestartet[0]].startswith(
        "[graph-starter] \U0001F7E2 Lauf gestartet, vom Terminal geloest. "
        "Stand abfragen: graph_starter.py status --welle-id ticket-4711"), zeilen[gestartet[0]]
    hinweis = [i for i, z in enumerate(zeilen)
               if ANKER_ZEILE in z and ANKER_AKTE in z]
    assert len(hinweis) == 1, "erwartet genau einen Start-Hinweis:\n%s" % out
    assert hinweis[0] > gestartet[0], \
        "Hinweis muss NACH der Zeile 'Lauf gestartet, vom Terminal geloest' stehen:\n%s" % out

# W-GRAPH-ABSCHLUSS-KNOTEN-1: entfallene Parameter-Faelle sind per Commit-Zeile Test-entfernt abgemeldet.
