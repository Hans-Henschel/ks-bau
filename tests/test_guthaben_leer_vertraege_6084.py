"""#6084 W-MW-12c: normale Limit-Belege, Probe und echte Konsumenten.

Faengt Merker und Wahl-Wege mit simulierten Konten, nicht den echten Anbieter.
Naechster Bestandstest: test_eine_wahl_5537::test_rueckkehr_eine_regel.
Hier zusaetzlich Melde-/Aktenfelder, bewusste Probe und Erfolgs-Aufrufketten.
Die alte Guthaben-Uhr und ihr Ueberschreibschutz sind absichtlich abgeloest.
"""
from types import SimpleNamespace
import json

import pytest

import test_guthaben_leer_6084 as beispiele
from test_guthaben_leer_6084 import (
    A, B, G, LEER, START, TAG, GO_LIMIT, merke,
    gc, es, ks, pr, mr,
)

welt = beispiele.welt


def finding(text=LEER):
    return dict(cli=A[0], model=A[1], adapter_exit=1, returncode=1,
                verdict=None, raw_output="", note="", stderr_tail="",
                abbruch_beleg="", abbruch_grund="kontingent_erschoepft",
                 strukturierter_fehler_art="provider", strukturierter_fehler_text=text)


def _stand_leer(grenze, welt, reset):
    """Leser-Systemgrenze ersetzt, echte Stand-Bewertung mit gesetzter Uhr."""
    bewerten = ks.bewerte
    grenze.setattr(ks, "lesen", lambda **kw: dict(
        lesbar=True, hinweis="", konten=[], kurze_fenster=[],
        anbieter=[dict(anbieter="Command Code", prozent=100, fenster="Monat",
                       stand=ks.merker_zeit(START).isoformat(),
                       reset=ks.merker_zeit(reset).isoformat())]))
    grenze.setattr(ks, "bewerte", lambda *a, **kw: bewerten(
        *a, **dict(kw, jetzt=ks.merker_zeit(welt["uhr"]["t"]))))


