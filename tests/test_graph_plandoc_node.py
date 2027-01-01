"""Tests fuer den Plan-Schreib-Knoten `plandoc_node` (W-GRAPH-B7, Karte W-b7).

`subprocess.run` wird ersetzt (kein echter build.py-, Modell- oder Pruefer-
Lauf); jede Schreibung geht nach `tmp_path`.
"""

import subprocess
import sys
import types
from pathlib import Path
from unittest.mock import patch

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="importiert test_graph_prototype_w_graph2 und faehrt den echten Graph mit Checkpoint-DB und git im Wegwerf-Ordner; die Beispiele pruefen genau diese Prozessgrenze, eine Attrappe wuerde sie nicht belegen",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)
from langgraph.graph import END

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import graph_prototype_w_graph2 as gp  # noqa: E402
import gate_vorflug  # noqa: E402
import papier_pfade  # noqa: E402
from _pruef_ticket import pruef_ticket_attrappe  # noqa: E402  (#3187 W5)
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

PLAN_REL = _REL_VORHABEN + "/bau-system/1500-t/KONZEPT_PLANDOC_TEST.md"
VOLLES_KONZEPT = "# Titel\n\n## Vision-Anker\nText\n"
OHNE_MARKER = "# Titel\n\nNur ein Absatz, kein Pflicht-Marker.\n"


class FakeCompletedProcess:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


@pytest.fixture(autouse=True)
def _kein_echter_hauptordner(tmp_path_factory, monkeypatch):
    root = tmp_path_factory.mktemp("wegwurf-hauptordner")
    monkeypatch.setattr(gp, "DEFAULT_MAIN_ROOT", str(root))
    return str(root)


@pytest.fixture
def form_nur_marker(monkeypatch):
    """Form-Seam: echte Typ-Entscheidung + echte Pflicht-Marker, aber der
    Ziel-Faden-Teil (fragt `git` in einem Wegwerf-Ordner) ist ausgeblendet."""
    gv = types.SimpleNamespace(
        doc_form_pflicht_defekte=gate_vorflug.doc_form_pflicht_defekte,
        zielfaden_tor_defekte=lambda typ, text, pfad: ([], None),
    )
    monkeypatch.setattr(gp, "_plandoc_form_module",
                        lambda: (papier_pfade, gv))


def _state(tmp_path, **over):
    auftrag = tmp_path / "plan_auftrag.md"
    auftrag.write_text("Schreibe den Plan.\n", encoding="utf-8")
    st = {
        "welle_id": "TEST-plandoc",
        "set_id": "ticket-9010",
        "build_cli": "opencode",
        "build_model": "some-model",
        "plan_auftrag": str(auftrag),
        "vorfeld_tor_scharf": True,
        "bau_go_tor_scharf": True,
        "produktiv": False,
        "workspace_root": str(tmp_path),
        "plan_docs": [PLAN_REL],
        "plandoc_block_grund": None,
        "plan_block_grund": None,
    }
    st.update(over)
    return st


def _plan_pfad(tmp_path):
    return tmp_path / PLAN_REL


def _build_fake(tmp_path, *, rc=0, inhalt=VOLLES_KONZEPT, stderr=""):
    """Ersatz fuer subprocess.run: nur build.py wird bedient; jeder andere
    Aufruf ist ein Fehler. Schreibt (falls `inhalt`) die Plan-Datei."""
    calls = []

    def fake_run(cmd, *a, **kw):
        calls.append(list(cmd))
        assert str(gp.BUILD_SCRIPT) in cmd, "unerwarteter Subprozess: %r" % (cmd,)
        if inhalt is not None:
            p = _plan_pfad(tmp_path)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(inhalt, encoding="utf-8")
        return FakeCompletedProcess(rc, "", stderr)

    return calls, fake_run


def _lauf(state, fake_run):
    # Der Waechter-Kern wird je Prozess einmal geladen und fragt dabei git; das Laden
    # gehoert vor den subprocess-Ersatz, sonst scheitert es nur bei erstem Aufruf.
    try:
        gp._plandoc_waechter_modul()
    except Exception:  # noqa: BLE001  (Ladefehler-Tests ersetzen das Laden bewusst)
        pass
    with patch.object(subprocess, "run", side_effect=fake_run):
        return gp.plandoc_node(state)


