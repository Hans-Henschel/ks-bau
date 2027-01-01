"""#5852: echte pytest-Testgrenzen und echte SQLite-Halte, ohne Kindprozess.

V5: Lastprobe sind die beauftragten parallelen pytest-Aufrufe, nicht xdist.
"""
from types import ModuleType
import sys

import pytest

pytest_plugins = ["pytester"]

def _plugin():
    # Auch ohne die neue Fixture laufen die Beispiele: Verify RED muss den
    # gemeinsamen Speicher zeigen, nicht an einem fehlenden Namen scheitern.
    plugin = ModuleType("checkpoint_test_plugin")

    @pytest.fixture(autouse=True)
    def _a_monkeypatch_vor_checkpoint(monkeypatch):
        """Wie andere autouse-Fixtures der echten conftest: zuerst monkeypatch."""

    plugin._a_monkeypatch_vor_checkpoint = _a_monkeypatch_vor_checkpoint
    conftest = sys.modules["conftest"]
    plugin.monkeypatch = conftest.monkeypatch
    # Alles, was die echte monkeypatch-Fixture vor sich aufbaut.
    for name in ("_rot_tor_isoliert", "_build_rohausgabe_isoliert", "_e9_altwelt_eingaben",
                 "_e3_auftrag_mit_diff_hermetisch", "_spuren_umgebung_je_test",
                 "_isolate_sys_path", "_isolate_process_wide_profile_slots", "_papier_ort_repo_vorgabe"):
        setattr(plugin, name, getattr(conftest, name))
    fixture = vars(conftest).get("_graph_checkpoint_je_test")
    if fixture is not None:
        plugin._graph_checkpoint_je_test = fixture
    return plugin


def _lauf(pytester, tests, anzahl=2):
    import graph_prototype_w_graph2 as gp

    # Dateisystem-Grenze: auch ohne Fixture schreibt RED nur in die Testwelt.
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(gp, "REPO_ROOT", pytester.path)
        patch.setattr(gp, "CHECKPOINT_DB_VORGABE", gp._wurzeln.runtime_pfad(
            gp.REPO_ROOT, "graph_checkpoints.sqlite"))
        pytester.makepyfile("""
import graph_prototype_w_graph2 as gp
from pathlib import Path
import json

MERKER = Path(__file__).with_name("gesehen.json")
""" + tests)
        ausgangswert = gp.CHECKPOINT_DB_VORGABE
        result = pytester.runpytest_inprocess("-q", "--durations=10", plugins=[_plugin()])
        result.assert_outcomes(passed=anzahl)
        assert gp.CHECKPOINT_DB_VORGABE == ausgangswert, "produktive Vorgabe nicht wiederhergestellt"


def test_vorgabe_ist_je_test_eigen(pytester):
    """Zwei echte Test-Scopes duerfen nicht dieselbe Vorgabe erhalten."""
    _lauf(pytester, """
def test_erster():
    pfad = Path(gp._checkpoint_db_pfad())
    assert pfad.is_relative_to(Path(gp.REPO_ROOT) / "_runtime")
    MERKER.write_text(json.dumps(str(pfad)), encoding="utf-8")


def test_zweiter():
    vorher = Path(json.loads(MERKER.read_text(encoding="utf-8")))
    aktuell = Path(gp._checkpoint_db_pfad())
    assert aktuell != vorher, "zwei Tests teilen die Checkpoint-Vorgabe"
    assert not vorher.parent.exists(), "Testordner wurde nicht aufgeraeumt"
    explizit = aktuell.parent / "explizit.sqlite"
    assert gp._checkpoint_db_pfad(str(explizit)) == str(explizit.resolve())
""")


def test_eigene_umlenkung_schaltet_die_trennung_nicht_ab(pytester):
    """Ein Test-eigener Patch darf die folgenden Test-Scopes nicht vergiften."""
    _lauf(pytester, """
def test_erster(monkeypatch):
    eigener_pfad = Path(gp.REPO_ROOT) / "_runtime" / "eigener.sqlite"
    monkeypatch.setattr(gp, "CHECKPOINT_DB_VORGABE", eigener_pfad)
    assert Path(gp._checkpoint_db_pfad()) == eigener_pfad.resolve()


def test_zweiter():
    pfad = Path(gp._checkpoint_db_pfad())
    assert pfad.parent.exists(), "zweiter Test hat keinen eigenen Ordner"
    MERKER.write_text(json.dumps(str(pfad)), encoding="utf-8")


def test_dritter():
    vorher = Path(json.loads(MERKER.read_text(encoding="utf-8")))
    aktuell = Path(gp._checkpoint_db_pfad())
    assert aktuell != vorher, "Folgetests teilen nach eigener Umlenkung den Speicher"
    assert aktuell.parent.exists()
    assert not vorher.parent.exists(), "voriger Testordner blieb liegen"
""", anzahl=3)


