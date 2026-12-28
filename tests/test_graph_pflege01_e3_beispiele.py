"""SYS-GRAPH-PFLEGE-01 E3 (Ticket #2222): Audit lesbar.

Beispiel 1: Abbruch am Audit nennt den Einwand wörtlich (stderr + Halt-Spur).
Beispiel 2: Auftrag der zweiten Audit-Runde (zwei `pruefen_node`-Aufrufe,
  Zähler wie nach dem Rücksprung) enthält Diff und Beispiel-Zeilen des Plans.
Beispiel 3: Ohne Beispiel-Block steht ausdrücklich „Beispiele: entfällt“.
Kein echter Prüfer-, Git- oder Netz-Lauf: `subprocess.run` ist ersetzt.
"""

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import gate_vorflug  # noqa: E402
import graph_prototype_w_graph2 as gp  # noqa: E402

BEISPIELE = ["1. Erstes Beispiel wörtlich.", "2. Zweites Beispiel wörtlich."]


def _git_ausgabe(cmd):
    """Inventar und Patch beschreiben dieselbe Datei, ohne Git-Aufruf."""
    if "--raw" in cmd and "--numstat" in cmd and "-z" in cmd:
        return ":100644 100644 1111111 2222222 M\0kern.py\0" + "1\t1\tkern.py\0"
    return ("diff --git a/kern.py b/kern.py\n"
            "--- a/kern.py\n+++ b/kern.py\n@@ -1 +1 @@\n-x = 1\n+DIFF-INHALT\n")


def _plan_text(mit_abnahme=True):
    ziffer = gate_vorflug._beispiel_ziffer("\n".join(BEISPIELE))
    zeilen = ["# Plan", "", "## E3 Audit lesbar", "", "### Beispiele zur Abnahme", ""]
    zeilen += BEISPIELE
    if mit_abnahme:
        zeilen += ["", "**Abnahme:** Hans 2026-11-14 · ok · Prüfziffer %s" % ziffer]
    return "\n".join(zeilen) + "\n"


def _finding(**kw):
    return {"cli": "c", "model": "m", "verdict": "NO-GO", **kw}


# ---------------------------------------------------------------- Beispiel 1
def test_einwand_zeilen_blockers_einwaende_und_rohtext():
    rep = {"findings": [
        _finding(blockers=["B1"], einwaende=["E1"]),
        _finding(raw_output="Die Aussage X ist falsch.\nVERDIKT: NO-GO"),
    ]}
    assert gp.e3_einwand_zeilen(rep) == ["B1", "E1", "Die Aussage X ist falsch."]


def test_einwand_zeilen_rohtext_zusaetzlich_zu_blockers():
    rep = {"findings": [_finding(
        blockers=["B1"],
        raw_output="Zusatz-Einwand nur im Rohtext.\nB1\nVERDIKT: NO-GO")]}
    zeilen = gp.e3_einwand_zeilen(rep)
    assert any("Zusatz-Einwand nur im Rohtext." in z for z in zeilen)
    assert "B1" in "\n".join(zeilen)
    # B1 steht im Rohtext schon -> nicht doppelt als eigener Eintrag
    assert "B1" not in zeilen
    # Blocker, der NICHT im Rohtext steht, bleibt als eigener Eintrag
    rep = {"findings": [_finding(blockers=["B2"], raw_output="Anderes.\nVERDIKT: NO-GO")]}
    assert gp.e3_einwand_zeilen(rep) == ["B2", "Anderes."]


def test_einwand_zeilen_typ_wachen():
    assert gp.e3_einwand_zeilen(None) == []
    assert gp.e3_einwand_zeilen({"findings": "x"}) == []
    rep = {"findings": ["kein dict", _finding(blockers=7, einwaende="text",
                                              raw_output=123)]}
    assert gp.e3_einwand_zeilen(rep) == []


def _abbruch(monkeypatch, report, capsys):
    spuren = []
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(gp, "_ist_test_welle", lambda *a, **k: False)
    monkeypatch.setattr(gp, "_halt_spur_schreiben",
                        lambda state, grund, substanz, anlass=None: spuren.append(substanz))
    state = {"welle_id": "W-X", "abbruch_grund": "Grenze max_audit_runden=3 erreicht",
             "pruefen_report": report}
    gp.abbruch_node(state)
    return capsys.readouterr().err, spuren


