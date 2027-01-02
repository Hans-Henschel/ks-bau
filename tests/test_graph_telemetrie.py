"""W-LANGFUSE-GRAPH-1 E3 + Teil 2 E4a/E4b — scripts/graph_telemetrie.py
(ohne Netz, Handler gemockt; Teil-2-Tests pruefen nur reine Funktionen)."""
import os
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import graph_telemetrie as gt  # noqa: E402
from _ort_hilfe import wurzeln as _ort_wurzeln  # noqa: E402

_REL_VORHABEN = _ort_wurzeln.REL_VORHABEN

SCHLUESSEL = ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")
GEHEIM_PUB = "ATTRAPPE-PUBLIC"
GEHEIM_SEC = "ATTRAPPE-SECRET"


@pytest.fixture(autouse=True)
def sauber(monkeypatch):
    for n in SCHLUESSEL + ("LANGFUSE_BASE_URL", "LANGFUSE_HOST"):
        monkeypatch.delenv(n, raising=False)
    monkeypatch.setattr(gt, "_hat_gemeldet", False)
    monkeypatch.setattr(gt, "_aktiv", False)


def _falsches_paket(monkeypatch):
    """Ersetzt langfuse / langfuse.langchain durch Attrappen (kein Netz)."""
    class FakeLangfuse:
        @staticmethod
        def create_trace_id(seed=None):
            return "T-" + str(seed)

    class FakeHandler:
        def __init__(self, trace_context=None):
            self.trace_context = trace_context

    flushes = []
    lf = types.ModuleType("langfuse")
    lf.Langfuse = FakeLangfuse
    lf.get_client = lambda: types.SimpleNamespace(flush=lambda: flushes.append(1))
    lc = types.ModuleType("langfuse.langchain")
    lc.CallbackHandler = FakeHandler
    monkeypatch.setitem(sys.modules, "langfuse", lf)
    monkeypatch.setitem(sys.modules, "langfuse.langchain", lc)
    return flushes


def _bereit(monkeypatch, dienst_ok=True):
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", GEHEIM_PUB)
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", GEHEIM_SEC)
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://127.0.0.1:1")
    monkeypatch.setattr(gt, "_dienst_erreichbar",
                        lambda basis: (dienst_ok, "HTTP 200" if dienst_ok else "URLError"))
    return _falsches_paket(monkeypatch)


@pytest.fixture
def import_paket(monkeypatch, tmp_path):
    """Echtes Import-Paket an der Fremdpaket-Grenze, ohne Dienst."""
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", GEHEIM_PUB)
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", GEHEIM_SEC)
    monkeypatch.setenv("LANGFUSE_BASE_URL", "http://127.0.0.1:1")
    monkeypatch.setattr(gt, "_dienst_erreichbar", lambda basis: (True, "HTTP 200"))
    for name in tuple(sys.modules):
        if name == "langfuse" or name.startswith("langfuse."):
            monkeypatch.delitem(sys.modules, name)
    paket = tmp_path / "langfuse"
    paket.mkdir()
    paket.joinpath("__init__.py").write_text(
        'import os\n'
        'thread_werte = (os.environ.get("OPENBLAS_NUM_THREADS"), '
        'os.environ.get("OMP_NUM_THREADS"))\n'
        'class Langfuse:\n'
        '    @staticmethod\n'
        '    def create_trace_id(seed):\n'
        '        return "T-" + seed\n', encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))

    def vorbereiten(scheitert=False):
        paket.joinpath("langchain.py").write_text(
            'import os\n'
            'thread_werte = (os.environ.get("OPENBLAS_NUM_THREADS"), '
            'os.environ.get("OMP_NUM_THREADS"))\n'
            + ('raise RuntimeError("Import-Attrappe")\n' if scheitert else
               'class CallbackHandler:\n'
               '    def __init__(self, trace_context):\n'
               '        self.trace_context = trace_context\n'), encoding="utf-8")

    try:
        yield vorbereiten
    finally:
        # Importierte Attrappen entfernen; monkeypatch stellt alte Module wieder her.
        for name in tuple(sys.modules):
            if name == "langfuse" or name.startswith("langfuse."):
                del sys.modules[name]