@pytest.mark.parametrize("r3_fall", ("anbieterzeit", "ohne-reset", "kuerzer"))
def test_limit_beleg_ohne_eigene_uhr(welt, monkeypatch, tmp_path, r3_fall):
    """E1: Anbieterzeit ungekappt, sonst None; Erfolg erhaelt Melde-/Aktenfelder."""
    import build
    import go_nachpruefung as gn

    # #6084 W-MW-12c Runde 3: spaetere Anbieterzeit ergaenzt alle Befunde.
    if r3_fall == "anbieterzeit":
        pfad = str(tmp_path / "spaetere-anbieterzeit.json")
        frueh, spaet = finding(), finding(LEER + " Resets in 5 days")
        gc._merke_kontingent_sperren([spaet], verworfen=[frueh], pfad=pfad,
                                    jetzt=START, melder=lambda t: None)
        assert pr.lies_sperren(pfad)["commandcode"]["bis"] == START + 5 * TAG
        assert pr.lies_sperren(pfad)["commandcode"]["fenster_ende"] == START + 5 * TAG
        for f in (frueh, spaet):
            # #6084 W-MW-12c: Befundformat hat Minutenpraezision, Merker oben exakt.
            assert f["fenster_ende"] == gc._iso_kurz(START + 5 * TAG)

    # Ohne neue Zeit bleibt nur eine noch laufende Anbieterzeit erhalten.
    # Grund, Beleg und seit werden auch ohne limit_info erneuert.
    if r3_fall == "ohne-reset":
        for mit_info in (False, True):
            pfad = str(tmp_path / ("erneuert-%s.json" % mit_info))
            for zeit, dauer, erwartet in (
                    (START, TAG, START + TAG),
                    (START + 60, None, START + TAG),
                    (START + TAG + 60, None, None)):
                welt["uhr"]["t"] = zeit
                info = {} if mit_info else None
                assert pr.merke_sperre(
                    "commandcode", grund="kontingent_erschoepft",
                    beleg=str(zeit), dauer_s=dauer, pfad=pfad,
                    jetzt=zeit, limit_info=info, melder=lambda t: None) == (True, erwartet)
                eintrag = pr.lies_sperren(pfad)["commandcode"]
                assert eintrag["seit"] == zeit
                assert eintrag["grund"] == "kontingent_erschoepft"
                assert eintrag["beleg"] == str(zeit)
                assert eintrag["bis"] == erwartet

    if r3_fall == "kuerzer":
        welt["uhr"]["t"] = START + 60
        pfad = str(tmp_path / "kuerzere-zeit.json")
        pr.merke_sperre("commandcode", dauer_s=TAG, pfad=pfad, jetzt=START)
        pr.merke_sperre("commandcode", grund="neuer Beleg", beleg="erneuert",
                       dauer_s=60, pfad=pfad, jetzt=START + 60)
        eintrag = pr.lies_sperren(pfad)["commandcode"]
        assert eintrag["bis"] == START + TAG
        assert eintrag["seit"] == START + 60
        assert eintrag["grund"] == "neuer Beleg" and eintrag["beleg"] == "erneuert"

    # #6084 W-MW-12c: keine Ersatzuhr/Kappung, kein Sondergrund.
    # Anders als Rueckkehr-eine-Regel treibt dies die echten Schreiber.
    for nummer, (text, dauer) in enumerate((
            (LEER, None), ("429: rate limit reached", None),
            (LEER + " Resets in 5 days", 5 * TAG),
            ("429: rate limit reached. Resets in 2 days", 2 * TAG))):
        welt["uhr"]["t"] = START
        pfad = str(tmp_path / ("beleg-%d.json" % nummer))
        f = finding(text)
        gc._merke_kontingent_sperren([f], pfad=pfad, jetzt=START,
                                    melder=lambda t: None)
        eintrag = pr.lies_sperren(pfad)["commandcode"]
        assert eintrag["grund"] == "kontingent_erschoepft"
        assert eintrag["seit"] == START
        assert eintrag["bis"] == (START + dauer if dauer is not None else None)
        assert f["ausfall_art"] == "Limit" and f["limit_konto"] == "commandcode"
        assert f["fenster_ende"] != "unbekannt" if dauer else f["fenster_ende"] == "unbekannt"
        # Auch Erfolg bei noch laufender Anbieterzeit beendet den Nachrang.
        geschrieben = []
        pr.akte_schreibe("commandcode", f["fenster_ende"], geschrieben.append,
                        pfad=pfad, jetzt=START)
        vorher = pr.lies_sperren(pfad)["commandcode"]
        felder = {k: v for k, v in vorher.items()
                  if k in ("gemeldet", "fenster_ende") or k.startswith("akte_")}
        welt["uhr"]["t"] = START + 60
        gc._merke_kontingent_sperren([beispiele.erfolg(A, None)],
                                    verworfen=[finding(text)], pfad=pfad,
                                    jetzt=START + 60, melder=lambda t: None)
        assert "commandcode" not in pr.lies_sperren(pfad)
        pr.merke("claude", [B], pfad=pfad, melder=lambda t: None)
        pr.akte_schreibe("commandcode", f["fenster_ende"], geschrieben.append,
                        pfad=pfad, jetzt=START + 120)
        assert len(geschrieben) == 1
        nachher = pr.lies_sperren(pfad, auch_abgelaufene=True)["commandcode"]
        assert nachher["gemeldet"] == felder["gemeldet"]
        # #6084 W-MW-12c Runde 4: Erfolg beendet auch das alte Anbieterfenster.
        assert "fenster_ende" not in nachher
        assert nachher["akte_gemeldet"] == felder["akte_gemeldet"]
        assert nachher["akte_unterdrueckt"] == 1
        assert nachher["akte_zaehler"][felder["akte_gemeldet"]] == 1
        assert nachher["akte_zeit"][felder["akte_gemeldet"]] == START + 120
        assert pr.lies_sperren(pfad) == {}
        neu = finding(LEER + " Resets in 7 days")
        gc._merke_kontingent_sperren([neu], pfad=pfad, jetzt=START + 180,
                                    melder=lambda t: None)
        assert pr.lies_sperren(pfad)["commandcode"]["fenster_ende"] == START + 180 + 7 * TAG
        assert neu["fenster_ende"] == gc._iso_kurz(START + 180 + 7 * TAG)

    # 24 h begrenzen ausschliesslich Meldedoppel. Eine int-Uhr darf keinen
    # zweiten Schluessel erzeugen, wenn der gespeicherte Start float wurde.
    pfad = str(tmp_path / "meldedoppel.json")
    meldungen = []
    for zeit in (START, START + 60, START + TAG - 1):
        welt["uhr"]["t"] = zeit
        pr.merke("claude", [B], pfad=pfad, melder=lambda t: None)
        meldungen += gc._merke_kontingent_sperren(
            [finding()], pfad=pfad, melder=lambda t: None)
        assert pr.lies_sperren(pfad)["commandcode"]["bis"] is None
    assert len(meldungen) == 1
    assert len(gc._merke_kontingent_sperren(
        [finding()], pfad=pfad, jetzt=START + TAG, melder=lambda t: None)) == 1

    welt["uhr"]["t"] = START
    # Getypte Bremse bleibt eigene Bremse, unabhaengig vom Kontingent-Etikett.
    pfad = str(tmp_path / "bremse.json")
    gc._merke_kontingent_sperren([finding(beispiele.BREMSE)], pfad=pfad,
                                jetzt=START, melder=lambda t: None)
    eintrag = pr.lies_sperren(pfad)["commandcode"]
    assert eintrag["grund"] == pr.GRUND_BREMSE
    assert eintrag["bis"] == START + pr.BREMSE_S
    # Beide echten Absage-Weiterreicher benutzen normale Limits.
    for name in ("bau", "go"):
        pfad = str(tmp_path / (name + ".json"))
        monkeypatch.setenv(pr.SPEICHER_ENV, pfad)
        f = finding(LEER + " Resets in 5 days")
        if name == "bau":
            build._merke_bau_kontingent(f)
        else:
            gn.kontingent_merken(f, SimpleNamespace(merke=lambda *a: True))
        eintrag = pr.lies_sperren(pfad)["commandcode"]
        assert eintrag["bis"] == START + 5 * TAG
        assert eintrag["grund"] == "kontingent_erschoepft"
    # Ohne Anbieterkanal kein Kontingentbeleg.
    pfad = str(tmp_path / "lokaler-fehler.json")
    gc._merke_kontingent_sperren(
        [dict(finding(), strukturierter_fehler_art="local")],
        pfad=pfad, jetzt=START, melder=lambda t: None)
    assert pr.lies_sperren(pfad) == {}
    # #6084 W-MW-12c: Altdatei ohne seit und mit altem Grund bleibt lesbar.
    pfad = str(tmp_path / "altbestand.json")
    (tmp_path / "altbestand.json").write_text(json.dumps(dict(
        schema=pr.SCHEMA, achse=pr.ACHSE_KONTO, zuletzt={},
        gesperrt={"commandcode": dict(bis=START + TAG, grund="guthaben_leer",
                                     beleg="alter Anbieter-Beleg")})), encoding="utf-8")
    assert pr.lies_sperren(pfad)["commandcode"]["bis"] == START + TAG
    welt["pfad"] = pfad
    welt["stand"]["zeilen"] = [
        beispiele.zeile("Command Code", 40, START, START + TAG)]
    for weg, (paare, stat) in beispiele.wahlen(welt, [A, B]).items():
        assert paare == [A, B], weg
        assert stat["kontingent_leer"] == [], weg


