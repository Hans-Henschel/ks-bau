"""E3 (SYS-MODELLWAHL-NEU-01 W-MW-2): Modellwahl mit festem Kontingent-Stand.

Fester Leser-Ersatz im selben Prozess; Orca wird nie gerufen. Die Tests fangen
das Verhalten der Wahl bei fester Leser-Ausgabe, nicht falsche Zahlen aus Orca
und keinen Anmeldungswechsel am Rechner.
"""
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import subprocess
import sys
from zoneinfo import ZoneInfo

import pytest

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import kontingent_stand as ks  # noqa: E402
import gegencheck as gc  # noqa: E402
import eskalation as es  # noqa: E402
import build  # noqa: E402
import pruefer_rotation as pr  # noqa: E402
import graph_prototype_w_graph2 as gp  # noqa: E402
import model_registry as mr  # noqa: E402
import modellkarte as mk  # noqa: E402

ZONE = ZoneInfo("Europe/Berlin")
A = ("opencode", "openai/gpt-x")
A2 = ("opencode", "openai/gpt-y")
B = ("opencode", "opencode-go/deepseek-x")
C = ("agy", "agy/gemini-x")
CL = ("claude", "claude-sonnet-x")
R = ("opencode", "opencode/reserve-x")

FAM = {"openai/gpt-x": "openai", "openai/gpt-y": "openai",
       "opencode-go/deepseek-x": "deepseek", "agy/gemini-x": "google",
       "claude-sonnet-x": "anthropic", "opencode/reserve-x": "deepseek"}

KARTE = {(cli, model): {"freigabe": {"pruefung", "bau"}, "basismodell": model}
         for cli, model in (A, A2, B, C, CL, R)}


def _wahl_sperren(monkeypatch):
    # 4b liest den Roh-Snapshot; derselbe feste Merker-Stand wie die Alt-Naht.
    leser = pr.lies_sperren
    monkeypatch.setattr(pr, "_lies_roh", lambda *a: {"gesperrt": leser()})
    monkeypatch.setattr(pr, "sperren_auswerten", lambda roh: roh["gesperrt"])


def _routing_karte(traeger):
    return {p: dict(u, freigabe=set(u["freigabe"]) | ({"routing"} if p in traeger else set()))
            for p, u in KARTE.items()}


def _paare(paare):
    return [{"cli": cli, "model": model} for cli, model in paare]


def _zeile(anbieter="ChatGPT/Codex", fenster="Woche", prozent=100,
           stand_alter_h=1, reset_in_h=18):
    jetzt = datetime.now(ZONE)
    return dict(anbieter=anbieter, fenster=fenster, prozent=prozent,
                stand=(jetzt - timedelta(hours=stand_alter_h)).isoformat(),
                reset=(jetzt + timedelta(hours=reset_in_h)).isoformat())


def _stand(*zeilen, konten=None):
    return dict(lesbar=True, hinweis="", konten=list(konten or []),
                anbieter=list(zeilen), kurze_fenster=[])


def _leser(monkeypatch, daten=None, fehler=None, aufrufe=None):
    monkeypatch.delenv("KS_KONTINGENT_LESEN", raising=False)

    def lesen(**kwargs):
        if aufrufe is not None:
            aufrufe.append(kwargs)
        if fehler is not None:
            raise fehler
        return daten

    monkeypatch.setattr(ks, "lesen", lesen)


@pytest.fixture
def welt(monkeypatch, tmp_path):
    monkeypatch.setattr(mr, "hersteller", lambda m: (FAM.get(str(m)), "test"))
    monkeypatch.setattr(mr, "pruefe_modellname", lambda *a: (True, ""))
    monkeypatch.setattr(gc, "_gesperrt_grund", lambda cli: None)
    monkeypatch.setattr(gc, "familien_drift_melder", lambda **kw: None)
    monkeypatch.setattr(gc, "_zen_reserve_default", lambda: [])
    monkeypatch.setattr(gc, "_ausfall_akten", lambda *a, **k: None)
    monkeypatch.setattr(gc, "_pruefkarte",
                        lambda karte_fn=None: {k: dict(v) for k, v in KARTE.items()})
    monkeypatch.setattr(es, "_bau_freigabe_quelle",
                        lambda: {k: set(v["freigabe"]) for k, v in KARTE.items()})
    monkeypatch.setattr(pr, "_kategorie_quelle", lambda: {})
    # 4b: bisherige Karten-Grenze speist nun die gemeinsame Wahl.
    monkeypatch.setattr(build, "_bau_karte", lambda melder=None: KARTE)
    monkeypatch.setattr(mk, "kategorie_quelle", lambda: build._bau_karte())
    import pruef_freigabe
    monkeypatch.setattr(pruef_freigabe, "freigabe_gueltig", lambda basis, art: (True, ""))
    return tmp_path


# --- Test-Helfer fuer den Eskalations-Ersatz ---------------------------------
def _state(**kw):
    st = {
        "welle_id": "TEST-wahl", "set_id": "ticket-5534", "native": "claude",
        "build_returncode": 0, "test_returncode": 0, "test_commit_sha": "abc123",
        "test_gate_ok": True, "test_output_tail": [], "pruefen_returncode": None,
        "stufe": 0, "versuche_inhalt": 0, "versuche_infra": 0,
        "versuche_stale": 0, "modell_wechsel": 0, "fingerprint_historie": [],
        "pruefer_override": [], "effort_override": [], "lauf_start_ts": 1000.0,
        "eskalation_aktiv": True,
    }
    st.update(kw)
    return st


def _finding(adapter_exit=0, returncode=0, verdict="GO", cli="opencode",
             model="openai/gpt-x"):
    return {"cli": cli, "model": model, "adapter_exit": adapter_exit,
            "returncode": returncode, "verdict": verdict, "blockers": [],
            "stderr_tail": "", "raw_output": ""}


def _report(exit_code, findings=None, **kw):
    rep = {"exit_code": exit_code, "findings": findings or []}
    rep.update(kw)
    return rep


def _ersatz_entscheidung(rep):
    fp = es.fingerprint(es.Situation.PRUEF_INFRA_SONST, _state(), rep)
    st = _state(stufe=1, fingerprint_historie=[fp], versuche_infra=1)
    return es._entscheide_kern(st, rep, "pruefung", jetzt=1001.0)


# Runde vierundzwanzig: notwendigkeit muss. Schreibstellen: dieser Test und
# graph_prototype_w_graph2.erstwahl/treue_node. Abhaengigkeiten (nur lesen):
# eskalation.kandidaten, kontingent_stand, model_registry, pruefer_rotation,
# _treue_bericht_ablegen. Weitere Schreibstellen: leer.
def test_erstwahl_rueckkehr_je_modell_nicht_je_konto(monkeypatch, welt):
    # Anders als der vorhandene Merker-Test teilen sich hier zwei Modelle
    # dasselbe Konto, aber nur Gemini hat einen laut Stand leeren Vorrat.
    anderes = ("agy", "agy/claude-x")
    zeile = _zeile(anbieter="Agy (Gemini)", reset_in_h=10)
    monkeypatch.setitem(FAM, anderes[1], "anthropic")
    monkeypatch.setitem(KARTE, anderes, {
        "freigabe": {"pruefung", "bau"}, "basismodell": anderes[1]})
    reset = ks._zeit(zeile["reset"])
    merker = reset - timedelta(hours=5)
    _leser(monkeypatch, _stand(zeile))
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {
        mr.konto(C[1], C[0]): {"bis": merker.timestamp()}})
    original = es.kandidaten

    def kandidaten(rolle, **kw):
        kw["kandidaten_fn"] = lambda: _paare([C, anderes])
        return original(rolle, **kw)

    monkeypatch.setattr(es, "kandidaten", kandidaten)
    profil = {"aktiv": True, "stationen": {"bauer": {"erstwahl": True}}}
    # #6084 W-MW-12c: nur Gemini ist leer; Claude desselben Kontos bleibt waehlbar.
    assert gp.erstwahl("bauer", profil) == anderes


@pytest.mark.parametrize("frueherer_versuch", [False, True])
@pytest.mark.parametrize("ablage_fehler", [False, True])
def test_treue_kontingent_halt_behaelt_ersten_bericht(
        monkeypatch, welt, frueherer_versuch, ablage_fehler):
    # Der bisherige Stationstest prueft nur den sofortigen Kontingent-Halt.
    # Hier wird vorher eine echte Teilantwort durch den Knoten transportiert.
    import kontra  # vor dem Patch der Prozessgrenze laden
    assert kontra is not None
    monkeypatch.setattr(gp, "_pruef_kommentar_pflicht", lambda state: False)
    monkeypatch.setattr(gp, "_treue_ablage_ordner", lambda: welt)
    vorher = {"verb": "treue", "geprueft_von": "1 von 2", "pruefer": [
        {"platz": 0, "model": A[1], "auswertbar": True,
         "abbruch_grund": None, "raw_output": "Vollstaendige erste Antwort"},
        {"platz": 1, "model": B[1], "auswertbar": False,
         "abbruch_grund": "kontingent_erschoepft", "raw_output": "Limit"}]}
    halt = {"verb": "treue", "geprueft_von": "0 von 2", "pruefer": [],
            "nicht_pruefbar": "kontingent", "kontingent_bis": "2026-12-31 03:00 CET"}
    folge = ([(2, vorher)] if frueherer_versuch else []) + [(1, halt)]
    aufrufe = []

    def run(cmd, **kw):
        rc, report = folge[len(aufrufe)]
        aufrufe.append(cmd)
        return subprocess.CompletedProcess(cmd, rc, json.dumps(report), "")

    if ablage_fehler:
        def ablegen(*args):
            raise OSError("Test-Ablagefehler")
        monkeypatch.setattr(gp, "_treue_bericht_ablegen", ablegen)
    monkeypatch.setattr(gp.subprocess, "run", run)
    st = _state(vorfeld_tor_scharf=True, workspace_root=str(welt), plan_docs=[],
                konzept_doc="konzept.md", hauptplan_doc="hauptplan.md")
    result = gp.treue_node(st)
    assert len(aufrufe) == len(folge)
    assert gp.route_nach_treue({**st, **result}) == gp.END
    assert result["treue_returncode"] == 1
    assert result["treue_report"] == halt
    assert result["treue_geprueft_von"] == "0 von 2"
    grund = result["vorfeld_block_grund"]
    assert "Kontingent" in grund and halt["kontingent_bis"] in grund
    if not frueherer_versuch:
        assert "treue_berichte" not in result
        assert "Test-Ablagefehler" not in grund
    else:
        assert "vorherigen Versuch: 1 von 2" in grund
        assert "kontingent_erschoepft" in grund
        if ablage_fehler:
            assert result["treue_berichte"] is None
            assert "Test-Ablagefehler" in grund
        else:
            ablage = json.loads(Path(result["treue_berichte"]).read_text(encoding="utf-8"))
            assert ablage["versuche"] == [
                {"returncode": rc, "report": report,
                 "stdout": json.dumps(report), "stderr": ""} for rc, report in folge]
            assert ablage["argv"] == aufrufe[0] == aufrufe[1]


# Runde achtzehn: notwendigkeit muss. Schreibstellen: dieser Test,
# eskalation._entscheide_kern, gegencheck.kandidaten_pruefer,
# build._waehle_bau_modell, graph.gegencheck_node/kontra_node.
# Abhaengigkeiten (nur lesen): kontingent_stand, pruefer_rotation,
# praxis_lauf._gegencheck_urteil, kontra.run/treue. Weitere Schreibstellen: leer.
@pytest.mark.parametrize("lage", ["aus", "ausfall"])
def test_ersatz_ohne_lesbaren_stand_diagnose_wie_main(monkeypatch, welt, lage):
    if lage == "aus":
        monkeypatch.setenv("KS_KONTINGENT_LESEN", "aus")
        monkeypatch.setattr(ks, "lesen", lambda **kw: pytest.fail("Leser aus"))
    else:
        _leser(monkeypatch, fehler=OSError("Quelle nicht erreichbar"))
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {
        gc.konto(B[1], cli=B[0]): {"bis": 9999999999}})
    monkeypatch.setattr(gc, "zugangsliste", lambda fn=None: fn() if fn else _paare([B]))
    reserve = []
    monkeypatch.setattr(es, "kandidaten", lambda *a, **kw: reserve.append(1) or [])
    original = gc.kandidaten_pruefer
    gegenrechnungen = []

    def kandidaten(*a, **kw):
        if kw.get("kontingent_gegenrechnung"):
            gegenrechnungen.append(1)
        return original(*a, **kw)

    monkeypatch.setattr(gc, "kandidaten_pruefer", kandidaten)
    # origin/main: nach leerer Reserve exakt _leere_kandidaten, keine Zusatzfelder.
    alt = es._leere_kandidaten
    erwartet = []

    def leere(*a, **kw):
        ent = alt(*a, **kw)
        erwartet.append(ent)
        return ent

    monkeypatch.setattr(es, "_leere_kandidaten", leere)
    rep = _report(1, [_finding(adapter_exit=1, verdict=None),
                      _finding(cli=C[0], model=C[1])])
    st = _state(pruef_art="smoke", pruef_stufe="schwer")
    fp = es.fingerprint(es.Situation.PRUEF_INFRA_SONST, st, rep)
    st.update(stufe=1, fingerprint_historie=[fp], versuche_infra=1)
    ent = es._entscheide_kern(st, rep, "pruefung", jetzt=1001.0)
    # #6084 W-MW-12c: ohne Messung bleibt B trotz Merker als Ersatz waehlbar.
    assert not ent.abbruch and not ent.nicht_pruefbar and not ent.kontingent_bis
    assert ent.pruefer_override == [(0, *B)]
    assert erwartet == [] and not gegenrechnungen and reserve == []


@pytest.mark.parametrize("mit_merker", [False, True])
def test_praxis_lauf_nennt_laut_stand_leeres_konto(monkeypatch, welt, capsys, mit_merker):
    from scripts import praxis_lauf

    zeile = _zeile()
    _leser(monkeypatch, _stand(zeile))
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {
        gc.konto(A[1], cli=A[0]): {"bis": 9999999999}} if mit_merker else {})
    monkeypatch.setattr(gc, "zugangsliste", lambda fn=None: _paare([A, B]))
    from types import SimpleNamespace
    prompt = welt / "prompt.md"
    prompt.write_text("Pruefen", encoding="utf-8")
    args = SimpleNamespace(
        native="claude", prompt_file=str(prompt), effort=None, timeout=0,
        pruef_art="smoke", bau_modell=None, pruefer_override=[],
        _karte_fn=lambda: KARTE, _drift_namen=[],
        _kandidaten_fn=lambda: _paare([A, B]),
        _rotation_pfad=str(welt / "rotation.json"))
    monkeypatch.setattr(gc, "run_adapter", lambda *a, **kw: pytest.fail("kein Start"))
    assert gc.cmd_check(args) == gc.EX_RUN_ERROR
    report_text = capsys.readouterr().out
    bericht = json.loads(report_text)
    assert bericht["nicht_pruefbar"] == "kontingent"
    urteil, text = praxis_lauf._gegencheck_urteil(report_text)
    assert urteil is False
    assert "Konto leer: " + gc.konto(A[1], cli=A[0]) in text
    assert any(e["grund"].startswith("Kontingent bis ")
               and e["grund"].endswith(" (laut Stand leer)")
               for e in bericht["keine_zweite_familie"])