def test_beispiel_1_abbruch_nennt_einwand_wörtlich(monkeypatch, capsys):
    rep = {"findings": [_finding(raw_output="Zeile 7 ist falsch, weil Y.\nVERDIKT: NO-GO")]}
    err, spuren = _abbruch(monkeypatch, rep, capsys)
    assert "Zeile 7 ist falsch, weil Y." in err
    assert "Zeile 7 ist falsch, weil Y." in spuren[0]
    assert "(keine)" not in err


def test_abbruch_ohne_einwand_nennt_grund_und_rohtext_im_log(monkeypatch, capsys):
    rep = {"findings": [_finding(raw_output="VERDIKT: NO-GO")]}
    err, spuren = _abbruch(monkeypatch, rep, capsys)
    assert gp.E3_KEIN_EINWAND_TEXT in spuren[0]
    assert "Rohtext c / m:\nVERDIKT: NO-GO" in err


def test_abbruch_begrenzung_wird_benannt(monkeypatch, capsys):
    n = gp.E3_EINWAND_ZEILEN_MAX + 2
    rep = {"findings": [_finding(blockers=["b%d" % i for i in range(n)])]}
    err, spuren = _abbruch(monkeypatch, rep, capsys)
    assert "und 2 weitere, siehe Log" in spuren[0]
    assert "b%d" % (n - 1) not in spuren[0]
    assert "b%d" % (n - 1) in err                       # voll im Log


# ------------------------------------------------------- Beispiele 2 und 3
def _lauf_pruefen(monkeypatch, tmp_path, plan_text, runden=1):
    """pruefen_node `runden`-mal mit ersetztem subprocess; liefert die Aufträge
    je Runde, die der Prüfer gesehen hätte (Liste). Ab Runde 2 trägt der State
    den Zähler und den Befund, die der Graph nach dem Rücksprung führt."""
    if plan_text is not None:
        (tmp_path / "plan.md").write_text(plan_text, encoding="utf-8")
    prompt = tmp_path / "auftrag.md"
    prompt.write_text("AUFTRAG", encoding="utf-8")
    gesehen = []

    def fake_run(cmd, **kw):
        if cmd[0] == "git":
            # #5815: Git-Grenze liefert ohne text=True Bytes; Zusicherungen bleiben gleich.
            ausgabe = _git_ausgabe(cmd)
            if not kw.get("text"):
                return subprocess.CompletedProcess(cmd, 0, ausgabe.encode("utf-8"), b"")
            return subprocess.CompletedProcess(cmd, 0, ausgabe, "")
        gesehen.append(Path(cmd[cmd.index("--prompt-file") + 1]).read_text(
            encoding="utf-8"))
        return subprocess.CompletedProcess(cmd, 0, "{}", "")

    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(gp.subprocess, "run", fake_run)
    state = {"welle_id": "W-X", "native": "x", "prompt_file": str(prompt),
             "workspace_root": str(tmp_path),
             "plan_docs": ["plan.md"] if plan_text is not None else []}
    for runde in range(runden):
        if runde:
            state["audit_nogo_runden"] = runde
            state["pruefen_report"] = {"findings": [_finding(blockers=["B"])]}
        gp.pruefen_node(state)
    return gesehen


def test_beispiel_2_zweite_runde_enthaelt_diff_und_beispiele(monkeypatch, tmp_path):
    auftraege = _lauf_pruefen(monkeypatch, tmp_path, _plan_text(), runden=2)
    assert len(auftraege) == 2
    auftrag = auftraege[1]                           # die zweite Audit-Runde
    assert auftrag.startswith("AUFTRAG")
    assert "DIFF-INHALT" in auftrag
    for z in BEISPIELE:
        assert z in auftrag
    assert "(unter „## E3 Audit lesbar“)" in auftrag   # Zuordnung ohne Zeilenzahl
    assert "Zeile " not in auftrag.split("## Abgenommene Beispiele")[1]
    assert "Prüfziffer" in auftrag                  # Abnahme-Zeile wörtlich


