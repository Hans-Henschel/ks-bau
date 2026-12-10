"""W3-E1 (#1506): `scripts/langfuse_modell_bericht.py` — HTTP komplett gefaelscht.

Kein Netz, kein echter Schluessel: `spuren_backend._anfrage` wird ersetzt.
"""
import json
import sys
from datetime import date, datetime
from pathlib import Path

import pytest
from scipy.stats import binomtest

_WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_WURZEL / "scripts"))

import langfuse_modell_bericht as mb  # noqa: E402
import spuren_backend as sb  # noqa: E402

HEUTE = date(2026, 11, 11)


def test_w8b_hinweise_sichtung_praezision_und_union(fake):
    hs = [huelle(i) for i in range(1, 6)]
    scores = [(mb.N_URTEIL, "GO", "o%d" % i, "2026-11-01") for i in range(1, 6)]
    scores += [(mb.N_LANDEN, True, "o1", "2026-11-01")]
    scores += [(mb.N_NACHPRUEFUNG, "uebersehen", "o%d" % i, "2026-11-02") for i in (1, 2, 3)]
    scores += [(mb.N_NACHPRUEFUNG, "unentscheidbar", "o4", "2026-11-02"),
               (mb.N_NACHPRUEFUNG, "stimmte", "o5", "2026-11-02"),
               (mb.N_SICHTUNG, "bestaetigt", "o1", "2026-11-03"),
               (mb.N_SICHTUNG, "verworfen", "o2", "2026-11-03"),
               (mb.N_UEBERSEHEN, True, "o1", "2026-11-03"),
               (mb.N_PAAR, "uebersehen", "o1", "2026-11-03")]
    fake(Fake(hs, scores))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), date(2026, 11, 30), kosten_lesen=False)
    z = b["zellen"][0]
    n = z["nachpruefung"]
    assert (n["hinweis_ungesichtet"], n["bestaetigt"], n["verworfen"], n["unentscheidbar"]) == (1, 1, 1, 1)
    assert n["praezision"] == mb.quote(1, 2)
    assert z["uebersehen"]["gesamt"]["k"] == 1
    assert z["uebersehen"]["w8b"] == 1
    t = mb.text(b)
    assert ("Landungs-Nachweis über die Änderung des geprüften Commits; enthielt der Zweig davor "
            "Änderungen, die nicht gelandet sind, gilt der Fall trotzdem als gelandet "
            "(Audit-Einwand 692657b51b58, bewusst hingenommen).") in t
    assert "nur nachgewiesene Ticket-Landungen" not in t
    for wort in ("Hinweis (ungesichtet)", "bestätigt", "verworfen", "Präzision", "unentscheidbar",
                 "Listenpreis-Gegenwert", "OpenCode = echte Betraege", "Hilfsdatei-Filter",
                 "Nachpruefer laufen ueber opencode (echte Betraege)"):
        assert wort in t


def test_w8b_nur_ungesichtet_ist_kein_fehlurteil(fake):
    fake(Fake([huelle(1)], [(mb.N_URTEIL, "GO", "o1", "2026-11-01"),
                           (mb.N_NACHPRUEFUNG, "uebersehen", "o1", "2026-11-02"),
                           (mb.N_LANDEN, True, "o1", "2026-11-01")]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), date(2026, 11, 30), kosten_lesen=False)
    z = b["zellen"][0]
    assert z["nachpruefung"]["hinweis_ungesichtet"] == 1
    assert z["nachpruefung"]["praezision"]["n"] == 0
    assert z["uebersehen"]["gesamt"]["k"] == 0


def test_w8b_invalidierte_sichtung_zaehlt_nicht_als_bestaetigt(fake):
    fake(Fake([huelle(1)], [(mb.N_URTEIL, "GO", "o1", "2026-11-01"),
                           (mb.N_NACHPRUEFUNG, "uebersehen", "o1", "2026-11-02"),
                           (mb.N_SICHTUNG, "ausstehend", "o1", "2026-11-03"),
                           (mb.N_LANDEN, True, "o1", "2026-11-01")]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), date(2026, 11, 30), kosten_lesen=False)
    z = b["zellen"][0]
    n = z["nachpruefung"]
    assert (n["hinweis_ungesichtet"], n["bestaetigt"], n["verworfen"]) == (1, 0, 0)
    assert n["praezision"]["n"] == 0
    assert z["uebersehen"]["gesamt"]["k"] == 0