def test_langfuse_import_sieht_einen_openblas_thread_und_raeumt_auf(monkeypatch, import_paket):
    monkeypatch.delenv("OPENBLAS_NUM_THREADS", raising=False)
    monkeypatch.delenv("OMP_NUM_THREADS", raising=False)
    import_paket()
    vorher = dict(os.environ)
    assert gt.config_ergaenzung("W-1", "set-x")["callbacks"]
    assert sys.modules["langfuse"].thread_werte == ("1", None)
    assert sys.modules["langfuse.langchain"].thread_werte == ("1", None)
    assert dict(os.environ) == vorher


@pytest.mark.parametrize("variable", ["OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS"])
@pytest.mark.parametrize("wert", ["7", ""])
def test_gesetzte_thread_werte_bleiben_unberuehrt(monkeypatch, import_paket, variable, wert):
    monkeypatch.delenv("OPENBLAS_NUM_THREADS", raising=False)
    monkeypatch.delenv("OMP_NUM_THREADS", raising=False)
    monkeypatch.setenv(variable, wert)
    import_paket()
    vorher = dict(os.environ)
    erwartet = (vorher.get("OPENBLAS_NUM_THREADS"), vorher.get("OMP_NUM_THREADS"))
    assert gt.config_ergaenzung("W-1", "set-x")["callbacks"]
    assert sys.modules["langfuse"].thread_werte == erwartet
    assert sys.modules["langfuse.langchain"].thread_werte == erwartet
    assert dict(os.environ) == vorher


def test_umgebung_nach_gescheitertem_import_unveraendert(monkeypatch, import_paket, capsys):
    monkeypatch.delenv("OPENBLAS_NUM_THREADS", raising=False)
    monkeypatch.delenv("OMP_NUM_THREADS", raising=False)
    import_paket(scheitert=True)
    vorher = dict(os.environ)
    assert gt.config_ergaenzung("W-1", "set-x") == {}
    assert dict(os.environ) == vorher
    assert sys.modules["langfuse"].thread_werte == ("1", None)
    assert "Paket langfuse nicht ladbar (RuntimeError)" in capsys.readouterr().err


def test_ohne_schluessel_leer_und_eine_stderr_zeile(capsys):
    assert gt.config_ergaenzung("TEST-W", "set-x") == {}
    assert gt.config_ergaenzung("TEST-W", "set-x") == {}  # zweiter Aufruf: keine zweite Zeile
    err = capsys.readouterr().err
    assert err.count("[LANGFUSE-TELEMETRIE]") == 1
    assert "LANGFUSE_PUBLIC_KEY" in err and "LANGFUSE_SECRET_KEY" in err


def test_ohne_url_variable_leer_und_laut(monkeypatch, capsys):
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", GEHEIM_PUB)
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", GEHEIM_SEC)
    assert gt.config_ergaenzung("TEST-W", "set-x") == {}
    err = capsys.readouterr().err
    assert err.count("[LANGFUSE-TELEMETRIE]") == 1
    assert GEHEIM_PUB not in err and GEHEIM_SEC not in err


def test_dienst_nicht_erreichbar_fail_open(monkeypatch, capsys):
    _bereit(monkeypatch, dienst_ok=False)
    assert gt.config_ergaenzung("TEST-W", "set-x") == {}
    err = capsys.readouterr().err
    assert err.count("[LANGFUSE-TELEMETRIE]") == 1 and "URLError" in err
    assert GEHEIM_PUB not in err and GEHEIM_SEC not in err


