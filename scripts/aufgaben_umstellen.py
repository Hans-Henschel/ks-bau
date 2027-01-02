#!/usr/bin/env python3
"""SYS-WORKER-01 #5849 (E1) - die geplanten Aufgaben dieses Rechners auf diese Werkzeug-Kopie umstellen.

Ohne Schalter oder mit `--pruefen`: Trockenlauf, aendert nichts. `--ausfuehren` stellt um,
`--zurueck` spielt die gesicherten Aufgaben wieder ein (beides im Administrator-Fenster: die
S4U-Aufgaben darf das eigene Konto sonst nur lesen). Geaendert werden der Skript-Pfad in den
Argumenten und ein Arbeitsordner unter einem alten Ort (vom Hauptordner zum jetzigen Hauptordner, von der
Werkzeug-Kopie zur jetzigen Kopie); Ausloeser und Konto bleiben. Alle Zugriffe nach aussen stehen in
`Aussen` (Test-Naht). Exit 0 fertig bzw. bereit, 1 abgebrochen.
"""
import argparse
import functools
import itertools
import ntpath
import os
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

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
# 5 Abfragen | ⚠ BAUCH: hoechstens 20 s Warten | danach gelten die zuletzt unlesbaren als
# unlesbar; der Befehl bricht dann eher ab, als einen lebenden Dauerlaeufer zu uebersehen.
ABFRAGEN_HOECHSTENS = 5

_SKRIPT = re.compile(r'"[^"]*\.py"|(?<![^\s])[^\s"]+\.py(?![^\s])', re.IGNORECASE)
_SCHALTER = ("-B", "-u", "-O", "-OO", "-I", "-E", "-s", "-S")
# Diagnose-Modi des Lastwaechters (genau ein Argument nach dem Skript); sie sind kein Dauerlauf.
DIAGNOSE_MODI = {"status", "lauf"}
# Python-Lauf, der einen Dauerlaeufer nennt, aber nicht eindeutig als dieser Lauf lesbar ist.
UNKLAR = object()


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

    def ordner_da(self, pfad):
        return os.path.isdir(pfad)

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


def _neuer_arbeitsordner(ordner, klon):
    """Wohin ein Arbeitsordner unter einem alten Ort zieht: vom Hauptordner zum jetzigen Hauptordner (dort fragt
    `gh` sein Repo ab), von der Werkzeug-Kopie nach `klon`. None: er bleibt."""
    if not ordner or not wurzeln.nennt_grundkopie(os.path.expandvars(ordner)):
        return None
    try:
        orte = wurzeln.grundkopien(klone=True)
    except wurzeln.WurzelFehler as exc:
        raise UmstellFehler(str(exc)) from exc
    haupt = orte.hauptordner
    if _unter(ordner, (haupt, str(klon))) is not None:
        return None
    for quellen, ziel in ((orte.haupt_orte, haupt), (orte.kopie_orte, klon)):
        rest = _unter(ordner, quellen)
        if rest is not None:
            return str(Path(ziel) / rest)
    return None


def _unter(ordner, orte):
    """Rest von `ordner` hinter dem ersten Ort, unter dem er liegt ("" = der Ort selbst), sonst None."""
    pfad = ntpath.normpath(os.path.expandvars(ordner.strip('"'))) if ordner else ""
    for ort in orte:
        wurzel = ntpath.normpath(ort)
        if ntpath.normcase(pfad + "\\").startswith(ntpath.normcase(wurzel + "\\")):
            return pfad[len(wurzel) + 1:]
    return None


def _arbeitsordner(baum):
    return baum.find("{%s}Actions/{%s}Exec/{%s}WorkingDirectory" % (hu.NS, hu.NS, hu.NS))


