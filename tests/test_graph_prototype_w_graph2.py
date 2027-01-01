"""Tests fuer scripts/graph_prototype_w_graph2.py (W-GRAPH-2 Prototyp).

Nutzt gefakte subprocess.run-Aufrufe (unittest.mock) — keine echten,
teuren Modell-Aufrufe im automatisierten Testlauf.
"""

# Ticket #3187: Test-entfernt-Trailer im selben Commit melden die W5-Planbindung ab.
import json
import shutil
import subprocess
import sys
import types
from pathlib import Path
from unittest.mock import patch

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="prueft den Bau-Graphen gegen echte Kindprozesse (git, pytest-Lauf im Test-Knoten, Starter-Kommandozeile); der Prozessweg ist das Pruefziel",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import graph_prototype_w_graph2 as gp  # noqa: E402
from _ort_hilfe import PROBE_LAUFWERK as _L, wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN
_PRODUKTIVE_CHECKPOINT_VORGABE = gp.CHECKPOINT_DB_VORGABE


def test_wfix12_antwort_zu_lang_ist_werkzeug_ausfall():
    """W-FIX-12: ein ausgefallener Pruefer bleibt am Modell-Deckel Halt 5."""
    grund = "Grenze max_modell_wechsel=3 erreicht"
    anlass = gp._abbruch_anlass(
        gp.eskalation.Situation.PRUEF_ANTWORT_ZU_LANG.value, grund)
    assert anlass == "werkzeug_ausfall"
    assert gp.halt_stopp_grund(anlass)[0] == "5"
    # Inhaltliche Befunde sind auch am Modell-Deckel kein Werkzeug-Ausfall.
    for situation in (gp.eskalation.Situation.PRUEF_NO_GO,
                      gp.eskalation.Situation.BAU_MELDUNG):
        assert gp._abbruch_anlass(situation.value, grund) == "eskalation_obergrenze"


def _regel_diff_sauber(monkeypatch):
    """Systemgrenze: der Regel-Halt (4) liest `git diff origin/main...HEAD` der echten
    Steuer-Wurzel. Dort haengt das Ergebnis vom Checkout ab (fremder PR mit Regeldatei,
    fehlendes origin/main in der Merge-Schlange); der Test prueft den Weg zum Abschluss,
    nicht den fremden Diff. `_regel_halt_noetig` bleibt echt."""
    monkeypatch.setattr(gp, "_regel_diff_befund",
                        lambda wurzel: {"fehler": None, "treffer": [], "diff": ""})


def test_wfix2_gruener_nachbau_audit_go_erreicht_abschluss_und_exit0(monkeypatch, tmp_path):
    _regel_diff_sauber(monkeypatch)
    # Systemgrenzen: Testbeleg und run-Ergebnis; Entscheidungen/Routen bleiben echt.
    monkeypatch.setattr(gp, "_check_test_gate", lambda s: (True, "frisch"))
    monkeypatch.setattr(gp, "e4_testbeleg_fehlt", lambda s: None)
    # Systemgrenze: der Regel-Halt (4) liest den echten Zweig-Diff; ein Zweig, der Regeldateien
    # aendert, darf diesen Routen-Test nicht kippen (Halt 4 selbst: test_graph_halte_tafel_regel_t3056).
    monkeypatch.setattr(gp, "_regel_diff_befund", lambda w: {"fehler": None, "treffer": [], "diff": ""})
    state = dict(_base_state(), build_returncode=3, bau_meldung="nichts zu ändern",
                 versuche_inhalt=1, bau_commits=1, bau_commits_vor_runde=1,
                 test_returncode=0, test_gate_ok=True, eskalation_aktiv=True,
                 letzte_quelle="test", eskalation_log=[{"situation": "TEST_ROT"}])
    state.update(gp.eskalation_node(state))
    assert state["eskalation_log"][-1]["situation"] == "NACHBAU_LEER"
    assert gp.route_nach_test(state) == "pruefen_node"
    # Das externe Audit liefert GO; dessen Eskalations-Verbuchung ist echt.
    state.update(pruefen_returncode=0, pruefen_verdict="GO",
                 pruefen_report={"verdict": "GO", "exit_code": 0,
                                 "router_lektuere_noetig": False}, letzte_quelle="pruefung")
    state.update(gp.eskalation_node(state))
    assert state["eskalation_log"][-1]["situation"] == "GRUEN"
    state["welle_id"] = "ticket-4779-wfix2"
    assert gp.route_nach_pruefung(state) == "abschluss_node"
    assert gp._abschluss_bereit(state) is True
    # Landen ist eine externe Wirkung und wird nicht real gestartet.
    state["abschluss_ergebnis"] = "gelandet"
    eingang = []
    monkeypatch.setattr(gp, "run", lambda start, **k: eingang.append(start) or state)
    plan = tmp_path / "plan.md"
    plan.write_text("# Plan\n", encoding="utf-8")
    assert gp.main([
        "--welle-id", state["welle_id"], "--set-id", "ticket-4779", "--produktiv",
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", "t.md", "--build-out-dir", "out",
        "--test-path", "tests/x.py", "--native", "claude",
        "--prompt-file", "p.md", "--konzept-doc", "keins",
        "--hauptplan-doc", str(plan), "--wahl-grund", "Grund der Starter-Wahl",
    ]) == 0
    assert eingang[0]["wahl_grund"] == "Grund der Starter-Wahl"
    # Kein vergangenes Gruen darf einen spaeteren blockierten Bau freigeben.
    state["eskalation_log"].append({"quelle": "test", "situation": "BAU_MELDUNG",
                                    "ziel": "ende", "abbruch": True})
    assert gp._abschluss_bereit(state) is False


def test_wfix2_bau_fehler_vorrunde_gruener_nachbau_audit_go_erreicht_abschluss(monkeypatch):
    _regel_diff_sauber(monkeypatch)
    monkeypatch.setattr(gp, "_check_test_gate", lambda s: (True, "frisch"))
    monkeypatch.setattr(gp, "e4_testbeleg_fehlt", lambda s: None)
    monkeypatch.setattr(gp, "_regel_diff_befund", lambda w: {"fehler": None, "treffer": [], "diff": ""})  # s. o.
    state = dict(_base_state(), build_returncode=3, bau_meldung="Schon erfüllt",
                 bau_meldung_art="leer", versuche_inhalt=1,
                 bau_commits=1, bau_commits_vor_runde=1, test_returncode=0,
                 test_gate_ok=True, eskalation_aktiv=True, letzte_quelle="test",
                 eskalation_log=[{"situation": "BAU_FEHLER", "quelle": "test"}])
    state.update(gp.eskalation_node(state))
    assert state["eskalation_log"][-1]["situation"] == "NACHBAU_LEER"
    assert gp.route_nach_test(state) == "pruefen_node"
    state.update(pruefen_returncode=0, pruefen_verdict="GO",
                 pruefen_report={"verdict": "GO", "exit_code": 0,
                                 "router_lektuere_noetig": False}, letzte_quelle="pruefung")
    state.update(gp.eskalation_node(state))
    state["welle_id"] = "ticket-4779-wfix2"
    assert gp.route_nach_pruefung(state) == "abschluss_node"
    assert gp._abschluss_bereit(state) is True


@pytest.mark.parametrize("art", ["leer", "blockiert", "", None, "Leer", 1, []])
def test_wfix2_build_node_traegt_meldung_art_im_zustand(monkeypatch, art):
    obj = {"gemeldet": [], "meldung": "Begründung"}
    if art is not None:
        obj["meldung_art"] = art
    monkeypatch.setattr(gp.subprocess, "run", lambda cmd, **kw:
                        subprocess.CompletedProcess(cmd, 3, json.dumps(obj), ""))
    monkeypatch.setattr(gp, "_current_head_sha", lambda *a: "abc")
    state = dict(_base_state(), bau_meldung="alte Meldung", bau_meldung_art="leer")
    updates = gp.build_node(state)
    assert updates["bau_meldung"] == "Begründung"
    assert updates["bau_meldung_art"] == (art if art in ("leer", "blockiert") else "")
    monkeypatch.setattr(gp.subprocess, "run", lambda cmd, **kw:
                        subprocess.CompletedProcess(cmd, 0, "{}", ""))
    updates = gp.build_node(state)
    assert updates["bau_meldung"] is None
    assert updates["bau_meldung_art"] is None


def test_router_urteil_bindet_nicht_zaehlt_als_audit_ok():
    """E2 #2221 Runde 3: `go` am Audit-Halt = Audit-ok (Abschluss und Exit-Code)."""
    assert gp._router_urteil_bindet_nicht(
        {"pruefen_verdict": "NO-GO", "audit_urteil_vermerk": "go"}) is True
    assert gp._router_urteil_bindet_nicht({"pruefen_verdict": "NO-GO"}) is False
    assert gp._router_urteil_bindet_nicht(
        {"pruefen_verdict": "GO", "audit_urteil_vermerk": None}) is False
from _verzeichnis_alias import lege_verzeichnis_alias  # noqa: E402
from _pruef_ticket import pruef_ticket_attrappe  # noqa: E402  (#3187 W5)

# SYS-SCHEMA-PUBLISH-01 W3: Die Fixture-Version war frei erfunden
# ("test-fixture") — der Lese-Vertrag lehnt sie ab, und seit W3 prueft
# auch die Test-Wurzel gegen ihn. Die Version kommt jetzt aus derselben
# Quelle wie in Produktion, statt aus einer zweiten Wahrheit.
import sys as _sys, os as _os
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.dirname(
    _os.path.abspath(__file__))), 'scripts'))



def _base_state(welle_id="TEST-w-graph-2"):
    return {
        "welle_id": welle_id,
        "set_id": "ticket-9002",
        "build_cli": "opencode",
        "build_model": "some-model",
        "build_task_file": "task.md",
        "build_out_dir": "out",
        "build_returncode": None,
        "test_path": "tests/some_test.py",
        "test_returncode": None,
        "test_commit_sha": None,
        "native": "claude",
        "prompt_file": "prompt.md",
        "pruefen_returncode": None,
        "pruefen_verdict": None,
    }


def test_e9_pruefen_ticket_aus_zustand_ohne_git_start(monkeypatch):
    """#3236 E9.3: Nachbar test_nodes_call_expected_scripts_with_expected_argv
    faengt keinen unnoetigen Git-Start fuer eine schon bekannte Ticketnummer.
    """
    state = _base_state()
    state["set_id"] = "ticket-9002"
    calls = []

    def run(argv, **kw):
        calls.append(argv)
        return FakeCompletedProcess(0, "{}")

    def verboten(*args):
        pytest.fail("Ticket steht bereits im Graph-Zustand; kein Git-Start")

    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", verboten)
    monkeypatch.setattr(gp.subprocess, "run", run)
    gp.pruefen_node(state)
    assert len(calls) == 1
    assert calls[0][calls[0].index("--audit-ticket") + 1] == "9002"


# 77-t1308 / 80-t1366: Paar-Slots und Klartext ohne echte Modellprozesse.
@pytest.mark.parametrize("code", [0, 1, 2, 4])
def test_pflege01_paar_nur_auswertbare_slots(monkeypatch, code):
    findings = [dict(cli="opencode", model="mA", adapter_exit=0, returncode=0, verdict="NO-GO"),
                dict(cli="claude", model="mB", adapter_exit=0, returncode=0, verdict="GO"),
                dict(cli="opencode", model="mC", adapter_exit=0, returncode=0,
                     verdict="GO", pruefblockade=["PRUEFBLOCKADE: Grund"])]
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **kw:
                        FakeCompletedProcess(code, json.dumps({"findings": findings})))
    out = gp.pruefen_node(_base_state())
    assert out["pruefer_paar_fest"] == [(0, "opencode", "mA"), (1, "claude", "mB")]
    assert out["pruefer_paar_bauer"] == "some-model"


@pytest.mark.parametrize("aenderung", [{"adapter_exit": 1}, {"returncode": 1},
    {"returncode": None}, {"verdict": None}, {"cli": ""}, {"model": ""}])
def test_pflege01_paar_ersetzt_alte_liste_auch_durch_leer(monkeypatch, aenderung):
    f = dict(cli="opencode", model="mA", adapter_exit=0, returncode=0, verdict="GO")
    f.update(aenderung)
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **kw:
                        FakeCompletedProcess(4, json.dumps({"findings": [f]})))
    state = dict(_base_state(), pruefer_paar_fest=[(0, "claude", "alt")], pruefer_paar_bauer="some-model")
    assert gp.pruefen_node(state)["pruefer_paar_fest"] == []


@pytest.mark.parametrize("code,stdout", [(3, '{"findings":[{}]}'), (1, "kaputt"), (0, "{}")])
def test_pflege01_paar_bei_secret_oder_ohne_report_unveraendert(monkeypatch, code, stdout):
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **kw: FakeCompletedProcess(code, stdout))
    out = gp.pruefen_node(_base_state())
    assert "pruefer_paar_fest" not in out and "pruefer_paar_bauer" not in out


@pytest.mark.parametrize("bauer,expected", [(None, ["1=claude:mB", "0=opencode:neu"]),
    ("anderer", ["0=opencode:neu"])])
def test_pflege01_bauerwechsel_und_override_vorrang(monkeypatch, bauer, expected):
    calls = []
    def fake(cmd, **kw):
        calls.append(cmd)
        return FakeCompletedProcess(1, "")
    monkeypatch.setattr(gp.subprocess, "run", fake)
    state = dict(_base_state(), pruefer_paar_fest=[(0, "opencode", "mA"), (1, "claude", "mB")],
                 pruefer_paar_bauer="some-model", bau_modell_override=bauer,
                 pruefer_override=[(0, "opencode", "neu")])
    gp.pruefen_node(state)
    assert [calls[0][i+1] for i, arg in enumerate(calls[0]) if arg == "--pruefer-override"] == expected


def test_pflege01_rueckstufung_leert_paar(monkeypatch):
    monkeypatch.setattr(gp, "_check_test_gate", lambda state: (True, ""))
    state = dict(_base_state(), eskalation_aktiv=True, pruefen_report={"exit_code": 0},
                 pruefer_paar_fest=[(0, "opencode", "mA")], pruefer_paar_bauer="some-model",
                 wahl_grund="Startgrund", bau_cli_override="claude",
                 bau_modell_override="wechsel", bau_grund_override="Wechselgrund")
    out = gp.eskalation_node(state)
    assert out["pruefer_paar_fest"] == [] and out["pruefer_paar_bauer"] is None
    state.update(out)
    assert all(state[f] is None for f in (
        "bau_cli_override", "bau_modell_override", "bau_grund_override"))
    assert state["wahl_grund"] == "Startgrund"
    assert gp.wirksames_bau_paar(state) == (
        state["build_cli"], state["build_model"], "Startgrund")


@pytest.mark.parametrize("stdout", ["", '{"findings":[]}'])
def test_pflege01_stderr_vollstaendig_und_fehler_im_report(monkeypatch, capsys, stdout):
    stderr = "Diagnose\nFEHLER: eins\n FEHLER: kein Zeilenanfang\nFEHLER: zwei\nEnde"
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **kw: FakeCompletedProcess(1, stdout, stderr))
    report = gp.pruefen_node(_base_state())["pruefen_report"]
    assert capsys.readouterr().err == stderr
    assert report["stderr_fehler"] == ["FEHLER: eins", "FEHLER: zwei"]


def test_pflege01_ohne_fehler_kein_zusatzfeld(monkeypatch):
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **kw: FakeCompletedProcess(0, "{}", "Diagnose"))
    assert "stderr_fehler" not in gp.pruefen_node(_base_state())["pruefen_report"]


@pytest.mark.parametrize("wert", ["x=y", "2=claude:m", "0=claude:", "0=m"])
def test_pflege01_parser_fehler_vor_jedem_knoten(monkeypatch, capsys, wert):
    def verboten(*a, **kw):
        pytest.fail("Kein Modell-/Knotenstart bei ungueltigem Override")
    monkeypatch.setattr(gp, "run", verboten)
    monkeypatch.setattr(gp.subprocess, "run", verboten)
    assert gp.main(["--welle-id", "TEST-pruefer", "--set-id", "ticket-1529",
                    "--pruefer-override", wert]) == 1
    assert "FEHLER: --pruefer-override" in capsys.readouterr().err


@pytest.mark.parametrize("node", [gp.kontra_node, gp.gegencheck_node])
def test_pflege01_vorfeld_overrides(monkeypatch, node):
    calls = []
    def fake(cmd, **kw):
        calls.append(cmd)
        return FakeCompletedProcess(3)
    monkeypatch.setattr(gp.subprocess, "run", fake)
    node(dict(_base_state(), vorfeld_tor_scharf=True, plan_docs=["p.md"],
              pruefer_override=[(0, "opencode", "mA"), (1, "claude", "mB")]))
    assert [calls[0][i+1] for i, arg in enumerate(calls[0]) if arg == "--pruefer-override"] == ["0=opencode:mA", "1=claude:mB"]


def test_pflege01_parser_sortiert_paar_in_anfangszustand(monkeypatch):
    # 65-t1124 / 65-t1136: echte main-Verdrahtung bis unmittelbar vor run.
    class VorErstemKnoten(Exception):
        pass
    def fake_run(state, **kw):
        assert state["pruefer_override"] == [(0, "opencode", "mA"), (1, "claude", "mB")]
        assert state["pruefer_paar_fest"] == [] and state["pruefer_paar_bauer"] is None
        raise VorErstemKnoten
    monkeypatch.setattr(gp, "run", fake_run)
    with pytest.raises(VorErstemKnoten):
        gp.main(["--welle-id", "TEST-pruefer", "--set-id", "ticket-1529",
                 "--von", "pruefung", "--native", "claude", "--prompt-file", "p.md",
                 "--pruefer-override", "1=claude:mB", "--pruefer-override", "0=opencode:mA"])


class FakeCompletedProcess:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


@pytest.mark.parametrize("schreibweise", ["relativ", "symlink"])
@pytest.mark.parametrize("segment,ok", [("1301", True), ("999", False)])
def test_b1_dach_sicherung_auch_relativ_und_via_symlink(
        tmp_path, monkeypatch, schreibweise, segment, ok):
    main = tmp_path / "Repo"
    ziel = tmp_path / "Repo.worktrees" / segment
    ziel.mkdir(parents=True)
    if schreibweise == "symlink":
        alias = tmp_path / "alias"
        try:
            lege_verzeichnis_alias(alias, ziel)
        except OSError as exc:
            pytest.skip(f"Verzeichnis-Alias (Symlink/Junction) nicht verfuegbar: {exc}")
        wurzel = str(alias)
    else:
        monkeypatch.chdir(tmp_path)
        wurzel = "Repo.worktrees/" + segment
    monkeypatch.setattr(gp, "os", types.SimpleNamespace(**{**vars(_os), "name": "posix"}))
    monkeypatch.setattr(gp._wurzeln, "DEFAULT_MAIN_ROOT", str(main))
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **k: FakeCompletedProcess(
        stdout="ticket/1301-probe\n"))
    nr, grund = gp.ticket_nr_aus_ordner(wurzel)
    assert (nr == "1301") is ok
    if not ok:
        assert "Ordnername '999' passt nicht" in grund
    assert gp.pruefe_ticket_zweig({"workspace_root": wurzel,
                                  "welle_id": "ticket-1301"})[0] is ok


@pytest.mark.parametrize("wurzel", ["../repo.worktrees/999", "/home/user/alias"])
def test_b1_kanonische_dach_sicherung_ohne_symlink_privileg(monkeypatch, wurzel):
    import posixpath
    def realpath(pfad):
        return "/home/user/repo.worktrees/999" if pfad == wurzel else posixpath.normpath(pfad)
    monkeypatch.setattr(gp, "os", types.SimpleNamespace(
        **{**vars(_os), "name": "posix", "path": types.SimpleNamespace(
            **{**vars(posixpath), "realpath": realpath})}))
    monkeypatch.setattr(gp._wurzeln, "DEFAULT_MAIN_ROOT", "/home/user/repo")
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **k: FakeCompletedProcess(
        stdout="ticket/1301-probe\n"))
    nr, grund = gp.ticket_nr_aus_ordner(wurzel)
    assert nr is None and "Ordnername '999' passt nicht" in grund
    assert not gp.pruefe_ticket_zweig({"workspace_root": wurzel,
                                      "welle_id": "ticket-1301"})[0]


# W-KSBAU-2 (#3544): Test-IDs ortsneutral, die alten IDs mit festem Werkstatt-Pfad sind per `Test-entfernt:` abgemeldet; die Faelle bleiben.
@pytest.mark.parametrize("main", ["/home/user/repo", _L + "/Repo"], ids=["home-repo", "laufwerk-repo"])
@pytest.mark.parametrize("rest,ok", [
    (".worktrees/1301", True), (".worktrees/999", False),
    (".worktrees/1301/sub", False),
    ("/arbeit/ticket/1301-probe", True),
    (".worktrees-fremd/999", True),
])
def test_b1_ticket_ordnervergleich_nur_unter_dem_dach(monkeypatch, main, rest, ok):
    monkeypatch.setattr(gp, "os", types.SimpleNamespace(**{**vars(_os), "name": "posix"}))
    wurzel = main + rest
    monkeypatch.setattr(gp._wurzeln, "DEFAULT_MAIN_ROOT", main)
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **k: FakeCompletedProcess(
        stdout="ticket/1301-probe\n"))
    nr, grund = gp.ticket_nr_aus_ordner(wurzel)
    if ok:
        assert (nr, grund) == ("1301", "")
    else:
        assert nr is None and "Ordnername" in grund
    state = {"workspace_root": wurzel, "welle_id": "ticket-1301"}
    assert gp.pruefe_ticket_zweig(state)[0] is ok
    state["welle_id"] = "ticket-999"
    assert gp.pruefe_ticket_zweig(state)[0] is False


@pytest.mark.parametrize("rest,ok", [
    (".worktrees/1301", True), (".worktrees/999", False),
    ("/arbeit/ticket/1301-probe", False),
    ("/anderswo/1301", True), ("/anderswo/999", False),
])
def test_b1_windows_ordnervergleich_bleibt_ueberall_scharf(monkeypatch, rest, ok):
    monkeypatch.setattr(gp, "os", types.SimpleNamespace(**{**vars(_os), "name": "nt"}))
    monkeypatch.setattr(gp._wurzeln, "DEFAULT_MAIN_ROOT", _L + "/Repo")
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **k: FakeCompletedProcess(
        stdout="ticket/1301-probe\n"))
    wurzel = _L + "/Repo" + rest
    nr, grund = gp.ticket_nr_aus_ordner(wurzel)
    assert (nr == "1301") is ok
    if not ok:
        assert "Ordnername" in grund
    assert gp.pruefe_ticket_zweig({"workspace_root": wurzel,
                                  "welle_id": "ticket-1301"})[0] is ok


@pytest.mark.parametrize("zweig", ["main", "HEAD", "ticket/1301-", "ticket/x-probe"])
def test_b1_ausserhalb_dach_bleibt_ticket_zweig_pflicht(monkeypatch, zweig):
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **k: FakeCompletedProcess(
        stdout=zweig + "\n"))
    nr, grund = gp.ticket_nr_aus_ordner("/home/user/repo/arbeit/probe")
    assert nr is None and "kein Ticket-Zweig" in grund


# ---------------------------------------------------------------------------
# W-GRAPH-ERSTLAUF-1 — Schreibdurchgriff auf den produktiven Hauptordner
# geschlossen: kein Test dieser Datei benutzt den Vorgabewert — jeder
# gp.main/gp.run-Pfad mit Schreibmoeglichkeit bekommt einen --main-root auf
# einen Wegwerf-Ordner (die autouse-Fixture unten zieht DEFAULT_MAIN_ROOT dorthin).
# W-ABBAU-11: die Sperrtafel gibt es nicht mehr; der Waechter gegen den
# Schreibdurchgriff auf sie ist mit ihr entfallen.
# ---------------------------------------------------------------------------


def _wegwurf_main_root(tmp_path):
    """Liefert den Wegwerf-Ordner als --main-root."""
    return str(tmp_path)


@pytest.fixture(autouse=True)
def _kein_echter_hauptordner(tmp_path_factory, monkeypatch):
    """WURZEL-FIX statt 14 Pflaster (Pruefer-Befund W-GRAPH-ERSTLAUF-1,
    2026-08-03: der Bau hatte nur 4 von 14 `gp.main`/`gp.run`-Stellen
    umgebogen).

    Jede Schreibstelle im Modul holt den Hauptordner nach demselben Muster:
    `state.get("main_root") or DEFAULT_MAIN_ROOT` (graph_prototype_w_graph2.py
    :393, :449, :836, :1180, :1214) — und `main()` nimmt denselben Wert als
    argparse-Vorgabe (:1335). Wird `DEFAULT_MAIN_ROOT` auf einen Wegwerf-Ordner
    gezogen, sind damit ALLE Stellen gedeckt, auch kuenftig neu dazukommende.
    Die expliziten `_wegwurf_main_root(...)`-Uebergaben einzelner Tests bleiben
    daneben gueltig; sie sind ein zweiter Riegel, kein Widerspruch.

    Tests, die den echten Hauptordner brauchen, umgehen das bewusst NICHT ueber
    `gp.DEFAULT_MAIN_ROOT`, sondern ueber `wurzeln.DEFAULT_MAIN_ROOT`."""
    root = tmp_path_factory.mktemp("wegwurf-hauptordner")
    monkeypatch.setattr(gp, "DEFAULT_MAIN_ROOT", str(root))
    return str(root)


@pytest.fixture(scope="module", autouse=True)
def _docwacht_kern_vorladen():
    """Befund (PR #3825, Merge-Warteschlange): `gp._docwacht_kern_lokal()` laedt den
    Waechter-Kern beim ersten Aufruf; dessen Modul-Kopf importiert bauplan_lookup,
    papier_check, papier_pfade (wurzeln.py macht beim ersten Import einen git-Aufruf
    `rev-parse --show-toplevel`). Geschieht das erste Laden innerhalb eines von einem
    Test gepatchten `subprocess.run`, zaehlt der Test den fremden Aufruf mit
    (Ergebnis von der Importreihenfolge abhaengig). Darum hier einmal VOR jedem Patch laden."""
    gp._docwacht_kern_lokal()
    # Gleiche Ursache: `import kontra` laeuft in gp erst beim ersten Treue-/Kontra-Pfad
    # (kontra.py:34 -> wurzeln.arbeitsbaum() -> git rev-parse) und kollidiert mit dem Patch.
    __import__("kontra")  # Nur Vorladen; kein unbenutzter Import fuer pyflakes.
    yield


# ---------------------------------------------------------------------------
# Test A: Graph-Struktur — Knotenkette bis zur Landung, kein eigener Merge.
# ---------------------------------------------------------------------------


def test_graph_structure_vierzehn_knoten_endet_mit_abschluss():
    """W-GRAPH-5 (A4/14) erweitert: aus der geraden Kette wird ein Graph mit
    Zyklen. SYS-GRAPH-STUFE1 E3 haengt `plan_node` VOR build_node (Vor-Bau-Gate),
    SYS-GRAPH-STUFE2 E4 haengt `uebernahme_node` ZWISCHEN build_node und
    test_node (Uebernahme-Tor), W-GRAPH-WB2 fuegt `claim_node` (Claim + Grant +
    Lease) NACH dem Antwort-Halt ein. W-GRAPH-WB3 fuegt `kontra_node` +
    `gegencheck_node` als Vorfeld ein (Kontra -> Treue -> Plan-GC; ohne
    statischen Halt). W-GRAPH-B7 fuegt `plandoc_node` (Plan schreiben lassen)
    VOR kontra_node ein.

    W-GRAPH-KNOTEN-STEUERUNG-1 (E2, Hans 2026-10-23: „ein Halt ist durch
    Haltepunkte nach Belieben ersetzt"): der feste `bau_go_node` ist
    ABGESCHAFFT; stattdessen sitzt `antwort_halt_node` (der EINE dynamische
    Halt, nur bei offenen Punkten, R11) zwischen treue_node und gegencheck_node.
    Erwartet waren DREIZEHN Knoten und bedingte Kanten.

    E4-Nachzug, bewusst: die frueher gepruefte direkte Kante
    build_node -> test_node gibt es NICHT mehr. Sie waere seit E4 ein
    Umgehungsweg am Tor vorbei; der Test verlangt jetzt ausdruecklich ihre
    Abwesenheit, statt ihre Anwesenheit.

    W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: `claim_node` entfaellt (Ticket-Ordner statt
    Sperrtafel); gegencheck_node bzw. plan_node fuehren direkt zu build_node.

    W-GRAPH-ABSCHLUSS-KNOTEN-1 E3: `commit_node` sitzt zwischen uebernahme_node
    und test_node, `abschluss_node` ist das Ende (ein Aufruf von `landen`).
    E12 ergaenzt `beispiel_node`: erwartet sind jetzt FUENFZEHN Knoten.
    Weiterhin traegt kein Knoten einen
    eigenen Merge; der einzige Weg hinaus ist `abschluss_node`."""
    compiled = gp.build_graph()
    g = compiled.get_graph()

    node_names = set(g.nodes.keys())
    expected_core_nodes = {
        "plan_node", "kontra_node", "treue_node", "antwort_halt_node",
        "gegencheck_node", "build_node", "uebernahme_node",
        "test_node", "pruefen_node", "eskalation_node", "abbruch_node",
        "plandoc_node", "commit_node", "abschluss_node", "beispiel_node",
    }
    assert len(expected_core_nodes) == 15
    assert expected_core_nodes.issubset(node_names)
    assert "bau_go_node" not in node_names  # der Knoten ist abgeschafft (E2)
    assert "claim_node" not in node_names   # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2

    # Nur START/END plus die fuenfzehn erwarteten Knoten - keine weiteren.
    non_special = node_names - {"__start__", "__end__"}
    assert non_special == expected_core_nodes

    edge_pairs = {(e.source, e.target) for e in g.edges}
    # E3: Eingangs-Kante ist umgehaengt auf plan_node (Vor-Bau-Gate).
    assert ("__start__", "plan_node") in edge_pairs
    # E4: der Weg zum Test fuehrt ueber das Uebernahme-Tor. Die alte direkte
    # Kante MUSS weg sein, sonst waere das Tor umgehbar.
    assert ("build_node", "uebernahme_node") in edge_pairs
    assert ("build_node", "test_node") not in edge_pairs
    assert ("test_node", "eskalation_node") in edge_pairs
    assert ("pruefen_node", "eskalation_node") in edge_pairs
    assert ("abbruch_node", "__end__") in edge_pairs
    assert ("abschluss_node", "__end__") in edge_pairs

    # Bedingte Kanten sind jetzt vorhanden - GENAU von eskalation_node
    # (Zyklen-Verzweigung), plan_node (A3-Gate), uebernahme_node (E4) sowie
    # kontra_node/treue_node/antwort_halt_node/gegencheck_node (Vorfeld-Kette;
    # WB3). W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: claim_node ist keine Quelle mehr.
    bedingte = {(e.source, e.target) for e in g.edges if e.conditional}
    assert bedingte, "es muss bedingte Kanten geben (Zyklen statt gerader Kette)"
    assert {src for src, _ in bedingte} == {
        "eskalation_node", "plan_node",
        "uebernahme_node", "commit_node", "kontra_node", "treue_node",
        "antwort_halt_node", "gegencheck_node", "plandoc_node", "beispiel_node",
        "pruefen_node"}
    assert ("pruefen_node", "abbruch_node") in bedingte
    assert ("pruefen_node", "eskalation_node") in bedingte
    # E4-Nachzug: das Re-Test-Ziel heisst jetzt `uebernahme_node` statt
    # `test_node` — der Re-Test-Weg (TEST_STALE) fuehrt seit Gegencheck-Runde 4
    # ebenfalls durchs Uebernahme-Tor. `test_node` als direktes Eskalations-Ziel
    # MUSS weg sein, sonst waere der alte Umgehungsweg weiter offen.
    for ziel in ("build_node", "uebernahme_node", "pruefen_node",
                 "abbruch_node", "abschluss_node", "__end__"):
        assert ("eskalation_node", ziel) in bedingte
    assert ("eskalation_node", "test_node") not in bedingte
    # E3-Gate: plan_node routet weiter zu Pruef-Kette bzw. blockend zu END.
    assert ("plan_node", "__end__") in bedingte
    # STEUERUNG: plan_node fuehrt in die Pruef-Kette bzw. (ohne Vorfeld) zum
    # Bau; der Halte-Knoten ist nicht mehr fest verdrahtet (E2).
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: die Anmeldung (claim_node) entfaellt,
    # plan_node fuehrt ohne Vorfeld direkt zu build_node.
    assert ("plan_node", "kontra_node") in bedingte
    assert ("plan_node", "plandoc_node") in bedingte
    assert ("plan_node", "build_node") in bedingte
    assert all("claim_node" not in (q, z) for q, z in edge_pairs)
    # E4-Gate: uebernahme_node routet weiter zum Commit bzw. blockend zu END;
    # den Test erreicht nur, was commit_node durchlaesst (E3).
    assert ("uebernahme_node", "commit_node") in bedingte
    assert ("uebernahme_node", "__end__") in bedingte
    assert ("uebernahme_node", "test_node") not in edge_pairs
    assert ("commit_node", "test_node") in bedingte
    assert ("commit_node", "__end__") in bedingte
    # Der Abschluss ist ueber die Eskalation erreichbar, (SYS-GRAPH-PFLEGE-01
    # E1, Einstieg `--von landung`) ueber plan_node und (SYS-GRAPH-PFLEGE-01
    # E1 b2, Vertrag B2) nach Hans' Go am Regel-Halt ueber antwort_halt_node;
    # E2 #2221: dazu `antwort_halt_node` (`go` am Audit-Halt = Audit-GO-Weg);
    # er fuehrt nur zu END.
    assert {q for q, z in edge_pairs if z == "abschluss_node"} == {
        "eskalation_node", "plan_node", "antwort_halt_node"}
    for ziel in ("treue_node", "gegencheck_node", "test_node", "pruefen_node",
                 "abschluss_node"):
        assert ("plan_node", ziel) in bedingte
    assert {z for q, z in edge_pairs if q == "abschluss_node"} == {"__end__"}
    # Vorfeld-Kette: kontra_node -> treue_node -> antwort_halt_node ->
    # gegencheck_node -> build_node (Freigabe) bzw. blockend zu END.
    # (W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: frueher -> claim_node.)
    assert ("kontra_node", "treue_node") in bedingte
    assert ("treue_node", "antwort_halt_node") in bedingte
    assert ("antwort_halt_node", "gegencheck_node") in bedingte
    assert ("antwort_halt_node", "__end__") in bedingte
    assert ("treue_node", "gegencheck_node") not in edge_pairs
    assert ("kontra_node", "__end__") in bedingte
    assert ("gegencheck_node", "build_node") in bedingte
    assert ("gegencheck_node", "__end__") in bedingte
    # E12: nach Beispiel-Abnahme geht es vom Antwort-Halt direkt zum Bau;
    # zurueck fuehrt zum Test-Schreiber, der Beispiel-Knoten selbst kann enden.
    for quelle in ("plan_node", "gegencheck_node", "antwort_halt_node"):
        assert (quelle, "beispiel_node") in bedingte
    for ziel in ("antwort_halt_node", "build_node", "__end__"):
        assert ("beispiel_node", ziel) in bedingte
    assert ("antwort_halt_node", "build_node") in bedingte
    for quelle in ("kontra_node", "treue_node"):
        assert (quelle, "build_node") not in edge_pairs
    # E2 #2221: auch der Audit-Halt (`bindet`) fuehrt vom Antwort-Halt zum Bau.
    assert ("antwort_halt_node", "build_node") in bedingte
    assert ("eskalation_node", "antwort_halt_node") in bedingte
    # W-b7: plan_node -> plandoc_node (nur mit Plan-Auftrag, route_nach_plan);
    # plandoc_node fuehrt NUR zu kontra_node bzw. blockend zu END — nie am
    # Vorfeld oder Bau vorbei.
    assert ("plandoc_node", "kontra_node") in bedingte
    assert ("plandoc_node", "__end__") in bedingte
    for ziel in ("gegencheck_node", "build_node"):
        assert ("plandoc_node", ziel) not in edge_pairs

    # Explizit: kein Merge-Knoten/-Kante irgendeiner Form.
    for name in node_names:
        assert "merge" not in name.lower()
    for e in g.edges:
        assert "merge" not in str(e.source).lower()
        assert "merge" not in str(e.target).lower()


