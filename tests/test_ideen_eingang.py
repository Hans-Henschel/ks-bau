"""Tests fuer tools/ideen_eingang (Ticket #5795). Abruf, Ton und ffmpeg sind ersetzt; kein Netz."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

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