def _nach_plan_gc(state, papier_out):
    """Bindung erst auf der wirklich geprueften Fassung, nicht beim Schreiben."""
    from test_graph_prototype_w_graph2 import _e2_fake_run
    geprueft = {**state, **papier_out, "native": "claude",
                "treue_geprueft_von": "2 von 2"}
    with patch.object(subprocess, "run", side_effect=_e2_fake_run):
        return gp.gegencheck_node(geprueft)


# --- Abnahme 1: ohne Plan-Auftrag alles wie heute --------------------------

@pytest.mark.parametrize("bau_go,vorfeld,erwartet", [
    (False, False, "build_node"),
    (True, False, "build_node"),
    (False, True, "kontra_node"),
    (True, True, "kontra_node"),
])
def test_ohne_plan_auftrag_routet_route_nach_plan_wie_vor_w_b7(
        bau_go, vorfeld, erwartet):
    state = {"bau_go_tor_scharf": bau_go, "vorfeld_tor_scharf": vorfeld}
    assert gp.route_nach_plan(state) == erwartet
    assert gp.route_nach_plan({**state, "plan_auftrag": None}) == erwartet
    assert gp.route_nach_plan({**state, "plan_auftrag": ""}) == erwartet
    assert gp.route_nach_plan({**state, "plan_block_grund": "x"}) == END


@pytest.mark.parametrize("bau_go,vorfeld", [
    (False, False), (True, False), (False, True),
])
def test_plan_auftrag_allein_aendert_die_route_ohne_beide_tore_nicht(
        bau_go, vorfeld):
    state = {"bau_go_tor_scharf": bau_go, "vorfeld_tor_scharf": vorfeld,
             "plan_auftrag": "auftrag.md"}
    # Papier-Schreiben ist nicht mehr an das alte Tor-Paar gekoppelt.
    assert gp.route_nach_plan(state) == "plandoc_node"
    ohne = {k: v for k, v in state.items() if k != "plan_auftrag"}
    assert gp.route_nach_plan(ohne) == ("kontra_node" if vorfeld else "build_node")


def test_beide_tore_und_plan_auftrag_fuehren_in_plandoc_node():
    state = {"bau_go_tor_scharf": True, "vorfeld_tor_scharf": True,
             "plan_auftrag": "auftrag.md"}
    assert gp.route_nach_plan(state) == "plandoc_node"
    assert gp.route_nach_plan({**state, "plan_block_grund": "x"}) == END


def test_kommandozeile_plan_auftrag_vorgabe_none_und_hilfe_nennt_sie():
    parser = gp._build_arg_parser()
    args = parser.parse_args([
        "--welle-id", "TEST-x", "--set-id", "ticket-9002",
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", "t.md", "--build-out-dir", "out",
        "--test-path", "tests/t.py", "--native", "claude",
        "--prompt-file", "p.md"])
    assert args.plan_auftrag is None
    assert "--plan-auftrag" in parser.format_help()


# --- Abnahme 2: argv byte-genau, danach Kontra ------------------------------

@pytest.mark.parametrize("grund", [None, "Grund der Starter-Wahl"])
def test_plandoc_node_argv_byte_genau_ohne_ausdrueckliche_wurzel(
        tmp_path, form_nur_marker, monkeypatch, grund):
    monkeypatch.setattr(gp, "arbeits_wurzel_mit_herkunft",
                        lambda state: (str(tmp_path), False))
    state = _state(tmp_path, wahl_grund=grund)
    calls, fake = _build_fake(tmp_path)
    out = _lauf(state, fake)
    if grund is not None:
        assert calls[0][-2:] == ["--wahl-grund", grund]
        calls[0] = calls[0][:-2]
    else:
        assert "--wahl-grund" not in calls[0]
    assert calls == [[
        sys.executable, str(gp.BUILD_SCRIPT),
        "--cli", "opencode", "--model", "some-model",
        "--task-file", state["plan_auftrag"],
        "--out-dir", str(tmp_path),
        "--welle-id", "TEST-plandoc", "--set-id", "ticket-9010",
        # W1c-E1 (#1502): Plan-Schreiben traegt das Rollen-Etikett `planer`.
        "--lauf-rolle", "planer"]]
    assert not out.get("plandoc_block_grund")
    assert gp.route_nach_plandoc({**state, **out}) == "kontra_node"


