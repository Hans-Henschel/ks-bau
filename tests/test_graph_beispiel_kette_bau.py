"""Zusatztests E12: Start, Routen, Blockauswahl und gezielter Commit.

Alle Prozessaufrufe sind Attrappen; Dateien ausschliesslich unter tmp_path.
Die Beispiel-Tests bleiben unveraendert und liefern nur die gemeinsame Lage.
"""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import gate_vorflug
import graph_teile
import graph_prototype_w_graph2 as gp
import graph_starter as starter
import test_graph_beispiel_kette as beispiele
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN


@pytest.fixture
def lage(tmp_path, monkeypatch):
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(starter, "REPO_ROOT", str(tmp_path))
    beispiele._plan(tmp_path)
    return tmp_path


@pytest.mark.parametrize("feld", [{}, {"beispiel_lauf": False}])
def test_alte_routen_bleiben_bau(feld):
    assert gp.route_nach_plan({**feld, "vorfeld_tor_scharf": False}) == "build_node"
    assert gp.route_nach_gegencheck(feld) == "build_node"


def test_bis_gegencheck_ohne_beispiel_station():
    teil = graph_teile.teil_pruefen("gegencheck", "gegencheck")
    state = {"teil": teil, "beispiel_lauf": True}
    assert gp.route_nach_plan(state) == "gegencheck_node"
    assert gp.route_nach_gegencheck(state) == "build_node"


def test_von_bau_betritt_beispiel_station():
    teil = graph_teile.teil_pruefen("bau", "bau")
    assert gp.route_nach_plan({"teil": teil, "beispiel_lauf": True}) == "beispiel_node"


@pytest.mark.parametrize("fall", [
    "datei-fehlt", "tests-fehlen", "cli-fehlt", "modell-fehlt", "plan-fehlt",
    "gleiches-modell", "test-ohne-auftrag", "cli-ohne-auftrag", "modell-ohne-auftrag",
    "fremd", "test-ausserhalb", "test-absolut", "test-falscher-name",
])
def test_start_fehler_enden_vor_jedem_lauf(lage, monkeypatch, capsys, fall):
    auftrag = beispiele._auftrag(lage)
    werte = {"--beispiel-auftrag": str(auftrag), "--beispiel-test": beispiele.TEST_REL,
             "--beispiel-cli": "claude", "--beispiel-model": "schreiber",
             "--build-model": "bauer", "--plan-docs": beispiele.PLAN_REL}
    if fall == "datei-fehlt":
        werte["--beispiel-auftrag"] = str(lage / "fehlt.md")
    elif fall in ("tests-fehlen", "cli-fehlt", "modell-fehlt", "plan-fehlt"):
        del werte[{"tests-fehlen": "--beispiel-test", "cli-fehlt": "--beispiel-cli",
                   "modell-fehlt": "--beispiel-model", "plan-fehlt": "--plan-docs"}[fall]]
    elif fall == "gleiches-modell":
        werte["--beispiel-model"] = "BAUER"
    elif fall.endswith("ohne-auftrag"):
        flag = {"test-ohne-auftrag": "--beispiel-test", "cli-ohne-auftrag": "--beispiel-cli",
                "modell-ohne-auftrag": "--beispiel-model"}[fall]
        werte = {flag: werte[flag]}
    elif fall == "fremd":
        werte["--workspace-root"] = str(lage)
    elif fall == "test-ausserhalb":
        werte["--beispiel-test"] = "tests/../test_falsch.py"
    elif fall == "test-absolut":
        werte["--beispiel-test"] = str(lage / beispiele.TEST_REL)
    elif fall == "test-falscher-name":
        werte["--beispiel-test"] = "tests/conftest.py"
    monkeypatch.setattr(gp, "run", lambda *a, **kw: pytest.fail("Lauf darf nicht starten"))
    argv = ["--welle-id", "TEST-start", "--set-id", "ticket-9010", "--von", "bau"]
    argv += [v for paar in werte.items() for v in paar]
    assert gp.main(argv) == 1
    ausgabe = capsys.readouterr()
    assert "⛔" in ausgabe.out and "Lauf nicht gestartet" in ausgabe.out


def test_starter_reicht_alle_angaben_auch_zum_fortsetzen_durch(lage):
    flags = ["--beispiel-auftrag", str(beispiele._auftrag(lage)),
             "--beispiel-test", beispiele.TEST_REL, "--beispiel-test", "tests/test_zwei.py",
             "--beispiel-cli", "claude", "--beispiel-model", "schreiber"]
    args = starter.build_parser().parse_args(flags)
    args.welle_id = "ticket-9010"
    args.set_id = "ticket-9010"
    for argv in (starter._graph_kommando(args), starter._fortsetz_angaben(args)):
        for flag in flags[::2]:
            assert flag in argv
        for flag in set(flags[::2]):
            erwartet = [v for f, v in zip(flags[::2], flags[1::2]) if f == flag]
            assert [argv[i + 1] for i, v in enumerate(argv) if v == flag] == erwartet