def huelle(i, modell="m1", art="audit", anlass="pruefung", welle="ticket-1", start="2026-11-01T10:00:00Z",
           rolle=None, attr_rolle=None, latency=10.0, fassung=None, attr_fassung=None):
    meta = {"model": modell, "pruef_art": art, "anlass": anlass, "welle_id": welle}
    if rolle:
        meta["rolle"] = rolle
    if attr_rolle:
        meta["attributes.langsmith.metadata.rolle"] = attr_rolle
    if fassung:
        meta["prompt_fassung"] = fassung
    if attr_fassung:
        meta["attributes.langsmith.metadata.prompt_fassung"] = attr_fassung
    return {"id": "o%d" % i, "traceId": "t%d" % i, "name": sb.HUELLE_NAME, "startTime": start,
            "latency": latency, "metadata": meta}


class Fake:
    """Gefaelschte Langfuse-Antworten (observations + metrics)."""

    def __init__(self, huellen, scores=(), kosten=None, seiten=None):
        self.huellen, self.scores, self.kosten = huellen, list(scores), kosten or {}
        self.seiten, self.aufrufe = seiten, []

    def __call__(self, methode, pfad, params=None, body=None):
        assert methode == "GET", "nur lesend"
        self.aufrufe.append((pfad, params))
        if pfad.endswith("/observations"):
            if self.seiten is not None:                        # endlose Cursor-Kette
                return {"data": [], "meta": {"cursor": "weiter"}}
            return {"data": self.huellen, "meta": {}}
        assert pfad.endswith("/metrics")
        q = json.loads(params["query"])
        von, bis = q["fromTimestamp"][:10], q["toTimestamp"][:10]
        if q["view"] == "observations":
            ids = q["filters"][0]["value"]
            return {"data": [{"traceId": t, "sum_totalCost": self.kosten[t]} for t in ids if t in self.kosten]}
        feld = "stringValue" if q["view"] == "scores-categorical" else "booleanValue"
        namen = q["filters"][0]["value"]
        zeilen = []
        for (name, wert, obs, tag) in self.scores:
            kat = isinstance(wert, str)
            if name in namen and kat == (feld == "stringValue") and von <= tag < bis:
                zeilen.append({"name": name, feld: wert, "observationId": obs, "timestampDay": tag,
                               "count_count": 1})
        return {"data": zeilen}


@pytest.fixture
def fake(monkeypatch):
    def setze(f):
        monkeypatch.setattr(sb, "_anfrage", f)
        return f
    return setze


def test_zellen_bildung_modell_rolle_aufgabenart(fake):
    hs = [huelle(1, "m1", rolle="bauer", fassung="direkt"),
          huelle(2, "m1", attr_rolle="ks-pruefer", attr_fassung="attribut"),
          huelle(3, "m1"), huelle(4, "m2", art="plan")]
    fake(Fake(hs))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE)
    zellen = {(z["modell"], z["rolle"], z["aufgabenart"]): z["laeufe"] for z in b["zellen"]}
    assert zellen == {("m1", "bauer", "audit/pruefung"): 1, ("m1", "ks-pruefer", "audit/pruefung"): 1,
                      ("m1", mb.KEINE_ROLLE, "audit/pruefung"): 1, ("m2", mb.KEINE_ROLLE, "plan/pruefung"): 1}
    fassungen = {z["rolle"]: z["prompt_fassungen"] for z in b["zellen"]}
    assert fassungen["bauer"] == {"direkt": 1}
    assert fassungen["ks-pruefer"] == {"attribut": 1}
    assert fassungen[mb.KEINE_ROLLE] == {mb.KEINE_FASSUNG: 1}


def test_wilson_gegen_scipy():
    q = mb.quote(7, 40)
    ci = binomtest(7, 40).proportion_ci(confidence_level=0.95, method="wilson")
    assert (q["von"], q["bis"], q["quote"]) == (ci.low, ci.high, 7 / 40)
    assert q["zu_wenig"] is False and mb.quote(1, 29)["zu_wenig"] is True


def test_zu_wenig_faelle_und_keine_werte_im_text(fake):
    hs = [huelle(i) for i in range(1, 41)]
    scores = [("urteil_stimmt_mit_zweitpruefer", i % 2 == 0, "o%d" % i, "2026-11-02") for i in range(1, 41)]
    scores += [("fund_bestaetigt", True, "o1", "2026-11-02")]
    fake(Fake(hs, scores))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    z = b["zellen"][0]
    assert z["trefferquote"]["n"] == 1 and z["trefferquote"]["von"] is not None   # Bereich steht in JSON
    t = mb.text(b)
    assert "zu wenig Fälle (n=1)" in t                                          # n < 30: keine Quote
    assert "50 % [" in t and "n=40" in t                                        # n >= 30: Quote + Bereich
    assert "(ohne Fassung)" in t
    assert "keine Werte" in t                                                  # Erstrunden-GO fehlt ganz


