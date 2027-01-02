"""#5849 E1: geplante Aufgaben auf die Werkzeug-Kopie umstellen (alles nach aussen nachgestellt).

Gefangene Fehler: Aendern im Trockenlauf, zweiter Dauerlaeufer, mehr als der Skript-Pfad
geaendert, kein Rueckweg, Aendern ohne Rechte/Variable/Klon. Naechster Bestand:
test_herzschlag_umstellen.py prueft nur die Herzschlag-Aufgabe.
"""
import datetime
import ntpath
import os
from pathlib import Path
import xml.etree.ElementTree as ET

import subprocess

import pytest

import aufgaben_umstellen as au
import herzschlag_umstellen as hu

PYTHON = r"C:\py\python.exe"
HAUPT = r"C:\haupt"
ARGUMENTE = {
    "KS-Modell-Hinweise": r"-B scripts\langfuse_modell_bericht.py --hinweise-schreiben --ohne-kosten",
    "KS_set_phase": r'"C:\haupt\scripts\set_phase_prom.py" --prom-datei C:\t\a.prom',
    "KS_lastwaechter": r'"C:\haupt\scripts\lastwaechter.py" schleife',
    "KS_wartezeit": r'"C:\haupt\scripts\wartezeit_auswertung.py" --seit-tage 7',
    "KS_kurzlebig": r'"C:\haupt\docs\befunde\w8_ruhe\startmessung.py" --prom-datei C:\t\k.prom --dauer 0',
}
NAMEN_IN_KOPIE = ("langfuse_modell_bericht.py", "set_phase_prom.py", "lastwaechter.py",
                  "wartezeit_auswertung.py", "kurzlebig_messen.py")


def aufgabe(argumente):
    return (
        '<?xml version="1.0" encoding="UTF-16"?>\n<Task version="1.4" xmlns="%s">'
        "<Triggers><BootTrigger><Enabled>true</Enabled></BootTrigger></Triggers>"
        '<Principals><Principal id="Author"><UserId>konto</UserId><LogonType>S4U</LogonType>'
        "</Principal></Principals><Settings><Enabled>true</Enabled></Settings>"
        '<Actions Context="Author"><Exec><Command>%s</Command><Arguments>%s</Arguments>'
        "<WorkingDirectory>%s</WorkingDirectory></Exec></Actions></Task>"
    ) % (hu.NS, PYTHON, argumente.replace("&", "&amp;"), HAUPT)


class Welt(au.Aussen):
    """Aufgabenplaner und Prozesse im Speicher."""

    def __init__(self):
        self.env = {}
        self.aufgaben = {name: aufgabe(args) for name, args in ARGUMENTE.items()}
        self.prozessliste = {}  # pid -> (Aufgabe, Befehlszeile)
        self.aufrufe = []
        self.naechste_pid = 100
        self.zeit = 0.0
        self.variable = HAUPT
        self.gesperrt = set()     # Aufgaben ohne Schreibrecht
        self.haengt = set()       # Aufgaben, deren Prozess nicht endet
        self.create_fehler = []   # Aufgaben, deren naechstes /create scheitert
        self.unlesbar = []        # PIDs der Python-Prozesse ohne lesbare Befehlszeile
        self.unlesbar_nach_ende = set()  # Aufgaben, deren Prozess bei /end unlesbar weiterlebt
        self.abfrage_bricht = None  # "einmal" | "dauerhaft": Abfragen scheitern nach /end
        self.beendet = False
        for name in au.DAUERLAEUFER:
            self._starten(name)

    def _starten(self, name):
        argumente = hu._aktionen(hu._baum(self.aufgaben[name]))[0][1]
        self.naechste_pid += 1
        self.prozessliste[self.naechste_pid] = (name, '"%s" %s' % (PYTHON, argumente))

    def schtasks(self, *argumente):
        befehl = argumente[0]
        if befehl == "/query" and "/tn" not in argumente:
            return 0, "".join('"\\%s","x","y"\r\n' % n for n in self.aufgaben).encode("latin-1"), ""
        name = argumente[argumente.index("/tn") + 1]
        if befehl == "/query":
            return 0, self.aufgaben[name].encode("utf-16"), ""
        self.aufrufe.append((befehl, name))
        if befehl == "/create":
            pfad = Path(argumente[argumente.index("/xml") + 1])
            self.aufgaben[name] = pfad.read_bytes().decode("utf-16")
            if name in self.create_fehler:  # halb geschrieben: genau dafuer gibt es den Rueckweg
                self.create_fehler.remove(name)
                return 1, b"", "Zugriff verweigert"
        elif befehl == "/run":
            self._starten(name)
        elif befehl == "/end" and name not in self.haengt:
            self.beendet = True
            if name in self.unlesbar_nach_ende:
                self.unlesbar += [p for p, w in self.prozessliste.items() if w[0] == name]
            self.prozessliste = {p: w for p, w in self.prozessliste.items() if w[0] != name}
        return 0, b"", ""

    def prozesse(self):
        if self.beendet and self.abfrage_bricht == "dauerhaft":
            raise hu.UmstellFehler("Prozessliste unvollstaendig")
        return ([(pid, pid, befehl) for pid, (_, befehl) in self.prozessliste.items()],
                list(self.unlesbar))

    def beenden(self, pid, start):
        if self.prozessliste[pid][0] not in self.haengt:
            del self.prozessliste[pid]

    def aufgabe_laeuft(self, name):
        if self.beendet and self.abfrage_bricht:
            if self.abfrage_bricht == "einmal":
                self.abfrage_bricht = None
            raise hu.UmstellFehler("Zustand der Aufgabe %s nicht lesbar" % name)
        return any(n == name for n, _ in self.prozessliste.values())

    def darf_aendern(self, name):
        return name not in self.gesperrt

    def datei_da(self, pfad):
        return HAUPT in pfad or os.path.isfile(pfad)  # den Hauptordner gibt es nur gedacht

    def git(self, klon, *argumente):
        return 0, "https://example.invalid/x/ks-bau.git"

    def dauerhaft(self, name):
        return self.variable

    def uhr(self):
        return self.zeit

    def schlaf(self, sekunden):
        self.zeit += sekunden

    def jetzt(self):
        return datetime.datetime(2026, 1, 1, tzinfo=datetime.timezone.utc)

    def skripte(self, name):
        """Skript-Pfade der laufenden Prozesse einer Aufgabe."""
        return [hu._zerlegen(befehl)[1] for n, befehl in self.prozessliste.values() if n == name]

    def argumente(self, name):
        return hu._aktionen(hu._baum(self.aufgaben[name]))[0][1]