def test_starter_verweigert_plan_nennung(lage):
    auftrag = beispiele._auftrag(lage)
    auftrag.write_text("Lies " + beispiele.PLAN_REL, encoding="utf-8")
    args = starter.build_parser().parse_args([
        "--beispiel-auftrag", str(auftrag), "--plan-doc", beispiele.PLAN_REL])
    grund = starter._vorflug_beispiel_auftrag_plan(args, None)
    assert "--beispiel-auftrag" in grund and "Plan-Papier" in grund


@pytest.mark.parametrize("zahl", [0, 2])
def test_block_auswahl_muss_eindeutig_sein(lage, monkeypatch, zahl):
    st = beispiele._state(lage)
    plan = lage / beispiele.PLAN_REL
    text = plan.read_text(encoding="utf-8")
    plan.write_text(text * zahl, encoding="utf-8")
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **k: pytest.fail("kein Prozess"))
    erg = gp.beispiel_node(st)
    assert "gefunden %d" % zahl in erg["beispiel_block_grund"]


def _abgenommen(lage, inhalt=beispiele.GUTER_TEST):
    test = lage / beispiele.TEST_REL
    test.parent.mkdir(parents=True, exist_ok=True)
    test.write_text(inhalt, encoding="utf-8")
    zeile, ziffer = beispiele._erwartet(lage)
    plan = lage / beispiele.PLAN_REL
    plan.write_text(plan.read_text(encoding="utf-8") + zeile
                    + '\n**Abnahme:** Hans 2026-11-16 · „passt" · Prüfziffer ' + ziffer + '\n', encoding="utf-8")
    block = gate_vorflug.beispiel_bloecke(plan.read_text(encoding="utf-8"), str(lage))[0]
    assert gate_vorflug.beispiel_block_klassifizieren(block) == "gueltig"
    return test.read_bytes()


@pytest.mark.parametrize("explizit", [False, True])
@pytest.mark.parametrize("report,ziel", [
    (beispiele.BEIDE_AUS, gp.END), (beispiele.GO_GO, "build_node"),
    (beispiele.NOGO_BLOCKER, gp.ANTWORT_HALT_KNOTEN),
    (beispiele.EIN_AUSFALL, gp.END),
])
def test_gueltiger_block_prueft_ohne_schreiber(lage, monkeypatch, capsys, explizit, report, ziel):
    st = beispiele._state(lage)
    vorher = _abgenommen(lage)
    if not explizit:
        st.update(beispiel_auftrag=None, beispiel_tests=[], beispiel_cli=None, beispiel_model=None)
    assert gp._beispiel_lauf_erkennen(lage, st["plan_docs"], None)
    stub = beispiele.Stubs(lage, reports=[report])
    monkeypatch.setattr(gp.subprocess, "run", stub)
    erg = gp.beispiel_node(st)
    assert gp.route_nach_beispiel(erg) == ziel
    assert "schreiber" not in stub.arten and "git" not in stub.arten
    assert (lage / beispiele.TEST_REL).read_bytes() == vorher
    assert stub.arten[0] == "pytest"
    assert beispiele.GUTER_TEST in stub.pruef_texte[0]
    if ziel == gp.END:
        assert "Machbarkeits-Prüfung nicht gelaufen" in erg["beispiel_block_grund"]
        assert stub.arten.count("pruefer") == 2
    elif ziel == "build_node":
        assert erg["beispiel_geprueft_von"] == 2
        assert "Machbarkeit bestätigt (abgenommener Block)" in capsys.readouterr().err
    else:
        frage = gp._beispiel_halt_frage({**st, **erg})
        assert frage["anlass"] == gp.BEISPIEL_HALT_ANLASS
        assert any(beispiele.LANGER_WORTLAUT in z for z in frage["nogo_wortlaut"])


def test_gueltiger_block_formbefund_endet_vor_pruefern(lage, monkeypatch):
    st = beispiele._state(lage)
    vorher = _abgenommen(lage, beispiele.TEST_OHNE_MARKE)
    stub = beispiele.Stubs(lage)
    monkeypatch.setattr(gp.subprocess, "run", stub)
    erg = gp.beispiel_node(st)
    assert erg["beispiel_block_grund"]
    assert gp.route_nach_beispiel(erg) == gp.END
    assert stub.calls == []
    assert (lage / beispiele.TEST_REL).read_bytes() == vorher