def test_plandoc_node_argv_mit_ausdruecklicher_wurzel(
        tmp_path, form_nur_marker):
    state = _state(tmp_path)
    calls, fake = _build_fake(tmp_path)
    _lauf(state, fake)
    assert calls == [[
        sys.executable, str(gp.BUILD_SCRIPT),
        "--cli", "opencode", "--model", "some-model",
        "--task-file", state["plan_auftrag"],
        "--out-dir", str(tmp_path),
        "--welle-id", "TEST-plandoc", "--set-id", "ticket-9010",
        # W1c-E1 (#1502): Plan-Schreiben traegt das Rollen-Etikett `planer`.
        "--lauf-rolle", "planer",
        "--workspace-root", str(tmp_path),
        "--control-root", str(gp.REPO_ROOT)]]
    assert "--timeout" not in calls[0]


# --- Abnahme 3: Form-Befund -> benannter Ausgang, genau ein build.py --------

@pytest.mark.parametrize("inhalt,stichwort", [
    (None, "existiert nicht"),
    ("", "leer"),
    ("  \n\t\n", "leer"),
    (OHNE_MARKER, "Vision-Anker"),
])
def test_form_befund_ergibt_benannten_ausgang_ohne_zweiten_versuch(
        tmp_path, form_nur_marker, inhalt, stichwort):
    state = _state(tmp_path)
    calls, fake = _build_fake(tmp_path, inhalt=inhalt)
    out = _lauf(state, fake)
    assert len(calls) == 1
    assert out["plandoc_block_grund"]
    assert stichwort in out["plandoc_block_grund"]
    assert "kein Fertig-Urteil" in out["plandoc_block_grund"]
    assert out["plandoc_returncode"] == 0
    assert gp.route_nach_plandoc({**state, **out}) == END
    assert "erwarteter_plan_fp" not in out


def test_form_befund_erreicht_kontra_node_nicht(tmp_path, form_nur_marker):
    state = _state(tmp_path)
    calls, fake = _build_fake(tmp_path, inhalt=OHNE_MARKER)
    kontra_gerufen = []
    with patch.object(gp, "kontra_node",
                      side_effect=lambda s: kontra_gerufen.append(s) or {}):
        out = _lauf(state, fake)
        ziel = gp.route_nach_plandoc({**state, **out})
    assert ziel == END
    assert kontra_gerufen == []
    assert len(calls) == 1


def test_form_befund_bei_echter_form_pruefung_ohne_stub(tmp_path):
    """Ohne Seam: die echte Pruefung meldet den fehlenden Marker ebenfalls."""
    state = _state(tmp_path)
    calls, fake = _build_fake(tmp_path, inhalt=OHNE_MARKER)

    def fake_run(cmd, *a, **kw):
        if str(gp.BUILD_SCRIPT) in cmd:
            return fake(cmd, *a, **kw)
        return FakeCompletedProcess(1, "", "kein git")

    out = _lauf(state, fake_run)
    assert "Vision-Anker" in out["plandoc_block_grund"]
    assert len(calls) == 1


# --- Abnahme 4: Rueckgabewert != 0 -> benannter Ausgang, auch mit Datei -----

