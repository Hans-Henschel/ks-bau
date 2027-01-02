"""E3-E5: echter Entscheid-/Abbruchweg, keine Modell- oder Netz-Aufrufe."""
import pytest
import json
from types import SimpleNamespace
import eskalation as es
import gegencheck as gc
import graph_prototype_w_graph2 as gp
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402
VORHABEN = _ort_wurzeln.REL_VORHABEN


# Zustands-Helfer lokal nachgebildet (minimal, gleiche Felder wie in
# test_eskalation._state / test_graph_bauwahl_normalbetrieb._abbruch_state /
# test_graph_prototype_w_graph2._wb3_state): Import dieser Testmodule wuerde
# Kindprozess-Tests einziehen und die Datei schwer machen.
def _esk_state(**kw):
    st = {
        "welle_id": "TEST-eskalation", "set_id": "ticket-9001", "native": "claude",
        "build_returncode": 0, "test_returncode": 0, "test_commit_sha": "abc123",
        "test_gate_ok": True, "test_output_tail": [], "pruefen_returncode": None,
        "stufe": 0, "versuche_inhalt": 0, "versuche_infra": 0, "versuche_stale": 0,
        "modell_wechsel": 0, "fingerprint_historie": [], "pruefer_override": [],
        "effort_override": [], "lauf_start_ts": 1000.0, "eskalation_aktiv": True,
    }
    st.update(kw)
    return st


def _bauwahl_state(**over):
    st = {
        "welle_id": "TEST-bauwahl-normal", "set_id": "ticket-9001",
        "build_cli": "opencode", "build_model": "start-modell",
        "build_task_file": "task.md", "build_out_dir": "out",
        "build_returncode": None, "test_path": "tests/some_test.py",
        "test_returncode": None, "test_commit_sha": None, "native": "claude",
        "prompt_file": "prompt.md", "pruefen_returncode": None,
        "pruefen_verdict": None, "stufe": 0, "versuche_inhalt": 0,
        "versuche_infra": 0, "versuche_stale": 0, "versuche_kontingent": 0,
        "modell_wechsel": 0, "fingerprint_historie": [], "pruefer_override": [],
        "wechsel_vermerk": [], "effort_override": [], "bau_modell_override": None,
        "bau_cli_override": None, "bau_wahl_lage": None,
        "bau_wechsel_ausschluss": None, "pruefen_report": None,
        "eskalation_log": [], "abbruch_grund": None, "lauf_start_ts": None,
        "eskalation_aktiv": True, "letzte_quelle": "", "naechstes_ziel": "",
        "test_gate_ok": None, "test_output_tail": [], "main_root": None,
    }
    st.update(over)
    return st


def _abbruch_state(situation, **over):
    st = _bauwahl_state(abbruch_grund="Grund fuer den Test",
                        eskalation_log=[{"situation": situation,
                                         "fingerprint": "abc123abc123", "stufe": 1}])
    st.update(over)
    return st


def _wb3_state(**over):
    st = {
        "welle_id": "TEST-wb3-vorfeld", "set_id": "ticket-9010", "native": "claude",
        "vorfeld_tor_scharf": True, "vorfeld_block_grund": None,
        "plan_docs": [f"{VORHABEN}/bauplaene/PLAN_X.md"],
    }
    st.update(over)
    return st


def finding(verdict="NO-GO", **kw):
    f = dict(cli="opencode", model="openai/gpt-6.1-sol", adapter_exit=0,
             returncode=0, verdict=verdict, einwaende=["EINWAND: scripts/a.py:10 falsch | KLASSE: Kern"],
             einwand_klassen=[{"klasse": "Kern", "klasse_quelle": "pruefer"}], blockers=[],
             raw_output="", pruefblockade=[], bindend=True)
    f.update(kw)
    return f


def limit_report(*fs, **kw):
    f = finding(None, model="opencode-go/deepseek-v4.1-flash", adapter_exit=1,
                returncode=1, einwaende=[], einwand_klassen=[], stderr_tail="usage limit")
    return dict(exit_code=1, findings=[*fs, f], pruef_stufe="schwer", **kw)


