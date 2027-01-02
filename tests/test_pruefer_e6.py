"""E6: echte Akten/Rotation, gestellte Uhr, keine Modell- oder Netz-Aufrufe."""

import json
from types import SimpleNamespace

import pytest

import ausfall_beleg
import befunde
import build
import gegencheck as gc
import pruefer_rotation as pr


def finding(reset="Resets in 11hr 9min"):
    text = "Go usage limit exceeded. " + reset
    kanal = 'level=ERROR providerID=opencode-go error.error="' + text + '"'
    return dict(cli="opencode", model="opencode-go/gpt-luna", adapter_exit=1,
                returncode=1, verdict=None, abbruch_grund="kontingent_erschoepft",
                abbruch_beleg=kanal, stderr_tail=kanal, raw_output="",
                strukturierter_fehler_text=text, strukturierter_fehler_art="provider")


@pytest.fixture
def akten(tmp_path, monkeypatch):
    haupt = tmp_path / "MEMO_Pruefer-Ausfaelle.md"
    haupt.write_text("## Die Reihe\n\n| Datum | Set | Modell | Bild | Ausfallgrund |\n"
                     "|---|---|---|---|---|\n", encoding="utf-8")
    monkeypatch.setattr(befunde, "REPO", tmp_path)
    monkeypatch.setattr(befunde, "AUSFALL", haupt)
    monkeypatch.setenv(pr.SPEICHER_ENV, str(tmp_path / "rotation.json"))
    return lambda: "\n".join(z for _, _, z in befunde.ausfall_reihe())


def test_limit_rohtext_konto_fenster_akte_und_s5(tmp_path, akten):
    f = finding()
    pfad = str(tmp_path / "rotation.json")
    meldungen = gc._merke_kontingent_sperren([f], pfad=pfad, jetzt=1000,
                                             melder=lambda _: None)
    gc._ausfall_akten([f], set_id="ticket-3297", lauf_id="e6-limit")
    zeile = akten()
    assert "Go usage limit exceeded" in zeile
    assert "Klasse: Limit" in zeile and "Treffer: usage limit" in zeile
    assert "Konto: opencode-go" in zeile
    assert "Fenster-Ende: " + gc._iso_kurz(1000 + 11 * 3600 + 9 * 60) in zeile
    assert len(meldungen) == 1 and "Quelle: Anbieter-Text" in meldungen[0]
    ok = dict(adapter_exit=0, returncode=0, verdict="GO")
    fehler = dict(adapter_exit=1, returncode=1, verdict=None)
    assert gc.ausfall_statistik([f, ok, fehler]) == {
        "limit_ausfaelle": 1, "s5_zaehler": 1, "s5_nenner": 2, "ausfallanteil": .5}


@pytest.mark.parametrize("text,klasse,treffer", [
    ("FileNotFoundError: missing report.json", "IO", "FileNotFoundError"),
    ("authentication failed (synthetische Probe, kein belegtes Muster)", "sonstiges", "keiner"),
    ("usage limit exceeded, nur lokal zitiert", "sonstiges", "keiner"),
])
def test_klassen_akten_und_wechsel_bleibt(text, klasse, treffer, akten):
    f = dict(adapter_exit=1, returncode=1, stderr_tail=text,
             model="fixture-model", cli="opencode")
    vorher = gc.ist_wechsel_fall(f)
    gc._ausfall_akten([f], set_id="ticket-3297", lauf_id="klasse")
    assert text in akten()
    assert "Klasse: " + klasse in akten() and "Treffer: " + treffer in akten()
    assert "Anmeldung: Muster fehlt" in akten()
    assert gc.ist_wechsel_fall(f) == vorher
    assert gc.ausfall_statistik([f]) == {
        "limit_ausfaelle": 0, "s5_zaehler": 1, "s5_nenner": 1, "ausfallanteil": 1}


@pytest.mark.parametrize("geheim", ["Bearer DUMMY_TOKEN", "sk-DUMMY-ONLY",
                                    "key=DUMMY_KEY", "token=DUMMY_TOKEN",
                                    "authorization: DUMMY_AUTH"])
def test_schwaerzung_ganze_zeile_vor_schnitt(geheim, akten):
    text = "sicher vorher\nGeheimzeile " + geheim + "\nsichere Ursache"
    befunde.fuege_ausfall("2026-12-01", "ticket-3297", "fixture", "?", "gedeutet",
                          rohtext=text, klasse="sonstiges")
    geschrieben = akten()
    assert geheim not in geschrieben and "Geheimzeile" not in geschrieben
    assert "[geschwärzt]" in geschrieben and "sichere Ursache" in geschrieben