@pytest.mark.parametrize("rc", [1, 3, 42])
def test_rueckgabewert_ungleich_null_ergibt_benannten_ausgang(
        tmp_path, form_nur_marker, rc):
    state = _state(tmp_path)
    calls, fake = _build_fake(
        tmp_path, rc=rc, inhalt=VOLLES_KONZEPT,
        stderr="zeile eins\nzeile zwei\nclaude_unbekanntes_ereignis\n")
    out = _lauf(state, fake)
    assert _plan_pfad(tmp_path).is_file()
    assert len(calls) == 1
    assert out["plandoc_returncode"] == rc
    assert "Rueckgabewert %d" % rc in out["plandoc_block_grund"]
    assert "claude_unbekanntes_ereignis" in out["plandoc_block_grund"]
    assert "Arbeit im Ziel" in out["plandoc_block_grund"]
    assert gp.route_nach_plandoc({**state, **out}) == END
    assert "erwarteter_plan_fp" not in out


def test_rueckgabewert_ungleich_null_ohne_stderr_bleibt_benannt(
        tmp_path, form_nur_marker):
    state = _state(tmp_path)
    _calls, fake = _build_fake(tmp_path, rc=3, inhalt=None, stderr="")
    out = _lauf(state, fake)
    assert "keine stderr-Ausgabe" in out["plandoc_block_grund"]
    assert out["plandoc_returncode"] == 3


# --- Meldungs-Fix: die Klaerungs-Meldung traegt den Grund laut build.py ------

FEHLER_ENVELOPE = ("FEHLER: Envelope fehlt, aber der git-Arbeitsbaum zeigt "
                   "Dateien unter --out-dir")
EXIT3_STDERR = (FEHLER_ENVELOPE + "\n"
                "  Rohausgabe unter /tmp/roh\n"
                "  git-Beleg: !! a.md\n"
                "!! b.md\n!! c.md\n!! d.md\n!! e.md\n!! f.md\n")


def test_exit3_meldung_traegt_den_fehler_grund_trotz_listen_zeilen(
        tmp_path, form_nur_marker):
    state = _state(tmp_path)
    calls, fake = _build_fake(tmp_path, rc=3, inhalt=None, stderr=EXIT3_STDERR)
    out = _lauf(state, fake)
    assert len(calls) == 1
    grund = out["plandoc_block_grund"]
    assert "Grund laut build.py: " + FEHLER_ENVELOPE in grund
    assert "letzte stderr-Zeile(n): !! d.md | !! e.md | !! f.md" in grund
    assert out["plandoc_befund"] in grund
    assert out["plandoc_returncode"] == 3


def test_exit3_meldung_erscheint_in_der_stdout_zeile_von_main(
        tmp_path, form_nur_marker, monkeypatch, capsys):
    auftrag = tmp_path / "auftrag.md"
    auftrag.write_text("x", encoding="utf-8")
    calls, fake = _build_fake(tmp_path, rc=3, inhalt=None, stderr=EXIT3_STDERR)

    def fake_run_graph(state_in, state_out_path=None, **kw):
        final = dict(state_in)
        final.update(_lauf(_state(tmp_path), fake))
        return final

    monkeypatch.setattr(gp, "run", fake_run_graph)
    argv = _main_argv(tmp_path, "--plan-auftrag", str(auftrag),
                      "--plan-docs", PLAN_REL,
                      "--konzept-doc", PLAN_REL, "--hauptplan-doc", PLAN_REL,
                      "--steuer-profil", "vor_bau", "--vorfeld-tor", "scharf")
    assert gp.main(argv) == 1
    out = capsys.readouterr().out
    assert "[PLANDOC] ⛔ Lauf vor Kontra beendet" in out
    assert "Grund laut build.py: " + FEHLER_ENVELOPE in out
    assert len(calls) == 1


def test_mehr_als_fuenf_fehler_zeilen_ergeben_fuenf_plus_zaehler(
        tmp_path, form_nur_marker):
    state = _state(tmp_path)
    stderr = "".join("FEHLER: grund %d\n" % i for i in range(1, 9))
    calls, fake = _build_fake(tmp_path, rc=1, inhalt=None, stderr=stderr)
    grund = _lauf(state, fake)["plandoc_block_grund"]
    assert len(calls) == 1
    assert ("FEHLER: grund 1 | FEHLER: grund 2 | FEHLER: grund 3 | "
            "FEHLER: grund 4 | FEHLER: grund 5 (+3 weitere FEHLER-Zeilen)"
            in grund)
    assert grund.index("weitere FEHLER-Zeilen") < grund.index("FEHLER: grund 6")
    assert "letzte stderr-Zeile(n): FEHLER: grund 6 | FEHLER: grund 7 | " \
           "FEHLER: grund 8" in grund


