"""SYS-FIXDIENST-01 E2 Prüf-Lauf-Kanal (Ticket #4768): `gegencheck._adapter_fehler_grund` trägt die Marke.

Plan: `docs/vorhaben/bau-system/4768-core-worktree-waechter/BAUPLAN_SYS-FIXDIENST-01_core-worktree.md`,
Abschnitt „E2“ (Prüf-Lauf-Kanal) und Test 8.

Testgrenzen (Test 8):
  faengt: Marken-Zeile `KERN-SCHALTER-BEFUND:` geht neben der `FEHLER`-Zeile (und auch ohne sie, hinter
          vielen Hinweiszeilen) in `res["error"]` des Pruef-Laufs ein; echter Prozess-Lauf
          `gegencheck.run_adapter` -> `cli_adapter.py run` gegen die Fake-CLI-Naht.
  faengt NICHT: ein Pruef-Lauf, der gar nicht ueber `cli_adapter.py run` laeuft (Orcas direkter Host,
          prozessinterne Importe); Parallel-Laeufe auf dasselbe Repo (bekannte Grenze des Plans).
"""
import contextlib
import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="prueft echte git-Config-Schreibung durch Kindprozesse (git init mit GIT_DIR/GIT_WORK_TREE) und den echten gegencheck-Lauf; ein Double wuerde den Wirkweg nicht fangen",
    zustaendig="ticket-4768 SYS-FIXDIENST-01",
)

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import adapter_puls  # noqa: E402
import gegencheck as gc  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402

MARKE = "KERN-SCHALTER-BEFUND:"
_ID = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
_ORTSVARIABLEN = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR")

MARKE_ZEILE = ("%s Änderung an core.worktree im Laufzeitfenster dieses Laufs (nicht gesetzt → X) — "
               "Reparatur-Vorschlag: git config --file Y --unset core.worktree" % MARKE)

FAKE_CLI = r'''
import json, os, subprocess, sys
cfg = json.load(open(sys.argv[1], encoding="utf-8"))   # Pfad per KS_FAKE_CLI_ARGS (der Adapter reicht fremde Variablen nicht durch)
env = dict(os.environ, GIT_DIR=cfg["gitdir"], GIT_WORK_TREE=cfg["wt"])
subprocess.run(["git", "init", "-q"], cwd=cfg["wt"], env=env, check=True, capture_output=True)
if cfg.get("fehler"):
    import time; time.sleep(120)   # haengt -> Zeit-Notbremse des Adapters schreibt eine FEHLER-Zeile
sys.stdout.reconfigure(encoding="utf-8")
sys.stdout.write(json.dumps({"type": "text", "sessionID": "ses_fake",
                             "part": {"type": "text", "text": "OK"}}) + "\n")
'''


def git(cwd, *args, check=True):
    env = {k: v for k, v in os.environ.items() if k not in _ORTSVARIABLEN}
    p = subprocess.run(["git", *_ID, *args], cwd=str(cwd), capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env, **verborgen_kwargs())
    if check:
        assert p.returncode == 0, (args, p.stdout, p.stderr)
    return p


def test_e2_08_pruef_lauf_marke_im_fehlergrund(tmp_path, monkeypatch):
    """Plan E2 Test 8. Faengt: Nur die `FEHLER`-Zeile im Fehlergrund, die Marke geht verloren."""
    # (1) Einheit: Marke UND FEHLER-Zeile; Marke auch ohne FEHLER-Zeile (hinter vielen Hinweisen)
    stderr = "[S1-1] Hinweis\n" * 500 + MARKE_ZEILE + "\nFEHLER: Adapter kaputt\n"
    grund = gc._adapter_fehler_grund(stderr)
    assert MARKE_ZEILE in grund and "FEHLER: Adapter kaputt" in grund, grund
    ohne_fehler = gc._adapter_fehler_grund("[S1-1] Hinweis\n" * 60000 + MARKE_ZEILE + "\n")
    assert MARKE_ZEILE in ohne_fehler, ohne_fehler[-300:]
    # Absicherung (gruen auf altem Stand): ohne Marke bleibt der Grund wie bisher
    assert gc._adapter_fehler_grund("Hinweis\nFEHLER: eins\nFEHLER (Papier): zwei") == \
        "FEHLER: eins FEHLER (Papier): zwei"
    # (2) durch `run_adapter` (Naht `warte_beobachtet`): `res["error"]` enthaelt beide Zeilen
    monkeypatch.setattr(adapter_puls, "warte_beobachtet",
                        lambda argv, puls, on_tick=None, **kw: (1, "", stderr))
    with contextlib.redirect_stderr(io.StringIO()):
        res = gc.run_adapter("opencode", "x", "prompt.txt", 0)
    assert MARKE_ZEILE in res["error"] and "FEHLER: Adapter kaputt" in res["error"], res["error"]


