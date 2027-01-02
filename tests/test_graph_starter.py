#!/usr/bin/env python3
"""Tests fuer scripts/graph_starter.py — SYS-GRAPH-INBETRIEBNAHME-01 W2 +
Startknopf-Rueckbau SYS-GRAPH-PLANPHASE-01 W-b5.

Kein echter Lauf: die EINE Prozess-Naht `graph_starter._starte_lauf` (seit
W-GRAPH-LAUF-UEBERLEBT-1 E2 nicht blockierend: sie startet den Graphen vom
Terminal geloest und kehrt mit `LaufStart(pid, started_at)` zurueck) wird
durch einen Recorder ersetzt. Es gibt nur EINEN Unterprozess — den Graphen.
Der Starter setzt/grantet KEINEN Claim (kein Doppel-Claim); Claim + Grant +
Lease erzeugt der `claim_node` des Graphen selbst NACH dem Bau-Go (W-b2).
Der Starter reicht alle Claim-Eingaben und die Halt-/Fortsetz-/Checkpoint-
Parameter nur durch. Halt-/Fehlerende-Auswertung liegt seit E2 im Unterbefehl
`status` (Beispiel-Tests in test_graph_lauf_ueberlebt_beispiele.py).
"""
# SYS-GRAPH-PFLEGE-01 (Ticket #1035): --vorfeld-tor aus ist Kurzform fuer --von bau.
import json
import os
import shlex
import subprocess
import sys
import time
import types
from pathlib import Path
from datetime import datetime, timedelta, timezone

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="der Starter startet den Graph-Lauf als losgeloesten Kindprozess und liest Quittung, Log und Faden; das geht nur ueber den echten Prozessweg",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "scripts"))
import graph_starter as gs  # noqa: E402
import start_hilfe  # noqa: E402
from _prozess import (schreibe_bau_auftrag, LEBT, TOT, griffe_bis_testende,  # noqa: E402
                      halte_kopie, tote_nummer_mit_griff)
from _warten import warte_bis
from _ort_hilfe import PROBE_HAUPT, PROBE_LAUFWERK as _L, wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV_ORDNER = _ort_wurzeln.ARCHIV_ORDNER
_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN


def _b1_posix(monkeypatch):
    # Nur die OS-Naht dieses Moduls ersetzen; pathlib/pytest bleiben auf dem
    # echten Betriebssystem (os.name global zu setzen braeche WindowsPath).
    monkeypatch.setattr(gs, "os", types.SimpleNamespace(**{**vars(os), "name": "posix"}))


@pytest.mark.parametrize("im_log", [True, False])
def test_b1_umgebungs_grenze_text_posix_erbt_umgebung(monkeypatch, im_log):
    _b1_posix(monkeypatch)
    text = gs._umgebungs_grenze_text(im_log)
    assert "erbt die Umgebung des Aufrufers" in text
    assert "WMI" not in text and "erbt nicht" not in text
    assert ", ".join(gs._STEUER_ENV) in text


@pytest.mark.parametrize("im_log", [True, False])
def test_b1_umgebungs_grenze_text_windows_unveraendert(monkeypatch, im_log):
    monkeypatch.setattr(gs, "os", types.SimpleNamespace(**{**vars(os), "name": "nt"}))
    text = gs._umgebungs_grenze_text(im_log)
    steuer = ", ".join(gs._STEUER_ENV)
    if im_log:
        assert "dieser Lauf erbt nicht die Sitzungs-Umgebung des Aufrufers" in text
        assert text.endswith("(" + steuer + ") und der PATH der aufrufenden Sitzung.")
    else:
        assert text.startswith("[graph-starter] Umgebungs-Grenze: ankommen nur dauerhaft")
        assert text.endswith("(" + steuer + ", via Parameter-JSON) und der PATH dieser Sitzung.")
    assert "WMI-Kindes" in text


def test_b1_posix_lauf_python_nutzt_angegebenen_interpreter(tmp_path, monkeypatch):
    _b1_posix(monkeypatch)
    assert gs._lauf_python(sys.executable) == os.path.abspath(sys.executable)
    with pytest.raises(gs.StartFehler, match="Python-Interpreter fehlt"):
        gs._lauf_python(str(tmp_path / "fehlt"))


@pytest.mark.parametrize("gestorben", [False, True])
def test_b1_posix_start_wartet_auf_nichtleeres_log(tmp_path, monkeypatch, gestorben):
    _b1_posix(monkeypatch)
    log = tmp_path / "start" / "lauf.log"
    gesehen = {}
    def popen(argv, **kwargs):
        gesehen.update(argv=argv, kwargs=kwargs, polls=0)
        log.write_text("", encoding="utf-8")
        def poll():
            gesehen["polls"] += 1
            return None
        return types.SimpleNamespace(pid=4242, poll=poll)
    def schlafen(sekunden):
        assert sekunden == 0.1
        assert gesehen["polls"] == 1
        log.write_text("Startbeleg\n", encoding="utf-8")
    def schonfrist(pfad, pid, prozess):
        assert Path(pfad).stat().st_size > 0 and pid == 4242 and prozess.pid == 4242
        return gestorben
    monkeypatch.setattr(gs.subprocess, "Popen", popen)
    monkeypatch.setattr(gs.time, "sleep", schlafen)
    monkeypatch.setattr(gs, "_schonfrist_warten_auf_erste_meldung", schonfrist)
    monkeypatch.setattr(gs, "_pk", lambda: types.SimpleNamespace(
        _pid_start_time_iso=lambda _: "2026-11-06T00:00:00+00:00"))
    start = gs._starte_lauf(["graph.py", "mit Leerzeichen"], sys.executable, str(log))
    assert start.pid == 4242 and start.gestorben is gestorben
    assert start.started_at == "2026-11-06T00:00:00+00:00"
    assert gesehen["argv"] == [os.path.abspath(sys.executable), os.path.abspath(gs.__file__),
                               gs._LAUF_INTERN, str(log), "graph.py", "mit Leerzeichen"]
    assert gesehen["kwargs"] == {
        "cwd": os.path.dirname(gs._SCRIPTS_DIR), "start_new_session": True,
        "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL}
    assert Path(gs._env_datei_pfad(str(log))).is_file()


@pytest.mark.parametrize("wettlauf", [False, True])
def test_b1_posix_tod_ohne_beleg_und_wettlauf(tmp_path, monkeypatch, wettlauf):
    _b1_posix(monkeypatch)
    log = tmp_path / "start" / "lauf.log"
    def poll():
        if wettlauf:
            log.write_text("Startbeleg\n", encoding="utf-8")
        return 1
    monkeypatch.setattr(gs.subprocess, "Popen", lambda *a, **k:
                        types.SimpleNamespace(pid=4242, poll=poll))
    with pytest.raises(gs.StartFehler) as exc:
        gs._starte_lauf(["graph.py"], sys.executable, str(log))
    assert exc.value.aufraeumen is not wettlauf
    assert ("Wettlauf" if wettlauf else "Startprozess beendet") in str(exc.value)


def test_b1_posix_spawnfehler_wird_startfehler(tmp_path, monkeypatch):
    _b1_posix(monkeypatch)
    def kaputt(*a, **k):
        raise OSError("kein Prozess gestartet")
    monkeypatch.setattr(gs.subprocess, "Popen", kaputt)
    with pytest.raises(gs.StartFehler, match="POSIX-Start fehlgeschlagen") as exc:
        gs._starte_lauf(["graph.py"], sys.executable, str(tmp_path / "start" / "lauf.log"))
    assert exc.value.aufraeumen


def test_b1_posix_startbeleg_nutzt_vorhandene_kappe_und_sammelt_kind_ein(tmp_path, monkeypatch):
    _b1_posix(monkeypatch)
    monkeypatch.setattr(gs, "_schreibe_kind_umgebung", lambda _: [])
    log = tmp_path / "start" / "lauf.log"
    aktionen = []
    monkeypatch.setattr(gs.os, "killpg", lambda pid, sig: aktionen.append(("killpg", pid)), raising=False)
    prozess = types.SimpleNamespace(
        pid=4242, poll=lambda: None,
        kill=lambda: aktionen.append("kill"), wait=lambda: aktionen.append("wait"))
    monkeypatch.setattr(gs.subprocess, "Popen", lambda *a, **k: prozess)
    zeiten = iter([100, 100, 100 + gs._START_BELEG_KAPPE_S + 1])
    monkeypatch.setattr(gs, "time", types.SimpleNamespace(**{
        **vars(time), "monotonic": lambda: next(zeiten), "sleep": lambda _: None}))
    with pytest.raises(gs.StartFehler, match="Startbeleg blieb") as exc:
        gs._starte_lauf(["graph.py"], sys.executable, str(log))
    assert exc.value.aufraeumen
    assert aktionen == [("killpg", 4242), "wait"]       # ganze Gruppe, nicht nur das Kind


def test_b1_posix_startbeleg_wettlauf_an_kappe_bleibt_erhalten(tmp_path, monkeypatch):
    _b1_posix(monkeypatch)
    monkeypatch.setattr(gs, "_schreibe_kind_umgebung", lambda _: [])
    log = tmp_path / "start" / "lauf.log"
    aktionen = []
    def killpg(pid, sig):
        aktionen.append("kill")
        log.write_text("Startbeleg\n", encoding="utf-8")
    monkeypatch.setattr(gs.os, "killpg", killpg, raising=False)
    monkeypatch.setattr(gs.subprocess, "Popen", lambda *a, **k: types.SimpleNamespace(
        pid=4242, poll=lambda: None, kill=lambda: None, wait=lambda: aktionen.append("wait")))
    zeiten = iter([100, 100 + gs._START_BELEG_KAPPE_S + 1])
    monkeypatch.setattr(gs, "time", types.SimpleNamespace(**{
        **vars(time), "monotonic": lambda: next(zeiten)}))
    with pytest.raises(gs.StartFehler, match="Wettlauf") as exc:
        gs._starte_lauf(["graph.py"], sys.executable, str(log))
    assert not exc.value.aufraeumen
    assert aktionen == ["kill", "wait"]


@pytest.mark.parametrize("fehlerort", ["beleg", "schonfrist", "startzeit"])
@pytest.mark.parametrize("beenden_fehler", [False, True])
def test_b1_posix_lesefehler_beendet_kind_oder_meldet_aufraeumfehler(
        tmp_path, monkeypatch, fehlerort, beenden_fehler):
    _b1_posix(monkeypatch)
    log = tmp_path / "start" / "lauf.log"
    aktionen = []
    def killpg(pid, sig):
        aktionen.append("kill")
        if beenden_fehler:
            raise OSError("kein Todesnachweis")
    monkeypatch.setattr(gs.os, "killpg", killpg, raising=False)
    def popen(*a, **k):
        log.write_text("Startbeleg\n", encoding="utf-8")
        return types.SimpleNamespace(pid=4242, poll=lambda: None, kill=lambda: None,
                                     wait=lambda: aktionen.append("wait"))
    def kaputt(*a, **k):
        raise OSError("Lesefehler")
    monkeypatch.setattr(gs.subprocess, "Popen", popen)
    if fehlerort == "beleg":
        monkeypatch.setattr(gs, "os", types.SimpleNamespace(**{
            **vars(gs.os), "path": types.SimpleNamespace(**{**vars(os.path),
                                                           "getsize": kaputt})}))
    monkeypatch.setattr(gs, "_schonfrist_warten_auf_erste_meldung",
                        kaputt if fehlerort == "schonfrist" else lambda *a: False)
    monkeypatch.setattr(gs, "_pk", lambda: types.SimpleNamespace(
        _pid_start_time_iso=kaputt if fehlerort == "startzeit" else lambda _: "echt"))
    with pytest.raises(gs.StartFehler, match="Lesefehler") as exc:
        gs._starte_lauf(["graph.py"], sys.executable, str(log))
    assert not exc.value.aufraeumen
    assert aktionen == (["kill"] if beenden_fehler else ["kill", "wait"])
    assert ("Beenden/Einsammeln fehlgeschlagen" if beenden_fehler
            else "Kind beendet und eingesammelt") in str(exc.value)


def test_b1_posix_fehlende_startzeit_wird_laut_gemeldet(tmp_path, monkeypatch, capsys):
    _b1_posix(monkeypatch)
    log = tmp_path / "start" / "lauf.log"
    def popen(*a, **k):
        log.write_text("Startbeleg\n", encoding="utf-8")
        return types.SimpleNamespace(pid=4242, poll=lambda: None)
    monkeypatch.setattr(gs.subprocess, "Popen", popen)
    monkeypatch.setattr(gs, "_schonfrist_warten_auf_erste_meldung", lambda *a: False)
    monkeypatch.setattr(gs, "_pk", lambda: types.SimpleNamespace(_pid_start_time_iso=lambda _: None))
    start = gs._starte_lauf(["graph.py"], sys.executable, str(log))
    assert start.started_at
    assert "OS-Startzeit nicht ermittelbar" in capsys.readouterr().err


@pytest.fixture(autouse=True)
def _zugangsliste_isoliert(monkeypatch):
    """Kein Anbieterabruf im Starter-Test; E4 prueft die Ergebnisse separat."""
    import model_registry
    monkeypatch.setattr(model_registry, "pruefe_modellname", lambda cli, model: (True, ""))


# Plan-Papiere als Testdaten: der Vorflug liest Plan-Dokumente unter `gs.REPO_ROOT`; die Tests
# zeigen ihn auf eine eigene Papierablage, damit kein Urteil am Inhalt echter Papiere haengt.
_PLAN_ORDNER = _REL_VORHABEN + "/bau-system/2022-sys-schlank-01-e4-rest/"
_PLAN_FENSTER = _PLAN_ORDNER + "BAUPLAN_SYS-GRAPH-PLANPHASE-01_W-FENSTER.md"
_PLAN_ALT = _ARCHIV_ORDNER + "/vorhaben/BAUPLAN_SYS-GRAPH-PFLEGE-01.md"
_PLAN_PROBE_TEXT = "# Plan (Testdaten)\n\nKein Regel-Pfad im Text.\n"


@pytest.fixture(autouse=True)
def _steuer_ordner_mit_testpapieren(tmp_path, monkeypatch):
    """Tests mit eigenem Ticket-Ordner setzen `gs.REPO_ROOT` danach selbst."""
    wurzel = tmp_path / "steuer"
    for rel in (_PLAN_FENSTER, _PLAN_ALT):
        (wurzel / rel).parent.mkdir(parents=True, exist_ok=True)
        (wurzel / rel).write_text(_PLAN_PROBE_TEXT, encoding="utf-8", newline="\n")
    monkeypatch.setattr(gs, "REPO_ROOT", str(wurzel))


@pytest.fixture(autouse=True)
def _lauf_dir_isoliert(tmp_path, monkeypatch):
    """Logs/Quittungen des Starters landen im Testordner, nicht im Repo."""
    monkeypatch.setattr(gs, "_LAUF_DIR", str(tmp_path / "graph_laeufe"))


@pytest.fixture(autouse=True)
def _treue_faehigkeit_cache_leeren():
    """#3120: `cli_adapter._treue_start_faehig` merkt das Versions-Urteil je
    PROZESS (`lru_cache`). Der Producer-Smoke unten laeuft `gegencheck.cmd_check`
    im selben Prozess wie die anderen Testdateien; ein vorher geprueftes Urteil
    (echte Maschine) wuerde die Attrappe aus `_papier_motor_naht` ueberspringen
    und opencode faelschlich ausschliessen. Gleiche Isolation wie
    `tests/test_gegencheck.py`, `tests/test_kontra.py`, `tests/test_cli_adapter.py`."""
    import cli_adapter as ca
    ca._treue_start_faehig.cache_clear()
    yield
    ca._treue_start_faehig.cache_clear()


@pytest.fixture(autouse=True)
def _gate_loader_boundary(monkeypatch):
    """#575 (OpenCode 2): `cli_adapter._opencode_v2_gate` startet vor jedem
    opencode-Lauf eine echte Node-Ladeprobe ueber `subprocess.run`. Diese Datei
    ersetzt `subprocess.run` an der Gegencheck-Grenze durch Attrappen; die Probe
    traefe sie und liesse den opencode-Prueferplatz als Lauf-Fehler ausfallen
    ('1 von 2'). Der echte Lader gehoert `tests/test_oc_gate_v2.py` und dem
    Live-Test; gleiche Grenze wie `tests/test_kontra.py`, `tests/test_cli_adapter.py`."""
    import cli_adapter as ca
    repo = Path(__file__).resolve().parent.parent
    monkeypatch.setattr(ca, "_opencode_v2_gate",
                        lambda: (repo / ".opencode/plugins/ks_gate_hook").resolve())


@pytest.fixture(autouse=True)
def _ticket_kennung_fest(monkeypatch):
    """W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: der Starter laeuft nur im Ticket-Ordner und
    leitet die Kennung `ticket-<nr>` aus dem Zweig ab. Der Zweig ist hier NICHT
    Gegenstand der Tests (das tun test_graph_abschluss_beispiele.py und
    test_graph_schlank_grenze.py) — `_ticket_identitaet` ist deshalb auf Ticket 42
    festgelegt. Tests, die den Zweig brauchen, bauen einen echten Ticket-Ordner
    (`_ticket_ordner`)."""
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("42", "ticket-42"))


def _git(ordner, *args):
    p = subprocess.run(["git", *args], cwd=str(ordner), capture_output=True,
                       text=True, encoding="utf-8")
    assert p.returncode == 0, "git %s: %s" % (" ".join(args), p.stderr)
    return p.stdout


def _ticket_ordner(tmp_path, monkeypatch, nr="42", dateien=None):
    """Echter Ticket-Ordner `<tmp>/worktrees/<nr>` auf Zweig `ticket/<nr>-probe`
    (Muster `Umg._git_env`/`_ordner` aus test_graph_abschluss_beispiele.py);
    `gs.REPO_ROOT` und `gp.REPO_ROOT` zeigen darauf. `dateien`: {relpfad: text}."""
    import graph_prototype_w_graph2 as gp
    for k, v in (("GIT_AUTHOR_NAME", "Test"), ("GIT_AUTHOR_EMAIL", "t@example.invalid"),
                 ("GIT_COMMITTER_NAME", "Test"), ("GIT_COMMITTER_EMAIL", "t@example.invalid"),
                 ("GIT_CONFIG_GLOBAL", os.devnull), ("GIT_CONFIG_SYSTEM", os.devnull),
                 ("GIT_TERMINAL_PROMPT", "0")):
        monkeypatch.setenv(k, v)
    t = tmp_path / "worktrees" / nr
    t.mkdir(parents=True)
    _git(t, "init", "-q", "-b", "ticket/%s-probe" % nr)
    (t / "a.txt").write_text("alt\n", encoding="utf-8")
    for rel, text in (dateien or {}).items():
        (t / rel).parent.mkdir(parents=True, exist_ok=True)
        (t / rel).write_text(text, encoding="utf-8")
    _git(t, "add", "-A")
    _git(t, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "Anfang")
    monkeypatch.chdir(t)
    monkeypatch.setattr(gp, "REPO_ROOT", t)
    monkeypatch.setattr(gs, "REPO_ROOT", t, raising=False)
    return t


class Recorder:
    """Faengt jeden _starte_lauf-Aufruf ab. Nach W-b5 ist der einzige
    erwartete Unterprozess der Graph."""

    def __init__(self):
        self.calls = []                 # Liste der argv-Listen (ohne python)

    def __call__(self, argv, python, log_pfad):
        self.calls.append(list(argv))
        return gs.LaufStart(4242, None)

    @staticmethod
    def _key(argv):
        # argv[0] ist ein Skriptpfad; der Graph hat keinen Unterbefehl -> nach
        # Dateiname unterscheiden. (Claim/plan-fp/grant gibt es nach W-b5 nicht
        # mehr — taucht ein solcher Schluessel auf, ist der Rueckbau unvollstaendig.)
        script = os.path.basename(argv[0])
        if script == "graph_prototype_w_graph2.py":
            return "graph"
        return argv[1] if len(argv) > 1 else script

    # -- Auswertungs-Helfer ------------------------------------------------
    def call_keys(self):
        return [self._key(c) for c in self.calls]

    def call_for(self, key):
        for c in self.calls:
            if self._key(c) == key:
                return c
        return None

    def count(self, key):
        return self.call_keys().count(key)


def _basis_args(tmp_path, **overrides):
    """Gueltiger Happy-Path-Argumentsatz. Auftrags- und Prueftext existieren,
    test-path liegt im build-out-dir. Ein --plan-doc ist gesetzt (Plan-Doc-
    Quelle). W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: keine Kennung/Dateien/Substanz mehr —
    die Kennung `ticket-<nr>` folgt aus dem Ticket-Zweig."""
    bau = tmp_path / "baum"
    bau.mkdir(exist_ok=True)
    testdir = bau / "tests"
    testdir.mkdir(exist_ok=True)
    task = tmp_path / "auftrag.md"
    schreibe_bau_auftrag(task)  # GL-37 #4261: Pflichtzeile Rechnerlast/Zeit
    prompt = tmp_path / "pruef.md"
    prompt.write_text("Pruefung", encoding="utf-8")
    argv = [
        # SYS-GRAPH-PFLEGE-01 E1, Pruefung Runde 2: ein Papier ohne Regel-Pfad
        # im vollen Text (der Vorflug (f) weist Papiere ab, die einen Listen-
        # Pfad IRGENDWO nennen — das alte Standard-Papier
        # BAUPLAN_SYS-GRAPH-PLANPHASE-01.md listet docs/rules/WORKFLOW_BUILD.md).
        "--plan-doc", _REL_VORHABEN + "/bau-system/2022-sys-schlank-01-e4-rest/BAUPLAN_SYS-GRAPH-PLANPHASE-01_W-FENSTER.md",
        # SYS-HELFER-FREIGABE-01 B.5: der Starter prueft jetzt die Bau-Freigabe.
        # `opencode-go/deepseek-v4.1-flash` steht als Bauer in der Karte (CLI opencode);
        # `kimi-for-coding/k3` traegt keine Bau-Freigabe mehr.
        # Fixture testet ausdruecklich OpenCode; der Pi-Standard wird separat geprueft (#575).
        "--build-cli", "opencode",
        "--build-model", "opencode-go/deepseek-v4.1-flash",
        "--build-task-file", str(task),
        "--prompt-file", str(prompt),
        "--build-out-dir", str(bau),
        "--test-path", str(testdir),
        "--konzept-doc", "keins", "--hauptplan-doc", str(prompt),
    ]
    # E8: vorhandener Plan-Autor, mit Plan-Schreibauftrag ist build_model der Autor.
    if "plan_auftrag" not in overrides:
        argv += ["--plan-modell", "claude-sonnet-5-5"]
    for flag, wert in overrides.items():
        argv += [f"--{flag.replace('_', '-')}", str(wert)]
    return argv


def _run(monkeypatch, argv, recorder=None):
    rec = recorder or Recorder()
    monkeypatch.setattr(gs, "_starte_lauf", rec)
    rc = gs.main(argv)
    return rc, rec


def test_fgh_starter_mehrere_test_pfade(tmp_path, monkeypatch):
    import model_registry
    monkeypatch.setattr(model_registry, "pruefe_modellname", lambda cli, model: (True, ""))
    argv = _basis_args(tmp_path)
    zweiter = tmp_path / "baum" / "tests" / "b.py"
    # #5342: der Starter verlangt, dass jeder --test-path existiert (oder im
    # Bau-Auftrag steht); die Datei hier anlegen, die Erwartung bleibt.
    zweiter.write_text("x = 1\n", encoding="utf-8")
    erster = argv[argv.index("--test-path") + 1]
    argv += ["--test-path", str(zweiter)]
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0
    cmd = rec.call_for("graph")
    assert [cmd[i + 1] for i, t in enumerate(cmd) if t == "--test-path"] == [erster, str(zweiter)]


@pytest.mark.parametrize("aussen_zuerst", [True, False])
def test_fgh_starter_prueft_jeden_test_pfad(tmp_path, monkeypatch, capsys, aussen_zuerst):
    import model_registry
    monkeypatch.setattr(model_registry, "pruefe_modellname", lambda cli, model: (True, ""))
    argv = _basis_args(tmp_path)
    aussen = str(tmp_path / "ausserhalb" / "b.py")
    i = argv.index("--test-path")
    if aussen_zuerst:
        argv[i:i] = ["--test-path", aussen]
    else:
        argv += ["--test-path", aussen]
    rc, rec = _run(monkeypatch, argv)
    assert rc == 2 and not rec.calls
    err = capsys.readouterr().err
    assert "liegt NICHT innerhalb --build-out-dir" in err and aussen in err


def _wert(cmd, flag):
    """Der Wert direkt hinter `flag` in einer argv-Liste."""
    return cmd[cmd.index(flag) + 1]


def _werte_bis_flag(cmd, flag):
    """Alle Werte hinter `flag` bis zum naechsten --Flag (fuer nargs-Listen)."""
    start = cmd.index(flag) + 1
    werte = []
    for tok in cmd[start:]:
        if tok.startswith("--"):
            break
        werte.append(tok)
    return werte


# 1) fehlende Plan-Doc-Quelle -> Vorab-Meldung, kein Unterprozess.
def test_fehlende_plan_doc_quelle_meldet_vorab(tmp_path, monkeypatch, capsys):
    argv = _basis_args(tmp_path)
    i = argv.index("--plan-doc")
    del argv[i:i + 2]                               # --plan-doc + Wert entfernen
    rc, rec = _run(monkeypatch, argv)
    assert rc == 2
    assert rec.calls == []                          # nichts gestartet
    assert "plan-doc" in capsys.readouterr().err.lower()


# 2) beide Plan-Doc-Quellen gleichzeitig -> Abbruch, kein Unterprozess.
def test_plan_doc_quellen_exklusiv(tmp_path, monkeypatch, capsys):
    argv = _basis_args(tmp_path) + ["--plan-docs-from", str(tmp_path / "pd.txt")]
    rc, rec = _run(monkeypatch, argv)
    assert rc == 2
    assert rec.calls == []
    assert "plan-doc" in capsys.readouterr().err.lower()


# 3/3b) W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: Tests zu --substance (fehlend/leer)
#     entfallen — der Schalter ist weg (die Kennung folgt aus dem Ticket-Zweig).


# 4) Happy path: GENAU EIN Unterprozess, und das ist der Graph — kein
#    Vorweg-Claim, kein plan-fp, kein grant (kein Doppel-Claim).
def test_kein_vorweg_claim_nur_ein_graph_lauf(tmp_path, monkeypatch):
    argv = _basis_args(tmp_path)
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0
    assert rec.call_keys() == ["graph"]             # der einzige Unterprozess
    assert rec.count("graph") == 1
    for verboten in ("claim", "plan-fp", "grant-bau-freigabe"):
        assert verboten not in rec.call_keys()
    graph = rec.call_for("graph")
    # gekapselte Schalter-Stellungen aus der Aufruf-Vorlage §2 bleiben:
    assert "--produktiv" in graph
    for paar in (("--e2-rueckkanal", "scharf"), ("--e1-bau-ausgabe", "scharf"),
                 ("--e3-laufzeit-melder", "scharf"), ("--plan-tor", "scharf"),
                 ("--test-tor", "scharf"), ("--eskalation", "on"),
                 ("--build-cli", "opencode")):
        assert _wert(graph, paar[0]) == paar[1]
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: Kennung aus dem Ticket-Zweig; die
    # entfallenen Schalter tauchen nicht mehr auf.
    assert _wert(graph, "--welle-id") == "ticket-42"
    assert _wert(graph, "--set-id") == "ticket-42"
    for weg in ("--freigabe-quelle", "--konflikt-tor", "--klasse", "--substance",
                "--files", "--files-from", "--main-root", "--worktree-root"):
        assert weg not in graph


def _zwei_saubere_plan_docs(tmp_path, monkeypatch):
    """Zwei Plan-Docs ohne Listen-Pfad-Nennung im gemappten REPO_ROOT — der
    Vorflug (f) liest seit Pruefung Runde 2 den vollen Text; `docs/rules/
    WORKFLOW_BUILD.md` als Plan-Doc wuerde jetzt benannt abgewiesen. Die
    Tests hier pruefen nur die Listen-Plumbing am Graphen."""
    ziel = tmp_path / _PLAN_FENSTER
    ziel.parent.mkdir(parents=True, exist_ok=True)
    ziel.write_text(_PLAN_PROBE_TEXT, encoding="utf-8", newline="\n")
    (tmp_path / "docs").mkdir(exist_ok=True)
    zweit = tmp_path / "docs" / "zweit_plan.md"
    zweit.write_text("# Zweit-Doc\n\nKein Listen-Pfad im Text.\n",
                     encoding="utf-8", newline="")
    monkeypatch.setattr(gs, "REPO_ROOT", str(tmp_path))
    return zweit


# 5) die Plan-Dokument-Liste kommt DIREKT am Graphen an (Identitaet aus dem Zweig).
def test_plan_doc_liste_direkt_am_graphen(tmp_path, monkeypatch):
    zweit = _zwei_saubere_plan_docs(tmp_path, monkeypatch)
    argv = _basis_args(tmp_path) + ["--plan-doc", str(zweit.relative_to(tmp_path))]
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0
    graph = rec.call_for("graph")
    assert _werte_bis_flag(graph, "--plan-docs") == [
        _REL_VORHABEN + "/bau-system/2022-sys-schlank-01-e4-rest/BAUPLAN_SYS-GRAPH-PLANPHASE-01_W-FENSTER.md",
        str(zweit.relative_to(tmp_path)),
    ]
    assert _wert(graph, "--set-id") == "ticket-42"
    assert _wert(graph, "--welle-id") == "ticket-42"
    assert "--plan-docs-from" not in graph


# 6) die Plan-Dokument-Liste kommt als LISTENDATEI am Graphen an.
def test_listendateien_am_graphen(tmp_path, monkeypatch):
    zweit = _zwei_saubere_plan_docs(tmp_path, monkeypatch)
    argv = _basis_args(tmp_path)
    # direkte Quelle entfernen, Listendatei setzen.
    i = argv.index("--plan-doc")
    del argv[i:i + 2]
    plan_txt = tmp_path / "plans.txt"
    plan_txt.write_text(str(zweit.relative_to(tmp_path)) + "\n",
                        encoding="utf-8")
    argv += ["--plan-docs-from", str(plan_txt)]
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0
    graph = rec.call_for("graph")
    assert _wert(graph, "--plan-docs-from") == str(plan_txt)
    assert "--files-from" not in graph and "--plan-docs" not in graph


# 7) Halt-/Fortsetz-/Checkpoint-Schalter kommen am Graphen an, wenn gesetzt.
def test_halt_schalter_am_graphen(tmp_path, monkeypatch):
    _faden_mit_teil(monkeypatch, None)
    db = tmp_path / "cp.sqlite"
    argv = _basis_args(tmp_path, steuer_profil="vor_bau", fortsetzen="go",
                       checkpoint_db=str(db))
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0
    graph = rec.call_for("graph")
    assert _wert(graph, "--steuer-profil") == "vor_bau"
    assert _wert(graph, "--fortsetzen") == "go"
    assert _wert(graph, "--checkpoint-db") == str(db)


# 8) ohne --steuer-profil reicht der Starter keins durch (Graph-Default `standard`).
#    Ohne --fortsetzen erzeugt der Starter keinen Go-Wert.
def test_bau_go_tor_default_und_kein_go_wert(tmp_path, monkeypatch):
    argv = _basis_args(tmp_path)
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0
    graph = rec.call_for("graph")
    assert "--steuer-profil" not in graph             # Graph-Default (aus) gilt
    assert "--fortsetzen" not in graph              # kein selbst erzeugter Go-Wert
    assert "--checkpoint-db" not in graph


# 9) Erststart OHNE jede Bestaetigung erreicht das Halt-Vorfeld: der Starter
#    blockt nicht mehr vorweg (kein --erwarteter-plan-fp mehr), der Graph laeuft.
def test_erststart_ohne_bestaetigung_startet_graphen(tmp_path, monkeypatch):
    argv = _basis_args(tmp_path)
    # es gibt keinen Plan-FP-Zwang mehr; der Starter kennt den Schalter nicht.
    assert "--erwarteter-plan-fp" not in argv
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0
    assert rec.call_keys() == ["graph"]


# 10) --build-cli codex (nicht schreibfaehig) -> Abbruch vor dem Graphen.
def test_build_cli_ohne_vorgabe_und_halbe_wuensche_abgewiesen(tmp_path, monkeypatch, capsys):
    # 4d: kein stilles Programm mehr; ein halber Wunsch nennt den Handgriff.
    parser = gs.build_parser()
    assert parser.parse_args([]).build_cli is None
    assert parser.parse_args(["--build-cli", "opencode"]).build_cli == "opencode"
    import build
    monkeypatch.setattr(build, "_waehle_bau_modell",
                        lambda **kw: pytest.fail("Halber Wunsch darf nicht ziehen"))
    for fehlt in ("--build-cli", "--build-model"):
        argv = _ohne_schalter(_basis_args(tmp_path), fehlt)
        rc, rec = _run(monkeypatch, argv)
        assert rc == 2 and not rec.calls
        assert "beide angeben oder beide weglassen" in capsys.readouterr().err


def test_build_cli_nicht_schreibfaehig_bricht_ab(tmp_path, monkeypatch, capsys):
    argv = _basis_args(tmp_path) + ["--build-cli", "codex"]
    rc, rec = _run(monkeypatch, argv)
    assert rc == 2
    assert rec.calls == []
    err = capsys.readouterr().err.lower()
    assert "codex" in err and "schreibfaehig" in err


# 11) relativer --build-out-dir -> Abbruch (§2.1 verlangt absolut).
def test_relativer_build_out_dir_bricht_ab(tmp_path, monkeypatch, capsys):
    argv = _basis_args(tmp_path)
    argv[argv.index("--build-out-dir") + 1] = "relativer/baum"
    argv[argv.index("--test-path") + 1] = "relativer/baum/tests"
    rc, rec = _run(monkeypatch, argv)
    assert rc == 2
    assert rec.calls == []
    assert "absolut" in capsys.readouterr().err.lower()


# 12) W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: Test zur fehlenden --files-Quelle entfaellt
#     (Schalter weg).


