"""#6303 notwendigkeit: muss. Verify RED: Meldung startet Test;
fehlender Pflichtbericht startet Pruefer. Abhaengigkeiten: commit/Route ->
Eskalation/Abbruch; Unterlagen -> Pruefer-Einlass; Fixture. Externe: leer.
V5: Auftrag verbietet -n. Git/Pruefer ersetzt, Graph/Klassifikation/Suche echt.
"""
from pathlib import Path
from subprocess import CompletedProcess

import pytest
import graph_prototype_w_graph2 as gp
import pruef_unterlagen as pu

MELDUNG = "Blockiert: benoetigte Eingabe fehlt."
_GRAPH_BERICHT_PRUEFEN = gp._bau_bericht_pruefen


@pytest.fixture
def welt(monkeypatch, tmp_path):
    # Wegwerf-Worktree fuer den echten Checkpoint-Ortsvertrag.
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    prompt = tmp_path / "audit.md"
    prompt.write_text("Audit", encoding="utf-8")
    monkeypatch.setattr(gp, "plan_wurzel", lambda s: tmp_path)
    monkeypatch.setattr(gp, "arbeits_wurzel", lambda s: str(tmp_path))
    monkeypatch.setattr(gp, "arbeits_wurzel_mit_herkunft", lambda s: (str(tmp_path), "Test"))
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda p: (6303, ""))
    monkeypatch.setattr(gp, "_current_head_sha", lambda p: "kopf")
    monkeypatch.setattr(gp, "_git_im_ordner", lambda *a, **k: CompletedProcess(a, 0, "", ""))
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a: None)
    monkeypatch.setattr(gp, "_check_test_gate", lambda s: (True, "Test"))
    monkeypatch.setattr(gp, "_uebergabe_schreiben", lambda s: None)
    monkeypatch.setattr(gp, "_halt_spur_schreiben", lambda *a, **k: None)
    monkeypatch.setattr(pu, "runtime_pfad", lambda p: runtime)
    monkeypatch.setattr(gp, "e3_beispiele_block", lambda s: "")
    monkeypatch.setattr(gp, "_auftrag_mit_diff", pu.auftrag_mit_diff)
    monkeypatch.setattr(gp, "_bau_bericht_pruefen", _GRAPH_BERICHT_PRUEFEN)
    return dict(welle_id="ticket-6303", set_id="ticket-6303", native="pi",
                build_returncode=3, bau_meldung=MELDUNG, bau_meldung_art="blockiert",
                bau_commits=1, bau_commits_vor_runde=1, bau_start_head="kopf",
                eskalation_aktiv=True, letzte_quelle="pruefung", test_returncode=1,
                pruefen_returncode=1, pruefen_verdict="NO-GO",
                pruefen_report={"returncode": 1}, prompt_file=str(prompt)), runtime


def _graph_ab(state, tmp_path, knoten):
    graph = gp.build_graph(str(tmp_path / "checkpoint.sqlite"))
    config = {"configurable": {"thread_id": "probe"}}
    graph.update_state(config, state, as_node=knoten)
    ende_vor = state.get("teil", {}).get("ende_vor")
    return graph.invoke(None, config, interrupt_before=[ende_vor] if ende_vor else [])


def _fehler_exit(monkeypatch, final):
    # Nur die Lauf-Grenze ersetzt; der echte main-Abschluss wertet den vom
    # echten Graphen gelieferten Abbruch auch gegen alte GO-Werte aus.
    monkeypatch.setattr(gp, "run", lambda *a, **k: dict(final, test_commit_sha=None))
    return gp.main(["--welle-id", "TEST-6303", "--set-id", "ticket-6303",
                    "--build-cli", "opencode", "--build-model", "m",
                    "--build-task-file", "t.md", "--build-out-dir", "o",
                    "--test-path", "p.py", "--native", "claude",
                    "--prompt-file", "x.md", "--konzept-doc", "keins",
                    "--hauptplan-doc", "keins"])


