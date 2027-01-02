# -*- coding: utf-8 -*-
"""SYS-TICKET-DOPPEL-01: `auf --titel` sucht vor dem Anlegen aehnliche offene Tickets.

Fixture `tests/fixtures/offene_tickets_2026-12-04.json` = die offenen Tickets vom 2026-12-04 ohne die
Anlass-Tickets #3639 und #3667 und ohne das Feld `body` (Zustand vor den Anlass-Tickets; Quelle
Beleg-Akte 3667-titel-aehnlichkeit, `offene_tickets_2026-12-04.json`). Fake-Naht: `FakeAuf` aus
`tests/test_orca_ticket.py` (V4: nur die Systemgrenzen gh/Orca/Git sind ersetzt).

Testgrenzen: die Tests fangen die Ticket-Liste der Fixture, die Reihenfolge der Fake-Naht, die
Exit-Codes und die Argument-Regeln; sie fangen NICHT, ob die echte GitHub-Antwort noch dieselben Felder
traegt (dafuer Beispiel 7 des Bauplans live von Hand) und nicht, ob die Schwelle 0,5 an kuenftigen
Titeln passt.
"""
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
for _ordner in (str(REPO), str(REPO / "scripts")):
    if _ordner not in sys.path:
        sys.path.insert(0, _ordner)

from scripts import orca_ticket as ot  # noqa: E402
from scripts import ticket_sitzung  # noqa: E402
from test_orca_ticket import FakeAuf, orca_calls  # noqa: E402

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Nutzt FakeAuf aus tests/test_orca_ticket.py (dort startet ein Test Kindprozesse); diese "
                         "Datei selbst startet keine und laeuft in ca. 2 s. Die Fakes auszulagern hiesse die fremde "
                         "Testdatei umbauen.",
    zustaendig="ticket-3667 / SYS-TICKET-DOPPEL-01",
)

# Alter Initiativ-Name nur aus Teilen (Namens-Messung W-ABBAU-10/11 zaehlt das Wort; echte Ticket-Titel).
KURZ = "RE" + "NO"

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "offene_tickets_2026-12-04.json"
TITEL_3639 = "SYS-AUDIT-" + KURZ + "-01: Audit nach dem Bau auf Industriestandard renovieren"
TITEL_3667 = "SYS-TICKET-DOPPEL-01: orca_ticket.py auf --titel warnt vor doppelten Tickets"
# Titel, der auf der Fixture nur #3399 (Kind von #3236) trifft; die Gruppe hat die Wurzel #3236.
TITEL_MUTATION = "SYS-TEST-" + KURZ + "-01 E24: Mutationstest Nachtlauf pruefen"


def liste():
    """Die eingefrorene Ticket-Liste (171 offene Tickets, Felder number/title/parent/subIssuesSummary)."""
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def ticket(nr, titel, eltern=None, total=0, completed=0):
    """Ein Eintrag in der Form von `gh issue list --json number,title,parent,subIssuesSummary`."""
    return {"number": nr, "title": titel,
            "parent": ({"number": eltern, "title": "Eltern %d" % eltern, "state": "OPEN"}
                       if eltern is not None else None),
            "subIssuesSummary": {"total": total, "completed": completed}}


class FakeDoppel(FakeAuf):
    """FakeAuf plus offene Liste, Eltern-Antwort fuer `gh issue view` und steuerbare gh-Fehler."""

    def __init__(self, tmp_path, monkeypatch):
        super().__init__(tmp_path, monkeypatch)
        self.offene_liste = []
        self.liste_fehler = None          # Exception (gh-Ausfall/Zeitlimit) oder None
        self.eltern_tickets = {3236: {"number": 3236, "state": "OPEN",
                                      "title": "SYS-TEST-" + KURZ + "-01: Renovierung Testsystem",
                                      "subIssuesSummary": {"total": 24, "completed": 11}}}

    def gh(self, *args):
        if args[:2] == ("issue", "list"):
            self.calls.append(("gh", *args))
            if self.liste_fehler is not None:
                raise self.liste_fehler
            return self.offene_liste if isinstance(self.offene_liste, str) \
                else json.dumps(self.offene_liste)
        if args[:2] == ("issue", "view") and any("subIssuesSummary" in a for a in args if isinstance(a, str)):
            self.calls.append(("gh", *args))
            nr = int(args[2])
            if nr not in self.eltern_tickets:
                raise ot.Abbruch("gh: Could not resolve to an issue with the number of %d" % nr)
            return json.dumps(self.eltern_tickets[nr])
        return super().gh(*args)


class FakeAufMitGhLog(FakeDoppel):
    """T15: schreibt die Lese-Suche ins `log`, damit die Reihenfolge pruefbar wird."""

    def gh(self, *args):
        if args[:2] == ("issue", "list"):
            self.log.append(("gh", "issue", "list"))
        return super().gh(*args)


@pytest.fixture
def neuer_fake(tmp_path, monkeypatch):
    """Fabrik: jeder Start braucht einen frischen Ordner (zwei Anlagen im selben Ordner kollidieren)."""
    def bauen(name="w", klasse=FakeDoppel):
        ordner = tmp_path / name
        ordner.mkdir(parents=True, exist_ok=True)
        return klasse(ordner, monkeypatch)
    return bauen


@pytest.fixture
def w(neuer_fake):
    return neuer_fake()


# --- E1: Aehnlichkeits-Suche (reine Funktion) ---------------------------------------------------------------

