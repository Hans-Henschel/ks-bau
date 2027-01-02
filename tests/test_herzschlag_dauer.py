"""W9.1: Dauer-Erkennung mit API-Attrappe; (10) echte Prozessbaeume, kein Netz."""
import datetime
import json
import os
from pathlib import Path
from types import SimpleNamespace
import subprocess
import sys
import time

import pytest

from _prozess import LEBT, TOT, griffe_bis_testende, halte

import herzschlag as hz
from start_hilfe import verborgen_kwargs

# Wert 2 s: Gegenversuch #2818 / Bauplan W9.1 (10); prueft das harte Greifen,
# nicht die 60 s Orca-Betriebsgrenze.
AUFRUF_S = 2
# Wert 5 s: Bauplan Pipeline-Zeile Abnahme-Toleranz, ⚠ BAUCH; nie fuer Gruen erhoehen.
TOLERANZ_S = 5
# Wert 12 s: eigene Testwahl, laenger als 2+5 s; endlicher Selbstschutz der
# Attrappen auch auf altem Stand. Kein Produktionslimit und keine Synchronisation.
ATTRAPPE_S = 12
# Wert 10 s: Bauplan Pipeline-Zeile Harter Abbruch, ⚠ BAUCH; Test-Aufraeumen.
AUFRAEUM_S = 10

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Geerbte Ausgabekanaele und Prozessbaum-Abbruch brauchen echte Kind- und Enkelprozesse",
    zustaendig="ticket-3119",
)


@pytest.fixture
def rohr_baum(tmp_path, monkeypatch):
    """Popen bleibt echt; vor wait beide Prozess-Objekte am Griff festhalten."""
    skript = tmp_path / "rohr_offen.py"
    nummern = tmp_path / "nummern.json"
    bereit = tmp_path / "nummern_bereit"
    skript.write_text(
        "import json, os, subprocess, sys, time\n"
        "from pathlib import Path\n"
        "enkel = subprocess.Popen([sys.executable, '-c', "
        "'import time; time.sleep(%d)'], stdin=subprocess.DEVNULL)\n"
        "p = Path(sys.argv[1])\n"
        # Windows: kein replace gegen einen gleichzeitig lesenden exists/read_text.
        # Einmal schreiben und schliessen, erst danach per separatem Verzeichnis
        # freigeben. Die Nummern-Datei wird danach nie wieder angefasst.
        "p.write_text(json.dumps([os.getpid(), enkel.pid]))\n"
        "p.with_name('nummern_bereit').mkdir()\n"
        "time.sleep(%d)\n" % (ATTRAPPE_S, ATTRAPPE_S), encoding="utf-8")
    echt = subprocess.Popen
    griffe = []

    def baum_bereit():
        if griffe:
            return
        # Wert 2+5 s unveraendert; erst nach dem Fortsetzen synchronisieren (W18).
        ende = time.monotonic() + AUFRUF_S + TOLERANZ_S
        while not bereit.is_dir():
            assert time.monotonic() < ende, "Attrappe meldet ihre Prozesse nicht"
            time.sleep(0.01)
        for pid in json.loads(nummern.read_text()):
            griff = halte(pid)
            griffe.append(griff)
            assert griff.zustand() == LEBT, griff.meldung()

    def starten(befehl, *args, **kwargs):
        p = echt(befehl, *args, **kwargs)
        if str(skript) in befehl:
            warten = p.wait
            p.baum_bereit = baum_bereit

            def zuerst_bereit(*a, **kw):
                p.wait = warten
                baum_bereit()
                return warten(*a, **kw)

            p.wait = zuerst_bereit
        return p

    with griffe_bis_testende():
        monkeypatch.setattr(subprocess, "Popen", starten)
        try:
            yield [sys.executable, str(skript), str(nummern)], griffe
        finally:
            # Auch der rote Altstand darf keine lebenden Attrappen hinterlassen.
            for griff in reversed(griffe):
                zustand = griff.zustand()
                assert zustand in (LEBT, TOT), griff.meldung()
                if zustand == LEBT:
                    if os.name == "nt":
                        subprocess.run(["taskkill", "/PID", str(griff.pid), "/T", "/F"],
                                       stdin=subprocess.DEVNULL, capture_output=True,
                                       timeout=AUFRAEUM_S,
                                       **verborgen_kwargs())
                    else:
                        assert griff.beenden(AUFRAEUM_S * 1000) == TOT, griff.meldung()


def _baum_tot(griffe):
    assert len(griffe) == 2
    ende = time.monotonic() + TOLERANZ_S
    while any(g.zustand() == LEBT for g in griffe) and time.monotonic() < ende:
        time.sleep(0.01)
    assert all(g.zustand() == TOT for g in griffe), [g.meldung() for g in griffe]


def test_lauf_rohr_offen_enkel(rohr_baum, record_property):
    # Fehler: bisher wartet Windows trotz Timeout auf das geerbte Rohr des Enkels.
    befehl, griffe = rohr_baum
    start = time.monotonic()
    with pytest.raises(hz.HerzschlagFehler, match="attrappe ohne Antwort nach 2 s"):
        hz._lauf(befehl, AUFRUF_S, "attrappe")
    dauer = time.monotonic() - start
    record_property("laufzeit_s", dauer)
    assert dauer < AUFRUF_S + TOLERANZ_S, dauer
    _baum_tot(griffe)


@pytest.mark.parametrize("unterbrechung", [KeyboardInterrupt(), SystemExit(17), OSError("wait unterbrochen")],
                         ids=["keyboardinterrupt", "systemexit", "oserror"])
def test_lauf_unterbrechung_beendet_baum(rohr_baum, monkeypatch, unterbrechung):
    # Fehler: bisher verlassen Ausnahmen aus wait den Aufruf mit lebendem Baum.
    # Nur die Unterbrechung wird injiziert; Start, Baum-Abbruch und Griffe bleiben echt.
    befehl, griffe = rohr_baum
    starten = subprocess.Popen

    def starten_mit_unterbrechung(*args, **kwargs):
        p = starten(*args, **kwargs)
        if str(befehl[1]) in args[0]:
            warten = p.wait

            def einmal_unterbrechen(*a, **kw):
                p.wait = warten
                p.baum_bereit()
                raise unterbrechung

            p.wait = einmal_unterbrechen
        return p

    monkeypatch.setattr(subprocess, "Popen", starten_mit_unterbrechung)
    with pytest.raises(type(unterbrechung)) as gefangen:
        hz._lauf(befehl, AUFRUF_S, "attrappe")
    assert gefangen.value is unterbrechung
    _baum_tot(griffe)


def test_lauf_baumabbruch_scheitert_laut(rohr_baum, monkeypatch):
    # Fehler: der Notweg darf einen verwaisten Enkel nicht als Erfolg ausgeben.
    # OS-Abbruchfehler ist injiziert; direkter Abbruch und Zustandspruefung sind echt.
    befehl, griffe = rohr_baum
    # Auch bei fehlgeschlagenen Assertions muss der Fixture-Teardown den echten
    # OS-Weg nutzen koennen; die Injektion gilt nur fuer den geprueften Aufruf.
    with monkeypatch.context() as injektion:
        if os.name == "nt":
            laufen = subprocess.run

            def taskkill_scheitert(kommando, *args, **kwargs):
                if kommando[0] == "taskkill":
                    raise OSError("taskkill Testfehler")
                return laufen(kommando, *args, **kwargs)

            injektion.setattr(subprocess, "run", taskkill_scheitert)
        else:
            def killpg_scheitert(*args):
                raise OSError("killpg Testfehler")

            injektion.setattr(os, "killpg", killpg_scheitert)
        with pytest.raises(hz.HerzschlagFehler, match="Prozessbaum-Abbruch scheitert: OSError: .* Testfehler") as gefangen:
            hz._lauf(befehl, AUFRUF_S, "attrappe")
    assert gefangen.value.sendegrund == str(gefangen.value)
    # Gleiche 5 s Abnahme-Toleranz wie _baum_tot (Bauplan, oben): Windows kann
    # den Prozessgriff nach p.wait noch kurz als lebend melden. Zustand pollen,
    # nicht blind schlafen oder die Grenze fuer Last erhoehen.
    ende = time.monotonic() + TOLERANZ_S
    while griffe[0].zustand() == LEBT and time.monotonic() < ende:
        time.sleep(0.01)
    assert griffe[0].zustand() == TOT, griffe[0].meldung()
    # V7: Windows-Verschaerfung durch Job-Ende; lebender Rest bleibt in test_w18_b2 laut.
    if os.name == "nt":
        ende = time.monotonic() + TOLERANZ_S
        while griffe[1].zustand() == LEBT and time.monotonic() < ende:
            time.sleep(0.01)
        assert griffe[1].zustand() == TOT, griffe[1].meldung()
    else:
        assert griffe[1].zustand() == LEBT, griffe[1].meldung()
    # POSIX: Die Fixture raeumt den verwaisten Enkel mit dem echten OS-Weg auf.


