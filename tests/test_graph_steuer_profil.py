"""Abgenommene Beispiele 1–13: echte Graph-/Checkpoint-Pfade, Modelle als Grenze."""
# SYS-GRAPH-PFLEGE-01 (Ticket #1035): die as_node-/nur_teile-Tests sind durch --von/--bis-Tests ersetzt.
import ast
import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="importiert test_graph_prototype_w_graph2 und faehrt den echten Graph mit Checkpoint-DB und git im Wegwerf-Ordner; die Beispiele pruefen genau diese Prozessgrenze, eine Attrappe wuerde sie nicht belegen",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

import subprocess

from _pruef_ticket import pruef_ticket_attrappe
from test_graph_prototype_w_graph2 import (
    _e2_state, _e2_fake_run, _treue_bau_report, gp,
)
from _prozess import schreibe_bau_auftrag  # noqa: E402
import graph_starter as gs
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402
VORHABEN = _ort_wurzeln.REL_VORHABEN

# W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: ohne Sperrtafel/Lease/Worktree-Fixture. Ein
# produktiver Lauf braucht einen Ticket-Ordner (Zweig ticket/<nr>-probe).
# `_ECHTE_RUN` fängt `subprocess.run` BEVOR die `lauf`-Fixture es durch die
# `_e2_fake_run`-Attrappe ersetzt — die Ticket-Ordner brauchen echtes Git.
_ECHTE_RUN = subprocess.run
PLAN_DOC = f"{VORHABEN}/bauplaene/BAUPLAN_PROFIL_PROBE.md"
PLAN_TEXT = "# BAUPLAN Profil-Probe\n\nZeile zwei.\n"


def _ticket_ordner(basis, nr="4711"):
    """Wegwerf-Ticket-Ordner `<basis>/tickets/<nr>` mit Zweig `ticket/<nr>-probe`."""
    ordner = Path(basis) / "tickets" / nr
    ordner.mkdir(parents=True, exist_ok=True)
    for befehl in (["init", "-q", "-b", "ticket/%s-probe" % nr],
                   ["-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q",
                    "--allow-empty", "-m", "probe"]):
        _ECHTE_RUN(["git", "-C", str(ordner)] + befehl, check=True,
                   capture_output=True)
    return ordner


def _produktiv(state, tmp_path, monkeypatch):
    """Produktiver Ticket-Lauf: alle Schalter scharf, Plan-Dokument im
    Ticket-Ordner. Gibt den Pruefwert der Plan-Dokumente zurueck."""
    ticket = _ticket_ordner(tmp_path)
    (ticket / PLAN_DOC).parent.mkdir(parents=True, exist_ok=True)
    (ticket / PLAN_DOC).write_text(PLAN_TEXT, encoding="utf-8", newline="")
    import wurzeln
    monkeypatch.setattr(wurzeln, "porcelain_dirty_paths", lambda out: [])
    task = tmp_path / "auftrag.md"
    schreibe_bau_auftrag(task, "Fixture-Bau")
    pruef = tmp_path / "pruef.md"
    pruef.write_text("Pruefung", encoding="utf-8")
    fp, grund, _anzeige = gp._plan_pruefwert(str(ticket), [PLAN_DOC])
    assert fp, grund
    state.update({
        "prompt_file": str(pruef),
        "welle_id": "ticket-4711", "set_id": "ticket-4711", "produktiv": True,
        "workspace_root": str(ticket), "plan_docs": [PLAN_DOC],
        "konzept_doc": PLAN_DOC, "hauptplan_doc": PLAN_DOC,
        "vorfeld_tor_scharf": True, "plan_tor_scharf": True,
        "test_tor_scharf": True, "eskalation_aktiv": True,
        "e2_rueckkanal_scharf": True, "e1_bau_ausgabe_scharf": True,
        "e3_laufzeit_melder": True, "erwarteter_plan_fp": fp,
        "freigegebener_plan_fp": fp, "build_task_file": str(task),
    })
    return fp, ticket


def _starter_argv(tmp_path, **overrides):
    """Starter-Argumente ohne Kennung/Dateien/Substanz (die liefert der Ordner)."""
    bau = tmp_path / "baum"
    (bau / "tests").mkdir(parents=True, exist_ok=True)
    task = tmp_path / "auftrag.md"
    schreibe_bau_auftrag(task)
    prompt = tmp_path / "pruef.md"
    prompt.write_text("Pruefung", encoding="utf-8")
    argv = [
        "--plan-doc", f"{VORHABEN}/bau-system/2022-sys-schlank-01-e4-rest/BAUPLAN_SYS-GRAPH-PLANPHASE-01.md",
        # SYS-HELFER-FREIGABE-01 B.5 (E2): freigegebenes Bau-Modell (CLI opencode).
        "--build-cli", "opencode", "--build-model", "opencode-go/deepseek-v4.1-flash",
        "--build-task-file", str(task), "--prompt-file", str(prompt),
        "--build-out-dir", str(bau), "--test-path", str(bau / "tests"),
        "--konzept-doc", "keins", "--hauptplan-doc", str(prompt),
    ]
    for flag, wert in overrides.items():
        argv += ["--" + flag.replace("_", "-"), str(wert)]
    return argv


