#!/usr/bin/env python3
"""Beispiel-Tests W-GRAPH-RUNNER-ROT-1 (Test-Schreiber VOR dem Bau).

Quelle (wörtlich, nicht geändert): <Vorhaben>/bauplaene/
BAUPLAN_SYS-GRAPH-PLANPHASE-01_W-RUNNER-ROT.md, "### Beispiele zur Abnahme",
Beispiele 1, 2, 3, 5 (Beispiel 4 ist mit der Parkung von E3 entfallen).

W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: der Starter laeuft nur im Ticket-Ordner, die Tests
fahren deshalb in einem echten Ticket-Ordner (Zweig `ticket/42-probe`, Kennung
`ticket-42`). Der Graph nimmt keine Reservierung mehr; die Pruefung "Reservierung
und Lease" entfaellt, Startmeldung und Quittung bleiben gegen den Lauf selbst
geprueft.

Prinzip: echte Prozesse, keine Prozess-Mocks. Der Graph-Starter startet einen
Probe-Graphen (statt des echten Graphen) ueber den echten WMI-Weg. Unter einem
venv-Interpreter ist der gestartete "python(w).exe" nur ein Vorbote (venv-
Launcher), der den echten Prozess als Kind startet — genau der Pruefrechner-Fall.

Alle Wartefristen sind Obergrenzen, die am Lebenszeichen enden (Marker-Datei,
Prozess-Tod), keine festen Wartezeiten.
"""
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parent.parent
_SCRIPTS = _REPO / "scripts"
sys.path.insert(0, str(_SCRIPTS))
from _prozess import schreibe_bau_auftrag  # noqa: E402
import graph_starter as gs  # noqa: E402
import prozess_kennung as pk  # noqa: E402  (W-ABBAU-3 E2: Prozess-Helfer)
from _prozess import (TOT, UNBESTIMMBAR, griffe_bis_testende,  # noqa: E402
                      halte, tote_nummern_ohne_griff)
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

_VENV_FALLBACK = r"C:\ks-runner-py\Scripts\python.exe"
_KENNUNG = "ticket-42"       # folgt im Starter aus dem Zweig `ticket/42-probe`

pytestmark = [
    pytest.mark.skipif(os.name != "nt", reason="echter Windows-WMI-Start"),
    pytest.mark.schwer(
        warum_nicht_leichter="Geprueft wird der echte Windows-WMI-Start des Graph-Starters mit echten Prozessen und Prozess-Tod (Probe-Graph als Kind, venv-Launcher-Vorbote); ein Prozess-Mock prueft genau diesen Start nicht",
        zustaendig="SYS-GRAPH-PLANPHASE-01",
    ),
]


# ---------------------------------------------------------------------------
# Interpreter-Wahl
# ---------------------------------------------------------------------------
def _venv_python():
    """venv-Python: sys.executable, wenn es ein venv ist; sonst der Pruefrechner-
    venv; sonst Skip mit Grund."""
    basis = getattr(sys, "_base_executable", sys.executable)
    if sys.executable != basis:
        return sys.executable
    if os.path.isfile(_VENV_FALLBACK):
        return _VENV_FALLBACK
    pytest.skip("kein venv-Interpreter: sys.executable ist der Basis-Python und "
                f"{_VENV_FALLBACK} fehlt")


def _basis_python():
    basis = getattr(sys, "_base_executable", sys.executable)
    lauf = os.path.join(os.path.dirname(basis), "python.exe")
    if not os.path.isfile(lauf):
        pytest.skip(f"python.exe neben dem Basis-Python fehlt ({lauf})")
    return basis


# ---------------------------------------------------------------------------
# Hilfen
# ---------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def _lauf_dir_isoliert(tmp_path, monkeypatch):
    """Logs/Quittungen des Starters landen im Testordner, nicht im Repo."""
    monkeypatch.setattr(gs, "_LAUF_DIR", str(tmp_path / "graph_laeufe"))


@pytest.fixture(autouse=True)
def _griffe_zu():
    with griffe_bis_testende():
        yield


def _git(ordner, *args):
    p = subprocess.run(["git", *args], cwd=str(ordner), capture_output=True,
                       text=True, encoding="utf-8")
    assert p.returncode == 0, "git %s: %s" % (" ".join(args), p.stderr)


