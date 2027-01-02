"""#6187: Merker und echte Wahlwege, ohne Netz/CLI; nur tmp_path.
Schreibstellen: sechs Brief-Dateien. Abhaengigkeiten: adapter_puls,
model_registry, kontingent_stand, go_nachpruefung (read-only); weitere: leer.
Verify RED: fehlender 30-Minuten-Merker; harter statt weicher Ausschluss.
V5: seriell laut Brief, keine parallele Lastprobe in diesem Helfer-Lauf.
"""
# Runde 3: Schreibstellen build.py, graph_prototype_w_graph2.py und diese Datei.
# Abhaengigkeiten (read-only): pruefer_rotation, eskalation, gegencheck,
# kontingent_stand, befunde; weitere Schreibstellen: leer.
# Gefangene Fehler vor RED: Bremszeit als Kontingent-Rueckkehr, falsches
# leeres Konto im Folgeauftrag/Vermerk und stummer Erstwahl-Rueckgriff.
# Runde 4 (muss): Schreibstellen gegencheck.py, graph_prototype_w_graph2.py,
# diese Datei; read-only: pruefer_rotation, kontingent_stand, eskalation,
# model_registry. Weitere Schreibstellen: leer.
# Fehler vor RED: 30-Minuten-Bremse verlaengert 10-Minuten-Leer-Stand.
# Runde 5 (muss): Schreibstellen pruefer_rotation.py, build.py, gegencheck.py,
# bench/pruefreihe2/pruefgut_bau.py und diese Datei. Read-only-Abhaengigkeiten:
# adapter_puls, model_registry, kontingent_stand, befunde; weitere: leer.
# Vor RED: echte Leer-Meldung behaelt weichen Grund oder alte Bremszeit;
# uebergebener Konto-Ausschluss nennt eine Bremse im Folgeauftrag leer.
# Runde 8 (muss): Schreibstellen scripts/go_nachpruefung.py, scripts/build.py,
# scripts/gegencheck.py, diese Datei und tests/test_kontingent_wahl.py.
# Read-only: pruefer_rotation, eskalation, kontingent_stand, befunde,
# langstack_ernte_urteil (Fall-Schema); weitere Abhaengigkeiten: leer.
# Vor RED: Nachpruefung nennt Bremse leer und verhindert Versuch 2;
# erste Bau-Akte, Wechsel-Meldung und Historie nennen Kontingent statt Bremse.
# Runde 9 (muss): Schreibstellen scripts/go_nachpruefung.py,
# scripts/gegencheck.py und diese Datei. Read-only: eskalation,
# pruefer_rotation, go_sichtung_lauf, langstack_ernte_urteil, utils;
# weitere Schreibstellen/Abhaengigkeiten: leer.
# Vor RED: Nachpruefung zieht gemerkt leer vor gebremst; ohne schreibbaren
# Merker wieder gebremst vor frei; Ersatz kennt den anderen Ausfall zu spaet.
from pathlib import Path
from datetime import datetime
from types import SimpleNamespace
import pytest
import gegencheck as gc
import pruefer_rotation as pr
import eskalation as es
import build
import graph_prototype_w_graph2 as gp
import model_registry as mr
import kontingent_stand as ks
import modellkarte as mk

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
             abbruch_grund="opencode_strukturierter_fehler", strukturierter_fehler_art="provider",
             strukturierter_fehler_text=text)
    f.update(kw)
    return f


@pytest.fixture
def welt(monkeypatch, tmp_path):
    monkeypatch.setenv(pr.SPEICHER_ENV, str(tmp_path / "rotation.json"))
    monkeypatch.setattr(ks, "stand_wert", lambda stand: None)
    # 4b: abgeschalteter Stand, keine Nach-Abfrage in waehle().
    monkeypatch.setattr(ks, "lies", lambda **kw: False)
    monkeypatch.setattr(gc, "_gesperrt_grund", lambda cli: None)
    monkeypatch.setattr(gc, "_pruef_beleg", lambda *a: (True, ""))
    monkeypatch.setattr(pr, "_kategorie_quelle", lambda: {})
    familien = {A[1]: "deepseek", A2[1]: "alibaba", B[1]: "openai", C[1]: "anthropic"}
    monkeypatch.setattr(mr, "hersteller", lambda m: (familien.get(m), "test"))
    karte = {p: dict(freigabe={"bau", "pruefung"}, basismodell=p[1]) for p in (A, A2, B, C)}
    monkeypatch.setattr(gc, "_pruefkarte", lambda *a: karte)
    monkeypatch.setattr(build, "_bau_karte", lambda *a, **kw: karte)
    monkeypatch.setattr(mk, "kategorie_quelle", lambda: build._bau_karte())
    return tmp_path


