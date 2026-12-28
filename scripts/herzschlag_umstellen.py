#!/usr/bin/env python3
"""SYS-WORKER-01 #5840 (E2) - den Herzschlag dieses Rechners auf diese Werkzeug-Kopie umstellen.

Ohne Schalter: umstellen (nur auf Eingabe eines Menschen). `--pruefen` aendert nichts.
`--zurueck` stellt den gesicherten Stand wieder her. Alle Zugriffe nach aussen stehen in
`Aussen` (Test-Naht). Exit 0 fertig, 1 abgebrochen, 3 noch nicht bestaetigt.
"""
import argparse
import base64
import binascii
import datetime
import json
import ntpath
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

_SKRIPTE = Path(__file__).resolve().parent
if str(_SKRIPTE) not in sys.path:
    sys.path.insert(0, str(_SKRIPTE))
import ablage_zustand  # noqa: E402
import herzschlag as hz  # noqa: E402
import herzschlag_dauer as dauer  # noqa: E402
import herzschlag_runner as runner  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402
import wurzeln  # noqa: E402

# Wert | Quelle | Folge: Aufgabenname der Vorlage #3119; unter ihm wird gesucht und geschrieben.
AUFGABE = "KS-Herzschlag-Anmeldung"
# Bauplan #5840 c, Schritt 1: Ordner in der lokalen Ablage; dort liegt der Rueckweg.
SICHERUNG_ORDNER = "herzschlag_umstellung"
SICHERUNG_NAME = "aufgabe_vorher.xml"
VERMERK_NAME = "vorher_keine_aufgabe.txt"
# 600 s | ExecutionTimeLimit PT10M der Aufgabe (Plan c, Schritt 2) | laenger laeuft kein Lauf;
# danach Abbruch, die alte Aufgabe wird wieder aktiv.
LAUF_ENDE_S = 600
# 900 s | Plan c, Wartegrenze (BAUCH: ein Aufgaben-Lauf 600 s + ein Takt 300 s) | danach
# "noch nicht bestaetigt", kein "gescheitert".
START_GRENZE_S = 900
# 30 s | eigene Wahl (BAUCH): beendete Prozesse verschwinden in Sekunden | danach Abbruch.
PROZESS_ENDE_S = 30
# 5 s | eigene Wahl fuer alle Warteschleifen | hoechstens 5 s Verzug, ohne Dauerlast.
TAKT_S = 5
# 60 s | wie runner.ORCA_SEKUNDEN | ein haengendes schtasks/git/gh endet laut.
AUFRUF_S = 60
# 267009 (0x41301, SCHED_S_TASK_RUNNING) | Windows Task Scheduler | Lauf gilt als noch aktiv.
ERGEBNIS_LAEUFT = 267009
# 5 Zeilen | eigene Wahl | --pruefen bleibt kurz.
PROTOKOLL_ZEILEN = 5

NS = "http://schemas.microsoft.com/windows/2004/02/mit/task"
ET.register_namespace("", NS)

PROZESS_FRAGE = (
    "$ErrorActionPreference='Stop'; Get-CimInstance Win32_Process | "
    "Where-Object { $_.Name -like 'python*' } | ForEach-Object { "
    "if ($null -eq $_.CommandLine -or $null -eq $_.CreationDate) { 'UNLESBAR:' + $_.ProcessId } "
    "else { 'PROZESS:' + $_.ProcessId + ':' + $_.CreationDate.ToUniversalTime().Ticks + ':' + "
    "[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($_.CommandLine)) } }; 'ENDE'")


class UmstellFehler(RuntimeError):
    """Ein Schritt ist gescheitert; der Text ist der Grund in Alltagssprache."""


# Was an Systemgrenzen scheitern kann; alles andere bleibt ein Programmfehler mit Spur.
# WurzelFehler schliesst StandortRegisterFehler ein; AufrufFehler und StartpunktFehler sind ValueError.
FEHLER = (UmstellFehler, runner.RunnerFehler, hz.HerzschlagFehler, wurzeln.WurzelFehler, OSError,
          ValueError, subprocess.SubprocessError, ET.ParseError)


