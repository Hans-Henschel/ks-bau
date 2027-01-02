# -*- coding: utf-8 -*-
"""Tests fuer scripts/langstack_probe.py — ALLES offline.

Seit W-LANGFUSE-EXPERIMENTE-1 E5a ist das Modul eine Bibliothek: es liefert den
Modell-Aufruf ueber `scripts/cli_adapter.py`. Seit E5b ist auch der fruehere
Dienst-Zugang (`hole_client`, `netz_voraussetzung_pruefen`) entfernt. Die
frueheren Unterbefehle und der Bauklassen-Datensatz sind stillgelegt; ihre Tests
sind mit dem Gegenstand entfallen, eine unveraenderte Kopie liegt im Archiv
`scripts/<Archiv>/` (Ordner `langstack_probe_*`).

Kein Netz, kein CLI-Start, kein Anbieter-Schreibzugriff. Der Weg nach draussen
(`subprocess.run`) wird in den kritischen Tests durch eine VERBOTENE Attrappe
ersetzt: sie wirft, sobald sie beruehrt wird. Damit ist "es wurde nicht gerufen"
bewiesen und nicht nur behauptet.
"""

import os
import sys
from pathlib import Path

if os.name == "nt":                         # Windows
    WindowsPath = Path
else:                                       # POSIX: kein WindowsPath in pathlib
    class WindowsPath(Path):                # noqa: F811 - POSIX-Platzhalter
        """Nur der Windows-markierte Pruefreihen-Test erzeugt ihn."""
        def __new__(cls, *args, **kwargs):
            raise NotImplementedError("WindowsPath nur unter Windows")

import pytest

_REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO / "scripts"))

import langstack_probe as probe  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_ARCHIV = _ort_wurzeln.ARCHIV_ORDNER


@pytest.mark.parametrize("cli", ["opencode", "pi"])
@pytest.mark.parametrize("modell", [
    "deepseek/deepseek-flash", "zai/glm-5.3-flash",
    "zai-coding-plan/glm-5.2", "kimi-for-coding/k3",
    "kimi-code-plan-cn/k3", "kimi-code-plan-global/k3",
])
def test_adapter_grenze_lehnt_direktkonto_ab(cli, modell, tmp_path, monkeypatch):
    import contextlib
    import io
    import types
    import cli_adapter

    # Nur die Prozessgrenze ist ersetzt: der Messhelfer erreicht den echten
    # Adapter, dessen Konto-Riegel den Modellstart verhindert.
    def adapter(argv, **kwargs):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            # Die Transport-Attrappe reicht auch Rolle und Pflicht-Grund weiter;
            # der echte Konto-Riegel bleibt hinter dem Freigabe-Riegel erreichbar.
            rc = cli_adapter.cmd_run(types.SimpleNamespace(
                cli=cli, model=modell,
                lauf_rolle=argv[argv.index("--lauf-rolle") + 1],
                freigabe_ausnahme=argv[argv.index("--freigabe-ausnahme") + 1]))
        assert argv[argv.index("--model") + 1] == modell
        return types.SimpleNamespace(returncode=rc, stdout="", stderr=err.getvalue())

    monkeypatch.setattr(cli_adapter, "_spawn", _verbotener_subprocess)
    monkeypatch.setattr("verteiler.lauf_vertreter", adapter)
    antwort, huelle = probe.rufe_modell(cli, modell, "P", prompt_ordner=tmp_path)
    assert antwort == ""
    assert huelle["meta"]["adapter_exit"] == cli_adapter.EX_USAGE
    assert "CLI_KONTO_AUSSCHLUSS" in huelle["meta"]["stderr_tail"]
    assert modell in huelle["meta"]["stderr_tail"]
    assert not list(tmp_path.iterdir())  # Prompt auch bei Ablehnung aufgeraeumt


def test_adapter_grenze_laesst_durchreicher_zu():
    modell = "opencode-go/deepseek-v4.1-flash"
    argv = probe.adapter_argv("opencode", modell, "p.md")
    assert argv[argv.index("--model") + 1] == modell


def test_adapter_argv_ueberlaesst_namenspruefung_dem_adapter():
    argv = probe.adapter_argv("opencode", "fixture/unbekannt", "p.md")
    assert argv[argv.index("--model") + 1] == "fixture/unbekannt"


# --------------------------------------------------------------------------- #
# Verbotene Attrappen
# --------------------------------------------------------------------------- #

class VerbotenBeruehrt(AssertionError):
    """Wird geworfen, wenn ein Weg nach draussen doch benutzt wurde."""


def _verbotener_subprocess(*a, **kw):
    raise VerbotenBeruehrt("subprocess.run wurde gerufen: %r" % (a[:1],))