@pytest.fixture
def klon(tmp_path):
    ordner = tmp_path / "ks-bau" / "_haupt"
    (ordner / "scripts").mkdir(parents=True)
    for name in NAMEN_IN_KOPIE:
        (ordner / "scripts" / name).write_text("", encoding="utf-8")
    return ordner


@pytest.fixture
def welt():
    return Welt()


def lauf(welt, klon, *argumente):
    return au.main(list(argumente), aussen=welt, klon=klon)


def ohne_argumente(xml):
    baum = hu._baum(xml)
    baum.find(".//{%s}Arguments" % hu.NS).text = ""
    return ET.tostring(baum)


def im_klon(klon, datei):
    return str(klon / "scripts" / datei)


def test_pruefen_aendert_nichts(welt, klon, capsys):
    vorher = dict(welt.aufgaben), dict(welt.prozessliste)
    assert lauf(welt, klon, "--pruefen") == 0
    assert lauf(welt, klon) == 0  # ohne Schalter: ebenfalls Trockenlauf
    assert (welt.aufgaben, welt.prozessliste) == vorher and welt.aufrufe == []
    assert not (Path(au.ablage_zustand.ordner()) / au.SICHERUNG_ORDNER).exists()
    letzte = capsys.readouterr().out.strip().splitlines()[-1]
    assert letzte == 'python "%s" --ausfuehren' % im_klon(klon, "aufgaben_umstellen.py")


def test_kein_zweiter_dauerlaeufer(welt, klon):
    assert lauf(welt, klon, "--ausfuehren") == 0
    assert welt.skripte("KS_lastwaechter") == [im_klon(klon, "lastwaechter.py")]
    assert welt.skripte("KS_kurzlebig") == [im_klon(klon, "kurzlebig_messen.py")]
    welt.aufrufe.clear()
    assert lauf(welt, klon, "--ausfuehren") == 0  # zweiter Befehl: nichts mehr zu tun
    assert welt.aufrufe == []


def test_nur_der_skriptpfad_aendert_sich(welt, klon):
    vorher = dict(welt.aufgaben)
    assert lauf(welt, klon, "--ausfuehren") == 0
    for name, datei in zip(ARGUMENTE, NAMEN_IN_KOPIE):
        assert ohne_argumente(welt.aufgaben[name]) == ohne_argumente(vorher[name]), name
        alt = ARGUMENTE[name]
        treffer = au._SKRIPT.search(alt)
        neu = im_klon(klon, datei)
        if treffer.group().startswith('"') or " " in neu:
            neu = '"%s"' % neu
        assert welt.argumente(name) == alt[:treffer.start()] + neu + alt[treffer.end():], name


def test_relatives_skript_wird_absolut(welt, klon):
    assert lauf(welt, klon, "--ausfuehren") == 0
    teile = hu._zerlegen(welt.argumente("KS-Modell-Hinweise"))
    assert teile[1] == im_klon(klon, "langfuse_modell_bericht.py") and os.path.isabs(teile[1])
    assert hu._aktionen(hu._baum(welt.aufgaben["KS-Modell-Hinweise"]))[0][2] == HAUPT


def test_zurueck_stellt_vorzustand_her(welt, klon):
    vorher = {n: hu._definition(hu._baum(x)) for n, x in welt.aufgaben.items()}
    assert lauf(welt, klon, "--ausfuehren") == 0
    assert lauf(welt, klon, "--zurueck") == 0
    assert {n: hu._definition(hu._baum(x)) for n, x in welt.aufgaben.items()} == vorher
    assert welt.skripte("KS_lastwaechter") == [r"C:\haupt\scripts\lastwaechter.py"]
    assert welt.skripte("KS_kurzlebig") == [r"C:\haupt\docs\befunde\w8_ruhe\startmessung.py"]


def test_fehlende_variable_bricht_ab(welt, klon, capsys):
    welt.variable = None
    assert lauf(welt, klon, "--ausfuehren") == 1
    assert welt.aufrufe == [] and "KS_SYSTEM_ORT" in capsys.readouterr().out


