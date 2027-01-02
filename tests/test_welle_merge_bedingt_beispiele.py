"""5000-E1: Beispiel-Tests (unabhängiger Test-Schreiber) zu den bedingten Abfragen der Landung.

Zuordnung Beispiel -> Test (Beispiel 8 ist eine Messung nach dem Bau, kein Test):
  1 -> test_beispiel_1   2 -> test_beispiel_2   3 -> test_beispiel_3 (a/b/c)
  4 -> test_beispiel_4   5 -> test_beispiel_5   6 -> test_beispiel_6
  7 -> test_beispiel_7   9 -> test_beispiel_9   10 -> test_beispiel_10
  11 -> test_beispiel_11

Die gh-Attrappe (`Server`) sitzt auf Ebene `wm._gh` und verhält sich wie ein
ETag-fähiger Server: 304 nur, wenn der Aufrufer den ETag des letzten vollen
Stands schickt, sonst 200 mit vollem Stand. Zeit nur über `schlafen`/`uhr`.
Kein Netz, kein echtes gh, kein Unterprozess, keine echte Uhr.
Gemeinsame Grenze aller Tests: Sie fangen kein echtes GitHub-Verhalten (echte
Header, Limit-Fenster, Laufzeiten), nur die Aufrufnaht gegen die Attrappe.
"""
import json
from collections import Counter
from subprocess import CompletedProcess

import pytest

from scripts import welle_merge as wm

KOPF = "kopf0123456789abcdef"
BEZUG = "2026-12-20T09:00:00Z"      # eigener Einreih-Kommentar
START = "2026-12-20T10:00:00Z"      # Check-Run/Lauf danach
ALT = "2026-12-19T10:00:00Z"        # Ereignis vor dem Einreih-Kommentar
GRUND_304 = "304 ohne bedingte Abfrage"
INM = "If-None-Match: "


# ---------------------------------------------------------------- Attrappe
def voll(daten, etag='"e1"'):
    return ("voll", daten, etag)


GLEICH = ("gleich",)
ERZWUNGEN_304 = ("304",)
LIMIT = ("limit",)
NETZ = ("netz",)


def vortest(status="completed", conclusion="success"):
    return {"check_runs": [{"id": 1, "name": "ks-vortest", "status": status,
                             "conclusion": conclusion, "started_at": START}]}


def mergify(status="in_progress", conclusion=None, titel="Waiting"):
    fertig = status == "completed"
    return {"check_runs": [{"id": 2, "name": "Mergify Merge Queue", "status": status,
                             "conclusion": conclusion, "started_at": START,
                             "completed_at": START if fertig else None,
                             "output": {"title": titel}}]}


def raus_lauf():
    return mergify("completed", "neutral", "Dequeued test")


def lauf_liste(status, conclusion=None, ident=42):
    return {"workflow_runs": [{"id": ident, "status": status, "conclusion": conclusion}]}


def offen(n, labels_ab=None):
    """n Takte OPEN (Label `dequeued` ab Takt labels_ab), dann MERGED."""
    return [("OPEN", ["dequeued"] if labels_ab and i >= labels_ab else [])
            for i in range(1, n + 1)] + [("MERGED", [])]


def _cp(args, rc=0, out="", err=""):
    return CompletedProcess(args, rc, out, err)