def test_lauf_normalfall():
    p = hz._lauf([sys.executable, "-c",
                  "import sys; sys.stdout.buffer.write(b'aus\\r\\n'); "
                  "sys.stderr.buffer.write(b'fehl\\r\\n')"], AUFRUF_S, "normal")
    assert (p.returncode, p.stdout, p.stderr) == (0, "aus\n", "fehl\n")


def test_orca_senden_rohr_offen(rohr_baum, monkeypatch, record_property):
    # Fehler: der eigene Versand-Aufruf umgeht sonst den Prozessbaum-Abbruch.
    befehl, griffe = rohr_baum
    monkeypatch.setenv("KS_ORCA_BIN", json.dumps(befehl))
    monkeypatch.setattr(hz, "ORCA_SEKUNDEN", AUFRUF_S)
    start = time.monotonic()
    assert hz._orca_senden("test", "betreff", "koerper") == "orca ohne Antwort nach 2 s"
    dauer = time.monotonic() - start
    record_property("laufzeit_s", dauer)
    assert dauer < AUFRUF_S + TOLERANZ_S, dauer
    _baum_tot(griffe)


# W9.3: lokales gh ueber KS_GH_BIN und den echten _lauf (auch Exit 1).
# Die folgenden Tests fahren echte Ablage, Protokoll und Erkennung; kein Netz.
START = "2026-12-10T00:00:00Z"
SPAETER = "2026-12-10T00:01:00Z"


def _kommentar(nr, zeit=SPAETER, **felder):
    return dict(id=nr, updated_at=zeit, created_at=zeit, body="Inhaltlicher Hinweis",
                user={"login": "hans"},
                issue_url="https://api.github.com/repos/Hans-Henschel/kalter-stern/issues/3119",
                html_url="https://github.com/Hans-Henschel/kalter-stern/issues/3119#issuecomment-%d" % nr,
                **felder)


@pytest.fixture
def dauer_welt(tmp_path, monkeypatch):
    import importlib
    from types import SimpleNamespace
    from urllib.parse import parse_qs, urlsplit
    import ablage_zustand
    dauer = importlib.import_module("herzschlag_dauer")
    ablage = tmp_path / "ablage_zustand"
    ablage.mkdir(exist_ok=True)
    welt = SimpleNamespace(d=dauer, kommentare=[], laeufe=[], aufrufe=[], gesendet=[],
                           etag='W/"fest"', etag_stderr=True, ausfaelle=0, lauf_fehler=None,
                           lauf_seite_fehlt=None, ablage=ablage, protokoll=ablage / hz.PROTOKOLL_NAME)

    skript = tmp_path / "gh_attrappe.py"
    skript.write_text('''import json, sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
w = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
befehl = sys.argv[2:]
url = next(x for x in befehl if x.startswith("repos/"))
q = parse_qs(urlsplit(url).query)
seite = int(q["page"][0])
if w["ausfall"]:
    print("gh Testaussetzer", file=sys.stderr)
    sys.exit(1)
if "/runs?" in url:
    if "status" in q or "--status" in befehl:
        daten = {"total_count": 0, "workflow_runs": []}
    else:
        if w["lauf_fehler"]:
            print(w["lauf_fehler"], file=sys.stderr)
            sys.exit(1)
        teil = w["laeufe"][(seite-1)*100:seite*100]
        if seite == w["lauf_seite_fehlt"]:
            teil = []
        daten = {"total_count": len(w["laeufe"]), "workflow_runs": teil}
else:
    if "If-None-Match: " + w["etag"] in befehl:
        print("HTTP/2.0 304 Not Modified\\n\\n")
        if w["etag_stderr"]:
            print("gh: HTTP 304", file=sys.stderr)
        sys.exit(1)
    alle = sorted((k for k in w["kommentare"] if k["updated_at"] >= q["since"][0]),
                  key=lambda k: k["updated_at"])
    daten = alle[(seite-1)*100:seite*100]
print("HTTP/2.0 200 OK\\nETag: %s\\n\\n%s" % (w["etag"], json.dumps(daten)))
''', encoding="utf-8")
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(ablage))
    monkeypatch.setenv("KS_GH_BIN", json.dumps([sys.executable, str(skript)]))
    echt = hz._lauf

    def api(befehl, sekunden, was):
        if was != "gh api":
            return echt(befehl, sekunden, was)
        # Nur die Testdaten einspeisen; Returncode und Fehlervertrag bleiben echt.
        assert sekunden == hz.GH_SEKUNDEN
        assert befehl[:2] == [sys.executable, str(skript)]
        assert befehl[2:5] == ["api", "--method", "GET"]
        assert "-i" in befehl
        url = next(x for x in befehl if x.startswith("repos/"))
        q = parse_qs(urlsplit(url).query)
        welt.aufrufe.append((q, befehl))
        assert q["per_page"] == ["100"]
        ausfall = welt.ausfaelle > 0
        if ausfall:
            welt.ausfaelle -= 1
        if "/runs?" not in url:
            assert q["sort"] == ["updated"] and q["direction"] == ["asc"]
        # Eigene Datei je Start: keine gleichzeitigen Windows-Lese-/Schreibgriffe.
        eingabe = tmp_path / ("abruf-%d.json" % len(welt.aufrufe))
        eingabe.write_text(json.dumps(dict(
            kommentare=welt.kommentare, laeufe=welt.laeufe, etag=welt.etag,
            etag_stderr=welt.etag_stderr, ausfall=ausfall, lauf_fehler=welt.lauf_fehler,
            lauf_seite_fehlt=welt.lauf_seite_fehlt)), encoding="utf-8")
        return echt(befehl[:2] + [str(eingabe)] + befehl[2:], sekunden, was)

    monkeypatch.setattr(hz, "_lauf", api)
    def bearbeitet(k):
        # Neuer W9.4-Vertrag: Zusteller bestaetigt explizit ERLEDIGT.
        # Maschinen laufen durch den echten Kern, der vor Orca filtert.
        if hz._ist_maschine(k["body"]):
            return dauer.zustellen(k)
        welt.gesendet.append(k)
        return True
    welt.bearbeitet = bearbeitet
    welt.abfrage = lambda: dauer.Abfrager(since=START, zustellen=bearbeitet)
    welt.zustand = lambda: ablage_zustand.lies(dauer.MERKZETTEL_NAME)
    welt.zeilen = lambda: [json.loads(z) for z in
                          (ablage / dauer.PROTOKOLL_NAME).read_text().splitlines()]
    return welt


