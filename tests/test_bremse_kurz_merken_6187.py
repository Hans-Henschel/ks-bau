"""#6187: Merker und echte Wahlwege, ohne Netz/CLI; nur tmp_path.
Schreibstellen: sechs Brief-Dateien. Abhaengigkeiten: adapter_puls,
model_registry, kontingent_stand, go_nachpruefung (read-only); weitere: leer.
Verify RED: fehlender 30-Minuten-Merker; harter statt weicher Ausschluss.
V5: seriell laut Brief, keine parallele Lastprobe in diesem Helfer-Lauf.
"""
from types import SimpleNamespace
import pytest
import gegencheck as gc
import pruefer_rotation as pr
import eskalation as es
import build
import graph_prototype_w_graph2 as gp
import model_registry as mr
import kontingent_stand as ks

TEXT = ("You have insufficient credits to make this request while your other requests "
        "are still running. Please wait for them to finish or purchase more credits "
        "to continue using the service.")
A = ("opencode", "commandcode/deepseek/x")
A2 = ("opencode", "commandcode/qwen/y")
B = ("opencode", "openai/gpt-x")
C = ("claude", "claude-sonnet-x")


def finding(text=TEXT, **kw):
    f = dict(cli=A[0], model=A[1], adapter_exit=1, returncode=1, verdict=None,
             raw_output="", note="", stderr_tail="", abbruch_beleg="",
             abbruch_grund="kontingent_erschoepft", strukturierter_fehler_art="provider",
             strukturierter_fehler_text=text)
    f.update(kw)
    return f


@pytest.fixture
def welt(monkeypatch, tmp_path):
    monkeypatch.setenv(pr.SPEICHER_ENV, str(tmp_path / "rotation.json"))
    monkeypatch.setattr(ks, "stand_wert", lambda stand: None)
    monkeypatch.setattr(ks, "lies", lambda **kw: None)
    monkeypatch.setattr(gc, "_gesperrt_grund", lambda cli: None)
    monkeypatch.setattr(gc, "_pruef_beleg", lambda *a: (True, ""))
    monkeypatch.setattr(pr, "_kategorie_quelle", lambda: {})
    familien = {A[1]: "deepseek", A2[1]: "alibaba", B[1]: "openai", C[1]: "anthropic"}
    monkeypatch.setattr(mr, "hersteller", lambda m: (familien.get(m), "test"))
    karte = {p: dict(freigabe={"bau", "pruefung"}, basismodell=p[1]) for p in (A, A2, B, C)}
    monkeypatch.setattr(gc, "_pruefkarte", lambda *a: karte)
    monkeypatch.setattr(build, "_bau_karte", lambda *a, **kw: karte)
    return tmp_path


def merke(pfad, *befunde, jetzt=1000):
    meldungen = []
    retour = gc._merke_kontingent_sperren(list(befunde), pfad=str(pfad),
                                        jetzt=jetzt, melder=meldungen.append)
    return pr.lies_sperren(str(pfad), jetzt=jetzt), meldungen, retour


def test_bremse_stellt_konto_30_minuten_zurueck(tmp_path):
    formen = [(TEXT, "opencode", "opencode_strukturierter_fehler"),
              ('commandcode API error (400): {"message":"' + TEXT +
               '","type":"invalid_request_error","code":"BAD_REQUEST"}',
               "pi", "pi_assistant_error"),
              (TEXT, "opencode", "kontingent_erschoepft")]
    for i, (text, cli, grund) in enumerate(formen):
        f = finding(text, cli=cli, abbruch_grund=grund)
        pfad = tmp_path / (str(i) + ".json")
        sperren, meldungen, retour = merke(pfad, f)
        assert sperren["commandcode"]["bis"] == 2800
        assert sperren["commandcode"]["grund"] == "gleichzeitig_gebremst"
        assert "fenster_ende" not in sperren["commandcode"]
        assert "ausfall_art" not in f and retour == []
        assert any("gebremst" in m for m in meldungen)
        assert pr.lies_sperren(str(pfad), jetzt=2800) == {}


def test_leeres_konto_und_laengere_sperre_gehen_vor(tmp_path):
    for i, umgekehrt in enumerate((False, True)):
        leer = finding("429: insufficient credits")
        befunde = [leer, finding()] if umgekehrt else [finding(), leer]
        sperren, _, retour = merke(tmp_path / (str(i) + ".json"), *befunde)
        assert sperren["commandcode"]["bis"] == 11800
        assert sperren["commandcode"]["grund"] == "kontingent_erschoepft"
        assert len(retour) == 1 and leer["ausfall_art"] == "Limit"
    pfad = str(tmp_path / "lang.json")
    assert pr.merke_sperre("commandcode", grund="kontingent_erschoepft",
                           dauer_s=20000, jetzt=1000, pfad=pfad)[0]
    sperren, _, _ = merke(pfad, finding())
    assert sperren["commandcode"]["bis"] == 21000
    assert sperren["commandcode"]["grund"] == "kontingent_erschoepft"
    pfad = tmp_path / "spaeter.json"
    merke(pfad, finding())
    sperren, _, _ = merke(pfad, finding("429: insufficient credits"), jetzt=1100)
    assert sperren["commandcode"]["bis"] == 11900
    assert sperren["commandcode"]["grund"] == "kontingent_erschoepft"
    # Beide Quellen zaehlen: Endbefund und abgeloester Fehlversuch.
    for i, (ende, alt) in enumerate((
            ([finding()], [finding("429: insufficient credits")]),
            ([finding("429: insufficient credits")], [finding()]))):
        pfad = str(tmp_path / ("verworfen%d.json" % i))
        gc._merke_kontingent_sperren(ende, verworfen=alt, pfad=pfad,
                                    jetzt=1000, melder=lambda t: None)
        assert pr.lies_sperren(pfad, jetzt=1000)["commandcode"]["grund"] == "kontingent_erschoepft"
        assert pr.lies_sperren(pfad, jetzt=1000)["commandcode"]["bis"] == 11800