def test_fehlende_rechte_vor_erster_aenderung(welt, klon, capsys):
    welt.gesperrt = {"KS_kurzlebig"}  # die letzte in der Reihe: trotzdem vorher gemeldet
    assert lauf(welt, klon, "--pruefen") == 1
    assert "keine Schreibrechte auf KS_kurzlebig" in capsys.readouterr().out
    assert lauf(welt, klon, "--ausfuehren") == 1
    assert welt.aufrufe == []


def test_fehler_beim_anlegen_spielt_xml_zurueck(welt, klon, capsys):
    vorher = hu._definition(hu._baum(welt.aufgaben["KS_lastwaechter"]))
    welt.create_fehler = ["KS_lastwaechter"]
    assert lauf(welt, klon, "--ausfuehren") == 1
    assert hu._definition(hu._baum(welt.aufgaben["KS_lastwaechter"])) == vorher
    assert welt.skripte("KS_lastwaechter") == [r"C:\haupt\scripts\lastwaechter.py"]
    assert "ist wieder wie vorher" in capsys.readouterr().out


def test_alter_dauerlaeufer_endet_nicht_kein_start(welt, klon, capsys):
    vorher = welt.aufgaben["KS_lastwaechter"]
    welt.haengt = {"KS_lastwaechter"}
    assert lauf(welt, klon, "--ausfuehren") == 1
    assert welt.aufgaben["KS_lastwaechter"] == vorher
    assert welt.skripte("KS_lastwaechter") == [r"C:\haupt\scripts\lastwaechter.py"]
    assert not [a for a in welt.aufrufe if a[0] in ("/create", "/run") and a[1] == "KS_lastwaechter"]
    assert "kein zweiter Start" in capsys.readouterr().out


def test_ziel_kein_klon_aendert_nichts(welt, klon, tmp_path, capsys):
    fremd = tmp_path / "anderer_ordner"
    assert lauf(welt, fremd, "--ausfuehren") == 1
    assert welt.aufrufe == [] and "kein Werkzeug-Klon" in capsys.readouterr().out


# Audit 51974d0c193a, cr-2 (unlesbare PIDs verworfen). Nachbar: test_alter_dauerlaeufer_endet_nicht_kein_start.
@pytest.mark.parametrize("wann", ["vorher", "waehrend"])
def test_unlesbarer_python_prozess_verhindert_zweiten_lauf(welt, klon, capsys, wann):
    if wann == "vorher":
        welt.unlesbar = [999]
    else:
        welt.unlesbar_nach_ende = {"KS_lastwaechter"}
    assert lauf(welt, klon, "--ausfuehren") == 1
    assert not [a for a in welt.aufrufe if a[0] in ("/create", "/run") and a[1] == "KS_lastwaechter"]
    aus = capsys.readouterr().out
    assert "nicht lesbar" in aus and str(welt.unlesbar[0]) in aus
    if wann == "vorher":
        assert welt.aufrufe == []


# Messung 2026-12-30 (Nachbesserung zu cr-2): startende/endende Prozesse sind kurz unlesbar.
# Nachbar: test_unlesbarer_python_prozess_verhindert_zweiten_lauf.
@pytest.mark.parametrize("dauer", ["kurz", "dauerhaft"])
def test_nur_dauerhaft_unlesbar_ist_ein_hindernis(welt, klon, dauer):
    abfragen = []
    echt = welt.prozesse

    def prozesse():
        abfragen.append(1)
        liste, _ = echt()
        return liste, [999] if dauer == "dauerhaft" or len(abfragen) == 1 else []

    welt.prozesse = prozesse
    assert lauf(welt, klon, "--ausfuehren") == (1 if dauer == "dauerhaft" else 0)
    assert bool(welt.aufrufe) is (dauer == "kurz")


# Audit 51974d0c193a, cr-4 (Beenden scheitert mittendrin). Nachbar: test_alter_dauerlaeufer_endet_nicht_kein_start.
@pytest.mark.parametrize("abfrage", ["einmal", "dauerhaft"])
def test_beenden_scheitert_mittendrin(welt, klon, capsys, abfrage):
    vorher = welt.aufgaben["KS_lastwaechter"]
    welt.abfrage_bricht = abfrage
    assert lauf(welt, klon, "--ausfuehren") == 1
    assert welt.aufgaben["KS_lastwaechter"] == vorher
    aus = capsys.readouterr().out
    if abfrage == "einmal":  # nachweislich aus: genau einmal wieder an
        assert welt.skripte("KS_lastwaechter") == [r"C:\haupt\scripts\lastwaechter.py"]
    else:  # nicht feststellbar: kein Start, laute Meldung mit Befehl
        assert ("/run", "KS_lastwaechter") not in welt.aufrufe
        assert "ACHTUNG" in aus and "schtasks /run /tn KS_lastwaechter" in aus


# Audit 51974d0c193a, cr-5 ("schon umgestellt" ohne Lauf-Kontrolle). Nachbar: test_kein_zweiter_dauerlaeufer.
@pytest.mark.parametrize("schalter", ["--ausfuehren", "--zurueck"])
def test_schon_richtig_heisst_genau_ein_lauf(welt, klon, capsys, schalter):
    assert lauf(welt, klon, "--ausfuehren") == 0
    if schalter == "--zurueck":
        assert lauf(welt, klon, "--zurueck") == 0
    welt.prozessliste = {p: w for p, w in welt.prozessliste.items() if w[0] != "KS_lastwaechter"}
    capsys.readouterr()
    if schalter == "--ausfuehren":  # der Probelauf gilt nur dem Umstellen
        assert lauf(welt, klon, "--pruefen") == 0
        assert "KS_lastwaechter laeuft nicht" in capsys.readouterr().out
    assert lauf(welt, klon, schalter) == 0
    assert len(welt.skripte("KS_lastwaechter")) == 1
    welt._starten("KS_lastwaechter")
    welt.aufrufe.clear()
    capsys.readouterr()
    assert lauf(welt, klon, schalter) == 1
    assert "KS_lastwaechter laeuft 2-mal" in capsys.readouterr().out and welt.aufrufe == []


