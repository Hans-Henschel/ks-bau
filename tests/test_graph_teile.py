"""SYS-GRAPH-PFLEGE-01 E1: Stations-Tafel `scripts/graph_teile.py` (reine Daten)."""
import ast
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import graph_teile as gt  # noqa: E402

VOLL = {"plan_auftrag": "auftrag.md", "plan_doc": ["plan.md"], "native": "claude",
        "konzept_doc": "keins", "hauptplan_doc": "plan.md", "build_cli": "opencode",
        "build_model": "m", "build_task_file": "t.md", "build_out_dir": "out",
        "test_path": "tests", "prompt_file": "p.md"}


@pytest.mark.parametrize("station,einstieg,ende_vor", [
    ("plan", "plandoc_node", "kontra_node"),
    ("kontra", "kontra_node", "treue_node"),
    ("treue", "treue_node", "gegencheck_node"),
    ("gegencheck", "gegencheck_node", "build_node"),
    ("bau", "build_node", "test_node"),
    ("test", "test_node", "pruefen_node"),
    ("pruefung", "pruefen_node", "abschluss_node"),
    ("landung", "abschluss_node", None),
])
def test_je_station_einstieg_und_ende(station, einstieg, ende_vor):
    angaben = VOLL if station == "plan" else VOLL | {"plan_auftrag": None}
    teil = gt.teil_pruefen(station, station, angaben)
    assert teil["einstieg"] == einstieg
    assert teil["ende_vor"] == ende_vor
    assert teil["laeuft"] == [station]


def test_voll_lauf_ohne_angabe():
    teil = gt.teil_pruefen(None, None, {k: v for k, v in VOLL.items()
                                        if k != "plan_auftrag"})
    assert (teil["von"], teil["bis"]) == ("plan", "landung")
    assert teil["laeuft"] == list(gt.STATIONEN[1:])
    # plan ohne Auftrag laeuft auch im Voll-Lauf nicht und gilt nicht als ausgelassen.
    assert teil["ausgelassen"] == [] and teil["ende_vor"] is None


def test_meldung_beispiel_5():
    teil = gt.teil_pruefen("bau", "pruefung", VOLL | {"plan_auftrag": None})
    assert teil["meldung"] == (
        "[TEIL] von bau bis pruefung — läuft: bau, test, pruefung — ausgelassen: "
        "plan (nur Bauplatz-Prüfung lief), kontra, treue, gegencheck, landung")
    assert teil["ausgelassen_text"] == (
        "plan (nur Bauplatz-Prüfung lief), kontra, treue, gegencheck, landung")


def test_plan_mit_auftrag_laeuft():
    teil = gt.teil_pruefen("plan", "kontra", VOLL)
    assert teil["laeuft"] == ["plan", "kontra"]
    assert teil["einstieg"] == "plandoc_node"


@pytest.mark.parametrize("von,bis,angaben,text", [
    ("baustelle", None, VOLL, "unbekannte Station 'baustelle'"),
    (None, "ende", VOLL, "unbekannte Station 'ende'"),
    ("pruefung", "bau", VOLL, "--von pruefung liegt hinter --bis bau"),
    ("kontra", None, VOLL, "--plan-auftrag mit --von kontra"),
    (None, "plan", VOLL | {"plan_auftrag": None}, "--bis plan ohne --plan-auftrag"),
    ("bau", "bau", VOLL | {"plan_auftrag": None, "build_task_file": None},
     "Station bau braucht --build-task-file"),
    ("treue", "treue", VOLL | {"plan_auftrag": None, "konzept_doc": "  "},
     "Station treue braucht --konzept-doc"),
    ("gegencheck", "gegencheck", VOLL | {"plan_auftrag": None, "plan_doc": []},
     "Station gegencheck braucht --plan-doc"),
    ("pruefung", "pruefung", VOLL | {"plan_auftrag": None, "native": None},
     "Station pruefung braucht --native"),
])
def test_abbruch_vor_dem_lauf(von, bis, angaben, text):
    with pytest.raises(gt.TeilFehler) as exc:
        gt.teil_pruefen(von, bis, angaben)
    assert text in str(exc.value)


def test_schalter_name_fuer_den_graphen():
    with pytest.raises(gt.TeilFehler, match="--plan-docs"):
        gt.teil_pruefen("kontra", "kontra", VOLL | {"plan_auftrag": None, "plan_doc": None},
                        schalter={"plan_doc": "--plan-docs"})