def test_gleiche_welle_id_gleiche_spur_kennung(monkeypatch):
    _bereit(monkeypatch)
    a = gt.config_ergaenzung("W-1", "set-x")["callbacks"][0].trace_context
    b = gt.config_ergaenzung("W-1", "set-x")["callbacks"][0].trace_context
    c = gt.config_ergaenzung("W-2", "set-x")["callbacks"][0].trace_context
    assert a == b and a != c


def test_metadaten_felder_und_k6_schalter(monkeypatch):
    _bereit(monkeypatch)
    state = {"konflikt_tor_scharf": True, "freigabe_lock_scharf": False,
             "uebernahme_tor_scharf": True}
    sch = gt.schalter_aus_state(state, True)
    md = gt.config_ergaenzung("W-1", "ticket-9001", sch)["metadata"]
    assert md["welle_id"] == "W-1" and md["set_id"] == "ticket-9001"
    assert md["konflikt_tor"] == "scharf"
    assert md["freigabe_quelle"] == "lauf"
    assert md["uebernahme_tor"] == "scharf"
    assert md["stations_profil_aktiv"] == "ja"
    assert gt.schalter_aus_state({}, False) == {
        "konflikt_tor": "aus", "freigabe_quelle": "lauf",
        "uebernahme_tor": "aus", "stations_profil_aktiv": "nein",
        "vorfeld_tor": "aus", "plan_auftrag": "nein"}


def test_e4a_vorfeld_tor_und_plan_auftrag_nie_der_pfad(monkeypatch):
    pfad = _REL_VORHABEN + "/bauplaene/GEHEIMER_PLANPFAD.md"
    sch = gt.schalter_aus_state(
        {"vorfeld_tor_scharf": True, "plan_auftrag": pfad}, False)
    assert sch["vorfeld_tor"] == "scharf" and sch["plan_auftrag"] == "ja"
    leer = gt.schalter_aus_state({"vorfeld_tor_scharf": False, "plan_auftrag": "  "}, False)
    assert leer["vorfeld_tor"] == "aus" and leer["plan_auftrag"] == "nein"
    _bereit(monkeypatch)
    md = gt.config_ergaenzung("W-1", "set-x", sch)["metadata"]
    assert md["vorfeld_tor"] == "scharf" and md["plan_auftrag"] == "ja"
    assert "GEHEIMER_PLANPFAD" not in repr(md)


_FERTIG = {"build_returncode": 0, "pruefen_returncode": 0}


@pytest.mark.parametrize("state, wort", [
    (dict(_FERTIG), "durchgelaufen"),
    ({**_FERTIG, "__interrupt__": ("frage",), "abbruch_grund": "x"}, "halt"),
    ({**_FERTIG, "abbruch_grund": "x", "plan_block_grund": "y"}, "abbruch"),
    ({**_FERTIG, "invarianten_block_grund": "x", "plan_block_grund": "y"}, "invarianten_block"),
    ({**_FERTIG, "plan_block_grund": "x", "plandoc_block_grund": "y"}, "plan_block"),
    ({**_FERTIG, "plandoc_block_grund": "x", "vorfeld_block_grund": "y"}, "plandoc_block"),
    ({**_FERTIG, "vorfeld_block_grund": "x", "bau_go_block_grund": "y"}, "vorfeld_block"),
    ({**_FERTIG, "vorfeld_block_grund": "x", "freigabe_block_grund": "y"}, "vorfeld_block"),
    ({**_FERTIG, "freigabe_block_grund": "x", "bau_go_block_grund": "y"}, "freigabe_block"),
    ({**_FERTIG, "bau_go_block_grund": "x", "uebernahme_block_grund": "y"}, "bau_go_block"),
    ({**_FERTIG, "uebernahme_block_grund": "x"}, "uebernahme_block"),
    ({"build_returncode": 1, "pruefen_returncode": 0}, "fehlgeschlagen"),
    ({"build_returncode": 0, "pruefen_returncode": 2}, "fehlgeschlagen"),
    ({"build_returncode": 0}, "fehlgeschlagen"),  # fehlend zaehlt wie in main als nicht 0
    ({**_FERTIG, "plan_block_grund": None, "abbruch_grund": ""}, "durchgelaufen"),
    ({}, "fehlgeschlagen"),
    (None, "fehlgeschlagen"),
    ({"build_returncode": 3, "bau_commits_vor_runde": 0, "bau_commits": 1,
      "pruefen_returncode": 0}, "durchgelaufen"),  # #1528 (am Ende: bestehende Test-IDs bleiben)
    ({"build_returncode": 3, "bau_commits_vor_runde": 0, "bau_commits": 0,
      "pruefen_returncode": 0}, "fehlgeschlagen"),  # #1528
])
def test_e4b_ausgang_abbildung(state, wort):
    assert gt.ausgang(state) == wort