def test_probe_mit_hinweis_aus_messung(welt, monkeypatch):
    """E1: Probe startet bewusst; Hinweis nennt nur den gemessenen Reset."""
    # #6084 W-MW-12c Runde 3: Meldung folgt dem wirksamen Rang.
    merke(welt, A, LEER)
    with monkeypatch.context() as grenze:
        grenze.setitem(welt["uhr"], "t", START + 60)
        for messzeit, hinten in ((START + 30, False), (START - 30, True)):
            grenze.setitem(welt["stand"], "zeilen", [
                beispiele.zeile("Command Code", 40, messzeit, START + TAG)])
            for weg in ("kandidaten", "wahl_reihe"):
                meldungen = []
                kw = dict(kandidaten_fn=lambda: [dict(cli=A[0], model=A[1])],
                          kontingent=ks.lies(), rotation_pfad=welt["pfad"],
                          melder=meldungen.append)
                if weg == "kandidaten":
                    es.kandidaten("bauer", **kw)
                else:
                    es.wahl_reihe("bauer", **kw)
                assert any("commandcode" in t and "stehen HINTEN" in t
                           for t in meldungen) == hinten, (weg, messzeit, meldungen)
    merke(welt, A, LEER)
    monkeypatch.setattr(mr, "pruefe_modellname", lambda *a: (True, ""))
    monkeypatch.setattr(gc, "familien_drift_melder", lambda **kw: None)
    meldungen = []
    paar, quelle, _ = gc.waehle_pairing(
        "claude", pruefer_override={0: A},
        kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in (A, B)],
        reserve_fn=lambda: pytest.fail("Override braucht keine Reserve"),
        rotation_pfad=welt["pfad"], melder=meldungen.append)
    assert set(paar) == {A, B} and "override" in quelle
    # #6084 W-MW-12c: Merker sind kein Ausschluss und begruenden keine Probezeit.
    assert not any("Override" in t and "bis " in t for t in meldungen)
    stat = {}
    assert gc.kandidaten_pruefer(
        "claude", kandidaten_fn=lambda: [dict(cli=A[0], model=A[1])],
        rotation_pfad=welt["pfad"], statistik=stat, melder=lambda t: None)
    assert stat["kontingent_leer"] == []
    reserve_aufrufe = []
    paar, quelle, _ = gc.waehle_pairing(
        "claude", kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in (A, B)],
        reserve_fn=lambda: reserve_aufrufe.append(1) or [dict(cli=G[0], model=G[1])],
        rotation_pfad=welt["pfad"], melder=lambda t: None, statistik=stat)
    assert reserve_aufrufe == []
    assert set(paar) == {A, B}
    assert gc._nicht_pruefbar_ausschluss(stat, 2) is None
    for reset in (START + TAG // 2, START + 2 * TAG):
        with monkeypatch.context() as grenze:
            _stand_leer(grenze, welt, reset)
            meldungen, reserve_aufrufe, stat = [], [], {}
            paar, _, _ = gc.waehle_pairing(
                "claude", pruefer_override={0: A},
                kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in (A, B)],
                rotation_pfad=welt["pfad"], melder=meldungen.append)
            gemessen = ks.bis_kurz(ks.merker_zeit(reset))
            assert set(paar) == {A, B}
            assert any("Override" in t and ks._kurze_zeit(ks.merker_zeit(reset).isoformat()) in t
                       for t in meldungen)
            paar, _, _ = gc.waehle_pairing(
                "claude", kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in (A, B)],
                reserve_fn=lambda: reserve_aufrufe.append(1) or [],
                rotation_pfad=welt["pfad"], melder=lambda t: None, statistik=stat)
            assert paar == [B] and reserve_aufrufe == []
            assert ks.zeitpunkt(stat["kontingent_leer"][0][3]).timestamp() == reset
            assert gc._nicht_pruefbar_ausschluss(stat, 2) == gemessen


