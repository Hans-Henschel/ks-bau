"""Tests scripts/halte_tafel.py (SYS-HALTE-TAFEL-01 W-HT-2, Ticket #1866).

Kein Netz: die eine gh-Naht `halte_tafel._gh` wird durch eine Attrappe ersetzt. Die vier abgenommenen Beispiele
stehen in tests/test_halte_tafel_w_ht_2_beispiele.py (dort nicht anfassen).
"""
import importlib.util
import json
from pathlib import Path

import pytest
from _gh_kommentar_seiten import kein_eltern, seiten_gh  # #5423: alte Attrappen-Daten als REST-Seiten.

SKRIPTE = Path(__file__).resolve().parents[1] / "scripts"
TAFEL = "9000"


def _modul():
    spec = importlib.util.spec_from_file_location("halte_tafel_test", SKRIPTE / "halte_tafel.py")
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _k(text, datum="2026-11-13T10:00:00Z"):
    return {"body": text, "createdAt": datum, "author": {"login": "x"}}


class Welt:
    def __init__(self, ht):
        self.ht = ht
        self.tickets = {TAFEL: {"body": "", "comments": []}, "1844": {"body": "", "comments": []}}
        self.aufrufe = []
        self.fehler = {}                      # nr -> Grund fuer "issue view"
        self.schreib_fehler = None            # Grund fuer jeden schreibenden Aufruf

    def gh(self, args, zeit, eingabe=None):
        self.aufrufe.append((list(args), eingabe))
        if args[:2] == ["issue", "view"]:
            nr = args[2]
            if nr in self.fehler:
                return None, self.fehler[nr]
            return json.dumps(self.tickets[nr]), None
        if self.schreib_fehler:
            return None, self.schreib_fehler
        if args[:2] == ["issue", "comment"]:
            self.tickets[args[2]]["comments"].append(_k(eingabe, "2026-11-13T12:00:00Z"))
        elif args[:2] == ["issue", "edit"]:
            self.tickets[args[2]]["body"] = eingabe
        return "", None

    def schreibend(self):
        return [a for a, _ in self.aufrufe if a[:2] in (["issue", "comment"], ["issue", "edit"])]

    def lauf(self, capsys, *argv):
        rc = self.ht.main(list(argv))
        o = capsys.readouterr()
        return rc, o.out, o.err


@pytest.fixture
def welt(monkeypatch):
    ht = _modul()
    w = Welt(ht)
    monkeypatch.setenv(ht.TAFEL_ENV, TAFEL)
    monkeypatch.setattr(ht, "_gh", seiten_gh(w.gh))  # #5423: gemeinsame Seiten-Attrappe.
    return w


TABELLE = "| Schlüssel | Haltegrund | Stellung |\n|---|---|---|\n" + "".join(
    "| %s | Grund %s | an |\n" % (s, s)
    for s in ("h4", "h5", "h7", "start", "beispiele", "abschluss", "sonstig", "familien", "vertretung"))


def test_vertretung_anzeige_nicht_setzbar_nicht_wirksam(welt, capsys):
    ht = welt.ht
    assert "vertretung" in ht.SCHLUESSEL
    assert "zielkarte" in ht.FESTE_SCHLUESSEL
    assert welt.lauf(capsys, "zeigen", "1844", "vertretung")[1].strip() == "aus"
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: vertretung=an")]
    welt.tickets["1844"]["comments"] = [_k("Halte-Tafel: vertretung=aus")]
    assert welt.lauf(capsys, "zeigen", "1844", "vertretung")[1].strip() == "an"
    erg, _ = ht.wirksam(welt.tickets["1844"], welt.tickets[TAFEL])
    assert "vertretung" not in erg
    assert set(erg) == set(ht.WIRKSAME_SCHLUESSEL)
    zeit = "2026-11-14T00:00:00Z"
    assert "vertretung" not in ht._juengster_stand(welt.tickets[TAFEL]["comments"], zeit)
    with pytest.raises(ValueError, match="kein Halt-Schalter"):
        ht._stellung_zum_zeitpunkt("vertretung", zeit, [], [])
    with pytest.raises(ValueError, match="kein Halt-Schalter"):
        ht.stellung("1844", "vertretung")
    rc, _, err = welt.lauf(capsys, "setzen", "vertretung=an", "--wortlaut", "x", "--fundort", "Chat")
    assert rc == 2 and "vertretung_schalter.py" in err
    assert welt.schreibend() == []


# --- Lesen ------------------------------------------------------------------------------------------------


def _seiten_kommentar(i):
    return {"id": i, "node_id": "IC_test_%s" % i,
            "body": "Halte-Tafel: h5=aus" if i == 901 else "Notiz",
            "created_at": "2026-12-24T10:00:00Z", "html_url": "https://example.test/%s" % i,
            "user": {"login": "helfer[bot]"}}


@pytest.mark.parametrize("fall,ziel,versuche,lesbar,zeit", [
    ("einmal", "kopf", 2, True, 4),
    ("einmal", "1", 2, True, 4),
    ("einmal", "3", 2, True, 4),
    ("einmal", "3", 2, True, 3),
    ("zweimal", "3", 2, False, 4),
    ("gh_fehler", "3", 1, False, 4),
    ("frist_aufgebraucht", "3", 1, False, 1.9),
    ("frist_aufgebraucht", "3", 1, False, 2.5),
    ("frist_aufgebraucht", "3", 1, False, 2.99),
    ("zweiter_gh_fehler", "3", 2, False, 4),
])
def test_haengende_seite_wird_einmal_neu_geholt(monkeypatch, fall, ziel, versuche, lesbar, zeit):
    """#5423 / Kommentar 8027769242: eine haengende Seite frueh abbrechen und einmal neu holen."""
    from threading import BoundedSemaphore, Event, Lock, local
    from types import SimpleNamespace
    import subprocess
    import welle_merge

    ht = _modul()
    schloss = Lock()
    lokal = local()
    jetzt = 0.0
    aufrufe = {}
    freigaben = []
    andere_seite_gelesen = Event()

    def uhr():
        with schloss:
            wert = jetzt
        if getattr(lokal, "ort", None) == "2":
            andere_seite_gelesen.set()
        return wert

    class BeobachteteSperre(BoundedSemaphore):
        def release(self):
            lokal.freigaben = getattr(lokal, "freigaben", 0) + 1
            return super().release()

    def run(args, **kwargs):
        nonlocal jetzt
        assert args[1] == "api", "Kein issue-view-Rueckfall oder Schreiben"
        url = args[2]
        ort = url.split("page=")[-1] if "/comments?" in url else "kopf"
        # Seite 2 muss ihre Zeitpruefung hinter sich haben, bevor Seite 3
        # die gemeinsame Uhr bis zur Gesamtfrist vorstellt (H2: Ereignis, kein Schlafen).
        if fall in ("zweimal", "frist_aufgebraucht") and ort == ziel:
            assert andere_seite_gelesen.wait(10), "Parallele Seite 2 wurde nicht gelesen"
        with schloss:
            zeiten = aufrufe.setdefault(ort, [])
            zeiten.append(kwargs["timeout"])
            nummer = len(zeiten)
            if ort == ziel:
                freigaben.append(getattr(lokal, "freigaben", 0))
                haengt = (fall != "gh_fehler" and
                          (nummer == 1 or fall == "zweimal"))
                if haengt:
                    jetzt += kwargs["timeout"]
        if ort == ziel:
            if haengt:
                raise subprocess.TimeoutExpired(args, kwargs["timeout"])
            if fall in ("gh_fehler", "zweiter_gh_fehler"):
                return SimpleNamespace(returncode=1, stdout="", stderr="echter gh-Fehler")
        daten = ({"body": "Ticket", "comments": 201} if ort == "kopf" else
                 [_seiten_kommentar(i) for i in
                  range((int(ort) - 1) * 100 + 1, min(int(ort) * 100, 201) + 1)])
        lokal.ort = ort  # Naechster Uhr-Aufruf ist die Zeitpruefung nach der Antwort.
        return SimpleNamespace(returncode=0, stdout=json.dumps(daten), stderr="")

    monkeypatch.setattr(ht, "time", SimpleNamespace(monotonic=uhr))
    monkeypatch.setattr(ht, "_LESE_PLAETZE", BeobachteteSperre(ht.LESE_PARALLEL))
    monkeypatch.setattr(welle_merge, "_gh_befehl", lambda: ["gh-attrappe"])
    monkeypatch.setattr(ht.subprocess, "run", run)
    # Die Uhr schreitet nur im haengenden Aufruf voran, nie durch Thread-Scheduling.
    daten, grund = ht.ticket_lesen("1358", zeit=zeit)
    assert len(aufrufe[ziel]) == versuche
    # #5423: ab 3 s fair aufteilen; darunter volle Restzeit fuer genau einen Versuch.
    erste_zeit = min(2.5, zeit / 2) if zeit >= 3 else zeit
    assert aufrufe[ziel][0] == erste_zeit
    assert all(len(zeiten) == (versuche if ort == ziel else 1)
               for ort, zeiten in aufrufe.items())
    if versuche == 2:
        assert aufrufe[ziel][1] == zeit - erste_zeit  # Unveraenderte Gesamtfrist.
        assert freigaben[1] > freigaben[0], "gh-Platz muss vor Neuversuch frei sein"
    if lesbar:
        assert grund is None and daten["body"] == "Ticket"
        assert [c["id"] for c in daten["comments"]] == ["IC_test_%s" % i for i in range(1, 202)]
    else:
        assert daten is None and grund
        if fall in ("gh_fehler", "zweiter_gh_fehler"):
            assert grund == "gh endete mit Exit 1: echter gh-Fehler"
        if fall in ("zweimal", "frist_aufgebraucht"):
            assert grund == "gh ohne Antwort nach %g s" % (zeit - erste_zeit if versuche == 2 else zeit)
        stand, meldungen = ht.wirksam(None, None, grund, grund)
        assert all(stellung == "an" for stellung, _ in stand.values()) and meldungen
    assert ht._LESE_PLAETZE._value == ht.LESE_PARALLEL