def test_textblock_ohne_testzeile_bleibt_ohne_kette(lage, monkeypatch):
    plan = lage / beispiele.PLAN_REL
    text = plan.read_text(encoding="utf-8")
    block = gate_vorflug.beispiel_bloecke(text, str(lage))[0]
    plan.write_text(text + '\n**Abnahme:** Hans 2026-11-16 · „passt" · Prüfziffer '
                    + block["abnahme_ziffer"] + '\n', encoding="utf-8")
    assert not gp._beispiel_lauf_erkennen(lage, [beispiele.PLAN_REL], None)
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **kw: pytest.fail("kein Prozess"))
    assert gp.route_nach_plan({"beispiel_lauf": False}) == "build_node"


@pytest.mark.parametrize("antwort", ["go", "zurueck"])
@pytest.mark.parametrize("report", [beispiele.BEIDE_AUS, beispiele.GO_GO, beispiele.NOGO_BLOCKER])
def test_graph_gueltiger_block_prueft_vor_bau(lage, monkeypatch, report, antwort):
    stub = beispiele.Stubs(lage, reports=[report, beispiele.GO_GO]
                           if report is beispiele.NOGO_BLOCKER else [report])
    graph, cfg = beispiele._graph(lage, monkeypatch, stub)
    vorher = _abgenommen(lage)
    if report is beispiele.GO_GO:
        with pytest.raises(beispiele.BauErreicht):
            graph.invoke(None, cfg)
        assert "schreiber" not in stub.arten
        return
    graph.invoke(None, cfg)
    assert (lage / beispiele.TEST_REL).read_bytes() == vorher
    assert "schreiber" not in stub.arten and "bau" not in stub.arten
    if report is beispiele.BEIDE_AUS:
        zustand = graph.get_state(cfg)
        assert zustand.next == () and beispiele._halt_frage(graph, cfg) is None
        assert "Machbarkeits-Prüfung nicht gelaufen" in zustand.values["beispiel_block_grund"]
    else:
        frage = beispiele._halt_frage(graph, cfg)
        assert frage["anlass"] == gp.BEISPIEL_HALT_ANLASS
        assert any(beispiele.LANGER_WORTLAUT in z for z in frage["nogo_wortlaut"])
        if antwort == "zurueck":
            graph.invoke(beispiele.Command(resume="zurueck"), cfg)
            assert stub.arten.count("schreiber") == 1
            assert beispiele.LANGER_WORTLAUT in stub.auftraege[0]
            assert beispiele._halt_frage(graph, cfg)["anlass"] == gp.BEISPIEL_HALT_ANLASS
        with pytest.raises(beispiele.BauErreicht):
            graph.invoke(beispiele.Command(resume="go"), cfg)
        assert stub.arten.count("schreiber") == (1 if antwort == "zurueck" else 0)


def test_graph_automatisch_erkannter_abnahmeblock_ohne_auftrag_endet_bei_ausfall(lage, monkeypatch):
    stub = beispiele.Stubs(lage, reports=[beispiele.BEIDE_AUS])
    graph, cfg = beispiele._graph(lage, monkeypatch, stub, beispiel_auftrag=None,
                                 beispiel_tests=[], beispiel_cli=None, beispiel_model=None)
    _abgenommen(lage)
    erkannt = gp._beispiel_lauf_erkennen(lage, [beispiele.PLAN_REL], None)
    assert erkannt
    graph.update_state(cfg, {"beispiel_lauf": erkannt}, as_node="gegencheck_node")
    graph.invoke(None, cfg)
    zustand = graph.get_state(cfg)
    assert zustand.next == () and beispiele._halt_frage(graph, cfg) is None
    assert stub.arten == ["pytest", "pruefer", "pruefer"]
    assert "Machbarkeits-Prüfung nicht gelaufen" in zustand.values["beispiel_block_grund"]


@pytest.mark.parametrize("geaendert,hook_rc", [(True, 0), (False, 0), (True, 1)])
def test_commit_nur_testpfade_und_hook_ist_bindend(lage, monkeypatch, geaendert, hook_rc):
    st = beispiele._state(lage, welle_id="ticket-9010", produktiv=True)
    plan = lage / beispiele.PLAN_REL
    plan.write_text(plan.read_text(encoding="utf-8").replace(
        "# Plan\n", "# Plan (#9010)\n"), encoding="utf-8")
    monkeypatch.setattr(gp, "pruefe_invarianten", lambda state: (True, ""))
    stub = beispiele.Stubs(lage)
    git = []

    def prozess(cmd, *a, **kw):
        if cmd[0] != "git":
            return stub(cmd, *a, **kw)
        git.append(cmd)
        assert Path(kw["cwd"]) == lage
        assert cmd[cmd.index("--") + 1:] == [beispiele.TEST_REL]
        if cmd[1] == "status":
            return SimpleNamespace(returncode=0, stdout=" M tests/test_beispiel_demo.py" if geaendert else "", stderr="")
        return SimpleNamespace(returncode=hook_rc if cmd[1] == "commit" else 0, stdout="", stderr="Hook-Befund")

    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda wurzel: ("9010", ""))
    monkeypatch.setattr(gp.subprocess, "run", prozess)
    erg = gp.beispiel_node(st)
    assert [c[1] for c in git] == (["status", "add", "commit"] if geaendert else ["status"])
    assert bool(erg["beispiel_block_grund"]) == bool(hook_rc)
    if hook_rc:
        assert "Hook-Befund" in erg["beispiel_block_grund"]
    assert all("--no-verify" not in c for c in git)


