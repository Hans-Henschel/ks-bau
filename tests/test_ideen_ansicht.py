"""Tests fuer tools/ideen_eingang/ansicht.py (Ticket #5795): echter Dienst auf freiem Port, Probe-Ordner."""

from __future__ import annotations

import http.client
import importlib.util
import json
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

WURZEL = Path(__file__).resolve().parents[1]
ORDNER = WURZEL / "tools" / "ideen_eingang"


def _lade(name: str):
    # H4-Abweichung: der Eintrag bleibt wie in test_ideen_auswertung.py; ansicht.py importiert darueber.
    spec = importlib.util.spec_from_file_location(name, ORDNER / f"{name}.py")
    modul = importlib.util.module_from_spec(spec)
    sys.modules[name] = modul
    spec.loader.exec_module(modul)
    return modul


ie = _lade("ideen_eingang")
aw = _lade("auswerten")

VIDEO = bytes(range(256)) * 1000  # groesser als ein Sende-Stueck


@pytest.fixture
def ansicht():
    return _lade("ansicht")


class Welt:
    def __init__(self, ansicht, tmp: Path):
        self.ansicht = ansicht
        self.drive = tmp / "drive"
        self.fertig = self.drive / "Ideen-Eingang" / "fertig"
        self.fertig.mkdir(parents=True)
        self.lokal = tmp / "lokal"
        self.lokal.mkdir()
        (self.lokal / "profil.json").write_text(
            json.dumps({"wofuer": "Probe", "themen": ["Spiele", "Werkzeuge"]}), encoding="utf-8")
        self.einst = {"drive": str(self.drive), "lokal": str(self.lokal), "aehnlich_hoechstens": 4}
        self.server = None

    def beitrag(self, name: str, *, felder: dict | None = None, link: str | None = None,
                kurz: str = "Erste Textzeile", medien: tuple = ("medium_01.mp4",)) -> Path:
        ordner = self.fertig / name
        ordner.mkdir()
        link = link or f"https://www.instagram.com/reel/{name}/"
        (ordner / "inhalt.md").write_text(
            f"# konto — {kurz}\n\nZustand: fertig\nKennung: {name}\nLink: {link}\nKonto: probekonto\n"
            f"Ablage-Datum: 2026-01-10\nKurztext: {kurz}\n\n## Dateien\n", encoding="utf-8")
        for medium in medien:
            (ordner / medium).write_bytes(VIDEO if medium.endswith(".mp4") else b"\xff\xd8\xffBild\xff\xd9")
            if medium.endswith(".mp4"):
                (ordner / f"{Path(medium).stem}_bild_01.jpg").write_bytes(b"\xff\xd8\xffEinzel\xff\xd9")
        if felder is not None:
            werte = {"titel": f"Titel {name}", "kern": "Der Kern", "haken": "Der Haken",
                     "fuer_dich": "Nutzen fuer Dich", "thema": "Spiele", "vorschlag": "merken",
                     "namen": [], "bild": "medium_01_bild_01.jpg", "unsicher": "", **felder}
            assert aw.lege_auswertung_ab(ordner, werte)
        return ordner

    def starte(self):
        self.server = self.ansicht.baue_server(self.einst, port=0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    def stoppe(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None

    def anfrage(self, pfad: str, *, methode: str = "GET", kopf: dict | None = None,
                koerper: bytes | None = None, host: str | None = None):
        """(Status, Kopfzeilen, Bytes)."""
        verbindung = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            verbindung.putrequest(methode, pfad, skip_host=True, skip_accept_encoding=True)
            verbindung.putheader("Host", host or f"127.0.0.1:{self.port}")
            for name, wert in (kopf or {}).items():
                verbindung.putheader(name, wert)
            if koerper is not None:
                verbindung.putheader("Content-Length", str(len(koerper)))
            verbindung.endheaders(koerper)
            antwort = verbindung.getresponse()
            return antwort.status, dict(antwort.headers), antwort.read()
        finally:
            verbindung.close()

    def seite(self) -> str:
        status, _, inhalt = self.anfrage("/")
        assert status == 200
        return inhalt.decode("utf-8")

    def karte(self, ordner: str) -> str:
        treffer = [k for k in re.findall(r"<article\b.*?</article>", self.seite(), re.DOTALL)
                   if f'data-ordner="{ordner}"' in k]
        assert len(treffer) == 1
        return treffer[0]

    def speichere(self, ordner: str, feld: str = "stand", wert: str = "ausprobieren", *,
                  kopf: dict | None = None, roh: bytes | None = None, host: str | None = None):
        koerper = roh if roh is not None else json.dumps(
            {"ordner": ordner, "feld": feld, "wert": wert}).encode()
        eigen = {"Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json"}
        eigen.update(kopf or {})
        return self.anfrage("/speichern", methode="POST", koerper=koerper, host=host,
                            kopf={k: v for k, v in eigen.items() if v is not None})


@pytest.fixture
def welt(ansicht, tmp_path):
    welt = Welt(ansicht, tmp_path)
    yield welt
    welt.stoppe()


def gewaehlt(karte: str, feld: str) -> str:
    auswahl = re.search(rf'<select[^>]*data-feld="{feld}".*?</select>', karte, re.DOTALL)[0]
    return re.search(r'<option value="([^"]*)" selected', auswahl)[1]


def teile(karte: str) -> tuple:
    """(ohne Aufklappen sichtbar, zugeklappter Teil)."""
    treffer = re.search(r"<details\b([^>]*)>(.*)</details>", karte, re.DOTALL)
    assert treffer and " open" not in treffer[1]
    return karte[:treffer.start()] + karte[treffer.end():], treffer[2]


def test_wahl_direkt_auf_karte_und_zeile(welt):
    welt.beitrag("a1", felder={})
    welt.beitrag("offenB")
    welt.starte()
    for name in ("a1", "offenB"):
        karte = welt.karte(name)
        sichtbar, _ = teile(karte)
        for feld in ("thema", "stand"):
            muster = rf'<select[^>]*data-feld="{feld}"'
            assert len(re.findall(muster, karte)) == 1, (name, feld)
            assert re.search(muster, sichtbar), (name, feld)
    # Karte und Zeile sind dasselbe Element: nirgends ein zweites Auswahl-Feld je Beitrag
    seite = welt.seite()
    assert seite.count("<select") == 4
    assert 'data-ansicht="karten"' in seite and 'data-ansicht="liste"' in seite
    # die Staende des bejahten Entwurfs (Bauplan W3, "Karten, Themen und Staenden")
    stand = re.search(r'<select[^>]*data-feld="stand".*?</select>', welt.karte("a1"), re.DOTALL)[0]
    assert re.findall(r'<option value="([^"]*)"', stand) == ["neu", "ausprobieren", "merken", "erledigt", "weg"]
    assert welt.speichere("a1", "stand", "erledigt")[0] == 200
    assert gewaehlt(welt.karte("a1"), "stand") == "erledigt"


def test_einzelheiten_erst_nach_aufklappen(welt):
    welt.beitrag("a1", felder={"namen": ["Harvester"], "unsicher": "Schrift unklar"},
                 medien=("medium_01.mp4", "medium_02.jpg"))
    welt.beitrag("a2", felder={"namen": ["harvester"]})
    welt.starte()
    sichtbar, zu = teile(welt.karte("a1"))
    for text in (">Titel a1</button>", "probekonto", "Nutzen fuer Dich", "KI-Vorschlag:"):
        assert text in sichtbar, text
    for text in ("Der Kern", "Der Haken", "Schrift unklar", ">Harvester<", ">Titel a2</a>",
                 'href="https://www.instagram.com/reel/a1/"', "<video", "/m/a1/medium_01.mp4",
                 'alt="Foto"'):
        assert text in zu, text
        assert text not in sichtbar, text


def test_seite_zeigt_ausgewertete_und_offene(welt):
    welt.beitrag("fertigA", felder={"namen": ["Harvester"], "unsicher": "Schrift unklar"})
    welt.beitrag("offenB", kurz="Die erste Zeile vom offenen")
    welt.beitrag("fotoC", felder={"bild": "medium_02.jpg"}, medien=("medium_01.jpg", "medium_02.jpg"))
    (welt.lokal / "auswertung_zustand.json").write_text(
        json.dumps({"offenB": {"versuche": 1, "letzter": "", "grund": "Kontingent erschoepft"}}),
        encoding="utf-8")
    welt.starte()
    karte = welt.karte("fertigA")
    for text in ("Titel fertigA", "Der Kern", "Der Haken", "Nutzen fuer Dich", "Harvester",
                 "Schrift unklar", "probekonto", "2026-01-10", 'KI-Vorschlag: <b class="v-merken">merken</b>',
                 'href="https://www.instagram.com/reel/fertigA/"', 'preload="none"',
                 "/m/fertigA/medium_01.mp4", "/m/fertigA/medium_01_bild_01.jpg", 'loading="lazy"',
                 "alle zum Thema Spiele"):
        assert text in karte, text
    assert (gewaehlt(karte, "thema"), gewaehlt(karte, "stand")) == ("Spiele", "neu")
    offen = welt.karte("offenB")
    for text in ("noch nicht ausgewertet", "Die erste Zeile vom offenen", "Kontingent erschoepft"):
        assert text in offen, text
    assert "Der Kern" not in offen
    foto = welt.karte("fotoC")
    assert "/m/fotoC/medium_01.jpg" in foto and "/m/fotoC/medium_02.jpg" in foto
    assert "<video" not in foto


def test_texte_maskiert_links_nur_https(welt):
    boese = '<script>alert(1)</script>"\'><img src=x onerror=1>'
    welt.beitrag("boeseA", kurz=boese, link="javascript:alert(1)",
                 felder={"titel": boese, "kern": boese, "namen": [boese], "thema": boese})
    welt.beitrag("boeseB", kurz=boese, link="http://www.instagram.com/reel/boeseB/")
    welt.starte()
    seite = welt.seite()
    assert "<script>alert" not in seite and "<img src=x" not in seite
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in seite
    assert "javascript:" not in seite and 'href="http://www.instagram' not in seite
    # auch eine kuenftige Abkuerzung mit innerHTML im Skript waere hier ein Loch
    assert "innerHTML" not in welt.anfrage("/seite.js")[2].decode("utf-8")


def test_aehnliche_in_beide_richtungen(welt):
    welt.beitrag("a1", felder={"namen": ["Jolt   Physics", "Allerwelt"]})
    welt.beitrag("a2", felder={"namen": ["jolt physics", "Allerwelt"]})
    for name in ("a3", "a4", "a5"):
        welt.beitrag(name, felder={"namen": ["ALLERWELT"]})  # 5 Beitraege: ueber der Schwelle
    welt.starte()

    def verweise(name):
        block = re.search(r'<div class="aehnlich">.*?</div>', welt.karte(name), re.DOTALL)
        return re.findall(r">(Titel a\d)</a>", block[0]) if block else []

    assert verweise("a1") == ["Titel a2"]
    assert verweise("a2") == ["Titel a1"]
    assert verweise("a3") == []
    welt.einst["aehnlich_hoechstens"] = 5
    assert sorted(verweise("a3")) == ["Titel a1", "Titel a2", "Titel a4", "Titel a5"]


def test_fremde_pfade_abgelehnt(welt):
    ordner = welt.beitrag("a1", felder={})
    (welt.drive / "Ideen-Eingang" / "geheim.txt").write_text("geheim", encoding="utf-8")
    (welt.fertig / "ohne_inhalt").mkdir()
    (welt.fertig / "ohne_inhalt" / "medium_01.mp4").write_bytes(b"x")
    welt.starte()
    assert welt.anfrage("/m/a1/medium_01_bild_01.jpg")[0] == 200
    for pfad in ("/m/a1/../../geheim.txt", "/m/a1/%2e%2e%2fgeheim.txt", "/m/%2e%2e/geheim.txt",
                 "/m/a1/..%5c..%5cgeheim.txt", "/m/unbekannt/medium_01.mp4", "/m/a1/inhalt.md",
                 "/m/a1/auswertung.json", "/m/ohne_inhalt/medium_01.mp4", "/m/a1/medium_02.mp4",
                 "/m/a1", "/geheim.txt"):
        status, _, inhalt = welt.anfrage(pfad)
        assert status == 404, pfad
        assert b"geheim" != inhalt, pfad
    assert (ordner / "inhalt.md").is_file()


def test_video_teilabruf(welt):
    welt.beitrag("a1", felder={})
    welt.starte()
    pfad, laenge = "/m/a1/medium_01.mp4", len(VIDEO)
    status, kopf, inhalt = welt.anfrage(pfad)
    assert (status, inhalt, kopf["Content-Type"], kopf["Accept-Ranges"]) == (200, VIDEO, "video/mp4", "bytes")
    for bereich, erwartet, von in (("bytes=100-199", VIDEO[100:200], 100),
                                   ("bytes=200000-", VIDEO[200000:], 200000),
                                   ("bytes=-10", VIDEO[-10:], laenge - 10),
                                   (f"bytes=5-{laenge * 2}", VIDEO[5:], 5)):
        status, kopf, inhalt = welt.anfrage(pfad, kopf={"Range": bereich})
        assert (status, inhalt) == (206, erwartet), bereich
        assert kopf["Content-Range"] == f"bytes {von}-{von + len(erwartet) - 1}/{laenge}"
        assert kopf["Content-Length"] == str(len(erwartet))
    for bereich in (f"bytes={laenge}-", "bytes=20-10", "bytes=-0", "bytes=-", "bytes=a-b", "bytes=0-1,3-4"):
        status, kopf, _ = welt.anfrage(pfad, kopf={"Range": bereich})
        assert (status, kopf["Content-Range"]) == (416, f"bytes */{laenge}"), bereich


def test_fremder_host_abgelehnt(welt):
    ordner = welt.beitrag("a1", felder={})
    welt.starte()
    pfade = ("/", "/m/a1/medium_01_bild_01.jpg", "/m/a1/medium_01.mp4", "/seite.js")
    for host in ("boese.example", f"boese.example:{welt.port}", "127.0.0.1", f"127.0.0.2:{welt.port}"):
        for pfad in pfade:
            assert welt.anfrage(pfad, host=host)[0] == 403, (host, pfad)
        assert welt.speichere("a1", host=host, kopf={"Origin": f"http://{host}"})[0] == 403
    assert not (ordner / "stand.json").exists()
    for pfad in pfade:
        assert welt.anfrage(pfad, host=f"localhost:{welt.port}")[0] == 200


def test_antwort_kopfzeilen(welt):
    welt.beitrag("a1", felder={})
    welt.starte()
    antworten = [
        welt.anfrage("/"), welt.anfrage("/seite.css"), welt.anfrage("/m/a1/medium_01.mp4"),
        welt.anfrage("/m/a1/medium_01.mp4", kopf={"Range": "bytes=0-1"}),
        welt.anfrage("/m/a1/medium_01.mp4", kopf={"Range": "bytes=9999999-"}),
        welt.anfrage("/fehlt"), welt.anfrage("/", host="boese.example"),
        welt.anfrage("/", methode="OPTIONS"), welt.speichere("a1"), welt.speichere("unbekannt"),
    ]
    assert [a[0] for a in antworten] == [200, 200, 200, 206, 416, 404, 403, 501, 200, 400]
    for status, kopf, _ in antworten:
        assert kopf["Cross-Origin-Resource-Policy"] == "same-origin", status
        assert "frame-ancestors 'none'" in kopf["Content-Security-Policy"], status
        assert "default-src 'none'" in kopf["Content-Security-Policy"], status
        assert kopf["X-Content-Type-Options"] == "nosniff", status
        assert not any(name.lower().startswith("access-control-") for name in kopf), status


def test_speichern_und_neu_laden(welt):
    ordner = welt.beitrag("a1", felder={"thema": "Spiele", "vorschlag": "weg"})
    welt.starte()
    assert welt.speichere("a1", "stand", "ausprobieren")[0] == 200
    # nur der Stand gewaehlt: das Thema folgt weiter der KI
    assert gewaehlt(welt.karte("a1"), "thema") == "Spiele"
    assert welt.speichere("a1", "thema", "Werkzeuge")[0] == 200
    vorher = (ordner / "stand.json").read_bytes()
    stand = json.loads(vorher)
    assert (stand["thema"], stand["stand"]) == ("Werkzeuge", "ausprobieren")
    assert stand["zeit"]
    assert aw.lege_auswertung_ab(ordner, {**json.loads((ordner / "auswertung.json").read_text(encoding="utf-8")),
                                          "titel": "Neu ausgewertet", "thema": "Sonstiges"}, neu=True)
    assert (ordner / "stand.json").read_bytes() == vorher
    welt.stoppe()
    welt.starte()
    karte = welt.karte("a1")
    assert (gewaehlt(karte, "thema"), gewaehlt(karte, "stand")) == ("Werkzeuge", "ausprobieren")
    assert 'data-thema="Werkzeuge"' in karte and "Neu ausgewertet" in karte
    assert 'KI-Vorschlag: <b class="v-weg">weg</b>' in karte


def test_speichern_fremd_oder_ungueltig_abgelehnt(welt):
    ordner = welt.beitrag("a1", felder={})
    welt.starte()

    def koerper(**werte):
        return json.dumps({"ordner": "a1", "feld": "stand", "wert": "weg", **werte}).encode()

    faelle = [
        (403, {"kopf": {"Origin": "https://boese.example"}}),
        (403, {"kopf": {"Origin": None}}),
        (403, {"kopf": {"Origin": "null"}}),
        (403, {"host": "boese.example"}),
        (415, {"kopf": {"Content-Type": "text/plain"}}),
        (415, {"kopf": {"Content-Type": None}}),
        (400, {"roh": b"kein json"}),
        (400, {"roh": b"[1]"}),
        (400, {"roh": koerper(ordner="unbekannt")}),
        (400, {"roh": koerper(ordner="../fertig/a1")}),
        (400, {"roh": koerper(wert="vielleicht")}),
        (400, {"roh": koerper(feld="thema", wert="Erfunden")}),
        (400, {"roh": koerper(feld="zeit")}),
        (400, {"roh": koerper(extra="1")}),
        (400, {"roh": koerper(wert=["weg"])}),
        (413, {"roh": koerper(wert="x" * 5000)}),
    ]
    for erwartet, wahl in faelle:
        assert welt.speichere("a1", **wahl)[0] == erwartet, wahl
    assert welt.anfrage("/speichern")[0] == 404
    assert not list(welt.drive.rglob("stand*"))
    assert welt.speichere("a1", kopf={"Origin": f"http://localhost:{welt.port}"},
                          host=f"localhost:{welt.port}")[0] == 200
    assert (ordner / "stand.json").is_file()


def test_gleichzeitig_speichern(welt):
    ordner = welt.beitrag("a1", felder={})
    welt.starte()
    wahlen = [("stand", "merken"), ("thema", "Werkzeuge")] * 20
    with ThreadPoolExecutor(max_workers=10) as pool:
        stati = list(pool.map(lambda w: welt.speichere("a1", *w)[0], wahlen))
    assert stati == [200] * len(wahlen)
    stand = json.loads((ordner / "stand.json").read_text(encoding="utf-8"))
    # ohne Sperre ginge eines der beiden Felder verloren oder ein Ersetzen scheiterte
    assert (stand["thema"], stand["stand"]) == ("Werkzeuge", "merken")
    assert sorted(p.name for p in ordner.glob("stand*")) == ["stand.json"]


def test_kaputte_stand_datei_und_konfliktkopie(welt):
    kaputt = welt.beitrag("a1", felder={})
    (kaputt / "stand.json").write_text("{halb", encoding="utf-8")
    doppelt = welt.beitrag("a2", felder={})
    gut = json.dumps({"thema": "Werkzeuge", "stand": "merken", "zeit": "x"})
    (doppelt / "stand.json").write_text(gut, encoding="utf-8")
    (doppelt / "stand (1).json").write_text(gut.replace("merken", "weg"), encoding="utf-8")
    welt.starte()
    for name, ordner, meldung in (("a1", kaputt, "nicht lesbar"), ("a2", doppelt, "mehrere Fassungen")):
        vorher = {p.name: p.read_bytes() for p in ordner.glob("stand*")}
        karte = welt.karte(name)
        assert meldung in karte
        assert gewaehlt(karte, "stand") == "" and "disabled" in karte
        status, _, inhalt = welt.speichere(name)
        assert status == 409 and meldung in json.loads(inhalt)["meldung"]
        assert {p.name: p.read_bytes() for p in ordner.glob("stand*")} == vorher


def test_kaputtes_profil_legt_seite_nicht_lahm(welt):
    welt.beitrag("a1", felder={"thema": "Spiele"})
    ordner = welt.beitrag("a2", felder={"thema": "Musik"})
    profil = welt.lokal / "profil.json"
    welt.starte()
    assert "profil.json" not in welt.seite()
    for kaputt in ('{"wofuer": "Probe", "themen": ["Spiele",]}', '{"wofuer": "Probe"}', '{"themen": []}',
                   '{"wofuer": "Probe", "themen": "Spiele"}', '{"wofuer": "Probe", "themen": 5}',
                   '{"wofuer": "Probe", "themen": [1]}', '["Spiele"]'):
        profil.write_text(kaputt, encoding="utf-8")
        seite = welt.seite()
        assert 'data-ordner="a1"' in seite and 'data-ordner="a2"' in seite, kaputt
        assert "Die Datei profil.json mit Deinen Themen ist nicht lesbar" in seite, kaputt
        assert re.findall(r'data-wahl="thema" value="([^"]*)"', seite) == ["", "Sonstiges", "Musik", "Spiele"]
        assert welt.speichere("a2", "stand", "merken")[0] == 200, kaputt
        assert gewaehlt(welt.karte("a2"), "stand") == "merken", kaputt
        assert profil.read_text(encoding="utf-8") == kaputt
    assert json.loads((ordner / "stand.json").read_text(encoding="utf-8"))["stand"] == "merken"


def test_meldungen_ohne_konsole(welt, monkeypatch):
    welt.beitrag("a1", felder={})
    welt.starte()
    with monkeypatch.context() as ohne:  # wie unter pythonw
        ohne.setattr(sys, "stdout", None)
        ohne.setattr(sys, "stderr", None)
        assert welt.anfrage("/")[0] == 200
        assert welt.anfrage("/fehlt")[0] == 404
    protokoll = (welt.lokal / "ansicht.log").read_text(encoding="utf-8")
    assert '"GET / HTTP/1.1" 200' in protokoll and '"GET /fehlt HTTP/1.1" 404' in protokoll


def test_suche_mit_scharfem_s(welt):
    welt.beitrag("a1", felder={"titel": "Große Straße in Unreal", "kern": "STRAẞE"})
    welt.starte()
    daten = re.search(r'data-suche="([^"]*)"', welt.karte("a1"))[1]
    skript = welt.anfrage("/seite.js")[2].decode("utf-8")
    # das Skript wird nicht ausgefuehrt: seine Umformung der Eingabe wird abgelesen und nachgestellt
    kette = re.search(r"suche\.value((?:\.\w+\([^()]*\))*?)\.split\(", skript)[1]
    assert re.fullmatch(r'\.toLowerCase\(\)(\.replaceAll\("[^"]+", "[^"]*"\))*', kette), kette
    for eingabe in ("Straße", "groß", "STRAẞE", "strasse", "GROSS"):
        wert = eingabe.lower()
        for alt, neu in re.findall(r'\.replaceAll\("([^"]+)", "([^"]*)"\)', kette):
            wert = wert.replace(alt, neu)
        assert wert in daten, (eingabe, wert, daten)


def test_ort_wird_je_abruf_gelesen(welt, tmp_path):
    welt.beitrag("alt1", felder={})
    neu = tmp_path / "drive_neu"
    ordner = neu / "Ideen-Eingang" / "fertig" / "neu1"
    ordner.mkdir(parents=True)
    (ordner / "inhalt.md").write_text("# n\n\nKennung: neu1\n", encoding="utf-8")
    (ordner / "medium_01.jpg").write_bytes(b"\xff\xd8\xffNeu")
    welt.starte()
    assert 'data-ordner="alt1"' in welt.seite()
    (welt.lokal / "ort.json").write_text(json.dumps({"drive": str(neu)}), encoding="utf-8-sig")
    seite = welt.seite()
    assert 'data-ordner="neu1"' in seite and 'data-ordner="alt1"' not in seite
    assert welt.anfrage("/m/neu1/medium_01.jpg")[0] == 200
    assert welt.speichere("neu1", "stand", "merken")[0] == 200
    assert (ordner / "stand.json").is_file()


def test_cockpit_link():
    text = (WURZEL / "tools" / "cockpit" / "glance.yml").read_text(encoding="utf-8")
    zeilen = [z.strip() for z in text.splitlines() if "127.0.0.1:47931" in z]
    # W3: zweite Zeile ist die Kopfzeile, ihren Aufbau prueft test_cockpit_link_in_der_kopfzeile.
    assert len(zeilen) == 2
    assert [z for z in zeilen if not z.startswith('<header class="cmd">')] == [
        '{{ if eq $id "vg_ideen" }}<a href="http://127.0.0.1:47931/" target="_blank" '
        'rel="noopener">Ideen-Eingang ↗</a>{{ end }}']
    assert "Ideen-Sammelstelle #2618 ansehen ↗" in text and "titel: 'Ideen unter #2618'" in text


def test_cockpit_link_in_der_kopfzeile():
    text = (WURZEL / "tools" / "cockpit" / "glance.yml").read_text(encoding="utf-8")
    koepfe = [z for z in text.splitlines() if '<header class="cmd">' in z]
    assert len(koepfe) == 1
    leisten = re.findall(r'<span class="lk">(.*?)</span>', koepfe[0])
    assert len(leisten) == 1
    links = re.findall(r'<a ([^>]*)>([^<]*)</a>', leisten[0])
    assert [name for _, name in links] == ["Grafana ↗", "Langfuse ↗", "Ideen-Eingang ↗"]
    assert links[2][0] == 'href="http://127.0.0.1:47931/" target="_blank" rel="noopener"'
    assert koepfe[0].count("127.0.0.1:47931") == 1
