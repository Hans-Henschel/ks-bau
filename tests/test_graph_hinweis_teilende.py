# ruff: noqa: F811  (Fixture `lauf` kommt per Import, Tests nennen sie als Argument)
"""SYS-EINWAND-TRIAGE-01 W2-1: der Graph endet bei offenen Pruef-Hinweisen als
Teil-Ende vor `abschluss_node` (Exit 0, kein Halt) und landet nicht selbst.

Plan-Tests (a)-(g) aus `BAUPLAN_SYS-EINWAND-TRIAGE-01.md` (Archiv), Abschnitt W2-1.
Echte `gp.main`-Laeufe im Wegwerf-Ticket-Ordner; Modelle/Pruefer sind Attrappe.
"""
import json

import pytest

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="faehrt den echten Graph (Checkpoint-DB, git im Wegwerf-Ordner) ueber die Test-Rigs der Teile-Beispiele; die Route und das Teil-Ende liegen genau an dieser Prozessgrenze",
    zustaendig="SYS-EINWAND-TRIAGE-01",
)

from test_graph_prototype_w_graph2 import (  # noqa: F401  (Fixtures + Helfer)
    FakeCompletedProcess, _e2_go_stdout, gp,
)
from test_graph_steuer_profil import PLAN_DOC, lauf  # noqa: F401
from test_graph_teile_beispiele import (  # noqa: F401
    _Spur, _argv, _rig, _stderr, spur,
)
import graph_starter as gs
from test_graph_starter import (  # noqa: F401  (autouse-Fixtures des Starter-Rahmens)
    _griffe_zu, _lauf_dir_isoliert, _ticket_kennung_fest, _zugangsliste_isoliert,
)


def _audit_stdout(**aenderung):
    daten = json.loads(_e2_go_stdout())
    daten.update(aenderung)
    for schluessel, wert in list(daten.items()):
        if wert is _FEHLT:
            del daten[schluessel]
    return json.dumps(daten)


_FEHLT = object()


def _mit_audit(stdout):
    """`antwort` fuer `_rig`: der Audit-Aufruf liefert `stdout`."""
    def antwort(etikett, namen):
        if etikett == "audit":
            return FakeCompletedProcess(0, stdout)
        return None
    return antwort


def _voll_lauf(tmp_path, monkeypatch, spur, capsys, stdout):
    rig = _rig(tmp_path, monkeypatch, spur, antwort=_mit_audit(stdout))
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC))
    captured = capsys.readouterr()
    return rig, code, captured.err + captured.out


def _teil_ende_vor_landung(rig, code, meldung, spur):
    assert code == 0, meldung
    assert "abschluss_node" not in spur.knoten, spur.knoten
    assert not spur.von("landen")
    assert rig.final[0].get("teil_ende_vor") == "abschluss_node"
    assert rig.final[0].get("abschluss_ergebnis") in (None, "")
    assert "Teil fertig" in meldung and "Kein Halt" in meldung
    assert "--von landung" in meldung


# (a) GO mit Hinweisen -> Teil-Ende, Exit 0, nicht gelandet
def test_a_hinweise_offen_endet_vor_abschluss(lauf, tmp_path, monkeypatch, spur,
                                              capsys):
    stdout = _audit_stdout(router_lektuere_noetig=True)
    daten = json.loads(stdout)
    daten["findings"][0]["hinweise"] = ["Rand-Hinweis eins"]
    rig, code, meldung = _voll_lauf(tmp_path, monkeypatch, spur, capsys,
                                    json.dumps(daten))
    _teil_ende_vor_landung(rig, code, meldung, spur)
    assert "Hinweise offen: 1" in rig.final[0]["hinweis_teil_ende"]


