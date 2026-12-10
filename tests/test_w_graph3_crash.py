"""W-GRAPH-3 — Absturz-Probe fuer den W-GRAPH-2-Prototyp (scripts/graph_prototype_w_graph2.py).

Belegt per ECHTEM Betriebssystem-Prozess-Abbruch (nicht nur simulierter
Python-Exception), dass ein Absturz mitten im Graph-Lauf keinen Halbzustand
hinterlaesst und ein Neustart danach sauber durchlaeuft — das Versprechen aus
dem W-GRAPH-2-Docstring Punkt (c): "Checkpoint/State wird NUR EINMAL
persistiert: NACH dem vollstaendigen Lauf".

Mechanik:
  - graph_prototype_w_graph2.py selbst wird NICHT veraendert (Klasse-1-Welle,
    reine Tests). Stattdessen erzeugt dieser Test zur Laufzeit ein winziges
    Wrapper-Skript (Tempdatei), das das Modul importiert, die Modul-Konstanten
    BUILD_SCRIPT/GEGENCHECK_SCRIPT per Attribut auf die beiden Fake-Fixtures
    (tests/fixtures/w_graph3_fake_build.py / w_graph3_fake_gegencheck.py)
    umbiegt und dann gp.run(...) mit einer TEST-*-welle_id aufruft.
  - Dieser Wrapper wird via subprocess.Popen als ECHTER Kindprozess gestartet
    (nicht im Testprozess selbst) — nur so ist ein echter, harter OS-Kill
    moeglich statt einer simulierten Exception.
  - Die Fake-Build/-Gegencheck-Skripte schreiben SOFORT beim Start eine
    Sentinel-Datei (Pfad per ENV-Variable, siehe deren Docstrings) und
    schlafen danach kurz. Der Test pollt auf diese Sentinel-Dateien statt
    fest zu schlafen/zu raten.
  - Kill-Mechanik: auf diesem System (Windows 11) per Popen.kill()
    (== TerminateProcess, ein echter harter Abbruch, kein Cleanup-Pfad) bzw.
    zusaetzlich `taskkill /F /T /PID <pid>`, falls der Wrapper-Kindprozess
    (der Fake-Build/-Gegencheck-Python-Prozess) durch TerminateProcess allein
    nicht mitgerissen wird (Windows killt Prozessbaeume nicht automatisch).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="belegt einen harten Betriebssystem-Abbruch mitten im Graph-Lauf; das geht nur mit einem echten Kindprozess (Popen und Kill), nicht mit einer simulierten Ausnahme",
    zustaendig="W-GRAPH-3",
)

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES_DIR = REPO_ROOT / "tests" / "fixtures"
FAKE_BUILD_SCRIPT = FIXTURES_DIR / "w_graph3_fake_build.py"
FAKE_GEGENCHECK_SCRIPT = FIXTURES_DIR / "w_graph3_fake_gegencheck.py"


# 30s statt knapper: der Wrapper-Prozess importiert beim Start
# graph_prototype_w_graph2, was einen kalten LangGraph-Import + Versions-
# Check macht - auf einer sehr langsamen/CI-Maschine koennte der erste
# Sentinel-Marker knapp ueber 15s brauchen. Billige Absicherung gegen einen
# unnoetigen Flake, kein aktuelles Problem.
POLL_TIMEOUT_SECONDS = 30.0
POLL_INTERVAL_SECONDS = 0.05

# Sleep-Dauer der Fakes NACH dem Sentinel-Write. Muss lang genug sein, dass
# der Test zuverlaessig killen kann, bevor der Fake-Prozess von selbst
# durchlaeuft (auch auf einem langsamen CI-Rechner).
FAKE_SLEEP_SECONDS = 3.0

_WRAPPER_TEMPLATE = '''
"""Zur Laufzeit erzeugter Wrapper-Prozess fuer den W-GRAPH-3-Absturztest.