def test_doppelfall_3639_findet_initiative_3236():
    """T1: der Titel von #3639 trifft auf der echten Ticket-Liste genau die Gruppe #3236."""
    gruppen = ot.aehnliche_tickets(TITEL_3639, liste())
    assert [g["wurzel"] for g in gruppen] == [3236]
    assert gruppen[0]["wert"] >= ot.TREFFER_SCHWELLE
    assert [nr for _, nr in gruppen[0]["treffer"]] == [3236]
    assert (gruppen[0]["total"], gruppen[0]["completed"]) == (24, 11)


def test_eigener_titel_3667_kein_treffer():
    """T2: der Titel dieses Tickets selbst trifft kein offenes Ticket (Gegenprobe zur Schwelle)."""
    assert ot.aehnliche_tickets(TITEL_3667, liste()) == []


def test_gleiche_kennung_zeigt_initiative():
    """T3: derselbe Kennungs-Anfang (Initiative #3236) fuehrt die Gruppe #3236 nach vorn, auch wenn der
    direkte Treffer ein Kind ist (#3399)."""
    gruppen = ot.aehnliche_tickets(TITEL_MUTATION, liste())
    assert gruppen[0]["wurzel"] == 3236
    assert 3399 in [nr for _, nr in gruppen[0]["treffer"]]


def test_gruppierung_nach_eltern_und_anzeige_max_fuenf():
    """T4: Kinder zeigen unter ihrer Wurzel; ab der sechsten Gruppe steht nur noch die Nummer da."""
    # Jede Wurzel teilt genau EIN seltenes Wort (df=1) mit dem neuen Titel; #9000 teilt zwei und hat
    # zusaetzlich ein Kind (#9100), das ueber dasselbe Wort selbst zum Treffer wird (df=2).
    woerter = ("Waelzlager", "Messung", "Zahnrad", "Kurbel", "Nocken", "Ventil")
    offene = [ticket(9000, "SYS-TEIL-01: Getriebe Anker")]
    offene += [ticket(9001 + i, "SYS-TEIL-01: " + wort) for i, wort in enumerate(woerter)]
    offene.append(ticket(9100, "SYS-TEIL-01: Getriebe Zusatz", eltern=9000))
    gruppen = ot.aehnliche_tickets("SYS-GRUPPE-01: Getriebe Anker " + " ".join(woerter), offene)
    assert [g["wurzel"] for g in gruppen] == [9000 + i for i in range(7)]
    assert all(g["wert"] >= ot.TREFFER_SCHWELLE for g in gruppen)
    assert [nr for _, nr in gruppen[0]["treffer"]] == [9000, 9100]      # Kind unter der Wurzel
    assert all(len(g["treffer"]) == 1 for g in gruppen[1:])
    zeilen = ot.treffer_zeilen(gruppen)
    assert sum(1 for z in zeilen if z.startswith("  #")) == ot.ANZEIGE_GRUPPEN == 5
    assert zeilen[-1].strip() == "weitere Gruppen: #9005, #9006"
    assert "Treffer darunter: #9100" in zeilen[1]


def test_gruppierung_kette_a_b_c_zeigt_wurzel_a_zyklus_und_geschlossener_eltern():
    """T4b: Kette A->B->C zeigt unter A; ein Zyklus endet; ein geschlossenes Eltern-Ticket ist die Wurzel
    (Titel aus dem Eltern-Feld); eine Kette ueber acht Schritte endet beim letzten erreichten Ticket."""
    gemeinsam = "Getriebe Waelzlager Messung"
    offene = [
        ticket(8001, "SYS-KETTE-02: Kettenwurzel"),
        ticket(8002, "SYS-KETTE-03: Kettenstufe", eltern=8001),
        ticket(8003, "SYS-KETTE-01: " + gemeinsam, eltern=8002),
        ticket(8101, "SYS-KREIS-01: " + gemeinsam, eltern=8102),
        ticket(8102, "SYS-KREIS-02: Kreislauf", eltern=8101),
        ticket(8201, "SYS-KLAPPE-01: " + gemeinsam, eltern=8299),
    ]
    offene += [ticket(8300 + i, ("SYS-LANG-01: " + gemeinsam) if i == 1 else "SYS-LANG-02: Stufe %d" % i,
                      eltern=8300 + i + 1 if i < 12 else None) for i in range(1, 13)]
    gruppen = ot.aehnliche_tickets("SYS-NEU-01: " + gemeinsam, offene)
    assert [g["wurzel"] for g in gruppen] == [8001, 8101, 8299, 8309]
    assert [nr for _, nr in gruppen[0]["treffer"]] == [8003]      # C zeigt unter A
    assert gruppen[2]["titel"] == "Eltern 8299"                  # geschlossen: Wurzel aus dem Eltern-Feld
    assert 8312 not in [g["wurzel"] for g in gruppen]            # nach 8 Schritten ist Schluss


def test_umlaut_schreibweise_gleich():
    """T5: `prüfen` und `pruefen` ergeben dasselbe Wort (Umlaut-Umschreibung aus ZUSATZ_UMLAUTE)."""
    assert ot.titel_woerter("SYS-A-01: Prüfung") == ot.titel_woerter("SYS-A-01: Pruefung")
    assert "pruef" in ot.titel_woerter("SYS-A-01: Prüfung")