@pytest.mark.parametrize("args", [["issue", "comment", "1358"], ["api", "repos/test/issues/1358"]])
def test_gh_timeout_bleibt_ohne_eigenen_neuversuch(monkeypatch, args):
    import subprocess
    import welle_merge
    ht = _modul()
    aufrufe = []

    def run(befehl, **kwargs):
        aufrufe.append(befehl)
        raise subprocess.TimeoutExpired(befehl, kwargs["timeout"])

    monkeypatch.setattr(welle_merge, "_gh_befehl", lambda: ["gh-attrappe"])
    monkeypatch.setattr(ht.subprocess, "run", run)
    assert ht._gh(args, 2.5, eingabe="Text") == (None, "gh ohne Antwort nach 2.5 s")
    assert aufrufe == [["gh-attrappe", *args]]


@pytest.mark.parametrize("fehler", [None, "uebergross", "luecke", "kurze_zwischenseite"])
def test_letzte_volle_seite_liest_weiter(monkeypatch, fehler):
    ht = _modul()
    aufrufe = []

    def gh(args, zeit, eingabe=None):
        aufrufe.append(args[1])
        if "/comments?" not in args[1]:
            return json.dumps({"body": "", "comments": 201 if fehler in ("luecke", "kurze_zwischenseite") else 100}), None
        n = int(args[1].split("page=")[-1])
        ids = (range(1, 102 if fehler == "uebergross" else 101) if n == 1
               else ([101] if n == 2 and fehler != "luecke" else []))
        if fehler == "luecke" and n == 3:
            ids = range(101, 202)  # Eine uebergrosse Seite darf eine fehlende nicht ausgleichen.
        if fehler == "kurze_zwischenseite" and n > 1:
            ids = range(101, 200) if n == 2 else range(200, 202)
        return json.dumps([_seiten_kommentar(i) for i in ids]), None

    monkeypatch.setattr(ht, "_gh", gh)
    daten, grund = ht.ticket_lesen("1358")
    if fehler:
        assert daten is None and grund
        if fehler == "kurze_zwischenseite":
            assert "kurze Seite vor letzter Seite" in grund
    else:
        assert grund is None
        assert [c["id"] for c in daten["comments"]] == ["IC_test_%s" % i for i in range(1, 102)]
        assert any(url.endswith("&page=2") for url in aufrufe)


@pytest.mark.parametrize("fall", ["kurz", "nachladen", "leerer_text", "null_text"])
def test_neuer_kommentar_waehrend_der_lesung_bleibt_lesbar(monkeypatch, fall):
    from threading import Event
    ht = _modul()
    erste = Event()
    aufrufe = []

    def gh(args, zeit, eingabe=None):
        aufrufe.append(args[1])
        if "/comments?" not in args[1]:
            assert erste.wait(5), "Seite 1 fehlt"  # Ereignis statt Scheduling-/Schlaf-Wette.
            return json.dumps({"body": "", "comments": 201 if fall == "nachladen" else 6}), None
        n = int(args[1].split("page=")[-1])
        erste.set()
        if fall == "nachladen":
            ids = range((n - 1) * 100 + 1, n * 100 + 1) if n < 3 else []
            if n == 3 and aufrufe.count(args[1]) == 2:
                ids = [201]  # Kopf ist neuer als die erste Antwort der letzten Seite.
        else:
            ids = range(1, 6)
        kommentare = [_seiten_kommentar(i) for i in ids]
        if fall in ("leerer_text", "null_text"):
            kommentare[0]["body"] = "" if fall == "leerer_text" else None
        return json.dumps(kommentare), None

    monkeypatch.setattr(ht, "_gh", gh)
    daten, grund = ht.ticket_lesen("1358")
    assert grund is None
    assert len(daten["comments"]) == (201 if fall == "nachladen" else 5)
    if fall == "nachladen":
        assert sum(url.endswith("&page=3") for url in aufrufe) == 2
    if fall in ("leerer_text", "null_text"):
        streng, grund = ht._kommentare_lesen("1358")
        assert streng is None and "body" in grund
    # #5423: kleiner Kommentar-Sammler braucht wieder genau einen gh-Aufruf.
    if fall == "kurz":
        aufrufe.clear()
        kommentare, grund = ht._kommentare_lesen("1358")
        assert grund is None and len(kommentare) == 5
        assert len(aufrufe) == 1
        assert kommentare[0]["id"] == "1"


def test_sammel_lesung_teilt_die_prozessgrenze(monkeypatch):
    import concurrent.futures
    import threading
    from threading import Barrier, Event, Lock, local
    echter_pool = concurrent.futures.ThreadPoolExecutor
    echte_sperre = threading.BoundedSemaphore
    lokal = local()
    freigabe = Event()
    schloss = Lock()
    kopf_start = Barrier(8)
    erste_start = Barrier(8)
    aktiv = maximum = gestartet = 0

    # V4: Nur Dispatch/Wartepunkte beobachten. Echte Semaphore und echte Leser laufen.
    # Jeder submit wartet auf den gh-Eintritt ODER den Versuch, dessen Platz zu erhalten.
    # Damit sind vor Freigabe alle 8*10 Folgeseiten angekommen, ohne Schlafzeiten.
    class BeobachteteSperre(echte_sperre):
        def acquire(self, *args, **kwargs):
            if getattr(lokal, "angekommen", None) is not None:
                lokal.angekommen.set()
            return super().acquire(*args, **kwargs)

        __enter__ = acquire

    class BeobachteterPool(echter_pool):
        def submit(self, fn, *args, **kwargs):
            nonlocal gestartet
            folge = bool(args and isinstance(args[0], str) and "/comments?" in args[0]
                         and not args[0].endswith("&page=1"))
            angekommen = Event()

            def lauf():
                lokal.angekommen = angekommen if folge else None
                return fn(*args, **kwargs)

            future = super().submit(lauf)
            if folge:
                assert angekommen.wait(5), "Folgeseite weder gestartet noch an Prozess-Sperre"
                with schloss:
                    gestartet += 1
                    if gestartet == 80:
                        freigabe.set()
            return future

    monkeypatch.setattr(threading, "BoundedSemaphore", BeobachteteSperre)
    ht = _modul()
    monkeypatch.setattr(concurrent.futures, "ThreadPoolExecutor", BeobachteterPool)

    def gh(args, zeit, eingabe=None):
        nonlocal aktiv, maximum
        if "/comments?" not in args[1]:
            kopf_start.wait(5)
            return json.dumps({"body": "", "comments": 1001}), None
        n = int(args[1].split("page=")[-1])
        if n == 1:
            erste_start.wait(5)
        else:
            with schloss:
                aktiv += 1
                maximum = max(maximum, aktiv)
            lokal.angekommen.set()
            try:
                assert freigabe.wait(5), "Sammel-Dispatch nicht vollstaendig"
            finally:
                with schloss:
                    aktiv -= 1
        return json.dumps([_seiten_kommentar(i) for i in range((n - 1) * 100 + 1,
                                                             min(n * 100, 1001) + 1)]), None

    monkeypatch.setattr(ht, "_gh", gh)
    daten = ht._parallel_lesen([str(n) for n in range(8)])
    assert all(grund is None and len(kommentare) == 1001 for kommentare, grund in daten.values())
    assert gestartet == 80
    assert 1 < maximum <= ht.LESE_PARALLEL


def test_viele_kommentare_alle_seiten_gelesen(monkeypatch):
    from threading import Barrier, Lock
    ht = _modul()
    start = Barrier(2)
    schloss = Lock()
    aktiv = maximum = 0
    aufrufe = []

    def gh(args, zeit, eingabe=None):
        nonlocal aktiv, maximum
        if args[0] != "api":  # Altstand liefert nur die erste Seite: Verhaltens-RED, kein Importfehler.
            return json.dumps({"body": None, "comments": [_k("Notiz")]}), None
        with schloss:
            aktiv += 1
            maximum = max(maximum, aktiv)
            aufrufe.append(args[1])
        try:
            if "page=" not in args[1] or "page=1" == args[1].split("&")[-1]:
                start.wait(timeout=5)  # Deckel nur fuer defekte Synchronisation der Attrappe, kein Netz.
            if "/comments?" not in args[1]:
                return json.dumps({"body": None, "comments": 904}), None
            seite = int(args[1].split("page=")[-1])
            return json.dumps([_seiten_kommentar(i) for i in range((seite - 1) * 100 + 1,
                                                                 min(seite * 100, 904) + 1)]), None
        finally:
            with schloss:
                aktiv -= 1
    monkeypatch.setattr(ht, "_gh", gh)
    daten, grund = ht.ticket_lesen("1358")
    assert grund is None
    assert len(daten["comments"]) == 904
    assert [c["id"] for c in daten["comments"]] == ["IC_test_%s" % i for i in range(1, 905)]
    assert ht.journal_lesen(daten["comments"])[0]["h5"] == "aus"
    assert daten["body"] is None and daten["comments"][0]["author"] == {"login": "helfer"}
    # #5423: echte Gleichzeitigkeit und Obergrenze, keine feste Worker-/Wellenzahl.
    assert 1 < maximum <= ht.LESE_PARALLEL
    assert len(aufrufe) == len(set(aufrufe)) == 11


