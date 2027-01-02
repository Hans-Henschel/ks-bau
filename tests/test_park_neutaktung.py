"""Offline-Tests fuer scripts/park_neutaktung.py (W-ZG-3, #1558). Kein Netz, gh gemockt."""

import datetime
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import park_neutaktung as pn  # noqa: E402
import park_wiedervorlage  # noqa: E402
import tempo_ableitung  # noqa: E402

HEUTE = datetime.date(2026, 11, 10)
NEU = "2026-11-12"
HERKUNFT = "Herkunft: Test"


def _lesen(body):
    abschnitt = park_wiedervorlage._abschnitte(body).get("review-datum", "")
    art, d = park_wiedervorlage._github_review(abschnitt)
    assert art is None
    return d.isoformat()


# --- Body-Umschreiben -------------------------------------------------------
def test_body_mit_abschnitt_ersetzt_nur_inhalt():
    body = "Kopf\n\n## Review-Datum\n2026-11-20\n\n## Trigger\nText\n"
    neu = pn.body_umschreiben(body, NEU)
    assert neu == "Kopf\n\n## Review-Datum\n2026-11-12\n\n## Trigger\nText\n"
    assert _lesen(neu) == NEU


def test_body_ohne_abschnitt_haengt_an():
    body = "Kopf\n\n## Trigger\nText"
    neu = pn.body_umschreiben(body, NEU)
    assert neu.startswith(body)
    assert neu.endswith("## Review-Datum\n2026-11-12\n")
    assert _lesen(neu) == NEU


def test_crlf_bleibt_erhalten():
    body = "Kopf\r\n\r\n## Review-Datum\r\n2026-11-20\r\n\r\n## Trigger\r\nText\r\n"
    neu = pn.body_umschreiben(body, NEU)
    assert neu == "Kopf\r\n\r\n## Review-Datum\r\n2026-11-12\r\n\r\n## Trigger\r\nText\r\n"
    assert "\n" not in neu.replace("\r\n", "")
    angehaengt = pn.body_umschreiben("Kopf\r\nText", NEU)
    assert angehaengt.endswith("## Review-Datum\r\n2026-11-12\r\n")
    assert "\n" not in angehaengt.replace("\r\n", "")


def test_bauch_marke_im_abschnitt_faellt_weg():
    body = "## Review-Datum\n2026-12-01 (⚠ BAUCH)\n\n## Trigger\nx\n"
    neu = pn.body_umschreiben(body, NEU)
    assert "BAUCH" not in neu
    assert _lesen(neu) == NEU


def test_abschnitt_am_ende_ohne_zeilenumbruch():
    neu = pn.body_umschreiben("A\n## Review-Datum\n2026-11-20", NEU)
    assert neu == "A\n## Review-Datum\n2026-11-12\n"


# --- altes Datum ------------------------------------------------------------
@pytest.mark.parametrize("body,erwartet", [
    ("## Review-Datum\n2026-11-20\n", ("2026-11-20", "a")),
    ("## Park-Felder\n- **Review-Datum:** 2026-11-30 (Hinweis)\n", ("2026-11-30", "b")),   # #1602
    ("Text\nReview: 2026-12-08.\n", ("2026-12-08", "b")),                                  # #1522
    ("**Review-Datum:** 2026-12-01.\n", ("2026-12-01", "b")),                              # #1322
    ("- **Review:** 2026-11-18.\n", ("2026-11-18", "b")),                                  # #1275
    ("Review: 2026-12-04.\nspaeter 2026-12-30 im Text\n", ("2026-12-04", "b")),            # #1269
    ("Nichts hier\r\nund nichts dort\r\n", (None, "c")),
    ("", (None, "c")),
])
def test_altes_datum(body, erwartet):
    assert pn.altes_datum(body) == erwartet


# --- Kommentar und Kopplung -------------------------------------------------
def test_kommentar_erste_zeile_und_bezugstag_kopplung():
    text = pn.kommentar_text(HEUTE, None, NEU, HERKUNFT)
    erste = text.splitlines()[0]
    assert erste == ("Neutaktung SYS-ZEITGEFUEHL-01 · Bezugstag: 2026-11-10 · altes "
                     "Review-Datum: keins · neues Review-Datum: 2026-11-12")
    assert text.splitlines()[1] == HERKUNFT
    assert "Rückholung" in text.splitlines()[2]
    bezug = tempo_ableitung._bezugstag("2026-01-01T00:00:00Z",
                                       [{"body": text, "createdAt": "2026-11-10T08:00:00Z"}])
    assert bezug == HEUTE
    assert tempo_ableitung._BEZUGSTAG_RE.search(erste).group(1) == "2026-11-10"