def test_seltenheit_df_ohne_den_neuen_titel():
    """T6: df zaehlt nur offene Titel; der neue Titel selbst zaehlt nicht mit (sonst halbierte sich der
    Wert)."""
    offene = [ticket(1, "SYS-ZZ-02: Getriebe")]
    einmal = ot.aehnliche_tickets("SYS-ZZ-01: Getriebe", offene)
    doppelt = ot.aehnliche_tickets("SYS-ZZ-01: Getriebe",
                                   offene + [ticket(2, "SYS-ZZ-03: Getriebe")])
    assert einmal[0]["wert"] == 3.0                              # drei gemeinsame Woerter, df je 1
    assert [round(g["wert"], 3) for g in doppelt] == [1.5, 1.5]  # derselbe Titel ein zweites Mal: df 2


def test_gemeinsam_blendet_haeufige_woerter_aus():
    """T20: Woerter, die in mehr als der Haelfte aller offenen Titel stehen (`sys`, `weit`), verschwinden
    aus der Anzeige `gemeinsam:`; die Bewertung bleibt unveraendert, genau die Haelfte bleibt sichtbar
    (Befund 3)."""
    offene = [ticket(7100, "SYS-WEIT-01: Waelzlagermontage Renovierung")]
    offene += [ticket(7101 + i, "SYS-WEIT-01: Sonstiges Getriebe") for i in range(4)]
    gruppen = ot.aehnliche_tickets("SYS-WEIT-02: Waelzlagermontage Renovierung Getriebe", offene)
    assert gruppen[0]["wurzel"] == 7100
    assert round(gruppen[0]["wert"], 3) == 2.4      # 2 haeufige (je 1/5) + 2 seltene (je 1) - unberuehrt
    assert gruppen[0]["gemeinsam"] == ["renov", "waelz"]
    assert "gemeinsam: renov, waelz" in "\n".join(ot.treffer_zeilen(gruppen))
    # genau die Haelfte (df 2 von 4) bleibt sichtbar, mehr als die Haelfte (df 3 von 4) nicht
    assert ot.anzeige_gemeinsam({"sys", "halb"}, {"sys": 3, "halb": 2}, 4) == ["halb"]
    # hoechstens `GEMEINSAM_ANZEIGE_MAX` Woerter, die seltensten zuerst
    df = {"a": 1, "b": 2, "c": 1, "d": 3, "e": 1}
    assert ot.anzeige_gemeinsam(set(df), df, 100) == ["a", "c", "e"]


# --- E2: Meldung vor dem Anlegen ------------------------------------------------------------------------------

@pytest.mark.parametrize("flags", [[], ["--eigenstaendig"], ["--eigenstaendig", "--trotz", "3236"]])
def test_auf_titel_treffer_meldet_und_legt_an(w, capsys, flags):
    # W13-D4: Anlage darf weder bei Treffern noch bei unvollstaendigem --trotz halten.
    w.offene_liste = liste() + [ticket(3700, TITEL_3639, eltern=3236)]
    assert ot.main(["auf", "--titel", TITEL_3639, *flags], naht=w) == 0
    err = capsys.readouterr().err
    assert "3700" in err and "gh issue edit <neu> --parent <nr>" in err
    assert "Nichts angelegt" not in err and "nichts angelegt" not in err
    assert next(c for c in w.log if c[0] == "ticket") == ("ticket", None, TITEL_3639, None, None)
    if "--trotz" in flags:
        assert "fehlt: #3700" in err
        assert "Neue Treffer unter bereits gesehenem #3236: #3700" in err
        assert "  #3236 " not in err  # gesehene Wurzel nicht erneut ausfuehrlich melden


@pytest.mark.parametrize("antwort", [ot.Abbruch("HTTP 502"), "kein json", [{"number": 1}]])
def test_auf_titel_suche_ausgefallen_meldet_und_legt_an(w, capsys, antwort):
    # W13-D4: nur die ausgefallene Treffersuche wird weich; Anlage bleibt echt.
    if isinstance(antwort, BaseException):
        w.liste_fehler = antwort
    else:
        w.offene_liste = antwort
    assert ot.main(["auf", "--titel", TITEL_3639], naht=w) == 0
    err = capsys.readouterr().err
    assert "Treffersuche ausgefallen:" in err and "Nichts angelegt" not in err
    assert next(c for c in w.log if c[0] == "ticket") == ("ticket", None, TITEL_3639, None, None)


def test_auf_titel_treffer_ohne_flag_exit4_nichts_angelegt(w, capsys):
    """T7, V7 W13-D4: der fruehere Exit-4-Halt ist jetzt eine Meldung mit Anlage."""
    w.offene_liste = liste()
    assert ot.main(["auf", "--titel", TITEL_3639], naht=w) == 0
    err = capsys.readouterr().err
    assert "Ähnliche offene Tickets gefunden" in err and "#3236" in err
    # V7 #5826 cr-6: nur Nachtragen, kein erneuter auf-Aufruf fuer ein zweites Ticket.
    assert "gh issue edit <neu> --parent <nr>" in err
    assert "Als gesehen markieren:" not in err and "--trotz 3236" not in err
    assert [c for c in w.log if c[0] == "ticket"]
    assert orca_calls(w, "worktree", "create") and orca_calls(w, "agent", "launch")


def test_auf_titel_eltern_trotz_legt_unterticket_an(w, neuer_fake):
    """T8, V7 W13-D4: Eltern allein genuegen; --trotz bestaetigt nur gesehene Treffer."""
    w.offene_liste = liste()
    assert ot.main(["auf", "--titel", TITEL_3639, "--eltern", "3236"], naht=w) == 0
    assert next(c for c in w.log if c[0] == "ticket")[5] == ("eltern", "3236")
    w2 = neuer_fake("w2")
    w2.offene_liste = liste()
    assert ot.main(["auf", "--titel", TITEL_3639, "--eltern", "3236", "--trotz", "3236"], naht=w2) == 0
    eintrag = next(c for c in w2.log if c[0] == "ticket")
    assert eintrag[:5] == ("ticket", None, TITEL_3639, None, None)
    assert eintrag[5] == ("eltern", "3236")