def test_naechste_prueferwahl_nimmt_freies_konto_zuerst(welt):
    gc._merke_kontingent_sperren([finding()], melder=lambda t: None)
    meldungen = []
    pool = gc.kandidaten_pruefer("claude", kandidaten_fn=lambda: [
        dict(cli=c, model=m) for c, m in (A, B)], kontingent=False, melder=meldungen.append)
    assert [p["model"] for p in pool] == [B[1], A[1]]
    assert any("gebremst" in m for m in meldungen)


def test_ersatzkette_nimmt_gebremstes_konto_nur_wenn_sonst_niemand(welt):
    def lauf(reserve, alt=None):
        meldungen, aufrufe = [], []
        def runde(paare, efforts, nr, flag):
            aufrufe.extend(paare)
            c, m = paare[0]
            return [dict(cli=c, model=m, adapter_exit=0, returncode=0,
                         raw_output="VERDIKT: GO\n", error="")]
        neu, _, _ = gc._ersatz_kette("claude", [A, C], [None, None],
            [finding() if alt is None else alt,
             dict(cli=C[0], model=C[1], adapter_exit=0, returncode=0, verdict="GO")],
            [dict(cli=c, model=m, familie=gc.familie(m), konto=gc.konto(m, cli=c))
             for c, m in reserve], runde, SimpleNamespace(pruef_art="smoke"),
            melder=meldungen.append)
        return neu, aufrufe, meldungen
    assert lauf([A2, B])[1] == [B]
    neu, aufrufe, meldungen = lauf([A, C, A2])
    assert aufrufe == [A2] and neu[0]["verdict"] == "GO"
    assert any("gebremst" in m for m in meldungen)
    assert lauf([A2], finding("429: insufficient credits"))[1] == []
    gc._merke_kontingent_sperren([finding()], melder=lambda t: None)
    assert lauf([A2], finding("429: insufficient credits", cli=B[0], model=B[1]))[1] == [A2]


def test_smoke_schliesst_gebremstes_konto_nicht_aus(welt):
    gc._merke_kontingent_sperren([finding()], melder=lambda t: None)
    statistik = {}
    pool = gc.kandidaten_pruefer("claude", kandidaten_fn=lambda: [dict(cli=A[0], model=A[1])],
        pruef_art="smoke", kontingent=False, statistik=statistik, melder=lambda t: None)
    assert [p["model"] for p in pool] == [A[1]]
    assert statistik["kontingent_ausgeschlossen"] == []
    assert gc._nicht_pruefbar_nach_lauf([finding()]) is None
    assert gc.exit_verdict([finding()], []) == gc.EX_RUN_ERROR


def test_bau_und_erstwahl_nehmen_gebremstes_konto_als_letzten_ausweg(welt, monkeypatch, capsys):
    gc._merke_kontingent_sperren([finding()], melder=lambda t: None)
    pool = [dict(cli=A2[0], model=A2[1], konto="commandcode", rang_gesperrt=1)]
    def kandidaten(rolle, **kw):
        if "statistik" in kw:
            kw["statistik"]["kontingent_leer"] = [(B[0], B[1], "openai", None)]
        return list(pool)
    monkeypatch.setattr(es, "kandidaten", kandidaten)
    meldungen = []
    assert build._waehle_bau_modell(melder=meldungen.append) == A2
    assert any("gebremst" in m for m in meldungen)
    assert build._waehle_bau_modell(melder=lambda t: None, leere_konten={"commandcode"}) is None
    assert build._waehle_bau_modell(melder=lambda t: None, benutzt={A2}) is None
    profil = {"stationen": {"bauer": {"erstwahl": True}}}
    assert gp.erstwahl("bauer", profil) == A2
    assert "gebremst" in capsys.readouterr().err
    pool.append(dict(cli=B[0], model=B[1], konto="openai", rang_gesperrt=0))
    assert build._waehle_bau_modell(melder=lambda t: None) == B
    assert gp.erstwahl("bauer", profil) == B
    pool.pop()
    pr.merke_sperre("commandcode", grund="kontingent_erschoepft", dauer_s=10800)
    assert build._waehle_bau_modell(melder=lambda t: None) is None
    with pytest.raises(gp.ErstwahlKontingentLeer):
        gp.erstwahl("bauer", profil)


def test_zitat_im_modelltext_bremst_nicht(tmp_path):
    faelle = [finding("", raw_output=TEXT, note=TEXT),
              finding(TEXT, strukturierter_fehler_art="local"),
              finding(TEXT, adapter_exit=0, returncode=0),
              finding(TEXT, adapter_exit=gc._ADAPTER_EXIT_SECRET)]
    for i, f in enumerate(faelle):
        sperren, meldungen, retour = merke(tmp_path / (str(i) + ".json"), f)
        assert sperren == {} and meldungen == [] and retour == []
