"""Umschalten, wo NEUE Ticket-Ordner eines Projekts entstehen, mit Rueckweg (W-KSBAU-6, B'8.2a), und
ruhende Ticket-Ordner verschieben (B'8.2b-V).

Laien-Ebene: Neue Ticket-Ordner sollen unter `<Ort>/<projekt>` entstehen. Dafuer muessen zwei Stellen
zusammenpassen: die Basis in Orca und der Schalter-Eintrag des Systems. `umstellen`/`zurueck` stellen
beide um und wieder zurueck. `verschieben` zieht bestehende, ruhende und saubere Ticket-Ordner (Code und
Papier) an den neuen Ort und zurueck. Nichts wird geloescht.

Technik: Der Zustand wird bei jedem Aufruf nur aus dem Befund abgeleitet (Orca-Basis und
`<Ort>/_betrieb/umzug/<projekt>.json`, fuer `verschieben` die `git worktree list` beider Repos); es gibt
kein Journal. Fuer `kalter-stern` zaehlt allein der Eintrag: Papier-Ordner legt `git worktree add` an, die
Orca-Basis des Repos bleibt unberuehrt. Wirkend nur mit `--ja-echt`.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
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

PROJEKTE = (wurzeln.CODE_ORDNERNAME, wurzeln.PAPIER_ORDNERNAME)
AUFRUF = "python scripts/ks_struktur_migration.py"
# Jeder AUSGEGEBENE Orca-Befehl zielt wie der ausgefuehrte auf den eigenen Rechner.
ORCA_LOKAL = ["--json", "--environment", "local"]
ORCA_LISTE = " ".join(["orca worktree list", *ORCA_LOKAL])
ORCA_HANDGRIFF = " ".join(["Antwort pruefen: orca project setups", *ORCA_LOKAL])


class Vorbedingung(Exception):
    """Lage nicht messbar oder Schritt nicht bestaetigt; `handgriff` sagt, was zu tun ist."""

    def __init__(self, grund, handgriff):
        super().__init__("%s | Handgriff: %s" % (grund, handgriff))


# Alles, was an den Systemgrenzen (Orts-Einstellung, Orca, Dateisystem) scheitern kann.
FEHLER = (Vorbedingung, wurzeln.WurzelFehler, ot.Abbruch, OSError)


def sag(text, datei=None):
    """Umlaute bleiben stehen (ausgegebene Befehle werden eingefuegt); ersetzt wird nur, was die Konsole
    nicht kennt."""
    datei = datei or sys.stdout
    kodierung = getattr(datei, "encoding", None) or "ascii"
    print(str(text).encode(kodierung, "backslashreplace").decode(kodierung), file=datei)


def befehl(name, projekt):
    return "%s %s --projekt %s --ja-echt" % (AUFRUF, name, projekt)


class Lokal:
    """Huelle um die Naht: jeder Orca-Aufruf (auch aus `orca_eintraege`) zielt auf den eigenen Rechner.
    Ohne das lenken ORCA_ENVIRONMENT/ORCA_PAIRING_CODE auf einen anderen, dessen Zeilen auch `local`
    heissen."""

    # Die Sitzungs-Lesungen der Naht, aber ueber `self.orca`, also ebenfalls nur am eigenen Rechner.
    sitzungen_im = ot.Naht.sitzungen_im
    sitzung_offen = ot.Naht.sitzung_offen

    def __init__(self, naht):
        self.naht = naht
        self.halter_prozesse = getattr(naht, "halter_prozesse", halter_prozesse)

    def orca(self, *args):
        return self.naht.orca(*args, "--environment", "local")

    def git(self, *args, **kw):
        return self.naht.git(*args, **kw)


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


def halter_prozesse(pfad, liste):
    """Treffer und Messfehler des Prozess-Teils; Aufrufer samt Eltern prueft `bed_eltern`."""
    befund = ot.HalterBefund()
    eigene = {os.getpid(), *(p.pid for p in liste.eltern())}
    ot.prozess_halter(Path(pfad), liste, eigene, befund)
    return befund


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


def lies_setup(naht):
    """(Setup-Id, Basis oder None) des einen lokalen Orca-Eintrags der Code-Grundkopie."""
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
                                      lokaler_pfad=code_klon())
        pfade = [ot.norm(e["path"]) for e in eintraege if e["hostId"] == "local"]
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
def schreib_eintrag(projekt, wert):
    pfad = eintrag_pfad(projekt)
    ordner = os.path.dirname(pfad)
    os.makedirs(ordner, exist_ok=True)
    griff, temp = tempfile.mkstemp(dir=ordner, prefix=projekt + ".", suffix=".tmp")
    try:
        with os.fdopen(griff, "w", encoding="utf-8") as fh:
            json.dump({"version": wurzeln.UMZUG_VERSION, "projekt": projekt, "neue_ordner": wert}, fh)
        os.replace(temp, pfad)
    finally:
        if os.path.exists(temp):        # nur nach Fehlschlag; eigene Temp-Datei
            os.remove(temp)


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


def bed_halter(naht, s, liste):
    befund = naht.halter_prozesse(s.ist, liste)
    gruende = ["Prozess haelt %s: %s (PID %s)" % (s.ist, name, pid) for pid, name in befund.treffer]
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
    """Kein laufender oder auf Antwort wartender Graph-Lauf, Quittungen in beiden Ordnern."""
    import graph_starter as gs

    welle, gruende, vorher = "ticket-%s" % nr, [], gs._LAUF_DIR
    try:
        for s in seiten:
            ordner = str(wurzeln.runtime_pfad(s.ist, "graph_laeufe"))
            if not wurzeln.ordner_steht(ordner):
                continue
            sets = set()
            for name in os.listdir(ordner):
                if name.startswith(welle + "__") and name.endswith(".json") and not name.endswith(".env.json"):
                    with open(os.path.join(ordner, name), encoding="utf-8") as fh:
                        daten = json.load(fh)
                    if not isinstance(daten, dict):
                        raise ValueError("Quittung %s ist kein Objekt" % name)
                    sets.add(daten.get("set_id"))
            gs._LAUF_DIR = ordner
            for set_id in sets:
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


def lies_orca(naht):
    """Nur die Eintraege dieses Rechners (ein anderer kann denselben Pfad fuehren). Ortsbeleg ist die
    Code-Grundkopie: einen gerade verschobenen Ordner fuehrt Orca erst mit Verzug."""
    eintraege = ot.orca_eintraege(naht, "Orca-Liste unvollstaendig", lokaler_pfad=code_klon())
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


def prozess_gruende(naht, s, liste):
    try:
        return bed_halter(naht, s, liste) + bed_eltern(s, liste)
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


def set_aufruf(pfad, schalter):
    return ["worktree", "set", "--worktree", "path:" + pfad, *schalter]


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
    a = ap.parse_args(argv)
    naht = Lokal(ot.Naht() if naht is None else naht)
    if a.befehl == "verschieben":
        return verschieben(naht, a.ticket, a.nach, a.ja_echt)
    if a.befehl in ("umstellen", "zurueck"):
        return wirken(a.befehl, a.projekt, naht, a.ja_echt)
    projekte = PROJEKTE if a.projekt is None else (a.projekt,)
    return (plan if a.befehl == "plan" else pruefen)(projekte, naht)


if __name__ == "__main__":
    sys.exit(main())