# Audit 51974d0c193a, cr-6 (--zurueck alles oder nichts). Nachbar: test_zurueck_stellt_vorzustand_her.
@pytest.mark.parametrize("fall", ["aufgabe_fehlt", "skript_fehlt"])
def test_zurueck_ueberspringt_nur_die_betroffene(welt, klon, capsys, fall):
    vorher = {n: hu._definition(hu._baum(x)) for n, x in welt.aufgaben.items()}
    assert lauf(welt, klon, "--ausfuehren") == 0
    if fall == "aufgabe_fehlt":
        del welt.aufgaben["KS_kurzlebig"]
    else:
        welt.datei_da = lambda pfad: "startmessung" not in pfad and not pfad.endswith("pyvenv.cfg")
    capsys.readouterr()
    assert lauf(welt, klon, "--zurueck") == 1
    for name, xml in welt.aufgaben.items():
        if name != "KS_kurzlebig":
            assert hu._definition(hu._baum(xml)) == vorher[name], name
    assert "UEBERSPRUNGEN: KS_kurzlebig" in capsys.readouterr().out


def ohne_lauf(welt, name):
    welt.prozessliste = {p: w for p, w in welt.prozessliste.items() if w[0] != name}


# Audit 993c48b9c7f1, cr-1. Nachbar: test_schon_richtig_heisst_genau_ein_lauf.
@pytest.mark.parametrize("schalter", ["--ausfuehren", "--zurueck"])
def test_lauf_aus_falschem_ordner_wird_ersetzt(welt, klon, capsys, schalter):
    assert lauf(welt, klon, "--ausfuehren") == 0
    soll, falsch = im_klon(klon, "lastwaechter.py"), r"C:\haupt\scripts\lastwaechter.py"
    if schalter == "--zurueck":
        assert lauf(welt, klon, "--zurueck") == 0
        soll, falsch = falsch, soll
    ohne_lauf(welt, "KS_lastwaechter")
    welt.prozessliste[900] = ("KS_lastwaechter", '"%s" "%s" schleife' % (PYTHON, falsch))
    capsys.readouterr()
    if schalter == "--ausfuehren":
        assert lauf(welt, klon, "--pruefen") == 0
        assert "falschen Ordner" in capsys.readouterr().out and 900 in welt.prozessliste
    assert lauf(welt, klon, schalter) == 0
    assert welt.skripte("KS_lastwaechter") == [soll]


# Audit 993c48b9c7f1, cr-3 (Befund bei Abbruch verschwiegen). Nachbar: test_schon_richtig_heisst_genau_ein_lauf.
@pytest.mark.parametrize("abbruch", ["vorher", "wechsel"])
def test_befund_trotz_abbruch(welt, klon, capsys, abbruch):
    original = welt.aufgaben["KS_kurzlebig"]
    assert lauf(welt, klon, "--ausfuehren") == 0
    welt.aufgaben["KS_kurzlebig"] = original  # nur diese ist noch zu wechseln
    ohne_lauf(welt, "KS_lastwaechter")
    if abbruch == "vorher":
        welt.gesperrt = {"KS_kurzlebig"}
    else:
        welt.create_fehler = ["KS_kurzlebig"]
    capsys.readouterr()
    assert lauf(welt, klon, "--ausfuehren") == 1
    assert "KS_lastwaechter laeuft nicht" in capsys.readouterr().out
    erwartet = [] if abbruch == "vorher" else [im_klon(klon, "lastwaechter.py")]
    assert welt.skripte("KS_lastwaechter") == erwartet


# Audit 993c48b9c7f1, cr-4 (deaktivierte Aufgabe). Nachbar: test_alter_dauerlaeufer_endet_nicht_kein_start.
def test_laufender_dauerlaeufer_einer_deaktivierten_aufgabe_bleibt(welt, klon, capsys):
    welt.aufgaben["KS_lastwaechter"] = welt.aufgaben["KS_lastwaechter"].replace(
        "<Settings><Enabled>true", "<Settings><Enabled>false")
    vorher = dict(welt.prozessliste)
    assert lauf(welt, klon, "--ausfuehren") == 1
    assert welt.aufrufe == [] and welt.prozessliste == vorher
    assert "KS_lastwaechter ist deaktiviert" in capsys.readouterr().out


# Audit 993c48b9c7f1, cr-6 (eine Momentaufnahme). Nachbar: test_beenden_scheitert_mittendrin.
def test_endender_dauerlaeufer_gilt_nicht_als_laufend(welt, klon):
    welt.haengt = {"KS_lastwaechter"}
    endet = []

    def beenden(pid, start):
        endet.append(pid)
        raise hu.UmstellFehler("Zeitueberschreitung")

    def schlaf(sekunden):
        welt.zeit += sekunden
        while endet:  # der Prozess verschwindet erst nach der ersten Sichtung
            welt.prozessliste.pop(endet.pop(), None)

    welt.beenden, welt.schlaf = beenden, schlaf
    assert lauf(welt, klon, "--ausfuehren") == 1
    assert ("/run", "KS_lastwaechter") in welt.aufrufe
    assert welt.skripte("KS_lastwaechter") == [r"C:\haupt\scripts\lastwaechter.py"]