@pytest.mark.parametrize("filter_art", ["benutzt", "konto"])
def test_bau_halt_nicht_kontingent_bei_ungesperrtem_benutzten_konto(
        monkeypatch, welt, filter_art):
    zeile = _zeile()
    _leser(monkeypatch, _stand(zeile))
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {})
    original = es.kandidaten

    def kandidaten(rolle, **kw):
        kw["kandidaten_fn"] = lambda: _paare([A, B])
        return original(rolle, **kw)

    monkeypatch.setattr(es, "kandidaten", kandidaten)
    monkeypatch.setattr(build, "_bau_karte", lambda melder=None: KARTE)
    kwargs = ({"benutzt": {B}} if filter_art == "benutzt" else
              {"ausschluss": (build.AUSSCHLUSS_ART_KONTO, *B)})
    info, meldungen = {}, []
    assert build._waehle_bau_modell(
        melder=meldungen.append, wahl_info=info, **kwargs) is None
    # Plan 4a, Unterschied (3): anderes benutztes Konto unterdrueckt die Zeit nicht.
    # Runde 7: Versucht UND nur fuer diesen Aufruf ausgeschlossen lassen
    # das freie Konto beim Neustart wieder zu; beide brauchen den Zusatz.
    erwartet = {"kontingent_bis": ks.bis_kurz(zeile["reset"]),
                "kontingent_frueher_moeglich": True}
    assert info == erwartet
    assert any("bei einem neuen Aufruf frueher" in m for m in meldungen)
    assert any("Rückkehr" in m for m in meldungen)
    ent = es._entscheide_kern(
        _state(build_returncode=1, bau_wahl_lage="kein_modell_frei",
               bau_kontingent_bis=info.get("kontingent_bis")), None, "bau", jetzt=1001.0)
    assert ent.abbruch and info["kontingent_bis"] in ent.grund


@pytest.mark.parametrize("station", ["plan", "kontra"])
@pytest.mark.parametrize("kontingent", [False, True])
def test_plan_tor_nennt_kontingent_und_rueckkehr(monkeypatch, welt, station, kontingent):
    bis = "2026-12-31 03:00 CET"
    report = _report(1, nicht_pruefbar="kontingent", kontingent_bis=bis) if kontingent else _report(1)
    monkeypatch.setattr(gp, "_vorfeld_plan_doc_pfade", lambda state: ["plan.md"])
    monkeypatch.setattr(gp, "_plan_pruefwert", lambda *a: ("fp", "", []))
    monkeypatch.setattr(gp, "_pruef_kommentar_pflicht", lambda state: False)
    st = _state(vorfeld_tor_scharf=True, produktiv=True, welle_id="W-MW-2",
                workspace_root=str(welt), plan_docs=["plan.md"], treue_geprueft_von="2 von 2")
    if station == "plan":
        def lauf(cmd):
            return subprocess.CompletedProcess(cmd, 1, "", ""), report, gp._plan_gc_werte(report, 1)
        monkeypatch.setattr(gp, "_plan_gc_lauf", lauf)
        result = gp.gegencheck_node(st)
        grund = result["freigabe_block_grund"]
        vermerk = result["plan_gc_ausfall_vermerk"]
        assert result["freigegebener_plan_fp"] is None
        if not kontingent:
            assert grund == ("Freigabe programmgesteuert verweigert (R5): Plan-GC nicht 2 von 2 "
                             "(plan.md: 0) — benanntes Ende vor dem Bau, Vorlage an Hans.")
            assert vermerk is None
    else:
        monkeypatch.setattr(gp, "_kontra_angriffe_pfad", lambda state: welt / "angriffe.json")
        monkeypatch.setattr(gp.subprocess, "run", lambda cmd, **kw:
                            subprocess.CompletedProcess(cmd, 1, json.dumps({"gegencheck": report}), ""))
        result = gp.kontra_node(st)
        grund = result["vorfeld_block_grund"]
        vermerk = grund
        assert result["kontra_returncode"] == 1
    if kontingent:
        assert "Kontingent" in grund and bis in grund
        assert "Kontingent" in vermerk and bis in vermerk
    else:
        assert "Kontingent" not in grund


# Runde neunzehn: notwendigkeit muss. Schreibstellen: dieser Test und
# graph_prototype_w_graph2.gegencheck_node. Abhaengigkeiten (nur lesen):
# _plan_gc_werte, _kontingent_ausfall_text, pruef_stufe.PRUEFER_ZAHL,
# kontra_node. Weitere Schreibstellen: leer.
# Naechster Test (rg): test_plan_tor_nennt_kontingent_und_rueckkehr prueft
# konstante Ausfaelle, nicht die Heilung oder wechselnde Wiederholungs-Berichte.
@pytest.mark.parametrize("lage", ["geheilt", "kontingent", "anderer_ausfall"])
def test_plan_tor_geheilter_kontingent_ausfall_gibt_frei(monkeypatch, welt, lage):
    bis = "2026-12-31 03:00 CET"
    bis_neu = "2026-12-31 05:00 CET"
    erster = _report(1, [
        _finding(),
        dict(_finding(adapter_exit=1, returncode=1, verdict=None,
                      cli=B[0], model=B[1]), error="Kontingent erschoepft"),
    ], nicht_pruefbar="kontingent", kontingent_bis=bis)
    if lage == "geheilt":
        zweiter = _report(0, [_finding(), _finding(cli=B[0], model=B[1])])
    elif lage == "kontingent":
        zweiter = _report(1, erster["findings"],
                          nicht_pruefbar="kontingent", kontingent_bis=bis_neu)
    else:
        zweiter = _report(1, [
            _finding(),
            dict(_finding(adapter_exit=1, returncode=1, verdict=None,
                          cli=B[0], model=B[1]), error="Quelle nicht erreichbar"),
        ])
    berichte = iter([erster, zweiter])
    aufrufe = []

    def lauf(cmd):
        report = next(berichte)
        aufrufe.append(report)
        code = report["exit_code"]
        return subprocess.CompletedProcess(cmd, code, "", ""), report, gp._plan_gc_werte(report, code)

    monkeypatch.setattr(gp, "_plan_gc_lauf", lauf)
    monkeypatch.setattr(gp, "_vorfeld_plan_doc_pfade", lambda state: ["plan.md"])
    monkeypatch.setattr(gp, "_plan_pruefwert", lambda *a: ("fp", "", []))
    monkeypatch.setattr(gp, "_pruef_kommentar_pflicht", lambda state: False)
    monkeypatch.setattr(gp, "_pruef_kommentar_senden", lambda *a: None)
    st = _state(vorfeld_tor_scharf=True, produktiv=True, welle_id="W-MW-2",
                workspace_root=str(welt), plan_docs=["plan.md"],
                treue_geprueft_von="2 von 2", pruef_stufe="schwer")
    result = gp.gegencheck_node(st)
    assert aufrufe == [erster, zweiter]
    eintrag = result["plan_gc_report"]["laeufe"][0]
    assert eintrag["report"] == erster
    assert eintrag["wiederholung"]["report"] == zweiter
    if lage == "geheilt":
        assert result["freigabe_block_grund"] is None
        assert result["freigegebener_plan_fp"] == "fp"
        assert result["plan_gc_ausfall_vermerk"] is None
        assert eintrag["pruefer_anzahl"] == 2
        assert eintrag["ausfaelle"] == []
    else:
        assert result["freigegebener_plan_fp"] is None
        grund = result["freigabe_block_grund"]
        vermerk = result["plan_gc_ausfall_vermerk"]
        erwartet = bis_neu if lage == "kontingent" else bis
        assert "Kontingent" in grund and erwartet in grund
        assert "Kontingent" in vermerk and erwartet in vermerk
        assert eintrag["pruefer_anzahl"] == 1
        if lage == "kontingent":
            assert bis not in grund and bis not in vermerk
        else:
            assert "Quelle nicht erreichbar" in grund
            assert "Quelle nicht erreichbar" in vermerk


# Runde zwanzig: notwendigkeit muss. Schreibstellen: build._waehle_bau_modell,
# gegencheck._iso_kurz, graph.beispiel_node/treue_node, kontra.treue,
# holdout_probe._echter_bestaetiger und diese Tests. Abhaengigkeiten nur lesen:
# kontingent_stand, model_registry.startname, praxis_lauf._freigabe_zeit,
# bestehende Test-Aufbauten in test_kontra/test_graph_beispiel_kette.
# Weitere Schreibstellen: leer. Betrieb/Timeouts unveraendert.
@pytest.mark.parametrize("filter_art", ["benutzt", "konto"])
def test_bau_halt_unterscheidet_modelle_desselben_kontos(monkeypatch, welt, filter_art):
    anderes = ("agy", "agy/claude-x")
    monkeypatch.setitem(FAM, anderes[1], "anthropic")
    karte = {**KARTE, anderes: {"freigabe": {"bau"}, "basismodell": anderes[1]}}
    monkeypatch.setattr(es, "_bau_freigabe_quelle",
                        lambda: {k: set(v["freigabe"]) for k, v in karte.items()})
    zeile = _zeile("Agy (Gemini)")
    _leser(monkeypatch, _stand(zeile))
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {})
    original = es.kandidaten

    def kandidaten(rolle, **kw):
        kw["kandidaten_fn"] = lambda: _paare([C, anderes])
        return original(rolle, **kw)

    monkeypatch.setattr(es, "kandidaten", kandidaten)
    monkeypatch.setattr(build, "_bau_karte", lambda melder=None: karte)
    kwargs = ({"benutzt": {anderes}} if filter_art == "benutzt" else
              {"ausschluss": (build.AUSSCHLUSS_ART_KONTO, *anderes)})
    info, meldungen = {}, []
    assert build._waehle_bau_modell(melder=meldungen.append, wahl_info=info, **kwargs) is None
    # Plan 4a, Unterschied (3): nur C ist sonst zulaessig und leer.
    # Runde 7: Das andere Modell hat trotz derselben CLI ein freies Konto;
    # versucht und aufrufweise ausgeschlossen sind beide beim Neustart frei.
    erwartet = {"kontingent_bis": ks.bis_kurz(zeile["reset"]),
                "kontingent_frueher_moeglich": True}
    assert info == erwartet
    assert any("bei einem neuen Aufruf frueher" in m for m in meldungen)
    assert any("Rückkehr" in m for m in meldungen)


@pytest.mark.parametrize("ohne_tzdata", [False, True])
def test_fenster_ende_bleibt_fuer_praxis_lauf_lesbar(monkeypatch, ohne_tzdata):
    from datetime import timezone
    from scripts import praxis_lauf

    if ohne_tzdata:
        # Derselbe Zustand wie beim Import ohne Berliner Zeitzonendaten.
        monkeypatch.setattr(ks, "ZONE", timezone.utc)
    stempel = 1800000000.0
    zeit = gc._iso_kurz(stempel)
    import time
    assert praxis_lauf._freigabe_zeit({"fenster_ende": zeit}) == zeit
    assert zeit == time.strftime("%Y-%m-%d %H:%M", time.localtime(stempel))


@pytest.mark.parametrize("station", ["audit", "plan", "kontra", "praxis", "beispiel", "treue", "holdout"])
@pytest.mark.parametrize("kontingent", [False, True])
def test_jede_pruef_station_nennt_kontingent_und_rueckkehr(
        monkeypatch, welt, capsys, station, kontingent):
    bis = "2026-12-31 03:00"
    report = _report(1)
    if kontingent:
        report.update(nicht_pruefbar="kontingent", kontingent_bis=bis)
    monkeypatch.setattr(gp, "_pruef_kommentar_pflicht", lambda state: False)
    st = _state(vorfeld_tor_scharf=True, produktiv=True, welle_id="W-MW-2",
                workspace_root=str(welt), plan_docs=["plan.md"], treue_geprueft_von="2 von 2")
    if station in ("plan", "kontra"):
        monkeypatch.setattr(gp, "_vorfeld_plan_doc_pfade", lambda state: ["plan.md"])
        monkeypatch.setattr(gp, "_plan_pruefwert", lambda *a: ("fp", "", []))
        if station == "plan":
            monkeypatch.setattr(gp, "_plan_gc_lauf", lambda cmd: (
                subprocess.CompletedProcess(cmd, 1, "", ""), report, gp._plan_gc_werte(report, 1)))
            result = gp.gegencheck_node(st)
            text = result["freigabe_block_grund"]
            assert result["freigegebener_plan_fp"] is None
        else:
            monkeypatch.setattr(gp, "_kontra_angriffe_pfad", lambda state: welt / "angriffe.json")
            monkeypatch.setattr(gp.subprocess, "run", lambda cmd, **kw:
                                subprocess.CompletedProcess(cmd, 1, json.dumps({"gegencheck": report}), ""))
            result = gp.kontra_node(st)
            text = result["vorfeld_block_grund"]
            assert result["kontra_returncode"] == 1
    elif station == "audit":
        ent = es._entscheide_kern(st, report, "pruefung", jetzt=1001.0)
        assert ent.abbruch
        text = ent.grund
    elif station == "praxis":
        from scripts import praxis_lauf
        report["exit_verdict"] = gc.EXIT_VERDICT_LABEL[gc.EX_RUN_ERROR]
        report["pruef_art"] = "smoke"
        if kontingent:
            report["verworfene_befunde"] = [dict(
                _finding(adapter_exit=1, returncode=1, verdict=None),
                fenster_ende=bis, strukturierter_fehler_art="provider",
                strukturierter_fehler_text="Weekly usage limit reached.",
                abbruch_grund="kontingent_erschoepft")]
        urteil = praxis_lauf._gegencheck_urteil(json.dumps(report))
        if kontingent:
            go, text = urteil
            assert go is False
        else:
            assert urteil is None
            text = ""
    elif station == "holdout":
        import holdout_probe
        monkeypatch.setattr(holdout_probe.subprocess, "run", lambda cmd, **kw:
                            subprocess.CompletedProcess(cmd, 1, json.dumps(report), ""))
        result = holdout_probe._echter_bestaetiger(welt, "claude")("Fund")
        assert result["urteile"][0]["verdikt"] == "AUSFALL"
        text = result["urteile"][0]["grund"]
        if not kontingent:
            assert text == "Bestätigung nicht beantwortet (gegencheck Exit 1, kein Befund)"
    elif station == "beispiel":
        import test_graph_beispiel_kette as bk
        monkeypatch.setattr(gp, "REPO_ROOT", welt)
        stubs = bk.Stubs(welt)
        pruef_aufrufe = []

        def run(cmd, **kw):
            if any(str(a).endswith("gegencheck.py") for a in cmd):
                pruef_aufrufe.append(cmd)
                return subprocess.CompletedProcess(cmd, 1, json.dumps(report), "")
            return stubs(cmd, **kw)

        monkeypatch.setattr(gp.subprocess, "run", run)
        bk._plan(welt)
        st = bk._state(welt)
        result = gp.beispiel_node(st)
        text = result["beispiel_block_grund"]
        assert gp.route_nach_beispiel({**st, **result}) == gp.END
        assert len(pruef_aufrufe) == (1 if kontingent else 2)
        if not kontingent:
            assert text == "Machbarkeits-Prüfung nicht gelaufen: geprüft von 0 von 2; "
    else:
        # Import liest Papier-Konstanten; kein Zugriff auf den fremden Hauptordner.
        monkeypatch.setenv("KS_PAPIER_ROOT", str(_SCRIPTS.parent))
        import test_kontra as tk
        docs = tk._treue_docs(welt)
        code, befehle, ausgabe, err, _ = tk._treue_lauf(
            monkeypatch, welt, docs, report=report, rc=1)
        assert code == 1 and len(befehle) == 1, err
        if kontingent:
            assert ausgabe.get("nicht_pruefbar") == "kontingent"
            assert ausgabe.get("kontingent_bis") == bis
        else:
            assert "nicht_pruefbar" not in ausgabe and "kontingent_bis" not in ausgabe
        st.update(konzept_doc=str(docs[0]), hauptplan_doc=str(docs[1]), plan_docs=[])
        aufrufe = []

        def run(cmd, **kw):
            aufrufe.append(cmd)
            return subprocess.CompletedProcess(cmd, code, json.dumps(ausgabe), "")

        monkeypatch.setattr(gp.subprocess, "run", run)
        result = gp.treue_node(st)
        text = result["vorfeld_block_grund"]
        assert len(aufrufe) == 1
        if kontingent:
            assert "ohne gültigen JSON-Befund" not in text
        else:
            assert "Exit 1 ohne gültigen JSON-Befund" in text
    if kontingent:
        assert "Kontingent" in text and bis in text
    else:
        assert "Kontingent" not in text