def test_dauer_nachholen_nach_stillstand(dauer_welt):
    # W9.1 (1): Neustart muss Platte statt Jetzt als Fortsetzung benutzen.
    w = dauer_welt
    w.kommentare = [_kommentar(1)]
    w.abfrage().abfragen()
    w.kommentare += [_kommentar(i, "2026-12-10T00:02:00Z") for i in range(2, 8)]
    w.etag = 'W/"nach-stillstand"'
    neu = w.abfrage()
    neu.abfragen()
    w.abfrage().abfragen()
    assert [k["id"] for k in w.gesendet] == list(range(1, 8))
    assert w.zustand()["since"] == "2026-12-10T00:02:00Z"
    assert any(q["since"] == [SPAETER] for q, _ in w.aufrufe)


@pytest.mark.parametrize("gleiche_zeit", [False, True])
def test_dauer_rueckstau_mehrere_seiten(dauer_welt, gleiche_zeit):
    # W9.1 (2): bei Fortschritt since vorschieben; nur ohne Fortschritt page=2.
    # Audit R2: alte feste Seitennummern verlieren bei geloeschten Zeilen Daten.
    w = dauer_welt
    w.kommentare = [_kommentar(i, SPAETER if gleiche_zeit else
                              "2026-12-10T00:%02d:%02dZ" % divmod(i, 60))
                    for i in range(1, 206)]
    w.abfrage().abfragen()
    assert [k["id"] for k in w.gesendet] == list(range(1, 206))
    if gleiche_zeit:
        assert [q["page"] for q, _ in w.aufrufe] == [["1"], ["1"], ["2"], ["3"]]
        assert [q["since"] for q, _ in w.aufrufe] == [[START], [SPAETER], [SPAETER], [SPAETER]]
    else:
        assert [q["page"] for q, _ in w.aufrufe] == [["1"], ["1"], ["1"]]
        assert [q["since"] for q, _ in w.aufrufe] == [
            [START], [w.kommentare[99]["updated_at"]], [w.kommentare[198]["updated_at"]]]
    assert w.zustand()["since"] == w.kommentare[-1]["updated_at"]


def test_dauer_loeschung_zwischen_seiten_verliert_nichts(dauer_welt, monkeypatch):
    # Audit R2: feste page=2 ueberspringt ID 101, wenn ID 1 inzwischen weg ist.
    # Naechster Test: rueckstau_mehrere_seiten; dort bleibt die API-Liste statisch.
    w = dauer_welt
    w.kommentare = [_kommentar(i, "2026-12-10T00:%02d:%02dZ" % divmod(i, 60))
                    for i in range(1, 206)]
    api = hz._lauf

    def mit_loeschung(befehl, *args):
        antwort = api(befehl, *args)
        if len(w.aufrufe) == 1:
            w.kommentare.pop(0)
        return antwort

    monkeypatch.setattr(hz, "_lauf", mit_loeschung)
    w.abfrage().abfragen()
    assert [k["id"] for k in w.gesendet] == list(range(1, 206))
    assert w.zustand()["since"] == w.kommentare[-1]["updated_at"]


@pytest.mark.parametrize("stderr_304", [True, False], ids=["gh-fehlertext", "nur-http-kopf"])
def test_dauer_etag_304(dauer_welt, monkeypatch, stderr_304):
    # W9.1 (3): ETag gehoert zur URL, 304 darf die Ablage nicht anfassen.
    # Naechster Test: gh_bin_naht_und_erkannt prueft nur Exit 0 / 200.
    # Beide Exit-1-Formen laufen durch den echten _lauf, nicht CompletedProcess-Fakes.
    import ablage_zustand
    w = dauer_welt
    w.etag_stderr = stderr_304
    a = w.abfrage()
    a.abfragen()  # leere 200, since bleibt stehen
    vorher = w.zustand()
    a = w.abfrage()  # ETag muss auch nach Neustart aus der Platte kommen.
    monkeypatch.setattr(ablage_zustand, "aendere", lambda *a, **k: pytest.fail("304 schreibt Merkzettel"))
    a.aussetzer = 2
    a.takt()  # echte KS_GH_BIN-Attrappe: Exit 1, stdout 304-Kopf, stderr gh: HTTP 304.
    assert a.aussetzer == 0
    assert w.gesendet == [] and w.zustand() == vorher
    assert "If-None-Match: " + w.etag in w.aufrufe[-1][1]


@pytest.mark.parametrize("etag,diagnose", [
    (None, "gh: HTTP 304"), ('W/"fest"', "gh: HTTP 500 (upstream erwaehnt HTTP 304)"),
    ('W/"fest"', "gh: HTTP 3040"),
])
def test_dauer_304_nur_bedingte_echte_antwort(tmp_path, monkeypatch, etag, diagnose):
    # Naechster Test: etag_304; faengt nicht das versehentliche Verschlucken
    # anderer Fehler oder einer unbedingten 304. Echte Exit-1-Naht, kein Netz.
    import herzschlag_dauer as d
    monkeypatch.setenv("KS_GH_BIN", json.dumps([
        sys.executable, "-c", "import sys; print(%r, file=sys.stderr); sys.exit(1)" % diagnose]))
    with pytest.raises(d.GhFehler):
        d._api("repos/test/issues/comments", etag=etag)


def test_dauer_bearbeitet_nicht_erneut(dauer_welt):
    # W9.1 (4): ID statt updated_at entscheidet; neuer since entwertet ETag.
    w = dauer_welt
    w.kommentare = [_kommentar(1)]
    w.abfrage().abfragen()
    w.kommentare[0]["updated_at"] = "2026-12-10T00:03:00Z"
    # Absichtlich gleicher ETag: anderer since muss trotzdem unbedingt abgefragt werden.
    w.abfrage().abfragen()
    assert [k["id"] for k in w.gesendet] == [1]
    assert w.zustand()["since"] == "2026-12-10T00:03:00Z"
    assert not any(x.startswith("If-None-Match:") for x in w.aufrufe[-1][1])


def test_dauer_pr_und_mergify_gefiltert(dauer_welt):
    # W9.1 (5): Workflow-if entfaellt; Erkennung muss beide und Maschine filtern.
    w = dauer_welt
    pr, bot, maschine, normal = [_kommentar(i) for i in range(1, 5)]
    pr["html_url"] = pr["html_url"].replace("/issues/", "/pull/")
    bot["user"]["login"] = "mergify[bot]"
    maschine["body"] = "@mergifyio rebase"
    w.kommentare = [pr, bot, maschine, normal]
    w.abfrage().abfragen()
    assert [k["id"] for k in w.gesendet] == [4]
    assert set(w.zustand()["bekannte_ids"]) == {1, 2, 3, 4}
    # W9.4: PR/Mergify im Prozessprotokoll, Maschinen jetzt im gemeinsamen Kern.
    assert len([z for z in w.zeilen() if z["ereignis"] == "gefiltert"]) == 2
    assert any(z["ergebnis"] == "gefiltert" and z["kommentar_id"] == "3"
               for z in hz._protokoll_lesen())


@pytest.mark.parametrize("inhalt", ['{"schema":', '{"schema":1,"eintraege":{}}',
                                     '{"schema":1,"eintraege":{"since":"kaputt"}}'])
def test_dauer_merkzettel_beschaedigt(dauer_welt, tmp_path, capsys, inhalt):
    # W9.1 (6): niemals kaputten Zustand still als Erststart behandeln.
    w = dauer_welt
    (w.ablage / w.d.MERKZETTEL_NAME).write_text(inhalt)
    assert w.d.main(["lauf", "--since", START]) != 0
    assert "Merkzettel" in capsys.readouterr().err
    assert w.aufrufe == []
    assert (w.ablage / w.d.MERKZETTEL_NAME).read_text() == inhalt


