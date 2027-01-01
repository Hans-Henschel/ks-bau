#!/usr/bin/env python3
"""Beispiel-Tests W-GRAPH-LAUF-UEBERLEBT-1 (Initiative SYS-GRAPH-PLANPHASE-01).

Geschrieben VOR dem Code-Bau vom Test-Schreiber (nicht der Bauer), nach
`WFB-BEISPIELE-01`. Quelle der Beispiele: Bauplan
`<Archiv>/vorhaben/BAUPLAN_SYS-GRAPH-PLANPHASE-01_W-LAUF-UEBERLEBT.md`,
Abschnitt "Beispiele zur Abnahme" (von Hans am 2026-10-20 mit "a" abgenommen).
Jeder Test traegt als Docstring den Beispiel-Satz. W-GRAPH-ABSCHLUSS-KNOTEN-1
E2: die Sperrtafel-Teile (Lease, Raeumung mit Vermerk, Tafel bleibt gleich)
entfallen; Zustandsquelle der Abfrage ist der Quittungs-Vertrag (Quittung,
Prozess, Faden) — der Starter schreibt nur seine Quittung, nie die Tafel.

Aufbau (ohne Netz, ohne Modell, ohne echten Graph-Langlauf):
  * Ein kleiner deterministischer PROBE-Kindprozess ersetzt den Graphen. Er
    wird dem Starter ueber die vorhandene Konstante `graph_starter._GRAPH`
    untergeschoben, die Test-Wrapper-Skripte setzen sie im Starter-Prozess.
  * Der Probe-Prozess haelt an einer SCHRANKE (Datei `release` im Kontroll-
    ordner, abgeleitet aus dem durchgereichten `--state-out`) und schreibt
    einen echten LangGraph-SqliteSaver-Faden (thread_id = welle_id, wie im
    echten Graphen) in die durchgereichte `--checkpoint-db`.
    Keine geschaetzte Sekundengrenze: Zeitwerte unten sind nur Sicherheits-
    kappen gegen Haenger, nie Pruefgroesse.
  * Kennung (W-GRAPH-ABSCHLUSS-KNOTEN-1 E2): der Zweig-/Ordner-Pruefung des
    Starters ist hier NICHT Gegenstand (die prueft test_graph_abschluss_
    beispiele.py); der Wrapper legt die Kennung auf Ticket 42 fest
    (`gs._ticket_identitaet`), Welle- und Set-ID sind beide `ticket-42`.
  * Isolation: jede Test-Instanz faehrt ihren EIGENEN Lauf-Ordner
    (`graph_starter._LAUF_DIR` im Wegwerf-Ordner des Tests), so dass Lauf-
    Quittungen und Logs sich nie ueberschneiden, auch unter xdist.
  * Checkpoint-DB: die Abfrage liest den Faden der Welle — der Speicher liegt
    im realen Laufzeit-Ordner (`_runtime/`), mit eigenem Datei-Hash je
    Test-Instanz, wie bisher.

ANNAHMEN (der Soll-Vertrag laesst diese Namen offen - Plan "Soll-Vertrag:
Start, Status und Lease" und E2). Sie stehen gesammelt hier, damit der
Bauer/Abnehmer sie an EINER Stelle sieht:
  A1  Status-Abfrage = Unterbefehl `status` des Starters mit den Schaltern
      --welle-id --set-id [--run-id] [--checkpoint-db].
  A2  Start-Rueckgabe (stdout) traegt je eine Zeile "Lauf-ID: <id>",
      "PID: <zahl>", "Log: <absoluter Pfad>" (optional "Quittung: <Pfad>").
  A3  Status-Ausgabe nennt die Zustaende als Woerter: laeuft, tot, fertig,
      Go-Halt, Fehlerende, "nicht sicher bestimmbar"; beim Go-Halt den
      Fingerabdruck und "--fortsetzen go:<fp>".
  A4  Zustand nach Todesnachweis lautet "tot"; die Abfrage schreibt nichts
      (kein Raeumen mehr — dies ist erst seit dem Umbau auf den Ticket-
      Ordner so, W-GRAPH-ABSCHLUSS-KNOTEN-1 E2).
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Beispiele starten den Graph-Starter und einen Probe-Kindprozess wirklich als Prozess und messen Quittung, Prozess-Zustand und Faden; eine Attrappe belegte das Ueberleben des Laufs nicht",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPTS = str(REPO_ROOT / "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

from _prozess import (schreibe_bau_auftrag, LEBT, TOT, UNBESTIMMBAR,  # noqa: E402
                      griffe_bis_testende, halte)
import wurzeln  # noqa: E402  (der EINE Wegwerf-Ort: `_runtime/` am Wurzel-Ordner)
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

#: Kennung eines Ticket-Laufs — A2 des Bauplans: Welle-ID und Set-ID sind
#: beide `ticket-<nr>` (W-GRAPH-ABSCHLUSS-KNOTEN-1 E2).
WELLE = "ticket-42"
SET_ID = "ticket-42"
# #1807: der Starter-Vorflug verlangt ein vorhandenes Plan-Doc im Repo.
# SYS-GRAPH-PFLEGE-01, Pruefung Runde 2: das Papier nennt keinen Regel-Pfad
# im vollen Text — der Vorflug (f) weist Papiere mit Listen-Pfad-Nennungen
# ab; das alte Standard-Papier listet docs/rules/.
PLAN_DOCS = [_REL_VORHABEN + "/bau-system/2022-sys-schlank-01-e4-rest/BAUPLAN_SYS-GRAPH-PLANPHASE-01_W-FENSTER.md"]

#: Sicherheitskappen gegen Haenger (keine Pruefgroessen, siehe Modulkopf).
#: Wert 60 s / Schaden (belegt): Lauf 41118321541 wurde bei 25 s rot, Allein-Dauer
#: je Starter-Aufruf 2,10 s (Maximum aus 8 Laeufen, 2026-10-26) / ⚠ BAUCH nur fuer
#: die Groesse 60 s (BAUPLAN_SYS-TESTBAU-01, Liste der Fristen), ohne Einzelmessung
#: unter Last / Folge: ein Starter, der nie zurueckkehrt, wird nach 60 s rot mit
#: "Starter kehrt nicht zurueck ...".
START_KAPPE_S = 60
#: Wert 60 s / Quelle: gemessene Wartezeit "Probe bis zur Schranke" 1,63 s
#: (Maximum aus 8 Laeufen, 2026-10-26) - 60 s sind ca. 37x / Folge: eine nie
#: erfuellte Wartebedingung wird nach 60 s rot.
WARTE_KAPPE_S = 60
#: Wert 40 s / Quelle: gemessene Statusabfrage 1,81 s allein und 4,8 s unter
#: 96 % CPU (Maximum, 2026-10-26) - 40 s sind ca. 8x des belasteten Werts /
#: Folge: eine haengende Statusabfrage wird nach 40 s rot mit der benannten
#: Meldung aus `_fahre`.
STATUS_KAPPE_S = 40
#: Wert 20 s / Quelle: gemessenes taskkill 0,24 s (Maximum aus 5 Laeufen,
#: 2026-10-26), Reap und Rohr-Schluss danach < 1 s - 20 s sind ca. 20x /
#: Folge: schliesst das Kind seine Rohre nach taskkill nicht oder
#: verschwindet die PID nicht, liefert der Test "<keine Ausgabe>" bzw. wird
#: rot (kein unbegrenztes Warten).
NACH_KILL_KAPPE_S = 20
#: Wert 30 s / Quelle: gemessenes taskkill 0,24 s (Maximum aus 5 Laeufen,
#: 2026-10-26) - 30 s sind ca. 125x / Folge: haengt das Fremdprogramm
#: taskkill, bricht der Test mit TimeoutExpired ab (rot) statt unbegrenzt zu
#: warten.
TASK_KILL_KAPPE_S = 30
#: Wert 20 s / Quelle: gemessene WMI-Abfrage ueber powershell.exe 0,43 s
#: (Maximum aus 8 Laeufen, 2026-10-26) - 20 s sind ca. 47x / Folge: bei
#: Ueberschreitung gilt ein Prozess als NICHT verifiziert und wird nicht hart
#: beendet (sichere Seite; die Probe endet ueber `release` oder ihren eigenen
#: 90-s-Watchdog selbst).
WMI_KAPPE_S = 20
#: Wert 15 s / Quelle: gemessene Sitzungs-Beendigung nach Job-Schliessen < 1 s
#: / Folge: haengt die Sitzung, wird der Test nach 15 s rot.
SITZUNG_KAPPE_S = 15

# ---------------------------------------------------------------------------
# Probe-Kindprozess (ersetzt den Graphen; kein Produktiv-Code)
# ---------------------------------------------------------------------------
PROBE_QUELLE = textwrap.dedent('''\
    import argparse, hashlib, json, os, sqlite3, sys, time
    for _k in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", "LANGSMITH_TRACING_V2"):
        os.environ[_k] = "false"
    from pathlib import Path
    from typing import TypedDict
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    from langgraph.checkpoint.sqlite import SqliteSaver
    from langgraph.graph import END, START, StateGraph

    ap = argparse.ArgumentParser(allow_abbrev=False)
    ap.add_argument("--state-out")
    ap.add_argument("--checkpoint-db")
    ap.add_argument("--welle-id")
    ap.add_argument("--build-cli")
    ap.add_argument("--build-model")
    ap.add_argument("--fortsetzen", default=None)
    a, _rest = ap.parse_known_args()
    ctrl = Path(a.state_out).parent
    (ctrl / ("argv_%d.json" % time.time_ns())).write_text(
        json.dumps(sys.argv[1:]), encoding="utf-8")
    mf = ctrl / "mode"
    mode = mf.read_text(encoding="utf-8").strip() if mf.exists() else "ende"

    def warten():
        # Wert 90 s / Quelle: obere Grenze der Haltezeit ist die Testdauer -
        # gemessen 2026-10-26: Beispiel 1 allein 7,4 s, im Paar-Lauf 6,8 s,
        # laengster Einzeltest der Datei 10,4 s; 90 s sind >= 8x / Folge: eine
        # verwaiste Probe (der Test-Prozess ist abgestuerzt) beendet sich nach
        # 90 s selbst mit Exit 3, statt die Maschine weiter zu belegen.
        ende = time.time() + 90          # Watchdog gegen verwaiste Probe
        while not (ctrl / "release").exists():
            if time.time() > ende:
                print("probe: watchdog", flush=True)
                os._exit(3)
            time.sleep(0.1)

    class S(TypedDict, total=False):
        welle_id: str
        build_cli: str
        build_model: str
        steuer_profil_name: str
        plan: str
        ergebnis: str
        abbruch_grund: str
        steuer_profil_halt_vor: list
        erwarteter_plan_fp: str

    def probe_plan_knoten(state):
        print("probe: plan fertig", flush=True)
        return {"plan": "ok"}

    def antwort_halt_node(state):
        if a.fortsetzen is None:
            print("probe: wartet an Schranke", flush=True)
            warten()
        else:
            print("probe: fortgesetzt mit " + a.fortsetzen, flush=True)
        return {}

    def probe_bau_knoten(state):
        print("probe: bau laeuft", flush=True)
        if mode == "absturz":
            print("[BAU-GO] \\u23f8 Lauf haelt vor dem Bau", flush=True)
            os._exit(137)
        if mode == "fehler":
            return {"abbruch_grund": "probe-fehler"}
        return {"ergebnis": "ok"}

    db = a.checkpoint_db or str(ctrl / "cp.sqlite")
    conn = sqlite3.connect(db, check_same_thread=False)
    g = StateGraph(S)
    g.add_node("probe_plan_knoten", probe_plan_knoten)
    g.add_node("antwort_halt_node", antwort_halt_node)
    # Knotenname wie im echten Graph (build_node): get_state des Starters
    # liest den Faden mit dem echten Graph und kennt nur dessen Knoten.
    g.add_node("build_node", probe_bau_knoten)
    g.add_edge(START, "probe_plan_knoten")
    g.add_edge("probe_plan_knoten", "antwort_halt_node")
    g.add_edge("antwort_halt_node", "build_node")
    g.add_edge("build_node", END)
    # Geplante Go-Pause = STATISCHER Halt wie im echten Graph: Haltepunkt
    # vor dem Bau-Knoten (interrupt_before), im Faden als
    # steuer_profil_halt_vor dokumentiert, Fingerabdruck als erwarteter_plan_fp.
    halt_vor = ["build_node"] if mode == "halt" else []
    c = g.compile(checkpointer=SqliteSaver(conn), interrupt_before=halt_vor)
    cfg = {"configurable": {"thread_id": a.welle_id}}
    fp = hashlib.sha256((a.welle_id or "").encode()).hexdigest()
    print("probe: start", flush=True)
    if a.fortsetzen is not None:
        # Auch der Fortsetz-Lauf haelt an der Schranke, bis der Test den Griff hat.
        print("probe: wartet an Schranke", flush=True)
        warten()
        c.invoke(None, config=cfg)
    else:
        c.invoke({"plan": "", "welle_id": a.welle_id,
                  "build_cli": a.build_cli, "build_model": a.build_model,
                  "steuer_profil_name": "test",
                  "steuer_profil_halt_vor": halt_vor,
                  "erwarteter_plan_fp": fp if halt_vor else ""}, config=cfg)
    st = c.get_state(cfg)
    if st.next:
        print("[BAU-GO] \\u23f8 Lauf haelt vor dem Bau (Probe)", flush=True)
        print("  Plan-Fingerabdruck: " + fp, flush=True)
        sys.exit(2)
    if mode == "ende_irrefuehrend":
        print("FEHLER: Lauf endete mit Fehler", flush=True)
        sys.exit(0)
    print("probe: ende", flush=True)
    sys.exit(1 if (st.values or {}).get("abbruch_grund") else 0)
''')

WRAPPER_QUELLE = textwrap.dedent('''\
    import sys, time
    sys.path.insert(0, r"{scripts}")
    import graph_starter as gs
    gs._GRAPH = r"{probe}"
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: der Starter laeuft nur im Ticket-Ordner
    # und leitet die Kennung aus dem Zweig ab.Diese Tests pruefen das nicht
    # (das tut test_graph_abschluss_beispiele.py) — die Kennung steht fest:
    # Ticket 42.
    gs._ticket_identitaet = lambda: ("42", "ticket-42")
    # SYS-GRAPH-PFLEGE-02 E4: kein Zugangslisten-Abruf im Vorflug.
    import model_registry
    model_registry.pruefe_modellname = lambda cli, model, *a, **k: (True, "")
    # Eigene Lauf-Ablage je Test-Instanz: Quittungen und Logs gehen nicht
    # ueber Lafue-Grenzen (Isolation, siehe Modulkopf).
    gs._LAUF_DIR = r"{lauf_dir}"
    # Plan-Papier als Testdaten: der Vorflug liest es unter `gs.REPO_ROOT`.
    gs.REPO_ROOT = r"{papiere}"
    args = sys.argv[1:]
    bleibt = bool(args) and args[0] == "--bleibt"
    if bleibt:
        args = args[1:]
    rc = gs.main(args)
    sys.stdout.flush()
    if bleibt:
        print("SITZUNG-BEREIT rc=%s" % rc, flush=True)
        time.sleep(600)
    sys.exit(rc)
''')


# ---------------------------------------------------------------------------
# Hilfen
# ---------------------------------------------------------------------------
def _hart_beenden(pid):
    """Nur eigene Probeprozesse (PID stammt aus der Start-Rueckgabe)."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                       capture_output=True, stdin=subprocess.DEVNULL,
                       timeout=TASK_KILL_KAPPE_S)
    else:
        import signal
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass


def _ist_probe(pid):
    """Gehoert die PID wirklich zu einem Probe-Prozess dieser Datei?"""
    if os.name != "nt":
        return True
    try:
        r = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
             "(Get-CimInstance Win32_Process -Filter 'ProcessId=%d').CommandLine" % pid],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            stdin=subprocess.DEVNULL, timeout=WMI_KAPPE_S)
    except subprocess.TimeoutExpired:
        return False
    return "probe_graph.py" in (r.stdout or "")


def _warte(bedingung, kappe=WARTE_KAPPE_S):
    ende = time.time() + kappe
    while time.time() < ende:
        if bedingung():
            return True
        time.sleep(0.1)
    return bool(bedingung())


def _lies(pfad):
    try:
        return Path(pfad).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _hat(text, muster):
    return re.search(muster, text or "", re.I) is not None


class _Umg:
    """Wegwerf-Umgebung eines Tests: Probe, Wrapper, Kontrollordner, Lauf-Ablage."""

    def __init__(self, tmp):
        self.tmp = tmp
        self.ctrl = tmp / "ctrl"
        self.ctrl.mkdir()
        self.probe = self.ctrl / "probe_graph.py"
        self.probe.write_text(PROBE_QUELLE, encoding="utf-8")
        self.wrapper = self.ctrl / "starter_wrapper.py"
        # Lauf-Quittungen und Logs dieses Tests (W-GRAPH-ABSCHLUSS-KNOTEN-1
        # E2: der Starter legt sie unter `_LAUF_DIR` ab — je Test privat).
        self.lauf_dir = tmp / "graph_laeufe"
        self.lauf_dir.mkdir()
        papiere = tmp / "steuer"
        for rel in PLAN_DOCS:
            (papiere / rel).parent.mkdir(parents=True, exist_ok=True)
            (papiere / rel).write_text("# Plan (Testdaten)\n", encoding="utf-8")
        self.wrapper.write_text(
            WRAPPER_QUELLE.format(scripts=_SCRIPTS, probe=str(self.probe),
                                  lauf_dir=str(self.lauf_dir), papiere=str(papiere)),
            encoding="utf-8")
        # Die echte Status-Abfrage baut den Graphen read-only gegen diese DB;
        # sein Speichervertrag verlangt einen Ort im realen Laufzeit-Ordner,
        # nicht System-Temp (W-GRAPH-LAUF-UEBERLEBT-1: Speicher im Worktree).
        kennung = hashlib.sha256(str(tmp).encode()).hexdigest()[:20]
        self.cp_db = str(wurzeln.runtime_pfad(REPO_ROOT, "TEST-LU-" + kennung + ".sqlite"))
        # Kennung des Ticket-Laufs: fest Ticket 42 (Modulkopf).
        self.welle = WELLE
        self.griffe = []
        self.spuren = [self.cp_db, self.cp_db + "-wal", self.cp_db + "-shm"]

    # -- Probe steuern -----------------------------------------------------
    def modus(self, m):
        (self.ctrl / "mode").write_text(m, encoding="utf-8")

    def release(self):
        (self.ctrl / "release").write_text("go", encoding="utf-8")

    def schranke_zu(self):
        (self.ctrl / "release").unlink()

    def freigegeben(self):
        return (self.ctrl / "release").exists()

    # -- Start-Argumente (wie tests/test_graph_starter.py::_basis_args) -----
    def start_argv(self, extra=()):
        bau = self.tmp / "baum"
        (bau / "tests").mkdir(parents=True, exist_ok=True)
        task = self.tmp / "auftrag.md"
        schreibe_bau_auftrag(task)
        prompt = self.tmp / "pruef.md"
        prompt.write_text("Pruefung", encoding="utf-8")
        # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: ohne --set-id/--welle-id/--files/
        # --substance/--klasse/--main-root — die Kennung folgt aus dem
        # Ticket-Zweig (im Wrapper auf Ticket 42 festgelegt).
        return [
            "--plan-doc", PLAN_DOCS[0],
            # SYS-HELFER-FREIGABE-01 B.5 (E2): der Starter prueft die Bau-Freigabe
            # vor dem Graph-Start; `kimi-for-coding/k3` traegt keine. Freigegeben
            # fuer CLI opencode ist `opencode-go/deepseek-v4.1-flash`.
            "--build-cli", "opencode", "--build-model", "opencode-go/deepseek-v4.1-flash",
            "--plan-modell", "claude-sonnet-5-5",
            "--build-task-file", str(task), "--prompt-file", str(prompt),
            "--konzept-doc", "keins", "--hauptplan-doc", str(prompt),
            "--build-out-dir", str(bau), "--test-path", str(bau / "tests"),
            "--state-out", str(self.ctrl / "state.json"),
            "--checkpoint-db", self.cp_db,
        ] + list(extra)

    def aufraeumen(self):
        # Probe freigeben und natuerlich enden lassen; nur eigene, als Probe
        # erkannte Prozesse werden notfalls hart beendet.
        # Lebt oder tot sagt allein der Griff; `unbestimmbar` ist nie tot: dann
        # wird nichts beendet, nichts geloescht und der Test rot.
        self.release()
        unbestimmbar = []
        for griff in self.griffe:
            _warte(lambda g=griff: g.zustand() != LEBT, NACH_KILL_KAPPE_S)
            stand = griff.zustand()
            if stand == UNBESTIMMBAR:
                unbestimmbar.append(griff.meldung())
            elif stand == LEBT and _ist_probe(griff.pid):
                _hart_beenden(griff.pid)
        if unbestimmbar:
            pytest.fail("Aufraeumen abgebrochen, nichts geloescht: "
                        + "; ".join(unbestimmbar))
        for s in self.spuren:
            try:
                p = Path(s).resolve()
                if REPO_ROOT in p.parents and p.is_file():
                    p.unlink()
            except OSError:
                pass
        shutil.rmtree(self.lauf_dir, ignore_errors=True)