Importiert graph_prototype_w_graph2 unveraendert, biegt NUR die Modul-
Konstanten BUILD_SCRIPT/GEGENCHECK_SCRIPT per Attribut auf Fake-Skripte um
(kein Edit an der Datei selbst) und fuehrt dann einen echten Graph-Lauf aus.
Laeuft als eigener OS-Prozess (via subprocess.Popen gestartet), damit ein
harter Kill von aussen moeglich ist.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, {scripts_dir!r})
import graph_prototype_w_graph2 as gp  # noqa: E402
import rot_tor
from unittest.mock import patch

config = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))

gp.BUILD_SCRIPT = Path(config["build_script"])
gp.GEGENCHECK_SCRIPT = Path(config["gegencheck_script"])

initial_state = {{
    "welle_id": config["welle_id"],
    "set_id": config["set_id"],
    "build_cli": config["build_cli"],
    "build_model": config["build_model"],
    "build_task_file": config["build_task_file"],
    "build_out_dir": config["build_out_dir"],
    "test_path": config["test_path"],
    "build_returncode": None,
    "native": config["native"],
    "prompt_file": config["prompt_file"],
    "pruefen_returncode": None,
    "pruefen_verdict": None,
}}

# conftest-Fixturen erreichen den eigenen Python-Kindprozess nicht. Die
# Absturz-Probe ersetzt dieselbe externe Pruefer-Naht, nicht den Graph-Knoten.
with patch.object(rot_tor, "rot_tor_pruefen", return_value=(0, "Rot-Tor: im Test ersetzt")):
    final_state = gp.run(initial_state, state_out_path=config.get("state_out"))