def test_dauer_abgleich_protokoll_keine_doppelzustellung(dauer_welt):
    # W9.1 (7): Start-Vorbelegung UND Abgleich unmittelbar vor jedem Senden.
    w = dauer_welt
    w.protokoll.write_text("\n".join(json.dumps(dict(kommentar_id=i, ergebnis=e))
                                  for i, e in enumerate(
                                      ["gesendet", "eigen", "gefiltert", "keine_sitzung", "unzugestellt"], 1)) + "\n")
    a = w.abfrage()
    assert set(a.zustand["bekannte_ids"]) == {1, 2, 3, 4}
    # Alt-Lauf schliesst erst nach dem Einlesen des Merkzettels ab.
    with w.protokoll.open("a") as f:
        f.write(json.dumps(dict(kommentar_id="6", ergebnis="gesendet")) + "\n")
    w.kommentare = [_kommentar(i) for i in range(1, 8)]
    a.abfragen()
    assert [k["id"] for k in w.gesendet] == [5, 7]
    assert w.aufrufe[0][0]["since"] == [START]


@pytest.mark.parametrize("status,anzahl", [("queued", 27), ("in_progress", 1),
                                         ("waiting", 1), ("requested", 1),
                                         ("pending", 1), ("completed", 0)])
def test_dauer_offene_laeufe_ungefiltert(dauer_welt, capsys, status, anzahl):
    # W9.1 (8): echter Einstieg, nicht das blinde gh run list --status queued.
    w = dauer_welt
    w.laeufe = [dict(id=i, status=status) for i in range(1, 28 if status == "queued" else 2)]
    assert w.d.main(["offene-laeufe"]) == (1 if anzahl else 0)
    aus = capsys.readouterr()
    assert "%d offene" % anzahl in aus.out
    for lauf in w.laeufe if anzahl else []:
        assert "%s: %s" % (lauf["id"], status) in aus.out
    assert not aus.err
    assert all("status" not in q and "--status" not in b for q, b in w.aufrufe)


@pytest.mark.parametrize("offen_auf_seite", [2, 3])
def test_dauer_offene_laeufe_spaete_seite(dauer_welt, capsys, offen_auf_seite):
    # Ein leeres gefiltertes Ergebnis auf Seite 1 ist kein Leerstandsbeweis.
    w = dauer_welt
    w.laeufe = [dict(id=i, status="completed") for i in range(1, offen_auf_seite * 100 + 1)]
    w.laeufe[-1]["status"] = "pending"
    assert w.d.main(["offene-laeufe"]) == 1
    assert "%d: pending" % (offen_auf_seite * 100) in capsys.readouterr().out
    assert len(w.aufrufe) == offen_auf_seite


@pytest.mark.parametrize("fehler", ["seite_fehlt", "gh_scheitert", "doppelte_seite"])
def test_dauer_offene_laeufe_lesefehler(dauer_welt, capsys, fehler):
    # Nie Exit 0 bei Teilantwort, fehlender Seite oder CLI-Fehler.
    w = dauer_welt
    w.laeufe = [dict(id=i, status="completed") for i in range(1, 202)]
    if fehler == "seite_fehlt":
        w.lauf_seite_fehlt = 2
    elif fehler == "gh_scheitert":
        w.lauf_fehler = "Test-Lesefehler"
    else:
        w.laeufe[100:200] = w.laeufe[:100]
    assert w.d.main(["offene-laeufe"]) != 0
    assert "Lesefehler" in capsys.readouterr().err


def test_dauer_aussetzer_laut_nach_drei(dauer_welt, monkeypatch, capsys):
    # Drei gh-Fehler -> laut, Lauf lebt weiter, holt nach, Zaehler wird null.
    w = dauer_welt
    w.ausfaelle = 3
    w.kommentare = [_kommentar(1)]
    abfrager = w.abfrage()
    monkeypatch.setattr(w.d, "Abfrager", lambda **kw: abfrager)
    # W9.5: Pause in 10-s-Scheiben statt ein 30-s-Schlaf; gleiche vier Abrufe.
    # Kuenstliche Uhr vermeidet Echtzeit-Warten und erhaelt den Aussetzer-Vertrag.
    u = StempelUhr(monkeypatch)
    warte = []

    def warten(sekunden):
        assert sekunden == w.d.STEMPEL_TAKT_S
        warte.append(sekunden)
        u.sekunden += sekunden
        if u.sekunden < 2 * w.d.ABFRAGE_TAKT_S:
            assert not capsys.readouterr().err
        if u.sekunden == 4 * w.d.ABFRAGE_TAKT_S:
            raise KeyboardInterrupt

    monkeypatch.setattr(w.d.time, "monotonic", u.uhr)
    monkeypatch.setattr(w.d.time, "sleep", warten)
    assert w.d.main(["lauf", "--since", START]) == 0
    assert [k["id"] for k in w.gesendet] == [1]
    zeilen = w.zeilen()
    assert [z["folge"] for z in zeilen if z["ereignis"] == "gh_aussetzer"] == [1, 2, 3]
    assert len([z for z in zeilen if z["ereignis"] == "gh_dauerfehler"]) == 1
    assert "3 gh-Aussetzer" in capsys.readouterr().err
    assert abfrager.aussetzer == 0  # Erfolg setzt die bestehende Fehlerfolge zurueck.


@pytest.mark.parametrize("fehler", ["zustellung", "speichern", "seitenstillstand"])
def test_dauer_fehler_verliert_keine_kommentare(dauer_welt, monkeypatch, fehler):
    # Kein Fortsetzen ueber fehlgeschlagene Zustellung, Schreiben oder Endlosschleife.
    import ablage_zustand
    w = dauer_welt
    w.kommentare = [_kommentar(i) for i in range(1, 102)]
    a = w.abfrage()
    with monkeypatch.context() as m:
        if fehler == "zustellung":
            def scheitert(k):
                raise hz.HerzschlagFehler("Zustellung Testfehler")
            a.zustellen = scheitert
        elif fehler == "speichern":
            m.setattr(ablage_zustand, "aendere", lambda *a, **k: False)
        else:
            api = hz._lauf
            def gleiche_seite(befehl, *args):
                return api([x.replace("page=2", "page=1") for x in befehl], *args)
            m.setattr(hz, "_lauf", gleiche_seite)
        with pytest.raises(hz.HerzschlagFehler):
            a.abfragen()
    assert w.zustand()["since"] == START
    a.zustellen = w.bearbeitet
    a.abfragen()
    assert {k["id"] for k in w.gesendet} == set(range(1, 102))


def test_dauer_seitenfehler_neustart_ohne_doppelzustellung(dauer_welt, monkeypatch):
    # W9.1 (1)/(2): Cursor bleibt bei Teilabruf stehen, schon gesicherte IDs
    # werden nach Neustart nicht erneut zugestellt. Kein harter Prozessabbruch.
    w = dauer_welt
    w.kommentare = [_kommentar(i) for i in range(1, 206)]
    api = hz._lauf

    def seite_zwei_scheitert(befehl, *args):
        if any("page=2" in x for x in befehl):
            raise hz.HerzschlagFehler("Seite 2 Testaussetzer")
        return api(befehl, *args)

    with monkeypatch.context() as m:
        m.setattr(hz, "_lauf", seite_zwei_scheitert)
        w.abfrage().takt()
    assert w.zustand()["since"] == START
    assert w.zustand()["bekannte_ids"] == list(range(1, 101))
    w.abfrage().abfragen()
    assert [k["id"] for k in w.gesendet] == list(range(1, 206))
    assert w.zustand()["since"] == SPAETER


def test_dauer_etag_volle_seite_verdeckt_keine_folgeseite(dauer_welt):
    # ETag von Seite 1 darf keine spaeter gewachsene Seite 2 verdecken.
    # Gleicher Cursor UND gleicher erster Seiteninhalt, neuer Kommentar erst hinten.
    w = dauer_welt
    w.kommentare = [_kommentar(i, START) for i in range(1, 101)]
    w.abfrage().abfragen()
    assert w.zustand()["etag"] is None
    assert w.zustand()["since"] == START
    w.kommentare.append(_kommentar(101, START))
    w.abfrage().abfragen()
    assert [k["id"] for k in w.gesendet] == list(range(1, 102))
    assert all(not any(x.startswith("If-None-Match:") for x in befehl)
               for _, befehl in w.aufrufe)