class Aussen:
    """Alle Zugriffe nach aussen. Tests ersetzen die Methoden."""

    def __init__(self):
        self.env = os.environ

    def _lauf(self, befehl):
        p = subprocess.run(befehl, capture_output=True, stdin=subprocess.DEVNULL,
                           timeout=AUFRUF_S, **verborgen_kwargs())
        return p.returncode, p.stdout, p.stderr.decode("utf-8" if os.name != "nt" else "oem",
                                                      errors="replace").strip()

    def _powershell(self, text):
        rc, aus, fehl = self._lauf(["powershell.exe", "-NoProfile", "-NonInteractive",
                                    "-Command", text])
        if rc != 0:
            raise UmstellFehler("PowerShell endet mit %d: %s" % (rc, fehl[:300]))
        return aus.decode("ascii", errors="replace")

    def schtasks(self, *argumente):
        """(Exit, Ausgabe als Bytes, Fehlertext)."""
        return self._lauf(["schtasks.exe", *argumente])

    def aufgabe_laeuft(self):
        aus = self._powershell(
            "$ErrorActionPreference='Stop'; $t = Get-ScheduledTask -TaskName '%s'; "
            "$i = $t | Get-ScheduledTaskInfo; "
            "'STAND:' + [string]$t.State + ':' + $i.LastTaskResult" % AUFGABE)
        treffer = re.search(r"STAND:(\w+):(\d+)", aus)
        if not treffer:
            raise UmstellFehler("Zustand der Aufgabe nicht lesbar")
        return treffer.group(1) == "Running" or int(treffer.group(2)) == ERGEBNIS_LAEUFT

    def prozesse(self):
        """([(PID, Startzeit, Befehlszeile)], [unlesbare PIDs]) der Python-Prozesse."""
        zeilen = [z.strip() for z in self._powershell(PROZESS_FRAGE).splitlines() if z.strip()]
        if not zeilen or zeilen[-1] != "ENDE":
            raise UmstellFehler("Prozessliste unvollstaendig")
        liste, unlesbar = [], []
        for zeile in zeilen[:-1]:
            art, _, rest = zeile.partition(":")
            if art == "UNLESBAR":
                unlesbar.append(int(rest))
                continue
            try:
                pid, start, roh = rest.split(":")
                if art != "PROZESS":
                    raise ValueError(art)
                befehl = base64.b64decode(roh, validate=True).decode("utf-8", errors="replace")
            except (ValueError, binascii.Error):
                raise UmstellFehler("Prozessliste unbrauchbar") from None
            liste.append((int(pid), int(start), befehl))
        return liste, unlesbar

    def beenden(self, pid, start):
        """Beendet nur, wenn PID und Startzeit noch derselbe Prozess sind."""
        self._powershell(
            "$ErrorActionPreference='Stop'; "
            "$p = Get-CimInstance Win32_Process -Filter 'ProcessId=%d'; "
            "if ($p -and $p.CreationDate.ToUniversalTime().Ticks -eq %d) "
            "{ Stop-Process -Id %d -Force }" % (pid, start, pid))

    def orca(self, orca_bin, argumente):
        return runner._orca(orca_bin, argumente).stdout

    def git(self, klon, *argumente):
        rc, aus, fehl = self._lauf(["git", "--no-optional-locks", "-C", str(klon), *argumente])
        return rc, (aus.decode("utf-8", errors="replace").strip() if rc == 0 else fehl)

    def gh(self):
        befehl = hz._bin_naht(hz.GH_BIN_ENV, "gh")
        rc, _, fehl = self._lauf(befehl + ["api", "repos/%s" % dauer.HERZSCHLAG_REPO, "--silent"])
        return rc, fehl

    def hauptordner(self):
        return wurzeln.systemorte().hauptordner

    def datei_da(self, pfad):
        return os.path.isfile(pfad)

    def python(self):
        return sys.executable

    def jetzt(self):
        return datetime.datetime.now(datetime.timezone.utc)

    def uhr(self):
        return time.monotonic()

    def schlaf(self, sekunden):
        time.sleep(sekunden)


# --- XML der Aufgabe ---------------------------------------------------------

def _dekodieren(roh):
    """schtasks liefert je nach Umgebung UTF-16 oder die Konsolen-Zeichentabelle."""
    if roh.startswith((b"\xff\xfe", b"\xfe\xff")):
        return roh.decode("utf-16")
    if b"\x00" in roh:
        return roh.decode("utf-16-le")
    try:
        return roh.decode("utf-8-sig")
    except UnicodeDecodeError:
        if os.name != "nt":
            raise
        return roh.decode("oem")


def _baum(text):
    # Quelle ist der eigene Taskplaner bzw. die eigene Sicherungsdatei, keine fremde Eingabe.
    wurzel = ET.fromstring(re.sub(r"^\s*<\?xml[^>]*\?>", "", text))  # noqa: S314
    if wurzel.tag != "{%s}Task" % NS:
        raise UmstellFehler("Das ist keine Aufgaben-Beschreibung")
    return wurzel


def _als_text(wurzel):
    return '<?xml version="1.0" encoding="UTF-16"?>\n' + ET.tostring(wurzel, encoding="unicode")


def _feld(element, name):
    return (element.findtext("{%s}%s" % (NS, name)) or "").strip()


def _aktionen(wurzel):
    """[(Command, Arguments, WorkingDirectory)] in Reihenfolge."""
    liste = wurzel.find("{%s}Actions" % NS)
    if liste is None or any(x.tag != "{%s}Exec" % NS for x in liste):
        raise UmstellFehler("Die Aufgabe hat unbekannte Aktionen")
    return [(_feld(x, "Command"), _feld(x, "Arguments"), _feld(x, "WorkingDirectory"))
            for x in liste]


def _ist_anmelden(argumente):
    return "herzschlag_runner.py" in argumente and "anmelden" in argumente


def _ist_nachzug(argumente):
    return "herzschlag_nachzug.py" in argumente


