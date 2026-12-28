"""SYS-WORKER-01 #5840 (E2): Umstell-Befehl mit nachgestellter Aussenwelt.

Kein echter Zugriff auf Taskplaner, Prozesse, Orca, git oder GitHub; alle Pfade erfunden.
Die Uhr ist gestellt, `schlaf` kehrt sofort zurueck.
"""
import argparse
import datetime
import json
import ntpath
import re
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ablage_zustand  # noqa: E402
import herzschlag_dauer as dauer  # noqa: E402
import herzschlag_runner as runner  # noqa: E402
import herzschlag_umstellen as um  # noqa: E402
import wurzeln  # noqa: E402

ALT = r"X:\erfunden\alt"
ORCA = r"X:\erfunden\orca\orca.exe"
PY = r"X:\erfunden\py\pythonw.exe"
BASIS = datetime.datetime(2030, 1, 1, tzinfo=datetime.timezone.utc)
ANMELDEN = (r'-B scripts\herzschlag_runner.py anmelden --orca-bin "%s" --worktrees-wurzel X:\erfunden\dach'
            % ORCA)


def alte_xml():
    return (
        '<?xml version="1.0" encoding="UTF-16"?>'
        '<Task version="1.4" xmlns="%s"><Triggers><TimeTrigger><Repetition><Interval>PT5M</Interval>'
        "</Repetition></TimeTrigger></Triggers><Principals><Principal><UserId>erfunden</UserId>"
        "</Principal></Principals><Settings><ExecutionTimeLimit>PT10M</ExecutionTimeLimit></Settings>"
        "<Actions><Exec><Command>%s</Command><Arguments>%s</Arguments>"
        "<WorkingDirectory>%s</WorkingDirectory></Exec></Actions></Task>"
        % (um.NS, PY, ANMELDEN.replace('"', "&quot;"), ALT))


def befehl(ordner, art):
    return '"X:\\erfunden\\py\\python.exe" -B "%s" %s' % (
        ntpath.join(str(ordner), "scripts", "herzschlag_dauer.py"), art)