class Server:
    """Antworten je Endpunkt aus einer Folge; zeichnet alles auf."""

    def __init__(self, etags=True, **folgen):
        self.etags = etags
        self.folgen = {k: list(v) for k, v in folgen.items()}
        self.stand = {}
        self.aufrufe = []
        self.gesendet = {k: [] for k in ("vortest", "mergify", "lauf")}
        self.voll = Counter()
        self.gleich = Counter()
        self.events = 0
        self.pr_aufrufe = 0

    def _weiter(self, art):
        folge = self.folgen.get(art, [])
        if not folge:
            pytest.fail(f"Attrappen-Folge '{art}' erschöpft (Aufrufer fragt öfter als erwartet)")
        return folge.pop(0)

    def __call__(self, args, cwd):
        self.aufrufe.append(list(args))
        if args[:2] == ["variable", "get"]:
            return _cp(args, 0, "an")
        if args[:2] in (["pr", "edit"], ["label", "create"], ["run", "rerun"]):
            return _cp(args)
        if args[:2] == ["pr", "view"]:
            self.pr_aufrufe += 1
            state, labels = self._weiter("pr")
            daten = {"state": state, "headRefOid": KOPF, "mergeable": "MERGEABLE",
                     "labels": [{"name": n} for n in labels],
                     "comments": [{"body": wm.MERGIFY_EINREIHEN, "createdAt": BEZUG,
                                   "author": {"login": "hans"}}]}
            return _cp(args, 0, json.dumps(daten))
        if args[0] != "api":
            pytest.fail(f"unerwarteter gh-Aufruf: {args}")
        url = args[-1]
        if "/events" in url:
            self.events += 1
            return _cp(args, 0, json.dumps([[{"event": "labeled", "created_at": ALT,
                                              "label": {"name": "dequeued"}}]]))
        art = ("lauf" if "/runs?" in url else
               "vortest" if "check_name=ks-vortest" in url else
               "mergify" if "check_name=Mergify" in url else None)
        if art is None:
            pytest.fail(f"unerwarteter Endpunkt: {args}")
        gesendet = args[args.index("-H") + 1] if "-H" in args else None
        self.gesendet[art].append(gesendet)
        eintrag = self._weiter(art)
        if eintrag[0] == "voll":
            self.stand[art] = (eintrag[1], eintrag[2] if self.etags else None)
        elif eintrag[0] == "gleich":
            daten, etag = self.stand[art]
            if etag and gesendet == INM + etag:
                self.gleich[art] += 1
                return self._antwort_304(args)
            return self._antwort_200(args, art)
        elif eintrag[0] == "304":
            return self._antwort_304(args)
        elif eintrag[0] == "limit":
            return _cp(args, 1, "", "API rate limit exceeded")
        elif eintrag[0] == "netz":
            return _cp(args, 1, "", "network error")
        return self._antwort_200(args, art)

    @staticmethod
    def _antwort_304(args):
        return _cp(args, 1, "HTTP/2.0 304 Not Modified\r\n\r\n", "gh: HTTP 304")

    def _antwort_200(self, args, art):
        daten, etag = self.stand[art]
        self.voll[art] += 1
        if "-i" not in args:
            return _cp(args, 0, json.dumps(daten))
        kopf = "HTTP/2.0 200 OK\r\n" + (f"Etag: {etag}\r\n" if etag else "")
        return _cp(args, 0, kopf + "\r\n" + json.dumps(daten))


@pytest.fixture
def bau(monkeypatch, tmp_path):
    def machen(pflicht="ks-vortest", etags=True, **folgen):
        (tmp_path / ".mergify.yml").write_text(
            "queue_rules:\n  - name: default\n    queue_conditions:\n"
            f"      - check-success = {pflicht}\n", encoding="utf-8")
        server = Server(etags, **folgen)
        monkeypatch.setattr(wm, "_gh", server)
        return server
    machen.repo = str(tmp_path)
    return machen


def warten(bau):
    waits = []

    def schlafen(s):
        waits.append(s)
        assert len(waits) <= 30, "Testlauf endet nicht (Fehlergrenze der Attrappe, kein Produktlimit)"
    ergebnis = wm._warteschlange_abwarten(bau.repo, "1", KOPF, schlafen=schlafen,
                                          uhr=lambda: sum(waits))
    return ergebnis, waits


def vorpruefen(bau):
    waits = []

    def schlafen(s):
        waits.append(s)
        assert len(waits) <= 30, "Testlauf endet nicht (Fehlergrenze der Attrappe, kein Produktlimit)"
    grund = wm._vortest_vorpruefung(bau.repo, "1", KOPF, schlafen=schlafen,
                                    uhr=lambda: sum(waits))
    return grund, waits