def _anmelden_aktion(wurzel):
    aktionen = _aktionen(wurzel)
    anmelden = [a for a in aktionen if _ist_anmelden(a[1])]
    if len(anmelden) != 1 or any(not (_ist_anmelden(a[1]) or _ist_nachzug(a[1])) for a in aktionen):
        raise UmstellFehler("Die Aufgabe sieht nicht wie die Herzschlag-Anmeldung aus "
                            "(erwartet: genau eine Aktion 'anmelden', hoechstens dazu der Nachzug)")
    return anmelden[0]


def _aktiv(wurzel):
    return (wurzel.findtext("{%s}Settings/{%s}Enabled" % (NS, NS)) or "true").strip() != "false"


def _setze_aktiv(wurzel, aktiv):
    einstellungen = wurzel.find("{%s}Settings" % NS)
    if einstellungen is None:
        einstellungen = ET.SubElement(wurzel, "{%s}Settings" % NS)
    feld = einstellungen.find("{%s}Enabled" % NS)
    if feld is None:
        feld = ET.SubElement(einstellungen, "{%s}Enabled" % NS)
    feld.text = "true" if aktiv else "false"


def _gleich(a, b):
    return ntpath.normcase(ntpath.normpath(a)) == ntpath.normcase(ntpath.normpath(b))


def _zeigt_auf(wurzel, klon):
    return any(ordner and _gleich(ordner, str(klon)) for _, _, ordner in _aktionen(wurzel))


def _neue_aufgabe(quelle, klon):
    """Kopie der Quelle: Nachzug zuerst, dann anmelden, beide aus dem Klon, deaktiviert."""
    wurzel = _baum(quelle)
    befehl, argumente, _ = _anmelden_aktion(wurzel)
    # Ein fester Pfad zum alten Runner wuerde weiter die alte Kopie starten.
    argumente = re.sub(r'"[^"]*herzschlag_runner\.py"|\S*herzschlag_runner\.py',
                       lambda _: r"scripts\herzschlag_runner.py", argumente, count=1)
    liste = wurzel.find("{%s}Actions" % NS)
    for element in list(liste):
        liste.remove(element)
    for args in (r"-B scripts\herzschlag_nachzug.py", argumente):
        aktion = ET.SubElement(liste, "{%s}Exec" % NS)
        for name, wert in (("Command", befehl), ("Arguments", args),
                           ("WorkingDirectory", str(klon))):
            ET.SubElement(aktion, "{%s}%s" % (NS, name)).text = wert
    _setze_aktiv(wurzel, False)
    return _als_text(wurzel)


def _erst_aufgabe(befehl, orca_bin, konto, klon):
    """Aufgabe fuer einen Rechner ohne bisherige (Werte wie in der Vorlage #3119)."""
    konto = escape(konto)
    text = (
        '<Task version="1.4" xmlns="%s"><RegistrationInfo>'
        "<Description>KS Herzschlag: Anmeldung und alle 5 Minuten</Description>"
        "</RegistrationInfo><Triggers>"
        "<LogonTrigger><Enabled>true</Enabled><UserId>%s</UserId></LogonTrigger>"
        "<TimeTrigger><Repetition><Interval>PT5M</Interval>"
        "<StopAtDurationEnd>false</StopAtDurationEnd></Repetition>"
        "<StartBoundary>2026-01-01T00:00:00</StartBoundary><Enabled>true</Enabled></TimeTrigger>"
        '</Triggers><Principals><Principal id="Author"><UserId>%s</UserId>'
        "<LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel>"
        "</Principal></Principals><Settings>"
        "<MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>"
        "<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>"
        "<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>"
        "<StartWhenAvailable>true</StartWhenAvailable>"
        "<ExecutionTimeLimit>PT10M</ExecutionTimeLimit><Enabled>false</Enabled></Settings>"
        '<Actions Context="Author"><Exec><Command>%s</Command><Arguments>%s</Arguments>'
        "<WorkingDirectory>%s</WorkingDirectory></Exec></Actions></Task>"
    ) % (NS, konto, konto, escape(befehl),
         escape('-B scripts\\herzschlag_runner.py anmelden --orca-bin "%s"' % orca_bin),
         escape(str(klon)))
    return _neue_aufgabe(text, klon)


def _orca_aus(wurzel):
    treffer = re.search(r'--orca-bin[ =]+(?:"([^"]+)"|(\S+))', _anmelden_aktion(wurzel)[1])
    if not treffer:
        raise UmstellFehler("Die Aufgabe nennt keinen Orca-Pfad")
    return treffer.group(1) or treffer.group(2)


# --- Prozesse ----------------------------------------------------------------

def _herzschlag_art(befehl):
    """('schleife'|'lauf'|'runner', Skriptpfad) oder None; Zerlegung wie
    runner._dauer_prozess_laeuft(): nur das gestartete Skript zaehlt."""
    teile = [t.strip('"') for t in re.findall(r'"[^"\r\n]*"|\S+', befehl)]
    if not teile or not ntpath.basename(teile[0]).lower().startswith("python"):
        return None
    index = 1
    while index < len(teile) and teile[index] in ("-B", "-u", "-O", "-OO", "-I", "-E", "-s", "-S"):
        index += 1
    if index >= len(teile):
        return None
    name = ntpath.basename(teile[index]).lower()
    if name == "herzschlag_runner.py":
        return "runner", teile[index]
    if (name == "herzschlag_dauer.py" and index + 1 < len(teile)
            and teile[index + 1] in ("schleife", "lauf")):
        return teile[index + 1], teile[index]
    return None