def _echter_lauf(tmp_path, monkeypatch, fehler):
    """Plan E2 Test 8 (Zusatz): echter `cli_adapter.py run` aus `gegencheck.run_adapter`; Fake-CLI setzt den
    Eintrag im Repo des Arbeitsordners; der Lauf endet mit Exit != 0 und die Marke steht im Fehlergrund."""
    haupt = tmp_path / "fremd"
    git(tmp_path, "init", "-q", "-b", "main", str(haupt))
    rolle = haupt / ".opencode" / "agent"
    rolle.mkdir(parents=True)
    (rolle / (gc.PRUEFER_ROLLE + ".md")).write_text("---\nmode: primary\n---\nRolle\n", encoding="utf-8")
    (haupt / "datei.txt").write_text("eins")
    git(haupt, "add", "-A")
    git(haupt, "commit", "-q", "-m", "start")
    wt = tmp_path / "fremd_wt"
    git(haupt, "worktree", "add", "-q", "-b", "wtzweig", str(wt))
    gitdir = git(wt, "rev-parse", "--absolute-git-dir").stdout.strip()
    fake = tmp_path / "fake_kern_cli.py"
    fake.write_text(FAKE_CLI, encoding="utf-8")
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("pruefe\n", encoding="utf-8")
    heim = tmp_path / "heim"
    heim.mkdir()
    for name in _ORTSVARIABLEN:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("REPO_ROOT", raising=False)
    monkeypatch.setenv("KS_FAKE_CLI", str(fake))
    cfg_datei = tmp_path / "fake_kern_cfg.json"
    cfg_datei.write_text(json.dumps({"gitdir": gitdir, "wt": str(wt), "fehler": fehler}), encoding="utf-8")
    monkeypatch.setenv("KS_FAKE_CLI_ARGS", cfg_datei.as_posix())      # shlex: nur Schraegstriche
    monkeypatch.setenv("PYTHONIOENCODING", "utf-8")
    monkeypatch.setenv("USERPROFILE", str(heim))
    monkeypatch.setenv("HOME", str(heim))
    monkeypatch.chdir(haupt)                      # Adapter-Ziel = Arbeitsordner des Pruef-Laufs
    with contextlib.redirect_stderr(io.StringIO()):
        res = gc.run_adapter("opencode", "fake/x", str(prompt), 6 if fehler else 0)
    assert res["adapter_exit"] != 0, res
    assert MARKE in res["error"], res["error"]
    if fehler:
        assert "FEHLER" in res["error"], res["error"]
    assert git(haupt, "config", "--file", str(haupt / ".git" / "config"), "--get",
               "core.worktree", check=False).stdout.strip(), "kein Selbst-Heilen"
    return res


def test_e2_08_echter_lauf_pruef_adapter_meldet_marke(tmp_path, monkeypatch):
    """Plan E2 Test 8 (Zusatz): echter Lauf, nur Config-Aenderung."""
    _echter_lauf(tmp_path, monkeypatch, False)


def test_e2_08_echter_lauf_config_aenderung_und_fehler_zeile(tmp_path, monkeypatch):
    """Plan E2 Test 8 (kombiniert, Plan Z. 130): Config-Aenderung UND Adapter-FEHLER-Zeile im selben echten
    Lauf; beide stehen im Fehlergrund. Faengt: Marke verdraengt durch die FEHLER-Bevorzugung."""
    _echter_lauf(tmp_path, monkeypatch, True)


def test_e2_08b_warnung_bei_exit_0_sichtbar(monkeypatch):
    """Plan E2 Test 8 („Pruef-Lauf mit gleichzeitigem Adapterfehler“), Nachbesserung Audit. Faengt: Waechter-Warnung
    und Befund-Zeile gehen bei Adapter-Exit 0 verloren (nur `rc != 0` las den stderr). Exit bleibt 0."""
    warn = "WARNUNG (Kern-Wächter): Auflösung gescheitert — rc=128 kaputt"
    stderr = "[S1-1] Hinweis\n" + warn + "\n" + MARKE_ZEILE + "\n"
    envelope = json.dumps(dict(raw_output="OK", meta=dict(returncode=0)))
    monkeypatch.setattr(adapter_puls, "warte_beobachtet",
                        lambda argv, puls, on_tick=None, **kw: (0, envelope, stderr))
    with contextlib.redirect_stderr(io.StringIO()):
        res = gc.run_adapter("opencode", "x", "prompt.txt", 0)
    assert res["adapter_exit"] == 0 and res["error"] == "", res
    assert warn in res["kern_schalter_zeilen"] and MARKE_ZEILE in res["kern_schalter_zeilen"], res
    # Absicherung: ohne Waechter-Zeile kein Feld
    monkeypatch.setattr(adapter_puls, "warte_beobachtet",
                        lambda argv, puls, on_tick=None, **kw: (0, envelope, "[S1-1] Hinweis\n"))
    with contextlib.redirect_stderr(io.StringIO()):
        res = gc.run_adapter("opencode", "x", "prompt.txt", 0)
    assert "kern_schalter_zeilen" not in res, res