def test_rohtext_ende_500_und_hinweise_weg(akten):
    text = "[S1-1] ignorieren\nHINWEIS (S1-1) ignorieren\n" + "x" * 600 + "Ursache"
    befunde.fuege_ausfall("2026-12-01", "ticket-3297", "fixture", "?", "gedeutet",
                          rohtext=text, klasse="sonstiges")
    assert "S1-1" not in akten() and "gedeutet" not in akten()
    assert "gekürzt, 607 Zeichen" in akten()
    assert "x" * 493 + "Ursache" in akten() and "x" * 494 not in akten()
    assert gc.STDERR_GRUND_MAX == ausfall_beleg.STDERR_GRUND_MAX == 500


def test_secret_vor_schnitt_nicht_am_tokenanfang_abgeschnitten(akten):
    # Der Schnitt wuerde das Erkennungswort abwerfen. Erst schwaerzen!
    text = "Bearer " + "DUMMY" * 200 + "\nEndursache"
    befunde.fuege_ausfall("2026-12-01", "ticket-3297", "fixture", "?", "g",
                          rohtext=text, klasse="sonstiges")
    assert "DUMMY" not in akten() and "[geschwärzt]" in akten()


@pytest.mark.parametrize("tage", [
    pytest.param([12, 11, 10, 9], id="relativ"),
    pytest.param([12, 12, 12, 12], id="unveraendert"),
    pytest.param([12, 11, 10, 9, 12], id="wieder-12-days"),
])
def test_12_tage_ueber_mehrere_zurueckstellungen_eine_meldung(tmp_path, monkeypatch, tage):
    pfad = str(tmp_path / "rotation.json")
    uhr = [1000.0]
    monkeypatch.setattr(pr.time, "time", lambda: uhr[0])
    meldungen, logs = [], []
    schluessel = None
    for tag, resttage in enumerate(tage):
        # #6084 W-MW-12c: Meldedoppel-Zeitraum ist keine Sperr-Obergrenze.
        uhr[0] = 1000 + tag * 86400
        # Der echte Reihum-Nachtrag darf abgelaufene Sperren nicht mitsamt
        # Anbieter-Fenster/Meldeschluessel entsorgen.
        assert pr.merke("fixture", [("opencode", "fixture")], pfad=pfad)
        f = finding("Resets in %d days" % resttage)
        meldungen += gc._merke_kontingent_sperren([f], pfad=pfad, melder=logs.append)
        roh = json.loads((tmp_path / "rotation.json").read_text(encoding="utf-8"))
        assert roh["gesperrt"]["opencode-go"]["fenster_ende"] == 1000 + 12 * 86400
        if tag == 0:
            schluessel = roh["gesperrt"]["opencode-go"]["gemeldet"]
            assert schluessel
        assert roh["gesperrt"]["opencode-go"]["gemeldet"] == schluessel
        assert pr.lies_sperren(pfad)["opencode-go"]["bis"] == uhr[0] + resttage * 86400
    assert len(meldungen) == 1
    assert sum("steht hinten" in z for z in logs) == len(tage) - 1


def test_frueheres_ende_und_abgelaufenes_ende_neue_meldung(tmp_path):
    pfad = str(tmp_path / "rotation.json")
    def lauf(text, zeit):
        return gc._merke_kontingent_sperren([finding(text)], pfad=pfad,
                                            jetzt=zeit, melder=lambda _: None)
    assert len(lauf("Resets in 12 days", 1000)) == 1
    assert len(lauf("Resets in 2 days", 1000 + 86400)) == 1
    assert lauf("Resets in 2 days", 1000 + 86400) == []
    assert len(lauf("Resets in 2 days", 1000 + 3 * 86400)) == 1


def test_toleranz_ein_tag_frueher_aendert_schluessel_nicht(tmp_path):
    pfad = str(tmp_path / "rotation.json")
    gc._merke_kontingent_sperren([finding("Resets in 12 days")], pfad=pfad,
                                 jetzt=1000, melder=lambda _: None)
    assert gc._merke_kontingent_sperren([finding("Resets in 11 days")], pfad=pfad,
                                        jetzt=1000, melder=lambda _: None) == []