# ------------------------------------------------------------------- Tests
def test_beispiel_1(bau, capsys):
    """Beispiel 1: Vortest-Check-Run unverändert -> 304, Zustand wie Takt 1, keine Fehlabfrage.

    Fängt: Takt 2+ ohne If-None-Match oder mit falschem ETag; 304 als Fehler gewertet
    (hier 3x 304 in Folge am Mergify-Check-Run: als Fehlabfrage wäre es `unbekannt`);
    Zustand nach 304 weicht von Takt 1 ab.
    Fängt nicht: echtes GitHub-Header-Format, Verhalten bei vielen Takten über Stunden.
    """
    s = bau(vortest=[voll(vortest("in_progress", None), '"v1"'), GLEICH, GLEICH, GLEICH],
            mergify=[voll(mergify(), '"m1"'), GLEICH, GLEICH, GLEICH],
            pr=offen(4))
    (ende, grund), waits = warten(bau)
    assert ende == "merged", grund
    assert waits == [15.0] * 4
    # Takt 1 holt 200 (ohne If-None-Match), Takt 2-4 schicken genau den gemerkten ETag
    assert s.gesendet["vortest"] == [None] + [INM + '"v1"'] * 3
    assert s.gesendet["mergify"] == [None] + [INM + '"m1"'] * 3
    assert s.gleich["vortest"] == 3 and s.gleich["mergify"] == 3
    text = capsys.readouterr().out
    assert "Abfrage gescheitert" not in text and "Vortest nicht lesbar" not in text
    # Zustand nach 304 = Zustand wie in Takt 1; Gegenprobe: ohne gemerkten ETag kein Header
    s2 = bau(vortest=[voll(vortest("in_progress", None), '"v1"'), GLEICH])
    merker = {}
    erster = wm._vortest_zustand(bau.repo, KOPF, s2, merker)
    zweiter = wm._vortest_zustand(bau.repo, KOPF, s2, merker)
    assert erster == zweiter == ("laufend", "")
    assert s2.gesendet["vortest"] == [None, INM + '"v1"']
    s3 = bau(vortest=[voll(vortest("in_progress", None), '"v1"')])
    wm._vortest_zustand(bau.repo, KOPF, s3, {})
    assert s3.gesendet["vortest"] == [None]


def test_beispiel_2(bau):
    """Beispiel 2: geänderter Check-Run (200, neuer ETag, completed/neutral Dequeued) -> raus im selben Takt.

    Fängt: Änderung erst einen Takt später gesehen; 304-Zweig überdeckt die neue 200-Antwort;
    gemerkter alter Stand statt des neuen.
    Fängt nicht: den genauen Austritts-Text (nur `raus` und nicht leerer Grund).
    """
    s = bau(vortest=[voll(vortest(), '"v1"'), GLEICH],
            mergify=[voll(mergify(), '"m1"'), voll(raus_lauf(), '"m2"')],
            pr=offen(3))
    (ende, grund), waits = warten(bau)
    assert ende == "raus" and grund
    assert waits == [15.0]                      # Takt 1 schläft, Takt 2 endet
    assert s.gesendet["mergify"] == [None, INM + '"m1"']
    # Gegenprobe: bleibt der Check-Run unverändert (304), gibt es kein raus
    s = bau(vortest=[voll(vortest(), '"v1"'), GLEICH, GLEICH],
            mergify=[voll(mergify(), '"m1"'), GLEICH, GLEICH],
            pr=offen(2))
    (ende, _), waits = warten(bau)
    assert ende == "merged" and waits == [15.0, 15.0]