@pytest.fixture(autouse=True)
def _griffe_zu():
    with griffe_bis_testende():
        yield


@pytest.fixture
def u(tmp_path):
    umg = _Umg(tmp_path)
    try:
        yield umg
    finally:
        umg.aufraeumen()


def _fahre(umg, argv, wrapper_args=(), kappe=START_KAPPE_S):
    """Starter-Wrapper als Prozess fahren, Ausgabe einsammeln. Haengt der
    Starter bis zum Lauf-Ende (heutiges Verhalten des Kopfs: Starter kehrt
    nach dem losgeloesten Start zurueck), wird er beendet und der Test
    faellt mit benannter Ursache."""
    p = subprocess.Popen(
        [sys.executable, str(umg.wrapper), *wrapper_args, *argv],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace", cwd=str(REPO_ROOT),
        stdin=subprocess.DEVNULL)
    try:
        out, _ = p.communicate(timeout=kappe)
    except subprocess.TimeoutExpired:
        umg.release()                      # Probe loest sich, Pipe schliesst
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)],
                       capture_output=True, stdin=subprocess.DEVNULL,
                       timeout=TASK_KILL_KAPPE_S)
        try:
            out, _ = p.communicate(timeout=NACH_KILL_KAPPE_S)
        except subprocess.TimeoutExpired:
            out = "<keine Ausgabe>"
        pytest.fail("Starter kehrt nicht zurueck, sondern blockiert bis zum "
                    "Lauf-Ende (kein nicht-blockierender Start). Ausgabe: %s" % out)
    return p.returncode, out