# 13) der Starter schreibt keinen Auftrags-/Prueftext — er verlangt beide als
#     existierende Eingabe; fehlt einer, Abbruch ohne Erzeugung.
def test_schreibt_keinen_text_verlangt_eingabe(tmp_path, monkeypatch):
    argv = _basis_args(tmp_path)
    task_pfad = argv[argv.index("--build-task-file") + 1]
    os.remove(task_pfad)                            # Auftragstext weg
    rc, rec = _run(monkeypatch, argv)
    assert rc == 2
    assert rec.calls == []                          # nichts gestartet
    assert not os.path.exists(task_pfad)            # und NICHT erzeugt


# 14/15) W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: Tests zu --main-root und --worktree-root
#     entfallen (Schalter weg; der Graph kennt keine Lock-Wurzel mehr).


# ===========================================================================
# W-b6 (SYS-GRAPH-PLANPHASE-01) — der Starter unterscheidet HALT von
# FEHLSCHLAG, und der Produktiv-Halt funktioniert ueber den ECHTEN Pfad
# Starter -> Graph (nicht nur gp.run).
# ===========================================================================













def test_plan_fp_aus_halt_liest_nur_die_eine_zeile():
    """Nur die exakte Fingerabdruck-Zeile wird gelesen — sonst leer."""
    fp = "b" * 64
    assert gs._plan_fp_aus_halt("  Plan-Fingerabdruck: %s\n" % fp) == fp
    assert gs._plan_fp_aus_halt("Plan-Fingerabdruck: kurz\n") == ""
    assert gs._plan_fp_aus_halt("") == ""
    assert gs._plan_fp_aus_halt(None) == ""


