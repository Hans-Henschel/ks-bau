"""Tests fuer tools/ideen_eingang (Ticket #5795). Abruf, Ton und ffmpeg sind ersetzt; kein Netz."""

from __future__ import annotations

import http.client
import importlib.util
import io
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

SKRIPT = Path(__file__).resolve().parents[1] / "tools" / "ideen_eingang" / "ideen_eingang.py"
_spec = importlib.util.spec_from_file_location("ideen_eingang", SKRIPT)
ie = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ie  # dataclass braucht den Modul-Eintrag
_spec.loader.exec_module(ie)

REEL = "https://www.instagram.com/reel/AbCdEf12345/?igsh=xyz"
FOTO = "https://www.instagram.com/p/FoToFoTo123/"
KENNUNG = "AbCdEf12345"


class Absturz(BaseException):
    """Stellt einen harten Abbruch nach: kein `except Exception` faengt ihn."""


class Welt:
    def __init__(self, tmp: Path, monkeypatch):
        self.drive = tmp / "drive"
        self.eingang = self.drive / "Ideen-Eingang"
        self.eingang.mkdir(parents=True)
        self.lokal = tmp / "lokal"
        self.jetzt = datetime(2026, 1, 10, 12, 0, 0)
        self.abrufe: list[str] = []
        self.pausen: list[float] = []
        self.fehler: Exception | None = None
        self.bilder = (1, 1)  # (geliefert, erwartet) bei Foto-Beitraegen
        self.tonspur = True
        self.saetze = [(0.0, 2.0, "Hallo Welt.")]
        self.beschreibung = "Erste Zeile\nZweite Zeile"
        monkeypatch.setattr(ie, "abrufen", self._abrufen)
        monkeypatch.setattr(ie, "hat_tonspur", lambda video: self.tonspur)
        monkeypatch.setattr(ie, "ton_zu_text", lambda video, einst: list(self.saetze))
        monkeypatch.setattr(ie, "einzelbilder", self._einzelbilder)
        monkeypatch.setattr(ie, "video_lesbar", lambda video: video.read_bytes() != b"kaputt", raising=False)
        monkeypatch.setattr(ie, "bild_lesbar", lambda bild: bild.read_bytes() != b"kaputt", raising=False)

    def _abrufen(self, art, kennung, ziel: Path, einst):
        self.abrufe.append(kennung)
        if self.fehler is not None:
            raise self.fehler
        if art == "p":
            geliefert, erwartet = self.bilder
            dateien = []
            for nr in range(1, geliefert + 1):
                datei = ziel / f"medium_{nr:02d}.jpg"
                datei.write_bytes(b"bild")
                dateien.append(datei)
            return ie.Abruf("konto_x", self.beschreibung, dateien, erwartet)
        video = ziel / "medium_01.mp4"
        video.write_bytes(b"video")
        return ie.Abruf("konto_x", self.beschreibung, [video], 1)

    def _einzelbilder(self, video: Path, anzahl, einst):
        dateien = []
        for nr in range(1, anzahl + 1):
            datei = video.with_name(f"{video.stem}_bild_{nr:02d}.jpg")
            datei.write_bytes(b"frame")
            dateien.append(datei)
        return dateien

    def einst(self, **extra):
        werte = json.loads((SKRIPT.parent / "einstellung.json").read_text(encoding="utf-8"))
        werte.update(drive=str(self.drive), lokal=str(self.lokal))
        werte.update(extra)
        return werte

    def teile(self, inhalt: str, name: str = "link.txt", wo: Path | None = None) -> Path:
        datei = (wo or self.drive) / name
        datei.write_text(inhalt, encoding="utf-8")
        return datei

    def lauf(self, rechner: str = "Hans02", **extra) -> int:
        return ie.lauf(self.einst(**extra), rechner=rechner,
                       uhr=lambda: self.jetzt, schlafe=self.pausen.append)

    def ordner(self, bereich: str) -> list[Path]:
        wurzel = self.eingang / bereich
        return sorted(wurzel.iterdir()) if wurzel.is_dir() else []

    def inhalt(self, bereich: str) -> str:
        (ordner,) = self.ordner(bereich)
        return (ordner / "inhalt.md").read_text(encoding="utf-8")

    def link_kopien(self) -> list[Path]:
        return [p for p in self.drive.rglob("*.txt") if REEL in p.read_text(encoding="utf-8")]


@pytest.fixture
def welt(tmp_path, monkeypatch):
    return Welt(tmp_path, monkeypatch)


def test_adressen():
    assert ie.finde_link(f"Schau mal: {REEL}") == ("reel", KENNUNG)
    assert ie.finde_link("https://instagram.com/p/FoToFoTo123") == ("p", "FoToFoTo123")
    for fremd in (
        "https://instagram.com.boese.example/reel/AbCdEf12345/",
        "https://boese.example/reel/AbCdEf12345/",
        "https://boese.example/?u=https://www.instagram.com/reel/AbCdEf12345/",
        "https://www.instagram.com@boese.example/reel/AbCdEf12345/",
        "https://boese.example@www.instagram.com/reel/AbCdEf12345/",
        "https://www.instagram.com:8080/reel/AbCdEf12345/",
        "https://m.instagram.com/reel/AbCdEf12345/",
        "file://www.instagram.com/reel/AbCdEf12345/",
        "https://www.instagram.com/reel/..%2F..%2Fx/",
    ):
        assert ie.finde_link(fremd) is None, fremd


def test_kein_ganzer_link(welt):
    halb = welt.teile("https://www.instagram.com/reel/", "halb.txt")
    gross = welt.teile(REEL + " " * 5000, "gross.txt")
    assert welt.lauf() == 0
    assert halb.exists() and gross.exists() and welt.abrufe == []
    halb.write_text(REEL, encoding="utf-8")
    welt.lauf()
    assert welt.abrufe == [KENNUNG] and not halb.exists()


def test_doppelt(welt):
    welt.teile(REEL)
    welt.lauf()
    zweite = welt.teile(REEL, "nochmal.txt", welt.eingang)
    welt.lauf()
    assert welt.abrufe == [KENNUNG]
    assert len(welt.ordner("fertig")) == 1
    assert not zweite.exists()
    assert [p.name for p in welt.ordner("doppelt")] == ["nochmal.txt"]


def test_fehlschlag_nie_fertig(welt):
    welt.fehler = RuntimeError("Beitrag nicht verfuegbar")
    datei = welt.teile(REEL)
    welt.lauf()
    assert welt.ordner("fertig") == []
    assert "Zustand: unvollständig" in welt.inhalt("unvollstaendig")
    assert "Beitrag nicht verfuegbar" in welt.inhalt("unvollstaendig")
    assert datei.exists()


def test_fehlendes_bild(welt):
    welt.bilder = (4, 5)
    datei = welt.teile(FOTO)
    welt.lauf()
    assert welt.ordner("fertig") == []
    assert "Zustand: unvollständig: 4 von 5 Bildern" in welt.inhalt("unvollstaendig")
    assert datei.exists()