# ---------------------------------------------------------------------------
# Test B: Reissleine — welle_id ohne TEST-Praefix bricht VOR jedem
# subprocess.run ab.
# ---------------------------------------------------------------------------


def test_reissleine_blocks_non_test_welle_before_subprocess():
    state = _base_state(welle_id="W-ECHT-1")

    with patch.object(subprocess, "run") as fake_run:
        with pytest.raises(RuntimeError):
            gp.run(state)
        assert fake_run.call_count == 0

    with patch.object(subprocess, "run") as fake_run:
        with pytest.raises(RuntimeError):
            gp.main(
                [
                    "--welle-id",
                    "W-ECHT-1",
                    "--konzept-doc", "keins", "--hauptplan-doc", "plan.md",
                    "--set-id",
                    "ticket-9002",
                    "--build-cli",
                    "opencode",
                    "--build-model",
                    "m",
                    "--build-task-file",
                    "t.md",
                    "--build-out-dir",
                    "out",
                    "--test-path",
                    "tests/some_test.py",
                    "--native",
                    "claude",
                    "--prompt-file",
                    "p.md",
                ]
            )
        assert fake_run.call_count == 0


# ---------------------------------------------------------------------------
# Test C: Erfolgreicher Lauf — State traegt returncodes bis zum Ende;
# state-out-Datei ist nach jedem Knoten aktuell.
# ---------------------------------------------------------------------------


def test_successful_run_state_and_state_out_timing(tmp_path, monkeypatch):
    state_out = tmp_path / "state.json"
    assert not state_out.exists()

    state = _base_state()

    # _current_head_sha wird gemockt (kein echtes Git noetig, konstanter SHA
    # sowohl fuer den Stempel in test_node als auch fuer den Gate-Vergleich
    # in _check_test_gate -> Gate ist gruen).
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")

    aufrufe = []

    def fake_run(cmd, capture_output=True, text=True, **_kw):
        aufrufe.append(cmd)
        if len(aufrufe) > 1:
            stand = json.loads(state_out.read_text(encoding="utf-8"))
            assert stand["build_returncode"] == 0
            if len(aufrufe) == 3:
                assert stand["test_returncode"] == 0
        return FakeCompletedProcess(returncode=0, stdout="GO")

    with patch.object(subprocess, "run", side_effect=fake_run) as mocked:
        final_state = gp.run(state, state_out_path=str(state_out))
        assert mocked.call_count == 3

    assert final_state["build_returncode"] == 0
    assert final_state["test_returncode"] == 0
    assert final_state["test_commit_sha"] == "deadbeef"
    assert final_state["pruefen_returncode"] == 0

    assert state_out.exists()
    persisted = json.loads(state_out.read_text(encoding="utf-8"))
    assert persisted["build_returncode"] == 0
    assert persisted["test_returncode"] == 0
    assert persisted["pruefen_returncode"] == 0


# ---------------------------------------------------------------------------
# Test D: subprocess.run wird mit den exakt erwarteten argv-Listen aufgerufen.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("grund", [None, "Grund der Starter-Wahl"])
def test_nodes_call_expected_scripts_with_expected_argv(monkeypatch, grund):
    state = dict(_base_state(), wahl_grund=grund)
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")

    calls = []

    def fake_run(cmd, capture_output=True, text=True, **_kw):
        calls.append(cmd)
        return FakeCompletedProcess(returncode=0)

    with patch.object(subprocess, "run", side_effect=fake_run):
        gp.run(state)

    assert len(calls) == 3
    build_cmd, test_cmd, pruefen_cmd = calls

    if grund is not None:
        i = build_cmd.index("--wahl-grund")
        assert build_cmd[i + 1] == grund
        build_cmd = build_cmd[:i] + build_cmd[i + 2:]
    else:
        assert "--wahl-grund" not in build_cmd
    assert build_cmd == [
        sys.executable,
        str(gp.BUILD_SCRIPT),
        "--cli",
        "opencode",
        "--model",
        "some-model",
        "--task-file",
        "task.md",
        "--out-dir",
        "out",
        "--welle-id",
        "TEST-w-graph-2",
        "--set-id",
        "ticket-9002",
    ]

    assert test_cmd == [
        sys.executable,
        "-m",
        "pytest",
        "tests/some_test.py",
    ]

    # SYS-PRUEFER-BAUER-01: `_base_state` traegt `build_model` — der Bau-Name
    # reist deshalb MIT. Der Gegenfall (kein Bauer -> argv byte-gleich zu vor
    # dieser Welle: nur `--bau-modell` faellt weg) steht als eigener Test darunter.
    # E3: `--prompt-file` (Index 5) zeigt auf eine Temp-Kopie, nicht auf den
    # Originalpfad; der Pfad wird deshalb getrennt (Zusicherung unten) und
    # nicht gegen sich selbst verglichen.
    assert pruefen_cmd[:5] == [
        sys.executable,
        str(gp.GEGENCHECK_SCRIPT),
        "--native",
        "claude",
        "--prompt-file",
    ]
    assert pruefen_cmd[5] != state["prompt_file"]
    assert pruefen_cmd[6:] == [
        "--pruef-art",
        "audit",
        # #3236: neue Audit-Pflichtangaben, unveraenderter Bau-Modell-Vertrag.
        "--audit-workspace-root",
        str(gp.arbeits_wurzel(state)),
        "--audit-ticket",
        "9002",
        "--bau-modell",
        "some-model",
    ]


def test_pruefen_argv_ohne_bau_modell_ohne_bau_modell_flag(monkeypatch):
    """SYS-PRUEFER-BAUER-01, Nicht-Regression: ohne Bauer keine neue Angabe.

    Faellt der Bau-Name weg, fehlt nur `--bau-modell`; die uebrigen argv-Teile
    bleiben unveraendert. `--prompt-file` zeigt seit E3 auf eine Temp-Kopie
    des Auftrags (mit Diff), die mit dem Original-Auftrag beginnt.

    Vormals test_pruefen_argv_ohne_bau_modell_byte_gleich (umbenannt in SYS-GRAPH-PFLEGE-01 E3, Ticket #2222: der Pruef-Auftrag ist seit E3 immer eine Temp-Kopie mit Diff, daher nicht mehr byte-gleich).
    """
    state = _base_state()
    state["build_model"] = ""          # kein Bauer im Spiel
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")
    calls = []
    kopien = []

    def fake_run(cmd, capture_output=True, text=True, **_kw):
        calls.append(list(cmd))
        if "--prompt-file" in cmd:
            with open(cmd[cmd.index("--prompt-file") + 1], encoding="utf-8") as f:
                kopien.append(f.read())
        return FakeCompletedProcess(returncode=0)

    with patch.object(subprocess, "run", side_effect=fake_run):
        gp.run(state)

    pruefen_cmd = calls[-1]
    assert "--bau-modell" not in pruefen_cmd
    assert pruefen_cmd[:5] == [
        sys.executable,
        str(gp.GEGENCHECK_SCRIPT),
        "--native",
        "claude",
        "--prompt-file",
    ]
    # #3236: nur --bau-modell entfaellt; Audit-Kontext bleibt Pflicht.
    assert pruefen_cmd[6:] == [
        "--pruef-art", "audit", "--audit-workspace-root",
        str(gp.arbeits_wurzel(state)), "--audit-ticket", "9002"]
    assert len(pruefen_cmd) == 12
    # Temp-Kopie, nicht der Originalpfad. Der Auftrag stammt hier aus dem
    # conftest-Ersatz (`AUFTRAG (Test-Ersatz)`, tests/conftest.py:448).
    assert pruefen_cmd[5] != state["prompt_file"]
    assert kopien and kopien[-1].startswith("AUFTRAG")


# ---------------------------------------------------------------------------
# pruefen_node laeuft IMMER, auch wenn build_returncode != 0 (kein
# Kurzschluss - build_node->test_node->pruefen_node ist eine feste Kette
# ohne bedingte Kanten).
# ---------------------------------------------------------------------------


def test_pruefen_node_runs_even_when_build_failed(monkeypatch, tmp_path):
    state = _base_state()
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")

    calls = []

    def fake_run(cmd, capture_output=True, text=True, **_kw):
        calls.append(cmd)
        if len(calls) == 1:
            return FakeCompletedProcess(returncode=1)  # build_node schlaegt fehl
        return FakeCompletedProcess(returncode=0)  # test_node/pruefen_node laufen trotzdem

    with patch.object(subprocess, "run", side_effect=fake_run) as mocked:
        final_state = gp.run(state)
        # (a) test_node und pruefen_node/der gefakte subprocess.run werden
        # trotzdem aufgerufen (3 Knoten-Aufrufe insgesamt).
        assert mocked.call_count == 3

    # (b) alle Returncodes bleiben im Endzustand erhalten.
    assert final_state["build_returncode"] == 1
    assert final_state["test_returncode"] == 0
    assert final_state["pruefen_returncode"] == 0

    # (c) main()/die Exit-Logik liefert am Ende 1, weil build_ok False ist
    # (Test-Gate ist Warn-Modus, beeinflusst den Exit-Code NICHT).
    def fake_run_for_main(cmd, capture_output=True, text=True, **_kw):
        if str(gp.BUILD_SCRIPT) in cmd:
            return FakeCompletedProcess(returncode=1)
        return FakeCompletedProcess(returncode=0)

    with patch.object(subprocess, "run", side_effect=fake_run_for_main):
        exit_code = gp.main(
            [
                "--welle-id",
                "TEST-w-graph-2",
                "--set-id",
                "ticket-9002",
                "--build-cli",
                "opencode",
                "--build-model",
                "m",
                "--build-task-file",
                "t.md",
                "--build-out-dir",
                "out",
                "--test-path",
                "tests/some_test.py",
                "--native",
                "claude",
                "--prompt-file",
                "p.md",
                # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: --main-root entfaellt —
                # abbruch_node schreibt keinen Board-Vorschlag mehr; der
                # Waechter-Test unten bleibt der Riegel.
            ]
        )
    assert exit_code == 1


# ---------------------------------------------------------------------------
# Test-Gate ist reiner Warn-Modus: auch wenn es rot waere, laeuft
# pruefen_node trotzdem (kein Kurzschluss).
# ---------------------------------------------------------------------------


def test_pruefen_node_runs_even_when_test_gate_would_be_red(monkeypatch, capsys):
    state = _base_state()

    # Stempel-SHA weicht bewusst vom "aktuellen" SHA ab -> Gate waere STALE.
    shas = iter(["alt-sha", "neu-sha"])
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: next(shas))

    calls = []

    def fake_run(cmd, capture_output=True, text=True, **_kw):
        calls.append(cmd)
        return FakeCompletedProcess(returncode=0)

    with patch.object(subprocess, "run", side_effect=fake_run) as mocked:
        final_state = gp.run(state)
        assert mocked.call_count == 3  # build, pytest, pruefen liefen alle

    assert final_state["pruefen_returncode"] == 0

    captured = capsys.readouterr()
    assert "[TEST-GATE]" in captured.out
    assert "STALE" in captured.out


# ---------------------------------------------------------------------------
# test_node: Reissleine + korrekte Rueckgabe (returncode + commit_sha) +
# korrekt durchgereichter test_path im pytest-Aufruf.
# ---------------------------------------------------------------------------


def test_test_node_reissleine_blocks_non_test_welle_before_subprocess():
    state = _base_state(welle_id="W-ECHT-1")

    with patch.object(subprocess, "run") as fake_run:
        with pytest.raises(RuntimeError):
            gp.test_node(state)
        assert fake_run.call_count == 0


def test_current_head_sha_raises_runtime_error_on_nonzero_returncode():
    with patch.object(
        subprocess,
        "run",
        return_value=FakeCompletedProcess(returncode=128, stdout="", stderr="fatal: not a git repository"),
    ):
        with pytest.raises(RuntimeError):
            gp._current_head_sha(Path("."))


def test_current_head_sha_raises_runtime_error_on_empty_stdout():
    with patch.object(
        subprocess,
        "run",
        return_value=FakeCompletedProcess(returncode=0, stdout="   ", stderr=""),
    ):
        with pytest.raises(RuntimeError):
            gp._current_head_sha(Path("."))


def test_wfix2_test_rot_namen_aus_pytest_ausgabe():
    assert gp._test_rot_namen("gruen", "Diagnose") == []
    assert gp._test_rot_namen(
        "FAILED tests/x.py::test_a - AssertionError\nERROR tests/y.py::test_b - Sammlung\n",
        "FAILED tests/x.py::test_a - doppelt\nERROR tests/z.py::test_c") == [
            "tests/x.py::test_a", "tests/y.py::test_b", "tests/z.py::test_c"]
    namen = [f"tests/x.py::test_{i}" for i in range(gp.TEST_LOG_FEHLER_MAX + 3)]
    assert gp._test_rot_namen("\n".join("FAILED " + n for n in namen), "") == (
        namen[:gp.TEST_LOG_FEHLER_MAX] + ["… und 3 weitere"])


@pytest.mark.parametrize("rc", [0, 1])
def test_wfix2_test_node_traegt_test_rot_namen_im_zustand(monkeypatch, rc):
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "abc123")
    monkeypatch.setattr(gp, "_fremd_projekt_datei", lambda cwd: False)
    calls = []
    def fake_run(*args, **kwargs):
        calls.append(args)
        return FakeCompletedProcess(rc, "FAILED tests/x.py::test_rot - Fehler")
    monkeypatch.setattr(gp.subprocess, "run", fake_run)
    state = dict(_base_state(), test_rot_namen=["tests/alt.py::test_alt"])
    result = gp.test_node(state)
    assert len(calls) == 1
    assert result["test_rot_namen"] == (["tests/x.py::test_rot"] if rc else [])


def test_test_node_writes_returncode_and_commit_sha(monkeypatch):
    state = _base_state()
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "abc123")

    with patch.object(
        subprocess, "run", return_value=FakeCompletedProcess(returncode=0)
    ) as mocked:
        result = gp.test_node(state)
        assert mocked.call_count == 1

    # W-GRAPH-5: test_node liefert zusaetzlich die Fingerabdruck-Zutat
    # (test_output_tail) und die Quelle fuer den Eskalations-Knoten.
    # SYS-GRAPH-STUFE2 E4 Fassung 6: dazu der Beleg, wie viele Testfaelle
    # wirklich liefen. Bei ABGESCHALTETEM Tor (dieser Fall, `_base_state` setzt
    # den Schalter nicht) wird er nicht erhoben -> None. Der Wert steht hier
    # ausdruecklich im erwarteten Ergebnis und nicht als Ausnahme daneben,
    # damit ein spaeter still hinzugefuegtes Feld weiter auffaellt.
    assert result == {
        "test_returncode": 0,
        "rot_tor_exit": 0,  # #3236: zentrale Attrappe, echter Graph-Wrapper
        "test_commit_sha": "abc123",
        "test_output_tail": [],
        # V7: E2 verlangt das additive Feld; der exakte Gesamtvergleich bleibt.
        "test_fremd_rot": [],
        # #4779: additiver Zustandsvertrag, gruener Lauf leert alte Namen.
        "test_rot_namen": [],
        # #5343: Fehlerblock des juengsten Testlaufs, bei Gruen leer.
        "test_rot_block": [],
        "test_gelaufen_anzahl": None,
        # Fassung 10: uebersprungene Faelle werden getrennt gefuehrt; bei
        # abgeschaltetem Tor wird auch dieser Wert nicht erhoben.
        "test_uebersprungen_anzahl": None,
        # SYS-FREMD-REPARATUR-01 W1 E3: pytest-Zweig (kein workspace_root im
        # state, im Bau-System-Repo gibt es keine Projekt-Datei) — keine
        # Art-Markierung, alles wie vor E3.
        "test_beleg_art": None,
        "letzte_quelle": "test",
    }


def test_test_node_passes_test_path_to_pytest_argv(monkeypatch):
    state = _base_state()
    state["test_path"] = "tests/some_other_test.py"
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "abc123")

    calls = []

    def fake_run(cmd, capture_output=True, text=True, **_kw):
        calls.append(cmd)
        return FakeCompletedProcess(returncode=0)

    with patch.object(subprocess, "run", side_effect=fake_run):
        gp.test_node(state)

    assert calls == [[sys.executable, "-m", "pytest", "tests/some_other_test.py"]]


# ---------------------------------------------------------------------------
# _check_test_gate: gruen (returncode=0 + SHA-Match), rot bei returncode!=0,
# rot bei SHA-Mismatch trotz returncode=0.
# ---------------------------------------------------------------------------


def test_check_test_gate_green_when_returncode_zero_and_sha_matches(monkeypatch):
    state = _base_state()
    state["test_returncode"] = 0
    state["test_commit_sha"] = "same-sha"
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "same-sha")

    ok, grund = gp._check_test_gate(state)
    assert ok is True
    assert grund == ""


def test_check_test_gate_red_on_nonzero_returncode(monkeypatch):
    state = _base_state()
    state["test_returncode"] = 1
    state["test_commit_sha"] = "same-sha"
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "same-sha")

    ok, grund = gp._check_test_gate(state)
    assert ok is False
    assert "ROT" in grund


def test_check_test_gate_red_on_stale_commit_despite_returncode_zero(monkeypatch):
    state = _base_state()
    state["test_returncode"] = 0
    state["test_commit_sha"] = "alt-sha"
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "neu-sha")

    ok, grund = gp._check_test_gate(state)
    assert ok is False
    assert "STALE" in grund


# ---------------------------------------------------------------------------
# Optionaler Smoke-Test: _parse_verdict() ueber alle bekannten
# gegencheck-Exit-Codes + einen unbekannten Code.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "returncode,expected",
    [
        (0, "GO"),
        (1, "LAUF-FEHLER"),
        (2, "NO-GO"),
        (3, "SECRET"),
        (4, "UNPARSBAR"),
        (99, "UNBEKANNT(99)"),
    ],
)
def test_parse_verdict_smoke(returncode, expected):
    assert gp._parse_verdict("irgendein stdout", returncode) == expected


# ---------------------------------------------------------------------------
# Version-Assert-Test: falsche langgraph.__version__/Metadata-Version
# schlaegt kontrolliert fehl, nicht stumm.
# ---------------------------------------------------------------------------


def test_version_mismatch_raises_runtime_error(monkeypatch):
    import importlib.metadata as im
    echt = im.version

    def fake_version(name):
        if name == "langgraph":
            return "0.0.1-fake"
        return echt(name)

    monkeypatch.setattr(im, "version", fake_version)

    with pytest.raises(RuntimeError):
        gp._check_langgraph_version()


def test_version_match_passes():
    # Sanity: mit der echten (gepinnten) Version darf nichts fliegen.
    gp._check_langgraph_version()


# ===========================================================================
# W-GRAPH-5 — Eskalation, Zyklen, Obergrenze, Reissleine
# ===========================================================================

import re  # noqa: E402

import eskalation as es  # noqa: E402


def _esk_state(welle_id="TEST-w-graph-5", aktiv=True):
    """Vollstaendiger State inkl. der W-GRAPH-5-Felder."""
    st = _base_state(welle_id=welle_id)
    st.update({
        "stufe": 0,
        "versuche_inhalt": 0,
        "versuche_infra": 0,
        "versuche_stale": 0,
        "modell_wechsel": 0,
        "fingerprint_historie": [],
        "pruefer_override": [],
        "wechsel_vermerk": [],          # W7/S7.1
        "effort_override": [],
        "bau_modell_override": None,
        "bau_cli_override": None,
        "pruefen_report": None,
        "eskalation_log": [],
        "abbruch_grund": None,
        # None -> run() stempelt den echten Lauf-Beginn (sonst risse die
        # Laufzeit-Grenze sofort, weil die Wanduhr weit vorne steht).
        "lauf_start_ts": None,
        "eskalation_aktiv": aktiv,
        "letzte_quelle": "",
        "naechstes_ziel": "",
        "test_gate_ok": None,
        "test_output_tail": [],
        # None statt eines Platzhalter-Strings: ein truthy Wert wuerde die
        # autouse-Fixture `_kein_echter_hauptordner` aushebeln, weil jede
        # Schreibstelle `state.get("main_root") or DEFAULT_MAIN_ROOT` liest
        # (Pruefer-Befund W-GRAPH-ERSTLAUF-1: diese Stelle war ungedeckt).
        "main_root": None,
    })
    return st


def _no_go_stdout():
    return json.dumps({
        "native": "claude", "native_key": "claude",
        "findings": [{"cli": "opencode", "model": "openai/gpt-5.6-sol",
                      "adapter_exit": 0, "returncode": 0, "verdict": "NO-GO",
                      "blockers": ["1. immer derselbe Blocker"]}],
        "exit_verdict": "NO-GO",
    })


def _fake_runner(pruefen_rc, pruefen_stdout, wahl_grund=None):
    """subprocess.run-Ersatz: build/pytest gruen, gegencheck nach Vorgabe.

    W-KONT-GRAPH-S2-BAU-1 (Test-Migration): traegt der Bau-Aufruf
    `--wahl-bericht`, schreibt die Attrappe den Bericht — genau das, was
    build.py im Normalbetrieb tut (Bericht nach der Wahl, VOR dem
    Modell-Lauf). Das gezogene Paar ist die Attrappen-Rotation
    ("opencode", "rotation-modell")."""
    calls = []

    def fake_run(cmd, capture_output=True, text=True, **_kw):
        calls.append(cmd)
        if str(gp.GEGENCHECK_SCRIPT) in cmd:
            return FakeCompletedProcess(returncode=pruefen_rc,
                                        stdout=pruefen_stdout)
        if "--wahl-bericht" in cmd:
            pfad = cmd[cmd.index("--wahl-bericht") + 1]
            with open(pfad, "w", encoding="utf-8") as datei:
                json.dump({"wahl": gp.WAHL_GEZOGEN,
                           gp.WAHL_BERICHT_FELD_CLI: "opencode",
                           gp.WAHL_BERICHT_FELD_MODEL: "rotation-modell",
                           **({"wahl_grund": wahl_grund} if wahl_grund is not None else {})},
                          datei)
        return FakeCompletedProcess(returncode=0, stdout="")

    return calls, fake_run


# ---------------------------------------------------------------------------
# 15: NO-GO -> erneuter Bau; zweites identisches NO-GO -> Stufe 2 (Modell-
# wechsel); drittes -> abbruch_node.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("grund", [None, "Grund des neuen Modells"])
def test_no_go_zyklus_stufe_1_2_dann_abbruch(monkeypatch, capsys, grund):
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")

    calls, fake_run = _fake_runner(2, _no_go_stdout(), wahl_grund=grund)
    start = _esk_state()
    start["wahl_grund"] = "Grund des alten Modells"
    with patch.object(subprocess, "run", side_effect=fake_run):
        final = gp.run(start)
        # E2 #2221: jedes belegte Audit-NO-GO haelt vor dem naechsten Bau;
        # `bindet` (Router-Urteil) setzt den Zyklus wie bisher fort.
        halte = 0
        while final.get("__interrupt__") and halte < 6:
            final = gp.run(_esk_state(), fortsetzen="bindet")
            halte += 1
    assert halte == 2   # je ein Halt vor Bau 2 und Bau 3

    # drei Bau-Laeufe, drei Pruef-Laeufe -> der Zyklus lief wirklich
    build_calls = [c for c in calls if str(gp.BUILD_SCRIPT) in c]
    pruef_calls = [c for c in calls if str(gp.GEGENCHECK_SCRIPT) in c]
    assert len(build_calls) == 3
    assert len(pruef_calls) == 3

    stufen = [e["stufe"] for e in final["eskalation_log"]
              if e["situation"] == "PRUEF_NO_GO"]
    # SYS-GRAPH-PFLEGE-01: die Audit-Runden-Grenze (max_audit_runden=2) greift
    # vor max_stufen; der dritte NO-GO bricht ab, die Stufe bleibt bei 2.
    assert stufen == [1, 2, 2]
    assert final["abbruch_grund"]
    assert "max_audit_runden=2" in final["abbruch_grund"]

    # Stufe 2 hat den Bauer gewechselt (Achse "modell" ist kein toter Code).
    # W-KONT-GRAPH-S2-BAU-1 (Test-Migration): der Wechsel-Bau laeuft nicht
    # mehr auf ein vom Graphen gewaehltes Paar (--cli/--model), sondern ueber
    # den Normalbetrieb (--modellwahl bauer) mit Ausschluss des genau
    # ausgefallenen Paares und Wahl-Bericht; das gezogene Paar ("opencode",
    # "rotation-modell" aus der Attrappen-Rotation) landet im Override.
    stufe2 = [e for e in final["eskalation_log"]
              if e["stufe"] == 2 and e["situation"] == "PRUEF_NO_GO"][0]
    assert stufe2["achse"] == "modell" and stufe2["slot"] == "bauer"
    assert final["bau_modell_override"] == "rotation-modell"
    assert final["bau_cli_override"] == "opencode"
    assert final["bau_wahl_lage"] == "gezogen"
    assert final["bau_wechsel_ausschluss"] is None   # verbraucht
    letzter_bau = build_calls[2]
    assert "--modellwahl" in letzter_bau and "bauer" in letzter_bau
    assert letzter_bau[letzter_bau.index("--bau-ausschluss") + 1] == \
        "modell=opencode:some-model"
    assert "--wahl-bericht" in letzter_bau
    assert "--model" not in letzter_bau and "--cli" not in letzter_bau

    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: frueher "GENAU EIN proposals-Eintrag";
    # der Board-Vorschlag entfaellt. Dieselbe Aussage (abbruch_node lief genau
    # einmal) jetzt ueber die laute stderr-Zeile.
    assert capsys.readouterr().err.count("[ESKALATION-ABBRUCH]") == 1
    assert final["wahl_grund"] == "Grund des alten Modells"
    assert final["bau_grund_override"] == grund
    # Nach Fortsetzen muss auch der naechste feste Bau den neuen Grund tragen.
    with patch.object(subprocess, "run", side_effect=fake_run):
        gp.build_node(final)
    fest = [c for c in calls if str(gp.BUILD_SCRIPT) in c][-1]
    assert fest[fest.index("--model") + 1] == "rotation-modell"
    if grund is None:
        assert "--wahl-grund" not in fest
    else:
        assert fest[fest.index("--wahl-grund") + 1] == grund


# ---------------------------------------------------------------------------
# 16: abbruch_node - der Grund geht laut nach stderr, abbruch_grund bleibt.
# W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: kein Board-Vorschlag mehr (Marker,
# Zeitstempel, lock_blocked, append_proposal-Absturz entfallen ersatzlos).
# ---------------------------------------------------------------------------


def test_abbruch_node_meldet_substanz_laut_ohne_board(monkeypatch, capsys):
    """W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: abbruch_node schreibt
    `[ESKALATION-ABBRUCH] <Substanz>` nach stderr und gibt genau
    `{"abbruch_grund": grund}` zurueck — kein Schreibweg aufs Board."""
    assert not hasattr(gp, "_append_proposal")
    state = _esk_state()
    state["abbruch_grund"] = "Obergrenze max_stufen=2 gerissen"
    state["eskalation_log"] = [{"stufe": 1, "situation": "PRUEF_NO_GO",
                                "fingerprint": "abc123abc123"}]
    out = gp.abbruch_node(state)

    assert out == {"abbruch_grund": "Obergrenze max_stufen=2 gerissen"}
    err = capsys.readouterr().err
    assert "[ESKALATION-ABBRUCH]" in err
    assert "Eskalations-Obergrenze erreicht." in err
    assert "Obergrenze max_stufen=2 gerissen" in err
    assert "abc123abc123" in err


# ---------------------------------------------------------------------------
# 17: Halte-Stellen — gelockerter Waechter der Konzept-Grenze F
#
# GELOCKERT am 2026-08-20 (SYS-GRAPH-PLANPHASE-01 E0, Hans-Bau-Go 2026-08-20),
# NICHT geloescht. Vorher verbot dieser Test das Wort `interrupt` in beiden
# Dateien und war damit der maschinelle Riegel der Konzept-Grenze F
# (KONZEPT_Bausystem_Zustandsmaschine_LangGraph.md, Abschnitt F):
# „Menschen-Entscheide … nicht ueber eine Pause im Ablauf".
#
# Zurueckgenommen ist genau das Verbot des Halts (Hans-Entscheid 2026-08-16,
# „Weg A"). NICHT zurueckgenommen ist sein Grund — kein Hans-Entscheid darf in
# die Wiederhol-Mechanik geraten. Genau dieser Rest ist es, was der Test ab
# jetzt bewacht; ein Test, der nach einer Lockerung nichts mehr pruefen kann,
# waere ein toter Gruen-Zustand und selbst ein Regelverstoss:
#
#   (a) `eskalation.py` bleibt frei von Halte-Stellen — unveraendert streng.
#       Das Eskalations-Modul IST die Wiederhol-Mechanik; ein Halt darin waere
#       woertlich der Fall, gegen den Grenze F gebaut wurde.
#   (b) Hans 2026-10-23 ersetzt die feste Bau-Go-Grenze: genau EIN dynamischer
#       Antwort-Halt nach Treue, Regie-Halte nach Belieben aus dem Steuer-Profil.
#       Der Wächter prüft weiter Aufrufe UND die Herkunft der statischen Halte.
#
# Gezaehlt werden AUFRUFE (`interrupt(` / `NodeInterrupt(`), nicht Erwaehnungen:
# nach der Lockerung duerfen Import, Typ-Annotation, `except Interrupt` und
# Kommentare vorkommen — sie halten nichts an. `KeyboardInterrupt` faellt per
# Wortgrenze heraus (kein Halt im Sinne dieses Tests, sondern Abbruch von aussen).
# ---------------------------------------------------------------------------

_HALT_AUFRUF_RE = re.compile(r"\b(?:Node)?interrupt\s*\(", re.I)
_HALT_MAX_IM_GRAPHEN = 1          # R7/R11, Hans 2026-10-23: ein dynamischer Halt


def _halt_aufrufe(pfad):
    text = pfad.read_text(encoding="utf-8")
    return [ln.strip() for ln in text.splitlines() if _HALT_AUFRUF_RE.search(ln)]


