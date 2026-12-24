"""T3056: Tafel an der gh-Systemgrenze; keine Netzaufrufe."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import graph_prototype_w_graph2 as gp
from _gh_kommentar_seiten import seiten_gh  # #5423: bisherige Journal-Daten als REST.
import halte_tafel as ht
import orca_ticket as ot
import ticket_sitzung as ts


@pytest.mark.parametrize("env,erwartet", [({}, False), ({"CLAUDECODE": ""}, True), ({"CLAUDECODE": "1"}, True)])
def test_tafel_gilt(env, erwartet):
    assert ht.tafel_gilt(env) is erwartet


def _orca_show(wurzel, agent="codex"):
    # Schema: echter agent-show-Abruf #1872, 2026-11-30; Naht liefert result.
    return {"orcaSessionId": "probe-id", "kind": "chat", "places": [{
        "orcaSessionId": "probe-id", "kind": "chat", "agent": agent,
        "hostId": "local", "worktreeId": "repo-id::" + str(wurzel)}]}


@pytest.mark.parametrize("agent", ["codex", "pi", "opencode"])
def test_tafel_orca_belegte_werkzeuge(monkeypatch, tmp_path, agent):
    aufrufe = []
    def show(self, *args, **kwargs):
        aufrufe.append((args, kwargs))
        return _orca_show(tmp_path / "unter" / "..", agent)
    monkeypatch.setattr(ot.Naht, "orca", show)
    assert ht.tafel_gilt({ot.SESSION_VAR: "probe-id"}, wurzel=tmp_path)
    assert aufrufe == [(("agent", "show", "orca_session_id:probe-id"),
                        {"zeit": ts.STARTER_ABFRAGE_ZEIT})]


@pytest.mark.parametrize("fall", [
    "kein_objekt", "id_fehlt", "id_fremd", "kind_fremd", "orte_fehlen",
    "orte_null", "orte_objekt", "orte_leer", "orte_mehrdeutig", "ort_null",
    "ort_id_fehlt", "ort_id_fremd", "ort_kind_fremd", "host_fehlt", "host_fremd",
    "agent_fehlt", "agent_unbekannt", "agent_claude_ohne_motor", "worktree_fehlt",
    "worktree_typ", "worktree_fremd", "worktree_relativ", "worktree_ohne_repo",
    "worktree_ohne_trenner",
])
def test_tafel_orca_unsicherheit_ist_an(monkeypatch, tmp_path, capsys, fall):
    daten = _orca_show(tmp_path)
    ort = daten["places"][0]
    if fall == "kein_objekt":
        daten = []
    elif fall in ("id_fehlt", "orte_fehlen"):
        daten.pop("orcaSessionId" if fall == "id_fehlt" else "places")
    elif fall == "id_fremd":
        daten["orcaSessionId"] = "fremd"
    elif fall == "kind_fremd":
        daten["kind"] = "terminal"
    elif fall.startswith("orte_"):
        daten["places"] = {"orte_null": None, "orte_objekt": {}, "orte_leer": [],
                           "orte_mehrdeutig": [ort, dict(ort)]}[fall]
    elif fall == "ort_null":
        daten["places"] = [None]
    elif fall in ("ort_id_fehlt", "host_fehlt", "agent_fehlt", "worktree_fehlt"):
        ort.pop({"ort_id_fehlt": "orcaSessionId", "host_fehlt": "hostId",
                 "agent_fehlt": "agent", "worktree_fehlt": "worktreeId"}[fall])
    else:
        feld, wert = {
            "ort_id_fremd": ("orcaSessionId", "fremd"),
            "ort_kind_fremd": ("kind", "terminal"),
            "host_fremd": ("hostId", "runtime:fremd"),
            "agent_unbekannt": ("agent", "unbekannt"),
            "agent_claude_ohne_motor": ("agent", "claude"),
            "worktree_typ": ("worktreeId", 42),
            "worktree_fremd": ("worktreeId", "repo::" + str(tmp_path / "fremd")),
            "worktree_relativ": ("worktreeId", "repo::relativ"),
            "worktree_ohne_repo": ("worktreeId", "::" + str(tmp_path)),
            "worktree_ohne_trenner": ("worktreeId", str(tmp_path)),
        }[fall]
        ort[feld] = wert
    aufrufe = []
    def show(self, *args, **kwargs):
        aufrufe.append(args)
        return daten
    monkeypatch.setattr(ot.Naht, "orca", show)
    assert ht.tafel_gilt({ot.SESSION_VAR: "probe-id"}, wurzel=tmp_path) is False
    assert len(aufrufe) == 1
    assert "alle an" in capsys.readouterr().err


@pytest.mark.parametrize("fehler", [ot.Abbruch("Schema"), ot.OrcaAusfall("Zeitgrenze 1.3 s")])
def test_tafel_orca_abfragefehler_kein_retry(monkeypatch, tmp_path, capsys, fehler):
    aufrufe = []
    def show(self, *args, **kwargs):
        aufrufe.append(args)
        raise fehler
    monkeypatch.setattr(ot.Naht, "orca", show)
    assert ht.tafel_gilt({ot.SESSION_VAR: "probe-id"}, wurzel=tmp_path) is False
    assert len(aufrufe) == 1
    assert "alle an" in capsys.readouterr().err


@pytest.mark.parametrize("fehler", [OSError("Dateisystem"), ValueError("ungueltiger Pfad")])
def test_tafel_orca_unpruefbarer_pfad_ist_an(monkeypatch, tmp_path, capsys, fehler):
    monkeypatch.setattr(ot.Naht, "orca", lambda *a, **k: _orca_show(tmp_path))
    def norm(pfad):
        raise fehler
    monkeypatch.setattr(ot, "norm", norm)
    assert ht.tafel_gilt({ot.SESSION_VAR: "probe-id"}, wurzel=tmp_path) is False
    assert "nicht pruefbar, alle an" in capsys.readouterr().err


@pytest.mark.parametrize("env,erwartet", [
    ({}, False), ({"ORCA_AGENT_SESSION_ID": " "}, False),
    ({"CLAUDECODE": "", "ORCA_AGENT_SESSION_ID": "fremd"}, True),
    ({"KS_TAFEL_GILT": "1"}, False),
])
def test_tafel_ohne_orca_oder_claude_legacy_keine_abfrage(monkeypatch, env, erwartet):
    def verboten(*a, **k):
        pytest.fail("kein Orca-Abruf ohne Lookup oder fuer Legacy-Claude")
    monkeypatch.setattr(ot.Naht, "orca", verboten)
    assert ht.tafel_gilt(env) is erwartet


@pytest.mark.parametrize("stellung", ["an", "semi", "aus"])
def test_rand_liest_echte_stellung(monkeypatch, stellung):
    aufrufe = []
    def gh(args, zeit, eingabe=None):
        aufrufe.append((args, zeit))
        return json.dumps({"body": "", "comments": [{"body": f"Halte-Tafel: h4={stellung} beispiele={stellung}"}]}), None
    monkeypatch.setattr(ht, "_gh", seiten_gh(gh))  # #5423
    quellen = {}
    assert gp._rand_lesen("3056", herkunft=quellen) == {"h4": stellung, "beispiele": stellung}
    assert quellen == {"h4": "Ticket", "beispiele": "Ticket"}
    # #5423: vier Ticket-Lesungen mit je REST-Kopf + Seite statt einem issue view.
    assert len(aufrufe) == 8
    assert all(0 < zeit <= 8 for _, zeit in aufrufe)  # #5423: Restfrist statt neuer voller Frist.


@pytest.mark.parametrize("grund", ["Zeitueberschreitung nach 8 s", "nicht lesbar"])
def test_rand_fehler_nie_aus(monkeypatch, grund, capsys):
    monkeypatch.setattr(ht, "_gh", lambda *a, **k: (None, grund))
    assert gp._rand_lesen("3056") == {"h4": "an", "beispiele": "an"}
    assert grund in capsys.readouterr().err


def test_rand_meldung_setzt_auch_gueltiges_aus_zurueck(monkeypatch):
    def gh(*a, **k):
        return json.dumps({"body": "", "comments": [{"body": "Halte-Tafel: h4=aus beispiele=aus falsch=aus"}]}), None
    monkeypatch.setattr(ht, "_gh", seiten_gh(gh))  # #5423
    assert gp._rand_lesen("3056") == {"h4": "an", "beispiele": "an"}


@pytest.mark.parametrize("nr,gilt", [("3056", False), (None, True)])
def test_rand_ohne_geltung_kein_gh(monkeypatch, nr, gilt):
    def verboten(*a, **k):
        pytest.fail("ohne Geltung/Ticket darf gh nicht laufen")
    monkeypatch.setattr(ht, "_gh", verboten)
    assert gp._rand_lesen(nr, gilt=gilt) == {"h4": "an", "beispiele": "an"}


def test_protokoll_liefert_kommentar_nr(monkeypatch):
    aufrufe = []
    def gh(args, zeit, eingabe=None):
        aufrufe.append((args, zeit))
        return "https://github.com/o/r/issues/3056#issuecomment-123\n", None
    monkeypatch.setattr(ht, "_gh", gh)
    ausgabe = {}
    assert ht.protokoll_schreiben("3056", "h4", "aus", "Frage?", "Wahl", "Grund", "Revert",
                                 ht.GEGENCHECK_ENTFAELLT, ausgabe=ausgabe) == 0
    assert ausgabe == {"kommentar_nr": "123"}
    assert len(aufrufe) == 2
    assert all(zeit == 60 for _, zeit in aufrufe)