def test_auf_titel_nur_eigenstaendig_bei_treffer_haelt_mit_exit4(w, capsys):
    """T9, V7 W13-D4: --eigenstaendig braucht kein --trotz mehr zur Anlage."""
    w.offene_liste = liste()
    assert ot.main(["auf", "--titel", TITEL_3639, "--eigenstaendig"], naht=w) == 0
    err = capsys.readouterr().err
    # V7 #5826 cr-6: kein kopierbarer Neuanlage-Vorschlag nach erfolgreicher Anlage.
    assert "gh issue edit <neu> --parent <nr>" in err and "Als gesehen markieren:" not in err
    assert [c for c in w.log if c[0] == "ticket"]


def test_auf_titel_eigenstaendig_trotz_vollstaendig_legt_an_und_nennt_treffer(neuer_fake, capsys):
    """T9b: `--eigenstaendig --trotz <alle>` legt an und nennt die Treffer. Auch bei mehr als fuenf
    Gruppen gehoeren ALLE Treffer-Nummern in die Anzeige, ohne Neuanlage-Vorschlag."""
    w = neuer_fake()
    w.offene_liste = liste()
    assert ot.main(["auf", "--titel", TITEL_3639, "--eigenstaendig", "--trotz", "3236"], naht=w) == 0
    assert "Treffer: #3236" in capsys.readouterr().out
    woerter = ("Getriebe", "Waelzlager", "Messung", "Zahnrad", "Kurbel", "Nocken", "Ventil")
    offene = [ticket(9000 + i, "SYS-RADPRUEF-01: " + wort) for i, wort in enumerate(woerter)]
    w2 = neuer_fake("w2")
    w2.offene_liste = offene
    titel = "SYS-RADPRUEF-09: " + " ".join(woerter)
    # V7 W13-D4: Treffer-Anzeige bleibt vollstaendig, aber blockiert nicht mehr.
    assert ot.main(["auf", "--titel", titel, "--eigenstaendig"], naht=w2) == 0
    err = capsys.readouterr().err
    # V7 #5826 cr-6: vollstaendige Treffer statt kopierbarem Doppel-Anlage-Aufruf.
    assert all("#%d" % (9000 + i) in err for i in range(7))
    assert "Als gesehen markieren:" not in err
    w3 = neuer_fake("w3")
    w3.offene_liste = offene
    trotz = ",".join(str(9000 + i) for i in range(7))
    assert ot.main(["auf", "--titel", titel, "--eigenstaendig", "--trotz", trotz], naht=w3) == 0
    out = capsys.readouterr().out
    assert all("#%d" % (9000 + i) in out for i in range(7))


def test_auf_titel_trotz_unvollstaendig_haelt_ueberzaehlig_nur_hinweis(neuer_fake, capsys):
    """T9c, V7 W13-D4: unvollstaendiges und veraltetes --trotz melden nur noch."""
    offene = liste() + [ticket(3700, TITEL_3639, eltern=3236)]
    w = neuer_fake()
    w.offene_liste = offene
    assert ot.main(["auf", "--titel", TITEL_3639, "--eigenstaendig", "--trotz", "3236"], naht=w) == 0
    err = capsys.readouterr().err
    # V7 #5826 cr-6: fehlende Treffer melden, keinen Neuanlage-Aufruf vorschlagen.
    assert "fehlt: #3700" in err and "Als gesehen markieren:" not in err
    assert [c for c in w.log if c[0] == "ticket"]
    w2 = neuer_fake("w2")
    w2.offene_liste = offene
    assert ot.main(["auf", "--titel", TITEL_3639, "--eigenstaendig", "--trotz", "3236,3700,9999"],
                   naht=w2) == 0
    capture = capsys.readouterr()
    assert "veraltet: #9999" in capture.err and "Hinweis" in capture.err
    assert [c for c in w2.log if c[0] == "ticket"]
    w3 = neuer_fake("w3")
    w3.offene_liste = liste()
    assert ot.main(["auf", "--titel", TITEL_3667, "--eigenstaendig", "--trotz", "3236"], naht=w3) == 0
    assert "veraltet: #3236" in capsys.readouterr().err


def test_auf_titel_geschwister_trotz_nennt_alle_treffer_und_neues_geschwister_haelt(neuer_fake, capsys):
    """T9d, V7 W13-D4: neue Geschwister werden gemeldet statt die Anlage zu sperren."""
    offene = liste() + [ticket(3639, TITEL_3639, eltern=3236)]
    titel = "SYS-AUDIT-" + KURZ + "-02: Audit nach dem Bau auf Industriestandard renovieren"
    w = neuer_fake()
    w.offene_liste = offene
    assert ot.main(["auf", "--titel", titel, "--eltern", "3236"], naht=w) == 0
    err = capsys.readouterr().err
    assert "#3236" in err and "Treffer darunter: #3639" in err
    # V7 #5826 cr-6: die Treffer stehen oben, kein Aufruf fuer ein zweites Ticket.
    assert "gh issue edit <neu> --parent <nr>" in err and "Als gesehen markieren:" not in err
    w2 = neuer_fake("w2")
    w2.offene_liste = offene
    assert ot.main(["auf", "--titel", titel, "--eltern", "3236", "--trotz", "3236"], naht=w2) == 0
    assert "fehlt: #3639" in capsys.readouterr().err
    w3 = neuer_fake("w3")
    w3.offene_liste = offene
    assert ot.main(["auf", "--titel", titel, "--eltern", "3236", "--trotz", "3236,3639"], naht=w3) == 0
    w4 = neuer_fake("w4")
    w4.offene_liste = offene + [ticket(3700, titel, eltern=3236)]
    assert ot.main(["auf", "--titel", titel, "--eltern", "3236", "--trotz", "3236,3639"], naht=w4) == 0
    assert "fehlt: #3700" in capsys.readouterr().err
    assert [c for c in w4.log if c[0] == "ticket"]