def test_keine_halte_stelle_im_eskalations_modul():
    """Unveraenderte Strenge: die Wiederhol-Mechanik haelt nie an."""
    treffer = _halt_aufrufe(REPO_ROOT / "scripts" / "eskalation.py")
    assert not treffer, "eskalation.py haelt an: %s" % treffer


def test_hoechstens_ein_halt_im_graphen():
    """Bestandsname erhalten; R7/R11 verlangt jetzt GENAU einen Antwort-Halt."""
    treffer = _halt_aufrufe(REPO_ROOT / "scripts" / "graph_prototype_w_graph2.py")
    assert len(treffer) == _HALT_MAX_IM_GRAPHEN, treffer
    baum = _ast.parse((REPO_ROOT / "scripts" / "graph_prototype_w_graph2.py").read_text(encoding="utf-8"))
    statisch = {}
    for node in _ast.walk(baum):
        if isinstance(node, _ast.Call):
            assert not {"interrupt_before", "interrupt_after"}.intersection(
                k.arg for k in node.keywords), "fester Halt am Aufruf statt Profil"
        if isinstance(node, _ast.Assign):
            for ziel in node.targets:
                if (isinstance(ziel, _ast.Subscript)
                        and isinstance(ziel.slice, _ast.Constant)
                        and ziel.slice.value in ("interrupt_before", "interrupt_after")):
                    statisch[ziel.slice.value] = _ast.unparse(node.value)
    assert statisch == {"interrupt_before": "_profil_halt_vor",
                        "interrupt_after": "_profil_halt_nach"}


# ---------------------------------------------------------------------------
# 18: abgeschaltete Eskalation -> exakt der heutige Durchlauf
# ---------------------------------------------------------------------------


def test_reissleine_eskalation_off_ergibt_heutigen_ablauf(monkeypatch):
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")
    calls, fake_run = _fake_runner(2, _no_go_stdout())   # NO-GO bliebe folgenlos

    with patch.object(subprocess, "run", side_effect=fake_run):
        final = gp.run(_esk_state(aktiv=False))

    assert len(calls) == 3                       # ein Bau, ein Test, eine Pruefung
    assert final["abbruch_grund"] is None
    assert final["eskalation_log"] == []
    assert final["stufe"] == 0


def test_reissleine_env_schaltet_eskalation_ab(monkeypatch):
    monkeypatch.setenv("KS_ESKALATION", "off")
    assert es.eskalation_aktiv(es.DEFAULT_POLICY, None) is False


# ---------------------------------------------------------------------------
# 19: recursion_limit gesetzt + ueber den eigenen Budgets; ein trotzdem
# geworfener GraphRecursionError endet auf dem Abbruch-Weg, nicht als Absturz.
# ---------------------------------------------------------------------------


def test_recursion_limit_liegt_ueber_den_eigenen_budgets():
    p = es.DEFAULT_POLICY
    limit = gp.recursion_limit(p)
    eigene = p["max_versuche_gesamt"] + p["max_stale"] + p["max_modell_wechsel"]
    assert limit > eigene * 4


def test_recursion_limit_wird_in_die_config_gereicht(monkeypatch):
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")
    gesehen = {}
    geloescht = []

    class FakeSpeicher:
        # E2: `run()` raeumt vor einem neuen Lauf den Faden ab. Der Doppelgaenger
        # muss die Faehigkeit haben — fehlt sie, bricht `_faden_abraeumen`
        # ABSICHTLICH laut ab (siehe dort).
        def delete_thread(self, thread_id):
            geloescht.append(thread_id)

    class FakeCompiled:
        checkpointer = FakeSpeicher()

        def get_state(self, config):
            # W-b6 (Bauteil 4): die „wartet?"-Abfrage vor dem Abraeumen — der
            # Doppelgaenger hat keinen gespeicherten Halt (leerer Snapshot).
            return type("S", (), {"values": None, "next": (), "tasks": ()})()

        def invoke(self, state, config=None):
            gesehen.update(config or {})
            return dict(state)

        def stream(self, state, config=None, stream_mode=None, **kw):
            yield self.invoke(state, config=config)

    monkeypatch.setattr(gp, "build_graph", lambda *a, **k: FakeCompiled())
    gp.run(_esk_state())
    assert gesehen["recursion_limit"] == gp.recursion_limit()
    # E2: ein neuer Lauf raeumt den Faden seiner Welle ab, bevor er startet.
    assert geloescht == [gesehen["configurable"]["thread_id"]]


def test_graph_recursion_error_endet_auf_dem_abbruch_weg(monkeypatch, capsys):
    from langgraph.errors import GraphRecursionError

    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")

    class ExplodingCompiled:
        checkpointer = type("S", (), {"delete_thread": lambda self, t: None})()

        def get_state(self, config):
            # W-b6 (Bauteil 4): die „wartet?"-Abfrage vor dem Abraeumen.
            return type("S", (), {"values": None, "next": (), "tasks": ()})()

        def invoke(self, state, config=None):
            raise GraphRecursionError("Limit erreicht")

        def stream(self, state, config=None, stream_mode=None, **kw):
            yield self.invoke(state, config=config)

    monkeypatch.setattr(gp, "build_graph", lambda *a, **k: ExplodingCompiled())
    final = gp.run(_esk_state())

    assert final["abbruch_grund"]
    assert "recursion_limit" in final["abbruch_grund"]
    assert "[ESKALATION-ABBRUCH]" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# 20: die TEST--Reissleine greift auch in den NEUEN Knoten.
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# W7/S7.1 — der Wechsel-Vermerk reist bis ins Befundpaket.
#
# Bis W7 endete er im Graph-Zustand: wer den Befund las, sah nur das
# eingesetzte Modell, nicht das abgeloeste und nicht den Grund.
# ---------------------------------------------------------------------------


def _vermerk(slot=0, alt="alt-modell", neu="neu-modell",
             grund="PRUEF_INFRA_SONST (infra)"):
    return {"slot": slot,
            "ersetzt": {"cli": "opencode", "model": alt},
            "ersatz": {"cli": "claude", "model": neu},
            "grund": grund}


def test_w7_vermerke_werden_angehaengt_statt_ersetzt(monkeypatch):
    """`pruefer_override` traegt die AKTUELLE Besetzung (ersetzt), der Vermerk
    ist die CHRONIK (haengt an). Ein Ersetzen loeschte den ersten Wechsel,
    sobald ein zweiter kommt."""
    monkeypatch.setattr(gp, "_check_test_gate", lambda st: (True, ""))
    monkeypatch.setattr(gp.eskalation, "lade_policy", lambda: gp.eskalation.DEFAULT_POLICY)

    class FakeEnt(types.SimpleNamespace):
        pass

    ent = FakeEnt(situation=gp.eskalation.Situation.PRUEF_INFRA_SONST,
                  ziel="pruefen", achse="modell", slot="pruefer",
                  neue_stufe=1, zaehler="infra", grund="Testfall",
                  fingerprint="fp1", abbruch=False, ruecksetzen=False,
                  pruefer_override=[(0, "claude", "neu-modell")],
                  effort_override=[], bau_ausschluss_art=None,
                  wechsel_vermerk=_vermerk(),
                  nicht_pruefbar=None, kontingent_bis=None)
    monkeypatch.setattr(gp.eskalation, "entscheide",
                        lambda *a, **k: ent)

    st = _esk_state()
    st["wechsel_vermerk"] = [_vermerk(alt="ganz-alt", neu="alt-modell")]
    up = gp.eskalation_node(st)
    assert len(up["wechsel_vermerk"]) == 2, up["wechsel_vermerk"]
    assert up["wechsel_vermerk"][0]["ersetzt"]["model"] == "ganz-alt"
    assert up["wechsel_vermerk"][1]["ersetzt"]["model"] == "alt-modell"
    # ... waehrend der Override ERSETZT wird (aktuelle Besetzung, keine Chronik)
    assert up["pruefer_override"] == [(0, "claude", "neu-modell")]


def _audit_ent(situation, **kw):
    werte = dict(situation=situation, ziel="bauen", achse="keine", slot="",
                 neue_stufe=1, zaehler="inhalt", grund="Testfall",
                 fingerprint="fpA", abbruch=False, ruecksetzen=False,
                 pruefer_override=[], effort_override=[],
                 bau_ausschluss_art=None, wechsel_vermerk=None,
                 nicht_pruefbar=None, kontingent_bis=None)
    werte.update(kw)
    return types.SimpleNamespace(**werte)


def test_eskalation_node_bucht_und_resettet_audit_nogo_runden(monkeypatch):
    """SYS-GRAPH-PFLEGE-01: PRUEF_NO_GO zaehlt +1 (Alt-Zustand ohne Feld = 0),
    andere Situationen nicht, GRUEN nach Pruefung setzt auf 0."""
    monkeypatch.setattr(gp, "_check_test_gate", lambda st: (True, ""))
    monkeypatch.setattr(gp.eskalation, "lade_policy",
                        lambda: gp.eskalation.DEFAULT_POLICY)
    S = gp.eskalation.Situation
    aktuell = {}

    monkeypatch.setattr(gp.eskalation, "entscheide", lambda *a, **k: aktuell["e"])

    st = _esk_state()
    st.pop("audit_nogo_runden", None)
    aktuell["e"] = _audit_ent(S.PRUEF_NO_GO)
    assert gp.eskalation_node(st)["audit_nogo_runden"] == 1

    st["audit_nogo_runden"] = 1
    aktuell["e"] = _audit_ent(S.PRUEF_NO_GO)
    assert gp.eskalation_node(st)["audit_nogo_runden"] == 2

    for sit in (S.PRUEF_NO_GO_UNBELEGT, S.PRUEF_UNPARSBAR, S.TEST_ROT):
        aktuell["e"] = _audit_ent(sit)
        assert "audit_nogo_runden" not in gp.eskalation_node(st), sit

    st["audit_nogo_runden"] = 2
    aktuell["e"] = _audit_ent(S.GRUEN, ruecksetzen=True, ziel="ende",
                              zaehler="", neue_stufe=0)
    assert gp.eskalation_node(st)["audit_nogo_runden"] == 0

    # Abbruch-Entscheidung bucht nichts (kein weiterer Bau).
    aktuell["e"] = _audit_ent(S.PRUEF_NO_GO, abbruch=True, ziel="ende")
    up = gp.eskalation_node(st)
    assert "audit_nogo_runden" not in up
    assert up["abbruch_grund"] == "Testfall"


def test_abbruch_node_eigener_text_bei_audit_runden_grenze(capsys):
    state = _esk_state()
    state["abbruch_grund"] = ("Grenze max_audit_runden=2 gerissen: 2 Ueberarbeitungs-"
                              "Runden gegen belegte Audit-NO-GOs ohne GO — Audit-Runden-Grenze "
                              "erreicht, Router entscheidet nach Gewicht (Halt 5)")
    state["eskalation_log"] = [{"stufe": 1, "situation": "PRUEF_NO_GO",
                                "fingerprint": "abc123abc123"}]
    out = gp.abbruch_node(state)
    assert out == {"abbruch_grund": state["abbruch_grund"]}
    err = capsys.readouterr().err
    assert "Audit-Runden-Grenze erreicht" in err
    assert "Router entscheidet nach Gewicht (Halt 5)" in err and "entscheidet jetzt Hans" not in err
    assert "2 Ueberarbeitungs-Runden" in err
    assert "Eskalations-Obergrenze erreicht." not in err


def test_abbruch_node_text_nennt_die_policy_zahl(capsys):
    state = _esk_state()
    state["abbruch_grund"] = ("Grenze max_audit_runden=3 gerissen: 3 Ueberarbeitungs-"
                              "Runden gegen belegte Audit-NO-GOs ohne GO — Audit-Runden-Grenze "
                              "erreicht, Router entscheidet nach Gewicht (Halt 5)")
    state["eskalation_log"] = [{"stufe": 1, "situation": "PRUEF_NO_GO",
                                "fingerprint": "abc123abc123"}]
    gp.abbruch_node(state)
    err = capsys.readouterr().err
    assert "3 Ueberarbeitungs-Runden" in err
    assert "2 Ueberarbeitungs-Runden" not in err


def test_w7_override_des_anderen_slots_geht_nicht_verloren(monkeypatch):
    """AUDIT-BLOCKER W7-R7 (gpt-5.6-sol, Runde 5, angenommen — meine
    Zurueckweisung aus Runde 4 war nicht haltbar).

    `pruefer_override` traegt laut eigener Beschreibung "die AKTUELLE
    Besetzung". Vorher trug es nur die LETZTE Aenderung: Stufe 1 setzt Slot 0,
    Stufe 2 setzt Slot 1 — und Slot 0 fiel weg, wurde nicht mehr durchgereicht
    und bei der naechsten Ziehung still neu besetzt. Ein echter Pruefer-Wechsel
    ohne jeden Vermerk, also genau die Luecke, die W7 schliessen soll.
    """
    monkeypatch.setattr(gp, "_check_test_gate", lambda st: (True, ""))
    monkeypatch.setattr(gp.eskalation, "lade_policy",
                        lambda: gp.eskalation.DEFAULT_POLICY)
    ent = types.SimpleNamespace(
        situation=gp.eskalation.Situation.PRUEF_INFRA_SONST, ziel="pruefen",
        achse="modell", slot="pruefer", neue_stufe=2, zaehler="infra",
        grund="Testfall", fingerprint="fp2", abbruch=False, ruecksetzen=False,
        pruefer_override=[(1, "opencode", "slot1-neu")], effort_override=[],
        bau_ausschluss_art=None, wechsel_vermerk=_vermerk(slot=1),
        nicht_pruefbar=None, kontingent_bis=None)
    monkeypatch.setattr(gp.eskalation, "entscheide", lambda *a, **k: ent)

    st = _esk_state()
    st["pruefer_override"] = [(0, "claude", "slot0-frueher")]
    up = gp.eskalation_node(st)
    assert up["pruefer_override"] == [(0, "claude", "slot0-frueher"),
                                      (1, "opencode", "slot1-neu")], \
        up["pruefer_override"]


def test_w7_gleicher_slot_wird_ueberschrieben_nicht_verdoppelt(monkeypatch):
    """Die Zusammenfuehrung ist je SLOT — zweimal Slot 0 ergibt einen Eintrag."""
    monkeypatch.setattr(gp, "_check_test_gate", lambda st: (True, ""))
    monkeypatch.setattr(gp.eskalation, "lade_policy",
                        lambda: gp.eskalation.DEFAULT_POLICY)
    ent = types.SimpleNamespace(
        situation=gp.eskalation.Situation.PRUEF_INFRA_SONST, ziel="pruefen",
        achse="modell", slot="pruefer", neue_stufe=2, zaehler="infra",
        grund="Testfall", fingerprint="fp3", abbruch=False, ruecksetzen=False,
        pruefer_override=[(0, "claude", "slot0-neuer")], effort_override=[],
        bau_ausschluss_art=None, wechsel_vermerk=_vermerk(),
        nicht_pruefbar=None, kontingent_bis=None)
    monkeypatch.setattr(gp.eskalation, "entscheide", lambda *a, **k: ent)

    st = _esk_state()
    st["pruefer_override"] = [(0, "claude", "slot0-frueher")]
    up = gp.eskalation_node(st)
    assert up["pruefer_override"] == [(0, "claude", "slot0-neuer")]


def test_w4n2_effort_pin_zaehlt_nicht_als_modellwechsel(monkeypatch):
    """W4'-Nachzug 2 (Audit gpt-5.6-sol-fast): H1 pinnt bei einer reinen
    Denkstufen-Wiederholung (achse="effort") beide Pruefer-Slots per
    `pruefer_override` fest. Der Blocker aus W7-R7 zaehlte JEDEN Entscheid
    mit pruefer_override als Modellwechsel — eine reine Effort-Wiederholung
    haette damit `modell_wechsel` erhoeht und spaeter faelschlich
    `max_modell_wechsel` gerissen, obwohl kein Modell gewechselt wurde.

    Der Pin selbst muss aber UNVERANDERT durchgereicht werden (sonst zieht
    `_fuelle_paar` neu und das Paar driftet von den Effort-Werten).
    """
    monkeypatch.setattr(gp, "_check_test_gate", lambda st: (True, ""))
    monkeypatch.setattr(gp.eskalation, "lade_policy",
                        lambda: gp.eskalation.DEFAULT_POLICY)
    pins = [(0, "claude", "slot0-modell"), (1, "opencode", "slot1-modell")]
    ent = types.SimpleNamespace(
        situation=gp.eskalation.Situation.PRUEF_NO_GO, ziel="pruefen",
        achse="effort", slot="pruefer", neue_stufe=1, zaehler="inhalt",
        grund="Testfall Denkstufe", fingerprint="fp-effort", abbruch=False,
        ruecksetzen=False, pruefer_override=pins,
        effort_override=[(0, "high"), (1, "high")],
        bau_ausschluss_art=None, wechsel_vermerk=None,
        nicht_pruefbar=None, kontingent_bis=None)
    monkeypatch.setattr(gp.eskalation, "entscheide", lambda *a, **k: ent)

    st = _esk_state()
    st["modell_wechsel"] = 2  # bewusst ungleich 0: ein Verschieben muesste auffallen
    up = gp.eskalation_node(st)
    # KEIN Modellwechsel: der Zaehler bleibt unberuehrt (bei einem partiellen
    # State-Update heisst das: Schluessel gar nicht erst neu gesetzt).
    assert up.get("modell_wechsel", st["modell_wechsel"]) == 2, up
    # Die Durchreichung der Pins bleibt intakt (beide Slots, zusammengefuehrt).
    assert up["pruefer_override"] == pins, up["pruefer_override"]
    # Der Effort-Override reist wie bisher mit.
    assert up["effort_override"] == [(0, "high"), (1, "high")]


def test_w4n2_echter_modellwechsel_zaehlt_weiter(monkeypatch):
    """Gegenstueck: ein echter Wechsel (achse="modell") mit pruefer_override
    erhoeht `modell_wechsel` nach wie vor um GENAU 1 — das bisherige
    Verhalten fuer echte Wechsel bleibt unangetastet."""
    monkeypatch.setattr(gp, "_check_test_gate", lambda st: (True, ""))
    monkeypatch.setattr(gp.eskalation, "lade_policy",
                        lambda: gp.eskalation.DEFAULT_POLICY)
    ent = types.SimpleNamespace(
        situation=gp.eskalation.Situation.PRUEF_INFRA_SONST, ziel="pruefen",
        achse="modell", slot="pruefer", neue_stufe=1, zaehler="infra",
        grund="Testfall", fingerprint="fp-modell", abbruch=False,
        ruecksetzen=False, pruefer_override=[(0, "claude", "neu-modell")],
        effort_override=[], bau_ausschluss_art=None,
        wechsel_vermerk=_vermerk(),
        nicht_pruefbar=None, kontingent_bis=None)
    monkeypatch.setattr(gp.eskalation, "entscheide", lambda *a, **k: ent)

    st = _esk_state()
    st["modell_wechsel"] = 2
    up = gp.eskalation_node(st)
    assert up["modell_wechsel"] == 3, up
    assert up["pruefer_override"] == [(0, "claude", "neu-modell")]


def test_w7_ruecksetzung_leert_auch_die_vermerke(monkeypatch):
    """Der Vermerk gehoert zur Override-Familie. Bliebe er nach einem gruenen
    Pruef-Urteil stehen, meldete der naechste Befund einen Wechsel, der fuer
    diesen Lauf gar nicht mehr gilt."""
    monkeypatch.setattr(gp, "_check_test_gate", lambda st: (True, ""))
    monkeypatch.setattr(gp.eskalation, "lade_policy", lambda: gp.eskalation.DEFAULT_POLICY)
    ent = types.SimpleNamespace(
        situation=gp.eskalation.Situation.GRUEN, ziel="ende", achse="keine",
        slot="", neue_stufe=0, zaehler="", grund="GRUEN", fingerprint="",
        abbruch=False, ruecksetzen=True, pruefer_override=[],
        effort_override=[], bau_ausschluss_art=None, wechsel_vermerk=None,
        nicht_pruefbar=None, kontingent_bis=None)
    monkeypatch.setattr(gp.eskalation, "entscheide", lambda *a, **k: ent)

    st = _esk_state()
    st["wechsel_vermerk"] = [_vermerk()]
    up = gp.eskalation_node(st)
    assert up["wechsel_vermerk"] == []
    assert up["pruefer_override"] == []


def test_w7_pruefen_node_reicht_die_vermerke_an_gegencheck_durch(monkeypatch):
    """Das eigentliche Ziel von S7.1: der Vermerk verlaesst den Graph-Zustand."""
    gesehen = {}

    class Fertig:
        returncode = 0
        stdout = '{"exit_verdict": "GO"}'
        stderr = ""

    def fake_run(cmd, **kw):
        gesehen["cmd"] = list(cmd)
        return Fertig()

    monkeypatch.setattr(gp.subprocess, "run", fake_run)
    st = _esk_state()
    st["prompt_file"] = "irgendwas.txt"
    st["wechsel_vermerk"] = [_vermerk()]
    gp.pruefen_node(st)
    cmd = gesehen["cmd"]
    assert "--wechsel-vermerk" in cmd, cmd
    nutzlast = json.loads(cmd[cmd.index("--wechsel-vermerk") + 1])
    assert nutzlast["ersetzt"]["model"] == "alt-modell"
    assert nutzlast["grund"] == "PRUEF_INFRA_SONST (infra)"


def test_w7_lauf_wechsel_ueberlebt_die_naechste_pruef_runde(monkeypatch):
    """AUDIT-BLOCKER W7-R2 (openai/gpt-5.6-terra, 2026-08-10, angenommen).

    `pruefen_report` wird bei jedem Aufruf ersetzt. Ein Ersatz, den der
    Pruef-Lauf SELBST vorgenommen hatte, verschwand damit aus dem Befund der
    naechsten Runde — genau das "Schlucken", das S7.1 abschaffen soll.
    """
    befund = {"exit_verdict": "NO-GO", "wechsel_historie": [
        dict(_vermerk(alt="frueher-alt", neu="frueher-neu"), herkunft="lauf")]}

    class Fertig:
        returncode = 2
        stdout = json.dumps(befund)
        stderr = ""

    monkeypatch.setattr(gp.subprocess, "run", lambda cmd, **kw: Fertig())
    st = _esk_state()
    st["prompt_file"] = "irgendwas.txt"
    up = gp.pruefen_node(st)
    # Uebernommen — und als "vorrunde" umgeschrieben: die Aussage "ich habe den
    # Ausfall selbst gesehen" gilt nur fuer den Lauf, der sie gemacht hat.
    assert len(up["wechsel_vermerk"]) == 1
    assert up["wechsel_vermerk"][0]["herkunft"] == "vorrunde"
    assert up["wechsel_vermerk"][0]["ersetzt"]["model"] == "frueher-alt"


def test_w7_ausgefallener_befund_loescht_die_chronik_nicht(monkeypatch):
    """Ein Lauf ohne verwertbaren Befund ist kein Grund, eine bereits belegte
    Wechsel-Historie zu verlieren."""
    class Kaputt:
        returncode = 1
        stdout = "kein json"
        stderr = ""

    monkeypatch.setattr(gp.subprocess, "run", lambda cmd, **kw: Kaputt())
    st = _esk_state()
    st["prompt_file"] = "irgendwas.txt"
    st["wechsel_vermerk"] = [_vermerk()]
    up = gp.pruefen_node(st)
    assert up["wechsel_vermerk"] == [_vermerk()]


def test_w7_ohne_vermerk_ist_der_aufruf_byte_gleich_zu_vorher(monkeypatch):
    """Zusicherung wie bei A2.2/A3.1: ohne das neue Feld aendert sich nichts."""
    gesehen = {}

    class Fertig:
        returncode = 0
        stdout = '{"exit_verdict": "GO"}'
        stderr = ""

    monkeypatch.setattr(gp.subprocess, "run",
                        lambda cmd, **kw: (gesehen.update(cmd=list(cmd)), Fertig())[1])
    st = _esk_state()
    st["prompt_file"] = "irgendwas.txt"
    gp.pruefen_node(st)
    assert "--wechsel-vermerk" not in gesehen["cmd"], gesehen["cmd"]


def test_reissleine_greift_in_eskalation_und_abbruch_node():
    state = _esk_state(welle_id="W-ECHT-1")
    with patch.object(subprocess, "run") as fake_run:
        with pytest.raises(RuntimeError):
            gp.eskalation_node(state)
        with pytest.raises(RuntimeError):
            gp.abbruch_node(state)
        assert fake_run.call_count == 0


# ---------------------------------------------------------------------------
# ROUTER-NACHTRAG N3: ist abbruch_grund gesetzt, ist der Exit-Code 1 - auch
# wenn build und pruefen beide 0 melden. Unabhaengig von _check_test_gate.
# ---------------------------------------------------------------------------


def test_n3_abbruch_grund_erzwingt_exit_1(monkeypatch, tmp_path):
    def fake_run_graph(state_in, state_out_path=None, fortsetzen=None, **extra):
        final = dict(state_in)
        final.update({
            "build_returncode": 0,
            "test_returncode": 0,
            "test_commit_sha": "deadbeef",
            "pruefen_returncode": 0,
            "pruefen_verdict": "GO",
            "abbruch_grund": "Obergrenze max_stufen=2 gerissen",
            "eskalation_log": [{"stufe": 3, "grund": "Obergrenze"}],
        })
        return final

    argv = [
        "--welle-id", "TEST-w-graph-5", "--set-id", "ticket-9002",
        "--vorfeld-tor", "aus",
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", "t.md", "--build-out-dir", "out",
        "--test-path", "tests/some_test.py",
        "--native", "claude", "--prompt-file", "p.md",
        # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: --main-root entfaellt (kein
        # Schreibweg des Graphen in die Sperrtafel mehr).
    ]

    monkeypatch.setattr(gp, "run", fake_run_graph)
    assert gp.main(argv) == 1

    # Gegenprobe: ohne abbruch_grund waere derselbe Lauf Exit 0.
    def fake_run_ok(state_in, state_out_path=None, fortsetzen=None, **extra):
        final = fake_run_graph(state_in, state_out_path)
        final["abbruch_grund"] = None
        return final

    monkeypatch.setattr(gp, "run", fake_run_ok)
    assert gp.main(argv) == 0


# ---------------------------------------------------------------------------
# pruefen_node: Report-Parsing + Durchreichen der Overrides.
# ---------------------------------------------------------------------------


def test_pruefen_node_legt_report_in_den_state():
    state = _esk_state()
    with patch.object(subprocess, "run",
                      return_value=FakeCompletedProcess(returncode=2,
                                                        stdout=_no_go_stdout())):
        out = gp.pruefen_node(state)
    assert out["pruefen_report"]["exit_code"] == 2
    assert out["pruefen_report"]["findings"][0]["verdict"] == "NO-GO"
    assert out["letzte_quelle"] == "pruefung"


def test_pruefen_node_report_parse_fehler_ist_fail_closed():
    state = _esk_state()
    with patch.object(subprocess, "run",
                      return_value=FakeCompletedProcess(returncode=1,
                                                        stdout="kein JSON")):
        out = gp.pruefen_node(state)
    assert "parse_fehler" in out["pruefen_report"]
    assert es.classify(state, out["pruefen_report"], "pruefung") is \
        es.Situation.UNBEKANNT


def test_pruefen_node_reicht_overrides_durch():
    state = _esk_state()
    state["pruefer_override"] = [(0, "claude", "sonnet")]
    state["effort_override"] = [(1, "high")]
    calls = []

    def fake_run(cmd, capture_output=True, text=True, **_kw):
        calls.append(cmd)
        return FakeCompletedProcess(returncode=0, stdout="{}")

    with patch.object(subprocess, "run", side_effect=fake_run):
        gp.pruefen_node(state)

    assert "--pruefer-override" in calls[0]
    assert "0=claude:sonnet" in calls[0]
    assert "--effort-slot" in calls[0]
    assert "1=high" in calls[0]


# ---------------------------------------------------------------------------
# 22: SYS-GRAPH-PLANPHASE-01 E2 — dauerhafter Speicher, GENAU EIN Halt,
#     Wiederaufsetz-Einstieg.
# ---------------------------------------------------------------------------

import ast as _ast          # noqa: E402
import inspect as _inspect  # noqa: E402
import sqlite3 as _sqlite3  # noqa: E402
import textwrap as _textwrap  # noqa: E402
import tempfile as _tempfile  # noqa: E402
import shutil as _shutil      # noqa: E402


@pytest.fixture
def wt_tmp():
    """Ein Wegwerf-Ordner INNERHALB des Worktrees.

    Seit der E2-Nachbesserung (Befund 1) begrenzt `_checkpoint_db_pfad` den
    Checkpoint-Ort auf `REPO_ROOT`. Test-Datenbanken duerfen deshalb NICHT mehr
    im System-Temp (`tmp_path`) liegen — die Schranke lehnt das (zu Recht) ab.
    `_runtime/` ist der git-ignorierte Laufzeit-Ort; hier entsteht pro Test
    ein eigener Unterordner, der danach wieder verschwindet."""
    basis = REPO_ROOT / "_runtime" / "_pytest"
    basis.mkdir(parents=True, exist_ok=True)
    d = Path(_tempfile.mkdtemp(dir=str(basis)))
    try:
        yield d
    finally:
        _shutil.rmtree(d, ignore_errors=True)


@pytest.fixture(autouse=True)
def _checkpoint_vorgabe_isoliert(wt_tmp, monkeypatch):
    """#3639: Zwei Python-Vergleichslaeufe teilen sonst TEST-w-graph-5 samt Halt.

    Systemgrenze Dateispeicher: pro Test eigene echte SQLite-Datei; keine
    Graph-Entscheidung wird ersetzt. Der Produktivpfad-Vertrag bleibt separat.
    """
    monkeypatch.setattr(gp, "CHECKPOINT_DB_VORGABE", wt_tmp / "graph_checkpoints.sqlite")


def _e2_state(db_dir, welle_id="TEST-e2-halt", scharf=True):
    """ Fixture-State. W-GRAPH-KNOTEN-STEUERUNG-1 (E2): der feste Bau-Go-Knoten
    ist abgeschafft — `scharf` bedeutet jetzt das Profil `vor_bau` (statischer
    Haltepunkt vor build_node — W-GRAPH-ABSCHLUSS-KNOTEN-1 E2, frueher
    claim_node); die Pruef-Kette selbst bleibt Kette, hier als
    Fixture ohne echtes Vorfeld (vorfeld aus, wie in den alten Laeufen)."""
    st = _esk_state(welle_id=welle_id, aktiv=False)
    st.update({
        "bau_go_block_grund": None,
        "checkpoint_db": str(db_dir / "cp.sqlite"),
        "plan_tor_scharf": False,
        "plan_block_grund": None,
        "vorfeld_tor_scharf": False,
        "steuer_profil_name": "vor_bau" if scharf else "standard",
        "steuer_profil_halt_vor": ["build_node"] if scharf else [],
        "steuer_profil_halt_nach": [],
        "teil": None,
        "antwort_halt_antwort": None,
        "antwort_halt_grund": None,
        "freigegebener_plan_fp": None,
        "freigabe_block_grund": None,
    })
    return st


# --- Auflage B: Startpruefung bricht LAUT ab, statt still auszuweichen ------


def test_e2_startpruefung_meldet_fehlendes_paket_mit_namen(monkeypatch):
    import importlib.util as iu
    echt = iu.find_spec
    monkeypatch.setattr(
        iu, "find_spec",
        lambda n, *a, **k: None if n == "langgraph.checkpoint.sqlite"
        else echt(n, *a, **k))
    with pytest.raises(RuntimeError) as exc:
        gp._check_checkpoint_sqlite()
    text = str(exc.value)
    assert gp._CHECKPOINT_SQLITE_PAKET in text        # Paketname im Klartext
    for paar in gp._ALLOWED_VERSION_PAIRS:
        assert all(fassung in text for fassung in paar)


def test_versions_sperre_kennt_genau_ein_paar(monkeypatch):
    """#3639: Altes, gemischtes und fremdes Paar sperren, Abhilfe nennen."""
    import importlib.metadata as im
    echt = im.version
    erlaubt = {("1.3.5", "3.2.0")}
    for graph, sqlite in (*sorted(erlaubt), ("1.2.9", "3.1.1"), ("1.2.9", "3.2.0"),
                          ("1.3.5", "3.1.1"), ("9.9.9", "3.2.0"),
                          ("1.3.5", "9.9.9")):
        gefunden = {"langgraph": graph, "langgraph-checkpoint-sqlite": sqlite}
        monkeypatch.setattr(im, "version", lambda name: gefunden[name]
                            if name in gefunden else echt(name))
        for pruefen in (gp._check_langgraph_version, gp._check_checkpoint_sqlite):
            if (graph, sqlite) in erlaubt:
                pruefen()
            else:
                with pytest.raises(RuntimeError, match="Version-Mismatch") as exc:
                    pruefen()
                text = str(exc.value)
                for fassung in (graph, sqlite, "1.3.5", "3.2.0"):
                    assert fassung in text
                assert "requirements-ci-hosted.txt" in text
                assert "heben" in text
    assert set(gp._ALLOWED_VERSION_PAIRS) == erlaubt
    assert len(gp._ALLOWED_VERSION_PAIRS) == 1


