"""E11b-0: `pruef_art` unterscheidet Plan, Audit, Kontra und Smoke."""
import contextlib
import io
import json
import subprocess
import sys
import types
from pathlib import Path

import pytest

_WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_WURZEL / "scripts"))

import adapter_smoke  # noqa: E402
import cli_adapter  # noqa: E402
import gegencheck  # noqa: E402
import graph_prototype_w_graph2 as graph  # noqa: E402
import kontra  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Drei echte Kindprozesse (cli_adapter.py run mit Fake-CLI, gegencheck.py zweimal): geprueft "
                         "werden echter Prozess-Start, argparse-Pfad und Exit-Code 1 gegen 2, was ein main()-Aufruf "
                         "im Testprozess nicht zeigt.",
    zustaendig="Ticket #1510",
)


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="startet scripts/cli_adapter.py als echten Kindprozess mit Fake-CLI; geprueft wird die Arten-Pruefung am Aufrufweg ueber die Prozessgrenze",
    zustaendig="SYS-BEISPIEL-MACHBAR-01 #1706",
)


def _argv_paar(argv, schalter):
    for i, teil in enumerate(argv):
        if teil == schalter and i + 1 < len(argv):
            return argv[i + 1]
    return None


def _prompt(tmp_path):
    pfad = tmp_path / "prompt.md"
    pfad.write_text("Pruefe.", encoding="utf-8")
    return pfad