# Audit 9cc07df19401, cr-1. Nachbar: test_nur_dauerhaft_unlesbar_ist_ein_hindernis.
@pytest.mark.parametrize("folge,erwartet,abfragen", [
    ([[999], [555], [555]], [555], 3),                 # erst beim zweiten Mal unlesbar
    ([[1], [2], [3], [4], [5], [6]], [5], 5),          # Deckel: die letzten zaehlen
])
def test_neu_unlesbare_pid_wird_nicht_verworfen(welt, klon, folge, erwartet, abfragen):
    gefragt = []

    def prozesse():
        gefragt.append(1)
        return [], folge[len(gefragt) - 1]

    welt.prozesse = prozesse
    assert au.Umstellung(welt, klon)._liste()[1] == erwartet
    assert len(gefragt) == abfragen


# Audit 9cc07df19401, cr-3 (Strg+C beim Ersetzen). Nachbar: test_lauf_aus_falschem_ordner_wird_ersetzt.
@pytest.mark.parametrize("wann", ["beenden", "starten"])
def test_strg_c_laesst_keinen_dauerlaeufer_aus(welt, klon, capsys, wann):
    assert lauf(welt, klon, "--ausfuehren") == 0
    ohne_lauf(welt, "KS_lastwaechter")
    ohne_lauf(welt, "KS_kurzlebig")
    welt.prozessliste[900] = ("KS_lastwaechter",
                              '"%s" "C:\\haupt\\scripts\\lastwaechter.py" schleife' % PYTHON)
    offen = [wann]
    beenden, schtasks = welt.beenden, welt.schtasks

    def stoerung_beenden(pid, start):
        beenden(pid, start)
        if offen == ["beenden"]:
            offen.clear()
            raise KeyboardInterrupt

    def stoerung_start(*argumente):
        if argumente[0] == "/run" and offen == ["starten"]:
            offen.clear()
            raise KeyboardInterrupt
        return schtasks(*argumente)

    def ende(*argumente):  # /end laesst den falschen Lauf stehen: beendet wird er ueber die PID
        return (0, b"", "") if argumente[0] == "/end" else stoerung_start(*argumente)

    welt.beenden, welt.schtasks = stoerung_beenden, ende
    capsys.readouterr()
    assert lauf(welt, klon, "--ausfuehren") == 1
    assert welt.skripte("KS_lastwaechter") == [im_klon(klon, "lastwaechter.py")]
    assert welt.skripte("KS_kurzlebig") == [im_klon(klon, "kurzlebig_messen.py")]
    assert "ABBRUCH: mit Strg+C" in capsys.readouterr().out


# Audit 9cc07df19401, cr-4 (Fehler zu Beginn eines Wechsels). Nachbar: test_befund_trotz_abbruch.
@pytest.mark.parametrize("fehler", [subprocess.TimeoutExpired("powershell", 60), KeyboardInterrupt()])
def test_fehler_zu_beginn_eines_wechsels(welt, klon, capsys, fehler):
    original = dict(welt.aufgaben)
    assert lauf(welt, klon, "--ausfuehren") == 0
    for name in ("KS-Modell-Hinweise", "KS_set_phase", "KS_lastwaechter"):
        welt.aufgaben[name] = original[name]
    ohne_lauf(welt, "KS_kurzlebig")
    echt, offen = welt.aufgabe_laeuft, [fehler]

    def aufgabe_laeuft(name):
        if name == "KS_lastwaechter" and offen:
            raise offen.pop()
        return echt(name)

    welt.aufgabe_laeuft = aufgabe_laeuft
    capsys.readouterr()
    assert lauf(welt, klon, "--ausfuehren") == 1
    assert "Schon gewechselt: KS-Modell-Hinweise, KS_set_phase" in capsys.readouterr().out
    assert welt.skripte("KS_kurzlebig") == [im_klon(klon, "kurzlebig_messen.py")]


# Audit 9cc07df19401, cr-5 (--zurueck und Ein/Aus). Nachbar: test_zurueck_stellt_vorzustand_her.
@pytest.mark.parametrize("jetzt", ["false", "true"])
def test_zurueck_behaelt_ein_aus_zustand(welt, klon, capsys, jetzt):
    gesichert = {"false": "true", "true": "false"}[jetzt]

    def schalten(name, von, nach):
        welt.aufgaben[name] = welt.aufgaben[name].replace(
            "<Settings><Enabled>%s" % von, "<Settings><Enabled>%s" % nach)
        assert hu._aktiv(hu._baum(welt.aufgaben[name])) is (nach == "true")

    schalten("KS_set_phase", "true", gesichert)
    assert lauf(welt, klon, "--ausfuehren") == 0
    welt.aufgaben["KS_set_phase"] = welt.aufgaben["KS_set_phase"].replace(
        ">%s</" % gesichert, ">%s</" % jetzt)
    assert hu._aktiv(hu._baum(welt.aufgaben["KS_set_phase"])) is (jetzt == "true")
    capsys.readouterr()
    assert lauf(welt, klon, "--zurueck") == 0
    assert hu._aktiv(hu._baum(welt.aufgaben["KS_set_phase"])) is (jetzt == "true")
    assert "der jetzige Zustand bleibt" in capsys.readouterr().out


