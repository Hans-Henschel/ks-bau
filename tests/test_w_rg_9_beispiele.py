#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Abnahme-Tests W-RG-9 (Schalter "Selbstlauf" abbauen), Beispiele 9, 10.

Vom Nicht-Bauer VOR dem Bau gegen den Vertrag geschrieben
(BAUPLAN_SYS-DECISION-LAYER-01.md, "Beispiele zur Abnahme",
Abschnitt W-RG-9 "Was aus den Stellungs-Regeln wird", "Neuer Ort der Schwellen", Etappe E3;
abgenommener Entwurf plan/_runtime/1415/ENTWURF_W-RG-9_E1.md §5/§6).
Vor dem Bau sind diese Tests rot; geprueft wird Verhalten laut Vertrag.

Vertrag, den der Bau erfuellen muss:
  * Beispiele 2 und 8 (Ticket-Regeln des Einordnungs-Kerns) sind seit RB-E10 (#2916) entfallen.
  * Graph: kein `--bau-go-tor` mehr, Profil `standard` ohne statischen Halt, kein Import
    von `selbstlauf` (Beispiel 9).
  * `python scripts/kontext_fuellstand.py --schwellen --json [--cwd <pfad>]`
    -> {"melden": 50, "halten": 65, "kennung": "<kennung>"}; Melder heissen
    `.opencode/plugins/ks_kontext_melder/index.js` und `.pi/extensions/ks_kontext_melder.js`
    und brauchen weder `selbstlauf.json` noch `scripts/selbstlauf.py` (Beispiel 10).

Audit-Runde 2 (Einwand: nur Quelltext-Pruefung) ergaenzt Lauf-Belege: Beispiel 9 faehrt
`gp.main` mit Fake-CLI im Vorgabe-Profil bis nach dem Bau; Beispiel 10 laedt beide Melder per
`node` aus einer Stamm-Kopie ohne selbstlauf.py/selbstlauf.json.

Lauffaehig:  python -m pytest tests/test_w_rg_9_beispiele.py -q
"""
from __future__ import annotations

import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Beispiel 9 faehrt den Bau-Graphen bis nach dem Bau-Knoten (SQLite-Checkpoint), "
                         "Beispiel 10 startet kontext_fuellstand.py und die Melder in echten Kindprozessen "
                         "(python, node, git init); der Lauf ist das Pruefziel",
    zustaendig="ticket-1415",
)

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SCRIPTS = os.path.join(_REPO_ROOT, "scripts")
sys.path.insert(0, _SCRIPTS)

import graph_prototype_w_graph2 as gp  # noqa: E402

# Zeitgrenze Kindprozess (H6) | Wert 120 s | Quelle: Vorbild tests/test_schlank_w2_landung.py
# (Fake-gh-Helfer timeout=120) | Folge: ein haengender Aufruf wird ein roter Test, kein Haenger.
KIND_ZEITGRENZE_S = 120


# ---------------------------------------------------------------- Beispiel 9

GRAPH_DATEIEN = ("graph_starter.py", "graph_prototype_w_graph2.py")


def _baum(name):
    with open(os.path.join(_SCRIPTS, name), encoding="utf-8") as f:
        return ast.parse(f.read(), filename=name)


@pytest.mark.parametrize("name", GRAPH_DATEIEN)
def test_beispiel_9_graph_kennt_kein_bau_go_tor(name):
    """Kein Schalter-Alias mehr: kein String "--bau-go-tor" (Option oder weitergereichter Aufruf).
    Exakter Vergleich, damit ein Herkunfts-Satz im Docstring nicht zaehlt."""
    funde = [n.lineno for n in ast.walk(_baum(name))
             if isinstance(n, ast.Constant) and n.value == "--bau-go-tor"]
    assert funde == [], "%s nennt --bau-go-tor in Zeile(n) %s" % (name, funde)


def test_beispiel_9_standard_profil_ohne_statischen_halt():
    with open(os.path.join(_REPO_ROOT, "config", "steuer_profil.json"), encoding="utf-8") as f:
        profile = json.load(f)
    assert profile["standard"]["halte_vor"] == []
    assert profile["standard"]["halte_nach"] == []
    vorgaben = [n.value.value for n in ast.walk(_baum("graph_prototype_w_graph2.py"))
                if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)
                and any(isinstance(t, ast.Name) and t.id == "VORGABE_STEUER_PROFIL" for t in n.targets)]
    assert vorgaben == ["standard"]


@pytest.mark.parametrize("name", GRAPH_DATEIEN)
def test_beispiel_9_graph_liest_keine_stellung(name):
    """Der Graph importiert `selbstlauf` nicht und fragt den Pfad von selbstlauf.json nicht ab."""
    importe, pfad_abfragen = [], []
    for n in ast.walk(_baum(name)):
        if isinstance(n, ast.Import):
            importe += [(n.lineno, a.name) for a in n.names if a.name.split(".")[-1] == "selbstlauf"]
        elif isinstance(n, ast.ImportFrom):
            modul = n.module or ""
            if modul.split(".")[-1] == "selbstlauf" or any(a.name == "selbstlauf" for a in n.names):
                importe.append((n.lineno, modul))
        elif isinstance(n, ast.Attribute) and n.attr == "selbstlaufpfad":
            pfad_abfragen.append(n.lineno)
    assert importe == [], "%s importiert selbstlauf: %s" % (name, importe)
    assert pfad_abfragen == [], "%s fragt selbstlaufpfad ab in Zeile(n) %s" % (name, pfad_abfragen)


# Lauf-Beleg zu Beispiel 9 (Audit-Einwand: bisher nur Quelltext). Vorbild:
# tests/test_graph_prototype_w_graph2.py::test_w_rg_9_gespeicherter_lauf_mit_alten_stellungsfeldern_laesst_sich_fortsetzen
# (gp.main mit gefaktem subprocess.run = Fake-CLI an der Systemgrenze, V4).

class _Fertig:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


_GC_GO = json.dumps({
    "native": "claude", "native_key": "claude",
    "findings": [{"cli": "opencode", "model": "m", "adapter_exit": 0, "returncode": 0,
                  "verdict": "GO", "blockers": []},
                 {"cli": "claude", "model": "m2", "adapter_exit": 0, "returncode": 0,
                  "verdict": "GO", "blockers": []}],
    "exit_verdict": "GO",
})


@pytest.fixture
def graph_welt(monkeypatch, tmp_path):
    """Wegwerf-Hauptordner (mit ALTER selbstlauf.json `"standard": "aus"`) und ein Checkpoint-Ort
    im Worktree. Abweichung von tmp_path (H5 bleibt gewahrt): `_checkpoint_db_pfad` laesst die
    Datenbank nur unter REPO_ROOT zu; `_runtime/` ist git-ignoriert (Vorbild `wt_tmp`)."""
    haupt = tmp_path / "haupt"
    haupt.mkdir()
    # Alte Stellungs-Datei: der Graph darf sie nicht lesen, sie darf nichts anhalten.
    (haupt / "selbstlauf.json").write_text(json.dumps({"standard": "aus", "sets": {
        "set-" "r-10": "aus"}}), encoding="utf-8")
    monkeypatch.setattr(gp, "DEFAULT_MAIN_ROOT", str(haupt))
    # Getrenntes Papier seit B'7.3c: Plan bleibt in dieser Wegwerf-Testwelt im eigenen Runtime-Baum.
    monkeypatch.setenv("KS_PAPIER_ROOT", str(_REPO_ROOT))
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")
    basis = Path(_REPO_ROOT) / "_runtime" / "_pytest"
    basis.mkdir(parents=True, exist_ok=True)
    cp = Path(tempfile.mkdtemp(dir=str(basis)))
    (cp / "selbstlauf.json").write_text(json.dumps({"standard": "aus"}), encoding="utf-8")
    try:
        yield haupt, cp
    finally:
        shutil.rmtree(cp, ignore_errors=True)


def _graph_argv(cp, welle_id):
    """Vorgabe-Profil: bewusst OHNE --steuer-profil. `--vorfeld-tor aus` = Teil ab `bau`
    (die Plan-Pruefung ist gelaufen, Gegebenheit von Beispiel 9)."""
    # #5342: der Lauf geht bis zur Station `pruefung`, die jetzt ein gebundenes
    # Plan-Papier verlangt. Wegwerf-Papier im Checkpoint-Ordner (unter `_runtime/`,
    # git-ignoriert), Pfad repo-relativ — der Fingerabdruck nimmt nur relative an.
    plan = cp / "plan_papier.md"
    if not plan.exists():
        plan.write_text("# Plan (Wegwerf, Testdaten)\n", encoding="utf-8")
    plan_rel = os.path.relpath(str(plan), str(gp.REPO_ROOT)).replace("\\", "/")
    return [
        "--welle-id", welle_id, "--set-id", "set-" "r-10",
        "--vorfeld-tor", "aus", "--build-cli", "opencode", "--build-model", "m",
        "--plan-docs", plan_rel,
        "--build-task-file", "t.md", "--build-out-dir", "out",
        "--test-path", "tests/some_test.py", "--native", "claude", "--prompt-file", "p.md",
        "--eskalation", "off",
        "--checkpoint-db", str(cp / "cp.sqlite"), "--state-out", str(cp / "zustand.json"),
    ]


def test_beispiel_9_graph_lauf_baut_ohne_frage_trotz_alter_stellung_aus(graph_welt, capsys):
    haupt, cp = graph_welt
    aufrufe = []

    def fake_cli(cmd, *a, **k):
        aufrufe.append([os.path.basename(str(c)) for c in cmd])
        if str(gp.GEGENCHECK_SCRIPT) in [str(c) for c in cmd]:
            return _Fertig(0, _GC_GO)
        return _Fertig(0, "ok")

    with patch.object(subprocess, "run", side_effect=fake_cli):
        rc = gp.main(_graph_argv(cp, "TEST-wrg9-b9-lauf"))
    ausgabe = capsys.readouterr().out
    zustand = json.loads((cp / "zustand.json").read_text(encoding="utf-8"))

    assert rc == 0, ausgabe
    assert zustand["build_returncode"] == 0
    # Kein Halt vor dem Bau: weder Profil-Halt noch Antwort-Halt noch Go-Sperre.
    assert zustand["steuer_profil_name"] == "standard"
    assert zustand["steuer_profil_halt_vor"] == []
    assert not zustand.get("statisch_halt_vor")
    assert not zustand.get("__interrupt__")
    assert zustand.get("bau_go_block_grund") is None
    assert zustand.get("abbruch_grund") is None
    assert "[PROFIL-HALT]" not in ausgabe and "[ANTWORT-HALT]" not in ausgabe
    # Der erste Kindprozess ist der Bau selbst; davor fragt niemand.
    assert aufrufe and aufrufe[0][1] == "build.py", aufrufe
    # Die alte Stellungs-Datei liegt unveraendert da (nicht gelesen-und-umgeschrieben).
    assert json.loads((haupt / "selbstlauf.json").read_text(encoding="utf-8"))["standard"] == "aus"


def test_beispiel_9_kein_weg_eine_stellung_aus_zu_setzen(graph_welt, capsys):
    """Der alte Schalter `--bau-go-tor scharf` ist kein Aufruf mehr: argparse lehnt ihn ab
    (Exit 2), bevor ein Kindprozess startet."""
    _haupt, cp = graph_welt
    aufrufe = []
    with patch.object(subprocess, "run", side_effect=lambda *a, **k: aufrufe.append(a) or _Fertig()):
        with pytest.raises(SystemExit) as abbruch:
            gp.main(_graph_argv(cp, "TEST-wrg9-b9-tor") + ["--bau-go-tor", "scharf"])
    assert abbruch.value.code == 2
    assert "--bau-go-tor" in capsys.readouterr().err
    assert aufrufe == []


# ---------------------------------------------------------------- Beispiel 10

# Laeuft im Kindprozess: sperrt jedes Oeffnen von selbstlauf.py/.json (auch .pyc) und den Import
# des Moduls `selbstlauf`, haelt Verstoesse in einer Datei fest und startet dann
# scripts/kontext_fuellstand.py als __main__ mit den Argumenten.
SPERR_HUELLE = r'''
import json, os, re, runpy, sys
protokoll, skript = sys.argv[1], sys.argv[2]
verstoesse = []
_NAME = re.compile(r"^selbstlauf\.(?:py|json|cpython-\d+\.pyc)$", re.IGNORECASE)

def _wache(ereignis, args):
    if ereignis == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
        pfad = os.fsdecode(args[0])
        if _NAME.match(os.path.basename(pfad)):
            verstoesse.append(pfad)
            raise PermissionError("W-RG-9-Test: gesperrt " + pfad)

class _KeinSelbstlauf:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[-1] == "selbstlauf":
            verstoesse.append("import " + name)
            raise ImportError("W-RG-9-Test: Import gesperrt " + name)
        return None

sys.addaudithook(_wache)
sys.meta_path.insert(0, _KeinSelbstlauf())
sys.path[0] = os.path.dirname(skript)
sys.argv = [skript] + sys.argv[3:]
code = 0
try:
    runpy.run_path(skript, run_name="__main__")
except SystemExit as e:
    code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
finally:
    with open(protokoll, "w", encoding="utf-8") as f:
        json.dump(verstoesse, f)
sys.exit(code)
'''


def test_beispiel_10_schwellen_ohne_selbstlauf(tmp_path):
    """`kontext_fuellstand.py --schwellen --json --cwd` liefert 50/65 und die Kennung,
    ohne `scripts/selbstlauf.py` oder `selbstlauf.json` zu oeffnen oder zu importieren."""
    # Kennung aus einem Ticket-Ordner-Pfad unter dem Ticket-Dach des Bau-Systems (reine
    # Pfad-Auswertung, der Ordner muss nicht existieren): `<Hauptordner>.worktrees/8802`.
    # Seit Systemort-Trennung ist DEFAULT_MAIN_ROOT nicht zwingend das Ticket-Dach.
    # Explizites Wegwerf-Dach prueft weiterhin die echte Kennungsauswertung.
    dach = tmp_path / "haupt.worktrees"
    ort = dach / "8802"
    huelle = tmp_path / "sperr_huelle.py"
    huelle.write_text(SPERR_HUELLE, encoding="utf-8")
    protokoll = tmp_path / "verstoesse.json"
    env = dict(os.environ, KS_TICKET_WORKTREES=str(dach))
    lauf = subprocess.run(
        [sys.executable, str(huelle), str(protokoll),
         os.path.join(_SCRIPTS, "kontext_fuellstand.py"),
         "--schwellen", "--json", "--cwd", str(ort)],
        cwd=_REPO_ROOT, env=env, stdin=subprocess.DEVNULL, capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=KIND_ZEITGRENZE_S,
    )
    verstoesse = json.loads(protokoll.read_text(encoding="utf-8"))
    assert verstoesse == []
    assert lauf.returncode == 0, lauf.stderr
    assert json.loads(lauf.stdout) == {"melden": 50, "halten": 65, "kennung": "ticket-8802"}


# OpenCode 2 (#575): Plugin liegt unter V2 als Verzeichnis .opencode/plugins/ks_kontext_melder/index.js; der Parameter [.opencode\\plugins\\ks_kontext_melder.js] entfaellt (umbenannt).
MELDER = (
    os.path.join(".opencode", "plugins", "ks_kontext_melder", "index.js"),
    os.path.join(".pi", "extensions", "ks_kontext_melder.js"),
)
ALTE_MELDER = (
    os.path.join(".opencode", "plugins", "ks_selbstlauf_melder.js"),
    os.path.join(".pi", "extensions", "ks_selbstlauf_melder.js"),
)


@pytest.mark.parametrize("rel", MELDER)
def test_beispiel_10_melder_ohne_selbstlauf_quelle(rel):
    with open(os.path.join(_REPO_ROOT, rel), encoding="utf-8") as f:
        text = f.read()
    assert "selbstlauf.py" not in text
    assert "selbstlauf.json" not in text
    assert "kontext_fuellstand.py" in text
    assert "--schwellen" in text
    # Abweichung (#4033, E7, T7.3): die Anweisung wandert aus dem Plugin in `nachzug.py` (eine Textquelle); die
    # feste Halte-Zeile nennt nur noch die Messung und "Schwelle erreicht".
    assert "Schwelle erreicht" in text
    assert "naechstmoeglichen Etappe" not in text


# Lauf-Beleg zu Beispiel 10 (Audit-Einwand: bisher nur Text-Suche im Plugin). Der Melder wird per
# `node` aus einer Kopie des Repo-Stamms geladen, die NUR die Dateien traegt, die der Weg zu
# `kontext_fuellstand.py --schwellen` braucht — weder `scripts/selbstlauf.py` noch `selbstlauf.json`.
# Vorbilder: tests/test_oc_kontext_melder.py (OC-Hooks), tests/test_pi_sitzung.py (Pi-Erweiterung).
NODE = "node"

_STAMM_DATEIEN = (
    "AGENTS.md",
    os.path.join("scripts", "kontext_fuellstand.py"),
    os.path.join("scripts", "ks_paths.py"),
    os.path.join("scripts", "set_schalter.py"),
    os.path.join("scripts", "wurzeln.py"),
    os.path.join("scripts", "code_root.py"),
    os.path.join("scripts", "hooks", "checks", "__init__.py"),
    os.path.join("scripts", "hooks", "checks", "mainfolder.py"),
) + MELDER + (os.path.join('.opencode', 'lib', 'events.js'),)


def _stamm_kopie(tmp_path):
    """Kopie des Repo-Stamms unter `haupt.worktrees/8802` (Kennung `ticket-8802` aus dem Ticket-Dach wie
    test_beispiel_10_schwellen_ohne_selbstlauf). `git init`: wurzeln.py findet seinen Ort ueber Git."""
    # Ticket-Ordner `<haupt>.worktrees/8802`; der Hauptordner `haupt` ist ueber die Vermerk-Datei
    # im Git-Ordner benannt (wie bei der Pruef-Kopie), damit das Ticket-Dach unter tmp_path liegt.
    haupt = tmp_path / "haupt"
    haupt.mkdir()
    stamm = tmp_path / "haupt.worktrees" / "8802"
    for rel in _STAMM_DATEIEN:
        ziel = stamm / rel
        ziel.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(os.path.join(_REPO_ROOT, rel), ziel)
    (stamm / "agents").mkdir()                       # Stamm-Marke von code_root.repo_root
    (stamm / "package.json").write_text('{"type":"module"}', encoding="utf-8")
    init = subprocess.run(["git", "init", "-q", str(stamm)], stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=KIND_ZEITGRENZE_S)
    assert init.returncode == 0, init.stderr
    (stamm / ".git" / "ks_hauptordner").write_text(str(haupt).replace("\\", "/") + "\n",
                                                           encoding="utf-8")
    gefunden = [str(p) for p in stamm.rglob("selbstlauf*")]
    assert gefunden == [], gefunden
    # Das Git-Merkmal allein ueberstimmt KS_SYSTEM_ORT nicht; Test-Dach explizit setzen.
    env = dict(os.environ, KS_SELBSTLAUF_MELDER_CACHE_MS="0",
               KS_TICKET_WORKTREES=str(stamm.parent))
    env['KS_TEST_V2_FIXTURE'] = __import__('pathlib').Path(_REPO_ROOT, 'tests/oc_v2_fixture.mjs').as_uri()
    for still in ("KS_OC_SITZUNG_ART", "KS_SELBSTLAUF_STILL"):
        env.pop(still, None)
    env["PATH"] = os.path.dirname(sys.executable) + os.pathsep + env.get("PATH", "")  # Melder rufen `python`
    return stamm, env


def _node_lauf(stamm, env, code):
    from _werkzeug_probe import skip_ohne_werkzeug
    skip_ohne_werkzeug(NODE)
    treiber = stamm / "treiber.mjs"
    treiber.write_text(code, encoding="utf-8")
    lauf = subprocess.run([NODE, str(treiber), str(stamm)], cwd=str(stamm), env=env,
                          stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=KIND_ZEITGRENZE_S)
    assert lauf.returncode == 0, lauf.stderr
    return json.loads(lauf.stdout.strip().splitlines()[-1])


_TREIBER_OC = r"""
const stamm = process.argv[2];
const url = "file:///" + (stamm + "/.opencode/plugins/ks_kontext_melder/index.js").replace(/\\/g, "/");
const { default: plugin } = await import(url);
const { fixtureFactory } = await import(process.env.KS_TEST_V2_FIXTURE);
const h = await fixtureFactory(plugin)({ directory: stamm, worktree: stamm });
await h.event({ event: { type: "message.part.updated", properties: { part: {
  type: "step-finish", sessionID: "s66",
  tokens: { input: 560, output: 0, reasoning: 0, cache: { read: 100, write: 0 } } } } } });
const out = { system: [] };
await h["experimental.chat.system.transform"]({ sessionID: "s66", model: { limit: { context: 1000 } } }, out);
console.log(JSON.stringify(out.system));
"""

_TREIBER_PI = r"""
const stamm = process.argv[2];
const url = "file:///" + (stamm + "/.pi/extensions/ks_kontext_melder.js").replace(/\\/g, "/");
const mod = await import(url);
const handler = {};
mod.default({ registerTool() {}, on(name, fn) { handler[name] = fn; } });
const ctx = { cwd: stamm, getContextUsage: () => ({ contextWindow: 1000, tokens: 650 }) };
const r = await handler.context({ messages: [{ role: "user", content: "hallo" }] }, ctx);
console.log(JSON.stringify(r ? r.messages.slice(1).map((m) => m.content) : null));
"""


def test_beispiel_10_oc_melder_lauf_66_prozent_halte_zeile_ohne_selbstlauf(tmp_path):
    stamm, env = _stamm_kopie(tmp_path)
    zeilen = _node_lauf(stamm, env, _TREIBER_OC)
    # Abweichung (#4033, E7, T7.3): feste Zeile ohne Anweisung (die kommt aus nachzug.py).
    assert zeilen == ["Kontext ticket-8802: 660 von 1000 (66 %) - Schwelle erreicht"], zeilen


def test_beispiel_10_pi_melder_lauf_65_prozent_halte_zeile_ohne_selbstlauf(tmp_path):
    stamm, env = _stamm_kopie(tmp_path)
    zeilen = _node_lauf(stamm, env, _TREIBER_PI)
    # Abweichung (#4033, E7, T7.3): feste Zeile ohne Anweisung (die kommt aus nachzug.py).
    assert zeilen == ["Kontext ticket-8802: 650 von 1000 (65 %) - Schwelle erreicht"], zeilen


@pytest.mark.parametrize("rel", ALTE_MELDER)
def test_beispiel_10_alter_melder_umbenannt(rel):
    """Umbenennung per git mv (Entwurf §5): der alte Name existiert nicht mehr neben dem neuen."""
    assert not os.path.exists(os.path.join(_REPO_ROOT, rel))