def test_stderr_ohne_fehler_zeile_sagt_das_ausdruecklich(
        tmp_path, form_nur_marker):
    state = _state(tmp_path)
    calls, fake = _build_fake(
        tmp_path, rc=1, inhalt=None, stderr="eins\nzwei\ndrei\nvier\n")
    grund = _lauf(state, fake)["plandoc_block_grund"]
    assert len(calls) == 1
    assert ("Grund laut build.py: keine FEHLER-Zeile in stderr · "
            "letzte stderr-Zeile(n): zwei | drei | vier") in grund


# --- Abnahme 5: Fingerabdruck gehoert zum NACH dem Aufruf geschriebenen Text

def test_fingerabdruck_gehoert_zum_nach_dem_aufruf_geschriebenen_inhalt(
        tmp_path, form_nur_marker, monkeypatch):
    pruef_ticket_attrappe(monkeypatch, gp)   # #3187 W5: Pruef-Kommentar ohne Netz
    plan = _plan_pfad(tmp_path)
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text("# alter Stand\n\n## Vision-Anker\nalt\n", encoding="utf-8")
    fp_vorher, _g, _a = gp._plan_pruefwert(
        str(tmp_path), [PLAN_REL])

    state = _state(tmp_path, produktiv=True, welle_id="W-ECHT-PLANDOC-1")
    neu = "# neuer Stand\n\n## Vision-Anker\nneu\n"
    _calls, fake = _build_fake(tmp_path, inhalt=neu)
    out = _lauf(state, fake)

    fp_nach_aufruf, _g, _a = gp._plan_pruefwert(
        str(tmp_path), [PLAN_REL])
    assert fp_nach_aufruf != fp_vorher
    assert "erwarteter_plan_fp" not in out  # vor Plan-GC noch keine Bindung
    bindung = _nach_plan_gc(state, out)
    # #3187 W5: der Graph beschreibt den Plan nicht; gebunden ist genau der
    # Wert des nach dem Aufruf geschriebenen Inhalts.
    assert bindung["erwarteter_plan_fp"] == fp_nach_aufruf
    assert plan.read_text(encoding="utf-8") == neu
    assert not out.get("plandoc_block_grund")


@pytest.mark.parametrize("over", [
    {"produktiv": False},
    {"welle_id": "TEST-plandoc"},
    {"bau_go_tor_scharf": False},
])
def test_kein_fingerabdruck_ausserhalb_der_produktiv_bedingung(
        tmp_path, form_nur_marker, over):
    st = {"produktiv": True, "welle_id": "W-ECHT-PLANDOC-1"}
    st.update(over)
    state = _state(tmp_path, **st)
    _calls, fake = _build_fake(tmp_path)
    out = _lauf(state, fake)
    assert "erwarteter_plan_fp" not in out


def test_fingerabdruck_nicht_berechenbar_ist_benannter_ausgang(
        tmp_path, form_nur_marker, monkeypatch):
    state = _state(tmp_path, produktiv=True, welle_id="W-ECHT-PLANDOC-1")
    _calls, fake = _build_fake(tmp_path)
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: der Pruefwert-Seam ersetzt das Claim-Modul.
    monkeypatch.setattr(gp, "_plan_pruefwert",
                        lambda root, docs: (None, "kaputt", []))
    out = _lauf(state, fake)
    assert "erwarteter_plan_fp" not in out
    bindung = _nach_plan_gc(state, out)
    assert "kaputt" in bindung["freigabe_block_grund"]
    assert "erwarteter_plan_fp" not in bindung
    assert gp.route_nach_gegencheck({**state, **bindung}) == END


# --- Verdrahtungsfehler ------------------------------------------------------