def test_planen_kopplung_neuer_body_liest_neues_datum():
    t = {"number": 5, "body": "x\n\n## Review-Datum\n2026-11-20\n", "comments": []}
    p = pn.planen(t, HEUTE, NEU, HERKUNFT)
    assert p["fall"] == "a" and p["alt"] == "2026-11-20"
    assert p["kommentar"].splitlines()[0].endswith("altes Review-Datum: 2026-11-20 "
                                                   "· neues Review-Datum: 2026-11-12")
    assert _lesen(p["body"]) == NEU


def test_planen_fall_c_alt_keins():
    p = pn.planen({"number": 6, "body": "nichts", "comments": []}, HEUTE, NEU, HERKUNFT)
    assert p["fall"] == "c" and p["alt"] is None
    assert "altes Review-Datum: keins" in p["kommentar"]
    assert _lesen(p["body"]) == NEU


# --- Wiederanlauf -----------------------------------------------------------
def _komm(neu):
    return {"body": pn.kommentar_text(HEUTE, "2026-11-20", neu, HERKUNFT),
            "createdAt": "2026-11-10T09:00:00Z"}


def test_wiederanlauf_kommentar_da_body_alt_zieht_nur_body_nach():
    t = {"number": 7, "body": "## Review-Datum\n2026-11-20\n", "comments": [_komm("2026-11-12")]}
    p = pn.planen(t, HEUTE, "2026-11-99", HERKUNFT)
    assert p["kommentar"] is None
    assert _lesen(p["body"]) == "2026-11-12"          # Datum des Kommentars, nicht neu berechnet


def test_wiederanlauf_alles_fertig_nichts_zu_tun():
    t = {"number": 8, "body": "## Review-Datum\n2026-11-12\n", "comments": [_komm("2026-11-12")]}
    p = pn.planen(t, HEUTE, NEU, HERKUNFT)
    assert p["kommentar"] is None and p["body"] is None and p["fall"] == "bereits"


# --- Lauf mit gemocktem gh --------------------------------------------------
class _Messung:
    tage = 2
    roh = 1.5
    median = 0.5

    def __init__(self, *a):
        pass

    def herkunft(self):
        return "aus Median/Quantil, n=178"


def _vorbereiten(monkeypatch, tickets):
    monkeypatch.setattr(tempo_ableitung, "Messung", _Messung)
    monkeypatch.setattr(tempo_ableitung, "_tickets_holen", lambda ab: [])
    monkeypatch.setattr(pn, "_abruf_parks", lambda: tickets)
    geschrieben = []
    monkeypatch.setattr(pn, "_gh_schreiben", lambda a, t: geschrieben.append((a, t)))
    return geschrieben


def test_probelauf_schreibt_nichts(monkeypatch):
    tickets = [{"number": 2, "body": "x", "comments": []},
               {"number": 1, "body": "## Review-Datum\n2026-11-20\n", "comments": []}]
    geschrieben = _vorbereiten(monkeypatch, tickets)
    zeilen = []
    assert pn.lauf(HEUTE, ausgabe=zeilen.append) == 0
    assert geschrieben == []
    assert any(z.startswith("#1 · alt 2026-11-20 · neu 2026-11-12 · Fall a") for z in zeilen)
    assert any(z.startswith("#2 · alt keins") and "Fall c" in z for z in zeilen)
    assert "Fall c 1" in zeilen[-1] and "nichts geschrieben" in zeilen[-1]


def test_schreiben_reihenfolge_kommentar_vor_body(monkeypatch):
    geschrieben = _vorbereiten(monkeypatch, [{"number": 3, "body": "x", "comments": []}])
    assert pn.lauf(HEUTE, schreiben=True, ausgabe=lambda z: None) == 0
    assert [a[0][1] for a in geschrieben] == ["comment", "edit"]