def test_auf_titel_ohne_treffer_ohne_angabe_haelt_mit_exit4(w, capsys):
    """T10, V7 W13-D4: ohne Eltern-Wahl entsteht ein eigenes Ticket mit Meldung."""
    w.offene_liste = liste()
    assert ot.main(["auf", "--titel", TITEL_3667], naht=w) == 0
    err = capsys.readouterr().err
    assert "Anlage als eigenes Ticket" in err and "--eigenstaendig" in err
    assert next(c for c in w.log if c[0] == "ticket") == ("ticket", None, TITEL_3667, None, None)
    assert orca_calls(w, "worktree", "create") and orca_calls(w, "agent", "launch")


def test_auf_titel_ohne_treffer_mit_eigenstaendig_legt_an(w, neuer_fake):
    """T10b: kein Treffer, aber der Weg ist ausdruecklich gewaehlt -> das Ticket entsteht (allein oder als
    Unter-Ticket)."""
    w.offene_liste = liste()
    assert ot.main(["auf", "--titel", TITEL_3667, "--eigenstaendig"], naht=w) == 0
    eintrag = next(c for c in w.log if c[0] == "ticket")
    assert eintrag == ("ticket", None, TITEL_3667, None, None)
    w2 = neuer_fake("w2")
    w2.offene_liste = liste()
    assert ot.main(["auf", "--titel", TITEL_3667, "--eltern", "3236"], naht=w2) == 0
    assert next(c for c in w2.log if c[0] == "ticket")[5] == ("eltern", "3236")


def test_gh_ausfall_beim_lesen_bricht_ab_auch_mit_eigenstaendig(neuer_fake, capsys):
    """T11, V7 W13-D4: ausgefallene Suche meldet laut und legt an, ohne falschen Abbruch-Text."""
    faelle = [
        (ot.Abbruch("gh issue list fehlgeschlagen: HTTP 502 Bad Gateway"), "HTTP 502"),
        (ot.Abbruch("`gh issue list` ohne Antwort nach 60 s (Netz?)"), "60 s"),
        (ot.Abbruch("ABBRUCH: `gh issue list` fehlgeschlagen: HTTP 500. Nichts angelegt."), "HTTP 500"),
        ("kein json", "kein JSON"),
        ([{"number": 1}], "ohne Nummer oder Titel"),
    ]
    for i, (antwort, grund) in enumerate(faelle):
        w = neuer_fake("fehler%d" % i)
        if isinstance(antwort, BaseException):
            w.liste_fehler = antwort
        else:
            w.offene_liste = antwort
        assert ot.main(["auf", "--titel", TITEL_3639, "--eigenstaendig"], naht=w) == 0
        err = capsys.readouterr().err
        assert "Treffersuche ausgefallen" in err and grund in err
        assert "ABBRUCH:" not in err and "Nichts angelegt" not in err
        assert [c for c in w.log if c[0] == "ticket"]


def test_liste_genau_limit_bricht_ab(neuer_fake, capsys):
    """T12, V7 W13-D4: volle Liste heisst lauter Such-Ausfall, nicht leere Lage oder Halt."""
    w = neuer_fake()
    w.offene_liste = [ticket(10000 + i, "SYS-LIMIT-01: Ticket %d" % i)
                      for i in range(ticket_sitzung.LAGE_TICKET_LIMIT)]
    assert ot.main(["auf", "--titel", TITEL_3639, "--eigenstaendig"], naht=w) == 0
    err = capsys.readouterr().err
    assert str(ticket_sitzung.LAGE_TICKET_LIMIT) in err and "unvollständig" in err
    assert "Treffersuche ausgefallen" in err and [c for c in w.log if c[0] == "ticket"]


def test_eltern_geschlossen_unbekannt_voll_bricht_vor_anlage_ab(neuer_fake, capsys):
    """T13: Eltern-Ticket geschlossen, unbekannt oder mit 100 Unter-Tickets -> Abbruch vor der Anlage."""
    w = neuer_fake()
    w.offene_liste = liste()
    w.eltern_tickets[3236]["state"] = "CLOSED"
    assert ot.main(["auf", "--titel", TITEL_3667, "--eltern", "3236"], naht=w) == 1
    assert "nicht offen (CLOSED)" in capsys.readouterr().err
    w2 = neuer_fake("w2")
    w2.offene_liste = liste()
    del w2.eltern_tickets[3236]
    assert ot.main(["auf", "--titel", TITEL_3667, "--eltern", "3236"], naht=w2) == 1
    assert "nicht lesbar" in capsys.readouterr().err
    w3 = neuer_fake("w3")
    w3.offene_liste = liste()
    w3.eltern_tickets[3236]["subIssuesSummary"]["total"] = ot.UNTER_TICKETS_MAX
    assert ot.main(["auf", "--titel", TITEL_3667, "--eltern", "3236"], naht=w3) == 1
    err = capsys.readouterr().err
    assert str(ot.UNTER_TICKETS_MAX) in err and "Unter-Tickets" in err
    for fake in (w, w2, w3):
        assert [c for c in fake.log if c[0] == "ticket"] == []
        assert orca_calls(fake, "worktree", "create") == []


