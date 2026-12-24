"""W-HT-7 Audit-Nachbesserung Runde 1: Idempotenz der Abschluss-Zeile und Marke-gescheitert-Hinweis.

Fake an der einzigen gh-Naht `halte_tafel._gh`; geschriebene Kommentare erscheinen beim naechsten Lesen
(`api .../comments`), damit ein zweiter Lauf die erste Zeile sieht.
"""
import json
from pathlib import Path
import sys

import pytest
from _gh_kommentar_seiten import seiten_gh  # #5423: REST-Seiten aus bisherigen Kommentar-Daten.

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL / "scripts"))
import ticket_sitzung as ts  # noqa: E402

NR = "42"
PR = "2100"


class Welt:
    def __init__(self):
        self.api = []            # bereits am Ticket stehende Kommentare
        self.comments = []
        self.labels = []
        self.marke_scheitert = False
        self.lesen_scheitert = False

    def gh(self, args, zeit, eingabe=None):
        a = list(args)
        if a[:2] == ["issue", "view"]:
            return json.dumps({"body": "", "comments": []}), None
        if a[:1] == ["api"]:
            if self.lesen_scheitert:
                return None, "gh endete mit Exit 1: Fake Lesen scheitert"
            return json.dumps([self.api]), None
        if a[:2] == ["issue", "comment"]:
            self.comments.append(eingabe or "")
            n = len(self.api) + 1
            self.api.append({"id": n, "html_url": "https://x/y/issues/%s#c%d" % (NR, n),
                             "created_at": "2026-11-14T10:00:0%dZ" % n, "body": eingabe or ""})
            return "https://x/y/issues/%s#c%d\n" % (NR, n), None
        if a[:2] == ["issue", "edit"]:
            if self.marke_scheitert:
                return None, "gh endete mit Exit 1: Fake Marke scheitert"
            self.labels.append(a[a.index("--add-label") + 1])
            return "", None
        return None, "Fake kennt den Aufruf nicht: %s" % " ".join(a)


@pytest.fixture
def welt(monkeypatch):
    w = Welt()
    monkeypatch.setattr(ts.halte_tafel, "_gh", seiten_gh(w.gh, kommentar_api=True))  # #5423
    return w


def test_einwand1_doppelter_lauf_schreibt_nur_eine_zeile(welt, capsys):
    assert ts._abschluss_protokoll(NR, "aus", herkunft="Tafel", pr=PR) is True
    assert ts._abschluss_protokoll(NR, "aus", herkunft="Tafel", pr=PR) is True
    assert len(welt.comments) == 1 and welt.labels == ["halte-offen"]
    assert "PR #%s" % PR in welt.comments[0]
    assert "Abschluss-Zeile für PR #%s steht schon" % PR in capsys.readouterr().out


def test_einwand1_andere_pr_nummer_schreibt_neu(welt):
    assert ts._abschluss_protokoll(NR, "semi", pr=PR) is True
    assert ts._abschluss_protokoll(NR, "semi", pr="2101") is True
    assert len(welt.comments) == 2


def test_runde2_anderer_head_gleiche_pr_nummer_schreibt_keine_zweite_zeile(welt, monkeypatch):
    """Wiederholungslauf: HEAD wechselt (Merge-Commit nach Rebase), die PR-Nummer der Landung bleibt."""
    kopf = ["aaaaaaaaaaaa1111"]
    monkeypatch.setattr(ts, "git", lambda *a, **k: type("R", (), {"stdout": kopf[0]})())
    assert ts._abschluss_protokoll(NR, "aus", pr=PR) is True
    kopf[0] = "bbbbbbbbbbbb2222"
    assert ts._abschluss_protokoll(NR, "aus", pr=PR) is True
    assert len(welt.comments) == 1


def test_runde2_leere_pr_nummer_warnt_und_schreibt_nichts(welt, capsys):
    assert ts._abschluss_protokoll(NR, "aus", pr="") is False
    assert welt.comments == [] and welt.labels == []
    err = capsys.readouterr().err
    assert "WARNUNG" in err and "PR-Nummer" in err and "halte_tafel.py protokoll" in err


def test_einwand1_lesen_unmoeglich_warnt_und_schreibt_nicht(welt, capsys):
    welt.lesen_scheitert = True
    assert ts._abschluss_protokoll(NR, "aus", pr=PR) is False
    assert welt.comments == []
    err = capsys.readouterr().err
    assert "WARNUNG" in err and "nicht lesbar" in err and "halte_tafel.py protokoll" in err


def test_einwand2_marke_scheitert_hinweis_nur_auf_marke(welt, capsys):
    welt.marke_scheitert = True
    assert ts._abschluss_protokoll(NR, "semi", pr=PR) is False
    assert len(welt.comments) == 1
    err = capsys.readouterr().err
    assert "WARNUNG" in err and "gh issue edit %s --add-label halte-offen" % NR in err
    assert "halte_tafel.py protokoll" not in err


def test_hinweis_herkunft_aus_derselben_lesung(welt):
    st, herkunft = ts._abschluss_lesen(NR)
    assert st == "an"
    assert ts._abschluss_protokoll(NR, "aus", herkunft="Ticket", pr=PR) is True
    assert "(Ticket)" in welt.comments[0]
    assert "(Landung)" not in welt.comments[0]


def test_runde3_pr_nummer_exakt_nicht_als_teilzeichenfolge(welt):
    """Vorhandene Zeile `PR #210` darf die Landung mit PR `21` nicht als protokolliert gelten lassen."""
    assert ts._abschluss_protokoll(NR, "aus", pr="210") is True
    assert ts._abschluss_protokoll(NR, "aus", pr="21") is True
    assert len(welt.comments) == 2


def test_runde3_gleiche_pr_nummer_schreibt_nicht_doppelt(welt):
    assert ts._abschluss_protokoll(NR, "aus", pr="21") is True
    assert ts._abschluss_protokoll(NR, "aus", pr="21") is True
    assert len(welt.comments) == 1


def test_runde4_nicht_abschliessende_landung_liest_tafel_nicht(welt, monkeypatch, capsys):
    welt.api.append({"id": 1, "html_url": "x", "created_at": "2026-11-14T10:00:00Z", "body": ""})
    gelesen = []
    monkeypatch.setattr(ts, "_abschluss_lesen", lambda nr: gelesen.append(nr) or ("aus", "Tafel"))
    assert ts._abschluss_fuer_landung({"abschluss": False}, NR) == ("an", None)
    assert gelesen == []
    assert "nicht abschliessend (Refs)" in capsys.readouterr().err
    assert ts._abschluss_protokoll(NR, "an", pr=PR) is True
    assert welt.comments == []


def test_runde4_abschliessende_landung_liest_tafel_einmal(monkeypatch):
    gelesen = []
    monkeypatch.setattr(ts, "_abschluss_lesen", lambda nr: gelesen.append(nr) or ("aus", "Tafel"))
    assert ts._abschluss_fuer_landung({"abschluss": True}, NR) == ("aus", "Tafel")
    assert gelesen == [NR]