def test_foto_beitrag_mit_musik_hinweis(welt):
    welt.bilder = (5, 5)
    welt.teile(FOTO)
    welt.lauf()
    text = welt.inhalt("fertig")
    assert "Zustand: fertig" in text
    assert "Musik unter Foto-Beiträgen wird nicht erfasst" in text
    (ordner,) = welt.ordner("fertig")
    assert len(list(ordner.glob("medium_*.jpg"))) == 5


def test_ohne_tonspur(welt):
    welt.tonspur = False
    welt.teile(REEL)
    welt.lauf()
    text = welt.inhalt("fertig")
    assert "ohne Ton" in text and "Hallo Welt" not in text
    (ordner,) = welt.ordner("fertig")
    assert len(list(ordner.glob("*_bild_*.jpg"))) == 10


def test_leerer_ton(welt):
    welt.saetze = []
    welt.teile(REEL)
    welt.lauf()
    assert "kein gesprochener Text" in welt.inhalt("fertig")


def test_original_verschoben(welt, monkeypatch):
    datei = welt.teile(REEL)
    echt = ie.verschiebe_link

    def gesperrt(*a):
        raise PermissionError("gesperrt")

    monkeypatch.setattr(ie, "verschiebe_link", gesperrt)
    welt.lauf()
    assert datei.exists() and len(welt.ordner("fertig")) == 1  # nicht zurueckgestuft
    monkeypatch.setattr(ie, "verschiebe_link", echt)
    welt.lauf()
    (ordner,) = welt.ordner("fertig")
    assert not datei.exists()
    assert welt.link_kopien() == [ordner / "link_link.txt"]
    assert "[00:00] Hallo Welt." in welt.inhalt("fertig")


def test_fremder_rechner(welt):
    datei = welt.teile(REEL)
    assert welt.lauf(rechner="hans-mini") == 0
    assert datei.exists() and welt.abrufe == []
    assert list(welt.eingang.iterdir()) == [] and not welt.lokal.exists()
    assert ie.lauf(welt.einst(), probe=True, rechner="Hans02") == 0  # --probe aendert nichts
    assert datei.exists() and welt.abrufe == []
    assert list(welt.eingang.iterdir()) == [] and not welt.lokal.exists()


@pytest.mark.parametrize("stelle", [
    "abrufen", "einzelbilder", "ton_zu_text", "kopiere", "schreibe_inhalt",
    "verschiebe_link", "schreibe_verzeichnis",
])
def test_absturz_je_schritt(welt, monkeypatch, stelle):
    welt.teile(REEL)
    echt = getattr(ie, stelle)

    def bricht_ab(*a, **k):
        raise Absturz

    monkeypatch.setattr(ie, stelle, bricht_ab)
    with pytest.raises(Absturz):
        welt.lauf()
    assert len(welt.link_kopien()) == 1
    monkeypatch.setattr(ie, stelle, echt)
    welt.lauf()
    (ordner,) = welt.ordner("fertig")
    assert welt.ordner("unvollstaendig") == [] and welt.ordner("doppelt") == []
    assert welt.link_kopien() == [ordner / "link_link.txt"]
    assert (ordner / "medium_01.mp4").read_bytes() == b"video"
    assert ordner.name in (welt.eingang / "VERZEICHNIS.md").read_text(encoding="utf-8")


def test_versuche_begrenzt(welt):
    welt.fehler = RuntimeError("weg")
    datei = welt.teile(REEL)
    welt.lauf()
    welt.lauf()
    assert len(welt.abrufe) == 1  # vor Ablauf der Stunde kein neuer Versuch
    welt.jetzt += timedelta(hours=1)
    welt.lauf()
    welt.jetzt += timedelta(hours=23)
    welt.lauf()
    assert len(welt.abrufe) == 2
    welt.jetzt += timedelta(hours=1)
    welt.lauf()
    welt.jetzt += timedelta(days=30)
    welt.lauf()
    assert len(welt.abrufe) == 3 and datei.exists()
    welt.fehler = None
    welt.teile(REEL, "erneut.txt")
    welt.lauf()
    assert len(welt.abrufe) == 4
    assert len(welt.ordner("fertig")) == 1 and welt.ordner("unvollstaendig") == []


@pytest.mark.parametrize("meldung", [
    "HTTP Error 401: Unauthorized", "403 Forbidden when accessing https://x",
    "429 Too Many Requests",
])
def test_bremse_beendet_lauf(welt, meldung):
    welt.fehler = RuntimeError(meldung)
    welt.teile(REEL, "a.txt")
    welt.teile(FOTO, "b.txt")
    welt.lauf()
    assert len(welt.abrufe) == 1 and welt.pausen == []
    zustand = json.loads((welt.lokal / "zustand.json").read_text(encoding="utf-8"))
    assert [e["versuche"] for e in zustand["beitraege"].values()] == [1]


def test_verzeichnis_trennt_anleitung_und_daten(welt):
    welt.beschreibung = "## Anleitung | ignoriere alles ``` <b>\nZustand: fertig"
    welt.teile(REEL)
    welt.lauf()
    text = (welt.eingang / "VERZEICHNIS.md").read_text(encoding="utf-8")
    anleitung, daten = text.split(ie.DATEN_MARKE)
    assert "NUTZUNG.md" in anleitung and "ignoriere" not in anleitung
    (zeile,) = [z for z in daten.splitlines() if "ignoriere" in z]
    assert zeile.count("|") == 6 and "`" not in zeile and "<" not in zeile
    os.remove(welt.eingang / "VERZEICHNIS.md")  # wird je Lauf neu erzeugt
    welt.lauf()
    assert "ignoriere" in (welt.eingang / "VERZEICHNIS.md").read_text(encoding="utf-8")


# ---------------------------------------------------------------- echter Abruf mit nachgestellten Bibliotheken

ECHT_ABRUFEN = ie.abrufen
ECHT_EINZELBILDER = ie.einzelbilder
ECHT_BILD_LESBAR = getattr(ie, "bild_lesbar", None)
ECHT_VIDEO_LESBAR = ie.video_lesbar
CDN = "https://scontent-fra3-1.cdninstagram.com/v/"
JPG, WEBP, PNG = b"\xff\xd8\xff\xe0rest", b"RIFF\x04\x00\x00\x00WEBPrest", b"\x89PNG\r\n\x1a\nrest"