def test_unbekannt_acht_mal_3h_nur_einmal_pro_24h(tmp_path, monkeypatch):
    pfad = str(tmp_path / "rotation.json")
    uhr = [1000.0]
    monkeypatch.setattr(pr.time, "time", lambda: uhr[0])
    meldungen = []
    for versuch in range(8):
        # #6084 W-MW-12c: Test-Abstand, keine Betriebs-Frist.
        uhr[0] = 1000 + versuch * 3 * 3600
        pr.merke("fixture", [("opencode", "fixture")], pfad=pfad)
        meldungen += gc._merke_kontingent_sperren([finding("")], pfad=pfad,
                                                  melder=lambda _: None)
        assert pr.lies_sperren(pfad)["opencode-go"]["fenster_ende"] == "unbekannt"
        assert pr.lies_sperren(pfad)["opencode-go"]["bis"] is None
    assert len(meldungen) == 1 and "Fenster-Ende unbekannt" in meldungen[0]
    uhr[0] = 1000 + pr.MELDE_ZEITRAUM_S
    assert len(gc._merke_kontingent_sperren([finding("")], pfad=pfad,
                                            melder=lambda _: None)) == 1


def test_limit_sortiert_hinten_nie_gestrichen(tmp_path):
    pfad = str(tmp_path / "rotation.json")
    f = finding()
    wechsel = gc.ist_wechsel_fall(f)
    gc._merke_kontingent_sperren([f], pfad=pfad, jetzt=1000, melder=lambda _: None)
    kandidaten = [dict(cli="opencode", model="a", konto="opencode-go"),
                  dict(cli="opencode", model="b", konto="anderes-konto")]
    sortiert = pr.sortiere(kandidaten, gesperrt=pr.lies_sperren(pfad, jetzt=1000), kategorie={})
    assert [k["model"] for k in sortiert] == ["b", "a"]
    assert gc.ist_wechsel_fall(f) == wechsel and wechsel[0]


def test_build_schreibt_rohtext_statt_raw_laenge(akten):
    f = finding()
    f["raw_output"] = "keine Fehlerquelle"
    build._merke_bau_kontingent(f)
    build._zaehle_stillen_ausfall(f, SimpleNamespace(model=f["model"]),
                                 "ticket-3297", "gedeutet")
    assert "Go usage limit exceeded" in akten() and "raw:" not in akten()
    assert "Klasse: Limit" in akten() and "Konto: opencode-go" in akten()


def test_limit_keine_qualitaets_score_anfrage(monkeypatch):
    def unerlaubt(*a, **kw):
        pytest.fail("Limit darf nicht in Qualitaets-Score gehen")
    monkeypatch.setattr(gc.spuren_backend, "huellen_zu_pruefung", unerlaubt)
    gc._urteil_anhaengen_mit([finding()], [], "fixture")


@pytest.mark.parametrize("meta_tail", [None, "FileNotFoundError: raw provider stderr"])
def test_build_adapter_transporiert_rohtext(monkeypatch, tmp_path, meta_tail):
    meta = dict(returncode=1, strukturierter_fehler_text="provider detail",
                strukturierter_fehler_art="provider", strukturierter_fehler=True)
    if meta_tail is not None:
        meta["stderr_tail"] = meta_tail
    huelle = json.dumps(dict(meta=meta, raw_output=""))
    # Nur die Fremdprozess-Grenze ersetzt, Envelope-Parser bleibt echt.
    monkeypatch.setattr(build.adapter_puls, "warte_beobachtet",
                        lambda *a, **kw: (1, huelle, "outer raw stderr"))
    res = build.run_adapter("opencode", "fixture/model", tmp_path / "unused.md", 0)
    assert res["stderr_tail"] == (meta_tail or "outer raw stderr")
    assert res["strukturierter_fehler_text"] == "provider detail"


def test_stunden_toleranz_eine_stunde_und_strikt_mehr(tmp_path):
    pfad = str(tmp_path / "rotation.json")
    def lauf(reset):
        return gc._merke_kontingent_sperren([finding(reset)], pfad=pfad,
                                            jetzt=1000, melder=lambda _: None)
    assert len(lauf("Resets in 11hr 9min")) == 1
    assert lauf("Resets in 10hr 9min") == []
    assert len(lauf("Resets in 10hr 8min")) == 1
