"""E4: Starter-Vorflug, Status-Wortschatz und nicht ladbare Graph-Datei.

Nur die Anbieter-/Prozessgrenzen sind Attrappen; kein Zugangslisten-Abruf.
"""
import ast
import inspect
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_graph_starter import _basis_args, _run
from test_graph_starter import _steuer_ordner_mit_testpapieren  # noqa: E402,F401  (autouse: Plan-Probe statt Werkstatt-Plan-Doc, Etappe 5.1b #3547)
import graph_starter as gs
import model_registry

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die Datei importiert tests/test_graph_starter.py und ruft den Graph-Starter ueber dessen Kindprozess-Huelle auf; der Vorflug vor dem Lauf ist nur an dieser Prozessgrenze belegbar",
    zustaendig="SYS-GRAPH-PFLEGE-01",
)


@pytest.fixture(autouse=True)
def _isoliert(tmp_path, monkeypatch):
    monkeypatch.setattr(gs, "_LAUF_DIR", str(tmp_path / "laeufe"))
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("42", "ticket-42"))
    monkeypatch.setattr(model_registry, "pruefe_modellname", lambda cli, model: (True, ""))


@pytest.mark.parametrize("teil", ["voll", "plan", "bau"])
def test_beispiel_9_unbekanntes_modell_vor_lauf_abgewiesen(
        tmp_path, monkeypatch, capsys, teil):
    argv = _basis_args(tmp_path, build_model="falsch")
    if teil != "voll":
        argv += ["--von", teil, "--bis", teil]
    if teil == "plan":
        auftrag = tmp_path / "planauftrag.md"
        auftrag.write_text("Plan schreiben", encoding="utf-8")
        # E8 R5: mit Plan-Auftrag stammt der Autor aus dem Schreib-Modell.
        # Die Basis nennt dagegen den Autor eines schon vorhandenen Plans;
        # dieser zweite, widersprechende Autor ist hier nicht Gegenstand.
        i = argv.index("--plan-modell")
        del argv[i:i + 2]
        argv += ["--plan-auftrag", str(auftrag)]
    aufrufe = []

    def pruefe(cli, model):
        aufrufe.append((cli, model))
        return False, f"Modellname {model!r} fehlt in Zugangsliste von {cli!r} (1 Eintrag)."

    monkeypatch.setattr(model_registry, "pruefe_modellname", pruefe)
    rc, rec = _run(monkeypatch, argv)
    assert rc == 2 and not rec.calls
    assert aufrufe == [("opencode", "falsch")]
    err = capsys.readouterr().err
    assert all(wort in err for wort in ("falsch", "opencode", "Zugangsliste"))


@pytest.mark.parametrize("ausnahme", [False, True])
def test_zugangsliste_ausfall_startet_mit_lauter_warnung(
        tmp_path, monkeypatch, capsys, ausnahme):
    def pruefe(cli, model):
        if ausnahme:
            raise OSError("offline")
        return True, f"Zugangsliste fuer CLI {cli!r} nicht lesbar — Name {model!r} ungeprueft."

    monkeypatch.setattr(model_registry, "pruefe_modellname", pruefe)
    rc, rec = _run(monkeypatch, _basis_args(tmp_path))
    assert rc == 0 and rec.call_keys() == ["graph"]
    err = capsys.readouterr().err
    assert "⚠" in err and "Zugangsliste" in err and "nicht lesbar" in err


def test_passendes_modell_startet_ohne_warnung(tmp_path, monkeypatch, capsys):
    aufrufe = []

    def pruefe(cli, model):
        aufrufe.append((cli, model))
        return True, ""

    monkeypatch.setattr(model_registry, "pruefe_modellname", pruefe)
    rc, rec = _run(monkeypatch, _basis_args(tmp_path))
    assert rc == 0 and rec.call_keys() == ["graph"]
    # SYS-HELFER-FREIGABE-01 B.5 (E2): _basis_args nutzt das freigegebene
    # Bau-Modell; `kimi-for-coding/k3` traegt keine Bau-Freigabe mehr.
    assert aufrufe == [("opencode", "opencode-go/deepseek-v4.1-flash")]
    assert "⚠" not in capsys.readouterr().err