def test_beispiel_3_ohne_block_steht_entfaellt(monkeypatch, tmp_path):
    auftrag = _lauf_pruefen(monkeypatch, tmp_path, "# Plan\n\nkein Block\n")[-1]
    assert "Beispiele: entfällt — kein Beispiel-Block im Plan-Papier." in auftrag
    assert "DIFF-INHALT" in auftrag


def test_ohne_plan_papier_steht_entfaellt(monkeypatch, tmp_path):
    auftrag = _lauf_pruefen(monkeypatch, tmp_path, None)[-1]
    assert "Beispiele: entfällt — kein Plan-Papier im Lauf gebunden." in auftrag


def test_entwurf_ohne_abnahme_wird_nicht_angehaengt(monkeypatch, tmp_path):
    auftrag = _lauf_pruefen(monkeypatch, tmp_path, _plan_text(mit_abnahme=False))[-1]
    assert "kein gültig abgenommener Beispiel-Block" in auftrag
    assert BEISPIELE[0] not in auftrag


def test_unlesbares_plan_papier_bricht_benannt_ab(tmp_path):
    state = {"workspace_root": str(tmp_path), "plan_docs": ["fehlt.md"]}
    with pytest.raises(RuntimeError, match="fehlt.md"):
        gp.e3_beispiele_block(state)