@pytest.mark.parametrize("over", [
    {"plan_auftrag": None},
    {"plan_auftrag": ""},
    {"vorfeld_tor_scharf": False},
])
def test_verdrahtungsfehler_wirft_runtime_error_ohne_subprozess(
        tmp_path, over):
    state = _state(tmp_path, **over)
    calls, fake = _build_fake(tmp_path)
    if over.get("vorfeld_tor_scharf") is False:
        # Das alte Tor-Paar ist entfernt: Schreiben ist hier erlaubt, nicht
        # als Verdrahtungsfehler zu behandeln. Nur die Formgrenze ersetzen.
        with patch.object(gp, "_plandoc_form_befunde", return_value=[]):
            out = _lauf(state, fake)
        assert len(calls) == 1
        assert not out.get("plandoc_block_grund")
        return
    with pytest.raises(RuntimeError, match="Verdrahtungsfehler"):
        _lauf(state, fake)
    assert calls == []


# --- Abnahme 6 + Vorab-Pruefungen in main() ----------------------------------

def _main_argv(tmp_path, *extra):
    return [
        "--welle-id", "TEST-plandoc-main", "--set-id", "ticket-9010",
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", "t.md", "--build-out-dir", "out",
        "--test-path", "tests/some_test.py",
        "--native", "claude", "--prompt-file", "p.md",
        *extra,
    ]


def _run_darf_nicht_laufen(monkeypatch):
    def kein_lauf(*a, **kw):
        raise AssertionError("run() darf nicht erreicht werden")
    monkeypatch.setattr(gp, "run", kein_lauf)


def test_plan_auftrag_ohne_scharfe_tore_ist_exit_1_vor_dem_lauf(
        tmp_path, monkeypatch, capsys):
    _run_darf_nicht_laufen(monkeypatch)
    auftrag = tmp_path / "auftrag.md"
    auftrag.write_text("x", encoding="utf-8")
    argv = _main_argv(tmp_path, "--plan-auftrag", str(auftrag),
                      "--plan-docs", PLAN_REL)
    assert gp.main(argv) == 1
    assert "Papier-Angaben fehlen" in capsys.readouterr().err
    argv_nur_bau_go = argv + ["--steuer-profil", "vor_bau"]
    assert gp.main(argv_nur_bau_go) == 1
    argv_nur_vorfeld = argv + ["--vorfeld-tor", "scharf"]
    assert gp.main(argv_nur_vorfeld) == 1


def test_plan_auftrag_datei_fehlt_ist_exit_1_vor_dem_lauf(
        tmp_path, monkeypatch, capsys):
    _run_darf_nicht_laufen(monkeypatch)
    argv = _main_argv(tmp_path, "--plan-auftrag", str(tmp_path / "gibt_es_nicht.md"),
                      "--plan-docs", PLAN_REL,
                      "--konzept-doc", PLAN_REL, "--hauptplan-doc", PLAN_REL,
                      "--steuer-profil", "vor_bau", "--vorfeld-tor", "scharf")
    assert gp.main(argv) == 1
    assert "existiert nicht" in capsys.readouterr().out


def test_plan_auftrag_ohne_plan_dokument_ist_exit_1_vor_dem_lauf(
        tmp_path, monkeypatch, capsys):
    _run_darf_nicht_laufen(monkeypatch)
    auftrag = tmp_path / "auftrag.md"
    auftrag.write_text("x", encoding="utf-8")
    argv = _main_argv(tmp_path, "--plan-auftrag", str(auftrag),
                      "--konzept-doc", PLAN_REL, "--hauptplan-doc", PLAN_REL,
                      "--steuer-profil", "vor_bau", "--vorfeld-tor", "scharf")
    assert gp.main(argv) == 1
    assert "ohne Plan-Dokument" in capsys.readouterr().out