# --- 1 — Uhrzeit-Fehler -------------------------------------------------------
def test_rueckkehr_nennt_benutztes_leeres_konto_ohne_merker(monkeypatch, welt):
    # Anders als test_rueckkehr_nennt_im_aufruf_geleertes_konto: kein Merker,
    # und das einzige laut Stand leere Bau-Paar wurde schon benutzt.
    zeile = _zeile(reset_in_h=18)
    _leser(monkeypatch, _stand(zeile))
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {})
    original = es.kandidaten

    def kandidaten(rolle, **kw):
        kw["kandidaten_fn"] = lambda: _paare([A])
        return original(rolle, **kw)

    monkeypatch.setattr(es, "kandidaten", kandidaten)
    monkeypatch.setattr(build, "_bau_karte", lambda melder=None: KARTE)
    meldungen, info = [], {}
    assert build._waehle_bau_modell(
        melder=meldungen.append, benutzt={A}, wahl_info=info) is None
    # Fund 1, Runde 4: Bau ignoriert den Versuch fuer die Prognose eines
    # laut Stand leeren Kontos, auch ohne Merker oder Lauf-Leer-Meldung.
    assert info == {"kontingent_bis": ks.bis_kurz(ks._zeit(zeile["reset"]))}
    assert any("kein_modell_frei" in m for m in meldungen)
    ent = es._entscheide_kern(
        _state(build_returncode=1, bau_wahl_lage="kein_modell_frei",
               bau_kontingent_bis=info["kontingent_bis"]), None, "bau", jetzt=1001.0)
    assert ent.abbruch and "kein Kontingent" not in ent.grund
    assert info["kontingent_bis"] in ent.grund


def test_ersatz_rueckkehr_bei_umbenanntem_modell(monkeypatch, welt):
    # Wie test_ersatz_gegenrechnung_hebt_smoke_merker_auf, aber die
    # Ausschlussliste nennt den Platz, der erlaubte Ersatz den Startnamen.
    platz = "opencode-go/deepseek-alt"
    monkeypatch.setattr(mr, "STARTNAMEN", {platz: (B[1], "Test-Umschreibung")})
    monkeypatch.setitem(FAM, platz, FAM[B[1]])
    monkeypatch.setitem(KARTE, (B[0], platz), dict(KARTE[B]))
    zeile = _zeile("opencode-go", "Monat", reset_in_h=10)
    aufrufe = []
    _leser(monkeypatch, _stand(zeile), aufrufe=aufrufe)
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {})
    monkeypatch.setattr(gc, "zugangsliste", lambda fn=None: _paare([(B[0], platz)]))
    monkeypatch.setattr(es, "kandidaten",
                        lambda *a, **kw: pytest.fail("kein Zen-Griff bei Kontingent"))
    rep = _report(1, [_finding(adapter_exit=1, verdict=None),
                      _finding(cli=C[0], model=C[1])])
    st = _state(pruef_art="smoke", pruef_stufe="schwer")
    fp = es.fingerprint(es.Situation.PRUEF_INFRA_SONST, st, rep)
    st.update(stufe=1, fingerprint_historie=[fp], versuche_infra=1)
    ent = es._entscheide_kern(st, rep, "pruefung", jetzt=1001.0)
    assert ent.abbruch and ent.nicht_pruefbar == "kontingent"
    assert ent.kontingent_bis == ks.bis_kurz(zeile["reset"])
    assert ent.kontingent_bis in ent.grund
    assert len(aufrufe) == 1


def test_gesetzter_pruefer_laeuft_nach_bauer_wechsel(monkeypatch, welt):
    # Im Gegensatz zur Ersatz-Wahl ist A2 schon gesetzt: ein Wechsel des
    # Bauers von CL zu A darf nicht dessen ganze Herstellerfamilie sperren.
    _leser(monkeypatch, _stand())
    assert gc.assert_pairing_fremd(
        "claude", [A2], bau_modell=CL[1], pruef_art="audit", pruef_stufe="leicht")[0]
    paar, _quelle, _rest = gc.waehle_pairing(
        "claude", pruefer_override={0: A2}, kandidaten_fn=lambda: _paare([A2, B]),
        bau_modell=A[1], pruef_art="audit", pruef_stufe="leicht",
        rotation_pfad=str(welt / "bauer-wechsel.json"), melder=lambda text: None)
    assert paar == [A2]
    ok, grund = gc.assert_pairing_fremd(
        "claude", paar, bau_modell=A[1], pruef_art="audit", pruef_stufe="leicht")
    assert ok, grund
    # Die bestehende Sperre fuer das identische Bau-Modell bleibt hart.
    assert not gc.assert_pairing_fremd(
        "claude", [A], bau_modell=A[1], pruef_art="audit", pruef_stufe="leicht")[0]


def test_uhr_nach_dem_abruf(monkeypatch, capsys):
    vorher = datetime(2026, 12, 28, 12, 0, tzinfo=ZONE)
    waehrend = vorher + timedelta(seconds=5)
    uhr = {"t": vorher}

    class Uhr:
        @classmethod
        def now(cls, tz=None):
            return uhr["t"]

        fromisoformat = staticmethod(datetime.fromisoformat)

    monkeypatch.setattr(ks, "datetime", Uhr)
    daten = _stand(dict(anbieter="ChatGPT/Codex", fenster="Woche", prozent=100,
                        stand=waehrend.isoformat(),
                        reset=(waehrend + timedelta(hours=20)).isoformat()))

    def lesen(**kwargs):
        # Der Leser stempelt seine Messung WAEHREND des Abrufs (Uhr springt).
        uhr["t"] = waehrend
        return daten

    monkeypatch.delenv("KS_KONTINGENT_LESEN", raising=False)
    monkeypatch.setattr(ks, "lesen", lesen)
    code = ks.main(["--json"], kandidaten=_paare([A]))
    assert code == 0
    bericht = json.loads(capsys.readouterr().out)
    assert bericht["konten"][0]["status"] == "leer"


def test_kurze_zeit_ohne_zeitzonendaten_nennt_utc(monkeypatch):
    import importlib.util
    import zoneinfo

    zeit = "2026-12-29T15:00:00+01:00"
    # Mit Berliner Zeitzonendaten bleibt die bisherige Anzeige unveraendert.
    assert ks._kurze_zeit(zeit) == "29.12. 15:00"

    def ohne_zone(*args):
        raise zoneinfo.ZoneInfoNotFoundError("keine Zeitzonendaten")

    monkeypatch.setattr(zoneinfo, "ZoneInfo", ohne_zone)
    spec = importlib.util.spec_from_file_location("kontingent_ohne_zone", ks.__file__)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    assert modul._kurze_zeit(zeit) == "29.12. 14:00 UTC"
    assert modul._kurze_zeit(None) == "unbekannt"


# --- 2 — Beispiel 1: leeres Konto uebersprungen mit Uhrzeit ------------------
def test_leeres_konto_wird_uebersprungen_mit_uhrzeit(monkeypatch, welt):
    stand = _stand(
        _zeile(anbieter="ChatGPT/Codex", prozent=100, reset_in_h=18),
        _zeile(anbieter="opencode-go", fenster="Monat", prozent=20, reset_in_h=30))
    meldungen, statistik = [], {}
    kand = gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: _paare([A, A2, B]),
        karte_fn=lambda: KARTE, rotation_pfad=str(welt / "rot.json"),
        melder=meldungen.append, statistik=statistik, kontingent=stand)
    assert {(k["cli"], k["model"]) for k in kand} == {B}
    assert statistik["kontingent_leer"]
    ueber = [m for m in meldungen if "übersprungen" in m]
    assert len(ueber) == 1, meldungen
    zeile = ueber[0]
    assert zeile.startswith("[kontingent] HINWEIS:")
    assert "Quelle" in zeile and "Stand" in zeile
    assert re.search(r"zurück am \d\d\.\d\d\. \d\d:\d\d", zeile), zeile
    assert "AUSFALL" not in zeile and "FEHLER" not in zeile

    # Derselbe Filter im Eskalations-Pfad (Bau-Rolle), je Konto nur einmal.
    gemeldet, stat2 = [], {}
    bauer = es.kandidaten("bauer", kandidaten_fn=lambda: _paare([A, A2, B]),
                          melder=gemeldet.append, kontingent=stand,
                          statistik=stat2)
    assert {(k["cli"], k["model"]) for k in bauer} == {B}
    assert len([m for m in gemeldet if "übersprungen" in m]) == 1
    assert stat2["kontingent_leer"]


@pytest.mark.parametrize('anbieter,paar', [
    ('ChatGPT/Codex', A), ('opencode-go', B), ('Agy (Gemini)', C)])
def test_e5_wahl_ueberspringt_volles_kurzes_fenster(monkeypatch, welt, anbieter, paar):
    daten = _stand(_zeile(anbieter, prozent=20))
    kurz = _zeile(anbieter, '5 Stunden', prozent=100, reset_in_h=3)
    daten['kurze_fenster'] = [kurz]
    aufrufe = []
    _leser(monkeypatch, daten, aufrufe=aufrufe)
    meldungen, statistik = [], {}
    kand = gc.kandidaten_pruefer(
        'claude', kandidaten_fn=lambda: _paare([paar]), karte_fn=lambda: KARTE,
        rotation_pfad=str(welt / 'rot-e5.json'), melder=meldungen.append,
        statistik=statistik)
    assert kand == []
    assert len(aufrufe) == 1 and statistik['kontingent_leer']
    assert any('übersprungen' in m and 'Quelle' in m and 'Stand' in m
               and ks._kurze_zeit(kurz['reset']) in m for m in meldungen)
    bauer = es.kandidaten('bauer', kandidaten_fn=lambda: _paare([paar]),
                          kontingent=daten, melder=lambda text: None)
    assert bauer == []


# --- 3 — Beispiel 3: Leser-Ausfall -> Merker wie heute ------------------------
def test_leser_aus_wahl_wie_merker(monkeypatch, welt, capsys):
    _leser(monkeypatch, fehler=subprocess.TimeoutExpired("orca", 60))
    meldungen, statistik = [], {}
    paar, quelle, _reserve = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: _paare([A, B]),
        karte_fn=lambda: KARTE, reserve_fn=lambda: pytest.fail("Reserve unnoetig"),
        rotation_pfad=str(welt / "rot.json"), melder=meldungen.append,
        statistik=statistik)
    assert len(paar) == 2 and quelle == "registry-rotation"
    assert {(c, m) for c, m in paar} == {A, B}
    assert statistik["kontingent_leer"] == []
    fehlertext = capsys.readouterr().err
    assert any(m.startswith("[kontingent] HINWEIS:") and "Orca antwortet nicht" in m
               for m in fehlertext.splitlines())
    assert "AUSFALL" not in fehlertext and "FEHLER" not in fehlertext

    _leser(monkeypatch, dict(lesbar=False,
                             hinweis="Quelle nicht lesbar: Verlauf",
                             konten=[], anbieter=[]))
    gemeldet, stat2 = [], {}
    kand = es.kandidaten("bauer", kandidaten_fn=lambda: _paare([A, B]),
                         melder=gemeldet.append, statistik=stat2)
    assert {(k["cli"], k["model"]) for k in kand} == {A, B}
    assert stat2["kontingent_leer"] == []
    assert any("Quelle nicht lesbar" in m
               for m in capsys.readouterr().err.splitlines())


# --- 4 — Beispiel 4: alle passenden Konten leer ------------------------------
def test_alle_leer_startet_nichts(monkeypatch, welt):
    stand = _stand(
        _zeile(anbieter="ChatGPT/Codex", prozent=100, reset_in_h=18),
        _zeile(anbieter="opencode-go", fenster="Monat", prozent=100, reset_in_h=30))
    _leser(monkeypatch, stand)

    meldungen, statistik = [], {}
    paar, _quelle, reserve = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: _paare([A, B]),
        karte_fn=lambda: KARTE,
        reserve_fn=lambda: pytest.fail("kein Zen-Griff bei Kontingent"),
        rotation_pfad=str(welt / "rot.json"), melder=meldungen.append,
        statistik=statistik)
    assert paar == [] and reserve == []
    bis = gc._nicht_pruefbar_ausschluss(statistik, 2)
    assert bis is not None
    # Zwei Familien fehlen: erst wenn BEIDE wieder frei sind, ist das Paar da.
    assert bis == ks.bis_kurz(sorted({e[2]: e[3] for e in statistik["kontingent_leer"]}.values())[1])
    assert not any("Auswahl NUR durch Zen-Notfall-Reserve" in m for m in meldungen)

    # Plan/Audit bleiben ein roter Lauf, nie ein GO.
    for art in ("plan", "audit"):
        stat = {}
        paar_p, _q, _r = gc.waehle_pairing(
            "claude", kandidaten_fn=lambda: _paare([A]),
            karte_fn=lambda: KARTE, pruef_art=art, pruef_stufe="leicht",
            reserve_fn=lambda: pytest.fail("kein Zen-Griff bei Kontingent"),
            rotation_pfad=str(welt / ("rot-" + art + ".json")),
            melder=lambda text: None, statistik=stat)
        ok, _grund = gc.assert_pairing_fremd("claude", paar_p, pruef_art=art,
                                              pruef_stufe="leicht")
        assert ok is False
        assert gc._nicht_pruefbar_ausschluss(stat, 1) is not None

    # Pruefer-Ersatz in der Eskalation: liest einmal, Abbruch mit Grund/Zeit.
    orig = es.kandidaten
    monkeypatch.setattr(gc, "zugangsliste",
                        lambda fn=None: _paare([A, B]))
    monkeypatch.setattr(es, "kandidaten",
                        lambda *a, **k: pytest.fail("kein Zen-Griff bei Kontingent"))
    rep = _report(1, [_finding(adapter_exit=1, verdict=None)])
    ent = _ersatz_entscheidung(rep)
    assert ent.abbruch is True
    assert ent.nicht_pruefbar == "kontingent"
    assert ent.kontingent_bis and ent.kontingent_bis in ent.grund
    assert "Kontingent" in ent.grund

    # Bau-Wahl: nichts frei, bestehende Meldung plus frueheste Rueckkehr.
    bmeldungen = []

    def kandidaten_mit_pool(rolle, *a, **kw):
        kw.setdefault("kandidaten_fn", lambda: _paare([A, B]))
        return orig(rolle, *a, **kw)

    monkeypatch.setattr(es, "kandidaten", kandidaten_mit_pool)
    monkeypatch.setattr(build, "_bau_karte", lambda melder=None: KARTE)
    assert build._waehle_bau_modell(melder=bmeldungen.append) is None
    assert any("übersprungen" in m for m in bmeldungen)
    assert any("kein_modell_frei" in m and "Rückkehr" in m
               for m in bmeldungen), bmeldungen