def test_jedes_block_feld_hat_ein_kurzwort():
    """Waechter E4b: jedes `*_block_grund`-Feld im GraphState braucht eine
    Abbildung — sonst erschiene ein Lauf, der dort stoppt, still als
    `durchgelaufen`. Ein neues Feld im Graph-Skript macht diesen Test rot."""
    import graph_prototype_w_graph2 as gp
    felder = {n for n in gp.GraphState.__annotations__ if n.endswith("_block_grund")}
    abgebildet = {f for f, _ in gt.AUSGANG_BLOCK_FELDER}
    assert felder, "GraphState ohne *_block_grund-Felder — Test greift ins Leere"
    assert felder <= abgebildet, "ohne Kurzwort: %s" % sorted(felder - abgebildet)
    assert "abbruch_grund" in gp.GraphState.__annotations__
    for feld, wort in gt.AUSGANG_BLOCK_FELDER:
        assert gt.ausgang({**_FERTIG, feld: "Grund"}) == wort


def test_keine_schluesselwerte_in_metadaten_oder_stderr(monkeypatch, capsys):
    _bereit(monkeypatch)
    erg = gt.config_ergaenzung("W-1", "set-x", gt.schalter_aus_state({}, False))
    text = repr(erg["metadata"])
    assert GEHEIM_PUB not in text and GEHEIM_SEC not in text
    assert capsys.readouterr().err == ""


def test_mit_telemetrie_mischt_in_kopie_und_erhaelt_config(monkeypatch):
    _bereit(monkeypatch)
    cfg = {"configurable": {"thread_id": "W-1"}, "recursion_limit": 7}
    neu = gt.mit_telemetrie(cfg, "W-1", "set-x")
    assert neu["configurable"] == {"thread_id": "W-1"} and neu["recursion_limit"] == 7
    assert "callbacks" in neu and "callbacks" not in cfg


def test_mit_telemetrie_fail_open_laesst_config_gleich(capsys):
    cfg = {"configurable": {"thread_id": "W-1"}, "recursion_limit": 7}
    assert gt.mit_telemetrie(cfg, "W-1", "set-x") == cfg


def test_flush_nur_wenn_aktiv(monkeypatch):
    flushes = _bereit(monkeypatch)
    gt.flush()
    assert flushes == []  # nie aktiviert -> no-op
    gt.config_ergaenzung("W-1", "set-x")
    gt.flush()
    assert flushes == [1]


def test_flush_fehler_ist_laut_nicht_toedlich(monkeypatch, capsys):
    _bereit(monkeypatch)
    gt.config_ergaenzung("W-1", "set-x")
    sys.modules["langfuse"].get_client = lambda: (_ for _ in ()).throw(RuntimeError("x"))
    gt.flush()
    assert "flush fehlgeschlagen" in capsys.readouterr().err


def test_set_id_none_wird_weggelassen(monkeypatch):
    _bereit(monkeypatch)
    md = gt.config_ergaenzung("W-1", None, {"konflikt_tor": "aus"})["metadata"]
    assert "set_id" not in md and "None" not in repr(md)