def test_dauer_gh_bin_naht_und_erkannt(tmp_path, monkeypatch):
    # Echter gh-Naht-Aufruf ueber _lauf, aber nur lokales Python; kein Netz.
    import herzschlag_dauer as d
    ablage = tmp_path / "ablage_zustand"  # conftest stellt dieselbe Naht hermetisch.
    worktrees = tmp_path / "leere_worktrees"
    worktrees.mkdir()
    monkeypatch.setenv("KS_WORKTREES_ROOT", str(worktrees))
    monkeypatch.delenv("KS_SYSTEM_ORT", raising=False)
    # W9.4: echte Kern-Anbindung statt Platzhalter 'erkannt'; ohne Ordner kein Orca.
    monkeypatch.setenv("KS_ORCA_BIN", json.dumps([sys.executable]))
    ausgabe = "HTTP/2.0 200 OK\nETag: test\n\n" + json.dumps([_kommentar(1)])
    monkeypatch.setenv("KS_GH_BIN", json.dumps([sys.executable, "-c", "print(%r)" % ausgabe]))
    d.Abfrager(since=START).abfragen()
    zeilen = [json.loads(z) for z in (ablage / hz.PROTOKOLL_NAME).read_text().splitlines()]
    assert any(z["ergebnis"] == "keine_sitzung" and z["kommentar_id"] == "1" for z in zeilen)


def test_dauer_umschalt_puffer_und_fehlender_start(dauer_welt, monkeypatch, capsys):
    # W9 Werte-Tabelle: ohne Cursor nie auf jetzt setzen; T_ab minus genau 120 s.
    w = dauer_welt
    assert w.d.main(["lauf"]) == 1
    assert "kein Start auf jetzt" in capsys.readouterr().err
    assert not (w.ablage / w.d.MERKZETTEL_NAME).exists()
    w.kommentare = [_kommentar(1, "2026-12-10T00:01:01Z")]
    monkeypatch.setattr(w.d, "zustellen", w.bearbeitet)
    def beenden(sekunden):
        raise KeyboardInterrupt
    monkeypatch.setattr(w.d.time, "sleep", beenden)
    assert w.d.main(["lauf", "--abgeschaltet-am", "2026-12-10T00:03:00Z"]) == 0
    assert w.aufrufe[0][0]["since"] == [SPAETER]
    assert [k["id"] for k in w.gesendet] == [1]


@pytest.mark.parametrize("fehler", ["kein_http", "kaputtes_json", "http_500", "timeout", "oserror"])
def test_dauer_api_fehler_zaehlt_aussetzer(dauer_welt, monkeypatch, fehler):
    # Systemgrenze: kaputte oder abgebrochene Antworten duerfen since nicht vorziehen.
    w = dauer_welt
    a = w.abfrage()
    def api(befehl, sekunden, was):
        if fehler == "timeout":
            raise hz.HerzschlagFehler("gh ohne Antwort nach 30 s")
        if fehler == "oserror":
            # _lauf laesst einen OSError aus wait nach echtem Baum-Aufraeumen
            # absichtlich unveraendert durch: auch das ist ein gh-Aussetzer.
            raise OSError("gh wait Testfehler")
        roh = {"kein_http": "[]", "kaputtes_json": "HTTP/2.0 200 OK\n\n[",
               "http_500": "HTTP/2.0 500 Server Error\n\n{}"}[fehler]
        return subprocess.CompletedProcess(befehl, 0, roh, "")
    monkeypatch.setattr(hz, "_lauf", api)
    a.takt()
    assert a.aussetzer == 1
    assert w.zustand()["since"] == START
    assert w.zeilen()[-1]["ereignis"] == "gh_aussetzer"


# W9.4(a/b): echte Kern-/Ablagewege, Fremdprogramme ausschliesslich lokale Attrappen.
@pytest.fixture
def zustell_welt(tmp_path, monkeypatch):
    from test_herzschlag import Welt
    return Welt(tmp_path, monkeypatch)


def _felder(w):
    return hz._ereignis_felder()


def test_dauer_zustellen_ruft_kern_und_protokolliert(zustell_welt):
    # Fehler: Platzhalter meldet Erfolg, ohne Orca oder Zustellprotokoll.
    import herzschlag_dauer as d
    from test_herzschlag import KOMMENTAR_ZEIT
    w = zustell_welt
    k = _kommentar(111, KOMMENTAR_ZEIT)
    assert d.zustellen(k) is True
    [z] = w.zeilen()
    assert (z["ergebnis"], z["ticket"], z["kommentar_id"]) == ("gesendet", "3119", "111")
    assert z["erstellt"] == KOMMENTAR_ZEIT and z["zugestellt"]
    assert len(w.gesendet()) == 1
    assert "ticket-3119" in w.gesendet()[0]["--body"]
    assert k["html_url"] in w.gesendet()[0]["--body"]


@pytest.mark.parametrize("text", ["Hinweis", "@mergifyio rebase", "<!-- ks-sitzung ses-1 -->"])
def test_kern_gleiche_protokollzeile_wie_cmd_ereignis(zustell_welt, capsys, text):
    # Fehler: Extraktion veraendert Ausgabe, Exit oder Basisfelder.
    w = zustell_welt
    w.kommentar(text)
    exit_cmd = hz.main(["ereignis"])
    aus_cmd = capsys.readouterr()
    exit_kern, ergebnis = hz.kommentar_zustellen(**_felder(w))
    aus_kern = capsys.readouterr()
    assert exit_cmd == exit_kern and aus_cmd == aus_kern
    a, b = w.zeilen()
    assert a == b and ergebnis == a["ergebnis"]


def test_dauer_zustellfehler_bleibt_offen_und_wird_wiederholt(dauer_welt, zustell_welt):
    # Fehler: unzugestellt wird als bekannt gesichert, since laeuft darueber hinaus.
    from test_herzschlag import KOMMENTAR_ZEIT
    w, orca = dauer_welt, zustell_welt
    w.kommentare = [_kommentar(111, KOMMENTAR_ZEIT),
                    _kommentar(112, "2026-12-01T12:01:00Z")]
    # Einmaliger Fehler an der echten externen Orca-Naht, danach gesunder Versand.
    orca.mp.setenv("FAKE_ORCA_SENDEFEHLER", "Chat geschlossen")
    a = w.d.Abfrager(since="2026-12-01T11:59:00Z")
    a.abfragen()
    assert w.zustand()["bekannte_ids"] == []
    assert w.d._zeit(w.zustand()["since"]) <= w.d._zeit(KOMMENTAR_ZEIT)
    assert w.zustand()["etag"] is None
    assert [z["ergebnis"] for z in orca.zeilen()] == ["unzugestellt", "unzugestellt"]
    orca.mp.delenv("FAKE_ORCA_SENDEFEHLER")
    a.abfragen()
    a.abfragen()
    assert [z["kommentar_id"] for z in orca.zeilen() if z["ergebnis"] == "gesendet"] == ["111", "112"]
    assert set(w.zustand()["bekannte_ids"]) == {111, 112}


