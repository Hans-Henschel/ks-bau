"""Einheitstests scripts/halte_tafel.py W-HT-3 (Ticket #1867): was die neun Abnahme-Beispiele nicht abdecken.

Kein Netz: die eine gh-Naht `halte_tafel._gh` wird durch eine Attrappe ersetzt. Die abgenommenen Beispiele stehen in
tests/test_halte_tafel_w_ht_3_beispiele.py (dort nicht anfassen).
"""
import importlib.util
import json
from pathlib import Path
import re
import subprocess

import pytest
from _gh_kommentar_seiten import rest_antwort  # #5423: rohe API-Attrappen auf Einzelseiten aufteilen.

SKRIPTE = Path(__file__).resolve().parents[1] / "scripts"
TAFEL = "9000"
GUT = ["--frage", "F", "--wahl", "W", "--grund", "G", "--rueckholweg", "R", "--gegencheck", "entfällt, weil kein Grund"]


def test_e4_benannter_kommentar_zaehlt_nur_einen_halt():
    ht = _modul()
    kommentar = {"createdAt": "2026-11-30T12:00:00Z", "body": (
        "Stopp (5): Graph-Lauf angehalten.\n"
        "Wartet auf Hans: [halt-20261130T120000_000001Z] Pruefer-Einwand offen\n"
        "Wirkung: kein weiterer Bau. Wie weiter?")}
    halte = ht._halte_in([kommentar], "2026-11-01")
    assert len(halte) == 1
    assert halte[0][1] == "Stopp (5)"


