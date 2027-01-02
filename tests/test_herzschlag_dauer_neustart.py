"""#5840: `lauf` endet bei neuem Code, aber erst nach vollem Takt.

Gefangene Fehler: Neustart mitten im Takt, Neustart ohne Aenderung, Stand erst
nach dem Kindstart gelesen. Naechster Bestand: Stempel-Tests in
test_herzschlag_dauer.py und der Kindstart-Test in ..._wiederanlauf.py kennen
keinen Code-Stand.
"""
import ast
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

import herzschlag_dauer as hd
from start_hilfe import verborgen_kwargs

pytestmark = pytest.mark.schwer(
    warum_nicht_leichter="Startprobe und Stand-Lesen brauchen echte Kindprozesse (Interpreter, git)",
    zustaendig="ticket-5840")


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
    monkeypatch.setattr(hd, "_startprobe", lambda: "", raising=False)


@pytest.mark.parametrize("fall", ["geaendert", "gleich", "unlesbar", "unlesbar_ab_start",
                                  "unlesbar_dauerhaft", "ohne_umgebung", "umgebung_veraltet"])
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
    elif fall == "unlesbar_dauerhaft":
        monkeypatch.delenv(hd.STAND_ENV)
        klon["stand"] = None
    elif fall == "umgebung_veraltet":
        klon["stand"] = "neu"  # Nachzug fiel zwischen Stand-Lesen und Kindstart.
    naht(monkeypatch, klon)

    verlauf, geendet = laufen(klon, im_takt=im_takt)

    if fall in ("geaendert", "ohne_umgebung", "umgebung_veraltet", "unlesbar_ab_start"):
        assert geendet and verlauf == ["takt_anfang", "takt_ende"]
        [zeile] = ereignisse(ablage, "dauer_code_neu")
        # Ausgangsstand unbekannt: einmal ueber die Startprobe neu starten.
        alt = None if fall == "unlesbar_ab_start" else "alt"
        assert (zeile["alt"], zeile["neu"]) == (alt, "neu")
        assert zeile["grund"].endswith("starte neu")
    else:
        assert not geendet and verlauf.count("takt_ende") == 3
        assert not ereignisse(ablage, "dauer_code_neu")
    unlesbar = ereignisse(ablage, "dauer_stand_unlesbar")
    assert len(unlesbar) == (1 if fall.startswith("unlesbar") else 0)


def test_lauf_endet_bei_neuem_stand_mit_exit_0(monkeypatch):
    monkeypatch.setenv(hd.STAND_ENV, "alt")
    monkeypatch.setattr(hd, "_stand_lesen", lambda: "neu")
    monkeypatch.setattr(hd, "_startprobe", lambda: "", raising=False)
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


def test_kaputter_stand_wird_nicht_uebernommen(monkeypatch, ablage):
    """Faengt: gesunder Lauf endet fuer Code, der nicht startet; Zeile oder Probe je Takt."""
    monkeypatch.setenv(hd.STAND_ENV, "alt")
    klon = {"stand": "kaputt-1"}
    naht(monkeypatch, klon)
    proben = []

    def probe():
        proben.append(klon["stand"])
        return "" if klon["stand"] == "heil" else "SyntaxError: kaputt"

    monkeypatch.setattr(hd, "_startprobe", probe, raising=False)
    folge = iter(["kaputt-1", "kaputt-1", "kaputt-2", "kaputt-2", "heil"])
    verlauf, geendet = laufen(klon, takte_bis_abbruch=6,
                              im_takt=lambda k: k.update(stand=next(folge)))

    assert geendet and verlauf.count("takt_ende") == 5
    assert proben == ["kaputt-1", "kaputt-2", "heil"]
    kaputt = ereignisse(ablage, "dauer_code_kaputt")
    assert [(z["stand"], z["grund"]) for z in kaputt] == [
        ("kaputt-1", "SyntaxError: kaputt"), ("kaputt-2", "SyntaxError: kaputt")]
    [neu] = ereignisse(ablage, "dauer_code_neu")
    assert neu["neu"] == "heil"


@pytest.mark.parametrize("fehler", [subprocess.TimeoutExpired("python", 60), OSError("kein Start")],
                         ids=["zeitablauf", "oserror"])
def test_unklare_probe_wird_spaeter_wiederholt(monkeypatch, ablage, fehler):
    """Faengt: Zeitablauf/OSError gilt als kaputt (nie wieder geprobt) oder Probe je Takt."""
    monkeypatch.setenv(hd.STAND_ENV, "alt")
    klon = {"stand": "neu"}
    echt = hd._startprobe
    naht(monkeypatch, klon)
    monkeypatch.setattr(hd, "_startprobe", echt)
    u = Uhr()
    proben = []

    def run(befehl, **kwargs):
        proben.append(u.sekunden)
        if len(proben) < 3:
            raise fehler
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(hd.subprocess, "run", run)
    takte = []

    def takt():
        takte.append(u.sekunden)
        if len(takte) > 40:
            pytest.fail("Stand wurde nie uebernommen")

    hd.lauf_takte(SimpleNamespace(letzter_kommentar_id=None, takt=takt), uhr=u.uhr, schlaf=u.schlaf)

    assert proben == [0, 300, 600] and len(takte) == 21
    [unklar] = ereignisse(ablage, "dauer_probe_unklar")
    assert unklar["stand"] == "neu" and type(fehler).__name__ in unklar["grund"]
    assert not ereignisse(ablage, "dauer_code_kaputt")
    assert len(ereignisse(ablage, "dauer_code_neu")) == 1


