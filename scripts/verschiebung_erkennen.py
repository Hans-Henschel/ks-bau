"""Ticket #4260 E25 -Merkmal "verschoben, unveraendert" fuer fuenf Wachen.

In einfach: Zieht eine Funktion nur um (andere Datei, Aufteilung, Umbenennung der Datei), ohne dass sich an
ihr etwas aendert, sollen Rot-Tor, Testlisten-Vergleich, Schwer-, Fenster- und Schrumpf-Pruefung sie nicht
fuer neu oder verschwunden halten. Git erkennt Aufteilung und Funktions-Umzug nicht (`-M` paart nur Dateien).

Merkmal: Hash = sha1(ast.dump(Funktion, include_attributes=False)) ueber die ganze Funktion samt Name und
Decorators (voller Hexwert); Schluessel `pfad::Klasse::name` (lokale Funktionen zaehlen nicht). Kommentare,
Leerzeilen und Formatierung aendern den Hash nicht. Das Merkmal sagt nur "Rumpf gleich", nicht "Verhalten
gleich"; jede Wache traegt diese Grenze selbst.

Staende (nur lesen, kein Checkout, kein Schreiben): `Ref("<rev>")` per `git cat-file --batch`, `INDEX`
(Staging-Bereich, `git cat-file --batch` mit `:0:<pfad>`), `ARBEITSBAUM` (Platte, versionierte und
unversionierte, nicht ignorierte Dateien). Im Zweifel gilt eine Funktion als NICHT verschoben: unlesbare
Datei (Syntaxfehler, kein UTF-8), fehlende Einzeldatei, doppelt definierter Schluessel. Git-Fehler des
Aufrufs selbst (unbekannte Revision, git fehlt) werden laut gemeldet (`VerschiebungsFehler`).

Ergebnis von `verschoben(basis, kopf)`:
  kopf_zu_basis  Kopf-Schluessel, den es in der Basis nicht gab, -> ein Basis-Schluessel mit gleichem Hash
                 (der gepaarte Ursprung, sonst der erste in Sortier-Reihenfolge; auch fuer Kopien)
  basis_zu_kopf  Basis-Schluessel, der im Kopf fehlt -> alle neuen Kopf-Schluessel mit gleichem Hash
  umzuege        echte Umzuege: Kopf-Schluessel fehlt in der Basis UND der Ursprungs-Schluessel fehlt im Kopf;
                 Multimenge: bei gleichem Hash paart die Sortier-Reihenfolge je einen Ursprung mit je einem
                 Kopf-Schluessel; eine Kopie (Ursprung bleibt) steht nie darin
  weggezogen     Basis-Schluessel, der im Kopf fehlt -> alle Kopf-Schluessel mit gleichem Hash, auch ein
                 Zwilling, der schon in der Basis an anderer Stelle stand (Sicht der Schrumpf-Wache)
"""
from __future__ import annotations

import ast
import copy
import hashlib
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

_SKRIPTE_DIR = str(Path(__file__).resolve().parent)
if _SKRIPTE_DIR not in sys.path:
    sys.path.insert(0, _SKRIPTE_DIR)
# Fenster-Verbot: jeder Git-Start unten traegt **verborgen_kwargs().
import git_lesen
from start_hilfe import verborgen_kwargs

_FUNKTIONEN = (ast.FunctionDef, ast.AsyncFunctionDef)


class VerschiebungsFehler(RuntimeError):
    """Git selbst ist gescheitert (nicht eine einzelne unlesbare Datei)."""


@dataclass(frozen=True)
class Ref:
    """Ein Git-Stand (Commit, Zweig, SHA)."""
    name: str


class _Art:
    def __init__(self, name: str):
        self.name = name

    def __repr__(self) -> str:
        return self.name


INDEX = _Art("INDEX")
ARBEITSBAUM = _Art("ARBEITSBAUM")


@dataclass(frozen=True)
class Funktion:
    schluessel: str
    hash: str
    von: int          # erste Decorator-Zeile (sonst `def`-Zeile)
    bis: int          # end_lineno