def _modul():
    spec = importlib.util.spec_from_file_location("halte_tafel_test_w3", SKRIPTE / "halte_tafel.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


class Welt:
    def __init__(self, ht):
        self.ht = ht
        self.tickets = {TAFEL: self._t(), "1844": self._t(), "1845": self._t()}
        self.naechste = 100
        self.schreibend = []
        self.listen_zusatz = 0            # so viele Fuell-Tickets zusaetzlich in der Ticket-Liste
        self.total_zusatz = 0             # GitHub meldet so viele Tickets mehr (totalCount), als es liefert
        self.seiten = 0                   # Seitenzahl der letzten Ticket-Liste

    @staticmethod
    def _t(kommentare=(), labels=()):
        return {"labels": list(labels), "comments": list(kommentare)}

    def kommentar(self, nr, text, zeit="2026-11-13T12:00:00Z"):
        self.naechste += 1
        self.tickets[nr]["comments"].append({"id": self.naechste, "created_at": zeit, "body": text,
                                              "html_url": "https://github.com/t/r/issues/%s#issuecomment-%d" % (nr, self.naechste)})
        return str(self.naechste)

    def _liste(self, args):
        """GraphQL-Ticketliste in Seiten zu 100 (`--paginate --slurp`)."""
        abfrage = next(a for a in args if a.startswith("query="))
        marke = re.search(r'labels:\["([^"]+)"\]', abfrage)
        liste = [{"number": int(n), "state": "OPEN", "title": "t", "url": "u"}
                 for n, t in self.tickets.items() if not marke or marke.group(1) in t["labels"]]
        liste += [{"number": 5000 + i, "state": "OPEN", "title": "t", "url": "u"} for i in range(self.listen_zusatz)]
        teile = [liste[i:i + 100] for i in range(0, len(liste), 100)] or [[]]
        self.seiten = len(teile)
        return json.dumps([{"data": {"repository": {"issues": {
            "totalCount": len(liste) + self.total_zusatz,
            "pageInfo": {"hasNextPage": i + 1 < len(teile), "endCursor": "C%d" % i},
            "nodes": teil}}}} for i, teil in enumerate(teile)])

    def gh(self, args, zeit, eingabe=None):
        if args[:2] == ["api", "graphql"]:
            return self._liste(args), None
        if args[0] == "api":
            nr = args[1].split("/issues/")[1].split("/")[0]
            daten = rest_antwort(args, [self.tickets[nr]["comments"]], kommentar_api=True)  # #5423
            if "/comments?" not in args[1]:
                daten.setdefault("parent_issue_url", None)  # #6418: GitHub liefert das Feld immer
            return json.dumps(daten), None
        self.schreibend.append((list(args), eingabe))
        if args[:2] == ["issue", "comment"]:
            self.kommentar(args[2], eingabe)
        elif args[:2] == ["issue", "edit"]:
            labels = self.tickets[args[2]]["labels"]
            if "--add-label" in args and args[args.index("--add-label") + 1] not in labels:
                labels.append(args[args.index("--add-label") + 1])
            if "--remove-label" in args:
                labels.remove(args[args.index("--remove-label") + 1])
        return "", None

    def lauf(self, capsys, *argv):
        rc = self.ht.main(list(argv))
        o = capsys.readouterr()
        return rc, o.out, o.err


@pytest.fixture
def welt(monkeypatch):
    ht = _modul()
    w = Welt(ht)
    monkeypatch.setenv(ht.TAFEL_ENV, TAFEL)
    monkeypatch.setattr(ht, "_gh", w.gh)  # #5423
    return w


def _proto(welt, capsys, ticket="1844", schluessel="h5", extra=None):
    args = ["protokoll", "--ticket", ticket, "--schluessel", schluessel, "--stellung", "semi"] + (extra or GUT)
    return welt.lauf(capsys, *args)


def test_gegencheck_form_pflicht(welt, capsys):
    rc, _, err = _proto(welt, capsys, extra=GUT[:-1] + ["irgendwas ohne Form"])
    assert rc == 2 and "Gegencheck" in err and welt.schreibend == []
    rc, _, _ = _proto(welt, capsys, extra=GUT[:-1] + ["Grund X + Lauf 20261113-1 + GO/GO"])
    assert rc == 0 and len(welt.schreibend) == 2


def test_marke_bleibt_bei_weiterer_offener_zeile_und_geht_bei_letzter(welt, capsys):
    _proto(welt, capsys)
    _proto(welt, capsys)
    erste, zweite = [str(k["id"]) for k in welt.tickets["1844"]["comments"]]
    assert welt.lauf(capsys, "abhaken", "--ticket", "1844", "--zeile", erste, "--wortlaut", "ok")[0] == 0
    assert "halte-offen" in welt.tickets["1844"]["labels"]
    assert welt.lauf(capsys, "abhaken", "--ticket", "1844", "--zeile", zweite, "--wortlaut", "ok")[0] == 0
    assert "halte-offen" not in welt.tickets["1844"]["labels"]


def test_zurueckholen_schliesst_zeile_und_doppeltes_abhaken_ist_formfehler(welt, capsys):
    _proto(welt, capsys)
    nr = str(welt.tickets["1844"]["comments"][0]["id"])
    rc, _, _ = welt.lauf(capsys, "abhaken", "--ticket", "1844", "--zeile", nr, "--wortlaut", "Zurück damit", "--zurueckgeholt")
    assert rc == 0 and "Zeile %s · zurückgeholt" % nr in welt.tickets["1844"]["comments"][-1]["body"]
    assert "Offen in der Abhak-Ansicht: 0" in welt.lauf(capsys, "offen")[1]
    n = len(welt.schreibend)
    rc, _, err = welt.lauf(capsys, "abhaken", "--ticket", "1844", "--zeile", nr, "--wortlaut", "nochmal")
    assert rc == 2 and "schon abgehakt" in err and len(welt.schreibend) == n


def test_vollstaendigkeit_im_zaehler(welt, capsys):
    _proto(welt, capsys)
    welt.kommentar("1845", "## Halt-Protokoll 2026-11-12 (ticket-1845) — h5 · semi\nFrage: F\nWahl: W\nGrund: G\n"
                           "Rückholweg:\nGegencheck: entfällt, weil kein Grund\nZustand: offen")
    rc, out, _ = welt.lauf(capsys, "messen", "--seit", "2026-11-01")
    assert rc == 0 and "Entscheidungen mit Protokoll-Zeile 2 · davon vollständig 1" in out
    assert "Obergrenze der Sitzungs-Disziplin" in out and "W-HT-9" in out


def test_606_tickets_werden_vollstaendig_gelesen(welt, capsys):
    for i in range(606 - len(welt.tickets)):
        welt.tickets[str(5000 + i)] = Welt._t()
    liste, grund = welt.ht._ticket_liste()
    assert grund is None and len(liste) == 606 and len({t["number"] for t in liste}) == 606
    assert welt.seiten == 7
    welt.kommentar("5602", "Stopp (5): Frage an Hans", "2026-11-04T10:00:00Z")   # Ticket auf der letzten Seite
    rc, out, err = welt.lauf(capsys, "messen", "--seit", "2026-11-01")
    assert rc == 0 and "Halt #5602" in out and "nicht lesbar" not in err


def test_totalcount_groesser_als_gelesen_ist_abbruch(welt, capsys):
    welt.total_zusatz = 1
    for befehl in (("offen",), ("messen", "--seit", "2026-11-01")):
        rc, out, err = welt.lauf(capsys, *befehl)
        assert rc == 1 and "unvollstaendig" in err and out == ""


def test_ticket_liste_ohne_antwort_ist_exit_1_keine_teilliste(monkeypatch, capsys):
    """Der echte `_gh`: nur der Prozess-Start ist Attrappe und laeuft in die Zeitgrenze."""
    ht = _modul()
    grenzen = []

    def haengt(befehl, **kw):
        grenzen.append(kw["timeout"])
        raise subprocess.TimeoutExpired(befehl, kw["timeout"])

    monkeypatch.setattr(ht.subprocess, "run", haengt)
    rc = ht.main(["messen", "--seit", "2026-11-01"])
    o = capsys.readouterr()
    assert rc == 1 and "ohne Antwort nach %d s" % ht.SCHREIB_ZEIT in o.err and o.out == ""
    assert grenzen == [ht.SCHREIB_ZEIT]


def test_wartet_auf_hans_zuordnung_und_unbekannte_halte(welt, capsys):
    welt.kommentar(TAFEL, "Halte-Tafel: mehrdeutig=aus", "2026-11-02T08:00:00Z")
    welt.kommentar("1844", "Wartet auf Hans: echte Mehrdeutigkeit in Deiner Absicht", "2026-11-05T08:00:00Z")
    welt.kommentar("1844", "Wartet auf Hans: Stopp (4) Kern-Änderung", "2026-11-05T09:00:00Z")
    welt.kommentar("1844", "Stopp (2): Löschung", "2026-11-05T10:00:00Z")
    welt.kommentar("1844", "Stopp (6): unbekannter Schalter", "2026-11-05T11:00:00Z")
    rc, out, _ = welt.lauf(capsys, "messen", "--seit", "2026-11-01")
    zeilen = [z for z in out.splitlines() if z.startswith("Halt #")]
    assert rc == 0 and len(zeilen) == 4
    # K1 (#1981): echte Mehrdeutigkeit ist fest an; ein Journal-Eintrag `mehrdeutig=aus` schaltet nichts (ignoriert).
    assert "Näherung: fest" in zeilen[0] and "fest an, kein Schalter" in zeilen[0] and zeilen[0].endswith("zulässig")
    assert "Stopp (4)" in zeilen[1] and zeilen[1].endswith("zulässig")
    assert "fest an, kein Schalter" in zeilen[2] and zeilen[2].endswith("zulässig")
    assert zeilen[3].endswith("Stellung unbekannt")


def test_ticket_abweichung_bei_nicht_lesbarem_tafel_journal_ist_unbekannt(welt, capsys, monkeypatch):
    welt.kommentar("1844", "Halte-Tafel: h5=aus", "2026-11-02T08:00:00Z")
    welt.kommentar("1844", "Stopp (5): Frage an Hans", "2026-11-04T10:00:00Z")
    echt = welt.gh

    def gh(args, zeit, eingabe=None):
        if args[0] == "api" and "/issues/%s/comments" % TAFEL in args[1]:
            return None, "Tafel kaputt"
        return echt(args, zeit, eingabe)
    monkeypatch.setattr(welt.ht, "_gh", gh)
    rc, out, _ = welt.lauf(capsys, "messen", "--seit", "2026-11-01")
    zeile = [z for z in out.splitlines() if z.startswith("Halt #1844")][0]
    assert zeile.endswith("Stellung unbekannt"), zeile


def test_messgroesse_ist_ein_anteil_mit_unvollstaendiger_zeile_im_nenner(welt, capsys):
    welt.kommentar(TAFEL, "Halte-Tafel: h5=aus", "2026-11-02T08:00:00Z")
    _proto(welt, capsys)
    welt.kommentar("1845", "Stopp (5): Frage", "2026-11-05T10:00:00Z")
    welt.kommentar("1845", "Stopp (7): Kontext", "2026-11-05T11:00:00Z")      # h7 an: zulaessig, nicht im Nenner
    rc, out, _ = welt.lauf(capsys, "messen", "--seit", "2026-11-01")
    assert "Messgröße: 1 von 2 (50 %)" in out and "Obergrenze" in out.split("Messgröße:")[1].splitlines()[0]
    welt.kommentar("1845", "## Halt-Protokoll 2026-11-12 (ticket-1845) — h5 · semi\nFrage: F\nWahl: W\nGrund: G\n"
                           "Rückholweg:\nGegencheck: entfällt, weil kein Grund\nZustand: offen")
    assert "Messgröße: 1 von 3 (33 %)" in welt.lauf(capsys, "messen", "--seit", "2026-11-01")[1]


def test_ungueltiger_journal_eintrag_wird_gemeldet_und_macht_stellung_unbekannt(welt, capsys):
    welt.kommentar(TAFEL, "Halte-Tafel: h5=kaputt", "2026-11-02T08:00:00Z")
    welt.kommentar("1844", "Stopp (5): Frage an Hans", "2026-11-04T10:00:00Z")
    welt.kommentar("1844", "Stopp (4): Kern", "2026-11-04T11:00:00Z")
    rc, out, err = welt.lauf(capsys, "messen", "--seit", "2026-11-01")
    z5 = [z for z in out.splitlines() if "Stopp (5)" in z][0]
    z4 = [z for z in out.splitlines() if "Stopp (4)" in z][0]
    assert z5.endswith("Stellung unbekannt") and z4.endswith("zulässig")
    assert "h5=kaputt" in err and "h5=kaputt" in out


def test_unnummerierter_stopp_mit_anlass_zaehlt_als_halt_mit_naeherung(welt, capsys):
    welt.kommentar(TAFEL, "Halte-Tafel: zielkarte=aus", "2026-11-02T08:00:00Z")
    welt.kommentar("1844", "Stopp (Abnahme Ziel-Karte, unnummeriert): Hans soll abnehmen", "2026-11-05T10:00:00Z")
    welt.kommentar("1844", "Stopp (Richtung vor Plan, unnummeriert): welche Richtung", "2026-11-05T11:00:00Z")
    rc, out, _ = welt.lauf(capsys, "messen", "--seit", "2026-11-01")
    zeilen = [z for z in out.splitlines() if z.startswith("Halt #")]
    # K1 (#1981): die Ziel-Karten-Abnahme ist fest an; `zielkarte=aus` im Journal schaltet nichts.
    assert len(zeilen) == 2 and "Stopp (unnummeriert) (Näherung: fest)" in zeilen[0] and zeilen[0].endswith("zulässig")
    assert "Näherung: sonstig" in zeilen[1] and zeilen[1].endswith("zulässig")


def test_fest_schluessel_im_journal_wird_gemeldet_und_schaltet_nichts(welt, capsys):
    welt.kommentar(TAFEL, "Halte-Tafel: zielkarte=aus", "2026-11-02T08:00:00Z")
    welt.kommentar("1844", "Stopp (5): Frage", "2026-11-05T10:00:00Z")
    rc, out, err = welt.lauf(capsys, "messen", "--seit", "2026-11-01")
    assert "zielkarte=aus" in err + out and "ungueltig" in err + out
    assert [z for z in out.splitlines() if z.startswith("Halt #")][0].endswith("zulässig")


def test_wartet_auf_hans_mit_nummer_zaehlt_als_nummerierter_halt(welt, capsys):
    welt.kommentar(TAFEL, "Halte-Tafel: h5=aus", "2026-11-02T08:00:00Z")
    welt.kommentar("1844", "Wartet auf Hans: (5) Mehrdeutigkeit, Frage an Hans", "2026-11-05T10:00:00Z")
    out = welt.lauf(capsys, "messen", "--seit", "2026-11-01")[1]
    zeile = [z for z in out.splitlines() if z.startswith("Halt #")][0]
    assert "Stopp (5)" in zeile and "Näherung" not in zeile and zeile.endswith("nicht erfüllt")


def test_juengere_gueltige_umschaltung_schlaegt_aelteren_ungueltigen_eintrag(welt, capsys):
    welt.kommentar(TAFEL, "Halte-Tafel: h5=kaputt", "2026-11-01T08:00:00Z")
    welt.kommentar(TAFEL, "Halte-Tafel: h5=aus", "2026-11-03T08:00:00Z")
    welt.kommentar("1844", "Stopp (5): Frage", "2026-11-05T10:00:00Z")
    rc, out, err = welt.lauf(capsys, "messen", "--seit", "2026-11-01")
    assert [z for z in out.splitlines() if z.startswith("Halt #")][0].endswith("nicht erfüllt")
    assert "h5=kaputt" in err                     # gemeldet wird trotzdem
    # Umgekehrt: ungueltig ist der juengste Eintrag -> unbekannt, auch im Ticket-Journal
    welt.kommentar("1845", "Halte-Tafel: h5=aus", "2026-11-02T08:00:00Z")
    welt.kommentar("1845", "Halte-Tafel: h5=kaputt", "2026-11-03T08:00:00Z")
    welt.kommentar("1845", "Stopp (5): Frage", "2026-11-05T10:00:00Z")
    out = welt.lauf(capsys, "messen", "--seit", "2026-11-01")[1]
    assert [z for z in out.splitlines() if z.startswith("Halt #1845")][0].endswith("Stellung unbekannt")


def test_abhaken_entscheidet_ueber_marke_nach_frischem_lesen(welt, capsys, monkeypatch):
    _proto(welt, capsys)
    nr = str(welt.tickets["1844"]["comments"][0]["id"])
    echt = welt.gh

    def gh(args, zeit, eingabe=None):
        rc = echt(args, zeit, eingabe)
        if args[:2] == ["issue", "comment"] and eingabe.startswith("## Halt-Abhaken"):
            welt.kommentar("1844", "## Halt-Protokoll 2026-11-13 (ticket-1844) — h5 · semi\nFrage: F\nWahl: W\nGrund: G\n"
                                   "Rückholweg: R\nGegencheck: entfällt, weil kein Grund\nZustand: offen")   # fremde Sitzung, gleichzeitig
        return rc
    monkeypatch.setattr(welt.ht, "_gh", gh)
    assert welt.lauf(capsys, "abhaken", "--ticket", "1844", "--zeile", nr, "--wortlaut", "ok")[0] == 0
    assert "halte-offen" in welt.tickets["1844"]["labels"]


def test_abhaken_laesst_marke_stehen_und_meldet_laut_wenn_frisches_lesen_scheitert(welt, capsys, monkeypatch):
    _proto(welt, capsys)
    nr = str(welt.tickets["1844"]["comments"][0]["id"])
    echt = welt.gh
    gelesen = {"n": 0}

    def gh(args, zeit, eingabe=None):
        if args[0] == "api" and "/comments?" in args[1]:  # #5423: eine Seiten-Lesung, Kopf nicht mitzaehlen.
            gelesen["n"] += 1
            if gelesen["n"] > 1:
                return None, "Netz weg"
        return echt(args, zeit, eingabe)
    monkeypatch.setattr(welt.ht, "_gh", gh)
    rc, _, err = welt.lauf(capsys, "abhaken", "--ticket", "1844", "--zeile", nr, "--wortlaut", "ok")
    assert rc == 1 and "nicht frisch lesbar" in err and "halte-offen" in welt.tickets["1844"]["labels"]


def test_kombinierter_stopp_zaehlt_je_nummer_mit_eigenem_schalter(welt, capsys):
    welt.kommentar(TAFEL, "Halte-Tafel: h5=aus", "2026-11-02T08:00:00Z")
    welt.kommentar("1844", "Stopp (4)+(5): Kern und Prüfer-Einwand", "2026-11-05T10:00:00Z")
    welt.kommentar("1844", "Stopp (7)+(8): Kontext und Schließen", "2026-11-05T11:00:00Z")
    rc, out, _ = welt.lauf(capsys, "messen", "--seit", "2026-11-01")
    zeilen = [z for z in out.splitlines() if z.startswith("Halt #")]
    assert rc == 0 and len(zeilen) == 4
    assert "Stopp (4)" in zeilen[0] and "h4=an" in zeilen[0] and zeilen[0].endswith("zulässig")
    assert "Stopp (5)" in zeilen[1] and "h5=aus" in zeilen[1] and zeilen[1].endswith("nicht erfüllt")
    assert "Stopp (7)" in zeilen[2] and "h7=" in zeilen[2] and "Stopp (8)" in zeilen[3] and "abschluss=" in zeilen[3]


def test_wartet_auf_hans_mitten_im_kommentar_zaehlt_aber_nie_doppelt_mit_stopp(welt, capsys):
    welt.kommentar(TAFEL, "Halte-Tafel: h5=aus", "2026-11-02T08:00:00Z")
    welt.kommentar("1844", "Stand: Plan geprüft.\nAnsonsten nichts.\nWartet auf Hans: (5) Abnahme der Beispiele", "2026-11-05T10:00:00Z")
    welt.kommentar("1845", "Stopp (5): Frage\nWartet auf Hans: (5) dieselbe Frage", "2026-11-05T11:00:00Z")
    rc, out, _ = welt.lauf(capsys, "messen", "--seit", "2026-11-01")
    zeilen = [z for z in out.splitlines() if z.startswith("Halt #")]
    assert rc == 0 and len(zeilen) == 2, zeilen
    assert zeilen[0].startswith("Halt #1844") and "Stopp (5)" in zeilen[0] and "Näherung" not in zeilen[0]
    assert zeilen[1].startswith("Halt #1845")


def test_abhaken_setzt_marke_wieder_wenn_nach_dem_entfernen_eine_offene_zeile_steht(welt, capsys, monkeypatch):
    _proto(welt, capsys)
    nr = str(welt.tickets["1844"]["comments"][0]["id"])
    echt = welt.gh

    def gh(args, zeit, eingabe=None):
        rc = echt(args, zeit, eingabe)
        if args[:2] == ["issue", "edit"] and "--remove-label" in args:     # fremder Lauf schreibt zwischen Entfernen und Nach-Lesen
            welt.kommentar("1844", "## Halt-Protokoll 2026-11-13 (ticket-1844) — h5 · semi\nFrage: F\nWahl: W\nGrund: G\n"
                                   "Rückholweg: R\nGegencheck: entfällt, weil kein Grund\nZustand: offen")
        return rc
    monkeypatch.setattr(welt.ht, "_gh", gh)
    rc, _, err = welt.lauf(capsys, "abhaken", "--ticket", "1844", "--zeile", nr, "--wortlaut", "ok")
    assert rc == 0 and "wieder gesetzt" in err and "halte-offen" in welt.tickets["1844"]["labels"]


def test_abhaken_meldet_laut_wenn_nach_lesen_nach_dem_entfernen_scheitert(welt, capsys, monkeypatch):
    _proto(welt, capsys)
    nr = str(welt.tickets["1844"]["comments"][0]["id"])
    echt = welt.gh
    zustand = {"entfernt": False}

    def gh(args, zeit, eingabe=None):
        if args[:2] == ["issue", "edit"] and "--remove-label" in args:
            zustand["entfernt"] = True
        elif args[0] == "api" and zustand["entfernt"]:
            return None, "Netz weg"
        return echt(args, zeit, eingabe)
    monkeypatch.setattr(welt.ht, "_gh", gh)
    rc, _, err = welt.lauf(capsys, "abhaken", "--ticket", "1844", "--zeile", nr, "--wortlaut", "ok")
    assert rc == 1 and "danach nicht lesbar" in err and "halte-offen" in welt.tickets["1844"]["labels"]


def test_wartet_auf_hans_nichts_ist_kein_halt_aber_echte_offene_zeile_zaehlt(welt, capsys):
    welt.kommentar(TAFEL, "Halte-Tafel: h5=aus", "2026-11-02T08:00:00Z")
    welt.kommentar("1844", "Stand: fertig.\nWartet auf Hans: Nichts.", "2026-11-05T10:00:00Z")
    welt.kommentar("1844", "## Entscheid\nwartet auf hans:  NICHTS  ", "2026-11-05T10:30:00Z")
    welt.kommentar("1845", "Stand: offen.\nWartet auf Hans: (5) Abnahme der Beispiele", "2026-11-05T11:00:00Z")
    rc, out, _ = welt.lauf(capsys, "messen", "--seit", "2026-11-01")
    zeilen = [z for z in out.splitlines() if z.startswith("Halt #")]
    assert rc == 0 and len(zeilen) == 1, zeilen
    assert zeilen[0].startswith("Halt #1845") and "Stopp (5)" in zeilen[0] and zeilen[0].endswith("nicht erfüllt")


def test_unnummerierte_stopp_zeilen_bekommen_ihren_schalter_je_zeile(welt, capsys):
    welt.kommentar(TAFEL, "Halte-Tafel: mehrdeutig=an", "2026-11-02T08:00:00Z")
    welt.kommentar(TAFEL, "Halte-Tafel: zielkarte=aus", "2026-11-02T08:01:00Z")
    welt.kommentar("1844", "Stopp (Mehrdeutigkeit, unnummeriert): Lesart klären\nStopp (Ziel-Karte, unnummeriert): Feld abnehmen",
                   "2026-11-05T10:00:00Z")
    rc, out, _ = welt.lauf(capsys, "messen", "--seit", "2026-11-01")
    zeilen = [z for z in out.splitlines() if z.startswith("Halt #")]
    assert rc == 0 and len(zeilen) == 2, zeilen
    # K1 (#1981): beide sind fest an (kein Schalter); die Journal-Zeilen werden ignoriert.
    assert "Näherung: fest" in zeilen[0] and "fest an, kein Schalter" in zeilen[0] and zeilen[0].endswith("zulässig")
    assert "Näherung: fest" in zeilen[1] and "fest an, kein Schalter" in zeilen[1] and zeilen[1].endswith("zulässig")


def test_mehrere_stopp_zeilen_im_selben_kommentar_zaehlen_alle_nummern_zusammengefasst(welt, capsys):
    welt.kommentar(TAFEL, "Halte-Tafel: h5=aus", "2026-11-02T08:00:00Z")
    welt.kommentar("1844", "Stopp (5): Prüfer-Einwand\nText dazwischen\nStopp (7): Kontext voll\nStopp (5): nochmal dieselbe",
                   "2026-11-05T10:00:00Z")
    welt.kommentar("1845", "Stopp (Richtung vor Plan, unnummeriert): A\nStopp (Anlass zwei): B", "2026-11-05T11:00:00Z")
    rc, out, _ = welt.lauf(capsys, "messen", "--seit", "2026-11-01")
    zeilen = [z for z in out.splitlines() if z.startswith("Halt #")]
    assert rc == 0 and len(zeilen) == 4, zeilen
    assert "Stopp (5)" in zeilen[0] and zeilen[0].endswith("nicht erfüllt")
    assert "Stopp (7)" in zeilen[1]
    assert zeilen[2].startswith("Halt #1845") and zeilen[3].startswith("Halt #1845")
    assert "Stopp (unnummeriert)" in zeilen[2] and "Stopp (unnummeriert)" in zeilen[3]