@pytest.mark.parametrize("filter_art", [
    "schreibfaehigkeit", "freigabe", "ausschluss", "leere_konten", "benutzt",
    "alle_ungeeignet", "kein_bau_konto",
])
def test_rueckkehr_beim_bauen_nur_von_bau_konten(monkeypatch, welt, filter_art):
    frueh = _zeile("Agy (Gemini)", reset_in_h=2)
    spaet = _zeile(reset_in_h=18)
    _leser(monkeypatch, _stand(frueh, spaet))
    orig = es.kandidaten

    def kandidaten_mit_pool(rolle, *a, **kw):
        kw.setdefault("kandidaten_fn", lambda: _paare([C, A]))
        return orig(rolle, *a, **kw)

    monkeypatch.setattr(es, "kandidaten", kandidaten_mit_pool)
    karte = {k: dict(v) for k, v in KARTE.items()}
    monkeypatch.setattr(build, "_bau_karte", lambda melder=None: karte)
    kwargs = {}
    monkeypatch.setattr(build, "SCHREIBFAEHIGE_CLIS",
                        (A[0],) if filter_art in {"schreibfaehigkeit", "alle_ungeeignet"}
                        else (A[0], C[0]))
    if filter_art == "freigabe":
        karte[C]["freigabe"] = {"pruefung"}
    elif filter_art == "ausschluss":
        kwargs["ausschluss"] = (build.AUSSCHLUSS_ART_KONTO, *C)
    elif filter_art == "leere_konten":
        kwargs["leere_konten"] = {gc.konto(C[1], cli=C[0])}
    elif filter_art == "benutzt":
        kwargs["benutzt"] = {C}
    elif filter_art == "alle_ungeeignet":
        kwargs["benutzt"] = {A}
    elif filter_art == "kein_bau_konto":
        karte[A]["freigabe"] = karte[C]["freigabe"] = {"pruefung"}

    meldungen = []
    assert build._waehle_bau_modell(melder=meldungen.append, **kwargs) is None
    rueckkehr = [m for m in meldungen if "kein_modell_frei" in m]
    if filter_art == "kein_bau_konto":
        assert rueckkehr == []
    else:
        # Runde 4/Fund 1: auch benutzte leere Bau-Konten liefern ihre Zeit;
        # Freigabe und schreibfaehige CLI bleiben zwingend.
        assert len(rueckkehr) == 1
        erwartet, nicht = ((frueh, spaet) if filter_art in {"ausschluss", "leere_konten", "benutzt"}
                           else (spaet, frueh))
        assert ks.bis_kurz(erwartet["reset"]) in rueckkehr[0]
        assert ks.bis_kurz(nicht["reset"]) not in rueckkehr[0]


@pytest.mark.parametrize("kontingent", ["aus", "frei", "leer"])
def test_gegenrechnung_nur_bei_leerem_konto(monkeypatch, welt, kontingent):
    # Wie test_reserve_durch_denselben_freigabe_filter, aber mit echtem
    # Leer-Filter: nur ein ausgeschlossener Kandidat rechtfertigt den zweiten Zug.
    if kontingent == "aus":
        monkeypatch.setenv("KS_KONTINGENT_LESEN", "aus")
        monkeypatch.setattr(ks, "lesen",
                            lambda **kw: pytest.fail("bei aus nicht lesen"))
    else:
        _leser(monkeypatch, _stand(_zeile(
            prozent=100 if kontingent == "leer" else 20)))
    pool = [A, A2] if kontingent == "leer" else [A]
    monkeypatch.setattr(gc, "zugangsliste",
                        lambda fn=None: fn() if fn is not None else _paare(pool))
    monkeypatch.setattr(es, "kandidaten", lambda *a, **kw: _paare(pool + [B]))
    original = gc.kandidaten_pruefer
    aufrufe = []

    def kandidaten(native, **kw):
        aufrufe.append("reserve" if "kandidaten_fn" in kw else "normal")
        return original(native, **kw)

    monkeypatch.setattr(gc, "kandidaten_pruefer", kandidaten)
    ent = _ersatz_entscheidung(_report(1, [_finding(adapter_exit=1, verdict=None)]))
    if kontingent == "leer":
        assert aufrufe == ["normal", "normal"]
        assert ent.abbruch is True
        assert ent.nicht_pruefbar == "kontingent"
        assert not ent.pruefer_override
    else:
        assert aufrufe == ["normal", "reserve"]
        assert ent.abbruch is False
        assert ent.pruefer_override == [(0, *B)]


@pytest.mark.parametrize("paar_art", ["gueltig", "unvollstaendig", "ungueltig"])
def test_gegenrechnung_im_paar_nur_ohne_gueltiges_paar(monkeypatch, welt, paar_art):
    # Anders als die Ersatz-Wahl oben: ein fertiges Paar braucht trotz eines
    # leeren weiteren Kontos keine Gegenrechnung; diese meldet auch nichts.
    _leser(monkeypatch, _stand(_zeile()))
    original = gc.kandidaten_pruefer
    aufrufe, meldungen, statistik = [], [], {}
    diagnose = "[gegencheck] HINWEIS: Testdiagnose der Kandidatenwahl"

    def kandidaten(native, **kw):
        aufrufe.append(kw.get("kontingent_gegenrechnung", False))
        kw["melder"](diagnose)
        return original(native, **kw)

    monkeypatch.setattr(gc, "kandidaten_pruefer", kandidaten)
    pool = [A, B] if paar_art == "unvollstaendig" else [A, B, C]
    override = {0: B, 1: B} if paar_art == "ungueltig" else None
    paar, _quelle, _reserve = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: _paare(pool),
        pruefer_override=override, karte_fn=lambda: KARTE,
        rotation_pfad=str(welt / "rot.json"), melder=meldungen.append,
        statistik=statistik)

    assert statistik["kontingent_leer"]
    if paar_art == "gueltig":
        assert set(paar) == {B, C}
        assert aufrufe == [False]
        assert "kontingent_gegenrechnung_gueltig" not in statistik
    else:
        assert aufrufe == [False, True]
        assert statistik["kontingent_gegenrechnung_gueltig"] is (
            paar_art == "unvollstaendig")
        if paar_art == "unvollstaendig":
            assert paar == [B]
        else:
            assert len(paar) == 2
            assert not gc.assert_pairing_fremd(
                "claude", paar, karte_fn=lambda: KARTE)[0]
    assert meldungen.count(diagnose) == 1


# Runde fuenfzehn: notwendigkeit muss. Schreibstellen: nur diese Datei und
# scripts/eskalation.py (_entscheide_kern). Abhaengigkeiten (lesend):
# gegencheck.kandidaten_pruefer/assert_pairing_fremd, kontingent_stand,
# pruefer_rotation; weitere Schreibstellen: leer. Betrieb/Leserzahl unveraendert.
@pytest.mark.parametrize("lesen_aus", [False, True])
def test_ersatz_nur_smoke_merker_zieht_zen_reserve_wie_bisher(
        monkeypatch, welt, lesen_aus):
    # Vorhandener Gegenrechnungstest hat keinen nutzbaren Reserve-Ersatz.
    aufrufe, reserve = [], []
    _leser(monkeypatch, _stand(), aufrufe=aufrufe)
    if lesen_aus:
        monkeypatch.setenv("KS_KONTINGENT_LESEN", "aus")
    merker = datetime.now(ZONE) + timedelta(hours=2)
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {
        gc.konto(B[1], cli=B[0]): {"bis": merker.timestamp()}})
    monkeypatch.setattr(gc, "zugangsliste", lambda fn=None: fn() if fn else _paare([B]))
    monkeypatch.setattr(es, "_rufbare_modelle", lambda *a: [B])

    def zen():
        reserve.append(1)
        return _paare([R])

    monkeypatch.setattr(es, "_zen_reserve_default", zen)
    rep = _report(1, [_finding(adapter_exit=1, verdict=None),
                      _finding(cli=C[0], model=C[1])])
    st = _state(pruef_art="smoke", pruef_stufe="schwer")
    fp = es.fingerprint(es.Situation.PRUEF_INFRA_SONST, st, rep)
    st.update(stufe=1, fingerprint_historie=[fp], versuche_infra=1)
    ent = es._entscheide_kern(st, rep, "pruefung", jetzt=1001.0)
    assert not ent.abbruch and not ent.nicht_pruefbar
    # #6084 W-MW-12c: Merker allein erfordert keine Zen-Reserve.
    assert ent.pruefer_override == [(0, *B)]
    assert reserve == []
    assert len(aufrufe) == (0 if lesen_aus else 1)


@pytest.mark.parametrize("leer", [False, True])
def test_ersatz_ohne_genannten_vorgaenger_waehlt_weiter(monkeypatch, welt, leer):
    # Der bisherige Familien-Test nennt einen Vorgaenger; hier fehlen cli/model.
    zeile = _zeile("opencode-go", "Monat", reset_in_h=10)
    aufrufe = []
    _leser(monkeypatch, _stand(zeile) if leer else _stand(), aufrufe=aufrufe)
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {})
    monkeypatch.setattr(gc, "zugangsliste", lambda fn=None: _paare([B]))
    monkeypatch.setattr(es, "kandidaten",
                        lambda *a, **kw: pytest.fail("Normalwahl traegt ohne Reserve"))
    rep = _report(1, [_finding(adapter_exit=1, verdict=None, cli=None, model=None)])
    st = _state(pruef_art="audit", pruef_stufe="leicht")
    fp = es.fingerprint(es.Situation.PRUEF_INFRA_SONST, st, rep)
    st.update(stufe=1, fingerprint_historie=[fp], versuche_infra=1)
    ent = es._entscheide_kern(st, rep, "pruefung", jetzt=1001.0)
    if leer:
        assert ent.abbruch and ent.nicht_pruefbar == "kontingent"
        assert ent.kontingent_bis == ks.bis_kurz(zeile["reset"])
        assert ent.kontingent_bis in ent.grund
        assert not ent.pruefer_override
    else:
        assert not ent.abbruch and not ent.nicht_pruefbar
        assert ent.pruefer_override == [(0, *B)]
    assert len(aufrufe) == 1


# Runde zwoelf: notwendigkeit muss. Betroffen: diese Tests,
# eskalation._entscheide_kern -> gegencheck.kandidaten_pruefer /
# assert_pairing_fremd -> kontingent_stand.zeit_wahl; normale Ersatz-Wahl und
# waehle_pairing teilen die Fremdheits-Regel. Weitere Schreibstellen: leer.
@pytest.mark.parametrize("lage", ["beide", "nur_merker", "merker_spaeter"])
def test_ersatz_gegenrechnung_hebt_smoke_merker_auf(monkeypatch, welt, lage):
    zeile = _zeile("opencode-go", "Monat", reset_in_h=10)
    reset = ks._zeit(zeile["reset"])
    merker = reset + timedelta(hours=5 if lage == "merker_spaeter" else -2)
    aufrufe = []
    _leser(monkeypatch, _stand() if lage == "nur_merker" else _stand(zeile),
           aufrufe=aufrufe)
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {
        gc.konto(B[1], cli=B[0]): {"bis": merker.timestamp()}})
    monkeypatch.setattr(gc, "zugangsliste", lambda fn=None: fn() if fn else _paare([B]))
    reserve = []

    def kandidaten(*a, **kw):
        # Reiner Merker: erst die Reserve versuchen, dann Rueckkehr melden.
        assert lage == "nur_merker"
        reserve.append(1)
        return []

    monkeypatch.setattr(es, "kandidaten", kandidaten)
    rep = _report(1, [_finding(adapter_exit=1, verdict=None),
                      _finding(cli=C[0], model=C[1])])
    st = _state(pruef_art="smoke", pruef_stufe="schwer")
    fp = es.fingerprint(es.Situation.PRUEF_INFRA_SONST, st, rep)
    st.update(stufe=1, fingerprint_historie=[fp], versuche_infra=1)
    ent = es._entscheide_kern(st, rep, "pruefung", jetzt=1001.0)
    # #6084 W-MW-12c: nur Messung schliesst aus und bestimmt die Rueckkehr.
    assert reserve == []
    if lage == "nur_merker":
        assert not ent.abbruch and not ent.nicht_pruefbar
        assert ent.pruefer_override == [(0, *B)]
        assert ent.kontingent_bis is None
    else:
        assert ent.abbruch and ent.nicht_pruefbar == "kontingent"
        assert ent.kontingent_bis == ks.bis_kurz(reset)
        assert ent.kontingent_bis in ent.grund
        assert not ent.pruefer_override
    assert len(aufrufe) == 1


@pytest.mark.parametrize("art", ["audit", "plan", "smoke"])
@pytest.mark.parametrize("lage", ["nur_verboten", "mit_erlaubt", "frei_verboten"])
def test_ersatz_gegenrechnung_zaehlt_nur_erlaubte_familien(
        monkeypatch, welt, art, lage):
    # Audit: anderes Bau-Modell derselben Familie. Plan: Haus-Familie.
    # Smoke: Familie des weiterlaufenden Slots. Nur die erlaubte Rueckkehr zaehlt.
    verboten = CL if art == "plan" else A2
    erlaubt = B
    frueh = _zeile(reset_in_h=2)
    spaet = _zeile("opencode-go", "Monat", reset_in_h=18)
    _leser(monkeypatch, _stand(frueh, spaet))
    pool = [verboten] + ([erlaubt] if lage == "mit_erlaubt" else [])
    if verboten == CL:
        monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {})
        # Claude-Zahlen sind absichtlich ungewiss; die Kontingent-Naht legt
        # fuer diesen synthetischen Kandidaten denselben leeren Stand fest.
    original_bewerte = ks.bewerte

    def bewerte(stand, cli, model, konto, **kw):
        if (cli, model) == verboten:
            if lage == "frei_verboten":
                return original_bewerte(_stand(), cli, model, konto, **kw)
            return original_bewerte(stand, *A, gc.konto(A[1], cli=A[0]), **kw)
        return original_bewerte(stand, cli, model, konto, **kw)

    monkeypatch.setattr(ks, "bewerte", bewerte)
    monkeypatch.setattr(gc, "zugangsliste", lambda fn=None: fn() if fn else _paare(pool))
    reserve = []

    def kandidaten(*a, **kw):
        reserve.append(1)
        return _paare([R])

    monkeypatch.setattr(es, "kandidaten", kandidaten)
    rep = _report(1, [_finding(adapter_exit=1, verdict=None, cli=C[0], model=C[1])]
                  + ([_finding()] if art == "smoke" else []))
    st = _state(pruef_art=art, pruef_stufe="schwer" if art == "smoke" else "leicht",
                build_model=A[1] if art == "audit" else None)
    fp = es.fingerprint(es.Situation.PRUEF_INFRA_SONST, st, rep)
    st.update(stufe=1, fingerprint_historie=[fp], versuche_infra=1)
    ent = es._entscheide_kern(st, rep, "pruefung", jetzt=1001.0)
    if lage == "mit_erlaubt":
        assert ent.abbruch and ent.nicht_pruefbar == "kontingent"
        assert ent.kontingent_bis == ks.bis_kurz(spaet["reset"])
        assert reserve == []
    else:
        assert not ent.abbruch and not ent.nicht_pruefbar
        assert ent.pruefer_override == [(0, *R)]
        assert reserve == [1]