@pytest.mark.parametrize("bis", [None, "bau", "test"])
@pytest.mark.parametrize("runde", [1, 2])
def test_meldung_ohne_ergebnis_endet_ohne_test(welt, monkeypatch, tmp_path, capsys, bis, runde):
    state, _ = welt
    state.update(bau_commits=runde - 1, bau_commits_vor_runde=runde - 1)
    if bis:
        state["teil"] = gp._teile.teil_pruefen("bau", bis)
    def kein_test(s):
        pytest.fail("test_node trotz BAU_MELDUNG gestartet")
    monkeypatch.setattr(gp, "test_node", kein_test)
    final = _graph_ab(state, tmp_path, "uebernahme_node")
    assert final["letzte_quelle"] == "bau"
    assert final["eskalation_log"][-1]["situation"] == "BAU_MELDUNG"
    assert MELDUNG in final["abbruch_grund"]
    text = capsys.readouterr().err
    assert MELDUNG in text
    assert "Eskalations-Obergrenze erreicht" not in text
    assert "Gerissene Grenze" not in text
    assert _fehler_exit(monkeypatch, final) == 1


@pytest.mark.parametrize("fall", ["commit", "nachbau", "werkzeug", "modell", "aus",
                                  "start_unmessbar", "kopf_unmessbar", "test_welle", "folgende_runde"])
def test_andere_lagen_gehen_weiter_zum_test(welt, monkeypatch, fall):
    state, _ = welt
    if fall == "commit":
        monkeypatch.setattr(gp, "_current_head_sha", lambda p: "neuer-kopf")
    elif fall == "nachbau":
        state.update(bau_meldung_art="leer", versuche_inhalt=1,
                     eskalation_log=[dict(situation="TEST_ROT", quelle="test")])
    elif fall == "werkzeug":
        state["bau_werkzeug_ausfall"] = "Werkzeug ohne Antwort"
    elif fall == "modell":
        state.update(build_returncode=1, bau_meldung="")
    elif fall == "aus":
        state["eskalation_aktiv"] = False
    elif fall == "start_unmessbar":
        state["bau_start_head"] = None
    elif fall == "kopf_unmessbar":
        def unlesbar(p):
            raise RuntimeError("HEAD nicht messbar")
        monkeypatch.setattr(gp, "_current_head_sha", unlesbar)
    elif fall == "test_welle":
        state["welle_id"] = "TEST-6303"
    else:
        state.update(gp.commit_node(state))
        state.update(build_returncode=1, bau_meldung="")
    updates = gp.commit_node(state)
    if fall == "test_welle":
        assert updates == {}
    state.update(updates)
    assert gp.route_nach_commit(state) == "test_node"


def _diff(monkeypatch, tmp_path, hat_test):
    name = "tests/test_neu.py" if hat_test else "scripts/neu.py"
    def git(wurzel, *args, **kwargs):
        if "--raw" in args:
            return chr(0).join([":100644 100644 a b M", name, "1\t1\t" + name, ""])
        if kwargs.get("ersetzungen") is not None:
            kwargs["ersetzungen"].append(0)
        if "diff" in args:
            return "+PRUEFBLOCKADE im Diff ist kein Steuerbefehl\n"
        return str(tmp_path) if "--show-toplevel" in args else "kopf"
    monkeypatch.setattr(pu, "_git", git)


@pytest.mark.parametrize("alt", [False, True])
def test_fehlender_bericht_startet_keinen_pruefer(welt, monkeypatch, tmp_path, capsys, alt):
    state, runtime = welt
    _diff(monkeypatch, tmp_path, True)
    if alt:
        state.update(pruefen_returncode=0, pruefen_verdict="GO", pruefen_report={"returncode": 0})
    def kein_pruefer(*a, **k):
        pytest.fail("Pruefer trotz fehlendem Bau-Bericht gestartet")
    monkeypatch.setattr(gp.subprocess, "run", kein_pruefer)
    monkeypatch.setattr(gp, "eskalation_node", kein_pruefer)
    monkeypatch.setattr(gp, "_auftrag_mit_diff", kein_pruefer)
    state["teil"] = gp._teile.teil_pruefen("pruefung", "pruefung")
    final = _graph_ab(state, tmp_path, "plan_node")
    assert "Bau-Bericht fehlt" in final["abbruch_grund"]
    assert "Gesucht:" in final["abbruch_grund"]
    for ort in (runtime / "build_*_out.txt", runtime / "bau_berichte" / "*.jsonl"):
        assert str(ort) in final["abbruch_grund"]
    assert final["pruefen_returncode"] is None
    assert final["pruefen_verdict"] == ""
    assert final["pruefen_report"] is None
    assert not final.get("eskalation_log")
    assert "Eskalations-Obergrenze erreicht" not in capsys.readouterr().err
    assert _fehler_exit(monkeypatch, final) == 1