def test_produktiv_halt_ueber_den_startknopf_echter_graph(
        tmp_path, monkeypatch, capsys):
    """Abnahme W-b6 (Bauteil 8): der Produktiv-Halt an einer Nicht-`TEST-`-
    Welle (seit W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: Kennung `ticket-<nr>` im Ticket-
    Ordner) ueber den ECHTEN Pfad Starter -> Graph — hält vor dem Bau ohne
    Lock-Vorab-Pruefung (Bauteil 3), zeigt den Plan-Fingerabdruck (Bauteil 1,
    ECHT gerechnet), und der Starter meldet Halt, nicht Fehlschlag (Bauteil 2).

    Die EINE Prozess-Naht `_starte_lauf` wird durch einen Laeufer ersetzt, der den
    GRAPHEN echt ausfuehrt (`gp.main`, Ausgabe eingefangen wie beim
    Unterprozess) — Vorflug-Kontrolle, Kommando-Bau und Halt-Erkennung laufen
    echt."""
    import io
    from contextlib import redirect_stdout

    import graph_prototype_w_graph2 as gp
    import kontra  # noqa: F401  (Erstimport VOR dem subprocess-Ersatz: sonst bleibt dessen "ok" als Wurzel haengen)
    import wurzeln
    from _pruef_ticket import pruef_ticket_attrappe

    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: der produktive Lauf braucht einen echten
    # Ticket-Ordner (Sicherung (iv) liest den Zweig). Das Plan-Dokument liegt
    # dort (festgeschrieben), denn der Pruefwert wird in diesem Ordner gerechnet.
    plan_rel = _REL_VORHABEN + "/bau-system/2022-sys-schlank-01-e4-rest/BAUPLAN_SYS-GRAPH-PLANPHASE-01.md"
    plan_text = _PLAN_PROBE_TEXT
    ticket = _ticket_ordner(tmp_path, monkeypatch, dateien={plan_rel: plan_text})
    pruef_ticket_attrappe(monkeypatch, gp, nr=None)   # #3187 W5: Pruef-Kommentar ohne Netz

    bau = tmp_path / "baum"
    (bau / "tests").mkdir(parents=True)
    task = tmp_path / "auftrag.md"
    schreibe_bau_auftrag(task)  # GL-37 #4261: Pflichtzeile Rechnerlast/Zeit
    prompt = tmp_path / "pruef.md"
    prompt.write_text("Pruefung\n\n## Ziel-Karte\n\nentfällt, Stufe klein, weil Test-Welle\n", encoding="utf-8")

    # Checkpoint-Datenbank MUSS im Ticket-Ordner (Steuer-Wurzel) liegen
    # (_checkpoint_db_pfad-Schranke).
    cp_dir = ticket / "_runtime" / "_pytest"
    cp_dir.mkdir(parents=True, exist_ok=True)

    graph_rc = []

    def echter_graph(argv, python, log_pfad):
        puffer = io.StringIO()
        with redirect_stdout(puffer):
            graph_rc.append(gp.main(list(argv[1:])))   # argv[0] = Skriptpfad
        os.makedirs(os.path.dirname(log_pfad), exist_ok=True)
        with open(log_pfad, "w", encoding="utf-8") as f:
            f.write(puffer.getvalue())
        return gs.LaufStart(4242, None)

    argv = [
        "--plan-doc", plan_rel,
        # SYS-HELFER-FREIGABE-01 B.5: freigegebenes Bau-Modell (CLI opencode).
        "--build-cli", "opencode",
        "--build-model", "opencode-go/deepseek-v4.1-flash",
        "--build-task-file", str(task),
        "--prompt-file", str(prompt),
        "--build-out-dir", str(bau),
        "--test-path", str(bau / "tests"),
        "--steuer-profil", "vor_bau",
        "--checkpoint-db", str(cp_dir / "cp.sqlite"),
        "--konzept-doc", "keins", "--hauptplan-doc", str(prompt),
        "--plan-modell", "claude-sonnet-5-5",
    ]
    # Der scharfe Bauplatz-Check (plan_tor) liest den ECHTEN Arbeitsbaum —
    # fuer den Test entkoppelt (dieselbe Naht wie im Graph-Test test_wb2_v;
    # sie betrifft die Diagnose, nicht den Halt).
    monkeypatch.setattr(wurzeln, "porcelain_dirty_paths", lambda out: [])
    monkeypatch.setattr(gs, "_starte_lauf", echter_graph)
    # Modelle sind die Systemgrenze; Stationen/Freigabebindung bleiben echt.
    from test_graph_prototype_w_graph2 import _e2_fake_run
    echtes_run = subprocess.run

    def _lauf_mit_echtem_zweig(cmd, *a, **k):
        # Die Zweig-Lesung der Sicherung (iv) (`git rev-parse --abbrev-ref HEAD`)
        # bleibt ECHT (sonst "ok" als Zweigname); alles andere ist die Attrappe.
        if cmd and cmd[0] == "git" and "--abbrev-ref" in cmd:
            return echtes_run(cmd, *a, **k)
        return _e2_fake_run(cmd, *a, **k)

    monkeypatch.setattr(gp.subprocess, "run", _lauf_mit_echtem_zweig)
    rc = gs.main(argv)

    ausgabe = capsys.readouterr()
    # E2: der Starter kehrt sofort zurueck (Exit 0, Lauf-Quittung); der Halt
    # steht im Log des Laufs, `status` wertet ihn aus.
    assert rc == 0, ausgabe.out + ausgabe.err
    assert graph_rc == [2]                      # der Graph hielt am Bau-Go
    assert "Lauf-ID:" in ausgabe.out and "Log:" in ausgabe.out
    log_pfad = [z.split(": ", 1)[1] for z in ausgabe.out.splitlines()
                if z.startswith("Log: ")][0]
    log = open(log_pfad, encoding="utf-8").read()
    assert "[PROFIL-HALT] ⏸" in log
    # Der Plan-Fingerabdruck wurde ECHT gerechnet und steht im Log.
    zeile = [z for z in log.splitlines()
             if z.strip().startswith("Plan-Fingerabdruck: ")]
    assert zeile, "kein Plan-Fingerabdruck gezeigt"
    fp = zeile[0].strip().split(": ", 1)[1]
    assert len(fp) == 64
    assert gs._plan_fp_aus_halt(log) == fp
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: die Sperrliste-Pruefung ("kein Claim vor
    # dem Halt") entfaellt mit der Sperrliste.


# ===========================================================================
# W-b7 (SYS-GRAPH-PLANPHASE-01, K5) — der Starter reicht Vorfeld-Tor und
# Plan-Auftrag durch (Abnahme-Kriterium 7). Reine Durchreichung: keine feste
# Tor-Stellung, kein Auftragstext.
# ===========================================================================

def _plan_auftrag_datei(tmp_path):
    pfad = tmp_path / "plan_auftrag.md"
    pfad.write_text("Plan-Auftrag", encoding="utf-8")
    return pfad


def test_ohne_neue_schalter_kommandozeile_unveraendert(tmp_path, monkeypatch):
    """Ohne --vorfeld-tor/--plan-auftrag ist die Graph-Kommandozeile Element
    fuer Element die von vor W-b7."""
    argv = _basis_args(tmp_path)
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0
    erwartet = [
        gs._GRAPH,
        "--welle-id", "ticket-42",
        "--set-id", "ticket-42",
        "--build-cli", "opencode",
        "--build-model", "opencode-go/deepseek-v4.1-flash",
        "--build-task-file", _wert(argv, "--build-task-file"),
        "--build-out-dir", _wert(argv, "--build-out-dir"),
        "--test-path", _wert(argv, "--test-path"),
        "--native", "claude",
        "--prompt-file", _wert(argv, "--prompt-file"),
        "--produktiv",
        "--plan-tor", "scharf",
        "--test-tor", "scharf",
        "--eskalation", "on",
        "--e2-rueckkanal", "scharf",
        "--e1-bau-ausgabe", "scharf",
        "--e3-laufzeit-melder", "scharf",
        "--plan-docs", _REL_VORHABEN + "/bau-system/2022-sys-schlank-01-e4-rest/BAUPLAN_SYS-GRAPH-PLANPHASE-01_W-FENSTER.md",
    ]
    erwartet += ["--konzept-doc", "keins",
                 "--hauptplan-doc", _wert(argv, "--hauptplan-doc"),
                 "--plan-modell", "claude-sonnet-5-5"]
    # E5 (#2224): der Starter gibt das Schreiben der Uebergabe immer mit (am Ende)
    erwartet += ["--uebergabe-schreiben"]
    assert rec.call_for("graph") == erwartet
    assert "--vorfeld-tor" not in rec.call_for("graph")
    assert "--plan-auftrag" not in rec.call_for("graph")


def test_vorfeld_tor_einzeln_durchgereicht(tmp_path, monkeypatch):
    for stellung in ("scharf", "aus"):
        argv = _basis_args(tmp_path, vorfeld_tor=stellung)
        rc, rec = _run(monkeypatch, argv)
        assert rc == 0
        graph = rec.call_for("graph")
        assert _wert(graph, "--vorfeld-tor") == stellung
        assert graph.count("--vorfeld-tor") == 1
        assert "--plan-auftrag" not in graph


def test_plan_auftrag_einzeln_mit_scharfen_toren_durchgereicht(tmp_path, monkeypatch):
    """--plan-auftrag wird durchgereicht; die Tore setzt der Mensch, nicht
    der Starter — hier vom Aufrufer gesetzt."""
    auftrag = _plan_auftrag_datei(tmp_path)
    argv = _basis_args(tmp_path, steuer_profil="vor_bau", vorfeld_tor="scharf",
                       plan_auftrag=str(auftrag))
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0
    graph = rec.call_for("graph")
    assert _wert(graph, "--plan-auftrag") == str(auftrag)
    assert graph.count("--plan-auftrag") == 1
    assert auftrag.read_text(encoding="utf-8") == "Plan-Auftrag"   # unveraendert


def test_vorfeld_tor_und_plan_auftrag_zusammen_am_graphen(tmp_path, monkeypatch):
    auftrag = _plan_auftrag_datei(tmp_path)
    argv = _basis_args(tmp_path, steuer_profil="vor_bau", vorfeld_tor="scharf",
                       plan_auftrag=str(auftrag))
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0
    graph = rec.call_for("graph")
    assert _wert(graph, "--steuer-profil") == "vor_bau"
    assert _wert(graph, "--vorfeld-tor") == "scharf"
    assert _wert(graph, "--plan-auftrag") == str(auftrag)
    # Plan-Dokument-Quelle bleibt Pflicht und geht weiter durch (Ziel des Entwurfs).
    assert _werte_bis_flag(graph, "--plan-docs") == [
        _REL_VORHABEN + "/bau-system/2022-sys-schlank-01-e4-rest/BAUPLAN_SYS-GRAPH-PLANPHASE-01_W-FENSTER.md"]


def test_plan_auftrag_fehlende_datei_bricht_vor_dem_lauf_ab(
        tmp_path, monkeypatch, capsys):
    fehlt = tmp_path / "gibt_es_nicht.md"
    argv = _basis_args(tmp_path, steuer_profil="vor_bau", vorfeld_tor="scharf",
                       plan_auftrag=str(fehlt))
    rc, rec = _run(monkeypatch, argv)
    assert rc == 2
    assert rec.calls == []                          # kein Graph-Lauf
    assert "--plan-auftrag" in capsys.readouterr().err
    assert not fehlt.exists()                       # und NICHT erzeugt


@pytest.mark.parametrize("tore", [
    {},                                             # keins gesetzt
    {"steuer_profil": "vor_bau"},                   # Vorfeld fehlt
    {"vorfeld_tor": "scharf"},                      # Halt vor dem Bau fehlt
    {"steuer_profil": "standard", "vorfeld_tor": "scharf"},
])
def test_plan_auftrag_ohne_zwei_scharfe_tore_bricht_vor_dem_lauf_ab(
        tmp_path, monkeypatch, capsys, tore):
    auftrag = _plan_auftrag_datei(tmp_path)
    argv = _basis_args(tmp_path, plan_auftrag=str(auftrag), **tore)
    rc, rec = _run(monkeypatch, argv)
    # R3/R4: Plan-Auftrag ist nicht mehr an das Tor-Paar gekoppelt.
    assert rc == 0
    assert rec.count("graph") == 1
    assert _wert(rec.call_for("graph"), "--plan-auftrag") == str(auftrag)


def test_plan_auftrag_mit_vorfeld_tor_aus_bricht_vor_dem_lauf_ab(
        tmp_path, monkeypatch, capsys):
    """SYS-GRAPH-PFLEGE-01 E3: `--vorfeld-tor aus` ist Kurzform fuer `--von bau`;
    der Plan-Schreib-Knoten liegt dann vor dem Teil (Tafel). Vorher ging der
    Aufruf durch und der Graph brach erst im Lauf ab."""
    auftrag = _plan_auftrag_datei(tmp_path)
    argv = _basis_args(tmp_path, plan_auftrag=str(auftrag),
                       steuer_profil="vor_bau", vorfeld_tor="aus")
    rc, rec = _run(monkeypatch, argv)
    assert rc == 2
    assert rec.calls == []
    assert "--plan-auftrag mit --von bau" in capsys.readouterr().err


def test_treue_starter_cli_graph_state_werkzeug_f3_bis_echtem_halt(
        tmp_path, monkeypatch, capsys):
    _treue_starter_cli_graph_state_fall(tmp_path, monkeypatch, capsys, False, False)


@pytest.mark.parametrize("ersatz,vo", [(False, True), (True, False), (True, True)])
def test_treue_starter_cli_graph_state_werkzeug_f3_vo_matrix(
        tmp_path, monkeypatch, capsys, ersatz, vo):
    _treue_starter_cli_graph_state_fall(tmp_path, monkeypatch, capsys, ersatz, vo)


def _treue_starter_cli_graph_state_fall(
        tmp_path, monkeypatch, capsys, ersatz, vo):
    """Consumer-Smoke: beide echte Parser, echter Graph und kontra.treue;
    nur Unterprozess-/Anbietergrenze ersetzt. Kein Claim/Bau am Halt."""
    import contextlib
    import io
    import json
    import types
    import graph_prototype_w_graph2 as gp
    import kontra
    from test_kontra import _papier_motor_naht

    motor_runner, material, spawned = _papier_motor_naht(monkeypatch, tmp_path)
    runtime = tmp_path / "_runtime"
    runtime.mkdir(parents=True)
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    # #1807: der Starter-Vorflug prueft das Plan-Doc gegen SEINE Wurzel, die im
    # Betrieb dieselbe ist wie die des Graphen.
    monkeypatch.setattr(gs, "REPO_ROOT", str(tmp_path))
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: die Kennung ist jetzt `ticket-42` (keine
    # TEST-Welle). Der Ticket-Zweig ist NICHT Gegenstand dieses Tests (der `runner`
    # unten beantwortet jeden git-Aufruf mit einer Attrappe) — Sicherung (iv)
    # ist daher gezielt ersetzt; sie prueft test_graph_schlank_grenze.py.
    monkeypatch.setattr(gp, "pruefe_ticket_zweig", lambda state: (True, ""))
    from _pruef_ticket import pruef_ticket_attrappe
    kommentare = pruef_ticket_attrappe(monkeypatch, gp, nr="42")   # #3187 W5: ohne Netz
    haupt = tmp_path / "BAUPLAN_X.md"
    wert = "SYS-VO-01" if vo else "keins"
    # Kurzfelder + Ziel-Abnahme-Zeile (R5b/R5c, BW5b-12): sonst hält DOCWACHT vor dem Test-Halt.
    haupt.write_text("# BAUPLAN\n"
                     "**Als Nächstes:** Sauber halten.\n\n**Bei Dir:** nichts offen.\n\n"
                     "**Zuletzt geändert:** 2026-10-26: Probe.\n\n"
                     "**Ziel-Abnahme:** nicht erhoben · Grund: Probe\n\n"
                     "## Ziel-Karte\n"
                      "**Von Hans abgenommen am 2026-10-09** (Hans „1“).\n"
                     f"| **Versuchsobjekt** | {wert} |\n"
                     "**Kernziele Z1 (abgenommen, im Wortlaut):**\n"
                     "- **Z1 — Ende:** *„Von Anfang bis Ende.“*\n"
                     "## Wellen\nEine Welle trägt Z1.\n", encoding="utf-8")
    prozesse = []
    zustand = tmp_path / "state.json"

    def runner(cmd, **kwargs):
        prozesse.append(list(cmd))
        if cmd[0] == "git":
            if "--show-toplevel" in cmd:
                return motor_runner(cmd, **kwargs)
            stdout = "" if "status" in cmd else "d" * 40
            return types.SimpleNamespace(returncode=0, stdout=stdout, stderr="")
        if str(gp.KONTRA_SCRIPT) in cmd:
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = kontra.main(cmd[2:])
            return types.SimpleNamespace(returncode=rc, stdout=out.getvalue(), stderr=err.getvalue())
        return motor_runner(cmd, **kwargs)

    monkeypatch.setattr(gp.subprocess, "run", runner)

    graph_rc = []

    def graph_consumer(argv, python, log_pfad):
        assert python == sys.executable
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            graph_rc.append(gp.main(argv[1:]))
        os.makedirs(os.path.dirname(log_pfad), exist_ok=True)
        with open(log_pfad, "w", encoding="utf-8") as f:
            f.write(out.getvalue() + err.getvalue())
        sys.stdout.write(out.getvalue())
        sys.stderr.write(err.getvalue())
        return gs.LaufStart(4242, None)

    monkeypatch.setattr(gs, "_starte_lauf", graph_consumer)
    argv = _basis_args(tmp_path, steuer_profil="vor_bau", vorfeld_tor="scharf")
    argv[argv.index("--plan-doc") + 1] = haupt.name
    argv += ["--hauptplan-doc", str(haupt),
              "--checkpoint-db", str(runtime / "cp.sqlite"), "--state-out", str(zustand)]
    konzept = tmp_path / "KONZEPT_X.md"
    if not ersatz:
        konzept.write_text(f"# KONZEPT\n## Ziel-Karte\n| **Versuchsobjekt** | {wert} |\nZ1 Von Anfang bis Ende.\n",
                            encoding="utf-8")
        argv[argv.index("--konzept-doc") + 1] = str(konzept)
    vo_pfad = tmp_path / (_REL_VORHABEN + "/bau-system/1500-t/KONZEPT_SYS-VO-01.md")
    if vo:
        vo_pfad.parent.mkdir(parents=True)
        vo_pfad.write_text("# KONZEPT VO\nVollständiges VO-Originalmaterial.\n", encoding="utf-8")
    assert gs.main(argv) == 0
    assert graph_rc == [2]                          # der Graph hielt am Halt
    final = json.loads(zustand.read_text(encoding="utf-8"))
    assert final["konzept_doc"] == ("keins" if ersatz else str(konzept))
    assert final["hauptplan_doc"] == str(haupt)
    assert final["build_returncode"] is None and not final.get("run_id")
    assert final["treue_geprueft_von"] == "2 von 2"
    # #3187 W5: beide Kommentare liegen am Ticket, waehrend der Lauf am Halt wartet.
    assert [k["body"].split(" · ")[1] for k in kommentare
            if k["body"].startswith("KS-PRUEFUNG")] == ["station=kontra", "station=treue"]
    assert (final["kontra_pruef_kommentar"], final["treue_pruef_kommentar"]) == ("1", "2")
    ausgabe = capsys.readouterr()
    assert "Treue-Prüfung: geprüft von 2 von 2" in ausgabe.out + ausgabe.err
    if ersatz:
        assert "kein unabhängiges Konzept" in final["treue_report"]["grundlage_vermerk"]
        assert "schwächere Prüfung" in ausgabe.err
    treue_material = [e for e in material if e["art"] == "treue"]
    assert len(treue_material) == 2 and len(spawned) == 1
    assert treue_material[0]["papers"] == treue_material[1]["papers"]
    originals = [haupt] if ersatz else [konzept, haupt]
    if vo:
        originals.append(vo_pfad)
    for p in originals:
        assert all(any(p.read_bytes() in b for b in e["bytes"]) for e in treue_material)
    assert all(len(e["papers"]) == 2 for e in treue_material)
    assert len([cmd for cmd in prozesse if "treue" in cmd and str(gp.KONTRA_SCRIPT) in cmd]) == 1

    # Auch DIREKTER CLI-Start und run(State) weisen vor Prozess/Checkpoint ab.
    vorher = len(prozesse)
    parsed = gs.build_parser().parse_args(argv)
    parsed.welle_id = parsed.set_id = "ticket-42"      # setzt sonst `starte`
    graph_argv = gs._graph_kommando(parsed)[1:]
    i = graph_argv.index("--konzept-doc")
    del graph_argv[i:i + 2]
    assert gp.main(graph_argv) == 1
    fehlend = gp.run({"welle_id": "TEST-fehlt", "vorfeld_tor_scharf": True})
    assert "konzept_doc" in fehlend["vorfeld_block_grund"]
    assert "hauptplan_doc" in fehlend["vorfeld_block_grund"]
    assert len(prozesse) == vorher


# ===========================================================================
# W-GRAPH-LAUF-UEBERLEBT-1 Nachbesserung 1 (Code-Audit Runde 1) — M1 + M2
# Die frueheren Alt-Tests fuer Exit/Halt-Auswertung im Starter sind gestrichen
# (die Auswertung liegt jetzt in `status`); diese Tests ersetzen die Luecken,
# die der Audit benannt hat.
# ===========================================================================
def _faden_schreiben(db, welle, interrupt_=False, plan_fp=None):
    """Einen ECHTEN LangGraph-SqliteSaver-Faden (thread_id = welle) schreiben —
    fertig oder mit offenem Go-Halt. Kein Mock: `checkpoint_stand` liest ihn
    danach genau so, wie `status` ihn liest.
    `plan_fp`: der erwartete Plan-Fingerabdruck im Faden (`erwarteter_plan_fp`) —
    wie ihn der echte Graph setzt, wenn er am Halt einen Fingerabdruck zeigt."""
    import sqlite3
    from langgraph.checkpoint.sqlite import SqliteSaver
    from langgraph.graph import END, START, StateGraph
    from graph_prototype_w_graph2 import GraphState

    def knoten(state):
        return {"welle_id": welle}

    g = StateGraph(GraphState)
    g.add_node("plan_node", knoten)
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: `claim_node` entfaellt; der Halt vor dem
    # Bau sitzt an `build_node` (statischer Profil-Haltepunkt). Die Knoten-Namen
    # muessen im ECHTEN Graphen existieren, sonst ordnet `get_state` den
    # wartenden Task beim Lesen nicht zu (next waere leer).
    g.add_node("build_node", knoten)
    g.add_edge(START, "plan_node")
    g.add_edge("plan_node", "build_node")
    g.add_edge("build_node", END)
    conn = sqlite3.connect(str(db), check_same_thread=False)
    try:
        c = g.compile(checkpointer=SqliteSaver(conn))
        try:
            eingabe = {"welle_id": welle, "steuer_profil_name": "vor_bau",
                       "steuer_profil_halt_vor": ["build_node"],
                       "steuer_profil_halt_nach": []}
            if plan_fp:
                eingabe["erwarteter_plan_fp"] = plan_fp
            c.invoke(eingabe,
                     config={"configurable": {"thread_id": welle}},
                     interrupt_before=["build_node"] if interrupt_ else [])
        except BaseException:  # noqa: BLE001 — der Halt ist hier das Ziel
            pass
    finally:
        conn.close()
    stand = gs._gp().checkpoint_stand(str(db), welle)
    assert not stand["fehler"], stand
    assert stand["vorhanden"] and stand["ts"], stand
    if interrupt_:
        assert not stand["ende"], stand  # statischer Halt hat KEIN interrupt()
    else:
        assert stand["ende"] and not stand["interrupt"], stand
    return stand


# Windows gibt die Prozess-Nummer erst frei, wenn ALLE Handles auf das
# Prozess-Objekt geschlossen sind: "the objects themselves exist until all open
# handles to them are closed. Therefore, an object will remain valid after a
# process that is using it terminates if another process has an open handle to
# it." (Microsoft Learn, "Terminating a Process"; die PID ist eine Eigenschaft
# dieses Objekts). Eine tote Nummer kommt darum aus `tote_nummer_mit_griff()`
# (tests/_prozess.py): der Probe-Prozess ist beendet, sein Griff bleibt bis zum
# Testende offen — sonst konnte das Testgate die Nummer innerhalb der
# Testlaufzeit neu vergeben (Befund Nachbesserung 6: PID 42684 war neu vergeben,
# `_marker_target_status` meldete zu Recht `unsafe` statt `dead`).
# Probe 2026-10-20 (Set-r-10, Windows 11 Build 26200): Handle offen ->
# GetExitCodeProcess liefert 0, `tasklist /FI "PID eq ..."` nennt die PID nicht,
# `_pid_alive` False, in 80 schnellen Prozess-Starts nicht wiedervergeben; nach
# CloseHandle scheitert OpenProcess mit Fehler 87 (Prozess-Objekt weg).
@pytest.fixture(autouse=True)
def _griffe_zu():
    """Rahmen je Test fuer die Griffe aus tests/_prozess.py (Fixture-Grenze im
    Modulkopf dort: nie mit Scope `module`/`class`)."""
    with griffe_bis_testende():
        yield


def _quittung_schreiben(welle, run_id, **felder):
    pfad = gs._lauf_dateiname(welle, run_id, "json")
    daten = {"run_id": run_id, "welle_id": welle, "set_id": "ticket-9001",
             "pid": tote_nummer_mit_griff(), "started_at": None, "log": None,
             "checkpoint_db": None, "main_root": None}
    daten.update(felder)
    gs._schreibe_json_atomar(pfad, daten)
    return pfad


def _status_lauf(tmp_path, welle, run_id, db):
    """W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: der Status liest Quittung, Prozess und
    Faden — die Sperrtafel-Wurzel ist kein Parameter mehr; Tests, die sie
    quittieren, tragen `main_root` im Feld (Prüf-Umgebung)."""
    return gs.main(["status", "--welle-id", welle, "--set-id", "ticket-9001",
                    "--checkpoint-db", str(db), "--run-id", run_id])


def _iso(dt):
    return dt.isoformat()


# (a) Fall a des Audits: argparse-/Vorflug-Fehler im Hintergrund -> Fehlerende,
#     auch wenn ein frueherer Lauf derselben Welle einen fertigen Checkpoint
#     hinterlassen hat.
@pytest.mark.skipif(os.name != "nt", reason="Startzeit-Granularitaet /proc btime (bis 1 s): Zeitfolge-Pruefung nur mit exakter Windows-Startzeit belastbar")
def test_m1_argparse_fehler_meldet_fehlerende_trotz_fertigem_vorlauf(
        tmp_path, capsys):
    welle = "W-M1-A"
    db = tmp_path / "cp.sqlite"
    _faden_schreiben(db, welle)                     # fertiger Vorlauf-Stand
    alt = _iso(datetime.now(timezone.utc) - timedelta(hours=1))
    alt_log = tmp_path / "alt.log"
    alt_log.write_text("Vorlauf fertig\n", encoding="utf-8")
    _quittung_schreiben(welle, "alt-fertig", started_at=alt,
                        log=str(alt_log), checkpoint_db=str(db),
                        ende={"run_id": "alt-fertig", "exit_code": 0,
                              "finished_at": alt})

    # NEUER Lauf: stirbt an argparse, BEVOR er den Faden anfasst. Echter
    # Wrapper-Pfad (`--lauf-intern`) mit dem ECHTEN Graphen ohne Pflichtschalter.
    run_id = "neu-argparse"
    log_pfad = os.path.abspath(gs._lauf_dateiname(welle, run_id, "log"))
    gs._schreibe_json_atomar(gs._quittung_pfad_zu_log(log_pfad),
                             {"run_id": run_id, "welle_id": welle,
                              "set_id": "ticket-9001", "pid": None,
                              "started_at": None, "log": log_pfad,
                              "checkpoint_db": str(db), "main_root": None})
    repo = os.path.dirname(os.path.dirname(os.path.abspath(gs.__file__)))
    p = subprocess.run([sys.executable, os.path.abspath(gs.__file__),
                        gs._LAUF_INTERN, log_pfad, gs._GRAPH,
                        "--welle-id", welle],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", cwd=repo, timeout=300)
    assert p.returncode == 2, (p.stdout or "") + (p.stderr or "")
    log = open(log_pfad, encoding="utf-8").read()
    assert "usage:" in log.lower(), log              # der Graph brach am Parser ab
    q = json.loads(open(gs._quittung_pfad_zu_log(log_pfad), encoding="utf-8").read())
    assert q["ende"]["exit_code"] == 2 and q["started_at"], q
    # Der Faden ist aelter als dieser Lauf — er gehoert ihm nicht.
    assert gs._zeitpunkt_iso(
        gs._gp().checkpoint_stand(str(db), welle)["ts"]) < gs._zeitpunkt_iso(
            q["started_at"])

    assert _status_lauf(tmp_path, welle, run_id, db) == 1
    out = capsys.readouterr().out
    assert "fehlerende" in out.lower(), out
    assert "fertig" not in out.lower(), out

    # Gegenprobe: der Vorlauf selbst ist weiterhin korrekt "fertig".
    assert _status_lauf(tmp_path, welle, "alt-fertig", db) == 0
    assert "fertig" in capsys.readouterr().out.lower()


# (b) Fall b des Audits: neuer Lauf wird abgewiesen, waehrend ein alter Go-Halt
#     wartet -> sein Status meldet KEINEN Go-Halt (die Endmarke gilt, Exit 1).
def test_m1_abgewiesener_zweitstart_meldet_keinen_go_halt(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(gs._gp(), "REPO_ROOT", Path(tmp_path))
    welle = "W-M1-B"
    db = tmp_path / "cp.sqlite"
    fp = "a" * 64
    # Der echte Graph zeigt den Fingerabdruck nur, wenn er ihn im Faden fuehrt
    # (`erwarteter_plan_fp`, graph_prototype_w_graph2 Halt-Ausgabe) - die Attrappe
    # bildet das nach; die geprueften Aussagen des Tests bleiben unveraendert.
    _faden_schreiben(db, welle, interrupt_=True, plan_fp=fp)
    alt = _iso(datetime.now(timezone.utc) - timedelta(hours=1))
    alt_log = tmp_path / "alt_halt.log"
    alt_log.write_text("  Plan-Fingerabdruck: %s\n" % fp, encoding="utf-8")
    _quittung_schreiben(welle, "alt-halt", started_at=alt, log=str(alt_log),
                        checkpoint_db=str(db),
                        ende={"run_id": "alt-halt", "exit_code": 2,
                              "finished_at": _iso(datetime.now(timezone.utc))})
    # Gegenprobe: der ALTE Lauf ist wirklich Go-Halt (Faden + Fingerabdruck).
    assert _status_lauf(tmp_path, welle, "alt-halt", db) == 2
    out_alt = capsys.readouterr().out
    assert "Zustand: Halt" in out_alt and fp in out_alt, out_alt

    # NEUER Lauf: vom wartenden Halt abgewiesen (Graph bricht vor dem Bau mit
    # Exit 1 ab, schreibt keinen Checkpoint) — genau seine Endmarke zaehlt.
    neu = _iso(datetime.now(timezone.utc) + timedelta(seconds=1))
    neu_log = tmp_path / "neu.log"
    neu_log.write_text("[BAU-GO] ⛔ wartender Bau-Go-Halt auf dem Faden — "
                       "Zweitstart abgewiesen\n", encoding="utf-8")
    _quittung_schreiben(welle, "neu-abgewiesen", started_at=neu,
                        log=str(neu_log), checkpoint_db=str(db),
                        ende={"run_id": "neu-abgewiesen", "exit_code": 1,
                              "finished_at": neu})
    assert _status_lauf(tmp_path, welle, "neu-abgewiesen", db) == 1
    out = capsys.readouterr().out
    assert "fehlerende" in out.lower(), out
    assert "go-halt" not in out.lower(), out
    assert "--fortsetzen" not in out, out


# (c) Go-Halt ohne Fingerabdruck -> LAUTE Meldung (kein stiller Ersatz).
def test_m1_go_halt_ohne_fingerabdruck_meldet_laut(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(gs._gp(), "REPO_ROOT", Path(tmp_path))
    welle = "W-M1-C"
    db = tmp_path / "cp.sqlite"
    # Faden fuehrt den erwarteten Fingerabdruck, die Meldungsdatei zeigt ihn nicht:
    # der "laute" Fall (ohne Fingerabdruck im Faden gaebe es nacktes `go`, wie im
    # Graphen). Die geprueften Aussagen bleiben unveraendert.
    _faden_schreiben(db, welle, interrupt_=True, plan_fp="b" * 64)
    alt = _iso(datetime.now(timezone.utc) - timedelta(hours=1))
    log = tmp_path / "halt.log"
    log.write_text("[BAU-GO] ⏸ Lauf haelt vor dem Bau (TEST-Welle)\n",
                   encoding="utf-8")
    _quittung_schreiben(welle, "halt-ohne-fp", started_at=alt, log=str(log),
                        checkpoint_db=str(db),
                        ende={"run_id": "halt-ohne-fp", "exit_code": 2,
                              "finished_at": _iso(datetime.now(timezone.utc))})
    assert _status_lauf(tmp_path, welle, "halt-ohne-fp", db) == 2
    out = capsys.readouterr().out
    assert "Zustand: Halt" in out, out
    assert "Plan-Fingerabdruck:" not in out, out
    assert "Der Fingerabdruck steht in der Meldungsdatei des Laufs" in out, out


# (d) M2: Steuer-Variable nur im Aufrufer gesetzt -> kommt im Kind an;
#     fehlende gelesene Variable -> Namens-Hinweis in Log, Quittung und `status`,
#     nie ein Wert.
def test_m2_steuer_variable_kommt_im_kind_an_namen_hinweis_ohne_wert(
        tmp_path, monkeypatch, capsys):
    marker = "scharf-marker-4711"
    monkeypatch.setenv("KS_TEST_TOR", marker)
    monkeypatch.delenv("KS_PLAN_TOR", raising=False)
    welle = "W-M2-D"
    run_id = "env-lauf"
    log_pfad = os.path.abspath(gs._lauf_dateiname(welle, run_id, "log"))
    gs._schreibe_json_atomar(gs._quittung_pfad_zu_log(log_pfad),
                             {"run_id": run_id, "welle_id": welle,
                              "set_id": "ticket-9001", "pid": None,
                              "started_at": None, "log": log_pfad,
                              "checkpoint_db": None, "main_root": None})
    # Der Aufrufer erzeugt die Parameter-JSON; danach fehlt die Variable in der
    # Umgebung des Kindes — es kann sie nur aus der Datei haben.
    gs._schreibe_kind_umgebung(log_pfad)
    probe = tmp_path / "probe_env.py"
    ziel = tmp_path / "probe_env.json"
    probe.write_text(
        "import json, os, sys\n"
        "json.dump({'KS_TEST_TOR': os.environ.get('KS_TEST_TOR'),\n"
        "           'KS_PLAN_TOR': os.environ.get('KS_PLAN_TOR')},\n"
        "          open(sys.argv[-1], 'w', encoding='utf-8'))\n"
        "print('PROBE-FERTIG', flush=True)\n", encoding="utf-8")
    kind_env = dict(os.environ)
    kind_env.pop("KS_TEST_TOR", None)
    kind_env.pop("KS_PLAN_TOR", None)
    p = subprocess.run([sys.executable, os.path.abspath(gs.__file__),
                        gs._LAUF_INTERN, log_pfad, str(probe), str(ziel)],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace", env=kind_env, timeout=120)
    assert p.returncode == 0, (p.stdout or "") + (p.stderr or "")
    assert not os.path.exists(gs._env_datei_pfad(log_pfad)), \
        "Parameter-JSON blieb liegen"
    assert json.loads(ziel.read_text(encoding="utf-8"))["KS_TEST_TOR"] == marker
    q_text = open(gs._quittung_pfad_zu_log(log_pfad), encoding="utf-8").read()
    q = json.loads(q_text)
    assert "KS_TEST_TOR" in q["env_uebernommen"], q
    assert "KS_PLAN_TOR" in q["env_fehlt"], q
    log_text = open(log_pfad, encoding="utf-8").read()
    assert "KS_PLAN_TOR" in log_text                # Name genannt
    assert marker not in log_text                   # Wert nie im Log
    assert marker not in q_text                     # Wert nie in der Quittung
    # Nachbesserung 2 (Audit R2, Umgebungs-Grenze laut): die erste eigene
    # Zeile im Log nennt diese Grenze, bevor irgendjemand eine CLI sucht.
    assert "Umgebungs-Grenze" in log_text           # die Grenze selbst


def test_orts_variablen_erreichen_den_lauf(tmp_path, monkeypatch):
    """Faengt verlorene Ortswerte im echten Datei-Transport, nicht den WMI-Start."""
    import io
    namen = gs._wurzeln.ENV_SYSTEM_ORT + gs._wurzeln.ENV_PAPIER_ROOT
    weitere = gs._wurzeln.ENV_FREMD_ORDNER + gs._wurzeln.ENV_ARBEITSORDNER_DACH
    for name in weitere:
        monkeypatch.setenv(name, str(tmp_path / name))
    erwartet = {name: str(tmp_path / name) for name in namen}
    for name, wert in erwartet.items():
        monkeypatch.setenv(name, wert)
    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "falsche_module"))
    log_pfad = str(tmp_path / "orte.log")
    gs._schreibe_kind_umgebung(log_pfad)
    daten = json.loads(Path(gs._env_datei_pfad(log_pfad)).read_text(encoding="utf-8"))
    assert "PYTHONPATH" not in daten["env"]
    assert "PYTHONPATH" not in gs._STEUER_ENV
    for name in weitere:
        assert name not in daten["env"]
        assert name not in gs._STEUER_ENV
    for name in namen:
        monkeypatch.delenv(name)
    uebernommen, _fehlt = gs._kind_umgebung_uebernehmen(log_pfad, io.StringIO())
    for name, wert in erwartet.items():
        assert name in uebernommen
        assert os.environ[name] == wert
    assert not Path(gs._env_datei_pfad(log_pfad)).exists()


# (e) Nachbesserung 2 (Audit R2, Umgebungs-Grenze laut): Zulassungsliste
#     traegt die nicht-geheimen Telemetrie-Schalter von cli_adapter.py UND den
#     PATH der aufrufenden Sitzung; Geheimnis-Namen bleiben draussen, Werte
#     (PATH eingeschlossen) stehen ausschliesslich in der Parameter-JSON.
def test_m2_erw_zulassungsliste_traegt_telemetrie_und_pfad_ohne_geheimnis(
        tmp_path, monkeypatch):
    attest = "http://127.0.0.1:43199/"
    monkeypatch.setenv("KS_OTEL_COLLECTOR_ENDPOINT", attest)
    monkeypatch.setenv("KS_SPUREN_AN", "true")
    # E6a: die SDK-Schalter stehen absichtlich in der Umgebung — sie duerfen
    # NICHT mehr weitergereicht werden (der Graph reinigt sie selbst).
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_TRACING_MODE", "on")
    monkeypatch.setenv("LANGSMITH_ENDPOINT", "http://127.0.0.1:19876")
    monkeypatch.setenv("LANGSMITH_API_KEY", "-".join(("lsv2", "pt_ATTRAPPE_KEIN_SCHLUESSEL")))
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:19877")
    # (Nur die Parameter-JSON wird erzeugt; der Test fragt die, nicht das Log.)
    log_pfad = os.path.abspath(gs._lauf_dateiname("W-M2-E", "env-erweitert", "log"))
    # Name in der Liste und ohne Geheimnis-Teil:
    for name in ("KS_OTEL_COLLECTOR_ENDPOINT", "KS_SPUREN_AN", "PATH"):
        assert name in gs._STEUER_ENV, name
        assert gs._ist_steuer_name(name) is True, name
    for name in ("LANGSMITH_TRACING", "LANGSMITH_TRACING_MODE",
                 "LANGSMITH_ENDPOINT"):
        assert name not in gs._STEUER_ENV, name
    assert gs._ist_steuer_name("LANGSMITH_API_KEY") is False
    assert gs._ist_steuer_name("ANTHROPIC_BASE_URL") is False   # nicht in der Liste
    assert gs._ist_steuer_name("KS_FAKE_TOKEN") is False
    uebergabe = gs._schreibe_kind_umgebung(log_pfad)
    for name in ("PATH", "KS_OTEL_COLLECTOR_ENDPOINT", "KS_SPUREN_AN"):
        assert name in uebergabe, name
    for name in ("LANGSMITH_TRACING", "LANGSMITH_TRACING_MODE",
                 "LANGSMITH_ENDPOINT"):
        assert name not in uebergabe, name
    assert "LANGSMITH_API_KEY" not in uebergabe
    assert "ANTHROPIC_BASE_URL" not in uebergabe
    daten = json.load(open(gs._env_datei_pfad(log_pfad), encoding="utf-8"))
    assert daten["env"]["PATH"] == os.environ["PATH"]          # Sitzungs-PATH weitergereicht
    assert daten["env"]["KS_OTEL_COLLECTOR_ENDPOINT"] == attest
    assert daten["env"]["KS_SPUREN_AN"] == "true"
    # Wertfreiheit: kein Geheimnis-Wert je in der Uebergabe.
    assert "lsv2-pt_ATTRAPPE" not in json.dumps(daten)


# (f) Nachbesserung 2 (Audit R2, opus): stirbt der Graph IN der Schonfrist,
#     meldet der Starter laut (nicht 🟢), mit Log-Pfad und Endmarke.
def test_schonfrist_tod_meldet_laut_statt_gestartet(tmp_path, monkeypatch,
                                                    capsys):
    log_pfad = os.path.abspath(os.path.join(str(tmp_path), "meldungen.log"))
    quittung_pfad = gs._quittung_pfad_zu_log(log_pfad)
    gs._schreibe_json_atomar(quittung_pfad, {
        "run_id": "d2", "welle_id": "W-SF-1", "set_id": "ticket-9002",
        "ende": {"run_id": "d2", "exit_code": 2,
                 "finished_at": "2026-10-20T09:00:00+00:00"},
    })
    # Nachbesserung 3: die Meldung liest bei Exit 2 den Checkpoint (Go-Halt?) —
    # Fixture-Pfad, damit der Test nie die Vorgabe-Datenbank oeffnet.
    args = types.SimpleNamespace(welle_id="W-SF-1", set_id="ticket-9002",
                                 checkpoint_db=str(tmp_path / "fehlt.sqlite"))
    start = gs.LaufStart(4242, None, True)          # gestorben: in der Schonfrist
    rc = gs._schonfrist_tod_melden(args, "d2", start, log_pfad, quittung_pfad)
    out = capsys.readouterr().out
    # Abnahme A2: die Start-Quittung ENDET mit Exit 0 (auch bei Tod in der
    # Schonfrist) — der Zustand ist Sache der `status`-Abfrage, nicht des Starters.
    assert rc == 0, out
    assert "🟢" not in out, out
    assert "Schonfrist" in out, out
    assert log_pfad in out, out                     # der Log-Pfad steht drin
    assert "Exit 2" in out, out                     # die Endmarke wörtlich
    assert "2026-10-20T09:00:00+00:00" in out, out


def test_schonfrist_tod_ohne_endmarke_und_mit_exit_null(tmp_path, capsys):
    log_pfad = os.path.abspath(os.path.join(str(tmp_path), "kaputt.log"))
    quittung_pfad = gs._quittung_pfad_zu_log(log_pfad)
    open(quittung_pfad, "w", encoding="utf-8").write("kaputt")   # Endmarke unlesbar
    args = types.SimpleNamespace(welle_id="W-SF-2", set_id="ticket-9002")
    start = gs.LaufStart(4242, None, True)
    # a) keine lesbare Endmarke -> laut mit dem fehlenden-Befund, Exit 0 (A2).
    rc = gs._schonfrist_tod_melden(args, "d3", start, log_pfad, quittung_pfad)
    out = capsys.readouterr().out
    assert rc == 0 and "🟢" not in out and "KEINE eigene Endmarke" in out and \
        "🔴" in out, out
    assert log_pfad in out, out
    # b) Exit-0-Endmarke (reguläres Ende noch in der Schonfrist) -> 🟡 laut,
    #    kein Fehlschlag (Exit 0).
    log_ok = os.path.abspath(os.path.join(str(tmp_path), "ok.log"))
    quittung_ok = gs._quittung_pfad_zu_log(log_ok)
    gs._schreibe_json_atomar(quittung_ok, {
        "ende": {"run_id": "d4", "exit_code": 0,
                 "finished_at": "2026-10-20T10:00:00+00:00"}})
    rc = gs._schonfrist_tod_melden(args, "d4", gs.LaufStart(4243, None, True),
                                   log_ok, quittung_ok)
    out = capsys.readouterr().out
    assert rc == 0 and "🟡" in out and "Exit 0" in out and "🟢" not in out, out
    assert log_ok in out, out


# (g) Nachbesserung 2 (Audit R2, opus): die Schonfrist-Wartung erkennt den
#     nachweislichen Tod selbst — unsicher ist kein Tod (fail-safe).
def test_schonfrist_erkennung_tot_unsicher_ohne_todesbehauptung(
        tmp_path, monkeypatch):
    welle_lauf_datei = tmp_path / "meldung79.log"
    welle_lauf_datei.write_text("[graph-starter] Lauf gestartet (PID 1)\n",
                                encoding="utf-8")
    pfad = str(welle_lauf_datei)
    wl_mod = gs._pk()
    monkeypatch.setattr(wl_mod, "_pid_alive", lambda p: False)
    assert gs._schonfrist_warten_auf_erste_meldung(pfad, 4711) is True
    monkeypatch.setattr(wl_mod, "_pid_alive", lambda p: None)
    assert gs._schonfrist_warten_auf_erste_meldung(pfad, 4711) is False  # unsicher = kein Tod
    # Wachstum über den Anfangsstand hinaus -> kein Tod; die 10-s-Kappe wird
    # mit einem Zeit-Sprung deaktiviert (Prüfgroesse bleibt der Stand-Wechsel).
    monkeypatch.setattr(wl_mod, "_pid_alive", lambda p: True)
    zeile_zaehler = {"n": 0}
    monoton = gs.time.time

    def gesprungene_zeit():
        zeile_zaehler["n"] += 1
        if zeile_zaehler["n"] > 1:
            return 1e12                        # jenseits jeder Kappe -> Quittung
        return monoton()

    monkeypatch.setattr(gs.time, "time", gesprungene_zeit)
    monkeypatch.setattr(gs.time, "sleep", lambda s: None)
    assert gs._schonfrist_warten_auf_erste_meldung(pfad, 4711) is False


# (h) Nachbesserung 3 (Audit R3, bindender Einwand opus): der Graph schreibt
#     seine Fehlerzeile (argparse/Vorflug) und stirbt DANACH — das Log-Wachstum
#     beendet nur das Warten; die Schlusspruefung erkennt den Tod trotzdem und
#     `starte` meldet nicht 🟢.
def test_schonfrist_fehlerzeile_dann_tod_wird_erkannt(tmp_path, monkeypatch):
    log = tmp_path / "fehlerzeile.log"
    log.write_text("[graph-starter] Lauf gestartet (PID 1)\n", encoding="utf-8")
    pfad = str(log)
    wl_mod = gs._pk()
    zustand = {"tot": False}

    def pid_alive(_pid):
        # lebt, bis die Fehlerzeile geschrieben ist — danach nachweislich tot
        return False if zustand["tot"] else True

    def sleep(_s):
        with open(pfad, "a", encoding="utf-8") as f:
            f.write("graph: error: the following arguments are required: --x\n")
        zustand["tot"] = True

    monkeypatch.setattr(wl_mod, "_pid_alive", pid_alive)
    monkeypatch.setattr(gs.time, "sleep", sleep)
    assert gs._schonfrist_warten_auf_erste_meldung(pfad, 4711) is True


def test_schonfrist_fehlerzeile_dann_endmarke_wird_erkannt(tmp_path, monkeypatch):
    """Dieselbe Lage, aber der Prozess-Check ist unsicher (None): die eigene
    Endmarke in der Quittung genuegt als Beleg des Endes."""
    log = tmp_path / "fehlerende.log"
    log.write_text("[graph-starter] Lauf gestartet (PID 1)\n", encoding="utf-8")
    pfad = str(log)
    quittung = gs._quittung_pfad_zu_log(pfad)
    wl_mod = gs._pk()

    def sleep(_s):
        with open(pfad, "a", encoding="utf-8") as f:
            f.write("[VORFELD-TREUE] Papier fehlt\n")
        gs._schreibe_json_atomar(quittung, {"ende": {"run_id": "e1",
                                                      "exit_code": 2}})

    monkeypatch.setattr(wl_mod, "_pid_alive", lambda p: True)
    monkeypatch.setattr(gs.time, "sleep", sleep)
    assert gs._schonfrist_warten_auf_erste_meldung(pfad, 4711) is True


def test_schonfrist_fehlerzeile_exit2_ohne_halt_meldet_rot(tmp_path, capsys):
    """Fehlerzeile + Endmarke Exit 2 OHNE eigenen Go-Halt-Checkpoint (Datei
    fehlt) -> laut 🔴 mit Log-Pfad und Endmarke, kein 🟢, kein Go-Halt."""
    log_pfad = os.path.abspath(str(tmp_path / "argfehler.log"))
    open(log_pfad, "w", encoding="utf-8").write(
        "[graph-starter] Lauf gestartet\n"
        "graph: error: unrecognized arguments: --kaputt\n")
    quittung = gs._quittung_pfad_zu_log(log_pfad)
    gs._schreibe_json_atomar(quittung, {
        "run_id": "x", "started_at": "2026-10-20T10:00:00+00:00",
        "ende": {"run_id": "x", "exit_code": 2,
                 "finished_at": "2026-10-20T10:00:01+00:00"}})
    args = types.SimpleNamespace(welle_id="W-SF-3", set_id="ticket-9002",
                                 checkpoint_db=str(tmp_path / "fehlt.sqlite"))
    rc = gs._schonfrist_tod_melden(args, "x", gs.LaufStart(4711, None, True),
                                   log_pfad, quittung)
    out = capsys.readouterr().out
    assert rc == 0 and "🟢" not in out and "🔴" in out, out
    assert "Exit 2" in out and log_pfad in out, out
    assert "Go-Halt" not in out, out


def test_schonfrist_go_halt_ist_pause_kein_rot(tmp_path, monkeypatch, capsys):
    """Hinweis opus (Audit R3): Endmarke Exit 2 UND eigener Checkpoint mit
    offenem Interrupt -> Go-Halt mit Fingerabdruck, kein 🔴. Zustandsquelle
    ist der Checkpoint (wie `status`), nicht die Log-Zeile."""
    log_pfad = os.path.abspath(str(tmp_path / "halt.log"))
    fp = "ab" * 32
    open(log_pfad, "w", encoding="utf-8").write(
        f"[graph-starter] Lauf gestartet\nPlan-Fingerabdruck: {fp}\n")
    quittung = gs._quittung_pfad_zu_log(log_pfad)
    start_angaben = gs._fortsetz_angaben(gs.build_parser().parse_args(_basis_args(tmp_path)))
    gs._schreibe_json_atomar(quittung, {
        "start_angaben": start_angaben,
        "run_id": "h1", "started_at": "2026-10-20T10:00:00+00:00",
        "ende": {"run_id": "h1", "exit_code": 2,
                 "finished_at": "2026-10-20T10:00:05+00:00"}})
    stand = {"fehler": None, "vorhanden": True, "interrupt": True, "ende": False,
             "letzter_knoten": "bau_go_node", "abbruch_grund": None,
             "ts": "2026-10-20T10:00:04+00:00"}
    gp = gs._gp()
    monkeypatch.setattr(gp, "checkpoint_stand", lambda db, t: dict(stand))
    monkeypatch.setattr(gp, "faden_steuere_stand", lambda db, t: {
        "fehler": None, "vorhanden": True, "next": ["claim_node"],
        "werte": {"steuer_profil_name": "vor_bau", "erwarteter_plan_fp": fp},
        "halt_art": "statisch"})  # Faden fuehrt den Fingerabdruck wie im echten Graph
    args = types.SimpleNamespace(welle_id="W-SF-4", set_id="ticket-9002",
                                 checkpoint_db=str(tmp_path / "cp.sqlite"))
    rc = gs._schonfrist_tod_melden(args, "h1", gs.LaufStart(4711, None, True),
                                   log_pfad, quittung)
    out = capsys.readouterr().out
    assert rc == 0 and "Halt" in out and "🔴" not in out and "🟢" not in out, out
    assert gs._fortsetz_befehl(start_angaben, "go:" + fp) in out, out
    # Gegenprobe: derselbe Interrupt, aber VOR dem Start dieses Laufs -> kein
    # Go-Halt (fremder Vorlauf-Stand), sondern laut 🔴.
    stand["ts"] = "2026-10-20T09:00:00+00:00"
    rc = gs._schonfrist_tod_melden(args, "h1", gs.LaufStart(4711, None, True),
                                   log_pfad, quittung)
    out = capsys.readouterr().out
    assert rc == 0 and "🔴" in out and "Go-Halt" not in out, out
    # Antwort-Halt (dynamisch): `go` ohne Fingerabdruck, nie `go:`.
    stand["ts"] = "2026-10-20T10:00:04+00:00"
    monkeypatch.setattr(gp, "faden_steuere_stand", lambda db, t: {
        "fehler": None, "vorhanden": True, "next": ["antwort_halt_node"],
        "werte": {}, "halt_art": "dynamisch"})
    rc = gs._schonfrist_tod_melden(args, "h1", gs.LaufStart(4711, None, True),
                                   log_pfad, quittung)
    out = capsys.readouterr().out
    assert rc == 0 and gs._fortsetz_befehl(start_angaben, "go") in out, out
    assert "go:" not in out, out


def _fortsetz_test_args():
    return gs.build_parser().parse_args([
        "--konzept-doc", "keins", "--hauptplan-doc", "papier/Haupt plan.md",
        "--plan-doc", "papier/Plan eins.md", "--plan-doc", "papier/Plan 'zwei'.md",
        "--build-model", "opencode-go/deepseek-v4.1-flash", "--build-task-file", "bau Auftrag.md",
        "--prompt-file", "audit.md", "--build-out-dir", _L + "/Bau Ordner",
        "--test-path", _L + "/Bau Ordner/tests/a.py", "--test-path", _L + "/Bau Ordner/tests/b.py",
        "--state-out", "stand.json", "--workspace-root", _L + "/Werk stueck",
        "--build-cli", "opencode", "--pruefer-override", "0=claude:sonnet",
        "--pruefer-override", "1=codex:gpt-5", "--native", "claude",
        "--steuer-profil", "vor_bau", "--pruef-stufe", "mittel",
        "--plan-auftrag", "plan Auftrag.md",
        "--checkpoint-db", _L + "/Lauf Daten/cp.sqlite", "--python", r"C:\Python Ort\python.exe",
        "--von", "bau", "--bis", "bau", "--halt-verwerfen",
        "--fortsetzen", "go", "--hans-go", "Nicht kopieren",
        "--kern-budget-go", "Auch nicht kopieren", "--vorfeld-tor", "aus",
    ])


def _befehl_tokens(zeile):
    befehl = zeile[zeile.index("python scripts/graph_starter.py "):]
    if os.name == "nt":
        from _werkzeug_probe import erste_startbare, skip_ohne_werkzeug
        shell, grund = erste_startbare(("pwsh", "powershell"), args=(
            "-NoProfile", "-Command", "$PSVersionTable.PSVersion.Major"))
        if shell is None:
            skip_ohne_werkzeug("PowerShell", grund=grund)
        # Eine Funktion statt Python ausfuehren: echte Shell-Tokenisierung,
        # aber weder Starter noch Graph starten.
        probe = subprocess.run([
            shell, "-NoProfile", "-NonInteractive", "-Command",
            "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new(); "
            "function python { ConvertTo-Json -Compress -InputObject @($args) }; " + befehl,
        ], capture_output=True, text=True, encoding="utf-8",
            stdin=subprocess.DEVNULL, timeout=120, **start_hilfe.verborgen_kwargs())
        assert probe.returncode == 0, probe.stderr
        return ["python"] + json.loads(probe.stdout)
    return shlex.split(befehl)


def _befehl_args(zeile):
    tokens = _befehl_tokens(zeile)
    assert tokens[:2] == ["python", "scripts/graph_starter.py"]
    return gs.build_parser().parse_args(tokens[2:])


@pytest.mark.parametrize("art,werte,ende", [
    ("dynamisch", {}, "go"),
    ("statisch", {"welle_id": "ticket-1862", "erwarteter_plan_fp": "ab" * 32}, "go:" + "ab" * 32),
    ("statisch", {"welle_id": "TEST-1862", "erwarteter_plan_fp": "ab" * 32}, "go"),
    ("statisch", {"welle_id": "ticket-1862"}, "go"),
    ("dynamisch", {"plan_gc_router_urteil": [{"raw_output": "Falsche Aussage"}]}, "go"),
])
def test_fertige_fortsetz_zeile_parser_roundtrip(tmp_path, art, werte, ende):
    original = _fortsetz_test_args()
    angaben = gs._fortsetz_angaben(original)
    log = tmp_path / "halt.log"
    log.write_text("Plan-Fingerabdruck: " + "ab" * 32 + "\n", encoding="utf-8")
    zeilen = gs._go_halt_fortsetz_zeilen(str(log), art, werte, angaben=angaben)
    fortsetz_zeile = next(z for z in zeilen if z.startswith("Fortsetzen mit "))
    # Die gesamte angezeigte Befehlszeile muss ohne abgeschnittene Erklaerung parsen.
    assert fortsetz_zeile.endswith(" --fortsetzen " + ende)
    args = _befehl_args(fortsetz_zeile)
    assert args.fortsetzen == ende
    assert args.von is args.bis is None and not args.halt_verwerfen
    assert args.hans_go is args.kern_budget_go is args.vorfeld_tor is None
    for name, wert in vars(original).items():
        if name not in {"von", "bis", "halt_verwerfen", "fortsetzen", "hans_go",
                        "kern_budget_go", "vorfeld_tor"}:
            assert getattr(args, name) == wert, name
    if werte.get("plan_gc_router_urteil"):
        neu = _befehl_args(next(z for z in zeilen if z.startswith("Neulauf ")))
        assert neu.halt_verwerfen and neu.von == neu.bis == "gegencheck"
        assert neu.fortsetzen is None and neu.plan_auftrag is None
        assert neu.plan_doc == original.plan_doc and neu.test_path == original.test_path
        assert neu.hans_go is neu.kern_budget_go is neu.vorfeld_tor is None
        assert any("Detailtiefe-Wunsch ohne falsche Aussage" in z for z in zeilen)
    else:
        assert not any(z.startswith("Neulauf ") for z in zeilen)


@pytest.mark.parametrize("halt_art", ["statisch", None])
@pytest.mark.parametrize("log_art", ["leer", "fehlt"])
def test_fortsetz_zeile_ohne_lesbaren_fingerabdruck(tmp_path, halt_art, log_art):
    log = tmp_path / "halt.log"
    if log_art == "leer":
        log.write_text("kein Fingerabdruck\n", encoding="utf-8")
    zeilen = gs._go_halt_fortsetz_zeilen(
        str(log), halt_art,
        {"welle_id": "ticket-1862", "erwarteter_plan_fp": "ab" * 32},
        angaben=gs._fortsetz_angaben(_fortsetz_test_args()))
    befehl = next(z for z in zeilen if "--fortsetzen go:PLAN_FP" in z)
    assert "<" not in befehl and ">" not in befehl
    assert befehl.endswith(" --fortsetzen go:PLAN_FP")
    hinweis = "PLAN_FP durch den 64-stelligen Plan-Fingerabdruck aus der Halt-Ausgabe ersetzen."
    assert hinweis in zeilen and hinweis not in befehl
    fp = "ab" * 32
    assert _befehl_args(befehl.replace("PLAN_FP", fp)).fortsetzen == "go:" + fp


@pytest.mark.parametrize("werte", [
    ["Hans' Plan.md", _L + "/Bau Ordner/", "", 'Plan "zwei".md'],
    ["$env:USERPROFILE", "`echo nein`", "a;b&c|d", "Zeile1\nZeile2"],
])
def test_kopierzeile_shell_roundtrip(werte):
    befehl = "python scripts/graph_starter.py " + gs._shell_angaben(werte)
    assert _befehl_tokens(befehl) == ["python", "scripts/graph_starter.py"] + werte


def test_posix_quotierung_bleibt_posix(monkeypatch):
    monkeypatch.setattr(gs, "os", types.SimpleNamespace(name="posix"))
    werte = ["Hans' Plan.md", 'Plan "zwei".md', "$HOME", ""]
    assert shlex.split(gs._shell_angaben(werte)) == werte


def test_fortsetz_angaben_decken_parser_ab():
    with pytest.raises(SystemExit):
        gs.build_parser().parse_args(["--wahl-grund", "Aufrufer-Grund"])
    ausgeschlossen = {"help", "von", "bis", "halt_verwerfen", "fortsetzen",
                       "hans_go", "kern_budget_go", "regel_go", "vorfeld_tor",
                      # E5 (#2224): der Wert steht im gespeicherten Zustand, kein Start-Eingabewert der Kopierzeile
                      "fuellstand"}
    erwartet = {a.dest for a in gs.build_parser()._actions} - ausgeschlossen
    args = _fortsetz_test_args()
    args.plan_docs_from = "Plan Liste.txt"
    args.beispiel_auftrag = "Beispiel Auftrag.md"
    args.beispiel_test = ["tests/test_beispiel_eins.py", "tests/test_beispiel_zwei.py"]
    args.beispiel_cli = "opencode"
    args.beispiel_model = "test-schreiber-modell"
    args.plan_modell = "keins"
    args.plan_modell_grund = "Autor unbekannt: Test des vollständigen Transports"
    args.wahl_grund = "Grund der Wahl"
    tokens = gs._fortsetz_angaben(args)
    assert "--wahl-grund" not in tokens
    assert {t[2:].replace("-", "_") for t in tokens if t.startswith("--")} == erwartet
    # Alternative Plan-Quelle separat, ohne die direkte Liste.
    args.plan_doc = []
    fort = _befehl_args(gs._fortsetz_befehl(gs._fortsetz_angaben(args), "go"))
    assert fort.plan_docs_from == "Plan Liste.txt" and fort.plan_doc == []
    for name in ("beispiel_auftrag", "beispiel_test", "beispiel_cli", "beispiel_model"):
        assert getattr(fort, name) == getattr(args, name)


def test_alte_quittung_fortsetz_angaben_fehlen_laut():
    zeilen = gs._go_halt_fortsetz_zeilen(None, "dynamisch", {
        "plan_gc_router_urteil": ["Einwand"]})
    assert zeilen[0] == "Fortsetzen mit --fortsetzen go"
    assert any("Start-Angaben der Quittung fehlen" in z and
               "Papier-/Lauf-Angaben selbst mitgeben" in z for z in zeilen)
    assert not any("python scripts/graph_starter.py" in z for z in zeilen)
    # Nur mit selbst mitgegebenen Angaben ist die alte Kurzzeile fahrbar.
    tokens = gs._fortsetz_angaben(_fortsetz_test_args()) + shlex.split(
        zeilen[0].removeprefix("Fortsetzen mit "))
    assert gs.build_parser().parse_args(tokens).fortsetzen == "go"


def test_fortsetz_zeile_besteht_mitgabe_pruefung(monkeypatch):
    original = _fortsetz_test_args()
    monkeypatch.setattr(gs, "_teil_aus_faden", lambda db, kennung: {
        "von": "bau", "bis": "bau"})
    args = _befehl_args(gs._fortsetz_befehl(gs._fortsetz_angaben(original), "go"))
    teil, fehler = gs._teil_pruefen_vor_dem_lauf(args)
    assert fehler is None and teil is not None
    # Reale Start-Angaben MIT Plan-Schreibauftrag: nur beim Pruef-Neulauf
    # entfaellt dieser, da Station plan ausserhalb des neuen Teils liegt.
    assert original.plan_auftrag is not None
    angaben = gs._fortsetz_angaben(original)
    neu = _befehl_args(gs._neulauf_befehl(angaben))
    assert neu.plan_auftrag is None
    assert "--plan-auftrag" in angaben  # gespeicherte Angaben unveraendert
    teil, fehler = gs._teil_pruefen_vor_dem_lauf(neu)
    assert fehler is None and teil is not None


def test_start_quittung_speichert_nur_fortsetz_angaben(tmp_path, monkeypatch):
    argv = _basis_args(tmp_path) + ["--von", "bau", "--bis", "bau", "--halt-verwerfen"]
    erwartet = gs._fortsetz_angaben(gs.build_parser().parse_args(argv))
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0 and rec.call_keys() == ["graph"]
    quittung = gs._lade_quittung("ticket-42", "ticket-42", None)
    assert quittung["start_angaben"] == erwartet
    assert not {"--von", "--bis", "--halt-verwerfen"}.intersection(quittung["start_angaben"])


def test_go_halt_fortsetz_zeilen_nach_halt_art(tmp_path):
    """Halt-Art aus dem Faden: Antwort-Halt -> `go` (auch mit Fingerabdruck im
    Log), geplante Pause -> `go:<fp>`, unbestimmbar -> beide Wege laut."""
    fp = "cd" * 32
    log = tmp_path / "h.log"
    log.write_text(f"Plan-Fingerabdruck: {fp}\n", encoding="utf-8")
    leer = tmp_path / "leer.log"
    leer.write_text("nichts\n", encoding="utf-8")
    dyn = "\n".join(gs._go_halt_fortsetz_zeilen(str(log), "dynamisch"))
    assert dyn.startswith("Fortsetzen mit --fortsetzen go\n"), dyn
    assert "Start-Angaben der Quittung fehlen" in dyn
    werte = {"welle_id": "W-X", "erwarteter_plan_fp": fp}
    sta = gs._go_halt_fortsetz_zeilen(str(log), "statisch", werte)
    assert f"Fortsetzen mit --fortsetzen go:{fp}" in sta, sta
    sta0 = "\n".join(gs._go_halt_fortsetz_zeilen(str(leer), "statisch", werte))
    assert "go:PLAN_FP" in sta0, sta0
    # Werte gar nicht lesbar -> unbestimmt, beide Wege laut (keine Ratelogik).
    stan = "\n".join(gs._go_halt_fortsetz_zeilen(str(log), "statisch"))
    assert "nicht bestimmbar" in stan and "go:PLAN_FP" in stan, stan
    for art in (None, ""):
        unb = "\n".join(gs._go_halt_fortsetz_zeilen(str(log), art))
        assert "nicht bestimmbar" in unb, unb
        assert "\n--fortsetzen go\n" in unb and "go:PLAN_FP" in unb, unb
    assert "nicht bestimmbar" in "\n".join(gs._go_halt_fortsetz_zeilen(None))

def _status_halt_stub(monkeypatch, tmp_path, welle, run_id, halt_art, werte, log_text):
    """Status-Lauf mit Exit-2-Endmarke; Faden-Stand per Stub (Halt-Art/Werte)."""
    monkeypatch.setattr(gs._gp(), "REPO_ROOT", Path(tmp_path))
    db = tmp_path / "cp.sqlite"
    _faden_schreiben(db, welle, interrupt_=True)
    alt = _iso(datetime.now(timezone.utc) - timedelta(hours=1))
    log = tmp_path / (run_id + ".log")
    log.write_text(log_text, encoding="utf-8")
    _quittung_schreiben(welle, run_id, started_at=alt, log=str(log),
                        start_angaben=gs._fortsetz_angaben(
                            gs.build_parser().parse_args(_basis_args(tmp_path))),
                        checkpoint_db=str(db),
                        ende={"run_id": run_id, "exit_code": 2,
                              "finished_at": _iso(datetime.now(timezone.utc))})
    monkeypatch.setattr(gs._gp(), "faden_steuere_stand", lambda d, t: {
        "fehler": None, "vorhanden": True, "next": ["knoten_x"],
        "werte": werte, "halt_art": halt_art})
    return _status_lauf(tmp_path, welle, run_id, db)


def test_status_antwort_halt_zeigt_go_ohne_fingerabdruck(
        tmp_path, capsys, monkeypatch):
    """`status` am Antwort-Halt (Exit 2, halt_art=dynamisch): `--fortsetzen go`,
    kein `go:`, Kopfzeile "Antwort-Halt" statt "geplante Pause" — auch wenn die
    Meldungsdatei einen Fingerabdruck zeigt. Rot, wenn die Status-Aufrufstelle
    `halt_art` nicht uebergibt."""
    fp = "ef" * 32
    rc = _status_halt_stub(monkeypatch, tmp_path, "W-ST-DYN", "dyn", "dynamisch",
                           {"steuer_profil_name": "vor_bau"}, "  Plan-Fingerabdruck: %s\n" % fp)
    out = capsys.readouterr().out
    assert rc == 2 and "Zustand: Halt" in out, out
    assert "Fortsetzen mit python scripts/graph_starter.py " in out, out
    assert "--fortsetzen go" in out and "go:" not in out and fp not in out, out
    assert "Antwort-Halt" in out and "geplante Pause" not in out, out


def test_status_statischer_halt_test_welle_zeigt_nacktes_go(
        tmp_path, capsys, monkeypatch):
    """Statischer Halt einer TEST-Welle (kein Fingerabdruck erwartet): `status`
    nennt `--fortsetzen go`, nie den Platzhalter `go:<plan_fp>`. Rot, wenn die
    Status-Aufrufstelle die Faden-Werte nicht uebergibt."""
    rc = _status_halt_stub(monkeypatch, tmp_path, "TEST-ST-STAT", "stat", "statisch",
                           {"welle_id": "TEST-ST-STAT", "steuer_profil_name": "vor_bau"},
                           "[PROFIL-HALT] Halt\n")
    out = capsys.readouterr().out
    assert rc == 2 and "geplante Pause" in out, out
    assert "Fortsetzen mit python scripts/graph_starter.py " in out, out
    assert "--fortsetzen go" in out and "go:" not in out, out


def test_go_halt_fortsetz_zeilen_test_welle_und_echte_welle(tmp_path):
    fp = "12" * 32
    log = tmp_path / "h.log"
    log.write_text("nichts\n", encoding="utf-8")
    test = "\n".join(gs._go_halt_fortsetz_zeilen(
        str(log), "statisch", {"welle_id": "TEST-X"}))
    assert "Fortsetzen mit --fortsetzen go\n" in test and "go:" not in test.replace("go:<fp>", ""), test
    log.write_text("Plan-Fingerabdruck: %s\n" % fp, encoding="utf-8")
    echt = gs._go_halt_fortsetz_zeilen(
        str(log), "statisch", {"welle_id": "W-ECHT", "erwarteter_plan_fp": fp})
    assert f"Fortsetzen mit --fortsetzen go:{fp}" in echt, echt
    # Gegenfall: Feld im Faden gesetzt -> go:<fp>.
    mit = gs._go_halt_fortsetz_zeilen(
        str(log), "statisch", {"welle_id": "W-ECHT", "erwarteter_plan_fp": fp})
    assert f"Fortsetzen mit --fortsetzen go:{fp}" in mit, mit


def test_go_halt_fortsetz_zeilen_statisch_ohne_erwarteten_fp_nacktes_go(tmp_path):
    """Audit R2: statischer Halt, Nicht-TEST-Welle, `erwarteter_plan_fp` fehlt
    oder leer -> der Graph lehnt `go:<fp>` ab; der Starter nennt nacktes `go`
    (auch wenn die Meldungsdatei einen Fingerabdruck zeigt)."""
    fp = "34" * 32
    log = tmp_path / "h.log"
    log.write_text("Plan-Fingerabdruck: %s\n" % fp, encoding="utf-8")
    for werte in ({"welle_id": "W-ECHT"},
                  {"welle_id": "W-ECHT", "erwarteter_plan_fp": ""},
                  {"welle_id": "W-ECHT", "erwarteter_plan_fp": None},
                  {"welle_id": "W-ECHT", "erwarteter_plan_fp": "  "}):
        zeilen = gs._go_halt_fortsetz_zeilen(str(log), "statisch", werte)
        text = "\n".join(zeilen)
        assert zeilen[0] == "Fortsetzen mit --fortsetzen go", text
        assert "go:%s" % fp not in text and "Plan-Fingerabdruck: %s" % fp not in text, text


def test_status_statischer_halt_ohne_erwarteten_fp_zeigt_nacktes_go(
        tmp_path, capsys, monkeypatch):
    """Rot, wenn der Starter am statischen Halt ohne `erwarteter_plan_fp` im Faden
    `go:<fp>` nennt, das der Graph abweisen wuerde."""
    rc = _status_halt_stub(monkeypatch, tmp_path, "W-ST-OHNEFP", "ohnefp", "statisch",
                           {"welle_id": "W-ST-OHNEFP", "steuer_profil_name": "vor_bau"},
                           "  Plan-Fingerabdruck: %s\n" % ("56" * 32))
    out = capsys.readouterr().out
    assert rc == 2 and "geplante Pause" in out, out
    assert "Fortsetzen mit python scripts/graph_starter.py " in out, out
    fortsetz_zeile = next(z.strip() for z in out.splitlines() if "Fortsetzen mit " in z)
    assert _befehl_args(fortsetz_zeile).fortsetzen == "go"
    assert "go:" not in out.replace("go:<fp>", ""), out


@pytest.mark.parametrize("exit_code", [1, 2, 0])
def test_r5_spaeterer_go_halt_gehoert_nicht_zum_alten_lauf(
        tmp_path, capsys, exit_code):
    """Echte DB: A endet, erst DANACH schreibt B derselben Welle einen Halt."""
    welle = "W-R5-NACHFOLGER"
    db = tmp_path / "spaeter.sqlite"
    start = _iso(datetime.now(timezone.utc) - timedelta(hours=1))
    ende = _iso(datetime.now(timezone.utc) - timedelta(minutes=1))
    _quittung_schreiben(welle, "lauf-a", started_at=start, checkpoint_db=str(db),
                        ende={"run_id": "lauf-a", "exit_code": exit_code,
                              "finished_at": ende})
    _faden_schreiben(db, welle, interrupt_=True)  # Lauf B, nach A-Ende
    assert _status_lauf(tmp_path, welle, "lauf-a", db) == (0 if exit_code == 0 else 1)
    out = capsys.readouterr().out
    assert "Go-Halt" not in out and "--fortsetzen" not in out, out
    assert ("fertig" if exit_code == 0 else "Fehlerende") in out, out


def test_r5_eigener_fehlercode_wird_nicht_von_interrupt_ueberdeckt(tmp_path, capsys):
    welle = "W-R5-FEHLER"
    db = tmp_path / "halt.sqlite"
    start = _iso(datetime.now(timezone.utc) - timedelta(minutes=1))
    _faden_schreiben(db, welle, interrupt_=True)
    _quittung_schreiben(welle, "fehler", started_at=start, checkpoint_db=str(db),
                        ende={"run_id": "fehler", "exit_code": 1,
                              "finished_at": _iso(datetime.now(timezone.utc))})
    assert _status_lauf(tmp_path, welle, "fehler", db) == 1
    out = capsys.readouterr().out
    assert "Fehlerende" in out and "Go-Halt" not in out, out


@pytest.mark.parametrize("lage", ["fremd", "lesefehler", "fehlt", "leer", "maengel"])
def test_3473_fehlerende_maengelstand_nur_bei_lesbarem_eigenem_faden(
        tmp_path, monkeypatch, capsys, lage):
    welle, run_id = "TEST-3473-STATUS", "fehler"
    db = tmp_path / "status.sqlite"
    start = _iso(datetime.now(timezone.utc) - timedelta(hours=1))
    ende = _iso(datetime.now(timezone.utc) - timedelta(minutes=1))
    _faden_schreiben(db, welle, interrupt_=True)
    _quittung_schreiben(welle, run_id, started_at=start, checkpoint_db=str(db),
                        ende={"run_id": run_id, "exit_code": 1,
                              "finished_at": ende if lage == "fremd" else
                              _iso(datetime.now(timezone.utc))})
    monkeypatch.setattr(gs._gp(), "faden_steuere_stand", lambda d, t: {
        "fehler": "Lesefehler" if lage == "lesefehler" else None,
        "vorhanden": lage != "fehlt", "next": [],
        # Fremde/unlesbare Werte duerfen keine Aussage ueber diesen Lauf liefern.
        "werte": {"e2_maengel": [] if lage == "leer" else ["offener Einwand"]}})
    assert _status_lauf(tmp_path, welle, run_id, db) == 1
    out = capsys.readouterr().out
    zeile = next(z for z in out.splitlines() if "Neustart:" in z)
    if lage in ("fremd", "lesefehler", "fehlt"):
        assert "im Faden: nicht bestimmbar" in zeile
        assert "im Faden: keine" not in zeile
        assert "--von <station>" in zeile
    elif lage == "leer":
        assert "im Faden: keine" in zeile
        assert "nicht bestimmbar" not in zeile
    else:
        assert "--von bau" in zeile and "gleichem Plan-Stand" in zeile


def test_r5_unlesbarer_checkpoint_ist_nie_fertig(tmp_path, capsys):
    welle = "W-R5-KAPUTT"
    db = tmp_path / "kaputt.sqlite"
    db.write_bytes(b"keine SQLite-Datenbank")
    _quittung_schreiben(welle, "kaputt", started_at=_iso(datetime.now(timezone.utc)),
                        checkpoint_db=str(db),
                        ende={"run_id": "kaputt", "exit_code": 0,
                              "finished_at": _iso(datetime.now(timezone.utc))})
    assert _status_lauf(tmp_path, welle, "kaputt", db) == 3
    out = capsys.readouterr().out
    assert "nicht sicher bestimmbar (Checkpoint nicht lesbar:" in out, out
    assert "Zustand: fertig" not in out, out


@pytest.mark.skipif(os.name != "nt", reason="echter Windows-WMI-Start")
@pytest.mark.parametrize("tod_unbelegt", [False, True])
def test_r5_leerlog_timeout_beendet_nur_eigenen_prozess_oder_behaelt_quittung(
        tmp_path, monkeypatch, capsys, tod_unbelegt):
    """Echter WMI-Prozess OHNE Log. Nur Probe-Entry statt Starter-Wrapper;
    keine Prozess-Mocks. Auch der unklare Fall bleibt bis zur Nachpruefung lebend.
    """
    probe = tmp_path / "loglose_probe.py"
    probe.write_text(
        "import json, os, sys, time\n"
        "with open(sys.argv[2] + '.probe', 'w', encoding='utf-8') as f:\n"
        "    json.dump({'pid': os.getpid(), 'cwd': os.getcwd()}, f)\n"
        "while True: time.sleep(0.1)\n", encoding="utf-8")
    monkeypatch.setattr(gs, "__file__", str(probe))
    # Wert: 3 s nur in der Probe, nicht Produktivlimit; lange genug fuer
    # python-Import/Marker, danach echter Timeout- und Todesnachweis-Pfad.
    monkeypatch.setattr(gs, "_START_BELEG_KAPPE_S", 3.0)
    if tod_unbelegt:
        def innen(self):
            raise OSError("Probe: Todesnachweis absichtlich nicht verfuegbar")
    else:
        innen = gs._StartProzess.beenden
    griffe = []

    def griff_dann_beenden(self):
        # H7: Das Kind stirbt innerhalb von gs.main; ein Griff nach der
        # Rueckkehr kaeme zu spaet und muesste die Nummer neu oeffnen. Darum
        # kopiert der Test das Handle des Starters auf den LEBENDEN Prozess,
        # bevor `beenden` laeuft. Die Kopie haelt dasselbe Prozess-Objekt.
        griffe.append(halte_kopie(self.handle))
        innen(self)

    monkeypatch.setattr(gs._StartProzess, "beenden", griff_dann_beenden)
    try:
        assert gs.main(_basis_args(tmp_path)) != 0
        out = capsys.readouterr()
        marker = list((tmp_path / "graph_laeufe").glob("*.log.probe"))
        assert len(marker) == 1, (out.out, out.err)
        pid = json.loads(marker[0].read_text(encoding="utf-8"))["pid"]
        quittungen = list((tmp_path / "graph_laeufe").glob("*.json"))
        assert len(griffe) == 1, ("beenden lief nicht genau einmal",
                                  [g.meldung() for g in griffe], out.err)
        griff = griffe[0]
        assert griff.pid == pid, ("Griff haelt nicht die Probe", pid,
                                  griff.meldung())
        if tod_unbelegt:
            assert "nicht sicher bestimmbar" in out.err, out.err
            assert len(quittungen) == 2   # Quittung UND Umgebungsuebergabe
            q = gs._lade_quittung("ticket-42", "ticket-42", None)
            assert q is not None and q["run_id"]
            assert griff.zustand() == LEBT, griff.meldung()
        else:
            assert "Lauf NICHT gestartet (Startprozess beendet:" in out.err, out.err
            assert not quittungen
            assert griff.zustand() == TOT, griff.meldung()
    finally:
        # Ausschliesslich eigene Probe, nur ueber den kopierten Griff (er traegt
        # das Beenden-Recht des Starter-Handles); keine Nummer, kein taskkill.
        # Ein Griff, der nicht `lebt`, wird nicht angefasst: `unbestimmbar` macht
        # oben der Assert laut. Wert 5000 ms / Quelle: gleiche Kappe wie
        # `_StartProzess.beenden` (scripts/graph_starter.py:954-957) / Folge:
        # lebt die Probe danach noch, wird der Test rot mit der Griff-Meldung.
        for griff in griffe:
            if griff.zustand() == LEBT:
                assert griff.beenden(5000) == TOT, griff.meldung()


@pytest.mark.skipif(os.name != "nt", reason="echter Windows-WMI-Start")
def test_r5_fremder_aufrufer_cwd_kind_arbeitet_im_starter_repo(
        tmp_path, monkeypatch):
    probe = tmp_path / "cwd_probe.py"
    ziel = tmp_path / "kind_cwd.json"
    probe.write_text(
        "import json, os, sys\n"
        "with open(sys.argv[1], 'w', encoding='utf-8') as f:\n"
        "    json.dump({'cwd': os.getcwd(), 'pid': os.getpid()}, f)\n"
        "print('CWD-PROBE fertig', flush=True)\n", encoding="utf-8")
    fremd = tmp_path / "fremder_aufrufer"
    fremd.mkdir()
    monkeypatch.chdir(fremd)
    log = str(tmp_path / "cwd.log")
    gs._schreibe_json_atomar(gs._quittung_pfad_zu_log(log), {"run_id": "cwd"})
    start = gs._starte_lauf([str(probe), str(ziel)], sys.executable, log)
    # `gestorben` ist hier nur eine Momentaufnahme: Log-Wachstum beendet die
    # Schonfrist, waehrend das Kind noch abbauen kann
    # (scripts/graph_starter.py:1243-1255). Deshalb vor dem Lesen auf Tod warten.
    letzter_wert = None

    def kind_ist_tot():
        nonlocal letzter_wert
        letzter_wert = gs._pk()._pid_alive(start.pid)
        return letzter_wert is False

    # Wert: 5 s / Quelle: gleiche Sicherheitskappe wie _StartProzess.beenden
    # (scripts/graph_starter.py:954-957), keine Messung des Abbau-Fensters.
    # Takt: 0,05 s aus tests/_warten.py:25. Folge: nach dem Deckel rot,
    # auch bei unpruefbarem Zustand (None), mit dem letzten Rohwert.
    try:
        warte_bis(kind_ist_tot, 5.0, "Kindprozess nach Endmarke noch am Leben")
    except AssertionError as exc:
        raise AssertionError(
            f"{exc}; Lebend-Abfrage letzter Wert: {letzter_wert!r}") from exc
    daten = json.loads(ziel.read_text(encoding="utf-8"))
    assert os.path.samefile(daten["cwd"], os.path.dirname(gs._SCRIPTS_DIR))
    assert daten["pid"] == start.pid


def test_r6_toter_lauf_nennt_nicht_den_knoten_des_spaeteren_laufs(tmp_path, capsys):
    """Nachbesserung 5, Punkt 1 (Audit R6 deepseek, bindend): Lauf A ist tot und
    hat KEINE eigene Endmarke; danach schreibt Lauf B derselben Welle in
    denselben Faden. Status und Abbruchvermerk von A duerfen B's Knoten nicht
    als Knoten von A ausgeben. Ohne spaetere Quittung bleibt das alte Verhalten.
    """
    welle = "W-R6-NACHFOLGER-TOT"
    db = tmp_path / "a.sqlite"
    start_a = _iso(datetime.now(timezone.utc) - timedelta(hours=1))
    start_b = _iso(datetime.now(timezone.utc) - timedelta(minutes=30))
    pid = tote_nummer_mit_griff()
    _quittung_schreiben(welle, "lauf-a", started_at=start_a,
                        checkpoint_db=str(db), pid=pid)
    _quittung_schreiben(welle, "lauf-b", started_at=start_b,
                        checkpoint_db=str(db))
    stand = _faden_schreiben(db, welle)          # echter Checkpoint von B, JETZT
    assert gs._zeitpunkt_iso(stand["ts"]) > gs._zeitpunkt_iso(start_b), stand

    rc = gs.main(["status", "--welle-id", welle, "--set-id", "ticket-9001",
                  "--checkpoint-db", str(db), "--run-id", "lauf-a"])
    out = capsys.readouterr().out
    assert rc == 1, out
    assert "Zustand: tot" in out, out
    assert "letzter Knoten: nicht sicher zuordenbar" in out, out
    assert "zuletzt abgeschlossener Knoten: knoten" not in out, out

    # Gegenprobe: ohne spaetere Quittung derselben Welle ist der Stand diesem
    # Lauf zuordenbar (heutiges Verhalten) -> der Knoten wird genannt.
    welle2, db2 = "W-R6-ALLEIN-TOT", tmp_path / "b.sqlite"
    start_c = _iso(datetime.now(timezone.utc) - timedelta(hours=1))
    pid2 = tote_nummer_mit_griff()
    _quittung_schreiben(welle2, "allein", started_at=start_c,
                        checkpoint_db=str(db2), pid=pid2)
    _faden_schreiben(db2, welle2)
    rc = gs.main(["status", "--welle-id", welle2, "--set-id", "ticket-9001",
                  "--checkpoint-db", str(db2), "--run-id", "allein"])
    out = capsys.readouterr().out
    assert rc == 1, out
    assert "zuletzt abgeschlossener Knoten: build_node" in out, out


@pytest.mark.skipif(os.name != "nt", reason="echter Windows-WMI-Start")
def test_r6_startbeleg_im_wettlauf_nach_todesnachweis_raeumt_nicht(
        tmp_path, monkeypatch, capsys):
    """Nachbesserung 5, Punkt 2 (Audit R6 opus): Schreibt das Kind seine erste
    Meldung genau zwischen Log-Blick und Todesnachweis, wird die Quittung NICHT
    geloescht; der Starter meldet laut "nicht sicher bestimmbar".

    Deterministisch ohne Zeit-Schaetzung: der Todesnachweis wird durch einen
    Ersatz ersetzt, der in demselben Aufruf das Log fuellt und True liefert —
    genau die Wettlauf-Lage, nur ohne echtes Rennen. Echter WMI/python-Prozess
    als Startziel (kein Prozess-Mock).
    """
    marker = tmp_path / "wettlauf_probe.py"
    marker.write_text(
        "import json, os, sys, time\n"
        "with open(sys.argv[2] + '.probe', 'w', encoding='utf-8') as f:\n"
        "    json.dump({'pid': os.getpid()}, f)\n"
        "while True: time.sleep(0.1)\n", encoding="utf-8")
    monkeypatch.setattr(gs, "__file__", str(marker))
    original_beendet = gs._StartProzess.beendet
    original_beenden = gs._StartProzess.beenden
    log_dir = str(tmp_path / "graph_laeufe")

    def beendet_und_log_schreiben(self, warte_ms=0):
        # Erst wenn der echte Probelauf seine PID abgelegt hat, gilt er als
        # gestartet; dann faellt in EINEM Schritt der Todesnachweis UND die
        # erste Logzeile — genau die Wettlauf-Lage, ohne Zeit-Schaetzung.
        if not list((tmp_path / "graph_laeufe").glob("*.log.probe")):
            return False
        for name in os.listdir(log_dir):
            if name.endswith(".env.json"):
                continue
            try:
                with open(os.path.join(log_dir, name), encoding="utf-8") as f:
                    log_pfad = (json.load(f) or {}).get("log")
            except (OSError, ValueError):
                continue
            if log_pfad and (not os.path.exists(log_pfad)
                             or os.path.getsize(log_pfad) == 0):
                with open(log_pfad, "a", encoding="utf-8") as f:
                    f.write("[graph-starter] Lauf gestartet\n")
        return True

    monkeypatch.setattr(gs._StartProzess, "beendet", beendet_und_log_schreiben)
    vor_start = time.time()
    try:
        assert gs.main(_basis_args(tmp_path)) != 0
        out = capsys.readouterr()
        assert "nicht sicher bestimmbar" in out.err, out.err
        assert "Wettlauf nach dem Todesnachweis" in out.err, out.err
        assert "Quittung und Umgebungsuebergabe bleiben erhalten" in out.err, out.err
        # Quittung UND Umgebungsuebergabe bleiben liegen (nichts geloescht).
        assert len(list((tmp_path / "graph_laeufe").glob("*.json"))) == 2
        probe_marker = list((tmp_path / "graph_laeufe").glob("*.log.probe"))
        assert len(probe_marker) == 1, out
        pid = json.loads(probe_marker[0].read_text(encoding="utf-8"))["pid"]
        assert gs._pk()._pid_alive(pid) is True
    finally:
        monkeypatch.setattr(gs._StartProzess, "beendet", original_beendet)
        for pfad in (tmp_path / "graph_laeufe").glob("*.log.probe"):
            pid = json.loads(pfad.read_text(encoding="utf-8"))["pid"]
            if gs._pk()._pid_alive(pid) is True:
                p = gs._StartProzess(pid, gs._start_bilder(sys.executable)[0],
                                     vor_start, time.time())
                try:
                    original_beenden(p)
                    assert original_beendet(p) is True
                finally:
                    p.close()


# ---------------------------------------------------------------------------
# Audit-Nachbesserung Runde 1 (Fix 1): A1 PID-Wiederverwendung, A2 Vorboten-Nummer
# ---------------------------------------------------------------------------
def test_a1_lauf_kind_finden_gibt_die_gemessene_startzeit_mit():
    """A1: der FILETIME-Rohwert aus dem Schnappschuss darf nicht verworfen
    werden — er geht als Paar mit der PID zurueck (das endgueltige Handle
    verlangt ihn gleich)."""

    class FakeWl:
        def _win_kind_pid(self, eltern_pid, bilder, nach_filetime):
            return (555001, 999)

    assert gs._lauf_kind_finden(FakeWl(), 424200, {"x"}, 111,
                                time.monotonic() + 5) == (555001, 999)


@pytest.mark.skipif(os.name != "nt", reason="ctypes.WinDLL (Prozess-Handle) nur unter Windows")
@pytest.mark.parametrize("fall", ["startzeit", "eltern"])
def test_a1_falsche_identitaet_am_handle_wird_nicht_anerkannt(monkeypatch, fall):
    """A1: stimmt die Startzeit am endgueltigen Handle nicht mit der im
    Schnappschuss gemessenen ueberein (oder die Eltern-Nummer nicht), wird der
    Prozess NICHT anerkannt und NICHT beendet (Monkeypatch der Identitaets-Hilfe;
    echter Handle auf den eigenen Prozess, kein Prozess-Mock)."""
    bild = gs._bilder_menge(sys.executable).pop()

    class FakeWl:
        def _win_prozess_identitaet(self, handle):
            return (999, bild)

        def _win_eltern_pid(self, pid):
            return 424200

    monkeypatch.setattr(gs, "_pk", lambda: FakeWl())
    beendet = []
    monkeypatch.setattr(gs._StartProzess, "beenden",
                        lambda self: beendet.append(self))
    kwargs = ({"startzeit_gleich": 1000, "eltern_pid": 424200} if fall == "startzeit"
              else {"startzeit_gleich": 999, "eltern_pid": 7})
    with pytest.raises(OSError) as exc:
        gs._StartProzess(os.getpid(), {sys.executable}, **kwargs)
    assert beendet == [], beendet
    if fall == "startzeit":
        assert "Startzeit am Handle" in str(exc.value), exc.value
    else:
        assert "Eltern-Nummer passt nicht" in str(exc.value), exc.value


def test_lauf_kind_finden_endet_bei_logbeleg(tmp_path):
    """Mitnahme (Opus-Hinweis 2): belegt das Log den Start, endet die Kind-Suche
    sofort statt die Kappe abzufragen (hier: genau EIN Schnappschuss)."""
    log = tmp_path / "lauf.log"
    log.write_text("belegt\n", encoding="utf-8")
    aufrufe = []

    class FakeWl:
        def _win_kind_pid(self, eltern_pid, bilder, nach_filetime):
            aufrufe.append(1)
            return None

    assert gs._lauf_kind_finden(FakeWl(), 424200, {"x"}, 111,
                                time.monotonic() + 0.5, str(log)) is None
    assert len(aufrufe) == 1, aufrufe


class _A2StartProzess:
    """Startprozess-Ersatz fuer die A2-Faelle: Handle ohne echten Prozess."""

    filetime = 111

    def close(self):
        pass


def _a2_stubs(tmp_path, monkeypatch, vorbote_pid):
    """Die EINE Prozess-Naht ersetzen: WMI-Antwort, Bilder, Vorbote, Schonfrist.
    Der Log-Pfad bleibt echt (die Nummer steht in Quittung/Log)."""
    monkeypatch.setattr(gs, "_lauf_python", lambda p: p)
    monkeypatch.setattr(gs, "_start_bilder", lambda python, lauf=None: (set(), True))
    monkeypatch.setattr(gs.subprocess, "run", lambda *a, **k: types.SimpleNamespace(
        returncode=0, stdout=f"ReturnValue=0 ProcessId={vorbote_pid}", stderr=""))
    monkeypatch.setattr(gs, "_schonfrist_warten_auf_erste_meldung", lambda *a: False)


@pytest.mark.skipif(os.name != "nt", reason="echter Windows-WMI-Start")
@pytest.mark.parametrize("vorbote_offen", [True, False])
def test_a2_log_ohne_kind_nennt_nie_die_vorboten_nummer(
        tmp_path, monkeypatch, vorbote_offen):
    """A2: Bei vorhandenem Log ohne gefundenes Kind (oder ohne offenen Vorboten)
    traegt die Rueckgabe die Nummer, die der Lauf selbst schreibt — nie die
    Vorboten-Nummer."""
    vorbote_pid, kind_pid = 424200, 555001
    log = str(tmp_path / "graph_laeufe" / "W-A2__lauf.log")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    gs._schreibe_json_atomar(gs._quittung_pfad_zu_log(log),
                             {"run_id": "lauf", "pid": kind_pid})
    with open(log, "w", encoding="utf-8") as f:
        f.write(f"[graph-starter] Lauf gestartet (PID {kind_pid}) — Meldungen "
                f"in dieser Datei.\n")
    _a2_stubs(tmp_path, monkeypatch, vorbote_pid)

    def startprozess(*a, **k):
        if not vorbote_offen and "startzeit_nach" not in k:
            raise OSError("Vorbote nicht mehr offen")
        return _A2StartProzess()

    monkeypatch.setattr(gs, "_StartProzess", startprozess)
    monkeypatch.setattr(gs, "_lauf_kind_finden", lambda *a, **k: None)
    start = gs._starte_lauf(["graph.py"], sys.executable, log)
    assert start.pid == kind_pid, start
    assert start.pid != vorbote_pid, start


@pytest.mark.skipif(os.name != "nt", reason="echter Windows-WMI-Start")
def test_a2_log_ohne_lesbare_lauf_nummer_meldet_laut(tmp_path, monkeypatch):
    """A2: Nennt weder Quittung noch Log die Lauf-Nummer, wird LAUT 'nicht sicher
    bestimmbar' gemeldet (kein stilles Weiter mit der Vorboten-Nummer)."""
    vorbote_pid = 424200
    log = str(tmp_path / "graph_laeufe" / "W-A2__ohne.log")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    gs._schreibe_json_atomar(gs._quittung_pfad_zu_log(log), {"run_id": "lauf"})
    with open(log, "w", encoding="utf-8") as f:
        f.write("[graph-starter] irgendeine Zeile ohne Startvermerk\n")
    _a2_stubs(tmp_path, monkeypatch, vorbote_pid)
    monkeypatch.setattr(gs, "_StartProzess", lambda *a, **k: _A2StartProzess())
    monkeypatch.setattr(gs, "_lauf_kind_finden", lambda *a, **k: None)
    with pytest.raises(gs.StartFehler) as exc:
        gs._starte_lauf(["graph.py"], sys.executable, log)
    assert "kein Rueckfall auf die Vorboten-Nummer" in str(exc.value), exc.value
    assert exc.value.aufraeumen is False, exc.value



# ===========================================================================
# W-GRAPH-FENSTER-1 E1: Lauf mit versteckter Konsole (python.exe +
# Win32_ProcessStartup nur ShowWindow=0; CreateFlags bewusst nicht gesetzt,
# weil WMI CREATE_NO_WINDOW mit ReturnValue 21 ablehnt).
# ===========================================================================
def _fenster_stubs(monkeypatch, gesehen, vorbote_pid=424200):
    """Start-Naht wie `_a2_stubs`, aber `subprocess.run` haelt das WMI-Skript
    und die Parameter-JSON fest, die der Starter tatsaechlich uebergibt."""
    monkeypatch.setattr(gs, "_start_bilder", lambda python, lauf=None: (set(), True))
    monkeypatch.setattr(gs, "_schonfrist_warten_auf_erste_meldung", lambda *a: False)

    echtes_run = gs.subprocess.run

    def run(befehl, *a, **k):
        if not (isinstance(befehl, list) and befehl
                and str(befehl[0]).lower() == "powershell.exe"):
            return echtes_run(befehl, *a, **k)
        ps1, param = befehl[-2], befehl[-1]
        with open(ps1, encoding="utf-8-sig") as f:
            gesehen["ps1"] = f.read()
        with open(param, encoding="utf-8") as f:
            gesehen["param"] = json.load(f)
        gesehen["befehl"] = list(befehl)
        gesehen["creationflags"] = k.get("creationflags")
        return types.SimpleNamespace(
            returncode=0, stdout=f"ReturnValue=0 ProcessId={vorbote_pid}", stderr="")

    monkeypatch.setattr(gs.subprocess, "run", run)


def test_fenster_konstante_ist_sw_hide_und_keine_create_flags():
    """Die Startmarke ist SW_HIDE (0); CreateFlags gibt es nicht (WMI lehnt
    CREATE_NO_WINDOW und auch 0 mit ReturnValue 21 ab, Messung 2026-10-28) —
    also auch kein DETACHED_PROCESS/CREATE_NEW_CONSOLE im Start-Skript."""
    assert gs._WMI_SHOW_WINDOW == 0
    assert not hasattr(gs, "_WMI_CREATE_FLAGS")
    assert "CreateFlags" not in gs._WMI_START_PS1, gs._WMI_START_PS1


@pytest.mark.skipif(os.name != "nt", reason="Windows-Start-Naht")
def test_fenster_start_naht_uebergibt_unsichtbare_konsole_ohne_pythonw(
        tmp_path, monkeypatch):
    """Beispiel 1 (Naht-Teil): Die Start-Naht uebergibt WMI ein
    `ProcessStartupInformation` nur mit ShowWindow=0 (ohne CreateFlags);
    die Lauf-Kommandozeile startet python.exe, kein pythonw. Die Werte stehen
    in der Parameter-JSON, nicht auf der Kommandozeile des Start-Skripts."""
    vorbote_pid, kind_pid = 424200, 555001
    log = str(tmp_path / "graph_laeufe" / "W-FENSTER__lauf.log")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    gs._schreibe_json_atomar(gs._quittung_pfad_zu_log(log),
                             {"run_id": "lauf", "pid": kind_pid})
    with open(log, "w", encoding="utf-8") as f:
        f.write(f"[graph-starter] Lauf gestartet (PID {kind_pid}) — Meldungen "
                f"in dieser Datei.\n")
    gesehen = {}
    _fenster_stubs(monkeypatch, gesehen, vorbote_pid)
    monkeypatch.setattr(gs, "_StartProzess", lambda *a, **k: _A2StartProzess())
    monkeypatch.setattr(gs, "_lauf_kind_finden", lambda *a, **k: None)
    python = os.path.join(os.path.dirname(sys.executable), "python.exe")
    if not os.path.isfile(python):
        pytest.skip(f"python.exe neben dem Test-Interpreter fehlt ({python})")
    start = gs._starte_lauf(["graph.py"], python, log)
    assert start.pid == kind_pid, start

    ps1 = gesehen["ps1"]
    assert "New-CimInstance -ClassName Win32_ProcessStartup -ClientOnly" in ps1, ps1
    assert "ShowWindow = [uint16]$p.show_window" in ps1, ps1
    assert "CreateFlags" not in ps1, ps1
    assert "ProcessStartupInformation = $si" in ps1, ps1
    param = gesehen["param"]
    assert param["show_window"] == 0, param
    assert "create_flags" not in param, param
    kommandozeile = param["commandline"]
    assert "pythonw" not in kommandozeile.lower(), kommandozeile
    erstes = subprocess.list2cmdline([python])
    assert kommandozeile.startswith(erstes), kommandozeile
    # Parameter nur in der JSON-Datei, nie auf der Kommandozeile des Skripts.
    assert not any("show_window" in str(t) or "ShowWindow" in str(t)
                   for t in gesehen["befehl"]), gesehen["befehl"]


@pytest.mark.skipif(os.name != "nt", reason="Windows-Start-Naht")
def test_fenster_powershell_start_traegt_create_no_window(tmp_path, monkeypatch):
    """#2039: Der powershell.exe-Aufruf der Start-Naht setzt CREATE_NO_WINDOW,
    damit auch ohne Aufrufer-Konsole kein Terminal-Fenster aufgeht."""
    kind_pid = 555002
    log = str(tmp_path / "graph_laeufe" / "W-FENSTER__lauf2.log")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    gs._schreibe_json_atomar(gs._quittung_pfad_zu_log(log),
                             {"run_id": "lauf2", "pid": kind_pid})
    with open(log, "w", encoding="utf-8") as f:
        f.write(f"[graph-starter] Lauf gestartet (PID {kind_pid}) — Meldungen "
                f"in dieser Datei.\n")
    gesehen = {}
    _fenster_stubs(monkeypatch, gesehen)
    monkeypatch.setattr(gs, "_StartProzess", lambda *a, **k: _A2StartProzess())
    monkeypatch.setattr(gs, "_lauf_kind_finden", lambda *a, **k: None)
    python = os.path.join(os.path.dirname(sys.executable), "python.exe")
    if not os.path.isfile(python):
        pytest.skip(f"python.exe neben dem Test-Interpreter fehlt ({python})")
    gs._starte_lauf(["graph.py"], python, log)
    flags = gesehen.get("creationflags")
    assert flags and flags & 0x08000000, flags


@pytest.mark.skipif(os.name != "nt", reason="python.exe/pythonw.exe-Naht nur unter Windows")
def test_fenster_ohne_python_exe_lauter_startfehler_ohne_pythonw(tmp_path):
    """Beispiel 4: Fehlt python.exe neben dem Interpreter, bricht der Starter
    laut ab (Ursache genannt) — kein stiller Rueckfall auf pythonw, selbst wenn
    pythonw.exe daneben liegt."""
    ordner = tmp_path / "py"
    ordner.mkdir()
    (ordner / "pythonw.exe").write_bytes(b"")
    with pytest.raises(gs.StartFehler) as exc:
        gs._lauf_python(str(ordner / "pythonw.exe"))
    meldung = str(exc.value)
    assert "python.exe fehlt" in meldung, meldung
    assert str(ordner / "python.exe") in meldung, meldung
    assert "kein Rueckfall auf pythonw" in meldung, meldung


@pytest.mark.skipif(os.name != "nt", reason="Windows-Start-Naht")
def test_fenster_ohne_python_exe_startet_keinen_prozess(tmp_path, monkeypatch):
    """Beispiel 4 (Start-Naht): ohne python.exe wird WMI gar nicht erst
    gerufen — kein Lauf-Prozess."""
    ordner = tmp_path / "py"
    ordner.mkdir()
    (ordner / "pythonw.exe").write_bytes(b"")
    aufrufe = []
    monkeypatch.setattr(gs.subprocess, "run",
                        lambda *a, **k: aufrufe.append(a) or None)
    log = str(tmp_path / "graph_laeufe" / "W-FENSTER__fehlt.log")
    with pytest.raises(gs.StartFehler) as exc:
        gs._starte_lauf(["graph.py"], str(ordner / "pythonw.exe"), log)
    assert "python.exe fehlt" in str(exc.value), exc.value
    assert aufrufe == [], aufrufe


def test_fenster_basis_bild_aus_venv_ist_python_exe(tmp_path):
    """Paar-Modell: das Basis-Bild aus `pyvenv.cfg` ist python.exe (nicht
    pythonw.exe); fehlt es dort, laut `StartFehler`."""
    basis = tmp_path / "basis"
    basis.mkdir()
    (basis / "python.exe").write_bytes(b"")
    venv = tmp_path / "venv"
    (venv / "Scripts").mkdir(parents=True)
    (venv / "Scripts" / "python.exe").write_bytes(b"")
    (venv / "pyvenv.cfg").write_text(f"home = {basis}\n", encoding="utf-8")
    menge, ist_paar = gs._start_bilder(str(venv / "Scripts" / "python.exe"))
    assert ist_paar is True
    assert menge == {os.path.normcase(os.path.realpath(str(venv / "Scripts" / "python.exe"))),
                     os.path.normcase(os.path.realpath(str(basis / "python.exe")))}, menge
    assert not any("pythonw" in b for b in menge), menge
    (basis / "python.exe").unlink()
    (basis / "pythonw.exe").write_bytes(b"")
    with pytest.raises(gs.StartFehler) as exc:
        gs._start_bilder(str(venv / "Scripts" / "python.exe"))
    assert "Basis-Bild" in str(exc.value), exc.value


# ===========================================================================
# W-GRAPH-STATUS-PID-1 (E1-E4): Quittung mit OS-Startzeit, enge Status-Toleranz,
# Endmarke des eigenen Laufs. Beispiele 2-5 des Bauplans.
# ===========================================================================
def _echte_startzeit():
    """OS-Startzeit der eigenen (lebenden) Test-Nummer, sonst Test ueberspringen."""
    echt = gs._pk()._pid_start_time_iso(os.getpid())
    if echt is None:
        pytest.skip("OS-Startzeit des eigenen Prozesses nicht ermittelbar")
    return echt


def _versetzt(iso, sekunden):
    return _iso(gs._zeitpunkt_iso(iso) + timedelta(seconds=sekunden))


def test_quittung_startzeit_ist_os_startzeit_des_eigenen_prozesses():
    """E1: `_eigene_startzeit` liefert die Startzeit des Betriebssystems."""
    echt = _echte_startzeit()
    assert abs((gs._zeitpunkt_iso(gs._eigene_startzeit())
                - gs._zeitpunkt_iso(echt)).total_seconds()) < 0.001


def test_rueckfall_os_startzeit_nicht_ermittelbar_ist_laut(monkeypatch, capsys):
    """E1: Ohne OS-Startzeit Python-Uhr, mit Warnzeile (nie still)."""
    monkeypatch.setattr(gs._pk(), "_pid_start_time_iso", lambda pid: None)
    vorher = datetime.now(timezone.utc)
    wert = gs._eigene_startzeit()
    nachher = datetime.now(timezone.utc)
    assert vorher <= gs._zeitpunkt_iso(wert) <= nachher
    out = capsys.readouterr().out
    assert "OS-Startzeit nicht ermittelbar" in out and "Python-Uhr" in out, out


def test_lauf_quittung_traegt_os_startzeit_und_status_zeigt_laeuft(
        tmp_path, capsys):
    """Beispiel 2 (E1+E2, echter Ablauf): Quittung des wartenden Probelaufs hat
    dieselbe Startzeit wie die Abfrage des Betriebssystems; `status` -> laeuft."""
    welle, run_id = "W-STATUS-PID-LAEUFT", "probe-os-startzeit"
    stopp = tmp_path / "stopp"
    graph = tmp_path / "wartet.py"
    graph.write_text(
        "import os, sys, time\n"
        f"stopp = {str(stopp)!r}\n"
        "t0 = time.time()\n"
        "while not os.path.exists(stopp) and time.time() - t0 < 120:\n"
        "    time.sleep(0.05)\n", encoding="utf-8")
    log_pfad = os.path.abspath(gs._lauf_dateiname(welle, run_id, "log"))
    q_pfad = gs._quittung_pfad_zu_log(log_pfad)
    db = tmp_path / "cp.sqlite"
    gs._schreibe_json_atomar(q_pfad, {
        "run_id": run_id, "welle_id": welle, "set_id": "ticket-9001", "pid": None,
        "started_at": None, "log": log_pfad, "checkpoint_db": str(db),
        "main_root": None})
    repo = os.path.dirname(os.path.dirname(os.path.abspath(gs.__file__)))
    p = subprocess.Popen([sys.executable, os.path.abspath(gs.__file__),
                          gs._LAUF_INTERN, log_pfad, str(graph)], cwd=repo,
                         stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        q = {}
        frist = time.time() + 60
        while time.time() < frist and not q.get("started_at"):
            time.sleep(0.1)
            try:
                with open(q_pfad, encoding="utf-8") as f:
                    q = json.load(f)
            except (OSError, ValueError):
                q = {}
        assert q.get("started_at") and q.get("pid"), q
        # Unter Windows startet ein venv-Starter (python.exe im venv) das echte
        # Python als Kind: die Quittung traegt dann dessen Nummer, nicht
        # `Popen.pid`. Zulaessig: Popen.pid selbst oder ein direktes Kind davon.
        assert q["pid"] == p.pid or gs._pk()._win_eltern_pid(q["pid"]) == p.pid,             (q, p.pid)
        echt = gs._pk()._pid_start_time_iso(q["pid"])
        if echt is None:
            pytest.skip("OS-Startzeit nicht ermittelbar")
        assert abs((gs._zeitpunkt_iso(q["started_at"])
                    - gs._zeitpunkt_iso(echt)).total_seconds()) <= 0.001, (q, echt)
        _status_lauf(tmp_path, welle, run_id, db)
        assert "Zustand: läuft" in capsys.readouterr().out
    finally:
        stopp.write_text("x", encoding="utf-8")
        try:
            p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


def test_graph_lastkontext_ist_set_id_der_quittung_nicht_welle_id(tmp_path):
    """GL-18 (Audit-Einwand 1, echter Pfad): `_lauf_intern` setzt die Lastsicht-
    Zuordnung des Graphen aus `set_id` der Quittung, nicht aus `welle_id`."""
    welle, run_id, set_id = "W-LAST-KONTEXT", "probe-last-kontext", "ticket-9002"
    ergebnis = tmp_path / "kontext.txt"
    graph = tmp_path / "meldet.py"
    graph.write_text(
        "import lastsicht\n"
        f"open({str(ergebnis)!r}, 'w', encoding='utf-8').write("
        "str(lastsicht._kontext['set']))\n", encoding="utf-8")
    log_pfad = os.path.abspath(gs._lauf_dateiname(welle, run_id, "log"))
    q_pfad = gs._quittung_pfad_zu_log(log_pfad)
    gs._schreibe_json_atomar(q_pfad, {
        "run_id": run_id, "welle_id": welle, "set_id": set_id, "pid": None,
        "started_at": None, "log": log_pfad,
        "checkpoint_db": str(tmp_path / "cp.sqlite"), "main_root": None})
    repo = os.path.dirname(os.path.dirname(os.path.abspath(gs.__file__)))
    env = dict(os.environ, KS_CPU_MESSUNG="aus")
    env.pop("KS_SET_ID", None)
    p = subprocess.run([sys.executable, os.path.abspath(gs.__file__),
                        gs._LAUF_INTERN, log_pfad, str(graph)], cwd=repo, env=env,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=120,
                       **start_hilfe.verborgen_kwargs())
    assert ergebnis.exists(), "Graph lief nicht bis zum Meldeskript"
    assert ergebnis.read_text(encoding="utf-8") == set_id, p.returncode


def test_alt_quittung_python_uhr_ist_nicht_sicher_nie_laeuft(tmp_path, capsys):
    """Beispiel 3 (E2): Quittung = echte Startzeit + 1,5 s (Python-Uhr alter
    Laeufe), Nummer lebt -> "nicht sicher bestimmbar", Rueckgabe 3, nie "laeuft"."""
    welle = "W-STATUS-PID-ALT"
    db = tmp_path / "cp.sqlite"
    _quittung_schreiben(welle, "alt-uhr", pid=os.getpid(),
                        started_at=_versetzt(_echte_startzeit(), 1.5),
                        checkpoint_db=str(db))
    assert _status_lauf(tmp_path, welle, "alt-uhr", db) == 3
    out = capsys.readouterr().out
    assert "nicht sicher bestimmbar" in out and "läuft" not in out, out


def _endmarken_fall(tmp_path, welle, run_id, start_versatz, ende):
    """Quittung mit lebender Nummer (= dieser Test) und Fehlerende-Faden."""
    db = tmp_path / "cp.sqlite"
    _faden_schreiben(db, welle)
    felder = {"pid": os.getpid(), "checkpoint_db": str(db),
              "started_at": _versetzt(_echte_startzeit(), start_versatz)}
    if ende is not None:
        felder["ende"] = ende
    _quittung_schreiben(welle, run_id, **felder)
    return db


def _ende(run_id, rc=1):
    return {"run_id": run_id, "exit_code": rc,
            "finished_at": _iso(datetime.now(timezone.utc))}


def test_endmarke_bei_lebendem_fremden_meldet_fehlerende(tmp_path, capsys):
    """Beispiel 4 (E4 a): eigene Endmarke + Nummer-Erbe (Startzeit +5 s)."""
    welle = "W-STATUS-PID-E4A"
    db = _endmarken_fall(tmp_path, welle, "e4a", 5.0, _ende("e4a"))
    assert _status_lauf(tmp_path, welle, "e4a", db) == 1
    out = capsys.readouterr().out
    assert "Fehlerende" in out, out
    assert "läuft" not in out and "nicht sicher" not in out, out


def test_ohne_endmarke_nie_beendet(tmp_path, capsys):
    """Beispiel 5 (E4 b): ohne Endmarke -> abweichend "nicht sicher" (3),
    passend "laeuft"; nie Fehlerende/fertig/tot."""
    welle = "W-STATUS-PID-E4B"
    db = _endmarken_fall(tmp_path, welle, "e4b", 5.0, None)
    assert _status_lauf(tmp_path, welle, "e4b", db) == 3
    out = capsys.readouterr().out
    assert "nicht sicher bestimmbar" in out, out
    for wort in ("Fehlerende", "fertig", "tot"):
        assert wort not in out, out
    db = _endmarken_fall(tmp_path, welle, "e4b2", 0.0, None)
    _status_lauf(tmp_path, welle, "e4b2", db)
    out = capsys.readouterr().out
    assert "Zustand: läuft" in out, out
    for wort in ("Fehlerende", "fertig", "tot"):
        assert wort not in out, out


@pytest.mark.parametrize("fremde_run_id", ["andere-id", "", None])
def test_fremde_endmarke_bei_lebendem_fremden_bleibt_nicht_sicher(
        tmp_path, capsys, fremde_run_id):
    """E4 (c): `ende.run_id` fremd oder leer -> keine eigene Endmarke."""
    welle = "W-STATUS-PID-E4C"
    db = _endmarken_fall(tmp_path, welle, "e4c", 5.0, _ende(fremde_run_id))
    assert _status_lauf(tmp_path, welle, "e4c", db) == 3
    out = capsys.readouterr().out
    assert "nicht sicher bestimmbar" in out and "Fehlerende" not in out, out


def test_endmarke_bei_passender_lebender_nummer_bleibt_laeuft(tmp_path, capsys):
    """E4 (d): passende Startzeit -> konservativ "laeuft", Endmarke unbeachtet."""
    welle = "W-STATUS-PID-E4D"
    db = _endmarken_fall(tmp_path, welle, "e4d", 0.0, _ende("e4d"))
    _status_lauf(tmp_path, welle, "e4d", db)
    out = capsys.readouterr().out
    assert "Zustand: läuft" in out and "Fehlerende" not in out, out


def test_starter_wache_nicht_sicher_verweigert_start_eigene_endmarke_gibt_frei(
        tmp_path, monkeypatch, capsys):
    """W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: `unsafe` (Nummer lebt, Startzeit weicht ab)
    verweigert den Start wie `status` es als "nicht sicher" meldet: kein Lauf,
    keine neue Quittung, Faden unberuehrt. Mit eigener Endmarke ist der Lauf auch
    fuer `status` beendet, dann geht der Start durch."""
    kennung, run_id = "ticket-42", "e2-unsafe"
    db = tmp_path / "faden.sqlite"
    db.write_bytes(b"faden")
    start = _versetzt(_echte_startzeit(), 5.0)
    felder = dict(pid=os.getpid(), started_at=start, set_id=kennung,
                  checkpoint_db=str(db))
    pfad = _quittung_schreiben(kennung, run_id, **felder)
    argv = _basis_args(tmp_path, checkpoint_db=db)

    rc, rec = _run(monkeypatch, argv)
    fehler = capsys.readouterr().err
    assert rc not in (0, None), fehler
    assert rec.calls == [], "nicht sicher beendet: es darf nichts starten"
    assert run_id in fehler and "status" in fehler, fehler
    assert "nicht sicher" in fehler and "Startzeit passt" not in fehler, fehler
    assert os.listdir(gs._LAUF_DIR) == [os.path.basename(pfad)], "etwas geschrieben"
    assert db.read_bytes() == b"faden", "Faden angefasst"

    _quittung_schreiben(kennung, run_id, ende=_ende(run_id), **felder)
    # Gegenstand ist die Prozess-Wache; die absichtlich unechte DB ist kein Halt.
    monkeypatch.setattr(gs._gp(), "faden_steuere_stand", lambda *a: {
        "fehler": None, "vorhanden": False, "werte": None})
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0, capsys.readouterr()
    assert rec.count("graph") == 1


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))


# (g) W-LANGFUSE-UMSTIEG-1 E6a: der Graph-Prozess reinigt die geerbte
#     Umgebung von den sechs SDK-Tracing-Schaltern (sonst sendet LangGraph bei
#     gesetztem LANGSMITH_TRACING direkt zu LangSmith, Stub-Messung E2) und
#     bekommt `KS_SPUREN_AN` ueber die Parameter-JSON. Der fruehere Modus-`otel`-
#     Zweig entfaellt.
def test_kind_umgebung_entfernt_sdk_schalter_und_uebernimmt_ks_spuren_an(
        tmp_path, monkeypatch):
    """(a) Alle sechs SDK-Schalter fehlen danach in `os.environ`, auch wenn sie
    vorher gesetzt waren; `KS_SPUREN_AN` aus der Parameter-JSON ist uebernommen."""
    log_pfad = str(tmp_path / "meldungen.log")
    for name in gs._SDK_TRACING_SCHALTER:
        monkeypatch.setenv(name, "true")
    monkeypatch.setenv("KS_SPUREN_AN", "alt")
    # Parameter-JSON wie vom Starter geschrieben (nur die Steuer-Variablen).
    gs._schreibe_json_atomar(gs._env_datei_pfad(log_pfad),
                             {"env": {"KS_SPUREN_AN": "1"}})
    with open(log_pfad, "w", encoding="utf-8") as log:
        uebernommen, _fehlt = gs._kind_umgebung_uebernehmen(log_pfad, log)
    for name in gs._SDK_TRACING_SCHALTER:
        assert name not in os.environ, name
    assert "KS_SPUREN_AN" in uebernommen
    assert os.environ["KS_SPUREN_AN"] == "1"


def test_schreibe_kind_umgebung_schreibt_keinen_langsmith_namen(
        tmp_path, monkeypatch):
    """(b) Die Parameter-JSON traegt keinen `LANGSMITH_*`-Namen mehr."""
    for name in gs._SDK_TRACING_SCHALTER:
        monkeypatch.setenv(name, "true")
    monkeypatch.setenv("KS_SPUREN_AN", "1")
    log_pfad = str(tmp_path / "meldungen.log")
    uebergabe = gs._schreibe_kind_umgebung(log_pfad)
    daten = json.load(open(gs._env_datei_pfad(log_pfad), encoding="utf-8"))
    assert "KS_SPUREN_AN" in daten["env"]
    for name in gs._SDK_TRACING_SCHALTER:
        assert name not in daten["env"], name
        assert name not in uebergabe, name


def test_entfernen_loggt_nur_namen(tmp_path, monkeypatch):
    """(c) Die Log-Zeile nennt die entfernten Namen, nie ihre Werte."""
    geheim = "lsv2-pt_GEHEIM_4711"
    monkeypatch.setenv("LANGSMITH_TRACING", geheim)
    monkeypatch.setenv("LANGSMITH_ENDPOINT", "http://127.0.0.1:19876/geheim")
    log_pfad = str(tmp_path / "meldungen.log")
    with open(log_pfad, "w", encoding="utf-8") as log:
        gs._kind_umgebung_uebernehmen(log_pfad, log)
    text = open(log_pfad, encoding="utf-8").read()
    assert "LANGSMITH_TRACING" in text
    assert "LANGSMITH_ENDPOINT" in text
    assert geheim not in text
    assert "19876" not in text                       # Endpunkt-Wert nie im Log
    assert "LANGSMITH_TRACING" not in os.environ
    assert "LANGSMITH_ENDPOINT" not in os.environ


# --------------------------------------------------------------------------- #
# W-WACKEL-QUITTUNG-1 E1: `_schreibe_json_atomar` wiederholt `os.replace`, wenn
# ein Leser die Zieldatei offen hat (Windows: PermissionError WinError 5/32).
# --------------------------------------------------------------------------- #

# Deckel auf das Warten auf ein Ereignis im Test (kein Synchronisations-Schlaf,
# nur die Grenze gegen ein nie eintretendes Ereignis).
# Wert: 30 s. Quelle: ⚠ BAUCH. Das Ereignis tritt im Normalfall nach dem ersten
# Fehlversuch ein (Pause 0,02 s), also im Millisekunden-Bereich; 30 s ist ein
# großzügiger Abstand für Last in der CI-Warteschlange, nicht gemessen.
# Folge: tritt das Ereignis nie ein, scheitert der Test laut nach 30 s statt zu hängen.
_EREIGNIS_DECKEL_S = 30.0


def _ereignis_log():
    """Log-Objekt, das ein Event setzt, sobald der erste Fehlversuch gemeldet ist."""
    import io
    import threading

    class _Log(io.StringIO):
        def __init__(self):
            super().__init__()
            self.erster_fehlversuch = threading.Event()

        def write(self, text):
            n = super().write(text)
            if "(Versuch 1," in self.getvalue():
                self.erster_fehlversuch.set()
            return n

    return _Log()


def _tmp_reste(ordner):
    return [n for n in os.listdir(ordner) if n.endswith(".tmp")]


@pytest.mark.skipif(os.name != "nt", reason="Nur Windows sperrt os.replace gegen "
                    "einen offenen Leser; POSIX deckt die Attrappe unten ab.")
def test_atomar_wiederholt_bis_echter_leser_freigibt(tmp_path):
    """Fall 1 (echt): ein Leser-Thread haelt die Quittung offen und gibt sie erst
    frei, wenn der erste Fehlversuch im Log steht; danach gelingt das Schreiben."""
    import threading
    pfad = str(tmp_path / "quittung.json")
    gs._schreibe_json_atomar(pfad, {"stand": "alt"})
    log = _ereignis_log()
    geoeffnet = threading.Event()

    def leser():
        with open(pfad, encoding="utf-8"):
            geoeffnet.set()
            log.erster_fehlversuch.wait(_EREIGNIS_DECKEL_S)

    t = threading.Thread(target=leser)
    t.start()
    try:
        assert geoeffnet.wait(_EREIGNIS_DECKEL_S)
        gs._schreibe_json_atomar(pfad, {"stand": "neu"}, log)
    finally:
        log.erster_fehlversuch.set()
        t.join(_EREIGNIS_DECKEL_S)
    assert json.load(open(pfad, encoding="utf-8")) == {"stand": "neu"}
    text = log.getvalue()
    assert "Ersetzen gescheitert (Versuch 1," in text
    assert "WinError" in text
    assert "Ersetzen gelang nach" in text
    assert _tmp_reste(str(tmp_path)) == []


def test_atomar_wiederholt_attrappe_zwei_fehlversuche(tmp_path, monkeypatch):
    """Fall 1 (alle Plattformen): Attrappe wirft zweimal PermissionError, dann
    wird echt ersetzt — drei Aufrufe, neuer Inhalt, laute Log-Zeilen."""
    pfad = str(tmp_path / "quittung.json")
    gs._schreibe_json_atomar(pfad, {"stand": "alt"})
    echt = os.replace
    aufrufe = []

    def attrappe(quelle, ziel):
        aufrufe.append(ziel)
        if len(aufrufe) <= 2:
            raise PermissionError(13, "Zugriff verweigert (Attrappe)")
        return echt(quelle, ziel)

    monkeypatch.setattr(gs.os, "replace", attrappe)
    log = _ereignis_log()
    gs._schreibe_json_atomar(pfad, {"stand": "neu"}, log)
    assert len(aufrufe) == 3
    assert json.load(open(pfad, encoding="utf-8")) == {"stand": "neu"}
    text = log.getvalue()
    assert "(Versuch 1," in text and "(Versuch 2," in text
    assert "Ersetzen gelang nach 3 Versuch(en)" in text
    assert _tmp_reste(str(tmp_path)) == []


@pytest.mark.skipif(os.name != "nt", reason="Nur Windows sperrt os.replace gegen "
                    "einen offenen Leser; POSIX deckt die Attrappe unten ab.")
def test_atomar_wiederhol_kappe_echter_leser_gibt_nie_frei(tmp_path, monkeypatch):
    """Fall 2 (echt): der Leser bleibt offen — nach der (klein gesetzten) Kappe
    kommt der PermissionError heraus, Temp-Datei weg, alter Inhalt, Kappe laut."""
    monkeypatch.setattr(gs, "_ERSETZ_KAPPE_S", 0.2)
    pfad = str(tmp_path / "quittung.json")
    gs._schreibe_json_atomar(pfad, {"stand": "alt"})
    log = _ereignis_log()
    leser = open(pfad, encoding="utf-8")
    try:
        with pytest.raises(PermissionError):
            gs._schreibe_json_atomar(pfad, {"stand": "neu"}, log)
    finally:
        leser.close()
    assert _tmp_reste(str(tmp_path)) == []
    assert json.load(open(pfad, encoding="utf-8")) == {"stand": "alt"}
    assert "Kappe 0.2 s erreicht nach" in log.getvalue()
    assert "gebe auf" in log.getvalue()


def test_atomar_wiederhol_kappe_attrappe(tmp_path, monkeypatch):
    """Fall 2 (alle Plattformen): Attrappe wirft immer PermissionError — derselbe
    Fehler kommt nach der Kappe unveraendert heraus, Temp-Datei aufgeraeumt."""
    monkeypatch.setattr(gs, "_ERSETZ_KAPPE_S", 0.2)
    pfad = str(tmp_path / "quittung.json")
    gs._schreibe_json_atomar(pfad, {"stand": "alt"})
    fehler = PermissionError(13, "Zugriff verweigert (Attrappe)")

    def attrappe(quelle, ziel):
        raise fehler

    monkeypatch.setattr(gs.os, "replace", attrappe)
    log = _ereignis_log()
    with pytest.raises(PermissionError) as info:
        gs._schreibe_json_atomar(pfad, {"stand": "neu"}, log)
    assert info.value is fehler
    assert _tmp_reste(str(tmp_path)) == []
    assert json.load(open(pfad, encoding="utf-8")) == {"stand": "alt"}
    assert "Kappe 0.2 s erreicht nach" in log.getvalue()


def test_atomar_wiederholt_andere_oserror_nicht(tmp_path, monkeypatch):
    """Fall 3: ein OSError anderer Art (z. B. voller Datentraeger) wird sofort
    und ohne Wiederholung weitergereicht — genau ein Aufruf."""
    pfad = str(tmp_path / "quittung.json")
    aufrufe = []

    def attrappe(quelle, ziel):
        aufrufe.append(ziel)
        raise OSError(28, "Kein Platz auf dem Datentraeger (Attrappe)")

    monkeypatch.setattr(gs.os, "replace", attrappe)
    log = _ereignis_log()
    with pytest.raises(OSError) as info:
        gs._schreibe_json_atomar(pfad, {"stand": "neu"}, log)
    assert not isinstance(info.value, PermissionError)
    assert info.value.errno == 28
    assert len(aufrufe) == 1
    assert log.getvalue() == ""
    assert _tmp_reste(str(tmp_path)) == []


# ---------------------------------------------------------------------------
# W-GRAPH-ABSCHLUSS-KNOTEN-1 E3: Lauf-Zeile am Ticket. Die Abnahme traegt
# test_graph_abschluss_beispiele.py (Beispiel 15); hier die Randfaelle.
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("rest,quittung,erwartet", [
    (["--welle-id", "ticket-42", "--set-id", "ticket-42"], None, "42"),
    (["--welle-id", "TEST-X"], "ticket-42", None),
    (["marker", "stopp"], "ticket-7", "7"),
    (["--welle-id"], "W-ALT", None),
    ([], None, None),
])
def test_lauf_zeile_nummer_aus_argumenten_oder_quittung(rest, quittung, erwartet):
    assert gs._ticket_nr_des_laufs(rest, quittung) == erwartet


def test_T11_laufzeile_lande_exit_3_bleibt_sonstiger_halt(monkeypatch, tmp_path):
    import ticket_sitzung as ts
    kommentare = []
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("42", "ticket-42"))
    monkeypatch.setattr(ts, "_gh", lambda *a: kommentare.append(a))
    with (tmp_path / "lauf.log").open("w", encoding="utf-8") as log:
        gs._lauf_zeile_schreiben("42", "lauf-test", 1, log, zusatz={"lande_exit": 3})
    assert kommentare[0][-1] == "Graph-Lauf lauf-test: sonstiger Halt · landen Exit 3"
    assert "gelandet" not in kommentare[0][-1]


def test_lauf_zeile_schreibt_nie_aus_einem_fremden_ordner(monkeypatch, tmp_path):
    """Ein Probe-Lauf mit `ticket-43` ausserhalb von Ordner 43 darf kein echtes
    Ticket anschreiben, auch nicht im losgeloesten Kind, das keine Attrappe kennt."""
    import ticket_sitzung

    def gh(*args):
        raise AssertionError("gh darf nicht laufen: %r" % (args,))

    monkeypatch.setattr(ticket_sitzung, "_gh", gh)
    pfad = tmp_path / "lauf.log"
    with open(pfad, "w", encoding="utf-8") as log:
        gs._lauf_zeile_schreiben("43", "lauf-1", 0, log)
    assert "keine Lauf-Zeile" in pfad.read_text(encoding="utf-8")


def test_lauf_zeile_kein_ticket_ordner_steht_im_log(monkeypatch, tmp_path):
    def kein_ordner():
        raise gs.TicketOrdnerFehler("kein Ticket-Ordner")

    monkeypatch.setattr(gs, "_ticket_identitaet", kein_ordner)
    pfad = tmp_path / "lauf.log"
    with open(pfad, "w", encoding="utf-8") as log:
        gs._lauf_zeile_schreiben("42", "lauf-1", 1, log)
    assert "keine Lauf-Zeile" in pfad.read_text(encoding="utf-8")


def test_lauf_zeile_jede_andere_panne_aendert_den_lauf_nicht(monkeypatch, tmp_path):
    def kaputt():
        raise RuntimeError("Paket passt nicht")

    monkeypatch.setattr(gs, "_ticket_identitaet", kaputt)
    pfad = tmp_path / "lauf.log"
    with open(pfad, "w", encoding="utf-8") as log:
        gs._lauf_zeile_schreiben("42", "lauf-1", 1, log)
    text = pfad.read_text(encoding="utf-8")
    assert "gh" in text and "fehlgeschlagen" in text

# W-GRAPH-ABSCHLUSS-KNOTEN-1: entfallene Graph-Tests sind per Commit-Zeile Test-entfernt abgemeldet.


# ---------------------------------------------------------------------------
# W-FREMDKOPIE-2 (E8): --workspace-root reist mit --plan-im-steuerordner.
# ---------------------------------------------------------------------------

def _fk2_argv(*extra):
    return ["--konzept-doc", "keins", "--hauptplan-doc", "h.md",
            "--plan-doc", "p.md", "--build-cli", "pi", "--build-model", "m",
            "--build-task-file", "t.md", "--prompt-file", "pr.md",
            "--build-out-dir", "/tmp/o", "--test-path", "/tmp/o/t.py", *extra]


def _fk2_kommando(*extra):
    parsed = gs.build_parser().parse_args(_fk2_argv(*extra))
    parsed.welle_id = parsed.set_id = "ticket-42"
    cmd = gs._graph_kommando(parsed)
    # E5 (#2224): die immer mitgegebene Angabe steht am Ende; hier nicht Gegenstand
    assert cmd[-1] == "--uebergabe-schreiben"
    return cmd[:-1]


def test_t4209_b1_relative_eingabe_pfade_kommen_absolut_im_graph_kommando_an():
    """T4209-B1: der geloeste Graph-Prozess hat einen anderen Arbeitsordner;
    relative --prompt-file/--build-task-file muessen absolut ankommen."""
    cmd = _fk2_kommando()
    for flag, name in (("--prompt-file", "pr.md"), ("--build-task-file", "t.md")):
        wert = cmd[cmd.index(flag) + 1]
        assert os.path.isabs(wert), (flag, wert)
        assert wert == os.path.abspath(name)


def test_t4209_b2_relative_checkpoint_db_und_plan_docs_from_kommen_absolut_an():
    """T4209-B2: --checkpoint-db und --plan-docs-from duerfen nicht roh
    durchgereicht werden (Starter und Graph lasen sonst verschiedene Dateien)."""
    argv = [a for a in _fk2_argv() if a != "--plan-doc" and a != "p.md"]
    parsed = gs.build_parser().parse_args(
        argv + ["--plan-docs-from", "liste.txt", "--checkpoint-db", "cp.sqlite"])
    parsed.welle_id = parsed.set_id = "ticket-42"
    cmd = gs._graph_kommando(parsed)
    for flag, name in (("--plan-docs-from", "liste.txt"),
                       ("--checkpoint-db", "cp.sqlite")):
        wert = cmd[cmd.index(flag) + 1]
        assert os.path.isabs(wert), (flag, wert)
        assert wert == os.path.abspath(name)


def test_t4209_b2_relative_auftragsdateien_kommen_absolut_an():
    """T4209-B2: --plan-auftrag/--beispiel-auftrag werden vom Starter relativ
    geprueft; der Graph im anderen Arbeitsordner findet sie sonst nicht."""
    parsed = gs.build_parser().parse_args(
        _fk2_argv() + ["--plan-auftrag", "pa.md", "--beispiel-auftrag", "ba.md"])
    parsed.welle_id = parsed.set_id = "ticket-42"
    cmd = gs._graph_kommando(parsed)
    for flag, name in (("--plan-auftrag", "pa.md"), ("--beispiel-auftrag", "ba.md")):
        wert = cmd[cmd.index(flag) + 1]
        assert os.path.isabs(wert), (flag, wert)
        assert wert == os.path.abspath(name)


def test_t4209_b3_jedes_pfad_flag_kommt_absolut_oder_ausdruecklich_wurzel_relativ_an():
    """T4209-B3: alle Pfad-Flags mit relativen Werten; je Flag absolut, oder
    ausdruecklich wurzel-relativ (Graph loest gegen Plan-/Repo-Wurzel auf, nicht
    gegen den cwd: graph_prototype_w_graph2.py:6509-6517, :5912, :6925-6930)."""
    absolut = {"--prompt-file": "pr.md", "--build-task-file": "t.md",
               "--build-out-dir": "ausgabe", "--test-path": "tests/t.py",
               "--plan-auftrag": "pa.md", "--beispiel-auftrag": "ba.md",
               "--checkpoint-db": "cp.sqlite", "--state-out": "st.json",
               "--workspace-root": "../werkstueck", "--plan-docs-from": "liste.txt"}
    wurzel_relativ = {"--konzept-doc": "k.md", "--hauptplan-doc": "h.md",
                      "--beispiel-test": "tests/test_x.py"}
    argv = ["--konzept-doc", "k.md", "--hauptplan-doc", "h.md",
            "--build-model", "m", "--prompt-file", "pr.md",
            "--build-task-file", "t.md", "--build-out-dir", "ausgabe",
            "--test-path", "tests/t.py", "--plan-auftrag", "pa.md",
            "--beispiel-auftrag", "ba.md", "--beispiel-test", "tests/test_x.py",
            "--beispiel-cli", "c", "--beispiel-model", "bm",
            "--checkpoint-db", "cp.sqlite", "--state-out", "st.json",
            "--workspace-root", "../werkstueck",
            "--plan-docs-from", "liste.txt"]
    parsed = gs.build_parser().parse_args(argv)
    parsed.welle_id = parsed.set_id = "ticket-42"
    cmd = gs._graph_kommando(parsed)
    for flag, name in absolut.items():
        assert flag in cmd, flag
        wert = cmd[cmd.index(flag) + 1]
        assert os.path.isabs(wert), (flag, wert)
        assert wert == os.path.abspath(name), (flag, wert)
    for flag, name in wurzel_relativ.items():
        assert cmd[cmd.index(flag) + 1] == name, flag
    # Plan-Dokumente (wiederholbar) bleiben ebenfalls wurzel-relativ.
    parsed = gs.build_parser().parse_args(_fk2_argv())
    parsed.welle_id = parsed.set_id = "ticket-42"
    cmd = gs._graph_kommando(parsed)
    assert cmd[cmd.index("--plan-docs") + 1] == "p.md"


def test_e5_starter_gibt_uebergabe_schreiben_immer_mit():
    parsed = gs.build_parser().parse_args(_fk2_argv())
    parsed.welle_id = parsed.set_id = "ticket-42"
    assert "--uebergabe-schreiben" in gs._graph_kommando(parsed)
    parsed.fortsetzen = "ticket-42"
    assert "--uebergabe-schreiben" in gs._graph_kommando(parsed)


def test_fk2_starter_ohne_schalter_kommando_ohne_werkstueck():
    cmd = _fk2_kommando()
    assert "--workspace-root" not in cmd
    assert "--plan-im-steuerordner" not in cmd


def test_fk2_starter_mit_schalter_haengt_beides_an():
    cmd = _fk2_kommando("--workspace-root", "/tmp/werk")
    ohne = _fk2_kommando()
    assert cmd[:len(ohne)] == ohne
    assert cmd[len(ohne):] == ["--workspace-root", os.path.abspath("/tmp/werk"),
                               "--plan-im-steuerordner"]


# ---------------------------------------------------------------------------
# SYS-GRAPH-PFLEGE-01 E3: Starter --von/--bis/--halt-verwerfen, Lauf-Zeile,
# Status am Teil-Ende (Beispiele 3, 5, 11; Voll-Lauf byte-gleich).
# ---------------------------------------------------------------------------

#: Voll-Lauf aus `_fk2_argv()`, mit Pi als Standard-Laeufer seit #575.
#: `--von`/`--bis`/`--halt-verwerfen` duerfen ihn nicht aendern.
_VOLL_LAUF_KOMMANDO_E3 = [
    gs._GRAPH,
    "--welle-id", "ticket-42", "--set-id", "ticket-42",
    "--build-cli", "pi", "--build-model", "m",
    # T4209-B1/B2: Datei-Eingabe-Pfade (--build-task-file, --build-out-dir,
    # --test-path, --prompt-file, --state-out, --plan-docs-from, --checkpoint-db,
    # --plan-auftrag, --beispiel-auftrag) reisen absolut (der Graph-Prozess hat
    # anderen cwd). Bewusst relativ bleiben --plan-docs und --hauptplan-doc
    # dieses Kommandos (z. B. `p.md`, `h.md`): der Graph loest sie wurzel-relativ auf.
    "--build-task-file", os.path.abspath("t.md"),
    "--build-out-dir", os.path.abspath("/tmp/o"),
    "--test-path", os.path.abspath("/tmp/o/t.py"), "--native", "claude",
    "--prompt-file", os.path.abspath("pr.md"), "--produktiv",
    "--plan-tor", "scharf", "--test-tor", "scharf", "--eskalation", "on",
    "--e2-rueckkanal", "scharf", "--e1-bau-ausgabe", "scharf",
    "--e3-laufzeit-melder", "scharf",
    "--plan-docs", "p.md",
    "--konzept-doc", "keins", "--hauptplan-doc", "h.md",
]


# 65-t1124 / 65-t1136: leer bleibt byte-gleich, Werte gehen unveraendert mit.
def test_pflege01_starter_override_schalter():
    ohne = _fk2_kommando()
    assert ohne == _VOLL_LAUF_KOMMANDO_E3
    mit = _fk2_kommando("--pruefer-override", "1=claude:mB",
                       "--pruefer-override", "0=opencode:anbieter/mA")
    i = ohne.index("--native") + 2
    assert mit == ohne[:i] + ["--pruefer-override", "1=claude:mB",
                             "--pruefer-override", "0=opencode:anbieter/mA"] + ohne[i:]


def test_e3_voll_lauf_kommandozeile_byte_gleich():
    """Ohne --von/--bis/--halt-verwerfen ist die Kommandozeile die von vor E3."""
    assert _fk2_kommando() == _VOLL_LAUF_KOMMANDO_E3


def test_e3_von_bis_und_halt_verwerfen_gehen_nur_gesetzt_durch():
    cmd = _fk2_kommando("--von", "gegencheck", "--halt-verwerfen")
    assert cmd[:len(_VOLL_LAUF_KOMMANDO_E3)] == _VOLL_LAUF_KOMMANDO_E3
    assert cmd[len(_VOLL_LAUF_KOMMANDO_E3):] == [
        "--von", "gegencheck", "--halt-verwerfen"]
    cmd = _fk2_kommando("--bis", "test")
    assert cmd[len(_VOLL_LAUF_KOMMANDO_E3):] == ["--bis", "test"]


def _ohne_schalter(argv, schalter):
    argv = list(argv)
    i = argv.index(schalter)
    del argv[i:i + 2]
    return argv


def test_e3_beispiel_3_von_bau_ohne_auftragsdatei_weist_ab(
        tmp_path, monkeypatch, capsys):
    """Beispiel 3: Abbruch vor dem Lauf, nennt Schalter und Station, keine Quittung."""
    argv = _ohne_schalter(_basis_args(tmp_path), "--build-task-file")
    quittungen = lambda: sorted(Path(gs._LAUF_DIR).glob("*.json")) if os.path.isdir(gs._LAUF_DIR) else []  # noqa: E731
    vorher = quittungen()
    rc, rec = _run(monkeypatch, argv + ["--von", "bau"])
    assert rc == 2
    assert rec.calls == []
    fehler = capsys.readouterr().err
    assert "--build-task-file" in fehler and "Station bau" in fehler, fehler
    assert quittungen() == vorher


def test_e3_beispiel_11_halt_verwerfen_und_von_gegencheck_gehen_durch(
        tmp_path, monkeypatch):
    """Beispiel 11 (Starter-Teil): `--von gegencheck --halt-verwerfen` kommt am
    Graphen an; der Teil verlangt weder Bau- noch Papier-Angaben von Treue."""
    argv = ["--plan-doc", _ARCHIV_ORDNER + "/vorhaben/BAUPLAN_SYS-GRAPH-PFLEGE-01.md",
            "--von", "gegencheck", "--bis", "gegencheck", "--halt-verwerfen",
            "--plan-modell", "claude-sonnet-5-5"]
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0, rc
    graph = rec.call_for("graph")
    assert _wert(graph, "--von") == "gegencheck"
    assert _wert(graph, "--bis") == "gegencheck"
    assert "--halt-verwerfen" in graph
    for nicht in ("--build-model", "--build-task-file", "--build-out-dir",
                  "--test-path", "--prompt-file", "--konzept-doc"):
        assert nicht not in graph, nicht


def test_e3_plan_doc_nur_wo_eine_station_es_braucht(
        tmp_path, monkeypatch, capsys):
    rc, rec = _run(monkeypatch, _ohne_schalter(_basis_args(tmp_path), "--plan-doc")
                   + ["--von", "bau", "--bis", "bau"])
    assert rc == 0, rc
    assert "--plan-docs" not in rec.call_for("graph")
    rc, rec = _run(monkeypatch, ["--von", "gegencheck", "--bis", "gegencheck"])
    assert rc == 2 and rec.calls == []
    fehler = capsys.readouterr().err
    assert "--plan-doc" in fehler and "Station gegencheck" in fehler, fehler


def test_von_bau_bis_pruefung_ohne_plan_doc_startet_nicht(
        tmp_path, monkeypatch, capsys):
    """#5342: die Station `pruefung` verlangt laut Tafel --plan-doc; der Abbruch
    kommt vor dem Start, nicht erst im Lauf nach dem Bau."""
    argv = _ohne_schalter(_basis_args(tmp_path), "--plan-doc")
    rc, rec = _run(monkeypatch, argv + ["--von", "bau", "--bis", "pruefung"])
    assert rc == 2 and rec.calls == []
    fehler = capsys.readouterr().err
    assert "--plan-doc" in fehler and "Station pruefung" in fehler, fehler


def test_fehlender_test_pfad(tmp_path, monkeypatch, capsys):
    """#5342: ein --test-path, den es nicht gibt und den der Bau-Auftrag nicht
    nennt, bricht vor dem Start ab; eine neue Testdatei, die der Bau-Auftrag
    relativ zu --build-out-dir nennt, darf der Start nicht ablehnen."""
    import model_registry
    monkeypatch.setattr(model_registry, "pruefe_modellname", lambda cli, model: (True, ""))
    bau = tmp_path / "baum"
    # (1) vertippter Pfad: existiert nicht und steht in keinem Bau-Auftrag.
    argv = _ohne_schalter(_basis_args(tmp_path), "--test-path") + [
        "--test-path", str(bau / "tests" / "test_tippfehler.py")]
    rc, rec = _run(monkeypatch, argv)
    assert rc == 2 and rec.calls == []
    fehler = capsys.readouterr().err
    # Hinweis Runde 1 #5342: der Anforderungssatz legt keinen Meldungswortlaut
    # fest; geprueft werden der genannte Pfad, Exit 2 und dass kein Lauf startet.
    assert "test_tippfehler.py" in fehler, fehler

    # (2) neue Testdatei des Bauers: der Auftrag nennt sie; ein angehaengter
    #     `::`-Knoten zaehlt nicht zum Dateipfad.
    auftrag = tmp_path / "auftrag_neu.md"
    schreibe_bau_auftrag(auftrag, "Neue Testdatei: tests/test_neu.py")
    argv = _ohne_schalter(_basis_args(tmp_path), "--build-task-file") + [
        "--build-task-file", str(auftrag)]
    argv = _ohne_schalter(argv, "--test-path") + [
        "--test-path", str(bau / "tests" / "test_neu.py") + "::test_etwas"]
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0, rc
    assert rec.call_for("graph")

    # (3) der Bau-Auftrag nennt den Pfad mit Windows-Trennzeichen: beide Seiten
    #     werden vereinheitlicht (Einwand Runde 1 #5342).
    auftrag_win = tmp_path / "auftrag_win.md"
    schreibe_bau_auftrag(auftrag_win, "Neue Testdatei: tests\\test_neu_win.py")
    argv = _ohne_schalter(_basis_args(tmp_path), "--build-task-file") + [
        "--build-task-file", str(auftrag_win)]
    argv = _ohne_schalter(argv, "--test-path") + [
        "--test-path", str(bau / "tests" / "test_neu_win.py")]
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0, rc
    assert rec.call_for("graph")


@pytest.mark.parametrize("nennung, erlaubt", [
    ("tests/test_a.py.bak", False),
    ("tests/test_a.pyx", False),
    ("alt/tests/test_a.py", False),
    ("mytests/test_a.py", False),
    ("../tests/test_a.py", False),
    ("tests/test_a.py", True),
    ("`tests/test_a.py`", True),
    ("**tests/test_a.py**", True),
    ("„tests/test_a.py“", True),
    ("|tests/test_a.py|", True),
    ("Datei:tests/test_a.py", True),
    ("D:tests/test_a.py", False),
    ("--test-path=tests/test_a.py", True),
    ("tests/test_a.py.", True),
    ("tests/test_a.py::test_x", True),
    ("./tests/test_a.py", True),
    ("(tests/test_a.py)", True),
    ("{ABS}", True),
    ("{ABS_WIN}", True),
], ids=[
    "bak", "pyx", "alt", "mytests", "punkt-punkt", "ganz", "backtick",
    "fett", "deutsche-anfuehrung", "tabelle", "datei-colon",
    "laufwerk-colon", "gleichheitszeichen", "satzende",
    "knoten", "punkt-slash", "klammer", "absolut-slash", "absolut-win",
])
def test_fehlender_test_pfad_zaehlt_nur_als_ganzer_pfad(
        tmp_path, monkeypatch, capsys, nennung, erlaubt):
    """#5342: ein fehlender --test-path gilt nur dann als im Bau-Auftrag
    genannt, wenn der ganze Pfad dort steht; eine Nennung als Teil eines
    laengeren Pfads (vorn oder hinten) laesst ihn nicht durch."""
    import model_registry
    monkeypatch.setattr(model_registry, "pruefe_modellname", lambda cli, model: (True, ""))
    bau = tmp_path / "baum"
    abs_pfad = str(bau / "tests" / "test_a.py")
    text = ("Neue Testdatei: " + nennung.replace(
        "{ABS_WIN}", abs_pfad.replace("\\", "/").replace("/", "\\")
    ).replace("{ABS}", abs_pfad.replace("\\", "/")))
    auftrag = tmp_path / "auftrag_nennung.md"
    schreibe_bau_auftrag(auftrag, text)
    argv = _ohne_schalter(_basis_args(tmp_path), "--test-path")
    argv = _ohne_schalter(argv, "--build-task-file") + [
        "--build-task-file", str(auftrag),
        "--test-path", abs_pfad]
    rc, rec = _run(monkeypatch, argv)
    if erlaubt:
        assert rc == 0, rc
        assert rec.call_for("graph")
    else:
        assert rc == 2 and not rec.calls
        assert "test_a.py" in capsys.readouterr().err
    if nennung == "tests/test_a.py":
        # Leerzeichen im Bau-Ordner: der absolute Pfad mit dem Bau-Ordner davor
        # zaehlt weiter als ganze Nennung, der vordere Pfadteil `../` nicht.
        # Nur beim Fall `ganz` geprueft, damit die alten Faelle auf dem alten
        # Stand gruen bleiben und nur die neue Grenze rot wird.
        bau_leer = tmp_path / "bau ordner"
        abs_leer = str(bau_leer / "tests" / "test_a.py").replace("\\", "/")
        assert gs._nennt_test_pfad_ganz(
            "Neue Testdatei: " + abs_leer, "tests/test_a.py", str(bau_leer)) is True
        assert gs._nennt_test_pfad_ganz(
            "Neue Testdatei: ../tests/test_a.py", "tests/test_a.py",
            str(bau_leer)) is False


def test_e3_von_hinter_bis_und_vorfeld_aus_mit_von_brechen_vor_dem_lauf_ab(
        tmp_path, monkeypatch, capsys):
    rc, rec = _run(monkeypatch, _basis_args(tmp_path) + ["--von", "test", "--bis", "bau"])
    assert rc == 2 and rec.calls == []
    assert "liegt hinter" in capsys.readouterr().err
    rc, rec = _run(monkeypatch, _basis_args(tmp_path) + [
        "--von", "bau", "--vorfeld-tor", "aus"])
    assert rc == 2 and rec.calls == []
    assert "Kurzform" in capsys.readouterr().err


def test_e3_voll_lauf_pflicht_bleibt_argparse_wie_heute(tmp_path, monkeypatch, capsys):
    argv = _ohne_schalter(_basis_args(tmp_path), "--test-path")
    with pytest.raises(SystemExit) as exc:
        _run(monkeypatch, argv)
    assert exc.value.code == 2
    assert "the following arguments are required: --test-path" in capsys.readouterr().err


_TEIL_REST = ["--welle-id", "ticket-42", "--set-id", "ticket-42",
              "--build-cli", "opencode", "--build-model", "m",
              "--build-task-file", "t.md", "--build-out-dir", "/tmp/o",
              "--test-path", "/tmp/o/t.py", "--native", "claude",
              "--prompt-file", "pr.md", "--plan-docs", "p.md"]


def _lauf_zeile_text(monkeypatch, tmp_path, rest, code):
    import ticket_sitzung
    kommentare = []
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("42", "ticket-42"))
    monkeypatch.setattr(ticket_sitzung, "_gh", lambda *a: kommentare.append(a))
    with open(tmp_path / "lauf.log", "w", encoding="utf-8") as log:
        gs._lauf_zeile_schreiben("42", "lauf-1", code, log,
                                 teil=gs._teil_des_laufs(rest))
    assert len(kommentare) == 1
    assert kommentare[0][:4] == ("issue", "comment", "42", "--body")
    return kommentare[0][4]


def test_e3_beispiel_5_lauf_zeile_nennt_teil_und_ausgelassenes(monkeypatch, tmp_path):
    text = _lauf_zeile_text(monkeypatch, tmp_path,
                            _TEIL_REST + ["--von", "bau", "--bis", "pruefung"], 0)
    assert text == (
        "Graph-Lauf lauf-1: Teil fertig · von bau bis pruefung · ausgelassen: "
        "plan (nur Bauplatz-Prüfung lief), kontra, treue, gegencheck, landung")


def test_e3_lauf_zeile_teil_bis_landung_und_andere_enden(monkeypatch, tmp_path):
    rest = _TEIL_REST + ["--von", "bau"]
    text = _lauf_zeile_text(monkeypatch, tmp_path, rest, 0)
    assert text.startswith("Graph-Lauf lauf-1: gelandet · von bau bis landung")
    rest = _TEIL_REST + ["--von", "bau", "--bis", "bau"]
    assert _lauf_zeile_text(monkeypatch, tmp_path, rest, 2).startswith(
        "Graph-Lauf lauf-1: Halt · von bau bis bau")
    assert _lauf_zeile_text(monkeypatch, tmp_path, rest, 1).startswith(
        "Graph-Lauf lauf-1: Fehlerende · von bau bis bau")
    # --vorfeld-tor aus ist Kurzform fuer --von bau
    aus = _lauf_zeile_text(monkeypatch, tmp_path,
                           _TEIL_REST + ["--vorfeld-tor", "aus"], 0)
    assert "von bau bis landung" in aus


def test_e3_lauf_zeile_voll_lauf_wortgleich(monkeypatch, tmp_path):
    for code, wort in ((0, "gelandet"), (2, "Halt"), (1, "Fehlerende")):
        assert _lauf_zeile_text(monkeypatch, tmp_path, _TEIL_REST, code) == (
            "Graph-Lauf lauf-1: " + wort)
    assert gs._teil_des_laufs(_TEIL_REST) is None


def _status_teil_stub(monkeypatch, tmp_path, welle, next_knoten, teil):
    monkeypatch.setattr(gs._gp(), "REPO_ROOT", Path(tmp_path))
    db = tmp_path / "cp.sqlite"
    _faden_schreiben(db, welle, interrupt_=True)
    alt = _iso(datetime.now(timezone.utc) - timedelta(hours=1))
    log = tmp_path / "teil.log"
    log.write_text("[TEIL] Teil fertig\n", encoding="utf-8")
    _quittung_schreiben(welle, "teil", started_at=alt, log=str(log),
                        checkpoint_db=str(db),
                        ende={"run_id": "teil", "exit_code": 0,
                              "finished_at": _iso(datetime.now(timezone.utc))})
    monkeypatch.setattr(gs._gp(), "faden_steuere_stand", lambda d, t: {
        "fehler": None, "vorhanden": True, "next": next_knoten,
        "werte": {"steuer_profil_name": "vor_bau", "teil": teil},
        "halt_art": None})
    return _status_lauf(tmp_path, welle, "teil", db)


def test_e3_status_am_teil_ende_meldet_fertig_nicht_fehlerende(
        tmp_path, capsys, monkeypatch):
    teil = {"von": "bau", "bis": "bau", "ende_vor": "test_node"}
    rc = _status_teil_stub(monkeypatch, tmp_path, "ticket-91", ["test_node"], teil)
    out = capsys.readouterr().out
    assert rc == 0, out
    assert "Zustand: fertig — Teil-Ende vor test_node (von bau bis bau)" in out, out
    assert "Fehlerende" not in out and "nicht erreicht" not in out, out


def test_e3_status_exit_0_mit_fremdem_next_bleibt_fehlerende(
        tmp_path, capsys, monkeypatch):
    teil = {"von": "bau", "bis": "bau", "ende_vor": "test_node"}
    rc = _status_teil_stub(monkeypatch, tmp_path, "ticket-92", ["knoten_x"], teil)
    out = capsys.readouterr().out
    assert rc == 1 and "Fehlerende" in out and "Teil-Ende" not in out, out


def test_e3_steuer_stand_nennt_den_teil_aus_dem_faden(capsys):
    """Ein laufender Teil: Ende aus dem Faden-Feld `teil`, kein `nur_teile`."""
    steuere = {"fehler": None, "vorhanden": True, "next": ["build_node"],
               "werte": {"steuer_profil_name": "vor_bau",
                         "teil": {"von": "bau", "bis": "test",
                                  "ende_vor": "pruefen_node"}}}
    assert gs._steuer_stand_melden(gs._gp(), steuere) is True
    out = capsys.readouterr().out
    assert "Aktives Profil: vor_bau" in out
    assert "von bau bis test, Ende vor pruefen_node (kein Halt)" in out, out


# ---------------------------------------------------------------------------
# SYS-GRAPH-PFLEGE-01 E3 (Router-Entscheid): beim Fortsetzen steht der Teil im
# Faden; der Starter liest ihn dort (Beispiel 13).
# ---------------------------------------------------------------------------

def _faden_mit_teil(monkeypatch, teil):
    monkeypatch.setattr(gs._gp(), "faden_steuere_stand", lambda d, t: {
        "fehler": None, "vorhanden": True, "next": ["build_node"],
        "werte": {"teil": teil, "build_cli": "opencode",
                  "build_model": "opencode-go/deepseek-v4.1-flash"}, "halt_art": None})


_TEIL_BAU_BAU = {"von": "bau", "bis": "bau", "laeuft": ["bau"],
                 "ausgelassen": [], "einstieg": "build_node",
                 "ende_vor": "test_node"}


def test_e3_fortsetzen_lauf_zeile_nennt_teil_aus_dem_faden(monkeypatch, tmp_path):
    _faden_mit_teil(monkeypatch, _TEIL_BAU_BAU)
    rest = _TEIL_REST + ["--fortsetzen", "go:abc"]
    text = _lauf_zeile_text(monkeypatch, tmp_path, rest, 0)
    assert text.startswith("Graph-Lauf lauf-1: Teil fertig · von bau bis bau · "
                           "ausgelassen: plan (nur Bauplatz-Prüfung lief), kontra, ")
    assert "gelandet" not in text


def test_e3_fortsetzen_ohne_teil_im_faden_lauf_zeile_wie_heute(monkeypatch, tmp_path):
    for teil in (None, {}):
        _faden_mit_teil(monkeypatch, teil)
        rest = _TEIL_REST + ["--fortsetzen", "go"]
        assert gs._teil_des_laufs(rest) is None
        assert _lauf_zeile_text(monkeypatch, tmp_path, rest, 0) == (
            "Graph-Lauf lauf-1: gelandet")


def test_e3_fortsetzen_pflicht_nach_tafel_fuer_den_teil_aus_dem_faden(
        tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("42", "ticket-42"))
    _faden_mit_teil(monkeypatch, _TEIL_BAU_BAU)
    argv = _ohne_schalter(_basis_args(tmp_path), "--prompt-file") + [
        "--fortsetzen", "go:abc"]
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0, capsys.readouterr().err
    assert _wert(rec.call_for("graph"), "--fortsetzen") == "go:abc"
    # #3473: eine fehlende Angabe kommt jetzt aus der gerade geschriebenen Quittung.
    argv = _ohne_schalter(argv, "--build-task-file")
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0
    assert _wert(rec.call_for("graph"), "--build-task-file")
    # Ohne Quittung bleibt die Mitgabe-Pflicht samt benannter Station bestehen.
    monkeypatch.setattr(gs, "_lade_quittung", lambda *a: None)
    rc, rec = _run(monkeypatch, argv)
    assert rc == 2 and rec.calls == []
    fehler = capsys.readouterr().err
    assert "--build-task-file" in fehler and "Station bau" in fehler, fehler


def test_e3_fortsetzen_ohne_teil_im_faden_gilt_voll_lauf_pflicht(
        tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("42", "ticket-42"))
    _faden_mit_teil(monkeypatch, None)
    argv = _ohne_schalter(_basis_args(tmp_path), "--prompt-file") + [
        "--fortsetzen", "go"]
    with pytest.raises(SystemExit) as exc:
        _run(monkeypatch, argv)
    assert exc.value.code == 2
    assert "required: --prompt-file" in capsys.readouterr().err


# --- W5 L8: Schonfrist am eigenen Kind (poll) und Gruppen-Kill unter POSIX ---

def test_schonfrist_posix_nutzt_poll_statt_pid_alive(tmp_path, monkeypatch):
    """Ein Zombie gilt fuer `_pid_alive` als lebend; `poll()` am eigenen Kind sagt "tot"."""
    log = tmp_path / "meldung.log"
    log.write_text("[graph-starter] Lauf gestartet (PID 1)\n", encoding="utf-8")
    wl_mod = gs._pk()
    monkeypatch.setattr(wl_mod, "_pid_alive", lambda p: True)       # Zombie-Bild
    assert gs._schonfrist_warten_auf_erste_meldung(
        str(log), 4711, types.SimpleNamespace(poll=lambda: 0)) is True
    monkeypatch.setattr(gs.time, "sleep", lambda s: None)
    zaehler = {"n": 0}
    echt = gs.time.time

    def sprung():
        zaehler["n"] += 1
        return 1e12 if zaehler["n"] > 1 else echt()
    monkeypatch.setattr(gs.time, "time", sprung)
    assert gs._schonfrist_warten_auf_erste_meldung(
        str(log), 4711, types.SimpleNamespace(poll=lambda: None)) is False


@pytest.mark.skipif(os.name == "nt", reason="bewusst: killpg/Sitzungsgruppe gibt es nur unter POSIX")
def test_beende_gruppe_beendet_auch_unterprozesse(tmp_path):
    marke = tmp_path / "enkel.pid"
    prozess = subprocess.Popen(
        ["sh", "-c", "sleep 300 & echo $! > %s; wait" % marke], start_new_session=True)
    ende = time.time() + 10
    while not (marke.exists() and marke.read_text().strip()) and time.time() < ende:
        time.sleep(0.05)
    enkel = int(marke.read_text().strip())
    gs._beende_gruppe(prozess)
    assert prozess.poll() is not None
    ende = time.time() + 10
    while time.time() < ende:
        try:
            os.kill(enkel, 0)
        except ProcessLookupError:
            return
        # Zombie des Enkels (Init sammelt ihn spaeter ein) gilt ebenfalls als beendet
        stat = Path("/proc/%d/stat" % enkel)
        try:
            if stat.read_text().rsplit(")", 1)[1].split()[0] == "Z":
                return
        except (FileNotFoundError, ProcessLookupError):
            pass  # Eintrag weg oder kein /proc: der naechste kill(0) entscheidet
        time.sleep(0.05)
    pytest.fail("Unterprozess lebt nach _beende_gruppe weiter")


# ---------------------------------------------------------------------------
# #1807 Vorflug: falsche Eingaben vor dem Graph-Start abweisen
# ---------------------------------------------------------------------------
def _vorflug_abgelehnt(monkeypatch, capsys, argv, *stichworte):
    rc, rec = _run(monkeypatch, argv)
    assert rc == 2
    assert rec.calls == []
    err = capsys.readouterr().err
    assert "Abbruch vor dem Graph-Start" in err
    for wort in stichworte:
        assert wort in err
    return err


def _modell_ok(monkeypatch):
    import model_registry
    monkeypatch.setattr(model_registry, "pruefe_modellname",
                        lambda cli, model: (True, ""))


def test_vorflug_native_unbekannt_bricht_ab(tmp_path, monkeypatch, capsys):
    _modell_ok(monkeypatch)
    argv = _basis_args(tmp_path) + ["--native", "openai"]
    _vorflug_abgelehnt(monkeypatch, capsys, argv, "--native", "openai", "claude")


def test_vorflug_native_gueltig_startet(tmp_path, monkeypatch):
    _modell_ok(monkeypatch)
    argv = _basis_args(tmp_path) + ["--native", "opencode:glm-x"]
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0
    assert rec.call_for("graph")


def test_vorflug_plan_doc_absolut_bricht_ab(tmp_path, monkeypatch, capsys):
    _modell_ok(monkeypatch)
    argv = _basis_args(tmp_path)
    argv[argv.index("--plan-doc") + 1] = str(tmp_path / "auftrag.md")
    _vorflug_abgelehnt(monkeypatch, capsys, argv, "absolut")


@pytest.mark.parametrize("papier_gesetzt", [False, True])
@pytest.mark.parametrize("plan_auftrag", [False, True])
def test_gesetzter_papier_ort_wird_genannt(
        tmp_path, monkeypatch, capsys, papier_gesetzt, plan_auftrag):
    """Faengt stille Plan-Wurzel aus Umgebung, nicht den echten WMI-Start."""
    code = tmp_path / "code"
    papier = tmp_path / "papier"
    code.mkdir()
    papier.mkdir()
    for ort in (code, papier):
        (ort / "plan.md").write_text("# Plan\n", encoding="utf-8")
    monkeypatch.setattr(gs, "REPO_ROOT", str(code))
    for name in gs._wurzeln.ENV_PAPIER_ROOT:
        monkeypatch.delenv(name, raising=False)
    if papier_gesetzt:
        monkeypatch.setenv("KS_PAPIER_ROOT", str(papier))
    flags = ["--plan-doc", "plan.md"]
    if plan_auftrag:
        flags += ["--plan-auftrag", "auftrag.md"]
    args = gs.build_parser().parse_args(flags)
    assert gs._vorflug_plan_docs(args) is None
    ausgabe = capsys.readouterr()
    assert ausgabe.out == ""
    # V7: Wurzel und Quellenname sind der Vertrag, nicht der genaue Meldungssatz.
    if papier_gesetzt:
        assert papier.as_posix() in ausgabe.err
        assert "KS_PAPIER_ROOT" in ausgabe.err
    else:
        assert ausgabe.err == ""


@pytest.mark.parametrize("kopie_inhalt", [b"# Plan\nB\n", b"\xff\xfe\n"],
                         ids=["anderer-text", "ungueltiges-utf8"])
def test_6051_ungleiche_plan_kopie_bricht_ab(tmp_path, monkeypatch, kopie_inhalt):
    """Faengt das stille Pruefen einer abweichenden Kopie, nicht den Graph-Lauf."""
    code = tmp_path / "code"
    papier = tmp_path / "papier"
    code.mkdir()
    papier.mkdir()
    monkeypatch.setattr(gs, "REPO_ROOT", str(code))
    for name in gs._wurzeln.ENV_PAPIER_ROOT:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("KS_PAPIER_ROOT", str(papier))
    args = gs.build_parser().parse_args(["--plan-doc", "plan.md"])

    (papier / "plan.md").write_bytes(b"# Plan\nA\n")
    assert gs._vorflug_plan_docs(args) is None  # nur im Papier-Ordner
    (code / "plan.md").write_bytes(b"# Plan\r\nA\r\n")
    assert gs._vorflug_plan_docs(args) is None  # nur Zeilenenden verschieden

    (code / "plan.md").write_bytes(b"# Plan\rA\r")
    assert gs._vorflug_plan_docs(args) is None  # auch CR wird normalisiert

    (code / "plan.md").write_bytes(kopie_inhalt)
    fehler = gs._vorflug_plan_docs(args)
    assert fehler and "Abbruch vor dem Graph-Start" in fehler
    assert (code / "plan.md").as_posix() in fehler.replace("\\", "/")
    assert (papier / "plan.md").as_posix() in fehler.replace("\\", "/")
    mit_auftrag = gs.build_parser().parse_args(
        ["--plan-doc", "plan.md", "--plan-auftrag", "auftrag.md"])
    assert gs._vorflug_plan_docs(mit_auftrag) is None


@pytest.mark.parametrize("link_ziel, inhalt", [
    ("papier", b"# Plan\nA\n"),
    ("dritt", b"# Plan\r\nA\r\n"),
    ("dritt", b"# Plan\nB\n"),
], ids=["papier-gleich", "dritt-gleich", "dritt-ungleich"])
def test_6051_verknuepfte_plan_datei_ist_keine_zweite_fassung(
        tmp_path, monkeypatch, link_ziel, inhalt):
    """Faengt Fehlurteile bei aufloesbaren Links, nicht unaufloesbare Links."""
    code = tmp_path / "code"
    papier = tmp_path / "papier"
    code.mkdir()
    plan_ordner = papier / "docs"
    plan_ordner.mkdir(parents=True)
    (plan_ordner / "plan.md").write_bytes(b"# Plan\nA\n")
    ziel = plan_ordner
    if link_ziel == "dritt":
        ziel = tmp_path / "dritt"
        ziel.mkdir()
        (ziel / "plan.md").write_bytes(inhalt)
    link = code / "docs"
    if os.name == "nt":
        # Muster: test_graph_stufe1_e5_freigabe; H6: Haenger wird nach 30 s rot.
        cp = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(ziel)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            stdin=subprocess.DEVNULL, timeout=30)
        assert cp.returncode == 0, cp.stdout + cp.stderr
    else:
        link.symlink_to(ziel, target_is_directory=True)
    monkeypatch.setattr(gs, "REPO_ROOT", str(code))
    for name in gs._wurzeln.ENV_PAPIER_ROOT:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("KS_PAPIER_ROOT", str(papier))
    args = gs.build_parser().parse_args(["--plan-doc", "docs/plan.md"])

    fehler = gs._vorflug_plan_docs(args)
    if inhalt.replace(b"\r\n", b"\n") == b"# Plan\nA\n":
        assert fehler is None
    else:
        assert fehler and "Abbruch vor dem Graph-Start" in fehler
        assert (code / "docs" / "plan.md").as_posix() in fehler.replace("\\", "/")
        assert (plan_ordner / "plan.md").as_posix() in fehler.replace("\\", "/")


