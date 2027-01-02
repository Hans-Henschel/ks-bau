"""#3187 W5 E1: Doppel-Schutz, Fehlerwege, Handweg, Landen und Mitleser des Pruef-Kommentars.

Die abgenommenen Beispiele stehen in `tests/test_w5_pruef_kommentar.py`. `gh` ist
ueberall eine Attrappe (Systemgrenze), kein Netz.
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import graph_prototype_w_graph2 as gp
import halte_tafel
import pruef_zeilen as pz
import schliessen_gegenprobe
import ticket_sitzung as ts
import wartet_marke
import test_schlank_w3_landen as _landen
import test_wksbau6_b4_papier_ordner as _b4
from _ort_hilfe import wurzeln as _ort_wurzeln
from _pruef_ticket import pruef_ticket_attrappe
from start_hilfe import verborgen_kwargs
from test_e5_uebergabe_graph import _plan_im_ticket, pruefe_zeile
from test_graph_prototype_w_graph2 import (
    WB2_PLAN_DOC, FakeCompletedProcess, _wb2_fp, _wb2_state, _wb2_worktree,
)

VORHABEN = _ort_wurzeln.REL_VORHABEN
ARCHIV = _ort_wurzeln.ARCHIV_ORDNER

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Die echten Graph-Stationswege werden an der Kindprozess-Naht mit lokalen Pruefer-Attrappen geprueft; reine Texttests decken Versand und Planbindung nicht ab.",
    zustaendig="ticket-3187",
)

welt = _landen.welt
tool, ticket = _landen.tool, _landen.ticket
umgebung = _b4.umgebung

FP = "a" * 64
OFFEN = "Füllstand: offen (Router misst am Stopp)"


def _text(station="plan-gc", kennung="p1/p2", urteil="GO", fp=FP, **mehr):
    felder = dict(station=station, pruef_kennung=kennung, fingerabdruck=fp,
                  plan_paare=[("docs/x.md", "b" * 64)], urteile=[("claude/m", urteil)],
                  fundstelle="x.log", einwaende=())
    felder.update(mehr)
    return pz.baue_kommentar(**felder)


# --- Graph-Weg -----------------------------------------------------------------------------

def _graph_welt(tmp_path, monkeypatch):
    (tmp_path / "_runtime").mkdir()
    monkeypatch.setattr(gp, "REPO_ROOT", tmp_path)
    wt = _wb2_worktree(tmp_path)
    state = _wb2_state(wt, welle_id="ticket-77")
    state.update({
        "freigegebener_plan_fp": None, "erwarteter_plan_fp": None, "native": "claude",
        # Isolierter Plan-GC: keine vorausgehenden Stationsbefunde.
        # Vollstaendige Stationswege setzen sie ueber die echten Knoten unten.
        "treue_geprueft_von": "2 von 2", "treue_report": None,
        "treue_berichte": None,
        "treue_ausfall_vermerk": None, "treue_vermerk": None,
        "kontra_report": None, "kontra_angriffe": [],
    })
    return Path(wt) / WB2_PLAN_DOC, wt, state


def _gc(monkeypatch, kennung="gc1", verdikt="GO"):
    stdout = json.dumps({"findings": [
        {"cli": cli, "model": m, "adapter_exit": 0, "returncode": 0, "verdict": v,
         "blockers": [], "pruefung_id": kennung + m,
         "raw_output": "Der Satz A ist falsch.\nVERDIKT: %s" % v}
        for cli, m, v in (("opencode", "m1", verdikt), ("claude", "m2", "GO"))]})
    monkeypatch.setattr("subprocess.run", lambda *a, **k: FakeCompletedProcess(0, stdout))


def _stationen(monkeypatch):
    """Attrappe der Pruef-Prozesse `kontra.py run` und `kontra.py treue` (Prozessnaht)."""
    kontra = {"auswertbar": 1, "gegencheck": {"findings": [
        {"cli": "opencode", "model": "k", "pruefung_id": "kk1", "run_status": "ok",
         "adapter_exit": 0, "returncode": 0,
         "raw_output": "## KONTRA-BEFUND\nBauteil A -> streichen, weil doppelt"}]}}
    treue = {"verb": "treue", "geprueft_von": "2 von 2", "pruefer": [
        {"platz": i, "cli": "claude", "model": "t%d" % i, "auswertbar": True,
         "abbruch_grund": None, "raw_output": "| B%d | Zitat | Lücke |" % i} for i in (0, 1)]}

    def run(cmd, *a, **k):
        return FakeCompletedProcess(0, json.dumps(treue if "treue" in cmd else kontra))

    monkeypatch.setattr("subprocess.run", run)


def _stationen_welt(tmp_path, monkeypatch):
    plan, wt, state = _graph_welt(tmp_path, monkeypatch)
    state.update({"kontra_report": None, "kontra_angriffe": [], "treue_report": None,
                  "treue_berichte": None, "treue_geprueft_von": None})
    return plan, wt, state


def _arten(kommentare):
    return [pz.lies_kommentar(k["body"])["station"] for k in kommentare]


def test_kontra_und_treue_stehen_vor_dem_antwort_halt_am_ticket(tmp_path, monkeypatch):
    plan, wt, state = _stationen_welt(tmp_path, monkeypatch)
    kommentare = pruef_ticket_attrappe(monkeypatch, gp)
    vorher, fp = plan.read_bytes(), _wb2_fp(wt)
    _stationen(monkeypatch)
    state.update(gp.kontra_node(state))
    assert not state.get("vorfeld_block_grund"), state
    assert _arten(kommentare) == ["kontra"] and state["kontra_pruef_kommentar"] == "1"
    assert gp._kontra_angriffe_laden(state)["kontra_pruef_kommentar"] == "1"
    state.update(gp.treue_node(state))
    assert not state.get("vorfeld_block_grund"), state
    assert _arten(kommentare) == ["kontra", "treue"] and state["treue_pruef_kommentar"] == "2"
    daten = [pz.lies_kommentar(k["body"]) for k in kommentare]
    assert {d["fingerabdruck"] for d in daten} == {fp}
    assert daten[0]["einwaende"] == ["> · Bauteil A -> streichen, weil doppelt"]
    assert daten[1]["antwort"] == ["> · offen"]
    assert all(OFFEN in k["body"].splitlines() for k in kommentare)

    frage = gp._halt_frage_je_anlass(state)["frage"]
    assert "pruefung 77 --kommentar <id> --antwort-datei <datei>" in frage
    assert "Kontra 1, Treue 2" in frage and "der Plan wird dafür nicht geändert" in frage
    assert "committen" not in frage and "im Plan-Dokument" not in frage
    monkeypatch.setattr(gp, "interrupt", lambda f: "nein")
    grund = gp.antwort_halt_node(state)["antwort_halt_grund"]
    assert "Kontra 1, Treue 2" in grund and "committen" not in grund

    antwort = tmp_path / "antwort.txt"
    antwort.write_text("Bauteil A -> belegt in a.py:1\n", encoding="utf-8")
    for feld in ("kontra_pruef_kommentar", "treue_pruef_kommentar"):
        assert ts.main(["pruefung", "77", "--kommentar", state[feld],
                        "--antwort-datei", str(antwort)]) == 0
    assert [pz.lies_kommentar(k["body"])["antwort"] for k in kommentare] == [
        ["> · Bauteil A -> belegt in a.py:1"]] * 2

    beantwortet = [k["body"] for k in kommentare]
    _gc(monkeypatch)
    from subprocess import run as prozess
    gelesen = []

    def pruefer(cmd, *a, **k):
        text = Path(cmd[cmd.index("--prompt-file") + 1]).read_text(encoding="utf-8")
        gelesen.append(text)
        assert all(body in text for body in beantwortet)
        assert cmd[cmd.index("--papier-datei") + 1] == str(plan)
        zusatz = k.pop("creationflags", 0)
        return prozess(cmd, *a, **k, **verborgen_kwargs(zusatz))

    monkeypatch.setattr("subprocess.run", pruefer)
    out = gp.gegencheck_node(state)
    assert gelesen and not out.get("freigabe_block_grund"), out
    assert _arten(kommentare) == ["kontra", "treue", "plan-gc"]
    assert [k["body"] for k in kommentare[:2]] == beantwortet
    assert out["plan_gc_pruef_kommentar"] == "3" and out["freigegebener_plan_fp"] == fp
    assert plan.read_bytes() == vorher


@pytest.mark.parametrize("knoten", ["kontra_node", "treue_node"])
def test_stations_kommentar_nicht_sendbar_ist_ein_lauter_block(tmp_path, monkeypatch, knoten):
    plan, _wt, state = _stationen_welt(tmp_path, monkeypatch)
    pruef_ticket_attrappe(monkeypatch, gp)
    monkeypatch.setattr(ts, "_gh", lambda *a, **k: sys.exit("ABBRUCH: gh aus"))
    _stationen(monkeypatch)
    vorher = plan.read_bytes()
    out = getattr(gp, knoten)(state)
    assert "gh aus" in out["vorfeld_block_grund"] and plan.read_bytes() == vorher
    route = gp.route_nach_kontra if knoten == "kontra_node" else gp.route_nach_treue
    assert route({**state, **out}) == gp.END


@pytest.mark.parametrize("versand", ["gh_fehler", "id_fehlt"])
def test_kontra_ohne_kommentar_blockiert_auch_den_spaeteren_teil_lauf(
        tmp_path, monkeypatch, capsys, versand):
    plan, _wt, state = _stationen_welt(tmp_path, monkeypatch)
    kommentare = pruef_ticket_attrappe(monkeypatch, gp)
    echt_gh = ts._gh
    _stationen(monkeypatch)
    vorher = plan.read_bytes()
    if versand == "gh_fehler":
        monkeypatch.setattr(ts, "_gh", lambda *a, **k: sys.exit("ABBRUCH: gh aus"))
    elif versand == "id_fehlt":
        def ohne_link(*a, **k):
            antwort = echt_gh(*a, **k)
            return "" if a[:2] == ("issue", "comment") else antwort
        monkeypatch.setattr(ts, "_gh", ohne_link)
    erster = gp.kontra_node(state)
    pfad = gp._kontra_angriffe_pfad(state)
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    assert erster["vorfeld_block_grund"] == daten["pruef_kommentar_block_grund"]
    assert daten["pruef_kommentar"] is None
    assert gp.route_nach_kontra({**state, **erster}) == gp.END
    geladen = gp._kontra_angriffe_laden(state)
    assert "Prüf-Kommentar-ID fehlt" in geladen["vorfeld_block_grund"]
    assert geladen["kontra_report"] is None and geladen["kontra_angriffe"] == []
    # Neuer Zustand: nur die Datei verbindet die Laeufe. Kein zweiter Pruefer-Aufruf.
    def darf_nicht_starten(*a, **k):
        pytest.fail("Teil-Lauf ohne Kontra darf bei fehlendem Kommentar nichts starten")
    monkeypatch.setattr("subprocess.run", darf_nicht_starten)
    zweiter = gp.run(state, von="treue", bis="treue")
    assert zweiter["vorfeld_block_grund"] == geladen["vorfeld_block_grund"]
    assert "ticket_sitzung.py pruefung <nr>" in zweiter["vorfeld_block_grund"]
    assert "Prüf-Kommentar-ID fehlt" in capsys.readouterr().err
    assert plan.read_bytes() == vorher
    assert _arten(kommentare) == ([] if versand == "gh_fehler" else ["kontra"])
    # Erneuter Stationslauf heilt die Ablage; bereits gesendet bleibt genau einmal.
    monkeypatch.setattr(ts, "_gh", echt_gh)
    _stationen(monkeypatch)
    repariert = gp.kontra_node(state)
    assert not repariert.get("vorfeld_block_grund"), repariert
    geladen = gp._kontra_angriffe_laden(state)
    assert geladen["kontra_pruef_kommentar"] == repariert["kontra_pruef_kommentar"] == "1"
    assert not geladen.get("vorfeld_block_grund") and _arten(kommentare) == ["kontra"]


@pytest.mark.parametrize("knoten", ["kontra_node", "treue_node"])
def test_stations_versand_ohne_kommentar_id_blockiert(tmp_path, monkeypatch, knoten):
    plan, _wt, state = _stationen_welt(tmp_path, monkeypatch)
    pruef_ticket_attrappe(monkeypatch, gp)
    echt_gh = ts._gh
    _stationen(monkeypatch)
    vorher = plan.read_bytes()

    def ohne_link(*a, **k):
        antwort = echt_gh(*a, **k)
        return "" if a[:2] == ("issue", "comment") else antwort

    monkeypatch.setattr(ts, "_gh", ohne_link)
    out = getattr(gp, knoten)(state)
    assert "Kommentar-ID fehlt" in out["vorfeld_block_grund"]
    assert "ticket_sitzung.py pruefung <nr>" in out["vorfeld_block_grund"]
    route = gp.route_nach_kontra if knoten == "kontra_node" else gp.route_nach_treue
    assert route({**state, **out}) == gp.END
    assert plan.read_bytes() == vorher


@pytest.mark.parametrize("knoten", ["kontra_node", "treue_node"])
def test_plan_waehrend_der_station_geaendert_sendet_nichts(tmp_path, monkeypatch, knoten):
    plan, _wt, state = _stationen_welt(tmp_path, monkeypatch)
    kommentare = pruef_ticket_attrappe(monkeypatch, gp)
    _stationen(monkeypatch)
    from subprocess import run as _stations_run

    def aendert(cmd, *a, **k):
        plan.write_text("# Anders\n", encoding="utf-8")
        zusatz = k.pop("creationflags", 0)
        return _stations_run(cmd, *a, **k, **verborgen_kwargs(zusatz))

    monkeypatch.setattr("subprocess.run", aendert)
    out = getattr(gp, knoten)(state)
    assert "geändert" in out["vorfeld_block_grund"] and kommentare == []


def test_gegencheck_sendet_nur_den_plan_gc_kommentar(tmp_path, monkeypatch):
    plan, wt, state = _graph_welt(tmp_path, monkeypatch)
    kommentare = pruef_ticket_attrappe(monkeypatch, gp)
    vorher, fp = plan.read_bytes(), _wb2_fp(wt)
    _gc(monkeypatch)
    out = gp.gegencheck_node(state)
    assert not out.get("freigabe_block_grund"), out
    daten = [pz.lies_kommentar(k["body"]) for k in kommentare]
    assert [(d["station"], d["pruefung"]) for d in daten] == [("plan-gc", "gc1m1/gc1m2")]
    assert daten[0]["fingerabdruck"] == fp and plan.read_bytes() == vorher


def test_nogo_begruendung_steht_im_wortlaut_im_kommentar():
    lauf = {"plan_doc": "p.md", "report": {"findings": [
        {"cli": "claude", "model": "m", "verdict": "NO-GO", "adapter_exit": 0, "returncode": 0,
         "pruefung_id": "x1", "raw_output": "Der Satz A ist falsch.\nWeil B.\nVERDIKT: NO-GO"}]}}
    teil = pz._plan_gc_teil([lauf], None)
    assert teil["einwaende"] == ["claude/m (p.md):", "Der Satz A ist falsch.\nWeil B."]


def test_gh_scheitert_beim_senden_keine_bindung_und_kein_doppel(tmp_path, monkeypatch):
    plan, _wt, state = _graph_welt(tmp_path, monkeypatch)
    kommentare = pruef_ticket_attrappe(monkeypatch, gp)
    echt = ts._gh

    def beim_senden_aus(*args, **kw):
        if args[:2] == ("issue", "comment"):
            sys.exit("ABBRUCH: `gh issue comment` fehlgeschlagen")
        return echt(*args, **kw)

    monkeypatch.setattr(ts, "_gh", beim_senden_aus)
    vorher = plan.read_bytes()
    _gc(monkeypatch)
    out = gp.gegencheck_node(state)
    assert "gh issue comment" in out["freigabe_block_grund"]
    assert out.get("freigegebener_plan_fp") is None and plan.read_bytes() == vorher
    assert gp.route_nach_gegencheck({**state, **out}) == gp.END and kommentare == []
    monkeypatch.setattr(ts, "_gh", echt)
    for _ in range(2):                          # dieselbe Pruefung erneut gemeldet
        out = gp.gegencheck_node(state)
        assert not out.get("freigabe_block_grund"), out
        assert out["plan_gc_pruef_kommentar"] == "1"
    assert _arten(kommentare) == ["plan-gc"]


def test_zwei_graph_laeufe_gleiche_pruefung_ergeben_einen_kommentar(tmp_path, monkeypatch):
    _plan, _wt, state = _graph_welt(tmp_path, monkeypatch)
    kommentare = pruef_ticket_attrappe(monkeypatch, gp)
    _gc(monkeypatch)
    laeufe = tmp_path / "graph_laeufe"
    laeufe.mkdir()
    for lauf in ("20261130T010101-aaaa", "20261130T020202-bbbb"):
        with open(laeufe / ("ticket-77__%s.log" % lauf), "w", encoding="utf-8") as fh:
            with monkeypatch.context() as m:
                m.setattr(sys, "stdout", fh)
                out = gp.gegencheck_node(state)
        assert not out.get("freigabe_block_grund"), out
    assert len(kommentare) == 1
    assert all("Graph-Lauf: 20261130T010101-aaaa" in k["body"] for k in kommentare)


def test_neue_pruefung_eigener_kommentar_gleiche_kennung_anderes_urteil_laut(tmp_path, monkeypatch):
    _plan, _wt, state = _graph_welt(tmp_path, monkeypatch)
    kommentare = pruef_ticket_attrappe(monkeypatch, gp)
    _gc(monkeypatch, "lauf1")
    assert not gp.gegencheck_node(state).get("freigabe_block_grund")
    _gc(monkeypatch, "lauf2")                    # neu gefahren, gleichlautende Urteile
    assert not gp.gegencheck_node(state).get("freigabe_block_grund")
    assert len(kommentare) == 2
    _gc(monkeypatch, "lauf2", verdikt="NO-GO")   # gleicher Schluessel, andere Urteile
    state["plan_gc_router_urteil"] = []
    out = gp.gegencheck_node(state)
    assert "anderen Urteils-Zeilen" in out["freigabe_block_grund"]
    assert out.get("freigegebener_plan_fp") is None and len(kommentare) == 2


def test_fehlende_pruef_kennung_ist_ein_lauter_block(tmp_path, monkeypatch):
    _plan, _wt, state = _graph_welt(tmp_path, monkeypatch)
    kommentare = pruef_ticket_attrappe(monkeypatch, gp)
    monkeypatch.setattr("subprocess.run", lambda *a, **k: FakeCompletedProcess(0, json.dumps(
        {"findings": [{"cli": c, "model": "m", "adapter_exit": 0, "returncode": 0,
                       "verdict": "GO", "blockers": []} for c in ("opencode", "claude")]})))
    out = gp.gegencheck_node(state)
    assert "keine Prüf-Kennung" in out["freigabe_block_grund"] and kommentare == []


@pytest.mark.parametrize("fehler", ["kommentar_fehlt", "kaputt", "anderer_plan", "gh_aus"])
def test_plan_gc_ohne_lesbare_stationsspur_startet_keinen_pruefer(tmp_path, monkeypatch, fehler):
    plan, _wt, state = _stationen_welt(tmp_path, monkeypatch)
    kommentare = pruef_ticket_attrappe(monkeypatch, gp)
    _stationen(monkeypatch)
    state.update(gp.kontra_node(state))
    state.update(gp.treue_node(state))
    vorher = plan.read_bytes()
    if fehler == "kommentar_fehlt":
        kommentare.pop(0)
    elif fehler == "kaputt":
        kommentare[0]["body"] = "KS-PRUEFUNG kaputt"
    elif fehler == "anderer_plan":
        kommentare[0]["body"] = kommentare[0]["body"].replace(WB2_PLAN_DOC, "docs/anderer-plan.md")
    else:
        monkeypatch.setattr(ts, "_gh", lambda *a, **k: sys.exit("gh aus"))
    monkeypatch.setattr("subprocess.run", lambda *a, **k: pytest.fail("Kein Prüfer ohne Spur"))
    out = gp.gegencheck_node(state)
    assert "Prüfspur nicht lesbar" in out["freigabe_block_grund"]
    assert "ticket_sitzung.py pruefung <nr>" in out["freigabe_block_grund"]
    assert gp.route_nach_gegencheck({**state, **out}) == gp.END
    assert plan.read_bytes() == vorher and out.get("freigegebener_plan_fp") is None


@pytest.mark.parametrize("versand_fehler", [False, True])
def test_bindendes_plan_gc_nogo_wird_trotzdem_am_ticket_festgehalten(tmp_path, monkeypatch, versand_fehler):
    plan, _wt, state = _graph_welt(tmp_path, monkeypatch)
    kommentare = pruef_ticket_attrappe(monkeypatch, gp)
    echt = ts._gh
    if versand_fehler:
        def gh(*a, **k):
            if a[:2] == ("issue", "comment"):
                sys.exit("gh Versand aus")
            return echt(*a, **k)
        monkeypatch.setattr(ts, "_gh", gh)
    finding = {"cli": "claude", "model": "m", "adapter_exit": 0, "returncode": 0,
               "verdict": "NO-GO", "blockers": ["Bindender Einwand im Wortlaut"],
               "raw_output": "Bindender Einwand im Wortlaut\nVERDIKT: NO-GO", "pruefung_id": "nogo1"}
    monkeypatch.setattr("subprocess.run", lambda *a, **k: FakeCompletedProcess(
        2, json.dumps({"findings": [finding]})))
    vorher = plan.read_bytes()
    out = gp.gegencheck_node(state)
    assert out["plan_gc_bindend"] and gp.route_nach_gegencheck({**state, **out}) == gp.END
    assert plan.read_bytes() == vorher and not out.get("freigegebener_plan_fp")
    if versand_fehler:
        assert not kommentare and "gh Versand aus" in out["vorfeld_block_grund"]
        assert "ticket_sitzung.py pruefung <nr>" in out["vorfeld_block_grund"]
    else:
        assert _arten(kommentare) == ["plan-gc"] and out["plan_gc_pruef_kommentar"] == "1"
        assert "Bindender Einwand im Wortlaut" in kommentare[0]["body"]
        assert pz.lies_kommentar(kommentare[0]["body"])["urteile"] == ["Prüfer: claude/m · Urteil: NO-GO"]


def test_altformat_kontra_ohne_id_feld_warnt_aber_blockiert_teil_lauf_nicht(
        tmp_path, monkeypatch, capsys):
    _plan, _wt, state = _stationen_welt(tmp_path, monkeypatch)
    pruef_ticket_attrappe(monkeypatch, gp)
    _stationen(monkeypatch)
    gp.kontra_node(state)
    pfad = gp._kontra_angriffe_pfad(state)
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    del daten["pruef_kommentar"]
    del daten["pruef_kommentar_block_grund"]
    pfad.write_text(json.dumps(daten), encoding="utf-8")
    geladen = gp._kontra_angriffe_laden(state)
    assert not geladen.get("vorfeld_block_grund")
    assert geladen["kontra_report"] == daten["kontra_report"]
    assert geladen["kontra_angriffe"] == daten["kontra_angriffe"]
    state["checkpoint_db"] = str(tmp_path / "_runtime" / "test.sqlite")
    # Bauplatz-/Git-Tor ist hier nicht Gegenstand; der echte Teil-Lauf muss
    # den Kontra-Lader und danach die echte Treue-Station erreichen.
    monkeypatch.setattr(gp, "plan_node", lambda s: {})
    zweiter = gp.run(state, von="treue", bis="treue")
    assert not zweiter.get("vorfeld_block_grund"), zweiter
    assert zweiter["treue_pruef_kommentar"]
    meldung = capsys.readouterr().err
    assert "HINWEIS: Alt-Format" in meldung
    assert "ticket_sitzung.py pruefung <nr>" in meldung


@pytest.mark.parametrize("station", ["kontra", "treue"])
@pytest.mark.parametrize("defekt", ["fundstelle", "plan_pfad", "kopf", "kommentar_id"])
def test_plan_gc_blockiert_defekten_juengsten_stationskommentar(
        tmp_path, monkeypatch, station, defekt):
    plan, _wt, state = _stationen_welt(tmp_path, monkeypatch)
    kommentare = pruef_ticket_attrappe(monkeypatch, gp)
    _stationen(monkeypatch)
    state.update(gp.kontra_node(state))
    state.update(gp.treue_node(state))
    body = next(k["body"] for k in kommentare if pz.lies_kommentar(k["body"])["station"] == station)
    body = body.replace("pruefung=", "pruefung=neu-")
    if defekt == "fundstelle":
        body = "\n".join(z for z in body.splitlines() if not z.startswith("Fundstelle: "))
        grund = "Fundstelle:"
    elif defekt == "plan_pfad":
        body = "\n".join(z for z in body.splitlines() if not z.startswith("Plan-Pfad: "))
        grund = "Plan-Pfad-"
    elif defekt == "kopf":
        body = body.replace("KS-PRUEFUNG v1", "KS-PRUEFUNG v9")
        grund = "Kopfzeile"
    else:
        grund = "Kommentar-ID fehlt"
    url = "https://github.com/o/r/issues/77#issuecomment-99" if defekt != "kommentar_id" else ""
    kommentare.append({"url": url, "body": body})
    vorher = plan.read_bytes()
    aufrufe = []

    def kein_pruefer(*a, **k):
        aufrufe.append(a)
        pytest.fail("Defekte jüngste Prüfspur darf den Plan-Gegencheck nicht starten")

    monkeypatch.setattr("subprocess.run", kein_pruefer)
    out = gp.gegencheck_node(state)
    meldung = out["freigabe_block_grund"]
    assert station in meldung and grund in meldung
    assert "Kommentar " + ("99" if url else "fehlt") in meldung
    assert "ticket_sitzung.py pruefung 77" in meldung and "ältere" in meldung
    assert not aufrufe and not out.get("freigegebener_plan_fp")
    assert plan.read_bytes() == vorher


def test_alt_plan_marke_nennt_ticket_statt_zeilenzaehler(tmp_path):
    (tmp_path / ts.UEBERGABE).write_text("Übergabe\n" * 19, encoding="utf-8")
    plan = tmp_path / "plan.md"
    plan.write_text("## Prüfungen\n"
                    "| Art | Lauf | Modelle | Urteil | Log-Pfad |\n"
                    "|---|---|---|---|---|\n"
                    "| Kontra | k1 | m · " + OFFEN + " | GO | x.log |\n", encoding="utf-8")
    maengel = ts._offene_marken_maengel(tmp_path, tmp_path, [plan.name], [], "3187")
    assert len(maengel) == 1
    assert "Ticket #3187" in maengel[0] and "Zeile 4" in maengel[0]


def test_plan_gc_nutzt_juengste_lesbare_spur_desselben_plans_aus_aelterer_fassung(
        tmp_path, monkeypatch):
    plan, wt, state = _stationen_welt(tmp_path, monkeypatch)
    kommentare = pruef_ticket_attrappe(monkeypatch, gp)
    _stationen(monkeypatch)
    state.update(gp.kontra_node(state))
    state.update(gp.treue_node(state))
    fp_a = _wb2_fp(wt)
    # Neuer Kontra-Lauf desselben Plans, auch dessen Antwort muss mitkommen.
    neuer = kommentare[0]["body"].replace("pruefung=kk1", "pruefung=kk2")
    neuer = pz.ersetze_antwort(neuer, ["A -> gehalten, Beleg a.py:1"])
    kommentare.append({"url": "https://github.com/o/r/issues/77#issuecomment-3", "body": neuer})
    # Ein juengerer Kommentar zu einem fremden Plan und ein unlesbarer duerfen
    # den juengsten lesbaren Kommentar unseres Plans nicht verdraengen.
    kommentare.append({"url": "https://github.com/o/r/issues/77#issuecomment-4",
                       "body": neuer.replace(WB2_PLAN_DOC, "docs/fremd.md")})
    kommentare.append({"url": "https://github.com/o/r/issues/77#issuecomment-5",
                       "body": "KS-PRUEFUNG kaputt"})
    plan.write_text(plan.read_text(encoding="utf-8") + "\nKorrektur B\n", encoding="utf-8")
    vorher, fp_b = plan.read_bytes(), _wb2_fp(wt)
    assert fp_a != fp_b
    # Nach Rehydrate muss auch eine fehlende State-ID aus der Ticket-Liste
    # aufloesbar sein; der Plan-Pfad, nicht der State-Fingerprint, bindet.
    state["kontra_pruef_kommentar"] = None
    _gc(monkeypatch)
    from subprocess import run as prozess
    gelesen = []

    def pruefer(cmd, *a, **k):
        text = Path(cmd[cmd.index("--prompt-file") + 1]).read_text(encoding="utf-8")
        gelesen.append(text)
        assert neuer in text and kommentare[1]["body"] in text
        assert "Kommentar 3, Fassung " + fp_a in text
        assert "Plan-Gegencheck: " + fp_b in text
        zusatz = k.pop("creationflags", 0)
        return prozess(cmd, *a, **k, **verborgen_kwargs(zusatz))

    monkeypatch.setattr("subprocess.run", pruefer)
    out = gp.gegencheck_node(state)
    assert gelesen and not out.get("freigabe_block_grund"), out
    assert out["freigegebener_plan_fp"] == fp_b
    assert plan.read_bytes() == vorher
    assert _arten(kommentare[:3]) == ["kontra", "treue", "kontra"]
    assert pz.lies_kommentar(kommentare[-1]["body"])["station"] == "plan-gc"


def test_langer_plan_gc_befund_steht_ungekuerzt_im_ticket_kommentar(tmp_path, monkeypatch):
    import gegencheck

    _plan, _wt, state = _graph_welt(tmp_path, monkeypatch)
    kommentare = pruef_ticket_attrappe(monkeypatch, gp)
    roh = "Erster Einwand vor der Kürzungsgrenze.\n" + "Belegzeile.\n" * gegencheck.RAW_OUTPUT_MAX
    roh += "Letzter Einwand.\nVERDIKT: NO-GO"
    finding = gegencheck._judge({"cli": "claude", "model": "m", "adapter_exit": 0,
                                "returncode": 0, "raw_output": roh, "pruefung_id": "lang1"})
    assert finding["raw_output_truncated"]
    assert "Erster Einwand" not in finding["raw_output"]
    assert finding["raw_output_voll"] == roh
    go = {"cli": "opencode", "model": "m2", "adapter_exit": 0, "returncode": 0,
          "verdict": "GO", "pruefung_id": "lang2", "raw_output": "VERDIKT: GO"}
    monkeypatch.setattr("subprocess.run", lambda *a, **k: FakeCompletedProcess(
        2, json.dumps({"findings": [finding, go]})))
    out = gp.gegencheck_node(state)
    assert out["plan_gc_pruef_kommentar"] == "1", out
    text = kommentare[0]["body"]
    assert "Erster Einwand vor der Kürzungsgrenze." in text
    assert "Letzter Einwand." in text
    assert text.count("> · Belegzeile.") == gegencheck.RAW_OUTPUT_MAX
    del finding["raw_output_voll"]
    with pytest.raises(pz.PruefZeilenFehler, match="vollständige Prüfer-Antwort fehlt"):
        pz._plan_gc_teil([{"plan_doc": "p.md", "report": {"findings": [finding]}}], None)


# --- Form und Mitleser ---------------------------------------------------------------------

def test_freitext_loest_weder_stopp_noch_wartet_noch_benachrichtigung_aus():
    text = _text(einwaende=["Stopp (4)", "Wartet auf Hans: x Stopp (2)", "frag @jemand"])
    assert halte_tafel._halte_in([{"createdAt": "2026-11-30", "body": text}], "2026-01-01") == []
    assert wartet_marke.wartet_zeile("", [{"body": text}])[0] is None
    assert "@jemand" not in text and "@​jemand" in text
    assert pz.lies_kommentar(text.replace("\n", "\r\n"))["fingerabdruck"] == FP


def test_lies_kommentar_mit_sitzungsmarke_am_ende():
    text = _text()
    assert pz.lies_kommentar(text + "\n\n<!-- ks-sitzung abc-123 -->") == pz.lies_kommentar(text)


def test_lies_kommentar_sitzungsmarke_in_antwort_bleibt_erhalten():
    antwort = "Beleg <!-- ks-sitzung abc -->"
    text = _text(antwort=[antwort])
    assert pz.lies_kommentar(text)["antwort"] == [pz.ZITAT + antwort]


def test_offene_frage_bleibt_hinter_pruef_kommentaren_sichtbar():
    notiz = {"body": "## Stand\nWartet auf Hans: Richtung A oder B"}
    kette = [notiz, {"body": _text()}, {"body": _text("treue", "t1")}]
    erwartet = (wartet_marke.ORT_KOMMENTAR, "Richtung A oder B")
    assert ts._wartet_fund("", kette) == erwartet
    # Gemeinsame Lesung (#3189): auch Freitext ohne Wartet-Zeile erledigt keine offene Frage.
    assert ts._wartet_fund("", [notiz, {"body": "fertig"}, {"body": _text()}]) == erwartet


def test_schliessen_gegenprobe_zaehlt_pruef_kommentar_nicht_als_inhalt():
    assert schliessen_gegenprobe._inhaltlich(["## Stand\nfertig", _text()]) == ["## Stand\nfertig"]


@pytest.mark.parametrize("kaputt", [
    lambda t: t.replace("KS-PRUEFUNG v1", "KS-PRUEFUNG v2"),
    lambda t: t.replace(OFFEN + "\n", ""),
    lambda t: t.replace(OFFEN, OFFEN + "\n" + OFFEN),
    lambda t: t.replace("Antwort:", "Antwort"),
    lambda t: "> " + t,
])
def test_kaputter_pruef_kommentar_ist_nicht_lesbar_und_ein_mangel(kaputt, tmp_path):
    text = kaputt(_text())
    with pytest.raises(pz.PruefZeilenFehler):
        pz.lies_kommentar(text)
    maengel = ts._offene_marken_maengel(tmp_path, tmp_path, [], [{"body": text}], "42")
    assert len(maengel) == 1 and "nicht lesbar" in maengel[0]


@pytest.mark.parametrize("liste", ["x", [1], [{"body": 1}]])
def test_kaputte_kommentar_liste_beim_ticket_lesen_ist_lauter_abbruch(liste, capsys):
    antwort = FakeCompletedProcess(0, json.dumps(
        {"labels": [], "body": "", "comments": liste, "subIssues": None, "state": "OPEN"}))
    wm = SimpleNamespace(_gh=lambda *a, **k: antwort)
    stand = {}
    assert ts._ticket_lage(wm, ".", "42", stand) == (None, 2)
    assert "Kommentar-Liste" in capsys.readouterr().err
    maengel = ts._offene_marken_maengel(Path("."), Path("."), [], stand["kommentare"], "42")
    assert any("Kommentar-Liste" in m for m in maengel)


@pytest.mark.parametrize("liste", [None, "x", [{"id": 1}]])
def test_nicht_lesbare_kommentar_liste_ist_ein_mangel(liste, tmp_path):
    maengel = ts._offene_marken_maengel(tmp_path, tmp_path, [], liste, "42")
    assert len(maengel) == 1 and "Kommentar-Liste" in maengel[0]


# --- Handweg -------------------------------------------------------------------------------

@pytest.fixture
def hand(tmp_path, monkeypatch):
    (tmp_path / "42" / "docs").mkdir(parents=True)
    (tmp_path / "42" / "docs" / "p.md").write_text("# Plan\n", encoding="utf-8")
    (tmp_path / "einw.txt").write_text("keine\n", encoding="utf-8")
    kommentare = pruef_ticket_attrappe(monkeypatch, gp, nr=None)

    def lauf(*argv):
        return ts.main(["pruefung", "42", "--worktrees-dir", str(tmp_path), *argv])

    return tmp_path, kommentare, lauf


def _schreib_argv(tmp, fp):
    return ["--station", "audit", "--pruef-kennung", "abc123", "--plan-doc", "docs/p.md",
            "--urteil", "claude/m=GO", "--fundstelle", "a.log",
            "--einwaende-datei", str(tmp / "einw.txt"), "--fingerabdruck", fp]


def test_handweg_fingerabdruck_schreiben_und_doppel_schutz(hand, capsys):
    tmp, kommentare, lauf = hand
    assert lauf("--nur-fingerabdruck", "--plan-doc", "docs/p.md") == 0
    fp = capsys.readouterr().out.strip()
    assert fp == gp._plan_pruefwert(str(tmp / "42"), ["docs/p.md"])[0]
    assert lauf(*_schreib_argv(tmp, fp)) == 0 and lauf(*_schreib_argv(tmp, fp)) == 0
    (daten,) = [pz.lies_kommentar(k["body"]) for k in kommentare]
    assert daten["station"] == "audit" and daten["urteile"] == ["Prüfer: claude/m · Urteil: GO"]
    assert (tmp / "42" / "docs" / "p.md").read_text(encoding="utf-8") == "# Plan\n"


def test_handweg_geaenderter_plan_sendet_nichts(hand, capsys):
    tmp, kommentare, lauf = hand
    assert lauf("--nur-fingerabdruck", "--plan-doc", "docs/p.md") == 0
    fp = capsys.readouterr().out.strip()
    (tmp / "42" / "docs" / "p.md").write_text("# Anders\n", encoding="utf-8")
    assert lauf(*_schreib_argv(tmp, fp)) == 2
    assert "nichts gesendet" in capsys.readouterr().err and kommentare == []


@pytest.mark.parametrize("argv", [
    ["--station", "audit"], ["--nur-fingerabdruck"], ["--kommentar", "1"],
    ["--kommentar", "1", "--fuellstand", "x", "--urteil", "a=GO"],
])
def test_handweg_unvollstaendige_oder_gemischte_angaben(hand, capsys, argv):
    _tmp, kommentare, lauf = hand
    assert lauf(*argv) == 2
    assert "ABBRUCH: pruefung" in capsys.readouterr().err and kommentare == []


def test_nachtrag_aendert_nur_fuellstand_bzw_antwort(tmp_path, monkeypatch, capsys):
    gespeichert = {"body": _text(einwaende=["E1"]), "issue_url": "https://x/repos/o/r/issues/42"}
    aufrufe = []

    def gh(*args, **kw):
        aufrufe.append(args)
        if "PATCH" in args:
            pfad = args[args.index("--input") + 1]
            gespeichert["body"] = json.loads(Path(pfad).read_text(encoding="utf-8"))["body"]
        return json.dumps(gespeichert)

    monkeypatch.setattr(ts, "_gh", gh)
    antwort = tmp_path / "a.txt"
    antwort.write_text("E1: E1 -> belegt in a.py:1\n", encoding="utf-8")
    alt = gespeichert["body"].split("\n")
    assert ts.main(["pruefung", "42", "--kommentar", "7", "--fuellstand", "41 % · get_usage",
                    "--antwort-datei", str(antwort)]) == 0
    neu = gespeichert["body"].split("\n")
    assert [(a, n) for a, n in zip(alt, neu) if a != n] == [
        (OFFEN, "Füllstand: 41 % · get_usage"), ("> · offen", "> · E1: E1 -> belegt in a.py:1")]
    assert len(neu) == len(alt)
    # V7: B′3 E14 nennt das Ticket-Repo statt der cwd-Platzhalter; PATCH bleibt geprueft.
    assert aufrufe[-1][:4] == ("api", "--method", "PATCH", "repos/Hans-Henschel/kalter-stern/issues/comments/7")
    # fremdes Ticket und Nicht-Pruef-Kommentar: kein PATCH
    for feld, wert in (("issue_url", "https://x/repos/o/r/issues/420"), ("body", "Notiz")):
        gespeichert.update({"issue_url": "https://x/repos/o/r/issues/42", feld: wert})
        aufrufe.clear()
        assert ts.main(["pruefung", "42", "--kommentar", "7", "--fuellstand", "x"]) == 2
        assert not any("PATCH" in a for a in aufrufe)


# --- Landen (echter Unterprozess) ------------------------------------------------------------

API_ZWEIG = (
    'elif argv[:1] == ["api"] and "issues/comments/" in " ".join(argv):\n'
    '    pfad = next(a for a in argv if "issues/comments/" in a)\n'
    '    ende = "issuecomment-" + pfad.rsplit("/", 1)[1]\n'
    '    k = next(k for k in s["issues"]["42"]["comments"] if k["url"].endswith(ende))\n'
    '    if "PATCH" in argv:\n'
    '        with open(argv[argv.index("--input") + 1], encoding="utf-8") as fh:\n'
    '            k["body"] = json.load(fh)["body"]\n'
    '    print(json.dumps({"body": k["body"], "issue_url": "https://x/repos/o/r/issues/42"}))\n'
    'elif argv[:1] == ["api"]:'
)


def _kommentare_setzen(w, kommentare):
    s = (json.loads(w["state"].read_text(encoding="utf-8")) if w["state"].exists()
         else {"prs": [], "calls": [], "merges": []})
    s.setdefault("issues", {}).setdefault("42", {})["comments"] = kommentare
    w["state"].write_text(json.dumps(s), encoding="utf-8")


@pytest.mark.schwer(
    warum_nicht_leichter="faehrt `landen --nur-pruefen` und den Nachtrag als Unterprozess in der Git-Welt",
    zustaendig="Ticket 3187 / W5",
)
def test_landen_marke_nachtrag_kaputter_kommentar_liste_und_altzeile(welt):
    w = welt
    ordner = ticket(w)
    fake = w["tmp"] / "fake_gh.py"
    basis = fake.read_text(encoding="utf-8")
    assert basis.count('elif argv[:1] == ["api"]:') == 1
    fake.write_text(basis.replace('elif argv[:1] == ["api"]:', API_ZWEIG), encoding="utf-8")
    url = "https://github.com/o/r/issues/42#issuecomment-111"

    def pruefen():
        return tool(w, "landen", "42", "--nur-pruefen", echt=True)

    _kommentare_setzen(w, [{"url": url, "body": _text()}])
    p = pruefen()
    assert p.returncode == 2 and OFFEN in p.stderr and url in p.stderr, p.stdout + p.stderr
    assert "pruefung 42 --kommentar 111 --fuellstand" in p.stderr
    p = tool(w, "pruefung", "42", "--kommentar", "111", "--fuellstand", "41 % · get_usage", echt=True)
    assert p.returncode == 0, p.stdout + p.stderr
    p = pruefen()
    assert p.returncode == 0 and OFFEN not in p.stderr, p.stdout + p.stderr
    _kommentare_setzen(w, [{"url": url, "body": "KS-PRUEFUNG kaputt"}])
    p = pruefen()
    assert p.returncode == 2 and "nicht lesbar" in p.stderr, p.stdout + p.stderr
    for kaputte_liste in (None, "x", [1]):
        _kommentare_setzen(w, kaputte_liste)
        p = pruefen()
        assert p.returncode == 2 and "Kommentar-Liste" in p.stderr, p.stdout + p.stderr
        assert "Traceback" not in p.stderr, p.stderr
    _kommentare_setzen(w, [])
    _plan_im_ticket(w, ordner, pruefe_zeile("claude/a · " + OFFEN))
    p = pruefen()
    assert p.returncode == 2 and "BAUPLAN_E5_probe.md" in p.stderr, p.stdout + p.stderr


# --- Lande-Sperre kontra (#5625 W12-C1) -------------------------------------------------------

PLAN = VORHABEN + "/BAUPLAN_K.md"
GEMESSEN = "10 % · test"


def _plan(*zeilen, ticket="42", satz="Text."):
    tabelle = "".join("| %s | tut | %s | %s |\n" % z for z in zeilen)
    return ("# BAUPLAN K\n\n**Ticket:** #%s\n\n## Übersicht\n\n%s\n\n"
            "| Welle | Was | notwendigkeit | Status |\n|---|---|---|---|\n%s" % (ticket, satz, tabelle))


E1 = ("Liste (E1)", "muss", "offen")
E2 = ("Sperre (E2)", "muss", "offen")
E3 = ("Doku (E3)", "muss", "offen")


def _kontra(text, liste=None, urteil="auswertbar=ja, Angriffs-Zeilen=1", pfad=PLAN):
    """Kontra-Kommentar zur Fassung `text`; `liste=None` = alter Kommentar ohne Bauteil-Liste."""
    felder = {} if liste is None else {"bauteile": {pfad: liste}}
    return {"url": "https://github.com/o/r/issues/42#issuecomment-1", "body": _text(
        "kontra", "k1", urteil, plan_paare=[(pfad, pz.inhalt_hash(text))], fuellstand=GEMESSEN,
        **felder)}


def _repo(tmp_path, plaene_auf_main):
    r = _b4._init_repo(tmp_path / "repo", zweig=None)
    for pfad, text in plaene_auf_main.items():
        _commit(r, pfad, text)
    _b4._git(r, "push", "origin", "main")
    _b4._git(r, "checkout", "-b", "ticket/42-x")
    return r


def _commit(r, pfad, text):
    _b4._schreibe(r / pfad, text)
    _b4._git(r, "add", "--", pfad)
    _b4._git(r, "commit", "-m", "Plan")


def _ohne_nebenwege(monkeypatch):
    """Alles um die Station herum (gh, Beispiele, Audit, Papiere) ist nicht Gegenstand."""
    monkeypatch.setattr(ts, "_uebergabe_lesen", lambda *a, **k: (None, ""))
    monkeypatch.setattr(ts, "_beispiele_pruefen", lambda *a, **k: (0, ""))
    monkeypatch.setattr(ts, "_werkzeug_in_kalter_stern", lambda *a, **k: ("", "", ""))
    monkeypatch.setattr(ts, "_papiere_form", lambda *a, **k: iter(()))
    monkeypatch.setattr(ts, "_karten_freigabe", lambda *a: iter(()))     # eigene Faelle: test_landen_zielkarte.py
    monkeypatch.setattr(ts, "_landen_park_hinweis", lambda *a, **k: [])
    monkeypatch.setattr(ts, "_audit_kommentare_lesen", lambda *a, **k: [])
    monkeypatch.setattr(ts, "_audit_funde_maengel", lambda *a, **k: [])


@pytest.fixture
def reihe(monkeypatch, capsys):
    """Die echte Formpruefung `_pruefreihe` bis FORM_ENDE: (Zahl Maengel, stderr, stdout)."""
    _ohne_nebenwege(monkeypatch)
    args = SimpleNamespace(beispiele_hans_go=None, tafel_gilt=False, tests=[], worktrees_dir=None)

    def lauf(ordner, kommentare):
        capsys.readouterr()
        stand = {"fremd": False, "lage_rc": 0, "kommentare": kommentare}
        maengel = 0
        for stueck in ts._pruefreihe(args, ordner, "ticket/42-x", "42", ordner, stand, nur_pruefen=True):
            if stueck is ts.FORM_ENDE:
                break
            maengel += 1
        aus = capsys.readouterr()
        return maengel, aus.err, aus.out

    return lauf


def test_kontra_station_neuer_plan_ohne_kommentar_ist_mangel(tmp_path, reihe):
    r = _repo(tmp_path, {})
    _commit(r, PLAN, _plan(E1, E2))
    zahl, err, _out = reihe(r, [])
    assert zahl == 1, err
    assert PLAN in err and "offen: E1; E2." in err
    assert "kontra.py run" in err and "pruefung 42" in err and "--station kontra" in err


def test_kontra_station_liste_deckt_umformulieren_und_streichen(tmp_path, reihe):
    alt = VORHABEN + "/BAUPLAN_ALT.md"
    r = _repo(tmp_path, {alt: _plan(E1, E2)})
    geprueft = _plan(E1, E2)
    _commit(r, PLAN, _plan(("Liste neu gesagt (E1)", "muss", "erledigt"), satz="Anders."))
    _commit(r, alt, _plan(("Liste (E1)", "muss", "erledigt"), satz="Stand 2."))   # ohne Kommentar frei
    zahl, err, _out = reihe(r, [_kontra(geprueft, ["E1", "E2"])])
    assert zahl == 0, err


def test_kontra_station_umbenennung_ohne_kennung_nur_hinweis(tmp_path, reihe):
    r = _repo(tmp_path, {PLAN: _plan(("Alpha", "muss", "offen"), ("Beta", "muss", "offen"))})
    _commit(r, PLAN, _plan(("Alpha", "muss", "offen"), ("Gamma ′ neu", "muss", "offen")))
    zahl, err, out = reihe(r, [])
    assert zahl == 0, err
    assert "HINWEIS" in out and "alt: Beta; neu: Gamma" in out


def test_kontra_station_zuwachs_nennt_genau_das_neue(tmp_path, reihe):
    spaeter = ("Spaeter (E4)", "soll", "offen")
    r = _repo(tmp_path, {PLAN: _plan(E1, E2, spaeter)})
    welle = ("[Welle (E9)](BAUPLAN_X_W2.md)", "muss", "offen")   # jener Plan wird selbst geprueft
    _commit(r, PLAN, _plan(E1, E2, E3, spaeter, welle))
    alt = _kontra(_plan(E1, E2, spaeter), ["E1", "E2"])
    zahl, err, _out = reihe(r, [alt])
    assert zahl == 1 and "offen: E3." in err, err
    assert reihe(r, [alt, _kontra(_plan(E3), ["E3"])])[0] == 0          # Vereinigung der Listen
    _commit(r, PLAN, _plan(E1, E2, ("Spaeter (E4)", "**muss**", "offen")))
    zahl, err, _out = reihe(r, [alt])
    assert zahl == 1 and "offen: E4." in err, err
    _commit(r, PLAN, _plan(E1, E2, E3, ("Spaeter (E4)", "muss", "offen")))
    zahl, err, _out = reihe(r, [alt, _kontra(_plan(E3), ["E3"])])      # geprueftes E3 ist nicht offen
    assert zahl == 1 and "offen: E4." in err, err

    # Neuer Plan: nach Kontra zu E1; E2 kommt E3 dazu, genannt wird nur E3.
    (tmp_path / "neu").mkdir()
    r = _repo(tmp_path / "neu", {})
    _commit(r, PLAN, _plan(E1, E2, E3))
    zahl, err, _out = reihe(r, [_kontra(_plan(E1, E2), ["E1", "E2"])])
    assert zahl == 1 and "offen: E3." in err, err

    # Plan, der nur im Merge-Commit dazukommt; origin/main ist Vorfahr von HEAD (landen rebased nicht).
    (tmp_path / "merge").mkdir()
    r = _repo(tmp_path / "merge", {})
    _b4._git(r, "checkout", "-b", "neben")
    _commit(r, "docs/neben.md", "neben\n")
    _b4._git(r, "checkout", "ticket/42-x")
    _commit(r, "docs/zweig.md", "zweig\n")
    _b4._git(r, "merge", "--no-ff", "--no-commit", "neben")
    _b4._schreibe(r / PLAN, _plan(E1))
    _b4._git(r, "add", "--", PLAN)
    _b4._git(r, "commit", "-m", "Merge")
    zahl, err, _out = reihe(r, [])
    assert zahl == 1 and PLAN in err and "offen: E1." in err, err


def test_kontra_station_ausfall_zaehlt_nicht_nogo_zaehlt(tmp_path, reihe):
    r = _repo(tmp_path, {})
    text = _plan(E1)
    _commit(r, PLAN, text)
    for urteil in ("auswertbar=nein, Lauf-Status=timeout", "fehlt: kein auswertbares Urteil",
                   "ohne Verdikt"):
        zahl, err, _out = reihe(r, [_kontra(text, ["E1"], urteil)])
        assert zahl == 1 and "Station kontra fehlt" in err, (urteil, err)
    for urteil in ("NO-GO", "GO", "auswertbar=ja, Angriffs-Zeilen=0"):
        assert reihe(r, [_kontra(text, ["E1"], urteil)])[0] == 0, urteil


def test_kontra_station_alter_kommentar_ohne_liste(tmp_path, reihe):
    alt = VORHABEN + "/BAUPLAN_ALT.md"
    r = _repo(tmp_path, {alt: _plan(E1)})
    _commit(r, PLAN, _plan(E1, E2))
    zahl, err, out = reihe(r, [_kontra(_plan(E1))])
    assert zahl == 0 and "Bauteile nicht vergleichbar" in out, err
    _commit(r, alt, _plan(E1, E3))
    zahl, err, _out = reihe(r, [_kontra(_plan(E1)), _kontra(_plan(E1), pfad=alt)])
    assert zahl == 1 and alt in err and "offen: E3." in err, err


def test_kontra_station_plan_ticket_und_unlesbares_ticket(tmp_path, reihe, monkeypatch):
    zweiter = VORHABEN + "/BAUPLAN_L.md"
    r = _repo(tmp_path, {})
    text = _plan(E1, ticket="77")
    _commit(r, PLAN, text)
    _commit(r, zweiter, text)
    am_plan_ticket = [_kontra(text, ["E1"]), _kontra(text, ["E1"], pfad=zweiter)]
    abrufe = []

    def gh(*args, **kwargs):
        abrufe.append(args)
        return json.dumps({"comments": am_plan_ticket})

    monkeypatch.setattr(ts, "_gh", gh)
    zahl, err, _out = reihe(r, [])
    assert zahl == 0, err
    assert abrufe == [("issue", "view", "77", "--json", "comments")]      # einmal je Ticket
    kaputt = {"url": am_plan_ticket[0]["url"], "body": "KS-PRUEFUNG kaputt"}
    monkeypatch.setattr(ts, "_gh", lambda *a, **k: json.dumps({"comments": am_plan_ticket + [kaputt]}))
    zahl, err, out = reihe(r, [])                       # gedeckt: lauter Hinweis, kein Mangel
    assert zahl == 0 and "HINWEIS" in out and "1 Pruef-Kommentar(e) an Ticket #77" in out, (err, out)
    monkeypatch.setattr(ts, "_gh", lambda *a, **k: json.dumps({"comments": [kaputt]}))
    zahl, err, _out = reihe(r, [])                      # ohne Deckung: Mangel
    assert zahl == 2 and "nicht lesbar" in err, err
    monkeypatch.setattr(ts, "_gh", lambda *a, **k: sys.exit("gh aus"))
    zahl, err, _out = reihe(r, [])
    assert zahl == 2 and "Ticket #77 nicht lesbar: gh aus" in err, err
    zahl, err, _out = reihe(r, None)                                      # Lande-Ticket unlesbar
    assert "Station kontra: Kommentar-Liste von Ticket #42 nicht lesbar" in err, err
    (r / PLAN).write_bytes(b"\xff\xfe kein utf-8")
    _b4._git(r, "commit", "-am", "kaputt")
    zahl, err, _out = reihe(r, am_plan_ticket)
    assert zahl == 1 and "Plan nicht lesbar" in err, err
    _b4._git(r, "update-ref", "-d", "refs/remotes/origin/main")           # keine Basis
    zahl, err, _out = reihe(r, am_plan_ticket)
    assert zahl == 1 and "nicht pruefbar" in err, err


def test_kontra_station_umbenannter_plan(tmp_path, reihe):
    neu = VORHABEN + "/bau-system/1-neu/BAUPLAN_K.md"
    text = _plan(E1, E2, satz="\n".join("Zeile %d bleibt." % i for i in range(20)))
    r = _repo(tmp_path, {PLAN: text})
    (r / neu).parent.mkdir(parents=True)
    _b4._git(r, "mv", PLAN, neu)
    _b4._git(r, "commit", "-m", "Umzug")
    zahl, err, _out = reihe(r, [])
    assert zahl == 0, err
    _commit(r, neu, text.replace("offen", "erledigt"))
    zahl, err, _out = reihe(r, [])
    assert zahl == 0, err
    _commit(r, neu, text + "| %s | tut | %s | %s |\n" % E3)
    zahl, err, _out = reihe(r, [])
    assert zahl == 1 and neu in err and "offen: E3." in err and "neuer Plan" not in err, err


def test_kontra_station_zwei_ordner(umgebung, monkeypatch, capsys):
    """Echter Ablauf `landen --nur-pruefen`: Ordner- und Rollenwahl laufen ungeaendert."""
    code, papier = _b4._paar(umgebung, monkeypatch)
    plan = VORHABEN + "/bau-system/9201-probe/BAUPLAN_B4_Probe.md"    # gueltiger Vorhaben-Ordner
    _commit(papier, plan, _plan(E1, ticket=_b4.NR))
    _ohne_nebenwege(monkeypatch)
    monkeypatch.setattr(ts, "_ticket_lage", lambda wm, ordner, nr, stand: (
        stand.update(kommentare=[]) or False, 0))
    monkeypatch.setattr(ts, "_seitenstand", lambda *a, **k: "OFFEN")
    monkeypatch.setattr(ts, "_projekt_repo_erreichbar", lambda *a: None)     # sonst echtes `gh repo view`
    monkeypatch.setattr(ts, "_ersatz_landen", lambda *a, **k: None)
    monkeypatch.setattr(ts, "_gitleaks_pruefen", lambda *a, **k: iter(()))
    monkeypatch.setattr(ts, "_fremd_pruefart", lambda *a, **k: ("gehostet", ""))
    monkeypatch.setattr(ts, "_fremd_gehostet_melden", lambda *a, **k: None)
    monkeypatch.setattr(ts, "_landen_vermerke", lambda *a, **k: None)
    basis = ["--nur-pruefen", "--worktrees-dir", str(umgebung)]
    zahl = ts.main(["landen", _b4.NR, "--papier", *basis])
    err = capsys.readouterr().err
    assert zahl == 2 and plan in err and "offen: E1." in err, err
    assert '--worktrees-dir "%s"' % papier.parent.as_posix() in err, err
    zahl = ts.main(["landen", _b4.NR, *basis])
    err = capsys.readouterr().err
    assert zahl == 0 and "Station kontra" not in err, err


def test_bauteil_liste_schreiben_lesen_nachtrag(hand, capsys):
    namen = ["E1", "a; b · 100% @jemand", "Name ohne Kennung"]
    body = _text("kontra", "k1", plan_paare=[("docs/p.md", "b" * 64)], bauteile={"docs/p.md": namen},
                 einwaende=["KS-BAUTEILE docs/p.md · E99"])
    daten = pz.lies_kommentar(body)
    assert daten["bauteile"] == {"docs/p.md": namen}
    assert daten["einwaende"] == ["> · KS-BAUTEILE docs/p.md · E99"]     # Pruefer-Text, keine Liste
    assert "@jemand" not in body
    nachtrag = pz.ersetze_antwort(pz.ersetze_fuellstand(body, "1 % · x"), ["ja"])
    assert pz.lies_kommentar(nachtrag)["bauteile"] == {"docs/p.md": namen}
    assert pz.lies_kommentar(_text())["bauteile"] == {}
    assert pz.lies_kommentar(_text())["einwaende"] == ["> · keine"]

    tmp, kommentare, lauf = hand                                           # Handweg schreibt sie
    (tmp / "42" / "docs" / "p.md").write_text(_plan(E1, E2), encoding="utf-8")
    assert lauf("--nur-fingerabdruck", "--plan-doc", "docs/p.md") == 0
    fp = capsys.readouterr().out.strip()
    assert lauf(*_schreib_argv(tmp, fp)) == 0
    assert pz.lies_kommentar(kommentare[0]["body"])["bauteile"] == {"docs/p.md": ["E1", "E2"]}


_KOPF = "| Welle | Was | notwendigkeit | Status |\n|---|---|---|---|\n"


@pytest.mark.parametrize("text, schluessel", [
    # ohne aeussere Striche; Spaltenkoepfe wie in echten Plaenen
    ("Bauteil | notwendigkeit:\n---|---\nA (E1) | muss\nE2 | muss\n", ["E1", "E2"]),
    ("| Bauteil | Notwendigkeit / Triage |\n|--|--|\n| E1 | muss |\n", ["E1"]),
    ("Bauteil | notwendigkeit (Vorschlag)\n:--|--:\nE1 | **muss**\n", ["E1"]),
    # Backticks hinter dem Zaun: kein Code-Zaun
    ("``` so `nicht` ```\n\n" + _KOPF + "| E1 | tut | muss | x |\n", ["E1"]),
    # nur der nackte Zaun gleicher Art und Laenge schliesst
    ("````\n```\n~~~~\n```` text\n" + _KOPF + "| E8 | tut | muss | x |\n````\n"
     + _KOPF + "| E1 | tut | muss | x |\n", ["E1"]),
    # HTML-Kommentare zaehlen nicht, `<!--` als Code oeffnet keinen
    ("<!--\n" + _KOPF + "| E8 | tut | muss | x |\n-->\n" + _KOPF
     + "<!-- | E9 | tut | muss | x | -->\n| E1 | tut | muss | x |\n", ["E1"]),
    ("Marke `<!--` im Satz.\n<!-- a --> <!-- b\n-->\n" + _KOPF + "| E1 | tut | muss | x |\n", ["E1"]),
    # leere erste Zelle
    (_KOPF + "|  | Liste | muss | x |\n|  |  | muss |  |\n", ["Liste", "(Zeile ohne Namen)"]),
    # Nummernspalte ist nie der Name; bleibt nur die Zahl, gilt sie
    ("| Nr | Etappe | notwendigkeit |\n|--|--|--|\n| 1 | Farbe (E2) | muss |\n| 2. |  | muss |\n"
     "| # | Liste | muss |\n| 4 | [Welle](BAUPLAN_X_W2.md) | muss |\n", ["E2", "2.", "Liste"]),
    # Tabelle im Zitat-Block
    ("> | Bauteil | notwendigkeit |\n> |---|---|\n> | E1 | muss |\n", ["E1"]),
    # Zaun hinter Listen- und Zitat-Zeichen
    ("- ```bash\n  x\n  ```\n\n" + _KOPF + "| E1 | tut | muss | x |\n", ["E1"]),
    ("> ```\n> | B | notwendigkeit |\n> |--|--|\n> | E8 | muss |\n> ```\n\n" + _KOPF
     + "| E1 | tut | muss | x |\n", ["E1"]),
    ("> ```\n> x\n\n" + _KOPF + "| E1 | tut | muss | x |\n", ["E1"]),   # Zitat-Ende schliesst
    ("```\n> ```\n" + _KOPF + "| E8 | tut | muss | x |\n```\n", []),     # Zitat schliesst nicht
    # Link auf eine andere Plan-Datei nimmt die Zeile aus, der Link auf den Plan selbst nicht
    (_KOPF + "| [GL (E8)](x/BAUPLAN_PC-01_GL-2e.md) | t | muss | x |\n"
     "| [hier (E1)](BAUPLAN_K.md#e1) | t | muss | x |\n| [da (E2)](#e2) | t | muss | x |\n",
     ["E1", "E2"]),
    # Schreibweisen der Zelle `notwendigkeit`
    (_KOPF + "| E1 | t | notwendigkeit: muss | x |\n| E2 | t | ✅ muss | x |\n"
     "| E3 | t | _muss_ | x |\n| E8 | t | soll (in Welle 2: muss) | x |\n", ["E1", "E2", "E3"]),
    # Durchgestrichenes in `notwendigkeit` faellt samt Inhalt weg, die Namens-Zelle bleibt
    (_KOPF + "| E1 | t | ~~soll~~ **muss** | x |\n| E8 | t | ~~muss~~ soll | x |\n"
     "| E9 | t | ~~muss~~ | x |\n| ~~E2~~ alt | t | muss | x |\n", ["E1", "E2"]),
])
def test_bauteile_tabellenformen(text, schluessel):
    assert [s for s, _k in pz.bauteile_aus_text(text, "BAUPLAN_K.md")] == schluessel


def test_kontra_station_vorgaenger_und_dateiname(tmp_path, reihe, monkeypatch):
    monkeypatch.setattr(ts, "_gh", lambda *a, **k: json.dumps({"comments": []}))
    alt, neu = VORHABEN + "/BAUPLAN_ALT.md", VORHABEN + "/BAUPLAN_NEU.md"
    satz = "\n".join("Zeile %d bleibt." % i for i in range(20))

    def umzug(ordner, ticket):
        (tmp_path / ordner).mkdir()
        r = _repo(tmp_path / ordner, {alt: _plan(E1, satz=satz)})
        _b4._git(r, "mv", alt, neu)
        _commit(r, neu, _plan(E1, satz=satz, ticket=ticket))
        return r

    am_vorgaenger = [_kontra(_plan(E1), ["E1"], pfad=alt)]
    zahl, err, _out = reihe(umzug("fremd", "99"), am_vorgaenger)      # fremder Vorgaenger
    assert zahl == 1 and neu in err and "neuer Plan" in err, err
    r = umzug("gleich", "42")                                         # gleiches Ticket: Umbenennung
    _commit(r, neu, _plan(E1, E2, satz=satz))
    zahl, err, _out = reihe(r, am_vorgaenger)
    assert zahl == 1 and "offen: E2." in err and "neuer Plan" not in err, err

    # Inhaltsgleich unter fremdem Namen: mit gemeinsamem Ticket frei, ohne Ticket-Zeile neuer Plan.
    mit = _plan(E1, satz=satz)
    for ordner, text, erwartet in (("exakt_gleich", mit, 0),
                                   ("exakt_fremd", mit.replace("**Ticket:** #42\n", ""), 1)):
        (tmp_path / ordner).mkdir()
        r = _repo(tmp_path / ordner, {alt: text})
        _b4._git(r, "mv", alt, neu)
        _b4._git(r, "commit", "-m", "Umzug")
        zahl, err, _out = reihe(r, [])
        assert zahl == erwartet, (ordner, err)
    assert neu in err and "neuer Plan" in err, err

    (tmp_path / "name").mkdir()
    r = _repo(tmp_path / "name", {})
    text = _plan(E1)
    _commit(r, PLAN, text)
    assert reihe(r, [_kontra(text, ["E9"], pfad=VORHABEN + "/BAUPLAN_ENTWURF.md")])[0] == 0   # gleiche Fassung
    assert reihe(r, [_kontra(_plan(E2), ["E1"], pfad=VORHABEN + "/BAUPLAN_ENTWURF.md")])[0] == 1
    assert reihe(r, [_kontra(_plan(E2), ["E1"], pfad=VORHABEN + "/bauplan_k.md")])[0] == 0    # Schreibweise

    # Im Ticket umbenannt, dann geaendert: der fruehere Name zaehlt, ein fremder Vorgaenger nicht.
    for ordner, ticket, erwartet in (("kette", "42", 0), ("kette_fremd", "99", 1)):
        (tmp_path / ordner).mkdir()
        r = _repo(tmp_path / ordner, {})
        _commit(r, alt, _plan(E1, satz=satz))
        _b4._git(r, "mv", alt, neu)
        _b4._git(r, "commit", "-m", "Umzug")
        _commit(r, neu, _plan(E1, satz=satz + " Neu.", ticket=ticket))
        zahl, err, _out = reihe(r, [_kontra(_plan(E1), ["E1"], pfad=alt)])
        assert zahl == erwartet, (ordner, err)

    # Zwei Vorgaenger: netto paart Git den fremden (aehnlicher), die Kette des Zweigs den eigenen.
    fremd = VORHABEN + "/BAUPLAN_FREMD.md"
    anders = "\n".join("Anderer Satz %d." % i for i in range(20))
    (tmp_path / "zwei").mkdir()
    r = _repo(tmp_path / "zwei", {alt: _plan(E1, satz=anders), fremd: _plan(E1, satz=satz, ticket="99")})
    _b4._git(r, "mv", alt, neu)
    _b4._git(r, "commit", "-m", "Umzug")
    _b4._git(r, "rm", fremd)
    _commit(r, neu, _plan(E1, satz=satz))
    umzuege = ts._beispiele_verschiebungen(r, "origin/main")
    assert list(umzuege) == [fremd, alt], umzuege                        # Aufbau: fremder zuerst
    zahl, err, _out = reihe(r, [])
    assert zahl == 0, err

    # Testdaten und Archiv sind keine Plaene; der Rueckzug aus dem Archiv wird verglichen.
    archiv = ARCHIV + "/BAUPLAN_ALT.md"
    (tmp_path / "archiv").mkdir()
    r = _repo(tmp_path / "archiv", {archiv: _plan(E1, satz=satz)})
    _commit(r, "tests/fixtures/x/BAUPLAN_F.md", _plan(E3))
    _commit(r, ARCHIV + "/BAUPLAN_WEG.md", _plan(E3))
    zahl, err, _out = reihe(r, [])
    assert zahl == 0, err
    (r / alt).parent.mkdir(parents=True, exist_ok=True)
    _b4._git(r, "mv", archiv, alt)
    _commit(r, alt, _plan(E1, E2, satz=satz))
    zahl, err, _out = reihe(r, [])
    assert zahl == 1 and alt in err and "offen: E2." in err, err


def test_kontra_station_gleiche_namen_zaehlen(tmp_path, reihe):
    eins = ("Gleich", "muss", "offen")
    r = _repo(tmp_path, {PLAN: _plan(eins, E1)})
    text = _plan(eins, eins, E1, satz="Neu.")
    _commit(r, PLAN, text)
    assert pz.plan_stand_mit_bauteilen(r, [PLAN])[2] == {PLAN: ["Gleich", "Gleich", "E1"]}
    alt = _kontra(_plan(eins, E1), ["Gleich", "E1"])
    zahl, err, _out = reihe(r, [alt, alt])                 # hoechste Anzahl je Kommentar, keine Summe
    assert zahl == 1 and "offen: Gleich." in err, err
    assert reihe(r, [alt, _kontra(_plan(eins), ["Gleich", "Gleich"])])[0] == 0


def test_kontra_station_gleiche_kennung_in_einer_tabelle(tmp_path, reihe):
    eins, zwei = ("MT7 E1 Lesen", "muss", "offen"), ("MT7 E2 Schreiben", "muss", "offen")
    r = _repo(tmp_path, {PLAN: _plan(eins)})
    detail = "\n## Detail\n\n" + _KOPF + "| MT7 im Detail | tut | muss | x |\n"
    _commit(r, PLAN, _plan(("MT7 anders gesagt", "muss", "offen")) + detail)   # Uebersicht + Detail
    zahl, err, _out = reihe(r, [])
    assert zahl == 0, err
    _commit(r, PLAN, _plan(eins, zwei) + detail)
    assert pz.plan_stand_mit_bauteilen(r, [PLAN])[2] == {PLAN: ["MT7", "MT7"]}
    einmal = _kontra(_plan(eins), ["MT7"])
    zahl, err, _out = reihe(r, [einmal, einmal])
    assert zahl == 1 and "MT7 (Anzahl alt 1, neu 2)" in err, err
    assert reihe(r, [_kontra(_plan(zwei), ["MT7", "MT7"])])[0] == 0
