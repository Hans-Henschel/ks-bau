"""4b: Startwege bis zur Modell-/Spur-Grenze, kein Netz und kein Modell.

V5: maximal vier unabhaengige Dateien parallel laut Auftrag statt xdist.
Verify RED: Einzelaufzaehlung statt gruppierter Gruende sprengt den Spurtext.
"""
from datetime import datetime, timezone
import json
from types import SimpleNamespace

import pytest
import build
import cli_adapter as ca
import eskalation as es
import gegencheck as gc
import go_nachpruefung as gn
import holdout_probe as hp
import kontingent_stand as ks
import model_registry as mr
import modellkarte as mk
import pruefer_rotation as pr
import worker_start as ws


@pytest.fixture
def welt(monkeypatch, tmp_path):
    paare = [("pi", "test-a"), ("opencode", "test-b"), ("claude", "test-c")]
    karte = {p: dict(freigabe={"bau", "routing", "pruefung", "recon"},
                     basismodell=p[1], rang=3-i, einsatz=None, abgestellt=False)
             for i, p in enumerate(paare)}
    familien = {p[1]: str(i) for i, p in enumerate(paare)}
    familien["original"] = "original-familie"
    monkeypatch.setattr(mk, "kategorie_quelle", lambda: karte)
    monkeypatch.setattr(es, "_bau_freigabe_quelle", lambda: {p: u["freigabe"] for p, u in karte.items()})
    monkeypatch.setattr(gc, "_pruefkarte", lambda *a: karte)
    monkeypatch.setattr(gc, "familie", familien.get)
    monkeypatch.setattr(mr, "hersteller", lambda m: (familien.get(m), "Test"))
    monkeypatch.setattr(mr, "alle_kandidaten", lambda: [dict(cli=c, model=m) for c, m in paare])
    monkeypatch.setattr(gc, "konto", lambda m, cli=None: "konto-" + cli)
    monkeypatch.setattr(gc, "treue_faehig", lambda *a: (True, "Test"))
    monkeypatch.setattr(gc, "_gesperrt_grund", lambda c: None)
    import pruef_freigabe
    monkeypatch.setattr(pruef_freigabe, "freigabe_gueltig", lambda *a, **k: (True, "Test"))
    monkeypatch.setattr(pr, "_kategorie_quelle", lambda: karte)
    monkeypatch.setenv(pr.SPEICHER_ENV, str(tmp_path / "rotation.json"))
    monkeypatch.setattr(ks, "lies", lambda **kw: False)
    return SimpleNamespace(paare=paare, karte=karte, familien=familien, root=tmp_path)


def test_drei_wege_rufen_die_eine_wahl(monkeypatch, welt):
    aufrufe = []
    echt = es.waehle
    def erfasst(rolle, **kw):
        aufrufe.append((rolle, kw))
        wahl = echt(rolle, **kw)
        # Verbraucher muessen das Ergebnis nehmen, nicht noch einmal ihre
        # Registry/Karte schneiden. Der Grenz-Stand-in benennt es um.
        model = "aus-der-wahl"
        grund = mk.wahl_grund(rolle, wahl.cli, model, wahl.konto, wahl.denkstufe,
            freigabe="Test", platz=1, gesamt=1, ausgeschlossen=wahl.ausgeschlossen)
        return wahl._replace(model=model, startname=model, grund=grund)
    monkeypatch.setattr(es, "waehle", erfasst)
    info = {}
    assert build._waehle_bau_modell(wahl_info=info) == ("pi", "aus-der-wahl")
    aussen = ws.Aussen(welt.root)
    assert ws.modell_waehlen(aussen) == ("pi", "aus-der-wahl")
    k = gn.modell_waehlen("original")
    assert (k["cli"], k["model"]) == ("pi", "aus-der-wahl")
    assert [r for r, _ in aufrufe] == ["bauer", "worker", "go_nachpruefung"]
    assert all(kw["kontingent"] is False for _, kw in aufrufe)
    for rolle, grund in [("bauer", info["wahl_grund"]), ("worker", aussen.wahl_grund),
                          ("go_nachpruefung", k["wahl_grund"])]:
        assert grund.startswith("Wahl " + rolle + ": ")
        assert " · Konto " in grund and " · Denkstufe " in grund and " · weil " in grund
    assert k["denkstufe"] == es.regel_denkstufe(k["cli"], k["model"])
    gn.modell_waehlen("original", pruef_art="go_sichtung")
    assert aufrufe[-1][0] == "go_sichtung"