def _parse_start(out, umg):
    """Annahme A2: Lauf-ID / PID / Log aus der Start-Rueckgabe."""
    m_id = re.search(r"Lauf-?ID\s*[:=]\s*(\S+)", out, re.I)
    m_pid = re.search(r"\bPID\s*[:=]\s*(\d+)", out, re.I)
    m_log = re.search(r"^\W*Log(?:-?(?:Pfad|datei))?\s*[:=]\s*(.+?)\s*$", out, re.I | re.M)
    m_q = re.search(r"^\W*Quittung(?:s-?datei)?\s*[:=]\s*(.+?)\s*$", out, re.I | re.M)
    fehlt = [n for n, m in (("Lauf-ID", m_id), ("PID", m_pid), ("Log", m_log)) if not m]
    if fehlt:
        pytest.fail("Start-Rueckgabe ohne %s (Annahme A2). Ausgabe:\n%s"
                    % (", ".join(fehlt), out))
    info = {"run_id": m_id.group(1), "pid": int(m_pid.group(1)),
            "log": m_log.group(1).strip().strip('"'),
            "quittung": m_q.group(1).strip().strip('"') if m_q else None}
    # Griff ab der Start-Rueckgabe: jede Probe haelt hier noch an der Schranke,
    # ihre Nummer gehoert also sicher ihr. Fehlt er, heisst das unbestimmbar.
    info["griff"] = halte(info["pid"])
    umg.griffe.append(info["griff"])
    if info["quittung"]:
        umg.spuren.append(info["quittung"])
    return info