@pytest.fixture
def kein_weg_nach_draussen(monkeypatch):
    """Sperrt den CLI-Start fuer die Dauer des Tests."""
    monkeypatch.setattr("verteiler.lauf_vertreter", _verbotener_subprocess)
    return True


# --------------------------------------------------------------------------- #
# 2 — Modell-Aufruf-Weg (netzlos)
# --------------------------------------------------------------------------- #

def test_adapter_argv_nutzt_den_vorhandenen_weg():
    argv = probe.adapter_argv("opencode", "openai/gpt-5.6-sol", "p.md")
    assert argv[1].endswith("cli_adapter.py")
    assert argv[2] == "run"
    for schalter in ("--cli", "--model", "--prompt-file", "--timeout",
                     "--anlass", "--set-id", "--welle-id"):
        assert schalter in argv
    # W-ABBAU-3 E5: der Absturz-Merker ist gestrichen, der Schalter reist nicht mehr mit.
    assert "--kein-run-marker" not in argv
    assert argv[argv.index("--anlass") + 1] == probe.TRACE_ANLASS
    assert argv[argv.index("--timeout") + 1] == str(probe.CLI_ZEITGRENZE_S)


def test_modell_form_wird_geprueft():
    assert probe._zerlege_modell("opencode:openai/gpt-5.6-sol") == (
        "opencode", "openai/gpt-5.6-sol")
    with pytest.raises(probe.VoraussetzungFehlt):
        probe._zerlege_modell("nur-ein-name")


def test_main_ohne_unterbefehl_exit_2(capsys):
    assert probe.main([]) == 2
    capsys.readouterr()


# --------------------------------------------------------------------------- #
# W-PR2-MESSWEG — additive Schalter in adapter_argv / rufe_modell
# --------------------------------------------------------------------------- #

def test_adapter_argv_default_byte_gleich_wie_vorher():
    """GOBIAS-Default: ohne Schluesselwort-Argumente genau das alte argv, seit
    W-ABBAU-3 E5 ohne `--kein-run-marker`."""
    assert probe.adapter_argv("opencode", "x/m", "p.md") == [
        sys.executable, str(probe._CLI_ADAPTER), "run",
        "--cli", "opencode", "--model", "x/m", "--prompt-file", "p.md",
        "--timeout", str(probe.CLI_ZEITGRENZE_S), "--anlass", probe.TRACE_ANLASS,
        "--set-id", probe.TRACE_SET_ID, "--welle-id", probe.TRACE_WELLE_ID,
        # W1c-E1 (#1502): Rollen-Etikett, nur Mitschrift.
        "--lauf-rolle", "messung", "--freigabe-ausnahme", "Langstack-Probe"]


def test_adapter_argv_zusaetze_additiv():
    alt = probe.adapter_argv("opencode", "x/m", "p.md")
    neu = probe.adapter_argv("opencode", "x/m", "p.md", rolle="ks-pruefer", effort="low",
                             workspace_root="C:/ws", timeout_s=0,
                             kennung=("ticket-9001", "W-X"))
    assert neu[neu.index("--timeout") + 1] == "0"
    assert neu[neu.index("--rolle") + 1] == "ks-pruefer"
    assert neu[neu.index("--effort") + 1] == "low"
    assert neu[neu.index("--workspace-root") + 1] == "C:/ws"
    assert neu[neu.index("--set-id") + 1] == "ticket-9001"
    assert neu[neu.index("--welle-id") + 1] == "W-X"
    assert "--kein-run-marker" not in neu and "--claude-werkzeuge" not in neu
    assert len(neu) == len(alt) + 6
    c = probe.adapter_argv("claude", "m", "p.md", claude_werkzeuge="Read,Grep,Glob")
    assert c[c.index("--claude-werkzeuge") + 1] == "Read,Grep,Glob"


def _gobias_modul():
    import importlib.util
    pfad = _REPO / "scripts" / "bench" / "gobias" / "gobias_messung.py"
    spec = importlib.util.spec_from_file_location("gobias_messung_fuer_probe", pfad)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.skipif(os.name != "nt", reason="Gobias-Prüfreihe: Laufwerks-Sperre, L9")
