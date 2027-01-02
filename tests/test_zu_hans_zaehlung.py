#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Bau-Tests W-RG-3b (Ticket #1348): Testfaelle 1 bis 41 der Karte (19 als 19a/19b).

Echte Ticket-Staende liegen eingefroren in `tests/fixtures/zaehlung_tickets.json` (Kommentar-Schreibweise
`#Ticket[Index ab 0]`); die uebrigen Faelle laufen mit festen Daten. Kein Netz, kein echtes gh: gh ist immer eine
Attrappe, geschrieben wird nur nach `tmp_path`.
"""
from __future__ import annotations

import copy
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT / "scripts"))

import ticket_sitzung as ts  # noqa: E402
import wurzeln  # noqa: E402
import zu_hans  # noqa: E402
import zu_hans_zaehlung as zz  # noqa: E402

DATEN = json.loads((Path(__file__).parent / "fixtures" / "zaehlung_tickets.json").read_text(encoding="utf-8"))
SEIT = zz.MESSBEGINN
FRUEH = "2026-10-01T00:00:00Z"            # vor allen Kommentaren: Fall liegt teils vor dem echten Messbeginn
ENDE = "2026-11-06T12:00:00Z"
MARKE = "wartet-auf-hans"


def echt(nr):
    return copy.deepcopy(DATEN[str(nr)])


def eintrag(nr, i, seit=FRUEH):
    t = echt(nr)
    return zz.antwort_eintrag(t["comments"][i], nr), zz.eintrag_info(t, i, seit=seit, mess_ende=ENDE)


def zaehle1(t, start=(), seit=SEIT, ende=ENDE, **kw):
    return zz.zaehle([t], start_halte=start, seit=seit, mess_ende=ende, **kw)


def _k(zeit, text, nr=1, ticket=1):
    return {"createdAt": zeit, "body": text, "url": f"https://github.com/x/y/issues/{ticket}#issuecomment-{nr}"}


def _t(nr, komm=(), state="OPEN", labels=(MARKE,), events=(), body="", closed=None):
    return {"number": nr, "state": state, "body": body, "closedAt": closed, "labels": list(labels),
            "comments": list(komm), "events": list(events)}


def _frage(nr, text="Wartet auf Hans: Gibst Du das Go fuer E6?", zeit="2026-11-05T17:00:00Z"):
    return _k(zeit, text, 1, nr)


def _halt(erg, nr, n=0):
    return [h for h in erg["halte"] if h["ticket"] == nr][n]


# ------------------------------------------------------------------ Testfaelle 1 bis 17 (echte Tickets)

def test_01_alle_drei_ja_mit_antwort_auf_ist_durchgewinkt():
    e, info = eintrag(1289, 18)
    assert e["zitat"] == "Alle drei ja"
    # Die genannte Frage („Gelten die drei Empfehlungen?“) teilt kein Inhaltswort mit der offenen Zeile dieses Halts
    # („Start-Wort (nach Landung …)“): M1 gilt nicht mehr (Fix W-RG-3b, Frage-Abgleich), der Wortlaut bleibt sicher.
    assert (info["wortlaut"], info["merkmal"]) == ("a", "keins")
    # Mit passender Zeile gilt dieselbe Antwort als M1 (die Zeile nennt die Frage).
    t = echt(1289)
    body = t["comments"][18]["body"]
    assert zz.bezug_merkmal(body, 1289, "Alle drei ja", False, "Gelten die drei Empfehlungen zu Archiv und Löschung?") == "M1"


def test_02_go_hans_datum_am_zeilenanfang_und_zusaetze_ist_geaendert():
    e, info = eintrag(1289, 16)
    assert e is not None and e["form"] == "zeile"          # alter Erkenner: kein Treffer
    assert "Zusätzen" in e["zitat"]
    assert (info["wortlaut"], info["merkmal"]) == ("b", "keins")      # Frage „Gibst Du das Go für E6?“ passt nicht zur Zeile


def test_03_geschlossenes_ticket_ueber_graphql_gefunden_wortlaut_geaendert_bezug_unsicher():
    e, info = eintrag(691, 1)
    assert (info["wortlaut"], info["merkmal"]) == ("b", "keins")
    # Der Halt entsteht aus der Gold-Liste; das Ticket ist geschlossen und wird mit state CLOSED gezaehlt.
    t = echt(691)
    assert t["state"] == "CLOSED"
    erg = zaehle1(t, start=[691], seit=FRUEH)
    h = _halt(erg, 691)
    assert (h["klasse"], h["grund"]) == (zz.UNSICHER, "Bezug unsicher")
    assert erg["u"] == 1
    # Die Abfrage filtert nicht nach Zustand: offen und geschlossen.
    assert "states" not in zu_hans.QUERY and "OPEN" not in zu_hans.QUERY
    knoten = {"number": 691, "state": "CLOSED", "closedAt": "2026-11-05T02:32:08Z", "body": "x",
              "labels": {"nodes": []}, "comments": {"nodes": [], "pageInfo": {"hasNextPage": False}},
              "timelineItems": {"nodes": [], "pageInfo": {"hasNextPage": False}}}
    ticket, _k_mehr, _e_mehr = zu_hans.ticket_aus_graphql(knoten)
    assert ticket["state"] == "CLOSED" and ticket["closedAt"] == "2026-11-05T02:32:08Z"


def test_04_antwort_ohne_offene_frage_beendet_keinen_halt():
    e, info = eintrag(898, 8)
    assert e is not None and info["wortlaut"] == "b"
    erg = zaehle1(echt(898), seit=FRUEH)
    assert erg["halte"] == [] and erg["N"] == 0
    assert erg["stat"]["eintraege_ohne_halt"] >= 1


def test_05_reines_eins_mit_m2_ist_sicher_durchgewinkt():
    e, info = eintrag(1299, 6)
    assert e["zitat"] == "1"
    assert (info["wortlaut"], info["merkmal"], info["nur_1a"]) == ("a", "M2", True)   # Bezug trägt M2; die Klasse beruht allein auf „1“


def test_06_daneben_bis_w9_ist_freitext_unsicher():
    e, info = eintrag(1123, 45)
    assert e["zitat"] == "Daneben bis W9"
    assert (info["wortlaut"], info["grund"]) == ("u", "Freitext")


def test_07_hans_entscheide_mit_nichts_zeile_alter_erkenner_kein_treffer_neuer_antwort_kein_neuer_halt():
    body = echt(903)["comments"][18]["body"]
    assert not zz._HANS_ANTWORT.search(body)
    e, info = eintrag(903, 18)
    assert e is not None and (info["wortlaut"], info["merkmal"]) == ("a", "M2")
    erg = zaehle1(echt(903), ende="2026-11-06T02:30:00Z")
    assert [h["anker"] for h in erg["halte"]] == ["2026-11-06T01:50:45Z", "2026-11-06T02:09:55Z"]


def test_08_zwei_offene_zeilen_mit_verschiedenem_text_sind_zwei_halte_juengste_traegt_die_klasse():
    erg = zaehle1(echt(903), ende="2026-11-06T02:30:00Z")
    # „Ja, alle drei“ + „Nichts“ beendet beide Halte, belegt den Bezug aber nur zur juengsten Zeile (Router 2026-11-07)
    assert (erg["N"], erg["a"], erg["u"], erg["ub"], erg["mehrfach"]) == (2, 1, 1, 1, 0)
    assert [(h["klasse"], h["grund"]) for h in erg["halte"]] == [(zz.UNSICHER, "Bezug unsicher"), (zz.DURCH, "")]
    assert all(h["link"].endswith("issuecomment-" + h["link"].rsplit("-", 1)[1]) for h in erg["halte"])
    assert {h["link"] for h in erg["halte"]} == {echt(903)["comments"][18]["url"]}
    # dieselbe Zeile woertlich wiederholt (nach Normalisierung gleich) = ein Halt
    t = _t(8, [_k("2026-11-06T01:00:00Z", "Wartet auf Hans: Welche Folgearbeit startet?", 1, 8),
               _k("2026-11-06T01:05:00Z", "Wartet auf Hans:  welche folgearbeit startet?! ", 2, 8)], labels=())
    assert zaehle1(t)["N"] == 1


def test_09_go_hans_loeschen_wortlaut_sicher_bezug_unsicher():
    e, info = eintrag(1004, 8)
    assert e["form"] == "zeile" and e["zitat"] == "Go, löschen"
    assert (info["wortlaut"], info["merkmal"]) == ("a", "keins")


def test_10_geschlossen_auf_hans_wort_ja_schliessen_bezug_unsicher():
    e, info = eintrag(1158, 6)
    assert e["form"] == "satz" and e["zitat"] == "Ja, schließen"
    assert (info["wortlaut"], info["merkmal"]) == ("a", "keins")
    erg = zaehle1(echt(1158), start=[1158], seit=FRUEH)
    assert all(h["klasse"] == zz.UNSICHER and h["grund"] == "Bezug unsicher" for h in erg["halte"])


def test_11_altzitat_ist_keine_antwort():
    assert eintrag(877, 1)[0] is None


def test_12_uebernahme_aus_anderem_ticket_ist_keine_antwort():
    assert eintrag(1095, 9)[0] is None
    assert eintrag(1004, 5)[0] is None                      # "Hans im Mini #817" in #1004


def test_13_start_halt_1008_zaehlt_nur_antworten_nach_dem_anker():
    erg = zaehle1(echt(1008), start=[1008])
    assert erg["N"] == 1
    h = _halt(erg, 1008)
    assert (h["klasse"], h["grund"], h["zitat"]) == (zz.UNSICHER, "Bezug unsicher", "1: 86 ab")
    assert h["link"] == echt(1008)["comments"][12]["url"]
    assert erg["a"] == 0


def test_14_start_halt_1289_erste_antwort_nach_messbeginn_ist_geaendert():
    erg = zaehle1(echt(1289), start=[1289])
    h = _halt(erg, 1289)
    # Die Frage „Gibst Du das Go für E6?“ passt nicht zur Zeile „Start-Wort (nach Landung …)“: kein sicherer Bezug.
    # Das erste unbezogene Hans-Wort bleibt der Beleg (das spaetere "Alle drei ja" zaehlt hier nicht).
    assert (h["klasse"], h["grund"], h["zitat"]) == (zz.UNSICHER, "Bezug unsicher", "Go mit drei Zusätzen")
    assert h["link"] == echt(1289)["comments"][16]["url"]
    assert erg["N"] == 2                                         # dazu der Marken-Halt ab 01:28 (kein Zeilen-Halt)


def test_15_halt_ueber_marke_1339_anker_ist_das_ereignis():
    erg = zaehle1(echt(1339))
    h = _halt(erg, 1339)
    assert (h["quelle"], h["anker"], h["klasse"]) == ("marke", "2026-11-06T01:27:57Z", zz.OFFEN)


def test_16_halt_intervall_1340_ende_ohne_wortlaut_antwort_in_903_wird_nicht_zugeordnet():
    erg = zz.zaehle([echt(1340), echt(903)], start_halte=[], seit=SEIT, mess_ende=ENDE)
    h = _halt(erg, 1340)
    assert (h["anker"], h["ende"]) == ("2026-11-06T02:23:23Z", "2026-11-06T02:37:52Z")
    assert (h["klasse"], h["grund"]) == (zz.UNSICHER, "beantwortet ohne Wortlaut")
    assert erg["ohne_wortlaut"] == 1
    assert "ohne Wortlaut" in zz.bericht_text(erg)


def test_17_start_halt_1123_nichts_zeile_vor_dem_anker_bleibt_offen():
    erg = zaehle1(echt(1123), start=[1123])
    assert _halt(erg, 1123)["klasse"] == zz.OFFEN
    assert erg["stat"]["marke_ohne_zeile"] == 1
    assert "Marke ohne offene Zeile" in zz.bericht_text(erg)


# ------------------------------------------------------------------ Testfaelle 18 bis 20

def test_18_nichts_zeile_ohne_vorheriges_hans_wort_ist_unsicher_ohne_wortlaut():
    t = _t(18, [_frage(18), _k("2026-11-05T18:00:00Z", "Erledigt.\n\nWartet auf Hans: Nichts", 2, 18)], labels=())
    h = _halt(zaehle1(t, start=[18]), 18)
    assert (h["klasse"], h["grund"]) == (zz.UNSICHER, "beantwortet ohne Wortlaut")


def _seite(nodes, weiter, cursor="C"):
    return json.dumps({"data": {"repository": {"issues": {
        "pageInfo": {"hasNextPage": weiter, "endCursor": cursor}, "nodes": nodes}}}})


def _knoten(nr, komm=(), ev=(), state="OPEN", komm_mehr=False, ev_mehr=False, body="", closed=None, labels=()):
    return {"number": nr, "state": state, "closedAt": closed, "body": body,
            "labels": {"nodes": [{"name": n} for n in labels]},
            "comments": {"nodes": [{"url": f"u/{nr}#c{i}", "createdAt": z, "body": b, "author": {"login": "konto"}}
                                   for i, (z, b) in enumerate(komm)], "pageInfo": {"hasNextPage": komm_mehr}},
            "timelineItems": {"nodes": [{"__typename": "LabeledEvent" if typ == "LABELED" else "UnlabeledEvent",
                                         "createdAt": z, "label": {"name": MARKE}} for typ, z in ev],
                              "pageInfo": {"hasNextPage": ev_mehr}}}


class FakeGh:
    def __init__(self, seiten=(), reaktion=None, offene=3):
        self.aufrufe, self.seiten, self.reaktion, self.offene = [], list(seiten), reaktion or {}, offene

    def __call__(self, *args):
        self.aufrufe.append(args)
        if args[:2] == ("issue", "list"):
            return json.dumps([{"number": i, "title": "t", "body": "", "labels": [], "comments": []}
                               for i in range(1, self.offene + 1)])
        if args[:2] == ("api", "graphql"):
            if "graphql" in self.reaktion:
                return self.reaktion["graphql"](args)
            return self.seiten.pop(0) if self.seiten else _seite([], False)
        for schluessel, antwort in self.reaktion.items():
            if args[:2] == schluessel or (args[0] == "api" and schluessel == "rest" and "events" in args[1]):
                return antwort(args) if callable(antwort) else antwort
        raise AssertionError("unerwarteter gh-Aufruf: %r" % (args,))

    def graphql(self):
        return [a for a in self.aufrufe if a[:2] == ("api", "graphql")]


def test_19a_mehr_als_3000_tickets_ist_nicht_messbar_exit_2_keine_zahl(monkeypatch, capsys):
    def volle():
        return [_seite([_knoten(i + 1000 * p) for i in range(100)], True, "C%d" % p) for p in range(30)]
    gh = FakeGh(volle())
    with pytest.raises(zu_hans.NichtMessbar, match="NICHT MESSBAR: mehr als 3 000 Tickets"):
        zu_hans.lies_verlauf(SEIT, gh_fn=gh)
    assert len(gh.graphql()) == 30                         # Seite fuer Seite, je Seite ein Aufruf
    monkeypatch.setattr(zu_hans, "gh", FakeGh(volle()))
    assert zu_hans.main(["--zaehlen"]) == 2
    out = capsys.readouterr()
    assert "NICHT MESSBAR: mehr als 3 000 Tickets" in out.err and "N=" not in out.out


@pytest.mark.parametrize("antwort", ["kein json", "{}", '{"errors": [{"message": "x"}]}', '{"data": null}'])
def test_19b_lesefehler_oder_unlesbare_antwort_ist_nicht_messbar(antwort):
    with pytest.raises(zu_hans.NichtMessbar, match="NICHT MESSBAR: gh-Lesefehler"):
        zu_hans.lies_verlauf(SEIT, gh_fn=lambda *a: antwort)

    def kaputt(*a):
        raise SystemExit("ABBRUCH: `gh api` fehlgeschlagen: Netz weg")
    with pytest.raises(zu_hans.NichtMessbar, match="NICHT MESSBAR: gh-Lesefehler.*Netz weg"):
        zu_hans.lies_verlauf(SEIT, gh_fn=kaputt)


def test_20_keine_beantworteten_halte_ist_nicht_berechenbar_statt_null():
    erg = zaehle1(_t(20, [_frage(20)]), start=[20])
    assert (erg["a"], erg["b"], erg["u"]) == (0, 0, 0) and erg["o"] == 1
    assert zz.spannen(erg)["je_beantwortet"] is None
    text = zz.bericht_text(erg)
    zeile = next(z for z in text.splitlines() if "je beantworteten Halt" in z)
    assert "nicht berechenbar" in zeile and "0.0 %" not in zeile
    leer = zz.zaehle([], start_halte=[], seit=SEIT, mess_ende=ENDE)
    assert leer["N"] == 0 and zz.spannen(leer) == {"durchgewinkt": None, "offen": None, "je_beantwortet": None}


# ------------------------------------------------------------------ Testfaelle 21 bis 23 (Ausloeser)

def _aufrufzeit(h=0):
    return datetime(2026, 11, 7, 12, 0, 0, tzinfo=timezone.utc) + timedelta(hours=h)


@pytest.fixture
def frei(monkeypatch):
    monkeypatch.delenv(zu_hans.SPERR_VARIABLE, raising=False)
    monkeypatch.setattr(zu_hans, "lies_start_halte", lambda pfad=None: [1, 2])


def _zeilen(pfad):
    return [json.loads(z) for z in Path(pfad).read_text(encoding="utf-8").splitlines()]


def test_21_zweiter_aufruf_innerhalb_24_stunden_ist_uebersprungen_protokoll_unveraendert(frei, monkeypatch, tmp_path):
    gh = FakeGh(offene=3)
    monkeypatch.setattr(zu_hans, "gh", gh)
    p = tmp_path / "p.jsonl"
    erst = zu_hans.taeglich(str(p), jetzt=_aufrufzeit())
    assert ("Zu-Hans: 2 Halte, durchgewinkt 0-0, geaendert 0, offen 2", False) in erst
    vorher, aufrufe = p.read_bytes(), len(gh.aufrufe)
    zweit = zu_hans.taeglich(str(p), jetzt=_aufrufzeit(7))
    assert zweit == [("Zu-Hans: uebersprungen, letzter Lauf vor 7 h", False)]
    assert p.read_bytes() == vorher and len(gh.aufrufe) == aufrufe
    dritt = zu_hans.taeglich(str(p), jetzt=_aufrufzeit(25))
    assert dritt[-1][0].startswith("Zu-Hans: 2 Halte") and len(gh.aufrufe) > aufrufe
    assert not any(w for _t, w in dritt)                    # 25 h < 48 h: keine Ausfall-Warnung


def test_21b_erster_lauf_ohne_zaehlzeile_und_gelungene_zaehlung_ohne_warnung(frei, monkeypatch, tmp_path):
    # #5140: umbenannt (vorher ..._meldet_warnung): bei gelungener Zaehlung ohne fruehere Erfolgszeile keine Warnung
    # mehr (war Fehlalarm); der Ausfall-Fall mit scheiternder Zaehlung steht in test_23b3, die Luecke in test_21c.
    monkeypatch.setattr(zu_hans, "gh", FakeGh())
    p = tmp_path / "p.jsonl"
    erst = zu_hans.taeglich(str(p), jetzt=_aufrufzeit())
    assert not any(w for _t, w in erst)


def _hauptordner_auf(monkeypatch, ordner):
    """Begruendung (V7, #3544 2.2-B2): der Ausloeser liest den Hauptordner aus wurzeln.hauptordner_ort();
    die gefundene Lage heisst dort _BAU_SYSTEM_MAIN_ROOT. Zusicherungen unveraendert."""
    for name in ("KS_SYSTEM_ORT", "KS_MAIN_ROOT", "MAIN_ROOT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(wurzeln, "_BAU_SYSTEM_MAIN_ROOT", str(ordner))


def test_22_sperre_kein_gh_aufruf_weder_filter_noch_zaehlung(monkeypatch, tmp_path, capsys):
    assert os.environ.get(zu_hans.SPERR_VARIABLE)            # conftest setzt sie fuer jeden Test
    gh = FakeGh()
    monkeypatch.setattr(zu_hans, "gh", gh)
    with pytest.raises(ValueError, match="gesperrt"):
        zu_hans.taeglich(str(tmp_path / "p.jsonl"))
    _hauptordner_auf(monkeypatch, tmp_path)
    ts._zu_hans_abgleich()                                   # Ausloeser: still zurueck, ruft nichts
    assert gh.aufrufe == [] and not (tmp_path / zu_hans.PROTOKOLL_NAME).exists()
    out = capsys.readouterr()
    assert (out.out, out.err) == ("", "")


def test_23b_zaehlung_faellt_aus_ohne_filter(frei, monkeypatch, tmp_path):
    def graphql(args):
        raise SystemExit("ABBRUCH: `gh api` fehlgeschlagen: Netz weg")
    gh = FakeGh(reaktion={"graphql": graphql}, offene=4)
    monkeypatch.setattr(zu_hans, "gh", gh)
    p = tmp_path / "p.jsonl"
    zeilen = zu_hans.taeglich(str(p), jetzt=_aufrufzeit())
    assert any(w and "Zaehlung nicht gelaufen" in t and "NICHT MESSBAR" in t for t, w in zeilen)
    z = _zeilen(p)
    assert len(z) == 1 and z[0]["art"] == "zaehlung_fehler" and z[0]["zeit"] == "2026-11-07T12:00:00Z"
    assert "Netz weg" in z[0]["fehler_zaehlung"]
    assert zu_hans._juengste_zaehlzeile(str(p)) is None                  # kein Erfolg
    assert zu_hans._juengster_versuch(str(p)) == _aufrufzeit()           # Versuchs-Merker gesetzt
    # zehn Minuten spaeter: uebersprungen, kein gh-Aufruf, keine Zeile
    vorher = len(gh.aufrufe)
    bald = zu_hans.taeglich(str(p), jetzt=_aufrufzeit() + timedelta(minutes=10))
    assert bald == [("Zu-Hans: uebersprungen, letzter Lauf vor 0 h", False)]
    assert len(gh.aufrufe) == vorher and len(_zeilen(p)) == 1
    # nach 25 h wird erneut versucht
    zu_hans.taeglich(str(p), jetzt=_aufrufzeit(25))
    assert len(gh.aufrufe) > vorher
    assert [d["art"] for d in _zeilen(p)] == ["zaehlung_fehler", "zaehlung_fehler"]


def test_23b2_fehlerzeilen_zaehlen_nicht_als_erfolg_fuer_die_48_h_warnung(frei, monkeypatch, tmp_path):
    p = tmp_path / "p.jsonl"
    monkeypatch.setattr(zu_hans, "gh", FakeGh())
    zu_hans.taeglich(str(p), jetzt=_aufrufzeit())                        # Erfolg bei T0

    def graphql(args):
        raise SystemExit("ABBRUCH: `gh api` fehlgeschlagen: Netz weg")
    gh = FakeGh(reaktion={"graphql": graphql})
    monkeypatch.setattr(zu_hans, "gh", gh)
    zu_hans.taeglich(str(p), jetzt=_aufrufzeit(25))
    zu_hans.taeglich(str(p), jetzt=_aufrufzeit(50))
    vorher = len(gh.aufrufe)
    zeilen = zu_hans.taeglich(str(p), jetzt=_aufrufzeit(76))
    assert ("WARNUNG: Zu-Hans-Lauf seit 76 h nicht gelaufen", True) in zeilen
    assert len(gh.aufrufe) > vorher                                      # Versuchs-Merker (26 h) abgelaufen
    assert [d["art"] for d in _zeilen(p)] == ["zaehlung"] + ["zaehlung_fehler"] * 3


def _graphql_faellt_aus(args):
    raise SystemExit("ABBRUCH: `gh api` fehlgeschlagen: Netz weg")


def test_21c_erfolg_nach_luecke_meldet_nachgeholt_mit_letztem_fehlversuch(frei, monkeypatch, tmp_path):
    # #5140 Audit: umbenannt (vorher ..._ohne_ausfall_warnung); Luecke > 48 h bleibt laut, aber wahrheitsgemaess.
    p = tmp_path / "p.jsonl"
    monkeypatch.setattr(zu_hans, "gh", FakeGh())
    zu_hans.taeglich(str(p), jetzt=_aufrufzeit())                        # Erfolg bei T0
    zeilen = zu_hans.taeglich(str(p), jetzt=_aufrufzeit(55))             # Luecke > 48 h, Zaehlung gelingt
    assert zeilen[0] == ("WARNUNG: Zu-Hans-Lauf hatte 55 h keine Zaehlzeile, jetzt nachgeholt", True)
    assert not any("seit 55 h nicht gelaufen" in t for t, _w in zeilen)
    assert [d["art"] for d in _zeilen(p)] == ["zaehlung", "zaehlung"]
    # mit Fehlversuch dazwischen: dessen Ursache steht in der Warnung
    q = tmp_path / "q.jsonl"
    zu_hans.taeglich(str(q), jetzt=_aufrufzeit())
    monkeypatch.setattr(zu_hans, "gh", FakeGh(reaktion={"graphql": _graphql_faellt_aus}))
    zu_hans.taeglich(str(q), jetzt=_aufrufzeit(30))
    monkeypatch.setattr(zu_hans, "gh", FakeGh())
    mit = zu_hans.taeglich(str(q), jetzt=_aufrufzeit(55))
    assert mit[0][1] and mit[0][0].startswith("WARNUNG: Zu-Hans-Lauf hatte 55 h keine Zaehlzeile, jetzt nachgeholt (letzter Fehlversuch: ")
    assert "Netz weg" in mit[0][0]


def test_21d_nachgeholt_nur_wenn_zaehlzeile_geschrieben_wurde(frei, monkeypatch, tmp_path):
    # #5140 Audit: scheitert das Schreiben, bleibt die Luecke offen -> alte Warnung plus Schreib-Warnung.
    import builtins
    p = tmp_path / "p.jsonl"
    monkeypatch.setattr(zu_hans, "gh", FakeGh())
    zu_hans.taeglich(str(p), jetzt=_aufrufzeit())
    echt = builtins.open

    def nur_lesen(datei, mode="r", *a, **k):
        if "a" in mode:
            raise OSError("Platte voll")
        return echt(datei, mode, *a, **k)
    monkeypatch.setattr(builtins, "open", nur_lesen)
    zeilen = zu_hans.taeglich(str(p), jetzt=_aufrufzeit(55))
    assert ("WARNUNG: Zu-Hans-Lauf seit 55 h nicht gelaufen", True) in zeilen
    assert any(w and "Zaehlzeile nicht geschrieben" in t for t, w in zeilen)
    assert not any("nachgeholt" in t for t, _w in zeilen)


def test_21e_erste_zaehlzeile_nach_nur_fehlversuchen_meldet_nachgeholt(frei, monkeypatch, tmp_path):
    # #5140 Review 1: ohne Erfolgszeile, aber mit frueheren Fehlzeilen, ist die Luecke real.
    p = tmp_path / "p.jsonl"
    monkeypatch.setattr(zu_hans, "gh", FakeGh(reaktion={"graphql": _graphql_faellt_aus}))
    zu_hans.taeglich(str(p), jetzt=_aufrufzeit())
    monkeypatch.setattr(zu_hans, "gh", FakeGh())
    zeilen = zu_hans.taeglich(str(p), jetzt=_aufrufzeit(30))
    assert zeilen[0][1] and zeilen[0][0].startswith("WARNUNG: Zu-Hans-Lauf hatte bisher keine Zaehlzeile, jetzt nachgeholt (letzter Fehlversuch: ")
    assert "Netz weg" in zeilen[0][0]


def test_21f_nicht_geschrieben_ohne_erfolgszeile_behaelt_bisher_nicht_gelaufen(frei, monkeypatch, tmp_path):
    # #5140 Review 2: Fallback auch ohne Erfolgszeile (nur Fehlzeilen vorhanden).
    import builtins
    p = tmp_path / "p.jsonl"
    monkeypatch.setattr(zu_hans, "gh", FakeGh(reaktion={"graphql": _graphql_faellt_aus}))
    zu_hans.taeglich(str(p), jetzt=_aufrufzeit())
    monkeypatch.setattr(zu_hans, "gh", FakeGh())
    echt = builtins.open

    def nur_lesen(datei, mode="r", *a, **k):
        if "a" in mode:
            raise OSError("Platte voll")
        return echt(datei, mode, *a, **k)
    monkeypatch.setattr(builtins, "open", nur_lesen)
    zeilen = zu_hans.taeglich(str(p), jetzt=_aufrufzeit(30))
    assert ("WARNUNG: Zu-Hans-Lauf bisher nicht gelaufen (keine Zaehlzeile im Protokoll)", True) in zeilen
    assert not any("nachgeholt" in t for t, _w in zeilen)


def test_21g_ursache_in_nachgeholt_warnung_nur_erste_zeile_hoechstens_200_zeichen(frei, monkeypatch, tmp_path):
    # #5140 Review 5: Wert 200 (Quelle Code-Review), Rest bleibt im Protokoll.
    p = tmp_path / "p.jsonl"
    monkeypatch.setattr(zu_hans, "gh", FakeGh())
    zu_hans.taeglich(str(p), jetzt=_aufrufzeit())

    def lang(args):
        raise SystemExit("A" * 300 + chr(10) + "zweite Zeile")
    monkeypatch.setattr(zu_hans, "gh", FakeGh(reaktion={"graphql": lang}))
    zu_hans.taeglich(str(p), jetzt=_aufrufzeit(30))
    monkeypatch.setattr(zu_hans, "gh", FakeGh())
    text = zu_hans.taeglich(str(p), jetzt=_aufrufzeit(55))[0][0]
    ursache = text.split("(letzter Fehlversuch: ", 1)[1][:-1]
    assert len(ursache) == 200 and chr(10) not in text
    assert "zweite Zeile" not in text
    assert "zweite Zeile" in _zeilen(p)[1]["fehler_zaehlung"]


def test_23b3_ausfall_warnung_nur_wenn_versuch_scheitert(frei, monkeypatch, tmp_path):
    p = tmp_path / "p.jsonl"
    monkeypatch.setattr(zu_hans, "gh", FakeGh())
    zu_hans.taeglich(str(p), jetzt=_aufrufzeit())                        # Erfolg bei T0
    monkeypatch.setattr(zu_hans, "gh", FakeGh(reaktion={"graphql": _graphql_faellt_aus}))
    zeilen = zu_hans.taeglich(str(p), jetzt=_aufrufzeit(55))
    assert ("WARNUNG: Zu-Hans-Lauf seit 55 h nicht gelaufen", True) in zeilen
    assert any(w and "Zaehlung nicht gelaufen" in t for t, w in zeilen)
    # ohne jede Erfolgszeile: gleiche Regel
    q = tmp_path / "q.jsonl"
    leer = zu_hans.taeglich(str(q), jetzt=_aufrufzeit())
    assert any(w and "bisher nicht gelaufen" in t for t, w in leer)
    assert any(w and "Zaehlung nicht gelaufen" in t for t, w in leer)


def test_23c_genau_eine_zaehlzeile_keine_filter_zeilen(frei, monkeypatch, tmp_path):
    monkeypatch.setattr(zu_hans, "gh", FakeGh(offene=5))
    p = tmp_path / "p.jsonl"
    zu_hans.taeglich(str(p), jetzt=_aufrufzeit())
    z = _zeilen(p)
    assert len(z) == 1 and z[0]["art"] == "zaehlung" and z[0]["zeit"] == "2026-11-07T12:00:00Z"
    assert set(z[0]) >= {"N", "a", "b", "u", "o", "ub", "mehrfach", "anker_unbekannt", "grenzen"}
    assert not {"fehler_filter", "ohne_kern"} & set(z[0])


def test_23d_ausloeser_in_ticket_sitzung_meldet_zeile_und_bricht_nie_ab(frei, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(zu_hans, "gh", FakeGh(offene=2))
    _hauptordner_auf(monkeypatch, tmp_path)
    ts._zu_hans_abgleich()
    out = capsys.readouterr()
    assert "Zu-Hans: 2 Halte" in out.out
    assert (tmp_path / zu_hans.PROTOKOLL_NAME).is_file()

    def explodiert(*a, **k):
        raise RuntimeError("kaputt")
    monkeypatch.setattr(zu_hans, "taeglich", explodiert)
    ts._zu_hans_abgleich()                                  # wirft nicht
    assert "WARNUNG: Zu-Hans-Lauf nicht gelaufen: RuntimeError: kaputt" in capsys.readouterr().err


def test_23e_board_abgleich_ruft_zu_hans_nach_dem_board(monkeypatch):
    folge = []
    monkeypatch.setattr(ts, "_wartet_abgleich", lambda: folge.append("wartet"))
    monkeypatch.setattr(ts, "_board_status_abgleich", lambda: folge.append("board"))
    monkeypatch.setattr(ts, "_zu_hans_abgleich", lambda: folge.append("zu_hans"))
    ts._board_abgleich()
    assert folge == ["wartet", "board", "zu_hans"]


# ------------------------------------------------------------------ Testfaelle 24 und 25

def test_24_ja_auftrag_schreiben_ohne_m1_m2_m4_ist_bezug_unsicher_und_offen_obergrenze():
    e, info = eintrag(867, 40)
    assert e["zitat"] == "Ja, Auftrag schreiben" and (info["wortlaut"], info["merkmal"]) == ("a", "keins")
    erg = zaehle1(echt(867), start=[867])
    h = _halt(erg, 867)
    assert (h["klasse"], h["grund"], h["ub"]) == (zz.UNSICHER, "Bezug unsicher", True)
    assert erg["a"] == 0 and erg["u"] == 1 and erg["ub"] == 1
    assert zz.spannen(erg)["offen"] == (0.0, 1.0)


def test_25_halt_von_1299_wird_ueber_zeile_und_ereignispaar_gefunden_auch_ohne_heutige_marke():
    t = echt(1299)
    assert MARKE not in t["labels"]                          # heute ohne Marke
    typen = [(e["typ"], e["createdAt"]) for e in t["events"]]
    assert ("LABELED", "2026-11-06T01:49:52Z") in typen and ("UNLABELED", "2026-11-06T02:09:59Z") in typen
    erg = zaehle1(t)
    assert erg["N"] == 1
    h = _halt(erg, 1299)
    assert h["quelle"] == "zeile" and h["anker"] == "2026-11-06T01:49:50Z"     # Zeile in #1299[13], Marke 2 s spaeter
    assert "Start-Wort für #1340" in h["wartet_zeile"]
    # nur das Ereignispaar (ohne die Zeile) fuehrt auf denselben einen Halt, nicht auf zwei
    nur_ereignis = copy.deepcopy(t)
    nur_ereignis["comments"] = []
    assert zaehle1(nur_ereignis)["N"] == 1


# ------------------------------------------------------------------ Testfall 26

def _bericht():
    return zz.bericht_text(zaehle1(echt(903), ende="2026-11-06T02:30:00Z"))


def test_26_bericht_ohne_absatz_ist_unvollstaendig_mit_allen_punkten_besteht_er():
    text = _bericht()
    assert zz.pruefe_bericht(text) == []
    assert text.index(zz.KOPF_NICHT_ERFASST) < text.index(zz.KOPF_KENNZAHLEN)    # vor jeder Zahl
    assert len(zz.PUNKTE) == 7                                # Karte Punkt 4: sieben Punkte (Auftrag nannte sechs)
    i = text.index(zz.KOPF_NICHT_ERFASST)
    k = text.index(zz.KOPF_KENNZAHLEN)
    ohne = text[:i] + text[k:]
    assert zz.pruefe_bericht(ohne)[0].startswith("Bericht unvollständig")
    for n, name in enumerate(zz.PUNKTE, 1):
        zeilen = [z for z in text.splitlines() if not z.startswith("%d. " % n)]
        maengel = zz.pruefe_bericht("\n".join(zeilen))
        assert any("Punkt %d" % n in m and "fehlt" in m for m in maengel), (n, name, maengel)
    kopf_nach = text[:i] + text[k:] + "\n" + text[i:k]
    assert any("nach den Kennzahlen" in m for m in zz.pruefe_bericht(kopf_nach))
    # ein Punkt ohne Zahl und ohne "nicht zählbar" gilt nicht
    kahl = "\n".join("3. *Antwort nur im Chat ohne Kommentar* — unbekannt" if z.startswith("3. ") else z
                     for z in text.splitlines())
    assert any("Punkt 3" in m and "ohne Zahl" in m for m in zz.pruefe_bericht(kahl))


def test_26b_bericht_nennt_alle_zahlen_des_laufs_und_beginnt_mit_dem_absatz():
    erg = zaehle1(echt(903), ende="2026-11-06T02:30:00Z")
    text = zz.bericht_text(erg)
    kopf = text.split("## Kennzahlen")[0]
    assert "Was diese Zahl nicht erfasst" in kopf
    for bezeichnung in ("Anteil unverändert durchgewinkt, über alle Halte", "offen, über alle Halte",
                        "Anteil unverändert durchgewinkt, je beantworteten Halt"):
        assert bezeichnung in text
    assert "Mehrfach-Antworten: 0" in text and "N = 2" in text


# ------------------------------------------------------------------ Testfaelle 27 bis 29, 36, 39 (feste Daten)

def _frage_t(nr, antwort_text, frage="Wartet auf Hans: Gibst Du das Go fuer E6?"):
    return _t(nr, [_frage(nr, frage), _k("2026-11-06T03:00:00Z", antwort_text, 2, nr)], labels=())


@pytest.mark.parametrize("wort,tkt", [("Go", 27), ("Ja", 28), ("a", 36)])
def test_27_28_36_nacktes_go_ja_a_am_selben_ticket_ist_m4_sicher_durchgewinkt(wort, tkt):
    erg = zaehle1(_frage_t(tkt, f"Hans 2026-11-06: „{wort}“"), start=[tkt])
    h = _halt(erg, tkt)
    assert (h["klasse"], h["bezug_merkmal"]) == (zz.DURCH, "M4")


def test_29_nennt_der_kommentar_ein_fremdes_ticket_gibt_es_kein_m4():
    erg = zaehle1(_frage_t(29, "Hans 2026-11-06: „Ja“ (Start #1299)"), start=[29])
    h = _halt(erg, 29)
    assert (h["klasse"], h["grund"], h["bezug_merkmal"]) == (zz.UNSICHER, "Bezug unsicher", "keins")
    # die eigene Ticket-Nummer ist keine fremde
    erg2 = zaehle1(_frage_t(30, "Hans 2026-11-06: „Ja“ (Ticket #30)"), start=[30])
    assert _halt(erg2, 30)["klasse"] == zz.DURCH


def test_39_skalenfrage_macht_eins_unsicher():
    skala = "Wartet auf Hans: 1 = Hans jetzt, 2 = Hans gesammelt, 3 = hätte weiterlaufen können"
    erg = zaehle1(_frage_t(39, "Hans 2026-11-06: „1“", skala), start=[39])
    h = _halt(erg, 39)
    assert h["klasse"] == zz.UNSICHER and h["skala"] is True and erg["a"] == 0
    assert "(1 Halte)" in zz.bericht_text(erg).split("7. ")[1].split("\n")[0] or "1 Halte" in zz.bericht_text(erg)


# ------------------------------------------------------------------ Testfall 30 (Ablage)

def test_30_faelle_datei_hat_je_halt_eine_zeile_mit_elf_feldern_ungekuerzt(tmp_path):
    lang = "x" * 200
    t = _t(30, [_frage(30), _k("2026-11-05T18:00:00Z",
                                f"Hans 2026-11-05 (Antwort auf „Gibst Du das Go für E6?“): „{lang}“ und mehr Text. " + "y" * 300,
                                2, 30)], labels=())
    erg = zz.zaehle([t, echt(903)], start_halte=[30], seit=SEIT, mess_ende="2026-11-06T02:30:00Z")
    assert erg["N"] == 3 and erg["mehrfach"] == 0
    md, js, fa = zz.schreibe_ablage(erg, tmp_path / "zaehlung_2026-12-03.md")
    assert fa.name == "faelle_2026-12-03.jsonl" and js.name == "zaehlung_2026-12-03.json"
    zeilen = _zeilen(fa)
    assert len(zeilen) == 3
    for z in zeilen:
        assert tuple(z) == zz.FALL_FELDER and len(z) == 11 and z["hans_korrektur"] == ""
    lang_zeile = next(z for z in zeilen if z["ticket"] == 30)
    assert lang_zeile["zitat"] == lang and len(lang_zeile["antwort_kommentar"]) > 120   # nicht gekuerzt
    assert lang_zeile["klasse"] == zz.UNSICHER and lang_zeile["unsicher_grund"] == "Freitext"
    assert lang_zeile["erkenner"] == zz.erkenner_kennzeichen() and len(lang_zeile["erkenner"]) == 12
    assert any(z["antwort_kommentar"] == echt(903)["comments"][18]["body"] for z in zeilen)
    assert "x" * 200 not in md.read_text(encoding="utf-8")        # die Tabelle kuerzt, die Datei nicht
    assert zz.pruefe_ablage(tmp_path / "zaehlung_2026-12-03.md", erg) == []
    fa.unlink()
    maengel = zz.pruefe_ablage(tmp_path / "zaehlung_2026-12-03.md", erg)
    assert maengel and maengel[0].startswith("Ablage unvollständig")


def test_30b_cli_schreibt_bericht_und_ablage_und_meldet_unvollstaendiges_mit_exit_2(frei, monkeypatch, tmp_path,
                                                                                      capsys):
    gh = FakeGh([_seite([_knoten(1, [("2026-11-05T17:00:00Z", "Wartet auf Hans: Frage A?")], ev=[("LABELED", "2026-11-05T17:00:01Z")],
                                 labels=[MARKE])], False)])
    monkeypatch.setattr(zu_hans, "gh", gh)
    ziel = tmp_path / "ablage" / "zaehlung_2026-12-03.md"
    assert zu_hans.main(["--zaehlen", "--seit", SEIT, "--bericht", str(ziel)]) == 0
    out = capsys.readouterr().out
    assert "Zaehlung seit" in out and "Dauer:" in out and "Ablage:" in out
    assert ziel.is_file() and ziel.with_suffix(".json").is_file() and (tmp_path / "ablage" / "faelle_2026-12-03.jsonl").is_file()
    assert "Was diese Zahl nicht erfasst" in ziel.read_text(encoding="utf-8")
    gh_args = gh.graphql()[0]
    assert "since=%s" % SEIT in gh_args and "owner={owner}" in gh_args and "name={repo}" in gh_args


# ------------------------------------------------------------------ Testfall 31 (Regression gegen die weite M4-Fassung)

@pytest.mark.parametrize("nr,i", [(1008, 6), (1008, 8), (1008, 12), (1169, 4), (891, 6), (891, 12), (1004, 8)])
def test_31_sieben_fehlzuordnungen_zaehlen_nie_als_durchgewinkt_oder_geaendert(nr, i):
    e, info = eintrag(nr, i)
    assert e is not None and info["merkmal"] == "keins"
    # Ohne belegten Bezug beendet der Eintrag nie einen Halt als durchgewinkt/geaendert (andere Kommentare des
    # Tickets duerfen Halte sicher beenden; hier zaehlt nur, was dieser Kommentar ausloest).
    url = echt(nr)["comments"][i]["url"]
    erg = zaehle1(echt(nr), start=[nr], seit=FRUEH)
    von_diesem = [h for h in erg["halte"] if h["link"] == url]
    assert all(h["klasse"] == zz.UNSICHER and h["grund"] == "Bezug unsicher" for h in von_diesem), von_diesem


# ------------------------------------------------------------------ Testfall 32 (mehr als 100 Marken-Ereignisse)

def _ereignis(i):
    return {"event": "labeled" if i % 2 == 0 else "unlabeled", "label": {"name": MARKE},
            "created_at": "2026-11-05T%02d:%02d:00Z" % (17 + i // 60, i % 60)}


def test_32_ticket_mit_mehr_als_100_ereignissen_wird_vollstaendig_nachgelesen(monkeypatch):
    import schlank_messung

    def nie(*a, **k):
        raise AssertionError("holen_ereignisse (nur ein GET) darf hier nicht gerufen werden")
    monkeypatch.setattr(schlank_messung, "holen_ereignisse", nie)
    seiten = [[_ereignis(i) for i in range(p * 100, p * 100 + 100)] for p in range(3)]
    seiten[1].append({"event": "commented", "created_at": "2026-11-05T20:00:00Z"})          # fremdes Ereignis
    seiten[2].append({"event": "labeled", "label": {"name": "andere"}, "created_at": "2026-11-05T20:00:00Z"})
    gh = FakeGh([_seite([_knoten(1123, ev=[("LABELED", "2026-11-05T17:00:00Z")], ev_mehr=True)], False)],
                reaktion={"rest": lambda args: json.dumps(seiten)})
    tickets = zu_hans.lies_verlauf(SEIT, gh_fn=gh)
    assert len(tickets[0]["events"]) == 300                    # nur die Marke, alle drei Seiten
    rest = next(a for a in gh.aufrufe if a[0] == "api" and "events" in a[1])
    assert "--paginate" in rest and "--slurp" in rest and "per_page=100" in rest[1]
    assert tickets[0]["events"] == sorted(tickets[0]["events"], key=lambda e: e["createdAt"])
    assert not any(a[:2] == ("issue", "view") for a in gh.aufrufe)


def test_32b_lesefehler_auf_einer_folgeseite_ist_nicht_messbar():
    def seite_kaputt(args):
        raise SystemExit("ABBRUCH: `gh api` fehlgeschlagen: HTTP 502 auf Seite 2")
    gh = FakeGh([_seite([_knoten(1123, ev_mehr=True)], False)], reaktion={"rest": seite_kaputt})
    with pytest.raises(zu_hans.NichtMessbar, match="NICHT MESSBAR: gh-Lesefehler.*Seite 2"):
        zu_hans.lies_verlauf(SEIT, gh_fn=gh)
    gh2 = FakeGh([_seite([_knoten(1123, ev_mehr=True)], False)], reaktion={"rest": lambda a: json.dumps({"x": 1})})
    with pytest.raises(zu_hans.NichtMessbar, match="NICHT MESSBAR"):
        zu_hans.lies_verlauf(SEIT, gh_fn=gh2)


def test_32c_mehr_als_100_kommentare_werden_mit_issue_view_vollstaendig_nachgelesen():
    voll = {"comments": [{"author": {"login": "konto"}, "body": "k%d" % i, "createdAt": "2026-11-05T17:%02d:00Z" % (i % 60),
                          "url": "u/%d" % i} for i in range(150)]}
    gh = FakeGh([_seite([_knoten(7, komm=[("2026-11-05T17:00:00Z", "a")], komm_mehr=True)], False)],
                reaktion={("issue", "view"): json.dumps(voll)})
    tickets = zu_hans.lies_verlauf(SEIT, gh_fn=gh)
    assert len(tickets[0]["comments"]) == 150
    assert ("issue", "view", "7", "--json", "comments") in gh.aufrufe


# ------------------------------------------------------------------ Testfaelle 33 bis 38, 40

def test_33_1340_marke_noch_gesetzt_ohne_antwort_am_ticket_ist_offen():
    erg = zz.zaehle([echt(1340), echt(903)], start_halte=[], seit=SEIT, mess_ende="2026-11-06T02:30:00Z")
    h = _halt(erg, 1340)
    assert (h["klasse"], h["anker"]) == (zz.OFFEN, "2026-11-06T02:23:23Z") and h["ende"] is None


def test_34_ticket_nach_dem_anker_geschlossen_ohne_hans_wort_ist_unsicher_ohne_wortlaut():
    t = _t(34, [_frage(34)], state="CLOSED", closed="2026-11-05T19:00:00Z", labels=())
    h = _halt(zaehle1(t, start=[34]), 34)
    assert (h["klasse"], h["grund"], h["ende"]) == (zz.UNSICHER, "beantwortet ohne Wortlaut", "2026-11-05T19:00:00Z")
    # geschlossen erst nach dem Mess-Ende: noch offen
    spaet = _t(35, [_frage(35)], state="CLOSED", closed="2026-11-06T13:00:00Z", labels=())
    assert _halt(zaehle1(spaet, start=[35]), 35)["klasse"] == zz.OFFEN


def test_35_start_halt_486_fehlt_in_der_abfrage_und_ist_offen_im_nenner():
    erg = zz.zaehle([], start_halte=[486], seit=SEIT, mess_ende=ENDE)
    assert (erg["N"], erg["o"]) == (1, 1) and _halt(erg, 486)["klasse"] == zz.OFFEN
    assert erg["stat"]["start_nicht_in_abfrage"] == 1


def test_37_andere_ziffer_ist_unsicher_wahl_des_plan_helfers():
    e, info = eintrag(909, 9)
    assert e["zitat"] == "2"
    assert (info["wortlaut"], info["grund"]) == ("u", "Ziffer")


def test_38_eins_mit_fremden_ticket_nummern_ist_bezug_unsicher():
    e, info = eintrag(817, 25)
    assert e["zitat"] == "1" and info["wortlaut"] == "a" and info["merkmal"] == "keins"


def test_40_erstes_zitat_zaehlt_das_spaetere_eins_macht_den_eintrag_nicht_durchgewinkt():
    e, info = eintrag(891, 8)
    assert len(e["zitat"]) > 120 and e["zitat"].startswith("Z3: Ich würde es doch nochmal")
    assert (info["wortlaut"], info["grund"]) == ("u", "Freitext")


# ------------------------------------------------------------------ Testfall 41 (hans_korrektur)

def _unsicher_fall(tmp_path, monkeypatch):
    knoten = [_knoten(n, [("2026-11-05T17:00:00Z", "Wartet auf Hans: Frage %d?" % n),
                          ("2026-11-05T18:00:00Z", "Hans 2026-11-05 (Antwort auf „Frage?“): „2“")], labels=[MARKE])
              for n in (11, 12)]
    monkeypatch.setattr(zu_hans, "gh", FakeGh([_seite(knoten, False)] * 4))
    monkeypatch.setattr(zu_hans, "lies_start_halte", lambda pfad=None: [11, 12])
    ziel = tmp_path / "zaehlung_2026-12-03.md"
    assert zu_hans.main(["--zaehlen", "--seit", SEIT, "--bericht", str(ziel)]) == 0
    return tmp_path / "faelle_2026-12-03.jsonl"


def test_41_korrektur_macht_unsicher_zu_durchgewinkt_und_ein_falscher_wert_ist_ein_lauter_fehler(
        tmp_path, monkeypatch, capsys):
    faelle = _unsicher_fall(tmp_path, monkeypatch)
    capsys.readouterr()
    zeilen = _zeilen(faelle)
    assert [z["klasse"] for z in zeilen] == [zz.UNSICHER, zz.UNSICHER]
    basis = zu_hans.zaehlen(seit=SEIT, korrektur=None)
    assert (basis["a"], basis["u"]) == (0, 2)
    ohne_feld = zu_hans.zaehlen(seit=SEIT, korrektur=str(faelle))
    assert (ohne_feld["a"], ohne_feld["u"]) == (0, 2)                  # leeres Feld: Zahlen unveraendert
    zeilen[0]["hans_korrektur"] = "durch"
    faelle.write_text("\n".join(json.dumps(z, ensure_ascii=False) for z in zeilen) + "\n", encoding="utf-8")
    korr = zu_hans.zaehlen(seit=SEIT, korrektur=str(faelle))
    assert (korr["a"], korr["u"], korr["N"]) == (1, 1, 2)
    assert _halt(korr, 11)["klasse"] == zz.DURCH and _halt(korr, 11)["hans_korrektur"] == "durch"
    for wert, klasse in (("geaendert", zz.GEAENDERT), ("offen", zz.OFFEN)):
        zeilen[0]["hans_korrektur"] = wert
        faelle.write_text("\n".join(json.dumps(z, ensure_ascii=False) for z in zeilen) + "\n", encoding="utf-8")
        assert _halt(zu_hans.zaehlen(seit=SEIT, korrektur=str(faelle)), 11)["klasse"] == klasse
    zeilen[0]["hans_korrektur"] = "durch"
    zeilen[1]["hans_korrektur"] = "foo"
    faelle.write_text("\n".join(json.dumps(z, ensure_ascii=False) for z in zeilen) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="hans_korrektur ungueltig.*foo"):
        zz.lies_korrektur(faelle)
    assert zu_hans.main(["--zaehlen", "--seit", SEIT, "--korrektur", str(faelle)]) == 2
    err = capsys.readouterr().err
    assert "foo" in err and "ABBRUCH" in err
    # ein Eintrag ohne passenden Halt ist ebenfalls laut
    zeilen[1]["hans_korrektur"] = ""
    zeilen[0]["halt_anker"] = "2026-01-01T00:00:00Z"
    faelle.write_text("\n".join(json.dumps(z, ensure_ascii=False) for z in zeilen) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="ohne passenden Halt"):
        zu_hans.zaehlen(seit=SEIT, korrektur=str(faelle))


# ------------------------------------------------------------------ Querschnitt: keine schreibenden Aufrufe, Idempotenz

def test_kein_schreibender_gh_aufruf_im_neuen_code():
    import re
    muster = re.compile(r"issue[\s\",']+(edit|comment|create|close|reopen)|api[\s\",']+-X|--method\s+(POST|PUT|PATCH|DELETE)")
    for name in ("zu_hans_zaehlung.py", "zu_hans.py"):
        quelle = (_REPO_ROOT / "scripts" / name).read_text(encoding="utf-8")
        assert not muster.search(quelle), name


def test_zaehlung_haengt_nur_vom_stand_ab_nicht_vom_vorlauf():
    a = zz.zaehle([echt(903), echt(1340)], start_halte=[], seit=SEIT, mess_ende=ENDE)
    b = zz.zaehle([echt(1340), echt(903)], start_halte=[], seit=SEIT, mess_ende=ENDE)
    assert a["halte"] == b["halte"]
    assert [h["ticket"] for h in a["halte"]] == sorted(h["ticket"] for h in a["halte"])


def test_ticket_aus_graphql_nimmt_nur_die_wartet_marke():
    n = _knoten(5, ev=[("LABELED", "2026-11-05T17:00:00Z")])
    n["timelineItems"]["nodes"].append({"__typename": "LabeledEvent", "createdAt": "2026-11-05T17:01:00Z",
                                        "label": {"name": "andere"}})
    t, _a, _b = zu_hans.ticket_aus_graphql(n)
    assert t["events"] == [{"typ": "LABELED", "createdAt": "2026-11-05T17:00:00Z"}]
    assert t["comments"] == [] and t["labels"] == []


def test_start_halte_kommen_aus_den_schluesseln_der_gold_liste():
    start = zu_hans.lies_start_halte()
    assert len(start) == 28 and 486 in start and 1289 in start


def test_runde2_antwort_an_anderem_ticket_wird_nie_zugeordnet():
    for body in ("Hans' Antwort auf #903: „Ja, alle drei“", "Hans im Chat #903: „Ja, alle drei“"):
        assert zz.antwort_eintrag({"body": body, "createdAt": "2026-11-06T01:00:00Z"}, 1340) is None


@pytest.mark.parametrize("z", ["1,", "Ja,", "a;", "Go,"])
def test_runde2_reine_zustimmung_mit_komma_ist_durchgewinkt(z):
    assert zz.klassifiziere(z)[0] == "a"
    assert zz.bezug_merkmal("x", 1, z, False) == "M4"


def test_runde3_antwort_auf_fremdes_ticket_nachgestellt_wird_nie_zugeordnet():
    body = "Hans 2026-11-06: „Ja“ (Antwort auf Dach #903)"
    assert zz.antwort_eintrag({"body": body, "createdAt": "2026-11-06T10:00:00Z"}, 1340) is None


@pytest.mark.parametrize("z", ["(Ja)", "1!", "[a]", "„Go“.", "(1)"])
def test_runde3_klammern_und_satzzeichen_werden_entfernt(z):
    assert zz.klassifiziere(z)[0] == "a"
    assert zz.bezug_merkmal("x", 1, z, False) == "M4"


@pytest.mark.parametrize("z", ["Go mit einem Zusatz", "Go mit einem Zusätzen", "Ja mit Zusatz"])
def test_runde3_zusatz_im_singular_ist_geaendert(z):
    assert zz.klassifiziere(z)[0] == "b"


@pytest.mark.parametrize("zitat,klasse,merkmal", [
    ("(Ja)", zz.DURCH, "M4"), ("1!", zz.DURCH, "M4"),
    ("Ja,", zz.DURCH, "M4"), ("1: (Ja)", zz.DURCH, "M4"),
    ("[a]", zz.DURCH, "M4"), ("1 - (Go)", zz.DURCH, "M4"),
    ("Ja (1)", zz.DURCH, "M4"),
    ("Go mit einem Zusatz", zz.GEAENDERT, "M1"),
    ("Ja mit Zusätzen", zz.GEAENDERT, "M1"),
])
def test_nachbesserung_klassifizierung_im_ganzen_halt(zitat, klasse, merkmal):
    bezug = " (Antwort auf „Gibst Du das Go fuer E6?“)" if merkmal == "M1" else ""
    t = _t(1340, [_frage(1340), _k("2026-11-06T10:00:00Z",
           f"Hans 2026-11-06{bezug}: „{zitat}“", 2, 1340)])
    erg = zaehle1(t)
    assert erg["N"] == 1
    h = _halt(erg, 1340)
    assert (h["klasse"], h["bezug_merkmal"], erg["u"], erg["ub"]) == (klasse, merkmal, 0, 0)


@pytest.mark.parametrize("entfernt", [False, True])
@pytest.mark.parametrize("quelle", ["Hans' Antwort auf #903", "Hans im Chat #903"])
def test_nachbesserung_fremdantwort_im_ganzen_halt(entfernt, quelle):
    events = [{"typ": "UNLABELED", "createdAt": "2026-11-06T11:00:00Z"}] if entfernt else []
    t = _t(1340, [_frage(1340), _k("2026-11-06T10:00:00Z", f"{quelle}: „Ja, alle drei“", 2, 1340)],
           labels=() if entfernt else (MARKE,), events=events)
    h = _halt(zaehle1(t), 1340)
    assert h["klasse"] == (zz.UNSICHER if entfernt else zz.OFFEN)
    assert h["grund"] == (zz.GRUND_OHNE_WORTLAUT if entfernt else "")


def test_nachbesserung_bericht_beginnt_mit_grenzen_der_messung():
    text = zz.bericht_text(zaehle1(_t(1, [_frage(1)])))
    assert text.startswith(zz.KOPF_NICHT_ERFASST)
    assert "Antwort-Einträge ohne offene Frage: 0" in text


def test_runde2_korrektur_datei_ohne_pflichtfeld_ist_lauter_fehler(tmp_path):
    f = tmp_path / "faelle.jsonl"
    f.write_text('{"hans_korrektur": "durch"}\n', encoding="utf-8")
    with pytest.raises(ValueError):
        zz.lies_korrektur(str(f))


@pytest.mark.parametrize("wort", ["1", "a", "1!"])
@pytest.mark.parametrize("abstand", [121, 500, 2000])
def test_runde4_lange_skalenfrage_ist_keine_zustimmung(wort, abstand):
    frage = "Wartet auf Hans: 1 = Hans jetzt: " + "Entscheidung " * abstand + "; 2 = Hans gesammelt."
    t = _t(1340, [_frage(1340, text=frage),
                  _k("2026-11-06T10:00:00Z", f"Hans 2026-11-06: „{wort}“", 2, 1340)])
    erg = zaehle1(t)
    h = _halt(erg, 1340)
    assert (erg["N"], erg["a"], erg["u"], erg["ub"]) == (1, 0, 1, 1)
    assert (h["klasse"], h["bezug_merkmal"], h["skala"]) == (zz.UNSICHER, "keins", True)
    assert zz.spannen(erg)["durchgewinkt"][0] == 0
    assert "unsicher (1 Halte)" in zz.bericht_text(erg)


@pytest.mark.parametrize("antwort", [False, True])
def test_runde4_start_mit_nichts_behaelt_anker_und_neue_frage_ist_eigener_halt(antwort):
    komm = [_k("2026-11-05T15:00:00Z", "Wartet auf Hans: Nichts", 1, 1123),
            _frage(1123, text="Wartet auf Hans: Neue Frage?")]
    if antwort:
        komm.append(_k("2026-11-06T10:00:00Z", "Hans 2026-11-06: „Ja“", 3, 1123))
    erg = zaehle1(_t(1123, komm), start=[1123])
    assert erg["N"] == 2
    start, neu = erg["halte"]
    assert (start["anker"], start["wartet_zeile"], start["quelle"]) == (SEIT, "", "start")
    assert (neu["anker"], neu["wartet_zeile"], neu["quelle"]) == (
        "2026-11-05T17:00:00Z", "Neue Frage?", "zeile")
    assert erg["stat"]["marke_ohne_zeile"] == 1
    assert (erg["a"], erg["o"], erg["mehrfach"]) == ((1, 0, 0) if antwort else (0, 2, 0))
    assert [zz.fall_zeile(h)["halt_anker"] for h in erg["halte"]] == [SEIT, neu["anker"]]


# ------------------------------------------------------------------ Korrektur-Runde W-RG-3b (Audit + Handpruefung)
# Echte Faelle aus `fixtures/zaehlung_tickets_fix.json` (Stand 2026-11-06 23:00Z); jeder Test nennt den Fall im Namen.

FIX = json.loads((Path(__file__).parent / "fixtures" / "zaehlung_tickets_fix.json").read_text(encoding="utf-8"))
ENDE_FIX = "2026-11-06T23:00:00Z"


def echt2(nr):
    return copy.deepcopy(FIX[str(nr)])


def zaehle2(nr, start=()):
    return zz.zaehle([echt2(nr)], start_halte=start, seit=SEIT, mess_ende=ENDE_FIX)


def _anker(erg, nr):
    return [h["anker"] for h in erg["halte"] if h["ticket"] == nr]


# --- 1. Doppelter Halt -------------------------------------------------------------------------------------------

def test_fix1_marke_und_zeile_ein_halt_1340_marke_vor_der_zeile():
    erg = zaehle2(1340)
    assert _anker(erg, 1340) == ["2026-11-06T02:23:23Z"]               # nicht auch 02:23:24Z (die Zeile)
    h = _halt(erg, 1340)
    assert h["wartet_zeile"].startswith("Abnahme von Kopf-Form und Beispielen")


def test_fix1_marke_und_zeile_ein_halt_1363_und_1358():
    a = _anker(zaehle2(1363), 1363)
    assert "2026-11-06T17:13:34Z" in a and "2026-11-06T17:13:36Z" not in a     # Zeile 2 s nach der Marke
    a = _anker(zaehle2(1358), 1358)
    assert "2026-11-06T04:05:12Z" in a and "2026-11-06T04:05:57Z" not in a     # Zeile 45 s nach der Marke
    assert "2026-11-06T04:06:33Z" in a                                         # eine wirklich neue Zeile bleibt ein Halt


def test_fix1_zeile_vor_der_marke_ist_derselbe_halt_wie_marke_vor_der_zeile():
    zeile = _k("2026-11-06T10:00:00Z", "Wartet auf Hans: Gibst Du das Go fuer E6?", 1, 7)
    for zeit in ("2026-11-06T10:00:02Z", "2026-11-06T09:59:58Z"):
        marke = {"typ": "LABELED", "createdAt": zeit}
        erg = zz.zaehle([_t(7, [zeile], events=[marke], labels=())], seit=SEIT, mess_ende=ENDE)
        assert erg["N"] == 1, zeit
        assert erg["halte"][0]["wartet_zeile"] == "Gibst Du das Go fuer E6?"


def test_fix1_marken_paare_ohne_zeile_bleiben_je_ein_halt_1289_1384():
    erg = zaehle2(1289, start=[1289])
    # Marken-Paare ohne Wartet-Zeile bleiben je ein Halt (Karte Punkt 2): die vier Marken ab 01:28Z fehlen nicht
    assert _anker(erg, 1289) == [SEIT, "2026-11-06T01:28:58Z", "2026-11-06T03:34:40Z", "2026-11-06T03:50:27Z",
                                 "2026-11-06T03:56:44Z"]


def test_fix1_marken_paar_ohne_zeile_audit_gegenprobe_und_1384():
    ev = [{"typ": "LABELED", "createdAt": "2026-11-06T10:00:00Z"}, {"typ": "UNLABELED", "createdAt": "2026-11-06T11:00:00Z"},
          {"typ": "LABELED", "createdAt": "2026-11-07T10:00:00Z"}]
    erg = zz.zaehle([_t(7, events=ev)], seit=SEIT, mess_ende="2026-11-07T12:00:00Z")
    assert (erg["N"], erg["u"], erg["o"]) == (2, 1, 1)
    erg = zaehle2(1384)
    assert _anker(erg, 1384) == ["2026-11-06T19:02:15Z", "2026-11-06T21:55:48Z"]
    assert [h["klasse"] for h in erg["halte"]] == [zz.UNSICHER, zz.OFFEN]


def test_fix1_marke_nach_entfernen_bei_weiter_offener_kommentar_zeile_ist_derselbe_halt():
    frage = _k("2026-11-06T10:00:00Z", "Wartet auf Hans: Gibst Du das Go fuer E6?", 1, 7)
    ev = [{"typ": "LABELED", "createdAt": "2026-11-06T10:00:01Z"}, {"typ": "UNLABELED", "createdAt": "2026-11-06T11:00:00Z"},
          {"typ": "LABELED", "createdAt": "2026-11-06T11:30:00Z"}, {"typ": "UNLABELED", "createdAt": "2026-11-06T12:00:00Z"}]
    erg = zz.zaehle([_t(7, [frage], events=ev, labels=())], seit=SEIT, mess_ende=ENDE)
    assert erg["N"] == 1 and erg["halte"][0]["ende"] == "2026-11-06T12:00:00Z"
    # Zeile steht nur im Ticket-Text (heutiger Stand, nicht der Stand zur Marke): zaehlt nicht als Kommentar-Zeile
    erg = zz.zaehle([_t(7, [], events=ev, labels=(), body="## Wartet auf Hans\nGibst Du das Go?")], seit=SEIT, mess_ende=ENDE)
    assert erg["N"] == 2 and all(h["wartet_zeile"] == "" for h in erg["halte"])


def test_fix1_1366_marke_nimmt_nicht_den_text_aus_dem_heutigen_ticket_text():
    erg = zaehle2(1366)
    assert _anker(erg, 1366) == ["2026-11-06T05:26:41Z", "2026-11-06T20:27:10Z"]
    assert _halt(erg, 1366)["wartet_zeile"].startswith("Abnahme der fünf W4-Beispiele")


def test_fix1_marke_neu_gesetzt_nach_nichts_neues_ist_derselbe_halt_1348():
    erg = zaehle2(1348)
    assert _anker(erg, 1348) == ["2026-11-06T04:06:05Z", "2026-11-06T18:38:11Z"]   # 05:55:59Z ist kein eigener Halt mehr
    assert _halt(erg, 1348, 0)["ende"] == "2026-11-06T06:16:55Z"       # „Nichts neues (… bleibt offen)“ beendet nicht


def test_fix1_hans_wort_zwischen_entfernen_und_setzen_oder_neue_zeile_macht_einen_neuen_halt():
    frage = _k("2026-11-06T10:00:00Z", "Wartet auf Hans: Gibst Du das Go fuer E6?", 1, 7)
    ev = [{"typ": "LABELED", "createdAt": "2026-11-06T10:00:01Z"},
          {"typ": "UNLABELED", "createdAt": "2026-11-06T11:00:00Z"},
          {"typ": "LABELED", "createdAt": "2026-11-06T11:30:00Z"}]
    ohne_wort = zz.zaehle([_t(7, [frage], events=ev)], seit=SEIT, mess_ende=ENDE)
    assert ohne_wort["N"] == 1 and ohne_wort["o"] == 1                  # entfernt und wieder gesetzt = noch offen
    mit_wort = _k("2026-11-06T11:10:00Z", "Hans 2026-11-06: „Daneben bis W9“", 2, 7)
    r = zz.zaehle([_t(7, [frage, mit_wort], events=ev)], seit=SEIT, mess_ende=ENDE)
    assert r["N"] == 2
    neue_zeile = _k("2026-11-06T11:10:00Z", "Wartet auf Hans: Welche Folgearbeit startet?", 2, 7)
    r = zz.zaehle([_t(7, [frage, neue_zeile], events=ev)], seit=SEIT, mess_ende=ENDE)
    assert r["N"] == 2


# --- 2. Frage-Abgleich fuer M1 -----------------------------------------------------------------------------------

def test_fix2_m2_wiegt_schwerer_als_der_abgleich_903_25_und_33():
    erg = zaehle2(903)
    klasse = {h["anker"]: (h["klasse"], h["bezug_merkmal"]) for h in erg["halte"]}
    # Mehrere offene Zeilen, eine Antwort: die Frage, die sie nennt, traegt die Klasse; die anderen sind „Bezug unsicher“
    # (Zeilen 23/24/28 der ersten Handpruefung stehen damit nicht mehr als durchgewinkt da)
    for anker in ("2026-11-06T02:38:21Z", "2026-11-06T02:58:45Z", "2026-11-06T05:56:05Z", "2026-11-06T18:30:34Z"):
        assert klasse[anker] == (zz.UNSICHER, "keins"), anker
    assert klasse["2026-11-06T03:07:54Z"] == (zz.DURCH, "M1")
    assert klasse["2026-11-06T19:08:50Z"] == (zz.DURCH, "M1")
    assert klasse["2026-11-06T20:36:10Z"] == (zz.DURCH, "M1")


def test_fix2_antwort_auf_andere_frage_sperrt_m4_und_m1_aber_nie_m2():
    body = "Hans 2026-11-06: „Ja“ (Antwort auf „Stimmt diese Richtung für den Classifier?“)"
    assert zz.bezug_merkmal(body, 1, "Ja", False, "Start-Wort für das Ziel-Ticket.") == "keins"     # kein M4
    assert zz.bezug_merkmal(body, 1, "Ja", False, "Stimmt die Richtung des Classifiers?") == "M1"
    assert zz.bezug_merkmal(body, 1, "Ja", False, "") == "M1"           # Zeile unbekannt: nichts zu vergleichen
    assert zz.bezug_merkmal(body + "\n\nWartet auf Hans: Nichts", 1, "Ja", False, "Start-Wort") == "M2"


def test_fix2_kennungen_go_fuer_e6_ist_nicht_go_fuer_e7():
    zeile = "Gibst Du das Go für E6?"
    assert not zz.frage_passt("Gibst Du das Go für E7?", zeile)
    assert zz.frage_passt("Gibst Du das Go für E6?", zeile)
    assert zz.frage_passt("Gibst Du das Go für E6?", "Go für E6 und E7?")        # jede genannte Kennung steht in der Zeile
    assert not zz.frage_passt("Soll W1 (#1363) starten?", "Soll W1 (#1364) starten?")
    body = "Hans 2026-11-06 (Antwort auf „Gibst Du das Go für E7?“): „Ja“"
    assert zz.bezug_merkmal(body, 1, "Ja", False, zeile) == "keins"


def test_fix2_1358_antwort_auf_andere_frage_falscher_link_63_64():
    erg = zaehle2(1358)
    je = {h["anker"]: h for h in erg["halte"]}
    for anker, link_ende in (("2026-11-06T04:22:31Z", "6676922847"), ("2026-11-06T04:32:28Z", "6677121040")):
        h = je[anker]
        assert (h["klasse"], h["grund"]) == (zz.UNSICHER, "Bezug unsicher")
        assert h["link"].endswith(link_ende)                            # der Kommentar, der wirklich antwortet
    assert (je["2026-11-06T05:36:58Z"]["klasse"], je["2026-11-06T05:36:58Z"]["bezug_merkmal"]) == (zz.DURCH, "M1")


def test_fix2_passt_wert_und_abgrenzung():
    assert zz.PASST_MIN == 0.25
    assert zz.frage_passt("Soll W1 (#1363) starten, mit Energie-Vorrat als Rangfolge?",
                          "E7 (Rangfolge bei Zeitende: Energie-Vorrat oder -Erzeugung), Start von W1 (#1363).")
    assert not zz.frage_passt("Soll W1 (#1363) starten, mit Energie-Vorrat als Rangfolge?",
                              "Frage 1 Siegbedingung; 2D oder 3D; Weg und Engine für die Probe.")
    assert not zz.frage_passt("", "irgendeine Zeile")                    # ohne Inhaltswoerter passt nichts
    # echte Paare ohne M2: 0,25 und 0,29 gehoeren zur Frage (Handpruefung), 0,14 und 0,20 nicht
    assert zz.frage_passt("Stimmt diese Richtung für den Classifier?", "Neuplanung Kern. Der Classifier ordnet ein.")
    assert not zz.frage_passt("Nimmst Du den Bauplan mit neuem Z1, Feldern und Beispielen wie empfohlen ab?",
                              "Darf der Einbau des Classifiers warten?")


# --- 3. Zitat in einfachen Anfuehrungszeichen ---------------------------------------------------------------------

def test_fix3_einfache_anfuehrungszeichen_1308_und_1339():
    erg = zaehle2(1308)
    je = {h["anker"]: h for h in erg["halte"]}
    for anker, wort in (("2026-11-06T02:57:57Z", "Ja, bauen"), ("2026-11-06T04:40:50Z", "Ja, landen")):
        assert (je[anker]["klasse"], je[anker]["zitat"], je[anker]["bezug_merkmal"]) == (zz.DURCH, wort, "M2")
    e = zz.antwort_eintrag(echt2(1339)["comments"][7], 1339)            # Satzmitte: „Nichts. Hans 2026-11-06: 'Ja, beides'“
    assert e["zitat"] == "Ja, beides"


def test_fix3_apostroph_im_wort_ist_kein_zitat():
    k = {"createdAt": "2026-11-06T10:00:00Z", "body": "Hans' Abnahme 2026-11-06: „Ja, los“ und Hans' Wort gilt"}
    assert zz.antwort_eintrag(k, 1)["zitat"] == "Ja, los"
    k = {"createdAt": "2026-11-06T10:00:00Z", "body": "Hans' Wort im Chat gilt, ohne Zitat"}
    assert zz.antwort_eintrag(k, 1)["zitat"] is None                      # der Apostroph eroeffnet kein Zitat


# --- 4. Form "Abnahme <Welle>, Hans ..." ----------------------------------------------------------------------------

def test_fix4_abnahme_welle_komma_hans_1009():
    k = echt2(1009)["comments"][5]
    assert k["body"].startswith("Abnahme W-ABBAU-11, Hans 2026-11-06")
    e = zz.antwort_eintrag(k, 1009)
    assert e["form"] == "zeile" and e["zitat"] == "1: Alle Empfehlungen"
    erg = zaehle2(1009, start=[1009])
    assert erg["o"] == 0                                                 # beide Halte sind beantwortet, nicht offen
    assert all(h["zitat"] == "1: Alle Empfehlungen" for h in erg["halte"])


# --- 5. Marke kurz vor Hans' Antwort entfernt ----------------------------------------------------------------------

def test_fix5_antwort_kurz_nach_dem_entfernen_der_marke_1340_1339_1383():
    h = _halt(zaehle2(1340), 1340)
    assert (h["klasse"], h["bezug_merkmal"], h["zitat"], h["ende"]) == (
        zz.DURCH, "M2", "Ja, abgenommen", "2026-11-06T02:37:54Z")
    h1339 = zaehle2(1339)["halte"]
    assert [(h["klasse"], h["zitat"], h["ende"]) for h in h1339] == [
        (zz.UNSICHER, "Ja, beides", "2026-11-06T20:57:54Z"), (zz.DURCH, "Ja, beides", "2026-11-06T20:57:54Z")]
    h = _halt(zaehle2(1383), 1383)                                       # Wortlaut ohne Bezug: unsicher, aber beantwortet
    assert (h["klasse"], h["grund"], h["zitat"]) == (zz.UNSICHER, "Bezug unsicher", "Beide starten")
    assert h["ende"] == "2026-11-06T19:09:45Z" and not h["ub"]


@pytest.mark.parametrize("sekunden,klasse", [(60, zz.DURCH), (61, zz.UNSICHER)])
def test_fix5_fenster_60_sekunden(sekunden, klasse):
    assert zz.ANTWORT_FENSTER_S == 60
    frage = _k("2026-11-06T10:00:00Z", "Wartet auf Hans: Gibst Du das Go fuer E6?", 1, 7)
    ev = [{"typ": "LABELED", "createdAt": "2026-11-06T10:00:01Z"},
          {"typ": "UNLABELED", "createdAt": "2026-11-06T11:00:00Z"}]
    zeit = datetime(2026, 11, 6, 11, 0, 0, tzinfo=timezone.utc) + timedelta(seconds=sekunden)
    antwort = _k(zeit.strftime("%Y-%m-%dT%H:%M:%SZ"), "Hans 2026-11-06: „Ja“\n\nWartet auf Hans: Nichts", 2, 7)
    h = _halt(zz.zaehle([_t(7, [frage, antwort], events=ev, labels=())], seit=SEIT, mess_ende=ENDE), 7)
    assert h["klasse"] == klasse
    if klasse == zz.UNSICHER:
        assert h["grund"] == zz.GRUND_OHNE_WORTLAUT


# --- 6. "Wortlaut: ..." im Entscheid-Block -------------------------------------------------------------------------

def test_fix6_entscheid_block_mit_wortlaut_ist_antwort_eintrag_nacktes_wortlaut_nicht():
    t = echt2(1358)
    e = zz.antwort_eintrag(t["comments"][11], 1358)
    assert e["form"] == "zeile" and e["zitat"] == "Ja, W1 starten"
    e = zz.antwort_eintrag(t["comments"][15], 1358)
    assert e["zitat"].startswith("2 - wir kennen ja den Fehler")
    k = {"createdAt": "2026-11-06T10:00:00Z", "body": "Regel-Entwurf\nWortlaut: „Selbstlauf: aus“ gilt je Set."}
    assert zz.antwort_eintrag(k, 1) is None                              # ohne den Entscheid-Kopf kein Antwort-Eintrag
    alt = {"createdAt": "2026-11-06T10:00:00Z", "body": "## Entscheid 2026-10-01 (ticket-1)\nWortlaut: „Ja“"}
    assert zz.antwort_eintrag(alt, 1) is None                            # Altzitat (Datum) bleibt ausgeschlossen


# --- 7. Kleine Audit-Hinweise ---------------------------------------------------------------------------------------

def test_fix7_nur_1a_zaehlt_jeder_halt_dessen_klasse_allein_auf_1_oder_a_beruht():
    t = _t(7, [_frage(7), _k("2026-11-06T10:00:00Z", "Hans 2026-11-06: „1“", 2, 7)])
    h = _halt(zaehle1(t), 7)
    assert (h["klasse"], h["bezug_merkmal"], h["nur_1a"]) == (zz.DURCH, "M4", True)
    t = _t(8, [_frage(8), _k("2026-11-06T10:00:00Z", "Hans 2026-11-06: „1“\n\nWartet auf Hans: Nichts", 2, 8)])
    h = _halt(zaehle1(t), 8)
    assert (h["klasse"], h["bezug_merkmal"], h["nur_1a"]) == (zz.DURCH, "M2", True)     # gleich welcher Bezug
    assert "1 Halte zählen nur wegen" in zz.bericht_text(zaehle1(t))
    e = eintrag(1299, 6)[1]
    assert (e["wortlaut"], e["merkmal"], e["nur_1a"]) == ("a", "M2", True)           # #1299[6] zaehlt mit
    t = _t(9, [_frage(9), _k("2026-11-06T10:00:00Z", "Hans 2026-11-06: „Ja, alle drei“", 2, 9)])
    assert _halt(zaehle1(t), 9)["nur_1a"] is False


@pytest.mark.parametrize("quelle", ["Chat", "Mini", "Planer"])
def test_fix7_berichtspunkt_1_zaehlt_antwort_eintraege_nicht_bloss_chat_nennungen(quelle):
    frage = _frage(7)
    nur_nennung = _k("2026-11-06T10:00:00Z", "Hans hat im Mini #903 nichts gesagt, siehe Chat #903.", 2, 7)
    uebernahme = _k("2026-11-06T10:05:00Z", "Hans' Antwort auf #903: „Ja, alle drei“", 3, 7)
    antwort = _k("2026-11-06T10:10:00Z", f"Hans 2026-11-06 ({quelle} #903): „Go“", 4, 7)
    erg = zaehle1(_t(7, [frage, nur_nennung, uebernahme, antwort]))
    assert erg["stat"]["anderer_chat"] == 2                              # Uebernahme und Antwort-Eintrag, nicht die Nennung
    assert "2 Kommentare nennen den Chat eines anderen Tickets" in zz.bericht_text(erg)


def test_bericht_nennt_planer_ohne_alten_rollennamen():
    import re

    # A4: Der echte Bericht darf den historischen Rollennamen nicht ausgeben;
    # die Erkennung alter Kommentare bleibt im benachbarten Test abgesichert.
    text = zz.bericht_text(zaehle1(_t(7, [_frage(7)])))
    assert "Planer" in text
    assert not re.search(r"\b(?:Minis?|Chef)\b", text)


def test_fix7_berichtspunkt_6_nennt_die_verworfene_weite_fassung():
    text = zz.bericht_text(zaehle1(_t(7, [_frage(7)])))
    assert "7 von 17 falsch, 41 %" in text and zz.pruefe_bericht(text) == []


def test_fix7_keine_ticket_nummer_als_sonderfall_im_erkenner():
    import re
    quelle = (_REPO_ROOT / "scripts" / "zu_hans_zaehlung.py").read_text(encoding="utf-8")
    code = [z for z in quelle.splitlines() if not z.lstrip().startswith("#")]
    assert not [z for z in code if re.search(r"\b(?:nr|ticket)\b\s*(?:==|in)\s*[\(\[{]?\s*\d{3,}", z)]


def test_fix7_lese_waechter_lehnt_langform_felder_mit_gleichheitszeichen_ab(monkeypatch):
    gerufen = []
    monkeypatch.setattr(zu_hans.wartet_marke, "_gh_cli", lambda repo=None: (lambda *a: gerufen.append(a) or "ok"))
    for args in (("api", "repos/{owner}/{repo}/issues/5/comments", "--field=body=x"),
                 ("api", "repos/{owner}/{repo}/issues/5/comments", "--raw-field=body=x"),
                 ("api", "repos/{owner}/{repo}/issues/5/comments", "--input=datei.json"),
                 ("api", "graphql", "--field=query=x"), ("api", "graphql", "--raw-field=query=x"),
                 ("api", "graphql", "--input=datei.json")):
        with pytest.raises(ValueError):
            zu_hans.gh(*args)
    assert gerufen == []


def test_fix7_ausloeser_faengt_system_exit_ab(frei, monkeypatch, capsys):
    def beendet(*a, **k):
        raise SystemExit("gh nicht erreichbar")
    monkeypatch.setattr(zu_hans, "taeglich", beendet)
    ts._zu_hans_abgleich()                                               # wirft nicht
    assert "WARNUNG: Zu-Hans-Lauf nicht gelaufen: SystemExit: gh nicht erreichbar" in capsys.readouterr().err


# --- Runde 2: Frage-Zitat in einfachen Anfuehrungszeichen, "Chat von #n", Wächter -----------------------------------

def test_fix8_frage_zitat_in_einfachen_anfuehrungszeichen_ist_nicht_hans_wortlaut():
    k = {"createdAt": "2026-11-06T10:00:00Z",
         "body": "Hans 2026-11-06 (Antwort auf 'Gibst Du das Go für E6?'): 'Ja'\n\nWartet auf Hans: Nichts"}
    e = zz.antwort_eintrag(k, 1)
    assert e["zitat"] == "Ja"
    t = _t(1, [_frage(1), dict(k, url="u")])
    h = _halt(zaehle1(t), 1)
    assert (h["klasse"], h["zitat"]) == (zz.DURCH, "Ja")
    assert zz._genannte_frage(k["body"], zz._M1.search(k["body"])) == "Gibst Du das Go für E6?"


@pytest.mark.parametrize("quelle", ["Hans im Chat von", "\nWortlaut Hans im Mini", "\nWortlaut Hans im Planer"])
def test_fix8_hans_im_chat_von_ticket_ist_uebernahme_903_24(quelle):
    # V7: Zusatzfaelle tragen die bestehende Hans-Wortlaut-Form; nacktes 'Hans im Mini' ist keine Antwortform.
    # Der bisherige Chat-von-Fall bleibt unveraendert und alle Urteils-Assertions bleiben bestehen.
    body = f"Übergabe. {quelle} #817, wörtlich: „ich denke selbstlauf als Schalter ist mir lieber“"
    kom = {"createdAt": "2026-11-06T10:00:00Z", "body": body}
    assert zz.antwort_eintrag(kom, 903) is None
    assert zz._pruefe_eintrag(kom, 903) == (None, True)
    assert zz._pruefe_eintrag(kom, 817)[0] is not None                    # am eigenen Ticket bleibt es eine Antwort
    erg = zaehle1(_t(903, [_frage(903), dict(kom, url="u")]))
    assert erg["stat"]["anderer_chat"] == 1 and erg["halte"][0]["klasse"] == zz.OFFEN
    tr = [c for c in echt2(903)["comments"] if "Chat von #817" in c["body"]]
    assert tr and all(zz._pruefe_eintrag(c, 903)[0] is None for c in tr)


def test_fix8_lese_waechter_lehnt_graphql_datei_felder_ab(monkeypatch):
    gerufen = []
    monkeypatch.setattr(zu_hans.wartet_marke, "_gh_cli", lambda repo=None: (lambda *a: gerufen.append(a) or "ok"))
    for args in (("api", "graphql", "-F", "query=@datei.graphql"), ("api", "graphql", "-f", "query=@datei.graphql"),
                 ("api", "graphql", "-F", "owner={owner}", "-F", "extra=@datei")):
        with pytest.raises(ValueError):
            zu_hans.gh(*args)
    assert gerufen == []
    assert zu_hans.gh("api", "graphql", "-F", "owner={owner}", "-f", "query=query { viewer { login } }") == "ok"


def test_fix9_mehrere_offene_zeilen_juengste_traegt_bei_m2_passende_bei_m1_gleiche_zeilen_ein_halt():
    f1 = _k("2026-11-06T10:00:00Z", "Wartet auf Hans: Gibst Du das Go fuer E6?", 1, 7)
    f2 = _k("2026-11-06T10:05:00Z", "Wartet auf Hans: Welche Folgearbeit startet danach?", 2, 7)
    m2 = _k("2026-11-06T11:00:00Z", "Hans 2026-11-06: „Ja“\n\nWartet auf Hans: Nichts", 3, 7)
    erg = zaehle1(_t(7, [f1, f2, m2]))
    assert [(h["klasse"], h["grund"], h["ub"]) for h in erg["halte"]] == [(zz.UNSICHER, "Bezug unsicher", True),
                                                                          (zz.DURCH, "", False)]
    assert (erg["a"], erg["u"], erg["ub"], erg["mehrfach"]) == (1, 1, 1, 0)
    m1 = _k("2026-11-06T11:00:00Z", "Hans 2026-11-06 (Antwort auf „Gibst Du das Go fuer E6?“): „Ja“", 3, 7)
    erg = zaehle1(_t(7, [f1, f2, m1]))
    assert [h["klasse"] for h in erg["halte"]] == [zz.DURCH, zz.UNSICHER]       # die genannte Frage traegt, nicht die juengste
    gleich = _k("2026-11-06T10:05:00Z", "Wartet auf Hans: gibst du das go fuer e6?!", 2, 7)
    erg = zaehle1(_t(7, [f1, gleich, m2]))
    assert erg["N"] == 1 and erg["a"] == 1                                       # woertlich gleiche Zeile bleibt ein Halt


def test_fix9_903_und_1348_je_halt():
    erg = zaehle2(903)
    je = {h["anker"]: (h["klasse"], h["bezug_merkmal"]) for h in erg["halte"]}
    assert je["2026-11-06T01:50:45Z"] == (zz.UNSICHER, "keins") and je["2026-11-06T02:09:55Z"] == (zz.DURCH, "M2")
    assert je["2026-11-06T03:07:54Z"] == (zz.DURCH, "M1")
    assert all(je[a][0] == zz.UNSICHER for a in ("2026-11-06T02:38:21Z", "2026-11-06T02:58:45Z", "2026-11-06T02:58:58Z",
                                                  "2026-11-06T03:03:37Z", "2026-11-06T05:56:05Z", "2026-11-06T18:30:34Z"))
    assert je["2026-11-06T19:08:50Z"] == (zz.DURCH, "M1") and je["2026-11-06T20:36:10Z"] == (zz.DURCH, "M1")
    erg = zaehle2(1348)
    assert [(h["anker"], h["klasse"]) for h in erg["halte"]] == [
        ("2026-11-06T04:06:05Z", zz.UNSICHER), ("2026-11-06T18:38:11Z", zz.DURCH)]


def test_r3_nichts_neues_ist_kein_m2_und_der_halt_bleibt_offen():
    # Befund Runde 3: „Wartet auf Hans: Nichts neues (…)“ schliesst die Frage nicht, also kein Bezug M2, kein Durchwinken
    neues = "Wartet auf Hans: Nichts neues (Abnahme bleibt offen)"
    frage = "Gibst Du das Go für E6?"
    assert zz.bezug_merkmal("Hans 2026-11-06: „Ja“\n\n" + neues, 20, "Ja", False, frage) != "M2"
    assert zz.bezug_merkmal("Hans 2026-11-06: „Ja“\n\nWartet auf Hans: Nichts", 20, "Ja", False, frage) == "M2"
    # „Alle drei ja“ ist kein nacktes Ja (kein M4): ohne M2 bleibt der Bezug ungezeigt, der Halt unsicher statt durchgewinkt
    for zeile, klasse, merkmal in ((neues, zz.UNSICHER, "keins"), ("Wartet auf Hans: Nichts", zz.DURCH, "M2")):
        t = _t(20, [_frage(20, "Wartet auf Hans: " + frage),
                    _k("2026-11-06T10:00:00Z", "Hans 2026-11-06: „Alle drei ja“\n\n" + zeile, 2, 20)])
        h = _halt(zaehle1(t), 20)
        assert (h["klasse"], h["bezug_merkmal"]) == (klasse, merkmal)


# ---- SYS-REVIEWBOT-01 B1 (#4978): Wartestunden je ISO-Woche und Grund ----

def test_stunden_b1_beispiel1_zielkarte():
    # Beispiel 1: 5 Stunden auf eine Ziel-Karten-Antwort -> Grund zielkarte, nicht admin.
    t0, t1 = "2026-11-10T08:00:00Z", "2026-11-10T13:00:00Z"        # Dienstag, Europe/Berlin
    t = _t(901, [_k(t0, "Wartet auf Hans: [zielkarte] Ziel-Karte so?", 1, 901),
                 _k(t1, "Wartet auf Hans: Nichts", 2, 901)], labels=())
    erg = zz.zaehle([t], start_halte=(), seit=SEIT, mess_ende="2026-11-20T00:00:00Z")
    assert len(erg["halte"]) == 1 and erg["halte"][0]["ende"] == t1
    zeilen = zz.stunden_je_woche(erg["halte"], jetzt="2026-11-20T00:00:00Z")
    assert zeilen == [{"woche": "2026-W46", "grund": "zielkarte", "stunden": 5.0, "faelle": 1, "offen": 0}]
    assert all(z["grund"] != "admin" for z in zeilen)


def test_stunden_b1_beispiel2_offen():
    # Beispiel 2: offener Halt zaehlt bis zum Zaehlzeitpunkt und ist als offen gekennzeichnet.
    t0, ende = "2026-11-12T10:00:00Z", "2026-11-12T14:00:00Z"
    t = _t(902, [_k(t0, "Wartet auf Hans: [handgriff-4711] Windows-Aufgabe anlegen", 1, 902)])
    erg = zz.zaehle([t], start_halte=(), seit=SEIT, mess_ende=ende)
    assert [h["ende"] for h in erg["halte"]] == [None]
    zeilen = zz.stunden_je_woche(erg["halte"], jetzt=ende)
    assert zeilen == [{"woche": "2026-W46", "grund": "admin", "stunden": 4.0, "faelle": 1, "offen": 1}]
    spaeter = zz.stunden_je_woche(erg["halte"], jetzt="2026-11-12T16:00:00Z")
    assert spaeter == [{"woche": "2026-W46", "grund": "admin", "stunden": 6.0, "faelle": 1, "offen": 1}]


def test_stunden_b1_beispiel3_sonst():
    # Beispiel 3: unbekannte Kennung landet unter sonst und wird nicht weggelassen.
    t0, t1 = "2026-11-10T06:00:00Z", "2026-11-10T08:00:00Z"
    t = _t(903, [_k(t0, "Wartet auf Hans: [e9-regelfrage] Frage ohne Zuordnung?", 1, 903),
                 _k(t1, "Wartet auf Hans: Nichts", 2, 903)], labels=())
    erg = zz.zaehle([t], start_halte=(), seit=SEIT, mess_ende="2026-11-20T00:00:00Z")
    zeilen = zz.stunden_je_woche(erg["halte"], jetzt="2026-11-20T00:00:00Z")
    assert zeilen == [{"woche": "2026-W46", "grund": "sonst", "stunden": 2.0, "faelle": 1, "offen": 0}]


def test_stunden_wochengrenze_berlin():
    # Sonntag 22:30 bis Montag 00:30 Europe/Berlin: 1,5 h in W46, 0,5 h in W47.
    t0, t1 = "2026-11-15T21:30:00Z", "2026-11-15T23:30:00Z"
    t = _t(904, [_k(t0, "Wartet auf Hans: [zielkarte-4125] Ziel-Karte abnehmen", 1, 904)],
           labels=(MARKE,),
           events=[{"typ": "LABELED", "createdAt": t0}, {"typ": "UNLABELED", "createdAt": t1}])
    erg = zz.zaehle([t], start_halte=(), seit=SEIT, mess_ende="2026-11-20T00:00:00Z")
    assert [h["ende"] for h in erg["halte"]] == [t1]
    zeilen = zz.stunden_je_woche(erg["halte"], jetzt="2026-11-20T00:00:00Z")
    assert zeilen == [
        {"woche": "2026-W46", "grund": "zielkarte", "stunden": 1.5, "faelle": 1, "offen": 0},
        {"woche": "2026-W47", "grund": "zielkarte", "stunden": 0.5, "faelle": 1, "offen": 0},
    ]


def test_stunden_ausgabe_schema():
    a0, a1 = "2026-11-10T08:00:00Z", "2026-11-10T09:00:00Z"
    a = _t(905, [_k(a0, "Wartet auf Hans: [zielkarte] Ziel-Karte so?", 1, 905),
                 _k(a1, "Wartet auf Hans: Nichts", 2, 905)], labels=())
    b0 = "2026-11-10T08:00:00Z"
    b = _t(906, [_k(b0, "Wartet auf Hans: [handgriff-1] Handgriff vorbereiten", 1, 906)])
    ende = "2026-11-10T10:00:00Z"
    erg = zz.zaehle([a, b], start_halte=(), seit=SEIT, mess_ende=ende)
    zeilen = zz.stunden_je_woche(erg["halte"], jetzt=ende)
    assert len(zeilen) == 2
    for z in zeilen:
        assert set(z) == {"woche", "grund", "stunden", "faelle", "offen"}
        assert re.fullmatch(r"\d{4}-W\d{2}", z["woche"])
        assert z["grund"] in ("zielkarte", "admin", "sonst")
        assert isinstance(z["stunden"], (int, float)) and not isinstance(z["stunden"], bool) and z["stunden"] >= 0
        assert isinstance(z["faelle"], int) and isinstance(z["offen"], int)
        assert 0 <= z["offen"] <= z["faelle"]
    assert [(z["grund"], z["stunden"], z["faelle"], z["offen"]) for z in zeilen] == [
        ("zielkarte", 1.0, 1, 0), ("admin", 2.0, 1, 1)]


def test_ab1_zaehlung_liest_keinen_text_aus_der_bilanz():
    # Fehler: zitierte "Planer #5136"/"Antwort auf ..." im Auto-Stand aendern anderer_chat, Bezug oder Satzmitte.
    stand = ("## Stand 2026-11-06 (ticket-1) — fertig gemeldet\nQuelle: FERTIG-Meldung (nachzug)\n"
             "Fertig: Hans: 'ja'\nWartet auf Hans: Nichts")
    bilanz = ("Planer #5136\nAntwort auf die Frage „Gibst Du das Go fuer E6?“\nText Wartet auf Hans: x")
    voll = zz.wartet_marke.bilanz_anhaengen(stand, 1, bilanz)

    def lauf(text):
        erg = zaehle1(_t(1, [_frage(1), _k("2026-11-05T18:00:00Z", text, 2)]))
        halte = [{k: v for k, v in h.items() if k != "antwort_kommentar"} for h in erg["halte"]]
        return erg["stat"], halte, [h["antwort_kommentar"] for h in erg["halte"]]

    assert lauf(voll) == lauf(stand)
    k, o = _k("2026-11-05T18:00:00Z", voll), _k("2026-11-05T18:00:00Z", stand)
    assert zz.antwort_eintrag(k, 1) == zz.antwort_eintrag(o, 1)
