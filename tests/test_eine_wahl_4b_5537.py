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
    assert "--freigabe-ausnahme" not in argv_liste[1], "Pruefer bekommt niemals eine Ausnahme"
    # Der Bau reicht den ausdruecklichen Override samt Originaltext durch.
    args = SimpleNamespace(cli="pi", model="test-a", modellwahl=None, task_file=str(prompt),
        out_dir=str(welt.root), effort=None, timeout=None, bau_ausschluss=None,
        wahl_bericht=None, welle_id=None, set_id=None,
        bau_freigabe_override="Bewusster Modellvergleich")
    assert build.cmd_build(args) == build.EX_ENVELOPE
    assert argv_liste[-1][argv_liste[-1].index("--freigabe-ausnahme") + 1] == args.bau_freigabe_override
    assert "wahl_grund" not in ca._trace_felder(SimpleNamespace(cli="pi", model="test-a"),
                                               mit_kontingent=False)


def test_kartenfehler_bleibt_kartenfehler(monkeypatch, welt):
    """Nur eigener Rest: Worker darf keinen Grund vom vorigen Zug behalten."""
    def kaputt():
        raise mk.ModellkarteError("defekte Testkarte")
    monkeypatch.setattr(mk, "kategorie_quelle", kaputt)
    aussen = ws.Aussen(welt.root)
    aussen.wahl_grund = "Grund der vorherigen Wahl"
    with pytest.raises(ws.WorkerFehler, match="^Modellkarte unlesbar"):
        ws.modell_waehlen(aussen)
    assert aussen.wahl_grund is None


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
    import verteiler
    import test_worker_urteile as ur
    aussen = ur.Fake(welt.root, [ur.vorschlag(101)])
    monkeypatch.setattr(aussen, "waehle", lambda **kw: es.waehle("worker", kontingent=False))
    monkeypatch.setattr(aussen, "frage", ws.Aussen.frage.__get__(aussen))
    argv_liste = []
    def lauf(argv, **kw):
        argv_liste.append(argv)
        return SimpleNamespace(returncode=0, stderr="", stdout=json.dumps(dict(
            raw_output=json.dumps(dict(wert="ja", sicherheit=0.9)), meta=dict(run_status="ok"))))
    monkeypatch.setattr(verteiler, "lauf_vertreter", lauf)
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
    def bewerte(stand, cli, model, konto, **kw):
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


@pytest.mark.parametrize("rolle", ["bauer", "smoke"])
def test_bremse_rang_und_keine_rueckkehr_zeit(monkeypatch, welt, rolle):
    """Eigener Rest: Aufruf-Bremse darf ausschliessenden Leer-Merker nicht ersetzen."""
    frueh = datetime(2099, 1, 1, tzinfo=timezone.utc)
    sperren = {"konto-pi": dict(bis=frueh.timestamp(), grund="kontingent_erschoepft")}
    monkeypatch.setattr(pr, "sperren_auswerten", lambda *a, **kw: sperren)
    monkeypatch.setattr(mr, "alle_kandidaten", lambda: [dict(cli="pi", model="test-a")])
    wahl = es.waehle(rolle, gebremste_konten={"konto-pi"})
    # #6084 W-MW-12c: Merker stellen nur hinten an, auch beim Bauen.
    assert wahl.model == "test-a" and wahl.kontingent_bis is None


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
    # #6084 W-MW-12c: derselbe Nachrang fuer Holdout und normalen Bau.
    assert es.waehle("bauer").model == "test-a"
    sperren["konto-pi"]["grund"] = "guthaben_leer"  # alter Bestand bleibt lesbar
    meldungen = []
    wahl = es.waehle("bauer",
        zusaetzliche_freigabe={"recon"}, melder=meldungen.append)
    assert wahl.model == "test-a" and wahl.kontingent_bis is None
    assert any("stehen HINTEN" in t and "Kontingent-Sperre" in t for t in meldungen)
    assert hp._erster_kandidat("bauer", ())["model"] == "test-a"
    # Runde 10: Zwei Zugaenge derselben Basis. Guthaben-Ausfall darf
    # den noch nutzbaren Leer-Merker-Zugang nicht beim Dedupe verdraengen.
    welt.karte[welt.paare[1]]["freigabe"] = {"bau", "recon"}
    welt.karte[welt.paare[1]]["basismodell"] = "test-a"
    sperren["konto-opencode"] = dict(bis=bis.timestamp(), grund="kontingent_erschoepft")
    wahl = es.waehle("bauer",
        zusaetzliche_freigabe={"recon"})
    assert (wahl.cli, wahl.model) == welt.paare[0]
    assert wahl.kontingent_bis is None
    assert sum(g == "Basismodell schon vertreten" for c, m, g in wahl.ausgeschlossen) == 1
    assert hp._erster_kandidat("bauer", ())["model"] == "test-a"