# Runde 6 (muss): Schreibstellen scripts/pruefer_rotation.py und diese Datei.
# Read-only-Abhaengigkeiten: ausfall_beleg, utils; weitere Schreibstellen: leer.
# Vor RED: leer -> Ablauf -> Bremse -> leer verliert Melde-/Aktenfelder,
# meldet innerhalb von 24 Stunden doppelt und vergisst Akten-Zaehler.
def test_bremse_zwischen_zwei_leer_meldungen_behaelt_melde_und_aktenfelder(tmp_path):
    pfad = str(tmp_path / "rotation.json")
    start = 1000
    erste_info = {}
    assert pr.merke_sperre("commandcode", grund="kontingent_erschoepft",
        beleg="erstes Limit", jetzt=start, pfad=pfad, limit_info=erste_info)[0]
    assert erste_info["neu"] is True
    geschrieben = []
    for zeit in (start, start + 60):
        pr.akte_schreibe("commandcode", "unbekannt", geschrieben.append,
                         pfad=pfad, jetzt=zeit)
    assert len(geschrieben) == 1
    vorher = pr.lies_sperren(pfad, jetzt=start + 60)["commandcode"]
    felder = {k: v for k, v in vorher.items()
              if k in ("gemeldet", "fenster_ende") or k.startswith("akte_")}
    assert set(felder) == {"gemeldet", "fenster_ende", "akte_gemeldet",
                          "akte_unterdrueckt", "akte_zaehler", "akte_zeit"}
    assert vorher["akte_unterdrueckt"] == 1

    # #6084 W-MW-12c: Erfolg beendet den dauerlosen Nachrang, nicht eine Uhr.
    nach_ablauf = start + 300
    assert pr.merke_erfolg("commandcode", pfad=pfad, jetzt=nach_ablauf)
    assert pr.lies_sperren(pfad, jetzt=nach_ablauf) == {}
    assert pr.merke_sperre("commandcode", grund=pr.GRUND_BREMSE,
        beleg="kurze Bremse", dauer_s=pr.BREMSE_S, jetzt=nach_ablauf, pfad=pfad)[0]
    bremse = pr.lies_sperren(pfad, jetzt=nach_ablauf)["commandcode"]
    # #6084 W-MW-12c Runde 4: Erfolg entfernt das alte Absagefenster,
    # nur Meldeschluessel und Aktenfelder ueberdauern die anschliessende Bremse.
    assert "fenster_ende" not in bremse
    assert {k: bremse[k] for k in felder if k != "fenster_ende"} == {
        k: v for k, v in felder.items() if k != "fenster_ende"}

    erneut = nach_ablauf + 600
    info = {}
    ok, bis = pr.merke_sperre("commandcode", grund="kontingent_erschoepft",
        beleg="erneutes Limit", jetzt=erneut, pfad=pfad, limit_info=info)
    assert ok
    eintrag = pr.lies_sperren(pfad, jetzt=erneut)["commandcode"]
    assert eintrag["grund"] == "kontingent_erschoepft"
    assert bis is eintrag["bis"] is None
    assert eintrag["beleg"] == "erneutes Limit"
    assert info["neu"] is False
    assert {k: eintrag[k] for k in felder} == felder
    erlaubt, _, unterdrueckt, _ = pr.akte_schreibe(
        "commandcode", "unbekannt", geschrieben.append, pfad=pfad, jetzt=erneut)
    assert erlaubt is False
    assert unterdrueckt == 2
    assert len(geschrieben) == 1


@pytest.mark.parametrize("mit_limit_info", [False, True])
@pytest.mark.parametrize("dauer", [600, 10800])
def test_leere_meldung_loest_bestehende_bremse_mit_eigener_zeit_ab(
        tmp_path, mit_limit_info, dauer):
    pfad = str(tmp_path / "rotation.json")
    assert pr.merke_sperre("commandcode", grund=pr.GRUND_BREMSE,
                           dauer_s=pr.BREMSE_S, jetzt=1000, pfad=pfad)[0]
    info = {} if mit_limit_info else None
    ok, bis = pr.merke_sperre("commandcode", grund="kontingent_erschoepft",
        dauer_s=dauer, jetzt=1060, pfad=pfad, limit_info=info)
    assert ok
    sperre = pr.lies_sperren(pfad, jetzt=1060)["commandcode"]
    assert sperre["grund"] == "kontingent_erschoepft"
    assert bis == sperre["bis"] == 1060 + dauer
    assert pr.nur_gebremste_konten({"commandcode": sperre}) == set()
    if mit_limit_info:
        assert info["fenster_ende"] == 1060 + dauer


@pytest.mark.parametrize("gebremst", [True, False])
def test_uebergebener_ausschluss_nach_bremse_heisst_nicht_leer(
        welt, monkeypatch, capsys, gebremst):
    import befunde
    pr.merke_sperre("commandcode", grund=(pr.GRUND_BREMSE if gebremst
                    else "kontingent_erschoepft"))
    prompts, akten = [], []

    def adapter(cli, model, prompt_file, *a, **kw):
        prompts.append(Path(prompt_file).read_text(encoding="utf-8"))
        return finding("tool crashed", cli=cli, model=model,
                       strukturierter_fehler_art="local", abbruch_grund="local_error")

    monkeypatch.setattr(es, "kandidaten", lambda *a, **kw: [
        dict(cli=B[0], model=B[1], konto="openai", familie=gc.familie(B[1]), rang_gesperrt=0)])
    monkeypatch.setattr(build, "run_adapter", adapter)
    monkeypatch.setattr(build, "_bau_vorlauf", lambda args: (None, "Auftrag", str(welt)))
    monkeypatch.setattr(build, "_kern_waechter_anlegen", lambda *a: None)
    monkeypatch.setattr(build, "_git_stand", lambda *a: None)
    monkeypatch.setattr(build, "_git_pfade", lambda *a: [])
    monkeypatch.setattr(build, "_arbeitsbaum_hat_geschrieben", lambda *a: ("leer", ""))
    monkeypatch.setattr(befunde, "fuege_ausfall", lambda **kw: akten.append(kw))
    build._bau_mit_weiterziehen(SimpleNamespace(modellwahl="bauer", timeout=5,
        effort=None), (build.AUSSCHLUSS_ART_KONTO, *A), None)
    assert len(prompts) == 1 and akten
    texte = [prompts[0].lower(), capsys.readouterr().err.splitlines()[-1].lower(),
             str(akten).lower()]
    for text in texte:
        if gebremst:
            assert "bremse" in text or "gebremst" in text
            assert "leerem konto" not in text and "leeren konto" not in text
        else:
            assert "leerem konto" in text or "leeren konto" in text