# Audit 9cc07df19401, Durchsicht "Schritt scheitert nach dem Beenden". Nachbar: test_fehler_beim_anlegen_spielt_xml_zurueck.
def test_gescheiterter_rueckweg_nennt_den_startbefehl(welt, klon, capsys):
    welt.create_fehler = ["KS_lastwaechter"]
    echt, angelegt = welt.schtasks, []

    def schtasks(*a):
        if a[0] == "/create" and "KS_lastwaechter" in a:
            angelegt.append(a)
            if len(angelegt) == 2:  # der Rueckweg schreibt nicht: die Aufgabe bleibt die neue
                return 1, b"", "Zugriff verweigert"
        return echt(*a)

    welt.schtasks = schtasks
    assert lauf(welt, klon, "--ausfuehren") == 1
    assert "schtasks /run /tn KS_lastwaechter" in capsys.readouterr().out


# Audit eae72a1c8c20, cr-1 (Beenden im Rueckweg scheitert). Nachbar: test_gescheiterter_rueckweg_nennt_den_startbefehl.
def test_rueckweg_spielt_fassung_auch_ohne_belegtes_ende_ein(welt, klon, capsys):
    name = "KS_lastwaechter"
    vorher = welt.aufgaben[name]
    echt = welt.schtasks

    def schtasks(*a):
        ergebnis = echt(*a)
        if a[0] == "/create" and name in a and not welt.haengt:
            welt._starten(name)    # die neue Fassung laeuft an ...
            welt.haengt.add(name)  # ... und endet nicht mehr
            return 1, b"", "Zugriff verweigert"
        return ergebnis

    welt.schtasks = schtasks
    assert lauf(welt, klon, "--ausfuehren") == 1
    assert welt.aufgaben[name] == vorher
    assert ("/run", name) not in welt.aufrufe
    aus = capsys.readouterr().out
    assert "ACHTUNG" in aus and "schtasks /run /tn KS_lastwaechter" in aus


# Audit 47a658496fcb (Plan zaehlt mit mehreren Aufnahmen). Nachbar: test_nur_dauerhaft_unlesbar_ist_ein_hindernis.
@pytest.mark.parametrize("fall,unlesbare_abfragen", [("schon_umgestellt", (1, 2)), ("deaktiviert", (2, 3))])
def test_nur_eine_abfrage_sieht_unlesbar_kein_exit_0(welt, klon, capsys, fall, unlesbare_abfragen):
    if fall == "schon_umgestellt":
        assert lauf(welt, klon, "--ausfuehren") == 0
    else:
        welt.aufgaben["KS_lastwaechter"] = welt.aufgaben["KS_lastwaechter"].replace(
            "<Settings><Enabled>true", "<Settings><Enabled>false")
    welt.aufrufe.clear()
    capsys.readouterr()
    echt, abfragen = welt.prozesse, []

    def prozesse():  # in den genannten Abfragen ist der Waechter nur als unlesbare PID zu sehen
        abfragen.append(1)
        liste, _ = echt()
        if len(abfragen) not in unlesbare_abfragen:
            return liste, []
        return [z for z in liste if "lastwaechter" not in z[2]], [999]

    welt.prozesse = prozesse
    assert lauf(welt, klon, "--ausfuehren") == 1
    assert welt.aufrufe == []
    aus = capsys.readouterr().out
    assert ("nicht lesbar" if fall == "schon_umgestellt" else "ist deaktiviert") in aus


# Audit 601ff755551a, Durchsicht "nicht feststellbar gilt als sicher". Nachbar: test_fehler_beim_anlegen_spielt_xml_zurueck.
def test_unlesbar_vor_dem_wechsel_heisst_nicht_lief_nicht(welt, klon):
    name = "KS_lastwaechter"
    vorher = welt.aufgaben[name]
    neu = au._umgestellt(name, vorher, klon)[0]
    welt.create_fehler = [name]
    welt.aufgabe_laeuft = lambda n: False  # nur die Prozessliste koennte ihn zeigen
    echt, abfragen = welt.prozesse, []

    def prozesse():
        abfragen.append(1)
        return ([], [999]) if len(abfragen) <= 2 else echt()

    welt.prozesse = prozesse
    with pytest.raises(hu.UmstellFehler):
        au.Umstellung(welt, klon).wechseln(name, vorher, neu)
    assert welt.skripte(name) == [r"C:\haupt\scripts\lastwaechter.py"]


LAUF = r'"C:\haupt\scripts\lastwaechter.py"'


# Nachforderung 3 (Lauf nicht eindeutig lesbar). Nachbar: test_unlesbarer_python_prozess_verhindert_zweiten_lauf.
@pytest.mark.parametrize("wann", ["vorher", "waehrend"])
@pytest.mark.parametrize("argumente", [
    f"-X utf8 {LAUF} schleife", f"-Xutf8 {LAUF} schleife", f"-W ignore {LAUF} schleife",
    f"{LAUF} schleife --laut", f"-X utf8 {LAUF} status --laut"])
def test_nicht_eindeutiger_lauf_ist_wie_unlesbar(welt, klon, capsys, argumente, wann):
    fremd = ("KS_lastwaechter" if wann == "vorher" else "von Hand", f'"{PYTHON}" {argumente}')
    if wann == "vorher":
        welt.prozessliste[900] = fremd
    else:
        echt = welt.schtasks

        def schtasks(*a):
            if a[0] == "/end" and "KS_lastwaechter" in a:
                welt.prozessliste[900] = fremd
            return echt(*a)

        welt.schtasks = schtasks
    assert lauf(welt, klon, "--ausfuehren") == 1
    assert not [a for a in welt.aufrufe if a[0] in ("/create", "/run") and a[1] == "KS_lastwaechter"]
    aus = capsys.readouterr().out
    assert "nicht eindeutig" in aus and "900" in aus
    if wann == "vorher":
        assert welt.aufrufe == []