def test_unlesbarer_plan_aktiviert_keine_kette_expliziter_auftrag_bleibt_geschlossen(
        lage, monkeypatch, capsys):
    st = beispiele._state(lage, plan_docs=["plan/fehlt.md"])
    assert not gp._beispiel_lauf_erkennen(lage, st["plan_docs"], None)
    assert "Erkennung nicht moeglich" in capsys.readouterr().err
    assert gp._beispiel_lauf_erkennen(lage, st["plan_docs"], st["beispiel_auftrag"])
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **k: pytest.fail("kein Prozess"))
    erg = gp.beispiel_node(st)
    assert "fehlt.md" in erg["beispiel_block_grund"]
    assert gp.route_nach_beispiel(erg) == gp.END


@pytest.mark.parametrize("fehler", ["schreiber", "datei", "pytest", "junit", "geheimnis", "waechter"])
def test_fehler_enden_benannt_ohne_abnahme(lage, monkeypatch, fehler):
    st = beispiele._state(lage)
    stub = beispiele.Stubs(lage)

    def prozess(cmd, *a, **kw):
        if "--lauf-rolle" in cmd and fehler in ("schreiber", "datei"):
            return beispiele._Fertig(2 if fehler == "schreiber" else 0, stderr="Schreiberfehler")
        if "pytest" in cmd and fehler == "pytest":
            return beispiele._Fertig(2, stderr="Sammelfehler")
        if "pytest" in cmd and fehler == "junit":
            return beispiele._Fertig(0)  # keine Testfaelle, keine lesbare JUnit-Ausgabe
        if "--pruef-art" in cmd and fehler == "geheimnis":
            return beispiele._Fertig(3, "{}")
        if "--pruef-art" in cmd and fehler == "waechter":
            return beispiele._Fertig(1, "{}", "[DOCWACHT] Halt: Dokument fehlt")
        return stub(cmd, *a, **kw)

    if fehler == "waechter":
        original = gp._docwacht_halt_zeilen
        monkeypatch.setattr(gp, "_docwacht_halt_zeilen", lambda result:
                            ["Dokument fehlt"] if "[DOCWACHT]" in result.stderr else original(result))
    monkeypatch.setattr(gp.subprocess, "run", prozess)
    erg = gp.beispiel_node(st)
    assert erg["beispiel_block_grund"]
    assert gp.route_nach_beispiel(erg) == gp.END
    assert not erg["beispiel_abnahme_offen"]


def test_wiederholung_heilt_ausfall_und_markiert_rohtextkuerzung(lage, monkeypatch):
    finding = beispiele._finding("m2", raw="gekuerzter Text")
    finding["raw_output_truncated"] = True
    reports = [beispiele.EIN_AUSFALL, {"rc": 0, "findings": [finding]}]
    stub = beispiele.Stubs(lage, reports=reports)
    monkeypatch.setattr(gp.subprocess, "run", stub)
    erg = gp.beispiel_node(beispiele._state(lage))
    assert erg["beispiel_geprueft_von"] == 2
    assert erg["beispiel_ausfall_vermerk"] is None
    assert any("20000" in z and "gekürzt" in z for z in erg["beispiel_pruefer_wortlaut"])
    assert stub.pruef_texte[0] == stub.pruef_texte[1]


def test_bewusst_skip_mit_grossem_b_besteht_form_pruefung(lage, monkeypatch):
    grund = "Bewusst: nur unter Windows"
    stub = beispiele.Stubs(
        lage,
        schreiber=[beispiele.TEST_MIT_BEWUSST_SKIP.replace("bewusst:", "Bewusst:")],
        skips={"test_demo": grund},
    )
    monkeypatch.setattr(gp.subprocess, "run", stub)
    erg = gp.beispiel_node(beispiele._state(lage))
    assert not erg["beispiel_block_grund"]
    assert "pruefer" in stub.arten
    assert erg["beispiel_abnahme_offen"]