def test_ersetztes_rmtree_stoert_das_aufraeumen_nicht(pytester):
    """Der echte Fixture-Abbau bleibt von einer werfenden Test-Attrappe frei."""
    _lauf(pytester, """
import shutil


def test_erster(monkeypatch):
    pfad = Path(gp._checkpoint_db_pfad())
    assert pfad.parent.exists()
    MERKER.write_text(json.dumps(str(pfad)), encoding="utf-8")

    def kaputt(*args, **kwargs):
        raise AssertionError("rmtree-Attrappe darf den Fixture-Abbau nicht erreichen")

    monkeypatch.setattr(shutil, "rmtree", kaputt)


def test_zweiter():
    vorher = Path(json.loads(MERKER.read_text(encoding="utf-8")))
    assert not vorher.parent.exists(), "Ordner trotz ersetztem rmtree nicht entfernt"
""")


def test_fremder_halt_stoert_nicht(pytester):
    """Ein echter gespeicherter Halt bleibt fuer den naechsten Test unsichtbar."""
    _lauf(pytester, """
CONFIG = {"configurable": {"thread_id": "TEST-bauwahl-normal"}}


def test_halt_liegenlassen():
    compiled = gp.build_graph()
    try:
        compiled.invoke({"welle_id": "TEST-bauwahl-normal"}, CONFIG,
                        interrupt_before=["plan_node"])
        assert compiled.get_state(CONFIG).next == ("plan_node",)
        MERKER.write_text(json.dumps(str(gp.CHECKPOINT_DB_VORGABE)), encoding="utf-8")
    finally:
        compiled.checkpointer.conn.close()


def test_gleicher_faden_ist_frisch():
    compiled = gp.build_graph()
    try:
        snapshot = compiled.get_state(CONFIG)
        assert not snapshot.next, "fremder Halt im selben Faden sichtbar"
        assert not snapshot.values
        compiled.invoke({"welle_id": "TEST-bauwahl-normal"}, CONFIG,
                        interrupt_before=["plan_node"])
        assert compiled.get_state(CONFIG).next == ("plan_node",)
    finally:
        compiled.checkpointer.conn.close()
""")


def test_undo_im_test_hebt_die_trennung_nicht_auf(pytester):
    """Auch nach monkeypatch.undo() bleibt die zentrale Vorgabe isoliert."""
    _lauf(pytester, """
def test_undo(monkeypatch):
    vorher = Path(gp._checkpoint_db_pfad())
    gemeinsam = gp._wurzeln.runtime_pfad(gp.REPO_ROOT, "graph_checkpoints.sqlite")
    assert vorher != gemeinsam
    monkeypatch.setattr(gp, "CHECKPOINT_DB_VORGABE", vorher.parent / "eigen.sqlite")
    monkeypatch.undo()
    assert Path(gp._checkpoint_db_pfad()) == vorher, "undo hebt die Trennung auf"
    MERKER.write_text(json.dumps(str(vorher)), encoding="utf-8")


def test_danach():
    vorher = Path(json.loads(MERKER.read_text(encoding="utf-8")))
    assert Path(gp._checkpoint_db_pfad()) != vorher
    assert not vorher.parent.exists(), "Ordner nach undo nicht entfernt"
""")


def test_offene_verbindung_laesst_keinen_ordner_liegen(pytester):
    """Ein echter SQLite-Griff im Referenz-Kreis darf keinen Ordner halten."""
    import gc

    # Automatische Sammlung waere zufaellig; nur der Fixture-Abbau soll sammeln.
    war_aktiv = gc.isenabled()
    gc.disable()
    try:
        _lauf(pytester, """
def test_verbindung_liegenlassen():
    compiled = gp.build_graph()
    kreis = [compiled]
    kreis.append(kreis)
    MERKER.write_text(json.dumps(str(gp.CHECKPOINT_DB_VORGABE)), encoding="utf-8")
    assert Path(gp.CHECKPOINT_DB_VORGABE).exists()


def test_ordner_ist_weg():
    vorher = Path(json.loads(MERKER.read_text(encoding="utf-8")))
    assert not vorher.parent.exists(), "offene SQLite-Verbindung haelt den Ordner"
""")
    finally:
        if war_aktiv:
            gc.enable()
        gc.collect()