def test_vorflug_plan_doc_fehlt_bricht_ab(tmp_path, monkeypatch, capsys):
    _modell_ok(monkeypatch)
    argv = _basis_args(tmp_path)
    argv[argv.index("--plan-doc") + 1] = "docs/gibt_es_nicht_1807.md"
    _vorflug_abgelehnt(monkeypatch, capsys, argv, "nicht gefunden")


def test_vorflug_plan_docs_from_leer_bricht_ab(tmp_path, monkeypatch, capsys):
    _modell_ok(monkeypatch)
    argv = _basis_args(tmp_path)
    i = argv.index("--plan-doc")
    del argv[i:i + 2]
    leer = tmp_path / "plans.txt"
    leer.write_text("\n  \n", encoding="utf-8")
    argv += ["--plan-docs-from", str(leer)]
    _vorflug_abgelehnt(monkeypatch, capsys, argv, "keine Plan-Doc-Zeile")


def test_vorflug_plan_docs_from_nicht_dekodierbar_bricht_ab(
        tmp_path, monkeypatch, capsys):
    _modell_ok(monkeypatch)
    argv = _basis_args(tmp_path)
    i = argv.index("--plan-doc")
    del argv[i:i + 2]
    kaputt = tmp_path / "plans_bin.txt"
    kaputt.write_bytes(b"\xff\xfe\xfd\x80\x81\n")
    argv += ["--plan-docs-from", str(kaputt)]
    _vorflug_abgelehnt(monkeypatch, capsys, argv, "nicht lesbar")