@pytest.mark.parametrize("freies_konto", [False, True])
def test_nachpruefung_behandelt_bremse_nicht_als_leeres_konto(
        welt, monkeypatch, capsys, freies_konto):
    import go_nachpruefung as gn
    # Brems-Wiederwahl pruefen, nicht den temporaeren Familiennachrang (#6468).
    monkeypatch.setattr(gc, "PRUEFER_NUR_ERSATZ", frozenset())
    # Fall-Schema: langstack_ernte_urteil.beispiel_bauen; echte Fall-Schleife,
    # Wahl und Merker, nur Stand-/Profil-/CLI-/Vermerk-Grenzen lokal ersetzt.
    fall = {"input": {"prompt": "Auftrag", "papier": []},
            "expected": {"verdict": "GO", "begruendung": "BELEG: a.py:1",
                         "begruendung_gekuerzt": False},
            "metadata": {"pruefung_id": "test-6187", "pruef_platz": "1",
                         "pruef_versuch": "0", "model": C[1],
                         "commit": "test-stand", "stand": "sauber"}}
    aufrufe, werte = [], []
    paare = [A, A2, B] if freies_konto else [A, A2]

    def kandidaten(*a, **kw):
        return pr.sortiere([dict(cli=c, model=m, konto=gc.konto(m, cli=c), familie=gc.familie(m))
                            for c, m in paare], gesperrt=pr.lies_sperren())

    def basis(_id):
        p = welt / ("versuch-%d" % len(aufrufe))
        p.mkdir()
        return p

    def adapter(cli, model, *a, **kw):
        aufrufe.append((cli, model))
        if len(aufrufe) == 1:
            return finding(run_status="error")
        return dict(cli=cli, model=model, adapter_exit=0, returncode=0,
            run_status="ok", raw_output="BELEG: a.py:1\nNACHPRUEFUNG: stimmte",
            lese_nachweis=dict(zustand="belegt_ohne_fremd", fremd_gelesen=[],
                               fremd_versucht=[]))

    monkeypatch.setattr(gn.eskalation, "kandidaten", kandidaten)
    monkeypatch.setattr(gn.gc, "_blind_basis_anlegen", basis)
    monkeypatch.setattr(gn.gc, "_stand_exportieren", lambda commit, p: p)
    monkeypatch.setattr(gn.gc, "_papier_rolle_anlegen", lambda *a, **kw: None)
    monkeypatch.setattr(gn.gc, "run_adapter", adapter)
    monkeypatch.setattr(gn.lb, "go_vermerk", lambda *a, **kw: werte.append(a) or "vermerkt")
    konten = gn.KontoMerker()
    assert gn.fall_pruefen(fall, gn.gc._ProzessRegister(), konten=konten,
                           repos=lambda commit: None)
    assert aufrufe == [A, B if freies_konto else A2]
    assert len(werte) == 1
    assert konten.konten() == frozenset()
    assert pr.lies_sperren()["commandcode"]["grund"] == pr.GRUND_BREMSE
    text = capsys.readouterr().out
    assert "gebremst" in text.lower()
    assert "KONTO LEER" not in text
    assert "Leerlauf auf leerem Konto" not in text


@pytest.mark.parametrize("adapter_exit", [0, 1])
def test_erste_bau_akte_nennt_bremse_als_ursache(welt, monkeypatch, capsys, adapter_exit):
    import befunde
    akten, kontext = [], {}
    res = finding(adapter_exit=adapter_exit)
    monkeypatch.setattr(build, "run_adapter", lambda *a, **kw: res)
    monkeypatch.setattr(build, "_git_stand", lambda *a: None)
    monkeypatch.setattr(befunde, "fuege_ausfall", lambda **kw: akten.append(kw))
    args = SimpleNamespace(cli=A[0], model=A[1], timeout=5, effort=None)
    assert build._cmd_build_inner_lauf(args, "Auftrag", str(welt), None, None,
                                      None, kontext=kontext) == build.EX_KONTINGENT
    assert len(akten) == 1
    for grund in (akten[0]["grund"], kontext["kontingent_grund"]):
        assert "bremse" in grund.lower() or "gebremst" in grund.lower()
        assert "Kontingent/Anmeldung" not in grund
    assert "Kontingent/Anmeldung" not in capsys.readouterr().err
    meldungen = []
    _, _, historie = gc._ersatz_kette("claude", [A], [None], [res],
        [dict(cli=B[0], model=B[1], familie=gc.familie(B[1]), konto="openai")],
        lambda *a: [dict(cli=B[0], model=B[1], adapter_exit=0, returncode=0,
                        raw_output="VERDIKT: GO\n", error="")],
        SimpleNamespace(pruef_art="smoke"), melder=meldungen.append)
    assert len(historie) == 1
    wechsel = [m for m in meldungen if "WECHSEL:" in m]
    assert len(wechsel) == 1
    for text in (historie[0]["grund"], wechsel[0]):
        assert "bremse" in text.lower() or "gebremst" in text.lower()
        assert "Kontingent/Anmeldung" not in text


@pytest.mark.parametrize("pruef_art", ["go_nachpruefung", "go_sichtung"])
@pytest.mark.parametrize("gemiedene_cli", [None, "opencode"])
def test_nachpruefung_waehlt_frei_dann_gebremst_dann_gemerkt_leer(
        welt, monkeypatch, capsys, pruef_art, gemiedene_cli):
    import go_nachpruefung as gn
    frei = ("opencode", "google/frei")
    frei_pi = ("pi", "mistral/frei")
    familien = {A[1]: "deepseek", B[1]: "openai", C[1]: "anthropic",
                frei[1]: "google", frei_pi[1]: "mistral"}
    monkeypatch.setattr(mr, "hersteller", lambda m: (familien.get(m), "test"))
    monkeypatch.setattr(gc, "treue_faehig", lambda *a: (True, "Test-Profil"))
    paare = [B, A, frei, frei_pi]
    # 4b sortiert in waehle() erneut mit der Karten-Grenze: denselben
    # bisher im Kandidaten-Stub gesetzten Rang dort hinterlegen.
    karte = {p: dict(freigabe={"pruefung"},
                    rang=2 if p == frei else 1 if p == frei_pi else 0) for p in paare}
    monkeypatch.setattr(gc, "_pruefkarte", lambda: karte)
    monkeypatch.setattr(mk, "kategorie_quelle", lambda: karte)
    pr.merke_sperre("openai", grund="kontingent_erschoepft")
    pr.merke_sperre("commandcode", grund=pr.GRUND_BREMSE, dauer_s=pr.BREMSE_S)

    def kandidaten(*a, **kw):
        return pr.sortiere([dict(cli=c, model=m, konto=gc.konto(m, cli=c), familie=gc.familie(m))
                            for c, m in paare], gesperrt=pr.lies_sperren(),
                           kategorie={frei: {"rang": 2}, frei_pi: {"rang": 1}})

    monkeypatch.setattr(es, "kandidaten", kandidaten)
    reihenfolge = [frei_pi, frei, A, B] if gemiedene_cli else [frei, frei_pi, A, B]
    benutzt = []
    for paar in reihenfolge:
        k = gn.modell_waehlen(C[1], pruef_art=pruef_art,
            ausgeschlossen=benutzt, bevorzugte_cli_nicht=gemiedene_cli)
        assert (k["cli"], k["model"]) == paar
        benutzt.append(k["model"])
        text = capsys.readouterr().out.lower()
        if paar == A:
            assert "gebremst" in text
        if paar == B:
            assert "leer" in text
    # Im selben Lauf leer gemeldet kommt noch hinter ein gemerkt leeres Konto.
    assert gn.modell_waehlen(C[1], pruef_art=pruef_art,
        ausgeschlossen=(frei[1], frei_pi[1]), gesperrte_konten={"commandcode"})["model"] == B[1]