def _umgestellt(name, xml, klon):
    """(neues XML, neuer Skript-Pfad) oder (None, Pfad), wenn Skript und Arbeitsordner schon passen."""
    baum, argumente, _, treffer = _aktion(xml)
    alt = treffer.group().strip('"')
    datei = ntpath.basename(alt)
    if name in DAUERLAEUFER:
        bisher, kuenftig = DAUERLAEUFER[name]
        if datei.lower() not in (bisher, kuenftig):
            raise UmstellFehler("unerwartetes Skript %s (erwartet %s)" % (datei, bisher))
        datei = kuenftig
    neu = str(Path(klon) / "scripts" / datei)
    arbeit = _arbeitsordner(baum)
    ordner = None if arbeit is None else _neuer_arbeitsordner(arbeit.text, klon)
    skript_passt = hu._gleich(alt, neu)
    if skript_passt and ordner is None:
        return None, neu
    if ordner is not None:
        arbeit.text = ordner
    if not skript_passt:
        ersatz = '"%s"' % neu if treffer.group().startswith('"') or " " in neu else neu
        feld = baum.find("{%s}Actions/{%s}Exec/{%s}Arguments" % (hu.NS, hu.NS, hu.NS))
        feld.text = argumente[:treffer.start()] + ersatz + argumente[treffer.end():]
    return hu._als_text(baum), neu


def _erstes_skript(teile):
    """(Stelle des ersten Skript-Arguments, unbekannter Schalter davor) oder None bei `-c`,
    `-m` und `-` (dann ist alles Weitere nur Argument)."""
    index, fremd = 1, False
    while index < len(teile) and teile[index].startswith("-"):
        schalter = teile[index]
        index += 1
        if schalter in _SCHALTER:
            continue
        fremd = True
        if schalter == "-":
            return None
        if schalter.startswith("--"):
            index += schalter == "--check-hash-based-pycs"  # mit eigenem Wert
            continue
        for stelle, zeichen in enumerate(schalter[1:], 1):
            if zeichen in "cm":
                return None
            if zeichen in "XW":  # der Wert haengt an oder ist das naechste Teil
                index += stelle == len(schalter) - 1
                break
    return (index, fremd) if index < len(teile) else None


# Oberste Elemente der Aufgabe, wie sie eine Abweichung nennt; alles andere ist "Sonstiges".
BEREICHE = {"Triggers": "Ausloeser", "Settings": "Einstellungen", "Principals": "Konto",
            "Actions": "Aktion"}


def _abweichungen(name, jetzt, gesichert, klon):
    """Bereiche, in denen sich `jetzt` ausser Skript-Pfad und Ein/Aus von `gesichert` unterscheidet. Beim
    Arbeitsordner zaehlt auch der Wert nicht, den der Umsteller aus der Sicherung macht. Ist die Ortsregel nicht
    bestimmbar, zaehlt allein der gesicherte: der Rueckweg haengt nicht an ihr."""
    try:
        umgestellt = _umgestellt(name, gesichert, klon)[0] or gesichert
    except UmstellFehler as exc:
        if not isinstance(exc.__cause__, wurzeln.WurzelFehler):
            raise
        umgestellt = gesichert
    erlaubt = {feld.text for feld in map(_arbeitsordner, map(hu._baum, (gesichert, umgestellt)))
               if feld is not None}

    def teile(xml):
        baum = hu._baum(xml)
        hu._setze_aktiv(baum, True)
        for feld in baum.iterfind(f"{{{hu.NS}}}Actions/{{{hu.NS}}}Exec/{{{hu.NS}}}Arguments"):
            feld.text = _SKRIPT.sub("SKRIPT", feld.text or "", count=1)
        arbeit = _arbeitsordner(baum)
        if arbeit is not None and arbeit.text in erlaubt:
            arbeit.text = "ARBEITSORDNER"
        ergebnis = {}
        for kind in baum:
            bereich = BEREICHE.get(kind.tag.rsplit("}", 1)[-1], "Sonstiges")
            ergebnis[bereich] = ergebnis.get(bereich, "") + ET.canonicalize(
                ET.tostring(kind, encoding="unicode"), strip_text=True)
        return ergebnis

    a, b = teile(jetzt), teile(gesichert)
    return sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))


