#!/usr/bin/env python3
"""Tests fuer S1-2 (SYS-BAUSYSTEM-01): das Ziel-Verzeichnis an Bau und Graph.

Zwei Zusagen, und die zweite ist die wichtigere:

  1. `build.py` und der Ablauf-Graph reichen das ARBEITS-Verzeichnis als
     Parameter durch, statt es nur im Prompt zu nennen.
  2. **Ohne den Schalter aendert sich nichts** — kein `cwd`, kein zusaetzliches
     Argument, byte-gleich zum Stand davor.

Dazu die Trennung, die der Wurzel-Vertrag verlangt: `REPO_ROOT` bleibt die
STEUER-Wurzel (dort liegen die Skripte, dort haengt die E5-Haertung dran), die
neue Arbeits-Wurzel ist das WERKSTUECK.
"""
import sys
import types
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))

import build as b  # noqa: E402
import graph_prototype_w_graph2 as g  # noqa: E402


@pytest.fixture
def baum(tmp_path):
    d = tmp_path / "werkstueck"
    d.mkdir()
    return str(d).replace("\\", "/")


# --- build.py: Durchreichung ----------------------------------------------

def _argv_von_run_adapter(monkeypatch, **kwargs):
    gesehen = {}

    def fake_warte(argv, puls_datei=None, **kw):
        gesehen["argv"] = argv
        raise RuntimeError("hier reicht der Blick aufs argv")

    monkeypatch.setattr(b.adapter_puls, "warte_beobachtet", fake_warte)
    try:
        b.run_adapter("opencode", "m", "prompt.txt", 0, **kwargs)
    except Exception:
        pass
    return gesehen.get("argv") or []


def test_ohne_wurzeln_bleibt_das_argv_unveraendert(monkeypatch):
    argv = _argv_von_run_adapter(monkeypatch)
    assert "--workspace-root" not in argv
    assert "--control-root" not in argv


def test_workspace_root_wird_durchgereicht(monkeypatch, baum):
    argv = _argv_von_run_adapter(monkeypatch, workspace_root=baum)
    assert argv[argv.index("--workspace-root") + 1] == baum


def test_control_root_wird_durchgereicht(monkeypatch, baum):
    argv = _argv_von_run_adapter(monkeypatch, control_root=baum)
    assert argv[argv.index("--control-root") + 1] == baum


def test_alt_aufrufer_ohne_die_neuen_felder_laeuft_weiter(monkeypatch, tmp_path):
    """`_cmd_build_inner` greift die Felder per `getattr` — ein `args`-Objekt
    ohne sie darf nicht brechen (WFB-NAHT-01: neue Parameter freiwillig)."""
    gesehen = {}

    def fake_run_adapter(cli, model, prompt_file, timeout, effort=None, **kw):
        gesehen.update(kw)
        return {"cli": cli, "model": model, "adapter_exit": 0, "raw_output": "",
                "returncode": 0, "error": None, "abbruch_grund": None,
                "abbruch_beleg": "", "run_status": "ok", "zustand": "arbeitet"}

    monkeypatch.setattr(b, "run_adapter", fake_run_adapter)
    args = types.SimpleNamespace(cli="opencode", model="m", timeout=0,
                                 effort=None, out_dir=str(tmp_path))
    b._cmd_build_inner(args, "Bau etwas.", tmp_path, None, None, None)
    assert "workspace_root" not in gesehen
    assert "control_root" not in gesehen


def test_gesetzte_felder_erreichen_run_adapter(monkeypatch, tmp_path, baum):
    gesehen = {}

    def fake_run_adapter(cli, model, prompt_file, timeout, effort=None, **kw):
        gesehen.update(kw)
        return {"cli": cli, "model": model, "adapter_exit": 0, "raw_output": "",
                "returncode": 0, "error": None, "abbruch_grund": None,
                "abbruch_beleg": "", "run_status": "ok", "zustand": "arbeitet"}

    monkeypatch.setattr(b, "run_adapter", fake_run_adapter)
    args = types.SimpleNamespace(cli="opencode", model="m", timeout=0,
                                 effort=None, out_dir=str(tmp_path),
                                 workspace_root=baum, control_root=baum)
    b._cmd_build_inner(args, "Bau etwas.", tmp_path, None, None, None)
    assert gesehen["workspace_root"] == baum
    assert gesehen["control_root"] == baum


# --- Graph: Steuer-Wurzel bleibt, Arbeits-Wurzel kommt dazu ---------------

def test_arbeits_wurzel_vorgabe_ist_die_steuer_wurzel():
    assert g.arbeits_wurzel({}) == str(g.REPO_ROOT)