build_ok = final_state.get("build_returncode") == 0
pruefen_ok = final_state.get("pruefen_returncode") == 0
sys.exit(0 if (build_ok and pruefen_ok) else 1)
'''


def _write_wrapper_script(tmp_path: Path) -> Path:
    wrapper_path = tmp_path / "w_graph3_wrapper.py"
    wrapper_path.write_text(
        _WRAPPER_TEMPLATE.format(scripts_dir=str(REPO_ROOT / "scripts")),
        encoding="utf-8",
    )
    return wrapper_path


def _write_config(
    tmp_path: Path,
    *,
    welle_id: str,
    state_out: Path | None,
) -> Path:
    config = {
        "welle_id": welle_id,
        "set_id": "ticket-9001",
        "build_cli": "opencode",
        "build_model": "fake-model",
        "build_task_file": "task.md",
        "build_out_dir": "out",
        "test_path": str(tmp_path / "test_graph3_smoke.py"),
        "native": "claude",
        "prompt_file": "prompt.md",
        "build_script": str(FAKE_BUILD_SCRIPT),
        "gegencheck_script": str(FAKE_GEGENCHECK_SCRIPT),
        "state_out": str(state_out) if state_out is not None else None,
    }
    # E3: pruefen_node liest den Auftrag jetzt in jeder Runde; Lauf-CWD ist
    # tmp_path (subprocess cwd=config_path.parent), also dort anlegen.
    (tmp_path / "prompt.md").write_text("AUFTRAG\n", encoding="utf-8")
    Path(config["test_path"]).write_text(
        "def test_graph3_smoke():\n    assert True\n",
        encoding="utf-8",
    )
    config_path = tmp_path / f"config-{uuid.uuid4().hex}.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    return config_path


def _start_wrapper(
    wrapper_path: Path,
    config_path: Path,
    *,
    build_started_marker: Path,
    gegencheck_started_marker: Path,
    sleep_seconds: float,
    capture_output: bool = False,
) -> subprocess.Popen:
    env = dict(os.environ)
    env["W_GRAPH3_BUILD_STARTED_MARKER"] = str(build_started_marker)
    env["W_GRAPH3_BUILD_SLEEP_SECONDS"] = str(sleep_seconds)
    env["W_GRAPH3_GEGENCHECK_STARTED_MARKER"] = str(gegencheck_started_marker)
    env["W_GRAPH3_GEGENCHECK_SLEEP_SECONDS"] = str(sleep_seconds)

    # Fuer die drei Kill-Faelle (A/B/C) wird stdout/stderr NICHT als PIPE
    # gefuehrt: ein hart abgebrochener Prozess mit vollem Pipe-Puffer kann
    # sonst einen Reader-Thread mit einem Decode-Fehler hinterlassen (reiner
    # Kosmetik-Nebeneffekt des harten Kills, keine Test-Aussage). Nur der
    # zweite, saubere Nachlauf (der wirklich bis zum Ende laeuft und dessen
    # Exit-Code/Ausgabe wir fuer Fehlermeldungen brauchen) fordert PIPE an.
    stdout = subprocess.PIPE if capture_output else subprocess.DEVNULL
    stderr = subprocess.PIPE if capture_output else subprocess.DEVNULL

    return subprocess.Popen(
        [sys.executable, str(wrapper_path), str(config_path)],
        cwd=str(config_path.parent),
        env=env,
        stdout=stdout,
        stderr=stderr,
    )


def _poll_until_exists(path: Path, timeout: float = POLL_TIMEOUT_SECONDS) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            return
        time.sleep(POLL_INTERVAL_SECONDS)
    raise TimeoutError(
        f"Sentinel-Datei {path} ist nach {timeout}s nicht erschienen — "
        f"Fake-Prozess haengt oder ist nie gestartet (das waere selbst ein "
        f"Testfehler, kein stilles Uebergehen)."
    )


def _kill_process_tree(proc: subprocess.Popen) -> None:
    """Echter, harter OS-Prozess-Abbruch (kein simuliertes Signal in-Python).

    Auf diesem System (Windows 11) entspricht Popen.kill() TerminateProcess —
    ein sofortiger, harter Abbruch ohne Cleanup-Pfad (das Windows-Analogon zu
    SIGKILL). Zusaetzlich per taskkill /F /T /PID auch den Kindprozess-Baum
    mitreissen (der Fake-Build/-Gegencheck-Python-Prozess haengt als Kind am
    Wrapper-Prozess; TerminateProcess allein toetet auf Windows NICHT
    automatisch Kindprozesse).
    """
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            capture_output=True,
            text=True,
        )
    else:
        proc.kill()

    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=10)


def _assert_state_out_not_corrupt(state_out: Path) -> None:
    """(a) Nach einem Kill mitten im Lauf darf eine evtl. vorhandene
    state-out-Datei NIE abgeschnitten/korrupt sein. Da W-GRAPH-2 den
    state-out-Write laut Design ERST NACH compiled.invoke() macht, ist der
    Normalfall "existiert gar nicht" — das ist ausdruecklich KEIN Fehlschlag.
    Existiert sie doch (z.B. weil der Kill zu spaet kam), MUSS sie
    vollstaendig valides JSON sein UND die Pflichtfelder tragen (macht das
    Versprechen "kein Halbzustand" explizit statt nur implizit ueber den
    Schreibmechanismus)."""
    if not state_out.exists():
        return
    try:
        # UnicodeDecodeError zusaetzlich zu JSONDecodeError abfangen: ein
        # mitten in einer Multibyte-UTF-8-Sequenz abgerissener Schreibvorgang
        # (harter Kill waehrend Path.write_text) wuerde sonst schon beim
        # read_text(encoding="utf-8") als Test-ERROR statt als sauberes
        # pytest.fail(...) durchschlagen.
        parsed = json.loads(state_out.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        pytest.fail(
            f"state-out-Datei {state_out} existiert nach dem Kill, ist aber "
            f"nicht als vollstaendiges UTF-8-JSON lesbar (abgeschnittener "
            f"Schreib-Vorgang): {exc}"
        )
        return

    for required_key in ("build_returncode", "pruefen_returncode"):
        if required_key not in parsed:
            pytest.fail(
                f"state-out-Datei {state_out} ist valides JSON, aber das "
                f"Pflichtfeld {required_key!r} fehlt — das waere ein "
                f"Halbzustand trotz 'valider' Datei."
            )


def _run_clean_second_pass(tmp_path: Path, welle_id: str) -> None:
    """(b) Ein zweiter, frischer Lauf (neuer Wrapper-Prozess, KEIN Kill)
    muss nach dem Absturz sauber bis zum Ende durchlaufen: Exit 0, State
    traegt beide Returncodes 0. Belegt, dass der Absturz keinen Halbzustand
    hinterlassen hat, der einen Neustart bloc kiert."""
    second_dir = tmp_path / "second_pass"
    second_dir.mkdir()

    wrapper_path = _write_wrapper_script(second_dir)
    state_out = second_dir / "state_out.json"
    config_path = _write_config(second_dir, welle_id=welle_id, state_out=state_out)

    build_marker = second_dir / "build_started.marker"
    gegencheck_marker = second_dir / "gegencheck_started.marker"

    proc = _start_wrapper(
        wrapper_path,
        config_path,
        build_started_marker=build_marker,
        gegencheck_started_marker=gegencheck_marker,
        sleep_seconds=0.2,
        capture_output=True,
    )
    try:
        stdout, stderr = proc.communicate(timeout=60)
    except subprocess.TimeoutExpired:
        _kill_process_tree(proc)
        pytest.fail("Zweiter, sauberer Lauf nach dem Absturz ist haengen geblieben (Timeout).")

    assert proc.returncode == 0, (
        f"Zweiter, sauberer Lauf nach dem Absturz ist nicht mit Exit 0 "
        f"durchgelaufen (returncode={proc.returncode}). "
        f"stdout={stdout.decode('utf-8', 'replace')!r} "
        f"stderr={stderr.decode('utf-8', 'replace')!r}"
    )
    assert state_out.exists(), (
        "Zweiter Lauf sollte eine state-out-Datei geschrieben haben, tat es aber nicht."
    )
    persisted = json.loads(state_out.read_text(encoding="utf-8"))
    assert persisted["build_returncode"] == 0, (
        f"Zweiter Lauf: build_returncode war nicht 0, sondern {persisted['build_returncode']!r}."
    )
    assert persisted["pruefen_returncode"] == 0, (
        f"Zweiter Lauf: pruefen_returncode war nicht 0, sondern {persisted['pruefen_returncode']!r}."
    )


# ---------------------------------------------------------------------------
# Punkt A — Abbruch waehrend build_node laeuft.
# ---------------------------------------------------------------------------


def test_crash_during_build_node_leaves_no_half_state(tmp_path):
    welle_id = f"TEST-w-graph3-crash-a-{uuid.uuid4().hex[:8]}"

    wrapper_path = _write_wrapper_script(tmp_path)
    state_out = tmp_path / "state_out.json"
    config_path = _write_config(tmp_path, welle_id=welle_id, state_out=state_out)

    build_marker = tmp_path / "build_started.marker"
    gegencheck_marker = tmp_path / "gegencheck_started.marker"

    proc = _start_wrapper(
        wrapper_path,
        config_path,
        build_started_marker=build_marker,
        gegencheck_started_marker=gegencheck_marker,
        sleep_seconds=FAKE_SLEEP_SECONDS,
    )
    try:
        # Warten, bis build_node WIRKLICH laeuft (Fake-Build hat gestartet
        # und seine Sentinel-Datei geschrieben) - kein festes Raten.
        _poll_until_exists(build_marker)
        assert not gegencheck_marker.exists(), (
            "gegencheck sollte an diesem Punkt noch NICHT gestartet sein "
            "(build_node muss zuerst durchlaufen) - Testaufbau fehlerhaft."
        )

        _kill_process_tree(proc)
    finally:
        if proc.poll() is None:
            _kill_process_tree(proc)

    _assert_state_out_not_corrupt(state_out)
    _run_clean_second_pass(tmp_path, welle_id)


# ---------------------------------------------------------------------------
# Punkt B — Abbruch waehrend pruefen_node laeuft.
# ---------------------------------------------------------------------------


def test_crash_during_pruefen_node_leaves_no_half_state(tmp_path):
    welle_id = f"TEST-w-graph3-crash-b-{uuid.uuid4().hex[:8]}"

    wrapper_path = _write_wrapper_script(tmp_path)
    state_out = tmp_path / "state_out.json"
    config_path = _write_config(tmp_path, welle_id=welle_id, state_out=state_out)

    build_marker = tmp_path / "build_started.marker"
    gegencheck_marker = tmp_path / "gegencheck_started.marker"

    proc = _start_wrapper(
        wrapper_path,
        config_path,
        build_started_marker=build_marker,
        gegencheck_started_marker=gegencheck_marker,
        # Fake-Build darf kurz schlafen (muss VOR pruefen_node durchlaufen
        # sein), Fake-Gegencheck laenger, damit wir sicher dazwischen killen
        # koennen.
        sleep_seconds=FAKE_SLEEP_SECONDS,
    )
    try:
        _poll_until_exists(gegencheck_marker)
        # build_node muss dafuer bereits vollstaendig durchgelaufen sein.
        assert build_marker.exists()

        _kill_process_tree(proc)
    finally:
        if proc.poll() is None:
            _kill_process_tree(proc)

    _assert_state_out_not_corrupt(state_out)
    _run_clean_second_pass(tmp_path, welle_id)


# ---------------------------------------------------------------------------
# Punkt C — Abbruch so nah wie messbar am finalen State-Out-Write.
#
# HINWEIS (explizit, wie gefordert): Dies ist eine BESTMOEGLICHE ANNAEHERUNG
# an das enge Zeitfenster kurz vor/waehrend Path.write_text(...) im
# W-GRAPH-2-Prototyp - kein garantiertes exaktes Treffen des Schreib-
# Moments. Wir killen so schnell wie technisch per Polling messbar, NACHDEM
# beide Sentinel-Dateien (Fake-Build UND Fake-Gegencheck) existieren, mit
# sehr kurzer Fake-Sleep-Dauer, damit compiled.invoke() zeitnah zurueckkehrt
# und der Schreib-Moment moeglichst nah am Kill-Zeitpunkt liegt.
# ---------------------------------------------------------------------------


def test_crash_near_final_state_write_leaves_no_half_state(tmp_path):
    welle_id = f"TEST-w-graph3-crash-c-{uuid.uuid4().hex[:8]}"

    wrapper_path = _write_wrapper_script(tmp_path)
    state_out = tmp_path / "state_out.json"
    config_path = _write_config(tmp_path, welle_id=welle_id, state_out=state_out)

    build_marker = tmp_path / "build_started.marker"
    gegencheck_marker = tmp_path / "gegencheck_started.marker"

    # Sehr kurze Fake-Sleeps, damit pruefen_node zeitnah zurueckkehrt und
    # der Kill so nah wie moeglich am state-out-Write liegt.
    proc = _start_wrapper(
        wrapper_path,
        config_path,
        build_started_marker=build_marker,
        gegencheck_started_marker=gegencheck_marker,
        sleep_seconds=0.05,
    )
    try:
        # Enges Polling, sobald BEIDE Sentinels da sind sofort killen.
        deadline = time.monotonic() + POLL_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            if build_marker.exists() and gegencheck_marker.exists():
                break
            time.sleep(0.01)
        else:
            raise TimeoutError(
                "Nicht beide Sentinel-Dateien (Fake-Build + Fake-Gegencheck) "
                f"sind innerhalb von {POLL_TIMEOUT_SECONDS}s erschienen."
            )

        _kill_process_tree(proc)
    finally:
        if proc.poll() is None:
            _kill_process_tree(proc)

    _assert_state_out_not_corrupt(state_out)
    _run_clean_second_pass(tmp_path, welle_id)
