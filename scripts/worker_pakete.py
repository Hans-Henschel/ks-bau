#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Worker-Routine `pakete` (SYS-WORKER-01 W5-E1, #1900): Sicherheitsluecken und Veraltetes in den Paketlisten.

Liest die sechs Python-Listen (`requirements-ci-hosted.txt`, `requirements-stack.txt`,
`requirements-stack.lock.txt`, `requirements-adapter.txt`, `requirements-worker.txt`,
`requirements-eingabe.txt`) und die npm-Sperrdatei `package-lock.json`.
Listen, npm-Dateien und Import-Belege kommen aus dem Repo, in dem dieses Skript liegt; nur der Auftrag
`docs/worker/pakete.md` kommt vom Rechner-Text-Ort (ohne Schalter: Werkstatt). Fehlt eine Datei an ihrem Ort, bricht der Lauf ab.
Die Listen kommen aus `origin/main` (`git show`), nicht aus dem Arbeitsbaum, und werden in einen Temp-Ordner
ausserhalb von Werkzeug-Repo, Text-Ort und Werkstatt kopiert; dort laufen `pip-audit` und `npm audit`. Mit `--nur-pruefen` (Probelauf
des Starters) kommen Listen und Auftrag aus dem jeweiligen Arbeitsbaum. Das Skript liest nur: keine Liste wird
geaendert, nichts installiert, nichts auf GitHub geschrieben.

Aufruf: python scripts/worker_pakete.py [--json] [--nur-pruefen] [--listen <Datei> ...]
`--listen` ersetzt die sechs Python-Listen (nur fuer Tests; Dateien aus dem Arbeitsbaum, npm-Teil bleibt).

Pruefumgebung fuer `pip-audit`: `%LOCALAPPDATA%\\ks-worker-venv` (Ueberschreibung: Umgebungsvariable
`KS_PIPAUDIT_PYTHON` = Pfad zum Python dieser Umgebung); Einrichtung siehe `EINRICHTUNG` und docs/tech/SCRIPTS.md.

Der npm-Teil laeuft nur, wenn der Kopf von `docs/worker/pakete.md` `npm: ja` traegt (`nein` schaltet ihn ab,
alles andere ist ein Fehler).