@pytest.mark.parametrize("art", ["absturz", "knotenfehler", "dynamisch", "vor", "nach", "teile"])
def test_audit_r2_nur_echte_halte_schuetzen_faden(art):
    werte = {"welle_id": "TEST-R2"}
    tasks = []
    next_knoten = "build_node"
    if art == "dynamisch":
        next_knoten = gp.ANTWORT_HALT_KNOTEN
        tasks = [SimpleNamespace(name=next_knoten, interrupts=("offen",), error=None)]
    elif art in ("vor", "knotenfehler"):
        werte["steuer_profil_halt_vor"] = [next_knoten]
        if art == "knotenfehler":
            tasks = [SimpleNamespace(name=next_knoten, interrupts=(), error="Absturz")]
    elif art == "nach":
        werte["statisch_halt_vor"] = [next_knoten]
    elif art == "teile":
        # SYS-GRAPH-PFLEGE-01: das Ende eines Teils ist kein Halt — ein neuer
        # Lauf raeumt den Faden ohne --halt-verwerfen.
        werte["teil"] = {"von": "gegencheck", "bis": "gegencheck",
                         "ende_vor": next_knoten}
    snapshot = SimpleNamespace(values=werte, next=(next_knoten,), tasks=tasks)
    compiled = SimpleNamespace(checkpointer=object(), get_state=lambda c: snapshot)
    block = gp._wartender_halt_grund(compiled, {"configurable": {"thread_id": "TEST-R2"}})
    assert bool(block) == (art not in ("absturz", "knotenfehler", "teile"))


def test_audit_r2_cli_nicht_angegeben_ist_nicht_aus(tmp_path, monkeypatch, capsys):
    from test_graph_plandoc_node import _main_argv
    gesehen = {}

    def lauf(state, state_out_path=None, **kwargs):
        gesehen.update(state=state, kwargs=kwargs)
        return {**state, "abbruch_grund": "Fixture-Ende vor Modell/Bau"}

    monkeypatch.setattr(gp, "run", lauf)
    basis = _main_argv(tmp_path, "--steuer-profil", "vor_bau")
    assert gp._build_arg_parser().parse_args(basis).vorfeld_tor is None
    assert gp.main(basis) == 1
    assert not gesehen
    assert "konzept_doc, hauptplan_doc" in capsys.readouterr().err
    assert gp.main(basis + ["--konzept-doc", "keins", "--hauptplan-doc", "plan.md"]) == 1
    assert gesehen["state"]["vorfeld_tor_scharf"] is True
    assert "vorfeld_alias" not in gesehen["kwargs"]
    assert "bau_go_alias" not in gesehen["kwargs"]
    assert gesehen["kwargs"]["steuer_profil"] == "vor_bau"


