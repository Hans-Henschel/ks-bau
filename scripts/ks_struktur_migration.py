"""Umschalten, wo NEUE Ticket-Ordner eines Projekts entstehen, mit Rueckweg (W-KSBAU-6, B'8.2a),
ruhende Ticket-Ordner verschieben (B'8.2b-V) und eine Grundkopie umbenennen (B'8.2b).

Laien-Ebene: Neue Ticket-Ordner sollen unter `<Ort>/<projekt>` entstehen. Dafuer muessen zwei Stellen
zusammenpassen: die Basis in Orca und der Schalter-Eintrag des Systems. `umstellen`/`zurueck` stellen
beide um und wieder zurueck. `verschieben` zieht bestehende, ruhende und saubere Ticket-Ordner (Code und
Papier) an den neuen Ort und zurueck. `umbenennen` bringt eine Grundkopie samt der Git-Verweise aller
Arbeitsbaeume nach `<Ort>/<projekt>/_haupt` und zurueck. Nichts wird geloescht.

Technik: `plan`/`pruefen`/`umstellen`/`zurueck`/`verschieben` leiten den Zustand bei jedem Aufruf nur aus
dem Befund ab (Orca-Basis und `<Ort>/_betrieb/umzug/<projekt>.json`, fuer `verschieben` die
`git worktree list` beider Repos). Nur `umbenennen` fuehrt ein Journal
(`<Ort>/_betrieb/umzug/umbenennen_<projekt>.json`); bei der Wiederaufnahme entscheidet der Befund auf der
Platte. Fuer `kalter-stern` zaehlt beim Umschalten allein der Eintrag: Papier-Ordner legt
`git worktree add` an, die Orca-Basis des Repos bleibt unberuehrt. Wirkend nur mit `--ja-echt`.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

_SKRIPTE = os.path.dirname(os.path.abspath(__file__))
if _SKRIPTE not in sys.path:
    sys.path.insert(0, _SKRIPTE)

import ks_claude_verlauf as kv  # noqa: E402
import orca_ticket as ot  # noqa: E402
import ticket_sitzung as ts  # noqa: E402
import wurzeln  # noqa: E402
from start_hilfe import verborgen_kwargs  # noqa: E402
# `ticket_sitzung` importiert `welle_merge` schon beim Laden: dieser Import hat keine eigene Nebenwirkung.
from welle_merge import MERGIFY_CHECK_RUN  # noqa: E402

PROJEKTE = (wurzeln.CODE_ORDNERNAME, wurzeln.PAPIER_ORDNERNAME)
AUFRUF = "python scripts/ks_struktur_migration.py"
# Jeder AUSGEGEBENE Orca-Befehl zielt wie der ausgefuehrte auf den eigenen Rechner.
ORCA_LOKAL = ["--json", "--environment", "local"]
ORCA_LISTE = " ".join(["orca worktree list", *ORCA_LOKAL, "--limit", str(ot.ORCA_LISTEN_GRENZE)])
ORCA_HANDGRIFF = " ".join(["Antwort pruefen: orca project setups", *ORCA_LOKAL])


class Vorbedingung(Exception):
    """Lage nicht messbar oder Schritt nicht bestaetigt; `handgriff` sagt, was zu tun ist."""

    def __init__(self, grund, handgriff):
        super().__init__("%s | Handgriff: %s" % (grund, handgriff))


# Alles, was an den Systemgrenzen (Orts-Einstellung, Orca, Dateisystem) scheitern kann.
FEHLER = (Vorbedingung, wurzeln.WurzelFehler, ot.Abbruch, OSError)


class Protokoll:
    """Ausgabezeilen eines `umbenennen --ja-echt` zusaetzlich in eine Datei. Bis zur ersten Wirkung werden sie
    nur gesammelt: ein Abbruch davor schreibt nichts."""

    def __init__(self, pfad):
        self.pfad, self.puffer, self.offen, self.gemeldet = pfad, [], False, False

    def zeile(self, text):
        self.puffer.append("%s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S%z"), text))
        if self.offen:
            self._schreibe()

    def beginne(self):
        self.offen = True
        self._schreibe()

    def _schreibe(self):
        """Wirft nie: das Protokoll darf den Umzug nicht anhalten. Ungeschriebenes bleibt im Puffer."""
        try:
            os.makedirs(os.path.dirname(self.pfad), exist_ok=True)
            with open(self.pfad, "a", encoding="utf-8", errors="backslashreplace") as fh:
                fh.write("".join(self.puffer))
            self.puffer.clear()
        except OSError as exc:
            if not self.gemeldet:
                self.gemeldet = True
                try:
                    print("Protokoll nicht schreibbar: %s" % ascii(str(exc)), file=sys.stderr)
                except (OSError, ValueError):
                    pass                # weder Datei noch Konsole: der Umzug laeuft weiter


_PROTOKOLL = None           # nur waehrend `umbenennen --ja-echt` gesetzt


def sag(text, datei=None):
    """Umlaute bleiben stehen (ausgegebene Befehle werden eingefuegt); ersetzt wird nur, was die Konsole
    nicht kennt."""
    if _PROTOKOLL is not None:
        _PROTOKOLL.zeile(text)
    datei = datei or sys.stdout
    kodierung = getattr(datei, "encoding", None) or "ascii"
    try:
        print(str(text).encode(kodierung, "backslashreplace").decode(kodierung), file=datei)
    except (OSError, ValueError):
        if _PROTOKOLL is None:
            raise                       # ohne Protokoll ginge die Zeile unbemerkt verloren


def befehl(name, projekt):
    return "%s %s --projekt %s --ja-echt" % (AUFRUF, name, projekt)


class Lokal:
    """Huelle um die Naht: jeder Orca-Aufruf (auch aus `orca_eintraege`) zielt auf den eigenen Rechner.
    Ohne das lenken ORCA_ENVIRONMENT/ORCA_PAIRING_CODE auf einen anderen, dessen Zeilen auch `local`
    heissen."""

    # Die Sitzungs-Lesungen der Naht, aber ueber `self.orca`, also ebenfalls nur am eigenen Rechner.
    sitzungen_im = ot.Naht.sitzungen_im
    sitzung_offen = ot.Naht.sitzung_offen
    repo_sichtbar = ot.Naht.repo_sichtbar

    def __init__(self, naht):
        self.naht = naht
        self.halter_prozesse = getattr(naht, "halter_prozesse", halter_prozesse)
        self.prozess_liste = getattr(naht, "prozess_liste", prozess_liste)
        self.opencode_orte = getattr(naht, "opencode_orte", opencode_orte)
        self.orca_app_laeuft = getattr(naht, "orca_app_laeuft", orca_app_laeuft)
        self.orca_schliessen_geht = getattr(naht, "orca_schliessen_geht", orca_schliessen_geht)
        self.orca_schliessen = getattr(naht, "orca_schliessen", orca_schliessen)
        self.orca_oeffnen = getattr(naht, "orca_oeffnen", orca_oeffnen)

    def orca(self, *args):
        return self.naht.orca(*args, "--environment", "local")

    def git(self, *args, **kw):
        return self.naht.git(*args, **kw)

    def gh(self, *args):
        return self.naht.gh(*args)


# --- Prozess-Messung ------------------------------------------------------------------------------
# `ot.Naht.halter_messen` fragt zusaetzlich den Restart Manager ueber jede Datei und braucht bei tausenden
# Dateien Minuten. Hier laeuft nur der Prozess-Teil; eine offene Datei ohne Freigabe laesst das Umbenennen
# in `git worktree move` scheitern, ohne etwas zu aendern.
class _Gemerkt:
    """Ein psutil-Prozess, dessen Lesungen (auch ihre Fehler) je Lauf nur einmal geschehen."""

    def __init__(self, prozess):
        self._prozess, self._merk = prozess, {}
        self.pid = prozess.pid

    def _lies(self, was, **kw):
        if was not in self._merk:
            try:
                self._merk[was] = (True, getattr(self._prozess, was)(**kw))
            except Exception as exc:  # noqa: BLE001 - derselbe Fehler geht unten wieder an den Aufrufer
                self._merk[was] = (False, exc)
        gelungen, wert = self._merk[was]
        if not gelungen:
            raise wert
        return wert

    def cwd(self):
        return self._lies("cwd")

    def exe(self):
        return self._lies("exe")

    def cmdline(self):
        return self._lies("cmdline")

    def username(self):
        return self._lies("username")

    def name(self):
        return self._lies("name")

    def open_files(self):
        return self._lies("open_files")

    def children(self, recursive=True):
        return self._lies("children", recursive=recursive)


class Prozessliste:
    """psutil-Ersatz fuer `ot.prozess_halter`: EINE Prozess-Liste fuer alle Ordner eines Laufs."""

    def __init__(self, ps):
        self.ps = ps
        self.Error, self.AccessDenied = ps.Error, ps.AccessDenied
        self.NoSuchProcess, self.ZombieProcess = ps.NoSuchProcess, ps.ZombieProcess
        self._liste, self._je_pid, self._eltern = None, {}, None

    def process_iter(self):
        if self._liste is None:
            self._liste = [self._je_pid.setdefault(p.pid, _Gemerkt(p)) for p in self.ps.process_iter()]
        return self._liste

    def Process(self, pid):
        if pid not in self._je_pid:
            self._je_pid[pid] = _Gemerkt(self.ps.Process(pid))
        return self._je_pid[pid]

    def eltern(self):
        if self._eltern is None:
            self._eltern = [_Gemerkt(p) for p in self.ps.Process().parents()]
        return self._eltern

    def anderer_benutzer(self, prozess):
        """True: fremder Benutzer oder System (dort ist schon der Name nicht lesbar)."""
        try:
            name = prozess.username()
        except self.AccessDenied:
            return True
        return os.path.normcase(name) != os.path.normcase(self.ps.Process(os.getpid()).username())


def prozess_liste():
    import psutil
    return Prozessliste(psutil)


def opencode_orte():
    """Die Antwort von `opencode api debug.location.list` (die vom laufenden Server geladenen Ordner)."""
    programm = shutil.which("opencode")
    if programm is None:
        raise Vorbedingung("opencode nicht im Suchpfad", "den laufenden OpenCode beenden")
    # Zeitgrenze 30 s: ein haengender oder toter Server liesse den Befehl sonst ohne Ende warten. Nach
    # Ablauf gilt die Messung als gescheitert (Grund), geaendert ist dann nichts. `Naht.prozess` mit `zeit`:
    # `opencode` ist unter Windows eine `.cmd`-Huelle, deren Kind sonst die Leitung offen haelt.
    try:
        lauf = ot.Naht().prozess([programm, "api", "debug.location.list"], None, zeit=30)
    except subprocess.SubprocessError as exc:
        raise Vorbedingung("opencode api: %s" % exc, "den laufenden OpenCode beenden") from exc
    return json.loads(lauf.stdout)


def halter_prozesse(pfad, liste):
    """Treffer und Messfehler des Prozess-Teils; Aufrufer samt Eltern prueft `bed_eltern`."""
    befund = ot.HalterBefund()
    eigene = {os.getpid(), *(p.pid for p in liste.eltern())}
    ot.prozess_halter(Path(pfad), liste, eigene, befund)
    return befund


# --- Orca-App (nur Windows, gemessen 2027-01-01 mit Orca 1.4.328) ----------------------------------
# Die App haelt offene Griffe auf `.git` jeder angemeldeten Grundkopie; `os.rename` endet dann mit WinError 5.
# Wert 20 s | Quelle: nach dem Fenster-Schliessen sind die App-Prozesse nach rund 1 s weg; Reserve fuer einen
# belasteten Rechner | Folge bei Ablauf: nichts wird umbenannt, Exit 1.
ORCA_SCHLIESSEN_S = 20
# Wert 60 s | Quelle: nach dem Start ist Orca in rund 10 s bereit; Reserve fuer einen Kaltstart | Folge bei
# Ablauf: Umbenennen und Verweise bleiben, der Schritt `orca` bleibt offen, Exit 1.
ORCA_OEFFNEN_S = 60
# Ein gangbarer Weg: der Befehl braucht eine antwortende Orca-Runtime, Orca zu beenden fuehrte in eine Sackgasse.
ORCA_RUECKFRAGE = "eine Rueckfrage in Orca schliessen, Orca offen lassen, dann derselbe Befehl"
_ALTE_APP = set()       # PIDs, die `orca_schliessen` nicht enden sah


def orca_schliessen_geht():
    return sys.platform == "win32"


def orca_app_prozesse():
    """PIDs der App: `orca*`-Programme unter ihrem Installationsordner (`Orca.exe` samt Kindprozessen und
    `orca-sidecar.exe`). Nicht dazu gehoeren die Kommandozeile `resources/bin/orca.exe` (jeder wartende Aufruf
    einer anderen Sitzung), der crashpad-Prozess (haelt keinen Ordner) und der Terminal-Dienst (liegt unter
    `%LOCALAPPDATA%\\Orca`; ihn zu beenden kostete die offenen Terminals)."""
    try:
        import psutil
        basis = os.path.normcase(os.path.join(os.environ["LOCALAPPDATA"], "Programs", "orca")) + os.sep
        kommandozeile = os.path.normcase(os.path.join(basis, "resources", "bin", "orca.exe"))
        erg = []
        for p in psutil.process_iter(["name"]):
            if not (p.info["name"] or "").lower().startswith("orca"):
                continue
            try:
                exe = os.path.normcase(p.exe())
                if (exe.startswith(basis) and exe != kommandozeile
                        and "--type=crashpad-handler" not in p.cmdline()):
                    erg.append(p.pid)
            except psutil.NoSuchProcess:
                continue
            except psutil.Error as exc:
                raise Vorbedingung("Orca-Prozess %s nicht lesbar: %s" % (p.pid, exc), ORCA_RUECKFRAGE) from exc
    except (ImportError, KeyError) as exc:
        raise Vorbedingung("Orca-Prozesse nicht messbar: %r" % exc, ORCA_RUECKFRAGE) from exc
    return erg


def orca_app_laeuft():
    return orca_schliessen_geht() and bool(orca_app_prozesse())


def orca_schliessen():
    """Freundlich wie ein Klick auf das Schliessen-Kreuz (`CloseMainWindow`), nie `/F`, nie `kill`.
    True, wenn die App-Prozesse weg sind; sonst merkt `_ALTE_APP` die PIDs fuer `orca_oeffnen`.
    Beim Warten wird ein Lesefehler (endender Prozess) bis zur Grenze wiederholt, davor ist er sofort einer."""
    pids = orca_app_prozesse()
    _ALTE_APP.clear()
    _ALTE_APP.update(pids)          # auch fuer Abbruch und Strg+C beim Warten
    if pids:
        befehl_ps = ("Get-Process -Id %s -ErrorAction SilentlyContinue | Where-Object MainWindowHandle -ne 0 | "
                     "ForEach-Object { [void]$_.CloseMainWindow() }" % ",".join(map(str, pids)))
        try:
            # Zeitgrenze 30 s: eine haengende PowerShell hielte den Befehl sonst ohne Ende fest.
            subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", befehl_ps], check=False,
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=30, **verborgen_kwargs())
        except subprocess.SubprocessError as exc:
            raise Vorbedingung("Fenster-Schliessen gescheitert: %s" % exc, ORCA_RUECKFRAGE) from exc
    ende = time.monotonic() + ORCA_SCHLIESSEN_S
    while True:
        fehler = None
        try:
            if not orca_app_prozesse():
                _ALTE_APP.clear()
                return True
        except Vorbedingung as exc:
            fehler = exc
        if time.monotonic() >= ende:
            if fehler:
                raise fehler
            return False
        time.sleep(0.5)


def _orca_starten(naht):
    try:
        # `--environment local`: sonst leitet `ORCA_ENVIRONMENT` den Aufruf auf einen anderen Rechner.
        naht.prozess([*ot.ORCA_BEFEHL, "open", "--environment", "local"], None, zeit=ORCA_OEFFNEN_S)
    except (ot.Abbruch, OSError, subprocess.SubprocessError) as exc:
        sag("Hinweis: orca open: %s" % exc)     # ob Orca da ist, entscheidet die Abfrage danach


def _orca_bereit(naht):
    try:
        # Zeitgrenze 10 s je Abfrage: sonst kaeme die Gesamtgrenze bei haengender CLI nie zum Zug.
        stand = naht.orca("status", "--environment", "local", zeit=10)
        return bool(stand["app"]["running"] and stand["runtime"]["reachable"]
                    and stand["runtime"]["state"] == "ready")
    except (ot.Abbruch, KeyError, TypeError):
        return False                            # noch nicht bereit; nach Ablauf meldet der Aufrufer es


def orca_oeffnen():
    """`orca open`, danach auf App und Runtime warten (Form von `orca status` wie im Herzschlag). True: bereit.

    Lief die Schliess-Grenze ab, kaeme "bereit" noch von der endenden alten App: Solange eine ihrer PIDs lebt,
    nie True; sind sie weg, wird neu geoeffnet. Leben sie bis zur Grenze, False, und `_ALTE_APP` bleibt gefuellt
    (der Aufrufer meldet diesen Zustand). Ein Lesefehler wird bis zur Grenze wiederholt."""
    naht = ot.Naht()
    ende = time.monotonic() + ORCA_OEFFNEN_S
    _orca_starten(naht)
    while True:
        fehler = None
        if _ALTE_APP:
            try:
                if not _ALTE_APP.intersection(orca_app_prozesse()):
                    _ALTE_APP.clear()
                    _orca_starten(naht)
                    ende = time.monotonic() + ORCA_OEFFNEN_S    # der neue Start bekommt die volle Grenze
                    continue
            except Vorbedingung as exc:
                fehler = exc
        elif _orca_bereit(naht):
            return True
        if time.monotonic() >= ende:
            if fehler:
                raise fehler
            return False
        time.sleep(1)


def orca_nicht_bereit():
    """(Zustand, Handgriff) fuer die Meldung, nachdem `orca_oeffnen` nicht True lieferte."""
    if _ALTE_APP:       # die alte App wurde nie als beendet gesehen
        return "Orca ist noch offen oder endet erst noch", "pruefen, ob Orca offen ist (sonst von Hand starten)"
    return "Orca kommt nicht wieder", "Orca von Hand starten"


# --- Lesen ----------------------------------------------------------------------------------------
def neuer_ort(projekt):
    ziel = wurzeln.neues_dach(projekt)
    if ziel is None:
        raise Vorbedingung("kein neuer Ort ableitbar: KS_SYSTEM_ORT ist nicht gesetzt", "KS_SYSTEM_ORT=<Ort> setzen")
    return ziel


def alter_ort(projekt):
    """Das alte Dach: Basis der Ticket-Ordner (Code) bzw. die Fremd-Ablage (Papier)."""
    if projekt == wurzeln.CODE_ORDNERNAME:
        return str(ts.basis(SimpleNamespace(worktrees_dir=None)))
    return str(ts._ablage())


def eintrag_pfad(projekt):
    return "%s/%s.json" % (neuer_ort(wurzeln.UMZUG_REL), projekt)


def lies_eintrag(projekt):
    """("fehlt"|"neu"|"alt"|"unbrauchbar", Grund)."""
    pfad = eintrag_pfad(projekt)
    try:
        if not wurzeln.pfad_steht(pfad):
            return "fehlt", ""
        return ("neu" if wurzeln.umzug_aktiv(projekt) else "alt"), ""
    except wurzeln.WurzelFehler as exc:
        return "unbrauchbar", str(exc)


def code_klon():
    return wurzeln.code_grundkopie(str(ts._ablage()))


def lokale_setups(naht):
    """Die Orca-Setup-Eintraege dieses Rechners, jeder mit Pfad und Id."""
    daten = naht.orca("project", "setups")
    setups = daten.get("setups") if isinstance(daten, dict) else None
    unlesbar = Vorbedingung("Orca-Antwort unlesbar (project setups)", ORCA_HANDGRIFF)
    if not isinstance(setups, list) or not all(isinstance(e, dict) for e in setups):
        raise unlesbar
    lokale = []
    for e in setups:
        if e.get("hostId") != "local":      # Eintraege anderer Rechner werden nicht geprueft
            continue
        if not (isinstance(e.get("path"), str) and e["path"]):
            if e.get("setupState") not in (None, "ready"):
                continue                    # noch nicht eingerichtet: hat keinen Pfad
            raise unlesbar
        if not (isinstance(e.get("id"), str) and e["id"]):
            raise unlesbar
        lokale.append(e)
    return lokale


def lies_setup(naht):
    """(Setup-Id, Basis oder None) des einen lokalen Orca-Eintrags der Code-Grundkopie."""
    lokale = lokale_setups(naht)
    klon = code_klon()
    treffer = [e for e in lokale if ot.norm(e["path"]) == ot.norm(klon)]
    if len(treffer) != 1:
        raise Vorbedingung("%d lokale Orca-Eintraege fuer %s, erwartet genau einer" % (len(treffer), klon),
                           "das Projekt in Orca genau einmal mit diesem Pfad fuehren")
    wert = treffer[0].get("worktreeBasePath")
    if wert is not None and not (isinstance(wert, str) and wert):
        raise Vorbedingung("Orca-Antwort unlesbar (worktreeBasePath=%r)" % (wert,), ORCA_HANDGRIFF)
    return treffer[0]["id"], wert


@dataclass
class Lage:
    projekt: str
    alt: str
    neu: str
    eintrag: str
    eintrag_grund: str
    setup_id: str | None = None
    basis: str | None = None
    orca_fehler: str | None = None      # nur beim Rueckweg: Basis nicht lesbar

    @property
    def mit_orca(self):
        return self.projekt == wurzeln.CODE_ORDNERNAME

    @property
    def ableitbar(self):
        """Wirkt der Schalter hier? Nur, wenn das alte Dach das aus <Ort> abgeleitete ist."""
        return wurzeln.ticket_orte(self.projekt, "0", self.alt)[1] is not None

    @property
    def nicht_ableitbar_grund(self):
        return "kein neuer Ort ableitbar: %s ist nicht das aus <Ort> abgeleitete alte Dach" % self.alt

    @property
    def basis_art(self):
        """"offen" | "ungesetzt" | "neu" | "alt" | "dritt"."""
        if self.orca_fehler:
            return "offen"
        if self.basis is None:
            return "ungesetzt"
        if os.path.isabs(self.basis):
            for art, ort in (("neu", self.neu), ("alt", self.alt)):
                if ot.norm(self.basis) == ot.norm(ort):
                    return art
        return "dritt"

    @property
    def zustand(self):
        if (not self.ableitbar or self.eintrag == "unbrauchbar"
                or (self.mit_orca and self.basis_art in ("offen", "dritt"))):
            return "nicht messbar"
        eintrag_neu = self.eintrag == "neu"
        if self.mit_orca and (self.basis_art == "neu") != eintrag_neu:
            return "halb"
        return "neu" if eintrag_neu else "alt"

    def ist(self):
        text = "%s (Eintrag: %s" % (self.zustand, self.eintrag)
        if self.mit_orca:
            text += ", Orca-Basis: %s" % ("nicht gelesen" if self.orca_fehler else self.basis or "nicht gesetzt")
        text += ")"
        if not self.ableitbar:
            text += " - " + self.nicht_ableitbar_grund
        elif self.eintrag_grund:
            text += " - " + self.eintrag_grund
        elif self.orca_fehler:
            text += " - " + self.orca_fehler
        elif self.mit_orca and self.basis_art == "dritt":
            text += " - Orca-Basis steht auf einem dritten Pfad"
        return text


def lies_lage(projekt, naht, ohne_orca=False):
    """`ohne_orca`: eine nicht lesbare Orca-Basis wird vermerkt statt zu sperren (nur `zurueck`)."""
    neu = neuer_ort(projekt)
    lage = Lage(projekt, alter_ort(projekt), neu, *lies_eintrag(projekt))
    if lage.mit_orca:
        try:
            lage.setup_id, lage.basis = lies_setup(naht)
        except FEHLER as exc:
            if not ohne_orca:
                raise
            lage.orca_fehler = str(exc)
    return lage


def pruefe_muster(naht, dach):
    """`nestWorkspaces` gibt Orca nicht aus; gemessen wird das Muster der heutigen Ordner."""
    try:
        eintraege = ot.orca_eintraege(naht, "Orca-Liste unvollstaendig; Orts-Muster nicht messbar",
                                      lokaler_pfad=code_klon(), nur_doppelte=True)
        pfade =[ot.norm(e["path"]) for e in eintraege if e["hostId"] == "local"]
    except (KeyError, TypeError) as exc:
        raise Vorbedingung("Orca-Antwort unlesbar (worktree list: %r)" % exc,
                           "Antwort pruefen: %s" % ORCA_LISTE) from exc
    nummern = [os.path.dirname(p) for p in pfade if os.path.basename(p).isdigit()]
    if any(os.path.dirname(eltern) == ot.norm(dach) for eltern in nummern):
        raise Vorbedingung("Orca legt Ordner verschachtelt an (%s/<Name>/<Nummer>)" % dach,
                           "in Orca nestWorkspaces ausschalten; verschachtelte Ordner zuvor abschliessen")
    if ot.norm(dach) not in nummern:
        raise Vorbedingung("Orts-Muster nicht messbar: kein Orca-Ordner als %s/<Nummer>" % dach,
                           "erst ein Ticket am alten Ort anlegen, dann erneut")


def pruefe_ableitbar(lage):
    """Vor jeder Wirkung, auch beim Rueckweg: sonst stellte er Orca auf einen fremden Ordner."""
    if not lage.ableitbar:
        raise Vorbedingung(lage.nicht_ableitbar_grund,
                           "KS_TICKET_WORKTREES bzw. KS_FREMD_ABLAGE leeren oder KS_SYSTEM_ORT richtigstellen")


def pruefe_vorbedingungen(lage, naht):
    """Alles Lesen vor der ersten Wirkung von `umstellen`."""
    pruefe_ableitbar(lage)
    if lage.eintrag == "unbrauchbar":
        raise Vorbedingung(lage.eintrag_grund, befehl("zurueck", lage.projekt))
    if lage.mit_orca:
        if lage.basis_art == "dritt":
            raise Vorbedingung("Orca-Basis steht auf einem dritten Pfad: %s" % lage.basis,
                               befehl("zurueck", lage.projekt))
        if lage.basis_art != "neu":     # sonst fehlt nur noch der Eintrag
            pruefe_muster(naht, lage.alt)


# --- Schreiben ------------------------------------------------------------------------------------
def schreib_json(pfad, daten, praefix):
    """Atomar: Temp-Datei im selben Ordner, dann ersetzen."""
    ordner = os.path.dirname(pfad)
    os.makedirs(ordner, exist_ok=True)
    griff, temp = tempfile.mkstemp(dir=ordner, prefix=praefix + ".", suffix=".tmp")
    try:
        with os.fdopen(griff, "w", encoding="utf-8") as fh:
            json.dump(daten, fh)
        os.replace(temp, pfad)
    finally:
        if os.path.exists(temp):        # nur nach Fehlschlag; eigene Temp-Datei
            os.remove(temp)


def schreib_eintrag(projekt, wert):
    schreib_json(eintrag_pfad(projekt),
                 {"version": wurzeln.UMZUG_VERSION, "projekt": projekt, "neue_ordner": wert}, projekt)


def setze_basis(naht, setup_id, ziel):
    naht.orca("project", "setup-update", "--setup", setup_id, "--worktree-base-path", ziel, "--host", "local")
    gelesen = lies_setup(naht)[1]
    if gelesen is None or ot.norm(gelesen) != ot.norm(ziel):
        raise Vorbedingung("Orca meldet Erfolg, gelesen wird %r statt %s" % (gelesen, ziel), ORCA_HANDGRIFF)


def schritt_basis(lage, naht, ziel):
    return ("Orca-Basis setzen: %s -> %s" % (lage.basis or "nicht gesetzt", ziel),
            lambda: setze_basis(naht, lage.setup_id, ziel))


def schritt_eintrag(lage, wert):
    return ("Schalter-Eintrag %s schreiben: neue_ordner=%s" % (eintrag_pfad(lage.projekt), wert),
            lambda: schreib_eintrag(lage.projekt, wert))


def schritte_umstellen(lage, naht):
    """Erst die Basis, dann der Eintrag: erst er laesst das System neu anlegen."""
    schritte = []
    if lage.mit_orca and lage.basis_art != "neu":
        schritte.append(schritt_basis(lage, naht, lage.neu))
    if lage.eintrag != "neu":
        schritte.append(schritt_eintrag(lage, "neu"))
    return schritte


def schritte_zurueck(lage, naht):
    """Erst der Eintrag, dann die Basis ausdruecklich auf den alten Ort (nie leeren). Die Reihenfolge
    ist noetig, weil ohne Orca nur die Eintrags-Haelfte gesetzt wird."""
    if lage.eintrag in ("fehlt", "alt") and (not lage.mit_orca or lage.basis_art in ("offen", "ungesetzt", "alt")):
        return []
    schritte = []
    if lage.eintrag != "alt":
        schritte.append(schritt_eintrag(lage, "alt"))
    if lage.mit_orca and lage.basis_art not in ("offen", "alt"):
        schritte.append(schritt_basis(lage, naht, lage.alt))
    return schritte


def am_ziel(name, lage):
    if name == "umstellen":
        return lage.zustand == "neu"
    return lage.eintrag == "alt" and (not lage.mit_orca or lage.basis_art == "alt")


# --- Befehle --------------------------------------------------------------------------------------
def zeige_alten_eintrag(projekt):
    pfad = eintrag_pfad(projekt)
    try:
        with open(pfad, "rb") as fh:
            sag("alter Inhalt von %s: %r" % (pfad, fh.read()))
    except OSError as exc:
        sag("alter Inhalt von %s nicht lesbar: %s" % (pfad, exc))


def zurueck_ohne_orca(lage, schritte, ja_echt):
    """Orca nicht lesbar: nur die Eintrags-Haelfte; die Basis bleibt offen (Exit 1)."""
    projekt = lage.projekt
    offen = "%s: Orca-Basis offen, nicht gesetzt; Soll: %s" % (projekt, lage.alt)
    for text, _ in schritte:
        sag("%s: %s" % (projekt, text))
    if not ja_echt:
        sag(offen)
        sag("VORSCHAU, nichts geschrieben. Ausfuehren: %s" % befehl("zurueck", projekt))
        return 0
    try:
        for _, tun in schritte:
            tun()
        if schritte and lies_eintrag(projekt)[0] != "alt":
            raise Vorbedingung("Eintrag weicht ab", "Zustand pruefen")
    except FEHLER as exc:
        sag("FEHLER %s beim Eintrag: %s" % (projekt, exc), sys.stderr)
    sag(offen, sys.stderr)
    sag("wiederholen, sobald Orca antwortet: %s" % befehl("zurueck", projekt), sys.stderr)
    return 1


def wirken(name, projekt, naht, ja_echt):
    """`umstellen` und `zurueck`. Exit 2: vor der ersten Wirkung abgebrochen; Exit 1: danach, oder
    Rueckweg ohne Orca mit offener Basis."""
    try:
        lage = lies_lage(projekt, naht, ohne_orca=name == "zurueck")
        sag("%s: Ist %s" % (projekt, lage.ist()))
        if name == "umstellen":
            if projekt == wurzeln.PAPIER_ORDNERNAME and lies_eintrag(wurzeln.CODE_ORDNERNAME)[0] != "neu":
                sag("Hinweis: erst %s umstellen: %s"
                    % (wurzeln.CODE_ORDNERNAME, befehl("umstellen", wurzeln.CODE_ORDNERNAME)))
            if lage.zustand == "neu":
                sag("%s: schon umgestellt, nichts zu tun" % projekt)
                return 0
            pruefe_vorbedingungen(lage, naht)
            schritte = schritte_umstellen(lage, naht)
        else:
            pruefe_ableitbar(lage)
            schritte = schritte_zurueck(lage, naht)
            if lage.eintrag == "unbrauchbar":
                zeige_alten_eintrag(projekt)
    except FEHLER as exc:
        sag("ABBRUCH %s, nichts geaendert: %s" % (projekt, exc), sys.stderr)
        return 2
    if lage.orca_fehler:
        return zurueck_ohne_orca(lage, schritte, ja_echt)
    if not schritte:
        sag("%s: nichts zu tun" % projekt)
        return 0
    for text, _ in schritte:
        sag("%s: %s" % (projekt, text))
    if not ja_echt:
        sag("VORSCHAU, nichts geschrieben. Ausfuehren: %s" % befehl(name, projekt))
        return 0
    try:
        for _, tun in schritte:
            tun()
        ende = lies_lage(projekt, naht)
        if not am_ziel(name, ende):
            raise Vorbedingung("Endzustand weicht ab: %s" % ende.ist(), "Zustand pruefen")
    except FEHLER as exc:
        sag("FEHLER %s nach Beginn der Wirkung: %s" % (projekt, exc), sys.stderr)
        try:
            gelesen = lies_lage(projekt, naht).ist()
        except FEHLER as lesefehler:
            gelesen = "nicht messbar - %s" % lesefehler
        sag("gelesener Zustand: %s" % gelesen, sys.stderr)
        sag("weiter:  %s" % befehl("umstellen", projekt), sys.stderr)
        sag("zurueck: %s" % befehl("zurueck", projekt), sys.stderr)
        return 1
    sag("%s: fertig, Ist %s" % (projekt, ende.ist()))
    return 0


def pruefen(projekte, naht):
    codes = []
    for projekt in projekte:
        try:
            lage = lies_lage(projekt, naht)
        except FEHLER as exc:
            sag("%s: nicht messbar - %s" % (projekt, exc))
            codes.append(2)
            continue
        sag("%s: %s" % (projekt, lage.ist()))
        codes.append({"alt": 0, "neu": 0, "halb": 1, "nicht messbar": 2}[lage.zustand])
    return max(codes)


def plan(projekte, naht):
    code = 0
    for projekt in projekte:
        try:
            lage = lies_lage(projekt, naht)
            sag("%s: Ist %s" % (projekt, lage.ist()))
            soll = "neu (Eintrag: neu"
            if lage.mit_orca:
                soll += ", Orca-Basis: %s" % lage.neu
            sag("%s: Soll %s)" % (projekt, soll))
            if lage.zustand == "neu":
                sag("%s: nichts zu tun" % projekt)
                continue
            pruefe_vorbedingungen(lage, naht)
            for text, _ in schritte_umstellen(lage, naht):
                sag("%s: Schritt: %s" % (projekt, text))
        except FEHLER as exc:
            sag("%s: nicht moeglich - %s" % (projekt, exc))
            code = 2
    return code


# --- verschieben ----------------------------------------------------------------------------------
# Was eine Messung oder ein Schritt an den Systemgrenzen werfen kann; "nicht messbar" ist nie Entwarnung.
MESSFEHLER = FEHLER + (ValueError, KeyError, TypeError, ImportError, SyntaxError, SystemExit, sqlite3.Error)
ANDERS = {"neu": "alt", "alt": "neu"}
# Ein gerade verschobener Ordner steht nicht sofort in Orcas Liste: hoechstens 3 Lesungen, also 4 s je Ticket.
ORCA_LESUNGEN = 3
ORCA_PAUSE_S = 2
# `umbenennen`: nach einem Neustart liest Orca alle Eintraege neu ein. Beim Nachziehen wird, was Git in einem
# angemeldeten Repo nennt, hoechstens 90 s erwartet, dann bleibt es offen.
# Gemessen: bereit nach rund 10 s bei 6 Eintraegen; hans-mini fuehrt 120.
ORCA_EINLESEN_S = 90
ORCA_NENNEN = 10        # so viele fehlende Arbeitsbaeume nennt der Grund, dazu die Gesamtzahl
# Papier zuerst: in dieser Reihenfolge wird gemessen und verschoben.
SEITEN = (("Papier", wurzeln.PAPIER_ORDNERNAME), ("Code", wurzeln.CODE_ORDNERNAME))
_PAPIER_ABSCHNITT = re.compile(r"^## Papier[ \t]*\r?$.*?(?=^## |\Z)", re.MULTILINE | re.DOTALL)
_PAPIER_PFAD = re.compile(r"^(Papier zu Ticket #\d+: `)([^`\r\n]+)(`)", re.MULTILINE)


@dataclass
class Seite:
    name: str                   # "Papier" | "Code"
    haupt: str                  # Grundkopie des Repos
    quelle: str
    ziel: str
    ist: str | None = None      # wo der Ordner steht
    kopf: str | None = None     # HEAD laut Git
    zweig: str = ""

    @property
    def am_ziel(self):
        return self.ist == self.ziel


@dataclass
class Befund:
    nr: str
    seiten: list
    gruende: list
    eintraege: list | None = None       # Orca-Liste vor jeder Wirkung; None: nicht lesbar
    orca_fehler: str = ""
    neue: dict = field(default_factory=dict)    # Seite -> zuletzt gelesener Orca-Eintrag am Ziel

    @property
    def fertig(self):
        return not self.gruende and all(s.am_ziel for s in self.seiten)


def gleicher_pfad(a, b):
    return bool(a and b) and ot.norm(a) == ot.norm(b)


def grundkopien():
    return {"Code": code_klon(), "Papier": wurzeln.hauptordner_ort()}


def baeume(naht, haupt):
    """{normierter Pfad: Felder} aus `git worktree list` des Repos."""
    roh = naht.git("worktree", "list", "--porcelain", "-z", cwd=haupt).stdout
    erg = {}
    for block in roh.split("\0\0"):
        felder = {z.partition(" ")[0]: z.partition(" ")[2] for z in block.split("\0") if z}
        if "worktree" in felder:
            erg[ot.norm(felder["worktree"])] = felder
    return erg


def orte_paar(projekt, nr):
    alt, neu = wurzeln.ticket_orte(projekt, nr, alter_ort(projekt))
    if neu is None:
        raise Vorbedingung("kein neuer Ort ableitbar fuer %s" % projekt,
                           "KS_SYSTEM_ORT setzen; KS_TICKET_WORKTREES bzw. KS_FREMD_ABLAGE leeren")
    return str(Path(alt)), str(Path(neu))


def alte_wege(listen):
    """{nr: Pfad} der Arbeitsbaeume des Papier-Repos unter dem alten Code-Dach."""
    dach = alter_ort(wurzeln.CODE_ORDNERNAME)
    erg = {}
    for felder in listen["Papier"].values():
        pfad = Path(felder["worktree"])
        if pfad.name.isdigit() and gleicher_pfad(pfad.parent, dach):
            erg[pfad.name] = str(pfad)
    return erg


def kandidaten(listen, alt_weg):
    """Nummern mit Ordner oder Git-Eintrag an einem der vier Orte; auch halbe Paare, damit sie genannt
    werden."""
    nummern = set()
    for name, projekt in SEITEN:
        for ort in orte_paar(projekt, "0"):
            dach = os.path.dirname(ort)
            nummern.update(os.path.basename(f["worktree"]) for f in listen[name].values()
                           if gleicher_pfad(os.path.dirname(f["worktree"]), dach))
            if wurzeln.ordner_steht(dach):
                nummern.update(n for n in os.listdir(dach) if os.path.isdir(os.path.join(dach, n)))
    return sorted((n for n in nummern if n.isdigit() and n not in alt_weg), key=int)


def messe(was, messung, *args):
    """Gruende einer Bedingung; scheitert die Messung, ist das selbst ein Grund."""
    try:
        return messung(*args)
    except MESSFEHLER as exc:
        return ["%s nicht messbar: %s" % (was, exc)]


def bed_ort(s):
    """Setzt `s.ist`. Steht der Ordner schon am Ziel, gilt dieser (abgebrochener Umzug)."""
    quelle, ziel = wurzeln.pfad_steht(s.quelle), wurzeln.pfad_steht(s.ziel)
    if quelle and ziel:
        return ["%s: Ziel steht schon: %s (Ordner auch an %s)" % (s.name, s.ziel, s.quelle)]
    if not quelle and not ziel:
        return ["%s-Ordner fehlt: %s" % (s.name, s.quelle)]
    s.ist = s.quelle if quelle else s.ziel
    return []


def bed_registriert(s, liste):
    if s.ist is None:
        return []
    felder = liste.get(ot.norm(s.ist))
    if felder is None:
        return ["%s-Ordner steht nicht in `git worktree list` von %s: %s" % (s.name, s.haupt, s.ist)]
    s.kopf, s.zweig = felder.get("HEAD"), felder.get("branch", "").removeprefix("refs/heads/")
    gruende = ["%s-Ordner ist %s: %s" % (s.name, art, s.ist) for art in ("locked", "prunable") if art in felder]
    if not os.path.isdir(s.ist):
        gruende.append("%s-Ordner fehlt: %s" % (s.name, s.ist))
    return gruende


def bed_schalter():
    return ["Schalter %s steht nicht auf neu" % projekt for _, projekt in SEITEN
            if not wurzeln.umzug_aktiv(projekt)]


def bed_sauber(naht, s):
    if naht.git("--no-optional-locks", "status", "--porcelain", cwd=s.ist).stdout.strip():
        return ["%s-Ordner hat ungesicherte Aenderungen: %s" % (s.name, s.ist)]
    return []


def bed_sitzungen(naht, s):
    erreichbar, _beendet = ot.sitzungen_teilen(naht, s.ist, lokaler_beleg=True)
    return ["erreichbare Sitzung %s in %s" % (e.get("orcaSessionId"), s.ist) for e in erreichbar]


def bed_halter(naht, s, liste, zusatz=lambda liste, pid: ""):
    befund = naht.halter_prozesse(s.ist, liste)
    gruende = ["Prozess haelt %s: %s (PID %s)%s" % (s.ist, name, pid, zusatz(liste, pid))
               for pid, name in befund.treffer]
    return gruende + ["Halter in %s nicht messbar: %s" % (s.ist, f) for f in befund.fehler]


def bed_eltern(s, liste):
    """Steht ein Eltern-Prozess des Aufrufs im Ordner? `prozess_halter` laesst die eigenen Eltern aus."""
    gruende = []
    for p in liste.eltern():
        try:
            if ot.im_orca_ordner(p.cwd(), s.ist):
                gruende.append("Eltern-Prozess %s steht in %s" % (p.pid, s.ist))
        except liste.NoSuchProcess:
            continue
        except liste.AccessDenied:
            if not liste.anderer_benutzer(p):
                gruende.append("Arbeitsordner des Eltern-Prozesses %s nicht lesbar" % p.pid)
        except (liste.Error, OSError) as exc:
            gruende.append("Arbeitsordner des Eltern-Prozesses %s nicht lesbar: %s" % (p.pid, exc))
    return gruende


def _laufwerk(pfad):
    return os.path.splitdrive(os.path.abspath(pfad))[0].lower()


def bed_laufwerk(s):
    if not s.am_ziel and _laufwerk(s.quelle) != _laufwerk(s.ziel):
        return ["%s: Ziel liegt auf einem anderen Laufwerk: %s" % (s.name, s.ziel)]
    return []


def bed_standort(s):
    return ["%s %s" % (wer, s.ist) for wer, wo in (("das Skript laeuft aus", _SKRIPTE),
                                                   ("der Aufrufer steht in", os.getcwd()))
            if ot.im_orca_ordner(wo, s.ist)]


def bed_graph(nr, seiten):
    """Kein laufender oder auf Antwort wartender Graph-Lauf, Quittungen in allen genannten Ordnern.
    `nr=None`: alle Quittungen zaehlen, sonst nur die des Tickets."""
    import graph_starter as gs

    praefix, gruende, vorher = "" if nr is None else "ticket-%s__" % nr, [], gs._LAUF_DIR
    try:
        for s in seiten:
            ordner = str(wurzeln.runtime_pfad(s.ist, "graph_laeufe"))
            if not wurzeln.ordner_steht(ordner):
                continue
            laeufe = set()
            for name in os.listdir(ordner):
                if (name.startswith(praefix) and "__" in name and name.endswith(".json")
                        and not name.endswith(".env.json")):
                    with open(os.path.join(ordner, name), encoding="utf-8") as fh:
                        daten = json.load(fh)
                    if not isinstance(daten, dict):
                        raise ValueError("Quittung %s ist kein Objekt" % name)
                    welle = (daten.get("welle_id") or name.split("__")[0]) if nr is None else "ticket-%s" % nr
                    laeufe.add((welle, daten.get("set_id")))
            gs._LAUF_DIR = ordner
            for welle, set_id in laeufe:
                lauf = gs._lebender_lauf(welle, set_id)
                if lauf is not None:
                    gruende.append("Bau-Graph laeuft oder ist nicht sicher beendet (PID %s, %s) in %s"
                                   % (lauf[0].get("pid"), lauf[1], ordner))
                    continue
                gruende.extend(offener_halt(gs, welle, set_id, s.ist))
    finally:
        gs._LAUF_DIR = vorher
    return gruende


def offener_halt(gs, welle, set_id, ordner):
    quittung = gs._lade_quittung(welle, set_id, None)
    ende = gs._eigene_endmarke(quittung)
    if not ende or ende.get("exit_code") != 2 or gs._eigene_stopp_marke(quittung):
        return []
    # Die Quittung nennt einen festen Pfad; nach einem Umzug liegt die Datei im Ordner selbst.
    for db in (quittung.get("checkpoint_db"), str(wurzeln.runtime_pfad(ordner, "graph_checkpoints.sqlite"))):
        if db and os.path.isfile(db):
            stand = faden_lesen(gs, db, welle)
            if stand["fehler"]:
                return ["Halt des Bau-Graphen nicht messbar: %s" % stand["fehler"]]
            wartet = stand["vorhanden"] and not stand["ende"]
            return ["Bau-Graph wartet auf Antwort in %s" % ordner] if wartet else []
    return ["Halt des Bau-Graphen nicht messbar: Checkpoint-Datei fehlt in %s" % ordner]


def faden_lesen(gs, db, welle):
    """`checkpoint_stand` fuer eine Datei in einem anderen Ticket-Ordner: das Original wird nur mit
    `mode=ro` geoeffnet und vor dem Lesen wieder geschlossen; gelesen wird eine Kopie im Temp-Ordner."""
    with tempfile.TemporaryDirectory() as temp:
        kopie = os.path.join(temp, "faden.sqlite")
        with closing(sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True)) as quelle:
            with closing(sqlite3.connect(kopie)) as ziel:
                quelle.backup(ziel)
        return gs._gp().checkpoint_stand(kopie, welle)


def lies_orca(naht, orte=None):
    """Nur die Eintraege dieses Rechners (ein anderer kann denselben Pfad fuehren). Ortsbeleg ist die
    Code-Grundkopie: einen gerade verschobenen Ordner fuehrt Orca erst mit Verzug.

    `orte` (`umbenennen`): ausgelassene Rechner sind belegt uebergangen, wenn die Liste einen dieser Pfade
    genau einmal als `local` fuehrt. Der Ordner muss dort nicht mehr stehen: nach dem Umbenennen kennt Orca
    bis zum Orca-Schritt nur den alten Pfad (dass die Grundkopie hier liegt, hat `lies_umzug` gesehen)."""
    luecke = "Orca-Liste unvollstaendig"
    if orte is None:
        eintraege = ot.orca_eintraege(naht, luecke, lokaler_pfad=code_klon(), nur_doppelte=True)
    else:
        daten = ot.orca_liste(naht, luecke, beleg=True)     # prueft hier nur `truncated`; Beleg unten
        eintraege = daten["worktrees"]
        if daten["hostScope"]["omittedHostIds"] and not any(
                sum(e.get("hostId") == "local" and gleicher_pfad(e["path"], ort) for e in eintraege) == 1
                for ort in orte):
            raise ot.Abbruch("%s: kein lokaler Eintrag fuer %s" % (luecke, " oder ".join(orte)))
    return [e for e in eintraege if e.get("hostId") == "local"]


@dataclass
class Vorrat:
    """Was fuer alle Tickets eines Durchgangs nur einmal gelesen wird."""
    haupt: dict
    listen: dict
    eintraege: list | None
    orca_fehler: str
    prozesse: object = None


def lies_vorrat(naht):
    haupt = grundkopien()
    listen = {name: baeume(naht, pfad) for name, pfad in haupt.items()}
    try:
        return Vorrat(haupt, listen, lies_orca(naht), "")
    except MESSFEHLER as exc:
        return Vorrat(haupt, listen, None, str(exc))


def messen(naht, nr, nach, vorrat=None):
    """Alle Bedingungen eines Tickets, ohne `vorrat` frisch gelesen. Steht schon beides am Ziel, zaehlen
    nur Ort und Git-Eintrag. Die teure Prozess-Messung laeuft nur, wenn sonst nichts dagegen steht."""
    vorrat = vorrat or lies_vorrat(naht)
    haupt, listen = vorrat.haupt, vorrat.listen
    alt_weg = alte_wege(listen)
    if nr in alt_weg:
        return Befund(nr, [], ["Ordner des alten Wegs: %s" % alt_weg[nr]])
    seiten, gruende = [], []
    for name, projekt in SEITEN:
        alt, neu = orte_paar(projekt, nr)
        s = Seite(name, haupt[name], *((alt, neu) if nach == "neu" else (neu, alt)))
        gruende += messe("%s-Ort" % name, bed_ort, s)
        gruende += messe("%s-Git-Eintrag" % name, bed_registriert, s, listen[name])
        seiten.append(s)
    befund = Befund(nr, seiten, gruende, vorrat.eintraege, vorrat.orca_fehler)
    if befund.fertig:
        return befund
    if befund.orca_fehler:
        gruende.append("Orca-Liste nicht messbar: %s" % befund.orca_fehler)
    if nach == "neu":
        gruende += messe("Schalter", bed_schalter)
    vorhanden = [s for s in seiten if s.ist]
    for s in vorhanden:
        if os.path.isdir(s.ist):
            gruende += messe("git status in %s" % s.ist, bed_sauber, naht, s)
            gruende += messe("Sitzungen in %s" % s.ist, bed_sitzungen, naht, s)
        gruende += messe("Laufwerk", bed_laufwerk, s)
        gruende += messe("Standort", bed_standort, s)
    gruende += messe("Bau-Graph", bed_graph, nr, vorhanden)
    if not gruende:
        try:
            vorrat.prozesse = vorrat.prozesse or prozess_liste()
        except MESSFEHLER as exc:
            gruende.append("Prozesse nicht messbar: %s" % exc)
            return befund
        for s in vorhanden:
            gruende += messe("Halter in %s" % s.ist, prozess_gruende, naht, s, vorrat.prozesse)
    return befund


def prozess_gruende(naht, s, liste, zusatz=lambda liste, pid: ""):
    try:
        return bed_halter(naht, s, liste, zusatz) + bed_eltern(s, liste)
    except (liste.Error, OSError) as exc:
        return ["Prozesse in %s nicht messbar: %s" % (s.ist, exc)]


def verschiebe(naht, befund):
    """Je Seite `git worktree move`, danach der Git-Verweis am neuen Ort."""
    for s in befund.seiten:
        if s.am_ziel:
            continue
        os.makedirs(os.path.dirname(s.ziel), exist_ok=True)
        naht.git("worktree", "move", s.quelle, s.ziel, cwd=s.haupt)
        oben = naht.git("rev-parse", "--show-toplevel", cwd=s.ziel).stdout.strip()
        kopf = naht.git("rev-parse", "HEAD", cwd=s.ziel).stdout.strip()
        schmutz = naht.git("--no-optional-locks", "status", "--porcelain", cwd=s.ziel).stdout.strip()
        if not gleicher_pfad(oben, s.ziel) or kopf != s.kopf or schmutz:
            raise Vorbedingung("%s: Git-Verweis am neuen Ort weicht ab (Kopf %s, HEAD %s, status %r)"
                               % (s.name, oben, kopf, schmutz), "git -C \"%s\" status" % s.ziel)


# --- Nachzug --------------------------------------------------------------------------------------
def orca_schalter(befund, s, alt, neu, neue, frisch):
    """Schalter fuer `orca worktree set` am neuen Eintrag. Ohne `frisch` (frueher verschoben) werden nur
    Luecken gefuellt, damit spaetere Aenderungen von Hand stehen bleiben."""
    erg = []
    nummer = (alt or {}).get("linkedIssue") or (befund.nr if s.name == "Code" else None)
    ist = neu.get("linkedIssue")
    if nummer is not None and str(ist) != str(nummer) and (frisch or ist is None):
        erg += ["--issue", str(nummer)]
    if alt is None:
        return erg
    name, ist = alt.get("displayName"), neu.get("displayName")
    if name and name != ist and (frisch or ist in (None, "", os.path.basename(s.ziel), s.zweig)):
        erg += ["--display-name", name]
    eltern, ist = alt.get("parentWorktreeId"), neu.get("parentWorktreeId")
    for andere in befund.seiten:        # Eltern ist der andere Ordner desselben Tickets: dessen neue Id
        if eltern and gleicher_pfad(ot.worktree_pfad_teil(eltern), andere.quelle) and andere.name in neue:
            eltern = neue[andere.name]["id"]
    if eltern and eltern != ist and (frisch or not ist):
        erg += ["--parent-worktree", "id:" + eltern]
    elif not eltern and ist and frisch:
        erg += ["--no-parent"]
    return erg


def set_aufruf(pfad, schalter, art="path"):
    """`art="id"`: wo zwei Repos denselben Pfad fuehren, trifft nur die Eintrags-Id den richtigen."""
    return ["worktree", "set", "--worktree", "%s:%s" % (art, pfad), *schalter]


def ps_wort(text):
    """Ein Argument eines Handbefehls, woertlich fuer die Einfuege-Shell PowerShell. Sie behandelt auch die
    typografischen einfachen Anfuehrungszeichen wie `'`, darum werden alle verdoppelt."""
    if re.fullmatch(r"[A-Za-z0-9_./:\\-]+", text):
        return text
    return "'%s'" % re.sub("(['\u2018\u2019\u201a\u201b])", r"\1\1", text)


def orca_zeile(aufruf):
    """Einfuegbarer Handbefehl; ausgefuehrt wird er hier nie (ausgefuehrte Aufrufe sind Listen ohne Shell)."""
    woerter, hinweis = ["orca", *aufruf, *ORCA_LOKAL], ""
    if "--display-name" in woerter:
        stelle = woerter.index("--display-name")
        if any(zeichen in woerter[stelle + 1] for zeichen in '"\r\n'):
            del woerter[stelle:stelle + 2]
            hinweis = ("  # Anzeigename fehlt (Zeilenumbruch oder doppeltes Anfuehrungszeichen): "
                       "bitte in Orca von Hand setzen.")
    return " ".join(map(ps_wort, woerter)) + hinweis


def orca_befehle(aufrufe):
    return ["Handgriff: %s" % orca_zeile(a) for a in aufrufe]


def orca_lesen_bis_da(naht, befund, seiten, lesungen):
    """Liest die Liste, bis jeder verlangte neue Eintrag da ist, hoechstens `lesungen`-mal. Verlangt ist
    er nur, wo es am alten Ort einen gab."""
    for lesung in range(1, lesungen + 1):
        jetzt = lies_orca(naht)
        if lesung == lesungen or all(ot.eintrag_finden(jetzt, s.ziel) is not None
                                     or ot.eintrag_finden(befund.eintraege, s.quelle) is None for s in seiten):
            return jetzt
        time.sleep(ORCA_PAUSE_S)


def orca_offen(naht, befund, frisch, seiten=None, jetzt=None, lesungen=1):
    """(offene `worktree set`-Aufrufe, fehlende neue Eintraege) der `seiten` (Vorgabe: beide)."""
    if befund.eintraege is None:
        raise Vorbedingung("Orca-Liste nicht lesbar: %s" % befund.orca_fehler, ORCA_HANDGRIFF)
    seiten = befund.seiten if seiten is None else seiten
    if jetzt is None:
        jetzt = orca_lesen_bis_da(naht, befund, seiten, lesungen)
    neue, fehlt, aufrufe = {}, [], []
    for s in befund.seiten:
        eintrag = ot.eintrag_finden(jetzt, s.ziel)
        if eintrag is not None:
            neue[s.name] = eintrag
    befund.neue.update(neue)
    for s in seiten:
        alt, neu = ot.eintrag_finden(befund.eintraege, s.quelle), neue.get(s.name)
        if neu is None:
            if alt is not None:
                fehlt.append(s.ziel)
            continue
        schalter = orca_schalter(befund, s, alt, neu, neue, s.name in frisch)
        if schalter:
            aufrufe.append(set_aufruf(s.ziel, schalter))
        # Kinder: wer heute oder vor dem Verschieben auf den alten Ordner zeigte.
        frueher = {ot.norm(e["path"]) for e in befund.eintraege
                   if gleicher_pfad(ot.worktree_pfad_teil(e.get("parentWorktreeId")), s.quelle)}
        for kind in jetzt:
            # Die eigenen, jetzt verschobenen Ordner regelt `orca_schalter`; ein frueher verschobener
            # Geschwister-Ordner zeigt noch auf den alten Eintrag und wird wie ein Kind umgehaengt.
            if (kind.get("hostId") != "local" or not os.path.isdir(kind["path"])
                    or kind.get("parentWorktreeId") == neu["id"]
                    or any(gleicher_pfad(kind["path"], x.ziel) for x in befund.seiten
                           if x is s or x.name in frisch)):
                continue
            if (ot.norm(kind["path"]) in frueher
                    or gleicher_pfad(ot.worktree_pfad_teil(kind.get("parentWorktreeId")), s.quelle)):
                aufrufe.append(set_aufruf(kind["path"], ["--parent-worktree", "id:" + neu["id"]]))
    return aufrufe, fehlt


def aufrufe_aus_alt(befund, seiten):
    """(`worktree set`-Aufrufe, Hinweise) aus den vorher gelesenen alten Eintraegen: gilt auch, wenn Orca
    jetzt nicht antwortet oder den neuen Ordner noch nicht fuehrt. Ist der Eltern-Eintrag der andere,
    verschobene Ordner desselben Tickets, zaehlt nur dessen neue Id; ist sie unbekannt, fehlen die Eltern."""
    neue = dict(befund.neue)
    for s in befund.seiten:
        eintrag = ot.eintrag_finden(befund.eintraege or [], s.ziel)
        if eintrag is not None:
            neue.setdefault(s.name, eintrag)
    erg, hinweise = [], []
    for s in seiten:
        alt = ot.eintrag_finden(befund.eintraege or [], s.quelle)
        if alt is None:
            continue
        eltern = ot.worktree_pfad_teil(alt.get("parentWorktreeId"))
        if any(gleicher_pfad(eltern, x.quelle) and x.ist != x.quelle and x.name not in neue for x in befund.seiten):
            alt = {**alt, "parentWorktreeId": None}
            hinweise.append("ohne Eltern: %s (neue Orca-Id des anderen Ticket-Ordners unbekannt)" % s.ziel)
        schalter = orca_schalter(befund, s, alt, {}, neue, True)
        if schalter:
            erg.append(set_aufruf(s.ziel, schalter))
    return erg, hinweise


def orca_sofort(naht, befund, gezogen):
    """Nach einem Abbruch: Orca-Angaben der schon verschobenen Ordner nachziehen. Zeilen fuer die Ausgabe;
    wirft nie, damit der erste Fehler sichtbar bleibt."""
    namen = frozenset(s.name for s in gezogen)
    aufrufe, ersatz, hinweise = [], [], []
    try:
        for s in gezogen:
            s.ist = s.ziel
        ersatz, hinweise = aufrufe_aus_alt(befund, gezogen)
        aufrufe, _ = orca_offen(naht, befund, namen, gezogen, lesungen=ORCA_LESUNGEN)
        for aufruf in aufrufe:
            naht.orca(*aufruf)
        aufrufe, fehlt = orca_offen(naht, befund, namen, gezogen)
        ersatz, hinweise = aufrufe_aus_alt(befund, [s for s in gezogen if s.ziel in fehlt])
        return (["kein Orca-Eintrag fuer %s | Handgriff: %s" % (p, ORCA_LISTE) for p in fehlt]
                + hinweise + orca_befehle(aufrufe + ersatz))
    except Exception as exc:  # noqa: BLE001 - darf den ersten Fehler nicht verdecken
        return ["Orca-Nachzug: %s" % exc] + hinweise + orca_befehle(aufrufe or ersatz)


def auftrag_offen(befund):
    """(Datei, neuer Inhalt), wenn `## Papier` in Auftrag.md noch den alten Papier-Pfad nennt, sonst None."""
    seiten = {s.name: s for s in befund.seiten}
    datei = Path(seiten["Code"].ziel) / ts.AUFTRAG
    if not datei.is_file():
        return None
    papier = seiten["Papier"]
    alt = datei.read_bytes().decode("utf-8")

    def pfad(m):
        return m[1] + papier.ziel + m[3] if gleicher_pfad(m[2], papier.quelle) else m[0]

    neu = _PAPIER_ABSCHNITT.sub(lambda a: _PAPIER_PFAD.sub(pfad, a[0]), alt)
    return None if neu == alt else (datei, neu.encode("utf-8"))


def verlauf_offen(befund):
    """[(Projekte-Ordner, Eintrag, Seite)]: alter Claude-Verlauf vorhanden, am neuen Pfad noch keiner."""
    projekte = kv.projekte_vorgabe()
    if not os.path.isdir(projekte):
        return []
    return [(projekte, e, s) for s in befund.seiten
            for e in kv.plan(projekte, s.quelle, s.ziel, genau=True) if not e["ziel_vorhanden"]]


def nachzug_offen(naht, befund, frisch):
    """Beschreibung dessen, was noch fehlt (nur lesend)."""
    offen = []
    try:
        if auftrag_offen(befund):
            offen.append("Papier-Pfad in Auftrag.md")
        offen += ["Claude-Verlauf %s" % s.ist for _, _, s in verlauf_offen(befund)]
        aufrufe, fehlt = orca_offen(naht, befund, frisch, jetzt=befund.eintraege)
        offen += [orca_zeile(a) for a in aufrufe]
        offen += ["kein Orca-Eintrag fuer %s" % p for p in fehlt]
    except MESSFEHLER + (kv.VerlaufFehler,) as exc:
        offen.append("nicht messbar: %s" % exc)
    return offen


def nachziehen(naht, befund, frisch):
    """(erledigt-Zahl, Fehler mit Handgriff, Pfade ohne neuen Orca-Eintrag). Jeder Teil laeuft auch, wenn
    ein anderer scheitert."""
    zahl, fehler, fehlt = 0, [], []
    try:
        auftrag = auftrag_offen(befund)
        if auftrag:
            auftrag[0].write_bytes(auftrag[1])
            zahl += 1
    except MESSFEHLER as exc:
        fehler.append("Auftrag.md: %s | Handgriff: den Pfad unter `## Papier` von Hand setzen" % exc)
    try:
        for projekte, eintrag, s in verlauf_offen(befund):
            (ergebnis,) = kv.kopiere(projekte, [eintrag])
            if ergebnis["status"] == "kopiert":
                zahl += 1
            else:
                fehler.append("Claude-Verlauf: %s | Handgriff: python scripts/ks_claude_verlauf.py kopieren "
                              "--alt-ort \"%s\" --neu-ort \"%s\" --genau --ja-echt"
                              % (ergebnis["status"], s.quelle, s.ziel))
    except MESSFEHLER + (kv.VerlaufFehler,) as exc:
        fehler.append("Claude-Verlauf: %s | Handgriff: python scripts/ks_claude_verlauf.py pruefen" % exc)
    aufrufe = []
    try:
        aufrufe, fehlt = orca_offen(naht, befund, frisch, lesungen=ORCA_LESUNGEN)
        for aufruf in aufrufe:
            naht.orca(*aufruf)
        if aufrufe:
            rest, fehlt = orca_offen(naht, befund, frisch)
            fehler += ["Orca nicht uebernommen | %s" % zeile for zeile in orca_befehle(rest)]
            zahl += len(aufrufe) - len(rest)
    except MESSFEHLER as exc:
        fehler.append("Orca: %s" % exc)
        if not aufrufe:
            aufrufe, hinweise = aufrufe_aus_alt(befund, [s for s in befund.seiten if s.name in frisch])
            fehler += hinweise
        fehler += orca_befehle(aufrufe)
    return zahl, fehler, fehlt


# --- Ablauf ---------------------------------------------------------------------------------------
def befehl_verschieben(nr, nach):
    return "%s verschieben %s--nach %s --ja-echt" % (AUFRUF, "--ticket %s " % nr if nr else "", nach)


def zeige_befund(naht, befund):
    """Eine Vorschau-Zeile; Rueckgabe: "zieht um" | "bleibt" | "am Ziel"."""
    if befund.gruende:
        sag("#%s: bleibt: %s" % (befund.nr, " | ".join(befund.gruende)))
        return "bleibt"
    if befund.fertig:
        offen = nachzug_offen(naht, befund, frozenset())
        sag("#%s: schon am Ziel%s" % (befund.nr, ", Nachzug offen: " + " | ".join(offen) if offen else ""))
        return "am Ziel"
    sag("#%s: zieht um: %s" % (befund.nr, "; ".join(
        "%s %s %s %s" % (s.name, s.quelle, "steht schon unter" if s.am_ziel else "->", s.ziel)
        for s in befund.seiten)))
    return "zieht um"


def zieh_um(naht, befund, nach):
    """Ein Ticket: verschieben und nachziehen. (Ergebnis, gewirkt); Ergebnis "erledigt" | "ohne eintrag"
    (verschoben, Orca fuehrt den neuen Ordner nicht; der Sammel-Lauf geht weiter) | "fehler". `gewirkt`: es
    wurde verschoben oder nachgezogen."""
    nr = befund.nr
    frisch = frozenset(s.name for s in befund.seiten if not s.am_ziel)
    if frisch:
        try:
            verschiebe(naht, befund)
        except MESSFEHLER as exc:
            gezogen = [s for s in befund.seiten if s.name in frisch
                       and os.path.lexists(s.ziel) and not os.path.lexists(s.quelle)]
            nachtrag = orca_sofort(naht, befund, gezogen) if gezogen else []
            sag("FEHLER #%s beim Verschieben: %s" % (nr, exc), sys.stderr)
            for zeile in nachtrag:
                sag("#%s: %s" % (nr, zeile), sys.stderr)
            for s in befund.seiten:
                steht = [p for p in (s.quelle, s.ziel) if os.path.lexists(p)]
                sag("#%s: %s steht an: %s" % (nr, s.name, " und ".join(steht) or "keinem der beiden Orte"),
                    sys.stderr)
            sag("weiter:  %s" % befehl_verschieben(nr, nach), sys.stderr)
            sag("zurueck: %s" % befehl_verschieben(nr, ANDERS[nach]), sys.stderr)
            return "fehler", True
        for s in befund.seiten:
            s.ist = s.ziel
    zahl, fehler, fehlt = nachziehen(naht, befund, frisch)
    gewirkt = bool(frisch or zahl)
    ohne = ["kein Orca-Eintrag fuer %s | Handgriff: %s" % (p, ORCA_LISTE) for p in fehlt]
    ersatz, hinweise = aufrufe_aus_alt(befund, [s for s in befund.seiten if s.ziel in fehlt])
    ohne += hinweise + orca_befehle(ersatz)
    if fehler or ohne:
        sag("#%s: am Ziel, aber Nachzug unvollstaendig" % nr, sys.stderr)
        for zeile in fehler + ohne:
            sag("#%s: %s" % (nr, zeile), sys.stderr)
        sag("nachholen: %s" % befehl_verschieben(nr, nach), sys.stderr)
        return "fehler" if fehler else "ohne eintrag", gewirkt
    if frisch:
        sag("#%s: verschoben" % nr)
    elif zahl:
        sag("#%s: Nachzug nachgeholt" % nr)
    return "erledigt", gewirkt


def verschieben(naht, tickets, nach, ja_echt):
    """Exit 0: Vorschau oder alles Gewuenschte erledigt. 2: ein genanntes Ticket erfuellt eine Bedingung
    nicht (oder nichts messbar), nichts veraendert. 1: Fehler nach Beginn."""
    try:
        vorrat = lies_vorrat(naht)
        alt_weg = alte_wege(vorrat.listen)
        nummern = list(dict.fromkeys(tickets)) if tickets else kandidaten(vorrat.listen, alt_weg)
        befunde = [messen(naht, nr, nach, vorrat) for nr in nummern]
    except MESSFEHLER as exc:
        sag("ABBRUCH, nichts geaendert: %s" % exc, sys.stderr)
        return 2
    arten = [zeige_befund(naht, b) for b in befunde]
    if alt_weg:
        sag("Ordner des alten Wegs (werden nicht verschoben):")
        for nr in sorted(alt_weg, key=int):
            sag("#%s: %s | Handgriff: python scripts/orca_ticket.py ruhen --ticket %s --hans-wort "
                "\"<Wortlaut>\", dann python scripts/orca_ticket.py auf %s --weg ks-bau; oder "
                "python scripts/orca_ticket.py ende --ticket %s" % (nr, alt_weg[nr], nr, nr, nr))
    sag("Zahlen: %d ziehen um, %d bleiben, %d am Ziel, %d alter Weg"
        % (arten.count("zieht um"), arten.count("bleibt"), arten.count("am Ziel"), len(alt_weg)))
    if tickets and "bleibt" in arten:
        sag("ABBRUCH, nichts geaendert: ein genanntes Ticket erfuellt eine Bedingung nicht", sys.stderr)
        return 2
    if not ja_echt:
        sag("VORSCHAU, nichts veraendert. Ausfuehren: %s%s"
            % (befehl_verschieben(None, nach), "".join(" --ticket %s" % n for n in dict.fromkeys(tickets or ()))))
        return 0
    gewirkt, ohne_eintrag = False, []
    for erster, art in zip(befunde, arten):
        if art == "bleibt":
            continue
        try:
            befund = messen(naht, erster.nr, nach)     # unmittelbar vor der Wirkung neu
        except MESSFEHLER as exc:
            sag("ABBRUCH #%s: %s" % (erster.nr, exc), sys.stderr)
            return 1 if gewirkt else 2
        if befund.gruende:
            sag("#%s: bleibt: %s" % (befund.nr, " | ".join(befund.gruende)), sys.stderr)
            if tickets:
                return 1 if gewirkt else 2
            continue
        ergebnis, wirkung = zieh_um(naht, befund, nach)
        gewirkt = gewirkt or wirkung
        if ergebnis == "fehler":
            return 1
        if ergebnis == "ohne eintrag":
            ohne_eintrag.append("#%s" % befund.nr)
    if ohne_eintrag:
        sag("Verschoben, aber ohne neuen Orca-Eintrag: %s" % ", ".join(ohne_eintrag), sys.stderr)
        return 1
    return 0


# --- umbenennen -----------------------------------------------------------------------------------
UMZUG_SCHRITTE = ("ordner", "verweise", "verlauf", "orca")
FERTIG = {"neu": "geprueft", "alt": "zurueck"}
SCHRITT_ZUSTAENDE = ("geplant", "begonnen", "erledigt", "geprueft", "zurueck-begonnen", "zurueck")
GITHUB_REPO = {wurzeln.CODE_ORDNERNAME: ot.KS_BAU_KENNUNG.removeprefix("github.com/"),
               wurzeln.PAPIER_ORDNERNAME: ot.KS_KENNUNG.removeprefix("github.com/")}
# Wert 1000 | Quelle: `gh pr list` liefert ohne Angabe nur 30 | Folge: ist die Liste voll, gilt sie als
# nicht messbar (Abbruch) statt still gekuerzt.
PR_GRENZE = 1000
_LANDUNG = re.compile(r"ticket_sitzung\.py\b.*?(?<![\w-])(?:pr-)?landen(?![\w-])")


@dataclass
class Umzug:
    projekt: str
    nach: str               # "neu" | "alt"
    alt: str
    neu: str
    steht: str              # wo die Grundkopie jetzt ist
    journal: dict | None

    @property
    def quelle(self):
        return self.alt if self.nach == "neu" else self.neu

    @property
    def ziel(self):
        return self.neu if self.nach == "neu" else self.alt

    @property
    def baeume_offen(self):
        """True: ein frueherer Lauf hat umbenannt, die Verweise aber nicht belegt (`messe_umzug` nimmt das
        zurueck, wenn die Platte zeigt, dass am Ausgangsort alles heil ist)."""
        return bool(self.journal and self.journal["baeume_offen"])

    @property
    def fertig(self):
        if self.steht != self.ziel:
            return False
        if self.journal is None:
            return self.nach == "alt"       # nie umgezogen
        return (self.journal["nach"] == self.nach
                and all(z == FERTIG[self.nach] for z in self.journal["schritte"].values()))


def grundkopie_paar(projekt):
    """(alter Ort, neuer Ort) der Grundkopie."""
    neu = str(Path(neuer_ort(projekt)) / wurzeln.KLON_PAAR[1])
    if projekt == wurzeln.CODE_ORDNERNAME:
        return str(ts._ablage() / projekt / wurzeln.KLON_PAAR[1]), neu
    return str(Path(neuer_ort(wurzeln.HAUPTORDNER_NAME))), neu


def journal_pfad(projekt, endung=".json"):
    return "%s/umbenennen_%s%s" % (neuer_ort(wurzeln.UMZUG_REL), projekt, endung)


def schreib_journal(projekt, daten):
    schreib_json(journal_pfad(projekt), daten, "umbenennen_" + projekt)


def lies_journal(projekt):
    """Das Journal oder None; ein unlesbares oder unbrauchbares ist ein Abbruch."""
    pfad = journal_pfad(projekt)
    if not wurzeln.pfad_steht(pfad):
        return None
    handgriff = "%s und die Grundkopie von Hand pruefen" % pfad
    try:
        with open(pfad, encoding="utf-8") as fh:
            j = json.load(fh)
        brauchbar = (
            j["version"] == wurzeln.UMZUG_VERSION and j["projekt"] == projekt and j["nach"] in FERTIG
            and set(j["schritte"]) == set(UMZUG_SCHRITTE)
            and all(z in SCHRITT_ZUSTAENDE for z in j["schritte"].values())
            and isinstance(j["baeume_offen"], bool) and isinstance(j["versteckt"], dict)
            # Feld `orca_vorher` fehlt in aelteren Journalen und gilt dann als leer.
            and all(isinstance(w["pfad"], str) for w in j.get("orca_vorher", []))
            and all(isinstance(b["kopf"], str) and isinstance(b["zweig"], str) for b in j["baeume"].values()))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise Vorbedingung("Journal %s unlesbar: %r" % (pfad, exc), handgriff) from exc
    if not brauchbar:
        raise Vorbedingung("Journal %s unbrauchbar" % pfad, handgriff)
    return j


def lies_umzug(projekt, nach, schliessen=False):
    """Orte, Journal und Platte. Massstab fuer eine Grundkopie ist ein echter Klon (`.git`-Ordner)."""
    for p in PROJEKTE:
        orte_paar(p, "0")       # wirft, wenn kein neuer Ort ableitbar ist (auch bei abweichendem Dach)
    alt, neu = grundkopie_paar(projekt)
    u = Umzug(projekt, nach, alt, neu, "", lies_journal(projekt))
    da = [p for p in (u.quelle, u.ziel) if wurzeln.pfad_steht(p)]
    if len(da) == 2:
        raise Vorbedingung("beide Orte sind belegt: %s und %s" % (u.quelle, u.ziel), "von Hand klaeren")
    if not da:
        raise Vorbedingung("keine Grundkopie: weder %s noch %s" % (u.quelle, u.ziel), "Orte pruefen")
    u.steht = da[0]
    if not wurzeln.ordner_steht(os.path.join(u.steht, ".git")):
        raise Vorbedingung("%s ist kein echter Klon (kein .git-Ordner)" % u.steht, "von Hand klaeren")
    if not u.fertig:
        pruefe_reihenfolge(projekt, nach, schliessen)
    return u


def umzug_halb(projekt, nach):
    """True: ein Journal gibt es, aber es belegt keinen fertigen Umzug nach `nach`. Ohne Journal ist nie einer
    begonnen worden; wo die Grundkopie steht, prueft der Aufrufer."""
    j = lies_journal(projekt)
    return j is not None and not (j["nach"] == nach and not j["baeume_offen"]
                                  and all(z == FERTIG[nach] for z in j["schritte"].values()))


def pruefe_reihenfolge(projekt, nach, schliessen=False):
    """Nach neu erst `ks-bau`, zurueck erst `kalter-stern`, und zwar fertig: ein halber Umzug des ersten
    haette nach dem des zweiten keinen Rueckweg mehr."""
    if nach == "neu" and projekt == wurzeln.PAPIER_ORDNERNAME:
        alt, neu = grundkopie_paar(wurzeln.CODE_ORDNERNAME)
        if (wurzeln.pfad_steht(alt) or not wurzeln.pfad_steht(os.path.join(neu, ".git"))
                or umzug_halb(wurzeln.CODE_ORDNERNAME, nach)):
            raise Vorbedingung("erst ks-bau fertig umbenennen",
                               befehl_umbenennen(wurzeln.CODE_ORDNERNAME, nach, schliessen=schliessen))
    if nach == "alt" and projekt == wurzeln.CODE_ORDNERNAME:
        if (wurzeln.pfad_steht(os.path.join(grundkopie_paar(wurzeln.PAPIER_ORDNERNAME)[1], ".git"))
                or umzug_halb(wurzeln.PAPIER_ORDNERNAME, nach)):
            raise Vorbedingung("erst kalter-stern fertig zurueckholen",
                               befehl_umbenennen(wurzeln.PAPIER_ORDNERNAME, nach, schliessen=schliessen))


def datei_wort(name):
    """Ein Dateiname fuer `--abweichung-bestaetigt`: mit fuehrendem Strich laese argparse ihn als Schalter."""
    return ps_wort("./" + name if name.startswith("-") else name)


def befehl_bestaetigt(dateien):
    return " --abweichung-bestaetigt %s" % " ".join(map(datei_wort, dateien)) if dateien else ""


def befehl_umbenennen(projekt, nach, bekannt=(), schliessen=False, bestaetigt=()):
    return "%s umbenennen --projekt %s --nach %s%s%s --ja-echt%s" % (
        AUFRUF, projekt, nach, "".join(" --bekannt %s" % ps_wort(p) for p in bekannt),
        " --orca-schliessen" if schliessen else "", befehl_bestaetigt(bestaetigt))


def umgesetzt(pfad, u, steht):
    """Ein Baum INNERHALB der Grundkopie wandert mit ihr nach `steht`."""
    for basis in (u.alt, u.neu):
        if ot.im_orca_ordner(pfad, basis):
            return str(Path(steht) / os.path.relpath(pfad, basis))
    return str(Path(pfad))


def zweig_von(felder):
    return felder.get("branch", "").removeprefix("refs/heads/")


# --- umbenennen: Bedingungen ----------------------------------------------------------------------
def bed_git(ordner):
    """Ordner da und `.git` lesbar (Grundkopie: Ordner; Arbeitsbaum: Verweis-Datei)."""
    verweis = Path(ordner) / ".git"
    if verweis.is_dir() and wurzeln.pfad_steht(verweis / "HEAD"):
        os.listdir(verweis)
    else:
        verweis.read_bytes()
    return []


def bed_orca(naht, u, bekannt, hinweise):
    """Orca-Liste lesbar, Orca fuehrt das bewegte Repo unter der Grundkopie oder gar nicht, und solange das
    Umbenennen aussteht, ist die Liste vollstaendig (`orca_unvollstaendig`)."""
    repos = lies_repos(naht, ())
    orte = (u.quelle, u.ziel)
    if not any(ot.norm(o) in repos for o in orte):
        gemeinsam = os.path.join(u.steht, ".git")
        andere = [r["path"] for r in repos.values()
                  if gleicher_pfad(ot.git_common_dir(naht, r["path"]), gemeinsam)]
        if andere:
            return ["Orca fuehrt das Repo unter %s statt unter %s; in Orca unter der Grundkopie anmelden"
                    % (", ".join(andere), u.quelle)]
        hinweise.append("Orca fuehrt das Repo unter %s nicht" % u.steht)
        # Ohne Eintrag dieses Repos belegt die andere Grundkopie, dass die Liste diesen Rechner zeigt.
        orte = (*orte, code_klon() if u.projekt == wurzeln.PAPIER_ORDNERNAME else wurzeln.hauptordner_ort())
    liste = lies_orca(naht, orte)
    return orca_unvollstaendig(naht, u, liste, bekannt, hinweise) if u.steht == u.quelle else []


def orca_unvollstaendig(naht, u, liste, bekannt, hinweise):
    """Jeder Arbeitsbaum des bewegten und jedes sichtbar angemeldeten Repos, dessen Ordner steht, muss in
    Orcas Liste unter diesem Repo stehen; sonst fehlten seine Angaben nach der Neuanmeldung."""
    gefuehrt = {(repo_teil(e["id"]), ot.norm(e["path"])) for e in liste}
    genannt = {ot.norm(p) for p in bekannt}
    fehlt = []
    for repo in repo_liste(naht):
        if repo.get("hiddenAt") and not gleicher_pfad(repo["path"], u.quelle):
            continue
        if not wurzeln.pfad_steht(os.path.join(repo["path"], ".git")):
            continue                                    # kein Git-Repo: es hat keine Arbeitsbaeume
        for baum, felder in baeume(naht, repo["path"]).items():
            pfad = str(Path(felder["worktree"]))
            if "prunable" in felder or not os.path.isdir(pfad) or (repo["id"], baum) in gefuehrt:
                continue
            if baum in genannt:
                hinweise.append("Orca fuehrt %s nicht (--bekannt): dessen Angaben werden nicht gemerkt" % pfad)
            else:
                fehlt.append(pfad)
    if not fehlt:
        return []
    mehr = " (die ersten %d von %d)" % (ORCA_NENNEN, len(fehlt)) if len(fehlt) > ORCA_NENNEN else ""
    return ["Orca fuehrt diese Arbeitsbaeume nicht%s: %s; warten, bis Orca alles eingelesen hat, dann derselbe "
            "Befehl; bewusst: --bekannt <Pfad>" % (mehr, ", ".join(fehlt[:ORCA_NENNEN]))]


def uebergehbar(liste, prozess):
    """Nach verweigertem Lesen: True bei fremdem Benutzer oder inzwischen beendetem Prozess. False auch bei
    jedem anderen Prozess-Fehler: der Aufrufer meldet dann "nicht messbar"."""
    try:
        return liste.anderer_benutzer(prozess)
    except liste.NoSuchProcess:
        return True
    except (liste.Error, OSError):
        return False


def bed_opencode(naht, liste, ordnerliste):
    """Ein laufender OpenCode-Server haelt geladene Ordner fest. Laeuft keiner, ist nichts zu messen."""
    laeuft = False
    for p in liste.process_iter():
        try:
            laeuft = p.name().lower().startswith("opencode") or laeuft
        except liste.NoSuchProcess:
            continue
        except liste.AccessDenied:
            if not uebergehbar(liste, p):
                return ["OpenCode nicht messbar: Name des Prozesses %s nicht lesbar" % p.pid]
        except (liste.Error, OSError) as exc:
            return ["OpenCode nicht messbar: Prozess %s: %s" % (p.pid, exc)]
    if not laeuft:
        return []
    geladen = naht.opencode_orte()
    if not (isinstance(geladen, list) and all(
            isinstance(e, dict) and isinstance(e.get("directory"), str) and e["directory"] for e in geladen)):
        raise ValueError("Antwort von `opencode api debug.location.list` unlesbar")
    gruende = []
    for e in geladen:
        lagen = [ot.im_orca_ordner(e["directory"], o) for o in ordnerliste]
        if any(lagen):
            gruende.append("OpenCode hat %s geladen; Abhilfe: opencode api debug.location.evict --param "
                           "\"location[directory]=%s\"" % (e["directory"], e["directory"]))
        elif None in lagen:         # nicht lesbarer Pfad ist keine Entwarnung
            gruende.append("OpenCode nicht messbar: geladener Ordner %r nicht lesbar" % e["directory"])
    return gruende


def bed_landung(liste, hinweise):
    """Verweigert ein Prozess Befehlszeile UND Benutzer (Systemprozesse), bleibt er uebergangen und wird
    nur gezaehlt: als Grund gewertet waere der Befehl nie ausfuehrbar."""
    gruende, stumm = [], 0
    for p in liste.process_iter():
        try:
            zeile = " ".join(p.cmdline())
        except liste.NoSuchProcess:
            continue
        except liste.AccessDenied:
            if not uebergehbar(liste, p):
                gruende.append("Landung nicht messbar: Befehlszeile des Prozesses %s nicht lesbar" % p.pid)
            else:
                try:
                    p.username()
                except liste.AccessDenied:
                    stumm += 1
                except (liste.Error, OSError):
                    pass            # inzwischen beendet
            continue
        except (liste.Error, OSError) as exc:
            gruende.append("Landung nicht messbar: Prozess %s: %s" % (p.pid, exc))
            continue
        if _LANDUNG.search(zeile):
            gruende.append("eine Landung laeuft (PID %s)" % p.pid)
    if stumm:
        hinweise.append("%d Prozesse verweigern Befehlszeile und Benutzer (meist Systemprozesse); eine Landung "
                        "darunter bliebe unerkannt" % stumm)
    return gruende


def bed_uebernahme(naht, projekt, zweige):
    repo = GITHUB_REPO[projekt]
    prs = json.loads(naht.gh("pr", "list", "--repo", repo, "--state", "open", "--json",
                             "number,headRefName,headRefOid,autoMergeRequest", "--limit", str(PR_GRENZE)))
    if not isinstance(prs, list) or len(prs) >= PR_GRENZE:
        raise ValueError("Pull-Request-Liste unbrauchbar oder voll (Grenze %d)" % PR_GRENZE)
    return ["Pull-Request #%s (%s) wartet auf Uebernahme" % (p["number"], p["headRefName"])
            for p in prs if p["headRefName"] in zweige
            and (p["autoMergeRequest"] or eingereiht(naht, repo, p["headRefOid"]))]


def eingereiht(naht, repo, kopf):
    """Eingereiht wird ueber Mergify: der Check-Run am PR-Kopf bleibt offen, solange der PR wartet."""
    daten = json.loads(naht.gh("api", "repos/%s/commits/%s/check-runs?check_name=%s"
                               % (repo, kopf, MERGIFY_CHECK_RUN.replace(" ", "%20"))))
    laeufe = daten.get("check_runs") if isinstance(daten, dict) else None
    if not isinstance(laeufe, list):
        raise ValueError("Check-Runs: Antwort ohne check_runs (%s)" % kopf)
    return any(lauf["status"] != "completed" for lauf in laeufe if lauf["name"] == MERGIFY_CHECK_RUN)


def herzschlag_zusatz(liste, pid):
    try:
        zeile = " ".join(liste.Process(pid).cmdline())
    except (liste.Error, OSError):
        return ""
    if "herzschlag_dauer.py" not in zeile:
        return ""
    return " - das ist der Herzschlag-Dauerlauf; dieser Befehl beendet ihn nicht"


def bed_befehlszeile(liste, haupt):
    """Ein Dauerlauf, dessen Skript in der Grundkopie liegt, hat dort weder Arbeitsordner noch offene Datei und
    liefe nach dem Umbenennen ins Leere. Der eigene Prozess und seine Eltern zaehlen nicht."""
    pfad = re.compile(re.escape(os.path.normcase(os.path.abspath(haupt))) + r"""(?=$|[\\/"'\s;,])""")
    eigene = {os.getpid(), *(p.pid for p in liste.eltern())}
    gruende = []
    for p in liste.process_iter():
        if p.pid in eigene:
            continue
        try:
            zeile = p.cmdline()
        except (liste.Error, OSError):
            continue            # `bed_landung` liest dieselben Zeilen und meldet, was nicht messbar ist
        if any(pfad.search(os.path.normcase(a)) for a in zeile):
            gruende.append("Befehlszeile nennt %s: PID %s%s" % (haupt, p.pid, herzschlag_zusatz(liste, p.pid)))
    return gruende


def bed_orca_app(naht, schliessen):
    if schliessen:
        return [] if naht.orca_schliessen_geht() else ["--orca-schliessen ist auf diesem System nicht unterstuetzt"]
    if naht.orca_app_laeuft():
        return ["die Orca-App laeuft und haelt die Grundkopie fest; mit --orca-schliessen ausfuehren"]
    return []


def hinweis_sitzungen(naht, ordnerliste, hinweise):
    """Sitzungen ausserhalb des bewegten Repos halten nichts auf: Chats ueberleben das Schliessen der App
    (gemessen), darum nur ihre Zahl."""
    try:
        agenten = ot.agenten_aus(naht.orca("agent", "list"), "keine Zahl", lokal=True)
        zahl = 0
        for a in agenten:
            ort = ot.worktree_pfad_teil(a.get("worktreeId"))
            if any(ot.im_orca_ordner(ort, o) for o in ordnerliste):
                continue
            if a.get("state") in ot.ERREICHBARE_ZUSTAENDE or (
                    a.get("state") == "done" and a.get("orcaSessionId") and naht.sitzung_offen(a["orcaSessionId"])):
                zahl += 1
    except MESSFEHLER as exc:
        hinweise.append("Sitzungen in anderen Projekten nicht zaehlbar: %s" % exc)
        return
    if zahl:
        hinweise.append("%d Sitzungen in anderen Projekten sind offen; Chats laufen beim Schliessen der App weiter"
                        % zahl)


def bed_unveraendert(naht, haupt):
    if naht.git("--no-optional-locks", "status", "--porcelain", "--untracked-files=no", cwd=haupt).stdout.strip():
        return ["Grundkopie hat Aenderungen an versionierten Dateien: %s" % haupt]
    return []


def bed_untermodule(haupt):
    if wurzeln.pfad_steht(os.path.join(haupt, ".gitmodules")):
        return ["Grundkopie hat Untermodule: %s/.gitmodules" % haupt]
    return []


def bed_vermerk(haupt):
    pfad = os.path.join(haupt, ".git", wurzeln.HAUPTORDNER_VERMERK)
    return ["Hauptordner-Vermerk vorhanden: %s" % pfad] if wurzeln.pfad_steht(pfad) else []


def unterordner(dach):
    if not wurzeln.ordner_steht(dach):
        return []
    return [p for p in (os.path.join(dach, n) for n in sorted(os.listdir(dach))) if os.path.isdir(p)]


def bed_daecher(naht, u, eigene, bekannt, hinweise):
    """Jeder Unterordner der alten Daecher ist registrierter Baum, Grundkopie, leer oder genannt.
    `eigene`: die schon gelesenen Baum-Pfade des bewegten Repos."""
    andere = code_klon() if u.projekt == wurzeln.PAPIER_ORDNERNAME else wurzeln.hauptordner_ort()
    registriert = {ot.norm(p) for p in (u.steht, andere, *eigene)}
    registriert.update(baeume(naht, andere))
    genannt = {ot.norm(p) for p in bekannt}
    ablage = alter_ort(wurzeln.PAPIER_ORDNERNAME)
    gruende = []
    for dach in (alter_ort(wurzeln.CODE_ORDNERNAME), *(os.path.join(ablage, p) for p in PROJEKTE)):
        for ordner in unterordner(dach):
            if ot.norm(ordner) in registriert:
                continue
            if not os.listdir(ordner):
                hinweise.append("leerer Ordner bleibt stehen: %s" % ordner)
            elif ot.norm(ordner) in genannt:
                hinweise.append("genannter Ordner bleibt stehen: %s" % ordner)
            else:
                gruende.append("Ordner ist kein registrierter Arbeitsbaum: %s (bewusst: --bekannt)" % ordner)
    return gruende


def lies_inventar(projekt):
    with open(journal_pfad(projekt, ".inventar.json"), encoding="utf-8") as fh:
        return [tuple(e) for e in json.load(fh)["dateien"]]


def bed_inventar(projekt):
    lies_inventar(projekt)
    return []


def baum_heil(naht, baum, haupt):
    """Zeigen die Git-Verweise des Baums heute auf diese Grundkopie? Das sagt die Platte."""
    try:
        oben, gemeinsam = naht.git("rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir",
                                   cwd=baum).stdout.splitlines()
    except MESSFEHLER:
        return False
    return gleicher_pfad(oben, baum) and gleicher_pfad(gemeinsam, os.path.join(haupt, ".git"))


def lies_baeume(naht, u, liste):
    """{Baum-Pfad: {"kopf", "zweig"}}. Solange die Verweise offen sind, gelten die Journal-Werte nur fuer
    Baeume, deren Verweis wirklich kaputt ist. Ist am Ausgangsort des Journal-Laufs alles heil, wurde nicht
    wirksam umbenannt: dann ist der Journal-Stand veraltet."""
    frisch = {str(Path(f["worktree"])): {"kopf": f.get("HEAD", ""), "zweig": zweig_von(f)}
              for k, f in liste.items() if k != ot.norm(u.steht)}
    if not u.baeume_offen:
        return frisch
    heil = {ot.norm(p) for p in frisch if baum_heil(naht, p, u.steht)}
    if len(heil) == len(frisch):
        if u.steht == (u.alt if u.journal["nach"] == "neu" else u.neu):
            u.journal = {**u.journal, "baeume_offen": False}
        return frisch
    trees = {ot.norm(p): (p, w) for p, w in
             ((umgesetzt(p, u, u.steht), w) for p, w in u.journal["baeume"].items())}
    trees.update((ot.norm(p), (p, w)) for p, w in frisch.items() if ot.norm(p) in heil)
    return dict(trees.values())


def messe_umzug(naht, u, bekannt, schliessen=False):
    """Alle Bedingungen frisch. (Gruende, Hinweise, {Baum-Pfad: {"kopf", "zweig"}})."""
    gruende, hinweise, liste, trees = [], [], {}, {}
    try:
        liste = baeume(naht, u.steht)
        trees = lies_baeume(naht, u, liste)
    except MESSFEHLER as exc:
        gruende.append("git worktree list nicht messbar: %s" % exc)
    for felder in liste.values():
        if "locked" in felder:
            gruende.append("Arbeitsbaum ist locked: %s" % felder["worktree"])
        if "prunable" in felder and not u.baeume_offen:
            gruende.append("Arbeitsbaum ist prunable: %s" % felder["worktree"])
    for ordner in (u.steht, *trees):
        gruende += messe(".git in %s" % ordner, bed_git, ordner)
        if os.path.isdir(ordner):
            stelle = SimpleNamespace(ist=ordner)
            gruende += messe("Sitzungen in %s" % ordner, bed_sitzungen, naht, stelle)
            gruende += messe("Bau-Graph in %s" % ordner, bed_graph, None, [stelle])
    gruende += messe("Orca-Liste", bed_orca, naht, u, bekannt, hinweise)
    if u.steht == u.quelle:         # nur das Umbenennen selbst braucht eine geschlossene App
        gruende += messe("Orca-App", bed_orca_app, naht, schliessen)
        if schliessen:
            hinweis_sitzungen(naht, (u.steht, *trees), hinweise)

    s = Seite("Grundkopie", u.steht, u.quelle, u.ziel, ist=u.steht)
    unlesbar = [0]

    def halter(pfad, prozessliste):
        befund = naht.halter_prozesse(pfad, prozessliste)
        unlesbar.append(befund.nicht_lesbar_eigen)
        return befund

    zaehlend = SimpleNamespace(halter_prozesse=halter)
    try:
        prozesse = naht.prozess_liste()
        gruende += messe("Landung", bed_landung, prozesse, hinweise)
        if u.steht == u.quelle:         # nur beim Umbenennen liefe ein Skript danach ins Leere
            gruende += messe("Befehlszeilen", bed_befehlszeile, prozesse, u.steht)
        gruende += messe("OpenCode", bed_opencode, naht, prozesse, (u.steht, *trees))
        for ordner in (u.steht, *trees):
            if os.path.isdir(ordner):
                gruende += messe("Halter in %s" % ordner, prozess_gruende, zaehlend,
                                 SimpleNamespace(ist=ordner), prozesse, herzschlag_zusatz)
    except MESSFEHLER as exc:
        gruende.append("Prozesse nicht messbar: %s" % exc)
    gruende = list(dict.fromkeys(gruende))      # ein Eltern-Prozess kann in Grundkopie und Baum zaehlen
    if max(unlesbar):
        hinweise.append("%d eigene Prozesse mit nicht lesbarem Arbeitsordner; steht einer in einem der Ordner, "
                        "verweigert Windows das Umbenennen, ohne etwas zu aendern" % max(unlesbar))
    zweige = {w["zweig"] for w in trees.values()} | {zweig_von(liste.get(ot.norm(u.steht), {}))}
    gruende += messe("Pull-Requests", bed_uebernahme, naht, u.projekt, zweige - {""})
    gruende += messe("Laufwerk", bed_laufwerk, s)
    gruende += messe("Standort", bed_standort, s)
    if ot.im_orca_ordner(sys.executable, u.steht):
        gruende.append("das Python-Programm liegt in %s" % u.steht)
    gruende += messe("git status in %s" % u.steht, bed_unveraendert, naht, u.steht)
    gruende += messe("Untermodule", bed_untermodule, u.steht)
    gruende += messe("Hauptordner-Vermerk", bed_vermerk, u.steht)
    gruende += messe("Alte Daecher", bed_daecher, naht, u, [*trees, *liste], bekannt, hinweise)
    if u.baeume_offen and u.steht == u.ziel:
        gruende += messe("Inventar", bed_inventar, u.projekt)
    return gruende, hinweise, trees


# --- umbenennen: Schritte -------------------------------------------------------------------------
def inventar(naht, haupt):
    """Alle unversionierten und ignorierten Dateien: nur Name und Groesse."""
    roh = naht.git("ls-files", "--others", "-z", cwd=haupt).stdout
    erg = []
    for name in sorted(n for n in roh.split("\0") if n):
        pfad = os.path.join(haupt, name)
        erg.append((name, None if name.endswith("/") else os.lstat(ot.langpfad(pfad)).st_size))
    return erg


def schreib_inventar(naht, u):
    schreib_json(journal_pfad(u.projekt, ".inventar.json"), {"dateien": inventar(naht, u.quelle)},
                 "umbenennen_" + u.projekt)


def pruefe_inventar(naht, u, vergleich, streng, bestaetigt=(), weiter=""):
    """`streng` (Umbenennen in diesem Lauf): jede Abweichung ist ein Fehler. Bei einer Wiederaufnahme kann
    dazwischen gearbeitet worden sein: dann nur fehlende oder geschrumpfte Dateien, und genau so benannte
    (`bestaetigt`) gelten als gesehen - nie Ordner oder versionierte Dateien. `weiter`: der Befehl ohne den
    Schalter."""
    vorher, jetzt = dict(vergleich), dict(inventar(naht, u.ziel))
    verloren = sorted(n for n, g in vorher.items() if n not in jetzt or (g or 0) > (jetzt[n] or 0))
    dazu = sorted(n for n, g in jetzt.items() if n not in vorher or (g or 0) > (vorher[n] or 0))
    abweichung = sorted({*verloren, *dazu}) if streng else verloren
    handgriff = "die genannten Dateien gegen %s pruefen" % journal_pfad(u.projekt, ".inventar.json")
    if abweichung and not streng:
        versioniert = set(naht.git("ls-files", "-z", cwd=u.ziel).stdout.split("\0"))
        moeglich = [n for n in abweichung if not n.endswith("/") and n not in versioniert]
        abweichung = [n for n in abweichung if n not in moeglich or n not in bestaetigt]
        if set(abweichung) & set(moeglich):     # sonst bewirkt der Schalter nichts mehr
            handgriff += "; ist der Verlust gewollt: %s%s" % (weiter, befehl_bestaetigt(moeglich))
    if abweichung:
        raise Vorbedingung("Inventar weicht ab: %s" % ", ".join(abweichung), handgriff)
    if dazu:
        sag("Hinweis: seit dem Umbenennen neu oder gewachsen: %s" % ", ".join(dazu))


def pruefe_baeume(naht, u, trees, vergleich, bestaetigt=(), weiter=""):
    """Nach `git worktree repair` selbst nachsehen: der Exit-Code belegt nichts."""
    handgriff = "git -C \"%s\" worktree list" % u.ziel
    liste = baeume(naht, u.ziel)
    liste.pop(ot.norm(u.ziel), None)
    if set(liste) != {ot.norm(p) for p in trees}:
        raise Vorbedingung("die Menge der Arbeitsbaeume weicht ab: %s" % ", ".join(sorted(liste)), handgriff)
    for pfad, werte in trees.items():
        oben = naht.git("rev-parse", "--show-toplevel", cwd=pfad).stdout.strip()
        kopf = naht.git("rev-parse", "HEAD", cwd=pfad).stdout.strip()
        if "prunable" in liste[ot.norm(pfad)] or not gleicher_pfad(oben, pfad) or kopf != werte["kopf"]:
            raise Vorbedingung("Arbeitsbaum %s weicht ab (Kopf %s, HEAD %s)" % (pfad, oben, kopf), handgriff)
    for grund in bed_unveraendert(naht, u.ziel):
        raise Vorbedingung(grund, handgriff)
    if vergleich is not None:
        pruefe_inventar(naht, u, vergleich, u.steht == u.quelle, bestaetigt, weiter)


def verlauf_kopieren(u):
    """Nur der Verlauf der Grundkopie (`verlauf_offen` fragt `genau=True`)."""
    seite = Seite("Grundkopie", u.ziel, u.quelle, u.ziel)
    for projekte, eintrag, _ in verlauf_offen(SimpleNamespace(seiten=[seite])):
        (ergebnis,) = kv.kopiere(projekte, [eintrag])
        if ergebnis["status"] != "kopiert":
            raise Vorbedingung("Claude-Verlauf: %s" % ergebnis["status"], "den Rest im Projekte-Ordner pruefen")


def repo_liste(naht):
    """Die Orca-Repos dieses Rechners, jedes mit Pfad und Id."""
    daten = naht.orca("repo", "list")
    repos = daten.get("repos") if isinstance(daten, dict) else None
    if not (isinstance(repos, list) and all(
            isinstance(r, dict) and isinstance(r.get("path"), str) and isinstance(r.get("id"), str) and r["id"]
            for r in repos)):
        raise Vorbedingung("Orca-Antwort unlesbar (repo list)", "orca repo list --json --environment local")
    return repos


def lies_repos(naht, orte):
    """{normierter Pfad: Repo-Eintrag} der Orca-Repos dieses Rechners; zwei Repos an einem der `orte` sind
    ein Abbruch."""
    repos = repo_liste(naht)
    for ort in orte:
        gleiche = [r["id"] for r in repos if gleicher_pfad(r["path"], ort)]
        if len(gleiche) > 1:
            raise Vorbedingung("mehrere Orca-Repos fuer %s: %s" % (ort, ", ".join(gleiche)),
                               "in Orca nur eines davon fuehren")
    return {ot.norm(r["path"]): r for r in repos}


def basis_soll():
    """Die Orca-Basis, die zum Schalter-Eintrag von `ks-bau` passt."""
    art, grund = lies_eintrag(wurzeln.CODE_ORDNERNAME)
    if art == "unbrauchbar":
        raise Vorbedingung(grund, befehl("zurueck", wurzeln.CODE_ORDNERNAME))
    return (neuer_ort if art == "neu" else alter_ort)(wurzeln.CODE_ORDNERNAME)


def repo_teil(eintrags_id):
    """Repo-Id aus einer Orca-Eintrags-Id `<repoId>::<pfad>`."""
    return eintrags_id.split("::", 1)[0]


class Bestand:
    """Was Orca angemeldet hat und Git dort nennt; je Lesung neu, gelesen erst bei Bedarf."""

    def __init__(self, naht):
        self.naht, self._repos, self._baeume = naht, None, {}

    def baeume(self, haupt):
        if haupt not in self._baeume:
            self._baeume[haupt] = baeume(self.naht, haupt)
        return self._baeume[haupt]

    def repos(self):
        if self._repos is None:
            self._repos = {r["id"]: r for r in repo_liste(self.naht)}
        return self._repos

    def versteckt(self, repo_id):
        return bool(self.repos().get(repo_id, {}).get("hiddenAt"))

    def kommt(self, repo_id, ordner):
        """True: der Ordner steht samt `.git` und Git nennt ihn in einem angemeldeten Repo, Orca liest ihn also
        noch ein. Ist `repo_id` nicht mehr angemeldet oder dessen Grundkopie weg, zaehlt ein sichtbares Repo an
        der Grundkopie des Ordners. Nicht messbar zaehlt als True."""
        try:
            if not (os.path.isdir(ordner) and wurzeln.pfad_steht(os.path.join(ordner, ".git"))):
                return False
            repo = self.repos().get(repo_id)
            if repo is not None and os.path.isdir(repo["path"]):
                grundkopien = [repo["path"]]
            else:
                gemeinsam = ot.git_common_dir(self.naht, ordner)
                if gemeinsam is None:
                    return True
                grundkopien = [r["path"] for r in self.repos().values()
                               if not r.get("hiddenAt") and gleicher_pfad(os.path.join(r["path"], ".git"), gemeinsam)]
            return any(ot.norm(ordner) in self.baeume(p) for p in grundkopien)
        except MESSFEHLER:
            return True

    def gleiches_git(self, repo_id, ordner):
        """True: das Repo `repo_id` gehoert zum Git-Verzeichnis des Ordners. Nicht messbar zaehlt als False."""
        try:
            repo, gemeinsam = self.repos().get(repo_id), ot.git_common_dir(self.naht, ordner)
            return bool(repo and gemeinsam and gleicher_pfad(os.path.join(repo["path"], ".git"), gemeinsam))
        except MESSFEHLER:
            return False


def lies_orca_angaben(naht, u, bekannt):
    """Vor der ersten Wirkung: Ticket-Nummer, Anzeigename und Eltern (als Pfad) jedes Eintrags des bewegten
    Repos, dazu die Eltern der Kinder aus anderen Repos. Die Neuanmeldung vergibt eine neue Repo-Id und damit
    neue, leere Eintraege. `repo`/`eltern_repo` None: das bewegte Repo. Nennt die Eltern-Id eine weggefallene
    alte Id, gilt der bleibende Eintrag mit demselben Pfad; fuehrt die Liste auch den nicht, wird der Verweis
    nicht uebernommen. Genau diese Liste muss vollstaendig sein (`orca_unvollstaendig`)."""
    repo = lies_repos(naht, (u.quelle,)).get(ot.norm(u.quelle))
    if repo is None:
        return []
    erg = []
    liste = lies_orca(naht, (u.quelle, u.ziel))
    for grund in orca_unvollstaendig(naht, u, liste, bekannt, []):   # Hinweise stehen schon aus der Messung da
        raise Vorbedingung(grund, ORCA_LISTE)
    gefuehrt = {(repo_teil(e["id"]), ot.norm(e["path"])) for e in liste}
    for e in liste:
        eigen = repo_teil(e["id"]) == repo["id"]
        eltern_id = e.get("parentWorktreeId")
        eltern = ot.worktree_pfad_teil(eltern_id)
        traeger = None if eltern is None else repo_teil(eltern_id)
        if eltern is not None and (traeger, ot.norm(eltern)) not in gefuehrt:
            # Die Grundkopie zaehlt am Ziel-Pfad: ihr alter Eintrag nennt noch den anderen.
            bleibend = {r for r, p in gefuehrt
                        if ot.norm(umgesetzt(p, u, u.ziel)) == ot.norm(umgesetzt(eltern, u, u.ziel))}
            if len(bleibend) == 1:
                (traeger,) = bleibend
        eltern_repo = None if eltern is None or traeger == repo["id"] else traeger
        if not eigen and (eltern is None or eltern_repo is not None):
            continue
        if eltern is not None and not any(
                r == traeger and ot.norm(umgesetzt(p, u, u.ziel)) == ot.norm(umgesetzt(eltern, u, u.ziel))
                for r, p in gefuehrt):
            sag("Hinweis: Orca fuehrt den Eltern-Eintrag %s von %s nicht mehr; Verweis entfaellt"
                % (eltern, e["path"]))
            eltern = eltern_repo = None
        wert = {"pfad": e["path"], "repo": None if eigen else repo_teil(e["id"]),
                "linkedIssue": e.get("linkedIssue") if eigen else None,
                # Ein von Orca selbst vergebener Name wird nicht festgeschrieben.
                "displayName": e.get("displayName") if eigen and e.get("displayNameMode") != "automatic" else None,
                "eltern": eltern, "eltern_repo": eltern_repo}
        if any(wert[k] for k in ("linkedIssue", "displayName", "eltern")):
            erg.append(wert)
    return erg


def angaben_zusammen(frueher, jetzt, u):
    """Blieb der Orca-Schritt eines frueheren Laufs offen, fuellt dessen Stand die Luecken des neuen.
    Grundkopie und Baeume in ihr stehen je nach Lauf unter altem oder neuem Pfad: verglichen wird am Ziel."""
    def an(w):
        return ot.norm(umgesetzt(w["pfad"], u, u.ziel)), w["repo"]

    erg = {an(w): w for w in frueher}
    for w in jetzt:
        schluessel = an(w)
        basis = erg.get(schluessel, w)
        erg[schluessel] = {k: basis[k] if v is None else v for k, v in w.items()}
        if w["eltern"] is not None:             # Eltern-Pfad und Eltern-Repo gehoeren zusammen
            erg[schluessel]["eltern_repo"] = w["eltern_repo"]
    return list(erg.values())


def orca_angaben(eintraege, u, vorher, neues_repo, nur_luecken=False, quell_repo=None, bestand=None,
                 bekannt=()):
    """(offene `worktree set`-Aufrufe, davon schon jetzt setzbar (ohne fehlenden Eltern-Verweis), Pfade der
    noch fehlenden Eintraege, entfallende Verweise als (Eltern, Pfad), selbst nicht mehr gefuehrte Eintraege
    als (Pfad, Angaben)). Verglichen wird am Eintrag des Repos (Id-Anfang), nicht nur am Pfad. Ohne
    `eintraege` und `bestand` sind es die Ersatz-Befehle. Was Orca noch einliest (`Bestand.kommt`), bleibt ein
    Aufruf, ausser der Pfad ist mit `bekannt` aufgegeben. Ist das gemerkte andere Repo nicht mehr angemeldet
    oder ausgeblendet, gilt der eine sichtbare Eintrag am selben Pfad, dessen Repo zum Git-Verzeichnis des
    Ordners gehoert; mehrere oder nur unpassende bleiben offen.

    `nur_luecken`: Orcas heutige Werte sind neuer als `vorher` und bleiben stehen. Eine Luecke ist: kein
    Wert, automatischer Name, Eltern im Quell-Repo `quell_repo` oder nicht mehr gefuehrt."""
    da = {(repo_teil(e["id"]), ot.norm(e["path"])): e for e in eintraege if e.get("hostId") == "local"}
    ids = {e["id"] for e in da.values()}
    aufrufe, setzbar, fehlt, ohne_eltern, weg = [], [], [], [], []
    aufgegeben = {ot.norm(umgesetzt(p, u, u.ziel)) for p in bekannt}

    def finde(repo_id, pfad, gemerkt):
        """(Eintrag oder None, offen lassen). `gemerkt`: die Id stammt aus dem Journal, nicht vom bewegten Repo."""
        eintrag = da.get((repo_id, ot.norm(pfad)))
        if bestand is None or not gemerkt or (repo_id in bestand.repos() and not bestand.versteckt(repo_id)):
            return eintrag, False
        andere = [(r, e) for (r, p), e in da.items()
                  if p == ot.norm(pfad) and r != quell_repo and not bestand.versteckt(r)]
        passend = [e for r, e in andere if bestand.gleiches_git(r, pfad)]
        if len(passend) == 1:
            return passend[0], False
        if eintrag is not None and not passend:
            return eintrag, False
        return None, bool(andere)

    def erwartet(repo_id, pfad):
        return bestand is not None and bestand.kommt(repo_id, pfad)

    for w in vorher:
        pfad = umgesetzt(w["pfad"], u, u.ziel)
        if eintraege and not os.path.isdir(pfad):       # Baum inzwischen entfernt
            continue
        repo = w["repo"] or neues_repo
        eintrag, mehrdeutig = finde(repo, pfad, w["repo"] is not None)
        if (bestand is not None and eintrag is None
                and (ot.norm(pfad) in aufgegeben or not mehrdeutig and not erwartet(repo, pfad))):
            weg.append((pfad, w))
            continue
        ist = eintrag or {}
        schalter, verweis, luecken = [], [], [] if eintrag else [pfad]
        if (w["linkedIssue"] is not None and str(ist.get("linkedIssue")) != str(w["linkedIssue"])
                and not (nur_luecken and ist.get("linkedIssue") is not None)):
            schalter += ["--issue", str(w["linkedIssue"])]
        if (w["displayName"] and ist.get("displayName") != w["displayName"]
                and not (nur_luecken and ist.get("displayName") and ist.get("displayNameMode") != "automatic")):
            schalter += ["--display-name", w["displayName"]]
        if w["eltern"]:
            eltern_repo, eltern_pfad = w["eltern_repo"] or neues_repo, umgesetzt(w["eltern"], u, u.ziel)
            eltern, eltern_offen = finde(eltern_repo, eltern_pfad, w["eltern_repo"] is not None)
            eltern_id = eltern["id"] if eltern else "%s::%s" % (eltern_repo, eltern_pfad)
            haelt = ist.get("parentWorktreeId")
            neuer = nur_luecken and haelt in ids and repo_teil(haelt) != quell_repo
            if haelt != eltern_id and not neuer:
                # Fehlt auch der Eintrag selbst, ist Orca nur noch nicht so weit: der Verweis bleibt offen.
                if (eltern is None and eintrag is not None
                        and (ot.norm(eltern_pfad) in aufgegeben
                             or not eltern_offen and not erwartet(eltern_repo, eltern_pfad))):
                    ohne_eltern.append((eltern_pfad, pfad))
                else:
                    verweis = ["--parent-worktree", "id:" + eltern_id]
                    if eltern is None:
                        luecken.append(eltern_pfad)
        if schalter or verweis:
            ziel = ist.get("id") or "%s::%s" % (repo, pfad)
            aufrufe.append(set_aufruf(ziel, schalter + verweis, "id"))
            fehlt += luecken
            jetzt = schalter + (verweis if not luecken else [])
            if eintrag and jetzt:
                setzbar.append(set_aufruf(ziel, jetzt, "id"))
    return aufrufe, setzbar, fehlt, ohne_eltern, weg


class OrcaOffen(Vorbedingung):
    """Orca fuehrt Angaben noch nicht; `aufrufe` sind die offenen `worktree set`-Aufrufe, `fehlt` die Pfade
    der Eintraege, die Orca nicht fuehrt."""

    def __init__(self, aufrufe, fehlt):
        grund, griff = "%d Orca-Eintraege ohne die frueheren Angaben" % len(aufrufe), ORCA_LISTE
        if fehlt:
            grund += "; Orca fuehrt noch nicht: %s" % ", ".join(dict.fromkeys(fehlt))
            griff += ", dann derselbe Befehl; bewusst aufgeben: --bekannt <Pfad>"
        super().__init__(grund, griff)
        self.aufrufe = aufrufe


def ziehe_angaben_nach(naht, u, vorher, neues_repo, nur_luecken, quell_repo, bekannt=()):
    """Nur Fehlendes und Abweichendes setzen, dann gegenlesen. Neue Eintraege stehen erst mit Verzug da: was
    Orca noch einliest, wird bis `ORCA_EINLESEN_S` erwartet; danach wird alles schon Setzbare gesetzt, und
    der Schritt bleibt offen. Was Git oder Orca nicht mehr kennt oder `bekannt` aufgibt, ist nach
    `ORCA_LESUNGEN` Lesungen nur ein Hinweis."""
    if not vorher:
        return

    def lies():
        return orca_angaben(lies_orca(naht, (u.quelle, u.ziel)), u, vorher, neues_repo, nur_luecken, quell_repo,
                            Bestand(naht), bekannt)

    ende, lesung = time.monotonic() + ORCA_EINLESEN_S, 0
    while True:
        lesung += 1
        aufrufe, setzbar, fehlt, ohne_eltern, weg = lies()
        if not fehlt:
            if (not ohne_eltern and not weg) or lesung >= ORCA_LESUNGEN:
                break
        elif time.monotonic() >= ende:
            break
        time.sleep(ORCA_PAUSE_S)
    for aufruf in setzbar:
        naht.orca(*aufruf)
    if aufrufe:
        rest, _, fehlt, ohne_eltern, weg = lies()
        if rest:
            raise OrcaOffen(rest, fehlt)
    for pfad, w in weg:
        eltern = w["eltern"] and umgesetzt(w["eltern"], u, u.ziel)
        sag("Hinweis: Orca fuehrt den Eintrag %s nicht mehr; verloren: Nummer %s, Name %s, Eltern %s"
            % (pfad, w["linkedIssue"] or "-", w["displayName"] or "-", eltern or "-"))
    for eltern, pfad in ohne_eltern:
        sag("Hinweis: Orca fuehrt den Eltern-Eintrag %s von %s nicht mehr; Verweis entfaellt" % (eltern, pfad))


def orca_umzug(naht, u, j, ids, bekannt=()):
    """Ziel anmelden oder einblenden, Basis setzen, Angaben der Eintraege nachziehen, Quelle ausblenden. Was
    ausgeblendet wird, steht VOR dem Aufruf im Journal, damit der Rueckweg es nie vergisst."""
    def lies():
        repos = lies_repos(naht, (u.quelle, u.ziel))
        ids.clear()
        ids.update((pfad, r["id"]) for pfad, r in repos.items())
        return repos

    repos = lies()
    ziel, quelle = ot.norm(u.ziel), ot.norm(u.quelle)
    versteckt = j["versteckt"].get(ziel)
    if versteckt is not None and repos.get(ziel, {}).get("id") != versteckt:
        # In Orca entfernt oder neu angelegt: die Id aus dem Journal gilt nicht mehr.
        del j["versteckt"][ziel]
        schreib_journal(u.projekt, j)
        versteckt = None
    if versteckt is None and repos.get(ziel, {}).get("hiddenAt"):
        versteckt = j["versteckt"][ziel] = repos[ziel]["id"]    # scheitert `unhide`, nennt es der Ersatz
        schreib_journal(u.projekt, j)
    if versteckt is not None:
        naht.orca("repo", "unhide", "--repo", "id:" + versteckt)
        if j["versteckt"].pop(ziel, None) is not None:
            schreib_journal(u.projekt, j)
        lies()
    elif not any(ot.norm(e["path"]) == ziel for e in lokale_setups(naht)):
        naht.orca("repo", "add", "--path", u.ziel)
        lies()
    if ziel not in ids:
        raise Vorbedingung("kein Orca-Repo fuer %s nach der Anmeldung" % u.ziel, ORCA_HANDGRIFF)
    naht.repo_sichtbar(ids[ziel])
    treffer = [e for e in lokale_setups(naht) if ot.norm(e["path"]) == ziel]
    if len(treffer) != 1:
        raise Vorbedingung("%d lokale Orca-Eintraege fuer %s, erwartet genau einer" % (len(treffer), u.ziel),
                           ORCA_HANDGRIFF)
    if u.projekt == wurzeln.CODE_ORDNERNAME:
        soll = basis_soll()
        if not gleicher_pfad(treffer[0].get("worktreeBasePath"), soll):
            setze_basis(naht, treffer[0]["id"], soll)
    ziehe_angaben_nach(naht, u, j["orca_vorher"], ids[ziel], j["nur_luecken"], ids.get(quelle), bekannt)
    if quelle in ids:
        j["versteckt"][quelle] = ids[quelle]
        schreib_journal(u.projekt, j)
        naht.orca("repo", "hide", "--repo", "id:" + ids[quelle])


def ersatz_befehle(u, schritt, versteckt, ids, angaben):
    """Fertige Befehle fuer den gescheiterten Schritt (c) oder (d). `angaben`: offene `worktree set`-Aufrufe,
    sie stehen vor dem Ausblenden der Quelle."""
    if schritt == "verlauf":
        return ["python scripts/ks_claude_verlauf.py kopieren --alt-ort \"%s\" --neu-ort \"%s\" --genau --ja-echt"
                % (u.quelle, u.ziel)]
    if schritt != "orca":
        return []
    ziel, quelle = ot.norm(u.ziel), ot.norm(u.quelle)
    aufrufe = []
    if ziel not in ids:             # eine Id aus dem Journal zaehlt nur, wenn `repo list` sie am Ziel fuehrt
        aufrufe.append(["repo", "add", "--path", u.ziel])
    elif versteckt.get(ziel) == ids[ziel]:
        aufrufe.append(["repo", "unhide", "--repo", "id:" + ids[ziel]])
    aufrufe.append(["repo", "set", "--repo", "id:" + ids.get(ziel, "<Repo-Id am Ziel>"),
                    "--external-worktree-visibility", "show"])
    if u.projekt == wurzeln.CODE_ORDNERNAME:
        try:
            soll = basis_soll()
        except FEHLER:
            soll = "<Basis>"
        aufrufe.append(["project", "setup-update", "--setup", "<Setup-Id am Ziel>", "--worktree-base-path", soll,
                        "--host", "local"])
    aufrufe += angaben
    aufrufe.append(["repo", "hide", "--repo", "id:" + (ids.get(quelle) or versteckt.get(quelle)
                                                       or "<Repo-Id der Quelle>")])
    return [orca_zeile(a) for a in aufrufe]


def neues_journal(u, trees):
    alt = u.journal
    # Neue Richtung oder neuer Anlauf vom Ausgangsort: alle Schritte wieder offen.
    weiter = bool(alt) and alt["nach"] == u.nach and u.steht == u.ziel
    offen = bool(alt) and alt["schritte"]["orca"] != FERTIG[alt["nach"]]
    return {"version": wurzeln.UMZUG_VERSION, "projekt": u.projekt, "nach": u.nach, "alt": u.alt, "neu": u.neu,
            "schritte": dict(alt["schritte"]) if weiter else dict.fromkeys(UMZUG_SCHRITTE, "geplant"),
            "baeume": trees, "baeume_offen": u.baeume_offen,
            "orca_vorher": alt.get("orca_vorher", []) if weiter or offen else [],
            # Steht die Grundkopie schon am Ziel oder geht es aus einem halben Stand zurueck, sind Orcas
            # Werte dort neuer als das Journal (Feld fehlt in aelteren Journalen: dann False).
            "nur_luecken": u.steht == u.ziel or offen and (alt["nach"] != u.nach or alt.get("nur_luecken", False)),
            "versteckt": dict(alt["versteckt"]) if alt else {}, "notfall": notfall_zeile(u, trees), "zeit": ""}


def notfall_zeile(u, trees):
    """Der Handbefehl, der die Verweise nach dem Umbenennen ohne dieses Skript richtet."""
    return " ".join(['git -C "%s" worktree repair' % u.ziel, *(ps_wort(umgesetzt(p, u, u.ziel)) for p in trees)])


def ziehe_grundkopie(naht, u, trees, bekannt, schliessen=False, bestaetigt=()):
    """Die offenen Schritte. Exit 0 fertig, 1 Fehler (der Schritt bleibt offen). Mit `schliessen` ist die
    Orca-App nur fuer Umbenennen und Verweise zu und wird danach in jedem Fall wieder geoeffnet."""
    j, ids, schritt = neues_journal(u, trees), {}, "ordner"

    def merke(zustand):
        j["schritte"][schritt] = zustand
        j["zeit"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        schreib_journal(u.projekt, j)

    def beginne():
        merke("begonnen" if u.nach == "neu" else "zurueck-begonnen")

    def erledigt():
        if u.nach == "neu":
            merke("erledigt")

    def offen():
        return j["schritte"][schritt] != FERTIG[u.nach]

    def wieder_oeffnen():
        """True: Orca ist bereit. Wirft nicht, damit der erste Fehler sichtbar bleibt."""
        try:
            sag("Orca-App wird wieder geoeffnet")
            if naht.orca_oeffnen():
                return True
            grund = "nicht bereit"
        except Exception as exc:  # noqa: BLE001 - steht unten in der Meldung
            grund = str(exc)
        lage, griff = orca_nicht_bereit()
        sag("%s (%s) | Handgriff: %s, dann %s"
            % (lage, grund, griff, befehl_umbenennen(u.projekt, u.nach, bekannt, schliessen, bestaetigt)),
            sys.stderr)
        return False

    begonnen, geschlossen, orca_da = False, False, True
    try:
        if u.steht == u.quelle:
            sag("Notfall-Befehl, falls die Verweise nach dem Umbenennen kaputt bleiben: %s" % j["notfall"])
            j["orca_vorher"] = angaben_zusammen(j["orca_vorher"], lies_orca_angaben(naht, u, bekannt), u)
        if _PROTOKOLL is not None:
            _PROTOKOLL.beginne()        # ab hier wird geschrieben
        if u.steht == u.quelle:
            schreib_inventar(naht, u)
        try:
            if offen():
                vorher = j["baeume_offen"]
                if u.steht == u.quelle:
                    j["baeume_offen"] = True
                    beginne()
                    begonnen = True
                    try:
                        if schliessen and naht.orca_app_laeuft():
                            geschlossen = True      # vor dem Aufruf: auch ein halbes Schliessen wird geoeffnet
                            sag("Orca-App wird geschlossen")
                            if not naht.orca_schliessen():
                                raise Vorbedingung("die Orca-App schliesst nicht", ORCA_RUECKFRAGE)
                            schreib_inventar(naht, u)   # Stand nach dem Schliessen, sonst falscher Befund
                        os.makedirs(os.path.dirname(u.ziel), exist_ok=True)
                        os.rename(u.quelle, u.ziel)
                    except MESSFEHLER:
                        j["baeume_offen"] = vorher
                        merke("geplant")
                        raise
                    trees = {umgesetzt(p, u, u.ziel): w for p, w in trees.items()}
                    j["baeume"] = trees
                begonnen = True
                erledigt()
                if not wurzeln.ordner_steht(os.path.join(u.ziel, ".git")) or wurzeln.pfad_steht(u.quelle):
                    raise Vorbedingung("nach dem Umbenennen stimmt die Platte nicht", "von Hand pruefen")
                merke(FERTIG[u.nach])
            begonnen = True

            schritt = "verweise"
            if offen() or j["baeume_offen"]:
                beginne()
                if trees:
                    naht.git("worktree", "repair", *trees, cwd=u.ziel)
                erledigt()
                # Verglichen wird nur ein eigenes Umbenennen (dieser Lauf oder der abgebrochene davor).
                umbenannt = u.steht == u.quelle or u.baeume_offen
                pruefe_baeume(naht, u, trees, lies_inventar(u.projekt) if umbenannt else None, bestaetigt,
                              befehl_umbenennen(u.projekt, u.nach, bekannt, schliessen))
                j["baeume_offen"] = False
                merke(FERTIG[u.nach])
        finally:
            if geschlossen:                             # auch nach Fehler und Strg+C
                orca_da = wieder_oeffnen()

        for schritt, tun in (("verlauf", lambda: verlauf_kopieren(u)),
                             ("orca", lambda: orca_umzug(naht, u, j, ids, bekannt))):
            if offen():
                if schritt == "orca" and not orca_da:
                    lage, griff = orca_nicht_bereit()
                    raise Vorbedingung(lage, griff + ", dann derselbe Befehl")
                beginne()
                tun()
                erledigt()
                merke(FERTIG[u.nach])
    except MESSFEHLER + (kv.VerlaufFehler,) as exc:
        sag("FEHLER %s beim Schritt %s: %s" % (u.projekt, schritt, exc), sys.stderr)
        if schritt in ("ordner", "verweise"):
            sag("Notfall: %s" % j["notfall"], sys.stderr)
            sag("(ohne diesen Befehl startet das Skript nicht, wenn es aus einem Baum dieses Repos laeuft)",
                sys.stderr)
        angaben = getattr(exc, "aufrufe", None)
        if angaben is None:
            angaben = orca_angaben([], u, j["orca_vorher"], ids.get(ot.norm(u.ziel), "<Repo-Id am Ziel>"))[0]
        if angaben and j["nur_luecken"]:
            sag("Hinweis: die `worktree set`-Befehle nur ausfuehren, wo Orca noch nichts Neueres fuehrt",
                sys.stderr)
        for zeile in ersatz_befehle(u, schritt, j["versteckt"], ids, angaben):
            sag("Ersatz:  %s" % zeile, sys.stderr)
        zeige_wege(u.projekt, u.nach, bekannt, schliessen, bestaetigt)
        return 1 if begonnen else 2
    return 0


def zeige_wege(projekt, nach, bekannt, schliessen=False, bestaetigt=()):
    sag("weiter:  %s" % befehl_umbenennen(projekt, nach, bekannt, schliessen, bestaetigt), sys.stderr)
    sag("zurueck: %s" % befehl_umbenennen(projekt, ANDERS[nach], bekannt, schliessen), sys.stderr)


def aussen_handgriffe(u):
    """Nur Text, nichts davon wird ausgefuehrt."""
    wechsel = "(alt %s, neu %s)" % (u.quelle, u.ziel)
    code = u.ziel if u.projekt == wurzeln.CODE_ORDNERNAME else code_klon()
    skripte = Path(code).as_posix() + "/scripts"
    zeilen = [
        "Herzschlag-Aufgabe %s: python \"%s/herzschlag_umstellen.py\"" % (wechsel, skripte),
        "Codex-Haken %s: python \"%s/codex_haken_einrichten.py\" --datei "
        "\"$env:ProgramData/OpenAI/Codex/hooks.json\" --schreiben" % (wechsel, skripte),
        "Soll-Dateien fuer den Vergleich %s: python \"%s/ks_ort_abgleich.py\" erzeugen --ort \"%s\""
        % (wechsel, skripte, os.path.dirname(neuer_ort(u.projekt))),
        "Windows-Aufgaben und uebrige Bindungen %s: python \"%s/ks_ort_abgleich.py\" pruefen --ort \"%s\""
        % (wechsel, skripte, os.path.dirname(neuer_ort(u.projekt))),
    ]
    if u.projekt == wurzeln.PAPIER_ORDNERNAME:
        zeilen.append("Rechner-Variable KS_RUNNER_SPERRPFAD pruefen und, wenn sie auf den alten Pfad zeigt, "
                      "samt Schreibsperre umsetzen %s" % wechsel)
    for zeile in zeilen:
        sag("Aussen-Handgriff: %s" % zeile)


def umbenennen(naht, projekt, nach, bekannt, ja_echt, schliessen=False, bestaetigt=()):
    """Exit 0: fertig, nichts zu tun oder Vorschau. 2: Abbruch vor der ersten Wirkung. 1: danach."""
    global _PROTOKOLL
    if ja_echt:
        try:
            _PROTOKOLL = Protokoll(journal_pfad(projekt, ".log"))
        except MESSFEHLER:
            pass            # ohne ableitbaren Ort bricht die Messung unten mit demselben Grund ab
    try:
        return _umbenennen(naht, projekt, nach, bekannt, ja_echt, schliessen, bestaetigt)
    finally:
        _PROTOKOLL = None


def _umbenennen(naht, projekt, nach, bekannt, ja_echt, schliessen, bestaetigt):
    def abbruch(grund):
        sag("ABBRUCH %s, nichts geaendert: %s" % (projekt, grund), sys.stderr)
        zeige_wege(projekt, nach, bekannt, schliessen, bestaetigt)
        return 2

    try:
        u = lies_umzug(projekt, nach, schliessen)
        if u.fertig:
            sag("%s: nichts zu tun, Grundkopie steht unter %s" % (projekt, u.ziel))
            return 0
        gruende, hinweise, trees = messe_umzug(naht, u, bekannt, schliessen)
        if u.steht == u.quelle:
            sag("%s: Grundkopie %s -> %s, %d Arbeitsbaeume" % (projekt, u.quelle, u.ziel, len(trees)))
        else:
            sag("%s: Grundkopie steht schon unter %s (vorher %s); offene Schritte werden nachgeholt"
                % (projekt, u.ziel, u.quelle))
        for hinweis in hinweise:
            sag("Hinweis: %s" % hinweis)
        if not ja_echt or gruende:          # sonst stehen die Handgriffe nach dem Lauf
            aussen_handgriffe(u)
    except MESSFEHLER as exc:
        return abbruch(exc)
    if gruende:
        for grund in gruende:
            sag("%s: Grund: %s" % (projekt, grund), sys.stderr)
        return abbruch("%d Bedingungen nicht erfuellt" % len(gruende))
    if not ja_echt:
        sag("VORSCHAU, nichts veraendert. Ausfuehren: %s"
            % befehl_umbenennen(projekt, nach, bekannt, schliessen, bestaetigt))
        return 0
    ergebnis = ziehe_grundkopie(naht, u, trees, bekannt, schliessen, bestaetigt)
    if ergebnis == 0:
        sag("%s: fertig, Grundkopie steht unter %s" % (projekt, u.ziel))
        aussen_handgriffe(u)
        sag("Hinweis: Eltern auf einem anderen Rechner fuehrt die lokale Orca-Liste nicht; diese Verweise von "
            "Hand setzen: orca worktree set --worktree <Eintrag> --parent-worktree <Eltern> "
            "--parent-environment <Rechner>")
    return ergebnis


def ticket_nummer(wert):
    if not wert.isdigit():
        raise argparse.ArgumentTypeError("Ticket-Nummer muss eine Zahl sein: %r" % wert)
    return wert


def main(argv=None, naht=None) -> int:
    ap = argparse.ArgumentParser(description="Umschalten, wo neue Ticket-Ordner entstehen, mit Rueckweg.")
    unter = ap.add_subparsers(dest="befehl", required=True)
    for name, hilfe, pflicht in (("plan", "Ist, Soll und Schritte (nur lesend)", False),
                                 ("pruefen", "Zustand je Projekt: Exit 0 alt/neu, 1 halb, 2 nicht messbar", False),
                                 ("umstellen", "neue Ordner am neuen Ort anlegen", True),
                                 ("zurueck", "neue Ordner wieder am alten Ort anlegen", True)):
        p = unter.add_parser(name, help=hilfe)
        p.add_argument("--projekt", choices=PROJEKTE, required=pflicht)
        if pflicht:
            p.add_argument("--ja-echt", action="store_true", help="wirklich schreiben; ohne: nur Vorschau")
    p = unter.add_parser("verschieben", help="ruhende, saubere Ticket-Ordner (Code und Papier) umziehen")
    p.add_argument("--ticket", nargs="+", action="extend", type=ticket_nummer, metavar="<nr>",
                   help="nur diese Tickets; ohne: alle Paare")
    p.add_argument("--nach", choices=("neu", "alt"), default="neu", help="Zielort (Vorgabe: neu)")
    p.add_argument("--ja-echt", action="store_true", help="wirklich verschieben; ohne: nur Vorschau")
    p = unter.add_parser("umbenennen", help="eine Grundkopie samt Git-Verweisen an den neuen Ort und zurueck")
    p.add_argument("--projekt", choices=PROJEKTE, required=True)
    p.add_argument("--nach", choices=("neu", "alt"), default="neu", help="Zielort (Vorgabe: neu)")
    p.add_argument("--bekannt", nargs="+", action="extend", default=[], metavar="<Pfad>",
                   help="bewusst so: Ordner unter den alten Daechern, die stehen bleiben, und Arbeitsbaeume, "
                        "die Orca nicht fuehrt (ihre Angaben gehen nicht mit)")
    p.add_argument("--ja-echt", action="store_true", help="wirklich umbenennen; ohne: nur Vorschau")
    p.add_argument("--orca-schliessen", action="store_true",
                   help="eine laufende Orca-App fuer das Umbenennen schliessen und wieder oeffnen (nur Windows)")
    p.add_argument("--abweichung-bestaetigt", nargs="+", action="extend", default=[], metavar="<Datei>",
                   help="nach einem Abbruch fehlende oder geschrumpfte unversionierte Dateien, genau wie gemeldet")
    a = ap.parse_args(argv)
    naht = Lokal(ot.Naht() if naht is None else naht)
    if a.befehl == "umbenennen":
        return umbenennen(naht, a.projekt, a.nach, a.bekannt, a.ja_echt, a.orca_schliessen,
                          [n.removeprefix("./") for n in a.abweichung_bestaetigt])
    if a.befehl == "verschieben":
        return verschieben(naht, a.ticket, a.nach, a.ja_echt)
    if a.befehl in ("umstellen", "zurueck"):
        return wirken(a.befehl, a.projekt, naht, a.ja_echt)
    projekte = PROJEKTE if a.projekt is None else (a.projekt,)
    return (plan if a.befehl == "plan" else pruefen)(projekte, naht)


if __name__ == "__main__":
    sys.exit(main())
