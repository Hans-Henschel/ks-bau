"""Orts-Liste: der Leser (W-A, Ticket #5427).

Laien-Ebene: Eine Liste sagt, was auf den Laufwerken ganz oben liegen darf und wohin welche Art
Datei gehoert. Dieses Modul liest sie, beurteilt Pfade, erkennt zwei verlorene Pfad-Schreibweisen
und fuehrt den Merkzettel. Es sperrt nichts.

Listen: `config/orte.json` (neutral, Produkt) und daneben, falls vorhanden, `orte_rechner.json`
(dieser Rechner). Laeuft in einem Hook bei jedem Schreibaufruf mit: nur Standardbibliothek,
`wurzeln`, `ablage_zustand`, `_shell_write_scan` (nur Namens-Mengen); alles Schwere wird erst beim Gebrauch geladen.

Aufrufe: `zeigen` · `text` · `grund <pfad> "<Grund>"` · `aufgehalten "<was>"`.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime
import fnmatch
import importlib
import json
import os
import re
import sys
import tempfile

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LISTE_PFAD = os.path.join(_REPO, "config", "orte.json")
RECHNER_DATEI = "orte_rechner.json"
ZWECKE = ("temp", "test", "mess", "sicherung", "erzeugt")
PROTOKOLL = "orte_protokoll.jsonl"
ARTEN = ("warnung", "grund", "aufgehalten", "fehler")
_FELDER = ("werkzeug", "sitzung", "helfer", "cwd", "regel", "grund")
# Wert 0,5 s · Quelle: Bauplan „Gemeinsame Schnittstellen" (BAUCH) · Folge: unter Gedraenge fehlt
# eine Protokoll-Zeile (mit Meldung), nie haengt ein Aufruf.
_SCHLOSS_S = 0.5
# Wert 15 Zeilen · Quelle: Bauplan `start_text()` (BAUCH, wenig Kontext je Sitzung) · Folge: laengere
# Listen werden gekuerzt, die letzte Zeile sagt es.
TEXT_ZEILEN = 15
_WEITERE = "weitere: `python scripts/orte.py zeigen`"

# Ersatz-Zeichen, das Git-Bash statt `:` in einen Datei-Namen schreibt.
_ERSATZ = "\uf03a"


class OrteFehler(RuntimeError):
    """Laut benannt: ungueltige Liste, unbekannter Zweck oder nicht erreichbarer Ort."""


def _lade(name):
    try:
        return importlib.import_module(name)
    except ImportError:             # Aufruf als `python scripts/orte.py` oder aus scripts/hooks
        if _REPO not in sys.path:
            sys.path.insert(0, _REPO)
        return importlib.import_module(name)


# --- Liste -------------------------------------------------------------------------

def _datei(pfad: str) -> dict:
    try:
        with open(pfad, encoding="utf-8") as fh:
            d = json.load(fh)
    except (OSError, ValueError) as exc:
        raise OrteFehler("Orts-Liste nicht lesbar: %s (%s)" % (pfad, exc)) from exc

    def pruefe(bedingung, was):
        if not bedingung:
            raise OrteFehler("Orts-Liste ungueltig: %s: %s" % (pfad, was))

    def text(wert):
        return isinstance(wert, str) and bool(wert.strip())

    pruefe(isinstance(d, dict) and d.get("version") == 1, "version 1 erwartet")
    zwecke, zonen = d.get("zwecke"), d.get("zonen")
    pruefe(isinstance(zwecke, dict) and all(k in ZWECKE and text(v) for k, v in zwecke.items()),
           "zwecke: nur %s mit Pfad-Text" % ", ".join(ZWECKE))
    pruefe(isinstance(zonen, list), "zonen: Liste erwartet")
    for z in zonen:
        pruefe(isinstance(z, dict) and text(z.get("pfad")) and isinstance(z.get("eintraege"), list),
               "Zone braucht pfad und eintraege")
        for e in z["eintraege"]:
            pruefe(isinstance(e, dict) and text(e.get("name")) and text(e.get("grund")),
                   "Eintrag in %s braucht name und grund" % z["pfad"])
    return d


def laden(pfad=None) -> dict:
    """`orte.json` und, wenn daneben, `orte_rechner.json`: Zonen mit gleichem Pfad werden
    zusammengelegt, `zwecke` ueberschrieben."""
    pfad = LISTE_PFAD if pfad is None else str(pfad)
    dateien = [_datei(pfad)]
    rechner = os.path.join(os.path.dirname(os.path.abspath(pfad)), RECHNER_DATEI)
    if os.path.lexists(rechner):
        dateien.append(_datei(rechner))
    zwecke, zonen = {}, {}
    for d in dateien:
        zwecke.update(d["zwecke"])
        for z in d["zonen"]:
            schluessel = z["pfad"].replace("\\", "/").rstrip("/").casefold()
            ziel = zonen.setdefault(schluessel, {"pfad": z["pfad"], "eintraege": []})
            ziel["eintraege"] += z["eintraege"]
    return {"version": 1, "zwecke": zwecke, "zonen": list(zonen.values())}


# --- Aufloesen ---------------------------------------------------------------------

def _system_ort(ort) -> str:
    if ort is not None:
        return str(ort)
    try:
        return _lade("scripts.wurzeln").systemorte().system_ort
    except (ImportError, RuntimeError) as exc:      # WurzelFehler ist ein RuntimeError
        raise OrteFehler("<Ort> nicht bestimmbar: %s" % exc) from exc


def _temp() -> str:
    wert = os.environ.get("TEMP")
    if wert:
        return wert
    if os.name == "nt":
        raise OrteFehler("%TEMP% ist nicht gesetzt")
    return tempfile.gettempdir()        # ausserhalb von Windows gibt es %TEMP% nicht


def _einsetzen(text: str, ort) -> str:
    if "<Ort>" in text:
        wert = _system_ort(ort).rstrip("/\\")
        if not wert or re.match(r"^[A-Za-z]:$", wert):     # `<Ort>` ist eine Laufwerks-Wurzel
            wert += "/"
            text = text.replace("<Ort>/", wert)
        text = text.replace("<Ort>", wert)
    if "%TEMP%" in text:
        text = text.replace("%TEMP%", _temp().rstrip("/\\"))
    return text


def _erreichbar(pfad: str) -> bool:
    """Absoluter Pfad, dessen Laufwerk es gibt."""
    if not os.path.isabs(pfad):
        return False
    laufwerk = os.path.splitdrive(pfad)[0]
    return not laufwerk or os.path.isdir(laufwerk + os.sep)


def zweck_ordner(zweck, *, ort=None, anlegen=True) -> str:
    """Der eine Ordner fuer `zweck`. `KS_ORT_<ZWECK>` uebersteuert die Liste."""
    if zweck not in ZWECKE:
        raise OrteFehler("Unbekannter Zweck %r (es gibt: %s)" % (zweck, ", ".join(ZWECKE)))
    variable = "KS_ORT_" + zweck.upper()
    roh = os.environ.get(variable)
    if not roh:
        zwecke = laden()["zwecke"]
        if zweck not in zwecke:
            raise OrteFehler("Zweck %s steht nicht in der Orts-Liste (%s setzen)" % (zweck, variable))
        roh = zwecke[zweck]
    pfad = os.path.normpath(_einsetzen(roh, ort))
    if not _erreichbar(pfad):
        raise OrteFehler("Zweck %s: %s liegt auf keinem vorhandenen Laufwerk; %s setzen" % (zweck, pfad, variable))
    if anlegen:
        try:
            os.makedirs(pfad, exist_ok=True)
        except OSError as exc:
            raise OrteFehler("Zweck %s: %s nicht anlegbar (%s); %s setzen" % (zweck, pfad, exc, variable)) from exc
    return pfad


def zonen(liste=None, *, ort=None):
    """(aufgeloester Zonen-Pfad, Eintraege) je erreichbarer Zone; gleiche Orte zusammengelegt.
    `liste=None` heisst `laden()`; `OrteFehler`, wenn `<Ort>` nicht bestimmbar ist."""
    liste = laden() if liste is None else liste
    erg = {}
    for z in liste["zonen"]:
        pfad = _einsetzen(z["pfad"], ort)
        if not _erreichbar(pfad):
            continue                    # Zone ohne Laufwerk auf diesem Rechner
        pfad = os.path.normpath(pfad)
        erg.setdefault(os.path.normcase(pfad), (pfad, []))[1].extend(z["eintraege"])
    return list(erg.values())


def beurteile(pfad, *, liste=None):
    """None = frei (tiefer in Erlaubtem, oder Laufwerk ohne Zone). Sonst der oberste Eintrag
    unter der tiefsten passenden Zone: {zone, name, gelistet, grund, existiert}."""
    liste = laden() if liste is None else liste
    voll = os.path.abspath(str(pfad))
    try:
        je_zone = zonen(liste)
    except OrteFehler as exc:           # Reissleine: ohne <Ort> ist alles frei, aber vermerkt
        protokoll_schreiben("fehler", str(pfad), meldung=str(exc))
        return None
    treffer = None
    for zone, eintraege in je_zone:
        vorn = os.path.normcase(zone).rstrip(os.sep) + os.sep
        if os.path.normcase(voll).startswith(vorn) and len(voll) > len(vorn):
            if treffer is None or len(vorn) > treffer[0]:
                treffer = (len(vorn), zone, eintraege)
    if treffer is None:
        return None
    laenge, zone, eintraege = treffer
    teile = voll[laenge:].split(os.sep)
    name = teile[0]
    grund = next((e["grund"] for e in eintraege
                  if fnmatch.fnmatchcase(name.casefold(), e["name"].casefold())), None)
    if grund is not None and len(teile) > 1:
        return None
    return {"zone": zone, "name": name, "gelistet": grund is not None, "grund": grund,
            "existiert": os.path.lexists(voll[:laenge] + name)}


# --- Anlegende Ziele ---------------------------------------------------------------
# Erlaubt-Tabelle: Nur diese Befehle mit genau diesen Schaltern liefern Ziele. Alles andere liefert
# nichts; Umleitungen zaehlen fuer jeden Befehl.

# Bash: Befehl -> (Kurz-Schalter ohne Wert, mit Wert, Lang-Schalter ohne Wert, mit Wert)
_UNIX = {
    "mkdir": ("pvZ", "m", "parents verbose", "mode"),
    "touch": ("afm", "drt", "", "date reference time"),
    "cp": ("adfiHlLnPprRsTuvxZ", "t", "archive dereference force interactive link no-clobber no-dereference "
           "no-target-directory one-file-system preserve recursive symbolic-link update verbose", "target-directory"),
    "mv": ("finTuvZ", "t", "force interactive no-clobber no-target-directory update verbose", "target-directory"),
    "tee": ("aip", "", "append ignore-interrupts", ""),
}
# PowerShell: Cmdlet -> (Positions-Parameter, Parameter mit Wert, Schalter, eigene Kurznamen)
_PS_NEU = (("path",), "path name itemtype value target credential", "force", {"type": "itemtype"})
_PS_KOPIE = "path literalpath destination filter include exclude credential"
_PS_INHALT = (("path", "value"), "path literalpath value filter include exclude credential encoding stream delimiter",
              "force passthru nonewline asbytestream", {})
_PS = {
    "new-item": _PS_NEU,
    "mkdir": _PS_NEU[:3] + ({"type": "itemtype", "p": "path"},),
    "copy-item": (("path", "destination"), _PS_KOPIE, "recurse force passthru container", {}),
    "move-item": (("path", "destination"), _PS_KOPIE, "force passthru", {}),
    "rename-item": (("path", "newname"), "path literalpath newname credential", "force passthru", {}),
    "set-content": _PS_INHALT,
    "add-content": _PS_INHALT,
    "out-file": (("filepath", "encoding"), "filepath literalpath encoding width inputobject",
                 "append force noclobber nonewline", {"path": "filepath"}),
    "tee-object": (("filepath",), "filepath literalpath inputobject variable encoding", "append",
                   {"path": "filepath"}),
    "export-csv": (("path", "delimiter"), "path literalpath delimiter inputobject encoding quotefields usequotes",
                   "append force noclobber notypeinformation includetypeinformation useculture",
                   {"nti": "notypeinformation"}),
}
_PS_NAMEN = {"ni": "new-item", "md": "mkdir", "copy": "copy-item", "cp": "copy-item", "cpi": "copy-item",
             "move": "move-item", "mv": "move-item", "mi": "move-item", "ren": "rename-item",
             "rni": "rename-item", "sc": "set-content", "ac": "add-content", "tee": "tee-object",
             "epcsv": "export-csv"}
_PS_GEMEIN_WERT = ("erroraction warningaction informationaction errorvariable warningvariable "
                   "informationvariable outvariable outbuffer pipelinevariable progressaction").split()
_PS_GEMEIN = "verbose debug whatif confirm".split()
_PS_KURZ = {"ea": "erroraction", "wa": "warningaction", "infa": "informationaction", "ev": "errorvariable",
            "wv": "warningvariable", "iv": "informationvariable", "ov": "outvariable", "ob": "outbuffer",
            "pv": "pipelinevariable", "proga": "progressaction", "vb": "verbose", "db": "debug",
            "wi": "whatif", "cf": "confirm", "lp": "literalpath", "pspath": "literalpath"}
# Parameter, die genau einen Text nehmen (`a,b` laesst den Befehl scheitern).
_PS_EINZELN = {"new-item": ("name",), "mkdir": ("name",), "copy-item": ("destination",),
               "move-item": ("destination",), "rename-item": ("path", "literalpath", "newname"),
               "out-file": ("filepath", "literalpath"), "tee-object": ("filepath", "literalpath"),
               "export-csv": ("path", "literalpath")}
# Nur fuer `form_befund`: schreibende Befehle, deren Argumente die Tabelle nicht aufloest.
_FORM_EXTRA = frozenset({"mkdir", "md", "touch", "tee", "mv", "move", "move-item", "mi", "ren", "rename",
                         "rename-item", "rni", "new-item", "ni", "dd"})
_CD = frozenset({"cd", "chdir", "set-location", "sl", "pushd", "push-location"})
_POPD = frozenset({"popd", "pop-location"})
_SCHLUESSEL = frozenset({"!", "do", "then", "else", "elif", "if", "while", "until", "time", "coproc"})
_BLOCK_AUF = frozenset({"if", "while", "until", "for", "case", "select", "{"})
_BLOCK_ZU = frozenset({"done", "fi", "esac", "}"})
_FELD = re.compile(r"[A-Za-z_]\w*(?:\[[^\]]*\])?\+?=")     # `name=(…)`, `name+=(…)`
_INTERPRETER = re.compile(r"(?:python[0-9.]*|py|node)(?:\.exe)?")
# Ausserhalb der Tabelle (nur `form_befund`): Wert eines Anmelde-Schalters bzw. `host:pfad`.
_ANMELDE = re.compile(r"-[A-Za-z]*[uU]|--(?:proxy-)?user")
_FERN = frozenset({"rsync", "scp", "sftp"})
_PS_ZUWEISUNG = re.compile(r"^\$[\w:]+\+?=(.*)$")
_LISTE = "\x01"           # trennt die Werte einer PowerShell-Komma-Liste in einem Wort
_UNKLAR = "\0"            # markiert ein Wort, dessen Wert erst die Shell kennt
# Wert 25 · Quelle: `max_depth` des Schreib-Scanners · Folge: tiefer verschachtelt liefert der Befehl nichts.
_TIEFE = 25
# PowerShell: Nur hinter diesen Woertern (sowie `& {` und `. {`) wird ein `{ … }` ausgewertet.
_PS_BLOCK = frozenset({"if", "else", "elseif", "foreach", "for", "while", "do", "try", "catch", "finally", "switch",
                       "foreach-object", "%"})
# Kind-Shell in Bash: nur genau diese Schalter vor dem Programmtext.
_KIND_SCHALTER = (["-c"], ["-lc"], ["-l", "-c"])
_NACHSCHAU = re.compile(r"-p*[vV][pvV]*")   # `command -v` fragt nur nach, es fuehrt nichts aus


def _erstes(woerter) -> str:
    """Erstes Wort eines Bash-Befehls hinter den Schluesselwoertern."""
    return next((w for w in woerter if w not in _SCHLUESSEL), "")


def _ps_kopf(woerter) -> str:
    """Erstes Wort eines PowerShell-Befehls hinter `$x =` und Sprungmarken."""
    if woerter and woerter[0].startswith("$"):
        if len(woerter) > 1 and woerter[1] in ("=", "+="):
            woerter = woerter[2:]
        else:
            m = _PS_ZUWEISUNG.match(woerter[0])
            if m:
                woerter = ([m.group(1)] if m.group(1) else []) + woerter[1:]
    return next((w.lower() for w in woerter if not w.startswith(":")), "")


# --- Zerlegung ---------------------------------------------------------------------

class _Unklar(Exception):
    """Unvollstaendige Anfuehrung oder Klammer: der Befehl liefert keine Ziele."""


class _Zerleger:
    """Liest einen Befehl einmal zeichenweise (`art`: bash, ps, cmd) und meldet jeden einfachen
    Befehl mit fertigen Woertern an `fuehre(art, woerter, umleitungen, trenner)`. `kapsel()` gibt
    einen Kontext, in dem ein Ordnerwechsel der Unter-Shell wieder verfaellt, `block(sicher)` einen
    fuer PowerShell-Bloecke."""

    def __init__(self, text, art, fuehre, kapsel, block, tiefe=0):
        self.t = text.replace("\r\n", "\n").replace("\r", "\n")
        self.art, self.fuehre, self.kapsel, self.block, self.tiefe = art, fuehre, kapsel, block, tiefe
        self.bash = art == "bash"
        self.i = 0
        self.heredocs = []      # offene Heredocs gelten ueber Klammer-Ebenen hinweg

    def liste(self, ende=None, tiefe=None):
        """Befehle bis zum Text-Ende bzw. bis zur schliessenden Klammer (`ende`)."""
        tiefe = self.tiefe if tiefe is None else tiefe
        if tiefe > _TIEFE:
            raise _Unklar
        t, n, art, bash = self.t, len(self.t), self.art, self.bash
        woerter, umleitungen, heredocs = [], [], self.heredocs
        offen = 0               # geschachtelte Bloecke in einem Bash-Funktions-Rumpf
        fall = 0                # offene `case`: ihr `)` schliesst ein Muster, keine Unter-Shell
        geschlossen = False     # eben endete eine Unter-Shell: sie zaehlt als Befehl
        aufruf = False          # `& {` in PowerShell
        kopf = {"bash": _FUNKTION_BASH, "ps": _FUNKTION_PS}.get(art)
        wort, roh, umlenk = None, True, None
        fluchtzeichen = {"bash": "\\", "ps": "`", "cmd": "^"}[art]

        def wort_ende():
            nonlocal wort, roh, umlenk
            if wort is not None:
                if umlenk is None:
                    woerter.append(wort)
                elif umlenk == ">" or (umlenk == ">&" and not (wort.isdigit() or wort == "-")):
                    umleitungen.append(wort)                # `>&2` nennt einen Kanal, keine Datei
                umlenk = None
            wort, roh = None, True

        def befehl_ende(trenner):
            nonlocal umlenk, fall, geschlossen, aufruf
            wort_ende()
            umlenk = None
            if bash:
                erstes = _erstes(woerter)
                fall = max(0, fall + (erstes == "case") - (erstes == "esac"))
            aufruf = trenner == "&" and (not woerter or woerter[-1].endswith("="))
            # Auch ein leerer Befehl meldet seinen Trenner (`(…); cd x`), nur nicht das Zeilenende
            # (`a |` + neue Zeile setzt die Pipe fort).
            if woerter or umleitungen or geschlossen or trenner not in ("\n", ""):
                self.fuehre(art, list(woerter), list(umleitungen), trenner)
                woerter.clear()
                umleitungen.clear()
            geschlossen = False

        def dazu(stueck, woertlich=False):
            nonlocal wort, roh
            if woertlich and bash and not wort and stueck.startswith("~"):
                stueck = "./" + stueck                      # angefuehrt: ein Name, nicht der Benutzer-Ordner
            wort = (wort or "") + stueck
            roh = roh and not woertlich

        while self.i < n:
            i = self.i
            c = t[i]
            folge = t[i + 1] if i + 1 < n else ""
            self.i = i + 1
            if kopf and wort is None and c not in " \t\n" and all(w in _SCHLUESSEL for w in woerter):
                m = kopf.match(t, i)
                if m:
                    self._rumpf(m.end(), tiefe)
                    continue
            if c == fluchtzeichen:
                if folge == "\n":
                    if not bash:
                        wort_ende()
                elif folge:
                    dazu(folge, True)
                self.i = i + 2
            elif c in " \t":
                if art == "ps" and wort is not None:        # `a, b` und `a ,b` sind eine Liste
                    weiter = _KOMMA.match(t, i)
                    if weiter or wort.endswith(_LISTE):
                        if weiter:
                            self.i = weiter.end() - 1
                        continue
                # `[[` nur unangefuehrt am Befehls-Anfang: `<`, `>`, `&&` sind darin Vergleiche.
                test = (bash and roh and wort == "[[" and umlenk is None
                        and all(w in _SCHLUESSEL for w in woerter))
                wort_ende()
                if test:
                    zu = _TEST_ENDE.search(t, self.i)
                    if not zu:
                        raise _Unklar
                    woerter.pop()                           # `if`, `while` davor bleiben
                    self.i = zu.end()
            elif c == "\n":
                if art == "ps":
                    if wort is not None and wort.endswith(_LISTE):
                        continue
                    wort_ende()                             # `if (…)` + `{` auf der naechsten Zeile
                    if _ps_kopf(woerter) in _PS_BLOCK - {"%", "foreach-object"} and _BLOCK_FOLGT.match(t, self.i):
                        continue
                befehl_ende("\n")
                for muster in heredocs:
                    treffer = muster.search(t, self.i)
                    if treffer:
                        self.i = treffer.end() + 1
                heredocs.clear()
            elif c == "#" and wort is None and art != "cmd":
                zeilen_ende = t.find("\n", i)
                self.i = n if zeilen_ende < 0 else zeilen_ende
            elif art == "ps" and c == "<" and folge == "#":
                zu = t.find("#>", i + 2)
                if zu < 0:
                    raise _Unklar
                self.i = zu + 2
            elif art == "ps" and c == "@" and folge in ("'", '"') and _ZEILENREST.match(t, i + 2):
                zu = t.find("\n" + folge + "@", i + 2)      # Here-String
                if zu < 0:
                    raise _Unklar
                dazu(t[t.index("\n", i) + 1:zu], True)
                self.i = zu + 3
            elif c == '"' or (c == "'" and art != "cmd"):
                dazu(self._angefuehrt(c, tiefe), True)
            elif c == "$" and art != "cmd":
                dazu(self._dollar(tiefe))
            elif c == "`" and bash:
                dazu(self._rueckwaerts(tiefe))
            elif c in "<>" or (c == "&" and folge == ">"):
                if wort is not None and roh and (wort.isdigit() or wort == "*"):
                    wort = None                             # `2>nul`: die Ziffer ist kein Wort
                wort_ende()
                if c != "&" and folge == "(" and bash:      # `<(…)`, `>(…)`
                    self.i = i + 2
                    self._unter(tiefe)
                elif c == "<":
                    if bash and t.startswith("<<<", i):
                        self.i, umlenk = i + 3, "<"
                    elif bash and folge == "<":
                        self.i = self._heredoc(i + 2, heredocs)
                    else:
                        umlenk = "<"
                else:
                    zeichen = _UMLENKUNG.match(t, i)
                    self.i, umlenk = zeichen.end(), ">&" if zeichen.group().endswith("&") else ">"
            elif c == ";" and art != "cmd":
                befehl_ende(";")
            elif c in "|&":
                doppelt = folge == c
                befehl_ende(c * 2 if doppelt else c)
                if doppelt or (c == "|" and folge == "&"):
                    self.i = i + 2
            elif c == "(":
                if bash and wort is not None and roh and _FELD.fullmatch(wort):
                    self._stumm(")", tiefe)                 # Feld-Zuweisung: Werte, keine Befehle
                    continue
                if bash and wort is None and folge == "(" and self._rechnung(i):
                    continue
                wort_ende()
                if bash:
                    self._unter(tiefe)
                    geschlossen = True
                else:
                    self.liste(")", tiefe + 1)
                    woerter.append("$()")                   # Wert unbekannt, Platz bleibt besetzt
            elif c == ")":
                wort_ende()
                if bash:
                    erstes = _erstes(woerter)
                    if erstes == "esac":
                        befehl_ende(";")
                    elif fall or erstes == "case":          # Muster eines `case`
                        befehl_ende(";")
                        continue
                befehl_ende(")")
                if ende == ")":
                    return
            elif c in "{}" and art == "ps":
                wort_ende()
                if c == "}":
                    befehl_ende(c)
                    if ende == "}":
                        return
                    continue
                kopf_wort = _ps_kopf(woerter)
                sicher = kopf_wort == "." or (aufruf and not woerter)
                befehl_ende(c)
                if sicher or kopf_wort in _PS_BLOCK:
                    with self.block(sicher):
                        self.liste("}", tiefe + 1)
                else:                                       # `$s = { … }`: laeuft nicht sicher
                    self._stumm("}", tiefe)
            elif c in "{}" and bash and wort is None and folge in _NACH_BLOCK[c]:
                befehl_ende(c)
                if ende == "}":
                    if c == "{":
                        offen += 1
                    elif offen:
                        offen -= 1
                    else:
                        return
            elif c == "{" and bash:
                dazu("{" + _UNKLAR)                         # Klammer-Erweiterung `{a,b}`
            elif c == "@" and art == "ps" and folge == "(":
                continue                                    # `@(…)`: ein Wert wie `(…)`
            elif c == "@" and art == "ps" and wort is None and (folge.isalpha() or folge == "_"):
                dazu(c + _UNKLAR)                           # Splatting `@name`
            elif c == "," and art == "ps":
                dazu(_LISTE)
                self.i = _LEER.match(t, self.i).end()
            else:
                dazu(c)
        if ende:
            raise _Unklar
        befehl_ende("")

    def _rumpf(self, i, tiefe):
        """Rumpf einer Funktions-Definition ab der oeffnenden Klammer: gelesen, aber nichts gemeldet
        (die Definition allein fuehrt nichts aus); Umleitungen dahinter gehoeren zur Definition."""
        self.i = i + 1
        self._stumm("}" if self.t[i] == "{" else ")", tiefe)
        self.i = _NACH_RUMPF.match(self.t, self.i).end()

    def _stumm(self, ende, tiefe):
        """Bis `ende` lesen, ohne etwas zu melden."""
        alt, self.fuehre = self.fuehre, lambda *_: None
        try:
            with self.kapsel():
                self.liste(ende, tiefe + 1)
        finally:
            self.fuehre = alt

    def _angefuehrt(self, zeichen, tiefe):
        """Inhalt ab hinter dem oeffnenden Anfuehrungszeichen."""
        t, n, erg = self.t, len(self.t), []
        while self.i < n:
            i = self.i
            c = t[i]
            folge = t[i + 1] if i + 1 < n else ""
            self.i = i + 1
            if c == zeichen:
                if self.art == "ps" and folge == zeichen:
                    erg.append(c)
                    self.i = i + 2
                    continue
                return "".join(erg)
            if zeichen == '"' and self.bash and c == "\\" and folge in ('"', "\\", "$", "`", "\n"):
                erg.append("" if folge == "\n" else folge)
                self.i = i + 2
            elif zeichen == '"' and self.art == "ps" and c == "`" and folge:
                erg.append(folge)
                self.i = i + 2
            elif zeichen == '"' and c == "$" and self.art != "cmd" and folge not in ('"', "'", ""):
                erg.append(self._dollar(tiefe))
            elif zeichen == '"' and c == "`" and self.bash:
                erg.append(self._rueckwaerts(tiefe))
            else:
                erg.append(c)
        raise _Unklar

    def _dollar(self, tiefe):
        """Ab hinter `$`. Liefert Text mit `$`, den `_aufloesen` als unbekannt verwirft."""
        t, i = self.t, self.i
        if self.bash and t.startswith("((", i) and self._rechnung(i):
            return "$(())"
        if t.startswith("(", i):
            self.i = i + 1
            self._unter(tiefe)
            return "$()"
        if t.startswith("{", i):
            zu = t.find("}", i)
            if zu < 0:
                raise _Unklar
            self.i = zu + 1
            return "${}"
        if self.bash and t.startswith("'", i):
            zu = _ANSI_ENDE.match(t, i + 1)
            if not zu:
                raise _Unklar
            self.i = zu.end()
            return "$''"
        return "$"

    def _unter(self, tiefe):
        """Unter-Shell bzw. `$(…)`: in Bash mit eigenem Basis-Ordner, in PowerShell derselbe."""
        if self.bash:
            with self.kapsel():
                self.liste(")", tiefe + 1)
        else:
            self.liste(")", tiefe + 1)

    def _rueckwaerts(self, tiefe):
        zu = _BACKTICK_ENDE.match(self.t, self.i)
        if not zu:
            raise _Unklar
        innen = self.t[self.i:zu.end() - 1]
        self.i = zu.end()
        with self.kapsel():
            _Zerleger(innen, self.art, self.fuehre, self.kapsel, self.block, tiefe + 1).liste()
        return "$()"                # unbekannter Wert; ein nacktes ` braeche eine Kind-Shell

    def _rechnung(self, i):
        """`((…))` ab `i` ueberspringen; False, wenn es zwei Unter-Shells sind."""
        offen = 0
        for m in _KLAMMER.finditer(self.t, i):
            offen += 1 if m.group() == "(" else -1
            if offen == 1 and m.group() == ")":
                if not self.t.startswith("))", m.start()):
                    return False
                self.i = m.start() + 2
                return True
        raise _Unklar

    def _heredoc(self, i, heredocs):
        """Ab hinter `<<`: Endzeichen lesen. Der Rumpf zaehlt nur, wenn das Endzeichen vorkommt."""
        m = _HEREDOC.match(self.t, i)
        if not m:
            return i
        ende = m.group(2).strip("\"'").replace("\\", "")
        muster = re.compile(r"(?m)^%s%s$" % (r"\t*" if m.group(1) else "", re.escape(ende)))
        zeile = self.t.find("\n", m.end())
        if ende and zeile >= 0 and muster.search(self.t, zeile + 1):
            heredocs.append(muster)
        return m.end()


_KOMMA = re.compile(r"[ \t]*,")
_LEER = re.compile(r"[ \t]*")
_ZEILENREST = re.compile(r"[ \t]*\n")
_BLOCK_FOLGT = re.compile(r"\s*\{")
_TEST_ENDE = re.compile(r"\]\](?=$|[\s;&|)])")
_UMLENKUNG = re.compile(r"&?>[>|&]?")
_KLAMMER = re.compile(r"[()]")
_ANSI_ENDE = re.compile(r"(?:\\.|[^\\'])*'", re.S)
_BACKTICK_ENDE = re.compile(r"(?:\\.|[^\\`])*`", re.S)
_HEREDOC = re.compile(r"(-?)[ \t]*(\"[^\"\n]*\"|'[^'\n]*'|[^\s;&|<>()]+)")
# `function x {`, `x() {`, `x() (` bzw. PowerShell `function x($a) {`, `filter x {`
_FUNKTION_BASH = re.compile(r"(?:function[ \t]+[^\s{}()<>;&|]+(?:[ \t]*\([ \t]*\))?"
                            r"|[^\s{}()<>;&|'\"$=#]+[ \t]*\([ \t]*\))\s*(?=[{(])")
_FUNKTION_PS = re.compile(r"(?i)(?:function|filter)[ \t]+[^\s{}()]+\s*(?:\((?:[^()]|\([^()]*\))*\)\s*)?(?=\{)")
_NACH_BLOCK = {"{": ("", " ", "\t", "\n", ";"), "}": ("", " ", "\t", "\n", ";", "|", "&", ")", "<", ">")}
_NACH_RUMPF = re.compile(r"(?:[ \t]*(?:\d|&)?(?:>>?|<)&?[ \t]*[^\s;&|()]+)*")


def _unix_teile(cmd, args):
    """(Schalter, freie Argumente) nach der Tabelle, Kurz-Buendel aufgeloest; None bei unbekanntem Schalter."""
    kurz, kurz_wert, lang, lang_wert = _UNIX[cmd]
    lang, lang_wert = lang.split(), lang_wert.split()
    schalter, frei, i, nur_frei = {}, [], 0, False
    while i < len(args):
        a = args[i]
        i += 1
        if nur_frei or a == "-" or not a.startswith("-"):
            frei.append(a)
        elif a == "--":
            nur_frei = True
        elif a.startswith("--"):
            name, gleich, wert = a[2:].partition("=")
            if name in lang_wert:
                if not gleich:
                    if i >= len(args):
                        return None
                    wert, i = args[i], i + 1
                schalter[name] = wert
            elif name in lang and (not gleich or name in ("preserve", "update")):
                schalter[name] = True
            else:
                return None
        else:
            for k in range(1, len(a)):
                if a[k] in kurz_wert:
                    wert = a[k + 1:]
                    if not wert:
                        if i >= len(args):
                            return None
                        wert, i = args[i], i + 1
                    schalter[a[k]] = wert
                    break
                if a[k] not in kurz:
                    return None
                schalter[a[k]] = True
    return schalter, frei


def _ps_teile(cmdlet, args):
    """{Parameter: Wert} eines Cmdlets (eindeutige Praefixe gelten, Positions-Argumente zugeordnet);
    None bei unbekanntem Schalter, `-WhatIf` oder zu vielen Argumenten."""
    positionen, werte, schalter, eigene = _PS[cmdlet]
    werte, schalter = werte.split() + _PS_GEMEIN_WERT, schalter.split() + _PS_GEMEIN
    benannt, frei, i = {}, [], 0
    while i < len(args):
        a = args[i]
        i += 1
        if a.startswith("@" + _UNKLAR):
            return None                 # Splatting: die Parameter kennt erst die Shell
        if a == "-" or not a.startswith("-"):
            frei.append(a)
            continue
        name, doppelpunkt, wert = a[1:].partition(":")
        name = name.lower()
        name = eigene.get(name) or _PS_KURZ.get(name) or name
        if name not in werte and name not in schalter:
            treffer = [p for p in werte + schalter if p.startswith(name)]
            if not name or len(treffer) != 1:
                return None
            name = treffer[0]
        if name == "whatif":
            return None
        if name in schalter:
            continue
        if not (doppelpunkt and wert):
            if i >= len(args):
                return None
            wert, i = args[i], i + 1
        benannt[name] = wert
    offen = [p for p in positionen
             if p not in benannt and not (p in ("path", "filepath") and "literalpath" in benannt)]
    if len(frei) > len(offen):
        return None
    benannt.update(zip(offen, frei))
    return benannt


def _msys(pfad: str) -> str:
    """Git-Bash-Schreibweise `/d/x` -> `d:/x` (nur Windows)."""
    m = re.match(r"^/([A-Za-z])(/.*)?$", pfad)
    return "%s:%s" % (m.group(1).upper(), m.group(2) or "/") if m else pfad


def _aufloesen(roh: str, basis, bash: bool):
    """Absoluter Pfad oder None (nicht aufloesbar oder kein Datei-Ziel)."""
    p = roh if bash else roh.strip()        # Bash: Leerzeichen am Rand stammen aus der Anfuehrung
    if not p or p == "-" or p.lower() == "nul" or p.startswith("/dev/"):
        return None
    if not bash and re.match(r"^[^\\/]{2,}:", p):
        return None                     # PowerShell-Provider (`HKCU:`, `env:`): keine Datei
    if any(z in p for z in "$`*?\0") or re.search(r"%\w+%", p):
        return None
    if p == "~" or p.startswith(("~/", "~\\")):
        p = os.path.expanduser(p)
    elif bash and os.name == "nt" and p.startswith("/") and not p.startswith("//"):
        if p == "/tmp" or p.startswith("/tmp/"):  # noqa: S108 - nur die Git-Bash-Schreibweise erkennen und auf den Benutzer-Temp abbilden
            p = _temp() + p[4:]
        else:
            p = _msys(p)
            if p.startswith("/"):
                return None             # liegt in der Git-Installation, nicht bestimmbar
    if bash and re.match(r"^[A-Za-z]:$", p):
        p += "/"                        # Git-Bash: `D:` ist die Laufwerks-Wurzel
    elif bash and re.match(r"^[A-Za-z]:[^\\/]", p):
        p = p[0] + _ERSATZ + p[2:]      # Klebeform: so heisst die Datei dann auf der Platte
    elif os.name == "nt" and re.match(r"^[A-Za-z]:(?![\\/])", p):
        # `D:x` meint den Ordner, der auf D: gerade gilt: bekannt nur, wenn die Basis dort liegt.
        if not basis or os.path.splitdrive(basis)[0].lower() != p[:2].lower():
            return None
        return os.path.normpath(os.path.join(basis, p[2:]))
    return _anfuegen(p, basis)


def _anfuegen(p: str, basis):
    """Laufwerk bzw. Basis-Ordner davorsetzen; None, wenn die Basis gebraucht wird und fehlt."""
    if os.name == "nt" and p[:1] in ("/", "\\") and p[1:2] not in ("/", "\\"):
        if not basis:
            return None
        p = os.path.splitdrive(basis)[0] + p
    if not os.path.isabs(p):
        if not basis:
            return None
        p = os.path.join(basis, p)
    return os.path.normpath(p)


def _ordner_da(pfade, basis, bash) -> bool:
    return any(v and os.path.isdir(v) for v in (_aufloesen(q, basis, bash) for q in pfade))


def _in_ziel(quellen, ziel, ordner, woertlich, basis, bash, verschiebt=False):
    """Ziele eines Kopier-/Verschiebe-Befehls; in einen Ordner entsteht `<Ordner>/<Quell-Name>`."""
    if not ziel or not quellen:
        return []
    voll = _aufloesen(ziel, basis, bash)
    da = bool(voll) and os.path.isdir(voll)
    schraeg = ziel.endswith(("/", "\\"))
    if woertlich or not (ordner or len(quellen) > 1 or schraeg or da):
        return [ziel]
    if not (ordner or da):              # der genannte Ziel-Ordner fehlt: gemessen, was dann entsteht
        if bash:                        # nur ein einzelner Ordner wird dorthin kopiert bzw. umbenannt
            return [ziel] if len(quellen) == 1 and _ordner_da(quellen, basis, bash) else []
        if schraeg and not (verschiebt or _ordner_da(quellen, basis, bash)):
            return []
        return [ziel]                   # PowerShell legt `<Ziel>` selbst an
    erg = []
    for quelle in quellen:
        q = quelle.replace("\\", "/")
        name = q.rstrip("/").rsplit("/", 1)[-1]
        if bash and any(z in name for z in "*?\0") and not da:
            continue                    # Muster in einen fehlenden Ordner: nichts Sicheres entsteht
        if not (name in ("", ".", "..") or name.endswith(":") or any(z in name for z in "$`*?%\0")):
            neu = ziel.rstrip("/\\") + "/" + name
            von = _aufloesen(quelle, basis, bash)
            if not von or os.path.normcase(von) != os.path.normcase(_aufloesen(neu, basis, bash) or ""):
                erg.append(neu)         # sonst liegt die Quelle schon dort
        elif voll and not da:
            erg.append(ziel)            # der Ziel-Ordner entsteht, sein Inhalt bleibt offen
    return erg


def _unix_ziele(cmd, args, basis):
    teile = _unix_teile(cmd, args) if cmd in _UNIX else None
    if teile is None:
        return None
    schalter, frei = teile
    if cmd not in ("cp", "mv"):
        return frei
    ordner = schalter.get("t") or schalter.get("target-directory")
    if ordner:
        return _in_ziel(frei, ordner, True, False, basis, True)
    woertlich = "T" in schalter or "no-target-directory" in schalter
    return _in_ziel(frei[:-1], frei[-1] if frei else None, False, woertlich, basis, True)


def _ps_ziele(cmd, args, basis, hinter_pipe=False):
    cmdlet = _PS_NAMEN.get(cmd, cmd)
    p = _ps_teile(cmdlet, args) if cmdlet in _PS else None
    if p is None:
        return None
    quelle = p.get("path") or p.get("literalpath")
    if any(_LISTE in (p.get(n) or "") for n in _PS_EINZELN.get(cmdlet, ())):
        return []                       # ein Text-Parameter nimmt keine Liste: der Befehl scheitert
    if cmdlet in ("new-item", "mkdir"):
        name = p.get("name")
        if name and quelle:
            return [o.rstrip("\\/") + "/" + name for o in quelle.split(_LISTE)]
        return [name or quelle]
    if cmdlet in ("copy-item", "move-item"):
        if any(f in p for f in ("filter", "include", "exclude")):
            return []
        quellen = quelle.split(_LISTE) if quelle else []
        if "destination" in p:
            return _in_ziel(quellen, p["destination"], False, False, basis, False, cmdlet == "move-item")
        if hinter_pipe:
            return []                   # das freie Wort bindet `-Path`, die Eingabe passt dann nicht mehr
        # Ohne `-Destination` ist der aktuelle Ordner das Ziel; nur eine sicher bekannte Quelle zaehlt.
        return _in_ziel([q for q in quellen if _aufloesen(q, basis, False)], ".", True, False, basis, False)
    if cmdlet == "rename-item":
        neu = (p.get("newname") or "").replace("\\", "/")
        if not (quelle and neu):
            return []
        neu = neu[2:] if neu.startswith("./") else neu
        alt = quelle.replace("\\", "/").rstrip("/")
        ordner = os.path.dirname(alt)
        if "/" in neu:                  # ein anderer Ordner als der der Quelle: der Befehl scheitert
            neu_ordner, neu = neu.rsplit("/", 1)
            if neu_ordner.casefold() != ordner.casefold():
                return []
        if neu.casefold() == alt.rsplit("/", 1)[-1].casefold():
            return []
        return [ordner.rstrip("/") + "/" + neu if ordner else neu]
    return [quelle or p.get("filepath")]


def _laufwerk_da(buchstabe: str) -> bool:
    return os.path.isdir(buchstabe + ":" + os.sep)


def _verlorene(cmd, args):
    """Argumente, die eindeutig ein Pfad mit verlorenen Schraegstrichen sind: `C:Users…AppData…` oder
    ein vorhandener Laufwerksbuchstabe (weder Anmelde-Wert noch `host:pfad`)."""
    for k, a in enumerate(args):
        davor = args[k - 1] if k else ""
        a = a[3:] if a.startswith("of=") else a
        m = re.match(r"^([A-Za-z])[:\uf03a](?![\\/])", a)
        if not m:
            continue
        if (a[2:].startswith("Users") and "AppData" in a) or (
                cmd not in _FERN and not _ANMELDE.fullmatch(davor) and _laufwerk_da(m.group(1))):
            yield a


def _sammle(befehl_text: str, werkzeug: str, cwd, programme=None):
    """[(rohes Ziel, Basis-Ordner oder None, Bash-Regeln)] aller Ziele, die der Befehl anlegt.
    Mit `programme` (Liste, fuer `form_befund`) kommen von schreibenden Befehlen ausserhalb der Tabelle
    die eindeutig verlorenen Pfade dazu, und die Liste erhaelt jeden Programmtext hinter `-c`/`-e`."""
    scanner = _lade("scripts.hooks._shell_write_scan")
    schreiber = _FORM_EXTRA.union(scanner.DEST_WRITERS, scanner.DOWNLOAD_WRITERS, scanner.ARCHIVE_CREATORS,
                                  scanner.ARCHIVE_EXTRACTORS,
                                  scanner.PS_FILE_WRITERS - {"clear-content", "clc"})
    ziele, stapel = [], []
    basis, tiefe = [cwd], [0]
    vorher = [""]                       # Trenner hinter dem vorigen Befehl (Pipe-Erkennung)
    anfang = [(cwd, [])]                # Ordner am Anfang der `a && b`-Kette (fuer `&`)
    bloecke, zu = [], [None]            # offene Bash-Bloecke; eben geschlossener (`} | x`, `} > x`)

    def merke(ziel, bash, ordner=None):
        for z in (ziel or "").split(_LISTE):
            if z:
                ziele.append((z, basis[0] if ordner is None else ordner[0], bash))

    @contextlib.contextmanager
    def kapsel():
        stand, alt_stapel, alt_vorher = basis[0], list(stapel), vorher[0]
        alt_anfang, offen, alt_zu = anfang[0], len(bloecke), zu[0]
        vorher[0] = ""                  # `a | (cd x && …)`: in der Klammer gilt das `cd`
        try:
            yield
        finally:
            basis[0], stapel[:], vorher[0] = stand, alt_stapel, alt_vorher
            anfang[0], zu[0] = alt_anfang, alt_zu
            del bloecke[offen:]

    @contextlib.contextmanager
    def block(sicher):
        """PowerShell-Block: laeuft er nicht sicher genau einmal und wechselt den Ordner, ist der
        danach unbekannt."""
        stand = basis[0]
        yield
        if not sicher and basis[0] != stand:
            basis[0] = None

    def zurueck(stand):
        basis[0], stapel[:] = stand[0], stand[1]

    def bloecke_fuehren(woerter, davor, trenner):
        """Offene Bloecke mitfuehren: (Ordner, Stapel, hinter Pipe, laeuft sicher, Ketten-Anfang)."""
        kopf = []
        for w in woerter:
            if w not in _SCHLUESSEL and w not in _BLOCK_AUF and w not in _BLOCK_ZU:
                break
            kopf.append(w)
        if trenner in ("{", "}"):       # `{` und `}` meldet der Zerleger als Trenner
            kopf.append(trenner)
        for w in kopf:
            if w in _BLOCK_AUF:
                sicher = w == "{" and davor not in ("&&", "||")
                bloecke.append((basis[0], list(stapel), davor == "|", sicher, anfang[0]))
            elif w in _BLOCK_ZU and bloecke:
                zu[0] = bloecke.pop()
                anfang[0] = zu[0][4]            # `… done &` meint die Kette vor dem Block

    def wechsle(cmd, args, bash):
        if cmd in ("pushd", "push-location"):
            stapel.append(basis[0])
            if not args and not bash:
                return                  # `Push-Location` ohne Ziel: der Ordner bleibt
        rest = args[1:] if len(args) > 1 and args[0].lower() == "/d" else args
        frei = [a for a in rest if a == "-" or not a.startswith("-")]
        if not frei:
            basis[0] = os.path.expanduser("~") if cmd == "cd" and bash and not rest else None
        elif bash and re.match(r"^[A-Za-z]:[^\\/]", frei[0]):
            basis[0] = None             # verlorene Backslashes: der Wechsel schlaegt fehl
        else:
            basis[0] = _aufloesen(frei[0], basis[0], bash)

    def befehl(art, cmd, args, hinter_pipe):
        bash = art == "bash"
        if cmd in _CD:
            wechsle(cmd, args, bash)
            return
        if cmd in _POPD:
            basis[0] = stapel.pop() if stapel else None
            return
        if art == "bash":
            gefunden = _unix_ziele(cmd, args, basis[0])
        elif art == "ps":
            gefunden = _ps_ziele(cmd, args, basis[0], hinter_pipe)
        else:                           # cmd.exe: nur `mkdir`/`md` ohne Schalter
            gefunden = args if cmd in ("mkdir", "md") and not any(a.startswith("/") for a in args) else None
        if gefunden is None and programme is not None and cmd in schreiber:
            gefunden = list(_verlorene(cmd, args))
        for z in gefunden or ():
            merke(z, bash)

    def befehlswort(art, woerter):
        """Schluesselwoerter, Zuweisungen und Huellen (`sudo`, `timeout 5s`) vorn abstreifen."""
        if art == "ps" and woerter and woerter[0].startswith("$"):
            if len(woerter) > 1 and woerter[1] in ("=", "+="):
                return woerter[2:]
            m = _PS_ZUWEISUNG.match(woerter[0])
            if m:
                return ([m.group(1)] if m.group(1) else []) + woerter[1:]
        huelle, k = False, 0
        while k < len(woerter):
            w = woerter[k]
            if art == "bash" and (w in _SCHLUESSEL or scanner._ASSIGN.match(w)):
                k += 1
            elif huelle and (w.startswith("-") or scanner._DURATION.match(w)):
                k += 2 if w.lower() in scanner.VALUE_WRAPPER_OPTS else 1
            elif scanner._basename(w).lower() in scanner.WRAPPERS:
                if w == "command" and k + 1 < len(woerter) and _NACHSCHAU.fullmatch(woerter[k + 1]):
                    return []
                huelle, k = True, k + 1
            else:
                break
        return woerter[k:]

    def fuehre(art, woerter, umleitungen, trenner):
        davor, vorher[0] = vorher[0], trenner
        if art != "bash":
            for ziel in umleitungen:
                merke(ziel, False)
            ausfuehren(art, woerter, davor, trenner)
            return
        if woerter:
            zu[0] = None
        if davor not in ("&&", "||", "|") and not zu[0]:
            anfang[0] = (basis[0], list(stapel))
        bloecke_fuehren(woerter, davor, trenner)
        # `{ cd x; } > log`, `done > log`: die Umleitung gilt im Ordner vor dem Block.
        davor_block = zu[0] if zu[0] and all(w in _BLOCK_ZU for w in woerter) else None
        for ziel in umleitungen:
            merke(ziel, True, davor_block)
        ausfuehren(art, woerter, davor, trenner)
        if zu[0]:
            stand, _stapel, pipe, sicher, _anfang = zu[0]
            if pipe or trenner in ("|", "&"):       # der Block lief in einer Unter-Shell
                zurueck(zu[0])
                zu[0] = None
            elif not sicher and basis[0] != stand:
                basis[0] = None                     # ob der Block lief, ist offen
        if trenner == "&":
            zurueck(anfang[0])

    def ausfuehren(art, woerter, davor, trenner):
        woerter = befehlswort(art, woerter)
        if not woerter:
            return
        if programme is not None:
            sammle_programm(woerter)
        cmd = scanner._basename(woerter[0]).lower()
        if cmd.endswith(".exe"):
            cmd = cmd[:-4]
        if cmd in scanner.SHELL_INTERPRETERS:
            unter_shell(cmd, woerter[1:])
        elif art == "bash" and (trenner in ("|", "&") or davor == "|"):
            with kapsel():              # Teil einer Pipe oder Hintergrund: `cd` wirkt nur dort
                befehl(art, cmd, woerter[1:], davor == "|")
        else:
            befehl(art, cmd, woerter[1:], davor == "|")

    def sammle_programm(woerter):
        for k, w in enumerate(woerter):
            if _INTERPRETER.fullmatch(scanner._basename(w).lower()):
                for j in range(k + 1, len(woerter) - 1):
                    if woerter[j] in ("-c", "-e"):
                        programme.append(woerter[j + 1])
                        break
                return

    def unter_shell(cmd, rest):
        if cmd not in ("cmd", "pwsh", "powershell"):
            # Nur `bash`/`sh` mit genau diesen Schaltern fuehren den Text sicher aus (`-n` nicht).
            if cmd not in ("bash", "sh") or not any(rest[:len(f)] == f for f in _KIND_SCHALTER):
                return
        for j, arg in enumerate(rest[:-1]):
            if scanner._is_cmd_flag(arg, cmd) or (cmd == "cmd" and arg.lower() in ("/c", "/k", "//c", "//k")):
                art = "cmd" if cmd == "cmd" else "ps" if cmd in ("pwsh", "powershell") else "bash"
                folge = rest[j + 1:] if art != "bash" else rest[j + 1:j + 2]
                if len(folge) > 1:
                    folge = ['"%s"' % w if " " in w else w for w in folge]
                stand = len(ziele)
                try:
                    lies(" ".join(folge).replace(_LISTE, ",").replace(_UNKLAR, ""), art)
                except _Unklar:
                    del ziele[stand:]   # nur die Kind-Shell ist unlesbar
                return

    def lies(text, art):
        tiefe[0] += 1
        try:
            with kapsel():
                _Zerleger(text, art, fuehre, kapsel, block, tiefe[0]).liste()
        finally:
            tiefe[0] -= 1

    try:
        lies(befehl_text, "bash" if werkzeug == "Bash" else "ps")
    except _Unklar:
        return []
    return ziele


def _datei_ziel(pfad: str, basis):
    """Pfad eines Datei-Werkzeugs: woertlich (`$`, `*` sind hier Zeichen des Namens)."""
    return _anfuegen(pfad, basis) if pfad else None


def angelegte_ziele(werkzeug, eingabe, cwd) -> list:
    """Absolute Pfade, die der Aufruf anlegen wuerde (`eingabe` = tool_input). Loeschen und
    Verschiebe-Quellen zaehlen nicht."""
    if not isinstance(eingabe, dict):
        return []
    basis = str(cwd) if cwd else None
    if werkzeug in ("Write", "Edit", "MultiEdit"):
        roh = eingabe.get("file_path")
        pfade = [_datei_ziel(roh, basis)] if isinstance(roh, str) else []
    elif werkzeug in ("Bash", "PowerShell") and isinstance(eingabe.get("command"), str):
        pfade = [_aufloesen(roh, b, bash) for roh, b, bash in _sammle(eingabe["command"], werkzeug, basis)]
    else:
        return []
    return list(dict.fromkeys(p for p in pfade if p))


# --- Fehlformen --------------------------------------------------------------------

_CODE_SCHREIBT = re.compile(r"makedirs|mkdir|write_text|write_bytes|writeFile|open\([^)]*,\s*['\"][wax]")
_CODE_PFAD = re.compile(r"['\"](?:[A-Za-z]:)?/[A-Za-z]/[^'\"]*['\"]")


def _verschluckt(teil: str, bash: bool) -> bool:
    m = re.match(r"^[A-Za-z]([:\uf03a])", teil)
    rest = teil[2:] if m else teil
    if not rest:
        return False
    if m and (m.group(1) == _ERSATZ or bash):
        return True
    return rest.startswith("Users") and "AppData" in rest


def form_befund(befehl, werkzeug):
    """"schraegstrich-verloren" | "laufwerk-als-ordner" | None. Bei Datei-Werkzeugen ist `befehl`
    der Pfad."""
    bash = werkzeug == "Bash"
    shell = werkzeug in ("Bash", "PowerShell")
    programme = []
    ziele = [roh for roh, _basis, _bash in _sammle(befehl, werkzeug, None, programme)] if shell else [befehl]
    for ziel in ziele:
        if any(_verschluckt(t, bash) for t in re.split(r"[\\/]", ziel)):
            return "schraegstrich-verloren"
    for ziel in ziele:
        z = ziel.replace("\\", "/")
        if re.match(r"^[A-Za-z]:/+[A-Za-z](/|$)", z) or (not bash and re.match(r"^/[A-Za-z]/", z)):
            return "laufwerk-als-ordner"
    # Pfade in Programm-Code wandelt Git-Bash nicht um: `/d/x` wird dort zu `<Laufwerk>/d/x`.
    if any(_CODE_SCHREIBT.search(p) and _CODE_PFAD.search(p) for p in programme):
        return "laufwerk-als-ordner"
    return None


# --- Protokoll ---------------------------------------------------------------------

def _zeit(wann: datetime.datetime) -> str:
    return wann.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _schreibe(art, pfad, felder) -> bool:
    if art not in ARTEN:
        raise ValueError("Unbekannte Protokoll-Art: %r" % art)
    unbekannt = set(felder) - set(_FELDER) - {"meldung"}
    if unbekannt:
        raise TypeError("Unbekannte Protokoll-Felder: %s" % ", ".join(sorted(unbekannt)))
    zeile = {"v": 1, "zeit": _zeit(datetime.datetime.now(datetime.timezone.utc)), "art": art, "pfad": pfad}
    zeile.update(dict.fromkeys(_FELDER))
    zeile.update(felder)
    return _lade("scripts.ablage_zustand").anhaengen(PROTOKOLL, zeile, timeout=_SCHLOSS_S)


def protokoll_schreiben(art, pfad, **felder) -> None:
    """Eine Zeile in den Merkzettel; ein Schreib-Ausfall wird gemeldet und bricht nichts ab."""
    _schreibe(art, pfad, felder)


def protokoll_lesen(seit=None) -> list:
    """Alle Zeilen (ab `seit`: datetime oder Zeit-Text wie im Protokoll); kaputte uebersprungen."""
    if isinstance(seit, datetime.datetime):
        seit = _zeit(seit)
    try:
        with open(_lade("scripts.ablage_zustand").pfad(PROTOKOLL), "rb") as fh:
            roh = fh.read().splitlines()
    except FileNotFoundError:
        return []
    erg = []
    for zeile in roh:
        try:
            d = json.loads(zeile.decode("utf-8"))
        except ValueError:
            continue
        if isinstance(d, dict) and (seit is None or str(d.get("zeit", "")) >= seit):
            erg.append(d)
    return erg


# --- Texte und CLI -----------------------------------------------------------------

def _anzeige(pfad: str) -> str:
    return pfad.replace("\\", "/")


def start_text() -> str:
    """Kurztext fuer den Sitzungs-Start: nur vorhandene Orte, hoechstens `TEXT_ZEILEN` Zeilen."""
    zeilen = ["Orts-Liste: Dateien an den vorgesehenen Ort; ganz oben nichts Neues, das nicht gelistet ist."]
    for zweck in ZWECKE:
        try:
            ordner = zweck_ordner(zweck, anlegen=False)
        except OrteFehler:
            continue                    # nicht erreichbar: Ort weglassen, nie ersetzen
        if os.path.isdir(ordner):
            zeilen.append("- %s: %s" % (zweck, _anzeige(ordner)))
    zeilen.append('Abweichung: `python scripts/orte.py grund <pfad> "<Grund>"`; '
                  'aufgehalten: `python scripts/orte.py aufgehalten "<was>"`.')
    for zone, eintraege in zonen():
        if os.path.isdir(zone):
            namen = dict.fromkeys(e["name"] for e in eintraege)
            zeilen.append("Oben in %s: %s" % (_anzeige(zone), ", ".join(namen)))
    if len(zeilen) > TEXT_ZEILEN:
        zeilen = zeilen[:TEXT_ZEILEN - 1] + [_WEITERE]
    return "\n".join(zeilen)


def _zeigen() -> str:
    liste = laden()
    zeilen = ["Zwecke:"]
    for zweck in ZWECKE:
        try:
            zeilen.append("  %-10s %s" % (zweck, _anzeige(zweck_ordner(zweck, anlegen=False))))
        except OrteFehler as exc:
            zeilen.append("  %-10s FEHLT: %s" % (zweck, exc))
    zeilen.append("Zonen (oben erlaubt):")
    for zone, eintraege in zonen(liste):
        zeilen.append("  %s" % _anzeige(zone))
        zeilen += ["    %-40s %s" % (e["name"], e["grund"]) for e in eintraege]
    return "\n".join(zeilen)


def main(argv=None) -> int:
    for strom in (sys.stdout, sys.stderr):      # cp1252-Konsole kennt nicht jeden Datei-Namen
        if hasattr(strom, "reconfigure"):
            strom.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Orts-Liste lesen und Abweichungen vermerken")
    sub = ap.add_subparsers(dest="befehl", required=True)
    sub.add_parser("zeigen", help="ganze Liste")
    sub.add_parser("text", help="Kurztext fuer den Sitzungs-Start")
    g = sub.add_parser("grund", help="Grund fuer eine Abweichung nachreichen")
    g.add_argument("pfad")
    g.add_argument("grund")
    h = sub.add_parser("aufgehalten", help="die Ordnung hat eine Arbeit aufgehalten")
    h.add_argument("was")
    a = ap.parse_args(argv)
    try:
        if a.befehl == "zeigen":
            print(_zeigen())
        elif a.befehl == "text":
            print(start_text())
        else:
            pfad = os.path.abspath(a.pfad) if a.befehl == "grund" else None
            text = a.grund if a.befehl == "grund" else a.was
            if not _schreibe(a.befehl, pfad, {"grund": text, "cwd": os.getcwd()}):
                print("FEHLER: nicht vermerkt", file=sys.stderr)
                return 1
            print("vermerkt: %s" % a.befehl)
    except OrteFehler as exc:
        print("FEHLER: %s" % exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
