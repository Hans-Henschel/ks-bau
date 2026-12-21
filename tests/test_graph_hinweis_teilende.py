# ruff: noqa: F811  (Fixture `lauf` kommt per Import, Tests nennen sie als Argument)
"""SYS-PRUEFER-LANDESICHTUNG: Hinweise sichern, dann landen; unlesbar sperrt.
Hans-Entscheid 2026-12-10 (#575 Punkt 2) loest W2-1 ab.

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


@pytest.fixture(autouse=True)
def _hinweis_versand_grenze(monkeypatch, tmp_path):
    """Nur gh und Lauf-Identitaet attrappieren, Text und Datei-Versand bleiben echt."""
    # Die Lauf-ID nur fuer den neuen Schreiber injizieren: andere Stationen
    # behalten den Direktlauf-Vertrag des vorhandenen Rigs. Kein fremdes Tor
    # wird ersetzt. Auf dem RED-Stand fehlt der Schreiber noch.
    if hasattr(gp, "_hinweis_kommentar_schreiben"):
        echt = gp._hinweis_kommentar_schreiben

        def mit_lauf(state):
            with monkeypatch.context() as m:
                m.setattr(gp._pruef_zeilen, "lauf_aus_stdout", lambda stream:
                          ("lauf-test", str(tmp_path / "lauf.log")))
                return echt(state)

        monkeypatch.setattr(gp, "_hinweis_kommentar_schreiben", mit_lauf)
        return echt



# T2: GO mit Hinweisen -> bestaetigter Kommentar VOR Landung
# Hans-Entscheid 2026-12-10 (#575 Punkt 2) loest W2-1 ab.
def test_a_hinweise_gesichert_landet(lauf, tmp_path, monkeypatch, spur,
                                    capsys):
    """#3236 E9.4: Wortlaut-Sicherung ersetzt Einordnung vor Landung nicht.

    Vertragsmigration: E9 Beispiel 5 ersetzt die alte Sichtung nach Landung.
    Die Wortlaut-Sicherung und ihre Anzahl bleiben ausdruecklich geprueft.
    """
    stdout = _audit_stdout(router_lektuere_noetig=True)
    daten = json.loads(stdout)
    from pathlib import Path
    import ticket_sitzung
    daten["findings"][0]["hinweise"] = ["Rand-Hinweis eins", "Rand-Hinweis zwei"]
    kommentare = []
    echt_gh = ticket_sitzung._gh

    def gh(*args):
        if args[:2] != ("issue", "comment") or "--body-file" not in args:
            return echt_gh(*args)
        text = Path(args[-1]).read_text(encoding="utf-8")
        if not text.startswith("Prüfer-Hinweise ungesichtet"):
            return echt_gh(*args)
        kommentare.append(text)
        spur.aufrufe.append(("hinweis-kommentar", args))
        return "https://github.com/test/repo/issues/4711#issuecomment-123"

    monkeypatch.setattr(ticket_sitzung, "_gh", gh)
    rig = _rig(tmp_path, monkeypatch, spur, antwort=_mit_audit(json.dumps(daten)))
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC, "--uebergabe-schreiben"))
    # #3236: das Teil-Ende steht auf stdout, der Wortlaut-Beleg auf stderr.
    captured = capsys.readouterr()
    meldung = captured.err + captured.out
    assert code == 0, meldung
    _teil_ende_vor_landung(rig, code, meldung, spur)
    assert len(kommentare) == 1
    assert "Hinweis 2/2" in kommentare[0]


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
    assert gp._hinweise_unlesbar(st) is True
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
    assert gp._hinweise_unlesbar(st) is True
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
    assert gp.route_nach_pruefung(st) == "abschluss_node"
    st = _bereit_state(pruefen_report={"router_lektuere_noetig": True})
    # #3236 E9.4: offene Hinweise vor der Landung einordnen.
    assert gp.route_nach_pruefung(st) == gp.END


def test_pruefung_nicht_im_teil_hat_nichts_zu_triagieren():
    st = _bereit_state(pruefen_report=None,
                       teil={"laeuft": ("landung",), "von": "landung",
                             "bis": "landung"})
    assert gp._hinweise_unlesbar(st) is False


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
    assert text.endswith(" · Ende vor abschluss_node (Prüf-Bericht nicht lesbar)")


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
    # T13: Hans-Entscheid 2026-12-10 (#575 Punkt 2) loest W2-1 ab.
    werte = _bereit_state(pruefen_report={})
    rc = _status_hinweis_stub(monkeypatch, tmp_path, "ticket-92", werte)
    out = capsys.readouterr().out
    assert rc == 0, out
    assert "Teil-Ende vor abschluss_node" in out, out
    assert "Prüf-Bericht nicht lesbar" in out, out
    assert "sein Ende erreicht" not in out, out


def test_status_voll_lauf_mit_hinweisen_meldet_ende_erreicht(tmp_path, capsys,
                                                            monkeypatch):
    """Beispiel 1/12 (Bauplan SYS-PRUEFER-LANDESICHTUNG): status meldet das Ende mit Hinweisen ohne Teil-Ende."""
    # T13: Nach gesicherter Landung sind Hinweise kein Teil-Ende mehr (#575 Punkt 2).
    werte = _bereit_state(pruefen_report={"router_lektuere_noetig": True},
                          abschluss_ergebnis="gelandet")
    rc = _status_hinweis_stub(monkeypatch, tmp_path, "ticket-93", werte)
    out = capsys.readouterr().out
    assert rc == 0, out
    assert "der Graph hat sein Ende erreicht" in out, out


def _hinweis_state(tmp_path, **ov):
    return _bereit_state(
        workspace_root=str(tmp_path), uebergabe_lauf=True, produktiv=True,
        pruefen_report={"router_lektuere_noetig": True, "findings": [
            {"cli": "opencode", "model": "m", "hinweise": ["Rand-Hinweis eins", "Rand-Hinweis zwei"],
             "unter_schwelle": []}]}, **ov)


def test_T3_hinweise_je_pruefer_woertlich(tmp_path):
    state = _hinweis_state(tmp_path)
    f = state["pruefen_report"]["findings"][0]
    f["hinweise"].append("lang" * 20000)
    f["unter_schwelle"] = [{"einwand": "E", "klasse": "Rand", "grund": "G"}]
    state["pruefen_report"]["findings"].append(
        {"cli": "claude", "model": "n", "hinweise": ["Letzter"], "unter_schwelle": []})
    assert gp._hinweise_je_pruefer(state) == [
        {"pruefer": "opencode/m", "hinweis": "Rand-Hinweis eins"},
        {"pruefer": "opencode/m", "hinweis": "Rand-Hinweis zwei"},
        {"pruefer": "opencode/m", "hinweis": "lang" * 20000},
        {"pruefer": "opencode/m", "hinweis": "E · Rand · G"},
        {"pruefer": "claude/n", "hinweis": "Letzter"}]


@pytest.mark.parametrize("wert", [None, "True", 0, 1, [], {}])
def test_T4_nicht_bool_bleibt_unlesbar(tmp_path, wert):
    state = _hinweis_state(tmp_path)
    state["pruefen_report"]["router_lektuere_noetig"] = wert
    assert gp._hinweise_unlesbar(state)
    assert not gp._hinweise_ungesichtet(state)
    assert gp.route_nach_pruefung(state) == gp.END
    assert "nicht lesbar" in gp._hinweis_teilende_text(state)


def test_regel_halt_frage_entschaerft_at(tmp_path):
    # T8 prueft nur den Hinweis-Kommentar, nicht die Regel-Halt-Frage.
    import ticket_sitzung as ts
    import wartet_marke
    state = _hinweis_state(tmp_path)
    state["pruefen_report"]["findings"][0]["hinweise"] = [
        "@jemand\nWartet auf Hans: x"]
    frage = gp._regel_halt_frage(state, {"treffer": [], "diff": ""})["frage"]
    assert "@jemand" not in frage
    # Runde 3: Verhalten pruefen, nicht ein bestimmtes Zitat-Praefix erzwingen.
    assert "jemand" in frage and "Wartet auf Hans: x" in frage
    assert not wartet_marke._abschnitt(frage)
    assert not wartet_marke._kommentar_zeile([{"body": frage}])
    assert not ts._wartet_fund("", [{"body": frage}])


def test_hinweis_kommentar_ohne_lauf_id_laut(
        tmp_path, monkeypatch, capsys, _hinweis_versand_grenze):
    # Ohne die Lauf-ID-Injektion der Versand-Fixture den echten Schreiber fahren.
    import ticket_sitzung as ts
    aufrufe = []
    monkeypatch.setattr(ts, "_gh", lambda *args: aufrufe.append(args))
    monkeypatch.setattr(gp._pruef_zeilen, "lauf_aus_stdout", lambda stream: (None, None))
    # Runde 3: laute Fehlermeldung statt Bindung an konkreten Wortlaut.
    status, grund = _hinweis_versand_grenze(_hinweis_state(tmp_path))
    assert status == "fehler" and grund
    assert not aufrufe
    assert capsys.readouterr().err.strip()


def test_hinweis_kommentar_ohne_findings_blockt(tmp_path, monkeypatch):
    # Runde 2: Unlesbarer Bericht muss benannt blockieren, nicht mit KeyError enden.
    import ticket_sitzung as ts
    aufrufe = []
    monkeypatch.setattr(ts, "_gh", lambda *args: aufrufe.append(args))
    state = _hinweis_state(tmp_path)
    del state["pruefen_report"]["findings"]
    status, grund = gp._hinweis_kommentar_schreiben(state)
    assert status == "fehler" and "findings" in grund
    assert not aufrufe


def test_T8_kommentar_entschaerft_alle_zeilen(tmp_path, monkeypatch):
    from pathlib import Path
    import ticket_sitzung as ts
    import wartet_marke
    state = _hinweis_state(tmp_path)
    state["pruefen_report"]["findings"][0]["hinweise"] = [
        "@jemand", "Wartet auf Hans: eins", "Erste Zeile\nWartet auf Hans: zwei\n---\n## Wartet auf Hans"]
    texte = []

    def gh(*args):
        assert args[:3] == ("issue", "comment", "4711")
        assert args[-2] == "--body-file"
        texte.append(Path(args[-1]).read_text(encoding="utf-8"))
        return "https://github.com/t/r/issues/4711#issuecomment-99"

    monkeypatch.setattr(ts, "_gh", gh)
    monkeypatch.setattr(gp, "ticket_nr_aus_ordner", lambda w: ("4711", None))
    assert gp._hinweis_kommentar_schreiben(state) == ("bestaetigt", None)
    text = texte[0]
    assert text.startswith("Prüfer-Hinweise ungesichtet · Graph-Lauf lauf-test · Einordnung A/B/C/D vor der Landung · 3")
    assert "Hinweis 3/3 · opencode/m:" in text
    assert "> · @\u200bjemand" in text and "@jemand" not in text
    for zeile in ["Wartet auf Hans: eins", "Erste Zeile", "Wartet auf Hans: zwei", "---", "## Wartet auf Hans"]:
        assert "\n> · " + zeile in text
    assert not wartet_marke._kommentar_zeile([{"body": text}])
    assert not wartet_marke._abschnitt(text)
    assert not ts._wartet_fund("", [{"body": text}])
    assert not gs.re.search(r"(?m)^Stopp \(", text)


@pytest.mark.parametrize("fehlt", ["lauf_id", "findings", "uebergabe_lauf", "versand"])
def test_hinweis_sicherung_unvollstaendig_blockt_abschluss(
        request, tmp_path, monkeypatch, _hinweis_versand_grenze, fehlt):
    request.getfixturevalue("lauf")
    from test_graph_steuer_profil import _produktiv, _ECHTE_RUN
    import ticket_sitzung as ts
    state = _hinweis_state(tmp_path)
    _produktiv(state, tmp_path, monkeypatch)
    if fehlt == "lauf_id":
        monkeypatch.setattr(gp, "_hinweis_kommentar_schreiben", _hinweis_versand_grenze)
        monkeypatch.setattr(gp._pruef_zeilen, "lauf_aus_stdout", lambda stream: (None, None))
    elif fehlt == "findings":
        del state["pruefen_report"]["findings"]
    elif fehlt == "uebergabe_lauf":
        state["uebergabe_lauf"] = False
    if fehlt == "versand":
        def gh(*a):
            raise SystemExit("gh offline")
        monkeypatch.setattr(ts, "_gh", gh)
    else:
        monkeypatch.setattr(ts, "_gh", lambda *a: pytest.fail("gh trotz fehlender Sicherungsdaten"))

    def runner(cmd, **kw):
        if cmd[0] == "git":
            return _ECHTE_RUN(cmd, **kw)
        pytest.fail("landen trotz fehlender Sicherungsdaten")

    monkeypatch.setattr(gp.subprocess, "run", runner)
    out = gp.abschluss_node(state)
    grund = out["abschluss_block_grund"]
    assert "nicht gesichert" in grund
    assert "erst nachtragen, dann --von landung" in grund
    dateien = list(gp.Path(gp.arbeits_wurzel(state)).glob("_runtime/hinweise_*.md"))
    assert len(dateien) == 1
    if fehlt != "findings":
        assert "Rand-Hinweis eins" in dateien[0].read_text(encoding="utf-8")
    else:
        assert "findings" in grund
    assert "--body-file" in grund and str(dateien[0]) in grund
    assert not out.get("abschluss_ergebnis")


@pytest.mark.parametrize("link", ["", "https://github.com/t/r/issues/4711"])
def test_T9_unbestaetigt_blockt_vor_landen(lauf, tmp_path, monkeypatch, link):
    import ticket_sitzung as ts
    state = _hinweis_state(tmp_path)
    from test_graph_steuer_profil import _produktiv
    _produktiv(state, tmp_path, monkeypatch)
    monkeypatch.setattr(ts, "_gh", lambda *a: link)
    from test_graph_steuer_profil import _ECHTE_RUN

    def runner(cmd, **kw):
        if cmd[0] == "git":
            return _ECHTE_RUN(cmd, **kw)
        pytest.fail("landen vor Bestaetigung")

    monkeypatch.setattr(gp.subprocess, "run", runner)
    out = gp.abschluss_node(state)
    assert "nicht bestätigt" in out["abschluss_block_grund"]


def test_T10_kommentar_systemexit_blockt_mit_datei(lauf, tmp_path, monkeypatch):
    from pathlib import Path
    import ticket_sitzung as ts
    state = _hinweis_state(tmp_path)
    from test_graph_steuer_profil import _produktiv
    _, ticket = _produktiv(state, tmp_path, monkeypatch)

    def gh(*a):
        raise SystemExit("gh offline")

    monkeypatch.setattr(ts, "_gh", gh)
    from test_graph_steuer_profil import _ECHTE_RUN

    def runner(cmd, **kw):
        if cmd[0] == "git":
            return _ECHTE_RUN(cmd, **kw)
        pytest.fail("landen trotz gh Fehler")

    monkeypatch.setattr(gp.subprocess, "run", runner)
    out = gp.abschluss_node(state)
    grund = out["abschluss_block_grund"]
    datei = ticket / "_runtime" / "hinweise_lauf-test.md"
    assert datei.exists()
    assert "Rand-Hinweis eins" in datei.read_text(encoding="utf-8")
    assert "gh offline" in grund and "Rand-Hinweis zwei" in grund
    assert str(datei) in grund and "gh issue comment 4711 --body-file" in grund
    assert "--von landung" in grund
    assert not list(Path(tmp_path).glob("hinweise*.md"))


@pytest.mark.parametrize("fehler", [False, True])
@pytest.mark.parametrize("bis", [None, "pruefung"])
def test_T10_T14_sichert_oder_exit_1(lauf, tmp_path, monkeypatch, spur, capsys, fehler, bis):
    import ticket_sitzung as ts
    from pathlib import Path
    kommentare = []
    echt_gh = ts._gh

    def gh(*a):
        if a[:2] != ("issue", "comment") or "--body-file" not in a:
            return echt_gh(*a)
        text = Path(a[-1]).read_text(encoding="utf-8")
        if not text.startswith("Prüfer-Hinweise ungesichtet"):
            return echt_gh(*a)
        kommentare.append(text)
        if fehler:
            raise SystemExit("gh offline")
        return "https://github.com/t/r/issues/4711#issuecomment-11"

    monkeypatch.setattr(ts, "_gh", gh)
    daten = json.loads(_audit_stdout(router_lektuere_noetig=True))
    daten["findings"][0]["hinweise"] = ["Teil-Hinweis"]
    rig = _rig(tmp_path, monkeypatch, spur, antwort=_mit_audit(json.dumps(daten)))
    extra = ["--bis", bis] if bis else []
    code = gp.main(_argv(rig, "--konzept-doc", PLAN_DOC,
                         "--hauptplan-doc", PLAN_DOC, "--uebergabe-schreiben", *extra))
    captured = capsys.readouterr()
    text = captured.err + captured.out
    assert code == (1 if fehler else 0), text
    assert len(kommentare) == 1 and "Teil-Hinweis" in kommentare[0]
    # #3236 E9.4: auch ohne explizites Teilprofil vor offenen Hinweisen enden.
    assert not spur.von("landen")
    if fehler:
        assert "⛔" in text and "gh issue comment" in text
        assert (rig.ticket / "_runtime" / "hinweise_lauf-test.md").exists()
    else:
        assert not (rig.ticket / "_runtime" / "hinweise_lauf-test.md").exists()


@pytest.mark.parametrize("rot", ["test_returncode", "build_returncode", "pruefen_returncode"])
def test_T6_rote_tests_oder_bau_keine_sicherung_keine_landung(
        lauf, tmp_path, monkeypatch, rot):
    import ticket_sitzung as ts
    from test_graph_steuer_profil import _produktiv, _ECHTE_RUN
    state = _hinweis_state(tmp_path)
    _, ticket = _produktiv(state, tmp_path, monkeypatch)
    state[rot] = 1
    # Den echten Abschluss-Eingang mit bereits vorliegenden roten Ergebnissen
    # fahren, statt einen zweiten Modell-Bau zu simulieren (V1: kleinste Naht).
    monkeypatch.setattr(ts, "_gh", lambda *a: pytest.fail("Kommentar trotz rotem Tor"))

    def runner(cmd, **kw):
        if cmd[0] == "git":
            return _ECHTE_RUN(cmd, **kw)
        pytest.fail("landen trotz rotem Tor")

    monkeypatch.setattr(gp.subprocess, "run", runner)
    out = gp.abschluss_node(state)
    assert "Abschluss nicht bereit" in out["abschluss_block_grund"]
    assert not out.get("abschluss_ergebnis")
    assert not (ticket / "_runtime" / "hinweise_lauf-test.md").exists()


def test_T11_kommentar_vor_fehlgeschlagener_landung(lauf, tmp_path, monkeypatch):
    import ticket_sitzung as ts
    from types import SimpleNamespace
    state = _hinweis_state(tmp_path)
    reihenfolge = []
    from test_graph_steuer_profil import _produktiv
    _produktiv(state, tmp_path, monkeypatch)
    monkeypatch.setattr(gp, "_uebergabe_schreiben", lambda s: None)
    monkeypatch.setattr(gp, "_halt_spur_schreiben", lambda *a, **k: None)
    monkeypatch.setattr(ts, "_gh", lambda *a: reihenfolge.append("kommentar") or
                        "https://github.com/t/r/issues/4711#issuecomment-99")
    from test_graph_steuer_profil import _ECHTE_RUN

    def runner(cmd, **kw):
        if cmd[0] == "git":
            return _ECHTE_RUN(cmd, **kw)
        reihenfolge.append("landen")
        return SimpleNamespace(returncode=3)

    monkeypatch.setattr(gp.subprocess, "run", runner)
    out = gp.abschluss_node(state)
    assert reihenfolge == ["kommentar", "landen"]
    assert out["abschluss_exit"] == 3
    assert "sonstiger Halt" in out["abschluss_block_grund"]
    assert not list(tmp_path.rglob("hinweise_*.md"))


@pytest.mark.parametrize("aenderung", [
    {"pruefen_verdict": "NO-GO"}, {"pruefen_returncode": 1},
    {"pruefen_report": {"router_lektuere_noetig": False}},
    {"teil": {"laeuft": ("landung",), "von": "landung", "bis": "landung"}},
])
def test_T15_kein_kommentar_ausserhalb_bedingungen(tmp_path, monkeypatch, aenderung):
    import ticket_sitzung as ts
    state = _hinweis_state(tmp_path)
    state.update(aenderung)
    monkeypatch.setattr(ts, "_gh", lambda *a: pytest.fail("unerlaubter Kommentar"))
    assert gp._hinweis_kommentar_schreiben(state) == ("nicht_noetig", None)
    assert not list(tmp_path.rglob("hinweise_*.md"))


@pytest.mark.parametrize("kaputt", [
    {}, {"findings": None}, {"findings": [None]},
    {"findings": [{"model": "m", "hinweise": ["x"]}]},
    {"findings": [{"cli": "c", "hinweise": ["x"]}]},
    {"findings": [{"cli": None, "model": "m", "hinweise": ["x"]}]},
    {"findings": [{"cli": "c", "model": [], "hinweise": ["x"]}]},
])
def test_hinweis_findings_kaputt_an_beiden_aufrufern_benannt(
        tmp_path, monkeypatch, kaputt):
    # Fehler: der Regel-Halt-Aufrufer stuerzte ohne findings/cli/model ab.
    import ticket_sitzung as ts
    state = _hinweis_state(tmp_path)
    state["pruefen_report"] = {"router_lektuere_noetig": True, **kaputt}
    monkeypatch.setattr(ts, "_gh", lambda *a: pytest.fail("gh trotz kaputtem Bericht"))
    frage = gp._regel_halt_frage(state, {"treffer": [], "diff": ""})["frage"]
    assert "nicht lesbar" in frage and "findings" in frage
    status, grund = gp._hinweis_kommentar_schreiben(state)
    assert status == "fehler" and "findings" in grund
    assert "--body-file" in grund


def test_hinweis_ohne_ticket_lauf_blockt_mit_hand_akte(tmp_path, monkeypatch):
    # Fehler: offene Hinweise wurden ausserhalb ticket-Namensraum still uebergangen.
    import ticket_sitzung as ts
    state = _hinweis_state(tmp_path, welle_id="W-kein-ticket")
    monkeypatch.setattr(ts, "_gh", lambda *a: pytest.fail("gh ohne Ticket-Lauf"))
    status, grund = gp._hinweis_kommentar_schreiben(state)
    assert status == "fehler" and "kein Ticket-Lauf" in grund
    dateien = list(tmp_path.glob("_runtime/hinweise_*.md"))
    assert len(dateien) == 1
    assert "Rand-Hinweis eins" in dateien[0].read_text(encoding="utf-8")
    assert "gh issue comment <nr> --body-file" in grund
    assert "erst nachtragen, dann --von landung" in grund