def test_audit_r2_starter_bau_go_allein_meldet_fehlende_papiere(
        tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(gs, "REPO_ROOT", _ticket_ordner(tmp_path))
    argv = _starter_argv(tmp_path, steuer_profil="vor_bau")
    for flag in ("--konzept-doc", "--hauptplan-doc"):
        pos = argv.index(flag)
        del argv[pos:pos + 2]
    assert gs.main(argv) == 2
    text = capsys.readouterr().err
    assert "--konzept-doc, --hauptplan-doc fehlt" in text
    print(text, end="")  # wörtliche Probe-Ausgabe mit pytest -s


@pytest.fixture
def lauf(tmp_path, monkeypatch):
    # Nur Modell-/Prozess- und Ablagegrenzen ersetzen, nicht die Steuerung.
    (tmp_path / "_runtime").mkdir(parents=True)
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(gp, "_current_head_sha", lambda cwd: "fixture-head")

    def _fake_run_mit_ecohtem_zweig(cmd, *a, **kw):
        # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: Sicherung (iv) fuehrt einen echten
        # `git rev-parse` aus — ihn durchlassen, alles andere Attrappe.
        teile_cmd = [str(c) for c in cmd]
        if teile_cmd[0] == "git" and "rev-parse" in teile_cmd:
            return _ECHTE_RUN(cmd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        return _e2_fake_run(cmd, *a, **kw)

    monkeypatch.setattr(gp.subprocess, "run", _fake_run_mit_ecohtem_zweig)
    papier = tmp_path / "plan.md"
    papier.write_text("# Beantwortete Fassung\n", encoding="utf-8")
    profile = json.loads(gp._STEUER_PROFIL_PFAD.read_text(encoding="utf-8"))
    pfad = tmp_path / "steuer.json"
    pfad.write_text(json.dumps(profile), encoding="utf-8")
    monkeypatch.setattr(gp, "_STEUER_PROFIL_PFAD", pfad)
    pruef_ticket_attrappe(monkeypatch, gp, nr=None)
    state = _e2_state(tmp_path)
    state.update({"vorfeld_tor_scharf": True,
                  "plan_docs": ["plan.md"], "konzept_doc": "plan.md",
                  "hauptplan_doc": "plan.md", "steuer_profil_name": "test"})
    return state, profile, pfad


def _profil(profile, pfad, name, vor=(), nach=()):
    profile[name] = {"bezeichnung": name, "halte_vor": list(vor),
                     "halte_nach": list(nach)}
    pfad.write_text(json.dumps(profile), encoding="utf-8")


def test_beispiel_01_11_ganz_durch_ohne_offene_punkte(lauf, capsys):
    state, _, _ = lauf
    out = gp.run(state, steuer_profil="test")
    assert not out.get("__interrupt__") and not out.get("statisch_halt_vor")
    assert out["build_returncode"] == 0 and out["pruefen_verdict"] == "GO"
    text = capsys.readouterr().err
    assert "aktives Profil: test" in text and "vor: keine; nach: keine" in text
    assert "keine offenen Punkte" in text and "kein Antwort-Halt" in text


@pytest.mark.parametrize("art,knoten,naechster", [
    ("vor", "build_node", "build_node"),
    ("nach", "kontra_node", "treue_node"),
])
def test_beispiel_02_halt_und_fortsetzen(lauf, art, knoten, naechster):
    state, profile, pfad = lauf
    _profil(profile, pfad, "regie", **{art: [knoten]})
    erster = gp.run(state, steuer_profil="regie")
    assert erster["statisch_halt_vor"] == [naechster]
    assert Path(state["checkpoint_db"]).is_file()
    assert gp.faden_steuere_stand(state["checkpoint_db"], state["welle_id"])["next"] == [naechster]
    zweiter = gp.run(state, fortsetzen="go", steuer_profil="test")
    assert zweiter["build_returncode"] == 0
    assert not zweiter.get("statisch_halt_vor")


def _offene_punkte(monkeypatch, spur):
    def runner(cmd, *args, **kwargs):
        if str(gp.KONTRA_SCRIPT) in cmd:
            spur.append("treue" if "treue" in cmd else "kontra")
            if "treue" in cmd:
                report = _treue_bau_report(2)
                report["pruefer"][0]["raw_output"] = "| Aussage | Zitat | Lücke |"
                return SimpleNamespace(returncode=0, stdout=json.dumps(report), stderr="")
            return SimpleNamespace(returncode=0, stdout=json.dumps({
                "auswertbar": 2, "gegencheck": {"findings": [
                    {"run_status": "ok", "raw_output":
                     "## KONTRA-BEFUND\nBauteil A -> streichen - Beleg: fixture.py:1"}]}}), stderr="")
        if str(gp.GEGENCHECK_SCRIPT) in cmd and "plan" in cmd:
            spur.append("plan-gc")
        return _e2_fake_run(cmd, *args, **kwargs)
    monkeypatch.setattr(gp.subprocess, "run", runner)


@pytest.mark.parametrize("wechsel", [False, True])
def test_beispiel_03_13_antwort_halt_selber_faden_neues_profil(
        lauf, monkeypatch, capsys, wechsel):
    state, _, _ = lauf
    spur = []
    _offene_punkte(monkeypatch, spur)
    erster = gp.run(state, steuer_profil="vor_bau")
    assert erster["__interrupt__"] and spur == ["kontra", "treue"]
    frage = erster["__interrupt__"][0].value
    assert frage["kontra_angriffe"] and frage["treue_luecken"]
    # Das Set hat die Papierantwort verfasst; kein Neustart der Prüfungen.
    Path(gp.REPO_ROOT, "plan.md").write_text("# Beantwortet\n", encoding="utf-8")
    zweiter = gp.run(state, fortsetzen="go", steuer_profil="test" if wechsel else None)
    assert spur == ["kontra", "treue", "plan-gc"]
    if wechsel:
        assert zweiter["build_returncode"] == 0
        assert "Profil-Wechsel: vor_bau -> test" in capsys.readouterr().err
    else:
        assert zweiter["statisch_halt_vor"] == ["build_node"]


def test_teil_fehlende_mitgabe_fail_closed_vor_faden(lauf, monkeypatch, capsys):
    state, _, _ = lauf
    state["build_task_file"] = None
    monkeypatch.setattr(gp, "build_graph", lambda *a: pytest.fail("Faden angefasst"))
    out = gp.run(state, von="bau", bis="bau")
    assert "Station bau braucht --build-task-file" in out["teil_block_grund"]
    assert "[TEIL] ⛔" in capsys.readouterr().err


def test_teil_einstieg_treue_ende_vor_bau(lauf, capsys):
    state, _, _ = lauf
    out = gp.run(state, von="treue", bis="gegencheck")
    assert out["teil_ende_vor"] == "build_node"
    assert not out.get("statisch_halt_vor")
    assert out.get("kontra_returncode") is None and out["treue_geprueft_von"] == "2 von 2"
    assert out["plan_gc_report"] and out.get("build_returncode") is None
    text = capsys.readouterr().err
    assert ("[TEIL] von treue bis gegencheck — läuft: treue, gegencheck — "
            "ausgelassen: plan (nur Bauplatz-Prüfung lief), kontra, bau, test, "
            "pruefung, landung") in text


def test_teil_bis_plan_ohne_auftrag_bricht_vor_faden_ab(lauf, monkeypatch):
    state, _, _ = lauf
    monkeypatch.setattr(gp, "build_graph", lambda *a: pytest.fail("Faden angefasst"))
    out = gp.run(state, bis="plan")
    assert "--bis plan ohne --plan-auftrag" in out["teil_block_grund"]


@pytest.mark.parametrize("fehler", ["treue", "vermerk", "plan-ausfall", "ein-pruefer", "nogo"])
def test_beispiel_05_freigabe_vier_bedingungen(lauf, monkeypatch, fehler):
    state, _, _ = lauf
    state.update({"welle_id": "W-PROFIL", "produktiv": True,
                  "treue_geprueft_von": "2 von 2"})
    if fehler == "treue":
        state["treue_geprueft_von"] = "1 von 2"
    if fehler == "vermerk":
        state["treue_ausfall_vermerk"] = "2026-10-24 · ticket-9001 · W-PROFIL · A · Werkzeug aus"
    def runner(cmd, *a, **kw):
        result = _e2_fake_run(cmd, *a, **kw)
        report = json.loads(result.stdout)
        if fehler == "plan-ausfall":
            report["findings"][1]["returncode"] = 1
        if fehler == "ein-pruefer":
            report["findings"] = report["findings"][:1]
        if fehler == "nogo":
            report["findings"][0].update(verdict="NO-GO", blockers=["Aussage X falsch, weil Y"])
        return SimpleNamespace(returncode=0, stdout=json.dumps(report), stderr="")
    monkeypatch.setattr(gp.subprocess, "run", runner)
    out = gp.gegencheck_node(state)
    assert gp.route_nach_gegencheck({**state, **out}) == gp.END
    assert out.get("freigegebener_plan_fp") is None


@pytest.mark.parametrize("antwort", ["richtig", "nackt", "falsch", "veraltet"])
def test_beispiel_06_08_go_fp_update_state_bau(lauf, tmp_path, monkeypatch, antwort):
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: Halt vor build_node (frueher claim_node);
    # die Plan-Bindung traegt die Platte (v), keine Sperrtafel.
    halt = "build_node"
    state, profile, pfad = lauf
    _profil(profile, pfad, "produktiv_halt", vor=[halt])
    fp, ticket = _produktiv(state, tmp_path, monkeypatch)
    erster = gp.run(state, steuer_profil="produktiv_halt")
    assert erster["statisch_halt_vor"] == [halt]
    # #3187 W5: der Plan bleibt unveraendert; gebunden ist der Wert vor der Pruefung.
    assert gp._plan_pruefwert(str(ticket), [PLAN_DOC])[0] == fp
    assert erster["freigegebener_plan_fp"] == fp
    if antwort == "veraltet":
        Path(ticket, PLAN_DOC).write_text("# Andere Fassung\n", encoding="utf-8")
    wert = "go:" + fp
    if antwort == "nackt":
        wert = "go"
    if antwort == "falsch":
        wert = "go:" + "f" * 64
    if antwort == "veraltet":
        # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: die Platte faellt jetzt vor jedem
        # Unterprozess auf (Sicherung v) — am bindenden `go:<fp>` haengt der
        # Bau hart, kein stiller Grant-Bericht.
        with pytest.raises(RuntimeError) as exc:
            gp.run(state, fortsetzen=wert, steuer_profil="test")
        assert "Plan seit der Prüfung geändert" in str(exc.value), exc.value
        return
    zweiter = gp.run(state, fortsetzen=wert, steuer_profil="test")
    if antwort == "richtig":
        assert zweiter["menschlich_bestaetigter_plan_fp"] == fp
        assert zweiter["build_returncode"] == 0
        assert gp.faden_steuere_stand(state["checkpoint_db"], state["welle_id"])["werte"]["menschlich_bestaetigter_plan_fp"] == fp
    else:
        assert zweiter.get("bau_go_block_grund")
        assert zweiter.get("build_returncode") is None


def test_beispiel_07_status_next_aus_faden(lauf, tmp_path, monkeypatch, capsys):
    state, profile, pfad = lauf
    gp.run(state, steuer_profil="vor_bau")
    # Das Stellrad ist nach dem Halt geändert: status nennt den aktuellen
    # Datei-Stand, next bleibt trotzdem die Wahrheit des gespeicherten Fadens.
    _profil(profile, pfad, "vor_bau")
    monkeypatch.setattr(gs, "_LAUF_DIR", str(tmp_path / "laeufe"))
    monkeypatch.setattr(gs._pk(), "_marker_target_status", lambda *a, **k: "dead")
    gs._schreibe_json_atomar(gs._lauf_dateiname(state["welle_id"], "fixture", "json"), {
        "welle_id": state["welle_id"], "set_id": "ticket-9001", "run_id": "fixture",
        "pid": 123, "started_at": "2000-01-01T00:00:00+00:00", "log": None,
        "checkpoint_db": state["checkpoint_db"],
        "ende": {"exit_code": 2, "finished_at": "2100-01-01T00:00:00+00:00"}})
    assert gs.main(["status", "--welle-id", state["welle_id"], "--set-id", "ticket-9001",
                    "--run-id", "fixture"]) == 2
    text = capsys.readouterr().out
    assert "aus dem Faden: build_node" in text and "Aktives Profil: vor_bau" in text
    assert "Haltepunkte vor: []; nach: []" in text


@pytest.mark.parametrize("fehler", ["profil", "knoten", "pflicht"])
def test_beispiel_09_unbekannt_oder_leer_bricht_laut(lauf, monkeypatch, fehler):
    state, profile, pfad = lauf
    name = "unbekannt"
    if fehler != "profil":
        name = "kaputt"
        _profil(profile, pfad, name, vor=["erfunden_node"])
        if fehler == "pflicht":
            profile[name]["bezeichnung"] = ""
            pfad.write_text(json.dumps(profile), encoding="utf-8")
    monkeypatch.setattr(gp, "build_graph", lambda *a: pytest.fail("Knoten lief"))
    with pytest.raises(ValueError, match="unbekannt|bezeichnung"):
        gp.run(state, steuer_profil=name)


def test_beispiel_10_ein_interrupt_statische_halte_nur_profil():
    tree = ast.parse(Path(gp.__file__).read_text(encoding="utf-8"))
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Name) and n.func.id == "interrupt"]
    assert len(calls) == 1
    halt = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                and n.name == "antwort_halt_node")
    assert calls[0] in list(ast.walk(halt))
    # Kein compile-zeitlicher fester Halt; invoke erhält nur Profil-Listen.
    for call in (n for n in ast.walk(tree) if isinstance(n, ast.Call)
                 and isinstance(n.func, ast.Attribute) and n.func.attr == "compile"):
        assert not {"interrupt_before", "interrupt_after"}.intersection(k.arg for k in call.keywords)