def test_kaputt_gemerkter_stand_wird_spaeter_erneut_geprobt(monkeypatch, ablage):
    """Faengt: ein einmaliger Fehlschlag der Probe verwirft einen heilen Stand fuer immer."""
    monkeypatch.setenv(hd.STAND_ENV, "alt")
    klon = {"stand": "neu"}
    naht(monkeypatch, klon)
    u = Uhr()
    proben, takte = [], []

    def probe():
        proben.append(u.sekunden)
        return "MemoryError" if len(proben) < 3 else ""

    def takt():
        takte.append(u.sekunden)
        if len(takte) > 40:
            pytest.fail("Stand wurde nie uebernommen")

    monkeypatch.setattr(hd, "_startprobe", probe)
    hd.lauf_takte(SimpleNamespace(letzter_kommentar_id=None, takt=takt), uhr=u.uhr, schlaf=u.schlaf)

    assert proben == [0, 300, 600]
    assert [z["stand"] for z in ereignisse(ablage, "dauer_code_kaputt")] == ["neu"]
    assert len(ereignisse(ablage, "dauer_code_neu")) == 1


@pytest.mark.parametrize("ereignis,probe,geendet_soll", [
    ("dauer_code_kaputt", lambda: "SyntaxError", False),
    ("dauer_probe_unklar", None, False),
    ("dauer_code_neu", lambda: "", True),
    ("dauer_stand_unlesbar", lambda: "", False),
])
def test_schreibfehler_der_zeile_beendet_den_lauf_nicht(monkeypatch, capsys, ereignis, probe, geendet_soll):
    """Faengt: volle Platte beim Melden beendet den alten Lauf, `schleife` startet den kaputten Stand."""
    monkeypatch.setenv(hd.STAND_ENV, "alt")
    klon = {"stand": None if ereignis == "dauer_stand_unlesbar" else "neu"}
    naht(monkeypatch, klon)

    def unklar():
        raise hd.hz.HerzschlagFehler("Zeitablauf")

    def kein_platz(name, **felder):
        raise OSError("Platte voll")

    monkeypatch.setattr(hd, "_startprobe", probe or unklar)
    monkeypatch.setattr(hd, "_protokoll", kein_platz)
    verlauf, geendet = laufen(klon)

    assert geendet is geendet_soll
    assert verlauf.count("takt_ende") == (1 if geendet_soll else 3)
    fehler = capsys.readouterr().err
    assert ereignis in fehler and "Platte voll" in fehler


def test_nachzug_waehrend_der_probe_entscheidet_erst_der_naechste_takt(monkeypatch, ablage):
    """Faengt: Ergebnis einer Probe am Mischstand wird dem Stand zugeschrieben."""
    monkeypatch.setenv(hd.STAND_ENV, "alt")
    klon = {"stand": "alt"}
    naht(monkeypatch, klon)
    ergebnisse = iter([("b", "ImportError: halb"), ("c", ""), ("c", "")])

    def probe():
        klon["stand"], grund = next(ergebnisse)
        return grund

    monkeypatch.setattr(hd, "_startprobe", probe, raising=False)
    verlauf, geendet = laufen(klon, takte_bis_abbruch=5,
                              im_takt=lambda k: k.update(stand="a") if k["stand"] == "alt" else None)
    assert geendet and verlauf.count("takt_ende") == 3
    assert not ereignisse(ablage, "dauer_code_kaputt")


@pytest.mark.schwer(warum_nicht_leichter="die Startprobe ist ein echter Kindinterpreter",
                    zustaendig="ticket-5840")
@pytest.mark.parametrize("inhalt,grund", [
    ("x = 1\n", ""),
    ("def (\n", "SyntaxError"),
    ("import gibt_es_nicht\n", "ModuleNotFoundError"),
    ("def spaete_module_laden():\n    import gibt_es_nicht\n", "ModuleNotFoundError"),
], ids=["heil", "syntax", "import", "spaetes_modul"])
def test_startprobe_prueft_den_stand_im_ordner(monkeypatch, tmp_path, inhalt, grund):
    skripte = tmp_path / "scripts"
    skripte.mkdir()
    (skripte / "herzschlag_dauer.py").write_text(inhalt, encoding="utf-8")
    monkeypatch.setattr(hd, "_SKRIPTE", skripte)
    ergebnis = hd._startprobe()
    assert ergebnis.startswith(grund) and bool(ergebnis) is bool(grund), ergebnis
    assert not list(skripte.rglob("*.pyc"))