# Runde siebzehn: notwendigkeit muss. Betroffen: dieser Test sowie
# eskalation._entscheide_kern und gegencheck.waehle_pairing ->
# kandidaten_pruefer / assert_pairing_fremd / kontingent_stand.
# Weitere Schreibstellen und neue Abhaengigkeiten: leer.
@pytest.mark.parametrize("stelle", ["ersatz", "paar"])
@pytest.mark.parametrize("lage", ["unzulaessig_leer", "zulaessig_leer", "beides"])
def test_halt_vor_zen_reserve_nur_bei_zulaessigem_leeren_konto(
        monkeypatch, welt, stelle, lage):
    # Anders als die Familien-Gegenrechnung: nutzbare Reserve UND ein
    # zulaessiger, nur durch Smoke-Merker gesperrter Gegenkandidat.
    frueh = _zeile(reset_in_h=2)
    spaet = _zeile("opencode-go", "Monat", reset_in_h=10)
    reset = ks._zeit(spaet["reset"])
    merker = reset + timedelta(hours=5)
    aufrufe, reserve, meldungen = [], [], []
    _leser(monkeypatch, _stand(
        frueh, *([] if lage == "unzulaessig_leer" else [spaet])),
        aufrufe=aufrufe)
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {
        gc.konto(B[1], cli=B[0]): {"bis": merker.timestamp()}}
        if lage != "zulaessig_leer" else {})
    pool = [A2, B]
    monkeypatch.setattr(gc, "zugangsliste",
                        lambda fn=None: fn() if fn else _paare(pool))

    def zen(*a, **kw):
        reserve.append(1)
        return _paare([R])

    # #6084 W-MW-12c: Merker verlaengert den Messreset nicht.
    erwartet = ks.bis_kurz(reset)
    if stelle == "ersatz":
        monkeypatch.setattr(es, "kandidaten", zen)
        rep = _report(1, [_finding(adapter_exit=1, verdict=None,
                                   cli=C[0], model=C[1]), _finding()])
        st = _state(pruef_art="smoke", pruef_stufe="schwer")
        fp = es.fingerprint(es.Situation.PRUEF_INFRA_SONST, st, rep)
        st.update(stufe=1, fingerprint_historie=[fp], versuche_infra=1)
        ent = es._entscheide_kern(st, rep, "pruefung", jetzt=1001.0)
        if lage == "unzulaessig_leer":
            assert not ent.abbruch and not ent.nicht_pruefbar
            assert ent.pruefer_override == [(0, *B)]
        else:
            assert ent.abbruch and ent.nicht_pruefbar == "kontingent"
            assert ent.kontingent_bis == erwartet
            assert erwartet in ent.grund and "Kontingent" in ent.grund
    else:
        statistik = {}
        paar, quelle, _rest = gc.waehle_pairing(
            "claude", pruefer_override={0: A},
            kandidaten_fn=lambda: _paare(pool), reserve_fn=zen,
            pruef_art="smoke", pruef_stufe="schwer",
            rotation_pfad=str(welt / "halt-vor-reserve.json"),
            melder=meldungen.append, statistik=statistik)
        if lage == "unzulaessig_leer":
            assert paar == [A, B]
            assert not quelle.endswith("+zen-reserve")
        else:
            assert paar == [A]
            assert gc._nicht_pruefbar_ausschluss(statistik, 2) == erwartet
            assert any("Kontingent ist der Grund" in m and erwartet in m
                       for m in meldungen)
    assert reserve == []
    assert len(aufrufe) == 1


# --- 5 — Sonst Reserve wie heute ---------------------------------------------
def test_zweite_familie_fehlt_anders_reserve_wie_heute(monkeypatch, welt):
    _leser(monkeypatch, _stand(
        _zeile(anbieter="ChatGPT/Codex", prozent=20),
        _zeile(anbieter="opencode-go", fenster="Monat", prozent=20)))
    reserve_aufrufe = []

    def reserve():
        reserve_aufrufe.append(1)
        return _paare([R])

    meldungen, statistik = [], {}
    paar, quelle, _reserve = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: _paare([A]),
        karte_fn=lambda: KARTE, reserve_fn=reserve,
        rotation_pfad=str(welt / "rot.json"), melder=meldungen.append,
        statistik=statistik)
    assert len(paar) == 2
    assert {(c, m) for c, m in paar} == {A, R}
    assert quelle.endswith("+zen-reserve")
    assert reserve_aufrufe == [1]
    assert statistik["kontingent_leer"] == []
    assert any("Zen-Notfall-Reserve" in m for m in meldungen)


# --- 6 — hinten bleibt waehlbar ----------------------------------------------
def test_hinten_bleibt_waehlbar(monkeypatch, welt):
    # Kontingent-Nachrang pruefen, nicht den temporaeren Familiennachrang (#6468).
    monkeypatch.setattr(gc, "PRUEFER_NUR_ERSATZ", frozenset())
    _leser(monkeypatch, _stand(
        # V7: hinten bedeutet voll mit unbekanntem Reset; bekannt bleibt leer.
        dict(_zeile(anbieter="ChatGPT/Codex", prozent=100,
                    stand_alter_h=25), reset=None),
        _zeile(anbieter="opencode-go", fenster="Monat", prozent=20)))
    meldungen, statistik = [], {}
    kand = gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: _paare([A, B]),
        karte_fn=lambda: KARTE, rotation_pfad=str(welt / "rot.json"),
        melder=meldungen.append, statistik=statistik, kontingent=None)
    assert {(k["cli"], k["model"]) for k in kand} == {A, B}
    by_pair = {(k["cli"], k["model"]): k for k in kand}
    assert by_pair[A].get("kontingent_hinten") is True
    assert not by_pair[B].get("kontingent_hinten")
    assert [(k["cli"], k["model"]) for k in kand] == [B, A]
    assert statistik["kontingent_leer"] == []

    # Allein gelassen bleibt voll mit unbekanntem Reset trotzdem waehlbar.
    nur = gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: _paare([A]),
        karte_fn=lambda: KARTE, rotation_pfad=str(welt / "rot2.json"),
        melder=lambda text: None, kontingent=None)
    assert {(k["cli"], k["model"]) for k in nur} == {A}

    orig = es.kandidaten

    def kandidaten_mit_pool(rolle, *a, **kw):
        kw.setdefault("kandidaten_fn", lambda: _paare([A]))
        return orig(rolle, *a, **kw)

    monkeypatch.setattr(es, "kandidaten", kandidaten_mit_pool)
    monkeypatch.setattr(build, "_bau_karte", lambda melder=None: KARTE)
    assert build._waehle_bau_modell(melder=lambda text: None) == A


# --- 7 — Leser nie unter dem Schloss, einmal je Auswahl ----------------------
def test_leser_nie_unter_schloss_und_einmal_je_auswahl(monkeypatch, welt):
    aufrufe = []
    im_schloss = {"an": False}
    orig_schloss = pr._Schloss

    class ZaehlSchloss(orig_schloss):
        def __enter__(self):
            im_schloss["an"] = True
            return super().__enter__()

        def __exit__(self, *args):
            try:
                return super().__exit__(*args)
            finally:
                im_schloss["an"] = False

    monkeypatch.setattr(pr, "_Schloss", ZaehlSchloss)

    def lesen(**kwargs):
        assert not im_schloss["an"], "Leser unter gehaltenem Schloss gerufen"
        aufrufe.append(kwargs)
        return _stand(
            _zeile(anbieter="ChatGPT/Codex", prozent=20),
            _zeile(anbieter="opencode-go", fenster="Monat", prozent=20),
            _zeile(anbieter="Agy (Gemini)", prozent=20))

    monkeypatch.delenv("KS_KONTINGENT_LESEN", raising=False)
    monkeypatch.setattr(ks, "lesen", lesen)

    # Paar-Wahl: normaler Zug plus Zen-Reserve = zwei zieh(), EIN Leser-Aufruf.
    paar, quelle, _reserve = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: _paare([A]),
        karte_fn=lambda: KARTE, reserve_fn=lambda: _paare([R]),
        rotation_pfad=str(welt / "rot.json"), melder=lambda text: None)
    assert len(paar) == 2 and quelle.endswith("+zen-reserve")
    assert len(aufrufe) == 1

    # Bau-Wahl: ein Leser-Aufruf je _waehle_bau_modell, vor zieh().
    aufrufe.clear()
    orig = es.kandidaten

    def kandidaten_mit_pool(rolle, *a, **kw):
        kw.setdefault("kandidaten_fn", lambda: _paare([A]))
        return orig(rolle, *a, **kw)

    monkeypatch.setattr(es, "kandidaten", kandidaten_mit_pool)
    monkeypatch.setattr(build, "_bau_karte", lambda melder=None: KARTE)
    assert build._waehle_bau_modell(melder=lambda text: None) == A
    assert len(aufrufe) == 1

    # Pruefer-Ersatz in _entscheide_kern: ein Leser-Aufruf fuer beide Stufen.
    aufrufe.clear()

    def fake_kandidaten_pruefer(native, **kw):
        return [{"cli": "opencode", "model": "opencode-go/deepseek-x",
                 "familie": "deepseek", "konto": "opencode-go"}]

    monkeypatch.setattr(gc, "kandidaten_pruefer", fake_kandidaten_pruefer)
    rep = _report(1, [_finding(adapter_exit=1, verdict=None)])
    ent = _ersatz_entscheidung(rep)
    assert ent.pruefer_override or ent.abbruch
    assert len(aufrufe) == 1


# --- 8 — Override startet auf leerem Konto mit Hinweis -----------------------
def test_override_startet_auf_leerem_konto_mit_hinweis(monkeypatch, welt):
    _leser(monkeypatch, _stand(
        _zeile(anbieter="ChatGPT/Codex", prozent=100, reset_in_h=18),
        _zeile(anbieter="opencode-go", fenster="Monat", prozent=20)))
    meldungen = []
    paar, quelle, _reserve = gc.waehle_pairing(
        "claude", pruefer_override={0: A},
        kandidaten_fn=lambda: _paare([A, B]), karte_fn=lambda: KARTE,
        reserve_fn=lambda: pytest.fail("Reserve unnoetig"),
        rotation_pfad=str(welt / "rot.json"), melder=meldungen.append)
    assert len(paar) == 2 and "override" in quelle
    assert {(c, m) for c, m in paar} == {A, B}
    zeile = next(m for m in meldungen
                 if m.startswith("[kontingent] HINWEIS:") and "Override" in m)
    assert "zurück am" in zeile
    assert re.search(r"zurück am \d\d\.\d\d\. \d\d:\d\d", zeile), zeile
    assert "AUSFALL" not in zeile and "FEHLER" not in zeile


# --- 9 — erstwahl haelt an, wenn nur Kontingent fehlt ------------------------
def test_erstwahl_haelt_an_wenn_nur_kontingent_fehlt(monkeypatch, welt):
    _leser(monkeypatch, _stand(
        _zeile(anbieter="ChatGPT/Codex", prozent=100, reset_in_h=18),
        _zeile(anbieter="opencode-go", fenster="Monat", prozent=100, reset_in_h=30)))
    orig = es.kandidaten

    def kandidaten_mit_pool(rolle, *a, **kw):
        kw.setdefault("kandidaten_fn", lambda: _paare([A, B]))
        return orig(rolle, *a, **kw)

    monkeypatch.setattr(es, "kandidaten", kandidaten_mit_pool)
    prof = {"aktiv": True, "stationen": {"bauer": {"erstwahl": True}}}
    with pytest.raises(Exception) as exc:
        gp.erstwahl("bauer", prof)
    text = str(exc.value)
    assert "Kontingent" in text and "Rueckkehr" in text
    assert re.search(r"\d{4}-\d\d-\d\d \d\d:\d\d", text), text


# --- Audit-Nachzug: echte Aufrufer, feste Leser-Grenze -----------------------
@pytest.mark.parametrize("fortsetzen,von,bis,halt", [
    (None, None, None, True), ("go:test", None, None, False),
    (None, "landung", None, False), (None, "gegencheck", "gegencheck", False),
])
def test_erstwahl_halt_nur_bei_frischem_lauf_mit_bau(
        monkeypatch, welt, capsys, fortsetzen, von, bis, halt):
    class GraphErreicht(Exception):
        pass

    def leer(*a):
        raise gp.ErstwahlKontingentLeer("Kontingent leer; Rueckkehr morgen")

    def graph(*a):
        raise GraphErreicht

    monkeypatch.setattr(gp, "erstwahl", leer)
    monkeypatch.setattr(gp, "build_graph", graph)
    monkeypatch.setattr(gp, "_kontra_angriffe_laden", lambda s: {})
    state = {"welle_id": "TEST-kontingent", "repo_root": str(welt),
             "build_cli": A[0], "build_model": A[1], "plan_docs": ["plan.md"],
             "native": "claude"}
    if halt:
        result = gp.run(state, fortsetzen=fortsetzen, von=von, bis=bis)
        assert "Kontingent" in result["vorfeld_block_grund"]
    else:
        with pytest.raises(GraphErreicht):
            gp.run(state, fortsetzen=fortsetzen, von=von, bis=bis)
        assert "durchgereicht" in capsys.readouterr().err
    assert (state["build_cli"], state["build_model"]) == A


@pytest.mark.parametrize("art", ["freigabe", "familie", "bau"])
def test_abgelehnter_override_ist_nie_kontingent(monkeypatch, welt, capsys, art):
    from types import SimpleNamespace
    karte = {k: dict(v) for k, v in KARTE.items()}
    override = {0: A} if art == "freigabe" else {0: A, 1: A2 if art == "familie" else B}
    if art == "freigabe":
        karte[A]["freigabe"] = {"bau"}
    monkeypatch.setattr(gc, "_pruefkarte", lambda karte_fn=None: karte)
    bau = A[1] if art == "bau" else None
    _leser(monkeypatch, _stand(_zeile("opencode-go", "Monat")))
    stat, meldungen = {}, []
    _paar, _q, _r = gc.waehle_pairing(
        "claude", pruefer_override=override, bau_modell=bau,
        kandidaten_fn=lambda: _paare([A, B]), karte_fn=lambda: karte,
        rotation_pfad=str(welt / "rotation.json"), statistik=stat,
        melder=meldungen.append)
    assert gc._nicht_pruefbar_ausschluss(stat, 2) is None
    assert not any("Kontingent ist der Grund" in m for m in meldungen)
    prompt = welt / "prompt.md"
    prompt.write_text("Pruefen", encoding="utf-8")
    args = SimpleNamespace(
        native="claude", prompt_file=str(prompt), effort=None, timeout=0,
        pruef_art="smoke", bau_modell=bau,
        pruefer_override=["%d=%s:%s" % (i, *p) for i, p in override.items()],
        _karte_fn=lambda: karte, _drift_namen=[],
        _kandidaten_fn=lambda: _paare([A, B]),
        _rotation_pfad=str(welt / "cmd-rotation.json"))
    monkeypatch.setattr(gc, "run_adapter", lambda *a, **k: pytest.fail("kein Start"))
    assert gc.cmd_check(args) == gc.EX_RUN_ERROR
    report = json.loads(capsys.readouterr().out)
    assert "nicht_pruefbar" not in report


@pytest.mark.parametrize("fehler", [TypeError("privat"), IndexError("privat"),
                                    RuntimeError("privat")])
def test_unerwarteter_leser_fehler_laeuft_mit_merker(monkeypatch, welt, capsys, fehler):
    _leser(monkeypatch, fehler=fehler)
    monkeypatch.setattr(pr, "lies_sperren", lambda *a: {
        gc.konto(A[1], cli=A[0]): {"bis": 9999999999}})
    stat = {}
    kand = gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: _paare([A, B]), karte_fn=lambda: KARTE,
        pruef_art="smoke", rotation_pfad=str(welt / "rotation.json"),
        statistik=stat, melder=lambda text: None)
    # #6084 W-MW-12c: Leserfehler laesst Merker nur nachrangig wirken.
    assert [(k["cli"], k["model"]) for k in kand] == [B, A]
    assert not stat["kontingent_leer"]
    text = capsys.readouterr().err
    assert "[kontingent] HINWEIS:" in text and "privat" not in text


@pytest.mark.parametrize("aufrufer", ["nachpruefung", "holdout", "worker"])
def test_nachpruefung_nennt_kontingent_als_grund(monkeypatch, welt, aufrufer):
    import go_nachpruefung as gn
    import holdout_probe as hp
    import worker_start as ws
    zeile = _zeile()
    aufrufe = []
    _leser(monkeypatch, _stand(zeile), aufrufe=aufrufe)
    monkeypatch.setattr(es, "_rufbare_modelle", lambda *a: [A])
    if aufrufer == "nachpruefung":
        call = lambda: gn.modell_waehlen(CL[1])
    elif aufrufer == "holdout":
        call = lambda: hp._erster_kandidat("pruefer", ())
    else:
        monkeypatch.setattr(mk, "kategorie_quelle", lambda: _routing_karte([A]))
        call = lambda: ws.modell_waehlen(ws.Aussen(welt))
    # Jede erneute Auswahl muss neu lesen, kein Cache.
    for _ in range(2):
        with pytest.raises((ValueError, RuntimeError, ws.WorkerFehler)) as exc:
            call()
        assert "Kontingent" in str(exc.value)
        assert ks.bis_kurz(zeile["reset"]) in str(exc.value)
        assert "bei einem neuen Aufruf frueher gehen" not in str(exc.value)
    assert len(aufrufe) == 2

    # Meldet die Wahl "frueher moeglich", reicht jeder Weg das in seinen Text.
    wahl = es.Wahl(None, None, None, None, None, "Test-Wahl", (),
                   ks._zeit(zeile["reset"]), True)
    monkeypatch.setattr(es, "waehle", lambda *a, **kw: wahl)
    with pytest.raises((ValueError, RuntimeError, ws.WorkerFehler)) as exc:
        call()
    assert "bei einem neuen Aufruf frueher gehen" in str(exc.value)