def test_ohne_plan_auftrag_und_ohne_plan_datei_bleibt_exit_1_vor_dem_lauf(
        tmp_path, monkeypatch, capsys):
    # Die fehlende Datei verhindert die Bindung jetzt VOR den Pruef-Laeufen
    # (Fassungs-Abgleich: ohne Start-Pruefwert bindet keine Freigabe),
    # weiterhin vor dem Bau; main meldet diesen Ausgang als Fehler.
    def bis_gc(state, state_out_path=None, **kwargs):
        return {**state, **_nach_plan_gc(state, {})}
    monkeypatch.setattr(gp, "run", bis_gc)
    argv = _main_argv(tmp_path, "--plan-docs", PLAN_REL,
                      "--konzept-doc", "keins", "--hauptplan-doc", PLAN_REL,
                      "--produktiv", "--welle-id", "W-ECHT-PLANDOC-2",
                      "--steuer-profil", "vor_bau")
    assert gp.main(argv) == 1
    text = capsys.readouterr()
    assert "Fingerabdruck vor der Pruefung nicht berechenbar" in text.err


def test_plan_auftrag_gueltig_reicht_den_auftrag_in_den_zustand(
        tmp_path, monkeypatch):
    auftrag = tmp_path / "auftrag.md"
    auftrag.write_text("x", encoding="utf-8")
    gesehen = {}

    class _Gestoppt(Exception):
        pass

    def fake_run_graph(state_in, state_out_path=None, **kw):
        gesehen.update(state_in)
        raise _Gestoppt()

    monkeypatch.setattr(gp, "run", fake_run_graph)
    argv = _main_argv(tmp_path, "--plan-auftrag", str(auftrag),
                      "--plan-docs", PLAN_REL,
                      "--konzept-doc", PLAN_REL, "--hauptplan-doc", PLAN_REL,
                      "--steuer-profil", "vor_bau", "--vorfeld-tor", "scharf")
    with pytest.raises(_Gestoppt):
        gp.main(argv)
    assert gesehen["plan_auftrag"] == str(auftrag)
    assert gesehen["plandoc_block_grund"] is None
    assert gesehen["erwarteter_plan_fp"] is None


def test_main_klartext_bei_plandoc_block(tmp_path, monkeypatch, capsys):
    auftrag = tmp_path / "auftrag.md"
    auftrag.write_text("x", encoding="utf-8")

    def fake_run_graph(state_in, state_out_path=None, **kw):
        final = dict(state_in)
        final["plandoc_block_grund"] = "build.py endete mit 3"
        return final

    monkeypatch.setattr(gp, "run", fake_run_graph)
    argv = _main_argv(tmp_path, "--plan-auftrag", str(auftrag),
                      "--plan-docs", PLAN_REL,
                      "--konzept-doc", PLAN_REL, "--hauptplan-doc", PLAN_REL,
                      "--steuer-profil", "vor_bau", "--vorfeld-tor", "scharf")
    assert gp.main(argv) == 1
    assert "[PLANDOC] ⛔ Lauf vor Kontra beendet" in capsys.readouterr().out


# --- Abnahme 8: Zuordnung + Graph-Form ---------------------------------------

def test_wfb_plandoc_01_ist_dem_knoten_zugeordnet():
    # Der Quelltext-Leser des alten Drift-Melders entfiel mit W-ABBAU-4B (#1003);
    # die Zuordnung wird direkt an der Konstante geprueft.
    assert gp.WFB_STATION_KNOTEN["WFB-PLANDOC-01"] == "plandoc_node"


def test_plandoc_node_ist_im_graphen_verdrahtet_ohne_zweiten_halt():
    graph = gp.build_graph()
    drawable = graph.get_graph()
    kanten = {(e.source, e.target) for e in drawable.edges}
    assert "plandoc_node" in drawable.nodes
    assert ("plan_node", "plandoc_node") in kanten
    assert ("plandoc_node", "kontra_node") in kanten
    assert ("plandoc_node", END) in kanten or ("plandoc_node", "__end__") in kanten
    quelle = (REPO_ROOT / "scripts" / "graph_prototype_w_graph2.py").read_text(
        encoding="utf-8")
    start = quelle.index("def plandoc_node")
    ende = quelle.index("def route_nach_plandoc")
    assert "interrupt(" not in quelle[start:ende]


# --- SYS-GRAPH-PFLEGE-02 E3: derselbe Entscheid wie im Vorfeld -----------------