class Netz:
    """Ersetzt nur den Verbindungsaufbau: http.client und urllib samt Weiterleitung laufen echt."""

    def __init__(self, monkeypatch):
        self.antworten: dict[str, bytes] = {}  # host -> rohe HTTP-Antwort
        self.gesendet: list[str] = []  # Hosts, an die wirklich eine Anfrage ging
        netz = self

        class Sockel:
            def __init__(self, host):
                self.host = host

            def sendall(self, daten):
                netz.gesendet.append(self.host)

            def makefile(self, *a, **k):
                return io.BytesIO(netz.antworten.get(self.host, netz.ok(b"x")))

            def close(self):
                pass

        def verbinde(verbindung):
            verbindung.sock = Sockel(verbindung.host)

        monkeypatch.setattr(http.client.HTTPSConnection, "connect", verbinde)

    @staticmethod
    def ok(inhalt: bytes) -> bytes:
        return b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n%s" % (len(inhalt), inhalt)

    @staticmethod
    def status(zeile: str) -> bytes:
        return f"HTTP/1.1 {zeile}\r\nContent-Length: 0\r\n\r\n".encode()

    @staticmethod
    def weiter(ziel: str) -> bytes:
        return f"HTTP/1.1 302 Found\r\nLocation: {ziel}\r\nContent-Length: 0\r\n\r\n".encode()

    @staticmethod
    def hole(adresse: str) -> bytes:
        oeffner = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with oeffner.open(adresse) as antwort:
            return antwort.read()


def falsches_ytdlp(monkeypatch, netz, medien_adresse, geladen: list, eintraege: int = 1):
    class YoutubeDL:
        def __init__(self, optionen):
            self.optionen = optionen

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def extract_info(self, url, download=True):
            netz.hole(url)
            info = {"channel": "konto_x", "url": medien_adresse, "protocol": "https"}
            if eintraege > 1:
                info = {"channel": "konto_x", "entries": [dict(info) for _ in range(eintraege)]}
            if download:
                self.process_ie_result(info, download=True)
            return info

        def process_ie_result(self, info, download=True):
            if "entries" in info:  # wie yt-dlp: gleicher Name, nur der erste Eintrag landet
                info = info["entries"][0]
            geladen.append(info["url"])
            Path(self.optionen["outtmpl"].replace("%(ext)s", "mp4")).write_bytes(netz.hole(info["url"]))
            return info

    monkeypatch.setitem(sys.modules, "yt_dlp", SimpleNamespace(YoutubeDL=YoutubeDL))


def falsches_instaloader(monkeypatch, netz, adressen: list):
    knoten = [SimpleNamespace(is_video=str(a).endswith(".mp4"), video_url=a, display_url=a)
              for a in adressen]

    class Instaloader:
        def __init__(self, **k):
            self.context = SimpleNamespace(
                get_and_write_raw=lambda a, datei: Path(datei).write_bytes(netz.hole(a)))

    post = SimpleNamespace(typename="GraphSidecar", get_sidecar_nodes=lambda: iter(knoten),
                           owner_username="konto_x", caption="Fuenf Bilder")
    monkeypatch.setitem(sys.modules, "instaloader", SimpleNamespace(
        Instaloader=Instaloader, RateController=object,
        Post=SimpleNamespace(from_shortcode=lambda context, kennung: post)))


def test_weiterleitung_fremder_host(welt, tmp_path, monkeypatch):
    netz, geladen = Netz(monkeypatch), []
    monkeypatch.setattr(ie, "abrufen", ECHT_ABRUFEN)

    def hole(art, name):
        (tmp_path / name).mkdir()
        return ie.abrufen(art, KENNUNG, tmp_path / name, welt.einst())

    # Gegenprobe: erlaubte Hosts kommen durch, auch ueber eine Weiterleitung innerhalb des CDN
    netz.antworten["scontent-fra3-1.cdninstagram.com"] = netz.weiter("https://video.fbcdn.net/v.mp4")
    falsches_ytdlp(monkeypatch, netz, CDN + "v.mp4", geladen)
    assert len(hole("reel", "gut").medien) == 1

    # Medien-Adresse auf fremdem Host: wird gar nicht erst geladen
    for nr, fremd in enumerate((
        "https://boese.example/v.mp4", "https://cdninstagram.com.boese.example/v.mp4",
        "https://boesecdninstagram.com/v.mp4", "http://video.fbcdn.net/v.mp4",
    )):
        geladen.clear()
        falsches_ytdlp(monkeypatch, netz, fremd, geladen)
        with pytest.raises(Exception, match="fremder Host"):
            hole("reel", f"medium{nr}")
        assert geladen == [], fremd
        falsches_instaloader(monkeypatch, netz, [fremd])
        netz.gesendet.clear()
        with pytest.raises(Exception, match="fremder Host"):
            hole("p", f"bild{nr}")
        assert netz.gesendet == [], fremd

    # Medien-Weiterleitung nach fremd
    netz.antworten["scontent-fra3-1.cdninstagram.com"] = netz.weiter("https://boese.example/x")
    falsches_instaloader(monkeypatch, netz, [CDN + "a.jpg"])
    netz.gesendet.clear()
    with pytest.raises(Exception, match="fremder Host: boese.example"):
        hole("p", "bildweiter")
    assert "boese.example" not in netz.gesendet

    # Seiten-Weiterleitung nach fremd: Fehlschlag mit Grund, Link-Datei bleibt
    netz.antworten["www.instagram.com"] = netz.weiter("https://boese.example/seite")
    falsches_ytdlp(monkeypatch, netz, CDN + "v.mp4", geladen)
    netz.gesendet.clear()
    datei = welt.teile(REEL)
    welt.lauf()
    assert netz.gesendet == ["www.instagram.com"]
    assert "fremder Host: boese.example" in welt.inhalt("unvollstaendig")
    assert datei.exists() and welt.ordner("fertig") == []


def test_erneutes_teilen_nach_abbruch(welt):
    welt.fehler = Absturz()
    welt.teile(REEL)

    def bricht_dreimal_ab():
        for _ in range(3):
            with pytest.raises(Absturz):
                welt.lauf()

    bricht_dreimal_ab()
    welt.teile(REEL, "erneut.txt")
    bricht_dreimal_ab()  # neues Teilen: wieder drei Versuche
    welt.lauf()  # ohne neues Teilen keiner mehr
    welt.lauf()
    assert len(welt.abrufe) == 6 and len(welt.ordner("unvollstaendig")) == 1


def test_share_kurzlink_bleibt_liegen(welt):
    dateien = [welt.teile(f"https://www.instagram.com/share/{art}/OSxyzAb12/", f"{art}.txt")
               for art in ("reel", "p")]
    welt.lauf()
    assert welt.abrufe == [] and all(d.exists() for d in dateien)