def entscheid_und_abbruch(rep, capsys, log=None):
    st = _esk_state(eskalation_log=log or [])
    ent = es.entscheide(st, rep, "pruefung")
    gs = _abbruch_state(ent.situation.value, abbruch_grund=ent.grund, pruefen_report=rep)
    if log is not None:
        gs["eskalation_log"] = log
    gp.abbruch_node(gs)
    return ent, capsys.readouterr().err


def test_e3_liste_bis_abbruch(capsys):
    eintraege = [{"modell": "opencode/opencode-go/deepseek-v4.1-flash", "grund": "ausgefallen (Kontingent)"},
                {"modell": "opencode/openai/gpt-6.1-terra", "grund": "gleiche Familie wie opencode/openai/gpt-6.1-sol (openai)"}]
    ent, text = entscheid_und_abbruch(limit_report(keine_zweite_familie=eintraege), capsys)
    assert ent.situation is es.Situation.PRUEF_INFRA_LIMIT and ent.abbruch
    zeile = gc.zweite_familie_text(eintraege)
    assert zeile in ent.grund and zeile in text
    ohne, _ = entscheid_und_abbruch(limit_report(), capsys)
    assert "keine zweite Familie" not in ohne.grund


@pytest.mark.parametrize("rc", [0, 1])
def test_e4_nogo_verschwindet_nicht(capsys, rc):
    ent, text = entscheid_und_abbruch(limit_report(finding(returncode=rc)), capsys)
    erwartet = "Slot 0 opencode/openai/gpt-6.1-sol: NO-GO (Klasse Kern, bindend)"
    if rc:
        erwartet += " — Lauf unsauber, returncode 1"
    assert erwartet in ent.grund and erwartet in text
    assert ent.situation is es.Situation.PRUEF_INFRA_LIMIT and ent.abbruch
    assert "kein NO-GO" not in ent.grund + text
    assert "kein Inhalts-Fehler" not in ent.grund + text


@pytest.mark.parametrize("marker", [{"pruefblockade": ["PRUEFBLOCKADE: kein Schreibzugriff"]},
                                    {"abbruch_grund": "notbremse"}])
def test_e4_ausfall_ist_nicht_unparsbar(capsys, marker):
    _, text = entscheid_und_abbruch(limit_report(finding(None, **marker)), capsys)
    assert "Prüfer-Ausfall (" in text
    assert "UNPARSBAR" not in text
    if "pruefblockade" in marker:
        assert "Prüfer-Ausfall (PRUEFBLOCKADE: kein Schreibzugriff)" in text


def test_e4_fruehere_und_verworfene_urteile(capsys):
    # Beispiel 14: echter alter Checkpoint, noch ohne Einzelurteil-Feld.
    log = [{"situation": s, "stufe": 1} for s in (
        "PRUEF_UNPARSBAR", "PRUEF_UNPARSBAR", "PRUEF_NO_GO", "PRUEF_INFRA_LIMIT")]
    rep = limit_report(verworfene_befunde=[finding(None, model="openai/alt", einwaende=[])])
    _, text = entscheid_und_abbruch(rep, capsys, log)
    assert "Frühere Urteile dieses Laufs: 2× PRUEF_UNPARSBAR, 1× PRUEF_NO_GO" in text
    assert "opencode/openai/alt: UNPARSBAR (verworfener Versuch)" in text