@dataclass
class Lesung:
    funktionen: dict[str, Funktion] = field(default_factory=dict)
    unlesbar: set[str] = field(default_factory=set)       # Dateien: nicht lesbar/parsebar
    mehrdeutig: set[str] = field(default_factory=set)     # Schluessel, die in einer Datei doppelt stehen


@dataclass
class Verschiebung:
    kopf_zu_basis: dict[str, str] = field(default_factory=dict)
    basis_zu_kopf: dict[str, list[str]] = field(default_factory=dict)
    umzuege: dict[str, str] = field(default_factory=dict)
    weggezogen: dict[str, list[str]] = field(default_factory=dict)
    unlesbar: set[str] = field(default_factory=set)


# ---- Git lesen -------------------------------------------------------------------------------
def _git(repo, args, eingabe=None) -> bytes:
    try:
        res = subprocess.run(["git", "-C", str(repo), *args], input=eingabe, capture_output=True,
                             stdin=None if eingabe is not None else subprocess.DEVNULL,
                             check=False, env=git_lesen.lese_umgebung(), **verborgen_kwargs())
    except OSError as exc:
        raise VerschiebungsFehler(f"git {' '.join(args[:2])} nicht ausfuehrbar: {exc}") from exc
    if res.returncode:
        raise VerschiebungsFehler(f"git {' '.join(args[:2])}: {res.stderr.decode('utf-8', 'replace').strip()}")
    return res.stdout


def _pfadliste(roh: bytes) -> list[str]:
    return [p for p in roh.decode("utf-8", "surrogateescape").split("\0") if p]


def _auflisten(repo, stand, unter) -> list[str]:
    anhang = ["--", unter] if unter else []
    if isinstance(stand, Ref):
        _git(repo, ["rev-parse", "--verify", "--end-of-options", stand.name + "^{tree}"])
        return _pfadliste(_git(repo, ["ls-tree", "-r", "-z", "--name-only", stand.name, *anhang]))
    if stand is INDEX:
        return sorted(set(_pfadliste(_git(repo, ["ls-files", "-z", *anhang]))))
    if stand is ARBEITSBAUM:
        roh = _git(repo, ["ls-files", "-z", "--cached", "--others", "--exclude-standard", *anhang])
        return sorted(p for p in set(_pfadliste(roh)) if os.path.isfile(os.path.join(str(repo), p)))
    raise VerschiebungsFehler(f"unbekannter Stand: {stand!r}")


def _batch(repo, specs: list[str]) -> list[bytes | None]:
    """Blobs per `git cat-file --batch`; None = fehlt (oder kein Blob)."""
    ok = [s for s in specs if "\n" not in s]
    if not ok:
        return [None] * len(specs)
    aus = _git(repo, ["cat-file", "--batch"], "".join(s + "\n" for s in ok).encode("utf-8", "surrogateescape"))
    erg: dict[str, bytes | None] = {}
    pos = 0
    for spec in ok:
        ende = aus.find(b"\n", pos)
        if ende < 0:
            raise VerschiebungsFehler("git cat-file --batch: Antwort abgeschnitten")
        kopf = aus[pos:ende]
        pos = ende + 1
        if kopf.endswith((b" missing", b" ambiguous")):
            erg[spec] = None
            continue
        teile = kopf.split(b" ")
        if len(teile) != 3 or not teile[2].isdigit():
            raise VerschiebungsFehler(f"git cat-file --batch: unerwartete Kopfzeile {kopf!r}")
        groesse = int(teile[2])
        erg[spec] = aus[pos:pos + groesse] if teile[1] == b"blob" else None
        pos += groesse + 1
    return [erg.get(s) for s in specs]