def test_dauer_orca_abbruch_unzugestellt_lauf_geht_weiter(dauer_welt, zustell_welt, tmp_path, monkeypatch, capsys):
    # Fehler: Abbruch stoppt den Abfrager statt den naechsten Kommentar zu bearbeiten.
    from test_herzschlag import KOMMENTAR_ZEIT
    w, orca = dauer_welt, zustell_welt
    skript = tmp_path / "orca_haengt.py"
    skript.write_text(
        "import json, sys, time\n"
        "if sys.argv[1:3] == ['agent', 'list']:\n"
        " print(json.dumps({'agents': [{'orcaSessionId': 'ses-1'}]}))\n"
        "elif 'issuecomment-111' in sys.argv[-1]:\n"
        " time.sleep(%d)\n" % ATTRAPPE_S, encoding="utf-8")
    monkeypatch.setenv("KS_ORCA_BIN", json.dumps([sys.executable, str(skript)]))
    # V3: vorhandene 2-s-Testgrenze statt 60 s Produktion, gleiche Abbruchmechanik.
    monkeypatch.setattr(hz, "ORCA_SEKUNDEN", AUFRUF_S)
    w.kommentare = [_kommentar(111, KOMMENTAR_ZEIT), _kommentar(112, KOMMENTAR_ZEIT)]
    a = w.d.Abfrager(since="2026-12-01T11:59:00Z")
    a.takt()
    assert [z["ergebnis"] for z in orca.zeilen()] == ["unzugestellt", "gesendet"]
    assert "ohne Antwort nach 2 s" in capsys.readouterr().err
    assert w.zustand()["bekannte_ids"] == [112]
    # Wiederholung des offenen Kommentars darf den bereits gesendeten nicht wiederholen.
    monkeypatch.setenv("KS_ORCA_BIN", orca.orca_bin)
    a.takt()
    assert [z["kommentar_id"] for z in orca.zeilen() if z["ergebnis"] == "gesendet"] == ["112", "111"]


def test_marke_wird_vor_abgleich_abgetrennt(zustell_welt):
    # W10.3: Abgleich entfernt; Marken-Erkennung bleibt bytegenau.
    w = zustell_welt
    text = "Stand\r\nZweite Zeile  "
    w.kommentar(text + "\n\n<!-- ks-sitzung ses-1 -->")
    assert hz.main(["ereignis"]) == 0
    assert w.zeilen()[-1]["ergebnis"] == "eigen"
    assert w.zeilen()[-1]["marke"] == "eigen" and w.gesendet() == []
    assert w.zeilen()[-1]['grund'] == 'marke'


@pytest.mark.parametrize("marke,erwartet", [("ses-1", "eigen"), ("ses-2", "fremd"), (None, "keine")])
def test_marke_feld_eigen_fremd_keine(zustell_welt, marke, erwartet):
    w = zustell_welt
    w.kommentar("Hinweis" + ("\n\n<!-- ks-sitzung %s -->" % marke if marke else ""))
    assert hz.main(["ereignis"]) == 0
    assert w.zeilen()[-1]["marke"] == erwartet
    if marke == "ses-1":
        # W10.2: Hans' Entscheid 7716575574 stellt die eigene Marke still.
        assert w.zeilen()[-1]["ergebnis"] == "eigen" and w.gesendet() == []
    else:
        assert "ks-sitzung" not in w.gesendet()[0]["--body"]


@pytest.mark.parametrize("marke", ["ses-1", "ses-2", None])
def test_marke_eigene_sitzung_still_fremde_weckt(zustell_welt, marke):
    # W10.2: Erwartung nach Hans' Entscheid 7716575574 gedreht, nicht abgeschwaecht.
    # Anders als der Schalter-Test prueft dieser den Vorgabewert ohne monkeypatch.
    w = zustell_welt
    w.kommentar("Hinweis" + ("\n\n<!-- ks-sitzung %s -->" % marke if marke else ""))
    assert hz.main(["ereignis"]) == 0
    [zeile] = w.zeilen()
    assert zeile["sitzung"] == "ses-1"  # Ziel-Sitzung der zustell_welt bestaetigen.
    if marke == "ses-1":
        assert (zeile["ergebnis"], zeile["grund"]) == ("eigen", "marke")
        assert w.gesendet() == []
    else:
        assert zeile["ergebnis"] == "gesendet" and len(w.gesendet()) == 1


def test_marke_wertung_schalter_still_wenn_an(zustell_welt, monkeypatch):
    w = zustell_welt
    monkeypatch.setattr(hz, "MARKE_EIGEN_STILL", True)
    w.kommentar("Hinweis\n\n<!-- ks-sitzung ses-1 -->")
    assert hz.main(["ereignis"]) == 0
    assert w.zeilen()[-1]["grund"] == "marke" and w.gesendet() == []
    # W10.3: die Marke stellt auch wiederholt ohne Merkzettel still.
    assert hz.main(["ereignis"]) == 0
    assert w.zeilen()[-1]["ergebnis"] == "eigen" and w.gesendet() == []


@pytest.mark.parametrize("text,erwarteter_text,marke", [
    ("A\n\n<!-- ks-sitzung ses-1 -->   ", "A", "ses-1"),
    ("<!-- ks-sitzung ses-1 -->", "", "ses-1"),
    ("A\n\n<!-- ks-sitzung: ses-1 -->", "A\n\n<!-- ks-sitzung: ses-1 -->", None),
    ("<!-- ks-sitzung ses-1 -->\nText", "<!-- ks-sitzung ses-1 -->\nText", None),
    ("A\n\n<!-- ks-sitzung ses-1 -->\n\n<!-- ks-sitzung ses-2 -->",
     "A\n\n<!-- ks-sitzung ses-1 -->", "ses-2"),
])
def test_markenformat_nur_letzte_endmarke(text, erwarteter_text, marke):
    # Fehler: Doppelpunkt-/Innenmarke wird erfunden oder mehr als eine Marke entfernt.
    assert hz.marke_abtrennen(text) == (erwarteter_text, marke)


@pytest.mark.parametrize("fall", ["leer", "maschine", "keine_sitzung", "fehler", "zeit_fehler"])
def test_marke_in_fruehen_protokollzeilen(zustell_welt, fall):
    w = zustell_welt
    text = "" if fall == "leer" else "@mergifyio rebase" if fall == "maschine" else "Hinweis"
    w.kommentar(text + "\n\n<!-- ks-sitzung ses-1 -->")
    if fall == "keine_sitzung":
        w.kommentar(text + "\n\n<!-- ks-sitzung ses-1 -->", ticket="9999")
    if fall == "fehler":
        w.agenten_datei.write_text("kaputt", encoding="utf-8")
    if fall == "zeit_fehler":
        w.mp.setenv("KS_KOMMENTAR_ZEIT", "kaputt")
    assert hz.main(["ereignis"]) == (1 if "fehler" in fall else 0)
    assert w.zeilen()[-1]["marke"] == ("eigen" if fall == "zeit_fehler" else "fremd")
    assert not w.gesendet()


def test_protokoll_lesen_ueberspringt_unlesbare_zeilen(zustell_welt, capsys):
    w = zustell_welt
    w.protokoll.parent.mkdir(exist_ok=True)
    w.protokoll.write_bytes(b'{"kommentar_id": "1"}\nkaputt\n[]\n\n\xff\n{"kommentar_id": "2"}\n{"halb":')
    assert hz._protokoll_lesen() == [{"kommentar_id": "1"}, {"kommentar_id": "2"}]
    assert "4" in capsys.readouterr().err


@pytest.mark.parametrize("vorher", [None, b"", b'{"halb":', b'{}\n', b'{}\r\n'])
def test_protokoll_schreiben_stellt_zeilenanfang_her(zustell_welt, vorher):
    w = zustell_welt
    w.protokoll.parent.mkdir(exist_ok=True)
    if vorher is not None:
        w.protokoll.write_bytes(vorher)
    hz._protokoll_schreiben({"neu": True})
    # Bestand schreibt plattformuebliches Zeilenende; geprueft wird der Zeilenanfang,
    # nicht eine Windows-fremde LF-Schreibung (keine Produktionsaenderung fuer Gruen).
    ende = os.linesep.encode("ascii")
    erwartet = (vorher or b"") + (ende if vorher and not vorher.endswith(b"\n") else b"")
    assert w.protokoll.read_bytes() == erwartet + b'{"neu": true}' + ende


def test_lage_liest_trotz_halber_zeile(zustell_welt, tmp_path, monkeypatch, capsys):
    w = zustell_welt
    gh = tmp_path / "gh_leer.py"
    gh.write_text("print('[]')\n", encoding="utf-8")
    monkeypatch.setenv("KS_GH_BIN", json.dumps([sys.executable, str(gh)]))
    w.protokoll.parent.mkdir(exist_ok=True)
    w.protokoll.write_text('{"halb":', encoding="utf-8")
    hz._protokoll_schreiben({"ergebnis": "gesendet", "ticket": "3119"})
    assert hz.main(["lage"]) == 0
    aus = capsys.readouterr()
    assert "gesendet" in aus.out and "1" in aus.err