def test_beispiel_12_alias_aus_ist_kurzform_von_bau(lauf, monkeypatch, capsys):
    state, _, _ = lauf
    out = gp.run(state, vorfeld_alias="aus", steuer_profil="test")
    text = capsys.readouterr().err
    assert "--vorfeld-tor aus = Kurzform für --von bau" in text
    assert "[TEIL] von bau bis landung" in text
    assert out["build_returncode"] == 0 and out.get("kontra_returncode") is None
    monkeypatch.setattr(gp, "build_graph", lambda *a: pytest.fail("Graph gestartet"))
    out = gp.run(state, vorfeld_alias="aus", von="bau")
    assert "nicht zusammen mit --von/--bis" in out["teil_block_grund"]


def test_profil_unbekannt_beim_fortsetzen_laesst_faden_unveraendert(lauf):
    state, _, _ = lauf
    gp.run(state, steuer_profil="vor_bau")
    vorher = copy.deepcopy(gp.faden_steuere_stand(state["checkpoint_db"], state["welle_id"]))
    with pytest.raises(ValueError, match="unbekanntes Profil"):
        gp.run(state, fortsetzen="go", steuer_profil="nicht_da")
    assert vorher == gp.faden_steuere_stand(state["checkpoint_db"], state["welle_id"])