def _lies_roh(repo, stand, pfade=None, unter=None) -> dict[str, bytes | None]:
    """{pfad: Bytes}. Mit `pfade`: fehlende Dateien fehlen im Ergebnis. Ohne `pfade` (Liste des Standes):
    eine gelistete, aber nicht lesbare Datei steht mit None drin (-> unlesbar)."""
    gelistet = pfade is None
    namen = _auflisten(repo, stand, unter) if gelistet else sorted(set(pfade))
    namen = [p for p in namen if p.endswith(".py")]
    erg: dict[str, bytes | None] = {}
    if stand is ARBEITSBAUM:
        for p in namen:
            voll = os.path.join(str(repo), p)
            if not os.path.isfile(voll):
                if gelistet:
                    erg[p] = None
                continue
            try:
                with open(voll, "rb") as f:
                    erg[p] = f.read()
            except OSError:
                erg[p] = None
        return erg
    if isinstance(stand, Ref):
        if not gelistet:
            _git(repo, ["rev-parse", "--verify", "--end-of-options", stand.name + "^{tree}"])
        specs = [f"{stand.name}:{p}" for p in namen]
    elif stand is INDEX:
        specs = [f":0:{p}" for p in namen]
    else:
        raise VerschiebungsFehler(f"unbekannter Stand: {stand!r}")
    for p, daten in zip(namen, _batch(repo, specs)):
        if daten is not None or gelistet:
            erg[p] = daten
    return erg


# ---- AST -------------------------------------------------------------------------------------
def _text(daten: bytes) -> str:
    return daten.decode("utf-8").removeprefix("﻿")


def _unterstatements(knoten):
    return [k for k in ast.iter_child_nodes(knoten)
            if isinstance(k, (ast.stmt, ast.excepthandler, ast.match_case))]


def durchlaufe(baum, pfad: str):
    """(Schluessel, Knoten) aller Funktionen/Methoden (nicht der lokalen Funktionen)."""
    gefunden = []

    def besuche(knoten, scope):
        for n in knoten:
            if isinstance(n, ast.ClassDef):
                besuche(n.body, [*scope, n.name])
            elif isinstance(n, _FUNKTIONEN):
                gefunden.append(("::".join([pfad, *scope, n.name]), n))
            else:
                besuche(_unterstatements(n), scope)

    besuche(baum.body, [])
    return gefunden


def funktions_hash(knoten) -> str:
    return hashlib.sha1(ast.dump(knoten, include_attributes=False).encode("utf-8")).hexdigest()  # noqa: S324 - AST-Fingerabdruck zur Verschiebungserkennung, keine Sicherheit


def _von(knoten) -> int:
    return min([knoten.lineno, *(d.lineno for d in knoten.decorator_list)])


def parse(daten: bytes, pfad: str):
    """AST oder None (nicht lesbar: kein UTF-8, Syntaxfehler, zu tief)."""
    try:
        return ast.parse(_text(daten), filename=pfad)
    except (UnicodeDecodeError, SyntaxError, ValueError, RecursionError, MemoryError):
        return None


def lies_funktionen(repo, stand, pfade=None, unter=None) -> Lesung:
    """Funktionen eines Standes. `pfade` = Liste (nur diese Dateien); sonst alle `.py` des Standes,
    mit `unter` (z. B. `tests/`) nur unter diesem Pfad."""
    lesung = Lesung()
    for pfad, daten in _lies_roh(repo, stand, pfade, unter).items():
        baum = parse(daten, pfad) if daten is not None else None
        if baum is None:
            lesung.unlesbar.add(pfad)
            continue
        try:
            gefunden = durchlaufe(baum, pfad)
            for schluessel, n in gefunden:
                if schluessel in lesung.funktionen:
                    lesung.mehrdeutig.add(schluessel)
                lesung.funktionen[schluessel] = Funktion(schluessel, funktions_hash(n), _von(n), n.end_lineno)
        except RecursionError:
            lesung.unlesbar.add(pfad)
            for schluessel in [k for k in lesung.funktionen if k.partition("::")[0] == pfad]:
                del lesung.funktionen[schluessel]
    return lesung


def lies_texte(repo, stand, pfade) -> dict[str, str]:
    """{pfad: Text} der vorhandenen, als UTF-8 lesbaren Dateien (BOM abgezogen)."""
    erg = {}
    for pfad, daten in _lies_roh(repo, stand, pfade).items():
        if daten is None:
            continue
        try:
            erg[pfad] = _text(daten)
        except UnicodeDecodeError:
            continue
    return erg


# ---- Merkmal ---------------------------------------------------------------------------------
def datei_von(schluessel: str) -> str:
    return schluessel.partition("::")[0]


