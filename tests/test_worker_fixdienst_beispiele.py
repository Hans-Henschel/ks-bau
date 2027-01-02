# -*- coding: utf-8 -*-
"""Beispiel-Tests W-FIX-8 (SYS-FIXDIENST-01, #4829): Routine "fixdienst", Meldeweg an #4565.

Geschrieben VOR dem Bau. Beispiele (Wortlaut, schreibgeschuetzt):
1. Gegeben zwei neue Graph-Akten seit dem letzten Lauf; dann nennt der Kommentar an #4565 genau diese
   zwei Kennungen und die Gesamtzahl unsortierter Eintraege.
2. Gegeben nichts Neues; dann kein Kommentar (wie bei "wackler"), die Zahlen stehen in der Ablage und im
   ERGEBNIS-Block des Laufs.
3. Gegeben der Zaehlweg scheitert (z. B. GitHub nicht erreichbar); dann laute Fehlerzeile in Ablage und
   Chat, kein Kommentar mit halben Zahlen.
4. Gegeben ein Kommentar mit neuen Funden; dann beginnt er mit "HANDLUNGSBEDARF: n neue Fälle"
   (vorhandene Form aus `chat_ansicht()`) und der Wecker-Dienst stellt ihn der Sitzung #4565 zu
   (Protokollzeile "gesendet").

Fängt (Test 1): Kommentar nennt alte statt nur der neuen Kennungen in "Neue Fälle:" oder laesst die
  Gesamtzahl weg; fängt nicht: Wortlaut/Layout des restlichen Kommentars, Kennungen ausserhalb der Liste.
Fängt (Test 2): Kommentar bei Nichts-Neuem oder schon beim Erstlauf, Zahlen fehlen in Ablage oder im
  ERGEBNIS-Block; fängt nicht: ob die Zahlen sachlich richtig gezaehlt wurden (das prueft der Zaehlweg-Test).
Fängt (Test 3): Zaehlfehler ergibt Kommentar statt lauter Fehlerzeile, Fehlertext fehlt in Chat oder
  Ablage, Adapter schreibt auf stdout; fängt nicht: echte gh-Fehler (kein Netz im Test).
Fängt (Test 4): Kommentar beginnt nicht mit HANDLUNGSBEDARF, Herzschlag filtert ihn als Maschinentext,
  Schalter `wecken` wirkt nicht; fängt nicht: den echten Orca-Versand (Attrappe).

Zuordnung: Beispiel 1 -> test_beispiel_1_..., Beispiel 2 -> test_beispiel_2_..., Beispiel 3 -> test_beispiel_3_...,
Beispiel 4 -> test_beispiel_4_...

Kein Import von `worker_fixdienst` auf Modul-Ebene: fehlt das Modul, ist jeder Test rot (Exit 1), nicht die Datei.
"""
import datetime
import importlib
import re
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_REPO))
sys.path.insert(0, str(_REPO / "scripts"))
sys.path.insert(0, str(_REPO / "tests"))

import worker_start as ws  # noqa: E402
from test_worker_start import Fake, ort  # noqa: E402,F401
from test_herzschlag import welt  # noqa: E402,F401

HEUTE = datetime.date(2026, 11, 13)
AUSFALL = 7      # Ausfall-Eintraege ohne Bild im Test-Bericht (eigene Test-Lage)

AUFTRAG_KOPF = """---
routine: fixdienst
skript: scripts/worker_fixdienst.py
modell: nein
meldeziel: 4565
{wecken}---
Zaehlt neue Funde der Befund-Akten.
"""
AUFTRAG_MIT_WECKEN = AUFTRAG_KOPF.format(wecken="wecken: ja\n")
AUFTRAG_OHNE_WECKEN = AUFTRAG_KOPF.format(wecken="")

ALT = ["A1-t1", "A2-t1", "A3-t1"]
NEU = ["A4-t2", "A5-t2"]