@pytest.mark.parametrize("spaeter", ["merker", "stand"])
def test_smoke_rueckkehr_nimmt_spaetere_sperre(monkeypatch, welt, spaeter):
    zeile = _zeile(reset_in_h=18)
    reset = ks._zeit(zeile["reset"])
    merker = reset + timedelta(hours=5 if spaeter == "merker" else -5)
    monkeypatch.setattr(pr, "lies_sperren", lambda *a: {
        gc.konto(A[1], cli=A[0]): {"bis": merker.timestamp()}})
    stat = {}
    gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: _paare([A, B]), karte_fn=lambda: KARTE,
        pruef_art="smoke", rotation_pfad=str(welt / "rotation.json"),
        statistik=stat, kontingent=_stand(zeile), melder=lambda text: None)
    # #6084 W-MW-12c: nur Messreset, Merker darf nichts verlaengern.
    erwartet = ks.bis_kurz(reset)
    assert gc._nicht_pruefbar_ausschluss(stat, 2) == erwartet


def test_reserve_meldet_leeres_konto_nur_einmal(monkeypatch, welt, capsys):
    _leser(monkeypatch, _stand(_zeile()))
    monkeypatch.setattr(gc, "zugangsliste", lambda fn=None: fn() if fn else _paare([A]))
    monkeypatch.setattr(es, "_rufbare_modelle", lambda *a: [A, B])
    monkeypatch.setattr(es, "_zen_reserve_default", lambda: [])
    _ersatz_entscheidung(_report(1, [_finding(adapter_exit=1, verdict=None)]))
    zeilen = [z for z in capsys.readouterr().err.splitlines()
              if "[kontingent] HINWEIS:" in z and "übersprungen" in z]
    assert len(zeilen) == 1, zeilen


@pytest.mark.parametrize("daten", [None, [], "ungueltig", {},
    {"hinweis": ""}, {"lesbar": False}, {"lesbar": True, "hinweis": ""},
    {"lesbar": True, "hinweis": "", "konten": []},
    {"lesbar": True, "hinweis": "", "anbieter": []}])
def test_leser_mit_falschem_rueckgabeformat_laeuft_mit_merker(
        monkeypatch, welt, capsys, daten):
    _leser(monkeypatch, daten)
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {
        gc.konto(A[1], cli=A[0]): {"bis": 9999999999}})
    kand = gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: _paare([A, B]), karte_fn=lambda: KARTE,
        pruef_art="smoke", rotation_pfad=str(welt / "format-rotation.json"),
        melder=lambda text: None)
    # #6084 W-MW-12c: kaputter Stand sperrt A nicht allein wegen des Merkers.
    assert [(k["cli"], k["model"]) for k in kand] == [B, A]
    assert "Orca-Stand nicht lesbar" in capsys.readouterr().err


@pytest.mark.parametrize("aufrufer", ["pruefer", "bau", "worker", "holdout",
                                        "nachpruefung", "graph", "ersatz"])
@pytest.mark.parametrize("merker", [False, True])
def test_frueheste_rueckkehr_in_doppelter_stunde(monkeypatch, welt, aufrufer, merker):
    import worker_start as ws
    import holdout_probe as hp
    import go_nachpruefung as gn

    frueh, spaet = "2026-10-25T02:50:00+02:00", "2026-10-25T02:10:00+01:00"
    jetzt = datetime.fromisoformat("2026-10-25T01:00:00+02:00")
    original_bewerte = ks.bewerte
    monkeypatch.setattr(ks, "bewerte", lambda *a, **kw:
                        original_bewerte(*a, **dict(kw, jetzt=jetzt)))
    stand = _stand(*[dict(anbieter=anbieter, fenster="Woche", prozent=100,
                         stand=jetzt.isoformat(), reset=reset)
                    for anbieter, reset in [("ChatGPT/Codex", frueh),
                                             ("opencode-go", spaet)]])
    _leser(monkeypatch, stand)
    # Fuer A liegt der Merker spaeter als sein Stand; fuer B umgekehrt.
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {
        gc.konto(A[1], cli=A[0]): {"bis": datetime.fromisoformat(spaet).timestamp()},
        gc.konto(B[1], cli=B[0]): {"bis": datetime.fromisoformat(frueh).timestamp()}
    } if merker else {})
    _wahl_sperren(monkeypatch)
    original_kandidaten = es.kandidaten

    def kandidaten(rolle, **kw):
        kw["kandidaten_fn"] = lambda: _paare([A, B])
        return original_kandidaten(rolle, **kw)

    monkeypatch.setattr(es, "kandidaten", kandidaten)
    monkeypatch.setattr(gc, "zugangsliste", lambda fn=None: _paare([A, B]))
    # #6084 W-MW-12c: die UTC-Reihenfolge der Messresets bleibt autoritativ.
    erwartet = "2026-10-25 02:50 CEST"
    if aufrufer == "pruefer":
        stat = {}
        assert gc.kandidaten_pruefer(
            "claude", kandidaten_fn=lambda: _paare([A, B]), karte_fn=lambda: KARTE,
            pruef_art="smoke", rotation_pfad=str(welt / "dst.json"),
            statistik=stat, melder=lambda text: None) == []
        # Eine fehlende Familie: die frueheste, nicht die kleine Wanduhrzahl.
        assert gc._nicht_pruefbar_ausschluss(stat, 1) == erwartet
        assert gc._nicht_pruefbar_ausschluss(stat, 2) == "2026-10-25 02:10 CET"
    elif aufrufer == "bau":
        monkeypatch.setattr(build, "_bau_karte", lambda melder=None: KARTE)
        info = {}
        assert build._waehle_bau_modell(melder=lambda text: None, wahl_info=info) is None
        assert info == {"kontingent_bis": erwartet}
    elif aufrufer == "ersatz":
        ent = _ersatz_entscheidung(_report(1, [_finding(adapter_exit=1, verdict=None,
                                                      model=C[1], cli=C[0])]))
        assert ent.abbruch and ent.kontingent_bis == erwartet
    else:
        if aufrufer == "worker":
            monkeypatch.setattr(mk, "kategorie_quelle", lambda: _routing_karte([A, B]))
            call = lambda: ws.modell_waehlen(ws.Aussen(welt))
        elif aufrufer == "holdout":
            call = lambda: hp._erster_kandidat("pruefer", ())
        elif aufrufer == "nachpruefung":
            call = lambda: gn.modell_waehlen(CL[1])
        else:
            call = lambda: gp.erstwahl("bauer", {
                "aktiv": True, "stationen": {"bauer": {"erstwahl": True}}})
        with pytest.raises((ValueError, RuntimeError, ws.WorkerFehler)) as exc:
            call()
        assert erwartet in str(exc.value)


# Runde sechzehn: notwendigkeit muss. Schreibstellen: dieser Test und
# kontingent_stand.bis_kurz/_kurze_zeit mit gemeinsamem Zonen-Zusatz.
# Abhaengigkeiten: bis_kurz -> Wahl-Abbruchtexte; _kurze_zeit ->
# uebersprungen_meldung/override_meldung; zeitpunkt/_zeit/ZONE bleiben gleich.
# Weitere Schreibstellen und Abhaengigkeits-Aenderungen: leer.
@pytest.mark.parametrize("wert,lang,kurz", [
    ("2026-10-25T02:30:00+02:00", "2026-10-25 02:30 CEST", "25.10. 02:30 CEST"),
    ("2026-10-25T02:30:00+01:00", "2026-10-25 02:30 CET", "25.10. 02:30 CET"),
    ("2026-10-25T01:59:00+02:00", "2026-10-25 01:59", "25.10. 01:59"),
    ("2026-10-25T03:00:00+01:00", "2026-10-25 03:00", "25.10. 03:00"),
    ("2026-10-24T02:30:00+02:00", "2026-10-24 02:30", "24.10. 02:30"),
    ("2026-03-29T01:59:00+01:00", "2026-03-29 01:59", "29.03. 01:59"),
    ("2026-03-29T03:00:00+02:00", "2026-03-29 03:00", "29.03. 03:00"),
])
def test_rueckkehr_text_in_doppelter_stunde_eindeutig(monkeypatch, wert, lang, kurz):
    # Anders als der Reihenfolge-Test: gleicher Wanduhrtext, beide Zonen;
    # ausserhalb der Doppelstunde darf die Anzeige keinen Zusatz bekommen.
    monkeypatch.setattr(ks, "ZONE", ks.ZoneInfo("Europe/Berlin"))
    assert ks.bis_kurz(wert) == lang
    assert ks._kurze_zeit(wert) == kurz


@pytest.mark.parametrize("utc_fallback", [False, True])
def test_bis_kurz_haengt_nicht_an_rechner_zeitzone(monkeypatch, utc_fallback):
    from datetime import timezone
    import time
    # Windows bietet kein tzset: die bisherige Rechnerzeit-Naht wird gezielt
    # auf UTC gestellt; der ganze Testsatz laeuft zusaetzlich mit TZ=UTC0.
    monkeypatch.setattr(time, "localtime", time.gmtime)
    if utc_fallback:
        monkeypatch.setattr(ks, "ZONE", timezone.utc)
    erwartet = "2026-10-25 00:50 UTC" if utc_fallback else "2026-10-25 02:50 CEST"
    assert ks.bis_kurz("2026-10-25T02:50:00+02:00") == erwartet


# Runde elf: notwendigkeit muss. Abhaengigkeiten vor Aenderung:
# kontingent_stand.lies -> bewerte/_fenster/main -> Wahl-Aufrufer;
# eskalation.kandidaten + pruefer_rotation.lies_sperren -> graph.erstwahl.
# Schreibstellen nur diese Tests und die beiden beauftragten Skripte;
# weitere Schreibstellen/Abhaengigkeits-Aenderungen: leer.
@pytest.mark.parametrize("liste,feld,lage", [
    (liste, feld, lage)
    for liste, felder in (("konten", ("konto", "prozent", "stand", "reset")),
                           ("anbieter", ("anbieter", "fenster", "prozent", "stand", "reset")))
    for feld in felder
    for lage in ("fehlt", "falscher_typ")
] + [
    (liste, feld, lage)
    for liste in ("konten", "anbieter")
    for feld, lage in (("eintrag", "kein_objekt"), ("prozent", "bool"),
                       ("prozent", "nan"), ("prozent", "inf"),
                       ("stand", "ohne_zone"), ("reset", "ohne_zone"),
                       ("stand", "kaputt"), ("reset", "kaputt"))
])
def test_leser_mit_kaputten_eintraegen_laeuft_mit_merker(
        monkeypatch, welt, capsys, liste, feld, lage):
    # Anders als der vorhandene Format-Test: aeussere Antwort ist gueltig,
    # erst ein Pflichtfeld im Eintrag ist kaputt; auch ungenutzte Zeilen pruefen.
    zeile = _zeile()
    if liste == "konten":
        zeile = {k: v for k, v in zeile.items() if k not in {"anbieter", "fenster"}}
        zeile["konto"] = ""
    if lage == "fehlt":
        del zeile[feld]
    elif lage == "kein_objekt":
        zeile = None
    else:
        zeile[feld] = {"falscher_typ": [], "bool": True, "nan": float("nan"),
                       "inf": float("inf"), "ohne_zone": "2026-12-29T15:00:00",
                       "kaputt": "keine Zeit"}[lage]
    daten = _stand()
    daten[liste] = [zeile]
    _leser(monkeypatch, daten)
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {
        gc.konto(A[1], cli=A[0]): {"bis": 9999999999}})
    kand = gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: _paare([A, B]), karte_fn=lambda: KARTE,
        pruef_art="smoke", rotation_pfad=str(welt / "eintrag-rotation.json"),
        melder=lambda text: None)
    # #6084 W-MW-12c: Merker bleibt nur Nachrang trotz kaputter Messzeile.
    assert [(k["cli"], k["model"]) for k in kand] == [B, A]
    assert "Orca-Stand nicht lesbar" in capsys.readouterr().err
    assert ks.main([], kandidaten=_paare([A, CL])) == 1
    assert "Orca-Stand nicht lesbar" in capsys.readouterr().err


def test_echte_leser_rueckgabe_bleibt_lesbar_auch_ohne_zahl(monkeypatch, welt, capsys):
    # Vorhandene namenlose Eingaben wiederverwenden, nicht den Leser nachbauen.
    from test_cockpit_orca_limits import welt as orca_eingaben, JETZT
    _roh, _antwort, lesen, _aufrufe = orca_eingaben.__wrapped__(welt, monkeypatch)
    daten = lesen()
    assert daten["lesbar"] is True
    assert any(z["prozent"] is None for z in daten["konten"] + daten["anbieter"])
    _leser(monkeypatch, daten)
    assert ks.lies(jetzt=JETZT) is daten
    assert ks.main([], jetzt=JETZT, kandidaten=_paare([A, B, CL])) == 0
    ausgabe = capsys.readouterr()
    assert ausgabe.err == ""
    assert "ungewiss" in ausgabe.out


@pytest.mark.parametrize("lage", ["merker_frueher", "merker_spaeter", "stand_spaeter",
                                    "ohne_leer", "frei", "frei_vor_gesperrt"])
def test_erstwahl_haelt_wenn_nur_gemerkte_sperren_uebrig(monkeypatch, welt, lage):
    zeile = _zeile(prozent=20 if lage == "ohne_leer" else 100, reset_in_h=10)
    reset = ks._zeit(zeile["reset"])
    merker_a = reset + timedelta(hours=-2 if lage == "stand_spaeter" else 5)
    merker_b = reset + timedelta(hours=-8 if lage == "merker_frueher" else 8)
    _leser(monkeypatch, _stand(zeile))
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {
        gc.konto(A[1], cli=A[0]): {"bis": merker_a.timestamp()},
        gc.konto(B[1], cli=B[0]): {"bis": merker_b.timestamp()}})
    original = es.kandidaten

    def kandidaten(rolle, **kw):
        kw["kandidaten_fn"] = lambda: _paare([A, B, C] if lage == "frei" else [A, B])
        result = original(rolle, **kw)
        if lage == "frei_vor_gesperrt":
            # Unabhaengig von der Rang-Sortierung muss erstwahl selbst frei nehmen.
            result.append(dict(cli=C[0], model=C[1], rang_gesperrt=0))
        return result

    monkeypatch.setattr(es, "kandidaten", kandidaten)
    profil = {"aktiv": True, "stationen": {"bauer": {"erstwahl": True}}}
    if lage in {"frei", "frei_vor_gesperrt"}:
        assert gp.erstwahl("bauer", profil) == C
    elif lage == "ohne_leer":
        bisher = kandidaten("bauer")[0]
        assert gp.erstwahl("bauer", profil) == (bisher["cli"], bisher["model"])
    else:
        # #6084 W-MW-12c: B hat nur einen Merker, keine Leermessung.
        assert gp.erstwahl("bauer", profil) == B


# Runde vierzehn, notwendigkeit: muss. Abhaengigkeiten vor Aenderung:
# kontingent_stand -> Holdout/Worker/Nachpruefung/Eskalations-Ersatz;
# Paar/Bau/Graph konsumieren dieselben Leer-Tupel. Weitere Schreibstellen: leer.
@pytest.mark.parametrize("aufrufer", ["paar", "ersatz", "bau", "worker",
                                        "holdout", "nachpruefung", "graph"])
