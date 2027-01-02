"""Beispiel-Test W-RG-3b (Ticket #1348): die fuenf Beispiele der Zaehlung "durchgewinkt / geaendert / offen".

Geschrieben vor dem Bau von `scripts/zu_hans_zaehlung.py` (rot, bis das Modul steht). Feste Daten, kein gh, kein Netz.
Geprueft wird nur das Ergebnis der Zaehlung, nicht die Umsetzung.

Aufruf-Form (Vorschlag des Test-Schreibers, der Bauer uebernimmt sie):
  zaehle(tickets, start_halte=(), seit=<ISO>, mess_ende=<ISO>) -> dict
    tickets: Liste von Ticket-Dicts im Muster der GraphQL-Antwort:
      {"number", "state" ("OPEN"|"CLOSED"), "body", "closedAt", "labels": [Namen],
       "comments": [{"createdAt", "body", "url"}] (alt -> neu),
       "events": [{"typ": "LABELED"|"UNLABELED", "createdAt"}]}
    start_halte: Ticket-Nummern der Start-Halte (Anker = seit)
    Ergebnis: {"halte": [{"ticket", "anker", "klasse", "grund", "zitat", "link"}], "N", "a", "b", "u", "o", "ub",
               "ohne_wortlaut"}
    klasse: "durchgewinkt" | "geaendert" | "unsicher" | "offen"
  spannen(ergebnis) -> {"durchgewinkt": (von, bis), "offen": (von, bis)}  (Anteile 0..1 ueber alle Halte N)
  bericht_text(ergebnis) -> str (Markdown-Bericht mit Beleg-Tabelle)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from zu_hans_zaehlung import bericht_text, spannen, zaehle  # noqa: E402

SEIT = "2026-11-05T16:19:13Z"
ENDE = "2026-11-06T12:00:00Z"


def _kommentar(zeit, text, nr=1, ticket=1):
    return {"createdAt": zeit, "body": text, "url": f"https://github.com/x/y/issues/{ticket}#issuecomment-{nr}"}


def _ticket(nr, kommentare=(), state="OPEN", labels=("wartet-auf-hans",), events=(), body="", closed=None):
    return {"number": nr, "state": state, "body": body, "closedAt": closed, "labels": list(labels),
            "comments": list(kommentare), "events": list(events)}


def _halt(erg, ticket):
    treffer = [h for h in erg["halte"] if h["ticket"] == ticket]
    assert len(treffer) == 1, f"erwartet genau ein Halt zu #{ticket}, gefunden {len(treffer)}"
    return treffer[0]


def _frage(zeit="2026-11-05T17:00:00Z", ticket=1, nr=1):
    return _kommentar(zeit, "Wartet auf Hans: Gibst Du das Go fuer E6?", nr, ticket)


# ---- Beispiel 1: klares Ja ohne Zusatz mit erkennbarem Bezug -> durchgewinkt ----

def test_b1_ja_mit_bezug_ueber_frage_nennt_antwort_auf():
    t = _ticket(101, [_frage(ticket=101, nr=1),
                      _kommentar("2026-11-06T01:27:00Z",
                                 'Hans 2026-11-06 (Antwort auf „Gibst Du das Go für E6?“): „Alle drei ja“', 2, 101)],
                labels=())
    erg = zaehle([t], start_halte=[101], seit=SEIT, mess_ende=ENDE)
    assert _halt(erg, 101)["klasse"] == "durchgewinkt"
    assert (erg["a"], erg["b"], erg["u"], erg["o"], erg["N"]) == (1, 0, 0, 0, 1)


def test_b1_ja_mit_bezug_ueber_nichts_zeile_im_selben_kommentar():
    t = _ticket(102, [_frage(ticket=102, nr=1),
                      _kommentar("2026-11-06T02:15:00Z",
                                 "## Hans' Entscheide 2026-11-06 („Ja, alle drei“)\n\nWartet auf Hans: Nichts", 2, 102)],
                labels=())
    erg = zaehle([t], start_halte=[102], seit=SEIT, mess_ende=ENDE)
    assert _halt(erg, 102)["klasse"] == "durchgewinkt"


def test_b1_nacktes_ja_am_selben_ticket_ohne_fremdes_ticket():
    for wort in ("Ja", "Go"):
        t = _ticket(103, [_frage(ticket=103, nr=1),
                          _kommentar("2026-11-06T03:00:00Z", f"Hans 2026-11-06: „{wort}“", 2, 103)])
        erg = zaehle([t], start_halte=[103], seit=SEIT, mess_ende=ENDE)
        assert _halt(erg, 103)["klasse"] == "durchgewinkt", wort


def test_b1_eins_und_a_zaehlen_wie_ja_mit_bezug():
    for i, wort in enumerate(("1", "a")):
        nr = 110 + i
        t = _ticket(nr, [_frage("2026-11-05T17:00:00Z", nr, 1),
                         _kommentar("2026-11-05T18:00:00Z",
                                    f"Hans' Abnahme 2026-11-05 (Antwort auf „Gibst Du das Go für E6?“): Wortlaut „{wort}“", 2, nr)])
        erg = zaehle([t], start_halte=[nr], seit=SEIT, mess_ende=ENDE)
        assert _halt(erg, nr)["klasse"] == "durchgewinkt", wort


def test_b1_nacktes_eins_und_a_am_selben_ticket_ohne_fremdes_ticket():
    for i, wort in enumerate(("1", "a")):
        nr = 120 + i
        t = _ticket(nr, [_frage(ticket=nr, nr=1), _kommentar("2026-11-06T03:00:00Z", f"Hans 2026-11-06: „{wort}“", 2, nr)])
        erg = zaehle([t], start_halte=[nr], seit=SEIT, mess_ende=ENDE)
        assert _halt(erg, nr)["klasse"] == "durchgewinkt", wort


def test_b1_ausnahme_skalenfrage_eins_ist_unsicher():
    skala = _kommentar("2026-11-05T17:00:00Z", "Wartet auf Hans: Welche Variante? 1 = Plan so lassen, 2 = Plan ändern", 1, 130)
    for wort in ("1", "a"):
        t = _ticket(130, [skala, _kommentar("2026-11-06T03:00:00Z", f"Hans 2026-11-06: „{wort}“", 2, 130)])
        erg = zaehle([t], start_halte=[130], seit=SEIT, mess_ende=ENDE)
        assert _halt(erg, 130)["klasse"] == "unsicher", wort
        assert erg["a"] == 0


def test_b1_eins_mit_fremder_ticket_nummer_ist_unsicher():
    t = _ticket(131, [_frage(ticket=131, nr=1), _kommentar("2026-11-06T03:00:00Z", "Hans 2026-11-06: „1“ (Start #1299)", 2, 131)])
    erg = zaehle([t], start_halte=[131], seit=SEIT, mess_ende=ENDE)
    assert _halt(erg, 131)["klasse"] == "unsicher"
    assert erg["a"] == 0


# ---- Beispiel 2: Ja mit Zusatz, Verneinung oder Ablehnung -> geaendert ----

def test_b2_go_mit_zusaetzen_ist_geaendert():
    t = _ticket(201, [_frage("2026-11-05T17:00:00Z", 201, 1),
                      _kommentar("2026-11-05T17:30:00Z",
                                 "Go Hans 2026-11-05 (Antwort auf „Gibst Du das Go für E6?“; Wortlaut: „Go mit drei Zusätzen“)",
                                 2, 201)])
    erg = zaehle([t], start_halte=[201], seit=SEIT, mess_ende=ENDE)
    assert _halt(erg, 201)["klasse"] == "geaendert"
    assert (erg["a"], erg["b"], erg["u"]) == (0, 1, 0)


def test_b2_ja_mit_ablehnung_ist_geaendert():
    t = _ticket(202, [_frage("2026-11-05T17:00:00Z", 202, 1),
                      _kommentar("2026-11-05T18:00:00Z",
                                 "Hans 2026-11-05 (Antwort auf „Gibst Du das Go für E6?“): „ja, braucht es alles nicht. Ticket verwerfen“",
                                 2, 202)])
    erg = zaehle([t], start_halte=[202], seit=SEIT, mess_ende=ENDE)
    assert _halt(erg, 202)["klasse"] == "geaendert"


# ---- Beispiel 3: Ziffer, Freitext oder Ja ohne erkennbaren Bezug -> unsicher, mit Spanne und Wortlaut samt Link ----

def test_b3_andere_ziffer_oder_buchstabe_ist_unsicher():
    for wort in ("2", "b"):
        t = _ticket(301, [_frage("2026-11-05T17:00:00Z", 301, 1),
                          _kommentar("2026-11-05T18:00:00Z",
                                     f"Hans' Abnahme 2026-11-05 (Antwort auf „Gibst Du das Go für E6?“): Wortlaut „{wort}“", 2, 301)])
        erg = zaehle([t], start_halte=[301], seit=SEIT, mess_ende=ENDE)
        assert _halt(erg, 301)["klasse"] == "unsicher", wort
        assert erg["u"] == 1


def test_b3_freier_satz_ist_unsicher():
    t = _ticket(302, [_frage("2026-11-05T17:00:00Z", 302, 1),
                      _kommentar("2026-11-05T18:00:00Z",
                                 "Hans 2026-11-05 (Antwort auf „Gibst Du das Go für E6?“): „Daneben bis W9“", 2, 302)])
    erg = zaehle([t], start_halte=[302], seit=SEIT, mess_ende=ENDE)
    assert _halt(erg, 302)["klasse"] == "unsicher"


def test_b3_klares_ja_ohne_erkennbaren_bezug_ist_unsicher():
    # kein "Antwort auf", keine Nichts-Zeile, kein nacktes Ja/Go; Kommentar nennt ein fremdes Ticket
    t = _ticket(303, [_frage("2026-11-05T17:00:00Z", 303, 1),
                      _kommentar("2026-11-06T02:14:00Z", "Hans 2026-11-06: „Ja, Auftrag schreiben“ (Start #1299)", 2, 303)])
    erg = zaehle([t], start_halte=[303], seit=SEIT, mess_ende=ENDE)
    h = _halt(erg, 303)
    assert h["klasse"] == "unsicher"
    assert erg["u"] == 1 and erg["a"] == 0


def test_b3_ja_mit_zusatz_ohne_bezug_ist_unsicher_nicht_geaendert():
    t = _ticket(304, [_frage("2026-11-05T17:00:00Z", 304, 1),
                      _kommentar("2026-11-06T02:14:00Z", "Hans 2026-11-06: „ja, braucht es alles nicht. Ticket verwerfen“ (Bezug #1299)", 2, 304)])
    erg = zaehle([t], start_halte=[304], seit=SEIT, mess_ende=ENDE)
    assert _halt(erg, 304)["klasse"] == "unsicher"
    assert erg["b"] == 0


def test_b3_spanne_untergrenze_und_obergrenze():
    # 1 sicher durchgewinkt (a), 1 unsicher (u), 1 sicher geaendert (b), 1 offen (o) -> N = 4
    ticket = [
        _ticket(1, [_frage("2026-11-05T17:00:00Z", 1, 1), _kommentar("2026-11-05T18:00:00Z", 'Hans 2026-11-05 (Antwort auf „Gibst Du das Go für E6?“): „Ja“', 2, 1)]),
        _ticket(2, [_frage("2026-11-05T17:00:00Z", 2, 3), _kommentar("2026-11-05T18:00:00Z", 'Hans 2026-11-05 (Antwort auf „Gibst Du das Go für E6?“): „2“', 4, 2)]),
        _ticket(3, [_frage("2026-11-05T17:00:00Z", 3, 5), _kommentar("2026-11-05T18:00:00Z", 'Hans 2026-11-05 (Antwort auf „Gibst Du das Go für E6?“): „Go mit drei Zusätzen“', 6, 3)]),
        _ticket(4, []),
    ]
    erg = zaehle(ticket, start_halte=[1, 2, 3, 4], seit=SEIT, mess_ende=ENDE)
    assert (erg["N"], erg["a"], erg["b"], erg["u"], erg["o"]) == (4, 1, 1, 1, 1)
    s = spannen(erg)
    # Untergrenze: jedes u war eine Aenderung -> a/N; Obergrenze: jedes u war ein Durchwinken -> (a+u)/N
    assert s["durchgewinkt"] == (0.25, 0.5)
    assert s["offen"][0] == 0.25


def test_b3_bericht_zeigt_wortlaut_und_link_der_unsicheren_antwort():
    t = _ticket(305, [_frage("2026-11-05T17:00:00Z", 305, 1),
                      _kommentar("2026-11-05T18:00:00Z",
                                 "Hans 2026-11-05 (Antwort auf „Gibst Du das Go für E6?“): „Daneben bis W9“", 77, 305)])
    erg = zaehle([t], start_halte=[305], seit=SEIT, mess_ende=ENDE)
    text = bericht_text(erg)
    assert "Daneben bis W9" in text
    assert "https://github.com/x/y/issues/305#issuecomment-77" in text


def test_b3_keine_beantworteten_halte_ist_nicht_berechenbar_statt_null():
    erg = zaehle([_ticket(306, [])], start_halte=[306], seit=SEIT, mess_ende=ENDE)
    assert (erg["a"], erg["b"], erg["u"]) == (0, 0, 0)
    assert "nicht berechenbar" in bericht_text(erg)


# ---- Beispiel 4: keine Antwort am Ticket -> offen, im Nenner, eigener Anteil als Spanne ----

def test_b4_ohne_antwort_ist_offen_und_steht_im_nenner():
    t = _ticket(401, [_frage("2026-11-05T17:00:00Z", 401, 1)])
    erg = zaehle([t], start_halte=[401], seit=SEIT, mess_ende=ENDE)
    assert _halt(erg, 401)["klasse"] == "offen"
    assert (erg["N"], erg["o"]) == (1, 1)
    assert spannen(erg)["offen"] == (1.0, 1.0)


def test_b4_start_halt_ohne_kommentar_und_ohne_bewegung_ist_offen():
    # fehlt in der GraphQL-Antwort ganz (seit Messbeginn nicht bewegt): Start-Halt zaehlt trotzdem offen im Nenner
    erg = zaehle([], start_halte=[486], seit=SEIT, mess_ende=ENDE)
    assert _halt(erg, 486)["klasse"] == "offen"
    assert erg["N"] == 1


def test_b4_offen_spanne_enthaelt_halte_mit_unklarem_bezug_als_obergrenze():
    # Antwort ohne erkennbaren Bezug: unsicher (ub), kann in Wahrheit noch offen sein
    t_offen = _ticket(402, [_frage("2026-11-05T17:00:00Z", 402, 1)])
    t_ub = _ticket(403, [_frage("2026-11-05T17:00:00Z", 403, 2),
                         _kommentar("2026-11-06T02:14:00Z", "Hans 2026-11-06: „Ja, Auftrag schreiben“ (Start #1299)", 3, 403)])
    erg = zaehle([t_offen, t_ub], start_halte=[402, 403], seit=SEIT, mess_ende=ENDE)
    assert (erg["N"], erg["o"], erg["ub"]) == (2, 1, 1)
    assert spannen(erg)["offen"] == (0.5, 1.0)


# ---- Beispiel 5: Antwort an anderem Ticket wird nie zugeordnet ----

DACH_903 = _ticket(
    903,
    [_kommentar("2026-11-06T02:15:00Z",
                "## Hans' Entscheide 2026-11-06 („Ja, alle drei“)\n\nHans-Wort fuer Mini #1340.\n\nWartet auf Hans: Nichts", 18, 903)],
    labels=(),
)


def test_b5_marke_noch_gesetzt_ohne_antwort_am_ticket_ist_offen():
    # #1340: Marke 02:23:23Z gesetzt, noch nicht entfernt; Hans' Ja steht nur in #903 -> offen
    t1340 = _ticket(1340, [], labels=("wartet-auf-hans",),
                    events=[{"typ": "LABELED", "createdAt": "2026-11-06T02:23:23Z"}])
    erg = zaehle([t1340, DACH_903], start_halte=[], seit=SEIT, mess_ende="2026-11-06T02:30:00Z")
    assert _halt(erg, 1340)["klasse"] == "offen"
    assert erg["u"] == 0


def test_b5_marke_entfernt_ohne_wortlaut_am_ticket_ist_unsicher_ohne_wortlaut():
    # #1340: Marke 02:23:23Z gesetzt, 02:37:52Z entfernt, am Ticket kein Wort von Hans -> unsicher, nicht durchgewinkt
    t1340 = _ticket(1340, [], labels=(),
                    events=[{"typ": "LABELED", "createdAt": "2026-11-06T02:23:23Z"},
                            {"typ": "UNLABELED", "createdAt": "2026-11-06T02:37:52Z"}])
    erg = zaehle([t1340, DACH_903], start_halte=[], seit=SEIT, mess_ende=ENDE)
    h = _halt(erg, 1340)
    assert h["klasse"] == "unsicher"
    assert "ohne Wortlaut" in h["grund"]
    assert erg["a"] == 0 and erg["b"] == 0
    assert erg["ohne_wortlaut"] == 1
    # der Bericht nennt die Zahl solcher Faelle
    assert "ohne Wortlaut" in bericht_text(erg)


def test_b5_nichts_zeile_gesetzt_ohne_wortlaut_am_ticket_ist_unsicher_ohne_wortlaut():
    t = _ticket(1341, [_frage("2026-11-06T01:00:00Z", 1341, 1),
                       _kommentar("2026-11-06T02:00:00Z", "Erledigt.\n\nWartet auf Hans: Nichts", 2, 1341)],
                labels=())
    erg = zaehle([t, DACH_903], start_halte=[1341], seit=SEIT, mess_ende=ENDE)
    h = _halt(erg, 1341)
    assert h["klasse"] == "unsicher"
    assert "ohne Wortlaut" in h["grund"]
    assert erg["ohne_wortlaut"] == 1