def bericht(graph_kennungen, ausfall_ohne_bild=0):
    """Zaehlweg-Bericht (Schema fixdienst-zaehlen/1); nur `graph` traegt Kennungen."""
    kennungen = list(graph_kennungen)
    n = len(kennungen)

    def akte(k):
        return {"gesamt": len(k) + 2, "geloest": 2, "offen": len(k), "abgezogen": 0,
                "unsortiert": len(k), "unsortiert_kennungen": list(k)}
    return {
        "schema": "fixdienst-zaehlen/1",
        "stand": {"origin_main": "abc1234567", "kopf": "def7654321"},
        "akten": {"graph": akte(kennungen), "ticketweg": akte([]), "fremdrepo": akte([])},
        "ausfall": {"zeilen": 0, "ohne_bild": ausfall_ohne_bild, "doppel": 0, "bereinigt": 0, "tage": 0,
                    "je_tag": [],
                    "mittel_je_tag": {"roh": None, "bereinigt": None, "ohne_bild": None},
                    "limit_zeilen": {"gesamt": 0, "mit_schluessel": 0, "ohne_schluessel": 0,
                                     "schluessel_verschieden": 0, "doppel": 0, "bild_h": 0},
                    "eingeordnet_w_fix_6": {"verfuegbar": False, "wert": None, "grund": "x"},
                    "unterdrueckte_doppel": {"verfuegbar": False, "wert": None, "grund": "x"}},
        "fix_tickets": {"regel": "R1", "limit": 1000, "geholt": 0, "anzahl": 0, "liste": [],
                        "abgezogen": [], "kette_unvollstaendig": []},
        "park_treffer": [],
        "triage": {"kommentare": 0, "zeilen": 0, "abgezogen": [], "ungueltig": [], "ohne_treffer": [],
                   "mehrdeutig": []},
        "gesamt_unsortiert": {"akten": n, "fix_tickets": 0, "ausfall_ohne_bild": ausfall_ohne_bild,
                              "summe": n + ausfall_ohne_bild},
        "luecken": [],
    }


class FixFake(Fake):
    """`Fake` mit eigenem Auftrag, Zaehlweg-Naht (mit `stand`) und Kommentar-Attrappe (aus AblageAussen)."""

    def __init__(self, root, zaehl_bericht=None, *, auftrag=AUFTRAG_MIT_WECKEN, fehler=None):
        super().__init__(root, modell="nein")
        self.zaehl_bericht = zaehl_bericht
        self.auftrag = auftrag
        self.fehler = fehler
        self.staende_erhalten = []

    def git(self, *args):
        if args[:1] == ("show",):
            return self.auftrag
        return super().git(*args)

    def festes_skript(self, skript_pfad, nur_pruefen, stand=None, **kw):
        self.staende_erhalten.append(stand)
        if self.fehler is not None:
            raise self.fehler
        fa = importlib.import_module("worker_fixdienst")
        return fa.adaptieren(self.zaehl_bericht, stand)


@pytest.fixture
def fort(ort):
    """Wie `ort`, dazu das feste Skript des Auftrags (der Starter prueft sein Dasein)."""
    (ort / "scripts" / "worker_fixdienst.py").write_text("# x", encoding="utf-8")
    return ort


def lauf(ort_, fake, tage=0):
    ausgabe = []
    rc = ws.starten("fixdienst", False, root=ort_, main_root=ort_, aussen=fake,
                    heute=HEUTE + datetime.timedelta(days=tage), ausgabe=ausgabe.append)
    return rc, "\n".join(ausgabe)


def hat_zahl(text, zahl):
    """Die Zahl steht als eigenstaendiges Wort im Text (nicht Teil einer Kennung, Hex-Zahl oder Datum)."""
    return re.search(r"(?<![\w-])%d(?![\w])" % zahl, text) is not None