@pytest.mark.parametrize("fehler", ["fehlt", "doppelt", "kaputt", "pflichtfeld", "anzahl_bool",
                                    "anzahl_negativ", "anzahl_text"])
def test_unvollstaendige_seiten_sind_unlesbar(monkeypatch, fehler):
    ht = _modul()

    def gh(args, zeit, eingabe=None):
        if args[0] != "api":
            return json.dumps({"body": "", "comments": [_k("Halte-Tafel: h5=aus")]}), None
        if "/comments?" not in args[1]:
            anzahl = {"anzahl_bool": True, "anzahl_negativ": -1, "anzahl_text": "101"}.get(fehler, 101)
            return json.dumps({"body": "", "comments": anzahl}), None
        seite = int(args[1].split("page=")[-1])
        if seite == 1:
            return json.dumps([_seiten_kommentar(i) for i in range(1, 101)]), None
        if fehler == "kaputt":
            return None, "Seite kaputt"
        if fehler == "fehlt":
            return "[]", None
        c = _seiten_kommentar(1 if fehler == "doppelt" else 101)
        if fehler == "pflichtfeld":
            del c["body"]
        return json.dumps([c]), None
    monkeypatch.setattr(ht, "_gh", gh)
    daten, grund = ht.ticket_lesen("1358")
    assert daten is None and grund


@pytest.mark.parametrize("zuerst", ["kopf", "seite"])
def test_eine_zeitgrenze_fuer_alle_seiten(monkeypatch, zuerst):
    from threading import Barrier, Event, Lock
    ht = _modul()
    jetzt = [0.0]
    zeiten = []
    urls = []
    schloss = Lock()
    start = Barrier(2)
    fertig = Event()
    monkeypatch.setattr(ht, "time", type("Uhr", (), {"monotonic": lambda: jetzt[0]}))

    def gh(args, zeit, eingabe=None):
        with schloss:
            zeiten.append(zeit)
            urls.append(args[1])
        start.wait(5)  # Beide duerfen ihre Restzeit gleichzeitig gelesen haben.
        art = "seite" if "/comments?" in args[1] else "kopf"
        if art != zuerst:
            assert fertig.wait(5), "Erste Antwort fehlt"
        with schloss:
            jetzt[0] += 5
        if art == zuerst:
            fertig.set()
        if art == "kopf":
            return json.dumps({"body": "", "comments": 201}), None
        assert args[1].endswith("&page=1"), "Keine Folgeseite nach verbrauchter Gesamtfrist"
        return json.dumps([_seiten_kommentar(i) for i in range(1, 101)]), None

    monkeypatch.setattr(ht, "_gh", gh)
    daten, grund = ht.ticket_lesen("1358", zeit=8)
    assert daten is None and "Zeitgrenze" in grund
    # #5423/V7: min(zeiten)<8 war eine Scheduling-Wette, keine Restzeit-Zusicherung.
    # Beide ersten Aufrufe duerfen 8 erhalten; danach ist die gemeinsame Frist vorbei.
    assert len(zeiten) == 2 and max(zeiten) <= 8
    assert sum("/comments?" in url for url in urls) == 1

    # Gegenprobe fuer volle Einzel-Fristen: nach 2 s Vorarbeit bleiben nur 6 s,
    # unabhaengig davon, welcher Worker zuerst startet.
    lesungen = iter([0.0])
    monkeypatch.setattr(ht, "time", type("Uhr", (), {"monotonic": lambda: next(lesungen, 2.0)}))
    restzeiten = []

    def kurz(args, zeit, eingabe=None):
        restzeiten.append(zeit)
        return ("[]" if "/comments?" in args[1] else '{"body":"","comments":0}'), None

    monkeypatch.setattr(ht, "_gh", kurz)
    daten, grund = ht.ticket_lesen("1358", zeit=8)
    assert grund is None and daten["comments"] == []
    assert len(restzeiten) == 2 and all(0 < t <= 6 for t in restzeiten)


@pytest.mark.parametrize("fehler", ["gh", "daten"])
def test_erster_echter_fehler_bleibt_der_grund(monkeypatch, fehler):
    from concurrent.futures import Future
    import concurrent.futures
    ht = _modul()
    aufrufe = []

    # V4: Nur den Executor-Ablauf steuern, nicht lesen()/Fehlerschutz ersetzen.
    # Seite 3 beendet sich vor dem Start von Seite 2; keine Schlaf-/Scheduling-Wette.
    class GesteuerterPool:
        def __init__(self, max_workers):
            self.frueher = None

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        @staticmethod
        def ausfuehren(future, fn, args):
            try:
                future.set_result(fn(*args))
            except ValueError as exc:
                future.set_exception(exc)

        def submit(self, fn, *args):
            future = Future()
            if args[0].endswith("&page=2"):
                self.frueher = (future, fn, args)
            else:
                self.ausfuehren(future, fn, args)
                if args[0].endswith("&page=3"):
                    self.ausfuehren(*self.frueher)
            return future

    def gh(args, zeit, eingabe=None):
        aufrufe.append(args[1])
        if "/comments?" not in args[1]:
            return json.dumps({"body": "", "comments": 201}), None
        nummer = int(args[1].split("page=")[-1])
        if nummer == 3:
            if fehler == "gh":
                return None, "gh endete mit Exit 1: Seite 3 nicht erreichbar"
            return "{}", None
        assert nummer == 1, "Abgebrochene Seite 2 darf gh nicht starten"
        return json.dumps([_seiten_kommentar(i) for i in range(1, 101)]), None

    monkeypatch.setattr(concurrent.futures, "ThreadPoolExecutor", GesteuerterPool)
    monkeypatch.setattr(ht, "_gh", gh)
    daten, grund = ht.ticket_lesen("1358")
    assert daten is None
    erwartet = ("gh endete mit Exit 1: Seite 3 nicht erreichbar" if fehler == "gh"
                else "Antwort von gh nicht lesbar: Kommentarseite ist keine Liste")
    assert grund == erwartet
    assert len(aufrufe) == 3


def test_mehrere_paare_in_einer_zeile_leerzeichen_und_komma(welt, capsys):
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: h4=semi, h5=aus start=semi")]
    rc, out, _ = welt.lauf(capsys, "zeigen", "1844")
    assert rc == 0
    assert "h4: semi (Tafel)" in out and "h5: aus (Tafel)" in out and "start: semi (Tafel)" in out
    assert "h7: an (Grundstellung)" in out


def test_juengste_zeile_gilt_je_schluessel(welt, capsys):
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: h5=aus", "2026-11-12T10:00:00Z"),
                                       _k("Halte-Tafel: h5=semi", "2026-11-13T10:00:00Z"),
                                       _k("Halte-Tafel: h4=aus", "2026-11-11T10:00:00Z")]
    assert welt.lauf(capsys, "zeigen", "1844", "h5")[1].strip() == "semi"
    assert welt.lauf(capsys, "zeigen", "1844", "h4")[1].strip() == "aus"


def test_juengste_gilt_auch_bei_vertauschter_listenreihenfolge(welt, capsys):
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: h5=semi", "2026-11-13T10:00:00Z"),
                                       _k("Halte-Tafel: h5=aus", "2026-11-12T10:00:00Z")]
    assert welt.lauf(capsys, "zeigen", "1844", "h5")[1].strip() == "semi"


def test_nur_die_erste_zeile_zaehlt(welt, capsys):
    welt.tickets[TAFEL]["comments"] = [
        _k("Das Beispiel lautet\nHalte-Tafel: h5=aus"),
        _k("Notiz: Halte-Tafel: h5=aus"),
        _k("Halte-Tafel: h7=semi\nWortlaut Hans: „Halte-Tafel: h7=aus“\nFundort: Chat")]
    assert welt.lauf(capsys, "zeigen", "1844", "h5")[1].strip() == "an"
    assert welt.lauf(capsys, "zeigen", "1844", "h7")[1].strip() == "semi"


@pytest.mark.parametrize("text", ["\nHalte-Tafel: h5=aus", "\r\n\r\nHalte-Tafel: h5=aus"])
@pytest.mark.parametrize("ort", ["tafel", "ticket"])
def test_fuehrende_leerzeile_macht_kommentar_ungueltig(welt, capsys, text, ort):
    nr = TAFEL if ort == "tafel" else "1844"
    welt.tickets[nr]["comments"] = [_k(text)]
    assert welt.lauf(capsys, "zeigen", "1844", "h5")[1].strip() == "an"


@pytest.mark.parametrize("ort", ["tafel", "ticket"])
def test_einrueckung_der_ersten_zeile_macht_kommentar_ungueltig(welt, capsys, ort):
    nr = TAFEL if ort == "tafel" else "1844"
    welt.tickets[nr]["comments"] = [_k("  Halte-Tafel: h5=aus\nWeiterer Text")]
    assert welt.lauf(capsys, "zeigen", "1844", "h5")[1].strip() == "an"


def test_leerraum_am_zeilenende_ist_erlaubt(welt, capsys):
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: h5=aus   \nWeiterer Text")]
    assert welt.lauf(capsys, "zeigen", "1844", "h5")[1].strip() == "aus"