def test_arbeits_wurzel_nimmt_den_gesetzten_wert(baum):
    assert g.arbeits_wurzel({"workspace_root": baum}) == baum


def test_steuer_wurzel_bleibt_datei_verankert():
    """`REPO_ROOT` darf sich NICHT nach dem Zustand richten — an ihm haengt die
    E5-Haertung (`--worktree-root` blockt bei Abweichung)."""
    assert g.REPO_ROOT == Path(g.__file__).resolve().parent.parent
    quelle = (_REPO / "scripts" / "graph_prototype_w_graph2.py").read_text(
        encoding="utf-8")
    assert "REPO_ROOT = Path(__file__).resolve().parent.parent" in quelle


# --- Uebernahme-Tor: gestempelt wird das Werkstueck ------------------------

def test_uebernahme_tor_stempelt_den_arbeits_baum(baum, tmp_path):
    """Ohne die Trennung stempelte der Lauf den Commit des BAU-SYSTEMS als
    Beleg fuer den Test eines fremden Baums."""
    (Path(baum) / "tests").mkdir()
    (Path(baum) / "tests" / "test_x.py").write_text("def test_x(): pass",
                                                    encoding="utf-8")
    state = {"build_out_dir": baum, "test_path": "tests",
             "workspace_root": baum}
    grund = g.e4_uebernahme_pruefen(state, cwd=baum)
    assert grund is None, grund


def test_uebernahme_tor_blockt_wenn_der_arbeits_baum_woanders_liegt(baum,
                                                                    tmp_path):
    anderer = tmp_path / "anderer_baum"
    (anderer / "tests").mkdir(parents=True)
    (anderer / "tests" / "test_x.py").write_text("def test_x(): pass",
                                                 encoding="utf-8")
    state = {"build_out_dir": baum, "test_path": "tests",
             "workspace_root": str(anderer)}
    grund = g.e4_uebernahme_pruefen(state, cwd=baum)
    assert grund is not None
    assert "gestempelt" in grund or "Stempel" in grund


def test_ohne_workspace_root_gilt_weiter_die_steuer_wurzel(tmp_path):
    """Alt-Zustand ohne das Feld: das Tor vergleicht wie vor dieser Welle."""
    state = {"build_out_dir": str(g.REPO_ROOT), "test_path": "tests"}
    grund = g.e4_uebernahme_pruefen(state, cwd=str(g.REPO_ROOT))
    assert grund is None, grund


# --- test_node: pytest steht im Werkstueck --------------------------------

def _fake_run(gesehen):
    class Ergebnis:
        returncode = 0
        stdout = "1 passed"
        stderr = ""

    def run(cmd, **kwargs):
        gesehen["cmd"] = cmd
        gesehen.update(kwargs)
        return Ergebnis()
    return run


def test_test_node_ohne_workspace_root_gibt_kein_cwd_mit(monkeypatch, tmp_path):
    gesehen = {}
    monkeypatch.setattr(g.subprocess, "run", _fake_run(gesehen))
    monkeypatch.setattr(g, "_current_head_sha", lambda p: "abc")
    monkeypatch.setattr(g, "_require_test_welle", lambda *a, **k: None)
    g.test_node({"welle_id": "TEST-S12", "test_path": "tests"})
    assert "cwd" not in gesehen


def test_test_node_mit_workspace_root_laeuft_dort(monkeypatch, baum):
    gesehen = {}
    monkeypatch.setattr(g.subprocess, "run", _fake_run(gesehen))
    monkeypatch.setattr(g, "_current_head_sha", lambda p: "abc")
    monkeypatch.setattr(g, "_require_test_welle", lambda *a, **k: None)
    g.test_node({"welle_id": "TEST-S12", "test_path": "tests",
                 "workspace_root": baum})
    assert gesehen["cwd"] == baum


def test_test_node_stempelt_den_arbeits_baum(monkeypatch, baum):
    gesehen = {}
    gestempelt = {}
    monkeypatch.setattr(g.subprocess, "run", _fake_run(gesehen))
    monkeypatch.setattr(g, "_require_test_welle", lambda *a, **k: None)

    def fake_sha(pfad):
        gestempelt["pfad"] = str(pfad)
        return "abc"

    monkeypatch.setattr(g, "_current_head_sha", fake_sha)
    g.test_node({"welle_id": "TEST-S12", "test_path": "tests",
                 "workspace_root": baum})
    assert gestempelt["pfad"] == baum


# --- build_node: die Wurzeln reisen mit -----------------------------------

