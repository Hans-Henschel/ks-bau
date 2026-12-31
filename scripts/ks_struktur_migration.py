"""Umschalten, wo NEUE Ticket-Ordner eines Projekts entstehen, mit Rueckweg (W-KSBAU-6, B'8.2a).

Laien-Ebene: Neue Ticket-Ordner sollen unter `<Ort>/<projekt>` entstehen. Dafuer muessen zwei Stellen
zusammenpassen: die Basis in Orca und der Schalter-Eintrag des Systems. Dieses Skript stellt beide um
und wieder zurueck. Bestehende Ordner werden nicht verschoben und nichts wird geloescht.

Technik: Der Zustand je Projekt wird bei jedem Aufruf nur aus dem Befund abgeleitet (Orca-Basis und
`<Ort>/_betrieb/umzug/<projekt>.json`); es gibt kein Journal. Fuer `kalter-stern` zaehlt allein der
Eintrag: Papier-Ordner legt `git worktree add` an, die Orca-Basis des Repos bleibt unberuehrt.
Wirkend nur mit `--ja-echt`.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from dataclasses import dataclass
from types import SimpleNamespace

_SKRIPTE = os.path.dirname(os.path.abspath(__file__))
if _SKRIPTE not in sys.path:
    sys.path.insert(0, _SKRIPTE)

import orca_ticket as ot  # noqa: E402
import ticket_sitzung as ts  # noqa: E402
import wurzeln  # noqa: E402

PROJEKTE = (wurzeln.CODE_ORDNERNAME, wurzeln.PAPIER_ORDNERNAME)
AUFRUF = "python scripts/ks_struktur_migration.py"
ORCA_HANDGRIFF = "Antwort pruefen: orca project setups --json"


class Vorbedingung(Exception):
    """Lage nicht messbar oder Schritt nicht bestaetigt; `handgriff` sagt, was zu tun ist."""

    def __init__(self, grund, handgriff):
        super().__init__("%s | Handgriff: %s" % (grund, handgriff))


# Alles, was an den Systemgrenzen (Orts-Einstellung, Orca, Dateisystem) scheitern kann.
FEHLER = (Vorbedingung, wurzeln.WurzelFehler, ot.Abbruch, OSError)


def sag(text, datei=None):
    print(str(text).encode("ascii", "backslashreplace").decode("ascii"), file=datei or sys.stdout)


def befehl(name, projekt):
    return "%s %s --projekt %s --ja-echt" % (AUFRUF, name, projekt)


class Lokal:
    """Huelle um die Naht: jeder Orca-Aufruf (auch aus `orca_eintraege`) zielt auf den eigenen Rechner.
    Ohne das lenken ORCA_ENVIRONMENT/ORCA_PAIRING_CODE auf einen anderen, dessen Zeilen auch `local`
    heissen."""

    def __init__(self, naht):
        self.naht = naht

    def orca(self, *args):
        return self.naht.orca(*args, "--environment", "local")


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
                           "Antwort pruefen: orca worktree list --json") from exc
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
    a = ap.parse_args(argv)
    naht = Lokal(ot.Naht() if naht is None else naht)
    if a.befehl in ("umstellen", "zurueck"):
        return wirken(a.befehl, a.projekt, naht, a.ja_echt)
    projekte = PROJEKTE if a.projekt is None else (a.projekt,)
    return (plan if a.befehl == "plan" else pruefen)(projekte, naht)


if __name__ == "__main__":
    sys.exit(main())
