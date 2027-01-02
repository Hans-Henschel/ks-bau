"""W11-Fix: Ableitungen durch echten Starter, echte Ablage und Tafel."""
import json

import pytest
import worker_ablage as wa
import test_worker_start as ts
import test_worker_urteile as tu
from test_worker_w11fix_eingeschraenkt_beispiele import starte, tafel


pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Importiert die Beispiel-Datei der Welle und damit test_worker_pr_tag.py, das das Skript als Kindprozess mit gefaelschtem gh startet; der Starter-Lauf selbst ist leicht.",
    zustaendig="Ticket #2587 (W11-Fix)",
)

E = {"quelle": "Test", "grund": "fehlt", "auswirkung": "nicht gelesen"}


@pytest.mark.parametrize("trocken", [False, True])
def test_s1_starter_ausgabe_und_trocken(tmp_path, trocken):
    ort = ts.ort.__wrapped__(tmp_path)
    f = ts.Fake(ort, modell="nein", skript=dict(ts.SKRIPT_AUS, eingeschraenkt=[E]))
    rc, text = ts.lauf(ort, f, trocken=trocken)
    assert rc == 0
    assert "EINGESCHRÄNKT · aufraeumen · Test: fehlt (nicht gelesen)" in text
    lage = wa.lage_lesen()
    if trocken:
        assert lage == {"laeufe": [], "faelle": []}
    else:
        assert json.loads(lage["laeufe"][0]["eingeschraenkt"]) == [E]
        assert "aufraeumen · EINGESCHRÄNKT · Test: fehlt (nicht gelesen)" in tafel("aufraeumen")


def test_a4_und_skript_vorrang_dedupliziert(tmp_path):
    e = {"quelle": "cli", "grund": "Programme nicht abgefragt", "auswirkung": "Skriptgrund gilt"}
    daten = dict(ts.SKRIPT_AUS, eingeschraenkt=[e], zaehler_arten={
        "cli": dict(programme=3, neu=0, nicht_mehr_im_bestand=0, ohne_quelle=0, nicht_abgefragt=2),
        "dienst": dict(programme=2, neu=0, nicht_mehr_im_bestand=0, ohne_quelle=0, nicht_abgefragt=1)})
    assert starte(tmp_path, "aufraeumen", "aufraeumen", daten)[0] == 0
    eintraege = json.loads(wa.lage_lesen()["laeufe"][0]["eingeschraenkt"])
    assert eintraege == [e, {"quelle": "dienst", "grund": "Programme nicht abgefragt",
                            "auswirkung": "1 Programme nicht abgefragt"}]
    assert tafel("aufraeumen").count(" · EINGESCHRÄNKT · ") == 2


def test_a3_classifier_ohne_urteil(tmp_path):
    ort = tu.ort.__wrapped__(tmp_path)
    f = tu.Fake(ort, [tu.vorschlag(101), tu.vorschlag(102)], urteile={101: "ausfall: keine Antwort"})
    rc, ausgabe = tu.lauf(ort, f)
    assert rc == 0, ausgabe
    assert json.loads(wa.lage_lesen()["laeufe"][0]["eingeschraenkt"]) == [{
        "quelle": "Urteilsstufe", "grund": "1 Vorschläge vom Modell nicht bewertet",
        "auswirkung": "ohne Urteil, nicht gemeldet; Modell agy/m1"}]
    assert "vorschlaege · EINGESCHRÄNKT · Urteilsstufe:" in tafel("vorschlaege")


def test_starter_fehler_nach_einschraenkung_heilt_nicht_still(tmp_path):
    daten = dict(ts.SKRIPT_AUS, eingeschraenkt=[E])
    assert starte(tmp_path, "aufraeumen", "aufraeumen", daten)[0] == 0
    daten["eingeschraenkt"] = [{"quelle": "kaputt"}]
    assert starte(tmp_path, "aufraeumen", "aufraeumen", daten)[0] == 1
    letzter = wa.lage_lesen()["laeufe"][0]
    assert letzter["art"] == "fehler" and letzter["eingeschraenkt"] == "[]"
    assert " · FEHLER · " in tafel("aufraeumen")
    assert " · EINGESCHRÄNKT · " not in tafel("aufraeumen")