def test_e4_alle_findings_und_kuerzung(capsys):
    fs = [finding(einwaende=[f"EINWAND: scripts/a.py:{i} falsch" for i in range(10)],
                  einwand_klassen=[{"klasse": "Ziel", "klasse_quelle": "pruefer"}] * 10),
          finding(model="openai/b", einwand_klassen=[]), finding("GO", model="openai/c", einwaende=[])]
    st = _abbruch_state("PRUEF_NO_GO", pruefen_report={"findings": fs, "pruef_stufe": "schwer"})
    gp.abbruch_node(st)
    text = capsys.readouterr().err
    zeile = next(z for z in text.splitlines() if "Urteile der Prüfer:" in z)
    assert "Klasse Ziel, bindend" in zeile
    assert "Klasse Kern, vom Prüfer nicht genannt, bindend" in zeile
    assert "Slot 2 opencode/openai/c: GO" in zeile
    assert "weitere, siehe Log" in text


@pytest.mark.parametrize("raw,rc,marker", [
    ("VERDIKT: NO-GO\nEINWAND: x", 0, {}), ("ohne Urteil", 0, {}),
    ("VERDIKT: GO", 0, {}), ("PRUEFBLOCKADE: kein Schreibzugriff", 0, {}),
    ("ohne Urteil", 1, {}), ("ohne Urteil", 0, {"abbruch_grund": "notbremse"}),
    ("ohne Urteil", 0, {"run_status": "abgebrochen"}),
])
def test_e4_kopplung_judge_exit(raw, rc, marker):
    f = gc._judge(dict(cli="opencode", model="test", adapter_exit=0,
                       returncode=rc, raw_output=raw, **marker))
    art = gc.urteil_art(f)
    code = gc.exit_verdict([f])
    assert (art == "NO-GO") == (code == gc.EX_NO_GO)
    # Der unveraenderliche Exit-Vertrag nutzt EX_UNPARSED auch fuer Torso/Blockade.
    # Die Inhaltsbilanz muss diese Ausfaelle trotzdem von echten Urteilen trennen.
    ausfall = f["pruefblockade"] or f["abbruch_grund"] or f["run_status"] == "abgebrochen" or rc != 0
    if ausfall:
        assert art is None
        assert code in (gc.EX_UNPARSED, gc.EX_RUN_ERROR)
    else:
        assert (art == "UNPARSBAR") == (code == gc.EX_UNPARSED)


def plan_finding(model, *einwaende):
    f = finding(model=model, einwaende=[e for e, k in einwaende],
                einwand_klassen=[{"klasse": k, "klasse_quelle": "pruefer"} for e, k in einwaende])
    return f


def plan_node(monkeypatch, *fs):
    rep = {"findings": list(fs), "pruef_stufe": "schwer"}
    result = SimpleNamespace(returncode=2, stdout=json.dumps(rep), stderr="")
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **kw: result)
    return gp.gegencheck_node(_wb3_state())


def test_e5_alle_bindenden_einwaende(monkeypatch):
    a = plan_finding("openai/gpt-6.1-terra", ("E1", "Kern"))
    b = plan_finding("claude-sonnet-5-5", ("E2", "Ziel"))
    b["cli"] = "claude"
    out = plan_node(monkeypatch, a, b)
    erwartet = "opencode/openai/gpt-6.1-terra — E1 [Klasse Kern] || claude/claude-sonnet-5-5 — E2 [Klasse Ziel]"
    assert erwartet in out["vorfeld_block_grund"]
    assert out["plan_gc_bindend"] == erwartet


def test_e5_fehlende_klasse_und_alter_bindend_wortlaut(monkeypatch):
    f = finding(model="m2", einwaende=[], einwand_klassen=[], blockers=["1. X falsch"])
    werte = gp._plan_gc_werte({"findings": [f]}, 2)
    assert werte["bindend"] == "opencode/m2 — 1. X falsch"
    assert werte["bindend_alle"] == ["opencode/m2 — 1. X falsch [Klasse Kern, vom Prüfer nicht genannt]"]
    out = plan_node(monkeypatch, f)
    assert "[Klasse Kern, vom Prüfer nicht genannt]" in out["vorfeld_block_grund"]


