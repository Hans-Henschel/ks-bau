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


def test_wahl_grund_bleibt_kurz():
    aus = [("pi", "privater-name-%d" % i, "Modell ausgeschlossen") for i in range(500)]
    text = mk.wahl_grund("bauer", "pi", "test", "konto-test", None,
                         freigabe="bau", platz=1, gesamt=1, ausgeschlossen=aus)
    assert "500 übersprungen (Modell ausgeschlossen: 500)" in text
    assert "privater-name" not in text
    assert len(text) < 250  # Feste Testform, kein Produkt-Limit.