def test_e2_startpruefung_meldet_version_mismatch(monkeypatch):
    import importlib.metadata as im
    echt = im.version
    monkeypatch.setattr(
        im, "version",
        lambda n: "9.9.9" if n == gp._CHECKPOINT_SQLITE_PAKET else echt(n))
    with pytest.raises(RuntimeError, match="Version-Mismatch"):
        gp._check_checkpoint_sqlite()


def test_e2_kein_rueckfall_auf_den_arbeitsspeicher():
    """Fallback-Philosophie: ein Ausweich-Saver waere der verbotene Griff.

    Geprueft wird der CODE, nicht ein Lauf — ein Rueckfall wuerde sich im Lauf
    ja gerade NICHT zeigen (das ist sein ganzes Problem)."""
    quelle = (REPO_ROOT / "scripts" / "graph_prototype_w_graph2.py").read_text(
        encoding="utf-8")
    baum = _ast.parse(quelle)
    # (a) `InMemorySaver` wird nirgends mehr importiert oder aufgerufen.
    for knoten in _ast.walk(baum):
        if isinstance(knoten, _ast.ImportFrom):
            assert "checkpoint.memory" not in (knoten.module or ""), (
                "InMemorySaver wieder importiert — Zeile %d" % knoten.lineno)
        if isinstance(knoten, _ast.Call):
            ziel = (getattr(knoten.func, "id", None)
                    or getattr(knoten.func, "attr", None))
            assert ziel != "InMemorySaver", (
                "InMemorySaver wieder aufgerufen — Zeile %d" % knoten.lineno)
    # (b) keine gefangene Import-Ausnahme: die Abhaengigkeit wird vorausgesetzt
    #     und beim Start geprueft, nie umschifft.
    for knoten in _ast.walk(baum):
        if isinstance(knoten, _ast.ExceptHandler) and knoten.type is not None:
            namen = {n.id for n in _ast.walk(knoten.type)
                     if isinstance(n, _ast.Name)}
            assert not (namen & {"ImportError", "ModuleNotFoundError"}), (
                "Import-Ausnahme gefangen — Zeile %d" % knoten.lineno)


def test_e2_speicher_ist_sqlite_und_liegt_im_worktree(wt_tmp):
    from langgraph.checkpoint.sqlite import SqliteSaver
    compiled = gp.build_graph(str(wt_tmp / "eigen.sqlite"))
    assert isinstance(compiled.checkpointer, SqliteSaver)
    # Vorgabe-Ort: im Worktree, NICHT im System-Temp.
    # Echten Vorgabewert pruefen, nicht die fuer parallele Laeufe isolierte DB.
    vorgabe = Path(gp._checkpoint_db_pfad(str(_PRODUKTIVE_CHECKPOINT_VORGABE)))
    assert vorgabe.parent.is_dir()
    assert REPO_ROOT in vorgabe.parents, (
        "Checkpoint-Datenbank liegt ausserhalb des Worktrees: %s" % vorgabe)
    assert "_runtime" in vorgabe.parts     # der git-ignorierte Laufzeit-Ort


def test_e2_checkpoint_db_ausserhalb_des_worktrees_wird_abgelehnt():
    """Befund 1 (E2-Nachbesserung): ein `--checkpoint-db` AUSSERHALB des
    Worktrees (hier: System-Temp) wird nicht still akzeptiert, sondern LAUT
    abgelehnt — kein Anlegen des Fremd-Ordners, kein Rueckfall auf die Vorgabe.
    Der Zustand gehoert IN DEN WORKTREE (Abnahmekriterium 1). Der fruehere
    Test prueft nur den (unbenutzten) Vorgabepfad; DIESER belegt die Schranke."""
    fremd = Path(_tempfile.gettempdir()).resolve() / "ks_e2_ausserhalb_cp.sqlite"
    # Sanity: der Pfad liegt wirklich ausserhalb des Worktrees.
    assert REPO_ROOT.resolve() not in fremd.parents
    with pytest.raises((ValueError, RuntimeError)) as exc:
        gp._checkpoint_db_pfad(str(fremd))
    text = str(exc.value)
    assert "Worktree" in text and "ausserhalb" in text
    # Kein stiller Rueckfall: die Fremd-Datenbank wurde NICHT angelegt.
    assert not fremd.exists()


# --- Genau EIN dynamischer Antwort-Halt; Regie-Halte aus dem Profil ----------


def test_e2_route_nach_plan_betritt_den_halt_nur_bei_scharfer_reissleine():
    """Reissleine aus = exakt der Weg vor E2: der Halte-Knoten wird nicht
    einmal betreten, also entsteht auch kein zusaetzlicher Checkpoint."""
    from langgraph.graph import END
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: ohne Vorfeld direkt zum Bau (frueher claim_node).
    assert gp.route_nach_plan({"plan_block_grund": "unsauber"}) == END
    assert gp.route_nach_plan({}) == "build_node"
    assert gp.route_nach_plan({"bau_go_tor_scharf": False}) == "build_node"
    assert gp.route_nach_plan({"bau_go_tor_scharf": True}) == "build_node"
    assert gp.route_nach_plan({"vorfeld_tor_scharf": True}) == "kontra_node"
    # Der Block gewinnt IMMER: wer am Bauplatz haengenblieb, erreicht das
    # Bau-Go nie.
    assert gp.route_nach_plan(
        {"plan_block_grund": "unsauber", "bau_go_tor_scharf": True}) == END


def test_e2_halte_knoten_meldet_verdrahtungsfehler_statt_still_durchzuwinken():
    # Der obsolete Knoten darf nicht als versteckter zweiter Halt weiterleben.
    assert not hasattr(gp, "bau_go_node")
    assert gp.antwort_halt_node({}) == {"antwort_halt_grund": None}


def test_e2_auflage_c_vor_dem_halt_steht_nichts_mit_seiteneffekt():
    """Gemessen 2026-08-28: ein Knoten mit Halte-Aufruf laeuft beim Fortsetzen
    VON VORN an. Alles vor dem Halt wirkt also ein zweites Mal.

    Statisch geprueft, weil kein Lauf das zeigt: welche Aufrufe stehen im
    Koerper von `bau_go_node` VOR dem Halte-Aufruf?"""
    quelle = _textwrap.dedent(_inspect.getsource(gp.antwort_halt_node))
    fn = _ast.parse(quelle).body[0]
    halt_zeile = None
    for knoten in _ast.walk(fn):
        if isinstance(knoten, _ast.Call) and getattr(
                knoten.func, "id", None) == "interrupt":
            halt_zeile = knoten.lineno
    assert halt_zeile is not None, "kein Halte-Aufruf in bau_go_node gefunden"

    davor = set()
    for knoten in _ast.walk(fn):
        if isinstance(knoten, _ast.Call) and knoten.lineno < halt_zeile:
            davor.add(getattr(knoten.func, "id", None)
                      or getattr(knoten.func, "attr", None))
    # Erlaubt sind: der Reissleinen-Riegel (state.get / RuntimeError) und die
    # REINE Frage-Funktion. Nichts, was schreibt, anmeldet oder ruft.
    # SYS-GRAPH-PFLEGE-01 E1 (#2220): in der Landungs-Phase zusaetzlich der
    # rein LESENDE Regel-Diff (Anzeige im Halt; der Plan laesst ihn vor
    # `interrupt()` ausdruecklich zu) samt seinem Ort- und Wurzel-Griff.
    # SYS-PRUEF-MASS-01 W1 (#2594): die Hochstufung der Pruef-Stufe. Sie ist die
    # EINE benannte Ausnahme: der Schreiber ist idempotent (nur solange die Stufe
    # nicht `schwer` ist), die Stufe ist kein Halt, ein Fehler meldet nur. Der
    # Doppellauf beim Fortsetzen schreibt dadurch keine zweite Zeile.
    assert davor <= {"_offene_beweislast_punkte", "write", "_antwort_halt_frage",
                     "_halt_frage_je_anlass", "get", "_regel_halt_ort",
                     "arbeits_wurzel", "_regel_diff_befund",
                     "_pruef_stufe_hochstufen"}, (
        "vor dem Halt stehen Aufrufe mit moeglichem Seiteneffekt: %s" % davor)


def test_e2_frage_funktion_ist_rein():
    """`_bau_go_frage` darf nur aus dem State lesen — kein Schreiben, kein
    Zeitstempel, kein Fremdaufruf."""
    quelle = _textwrap.dedent(_inspect.getsource(gp._antwort_halt_frage))
    aufrufe = {(getattr(k.func, "id", None) or getattr(k.func, "attr", None))
               for k in _ast.walk(_ast.parse(quelle))
               if isinstance(k, _ast.Call)}
    assert aufrufe <= {"get", "_treue_offene_punkte", "_antwort_nachtrag_hinweis"}, \
        "unerwartete Frage-Aufrufe: %s" % aufrufe
    hinweis = _textwrap.dedent(_inspect.getsource(gp._antwort_nachtrag_hinweis))
    aufrufe = {(getattr(k.func, "id", None) or getattr(k.func, "attr", None))
               for k in _ast.walk(_ast.parse(hinweis))
               if isinstance(k, _ast.Call)}
    assert aufrufe <= {"get", "fullmatch", "str", "join", "group"}, aufrufe


# --- Halt + Wiederaufsetzen ------------------------------------------------


def _e2_go_stdout():
    return json.dumps({
        "native": "claude", "native_key": "claude",
        "findings": [{"cli": "opencode", "model": "m", "adapter_exit": 0,
                      "returncode": 0, "verdict": "GO", "blockers": [],
                      "pruefung_id": "plangc000001"},
                     {"cli": "claude", "model": "m2", "adapter_exit": 0,
                      "returncode": 0, "verdict": "GO", "blockers": [],
                      "pruefung_id": "plangc000002"}],
        "exit_verdict": "GO", "router_lektuere_noetig": False,
    })


def _e2_fake_run(cmd, *a, **k):
    if str(gp.KONTRA_SCRIPT) in [str(c) for c in cmd]:
        if "treue" in cmd:
            return FakeCompletedProcess(0, json.dumps(_treue_bau_report(2)))
        return FakeCompletedProcess(0, json.dumps({
            "auswertbar": 2, "gegencheck": {"findings": [
                {"cli": "opencode", "model": "m", "pruefung_id": "kontra000001"}]}}))
    if str(gp.GEGENCHECK_SCRIPT) in [str(c) for c in cmd]:
        return FakeCompletedProcess(0, _e2_go_stdout())
    return FakeCompletedProcess(0, "ok")


def test_e2_lauf_haelt_am_bau_go_und_der_zustand_liegt_auf_der_platte(wt_tmp):
    state = _e2_state(wt_tmp)
    final = gp.run(state)

    assert final["statisch_halt_vor"] == ["build_node"]  # E2: frueher claim_node
    assert final.get("build_returncode") is None, "vor dem Halt wurde gebaut"
    # Der Zustand liegt auf der PLATTE, nicht im Arbeitsspeicher.
    db = Path(state["checkpoint_db"])
    assert db.is_file() and db.stat().st_size > 0
    con = _sqlite3.connect(str(db))
    try:
        anzahl = con.execute(
            "SELECT count(*) FROM checkpoints WHERE thread_id = ?",
            (state["welle_id"],)).fetchone()[0]
    finally:
        con.close()
    assert anzahl > 0, "kein Checkpoint fuer diese Welle in der Datenbank"


def test_e2_fortsetzen_setzt_am_halt_ein_und_wiederholt_keinen_knoten_davor(
        wt_tmp, monkeypatch):
    """Der Beweis in Test-Form. Der belastbare Nachweis ist der ueber ZWEI
    GETRENNTE PROZESSE (Welle-Bericht) — hier wird dieselbe Zusage gegen
    dieselbe Datenbank gehalten, damit sie nicht unbemerkt kaputtgeht."""
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")
    spur = []
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: claim_node entfaellt; der Halt steht vor build_node.
    for name in ("plan_node", "build_node"):
        echt = getattr(gp, name)

        def _mit_spur(state, _n=name, _f=echt):
            spur.append(_n)
            return _f(state)

        monkeypatch.setattr(gp, name, _mit_spur)

    state = _e2_state(wt_tmp)
    with patch.object(subprocess, "run", side_effect=_e2_fake_run):
        erster = gp.run(state)
    assert erster["statisch_halt_vor"] == ["build_node"]
    assert spur == ["plan_node"]

    # Zweiter Lauf: KEIN Start-State, nur die Antwort auf den offenen Halt.
    with patch.object(subprocess, "run", side_effect=_e2_fake_run):
        zweiter = gp.run(state, fortsetzen="go")

    assert not gp.bau_go_wartet(zweiter)
    assert zweiter["steuer_profil_name"] == "vor_bau"
    assert zweiter["build_returncode"] == 0, "nach dem Go wurde nicht gebaut"
    # Der Kern der Abnahme: jeder Knoten VOR dem Halte-Knoten steht GENAU
    # EINMAL in der Spur. Der Halte-Knoten selbst laeuft zweimal — gemessene
    # LangGraph-Semantik, ausdruecklich erlaubt (E2-Karte, "Beweis").
    assert spur.count("plan_node") == 1, spur
    assert spur.count("build_node") == 1, spur
    assert spur == ["plan_node", "build_node"], spur


class _FakeTask:
    def __init__(self, name, interrupts=()):
        self.name = name
        self.interrupts = interrupts


class _FakeSnapshot:
    def __init__(self, next_, tasks, values=None):
        self.next = next_
        self.tasks = tasks
        self.values = {"welle_id": "x"} if values is None else values


class _FakeCompiled:
    def __init__(self, snapshot):
        self._snap = snapshot

    def get_state(self, config):
        return self._snap


def test_e2_fortsetzen_nur_am_bau_go_halt_nicht_an_fremder_grenze():
    """Befund 2 (E2-Nachbesserung, der wichtigere): Fortsetzen ist NUR am
    geplanten Bau-Go-Halt erlaubt. Ein an einer ANDEREN Knotengrenze
    unterbrochener Faden (Absturz-Wiederaufnahme = SYS-GRAPH-RESUME, NICHT E2)
    wird mit Klartext abgelehnt.

    Gemessen (LangGraph 1.2.9, an dieser Datei): der echte Bau-Go-Halt hat
    `bau_go_node` in `snapshot.next` UND einen nichtleeren `PregelTask.interrupts`
    am `bau_go_node`-Task. Diese beiden Merkmale bilden die Schranke ab; hier
    gegen konstruierte Snapshots geprueft, weil der reale Graph nur EINEN
    Halt hat und ein Fremd-Halt darin gar nicht entstehen kann."""
    cfg = {"configurable": {"thread_id": "TEST-fremd"}}
    grund = "kein antwortender Halt"

    # (a) wartet an einem ANDEREN Knoten -> abgelehnt.
    fremd = _FakeCompiled(_FakeSnapshot(("build_node",),
                                        (_FakeTask("build_node"),)))
    assert grund in (gp._fortsetzen_unmoeglich(fremd, cfg) or "")

    # (b) `bau_go_node` steht zwar in next, aber es liegt KEIN Interrupt an
    #     (Absturz zwischen Knoten) -> abgelehnt.
    kein_interrupt = _FakeCompiled(
        _FakeSnapshot(("antwort_halt_node",), (_FakeTask("antwort_halt_node", ()),)))
    assert grund in (gp._fortsetzen_unmoeglich(kein_interrupt, cfg) or "")

    # (c) echter Bau-Go-Halt (Interrupt am bau_go_node-Task) -> fortsetzbar.
    class _Interrupt:
        value = {"frage": "Bau-Go?"}

    echt = _FakeCompiled(
        _FakeSnapshot(("antwort_halt_node",),
                      (_FakeTask("antwort_halt_node", (_Interrupt(),)),)))
    assert gp._fortsetzen_unmoeglich(echt, cfg) is None


def test_e2_neuer_lauf_auf_wartendem_faden_wird_laut_abgewiesen(wt_tmp, monkeypatch):
    """W-b6 (Bauteil 4, Fall ii): derselbe `thread_id` (= welle_id) ueber zwei
    Laeufe hinweg — ein Zweitstart von vorn auf einem WARTENDEN Bau-Go-Faden
    wird LAUT abgewiesen (frueher raeumte er den Halt still); nur mit
    `--halt-verwerfen` wirft er den alten Halt ausdruecklich weg und faengt
    wirklich neu an."""
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")
    gp.run(_e2_state(wt_tmp))                    # Lauf 1 haelt an

    zaehler = []
    echt = gp.plan_node

    def _mit_zaehler(state):
        zaehler.append(1)
        return echt(state)

    monkeypatch.setattr(gp, "plan_node", _mit_zaehler)

    # Zweitstart OHNE Schalter: abgewiesen — kein Knoten gelaufen, Halt bleibt.
    abgewiesen = gp.run(_e2_state(wt_tmp))
    assert zaehler == [], "der Zweitstart ist trotz wartendem Halt gelaufen"
    grund = abgewiesen.get("bau_go_block_grund") or ""
    assert "wartet bereits ein Halt" in grund
    assert "--halt-verwerfen" in grund
    assert "python scripts/graph_starter.py status" in grund

    # Mit dem ausdruecklichen Schalter: alter Halt verworfen, neu gestartet.
    mit_schalter = _e2_state(wt_tmp)
    mit_schalter["halt_verwerfen"] = True
    gp.run(mit_schalter)
    assert zaehler == [1], "der neue Lauf hat den verworfenen Faden nicht neu gestartet"


def test_e2_fortsetzen_ohne_gespeicherten_zustand_blockt_mit_klartext(wt_tmp):
    state = _e2_state(wt_tmp, welle_id="TEST-e2-gibts-nicht")
    final = gp.run(state, fortsetzen="go")
    assert "kein gespeicherter Zustand" in (final.get("bau_go_block_grund") or "")


def test_e2_andere_antwort_als_go_baut_nicht(wt_tmp, monkeypatch):
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")
    state = _e2_state(wt_tmp, welle_id="TEST-e2-nein")
    gp.run(state)

    with patch.object(subprocess, "run") as gerufen:
        final = gp.run(state, fortsetzen="nein")
    assert gerufen.call_count == 0, "trotz fehlendem Bau-Go lief ein Programm"
    assert "kein gueltiger Fortsetzungs-Wert" in (final["bau_go_block_grund"] or "")
    assert final["build_returncode"] is None


def test_e2_main_meldet_den_halt_mit_eigenem_exit_code(tmp_path, wt_tmp, capsys):
    argv = [
        "--welle-id", "TEST-e2-main", "--set-id", "ticket-9010",
        # #5342: `--vorfeld-tor aus` ist Kurzform fuer `--von bau`; der Teil
        # endet hier vor `pruefung`, weil der Test den Halt vor build_node prueft
        # und kein Plan-Papier mitgibt (Station pruefung verlangt es laut Tafel).
        "--von", "bau", "--bis", "test",
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", "t.md", "--build-out-dir", "out",
        "--test-path", "tests/some_test.py",
        "--native", "claude", "--prompt-file", "p.md",
        # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: ohne --main-root; Halt vor build_node.
        "--eskalation", "off", "--steuer-profil", "vor_bau",
        "--checkpoint-db", str(wt_tmp / "cp.sqlite"),
    ]
    assert gp.main(argv) == 2                      # weder Erfolg noch Fehlschlag
    ausgabe = capsys.readouterr().out
    assert "[PROFIL-HALT]" in ausgabe and "vor build_node" in ausgabe


def test_e2_halt_und_produktiv_sperre_gefallen_plan_fp_laut(tmp_path, capsys):
    """W-b6 (Bauteil 3): die harte Sperre — --produktiv gegen den Halt vor dem Bau (Profil vor_bau)
    scharf / --fortsetzen — ist GEFALLEN, der Produktiv-Halt ist der Zweck.
    Ohne Plan-Dokumente blockt jetzt LAUT der Plan-Fingerabdruck (Bauteil 1:
    unberechenbar = laut VOR dem Halt), nicht mehr die Kombinations-Sperre.

    W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: die Start-Pruefung liest keine Sperrtafel
    mehr; laut blockt jetzt der Start-Teil des Invarianten-Tors — (iv) der
    Arbeitsordner ist kein Ticket-Zweig (hier: kein Git-Ordner)."""
    argv = [
        "--welle-id", "ECHTE-WELLE", "--set-id", "ticket-9010", "--produktiv",
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", "t.md", "--build-out-dir", "out",
        "--test-path", "tests/some_test.py",
        "--native", "claude", "--prompt-file", "p.md",
        "--workspace-root", str(tmp_path),
        "--steuer-profil", "vor_bau",
        "--fortsetzen", "go",
    ]
    assert gp.main(argv) == 1
    erfasst = capsys.readouterr()
    ausgabe = erfasst.out + erfasst.err
    assert "nicht kombinierbar" not in ausgabe, "die harte Sperre lebt noch"
    assert "[INVARIANTEN-TOR]" in ausgabe and "(iv)" in ausgabe
    assert "Zweig" in ausgabe


# ---------------------------------------------------------------------------
# W-GRAPH-WB2-Audit-Korrektur (Maengel 1-4): Plan-Fingerabdruck-Bestaetigung
# am Bau-Go-Halt. TEST-Wellen und Laeufe ohne gezeigten Fingerabdruck
# behalten byte-gleich das Altverhalten (dafür stehen die E2-Tests oben).
#
# W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: claim_node, Grant, Lease und Konflikt-Tor
# entfallen. Die Bindung an die gepruefte Fassung traegt jetzt Sicherung (v)
# (`pruefe_bau_freigabe`, Pruefwert gegen die Platte), der Zweig Sicherung
# (iv). Produktive Laeufe hier ersetzen `gp.pruefe_ticket_zweig` per
# monkeypatch, wo der Zweig NICHT Gegenstand ist (subprocess.run ist dort
# gefakt und kann kein `git rev-parse` beantworten).
# ---------------------------------------------------------------------------

WB2_WELLE = "ticket-77"
WB2_SET = "ticket-77"
WB2_PLAN_DOC = _REL_VORHABEN + "/bauplaene/BAUPLAN_WB2.md"
WB2_PLAN_TEXT = "# BAUPLAN WB2\n\nZeile zwei.\n"


def _wb2_main(tmp_path):
    """Wegwerf-Hauptordner (Ordner erst anlegen, dann Fixture befuellen).

    W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: bleibt nur dieselbe Test-Naht fuer den
    Verbraucher `tests/test_graph_freigabe_tor_beispiele.py` (das den aelteren
    3-Argument-State-Aufruf beibehalten hat); der Graph schreibt nichts mehr,
    der Ordner ist Wegwerf-Beleg wie in `_kein_echter_hauptordner` unten."""
    ordner = tmp_path / "main"
    ordner.mkdir(parents=True, exist_ok=True)
    return _wegwurf_main_root(ordner)


def _wb2_worktree(tmp_path):
    wt = tmp_path / "wt"
    (wt / _ort_wurzeln.REL_VORHABEN / "bauplaene").mkdir(parents=True)
    (wt / WB2_PLAN_DOC).write_text(WB2_PLAN_TEXT, encoding="utf-8", newline="")
    return str(wt).replace("\\", "/")


def _wb2_fp(worktree_root):
    # E2: der EINE Weg zum Pruefwert ist jetzt der Seam `_plan_pruefwert`.
    fp, grund, _ = gp._plan_pruefwert(worktree_root, [WB2_PLAN_DOC])
    assert fp, grund
    return fp


def _zweig_kein_gegenstand(monkeypatch):
    """(iv) ist hier NICHT Gegenstand: Zweig-Pruefung neutralisieren
    (W-GRAPH-ABSCHLUSS-KNOTEN-1 E2, Brief Regel 3)."""
    monkeypatch.setattr(gp, "pruefe_ticket_zweig", lambda state: (True, ""))


def _wb2_state(worktree_root, fp=None, alt_vorhanden=None, welle_id=WB2_WELLE):
    """Produktiver WB2-State: alle Schalter scharf. W-GRAPH-KNOTEN-STEUERUNG-1
    (R12): gezeigter Fingerabdruck + AUTOMATISCHE Freigabe (freigegebener_plan_fp,
    vom Freigabe-Zweig nach dem Plan-GC gebunden).
    W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: Arbeits-Wurzel = workspace_root,
    Plan-Dokumente = plan_docs; keine Claim-/Lock-Felder mehr.

    Alt-Naht (Verbraucher tests/test_graph_freigabe_tor_beispiele.py ruft mit
    aelterem 3-Argument-Stil `(main, worktree, fp=None)`): sieht das zweite
    Argument wie ein Pfad aus (nicht hex-64), ist es der Arbeitsbaum — dann
    dreht die Zuordnung: 1. Argument ist Wegwerf-Main, 2. Arbeitsbaum."""
    if isinstance(fp, str) and ("/" in fp or "\\" in fp):
        worktree_root, fp = fp, None
    state = _base_state(welle_id=welle_id)
    state["set_id"] = WB2_SET
    state.update({
        "produktiv": True, "vorfeld_tor_scharf": True,
        "plan_tor_scharf": True, "test_tor_scharf": True,
        "eskalation_aktiv": True, "e2_rueckkanal_scharf": True,
        "e1_bau_ausgabe_scharf": True, "e3_laufzeit_melder": True,
        "plan_block_grund": None, "invarianten_block_grund": None,
        "stufe": 0, "versuche_inhalt": 0, "versuche_infra": 0,
        "versuche_stale": 0, "modell_wechsel": 0, "fingerprint_historie": [],
        "pruefer_override": [], "effort_override": [],
        "bau_modell_override": None, "bau_cli_override": None,
        "pruefen_report": None, "eskalation_log": [], "abbruch_grund": None,
        "lauf_start_ts": None, "letzte_quelle": "", "naechstes_ziel": "",
        "test_gate_ok": None, "test_output_tail": [],
        "workspace_root": worktree_root, "plan_docs": [WB2_PLAN_DOC],
        "steuer_profil_name": "vor_bau",
        "steuer_profil_halt_vor": [], "steuer_profil_halt_nach": [],
        "teil": None,
        "antwort_halt_antwort": None, "antwort_halt_grund": None,
        # Die automatische Freigabe (V1c): der Lauf hat sie nach dem Plan-GC
        # gebunden (hier als Fixture vorformuliert, genau wie Hans' menschliche
        # Bestaetigung im alten Weg), und Sicherung (v) liest sie (R12).
        "erwarteter_plan_fp": fp, "freigegebener_plan_fp": fp,
        "konzept_doc": WB2_PLAN_DOC, "hauptplan_doc": WB2_PLAN_DOC,
    })
    return state


def test_wb2_ii_nacktes_go_blockt_produktiv_ohne_grant_lease(tmp_path):
    """(ii) ohne gebundene Freigabe -> NEIN, fail-closed.

    W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: frueher blockte claim_node (kein Grant, keine
    Lease); dieselbe Aussage traegt jetzt Sicherung (v) `pruefe_bau_freigabe`
    und damit `_require_test_welle` vor jedem Unterprozess ab build_node.
    (Die Nackt-Go-Weigerung am Halt prueft der Fortsetz-Weg von run().)"""
    wt = _wb2_worktree(tmp_path)
    fp = _wb2_fp(wt)
    state = _wb2_state(wt, fp)
    state["freigegebener_plan_fp"] = None
    state["menschlich_bestaetigter_plan_fp"] = None

    ok, grund = gp.pruefe_bau_freigabe(state)
    assert ok is False
    assert "keine Bau-Freigabe gebunden" in grund, grund

    # Gegenprobe: mit gebundener Freigabe derselben Fassung -> JA.
    state["freigegebener_plan_fp"] = fp
    assert gp.pruefe_bau_freigabe(state) == (True, "")

    # Und die Reissleine vor jedem Unterprozess nennt (v) mit Praefix.
    state["freigegebener_plan_fp"] = None
    with pytest.raises(RuntimeError) as exc:
        gp._require_test_welle(state["welle_id"], state)
    assert "(v) keine Bau-Freigabe gebunden" in str(exc.value)
    # (iv) ist hier echt geprueft: der Wegwerf-Ordner ist kein Ticket-Zweig.
    assert "(iv)" in str(exc.value)


def test_wb2_iii_go_mit_falschem_fingerabdruck_blockt(tmp_path):
    """(iii) abweichender Pruefwert -> benanntes NEIN.

    W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: frueher blockte claim_node; jetzt Sicherung
    (v): (a) gebunden weicht vom gezeigten ab, (b) Plan nach der Pruefung auf
    der Platte geaendert (frueher Grant `plan_fp_veraltet`)."""
    wt = _wb2_worktree(tmp_path)
    fp = _wb2_fp(wt)
    state = _wb2_state(wt, fp)

    falsch = "f" * 64
    abweich_state = dict(state)
    abweich_state["freigegebener_plan_fp"] = falsch
    ok, grund = gp.pruefe_bau_freigabe(abweich_state)
    assert ok is False
    assert "weicht vom gezeigten" in grund, grund

    # (b) Plan nach der Pruefung geaendert: gebunden == gezeigt, Platte anders.
    (Path(wt) / WB2_PLAN_DOC).write_text(
        "# BAUPLAN WB2\n\nZeile zwei — NACH der Pruefung geaendert.\n",
        encoding="utf-8", newline="")
    assert _wb2_fp(wt) != fp
    ok, grund = gp.pruefe_bau_freigabe(state)
    assert ok is False
    assert "Plan seit der Prüfung geändert" in grund, grund
    assert fp in grund


# --- W-GRAPH-ABSCHLUSS-KNOTEN-1, Pruef-Runde 1: die Bindung im Plan-GC gilt
# der gePRUEFTEN Planfassung — Vorher/Nachher-Abgleich des Pruefwerts um die
# Pruef-Laeufe herum (freigegebenen_plan_fp-tragendes Feld, E2). -----------

def _freigabe_fertiger_state(monkeypatch, tmp_path, welle="W-GC-FASSUNG"):
    """Kontra gelaufen, Treue 2 von 2, Vorfeld scharf — Raum fuer den Plan-GC."""
    (tmp_path / "_runtime").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    _wb2_main(tmp_path)  # Wegwerf-Hauptordner als Schreib-Ziel fern der Tafel
    wt = _wb2_worktree(tmp_path)
    pruef_ticket_attrappe(monkeypatch, gp)
    state = _wb2_state(wt, welle_id=welle)
    state.update({"freigegebener_plan_fp": None, "erwarteter_plan_fp": None,
                  "native": "claude",
                  "treue_geprueft_von": "2 von 2",
                  "treue_ausfall_vermerk": None, "treue_vermerk": None})
    return Path(wt), state


def test_gegencheck_plan_waehrend_der_pruefung_geaendert_bindet_nicht(
        tmp_path, monkeypatch):
    """Die Pruefer lesen Fassung A; waehrend der Pruef-Laeufe entsteht Fassung
    B. Der Plan-GC liest den Pruefwert VOR dem ersten Pruef-Lauf und rechnet
    ihn nach dem letzten erneut — B wird nicht gebunden: benanntes Ende vor
    dem Bau mit `Plan seit der Prüfung geändert`, kein freigegebener Wert."""
    doc, state = _freigabe_fertiger_state(monkeypatch, tmp_path)
    alter_text = (doc / WB2_PLAN_DOC).read_text(encoding="utf-8")

    def plan_gc_waehrend_geaendert(cmd, *a, **kw):
        # Der Plan aendert sich auf der Platte, WAEHREND die Pruefer laufen.
        (doc / WB2_PLAN_DOC).write_text(
            alter_text + "\nNachtrag waehrend der Pruefung\n",
            encoding="utf-8", newline="")
        return FakeCompletedProcess(0, _e2_go_stdout())

    with patch.object(subprocess, "run", plan_gc_waehrend_geaendert):
        out = gp.gegencheck_node(state)
    grund = out.get("freigabe_block_grund")
    assert grund and "Plan seit der Prüfung geändert" in grund, grund
    assert out.get("freigegebener_plan_fp") is None
    assert gp.route_nach_gegencheck({**state, **out}) == gp.END


def test_gegencheck_pruefwert_vor_der_pruefung_unberechenbar_benanntes_ende(
        tmp_path, monkeypatch):
    """Fail-closed VOR dem ersten Pruef-Lauf: ohne Start-Pruefwert bindet
    keine Freigabe eine gepruefte Fassung — benanntes Ende, keine Bindung."""
    doc, state = _freigabe_fertiger_state(monkeypatch, tmp_path)
    monkeypatch.setattr(gp, "_plan_pruefwert",
                        lambda root, docs: (None, "kaputt", []))
    with patch.object(subprocess, "run",
                      lambda *a, **kw: FakeCompletedProcess(0, _e2_go_stdout())):
        out = gp.gegencheck_node(state)
    grund = out.get("freigabe_block_grund")
    assert grund and "vor der Pruefung nicht berechenbar" in grund, grund
    assert out.get("freigegebener_plan_fp") is None
    assert gp.route_nach_gegencheck({**state, **out}) == gp.END
    # Kein Unterprozess (kein Pruefer-Lauf) nach dem fehlenden Start-Pruefwert.
    with patch.object(subprocess, "run", side_effect=AssertionError("lauf")) as fake:
        erneut = gp.gegencheck_node(state)
    assert fake.call_count == 0
    assert "vor der Pruefung nicht berechenbar" in erneut.get(
        "freigabe_block_grund", "")