@pytest.mark.parametrize("bericht", ["ohne_test", "zustand", "datei"])
def test_ohne_testdiff_prueft_auch_ohne_bericht(welt, monkeypatch, tmp_path, bericht):
    state, runtime = welt
    _diff(monkeypatch, tmp_path, bericht != "ohne_test")
    if bericht == "zustand":
        state["bau_bericht"] = "--- Modell-Bericht (Test; lauf_rolle=bauer) ---\nFertig"
    elif bericht == "datei":
        (runtime / "build_probe_out.txt").write_text(
            "# Grund: Bericht-Volltext\n# Lauf-Rolle: bauer\nFertig", encoding="utf-8")
    auftraege = []
    def pruefer(cmd, **kwargs):
        path = Path(cmd[cmd.index("--prompt-file") + 1])
        assert "PRUEFBLOCKADE im Diff" in path.read_text(encoding="utf-8")
        auftraege.append(path)
        return CompletedProcess(cmd, 0, "GO", "")
    monkeypatch.setattr(gp.subprocess, "run", pruefer)
    updates = gp.pruefen_node(state)
    assert updates["pruefen_returncode"] == 0
    assert not updates.get("abbruch_grund")
    assert len(auftraege) == 1 and not auftraege[0].exists()
    state.update(updates)
    assert gp.route_nach_pruefen(state) == "eskalation_node"


@pytest.mark.parametrize("bau_lief", [False, True])
def test_berichtsuche_unterscheidet_fehlende_und_leere_chronik(
        welt, monkeypatch, tmp_path, bau_lief):
    # Verify RED: ein direkter Alt-Aufrufer ohne Chronik verliert die Dateisuche.
    # Ein echter Bau setzt den Chronik-Schluessel auch bei leerer Ausgabe;
    # dann darf derselbe Altbericht den Pruefer gerade nicht starten.
    state, runtime = welt
    _diff(monkeypatch, tmp_path, True)
    state["teil"] = gp._teile.teil_pruefen("bau", "pruefung")
    assert "bau_bericht" not in state
    (runtime / "build_alt_out.txt").write_text(
        "# Grund: Bericht-Volltext\n# Lauf-Rolle: bauer\nAltbericht", encoding="utf-8")
    if bau_lief:
        state.update(welle_id="TEST-6303", build_cli="opencode", build_model="m",
                     build_task_file=str(tmp_path / "auftrag.md"),
                     build_out_dir=str(tmp_path))
        monkeypatch.setattr(gp.subprocess, "run", lambda *a, **k:
                            CompletedProcess(a, 0, "", ""))
        state.update(gp.build_node(state))
        assert "bau_bericht" in state
        assert not state["bau_bericht"].strip()
    aufrufe = []
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **k:
                        aufrufe.append(a) or CompletedProcess(a, 0, "GO", ""))
    updates = gp.pruefen_node(state)
    if bau_lief:
        assert not aufrufe
        assert "Bau-Bericht fehlt" in updates["abbruch_grund"]
        assert "Bau-Chronik" in updates["abbruch_grund"]
    else:
        assert len(aufrufe) == 1
        assert updates["pruefen_returncode"] == 0
        assert not updates.get("abbruch_grund")


def test_pruefung_ohne_testdiff_erreicht_eskalation(welt, monkeypatch, tmp_path):
    # E: Der echte Graph muss den erfolgreichen Einlass zur Eskalation verdrahten;
    # der direkte Routen-Aufruf allein bemerkt eine falsche Graph-Kante nicht.
    state, _ = welt
    _diff(monkeypatch, tmp_path, False)
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **k:
                        CompletedProcess(a, 0, "GO", ""))
    graph = gp.build_graph(str(tmp_path / "route.sqlite"))
    config = {"configurable": {"thread_id": "pruef-route"}}
    state["teil"] = gp._teile.teil_pruefen("pruefung", "pruefung")
    graph.update_state(config, state, as_node="plan_node")
    final = graph.invoke(None, config, interrupt_before=["eskalation_node"])
    assert final["pruefen_returncode"] == 0
    assert not final.get("abbruch_grund")
    assert graph.get_state(config).next == ("eskalation_node",)
    final = graph.invoke(None, config, interrupt_after=["eskalation_node"])
    assert final["eskalation_log"][-1]["quelle"] == "pruefung"