# (b) GO ohne Hinweise -> Landung wie heute
def test_b_ohne_hinweise_landet_wie_heute(lauf, tmp_path, monkeypatch, spur,
                                          capsys):
    rig, code, meldung = _voll_lauf(tmp_path, monkeypatch, spur, capsys,
                                    _audit_stdout(router_lektuere_noetig=False))
    assert code == 0, meldung
    assert spur.knoten[-1] == "abschluss_node"
    assert spur.von("landen")
    assert not rig.final[0].get("teil_ende_vor")
    assert not rig.final[0].get("hinweis_teil_ende")


# (c) NO-GO bleibt unveraendert: kein Hinweis-Teil-Ende, Exit nicht 0
def test_c_no_go_bleibt_unveraendert(lauf, tmp_path, monkeypatch, spur, capsys):
    nogo = json.loads(_e2_go_stdout())
    nogo["findings"][0].update(verdict="NO-GO", blockers=["x"])
    nogo.update(exit_verdict="NO-GO", router_lektuere_noetig=True)
    rig = _rig(tmp_path, monkeypatch, spur, antwort=lambda e, n: (
        FakeCompletedProcess(1, json.dumps(nogo)) if e == "audit" else None))
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC))
    meldung = _stderr(capsys)
    assert code != 0, meldung
    assert not rig.final[0].get("hinweis_teil_ende")
    assert not spur.von("landen")


# (e) Bericht fehlt / unlesbar -> Teil-Ende (fail-closed)
def test_e_unlesbarer_bericht_endet_vor_abschluss(lauf, tmp_path, monkeypatch,
                                                  spur, capsys):
    rig, code, meldung = _voll_lauf(tmp_path, monkeypatch, spur, capsys,
                                    "kein json")
    # Unlesbarer Bericht ist zugleich ein Audit-Ergebnis ohne Urteil: dann
    # landet der Graph jedenfalls nicht. Nur der reine Pfad (Bericht kein dict)
    # wird unten ueber die Routen-Funktion geprueft.
    assert not spur.von("landen"), meldung
    assert "abschluss_node" not in spur.knoten


@pytest.mark.parametrize("report", [None, "text", ["liste"], 0])
def test_e_route_bericht_fehlt_oder_kein_dict(report):
    st = _bereit_state(pruefen_report=report)
    assert gp._hinweise_offen(st) is True
    assert gp.route_nach_pruefung(st) == gp.END


# (f) Bericht ohne Feld -> wie (e)
def test_f_bericht_ohne_feld_endet_vor_abschluss(lauf, tmp_path, monkeypatch,
                                                 spur, capsys):
    rig, code, meldung = _voll_lauf(tmp_path, monkeypatch, spur, capsys,
                                    _audit_stdout(router_lektuere_noetig=_FEHLT))
    _teil_ende_vor_landung(rig, code, meldung, spur)
    assert "nicht lesbar" in rig.final[0]["hinweis_teil_ende"]


def test_f_route_bericht_ohne_feld():
    st = _bereit_state(pruefen_report={"exit_verdict": "GO"})
    assert gp._hinweise_offen(st) is True
    assert gp.route_nach_pruefung(st) == gp.END


def test_route_ohne_hinweise_geht_zu_abschluss(monkeypatch):
    # Isolation: `route_nach_pruefung` liest ueber `_regel_diff_blockt` einen
    # echten git-Diff der Arbeits-Wurzel (Regel-Halt 4). Dieser Test prueft nur
    # die Hinweis-Weiche; ohne diese Attrappe hinge er am Diff des Zweigs, in
    # dem er laeuft (Regel-Aenderungen im Ticket-Zweig -> Route Antwort-Halt).
    monkeypatch.setattr(gp, "_regel_diff_befund",
                        lambda wurzel: {"fehler": None, "treffer": [],
                                        "diff": ""})
    st = _bereit_state(pruefen_report={"router_lektuere_noetig": False})
    assert gp._hinweise_offen(st) is False
    assert gp.route_nach_pruefung(st) == "abschluss_node"
    st = _bereit_state(pruefen_report={"router_lektuere_noetig": True})
    assert gp.route_nach_pruefung(st) == gp.END