def test_leere_prueferberichte_werden_einmal_wiederholt(lage, monkeypatch):
    stub = beispiele.Stubs(lage, reports=[{"rc": 1, "findings": []}])
    monkeypatch.setattr(gp.subprocess, "run", stub)
    erg = gp.beispiel_node(beispiele._state(lage))
    assert "Machbarkeits-Prüfung nicht gelaufen" in erg["beispiel_block_grund"]
    assert stub.arten.count("pruefer") == 2


def test_go_loescht_beispiel_anlass_vor_spaeterem_halt(lage, monkeypatch):
    stubs = beispiele.Stubs(lage, reports=[beispiele.GO_GO])
    graph, cfg = beispiele._graph(lage, monkeypatch, stubs)
    graph.invoke(None, cfg)
    with pytest.raises(beispiele.BauErreicht):
        graph.invoke(beispiele.Command(resume="go"), cfg)
    assert graph.get_state(cfg).values["beispiel_abnahme_offen"] is False

    graph.update_state(cfg, {"plan_gc_router_urteil": ["Einwand beim Audit"]},
                       as_node="treue_node")
    graph.invoke(None, cfg)
    assert beispiele._halt_frage(graph, cfg)["anlass"] == gp.URTEIL_HALT_ANLASS
    monkeypatch.setattr(gp, "interrupt", lambda frage: "go")
    state = graph.get_state(cfg).values
    state.update(gp.antwort_halt_node(state))
    assert gp.route_nach_antwort_halt(state) == "gegencheck_node"


@pytest.mark.parametrize("offen", [True, False])
def test_starter_nennt_zurueck_nur_am_beispiel_halt(offen):
    zeilen = starter._go_halt_fortsetz_zeilen(
        None, "dynamisch", {"beispiel_abnahme_offen": offen, "beispiel_auftrag": "auftrag.md"})
    assert any("--fortsetzen go" in z for z in zeilen)
    assert any("--fortsetzen zurueck" in z for z in zeilen) is offen


@pytest.mark.parametrize("antwort,ziel", [("go", "build_node"), ("zurueck", "beispiel_node")])
def test_beispiel_merker_erst_nach_halt_zuruecksetzen(monkeypatch, antwort, ziel):
    state = {"beispiel_abnahme_offen": True, "beispiel_auftrag": "auftrag.md"}

    def halt(frage):
        assert state == {"beispiel_abnahme_offen": True, "beispiel_auftrag": "auftrag.md"}
        assert frage["anlass"] == gp.BEISPIEL_HALT_ANLASS
        return antwort

    monkeypatch.setattr(gp, "interrupt", halt)
    ergebnis = gp.antwort_halt_node(state)
    assert ergebnis["beispiel_abnahme_offen"] is False
    assert gp.route_nach_antwort_halt({**state, **ergebnis}) == ziel


def test_kein_halt_loescht_alten_routing_anlass():
    state = {"antwort_halt_anlass": gp.BEISPIEL_HALT_ANLASS}
    state.update(gp.antwort_halt_node(state))
    assert gp.route_nach_antwort_halt(state) == "gegencheck_node"


@pytest.mark.parametrize("kennung", ["ticket-9011", "ticket/9011-demo"])
def test_geteilter_plan_fremder_block_aktiviert_keine_kette(lage, kennung):
    _abgenommen(lage)
    plan = lage / beispiele.PLAN_REL
    plan.write_text("## E12 (#9010)\n" + plan.read_text(encoding="utf-8").replace(
        "# Plan\n", ""), encoding="utf-8")
    erkannt = gp._beispiel_lauf_erkennen(lage, [beispiele.PLAN_REL], None, kennung)
    assert not erkannt
    assert gp.route_nach_plan({"beispiel_lauf": erkannt}) == "build_node"
    assert gp.route_nach_gegencheck({"beispiel_lauf": erkannt}) == "build_node"