# Nachforderung 3, Gegenprobe: nur das erste Skript-Argument zaehlt, status/lauf sind kein Dauerlauf.
@pytest.mark.parametrize("argumente", [
    f"{LAUF} status", f"{LAUF} lauf", f"-X utf8 {LAUF} status",
    "-m pytest tests/lastwaechter.py", "-Bm pytest lastwaechter.py", "-X utf8 -m pytest lastwaechter.py",
    "-c pass lastwaechter.py", r"C:\t\suche.py lastwaechter.py", f"-W ignore suche.py {LAUF} schleife"])
def test_name_nur_als_argument_ist_kein_hindernis(welt, klon, argumente):
    welt.prozessliste[900] = ("von Hand", f'"{PYTHON}" {argumente}')
    assert lauf(welt, klon, "--ausfuehren") == 0
    assert 900 in welt.prozessliste


def dazwischen(welt, lage):
    """Ein Lauf, der nach der Plan-Aufnahme von selbst entsteht."""
    if lage == "unlesbar":
        welt.unlesbar = [999]
        return
    skript = ARGUMENTE["KS_lastwaechter"] if lage == "alt" else None
    for _ in range(2 if lage == "zwei" else 1):
        welt.naechste_pid += 1
        befehl = f'"{PYTHON}" {skript or welt.argumente("KS_lastwaechter")}'
        welt.prozessliste[welt.naechste_pid] = ("KS_lastwaechter", befehl)


# Audit 5543765a4d51, gc-2 (`/run` ohne frische Zaehlung). Nachbar: test_schon_richtig_heisst_genau_ein_lauf.
@pytest.mark.parametrize("lage,exit_code", [("richtig", 0), ("zwei", 1), ("unlesbar", 1), ("alt", 1)])
def test_kein_start_neben_einem_neuen_lauf(welt, klon, capsys, lage, exit_code):
    assert lauf(welt, klon, "--ausfuehren") == 0
    ohne_lauf(welt, "KS_lastwaechter")
    welt.aufgaben["KS_kurzlebig"] = aufgabe(ARGUMENTE["KS_kurzlebig"])  # es gibt noch etwas zu wechseln

    def darf_aendern(name):  # die letzte Pruefung des Plans
        if name == "KS_lastwaechter":
            dazwischen(welt, lage)
        return True

    welt.darf_aendern = darf_aendern
    welt.aufrufe.clear()
    capsys.readouterr()
    if lage == "unlesbar":  # erst nach dem Wechsel der anderen Aufgabe unlesbar
        welt.darf_aendern = lambda name: True
        echt = welt.schtasks

        def schtasks(*a):
            ergebnis = echt(*a)
            if a[0] == "/run" and "KS_kurzlebig" in a:
                welt.unlesbar = [999]
            return ergebnis

        welt.schtasks = schtasks
    assert lauf(welt, klon, "--ausfuehren") == exit_code
    assert ("/run", "KS_lastwaechter") not in welt.aufrufe
    aus = capsys.readouterr().out
    assert ("ACHTUNG" in aus) is bool(exit_code)


# Audit 5543765a4d51, gc-2 beim Wechsel. Nachbar: test_kein_start_neben_einem_neuen_lauf.
@pytest.mark.parametrize("lage", ["neu", "alt"])
def test_wechsel_startet_nicht_neben_einem_lauf(welt, klon, capsys, lage):
    echt, offen = welt.schtasks, [lage]

    def schtasks(*a):
        ergebnis = echt(*a)
        if a[0] == "/create" and "KS_lastwaechter" in a and offen:
            offen.clear()
            dazwischen(welt, "richtig" if lage == "neu" else "alt")
        return ergebnis

    welt.schtasks = schtasks
    assert lauf(welt, klon, "--ausfuehren") == (0 if lage == "neu" else 1)
    if lage == "neu":
        assert ("/run", "KS_lastwaechter") not in welt.aufrufe
        assert welt.skripte("KS_lastwaechter") == [im_klon(klon, "lastwaechter.py")]
    else:  # falsche Fassung gilt nicht als erfuellt: Rueckweg
        assert welt.skripte("KS_lastwaechter") == [r"C:\haupt\scripts\lastwaechter.py"]
        aus = capsys.readouterr().out
        assert "kein Start" in aus and "ist wieder wie vorher" in aus


# Audit 5543765a4d51, gc-2 nach gescheitertem Beenden. Nachbar: test_beenden_scheitert_mittendrin.
def test_nach_fehler_zaehlt_nur_die_gewuenschte_fassung(welt, klon):
    soll = im_klon(klon, "lastwaechter.py")
    meldung = au.Umstellung(welt, klon)._nach_beende_fehler(
        "KS_lastwaechter", {"lastwaechter.py"}, ["schleife"], soll, HAUPT, True)
    assert "ACHTUNG" in meldung and "laeuft noch" not in meldung