def test_e5_alle_klassen_und_bilanz(monkeypatch):
    a = plan_finding("A", ("E1", "Ziel"))
    b = plan_finding("B", ("E2", "Kern"))
    c = plan_finding("C", ("E3", "Lücke"))
    c["bindend"] = False
    out = plan_node(monkeypatch, a, b, c)
    assert out["plan_gc_verdikte"] == [
        "opencode/A: NO-GO [Klasse Ziel, bindend]",
        "opencode/B: NO-GO [Klasse Kern, bindend]",
        "opencode/C: NO-GO [Klasse Lücke, Bilanz (unter Schwelle)]"]
    assert "opencode/A — E1 [Klasse Ziel] || opencode/B — E2 [Klasse Kern]" in out["vorfeld_block_grund"]
    assert "Weitere NO-GO (nicht bindend): opencode/C — Klasse Lücke" in out["vorfeld_block_grund"]
    assert "E3" not in out["plan_gc_bindend"]


def test_e5_gemischtes_finding(monkeypatch):
    a = plan_finding("A", ("E1", "Kern"), ("E2", "Lücke"))
    out = plan_node(monkeypatch, a)
    assert out["plan_gc_bindend"] == "opencode/A — E1 [Klasse Kern]"
    assert "Weitere NO-GO (nicht bindend): opencode/A — E2 [Klasse Lücke]" in out["vorfeld_block_grund"]
    assert out["plan_gc_verdikte"] == [
        "opencode/A: NO-GO [Klasse Kern, bindend; Klasse Lücke, Bilanz (unter Schwelle)]"]


@pytest.mark.parametrize("art", ["NO-GO", "UNPARSBAR", "PRUEFBLOCKADE"])
def test_audit_historie_vor_und_nach_log_fortschreibung(monkeypatch, capsys, art):
    # Zwei echte Eskalations-Knoten; nur Modellwahl und Git-Testbeleg ersetzt.
    monkeypatch.setattr(gp, "_check_test_gate", lambda st: (True, ""))
    monkeypatch.setattr(es, "kandidaten", lambda *a, **kw: [])
    f = gc._judge(dict(cli="opencode", model="test", adapter_exit=0, returncode=0,
                       raw_output={"NO-GO": "VERDIKT: NO-GO",
                                   "UNPARSBAR": "ohne Urteil",
                                   "PRUEFBLOCKADE": "PRUEFBLOCKADE: kein Schreibzugriff"}[art]))
    rep = {"findings": [f], "exit_code": gc.exit_verdict([f])}
    st = _abbruch_state("PRUEF_INFRA_LIMIT", eskalation_log=[], letzte_quelle="pruefung",
                        build_returncode=0, test_returncode=0, pruefen_report=rep)
    st.update(gp.eskalation_node(st))
    prior = st["eskalation_log"][-1]
    if art == "PRUEFBLOCKADE":
        assert prior["situation"] == "PRUEF_NO_GO_UNBELEGT"
    st["pruefen_report"] = limit_report()
    st.update(gp.eskalation_node(st))
    grund = st["abbruch_grund"]
    gp.abbruch_node(st)
    text = capsys.readouterr().err
    if art == "PRUEFBLOCKADE":
        assert "Frühere Urteile dieses Laufs:" not in grund + text
    else:
        erwartet = "Frühere Urteile dieses Laufs: 1× " + (
            "PRUEF_NO_GO" if art == "NO-GO" else "PRUEF_UNPARSBAR")
        assert erwartet in grund and erwartet in text
        assert "kein NO-GO" not in grund + text
        assert "kein Inhalts-Fehler" not in grund + text


def test_audit_plan_nogo_mit_innerem_lauffehler(monkeypatch):
    f = plan_finding("A", ("E1", "Ziel"), ("E2", "Lücke"))
    f["returncode"] = 1
    out = plan_node(monkeypatch, f)
    assert out["plan_gc_bindend"] == "opencode/A — E1 [Klasse Ziel]"
    assert "Weitere NO-GO (nicht bindend): opencode/A — E2 [Klasse Lücke]" in out["vorfeld_block_grund"]
    assert out["plan_gc_verdikte"] == [
        "opencode/A: NO-GO [Klasse Ziel, bindend; Klasse Lücke, Bilanz (unter Schwelle)]"]


