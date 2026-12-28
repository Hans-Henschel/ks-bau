"""#5840: `lauf` endet bei neuem Code, aber erst nach vollem Takt.

Gefangene Fehler: Neustart mitten im Takt, Neustart ohne Aenderung, Stand erst
nach dem Kindstart gelesen. Naechster Bestand: Stempel-Tests in
test_herzschlag_dauer.py und der Kindstart-Test in ..._wiederanlauf.py kennen
keinen Code-Stand.
"""
import json
import subprocess
from types import SimpleNamespace

import pytest

import herzschlag_dauer as hd
from start_hilfe import verborgen_kwargs


@pytest.fixture(autouse=True)
def ablage(monkeypatch, tmp_path):
    ordner = tmp_path / "ablage_zustand"
    ordner.mkdir(exist_ok=True)
    monkeypatch.setenv("KS_ABLAGE_ORDNER", str(ordner))
    monkeypatch.delenv(hd.STAND_ENV, raising=False)
    return ordner


def ereignisse(ablage, name):
    pfad = ablage / hd.PROTOKOLL_NAME
    if not pfad.exists():
        return []
    zeilen = [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines()]
    return [z for z in zeilen if z["ereignis"] == name]


class Uhr:
    def __init__(self):
        self.sekunden = 0

    def uhr(self):
        return self.sekunden

    def schlaf(self, sekunden):
        self.sekunden += sekunden


def laufen(stand_im_klon, takte_bis_abbruch=3, im_takt=None):
    """Treibt `lauf_takte`; liefert (Verlauf, von selbst geendet)."""
    verlauf = []

    def takt():
        if len(verlauf) == 2 * takte_bis_abbruch:
            raise KeyboardInterrupt
        verlauf.append("takt_anfang")
        if im_takt:
            im_takt(stand_im_klon)
        verlauf.append("takt_ende")

    u = Uhr()
    try:
        hd.lauf_takte(SimpleNamespace(letzter_kommentar_id=None, takt=takt),
                      uhr=u.uhr, schlaf=u.schlaf)
    except KeyboardInterrupt:
        return verlauf, False
    return verlauf, True


def naht(monkeypatch, klon):
    def lesen():
        if klon["stand"] is None:
            raise hd.hz.HerzschlagFehler("Stand nicht lesbar: Test")
        return klon["stand"]
    monkeypatch.setattr(hd, "_stand_lesen", lesen)


@pytest.mark.parametrize("fall", ["geaendert", "gleich", "unlesbar", "unlesbar_ab_start",
                                  "ohne_umgebung", "umgebung_veraltet"])
def test_ende_erst_nach_vollem_takt(monkeypatch, ablage, fall):
    klon = {"stand": "alt"}
    im_takt = None
    if fall != "ohne_umgebung":
        monkeypatch.setenv(hd.STAND_ENV, "alt")
    if fall in ("geaendert", "ohne_umgebung"):
        im_takt = lambda k: k.update(stand="neu")
    elif fall == "unlesbar":
        im_takt = lambda k: k.update(stand=None)
    elif fall == "unlesbar_ab_start":
        monkeypatch.delenv(hd.STAND_ENV)
        klon["stand"] = None
        im_takt = lambda k: k.update(stand="neu")
    elif fall == "umgebung_veraltet":
        klon["stand"] = "neu"  # Nachzug fiel zwischen Stand-Lesen und Kindstart.
    naht(monkeypatch, klon)

    verlauf, geendet = laufen(klon, im_takt=im_takt)

    if fall in ("geaendert", "ohne_umgebung", "umgebung_veraltet"):
        assert geendet and verlauf == ["takt_anfang", "takt_ende"]
        [zeile] = ereignisse(ablage, "dauer_code_neu")
        assert (zeile["grund"], zeile["alt"], zeile["neu"]) == ("neuer Stand, starte neu", "alt", "neu")
    else:
        assert not geendet and verlauf.count("takt_ende") == 3
        assert not ereignisse(ablage, "dauer_code_neu")
    unlesbar = ereignisse(ablage, "dauer_stand_unlesbar")
    assert len(unlesbar) == (1 if fall.startswith("unlesbar") else 0)


def test_lauf_endet_bei_neuem_stand_mit_exit_0(monkeypatch):
    monkeypatch.setenv(hd.STAND_ENV, "alt")
    monkeypatch.setattr(hd, "_stand_lesen", lambda: "neu")
    takte = []

    def takt():
        takte.append(1)
        if len(takte) > 1:  # Ohne Neustart liefe die Schleife endlos: rot statt Haenger.
            pytest.fail("kein Ende trotz neuem Stand")

    monkeypatch.setattr(hd.time, "sleep", lambda sekunden: None)
    uhr = iter(range(0, 10**6, hd.ABFRAGE_TAKT_S))
    monkeypatch.setattr(hd.time, "monotonic", lambda: next(uhr))
    monkeypatch.setattr(hd, "Abfrager", lambda **kw: SimpleNamespace(
        letzter_kommentar_id=None, takt=takt))
    assert hd.main(["lauf"]) == 0
    assert takte == [1]


@pytest.mark.parametrize("lesbar", [True, False])
def test_stand_vor_kindstart(monkeypatch, capsys, lesbar):
    reihenfolge = []
    monkeypatch.setenv(hd.STAND_ENV, "geerbt")

    def run(befehl, **kwargs):
        if befehl[0] == "git":
            reihenfolge.append(("stand", befehl[1:]))
            return SimpleNamespace(returncode=0 if lesbar else 128,
                                   stdout="abc\n", stderr="kaputt")
        reihenfolge.append(("kind", hd.os.environ.get(hd.STAND_ENV)))  # geerbt
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(hd.subprocess, "run", run)
    assert hd._starte_lauf() == 0
    assert reihenfolge == [("stand", ["rev-parse", "HEAD:scripts"]),
                           ("kind", "abc" if lesbar else None)]
    assert ("kaputt" in capsys.readouterr().err) is not lesbar


@pytest.mark.schwer(warum_nicht_leichter="prueft den echten git-Aufruf an einem Wegwerf-Repo",
                    zustaendig="ticket-5840")
def test_stand_lesen_folgt_nur_scripts(monkeypatch, tmp_path):
    repo = tmp_path / "klon"
    (repo / "scripts").mkdir(parents=True)

    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                       cwd=str(repo), check=True, capture_output=True, stdin=subprocess.DEVNULL,
                       timeout=60, **verborgen_kwargs())

    def landen(datei, inhalt):
        (repo / datei).write_text(inhalt, encoding="utf-8")
        git("add", "-A")
        git("commit", "-q", "-m", inhalt)

    git("init", "-q", "-b", "main")
    landen("scripts/a.py", "eins")
    monkeypatch.setattr(hd, "_SKRIPTE", repo / "scripts")
    erster = hd._stand_lesen()
    landen("doku.md", "nur Doku")
    assert hd._stand_lesen() == erster
    landen("scripts/a.py", "zwei")
    assert hd._stand_lesen() != erster