def pruefe_skriptweg(tmp_path, routine, daten, erwartet):
    assert bool(daten["eingeschraenkt"]) is erwartet
    rc, ausgabe = starte(tmp_path, routine, routine.replace("-", "_"), daten)
    assert rc == 0, ausgabe
    text = tafel(routine)
    assert (" · EINGESCHRÄNKT · " in text) is erwartet
    if erwartet:
        for e in daten["eingeschraenkt"]:
            assert "%s · EINGESCHRÄNKT · %s: %s (%s)" % (
                routine, *[" ".join(e[k].split()) for k in ("quelle", "grund", "auswirkung")]) in text


@pytest.mark.parametrize("ausfall", [True, False])
def test_e4_systemzustand_skript_starter_tafel(tmp_path, ausfall):
    import test_worker_systemzustand as t
    welt = t.Welt()
    if ausfall:
        welt.gh_fehler["orgs"] = t.GH_403
    daten, _ = t.lauf(welt)
    pruefe_skriptweg(tmp_path, "systemzustand", daten, ausfall)


@pytest.mark.parametrize("ausfall", [True, False])
def test_e4_vorschlaege_skript_starter_tafel(tmp_path, monkeypatch, ausfall):
    import test_worker_vorschlaege as t
    basis = tmp_path / "worktrees"
    basis.mkdir()
    tickets, prs = t.welt()
    daten = t.lauf(monkeypatch, basis, tickets, prs, kaputt_ticket=[101] if ausfall else [])
    assert bool(daten["eingeschraenkt"]) is ausfall
    ort = tu.ort.__wrapped__(tmp_path)
    f = tu.Fake(ort, daten["vorschlaege"])
    f.festes_skript = lambda *args, **kw: daten
    rc, ausgabe = tu.lauf(ort, f)
    assert rc == 0, ausgabe
    assert ("vorschlaege · EINGESCHRÄNKT · " in tafel("vorschlaege")) is ausfall


@pytest.mark.parametrize("ausfall", [True, False])
def test_e4_wackler_skript_starter_tafel(tmp_path, ausfall):
    import test_worker_wackler as t
    welt = t.Welt()
    job = t.gleicher_baum(welt)
    if ausfall:
        welt.fehler["actions/jobs/%d/logs" % job] = t.ww.GhFehler(410, "HTTP 410")
    daten = t.auswerten(welt)
    pruefe_skriptweg(tmp_path, "wackler", daten, ausfall)


def test_lauf_schliesst_nie_nur_fall_erledigt_und_erneute_meldung_oeffnet(tmp_path):
    fall = {"nr": 9009, "grund": "ungesichert", "detail": "1 fremde Datei"}
    assert starte(tmp_path, "aufraeumen", "aufraeumen", dict(ts.SKRIPT_AUS, melden=[fall]))[0] == 0
    assert len(wa.lage_lesen()["faelle"]) == 1
    mit_stand = dict(ts.SKRIPT_AUS, melden=[], staende={"aufraeumen": "2026-11-19"})
    assert starte(tmp_path, "aufraeumen", "aufraeumen", mit_stand)[0] == 0
    assert len(wa.lage_lesen()["faelle"]) == 1  # Teil-Liste schliesst nie
    assert starte(tmp_path, "aufraeumen", "aufraeumen", dict(ts.SKRIPT_AUS, melden=[]))[0] == 0
    assert len(wa.lage_lesen()["faelle"]) == 1  # auch ein vollstaendiger Lauf ohne den Fall schliesst nie
    wa.fall_erledigt("aufraeumen", fall)
    assert wa.lage_lesen()["faelle"] == []
    assert starte(tmp_path, "aufraeumen", "aufraeumen", dict(ts.SKRIPT_AUS, melden=[fall]))[0] == 0
    assert len(wa.lage_lesen()["faelle"]) == 1  # erneute Meldung oeffnet erneut


def test_urteilspfad_teilausfall_laesst_offenen_fall_offen(tmp_path):
    wa.lauf_schreiben("vorschlaege", "bericht", "alt", [{"kennung": "7:art:abc"}], True)
    ort = tu.ort.__wrapped__(tmp_path)
    f = tu.Fake(ort, [tu.vorschlag(101), tu.vorschlag(102)], urteile={101: "ausfall: keine Antwort"})
    rc, ausgabe = tu.lauf(ort, f)
    assert rc == 0, ausgabe
    assert any(x["schluessel"].startswith('["7:art:abc"') for x in wa.lage_lesen()["faelle"])