def test_starter_profil_probe_test_welle_ohne_modell(lauf, tmp_path, monkeypatch, capsys):
    """E6 Konsumenten-Probe: Starter -> echter Graph-Parser -> Halt -> Fortsetzen."""
    import contextlib
    import io
    import wurzeln
    import gate_vorflug  # noqa: F401  Import initialisiert Konsolen-Encoding und den Vorflug-Modulzustand.

    state, _, _ = lauf
    monkeypatch.setattr(wurzeln, "porcelain_dirty_paths", lambda out: [])
    # W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: Ticket-Ordner fuer den Start; die Kennung
    # wird auf eine TEST-Welle gelegt (gezielter Eingriff), weil die Probe den
    # Weg Starter -> Parser -> Halt -> Fortsetzen ohne Modell prueft, nicht die
    # Ticket-Kennung (die steht in tests/test_graph_schlank_grenze.py).
    ticket = _ticket_ordner(tmp_path)
    monkeypatch.setattr(gs, "REPO_ROOT", ticket)
    # #1807: der Starter-Vorflug verlangt das Plan-Doc (repo-relativ) in der Wurzel.
    plan = (Path(ticket) / "docs" / "vorhaben" / "bau-system" / "2022-sys-schlank-01-e4-rest"
            / "BAUPLAN_SYS-GRAPH-PLANPHASE-01.md")
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text("# Plan\n", encoding="utf-8")
    monkeypatch.setattr(gs, "_ticket_identitaet",
                        lambda: ("4711", "TEST-STEUER-PROBE"))
    monkeypatch.setattr(gs, "_LAUF_DIR", str(tmp_path / "starter_laeufe"))
    graph_exits = []
    graph_args = []
    def starten(argv, python, log_pfad):
        assert python == __import__("sys").executable
        graph_args.append(argv)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            graph_exits.append(gp.main(argv[1:]))
        Path(log_pfad).parent.mkdir(parents=True, exist_ok=True)
        Path(log_pfad).write_text(out.getvalue(), encoding="utf-8")
        return gs.LaufStart(123, None)
    monkeypatch.setattr(gs, "_starte_lauf", starten)
    zustand = tmp_path / "starter_state.json"
    basis = _starter_argv(tmp_path, vorfeld_tor="aus",
                          checkpoint_db=state["checkpoint_db"],
                          state_out=str(zustand))
    assert gs.main(basis + ["--steuer-profil", "vor_bau"]) == 0
    assert graph_exits == [2]
    assert json.loads(zustand.read_text(encoding="utf-8"))["statisch_halt_vor"] == ["build_node"]
    assert gs.main(basis + ["--steuer-profil", "test", "--fortsetzen", "go"]) == 0
    assert graph_exits == [2, 0]
    final = json.loads(zustand.read_text(encoding="utf-8"))
    assert final["steuer_profil_name"] == "test" and final["build_returncode"] == 0
    assert not final.get("statisch_halt_vor")
    assert all("--steuer-profil" in a for a in graph_args)
    assert "Lauf-ID:" in capsys.readouterr().out