@pytest.mark.parametrize("fremd_geaendert", [False, True])
def test_geteilter_plan_nur_eigener_abnahmeblock_zaehlt(lage, monkeypatch, fremd_geaendert):
    _abgenommen(lage)
    plan = lage / beispiele.PLAN_REL
    eigen = plan.read_text(encoding="utf-8").replace("# Plan\n", "## E12 (#9010)\n")
    fremd_pfad = "tests/test_fremd.py"
    fremd_test = lage / fremd_pfad
    fremd_test.write_text(beispiele.GUTER_TEST, encoding="utf-8")
    kopf = "### Beispiele zur Abnahme\n1. Fremdes Beispiel.\n"
    roh = kopf + "**Test:** %s · Prüfziffer 000000000000\n" % fremd_pfad
    ziffer = gate_vorflug.beispiel_bloecke(roh, str(lage))[0]["test_zeilen"][0]["gerechnet"]
    fremd = kopf + "**Test:** %s · Prüfziffer %s\n" % (fremd_pfad, ziffer)
    abnahme = gate_vorflug.beispiel_bloecke(fremd, str(lage))[0]["abnahme_ziffer"]
    fremd += '**Abnahme:** Hans 2026-11-16 · „passt" · Prüfziffer ' + abnahme + '\n'
    plan.write_text("**E13 (#9011)**\n" + fremd + "\n" + eigen, encoding="utf-8")
    if fremd_geaendert:
        fremd_test.write_text(beispiele.GUTER_TEST + "\n# nach Abnahme geändert\n", encoding="utf-8")
    st = beispiele._state(lage, welle_id="ticket-9010", produktiv=True, beispiel_auftrag=None)
    # Produktiv-Tor wird separat geprueft; hier keine echten Git-/Produktiv-Aufrufe.
    monkeypatch.setattr(gp, "pruefe_invarianten", lambda state: (True, ""))
    stub = beispiele.Stubs(lage)
    monkeypatch.setattr(gp.subprocess, "run", stub)
    assert gp._beispiel_lauf_erkennen(lage, st["plan_docs"], None, st["welle_id"])
    erg = gp.beispiel_node(st)
    assert not erg["beispiel_block_grund"]
    assert gp.route_nach_beispiel(erg) == "build_node"
    assert stub.arten == ["pytest", "pruefer"]
    assert fremd_pfad not in stub.pruef_texte[0]


def test_beispiel_node_reissleine_vor_lese_und_prozessaufrufen(lage, monkeypatch):
    st = beispiele._state(lage, welle_id="ticket-9010", plan_docs=["fehlt.md"])
    monkeypatch.setattr(gp, "_beispiel_plan_bloecke", lambda *a: pytest.fail("kein Lesen"))
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **k: pytest.fail("kein Prozess"))
    with pytest.raises(RuntimeError, match="Reissleine"):
        gp.beispiel_node(st)


@pytest.mark.parametrize("kennung", ["ticket-9010", "ticket/9010-demo"])
def test_fk2_eigener_plan_ohne_ticketnummer_aktiviert_beispiel_lauf(lage, monkeypatch, kennung):
    _abgenommen(lage)
    assert gp._beispiel_lauf_erkennen(lage, [beispiele.PLAN_REL], None, kennung)
    # Erkennung akzeptiert auch Zweignamen; der Knoten bekommt eine Laufkennung.
    st = beispiele._state(lage, welle_id="ticket-9010", produktiv=True, beispiel_auftrag=None)
    monkeypatch.setattr(gp, "pruefe_invarianten", lambda state: (True, ""))
    stub = beispiele.Stubs(lage)
    monkeypatch.setattr(gp.subprocess, "run", stub)
    erg = gp.beispiel_node(st)
    assert not erg["beispiel_block_grund"]
    assert gp.route_nach_beispiel(erg) == "build_node"
    assert stub.arten == ["pytest", "pruefer"]
    assert beispiele.BEISPIELE[0] in gp.e3_beispiele_block({**st, "welle_id": kennung})


def _pflegeplan_probe(wurzel):
    """Testdaten in der Form des Pflege-Plans: je Etappe eine Fett-Zeile mit Ticket-Nummer,
    darunter (nur bei #2127 und #2231) ein abgenommener Beispiel-Block mit Test-Zeile."""
    import gate_vorflug
    test_rel = "tests/test_probe_etappe.py"
    (wurzel / "tests").mkdir()
    (wurzel / test_rel).write_text("# Probe\n", encoding="utf-8")
    ziffer, abweichung = gate_vorflug._beispiel_test_datei_ziffer(test_rel, str(wurzel))
    assert abweichung is None, abweichung
    teile = ["# BAUPLAN — Pflege-Probe\n", "**E1 · Halt vor der Landung** (Ticket #2220).\n"]
    for etappe, nr in (("E12", "2127"), ("E13", "2231")):
        block = ("**Beispiele zur Abnahme:**\n1. **Gegeben** Probe %s, **wenn** sie läuft, "
                 "**dann** zählt sie.\n**Test:** %s · Prüfziffer %s\n" % (nr, test_rel, ziffer))
        [gelesen] = gate_vorflug.beispiel_bloecke(block, str(wurzel))
        teile.append("**%s · Probe** (Ticket #%s).\n%s**Abnahme:** Hans 2026-11-16 · „ja“ · "
                     "Prüfziffer %s\n" % (etappe, nr, block, gelesen["abnahme_ziffer"]))
    doc = _REL_VORHABEN + "/bau-system/1032-probe/BAUPLAN_PROBE.md"
    (wurzel / doc).parent.mkdir(parents=True)
    (wurzel / doc).write_text("\n".join(teile), encoding="utf-8")
    return doc