class Welt:
    """Nachgestellte Aussenwelt: eine Aufgabe, Prozesse, Terminals, gestellte Uhr."""

    def __init__(self, klon, xml=None):
        self.klon = klon
        self.xml = xml
        self.env = {"KS_SYSTEM_ORT": r"X:\erfunden", "LOCALAPPDATA": r"X:\erfunden\lokal",
                    "USERNAME": "erfunden", "USERDOMAIN": "ERF"}
        self.proz = []
        self.terminals = []
        self.ereignisse = []
        self.ablehnen = set()
        self.t = 0.0
        self.geplant = []
        self.naechste_pid = 100
        self.fehlt = set()
        self.venv = set()
        self.venv_konsole = False
        self.ohne_psutil = False
        self.importe = []
        self.orca_aufrufe = []
        self.herkunft = "https://example.invalid/erfunden/ks-bau.git"
        self.beim_start = self.normaler_start

    # Uhr
    def jetzt(self):
        return BASIS + datetime.timedelta(seconds=self.t)

    def uhr(self):
        return self.t

    def schlaf(self, sekunden):
        self.t += sekunden
        for eintrag in [e for e in self.geplant if e[0] <= self.t]:
            self.geplant.remove(eintrag)
            eintrag[1]()

    def nach(self, sekunden, aktion):
        self.geplant.append((self.t + sekunden, aktion))

    # Aufgabe
    def schtasks(self, *a):
        was = a[0]
        if was == "/query" and "/xml" not in a:
            liste = '"\\KS-Herzschlag-Anmeldung","-","-"' if self.xml else '"\\anderes","-","-"'
            return 0, liste.encode(), ""
        if was == "/query":
            return 0, self.xml.encode("utf-16"), ""
        name = a[-1].lstrip("/") if was == "/change" else was.lstrip("/")
        if name in self.ablehnen:
            return 1, b"", "Zugriff verweigert"
        self.ereignisse.append(name)
        if was == "/create":
            self.xml = Path(a[a.index("/xml") + 1]).read_bytes().decode("utf-16")
        elif was == "/change":
            baum = um._baum(self.xml)
            um._setze_aktiv(baum, name == "enable")
            self.xml = um._als_text(baum)
        elif was == "/run":
            self.beim_start()
        return 0, b"", ""

    def aufgabe_laeuft(self):
        return False

    def ordner_der_aufgabe(self):
        return um._aktionen(um._baum(self.xml))[0][2]

    def protokoll(self, ereignis, **felder):
        with open(ablage_zustand.pfad(runner.PROTOKOLL_NAME), "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(zeit=self.jetzt().isoformat(), ereignis=ereignis, **felder)) + "\n")

    def kinder_starten(self):
        ordner = self.ordner_der_aufgabe() or ALT
        ordner = self.aufgeloest(ordner)
        for art in ("schleife", "lauf"):
            self.neu(befehl(ordner, art))
        stempel = {"pid": self.naechste_pid - 1,
                   "zeit": (self.jetzt() + datetime.timedelta(seconds=1)).isoformat()}
        assert ablage_zustand.aendere(dauer.STEMPEL_NAME, lambda alt: stempel)

    def normaler_start(self):
        self.protokoll("anmelden_dauer_angelegt")
        self.kinder_starten()

    def neu(self, text):
        self.proz.append((self.naechste_pid, self.naechste_pid * 7, text))
        self.naechste_pid += 1

    # Prozesse, Orca
    def prozesse(self):
        return list(self.proz), []

    def beenden(self, pid, start):
        if "beenden" not in self.ablehnen:
            art = next(p[2].split()[-1] for p in self.proz if p[0] == pid)
            self.proz = [p for p in self.proz if (p[0], p[1]) != (pid, start)]
            self.ereignisse.append("beenden " + art)

    def orca(self, orca_bin, argumente):
        self.orca_aufrufe.append(orca_bin)
        if argumente[1] == "list":
            if "list" in self.ablehnen:
                raise runner.RunnerFehler("orca terminal list: Runtime nicht erreichbar")
            return json.dumps({"result": {"terminals": self.terminals}})
        if "close" in self.ablehnen:
            raise runner.RunnerFehler("orca terminal endet mit 1")
        self.ereignisse.append("close")
        self.terminals = [t for t in self.terminals if t["handle"] != argumente[-1]]
        return "{}"

    # Vorpruefung
    def git(self, klon, *argumente):
        if argumente[0] == "remote":
            return 0, self.herkunft
        return 0, "main" if argumente[0] == "symbolic-ref" else ""

    def gh(self):
        return 0, ""

    def importiert(self, python, modul):
        self.importe.append((python, modul))
        return not self.ohne_psutil

    def hauptordner(self):
        return r"X:\erfunden\haupt"

    def datei_da(self, pfad):
        return ntpath.basename(pfad) not in self.fehlt | {"pyvenv.cfg"} or pfad in self.venv

    def im_pfad(self, name):
        return name not in self.fehlt

    def orca_weg(self):
        return [ntpath.join(self.env["LOCALAPPDATA"], "Programs", "orca", "resources", "bin", "orca.exe")]

    def in_venv(self):
        return self.venv_konsole

    def dauerhaft(self, name):
        return self.env.get(name)

    def aufgeloest(self, pfad):
        return pfad.replace(r"X:\erfunden\alias", ALT)

    def python(self):
        return r"X:\erfunden\py\python.exe"


@pytest.fixture
def klon(tmp_path):
    # KS_ABLAGE_ORDNER zeigt durch tests/conftest.py schon auf einen Wegwerf-Ordner.
    Path(ablage_zustand.ordner()).mkdir(parents=True, exist_ok=True)
    return tmp_path / "ks-bau" / "_haupt"


def alter_rechner(klon):
    welt = Welt(klon, alte_xml())
    assert dauer.sperre_setzen(False)
    welt.neu(befehl(ALT, "schleife"))
    welt.neu(befehl(ALT, "lauf"))
    welt.terminals = [{"title": runner.TITEL_DAUER, "handle": "t1", "connected": True,
                       "orphaned": False}]
    return welt


def lauf(welt, *argv):
    return um.main(list(argv), aussen=welt, klon=welt.klon)


def sicherung():
    return Path(ablage_zustand.ordner()) / um.SICHERUNG_ORDNER / um.SICHERUNG_NAME


def beendet(welt):
    return [e for e in welt.ereignisse if e.startswith("beenden")]


def test_reihenfolge_und_uebernommene_werte(klon, capsys):
    welt = alter_rechner(klon)
    assert lauf(welt) == 0
    assert welt.ereignisse == ["disable", "create", "beenden schleife", "beenden lauf", "close",
                               "enable", "run"]
    aktionen = um._aktionen(um._baum(welt.xml))
    assert aktionen == [(PY, r"-B scripts\herzschlag_nachzug.py", str(klon)), (PY, ANMELDEN, str(klon))]
    assert "<UserId>erfunden</UserId>" in welt.xml.replace("ns0:", "")
    assert capsys.readouterr().out.strip().splitlines()[-1].startswith("Fertig: genau ein Herzschlag")


def test_sicherung_bleibt_beim_zweiten_lauf(klon):
    welt = alter_rechner(klon)
    assert lauf(welt) == 0
    erste = sicherung().read_bytes()
    assert lauf(welt) == 0
    assert sicherung().read_bytes() == erste
    assert [a[1].count("nachzug") for a in um._aktionen(um._baum(welt.xml))] == [1, 0]
    assert len(welt.proz) == 2


@pytest.mark.parametrize("ablehnen", ["disable", "create"])
def test_schreibrecht_fehlt_kein_prozess_beendet(klon, capsys, ablehnen):
    welt = alter_rechner(klon)
    welt.ablehnen = {ablehnen}
    assert lauf(welt) == 1
    aus = capsys.readouterr().out
    assert not beendet(welt) and len(welt.proz) == 2
    assert um._aktiv(um._baum(welt.xml)) and um._aktionen(um._baum(welt.xml))[0][2] == ALT
    assert "Administrator" in aus and "--zurueck" in aus


@pytest.mark.parametrize("ablehnen, schritt", [
    ("beenden", "4 ("), ("run", "6 (")])
def test_abbruch_nennt_schritt_und_rueckweg(klon, capsys, ablehnen, schritt):
    welt = alter_rechner(klon)
    welt.ablehnen = {ablehnen}
    assert lauf(welt) == 1
    aus = capsys.readouterr().out
    assert "ABBRUCH bei Schritt " + schritt in aus
    assert "--zurueck" in aus and "schtasks /create /tn" in aus
    assert aus.strip().splitlines()[-1].startswith("Ergebnis: abgebrochen")


def test_kindstart_nach_aufgaben_ende_gilt_als_erfolg(klon):
    welt = alter_rechner(klon)

    def start():
        welt.protokoll("anmelden_dauer_angelegt")
        welt.nach(60, welt.kinder_starten)

    welt.beim_start = start
    assert lauf(welt) == 0
    assert welt.t >= 60


@pytest.mark.parametrize("ereignis", ["anmelden_fehler", "anmelden_dauer_gesperrt"])
def test_start_fehler_bricht_mit_grund_ab(klon, capsys, ereignis):
    welt = alter_rechner(klon)
    welt.beim_start = lambda: welt.protokoll(ereignis, grund="Orca kaputt")
    assert lauf(welt) == 1
    aus = capsys.readouterr().out
    assert ereignis in aus and "Orca kaputt" in aus and "--zurueck" in aus
    assert welt.t < um.START_GRENZE_S


@pytest.mark.parametrize("ereignis", ["anmelden_fehler", "anmelden_dauer_gesperrt"])
def test_fehler_nach_annahme_bricht_vor_der_grenze_ab(klon, capsys, ereignis):
    welt = alter_rechner(klon)

    def start():
        welt.protokoll("anmelden_dauer_angelegt")
        welt.nach(30, lambda: welt.protokoll(ereignis, grund="Terminal weg"))

    welt.beim_start = start
    assert lauf(welt) == 1
    aus = capsys.readouterr().out
    assert ereignis in aus and "Terminal weg" in aus
    assert welt.t < um.START_GRENZE_S


def test_juengere_annahme_heilt_fehler_derselben_lesung(klon):
    welt = alter_rechner(klon)

    def start():
        welt.protokoll("anmelden_fehler", grund="erster Takt")
        welt.protokoll("anmelden_dauer_angelegt")
        welt.nach(30, welt.kinder_starten)

    welt.beim_start = start
    assert lauf(welt) == 0


def test_bestaetigter_herzschlag_gilt_trotz_fehlerzeile(klon):
    welt = alter_rechner(klon)

    def start():
        welt.kinder_starten()
        welt.protokoll("anmelden_dauer_angelegt")
        welt.protokoll("anmelden_fehler", grund="spaeter Takt")

    welt.beim_start = start
    assert lauf(welt) == 0


def test_zurueckgestellt_wartet(klon, capsys):
    welt = alter_rechner(klon)

    def start():
        welt.protokoll("anmelden_zurueckgestellt", grund="last")
        welt.nach(300, welt.normaler_start)

    welt.beim_start = start
    assert lauf(welt) == 0
    assert capsys.readouterr().out.count("Zurueckgestellt") == 1


def test_wartegrenze_ohne_rueckweg_aufforderung(klon, capsys):
    welt = alter_rechner(klon)
    welt.beim_start = lambda: None
    assert lauf(welt) == 3
    aus = capsys.readouterr().out
    assert "Noch nicht bestaetigt" in aus and "--zurueck" not in aus


def test_alte_protokollzeile_zaehlt_nicht(klon):
    welt = alter_rechner(klon)
    welt.protokoll("anmelden_fehler", grund="von gestern")
    welt.t = 100
    # Solange der neue Lauf noch nichts gemeldet hat, ist die alte Zeile die juengste.
    welt.beim_start = lambda: welt.nach(60, welt.normaler_start)
    assert lauf(welt) == 0


def test_pruefen_aendert_nichts(klon, capsys):
    welt = alter_rechner(klon)
    ablage = Path(ablage_zustand.ordner())
    vorher = {p: p.read_bytes() for p in ablage.rglob("*") if p.is_file()}
    xml = welt.xml
    assert lauf(welt, "--pruefen") == 0
    assert welt.ereignisse == [] and welt.xml == xml and len(welt.proz) == 2
    assert {p: p.read_bytes() for p in ablage.rglob("*") if p.is_file()} == vorher
    assert "nichts geaendert" in capsys.readouterr().out.strip().splitlines()[-1]


def test_zurueck_stellt_alte_aufgabe_her(klon, capsys):
    welt = alter_rechner(klon)
    assert lauf(welt) == 0
    sperre = Path(ablage_zustand.pfad(dauer.SPERRE_NAME)).read_bytes()
    welt.ereignisse.clear()
    assert lauf(welt, "--zurueck") == 0
    assert welt.ereignisse == ["disable", "create", "beenden schleife", "beenden lauf", "enable", "run"]
    assert um._aktionen(um._baum(welt.xml)) == [(PY, ANMELDEN, ALT)]
    assert [p[2] for p in welt.proz] == [befehl(ALT, "schleife"), befehl(ALT, "lauf")]
    assert Path(ablage_zustand.pfad(dauer.SPERRE_NAME)).read_bytes() == sperre
    assert "alten Kopie" in capsys.readouterr().out


def test_zurueck_ohne_schreibrecht_beendet_nichts(klon):
    welt = alter_rechner(klon)
    assert lauf(welt) == 0
    welt.ereignisse.clear()
    welt.ablehnen = {"create"}
    assert lauf(welt, "--zurueck") == 1
    assert not beendet(welt) and um._aktiv(um._baum(welt.xml))


def test_sperr_richtung(klon, monkeypatch):
    welt = Welt(klon)
    assert dauer.ist_gesperrt()
    assert lauf(welt) == 0
    assert dauer.ist_gesperrt() is False
    angelegt = []
    monkeypatch.setattr(runner, "_orca_json", lambda bin_, args, was: angelegt.append(args))
    args = argparse.Namespace(orca_bin=ORCA, worktree=r"X:\erfunden\haupt", worktrees_wurzel=None)
    runner._dauer_zweig(args, [])
    assert [a[:2] for a in angelegt] == [["terminal", "create"]]

    assert lauf(welt, "--zurueck") == 0
    assert dauer.ist_gesperrt() is True
    assert welt.proz == [] and um._aktiv(um._baum(welt.xml)) is False


def test_keine_aufgabe_ersteinrichtung(klon):
    welt = Welt(klon)
    assert lauf(welt) == 0
    assert welt.ereignisse == ["create", "enable", "run"]
    assert not sicherung().exists() and (sicherung().parent / um.VERMERK_NAME).exists()
    nachzug, anmelden = um._aktionen(um._baum(welt.xml))
    assert nachzug[1] == r"-B scripts\herzschlag_nachzug.py" and "--worktrees-wurzel" not in anmelden[1]
    assert re.search(r'--orca-bin "X:\\erfunden\\lokal.*orca\.exe"', anmelden[1])
    seit = ablage_zustand.lies(dauer.MERKZETTEL_NAME)["since"]
    assert datetime.datetime.fromisoformat(seit) == BASIS - datetime.timedelta(seconds=120)
    # Nach dem Rueckweg darf derselbe Befehl erneut einrichten.
    assert lauf(welt, "--zurueck") == 0
    assert lauf(welt) == 0
    assert dauer.ist_gesperrt() is False


def test_gesperrter_rechner_wird_nicht_freigegeben(klon, capsys):
    welt = alter_rechner(klon)
    assert dauer.sperre_setzen(True)
    assert lauf(welt) == 1
    assert "nicht selbst frei" in capsys.readouterr().out
    assert welt.ereignisse == [] and dauer.ist_gesperrt() is True


def test_fremde_prozesse_bleiben(klon):
    welt = alter_rechner(klon)
    for text in (r'python.exe -c "herzschlag_dauer.py schleife"',
                 r"python.exe -m pytest tests\test_herzschlag_dauer.py",
                 r"python.exe scripts\herzschlag_dauer.py sperre zeigen",
                 r"notepad.exe herzschlag_runner.py"):
        welt.neu(text)
    fremd = welt.proz[2:]
    welt.beim_start = welt.normaler_start
    assert lauf(welt) == 0
    assert all(p in welt.proz for p in fremd)
    assert beendet(welt) == ["beenden schleife", "beenden lauf"]


def test_neu_vergebene_pid_wird_nicht_beendet(klon):
    welt = alter_rechner(klon)
    ziele = []
    welt.beenden = lambda pid, start: ziele.append((pid, start))
    erste = list(welt.proz)
    # Gleiche PID und Befehlszeile, andere Startzeit: ein anderer Prozess.
    antworten = [erste, [(p[0], p[1] + 1, p[2]) for p in erste]]
    welt.prozesse = lambda: (antworten.pop(0) if antworten else [], [])
    um.Umstellung(welt, klon).prozesse_beenden()
    assert ziele == []


def test_ungueltiger_ort_ist_vorpruefungsgrund(klon, capsys):
    welt = alter_rechner(klon)

    def kaputt():
        raise wurzeln.StandortRegisterFehler("system_ort ist kein absoluter Pfad")

    welt.hauptordner = kaputt
    for argv in ((), ("--pruefen",)):
        assert lauf(welt, *argv) == 1
        aus = capsys.readouterr().out
        assert "kein absoluter Pfad" in aus
        assert aus.strip().splitlines()[-1].startswith("Ergebnis:")
    assert welt.ereignisse == []


# Stelle -> (Schritt, Grund), an dem der erste Lauf abbrechen muss.
ABBRUCH = {
    "ruecklesen": ("3 (neue Aufgabe schreiben)", "Zugriff verweigert"),
    "bleibt_an": ("3 (neue Aufgabe schreiben)", "stimmt nicht mit der geschriebenen"),
    "startpunkt": ("3 (Ersteinrichtung freigeben)", "Platte voll"),
    "freigabe": ("3 (Ersteinrichtung freigeben)", "Freigabe konnte nicht geschrieben"),
    "enable": ("6 (neue Aufgabe starten)", "/change abgelehnt"),
    "run": ("6 (neue Aufgabe starten)", "/run abgelehnt"),
}


def abgebrochene_ersteinrichtung(welt, stelle, monkeypatch, capsys):
    """Erster Lauf auf einem Rechner ohne Aufgabe scheitert genau an `stelle`."""
    echt = welt.schtasks

    def ruecklesen_scheitert(*a):
        if a[0] == "/query" and "/xml" in a:
            return 1, b"", "Zugriff verweigert"
        return echt(*a)

    def bleibt_an(*a):
        antwort = echt(*a)
        if a[0] == "/create":  # Ruecklesen gelingt, die Aufgabe ist aber noch aktiv
            baum = um._baum(welt.xml)
            um._setze_aktiv(baum, True)
            welt.xml = um._als_text(baum)
        return antwort

    def voll(*a, **k):
        raise OSError("Platte voll")

    with monkeypatch.context() as m:
        if stelle in ("enable", "run"):
            welt.ablehnen = {stelle}
        elif stelle == "startpunkt":
            m.setattr(dauer, "startpunkt_setzen", voll)
        elif stelle == "freigabe":
            m.setattr(dauer, "sperre_setzen", lambda gesperrt: False)
        else:
            m.setattr(welt, "schtasks", {"ruecklesen": ruecklesen_scheitert, "bleibt_an": bleibt_an}[stelle])
        assert lauf(welt) == 1
    welt.ablehnen = set()
    aus = capsys.readouterr().out
    schritt, grund = ABBRUCH[stelle]
    assert "ABBRUCH bei Schritt " + schritt in aus and grund in aus
    assert welt.proz == []
    # Nur nach gescheitertem /run ist die Aufgabe schon eingeschaltet.
    assert um._aktiv(um._baum(welt.xml)) is (stelle == "run")
    merkzettel = Path(ablage_zustand.pfad(dauer.MERKZETTEL_NAME)).exists()
    assert merkzettel is (stelle in ("freigabe", "enable", "run"))
    assert dauer.ist_gesperrt() is (stelle not in ("enable", "run"))


STELLEN = ["ruecklesen", "bleibt_an", "startpunkt", "freigabe", "enable", "run"]


@pytest.mark.parametrize("stelle", STELLEN)
def test_halbe_ersteinrichtung_laesst_sich_wiederholen(klon, capsys, monkeypatch, stelle):
    welt = Welt(klon)
    abgebrochene_ersteinrichtung(welt, stelle, monkeypatch, capsys)
    assert lauf(welt) == 0
    assert dauer.ist_gesperrt() is False and len(welt.proz) == 2
    assert not sicherung().exists()


@pytest.mark.parametrize("stelle", STELLEN)
def test_halbe_ersteinrichtung_laesst_sich_zurueckstellen(klon, capsys, monkeypatch, stelle):
    welt = Welt(klon)
    abgebrochene_ersteinrichtung(welt, stelle, monkeypatch, capsys)
    assert lauf(welt, "--zurueck") == 0
    assert dauer.ist_gesperrt() is True and welt.proz == []
    assert um._aktiv(um._baum(welt.xml)) is False


def stoere_nach_dem_schreiben(welt, ruecklesen, wiederherstellen_scheitert=False):
    """Alter Rechner: das erste /create schreibt, danach weicht das Ruecklesen ab oder scheitert."""
    echt = welt.schtasks
    geschrieben = []

    def schtasks(*a):
        if a[0] == "/create":
            if geschrieben and wiederherstellen_scheitert:
                return 1, b"", "Zugriff verweigert"
            antwort = echt(*a)
            if not geschrieben:
                welt.xml = welt.xml.replace("herzschlag_nachzug.py", "verstuemmelt.py")
            geschrieben.append(a)
            return antwort
        if geschrieben and ruecklesen == "scheitert" and a[0] == "/query" and "/xml" in a:
            return 1, b"", "Ruecklesen verweigert"
        return echt(*a)

    welt.schtasks = schtasks
    return echt


@pytest.mark.parametrize("ruecklesen, grund", [
    ("weicht_ab", "stimmt nicht mit der geschriebenen"), ("scheitert", "Ruecklesen verweigert")])
def test_halb_geschrieben_alte_aufgabe_wieder_aktiv(klon, capsys, ruecklesen, grund):
    welt = alter_rechner(klon)
    stoere_nach_dem_schreiben(welt, ruecklesen)
    assert lauf(welt) == 1
    aus = capsys.readouterr().out
    assert grund in aus and "ACHTUNG" not in aus
    assert um._aktionen(um._baum(welt.xml)) == [(PY, ANMELDEN, ALT)] and um._aktiv(um._baum(welt.xml))
    assert not beendet(welt) and len(welt.proz) == 2


@pytest.mark.parametrize("ruecklesen", ["weicht_ab", "scheitert"])
def test_wiederherstellen_scheitert_handbefehl_hilft(klon, capsys, ruecklesen):
    welt = alter_rechner(klon)
    echt = stoere_nach_dem_schreiben(welt, ruecklesen, wiederherstellen_scheitert=True)
    assert lauf(welt) == 1
    aus = capsys.readouterr().out
    assert "ACHTUNG" in aus and not beendet(welt)
    # Die genannten Befehle woertlich ausfuehren: danach muss die alte Aufgabe wieder laufen koennen.
    hand = aus[aus.index("ACHTUNG"):aus.index("Bitte in einer PowerShell")]
    befehle = [z for z in hand.splitlines() if z.startswith("schtasks ")]
    assert str(sicherung()) in befehle[0]
    for zeile in befehle:
        teile = [t.strip('"') for t in re.findall(r'"[^"]*"|\S+', zeile)][1:]
        assert echt(*teile)[0] == 0
    assert um._aktionen(um._baum(welt.xml)) == [(PY, ANMELDEN, ALT)] and um._aktiv(um._baum(welt.xml))


def alte_sicherungen():
    return sorted(sicherung().parent.glob("aufgabe_vorher_*.xml"))


def aendere_aufgabe(welt, alt=None, neu=None, aktiv=None):
    text = welt.xml.replace(alt, neu) if alt else welt.xml
    baum = um._baum(text)
    if aktiv is not None:
        um._setze_aktiv(baum, aktiv)
    welt.xml = um._als_text(baum)


@pytest.mark.parametrize("aktiv", [True, False])
def test_gleiche_aktionen_lassen_sicherung_bytegleich(klon, aktiv):
    welt = alter_rechner(klon)
    assert lauf(welt) == 0
    erste = sicherung().read_bytes()
    assert lauf(welt, "--zurueck") == 0
    # Ausgeschaltet bzw. von Windows umgeschrieben (Zeitgrenze): dieselben Aktionen.
    aendere_aufgabe(welt, aktiv=aktiv)
    aendere_aufgabe(welt, "PT10M", "PT11M")
    assert lauf(welt) == 0
    assert sicherung().read_bytes() == erste and alte_sicherungen() == []


def test_geaenderte_aufgabe_neue_sicherung_alte_bleibt(klon, capsys):
    welt = alter_rechner(klon)
    assert lauf(welt) == 0
    erste = sicherung().read_bytes()
    assert lauf(welt, "--zurueck") == 0
    aendere_aufgabe(welt, "--worktrees-wurzel", "--takt 3 --worktrees-wurzel")
    capsys.readouterr()
    assert lauf(welt) == 0
    assert [p.read_bytes() for p in alte_sicherungen()] == [erste]
    assert "--takt 3" in sicherung().read_bytes().decode("utf-16")
    assert "Hinweis: die Aufgabe wurde geaendert" in capsys.readouterr().out
    assert not list(sicherung().parent.glob("*.neu"))


def test_ausgeschaltete_abweichende_fassung_wird_kein_ursprung(klon):
    welt = alter_rechner(klon)
    assert lauf(welt) == 0
    erste = sicherung().read_bytes()
    assert lauf(welt, "--zurueck") == 0
    aendere_aufgabe(welt, "--worktrees-wurzel", "--takt 3 --worktrees-wurzel", aktiv=False)
    assert lauf(welt) == 0
    assert sicherung().read_bytes() == erste and alte_sicherungen() == []
    assert "--takt" not in um._aktionen(um._baum(welt.xml))[1][1]


def test_unlesbare_sicherung_wird_nicht_ersetzt(klon, capsys):
    welt = alter_rechner(klon)
    sicherung().parent.mkdir(parents=True)
    sicherung().write_bytes(b"\xff\xfekaputt")
    assert lauf(welt) == 1
    assert "Sicherung" in capsys.readouterr().out
    assert sicherung().read_bytes() == b"\xff\xfekaputt" and welt.ereignisse == []


@pytest.mark.parametrize("stempel", [{"pid": None, "zeit": None}, {}, {"zeit": "gestern"},
                                     {"zeit": "2030-01-02T00:00:00"}])
def test_kaputtes_lebenszeichen_ist_nicht_bestaetigt(klon, capsys, stempel):
    welt = alter_rechner(klon)
    echt = welt.kinder_starten

    def start():
        welt.protokoll("anmelden_dauer_angelegt")
        echt()
        kaputt = dict(stempel)
        if kaputt:
            kaputt["pid"] = welt.naechste_pid - 1
        assert ablage_zustand.aendere(dauer.STEMPEL_NAME, lambda alt: kaputt)

    welt.beim_start = start
    assert lauf(welt) == 3
    assert "Noch nicht bestaetigt" in capsys.readouterr().out
    lauf(welt, "--pruefen")
    assert "Lebenszeichen: keins oder unbrauchbar" in capsys.readouterr().out


@pytest.mark.parametrize("befehl_, stand", [
    ((), "die alte Aufgabe"), (("--zurueck",), "der Stand von eben")])
def test_achtung_nennt_den_richtigen_stand(klon, capsys, befehl_, stand):
    welt = alter_rechner(klon)
    if befehl_:
        assert lauf(welt) == 0
        capsys.readouterr()
    stoere_nach_dem_schreiben(welt, "scheitert", wiederherstellen_scheitert=True)
    assert lauf(welt, *befehl_) == 1
    zeile = next(z for z in capsys.readouterr().out.splitlines() if "ACHTUNG" in z)
    assert "%s ist nicht wiederhergestellt" % stand in zeile


# --- Code-Review ec8e5a4 ------------------------------------------------------

def aktiv(welt):
    return um._aktiv(um._baum(welt.xml))


def ordner_der(welt):
    return um._aktionen(um._baum(welt.xml))[-1][2]


def unterbrich(welt, wann):
    """Strg+C in der ersten Wartepause, sobald `wann()` gilt."""
    echt = welt.schlaf

    def schlaf(sekunden):
        if wann():
            welt.schlaf = echt
            raise KeyboardInterrupt
        echt(sekunden)

    welt.schlaf = schlaf


def test_strg_c_vor_dem_beenden_alte_aufgabe_wieder_an(klon, capsys):
    welt = alter_rechner(klon)
    welt.aufgabe_laeuft = lambda: True
    unterbrich(welt, lambda: True)
    assert lauf(welt) == 1
    aus = capsys.readouterr().out
    assert "Warte, bis der laufende Aufgaben-Lauf endet" in aus
    assert "Strg+C" in aus and "--zurueck" in aus
    assert aktiv(welt) and ordner_der(welt) == ALT and not beendet(welt)


def test_strg_c_nach_dem_beenden_eine_aufgabe_aktiv(klon, capsys):
    welt = alter_rechner(klon)
    welt.beim_start = lambda: None
    unterbrich(welt, lambda: "run" in welt.ereignisse)
    assert lauf(welt) == 1
    aus = capsys.readouterr().out
    assert "Warte, bis der Herzschlag" in aus and "Strg+C" in aus
    assert "Aktiv ist jetzt die neue Aufgabe" in aus and aktiv(welt) and ordner_der(welt) == str(klon)


@pytest.mark.parametrize("argv", [(), ("--zurueck",)])
def test_orca_nicht_erreichbar_aendert_nichts(klon, capsys, argv):
    welt = alter_rechner(klon)
    if argv:
        assert lauf(welt) == 0
        welt.ereignisse.clear()
    welt.ablehnen = {"list"}
    assert lauf(welt, *argv) == 1
    aus = capsys.readouterr().out
    assert "Orca antwortet nicht" in aus and welt.ereignisse == []


def test_orca_faellt_vor_dem_beenden_aus(klon, capsys):
    welt = alter_rechner(klon)
    echt = welt.schtasks

    def schtasks(*a):
        antwort = echt(*a)
        if a[0] == "/create":
            welt.ablehnen = {"list"}
        return antwort

    welt.schtasks = schtasks
    assert lauf(welt) == 1
    assert "Orca antwortet nicht" in capsys.readouterr().out
    assert not beendet(welt) and aktiv(welt) and ordner_der(welt) == ALT


@pytest.mark.parametrize("stoerung", ["close", "list"])
def test_terminal_nach_dem_beenden_nur_warnung(klon, capsys, stoerung):
    welt = alter_rechner(klon)
    echt = welt.beenden

    def beenden(pid, start):
        welt.ablehnen = {stoerung}
        echt(pid, start)

    welt.beenden = beenden
    assert lauf(welt) == 0
    assert "Warnung" in capsys.readouterr().out and aktiv(welt)


@pytest.mark.parametrize("argv, welche, soll", [
    ((), "die neue Aufgabe", None), (("--zurueck",), "die alte Aufgabe", ALT)])
def test_nach_dem_beenden_bleibt_eine_aufgabe_aktiv(klon, capsys, argv, welche, soll):
    welt = alter_rechner(klon)
    if argv:
        assert lauf(welt) == 0
    capsys.readouterr()
    echt = welt.beenden

    def beenden(pid, start):
        if welt.ereignisse[-1].startswith("beenden"):
            raise um.UmstellFehler("Beenden verweigert")
        echt(pid, start)

    welt.beenden = beenden
    assert lauf(welt, *argv) == 1
    aus = capsys.readouterr().out
    assert "Beenden verweigert" in aus and "Aktiv ist jetzt " + welche in aus
    assert aktiv(welt) and ordner_der(welt) == (soll or str(klon))


def test_sperre_scheitert_beim_rueckweg_vor_dem_beenden(klon, monkeypatch):
    welt = Welt(klon)
    assert lauf(welt) == 0
    monkeypatch.setattr(dauer, "sperre_setzen", lambda gesperrt: False)
    welt.ereignisse.clear()
    assert lauf(welt, "--zurueck") == 1
    assert not beendet(welt) and len(welt.proz) == 2 and aktiv(welt)


@pytest.mark.parametrize("skript, ordner", [
    (ALT + r"\scripts\herzschlag_runner.py", ""),
    (r"scripts\herzschlag_runner.py", r"X:\erfunden\alias")])
def test_zurueck_bestaetigt_alten_herzschlag_trotz_pfadform(klon, skript, ordner):
    welt = alter_rechner(klon)
    welt.xml = welt.xml.replace(r"-B scripts\herzschlag_runner.py", '-B "%s"' % skript).replace(
        "<WorkingDirectory>%s</WorkingDirectory>" % ALT, "<WorkingDirectory>%s</WorkingDirectory>" % ordner)
    assert lauf(welt) == 0
    assert lauf(welt, "--zurueck") == 0
    assert welt.t < um.START_GRENZE_S


def test_abgeschaltete_aufgabe_bleibt_nach_fehlschlag_aus(klon):
    welt = alter_rechner(klon)
    aendere_aufgabe(welt, aktiv=False)
    welt.ablehnen = {"create"}
    assert lauf(welt) == 1
    assert aktiv(welt) is False and "enable" not in welt.ereignisse


def test_klon_aufgabe_ohne_sicherung_wird_vorher_gesichert(klon, capsys):
    welt = alter_rechner(klon)
    welt.xml = um._neue_aufgabe(welt.xml, klon)
    aendere_aufgabe(welt, aktiv=True)
    vorher = um._aktionen(um._baum(welt.xml))
    assert lauf(welt) == 0
    assert um._aktionen(um._baum(sicherung().read_bytes().decode("utf-16"))) == vorher
    assert lauf(welt, "--zurueck") == 0
    assert um._aktionen(um._baum(welt.xml)) == vorher


def test_klon_aufgabe_ist_selbst_die_quelle(klon):
    welt = alter_rechner(klon)
    assert lauf(welt) == 0
    erste = sicherung().read_bytes()
    aendere_aufgabe(welt, "--worktrees-wurzel", "--takt 3 --worktrees-wurzel")
    assert lauf(welt) == 0
    assert "--takt 3" in um._aktionen(um._baum(welt.xml))[1][1]
    assert sicherung().read_bytes() == erste


def test_neue_aufgabe_hat_zwanzig_minuten(klon):
    welt = alter_rechner(klon)
    assert lauf(welt) == 0
    assert "PT20M<" in welt.xml


@pytest.mark.parametrize("zweiter, grenze", [(False, 600), (True, 1200)])
def test_warten_auf_laufende_aufgabe_folgt_ihrer_zeitgrenze(klon, zweiter, grenze):
    welt = alter_rechner(klon)
    if zweiter:
        assert lauf(welt) == 0
    welt.aufgabe_laeuft = lambda: True
    anfang = welt.t
    assert lauf(welt) == 1
    assert welt.t - anfang == grenze


def test_aufruf_fehler_des_runners_bricht_ab(klon, capsys):
    welt = alter_rechner(klon)
    welt.beim_start = lambda: welt.protokoll("aufruf_fehler", grund="unbekannte Option")
    assert lauf(welt) == 1
    assert "unbekannte Option" in capsys.readouterr().out and welt.t < um.START_GRENZE_S


@pytest.mark.parametrize("zusatz", ["--run-cmd x", "--takt 0"])
def test_unbrauchbare_argumente_stoppen_in_der_vorpruefung(klon, capsys, zusatz):
    welt = alter_rechner(klon)
    welt.xml = welt.xml.replace("--worktrees-wurzel", zusatz + " --worktrees-wurzel")
    assert lauf(welt) == 1
    assert "Argumente" in capsys.readouterr().out and welt.ereignisse == []
    assert not Path(ablage_zustand.pfad(runner.PROTOKOLL_NAME)).exists()


@pytest.mark.parametrize("dauerhaft", [None, r"X:\anderswo"])
def test_ort_nur_in_der_sitzung_stoppt(klon, capsys, dauerhaft):
    welt = alter_rechner(klon)
    welt.dauerhaft = lambda name: dauerhaft
    assert lauf(welt) == 1
    assert "dauerhaft" in capsys.readouterr().out and welt.ereignisse == []


@pytest.mark.parametrize("spaeter_s, erwartet_s", [(1000, 880), (-1000, -120)])
def test_erneute_ersteinrichtung_startpunkt_nie_zurueck(klon, spaeter_s, erwartet_s):
    welt = Welt(klon)
    assert lauf(welt) == 0
    assert lauf(welt, "--zurueck") == 0
    welt.t = spaeter_s if spaeter_s > 0 else 0
    if spaeter_s < 0:  # Merkzettel liegt spaeter als jetzt minus 120 s
        welt.t = 0
        dauer.startpunkt_setzen((BASIS + datetime.timedelta(seconds=5000)).isoformat(), erzwingen=True)
        erwartet_s = 5000
    assert lauf(welt) == 0
    seit = ablage_zustand.lies(dauer.MERKZETTEL_NAME)["since"]
    assert datetime.datetime.fromisoformat(seit) == BASIS + datetime.timedelta(seconds=erwartet_s)


def test_geaenderte_ausloeser_werden_auch_beim_zweiten_lauf_zurueckgeschrieben(klon):
    welt = alter_rechner(klon)
    assert lauf(welt) == 0
    echt = welt.schtasks
    geschrieben = []

    def schtasks(*a):
        antwort = echt(*a)
        if a[0] == "/create":
            if not geschrieben:  # Windows legt den Takt anders an als geschrieben
                welt.xml = welt.xml.replace("PT5M<", "PT1H<")
            geschrieben.append(a)
        return antwort

    welt.schtasks = schtasks
    assert lauf(welt) == 1
    assert "PT5M<" in welt.xml and aktiv(welt)


@pytest.mark.parametrize("fehlt", ["herzschlag_runner.py", "herzschlag_dauer.py", "pythonw.exe"])
def test_zurueck_ohne_alte_kopie_aendert_nichts(klon, capsys, fehlt):
    welt = alter_rechner(klon)
    assert lauf(welt) == 0
    welt.ereignisse.clear()
    welt.fehlt = {fehlt}
    assert lauf(welt, "--zurueck") == 1
    aus = capsys.readouterr().out
    assert fehlt in aus and "abgebrochen bei Schritt 0" in aus
    assert welt.ereignisse == [] and len(welt.proz) == 2


def test_sperre_gilt_auch_ohne_aufgabe_mit_sicherung(klon, capsys):
    welt = alter_rechner(klon)
    assert lauf(welt) == 0
    welt.xml, welt.proz = None, []
    assert dauer.sperre_setzen(True)
    welt.ereignisse.clear()
    for argv in (("--pruefen",), ()):
        assert lauf(welt, *argv) == 1
        assert "nicht selbst frei" in capsys.readouterr().out
    assert welt.ereignisse == [] and welt.xml is None


def test_zurueck_bei_sperre_aendert_nichts(klon, capsys):
    welt = alter_rechner(klon)
    assert lauf(welt) == 0
    welt.ereignisse.clear()
    assert dauer.sperre_setzen(True)
    assert lauf(welt, "--zurueck") == 1
    aus = capsys.readouterr().out
    assert "gesperrt" in aus and "abgebrochen bei Schritt 0" in aus
    assert welt.ereignisse == [] and len(welt.proz) == 2


@pytest.mark.parametrize("wo", ["konsole", "neben", "darueber"])
def test_virtuelle_umgebung_stoppt_in_der_vorpruefung(klon, capsys, wo):
    welt = alter_rechner(klon)
    ordner = ntpath.dirname(PY)
    if wo == "konsole":
        welt.venv_konsole = True
    else:
        welt.venv = {ntpath.join(ordner if wo == "neben" else ntpath.dirname(ordner), "pyvenv.cfg")}
    assert lauf(welt) == 1
    assert "virtuelle" in capsys.readouterr().out and welt.ereignisse == []


@pytest.mark.parametrize("fehler", [um.UmstellFehler("Prozessliste unvollstaendig"),
                                    subprocess.TimeoutExpired("powershell", 60)])
@pytest.mark.parametrize("dauernd", [False, True])
def test_gescheiterte_prozessabfrage_beim_bestaetigen(klon, capsys, fehler, dauernd):
    welt = alter_rechner(klon)
    echt = welt.prozesse
    rest = [None] if not dauernd else []

    def prozesse():
        if "run" in welt.ereignisse and (dauernd or rest):
            if rest:
                rest.pop()
            raise fehler
        return echt()

    welt.prozesse = prozesse
    assert lauf(welt) == (3 if dauernd else 0)
    aus = capsys.readouterr().out
    assert "ABBRUCH" not in aus
    if dauernd:
        assert "Noch nicht bestaetigt" in aus and str(fehler) in aus


def test_nach_dem_start_bleibt_die_neue_aufgabe(klon, capsys):
    welt = alter_rechner(klon)
    welt.proz = []  # nichts zu beenden
    welt.beim_start = lambda: welt.protokoll("anmelden_fehler", grund="Orca weg")
    assert lauf(welt) == 1
    assert "Aktiv ist jetzt die neue Aufgabe" in capsys.readouterr().out
    assert aktiv(welt) and ordner_der(welt) == str(klon)


def test_eingerichteter_rechner_ist_keine_ersteinrichtung_mehr(klon, capsys):
    welt = Welt(klon)
    assert lauf(welt) == 0
    aendere_aufgabe(welt, aktiv=False)
    assert dauer.sperre_setzen(True)
    capsys.readouterr()
    assert lauf(welt) == 1
    assert "nicht selbst frei" in capsys.readouterr().out and dauer.ist_gesperrt()
    assert lauf(welt, "--zurueck") == 0
    assert lauf(welt) == 0 and dauer.ist_gesperrt() is False


@pytest.mark.parametrize("wann", ["vor_dem_beenden", "nach_dem_beenden"])
def test_zweites_strg_c_zeigt_die_handbefehle(klon, capsys, wann):
    welt = alter_rechner(klon)
    echt = welt.schtasks

    def schtasks(*a):
        if a[-1] == "/enable":  # zweites Strg+C mitten im Aufraeumen
            raise KeyboardInterrupt
        return echt(*a)

    welt.schtasks = schtasks
    if wann == "vor_dem_beenden":
        welt.aufgabe_laeuft = lambda: True
        unterbrich(welt, lambda: True)
    else:
        echt_beenden = welt.beenden

        def beenden(pid, start):
            echt_beenden(pid, start)
            raise KeyboardInterrupt

        welt.beenden = beenden
    assert lauf(welt) == 1
    aus = capsys.readouterr().out
    assert "Raeume auf" in aus and "ACHTUNG" in aus
    assert "schtasks /change /tn %s /enable" % um.AUFGABE in aus


@pytest.mark.parametrize("was", ["ordner", "herkunft"])
def test_nur_der_ks_bau_klon_wird_ziel(klon, capsys, was):
    welt = alter_rechner(klon)
    if was == "ordner":
        welt.klon = klon.parents[1] / "Bau_System"
    else:
        welt.herkunft = "https://example.invalid/erfunden/anderes.git"
    assert lauf(welt) == 1
    assert "nicht der ks-bau-Klon" in capsys.readouterr().out and welt.ereignisse == []


def test_orca_pfad_der_ersteinrichtung_kommt_aus_der_aufloesung(klon):
    welt = Welt(klon)
    welt.orca_weg = lambda: [r"X:\erfunden\werkzeuge\orca.exe"]
    assert lauf(welt) == 0
    assert '--orca-bin "X:\\erfunden\\werkzeuge\\orca.exe"' in um._aktionen(um._baum(welt.xml))[1][1]


def test_unlesbare_prozesse_stehen_in_der_schlussmeldung(klon, capsys):
    welt = alter_rechner(klon)
    echt = welt.prozesse
    welt.prozesse = lambda: (echt()[0], [4711])
    for argv in ((), ("--zurueck",)):
        assert lauf(welt, *argv) == 0
        ende = capsys.readouterr().out.strip().splitlines()[-1]
        assert "1 Python-Prozess(e) nicht lesbar" in ende and "keiner aus der alten" not in ende


# --- Code-Review e614119 ------------------------------------------------------

def spaeter_bewusst_gesperrt(welt, capsys):
    """Mensch schaltet die Aufgabe aus und sperrt: der Befehl darf nicht selbst freigeben."""
    aendere_aufgabe(welt, aktiv=False)
    assert dauer.sperre_setzen(True)
    welt.ereignisse.clear()
    capsys.readouterr()
    assert lauf(welt) == 1
    assert "nicht selbst frei" in capsys.readouterr().out
    assert dauer.ist_gesperrt() is True and welt.ereignisse == []


@pytest.mark.parametrize("erneuter_aufruf", [False, True])
def test_nach_exit_3_bleibt_eine_spaetere_sperre(klon, capsys, erneuter_aufruf):
    """cr-a975442c8f6a-e614119-1"""
    welt = Welt(klon)
    welt.beim_start = lambda: None
    assert lauf(welt) == 3
    if erneuter_aufruf:  # eingeschaltete Aufgabe: der erneute Aufruf geht weiter
        welt.beim_start = welt.normaler_start
        assert lauf(welt) == 0
    spaeter_bewusst_gesperrt(welt, capsys)


@pytest.mark.parametrize("wie", ["run_abgelehnt", "strg_c_beim_warten", "strg_c_beim_einschalten"])
def test_abbruch_nach_dem_einschalten_bleibt_eine_spaetere_sperre(klon, capsys, wie):
    """cr-a975442c8f6a-e614119-1"""
    welt = Welt(klon)
    echt = welt.schtasks
    if wie == "run_abgelehnt":
        welt.ablehnen = {"run"}
    elif wie == "strg_c_beim_warten":
        welt.beim_start = lambda: None
        unterbrich(welt, lambda: "run" in welt.ereignisse)
    else:
        def schtasks(*a):
            antwort = echt(*a)
            if a[-1] == "/enable" and welt.ereignisse.count("enable") == 1:
                raise KeyboardInterrupt
            return antwort

        welt.schtasks = schtasks
    assert lauf(welt) == 1
    assert aktiv(welt)
    welt.ablehnen = set()
    welt.schtasks = echt
    spaeter_bewusst_gesperrt(welt, capsys)


@pytest.mark.parametrize("wiederherstellen", ["gelingt", "scheitert"])
def test_strg_c_beim_aufheben_der_sperre_stellt_trotzdem_her(klon, capsys, monkeypatch, wiederherstellen):
    """cr-a975442c8f6a-e614119-2"""
    welt = Welt(klon)
    assert lauf(welt) == 0
    capsys.readouterr()
    echt_sperre, echt_sch = dauer.sperre_setzen, welt.schtasks

    def sperre(gesperrt):
        if not gesperrt:
            raise KeyboardInterrupt
        return echt_sperre(gesperrt)

    def beenden(pid, start):
        raise KeyboardInterrupt

    def schtasks(*a):
        if wiederherstellen == "scheitert" and a[-1] == "/enable":
            raise KeyboardInterrupt
        return echt_sch(*a)

    monkeypatch.setattr(dauer, "sperre_setzen", sperre)
    welt.beenden, welt.schtasks = beenden, schtasks
    assert lauf(welt, "--zurueck") == 1
    aus = capsys.readouterr().out
    assert 'herzschlag_dauer.py" sperre aus' in aus
    if wiederherstellen == "gelingt":
        assert "ist wieder aktiv" in aus and aktiv(welt)
    else:
        assert "schtasks /change /tn %s /enable" % um.AUFGABE in aus


@pytest.mark.parametrize("ersteinrichtung", [True, False])
def test_fehlendes_psutil_stoppt_in_der_vorpruefung(klon, capsys, ersteinrichtung):
    """cr-a975442c8f6a-e614119-3"""
    welt = Welt(klon) if ersteinrichtung else alter_rechner(klon)
    welt.ohne_psutil = True
    assert lauf(welt) == 1
    aus = capsys.readouterr().out
    python = r"X:\erfunden\py\python.exe"
    assert '& "%s" -m pip install psutil' % python in aus
    assert welt.importe == [(python, "psutil")] and welt.ereignisse == []


@pytest.mark.parametrize("rc, soll", [(0, True), (1, False)])
def test_import_probe_wertet_nur_den_exit_code(rc, soll):
    """cr-a975442c8f6a-e614119-3"""
    aussen = um.Aussen()
    aufrufe = []
    aussen._lauf = lambda teile: aufrufe.append(teile) or (rc, b"", "")
    assert aussen.importiert("py.exe", "psutil") is soll
    assert aufrufe == [["py.exe", "-B", "-c", "import psutil"]]


@pytest.mark.parametrize("danach, laut", [
    (([], []), False),
    (([(7, 99, "python.exe neu.py")], []), False),
    (([(7, 70, "python.exe alt.py")], []), True),
    (([], [7]), True),
], ids=["weg", "pid_neu_vergeben", "lebt_noch", "unlesbar"])
def test_beenden_verschwundener_prozess_ist_erreicht(danach, laut):
    """cr-a975442c8f6a-e614119-4"""
    aussen = um.Aussen()

    def powershell(text):
        raise um.UmstellFehler("Stop-Process verweigert")

    aussen._powershell = powershell
    aussen.prozesse = lambda: danach
    if laut:
        with pytest.raises(um.UmstellFehler, match="verweigert"):
            aussen.beenden(7, 70)
    else:
        aussen.beenden(7, 70)


LEER_ORCA = r"X:\erfunden mit leer\orca.exe"


@pytest.mark.parametrize("form", ['--orca-bin="%s"', '"--orca-bin=%s"', '--orca-bin "%s"'],
                         ids=["wert_in_anfuehrung", "ganz_in_anfuehrung", "zwei_teile"])
def test_orca_pfad_mit_leerzeichen_wird_nach_windows_regeln_gelesen(klon, form):
    """cr-a975442c8f6a-e614119-5"""
    welt = alter_rechner(klon)
    baum = um._baum(welt.xml)
    feld = baum.find(".//{%s}Arguments" % um.NS)
    feld.text = feld.text.replace('--orca-bin "%s"' % ORCA, form % LEER_ORCA)
    welt.xml = um._als_text(baum)
    assert lauf(welt) == 0
    assert set(welt.orca_aufrufe) == {LEER_ORCA}


def test_zerlegen_kennt_maskierte_anfuehrungszeichen():
    """cr-a975442c8f6a-e614119-5"""
    assert um._zerlegen('a "[\\"x y\\"]" c:\\d\\ "e\\\\" ""') == ["a", '["x y"]', "c:\\d\\", "e\\", ""]


# --- Code-Review d9cde70 ------------------------------------------------------

def vermerk():
    return (sicherung().parent / um.VERMERK_NAME).read_text(encoding="utf-8")


@pytest.mark.parametrize("sperrdatei", ["gesetzt", "fehlt"])
def test_eingerichtet_ohne_aufgabe_gibt_sperre_nicht_frei(klon, capsys, sperrdatei):
    """cr-46e2ad16077d-d9cde70-2"""
    welt = Welt(klon)
    assert lauf(welt) == 0
    welt.xml, welt.proz = None, []
    if sperrdatei == "gesetzt":
        assert dauer.sperre_setzen(True)
    else:
        Path(ablage_zustand.pfad(dauer.SPERRE_NAME)).unlink()
    welt.ereignisse.clear()
    capsys.readouterr()
    for argv in (("--pruefen",), ()):
        assert lauf(welt, *argv) == 1
        aus = capsys.readouterr().out
        assert "nicht selbst frei" in aus and 'herzschlag_dauer.py" sperre aus' in aus
    assert welt.ereignisse == [] and welt.xml is None and dauer.ist_gesperrt() is True
    assert vermerk() == um.VERMERK_EINGERICHTET
    # Der genannte Weg: von Hand freigeben, derselbe Befehl richtet wieder ein.
    assert dauer.sperre_setzen(False)
    assert lauf(welt) == 0
    assert welt.ereignisse == ["create", "enable", "run"] and len(welt.proz) == 2


def test_abbruch_beim_neu_anlegen_bleibt_eine_spaetere_sperre(klon, capsys):
    """cr-46e2ad16077d-d9cde70-2: derselbe Fehler ueber eine halb angelegte Aufgabe."""
    welt = Welt(klon)
    assert lauf(welt) == 0
    welt.xml, welt.proz = None, []
    welt.ablehnen = {"enable"}
    assert lauf(welt) == 1
    welt.ablehnen = set()
    assert not aktiv(welt)
    spaeter_bewusst_gesperrt(welt, capsys)


def test_erneute_ersteinrichtung_mit_laufendem_herzschlag_bricht_ab(klon, capsys):
    """cr-46e2ad16077d-d9cde70-3"""
    welt = Welt(klon)
    assert lauf(welt) == 0
    assert lauf(welt, "--zurueck") == 0
    welt.neu(befehl(klon, "schleife"))  # von Hand in einer Konsole gestartet
    welt.ereignisse.clear()
    capsys.readouterr()
    assert lauf(welt) == 1
    aus = capsys.readouterr().out
    assert "vor der Ersteinrichtung laeuft schon" in aus and "abgebrochen bei Schritt 0" in aus
    assert welt.ereignisse == [] and len(welt.proz) == 1
    assert aktiv(welt) is False and dauer.ist_gesperrt() is True