@pytest.fixture
def ticket_ordner(tmp_path, monkeypatch):
    """Echter Ticket-Ordner `<tmp>/worktrees/42` auf Zweig `ticket/42-probe`; der
    Starter leitet daraus Riegel und Kennung ab (Muster
    test_graph_starter._ticket_ordner)."""
    for k, v in (("GIT_AUTHOR_NAME", "Test"), ("GIT_AUTHOR_EMAIL", "t@example.invalid"),
                 ("GIT_COMMITTER_NAME", "Test"), ("GIT_COMMITTER_EMAIL", "t@example.invalid"),
                 ("GIT_CONFIG_GLOBAL", os.devnull), ("GIT_CONFIG_SYSTEM", os.devnull),
                 ("GIT_TERMINAL_PROMPT", "0")):
        monkeypatch.setenv(k, v)
    t = tmp_path / "worktrees" / "42"
    t.mkdir(parents=True)
    _git(t, "init", "-q", "-b", "ticket/42-probe")
    (t / "a.txt").write_text("alt\n", encoding="utf-8")
    # #1807: der Starter-Vorflug verlangt das Plan-Doc in der Wurzel.
    plan = t / _ort_wurzeln.REL_VORHABEN / "bau-system" / "2022-sys-schlank-01-e4-rest" / "BAUPLAN_SYS-GRAPH-PLANPHASE-01.md"
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text("# Plan\n", encoding="utf-8")
    _git(t, "add", "-A")
    _git(t, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "Anfang")
    monkeypatch.setattr(gs, "REPO_ROOT", t)
    return t


def _basis_args(tmp_path, **overrides):
    """Wie test_graph_starter._basis_args (gueltiger Happy-Path-Argumentsatz; die
    Kennung folgt aus dem Ticket-Zweig)."""
    bau = tmp_path / "baum"
    bau.mkdir(exist_ok=True)
    testdir = bau / "tests"
    testdir.mkdir(exist_ok=True)
    task = tmp_path / "auftrag.md"
    schreibe_bau_auftrag(task)
    prompt = tmp_path / "pruef.md"
    prompt.write_text("Pruefung", encoding="utf-8")
    argv = [
        "--plan-doc", _REL_VORHABEN + "/bau-system/2022-sys-schlank-01-e4-rest/BAUPLAN_SYS-GRAPH-PLANPHASE-01.md",
        # SYS-HELFER-FREIGABE-01 B.5 (E2): freigegebenes Bau-Modell (CLI opencode).
        "--build-cli", "opencode", "--build-model", "opencode-go/deepseek-v4.1-flash",
        "--plan-modell", "claude-sonnet-5-5",
        "--build-task-file", str(task),
        "--prompt-file", str(prompt),
        "--build-out-dir", str(bau),
        "--test-path", str(testdir),
        "--konzept-doc", "keins", "--hauptplan-doc", str(prompt),
    ]
    for flag, wert in overrides.items():
        argv += [f"--{flag.replace('_', '-')}", str(wert)]
    return argv


# Probe-Graph: laeuft im Kind IM SELBEN Prozess wie der Wrapper (runpy), legt
# Nummer + Eltern-Nummer + Bild atomar als Lebenszeichen ab, schreibt eine
# Logzeile (beendet die Schonfrist des Starters) und laeuft bis zur Stopp-Datei.
# Selbstschutz 120 s: Obergrenze gegen verwaiste Probe-Prozesse (keine Messung).
_PROBE_GRAPH = """\
import json, os, sys, time
marker, stop = sys.argv[1:3]
with open(marker + ".tmp", "w", encoding="utf-8") as f:
    json.dump({"pid": os.getpid(), "ppid": os.getppid(),
               "exe": sys.executable}, f)
os.replace(marker + ".tmp", marker)
print("PROBE-GRAPH laeuft", flush=True)
ende = time.monotonic() + 120
while not os.path.exists(stop) and time.monotonic() < ende:
    time.sleep(0.1)
"""

# Probe OHNE Log (ersetzt den Starter-Wrapper, wie in test_graph_starter.py):
# argv = [probe, --lauf-intern, log_pfad, marker, stop]
_PROBE_LOGLOS = """\
import json, os, sys, time
marker, stop = sys.argv[3], sys.argv[4]
with open(marker + ".tmp", "w", encoding="utf-8") as f:
    json.dump({"pid": os.getpid(), "ppid": os.getppid(), "exe": sys.executable}, f)
os.replace(marker + ".tmp", marker)
ende = time.monotonic() + 120
while not os.path.exists(stop) and time.monotonic() < ende:
    time.sleep(0.1)
"""