def test_fortsetzen_ohne_standard_profil_laesst_anderen_namen_stehen(lauf):
    state, profile, pfad = lauf
    gp.run(state, steuer_profil="vor_bau")
    del profile["standard"]  # kein Rückfall auf ein anderes Profil beim Fortsetzen
    pfad.write_text(json.dumps(profile), encoding="utf-8")
    out = gp.run(state, fortsetzen="go")
    assert out["steuer_profil_name"] == "vor_bau" and out["build_returncode"] == 0


def test_fortsetzen_mit_von_bricht_vor_faden_ab(lauf):
    state, profile, pfad = lauf
    _profil(profile, pfad, "bauhalt", vor=["build_node"])
    gp.run(state, steuer_profil="bauhalt")
    vorher = copy.deepcopy(gp.faden_steuere_stand(state["checkpoint_db"], state["welle_id"]))
    out = gp.run(state, fortsetzen="go", von="kontra")
    assert "beim Fortsetzen nicht möglich" in out["teil_block_grund"]
    assert gp.faden_steuere_stand(state["checkpoint_db"], state["welle_id"]) == vorher


def test_teil_ende_ist_kein_halt(lauf, capsys):
    state, _, _ = lauf
    out = gp.run(state, von="kontra", bis="kontra")
    assert out["teil_ende_vor"] == "treue_node" and out["kontra_returncode"] == 0
    assert not out.get("statisch_halt_vor")
    weiter = gp.run(state, fortsetzen="go")
    assert "Teil-Ende ist kein Halt, neuer Lauf mit --von" in weiter["bau_go_block_grund"]
    # Ein neuer Lauf startet ohne --halt-verwerfen.
    neu = gp.run(state, von="gegencheck", bis="gegencheck")
    assert not neu.get("bau_go_block_grund")
    assert neu["teil_ende_vor"] == "build_node" and neu["plan_gc_report"]


def test_status_fehlender_faden_legt_keine_datenbank_an(lauf, tmp_path):
    ziel = tmp_path / "nicht_da" / "cp.sqlite"
    assert gp.faden_steuere_stand(str(ziel), "TEST-fehlt") == {
        "fehler": None, "vorhanden": False, "next": [], "werte": None}
    assert not ziel.parent.exists()


@pytest.mark.parametrize("name", ["", "  ", False])
def test_leerer_profilname_ist_kein_stiller_standard(lauf, name):
    with pytest.raises(ValueError, match="Profilname"):
        gp.lade_steuer_profil(name)