@pytest.mark.parametrize("chronik", ["", "keine Ausgabe", "fehlender_volltext", "vorhandener_volltext"])
def test_alter_bericht_oeffnet_die_pruefung_nicht(welt, monkeypatch, tmp_path, chronik):
    # Verify RED A: sachfremder Runtime-Bericht oeffnet trotz leerer Chronik.
    # Betroffene Stellen: bau_bericht_pruefen -> Graph-Einlass/Suchort-Text;
    # Hand-Audit bleibt gleich. Fake-Bauer -> Absturzprobe; weitere Aenderungen: leer.
    state, runtime = welt
    _diff(monkeypatch, tmp_path, True)
    (runtime / "build_alt_out.txt").write_text(
        "# Grund: Bericht-Volltext\n# Lauf-Rolle: bauer\nAlter Bericht", encoding="utf-8")
    volltext = runtime / "build_aktuell_out.txt"
    if chronik == "vorhandener_volltext":
        volltext.write_text("# Grund: Bericht-Volltext\n# Lauf-Rolle: bauer\nAktuell",
                            encoding="utf-8")
    state["bau_bericht"] = (chronik if chronik in ("", "keine Ausgabe") else
                            f"  …[Anzeige gekappt bei 1 von 2 Zeichen — Volltext: {volltext}]")
    aufrufe = []
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **k:
                        aufrufe.append(a) or CompletedProcess(a, 0, "GO", ""))
    updates = gp.pruefen_node(state)
    if chronik == "vorhandener_volltext":
        assert len(aufrufe) == 1
        assert not updates.get("abbruch_grund")
    else:
        assert not aufrufe, "Pruefer mit sachfremdem Altbericht gestartet"
        grund = updates["abbruch_grund"]
        assert "Bau-Bericht fehlt" in grund
        assert "Bau-Chronik" in grund
        assert "build_*_out.txt" not in grund
        assert "*.jsonl" not in grund
        if chronik in ("", "keine Ausgabe"):
            assert "keine angegeben" in grund
        else:
            assert str(volltext) in grund
    # Hand-Audit behaelt die bisherige Dateisuche samt Text.
    inventar = pu._aenderungen(str(tmp_path), "origin/main...HEAD")
    hand_text, hand_grund = pu.bau_bericht_pruefen(str(tmp_path), state["bau_bericht"], inventar)
    assert hand_grund is None
    assert pu._bericht_block(str(tmp_path), state["bau_bericht"], inventar) == hand_text


@pytest.mark.parametrize("testcode,tor", [(-4048, True), (0, False), (None, False)])
@pytest.mark.parametrize("vorlage", ["TEST_ROT", "BAU_FEHLER"])
def test_leerer_nachbau_geht_auch_mit_alten_testwerten_zum_test(welt, testcode, tor, vorlage):
    # Verify RED B: Infrastruktur-/Tor-Werte der Vorrunde sperren den Wiederholungstest.
    state, _ = welt
    state.update(bau_meldung_art="leer", versuche_inhalt=1,
                 test_returncode=testcode, test_gate_ok=tor,
                 eskalation_log=[dict(situation=vorlage, quelle="test")])
    vorher = dict(state)
    updates = gp.commit_node(state)
    assert state == vorher
    state.update(updates)
    assert gp.route_nach_commit(state) == "test_node"


def test_bericht_halt_hat_kurzen_anlass(welt, monkeypatch, tmp_path):
    # Verify RED D: Suchpfade duerfen die Halt-Zuordnung nicht steuern.
    state, _ = welt
    _diff(monkeypatch, tmp_path, True)
    state.update(gp.pruefen_node(state))
    spuren = []
    monkeypatch.setattr(gp, "_halt_spur_schreiben", lambda *a, **k: spuren.append((a, k)))
    gp.abbruch_node(state)
    assert len(spuren) == 1
    args, kwargs = spuren[0]
    assert kwargs["anlass"] == "Bau-Bericht fehlt"
    assert "Gesucht:" in args[1] and "Gesucht:" in args[2]