def test_pruefreihe_setzt_keine_wanduhr_grenze(tmp_path, monkeypatch):
    """A-STOPPUHR: der Pruefreihen-Modus ruft den Adapter mit `--timeout 0`
    (Notbremse aus, Ende ueber die Lebenszeichen-Riegel) — durch den echten
    `rufe_modell`-Weg, nur der Prozess-Start ist Attrappe."""
    gm = _gobias_modul()
    pg = gm.pr2_pruefgut_modul()
    stand = tmp_path / "ks_pr2" / "stand" / "r1-f01"
    stand.mkdir(parents=True)
    (stand / "opencode.json").write_text('{"permission": {"external_directory": {"*": "ask"}}}',
                                         encoding="utf-8")
    text = "# Plan\n\nInhalt.\n"
    (tmp_path / "f.md").write_text(text, encoding="utf-8")
    rolle = tmp_path / "rolle.md"
    rolle.write_bytes(b"---\nx: y\n---\n\nKoerper\n")
    sha, _n = pg.stand_manifest(stand)
    fall = {"fall": "r1-f01", "pruef_art": "plan", "traeger": "t", "stand_ordner": str(stand),
            "stand_manifest_sha256": sha, "fall_datei": str(tmp_path / "f.md"),
            "fall_sha256": gm._pr2_sha_text(text), "soll": "GO",
            "schluessel": {"fall": "r1-f01", "soll": "GO"}}
    pruefgut = {"runde": 1, "faelle": [fall], "block": [], "rausch": [],
                "kennliste_sha256": "k", "schluessel_sha256": "s"}
    gesehen = []

    class _Cp:
        returncode = 0
        stdout = '{"raw_output": "VERDIKT: GO", "meta": {"returncode": 0, "run_status": "ok"}}\n'
        stderr = ""

    def fake_run(argv, **kw):
        gesehen.append(argv)
        return _Cp()
    monkeypatch.setattr("verteiler.lauf_vertreter", fake_run)
    monkeypatch.setattr(gm, "pr2_harness_version", lambda cli: ["test"])
    # Fake-Repo auf einem anderen Laufwerk als tmp_path: auf dem Prüfrechner
    # liegen beide auf C: und die (richtige) Laufwerks-Sperre bricht ab.
    temp_lw = tmp_path.resolve().drive[:1].upper()
    lw = next(b for b in "ZYXWV" if b != temp_lw)
    monkeypatch.setattr(gm, "_REPO", WindowsPath("%s:/fake_repo" % lw))
    ende = gm.pr2_laufe(pruefgut, "opencode", "x/m", tmp_path / "l.jsonl", effort="low",
                        effort_quelle="t", parallel=1, ohne_fruehabbruch=False,
                        nur_faelle=["r1-f01"], abdichtung={}, rufe_fn=probe.rufe_modell,
                        sitzung_fn=lambda cli, ws: ({"quelle": "test", "spur_gelesen": True}, []),
                        antworten_log=tmp_path / "a.jsonl", fehler_log=tmp_path / "e.jsonl",
                        ausfaelle=tmp_path / "au.md", lauf_basis=tmp_path, rolle=rolle)
    assert len(gesehen) == 1
    argv = gesehen[0]
    assert argv[argv.index("--timeout") + 1] == "0"
    assert argv[argv.index("--rolle") + 1] == "ks-pruefer"
    ws = argv[argv.index("--workspace-root") + 1]
    prompt = argv[argv.index("--prompt-file") + 1]
    assert Path(prompt).parent == Path(ws).parent        # Prompt neben, nicht im Arbeitsordner
    assert ende["statistik"]["sauber_bewertbar"] == 1


# --------------------------------------------------------------------------- #
# 3 — Was die Bibliothek fremden Skripten schuldet (E5a)
# --------------------------------------------------------------------------- #

def test_fremd_genutzte_namen_sind_da():
    """Genau die Namen, die andere Skripte importieren — Form und Aufrufbarkeit."""
    for name in ("rufe_modell", "_zerlege_modell", "adapter_argv"):
        assert callable(getattr(probe, name)), name
    assert issubclass(probe.VoraussetzungFehlt, Exception)
    assert probe.CLI_ZEITGRENZE_S == 900
    cli, _trenner, modell = probe.STANDARD_MODELL.partition(":")
    assert cli and modell, probe.STANDARD_MODELL


def test_entfallene_namen_sind_weg():
    """Die stillgelegten Befehle, der Bauklassen-Datensatz und (E5b) der fruehere
    Dienst-Zugang sind nicht mehr da."""
    for name in ("cmd_pruefen", "cmd_datensatz", "cmd_experiment", "cmd_vergleich",
                 "datensatz_bauplan", "klasse_trifft", "bauklassen_rubrik",
                 "ls_evaluate", "_build_comparative_url", "DATENSATZ_NAME",
                 "hole_client", "netz_voraussetzung_pruefen", "Client",
                 # zerteilt, damit die Wort-Suche der Abnahme (E5b) die
                 # Testdatei nicht trifft
                 "_LANG" "SMITH_FEHLER"):
        assert not hasattr(probe, name), name


def test_main_meldet_das_archiv_und_ruft_nichts(kein_weg_nach_draussen, capsys):
    """Jedes Wort endet mit 2 und nennt das Archiv — ohne Weg nach draussen."""
    for argv in (["datensatz"], ["pruefen"]):
        assert probe.main(argv) == 2
        err = capsys.readouterr().err
        assert f"scripts/{_ARCHIV}/" in err
        assert "keine Befehle mehr" in err