def funktion_der_id(node_id: str) -> str:
    """Pytest-ID -> Funktions-Schluessel: Parameter-Teil ab dem ersten `[` abgeschnitten (er darf `::` tragen)."""
    return node_id.partition("[")[0]


def parameter_teil(node_id: str) -> str:
    """Parameter-Teil `[...]` einer Pytest-ID (leer ohne Parameter)."""
    _kopf, klammer, rest = node_id.partition("[")
    return klammer + rest


def verschoben(basis: Lesung, kopf: Lesung) -> Verschiebung:
    erg = Verschiebung(unlesbar=set(basis.unlesbar) | set(kopf.unlesbar))
    da_in_basis = set(basis.funktionen) | basis.mehrdeutig
    basis_je_hash: dict[str, list[str]] = {}
    for schluessel, f in basis.funktionen.items():
        if schluessel in basis.mehrdeutig:
            continue
        basis_je_hash.setdefault(f.hash, []).append(schluessel)
    kopf_neu_je_hash: dict[str, list[str]] = {}
    for schluessel, f in kopf.funktionen.items():
        if schluessel in da_in_basis or schluessel in kopf.mehrdeutig:
            continue
        if datei_von(schluessel) in basis.unlesbar:
            continue  # Basis-Inhalt der Ziel-Datei unbekannt -> nie ein Umzug (im Zweifel neu)
        kopf_neu_je_hash.setdefault(f.hash, []).append(schluessel)
    for h, neue in kopf_neu_je_hash.items():
        quellen = sorted(basis_je_hash.get(h, []))
        if not quellen:
            continue
        neue = sorted(neue)
        # Ursprung "weg": der Schluessel fehlt im Kopf und seine Datei ist im Kopf lesbar (im Zweifel nicht).
        weg = [q for q in quellen
               if q not in kopf.funktionen and q not in kopf.mehrdeutig and datei_von(q) not in kopf.unlesbar]
        for n, q in zip(neue, weg):
            erg.umzuege[n] = q
        for n in neue:
            erg.kopf_zu_basis[n] = erg.umzuege.get(n, quellen[0])
        for q in weg:
            erg.basis_zu_kopf[q] = list(neue)
    # Sicht fuer die Schrumpf-Wache: Basis-Funktion fehlt im Kopf -> ALLE Kopf-Funktionen mit gleichem Hash
    # (auch ein schon in der Basis vorhandener Zwilling an anderer Stelle).
    kopf_je_hash: dict[str, list[str]] = {}
    for schluessel, f in kopf.funktionen.items():
        if schluessel not in kopf.mehrdeutig:
            kopf_je_hash.setdefault(f.hash, []).append(schluessel)
    for q, f in basis.funktionen.items():
        if q in basis.mehrdeutig or q in kopf.funktionen or q in kopf.mehrdeutig or datei_von(q) in kopf.unlesbar:
            continue
        erg.weggezogen[q] = sorted(kopf_je_hash.get(f.hash, []))
    return erg


def verschoben_stand(repo, basis_stand, kopf_stand, pfade=None, unter=None) -> Verschiebung:
    """Bequemer Weg: beide Staende lesen und vergleichen (gleiche `pfade`/`unter` auf beiden Seiten)."""
    return verschoben(lies_funktionen(repo, basis_stand, pfade, unter),
                      lies_funktionen(repo, kopf_stand, pfade, unter))


# ---- Hilfen fuer die Wachen -------------------------------------------------------------------
def code_ausser(baum, pfad: str, entfallen: set[str] | frozenset[str] = frozenset()):
    """Menge der Anweisungs-Dumps (ohne Positionen) einer Datei ausser den Funktionen in `entfallen`
    (Schluessel `pfad::Klasse::name`). Klassen zaehlen mit Kopf (ohne Rumpf) und mit jeder Anweisung ihres
    Rumpfs einzeln. None = nicht entscheidbar (zusammengesetzte Anweisung mit Funktion/Klasse darin, obwohl
    etwas entfallen soll): im Zweifel nicht verschoben."""
    aus: set[str] = set()

    def anweisung(n, scope) -> bool:
        if isinstance(n, _FUNKTIONEN):
            if "::".join([pfad, *scope, n.name]) not in entfallen:
                aus.add(ast.dump(n))
            return True
        if isinstance(n, ast.ClassDef):
            kopf = copy.copy(n)
            kopf.body = [ast.Pass()]
            aus.add(ast.dump(kopf))
            return all(anweisung(k, [*scope, n.name]) for k in n.body)
        if entfallen and any(isinstance(k, (*_FUNKTIONEN, ast.ClassDef))
                             for k in ast.walk(n) if k is not n):
            return False
        aus.add(ast.dump(n))
        return True

    if not all(anweisung(n, []) for n in baum.body):
        return None
    return aus