def test_vorflug_plan_auftrag_neues_ziel_wird_nicht_abgelehnt(tmp_path, monkeypatch):
    _modell_ok(monkeypatch)
    auftrag = _plan_auftrag_datei(tmp_path)
    argv = _basis_args(tmp_path, steuer_profil="vor_bau", vorfeld_tor="scharf",
                       plan_auftrag=str(auftrag))
    argv[argv.index("--plan-doc") + 1] = "docs/noch_nicht_da_1807.md"
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0
    assert rec.call_for("graph")


def test_vorflug_plan_auftrag_duplikat_bricht_ab(tmp_path, monkeypatch, capsys):
    _modell_ok(monkeypatch)
    auftrag = _plan_auftrag_datei(tmp_path)
    argv = _basis_args(tmp_path, steuer_profil="vor_bau", vorfeld_tor="scharf",
                       plan_auftrag=str(auftrag))
    argv[argv.index("--plan-doc") + 1] = "docs/neu_1807.md"
    argv += ["--plan-doc", "./docs/neu_1807.md"]
    _vorflug_abgelehnt(monkeypatch, capsys, argv, "doppelt")


def test_vorflug_pruefer_override_ohne_doppelpunkt_bricht_ab(
        tmp_path, monkeypatch, capsys):
    _modell_ok(monkeypatch)
    argv = _basis_args(tmp_path) + ["--pruefer-override", "1=opencode"]
    _vorflug_abgelehnt(monkeypatch, capsys, argv, "--pruefer-override")