def test_ungueltige_werte_und_schluessel_werden_ignoriert_und_gemeldet(welt, capsys):
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: h5=ausgeschaltet h2=aus gibtsnicht=an h4=semi h7")]
    rc, out, err = welt.lauf(capsys, "zeigen", "1844")
    assert rc == 0
    assert "h5: an (Grundstellung)" in out and "h4: semi (Tafel)" in out
    for wort in ("h5=ausgeschaltet", "h2=aus", "gibtsnicht=an", "h7"):
        assert wort in err
    # B2/S1: sieben Halte bleiben gleich; achte Zeile ist reine Anzeige (Grund aus).
    assert "aus" not in [z.split(": ")[1].split(" ")[0] for z in out.splitlines()[:-1]]
    assert out.splitlines()[-1] == "vertretung: aus (Anzeige, nicht wirksam)"


def test_ticket_vor_tafel_vor_grundstellung(welt, capsys):
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: h5=semi h7=aus")]
    welt.tickets["1844"]["comments"] = [_k("Halte-Tafel: h5=aus")]
    out = welt.lauf(capsys, "zeigen", "1844")[1]
    assert "h5: aus (Ticket)" in out and "h7: aus (Tafel)" in out and "h4: an (Grundstellung)" in out


def test_tafel_nicht_lesbar_alle_an_exit_0_mit_grund(welt, capsys):
    welt.fehler[TAFEL] = "gh ohne Antwort nach 8 s"
    welt.tickets["1844"]["comments"] = [_k("Halte-Tafel: h5=aus")]
    rc, out, err = welt.lauf(capsys, "zeigen", "1844")
    assert rc == 0 and "Tafel nicht lesbar, alle an (gh ohne Antwort nach 8 s)" in err
    # B2/S1: Anzeige aus ist kein Halt; alle sieben echten Halte bleiben an.
    assert all(z.split(": ")[1].startswith("an ") for z in out.splitlines()[:-1]) and len(out.splitlines()) == 9
    assert out.splitlines()[-1] == "vertretung: aus (Anzeige, nicht wirksam)"


def test_tafel_antwort_unlesbar_ist_nicht_lesbar(welt, monkeypatch, capsys):
    monkeypatch.setattr(welt.ht, "_gh", lambda a, z, eingabe=None: ("{kaputt", None))
    rc, out, err = welt.lauf(capsys, "zeigen", "1844", "h5")
    assert rc == 0 and out.strip() == "an" and "Tafel nicht lesbar, alle an" in err


NICHT_OBJEKT = ["null", "[]", '"x"', "42"]


@pytest.mark.parametrize("antwort", NICHT_OBJEKT)
def test_tafel_antwort_kein_objekt_ist_nicht_lesbar(welt, monkeypatch, capsys, antwort):
    monkeypatch.setattr(welt.ht, "_gh", lambda a, z, eingabe=None: (antwort, None))
    rc, out, err = welt.lauf(capsys, "zeigen", "1844")
    assert rc == 0 and "Tafel nicht lesbar, alle an" in err
    # B2/S1: die neue Anzeige aendert keinen der sieben Halte.
    assert len(out.splitlines()) == 9 and all(z.split(": ")[1].startswith("an ") for z in out.splitlines()[:-1])
    assert out.splitlines()[-1] == "vertretung: aus (Anzeige, nicht wirksam)"


@pytest.mark.parametrize("antwort", NICHT_OBJEKT)
def test_ticket_antwort_kein_objekt_ist_nicht_lesbar(welt, monkeypatch, capsys, antwort):
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: h5=semi")]
    echt = welt.gh
    monkeypatch.setattr(welt.ht, "_gh", seiten_gh(lambda a, z, eingabe=None:
                        (antwort, None) if a[:3] == ["issue", "view", "1844"] else echt(a, z, eingabe)))  # #5423
    rc, out, err = welt.lauf(capsys, "zeigen", "1844", "h5")
    assert rc == 0 and out.strip() == "an" and "Ticket nicht lesbar, alle an" in err


@pytest.mark.parametrize("daten", [{"body": ""}, {"body": "", "comments": None}, {"body": "", "comments": "x"}])
def test_antwort_ohne_comments_liste_ist_nicht_lesbar(welt, monkeypatch, daten):
    monkeypatch.setattr(welt.ht, "_gh", seiten_gh(lambda a, z, eingabe=None: (json.dumps(daten), None)))  # #5423
    d, grund = welt.ht.ticket_lesen("1844")
    assert d is None and grund.startswith("Antwort von gh nicht lesbar")


def test_leere_comments_liste_bleibt_gueltig(welt, monkeypatch):
    monkeypatch.setattr(welt.ht, "_gh", seiten_gh(lambda a, z, eingabe=None: (json.dumps({"body": "", "comments": []}), None)))  # #5423
    d, grund = welt.ht.ticket_lesen("1844")
    assert grund is None and d["comments"] == []


@pytest.mark.parametrize("daten", [{"body": 5, "comments": []}, {"body": "", "comments": [{"body": 5}]}])
def test_text_kein_string_ist_nicht_lesbar(welt, monkeypatch, daten):
    monkeypatch.setattr(welt.ht, "_gh", seiten_gh(lambda a, z, eingabe=None: (json.dumps(daten), None)))  # #5423
    d, grund = welt.ht.ticket_lesen("1844")
    assert d is None and "nicht lesbar" in grund


def test_setzen_global_tabelle_antwort_kein_objekt_exit_1(welt, monkeypatch, capsys):
    echt = welt.gh

    def gh(a, z, eingabe=None):
        if a[:2] == ["issue", "view"]:
            return "[]", None
        return echt(a, z, eingabe)
    monkeypatch.setattr(welt.ht, "_gh", seiten_gh(gh))  # #5423: Fehler weiter an der Lesenaht.
    rc, _, err = welt.lauf(capsys, "setzen", "h5=aus", "--wortlaut", "x", "--fundort", "Chat")
    assert rc == 1 and "Tabelle im Ticket-Text" in err and "nicht lesbar" in err


def test_ticket_nicht_lesbar_alle_an_auch_gegen_globales_aus(welt, capsys):
    welt.fehler["1844"] = "kaputt"
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: h5=aus h4=semi")]
    rc, out, err = welt.lauf(capsys, "zeigen", "1844")
    assert rc == 0 and "Ticket nicht lesbar, alle an (kaputt)" in err
    # B2/S1: alle sieben Halte unveraendert an, zusaetzlich globale Anzeige.
    assert len(out.splitlines()) == 9 and all(z.endswith(": an (Grundstellung)")
                                              for z in out.splitlines()[:-1])
    assert out.splitlines()[-1] == "vertretung: aus (Anzeige, nicht wirksam)"


def test_unbekannter_schluessel_und_h2_exit_2(welt, capsys):
    for s in ("gibtsnicht", "h2", "2"):
        rc, out, err = welt.lauf(capsys, "zeigen", "1844", s)
        assert rc == 2 and out == "" and err
    assert welt.aufrufe == []


def test_nummer_mit_raute_und_unsinn(welt, capsys):
    assert welt.lauf(capsys, "zeigen", "#1844", "h5")[0] == 0
    assert welt.lauf(capsys, "zeigen", "abc")[0] == 2


def test_tafel_zeile_fuer_wieder_formen(welt):
    ht = welt.ht
    leer = {"body": "", "comments": []}
    erg, m = ht.wirksam(leer, leer)
    assert ht.tafel_zeile(erg, m, leer, None) == "Halte-Tafel: alle an"
    tafel = {"body": "", "comments": [_k("Halte-Tafel: h5=semi")]}
    ticket = {"body": "", "comments": [_k("Halte-Tafel: start=aus")]}
    erg, m = ht.wirksam(ticket, tafel)
    zeile = ht.tafel_zeile(erg, m, tafel, None)
    assert zeile.startswith("Halte-Tafel: an: h4, h7") and "semi: h5" in zeile and "aus: start (Ticket)" in zeile
    erg, m = ht.wirksam(None, None, None, "gh weg")
    assert ht.tafel_zeile(erg, m, None, "gh weg") == "Halte-Tafel: nicht lesbar, alle an (gh weg)"


# --- Schreiben --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("argv", [
    ("setzen", "h2=aus", "--wortlaut", "x", "--fundort", "Chat"),
    ("setzen", "2=aus", "--wortlaut", "x", "--fundort", "Chat"),
    ("setzen", "gibtsnicht=aus", "--wortlaut", "x", "--fundort", "Chat"),
    ("setzen", "h5=vielleicht", "--wortlaut", "x", "--fundort", "Chat"),
    ("setzen", "h5", "--wortlaut", "x", "--fundort", "Chat"),
    ("setzen", "h5=aus", "--fundort", "Chat"),
    ("setzen", "h5=aus", "--wortlaut", "   ", "--fundort", "Chat"),
    ("setzen", "h5=aus", "--wortlaut", "x"),
    ("setzen", "h5=aus", "--wortlaut", "x", "--fundort", "irgendwo"),
    ("setzen", "h5=aus", "--wortlaut", "x", "--fundort", "http://github.com/x"),
    ("setzen", "h5=aus", "--wortlaut", "x", "--fundort", "https://github.com/Hans-Henschel/kalter-stern"),
    ("setzen", "h5=aus", "--wortlaut", "x", "--fundort", "https://github.com/Hans-Henschel/kalter-stern/issues/1844"),
    ("setzen", "h5=aus", "--wortlaut", "x", "--fundort",
     "https://github.com/Hans-Henschel/kalter-stern/issues/abc#issuecomment-1"),
    ("setzen", "h5=aus", "--wortlaut", "x", "--fundort", "Chat", "--ticket", "abc"),
])
def test_setzen_formfehler_exit_2_und_schreibt_nichts(welt, capsys, argv):
    rc, _, err = welt.lauf(capsys, *argv)
    assert rc == 2 and "Nichts geschrieben" in err
    assert welt.aufrufe == []