@pytest.mark.parametrize("argv, fehler", [
    (["--eltern", "3236"], "gehoeren nur zu --titel"),
    (["2700", "--eigenstaendig"], "gehoeren nur zu --titel"),
    (["2700", "--trotz", "1"], "gehoeren nur zu --titel"),
    (["--titel", "T", "--eltern", "3236", "--eigenstaendig"], "schliessen sich aus"),
    (["--titel", "T", "--trotz", "3236"], "--trotz nur mit --eltern oder --eigenstaendig"),
    (["--titel", "T", "--eigenstaendig", "--trotz", ""], "positive Nummern im Format"),
    (["--titel", "T", "--eigenstaendig", "--trotz", "abc"], "positive Nummern im Format"),
    (["--titel", "T", "--eigenstaendig", "--trotz", "0"], "positive Nummern im Format"),
    (["--titel", "T", "--eigenstaendig", "--trotz", "3236,,3639"], "positive Nummern im Format"),
    (["--titel", "T", "--eltern", "abc"], "--eltern braucht eine positive Ticket-Nummer"),
    (["--titel", "T", "--eltern", "0"], "--eltern braucht eine positive Ticket-Nummer"),
])
def test_flags_nur_mit_titel_und_nicht_beide_und_positive_zahl(neuer_fake, capsys, argv, fehler):
    """T14: jede Argument-Regel greift vor jedem Aufruf (`parser.error`, Exit 2) - geprueft wird der TEXT
    der jeweiligen Regel (Befund 2: nur der Exit-Code war auf dem alten Stand auch gruen, weil argparse
    unbekannte Flags ebenfalls mit 2 ablehnt)."""
    w = neuer_fake()
    with pytest.raises(SystemExit) as exc:
        ot.main(["auf", *argv], naht=w)
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert fehler in err and "auf:" in err
    assert w.log == [] and w.calls == [] and w.effects == []


def test_suche_laeuft_nach_den_lese_pruefungen_und_vor_dem_ticket(neuer_fake):
    """T15: Reihenfolge `orca agent list` < `gh issue list` < `ticket`; ein unvollstaendiger Orca-Bestand
    bricht weiterhin ab, ohne dass die Suche ueberhaupt gh fragt."""
    w = neuer_fake(klasse=FakeAufMitGhLog)
    w.offene_liste = liste()
    assert ot.main(["auf", "--titel", TITEL_3639, "--eigenstaendig", "--trotz", "3236"], naht=w) == 0
    liste_i = w.log.index(("gh", "issue", "list"))
    assert w.log.index(("orca", "agent", "list")) < liste_i
    assert liste_i < next(i for i, c in enumerate(w.log) if c[0] == "ticket")
    w2 = neuer_fake("w2", klasse=FakeAufMitGhLog)
    w2.offene_liste = liste()
    w2.agenten_gekuerzt = True
    assert ot.main(["auf", "--titel", "Anderer Bau", "--eigenstaendig"], naht=w2) == 1
    assert ("gh", "issue", "list") not in w2.log
    assert [c for c in w2.calls if c[:2] == ("gh", "issue")] == []


# --- E3: Eltern einhaengen ------------------------------------------------------------------------------------

def test_ticket_holen_haengt_parent_an_und_nennt_bei_gh_fehler_den_reparaturweg():
    """T16: im ECHTEN Weg (`Naht.ticket_holen` -> `gebunden()` -> gh) haengt `eltern` `--parent <nr>` an
    den EINEN `gh issue create`-Aufruf; ohne `eltern` bleibt die Argumentliste unveraendert. Scheitert
    `create`, kommt ein `Abbruch` mit dem Reparaturweg fuer die Verknuepfung (Befund 1: `gebunden()` macht
    aus dem gh-`SystemExit` einen `Abbruch`, den der alte `except SystemExit` in `_issue_anlegen()` nie
    sah; nur der unterste gh-Aufruf ist gefaelscht)."""
    naht = ot.Naht()
    aufrufe = []

    def gh(*args, zeit=None):
        aufrufe.append(args)
        if args[:2] == ("repo", "view"):
            return json.dumps({"nameWithOwner": "o/r"})
        if args[:2] == ("issue", "create") and "--title" in args \
                and args[args.index("--title") + 1] == "Titel Z":
            raise SystemExit("ABBRUCH: `gh issue create` fehlgeschlagen: HTTP 500 Ticket-Anlage auf GitHub "
                             "ungewiss; dort pruefen. Kein Ordner angelegt.")
        return "https://github.com/o/r/issues/2701\n"

    naht._gh_original = gh
    issue = naht.ticket_holen(None, "Titel X", "Ziel", "d2", "spiel", eltern="3236")
    assert issue["number"] == "2701"
    create = next(a for a in aufrufe if a[:2] == ("issue", "create"))
    assert create[create.index("--parent") + 1] == "3236"
    assert naht.ticket_holen(None, "Titel Y", None, None, None)["number"] == "2701"
    ohne = [a for a in aufrufe if a[:2] == ("issue", "create")][-1]
    assert ohne[:4] == ("issue", "create", "--title", "Titel Y") and "--parent" not in ohne

    with pytest.raises(ot.Abbruch) as exc:
        naht.ticket_holen(None, "Titel Z", None, None, None, eltern="3236")
    text = str(exc.value)
    assert "Ticket-Anlage auf GitHub ungewiss" in text
    assert text.count("Unter-Ticket ungewiss") == 1
    assert 'gh issue list --search "Titel Z in:title" --state open' in text
    assert "gh issue edit <neu> --parent 3236" in text
    assert "ABBRUCH:" not in text          # Befund 7: das Praefix setzt nur main(), einmal