@pytest.mark.schwer(warum_nicht_leichter="die Startprobe ist ein echter Kindinterpreter",
                    zustaendig="ticket-5840")
def test_startprobe_am_echten_stand_schreibt_nichts(ablage):
    assert hd._startprobe() == ""
    assert not list(ablage.iterdir())


def test_spaet_geladene_module_stehen_in_der_liste():
    """Faengt: neue Nachlade-Stelle im Takt-Weg, die ein alter Prozess aus neuem Baum holte."""
    skripte = Path(hd.__file__).parent
    spaet, oben = set(), set()
    for name in ("herzschlag_dauer", "herzschlag", "ablage_zustand", "weck_weiche"):
        baum = ast.parse((skripte / (name + ".py")).read_text(encoding="utf-8"))
        for knoten in ast.walk(baum):
            if not isinstance(knoten, (ast.Import, ast.ImportFrom)):
                continue
            namen = ([a.name for a in knoten.names] if isinstance(knoten, ast.Import)
                     else [knoten.module])
            lokal = {n for n in namen if (skripte / (n + ".py")).exists()}
            (oben if knoten in baum.body else spaet).update(lokal)
    assert spaet - oben <= set(hd.SPAET_GELADEN), spaet - oben - set(hd.SPAET_GELADEN)
    hd.spaete_module_laden()
    assert set(hd.SPAET_GELADEN) <= set(sys.modules)


@pytest.mark.parametrize("lesbar", [True, False])
def test_stand_vor_kindstart(monkeypatch, capsys, lesbar):
    reihenfolge = []
    monkeypatch.setenv(hd.STAND_ENV, "geerbt")

    def run(befehl, **kwargs):
        if befehl[0] == "git":
            reihenfolge.append(("stand", befehl[1:]))
            kwargs["stdout"].write(b"abc\n")
            kwargs["stderr"].write(b"kaputt")
            return SimpleNamespace(returncode=0 if lesbar else 128)
        reihenfolge.append(("kind", hd.os.environ.get(hd.STAND_ENV)))  # geerbt
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(hd.subprocess, "run", run)
    assert hd._starte_lauf() == 0
    assert reihenfolge == [("stand", ["rev-parse", "HEAD:scripts"]),
                           ("kind", "abc" if lesbar else None)]
    assert ("kaputt" in capsys.readouterr().err) is not lesbar


def test_haengendes_git_beim_stand_lesen_wird_herzschlag_fehler(monkeypatch):
    """cr-a975442c8f6a-e614119-6. Faengt: ohne Zeitgrenze steht die Zustellung still.

    Ausgabe in Dateien: an Rohren wartet `run` unter Windows auch nach dem Abbruch
    auf einen Enkel von git.
    """
    gesehen = {}

    def run(befehl, **kwargs):
        gesehen.update(kwargs)
        raise subprocess.TimeoutExpired(befehl, kwargs.get("timeout"))

    monkeypatch.setattr(hd.subprocess, "run", run)
    with pytest.raises(hd.hz.HerzschlagFehler, match="Stand nicht lesbar"):
        hd._stand_lesen()
    assert gesehen["timeout"] == 60
    assert not gesehen.get("capture_output") and gesehen["stdout"] is not subprocess.PIPE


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


@pytest.mark.parametrize("stelle", ["anlegen", "lesen"])
def test_temp_datei_fehler_beendet_weder_lauf_noch_schleife(monkeypatch, ablage, capsys, stelle):
    """cr-46e2ad16077d-d9cde70-1. Faengt: volle Platte am Temp-Ordner beendet `lauf` und `schleife`."""
    class Kaputt:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def seek(self, ab):
            pass

        def read(self):
            raise OSError("Platte voll")

    def temp():
        if stelle == "anlegen":
            raise OSError("Platte voll")
        return Kaputt()

    kinder, pausen = [], []

    def run(befehl, **kwargs):
        if befehl[0] != "git":
            kinder.append(hd.os.environ.get(hd.STAND_ENV))
        return SimpleNamespace(returncode=0)

    def warte(sekunden):
        pausen.append(sekunden)
        if len(pausen) == 2:
            raise KeyboardInterrupt

    monkeypatch.setattr(hd, "tempfile", SimpleNamespace(TemporaryFile=temp))
    monkeypatch.setattr(hd.subprocess, "run", run)
    monkeypatch.setattr(hd, "_warte", warte)

    assert hd.cmd_schleife(0) == 0
    assert kinder == [None, None]
    verlauf, geendet = laufen({})

    assert not geendet and verlauf.count("takt_ende") == 3
    [zeile] = ereignisse(ablage, "dauer_stand_unlesbar")
    assert "Stand nicht lesbar" in zeile["grund"] and "Platte voll" in zeile["grund"]
    assert "Platte voll" in capsys.readouterr().err