def test_gegencheck_aenderung_zwischen_vergleich_und_lesen_bindet_nicht(
        tmp_path, monkeypatch):
    """#3187 W5: die Kommentartexte entstehen aus einmal gelesenen Plan-Texten.
    Weicht deren Fingerabdruck vom verglichenen Wert ab, wird nichts gesendet
    und nichts gebunden."""
    doc, state = _freigabe_fertiger_state(monkeypatch, tmp_path)
    kommentare = pruef_ticket_attrappe(monkeypatch, gp)
    plan_pfad = doc / WB2_PLAN_DOC
    gezaehlt = {"n": 0}
    echte_pruefwert = gp._plan_pruefwert

    def pruefwert(wurzel, docs):
        gezaehlt["n"] += 1
        wert = echte_pruefwert(wurzel, docs)
        if gezaehlt["n"] == 2:
            # ZUERST den Vergleichswert nehmen, DANN die Platte aendern.
            plan_pfad.write_text(plan_pfad.read_text(encoding="utf-8")
                                 + "\nNachtrag nach dem Vergleich\n",
                                 encoding="utf-8", newline="")
        return wert

    monkeypatch.setattr(gp, "_plan_pruefwert", pruefwert)
    with patch.object(subprocess, "run",
                      lambda *a, **kw: FakeCompletedProcess(0, _e2_go_stdout())):
        out = gp.gegencheck_node(state)
    assert "gelesene Plan-Fassung entspricht nicht" in out["freigabe_block_grund"]
    assert out.get("freigegebener_plan_fp") is None
    assert kommentare == []


def test_wb2_v_vor_dem_halt_liegt_kein_lock_eintrag(tmp_path, monkeypatch):
    """(v) Der erste Lauf hält am Bau-Go, BEVOR irgendetwas geschrieben wird.

    W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: Halt jetzt vor build_node (frueher
    claim_node); der Graph schreibt gar keine Sperrtafel mehr — die
    (umgebogene) Vorgabe-Tafel bleibt byte-gleich. Neu belegt: der Plan-GC hat
    die gepruefte Fassung gebunden (freigegebener_plan_fp == Pruefwert)."""
    import wurzeln
    monkeypatch.setattr(wurzeln, "porcelain_dirty_paths", lambda out: [])
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")
    _zweig_kein_gegenstand(monkeypatch)
    pruef_ticket_attrappe(monkeypatch, gp)

    wt = _wb2_worktree(tmp_path)
    task = tmp_path / "task.md"
    task.write_text("bau das", encoding="utf-8")
    fp = _wb2_fp(wt)
    state = _wb2_state(wt, fp)
    state["build_task_file"] = str(task)
    haupt = Path(gp.DEFAULT_MAIN_ROOT)
    vorher = sorted(p.name for p in haupt.iterdir())
    # Checkpoint-Datenbank muss im Worktree liegen (_checkpoint_db_pfad-Schranke).
    cp_basis = REPO_ROOT / "_runtime" / "_pytest"
    cp_basis.mkdir(parents=True, exist_ok=True)
    cp_dir = Path(_tempfile.mkdtemp(dir=str(cp_basis)))
    state["checkpoint_db"] = str(cp_dir / "cp.sqlite")
    try:
        with patch.object(subprocess, "run", side_effect=_e2_fake_run) as gerufen:
            final = gp.run(state)
        assert final.get("statisch_halt_vor") == ["build_node"], \
            "der produktive Lauf haette am Bau-Go anhalten muessen"
        assert final.get("build_returncode") is None, "vor dem Halt wurde gebaut"
        assert not any(str(gp.BUILD_SCRIPT) in [str(c) for c in aufruf.args[0]]
                       for aufruf in gerufen.call_args_list)
        # #3187 W5: gebunden ist der Wert der geprueften Fassung; der Plan bleibt unveraendert.
        assert final.get("freigegebener_plan_fp") == _wb2_fp(wt) == fp
        assert sorted(p.name for p in haupt.iterdir()) == vorher, \
            "vor dem Halt wurde in den Hauptordner geschrieben"
    finally:
        _shutil.rmtree(cp_dir, ignore_errors=True)


# ===========================================================================
# W-b6 (SYS-GRAPH-PLANPHASE-01) — Produktiv-Halt samt Wartezeit. Konkurrenz-
# Fall (ii) lebt oben (test_e2_neuer_lauf_auf_wartendem_faden_wird_laut_abge-
# wiesen). Hier: Fall (i) doppeltes Fortsetzen und der produktive Resume
# 'go:<fp>' bis zum Bau.
# W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: Fall (iii) Hand-Claim/tote Lease, Fall (iv)
# Konflikt, Bauteil 6 (Eigen-Claim-Freigabe) und die Reclaim-Faelle entfallen
# mit Claim und Lease.
# ===========================================================================

def _wb6_cp_state(tmp_path, state):
    """Checkpoint-Datenbank im Worktree (`_checkpoint_db_pfad`-Schranke),
    weggeraeumt im finally des Aufrufers."""
    cp_basis = REPO_ROOT / "_runtime" / "_pytest"
    cp_basis.mkdir(parents=True, exist_ok=True)
    cp_dir = Path(_tempfile.mkdtemp(dir=str(cp_basis)))
    state["checkpoint_db"] = str(cp_dir / "cp.sqlite")
    return cp_dir


def _wb6_vorfeld_sauber(monkeypatch):
    """Die Bauplatz-Naht des plan_node (dieselbe wie in test_wb2_v): sie
    betrifft die Arbeitsbaum-Diagnose, nicht den Halt.
    W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: die Inbox-Naht entfaellt (Diagnose raus);
    der Zweig (iv) ist hier kein Gegenstand."""
    import wurzeln
    monkeypatch.setattr(wurzeln, "porcelain_dirty_paths", lambda out: [])
    _zweig_kein_gegenstand(monkeypatch)


def test_wb6_i_doppeltes_fortsetzen_baut_nur_einmal(tmp_path, monkeypatch):
    """(i) Nur EIN Lauf baut: das erste Fortsetzen 'go:<fp>' baut bis zum
    Ende; ein zweites Fortsetzen auf dem abgeschlossenen Faden wird LAUT
    abgewiesen, ohne dass ein Unterprozess laeuft (Fall i nach dem Halt)."""
    _wb6_vorfeld_sauber(monkeypatch)
    pruef_ticket_attrappe(monkeypatch, gp)
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")

    wt = _wb2_worktree(tmp_path)
    task = tmp_path / "task.md"
    task.write_text("bau das", encoding="utf-8")
    fp = _wb2_fp(wt)
    state = _wb2_state(wt, fp)
    state["build_task_file"] = str(task)
    cp_dir = _wb6_cp_state(tmp_path, state)
    try:
        with patch.object(subprocess, "run", side_effect=_e2_fake_run):
            erster = gp.run(state)
        assert erster.get("statisch_halt_vor") == ["build_node"]  # E2: frueher claim_node
        # #3187 W5: der Plan bleibt unveraendert, der Halt zeigt den gelesenen Wert.
        fp = _wb2_fp(wt)

        with patch.object(subprocess, "run", side_effect=_e2_fake_run):
            zweiter = gp.run(state, fortsetzen="go:" + fp)
        assert zweiter["build_returncode"] == 0

        with patch.object(subprocess, "run") as leer:
            dritter = gp.run(state, fortsetzen="go:" + fp)
        assert leer.call_count == 0, "der zweite Resume hat dennoch gebaut"
        assert "wartet nicht" in (dritter.get("bau_go_block_grund") or "")
    finally:
        _shutil.rmtree(cp_dir, ignore_errors=True)


# ===========================================================================
# W-GRAPH-WB3 — Vorfeld-Knoten (kontra_node + gegencheck_node) vor dem Bau-Go.
# Abnahme (a)-(e) der W-b3-Karte als Inhalts-/Routing-Tests (nicht nur
# Exit-Mocks): argv byte-genau · Kontra-Exit-Vertrag · Plan-GC-Einzel-Verdikte
# · Halt-Guard bleibt 1 (Bestandstest) · WFB_STATION_KNOTEN per AST lesbar.
# ===========================================================================


def _wb3_state(**over):
    """Minimaler State fuer die beiden Vorfeld-Knoten (nur was sie lesen)."""
    st = {
        "welle_id": "TEST-wb3-vorfeld",
        "set_id": "ticket-9010",
        "native": "claude",
        "vorfeld_tor_scharf": True,
        "vorfeld_block_grund": None,
        "plan_docs": [_REL_VORHABEN + "/bauplaene/PLAN_X.md"],
    }
    st.update(over)
    return st


def _wb3_plan_doc_pfad(doc):
    """Absoluter Pfad, so wie ihn `_vorfeld_plan_doc_pfade` baut."""
    return str((gp.REPO_ROOT / doc)) if not Path(doc).is_absolute() else doc


def _wb3_kontra_stdout(raw_befund):
    return json.dumps({
        "angriffs_datei": "C:/tmp/ks_kontra_x.md",
        "auswertbar": 1,
        "gegencheck": {"findings": [
            {"cli": "opencode", "model": "m1", "adapter_exit": 0,
             "returncode": 0, "run_status": "ok",
             "raw_output": "## KONTRA-BEFUND\n%s" % raw_befund,
             "verdict": "GO", "blockers": []}]},
    }, ensure_ascii=False)


def _wb3_gc_stdout(findings, exit_verdict="GO"):
    return json.dumps({
        "native": "claude", "native_key": "claude",
        "findings": findings, "exit_verdict": exit_verdict,
    }, ensure_ascii=False)


def _wb3_finding(model, verdict=None, sauber=True, blockers=None, note=""):
    f = {"cli": "opencode", "model": model, "verdict": verdict,
         "blockers": blockers or [], "note": note,
         "pruefung_id": "wb3-%s" % model}
    if sauber:
        f.update({"adapter_exit": 0, "returncode": 0, "run_status": "ok"})
    else:
        f.update({"adapter_exit": 1, "returncode": 1, "run_status": "error",
                  "adapter_status": "kontingent_erschoepft"})
    return f


# --- (a) argv byte-genau je Knoten -----------------------------------------


def test_wb3_a_kontra_node_argv_byte_genau(monkeypatch, tmp_path):
    """Abnahme (a): `python scripts/kontra.py run --native N --plan-doc P`
    byte-genau — je plan_docs EIN --plan-doc-Paar (append-Vertrag)."""
    # Getrennte Papier-Aufloesung seit B'7.3c: Wegwerf-Wurzel statt echtem Ticket.
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    doc = _wb3_state()["plan_docs"][0]
    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(list(cmd))
        assert k == {"capture_output": True, "text": True,
                     "encoding": "utf-8", "errors": "replace",
                     **gp.start_hilfe.verborgen_kwargs()}
        return FakeCompletedProcess(
            0, _wb3_kontra_stdout("Bauteil A -> behalten - Beleg: scripts/a.py:1 passt"))

    with patch.object(subprocess, "run", side_effect=fake_run):
        gp.kontra_node(_wb3_state())
    assert calls == [[
        sys.executable, str(gp.KONTRA_SCRIPT), "run",
        "--native", "claude",
        "--plan-doc", _wb3_plan_doc_pfad(doc),
        "--set-id", "ticket-9010",  # #6085: Ticket-Kennung fuer die Zeile `familien`
    ]]

    # Zwei Plan-Docs -> zwei Paare, Reihenfolge wie im Claim.
    calls.clear()
    with patch.object(subprocess, "run", side_effect=fake_run):
        gp.kontra_node(_wb3_state(plan_docs=["docs/a.md", "docs/b.md"]))
    assert calls == [[
        sys.executable, str(gp.KONTRA_SCRIPT), "run",
        "--native", "claude",
        "--plan-doc", _wb3_plan_doc_pfad("docs/a.md"),
        "--plan-doc", _wb3_plan_doc_pfad("docs/b.md"),
        "--set-id", "ticket-9010",
    ]]


def test_e8_beispiel_1_kontra_ausfall_heilt_unveraendert(tmp_path, monkeypatch):
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    plan = tmp_path / _wb3_state()["plan_docs"][0]
    plan.parent.mkdir(parents=True)
    plan.write_text("# Plan\n", encoding="utf-8")
    angriff = "Bauteil A -> streichen - Beleg: scripts/a.py:10 doppelt"
    with patch.object(subprocess, "run", side_effect=[
            FakeCompletedProcess(1, "kein JSON", "Werkzeugausfall"),
            FakeCompletedProcess(0, _wb3_kontra_stdout(angriff))]) as runner:
        out = gp.kontra_node(_wb3_state())
    assert runner.call_count == 2 and runner.call_args_list[0] == runner.call_args_list[1]
    assert out["kontra_returncode"] == 0 and out["kontra_angriffe"] == [angriff]
    assert not out.get("vorfeld_block_grund")
    assert [v["returncode"] for v in out["kontra_versuche"]] == [1, 0]
    gespeichert = json.loads(gp._kontra_angriffe_pfad(_wb3_state()).read_text(encoding="utf-8"))
    assert gespeichert["versuche"][0]["stdout"] == "kein JSON"


@pytest.mark.parametrize("erster", [None, 1])
@pytest.mark.parametrize("rc,stderr,grund", [
    (3, "", "Geheimnis"), (5, "", "Hans-Go"), (91, "", "91"),
    (1, "[DOCWACHT] HALT (plan_pruefung): test", "Bauplan-Wächter")])
def test_e8_beispiel_1_terminaler_zweig_ohne_weitere_wiederholung(erster, rc, stderr, grund):
    antworten = [FakeCompletedProcess(rc, "", stderr)]
    if erster is not None:
        antworten.insert(0, FakeCompletedProcess(1, "kaputt"))
    with patch.object(subprocess, "run", side_effect=antworten) as runner:
        out = gp.kontra_node(_wb3_state())
    assert runner.call_count == (1 if erster is None else 2)
    assert grund in out["vorfeld_block_grund"]


@pytest.mark.parametrize("autor_quelle", ["plan_modell", "build_model", "plandoc_schreibmodell"])
def test_e8_beispiel_2_plan_autor_alle_drei_stationen(tmp_path, monkeypatch, autor_quelle):
    state = _treue_bau_state(tmp_path, monkeypatch)
    state.update(_wb3_state())
    plan = tmp_path / "plan.md"
    plan.write_text("# BAUPLAN — Test\n", encoding="utf-8")
    state.update(konzept_doc="k.md", hauptplan_doc="h.md", plan_docs=[str(plan)])
    modell = "claude-sonnet-5-5"
    if autor_quelle != "plan_modell":
        state.update(plan_auftrag="auftrag.md", build_model="anderer", bau_modell_override="bau-nicht-plan")
        state[autor_quelle] = modell
    else:
        state["plan_modell"] = modell
    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(
            0, _wb3_kontra_stdout("A -> behalten - Beleg: a.py:1"))) as runner:
        gp.kontra_node(state)
    assert runner.call_count == 1
    cmd = runner.call_args.args[0]
    assert cmd[cmd.index("--bau-modell") + 1] == modell

    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(
            0, json.dumps(_treue_bau_report(2)))) as runner:
        gp.treue_node(state)
    assert runner.call_count == 1
    cmd = runner.call_args.args[0]
    assert cmd[cmd.index("--bau-modell") + 1] == modell

    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(
            0, _wb3_gc_stdout([_wb3_finding("m1", "GO"), _wb3_finding("m2", "GO")]))) as runner:
        gp.gegencheck_node(state)
    assert runner.call_count == 1
    cmd = runner.call_args.args[0]
    assert cmd[cmd.index("--bau-modell") + 1] == modell


def test_e8_beispiel_4_keins_laesst_alle_pruefbefehle_bytegleich(tmp_path, monkeypatch):
    state = _treue_bau_state(tmp_path, monkeypatch)
    state.update(_wb3_state())
    plan = tmp_path / "plan.md"
    plan.write_text("# BAUPLAN — Test\n", encoding="utf-8")
    state.update(konzept_doc="k.md", hauptplan_doc="h.md", plan_docs=[str(plan)])
    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(
            0, _wb3_kontra_stdout("A -> behalten - Beleg: a.py:1"))) as runner:
        gp.kontra_node(state)
        gp.kontra_node({**state, "plan_modell": "keins", "plan_modell_grund": "unbekannt"})
    assert runner.call_count == 2
    assert runner.call_args_list[0] == runner.call_args_list[1]

    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(
            0, json.dumps(_treue_bau_report(2)))) as runner:
        gp.treue_node(state)
        gp.treue_node({**state, "plan_modell": "keins", "plan_modell_grund": "unbekannt"})
    assert runner.call_count == 2
    assert runner.call_args_list[0] == runner.call_args_list[1]

    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(
            0, _wb3_gc_stdout([_wb3_finding("m1", "GO"), _wb3_finding("m2", "GO")]))) as runner:
        gp.gegencheck_node(state)
        gp.gegencheck_node({**state, "plan_modell": "keins", "plan_modell_grund": "unbekannt"})
    assert runner.call_count == 2
    assert runner.call_args_list[0] == runner.call_args_list[1]


def test_wb3_a_gegencheck_node_argv_byte_genau(monkeypatch, tmp_path):
    """Abnahme (a): `python scripts/gegencheck.py --native N --prompt-file P
    --pruef-art plan` byte-genau (Plan-Doc, nicht Code; eigene Felder, keine
    Kollision mit pruefen_node/--pruef-art audit)."""
    # Getrennte Papier-Aufloesung seit B'7.3c: Wegwerf-Wurzel statt echtem Ticket.
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    doc = _wb3_state()["plan_docs"][0]
    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(list(cmd))
        return FakeCompletedProcess(0, _wb3_gc_stdout(
            [_wb3_finding("m1", "GO"), _wb3_finding("m2", "GO")]))

    with patch.object(subprocess, "run", side_effect=fake_run):
        gp.gegencheck_node(_wb3_state())
    assert calls == [[
        sys.executable, str(gp.GEGENCHECK_SCRIPT),
        "--native", "claude",
        "--prompt-file", _wb3_plan_doc_pfad(doc),
        "--pruef-art", "plan",
        "--set-id", "ticket-9010",  # #6085: Ticket-Kennung fuer die Zeile `familien`
    ]]


# --- (b) Kontra-Exit-Vertrag: kein Tor, kein Auto-NO-GO ----------------------


def test_wb3_b_kontra_exit0_mit_angriff_befund_erhalten_kein_auto_nogo(tmp_path, monkeypatch):
    """Abnahme (b), Angriffs-Fall: Exit 0 MIT Angriff ('streichen') — Befund
    erhalten, weiter zum Plan-GC, KEIN Exit-basiertes Auto-NO-GO."""
    angriff = "Bauteil A -> streichen - Beleg: scripts/a.py:10 doppelt"
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    plan = tmp_path / _wb3_state()["plan_docs"][0]
    plan.parent.mkdir(parents=True)
    plan.write_text("# Plan\n", encoding="utf-8")
    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(
            0, _wb3_kontra_stdout(angriff))):
        out = gp.kontra_node(_wb3_state())
    assert out.get("vorfeld_block_grund") is None
    assert out.get("kontra_returncode") == 0
    assert out.get("kontra_angriffe") == [angriff]
    assert gp.route_nach_kontra({**_wb3_state(), **out}) == "treue_node"


def test_wb3_b_kontra_exit0_behalten_ist_auswertbarer_befund(tmp_path, monkeypatch):
    """Abnahme (b), 'behalten'-Fall: auch ein zulaessiges Behalten ist ein
    auswertbarer Befund — erhalten und weiter, kein Auto-NO-GO."""
    behalten = "Bauteil B -> behalten - Beleg: docs/b.md:4 unabdingbar"
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    plan = tmp_path / _wb3_state()["plan_docs"][0]
    plan.parent.mkdir(parents=True)
    plan.write_text("# Plan\n", encoding="utf-8")
    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(
            0, _wb3_kontra_stdout(behalten))):
        out = gp.kontra_node(_wb3_state())
    assert out.get("vorfeld_block_grund") is None
    assert out.get("kontra_angriffe") == [behalten]
    assert gp.route_nach_kontra({**_wb3_state(), **out}) == "treue_node"


# --- (b2) W-KONTRA-AUSWERTUNG-1: Zeilen-Regel des Konsumenten ---------------

#: B2-Zeile aus dem Bauplan §8 (T2, Lauf e35d18b689a9): das Urteil steht am
#: Pfeil, ein zweites Urteilswort folgt im Begruendungssatz — heute verworfen,
#: nach Weg E gezaehlt. Der Knoten muss sie ueber `_kontra_angriffs_zeilen`
#: (gemeinsame Regel `kontra.zaehlt_als_befundzeile`, B4) ernten.
_WB3_T2_ZEILE = (
    "Blindheit im Prüf-Motor nur für `treue` → behalten — Belegt ist die "
    "Abweichung zwischen Mess-Aufruf und Motor, nicht ein Schaden durch sehende "
    "Prüfer: Das Mess-Skript setzt isolierte Wurzeln, eine werkzeuglose Rolle "
    "und Claudes Werkzeug-Schalter "
    "(`plan/_runtime/W-ZIELFADEN-W5A-2/run_w5a2.py:111-142`, `:269-283`), "
    "während der Motor nur die Prüf-Art weiterreicht und die gewöhnliche "
    "Prüfer-Rolle verwendet (`scripts/gegencheck.py:1646-1647`, `:1680-1686`); "
    "die vorhandenen Adapter-Fähigkeiten ersetzen diese fehlende Verdrahtung "
    "nicht, beim Streichen entfiele die gemessene Arbeitsweise im vorgesehenen "
    "Motor-Pfad, und der Bauteil stellt genau diese Aufrufbedingungen wieder "
    "her, ohne damit bereits das Bestehen der Motor-Abnahme zu beweisen."
)
_WB3_T2_ANTWORT = "## KONTRA-BEFUND\n\n" + _WB3_T2_ZEILE


def test_wb3_b_kontra_angriffe_liest_urteil_am_pfeil(tmp_path, monkeypatch):
    """Konsumenten-Fall (B4/B2): eine B2-Zeile mit zweitem Urteilswort in der
    Begruendung zaehlt und wird vom Knoten geerntet — dieselbe Regel wie in
    `kontra.py`, kein driftender zweiter Abzug."""
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    plan = tmp_path / _wb3_state()["plan_docs"][0]
    plan.parent.mkdir(parents=True)
    plan.write_text("# Plan\n", encoding="utf-8")
    stdout = json.dumps({
        "angriffs_datei": "C:/tmp/ks_kontra_x.md",
        "auswertbar": 1,
        "gegencheck": {"findings": [
            {"cli": "opencode", "model": "m1", "adapter_exit": 0,
             "returncode": 0, "run_status": "ok",
             "raw_output": _WB3_T2_ANTWORT,
             "verdict": "GO", "blockers": []}]},
    }, ensure_ascii=False)
    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(0, stdout)):
        out = gp.kontra_node(_wb3_state())
    assert out.get("vorfeld_block_grund") is None
    assert out.get("kontra_angriffe") == [_WB3_T2_ZEILE]


def test_wb3_b_kontra_exit1_niemals_erfolg():
    """Abnahme (b): Exit 1 (kein auswertbarer Befund/Werkzeugfehler) ist
    NIE Erfolg — benannter Fehlerausgang ohne Claim/Bau (END)."""
    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(
            1, "")) as runner:
        out = gp.kontra_node(_wb3_state())
    assert runner.call_count == 2
    assert runner.call_args_list[0] == runner.call_args_list[1]
    assert "nach einer Wiederholung" in out["vorfeld_block_grund"]
    assert "niemals" in (out.get("vorfeld_block_grund") or "")
    assert out.get("kontra_returncode") == 1
    from langgraph.graph import END
    assert gp.route_nach_kontra({**_wb3_state(), **out}) == END


def test_wb3_b_kontra_exit3_sperrt_weitergabe():
    """Abnahme (b): Exit 3 (Geheimnis-Riegel) sperrt die Weitergabe."""
    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(
            3, "")):
        out = gp.kontra_node(_wb3_state())
    assert "Geheimnis" in (out.get("vorfeld_block_grund") or "")
    from langgraph.graph import END
    assert gp.route_nach_kontra({**_wb3_state(), **out}) == END


def test_wb3_b_kontra_ohne_plan_doc_klaerungsausgang():
    """Ohne Plan-Doc kein Kontra moeglich: benannter Klaerungsausgang ohne
    Claim/Bau — und OHNE dass ein Subprocess lief."""
    with patch.object(subprocess, "run") as fake_run:
        out = gp.kontra_node(_wb3_state(plan_docs=[]))
        assert fake_run.call_count == 0
    assert "keine Plan-Dokumente" in (out.get("vorfeld_block_grund") or "")
    from langgraph.graph import END
    assert gp.route_nach_kontra({**_wb3_state(), **out}) == END


def test_wb3_b_kontra_exit0_unlesbarer_befund_fail_closed():
    """Exit 0 mit unlesbarem JSON ist ein Lesefehler — fail-closed, kein
    stilles Gruen (der Befund waere unlesbar verloren)."""
    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(
            0, "kein json")):
        out = gp.kontra_node(_wb3_state())
    assert out.get("vorfeld_block_grund") is not None
    assert "nicht lesbar" in out["vorfeld_block_grund"]
    from langgraph.graph import END
    assert gp.route_nach_kontra({**_wb3_state(), **out}) == END


# --- (c) Plan-GC: Einzel-Verdikte, nicht Gesamt-Exit -------------------------


def test_wb3_c_mischfall_gesamt_exit1_plus_valides_einzel_nogo_bindet():
    """Abnahme (c): Gesamt-Exit 1 (anderer Pruefer Lauf-Fehler) + valides
    Einzel-NO-GO MIT Begruendung — der Einwand bleibt sichtbar und bindet:
    END vor Claim/Bau, Wortlaut im State."""
    stdout = _wb3_gc_stdout(
        [_wb3_finding("m1", sauber=False),
         _wb3_finding("m2", "NO-GO",
                      blockers=["Aussage X ist falsch, weil Y (a.py:12) widerlegt"])],
        exit_verdict="NO-GO")
    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(
            1, stdout)):
        out = gp.gegencheck_node(_wb3_state())
    grund = out.get("vorfeld_block_grund") or ""
    assert grund, "Mischfall muss blocken"
    assert "Einzel-NO-GO" in grund and "Regel 4" in grund
    assert "Aussage X ist falsch" in (out.get("plan_gc_bindend") or "")
    from langgraph.graph import END
    assert gp.route_nach_gegencheck({**_wb3_state(), **out}) == END


def test_wb3_c_go_mit_ausfall_wiederholung_dann_vermerk_keine_zweitstimme():
    """Abnahme (c): GO + Ausfall — EINMAL am unveraenderten Text wiederholen
    (identisches argv); bleibt der Ausfall, Vermerk 'geprueft von N von 2' mit
    wortlichem Grund, weiter zum Bau-Go (niemals automatisch GO). KEINE
    erfundene Zweitstimme: nur echte Pruefer-Verdikte stehen im State."""
    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(list(cmd))
        return FakeCompletedProcess(1, _wb3_gc_stdout(
            [_wb3_finding("m1", "GO"), _wb3_finding("m2", sauber=False)],
            exit_verdict="LAUF-FEHLER"))

    with patch.object(subprocess, "run", side_effect=fake_run):
        out = gp.gegencheck_node(_wb3_state())
    assert len(calls) == 2, "Genau EINE Wiederholung am unveraenderten Text"
    assert calls[0] == calls[1]
    assert out.get("vorfeld_block_grund") is None
    assert gp.route_nach_gegencheck({**_wb3_state(), **out}) == "build_node"
    vermerk = out.get("plan_gc_ausfall_vermerk") or ""
    assert "Ausfallgrund" in vermerk and "kontingent_erschoepft" in vermerk
    verdikte = out.get("plan_gc_verdikte") or []
    assert verdikte, "das echte GO muss sichtbar bleiben"
    assert all("m2: GO" not in v for v in verdikte), \
        "keine erfundene Zweitstimme fuer den ausgefallenen Pruefer"


def test_wb3_c_wiederholung_bringt_zweites_urteil_zaehlt_zusammen():
    """Abnahme (c), Regel 6 zweite Haelfte: bringt die Wiederholung das
    fehlende Urteil, zaehlen beide Versuche zusammen — kein Vermerk noetig."""
    aufrufe = {"n": 0}

    def fake_run(cmd, *a, **k):
        aufrufe["n"] += 1
        if aufrufe["n"] == 1:
            findings = [_wb3_finding("m1", "GO"), _wb3_finding("m2", sauber=False)]
            rc = 1
        else:
            findings = [_wb3_finding("m1", "GO"), _wb3_finding("m2", "GO")]
            rc = 0
        return FakeCompletedProcess(rc, _wb3_gc_stdout(findings))

    with patch.object(subprocess, "run", side_effect=fake_run):
        out = gp.gegencheck_node(_wb3_state())
    assert out.get("vorfeld_block_grund") is None
    assert out.get("plan_gc_ausfall_vermerk") is None
    assert "opencode/m1: GO" in (out.get("plan_gc_verdikte") or [])
    assert "opencode/m2: GO" in (out.get("plan_gc_verdikte") or [])
    assert gp.route_nach_gegencheck({**_wb3_state(), **out}) == "build_node"


def test_wb3_c_unbegruendetes_nogo_nicht_bindend_aber_sichtbar():
    """Abnahme (c), seit SYS-GRAPH-PFLEGE-01 E7: ein reines Parser-NO-GO OHNE
    Begruendung im Befund macht eine Detail-/Code-Forderung nicht zum
    begruendeten Einwand — nicht bindend, aber auch nicht still uebergangen:
    der Pruefer reist mit Kennzeichnung ins Router-Urteil zum Antwort-Halt
    (ohne Router-Antwort kein Weg in den Bau)."""
    stdout = _wb3_gc_stdout(
        [_wb3_finding("m1", "NO-GO"), _wb3_finding("m2", "GO")],
        exit_verdict="NO-GO")
    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(
            2, stdout)):
        out = gp.gegencheck_node(_wb3_state())
    assert out.get("vorfeld_block_grund") is None, \
        "unbegruendetes NO-GO darf nicht binden (Regeln 3-5, 10)"
    assert out.get("plan_gc_bindend") is None
    verdikte = out.get("plan_gc_verdikte") or []
    assert any("NO-GO" in v and "OHNE Begruendung" in v for v in verdikte), \
        "der unbegruendete Einwand muss sichtbar gekennzeichnet bleiben"
    assert any("reines Parser-NO-GO" in v and "nicht bindend" in v
               for v in verdikte), "die E7-Kennzeichnung fehlt in den Verdikten"
    assert out.get("plan_gc_router_urteil") == [
        "opencode/m1 — NO-GO ohne Begründung im Befund"]
    st = {**_wb3_state(), **out}
    assert gp.route_nach_gegencheck(st) == "antwort_halt_node", \
        "ohne Router-Antwort kein Weg in den Bau (E7)"
    frage = gp._urteil_halt_frage(st)
    assert "opencode/m1 — NO-GO ohne Begründung im Befund" in frage["nogo_wortlaut"]


# --- W-GRAPH-NOGO-LESER-1: NO-GO mit Begruendungstext -> Router-Urteil -------
# Pruefer schreiben die Begruendung VOR die Verdikt-Zeile; `blockers` (nur
# NACH ihr) und `note` (nur Lauf-Stoerung) bleiben leer. Der Graph erkennt
# Text, nicht Begruendetheit: kein `bindend`, sondern Rueckweg in den EINEN
# Antwort-Halt mit ungekuerztem Wortlaut; das Set urteilt (WFB-PLAN-01).

# Form 1 (Befund 37), echter Wortlaut vollstaendig:
# plan/_runtime/W-GRAPH-SCHALTER-1_state.json, plan_gc_report.laeufe[1],
# pi/openai/gpt-6-luna, blockers=[], note="". Inhaltlich Detail-Verlangen —
# der Graph haelt trotzdem (offen genannter Preis, Plan „Risiken").
_NOGO_LESER_FORM_1 = (
    "1. **Nicht ausgewiesene Hans-Entscheidung:** Keine erkannt. Die Änderung "
    "am Regelkern ist ausdrücklich als Draft gekennzeichnet und die Abnahme "
    "durch Hans ist im Entwurf dokumentiert. Das entspricht dem Halt (4); der "
    "Entwurf sagt zudem, dass er noch nicht angewendet wurde.\n\n"
    "2. **Wege-Suche:** Der Entwurf verweist auf eine aktive Wege-Suche im "
    "Bauplan, mit Favorit und Alternativen (Entwurf, Abschnitt „Fremdlösung "
    "und Wege-Suche“). Da der bezeichnete Prüfauftrag hier aber nur den "
    "Entwurf vorlegt, kann ich den Bauplan und dessen Praxisbeleg nicht "
    "verifizieren. Die Wege-Suche ist damit für diesen Prüfgegenstand nicht "
    "nachgewiesen.\n\n"
    "3. **Fremdlösungs-Nachweis:** Die Änderung ergänzt eine Fähigkeit zur "
    "Steuerung des Graph-Starts durch einen Schalter: Ein Set kann den "
    "Graph-Weg aktivieren oder stattdessen regulär den Hand-Weg nutzen. Der "
    "Entwurf enthält dafür keine Sektion „Fremdlösungs-Nachweis“ mit den vier "
    "geforderten Angaben, sondern nur einen Verweis auf den Bauplan. Damit "
    "ist der Nachweis im geprüften Papier nicht vollständig und nicht "
    "nachprüfbar.\n\n"
    "VERDIKT: NO-GO"
)