def test_erster_schreibfehler_bricht_ab(monkeypatch):
    _vorbereiten(monkeypatch, [{"number": 3, "body": "x", "comments": []},
                               {"number": 4, "body": "x", "comments": []}])
    aufrufe = []

    def kaputt(a, t):
        aufrufe.append(a)
        raise RuntimeError("boom")

    monkeypatch.setattr(pn, "_gh_schreiben", kaputt)
    with pytest.raises(tempo_ableitung.Abbruch, match="#3"):
        pn.lauf(HEUTE, schreiben=True, ausgabe=lambda z: None)
    assert len(aufrufe) == 1


def test_nur_begrenzt(monkeypatch):
    _vorbereiten(monkeypatch, [{"number": 3, "body": "x", "comments": []},
                               {"number": 4, "body": "x", "comments": []}])
    zeilen = []
    pn.lauf(HEUTE, nur={4}, ausgabe=zeilen.append)
    assert any(z.startswith("#4") for z in zeilen) and not any(z.startswith("#3") for z in zeilen)


def test_limit_erreicht_ist_abbruch(monkeypatch):
    monkeypatch.setattr(tempo_ableitung, "_abruf",
                        lambda a: [{"number": i} for i in range(pn.GH_LIMIT)])
    with pytest.raises(tempo_ableitung.Abbruch, match="Limit"):
        pn._abruf_parks()


def test_main_exit_1_ohne_messbasis(monkeypatch, capsys):
    def keine(*a, **k):
        raise tempo_ableitung.Abbruch("keine Messbasis: test")

    monkeypatch.setattr(tempo_ableitung, "_tickets_holen", keine)
    assert pn.main(["--heute", "2026-11-10"]) == 1
    assert "keine Messbasis" in capsys.readouterr().err


# --- Runde 2: Audit-Einwaende ----------------------------------------------
def test_p1_html_kommentar_abschnitt_wird_nie_ersetzt():
    body = ("<!--\n## Review-Datum\n2026-01-01\n-->\n\n## Review-Datum\n2026-11-20\n\n"
            "## Trigger\nx\n")
    neu = pn.body_umschreiben(body, NEU)
    assert neu.startswith("<!--\n## Review-Datum\n2026-01-01\n-->\n")   # Kommentar unberuehrt
    assert _lesen(neu) == NEU
    assert pn.altes_datum(body) == ("2026-11-20", "a")
    nur_im_kommentar = "<!--\n## Review-Datum\n2026-01-01\n-->\nText\n"
    neu2 = pn.body_umschreiben(nur_im_kommentar, NEU)
    assert neu2.startswith(nur_im_kommentar) and neu2.endswith("## Review-Datum\n2026-11-12\n")
    assert _lesen(neu2) == NEU


def test_p2_abschnittsinhalt_wird_im_kommentar_gesichert():
    body = "## Review-Datum\n2026-12-06 (vorher 2026-11-30)\nGrund: warten\n\n## T\nx\n"
    p = pn.planen({"number": 9, "body": body, "comments": []}, HEUTE, NEU, HERKUNFT)
    zeilen = p["kommentar"].splitlines()
    assert zeilen[0].startswith(pn.PRAEFIX) and "altes Review-Datum: 2026-12-06 " in zeilen[0]
    assert "Rückholung" in zeilen[2]
    assert "2026-12-06 (vorher 2026-11-30)\nGrund: warten" in p["kommentar"]
    assert _lesen(p["body"]) == NEU
    # nur ein Datum: keine Sicherung noetig
    schlicht = pn.planen({"number": 9, "body": "## Review-Datum\n2026-11-20\n", "comments": []},
                         HEUTE, NEU, HERKUNFT)
    assert len(schlicht["kommentar"].splitlines()) == 3


def test_p2_zaun_waechst_bei_codeblock_im_inhalt():
    body = "## Review-Datum\n```\nx\n```\n2026-11-20\n"
    k = pn.planen({"number": 9, "body": body, "comments": []}, HEUTE, NEU, HERKUNFT)["kommentar"]
    assert "````" in k


def test_p3_fruehere_neutaktung_ist_abbruch_egal_ob_body_passt():
    spaeter = HEUTE + datetime.timedelta(days=3)
    for body in ("## Review-Datum\n2026-11-20\n", "## Review-Datum\n2026-11-12\n"):
        t = {"number": 7, "body": body, "comments": [_komm("2026-11-12")]}
        with pytest.raises(tempo_ableitung.Abbruch, match="#7.*frühere Neutaktung"):
            pn.planen(t, spaeter, "2026-11-15", HERKUNFT)