def test_setzen_dry_run_gibt_nur_aus(welt, capsys):
    rc, out, _ = welt.lauf(capsys, "setzen", "h5=semi", "--wortlaut", "Mach h5 semi", "--fundort", "Chat", "--dry-run")
    assert rc == 0 and welt.aufrufe == []
    assert "Halte-Tafel: h5=semi\nWortlaut Hans: „Mach h5 semi“\nFundort: Chat" in out


@pytest.mark.parametrize("sorte", ["issues", "pull"])
def test_setzen_kommentar_link_als_fundort_gueltig(welt, capsys, sorte):
    link = "https://github.com/Hans-Henschel/kalter-stern/%s/1844#issuecomment-4242" % sorte
    rc, out, _ = welt.lauf(capsys, "setzen", "h5=aus", "--wortlaut", "x", "--fundort", link, "--dry-run")
    assert rc == 0 and welt.aufrufe == [] and "Fundort: " + link in out


def test_setzen_ticket_schreibt_nur_kommentar_am_ticket(welt, capsys):
    rc, out, _ = welt.lauf(capsys, "setzen", "--ticket", "1844", "h5=aus", "--wortlaut", "nur hier aus",
                           "--fundort", "https://github.com/Hans-Henschel/kalter-stern/issues/1844#issuecomment-1")
    assert rc == 0
    assert [a[:3] for a in welt.schreibend()] == [["issue", "comment", "1844"]]
    text = welt.tickets["1844"]["comments"][0]["body"]
    assert text.splitlines()[0] == "Halte-Tafel: h5=aus" and "Wortlaut Hans: „nur hier aus“" in text
    assert welt.lauf(capsys, "zeigen", "1844", "h5")[1].strip() == "aus"
    welt.tickets["1845"] = {"body": "", "comments": []}
    assert welt.lauf(capsys, "zeigen", "1845", "h5")[1].strip() == "an"


def test_setzen_global_kommentar_und_tabelle_nachgezogen(welt, capsys):
    welt.tickets[TAFEL]["body"] = TABELLE
    rc, out, err = welt.lauf(capsys, "setzen", "h5=semi", "--wortlaut", "h5 auf semi", "--fundort", "Task")
    assert rc == 0, err
    assert [a[:3] for a in welt.schreibend()] == [["issue", "comment", TAFEL], ["issue", "edit", TAFEL]]
    body = welt.tickets[TAFEL]["body"]
    assert "| h5 | Grund h5 | semi |" in body and "| h4 | Grund h4 | an |" in body
    assert welt.lauf(capsys, "zeigen", "1844", "h5")[1].strip() == "semi"
    # zweite Umstellung zurueck auf an: Tabelle folgt dem Journal
    assert welt.lauf(capsys, "setzen", "h5=an", "--wortlaut", "zurueck", "--fundort", "chat")[0] == 0
    assert "| h5 | Grund h5 | an |" in welt.tickets[TAFEL]["body"]


def test_setzen_global_ohne_tabellenzeile_meldet_exit_1(welt, capsys):
    welt.tickets[TAFEL]["body"] = "keine Tabelle"
    rc, _, err = welt.lauf(capsys, "setzen", "h5=semi", "--wortlaut", "x", "--fundort", "Chat")
    assert rc == 1 and "Tabelle" in err
    assert [a[:2] for a in welt.schreibend()] == [["issue", "comment"]]


def test_setzen_gh_fehler_beim_kommentar_exit_1(welt, capsys):
    welt.schreib_fehler = "gh weg"
    rc, _, err = welt.lauf(capsys, "setzen", "--ticket", "1844", "h5=aus", "--wortlaut", "x", "--fundort", "Chat")
    assert rc == 1 and "gh weg" in err


# E1 #5574: main() mit gh-Attrappe; kein echter Handgriff-Aufruf.
def _e1(welt, capsys, *nachweis, handgriff="Programm installieren", warum="Rechner verweigert es"):
    try:
        return welt.lauf(capsys, "handgriff", "--ticket", "1844", "--handgriff", handgriff,
                         "--vorbereitet", "Befehl bereit", "--warum", warum, *nachweis)
    except SystemExit as exc:
        o = capsys.readouterr()
        return exc.code, o.out, o.err


@pytest.mark.parametrize("nachweis,text", [
    (("--versuch", "x", "--fehler", "y", "--fester-halt", "zugang"), "Nur ein Nachweis:"),
    (("--versuch", "x"), "--versuch und --fehler gehören zusammen; es fehlt --fehler."),
    (("--fehler", "y"), "--versuch und --fehler gehören zusammen; es fehlt --versuch."),
    (("--versuch", " ", "--fehler", "y"), "es fehlt --versuch."),
    (("--fester-halt", "admin"), "--fester-halt kennt nur loeschung, nachricht, zugang, geld, geraet, urteil."),
    (("--versuch", "Probe", "--fehler", "".join(("https://nutzer:", "geheim123", "@host/repo.git"))),
     "Feld Fehlermeldung enthält vermutlich einen Zugangsschlüssel."),
    (("--versuch", "".join(("Authorization: Bearer ", "erfunden123")), "--fehler", "Zugriff verweigert"),
     "Feld Versuch enthält vermutlich einen Zugangsschlüssel."),
    *[(("--versuch", "Probe", "--fehler", "".join(teile)),
       "Feld Fehlermeldung enthält vermutlich einen Zugangsschlüssel.")
      for teile in [
          ("Authorization: Bearer ", "abc123"), ("Authorization: Basic ", "aGFuczpnZWhlaW0="),
          ("https://n:", "geheim1", "@h/r.git"), ("https://n:", "%40geheim1", "@h/r.git"),
          ("curl -u hans:", "geheim123", " https://h"), ("curl -uhans:", "geheim123", " h"),
          ("curl --user hans:", "geheim123", " h"), ("tool login --password ", "geheim123"),
          ("--token=", "abc"), ("PASSWORD=", "x1"), ("GH_TOKEN=", "abc"), ("x --api-key ", "k"),
          ("X-Api-Key: ", "abcdef12"),
      ]],
    *[(("--versuch", "Probe", "--fehler", meldung), None)
      for meldung in [
          "Authorization: Bearer <geschwärzt>", "https://n:<geschwärzt>@h/r.git",
          "postgres://n:<geschwärzt>@h/db", "OPENAI_API_KEY=<geschwärzt>",
          'OPENAI_API_KEY="<geschwärzt>"',
          "invalid bearer token provided", "curl -u hans:<geschwärzt> h",
          "git push -u origin main:main", "docker run -u 1000:1000 x", "docker run --user 1000:1000 x",
          "--password <geschwärzt>", "--token $TOKEN", "GH_TOKEN=%X%", "token: invalid",
          "Zugriff verweigert", "https://h:8080/a@b", "C:/ks/token.txt fehlt", "ssh://git@host/r",
          "--token --json", "password authentication failed", "GET https://h/p?x=1",
          "basic auth failed", "python -u skript.py", "sort -u datei",
      ]],
    *[(("--versuch", "Probe", "--fehler", "Zugriff verweigert", schalter,
        "".join(("gh", "p_", "a" * 36))),
       "Feld %s enthält vermutlich einen Zugangsschlüssel." % feld)
      for schalter, feld in (("--handgriff", "Handgriff"), ("--vorbereitet", "Vorbereitet"),
                             ("--warum", "Warum nur Hans"), ("--versuch", "Versuch"),
                             ("--fehler", "Fehlermeldung"), ("--nach-ja", "Nach Ja"))],
])
def test_handgriff_nachweis_form(welt, capsys, nachweis, text):
    # Meldungen mit führendem Bindestrich als ein Argument an argparse geben.
    argumente = list(nachweis)
    if len(argumente) == 4 and argumente[2] == "--fehler":
        argumente[2:] = ["--fehler=" + argumente[3]]
    rc, out, err = _e1(welt, capsys, *argumente)
    if text is None:
        assert rc == 0, err
        assert "Fehlermeldung: " + nachweis[-1] in welt.tickets["1844"]["comments"][-1]["body"]
        return
    assert rc == 2 and text in err, err
    assert welt.aufrufe == []
    if "Zugangsschlüssel" in text:
        feld = text.split("Feld ", 1)[1].split(" enthält", 1)[0]
        assert err == ('FEHLER: Feld %s enthält vermutlich einen Zugangsschlüssel. '
                       'Ersetze ihn durch <geschwärzt> und rufe erneut auf.\nNichts geschrieben.\n' % feld)
        assert out == ""
        if nachweis[-1].startswith("https://nutzer:"):
            # Der Meldung folgen: nur den Schlüssel in der URL schwärzen.
            bereinigt = list(nachweis)
            bereinigt[-1] = bereinigt[-1].replace("geheim123", "<geschwärzt>")
            rc, _, err = _e1(welt, capsys, *bereinigt)
            assert rc == 0, err
            assert "Fehlermeldung: " + bereinigt[-1] in welt.tickets["1844"]["comments"][-1]["body"]


@pytest.mark.parametrize("halt,anzeige", [(None, None), ("loeschung", "Löschung"),
    ("nachricht", "Nachricht nach außen"), ("zugang", "Zugangsdaten/Anmeldung"),
    ("geld", "Geld/Lizenz"), ("geraet", "am Gerät"), ("urteil", "eigenes Urteil")])