# Wert: 30 s · Quelle: grosszuegige Obergrenze fuer das Lebenszeichen (Marker),
# keine Messung (Marker erscheint gemessen in < 1 s); endet sofort bei Erscheinen.
_MARKER_FRIST_S = 30.0
# Wert: 15 s · Quelle: Obergrenze fuers Aufraeumen; gemessen endet das Paar in
# < 0,5 s (Plan IST-Grounding, Kill-Symmetrie).
_TOD_FRIST_S = 15.0
# Wert: 30 s · Quelle: gemessenes taskkill 0,24 s (Maximum aus 5 Laeufen,
# 2026-10-26, tests/test_graph_lauf_ueberlebt_beispiele.py, TASK_KILL_KAPPE_S) ·
# Folge: haengt taskkill, wird der Test mit TimeoutExpired rot.
_TASKKILL_KAPPE_S = 30
# Wert: 20 s · Quelle: gemessene WMI-Abfrage ueber powershell.exe 0,43 s (Maximum
# aus 8 Laeufen, 2026-10-26, tests/test_graph_lauf_ueberlebt_beispiele.py,
# WMI_KAPPE_S) · Folge: ohne Antwort fehlt der Beleg, es wird nichts beendet und
# der Test rot.
_WMI_KAPPE_S = 20


def _warte_marker(pfad):
    ende = time.monotonic() + _MARKER_FRIST_S
    while time.monotonic() < ende:
        if os.path.isfile(pfad):
            try:
                with open(pfad, encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, ValueError):
                pass
        time.sleep(0.05)
    return None


def _warte_tot(griff, frist=_TOD_FRIST_S):
    """True, sobald der Griff den Prozess als beendet zeigt (Abfrage-Schleife
    bis zur Frist, kein fester Schlaf); unbestimmbar wird sofort rot."""
    ende = time.monotonic() + frist
    while True:
        stand = griff.zustand()
        if stand == UNBESTIMMBAR:
            pytest.fail(griff.meldung())
        if stand == TOT:
            return True
        if time.monotonic() > ende:
            return False
        time.sleep(0.1)


def _griff_gehoert_zur_probe(griff, kennung):
    """Beleg am offenen Griff: Die Kommandozeile des Prozesses nennt `kennung`
    (den Marker-Pfad dieses Tests). Der offene Griff haelt die Nummer fest, die
    Antwort gilt also fuer ihn. Keine Antwort heisst: kein Beleg."""
    try:
        r = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
             "(Get-CimInstance Win32_Process -Filter 'ProcessId=%d').CommandLine"
             % griff.pid],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            stdin=subprocess.DEVNULL, timeout=_WMI_KAPPE_S)
    except subprocess.TimeoutExpired:
        return False
    return kennung in (r.stdout or "")


def _aufraeumen(stop_pfad, griffe, kennung):
    """Probe-Prozess beenden — auch bei rotem Test. Stopp-Datei zuerst (die
    Probe endet selbst); nur falls sie danach noch lebt: taskkill auf genau
    die Nummer eines offenen Griffs (Baum), sonst nichts. Ein offener Griff
    belegt zwar die Nummer, aber nicht, wem sie gehoert: Wird er erst nach dem
    Tod der Probe genommen, kann er ein fremdes Programm halten. Darum der Beleg
    vor dem Kill; ohne Beleg wird nichts beendet und der Test rot. Ohne Griff
    endet die Probe ueber die Stopp-Datei oder ihren Selbstschutz."""
    try:
        Path(stop_pfad).write_text("stop", encoding="utf-8")
    except OSError:
        pass
    for griff in griffe:
        if not _warte_tot(griff):
            if not _griff_gehoert_zur_probe(griff, kennung):
                pytest.fail("Griff lebt, gehoert aber nicht belegbar zur Probe, "
                            "nichts beendet: " + griff.meldung())
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(griff.pid)],
                           capture_output=True, stdin=subprocess.DEVNULL,
                           timeout=_TASKKILL_KAPPE_S)
            _warte_tot(griff)


def _quittungen():
    ordner = Path(gs._LAUF_DIR)
    if not ordner.is_dir():
        return []
    return [p for p in ordner.glob("*.json") if not p.name.endswith(".env.json")]