def test_vorflug_pruefer_override_ohne_freigabe_bricht_ab(
        tmp_path, monkeypatch, capsys):
    import gegencheck
    _modell_ok(monkeypatch)
    monkeypatch.setattr(gegencheck, "_pruefkarte", lambda: {})
    argv = _basis_args(tmp_path) + ["--pruefer-override", "1=claude:sonnet"]
    _vorflug_abgelehnt(monkeypatch, capsys, argv, "Slot 1", "claude/sonnet",
                       "keine Freigabe")


def test_vorflug_pruefer_override_paar_derselben_familie_bricht_ab(
        tmp_path, monkeypatch):
    """E9 Runde 2: zwei einzeln gueltige Pruefer derselben Familie enden im Vorflug."""
    _modell_ok(monkeypatch)
    args = gs.build_parser().parse_args(
        _basis_args(tmp_path) + ["--pruefer-override",
                                 "0=pi:openai/gpt-6.1-sol",
                                 "--pruefer-override",
                                 "1=pi:openai/gpt-6.1-terra"])
    fehler = gs._vorflug_pruefer_override(args, None)
    assert fehler and "Familie" in fehler and "'openai'" in fehler


def test_vorflug_pruefer_override_paar_verschiedener_familien_ok(
        tmp_path, monkeypatch):
    _modell_ok(monkeypatch)
    args = gs.build_parser().parse_args(
        _basis_args(tmp_path) + ["--pruefer-override",
                                 "0=pi:openai/gpt-6.1-sol",
                                 "--pruefer-override",
                                 "1=opencode:commandcode/z-ai/glm-5.3-flash"])
    assert gs._vorflug_pruefer_override(args, None) is None