def test_handgriff_versuch_und_fester_halt_im_kommentar(welt, capsys, halt, anzeige):
    nachweis = (("--fester-halt", halt) if halt else
                ("--versuch", "winget\ninstall X", "--fehler", "Zugriff\nverweigert"))
    rc, out, err = _e1(welt, capsys, *nachweis, handgriff="Konto anmelden")
    assert rc == 0, err
    text = welt.tickets["1844"]["comments"][0]["body"]
    if halt:
        assert "Fester Halt: " + anzeige in text
        assert "Hinweis:" not in out
    else:
        assert "Versuch: winget install X\nFehlermeldung: Zugriff verweigert" in text
    assert text.index("Warum nur Hans:") < text.index("Fester Halt:" if halt else "Versuch:")


@pytest.mark.parametrize("halt", ["zugang", "geld", "nachricht", "urteil", "geraet", "loeschung"])
@pytest.mark.parametrize("handgriff,getrennt", [
    ("Programm herunterladen, installieren und anmelden", True), ("INSTALLIERE X", True),
    ("Lade das Paket herunter", True), ("npm install X", True), ("pip install X", True),
    ("winget install X", True), ("choco install X", True), ("scoop install X", True),
    ("Paket downloaden", True), ("installiertes Programm anmelden", False),
    ("nach der Installation anmelden", False),
    ("UAC-Abfrage von winget install X bestätigen", True),
    ("Löschen von _runtime/npm-install.log freigeben", True),
])
def test_handgriff_installation_mit_festem_halt_getrennt(welt, capsys, halt, handgriff, getrennt):
    getrennt = getrennt and halt in ("zugang", "geld", "nachricht", "urteil")
    rc, _, err = _e1(welt, capsys, "--fester-halt", halt, handgriff=handgriff)
    assert rc == (2 if getrennt else 0), err
    if getrennt:
        assert "Trenne: installiere selbst" in err and welt.aufrufe == []
    welt.aufrufe.clear()
    rc, _, err = _e1(welt, capsys, "--versuch", "pip install X", "--fehler", "Permission denied",
                     handgriff=handgriff)
    assert rc == 0, err


@pytest.mark.parametrize("meldung,gesperrt", [
    ("sed command requires approval now", True),
    ("This command requires approval", True),
    ("The following part requires approval: cd x", True),
    ("The following parts require approval: cd x, sed y", True),
    ("This workflow requires approval from a maintainer", False),
    ("The following part REQUIRES APPROVAL:", True),
    ("requested permissions to run bash but you haven't granted it", True),
    ("Permission to use Bash has been denied", True),
    ("denied by your permission settings", True),
    ("Permission for this action was denied by the Claude Code auto mode classifier", True),
    ("rejected permission to use this specific tool call", True),
    ("Zugriff verweigert", False), ("Access is denied", False), ("Permission denied", False),
    ("https://host/repo.git", False),
])
@pytest.mark.parametrize("versuch,hinweis", [
    ("sed -i s/a/b/ x", True), ("rm -rf alt", False), ("cswap login", False),
])
def test_handgriff_sperre_der_rechtepruefung(welt, capsys, meldung, gesperrt, versuch, hinweis):
    nachweis = ("--versuch", versuch, "--fehler", meldung)
    rc, out, err = _e1(welt, capsys, *nachweis)
    assert rc == (2 if gesperrt else 0), err
    if gesperrt:
        assert "Frag Hans im Chat mit genauem Befehl und Wirkung" in err
        assert welt.aufrufe == []
    else:
        assert ("Hinweis:" in out) == hinweis
    rc, out, err = _e1(welt, capsys, *nachweis, "--nach-ja", "Ja, führe das aus")
    assert rc == 0, err
    assert "Hinweis:" not in out
    assert "Nach Ja: Ja, führe das aus" in welt.tickets["1844"]["comments"][-1]["body"]
    rc, _, err = _e1(welt, capsys, "--fester-halt", "loeschung", handgriff="Löschen freigeben")
    assert rc == 0, err


# RV-9: Alle Aufrufe laufen ueber main() und die gh-Attrappe der Welt.
SITZUNGS_GRUENDE = [
    "Sessions startet nur Hans",
    "Sitzungen startet nur Hans (Kern P0)",
    "Nur Hans startet Sitzungen",
    "Eine Sitzung startet nur Hans",
    # RV-9 Runde 4: gebeugte Einzahl, verbundene Taetigkeiten, Ortswort-Ausnahme.
    "Einen neuen Chat startet nur Hans",
    "Start einer neuen Sitzung darf nur Hans",
    "Neue Sitzungen anlegen und starten kann nur Hans",
    "Aus Prinzip startet Sitzungen nur Hans",
    *[f"{ort} Prinzip startet Sitzungen nur Hans" for ort in (
        "In", "Im", "Während", "Innerhalb", "Für", "Nach", "Bei", "Mit")],
    "Eine Session startet nur Hans",
    "Einen Chat startet nur Hans",
    "Neue Chats darf nur Hans öffnen",
    "Neue Chats öffnet nur Hans",
    "Neue Sitzungen eröffnet nur Hans",
    "Sessions nur Hans",
    "Zwei echte, getrennte Sitzungen je Rechner kann nur Hans starten",
    "Sessions startet nur Hans; keine Anmeldung nötig",
    "Sessions startet nur Hans, ohne Login",
    "Sessions startet nur Hans (kein Halt 2)",
    "Sessions startet nur Hans\nkeine weiteren Hindernisse",
    "Neue Chats oeffnet nur Hans",
    "Neue Sitzungen eroeffnet nur Hans",
    "Sitzungsstart darf nur Hans",
    "SESSIONS STARTET NUR HANS",
    "Neue Sitzungen kann in dieser Lage nur Hans starten",
    "Neue Sitzungen startet nur Hans; Stoppuhr geht nur von Hand",
    "Sessions startet nur Hans; die Sitzung kann sich nicht anmelden",
    "Sessions startet nur Hans (nicht Halt 2)",
    "Sessions startet nur Hans (ohne Halt (2))",
    "Sessions startet nur Hans und nicht die Sitzung selbst",
    "Sessions startet nur Hans – kein Agent",
    "Sessions startet nur Hans — kein Agent",
    "Neue Sitzungen startet nur Hans; Stoppuhr und App-Neustart gehen nur von Hand",
    "Orca erreicht den Mini nur ueber eine neue Terminal-Sitzung (verboten: Sessions startet nur Hans); "
    "ohne Beleg ist offen, welche Engine der Mini tragen kann",
    "Zwei echte, getrennte Sitzungen je Rechner kann nur Hans starten (Kern: Sessions startet nur Hans); "
    "Helfer dieser Sitzung gelten als dieselbe Sitzung (Exit 4).",
]


def _handgriff(welt, capsys, grund, *nachweis):
    if not nachweis:
        nachweis = ("--versuch", "Probe-Befehl", "--fehler", "Zugriff verweigert")
    return welt.lauf(capsys, "handgriff", "--ticket", "1844", "--handgriff", "Probe-Befehl",
                     "--vorbereitet", "Probe liegt bereit", "--warum", grund, *nachweis)


@pytest.mark.parametrize("stellung", ["aus", "semi"])
@pytest.mark.parametrize("grund", SITZUNGS_GRUENDE)
def test_handgriff_sitzungs_grund_abgewiesen(welt, monkeypatch, capsys, stellung, grund):
    # Fehler: der nicht mehr geltende Sitzungs-Satz erzeugt trotzdem eine Aufgabe fuer Hans.
    monkeypatch.setenv("CLAUDECODE", "1")
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: start=" + stellung)]
    rc, out, err = _handgriff(welt, capsys, grund)
    assert rc == 2
    assert welt.schreibend() == [] and out == ""
    assert err == (
        'FEHLER: „Sessions startet nur Hans“ trägt hier nicht: Die Halte-Tafel-Zeile `start` '
        'steht für #1844 auf `%s` (Tafel). Starte selbst, soweit die App es zulässt '
        '(`python scripts/orca_ticket.py auf <Nummer des zu startenden Tickets>`). Geht es '
        'technisch nicht, nenne als Grund nur das Hindernis (Fehlermeldung, fehlender Befehl), '
        'ohne den Sitzungs-Satz. Geht es um Anmeldung, Zugangsdaten oder eine Nachricht nach '
        'außen, nenne `Halt 2` im Grund.\nNichts geschrieben.\n' % stellung)


def test_handgriff_sitzungs_grund_bei_start_an(welt, monkeypatch, capsys):
    # Fehler: eine pauschale Abweisung wuerde auch die noch geltende Start-Sperre abweisen.
    monkeypatch.setenv("CLAUDECODE", "1")
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: start=an")]
    rc, _, err = _handgriff(welt, capsys, "Sessions startet nur Hans")
    assert rc == 0 and err == ""
    assert len(welt.tickets["1844"]["comments"]) == 1
    assert {a[2] for a, _ in welt.aufrufe if a[:2] == ["issue", "view"]} == {TAFEL, "1844"}