def test_beispiel_3(bau, capsys):
    """Beispiel 3: 304 ohne vorherigen ETag folgt dem Fehlerweg der Phase/des Endpunkts (a/b/c).

    Fängt: a) Vorprüfung wartet weiter statt sofort Grund (Check-Run und Lauf-Liste);
    b) Mergify-304 nicht als Fehlabfrage gezählt oder nicht `unbekannt` nach 3;
    c) Vortest-304 in der Warteschlange wird Fehlabfrage/Abbruch statt Lebenszeichen, oder
    erfolgreiche Runde setzt den Fehlerzähler nicht zurück.
    Fängt nicht: Fehlerwege anderer Endpunkte (Ereignis-Liste), echte 304-Header.
    """
    # a) Vorprüfung, Vortest-Check-Run
    s = bau(vortest=[ERZWUNGEN_304])
    grund, waits = vorpruefen(bau)
    assert GRUND_304 in grund and waits == []
    assert len(s.gesendet["vortest"]) == 1
    # a) Vorprüfung, Lauf-Liste (Zustand fehlt -> Lauf-Liste, 304 ohne ETag)
    s = bau(vortest=[voll({"check_runs": []})], lauf=[ERZWUNGEN_304])
    grund, waits = vorpruefen(bau)
    assert GRUND_304 in grund and waits == []
    assert len(s.gesendet["lauf"]) == 1
    assert ["run", "rerun", "42"] not in s.aufrufe
    # b) Warteschlange, Mergify-Check-Run: 3 Fehlabfragen in Folge -> unbekannt
    s = bau(vortest=[voll(vortest()), GLEICH, GLEICH],
            mergify=[ERZWUNGEN_304] * 3, pr=offen(3))
    (ende, grund), waits = warten(bau)
    assert ende == "unbekannt" and GRUND_304 in grund
    assert waits == [15.0, 15.0] and len(s.gesendet["mergify"]) == 3
    # b) Gegenprobe: zwei Fehlabfragen allein reichen nicht
    bau(vortest=[voll(vortest()), GLEICH, GLEICH, GLEICH],
        mergify=[ERZWUNGEN_304, ERZWUNGEN_304, voll(mergify())], pr=offen(3))
    (ende, _), waits = warten(bau)
    assert ende == "merged" and waits == [15.0] * 3
    capsys.readouterr()
    # c) Warteschlange, Vortest-Check-Run: nur Lebenszeichen, Warten läuft weiter
    bau(vortest=[ERZWUNGEN_304] * 4,
        mergify=[voll(mergify()), GLEICH, GLEICH, GLEICH], pr=offen(4))
    (ende, grund), waits = warten(bau)
    assert ende == "merged", grund
    assert waits == [15.0] * 4
    text = capsys.readouterr().out
    assert "Vortest nicht lesbar: " + GRUND_304 in text
    assert "Abfrage gescheitert" not in text      # kein Fehlerzähler erhöht
    # c) eine sonst erfolgreiche Runde setzt `fehlschlaege` zurück: nach 2 Mergify-Fehlern,
    # 1 Erfolg und 2 weiteren Fehlern wäre ohne Reset (und ohne Zählung des Vortests) 3 erreicht.
    s = bau(vortest=[ERZWUNGEN_304] * 5,
            mergify=[ERZWUNGEN_304, ERZWUNGEN_304, voll(mergify()), NETZ, NETZ],
            pr=offen(5))
    (ende, grund), waits = warten(bau)
    assert ende == "merged", grund
    assert waits == [15.0] * 5 and len(s.gesendet["mergify"]) == 5


def test_beispiel_4(bau):
    """Beispiel 4: Limit-Meldung bei bedingter Abfrage -> 60 s warten, Wiederholung mit gleichem If-None-Match.

    Fängt: bedingter Abruf umgeht das Limit-Warten; Wiederholung ohne/mit anderem ETag;
    Limit-Wiederholung wird als Fehlabfrage gewertet.
    Fängt nicht: die wahre Länge des GitHub-Limit-Fensters (nur der Takt der Aufrufnaht).
    """
    assert wm.KS_LIMIT_TAKT_SECONDS == 60
    # Warteschlange: Mergify-Check-Run in Takt 2 trifft das Limit
    s = bau(vortest=[voll(vortest(), '"v1"'), GLEICH],
            mergify=[voll(mergify(), '"m1"'), LIMIT, GLEICH], pr=offen(2))
    (ende, grund), waits = warten(bau)
    assert ende == "merged", grund
    assert waits == [15.0, 60, 15.0]
    assert s.gesendet["mergify"] == [None, INM + '"m1"', INM + '"m1"']
    # Vorprüfung: Vortest-Check-Run in Takt 2 trifft das Limit
    s = bau(vortest=[voll(vortest("in_progress", None), '"v1"'), LIMIT, GLEICH,
                     voll(vortest(), '"v2"')])
    grund, waits = vorpruefen(bau)
    assert grund == ""
    assert waits == [15.0, 60, 15.0]
    assert s.gesendet["vortest"] == [None, INM + '"v1"', INM + '"v1"', INM + '"v1"']


def test_beispiel_5(bau):
    """Beispiel 5: 10 Takte, Änderung in Takt 6 -> genau 5x schlafen(15), wie auf dem alten Stand.

    Fängt: verspätete Erkennung der Änderung (Warten verlängert); bedingter Weg schläft anders
    als der unbedingte Alt-Weg bei gleicher Attrappen-Folge.
    Fängt nicht: echte Laufzeit der Abrufe (Zeit ist injiziert).
    """
    ergebnisse = []
    for etags in (False, True):          # False = alter Stand: nur volle Antworten
        s = bau(etags=etags,
                vortest=[voll(vortest(), '"v1"')] + [GLEICH] * 5,
                mergify=[voll(mergify(), '"m1"')] + [GLEICH] * 4 + [voll(raus_lauf(), '"m2"')],
                pr=offen(10))
        ergebnis, waits = warten(bau)
        assert ergebnis[0] == "raus"
        assert waits == [15.0] * 5               # Änderung in Takt 6 -> 5 Schlafaufrufe davor
        assert s.pr_aufrufe == 6
        if etags:
            assert s.gleich["mergify"] == 4 and s.gleich["vortest"] == 5   # bedingter Weg lief wirklich
        else:
            assert s.gleich["mergify"] == 0
        ergebnisse.append(ergebnis)
    assert ergebnisse[0] == ergebnisse[1]