@pytest.mark.parametrize("station", ["kontra", "treue"])
def test_vorflug_pruefer_override_kontra_treue_teil_prueft_karte(
        tmp_path, monkeypatch, station):
    """Ein Teil nur mit Kontra bzw. Treue prueft die Karte (unlesbar -> Fehler)."""
    import gegencheck
    _modell_ok(monkeypatch)

    def karte_kaputt():
        raise OSError("Karte weg")
    monkeypatch.setattr(gegencheck, "_pruefkarte", karte_kaputt)
    args = gs.build_parser().parse_args(
        _basis_args(tmp_path) + ["--pruefer-override", "1=claude:sonnet"])
    fehler = gs._vorflug_pruefer_override(args, {"laeuft": (station,)})
    assert fehler and "nicht lesbar" in fehler


def test_vorflug_pruefer_override_rueckfallmeldung_wird_ausgegeben(
        tmp_path, monkeypatch, capsys):
    import model_registry
    import gegencheck
    monkeypatch.setattr(model_registry, "pruefe_modellname",
                        lambda cli, model: (True, "RUECKFALL-ZUGANGSLISTE"))
    monkeypatch.setattr(gegencheck, "_pruefkarte", lambda: {
        ("claude", "sonnet"): {"freigabe": ("pruefung",)}})
    argv = _basis_args(tmp_path) + ["--pruefer-override", "1=claude:sonnet"]
    _run(monkeypatch, argv)
    assert "RUECKFALL-ZUGANGSLISTE" in capsys.readouterr().err


def test_graph_parser_nimmt_build_cli_pi_an():
    import graph_prototype_w_graph2 as gp
    args = gp._build_arg_parser().parse_args(
        ["--welle-id", "TEST-1", "--set-id", "s", "--build-cli", "pi"])
    assert args.build_cli == "pi"


# ---------------------------------------------------------------------------
# #1863 Vorflug: der Bau-Auftrag nennt kein gebundenes Plan-Papier
# ---------------------------------------------------------------------------
# SYS-GRAPH-PFLEGE-01, Pruefung Runde 2: das am Happy-Path gebundene Papier
# nennt keinen Listen-Pfad (voller Text); der Vorflug (f) weist Papiere mit
# Regel-Pfad-Nennungen ab.
_PLAN_1863 = _REL_VORHABEN + "/bau-system/2022-sys-schlank-01-e4-rest/BAUPLAN_SYS-GRAPH-PLANPHASE-01_W-FENSTER.md"


def _auftrag_mit(tmp_path, text):
    return schreibe_bau_auftrag(tmp_path / "auftrag.md", text)


# W-KSBAU-2 (#3544): Test-IDs ortsneutral, die alten IDs mit festem Werkstatt-Pfad sind per `Test-entfernt:` abgemeldet; die Faelle bleiben.
@pytest.mark.parametrize("schreibweise", [
    pytest.param(_PLAN_1863, id=_REL_VORHABEN + "/bau-system/2022-sys-schlank-01-e4-rest/BAUPLAN_SYS-GRAPH-PLANPHASE-01.md"),
    pytest.param("./" + _PLAN_1863.lower(), id="./" + _REL_VORHABEN + "/bauplaene/bauplan_sys-graph-planphase-01.md"),
    pytest.param(_PLAN_1863.replace("/", "\\"), id="docs\\vorhaben\\bauplaene\\BAUPLAN_SYS-GRAPH-PLANPHASE-01.md"),
    pytest.param(PROBE_HAUPT + "/" + _PLAN_1863, id="absolut-im-hauptordner"),
    pytest.param("BAUPLAN_SYS-GRAPH-PLANPHASE-01_W-FENSTER.md",
                 id="BAUPLAN_SYS-GRAPH-PLANPHASE-01.md"),
])
def test_vorflug_bau_auftrag_nennt_gebundenes_plan_papier_bricht_ab(
        tmp_path, monkeypatch, capsys, schreibweise):
    _modell_ok(monkeypatch)
    argv = _basis_args(tmp_path)
    _auftrag_mit(tmp_path, "Lies " + schreibweise + " und baue.")
    err = _vorflug_abgelehnt(monkeypatch, capsys, argv, "--build-task-file",
                             "--plan-doc", "auftrag.md", _PLAN_1863,
                             "nicht aendern", "Bau-Freigabe (v)",
                             "Block", "nach Commit und Test durch einen Helfer")
    assert "ohne --plan-doc" not in err


def test_vorflug_bau_auftrag_ohne_plan_papier_startet(tmp_path, monkeypatch):
    _modell_ok(monkeypatch)
    argv = _basis_args(tmp_path)
    _auftrag_mit(tmp_path, "Baue etwas. Siehe X_BAUPLAN_SYS-GRAPH-PLANPHASE-01.md.alt")
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0
    assert rec.call_for("graph")


def test_vorflug_bau_auftrag_station_bau_nicht_im_teil_startet(tmp_path, monkeypatch):
    _modell_ok(monkeypatch)
    args = gs.build_parser().parse_args(_basis_args(tmp_path))
    _auftrag_mit(tmp_path, "Lies " + _PLAN_1863 + ".")
    assert gs._vorflug_bau_auftrag_plan(args, {"laeuft": ("test",)}) is None
    assert gs._vorflug_bau_auftrag_plan(args, None) is not None
    assert gs._vorflug_bau_auftrag_plan(args, {"laeuft": ("bau", "test")}) is not None


def test_vorflug_bau_auftrag_nicht_lesbar_bricht_ab(tmp_path, monkeypatch, capsys):
    _modell_ok(monkeypatch)
    argv = _basis_args(tmp_path)
    (tmp_path / "auftrag.md").write_bytes(b"\xff\xfe\xfd\x80\x81\n")
    _vorflug_abgelehnt(monkeypatch, capsys, argv, "--build-task-file", "nicht lesbar")


def test_vorflug_bau_auftrag_plan_docs_from_treffer_auf_zweiter_zeile(
        tmp_path, monkeypatch, capsys):
    _modell_ok(monkeypatch)
    argv = _basis_args(tmp_path)
    i = argv.index("--plan-doc")
    del argv[i:i + 2]
    liste = tmp_path / "plans.txt"
    (Path(gs.REPO_ROOT) / "AGENTS.md").write_text(_PLAN_PROBE_TEXT, encoding="utf-8")
    liste.write_text(_PLAN_1863 + "\nAGENTS.md\n", encoding="utf-8")
    argv += ["--plan-docs-from", str(liste)]
    _auftrag_mit(tmp_path, "Ergaenze AGENTS.md um nichts.")
    _vorflug_abgelehnt(monkeypatch, capsys, argv, "AGENTS.md", "--plan-doc")


def test_vorflug_plan_doc_hilfetext_nennt_bau_auftrag_verbot():
    hilfe = " ".join(gs.build_parser().format_help().split())
    assert "darf ein gebundenes Plan-Papier als Schreib-Ziel nicht fuehren" in hilfe


@pytest.mark.parametrize("station", [None, "kontra", "treue", "gegencheck"])
def test_e8_beispiel_5_fehlendes_plan_modell_stoppt_vor_lauf(tmp_path, monkeypatch, capsys, station):
    argv = _basis_args(tmp_path)
    i = argv.index("--plan-modell")
    del argv[i:i + 2]
    if station:
        argv += ["--von", station, "--bis", station]
    rc, rec = _run(monkeypatch, argv)
    assert rc == 2 and rec.calls == []
    assert "ohne --plan-auftrag braucht --plan-modell" in capsys.readouterr().err


def test_e8_beispiel_6_keins_ohne_grund_stoppt_vor_lauf(tmp_path, monkeypatch, capsys):
    argv = _basis_args(tmp_path)
    argv[argv.index("--plan-modell") + 1] = "keins"
    rc, rec = _run(monkeypatch, argv)
    assert rc == 2 and rec.calls == []
    assert "--plan-modell keins braucht --plan-modell-grund" in capsys.readouterr().err


def test_e8_beispiel_6_grund_ohne_keins_wird_abgewiesen(tmp_path, monkeypatch, capsys):
    argv = _basis_args(tmp_path) + ["--plan-modell-grund", "kein stiller Rest"]
    rc, rec = _run(monkeypatch, argv)
    assert rc == 2 and rec.calls == []
    assert "nur mit --plan-modell keins" in capsys.readouterr().err


def test_e8_plan_auftrag_und_modell_nur_bei_gleichheit(tmp_path, monkeypatch, capsys):
    auftrag = _plan_auftrag_datei(tmp_path)
    argv = _basis_args(tmp_path, plan_auftrag=str(auftrag))
    rc, rec = _run(monkeypatch, argv + ["--plan-modell", "claude-sonnet-5-5"])
    assert rc == 2 and rec.calls == []
    assert "widerspricht dem Schreib-Modell" in capsys.readouterr().err
    rc, rec = _run(monkeypatch, argv + ["--plan-modell", _wert(argv, "--build-model")])
    assert rc == 0 and rec.count("graph") == 1


def test_e8_beispiel_4_starter_ohne_neue_angaben_bytegleich(tmp_path):
    args = gs.build_parser().parse_args(_basis_args(tmp_path))
    args.welle_id = args.set_id = "ticket-42"
    mit = gs._graph_kommando(args)
    args.plan_modell = None
    ohne = gs._graph_kommando(args)
    i = mit.index("--plan-modell")
    assert ohne == mit[:i] + mit[i + 2:]
    assert "--plan-modell" not in ohne and "--plan-modell-grund" not in ohne


def test_e8_neulauf_ohne_plan_auftrag_behaelt_autor():
    original = _fortsetz_test_args()
    neu = _befehl_args(gs._neulauf_befehl(gs._fortsetz_angaben(original)))
    assert neu.plan_auftrag is None
    assert neu.plan_modell == original.build_model
    assert gs._tafel().plan_modell_fehler(vars(neu), pruefung_laeuft=True) is None


# #3473: isolierte Zerlegung und Vorrangregeln, dazu der echte Quittungsweg.
def _3473_angaben(monkeypatch, gespeichert, argv, explizit=None):
    args = gs.build_parser().parse_args(argv)
    args.welle_id = args.set_id = "ticket-42"
    if explizit is not None:
        args.ausdruecklich = set(explizit)
    monkeypatch.setattr(gs, "_lade_quittung", lambda *a: {
        "run_id": "quelle", "start_angaben": gespeichert})
    return args


@pytest.mark.parametrize("feld", [None, "kein Array", ["--plan-doc"],
                                  ["--hans-go", "ja"], ["--plan-doc", 3]])
def test_3473_unlesbare_angaben_bleiben_laut_ohne_uebernahme(monkeypatch, capsys, feld):
    args = _3473_angaben(monkeypatch, feld, ["--von", "bau"], [])
    vorher = vars(args).copy()
    assert gs._angaben_aus_quittung(args) is None
    assert vars(args) == vorher
    assert "nichts uebernommen" in capsys.readouterr().out


def test_3473_wiederholbare_angaben_werden_als_listen_uebernommen(monkeypatch, capsys):
    flags = ("--plan-doc", "--test-path", "--beispiel-test", "--pruefer-override")
    gespeichert = [wort for flag in flags for wert in ("a", "b") for wort in (flag, wert)]
    args = _3473_angaben(monkeypatch, gespeichert, ["--von", "bau"], [])
    assert gs._angaben_aus_quittung(args) is None
    for flag in flags:
        assert getattr(args, flag[2:].replace("-", "_")) == ["a", "b"]
    assert len(capsys.readouterr().out.splitlines()) == 1


@pytest.mark.parametrize("argv,fehlend", [
    (["--build-cli", "opencode"], "--build-model"),
    (["--build-out-dir", "neu"], "--test-path"),
    (["--test-path", "neu/test.py"], "--build-out-dir")])
def test_3473_pflichtpaare_werden_nicht_halb_uebernommen(monkeypatch, argv, fehlend):
    gespeichert = ["--build-cli", "codex", "--build-model", "alt",
                   "--build-out-dir", "alt", "--test-path", "alt/test.py"]
    station = "bau" if "--build-cli" in argv else "test"
    args = _3473_angaben(monkeypatch, gespeichert, ["--von", station] + argv, argv[::2])
    fehler = gs._angaben_aus_quittung(args)
    assert fehler.startswith("Paar unvollständig: %s fehlt" % fehlend)
    if fehlend == "--build-model":
        assert "beide angeben oder beide weglassen" in fehler


@pytest.mark.parametrize("station,auftrag,modell", [
    ("plan", "plan.md", None), ("plan", None, None), ("kontra", None, "autor"),
    ("gegencheck", None, "autor"), ("bau", None, None)])
def test_3473_plan_angaben_folgen_den_stationen(monkeypatch, capsys, station, auftrag, modell):
    args = _3473_angaben(monkeypatch,
                        (["--plan-auftrag", "plan.md"] if auftrag or modell else [])
                        + ["--build-cli", "codex", "--build-model", "autor"],
                        ["--von", station, "--bis", station]
                        + (["--build-cli", "opencode"] if station == "plan" and not auftrag else []),
                        ["--build-cli"] if station == "plan" and not auftrag else [])
    assert gs._angaben_aus_quittung(args) is None
    assert args.plan_auftrag == auftrag and args.plan_modell == modell
    if modell:
        assert "abgeleitet aus --build-model" in capsys.readouterr().out


def test_3473_checkpoint_kommt_vor_dem_fortsetz_teil(monkeypatch):
    args = _3473_angaben(monkeypatch,
                        ["--checkpoint-db", "vorlauf.sqlite", "--plan-modell", "autor"],
                        ["--fortsetzen", "go"], [])
    gesehen = []
    def teil(db, kennung):
        gesehen.append((db, kennung))
        return {"laeuft": ["gegencheck"]}
    monkeypatch.setattr(gs, "_teil_aus_faden", teil)
    assert gs._angaben_aus_quittung(args) is None
    assert gesehen == [("vorlauf.sqlite", "ticket-42")]
    assert args.plan_modell == "autor"


def test_3473_direktaufruf_und_vollstart_erfinden_keine_angaben(monkeypatch):
    args = _3473_angaben(monkeypatch, ["--build-cli", "codex", "--build-model", "alt"],
                        ["--von", "test"])
    # 4d: ohne Parser-Vorgabe kann der Direktaufruf das ganze Paar erben.
    assert gs._angaben_aus_quittung(args) is None
    assert args.build_cli == "codex" and args.build_model == "alt"
    args = gs.build_parser().parse_args([])
    assert gs._angaben_aus_quittung(args) is None
    assert args.build_cli is None and args.build_model is None


@pytest.mark.parametrize("schalter", ["--build-cli=opencode", "--build-cl=opencode"])
def test_3473_main_erkennt_ausdrueckliche_vorgabe_und_abkuerzung(monkeypatch, schalter):
    gesehen = []
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("42", "ticket-42"))
    monkeypatch.setattr(gs, "starte", lambda args: gesehen.append(args) or 0)
    assert gs.main(["--von", "test", schalter]) == 0
    assert "--build-cli" in gesehen[0].ausdruecklich
    assert "--native" not in gesehen[0].ausdruecklich


@pytest.mark.parametrize("startart", ["frisch", "teil", "pruefung", "fortsetzen", "fortsetzen_wechsel",
                                        "fortsetzen_wechsel_audit_go", "fortsetzen_umbenannt",
                                        "fortsetzen_wechsel_umbenannt", "fortsetzen_wechsel_unfrei",
                                        "fortsetzen_wechsel_lesend", "fortsetzen_neuwahl_unfrei",
                                        "fortsetzen_neuwahl_lesend", "fortsetzen_neuwahl_name",
                                        "fortsetzen_leerer_wechsel_unfrei"])
@pytest.mark.parametrize("quittung_art", ["voll", "halb_cli", "halb_modell", "leer"])
@pytest.mark.parametrize("angabe", ["keine", "paar", "halb_cli", "halb_modell"])
def test_3473_konsument_start_fortsetzen_neustart_mit_echten_quittungen(
        tmp_path, monkeypatch, capsys, startart, quittung_art, angabe):
    import build
    basis = _basis_args(tmp_path)
    paar = [_wert(basis, "--build-cli"), _wert(basis, "--build-model")]
    gespeichert = (["--build-cli", paar[0], "--build-model", paar[1]]
                   if quittung_art == "voll" else
                   ["--build-cli", paar[0]] if quittung_art == "halb_cli" else
                   ["--build-model", paar[1]] if quittung_art == "halb_modell" else [])
    lade_echt = gs._lade_quittung
    # Alte Quittung: der fruehere Schalter muss lesbar bleiben, nicht aufrufbar.
    gespeichert += ["--wahl-grund", "Altgrund"]
    monkeypatch.setattr(gs, "_lade_quittung", lambda *a: {
        "run_id": "quelle", "start_angaben": gespeichert})
    faden = {"build_cli": paar[0], "build_model": paar[1], "wahl_grund": "Fadengrund"}
    if startart.startswith("fortsetzen_wechsel"):
        # Start A behaelt seinen Grund; B hat ein eigenes Herkunfts-Trio.
        faden.update(bau_cli_override="claude", bau_modell_override="claude-sonnet-5-5",
                     bau_grund_override="Wechselgrund", plandoc_schreibmodell=paar[1])
        if startart == "fortsetzen_wechsel_audit_go":
            monkeypatch.setattr(gs._gp(), "_check_test_gate", lambda state: (True, ""))
            faden.update(eskalation_aktiv=True, pruefen_report={"exit_code": 0},
                         letzte_quelle="pruefung", welle_id="TEST-5537")
            faden.update(gs._gp().eskalation_node(faden))
    import model_registry
    if startart.startswith("fortsetzen_neuwahl") or startart == "fortsetzen_leerer_wechsel_unfrei":
        faden.update(bau_cli_override="claude", bau_modell_override="altes-modell",
                     bau_grund_override="Altgrund", bau_wechsel_ausschluss=(
                         {} if "leerer" in startart else dict(art="modell", cli="claude", model="altes-modell")))
        if startart.endswith("lesend"):
            faden["bau_cli_override"] = "nur-lesen"
        if startart.endswith("name"):
            echt_pruefen = model_registry.pruefe_modellname
            monkeypatch.setattr(model_registry, "pruefe_modellname", lambda cli, modell:
                                (False, "altes Modell unbekannt") if modell == "altes-modell"
                                else echt_pruefen(cli, modell))
    if startart == "fortsetzen_wechsel_lesend":
        faden["bau_cli_override"] = "nur-lesen"
    if startart in {"fortsetzen_umbenannt", "fortsetzen_wechsel_umbenannt"}:
        alt = (faden["bau_modell_override"] if "wechsel" in startart else faden["build_model"])
        neu_name = "heutiger-bauer"
        echt_startname = model_registry.startname
        monkeypatch.setattr(model_registry, "startname", lambda m, *a, **kw:
                            neu_name if m == alt else echt_startname(m, *a, **kw))
    if startart in {"fortsetzen_wechsel", "fortsetzen_wechsel_umbenannt", "fortsetzen_umbenannt",
                    "fortsetzen_wechsel_unfrei", "fortsetzen_neuwahl_unfrei",
                    "fortsetzen_leerer_wechsel_unfrei"}:
        wirksam = gs._gp().wirksames_bau_paar(faden)
        erwartet_name = model_registry.startname(wirksam[1])
        echte_karte = gs._modellkarte()
        class Karte:
            def bau_freigegeben(self, cli, model):
                return (cli, model) == (wirksam[0], erwartet_name) and not startart.endswith("unfrei")
            def __getattr__(self, name):
                return getattr(echte_karte, name)
        monkeypatch.setattr(gs, "_modellkarte", lambda: Karte())
    monkeypatch.setattr(gs._gp(), "faden_steuere_stand", lambda *a: {
        "fehler": None, "vorhanden": True, "werte": faden,
        "wartender_halt_grund": None})
    argv = _ohne_schalter(_ohne_schalter(basis, "--build-cli"), "--build-model")
    if startart == "teil":
        argv += ["--von", "bau", "--bis", "bau"]
    elif startart == "pruefung":
        argv += ["--von", "pruefung", "--bis", "pruefung"]
    elif startart.startswith("fortsetzen"):
        argv += ["--fortsetzen", "go"]
    if angabe in {"paar", "halb_cli"}:
        argv += ["--build-cli", "claude" if (
            startart.startswith("fortsetzen") and angabe == "paar") else paar[0]]
    if angabe in {"paar", "halb_modell"}:
        argv += ["--build-model", "claude-sonnet-5-5" if (
            startart.startswith("fortsetzen") and angabe == "paar") else paar[1]]
    if startart == "fortsetzen_wechsel":
        argv = _ohne_schalter(argv, "--plan-modell")
        auftrag = tmp_path / "plan_auftrag.md"
        auftrag.write_text("Schreibe den Plan", encoding="utf-8")
        beispiele = tmp_path / "beispiele.md"
        beispiele.write_text("Schreibe Tests", encoding="utf-8")
        argv += ["--plan-auftrag", str(auftrag), "--beispiel-auftrag", str(beispiele),
                 "--beispiel-test", "tests/test_probe.py", "--beispiel-cli", "claude",
                 "--beispiel-model", "claude-sonnet-5-5"]
        if angabe == "paar":
            argv += ["--plan-modell", paar[1]]
    zuege = []
    def waehle(*, wahl_info):
        zuege.append(True)
        wahl_info["wahl_grund"] = "Neugrund"
        return tuple(paar)
    monkeypatch.setattr(build, "_waehle_bau_modell", waehle)
    geschrieben = []
    original_write = gs._schreibe_json_atomar
    def schreibe(pfad, wert):
        geschrieben.append(wert)
        original_write(pfad, wert)
    monkeypatch.setattr(gs, "_schreibe_json_atomar", schreibe)
    rc, rec = _run(monkeypatch, argv)
    abweisung = startart in {"fortsetzen_wechsel_unfrei", "fortsetzen_wechsel_lesend",
                            "fortsetzen_leerer_wechsel_unfrei"} or (angabe.startswith("halb_") if startart != "pruefung" else
                 angabe == "halb_cli" or (angabe == "keine"
                     and quittung_art not in {"voll", "halb_modell"}))
    assert rc == (2 if abweisung else 0)
    if abweisung:
        assert not zuege and not rec.calls and not geschrieben
        return
    zieht = (startart in {"frisch", "teil"} and angabe == "keine"
             and (startart == "frisch" or quittung_art != "voll"))
    assert len(zuege) == int(zieht)
    cmd = rec.call_for("graph")
    cli_fehlt = (startart == "pruefung" and (
        (angabe == "keine" and quittung_art == "halb_modell")
        or (angabe == "halb_modell" and quittung_art != "voll")))
    if cli_fehlt:
        assert "--build-cli" not in cmd
    else:
        assert _wert(cmd, "--build-cli") == paar[0]
    assert _wert(cmd, "--build-model") == paar[1]
    grund = ("Fadengrund" if startart.startswith("fortsetzen") else "Neugrund" if zieht else
             "Altgrund" if startart != "frisch" and angabe == "keine"
             and quittung_art == "voll" else None)
    if grund is None:
        assert "--wahl-grund" not in cmd
    else:
        assert _wert(cmd, "--wahl-grund") == grund
    assert geschrieben[-1]["wahl_grund"] == grund
    assert "--wahl-grund" not in geschrieben[-1]["start_angaben"]
    ausgabe = capsys.readouterr().out
    if startart == "pruefung":
        assert "einmalige Bau-Wahl" not in ausgabe
    if startart.startswith("fortsetzen_neuwahl"):
        assert "Graph waehlt neu" in ausgabe
        assert "baut weiter mit" not in ausgabe
    if startart == "fortsetzen_wechsel_audit_go":
        assert f"{paar[0]}/{paar[1]}: Fadengrund" in ausgabe
        assert "Wechselgrund" not in ausgabe
    if startart == "fortsetzen_wechsel":
        assert (f"baut weiter mit claude/claude-sonnet-5-5, gestartet mit {paar[0]}/{paar[1]}"
                in ausgabe)
        assert "Wechselgrund" in ausgabe
        angaben = geschrieben[-1]["start_angaben"]
        assert _wert(angaben, "--build-model") == paar[1]
        assert gs._plan_modell_aus_angaben(angaben) == paar[1]
        # Neuer Start prueft wieder A; die Wechsel-Pruefkarte galt dem Fortsetzen.
        monkeypatch.setattr(gs, "_modellkarte", lambda: echte_karte)
        # Dieselbe echte Quittung erbt A mit As eigenem Grund.
        monkeypatch.setattr(gs, "_lade_quittung", lade_echt)
        fortsetz_quittung = lade_echt("ticket-42", "ticket-42", None)
        rc, neu = _run(monkeypatch, ["--von", "bau", "--bis", "bau"])
        assert rc == 0 and not zuege
        assert _wert(neu.call_for("graph"), "--build-model") == paar[1]
        assert _wert(neu.call_for("graph"), "--wahl-grund") == "Fadengrund"
        # Gegencheck startet unabhaengig aus der Fortsetz-Quittung, nicht
        # aus dem inzwischen geschriebenen reinen Bau-Teil ohne Plan-Auftrag.
        monkeypatch.setattr(gs, "_lade_quittung", lambda *a: fortsetz_quittung)
        rc, pruefung = _run(monkeypatch, ["--von", "gegencheck", "--bis", "gegencheck"])
        assert rc == 0 and not zuege
        assert _wert(pruefung.call_for("graph"), "--plan-modell") == paar[1]
    if (startart, quittung_art, angabe) == ("frisch", "voll", "paar"):
        monkeypatch.setattr(gs, "_lade_quittung", lade_echt)
        monkeypatch.setattr(gs, "_LAUF_DIR", str(tmp_path / "rundlauf"))
        _3473_konsument_rundlauf(tmp_path, monkeypatch)


def _3473_konsument_rundlauf(tmp_path, monkeypatch):
    import build
    monkeypatch.setattr(build, "_waehle_bau_modell",
                        lambda **kw: pytest.fail("Gespeichertes Paar darf nicht neu ziehen"))
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("42", "ticket-42"))
    monkeypatch.setattr(gs, "_teil_aus_faden", lambda *a: None)
    basis = _basis_args(tmp_path)
    monkeypatch.setattr(gs._gp(), "faden_steuere_stand", lambda *a: {
        "fehler": None, "vorhanden": True, "werte": {
            "build_cli": _wert(basis, "--build-cli"),
            "build_model": _wert(basis, "--build-model")}})
    rc, erster = _run(monkeypatch, basis)
    assert rc == 0
    rc, zweiter = _run(monkeypatch, ["--fortsetzen", "go"])
    assert rc == 0
    fortgesetzt = list(zweiter.call_for("graph"))
    i = fortgesetzt.index("--fortsetzen")
    assert fortgesetzt[i:i + 2] == ["--fortsetzen", "go"]
    del fortgesetzt[i:i + 2]
    assert fortgesetzt == erster.call_for("graph")
    quittung = gs._lade_quittung("ticket-42", "ticket-42", None)
    assert "--build-task-file" in quittung["start_angaben"]
    assert "--plan-modell" in quittung["start_angaben"]
    assert quittung["wahl_grund"] is None
    assert "--wahl-grund" not in quittung["start_angaben"]
    rc, dritter = _run(monkeypatch, ["--von", "bau"])
    assert rc == 0
    cmd = dritter.call_for("graph")
    assert _wert(cmd, "--von") == "bau" and "--fortsetzen" not in cmd
    assert _wert(cmd, "--build-task-file") == _wert(erster.call_for("graph"), "--build-task-file")
    assert "--plan-modell" not in cmd