# Form 2 (Befund 42), echter Wortlaut, gekuerzt auf die tragenden Absaetze:
# plan/_runtime/W-GRAPHWEG-SICHTBAR-1_graph_state.json, plan_gc_report.laeufe[0],
# opencode/opencode-go/deepseek-v4.1-flash, blockers=[], note="".
_NOGO_LESER_FORM_2 = (
    "**Bindender Befund 1 — Sperr-Aussage widersprüchlich und falsch:**\n"
    "`0_BAUPLAN_...W-GRAPHWEG-SICHTBAR.md:135` behauptet: „**Sperren anderer "
    "Sets:** keine der betroffenen Dateien ist gesperrt\". Vier Zeilen darüber "
    "steht in derselben Datei-Tabelle (`:131`) für "
    "`scripts/testgate_bau_auswahl.txt`: „**Gesperrt: ticket-9005 / "
    "W-SCHLANK-W3B-E3b4d-1**\", und E4 (`:143`) nennt es erneut „wartet auf "
    "Sperre ticket-9005\". Folge: Das Papier gibt auf dieselbe Frage zwei "
    "entgegengesetzte Antworten; wer Zeile 135 folgt, schreibt in eine fremde "
    "laufende Sperre.\n\n"
    "**Pflichtfragen:**\n\n"
    "3. **Fremdlösungs-Nachweis:** Nein, keine neue Fähigkeit — zwei "
    "Textgruppen einer bestehenden Ausgabe, rund 25 Zeilen in einer Datei, "
    "zwei vorhandene Leser (`set_schalter.lies_weg`, "
    "`selbstlauf.lies_stellung`). Die Ausnahme nach `WFB-FVE-01` trägt; die "
    "Begründung `:117` ist zutreffend.\n\n"
    "VERDIKT: NO-GO"
)

# Form 2b (Befund 25, Belegfall W-FVE-PFLICHTQUELLEN-1): NACHGEBAUT aus der
# Beschreibung der Akte (Zustandsdatei liegt nicht mehr vor): Ueberschrift
# „## Bindender Befund: …“, Laie-/Technik-Teil, Beleg-Zeile, Verdikt zuletzt.
_NOGO_LESER_FORM_2B = (
    "## Bindender Befund: Abnahme 1 ist falsch\n\n"
    "**Laie:** Die erste Abnahme prüft etwas anderes, als der Plan "
    "verspricht; sie würde grün, obwohl der Fehler bleibt.\n\n"
    "**Technik:** Abnahme 1 ruft nur den Leser auf, nicht die "
    "Pflichtquellen-Prüfung, die E1 baut.\n\n"
    "Beleg: `regeln/vor-jedem-bau-schritt-ueberhaupt/regel_bau_weg_ticket_graph_2026-11-15_ticket-1978.md`\n\n"
    "VERDIKT: NO-GO"
)

# Form 3 (Befund 42), echter Wortlaut, gekuerzt auf die tragenden Absaetze:
# dieselbe Zustandsdatei, claude/claude-haiku-5-5: Absatz, „Einwand
# (bindend)“, HINWEIS-Zeile, Verdikt zuletzt; blockers=[], note="".
_NOGO_LESER_FORM_3 = (
    "**Prüfung der drei Pflichtfragen**\n\n"
    "1. **Nicht ausgewiesene Hans-Entscheidung: ja.** Etappe E4 "
    "(`scripts/testgate_bau_auswahl.txt`) ist als `muss` eingestuft und im "
    "Scope als „rein\" markiert. Die Datei ist fremd gesperrt. Nach der "
    "Halte-Liste (5) ist der Sperr-Konflikt auf Weg „alt“ ein Halt, den Hans "
    "entscheidet.\n\n"
    "**Einwand (bindend):** Frage 1, siehe oben. Vorschlag zur Behebung: E4 "
    "im Plan als Halt (5) ausweisen, Hans-Vorlage und Entscheidung „Welle "
    "hält vor dem Merge an, bis ticket-9005 die Sperre freigibt“ ergänzen. Das "
    "ist eine Textänderung am Plan-Doc.\n\n"
    "HINWEIS: Die Begründung des Fremdlösungs-Entfalls verweist auf "
    "„Fähigkeit“. Der Plan sollte zusätzlich ausdrücklich nennen, welche "
    "Ausnahme der WFB-FVE-01-Liste greift, damit die Prüfung nicht auf "
    "Vermutung beruht.\n\n"
    "VERDIKT: NO-GO"
)

_NOGO_LESER_FORMEN = [
    pytest.param(_NOGO_LESER_FORM_1, "2. **Wege-Suche:**",
                 "ist der Nachweis im geprüften Papier nicht vollständig und "
                 "nicht nachprüfbar.", id="form1_luna_detail"),
    pytest.param(_NOGO_LESER_FORM_2,
                 "**Bindender Befund 1 — Sperr-Aussage widersprüchlich und falsch:**",
                 "die Begründung `:117` ist zutreffend.", id="form2_deepseek"),
    pytest.param(_NOGO_LESER_FORM_2B, "## Bindender Befund: Abnahme 1 ist falsch",
                 "Beleg: `regeln/vor-jedem-bau-schritt-ueberhaupt/regel_bau_weg_ticket_graph_2026-11-15_ticket-1978.md`", id="form2b_akte"),
    pytest.param(_NOGO_LESER_FORM_3, "**Einwand (bindend):** Frage 1",
                 "damit die Prüfung nicht auf Vermutung beruht.", id="form3_haiku"),
]


def _nogo_leser_finding(model, roh, verdict="NO-GO", **kw):
    """`_wb3_finding` unveraendert, nur um den Rohtext ergaenzt."""
    return dict(_wb3_finding(model, verdict, **kw), raw_output=roh)


def _nogo_leser_bericht(*findings):
    return {"findings": list(findings), "exit_verdict": "NO-GO"}


def _nogo_leser_ohne_verdikt(roh):
    """Erwarteter Wortlaut: Rohtext ohne die End-Verdikt-Zeile, nur gestrippt."""
    return roh.rsplit("VERDIKT: NO-GO", 1)[0].strip()


@pytest.mark.parametrize("roh,phrase,schluss", _NOGO_LESER_FORMEN)
def test_wb3_c_nogo_leser_text_nogo_fuehrt_zum_router_urteil(roh, phrase, schluss):
    """Pflicht-Test 1: Form 1/2/3 — das Text-NO-GO wird NICHT als begruendet
    klassifiziert (auch Form 3 mit „Einwand (bindend)“ nicht, auch Form 1 mit
    Detail-Verlangen nicht), der Wortlaut geht ungekuerzt ins Router-Urteil
    und der Knoten fuehrt in den Antwort-Halt zurueck."""
    werte = gp._plan_gc_werte(_nogo_leser_bericht(
        _wb3_finding("m1", "GO"), _nogo_leser_finding("m2", roh)), 2)
    assert werte["bindend"] is None
    assert len(werte["router_urteil"]) == 1
    eintrag = werte["router_urteil"][0]
    assert eintrag.startswith("opencode/m2 — ")
    assert phrase in eintrag and schluss in eintrag
    assert eintrag == "opencode/m2 — " + _nogo_leser_ohne_verdikt(roh), \
        "Wortlaut ungekuerzt, nur die Verdikt-Zeile entfernt"
    assert "VERDIKT: NO-GO" not in eintrag
    zeilen = werte["verdikt_zeilen"]
    assert "opencode/m2: NO-GO mit Begründungstext — Router-Urteil (WFB-PLAN-01)" in zeilen
    assert not any("OHNE Begruendung" in z for z in zeilen)

    stdout = _wb3_gc_stdout([_wb3_finding("m1", "GO"),
                             _nogo_leser_finding("m2", roh)], exit_verdict="NO-GO")
    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(2, stdout)):
        out = gp.gegencheck_node(_wb3_state())
    assert out.get("vorfeld_block_grund") is None
    assert out.get("plan_gc_bindend") is None
    assert out.get("plan_gc_router_urteil") == werte["router_urteil"]
    st = {**_wb3_state(), **out}
    assert gp.route_nach_gegencheck(st) == "antwort_halt_node"
    frage = gp._urteil_halt_frage(st)
    assert gp._halt_frage_je_anlass(st) == frage
    assert frage["anlass"] == "NO-GO mit Begründungstext — Router-Urteil (WFB-PLAN-01)"
    assert "Router-Urteil" in frage["frage"]
    assert frage["nogo_wortlaut"] == [eintrag]
    assert frage["fortsetzen_mit"] == (
        "--fortsetzen go (vollstaendige Befehlszeile mit allen Start-Angaben: "
        "python scripts/graph_starter.py status)")
    assert "--welle-id" not in frage["fortsetzen_mit"]
    assert "--halt-verwerfen --von gegencheck --bis gegencheck" in frage["frage"]


@pytest.mark.parametrize("roh", [
    "**VERDIKT: NO-GO**\n", "\n\nVerdikt: NO-GO\n\n", "Gate: NO GO",
    "> `VERDICT`: no_go", "### VERDIKT NO-GO", ""])
def test_wb3_c_nogo_leser_nur_verdikt_zeile_bleibt_parser_nogo(roh):
    """Pflicht-Test 2, seit SYS-GRAPH-PFLEGE-01 E7: nur Verdikt-Zeile(n) im
    Rohtext — reines Parser-NO-GO: sichtbar gekennzeichnet, NICHT bindend,
    aber zum Router-Urteil am Antwort-Halt gefuehrt."""
    werte = gp._plan_gc_werte(_nogo_leser_bericht(
        _nogo_leser_finding("m1", roh), _wb3_finding("m2", "GO")), 2)
    assert werte["bindend"] is None
    assert werte["router_urteil"] == [
        "opencode/m1 — NO-GO ohne Begründung im Befund"]
    assert any("OHNE Begruendung" in z for z in werte["verdikt_zeilen"])
    stdout = _wb3_gc_stdout([_nogo_leser_finding("m1", roh),
                             _wb3_finding("m2", "GO")], exit_verdict="NO-GO")
    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(2, stdout)):
        out = gp.gegencheck_node(_wb3_state())
    assert out.get("vorfeld_block_grund") is None
    assert out.get("plan_gc_router_urteil") == werte["router_urteil"]
    assert gp.route_nach_gegencheck({**_wb3_state(), **out}) == "antwort_halt_node"


def test_wb3_c_nogo_leser_vorrang_blockers():
    """Pflicht-Test 3: `blockers` gefuellt — bindend mit dem Blocker-Wortlaut,
    nicht dem Rohtext; kein Router-Urteil; Route END wie bisher."""
    f = _nogo_leser_finding("m2", _NOGO_LESER_FORM_3, blockers=["1. X falsch"])
    werte = gp._plan_gc_werte(_nogo_leser_bericht(_wb3_finding("m1", "GO"), f), 2)
    assert werte["bindend"] == "opencode/m2 — 1. X falsch"
    assert werte["bindend"].endswith("X falsch")
    assert werte["router_urteil"] == []
    # t3291 E5: auch Alt-Befunde nennen die konservative Klasse im Verdikt.
    assert "opencode/m2: NO-GO [Klasse Kern, vom Prüfer nicht genannt, bindend]" in werte["verdikt_zeilen"]
    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(
            2, _wb3_gc_stdout([_wb3_finding("m1", "GO"), f], "NO-GO"))):
        out = gp.gegencheck_node(_wb3_state())
    assert out.get("vorfeld_block_grund")
    assert gp.route_nach_gegencheck({**_wb3_state(), **out}) == gp.END


def test_wb3_c_nogo_leser_vorrang_note():
    """Pflicht-Test 4: `note` ohne `blockers` — bindend mit der Note."""
    f = _nogo_leser_finding("m2", _NOGO_LESER_FORM_1, note="N")
    werte = gp._plan_gc_werte(_nogo_leser_bericht(_wb3_finding("m1", "GO"), f), 2)
    assert werte["bindend"] == "opencode/m2 — N"
    assert werte["router_urteil"] == []


def test_wb3_c_nogo_leser_ausfall_bindet_nie():
    """Pflicht-Test 5: Ausfall mit Text bleibt Ausfall — weder bindend noch
    Router-Urteil (Regel 6)."""
    unsauber = _nogo_leser_finding("m1", _NOGO_LESER_FORM_3, sauber=False)
    werte = gp._plan_gc_werte(_nogo_leser_bericht(unsauber), 1)
    assert werte["ausgefallen"] == ["opencode/m1: kontingent_erschoepft"]
    assert werte["bindend"] is None and werte["router_urteil"] == []
    ohne_verdikt = _nogo_leser_finding("m1", _NOGO_LESER_FORM_3, verdict=None)
    werte = gp._plan_gc_werte(_nogo_leser_bericht(ohne_verdikt), 1)
    assert werte["ausgefallen"] == ["opencode/m1: Verdikt unparsbar"]
    assert werte["bindend"] is None and werte["router_urteil"] == []


@pytest.mark.parametrize("roh", [None, 7, ["a"], {"a": 1}])
def test_wb3_c_nogo_leser_typ_wache(roh):
    """Pflicht-Test 6, seit SYS-GRAPH-PFLEGE-01 E7: `raw_output` kein str —
    kein Absturz, reines Parser-NO-GO: nicht bindend, aber Router-Urteil am
    Antwort-Halt."""
    werte = gp._plan_gc_werte(_nogo_leser_bericht(
        _nogo_leser_finding("m1", roh), _wb3_finding("m2", "GO")), 2)
    assert werte["bindend"] is None
    assert werte["router_urteil"] == [
        "opencode/m1 — NO-GO ohne Begründung im Befund"]
    assert any("OHNE Begruendung" in z for z in werte["verdikt_zeilen"])
    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(
            2, _wb3_gc_stdout([_nogo_leser_finding("m1", roh),
                               _wb3_finding("m2", "GO")], "NO-GO"))):
        out = gp.gegencheck_node(_wb3_state())
    assert gp.route_nach_gegencheck({**_wb3_state(), **out}) == "antwort_halt_node"


def test_wb3_c_nogo_leser_go_mit_rohtext_bindet_nie():
    """Pflicht-Test 7: ein GO mit langem Rohtext, der das Format „VERDIKT:
    NO-GO“ zitiert, bleibt GO — der Leser greift nur bei verdict NO-GO."""
    roh = ("Format laut Auftrag: am Ende steht `VERDIKT: GO` oder\n"
           "VERDIKT: NO-GO\n\nAlle Aussagen geprüft, keine falsch.\n\nVERDIKT: GO")
    werte = gp._plan_gc_werte(_nogo_leser_bericht(
        _nogo_leser_finding("m1", roh, verdict="GO")), 0)
    assert werte["bindend"] is None and werte["router_urteil"] == []
    assert werte["verdikt_zeilen"] == ["opencode/m1: GO"]


def test_wb3_c_nogo_leser_zwei_text_nogo():
    """Pflicht-Test 8: zwei Text-NO-GO — beide Eintraege in Pruefer-
    Reihenfolge, beide Verdikt-Zeilen, beide Wortlaute in der Frage."""
    f1 = _nogo_leser_finding("m1", _NOGO_LESER_FORM_2)
    f2 = _nogo_leser_finding("m2", _NOGO_LESER_FORM_3)
    werte = gp._plan_gc_werte(_nogo_leser_bericht(f1, f2), 2)
    assert werte["bindend"] is None
    assert werte["router_urteil"] == [
        "opencode/m1 — " + _nogo_leser_ohne_verdikt(_NOGO_LESER_FORM_2),
        "opencode/m2 — " + _nogo_leser_ohne_verdikt(_NOGO_LESER_FORM_3)]
    for name in ("opencode/m1", "opencode/m2"):
        assert ("%s: NO-GO mit Begründungstext — Router-Urteil (WFB-PLAN-01)"
                % name) in werte["verdikt_zeilen"]
    frage = gp._urteil_halt_frage({"welle_id": "W", "set_id": "s",
                                   "plan_gc_router_urteil": werte["router_urteil"]})
    assert frage["nogo_wortlaut"] == werte["router_urteil"]


def test_wb3_c_nogo_leser_wiederholungslauf_liefert_text_nogo():
    """Pflicht-Test 9: Lauf 1 GO + Ausfall, Lauf 2 Text-NO-GO — derselbe
    Leser, genau zwei Aufrufe, Router-Urteil mit Wortlaut, kein Block."""
    aufrufe = {"n": 0}

    def fake_run(cmd, *a, **k):
        aufrufe["n"] += 1
        if aufrufe["n"] == 1:
            findings = [_wb3_finding("m1", "GO"), _wb3_finding("m2", sauber=False)]
            rc = 1
        else:
            findings = [_wb3_finding("m1", "GO"),
                        _nogo_leser_finding("m2", _NOGO_LESER_FORM_1)]
            rc = 2
        return FakeCompletedProcess(rc, _wb3_gc_stdout(findings))

    with patch.object(subprocess, "run", side_effect=fake_run):
        out = gp.gegencheck_node(_wb3_state())
    assert aufrufe["n"] == 2
    assert out.get("vorfeld_block_grund") is None
    assert out.get("plan_gc_bindend") is None
    assert out.get("plan_gc_router_urteil") == [
        "opencode/m2 — " + _nogo_leser_ohne_verdikt(_NOGO_LESER_FORM_1)]
    assert gp.route_nach_gegencheck({**_wb3_state(), **out}) == "antwort_halt_node"


# Echter Fall W-GRAPHWEG-SICHTBAR-1, eingebettet (die Laufzeit-Ablage
# plan/_runtime ist per .gitignore nicht im Repo, in CI fehlt sie).
# Quelle: plan/_runtime/W-GRAPHWEG-SICHTBAR-1_graph_state.json,
# plan_gc_report.laeufe[0] (returncode 2) — Felder cli, model, adapter_exit,
# returncode, verdict, blockers, note, raw_output der zwei Findings WOERTLICH
# und ungekuerzt. Weggelassen sind nur die fuer _plan_gc_werte unbenutzten
# Felder (Pfade, stderr_tail, Zaehler u. a.); die Zusicherungen bleiben.
_ECHTER_FALL_GRAPHWEG_SICHTBAR_1 = {
    "returncode": 2,
    "report": {"findings": [
        {
            "cli": "opencode",
            "model": "opencode-go/deepseek-v4.1-flash",
            "adapter_exit": 0,
            "returncode": 0,
            "verdict": "NO-GO",
            "blockers": [],
            "note": "",
            "raw_output": "I'll read the plan document in full first.**Kurzfassung (zwei Ebenen):** Die Welle ist fachlich sauber geerdet — ich habe die tragenden Behauptungen am Code nachgemessen: `graph_starter` kommt in `scripts/reno_" "orient.py` wirklich 0× vor (`:4446-4473` ist der Hand-Block), `lies_weg`/`lies_stellung` gibt es mit den genannten Signaturen (`set_schalter.py:111`, `selbstlauf.py:44`), und die Beispiel-Tests sind vor dem Bau wie angekündigt **4 rot / 2 grün**; beide Prüfziffern stimmen (`gate_vorflug.beispiel_bloecke`: `e4c169ad1bd7`, `edfe832ab3bb`, keine Abweichung). Der Sperr-Absatz des Plans ist aber **falsch** und widerspricht der eigenen Tabelle und der lebenden Sperrtafel — das ist kein Detailtiefe-Wunsch, sondern eine konkret unwahre Aussage mit Bau-Folge.\n\n**Bindender Befund 1 — Sperr-Aussage widersprüchlich und falsch:**\n`0_BAUPLAN_...W-GRAPHWEG-SICHTBAR.md:135` behauptet: „**Sperren anderer Sets:** keine der betroffenen Dateien ist gesperrt\". Vier Zeilen darüber steht in derselben Datei-Tabelle (`:131`) für `scripts/testgate_bau_auswahl.txt`: „**Gesperrt: ticket-9005 / W-SCHLANK-W3B-E3b4d-1**\", und E4 (`:143`) nennt es erneut „wartet auf Sperre ticket-9005\". Die lebende Tafel bestätigt die Tabelle, nicht Zeile 135: der Tafel-Datei → `active_wellen` enthält `ticket-9005 / W-SCHLANK-W3B-E3b4d-1`, Status `bau-läuft`, mit `scripts/testgate_bau_auswahl.txt` in `claimed_files`. Folge: Das Papier gibt auf dieselbe Frage zwei entgegengesetzte Antworten; wer Zeile 135 folgt, schreibt in eine fremde laufende Sperre. Und weil E4 `muss` ist und ohne die Listen-Zeile das Pre-Merge-Tor blockiert (`testgate_klassen.py:590` `delta_befunde`, Art `a`), ist der Sperr-Konflikt ein Halt-(5)-Fall, der unter „Bei Dir\" (`:25`) nicht steht.\n\n**Bindender Befund 2 — drei Sperr-Angaben ohne Deckung in der Tafel:**\n`:133` nennt „`scripts/gegencheck.py` (Sperre ticket-9004)\", „`scripts/reno_" "abschluss.py` (Sperre ticket-9001)\" und für E3 „`tests/test_codex_disziplin_adapter.py` (gesperrt: ticket-9008)\". Keine dieser drei Dateien steht in irgendeinem `active_wellen`-Eintrag; `ticket-9004` hat aktuell überhaupt keine aktive Welle, `ticket-9001` hält nur `AGENTS.md`/MEMO/PROT, `ticket-9008` nur `welle_merge.py` und vier Test-/PROT-Dateien. Nur die Angabe zu `WORKFLOW_BUILD.md` (ticket-9006) stimmt. Der „Abgleich mit Brief-Liste\" ist damit nachweislich gegen einen veralteten Stand gelaufen.\n\n**Weiterer Fund (nicht der Ablehnungsgrund, aber zu korrigieren):** Kopfzeile `:6` sagt „Klasse 1\"; die Welle berührt laut eigener Tabelle drei Dateien (`reno_" "orient.py`, neue Testdatei, `testgate_bau_auswahl.txt`). `regeln/bevor-ein-subagent-gebrieft-wird/BAUKLASSEN.md:23` begrenzt Klasse 1 auf 1 Datei, und `WORKFLOW_BUILD.md:597` stellt „Klasse 2 mit Cross-File-Substanz — ≥3 berührte Dateien\" genau auf die Prüfschwelle. Das gehört vor den Claim geklärt.\n\n**Pflichtfragen:**\n\n1. **Unausgewiesene Hans-Entscheidung:** Ja, in einem Punkt — der Sperr-Konflikt um E4 ist nach Halt-Liste (5) ein Halt-Fall (fremde laufende Sperre, Selbst-Warten nicht gebaut) und wird als interne „Wartezeit\" geführt statt Hans vorgelegt; Zeile 135 verneint ihn zusätzlich. Alles andere ist sauber ausgewiesen: E3 steht als Halt-(4)-Entwurf richtig geparkt (`:19`, `:25`, `:194-202`), die Scope-Werte sind gesetzt, die Park-Felder für `W-GRAPH-PAPIERABGLEICH-1` sind vollständig (`:184`).\n\n2. **Aktive Wege-Suche:** Ja, in knapper, aber ausreichender Form: gewählter Weg = Start-Ausgabe + Exit-Zeile; verworfen/geparkt sind Hook/Plugin (`:19`, `:144`, Halt 4), Übergabe-Vorlage in `session_workflow.md` (`:60`, Regel-Doc/Sperre) und Bau-" "Set-Start (`:60`, Geltung `WORKFLOW_BUILD.md:167`) — je mit Grund. Der Favorit ist belegt (0 Treffer `graph_starter`, Board-Befund `W-GRAPHWEG-BEFUND-R5` mit den drei Ursachen, PROT ticket-9005:147). Keine Konkurrenz, unter Klasse 3 kein Praxisbeleg nötig. Die Einstufung als „Klasse 1\" ist allerdings mit den drei berührten Dateien nicht vereinbar (siehe oben).\n\n3. **Fremdlösungs-Nachweis:** Nein, keine neue Fähigkeit — zwei Textgruppen einer bestehenden Ausgabe, rund 25 Zeilen in einer Datei, zwei vorhandene Leser (`set_schalter.lies_weg`, `selbstlauf.lies_stellung`). Die Ausnahme nach `WFB-FVE-01` („Änderungen unter etwa fünfzig Zeilen, die keine neue Fähigkeit einführen\", `WORKFLOW_BUILD.md:322`) trägt; die Begründung `:117` ist zutreffend.\n\nVERDIKT: NO-GO",
        },
        {
            "cli": "claude",
            "model": "claude-haiku-5-5",
            "adapter_exit": 0,
            "returncode": 0,
            "verdict": "NO-GO",
            "blockers": [],
            "note": "",
            "raw_output": "**Prüfung der drei Pflichtfragen**\n\n1. **Nicht ausgewiesene Hans-Entscheidung: ja.** Etappe E4 (`scripts/testgate_bau_auswahl.txt`) ist als `muss` eingestuft und im Scope als „rein\" markiert. Der Plan sagt zugleich, E4 „blockiert sonst das Pre-Merge-Tor“, steht aber „nicht im Bau-Auftrag“ und wartet auf die Sperre von ticket-9005. Die Datei ist fremd gesperrt. Nach der Halte-Liste (5) ist der Sperr-Konflikt auf Weg „alt“ ein Halt, den Hans entscheidet. Der Plan nennt ihn nicht als Halt, sagt nicht, dass die Welle vor dem Merge anhält, und schlägt stattdessen eine Aufnahme „nach Freigabe oder über Board-Vorschlag“ vor, ohne dass Hans darüber entschieden hat. Der Plan muss den Konflikt als Halt (5) mit Hans-Vorlage ausweisen und festlegen, ob die Welle vor dem Merge stoppt.\n\n2. **Wege-Suche:** Die Frage ist bei E2 belegt. Der Plan prüft die Übergabe-Vorlage als Alternative, verwirft sie begründet (Halt 4 bzw. Sperre ticket-9006) und wählt die Exit-Ausgabe 8e. Die Klasse ist 1, dafür ist kein Praxisbeleg nötig. Kein Einwand.\n\n3. **Fremdlösungs-Nachweis:** Die Welle baut keine neue Fähigkeit. Sie ändert zwei Textblöcke in `scripts/reno_" "orient.py` und nutzt die vorhandenen Leser `set_schalter.lies_weg` und `selbstlauf.lies_stellung`. Die Angaben zu `reno_" "orient.py:4446-4473` und `:5271-5290` habe ich im Code gegengeprüft, sie stimmen. Die Ausnahme-Liste von WFB-FVE-01 habe ich nicht vollständig gelesen. Einen Einwand erhebe ich deshalb nicht.\n\n**Einwand (bindend):** Frage 1, siehe oben. Vorschlag zur Behebung: E4 im Plan als Halt (5) ausweisen, Hans-Vorlage und Entscheidung „Welle hält vor dem Merge an, bis ticket-9005 die Sperre freigibt“ ergänzen. Das ist eine Textänderung am Plan-Doc.\n\nHINWEIS: Die Begründung des Fremdlösungs-Entfalls verweist auf „Fähigkeit“. Der Plan sollte zusätzlich ausdrücklich nennen, welche Ausnahme der WFB-FVE-01-Liste greift, damit die Prüfung nicht auf Vermutung beruht.\n\nVERDIKT: NO-GO",
        },
    ]},
}


def test_wb3_c_nogo_leser_echter_fall_aus_zustandsdatei():
    """Pflicht-Test 10: der echte Fall W-GRAPHWEG-SICHTBAR-1 (beide Pruefer
    NO-GO mit Text) — beide im Router-Urteil, keiner bindend. Keine Uhr,
    keine Wartezeit; die Betriebsdaten sind eingebettet, keine Datei noetig."""
    lauf = _ECHTER_FALL_GRAPHWEG_SICHTBAR_1
    werte = gp._plan_gc_werte(lauf["report"], lauf["returncode"])
    nogo = [f for f in lauf["report"]["findings"] if f.get("verdict") == "NO-GO"]
    assert len(nogo) == 2
    assert werte["bindend"] is None
    assert len(werte["router_urteil"]) == 2
    assert "Einwand (bindend)" in werte["router_urteil"][1]


# --- W-GRAPH-NOGO-LESER-1, Pflicht-Test 7a: der Halt-Weg im echten Graphen ---


@pytest.fixture
def nogo_leser_lauf(tmp_path, monkeypatch):
    """Echter Graph + Checkpoint im tmp-Ordner; nur Modell-/Prozessgrenzen
    ersetzt (Muster `lauf` in test_graph_steuer_profil.py)."""
    (tmp_path / "_runtime").mkdir(parents=True)
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "fixture-head")
    (tmp_path / "plan.md").write_text("# Plan-Fassung\n", encoding="utf-8")
    state = _e2_state(tmp_path)
    state.update({"vorfeld_tor_scharf": True, "worktree_root": str(tmp_path),
                  "plan_docs": ["plan.md"], "konzept_doc": "plan.md",
                  "hauptplan_doc": "plan.md", "steuer_profil_name": "test"})
    return state


def _nogo_leser_runner(spur, plan_gc_findings, kontra_offen=False):
    """Prozessgrenze: Plan-GC liefert die gegebenen Findings und zaehlt in
    `spur`; Kontra mit offenem Angriff auf Wunsch; sonst `_e2_fake_run`."""
    def runner(cmd, *a, **k):
        teile = [str(c) for c in cmd]
        if (kontra_offen and str(gp.KONTRA_SCRIPT) in teile
                and "treue" not in teile):
            spur.append("kontra")
            return FakeCompletedProcess(0, json.dumps({
                "auswertbar": 2, "gegencheck": {"findings": [
                    {"run_status": "ok", "raw_output": "## KONTRA-BEFUND\n"
                     "Bauteil A -> streichen - Beleg: fixture.py:1",
                     "pruefung_id": "kontra000002"}]}}))
        if str(gp.GEGENCHECK_SCRIPT) in teile and "plan" in teile:
            spur.append("plan-gc")
            return FakeCompletedProcess(2, _wb3_gc_stdout(plan_gc_findings, "NO-GO"))
        return _e2_fake_run(cmd, *a, **k)
    return runner


def _nogo_leser_zaehle_gegencheck(monkeypatch):
    """Zaehlt die Besuche von gegencheck_node (build_graph liest den Namen)."""
    besuche = []
    echt = gp.gegencheck_node

    def gezaehlt(state):
        besuche.append(1)
        return echt(state)
    monkeypatch.setattr(gp, "gegencheck_node", gezaehlt)
    return besuche


_NOGO_LESER_TEXT_FINDINGS = [_wb3_finding("m1", "GO"),
                             _nogo_leser_finding("m2", _NOGO_LESER_FORM_3)]


@pytest.mark.parametrize("go_wort", ["go", "GO", "Go"])
def test_wb3_c_nogo_leser_halt_dann_go_ohne_zweiten_plan_gc(
        nogo_leser_lauf, monkeypatch, go_wort):
    """7a (a)+(b): der Lauf haelt dynamisch am Antwort-Halt mit dem Wortlaut;
    `go` betritt gegencheck_node ein zweites Mal OHNE Pruefer-Lauf und
    erreicht die Anmeldung; genau EIN Plan-GC-Aufruf. Der Halt nimmt `go`
    gross/klein-blind an — die Abkuerzung muss dieselben Schreibweisen
    erkennen (Audit Runde 1: `GO` startete den Plan-GC erneut)."""
    state = nogo_leser_lauf
    spur = []
    monkeypatch.setattr(gp.subprocess, "run",
                        _nogo_leser_runner(spur, _NOGO_LESER_TEXT_FINDINGS))
    besuche = _nogo_leser_zaehle_gegencheck(monkeypatch)
    erster = gp.run(state, steuer_profil="test")
    assert erster.get("__interrupt__")
    frage = erster["__interrupt__"][0].value
    assert frage["anlass"] == gp.URTEIL_HALT_ANLASS
    assert frage["nogo_wortlaut"] == [
        "opencode/m2 — " + _nogo_leser_ohne_verdikt(_NOGO_LESER_FORM_3)]
    assert erster.get("build_returncode") is None
    stand = gp.faden_steuere_stand(state["checkpoint_db"], state["welle_id"])
    assert stand["halt_art"] == "dynamisch"
    assert stand["next"] == ["antwort_halt_node"]
    assert "--halt-verwerfen" in stand["wartender_halt_grund"]
    # Starter nutzt exakt die Graph-Abweisung; der Leseweg aendert den Faden nicht.
    assert gp.faden_steuere_stand(state["checkpoint_db"], state["welle_id"]) == stand
    fp_vorher = stand["werte"].get("freigegebener_plan_fp")
    assert spur.count("plan-gc") == 1 and len(besuche) == 1

    # Wie vor 4d: abweichendes Aufrufer-Paar wird beim Fortsetzen nicht angewendet.
    fortsetz_eingabe = dict(state, build_cli="anderes-programm", build_model="anderes-modell",
                          wahl_grund="fremder Grund")
    zweiter = gp.run(fortsetz_eingabe, fortsetzen=go_wort, steuer_profil="test")
    assert not zweiter.get("__interrupt__")
    for feld in ("build_cli", "build_model", "wahl_grund"):
        assert zweiter.get(feld) == stand["werte"].get(feld)
    assert zweiter["build_returncode"] == 0, "claim_node -> build erreicht"
    assert spur.count("plan-gc") == 1, "kein zweiter Plan-Gegencheck"
    assert len(besuche) == 2, "gegencheck_node zweimal betreten"
    werte = gp.faden_steuere_stand(state["checkpoint_db"], state["welle_id"])["werte"]
    assert werte["plan_gc_router_urteil"] == []
    assert werte.get("freigegebener_plan_fp") == fp_vorher