def _start(umg, extra=(), wrapper_args=()):
    rc, out = _fahre(umg, umg.start_argv(extra), wrapper_args)
    assert rc == 0, "Start-Quittung muss Exit 0 liefern, war %s:\n%s" % (rc, out)
    return _parse_start(out, umg), out


def _status(umg, run_id=None, welle=None, extra=()):
    """Annahme A1: Status-Unterbefehl des Starters (E2: ohne Tafel-Schalter)."""
    argv = ["status", "--welle-id", welle or umg.welle, "--set-id", SET_ID,
            "--checkpoint-db", umg.cp_db]
    if run_id:
        argv += ["--run-id", run_id]
    rc, out = _fahre(umg, argv + list(extra), kappe=STATUS_KAPPE_S)
    return rc, out


def _tot(info):
    """Tot ist nur, was der Griff als beendet zeigt; unbestimmbar wird sofort rot."""
    griff = info["griff"]
    stand = griff.zustand()
    if stand == UNBESTIMMBAR:
        pytest.fail(griff.meldung())
    return stand == TOT


def _lebt(info):
    return info["griff"].zustand() == LEBT


def _quittung_pid(info):
    try:
        return json.loads(_lies(info["quittung"]) or "{}").get("pid")
    except ValueError:
        return None


def _schranke_auf_bis_tot(u, info):
    """Griff steht und die Quittung traegt die PID, erst dann darf die Probe enden."""
    assert _warte(lambda: _quittung_pid(info) == info["pid"]), \
        "Quittung traegt die PID nicht: %r" % _lies(info["quittung"])
    u.release()
    assert _warte(lambda: _tot(info)), "Probe endet nicht"