def neue_faelle_liste(text):
    """Eintraege des Abschnitts "Neue Fälle:" (Zeilen `- <kennung>` bis zur ersten anderen Zeile)."""
    zeilen = text.splitlines()
    assert "Neue Fälle:" in zeilen, text
    i = zeilen.index("Neue Fälle:") + 1
    eintraege = []
    while i < len(zeilen) and zeilen[i].startswith("- "):
        eintraege.append(zeilen[i][2:].split(" (")[0].strip())
        i += 1
    return eintraege


def ergebnis_block_text(chat):
    zeilen = chat.splitlines()
    start = [i for i, z in enumerate(zeilen) if z.startswith("ERGEBNIS · fixdienst")]
    assert start, chat
    return "\n".join(zeilen[start[-1]:])


def erstlauf(fort, kennungen, **kw):
    f = FixFake(fort, bericht(kennungen, AUSFALL), **kw)
    rc, chat = lauf(fort, f, tage=0)
    assert rc == 0, chat
    assert f.ticket_kommentare == [], f.ticket_kommentare       # Erstlauf legt nur den Grundstand fest
    return f


def test_beispiel_1_zwei_neue_graph_akten_kommentar_nennt_genau_diese_und_gesamtzahl(fort):
    erstlauf(fort, ALT)
    summe = len(ALT + NEU) + AUSFALL                            # 12, aus der eigenen Test-Lage
    f = FixFake(fort, bericht(ALT + NEU, AUSFALL))
    rc, chat = lauf(fort, f, tage=1)
    assert rc == 0, chat
    assert len(f.ticket_kommentare) == 1, f.ticket_kommentare
    ziel, text = f.ticket_kommentare[-1]
    assert ziel == "4565"
    assert sorted(neue_faelle_liste(text)) == sorted(NEU), text   # genau die zwei neuen Kennungen
    assert "- A4-t2" in text and "- A5-t2" in text
    assert hat_zahl(text, summe), text                            # Gesamtzahl unsortierter Eintraege
    # Gegenprobe: keine Grundstand-Kennung in der Liste (die Pruefung kann rot werden)
    for alt in ALT:
        assert ("- " + alt) not in text, alt
        assert alt not in neue_faelle_liste(text)


def test_beispiel_2_nichts_neues_kein_kommentar_zahlen_in_ablage_und_ergebnis_block(fort):
    kennungen = ALT + ["A0-t1"]
    summe = len(kennungen) + AUSFALL                              # 11
    erstlauf(fort, kennungen)
    f = FixFake(fort, bericht(kennungen, AUSFALL))                # nichts Neues
    rc, chat = lauf(fort, f, tage=1)
    assert rc == 0, chat
    assert f.ticket_kommentare == [], f.ticket_kommentare
    assert f.laeufe and f.laeufe[-1]["art"] == "bericht", f.laeufe
    ablage = f.laeufe[-1]["body"]
    assert hat_zahl(ablage, summe), ablage                        # Gesamtzahl in der Ablage
    assert hat_zahl(ablage, len(kennungen)), ablage               # Zahl `unsortiert` der Akte graph
    block = ergebnis_block_text(chat)
    assert hat_zahl(block, summe), block                          # Gesamtzahl im ERGEBNIS-Block selbst
    # Gegenprobe: mit einer zusaetzlichen Kennung kommentiert der Starter genau einmal
    g = FixFake(fort, bericht(kennungen + ["A6-t3"], AUSFALL))
    rc3, chat3 = lauf(fort, g, tage=2)
    assert rc3 == 0, chat3
    assert len(g.ticket_kommentare) == 1, g.ticket_kommentare
    assert neue_faelle_liste(g.ticket_kommentare[-1][1]) == ["A6-t3"]