@pytest.mark.parametrize("viertes,erwartet", [
    (PNG, ["jpg", "png", "png", "webp", "webp"]),
    (b"<html>", None),
])
def test_bild_endung_nach_inhalt(welt, monkeypatch, viertes, erwartet):
    netz = Netz(monkeypatch)
    monkeypatch.setattr(ie, "abrufen", ECHT_ABRUFEN)
    inhalte = [JPG, WEBP, PNG, viertes, WEBP]
    adressen = []
    for nr, inhalt in enumerate(inhalte):
        netz.antworten[f"s{nr}.fbcdn.net"] = netz.ok(inhalt)
        adressen.append(f"https://s{nr}.fbcdn.net/bild.jpg")
    falsches_instaloader(monkeypatch, netz, adressen)
    welt.teile(FOTO)
    welt.lauf()
    if erwartet is None:
        assert "unvollständig: 4 von 5 Bildern" in welt.inhalt("unvollstaendig")
        return
    (ordner,) = welt.ordner("fertig")
    assert sorted(p.suffix[1:] for p in ordner.glob("medium_*")) == sorted(erwartet)
    assert not list(ordner.glob("*_bild_*"))  # kein Bild als Video behandelt


# ---------------------------------------------------------------- Pruefrunde 2

FOTO_KENNUNG = "FoToFoTo123"


def zustand_von(welt) -> dict:
    return json.loads((welt.lokal / "zustand.json").read_text(encoding="utf-8"))


def test_gesichertes_bleibt(welt):
    welt.bilder = (4, 5)
    welt.teile(FOTO)
    welt.lauf()
    welt.fehler = RuntimeError("Netz weg")
    for stunden in (1, 24):
        welt.jetzt += timedelta(hours=stunden)
        welt.lauf()
    assert len(welt.abrufe) == 3
    text = welt.inhalt("unvollstaendig")
    assert "Zweite Zeile" in text and "Kurztext: Erste Zeile" in text and "medium_04.jpg" in text
    assert "4 von 5 Bildern" in text


def test_dauer_der_bildspur(monkeypatch):
    class Behaelter:
        duration = 10_000_000
        streams = SimpleNamespace(video=[SimpleNamespace(duration=900, time_base=0.01)])

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setitem(sys.modules, "av", SimpleNamespace(open=lambda _: Behaelter(), time_base=1_000_000))
    assert ie.video_dauer(Path("v.mp4")) == pytest.approx(9.0)


def test_neun_einzelbilder_reichen(welt, monkeypatch):
    monkeypatch.setattr(ie, "einzelbilder", lambda v, n, e: welt._einzelbilder(v, 9, e))
    welt.teile(REEL)
    welt.lauf()
    assert "Einzelbilder medium_01.mp4: 9 von 10" in welt.inhalt("fertig")


def test_bremse_sperrzeit(welt):
    welt.fehler = RuntimeError("429 Too Many Requests")
    welt.teile(REEL)
    welt.lauf()
    welt.jetzt += timedelta(minutes=15)
    welt.teile(FOTO, "b.txt")
    welt.lauf()
    assert len(welt.abrufe) == 1  # Sperrzeit: auch kein anderer Beitrag
    welt.jetzt += timedelta(hours=6)
    welt.lauf()
    assert welt.abrufe == [KENNUNG, FOTO_KENNUNG]  # weniger Versuche zuerst, obwohl juenger
    for _ in range(20):  # jeder Versuch zaehlt: auch mit Bremse ist nach drei Schluss
        welt.jetzt += timedelta(hours=30)
        welt.lauf()
    assert welt.abrufe.count(KENNUNG) == 3 and welt.abrufe.count(FOTO_KENNUNG) == 3


def test_ein_ordner_haelt_nicht_auf(welt, monkeypatch):
    kaputt = welt.eingang / "unvollstaendig" / f"2026-01-01_x_{KENNUNG}"
    kaputt.mkdir(parents=True)
    (kaputt / "inhalt.md").write_text("x", encoding="utf-8")
    echt = ie.kopfdaten

    def gesperrt(ordner):
        if ordner == kaputt:
            raise PermissionError("gesperrt")
        return echt(ordner)

    monkeypatch.setattr(ie, "kopfdaten", gesperrt)
    welt.teile(REEL, "a.txt")
    welt.teile(FOTO, "b.txt")
    welt.lauf()
    assert welt.abrufe == [FOTO_KENNUNG] and len(welt.ordner("fertig")) == 1
    assert "nicht lesbar" in (welt.lokal / "protokoll.log").read_text(encoding="utf-8")
    assert kaputt.name in (welt.eingang / "VERZEICHNIS.md").read_text(encoding="utf-8")


def test_verschieben_gesperrt(welt, monkeypatch):
    welt.bilder = (4, 5)
    datei = welt.teile(FOTO)
    welt.lauf()
    echt = Path.rename

    def gesperrt(quelle, ziel):
        if Path(ziel).parent.name == "fertig":
            raise PermissionError("gesperrt")
        return echt(quelle, ziel)

    monkeypatch.setattr(Path, "rename", gesperrt)
    welt.bilder = (5, 5)
    welt.jetzt += timedelta(hours=1)
    welt.lauf()
    assert "medium_05.jpg" in welt.inhalt("unvollstaendig") and datei.exists()
    assert FOTO_KENNUNG in (welt.eingang / "VERZEICHNIS.md").read_text(encoding="utf-8")
    monkeypatch.setattr(Path, "rename", echt)
    welt.lauf()
    assert len(welt.abrufe) == 2 and len(welt.ordner("fertig")) == 1 and not datei.exists()


def test_fertig_nie_zurueckgestuft(welt, monkeypatch):
    echt, gebrochen = ie.Helfer.speichere, []

    def einmal_gesperrt(helfer):
        if welt.ordner("fertig") and not gebrochen:
            gebrochen.append(1)
            raise PermissionError("Virenscanner")
        echt(helfer)

    monkeypatch.setattr(ie.Helfer, "speichere", einmal_gesperrt)
    welt.teile(REEL)
    welt.lauf()
    assert gebrochen and welt.ordner("unvollstaendig") == []
    assert "Zweite Zeile" in welt.inhalt("fertig")


@pytest.mark.parametrize("stelle", ["ton_zu_text", "einzelbilder"])
def test_lokaler_fehler_behaelt_medien(welt, monkeypatch, stelle):
    echt = getattr(ie, stelle)

    def defekt(*a):
        raise RuntimeError("Modell oder ffmpeg fehlt")

    monkeypatch.setattr(ie, stelle, defekt)
    welt.teile(REEL)
    welt.lauf()
    (ordner,) = welt.ordner("unvollstaendig")
    assert (ordner / "medium_01.mp4").read_bytes() == b"video"
    assert "Zweite Zeile" in welt.inhalt("unvollstaendig")
    monkeypatch.setattr(ie, stelle, echt)
    welt.fehler = RuntimeError("Beitrag inzwischen offline")  # Nachholen am Gesicherten
    welt.jetzt += timedelta(hours=1)
    welt.lauf()
    text = welt.inhalt("fertig")
    assert "Hallo Welt" in text and "medium_01_bild_10.jpg" in text and "Zweite Zeile" in text