def test_audit_reiner_kontoausfall_abbruchtext_unveraendert(capsys):
    st = _abbruch_state("PRUEF_INFRA_LIMIT")
    gp.abbruch_node(st)
    vorher = capsys.readouterr().err
    st["pruefen_report"] = limit_report()
    gp.abbruch_node(st)
    nachher = capsys.readouterr().err
    # Bereits vor E4 druckte ein Bericht Rohtext und den anderen E3-Satz.
    erwartet = vorher.replace(gp.E3_KEIN_BEFUND_TEXT, gp.E3_KEIN_EINWAND_TEXT)
    erwartet = erwartet.replace("[ESKALATION-ABBRUCH] ",
        "[ESKALATION-ABBRUCH] Rohtext opencode / opencode-go/deepseek-v4.1-flash:\n\n"
        "[ESKALATION-ABBRUCH] ", 1)
    assert nachher == erwartet
    assert "Urteile der Prüfer:" not in nachher


@pytest.mark.parametrize("marker", [
    {"pruefblockade": ["PRUEFBLOCKADE: kein Schreibzugriff"]},
    {"abbruch_grund": "notbremse"}, {"run_status": "abgebrochen"}, {"returncode": 1}])
def test_audit_besonderer_ausfall_bleibt_sichtbar(capsys, marker):
    _, text = entscheid_und_abbruch(limit_report(finding(None, **marker)), capsys)
    assert "Urteile der Prüfer:" in text
    assert "Prüfer-Ausfall (" in text
    assert "UNPARSBAR" not in text


@pytest.mark.parametrize("faelle,arten,zaehlung", [
    ([("VERDIKT: NO-GO", 1, None)], ["NO-GO"], "1× PRUEF_NO_GO"),
    ([("VERDIKT: NO-GO", 0, None), ("ohne Urteil", 0, None)],
     ["NO-GO", "UNPARSBAR"], "1× PRUEF_NO_GO, 1× PRUEF_UNPARSBAR"),
    ([("ohne Urteil", 0, None), ("ohne Urteil", 0, None)],
     ["UNPARSBAR", "UNPARSBAR"], "2× PRUEF_UNPARSBAR"),
    ([("", 0, "empty")], [], None),
])
def test_r2_urteile_pro_finding_bis_kontoabbruch(monkeypatch, capsys, faelle, arten, zaehlung):
    # Echte Erzeugung, Verbuchung, Folgeentscheidung und Fehlerende; nur
    # externe Kandidaten-/Git-Nähte sind ersetzt. Keine Lage als Urteilsersatz.
    monkeypatch.setattr(gp, "_check_test_gate", lambda st: (True, ""))
    monkeypatch.setattr(es, "kandidaten", lambda *a, **kw: [])
    fs = [gc._judge(dict(cli="opencode", model="test-%d" % i, adapter_exit=0,
                        returncode=rc, raw_output=raw, run_status=status))
          for i, (raw, rc, status) in enumerate(faelle)]
    rep = {"findings": fs, "exit_code": gc.exit_verdict(fs)}
    st = _abbruch_state("PRUEF_INFRA_LIMIT", eskalation_log=[], letzte_quelle="pruefung",
                        build_returncode=0, test_returncode=0, pruefen_report=rep)
    st.update(gp.eskalation_node(st))
    assert st["eskalation_log"][-1]["pruef_urteil_arten"] == arten
    if faelle[0][2] == "empty":
        assert gc._ist_ersetzbar(fs[0])[0] is True
        assert gc.urteil_art(fs[0]) is None
        gp.abbruch_node(st)
        leer_text = capsys.readouterr().err
        urteile = next(z for z in leer_text.splitlines() if "Urteile der Prüfer:" in z)
        assert "UNPARSBAR" not in urteile
        assert "Prüfer-Ausfall (Leerlauf:" in leer_text
    st["pruefen_report"] = limit_report()
    st.update(gp.eskalation_node(st))
    grund = st["abbruch_grund"]
    gp.abbruch_node(st)
    text = capsys.readouterr().err
    if zaehlung is None:
        assert "Frühere Urteile dieses Laufs:" not in grund + text
    else:
        erwartet = "Frühere Urteile dieses Laufs: " + zaehlung
        assert erwartet in grund and erwartet in text
        assert "kein NO-GO" not in grund + text
        assert "kein Inhalts-Fehler" not in grund + text