def test_teil_ohne_plan_und_bau_fragt_keine_zugangsliste(
        tmp_path, monkeypatch):
    def verboten(*args):
        pytest.fail("Kein Modell-Abruf fuer reinen Test-Teil")

    monkeypatch.setattr(model_registry, "pruefe_modellname", verboten)
    rc, rec = _run(monkeypatch, _basis_args(tmp_path) + ["--von", "test", "--bis", "test"])
    assert rc == 0 and rec.call_keys() == ["graph"]


def test_beispiel_10_status_hilfe_deckt_zustandsliterale_ab(capsys):
    with pytest.raises(SystemExit) as exc:
        gs.main(["status", "--help"])
    assert exc.value.code == 0
    hilfe = " ".join(capsys.readouterr().out.split())
    literale = [n.value for n in ast.walk(ast.parse(inspect.getsource(gs.status)))
                if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    woerter = set()
    for text in literale:
        treffer = re.search(r"Zustand: ([^—(\.]+)", text)
        if treffer:
            woerter.add(treffer.group(1).strip())
    assert woerter == {"läuft", "tot", "gestoppt", "fertig", "Halt", "Fehlerende", "nicht sicher bestimmbar"}
    assert all(wort in hilfe for wort in woerter)
    assert "Go-Halt" not in hilfe
    kommentar = Path(gs.__file__).read_text(encoding="utf-8")
    assert "laeuft/tot/fertig/Go-Halt" not in kommentar


def test_prompt_file_hilfe_nennt_audit_statt_plan_prueftext():
    hilfe = " ".join(gs.build_parser().format_help().split())
    assert "Audit-Prüftext (nicht der Plan-Prüftext)" in hilfe


@pytest.mark.parametrize("ziel,ende,erwartet", [
    ("confirmed_same", None, "Zustand: läuft"),
    ("dead", None, "Prozess beendet; ohne eigene Endmarke"),
    ("dead", {"run_id": "e4", "exit_code": 0}, "Prozess beendet; eigene Endmarke mit Exit 0"),
    ("dead", {"run_id": "e4", "exit_code": 2}, "Prozess beendet; eigene Endmarke mit Exit 2"),
    ("unsafe", {"run_id": "e4", "exit_code": 1}, "Prozess beendet; eigene Endmarke mit Exit 1"),
])
def test_beispiel_11_syntaxfehler_beim_graph_import_meldet_prozess_statt_traceback(
        tmp_path, monkeypatch, capsys, ziel, ende, erwartet):
    # Echte Import-Naht: _gp() unveraendert, die Graph-Datei ist gerade ungueltig.
    (tmp_path / "graph_prototype_w_graph2.py").write_text("def kaputt(:\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, "graph_prototype_w_graph2", raising=False)
    quittung = {"run_id": "e4", "pid": 4242, "started_at": "probe", "ende": ende}
    monkeypatch.setattr(gs, "_lade_quittung", lambda *a: quittung)
    monkeypatch.setattr(gs, "_pk", lambda: SimpleNamespace(
        _marker_target_status=lambda *a, **k: ziel))
    assert gs.main(["status", "--run-id", "e4"]) == 3
    out = capsys.readouterr()
    assert erwartet in out.out
    assert "Faden nicht lesbar: Graph-Datei nicht ladbar (SyntaxError:" in out.out
    assert out.out.index(erwartet) < out.out.index("Faden nicht lesbar:")
    assert "Traceback" not in out.out + out.err


def test_importerror_im_status_wird_ebenfalls_laut_gemeldet(monkeypatch, capsys):
    def kaputt():
        raise ImportError("Abhaengigkeit fehlt")

    monkeypatch.setattr(gs, "_gp", kaputt)
    monkeypatch.setattr(gs, "_lade_quittung", lambda *a: {"run_id": "e4", "pid": 4242})
    monkeypatch.setattr(gs, "_pk", lambda: SimpleNamespace(
        _marker_target_status=lambda *a, **k: "confirmed_same"))
    assert gs.main(["status"]) == 3
    assert "Graph-Datei nicht ladbar (ImportError: Abhaengigkeit fehlt)" in capsys.readouterr().out