def _adapter_lauf(tmp_path, *extra):
    return subprocess.run(
        [
            sys.executable,
            str(_WURZEL / "scripts" / "cli_adapter.py"),
            "run",
            "--cli",
            "claude",
            "--model",
            "m",
            "--prompt-file",
            str(_prompt(tmp_path)),
            *extra,
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_adapter_akzeptiert_genau_die_vier_pruefarten(tmp_path, monkeypatch):
    # Seit SYS-ZIELFADEN-01 W5 fuenf Arten: `treue` (Treue-Pruefer) dazu.
    # #3236 Runde 12: benannter ticketloser Holdout-Weg; die nachfolgende
    # Schleife prueft auch ihn an der echten Adapter-/Fake-Prozessgrenze.
    assert cli_adapter.TRACE_PRUEF_ARTEN == ("plan", "audit", "kontra", "smoke", "treue", "beispiel", "go_nachpruefung", "go_sichtung", "holdout")
    monkeypatch.setenv("KS_FAKE_CLI", str(_WURZEL / "tests/fixtures/fake_cli_ruhig_struct.py"))
    papiere = []
    for name in ("konzept", "bauplan"):
        ordner = tmp_path / name
        ordner.mkdir()
        papiere.extend(["--papier-datei", str(_prompt(ordner))])
    for wert in cli_adapter.TRACE_PRUEF_ARTEN:
        if wert in ("go_nachpruefung", "go_sichtung"):
            # Eigener Integrationsfall in test_gegencheck: opencode mit Export.
            continue
        extra = papiere if wert == "treue" else []
        lauf = _adapter_lauf(tmp_path, "--pruef-art", wert, *extra)
        assert lauf.returncode != 2, lauf.stderr[-800:]
        if wert == "treue":
            # Die Attrappe spricht OpenCode-JSONL, nicht Claudes Protokoll;
            # hier ist nur die Annahme bis zur Fake-Prozessgrenze belegt.
            assert "[KS_FAKE_CLI]" in lauf.stderr

    fremd = _adapter_lauf(tmp_path, "--pruef-art", "unbekannt")
    assert fremd.returncode == 2
    assert "unbekannt" in fremd.stderr


@pytest.mark.parametrize("anzahl", [0, 1, 3])
def test_adapter_treue_falsche_papierzahl_vor_spawn(tmp_path, monkeypatch, capsys, anzahl):
    def kein_spawn(*args, **kwargs):
        pytest.fail("Ungueltige Papierzahl darf keinen Prozess starten")

    monkeypatch.setattr(cli_adapter, "_spawn", kein_spawn)
    papiere = []
    for i in range(anzahl):
        ordner = tmp_path / str(i)
        ordner.mkdir()
        papiere.extend(["--papier-datei", str(_prompt(ordner))])
    assert cli_adapter.main([
        "run", "--cli", "claude", "--model", "claude-sonnet-5-6", "--prompt-file",
        str(_prompt(tmp_path)), "--lauf-rolle", "treue", "--pruef-art", "treue", *papiere,
    ]) == cli_adapter.EX_USAGE
    assert "genau zwei" in capsys.readouterr().err


def test_gegencheck_reicht_plan_bis_zum_adapter(monkeypatch, tmp_path):
    gesehen = []

    def fake_run_adapter(cli, model, prompt_file, timeout, effort=None, **kw):
        gesehen.append(kw.get("pruef_art"))
        return {
            "cli": cli,
            "model": model,
            "adapter_exit": 0,
            "raw_output": "VERDIKT: GO",
            "returncode": 0,
            "error": "",
        }

    monkeypatch.setattr(gegencheck, "run_adapter", fake_run_adapter)
    args = types.SimpleNamespace(
        native="claude",
        prompt_file=str(_prompt(tmp_path)),
        pruef_art="plan",
        pruef_runde=None,
        bau_modell=None,
        effort=None,
        pruefer_override=None,
        effort_slot=None,
        wechsel_vermerk=None,
        timeout=5,
        stille_max=None,
        set_id=None,
        welle_id=None,
    )
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        assert gegencheck.cmd_check(args) == gegencheck.EX_GO
    assert gesehen == ["plan", "plan"]


@pytest.mark.parametrize(("modell", "gemeldet", "exit_code"), [
    ("m", "m", 0),
    ("sonnet", "claude-sonnet-5-6", 0),
    ("sonnet", "claude-opus-5-6", 1),
    ("claude-sonnet-5-6", "claude-opus-5-6", 1),
])
def test_run_adapter_reicht_pruef_art_in_adapter_argv(tmp_path, modell, gemeldet, exit_code):
    gesehen = {}

    class Fertig:
        def __init__(self):
            self.stdin = None
            self.stdout = io.StringIO(json.dumps({
                "returncode": 0,
                "stdout": "VERDIKT: GO",
                "stderr": "",
                "model": gemeldet,
            }))
            self.stderr = io.StringIO("")
            self.returncode = 0

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

    def fake_popen(argv, **kw):
        gesehen["argv"] = list(argv)
        return Fertig()

    res = gegencheck.run_adapter(
        "claude",
        modell,
        _prompt(tmp_path),
        5,
        popen_fn=fake_popen,
        pruef_art="plan",
    )

    assert res["adapter_exit"] == exit_code
    assert _argv_paar(gesehen["argv"], "--model") == (
        "claude-sonnet-5-6" if modell == "sonnet" else modell)
    if exit_code:
        assert "Adapter-Modell weicht ab" in res["error"]
    assert _argv_paar(gesehen["argv"], "--pruef-art") == "plan"
    assert "--freigabe-ausnahme" not in gesehen["argv"], "gegencheck oeffnet nie eine Ausnahme"


def test_gegencheck_ohne_pruef_art_exit_1_nicht_2(tmp_path):
    lauf = subprocess.run(
        [
            sys.executable,
            str(_WURZEL / "scripts" / "gegencheck.py"),
            "--native",
            "claude",
            "--prompt-file",
            str(_prompt(tmp_path)),
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert lauf.returncode == 1
    assert lauf.returncode != 2
    assert "pruef-art" in lauf.stderr


def test_gegencheck_falsche_pruef_art_exit_1_nicht_2(tmp_path):
    lauf = subprocess.run(
        [
            sys.executable,
            str(_WURZEL / "scripts" / "gegencheck.py"),
            "--native",
            "claude",
            "--prompt-file",
            str(_prompt(tmp_path)),
            "--pruef-art",
            "falsch",
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert lauf.returncode == 1
    assert lauf.returncode != 2
    assert "falsch" in lauf.stderr


def test_kontra_reicht_kontra_bis_zum_adapter(monkeypatch, tmp_path):
    gesehen = []

    def fake_run_adapter(cli, model, prompt_file, timeout, effort=None, **kw):
        gesehen.append(kw.get("pruef_art"))
        return {
            "cli": cli,
            "model": model,
            "adapter_exit": 0,
            "raw_output": "## KONTRA-BEFUND\nBauteil X -> behalten - belegt.\nVERDIKT: GO",
            "returncode": 0,
            "error": "",
        }

    monkeypatch.setattr(gegencheck, "run_adapter", fake_run_adapter)
    befehl = kontra.baue_gegencheck_befehl("claude", _prompt(tmp_path))
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        assert gegencheck.main(befehl[2:]) == gegencheck.EX_GO
    assert json.loads(out.getvalue())["exit_verdict"] == "GO"
    assert gesehen == ["kontra", "kontra"]


def test_graph_audit_pfad_gibt_audit_weiter(monkeypatch):
    gesehen = {}

    class Fertig:
        returncode = 0
        stdout = '{"exit_verdict": "GO"}'
        stderr = ""

    def fake_run(cmd, **kw):
        gesehen["cmd"] = list(cmd)
        return Fertig()

    monkeypatch.setattr(graph.subprocess, "run", fake_run)
    state = {
        "welle_id": "TEST-E11b0",
        "native": "claude",
        "prompt_file": "prompt.md",
        "build_model": None,
        "bau_modell_override": None,
        "pruefer_override": [],
        "effort_override": [],
        "wechsel_vermerk": [],
    }
    graph.pruefen_node(state)
    assert _argv_paar(gesehen["cmd"], "--pruef-art") == "audit"


def test_adapter_smoke_gibt_smoke_weiter(monkeypatch, tmp_path):
    gesehen = {}

    def fake_run(argv, timeout):
        gesehen["argv"] = list(argv)
        return 1, "", "abbruch nach argv", 0.0

    monkeypatch.setattr(adapter_smoke, "_run", fake_run)
    adapter_smoke._step_gegencheck("S", "Smoke", "claude", tmp_path, 1)
    assert _argv_paar(gesehen["argv"], "--pruef-art") == "smoke"