def test_beispiel_3_zaehlfehler_laute_fehlerzeile_kein_kommentar(fort, capsys):
    grund = "GitHub nicht erreichbar"
    fehler = ws.WorkerFehler("festes Skript worker_fixdienst.py endete mit Exit 1: ABBRUCH: " + grund)
    f = FixFake(fort, fehler=fehler)
    rc, chat = lauf(fort, f)
    assert rc != 0, chat
    zeilen = [z for z in chat.splitlines() if z.startswith("FEHLER · fixdienst")]
    assert zeilen and grund in zeilen[0], chat                    # laute Fehlerzeile im Chat
    assert [l["art"] for l in f.laeufe] == ["fehler"], f.laeufe   # Ablage: ein Fehlerlauf, kein Bericht
    assert grund in f.laeufe[0]["body"], f.laeufe[0]["body"]      # Fehlertext steht in der Ablage
    assert f.ticket_kommentare == []
    # Adapter-Ebene: Zaehlfehler -> Exit 1, nichts auf stdout, ABBRUCH-Zeile auf stderr
    fa = importlib.import_module("worker_fixdienst")
    zf = importlib.import_module("fixdienst_zaehlen").ZaehlFehler

    def kaputt(*a, **k):
        raise zf(grund)
    capsys.readouterr()
    assert fa.main(["--json"], zaehlen=kaputt) == 1
    out, err = capsys.readouterr()
    assert out == ""
    assert err.strip().startswith("ABBRUCH:") and grund in err, err
    # Gegenprobe: gueltiger Bericht -> ein Ablage-Lauf `bericht`, kein Fehlerlauf (anderer Ordner/Ablage-Stand)
    g = FixFake(fort, bericht(ALT, AUSFALL))
    rc2, chat2 = lauf(fort, g, tage=1)
    assert rc2 == 0, chat2
    assert [l["art"] for l in g.laeufe] == ["bericht"], g.laeufe
    assert "FEHLER" not in chat2


def test_beispiel_4_kommentar_beginnt_mit_handlungsbedarf_und_wird_der_sitzung_zugestellt(fort, welt):
    hz = importlib.import_module("herzschlag")
    erstlauf(fort, ALT)
    f = FixFake(fort, bericht(ALT + NEU, AUSFALL), auftrag=AUFTRAG_MIT_WECKEN)
    rc, chat = lauf(fort, f, tage=1)
    assert rc == 0, chat
    assert len(f.ticket_kommentare) == 1, f.ticket_kommentare
    ziel, text = f.ticket_kommentare[-1]
    assert ziel == "4565"
    assert text.splitlines()[0] == "HANDLUNGSBEDARF: 2 neue Fälle", text.splitlines()[:2]
    # Der Wecker-Dienst stellt den Kommentar der Sitzung #4565 zu.
    (welt.worktrees / "4565").mkdir(parents=True, exist_ok=True)
    welt.kommentar(text, ticket="4565", kennung="401")
    assert hz.main(["ereignis"]) == 0
    gesendet = welt.gesendet()
    assert len(gesendet) == 1, gesendet
    assert gesendet[0]["--to"] == "orca_session_id:ses-1", gesendet
    zeilen = welt.zeilen()
    assert len(zeilen) == 1, zeilen
    assert zeilen[0]["ergebnis"] == "gesendet" and str(zeilen[0]["ticket"]) == "4565", zeilen
    # Gegenprobe: ohne `wecken` beginnt der Kommentar mit dem Laufkopf und wird als Maschinentext gefiltert
    g = FixFake(fort, bericht(ALT + NEU + ["A6-t3", "A7-t3"], AUSFALL), auftrag=AUFTRAG_OHNE_WECKEN)
    rc2, chat2 = lauf(fort, g, tage=2)
    assert rc2 == 0, chat2
    assert len(g.ticket_kommentare) == 1, g.ticket_kommentare
    text2 = g.ticket_kommentare[-1][1]
    assert text2.splitlines()[0].startswith("fixdienst · Lauf"), text2.splitlines()[:2]
    welt.kommentar(text2, ticket="4565", kennung="402")
    assert hz.main(["ereignis"]) == 0
    zeilen = welt.zeilen()
    assert len(zeilen) == 2 and zeilen[-1]["ergebnis"] == "gefiltert", zeilen
    assert len(welt.gesendet()) == 1                                # nichts Neues gesendet