def test_dauer_start_ohne_merkzettel_liest_protokoll_tolerant(dauer_welt, capsys):
    w = dauer_welt
    w.protokoll.write_text('{"kommentar_id": 1, "ergebnis": "gesendet"}\nkaputt\n'
                           '{"kommentar_id": 2, "ergebnis": "eigen"}\n{"halb":', encoding="utf-8")
    a = w.abfrage()
    assert a.zustand["bekannte_ids"] == [1, 2]
    assert "2" in capsys.readouterr().err


def test_trocken_trennt_marke_ab(zustell_welt, capsys):
    w = zustell_welt
    w.kommentar("Stand\n\n<!-- ks-sitzung ses-1 -->")
    assert hz.main(["trocken"]) == 0
    assert "eigen" in capsys.readouterr().out
    assert not w.gesendet() and not w.protokoll.exists()
    assert hz.main(["ereignis"]) == 0
    assert w.zeilen()[-1]["ergebnis"] == "eigen"


@pytest.mark.parametrize("quelle", ["issue_url", "html_url", "fehlt"])
def test_dauer_ticketnummer_aus_url(zustell_welt, quelle):
    import herzschlag_dauer as d
    from test_herzschlag import KOMMENTAR_ZEIT
    w = zustell_welt
    k = _kommentar(111, KOMMENTAR_ZEIT)
    k.pop("issue_url")  # html_url-Rueckfall ausdruecklich ohne primaere URL pruefen.
    if quelle == "issue_url":
        k["issue_url"] = "https://api.github.com/repos/Hans-Henschel/kalter-stern/issues/9999"
    elif quelle == "fehlt":
        k["html_url"] = "https://github.com/ohne-ticket"
        with pytest.raises(hz.HerzschlagFehler, match="Ticketnummer"):
            d.zustellen(k)
        assert not w.gesendet()
        return
    assert d.zustellen(k) is True
    assert w.zeilen()[-1]["ticket"] == ("9999" if quelle == "issue_url" else "3119")


# W9.5: Schreiber allein; Leser-Schwelle nur im Test (Bauplan: 3 x Takt).
# 0.2 s statt 10 s: V3 / Brief W9.5, Huelle in Sekunden statt Minuten pruefen.
TEST_STEMPEL_S = 0.2
# 15 s: eigene Testwahl fuer Python-Start/Atomaustausch unter Windows-Last.
STEMPEL_WARTEN_S = 15
# 0.02 s: eigene Poll-Aufloesung, ein Zehntel des verkleinerten Takts.
STEMPEL_POLL_S = 0.02
# 100 s: Brief W9.5, kuenstliche Beobachtungszeit; kein echter Schlaf.
KUENSTLICH_S = 100
# 45 s: Brief W9.5, laenger als 3 x 10 s; simulierter blockierender Abruf.
HAENGER_S = 45


class StempelUhr:
    def __init__(self, monkeypatch, ende=KUENSTLICH_S):
        self.sekunden = 0
        self.ende = ende
        self.basis = datetime.datetime(2026, 12, 10, tzinfo=datetime.timezone.utc)
        monkeypatch.setattr(hz, "_jetzt", self.jetzt)

    def jetzt(self):
        return self.basis + datetime.timedelta(seconds=self.sekunden)

    def uhr(self):
        return self.sekunden

    def schlaf(self, sekunden):
        assert sekunden > 0
        if self.sekunden + sekunden > self.ende:
            raise KeyboardInterrupt
        self.sekunden += sekunden


def test_stempel_felder_ort_und_atomare_hilfe(dauer_welt, monkeypatch):
    # Fehler: kein/falscher Stempel, fremde PID, fehlende atomare Ablagehilfe.
    w = dauer_welt
    a = w.abfrage()
    u = StempelUhr(monkeypatch, ende=0)
    namen = []
    echt = w.d.ablage_zustand.aendere

    def speichern(name, *args, **kwargs):
        namen.append(name)
        return echt(name, *args, **kwargs)

    monkeypatch.setattr(w.d.ablage_zustand, "aendere", speichern)
    monkeypatch.setattr(a, "takt", lambda: None)
    with pytest.raises(KeyboardInterrupt):
        w.d.lauf_takte(a, uhr=u.uhr, schlaf=u.schlaf)
    assert namen == ["lebenszeichen.json"]
    pfad = w.ablage / "lebenszeichen.json"
    assert json.loads(pfad.read_text()) == {"schema": 1, "eintraege": {
        "quelle": "herzschlag_dauer", "zeit": u.jetzt().isoformat(),
        "pid": os.getpid(), "letzter_kommentar_id": None}}
    assert not list(w.ablage.glob(".abl_*.tmp"))
    # Nicht hoechste Merkzettel-ID, sondern zuletzt neu ERLEDIGT; offene ID nie.
    w.kommentare = [_kommentar(9), _kommentar(2), _kommentar(3)]
    a.zustellen = lambda k: k["id"] != 3
    a.abfragen()
    assert a.letzter_kommentar_id == 2
    assert w.abfrage().letzter_kommentar_id is None  # kein Einlesen aus Merkzettel
    with pytest.raises(KeyboardInterrupt):
        w.d.lauf_takte(a, uhr=u.uhr, schlaf=u.schlaf)
    assert w.d.ablage_zustand.lies("lebenszeichen.json")["letzter_kommentar_id"] == 2


def test_stempel_takt_unabhaengig_vom_abfragetakt(dauer_welt, monkeypatch):
    # Fehler: 30-s-Schlaf verhindert 10-s-Stempel; echte Zeit wird nicht geprueft.
    w = dauer_welt
    u = StempelUhr(monkeypatch)
    stempel, abrufe = [], []
    echt = w.d.ablage_zustand.aendere

    def speichern(name, *args, **kwargs):
        if name == "lebenszeichen.json":
            stempel.append(u.uhr())
        return echt(name, *args, **kwargs)

    monkeypatch.setattr(w.d.ablage_zustand, "aendere", speichern)
    a = SimpleNamespace(letzter_kommentar_id=None, takt=lambda: abrufe.append(u.uhr()))
    with pytest.raises(KeyboardInterrupt):
        w.d.lauf_takte(a, uhr=u.uhr, schlaf=u.schlaf)
    assert stempel == list(range(0, KUENSTLICH_S + 1, 10))
    assert abrufe == [0, 30, 60, 90]


def test_stempel_altert_bei_haenger_im_abfragelauf(dauer_welt, monkeypatch):
    # Fehler: Nebenfaden / Stempeln im Abruf verdeckt Haenger; kein Nachholstoss.
    w = dauer_welt
    u = StempelUhr(monkeypatch, ende=HAENGER_S + w.d.ABFRAGE_TAKT_S)
    daten = []
    echt = w.d.ablage_zustand.aendere

    def speichern(name, funktion, **kwargs):
        if name == "lebenszeichen.json":
            daten.append(u.uhr())
        return echt(name, funktion, **kwargs)

    monkeypatch.setattr(w.d.ablage_zustand, "aendere", speichern)
    aufrufe = []

    def takt():
        aufrufe.append(u.uhr())
        if len(aufrufe) > 1:
            raise KeyboardInterrupt
        vorher = (w.ablage / "lebenszeichen.json").read_bytes()
        u.sekunden += HAENGER_S
        assert (w.ablage / "lebenszeichen.json").read_bytes() == vorher
        zeit = w.d.ablage_zustand.lies("lebenszeichen.json")["zeit"]
        assert (u.jetzt() - datetime.datetime.fromisoformat(zeit)).total_seconds() > 3 * w.d.STEMPEL_TAKT_S

    with pytest.raises(KeyboardInterrupt):
        w.d.lauf_takte(SimpleNamespace(letzter_kommentar_id=None, takt=takt),
                       uhr=u.uhr, schlaf=u.schlaf)
    assert daten == [0, 45, 55, 65, 75]
    assert aufrufe == [0, 75]  # 30 s Pause NACH abgeschlossenem Abruf