def _stempel_zeit(stempel):
    """Zeit des Lebenszeichens mit Zeitzone oder None (fehlt oder kaputt: nicht bestaetigt)."""
    try:
        zeit = datetime.datetime.fromisoformat(stempel["zeit"])
    except (KeyError, TypeError, ValueError):
        return None
    return zeit if zeit.tzinfo else None


class Umstellung:
    def __init__(self, aussen, klon):
        self.a = aussen
        self.klon = Path(klon)
        self.ordner = Path(ablage_zustand.ordner()) / SICHERUNG_ORDNER
        self.sicherung = self.ordner / SICHERUNG_NAME
        self.vermerk = self.ordner / VERMERK_NAME
        self.schritt = "0 (Vorpruefung)"

    # --- Aufgabe ---

    def _sch(self, *argumente):
        rc, aus, fehl = self.a.schtasks(*argumente)
        if rc != 0:
            raise UmstellFehler("schtasks %s abgelehnt: %s"
                                % (argumente[0], fehl[:300] or "Exit %d" % rc))
        return aus

    def aufgabe(self):
        """XML-Text der Aufgabe oder None. Die Liste ist sprachunabhaengig; eine
        gescheiterte Abfrage heisst nie 'keine Aufgabe'."""
        liste = self._sch("/query", "/fo", "csv", "/nh").decode("latin-1")
        if '"\\%s"' % AUFGABE not in liste:
            return None
        return _dekodieren(self._sch("/query", "/tn", AUFGABE, "/xml"))

    def _schreibe_xml(self, pfad, text):
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_bytes(text.encode("utf-16"))
        _baum(pfad.read_bytes().decode("utf-16"))

    def _lies_xml(self, pfad):
        text = pfad.read_bytes().decode("utf-16")
        _baum(text)
        return text

    def _anlegen(self, text, name):
        pfad = self.ordner / name
        self._schreibe_xml(pfad, text)
        self._sch("/create", "/tn", AUFGABE, "/xml", str(pfad), "/f")

    def _anlegen_und_pruefen(self, text):
        self._anlegen(text, "aufgabe_neu.xml")
        zurueck = self.aufgabe()
        if zurueck is None:
            raise UmstellFehler("Die geschriebene Aufgabe ist nicht da")
        soll, ist = _baum(text), _baum(zurueck)

        def ausloeser(w):
            gruppe = w.find("{%s}Triggers" % NS)
            return sorted((t.tag, t.findtext("{%s}Repetition/{%s}Interval" % (NS, NS)) or "")
                          for t in (gruppe if gruppe is not None else []))

        if (_aktionen(ist) != _aktionen(soll) or _aktiv(ist) != _aktiv(soll)
                or ausloeser(ist) != ausloeser(soll)):
            raise UmstellFehler("Die zurueckgelesene Aufgabe stimmt nicht mit der geschriebenen")

    def _aufgabe_anhalten(self):
        self._sch("/change", "/tn", AUFGABE, "/disable")
        frist = self.a.uhr() + LAUF_ENDE_S
        while self.a.aufgabe_laeuft():
            if self.a.uhr() >= frist:
                raise UmstellFehler("Die Aufgabe laeuft nach %d s noch" % LAUF_ENDE_S)
            self.a.schlaf(TAKT_S)

    def _ersetzen(self, neu, vorher, aktivieren):
        """Aufgabe anhalten und `neu` (deaktiviert) schreiben. Scheitert das, wird der
        Stand `vorher` wiederhergestellt; es ist noch kein Prozess beendet."""
        try:
            if vorher is not None:
                self.schritt = "2 (alte Aufgabe anhalten)"
                self._aufgabe_anhalten()
            self.schritt = "3 (neue Aufgabe schreiben)"
            self._anlegen_und_pruefen(neu)
        except FEHLER as exc:
            rest = self._wiederherstellen(vorher, aktivieren)
            raise UmstellFehler(
                "%s\nKein Prozess wurde beendet. %s\nBitte in einer PowerShell als Administrator "
                "wiederholen." % (exc, rest)) from exc

    def _wiederherstellen(self, vorher, aktivieren):
        if vorher is None:
            # Eine halb angelegte Aufgabe bleibt aus, sonst haelt der naechste Lauf sie fuer fertig.
            rc, _, fehl = self.a.schtasks("/change", "/tn", AUFGABE, "/disable")
            return "Es gab vorher keine Aufgabe%s." % (
                "; die neue bleibt ausgeschaltet" if rc == 0 else "")
        pfad = self.ordner / "aufgabe_wiederherstellen.xml"
        alt = _baum(vorher)
        # Zeigt der Stand auf die neue Kopie (zweiter Lauf, --zurueck), ist er nicht "die alte".
        stand = "der Stand von eben" if _zeigt_auf(alt, self.klon) else "die alte Aufgabe"
        try:
            try:
                jetzt = self.aufgabe()
                unveraendert = jetzt is not None and _aktionen(_baum(jetzt)) == _aktionen(alt)
            except FEHLER:
                # Nicht lesbar heisst nicht unveraendert: neu schreiben. Der Grund steht schon
                # im Abbruch, der diese Wiederherstellung ausgeloest hat.
                unveraendert = False
            if not unveraendert:
                self._anlegen(vorher, pfad.name)
            if not aktivieren:
                return "Die Aufgabe bleibt wie vorher ausgeschaltet."
            self._sch("/change", "/tn", AUFGABE, "/enable")
        except FEHLER as exc:
            # Nach halbem Schreiben reicht /enable nicht: erst den alten Inhalt einspielen. Die
            # Sicherung, wenn sie genau dieser Stand ist, sonst die Datei des Stands von eben.
            if not (self.sicherung.exists() and self._lies_xml(self.sicherung) == vorher):
                self._schreibe_xml(pfad, vorher)
            else:
                pfad = self.sicherung
            befehle = ['schtasks /create /tn %s /xml "%s" /f' % (AUFGABE, pfad)]
            if aktivieren:
                befehle.append("schtasks /change /tn %s /enable" % AUFGABE)
            return ("ACHTUNG: %s ist nicht wiederhergestellt (%s). Von Hand in einer "
                    "PowerShell als Administrator:\n%s\n" % (stand, exc, "\n".join(befehle)))
        return "%s ist wieder aktiv." % (stand[0].upper() + stand[1:])

    # --- Prozesse und Terminals ---

    def herzschlag_prozesse(self):
        liste, unlesbar = self.a.prozesse()
        treffer = []
        for pid, start, befehl in liste:
            art = _herzschlag_art(befehl)
            if art:
                treffer.append((art[0], pid, start, art[1]))
        return treffer, unlesbar

    def prozesse_beenden(self):
        # Erst die Schleife, sonst startet sie den Lauf neu.
        for art in ("schleife", "lauf", "runner"):
            for ziel in self.herzschlag_prozesse()[0]:
                if ziel[0] != art:
                    continue
                # Unmittelbar davor erneut lesen: PID und Startzeit muessen noch passen.
                if ziel in self.herzschlag_prozesse()[0]:
                    self.a.beenden(ziel[1], ziel[2])
        frist = self.a.uhr() + PROZESS_ENDE_S
        while True:
            rest, unlesbar = self.herzschlag_prozesse()
            if not rest:
                break
            if self.a.uhr() >= frist:
                raise UmstellFehler("Noch laufend: %s"
                                    % ", ".join("%s PID %d" % (z[0], z[1]) for z in rest))
            self.a.schlaf(TAKT_S)
        if unlesbar:
            print("Hinweis: %d Python-Prozess(e) nicht lesbar (PID %s), nicht angefasst."
                  % (len(unlesbar), ", ".join(map(str, unlesbar))))

    def _terminals(self, orca_bin):
        try:
            daten = json.loads(self.a.orca(orca_bin, ["terminal", "list", "--json"]))
        except json.JSONDecodeError:
            raise UmstellFehler("Orca: Terminal-Liste unlesbar") from None
        return [t for t in runner._terminale(daten)
                if (t.get("title") or "").strip() == runner.TITEL_DAUER]

    def terminals_schliessen(self, orca_bin):
        for terminal in self._terminals(orca_bin):
            if not terminal.get("handle"):
                raise UmstellFehler("Ein altes Herzschlag-Terminal hat keine Kennung")
            self.a.orca(orca_bin, ["terminal", "close", "--terminal", terminal["handle"]])
        if self._terminals(orca_bin):
            raise UmstellFehler("Ein Terminal '%s' ist noch offen" % runner.TITEL_DAUER)

    # --- Start beobachten ---

    def protokoll(self):
        pfad = Path(ablage_zustand.pfad(runner.PROTOKOLL_NAME))
        if not pfad.exists():
            return []
        zeilen = []
        for roh in pfad.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                zeile = json.loads(roh)
                zeile["_zeit"] = datetime.datetime.fromisoformat(zeile["zeit"])
            except (ValueError, KeyError, TypeError):
                continue  # halb geschriebene Zeile; die naechste Runde liest neu
            zeilen.append(zeile)
        return zeilen

    def _bestaetigt(self, skript_ordner, seit):
        """Genau eine Schleife und ein Lauf aus `skript_ordner`, Lebenszeichen vom Lauf."""
        dauer_prozesse = [z for z in self.herzschlag_prozesse()[0] if z[0] != "runner"]
        if sorted(z[0] for z in dauer_prozesse) != ["lauf", "schleife"]:
            return False
        soll = ntpath.join(str(skript_ordner), "herzschlag_dauer.py")
        if not all(_gleich(z[3], soll) for z in dauer_prozesse):
            return False
        stempel = ablage_zustand.lies(dauer.STEMPEL_NAME)
        lauf = next(z[1] for z in dauer_prozesse if z[0] == "lauf")
        zeit = _stempel_zeit(stempel)
        return stempel.get("pid") == lauf and zeit is not None and zeit > seit

    def starten_und_pruefen(self, skript_ordner):
        """True: bestaetigt. False: Wartegrenze abgelaufen (kein Fehler)."""
        self.schritt = "6 (neue Aufgabe starten)"
        seit = self.a.jetzt()
        self._sch("/change", "/tn", AUFGABE, "/enable")
        self._sch("/run", "/tn", AUFGABE)
        frist = self.a.uhr() + START_GRENZE_S
        gemeldet = False
        annahme = ("anmelden_dauer_angelegt", "anmelden_dauer_vorhanden")
        fehler = ("anmelden_fehler", "anmelden_dauer_gesperrt")
        while True:
            # Bis zur Bestaetigung jede Runde neu lesen; das juengste Ereignis entscheidet.
            juengste = None
            for zeile in self.protokoll():
                if zeile["_zeit"] < seit:
                    continue
                ereignis = zeile.get("ereignis")
                if ereignis in annahme + fehler:
                    juengste = zeile
                if ereignis == "anmelden_zurueckgestellt" and not gemeldet:
                    gemeldet = True
                    print("Zurueckgestellt, die Aufgabe holt es im naechsten Takt nach. Ich warte.")
            if juengste is not None:
                if juengste["ereignis"] in annahme:
                    self.schritt = "7 (Herzschlag bestaetigen)"
                # Ein schon bestaetigter Herzschlag gilt auch trotz Fehlerzeile.
                if self._bestaetigt(skript_ordner, seit):
                    return True
                if juengste["ereignis"] in fehler:
                    raise UmstellFehler("Die Aufgabe meldet %s: %s"
                                        % (juengste["ereignis"],
                                           juengste.get("grund", "Herzschlag gesperrt")))
            if self.a.uhr() >= frist:
                return False
            self.a.schlaf(TAKT_S)

    # --- Befehle ---

    def lage(self):
        """(Aufgaben-XML oder None, Ersteinrichtung?)."""
        aktuell = self.aufgabe()
        if aktuell is None:
            return None, True
        erneut = (self.vermerk.exists() and not self.sicherung.exists()
                  and not _aktiv(_baum(aktuell)))
        return aktuell, erneut

    def quelle(self, aktuell):
        """XML, aus dem Programm, Argumente, Ausloeser und Konto kommen (None: selbst bauen)."""
        if self.sicherung.exists() and not self.neuer_ursprung(aktuell):
            return self._lies_xml(self.sicherung)
        return aktuell

    def neuer_ursprung(self, aktuell):
        """Muss `aktuell` als Sicherung geschrieben werden? Eine vorhandene Sicherung wird nur
        durch eine eingeschaltete Aufgabe mit anderen Aktionen abgeloest: eine ausgeschaltete oder
        von Windows umgeschriebene Fassung derselben Aufgabe ist kein neuer Ursprung."""
        if aktuell is None or _zeigt_auf(_baum(aktuell), self.klon):
            return False
        if not self.sicherung.exists():
            return True
        alt = _baum(self._lies_xml(self.sicherung))
        return _aktiv(_baum(aktuell)) and _aktionen(_baum(aktuell)) != _aktionen(alt)

    def sichern(self, aktuell):
        """Zwischendatei, Ruecklesen, os.replace; eine abgeloeste Sicherung bleibt erhalten."""
        neu = self.sicherung.with_name(self.sicherung.name + ".neu")
        self._schreibe_xml(neu, aktuell)
        if self._lies_xml(neu) != aktuell:
            raise UmstellFehler("Die Sicherung stimmt beim Ruecklesen nicht")
        if self.sicherung.exists():
            stempel = self.a.jetzt().strftime("%Y%m%dT%H%M%S_%f")
            alt = self.sicherung.with_name("%s_%s.xml" % (self.sicherung.stem, stempel))
            with alt.open("xb") as datei:
                datei.write(self.sicherung.read_bytes())
            print("Hinweis: die Aufgabe wurde geaendert; die bisherige Sicherung liegt unter %s." % alt)
        os.replace(neu, self.sicherung)

    def orca_pfad(self, quelle):
        if quelle is not None:
            return _orca_aus(_baum(quelle))
        wurzel = self.a.env.get("LOCALAPPDATA")
        if not wurzel:
            raise UmstellFehler("LOCALAPPDATA ist nicht gesetzt")
        return os.path.join(wurzel, "Programs", "orca", "resources", "bin", "orca.exe")

    def vorpruefung(self, aktuell, erst):
        """[(Name, Grund oder None)] - aendert nichts."""
        def klon_main():
            rc, aus = self.a.git(self.klon, "symbolic-ref", "--short", "HEAD")
            if rc != 0 or aus != "main":
                return "die Werkzeug-Kopie steht nicht auf main (%s)" % aus

        def klon_sauber():
            rc, aus = self.a.git(self.klon, "status", "--porcelain")
            if rc != 0 or aus:
                return "die Werkzeug-Kopie hat eigene Aenderungen: %s" % aus[:200]

        def ort():
            if not (self.a.env.get("KS_SYSTEM_ORT") or "").strip():
                return "KS_SYSTEM_ORT ist nicht gesetzt"
            self.a.hauptordner()

        def sicherung():
            if self.sicherung.exists():
                try:
                    self._lies_xml(self.sicherung)
                except FEHLER as exc:
                    return "die Sicherung %s ist unlesbar, ich ersetze sie nicht (%s)" % (self.sicherung, exc)

        def orca():
            pfad = self.orca_pfad(self.quelle(aktuell))
            if not self.a.datei_da(pfad):
                return "Orca fehlt unter %s" % pfad

        def github():
            rc, fehl = self.a.gh()
            if rc != 0:
                return "kein GitHub-Zugriff: %s" % fehl[:200]

        def sperre():
            if aktuell is not None and not erst and dauer.ist_gesperrt():
                return "der Herzschlag ist auf diesem Rechner gesperrt; ich gebe ihn nicht selbst frei"

        def ohne_aufgabe():
            if aktuell is None and self.herzschlag_prozesse()[0]:
                return "ohne Aufgabe laeuft schon ein Herzschlag-Prozess; bitte erst beenden"

        ergebnis = []
        for name, pruefung in (("Zweig main", klon_main), ("Kopie sauber", klon_sauber),
                               ("Sicherung lesbar", sicherung), ("Ort", ort), ("Orca", orca), ("GitHub", github),
                               ("Sperre frei", sperre), ("kein Herzschlag ohne Aufgabe", ohne_aufgabe)):
            try:
                grund = pruefung()
            except FEHLER as exc:
                grund = str(exc)
            ergebnis.append((name, grund))
        return ergebnis

    def umstellen(self):
        aktuell, erst = self.lage()
        fehlt = [g for _, g in self.vorpruefung(aktuell, erst) if g]
        if fehlt:
            raise UmstellFehler("; ".join(fehlt))
        quelle = self.quelle(aktuell)
        orca_bin = self.orca_pfad(quelle)

        self.schritt = "1 (alte Aufgabe sichern)"
        if self.neuer_ursprung(aktuell):
            self.sichern(aktuell)
        if quelle is None:
            python = Path(self.a.python()).with_name("pythonw.exe")
            if not self.a.datei_da(str(python)):
                raise UmstellFehler("pythonw.exe fehlt neben dem laufenden Python")
            name = self.a.env.get("USERNAME")
            if not name:
                raise UmstellFehler("USERNAME ist nicht gesetzt")
            konto = "\\".join(x for x in (self.a.env.get("USERDOMAIN"), name) if x)
            neu = _erst_aufgabe(str(python), orca_bin, konto, self.klon)
        else:
            neu = _neue_aufgabe(quelle, self.klon)

        # Der Vermerk steht VOR dem ersten /create: so bleibt nach jedem Abbruch erkennbar,
        # dass es vorher keine Aufgabe gab (Wiederholen und --zurueck).
        if erst and not self.sicherung.exists():
            self.vermerk.parent.mkdir(parents=True, exist_ok=True)
            self.vermerk.write_text("vorher keine Aufgabe\n", encoding="utf-8")
        self._ersetzen(neu, aktuell, aktivieren=not erst)
        if erst:
            self.schritt = "3 (Ersteinrichtung freigeben)"
            if not self.sicherung.exists():
                if not Path(ablage_zustand.pfad(dauer.MERKZETTEL_NAME)).exists():
                    seit = self.a.jetzt() - datetime.timedelta(seconds=dauer.UMSCHALT_PUFFER_S)
                    dauer.startpunkt_setzen(seit.isoformat())
                if not dauer.sperre_setzen(False):
                    raise UmstellFehler("Die Freigabe konnte nicht geschrieben werden")
        else:
            self.schritt = "4 (alten Herzschlag beenden)"
            self.prozesse_beenden()
            self.schritt = "5 (alte Terminals schliessen)"
            self.terminals_schliessen(orca_bin)

        if not self.starten_und_pruefen(self.klon / "scripts"):
            print("Noch nicht bestaetigt, bitte spaeter mit --pruefen nachsehen.")
            return 3
        print("Fertig: genau ein Herzschlag aus der neuen Kopie, keiner aus der alten.")
        return 0

    def zurueck(self):
        aktuell = self.aufgabe()
        if not self.sicherung.exists():
            return self._zurueck_ohne_aufgabe(aktuell)
        self.schritt = "1 (Sicherung lesen)"
        alt = _baum(self._lies_xml(self.sicherung))
        ordner = _anmelden_aktion(alt)[2]
        orca_bin = _orca_aus(alt)
        _setze_aktiv(alt, False)
        self._ersetzen(_als_text(alt), aktuell,
                       aktivieren=aktuell is not None and _aktiv(_baum(aktuell)))
        self.schritt = "4 (neuen Herzschlag beenden)"
        self.prozesse_beenden()
        self.schritt = "5 (Terminals schliessen)"
        self.terminals_schliessen(orca_bin)
        if not self.starten_und_pruefen(ntpath.join(ordner, "scripts")):
            print("Noch nicht bestaetigt, bitte spaeter mit --pruefen nachsehen.")
            return 3
        print("Zurueck: genau ein Herzschlag aus der alten Kopie.")
        return 0

    def _zurueck_ohne_aufgabe(self, aktuell):
        """Rueckweg einer Ersteinrichtung: ausschalten (nicht loeschen), beenden, sperren."""
        if not self.vermerk.exists():
            raise UmstellFehler("Es gibt keine Sicherung und keinen Vermerk; nichts zurueckzustellen")
        orca_bin = self.orca_pfad(aktuell)
        if aktuell is not None:
            self.schritt = "2 (Aufgabe ausschalten)"
            try:
                self._aufgabe_anhalten()
            except FEHLER as exc:
                rest = self._wiederherstellen(aktuell, _aktiv(_baum(aktuell)))
                raise UmstellFehler("%s\nKein Prozess wurde beendet. %s\nBitte in einer PowerShell "
                                    "als Administrator wiederholen." % (exc, rest)) from exc
        self.schritt = "4 (Herzschlag beenden)"
        self.prozesse_beenden()
        self.schritt = "5 (Terminals schliessen)"
        self.terminals_schliessen(orca_bin)
        self.schritt = "6 (sperren)"
        if not dauer.sperre_setzen(True):
            raise UmstellFehler("Die Sperre konnte nicht geschrieben werden")
        print("Zurueck: Aufgabe ausgeschaltet, Herzschlag beendet und gesperrt.")
        return 0

    def pruefen(self):
        print("Werkzeug-Kopie: %s" % self.klon)
        aktuell, erst = self.lage()
        if aktuell is None:
            print("Aufgabe %s: keine" % AUFGABE)
        else:
            baum = _baum(aktuell)
            print("Aufgabe %s: %s, %s" % (
                AUFGABE, "an" if _aktiv(baum) else "aus",
                "zeigt auf diese Kopie" if _zeigt_auf(baum, self.klon) else "zeigt woanders hin"))
            for befehl, argumente, ordner in _aktionen(baum):
                print("  Aktion: %s %s (in %s)" % (befehl, argumente, ordner))
        print("Sicherung: %s" % ("vorhanden" if self.sicherung.exists()
                                 else "Vermerk 'vorher keine Aufgabe'" if self.vermerk.exists()
                                 else "noch keine"))
        prozesse, unlesbar = self.herzschlag_prozesse()
        for art, pid, _, skript in prozesse:
            print("Prozess: %s PID %d aus %s" % (art, pid, skript))
        print("Herzschlag-Prozesse: %d, nicht lesbar: %d" % (len(prozesse), len(unlesbar)))
        stempel = ablage_zustand.lies(dauer.STEMPEL_NAME)
        zeit = _stempel_zeit(stempel)
        print("Lebenszeichen: %s PID %s" % ("keins oder unbrauchbar" if zeit is None
                                            else zeit.isoformat(), stempel.get("pid", "-")))
        print("Sperre: %s" % ("gesperrt" if dauer.ist_gesperrt() else "frei"))
        for zeile in self.protokoll()[-PROTOKOLL_ZEILEN:]:
            print("Protokoll: %s %s %s" % (zeile["zeit"], zeile.get("ereignis"),
                                           zeile.get("grund", "")))
        pruefung = self.vorpruefung(aktuell, erst)
        for name, grund in pruefung:
            print("Vorpruefung %s: %s" % (name, grund or "ok"))
        schritte = ("neue Aufgabe ausgeschaltet schreiben, freigeben, starten, pruefen" if erst else
                    "alte Aufgabe sichern und ausschalten, neue schreiben, alten Herzschlag "
                    "beenden, Terminals schliessen, starten, pruefen")
        print("Geplante Schritte: %s" % schritte)
        if any(grund for _, grund in pruefung):
            print("Ergebnis: nichts geaendert; so wuerde der Befehl abbrechen.")
            return 1
        print("Ergebnis: nichts geaendert; bereit zum Umstellen.")
        return 0

    def abbruch(self, exc, rueckweg):
        print("ABBRUCH bei Schritt %s: %s" % (self.schritt, exc))
        # Ab Schritt 1 ist etwas angefasst: Rueckweg zeigen.
        if not self.schritt.startswith("0"):
            if rueckweg:
                print('Rueckweg: python "%s" --zurueck'
                      % (self.klon / "scripts" / "herzschlag_umstellen.py"))
            if self.sicherung.exists():
                print('Notweg: schtasks /create /tn %s /xml "%s" /f' % (AUFGABE, self.sicherung))
        print("Ergebnis: abgebrochen bei Schritt %s." % self.schritt)
        return 1


def main(argv=None, *, aussen=None, klon=None):
    parser = argparse.ArgumentParser(description=__doc__)
    wahl = parser.add_mutually_exclusive_group()
    wahl.add_argument("--pruefen", action="store_true", help="nur zeigen, nichts aendern")
    wahl.add_argument("--zurueck", action="store_true", help="den gesicherten Stand wiederherstellen")
    args = parser.parse_args(argv)
    lauf = Umstellung(Aussen() if aussen is None else aussen,
                      _SKRIPTE.parent if klon is None else klon)
    try:
        if args.pruefen:
            return lauf.pruefen()
        return lauf.zurueck() if args.zurueck else lauf.umstellen()
    except FEHLER as exc:
        return lauf.abbruch(exc, rueckweg=not args.pruefen)


if __name__ == "__main__":
    raise SystemExit(main())