@pytest.mark.parametrize("rolle", ["go_nachpruefung", "go_sichtung"])
@pytest.mark.parametrize("grund", ["kontingent_erschoepft", "guthaben_leer"])
def test_sperr_meldung_bleibt_laut(monkeypatch, welt, rolle, grund):
    bis = datetime(2099, 1, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(pr, "sperren_auswerten", lambda *a, **kw: {
        "konto-pi": dict(bis=bis.timestamp(), grund=pr.GRUND_BREMSE),
        "konto-opencode": dict(bis=bis.timestamp(), grund=grund)})
    meldungen = []
    # Nachpruefer starten nur pi/opencode, nicht den freien claude-Zugang.
    assert es.waehle(rolle, melder=meldungen.append).model == "test-a"
    text = "\n".join(meldungen)
    assert "gebremst" in text
    # #6084 W-MW-12c: auch Alt-Gruende sind nur Nachrang.
    assert "Kontingent-Sperre" in text
    assert "2 Konto/Route(n) stehen HINTEN" in text
    assert "Konto/Route(n) ausgeschlossen" not in text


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


@pytest.mark.parametrize("ausschluss", [None, "versucht", "konto", "modell", "name"])
@pytest.mark.parametrize("zustand", ["frei", "gebremst", "stand_leer", "merker_leer", "aufruf_leer"])
def test_rueckkehr_text_verspricht_kein_fruehestens(monkeypatch, welt, capsys, ausschluss, zustand):
    import graph_prototype_w_graph2 as gp
    from datetime import timedelta
    jetzt = datetime(2099, 1, 1, tzinfo=timezone.utc)
    # #6084 W-MW-12c: Merker-Zeit begruendet keine Rueckkehr.
    merker_bis = jetzt + timedelta(days=1)
    bis = jetzt + timedelta(days=5)
    welt.karte[welt.paare[2]]["freigabe"] = set()
    if ausschluss is None:
        welt.karte[welt.paare[0]]["freigabe"] = set()
    monkeypatch.setattr(ks, "lies", lambda **kw: {"lesbar": True})
    monkeypatch.setattr(ks, "bewerte", lambda stand, cli, model, konto, **kw: dict(
        status="leer" if model != "test-a" or zustand == "stand_leer" else "frei",
        bis=bis.isoformat(), konto=konto, quelle="Test", stand=jetzt.isoformat(), hinten=False))
    monkeypatch.setattr(pr, "sperren_auswerten", lambda *a, **kw:
        {"konto-pi": dict(bis=merker_bis.timestamp(), fenster_ende=bis.timestamp(), grund=(pr.GRUND_BREMSE
            if zustand == "gebremst" else "kontingent_erschoepft"))}
        if zustand in ("gebremst", "merker_leer") else {})
    kwargs = (dict(benutzt={welt.paare[0]}) if ausschluss == "versucht" else
              dict(ausschluss=("konto", None, welt.paare[0][1].upper())) if ausschluss == "name" else
              dict(ausschluss=(ausschluss, *welt.paare[0])) if ausschluss else {})
    if zustand == "aufruf_leer":
        kwargs["leere_konten"] = {"konto-pi"}
    frueher = ausschluss not in (None, "name") and zustand in ("frei", "gebremst")
    # Auskunft entsteht in der Wahl, nicht durch Nachrechnen im Bau.
    wahl = es.waehle("bauer", kontingent={"lesbar": True}, konten_hart=True,
        benutzt=kwargs.get("benutzt", ()), gesperrte_konten=kwargs.get("leere_konten", ()),
        **({"ausgeschlossene_basismodelle" if ausschluss == "modell" else
            "ausgeschlossene_modelle": (welt.paare[0][1].upper() if ausschluss == "name"
                                        else welt.paare[0],)}
           if ausschluss in ("konto", "modell", "name") else {}))
    info, meldungen = {}, []
    ergebnis = build._waehle_bau_modell(wahl_info=info, melder=meldungen.append, **kwargs)
    assert ergebnis is None
    assert info.get("kontingent_frueher_moeglich", False) is frueher
    rueckkehr = ks.bis_kurz(wahl.kontingent_bis)
    assert info["kontingent_bis"] == rueckkehr
    if ausschluss == "name":
        # Test-Schreiber bleibt fuer diesen Start unzulaessig: weder seine
        # kuerzere Merker-Zeit noch seine Freiheit begruenden eine Rueckkehr.
        assert wahl.kontingent_bis == bis
        assert not wahl.kontingent_frueher_moeglich
    if ausschluss in ("versucht", "konto") and zustand == "merker_leer":
        assert wahl.kontingent_bis == bis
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