FESTE_GRUENDE = [
    "Sessions startet nur Hans; /clear löscht den bisherigen Verlauf",
    "Job-Chat im Browser mit Login starten darf nur Hans",
    "Sessions startet nur Hans, allein geht es nicht\nHalt 2",
    *["Sessions startet nur Hans; " + grund for grund in (
        "anzumelden", "Anmeldedaten eingeben", "einzuloggen", "gelöscht", "Passwörter",
        "Loeschung im Hauptordner", "Schluessel eingeben", "Nachricht nach aussen")],
    "Anmeldung (Halt 2): die Browser-Sitzung kann nur Hans öffnen",
    "Anmeldung bei MJ und Start einer Claude-in-Chrome-Sitzung kann nur Hans (Halt 2, Sessions nur Hans)",
    *["Sessions startet nur Hans; " + grund for grund in (
        "Konto bei fal", "Zugangsdaten eingeben", "Nachricht nach außen",
        "Halt (2), geht nicht anders", "Halt 2, geht nicht anders", "Passwort eingeben",
        "Token eingeben", "Schlüssel eingeben", "einloggen", "eingeloggt bleiben", "anmelden",
        "OAuth führen", "/clear", "Löschung", "löschen", "löscht", "Löschungs-Tor",
        "mehrdeutig", "Ziel-Karte", "Zielkarte", "Halt 2 ist nicht verhandelbar")],
]


@pytest.mark.parametrize("grund", FESTE_GRUENDE)
def test_handgriff_halt_2_ohne_meldung(welt, monkeypatch, capsys, grund):
    # Fehler: Sitzungs-Erkennung darf feste Halte weder abweisen noch zur Rechte-Frage umdeuten.
    monkeypatch.setenv("CLAUDECODE", "1")
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: start=aus")]
    rc, out, err = _handgriff(welt, capsys, grund)
    assert rc == 0 and err == ""
    assert len(welt.tickets["1844"]["comments"]) == 1
    assert "Hinweis:" not in out
    assert not any(a[:2] == ["issue", "view"] for a, _ in welt.aufrufe)


@pytest.mark.parametrize("halt", ["loeschung", "nachricht", "zugang", "geld", "geraet", "urteil", None])
def test_handgriff_fester_halt_hebt_sitzungssatz_auf(welt, monkeypatch, capsys, halt):
    # Anders als FESTE_GRUENDE: reiner Sitzungs-Satz, Ausnahme nur durch den Schalter.
    monkeypatch.setenv("CLAUDECODE", "1")
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: start=aus")]
    nachweis = (("--fester-halt", halt) if halt else
                ("--versuch", "Probe-Befehl", "--fehler", "Zugriff verweigert"))
    rc, _, err = _handgriff(welt, capsys, "Sessions startet nur Hans", *nachweis)
    erlaubt = halt in ("loeschung", "nachricht", "zugang")
    assert rc == (0 if erlaubt else 2), err
    if erlaubt:
        assert len(welt.tickets["1844"]["comments"]) == 1
    else:
        assert "trägt hier nicht" in err
        assert welt.schreibend() == []


@pytest.mark.parametrize("fall", ["tafel", "ticket", "gilt_nicht", "ungueltig"])
def test_handgriff_tafel_unlesbar_schreibt(welt, monkeypatch, capsys, fall):
    # Fehler: aus Lesefehlern/ungueltigen Stellungen darf keine Abweisung entstehen.
    monkeypatch.setenv("CLAUDECODE", "1")
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: start=aus")]
    if fall in ("tafel", "ticket"):
        welt.fehler[TAFEL if fall == "tafel" else "1844"] = "Probe-Lesefehler"
    elif fall == "gilt_nicht":
        monkeypatch.delenv("CLAUDECODE", raising=False)
        monkeypatch.delenv("ORCA_AGENT_SESSION_ID", raising=False)
    else:
        welt.tickets[TAFEL]["comments"].append(_k("Halte-Tafel: start=ungueltig"))
    rc, _, err = _handgriff(welt, capsys, "Sessions startet nur Hans")
    assert rc == 0
    assert len(welt.tickets["1844"]["comments"]) == 1
    assert "[HALTE-TAFEL]" in err


@pytest.mark.parametrize("grund", [
    "Den Dienst starten darf nur Hans, die Sitzung hat keine Rechte",
    *["Den Runner-Dienst kann " + ort + " nur Hans starten" for ort in (
        "in dieser Sitzung", "in der Sitzung", "aus dieser Session", "in einem Chat", "in meiner Sitzung")],
    "Im Chat kann den Dienst nur Hans starten",
    "Während der laufenden Sitzung kann den Dienst nur Hans starten",
    "Den Chat-Dienst kann nur Hans starten",
    "Den Dienst für neue Sitzungen starten darf nur Hans",
    *[f"Den Dienst {ort} neue Sitzungen starten darf nur Hans" for ort in (
        "nach", "bei", "mit")],
    "Orca kann keinen Chat per Befehl schließen (M34(c))",
    "Orca verweigert rm",
    "Den Dienst kann die Sitzung nicht starten das darf nur Hans",
    "Neue Sitzungen kann nicht nur Hans starten",
    "Kern verbietet eigene Sessions", "ich darf keine eigenen Sitzungen starten",
    "Sessions startet nur von Hans", "Sitzungsstart: nur Hans",
    "Sessions startet nur Hansel", "Supersessions startet nur Hans", "Sessions vorstartet nur Hans",
])
def test_handgriff_anderer_grund_liest_tafel_nicht(welt, monkeypatch, capsys, grund):
    # Fehler: eine zu breite Erkennung liest die Tafel auch fuer fachfremde/verneinte Gruende.
    monkeypatch.setenv("CLAUDECODE", "1")
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: start=aus")]
    rc, _, err = _handgriff(welt, capsys, grund)
    assert rc == 0 and err == ""
    assert len(welt.tickets["1844"]["comments"]) == 1
    assert not any(a[:2] == ["issue", "view"] for a, _ in welt.aufrufe)


@pytest.mark.parametrize("feld", ["handgriff", "vorbereitet", "warum"])
@pytest.mark.parametrize("grund,hinweis", [
    ("Dienst meldet Zugriff verweigert", True),
    *[(befehl, False) for befehl in ("rm alt.py", "git rm alt.py", "del alt.py",
                                   "Remove-Item alt.py", "rmdir alt", "unlink alt.py", "shred alt.py",
                                   "erase alt.py", "rd alt", "ri alt.py")],
    ("Sitzung kann OAuth nicht selbst führen", False),
    *[(grund, False) for grund in (
        "Loeschung im Hauptordner", "anzumelden", "Anmeldedaten eingeben",
        "einzuloggen", "gelöscht", "Passwörter")],
    ("kein Halt 2, nur fehlende Rechte", False),
    ("Sessions startet nur Hans; keine Anmeldung nötig", False),
])
def test_handgriff_hinweis_berechtigungs_frage(welt, monkeypatch, capsys, grund, hinweis, feld):
    # Fehler: nach erfolgreichem Schreiben fehlt die Frage; feste Stichworte brauchen sie auch verneint nicht.
    monkeypatch.setenv("CLAUDECODE", "1")
    welt.tickets[TAFEL]["comments"] = [_k("Halte-Tafel: start=an")]
    werte = {"handgriff": "Probe-Befehl", "vorbereitet": "Probe liegt bereit",
             "warum": "Dienst meldet Zugriff verweigert"}
    werte[feld] = grund
    argv = ["handgriff", "--ticket", "1844"]
    for name, wert in werte.items():
        argv.extend(["--" + name, wert])
    argv.extend(["--versuch", "Probe-Befehl", "--fehler", "Zugriff verweigert"])
    rc, out, err = welt.lauf(capsys, *argv)
    assert rc == 0 and err == ""
    text = ("Hinweis: Scheitert das nur an einer Berechtigung, die Hans im Chat geben kann? "
            "Dann frag ihn jetzt im Chat mit dem genauen Befehl und seiner Wirkung, führe ihn nach "
            "seinem Ja selbst aus und hake diese Zeile mit seinem Wortlaut ab. "
            "Das gilt nicht für Löschen, Anmeldungen, Zugangsdaten und Befehle, die eine Regel "
            "Hans' eigenem Terminal vorbehält: Die bleiben Handgriff.\n")
    assert (text in out) is hinweis
    if feld == "handgriff" and grund == "ri alt.py":
        # Listenvertrag ohne Hook-Import; oben treibt main() das echte Verhalten.
        import ast
        baum = ast.parse((SKRIPTE / "hooks/einordnung_waechter.py").read_text(encoding="utf-8"))
        hook_woerter = next(ast.literal_eval(knoten.value) for knoten in ast.walk(baum)
                           if isinstance(knoten, ast.Assign) and any(
                               isinstance(ziel, ast.Name) and ziel.id == "loeschwoerter"
                               for ziel in knoten.targets))
        assert welt.ht.HANDGRIFF_LOESCHWOERTER == hook_woerter
    if not hinweis:
        assert "Hinweis:" not in out
    # Ein fehlgeschlagener Schreibaufruf darf keinen Erfolgs-Hinweis erzeugen.
    welt.schreib_fehler = "Probe-Schreibfehler"
    rc, out, err = welt.lauf(capsys, *argv)
    assert rc == 1 and "Probe-Schreibfehler" in err and "Hinweis:" not in out


def test_ab1_halte_zaehlung_ignoriert_bilanz():
    """#6418: zitierte Halte in der Bilanz des Auto-Stands zaehlen nicht; dieselben Zeilen sonst schon."""
    ht = _modul()
    kopf = "## Stand 2026-11-13 (ticket-1) — fertig gemeldet\nQuelle: FERTIG-Meldung (nachzug)\nWartet auf Hans: Nichts\n"
    zitat = "<!-- ks-bilanz ticket-1 -->\n> Stopp (4) war gestern  \n> Wartet auf Hans: (5)  "
    assert ht._halte_in([_k(kopf + zitat)], "2026-11-01") == []
    assert len(ht._halte_in([_k("## Notiz\n" + zitat)], "2026-11-01")) == 1