def _hat_stern_import(baum) -> bool:
    return any(isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names) for n in ast.walk(baum))


def call_wurzel(e):
    """Start-Name eines Aufruf-Ziels (`subprocess` in `subprocess.run`), None wenn keiner."""
    while True:
        if isinstance(e, ast.Attribute):
            e = e.value
        elif isinstance(e, ast.Call):
            e = e.func
        elif isinstance(e, ast.Subscript):
            e = e.value
        else:
            return e.id if isinstance(e, ast.Name) else None


_TYPPARAMETER = tuple(t for t in (getattr(ast, n, None) for n in ("TypeVar", "ParamSpec", "TypeVarTuple")) if t)


def _bindet(n, name: str) -> bool:
    """True, wenn der Knoten `n` selbst (nicht seine Kinder) `name` bindet - jede Form: Parameter, Zuweisungs-/
    for-/with-/Comprehension-/Walrus-Ziel (Name Store/Del), Import, global/nonlocal, def/class, except-as,
    match-Fang, Typparameter."""
    if isinstance(n, ast.arg):
        return n.arg == name
    if isinstance(n, ast.Name):
        return n.id == name and isinstance(n.ctx, (ast.Store, ast.Del))
    if isinstance(n, ast.Import):
        return any((a.asname or a.name.split(".")[0]) == name for a in n.names)
    if isinstance(n, ast.ImportFrom):
        return any((a.asname or a.name) == name for a in n.names)
    if isinstance(n, (ast.Global, ast.Nonlocal)):
        return name in n.names
    if isinstance(n, (*_FUNKTIONEN, ast.ClassDef, ast.ExceptHandler, ast.MatchAs, ast.MatchStar, *_TYPPARAMETER)):
        return getattr(n, "name", None) == name
    if isinstance(n, ast.MatchMapping):
        return n.rest == name
    return False


def _bindet_im_baum(wurzel, name: str, ausser=None) -> bool:
    return any(_bindet(n, name) for n in ast.walk(wurzel) if n is not ausser)


def _modul_bindungen(baum, name: str):
    """Bindungs-Anweisungen von `name` direkt auf Modulebene oder None, wenn die Lage nicht eindeutig ist
    (Bindung in if/try/with/for/... auf Modulebene, `global name` irgendwo in der Datei)."""
    if any(isinstance(n, ast.Global) and name in n.names for n in ast.walk(baum)):
        return None
    funde: list[ast.stmt] = []
    for stmt in baum.body:
        if isinstance(stmt, (*_FUNKTIONEN, ast.ClassDef)):
            if stmt.name == name:
                funde.append(stmt)
                continue
            kopfteile = [*stmt.decorator_list]
            if isinstance(stmt, ast.ClassDef):
                kopfteile += [*stmt.bases, *stmt.keywords]
            else:
                kopfteile += [*stmt.args.defaults, *(d for d in stmt.args.kw_defaults if d is not None)]
            if any(_bindet_im_baum(t, name) for t in kopfteile):
                return None
        elif isinstance(stmt, (ast.Import, ast.ImportFrom, ast.Assign, ast.AnnAssign, ast.AugAssign,
                               ast.Delete, ast.Expr)):
            if _bindet_im_baum(stmt, name):
                funde.append(stmt)
        elif _bindet_im_baum(stmt, name):
            return None
    return funde