# ===========================================================================
# Beispiel 1 - Sitzungsende
# ===========================================================================
def test_beispiel_1_lauf_ueberlebt_sitzungsende(u):
    """Gegeben ein kurzer Lauf aus einer startenden Sitzung, wenn die Sitzung
    endet, dann arbeitet derselbe Lauf weiter und schreibt danach eine weitere
    Meldung. (Sitzung = eigener Windows-Prozessverbund mit KILL_ON_JOB_CLOSE.)"""
    if os.name != "nt":
        pytest.skip("Windows-Job-Objekt (KILL_ON_JOB_CLOSE) nur unter Windows")
    u.modus("ende")
    job = _Job()
    sitzung = subprocess.Popen(
        [sys.executable, str(u.wrapper), "--bleibt", *u.start_argv()],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace", cwd=str(REPO_ROOT),
        stdin=subprocess.DEVNULL)
    zeilen, bereit = [], threading.Event()

    def leser():
        for z in sitzung.stdout:
            zeilen.append(z)
            if "SITZUNG-BEREIT" in z:
                bereit.set()

    threading.Thread(target=leser, daemon=True).start()
    try:
        job.zuweisen(sitzung)
        if not bereit.wait(START_KAPPE_S):
            u.release()
            pytest.fail("Starter kehrt in der Sitzung nicht zurueck (blockiert bis "
                        "Lauf-Ende). Ausgabe: %s" % "".join(zeilen))
        info = _parse_start("".join(zeilen), u)
        assert _lebt(info), info["griff"].meldung()
        assert _warte(lambda: "probe: start" in _lies(info["log"])), "erste Meldung vor Sitzungsende fehlt"
        assert "probe: ende" not in _lies(info["log"])

        job.schliessen()                         # Sitzungsende
        sitzung.wait(timeout=SITZUNG_KAPPE_S)    # die Sitzung ist wirklich weg
        assert _lebt(info), \
            "der Lauf ist mit der Sitzung gestorben: " + info["griff"].meldung()
        u.release()                              # Lauf darf weiterarbeiten
        assert _warte(lambda: "probe: ende" in _lies(info["log"])), \
            "nach Sitzungsende keine weitere Meldung: %r" % _lies(info["log"])
    finally:
        job.schliessen()
        if sitzung.poll() is None:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(sitzung.pid)],
                           capture_output=True, stdin=subprocess.DEVNULL,
                           timeout=TASK_KILL_KAPPE_S)
            sitzung.wait(timeout=NACH_KILL_KAPPE_S)


# ===========================================================================
# Beispiel 2 - harter Tod, Abfrage "tot", ohne jede Schreibaktion
# ===========================================================================
def test_beispiel_2_tod_vor_endmarke_abfrage_tot_ohne_schreibaktion(u):
    """Wie Beispiel 2 (Rest): ein Lauf stirbt VOR der Endmarke. Die Abfrage
    meldet "tot" und raeumt/schreibt nichts mehr — die Lauf-Quittung bleibt
    byte-gleich (E2: Quittung, Prozess und Faden tragen den Zustand; es gibt
    keine Tafel-Raeumung und keinen Abbruchvermerk mehr)."""
    u.modus("ende")
    info, _ = _start(u)
    assert _warte(lambda: "probe: wartet an Schranke" in _lies(info["log"]))
    quittung_vorher = Path(info["quittung"]).read_bytes()
    rc, s_lebend = _status(u, info["run_id"])
    assert _hat(s_lebend, r"l(ae|ä)uft"), "lebender Vorfeldlauf nicht als laufend: %s" % s_lebend
    assert not _hat(s_lebend, r"\btot\b")
    _hart_beenden(info["pid"])
    assert _warte(lambda: _tot(info), NACH_KILL_KAPPE_S)
    rc, s = _status(u, info["run_id"])
    assert _hat(s, r"\btot\b"), s
    assert Path(info["quittung"]).read_bytes() == quittung_vorher, \
        "Die Abfrage schreibt nichts — die Quittung bleibt unverändert"