def test_r2_audit_einwandtext_mit_zugehoeriger_klasse(capsys):
    a = plan_finding("A", ("E1: Kernfehler", "Kern"), ("E2: fehlendes Beispiel", "Lücke"))
    ent, text = entscheid_und_abbruch(limit_report(a), capsys)
    for ausgabe in (ent.grund, text):
        assert "E1: Kernfehler [Klasse Kern, bindend]" in ausgabe
        assert "E2: fehlendes Beispiel [Klasse Lücke, Bilanz (unter Schwelle)]" in ausgabe


@pytest.mark.parametrize("lage,arten,erwartet", [
    ("PRUEF_NO_GO", None, "1× PRUEF_NO_GO"),
    ("PRUEF_UNPARSBAR", None, "1× PRUEF_UNPARSBAR"),
    ("PRUEF_NO_GO_UNBELEGT", None, "1× PRUEF_NO_GO_UNBELEGT"),
    ("PRUEF_NO_GO_UNBELEGT", [], None),
    ("PRUEF_NO_GO_UNBELEGT", ["NO-GO"], "1× PRUEF_NO_GO"),
    ("PRUEF_INFRA_SONST", None, None),
    ("PRUEF_NO_GO", [], None),
    ("PRUEF_UNPARSBAR", [], None),
    ("PRUEF_NO_GO", ["UNPARSBAR", "UNPARSBAR"], "2× PRUEF_UNPARSBAR"),
    ("PRUEF_INFRA_SONST", ["NO-GO", "UNPARSBAR"], "1× PRUEF_NO_GO, 1× PRUEF_UNPARSBAR"),
])
def test_r3_checkpoint_urteile_bis_kontoabbruch(monkeypatch, capsys, lage, arten, erwartet):
    # Die Grenze ist ein gespeicherter Lauf aus aelterem Code. Entscheiden,
    # Fortschreiben des aktuellen Logs und Abbruch bleiben der echte Graphweg.
    monkeypatch.setattr(gp, "_check_test_gate", lambda st: (True, ""))
    vorher = {"situation": lage, "stufe": 1}
    if arten is not None:
        vorher["pruef_urteil_arten"] = arten
    st = _abbruch_state("PRUEF_INFRA_LIMIT", eskalation_log=[vorher],
                        letzte_quelle="pruefung", build_returncode=0,
                        test_returncode=0, pruefen_report=limit_report())
    st.update(gp.eskalation_node(st))
    assert st["eskalation_log"][-1]["pruef_urteil_arten"] == []
    gp.abbruch_node(st)
    text = capsys.readouterr().err
    if erwartet is None:
        assert "Frühere Urteile dieses Laufs:" not in st["abbruch_grund"] + text
    else:
        zeile = "Frühere Urteile dieses Laufs: " + erwartet
        assert zeile in st["abbruch_grund"] and zeile in text
        assert "kein NO-GO" not in st["abbruch_grund"] + text
        assert "kein Inhalts-Fehler" not in st["abbruch_grund"] + text


def test_r3_altes_no_go_im_entscheidungsgrund(capsys):
    ent, text = entscheid_und_abbruch(limit_report(), capsys,
                                    [{"situation": "PRUEF_NO_GO"}])
    assert "Frühere Urteile dieses Laufs: 1× PRUEF_NO_GO" in ent.grund
    assert "kein NO-GO" not in ent.grund + text