def _skript_im_prozess(befehl, namen, rest):
    """Skript-Pfad, wenn die Befehlszeile genau diesen Dauerlaeufer startet; UNKLAR, wenn ihr
    erstes Skript seinen Namen traegt, Schalter oder Argumente aber abweichen; sonst None."""
    teile = hu._zerlegen(befehl)
    if not teile or not ntpath.basename(teile[0]).lower().startswith("python"):
        return None
    fund = _erstes_skript(teile)
    if fund is None:
        return None
    index, fremd = fund
    datei = ntpath.basename(teile[index]).lower()
    if datei not in namen:
        return None
    # Diagnose-Aufrufe des Lastwaechters sind kein Dauerlauf.
    if datei == "lastwaechter.py" and len(teile[index + 1:]) == 1 and teile[index + 1] in DIAGNOSE_MODI:
        return None
    return UNKLAR if fremd or teile[index + 1:] != rest else teile[index]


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

    def _jetzt_sichern(self, name, xml):
        """Legt die jetzige Fassung neben die Sicherung; ueberschreibt nie. Gibt den Pfad."""
        stempel = self.a.jetzt().strftime("%Y%m%dT%H%M%S_%f")
        for nummer in itertools.count(1):
            pfad = self.ordner / f"{name}_vor_rueckweg_{stempel}_{nummer:03d}.xml"
            try:
                with open(pfad, "xb") as datei:
                    datei.write(xml.encode("utf-16"))
            except FileExistsError:
                continue
            if pfad.read_bytes().decode("utf-16") != xml:
                raise UmstellFehler(f"{pfad} stimmt beim Ruecklesen nicht")
            return pfad

    def _nenne_abweichungen(self, vorhanden):
        """Trockenlauf: was `--zurueck` ueberschreiben wuerde (er sichert es vorher)."""
        for name in AUFGABEN:
            if name not in vorhanden or not self._sicherung(name).exists():
                continue
            try:
                bereiche = _abweichungen(name, vorhanden[name],
                                         self._sicherung(name).read_bytes().decode("utf-16"), self.klon)
            except ABBRUECHE as exc:
                print(f"Hinweis: Sicherung von {name} nicht vergleichbar: {hu._grund(exc)}")
                continue
            if bereiche:
                print(f"Hinweis: {name} weicht von der Sicherung ab ({', '.join(bereiche)}); "
                      "--zurueck sichert die jetzige Fassung vorher.")

    def _anlegen(self, name, xml):
        pfad = self.ordner / "aufgabe_neu.xml"
        self._schreibe_xml(pfad, xml)
        self._sch("/create", "/tn", name, "/xml", str(pfad), "/f")
        ist = hu._baum(hu._dekodieren(self._sch("/query", "/tn", name, "/xml")))
        soll = hu._baum(xml)
        if hu._aktionen(ist) != hu._aktionen(soll) or hu._aktiv(ist) != hu._aktiv(soll):
            raise UmstellFehler("die zurueckgelesene Aufgabe %s stimmt nicht mit der geschriebenen" % name)

    def _ist_noch(self, name, xml):
        """Steht die Aufgabe nachweislich auf `xml`? Nicht lesbar heisst nein: dann wird wie
        bei einer Abweichung geschrieben; der Ausloeser steht schon in der Meldung."""
        try:
            jetzt = hu._baum(hu._dekodieren(self._sch("/query", "/tn", name, "/xml")))
        except ABBRUECHE:
            return False
        soll = hu._baum(xml)
        return hu._definition(jetzt) == hu._definition(soll) and hu._aktiv(jetzt) == hu._aktiv(soll)

    # --- Dauerlaeufer ---

    def _liste(self):
        """(Prozessliste, unlesbare PIDs). Gefragt wird erneut, bis jede unlesbare PID es zweimal
        hintereinander ist (ein startender oder endender Prozess hat kurz keine Befehlszeile,
        gemessen 2026-12-30). Keine wird verworfen: hoechstens ABFRAGEN_HOECHSTENS Abfragen,
        danach zaehlen alle zuletzt unlesbaren."""
        liste, unlesbar = self.a.prozesse()
        vorher, abfragen = set(), 1
        while set(unlesbar) - vorher and abfragen < ABFRAGEN_HOECHSTENS:
            vorher = set(unlesbar)
            self.a.schlaf(TAKT_S)
            liste, unlesbar = self.a.prozesse()
            abfragen += 1
        return liste, unlesbar

    def _prozesse(self, namen, rest, aufnahme=None):
        """([(PID, Startzeit, Skript)] dieses Dauerlaeufers, [unlesbare oder unklare Python-PIDs]).

        Hinter einer unlesbaren PID kann der Dauerlaeufer stecken: solange eine da ist,
        sind weder Ende noch Anzahl belegt. Ohne `aufnahme` wird frisch gefragt (Pflicht nach
        jedem Ende und Start); der Plan reicht seine eine gemeinsame Aufnahme herein.
        """
        liste, unlesbar = (aufnahme or self._liste)()
        treffer, unklar = [], []
        for pid, start, befehl in liste:
            skript = _skript_im_prozess(befehl, namen, rest)
            if skript is UNKLAR:
                unklar.append(pid)
            elif skript:
                treffer.append((pid, start, skript))
        return treffer, unlesbar + unklar

    def _unlesbar(self, namen, vorhanden, aufnahme):
        """Hindernis vor der ersten Aenderung, wenn ein Dauerlaeufer betroffen ist."""
        betroffen = [n for n in namen if n in DAUERLAEUFER]
        offen = {}  # Aufgabe -> PIDs, hinter denen ihr Dauerlaeufer stecken kann
        for name in betroffen:
            pids = self._prozesse(set(DAUERLAEUFER[name]), _start_von(vorhanden[name])[1], aufnahme)[1]
            if pids:
                offen[name] = pids
        if not offen:
            return []
        pids = list(dict.fromkeys(p for liste in offen.values() for p in liste))
        return [f"{len(pids)} Python-Prozess(e) nicht lesbar oder nicht eindeutig (PID "
                f"{', '.join(map(str, pids))}; Befehlszeile fehlt, unbekannter Schalter oder andere "
                f"Argumente); ob {' bzw. '.join(offen)} laeuft, ist nicht feststellbar"]

    def _laeufe(self, name, xml, fehlt, mehrfach, aufnahme):
        """Fuer eine Aufgabe, die nicht gewechselt wird: ein aktivierter Dauerlaeufer muss
        genau einmal und aus dem Ordner der Aufgabe laufen. Meldet Abweichungen sofort (auch
        ein spaeterer Abbruch verschweigt sie so nicht) und traegt sie in `fehlt`
        [(Name, XML, falscher Skript-Pfad oder None)] bzw. `mehrfach` ein."""
        if name not in DAUERLAEUFER or not hu._aktiv(hu._baum(xml)):
            return
        soll, rest = _start_von(xml)
        treffer, unlesbar = self._prozesse(set(DAUERLAEUFER[name]), rest, aufnahme)
        if unlesbar:
            return  # nicht zaehlbar; `_unlesbar` meldet das Hindernis aus derselben Aufnahme
        if not treffer:
            fehlt.append((name, xml, None))
            print("Befund: %s laeuft nicht" % name)
        elif len(treffer) > 1:
            mehrfach.append("%s laeuft %d-mal (PID %s)"
                            % (name, len(treffer), ", ".join(str(z[0]) for z in treffer)))
            print("Befund: %s" % mehrfach[-1])
        else:
            ist = _absolut(treffer[0][2], hu._aktionen(hu._baum(xml))[0][2])
            if not hu._gleich(self.a.aufgeloest(ist), self.a.aufgeloest(soll)):
                fehlt.append((name, xml, ist))
                print("Befund: %s laeuft aus dem falschen Ordner: %s" % (name, ist))

    def _deaktiviert(self, plan, aufnahme):
        """Hindernisse: ein laufender Dauerlaeufer einer deaktivierten Aufgabe bliebe nach dem
        Wechsel aus; er wird nicht beendet."""
        gruende = []
        for name, vorher, neu in plan:
            if name not in DAUERLAEUFER or all(hu._aktiv(hu._baum(x)) for x in (vorher, neu)):
                continue
            treffer = self._prozesse(set(DAUERLAEUFER[name]), _start_von(vorher)[1], aufnahme)[0]
            if treffer:
                gruende.append("%s ist deaktiviert, laeuft aber (PID %s); von Hand klaeren"
                               % (name, ", ".join(str(z[0]) for z in treffer)))
        return gruende

    def _ist_fassung(self, lauf, ordner, soll):
        """Laeuft `lauf` (PID, Startzeit, Skript) aus der gewuenschten Fassung `soll`?"""
        return hu._gleich(self.a.aufgeloest(_absolut(lauf[2], ordner)), self.a.aufgeloest(soll))

    def _vorab(self, plan, betroffen, vorhanden, aufnahme):
        """Hindernisse vor der ersten Aenderung: Start und Zaehlung wuerden sicher scheitern."""
        gruende = []
        for name in betroffen + [p[0] for p in plan]:
            if name not in DAUERLAEUFER:
                continue
            programm = os.path.expandvars(hu._aktionen(hu._baum(vorhanden[name]))[0][0])
            ordner = hu.venv_ordner(self.a, programm)
            if ordner:  # der venv-Starter ergaebe zwei Prozesse mit gleicher Befehlszeile
                gruende.append(f"{name} nutzt eine virtuelle Python-Umgebung ({ordner})")
        for name, vorher, _ in plan:
            if name in DAUERLAEUFER:
                treffer = self._prozesse(set(DAUERLAEUFER[name]), _start_von(vorher)[1], aufnahme)[0]
                if len(treffer) > 1:
                    gruende.append(f"{name} laeuft {len(treffer)}-mal (PID "
                                   f"{', '.join(str(z[0]) for z in treffer)}); von Hand klaeren")
        return gruende

    def beenden(self, name, namen, rest):
        """Beendet den Dauerlaeufer und belegt das Ende; sonst UmstellFehler."""
        rc, _, fehl = self.a.schtasks("/end", "/tn", name)
        if rc != 0:
            print("Hinweis: schtasks /end %s: %s" % (name, fehl[:300] or "Exit %d" % rc))
        for pid, start, _ in self._prozesse(namen, rest)[0]:
            self.a.beenden(pid, start)
        frist = self.a.uhr() + PROZESS_ENDE_S
        while True:
            offen, unlesbar = self._prozesse(namen, rest)
            if not offen and not unlesbar and not self.a.aufgabe_laeuft(name):
                return
            if self.a.uhr() >= frist:
                pids = [str(z[0]) for z in offen] + [f"{p} nicht lesbar oder nicht eindeutig" for p in unlesbar]
                raise UmstellFehler("%s endet nach %d s nicht (PID %s); kein zweiter Start"
                                    % (name, PROZESS_ENDE_S, ", ".join(pids) or "unbekannt"))
            self.a.schlaf(TAKT_S)

    def starten(self, name, namen, rest, soll, ordner):
        """Verlangt genau einen Prozess aus `soll`, auch einen Takt spaeter, und startet nur,
        wenn frisch gezaehlt keiner laeuft. True, wenn gestartet wurde."""
        treffer, unlesbar = self._prozesse(namen, rest)
        if unlesbar or len(treffer) > 1 or (treffer and not self._ist_fassung(treffer[0], ordner, soll)):
            pids = [str(z[0]) for z in treffer] + [f"{p} nicht lesbar oder nicht eindeutig"
                                                   for p in unlesbar]
            raise UmstellFehler(f"{name}: kein Start; es laeuft schon etwas anderes als genau ein "
                                f"Prozess aus {soll} (PID {', '.join(pids)})")
        gestartet = not treffer
        if gestartet:
            self._sch("/run", "/tn", name)
        frist = self.a.uhr() + START_S
        gesehen = False
        while True:
            treffer, unlesbar = self._prozesse(namen, rest)
            if len(treffer) > 1:
                raise UmstellFehler("%s laeuft %d-mal" % (name, len(treffer)))
            richtig = not unlesbar and bool(treffer) and self._ist_fassung(treffer[0], ordner, soll)
            if richtig and gesehen:
                return gestartet
            gesehen = richtig
            if not richtig and self.a.uhr() >= frist:
                if unlesbar:
                    raise UmstellFehler(f"{name}: Python-Prozess(e) nicht lesbar oder nicht "
                                        f"eindeutig (PID {', '.join(map(str, unlesbar))}); Anzahl "
                                        "der Laeufe nicht feststellbar")
                raise UmstellFehler("%s: nach %d s laeuft nicht genau ein Prozess aus %s"
                                    % (name, START_S, soll))
            self.a.schlaf(TAKT_S)

    def _nach_beende_fehler(self, name, namen, rest, skript, ordner, lief):
        """Das Beenden ist mittendrin gescheitert, geschrieben ist noch nichts: den alten
        Dauerlaeufer genau einmal laufen lassen oder ACHTUNG mit Befehl melden."""
        try:
            treffer, unlesbar = self._prozesse(namen, rest)
            if treffer:  # er kann gerade enden: erst die zweite Sichtung zaehlt
                self.a.schlaf(TAKT_S)
                treffer, unlesbar = self._prozesse(namen, rest)
            if unlesbar or len(treffer) > 1:
                raise UmstellFehler("%d Prozess(e) gefunden, nicht lesbar oder nicht eindeutig: %s"
                                    % (len(treffer), ", ".join(map(str, unlesbar)) or "keine"))
            if treffer:
                if not self._ist_fassung(treffer[0], ordner, skript):
                    raise UmstellFehler(f"es laeuft {treffer[0][2]} statt {skript}")
                return "Die Aufgabe ist unveraendert und laeuft noch."
            if not lief:
                return "Die Aufgabe ist unveraendert und lief auch vorher nicht."
            self.starten(name, namen, rest, skript, ordner)
            return "Die Aufgabe ist unveraendert; der Dauerlaeufer wurde wieder gestartet."
        except ABBRUECHE as fehler:
            return ("ACHTUNG: %s laeuft nicht sicher genau einmal (%s). Als Administrator pruefen; "
                    "laeuft er nicht: schtasks /run /tn %s" % (name, hu._grund(fehler), name))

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
            alt_ordner = hu._aktionen(hu._baum(vorher))[0][2]
            # Unlesbare PIDs zaehlen mit: nicht feststellbar heisst nie "lief nicht".
            lief = self.a.aufgabe_laeuft(name) or any(self._prozesse(namen, alt_rest))
            # Scheitert das Beenden, ist noch nichts geschrieben: kein XML zurueckzuspielen.
            try:
                self.beenden(name, namen, alt_rest)
            except ABBRUECHE as exc:
                stand = self._nach_beende_fehler(name, namen, alt_rest, alt_skript, alt_ordner, lief)
                raise UmstellFehler("%s: %s\n%s" % (name, hu._grund(exc), stand)) from exc
        try:
            angelegt = True
            self._anlegen(name, neu)
            if dauer and hu._aktiv(hu._baum(neu)):
                self.starten(name, namen, neu_rest, neu_skript, ordner)
        except ABBRUECHE as exc:
            rest = ""
            if angelegt:
                try:
                    ende_offen = None
                    if dauer:
                        try:  # ein nicht belegtes Ende verhindert nur den Neustart, nicht das XML
                            self.beenden(name, namen, neu_rest)
                        except ABBRUECHE as fehler:
                            ende_offen = hu._grund(fehler)
                    if not self._ist_noch(name, vorher):
                        try:
                            self._anlegen(name, vorher)
                        except ABBRUECHE:
                            if not self._ist_noch(name, vorher):
                                raise
                    if ende_offen:
                        raise UmstellFehler(f"Fassung wieder eingespielt, aber kein Neustart: {ende_offen}")
                    if dauer and lief:
                        self.starten(name, namen, alt_rest, alt_skript, alt_ordner)
                    rest = "%s ist wieder wie vorher." % name
                except ABBRUECHE as fehler:
                    rest = ("ACHTUNG: %s ist nicht sicher wie vorher (%s). Von Hand als "
                            "Administrator pruefen; Sicherung: %s"
                            % (name, hu._grund(fehler), self._sicherung(name)))
                    if dauer:
                        rest += "; laeuft er nicht: schtasks /run /tn %s" % name
            raise UmstellFehler("%s: %s\n%s" % (name, hu._grund(exc), rest)) from exc

    # --- Befehle ---

    def _rechte(self, namen):
        return ["keine Schreibrechte auf %s (Administrator-Fenster noetig)" % n
                for n in namen if not self.a.darf_aendern(n)]

    def plan(self):
        """([(Name, vorher, neu)], [Gruende dagegen], [(Name, XML) ohne Lauf], [Mehrfach-Laeufe])
        - aendert nichts."""
        gruende, plan, fehlt, mehrfach, betroffen = [], [], [], [], []
        # EINE Aufnahme fuer den ganzen Plan: so meldet `_unlesbar`, was die anderen nicht zaehlen.
        aufnahme = functools.cache(self._liste)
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
                    betroffen.append(name)
                    self._laeufe(name, vorhanden[name], fehlt, mehrfach, aufnahme)
                    continue
                print("%s: %s -> %s" % (name, _start_von(vorhanden[name])[0], skript))
                if not self.a.datei_da(skript):
                    gruende.append("%s: in der Kopie fehlt %s" % (name, skript))
                ordner = hu._aktionen(hu._baum(neu))[0][2]
                if ordner != hu._aktionen(hu._baum(vorhanden[name]))[0][2] and not self.a.ordner_da(ordner):
                    gruende.append("%s: der Arbeitsordner fehlt: %s" % (name, ordner))
                plan.append((name, vorhanden[name], neu))
            except ABBRUECHE as exc:
                gruende.append("%s: %s" % (name, hu._grund(exc)))
        gruende += self._unlesbar(betroffen + [p[0] for p in plan], vorhanden, aufnahme)
        gruende += self._deaktiviert(plan, aufnahme)
        gruende += self._vorab(plan, betroffen, vorhanden, aufnahme)
        gruende += self._rechte([p[0] for p in plan] + [f[0] for f in fehlt])
        return plan, gruende, fehlt, mehrfach

    def pruefen(self):
        print("Werkzeug-Kopie: %s" % self.klon)
        _, gruende, fehlt, mehrfach = self.plan()
        self._nenne_abweichungen(self.vorhandene())
        for name, _, falsch in fehlt:
            if falsch:
                print("Hinweis: %s laeuft aus dem falschen Ordner; --ausfuehren beendet ihn und "
                      "startet den richtigen." % name)
            else:
                print("Hinweis: %s laeuft nicht; --ausfuehren startet ihn." % name)
        for grund in gruende + mehrfach:
            print("Hindernis: %s" % grund)
        ergebnis = "bereit zum Umstellen"
        if gruende:
            ergebnis = "so wuerde der Befehl abbrechen"
        elif mehrfach:
            ergebnis = "so wuerde der Befehl mit Exit 1 enden"
        print("Ergebnis: nichts geaendert; %s." % ergebnis)
        print("Im Administrator-Fenster (PowerShell) eingeben:")
        print('python "%s" --ausfuehren' % (self.klon / "scripts" / "aufgaben_umstellen.py"))
        return 1 if gruende or mehrfach else 0

    def _je_einmal(self, fehlt, mehrfach):
        """Startet fehlende und ersetzt falsch liegende Dauerlaeufer. True, wenn danach jeder
        genau einmal aus seinem Ordner laeuft. Auch nach Strg+C wird der betroffene wieder in
        Ordnung gebracht, die uebrigen werden behandelt und der Abbruch laut gemeldet."""
        gut, abgebrochen = not mehrfach, False
        for grund in mehrfach:
            print("ACHTUNG: %s; nichts beendet, von Hand pruefen." % grund)
        for name, xml, falsch in fehlt:
            namen = set(DAUERLAEUFER[name])
            skript, rest = _start_von(xml)
            ordner = hu._aktionen(hu._baum(xml))[0][2]
            try:
                if falsch:  # erst das Ende belegen, dann starten: nie zwei zugleich
                    self.beenden(name, namen, rest)
                if not self.starten(name, namen, rest, skript, ordner):
                    print(f"{name}: laeuft inzwischen richtig, nicht neu gestartet")
                else:
                    print("%s: %s" % (name, "aus dem richtigen Ordner neu gestartet" if falsch
                                      else "lief nicht, gestartet"))
            except ABBRUECHE as exc:
                gut = False
                abgebrochen = abgebrochen or isinstance(exc, KeyboardInterrupt)
                print("ACHTUNG: %s: %s" % (name, hu._grund(exc)))
                print(self._nach_beende_fehler(name, namen, rest, skript, ordner, True))
                print("Laeuft er nicht richtig: schtasks /run /tn %s" % name)
        if abgebrochen:
            print("ABBRUCH: mit Strg+C abgebrochen; Stand je Dauerlaeufer siehe oben.")
        return gut

    def _ausfuehren(self, plan):
        fertig = []
        for name, vorher, neu in plan:
            try:
                self.wechseln(name, vorher, neu)
            except ABBRUECHE as exc:  # auch Abfragen, die vor den try-Bloecken scheitern
                grund = str(exc) if isinstance(exc, UmstellFehler) else "%s: %s" % (name, hu._grund(exc))
                raise UmstellFehler("%s\nSchon gewechselt: %s"
                                    % (grund, ", ".join(fertig) or "keine")) from exc
            fertig.append(name)
            print("%s: fertig" % name)
        print("Ergebnis: %d Aufgabe(n) gewechselt." % len(fertig))

    def umstellen(self):
        plan, gruende, fehlt, mehrfach = self.plan()
        if gruende:
            raise UmstellFehler("; ".join(gruende))
        for name, vorher, _ in plan:
            self.sichern(name, vorher)
        try:
            self._ausfuehren(plan)
        except UmstellFehler:
            self._je_einmal(fehlt, mehrfach)  # die uebrigen Befunde trotzdem behandeln
            raise
        return 0 if self._je_einmal(fehlt, mehrfach) else 1

    def zurueck(self):
        vorhanden = self.vorhandene()
        plan, gruende, gesichert = [], [], 0
        fehlt, mehrfach, betroffen, uebersprungen = [], [], [], []
        aufnahme = functools.cache(self._liste)  # wie in `plan`
        for name in AUFGABEN:
            if not self._sicherung(name).exists():
                continue
            gesichert += 1
            alt = gesichert_xml = self._sicherung(name).read_bytes().decode("utf-16")
            jetzt = vorhanden.get(name)
            if jetzt is None:
                uebersprungen.append("%s fehlt; Sicherung: %s" % (name, self._sicherung(name)))
                continue
            # Ein- oder ausgeschaltet bleibt, was jetzt gilt.
            ziel, ist = hu._baum(alt), hu._aktiv(hu._baum(jetzt))
            if hu._aktiv(ziel) != ist:
                print("Hinweis: %s ist jetzt %s, gesichert anders; der jetzige Zustand bleibt."
                      % (name, "eingeschaltet" if ist else "ausgeschaltet"))
                hu._setze_aktiv(ziel, ist)
                alt = hu._als_text(ziel)
            if hu._definition(hu._baum(jetzt)) == hu._definition(hu._baum(alt)):
                print("%s: schon wie gesichert" % name)
                betroffen.append(name)
                self._laeufe(name, jetzt, fehlt, mehrfach, aufnahme)
            else:
                skript = _start_von(alt)[0]
                if not self.a.datei_da(self.a.aufgeloest(skript)):
                    uebersprungen.append("%s: das alte Skript fehlt: %s" % (name, skript))
                    continue
                ordner = hu._aktionen(hu._baum(alt))[0][2]
                if (ordner and ordner != hu._aktionen(hu._baum(jetzt))[0][2]
                        and not self.a.ordner_da(os.path.expandvars(ordner))):
                    uebersprungen.append("%s: der alte Arbeitsordner fehlt: %s" % (name, ordner))
                    continue
                try:  # spaetere Aenderungen gingen sonst beim Zurueckschreiben verloren
                    bereiche = _abweichungen(name, jetzt, gesichert_xml, self.klon)
                    if bereiche:
                        pfad = self._jetzt_sichern(name, jetzt)
                        print(f"ACHTUNG: {name} weicht von der Sicherung ab ({', '.join(bereiche)}); "
                              f"die jetzige Fassung liegt unter {pfad}.")
                except ABBRUECHE as exc:
                    uebersprungen.append(f"{name}: die jetzige Fassung laesst sich nicht sichern: "
                                         f"{hu._grund(exc)}")
                    continue
                plan.append((name, jetzt, alt))
        if not gesichert:
            gruende.append("es gibt keine Sicherung; nichts zurueckzustellen")
        gruende += self._unlesbar(betroffen + [p[0] for p in plan], vorhanden, aufnahme)
        gruende += self._deaktiviert(plan, aufnahme)
        gruende += self._vorab(plan, betroffen, vorhanden, aufnahme)
        gruende += self._rechte([p[0] for p in plan] + [f[0] for f in fehlt])
        if gruende:
            raise UmstellFehler("; ".join(gruende))
        for grund in uebersprungen:
            print("UEBERSPRUNGEN: %s" % grund)
        try:
            self._ausfuehren(plan)
        except UmstellFehler:
            self._je_einmal(fehlt, mehrfach)
            raise
        gut = self._je_einmal(fehlt, mehrfach)
        if uebersprungen:
            print("ACHTUNG: %d Aufgabe(n) nicht zurueckgestellt (siehe oben)." % len(uebersprungen))
        return 0 if gut and not uebersprungen else 1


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