# Audit 5543765a4d51, cr-5 (venv und Doppel-Lauf vorab). Nachbar: test_laufender_dauerlaeufer_einer_deaktivierten_aufgabe_bleibt.
@pytest.mark.parametrize("fall", ["venv_daneben", "venv_darueber", "doppelt"])
def test_hindernis_vor_der_ersten_aenderung(welt, klon, capsys, fall):
    if fall == "doppelt":
        welt._starten("KS_lastwaechter")
    else:
        ordner = ntpath.dirname(PYTHON) if fall == "venv_daneben" else ntpath.dirname(ntpath.dirname(PYTHON))
        marke = ntpath.join(ordner, "pyvenv.cfg")
        echt = welt.datei_da
        welt.datei_da = lambda pfad: pfad == marke or echt(pfad)
    vorher = dict(welt.prozessliste)
    assert lauf(welt, klon, "--ausfuehren") == 1
    assert welt.aufrufe == [] and welt.prozessliste == vorher
    erwartet = "laeuft 2-mal" if fall == "doppelt" else "virtuelle"
    assert erwartet in capsys.readouterr().out


# Audit c59c4f04db6c (Rueckweg liest zuerst). Nachbar: test_gescheiterter_rueckweg_nennt_den_startbefehl.
@pytest.mark.parametrize("fall,anlegen", [("unveraendert", 1), ("schreiben_meldet_fehler", 2),
                                          ("nicht_lesbar", 2)])
def test_rueckweg_startet_die_nachweislich_alte_aufgabe(welt, klon, capsys, fall, anlegen):
    name = "KS_lastwaechter"
    echt, angelegt, lesen_scheitert = welt.schtasks, [], []

    def schtasks(*a):
        if a[0] == "/query" and name in a and lesen_scheitert:
            lesen_scheitert.clear()
            return 1, b"", "Zugriff verweigert"
        if a[0] != "/create" or name not in a:
            return echt(*a)
        angelegt.append(a)
        if fall == "unveraendert":  # abgelehnt, nichts geschrieben
            return 1, b"", "Zugriff verweigert"
        if len(angelegt) == 1 or fall == "schreiben_meldet_fehler":
            welt.create_fehler = [name]  # geschrieben, aber mit Fehler gemeldet
        ergebnis = echt(*a)
        if fall == "nicht_lesbar" and len(angelegt) == 1:
            lesen_scheitert.append(1)
        return ergebnis

    welt.schtasks = schtasks
    assert lauf(welt, klon, "--ausfuehren") == 1
    assert len(angelegt) == anlegen
    assert welt.skripte(name) == [r"C:\haupt\scripts\lastwaechter.py"]
    aus = capsys.readouterr().out
    assert "ist wieder wie vorher" in aus and "ACHTUNG" not in aus


# Audit 3cb2db7a7b90 (--zurueck ueberschreibt spaetere Aenderungen). Nachbar: test_zurueck_behaelt_ein_aus_zustand.
def spaeter_geaendert(welt, klon, capsys):
    """Nach der Umstellung aendert jemand Konto und Einstellungen von KS_set_phase."""
    assert lauf(welt, klon, "--ausfuehren") == 0
    welt.aufgaben["KS_set_phase"] = welt.aufgaben["KS_set_phase"].replace(">konto<", ">anderes<").replace(
        "<Settings><Enabled>", "<Settings><Priority>4</Priority><Enabled>")
    capsys.readouterr()
    return welt.aufgaben["KS_set_phase"]


def test_zurueck_sichert_spaetere_aenderungen(welt, klon, capsys):
    jetzt = spaeter_geaendert(welt, klon, capsys)
    ordner = Path(au.ablage_zustand.ordner()) / au.SICHERUNG_ORDNER
    assert lauf(welt, klon, "--pruefen") == 0
    aus = capsys.readouterr().out
    assert "KS_set_phase weicht von der Sicherung ab (Einstellungen, Konto)" in aus
    assert list(ordner.glob("*_vor_rueckweg_*")) == []  # der Trockenlauf schreibt nichts
    gesichert = []
    for _ in range(2):  # gleiche Uhrzeit: nie ueberschreiben
        welt.aufgaben["KS_set_phase"] = jetzt
        assert lauf(welt, klon, "--zurueck") == 0
        aus = capsys.readouterr().out
        gesichert = sorted(ordner.glob("KS_set_phase_vor_rueckweg_*.xml"))
        assert "weicht von der Sicherung ab (Einstellungen, Konto)" in aus and str(gesichert[-1]) in aus
        assert aus.count("weicht von der Sicherung ab") == 1  # Skript-Pfad allein zaehlt nicht
    assert [p.read_bytes().decode("utf-16") for p in gesichert] == [jetzt, jetzt]
    assert ">konto<" in welt.aufgaben["KS_set_phase"]


def test_zurueck_ohne_sicherung_der_aenderung_ueberspringt(welt, klon, capsys, monkeypatch):
    jetzt = spaeter_geaendert(welt, klon, capsys)

    def oeffnen(pfad, *a, **k):
        if "_vor_rueckweg_" in str(pfad):
            raise PermissionError(13, "belegt")
        return open(pfad, *a, **k)

    monkeypatch.setattr(au, "open", oeffnen, raising=False)
    assert lauf(welt, klon, "--zurueck") == 1
    assert welt.aufgaben["KS_set_phase"] == jetzt
    assert welt.skripte("KS_lastwaechter") == [r"C:\haupt\scripts\lastwaechter.py"]
    assert "UEBERSPRUNGEN: KS_set_phase" in capsys.readouterr().out