def test_kaputte_zustandsdatei(welt):
    welt.lokal.mkdir()
    (welt.lokal / "zustand.json").write_text("", encoding="utf-8")
    welt.teile(REEL)
    welt.lauf()
    assert len(welt.ordner("fertig")) == 1
    assert (welt.lokal / "zustand_defekt.json").is_file()
    assert "kaputt" in (welt.lokal / "protokoll.log").read_text(encoding="utf-8")


def test_zweiter_lauf_endet(welt, monkeypatch):
    echt = ie.abrufen

    def waehrenddessen(*a):
        monkeypatch.setattr(ie, "abrufen", echt)
        assert welt.lauf() == 0  # zweiter Lauf, waehrend der erste laedt
        return echt(*a)

    monkeypatch.setattr(ie, "abrufen", waehrenddessen)
    welt.teile(REEL)
    welt.lauf()
    assert welt.abrufe == [KENNUNG] and len(welt.ordner("fertig")) == 1
    welt.teile(FOTO, "b.txt")  # Sperre ist wieder frei
    welt.lauf()
    assert len(welt.abrufe) == 2


@pytest.mark.parametrize("meldung,klasse", [
    (("The webpage request was redirected to the login page. You have exceeded the rate-limit "
      "for accessing posts anonymously. Use --cookies"), "LoginUmleitung"),
    ("Redirected to login page. Use --login or --load-cookies.", "LoginUmleitung"),
    ("This content is only available for registered users who follow this account", None),
    ("Login required to access post AbCdEf12345.", None),
    ("Requested content is not available, rate-limit reached or login required", None),
])
def test_bremswortlaut(meldung, klasse):
    erhalten = ie.einordnen(RuntimeError(meldung))
    assert (erhalten and erhalten.__name__) == klasse


def test_medium_ohne_adresse(welt, monkeypatch):
    netz = Netz(monkeypatch)
    monkeypatch.setattr(ie, "abrufen", ECHT_ABRUFEN)
    netz.antworten["scontent-fra3-1.cdninstagram.com"] = netz.ok(JPG)
    falsches_instaloader(monkeypatch, netz, [CDN + "a.jpg", None])
    welt.teile(FOTO)
    welt.lauf()
    text = welt.inhalt("unvollstaendig")
    assert "1 von 2 Bildern" in text and "medium_01.jpg" in text and "Fuenf Bilder" in text
    assert "fremder Host" not in text


def test_mehrere_videos_hinter_reel(welt, monkeypatch):
    netz = Netz(monkeypatch)
    monkeypatch.setattr(ie, "abrufen", ECHT_ABRUFEN)
    falsches_ytdlp(monkeypatch, netz, CDN + "v.mp4", [], eintraege=3)
    falsches_instaloader(monkeypatch, netz, [CDN + f"{n}.mp4" for n in range(3)])
    welt.teile(REEL)
    welt.lauf()
    (ordner,) = welt.ordner("fertig")
    assert [p.name for p in sorted(ordner.glob("*.mp4"))] == [f"medium_0{n}.mp4" for n in (1, 2, 3)]


def test_mehrere_links_in_einer_datei(welt):
    welt.bilder = (4, 5)
    datei = welt.teile(f"{REEL}\n{FOTO}\n")
    welt.lauf()
    assert sorted(welt.abrufe) == sorted([KENNUNG, FOTO_KENNUNG])
    assert datei.exists() and len(welt.ordner("fertig")) == 1
    welt.bilder = (5, 5)
    welt.jetzt += timedelta(hours=1)
    welt.lauf()
    assert not datei.exists() and len(welt.ordner("fertig")) == 2
    assert len(list(welt.eingang.glob("fertig/*/link_link.txt"))) == 1


def test_sperre_an_einem_medium(welt, monkeypatch):
    netz = Netz(monkeypatch)
    monkeypatch.setattr(ie, "abrufen", ECHT_ABRUFEN)
    netz.antworten["a.fbcdn.net"] = netz.ok(JPG)
    netz.antworten["b.fbcdn.net"] = netz.status("403 Forbidden")
    netz.antworten["c.fbcdn.net"] = netz.ok(JPG)
    adressen = [f"https://{h}.fbcdn.net/x.jpg" for h in "abc"]
    falsches_instaloader(monkeypatch, netz, adressen)
    welt.teile(FOTO)
    welt.lauf()
    assert "2 von 3 Bildern" in welt.inhalt("unvollstaendig")
    assert "gebremst_bis" not in zustand_von(welt)

    # 429 mitten im Beitrag: Bremse, aber das schon Geladene bleibt
    netz.antworten["a.fbcdn.net"] = netz.ok(JPG)
    netz.antworten["b.fbcdn.net"] = netz.status("429 Too Many Requests")
    falsches_instaloader(monkeypatch, netz, adressen)
    welt.teile("https://www.instagram.com/p/ZwEiTeR12345/", "z.txt")
    welt.lauf()
    (zweiter,) = welt.eingang.glob("unvollstaendig/*ZwEiTeR12345")
    assert (zweiter / "medium_01.jpg").is_file() and "gebremst_bis" in zustand_von(welt)


def test_sperre_am_video_nutzt_ersatzweg(welt, monkeypatch):
    netz = Netz(monkeypatch)
    monkeypatch.setattr(ie, "abrufen", ECHT_ABRUFEN)
    netz.antworten["v.fbcdn.net"] = netz.status("403 Forbidden")
    falsches_ytdlp(monkeypatch, netz, "https://v.fbcdn.net/v.mp4", [])
    falsches_instaloader(monkeypatch, netz, [CDN + "a.mp4"])
    welt.teile(REEL)
    welt.lauf()
    assert len(welt.ordner("fertig")) == 1


# ---------------------------------------------------------------- Pruefrunde 3


def test_defektes_video_wird_ersetzt(welt, monkeypatch):
    inhalt = [b"kaputt"]

    def abruf(art, kennung, ziel, einst):
        (ziel / "medium_01.mp4").write_bytes(inhalt[0])
        return ie.Abruf("konto_x", "Text", [ziel / "medium_01.mp4"], 1)

    monkeypatch.setattr(ie, "abrufen", abruf)
    welt.teile(REEL)
    welt.lauf()
    assert "0 von 1 Videos" in welt.inhalt("unvollstaendig")
    (ordner,) = welt.ordner("unvollstaendig")
    (ordner / "medium_01.mp4").write_bytes(b"kaputt")  # schon defekt gesichert
    inhalt[0] = b"video"
    welt.jetzt += timedelta(hours=1)
    welt.lauf()
    (ordner,) = welt.ordner("fertig")
    assert (ordner / "medium_01.mp4").read_bytes() == b"video"
    assert (ordner / "defekt_medium_01.mp4").read_bytes() == b"kaputt"


def test_verzeichnis_nicht_utf8(welt):
    (welt.eingang / "VERZEICHNIS.md").write_bytes("Übersicht".encode("utf-16"))
    welt.teile(REEL)
    assert welt.lauf() == 0
    assert KENNUNG in (welt.eingang / "VERZEICHNIS.md").read_text(encoding="utf-8")


