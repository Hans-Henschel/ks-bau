#!/usr/bin/env python3
"""SYS-WORKER-01 #5849 (E1) - die geplanten Aufgaben dieses Rechners auf diese Werkzeug-Kopie umstellen.

Ohne Schalter oder mit `--pruefen`: Trockenlauf, aendert nichts. `--ausfuehren` stellt um,
`--zurueck` spielt die gesicherten Aufgaben wieder ein (beides im Administrator-Fenster: die
S4U-Aufgaben darf das eigene Konto sonst nur lesen). Geaendert wird nur der Skript-Pfad in den
Argumenten; Ausloeser, Konto und Arbeitsordner bleiben. Alle Zugriffe nach aussen stehen in
`Aussen` (Test-Naht). Exit 0 fertig bzw. bereit, 1 abgebrochen.
"""
import argparse
import ntpath
import os
from pathlib import Path
import re
import sys

_SKRIPTE = Path(__file__).resolve().parent
if str(_SKRIPTE) not in sys.path:
    sys.path.insert(0, str(_SKRIPTE))
import ablage_zustand  # noqa: E402
import herzschlag_umstellen as hu  # noqa: E402
import wurzeln  # noqa: E402
from herzschlag_umstellen import ABBRUECHE, UmstellFehler  # noqa: E402

# Bauplan #5849 d: die fuenf Aufgaben; eine fehlende liegt auf einem anderen Rechner.
AUFGABEN = ("KS-Modell-Hinweise", "KS_set_phase", "KS_lastwaechter", "KS_wartezeit", "KS_kurzlebig")
# Dauerlaeufer: Aufgabe -> (Skriptname bisher, Skriptname in der Kopie). Sie werden beendet,
# neu angelegt, gestartet und gezaehlt.
DAUERLAEUFER = {"KS_lastwaechter": ("lastwaechter.py", "lastwaechter.py"),
                "KS_kurzlebig": ("startmessung.py", "kurzlebig_messen.py")}
# Ordner der Sicherungen in der lokalen Ablage; dort liegt der Rueckweg.
SICHERUNG_ORDNER = "aufgaben_umstellung"
# 30 s | wie herzschlag_umstellen.PROZESS_ENDE_S (BAUCH) | danach Abbruch ohne zweiten Start.
PROZESS_ENDE_S = hu.PROZESS_ENDE_S
# 60 s | eigene Wahl (BAUCH): Python startet in Sekunden | danach Abbruch und Rueckweg.
START_S = 60
# 5 s | wie herzschlag_umstellen.TAKT_S | hoechstens 5 s Verzug je Warteschritt.
TAKT_S = hu.TAKT_S

_SKRIPT = re.compile(r'"[^"]*\.py"|(?<![^\s])[^\s"]+\.py(?![^\s])', re.IGNORECASE)
_SCHALTER = ("-B", "-u", "-O", "-OO", "-I", "-E", "-s", "-S")


class Aussen(hu.Aussen):
    """Wie beim Herzschlag, dazu Zustand und Schreibrecht je Aufgabe."""

    def aufgabe_laeuft(self, name):
        aus = self._powershell(
            "$ErrorActionPreference='Stop'; 'STAND:' + [string](Get-ScheduledTask "
            "-TaskName '%s').State" % name)
        treffer = re.search(r"STAND:(\w+)", aus)
        if not treffer:
            raise UmstellFehler("Zustand der Aufgabe %s nicht lesbar" % name)
        return treffer.group(1) == "Running"

    def darf_aendern(self, name):
        """Oeffnet die Aufgaben-Datei zum Schreiben, ohne etwas zu schreiben."""
        pfad = os.path.join(os.environ["SystemRoot"], "System32", "Tasks", name)
        try:
            with open(pfad, "r+b"):
                return True
        except PermissionError:
            return False


def _absolut(skript, ordner):
    return skript if ntpath.isabs(skript) else ntpath.join(ordner, skript)


def _aktion(xml):
    """(Baum, Argumente, Arbeitsordner, Fundstelle des Skripts in den Argumenten)."""
    baum = hu._baum(xml)
    aktionen = hu._aktionen(baum)
    if len(aktionen) != 1:
        raise UmstellFehler("erwartet ist genau eine Aktion, gefunden %d" % len(aktionen))
    _, argumente, ordner = aktionen[0]
    treffer = _SKRIPT.search(argumente)
    if not treffer:
        raise UmstellFehler("die Argumente nennen kein Python-Skript: %s" % argumente)
    return baum, argumente, ordner, treffer