# W-KSBAU-2 (#3544): Test-IDs ortsneutral, die alten IDs mit festem Werkstatt-Pfad sind per `Test-entfernt:` abgemeldet; die Faelle bleiben.
@pytest.mark.parametrize("nummer,erwartet", [("2127", True), ("2231", True), ("2220", False)])
def test_fk2_probe_pflegeplan_zuordnung_wie_e3(tmp_path, nummer, erwartet):
    wurzel = tmp_path
    doc = _pflegeplan_probe(wurzel)
    st = {"welle_id": "ticket-" + nummer, "plan_docs": [doc],
          "workspace_root": str(wurzel)}
    assert gp._beispiel_lauf_erkennen(wurzel, [doc], None, st["welle_id"]) is erwartet
    bloecke = gp._beispiel_plan_bloecke(wurzel, [doc], st["welle_id"])
    mit_test = [b for _, b in bloecke if b["test_zeilen"]]
    assert bool(mit_test) is erwartet
    e3 = gp.e3_beispiele_block(st)
    assert ("### Beispiele aus" in e3) is erwartet
    for block in mit_test:
        assert all(z in e3 for z in block["beispiele"])


def test_geteilter_plan_expliziter_auftrag_waehlt_nur_eigenen_entwurf(lage, monkeypatch):
    plan = lage / beispiele.PLAN_REL
    text = plan.read_text(encoding="utf-8").replace("# Plan\n", "")
    # Absichtlich identische Beispiel-Saetze: der Auftrag allein grenzt nicht ab.
    plan.write_text("## E13 (#9011)\n" + text + "\n## E12 (#9010)\n" + text,
                    encoding="utf-8")
    st = beispiele._state(lage, welle_id="ticket-9010", produktiv=True)
    monkeypatch.setattr(gp, "pruefe_invarianten", lambda state: (True, ""))
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda wurzel: ("9010", ""))
    stub = beispiele.Stubs(lage)
    monkeypatch.setattr(gp.subprocess, "run", stub)
    erg = gp.beispiel_node(st)
    assert not erg["beispiel_block_grund"]
    assert erg["beispiel_abnahme_offen"]
    assert stub.arten.count("schreiber") == 1


@pytest.mark.parametrize("antwort", ["go", "zurueck"])
def test_abnahmeblock_ohne_auftrag_bietet_nur_go(lage, monkeypatch, antwort):
    stub = beispiele.Stubs(lage, reports=[beispiele.NOGO_BLOCKER])
    graph, cfg = beispiele._graph(lage, monkeypatch, stub, beispiel_auftrag=None,
                                 beispiel_tests=[], beispiel_cli=None, beispiel_model=None)
    _abgenommen(lage)
    graph.invoke(None, cfg)
    frage = beispiele._halt_frage(graph, cfg)
    assert "zurueck" not in frage["frage"]
    assert frage["fortsetzen_mit"] == "--fortsetzen go"
    zeilen = starter._go_halt_fortsetz_zeilen(
        None, "dynamisch", graph.get_state(cfg).values)
    assert any("--fortsetzen go" in z for z in zeilen)
    assert not any("--fortsetzen zurueck" in z for z in zeilen)
    if antwort == "go":
        with pytest.raises(beispiele.BauErreicht):
            graph.invoke(beispiele.Command(resume=antwort), cfg)
    else:
        graph.invoke(beispiele.Command(resume=antwort), cfg)
        stand = graph.get_state(cfg)
        assert stand.next == ()
        grund = stand.values["antwort_halt_grund"]
        assert "--beispiel-auftrag" in grund and "Rückweg nicht möglich" in grund
        assert "neue Abnahme" in grund
        assert "Machbarkeits-Prüfung nicht gelaufen" not in grund
        assert "bau" not in stub.arten
    assert stub.arten.count("pruefer") == 1
    assert "schreiber" not in stub.arten