def test_ohne_angaben_keine_mitgabe_pruefung():
    assert gt.teil_pruefen("bau", "bau")["laeuft"] == ["bau"]


def test_station_lief_und_knoten():
    assert gt.station_lief(None, "bau") is True
    assert gt.station_lief({"laeuft": ["test"]}, "bau") is False
    assert gt.station_knoten("commit_node") == "bau"
    assert gt.station_knoten("eskalation_node") is None


def test_tafel_importiert_nichts_aus_dem_graphen():
    quelle = Path(gt.__file__).read_text(encoding="utf-8")
    baum = ast.parse(quelle)
    namen = {a.name for n in ast.walk(baum) if isinstance(n, ast.Import) for a in n.names}
    namen |= {n.module for n in ast.walk(baum) if isinstance(n, ast.ImportFrom)}
    assert not any("graph_prototype" in (m or "") for m in namen)
    assert "Unter-Ticket" not in quelle and "Einzel-Welle" not in quelle


def test_plan_braucht_bau_modell_fuer_plandoc():
    # Audit R1 (B): plandoc_node ruft build.py mit --cli/--model.
    with pytest.raises(gt.TeilFehler, match="Station plan braucht --build-model"):
        gt.teil_pruefen("plan", "plan", VOLL | {"build_model": None})


def test_e8_beispiel_5_direkter_graph_bleibt_ohne_modell_optional():
    angaben = VOLL | {"plan_auftrag": None}
    assert gt.teil_pruefen("treue", "treue", angaben)["laeuft"] == ["treue"]
    assert "--plan-modell" in gt.plan_modell_fehler(angaben, pruefung_laeuft=True)


@pytest.mark.parametrize("plan_modell,fehler", [
    ("A", None),
    ("B", "--plan-modell widerspricht dem Schreib-Modell bei --plan-auftrag."),
])
def test_e8_plan_auftrag_prueft_schreibmodell_statt_bau_override(plan_modell, fehler):
    angaben = VOLL | {"build_model": "A", "bau_modell_override": "B",
                      "plan_modell": plan_modell}
    assert gt.plan_modell_fehler(angaben) == fehler


def test_e8_plan_auftrag_nutzt_tatsaechliches_plandoc_schreibmodell():
    angaben = VOLL | {"build_model": "A", "bau_modell_override": "B",
                      "plandoc_schreibmodell": "C", "plan_modell": "C"}
    assert gt.plan_modell_fehler(angaben) is None
    assert gt.plan_modell_fehler(angaben | {"plan_modell": "A"}) == (
        "--plan-modell widerspricht dem Schreib-Modell bei --plan-auftrag.")


def test_pruefung_braucht_plan_papier_und_bau_modell():
    """#5342: `_audit_start()` in scripts/gegencheck.py verlangt Bau-Modell und
    Plan-Papier; die Station `pruefung` muss beides in der Tafel fuehren."""
    angaben = {k: v for k, v in VOLL.items() if k != "plan_auftrag"}
    for feld, schalter in (("plan_doc", "--plan-doc"),
                           ("build_model", "--build-model")):
        with pytest.raises(gt.TeilFehler) as exc:
            gt.teil_pruefen("pruefung", "pruefung", angaben | {feld: None})
        assert "Station pruefung" in str(exc.value), str(exc.value)
        assert schalter in str(exc.value), str(exc.value)


def test_e8_modell_transport_teil_angaben_mit_bau_override():
    import graph_prototype_w_graph2 as gp
    import graph_starter as gs
    state = VOLL | {"plan_docs": ["plan.md"], "plan_modell": "autor",
                    "plan_modell_grund": None, "build_model": "autor",
                    "bau_modell_override": "bau"}
    # Das Bau-Override aendert nicht das Schreibmodell des Plan-Knotens.
    angaben = gp._teil_angaben(state)
    assert gt.teil_pruefen("plan", "kontra", angaben)["laeuft"] == ["plan", "kontra"]
    args = gs.build_parser().parse_args([
        "--plan-modell", "keins", "--plan-modell-grund", "Autor unbekannt"])
    args.welle_id = args.set_id = "ticket-42"
    cmd = gs._graph_kommando(args)
    aus_cmd = gs._teil_angaben_aus_argumenten(cmd)
    assert aus_cmd["plan_modell"] == "keins"
    assert aus_cmd["plan_modell_grund"] == "Autor unbekannt"