def test_pruefung_nicht_im_teil_hat_nichts_zu_triagieren():
    st = _bereit_state(pruefen_report=None,
                       teil={"laeuft": ("landung",), "von": "landung",
                             "bis": "landung"})
    assert gp._hinweise_offen(st) is False


def _bereit_state(**ov):
    st = {"welle_id": "ticket-4711", "build_returncode": 0,
          "test_returncode": 0, "test_gate_ok": True,
          "pruefen_returncode": 0, "pruefen_verdict": "GO",
          "naechstes_ziel": "ende", "abbruch_grund": None,
          "commit_block_grund": None, "teil": None}
    st.update(ov)
    return st


# (d) `--von landung` am frischen Zustand landet, ohne fail-closed zu blockieren
def test_d_von_landung_am_frischen_zustand_landet(lauf, tmp_path, monkeypatch,
                                                  spur, capsys):
    rig = _rig(tmp_path, monkeypatch, spur)
    code = gp.main(_argv(rig, "--von", "landung"))
    meldung = _stderr(capsys)
    assert code == 0, meldung
    assert "abschluss_node" in spur.knoten
    assert spur.von("landen")
    assert not rig.final[0].get("hinweis_teil_ende")


# (g) das Tor sitzt nur in route_nach_pruefung: `_abschluss_bereit` ist vom
# Bericht unabhaengig (gleiche Wahrheitstabelle mit und ohne Hinweise)
@pytest.mark.parametrize("report", [None, {}, {"router_lektuere_noetig": True},
                                    {"router_lektuere_noetig": False}])
@pytest.mark.parametrize("ov,erwartet", [
    ({}, True),
    ({"build_returncode": 1}, False),
    ({"test_returncode": 1}, False),
    ({"pruefen_verdict": "NO-GO"}, False),
    ({"pruefen_returncode": 1}, False),
    ({"abbruch_grund": "x"}, False),
    ({"commit_block_grund": "x"}, False),
])
def test_g_abschluss_bereit_unabhaengig_vom_bericht(report, ov, erwartet):
    st = _bereit_state(pruefen_report=report, **ov)
    assert gp._abschluss_bereit(st) is erwartet


# Starter: die Lauf-Zeile meldet beim Hinweis-Teil-Ende nicht „gelandet"
def test_starter_lauf_zeile_nicht_gelandet(monkeypatch, tmp_path):
    import ticket_sitzung
    kommentare = []
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("42", "ticket-42"))
    monkeypatch.setattr(ticket_sitzung, "_gh", lambda *a: kommentare.append(a))
    with open(tmp_path / "lauf.log", "w", encoding="utf-8") as log:
        gs._lauf_zeile_schreiben("42", "lauf-1", 0, log, hinweis_teilende=True)
        gs._lauf_zeile_schreiben("42", "lauf-2", 0, log, hinweis_teilende=False)
    assert "Teil fertig" in kommentare[0][4]
    assert "gelandet" not in kommentare[0][4]
    assert kommentare[1][4] == "Graph-Lauf lauf-2: gelandet"


def test_starter_erkennt_marke_im_log(tmp_path):
    log = tmp_path / "l.log"
    log.write_text("x\n[TEIL] ✅ Teil fertig — Ende vor abschluss_node (a)\n",
                   encoding="utf-8")
    assert gs._hinweis_teilende_im_log(str(log)) is True
    log.write_text("[TEIL] ✅ Teil fertig — von bau bis pruefung\n",
                   encoding="utf-8")
    assert gs._hinweis_teilende_im_log(str(log)) is False
    assert gs._hinweis_teilende_im_log(str(tmp_path / "fehlt.log")) is False