@pytest.mark.parametrize("lage", ["mit_zulaessig", "nur_unzulaessig"])
def test_kontingent_grund_nur_mit_zulaessigem_konto(monkeypatch, welt, aufrufer, lage):
    import worker_start as ws
    import holdout_probe as hp
    import go_nachpruefung as gn

    frueh, spaet = _zeile(reset_in_h=2), _zeile("opencode-go", "Monat", reset_in_h=18)
    aufrufe = []
    _leser(monkeypatch, _stand(frueh, spaet), aufrufe=aufrufe)
    pool = [A] + ([B] if lage == "mit_zulaessig" else [])
    karte = {k: dict(v) for k, v in KARTE.items()}
    # Bau/Graph haben keinen Familien-Ausschluss; die echte Freigabe ist ihr Tor.
    if aufrufer in {"bau", "graph"}:
        karte[A]["freigabe"] = {"pruefung"}
    monkeypatch.setattr(es, "_bau_freigabe_quelle",
                        lambda: {k: set(v["freigabe"]) for k, v in karte.items()})
    monkeypatch.setattr(es, "_rufbare_modelle", lambda *a: list(pool))
    monkeypatch.setattr(gc, "zugangsliste", lambda fn=None: fn() if fn else _paare(pool))
    monkeypatch.setattr(es, "_zen_reserve_default", lambda: [])
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {})
    erwartet = ks.bis_kurz(spaet["reset"])
    if aufrufer == "paar":
        stat = {}
        paar, _, _ = gc.waehle_pairing(
            "claude", kandidaten_fn=lambda: _paare(pool),
            bau_modell=A[1], pruef_art="audit", pruef_stufe="leicht",
            reserve_fn=lambda: [], rotation_pfad=str(welt / "matrix.json"),
            statistik=stat, melder=lambda text: None)
        assert paar == []
        bis = gc._nicht_pruefbar_ausschluss(stat, 1)
        text = "Kontingent " + bis if bis else "kein passender Pruefer"
    elif aufrufer == "ersatz":
        rep = _report(1, [_finding(adapter_exit=1, verdict=None, cli=C[0], model=C[1])])
        st = _state(pruef_art="audit", pruef_stufe="leicht", build_model=A[1])
        fp = es.fingerprint(es.Situation.PRUEF_INFRA_SONST, st, rep)
        st.update(stufe=1, fingerprint_historie=[fp], versuche_infra=1)
        ent = es._entscheide_kern(st, rep, "pruefung", jetzt=1001.0)
        assert ent.abbruch and not ent.pruefer_override
        text = ("Kontingent " + ent.kontingent_bis
                if ent.nicht_pruefbar == "kontingent" else "kein passender Pruefer")
    elif aufrufer == "bau":
        monkeypatch.setattr(build, "_bau_karte", lambda melder=None: karte)
        info = {}
        assert build._waehle_bau_modell(melder=lambda text: None, wahl_info=info) is None
        text = "Kontingent " + info["kontingent_bis"] if info else "kein Bau-Modell"
    else:
        if aufrufer == "worker":
            monkeypatch.setattr(mk, "kategorie_quelle", lambda: _routing_karte([B]))
            call = lambda: ws.modell_waehlen(ws.Aussen(welt))
        elif aufrufer == "nachpruefung":
            call = lambda: gn.modell_waehlen(A[1])
        elif aufrufer == "holdout":
            # Die Engine darf ihre Leer-Buchfuehrung vor dem Familien-Filter
            # liefern: der Holdout muss auch an dieser Grenze selbst filtern.
            original = es.kandidaten

            def kandidaten(slot, *, ausschluss_familien, statistik, **kw):
                assert ausschluss_familien == (FAM[A[1]],)
                return original(slot, statistik=statistik, **kw)

            monkeypatch.setattr(es, "kandidaten", kandidaten)
            call = lambda: hp._erster_kandidat("pruefer", (FAM[A[1]],))
        else:
            call = lambda: gp.erstwahl("bauer", {
                "aktiv": True, "stationen": {"bauer": {"erstwahl": True}}})
        if aufrufer == "graph" and lage == "nur_unzulaessig":
            assert call() is None
            text = "kein Bau-Modell"
        else:
            with pytest.raises((ValueError, RuntimeError, ws.WorkerFehler)) as exc:
                call()
            text = str(exc.value)
    if lage == "mit_zulaessig":
        assert "Kontingent" in text and erwartet in text
        assert ks.bis_kurz(frueh["reset"]) not in text
    else:
        assert "Kontingent" not in text
    assert len(aufrufe) == 1


@pytest.mark.parametrize("lage", ["merker", "stand", "unzulassig"])
def test_ersatz_gegenrechnung_nach_zen_reserve(monkeypatch, welt, lage):
    zeile = _zeile("opencode-go", "Monat", reset_in_h=18)
    reset = ks._zeit(zeile["reset"])
    aufrufe, reserve = [], []
    _leser(monkeypatch, _stand(zeile) if lage == "stand" else _stand(), aufrufe=aufrufe)
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {
        gc.konto(B[1], cli=B[0]): {"bis": reset.timestamp()}})
    monkeypatch.setattr(es, "_rufbare_modelle", lambda *a: [C])
    monkeypatch.setattr(gc, "zugangsliste", lambda fn=None: fn() if fn else _paare([C]))

    def zen():
        reserve.append(1)
        return _paare([A2 if lage == "unzulassig" else B])

    monkeypatch.setattr(es, "_zen_reserve_default", zen)
    rep = _report(1, [_finding(adapter_exit=1, verdict=None, cli=C[0], model=C[1]),
                      _finding()])
    st = _state(pruef_art="smoke", pruef_stufe="schwer")
    fp = es.fingerprint(es.Situation.PRUEF_INFRA_SONST, st, rep)
    st.update(stufe=1, fingerprint_historie=[fp], versuche_infra=1)
    ent = es._entscheide_kern(st, rep, "pruefung", jetzt=1001.0)
    # #6084 W-MW-12c: Reserve-Konto mit blossem Merker bleibt nutzbar.
    if lage == "merker":
        assert not ent.abbruch and ent.pruefer_override == [(0, *B)]
        assert not ent.nicht_pruefbar and ent.kontingent_bis is None
    elif lage == "unzulassig":
        assert ent.abbruch and not ent.pruefer_override
        assert not ent.nicht_pruefbar and not ent.kontingent_bis
    else:
        assert ent.abbruch and not ent.pruefer_override
        assert ent.nicht_pruefbar == "kontingent"
        assert ent.kontingent_bis == ks.bis_kurz(reset)
        assert ent.kontingent_bis in ent.grund
    assert len(aufrufe) == 1 and reserve == [1]


# --- 10 — Schalter aus: allein der Merker wie heute --------------------------
def test_schalter_aus_wahl_unveraendert(monkeypatch, welt, capsys):
    monkeypatch.setenv("KS_KONTINGENT_LESEN", "aus")
    monkeypatch.setattr(ks, "lesen",
                        lambda **kw: pytest.fail("Leser darf bei aus nie laufen"))
    meldungen, statistik = [], {}
    kand = gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: _paare([A, B]),
        karte_fn=lambda: KARTE, rotation_pfad=str(welt / "rot.json"),
        melder=meldungen.append, statistik=statistik, kontingent=None)
    assert {(k["cli"], k["model"]) for k in kand} == {A, B}
    assert all(not k.get("kontingent_hinten") for k in kand)
    assert statistik["kontingent_leer"] == []
    assert "[kontingent] HINWEIS:" in capsys.readouterr().err

    paar, _quelle, _reserve = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: _paare([A, B]),
        karte_fn=lambda: KARTE, reserve_fn=lambda: pytest.fail("Reserve unnoetig"),
        rotation_pfad=str(welt / "rot2.json"), melder=lambda text: None)
    assert {(c, m) for c, m in paar} == {A, B}


@pytest.mark.parametrize("code", [gc.EX_RUN_ERROR, gc.EX_GO])
def test_graph_erkennt_kontingent_als_werkzeug_ausfall(code):
    bis = "2026-12-29 15:00"
    report = _report(code, nicht_pruefbar="kontingent", kontingent_bis=bis)
    ent = es._entscheide_kern(_state(), report, "pruefung", jetzt=1001.0)
    assert ent.situation == es.Situation.PRUEF_INFRA_LIMIT
    assert ent.abbruch is True
    assert bis in ent.grund
    assert ent.nicht_pruefbar == "kontingent" and ent.kontingent_bis == bis
    assert gp._abbruch_anlass(ent.situation.value, ent.grund) == "werkzeug_ausfall"


def test_gegenrechnung_nach_reserve_neu(monkeypatch, welt):
    aufrufe = []
    _leser(monkeypatch, _stand(), aufrufe=aufrufe)
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {
        gc.konto(A[1], cli=A[0]): {"bis": 9999999999}})
    stat = {}
    pfad = str(welt / "reserve-rotation.json")
    paar, _quelle, _rest = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: _paare([A]),
        reserve_fn=lambda: _paare([R]), karte_fn=lambda: KARTE,
        pruef_art="smoke", rotation_pfad=pfad, statistik=stat,
        melder=lambda text: None)
    # #6084 W-MW-12c: A ist nur nachrangig, die Reserve ergaenzt die zweite Familie.
    assert set(paar) == {A, R}
    assert gc._nicht_pruefbar_ausschluss(stat, 2) is None
    assert len(aufrufe) == 1
    assert set(pr.lies(pfad=pfad)["claude"]) == {pr.schluessel(*p) for p in (A, R)}


@pytest.mark.parametrize("anfang,cli,abbruch", [
    ("ChatGPT usage limit reached.", "opencode", "opencode_strukturierter_fehler"),
    ("The ChatGPT user has reached their Subscription Sharing usage limit.",
     "pi", "pi_assistant_error"),
])
# #6084 W-MW-12c: volle Anbieterzeit, ohne Anbieterzeit keine Ersatzfrist.
@pytest.mark.parametrize("reset,dauer", [(" Resets in 2 days", 2 * 24 * 3600),
                                          (" Resets in 2hr 0min", 2 * 3600),
                                          ("", None)])
def test_chatgpt_limit_mit_reset_zeit(monkeypatch, welt, anfang, cli, abbruch, reset, dauer):
    jetzt = 1800000000.0
    finding = _finding(adapter_exit=1, returncode=1, verdict=None, cli=cli)
    finding.update(strukturierter_fehler_art="provider", abbruch_grund=abbruch,
                   strukturierter_fehler_text=anfang + reset)
    pfad = str(welt / "limit.json")
    gc._merke_kontingent_sperren([finding], pfad=pfad, jetzt=jetzt,
                               melder=lambda text: None)
    sperren = pr.lies_sperren(pfad=pfad, jetzt=jetzt)
    assert sperren[gc.konto(A[1], cli=cli)]["bis"] == (jetzt + dauer if dauer else None)
    assert (finding["fenster_ende"] == "unbekannt") is (not reset)


def test_reset_zeit_aus_stderr_bleibt_erhalten(welt):
    jetzt = 1800000000.0
    finding = _finding(adapter_exit=1, returncode=1, verdict=None)
    finding.update(
        strukturierter_fehler_art="provider",
        strukturierter_fehler_text="Weekly usage limit reached",
        abbruch_grund="kontingent_erschoepft",
        stderr_tail="level=ERROR error.error=Weekly usage limit reached. Resets in 12 days")
    pfad = str(welt / "stderr-limit.json")
    gc._merke_kontingent_sperren([finding], pfad=pfad, jetzt=jetzt,
                               melder=lambda text: None)
    sperre = pr.lies_sperren(pfad=pfad, jetzt=jetzt)[gc.konto(A[1], cli=A[0])]
    # #6084 W-MW-12c: keine Kappung der zwoelf Anbietertage.
    assert sperre["bis"] == jetzt + 12 * 24 * 3600
    assert finding["fenster_ende"] == gc._iso_kurz(jetzt + 12 * 24 * 3600)


@pytest.mark.parametrize("lage", ["leer", "ohne", "ungeeignet", "alt", "falsches_feld"])
def test_graph_nennt_kontingent_beim_bauen(monkeypatch, welt, lage):
    from types import SimpleNamespace

    zeile = _zeile(reset_in_h=18)
    aufrufe = []
    _leser(monkeypatch, _stand(zeile), aufrufe=aufrufe)
    original = es.kandidaten

    def kandidaten(rolle, **kw):
        kw["kandidaten_fn"] = lambda: _paare([A])
        return original(rolle, **kw)

    monkeypatch.setattr(es, "kandidaten", kandidaten)
    # Echte Nicht-Kontingent-Ursache bleibt geprueft: kein Konto mit Bau-Freigabe.
    karte = {k: dict(v) for k, v in KARTE.items()}
    if lage == "ungeeignet":
        karte[A]["freigabe"] = {"pruefung"}
    monkeypatch.setattr(build, "_bau_karte", lambda melder=None: karte)
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a, **k: None)
    monkeypatch.setattr(gp, "_ist_test_welle", lambda *a: True)
    monkeypatch.setattr(gp, "plan_wurzel", lambda state: welt)
    bericht = {}

    def lauf(cmd, **kw):
        if "--wahl-bericht" not in cmd:
            return subprocess.CompletedProcess(cmd, 1, "", "")
        pfad = Path(cmd[cmd.index("--wahl-bericht") + 1])
        if lage in ("leer", "ohne", "ungeeignet"):
            args = SimpleNamespace(modellwahl="bauer")
            code = build._weiterzieh_zuege(
                args, None, str(pfad), set(), {A} if lage == "ohne" else set(), build._Vorgaenger())
            bericht.update(json.loads(pfad.read_text(encoding="utf-8")))
        else:
            code = 1
            bericht.update(wahl="kein_modell_frei")
            if lage == "falsches_feld":
                bericht["kontingent_bis"] = {"ungueltig": True}
            pfad.write_text(json.dumps(bericht), encoding="utf-8")
        return subprocess.CompletedProcess(cmd, code, "", "")

    monkeypatch.setattr(gp.subprocess, "run", lauf)
    st = _state(build_cli=A[0], build_model=A[1], build_task_file="task.md",
                build_out_dir=str(welt), bau_kontingent_bis="veraltet",
                bau_wechsel_ausschluss={"art": "konto", "cli": C[0], "model": C[1]})
    updates = gp.build_node(st)
    st.update(updates)
    ent = es._entscheide_kern(st, None, "bau", jetzt=1001.0)
    assert ent.situation is es.Situation.BAU_KEIN_MODELL and ent.abbruch
    assert "bau_kontingent_bis" in gp.GraphState.__annotations__
    if lage in ("leer", "ohne"):
        # Runde 4/Fund 1: auch benutzt ohne Merker behaelt die Leer-Stand-Zeit.
        assert "kein Kontingent" not in ent.grund
        bis = ks.bis_kurz(zeile["reset"])
        assert bericht["kontingent_bis"] == bis
        assert updates["bau_kontingent_bis"] == bis
        assert "Kontingent" in ent.grund and bis in ent.grund
        assert len(aufrufe) == 1
    else:
        assert "kein Kontingent" in ent.grund
        if lage == "ungeeignet":
            assert "kontingent_bis" not in bericht
        assert updates["bau_kontingent_bis"] is None
        assert "veraltet" not in ent.grund
    # Ein frischer fester Zug darf die vorherige Kontingent-Lage nicht erben.
    st["bau_kontingent_bis"] = "veraltet"
    assert gp.build_node(st)["bau_kontingent_bis"] is None