def test_r3_99_kommentare_sind_abbruch_vor_jedem_schreiben(monkeypatch):
    geschrieben = _vorbereiten(monkeypatch, [
        {"number": 1, "body": "x", "comments": []},
        {"number": 2, "body": "x", "comments": [{"body": "k"}] * 99}])
    with pytest.raises(tempo_ableitung.Abbruch, match="#2"):
        pn.lauf(HEUTE, schreiben=True, ausgabe=lambda z: None)
    assert geschrieben == []                        # nichts geschrieben, auch nicht Ticket 1
    t = {"number": 3, "body": "x", "comments": [{"body": "k"}] * 98}
    assert pn.planen(t, HEUTE, NEU, HERKUNFT)["kommentar"] is not None


def test_r3_abstand_unter_einem_tag_ist_abbruch(monkeypatch):
    geschrieben = _vorbereiten(monkeypatch, [{"number": 1, "body": "x", "comments": []}])
    monkeypatch.setattr(_Messung, "tage", 0)
    with pytest.raises(tempo_ableitung.Abbruch, match="Abstand 0"):
        pn.lauf(HEUTE, schreiben=True, ausgabe=lambda z: None)
    assert geschrieben == []


def test_r3_body_nachzug_wird_als_nachzug_gezaehlt(monkeypatch):
    t = {"number": 7, "body": "## Review-Datum\n2026-11-20\n", "comments": [_komm("2026-11-12")]}
    assert pn.planen(t, HEUTE, NEU, HERKUNFT)["fall"] == "nachzug"
    fertig = {"number": 8, "body": "## Review-Datum\n2026-11-12\n", "comments": [_komm("2026-11-12")]}
    assert pn.planen(fertig, HEUTE, NEU, HERKUNFT)["fall"] == "bereits"


def test_p4_oserror_beim_gh_start_wird_abbruch_mit_ticketnummer(monkeypatch):
    _vorbereiten(monkeypatch, [{"number": 3, "body": "x", "comments": []}])
    monkeypatch.undo()                              # echtes _gh_schreiben, subprocess ersetzt
    monkeypatch.setattr(tempo_ableitung, "Messung", _Messung)
    monkeypatch.setattr(tempo_ableitung, "_tickets_holen", lambda ab: [])
    monkeypatch.setattr(pn, "_abruf_parks", lambda: [{"number": 3, "body": "x", "comments": []}])

    def kein_gh(*a, **k):
        raise FileNotFoundError("gh")

    monkeypatch.setattr(pn.subprocess, "run", kein_gh)
    with pytest.raises(tempo_ableitung.Abbruch, match="#3.*nicht startbar"):
        pn.lauf(HEUTE, schreiben=True, ausgabe=lambda z: None)


@pytest.mark.parametrize("wert", [",", "", " ", " , "])
def test_p5_leeres_nur_ist_aufruffehler(wert):
    with pytest.raises(SystemExit) as e:
        pn.main(["--nur", wert])
    assert e.value.code == 2


@pytest.mark.parametrize("abschnitt,alt", [
    ("2026-12-06 (vorher 2026-11-30)", "2026-12-06"),
    ("2026-12-06 und 2026-11-30", "2026-12-06"),
    ("kein Datum, nur Text", None),
])
def test_p6_unlesbarer_abschnitt_alt_datum_und_sicherung(abschnitt, alt):
    body = f"## Review-Datum\n{abschnitt}\n"
    assert pn.altes_datum(body)[0] == alt
    p = pn.planen({"number": 9, "body": body, "comments": []}, HEUTE, NEU, HERKUNFT)
    assert f"altes Review-Datum: {alt or 'keins'} " in p["kommentar"].splitlines()[0]
    assert abschnitt in p["kommentar"]
    assert _lesen(p["body"]) == NEU


def test_p7_100_kommentare_sind_abbruch():
    t = {"number": 4, "body": "x", "comments": [{"body": "k"}] * 100}
    with pytest.raises(tempo_ableitung.Abbruch, match="#4"):
        pn.planen(t, HEUTE, NEU, HERKUNFT)