def test_build_node_ohne_workspace_root_unveraendert(monkeypatch, tmp_path):
    gesehen = {}
    monkeypatch.setattr(g.subprocess, "run", _fake_run(gesehen))
    g.build_node({"build_cli": "opencode", "build_model": "m",
                  "build_task_file": "t.md", "build_out_dir": str(tmp_path),
                  "welle_id": "TEST-S12", "set_id": "ticket-9001"})
    assert "--workspace-root" not in gesehen["cmd"]


def test_ausdruecklicher_arbeitsbaum_gleich_der_steuer_wurzel(monkeypatch,
                                                              tmp_path):
    """Wer die Steuer-Wurzel ausdruecklich angibt, meint sie auch — dann
    reisen die Schalter mit, obwohl der Wert derselbe ist."""
    gesehen = {}
    monkeypatch.setattr(g.subprocess, "run", _fake_run(gesehen))
    g.build_node({"build_cli": "opencode", "build_model": "m",
                  "build_task_file": "t.md", "build_out_dir": str(tmp_path),
                  "welle_id": "TEST-S12", "set_id": "ticket-9001",
                  "workspace_root": str(g.REPO_ROOT)})
    assert "--workspace-root" in gesehen["cmd"]


@pytest.mark.parametrize("leer", ["", "   "])
def test_ausdruecklich_leerer_arbeitsbaum_ist_ein_fehler(leer):
    """Audit-Runde 2: ein leerer Wert ging still als 'nicht angegeben' durch —
    der Lauf arbeitete dann im Steuerbaum und konnte gruen enden, waehrend der
    Adapter denselben Wert laut abgelehnt haette."""
    with pytest.raises(ValueError) as exc:
        g.arbeits_wurzel({"workspace_root": leer})
    assert "leer" in str(exc.value)


@pytest.mark.parametrize("leer", ["", "   "])
def test_build_node_schluckt_den_leeren_wert_nicht(leer, monkeypatch, tmp_path):
    """Audit-Runde 3, beide Pruefer unabhaengig: `build_node` fragte den
    Zustand mit einem Wahrheitswert ab — der Bau lief still im Steuerbaum, und
    erst ein spaeteres Tor brach ab. Jetzt fragt es denselben Griff wie alle."""
    monkeypatch.setattr(g.subprocess, "run", lambda *a, **k: pytest.fail(
        "gebaut, obwohl die Wurzel-Angabe unbrauchbar war"))
    with pytest.raises(g.WurzelAngabeFehler):
        g.build_node({"build_cli": "opencode", "build_model": "m",
                      "build_task_file": "t.md",
                      "build_out_dir": str(tmp_path),
                      "welle_id": "TEST-S12", "set_id": "ticket-9001",
                      "workspace_root": leer})


def test_run_bricht_frueh_und_lesbar_ab(monkeypatch, capsys):
    """Audit-Runde 3 (`deepseek-v4-flash`): ein roher Fehler mitten im Lauf
    zerstoerte den sauberen Block-Weg — er flog in `run()` ein zweites Mal und
    ueberschrieb die lesbare Meldung mit einem Traceback. Jetzt wird die
    Angabe EINMAL am Anfang geprueft."""
    monkeypatch.setattr(g, "build_graph", lambda *a, **k: pytest.fail(
        "Graph gebaut, obwohl die Wurzel-Angabe unbrauchbar war"))
    ergebnis = g.run({"welle_id": "TEST-S12", "workspace_root": "   "})
    assert "leer" in ergebnis["invarianten_block_grund"]
    assert "[WURZEL]" in capsys.readouterr().err


def test_herkunft_unterscheidet_vorgabe_von_genannt():
    wert, ausdruecklich = g.arbeits_wurzel_mit_herkunft({})
    assert (wert, ausdruecklich) == (str(g.REPO_ROOT), False)
    wert, ausdruecklich = g.arbeits_wurzel_mit_herkunft(
        {"workspace_root": str(g.REPO_ROOT)})
    assert (wert, ausdruecklich) == (str(g.REPO_ROOT), True)


@pytest.mark.parametrize("feld", ["workspace_root", "control_root"])
def test_build_lehnt_leere_wurzel_ab_statt_sie_zu_schlucken(feld, monkeypatch,
                                                            tmp_path, capsys):
    monkeypatch.setattr(b, "run_adapter", lambda *a, **k: pytest.fail(
        "gesendet, obwohl die Wurzel leer war"))
    args = types.SimpleNamespace(cli="opencode", model="m", timeout=0,
                                 effort=None, out_dir=str(tmp_path))
    setattr(args, feld, "   ")
    rc = b._cmd_build_inner(args, "Bau etwas.", tmp_path, None, None, None)
    assert rc == b.EX_PATH
    assert feld.replace("_", "-") in capsys.readouterr().err


