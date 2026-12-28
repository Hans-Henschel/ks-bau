"""#5574 E1: die Beispiele 1-5, 12 und 13 der Handgriff-Sperre (Bauplan „Beispiele zur Abnahme“).

Kein Netz, kein Unterprozess: die gh-Naht `halte_tafel._gh` ist eine Attrappe; jeder unbekannte gh-Aufruf und jeder
Prozess-Start laesst den Test scheitern (Befund 200-t4651: Testlaeufe schrieben an echte Tickets).
"""
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest
from _gh_kommentar_seiten import seiten_gh

SKRIPT = Path(__file__).resolve().parents[1] / "scripts" / "halte_tafel.py"
TAFEL = "9000"
NR = "1844"


class Welt:
    def __init__(self, ht):
        self.ht = ht
        self.kommentare = {TAFEL: [], NR: []}
        self.marken = {TAFEL: set(), NR: set()}
        self.geschrieben = []      # alle schreibenden gh-Aufrufe
        self.unerwartet = []
        self._laufende_nr = 100

    def kommentar(self, nr, text):
        self._laufende_nr += 1
        kid = str(self._laufende_nr)
        url = "https://example.test/%s#issuecomment-%s" % (nr, kid)
        self.kommentare[nr].append({"id": kid, "body": text, "createdAt": "2026-12-20T10:00:00Z",
                                    "url": url, "author": {"login": "x"}})
        return kid, url

    def gh(self, args, zeit, eingabe=None):
        if args[:2] == ["issue", "view"] and args[2] in self.kommentare:
            return json.dumps({"body": "", "comments": self.kommentare[args[2]]}), None
        if args[:2] == ["issue", "comment"] and args[2] in self.kommentare:
            self.geschrieben.append((list(args), eingabe))
            return self.kommentar(args[2], eingabe)[1], None
        if args[:2] == ["issue", "edit"] and args[2] in self.kommentare and args[3] in ("--add-label", "--remove-label"):
            self.geschrieben.append((list(args), eingabe))
            aktion = self.marken[args[2]].add if args[3] == "--add-label" else self.marken[args[2]].discard
            aktion(args[4])
            return "", None
        if args[:2] == ["api", "graphql"]:  # Ticket-Liste fuer `offen`
            knoten = [{"number": int(n), "state": "OPEN", "title": "t", "url": "u"}
                      for n, m in self.marken.items() if self.ht.MARKE in m]
            return json.dumps([{"data": {"repository": {"issues": {
                "totalCount": len(knoten), "pageInfo": {"hasNextPage": False, "endCursor": None},
                "nodes": knoten}}}}]), None
        self.unerwartet.append(list(args))
        raise AssertionError("unerwarteter gh-Aufruf: %r" % (args,))


@pytest.fixture
def welt(monkeypatch):
    spec = importlib.util.spec_from_file_location("halte_tafel_5574", SKRIPT)
    ht = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ht)
    w = Welt(ht)

    def kein_prozess(*args, **kwargs):
        w.unerwartet.append(args)
        raise AssertionError("unerwarteter Prozess-Start: %r" % (args,))

    monkeypatch.setattr(subprocess, "run", kein_prozess)
    monkeypatch.setattr(subprocess, "Popen", kein_prozess)
    monkeypatch.setenv(ht.TAFEL_ENV, TAFEL)
    monkeypatch.setattr(ht, "_gh", seiten_gh(w.gh))
    yield w
    assert w.unerwartet == []  # auch falls das Skript den Fehler abgefangen hat


def _lauf(welt, capsys, *argv):
    try:
        rc = welt.ht.main(list(argv))
    except SystemExit as exc:  # argparse: unbekannter Schalter
        rc = exc.code
    o = capsys.readouterr()
    return rc, o.out, o.err


def _handgriff(welt, capsys, handgriff, *nachweis, warum="Der Rechner laesst es die Sitzung nicht tun"):
    return _lauf(welt, capsys, "handgriff", "--ticket", NR, "--handgriff", handgriff,
                 "--vorbereitet", "Befehl liegt bereit", "--warum", warum, *nachweis)


def _einzige_zeile(welt):
    assert len(welt.kommentare[NR]) == 1, welt.kommentare[NR]
    assert welt.ht.MARKE in welt.marken[NR]
    return welt.kommentare[NR][0]["body"].splitlines()


def test_beispiel_1_ohne_versuch(welt, capsys):
    rc, _, err = _handgriff(welt, capsys, "Programm installieren")
    assert rc == 2, (rc, err)
    assert welt.geschrieben == []
    assert "Nachweis fehlt" in err and "--versuch" in err


def test_beispiel_2_versuch_mit_meldung(welt, capsys):
    rc, _, err = _handgriff(welt, capsys, "Programm installieren",
                            "--versuch", "winget install Beispiel.Programm", "--fehler", "Zugriff verweigert")
    assert rc == 0, (rc, err)
    zeilen = _einzige_zeile(welt)
    assert "Versuch: winget install Beispiel.Programm" in zeilen
    assert "Fehlermeldung: Zugriff verweigert" in zeilen


def test_beispiel_3_anmeldung(welt, capsys):
    rc, _, err = _handgriff(welt, capsys, "Bei Hugging Face anmelden", "--fester-halt", "zugang")
    assert rc == 0, (rc, err)
    assert "Fester Halt: Zugangsdaten/Anmeldung" in _einzige_zeile(welt)


def test_beispiel_4_installation_und_anmeldung(welt, capsys):
    rc, _, err = _handgriff(welt, capsys, "Programm herunterladen, installieren und dort anmelden",
                            "--fester-halt", "zugang")
    assert rc == 2, (rc, err)
    assert welt.geschrieben == []
    assert "Trenne" in err, err


def test_beispiel_5_alte_zeilen(welt, capsys):
    kid, url = welt.kommentar(NR, "## Handgriff-Vorbereitung 2026-12-01 (ticket-1844)\n"
                                  "Handgriff: Alten Handgriff tun\nVorbereitet: Stand-Notiz\n"
                                  "Warum nur Hans: ohne Nachweis abgelegt")
    welt.marken[NR].add(welt.ht.MARKE)

    rc, aus, err = _lauf(welt, capsys, "offen")
    assert rc == 0, (rc, err)
    assert "Offen in der Abhak-Ansicht: 1" in aus
    assert "Alten Handgriff tun" in aus and url in aus

    rc, _, err = _lauf(welt, capsys, "abhaken", "--ticket", NR, "--zeile", kid, "--wortlaut", "Erledigt")
    assert rc == 0, (rc, err)
    assert welt.ht.MARKE not in welt.marken[NR]
    assert "Offen in der Abhak-Ansicht: 0" in _lauf(welt, capsys, "offen")[1]


SPERRE = ("--versuch", "sed -i s/a/b/ datei.txt", "--fehler", "This command requires approval")


def test_beispiel_12_sperre_der_sitzung(welt, capsys):
    rc, _, err = _handgriff(welt, capsys, "Datei anpassen", *SPERRE)
    assert rc == 2, (rc, err)
    assert welt.geschrieben == []
    for kern in ("Frag Hans", "Befehl und Wirkung", "nach seinem Ja selbst", "--nach-ja"):
        assert kern in err, (kern, err)


def test_beispiel_13_nach_ja(welt, capsys):
    rc, _, err = _handgriff(welt, capsys, "Datei anpassen", *SPERRE, "--nach-ja", "Ja, mach das")
    assert rc == 0, (rc, err)
    zeilen = _einzige_zeile(welt)
    assert "Nach Ja: Ja, mach das" in zeilen
    assert "Fehlermeldung: This command requires approval" in zeilen