def test_leeres_konto_nicht_erneut_im_selben_aufruf(welt):
    assert build._waehle_bau_modell(leere_konten={"konto-pi"}) == welt.paare[1]
    assert build._waehle_bau_modell(leere_konten={"konto-pi", "konto-opencode"}) == welt.paare[2]
    assert build._waehle_bau_modell(leere_konten={"konto-pi", "konto-opencode", "konto-claude"}) is None
    aussen = ws.Aussen(welt.root)
    assert ws.modell_waehlen(aussen, ausgeschlossen=[welt.paare[0]]) == welt.paare[1]


def test_nachpruefer_nie_aus_familie_des_originals(monkeypatch, welt):
    echt, eingaben = es.waehle, []
    def erfasst(rolle, **kw):
        eingaben.append(kw["ausschluss_familien"])
        return echt(rolle, **kw)
    monkeypatch.setattr(es, "waehle", erfasst)
    welt.familien["original"] = welt.familien["test-a"]
    assert gn.modell_waehlen("original")["model"] == "test-b"
    welt.familien["test-b"] = welt.familien["original"]
    with pytest.raises(ValueError, match="kein opencode-Nachpruefer"):
        gn.modell_waehlen("original")
    assert eingaben == [(welt.familien["original"],)] * 2


def test_kein_modell_frei_behaelt_rueckkehr_und_exit(monkeypatch, welt):
    bis = datetime(2099, 1, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(ks, "lies", lambda **kw: {"lesbar": True})
    monkeypatch.setattr(ks, "bewerte", lambda *a: dict(status="leer", bis=bis.isoformat(),
                        konto="test", quelle="Test", stand=bis.isoformat(), hinten=False))
    info, meldungen = {}, []
    assert build._waehle_bau_modell(wahl_info=info, melder=meldungen.append) is None
    assert info["kontingent_bis"] == ks.bis_kurz(bis)
    assert any("kein_modell_frei" in m for m in meldungen)
    task = welt.root / "auftrag.txt"
    task.write_text("Baue nichts, wenn kein Modell frei ist.", encoding="utf-8")
    monkeypatch.setenv("KS_FAKE_CLI", "1")
    args = SimpleNamespace(cli=None, model=None, modellwahl="bauer", task_file=str(task),
        out_dir=str(welt.root), effort=None, timeout=None, bau_ausschluss=None,
        wahl_bericht=None, welle_id=None, set_id=None)
    assert build.cmd_build(args) == 1


def test_holdout_ausfuehrer_braucht_bau_und_recon(welt):
    welt.karte[welt.paare[0]]["freigabe"] = {"bau"}
    welt.karte[welt.paare[1]]["freigabe"] = {"recon"}
    k = hp._erster_kandidat("bauer", ())
    assert (k["cli"], k["model"]) == welt.paare[2]
    welt.karte[welt.paare[2]]["freigabe"] = set()
    with pytest.raises(RuntimeError, match="kein bauer-Kandidat"):
        hp._erster_kandidat("bauer", ())


@pytest.mark.parametrize("art", ["modell", "konto"])
def test_bau_ausschluss_basismodell_oder_abrufname(welt, art):
    welt.karte[welt.paare[1]]["basismodell"] = welt.karte[welt.paare[0]]["basismodell"]
    wahl = es.waehle("bauer", kontingent=False,
        **{"ausgeschlossene_basismodelle" if art == "modell" else "ausgeschlossene_modelle":
           (welt.paare[0],)})
    erwartet = welt.paare[2] if art == "modell" else welt.paare[1]
    assert (wahl.cli, wahl.startname) == erwartet
    assert build._waehle_bau_modell(ausschluss=(art, *welt.paare[0])) == erwartet


def test_wahl_grund_erreicht_die_spur(monkeypatch, welt):
    # Echte Subprozess-Huellen; nur Kindstart/Warten ersetzt.
    import adapter_puls
    argv_liste = []
    def warte(argv, *a, **kw):
        argv_liste.append(argv)
        return 0, json.dumps(dict(cli="pi", model="test-a",
            raw_output="Antwort", meta=dict(returncode=0, run_status="ok"))), ""
    monkeypatch.setattr(adapter_puls, "warte_beobachtet", warte)
    prompt = welt.root / "prompt.txt"
    prompt.write_text("Test", encoding="utf-8")
    # Echter Bau-Einstieg: auch das Weiterreichen aus cmd_build ist geprueft.
    monkeypatch.setenv("KS_FAKE_CLI", "1")
    args = SimpleNamespace(cli=None, model=None, modellwahl="bauer", task_file=str(prompt),
        out_dir=str(welt.root), effort=None, timeout=None, bau_ausschluss=None,
        wahl_bericht=None, welle_id=None, set_id=None)
    # Die Attrappe liefert absichtlich keine Bau-Huelle; Start und Spur muessen
    # auch bei einem spaeteren Formatfehler vollstaendig sein.
    assert build.cmd_build(args) == build.EX_ENVELOPE
    k = gn.modell_waehlen("original")
    gc.run_adapter(k["cli"], k["model"], prompt, None, effort=k["denkstufe"],
                   pruef_art="go_nachpruefung", wahl_grund=k["wahl_grund"])
    aussen = ws.Aussen(welt.root)
    cli, model = ws.modell_waehlen(aussen)
    def adapter(argv):
        argv_liste.append(["python", "cli_adapter.py", *argv])
        return 0, json.dumps(dict(raw_output="Antwort", meta=dict(run_status="ok"))), ""
    monkeypatch.setattr(aussen, "adapter", adapter)
    assert ws.modell_text(aussen, cli, model, "Test") == "Antwort"
    assert len(argv_liste) == 3
    for argv in argv_liste:
        grund = argv[argv.index("--wahl-grund") + 1]
        rolle = argv[argv.index("--lauf-rolle") + 1]
        args = SimpleNamespace(cli=argv[argv.index("--cli") + 1],
            model=argv[argv.index("--model") + 1], lauf_rolle=rolle, wahl_grund=grund)
        assert (args.cli + "/" + args.model) in grund
        felder = ca._trace_felder(args, mit_kontingent=False)
        assert felder["wahl_grund"] == grund
        assert grund.startswith("Wahl " + rolle + ": ")
        assert "wahl_grund" in ca.TRACE_METADATA_FELDER
    assert "--effort" in argv_liste[1]
    assert "wahl_grund" not in ca._trace_felder(SimpleNamespace(cli="pi", model="test-a"),
                                               mit_kontingent=False)


@pytest.mark.parametrize("modul,klasse", [
    ("test_worker_textbericht", "Fake"),
    ("test_worker_urteile", "Fake"),
    ("test_worker_newsfeed_stufen", "Attrappe"),
])
def test_worker_attrappen_ohne_echte_karte(monkeypatch, tmp_path, modul, klasse):
    """Alte Attrappen liessen die neue Schnittstelle auf echte Daten zugreifen."""
    import importlib
    typ = getattr(importlib.import_module(modul), klasse)
    aussen = typ(tmp_path, []) if modul == "test_worker_urteile" else typ(tmp_path)
    def verboten(*a, **kw):
        pytest.fail("Attrappe greift auf echte Karte/Registry zu")
    monkeypatch.setattr(mk, "kategorie_quelle", verboten)
    monkeypatch.setattr(mr, "alle_kandidaten", verboten)
    assert ws.modell_waehlen(aussen)


@pytest.mark.parametrize("weg", ["wahl", "worker", "nachpruefer", "bau"])
def test_kartenfehler_bleibt_kartenfehler(monkeypatch, welt, weg):
    """Defekte Karte darf weder Freigabe- noch Kontingentfehler werden."""
    def kaputt():
        raise mk.ModellkarteError("defekte Testkarte")
    monkeypatch.setattr(mk, "kategorie_quelle", kaputt)
    if weg == "wahl":
        with pytest.raises(mk.ModellkarteError, match="Modellkarte unlesbar"):
            es.waehle("bauer")
        return
    if weg == "worker":
        aussen = ws.Aussen(welt.root)
        aussen.wahl_grund = "Grund der vorherigen Wahl"
        with pytest.raises(ws.WorkerFehler, match="^Modellkarte unlesbar"):
            ws.modell_waehlen(aussen)
        assert aussen.wahl_grund is None
        return
    if weg == "nachpruefer":
        # Der Kartenfehler bleibt laut, aber in der von Fall und Gruppe
        # bereits behandelten Fehlerart (sonst Abbruch aller Faelle).
        with pytest.raises(ValueError, match="Modellkarte unlesbar"):
            gn.modell_waehlen("original")
        return
    task = welt.root / "auftrag.txt"
    task.write_text("Kein Modell starten.", encoding="utf-8")
    bericht = welt.root / "wahl.json"
    monkeypatch.setenv("KS_FAKE_CLI", "1")
    args = SimpleNamespace(cli=None, model=None, modellwahl="bauer", task_file=str(task),
        out_dir=str(welt.root), effort=None, timeout=None, bau_ausschluss=None,
        wahl_bericht=str(bericht), welle_id=None, set_id=None)
    assert build.cmd_build(args) == 1
    assert not bericht.exists()


def test_rueckkehr_leeres_konto_mit_benutztem_paar(monkeypatch, welt):
    """Bauschleife meldet das Konto UND sein Paar nach einem leeren Zug."""
    bis = datetime(2099, 1, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(mr, "alle_kandidaten", lambda: [dict(cli="pi", model="test-a")])
    monkeypatch.setattr(pr, "_lies_roh", lambda *a: {})
    monkeypatch.setattr(pr, "sperren_auswerten", lambda *a, **kw: {
        "konto-pi": dict(bis=bis.timestamp())})
    monkeypatch.setattr(ks, "bewerte", lambda *a: dict(status="leer", bis=bis.isoformat(),
        konto="konto-pi", quelle="Test", stand=bis.isoformat(), hinten=False))
    wahl = es.waehle("bauer", kontingent={"lesbar": True},
        gesperrte_konten={"konto-pi"}, konten_hart=True, benutzt=[welt.paare[0]])
    assert wahl.model is None
    assert wahl.kontingent_bis == bis
    info = {}
    monkeypatch.setattr(ks, "lies", lambda **kw: {"lesbar": True})
    assert build._waehle_bau_modell(leere_konten={"konto-pi"},
        benutzt={welt.paare[0]}, wahl_info=info) is None
    assert info["kontingent_bis"] == ks.bis_kurz(bis)


def test_wahl_grund_ohne_pfade_und_rohtexte(monkeypatch, welt):
    """Ein verworfener Pruef-Beleg darf den Grund des Gewinners nicht leaken."""
    import pruef_freigabe
    roh = "[Errno 2] No such file: C:/privat/test-a/mess.json"
    def beleg(basis, art):
        return (False, roh) if basis == "test-a" else (True, "Test")
    monkeypatch.setattr(pruef_freigabe, "freigabe_gueltig", beleg)
    meldungen = []
    wahl = es.waehle("go_nachpruefung", melder=meldungen.append, freigabe_fn=beleg)
    assert wahl.model == "test-b"
    assert ("pi", "test-a", roh) in wahl.ausgeschlossen
    assert any(roh in m for m in meldungen)
    assert all(text not in wahl.grund for text in (roh, "C:/", "test-a", "Errno"))
    assert f"{len(wahl.ausgeschlossen)} übersprungen" in wahl.grund


def test_klassifikator_traegt_den_grund(monkeypatch, welt):
    """Echter Urteils-Worker bis zum Classifier-Kindstart, auch ohne Angabe."""
    import classifier
    import test_worker_urteile as ur
    aussen = ur.Fake(welt.root, [ur.vorschlag(101)])
    monkeypatch.setattr(aussen, "waehle", lambda **kw: es.waehle("worker", kontingent=False))
    monkeypatch.setattr(aussen, "frage", ws.Aussen.frage.__get__(aussen))
    argv_liste = []
    def lauf(argv, **kw):
        argv_liste.append(argv)
        return SimpleNamespace(returncode=0, stderr="", stdout=json.dumps(dict(
            raw_output=json.dumps(dict(wert="ja", sicherheit=0.9)), meta=dict(run_status="ok"))))
    monkeypatch.setattr(classifier.subprocess, "run", lauf)
    ws.urteile_lauf(aussen, {}, {"vorschlaege": aussen.vorschlaege}, "vorschlaege",
        ur.wv.kriterien, ur.wv.NEIN_KENNUNGEN, set(), ausgabe=lambda t: None)
    argv = argv_liste[0]
    assert argv[argv.index("--wahl-grund") + 1] == aussen.wahl_grund
    frage = ws.frage_bauen(aussen.vorschlaege[0], ur.wv.kriterien)
    assert classifier.frage_stellen(frage, "pi/test-a").fehler is None
    assert "--wahl-grund" not in argv_liste[-1]


def test_meldung_behauptet_nicht_alle_konten_leer(monkeypatch, welt, capsys):
    """Verify RED: freies, nur versuchtes Konto ist nicht kontingentleer."""
    import graph_prototype_w_graph2 as gp
    bis = datetime(2099, 1, 1, tzinfo=timezone.utc)
    welt.karte[welt.paare[2]]["freigabe"] = set()
    monkeypatch.setattr(ks, "lies", lambda **kw: {"lesbar": True})
    def bewerte(stand, cli, model, konto):
        return dict(status="frei" if model == "test-a" else "leer",
                    bis=bis.isoformat(), konto=konto, quelle="Test",
                    stand=bis.isoformat(), hinten=False)
    monkeypatch.setattr(ks, "bewerte", bewerte)
    info = {}
    assert build._waehle_bau_modell(benutzt={welt.paare[0]}, wahl_info=info) is None
    assert info["kontingent_bis"] == ks.bis_kurz(bis)
    state = dict(welle_id="TEST-5537", build_returncode=1,
                 bau_wahl_lage="kein_modell_frei", bau_kontingent_bis=info["kontingent_bis"],
                 bau_kontingent_frueher_moeglich=info["kontingent_frueher_moeglich"])
    ent = es._entscheide_kern(state, None, "bau", jetzt=1001.0)
    state.update(abbruch_grund=ent.grund,
                 eskalation_log=[dict(situation=ent.situation.value)])
    monkeypatch.setattr(gp, "_uebergabe_schreiben", lambda *a: None)
    gp.abbruch_node(state)
    text = capsys.readouterr().err
    assert "Alle passenden Bau-Konten sind leer" not in text
    for meldung in (text, ent.grund):
        assert "Kein Bau-Modell frei" in meldung
        # Runde 6: Kontingent-Zeit ist keine Untergrenze fuer alle Modelle.
        assert "fruehestens" not in meldung and info["kontingent_bis"] in meldung
        assert "bei einem neuen Aufruf frueher" in meldung
        assert "kein Kontingent" not in meldung


@pytest.mark.parametrize("zweites_konto", [False, True])
@pytest.mark.parametrize("ausschluss", ["konto", "leere_konten", "modell"])
@pytest.mark.parametrize("quelle", ["stand", "merker", "beide", "keine"])
def test_rueckkehr_mit_ausgeschlossenem_leerem_konto(monkeypatch, welt, ausschluss, quelle, zweites_konto):
    """Verify RED: Aufrufer-Ausschluss darf leere Konten nicht aus Prognose tilgen."""
    from datetime import timedelta
    frueh = datetime(2099, 1, 1, tzinfo=timezone.utc)
    spaet = frueh + timedelta(hours=4)
    merker = frueh + timedelta(hours=1)
    welt.karte[welt.paare[2]]["freigabe"] = set()
    if not zweites_konto:
        monkeypatch.setattr(mr, "alle_kandidaten", lambda: [dict(cli="pi", model="test-a")])
    monkeypatch.setattr(ks, "lies", lambda **kw: {"lesbar": True})
    def bewerte(stand, cli, model, konto):
        leer = model != "test-a" or quelle in ("stand", "beide")
        return dict(status="leer" if leer else "frei", bis=(frueh if model == "test-a" else spaet).isoformat(),
                    konto=konto, quelle="Test", stand=frueh.isoformat(), hinten=False)
    monkeypatch.setattr(ks, "bewerte", bewerte)
    monkeypatch.setattr(pr, "sperren_auswerten", lambda *a, **kw:
        {"konto-pi": dict(bis=merker.timestamp())} if quelle in ("merker", "beide") else {})
    # Kein Merker bei 'stand': bildet einen fehlgeschlagenen Schreibversuch ab.
    kwargs = (dict(leere_konten={"konto-pi"}, benutzt={welt.paare[0]})
              if ausschluss == "leere_konten" else dict(ausschluss=(ausschluss, *welt.paare[0])))
    info = {}
    assert build._waehle_bau_modell(wahl_info=info, **kwargs) is None
    erwartet = (spaet if ausschluss == "modell" or quelle == "keine" else
                merker if quelle in ("merker", "beide") else frueh)
    erwartete_info = ({"kontingent_bis": ks.bis_kurz(erwartet)}
                      if zweites_konto or (ausschluss != "modell" and quelle != "keine") else {})
    # Runde 7: Ein nur fuer diesen Aufruf ausgeschlossenes, freies Konto
    # kann beim Neustart frueher gehen, auch bei Art=modell.
    if zweites_konto and ausschluss != "leere_konten" and quelle == "keine":
        erwartete_info["kontingent_frueher_moeglich"] = True
    assert info == erwartete_info


# Runde 4, notwendigkeit: muss. Vor RED: Bremse wird als Leer-Sperre
# ausgeschlossen/als Rueckkehrzeit gerechnet; versuchtes leeres Bau-Konto
# verschwindet aus der Prognose; Holdout versucht Leer-Merker nicht; Sperren
# wirken ohne Meldung. Nur Registry/Karte/Stand/Vermerk-Grenzen ersetzt.
@pytest.mark.parametrize("rolle", ["bauer", "smoke", "go_nachpruefung", "go_sichtung"])
@pytest.mark.parametrize("quelle", ["merker", "aufruf"])
def test_bremse_rang_und_keine_rueckkehr_zeit(monkeypatch, welt, rolle, quelle, capsys):
    frueh = datetime(2099, 1, 1, tzinfo=timezone.utc)
    sperren = {"konto-opencode": dict(bis=frueh.timestamp(), grund="kontingent_erschoepft")}
    if quelle == "merker":
        sperren["konto-pi"] = dict(bis=frueh.timestamp(), grund=pr.GRUND_BREMSE)
    monkeypatch.setattr(pr, "sperren_auswerten", lambda *a, **kw: sperren)
    kwargs = dict(gebremste_konten={"konto-pi"}) if quelle == "aufruf" else {}
    if rolle in ("go_nachpruefung", "go_sichtung"):
        # Freie gemiedene CLI bleibt vor Bremse; fremde Familie bleibt Pflicht.
        welt.karte[welt.paare[2]]["freigabe"] = set()
        assert gn.modell_waehlen("original", pruef_art=rolle,
            bevorzugte_cli_nicht="opencode", **kwargs)["model"] == "test-a"
        sperren.pop("konto-opencode")
        assert gn.modell_waehlen("original", pruef_art=rolle,
            bevorzugte_cli_nicht="opencode", **kwargs)["model"] == "test-b"
        # Ohne freien Zugang: Bremse vor gemerkt leer, dann im Lauf leer.
        sperren["konto-opencode"] = dict(bis=frueh.timestamp(), grund="kontingent_erschoepft")
        assert gn.modell_waehlen("original", pruef_art=rolle,
            gesperrte_konten={"konto-pi"}, **kwargs)["model"] == "test-b"
        assert "letzter Ausweg" in capsys.readouterr().out
    else:
        assert es.waehle(rolle, **kwargs).model == "test-c"
        welt.karte[welt.paare[2]]["freigabe"] = set()
        wahl = es.waehle(rolle, **kwargs)
        assert wahl.model == "test-a" and wahl.kontingent_bis is None
        if rolle == "bauer":
            info = {}
            assert build._waehle_bau_modell(wahl_info=info, **kwargs) == welt.paare[0]
            assert "kontingent_bis" not in info
    # Nur die Bremse ist vorhanden: nach verbrauchtem Paar keine Rueckkehrzeit.
    sperren.pop("konto-opencode")
    monkeypatch.setattr(mr, "alle_kandidaten", lambda: [dict(cli="pi", model="test-a")])
    wahl = es.waehle(rolle, benutzt=[welt.paare[0]], **kwargs)
    assert wahl.model is None and wahl.kontingent_bis is None
    # Leer-Merker gewinnt auch gegen die nur im Aufruf bekannte Bremse.
    sperren["konto-pi"] = dict(bis=frueh.timestamp(), grund="kontingent_erschoepft")
    if rolle in ("bauer", "smoke"):
        wahl = es.waehle(rolle, gebremste_konten={"konto-pi"})
        assert wahl.model is None and wahl.kontingent_bis == frueh


@pytest.mark.parametrize("quelle", ["stand", "merker", "stand_und_bremse"])
def test_rueckkehr_bau_mit_versuchtem_leerem_konto(monkeypatch, welt, quelle):
    bis = datetime(2099, 1, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(mr, "alle_kandidaten", lambda: [dict(cli="pi", model="test-a")])
    monkeypatch.setattr(ks, "lies", lambda **kw: {"lesbar": True})
    monkeypatch.setattr(ks, "bewerte", lambda *a: dict(
        status="frei" if quelle == "merker" else "leer", bis=bis.isoformat(),
        konto="konto-pi", quelle="Test", stand=bis.isoformat(), hinten=False))
    monkeypatch.setattr(pr, "sperren_auswerten", lambda *a, **kw: {
        "konto-pi": dict(bis=bis.timestamp() + 1800,
            grund=pr.GRUND_BREMSE if quelle == "stand_und_bremse" else "kontingent_erschoepft")
    } if quelle != "stand" else {})
    info = {}
    assert build._waehle_bau_modell(benutzt={welt.paare[0]}, wahl_info=info) is None
    erwartet = ks.merker_zeit(bis.timestamp() + 1800) if quelle == "merker" else bis
    assert info == {"kontingent_bis": ks.bis_kurz(erwartet)}


def test_holdout_nimmt_leer_gemerktes_konto_zuletzt(monkeypatch, welt):
    bis = datetime(2099, 1, 1, tzinfo=timezone.utc)
    sperren = {"konto-pi": dict(bis=bis.timestamp(), grund="kontingent_erschoepft")}
    monkeypatch.setattr(pr, "sperren_auswerten", lambda *a, **kw: sperren)
    assert hp._erster_kandidat("bauer", ())["model"] == "test-b"
    sperren["konto-opencode"] = dict(bis=bis.timestamp(), grund=pr.GRUND_BREMSE)
    assert hp._erster_kandidat("bauer", ())["model"] == "test-c"
    welt.karte[welt.paare[2]]["freigabe"] = set()
    assert hp._erster_kandidat("bauer", ())["model"] == "test-b"
    welt.karte[welt.paare[1]]["freigabe"] = set()
    assert hp._erster_kandidat("bauer", ())["model"] == "test-a"
    # Die ausdrueckliche Lockerung gilt nur dem Holdout, nicht normalem Bau.
    assert es.waehle("bauer").model is None


@pytest.mark.parametrize("rolle", ["bauer", "worker"])
def test_sperr_meldung_bleibt_laut(monkeypatch, welt, rolle):
    bis = datetime(2099, 1, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(pr, "sperren_auswerten", lambda *a, **kw: {
        "konto-pi": dict(bis=bis.timestamp(), grund=pr.GRUND_BREMSE),
        "konto-opencode": dict(bis=bis.timestamp(), grund="kontingent_erschoepft")})
    meldungen = []
    assert es.waehle(rolle, melder=meldungen.append).model == "test-c"
    text = "\n".join(meldungen)
    assert "gebremst" in text and "Kontingent-Sperre" in text
    assert "1 Konto/Route(n)" in text if rolle == "bauer" else "2 Konto/Route(n)" in text
    assert "HINTEN" in text
    if rolle == "bauer":
        assert "ausgeschlossen" in text


# Runde 6, notwendigkeit: muss. Kartenfehler darf keinen ganzen Lauf
# abbrechen; Rueckkehrtext darf freie, nur versuchte Modelle nicht verbergen.
def test_kartenfehler_bricht_nur_einen_fall_ab(monkeypatch, welt, capsys):
    import go_sichtung_lauf as gs
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    import test_go_nachpruefung as vorhandene

    def kaputt():
        raise PermissionError("Testkarte gesperrt")
    monkeypatch.setattr(mk, "kategorie_quelle", kaputt)
    bearbeitet = []
    laeuft, weiter = Event(), Event()
    echt_fall, echt_melden = gn.fall_pruefen, gn.melden
    monkeypatch.setattr(gn.lb, "RepoWahl", lambda: lambda commit: None)
    def melden(text):
        echt_melden(text)
        if text.startswith(("FEHLER ohne Wert", "ABBRUCH")):
            weiter.set()
    monkeypatch.setattr(gn, "melden", melden)
    def fall(f, *args):
        if f == "laufend":
            laeuft.set()
            assert weiter.wait(5), "Fehlerbehandlung hat laufenden Fall nicht freigegeben"
        elif f == "kaputt":
            assert laeuft.wait(5), "Parallelfall nicht gestartet"
            return echt_fall(vorhandene.fall.__wrapped__(), *args)
        bearbeitet.append(f)
        return True
    # Zwei echte Arbeiter: einer laeuft bereits, weitere warten. Nur deren
    # Modell-Arbeit wird ersetzt; der defekte Fall treibt fall_pruefen echt.
    # Event-Deckel 5s: haengende Tests werden rot, keine Synchronisations-Pause.
    monkeypatch.setattr(gn, "fall_pruefen", fall)
    monkeypatch.setattr(gn, "ThreadPoolExecutor",
                        lambda **kw: ThreadPoolExecutor(max_workers=2))
    assert gn.nachpruefen(["laufend", "kaputt", "wartend-1", "wartend-2"]) == 1
    assert set(bearbeitet) == {"laufend", "wartend-1", "wartend-2"}
    text = capsys.readouterr().out
    assert "Modellkarte unlesbar" in text and "ABBRUCH" not in text
    ausfaelle = []
    monkeypatch.setattr(gs, "ausfall_ablegen", lambda *a: ausfaelle.append(a))
    zaehler = {"ausfall": 0}
    gs.gruppe_sichten(1, [1, 2], "original", zaehler)
    assert zaehler["ausfall"] == 2
    assert "Modellkarte unlesbar" in ausfaelle[0][-1]


@pytest.mark.parametrize("ausschluss", [None, "versucht", "konto", "modell"])
@pytest.mark.parametrize("zustand", ["frei", "gebremst", "stand_leer", "merker_leer", "aufruf_leer"])
def test_rueckkehr_text_verspricht_kein_fruehestens(monkeypatch, welt, capsys, ausschluss, zustand):
    import graph_prototype_w_graph2 as gp
    from datetime import timedelta
    jetzt = datetime(2099, 1, 1, tzinfo=timezone.utc)
    # Der echte Merker-Vertrag deckelt auf 24h; Anbieterfenster dauert 5 Tage.
    # Auch eine solche Merker-Zeit darf kein Frei-Versprechen werden.
    merker_bis = jetzt + timedelta(seconds=pr.SPERRE_MAX_S)
    bis = jetzt + timedelta(days=5)
    welt.karte[welt.paare[2]]["freigabe"] = set()
    if ausschluss is None:
        welt.karte[welt.paare[0]]["freigabe"] = set()
    monkeypatch.setattr(ks, "lies", lambda **kw: {"lesbar": True})
    monkeypatch.setattr(ks, "bewerte", lambda stand, cli, model, konto: dict(
        status="leer" if model != "test-a" or zustand == "stand_leer" else "frei",
        bis=bis.isoformat(), konto=konto, quelle="Test", stand=jetzt.isoformat(), hinten=False))
    monkeypatch.setattr(pr, "sperren_auswerten", lambda *a, **kw:
        {"konto-pi": dict(bis=merker_bis.timestamp(), fenster_ende=bis.timestamp(), grund=(pr.GRUND_BREMSE
            if zustand == "gebremst" else "kontingent_erschoepft"))}
        if zustand in ("gebremst", "merker_leer") else {})
    kwargs = (dict(benutzt={welt.paare[0]}) if ausschluss == "versucht" else
              dict(ausschluss=(ausschluss, *welt.paare[0])) if ausschluss else {})
    if zustand == "aufruf_leer":
        kwargs["leere_konten"] = {"konto-pi"}
    frueher = ausschluss is not None and zustand in ("frei", "gebremst")
    # Auskunft entsteht in der Wahl, nicht durch Nachrechnen im Bau.
    wahl = es.waehle("bauer", kontingent={"lesbar": True}, konten_hart=True,
        benutzt=kwargs.get("benutzt", ()), gesperrte_konten=kwargs.get("leere_konten", ()),
        **({"ausgeschlossene_basismodelle" if ausschluss == "modell" else
            "ausgeschlossene_modelle": (welt.paare[0],)}
           if ausschluss in ("konto", "modell") else {}))
    info, meldungen = {}, []
    assert build._waehle_bau_modell(wahl_info=info, melder=meldungen.append, **kwargs) is None
    assert info.get("kontingent_frueher_moeglich", False) is frueher
    rueckkehr = ks.bis_kurz(wahl.kontingent_bis)
    assert info["kontingent_bis"] == rueckkehr
    if ausschluss in ("versucht", "konto") and zustand == "merker_leer":
        assert wahl.kontingent_bis == merker_bis < bis
    # Echter Bericht-Leser: Zusatzinfo muss den Prozesswechsel ueberleben.
    pfad = welt.root / "wahl.json"
    pfad.write_text(json.dumps(dict(wahl="kein_modell_frei", **info)), encoding="utf-8")
    gelesen = {}
    gp._lies_wahl_bericht(str(pfad), 1, gelesen)
    state = dict(welle_id="TEST-5537", build_returncode=1,
        bau_wahl_lage="kein_modell_frei", bau_kontingent_bis=gelesen["kontingent_bis"],
        bau_kontingent_frueher_moeglich=gelesen.get("kontingent_frueher_moeglich", False))
    ent = es._entscheide_kern(state, None, "bau", jetzt=1001.0)
    state.update(abbruch_grund=ent.grund,
                 eskalation_log=[dict(situation=ent.situation.value)])
    monkeypatch.setattr(gp, "_uebergabe_schreiben", lambda *a: None)
    gp.abbruch_node(state)
    graph_text = capsys.readouterr().err
    for text in ("\n".join(meldungen), ent.grund, graph_text):
        assert "fruehestens" not in text and "früheste Rückkehr" not in text
        assert "frueheste Rueckkehr" not in text
        assert "Ein leeres Konto wird ab " + rueckkehr + " wieder versucht" in text
        assert "ob dann Kontingent da ist, zeigt erst der Versuch" in text
        assert "wieder frei" not in text
        assert ("bei einem neuen Aufruf frueher" in text) is frueher
        if frueher:
            assert "schon versuchtes oder fuer diesen Aufruf ausgeschlossenes Modell" in text
    assert wahl.kontingent_frueher_moeglich is frueher


def test_wahl_grund_bleibt_kurz():
    aus = [("pi", "privater-name-%d" % i, "Modell ausgeschlossen") for i in range(500)]
    text = mk.wahl_grund("bauer", "pi", "test", "konto-test", None,
                         freigabe="bau", platz=1, gesamt=1, ausgeschlossen=aus)
    import re
    assert "500 übersprungen (" in text
    assert "privater-name" not in text
    # Eine gezaehlte Kategorie statt 500 Eintraegen; ihr Kurzname und eine
    # willkuerliche Zeichen-Grenze sind nicht Teil des Plan-Vertrags.
    assert re.search(r"\([^():]+: 500\)$", text)