@pytest.mark.parametrize("fehler", [KeyboardInterrupt, OSError, hz.HerzschlagFehler])
def test_stempel_bleibt_nach_ende_stehen(dauer_welt, monkeypatch, fehler):
    # Fehler: Aufraeumen loescht/ueberschreibt den letzten verwertbaren Stempel.
    w = dauer_welt
    a = w.abfrage()
    monkeypatch.setattr(w.d, "Abfrager", lambda **kw: a)
    monkeypatch.setattr(a, "takt", lambda: None)
    vorher = []

    def ende(sekunden):
        vorher.append((w.ablage / "lebenszeichen.json").read_bytes())
        raise fehler("Testende")

    monkeypatch.setattr(w.d.time, "sleep", ende)
    assert w.d.main(["lauf", "--since", START]) == (0 if fehler is KeyboardInterrupt else 1)
    assert (w.ablage / "lebenszeichen.json").read_bytes() == vorher[0]


def test_stempel_schreibfehler_laut_prozess_laeuft_weiter(dauer_welt, monkeypatch, capsys):
    # Fehler: Ablagefehler stoppt Zustellung oder verschwindet ohne Warnung.
    # Echte Hilfe scheitert an os.replace; kein Fake, der selbst stderr erfindet.
    w = dauer_welt
    w.kommentare = [_kommentar(1)]
    a = w.abfrage()
    u = StempelUhr(monkeypatch, ende=70)  # 70 s: zwei Abrufe plus Erholung
    ersetzen = os.replace

    def fehler(quelle, ziel):
        if str(ziel).endswith("lebenszeichen.json") and u.uhr() < 30:
            raise PermissionError("Stempel-Testfehler")
        return ersetzen(quelle, ziel)

    monkeypatch.setattr(os, "replace", fehler)
    with pytest.raises(KeyboardInterrupt):
        w.d.lauf_takte(a, uhr=u.uhr, schlaf=u.schlaf)
    assert "Stempel-Testfehler" in capsys.readouterr().err
    assert [k["id"] for k in w.gesendet] == [1]
    assert len(w.aufrufe) == 3 and a.aussetzer == 0
    assert w.d.ablage_zustand.lies("lebenszeichen.json")["letzter_kommentar_id"] == 1
    assert not list(w.ablage.glob(".abl_*.tmp"))
    ereignisse = [z["ereignis"] for z in w.zeilen() if "stempel" in z["ereignis"]] if (w.ablage / w.d.PROTOKOLL_NAME).exists() else []
    assert ereignisse in ([], ["stempel_nicht_geschrieben", "stempel_wieder_geschrieben"])


def _warte_stempel(pfad, bedingung):
    ende = time.monotonic() + STEMPEL_WARTEN_S
    letztes = None
    while time.monotonic() < ende:
        try:
            letztes = json.loads(pfad.read_text(encoding="utf-8"))["eintraege"]
            if bedingung(letztes):
                return letztes
        except (OSError, ValueError):
            pass  # Atomarer Austausch unter Windows: bis benannter Grenze neu lesen.
        time.sleep(STEMPEL_POLL_S)
    pytest.fail("Stempel-Bedingung fehlt, letzter Wert: %r" % letztes)


def _stempel_prozess_beenden(p):
    # Runde 2 Einwand PR #4181 (venv-Startprogramm): der Schreiber kann
    # ein Kind des Popen-Prozesses sein. Gleiche Grenze wie bisher, kein Aufschub.
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"],
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=AUFRAEUM_S,
                       **verborgen_kwargs())
    else:
        p.kill()
    p.wait(timeout=AUFRAEUM_S)


@pytest.fixture(params=["direkt", "mit_zwischenstufe"])
def stempel_prozess(tmp_path, request):
    # V1-Abweichung: beide Tests teilen eine echte Prozess-Huelle; Kill braucht OS.
    skripte = Path(__file__).resolve().parents[1] / "scripts"
    treiber = tmp_path / "stempel_treiber.py"
    treiber.write_text(
        "import sys\nsys.path.insert(0, %r)\nimport herzschlag_dauer as d\n"
        "d.STEMPEL_TAKT_S = %r\nd.Abfrager.takt = lambda self: None\n"
        "raise SystemExit(d.main(['lauf', '--since', %r]))\n" %
        (str(skripte), TEST_STEMPEL_S, START), encoding="utf-8")
    env = dict(os.environ, KS_ABLAGE_ORDNER=str(tmp_path / "ablage"),
               KS_GH_BIN=json.dumps([sys.executable, "-c", "raise SystemExit('kein Abruf erlaubt')"]),
               KS_ORCA_BIN=json.dumps([sys.executable, "-c", "raise SystemExit('kein Versand erlaubt')"]))
    start = treiber
    if request.param == "mit_zwischenstufe":
        # Runde 2 Einwand PR #4181 (venv-Startprogramm): echte PID-Abweichung,
        # kein Mock. Der Starter wartet, waehrend sein Kind den Stempel erneuert.
        start = tmp_path / "stempel_startprogramm.py"
        start.write_text(
            "import subprocess, sys\n"
            "flags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0\n"
            "with subprocess.Popen([sys.executable, %r], stdin=subprocess.DEVNULL, "
            "creationflags=flags) as kind:\n"
            "    raise SystemExit(kind.wait())\n" % str(treiber), encoding="utf-8")
    with (tmp_path / "prozess.log").open("w") as log:
        p = subprocess.Popen([sys.executable, str(start)], env=env,
                             stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                             **verborgen_kwargs())
        try:
            yield p, tmp_path / "ablage" / "lebenszeichen.json"
        finally:
            if p.poll() is None:
                _stempel_prozess_beenden(p)
            else:
                p.wait(timeout=AUFRAEUM_S)


def test_stempel_frisch_im_laufenden_prozess(stempel_prozess):
    # Fehler: main schreibt oder erneuert nicht; echte 10/30 s misst der Beleg.
    p, pfad = stempel_prozess
    # Die Ablage ist je Test isoliert: auch ein Kind des Startprogramms darf
    # schreiben (Runde 2 Einwand PR #4181, venv-Startprogramm; V7-Begruendung).
    erster = _warte_stempel(pfad, lambda z: True)
    neu = _warte_stempel(pfad, lambda z: z["zeit"] != erster["zeit"])
    assert p.poll() is None
    assert 0 <= (hz._jetzt() - datetime.datetime.fromisoformat(neu["zeit"])).total_seconds() < 3 * TEST_STEMPEL_S


def test_stempel_nach_hartem_beenden_alt_ohne_wiederanlauf(stempel_prozess):
    # Fehler: zweiter Schreiber erneuert trotz Kill; Wiederanlauf ist NICHT im Test.
    p, pfad = stempel_prozess
    # Zuordnung ueber die isolierte Ablage, nicht ueber die Starter-PID
    # (Runde 2 Einwand PR #4181, venv-Startprogramm; V7-Begruendung).
    _warte_stempel(pfad, lambda z: True)
    _stempel_prozess_beenden(p)
    nach_kill = _warte_stempel(pfad, lambda z: True)
    def alt(z):
        return (hz._jetzt() - datetime.datetime.fromisoformat(z["zeit"])).total_seconds() > 3 * TEST_STEMPEL_S
    assert _warte_stempel(pfad, alt) == nach_kill
    # Nochmals eine ganze Schwelle beobachten: kein spaeterer Wiederanlauf.
    ende = time.monotonic() + 3 * TEST_STEMPEL_S
    while time.monotonic() < ende:
        assert _warte_stempel(pfad, lambda z: True) == nach_kill
        time.sleep(STEMPEL_POLL_S)