def _umgebende_klassen(baum, passt) -> list:
    """Alle ClassDef-Knoten, die eine Funktion umschliessen, fuer die `passt(knoten)` gilt (jede Tiefe,
    auch bei mehreren Treffern: alle Ketten)."""
    gefunden: list = []

    def besuche(n, klassen):
        if isinstance(n, _FUNKTIONEN) and passt(n):
            gefunden.extend(k for k in klassen if k not in gefunden)
        for k in ast.iter_child_nodes(n):
            besuche(k, [*klassen, k] if isinstance(k, ast.ClassDef) else klassen)

    besuche(baum, [])
    return gefunden


def _klassenraum_bindet(klasse, name: str) -> bool:
    """True, wenn der Namensraum des Klassenrumpfs `name` bindet: alles im Rumpf ausser den Koerpern von
    Funktionen (deren Decorators, Defaults und Annotationen zaehlen); verschachtelte Klassen zaehlen mit."""
    def lauf(n) -> bool:
        if _bindet(n, name):
            return True
        if isinstance(n, _FUNKTIONEN):
            kopf = [*n.decorator_list, *n.args.defaults, *(d for d in n.args.kw_defaults if d is not None)]
            return any(_bindet_im_baum(t, name) for t in kopf)
        return any(lauf(k) for k in ast.iter_child_nodes(n))

    return any(lauf(k) for k in klasse.body) or any(_bindet(d, name) for d in klasse.decorator_list)


def gleiche_bindung(basis_baum, kopf_baum, funktion, namen=None) -> bool:
    """True, wenn jeder Start-Name eines Aufrufs der (umgezogenen) Funktion (`subprocess` in
    `subprocess.run(..)`, `run` in `run(..)`) in beiden Dateien gleich gebunden ist. `namen` (Menge) begrenzt
    den Vergleich auf diese Start-Namen (die Fenster-Wache nennt die ihrer Prozessstart-Stellen); None = jeder
    Aufruf-Wurzelname der Funktion. Strenge Positivliste, im Zweifel False (Ticket #4260, Runde 8):
    (a) Wird ein Start-Name irgendwo in der Funktion gebunden (beliebige Tiefe, jede Form), ist die Bindung
    nicht gleich. (b) Sonst zaehlen nur Bindungen auf Modulebene (direkte Kinder von `Module.body`); eine
    Bindung in if/try/with/... auf Modulebene oder `global name` gilt als nicht eindeutig. Die Bindungs-
    Anweisungen (`ast.dump` ohne Positionen) muessen in Ursprungs- und Ziel-Datei identisch sein; alle Namen,
    die solche Anweisungen lesen (Alias, Wert), werden bis zum Fixpunkt ebenso verglichen. Stern-Import: nicht gleich."""
    if _hat_stern_import(basis_baum) or _hat_stern_import(kopf_baum):
        return False
    if namen is None:
        namen = {call_wurzel(n.func) for n in ast.walk(funktion) if isinstance(n, ast.Call)} - {None}
    else:
        namen = set(namen)
    for name in namen:
        if _bindet_im_baum(funktion, name, ausser=funktion):
            return False
    # Runde 10: Decorators und Default-Werte einer Methode werden im Klassenrumpf ausgewertet; bindet irgendeine
    # umgebende Klasse (Ursprung oder Ziel, jede Tiefe) einen Start-Namen, ist die Bindung nicht gleich.
    klassen = _umgebende_klassen(kopf_baum, lambda n: n is funktion)
    klassen += _umgebende_klassen(basis_baum, lambda n: ast.dump(n) == ast.dump(funktion))
    for klasse in klassen:
        if any(_klassenraum_bindet(klasse, name) for name in namen):
            return False
    offen = set(namen)
    gesehen: set[str] = set()
    while offen:
        name = offen.pop()
        gesehen.add(name)
        a, b = _modul_bindungen(basis_baum, name), _modul_bindungen(kopf_baum, name)
        if a is None or b is None:
            return False
        # Runde 9: mehrfach gebunden = Reihenfolge entscheidet die wirksame Bindung -> im Zweifel nicht gleich.
        if len(a) > 1 or len(b) > 1:
            return False
        if [ast.dump(x) for x in a] != [ast.dump(x) for x in b]:
            return False
        for stmt in b:
            offen |= {k.id for k in ast.walk(stmt) if isinstance(k, ast.Name) and isinstance(k.ctx, ast.Load)} - gesehen
    return True