# --- die Integrationswege, die der Audit vermisst hat ---------------------

def test_main_ohne_schalter_setzt_die_vorgabe_nicht_in_den_zustand():
    """Audit-Befund 1: schrieb `main()` die Vorgabe in den Zustand, war
    'nicht angegeben' nicht mehr von 'ausdruecklich gesetzt' zu unterscheiden —
    und `build_node` haengte die Schalter bei JEDEM Lauf an."""
    quelle = (_REPO / "scripts" / "graph_prototype_w_graph2.py").read_text(
        encoding="utf-8")
    assert '"workspace_root": args.workspace_root,' in quelle
    assert '"workspace_root": args.workspace_root or str(REPO_ROOT)' not in quelle


def test_uebernahme_node_misst_den_ort_an_dem_pytest_laufen_wird(monkeypatch,
                                                                 baum):
    """Audit-Befund 3: der produktive Aufruf gab kein `cwd` mit — das Tor mass
    das Verzeichnis des Graphen und blockte einen fremden Arbeits-Baum zu
    Unrecht."""
    (Path(baum) / "tests").mkdir()
    (Path(baum) / "tests" / "test_x.py").write_text("def test_x(): pass",
                                                    encoding="utf-8")
    monkeypatch.setattr(g, "_require_test_welle", lambda *a, **k: None)
    ergebnis = g.uebernahme_node({
        "welle_id": "TEST-S12", "uebernahme_tor_scharf": True,
        "build_out_dir": baum, "test_path": "tests", "workspace_root": baum})
    assert ergebnis == {}, ergebnis.get("uebernahme_block_grund")


def test_uebernahme_node_ohne_workspace_root_wie_bisher(monkeypatch):
    """Gegenprobe: Alt-Lauf ohne das Feld vergleicht gegen die Steuer-Wurzel."""
    monkeypatch.setattr(g, "_require_test_welle", lambda *a, **k: None)
    ergebnis = g.uebernahme_node({
        "welle_id": "TEST-S12", "uebernahme_tor_scharf": True,
        "build_out_dir": str(g.REPO_ROOT), "test_path": "tests"})
    assert ergebnis == {}, ergebnis.get("uebernahme_block_grund")


def test_test_frische_wird_am_arbeits_baum_geprueft(monkeypatch, baum):
    """Audit-Befund 2: gestempelt wurde der Arbeits-Baum, verglichen die
    Steuer-Wurzel — die Frische-Pruefung sah aufs falsche Repository."""
    gefragt = {}

    def fake_sha(pfad):
        gefragt["pfad"] = str(pfad)
        return "sha-arbeit"

    monkeypatch.setattr(g, "_current_head_sha", fake_sha)
    ok, _grund = g._check_test_gate({
        "test_returncode": 0, "test_commit_sha": "sha-arbeit",
        "workspace_root": baum})
    assert gefragt["pfad"] == baum
    assert ok


def test_sauber_check_sieht_in_den_arbeits_baum(monkeypatch, baum):
    """Audit-Befund 4: ein verschmutzter fremder Arbeits-Baum kam sonst durch
    das scharfe Plan-Tor, weil `git status` im Steuerbaum lief."""
    gesehen = {}

    class Ergebnis:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(cmd, **kwargs):
        if cmd[:2] == ["git", "status"]:
            gesehen["cwd"] = kwargs.get("cwd")
        return Ergebnis()

    monkeypatch.setattr(g.subprocess, "run", fake_run)
    monkeypatch.setattr(g, "_require_test_welle", lambda *a, **k: None)
    try:
        g.plan_node({"welle_id": "TEST-S12", "plan_tor_scharf": True,
                     "workspace_root": baum, "build_task_file": "t.md"})
    except Exception:
        pass                                  # spaetere Tor-Teile sind hier egal
    assert gesehen.get("cwd") == baum


def test_build_node_reicht_beide_wurzeln_durch(monkeypatch, tmp_path, baum):
    gesehen = {}
    monkeypatch.setattr(g.subprocess, "run", _fake_run(gesehen))
    g.build_node({"build_cli": "opencode", "build_model": "m",
                  "build_task_file": "t.md", "build_out_dir": str(tmp_path),
                  "welle_id": "TEST-S12", "set_id": "ticket-9001",
                  "workspace_root": baum})
    cmd = gesehen["cmd"]
    assert cmd[cmd.index("--workspace-root") + 1] == baum
    # Der Steuerbaum ist HIER bekannt: der Ort, aus dem der Graph laeuft.
    assert cmd[cmd.index("--control-root") + 1] == str(g.REPO_ROOT)