def _lauf_laeuft_fall(tmp_path, monkeypatch, capsys, python):
    """Start mit lebendem Probe-Graphen. Rueckgabe: (start_pid, quittung_pid,
    marker). Prozesse werden im finally beendet."""
    probe = tmp_path / "probe_graph.py"
    probe.write_text(_PROBE_GRAPH, encoding="utf-8")
    marker_pfad = str(tmp_path / "graph.marker")
    stop_pfad = str(tmp_path / "graph.stop")
    monkeypatch.setattr(gs, "_graph_kommando", lambda args: [
        str(probe), marker_pfad, stop_pfad])
    griffe = []
    try:
        rc = gs.main(_basis_args(tmp_path, python=python))
        out = capsys.readouterr()
        assert rc == 0, (out.out, out.err)
        treffer = re.search(r"^PID: (\d+)$", out.out, re.MULTILINE)
        assert treffer, out.out
        start_pid = int(treffer.group(1))
        marker = _warte_marker(marker_pfad)
        assert marker is not None, "Probe-Graph meldete kein Lebenszeichen"
        griffe.append(halte(marker["pid"]))      # Beleg vor dem Kill: _aufraeumen
        quittungen = _quittungen()
        assert len(quittungen) == 1, quittungen
        quittung = json.loads(quittungen[0].read_text(encoding="utf-8"))
        assert quittung["welle_id"] == _KENNUNG, quittung
        return start_pid, quittung["pid"], marker
    finally:
        _aufraeumen(stop_pfad, griffe, marker_pfad)


def _beenden_fall(tmp_path, monkeypatch, capsys, python, mit_vorbote=False):
    """Log-loser Probe-Lauf: die Start-Kappe laeuft ab, der Starter beendet
    seinen eigenen Lauf. Rueckgabe: (stderr, marker). Der Prozess stirbt in
    `gs.main`, darum holt die Huelle um `beenden` die Griffe vorher, solange er
    lebt; sie stehen in `marker["griff"]` und, nur beim venv-Paar,
    `marker["griff_vorbote"]`. Beim Basis-Python ist `ppid` kein eigener
    Prozess, sondern der WMI-Dienst: darauf kein Griff."""
    probe = tmp_path / "loglos_probe.py"
    probe.write_text(_PROBE_LOGLOS, encoding="utf-8")
    marker_pfad = str(tmp_path / "loglos.marker")
    stop_pfad = str(tmp_path / "loglos.stop")
    monkeypatch.setattr(gs, "__file__", str(probe))
    monkeypatch.setattr(gs, "_graph_kommando",
                        lambda args: [marker_pfad, stop_pfad])
    # Wert: 3 s · Quelle: wie test_r5_leerlog_timeout... in test_graph_starter.py
    # (Probe-Kappe, nicht das Produktlimit 20 s).
    monkeypatch.setattr(gs, "_START_BELEG_KAPPE_S", 3.0)
    original_beenden = gs._StartProzess.beenden
    griffe = {}

    def griffe_dann_beenden(self):
        lebend = _warte_marker(marker_pfad)      # Kappe darf vor dem Marker enden
        if lebend is not None:
            griffe["griff"] = halte(lebend["pid"])
            if mit_vorbote:
                griffe["griff_vorbote"] = halte(lebend["ppid"])
        original_beenden(self)

    try:
        with monkeypatch.context() as huelle:
            huelle.setattr(gs._StartProzess, "beenden", griffe_dann_beenden)
            rc = gs.main(_basis_args(tmp_path, python=python))
        out = capsys.readouterr()
        assert rc != 0, (out.out, out.err)
        marker = _warte_marker(marker_pfad)
        assert marker is not None, ("Probe meldete kein Lebenszeichen", out.err)
        assert "griff" in griffe, ("kein Griff: beenden lief nicht oder Marker "
                                   "fehlte im Hook", out.err)
        marker.update(griffe)
        return out.err, marker
    finally:
        _aufraeumen(stop_pfad, list(griffe.values()), marker_pfad)


# ---------------------------------------------------------------------------
# Beispiel 1
# ---------------------------------------------------------------------------
def test_beispiel_1_venv_start_meldung_quittung_gleiche_nummer(
        tmp_path, monkeypatch, capsys, ticket_ordner):
    """Beispiel 1: "Gegeben der Start läuft über den venv-Python des
    Prüfrechners, wenn der Graph-Lauf gestartet ist, dann nennen Startmeldung,
    Quittung und Reservierung dieselbe Prozess-Nummer — die des Laufs selbst,
    nicht die des Vorboten." (Die Reservierung entfaellt seit
    W-GRAPH-ABSCHLUSS-KNOTEN-1 E2.)"""
    python = _venv_python()
    start_pid, q_pid, marker = _lauf_laeuft_fall(
        tmp_path, monkeypatch, capsys, python)
    assert marker["pid"] != marker["ppid"]
    assert q_pid == marker["pid"], "Quittung nennt nicht den Lauf selbst"
    assert start_pid == marker["pid"], (
        f"Startmeldung nennt {start_pid}, der Lauf ist {marker['pid']} "
        f"(Vorbote: {marker['ppid']})")
    assert start_pid != marker["ppid"], "Startmeldung nennt den Vorboten"