# Nacharbeit B3 (Code A): bei `--von X` ohne `--bis` bleibt der Zusatz erhalten
def _lauf_zeile_text(monkeypatch, tmp_path, teil, hinweis=True, code=0):
    import ticket_sitzung
    kommentare = []
    monkeypatch.setattr(gs, "_ticket_identitaet", lambda: ("42", "ticket-42"))
    monkeypatch.setattr(ticket_sitzung, "_gh", lambda *a: kommentare.append(a))
    with open(tmp_path / "lauf.log", "w", encoding="utf-8") as log:
        gs._lauf_zeile_schreiben("42", "lauf-1", code, log, teil=teil,
                                 hinweis_teilende=hinweis)
    return kommentare[0][4]


def test_lauf_zeile_teil_von_ohne_bis_behaelt_hinweis_zusatz(monkeypatch,
                                                             tmp_path):
    teil = {"von": "bau", "bis": gs._tafel().VORGABE_BIS,
            "ausgelassen_text": "plan, kontra"}
    text = _lauf_zeile_text(monkeypatch, tmp_path, teil)
    assert text.startswith("Graph-Lauf lauf-1: Teil fertig · von bau bis ")
    assert "ausgelassen: plan, kontra" in text
    assert text.endswith(" · Ende vor abschluss_node (Prüf-Hinweise offen)")


def test_lauf_zeile_teil_ohne_hinweis_bleibt_wie_heute(monkeypatch, tmp_path):
    teil = {"von": "bau", "bis": gs._tafel().VORGABE_BIS,
            "ausgelassen_text": "plan"}
    text = _lauf_zeile_text(monkeypatch, tmp_path, teil, hinweis=False)
    assert text.startswith("Graph-Lauf lauf-1: gelandet · von bau bis ")
    assert "abschluss_node" not in text


# Nacharbeit B3 (Code B): `status` im Voll-Lauf nach Hinweis-Teil-Ende
def _status_hinweis_stub(monkeypatch, tmp_path, welle, werte):
    from datetime import datetime, timedelta, timezone
    from pathlib import Path
    from test_graph_starter import (
        _faden_schreiben, _iso, _quittung_schreiben, _status_lauf)
    monkeypatch.setattr(gs._gp(), "REPO_ROOT", Path(tmp_path))
    db = tmp_path / "cp.sqlite"
    _faden_schreiben(db, welle)
    alt = _iso(datetime.now(timezone.utc) - timedelta(hours=1))
    log = tmp_path / "h.log"
    log.write_text("[TEIL] ✅ Teil fertig — Ende vor abschluss_node (x)\n",
                   encoding="utf-8")
    _quittung_schreiben(welle, "h", started_at=alt, log=str(log),
                        checkpoint_db=str(db),
                        ende={"run_id": "h", "exit_code": 0,
                              "finished_at": _iso(datetime.now(timezone.utc))})
    monkeypatch.setattr(gs._gp(), "faden_steuere_stand", lambda d, t: {
        "fehler": None, "vorhanden": True, "next": [], "werte": werte,
        "halt_art": None})
    return _status_lauf(tmp_path, welle, "h", db)


def test_status_voll_lauf_hinweis_teilende_nennt_teil_ende(tmp_path, capsys,
                                                           monkeypatch):
    werte = _bereit_state(pruefen_report={"router_lektuere_noetig": True})
    rc = _status_hinweis_stub(monkeypatch, tmp_path, "ticket-92", werte)
    out = capsys.readouterr().out
    assert rc == 0, out
    assert "Teil-Ende vor abschluss_node" in out, out
    assert "Prüf-Hinweise offen" in out, out
    assert "sein Ende erreicht" not in out, out


def test_status_voll_lauf_ohne_hinweise_meldet_ende_erreicht(tmp_path, capsys,
                                                             monkeypatch):
    werte = _bereit_state(pruefen_report={"router_lektuere_noetig": False},
                          abschluss_ergebnis="gelandet")
    rc = _status_hinweis_stub(monkeypatch, tmp_path, "ticket-93", werte)
    out = capsys.readouterr().out
    assert rc == 0, out
    assert "der Graph hat sein Ende erreicht" in out, out