def test_nachpruefung_meidet_bremse_auch_ohne_schreibbaren_merker(
        welt, monkeypatch, capsys):
    import go_nachpruefung as gn
    # Laufinterne Brems-Wiederwahl pruefen, nicht den Familiennachrang (#6468).
    monkeypatch.setattr(gc, "PRUEFER_NUR_ERSATZ", frozenset())
    # Schema gelesen: langstack_ernte_urteil.beispiel_bauen().
    fall = {"input": {"prompt": "Auftrag", "papier": []},
            "expected": {"verdict": "GO", "begruendung": "BELEG: a.py:1",
                         "begruendung_gekuerzt": False},
            "metadata": {"pruefung_id": "test-6187-r9", "pruef_platz": "1",
                         "pruef_versuch": "0", "model": C[1],
                         "commit": "test-stand", "stand": "sauber"}}
    aufrufe, werte = [], []

    def kandidaten(*a, **kw):
        return pr.sortiere([dict(cli=c, model=m, konto=gc.konto(m, cli=c), familie=gc.familie(m))
                            for c, m in (A, A2, B)], gesperrt=kw["_sperren"])  # 6a: derselbe Snapshot

    def unbeschreibbar(konto, **kw):
        kw["melder"]("WARNUNG: Test-Merker nicht schreibbar")
        return False, None

    def basis(_id):
        p = welt / ("r9-versuch-%d" % len(aufrufe))
        p.mkdir()
        return p

    def adapter(cli, model, *a, **kw):
        aufrufe.append((cli, model))
        if len(aufrufe) == 1:
            return finding(run_status="error")
        return dict(cli=cli, model=model, adapter_exit=0, returncode=0,
            run_status="ok", raw_output="BELEG: a.py:1\nNACHPRUEFUNG: stimmte",
            lese_nachweis=dict(zustand="belegt_ohne_fremd", fremd_gelesen=[],
                               fremd_versucht=[]))

    monkeypatch.setattr(es, "kandidaten", kandidaten)
    monkeypatch.setattr(pr, "merke_sperre", unbeschreibbar)
    monkeypatch.setattr(gc, "_blind_basis_anlegen", basis)
    monkeypatch.setattr(gc, "_stand_exportieren", lambda commit, p: p)
    monkeypatch.setattr(gc, "_papier_rolle_anlegen", lambda *a, **kw: None)
    monkeypatch.setattr(gc, "run_adapter", adapter)
    monkeypatch.setattr(gn.lb, "go_vermerk", lambda *a, **kw: werte.append(a) or "vermerkt")
    konten = gn.KontoMerker()
    assert gn.fall_pruefen(fall, gc._ProzessRegister(), konten=konten,
                           repos=lambda commit: None)
    assert aufrufe == [A, B]
    assert len(werte) == 1 and not konten.konten() and not pr.lies_sperren()
    assert "nicht schreibbar" in capsys.readouterr().out
    # Laufweite Bremse bleibt auch im naechsten Fall bekannt; leer gewinnt
    # unabhaengig von der Reihenfolge weiterer Meldungen desselben Kontos.
    assert konten.gebremste_konten() == {"commandcode"}
    gn.kontingent_merken(finding("429: insufficient credits"), konten)
    gn.kontingent_merken(finding(), konten)
    assert konten.konten() == {"commandcode"}
    assert not konten.gebremste_konten()


@pytest.mark.parametrize("erste_bremse,zweite_bremse,gleiches_konto", [
    (False, True, False), (True, False, False),
    (False, True, True), (True, False, True)])
def test_ersatzkette_kennt_ausfaelle_beider_plaetze_vor_der_wahl(
        welt, monkeypatch, erste_bremse, zweite_bremse, gleiches_konto):
    zweiter = A2 if gleiches_konto else B
    konto = "commandcode" if gleiches_konto else "openai"
    ersatz = ("opencode", konto + "/google/ersatz")
    frei = ("opencode", "mistral/frei")
    familien = {A[1]: "deepseek", A2[1]: "alibaba", B[1]: "openai",
                ersatz[1]: "google", frei[1]: "mistral"}
    monkeypatch.setattr(mr, "hersteller", lambda m: (familien.get(m), "test"))
    aufrufe = []

    def runde(paare, efforts, nr, flag):
        aufrufe.extend(paare)
        c, m = paare[0]
        return [dict(cli=c, model=m, adapter_exit=0, returncode=0,
                     raw_output="VERDIKT: GO\n", error="")]

    befunde = [finding(TEXT if erste_bremse else "429: insufficient credits"),
               finding(TEXT if zweite_bremse else "429: insufficient credits",
                       cli=zweiter[0], model=zweiter[1])]
    # Echte 6a-Reserve traegt den gemeinsamen Schluessel, dessen Konto-Glied
    # die Ersatzkette bei einer neuen Bremse aktualisiert.
    reserve = pr.sortiere([dict(cli=c, model=m, familie=gc.familie(m), konto=gc.konto(m, cli=c))
                           for c, m in (ersatz, frei)], kategorie={})
    neu, _, _ = gc._ersatz_kette("claude", [A, zweiter], [None, None],
        befunde, reserve, runde, SimpleNamespace(pruef_art="smoke"), melder=lambda t: None)
    assert aufrufe[0] == frei
    if gleiches_konto or not zweite_bremse:
        assert aufrufe == [frei]  # Das zugleich leere Konto bleibt hart gesperrt.
    else:
        assert aufrufe == [frei, ersatz]
        assert all(f["verdict"] == "GO" for f in neu)