def test_beispiel_2_unbekannter_lauf_nicht_sicher_bestimmbar(u):
    """Zu Beispiel 2 (Soll-Vertrag Status): fehlende/unlesbare Quittung darf
    nicht als sicher tot, fertig oder freigegeben gelten."""
    rc, s = _status(u, "gibt-es-nicht-0000")
    assert _hat(s, r"nicht sicher bestimmbar"), s
    assert not _hat(s, r"\btot\b|\bfertig\b")


# ===========================================================================
# Beispiel 3 - Meldungsdatei lesbar, waehrend der Lauf noch arbeitet
# ===========================================================================
def test_beispiel_3_meldungen_vor_ende_lesbar_und_neue_kommen_hinzu(u):
    """Gegeben ein Lauf, der noch nicht fertig ist, wenn ich seine
    Meldungsdatei oeffne, dann sind seine bisherigen Meldungen bereits lesbar
    und neue kommen hinzu - auch nach Ende des Starters."""
    u.modus("ende")
    info, _ = _start(u)                       # Starter-Prozess ist hier beendet
    assert _warte(lambda: "probe: wartet an Schranke" in _lies(info["log"])), \
        "bisherige Meldungen nicht lesbar: %r" % _lies(info["log"])
    frueh = _lies(info["log"])
    assert "probe: start" in frueh and "probe: ende" not in frueh
    u.release()
    assert _warte(lambda: "probe: ende" in _lies(info["log"])), \
        "spaetere Meldung kommt nicht hinzu"
    spaet = _lies(info["log"])
    assert spaet.startswith(frueh), \
        "bisherige Meldungen wurden ueberschrieben statt ergaenzt"


# ===========================================================================
# Beispiel 4 (toter Lauf, erneute Anmeldung) ist in die Welle W-GRAPH-RECLAIM-NACH-TOD-1 verschoben
# ===========================================================================
def test_beispiel_5_rueckgabe_kommt_vor_oeffnung_der_schranke(u):
    """Gegeben ein absichtlich noch wartender Probelauf, wenn ich ihn starte,
    dann erhalte ich Laufnummer, Prozessnummer und Meldungspfad, bevor ich den
    Probelauf zum Ende freigebe. (Schranke = Datei 'release'; keine
    geschaetzte Sekundengrenze.)"""
    u.modus("ende")
    assert not u.freigegeben()
    info, out = _start(u)                     # Rueckgabe, Schranke noch zu
    assert not u.freigegeben(), "Schranke wurde vor der Rueckgabe geoeffnet"
    assert info["run_id"]
    assert _lebt(info), "Probelauf laeuft nach der Rueckgabe nicht mehr"
    assert os.path.isabs(info["log"]) and Path(info["log"]).parent.is_dir()
    assert _warte(lambda: "probe: wartet an Schranke" in _lies(info["log"]))
    assert "probe: ende" not in _lies(info["log"])


# ===========================================================================
# Beispiel 6 - unabhaengiger Lauf: Abschluss / Go-Pause
# ===========================================================================
def _lauf_bis_ende(u, modus):
    u.modus(modus)
    info, _ = _start(u)                       # jeder Modus haelt an der Schranke
    _schranke_auf_bis_tot(u, info)
    return info


def test_beispiel_6_normaler_abschluss_zeigt_fertig_ohne_fortsetzen(u):
    """Gegeben ein unabhaengiger Lauf mit Abschluss, wenn ich seinen Stand
    abfrage, dann sehe ich das Ende. (Quelle: Graph-Endzustand im Checkpoint;
    Prozess-Ende allein ist kein 'tot'.)"""
    info = _lauf_bis_ende(u, "ende")
    rc, s = _status(u, info["run_id"])
    assert _hat(s, r"\bfertig\b"), s
    assert not _hat(s, r"\btot\b|go[- ]?halt|--fortsetzen"), s


def test_beispiel_6_fehlerende_wird_als_fehlerende_gezeigt(u):
    """Wie Beispiel 6, Fehlerende: der Graph endet mit abbruch_grund im
    Endzustand (Exit 1, regulaeres Ende) - Abfrage zeigt Fehlerende, kein
    Fortsetzen."""
    info = _lauf_bis_ende(u, "fehler")
    rc, s = _status(u, info["run_id"])
    assert _hat(s, r"fehlerende|fehlschlag"), s
    assert not _hat(s, r"go[- ]?halt|--fortsetzen"), s


