"""Abgenommene Beispiele 1-6 (W-GRAPH-FREIGABE-TOR-1): Freigabe-Tor am Ende der Plan-Prüfung.

Kette Treue-Knoten (Prüf-Report gemockt) -> Freigabe-Tor (`gegencheck_node`, Gegencheck gemockt).
Keine echten Prozesse, kein Netz, keine Modell-Aufrufe. Beispiele 1-3: das Tor lässt durch (frei),
Beispiele 4-6 und die Zusatz-Pflicht: das Tor hält (Halt, fail-closed).
"""
# SYS-GRAPH-PFLEGE-01 (Ticket #1035): Freigabe-Bedingung "Kontra im Faden" entfaellt.
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="importiert test_graph_prototype_w_graph2 und faehrt den echten Graph mit Checkpoint-DB und git im Wegwerf-Ordner; die Beispiele pruefen genau diese Prozessgrenze, eine Attrappe wuerde sie nicht belegen",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)

from _pruef_ticket import pruef_ticket_attrappe
from test_graph_prototype_w_graph2 import (
    _treue_bau_report, _wb2_state, _wb2_main, _wb2_worktree, _wb2_fp,
    _e2_go_stdout, FakeCompletedProcess, gp,
)

# kontra ruft beim ersten Import git (wurzeln.arbeitsbaum); vor dem Patch von gp.subprocess.run laden,
# sonst wirft die Attrappe im ersten treue_node-Aufruf (nur in Einzel-Läufen rot).
import kontra  # noqa: F401,E402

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
    import kontra  # noqa: F401
    yield

WELLE = "W-FREIGABE-BSP"
ZIEL_KARTE_KLEIN = ("# BAUPLAN\n\n## Ziel-Karte\n"
                    "entfällt, Stufe klein, weil Einzel-Welle ohne Konzept\n")


def _treue_report(n, ereignis_platz0=None):
    report = _treue_bau_report(n)
    if ereignis_platz0 is not None:
        report["pruefer"][0]["abbruch_grund"] = ereignis_platz0
    return report


@pytest.fixture
def rig(tmp_path, monkeypatch):
    """Produktive Welle, Kontra gelaufen, Plan-Gegencheck 2 von 2 ohne NO-GO (Vorbedingung aller Beispiele)."""
    (tmp_path / "_runtime").mkdir(parents=True)
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    main, wt = _wb2_main(tmp_path), _wb2_worktree(tmp_path)
    fp = _wb2_fp(wt)
    pruef_ticket_attrappe(monkeypatch, gp)
    state = _wb2_state(main, wt, None, welle_id=WELLE)
    state.update({"freigegebener_plan_fp": None, "erwarteter_plan_fp": None,
                  "native": "claude",
                  "treue_geprueft_von": None, "treue_ausfall_vermerk": None,
                  "treue_vermerk": None})
    return SimpleNamespace(state=state, fp=fp, tmp=tmp_path, wt=Path(wt))


def _kette(rig, monkeypatch, treue_antworten, plan_gc_stdout=None):
    """Treue-Knoten mit gemocktem Prüf-Report, dann das Tor; liefert (Zustand nach Treue, Tor-Ausgabe)."""
    treue_aufrufe = []

    def runner(cmd, *a, **kw):
        namen = [str(c) for c in cmd]
        if str(gp.KONTRA_SCRIPT) in namen and "treue" in namen:
            rc, report = treue_antworten[len(treue_aufrufe)]
            treue_aufrufe.append(rc)
            return FakeCompletedProcess(rc, json.dumps(report))
        if str(gp.GEGENCHECK_SCRIPT) in namen:
            return FakeCompletedProcess(0, plan_gc_stdout or _e2_go_stdout())
        raise AssertionError("unerwarteter Prozess: %s" % namen)

    monkeypatch.setattr(gp.subprocess, "run", runner)
    nach_treue = {**rig.state, **gp.treue_node(rig.state)}
    assert not nach_treue.get("vorfeld_block_grund"), nach_treue.get("vorfeld_block_grund")
    out = gp.gegencheck_node(nach_treue)
    return nach_treue, out, treue_aufrufe


def _tor(rig, monkeypatch, plan_gc_stdout=None, **felder):
    """Nur das Tor, mit vorgegebenem Lauf-Stand (Zustand von Hand oder aus altem Lauf)."""
    monkeypatch.setattr(
        gp.subprocess, "run",
        lambda cmd, *a, **kw: FakeCompletedProcess(0, plan_gc_stdout or _e2_go_stdout()))
    state = {**rig.state, **felder}
    return state, gp.gegencheck_node(state)


def _ist_frei(state, out, fp):
    assert out.get("freigabe_block_grund") is None, out.get("freigabe_block_grund")
    assert out.get("vorfeld_block_grund") is None
    # #3187 W5: der Plan bleibt unveraendert; gebunden ist der Wert der Platte.
    on_disk = gp._plan_pruefwert(state["workspace_root"], state["plan_docs"])[0]
    assert out["freigegebener_plan_fp"] == out["erwarteter_plan_fp"] == on_disk
    assert gp.route_nach_gegencheck({**state, **out}) != gp.END


def _ist_halt(state, out, *anker):
    grund = out.get("freigabe_block_grund")
    assert grund, "kein Halt: %r" % (out,)
    for a in anker:
        assert a in grund, "%r fehlt in: %s" % (a, grund)
    assert out.get("freigegebener_plan_fp") is None
    assert gp.route_nach_gegencheck({**state, **out}) == gp.END


# --- Beispiel 1-3: frei -------------------------------------------------------