def test_beispiel_6(bau):
    """Beispiel 6: Vorprüfung bedingt (Check-Run und Lauf-Liste), Neustart über workflow_runs[0].id.

    Fängt: Check-Run oder Lauf-Liste in der Vorprüfung unbedingt; Neustart mit falscher id;
    Workflow-Auflösungs-Abruf (`actions/workflows/ks-vortest.yml` ohne /runs) noch vorhanden.
    Fängt nicht: echten Neustart eines Workflows (rerun ist Attrappe).
    """
    # Teil a: in_progress, ab Takt 2 mit 304, dann 200 success
    s = bau(vortest=[voll(vortest("in_progress", None), '"v1"'), GLEICH,
                     voll(vortest(), '"v2"')])
    grund, waits = vorpruefen(bau)
    assert grund == ""
    assert waits == [15.0, 15.0]
    assert s.gesendet["vortest"] == [None, INM + '"v1"', INM + '"v1"']
    assert s.gleich["vortest"] == 1
    # Teil b: Zustand fehlt, Lauf queued über 3 Takte, dann completed, dann Neustart
    s = bau(vortest=[voll({"check_runs": []}, '"v1"'), GLEICH, GLEICH, GLEICH, voll(vortest(), '"v2"')],
            lauf=[voll(lauf_liste("queued", None, 4711), '"l1"'), GLEICH, GLEICH,
                  voll(lauf_liste("completed", "skipped", 4711), '"l2"')])
    grund, waits = vorpruefen(bau)
    assert grund == ""
    assert waits == [15.0] * 4
    assert s.gesendet["lauf"] == [None, INM + '"l1"', INM + '"l1"', INM + '"l1"']
    assert s.gleich["lauf"] == 2
    assert ["run", "rerun", "4711"] in s.aufrufe
    assert not any("actions/workflows/ks-vortest.yml" in a[-1] and "/runs" not in a[-1]
                   for a in s.aufrufe if a and a[0] == "api")
    assert not any(a[:2] == ["run", "list"] for a in s.aufrufe)


def test_beispiel_7(bau, capsys):
    """Beispiel 7: Abruf-Zähler je Art und Schluss-Zeile (Konstellation wörtlich).

    Fängt: Zähler fehlt; Zähler zählt Logzeilen statt Abrufe (Ereignis-Liste bei
    schweigender Lebenszeichen-Zeile); eine Art fehlt oder wird falsch einsortiert.
    Fängt nicht: Zähler über mehrere Prozesse/Stunden (Messung E3, Beispiel 8).
    """
    s = bau(vortest=[voll(vortest(), '"v1"'), GLEICH, GLEICH],
            mergify=[voll(mergify(), '"m1"'), GLEICH, voll(raus_lauf(), '"m2"')],
            pr=offen(3, labels_ab=2))
    (ende, grund), waits = warten(bau)
    assert ende == "raus", grund
    assert waits == [15.0, 15.0]
    zeilen = capsys.readouterr().out.splitlines()
    assert zeilen[-1].endswith(
        "Abrufe seit Start: Vortest-Check-Run 1 voll / 2 unverändert · "
        "Mergify-Check-Run 2 voll / 1 unverändert · Vortest-Lauf 0 voll / 0 unverändert · "
        "Ereignis-Liste 2 · pr view 3")
    # Gegenprobe: die gedrosselte Lebenszeichen-Zeile schweigt in diesen Takten,
    # die Ereignis-Liste ist trotzdem gezählt; die Zahlen stimmen mit der Attrappe überein
    assert not any("Ereignis-Liste gelesen" in z for z in zeilen)
    assert s.events == 2 and s.pr_aufrufe == 3
    assert (s.voll["vortest"], s.gleich["vortest"]) == (1, 2)
    assert (s.voll["mergify"], s.gleich["mergify"]) == (2, 1)