# --- #6418 AB-3: Stellung je Planer ----------------------------------------------------------------------

AB3_API = "https://api.github.com/repos/Hans-Henschel/kalter-stern/issues/"


class _Kette:
    """REST-Attrappe mit Eltern-Kette: 878 (Planer) > 7003 > 7004; 7009 ohne Eltern."""

    def __init__(self):
        self.tickets, self.fehler, self.gelesen = {}, None, []
        self.ticket(int(TAFEL))
        self.ticket(878, marken=["rolle:planer"], zeilen=["abschluss=aus"])
        self.ticket(7003, eltern=878)
        self.ticket(7004, eltern=7003)
        self.ticket(7009)

    def ticket(self, nr, eltern=None, marken=(), zeilen=()):
        self.tickets[nr] = {"eltern": eltern, "marken": list(marken), "zeilen": []}
        for z in zeilen:
            self.zeile(nr, z)

    def zeile(self, nr, paar, zeit="2026-11-13T10:00:00Z"):
        self.tickets[nr]["zeilen"].append(("Halte-Tafel: " + paar, zeit))

    def gh(self, args, zeit, eingabe=None):
        assert args[0] == "api", args
        pfad = args[1]
        self.gelesen.append(pfad)
        if self.fehler == len(self.gelesen):
            return None, "Netz weg"
        nr = int(pfad.split("/issues/")[1].split("/")[0].split("?")[0])
        t = self.tickets[nr]
        if pfad.endswith("/parent"):
            if "parent_antwort" in t:
                return t["parent_antwort"]
            if not t["eltern"]:
                return None, kein_eltern()
            return json.dumps({"number": t["eltern"], "repository_url": AB3_API[:-len("/issues/")]}), None
        if "/comments?" in pfad:
            return json.dumps([{"id": i, "node_id": "n%d" % i, "body": text, "created_at": wann,
                                "html_url": "https://example.test/%d" % i, "user": None}
                               for i, (text, wann) in enumerate(t["zeilen"], 1)]), None
        kopf = {"body": "", "comments": len(t["zeilen"]), "labels": [{"name": m} for m in t["marken"]]}
        if t["eltern"] and not t.get("ohne_eltern_feld"):
            kopf["parent_issue_url"] = AB3_API + str(t["eltern"])    # wie GitHub: ohne Eltern fehlt das Feld
        return json.dumps(kopf), None


@pytest.fixture
def kette(monkeypatch):
    ht = _modul()
    k = _Kette()
    k.ht = ht
    monkeypatch.setenv(ht.TAFEL_ENV, TAFEL)
    monkeypatch.setattr(ht, "_gh", k.gh)
    return k


def test_ab3_stellung_kind_enkel_ohne_planer(kette, capsys):
    ht = kette.ht
    for nr in (7003, 7004):
        assert ht.stellung(nr, "abschluss") == ("aus", "Planer #878", [])
    assert ht.stellung(7009, "abschluss") == ("an", "Grundstellung", [])
    # Planer geht der Tafel vor, die Zeile am Ticket dem Planer.
    kette.zeile(int(TAFEL), "abschluss=semi")
    assert ht.stellung(7003, "abschluss")[:2] == ("aus", "Planer #878")
    assert ht.stellung(7009, "abschluss")[:2] == ("semi", "Tafel")
    kette.zeile(7004, "abschluss=an")
    assert ht.stellung(7004, "abschluss")[:2] == ("an", "Ticket")
    # Der naechste Planer zaehlt, nicht der oberste.
    kette.ticket(7003, eltern=878, marken=["rolle:planer"])
    kette.ticket(7004, eltern=7003)
    assert ht.stellung(7004, "abschluss")[:2] == ("semi", "Tafel")
    assert ht.main(["zeigen", "7003"]) == 0
    assert "abschluss: aus (Planer #878)" in capsys.readouterr().out


def test_ab3_andere_schalter_wirken_nicht_auf_kinder(kette):
    for s in ("h4", "h5", "h7"):
        kette.zeile(878, s + "=aus")
        assert kette.ht.stellung(7003, s) == ("an", "Grundstellung", [])


def test_ab3_lesefehler_der_kette_bleibt_offen(kette):
    ht = kette.ht
    assert ht.stellung(7004, "abschluss")[0] == "aus"
    anzahl = len(kette.gelesen)
    for n in range(1, anzahl + 1):      # jede Lesung faellt einmal aus
        kette.gelesen, kette.fehler = [], n
        st, _, meldungen = ht.stellung(7004, "abschluss")
        assert st == "an" and meldungen, n
    kette.fehler = None
    kette.ticket(878, eltern=7004)                          # Kreis, kein Planer darin
    st, _, meldungen = ht.stellung(7004, "abschluss")
    assert st == "an" and "Kreis" in meldungen[0]
    kette.ticket(878, marken=["rolle:planer"], zeilen=["abschluss=aus"])
    kette.tickets[7003]["marken"] = [None]                  # Marken unlesbar
    st, _, meldungen = ht.stellung(7004, "abschluss")
    assert st == "an" and meldungen
    # Fehlt das Feld und ist `/parent` unklar, heisst das nicht "kein Eltern-Ticket": sonst entscheidet die Tafel am
    # Planer vorbei.
    kette.zeile(int(TAFEL), "abschluss=aus")
    kette.ticket(7003, eltern=878)
    kette.tickets[7003]["ohne_eltern_feld"] = True
    kette.tickets[7003]["parent_antwort"] = (None, "Netz weg")
    st, _, meldungen = ht.stellung(7004, "abschluss")
    assert st == "an" and meldungen


def test_abp2_ticket_ohne_eltern_folgt_der_tafel(kette):
    ht = kette.ht
    for stand, zeit in (("aus", "2026-11-14T00:00:00Z"), ("semi", "2026-11-15T00:00:00Z")):
        kette.zeile(int(TAFEL), "abschluss=" + stand, zeit)
        assert ht.stellung(7009, "abschluss") == (stand, "Tafel", [])
    assert any(p.endswith("/issues/7009/parent") for p in kette.gelesen)
    t = kette.tickets[7009]
    for antwort in ((None, ht.GhGrund("gh endete mit Exit 1: gh: Not Found (HTTP 404)", "404")),
                    (None, "gh endete mit Exit 1: gh: Server Error (HTTP 502)"),
                    ("kein JSON", None), ("[]", None), ('{"message": "x"}', None), ('{"number": 878}', None)):
        t["parent_antwort"] = antwort
        st, _, meldungen = ht.stellung(7009, "abschluss")
        assert st == "an" and meldungen, antwort
    kette.ticket(7009, eltern=878)
    kette.tickets[7009]["ohne_eltern_feld"] = True      # nur `/parent` nennt den Planer
    assert ht.stellung(7009, "abschluss") == ("aus", "Planer #878", [])


def test_ab3_fremde_ungueltige_zeile_am_planer_sperrt_nicht(kette, capsys):
    ht = kette.ht
    kette.zeile(878, "h4=auss", "2026-11-14T00:00:00Z")             # fremder Schalter, auch als juengste Zeile
    assert ht.stellung(7003, "abschluss") == ("aus", "Planer #878", [])
    assert "h4=auss" in capsys.readouterr().err                     # Warnung bleibt sichtbar
    kette.zeile(878, "abschluss=auss", "2026-11-15T00:00:00Z")      # juengster abschluss-Eintrag ungueltig
    st, _, meldungen = ht.stellung(7003, "abschluss")
    assert st == "an" and meldungen
    kette.zeile(878, "abschluss=semi", "2026-11-16T00:00:00Z")      # spaeter gueltig: der alte Fehler ist ueberholt
    assert ht.stellung(7003, "abschluss") == ("semi", "Planer #878", [])


def test_ab3_messen_kennt_planer_zeile(kette, monkeypatch, capsys):
    ht = kette.ht
    monkeypatch.setattr(ht, "_ticket_liste", lambda: ([{"number": 7003}], None))

    def messen(*halte):
        kette.tickets[7003]["zeilen"] = list(halte)
        assert ht.main(["messen", "--seit", "2026-11-01"]) == 0
        return [z for z in capsys.readouterr().out.splitlines() if z.startswith("Halt #")]

    kette.zeile(int(TAFEL), "abschluss=an h4=an")
    kette.tickets[878]["zeilen"] = []
    kette.zeile(878, "abschluss=aus h4=aus", "2026-11-15T00:00:00Z")
    vor, nach = messen(("Stopp (8): vorher", "2026-11-14T00:00:00Z"), ("Stopp (8): nachher", "2026-11-16T00:00:00Z"))
    assert "abschluss=an (Tafel)" in vor and vor.endswith("zulässig")
    assert "abschluss=aus (Planer #878)" in nach and nach.endswith("nicht erfüllt")
    assert "h4=an (Tafel)" in messen(("Stopp (4): x", "2026-11-16T00:00:00Z"))[0]
    zeile = messen(("Halte-Tafel: abschluss=an", "2026-11-13T00:00:00Z"), ("Stopp (8): x", "2026-11-16T00:00:00Z"))[0]
    assert "abschluss=an (Ticket)" in zeile
    kette.tickets[878]["marken"] = [None]
    assert messen(("Stopp (8): x", "2026-11-16T00:00:00Z"))[0].endswith("Stellung unbekannt")
