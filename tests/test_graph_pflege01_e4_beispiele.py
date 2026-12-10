"""SYS-GRAPH-PFLEGE-01 E4 (Ticket #2223), umgestellt mit #3187 W5: der Graph speichert
die Urteile je Station als Pruef-Kommentar am Ticket, beschreibt den Plan nicht und
bindet den Fingerabdruck der geprueften Fassung.

Die Beispiele 1-4 von E4 gelten mit dem neuen Speicherort weiter; Beispiel 5
(Formpruefung nach dem Schreiben) entfaellt, weil nichts mehr in den Plan geschrieben
wird. Pruefer und gh gefaelscht, kein Netz, kein Modell; Plan-Papiere nur in `tmp_path`.
"""
# Ticket #3187: Test-entfernt-Trailer im selben Commit melden die W5-Planzeilen-Tests ab.
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="importiert test_graph_prototype_w_graph2 und faehrt gegencheck_node mit echtem Plan-Fingerabdruck auf Dateien im Wegwerf-Ordner; eine Attrappe belegte die Bindung nicht",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

from _pruef_ticket import pruef_ticket_attrappe  # noqa: E402
from test_graph_prototype_w_graph2 import (  # noqa: E402
    _treue_bau_report, _wb2_state, _wb2_main, _wb2_worktree, _wb2_fp,
    _e2_go_stdout, FakeCompletedProcess, gp, WB2_PLAN_DOC,
)

import pruef_zeilen as pz  # noqa: E402

MARKE = "Füllstand: offen (Router misst am Stopp)"
PLAN = "# BAUPLAN X\n\nText.\n\n## Danach\n\nSchluss.\n"
# Zwei zaehlende Angriffs-Zeilen in der Befund-Form von `kontra.py`.
KONTRA_ROH = ("## KONTRA-BEFUND\n"
              "- Bauteil A → streichen — Beleg: a.py:1\n"
              "- Bauteil B → streichen — Beleg: b.py:2\n")


@pytest.fixture
def rig(tmp_path, monkeypatch):
    (tmp_path / "_runtime").mkdir(parents=True)
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    kommentare = pruef_ticket_attrappe(monkeypatch, gp)
    main, wt = _wb2_main(tmp_path), _wb2_worktree(tmp_path)
    plan = Path(wt) / WB2_PLAN_DOC
    plan.write_text(PLAN, encoding="utf-8", newline="")
    fp = _wb2_fp(wt)
    treue = _treue_bau_report(2)
    state = _wb2_state(main, wt, None, welle_id="W-E4-BSP")
    state.update({
        "freigegebener_plan_fp": None, "erwarteter_plan_fp": None, "native": "claude",
        "treue_geprueft_von": "2 von 2", "treue_report": treue,
        "treue_berichte": str(tmp_path / "_runtime" / "W-E4-BSP_treue_x.json"),
        "treue_ausfall_vermerk": None, "treue_vermerk": None,
        "kontra_report": {"auswertbar": 2, "angriffs_datei": "a.md", "gegencheck": {
            "findings": [{"cli": "opencode", "model": "m", "pruefung_id": "abc123abc123",
                          "run_status": "ok", "raw_output": KONTRA_ROH},
                         {"cli": "claude", "model": "m2", "pruefung_id": "abc123abc123",
                          "run_status": "run_error", "abbruch_grund": "test_ausfall"}]}},
        "kontra_angriffe": ["a", "b", "c"],
    })
    return SimpleNamespace(state=state, fp=fp, tmp=tmp_path, wt=Path(wt), plan=plan,
                           kommentare=kommentare)


def _gelesen(rig):
    return [pz.lies_kommentar(k["body"]) for k in rig.kommentare]


def _gc_stdout(verdikte=("NO-GO", "GO")):
    return json.dumps({
        "native": "claude", "exit_verdict": "GO", "router_lektuere_noetig": False,
        "findings": [
            {"cli": "opencode", "model": "m", "adapter_exit": 0, "returncode": 0,
             "verdict": verdikte[0], "blockers": [], "pruefung_id": "def456def456"},
            {"cli": "claude", "model": "m2", "adapter_exit": 0, "returncode": 0,
             "verdict": verdikte[1], "blockers": [], "pruefung_id": "def456def456"}]})


def _tor(rig, monkeypatch, stdout=None, **felder):
    if not rig.state.get("kontra_pruef_kommentar"):
        _vorstationen(rig, **felder)
    stdout = stdout or _e2_go_stdout()
    monkeypatch.setattr(
        gp.subprocess, "run",
        lambda cmd, *a, **kw: FakeCompletedProcess(
            0, stdout, "[gegencheck] Urteil gesichert: plan/_runtime/graph_laeufe/gc.log\n"))
    state = {**rig.state, **felder}
    return state, gp.gegencheck_node(state)