def test_beispiel_9(bau):
    """Beispiel 9: 200 ohne Etag-Kopf -> kein Fehler, Stand genutzt, nächster Abruf unbedingt.

    Fängt: fehlender ETag als Fehler; Header `If-None-Match: None`; Stand wird verworfen.
    Fängt nicht: Server, die ETags nur zeitweise liefern (siehe Beispiel 10).
    """
    s = bau(vortest=[voll(vortest("in_progress", None), None), voll(vortest(), None)])
    merker = {}
    assert wm._vortest_zustand(bau.repo, KOPF, s, merker) == ("laufend", "")
    assert wm._vortest_zustand(bau.repo, KOPF, s, merker) == ("success", "")
    assert s.gesendet["vortest"] == [None, None]
    assert not any("-H" in a for a in s.aufrufe)
    assert not any("None" in str(a) for a in s.aufrufe)
    # im echten Ablauf: Stand der 200-Antwort ohne ETag wird genutzt (raus in Takt 2)
    s = bau(vortest=[voll(vortest(), None), voll(vortest(), None)],
            mergify=[voll(mergify(), None), voll(raus_lauf(), None)], pr=offen(2))
    (ende, grund), waits = warten(bau)
    assert ende == "raus" and grund
    assert waits == [15.0]
    assert s.gesendet["mergify"] == [None, None]


def test_beispiel_10(bau):
    """Beispiel 10: ETag vorhanden -> fehlt: alter ETag verworfen, neuer Stand gilt, dann unbedingt.

    Fängt: alter ETag überlebt eine 200-Antwort ohne ETag; alter Stand statt neuem;
    späte 304 ohne gemerkten ETag wird still als Erfolg gewertet.
    Fängt nicht: mehrfachen Wechsel über viele Takte.
    """
    s = bau(vortest=[voll(vortest("in_progress", None), '"v1"'), voll(vortest(), None),
                     ERZWUNGEN_304])
    merker = {}
    assert wm._vortest_zustand(bau.repo, KOPF, s, merker) == ("laufend", "")
    assert wm._vortest_zustand(bau.repo, KOPF, s, merker) == ("success", "")   # neuer Stand gilt
    assert wm._vortest_zustand(bau.repo, KOPF, s, merker) == ("", GRUND_304)   # bleibt laut
    assert s.gesendet["vortest"] == [None, INM + '"v1"', None]                 # Takt 3 unbedingt


def test_beispiel_11(bau):
    """Beispiel 11: anderer Fehler (rc 1, `network error`) -> gleicher Grund-Text wie `_gh_json`.

    Fängt: abweichender Grund-Text; Wertung als 304 oder als Limit (60-s-Warten); veränderter
    Fehlerweg der Warteschlange.
    Fängt nicht: weitere Fehlerarten (Zeitüberschreitung rc 124, Antwort unlesbar).
    """
    waits = []
    s_alt = bau(mergify=[NETZ])
    wartend = wm._gh_wartend(waits.append, lambda: 0.0)
    _, grund_alt = wm._mergify_lauf(bau.repo, KOPF, wartend)           # Weg `_gh_json`
    s_neu = bau(mergify=[NETZ])
    wartend = wm._gh_wartend(waits.append, lambda: 0.0)
    lauf, grund_neu = wm._mergify_lauf(bau.repo, KOPF, wartend, {})    # Weg `_gh_bedingt`
    assert lauf is None
    assert grund_neu == grund_alt
    assert grund_neu.startswith("gh api ") and grund_neu.endswith("gescheitert: network error")
    assert waits == []                                                  # kein Limit-Warten
    assert len(s_alt.aufrufe) == 1 and len(s_neu.aufrufe) == 1         # keine Wiederholung
    assert GRUND_304 not in grund_neu
    # Fehlerweg der Aufrufstelle unverändert (3b): 3 Fehlabfragen -> unbekannt, Takt 15 s
    s = bau(vortest=[voll(vortest()), GLEICH, GLEICH], mergify=[NETZ] * 3, pr=offen(3))
    (ende, grund), waits = warten(bau)
    assert ende == "unbekannt" and "network error" in grund
    assert waits == [15.0, 15.0] and len(s.gesendet["mergify"]) == 3