@pytest.mark.parametrize("explizit", [False, True])
@pytest.mark.parametrize("einstieg", ["plan_node", "gegencheck_node"])
def test_abweichender_abnahmeblock_endet_ohne_prozess(lage, monkeypatch, explizit, einstieg):
    stub = beispiele.Stubs(lage)
    over = {} if explizit else {"beispiel_auftrag": None, "beispiel_tests": [],
                               "beispiel_cli": None, "beispiel_model": None}
    graph, cfg = beispiele._graph(lage, monkeypatch, stub, einstieg=einstieg, **over)
    _abgenommen(lage)
    test = lage / beispiele.TEST_REL
    test.write_text(beispiele.GUTER_TEST + "\n# nach Abnahme geändert\n", encoding="utf-8")
    vorher = test.read_bytes()
    block = gate_vorflug.beispiel_bloecke(
        (lage / beispiele.PLAN_REL).read_text(encoding="utf-8"), str(lage))[0]
    assert gate_vorflug.beispiel_block_klassifizieren(block) == "abweichung"
    erkannt = gp._beispiel_lauf_erkennen(lage, [beispiele.PLAN_REL], None)
    assert erkannt
    graph.update_state(cfg, {"beispiel_lauf": erkannt}, as_node=einstieg)
    erg = gp.beispiel_node(graph.get_state(cfg).values)
    assert gp.route_nach_beispiel(erg) == gp.END
    assert "Prüfziffer" in erg["beispiel_block_grund"]
    assert "neue Abnahme" in erg["beispiel_block_grund"]
    graph.invoke(None, cfg)
    stand = graph.get_state(cfg)
    assert stand.next == () and beispiele._halt_frage(graph, cfg) is None
    assert stand.values["beispiel_block_grund"] == erg["beispiel_block_grund"]
    assert stub.calls == []
    assert test.read_bytes() == vorher


@pytest.mark.parametrize("vorher,mit_testzeile,erwartet", [
    (False, True, True), (True, False, True), (False, False, False),
])
@pytest.mark.parametrize("ausgang", ["ok", "prozessfehler", "formfehler", "wachthalt"])
def test_plandoc_erkennt_neue_testzeilen_ohne_lauf_abzuschalten(
        lage, monkeypatch, vorher, mit_testzeile, erwartet, ausgang):
    st = beispiele._state(lage, beispiel_lauf=vorher, beispiel_auftrag=None,
                          plan_auftrag="plan_auftrag.md")
    assert not gp._beispiel_lauf_erkennen(lage, st["plan_docs"], None)

    def schreiben(cmd, **kw):
        assert "--lauf-rolle" in cmd and "planer" in cmd
        beispiele._plan(lage, mit_testzeile=mit_testzeile)
        return beispiele._Fertig(1 if ausgang == "prozessfehler" else 0)

    monkeypatch.setattr(gp.subprocess, "run", schreiben)
    monkeypatch.setattr(gp, "_plandoc_form_befunde",
                        lambda state: ["Formfehler"] if ausgang == "formfehler" else [])
    monkeypatch.setattr(gp, "_plandoc_docwacht_entscheid",
                        lambda state: ("halt", ["Wachthalt"]) if ausgang == "wachthalt"
                        else ("ok", []))
    st.update(gp.plandoc_node(st))
    assert st["beispiel_lauf"] is erwartet
    if ausgang != "ok":
        assert gp.route_nach_plandoc(st) == gp.END
    else:
        ziel = "beispiel_node" if erwartet else "build_node"
        assert gp.route_nach_gegencheck(st) == ziel
        st.update(teil=graph_teile.teil_pruefen("bau", "bau"))
        assert gp.route_nach_plan(st) == ziel


@pytest.mark.parametrize("basis,override,blockiert", [
    ("bau-modell", "SCHREIBER-MODELL", True),
    ("schreiber-modell", "anderer-bauer", False),
    ("bau-modell", None, False),
])
def test_testschreiber_vergleicht_wirksames_baumodell(
        lage, monkeypatch, basis, override, blockiert):
    st = beispiele._state(lage, build_model=basis, bau_modell_override=override)
    stub = beispiele.Stubs(lage)
    monkeypatch.setattr(gp.subprocess, "run", stub)
    erg = gp.beispiel_node(st)
    if blockiert:
        assert "Bau-Modell unterscheiden" in erg["beispiel_block_grund"]
        assert gp.route_nach_beispiel(erg) == gp.END
        assert stub.calls == []
    else:
        assert not erg["beispiel_block_grund"]
        assert "schreiber" in stub.arten


@pytest.mark.parametrize("mit_auftrag", [False, True])
def test_direkte_graph_ausgabe_bietet_nur_moegliche_beispiel_antworten(
        lage, monkeypatch, capsys, mit_auftrag):
    st = beispiele._state(lage, beispiel_auftrag="auftrag.md" if mit_auftrag else None)
    st["__interrupt__"] = [SimpleNamespace(value=gp._beispiel_halt_frage(st))]
    monkeypatch.setattr(gp, "run", lambda *a, **kw: st)
    monkeypatch.setattr(gp, "CHECKPOINT_DB_VORGABE", lage / "checkpoint.sqlite")
    assert gp.main(["--welle-id", "TEST-ausgabe", "--set-id", "ticket-9010",
                    "--von", "bau"]) == 2
    ausgabe = capsys.readouterr().out
    fortsetzung = next(z for z in ausgabe.splitlines() if "Fortsetzen mit" in z)
    assert "--fortsetzen go" in fortsetzung
    assert ("--fortsetzen zurueck" in fortsetzung) is mit_auftrag