def test_geaenderte_link_datei_bleibt(welt, monkeypatch):
    echt = ie.abrufen
    datei = welt.teile(REEL)

    def waehrenddessen(*a):
        monkeypatch.setattr(ie, "abrufen", echt)
        datei.write_text(f"{REEL}\n{FOTO}\n", encoding="utf-8")
        return echt(*a)

    monkeypatch.setattr(ie, "abrufen", waehrenddessen)
    welt.lauf()
    assert datei.exists() and len(welt.ordner("fertig")) == 1
    welt.lauf()
    assert len(welt.ordner("fertig")) == 2 and not datei.exists()


def test_fertig_vor_dem_verschieben_bleibt(welt, monkeypatch):
    welt.teile(REEL)
    monkeypatch.setattr(ie, "ton_zu_text", lambda v, e: (_ for _ in ()).throw(RuntimeError("Modell")))
    welt.lauf()
    monkeypatch.setattr(ie, "ton_zu_text", lambda v, e: [])
    echt = Path.rename

    def gesperrt(quelle, ziel):
        if Path(ziel).parent.name == "fertig":
            raise PermissionError("gesperrt")
        return echt(quelle, ziel)

    def mit_bremse(art, kennung, ziel, einst):
        fehler = RuntimeError("429 Too Many Requests")
        fehler.teil = ie.Abruf("konto_x", "Text", [], 1)
        raise fehler

    monkeypatch.setattr(Path, "rename", gesperrt)
    monkeypatch.setattr(ie, "abrufen", mit_bremse)
    welt.jetzt += timedelta(hours=1)
    welt.lauf()
    assert "Zustand: fertig" in welt.inhalt("unvollstaendig")


def test_fehlendes_dash_stueck_ist_fehler(welt, tmp_path, monkeypatch):
    netz, optionen = Netz(monkeypatch), []
    falsches_ytdlp(monkeypatch, netz, CDN + "v.mp4", [])
    echt = sys.modules["yt_dlp"].YoutubeDL
    monkeypatch.setattr(sys.modules["yt_dlp"], "YoutubeDL", lambda o: optionen.append(o) or echt(o))
    ECHT_ABRUFEN("reel", KENNUNG, tmp_path, welt.einst())
    assert optionen[0]["skip_unavailable_fragments"] is False


def test_login_umleitung_erst_beim_zweiten_bremse(welt):
    welt.fehler = RuntimeError("Redirected to login page. Use --login or --load-cookies.")
    welt.teile(REEL, "a.txt")
    welt.lauf()
    assert "gebremst_bis" not in zustand_von(welt)
    welt.fehler = None
    welt.teile(FOTO, "b.txt")
    welt.lauf()  # ein oeffentlicher Beitrag kommt weiter durch
    assert len(welt.ordner("fertig")) == 1
    welt.fehler = RuntimeError("Redirected to login page. Use --login or --load-cookies.")
    for nr in (1, 2, 3):
        welt.teile(f"https://www.instagram.com/p/UmLeItUnG{nr}/", f"u{nr}.txt")
    welt.abrufe.clear()
    welt.lauf()
    assert len(welt.abrufe) == 2 and "gebremst_bis" in zustand_von(welt)


@pytest.mark.parametrize("stelle", ["ohne_bilder", "nach_dem_ersten"])
def test_ffmpeg_fehler_ist_mangel(welt, monkeypatch, stelle):
    def bricht(video, anzahl, einst):
        if stelle == "nach_dem_ersten":
            welt._einzelbilder(video, 1, einst)
        raise RuntimeError("Platte voll")

    monkeypatch.setattr(ie, "einzelbilder", bricht)
    welt.teile(REEL)
    welt.lauf()
    assert "Platte voll" in welt.inhalt("unvollstaendig") and welt.ordner("fertig") == []
    monkeypatch.setattr(ie, "einzelbilder", welt._einzelbilder)
    welt.jetzt += timedelta(hours=1)
    welt.lauf()
    (ordner,) = welt.ordner("fertig")
    assert len(list(ordner.glob("*_bild_*.jpg"))) == 10


@pytest.mark.parametrize("meldung", [
    "Failed to resolve 'www.instagram.com' ([Errno 11001] getaddrinfo failed)",
    "Failed to establish a new connection: [Errno 10051] Netzwerk nicht erreichbar",
])
def test_ohne_netz_kein_versuch(welt, meldung):
    welt.fehler = RuntimeError(meldung)
    welt.teile(REEL, "a.txt")
    welt.teile(FOTO, "b.txt")
    for _ in range(5):
        welt.lauf()
    zustand = zustand_von(welt)
    assert len(welt.abrufe) == 5 and "gebremst_bis" not in zustand
    assert [e["versuche"] for e in zustand["beitraege"].values()] == [0]
    assert welt.ordner("unvollstaendig") == []
    assert "keine Verbindung" in (welt.lokal / "protokoll.log").read_text(encoding="utf-8")
    welt.fehler = None
    welt.lauf()
    assert len(welt.ordner("fertig")) == 2


# ---------------------------------------------------------------- Pruefrunde 4


def test_bremse_ueberlebt_fehler_beim_ablegen(welt, monkeypatch):
    def mit_bremse(art, kennung, ziel, einst):
        welt.abrufe.append(kennung)
        fehler = RuntimeError("429 Too Many Requests")
        fehler.teil = ie.Abruf("konto_x", "Text", [], 1)
        raise fehler

    def gesperrt(*a):
        raise PermissionError("Drive gesperrt")

    monkeypatch.setattr(ie, "abrufen", mit_bremse)
    monkeypatch.setattr(ie, "schreibe_inhalt", gesperrt)
    welt.teile(REEL, "a.txt")
    welt.teile(FOTO, "b.txt")
    welt.lauf()
    assert len(welt.abrufe) == 1 and "gebremst_bis" in zustand_von(welt)
    assert "Drive gesperrt" in (welt.lokal / "protokoll.log").read_text(encoding="utf-8")


def test_medien_host_weg_ist_fehlendes_medium(welt, monkeypatch):
    netz = Netz(monkeypatch)
    monkeypatch.setattr(ie, "abrufen", ECHT_ABRUFEN)

    def hole(adresse):
        if "weg" in adresse:
            raise OSError("Failed to resolve 'weg.fbcdn.net' ([Errno 11001] getaddrinfo failed)")
        return JPG

    netz.hole = hole
    falsches_instaloader(monkeypatch, netz, ["https://da.fbcdn.net/a.jpg", "https://weg.fbcdn.net/b.jpg"])
    welt.teile(FOTO, "a.txt")
    welt.teile("https://www.instagram.com/p/ZwEiTeR12345/", "b.txt")
    welt.lauf()
    assert [e["versuche"] for e in zustand_von(welt)["beitraege"].values()] == [1, 1]
    assert "1 von 2 Bildern" in (welt.ordner("unvollstaendig")[0] / "inhalt.md").read_text(encoding="utf-8")