def test_nachbesserungs_runden_zaehlt_e2_maengel():
    assert gt.nachbesserungs_runden({"e2_maengel": ["a", "b", "c"]}) == 3
    assert gt.nachbesserungs_runden({"e2_maengel": []}) == 0
    assert gt.nachbesserungs_runden({}) == 0
    assert gt.nachbesserungs_runden(None) == 0


def test_lauf_ende_noop_ohne_telemetrie():
    gt.lauf_ende("W-1", {"e2_maengel": ["a"]})  # kein Absturz, keine Ausgabe


def test_flush_laeuft_am_bau_go_halt(monkeypatch, tmp_path):
    """Echter run() bis zum Bau-Go-Halt: flush UND lauf_ende muessen vorher
    gelaufen sein. Entfernt man die flush-Zeile in run(), wird das rot."""
    import uuid
    import graph_prototype_w_graph2 as gp
    aufrufe = []
    monkeypatch.setattr(gp._telemetrie, "mit_telemetrie", lambda c, *a, **k: c)
    monkeypatch.setattr(gp._telemetrie, "flush", lambda: aufrufe.append("flush"))
    monkeypatch.setattr(gp._telemetrie, "lauf_ende",
                        lambda w, s: aufrufe.append("ende"))
    welle = "TEST-LFHALT-" + uuid.uuid4().hex[:8]
    aufgabe = tmp_path / "t.txt"
    aufgabe.write_text("x", encoding="utf-8")
    db = Path(gp.REPO_ROOT) / "_runtime" / ("test_lfhalt_%s.sqlite" % welle)
    try:
        rc = gp.main([
            "--welle-id", welle, "--set-id", "set-x", "--build-cli", "claude",
            "--build-model", "x", "--build-task-file", str(aufgabe),
            "--build-out-dir", str(tmp_path), "--test-path", "tests/x.py",
            "--native", "claude", "--prompt-file", str(aufgabe),
            # #5342: Kurzform `--von bau` (bis)
            "--von", "bau", "--bis", "test",  # TEST-Fixture: nur statischen Halt/Flush pruefen.
            "--steuer-profil", "vor_bau", "--checkpoint-db", str(db)])
    finally:
        for z in (db, Path(str(db) + "-wal"), Path(str(db) + "-shm")):
            try:
                z.unlink()
            except OSError:
                pass
    assert rc == 2, "Lauf muss am Bau-Go halten (Exit 2)"
    assert aufrufe == ["ende", "flush"], aufrufe


def test_lauf_ende_schreibpfad_spur_metadaten_wert_groesser_null(monkeypatch):
    """Gemockter Client: Zaehler 3 landet als Spur-Metadatum
    (propagate_attributes) UND in einer Beobachtung derselben trace_id."""
    _bereit(monkeypatch)
    gt.config_ergaenzung("W-1", "set-x")
    protokoll = {}

    import contextlib

    @contextlib.contextmanager
    def fake_propagate(**kw):
        protokoll["propagate"] = kw
        yield

    class FakeClient:
        @contextlib.contextmanager
        def start_as_current_observation(self, **kw):
            protokoll["obs"] = kw
            yield

    sys.modules["langfuse"].propagate_attributes = fake_propagate
    sys.modules["langfuse"].get_client = lambda: FakeClient()
    gt.lauf_ende("W-1", {"e2_maengel": ["a", "b", "c"], **_FERTIG})
    assert protokoll["propagate"]["metadata"] == {"nachbesserungs_runden": "3",
                                                  "ausgang": "durchgelaufen"}
    assert protokoll["obs"]["trace_context"] == {"trace_id": "T-W-1"}
    assert protokoll["obs"]["name"] == "lauf_ende"
    assert protokoll["obs"]["output"] == {"nachbesserungs_runden": 3,
                                          "ausgang": "durchgelaufen"}
    gt.lauf_ende("W-1", {"__interrupt__": ("frage",)})
    assert protokoll["propagate"]["metadata"]["ausgang"] == "halt"
    assert protokoll["obs"]["output"]["ausgang"] == "halt"