def test_bauer_vorflug_rechnerlast_zeit_nur_bei_station_bau(tmp_path, monkeypatch):
    _modell_ok(monkeypatch)
    args = gs.build_parser().parse_args(_basis_args(tmp_path))
    pfad = tmp_path / "auftrag.md"
    pfad.write_text("Auftrag ohne Pflichtzeile", encoding="utf-8")  # kein Brief-Filter
    assert gs._vorflug_rechnerlast_zeit(args, {"laeuft": ("test",)}) is None
    for teil in (None, {"laeuft": ("bau", "test")}):
        fehler = gs._vorflug_rechnerlast_zeit(args, teil)
        assert fehler and "Rechnerlast/Zeit" in fehler and "Abbruch vor dem Graph-Start" in fehler
    pfad.write_text("Auftrag\nRechnerlast/Zeit: <Wert>\n", encoding="utf-8")
    assert gs._vorflug_rechnerlast_zeit(args, None) is not None
    pfad.write_text("Auftrag\nRechnerlast/Zeit: 2 Testdateien, Plan E3, kein neuer Lauf\n",
                    encoding="utf-8")
    assert gs._vorflug_rechnerlast_zeit(args, None) is None
    pfad.write_text("Auftrag\nRechnerlast/Zeit: entfällt, weil kein Rechenlauf\n", encoding="utf-8")
    assert gs._vorflug_rechnerlast_zeit(args, None) is None


def test_bauer_vorflug_rechnerlast_zeit_bricht_in_starte_ab(tmp_path, monkeypatch, capsys):
    _modell_ok(monkeypatch)
    argv = _basis_args(tmp_path)
    (tmp_path / "auftrag.md").write_text("Auftrag", encoding="utf-8")
    _vorflug_abgelehnt(monkeypatch, capsys, argv, "Rechnerlast/Zeit")


def test_plan_auftrag_mit_neuem_papier_ohne_falschen_block(tmp_path, monkeypatch, capsys):
    # Fund 1: ein erst vom Plan-Knoten erzeugtes Papier darf keinen Datei-fehlt-Block liefern.
    import brief_preflight
    _modell_ok(monkeypatch)
    argv = _basis_args(tmp_path, plan_auftrag=str(_plan_auftrag_datei(tmp_path)))
    neu = str(Path(_PLAN_FENSTER).with_name("BAUPLAN_neu.md")).replace("\\", "/")
    argv += ["--plan-doc", neu]
    original = brief_preflight.main
    gesehen = []

    def pruefen(cmd):
        gesehen.append(cmd)
        return original(cmd)

    monkeypatch.setattr(brief_preflight, "main", pruefen)
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0 and rec.count("graph") == 1 and len(gesehen) == 1
    cmd = gesehen[0]
    assert _wert(cmd, "--plan-papier") == str(Path(gs.REPO_ROOT) / _PLAN_FENSTER)
    assert _wert(cmd, "--plan-doc") == _PLAN_FENSTER
    assert neu not in cmd and str(Path(gs.REPO_ROOT) / neu) not in cmd
    out = capsys.readouterr().out
    assert "noch nicht pruefbar" in out and neu in out
    assert not any("🔴" in z and "Datei existiert nicht" in z and neu in z
                   for z in out.splitlines())


def test_auftrags_pruefung_laeuft_vor_doppelstart_wache_und_quittung(tmp_path, monkeypatch):
    # Fund 2: Self-Check verlaengert nicht das Fenster hinter Wache/Quittung.
    _modell_ok(monkeypatch)
    gesehen = []
    for name in ("_vorflug_test_pfade", "_hinweis_auftrag_self_check", "_lebender_lauf",
                 "_vorflug_regel_draft", "_schreibe_json_atomar"):
        original = getattr(gs, name)

        def protokoll(*a, _name=name, _original=original, **kw):
            gesehen.append(_name)
            return _original(*a, **kw)

        monkeypatch.setattr(gs, name, protokoll)
    recorder = Recorder()

    def start(*a, **kw):
        gesehen.append("_starte_lauf")
        return recorder(*a, **kw)

    monkeypatch.setattr(gs, "_starte_lauf", start)
    assert gs.main(_basis_args(tmp_path)) == 0
    assert recorder.count("graph") == 1
    assert gesehen == ["_vorflug_test_pfade", "_hinweis_auftrag_self_check", "_lebender_lauf",
                       "_vorflug_regel_draft", "_schreibe_json_atomar", "_starte_lauf"]


@pytest.mark.parametrize("listen_datei", [False, True])
@pytest.mark.parametrize("bauplan", [False, True])
def test_urspruenglicher_auftrag_wird_gemeldet_und_startet(
        tmp_path, monkeypatch, capsys, listen_datei, bauplan):
    import brief_preflight
    _modell_ok(monkeypatch)
    argv = _basis_args(tmp_path)
    plan_doc = _wert(argv, "--plan-doc")
    if not bauplan:
        plan_doc = "memo.md"
        (Path(gs.REPO_ROOT) / plan_doc).write_text(_PLAN_PROBE_TEXT, encoding="utf-8")
        argv[argv.index("--plan-doc") + 1] = plan_doc
    if listen_datei:
        liste = tmp_path / "papiere.txt"
        liste.write_text(plan_doc + "\n", encoding="utf-8")
        argv = _ohne_schalter(argv, "--plan-doc") + ["--plan-docs-from", str(liste)]
    original = brief_preflight.main
    gesehen, block_zeilen = [], []

    def pruefen(cmd):
        gesehen.append(cmd)
        # Die neue Pruefung laeuft wirklich; nur ihre Ausgabe mitlesen.
        import contextlib
        import io
        puffer = io.StringIO()
        with contextlib.redirect_stdout(puffer), contextlib.redirect_stderr(puffer):
            rc = original(cmd)
        block_zeilen.extend(z for z in puffer.getvalue().splitlines() if "🔴" in z)
        print(puffer.getvalue(), end="")
        return rc

    monkeypatch.setattr(brief_preflight, "main", pruefen)
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0 and rec.count("graph") == 1
    assert len(gesehen) == 1
    cmd = gesehen[0]
    assert cmd[:3] == ["self-check", "--brief-file", str(tmp_path / "auftrag.md")]
    assert _wert(cmd, "--plan-doc") == plan_doc
    if bauplan:
        assert _wert(cmd, "--plan-papier") == str(Path(gs.REPO_ROOT) / plan_doc)
    else:
        assert "--plan-papier" not in cmd
    out = capsys.readouterr().out
    assert "fehlende Pflicht-Sektion(en): CWD-Konvention, Harte Regeln, Bericht-Format" in out
    assert block_zeilen and all(z in out for z in block_zeilen)
    assert "der Lauf startet trotzdem" in out


@pytest.mark.parametrize("fehler", [RuntimeError("Pruefausfall"), SystemExit("Pruefausfall")])
def test_auftrags_pruefung_ausfall_ist_laut_und_startet(tmp_path, monkeypatch, capsys, fehler):
    import brief_preflight
    _modell_ok(monkeypatch)
    aufrufe = []

    def kaputt(cmd):
        aufrufe.append(cmd)
        raise fehler

    monkeypatch.setattr(brief_preflight, "main", kaputt)
    rc, rec = _run(monkeypatch, _basis_args(tmp_path))
    assert rc == 0 and rec.count("graph") == 1 and len(aufrufe) == 1
    out = capsys.readouterr().out
    assert "Auftrags-Pruefung ausgefallen" in out
    assert type(fehler).__name__ in out and "der Lauf startet trotzdem" in out


@pytest.mark.parametrize("modus", ["bau", "test", "fortsetzen"])
def test_auftrags_pruefung_gruen_oder_nicht_noetig(tmp_path, monkeypatch, capsys, modus):
    import brief_preflight
    _modell_ok(monkeypatch)
    argv = _basis_args(tmp_path)
    if modus == "test":
        argv += ["--von", "test", "--bis", "test"]
    elif modus == "fortsetzen":
        _faden_mit_teil(monkeypatch, None)
        argv += ["--fortsetzen", "go"]
    aufrufe = []

    def gruen(cmd):
        # Systemgrenze Self-Check-Ergebnis: seine Fachpruefungen laufen oben echt.
        aufrufe.append(cmd)
        print("interne gruene Detail-Ausgabe")
        return 0

    monkeypatch.setattr(brief_preflight, "main", gruen)
    rc, rec = _run(monkeypatch, argv)
    assert rc == 0 and rec.count("graph") == 1
    assert len(aufrufe) == (1 if modus == "bau" else 0)
    out = capsys.readouterr().out
    assert ("Auftrag: self-check OK." in out) == (modus == "bau")
    assert "interne gruene Detail-Ausgabe" not in out


# --- SYS-RECHNERFREI-01 E3: stopp bricht auch verteilte Auftraege ab ----------

def _fern_attrappe(monkeypatch, durchgaenge, ereignisse):
    """`verteiler` an der Naht: je Aufruf die naechste Ergebnis-Liste."""
    import verteiler
    folge = iter(durchgaenge)

    def abbrechen_ticket(nr, ordner, **optionen):
        ereignisse.append("fern:" + nr)
        return next(folge)

    monkeypatch.setattr(verteiler, "abbrechen_ticket", abbrechen_ticket)
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("9001", "ticket-9001"))


def _fern(auftrag, bestaetigt, rechner="r1"):
    return {"auftrag": auftrag, "rechner": rechner, "bestaetigt": bestaetigt,
            "grund": "" if bestaetigt else "Auftragsliste nicht erreichbar"}


@pytest.mark.skipif(os.name != "nt", reason="stopp beendet nur unter Windows")
@pytest.mark.parametrize("zweiter_bestaetigt", [True, False])
def test_stopp_bricht_auftraege_zuerst_und_nach_dem_kill_ab(tmp_path, monkeypatch, capsys,
                                                            zweiter_bestaetigt):
    ereignisse = []
    # Zweimal dieselbe Kennung: das spaetere Ja darf das Nein nicht verdecken.
    zweite = [_fern("neu", zweiter_bestaetigt, "r2")]
    if not zweiter_bestaetigt:
        zweite.append(_fern("neu", True))
    _fern_attrappe(monkeypatch, [[_fern("alt", True)], zweite], ereignisse)
    pk = gs._pk()
    monkeypatch.setattr(pk, "_marker_target_status", lambda *a, **kw: "confirmed_same")

    def kill(pid, started_at):
        ereignisse.append("kill")
        return {"ergebnis": "gestoppt", "grund": "", "beendet": [pid], "ueberlebt": [],
                "verworfen": [], "grenze": "Grenze"}

    monkeypatch.setattr(pk, "_stoppe_baum", kill)
    pfad = _quittung_schreiben("ticket-9001", "fern", pid=600, log=str(tmp_path / "lauf.log"),
                               started_at="2026-11-13T12:00:00.123456+00:00")
    code = gs.main(["stopp",
                    "--run-id", "fern"])
    out = capsys.readouterr().out
    assert ereignisse == ["fern:9001", "kill", "fern:9001"]
    assert json.loads(Path(pfad).read_text(encoding="utf-8"))["stopp"]["beendet"] == [600]
    if zweiter_bestaetigt:
        assert code == 0 and "als tot belegt" in out
    else:
        assert code == 3 and "läuft noch auf r2" in out and "als tot belegt" not in out


@pytest.mark.parametrize("fall", ["ohne_quittung", "graph_tot"])
@pytest.mark.parametrize("bestaetigt", [True, False])
def test_stopp_ohne_quittung_und_bei_totem_graphen(monkeypatch, capsys, fall, bestaetigt):
    ereignisse = []
    auftrag = "a1" if bestaetigt else "-"
    _fern_attrappe(monkeypatch, [[_fern(auftrag, bestaetigt)]] * 2, ereignisse)
    monkeypatch.setattr(gs, "os", types.SimpleNamespace(**{**vars(os), "name": "nt"}))
    pk = gs._pk()
    monkeypatch.setattr(pk, "_marker_target_status", lambda *a, **kw: "dead")
    monkeypatch.setattr(pk, "_stoppe_baum", lambda *a: pytest.fail("Kein Kill"))
    if fall == "graph_tot":
        _quittung_schreiben("ticket-9001", "fern", pid=600,
                            started_at="2026-11-13T12:00:00.123456+00:00")
    code = gs.main(["stopp",
                    "--run-id", "fern"])
    out = capsys.readouterr().out
    # Runde 5: auf jedem Weg folgt der zweite Durchgang.
    assert ereignisse == ["fern:9001", "fern:9001"]
    assert code == (3 if fall == "ohne_quittung" or not bestaetigt else 1)
    assert ("läuft noch" in out) is (not bestaetigt)
    assert ("Ende bestätigt" in out) is bestaetigt


_STOPP_NUR_NT = pytest.mark.skipif(os.name != "nt", reason="stopp beendet nur unter Windows")


def _stopp_welt(tmp_path, monkeypatch, ereignisse, welle="ticket-9001", ziel=None):
    """Lebender Graph (Attrappe) mit Quittung; `kill` steht in `ereignisse`."""
    pk = gs._pk()
    zustand = {"ziel": "confirmed_same"}
    monkeypatch.setattr(pk, "_marker_target_status",
                        ziel or (lambda *a, **kw: zustand["ziel"]))

    def kill(pid, started_at):
        ereignisse.append("kill")
        zustand["ziel"] = "dead"
        return {"ergebnis": "gestoppt", "grund": "", "beendet": [pid], "ueberlebt": [],
                "verworfen": [], "grenze": "Grenze"}

    monkeypatch.setattr(pk, "_stoppe_baum", kill)
    return _quittung_schreiben(welle, "fern", pid=600, log=str(tmp_path / "lauf.log"),
                               set_id=welle,
                               started_at="2026-11-13T12:00:00.123456+00:00")


def _verteiler_an_der_naht(monkeypatch, lage, zuweisungen, abgebrochen):
    """Echtes `verteiler.abbrechen_ticket`, nur die Auftragsliste ist ersetzt."""
    import verteiler
    monkeypatch.setattr(verteiler, "aktiv", lambda *a: True)
    monkeypatch.setattr(verteiler, "einstellungen", lambda *a: {"puls_abstand_s": 0})
    monkeypatch.setattr(verteiler, "auftraege", lambda nr: ["x"])
    monkeypatch.setattr(verteiler, "lage", lage)
    monkeypatch.setattr(verteiler, "abbrechen", abgebrochen.append)
    monkeypatch.setattr(verteiler, "zuweisungen", zuweisungen)


def _merk_namen():
    return sorted(p.stem for p in Path(gs.REPO_ROOT).glob("_runtime/verteiler/*.unbestaetigt"))


@_STOPP_NUR_NT
def test_zweiter_stopp_raeumt_die_merkdatei_auf(tmp_path, monkeypatch, capsys):
    """Fund 2: nach bestaetigtem zweitem stopp meldet status nichts Offenes mehr."""
    stand = {"status": "lost"}
    _verteiler_an_der_naht(monkeypatch, lambda a: {"zustand": "laeuft", "rechner": "r1"},
                           lambda a: [{"rechner": "r1", "status": stand["status"]}], [])
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("9001", "ticket-9001"))
    _stopp_welt(tmp_path, monkeypatch, [])
    assert gs.main(["stopp", "--run-id", "fern"]) == 3
    assert _merk_namen() == ["x"]
    assert gs.main(["status", "--run-id", "fern"]) == 3
    assert "x.unbestaetigt" in capsys.readouterr().out
    stand["status"] = "complete"
    assert gs.main(["stopp", "--run-id", "fern"]) == 1
    assert "bereits gestoppt" in capsys.readouterr().out
    assert _merk_namen() == []
    assert gs.main(["status", "--run-id", "fern"]) == 1
    out = capsys.readouterr().out
    assert "Zustand: gestoppt" in out and "unbestätigt" not in out


@_STOPP_NUR_NT
@pytest.mark.parametrize("wie", ["prozess_weg", "endmarke"])
def test_stopp_fasst_nach_wenn_der_graph_selbst_endet(tmp_path, monkeypatch, capsys, wie):
    """Fund 3: endet der Graph am ersten Abbruch, ist das ein Stopp, mit Nachfassen."""
    import verteiler
    ereignisse, stand, pfad = [], {"tot": False}, []

    def abbrechen_ticket(nr, ordner, **optionen):
        ereignisse.append("fern")
        if not stand["tot"]:
            stand["tot"] = True
            if wie == "endmarke":
                daten = json.loads(Path(pfad[0]).read_text(encoding="utf-8"))
                daten["ende"] = {"run_id": "fern", "exit_code": 1, "finished_at": "x"}
                gs._schreibe_json_atomar(pfad[0], daten)
            return [dict(_fern("a", False), gesendet=True)]
        return [_fern("a", True), _fern("spaet", True, "r2")]

    monkeypatch.setattr(verteiler, "abbrechen_ticket", abbrechen_ticket)
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("9001", "ticket-9001"))
    pfad.append(_stopp_welt(
        tmp_path, monkeypatch, ereignisse,
        ziel=lambda *a, **kw: "dead" if stand["tot"] else "confirmed_same"))
    code = gs.main(["stopp", "--run-id", "fern"])
    out = capsys.readouterr().out
    assert code == 0 and ereignisse == ["fern", "fern"], out
    assert "spaet" in out and "nichts zu beenden" not in out
    assert json.loads(Path(pfad[0]).read_text(encoding="utf-8"))["stopp"]["beendet"] == []
    assert gs.main(["status", "--run-id", "fern"]) == 1
    assert "Zustand: gestoppt" in capsys.readouterr().out


@_STOPP_NUR_NT
def test_stopp_beendet_oertlich_vor_dem_warten(tmp_path, monkeypatch, capsys):
    """Fund 4: ein Auftrag, der nicht endet, darf den oertlichen Kill nicht aufhalten."""
    ereignisse, abgebrochen = [], []

    def zuweisungen(_auftrag):
        if "kill" not in ereignisse:
            pytest.fail("Warten auf das Fern-Ende vor dem oertlichen Kill")
        ereignisse.append("frage")
        status = "running" if ereignisse.count("frage") < 3 else "complete"
        return [{"rechner": "r1", "status": status}]

    _verteiler_an_der_naht(monkeypatch, lambda a: {"zustand": "laeuft", "rechner": "r1"},
                           zuweisungen, abgebrochen)
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("9001", "ticket-9001"))
    _stopp_welt(tmp_path, monkeypatch, ereignisse)
    assert gs.main(["stopp", "--run-id", "fern"]) == 0
    out = capsys.readouterr().out
    assert ereignisse == ["kill", "frage", "frage", "frage"]
    assert abgebrochen == ["x", "x"]
    assert out.count("Warte auf das Ende von Auftrag x auf r1") == 1


@_STOPP_NUR_NT
def test_stopp_vergisst_inzwischen_fertigen_auftrag(tmp_path, monkeypatch, capsys):
    """Fund 5: was der zweite Durchgang nicht mehr meldet, ist erledigt."""
    ereignisse = []

    def lage(_auftrag):
        if "kill" not in ereignisse:
            raise OSError("Verbindung abgelehnt")
        return {"zustand": "fertig", "rechner": "r1"}

    _verteiler_an_der_naht(monkeypatch, lage, lambda a: [], [])
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("9001", "ticket-9001"))
    _stopp_welt(tmp_path, monkeypatch, ereignisse)
    assert gs.main(["stopp", "--run-id", "fern"]) == 0
    assert "läuft noch" not in capsys.readouterr().out
    assert _merk_namen() == []


@_STOPP_NUR_NT
def test_stopp_ohne_ticketnummer_meldet_unbestaetigt(tmp_path, monkeypatch, capsys):
    """Fund 6: ohne Ticket-Nummer wurde nichts nachgesehen; das ist kein Erfolg."""
    import verteiler

    def ohne():
        raise gs.TicketOrdnerFehler("Zweig ohne Ticket")

    monkeypatch.setattr(gs, "_ticket_identitaet", ohne)
    monkeypatch.setattr(verteiler, "aktiv", lambda *a: True)
    monkeypatch.setattr(verteiler, "abbrechen_ticket",
                        lambda *a, **kw: pytest.fail("keine Nummer"))
    ereignisse = []
    _stopp_welt(tmp_path, monkeypatch, ereignisse, welle="welle-x")
    # Ueber `stopp()` direkt: die Kommandozeile selbst kennt keine Kennungs-Schalter.
    code = gs.stopp(types.SimpleNamespace(welle_id="welle-x", set_id="welle-x",
                                          run_id="fern", checkpoint_db=None))
    out = capsys.readouterr().out
    assert code == 3 and ereignisse == ["kill"], out
    assert "Ticket-Nummer nicht bestimmbar" in out and "als tot belegt" not in out


# --- Audit ba9fd902d6d4 ------------------------------------------------------

@_STOPP_NUR_NT
@pytest.mark.parametrize("liste", ["ueberlebt", "verworfen"])
def test_stopp_mit_ueberlebendem_kind_ist_kein_erfolg(tmp_path, monkeypatch, capsys, liste):
    ereignisse = []
    _fern_attrappe(monkeypatch, [[dict(_fern("a", False), gesendet=True)], [_fern("a", True)]],
                   ereignisse)
    pfad = _stopp_welt(tmp_path, monkeypatch, ereignisse)
    pk = gs._pk()
    tot = {"ja": False}
    monkeypatch.setattr(pk, "_marker_target_status",
                        lambda *a, **kw: "dead" if tot["ja"] else "confirmed_same")

    def kill(pid, started_at):
        tot["ja"] = True  # Die Wurzel stirbt, das Kind nicht nachweislich.
        befund = {"ergebnis": "tod_nicht_nachweisbar", "grund": "Tod nicht nachweisbar",
                  "beendet": [pid], "ueberlebt": [], "verworfen": [], "grenze": "Grenze"}
        befund[liste] = [{"pid": 456, "grund": "lebt"}]
        return befund

    monkeypatch.setattr(pk, "_stoppe_baum", kill)
    code = gs.main(["stopp", "--run-id", "fern"])
    out = capsys.readouterr().out
    assert code == 3, out
    assert "PID 456" in out and "gestoppt —" not in out
    assert "stopp" not in json.loads(Path(pfad).read_text(encoding="utf-8"))


@_STOPP_NUR_NT
@pytest.mark.parametrize("alt", ["lost", "complete"])
def test_zweiter_stopp_prueft_gespeicherte_auftraege(tmp_path, monkeypatch, capsys, alt):
    """Der Job ist `dead` und steht nicht mehr in der Liste, sein Ende ist gemerkt."""
    import verteiler
    ereignisse = []
    pfad = _stopp_welt(tmp_path, monkeypatch, ereignisse)
    daten = json.loads(Path(pfad).read_text(encoding="utf-8"))
    daten["stopp"] = {"run_id": "fern", "stopped_at": "x", "beendet": [600], "ueberlebt": [],
                      "verworfen": [], "grenze": "Grenze"}
    gs._schreibe_json_atomar(pfad, daten)
    merk = Path(gs.REPO_ROOT) / "_runtime/verteiler/x.unbestaetigt"
    merk.parent.mkdir(parents=True)
    merk.write_text(json.dumps({"auftrag": "x", "ticket_nr": "9001", "rechner": "r2"}),
                    encoding="utf-8")
    _verteiler_an_der_naht(monkeypatch, lambda a: {"zustand": "abgebrochen", "rechner": "r2"},
                           lambda a: [{"rechner": "r2", "status": alt}], [])
    monkeypatch.setattr(verteiler, "auftraege", lambda nr: [])
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("9001", "ticket-9001"))
    code = gs.main(["stopp", "--run-id", "fern"])
    out = capsys.readouterr().out
    if alt == "lost":
        assert code == 3 and _merk_namen() == ["x"], out
    else:
        assert code == 1 and _merk_namen() == [], out


@_STOPP_NUR_NT
@pytest.mark.parametrize("wie", ["kill", "selbst"])
def test_stopp_marke_steht_vor_dem_warten(tmp_path, monkeypatch, capsys, wie):
    """Strg-C im Warten auf das Fern-Ende: der getoetete Lauf hat schon seine Marke."""
    ereignisse, tot = [], {"ja": False}

    def zuweisungen(_auftrag):
        raise KeyboardInterrupt

    def abbrechen(_auftrag):
        tot["ja"] = wie == "selbst"

    _verteiler_an_der_naht(monkeypatch, lambda a: {"zustand": "laeuft", "rechner": "r1"},
                           zuweisungen, [])
    import verteiler
    monkeypatch.setattr(verteiler, "abbrechen", abbrechen)
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("9001", "ticket-9001"))
    pfad = _stopp_welt(
        tmp_path, monkeypatch, ereignisse,
        ziel=lambda *a, **kw: "dead" if tot["ja"] or "kill" in ereignisse else "confirmed_same")
    with pytest.raises(KeyboardInterrupt):
        gs.main(["stopp", "--run-id", "fern"])
    marke = json.loads(Path(pfad).read_text(encoding="utf-8"))["stopp"]
    assert _merk_namen() == ["x"]
    assert marke["beendet"] == ([600] if wie == "kill" else [])
    capsys.readouterr()
    assert gs.main(["status", "--run-id", "fern"]) == 3


@_STOPP_NUR_NT
def test_stopp_selbst_beendet_ohne_erfolgssatz_bei_offenem_fernauftrag(tmp_path, monkeypatch,
                                                                       capsys):
    ereignisse, gefragt = [], []
    _fern_attrappe(monkeypatch, [[dict(_fern("a", False), gesendet=True)], [_fern("a", False)]],
                   ereignisse)
    _stopp_welt(tmp_path, monkeypatch, ereignisse)

    def ziel(*a, **kw):
        gefragt.append(1)
        return "confirmed_same" if len(gefragt) == 1 else "dead"

    monkeypatch.setattr(gs._pk(), "_marker_target_status", ziel)
    assert gs.main(["stopp", "--run-id", "fern"]) == 3
    out = capsys.readouterr().out
    assert "gestoppt —" not in out and "örtlich beendet" in out


@_STOPP_NUR_NT
def test_folge_stopp_merkt_neu_gefundenes_offenes_ende(tmp_path, monkeypatch, capsys):
    """Runde 10: was erst ein Folge-Stopp findet, ueberlebt das Abraeumen des Jobs."""
    import verteiler
    stand = {"liste": "weg"}

    def auftraege(_nr):
        if stand["liste"] == "weg":
            raise OSError("Verbindung abgelehnt")
        return ["x"] if stand["liste"] == "x" else []

    monkeypatch.setattr(verteiler, "aktiv", lambda *a: True)
    monkeypatch.setattr(verteiler, "einstellungen", lambda *a: {"puls_abstand_s": 0})
    monkeypatch.setattr(verteiler, "auftraege", auftraege)
    monkeypatch.setattr(verteiler, "lage", lambda a: {
        "zustand": "laeuft" if stand["liste"] == "x" else "unbekannt", "rechner": "r1"})
    monkeypatch.setattr(verteiler, "abbrechen", lambda a: None)
    monkeypatch.setattr(verteiler, "zuweisungen",
                        lambda a: [{"rechner": "r1", "status": "lost"}])
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("9001", "ticket-9001"))
    _stopp_welt(tmp_path, monkeypatch, [])
    assert gs.main(["stopp", "--run-id", "fern"]) == 3
    stand["liste"] = "x"
    assert gs.main(["stopp", "--run-id", "fern"]) == 3
    stand["liste"] = "abgeraeumt"
    capsys.readouterr()
    assert gs.main(["stopp", "--run-id", "fern"]) == 3
    out = capsys.readouterr().out
    assert "Auftrag x" in out and "von Hand gelöscht" in out
    assert gs.main(["status", "--run-id", "fern"]) == 3


# --- Audit e4b9532b90e7 ------------------------------------------------------

@_STOPP_NUR_NT
def test_status_nennt_offenen_fern_teil_des_stopps(tmp_path, monkeypatch, capsys):
    """Liste nicht erreichbar, keine Akte: ohne Datei darf nie "gestoppt" stehen."""
    import verteiler
    stand = {"liste": "weg"}

    def auftraege(_nr):
        if stand["liste"] == "weg":
            raise OSError("Verbindung abgelehnt")
        return []

    monkeypatch.setattr(verteiler, "aktiv", lambda *a: True)
    monkeypatch.setattr(verteiler, "einstellungen", lambda *a: {"puls_abstand_s": 0})
    monkeypatch.setattr(verteiler, "auftraege", auftraege)
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("9001", "ticket-9001"))
    pfad = _stopp_welt(tmp_path, monkeypatch, [])

    def marke():
        return json.loads(Path(pfad).read_text(encoding="utf-8"))["stopp"]

    assert gs.main(["stopp", "--run-id", "fern"]) == 3
    assert _merk_namen() == []
    capsys.readouterr()
    assert gs.main(["status", "--run-id", "fern"]) == 3
    assert "Zustand: gestoppt" not in capsys.readouterr().out
    assert marke()["fern_bestaetigt"] is False
    stand["liste"] = "leer"
    assert gs.main(["stopp", "--run-id", "fern"]) == 1
    assert marke()["fern_bestaetigt"] is True
    assert gs.main(["status", "--run-id", "fern"]) == 1
    # Ein spaeterer unbestaetigter Folge-Stopp nimmt das Ja zurueck.
    stand["liste"] = "weg"
    assert gs.main(["stopp", "--run-id", "fern"]) == 3
    assert gs.main(["status", "--run-id", "fern"]) == 3
    # Alte Marke ohne das Feld: wie bisher.
    daten = json.loads(Path(pfad).read_text(encoding="utf-8"))
    del daten["stopp"]["fern_bestaetigt"]
    gs._schreibe_json_atomar(pfad, daten)
    assert gs.main(["status", "--run-id", "fern"]) == 1


@_STOPP_NUR_NT
@pytest.mark.parametrize("wie", ["aus", "unlesbar"])
def test_folge_stopp_bestaetigt_nur_nach_listen_abfrage(tmp_path, monkeypatch, capsys, wie):
    """Ein Nein in der Marke wird auch ohne (lesbaren) Verteiler nie ungefragt Ja."""
    import verteiler
    stand, fragen = {"liste": "weg"}, []

    def auftraege(_nr):
        fragen.append(1)
        if stand["liste"] == "weg":
            raise OSError("Verbindung abgelehnt")
        return []

    monkeypatch.setattr(verteiler, "auftraege", auftraege)
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("9001", "ticket-9001"))
    pfad = _stopp_welt(tmp_path, monkeypatch, [])

    def marke():
        return json.loads(Path(pfad).read_text(encoding="utf-8"))["stopp"]

    with monkeypatch.context() as an:
        an.setattr(verteiler, "aktiv", lambda *a: True)
        an.setattr(verteiler, "einstellungen", lambda *a: {"puls_abstand_s": 0})
        assert gs.main(["stopp", "--run-id", "fern"]) == 3
    assert marke()["fern_bestaetigt"] is False
    config = tmp_path / "verteiler.json"
    config.write_text('{"an": false}' if wie == "aus" else "{kaputt", encoding="utf-8")
    monkeypatch.setenv("KS_VERTEILER_CONFIG", str(config))
    fragen.clear()
    capsys.readouterr()
    assert gs.main(["stopp", "--run-id", "fern"]) == 3
    assert fragen and marke()["fern_bestaetigt"] is False
    assert "bereits gestoppt" not in capsys.readouterr().out
    assert gs.main(["status", "--run-id", "fern"]) == 3
    stand["liste"] = "leer"
    assert gs.main(["stopp", "--run-id", "fern"]) == 1
    assert marke()["fern_bestaetigt"] is True
    # Ohne das Nein bleibt es ausgeschaltet ohne Netz-Aufruf.
    fragen.clear()
    assert gs.main(["stopp", "--run-id", "fern"]) == 1
    assert fragen == []


@_STOPP_NUR_NT
@pytest.mark.parametrize("wie", ["verbindung", "strg_c"])
def test_stopp_toetet_oertlich_trotz_stummer_liste(tmp_path, monkeypatch, capsys, wie):
    ereignisse = []

    def lage(auftrag):
        if "kill" in ereignisse:
            return {"zustand": "unbekannt", "rechner": "r1"}
        ereignisse.append("netz:" + auftrag)
        if wie == "strg_c":
            raise KeyboardInterrupt
        raise OSError("stumm")

    _verteiler_an_der_naht(monkeypatch, lage, lambda a: [], [])
    import verteiler
    monkeypatch.setattr(verteiler, "auftraege", lambda nr: ["x", "y", "z"])
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("9001", "ticket-9001"))
    _stopp_welt(tmp_path, monkeypatch, ereignisse)
    gs.main(["stopp", "--run-id", "fern"])
    assert ereignisse == ["netz:x", "kill"], capsys.readouterr().out


@_STOPP_NUR_NT
@pytest.mark.parametrize("alt_zustand", ["abgebrochen", "laeuft"])
def test_regulaeres_ende_bleibt_regulaer_trotz_altem_auftrag(tmp_path, monkeypatch, capsys,
                                                             alt_zustand):
    ereignisse, stand, pfad = [], {"tot": False}, []

    def lage(_auftrag):
        if not stand["tot"]:  # Der Graph endet regulaer, waehrend die Liste gefragt wird.
            stand["tot"] = True
            daten = json.loads(Path(pfad[0]).read_text(encoding="utf-8"))
            daten["ende"] = {"run_id": "fern", "exit_code": 0, "finished_at": "x"}
            gs._schreibe_json_atomar(pfad[0], daten)
        return {"zustand": alt_zustand, "rechner": "r1"}

    _verteiler_an_der_naht(monkeypatch, lage, lambda a: [{"rechner": "r1", "status": "lost"}], [])
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("9001", "ticket-9001"))
    pfad.append(_stopp_welt(
        tmp_path, monkeypatch, ereignisse,
        ziel=lambda *a, **kw: "dead" if stand["tot"] else "confirmed_same"))
    assert gs.main(["stopp", "--run-id", "fern"]) == 3  # der lost-Auftrag bleibt offen
    out = capsys.readouterr().out
    assert "stopp" not in json.loads(Path(pfad[0]).read_text(encoding="utf-8")), out
    assert "endete selbst" not in out