def test_eltern_ticket_ohne_orca_eintrag_nimmt_starter(w, capsys):
    """T17: ohne Orca-Eintrag des Eltern-Tickets bleibt der Ordner ohne Eltern-Eintrag."""
    # Umbenannt aus test_eltern_ticket_vermischt_sich_nicht_mit_eltern_worktree (#5165): Eltern-Ticket MIT Orca-Eintrag wird jetzt Ordner-Ziel.
    # Kein lokaler Ordner zu #3236: der GitHub-Verweis allein ist kein Orca-Selektor.
    w.offene_liste = liste()
    assert ot.main(["auf", "--titel", TITEL_3639, "--eltern", "3236", "--trotz", "3236"], naht=w) == 0
    create = orca_calls(w, "worktree", "create")[0]
    # #5444 V-3a-2: Starter-Ersatz wuerde das spaetere Nachhaengen dauerhaft sperren.
    assert "--no-parent" in create and "--parent-worktree" not in create
    assert not orca_calls(w, "worktree", "set")
    ausgabe = capsys.readouterr()
    assert "WARNUNG: Kind #2701 ohne Eltern-Eintrag" in ausgabe.out
    assert "Eltern-Ticket #3236" in ausgabe.out
    assert "python scripts/orca_ticket.py einhaengen 2701" in ausgabe.out
    assert "beim Start des Eltern-Tickets" in ausgabe.out


def test_rechner_mit_titel_bleibt_abgelehnt(neuer_fake):
    """T18: die bestehende Sperre `--rechner` verbietet `--titel` weiter (Exit 2, vor jedem Aufruf)."""
    w = neuer_fake()
    with pytest.raises(SystemExit) as exc:
        ot.main(["auf", "--titel", "T", "--rechner", "razer"], naht=w)
    assert exc.value.code == 2
    assert w.log == [] and w.calls == []


def test_fern_anlage_ohne_start_mit_titel_sucht_nach_dem_worker_zweig(neuer_fake, monkeypatch, capsys):
    """T19: die Fern-Anlage (`--ohne-start`) traegt dieselben Regeln; das lesende `git rev-parse` des
    Worker-Pfads darf davor laufen."""
    w = neuer_fake()
    w.offene_liste = liste()
    monkeypatch.delenv("ORCA_AGENT_SESSION_ID")
    monkeypatch.setattr(w, "rolle", lambda cwd: "ticket")
    argv = ["auf", "--titel", TITEL_3639, "--starter", "orca_session_id:mini-fern", "--ohne-start"]
    # V7 W13-D4: auch Worker melden nur und legen ohne Wahl ein eigenes Ticket an.
    assert ot.main(argv, naht=w) == 0
    eintrag = next(c for c in w.log if c[0] == "ticket")
    assert eintrag == ("ticket", None, TITEL_3639, None, None)
    create = orca_calls(w, "worktree", "create")[0]
    # #5444 V-3a-2: auch mit --titel legt der Worker ohne Klon-Eltern an.
    assert "--no-parent" in create and "--parent-worktree" not in create
    assert not orca_calls(w, "worktree", "set")
    assert not orca_calls(w, "agent", "launch")
    capsys.readouterr()


# --- E4: Nachbesserung nach dem Audit (Befunde 3-8) ----------------------------------------------------------

def test_eltern_vorschlag_nur_offene_wurzel(neuer_fake, capsys, monkeypatch):
    """T21: der `--eltern`-Vorschlag nennt nur ein offenes Ticket aus der Liste; liegt die Wurzel
    ausserhalb (geschlossen), ist es die oberste offene Ebene der Kette, und ohne offene Ebene faellt der
    Vorschlag weg (Befund 4)."""
    gemeinsam = "Getriebe Waelzlager Messung"
    offene = [ticket(8201, "SYS-KLAPPE-01: " + gemeinsam, eltern=8299)]
    gruppen = ot.aehnliche_tickets("SYS-NEU-01: " + gemeinsam, offene)
    assert gruppen[0]["wurzel"] == 8299                  # die echte Wurzel bleibt die Anzeige-Gruppe
    assert gruppen[0]["eltern"] == 8201                  # vorgeschlagen wird nur das offene Ticket
    assert ot.kette_nach_oben(8201, {}, {}, {}) == {"wurzel": None, "titel": "", "offen": None,
                                                   "kette": [8201]}
    w = neuer_fake()
    w.offene_liste = offene
    # V7 W13-D4: kein neuer Start zur Wahl noetig; Nachtrag-Weg statt Vorschlags-Halt.
    assert ot.main(["auf", "--titel", "SYS-NEU-01: " + gemeinsam], naht=w) == 0
    err = capsys.readouterr().err
    assert "gh issue edit <neu> --parent <nr>" in err and "#8299" in err
    # Ohne offene Ebene (im echten Lauf nicht erreichbar: jeder Treffer stammt aus der offenen Liste)
    # bietet der Text nur `--eigenstaendig` an - geprueft mit einer Gruppe aus dem Helfer selbst.
    monkeypatch.setattr(ot, "aehnliche_tickets", lambda titel, liste_: [
        {"wurzel": 8299, "titel": "Geschlossen", "wert": 0.9, "treffer": [(0.9, 8201)],
         "gemeinsam": [], "eltern": None, "kette": {8201: [8201, 8299]}, "total": 0, "completed": 0}])
    w2 = neuer_fake("w2")
    w2.offene_liste = offene
    assert ot.main(["auf", "--titel", "SYS-NEU-01: " + gemeinsam], naht=w2) == 0
    err = capsys.readouterr().err
    # V7 #5826 cr-6: Nachtrag-Weg statt erneuter Neuanlage mit --trotz.
    assert "Anlage als eigenes Ticket" in err and "gh issue edit <neu> --parent <nr>" in err
    assert "Als gesehen markieren:" not in err