def _start_von(xml):
    """(absoluter Skript-Pfad, Argumente hinter dem Skript)."""
    _, argumente, ordner, treffer = _aktion(xml)
    rest = [os.path.expandvars(t) for t in hu._zerlegen(argumente[treffer.end():])]
    return _absolut(os.path.expandvars(treffer.group().strip('"')), ordner), rest


def _umgestellt(name, xml, klon):
    """(neues XML, neuer Skript-Pfad) oder (None, Pfad), wenn die Aufgabe schon dorthin zeigt."""
    baum, argumente, _, treffer = _aktion(xml)
    alt = treffer.group().strip('"')
    datei = ntpath.basename(alt)
    if name in DAUERLAEUFER:
        bisher, kuenftig = DAUERLAEUFER[name]
        if datei.lower() not in (bisher, kuenftig):
            raise UmstellFehler("unerwartetes Skript %s (erwartet %s)" % (datei, bisher))
        datei = kuenftig
    neu = str(Path(klon) / "scripts" / datei)
    if hu._gleich(alt, neu):
        return None, neu
    ersatz = '"%s"' % neu if treffer.group().startswith('"') or " " in neu else neu
    feld = baum.find("{%s}Actions/{%s}Exec/{%s}Arguments" % (hu.NS, hu.NS, hu.NS))
    feld.text = argumente[:treffer.start()] + ersatz + argumente[treffer.end():]
    return hu._als_text(baum), neu


def _skript_im_prozess(befehl, namen, rest):
    """Skript-Pfad, wenn die Befehlszeile genau diesen Dauerlaeufer startet, sonst None."""
    teile = hu._zerlegen(befehl)
    if not teile or not ntpath.basename(teile[0]).lower().startswith("python"):
        return None
    index = 1
    while index < len(teile) and teile[index] in _SCHALTER:
        index += 1
    if (index >= len(teile) or ntpath.basename(teile[index]).lower() not in namen
            or teile[index + 1:] != rest):
        return None
    return teile[index]