def merke(pfad, *befunde, jetzt=1000):
    meldungen = []
    retour = gc._merke_kontingent_sperren(list(befunde), pfad=str(pfad),
                                        jetzt=jetzt, melder=meldungen.append)
    return pr.lies_sperren(str(pfad), jetzt=jetzt), meldungen, retour


@pytest.mark.parametrize("lage", ["benutzt", "ausschluss", "stand_und_bremse"])
def test_bau_rechnet_bremse_nicht_als_leeres_kontingent(welt, monkeypatch, lage):
    """Bremse darf weder die Leer-Konto-Aussage noch die Rueckkehrzeit liefern."""
    # Feste Uhr: der echte Leer-Stand kehrt nach 10 Minuten zurueck,
    # die davon unabhaengige Bremse nach 30 Minuten (V3).
    jetzt = 2000000000
    monkeypatch.setattr(pr.time, "time", lambda: jetzt)
    gc._merke_kontingent_sperren([finding()], melder=lambda t: None)
    reset = ks.merker_zeit(jetzt + 600)

    def kandidaten(rolle, **kw):
        # 4b-Vertrag prognostiziert jedes sonst geeignete leere Konto.
        # Fuer die reine Brems-Probe kein zusaetzliches leeres B vortaeuschen;
        # A bleibt benutzt/ausgeschlossen. Echte Leer-Zeit prueft der dritte Fall.
        paare = [A] if lage == "stand_und_bremse" else []
        kw["statistik"]["kontingent_leer"] = [
            (c, m, gc.familie(m), reset) for c, m in paare]
        return [] if lage == "stand_und_bremse" else [
            dict(cli=A[0], model=A[1], konto="commandcode", familie=gc.familie(A[1]),
                 rang_gesperrt=1, rang_sperre=1)]  # 6a: Bremse als wirksamer Rang

    monkeypatch.setattr(es, "kandidaten", kandidaten)
    info, meldungen = {}, []
    kw = dict(benutzt={A}) if lage == "benutzt" else dict(
        ausschluss=(build.AUSSCHLUSS_ART_KONTO, *A)) if lage == "ausschluss" else {}
    assert build._waehle_bau_modell(wahl_info=info, melder=meldungen.append, **kw) is None
    if lage == "stand_und_bremse":
        # Der echte Leer-Stand bleibt massgeblich; die Bremse ist keine Zeitquelle.
        assert info == {"kontingent_bis": ks.bis_kurz(reset)}
    else:
        assert "kontingent_bis" not in info
        assert not any("Rückkehr" in m for m in meldungen)


@pytest.mark.parametrize("zwischen", [None, "leer", "stoerung"])
def test_folge_bauer_erfaehrt_bremse_statt_leer(welt, monkeypatch, capsys, zwischen):
    """Echte Weiterzieh-Schleife bis Prompt, Abschluss und Akten-Vermerk."""
    import befunde
    prompts, akten = [], []
    paare = [A, B] if zwischen is None else [A, B, C]

    def kandidaten(rolle, **kw):
        return pr.sortiere([dict(cli=c, model=m, konto=gc.konto(m, cli=c), familie=gc.familie(m))
                            for c, m in paare], gesperrt=pr.lies_sperren())

    def adapter(cli, model, prompt_file, *a, **kw):
        prompts.append(Path(prompt_file).read_text(encoding="utf-8"))
        if len(prompts) == 1:
            return finding(cli=cli, model=model)
        if len(prompts) == 2 and zwischen is not None:
            if zwischen == "leer":
                return finding("429: insufficient credits", cli=cli, model=model)
            return finding("Upstream model provider is temporarily unavailable",
                           cli=cli, model=model,
                           abbruch_grund="opencode_strukturierter_fehler")
        # Ein lokaler Fehler schreibt die Ausfall-Akte mit Vorgaenger-Vermerk;
        # eine leere Quittung wuerde diese Akte gar nicht anlegen (V4).
        return finding("tool crashed", cli=cli, model=model,
                       strukturierter_fehler_art="local", abbruch_grund="local_error")

    monkeypatch.setattr(es, "kandidaten", kandidaten)
    monkeypatch.setattr(build, "run_adapter", adapter)
    monkeypatch.setattr(build, "_bau_vorlauf", lambda args: (None, "Auftrag", str(welt)))
    monkeypatch.setattr(build, "_kern_waechter_anlegen", lambda *a: None)
    monkeypatch.setattr(build, "_git_stand", lambda *a: None)
    monkeypatch.setattr(build, "_git_pfade", lambda *a: [])
    monkeypatch.setattr(build, "_arbeitsbaum_hat_geschrieben", lambda *a: ("leer", ""))
    monkeypatch.setattr(befunde, "fuege_ausfall", lambda **kw: akten.append(kw))
    build._bau_mit_weiterziehen(SimpleNamespace(modellwahl="bauer", timeout=5,
        effort=None), None, None)
    assert len(prompts) == len(paare)
    folge = prompts[1].lower()
    assert "bremse" in folge or "gebremst" in folge
    assert "leeren konto" not in folge and "leerem konto" not in folge
    abschluss = capsys.readouterr().err.splitlines()[-1].lower()
    assert "bremse" in abschluss or "gebremst" in abschluss
    vermerke = str(akten[1:]).lower()
    assert "bremse" in vermerke or "gebremst" in vermerke
    if zwischen != "leer":
        assert "leerem konto" not in abschluss and "leerem konto" not in vermerke
    else:
        assert "leerem konto" in abschluss
    if zwischen == "stoerung":
        assert "stoerung" in abschluss and "stoerung" in prompts[-1].lower()