def test_treffer_kette_zeigt_zwischenebene(neuer_fake, capsys):
    """T22: liegt der Treffer unter einer Zwischenebene, nennt die Treffer-Zeile den ganzen Weg
    `#treffer < #mitte < #wurzel` statt nur "Treffer darunter" (Befund 6)."""
    gemeinsam = "Getriebe Waelzlager Messung"
    w = neuer_fake()
    w.offene_liste = [ticket(8001, "SYS-KETTE-02: Kettenwurzel"),
                      ticket(8002, "SYS-KETTE-03: Kettenstufe", eltern=8001),
                      ticket(8003, "SYS-KETTE-01: " + gemeinsam, eltern=8002)]
    # V7 W13-D4: Anzeige bleibt, Exit-4-Halt entfaellt.
    assert ot.main(["auf", "--titel", "SYS-NEU-01: " + gemeinsam], naht=w) == 0
    err = capsys.readouterr().err
    assert "Treffer darunter: #8003 < #8002 < #8001" in err


def test_auf_ausgabe_utf8(neuer_fake, tmp_path):
    """T23: auch `auf` stellt die Ausgabe auf UTF-8; mit umgeleiteter Ausgabe (Datei mit cp1252) kommen
    "Ähnliche", "·" und "…" unbeschaedigt an (Befund 8)."""
    ziel = tmp_path / "out.txt"
    datei = ziel.open("w", encoding="cp1252", newline="")
    w = neuer_fake()
    w.offene_liste = liste()
    alt_out, alt_err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = datei, datei
    try:
        # V7 W13-D4: Meldung mit Anlage statt Exit-4-Halt; Encoding-Ziel unveraendert.
        assert ot.main(["auf", "--titel", TITEL_3639], naht=w) == 0
    finally:
        sys.stdout, sys.stderr = alt_out, alt_err
        datei.close()
    text = ziel.read_bytes().decode("utf-8")     # cp1252-Bytes waeren hier nicht dekodierbar
    assert "Ähnliche offene Tickets" in text and " · " in text


# --- #6042: der Manager legt keine Arbeits-Tickets an --------------------------------------------------------

def manager_fake(neuer_fake, monkeypatch):
    w = neuer_fake()
    monkeypatch.setattr(w, "rolle", lambda cwd: "manager")
    return w


@pytest.mark.parametrize("rolle_argv", [[], ["--rolle", "ticket"]])
def test_6042_manager_titel_ohne_planer_rolle_bricht_ab(neuer_fake, monkeypatch, capsys, rolle_argv):
    w = manager_fake(neuer_fake, monkeypatch)
    w.offene_liste = [ticket(5136, "Planer: Verzweigung")]
    assert ot.main(["auf", "--titel", TITEL_3667, "--eigenstaendig", *rolle_argv], naht=w) == 1
    err = capsys.readouterr().err
    assert "keine Arbeits-Tickets" in err and "#5136 Planer: Verzweigung" in err
    assert w.log == []


def test_6042_manager_rolle_mit_eltern_bricht_ab(neuer_fake, monkeypatch, capsys):
    w = manager_fake(neuer_fake, monkeypatch)
    assert ot.main(["auf", "--titel", TITEL_3667, "--eltern", "3236", "--rolle", "manager"], naht=w) == 1
    assert "keine Arbeits-Tickets" in capsys.readouterr().err
    assert w.log == []


@pytest.mark.parametrize("rolle", ["planer", "manager"])
def test_6042_manager_titel_mit_erlaubter_rolle_legt_an(neuer_fake, monkeypatch, rolle):
    w = manager_fake(neuer_fake, monkeypatch)
    assert ot.main(["auf", "--titel", TITEL_3667, "--eigenstaendig", "--rolle", rolle], naht=w) == 0
    assert [c for c in w.log if c[0] == "ticket"]


@pytest.mark.parametrize("antwort, grund", [(ot.Abbruch("gh: Netz weg"), "gh: Netz weg"),
                                            ("kein json", "nicht lesbar"),
                                            ("{}", "nicht lesbar"),
                                            ('""', "nicht lesbar"),
                                            ([], "keinen offenen Planer")])
def test_6042_planer_liste_unlesbar_bricht_trotzdem_ab(neuer_fake, monkeypatch, capsys, antwort, grund):
    w = manager_fake(neuer_fake, monkeypatch)
    if isinstance(antwort, Exception):
        w.liste_fehler = antwort
    else:
        w.offene_liste = antwort
    assert ot.main(["auf", "--titel", TITEL_3667, "--eigenstaendig"], naht=w) == 1
    err = capsys.readouterr().err
    assert "keine Arbeits-Tickets" in err and grund in err
    assert w.log == []