def test_konsumenten_ohne_sonderausschluss(welt, monkeypatch, tmp_path, capsys):
    """E1: kein Wahl-Weg schliesst wegen eines Merkers aus; Erfolg raeumt auf."""
    # #6084 W-MW-12c: die alten Ausschluss-Erwartungen entfallen.
    # #6468 wird separat geprueft, kein neuer Familien-/Freigabe-Vertrag hier.
    monkeypatch.setattr(gc, "PRUEFER_NUR_ERSATZ", frozenset())
    import build
    import graph_prototype_w_graph2 as gp
    import go_nachpruefung as gn
    import holdout_probe as hp
    import worker_start as ws
    import modellkarte as mk
    import praxis_lauf as pl
    import cockpit_quellen as cq
    from test_kontingent_wahl import _ersatz_entscheidung, _report, _finding

    # #6084 W-MW-12c Runde 3: echter Zieh-Weg einschliesslich reihum:
    # zuletzt gebremst benutzt bleibt vor unbenutzt leer gemerkt.
    import importlib
    from pathlib import Path
    with monkeypatch.context() as grenze:
        grenze.syspath_prepend(str(Path(build.__file__).parent / "bench" / "pruefreihe2"))
        pb = importlib.import_module("pruefgut_bau")
        # #6084 W-MW-12c Runde 5: rohe Adapter-Meta haben keine Modellidentitaet.
        # Echter Pruefgut-Schreiber muss eine belegte Agy-Absage dennoch erkennen.
        from test_kontingent_agy_3839 import _finding as agy_finding, _AGY
        pfad = str(tmp_path / "pruefgut-agy.json")
        grenze.setenv(pr.SPEICHER_ENV, pfad)
        meta = agy_finding()
        del meta["cli"], meta["model"]
        assert pb.sperre_konto_bei_kontingent(
            dict(cli=_AGY[0], model=_AGY[1]), meta)
        assert pr.lies_sperren(pfad)[gc.konto(_AGY[1], cli=_AGY[0])][
            "bis"] == START + 394540
        # #6084 W-MW-12c Runde 4: Text allein ist kein Anbieter-Beleg.
        for wort in ("rate limit", "429", "quota"):
            pfad = str(tmp_path / ("pruefgut-text-" + wort.replace(" ", "-") + ".json"))
            grenze.setenv(pr.SPEICHER_ENV, pfad)
            assert pb.sperre_konto_bei_kontingent(
                dict(cli=A[0], model=A[1]),
                dict(finding(), strukturierter_fehler_art="local",
                     strukturierter_fehler_text=wort, stderr_tail=wort,
                     abbruch_grund=wort)) is None
            assert pr.lies_sperren(pfad) == {}
        for text, grund in ((LEER, "kontingent_erschoept"),
                            (beispiele.BREMSE, pr.GRUND_BREMSE)):
            pfad = str(tmp_path / ("pruefgut-belegt-" + grund + ".json"))
            grenze.setenv(pr.SPEICHER_ENV, pfad)
            assert pb.sperre_konto_bei_kontingent(
                dict(cli=A[0], model=A[1]), finding(text))
            assert pr.lies_sperren(pfad)["commandcode"]["grund"] == grund
        pfad = str(tmp_path / "pruefgut-rang.json")
        grenze.setenv(pr.SPEICHER_ENV, pfad)
        gc._merke_kontingent_sperren(
            [finding(), dict(finding(beispiele.BREMSE), cli=B[0], model=B[1])],
            pfad=pfad, jetzt=START, melder=lambda t: None)
        pr.merke("claude", [B], pfad=pfad, melder=lambda t: None)
        original_kandidaten = es.kandidaten

        def rank_kandidaten(rolle, **kw):
            return original_kandidaten(
                rolle, kandidaten_fn=lambda: [dict(cli=c, model=m) for c, m in (A, B)],
                kontingent=False, **kw)

        grenze.setattr(es, "kandidaten", rank_kandidaten)
        grenze.setattr(pb, "h4b_frei", lambda m: True)
        kandidaten = pb._rotation_kandidaten()
        assert {k["konto"]: k.get("rang_sperre") for k in kandidaten} == {
            "commandcode": 2, "openai": 1}
        wahl = pb.modell_aus_rotation("claude")
        assert (wahl["cli"], wahl["model"]) == B

    # Messung leer: nur Messreset, niemals eine spaetere Merkerzeit.
    merke(welt, A, LEER)
    for reset in (START + TAG // 2, START + 2 * TAG):
        with monkeypatch.context() as grenze:
            _stand_leer(grenze, welt, reset)
            grenze.setattr(mk, "kategorie_quelle", gc._pruefkarte)
            for weg, (paare, stat) in beispiele.wahlen(welt, [A]).items():
                assert paare == [], weg
                assert ks.zeitpunkt(stat["kontingent_leer"][0][3]).timestamp() == reset, weg
            for rolle in ("bauer", "pruefer"):
                wahl = es.waehle(
                    rolle, rotation_pfad=welt["pfad"],
                    kontingent=ks.lies(),
                    kandidaten_fn=lambda: [dict(cli=A[0], model=A[1])],
                    freigabe_fn=lambda *a: (True, ""), melder=lambda t: None)
                assert wahl.cli is None and wahl.kontingent_bis.timestamp() == reset

    pool = [A]
    karte = gc._pruefkarte()
    original = es.kandidaten

    def kandidaten(rolle, *a, **kw):
        kw.setdefault("kandidaten_fn",
                      lambda: [dict(cli=c, model=m) for c, m in pool])
        kw.setdefault("freigabe_fn", lambda *a: (True, ""))
        return original(rolle, *a, **kw)

    monkeypatch.setattr(es, "kandidaten", kandidaten)
    monkeypatch.setattr(build, "_bau_karte", lambda melder=None: karte)
    monkeypatch.setattr(mk, "kategorie_quelle", lambda: karte)
    monkeypatch.setattr(gc, "zugangsliste",
                        lambda fn=None: fn() if fn else [
                            dict(cli=c, model=m) for c, m in pool])
    monkeypatch.setattr(gc, "_zen_reserve_default", lambda: [])
    monkeypatch.setattr(es, "_zen_reserve_default", lambda: [])
    def worker_wahl(self, *, benutzt=()):
        # Die bisherige Routing-Attrappe erklaert genau pool fuer freigegeben.
        worker_karte = {p: dict(karte[p], freigabe={"routing"}) for p in pool}
        with monkeypatch.context() as grenze:
            grenze.setattr(mk, "kategorie_quelle", lambda: worker_karte)
            return es.waehle("worker", benutzt=benutzt, kontingent=ks.lies(),
                             rotation_pfad=welt["pfad"])

    monkeypatch.setattr(ws.Aussen, "waehle", worker_wahl)
    merke(welt, A, LEER)
    # #6084 W-MW-12c Runde 4: automatische Pins geben leere Konten frei;
    # ausdrueckliche Aufrufer-Pins bleiben, inklusive ihrer Denkstufe.
    # Git-Unterlagen und Fremd-CLI sind Grenzen, Node und Kontozuordnung echt.
    merke(welt, G, GO_LIMIT)
    with monkeypatch.context() as grenze:
        aufrufe = []

        def gegencheck_start(cmd, **kwargs):
            aufrufe.append(cmd)
            if cmd[0] == "git":  # #6303: die Pruef-Unterlagen lesen Bytes
                return SimpleNamespace(returncode=0, stdout=b"", stderr=b"")
            return SimpleNamespace(returncode=0, stdout="{}", stderr="")

        grenze.setattr(gp, "_auftrag_mit_diff", lambda *a: "")
        grenze.setattr(gp.subprocess, "run", gegencheck_start)
        state = dict(welle_id="TEST-guthaben-6084", set_id="ticket-6084",
                     workspace_root=str(tmp_path), prompt_file="", native="claude",
                     build_model=B[1], pruefer_paar_bauer=B[1],
                     pruefer_paar_fest=[(0, *A), (1, *G)])
        stand_lesen = ks.lies
        gelesen = []
        grenze.setattr(ks, "lies", lambda: gelesen.append(1) or stand_lesen())
        for messung in ("fehlt", "alt", "neu", "leer", "leer-ohne-merker"):
            if messung == "leer-ohne-merker":
                pr.merke_erfolg("commandcode", pfad=welt["pfad"])
            grenze.setitem(welt["uhr"], "t", START + 60)
            grenze.setitem(welt["stand"], "zeilen", [] if messung == "fehlt" else [
                beispiele.zeile("Command Code", 100 if messung.startswith("leer") else 40,
                                START + 30 if messung == "neu" else START - 30,
                                START + TAG)])
            for quelle in ("paar", "eskalation", "wechsel", "aufrufer", "nur-aufrufer", "ohne"):
                gelesen.clear()
                capsys.readouterr()
                gp.pruefen_node(dict(
                    state,
                    pruefer_paar_fest=[] if quelle == "ohne" else state["pruefer_paar_fest"],
                    pruefer_override=[] if quelle in ("paar", "ohne") else [(0, *A), (1, *G)],
                    effort_override=[(0, "high"), (1, "low")],
                    # #6084 W-MW-12c Runde 5: belegter Wechsel bleibt bei
                    # blossem Nachrang fest, nicht bei gemessenem Leerstand.
                    wechsel_vermerk=([
                        dict(slot=i, ersatz=dict(cli=c, model=m), herkunft="eskalation")
                        for i, c, m in ((0, *A), (1, *G))]
                        if quelle == "wechsel" else []),
                    aufrufer_vorgaben={
                        "pruefer_override": ([(0, *A), (1, *G)] if quelle == "nur-aufrufer"
                                             else [(0, *A)] if quelle == "aufrufer" else []),
                        "effort_override": []}))
                pins = [aufrufe[-1][i + 1] for i, arg in enumerate(aufrufe[-1])
                        if arg == "--pruefer-override"]
                a_bleibt = (quelle in ("aufrufer", "nur-aufrufer")
                            or messung == "neu"
                            or quelle == "wechsel" and not messung.startswith("leer"))
                g_bleibt = quelle in ("nur-aufrufer", "wechsel")
                erwartet = ([] if quelle == "ohne" else
                            (["0=%s:%s" % A] if a_bleibt else []) +
                            (["1=%s:%s" % G] if g_bleibt else []))
                assert pins == erwartet, (messung, quelle, pins)
                efforts = [aufrufe[-1][i + 1] for i, arg in enumerate(aufrufe[-1])
                           if arg == "--effort-slot"]
                assert efforts == (["0=high", "1=low"] if quelle == "ohne" else
                                   (["0=high"] if a_bleibt else []) +
                                   (["1=low"] if g_bleibt else []))
                assert len(gelesen) == (0 if quelle in ("nur-aufrufer", "ohne") else 1)
                meldung = capsys.readouterr().err
                if quelle != "ohne" and not a_bleibt:
                    assert "commandcode" in meldung and "0" in meldung
                if quelle not in ("nur-aufrufer", "wechsel", "ohne"):
                    assert "opencode-go" in meldung and "1" in meldung
        # Bremse ist kein Leer-Merker: automatische Pins bleiben.
        grenze.setitem(welt["stand"], "zeilen", [])
        pr.merke_erfolg("commandcode", pfad=welt["pfad"])
        merke(welt, A, beispiele.BREMSE)
        gp.pruefen_node(dict(state, pruefer_paar_fest=[(0, *A)]))
        assert "--pruefer-override" in aufrufe[-1]
    welt["uhr"]["t"] = START
    merke(welt, A, LEER)
    welt["stand"]["lesbar"] = False
    for rolle in ("bauer", "pruefer"):
        meldungen, statistik = [], {}
        liste = es.kandidaten(
            rolle, kontingent=False, statistik=statistik,
            rotation_pfad=welt["pfad"], melder=meldungen.append)
        assert [(k["cli"], k["model"]) for k in liste] == [A]
        assert statistik["kontingent_leer"] == []
        assert any("commandcode" in t and "stehen HINTEN" in t
                       for t in meldungen)
    for gegenrechnung in (False, True):
        meldungen, statistik = [], {}
        liste = gc.kandidaten_pruefer(
            "claude", kontingent=False, kontingent_gegenrechnung=gegenrechnung,
            rotation_pfad=welt["pfad"], statistik=statistik, melder=meldungen.append)
        assert [(k["cli"], k["model"]) for k in liste] == [A]
        assert statistik["kontingent_leer"] == []
        assert any("commandcode" in t and "stehen HINTEN" in t for t in meldungen)
    # Nachrang ist echt, nicht nur Erhalt einer Ein-Konto-Liste.
    pool.append(B)
    for rolle in ("bauer", "pruefer"):
        liste = es.kandidaten(rolle, kontingent=False, rotation_pfad=welt["pfad"],
                              melder=lambda t: None)
        assert [(k["cli"], k["model"]) for k in liste] == [B, A]
    liste = gc.kandidaten_pruefer(
        "claude", kontingent=False, rotation_pfad=welt["pfad"],
        melder=lambda t: None)
    assert [(k["cli"], k["model"]) for k in liste] == [B, A]
    pool[:] = [A]
    info = {}
    assert build._waehle_bau_modell(wahl_info=info, melder=lambda t: None) == A
    assert not info.get("kontingent_bis")
    profil = {"stationen": {"bauer": {"erstwahl": True}}}
    assert gp.erstwahl("bauer", profil) == A
    assert hp._erster_kandidat("pruefer", ())["model"] == A[1]
    assert gn.modell_waehlen(B[1])["model"] == A[1]
    assert ws.modell_waehlen(ws.Aussen(tmp_path)) == A
    wahl = es.waehle("pruefer", rotation_pfad=welt["pfad"],
                     kandidaten_fn=lambda: [dict(cli=A[0], model=A[1])],
                     freigabe_fn=lambda *a: (True, ""), melder=lambda t: None)
    assert (wahl.cli, wahl.model) == A and wahl.kontingent_bis is None
    ent = _ersatz_entscheidung(_report(
        1, [_finding(adapter_exit=1, verdict=None, cli=B[0], model=B[1])]))
    assert not ent.abbruch and ent.pruefer_override == [(0, *A)]
    monkeypatch.setattr(es, "_zen_reserve_default",
                        lambda: [dict(cli=G[0], model=G[1])])
    ent = _ersatz_entscheidung(_report(
        1, [_finding(adapter_exit=1, verdict=None, cli=B[0], model=B[1])]))
    assert not ent.abbruch and ent.pruefer_override == [(0, *A)]
    monkeypatch.setattr(es, "_zen_reserve_default", lambda: [])
    monkeypatch.setattr(mr, "alle_kandidaten",
                        lambda **kw: [dict(cli=c, model=m) for c, m in pool])
    bauer, pruefer = cq.modell_kandidaten()
    assert [(k["cli"], k["model"]) for k in bauer] == [A]
    assert [(k["cli"], k["model"]) for k in pruefer] == [A]
    # Graph: beide Konten mit normalem Limit bleiben waehlbar.
    pool.append(G)
    merke(welt, G, GO_LIMIT)
    assert gp.erstwahl("bauer", profil) in (A, G)
    pool[:] = [A]
    # Claude ohne Messwert: belegte Absage bleibt nicht pruefbar, NO-GO bleibt rot.
    f = finding()
    gc._merke_kontingent_sperren([f], melder=lambda t: None)
    assert pl._freigabe_zeit(f) == ""
    text = pl._nicht_pruefbar_text("nicht pruefbar: Kontingent",
                                  {"commandcode": ""}, [])
    assert "unbekannt" in text and "24 Stunden" not in text
    # #6084 W-MW-12c Runde 5: ungenutzte Befunde entfallen am Text-Helfer.
    text = pl._nicht_pruefbar_text("nicht pruefbar: Kontingent",
                                  {"opencode-go": ""}, [])
    assert "unbekannt" in text and "24 Stunden" not in text
    claude = dict(finding(), cli="claude", model="claude-test", blockers=[])
    assert gc._nicht_pruefbar_nach_lauf([claude]) == "unbekannt"
    assert gc._nicht_pruefbar_nach_lauf(
        [claude, dict(beispiele.erfolg(B), verdict="NO-GO")]) is None
    zeile = "- gegencheck · exit 1 · 0.001 s · " + pl._nicht_pruefbar_text(
        "nicht pruefbar: Kontingent", {"claude": ""}, [])
    assert pl.MELDUNG_NICHT_PRUEFBAR.fullmatch(zeile)
    praxis_bericht = dict(findings=[claude], verworfene_befunde=[],
                         exit_verdict=gc.EXIT_VERDICT_LABEL[gc.EX_RUN_ERROR])
    urteil, text = pl._gegencheck_urteil(json.dumps(praxis_bericht))
    assert urteil is False and text.startswith("nicht pruefbar: Kontingent")
    assert "unbekannt" in text
    praxis_bericht["findings"].append(dict(beispiele.erfolg(B), verdict="NO-GO", blockers=[]))
    assert pl._gegencheck_urteil(json.dumps(praxis_bericht)) is None
    assert hp._erster_kandidat("pruefer", ())["model"] == A[1]

    # Echte Erfolgs-Aufrufwege statt nur den gemeinsamen Helfer anzurufen.
    for text in (LEER, LEER + " Resets in 5 days"):
        for name, lauf in (("bau", _bau_erfolg), ("go", _go_erfolg),
                           ("pruefgut", _pruefgut_erfolg)):
            with monkeypatch.context() as grenze:
                pfad = str(tmp_path / (name + str(len(text)) + ".json"))
                grenze.setenv(pr.SPEICHER_ENV, pfad)
                gc._merke_kontingent_sperren([finding(text)], pfad=pfad,
                                            jetzt=START, melder=lambda t: None)
                assert "commandcode" in pr.lies_sperren(pfad)
                lauf(grenze, tmp_path / (name + str(len(text))), pfad)
                assert "commandcode" not in pr.lies_sperren(pfad), name
                assert pr.lies_sperren(pfad, auch_abgelaufene=True)[
                    "commandcode"]["gemeldet"]


def _bau_erfolg(monkeypatch, ordner, pfad):
    from test_build import _run_modellwahl_build, _valid_result
    import build

    # Anbieter hat geantwortet; fachlich ungueltiger Umschlag bleibt Baufehler.
    res = dict(_valid_result(), raw_output="kein Bau-Umschlag", returncode=0)
    code, gewaehlt = _run_modellwahl_build(
        [dict(cli=A[0], model=A[1], rang_gesperrt=0)], pfad, adapter_ergebnis=res)
    assert gewaehlt == A
    assert code == build.EX_ENVELOPE


def _go_erfolg(monkeypatch, ordner, pfad):
    import go_nachpruefung as gn
    from test_go_nachpruefung import fall, sauber

    ordner.mkdir()
    stand = ordner / "stand"
    stand.mkdir()
    monkeypatch.setattr(gn, "modell_waehlen", lambda *a, **kw: dict(
        cli=A[0], model=A[1], denkstufe="high", wahl_grund="Test"))
    monkeypatch.setattr(gn.gc, "_blind_basis_anlegen", lambda *a: ordner)
    monkeypatch.setattr(gn.gc, "_stand_exportieren", lambda *a, **kw: stand)
    monkeypatch.setattr(gn.gc, "_papier_rolle_anlegen", lambda *a, **kw: None)
    monkeypatch.setattr(gn.gc, "run_adapter", lambda *a, **kw: dict(
        sauber(), cli=A[0], model=A[1]))
    monkeypatch.setattr(gn.lb, "go_vermerk", lambda *a, **kw: "geschrieben")
    register = SimpleNamespace(
        abbruch_laeuft=lambda: False, popen_fn_fuer=lambda s: None,
        pid_melder_fuer=lambda s: None, austragen=lambda s: None)
    assert gn.fall_pruefen(fall.__wrapped__(), register, repos=lambda c: None)


def _pruefgut_erfolg(monkeypatch, ordner, pfad):
    import importlib
    import json
    from pathlib import Path
    import build
    import verteiler

    monkeypatch.syspath_prepend(str(Path(build.__file__).parent / "bench" / "pruefreihe2"))
    pb = importlib.import_module("pruefgut_bau")
    monkeypatch.setattr(pb, "h4b_frei", lambda m: True)
    monkeypatch.setattr(pb, "denkstufe", lambda m: "high")
    monkeypatch.setattr(verteiler, "lauf_vertreter", lambda *a, **kw: SimpleNamespace(
        returncode=0, stderr="", stdout=json.dumps(dict(
            raw_output='{"antwort": "fertig"}', meta=dict(returncode=0, run_status="ok")))))
    ordner.mkdir()
    ergebnis = pb.adapter_lauf(
        dict(cli=A[0], model=A[1]), "Test", arbeit=ordner, workspace=ordner,
        log_datei=ordner / "lauf.log", name="erfolg", pflicht_schluessel="antwort",
        rolle_in_workspace=True)
    assert ergebnis["status"] == "ok"