def _vorstationen(rig, **felder):
    """Kontra und Treue senden ihren Kommentar am Ende ihrer Station (#3187 W5),
    also vor dem Plan-Gegencheck."""
    for station in ("kontra", "treue"):
        _id, grund = gp._pruef_kommentar_station({**rig.state, **felder}, station, rig.fp)
        assert grund is None, grund
        rig.state[station + "_pruef_kommentar"] = _id


# --- Beispiel 1 ---------------------------------------------------------------

def test_beispiel_1_je_station_ein_kommentar_mit_allen_angaben(rig, monkeypatch):
    _vorstationen(rig)
    state, out = _tor(rig, monkeypatch, stdout=_gc_stdout())
    assert not out.get("freigabe_block_grund"), out.get("freigabe_block_grund")
    kontra, treue, gc = _gelesen(rig)
    assert [d["station"] for d in (kontra, treue, gc)] == ["kontra", "treue", "plan-gc"]
    assert kontra["urteile"] == [
        "Prüfer: opencode/m · Urteil: auswertbar=ja, Angriffs-Zeilen=2",
        "Prüfer: claude/m2 · Urteil: auswertbar=nein, Lauf-Status=run_error, Grund=test_ausfall"]
    assert all("geprüft von 2 von 2" in z for z in treue["urteile"])
    assert gc["urteile"] == ["Prüfer: opencode/m · Urteil: NO-GO",
                             "Prüfer: claude/m2 · Urteil: GO"]
    assert gc["pruefung"] == "def456def456"
    assert gc["fundstelle"] == "plan/_runtime/graph_laeufe/gc.log"
    assert treue["fundstelle"].endswith("W-E4-BSP_treue_x.json")
    assert gc["plan_pfade"][0][0] == WB2_PLAN_DOC
    assert rig.plan.read_text(encoding="utf-8") == PLAN


# --- Beispiel 2 ---------------------------------------------------------------

def test_beispiel_2_bau_freigabe_v_meldet_nicht_geaendert(rig, monkeypatch):
    state, out = _tor(rig, monkeypatch)
    assert out["freigegebener_plan_fp"] == rig.fp
    ok, grund = gp.pruefe_bau_freigabe({**state, **out})
    assert ok, grund


# --- Beispiel 3 ---------------------------------------------------------------

def test_beispiel_3_jede_aenderung_nach_der_bindung_reisst(rig, monkeypatch):
    state, out = _tor(rig, monkeypatch)
    zustand = {**state, **out}
    assert gp.pruefe_bau_freigabe(zustand)[0] is True
    rig.plan.write_text(PLAN + "\nNachtrag\n", encoding="utf-8", newline="")
    ok, grund = gp.pruefe_bau_freigabe(zustand)
    assert not ok and gp.PLAN_GEAENDERT_TEXT in grund


def test_beispiel_3_weicht_plan_nach_der_pruefung_ab_bindet_der_graph_nicht(rig, monkeypatch):
    echt = gp._plan_pruefwert
    zaehler = {"n": 0}

    def pruefwert(wurzel, docs):
        zaehler["n"] += 1
        if zaehler["n"] == 2:  # Wert nach den Pruef-Laeufen: Plan hat sich geaendert
            return "ab" * 32, "", list(docs)
        return echt(wurzel, docs)

    _vorstationen(rig)
    vorher = [dict(k) for k in rig.kommentare]
    monkeypatch.setattr(gp, "_plan_pruefwert", pruefwert)
    state, out = _tor(rig, monkeypatch)
    assert "Plan seit der Prüfung geändert" in out["freigabe_block_grund"]
    assert out.get("freigegebener_plan_fp") is None
    assert rig.kommentare == vorher, "Plan-GC hat trotz Abweichung gesendet"


# --- Beispiel 4 (Teil Marke) ---------------------------------------------------

def test_beispiel_4_offene_marke_in_jedem_kommentar(rig, monkeypatch):
    assert pz.FUELLSTAND_MARKE_PRAEFIX + pz.FUELLSTAND_OFFEN == MARKE
    _vorstationen(rig)
    _tor(rig, monkeypatch)
    assert len(rig.kommentare) == 3
    assert all(MARKE in k["body"].splitlines() for k in rig.kommentare)


def test_beispiel_4_mitgegebener_fuellstand_ersetzt_die_offene_marke(rig, monkeypatch):
    _vorstationen(rig, fuellstand="41 % (gemessen)")
    _tor(rig, monkeypatch, fuellstand="41 % (gemessen)")
    assert [d["fuellstand"] for d in _gelesen(rig)] == ["41 % (gemessen)"] * 3


# --- Einheiten: pruef_zeilen ----------------------------------------------------

def _kommentare(rig, state, laeufe, **mehr):
    mehr.setdefault("erwarteter_pruefwert", rig.fp)
    return pz.baue_kommentare(state, laeufe, wurzel=str(rig.wt), **mehr)