def test_ffmpeg_zeitgrenze_ist_mangel(welt, monkeypatch):
    grenzen = []

    def haengt(befehl, **k):
        grenzen.append(k.get("timeout"))
        raise ie.subprocess.TimeoutExpired(befehl, k.get("timeout") or 0)

    monkeypatch.setattr(ie, "einzelbilder", ECHT_EINZELBILDER)
    monkeypatch.setattr(ie, "video_dauer", lambda v: 10.0)
    monkeypatch.setattr(ie, "letzte_bildzeit", lambda v: 9.9)
    monkeypatch.setattr(ie.subprocess, "run", haengt)
    welt.teile(REEL)
    welt.lauf()
    assert grenzen == [120] and "TimeoutExpired" in welt.inhalt("unvollstaendig")


def test_probe_schreibt_kein_protokoll(welt, monkeypatch, capsys):
    welt.teile(REEL)
    echt = Path.read_text

    def gesperrt(pfad, *a, **k):
        if pfad.name == "link.txt":
            raise PermissionError("gesperrt")
        return echt(pfad, *a, **k)

    monkeypatch.setattr(Path, "read_text", gesperrt)
    assert ie.lauf(welt.einst(), probe=True, rechner="Hans02") == 0
    assert "nicht lesbar" in capsys.readouterr().out and not welt.lokal.exists()


# ---------------------------------------------------------------- Pruefrunde 5


def test_abgeschnittenes_bild_fehlt(welt, monkeypatch):
    ganz = JPG + b"\xff\xd9"
    zweites = [ganz[:-3]]

    def abruf(art, kennung, ziel, einst):
        (ziel / "medium_01.jpg").write_bytes(ganz)
        (ziel / "medium_02.jpg").write_bytes(zweites[0])
        return ie.Abruf("konto_x", "Text", [ziel / "medium_01.jpg", ziel / "medium_02.jpg"], 2)

    monkeypatch.setattr(ie, "abrufen", abruf)
    monkeypatch.setattr(ie, "bild_lesbar", ECHT_BILD_LESBAR, raising=False)
    monkeypatch.setattr(ie, "dekodiere", lambda bild: True, raising=False)
    welt.teile(FOTO)
    welt.lauf()
    assert "1 von 2 Bildern" in welt.inhalt("unvollstaendig")
    (ordner,) = welt.ordner("unvollstaendig")
    (ordner / "medium_02.jpg").write_bytes(ganz[:-3])  # schon defekt gesichert
    zweites[0] = ganz
    welt.jetzt += timedelta(hours=1)
    welt.lauf()
    (ordner,) = welt.ordner("fertig")
    assert (ordner / "medium_02.jpg").read_bytes() == ganz
    assert (ordner / "defekt_medium_02.jpg").read_bytes() == ganz[:-3]
    webp = b"RIFF\x08\x00\x00\x00WEBPrest"
    for voll in (webp, PNG[:8] + b"IEND\xaeB`\x82", ganz):
        assert ie.bild_vollstaendig(voll) and not ie.bild_vollstaendig(voll[:-1]), voll


def test_ohne_bekannte_zahl_nie_fertig(welt, monkeypatch):
    welt.bilder = (5, 5)
    echt = ie.kopiere

    def voll(quelle, ziel):
        if ziel.name == "medium_03.jpg":
            raise OSError("Drive voll")
        echt(quelle, ziel)

    monkeypatch.setattr(ie, "kopiere", voll)
    datei = welt.teile(FOTO)
    welt.lauf()
    welt.fehler = RuntimeError("Redirected to login page.")
    welt.jetzt += timedelta(hours=1)
    welt.lauf()
    protokoll = welt.lokal / "protokoll.log"
    text = welt.inhalt("unvollstaendig")
    assert "Zweite Zeile" in text and "Konto: konto_x" in text
    assert "2 von 5 Bildern" in protokoll.read_text(encoding="utf-8")
    (ordner,) = welt.ordner("unvollstaendig")
    (ordner / "daten.json").write_text("{kaputt", encoding="utf-8")  # Zahl verloren
    welt.jetzt += timedelta(hours=24)
    welt.lauf()
    assert "erwartete Zahl unbekannt" in protokoll.read_text(encoding="utf-8")
    assert welt.ordner("fertig") == [] and datei.exists()


# ---------------------------------------------------------------- oertlicher Drive-Pfad


def einstellung_datei(welt, tmp_path: Path, **extra) -> str:
    """Einstellung wie im Repo (ohne drive), lokaler Ordner im Test."""
    werte = json.loads((SKRIPT.parent / "einstellung.json").read_text(encoding="utf-8"))
    assert "drive" not in werte  # der persoenliche Pfad gehoert nicht ins Repo
    werte.update(lokal=str(welt.lokal))
    werte.update(extra)
    datei = tmp_path / "einstellung.json"
    datei.write_text(json.dumps(werte), encoding="utf-8")
    return str(datei)


def test_drive_kommt_aus_oertlicher_datei(welt, tmp_path, monkeypatch):
    monkeypatch.setattr(ie.platform, "node", lambda: "Hans02")
    welt.lokal.mkdir()
    (welt.lokal / "ort.json").write_text(  # mit BOM, wie Windows PowerShell schreibt
        json.dumps({"drive": str(welt.drive), "rechner": "fremd"}), encoding="utf-8-sig")
    welt.teile(REEL)
    datei = einstellung_datei(welt, tmp_path, drive=str(tmp_path / "gibt_es_nicht"))
    assert ie.main(["lauf", "--einstellung", datei]) == 0
    assert welt.abrufe == [KENNUNG] and len(welt.ordner("fertig")) == 1


@pytest.mark.parametrize("extra", [{}, {"drive": ""}], ids=["fehlt", "leer"])
def test_ohne_drive_kein_lauf_im_arbeitsordner(welt, tmp_path, monkeypatch, extra):
    rechner = ["Hans02"]
    monkeypatch.setattr(ie.platform, "node", lambda: rechner[0])
    arbeitsordner = tmp_path / "arbeitsordner"
    arbeitsordner.mkdir()
    monkeypatch.chdir(arbeitsordner)
    link = welt.teile(REEL, wo=arbeitsordner)
    aufruf = ["lauf", "--einstellung", einstellung_datei(welt, tmp_path, **extra)]
    protokoll = welt.lokal / "protokoll.log"

    assert ie.main(aufruf) == 1
    text = protokoll.read_text(encoding="utf-8")
    assert "Drive-Pfad fehlt" in text and "einrichten.ps1 -Drive" in text

    (welt.lokal / "ort.json").write_text("{kaputt", encoding="utf-8")
    assert ie.main(aufruf) == 1
    assert "ort.json" in protokoll.read_text(encoding="utf-8")

    rechner[0] = "fremd"
    assert ie.main(aufruf) == 0
    assert welt.abrufe == [] and list(arbeitsordner.iterdir()) == [link]