def test_wb3_c_nogo_leser_beide_go_kein_halt(nogo_leser_lauf, monkeypatch):
    """7a (a), Gegenprobe: beide GO — kein Halt, ein Plan-GC, Bau erreicht."""
    state = nogo_leser_lauf
    spur = []
    monkeypatch.setattr(gp.subprocess, "run", _nogo_leser_runner(
        spur, [_wb3_finding("m1", "GO"), _wb3_finding("m2", "GO")]))
    out = gp.run(state, steuer_profil="test")
    assert not out.get("__interrupt__")
    assert out["build_returncode"] == 0
    assert spur.count("plan-gc") == 1


@pytest.mark.parametrize("antwort", ["nein", "go:abc"])
def test_wb3_c_nogo_leser_andere_antwort_endet(nogo_leser_lauf, monkeypatch, antwort):
    """7a (c): jede andere Antwort als `go` beendet den Lauf benannt — kein
    zweiter gegencheck_node-Besuch, keine Anmeldung, kein Bau."""
    state = nogo_leser_lauf
    spur = []
    monkeypatch.setattr(gp.subprocess, "run",
                        _nogo_leser_runner(spur, _NOGO_LESER_TEXT_FINDINGS))
    besuche = _nogo_leser_zaehle_gegencheck(monkeypatch)
    assert gp.run(state, steuer_profil="test").get("__interrupt__")
    zweiter = gp.run(state, fortsetzen=antwort, steuer_profil="test")
    grund = zweiter.get("antwort_halt_grund") or ""
    assert gp.URTEIL_HALT_ANLASS in grund
    assert gp.route_nach_antwort_halt(zweiter) == gp.END
    assert len(besuche) == 1
    assert zweiter.get("build_returncode") is None
    assert spur.count("plan-gc") == 1


def test_wb3_c_nogo_leser_zwei_besuche_im_selben_faden(nogo_leser_lauf, monkeypatch):
    """7a (d): Kontra-Angriff offen UND Text-NO-GO — Besuch 1 haelt mit der
    Kontra-Frage, Besuch 2 mit der Urteil-Frage (frische Antwort noetig: der
    erste Resume-Wert wird NICHT uebertragen), zweites `go` -> Anmeldung."""
    state = nogo_leser_lauf
    spur = []
    monkeypatch.setattr(gp.subprocess, "run", _nogo_leser_runner(
        spur, _NOGO_LESER_TEXT_FINDINGS, kontra_offen=True))
    erster = gp.run(state, steuer_profil="test")
    frage1 = erster["__interrupt__"][0].value
    assert frage1["kontra_angriffe"] and "anlass" not in frage1
    assert spur == ["kontra"]

    zweiter = gp.run(state, fortsetzen="go", steuer_profil="test")
    assert zweiter.get("__interrupt__"), \
        "Besuch 2 muss erneut halten (Resume-Wert nicht uebertragen)"
    frage2 = zweiter["__interrupt__"][0].value
    assert frage2["anlass"] == gp.URTEIL_HALT_ANLASS
    assert "kontra_angriffe" not in frage2
    assert spur == ["kontra", "plan-gc"]
    assert zweiter.get("build_returncode") is None

    dritter = gp.run(state, fortsetzen="go", steuer_profil="test")
    assert not dritter.get("__interrupt__")
    assert dritter["build_returncode"] == 0
    assert spur == ["kontra", "plan-gc"]


@pytest.mark.parametrize("plan_geaendert", [False, True])
def test_wb3_c_nogo_leser_plan_nach_halt_geaendert_fail_closed(
        nogo_leser_lauf, tmp_path, monkeypatch, plan_geaendert):
    """7a (f): produktive Welle; die Freigabe bindet den Fingerabdruck der
    geprueften Fassung VOR dem Halt. Aendert das Set den Plan nach dem Halt
    und sagt `go`, endet das Fortsetzen fail-closed VOR jedem Unterprozess —
    Sicherung (v) nennt `Plan seit der Prüfung geändert`; unveraendert laeuft
    das Fortsetzen durch (W-GRAPH-ABSCHLUSS-KNOTEN-1 E2)."""
    state = nogo_leser_lauf
    wt = _wb2_worktree(tmp_path)
    fp = _wb2_fp(wt)
    state.update(_wb2_state(wt, fp))
    # Die Freigabe soll der Lauf selbst binden, nicht die Fixture.
    state.update({"erwarteter_plan_fp": None, "freigegebener_plan_fp": None,
                  "steuer_profil_name": "test"})
    import wurzeln
    monkeypatch.setattr(wurzeln, "porcelain_dirty_paths", lambda out: [])
    _zweig_kein_gegenstand(monkeypatch)
    pruef_ticket_attrappe(monkeypatch, gp)
    task = tmp_path / "auftrag.md"
    task.write_text("Fixture-Bau", encoding="utf-8")
    state["build_task_file"] = str(task)
    spur = []
    monkeypatch.setattr(gp.subprocess, "run",
                        _nogo_leser_runner(spur, _NOGO_LESER_TEXT_FINDINGS))

    erster = gp.run(state, steuer_profil="test")
    assert erster.get("__interrupt__")
    werte = gp.faden_steuere_stand(state["checkpoint_db"], state["welle_id"])["werte"]
    # #3187 W5: gebunden ist der Wert der geprueften Fassung; der Plan bleibt unveraendert.
    assert werte["freigegebener_plan_fp"] == _wb2_fp(wt) == fp
    spur_vorher = list(spur)
    if plan_geaendert:
        Path(wt, WB2_PLAN_DOC).write_text("# Andere Fassung\n", encoding="utf-8")
        with pytest.raises(RuntimeError) as exc:
            gp.run(state, fortsetzen="go", steuer_profil="test")
        assert "Plan seit der Prüfung geändert" in str(exc.value), exc.value
        assert spur == spur_vorher, "nach der Abweichung lief ein Unterprozess"
    else:
        zweiter = gp.run(state, fortsetzen="go", steuer_profil="test")
        assert zweiter.get("bau_go_block_grund") is None
        assert zweiter["build_returncode"] == 0
    assert spur.count("plan-gc") == 1, "kein zweiter Plan-GC nach der Antwort"


def test_wb3_c_nogo_leser_kantenform():
    """7a (e): neue bedingte Kante gegencheck_node -> antwort_halt_node."""
    g = gp.build_graph().get_graph()
    bedingte = {(e.source, e.target) for e in g.edges if e.conditional}
    assert ("gegencheck_node", "antwort_halt_node") in bedingte


def test_wb3_c_geheimnis_fail_closed():
    """Exit 3 vom Plan-GC: Geheimnis ist terminal (Regel 8) — fail-closed
    END ohne Claim/Bau; bereinigen und erneut laufen ist Menschen-Arbeit."""
    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(
            3, "")):
        out = gp.gegencheck_node(_wb3_state())
    assert "Geheimnis" in (out.get("vorfeld_block_grund") or "")
    from langgraph.graph import END
    assert gp.route_nach_gegencheck({**_wb3_state(), **out}) == END


def test_wb3_c_beide_go_scharf_weiter_zum_halt():
    """Sauberer Normalfall: beide Pruefer sauber GO -> weiter zum EINEN Halt,
    kein Vermerk, kein Block."""
    with patch.object(subprocess, "run", return_value=FakeCompletedProcess(
            0, _wb3_gc_stdout([_wb3_finding("m1", "GO"),
                               _wb3_finding("m2", "GO")]))):
        out = gp.gegencheck_node(_wb3_state())
    assert out.get("vorfeld_block_grund") is None
    assert out.get("plan_gc_ausfall_vermerk") is None
    assert sorted(out.get("plan_gc_verdikte") or []) == \
        sorted(["opencode/m1: GO", "opencode/m2: GO"])
    assert gp.route_nach_gegencheck({**_wb3_state(), **out}) == "build_node"


def test_wb3_c_gegencheck_ohne_plan_docs_fail_closed():
    """gegencheck_node ohne Plan-Doc: benannter Ausgang, kein Subprocess."""
    with patch.object(subprocess, "run") as fake_run:
        out = gp.gegencheck_node(_wb3_state(plan_docs=[]))
        assert fake_run.call_count == 0
    assert "keine Plan-Dokumente" in (out.get("vorfeld_block_grund") or "")


def test_wb3_c_nogo_nach_ausfall_im_wiederholungslauf_bindet():
    """Regel 6 + 4 zusammen: Versuch 1 Pruefer-A GO, Pruefer-B Ausfall;
    Wiederholung liefert Pruefer-B NO-GO MIT Begruendung — Urteile beider
    Versuche zaehlen zusammen, das NO-GO bindet (END)."""
    aufrufe = {"n": 0}

    def fake_run(cmd, *a, **k):
        aufrufe["n"] += 1
        if aufrufe["n"] == 1:
            findings = [_wb3_finding("m1", "GO"), _wb3_finding("m2", sauber=False)]
            rc = 1
        else:
            findings = [_wb3_finding("m1", "GO"),
                        _wb3_finding("m2", "NO-GO", blockers=["Z falsch (b.py:3)"])]
            rc = 2
        return FakeCompletedProcess(rc, _wb3_gc_stdout(findings))

    with patch.object(subprocess, "run", side_effect=fake_run):
        out = gp.gegencheck_node(_wb3_state())
    assert out.get("plan_gc_bindend") is not None
    from langgraph.graph import END
    assert gp.route_nach_gegencheck({**_wb3_state(), **out}) == END


# --- Verdrahtung + Reissleine -------------------------------------------------


def test_wb3_route_nach_plan_fuehrt_vorfeld_zuerst():
    from langgraph.graph import END
    # Block gewinnt IMMER.
    assert gp.route_nach_plan(
        {"plan_block_grund": "unsauber", "bau_go_tor_scharf": True,
         "vorfeld_tor_scharf": True}) == END
    # Vorfeld-Knoten NUR bei scharfem Bau-Go-Tor UND scharfem Vorfeld-Tor.
    assert gp.route_nach_plan(
        {"bau_go_tor_scharf": True, "vorfeld_tor_scharf": True}) == "kontra_node"
    # Ohne Vorfeld-Schalter: byte-gleich zu vor W-b3 (E2-Verhalten).
    assert gp.route_nach_plan(
        {"bau_go_tor_scharf": True, "vorfeld_tor_scharf": False}) == "build_node"
    assert gp.route_nach_plan({"bau_go_tor_scharf": True}) == "build_node"
    # Vorfeld ohne Bau-Go-Tor gibt es nicht (kein Bau-Go-Pfad).
    assert gp.route_nach_plan(
        {"bau_go_tor_scharf": False, "vorfeld_tor_scharf": True}) == "kontra_node"


def test_wb3_reissleine_ohne_schalter_ruft_kein_vorfeld_und_keine_neuen_argv():
    """Ohne --vorfeld-tor (falsy im State): kein kontra.py-Aufruf und kein
    gegencheck-Lauf mit --pruef-art plan — exakt die drei Alt-Aufrufe."""
    state = _base_state()
    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(list(cmd))
        if str(gp.GEGENCHECK_SCRIPT) in [str(c) for c in cmd]:
            return FakeCompletedProcess(0, _wb3_gc_stdout(
                [_wb3_finding("m1", "GO"), _wb3_finding("m2", "GO")]))
        return FakeCompletedProcess(0)

    with patch.object(gp, "_current_head_sha", lambda cwd: "deadbeef"), \
            patch.object(subprocess, "run", side_effect=fake_run):
        gp.run(state)
    assert len(calls) == 3, "build/test/pruefen — kein vierter Aufruf"
    assert not any(str(gp.KONTRA_SCRIPT) in [str(c) for c in cmd]
                   for cmd in calls), "kontra.py wurde ohne Schalter gerufen"
    assert not any("plan" in cmd[i + 1:i + 2]
                   for cmd in calls
                   for i, c in enumerate(cmd)
                   if c == "--pruef-art"), \
        "Plan-GC lief ohne Schalter"


def test_wb3_knoten_melden_verdrahtungsfehler_statt_still_durchzuwinken():
    """Hausmuster bau_go_node: wird ein Vorfeld-Knoten trotz ausgeschaltetem
    Tor betreten, ist die Verdrahtung kaputt — RuntimeError, kein Durchwinken."""
    with pytest.raises(RuntimeError, match="Verdrahtungsfehler"):
        gp.kontra_node(_wb3_state(vorfeld_tor_scharf=False))
    with pytest.raises(RuntimeError, match="Verdrahtungsfehler"):
        gp.gegencheck_node(_wb3_state(vorfeld_tor_scharf=False))


def test_wb3_bau_go_frage_zeigt_vorfeld_befunde():
    """W-b3-Karte `_bau_go_frage`-Zeile: Kontra-Angriffe + GC-Verdikt (+ der
    bereits vorhandene Plan-Fingerabdruck) gehen in die Frage ein — NUR LESEN."""
    frage = gp._antwort_halt_frage({
        "welle_id": "TEST-wb3", "set_id": "ticket-9010",
        "erwarteter_plan_fp": "abc123",
        "kontra_angriffe": ["Bauteil A -> streichen - Beleg: scripts/a.py:10"],
        "plan_gc_verdikte": ["opencode/m1: GO", "opencode/m2: NO-GO"],
        "plan_gc_bindend": "",
        "plan_gc_ausfall_vermerk": "geprueft von weniger als 2",
    })
    assert frage["kontra_angriffe"] == [
        "Bauteil A -> streichen - Beleg: scripts/a.py:10"]
    # Der Plan-GC kommt ERST nach der Antwort: kein ungeprüfter FP in der Frage.
    assert "plan_gc_verdikte" not in frage and "plan_fp" not in frage
    assert frage["treue_luecken"] == []


# --- (e) WFB_STATION_KNOTEN per AST ohne Import -------------------------------


def test_wb3_e_wfb_station_knoten_ast_lesbar_mit_realen_knoten():
    """Abnahme (e): die Konstante ist per `ast` OHNE Modul-Import lesbar
    (genau die Form, die der fruehere E1-Drift-Melder las; entfallen mit W-ABBAU-4B) und
    jeder Wert ist ein real deklarierter add_node-Name."""
    quelle = (REPO_ROOT / "scripts" / "graph_prototype_w_graph2.py").read_text(
        encoding="utf-8")
    baum = _ast.parse(quelle)  # NICHT importieren — der Leser darf das nicht
    zuordnung = {}
    knoten = set()
    for node in _ast.walk(baum):
        if (isinstance(node, _ast.Call)
                and isinstance(node.func, _ast.Attribute)
                and node.func.attr == "add_node" and node.args):
            a0 = node.args[0]
            if isinstance(a0, _ast.Constant) and isinstance(a0.value, str):
                knoten.add(a0.value)
        if isinstance(node, _ast.Assign):
            for ziel in node.targets:
                if (isinstance(ziel, _ast.Name)
                        and ziel.id == "WFB_STATION_KNOTEN"
                        and isinstance(node.value, _ast.Dict)):
                    for k, v in zip(node.value.keys, node.value.values):
                        assert isinstance(k, _ast.Constant) and isinstance(
                            k.value, str), "Key keine String-Konstante"
                        assert isinstance(v, _ast.Constant) and isinstance(
                            v.value, str), "Wert keine String-Konstante"
                        zuordnung[k.value] = v.value
    assert zuordnung == {
        "WFB-BEISPIELE-01": "beispiel_node",
        "WFB-KONTRA-01": "kontra_node",
        "WFB-TREUE-01": "treue_node",
        "WFB-PLAN-01": "gegencheck_node",
        "WFB-PLANDOC-01": "plandoc_node",
        "WFB-FVE-01": "gegencheck_node",
    }
    assert set(zuordnung.values()) <= knoten, (
        "tote Zuordnung: %s" % (set(zuordnung.values()) - knoten))
    # Und die Namen sind im KOMPILIERTEN Graphen wirklich Knoten.
    compiled = gp.build_graph()
    g = compiled.get_graph()
    for name in zuordnung.values():
        assert name in set(g.nodes.keys())


# ---------------------------------------------------------------------------
# Treue-Knoten (SYS-GRAPH-PLANPHASE-01): Wiederholung, Stufe klein und
# Pruefer-Override — Verhalten ohne Claim/Lease, byte-gleich zu vorher.
# ---------------------------------------------------------------------------

def _treue_bau_state(tmp_path, monkeypatch, **extra):
    (tmp_path / "_runtime").mkdir(parents=True)
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    state = {"welle_id": "TEST-treue-bau", "native": "claude",
             "vorfeld_tor_scharf": True, "konzept_doc": "k.md",
             "hauptplan_doc": "h.md"}
    state.update(extra)
    return state


def _treue_bau_report(n, modell="claude-sonnet-5-5"):
    return {"verb": "treue", "geprueft_von": "%s von 2" % n,
            "pruefer": [{"platz": i, "model": m, "auswertbar": i < n,
                         "abbruch_grund": None if i < n else "test_ausfall",
                         "raw_output": "volle Antwort" if i < n else "Prompt is too long"}
                        for i, m in enumerate((modell, "openai/gpt-6.1-sol"))]}


def test_treue_transient_heilt_letzter_stand_zaehlt_alle_versuche_bleiben(tmp_path, monkeypatch):
    state = _treue_bau_state(tmp_path, monkeypatch)
    calls = []

    def runner(cmd, **kwargs):
        calls.append(list(cmd))
        assert "timeout" not in kwargs
        n = len(calls)
        return FakeCompletedProcess(2 if n == 1 else 0,
                                    json.dumps(_treue_bau_report(n)))

    monkeypatch.setattr(gp.subprocess, "run", runner)
    out = gp.treue_node(state)
    assert calls[0] == calls[1] and len(calls) == 2
    assert out["treue_geprueft_von"] == "2 von 2" and out["treue_returncode"] == 0
    assert "Prompt is too long" in out["treue_ausfall_vermerk"]
    gespeichert = json.loads(Path(out["treue_berichte"]).read_text(encoding="utf-8"))
    assert [v["report"]["geprueft_von"] for v in gespeichert["versuche"]] == ["1 von 2", "2 von 2"]


@pytest.mark.parametrize("rc,stdout,grund", [(2, "", "JSON"), (0, "[]", "JSON"),
                                            (91, "", "91"), (3, "", "Geheimnis")])
def test_treue_unbrauchbarer_start_kein_retry_kein_halt(tmp_path, monkeypatch, rc, stdout, grund):
    state = _treue_bau_state(tmp_path, monkeypatch)
    calls = []

    def runner(cmd, **kwargs):
        calls.append(cmd)
        return FakeCompletedProcess(rc, stdout, "ROHER FEHLER")

    monkeypatch.setattr(gp.subprocess, "run", runner)
    out = gp.treue_node(state)
    assert len(calls) == 1
    assert grund in out["vorfeld_block_grund"] and "ROHER FEHLER" in out["vorfeld_block_grund"]
    assert gp.route_nach_treue(out) == gp.END


def test_treue_stufe_klein_nur_ohne_konzept_vor_motor(tmp_path, monkeypatch):
    state = _treue_bau_state(tmp_path, monkeypatch, konzept_doc="keins")
    haupt = tmp_path / "h.md"
    haupt.write_text("# BAUPLAN\n## Ziel-Karte\nentfällt, Stufe klein, weil Einzelkorrektur\n", encoding="utf-8")
    calls = []

    def runner(cmd, **kwargs):
        calls.append(cmd)
        return FakeCompletedProcess(1, "", "Feld Versuchsobjekt fehlt")

    monkeypatch.setattr(gp.subprocess, "run", runner)
    out = gp.treue_node(state)
    assert calls == [] and "Einzelkorrektur" in out["treue_vermerk"]
    assert "entfällt, Stufe klein" in gp._antwort_halt_frage(out)["treue_vermerk"]
    assert gp.route_nach_treue(out) == "antwort_halt_node"
    state["konzept_doc"] = "k.md"
    assert gp.treue_node(state)["vorfeld_block_grund"]
    assert len(calls) == 1


@pytest.mark.parametrize("overrides,erwartet", [
    ([], []),
    ([(0, "opencode", "openai/gpt-6.1-sol"), (1, "opencode", "deepseek/deepseek-flash")],
     ["0=opencode:openai/gpt-6.1-sol", "1=opencode:deepseek/deepseek-flash"]),
])
def test_treue_node_reicht_pruefer_override_durch(
        tmp_path, monkeypatch, overrides, erwartet):
    state = _treue_bau_state(tmp_path, monkeypatch,
                            plandoc_schreibmodell="claude-sonnet-5-5",
                            pruefer_override=overrides)
    calls = []

    def runner(cmd, **kwargs):
        calls.append(cmd)
        return FakeCompletedProcess(0, json.dumps(_treue_bau_report(2, "claude-sonnet-5-5")))

    monkeypatch.setattr(gp.subprocess, "run", runner)
    gp.treue_node(state)
    assert [calls[0][i + 1] for i, wert in enumerate(calls[0])
            if wert == "--pruefer-override"] == erwartet


def _alt_checkpoint_fortsetzen(wt_tmp, monkeypatch, neues_schema):
    """Schreibt einen Checkpoint mit Altschluessel treue_platz0 (Alt-Schema) bis
    zum Profil-Halt und setzt ihn per CLI unter `neues_schema` fort."""
    class AltGraphState(gp.GraphState):
        treue_platz0: str

    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")
    state = _e2_state(wt_tmp, welle_id="TEST-1195-alt-checkpoint")
    state["treue_platz0"] = "claude:claude-opus-5-5"
    with monkeypatch.context() as alt:
        alt.setattr(gp, "GraphState", AltGraphState)
        with patch.object(subprocess, "run", side_effect=_e2_fake_run):
            erster = gp.run(state)
    assert erster["statisch_halt_vor"] == ["build_node"]
    ausgabe = wt_tmp / "fortgesetzt.json"
    argv = [
        "--welle-id", state["welle_id"], "--set-id", "ticket-9010",
        "--vorfeld-tor", "aus", "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", "t.md", "--build-out-dir", "out",
        "--test-path", "tests/some_test.py", "--native", "claude", "--prompt-file", "p.md",
        "--eskalation", "off", "--steuer-profil", "vor_bau",
        "--checkpoint-db", state["checkpoint_db"], "--state-out", str(ausgabe),
        "--fortsetzen", "go",
    ]
    with monkeypatch.context() as neu:
        neu.setattr(gp, "GraphState", neues_schema)
        with patch.object(subprocess, "run", side_effect=_e2_fake_run):
            rc = gp.main(argv)
    return rc, json.loads(ausgabe.read_text(encoding="utf-8"))


def test_alt_checkpoint_mit_treue_platz0_laesst_sich_per_cli_fortsetzen(
        wt_tmp, monkeypatch):
    """B1 #1195: Mit dem aktuellen Schema (Schluessel als unbenutztes Feld
    behalten) laesst sich ein Alt-Checkpoint mit treue_platz0 fortsetzen; der
    Altschluessel wirkt nicht auf die Pruefer-Auswahl."""
    rc, final = _alt_checkpoint_fortsetzen(wt_tmp, monkeypatch, gp.GraphState)
    assert rc == 0
    assert final["build_returncode"] == 0
    assert not final.get("pruefer_override")


def test_alt_checkpoint_unter_schema_ohne_treue_platz0_bleibt_haengen(
        wt_tmp, monkeypatch):
    """B1 #1195 Beleg, warum treue_platz0 als unbenutztes Feld stehen bleibt:
    Unter einem Schema OHNE den Schluessel haelt das Fortsetzen erneut am
    Profil-Halt (Exit 2, Bau nicht gelaufen). Faellt dieser Test, ist der
    Schluessel entfernbar."""
    import typing
    ohne = {k: v for k, v in gp.GraphState.__annotations__.items()
            if k != "treue_platz0"}
    NeuGraphState = typing.TypedDict("NeuGraphState", ohne)
    rc, final = _alt_checkpoint_fortsetzen(wt_tmp, monkeypatch, NeuGraphState)
    assert rc == 2
    assert final["build_returncode"] is None


def test_w_rg_9_gespeicherter_lauf_mit_alten_stellungsfeldern_laesst_sich_fortsetzen(
        wt_tmp, monkeypatch):
    """W-RG-9 (Audit Runde 1): Ein VOR dem Abbau gespeicherter Lauf traegt im Zustand noch
    `selbstlauf_start` und `selbstlauf_marke` (Stand 352bd233d, graph_prototype_w_graph2.py).
    Er wird mit dem Alt-Schema bis zum Profil-Halt auf Platte geschrieben und dann ueber den
    Weg von `--fortsetzen go` (SqliteSaver, derselbe Faden) unter dem heutigen Schema geladen.
    Erwartung: ohne Fehler weiter bis zum Bau-Knoten (Exit 0, build_returncode 0)."""
    from langgraph.checkpoint.sqlite import SqliteSaver
    from typing import Optional

    class AltGraphState(gp.GraphState):
        selbstlauf_start: Optional[str]
        selbstlauf_marke: Optional[int]

    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "deadbeef")
    state = _e2_state(wt_tmp, welle_id="TEST-wrg9-alt-stellung")
    state["selbstlauf_start"] = "an"
    state["selbstlauf_marke"] = 123456789
    with monkeypatch.context() as alt:
        alt.setattr(gp, "GraphState", AltGraphState)
        with patch.object(subprocess, "run", side_effect=_e2_fake_run):
            erster = gp.run(state)
    assert erster["statisch_halt_vor"] == ["build_node"]
    # Beleg: der gespeicherte Faden traegt die Altfelder wirklich.
    conn = _sqlite3.connect(state["checkpoint_db"], check_same_thread=False)
    try:
        gespeichert = SqliteSaver(conn).get_tuple(
            {"configurable": {"thread_id": state["welle_id"]}})
    finally:
        conn.close()
    werte = gespeichert.checkpoint["channel_values"]
    assert werte["selbstlauf_start"] == "an" and werte["selbstlauf_marke"] == 123456789
    ausgabe = wt_tmp / "fortgesetzt_wrg9.json"
    argv = [
        "--welle-id", state["welle_id"], "--set-id", "set-" "r-10",
        "--vorfeld-tor", "aus", "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", "t.md", "--build-out-dir", "out",
        "--test-path", "tests/some_test.py", "--native", "claude", "--prompt-file", "p.md",
        "--eskalation", "off", "--steuer-profil", "vor_bau",
        "--checkpoint-db", state["checkpoint_db"], "--state-out", str(ausgabe),
        "--fortsetzen", "go",
    ]
    with patch.object(subprocess, "run", side_effect=_e2_fake_run):
        rc = gp.main(argv)
    final = json.loads(ausgabe.read_text(encoding="utf-8"))
    assert rc == 0, final
    assert final["build_returncode"] == 0


# ---------------------------------------------------------------------------
# SYS-DOCWACHT-01 BW5-8 — klarer Halt-Grund im Bau-Graphen. Ein Waechter-Halt
# (Exit 1 + stderr-Zeile mit HALT_PRAEFIX) ist ein benannter Halt, kein
# Werkzeug-/Pruefer-Ausfall: keine Wiederholung, Ende vor Claim/Bau. Der
# Notausgang kommt nur aus der Startoption und wird durchgereicht.
# ---------------------------------------------------------------------------

_DW_HALT_STDERR = (
    "[DOCWACHT] form R9 " + _REL_VORHABEN + "/bauplaene/PLAN_X.md:9 — keine Wellen-Tabelle\n" +
    "[DOCWACHT] HALT (plan_pruefung): R9 (form) PLAN_X.md:9 — keine Wellen-Tabelle"
    " — Plan reparieren lassen, dann erneut; kein Werkzeug-Ausfall. Begründete"
    " Ausnahme: --docwacht-notausgang '<Grund>'\n")


def test_kontra_node_docwacht_halt_grund():
    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(list(cmd))
        return FakeCompletedProcess(1, "", _DW_HALT_STDERR)

    with patch.object(subprocess, "run", side_effect=fake_run):
        out = gp.kontra_node(_wb3_state())
    assert len(calls) == 1
    assert out["docwacht_halt"] is True and out["kontra_returncode"] == 1
    assert out["vorfeld_block_grund"].startswith(gp.DOCWACHT_HALT_GRUND)
    assert "Werkzeug-/Aufruf-/IO-Fehler" not in out["vorfeld_block_grund"]
    assert "[DOCWACHT] HALT (plan_pruefung)" in out["vorfeld_block_grund"]
    assert gp.route_nach_kontra({**_wb3_state(), **out}) == gp.END


def test_kontra_node_exit1_ohne_waechter_zeile_bleibt_werkzeugfehler():
    with patch.object(subprocess, "run",
                      return_value=FakeCompletedProcess(1, "", "Traceback ...")) as runner:
        out = gp.kontra_node(_wb3_state())
    assert runner.call_count == 2
    assert runner.call_args_list[0] == runner.call_args_list[1]
    assert "nach einer Wiederholung" in out["vorfeld_block_grund"]
    assert "docwacht_halt" not in out
    assert "Werkzeug-/Aufruf-/IO-Fehler" in out["vorfeld_block_grund"]


def test_gegencheck_node_kein_wiederholen_bei_docwacht_halt():
    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(list(cmd))
        return FakeCompletedProcess(1, "", _DW_HALT_STDERR)

    with patch.object(subprocess, "run", side_effect=fake_run):
        out = gp.gegencheck_node(_wb3_state())
    assert len(calls) == 1                     # keine Wiederholung (Regel 6 greift nicht)
    assert out["docwacht_halt"] is True
    assert out["vorfeld_block_grund"].startswith(gp.DOCWACHT_HALT_GRUND)
    assert out.get("plan_gc_ausfall_vermerk") is None
    assert out["plan_gc_report"]["laeufe"][0]["wiederholung"] is None
    assert gp.route_nach_gegencheck({**_wb3_state(), **out}) == gp.END


def test_treue_node_kein_wiederholen_bei_docwacht_halt(tmp_path, monkeypatch):
    state = _treue_bau_state(tmp_path, monkeypatch)
    calls = []

    def runner(cmd, **kwargs):
        calls.append(cmd)
        return FakeCompletedProcess(1, "", _DW_HALT_STDERR)

    monkeypatch.setattr(gp.subprocess, "run", runner)
    out = gp.treue_node(state)
    assert len(calls) == 1
    assert out["docwacht_halt"] is True and out["treue_returncode"] == 1
    assert out["vorfeld_block_grund"].startswith(gp.DOCWACHT_HALT_GRUND)
    assert "ohne gültigen JSON-Befund" not in out["vorfeld_block_grund"]
    assert gp.route_nach_treue(out) == gp.END


def test_docwacht_kern_nicht_ladbar_heutige_beschriftung(monkeypatch, capsys):
    monkeypatch.setattr(gp, "_docwacht_halt_praefix", lambda: None)
    with patch.object(subprocess, "run",
                      return_value=FakeCompletedProcess(1, "", _DW_HALT_STDERR)):
        out = gp.kontra_node(_wb3_state())
    assert "docwacht_halt" not in out
    assert "Werkzeug-/Aufruf-/IO-Fehler" in out["vorfeld_block_grund"]


def test_graph_reicht_notausgang_durch(tmp_path, monkeypatch):
    # Wie die argv-Vertragstests: keine Papier-Suche im echten ks-bau-Ticket.
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    doc = _wb3_state()["plan_docs"][0]
    state = _wb3_state(docwacht_notausgang="Probe-Grund")
    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(list(cmd))
        return FakeCompletedProcess(1, "", "Traceback ...")

    with patch.object(subprocess, "run", side_effect=fake_run):
        gp.kontra_node(state)
        gp.gegencheck_node(state)
    assert calls[0] == [sys.executable, str(gp.KONTRA_SCRIPT), "run", "--native", "claude",
                        "--plan-doc", _wb3_plan_doc_pfad(doc),
                        "--docwacht-notausgang", "Probe-Grund", "--set-id", "ticket-9010"]
    assert calls[1][-4:] == ["--docwacht-notausgang", "Probe-Grund", "--set-id", "ticket-9010"]
    assert "--welle-id" not in calls[0]
    # Treue reicht ebenso durch.
    t_state = _treue_bau_state(tmp_path, monkeypatch, docwacht_notausgang="Probe-Grund",
                               set_id="ticket-9010")
    t_calls = []
    monkeypatch.setattr(gp.subprocess, "run",
                        lambda cmd, **k: t_calls.append(cmd) or FakeCompletedProcess(1, "", _DW_HALT_STDERR))
    gp.treue_node(t_state)
    assert t_calls[0][-4:] == ["--docwacht-notausgang", "Probe-Grund", "--set-id", "ticket-9010"]
    # Ohne Startoption: argv byte-gleich (kein Schalter angehaengt).
    assert gp._docwacht_notausgang_argv(_wb3_state()) == []