# ---------------------------------------------------------------------------
# Beispiel 2
# ---------------------------------------------------------------------------
def test_beispiel_2_venv_beenden_vorbote_und_lauf_tot_kein_identitaetsfehler(
        tmp_path, monkeypatch, capsys, ticket_ordner):
    """Beispiel 2: "Gegeben derselbe Start, wenn der Starter seinen eigenen
    Lauf beendet, dann sind Vorbote und echter Prozess tot, und es erscheint
    kein Fehler 'Nummer, Startzeit und Bild passen nicht'."

    Der Starter beendet seinen Lauf, wenn die Start-Kappe ohne Lebenszeichen
    ablaeuft. Die Meldung nennt die festgehaltene Nummer: sie muss die des
    Laufs selbst sein (Marker), nicht die des Vorboten."""
    python = _venv_python()
    err, marker = _beenden_fall(tmp_path, monkeypatch, capsys, python,
                                mit_vorbote=True)
    assert "passen nicht" not in err, err
    assert "nicht sicher bestimmbar" not in err, err
    assert "Lauf NICHT gestartet (Startprozess beendet" in err, err
    assert f"PID {marker['pid']}," in err, (
        f"festgehaltene Nummer ist nicht die des Laufs ({marker['pid']}, "
        f"Vorbote {marker['ppid']}): {err}")
    assert _warte_tot(marker["griff"]), "echter Prozess lebt noch"
    assert _warte_tot(marker["griff_vorbote"]), "Vorbote lebt noch"
    assert not _quittungen(), "Quittung blieb liegen"


# ---------------------------------------------------------------------------
# Beispiel 3
# ---------------------------------------------------------------------------
def _startzeit_toter_nummer(kandidaten):
    """Fragt tote Nummern der Reihe nach: Griff zu (ein offener hielte die
    Startzeit lesbar), sofort lesen. `None` ist der Erfolg. Gleiche Startzeit
    heisst, das Prozess-Objekt lebt: Defekt, rot. Andere Startzeit heisst, die
    Nummer ist neu vergeben: naechster Kandidat. Sind alle neu vergeben, kommt die
    letzte fremde Startzeit zurueck, und `tote is None` wird rot."""
    antwort = "keine Kandidaten"
    for kandidat in kandidaten:
        kandidat.griff_zu()
        antwort = pk._pid_start_time_iso(kandidat.pid)
        if antwort is None:
            return None
        assert antwort != kandidat.start, (
            f"Griff zu, aber Startzeit noch lesbar: {kandidat.start}")
    return antwort


def _verbotener_prozess(*args, **kwargs):
    raise AssertionError(f"Zweitprozess gestartet: {args!r}")


def test_beispiel_3_startzeit_ohne_zweitprozess_iso_und_tot_none(monkeypatch):
    """Beispiel 3: "Gegeben eine Reservierung mit lebender Nummer, wenn der
    Graph die Startzeit abfragt, dann kommt die Antwort ohne einen zweiten
    Prozess" (lebende Nummer -> ISO-Wert, tote Nummer -> None)."""
    tote_kandidaten = tote_nummern_ohne_griff(pk._pid_start_time_iso)
    vor = datetime.now(timezone.utc).timestamp()
    kind = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        monkeypatch.setattr(subprocess, "run", _verbotener_prozess)
        monkeypatch.setattr(subprocess, "Popen", _verbotener_prozess)
        eigene = pk._pid_start_time_iso(os.getpid())
        des_kindes = pk._pid_start_time_iso(kind.pid)
        tote = _startzeit_toter_nummer(tote_kandidaten)
        monkeypatch.undo()
        nach = datetime.now(timezone.utc).timestamp()
        assert eigene is not None, "eigene Nummer: keine Startzeit"
        assert datetime.fromisoformat(eigene).timestamp() <= nach
        assert des_kindes is not None, "lebende Nummer: keine Startzeit"
        start_kind = datetime.fromisoformat(des_kindes)
        assert start_kind.tzinfo is not None
        # Toleranz 2 s: Uhrenaufloesung/Rundung der FILETIME-Umrechnung.
        assert vor - 2 <= start_kind.timestamp() <= nach + 2
        assert tote is None, f"tote Nummer muss None liefern (alle neu vergeben?): {tote}"
    finally:
        kind.kill()
        kind.wait(timeout=60)