BAUPLAN_REL = _REL_VORHABEN + "/bau-system/1500-t/BAUPLAN_PLANDOC_TEST.md"
# Pflicht-Marker vorhanden, aber Vision-Anker vor Ziel-Karte (R4; seit W-ABBAU-6 zählt
# die Hans-Übersicht nicht mehr zur Reihenfolge, sie hält die Probe nur in alter Form).
BAUPLAN_R4 = ("# BAUPLAN — Probe\n\n## Hans-Übersicht\n\nText\n\n## Vision-Anker\n\nText\n\n"
              "## Ziel-Karte\n\nText\n"
              "## Fremdlösung\nEntfällt, weil Fehlerbehebung.\n")


def _bauplan_fake(tmp_path, inhalt=BAUPLAN_R4):
    """build.py schreibt den Bauplan; jeder andere Subprozess (z. B. git im
    Pruef-Kern) bekommt einen leeren Fehlschlag — kein echter Lauf."""
    calls = []

    def fake_run(cmd, *a, **kw):
        if str(gp.BUILD_SCRIPT) not in cmd:
            return FakeCompletedProcess(1, "", "kein git")
        calls.append(list(cmd))
        p = tmp_path / BAUPLAN_REL
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(inhalt, encoding="utf-8")
        return FakeCompletedProcess(0, "", "")

    return calls, fake_run


# ersetzt test_docwacht_zeilen_beenden_den_lauf_nicht (#1036, E3 Beispiel 6: Formfehler beendet den Lauf am Schreibknoten; Nachfolger auch tests/test_graph_pflege02_e3_beispiele.py::test_beispiel_6_formfehler_haelt_am_planschreibknoten)
def test_docwacht_halt_beendet_den_lauf_am_schreibknoten(tmp_path, form_nur_marker, capsys):
    state = _state(tmp_path, plan_docs=[BAUPLAN_REL])
    calls, fake = _bauplan_fake(tmp_path)
    out = _lauf(state, fake)
    err = capsys.readouterr().err
    zeilen = [z for z in err.splitlines() if z.startswith("[DOCWACHT]")]
    assert any(" R4 " in z for z in zeilen), err
    assert all(z in out["plandoc_block_grund"] for z in zeilen)
    assert "Form der Plan-Dokumente ok" not in err
    assert out["plandoc_returncode"] == 0 and out["plandoc_befund"]
    assert gp.route_nach_plandoc({**state, **out}) == END
    assert len(calls) == 1


@pytest.mark.parametrize("fall", ["modul", "lesen"])
def test_docwacht_ladefehler_ist_laute_zeile_ohne_block(
        tmp_path, form_nur_marker, monkeypatch, capsys, fall):
    state = _state(tmp_path, plan_docs=[BAUPLAN_REL])
    calls, fake = _bauplan_fake(tmp_path)
    if fall == "modul":
        def kaputt():
            raise ImportError("docwacht weg")
        monkeypatch.setattr(gp, "_plandoc_waechter_modul", kaputt)
    else:
        echt_open = open

        def open_ohne_bauplan(pfad, *a, **kw):
            # Die Form-Pruefung liest zuerst (erfolgreich); der Anzeige-Lesezugriff
            # danach scheitert.
            open_ohne_bauplan.n += str(pfad).endswith("BAUPLAN_PLANDOC_TEST.md")
            if str(pfad).endswith("BAUPLAN_PLANDOC_TEST.md") and open_ohne_bauplan.n > 1:
                raise OSError("nicht lesbar")
            return echt_open(pfad, *a, **kw)
        open_ohne_bauplan.n = 0
        monkeypatch.setattr("builtins.open", open_ohne_bauplan)
    out = _lauf(state, fake)
    err = capsys.readouterr().err
    zeilen = [z for z in err.splitlines() if z.startswith("[DOCWACHT]")]
    assert len(zeilen) == 1 and zeilen[0].startswith("[DOCWACHT] ⚠"), err
    assert out.get("plandoc_block_grund") is None
    assert gp.route_nach_plandoc({**state, **out}) == "kontra_node"

# W-GRAPH-ABSCHLUSS-KNOTEN-1: entfallene Parameter-Faelle sind per Commit-Zeile Test-entfernt abgemeldet.