def test_erstwahl_meldet_bremse_auch_ohne_stand_ausschluss(welt, monkeypatch, capsys):
    gc._merke_kontingent_sperren([finding()], melder=lambda t: None)
    monkeypatch.setattr(es, "kandidaten", lambda *a, **kw: [
        dict(cli=A[0], model=A[1], konto="commandcode", familie=gc.familie(A[1]), rang_gesperrt=1)])
    assert gp.erstwahl("bauer", {"stationen": {"bauer": {"erstwahl": True}}}) == A
    text = capsys.readouterr().err.lower()
    assert "gebremst" in text and "letzter ausweg" in text


@pytest.mark.parametrize("weg", ["erstwahl", "smoke"])
def test_bremse_verlaengert_keine_kontingent_rueckkehrzeit(welt, monkeypatch, weg):
    """Stand bleibt Zeitquelle, wenn derselbe Zugang nur gebremst ist.

    Naechster Test: test_smoke_rueckkehr_nimmt_spaetere_sperre prueft echte
    Leer-Sperren, nicht den faelschlich als Leer-Sperre verrechneten Bremsgrund.
    """
    jetzt = 2000000000

    class Uhr(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromtimestamp(jetzt, tz)

    monkeypatch.setattr(ks, "datetime", Uhr)
    monkeypatch.setattr(pr.time, "time", lambda: jetzt)
    gc._merke_kontingent_sperren([finding(cli=B[0], model=B[1])],
                                melder=lambda t: None)
    reset = ks.merker_zeit(jetzt + 600)
    bremse = ks.merker_zeit(jetzt + 1800)
    stand = dict(lesbar=True, hinweis="", konten=[], kurze_fenster=[], anbieter=[
        dict(anbieter="ChatGPT/Codex", fenster="Woche", prozent=100,
             stand=ks.merker_zeit(jetzt).isoformat(), reset=reset.isoformat())])
    monkeypatch.setattr(ks, "stand_wert", lambda stand_arg: stand)
    if weg == "erstwahl":
        def kandidaten(rolle, **kw):
            wert = ks.bewerte(stand, *B, "openai")
            assert wert["status"] == "leer"
            kw["statistik"]["kontingent_leer"] = [
                (*B, gc.familie(B[1]), ks.zeitpunkt(wert))]
            return []

        monkeypatch.setattr(es, "kandidaten", kandidaten)
        with pytest.raises(gp.ErstwahlKontingentLeer) as exc:
            gp.erstwahl("bauer", {"stationen": {"bauer": {"erstwahl": True}}})
        text = str(exc.value)
        assert ks.bis_kurz(reset) in text
        assert ks.bis_kurz(bremse) not in text
    else:
        statistik = {}
        assert gc.kandidaten_pruefer("claude", kandidaten_fn=lambda: [
            dict(cli=B[0], model=B[1])], pruef_art="smoke",
            statistik=statistik, melder=lambda t: None) == []
        assert gc._nicht_pruefbar_ausschluss(statistik, 1) == ks.bis_kurz(reset)
        assert ks.bis_kurz(reset) in statistik["ausgeschlossen"][0][2]
        assert ks.bis_kurz(bremse) not in statistik["ausgeschlossen"][0][2]


def test_bremse_stellt_konto_30_minuten_zurueck(tmp_path, monkeypatch):
    import importlib
    monkeypatch.syspath_prepend(str(Path(build.__file__).parent / "bench" / "pruefreihe2"))
    pb = importlib.import_module("pruefgut_bau")
    formen = [(TEXT, "opencode", "opencode_strukturierter_fehler"),
              ('commandcode API error (400): {"message":"' + TEXT +
               '","type":"invalid_request_error","code":"BAD_REQUEST"}',
               "pi", "pi_assistant_error"),
              (TEXT, "pi", "pi_assistant_error")]
    for i, (text, cli, grund) in enumerate(formen):
        f = finding(text, cli=cli, abbruch_grund=grund)
        pfad = tmp_path / (str(i) + ".json")
        sperren, meldungen, retour = merke(pfad, f)
        assert sperren["commandcode"]["bis"] == 2800
        assert sperren["commandcode"]["grund"] == pr.GRUND_BREMSE
        assert "fenster_ende" not in sperren["commandcode"]
        assert "ausfall_art" not in f and retour == []
        assert any("gebremst" in m for m in meldungen)
        assert pr.lies_sperren(str(pfad), jetzt=2800) == {}
        # Derselbe echte Befund muss auch am Bench-Schreibweg kurz bremsen.
        bench_pfad = tmp_path / ("bench%d.json" % i)
        monkeypatch.setenv(pr.SPEICHER_ENV, str(bench_pfad))
        monkeypatch.setattr(pr.time, "time", lambda: 1000)
        meldung = pb.sperre_konto_bei_kontingent(dict(cli=cli, model=A[1]), f)
        sperre = pr.lies_sperren(str(bench_pfad), jetzt=1000)["commandcode"]
        assert sperre["grund"] == pr.GRUND_BREMSE and sperre["bis"] == 2800
        assert "gebremst" in meldung and "leer" not in meldung


def test_leeres_konto_und_laengere_sperre_gehen_vor(tmp_path):
    # #6084 W-MW-12c: normale Limit-Merker ohne Ersatzzeit, Bremse verliert.
    for i, umgekehrt in enumerate((False, True)):
        leer = finding("429: insufficient credits")
        befunde = [leer, finding()] if umgekehrt else [finding(), leer]
        sperren, _, retour = merke(tmp_path / (str(i) + ".json"), *befunde)
        assert sperren["commandcode"]["bis"] is None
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
    assert sperren["commandcode"]["bis"] is None
    assert sperren["commandcode"]["grund"] == "kontingent_erschoepft"
    # Beide Quellen zaehlen: Endbefund und abgeloester Fehlversuch.
    for i, (ende, alt) in enumerate((
            ([finding()], [finding("429: insufficient credits")]),
            ([finding("429: insufficient credits")], [finding()]))):
        pfad = str(tmp_path / ("verworfen%d.json" % i))
        gc._merke_kontingent_sperren(ende, verworfen=alt, pfad=pfad,
                                    jetzt=1000, melder=lambda t: None)
        assert pr.lies_sperren(pfad, jetzt=1000)["commandcode"]["grund"] == "kontingent_erschoepft"
        assert pr.lies_sperren(pfad, jetzt=1000)["commandcode"]["bis"] is None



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
            pr.sortiere([dict(cli=c, model=m, familie=gc.familie(m), konto=gc.konto(m, cli=c))
                         for c, m in reserve], kategorie={}),
            runde, SimpleNamespace(pruef_art="smoke"),
            melder=meldungen.append)
        return neu, aufrufe, meldungen
    assert lauf([A2, B])[1] == [B]
    neu, aufrufe, meldungen = lauf([A, C, A2])
    assert aufrufe == [A2] and neu[0]["verdict"] == "GO"
    assert any("gebremst" in m for m in meldungen)
    assert lauf([A2], finding("429: insufficient credits"))[1] == []
    gc._merke_kontingent_sperren([finding()], melder=lambda t: None)
    assert lauf([A2], finding("429: insufficient credits", cli=B[0], model=B[1]))[1] == [A2]
    # Erschoepfte Kette: Lauf-Bremse auch in Bilanz nicht als Kontingent melden.
    bilanz, meldungen = [], []
    gc._ersatz_kette("claude", [A], [None], [finding()], [],
        lambda *a: pytest.fail("ohne Reserve kein CLI-Aufruf"),
        SimpleNamespace(pruef_art="audit"), bilanz_out=bilanz,
        melder=meldungen.append)
    assert len(bilanz) == 1
    assert "Bremse" in bilanz[0]["grund"]
    assert "Kontingent" not in bilanz[0]["grund"]