def test_beispiel_3_nicht_ermittelbare_startzeit_bleibt_laut_nicht_sicher(
        monkeypatch):
    """Beispiel 3 (Halbsatz): "bei nicht ermittelbarer Startzeit bleibt es beim
    Laut-Wert 'nicht sicher'" — lebende Nummer, Startzeit nicht ermittelbar ->
    `unsafe`, nie `dead`/`confirmed_same`."""
    monkeypatch.setattr(pk,"_pid_start_time_iso", lambda pid: None)
    jetzt = datetime.now(timezone.utc).isoformat()
    assert pk._marker_target_status(os.getpid(), jetzt) == "unsafe"


# ---------------------------------------------------------------------------
# W-GRAPH-STATUS-PID-1 E2/E3: enge Toleranz im `status` (Beispiel 1)
# ---------------------------------------------------------------------------
def test_status_toleranz_fremder_prozess_faellt_durch(monkeypatch):
    """Lebende Nummer mit echter Startzeit T+5 s: mit der engen Status-Toleranz
    `unsafe`, bei gleicher Zeit `confirmed_same`; der Standard (30 s) der sieben
    anderen Aufrufer bleibt unveraendert (T+5 s -> `confirmed_same`)."""
    t = datetime(2026, 10, 26, 12, 0, 0, tzinfo=timezone.utc)
    gespeichert = t.isoformat()
    monkeypatch.setattr(pk,"_pid_alive", lambda pid: True)
    eng = gs._STATUS_STARTZEIT_TOLERANZ_S
    assert eng == 0.5

    monkeypatch.setattr(pk,"_pid_start_time_iso",
                        lambda pid: (t + timedelta(seconds=5)).isoformat())
    assert pk._marker_target_status(4711, gespeichert, tolerance_seconds=eng) == "unsafe"
    assert pk._marker_target_status(4711, gespeichert) == "confirmed_same"
    assert pk._RUN_MARKER_TOLERANCE_SECONDS == 30.0

    monkeypatch.setattr(pk,"_pid_start_time_iso", lambda pid: gespeichert)
    assert pk._marker_target_status(4711, gespeichert,
                                    tolerance_seconds=eng) == "confirmed_same"


# ---------------------------------------------------------------------------
# Beispiel 5
# ---------------------------------------------------------------------------
def test_beispiel_5_basis_python_start_und_beenden_gruen_paar_eine_nummer(
        tmp_path, monkeypatch, capsys, ticket_ordner):
    """Beispiel 5: "Gegeben der Basis-Python ohne venv (lokal), wenn dieselben
    Tests laufen, dann bleibt alles grün wie vorher; das Paar fällt auf eine
    Nummer zusammen." (Start-Fall: Startmeldung = Quittung = Lauf; Beende-Fall:
    ohne Identitaetsfehler, Nummer der Meldung = Lauf.)"""
    python = _basis_python()
    basis_lauf = os.path.normcase(os.path.realpath(
        os.path.join(os.path.dirname(python), "python.exe")))

    start_pid, q_pid, marker = _lauf_laeuft_fall(
        tmp_path, monkeypatch, capsys, python)
    assert os.path.normcase(os.path.realpath(marker["exe"])) == basis_lauf, marker
    assert start_pid == q_pid == marker["pid"], (start_pid, q_pid, marker)

    sub = tmp_path / "beenden"
    sub.mkdir()
    err, marker2 = _beenden_fall(sub, monkeypatch, capsys, python)
    assert os.path.normcase(os.path.realpath(marker2["exe"])) == basis_lauf, marker2
    assert "passen nicht" not in err and "nicht sicher bestimmbar" not in err, err
    assert "Lauf NICHT gestartet (Startprozess beendet" in err, err
    assert f"PID {marker2['pid']}," in err, err
    assert _warte_tot(marker2["griff"]), "Lauf lebt noch"

# W-GRAPH-ABSCHLUSS-KNOTEN-1: entfallene Graph-Tests sind per Commit-Zeile Test-entfernt abgemeldet.