@pytest.mark.parametrize("antwort", ["richtig", "veraltet"])
def test_teil_von_bau_bindet_plan_beim_start(lauf, tmp_path, monkeypatch, antwort):
    # Beispiel 13 (Mechanik): Halt vor dem Bau nennt den beim Start gebundenen
    # Plan-Pruefwert; `go:<fp>` baut und behaelt das Ende des Teils.
    state, _, _ = lauf
    fp, ticket = _produktiv(state, tmp_path, monkeypatch)
    erster = gp.run(state, von="bau", bis="bau", steuer_profil="vor_bau")
    assert erster["statisch_halt_vor"] == ["build_node"]
    assert erster["erwarteter_plan_fp"] == fp == erster["freigegebener_plan_fp"]
    assert erster.get("kontra_returncode") is None and not erster.get("plan_gc_report")
    if antwort == "veraltet":
        Path(ticket, PLAN_DOC).write_text("# Andere Fassung\n", encoding="utf-8")
        with pytest.raises(RuntimeError, match="Plan seit der Prüfung geändert"):
            gp.run(state, fortsetzen="go:" + fp)
        return
    # Ticket #1861: der Fake-Bau schreibt eine eigene Datei; das vorab
    # angelegte Plan-Dokument ist keine Bau-Datei und bleibt aus dem Commit.
    bisher = gp.subprocess.run
    for name, wert in (("GIT_AUTHOR_NAME", "t"), ("GIT_AUTHOR_EMAIL", "t@t"),
                       ("GIT_COMMITTER_NAME", "t"), ("GIT_COMMITTER_EMAIL", "t@t")):
        monkeypatch.setenv(name, wert)

    def _fake_bau_schreibt(cmd, *a, **kw):
        # Commit-Schritt arbeitet am echten Wegwerf-Repo, der Bau ist Attrappe.
        if str(cmd[0]) == "git":
            return _ECHTE_RUN(cmd, *a, **kw)
        Path(ticket, "bau_ergebnis.py").write_text("x = 1", encoding="utf-8")
        return bisher(cmd, *a, **kw)

    monkeypatch.setattr(gp.subprocess, "run", _fake_bau_schreibt)
    zweiter = gp.run(state, fortsetzen="go:" + fp)
    assert zweiter["build_returncode"] == 0
    assert zweiter["teil_ende_vor"] == "test_node"
    assert zweiter.get("test_returncode") is None


def test_freigabe_ohne_kontra_feld_bindet(lauf, monkeypatch):
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda wurzel: ("77", ""))
    # SYS-GRAPH-PFLEGE-01 E2: Freigabe (a) „Kontra im Faden" ist gefallen.
    state, _, _ = lauf
    state.update({"welle_id": "W-PROFIL", "produktiv": True,
                  "treue_geprueft_von": "2 von 2"})
    out = gp.gegencheck_node(state)
    assert not out.get("freigabe_block_grund")
    assert out["freigegebener_plan_fp"]
    assert gp.route_nach_gegencheck({**state, **out}) == "build_node"


@pytest.mark.parametrize("teil,gebunden", [
    (None, False),
    ({"von": "gegencheck", "bis": "landung",
      "laeuft": ["gegencheck", "bau", "test", "pruefung", "landung"]}, True),
])
def test_treue_freigabe_nur_wenn_treue_im_teil(lauf, monkeypatch, teil, gebunden):
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda wurzel: ("77", ""))
    state, _, _ = lauf
    state.update({"welle_id": "W-PROFIL", "produktiv": True,
                  "treue_geprueft_von": None, "teil": teil})
    out = gp.gegencheck_node(state)
    assert bool(out.get("freigegebener_plan_fp")) is gebunden
    if not gebunden:
        assert "Treue nicht 2 von 2" in out["freigabe_block_grund"]


@pytest.mark.parametrize("knoten", ["treue_node", "gegencheck_node"])
def test_profil_halt_an_treue_und_gegencheck_erlaubt(lauf, knoten):
    state, profile, pfad = lauf
    _profil(profile, pfad, "halt", vor=[knoten])
    out = gp.run(state, steuer_profil="halt")
    assert out["statisch_halt_vor"] == [knoten]
    weiter = gp.run(state, fortsetzen="go", steuer_profil="test")
    assert weiter["build_returncode"] == 0


# W-GRAPH-ABSCHLUSS-KNOTEN-1: entfallene Graph-Tests sind per Commit-Zeile Test-entfernt abgemeldet.


def test_main_teil_ende_exit_0_und_pflicht_nach_tafel(tmp_path, monkeypatch, capsys):
    gesehen = {}

    def lauf(state, state_out_path=None, **kwargs):
        gesehen.update(state=state, kwargs=kwargs)
        return {**state, "teil": {"von": "pruefung", "bis": "pruefung"},
                "teil_ende_vor": "abschluss_node"}

    monkeypatch.setattr(gp, "run", lauf)
    # Im Teil `pruefung` sind Bau-Schalter und Papiere nicht Pflicht.
    argv = ["--welle-id", "TEST-teil", "--set-id", "s", "--native", "claude",
            "--prompt-file", "p.md", "--von", "pruefung", "--bis", "pruefung"]
    assert gp.main(argv) == 0
    assert gesehen["kwargs"] == {"von": "pruefung", "bis": "pruefung"}
    assert "Teil fertig — von pruefung bis pruefung" in capsys.readouterr().out