@pytest.mark.parametrize("verweis", ["keiner", "fehlend", "vorhanden"])
def test_grund_nennt_nur_durchsuchte_orte(welt, monkeypatch, tmp_path, verweis):
    # C: Die Chronik ersetzt die Runtime-Suche, daher muss der Halt dies sagen.
    # Der Volltext-Verweis nutzt den echten Anzeige-Vertrag aus pruef_unterlagen.
    state, runtime = welt
    _diff(monkeypatch, tmp_path, True)
    volltext = runtime / "build_aktuell_out.txt"
    if verweis == "vorhanden":
        volltext.write_text("Kein Modell-Bericht", encoding="utf-8")
    state["bau_bericht"] = ("Keine Ausgabe" if verweis == "keiner" else
                            f"  …[Anzeige gekappt bei 1 von 2 Zeichen — Volltext: {volltext}]")
    updates = gp.pruefen_node(state)
    grund = updates["abbruch_grund"]
    assert "Bau-Chronik" in grund
    if verweis == "keiner":
        assert "keine angegeben" in grund
    else:
        assert str(volltext) in grund
    assert "andere Dateien" in grund and "nicht" in grund
    assert "build_*_out.txt" not in grund
    assert "*.jsonl" not in grund


@pytest.mark.parametrize("von", ["test", "pruefung"])
def test_geerbte_chronik_sperrt_hand_bau_nicht(welt, monkeypatch, tmp_path, von):
    # D: Ein Hand-Bau darf trotz geerbter leerer Chronik seinen Bericht liefern.
    state, runtime = welt
    _diff(monkeypatch, tmp_path, True)
    state.update(bau_bericht="Geerbte Runde ohne Bericht",
                 teil=gp._teile.teil_pruefen(von, "pruefung"))
    (runtime / "build_hand_out.txt").write_text(
        "# Grund: Bericht-Volltext\n# Lauf-Rolle: bauer\nHand-Bau", encoding="utf-8")
    aufrufe = []
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **k:
                        aufrufe.append(a) or CompletedProcess(a, 0, "GO", ""))
    updates = gp.pruefen_node(state)
    assert len(aufrufe) == 1
    assert updates["pruefen_returncode"] == 0
    assert not updates.get("abbruch_grund")


def test_bericht_halt_zeigt_keine_alte_lage(welt, monkeypatch, tmp_path, capsys):
    # E: Der alte gruene Test ist nicht die Situation des Bericht-Abbruchs.
    state, _ = welt
    _diff(monkeypatch, tmp_path, True)
    state["eskalation_log"] = [dict(situation="GRUEN", fingerprint="alter-fp")]
    state.update(gp.pruefen_node(state))
    gp.abbruch_node(state)
    text = capsys.readouterr().err
    assert "Bau-Bericht fehlt" in text
    assert "Situation: GRUEN" not in text
    assert "Fingerabdruck: alter-fp" not in text


@pytest.mark.parametrize("vorhanden", [False, True])
@pytest.mark.parametrize("knoten,marke", [("build_node", "bau_meldung_ohne_ergebnis"),
                                        ("pruefen_node", "pruef_bericht_fehlt")])
def test_rundenmarke_nur_bei_vorhandener_marke(welt, monkeypatch, tmp_path,
                                              vorhanden, knoten, marke):
    # A: Alt-Aufrufer erhalten kein Zusatzfeld; eine gesetzte Marke wird geloescht.
    state, _ = welt
    _diff(monkeypatch, tmp_path, False)
    if vorhanden:
        state[marke] = True
    if knoten == "build_node":
        state.update(welle_id="TEST-6303", build_cli="opencode", build_model="m",
                     build_task_file=str(tmp_path / "auftrag.md"),
                     build_out_dir=str(tmp_path))
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **k:
                        CompletedProcess(a, 0, "GO", ""))
    updates = getattr(gp, knoten)(state)
    assert (marke in updates) is vorhanden
    if vorhanden:
        assert updates[marke] is False