def test_graph_cli_notausgang_leerer_grund_ist_aufruf_fehler(capsys):
    pflicht = ["--welle-id", "TEST-dw", "--set-id", "ticket-9010", "--native", "claude",
               "--prompt-file", "x.md", "--build-cli", "claude", "--build-model", "m",
               "--build-task-file", "t.md", "--build-out-dir", "o", "--test-path", "t.py"]
    rc = gp.main(pflicht + ["--docwacht-notausgang", "  "])
    assert rc == 1
    assert "braucht einen Grund" in capsys.readouterr().err
    args = gp._build_arg_parser().parse_args(pflicht + ["--docwacht-notausgang", "G"])
    assert args.docwacht_notausgang == "G"
    assert gp._build_arg_parser().parse_args(pflicht).docwacht_notausgang is None

# W-GRAPH-ABSCHLUSS-KNOTEN-1: entfallene Graph-Tests sind per Commit-Zeile Test-entfernt abgemeldet.


# ---------------------------------------------------------------------------
# W-FREMDKOPIE-2 (E9, E10): Plan bleibt im Steuer-Ordner, Audit sieht den Diff.
# ---------------------------------------------------------------------------


def test_fk2_plan_wurzel_beide_faelle_und_alt_zustand(tmp_path, monkeypatch):
    steuer = tmp_path / "steuer"
    steuer.mkdir()
    monkeypatch.setattr(gp, "REPO_ROOT", steuer)
    werkstueck = str(tmp_path / "werkstueck")
    # Mit Schalter: Steuer-Wurzel, egal wo das Werkstueck liegt.
    assert gp.plan_wurzel({"workspace_root": werkstueck,
                           "plan_im_steuerordner": True}) == str(steuer)
    # Ohne Schalter: die Arbeits-Wurzel.
    assert gp.plan_wurzel({"workspace_root": werkstueck,
                           "plan_im_steuerordner": False}) == werkstueck
    # Alt-Zustand ohne das Feld (und ohne Wurzel): unveraendert Vorgabe.
    assert gp.plan_wurzel({}) == gp.arbeits_wurzel({})
    assert gp.plan_wurzel({"workspace_root": werkstueck}) == werkstueck


def test_fk2_pruefe_bau_freigabe_findet_plan_im_steuerordner(tmp_path, monkeypatch):
    steuer = tmp_path / "steuer"
    (steuer / _ort_wurzeln.REL_VORHABEN / "bauplaene").mkdir(parents=True)
    (steuer / WB2_PLAN_DOC).write_text(WB2_PLAN_TEXT, encoding="utf-8", newline="")
    fremd = tmp_path / "fremd"
    fremd.mkdir()
    monkeypatch.setattr(gp, "REPO_ROOT", steuer)
    _zweig_kein_gegenstand(monkeypatch)
    fp = _wb2_fp(str(steuer).replace("\\", "/"))
    state = _wb2_state(str(fremd).replace("\\", "/"), fp)
    # Ohne Schalter sucht der Pruefwert im Werkstueck und findet nichts.
    ok, grund = gp.pruefe_bau_freigabe(state)
    assert ok is False and "nicht berechenbar" in grund, grund
    # Mit Schalter liest er den Plan im Steuer-Ordner.
    state["plan_im_steuerordner"] = True
    assert gp.pruefe_bau_freigabe(state) == (True, "")


def _fk2_git_werkstueck(tmp_path):
    """Echtes lokales Git: origin/main = erster Commit, HEAD = zweiter."""
    wt = tmp_path / "werkstueck"
    wt.mkdir()

    def git(*a):
        p = subprocess.run(["git", "-C", str(wt), *a], capture_output=True,
                           text=True, encoding="utf-8")
        assert p.returncode == 0, p.stderr
    git("init", "-q", "-b", "main")
    git("config", "user.email", "t@example.org")
    git("config", "user.name", "t")
    (wt / "a.txt").write_text("alt\n", encoding="utf-8")
    git("add", "-A")
    git("commit", "-q", "-m", "eins")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    (wt / "a.txt").write_text("alt\nNEUE-ZEILE-IM-DIFF\n", encoding="utf-8")
    git("commit", "-q", "-am", "zwei")
    return wt


class _FK2Fertig:
    returncode = 0
    stdout = '{"exit_verdict": "GO"}'
    stderr = ""


def _fk2_gegencheck_fake(monkeypatch, gesehen):
    echtes_run = subprocess.run

    def fake_run(cmd, **kw):
        if str(gp.GEGENCHECK_SCRIPT) in [str(c) for c in cmd]:
            pf = cmd[cmd.index("--prompt-file") + 1]
            gesehen["cmd"] = list(cmd)
            gesehen["pfad"] = pf
            gesehen["inhalt"] = Path(pf).read_text(encoding="utf-8")
            return _FK2Fertig()
        return echtes_run(cmd, **kw)

    monkeypatch.setattr(subprocess, "run", fake_run)


def test_fk2_pruefen_node_haengt_diff_an_und_raeumt_auf(tmp_path, monkeypatch):
    wt = _fk2_git_werkstueck(tmp_path)
    auftrag = tmp_path / "auftrag.md"
    auftrag.write_text("PRUEF-AUFTRAG\n", encoding="utf-8")
    gesehen = {}
    _fk2_gegencheck_fake(monkeypatch, gesehen)
    st = _esk_state()
    st["prompt_file"] = str(auftrag)
    st["workspace_root"] = str(wt)
    out = gp.pruefen_node(st)
    assert out["pruefen_verdict"] == "GO"
    assert gesehen["pfad"] != str(auftrag)
    assert gesehen["inhalt"].startswith("PRUEF-AUFTRAG\n")
    assert "Bau-Diff" in gesehen["inhalt"]
    assert "+NEUE-ZEILE-IM-DIFF" in gesehen["inhalt"]
    assert not Path(gesehen["pfad"]).exists()
    # Das Original bleibt unveraendert.
    assert auftrag.read_text(encoding="utf-8") == "PRUEF-AUFTRAG\n"


def test_fk2_pruefen_node_git_fehler_endet_benannt(tmp_path, monkeypatch):
    kein_git = tmp_path / "leer"
    kein_git.mkdir()
    auftrag = tmp_path / "auftrag.md"
    auftrag.write_text("PRUEF-AUFTRAG\n", encoding="utf-8")
    gesehen = {}
    _fk2_gegencheck_fake(monkeypatch, gesehen)
    st = _esk_state()
    st["prompt_file"] = str(auftrag)
    st["workspace_root"] = str(kein_git)
    with pytest.raises(RuntimeError, match="git diff origin/main...HEAD"):
        gp.pruefen_node(st)
    assert "cmd" not in gesehen        # kein Audit ohne Diff


def test_fk2_pruefen_node_ohne_wurzel_haengt_trotzdem_diff_an(tmp_path, monkeypatch):
    # Vormals test_fk2_pruefen_node_ohne_wurzel_argv_byte_gleich (umbenannt in SYS-GRAPH-PFLEGE-01 E3, Ticket #2222: der Pruef-Auftrag ist seit E3 immer eine Temp-Kopie mit Diff, daher nicht mehr byte-gleich).
    # E3 (SYS-GRAPH-PFLEGE-01): kein Schalter mehr — auch ohne ausdrueckliches
    # Werkstueck (Wurzel = Standard-Arbeitsbaum) geht der Diff in den Auftrag.
    wt = _fk2_git_werkstueck(tmp_path)
    auftrag = tmp_path / "auftrag.md"
    auftrag.write_text("PRUEF-AUFTRAG\n", encoding="utf-8")
    gesehen = {}
    _fk2_gegencheck_fake(monkeypatch, gesehen)
    monkeypatch.setattr(gp, "arbeits_wurzel_mit_herkunft",
                        lambda state: (str(wt), False))
    st = _esk_state()
    st["prompt_file"] = str(auftrag)
    st["workspace_root"] = None
    gp.pruefen_node(st)
    assert gesehen["pfad"] != str(auftrag)
    assert "+NEUE-ZEILE-IM-DIFF" in gesehen["inhalt"]
    assert "Beispiele: entfällt" in gesehen["inhalt"]

# #1195 (Hans-Go 2026-11-04): Treue-Sondertests (eigene Freigabe treue, Platz 0, Opus-Tausch) entfernt; Abmeldung im Commit-Trailer Test-entfernt.


# ===========================================================================
# SYS-FREMD-REPARATUR-01 W1 E3 — der Projekt-Befehl statt pytest (Plan B).
# Hermetisch: Wegwerf-Werkstuecke in tmp_path (H5). Das halbe Werkstueck
# laeuft mit unserem eigenen Python und exit 1 — argv und Rot-Linie sind
# gleichbehandelt mit Node; der echte Node-Lauf haengt unten mit skipif
# (sichtbarer Grund; seine echte Abdeckung traegt das Durchspiel E6).
# Achtung Naht: `patch.object(gp.subprocess, "run", ...)` ersetzt das GLOBALE
# Modulattribut — der eigene echte Aufruf kommt deshalb aus einer Referenz,
# die VOR dem Patch geholt wurde.
# ===========================================================================
_ECHTE_SUBPROCESS_RUN = subprocess.run


def _fremd_state(werk, **ueber):
    state = _base_state()
    state["workspace_root"] = str(werk)
    state["test_path"] = "ks-projekt.json"
    state.update(ueber)
    return state


def _echte_laeufe(calls):
    """Fake subprocess.run, der die echten Projekt-Laeufe durchreicht (H6:
    Zeitgrenze je echtem Aufruf, keine stdin-Kopplung)."""
    def echt(cmd, **kw):
        calls.append(list(cmd))
        return _ECHTE_SUBPROCESS_RUN(cmd, capture_output=True, text=True,
                                     encoding="utf-8", errors="replace",
                                     timeout=120,
                                     **{k: v for k, v in kw.items()
                                        if k in ("cwd", "env")})
    return echt


def test_fremd_rot_nennt_test_im_log_und_im_block(tmp_path, monkeypatch, capsys):
    """#5343: der Fremd-Zweig schweigt im Log nicht mehr; die Fehlerzeile steht
    in stderr und in `test_rot_block`, auch wenn sie im 5-Zeilen-Tail fehlt."""
    werk = tmp_path / "werkstueck-rot"
    werk.mkdir()
    (werk / "ks-projekt.json").write_text(
        '{"test": ["python", "rot.py"]}', encoding="utf-8")
    fehler = "FAILED tests/test_x.py::test_y - assert 1 == 2"
    (werk / "rot.py").write_text(
        "print(%r)\n"
        "for i in range(12):\n"
        "    print(f'fuell-{i}')\n"
        "raise SystemExit(1)\n" % fehler, encoding="utf-8")
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "fremd-sha")
    calls = []
    with patch.object(gp.subprocess, "run", side_effect=_echte_laeufe(calls)):
        result = gp.test_node(_fremd_state(werk))
    err = capsys.readouterr().err
    assert "[TEST] ⛔ Projekt-Testlauf rot" in err
    assert fehler in err
    assert result["test_rot_block"][0].startswith(
        "[TEST] ⛔ Projekt-Testlauf rot")
    assert fehler in result["test_rot_block"]
    assert "fuell-11" in result["test_output_tail"]
    assert fehler not in result["test_output_tail"]
    assert result["test_returncode"] == 1


def test_test_node_fremd_faehrt_den_projekt_befehl_ohne_pytest(tmp_path, monkeypatch, capsys):
    """Der halbe Bau zeigt rot: der Projekt-Befehl endet mit Exit 1, pytest
    wird NICHT gerufen, und der Aufrufer-Fall der Plan-B-Tabelle haelt."""
    werk = tmp_path / "werkstueck99"
    werk.mkdir()
    (werk / "ks-projekt.json").write_text('{"test": ["python", "halb.py"]}', encoding="utf-8")
    (werk / "halb.py").write_text("import sys; sys.exit(1)\n", encoding="utf-8")
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "fremd-sha")
    calls = []
    with patch.object(gp.subprocess, "run", side_effect=_echte_laeufe(calls)):
        result = gp.test_node(_fremd_state(werk))
    assert calls and "pytest" not in " ".join(calls[0]), calls
    assert calls[0] == [sys.executable, "halb.py"], calls
    assert result["test_returncode"] == 1 and result["test_beleg_art"] == "exit-code"
    assert result["test_commit_sha"] == "fremd-sha"
    assert result["test_gelaufen_anzahl"] is None
    assert result["test_uebersprungen_anzahl"] is None
    meld = capsys.readouterr().err
    assert "--test-path" in meld and "wirkt nicht auf den Befehl" in meld, meld

    # Aufrufer-Fall (Plan-B-Tabelle): Exit 1 haelt — `e4_testbeleg_fehlt` ist
    # None (der Exit selbst ist der Beleg), aber `_abschluss_bereit` verlangt
    # test_returncode == 0.
    abschluss = _fremd_state(werk, welle_id="W-echt-ohne-test-marke")
    abschluss.update(test_returncode=1, test_beleg_art="exit-code",
                     test_commit_sha="fremd-sha", build_returncode=0,
                     pruefen_returncode=0, pruefen_verdict="GO")
    assert gp._abschluss_bereit(abschluss) is False


def test_test_node_fremd_exit_0_ohne_testzahl_ist_rot(tmp_path, monkeypatch):
    """#3236 E7: auch am scharfen Tor genuegt Exit 0 ohne Testzahl nicht."""
    werk = tmp_path / "werkstueck-lebendig"
    werk.mkdir()
    (werk / "ks-projekt.json").write_text('{"test": ["python", "lebendig.py"]}', encoding="utf-8")
    (werk / "lebendig.py").write_text("print('ok')\n", encoding="utf-8")
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "fremd-sha")
    with patch.object(gp.subprocess, "run", side_effect=_echte_laeufe([])):
        result = gp.test_node(_fremd_state(werk, uebernahme_tor_scharf=True))
    assert result["test_returncode"] == 1
    assert result["test_gelaufen_anzahl"] is None
    assert "nicht erkennbar" in "\n".join(result["test_output_tail"])


def test_test_node_fremd_kaputte_projekt_datei_ist_rc2_mit_text(tmp_path, monkeypatch):
    werk = tmp_path / "werkstueck-kaputt"
    werk.mkdir()
    (werk / "ks-projekt.json").write_text("{kaputt", encoding="utf-8")
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "fremd-sha")
    with patch.object(gp.subprocess, "run") as fake:
        result = gp.test_node(_fremd_state(werk))
    assert fake.call_count == 0, "ein Mangeltext startet keinen Befehl"
    assert result["test_returncode"] == 2 and result["test_beleg_art"] == "exit-code"
    assert result["test_output_tail"], result


def test_test_node_ohne_projekt_datei_faehrt_pytest_wie_vor_e3(tmp_path, monkeypatch, capsys):
    """Ohne ks-projekt.json im Werkstueck (auch am Bau-System-Repo, Plan B):
    byte-gleiches pytest-argv und eine Rueckgabe ohne Art-Markierung."""
    werk = tmp_path / "werkstueck-pytest"
    werk.mkdir()
    state = _fremd_state(werk)
    state["test_path"] = "tests/some_test.py"
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "abc123")
    calls = []

    def fake_run(cmd, capture_output=True, text=True, **_kw):
        calls.append(list(cmd))
        return FakeCompletedProcess(returncode=0)

    with patch.object(gp.subprocess, "run", side_effect=fake_run):
        result = gp.test_node(state)
    assert calls == [[sys.executable, "-m", "pytest", "tests/some_test.py"]]
    assert result["test_beleg_art"] is None
    assert "ks-projekt.json" not in capsys.readouterr().err


def test_projekt_datei_an_der_steuer_wurzel_ist_kein_fremd_werkstueck(tmp_path, monkeypatch, capsys):
    """Etappe 5.3 #3547 (Haus ks-bau): liegt `ks-projekt.json` in der
    Steuer-Wurzel selbst, faehrt der Lauf ohne `--workspace-root` pytest wie im
    Bau-System-Repo; ein anderer Arbeits-Baum mit der Datei bleibt Fremd."""
    steuer = tmp_path / "haus"
    steuer.mkdir()
    (steuer / "ks-projekt.json").write_text('{"test": ["python", "-m", "pytest", "-q"]}', encoding="utf-8")
    monkeypatch.setattr(gp, "REPO_ROOT", steuer)
    assert gp._fremd_projekt_datei(steuer) is False
    assert gp._uebernahme_erwartung_blockt({}, None).startswith("KEINE ERWARTUNG")
    anders = tmp_path / "werkstueck"
    anders.mkdir()
    (anders / "ks-projekt.json").write_text('{"test": ["python", "x.py"]}', encoding="utf-8")
    assert gp._fremd_projekt_datei(anders) is True

    state = _fremd_state(steuer)
    state.pop("workspace_root", None)
    state["test_path"] = "tests/some_test.py"
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "abc123")
    calls = []

    def fake_run(cmd, capture_output=True, text=True, **_kw):
        calls.append(list(cmd))
        return FakeCompletedProcess(returncode=0)

    with patch.object(gp.subprocess, "run", side_effect=fake_run):
        result = gp.test_node(state)
    assert calls == [[sys.executable, "-m", "pytest", "tests/some_test.py"]]
    assert result["test_beleg_art"] is None
    assert "ks-projekt.json" not in capsys.readouterr().err


def test_erwartung_pflicht_entfaellt_am_fremd_werkstueck_und_bleibt_draussen(tmp_path):
    """Vorab-Pruefung des Plans (Plan B, `:6412`): am Werkstueck mit
    ks-projekt.json entfaellt die Mindest-Erwartung, sonst bleibt sie."""
    werk = tmp_path / "werkstueck-fremd"
    werk.mkdir()
    (werk / "ks-projekt.json").write_text('{"test": ["python", "x.py"]}', encoding="utf-8")
    assert gp._uebernahme_erwartung_blockt({"workspace_root": str(werk)}, None) is None
    assert gp._uebernahme_erwartung_blockt({"workspace_root": str(werk)}, 5) is None
    block = gp._uebernahme_erwartung_blockt({"workspace_root": str(tmp_path)}, None)
    assert block.startswith("KEINE ERWARTUNG")


def _npm_cmd():
    for name in ("npm.cmd", "npm", "npm.exe"):
        pfad = shutil.which(name)
        if pfad:
            return pfad
    return None


_NPM_GRUND = ("npm ist in der Wegwerf-Umgebung dieses Laufs nicht erreichbar;"
              " die echte Node-Abdeckung laeuft im Durchspiel (E6, ks-org-Runner).")


@pytest.mark.timeout(300)
@pytest.mark.skipif(_npm_cmd() is None, reason=_NPM_GRUND)
def test_test_node_fremd_node_echt_roter_dann_gruener_lauf(tmp_path, monkeypatch, capsys):
    """Echtes npm im Wegwerf-Werkstueck, wie die Plan-B-Messung: ohne Datei
    endet `node --test zaehler.test.mjs` mit Exit 1, mit Datei mit Exit 0.
    Der Fremd-Tail traegt stdout UND stderr (Vorlage B; sonst bliebe der
    Fehler-Fingerabdruck bei stderr-Ausgaben leer). Grenze je Lauf: die
    pytest-Mark-Zeitgrenze oben; das Testen der Ausgabe ist nicht Teil des
    Vertrags von test_node selbst (kein Zeitlimit, laut benannt im Plan)."""
    npm = _npm_cmd()
    werk = tmp_path / "werkstueck-node"
    werk.mkdir()
    (werk / "ks-projekt.json").write_text(
        json.dumps({"test": [npm, "run", "pruefung"]}), encoding="utf-8")
    (werk / "package.json").write_text(
        json.dumps({"name": "npm-probe", "version": "0.0.0",
                    "scripts": {"pruefung": "node --test zaehler.test.mjs"}}),
        encoding="utf-8")
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "fremd-sha")
    calls = []
    with patch.object(gp.subprocess, "run", side_effect=_echte_laeufe(calls)):
        rot = gp.test_node(_fremd_state(werk))
    assert rot["test_returncode"] != 0 and rot["test_beleg_art"] == "exit-code", rot
    tail = "\n".join(rot["test_output_tail"])
    assert tail, "node-Fehler sind stderr; der Tail muss sie tragen"

    (werk / "zaehler.test.mjs").write_text(
        "import test from 'node:test'; import assert from 'node:assert';\n"
        "test('zaehlt', () => assert.equal(1, 1));\n", encoding="utf-8")
    # node:test ist kein Vitest: das optionale Feld liefert den Lauf-Beleg.
    (werk / "ks-projekt.json").write_text(
        json.dumps({"test": [npm, "run", "pruefung"],
                    "test_zaehlen": ["node", "-e", "console.log(1)"]}), encoding="utf-8")
    gruen = gp.test_node(_fremd_state(werk))
    assert gruen["test_returncode"] == 0, gruen["test_output_tail"]
    assert gruen["test_gelaufen_anzahl"] == 1


# ===========================================================================
# SYS-FREMD-REPARATUR-01 W1 E5 — `gegencheck_node` reicht `--bau-modell`
# durch, aber NUR mit `--plan-auftrag`: dann schrieb `build_model` den Plan
# (plandoc_node); der spätere Bauer ist sonst nicht Autor (Plan-D-Tabelle).
# ===========================================================================


def test_gegencheck_node_plan_gc_bei_plan_auftrag_nennt_den_autor(monkeypatch):
    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(list(cmd))
        return FakeCompletedProcess(0, _wb3_gc_stdout(
            [_wb3_finding("m1", "GO"), _wb3_finding("m2", "GO")]))

    st = _wb3_state(plan_auftrag=str(gp.REPO_ROOT / "plan" / "auftrag.md"))
    st["build_model"] = "glm-bauer"
    with patch.object(subprocess, "run", side_effect=fake_run):
        out = gp.gegencheck_node(st)
    assert out.get("vorfeld_block_grund") is None
    assert "--bau-modell" in calls[0]
    assert calls[0][calls[0].index("--bau-modell") + 1] == "glm-bauer"
    # Ein Bau-Override aendert nicht den Autor des Plans (N1).
    calls.clear()
    st["bau_modell_override"] = "glm-ersatz"
    with patch.object(subprocess, "run", side_effect=fake_run):
        gp.gegencheck_node(st)
    assert calls[0][calls[0].index("--bau-modell") + 1] == "glm-bauer"


def test_gegencheck_node_plan_gc_ohne_plan_auftrag_bau_modell_los(monkeypatch):
    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(list(cmd))
        return FakeCompletedProcess(0, _wb3_gc_stdout(
            [_wb3_finding("m1", "GO"), _wb3_finding("m2", "GO")]))

    st = _wb3_state()
    st["build_model"] = "glm-bauer"
    with patch.object(subprocess, "run", side_effect=fake_run):
        gp.gegencheck_node(st)
    assert "--bau-modell" not in calls[0]


def test_gegencheck_node_plan_gc_us_bezogen_auftrag_ohne_bau_modell(monkeypatch):
    """Gesetzter plan_auftrag, aber kein build_model im State (Alt-Aufrufer):
    kein --bau-modell wie vor E5."""
    calls = []

    def fake_run(cmd, *a, **k):
        calls.append(list(cmd))
        return FakeCompletedProcess(0, _wb3_gc_stdout(
            [_wb3_finding("m1", "GO"), _wb3_finding("m2", "GO")]))

    st = _wb3_state(plan_auftrag=str(gp.REPO_ROOT / "plan" / "auftrag.md"))
    with patch.object(subprocess, "run", side_effect=fake_run):
        gp.gegencheck_node(st)
    assert "--bau-modell" not in calls[0]


# ---------------------------------------------------------------------------
# Nachbesserung Runde 1 (pi-NO-GO): im Fremd-Zweig ist der Exit-Code der Beleg.
# Ein voller Lauf mit TEST--Kennung und Test-Tor `warn` darf bei rotem
# Projekt-Test nicht mit Exit 0 enden (das Warn-Tor blockt nicht, die
# Landungspflicht entfaellt fuer TEST-Wellen).
# ---------------------------------------------------------------------------


def test_main_voller_lauf_test_welle_projekt_exit_rot_bleibt_rot(monkeypatch, tmp_path):
    final = _base_state(welle_id="TEST-fremd-exit-rot")
    final.update(
        build_returncode=0, pruefen_returncode=0, pruefen_verdict="GO",
        test_returncode=1, test_beleg_art="exit-code",
        test_commit_sha="abc", test_gate_ok=False,
        test_tor_scharf=False, teil=None, abschluss_ergebnis=None,
    )
    monkeypatch.setattr(gp, "run", lambda *a, **k: final)
    hauptplan = tmp_path / "plan.md"
    hauptplan.write_text("# Plan\n", encoding="utf-8")
    argv = [
        "--welle-id", "TEST-fremd-exit-rot", "--set-id", "ticket-9002",
        "--build-cli", "opencode", "--build-model", "m",
        "--build-task-file", "t.md", "--build-out-dir", "out",
        "--test-path", "ks-projekt.json", "--native", "claude",
        "--prompt-file", "p.md", "--konzept-doc", "keins",
        "--hauptplan-doc", str(hauptplan),
    ]
    assert gp.main(argv) == 1, "roter Projekt-Exit muss bei warn rot bleiben"
    final["test_returncode"] = 0
    assert gp.main(argv) == 0, "gruener Projekt-Exit bleibt gruen"


# --------------------------------------------------------------------------- #
# SYS-GRAPH-PFLEGE-01 E2 (#2221): Audit-Halt, Einheiten (ohne Graph-Lauf)
# --------------------------------------------------------------------------- #
def _audit_state(**kw):
    st = {"welle_id": "TEST-e2", "set_id": "ticket-9", "naechstes_ziel": "bauen",
          "audit_halt_anlass": gp.AUDIT_HALT_ANLASS,
          "audit_nogo_wortlaut": ["a/b — EINWAND: Zeile1\nZeile2"]}
    st.update(kw)
    return st


def test_audit_halt_frage_zeigt_wortlaut_und_drei_wege():
    frage = gp._halt_frage_je_anlass(_audit_state())
    assert "Zeile1\nZeile2" in frage
    assert "go" in frage and "bindet" in frage and "alles andere" in frage


@pytest.mark.parametrize("antwort,weg,grund", [
    ("go", "go", False), ("bindet", "bindet", False),
    ("Nein", None, True), ("go:abc", None, True)])
def test_audit_halt_antwort_wertet_aus_und_setzt_anlass_zurueck(antwort, weg, grund):
    ergebnis = gp._audit_halt_antwort(_audit_state(), antwort)
    assert ergebnis["audit_halt_weg"] == weg
    assert bool(ergebnis["antwort_halt_grund"]) is grund
    assert ergebnis["audit_halt_anlass"] is None      # naechste Runde haelt wieder
    assert ergebnis["audit_nogo_wortlaut"] == []
    if grund:
        assert repr(antwort) in ergebnis["antwort_halt_grund"]
    if antwort == "go":
        assert "Zeile1\nZeile2" in ergebnis["audit_urteil_vermerk"]


def test_audit_halt_routen():
    assert gp.route_nach_pruefung(_audit_state()) == "antwort_halt_node"
    assert gp.route_nach_antwort_halt({"audit_halt_weg": "bindet"}) == "build_node"
    assert gp.route_nach_antwort_halt(
        {"audit_halt_weg": "bindet", "antwort_halt_grund": "x"}) == gp.END
    assert gp.route_nach_antwort_halt({}) == "gegencheck_node"
    assert gp.route_nach_pruefung(
        _audit_state(audit_halt_anlass=None, abbruch_grund="x")) == "abbruch_node"

# W-ABBAU-11 (#1009): Tests dieser Datei abgemeldet, Grund in der Commit-Zeile `Test-entfernt:`.


# --- E2 #2221 Nachbesserung Runde 1 -----------------------------------------

def _e2_abschluss_zustand(**ueber):
    z = dict(welle_id="w-e2", teil=None, build_returncode=0,
             test_returncode=0, test_gate_ok=True,
             pruefen_returncode=1, pruefen_verdict="NO-GO",
             abbruch_grund=None, commit_block_grund=None)
    z.update(ueber)
    return z


def test_e2_abschluss_bereit_nach_go_am_audit_halt():
    """`go` am Audit-Halt (Vermerk gesetzt) zaehlt wie ein Audit-GO."""
    with patch.object(gp, "e4_testbeleg_fehlt", return_value=False):
        assert gp._abschluss_bereit(_e2_abschluss_zustand(
            audit_urteil_vermerk="Router-Urteil go")) is True
        # ohne Vermerk bleibt ein NO-GO ein NO-GO
        assert gp._abschluss_bereit(_e2_abschluss_zustand()) is False


def test_e2_maengel_block_nimmt_note_ohne_rohtext():
    report = dict(findings=[dict(cli="c", model="m", verdict="NO-GO",
                                 note="Begruendung nur in note")])
    block = gp.e2_maengel_block(report, 1)
    assert block and "Begruendung nur in note" in block


def test_e2_bindet_ohne_rueckkanal_schalter_leitet_auftrag_ab(tmp_path):
    """`bindet` bringt den Einwand auch bei ausgeschaltetem Schalter in den Auftrag."""
    auftrag = tmp_path / "auftrag.md"
    auftrag.write_text("Auftrag", encoding="utf-8")
    state = dict(letzte_quelle="pruefung", build_task_file=str(auftrag),
                 pruefen_report=dict(findings=[dict(
                     cli="c", model="m", verdict="NO-GO",
                     einwaende=["EINWAND: X kaputt"])]))
    up = gp.e2_auftrag_ableiten(state)
    assert up.get("e2_task_file")
    assert "X kaputt" in Path(up["e2_task_file"]).read_text(encoding="utf-8")


def _3473_report(kennung="audit-1"):
    return {"findings": [{"pruefung_id": kennung, "cli": "c", "model": "m",
                          "verdict": "NO-GO", "einwaende": ["EINWAND: X kaputt"]}]}


def test_3473_report_marke_ist_inhaltsbezogen_und_idempotent():
    report = _3473_report()
    state = {"letzte_quelle": "pruefung", "pruefen_report": report}
    maengel, neu, marke = gp.e2_maengel_fortschreiben(state)
    assert neu and len(maengel) == 1 and marke
    state.update(e2_maengel=maengel, e2_report_fp=marke)
    # Andere Schluesselreihenfolge darf keine zweite Verarbeitung ausloesen.
    state["pruefen_report"] = {"findings": [dict(reversed(list(report["findings"][0].items())))]}
    assert gp.e2_maengel_fortschreiben(state) == (maengel, False, marke)
    state["pruefen_report"] = _3473_report("audit-2")
    neue_maengel, neu, neue_marke = gp.e2_maengel_fortschreiben(state)
    assert neu and len(neue_maengel) == 2 and neue_marke != marke


def test_3473_altfaden_wortlautvergleich_und_neuer_auftrag(tmp_path):
    report = _3473_report()
    block = gp.e2_maengel_block(report, 1)
    original = tmp_path / "auftrag.md"
    original.write_bytes(b"NEUER AUFTRAG\r\n")
    state = {"letzte_quelle": "pruefung", "pruefen_report": report,
             "e2_maengel": [block], "build_task_file": str(original), "e2_task_file": None}
    updates = gp.e2_auftrag_ableiten(state)
    assert updates["e2_report_fp"] and "e2_maengel" not in updates
    inhalt = Path(updates["e2_task_file"]).read_bytes()
    assert inhalt.startswith(original.read_bytes())
    assert inhalt.decode("utf-8").count(block) == 1


@pytest.mark.parametrize("feld", ["plan_fp_bau", "erwarteter_plan_fp", "freigegebener_plan_fp"])
def test_3473_erbe_vergleicht_den_echten_planstand(tmp_path, capsys, feld):
    plan = tmp_path / "plan.md"
    plan.write_text("# Plan\nFassung A\n", encoding="utf-8")
    state = {"workspace_root": str(tmp_path), "plan_docs": ["plan.md"]}
    fp, _, _ = gp._plan_pruefwert(gp.plan_wurzel(state), state["plan_docs"])
    assert fp
    alt = dict(state, **{feld: fp}, e2_maengel=[], audit_nogo_runden=2,
               letzte_quelle="pruefung", pruefen_report=_3473_report())
    compiled = types.SimpleNamespace(get_state=lambda cfg: types.SimpleNamespace(values=alt))
    erbe = gp._erbe_aus_altem_faden(compiled, {}, state, {"von": "bau"})
    assert len(erbe["e2_maengel"]) == 1 and erbe["audit_nogo_runden"] == 2
    assert erbe["e2_report_fp"] and erbe["e2_task_file"] is None
    assert erbe["audit_nogo_wortlaut"] == gp._audit_nogo_wortlaut(alt["pruefen_report"])
    assert len(capsys.readouterr().err.splitlines()) == 1
    plan.write_text("# Plan\nFassung B\n", encoding="utf-8")
    assert gp._erbe_aus_altem_faden(compiled, {}, state, {"von": "bau"}) == {}
    assert "Plan-Fassung geändert" in capsys.readouterr().err
    alt.pop(feld)
    assert gp._erbe_aus_altem_faden(compiled, {}, state, {"von": "bau"}) == {}
    assert "Plan-Stand nicht vergleichbar" in capsys.readouterr().err