def test_uebersehen_fehlt_ganz_ist_keine_werte(fake):
    fake(Fake([huelle(1)], [("pruef_urteil", "GO", "o1", "2026-11-02")]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert b["zellen"][0]["uebersehen"]["quelle_vorhanden"] is False
    assert "keine Werte" in mb.text(b)


def test_w2_w8_ueberschneidung_zaehlt_einmal_und_14_tage_fenster(fake):
    hs = [huelle(1, welle="A"), huelle(2, welle="B"), huelle(3, welle="C"), huelle(4, welle="D")]
    scores = [("pruef_urteil", "GO", "o%d" % i, "2026-11-01") for i in (1, 2, 3, 4)]
    scores += [("landen_tests_gruen", True, "o1", "2026-11-02"),   # 28 Tage vor heute -> zaehlt
               ("landen_tests_gruen", True, "o2", "2026-11-02"),
               ("landen_tests_gruen", True, "o3", "2026-11-20")]   # 10 Tage -> zu jung; D: kein Landedatum
    scores += [("fehler_uebersehen", True, "o1", "2026-11-06"),   # W2 an o1
               ("go_paar_signal", "uebersehen", "o1", "2026-11-06"),   # W8 an o1 (Ueberschneidung)
               ("go_paar_signal", "uebersehen", "o2", "2026-11-06")]   # nur W8 an o2
    fake(Fake(hs, scores))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), date(2026, 11, 30), kosten_lesen=False)
    u = b["zellen"][0]["uebersehen"]
    assert (u["nenner_go"], u["w2"], u["w8"], u["gesamt"]["k"]) == (2, 1, 2, 2)    # o1 nur einmal in der Union
    assert b["warnungen"]["go_zu_jung"] == 1 and b["warnungen"]["go_ohne_landedatum"] == 1
    assert "(W2 1 · W8 2 · W8b 0)" in mb.text(b)                                   # Quellen getrennt genannt


def test_pruef_urteil_gesamt_und_scores_ohne_huelle(fake):
    fake(Fake([huelle(1)], [("pruef_urteil", "GO", "o1", "2026-11-02"),
                            ("pruef_urteil", "NO-GO", "fremd", "2026-11-02")]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert b["pruef_urteil_gesamt"] == 2 and b["warnungen"]["ohne_huelle"] == {"pruef_urteil": 1}


def test_zeilen_limit_tagesblock_bricht_laut_ab(fake, monkeypatch):
    monkeypatch.setattr(mb, "ZEILEN_LIMIT", 2)
    scores = [("pruef_urteil", "GO", "o%d" % i, "2026-11-02") for i in range(1, 4)]   # 3 Zeilen an einem Tag
    fake(Fake([huelle(1)], scores))
    with pytest.raises(mb.BerichtFehler, match="Zeilen-Limit"):
        mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)


def test_tagesblock_teilung_sammelt_alle_zeilen(fake, monkeypatch):
    monkeypatch.setattr(mb, "ZEILEN_LIMIT", 3)
    scores = [("pruef_urteil", "GO", "o%d" % i, "2026-11-0%d" % (1 + i % 4)) for i in range(1, 7)]
    f = fake(Fake([huelle(1)], scores))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert b["pruef_urteil_gesamt"] == 6
    kategorie = [a for a in f.aufrufe if "scores-categorical" in a[1].get("query", "")]
    assert len(kategorie) > 1                                                        # Fenster wurde geteilt


def test_huellen_seitengrenze_bricht_laut_ab(fake, monkeypatch):
    monkeypatch.setattr(mb, "HUELLEN_MAX_SEITEN", 3)
    fake(Fake([], seiten=True))
    with pytest.raises(mb.BerichtFehler, match="Seiten-Grenze"):
        mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)


def test_kosten_je_spur_mittel(fake):
    fake(Fake([huelle(1), huelle(2), huelle(3)], kosten={"t1": 2.0, "t2": 4.0}))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE)
    z = b["zellen"][0]
    assert z["kosten_usd"] == 3.0 and z["kosten_n"] == 2 and z["laeufe"] == 3