class Umstellung:
    def __init__(self, aussen, klon):
        self.a = aussen
        self.klon = Path(klon)
        self.ordner = Path(ablage_zustand.ordner()) / SICHERUNG_ORDNER

    # --- Aufgaben ---

    def _sch(self, *argumente):
        rc, aus, fehl = self.a.schtasks(*argumente)
        if rc != 0:
            raise UmstellFehler("schtasks %s abgelehnt: %s"
                                % (argumente[0], fehl[:300] or "Exit %d" % rc))
        return aus

    def vorhandene(self):
        """{Name: XML}. Eine gescheiterte Abfrage heisst nie 'keine Aufgabe'."""
        liste = self._sch("/query", "/fo", "csv", "/nh").decode("latin-1")
        return {name: hu._dekodieren(self._sch("/query", "/tn", name, "/xml"))
                for name in AUFGABEN if '"\\%s"' % name in liste}

    def _sicherung(self, name):
        return self.ordner / ("%s.xml" % name)

    def _schreibe_xml(self, pfad, text):
        pfad.parent.mkdir(parents=True, exist_ok=True)
        pfad.write_bytes(text.encode("utf-16"))
        if pfad.read_bytes().decode("utf-16") != text:
            raise UmstellFehler("%s stimmt beim Ruecklesen nicht" % pfad)

    def sichern(self, name, xml):
        ziel = self._sicherung(name)
        if ziel.exists():
            if ziel.read_bytes().decode("utf-16") == xml:
                return
            stempel = self.a.jetzt().strftime("%Y%m%dT%H%M%S_%f")
            alt = ziel.with_name("%s_%s.xml" % (name, stempel))
            os.replace(ziel, alt)
            print("Hinweis: %s wurde geaendert; die bisherige Sicherung liegt unter %s." % (name, alt))
        self._schreibe_xml(ziel, xml)

    def _anlegen(self, name, xml):
        pfad = self.ordner / "aufgabe_neu.xml"
        self._schreibe_xml(pfad, xml)
        self._sch("/create", "/tn", name, "/xml", str(pfad), "/f")
        ist = hu._baum(hu._dekodieren(self._sch("/query", "/tn", name, "/xml")))
        soll = hu._baum(xml)
        if hu._aktionen(ist) != hu._aktionen(soll) or hu._aktiv(ist) != hu._aktiv(soll):
            raise UmstellFehler("die zurueckgelesene Aufgabe %s stimmt nicht mit der geschriebenen" % name)

    # --- Dauerlaeufer ---

    def _prozesse(self, namen, rest):
        """[(PID, Startzeit, Skript)] dieses Dauerlaeufers."""
        liste, _ = self.a.prozesse()
        treffer = []
        for pid, start, befehl in liste:
            skript = _skript_im_prozess(befehl, namen, rest)
            if skript:
                treffer.append((pid, start, skript))
        return treffer

    def beenden(self, name, namen, rest):
        """Beendet den Dauerlaeufer und belegt das Ende; sonst UmstellFehler."""
        rc, _, fehl = self.a.schtasks("/end", "/tn", name)
        if rc != 0:
            print("Hinweis: schtasks /end %s: %s" % (name, fehl[:300] or "Exit %d" % rc))
        for pid, start, _ in self._prozesse(namen, rest):
            self.a.beenden(pid, start)
        frist = self.a.uhr() + PROZESS_ENDE_S
        while True:
            offen = self._prozesse(namen, rest)
            if not offen and not self.a.aufgabe_laeuft(name):
                return
            if self.a.uhr() >= frist:
                raise UmstellFehler("%s endet nach %d s nicht (PID %s); kein zweiter Start"
                                    % (name, PROZESS_ENDE_S,
                                       ", ".join(str(z[0]) for z in offen) or "unbekannt"))
            self.a.schlaf(TAKT_S)

    def starten(self, name, namen, rest, soll, ordner):
        """Startet und verlangt genau einen Prozess aus `soll`, auch einen Takt spaeter."""
        self._sch("/run", "/tn", name)
        frist = self.a.uhr() + START_S
        gesehen = False
        while True:
            treffer = self._prozesse(namen, rest)
            if len(treffer) > 1:
                raise UmstellFehler("%s laeuft %d-mal" % (name, len(treffer)))
            richtig = bool(treffer) and hu._gleich(
                self.a.aufgeloest(_absolut(treffer[0][2], ordner)), self.a.aufgeloest(soll))
            if richtig and gesehen:
                return
            gesehen = richtig
            if not richtig and self.a.uhr() >= frist:
                raise UmstellFehler("%s: nach %d s laeuft nicht genau ein Prozess aus %s"
                                    % (name, START_S, soll))
            self.a.schlaf(TAKT_S)

    # --- Wechsel einer Aufgabe ---

    def wechseln(self, name, vorher, neu):
        """Von XML `vorher` nach XML `neu`. Scheitert etwas, wird `vorher` wieder eingespielt."""
        dauer = name in DAUERLAEUFER
        lief = angelegt = False
        if dauer:
            alt_skript, alt_rest = _start_von(vorher)
            neu_skript, neu_rest = _start_von(neu)
            namen = {ntpath.basename(p).lower() for p in (alt_skript, neu_skript)}
            ordner = hu._aktionen(hu._baum(neu))[0][2]
            lief = self.a.aufgabe_laeuft(name) or bool(self._prozesse(namen, alt_rest))
            # Scheitert das Beenden, ist noch nichts geschrieben: Abbruch ohne Rueckweg-Schritte.
            try:
                self.beenden(name, namen, alt_rest)
            except ABBRUECHE as exc:
                raise UmstellFehler("%s: %s\nDie Aufgabe ist unveraendert. Laeuft sie nicht mehr: "
                                    "schtasks /run /tn %s" % (name, hu._grund(exc), name)) from exc
        try:
            angelegt = True
            self._anlegen(name, neu)
            if dauer and hu._aktiv(hu._baum(neu)):
                self.starten(name, namen, neu_rest, neu_skript, ordner)
        except ABBRUECHE as exc:
            rest = ""
            if angelegt:
                try:
                    if dauer:
                        self.beenden(name, namen, neu_rest)
                    self._anlegen(name, vorher)
                    if dauer and lief:
                        self.starten(name, namen, alt_rest, alt_skript,
                                     hu._aktionen(hu._baum(vorher))[0][2])
                    rest = "%s ist wieder wie vorher." % name
                except ABBRUECHE as fehler:
                    rest = ("ACHTUNG: %s ist nicht sicher wie vorher (%s). Von Hand als "
                            "Administrator pruefen; Sicherung: %s"
                            % (name, hu._grund(fehler), self._sicherung(name)))
            raise UmstellFehler("%s: %s\n%s" % (name, hu._grund(exc), rest)) from exc

    # --- Befehle ---

    def _rechte(self, namen):
        return ["keine Schreibrechte auf %s (Administrator-Fenster noetig)" % n
                for n in namen if not self.a.darf_aendern(n)]

    def plan(self):
        """([(Name, vorher, neu)], [Gruende gegen die Umstellung]) - aendert nichts."""
        gruende, plan = [], []
        try:
            if not wurzeln.ist_werkzeug_klon(self.klon, self.a.git):
                gruende.append("%s ist kein Werkzeug-Klon (%s)"
                               % (self.klon, "/".join(wurzeln.KLON_PAAR)))
        except wurzeln.WurzelFehler as exc:
            gruende.append(str(exc))
        if not (self.a.dauerhaft("KS_SYSTEM_ORT") or "").strip():
            gruende.append("KS_SYSTEM_ORT ist weder Benutzer- noch Rechner-Variable")
        vorhanden = self.vorhandene()
        for name in AUFGABEN:
            if name not in vorhanden:
                print("%s: auf diesem Rechner nicht vorhanden" % name)
                continue
            try:
                neu, skript = _umgestellt(name, vorhanden[name], self.klon)
                if neu is None:
                    print("%s: schon umgestellt" % name)
                    continue
                print("%s: %s -> %s" % (name, _start_von(vorhanden[name])[0], skript))
                if not self.a.datei_da(skript):
                    gruende.append("%s: in der Kopie fehlt %s" % (name, skript))
                plan.append((name, vorhanden[name], neu))
            except ABBRUECHE as exc:
                gruende.append("%s: %s" % (name, hu._grund(exc)))
        gruende += self._rechte([p[0] for p in plan])
        return plan, gruende

    def pruefen(self):
        print("Werkzeug-Kopie: %s" % self.klon)
        _, gruende = self.plan()
        for grund in gruende:
            print("Hindernis: %s" % grund)
        print("Ergebnis: nichts geaendert; %s." % ("so wuerde der Befehl abbrechen" if gruende
                                                   else "bereit zum Umstellen"))
        print("Im Administrator-Fenster (PowerShell) eingeben:")
        print('python "%s" --ausfuehren' % (self.klon / "scripts" / "aufgaben_umstellen.py"))
        return 1 if gruende else 0

    def _ausfuehren(self, plan):
        fertig = []
        for name, vorher, neu in plan:
            try:
                self.wechseln(name, vorher, neu)
            except UmstellFehler as exc:
                raise UmstellFehler("%s\nSchon gewechselt: %s" % (exc, ", ".join(fertig) or "keine")) from exc
            fertig.append(name)
            print("%s: fertig" % name)
        print("Ergebnis: %d Aufgabe(n) gewechselt." % len(fertig))
        return 0

    def umstellen(self):
        plan, gruende = self.plan()
        if gruende:
            raise UmstellFehler("; ".join(gruende))
        for name, vorher, _ in plan:
            self.sichern(name, vorher)
        return self._ausfuehren(plan)

    def zurueck(self):
        vorhanden = self.vorhandene()
        plan, gruende, gesichert = [], [], 0
        for name in AUFGABEN:
            if not self._sicherung(name).exists():
                continue
            gesichert += 1
            alt = self._sicherung(name).read_bytes().decode("utf-16")
            jetzt = vorhanden.get(name)
            if jetzt is None:
                gruende.append("%s fehlt; Sicherung: %s" % (name, self._sicherung(name)))
            elif hu._definition(hu._baum(jetzt)) == hu._definition(hu._baum(alt)):
                print("%s: schon wie gesichert" % name)
            else:
                skript = _start_von(alt)[0]
                if not self.a.datei_da(self.a.aufgeloest(skript)):
                    gruende.append("%s: das alte Skript fehlt: %s" % (name, skript))
                plan.append((name, jetzt, alt))
        if not gesichert:
            gruende.append("es gibt keine Sicherung; nichts zurueckzustellen")
        gruende += self._rechte([p[0] for p in plan])
        if gruende:
            raise UmstellFehler("; ".join(gruende))
        return self._ausfuehren(plan)


def main(argv=None, *, aussen=None, klon=None):
    parser = argparse.ArgumentParser(description=__doc__)
    wahl = parser.add_mutually_exclusive_group()
    wahl.add_argument("--pruefen", action="store_true", help="Trockenlauf (Vorgabe), aendert nichts")
    wahl.add_argument("--ausfuehren", action="store_true", help="umstellen")
    wahl.add_argument("--zurueck", action="store_true", help="gesicherte Aufgaben wieder einspielen")
    args = parser.parse_args(argv)
    lauf = Umstellung(Aussen() if aussen is None else aussen,
                      _SKRIPTE.parent if klon is None else klon)
    try:
        if args.zurueck:
            return lauf.zurueck()
        return lauf.umstellen() if args.ausfuehren else lauf.pruefen()
    except ABBRUECHE as exc:
        print("ABBRUCH: %s" % hu._grund(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