def test_beispiel_6_go_halt_zeigt_pause_und_fortsetzen_nur_dort(u):
    """Wie Beispiel 6, geplante Go-Pause: Abfrage zeigt Go-Halt mit
    Fingerabdruck und Fortsetz-Aufruf; Fortsetzen ueber den echten Startknopf
    (--fortsetzen go:<fp>) fuehrt den Lauf zu Ende."""
    info = _lauf_bis_ende(u, "halt")
    fp = hashlib.sha256(u.welle.encode()).hexdigest()
    rc, s = _status(u, info["run_id"])
    assert _hat(s, r"Zustand: Halt.*geplante Pause"), s
    assert fp in s and ("--fortsetzen go:%s" % fp) in s, s
    assert not _hat(s, r"\btot\b"), "Go-Halt darf nicht als Tod gelten"

    u.schranke_zu()
    info2, _ = _start(u, extra=["--fortsetzen", "go:%s" % fp])
    _schranke_auf_bis_tot(u, info2)
    gesehen = [_lies(f) for f in u.ctrl.glob("argv_*.json")]
    assert any("--fortsetzen" in g and fp in g for g in gesehen), \
        "Starter hat --fortsetzen nicht an den Lauf durchgereicht"
    rc, s2 = _status(u, info2["run_id"])
    assert _hat(s2, r"\bfertig\b"), s2
    assert "--fortsetzen" not in s2, "nach Abschluss darf kein Fortsetzen angeboten werden"


def test_beispiel_6_absturzstelle_gilt_nicht_als_go_halt(u):
    """Wie Beispiel 6: eine Absturzstelle darf nicht als Go-Halt gelten - auch
    wenn die letzte Log-Zeile eine Go-Halt-Marke zeigt."""
    info = _lauf_bis_ende(u, "absturz")
    assert "Lauf haelt vor dem Bau" in _lies(info["log"]), "Probe-Vorbedingung"
    rc, s = _status(u, info["run_id"])
    assert _hat(s, r"\btot\b|abgebrochen"), s
    assert not _hat(s, r"go[- ]?halt|wartet auf (das )?go|--fortsetzen"), s


def test_beispiel_6_log_endzeile_ist_keine_zustandsquelle(u):
    """Wie Beispiel 6: der Zustand kommt aus dem Graph-Endzustand, nicht aus
    der letzten Log-Zeile - Log endet mit 'FEHLER', Endzustand ist fertig."""
    info = _lauf_bis_ende(u, "ende_irrefuehrend")
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E3: nach dem Graphen schreibt der Wrapper seine
    # Zeile zur Lauf-Zeile; die letzte Zeile DES GRAPHEN bleibt die Irrefuehrung.
    graph_zeilen = [z for z in _lies(info["log"]).splitlines()
                    if z.strip() and not z.startswith("[graph-starter]")]
    assert graph_zeilen[-1] == "FEHLER: Lauf endete mit Fehler"
    rc, s = _status(u, info["run_id"])
    assert _hat(s, r"\bfertig\b"), s
    assert not _hat(s, r"fehlerende|fehlschlag"), s


# ===========================================================================
# Windows-Prozessverbund (Beispiel 1) — eigener Abschalt-Verbund
# ===========================================================================
class _Job:
    """Eigener Windows-Prozessverbund mit Abschaltregel (KILL_ON_JOB_CLOSE) als
    Ersatz fuer die Sitzung (Beispiel 1)."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ct = ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.k = k

        class BASIC(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64),
                       ("PerJobUserTimeLimit", ctypes.c_int64),
                       ("LimitFlags", wintypes.DWORD),
                       ("MinimumWorkingSetSize", ctypes.c_size_t),
                       ("MaximumWorkingSetSize", ctypes.c_size_t),
                       ("ActiveProcessLimit", wintypes.DWORD),
                       ("Affinity", ctypes.c_size_t),
                       ("PriorityClass", wintypes.DWORD),
                       ("SchedulingClass", wintypes.DWORD)]

        class IOC(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in
                       ("r", "w", "o", "rb", "wb", "ob")]

        class EXT(ctypes.Structure):
            _fields_ = [("Basic", BASIC), ("Io", IOC),
                       ("ProcessMemoryLimit", ctypes.c_uint64),
                       ("JobMemoryLimit", ctypes.c_uint64),
                       ("PeakProcessMemoryUsed", ctypes.c_uint64),
                       ("PeakJobMemoryUsed", ctypes.c_uint64)]

        k.CreateJobObjectW.restype = ctypes.c_void_p
        k.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        k.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int,
                                              ctypes.c_void_p, wintypes.DWORD]
        k.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        self.h = k.CreateJobObjectW(None, None)
        assert self.h, "CreateJobObjectW fehlgeschlagen: %s" % ctypes.get_last_error()
        info = EXT()
        info.Basic.LimitFlags = 0x2000          # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        ok = k.SetInformationJobObject(self.h, 9, ctypes.byref(info),
                                       ctypes.sizeof(info))
        assert ok, "SetInformationJobObject: %s" % ctypes.get_last_error()

    def zuweisen(self, proc):
        ok = self.k.AssignProcessToJobObject(self.h, int(proc._handle))
        assert ok, "AssignProcessToJobObject: %s" % self.ct.get_last_error()

    def schliessen(self):
        if self.h:
            self.k.CloseHandle(self.h)
            self.h = None

# W-GRAPH-ABSCHLUSS-KNOTEN-1: entfallene Graph-Tests sind per Commit-Zeile Test-entfernt abgemeldet.