def test_huelle_ausserhalb_fenster_zaehlt_nicht_als_lauf(fake):
    fake(Fake([huelle(1, start="2026-10-20T00:00:00Z"), huelle(2)]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert b["huellen_im_fenster"] == 1


def test_main_json_und_fehler_exit(fake, capsys):
    fake(Fake([huelle(1)], [("pruef_urteil", "GO", "o1", "2026-11-02")]))
    assert mb.main(["--von", "2026-11-01", "--bis", "2026-11-04", "--json", "--ohne-kosten"]) == 0
    assert json.loads(capsys.readouterr().out)["pruef_urteil_gesamt"] == 1

    def kaputt(*_a, **_k):
        raise sb.SpurenBackendFehler("Langfuse nicht erreichbar bei /x (URLError)")
    fake(kaputt)
    assert mb.main(["--von", "2026-11-01", "--bis", "2026-11-04"]) == 1
    assert "nicht erreichbar" in capsys.readouterr().err


def test_bis_ist_inklusive_tagesende_und_standardfenster(fake):
    f = fake(Fake([huelle(1)]))
    mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    q = json.loads([a for a in f.aufrufe if a[0].endswith("/metrics")][0][1]["query"])
    assert q["fromTimestamp"].startswith("2026-11-01T00:00") and q["toTimestamp"].startswith("2026-11-05T00:00")
    with pytest.raises(mb.BerichtFehler):
        mb.bericht(date(2026, 11, 5), date(2026, 11, 4), HEUTE)
    assert mb.STANDARD_FENSTER_TAGE == 28


def test_landedatum_unabhaengig_vom_berichtsende(fake):
    """GO 01.11., Bau-Huelle 05.11. traegt die Landung 06.11., Stand 30.11., Berichtsende 04.11."""
    hs = [huelle(1, welle="A", start="2026-11-01T10:00:00Z"),
          huelle(2, modell="bauer", art="unbekannt", anlass="bau", welle="A", start="2026-11-05T10:00:00Z")]
    scores = [("pruef_urteil", "GO", "o1", "2026-11-01"), ("landen_tests_gruen", True, "o2", "2026-11-06"),
              ("fehler_uebersehen", True, "o1", "2026-11-10")]
    fake(Fake(hs, scores))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), date(2026, 11, 30), kosten_lesen=False)
    z = next(z for z in b["zellen"] if z["modell"] == "m1")
    assert z["uebersehen"]["nenner_go"] == 1 and z["uebersehen"]["gesamt"]["k"] == 1
    assert b["warnungen"]["go_ohne_landedatum"] == 0


def test_fassungen_teilen_zelle_nicht_und_werden_alle_sortiert_ausgegeben(fake):
    fake(Fake([huelle(1, fassung="b"), huelle(2, attr_fassung="a")]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert len(b["zellen"]) == 1
    z = b["zellen"][0]
    assert z["laeufe"] == 2 and list(z["prompt_fassungen"].items()) == [("a", 1), ("b", 1)]
    assert "a (1); b (1)" in mb.text(b)
    assert "noch nicht verfügbar (W5a)" not in mb.text(b)
    fake(Fake([huelle(i, fassung="b" if i < 3 else "a") for i in range(1, 4)]))
    b = mb.bericht(date(2026, 11, 1), date(2026, 11, 4), HEUTE, kosten_lesen=False)
    assert list(b["zellen"][0]["prompt_fassungen"].items()) == [("b", 2), ("a", 1)]


@pytest.mark.parametrize("schreiben,fehler", [(False, False), (True, False), (True, True)])
def test_main_hinweise_nur_mit_flag_und_schreibfehler_laut(fake, monkeypatch, capsys, schreiben, fehler):
    import ablage_zustand
    import modell_hinweise
    hs = [huelle(i, modell="a" if i <= 30 else "b", rolle="pruefer-audit") for i in range(1, 61)]
    scores = [(mb.N_FUND, i > 30, "o%d" % i, "2026-11-02") for i in range(1, 61)]
    fake(Fake(hs, scores))
    if fehler:
        monkeypatch.setattr(ablage_zustand, "aendere", lambda *_a, **_kw: False)
    argv = ["--von", "2026-11-01", "--bis", "2026-11-04", "--ohne-kosten"]
    assert mb.main(argv + (["--hinweise-schreiben"] if schreiben else [])) == 0
    err = capsys.readouterr().err
    assert Path(ablage_zustand.pfad(modell_hinweise.DATEI)).exists() == (schreiben and not fehler)
    if schreiben and not fehler:
        daten = ablage_zustand.lies(modell_hinweise.DATEI)
        assert [(h["modell"], h["art"]) for h in daten["hinweise"]] == [("a", "abfall"), ("b", "heraus")]
        assert "Hinweise: 2 geschrieben" in err
        assert datetime.fromisoformat(daten["lauf_um"]).tzinfo is not None
        assert date.fromisoformat(daten["stand"]).isoformat() == daten["stand"]
    elif fehler:
        assert "NICHT geschrieben" in err
    else:
        assert not err