def test_smoke_schliesst_gebremstes_konto_nicht_aus(welt):
    gc._merke_kontingent_sperren([finding()], melder=lambda t: None)
    statistik = {}
    pool = gc.kandidaten_pruefer("claude", kandidaten_fn=lambda: [dict(cli=A[0], model=A[1])],
        pruef_art="smoke", kontingent=False, statistik=statistik, melder=lambda t: None)
    assert [p["model"] for p in pool] == [A[1]]
    # #6084 W-MW-12c: Merker erzeugen keinen gemessenen Ausschluss.
    assert statistik["kontingent_leer"] == []
    assert gc._nicht_pruefbar_nach_lauf([finding()]) is None
    assert gc.exit_verdict([finding()], []) == gc.EX_RUN_ERROR


def test_bau_und_erstwahl_nehmen_gebremstes_konto_als_letzten_ausweg(welt, monkeypatch, capsys):
    gc._merke_kontingent_sperren([finding()], melder=lambda t: None)
    pool = [dict(cli=A2[0], model=A2[1], konto="commandcode", familie=gc.familie(A2[1]),
                 rang_gesperrt=1, rang_sperre=1)]  # 6a: Kandidatenvertrag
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
    pool.append(dict(cli=B[0], model=B[1], konto="openai", familie=gc.familie(B[1]), rang_gesperrt=0))
    assert build._waehle_bau_modell(melder=lambda t: None) == B
    assert gp.erstwahl("bauer", profil) == B
    pool.pop()
    pr.merke_sperre("commandcode", grund="kontingent_erschoepft", dauer_s=10800)
    # #6084 W-MW-12c: auch ein Leer-Merker ist nur letzter Ausweg.
    assert build._waehle_bau_modell(melder=lambda t: None) == A2
    assert gp.erstwahl("bauer", profil) == A2


def test_zitat_im_modelltext_bremst_nicht(tmp_path):
    faelle = [finding("", raw_output=TEXT, note=TEXT),
              finding(TEXT, strukturierter_fehler_art="local"),
              finding(TEXT, adapter_exit=0, returncode=0),
              finding(TEXT, adapter_exit=gc._ADAPTER_EXIT_SECRET)]
    for i, f in enumerate(faelle):
        sperren, meldungen, retour = merke(tmp_path / (str(i) + ".json"), f)
        assert sperren == {} and meldungen == [] and retour == []


@pytest.mark.parametrize("pruef_art", ["plan", "audit"])
def test_ersatzkette_versucht_gemerktes_leeres_konto_weiter(welt, pruef_art):
    """RED: vorab gemerktes Leer-Konto wird als Ersatz hart ausgeschlossen."""
    pr.merke_sperre("commandcode", grund="kontingent_erschoepft")
    aufrufe = []

    def runde(paare, efforts, nr, flag):
        aufrufe.extend(paare)
        c, m = paare[0]
        return [dict(cli=c, model=m, adapter_exit=0, returncode=0,
                     raw_output="VERDIKT: GO\n", error="")]

    reserve = gc.kandidaten_pruefer("claude", kandidaten_fn=lambda: [
        dict(cli=A2[0], model=A2[1])], kontingent=False,
        pruef_art=pruef_art, melder=lambda t: None)
    neu, _, _ = gc._ersatz_kette("claude", [B, C], [None, None],
        [finding("429: insufficient credits", cli=B[0], model=B[1]),
         dict(cli=C[0], model=C[1], adapter_exit=0, returncode=0, verdict="GO")],
        reserve, runde, SimpleNamespace(pruef_art=pruef_art), melder=lambda t: None)
    assert aufrufe == [A2]
    assert len(neu) == 2 and all(f["verdict"] == "GO" for f in neu)
    assert gc.familie(neu[0]["model"]) != gc.familie(neu[1]["model"])