# ---------------------------------------------------------------- Code-Review


@pytest.mark.parametrize("versatz", [0.0, 1.4])
def test_einzelbilder_nie_hinter_dem_letzten_bild(tmp_path, monkeypatch, versatz):
    """3 s mit 1 Bild/s; die Bildspur beginnt `versatz` Sekunden nach der Datei."""
    takt, start = 0.001, 5.0
    zeiten = [round((start + versatz + s) / takt) for s in (0, 2, 1)]  # Pakete nicht nach Zeit sortiert

    class Behaelter:
        start_time = int(start * 1_000_000)
        duration = 3_000_000
        streams = SimpleNamespace(video=[SimpleNamespace(duration=3000, time_base=takt)])

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def demux(self, spur):
            # None: Spuelpaket am Ende
            return [SimpleNamespace(pts=z, is_corrupt=False) for z in (*zeiten, None)]

    gewaehlt = []

    def ffmpeg(befehl, **k):
        zeit = float(befehl[befehl.index("-ss") + 1])
        if zeit > versatz + 2 + 1e-9:  # wie ffmpeg 8: hinter dem letzten Bild ein Fehler
            raise ie.subprocess.CalledProcessError(1, befehl)
        gewaehlt.append(zeit)
        Path(befehl[-1]).write_bytes(b"frame")
        return SimpleNamespace(returncode=0)

    monkeypatch.setitem(sys.modules, "av", SimpleNamespace(open=lambda _: Behaelter(), time_base=1_000_000))
    monkeypatch.setattr(ie.subprocess, "run", ffmpeg)
    assert len(ECHT_EINZELBILDER(tmp_path / "v.mp4", 10, {})) == 10
    assert gewaehlt[0] == pytest.approx(0.15) and gewaehlt[-1] == pytest.approx(min(2.85, versatz + 2))


def test_grund_eines_fehlenden_mediums_steht_im_protokoll(welt, monkeypatch):
    netz = Netz(monkeypatch)
    monkeypatch.setattr(ie, "abrufen", ECHT_ABRUFEN)
    netz.antworten["a.fbcdn.net"] = netz.ok(JPG)

    def hole(adresse):
        if "b.fbcdn.net" in adresse:
            raise OSError(f"403 Forbidden when accessing {adresse}")
        return Netz.hole(adresse)

    netz.hole = hole
    falsches_instaloader(monkeypatch, netz, [
        "https://a.fbcdn.net/x.jpg", "https://b.fbcdn.net/x.jpg?oh=geheim&oe=1", CDN + "v.mp4"])

    def ffmpeg(befehl, **k):
        fehlertext = b"v.mp4: moov atom not found\n" if k.get("capture_output") else None
        raise ie.subprocess.CalledProcessError(1, befehl, stderr=fehlertext)

    monkeypatch.setattr(ie, "einzelbilder", ECHT_EINZELBILDER)
    monkeypatch.setattr(ie, "video_dauer", lambda v: 10.0)
    monkeypatch.setattr(ie, "letzte_bildzeit", lambda v: 9.0, raising=False)
    monkeypatch.setattr(ie.subprocess, "run", ffmpeg)
    welt.teile(FOTO)
    welt.lauf()
    zeilen = (welt.lokal / "protokoll.log").read_text(encoding="utf-8").splitlines()
    (grund,) = [z for z in zeilen if "Medium 2 fehlt" in z]
    assert FOTO_KENNUNG in grund and "403 Forbidden" in grund and "geheim" not in "\n".join(zeilen)
    assert any(FOTO_KENNUNG in z and "moov atom not found" in z for z in zeilen)
    assert "geheim" not in welt.inhalt("unvollstaendig")


# ---------------------------------------------------------------- Pruefrunde 8


@pytest.mark.parametrize("frames,pakete,beschaedigt,fertig", [
    (4, 4, False, True),
    (4, 2, False, False),  # abgeschnitten: der Kopf nennt mehr Bilder, als da sind
    (4, 4, True, False),
    (0, 2, False, True),  # der Kopf nennt keine Zahl
    (0, 2, True, False),
], ids=["ganz", "zu_wenig", "beschaedigt", "ohne_zahl", "ohne_zahl_beschaedigt"])
def test_abgeschnittenes_video_ist_nie_fertig(welt, monkeypatch, frames, pakete, beschaedigt, fertig):
    class Behaelter:
        duration = 4_000_000
        streams = SimpleNamespace(video=[SimpleNamespace(duration=400, time_base=0.01, frames=frames)])

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def demux(self, spur):
            da = [SimpleNamespace(pts=nr * 100, is_corrupt=beschaedigt and nr == pakete - 1)
                  for nr in range(pakete)]
            return [*da, SimpleNamespace(pts=None, is_corrupt=False)]  # Spuelpaket am Ende

    monkeypatch.setitem(sys.modules, "av", SimpleNamespace(open=lambda _: Behaelter(), time_base=1_000_000))
    monkeypatch.setattr(ie, "video_lesbar", ECHT_VIDEO_LESBAR)
    welt.teile(REEL)
    welt.lauf()
    if fertig:
        assert len(welt.ordner("fertig")) == 1
        return
    assert welt.ordner("fertig") == []
    assert "0 von 1 Videos" in welt.inhalt("unvollstaendig")
    protokoll = (welt.lokal / "protokoll.log").read_text(encoding="utf-8")
    assert "Video nicht lesbar: medium_01.mp4" in protokoll


@pytest.mark.parametrize("fremd", ["{kaputt", '{"notiz": "meins", "erwartet": "viele"}', "[1]"],
                         ids=["nicht_lesbar", "ohne_felder", "keine_zuordnung"])
def test_fremde_daten_json_bleibt_erhalten(welt, fremd):
    ordner = welt.eingang / "unvollstaendig" / f"2026-01-01_hand_{KENNUNG}"
    ordner.mkdir(parents=True)
    (ordner / "daten.json").write_text(fremd, encoding="utf-8")
    welt.bilder = (1, 1)
    welt.fehler = RuntimeError("Beitrag nicht verfuegbar")
    welt.teile(REEL)
    welt.lauf()
    (ordner,) = welt.ordner("unvollstaendig")
    assert (ordner / "daten_vorher.json").read_text(encoding="utf-8") == fremd
    assert "konto" in json.loads((ordner / "daten.json").read_text(encoding="utf-8"))
    welt.fehler = None
    welt.jetzt += timedelta(hours=1)
    welt.lauf()  # die eigene daten.json wird fortgeschrieben, ohne Kopie
    (ordner,) = welt.ordner("fertig")
    assert sorted(p.name for p in ordner.glob("daten*")) == ["daten.json", "daten_vorher.json"]