def test_grosser_diff_wird_im_log_benannt(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(gp, "E3_DIFF_GROSS_ZEICHEN", 5)
    _lauf_pruefen(monkeypatch, tmp_path, _plan_text())
    err = capsys.readouterr().err
    assert "ist gross" in err and "Zeichen" in err


# ------------------------------------------- Nachbesserung Runde 1 (Prüfung)
def test_go_rohtext_ist_kein_einwand():
    rep = {"findings": [
        _finding(verdict="GO", raw_output="Alles gut.\nVERDIKT: GO"),
        _finding(raw_output="Zeile 3 falsch.\nVERDIKT: NO-GO"),
    ]}
    assert gp.e3_einwand_zeilen(rep) == ["Zeile 3 falsch."]


def test_go_plus_leeres_nogo_nennt_grund(monkeypatch, capsys):
    rep = {"findings": [
        _finding(verdict="GO", raw_output="VERDIKT: GO"),
        _finding(raw_output="VERDIKT: NO-GO"),
    ]}
    err, spuren = _abbruch(monkeypatch, rep, capsys)
    assert gp.E3_KEIN_EINWAND_TEXT in spuren[0]
    assert "VERDIKT: GO" not in spuren[0]


def test_zuordnung_echte_feldform_etappe_fett(monkeypatch, tmp_path):
    ziffer = gate_vorflug._beispiel_ziffer("\n".join(BEISPIELE))
    plan = "\n".join([
        "# Plan", "", "### B3. C-Lücken: Urteil", "", "text", "",
        "### B4. Etappen im Detail (je Etappe Beispiele zur Abnahme)", "",
        "**E3 · Audit lesbar** (Ticket #2222; `muss`).", "Dateien: x", "",
        "**Beispiele zur Abnahme:**", *BEISPIELE, "",
        "**Abnahme:** Hans 2026-11-14 · ok · Prüfziffer %s" % ziffer, ""])
    auftrag = _lauf_pruefen(monkeypatch, tmp_path, plan)[-1]
    assert "unter „E3 · Audit lesbar“" in auftrag
    for z in BEISPIELE:
        assert z in auftrag


# ------------------------------------------------ Nachbesserung Runde 2 (H5)
@pytest.mark.parametrize("report", [None, {}, {"findings": []},
                                    {"findings": ["kein dict"]}])
def test_abbruch_ohne_audit_sagt_kein_pruef_befund(monkeypatch, capsys, report):
    err, spuren = _abbruch(monkeypatch, report, capsys)
    assert gp.E3_KEIN_BEFUND_TEXT in spuren[0]
    assert gp.E3_KEIN_EINWAND_TEXT not in spuren[0]
    assert "Rohtext" not in err


# ------------------------------------------------ Nachbesserung Runde 3 (H1/H2)
def _etappen_plan(*etappen):
    """Plan mit je einem abgenommenen Etappen-Block: (zeile, beispiele)."""
    zeilen = ["# Plan", ""]
    for kopf, beispiele in etappen:
        ziffer = gate_vorflug._beispiel_ziffer("\n".join(beispiele))
        zeilen += [kopf, "Dateien: x", "", "**Beispiele zur Abnahme:**",
                   *beispiele, "",
                   "**Abnahme:** Hans 2026-11-14 · ok · Prüfziffer %s" % ziffer, ""]
    return "\n".join(zeilen)


def _lauf_mit_welle(monkeypatch, tmp_path, plan, welle_id):
    (tmp_path / "plan.md").write_text(plan, encoding="utf-8")
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    state = {"welle_id": welle_id, "plan_docs": ["plan.md"],
             "workspace_root": str(tmp_path)}
    return gp.e3_beispiele_block(state)


def test_h1_fremde_etappe_wird_gefiltert(monkeypatch, tmp_path):
    plan = _etappen_plan(
        ("**E3 · Audit lesbar** (Ticket #2222; `muss`).", ["1. EIGEN-BEISPIEL."]),
        ("**E2 · Anderes** (Ticket #2220; `muss`).", ["1. FREMD-BEISPIEL."]))
    block = _lauf_mit_welle(monkeypatch, tmp_path, plan, "ticket-2222")
    assert "EIGEN-BEISPIEL" in block
    assert "FREMD-BEISPIEL" not in block
    assert "unter „E3 · Audit lesbar“" in block


def test_h1_nur_fremder_block_sagt_kein_beispiel_zugeordnet(monkeypatch, tmp_path):
    plan = _etappen_plan(
        ("**E2 · Anderes** (Ticket #2220; `muss`).", ["1. FREMD-BEISPIEL."]))
    block = _lauf_mit_welle(monkeypatch, tmp_path, plan, "ticket-2222")
    assert block.startswith("Beispiele: entfällt — dem geprüften Schritt ist "
                            "kein Beispiel zugeordnet")
    assert "E2 · Anderes" in block and "#2220" in block
    assert "FREMD-BEISPIEL" not in block


def test_h1_block_ohne_ticket_nennung_gilt_fuer_jeden_schritt(monkeypatch, tmp_path):
    plan = _etappen_plan(("**E1 · Ohne Nummer** (`muss`).", ["1. OFFEN-BEISPIEL."]))
    block = _lauf_mit_welle(monkeypatch, tmp_path, plan, "ticket-2222")
    assert "OFFEN-BEISPIEL" in block


def test_h1_welle_id_ohne_ticket_form_filtert_nicht(monkeypatch, tmp_path):
    plan = _etappen_plan(
        ("**E2 · Anderes** (Ticket #2220; `muss`).", ["1. FREMD-BEISPIEL."]))
    block = _lauf_mit_welle(monkeypatch, tmp_path, plan, "W-X")
    assert "FREMD-BEISPIEL" in block
    assert "keine Filterung" in block


def test_entfaellt_nennt_messgrundlage_in_allen_zweigen(monkeypatch, tmp_path):
    fremd = _etappen_plan(
        ("**E2 · Anderes** (Ticket #2220; `muss`).", ["1. FREMD-BEISPIEL."]))
    assert gp.E3_MESSSATZ_OHNE_BEISPIEL in _lauf_mit_welle(
        monkeypatch, tmp_path, fremd, "ticket-2222")
    assert gp.E3_MESSSATZ_OHNE_BEISPIEL in _lauf_mit_welle(
        monkeypatch, tmp_path, "# Plan\n\nkein Block\n", "ticket-2222")
    assert gp.E3_MESSSATZ_OHNE_BEISPIEL in gp.e3_beispiele_block({})
    assert gp.E3_MESSSATZ_OHNE_BEISPIEL in _lauf_mit_welle(
        monkeypatch, tmp_path, _plan_text(mit_abnahme=False), "ticket-2222")


def test_h2_parse_fehler_hat_eigenen_satz(monkeypatch, capsys):
    err, spuren = _abbruch(
        monkeypatch, {"parse_fehler": "Expecting value", "exit_code": 1}, capsys)
    assert gp.E3_PARSE_FEHLER_TEXT in spuren[0]
    assert gp.E3_KEIN_BEFUND_TEXT not in spuren[0]