@pytest.mark.parametrize("von,bis,ende,rot,text", [
    ("bau", "bau", "test_node", {"build_returncode": 1}, "Bau oder Audit"),
    ("test", "test", "pruefen_node",
     {"test_returncode": 1, "test_tor_scharf": True}, "Test im Teil nicht grün"),
])
def test_main_teil_ende_rot_ist_exit_1(monkeypatch, capsys, von, bis, ende, rot, text):
    # Audit R1 (A): am Teil-Ende zuerst die Stationen im Teil werten.
    laeuft = {"bau": ["bau"], "test": ["test"]}[von]

    def lauf(state, state_out_path=None, **kwargs):
        return {**state, "teil": {"von": von, "bis": bis, "laeuft": laeuft},
                "teil_ende_vor": ende, **rot}

    monkeypatch.setattr(gp, "run", lauf)
    argv = ["--welle-id", "TEST-teil", "--set-id", "s", "--build-cli", "opencode",
            "--build-model", "m", "--build-task-file", "t.md", "--build-out-dir", "o",
            "--test-path", "tests", "--eskalation", "off", "--test-tor", "scharf",
            "--von", von, "--bis", bis]
    assert gp.main(argv) == 1
    out = capsys.readouterr().out
    assert text in out and "Teil fertig" not in out


# ---------------------------------------------------------------------------
# Ticket #1266 (Audit-Runde 1): Kern-Budget-Go beim Fortsetzen.
# ---------------------------------------------------------------------------

_GO_1266 = "2026-11-05 Hans: Ja, Kern darf wachsen"


def test_1266_fortsetzen_uebernimmt_kern_budget_go(lauf):
    state, profile, pfad = lauf
    _profil(profile, pfad, "regie", vor=["build_node"])
    erster = gp.run(dict(state, kern_budget_go=None), steuer_profil="regie")
    assert erster["statisch_halt_vor"] == ["build_node"]
    zweiter = gp.run(dict(state, kern_budget_go=_GO_1266), fortsetzen="go",
                     steuer_profil="test")
    assert zweiter["build_returncode"] == 0
    assert zweiter["kern_budget_go"] == _GO_1266


def test_1266_fortsetzen_ohne_go_laesst_gespeicherten_wert(lauf):
    state, profile, pfad = lauf
    _profil(profile, pfad, "regie", vor=["build_node"])
    gp.run(dict(state, kern_budget_go=_GO_1266), steuer_profil="regie")
    zweiter = gp.run(dict(state, kern_budget_go=None), fortsetzen="go",
                     steuer_profil="test")
    assert zweiter["kern_budget_go"] == _GO_1266


def test_1266_fortsetzen_nach_lauf_ende_ist_abgewiesen(lauf):
    """Ein Commit-Block endet auf END wie jeder fertige Lauf: der Faden wartet
    nicht, `--fortsetzen` erreicht den commit_node NICHT erneut (laut
    abgewiesen) — nach einem Kern-Budget-Halt braucht es einen neuen Lauf."""
    state, _, _ = lauf
    gp.run(state, steuer_profil="test")
    zweiter = gp.run(dict(state, kern_budget_go=_GO_1266), fortsetzen="go")
    assert "wartet nicht" in zweiter["bau_go_block_grund"]


def test_e9_fortsetzen_paar_derselben_familie_endet_vor_dem_fortsetzen(
        lauf, monkeypatch):
    """SYS-GRAPH-PFLEGE-01 E9 Runde 2: Slot 0 aus dem Aufruf, Slot 1 aus dem
    Faden, beide Familie openai -> benanntes Ende, kein Prozessaufruf."""
    state, profile, pfad = lauf
    _profil(profile, pfad, "regie", vor=["gegencheck_node"])
    gp.run(dict(state, pruefer_override=[(1, "pi", "openai/gpt-6.1-terra")]),
           steuer_profil="regie")

    def verboten(*a, **kw):
        pytest.fail("Prozessaufruf trotz Paar derselben Familie")
    monkeypatch.setattr(gp.subprocess, "run", verboten)
    zweiter = gp.run(
        dict(state, pruefer_override=[(0, "pi", "openai/gpt-6.1-sol")]),
        fortsetzen="go", steuer_profil="test")
    grund = zweiter["bau_go_block_grund"]
    assert "openai" in grund and "gpt-6.1-sol" in grund and "gpt-6.1-terra" in grund
    assert "Faden" in grund