@pytest.mark.parametrize("schreibbar", [True, False])
@pytest.mark.parametrize("adapter_exit", [0, 1])
def test_bau_zieht_nach_bremse_anderes_modell_desselben_kontos(
        welt, monkeypatch, capsys, schreibbar, adapter_exit):
    """RED: echte Bau-Schleife sperrt gebremstes Konto; frei muss davor bleiben.

    Nur Systemgrenzen ersetzt: Adapter, Git, Ziel-Vorlauf und Akten-Schreiber.
    Jeder Kandidat bremst: zugleich Beweis des endlichen Pools ohne Wartezeit.
    """
    import befunde
    aufrufe = []

    def kandidaten(rolle, **kw):
        return pr.sortiere([dict(cli=c, model=m, konto=gc.konto(m, cli=c), familie=gc.familie(m))
                            for c, m in (A, A2, B)], rolle=rolle,
                           gesperrt=kw["_sperren"])  # 6a: auch ungeschriebene Lauf-Bremse

    def adapter(cli, model, *a, **kw):
        aufrufe.append((cli, model))
        return finding(cli=cli, model=model, adapter_exit=adapter_exit)

    monkeypatch.setattr(es, "kandidaten", kandidaten)
    monkeypatch.setattr(build, "run_adapter", adapter)
    monkeypatch.setattr(build, "_bau_vorlauf", lambda args: (None, "Auftrag", str(welt)))
    monkeypatch.setattr(build, "_kern_waechter_anlegen", lambda *a: None)
    monkeypatch.setattr(build, "_git_stand", lambda *a: None)
    monkeypatch.setattr(befunde, "fuege_ausfall", lambda **kw: 0)
    if not schreibbar:
        def unbeschreibbar(konto, **kw):
            kw["melder"]("WARNUNG: Test-Merker nicht schreibbar")
            return False, None
        monkeypatch.setattr(pr, "merke_sperre", unbeschreibbar)
    leer, benutzt = set(), set()
    code = build._weiterzieh_zuege(SimpleNamespace(modellwahl="bauer", timeout=5,
        effort=None), None, None, leer, benutzt, build._Vorgaenger())
    assert aufrufe == [A, B, A2]
    assert code == build.EX_RUN_ERROR and benutzt == {A, B, A2} and leer == set()
    text = capsys.readouterr().err
    assert "gleichzeitig gebremst" in text
    assert "Konto commandcode leer" not in text
    assert "In diesem Aufruf leer gemeldete Konten" not in text


def test_kurzer_rest_einer_leer_sperre_bleibt_leer(welt):
    """RED: Bremse weicht gueltige Leer-Sperre mit <30 Minuten Rest auf."""
    pfad = str(welt / "rest.json")
    pr.merke_sperre("commandcode", grund="kontingent_erschoepft", dauer_s=600,
                    jetzt=1000, pfad=pfad)
    gc._merke_kontingent_sperren([finding()], jetzt=1001, pfad=pfad,
                                melder=lambda t: None)
    sperre = pr.lies_sperren(pfad, jetzt=1001)["commandcode"]
    assert sperre["grund"] == "kontingent_erschoepft"
    assert sperre["bis"] >= 1600
    assert pr.nur_gebremste_konten({"commandcode": sperre}) == set()
    # Erst nach Ablauf darf der alte Grund durch eine Bremse ersetzt werden.
    gc._merke_kontingent_sperren([finding()], jetzt=sperre["bis"] + 1, pfad=pfad,
                                melder=lambda t: None)
    assert pr.nur_gebremste_konten(pr.lies_sperren(
        pfad, jetzt=sperre["bis"] + 1)) == {"commandcode"}


def test_gebremstes_konto_steht_zwischen_frei_und_leer(welt, monkeypatch, capsys):
    """RED: Rang/Reihum heben leer vor gebremst; Dedupe verliert den Zugang.

    Echte Sortierung, Prueferwahl, Bau-Dedupe, Graph-Erstwahl und Pruefgutwahl.
    """
    import importlib
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(build.__file__).parent / "bench" / "pruefreihe2"))
    pb = importlib.import_module("pruefgut_bau")
    pr.merke_sperre("openai", grund="kontingent_erschoepft")
    gc._merke_kontingent_sperren([finding()], melder=lambda t: None)
    paare = [B, A, C]
    kategorie = {p: dict(rang=3-i) for i, p in enumerate(paare)}
    monkeypatch.setattr(pr, "_kategorie_quelle", lambda: kategorie)
    roh = [dict(cli=c, model=m, konto=gc.konto(m, cli=c), familie=gc.familie(m))
           for c, m in paare]
    geordnet = pr.sortiere(roh, gesperrt=pr.lies_sperren())
    assert [k["model"] for k in geordnet] == [C[1], A[1], B[1]]
    zuletzt = [pr.schluessel(*C), pr.schluessel(*A)]
    pool = gc.kandidaten_pruefer("claude", kandidaten_fn=lambda: roh,
        zuletzt=zuletzt, kontingent=False, melder=lambda t: None)
    assert [k["model"] for k in pool] == [C[1], A[1], B[1]]
    # Gleiche Basis auf leerem und gebremstem Zugang: Dedupe muss Bremse behalten.
    karte = {p: dict(freigabe={"bau"}, basismodell="gleiche-basis") for p in (A, B)}
    monkeypatch.setattr(build, "_bau_karte", lambda *a, **kw: karte)
    hinweise = []
    graph_pool = es.kandidaten("prozess", kandidaten_fn=lambda: roh,
                               kontingent=False, melder=hinweise.append)
    assert [k["model"] for k in graph_pool] == [C[1], A[1], B[1]]
    assert any("commandcode (gebremst)" in t and "openai (Kontingent-Sperre)" in t
               for t in hinweise)
    monkeypatch.setattr(es, "kandidaten", lambda *a, **kw: [
        k for k in geordnet if k["model"] != C[1]])
    assert build._waehle_bau_modell(melder=lambda t: None) == A
    assert gp.erstwahl("bauer", {"stationen": {"bauer": {"erstwahl": True}}}) == A
    monkeypatch.setattr(pb, "h4b_frei", lambda k: True)
    assert pb.modell_aus_rotation("test-6187")["model"] == A[1]
    assert "gebremst" in capsys.readouterr().err
    # Auch ein zuletzt gezogenes freies Modell bleibt vor der unbenutzten Bremse.
    monkeypatch.setattr(es, "kandidaten", lambda *a, **kw: geordnet)
    pr.merke("test-6187", [C])
    assert pb.modell_aus_rotation("test-6187")["model"] == C[1]
    monkeypatch.setattr(es, "kandidaten", lambda *a, **kw: [
        k for k in geordnet if k["model"] == B[1]])
    # #6084 W-MW-12c: kein Ausschluss allein wegen eines Merkers.
    assert pb.modell_aus_rotation("test-6187")["model"] == B[1]