def test_leser_import_fehler_laeuft_mit_merker(monkeypatch, welt, capsys):
    import builtins
    import importlib.util
    import zoneinfo
    original_import = builtins.__import__
    versuche = []

    def ohne_leser(name, *args, **kwargs):
        if name == "cockpit_orca_limits":
            versuche.append(name)
            raise ModuleNotFoundError("privat")
        return original_import(name, *args, **kwargs)

    def ohne_zone(*args):
        raise zoneinfo.ZoneInfoNotFoundError("privat")

    monkeypatch.setattr(builtins, "__import__", ohne_leser)
    monkeypatch.setattr(zoneinfo, "ZoneInfo", ohne_zone)
    spec = importlib.util.spec_from_file_location("kontingent_ohne_leser", ks.__file__)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    assert versuche == []
    monkeypatch.setenv("KS_KONTINGENT_LESEN", "aus")
    assert modul.lies()["lesbar"] is False
    assert versuche == []
    monkeypatch.delenv("KS_KONTINGENT_LESEN")
    monkeypatch.setitem(sys.modules, "kontingent_stand", modul)
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {
        gc.konto(A[1], cli=A[0]): {"bis": 9999999999}})
    kand = gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: _paare([A, B]), karte_fn=lambda: KARTE,
        pruef_art="smoke", rotation_pfad=str(welt / "import-rotation.json"),
        melder=lambda text: None)
    # #6084 W-MW-12c: ohne Leser bleibt A letzter Ausweg.
    assert [(k["cli"], k["model"]) for k in kand] == [B, A]
    assert len(versuche) == 1
    text = capsys.readouterr().err
    assert "[kontingent] HINWEIS:" in text and "privat" not in text


@pytest.mark.parametrize("ausgeschlossen", [False, True])
def test_worker_nennt_kontingent_trotz_unpassendem_rest(monkeypatch, welt, ausgeschlossen):
    import worker_start as ws
    zeile = _zeile()
    aufrufe = []
    _leser(monkeypatch, _stand(zeile), aufrufe=aufrufe)
    monkeypatch.setattr(es, "_rufbare_modelle", lambda *a: [A, B])
    monkeypatch.setattr(mk, "kategorie_quelle", lambda: _routing_karte([A]))
    with pytest.raises(ws.WorkerFehler) as exc:
        ws.modell_waehlen(ws.Aussen(welt), ausgeschlossen=[A] if ausgeschlossen else [])
    text = str(exc.value)
    if ausgeschlossen:
        assert "Kontingent" not in text
    else:
        assert "Kontingent" in text and ks.bis_kurz(zeile["reset"]) in text
    assert len(aufrufe) == 1


@pytest.mark.parametrize("lage", ["spaetere_freigabe", "ohne_freigabe", "ausgeschlossen"])
def test_worker_ohne_kandidaten_nennt_gefilterte_rueckkehr(monkeypatch, welt, lage):
    import worker_start as ws

    frueh, spaet = "2026-12-29 15:00", "2027-01-02 15:00"
    leer = [(*A, FAM[A[1]], ks.zeitpunkt("2026-12-29T15:00:00+01:00")),
            (*B, FAM[B[1]], ks.zeitpunkt("2027-01-02T15:00:00+01:00"))]
    aufrufe = []

    def kandidaten(rolle, *, statistik, **kw):
        aufrufe.append(rolle)
        statistik["kontingent_leer"] = list(leer)
        return []

    monkeypatch.setattr(es, "kandidaten", kandidaten)
    traeger = [] if lage == "ohne_freigabe" else [B]
    monkeypatch.setattr(mk, "kategorie_quelle", lambda: _routing_karte(traeger))
    aussen = ws.Aussen(welt)
    ausgeschlossen = [A, B] if lage == "ausgeschlossen" else []
    with pytest.raises(ws.WorkerFehler) as exc:
        ws.modell_waehlen(aussen, ausgeschlossen=ausgeschlossen)
    text = str(exc.value)
    assert aufrufe == ["prozess"]
    # Die Rueckkehr kommt jetzt aus Wahl.kontingent_bis; kein Nebenkanal am Aussen.
    if lage == "spaetere_freigabe":
        assert text == ("kein routing-Modell: Kontingent leer. "
                        + es.kontingent_rueckkehr_text(spaet))
        assert frueh not in text
    else:
        assert "kein rufbares Modell traegt heute die Freigabe 'routing'" in text
        assert text == "kein rufbares Modell traegt heute die Freigabe 'routing'"
        assert "Kontingent" not in text
        assert frueh not in text and spaet not in text
    assert "Kandidaten der Engine nicht lesbar" not in text


def test_pruefgut_rotation_stellt_hinten_nach_reihum(monkeypatch, welt):
    import importlib
    monkeypatch.syspath_prepend(str(_SCRIPTS / "bench" / "pruefreihe2"))
    pb = importlib.import_module("pruefgut_bau")
    orig = es.kandidaten
    # V7: Benchmark-Nachrang bleibt fuer unbekannten Reset getestet;
    # ein alter Stand mit bekanntem Reset ist jetzt zu Recht ausgeschlossen.
    _leser(monkeypatch, _stand(dict(_zeile(stand_alter_h=25), reset=None)))

    def kandidaten_mit_pool(rolle, *args, **kwargs):
        kwargs.setdefault("kandidaten_fn", lambda: _paare([A, A2, B, C]))
        return orig(rolle, *args, **kwargs)

    monkeypatch.setattr(es, "kandidaten", kandidaten_mit_pool)
    # Echter Vermerk: freie Modelle zuletzt gezogen, volle ohne Reset unbenutzt.
    pfad = str(welt / "pruefgut-rotation.json")
    zuletzt = [B, C]
    pr.zieh("test-pruefgut", lambda _: (None, zuletzt), pfad=pfad)
    original_zieh = pr.zieh
    monkeypatch.setattr(pr, "zieh", lambda key, fn, **kw:
                        original_zieh(key, fn, pfad=pfad, **kw))
    kandidaten = pb._rotation_kandidaten()
    assert all(k.get("kontingent_hinten") for k in kandidaten if k["model"] in (A[1], A2[1]))
    erwartet = [k for k in pr.reihum(kandidaten, pr.lies(pfad=pfad)["test-pruefgut"])
                if not k.get("kontingent_hinten")][0]
    wahl = pb.modell_aus_rotation("test-pruefgut")
    assert wahl["model"] == erwartet["model"]
    # Das volle Konto ohne Reset bleibt als letzte Moeglichkeit waehlbar.
    monkeypatch.setattr(es, "kandidaten", lambda *a, **kw: [
        k for k in kandidaten if k["model"] == A[1]])
    assert pb.modell_aus_rotation("test-pruefgut")["model"] == A[1]


@pytest.mark.parametrize("leer", [True, False])
def test_rueckkehr_beim_bauen_zaehlt_reine_merker_sperre(monkeypatch, welt, leer):
    zeile = _zeile(prozent=100 if leer else 20, reset_in_h=18)
    reset = ks._zeit(zeile["reset"])
    frueh = reset - timedelta(hours=16)
    spaet = reset + timedelta(hours=6)
    _leser(monkeypatch, _stand(zeile))
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {
        gc.konto(A[1], cli=A[0]): {"bis": spaet.timestamp()},
        gc.konto(B[1], cli=B[0]): {"bis": frueh.timestamp()}})
    _wahl_sperren(monkeypatch)
    orig = es.kandidaten

    def kandidaten_mit_pool(rolle, *args, **kwargs):
        kwargs.setdefault("kandidaten_fn", lambda: _paare([A, B]))
        return orig(rolle, *args, **kwargs)

    monkeypatch.setattr(es, "kandidaten", kandidaten_mit_pool)
    monkeypatch.setattr(build, "_bau_karte", lambda melder=None: KARTE)
    meldungen, info = [], {}
    # #6084 W-MW-12c: B hat keinen leeren Messwert und bleibt letzter Ausweg.
    assert build._waehle_bau_modell(melder=meldungen.append, wahl_info=info) == (B if leer else A)
    rueckkehr = [m for m in meldungen if "kein_modell_frei" in m]
    assert not info.get("kontingent_bis")
    assert rueckkehr == []


@pytest.mark.parametrize("spaeter", ["merker", "stand"])
def test_rueckkehr_beim_bauen_nimmt_spaetere_merker_sperre(monkeypatch, welt, spaeter):
    zeile = _zeile(reset_in_h=10)
    reset = ks._zeit(zeile["reset"])
    merker = reset + timedelta(hours=5 if spaeter == "merker" else -5)
    _leser(monkeypatch, _stand(zeile))
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {
        gc.konto(A[1], cli=A[0]): {"bis": merker.timestamp()}})
    _wahl_sperren(monkeypatch)
    orig = es.kandidaten

    def kandidaten_mit_pool(rolle, *args, **kwargs):
        kwargs.setdefault("kandidaten_fn", lambda: _paare([A]))
        return orig(rolle, *args, **kwargs)

    monkeypatch.setattr(es, "kandidaten", kandidaten_mit_pool)
    monkeypatch.setattr(build, "_bau_karte", lambda melder=None: KARTE)
    meldungen = []
    assert build._waehle_bau_modell(melder=meldungen.append) is None
    rueckkehr = [m for m in meldungen if "kein_modell_frei" in m]
    assert len(rueckkehr) == 1
    # #6084 W-MW-12c: der Messreset allein bestimmt die Rueckkehr.
    assert ks.bis_kurz(reset) in rueckkehr[0]


@pytest.mark.parametrize("lage", ["alter", "reset_vorn", "reset_erreicht"])
def test_alter_ueber_zeitumstellung(lage):
    jetzt = datetime.fromisoformat("2026-10-25T12:30:00+01:00")
    stand, reset = "2026-10-24T12:30:00+02:00", "2026-10-26T12:30:00+01:00"
    if lage != "alter":
        jetzt = datetime.fromisoformat("2026-10-25T02:30:00+01:00")
        stand = "2026-10-25T01:30:00+02:00"
        reset = "2026-10-25T02:15:00+01:00"
        if lage == "reset_vorn":
            jetzt = datetime.fromisoformat("2026-10-25T02:45:00+02:00")
    wert = ks.bewerte(_stand(dict(anbieter="ChatGPT/Codex", fenster="Woche",
                                  prozent=100, stand=stand, reset=reset)),
                      *A, gc.konto(A[1], cli=A[0]), jetzt=jetzt)
    # V7: 25 reale Stunden ueber die Herbstumstellung loesen keine Sperre;
    # allein das erreichte Reset tut dies, weiterhin nach UTC verglichen.
    assert wert["status"] == ("ungewiss" if lage == "reset_erreicht" else "leer")
    assert wert["hinten"] is False
    assert wert["bis"] == (None if lage == "reset_erreicht" else ks._iso(ks._zeit(reset)))
    assert wert["stand"] == ks._iso(ks._zeit(stand))


@pytest.mark.parametrize("gedaechtnis", ["leere_konten", "benutzt", "konto_ausschluss",
                                         "modell_ausschluss", "ohne_schreibrecht",
                                         "ohne_freigabe"])
def test_rueckkehr_nennt_im_aufruf_geleertes_konto(monkeypatch, welt, gedaechtnis):
    zeile = _zeile(reset_in_h=40)
    frueh = ks._zeit(zeile["reset"]) - timedelta(hours=38)
    _leser(monkeypatch, _stand(zeile))
    monkeypatch.setattr(pr, "lies_sperren", lambda *a, **kw: {
        gc.konto(B[1], cli=B[0]): {"bis": frueh.timestamp()}})
    _wahl_sperren(monkeypatch)
    original = es.kandidaten

    def kandidaten(rolle, **kw):
        kw["kandidaten_fn"] = lambda: _paare([A, B])
        return original(rolle, **kw)

    monkeypatch.setattr(es, "kandidaten", kandidaten)
    karte = {k: dict(v) for k, v in KARTE.items()}
    monkeypatch.setattr(build, "_bau_karte", lambda melder=None: karte)
    kwargs = {}
    if gedaechtnis == "leere_konten":
        kwargs["leere_konten"] = {gc.konto(B[1], cli=B[0])}
    elif gedaechtnis == "benutzt":
        kwargs["benutzt"] = {B}
    elif gedaechtnis.endswith("ausschluss"):
        art = (build.AUSSCHLUSS_ART_MODELL if gedaechtnis == "modell_ausschluss"
               else build.AUSSCHLUSS_ART_KONTO)
        kwargs["ausschluss"] = (art, *B)
    elif gedaechtnis == "ohne_freigabe":
        karte[B]["freigabe"] = {"pruefung"}
    else:
        # Ohne schreibfaehige CLI bleibt kein Bau-Konto uebrig.
        monkeypatch.setattr(build, "SCHREIBFAEHIGE_CLIS", ())
    info = {}
    assert build._waehle_bau_modell(melder=lambda text: None, wahl_info=info,
                                   **kwargs) is None
    if gedaechtnis == "ohne_schreibrecht":
        assert info == {}
    else:
        # #6084 W-MW-12c: Aufruf-Sperren bleiben; Merker liefern keine Zeit.
        zeit = zeile["reset"]
        assert info == {"kontingent_bis": ks.bis_kurz(zeit)}


@pytest.mark.parametrize("bis", [None, "2026-12-29 15:00"])
def test_graph_halttext_nennt_kontingent_beim_bauen(monkeypatch, capsys, bis):
    monkeypatch.setattr(gp, "_uebergabe_schreiben", lambda *a: None)
    st = _state(bau_kontingent_bis=bis, build_returncode=1,
                bau_wahl_lage="kein_modell_frei")
    ent = es._entscheide_kern(st, None, "bau", jetzt=1001.0)
    st.update(abbruch_grund=ent.grund,
              eskalation_log=[{"situation": ent.situation.value}])
    gp.abbruch_node(st)
    text = capsys.readouterr().err
    if bis:
        assert "kein Kontingent" not in text
        assert "Kontingent" in text and bis in text
    else:
        assert "kein Kontingent" in text


def test_graph_prueferersatz_kontingent_ist_werkzeug_ausfall(monkeypatch, welt, capsys):
    _leser(monkeypatch, _stand(_zeile(), _zeile("opencode-go", "Monat")))
    monkeypatch.setattr(gc, "zugangsliste", lambda fn=None: _paare([A, B]))
    rep = _report(4, [_finding(verdict=None)])
    fp = es.fingerprint(es.Situation.PRUEF_UNPARSBAR, _state(), rep)
    st = _state(stufe=1, fingerprint_historie=[fp], versuche_inhalt=1,
                pruefen_report=rep, letzte_quelle="pruefung")
    monkeypatch.setattr(gp, "_check_test_gate", lambda state: (True, ""))
    monkeypatch.setattr(gp, "_uebergabe_schreiben", lambda *a: None)
    monkeypatch.setattr(es, "entscheide", lambda state, report, quelle, policy:
                        es._entscheide_kern(state, report, quelle, jetzt=1001.0))
    st.update(gp.eskalation_node(st))
    letzter = st["eskalation_log"][-1]
    assert letzter["abbruch"] is True
    assert gp.route_nach_eskalation(st) == "abbruch_node"
    assert letzter.get("nicht_pruefbar") == "kontingent"
    assert letzter.get("kontingent_bis")
    halte = []
    monkeypatch.setattr(gp, "_require_test_welle", lambda *a: None)
    monkeypatch.setattr(gp, "_ist_test_welle", lambda *a: False)
    monkeypatch.setattr(gp, "_halt_spur_schreiben",
                        lambda state, grund, text, **kw: halte.append(kw["anlass"]))
    gp.abbruch_node(st)
    assert halte == ["werkzeug_ausfall"]
    text = capsys.readouterr().err
    assert "Eskalations-Obergrenze erreicht" not in text
    assert "Kontingent" in text and letzter["kontingent_bis"] in text
    assert gp._abbruch_anlass(letzter["situation"], letzter["grund"],
                              nicht_pruefbar=letzter["nicht_pruefbar"]) == "werkzeug_ausfall"