def test_einheit_nicht_gelaufene_station_bekommt_keinen_kommentar(rig):
    state = dict(rig.state)
    state.pop("kontra_report")
    state.pop("treue_report")
    assert _kommentare(rig, state, []) == []
    laeufe = [{"plan_doc": WB2_PLAN_DOC, "report": json.loads(_gc_stdout())}]
    ((station, text),) = _kommentare(rig, state, laeufe)
    assert station == "plan-gc"
    assert "Graph-Lauf: fehlt: Lauf-ID nicht lesbar" in text
    assert "Fundstelle: fehlt: kein Log-Pfad" in text


def test_einheit_plan_gc_urteile_je_papier(rig):
    state = dict(rig.state)
    state.pop("kontra_report")
    state.pop("treue_report")
    laeufe = [{"plan_doc": "anderes.md", "report": json.loads(_gc_stdout(("GO", "GO")))},
              {"plan_doc": WB2_PLAN_DOC, "report": json.loads(_gc_stdout(("NO-GO", "GO")))}]
    ((_station, text),) = _kommentare(rig, state, laeufe)
    urteile = pz.lies_kommentar(text)["urteile"]
    assert "Prüfer: opencode/m · Urteil: GO (anderes.md)" in urteile
    assert "Prüfer: opencode/m · Urteil: NO-GO (%s)" % WB2_PLAN_DOC in urteile


def test_einheit_lauf_id_und_log_aus_stdout_name(tmp_path):
    d = tmp_path / "graph_laeufe"
    d.mkdir()
    f = open(d / "W-X__20261117T101010-ab12.log", "w", encoding="utf-8")
    try:
        lauf, pfad = pz.lauf_aus_stdout(f)
    finally:
        f.close()
    assert lauf == "20261117T101010-ab12" and pfad.endswith("graph_laeufe/W-X__20261117T101010-ab12.log")
    assert pz.lauf_aus_stdout(sys.stdout) == (None, None)
    assert pz.lauf_aus_stdout(SimpleNamespace(name=None)) == (None, None)


def test_einheit_log_pfad_aus_stderr():
    assert pz.log_pfad_aus_stderr("x\n[gegencheck] Urteil gesichert: a/b.log\ny") == "a/b.log"
    assert pz.log_pfad_aus_stderr("nichts") is None and pz.log_pfad_aus_stderr(None) is None


# --- Fingerabdruck ueber gelesene Texte ---

def test_einheit_pruefwert_aus_texten_ist_plan_fingerprint_ueber_gelesene_fassungen(
        tmp_path):
    import plan_fingerprint as pfp
    d = tmp_path / "docs"
    d.mkdir()
    p1 = d / "a.md"
    p1.write_text("# A\n\ntext\r\n", encoding="utf-8", newline="")
    fp_platte, _grund, _anzeige = pfp.plan_fingerprint(str(tmp_path), ["docs/a.md"])
    assert fp_platte
    text = p1.read_text(encoding="utf-8")
    fp_gelesen, grund = pz.pruefwert_aus_texten(
        str(tmp_path), ["docs/a.md"], [text])
    assert grund == "" and fp_gelesen == fp_platte
    # Fassung mit Nachtrag: anderer Wert — genau die Abweichung, die (v) reisst
    fp_neu, _g2 = pz.pruefwert_aus_texten(
        str(tmp_path), ["docs/a.md"], [text + "\nNachtrag\n"])
    assert fp_neu != fp_platte
    # Fail-closed wie der Platten-Weg: Root-Ausbruch wird mit Grund abgelehnt
    fp_x, grund_x = pz.pruefwert_aus_texten(str(tmp_path), ["../a.md"], [text])
    assert fp_x is None and "Root-Ausbruch" in grund_x


def test_einheit_treue_kommentar_nennt_motor_urteil_oder_fehlt_sichtbar(rig):
    state = dict(rig.state, kontra_report=None, treue_report={
        "geprueft_von": "2 von 2", "pruefer": [
            {"platz": 0, "cli": "opencode", "model": "m", "auswertbar": True,
             "verdikt_motor_nur_anzeige": "NO-GO", "raw_output": "Lücke X"},
            {"platz": 1, "cli": "claude", "model": "m2", "auswertbar": False,
             "abbruch_grund": "test_ausfall"},
        ]})
    ((_station, text),) = _kommentare(rig, state, [])
    daten = pz.lies_kommentar(text)
    assert daten["urteile"] == [
        "Prüfer: opencode/m · Urteil: NO-GO; geprüft von 2 von 2",
        "Prüfer: claude/m2 · Urteil: fehlt: kein Einzel-Urteil im Zustand; geprüft von 2 von 2"]
    assert daten["einwaende"] == ["> · opencode/m:", "> · Lücke X",
                                  "> · claude/m2 — Ausfall: test_ausfall"]


def test_einheit_abweichende_fassung_ist_ein_fehler(rig):
    with pytest.raises(pz.PruefZeilenFehler) as excinfo:
        _kommentare(rig, dict(rig.state), [], erwarteter_pruefwert="ff" * 32)
    assert "gelesene Plan-Fassung entspricht nicht dem gebundenen Prüfwert" in str(excinfo.value)