Ausgabe (`--json`, genau ein Objekt auf stdout): `routine, nur_pruefen, stand, zaehlung, geraeumt (immer leer),
uebersprungen (immer leer), melden, mit_abhaengigkeit, updates, warnungen`. Jeder Sicherheitsfund (je Kennung ein
Eintrag `{nr: 0, grund: "sicherheit", detail: "<paket>==<version>:<ID>", ..., stufe, belege}`, `detail` =
Wiederholungsschluessel des Starters) wird in drei Stufen sortiert (#2590, Mini #1839):
  "1" = direkt gepinnt in einer handgepflegten Liste (`DIREKT_LISTEN`, npm: `package.json`),
  "2" = sein Modul wird im Betriebs-Code importiert (`git grep`, ohne `_archive`; Treffer unter `tests/` sind
        nur Beleg und machen keine Stufe 2),
  "ungeklaert" = Paket->Modul-Zuordnung nur geraten und kein Betriebs-Import gefunden (zaehlt als Handlungsbedarf),
  "3" = nur Mit-Abhaengigkeit.
`melden` = Stufe 1, 2 und ungeklaert; `mit_abhaengigkeit` = alle Stufe-3-Eintraege vollstaendig (gleiches Format,
loesen keine Marke aus); `zaehlung.stufen` zaehlt alle vier, Summe = alle Funde. Kein Fund verschwindet.
`updates` = neuere Versionen (loesen nie eine Marke aus).

Paket->Modulnamen liefert `importlib.metadata.packages_distributions()` im Python des Runner-venvs
(`RUNNER_PYTHON`, Ueberschreibung Umgebungsvariable `KS_RUNNER_PYTHON`); fehlt es, bricht der Lauf laut ab.

Exit 0 = Lauf durchgelaufen (auch mit Funden, Warnungen oder null Befunden). Exit 1 = Lauf-Fehler mit
`ABBRUCH: ...` auf stderr und ohne JSON. Kein Wiederholen, kein Ersatzweg, kein Teilbericht; der einzige
gefangene Fall ist HTTP 404 bei PyPI (Systemgrenze: privates/zurueckgezogenes Paket) und wird zur Warnung.
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

try:
    from packaging.version import InvalidVersion, Version
    PACKAGING_FEHLT = None
except ImportError as _exc:          # laut statt Traceback: main() meldet es als ABBRUCH
    InvalidVersion = Version = None
    PACKAGING_FEHLT = str(_exc)

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

import worker_start
import wurzeln  # noqa: E402  (Archiv-Name)

_REPO = worker_start.werkstatt_wurzel()  # Auftrags-Ort (Werkstatt): nur docs/worker/*
_WERKZEUG = _HERE.parent                 # Repo des Skripts: Listen, npm-Dateien, Import-Suche

ROUTINE = "pakete"
LISTEN = ("requirements-ci-hosted.txt", "requirements-stack.txt",
          "requirements-stack.lock.txt", "requirements-adapter.txt", "requirements-worker.txt",
          "requirements-eingabe.txt")
NPM_SPERRE = "package-lock.json"
NPM_PAKET = "package.json"
AUFTRAG_REL = "docs/worker/pakete.md"
PIP_AUDIT_VERSION = "2.10.1"          # Plan Pipeline-Werte: gemessen 2026-11-14; Abweichung = Warnung
PIP_AUDIT_ZEITLIMIT = 60              # Sekunden, `pip-audit --timeout` (Plan Pipeline-Werte: Bestandswert GH_ZEITLIMIT)
PYPI_ZEITLIMIT = 60                   # Sekunden je blockierender Operation, `urlopen(timeout=...)`
SKIP_NICHT_BEI_PYPI = "Dependency not found on PyPI"   # skip_reason von pip-audit bei PyPI-404
LINK_SCHLUESSEL = ("change", "release", "history", "news")
PIN_RE = re.compile(r"^([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)==(\S+)$")
EINRICHTUNG = ('python -m venv "%LOCALAPPDATA%\\ks-worker-venv"\n'
               '"%LOCALAPPDATA%\\ks-worker-venv\\Scripts\\python.exe" -m pip install pip-audit==' + PIP_AUDIT_VERSION)
# Stufen-Sortierung (#2590): handgepflegte Listen = Direkt-Pin. Freeze-/Sperr-Dateien (requirements-ci-hosted.txt,
# requirements-stack.lock.txt, package-lock.json) zaehlen nicht.
DIREKT_LISTEN = ("requirements-stack.txt", "requirements-adapter.txt", "requirements-worker.txt",
                 "requirements-eingabe.txt")
STUFEN = ("1", "2", "ungeklaert", "3")
HANDLUNG_STUFEN = ("1", "2", "ungeklaert")
BELEG_KAPPE = 5                       # Belege je Art im Eintrag (Rest nur gezaehlt); Grund: Berichtslaenge
RUNNER_PYTHON = Path(r"C:\ks-runner-py\Scripts\python.exe")   # Runner-venv (requirements-ci-hosted.txt = sein Freeze)
MODUL_KARTE_CODE = ("import importlib.metadata as m, json, sys; "
                    "json.dump(m.packages_distributions(), sys.stdout)")
IMPORT_GREP = r"^[[:space:]]*(import|from)[[:space:]]+[A-Za-z_.]"
# Langform: die Kurzform ':!_archive' lehnt git ab ("Unimplemented pathspec magic '_'", gemessen 2026-11-19)
IMPORT_PFADE = ("*.py", ":(exclude)" + wurzeln.ARCHIV_ORDNER, ":(exclude)**/" + wurzeln.ARCHIV_ORDNER + "/**")
NAME_RE = re.compile(r"^([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)\s*(\[[^\]]*\])?\s*(.*)$")
IMPORT_RE = re.compile(r"^\s*import\s+(.+)$")
FROM_RE = re.compile(r"^\s*from\s+(\S+)\s+import\b")
NPM_HINWEIS = "kein eigener JS-Code im Repo: npm-Pakete sind Stufe 1 (package.json) oder 3"


class Abbruch(Exception):
    """Lauf-Fehler mit Klartext: `ABBRUCH: <Text>` auf stderr, Exit 1, keine JSON."""


# --------------------------------------------------------------------------- #
# Kleine Helfer
# --------------------------------------------------------------------------- #
def norm(name):
    """PyPI-Namensnorm (PEP 503): Gross/klein und `-_.` gleich; Schluessel und Melde-Name."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _ende(text, n=400):
    return (text or "").strip()[-n:] or "(keine Ausgabe)"


def _lauf(argv, cwd=None):
    try:
        return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              cwd=str(cwd) if cwd else None, stdin=subprocess.DEVNULL)
    except FileNotFoundError as exc:
        raise Abbruch("Programm nicht gefunden: %s" % argv[0]) from exc


def json_objekt(rc, out, err, was, schluessel):
    """JSON-Objekt aus stdout. Massstab ist die lesbare JSON, nicht der Exit-Code: `pip-audit` und
    `npm audit` enden bei Funden mit Exit 1 (gemessen) - das ist der Normalfall."""
    text = (out or "").strip()
    if text:
        try:
            daten = json.loads(text)
        except ValueError:
            daten = None
        if isinstance(daten, dict) and schluessel in daten:
            return daten
    raise Abbruch("%s lieferte keine lesbare JSON-Ausgabe (Exit %s): %s" % (was, rc, _ende(err or out)))


# --------------------------------------------------------------------------- #
# Aussen-Huelle (alles, was Prozess, Git oder Netz beruehrt; Tests ersetzen die Methoden)
# --------------------------------------------------------------------------- #
class Aussen:
    def __init__(self, root=None):
        self.root = Path(root) if root else _WERKZEUG
        from worker_werte import text_wurzel
        self.auftrag_root = text_wurzel(_REPO)

    def lesen(self, rel, aus_arbeitsbaum):
        """Dateitext: normal `git show origin/main:<rel>`, mit `aus_arbeitsbaum` aus dem Arbeitsbaum.

        Nur der Auftrag (AUFTRAG_REL) bekommt die Werte eingesetzt; Paketlisten bleiben roh.
        Fehlender Wert: Abbruch mit Name und Ort zum Eintragen, nie halbfertiger Text.
        """
        root = self.auftrag_root if rel == AUFTRAG_REL else self.root
        if aus_arbeitsbaum:
            pfad = root / rel
            if not pfad.is_file():
                raise Abbruch("Datei %s fehlt im Arbeitsbaum" % rel)
            text = pfad.read_text(encoding="utf-8")
        else:
            p = _lauf(["git", "show", "origin/main:" + rel], root)
            if p.returncode != 0:
                raise Abbruch("Datei %s fehlt in origin/main (git show Exit %d): %s"
                              % (rel, p.returncode, _ende(p.stderr)))
            text = p.stdout
        if rel != AUFTRAG_REL:
            return text
        import worker_werte
        try:
            return worker_werte.einsetzen(text, rel)
        except worker_werte.WorkerFehler as exc:
            raise Abbruch("Auftrag %s: %s" % (rel, exc)) from exc

    # -- pip-audit ---------------------------------------------------------
    def pruef_python(self):
        ueber = os.environ.get("KS_PIPAUDIT_PYTHON")
        if ueber:
            return Path(ueber)
        la = os.environ.get("LOCALAPPDATA")
        if not la:
            raise Abbruch("pip-audit: weder KS_PIPAUDIT_PYTHON noch LOCALAPPDATA gesetzt; Einrichtung:\n"
                          + EINRICHTUNG)
        unter = ("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")
        return Path(la).joinpath("ks-worker-venv", *unter)

    def pip_audit_version(self):
        py = self.pruef_python()
        fehlt = "pip-audit fehlt (Pruefumgebung %s); einmalig einrichten:\n%s" % (py, EINRICHTUNG)
        if not py.is_file():
            raise Abbruch(fehlt)
        p = _lauf([str(py), "-m", "pip_audit", "--version"])
        if p.returncode != 0:
            raise Abbruch("%s\nAntwort: %s" % (fehlt, _ende(p.stderr or p.stdout)))
        teile = (p.stdout or "").split()
        return teile[-1] if teile else ""

    def audit_python(self, liste):
        p = _lauf([str(self.pruef_python()), "-m", "pip_audit", "-r", str(liste), "--no-deps",
                   "--disable-pip", "--format", "json", "--progress-spinner", "off",
                   "--timeout", str(PIP_AUDIT_ZEITLIMIT)])
        return json_objekt(p.returncode, p.stdout, p.stderr, "pip-audit %s" % Path(liste).name, "dependencies")

    # -- npm ---------------------------------------------------------------
    def npm_pfad(self):
        return shutil.which("npm")

    def audit_npm(self, ordner):
        p = _lauf([self.npm_pfad(), "audit", "--json", "--package-lock-only"], ordner)
        return json_objekt(p.returncode, p.stdout, p.stderr, "npm audit", "vulnerabilities")

    def npm_outdated(self, ordner):
        p = _lauf([self.npm_pfad(), "outdated", "--json"], ordner)
        if not (p.stdout or "").strip() and p.returncode == 0:
            return {}
        try:
            daten = json.loads(p.stdout)
        except ValueError:
            daten = None
        if not isinstance(daten, dict) or (set(daten) == {"error"} and isinstance(daten["error"], dict)):
            raise Abbruch("npm outdated lieferte keine lesbare JSON-Ausgabe (Exit %s): %s"
                          % (p.returncode, _ende(p.stderr or p.stdout)))
        return daten

    # -- PyPI --------------------------------------------------------------
    def pypi_json(self, name):
        url = "https://pypi.org/pypi/%s/json" % urllib.parse.quote(name)
        with urllib.request.urlopen(url, timeout=PYPI_ZEITLIMIT) as antwort:  # noqa: S310 - Fester HTTPS-Host pypi.org, Paketname URL-kodiert
            return json.loads(antwort.read().decode("utf-8"))

    # -- Stufen-Sortierung (#2590) -----------------------------------------
    def import_fundstellen(self, aus_arbeitsbaum):
        """Import-Zeilen aller `.py` ohne `_archive`: Liste (datei, zeile, text). Ein `git grep`-Aufruf gegen
        `origin/main`, mit `aus_arbeitsbaum` gegen den Arbeitsbaum. Exit 1 ohne Ausgabe = kein Treffer."""
        rev = [] if aus_arbeitsbaum else ["origin/main"]
        p = _lauf(["git", "-c", "core.quotePath=false", "grep", "-n", "-I", "-E", IMPORT_GREP, *rev,
                   "--", *IMPORT_PFADE], self.root)
        if p.returncode == 1 and not (p.stdout or "").strip() and not (p.stderr or "").strip():
            return []
        if p.returncode != 0:
            raise Abbruch("git grep (Import-Inventar) Exit %d: %s" % (p.returncode, _ende(p.stderr or p.stdout)))
        vorsatz = "origin/main:" if rev else ""
        treffer = []
        for zeile in p.stdout.splitlines():
            if vorsatz:
                if not zeile.startswith(vorsatz):
                    raise Abbruch("git grep: Zeile ohne Vorsatz %r: %r" % (vorsatz, zeile[:200]))
                zeile = zeile[len(vorsatz):]
            teile = zeile.split(":", 2)
            if len(teile) != 3 or not teile[1].isdigit():
                raise Abbruch("git grep: Zeile nicht lesbar (datei:zeile:text erwartet): %r" % zeile[:200])
            treffer.append((teile[0], int(teile[1]), teile[2]))
        return treffer

    def runner_python(self):
        ueber = os.environ.get("KS_RUNNER_PYTHON")
        return Path(ueber) if ueber else RUNNER_PYTHON

    def paket_module(self):
        """`packages_distributions()` des Runner-venvs: {modul: [verteilung, ...]} (ein Kindprozess)."""
        py = self.runner_python()
        if not py.is_file():
            raise Abbruch("Runner-Python fehlt: %s. Die Stufen-Sortierung liest Paket->Modulnamen aus dem Runner-venv "
                          "(dessen pip freeze ist requirements-ci-hosted.txt). Anderer Ort: Umgebungsvariable "
                          "KS_RUNNER_PYTHON = Pfad zu dessen python.exe." % py)
        p = _lauf([str(py), "-c", MODUL_KARTE_CODE])
        if p.returncode != 0:
            raise Abbruch("Runner-Python %s: packages_distributions() Exit %d: %s"
                          % (py, p.returncode, _ende(p.stderr or p.stdout)))
        try:
            daten = json.loads(p.stdout)
        except ValueError as exc:
            raise Abbruch("Runner-Python %s: Modul-Karte keine lesbare JSON: %s" % (py, _ende(p.stdout))) from exc
        if not isinstance(daten, dict) or not all(
                isinstance(k, str) and isinstance(v, list) and all(isinstance(x, str) for x in v)
                for k, v in daten.items()):
            raise Abbruch("Runner-Python %s: Modul-Karte ist kein Objekt {modul: [verteilung]}" % py)
        return daten


# --------------------------------------------------------------------------- #
# Reine Auswertung (kein Netz, kein Prozess)
# --------------------------------------------------------------------------- #
def pins_lesen(liste, text):
    """`name==version` je Zeile; Kommentar (`#`) und Leerzeile entfallen, alles andere ist ein Fehler."""
    pins = []
    for nr, zeile in enumerate(text.splitlines(), start=1):
        s = zeile.strip()
        if not s or s.startswith("#"):
            continue
        m = PIN_RE.match(s)
        if not m:
            raise Abbruch("%s Zeile %d ist kein Pin 'name==version': %r" % (liste, nr, zeile))
        pins.append((m.group(1), m.group(2)))
    return pins


# --------------------------------------------------------------------------- #
# Stufen-Sortierung (#2590): Direkt-Pin · Import im Betriebs-Code · nur Mit-Abhaengigkeit
# --------------------------------------------------------------------------- #
def direkt_namen_lesen(liste, text):
    """Paketnamen (PyPI-Norm) einer handgepflegten Liste; Versionsangabe beliebig (`==`, `>=`, keine, Marker).
    Kommentar und Leerzeile entfallen; Optionen (`-r`, `-e`, ...) oder unlesbare Zeilen enden laut."""
    namen = set()
    for nr, zeile in enumerate(text.splitlines(), start=1):
        s = zeile.split(" #", 1)[0].strip()
        if not s or s.startswith("#"):
            continue
        m = NAME_RE.match(s)
        rest = m.group(3).strip() if m else None
        if not m or (rest and rest[0] not in "=<>!~;"):
            raise Abbruch("%s Zeile %d: kein Paketname lesbar: %r" % (liste, nr, zeile))
        namen.add(norm(m.group(1)))
    return namen


def npm_direkt_lesen(text):
    """Namen aus `dependencies` und `devDependencies` von package.json."""
    try:
        daten = json.loads(text)
    except ValueError as exc:
        raise Abbruch("%s unlesbar: %s" % (NPM_PAKET, exc)) from exc
    if not isinstance(daten, dict):
        raise Abbruch("%s ist kein Objekt" % NPM_PAKET)
    namen = set()
    for feld in ("dependencies", "devDependencies"):
        teil = daten.get(feld, {})
        if not isinstance(teil, dict):
            raise Abbruch("%s: '%s' ist kein Objekt" % (NPM_PAKET, feld))
        namen.update(teil)
    return namen


def module_je_paket(karte):
    """{modul: [verteilung]} (packages_distributions) umgedreht zu {norm(verteilung): [modul, ...]}."""
    je = {}
    for modul, verteilungen in karte.items():
        for v in verteilungen:
            je.setdefault(norm(v), set()).add(modul)
    return {k: sorted(v) for k, v in je.items()}


def fundstellen_art(datei):
    """'archiv' (zaehlt nie), 'tests' (nur Beleg) oder 'betrieb'."""
    teile = datei.replace("\\", "/").split("/")
    if wurzeln.ARCHIV_ORDNER in teile:
        return "archiv"
    name = teile[-1]
    if "tests" in teile or name.startswith("test_") or name == "conftest.py":
        return "tests"
    return "betrieb"


def import_module(text):
    """Oberste Modulnamen einer Import-Zeile; relative `from .` und Nicht-Bezeichner entfallen."""
    m = FROM_RE.match(text)
    if m:
        mod = m.group(1)
        if mod.startswith("."):
            return []
        top = mod.split(".")[0]
        return [top] if top.isidentifier() else []
    m = IMPORT_RE.match(text)
    if not m:
        return []
    module = []
    for teil in m.group(1).split("#", 1)[0].replace("(", " ").replace(")", " ").replace("\\", " ").split(","):
        woerter = teil.split()
        if woerter:
            top = woerter[0].split(".")[0]
            if top.isidentifier() and top not in module:
                module.append(top)
    return module


def import_inventar(treffer):
    """Aus (datei, zeile, text): {modul: {"betrieb": ["datei:zeile", ...], "tests": [...]}}; `_archive` entfaellt."""
    inv = {}
    for datei, zeile, text in sorted(treffer):
        art = fundstellen_art(datei)
        if art == "archiv":
            continue
        for modul in import_module(text):
            inv.setdefault(modul, {"betrieb": [], "tests": []})[art].append("%s:%d" % (datei, zeile))
    return inv


def _gekappt(belege):
    """Belegliste je Art auf BELEG_KAPPE gekappt, Gesamtzahl je Art in `anzahl`."""
    aus = {art: werte[:BELEG_KAPPE] for art, werte in belege.items()}
    aus["anzahl"] = {art: len(werte) for art, werte in belege.items()}
    return aus


def stufen_sortieren(melden, inventar):
    """Jedem Fund `stufe` und `belege` geben; Rueckgabe (melden Stufe 1/2/ungeklaert, mit_abhaengigkeit, stufen,
    warnungen). inventar: {"direkt": {norm: [listen]}, "npm_direkt": {name: [package.json]},
    "module": {norm(verteilung): [modul]}, "importe": {modul: {"betrieb": [...], "tests": [...]}}}."""
    handlung, mit, warnungen, geraten_gewarnt = [], [], [], set()
    stufen = {s: 0 for s in STUFEN}
    for f in melden:
        e = dict(f)
        if e["quelle"] == "npm audit":
            direkt = list(inventar["npm_direkt"].get(e["paket"], []))
            e["stufe"] = "1" if direkt else "3"
            e["belege"] = dict(_gekappt({"direkt": direkt, "betrieb": [], "tests": [], "module": []}),
                               hinweis=NPM_HINWEIS)
        else:
            direkt = list(inventar["direkt"].get(e["paket"], []))
            module = inventar["module"].get(e["paket"])
            e["zuordnung"] = "metadaten" if module else "geraten"
            if not module:
                module = [e["paket"].replace("-", "_")]
                if e["paket"] not in geraten_gewarnt:
                    geraten_gewarnt.add(e["paket"])
                    warnungen.append({"text": "%s: nicht in der Modul-Karte des Runner-venvs; Modulname geraten (%s)"
                                      % (e["paket"], module[0]), "paket": e["paket"]})
            betrieb, tests = [], []
            for modul in module:
                stellen = inventar["importe"].get(modul) or {}
                betrieb += stellen.get("betrieb", [])
                tests += stellen.get("tests", [])
            if direkt:
                e["stufe"] = "1"
            elif betrieb:
                e["stufe"] = "2"
            elif e["zuordnung"] == "geraten":
                e["stufe"] = "ungeklaert"
            else:
                e["stufe"] = "3"
            e["belege"] = _gekappt({"direkt": direkt, "betrieb": sorted(set(betrieb)),
                                    "tests": sorted(set(tests)), "module": list(module)})
        stufen[e["stufe"]] += 1
        (handlung if e["stufe"] in HANDLUNG_STUFEN else mit).append(e)
    if sum(stufen.values()) != len(melden) or len(handlung) + len(mit) != len(melden):
        raise Abbruch("Stufen-Summe %d (melden %d + mit_abhaengigkeit %d) ungleich Fundzahl %d"
                      % (sum(stufen.values()), len(handlung), len(mit), len(melden)))
    return handlung, mit, stufen, warnungen


def _versionen_sortiert(werte):
    def schl(w):
        try:
            return (0, Version(w), w)
        except InvalidVersion:
            return (1, Version("0"), w)
    return sorted(werte, key=schl)


def python_funde(audits):
    """Je (Paket, Version, Kennung) ein Eintrag; Doppelzeilen und gleiche Kennung in mehreren Listen werden
    zusammengefuehrt. Rueckgabe: (melden, je_liste_funde, warnungen)."""
    fund, je_liste, warnungen = {}, {}, []
    for liste, daten in audits.items():
        je_liste[liste] = set()
        deps = daten.get("dependencies")
        if not isinstance(deps, list):
            raise Abbruch("pip-audit %s: 'dependencies' ist keine Liste (%r)" % (liste, type(deps).__name__))
        for dep in deps:
            if not isinstance(dep, dict) or not isinstance(dep.get("name"), str):
                raise Abbruch("pip-audit %s: Eintrag ohne Namen: %r" % (liste, dep))
            if "skip_reason" in dep:
                # pip-audit (2.10.1, _service/pypi.py:81-85) ueberspringt bei fest gepinnten Listen nur Pakete, die
                # PyPI nicht kennt: wie PyPI-404 eingeschraenkt (W11-Fix S1), kein Lauf-Abbruch. Jeder andere
                # Grund (editierbar, URL ohne Version, ...) ist hier nicht zu erwarten und endet laut.
                if not str(dep["skip_reason"]).startswith(SKIP_NICHT_BEI_PYPI):
                    raise Abbruch("pip-audit %s: %s uebersprungen aus unerwartetem Grund: %s"
                                  % (liste, dep["name"], dep["skip_reason"]))
                warnungen.append({"text": "pip-audit hat %s in %s nicht geprueft: %s"
                                  % (dep["name"], liste, dep["skip_reason"])})
                continue
            if not isinstance(dep.get("version"), str) or not isinstance(dep.get("vulns"), list):
                raise Abbruch("pip-audit %s: Eintrag %s ohne 'version' oder 'vulns' (Liste): unvollstaendiges Format"
                              % (liste, dep["name"]))
            paket = norm(dep["name"])
            for v in dep["vulns"]:
                if not isinstance(v, dict) or not v.get("id"):
                    raise Abbruch("pip-audit %s: Fund ohne Kennung bei %s" % (liste, dep["name"]))
                schluessel = (paket, dep["version"], v["id"])
                e = fund.setdefault(schluessel, {"behoben_ab": set(), "listen": set()})
                e["behoben_ab"].update(v.get("fix_versions") or [])
                e["listen"].add(liste)
                je_liste[liste].add(schluessel)
    melden = []
    for (paket, version, kennung), e in sorted(fund.items()):
        behoben = _versionen_sortiert(e["behoben_ab"])
        melden.append({"nr": 0, "grund": "sicherheit", "detail": "%s==%s:%s" % (paket, version, kennung),
                       "paket": paket, "version": version, "id": kennung,
                       "behoben_ab": behoben, "fix_hauptsprung": _fix_hauptsprung(paket, version, behoben, warnungen),
                       "listen": sorted(e["listen"]), "quelle": "pip-audit"})
    return melden, {l: len(s) for l, s in je_liste.items()}, warnungen


def _fix_hauptsprung(paket, version, behoben, warnungen):
    """W13 E1: wahr, wenn behoben_ab nicht leer ist und KEINE behebende Version die Hauptversion des Pins hat.
    Nicht vergleichbarer Versionstext: falsch plus Warnung (kein Fallback, sichtbar)."""
    if not behoben:
        return False
    # Erst ALLE Eintraege auf Lesbarkeit pruefen (je unlesbarem eine Warnung), dann rechnen.
    texte = [version] + list(behoben)
    lesbar = []
    for text in texte:
        try:
            lesbar.append(Version(text))
        except (InvalidVersion, TypeError) as exc:
            warnungen.append({"text": "%s: Version %r nicht vergleichbar (Pin %s, behoben_ab %s, %s)"
                              % (paket, text, version, ", ".join(str(b) for b in behoben), exc),
                              "paket": paket, "pin": version})
    if len(lesbar) != len(texte):
        return False
    return all(v.major != lesbar[0].major for v in lesbar[1:])


def pin_abweichungen(pins, warnungen=None):
    """W13 E2: Pakete, die in mindestens zwei Listen verschieden gepinnt sind. Nur ein Hinweis, kein Fund.
    pins: {liste: [(name, version)]}. Rueckgabe: [{paket, versionen: {liste: version}, hauptsprung}] nach Paketname.
    Nicht vergleichbare Versionen: hauptsprung falsch, dazu eine sichtbare Warnung in `warnungen` (kein Abbruch)."""
    je_paket = {}
    for liste, eintraege in pins.items():
        for name, version in eintraege:
            je_paket.setdefault(norm(name), {})[liste] = version
    ergebnis = []
    for paket, versionen in sorted(je_paket.items()):
        if len(versionen) < 2 or len(set(versionen.values())) < 2:
            continue
        try:
            haupt = len({Version(v).major for v in versionen.values()}) > 1
        except InvalidVersion as exc:
            haupt = False
            if warnungen is not None:
                warnungen.append({"text": "%s: Pin-Versionen nicht vergleichbar (%s; InvalidVersion: %s)"
                                  % (paket, ", ".join("%s %s" % (k, v) for k, v in sorted(versionen.items())), exc),
                                  "paket": paket})
        ergebnis.append({"paket": paket, "versionen": dict(versionen), "hauptsprung": haupt})
    return ergebnis


def npm_funde(audit, sperre_text):
    """Je Paket mit eigenem Befund (`via` mit Objekt) ein Eintrag je Kennung; reine Folge-Pakete zaehlen nur.
    Rueckgabe: (melden, betroffen, eigen, folge).

    Die installierten Versionen stehen in `nodes` des npm-Eintrags und in `packages[<node>].version` der
    Sperrdatei. Hat ein Paket mit eigenem Befund mehr als eine Version, ist die Zuordnung Kennung -> Version
    nicht eindeutig: `via[].range` gaebe sie her, der Python-Nachbau von npm-SemVer war aber fehlerhaft
    (W5-Audit R2), also wird nicht ausgewertet, sondern laut abgebrochen (W5-Audit R3). Eine Kennung ohne
    auswertbare `url`/`source` endet ebenfalls laut."""
    try:
        pakete = (json.loads(sperre_text).get("packages")) or {}
    except (ValueError, AttributeError) as exc:
        raise Abbruch("%s unlesbar: %s" % (NPM_SPERRE, exc)) from exc
    melden, eigen, folge = [], 0, 0
    for name, e in sorted(audit["vulnerabilities"].items()):
        via = e.get("via") if isinstance(e, dict) else None
        if not isinstance(via, list) or not via or not all(isinstance(v, (dict, str)) for v in via):
            raise Abbruch("npm audit: Eintrag %s ohne lesbares 'via' (nicht leer, Liste aus Texten/Objekten)" % name)
        befunde = [v for v in via if isinstance(v, dict)]
        if not befunde:               # alle via-Elemente sind Texte: reines Folge-Paket
            folge += 1
            continue
        eigen += 1
        nodes = e.get("nodes")
        if not isinstance(nodes, list) or not nodes:
            raise Abbruch("npm audit: Eintrag %s ohne 'nodes'" % name)
        versionen = set()
        for n in nodes:
            if n not in pakete or not pakete[n].get("version"):
                raise Abbruch("npm audit nennt %s in %s, der Eintrag fehlt in %s" % (name, n, NPM_SPERRE))
            versionen.add(pakete[n]["version"])
        if len(versionen) > 1:
            raise Abbruch("npm: %s hat mehrere installierte Versionen (%s); Zuordnung Kennung->Version nicht "
                          "eindeutig; SemVer-Auswertung nicht gebaut (W5-Audit R3)"
                          % (name, ", ".join(sorted(versionen))))
        version = next(iter(versionen))
        gesehen = set()
        for v in befunde:
            url = (v.get("url") or "").rstrip("/")
            kennung = url.rsplit("/", 1)[-1] if url else ""
            if not kennung and v.get("source") is not None:
                kennung = "npm-%s" % v["source"]
            if not kennung:
                raise Abbruch("npm audit: Befund bei %s ohne auswertbare Kennung (weder url noch source): %r"
                              % (name, v.get("title")))
            if kennung in gesehen:      # dieselbe Kennung zweimal im selben Eintrag: gleicher Befund
                continue
            gesehen.add(kennung)
            melden.append({"nr": 0, "grund": "sicherheit", "detail": "npm:%s@%s:%s" % (name, version, kennung),
                           "paket": name, "version": version, "id": kennung, "schwere": v.get("severity"),
                           "titel": v.get("title"), "betroffen": v.get("range"), "behoben_ab": [],
                           "fix_verfuegbar": e.get("fixAvailable"), "listen": [NPM_SPERRE],
                           "quelle": "npm audit"})
    return melden, len(audit["vulnerabilities"]), eigen, folge


def aenderungs_link(info):
    for schluessel, wert in (info.get("project_urls") or {}).items():
        if any(w in schluessel.lower() for w in LINK_SCHLUESSEL):
            return wert
    return None


def _vergleich(name, pin, neu, liste):
    """(update|None, warnung|None) fuer einen Pin gegen die neueste Fassung."""
    try:
        v_pin, v_neu = Version(pin), Version(neu)
    except InvalidVersion as exc:
        return None, {"text": "%s: Version nicht vergleichbar (Pin %s, PyPI %s, %s)" % (name, pin, neu, exc),
                      "paket": name, "pin": pin, "pypi": neu}
    if v_pin > v_neu:
        return None, {"text": "%s: Pin %s ist neuer als die PyPI-Fassung %s" % (name, pin, neu),
                      "paket": name, "pin": pin, "pypi": neu}
    if v_pin == v_neu:
        return None, None
    return {"name": name, "pin": pin, "neu": neu, "liste": liste,
            "hauptversion_hoeher": v_neu.major > v_pin.major}, None


def updates_und_warnungen(pins, pypi):
    updates, warnungen, nicht_gefunden = [], [], set()
    for liste, eintraege in pins.items():
        for name, pin in eintraege:
            info = pypi.get(norm(name))
            if info is None:
                if norm(name) not in nicht_gefunden:
                    nicht_gefunden.add(norm(name))
                    warnungen.append({"text": "%s: nicht bei PyPI gefunden" % name, "paket": name})
                continue
            up, warn = _vergleich(name, pin, info["version"], liste)
            if warn:
                warn["liste"] = liste
                warnungen.append(warn)
            if up:
                up["aenderungs_link"] = aenderungs_link(info)
                updates.append(up)
    return updates, warnungen


def auswerten(pins, audits, pypi, npm=None, heute=None, nur_pruefen=False, warnungen=(), *, inventar):
    """Aus den (eingespritzten oder gelesenen) Antworten das Ergebnis im Starter-Vertrag bauen.

    pins: {liste: [(name, version)]} · audits: {liste: pip-audit-JSON} · pypi: {norm-name: info|None (404)}
    npm: None (abgeschaltet) oder {"audit": ..., "sperre": Text, "outdated": ...}
    inventar: Eingaben der Stufen-Sortierung (siehe `stufen_sortieren`)
    """
    heute = heute or datetime.date.today()
    warn = list(warnungen)
    melden, funde_je_liste, w = python_funde(audits)
    warn += w
    updates, w = updates_und_warnungen(pins, pypi)
    warn += w
    pakete_mit_fund = {(m["paket"], m["version"]) for m in melden}
    zaehlung = {"listen": len(pins), "pins": sum(len(v) for v in pins.values()),
                "sicherheit_pakete": len(pakete_mit_fund), "sicherheit_funde": len(melden)}
    je_liste = {}
    for liste, eintraege in pins.items():
        meine = [u for u in updates if u["liste"] == liste]
        je_liste[liste] = {"pins": len(eintraege), "funde": funde_je_liste.get(liste, 0), "veraltet": len(meine),
                           "hauptversion_hoeher": sum(1 for u in meine if u["hauptversion_hoeher"])}
    if npm is None:
        warn.append({"text": "npm-Teil abgeschaltet (Kopf von %s: npm: nein)" % AUFTRAG_REL})
    else:
        n_melden, betroffen, eigen, folge = npm_funde(npm["audit"], npm["sperre"])
        melden += n_melden
        sperre = json.loads(npm["sperre"]).get("packages") or {}
        n_updates = []
        for name, e in sorted((npm["outdated"] or {}).items()):
            pin = (sperre.get("node_modules/" + name) or {}).get("version") or e.get("current") or e.get("wanted")
            if not pin or not e.get("latest"):
                raise Abbruch("npm outdated: Eintrag %s ohne Pin oder latest: %r" % (name, e))
            up, wa = _vergleich(name, pin, e["latest"], NPM_SPERRE)
            if wa:
                warn.append(wa)
            if up:
                up["aenderungs_link"] = None
                n_updates.append(up)
        updates += n_updates
        zaehlung.update({"npm_listen": 1, "npm_betroffen": betroffen, "npm_eigen": eigen, "npm_funde": len(n_melden),
                         "npm_folge": folge, "npm_veraltet": len(n_updates)})
    zaehlung["veraltet"] = len(updates)
    zaehlung["hauptversion_hoeher"] = sum(1 for u in updates if u["hauptversion_hoeher"])
    zaehlung["je_liste"] = je_liste
    alle = len(melden)
    melden, mit_abhaengigkeit, stufen, w = stufen_sortieren(melden, inventar)
    warn += w
    if alle != zaehlung["sicherheit_funde"] + zaehlung.get("npm_funde", 0):
        raise Abbruch("Fundzahl %d ungleich sicherheit_funde %d + npm_funde %d"
                      % (alle, zaehlung["sicherheit_funde"], zaehlung.get("npm_funde", 0)))
    zaehlung["stufen"] = stufen
    abweichungen = pin_abweichungen(pins, warn)
    zaehlung["pin_abweichungen"] = len(abweichungen)
    updates.sort(key=lambda u: (u["liste"], u["name"].lower()))
    return {"routine": ROUTINE, "nur_pruefen": bool(nur_pruefen), "stand": heute.isoformat(), "zaehlung": zaehlung,
            "geraeumt": [], "uebersprungen": [], "melden": melden, "mit_abhaengigkeit": mit_abhaengigkeit,
            "updates": updates, "pin_abweichungen": abweichungen, "warnungen": warn}


# --------------------------------------------------------------------------- #
# Lauf
# --------------------------------------------------------------------------- #
def npm_schalter(text):
    """Kopf-Feld `npm: ja|nein` des Auftrags (gleicher Parser wie der Starter)."""
    try:
        kopf = worker_start.auftrag_parsen(text, ROUTINE)
    except worker_start.WorkerFehler as exc:
        raise Abbruch("Auftrag %s: %s" % (AUFTRAG_REL, exc)) from exc
    wert = kopf.get("npm")
    if wert not in ("ja", "nein"):
        raise Abbruch("Auftrag %s: Kopf-Feld 'npm' muss ja|nein sein, nicht %r" % (AUFTRAG_REL, wert))
    return wert == "ja"


def lauf(aussen, nur_pruefen=False, listen=None, heute=None):
    """Ganzer Lauf; Rueckgabe = Ergebnis-Objekt, Fehler = `Abbruch`."""
    aus_baum = bool(nur_pruefen or listen)
    namen = tuple(listen) if listen else LISTEN
    npm_an = npm_schalter(aussen.lesen(AUFTRAG_REL, bool(nur_pruefen)))
    warnungen = []
    eingeschraenkt = []
    version = aussen.pip_audit_version()
    if version != PIP_AUDIT_VERSION:
        warnungen.append({"text": "pip-audit %s gefunden, geplant ist %s (Fundzahlen koennen abweichen)"
                          % (version or "ohne Versionsangabe", PIP_AUDIT_VERSION)})
    if npm_an and not aussen.npm_pfad():
        raise Abbruch("npm fehlt (nicht auffindbar); der npm-Teil laeuft nur mit npm. Abschalten nur ueber "
                      "'npm: nein' im Kopf von %s" % AUFTRAG_REL)
    texte = {n: aussen.lesen(n, aus_baum) for n in namen}
    pins = {n: pins_lesen(n, t) for n, t in texte.items()}
    npm_texte = None
    if npm_an:
        npm_texte = {NPM_PAKET: aussen.lesen(NPM_PAKET, aus_baum), NPM_SPERRE: aussen.lesen(NPM_SPERRE, aus_baum)}
    direkt = {}
    for n in DIREKT_LISTEN:
        for name in direkt_namen_lesen(n, texte[n] if n in texte else aussen.lesen(n, aus_baum)):
            direkt.setdefault(name, []).append(n)
    inventar = {"direkt": direkt,
                "npm_direkt": {name: [NPM_PAKET] for name in npm_direkt_lesen(npm_texte[NPM_PAKET])} if npm_an else {},
                "module": module_je_paket(aussen.paket_module()),
                "importe": import_inventar(aussen.import_fundstellen(aus_baum))}
    temp = Path(tempfile.mkdtemp(prefix="worker_pakete_"))    # ausserhalb des Arbeitsbaums
    ziel = (temp.resolve(), *temp.resolve().parents)
    repo = next((r for r in (aussen.root, aussen.auftrag_root, _REPO) if r.resolve() in ziel), None)
    if repo is not None:
        rest = ""
        try:
            temp.rmdir()                           # eben selbst angelegt und leer
        except OSError as exc:
            rest = "; Ordner nicht geraeumt (%s)" % exc
        raise Abbruch("Temp-Ordner %s liegt im Repo %s (TEMP/TMP zeigt ins Repo); Abbruch vor dem Kopieren%s"
                      % (temp, repo, rest))
    try:
        audits = {}
        for i, (n, t) in enumerate(texte.items()):
            kopie = temp / ("%02d_%s" % (i, Path(n).name))
            kopie.write_text(t, encoding="utf-8")
            audits[n] = aussen.audit_python(str(kopie))
        npm = None
        if npm_an:
            npm_dir = temp / "npm"
            npm_dir.mkdir()
            for n, t in npm_texte.items():
                (npm_dir / n).write_text(t, encoding="utf-8")
            npm = {"audit": aussen.audit_npm(str(npm_dir)), "sperre": npm_texte[NPM_SPERRE],
                   "outdated": aussen.npm_outdated(str(npm_dir))}
    finally:
        im_fehler = sys.exc_info()[0] is not None
        try:
            shutil.rmtree(temp)
        except OSError as exc:       # Systemgrenze (z. B. offenes Windows-Handle): sichtbar, nicht verschluckt
            text = "Temp-Ordner nicht geraeumt: %s (%s)" % (temp, exc)
            if not im_fehler:
                warnungen.append({"text": text})
            else:
                print("WARNUNG: " + text, file=sys.stderr)
    pypi = {}
    for name in sorted({n for eintraege in pins.values() for n, _ in eintraege}, key=str.lower):
        schluessel = norm(name)
        if schluessel in pypi:
            continue
        try:
            antwort = aussen.pypi_json(name)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:          # einziger gefangener Fall: privates/zurueckgezogenes Paket
                pypi[schluessel] = None
                eingeschraenkt.append({"quelle": "PyPI", "grund": "%s HTTP 404" % name,
                    "auswirkung": "Updates und Sicherheitsabgleich dieses Pakets nicht geprüft"})
                continue
            raise Abbruch("PyPI-Abfrage %s fehlgeschlagen: HTTP %s %s" % (name, exc.code, exc.reason)) from exc
        except Exception as exc:
            raise Abbruch("PyPI-Abfrage %s fehlgeschlagen: %s: %s" % (name, type(exc).__name__, exc)) from exc
        info = antwort.get("info") if isinstance(antwort, dict) else None
        if not isinstance(info, dict) or not info.get("version"):
            raise Abbruch("PyPI-Antwort fuer %s ohne info.version" % name)
        pypi[schluessel] = info
    ergebnis = auswerten(pins, audits, pypi, npm, heute, nur_pruefen, warnungen, inventar=inventar)
    # Erst nach python_funde in auswerten: die Systemgrenze validiert das ganze
    # pip-audit-Schema, bevor die Ableitung dessen Eintraege verwendet (S1).
    for daten in audits.values():
        for dep in daten["dependencies"]:
            if "skip_reason" in dep:
                e = {"quelle": "PyPI", "grund": "%s nicht bei PyPI" % dep["name"],
                     "auswirkung": "Updates und Sicherheitsabgleich dieses Pakets nicht geprüft"}
                if e not in eingeschraenkt:
                    eingeschraenkt.append(e)
    ergebnis["eingeschraenkt"] = eingeschraenkt
    return ergebnis


def text_ausgabe(d):
    z = d["zaehlung"]
    zeilen = ["pakete · Stand %s%s" % (d["stand"], " · nur prüfen" if d["nur_pruefen"] else ""),
              "Python-Listen %d · Pins %d · Sicherheitsfunde %d in %d Paketversionen · veraltet %d "
              "(Hauptversion höher: %d)" % (z["listen"], z["pins"], z["sicherheit_funde"], z["sicherheit_pakete"],
                                            z["veraltet"], z["hauptversion_hoeher"])]
    if "npm_betroffen" in z:
        zeilen.append("npm: %d betroffene Pakete, %d mit eigenem Befund, %d Folge-Pakete, %d Kennungen"
                      % (z["npm_betroffen"], z["npm_eigen"], z["npm_folge"], z["npm_funde"]))
    zeilen += ["  %s: %d Pins · %d Funde · %d veraltet (%d Hauptsprung)"
               % (n, e["pins"], e["funde"], e["veraltet"], e["hauptversion_hoeher"])
               for n, e in z["je_liste"].items()]
    s = z["stufen"]
    zeilen.append("Stufen: 1 direkt gepinnt %d · 2 im Betriebs-Code %d · ungeklaert %d · 3 nur Mit-Abhaengigkeit %d"
                  % (s["1"], s["2"], s["ungeklaert"], s["3"]))
    for m in d["melden"]:
        b = m["belege"]
        wo = {"1": "direkt in " + ", ".join(b["direkt"]),
              "2": "Betrieb " + ", ".join(b["betrieb"]),
              "ungeklaert": "Zuordnung geraten (%s)" % ", ".join(b["module"])}[m["stufe"]]
        zeilen.append("  [%s] %s · %s" % (m["stufe"], m["detail"], wo))
    je_paket = {}
    for m in d["mit_abhaengigkeit"]:
        je_paket[m["paket"]] = je_paket.get(m["paket"], 0) + 1
    zeilen += ["  [3] %s: %d Kennungen" % (p, n) for p, n in sorted(je_paket.items())]
    abw = d.get("pin_abweichungen") or []
    if abw:
        zeilen.append("Pin-Abweichungen (Hinweis, kein Fund): %d Pakete verschieden gepinnt, %d mit Hauptsprung: %s"
                      % (len(abw), sum(1 for a in abw if a["hauptsprung"]),
                         ", ".join(a["paket"] for a in abw if a["hauptsprung"]) or "-"))
    zeilen += ["Warnung: " + w["text"] for w in d["warnungen"]]
    return "\n".join(zeilen)


def main(argv=None, aussen=None, heute=None, out=None, err=None):
    out = out or sys.stdout
    err = err or sys.stderr
    for strom in (out, err):
        if hasattr(strom, "reconfigure"):
            strom.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Worker-Routine pakete (SYS-WORKER-01 W5).")
    ap.add_argument("--json", action="store_true", help="genau ein JSON-Objekt auf stdout")
    ap.add_argument("--nur-pruefen", action="store_true",
                    help="Probelauf des Starters: Listen und Auftrag aus dem Arbeitsbaum (das Skript liest ohnehin nur)")
    ap.add_argument("--listen", nargs="+", metavar="DATEI", help="statt der sechs Python-Listen (nur Tests)")
    args = ap.parse_args(argv)
    try:
        if PACKAGING_FEHLT:
            raise Abbruch("Python-Paket 'packaging' fehlt im Python des Starters (%s, %s); Einrichtung: "
                          "python -m pip install packaging" % (sys.executable, PACKAGING_FEHLT))
        daten = lauf(aussen or Aussen(), args.nur_pruefen, args.listen, heute)
    except Abbruch as exc:
        print("ABBRUCH: %s" % exc, file=err)
        return 1
    except Exception as exc:         # unerwartet: nie still
        print("ABBRUCH: unerwartet: %s: %s" % (type(exc).__name__, exc), file=err)
        return 1
    print(json.dumps(daten, ensure_ascii=False, indent=2) if args.json else text_ausgabe(daten), file=out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