def test_beispiel_01_nebenmeldung_eines_fertigen_pruefers_ist_frei(rig, monkeypatch, capsys):
    nach_treue, out, aufrufe = _kette(
        rig, monkeypatch, [(0, _treue_report(2, "claude_unbekanntes_ereignis"))])
    assert aufrufe == [0] and nach_treue["treue_geprueft_von"] == "2 von 2"
    assert "claude_unbekanntes_ereignis" in nach_treue["treue_ausfall_vermerk"]
    _ist_frei(nach_treue, out, rig.fp)
    # Der Vermerk steht weiter im Log und im Lauf-Stand.
    assert "claude_unbekanntes_ereignis" in capsys.readouterr().err
    assert "claude_unbekanntes_ereignis" in nach_treue["treue_ausfall_vermerk"]


def test_beispiel_02_wiederholung_heilt_ist_frei_vermerk_bleibt(rig, monkeypatch):
    nach_treue, out, aufrufe = _kette(
        rig, monkeypatch, [(2, _treue_report(1)), (0, _treue_report(2))])
    assert aufrufe == [2, 0] and nach_treue["treue_geprueft_von"] == "2 von 2"
    _ist_frei(nach_treue, out, rig.fp)
    # Der Vermerk mit "Prompt is too long" bleibt im Lauf-Stand und im Bericht.
    assert "Prompt is too long" in nach_treue["treue_ausfall_vermerk"]
    gespeichert = Path(nach_treue["treue_berichte"]).read_text(encoding="utf-8")
    assert "Prompt is too long" in gespeichert


def test_beispiel_03_treue_entfaellt_stufe_klein_ist_frei(rig, monkeypatch):
    haupt = rig.tmp / "hauptplan_klein.md"
    haupt.write_text(ZIEL_KARTE_KLEIN, encoding="utf-8")
    rig.state.update({"konzept_doc": "keins", "hauptplan_doc": str(haupt)})
    # Kein Treue-Prozess darf laufen: leere Antwortliste -> IndexError, falls doch.
    nach_treue, out, aufrufe = _kette(rig, monkeypatch, [])
    assert aufrufe == []
    assert nach_treue["treue_geprueft_von"] is None
    assert "Treue-Prüfung entfällt, Stufe klein" in nach_treue["treue_vermerk"]
    # Treue-Stand leer, Entfällt-Grund gesetzt (Feldname laut Bauplan).
    assert nach_treue.get("treue_entfaellt_grund")
    _ist_frei(nach_treue, out, rig.fp)


# --- Beispiel 4-6: Halt -------------------------------------------------------

def test_beispiel_04_offener_ausfall_ohne_spaetere_pruefung_haelt(rig, monkeypatch):
    nach_treue, out, aufrufe = _kette(
        rig, monkeypatch, [(2, _treue_report(1)), (2, _treue_report(1))])
    assert aufrufe == [2, 2] and nach_treue["treue_geprueft_von"] == "1 von 2"
    assert nach_treue["treue_ausfall_vermerk"]
    _ist_halt(nach_treue, out, "Treue-Ausfall-Vermerk", "Treue nicht 2 von 2")


def test_e8_beispiel_7_treue_1_von_2_gibt_nicht_frei(rig, monkeypatch):
    # Selbst ohne Ausfall-Vermerk bleibt die Zaehlschranke eigenstaendig wirksam.
    state, out = _tor(rig, monkeypatch, treue_geprueft_von="1 von 2",
                      treue_ausfall_vermerk=None, treue_entfaellt_grund=None)
    _ist_halt(state, out, "Treue nicht 2 von 2 (Stand: '1 von 2')")
    assert out.get("freigegebener_plan_fp") is None
    assert out.get("erwarteter_plan_fp") is None


def test_beispiel_05_stand_unbekannt_haelt(rig, monkeypatch):
    state, out = _tor(rig, monkeypatch, treue_geprueft_von=None,
                      treue_ausfall_vermerk=None, treue_entfaellt_grund=None)
    _ist_halt(state, out, "Treue nicht 2 von 2 (Stand: None)")


def test_beispiel_06_vermerk_ohne_ueberholt_merker_haelt(rig, monkeypatch):
    state, out = _tor(rig, monkeypatch, treue_geprueft_von="2 von 2",
                      treue_ausfall_vermerk="2026-10-24 · ticket-9001 · W-PROFIL · A · Werkzeug aus")
    assert "treue_ausfall_ueberholt" not in state
    _ist_halt(state, out, "Treue-Ausfall-Vermerk")
    # Auch ein ausdrücklich fehlender oder falscher Merker ändert nichts (fail-closed).
    for merker in (None, False, "ja"):
        s2, o2 = _tor(rig, monkeypatch, treue_geprueft_von="2 von 2",
                      treue_ausfall_vermerk="Platz 1: x", treue_ausfall_ueberholt=merker)
        _ist_halt(s2, o2, "Treue-Ausfall-Vermerk")


# --- Zusatz-Pflicht: Entfällt-Grund hebt nur Bedingung (d) auf ----------------

def test_zusatz_entfaellt_grund_ohne_vollen_plan_gegencheck_haelt(rig, monkeypatch):
    nur_einer = json.loads(_e2_go_stdout())
    nur_einer["findings"] = nur_einer["findings"][:1]
    state, out = _tor(rig, monkeypatch, plan_gc_stdout=json.dumps(nur_einer),
                      treue_geprueft_von=None,
                      treue_entfaellt_grund="Treue-Prüfung entfällt, Stufe klein — x")
    _ist_halt(state, out, "Plan-GC nicht 2 von 2")
