#!/usr/bin/env python3
"""SYS-FENSTER-01 E5 - Fenster-Pruefung im Pull-Request: NEUE Programmstarts ohne `CREATE_NO_WINDOW`.

Vertrag wie scripts/schrumpf_pruefung.py: Der Job `ks-gate` setzt vorher `git reset --soft <merge-base>`,
dann ist der Index = Kopf des Pull-Requests und HEAD = Abzweig-Basis. Der Diff kommt aus dem Index
(`git diff --cached -U0 -M --diff-filter=ACMRT`), den neuen Dateistand liefert `git show :<pfad>`;
`--bereich BASE..HEAD` dient nur dazu, die Commit-Nachrichten der Ausnahme-Zeilen zu lesen. Ein Modus.

Grundsatz: Was nicht beweisbar geschuetzt ist, wird gemeldet (Exit 1). Geprueft wird jeder Programmstart
(`PROZESS_AUFRUFE` aus scripts/testgate_klassen.py plus die Wrapper `lastsicht.run`/`lastsicht.starte`),
sobald IRGENDEINE Zeile seines AST-Bereichs (oder die Zuweisung eines aufgeloesten Namens im selben Rumpf)
im Diff hinzugefuegt oder geaendert ist oder ein Loesch-Anker (`@@ -a,b +c,0 @@`: Zeilen c und c+1) darin liegt.
Unveraenderte Altaufrufe bleiben aussen vor.

Geschuetzt heisst: `creationflags=` (oder eine `**`-Weitergabe) ist statisch auswertbar, enthaelt das Bit
0x08000000 (CREATE_NO_WINDOW) und weder 0x8 (DETACHED_PROCESS) noch 0x10 (CREATE_NEW_CONSOLE) - oder der
Ausdruck ruft `flags_verborgen`/`verborgen_kwargs` aus scripts/start_hilfe.py auf. Arten ohne
`creationflags`-Parameter (os.system, getoutput, multiprocessing, ...) und Fabrik-Weitergaben
(`subprocess.run` als Argument) werden immer gemeldet; Abhilfe nur die Ausnahme.

Ausnahme: Zeile `Fenster-sichtbar: <pfad> · <grund>` in einer Commit-Nachricht des Bereichs (gilt je Datei).
Nicht pruefbar (git-, UTF-8-, Parse- oder Import-Fehler): Exit 3 mit Warnung am Aufrufer.
Echte Funde bleiben Exit 1 und haben Vorrang vor Ausfaellen.

Benannte Grenzen: Ein Parameter-Aufruf ohne Programm-Form (`def start(factory, cmd): return factory(cmd)`) ist
statisch nicht von einem Callback zu unterscheiden und wird nicht gemeldet (Router-Entscheid); stattdessen
meldet die Weitergabe-Erkennung die uebergebende Stelle (`start(subprocess.run, cmd)`, Fabrik-Weitergabe), sobald
ihre Zeile beruehrt ist; Aufrufe mit Programm-Form (Liste mit String am Anfang, Popen-Schluesselwoerter) meldet `_parameter_start_form`.
Start-Objekte in Containern werden nicht elementweise verfolgt; ist im Modul eines gebunden,
meldet jeder beruehrte Aufruf mit Element-/Aufruf-Ergebnis-Ziel (`d['a'](...)`, `get()(...)`); Attribut-Bindungen
(`self.start = subprocess.run`) gelten fuer alle Aufrufe auf diesem Attributnamen; nur `*.py` (ohne Archiv-Ordner, `tests/fixtures/`); PowerShell-`Start-Process` und
Wegwerf-Skripte ausserhalb von Git sieht die Pruefung nicht (Brief-Satz E6); `globals()[...]`-Zuweisungen
und `exec` werden nicht verfolgt; Aufrufe, deren Bindung erst ein anderer, unberuehrter Zeilenbereich
verschlechtert, bleiben ohne Beruehrung aussen vor (Preis der Nur-Neues-Regel).

CLI: python scripts/fenster_pruefung.py --bereich BASE..HEAD
"""
from __future__ import annotations

import argparse
import ast
import re
import subprocess
import symtable
import sys
from collections import defaultdict
from dataclasses import dataclass, field

try:
    import verschiebung_erkennen as ve
    from start_hilfe import verborgen_kwargs
    from testgate_klassen import PROZESS_AUFRUFE
except ImportError as exc:
    if __name__ != "__main__":
        raise
    print("Fenster-Pruefung nicht pruefbar: Import-Fehler: " + ascii(str(exc)), file=sys.stderr)
    sys.exit(3)

# Wert-Tabelle fuer `creationflags`. Quelle: Python-Doku `subprocess` (Windows Constants) und Microsoft
# "Process Creation Flags"; Konsequenz: ein unbekannter Name ist nicht auswertbar und wird gemeldet.
WERTE = {
    "CREATE_NO_WINDOW": 0x08000000,
    "CREATE_NEW_PROCESS_GROUP": 0x200,
    "DETACHED_PROCESS": 0x8,
    "CREATE_NEW_CONSOLE": 0x10,
    "CREATE_BREAKAWAY_FROM_JOB": 0x01000000,
    "CREATE_DEFAULT_ERROR_MODE": 0x04000000,
}
NO_WINDOW = WERTE["CREATE_NO_WINDOW"]
UNVERTRAEGLICH = WERTE["DETACHED_PROCESS"] | WERTE["CREATE_NEW_CONSOLE"]
WERT_MODULE = ("subprocess", "_winapi")
HILFE_MODULE = ("start_hilfe", "scripts.start_hilfe")

# Arten MIT `creationflags`-Parameter (Schluessel = letzte Modulkomponente); alle uebrigen Namen aus
# PROZESS_AUFRUFE haben keinen solchen Parameter und gelten immer als rot.
MIT_CREATIONFLAGS = {
    "subprocess": {"run", "Popen", "call", "check_call", "check_output"},
    "asyncio": {"create_subprocess_exec", "create_subprocess_shell"},
}
# Start-Wrapper mit Fabrik-Argument (scripts/lastsicht.py:256, :268); `**kwargs` gehen an die Fabrik.
WRAPPER = {"lastsicht": {"run", "starte"}}

# Muster wie AUSNAHME_RE in scripts/schrumpf_pruefung.py:31.
AUSNAHME_RE = re.compile(r"^\s*Fenster-sichtbar:\s*(?P<pfad>.+?)\s*·\s*(?P<grund>\S.*?)\s*$")
HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")

MUTIEREND = {"update", "setdefault", "pop", "popitem", "clear", "__setitem__", "__delitem__", "__ior__"}
# Wert 20 | Quelle: eigene Wahl (Python-Rekursionsgrenze 1000 laesst viel Luft; echte creationflags-Ausdruecke
# und Variablen-Ketten sind 1-3 tief) | Konsequenz: tiefer verschachtelte Ausdruecke gelten als nicht
# beweisbar und werden gemeldet (Abhilfe: Hilfe oder Ausnahme), nie still durchgelassen.
_TIEFE_MAX = 20
# Positionsindex von `creationflags` in Popen(...) (und damit in run/call/check_* ueber *popenargs):
# gemessen mit inspect.signature(subprocess.Popen.__init__) unter Python 3.12 (ohne self).
POS_CREATIONFLAGS = 13
# Heuristik fuer "Aufruf aus einem Parameter" (Plan E5: immer melden): ein Parameter-Aufruf gilt nur als Start,
# wenn sein erstes Argument eine Liste/ein Tupel mit String am Anfang ist (Programm-Aufruf-Form)
# oder er Schluesselwoerter der Popen-Signatur traegt (ein nacktes String-Argument allein, `callback("Hallo")`, zaehlt nicht). GRENZE: jeder andere Parameter-Aufruf (`callback(x)`,
# Fabrik mit Variablen-Argument) bleibt unbeachtet, sonst waeren Callbacks laut; die Fabrik-Weitergabe an der
# Aufrufstelle (`f(subprocess.run)`) wird unabhaengig davon gemeldet.
POPEN_SCHLUESSEL = {"shell", "stdout", "stderr", "stdin", "cwd", "env", "creationflags", "capture_output", "check", "text"}
IMPORT_FUNKTIONEN = {"importlib.import_module", "import_module", "__import__"}


class GitFehler(Exception):
    pass


class Unbeweisbar(Exception):
    """Der Ausdruck ist nicht statisch als geschuetzt beweisbar (Grund im Text)."""


@dataclass
class Fund:
    zeile: int
    aufruf: str
    grund: str


@dataclass
class Bindung:
    name: str
    art: str                      # assign annassign aug for with except import importfrom def class walrus comp match del global
    knoten: ast.AST
    einfach: bool = False         # Assign mit genau einem Name-Ziel (bzw. AnnAssign mit Wert)
    direkt: bool = False          # Anweisung steht direkt im Rumpf des Scopes
    ziel: str | None = None       # Import: Herkunft (dotted)


@dataclass
class Kontext:
    bereiche: list = field(default_factory=list)   # Zeilenbereiche aufgeloester Zuweisungen


def _dotted(knoten):
    teile = []
    while isinstance(knoten, ast.Attribute):
        teile.append(knoten.attr)
        knoten = knoten.value
    if isinstance(knoten, ast.Name):
        teile.append(knoten.id)
        return ".".join(reversed(teile))
    return None


def _ziel_namen(ziel):
    if isinstance(ziel, ast.Name):
        yield ziel
    elif isinstance(ziel, (ast.Tuple, ast.List)):
        for e in ziel.elts:
            yield from _ziel_namen(e)
    elif isinstance(ziel, ast.Starred):
        yield from _ziel_namen(ziel.value)


def _klassifiziere(voll):
    """(art, modul, attr) fuer einen Start, sonst None. art: mit | ohne | wrapper."""
    modul, _, attr = voll.rpartition(".")
    if not modul:
        return None
    letzte = modul.rsplit(".", 1)[-1]
    for m, namen in PROZESS_AUFRUFE.items():
        if attr in namen and (modul == m or m.rsplit(".", 1)[-1] == letzte):
            art = "mit" if attr in MIT_CREATIONFLAGS.get(m.rsplit(".", 1)[-1], ()) else "ohne"
            return art, m, attr
    if attr in WRAPPER.get(letzte, ()):
        return "wrapper", letzte, attr
    return None


class Analyse:
    """Eine Datei: Aliase, Bindungen (Census), symtable-Scopes und die Pruefung der Starts."""

    def __init__(self, quelle):
        self.baum = ast.parse(quelle)
        self.tabelle = symtable.symtable(quelle, "<fenster_pruefung>", "exec")
        self.eltern = {}
        for n in ast.walk(self.baum):
            for k in ast.iter_child_nodes(n):
                self.eltern[k] = n
        self._tabellen = defaultdict(list)
        self._sammle_tabellen(self.tabelle)
        self.rueckgabe = set()
        self.unbekannt = set()                # Namen mit nicht statisch bestimmbarem Wert (Entpacken, Schleife)
        self.attr_alias = defaultdict(set)    # Attributname -> Start-Funktionen (self.start = subprocess.run)
        self.modul_alias, self.name_alias = self._aliase()
        self._fn_cache = {}
        self.mod_bind = self._sammle(self.baum)
        self._global_rebinds(self.tabelle)

    # ---- Scopes und symtable ------------------------------------------------------------
    def _sammle_tabellen(self, tab):
        for kind in tab.get_children():
            self._tabellen[(kind.get_type(), kind.get_name(), kind.get_lineno())].append(kind)
            self._sammle_tabellen(kind)

    def _tab(self, scope):
        if isinstance(scope, ast.Module):
            return self.tabelle
        if isinstance(scope, ast.ClassDef):
            schluessel = ("class", scope.name, scope.lineno)
        elif isinstance(scope, ast.Lambda):
            schluessel = ("function", "lambda", scope.lineno)
        else:
            schluessel = ("function", scope.name, scope.lineno)
        treffer = self._tabellen.get(schluessel, [])
        return treffer[0] if len(treffer) == 1 else None

    def _global_rebinds(self, tab):
        for kind in tab.get_children():
            for sym in kind.get_symbols():
                if sym.is_declared_global() and (sym.is_assigned() or sym.is_imported() or sym.is_namespace()):
                    self.mod_bind[sym.get_name()].append(Bindung(sym.get_name(), "global", self.baum))
            self._global_rebinds(kind)

    def scope_von(self, knoten):
        vorher, n = knoten, self.eltern.get(knoten)
        while n is not None:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if any(vorher is s for s in n.body):
                    return n
            elif isinstance(n, ast.Lambda):
                if vorher is n.body:
                    return n
            vorher, n = n, self.eltern.get(n)
        return self.baum

    # ---- Aliase (grosszuegig: dient nur dem ERKENNEN eines Starts) -----------------------
    def _aliase(self):
        modul_alias, name_alias = defaultdict(set), defaultdict(set)
        for n in ast.walk(self.baum):
            if isinstance(n, ast.Import):
                for a in n.names:
                    if a.asname:
                        modul_alias[a.asname].add(a.name)
                    else:
                        kopf = a.name.split(".")[0]
                        modul_alias[kopf].add(kopf)
            elif isinstance(n, ast.ImportFrom):
                modul = n.module or ""
                for a in n.names:
                    if a.name == "*":
                        for name in PROZESS_AUFRUFE.get(modul, ()):
                            name_alias[name].add(f"{modul}.{name}")
                        continue
                    name_alias[a.asname or a.name].add(f"{modul}.{a.name}" if modul else a.name)
        self.modul_alias, self.name_alias = modul_alias, name_alias
        # Zuweisung statt Import: `m = subprocess`, `start = subprocess.run`, `p = functools.partial(subprocess.run)`,
        # Default-Argument, Lambda, Rueckgabe, `importlib.import_module("subprocess")`: der Name wird Alias,
        # jeder Aufruf darueber ist ein Start (nicht beweisbar -> melden). Mehrere Durchlaeufe fuer Ketten.
        # Alle Bindungsformen des AST (Assign, AnnAssign, AugAssign, NamedExpr, For/comprehension, With, Match,
        # Default/Lambda, Import); nicht statisch bestimmbare Werte (Tupel-Entpacken aus Funktion, Schleife ueber
        # Unbekanntes) machen den Namen "unbekannt".
        for _ in range(3):
            for n in ast.walk(self.baum):
                if isinstance(n, ast.Assign):
                    for t in n.targets:
                        self._binde_ziel(t, n.value)
                elif isinstance(n, ast.AnnAssign):
                    self._binde_ziel(n.target, n.value)
                elif isinstance(n, (ast.AugAssign, ast.NamedExpr)):
                    self._binde_ziel(n.target, n.value)
                elif isinstance(n, (ast.For, ast.AsyncFor, ast.comprehension)):
                    if isinstance(n.iter, (ast.List, ast.Tuple, ast.Set)):
                        for e in n.iter.elts:
                            self._binde_ziel(n.target, e)
                    else:
                        self._binde_ziel(n.target, None)
                elif isinstance(n, (ast.With, ast.AsyncWith)):
                    for it in n.items:
                        if it.optional_vars is not None:
                            start = it.context_expr if self._start_voll(it.context_expr) else None
                            self._binde_ziel(it.optional_vars, start)
                elif isinstance(n, ast.Match):
                    v = self._start_voll(n.subject)
                    for c in n.cases:
                        for m in ast.walk(c.pattern):
                            nm = getattr(m, "name", None) if isinstance(m, (ast.MatchAs, ast.MatchStar)) else None
                            if nm:
                                if v:
                                    self.name_alias[nm].add(v)
                                else:
                                    self.unbekannt.add(nm)
                elif isinstance(n, ast.ClassDef):
                    for b in n.bases:
                        voll = self._start_voll(b)
                        if voll:
                            self.name_alias[n.name].add(voll)
                elif isinstance(n, ast.arguments):
                    pos = n.posonlyargs + n.args
                    for arg, d in zip(pos[len(pos) - len(n.defaults):], n.defaults):
                        self._binde(arg.arg, d)
                    for arg, d in zip(n.kwonlyargs, n.kw_defaults):
                        if d is not None:
                            self._binde(arg.arg, d)
                elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    for r in ast.walk(n):
                        if isinstance(r, ast.Return) and r.value is not None and self._start_voll(r.value):
                            self.rueckgabe.add(n.name)
        return modul_alias, name_alias

    def kandidaten(self, ausdruck):
        roh = _dotted(ausdruck)
        if roh is None:
            return []
        kopf, _, rest = roh.partition(".")
        ziele = self.name_alias.get(kopf, set()) | self.modul_alias.get(kopf, set())
        voll = [t + ("." + rest if rest else "") for t in sorted(ziele)]
        return voll + [roh]

    def _start_voll(self, e):
        """Voller Name der Start-Funktion, die der Ausdruck als WERT liefert (Name, Attribut, partial, Lambda)."""
        if isinstance(e, ast.Lambda):
            return self._start_voll(e.body)
        if isinstance(e, ast.Call):
            roh = _dotted(e.func)
            if roh is not None and roh.rsplit(".", 1)[-1] == "partial" and e.args:
                return self._start_voll(e.args[0])
            return None
        if isinstance(e, (ast.Name, ast.Attribute)):
            for voll in self.kandidaten(e):
                if _klassifiziere(voll):
                    return voll
            m = self._dyn_modul(e.value) if isinstance(e, ast.Attribute) else None
            if m not in (None, "?"):
                voll = f"{m}.{e.attr}"
                return voll if _klassifiziere(voll) else None
        return None

    def _binde_ziel(self, ziel, wert):
        """Bindet ein Zuweisungsziel an `wert` (None = nicht statisch bestimmbar)."""
        if isinstance(ziel, ast.Name):
            if wert is None:
                self.unbekannt.add(ziel.id)
            else:
                self._binde(ziel.id, wert)
        elif isinstance(ziel, (ast.Tuple, ast.List)):
            gleich = isinstance(wert, (ast.Tuple, ast.List)) and len(wert.elts) == len(ziel.elts)
            if gleich and not any(isinstance(e, ast.Starred) for e in ziel.elts + wert.elts):
                for z, w in zip(ziel.elts, wert.elts):
                    self._binde_ziel(z, w)
            else:
                for nm in _ziel_namen(ziel):
                    self.unbekannt.add(nm.id)
        elif isinstance(ziel, ast.Starred):
            for nm in _ziel_namen(ziel):
                self.unbekannt.add(nm.id)
        elif isinstance(ziel, ast.Attribute) and wert is not None:
            voll = self._start_voll(wert)
            if voll:
                self.attr_alias[ziel.attr].add(voll)

    def _binde(self, name, wert):
        voll = self._start_voll(wert)
        if voll:
            self.name_alias[name].add(voll)
            return
        if isinstance(wert, (ast.Name, ast.Attribute)):
            m = self.start_art_modul(wert)
            if m is not None:
                self.modul_alias[name].add(m)
                return
        m = self._dyn_modul(wert)
        if m not in (None, "?"):
            self.modul_alias[name].add(m)

    def _dyn_modul(self, e):
        """Prozess-Modul hinter `importlib.import_module("x")`, `__import__("x")`, `sys.modules["x"]`;
        "?" bei nicht konstantem Namen, sonst None."""
        arg = None
        if isinstance(e, ast.Call) and e.args and _dotted(e.func) in IMPORT_FUNKTIONEN:
            arg = e.args[0]
        elif isinstance(e, ast.Subscript) and _dotted(e.value) == "sys.modules":
            arg = e.slice
        else:
            return None
        if not (isinstance(arg, ast.Constant) and isinstance(arg.value, str)):
            return "?"
        for m in PROZESS_AUFRUFE:
            if arg.value == m:
                return m
        return None

    def start_art(self, ausdruck):
        if isinstance(ausdruck, ast.Attribute):
            for voll in sorted(self.attr_alias.get(ausdruck.attr, ())):
                k = _klassifiziere(voll)
                if k:
                    return k
        if isinstance(ausdruck, ast.Attribute):
            m = self._dyn_modul(ausdruck.value)
            if m == "?":
                if any(ausdruck.attr in namen for namen in PROZESS_AUFRUFE.values()):
                    return "ohne", "dynamischer Modulzugriff", ausdruck.attr
            elif m is not None:
                k = _klassifiziere(f"{m}.{ausdruck.attr}")
                if k:
                    return k
        if isinstance(ausdruck, ast.Call):
            roh = _dotted(ausdruck.func)
            if roh is not None and roh.rsplit(".", 1)[-1] in self.rueckgabe:
                k = None
                for f in ast.walk(self.baum):
                    if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and f.name == roh.rsplit(".", 1)[-1]:
                        for r in ast.walk(f):
                            if isinstance(r, ast.Return) and r.value is not None:
                                v = self._start_voll(r.value)
                                k = _klassifiziere(v) if v else None
                                if k:
                                    return k
        for voll in self.kandidaten(ausdruck):
            k = _klassifiziere(voll)
            if k:
                return k
        return None

    # ---- Bindungen (Census) ---------------------------------------------------------------
    def _sammle(self, scope):
        erg = defaultdict(list)

        def add(name, art, knoten, **kw):
            erg[name].append(Bindung(name, art, knoten, **kw))

        def besuche(n):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                add(n.name, "def", n)
                return
            if isinstance(n, ast.ClassDef):
                add(n.name, "class", n)
                return
            if isinstance(n, ast.Lambda):
                return
            direkt = self.eltern.get(n) is scope
            if isinstance(n, ast.Assign):
                einfach = len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
                for t in n.targets:
                    for nm in _ziel_namen(t):
                        add(nm.id, "assign", n, einfach=einfach, direkt=direkt)
            elif isinstance(n, ast.AnnAssign):
                for nm in _ziel_namen(n.target):
                    add(nm.id, "annassign", n, einfach=n.value is not None, direkt=direkt)
            elif isinstance(n, ast.AugAssign):
                for nm in _ziel_namen(n.target):
                    add(nm.id, "aug", n)
            elif isinstance(n, (ast.For, ast.AsyncFor)):
                for nm in _ziel_namen(n.target):
                    add(nm.id, "for", n)
            elif isinstance(n, (ast.With, ast.AsyncWith)):
                for it in n.items:
                    if it.optional_vars is not None:
                        for nm in _ziel_namen(it.optional_vars):
                            add(nm.id, "with", n)
            elif isinstance(n, ast.ExceptHandler):
                if n.name:
                    add(n.name, "except", n)
            elif isinstance(n, ast.Import):
                for a in n.names:
                    if a.asname:
                        add(a.asname, "import", n, ziel=a.name)
                    else:
                        kopf = a.name.split(".")[0]
                        add(kopf, "import", n, ziel=kopf)
            elif isinstance(n, ast.ImportFrom):
                for a in n.names:
                    if a.name == "*":
                        add("*", "importfrom", n)
                    else:
                        ziel = f"{n.module}.{a.name}" if (n.module and n.level == 0) else None
                        add(a.asname or a.name, "importfrom", n, ziel=ziel)
            elif isinstance(n, ast.NamedExpr):
                for nm in _ziel_namen(n.target):
                    add(nm.id, "walrus", n)
            elif isinstance(n, ast.comprehension):
                for nm in _ziel_namen(n.target):
                    add(nm.id, "comp", n)
            elif isinstance(n, (ast.MatchAs, ast.MatchStar)):
                if n.name:
                    add(n.name, "match", n)
            elif isinstance(n, ast.MatchMapping):
                if n.rest:
                    add(n.rest, "match", n)
            elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Del):
                add(n.id, "del", n)
            for k in ast.iter_child_nodes(n):
                besuche(k)

        for s in ([] if isinstance(scope, ast.Lambda) else scope.body):
            besuche(s)
        return erg

    def _fn_bindungen(self, scope):
        if scope not in self._fn_cache:
            self._fn_cache[scope] = self._sammle(scope)
        return self._fn_cache[scope]

    # ---- Namensaufloesung (Art A: Werte-Variable, Art B: Herkunfts-Name) -------------------
    def _name_art(self, name, scope):
        """('modul',) | ('lokal',) ; sonst Unbeweisbar."""
        if isinstance(scope, ast.Module):
            return ("modul",)
        tab = self._tab(scope)
        if tab is None:
            raise Unbeweisbar(f"Scope von {name} nicht eindeutig bestimmbar")
        if name not in tab.get_identifiers():
            return ("modul",)
        sym = tab.lookup(name)
        if sym.is_parameter():
            raise Unbeweisbar(f"{name} ist ein Parameter")
        if sym.is_nonlocal():
            raise Unbeweisbar(f"{name} ist nonlocal")
        if sym.is_free():
            raise Unbeweisbar(f"{name} ist eine freie Variable")
        if sym.is_global():
            return ("modul",)
        if sym.is_local() and isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return ("lokal",)
        raise Unbeweisbar(f"{name} ist in diesem Scope nicht aufloesbar")

    def _modul_bindung(self, name):
        if "*" in self.mod_bind:
            raise Unbeweisbar("Stern-Import im Modul")
        bl = self.mod_bind.get(name, [])
        if len(bl) != 1:
            raise Unbeweisbar(f"{name} hat {len(bl)} Modul-Bindungen (verlangt: genau eine)")
        return bl[0]

    def herkunft(self, ausdruck, scope):
        """Dotted Herkunft eines Namens aus GENAU EINER Modul-Import-Bindung, sonst None."""
        if isinstance(ausdruck, ast.Attribute):
            kopf = self.herkunft(ausdruck.value, scope)
            return None if kopf is None else f"{kopf}.{ausdruck.attr}"
        if not isinstance(ausdruck, ast.Name):
            return None
        try:
            if self._name_art(ausdruck.id, scope) != ("modul",):
                return None
            b = self._modul_bindung(ausdruck.id)
        except Unbeweisbar:
            return None
        return b.ziel if b.art in ("import", "importfrom") else None

    def _hilfe(self, func, scope):
        h = self.herkunft(func, scope)
        if h is None:
            return None
        modul, _, name = h.rpartition(".")
        if modul in HILFE_MODULE and name in ("flags_verborgen", "verborgen_kwargs"):
            return name
        return None

    def _ist_eingebaut(self, name, scope):
        try:
            return self._name_art(name, scope) == ("modul",) and not self.mod_bind.get(name) \
                and "*" not in self.mod_bind
        except Unbeweisbar:
            return False

    def _variable(self, name_knoten, scope, ctx, tiefe, auswerten):
        name = name_knoten.id
        art = self._name_art(name, scope)
        if art == ("modul",):
            bind_scope, bindungen = self.baum, self.mod_bind
            if "*" in bindungen:
                raise Unbeweisbar("Stern-Import im Modul")
        else:
            bind_scope, bindungen = scope, self._fn_bindungen(scope)
        bl = bindungen.get(name, [])
        if len(bl) != 1:
            raise Unbeweisbar(f"{name} hat {len(bl)} Zuweisungen (verlangt: genau eine)")
        b = bl[0]
        if b.art not in ("assign", "annassign") or not b.einfach:
            raise Unbeweisbar(f"{name} ist keine einfache Zuweisung")
        if not b.direkt:
            raise Unbeweisbar(f"Zuweisung von {name} steht nicht direkt im Rumpf")
        if bind_scope is scope and \
                (b.knoten.end_lineno, b.knoten.end_col_offset) > (name_knoten.lineno, name_knoten.col_offset):
            raise Unbeweisbar(f"Zuweisung von {name} liegt nicht vor dem Aufruf")
        ctx.bereiche.append((b.knoten.lineno, b.knoten.end_lineno))
        return auswerten(b.knoten.value, bind_scope, ctx, tiefe + 1), bind_scope

    # ---- Auswertung von creationflags -----------------------------------------------------
    def _plattform_weiche(self, e, scope, ctx, tiefe, *, dict_form=False):
        """Nur Windows -> Schutz, sonst exakt {} bzw. 0 (Entscheid E)."""
        test = e.test
        if not (isinstance(test, ast.Compare) and len(test.ops) == 1
                and isinstance(test.ops[0], ast.Eq) and len(test.comparators) == 1
                and isinstance(test.comparators[0], ast.Constant)
                and (self.herkunft(test.left, scope), test.comparators[0].value)
                in (("os.name", "nt"), ("sys.platform", "win32"))):
            raise Unbeweisbar("keine eindeutige Windows-Plattform-Weiche")
        nein = e.orelse
        if dict_form:
            neutral = isinstance(nein, ast.Dict) and not nein.keys
        else:
            neutral = isinstance(nein, ast.Constant) and type(nein.value) is int and nein.value == 0
        if not neutral:
            raise Unbeweisbar("Plattform-Weiche ohne neutralen Nein-Zweig")
        auswerten = self.kw_wert if dict_form else self.wert
        ja = auswerten(e.body, scope, ctx, tiefe + 1)
        if not ja & NO_WINDOW or ja & UNVERTRAEGLICH:
            raise Unbeweisbar("Plattform-Weiche ohne geschuetzten Ja-Zweig")
        return ja

    def wert(self, e, scope, ctx, tiefe=0):
        if tiefe > _TIEFE_MAX:
            raise Unbeweisbar("Ausdruck zu tief verschachtelt")
        if isinstance(e, ast.IfExp):
            return self._plattform_weiche(e, scope, ctx, tiefe)
        if isinstance(e, ast.Constant):
            if type(e.value) is int:
                return e.value
            raise Unbeweisbar("kein Zahlenwert")
        if isinstance(e, ast.BinOp):
            if isinstance(e.op, ast.BitOr):
                return self.wert(e.left, scope, ctx, tiefe + 1) | self.wert(e.right, scope, ctx, tiefe + 1)
            raise Unbeweisbar(f"Operator {type(e.op).__name__} nicht auswertbar (nur |)")
        if isinstance(e, (ast.Name, ast.Attribute)):
            h = self.herkunft(e, scope)
            if h is not None:
                modul, _, name = h.rpartition(".")
                if modul in WERT_MODULE and name in WERTE:
                    return WERTE[name]
                if modul in WERT_MODULE:
                    raise Unbeweisbar(f"unbekannte Konstante {name}")
            if isinstance(e, ast.Name):
                return self._variable(e, scope, ctx, tiefe, self.wert)[0]
            raise Unbeweisbar("Attribut nicht statisch aufloesbar")
        if isinstance(e, ast.Call):
            if self._hilfe(e.func, scope) == "flags_verborgen":
                return NO_WINDOW        # die Hilfe wirft bei DETACHED_PROCESS/CREATE_NEW_CONSOLE immer
            if isinstance(e.func, ast.Name) and e.func.id == "getattr" and self._ist_eingebaut("getattr", scope) \
                    and len(e.args) == 3 and not e.keywords:
                modul = self.herkunft(e.args[0], scope)
                name, default = e.args[1], e.args[2]
                if modul in WERT_MODULE and isinstance(name, ast.Constant) and name.value in WERTE \
                        and isinstance(default, ast.Constant) and default.value == WERTE[name.value]:
                    return WERTE[name.value]
                raise Unbeweisbar("getattr-Ausdruck nicht auf die Konstante mit ihrem Wert als Default beschraenkt")
            raise Unbeweisbar("Funktionsergebnis nicht statisch aufloesbar")
        raise Unbeweisbar(f"{type(e).__name__} nicht statisch aufloesbar")

    def _gleiche_bindung(self, n, bind_scope):
        """False, wenn `n` in einem verschachtelten Scope steht, in dem der Name eine EIGENE lokale Bindung
        oder ein eigener Parameter ist (symtable); sonst (frei, global, unklar) gehoert er zur Bindung."""
        scope = self.scope_von(n)
        if scope is bind_scope:
            return True
        tab = self._tab(scope)
        if tab is None or n.id not in tab.get_identifiers():
            return True
        sym = tab.lookup(n.id)
        return not ((sym.is_local() or sym.is_parameter()) and not sym.is_free() and not sym.is_declared_global())

    def _kw_geprueft_unveraendert(self, name_knoten, bind_scope):
        name = name_knoten.id
        for n in ast.walk(bind_scope):
            if isinstance(n, ast.Name) and n.id == name and n is not name_knoten and self._gleiche_bindung(n, bind_scope):
                p = self.eltern.get(n)
                if isinstance(n.ctx, ast.Store) or isinstance(n.ctx, ast.Del):
                    continue            # die Zuweisung selbst (Anzahl prueft der Census)
                if isinstance(p, ast.keyword) and p.arg is None:
                    continue
                if isinstance(p, ast.Attribute) and p.value is n and p.attr not in MUTIEREND:
                    continue
                if isinstance(p, ast.Subscript) and p.value is n and isinstance(p.ctx, ast.Load):
                    continue
                raise Unbeweisbar(f"{name} wird veraendert oder weitergereicht")
        for n in ast.walk(bind_scope):
            if isinstance(n, ast.Name) and n.id == name and isinstance(n.ctx, (ast.Store, ast.Del))                     and self._gleiche_bindung(n, bind_scope):
                p = self.eltern.get(n)
                if isinstance(p, ast.Subscript):
                    raise Unbeweisbar(f"{name}[...] wird veraendert")

    def kw_wert(self, e, scope, ctx, tiefe=0):
        """creationflags-Wert eines `**`-Ausdrucks (Dict-Literal, dict(...), Hilfe-Aufruf, Variable)."""
        if tiefe > _TIEFE_MAX:
            raise Unbeweisbar("Ausdruck zu tief verschachtelt")
        if isinstance(e, ast.IfExp):
            return self._plattform_weiche(e, scope, ctx, tiefe, dict_form=True)
        if isinstance(e, ast.Call):
            if self._hilfe(e.func, scope) == "verborgen_kwargs":
                return NO_WINDOW
            if isinstance(e.func, ast.Name) and e.func.id == "dict" and self._ist_eingebaut("dict", scope):
                if e.args:
                    raise Unbeweisbar("dict(...) mit Positionsargument")
                zustand = None
                for k in e.keywords:
                    if k.arg is None:
                        zustand = "unbekannt"
                    elif k.arg == "creationflags":
                        zustand = self.wert(k.value, scope, ctx, tiefe + 1)
                if isinstance(zustand, int):
                    return zustand
                raise Unbeweisbar("kein statisch auswertbares creationflags im dict(...)")
            raise Unbeweisbar("Funktionsergebnis nicht statisch aufloesbar")
        if isinstance(e, ast.Dict):
            zustand = None
            for schluessel, v in zip(e.keys, e.values):
                if schluessel is None:
                    try:
                        zustand = self.kw_wert(v, scope, ctx, tiefe + 1)
                    except Unbeweisbar:
                        zustand = "unbekannt"
                elif isinstance(schluessel, ast.Constant) and isinstance(schluessel.value, str):
                    if schluessel.value == "creationflags":
                        zustand = self.wert(v, scope, ctx, tiefe + 1)
                else:
                    zustand = "unbekannt"
            if isinstance(zustand, int):
                return zustand
            raise Unbeweisbar("kein statisch auswertbares creationflags im Dict")
        if isinstance(e, ast.Name):
            wert, bind_scope = self._variable(e, scope, ctx, tiefe, self.kw_wert)
            self._kw_geprueft_unveraendert(e, bind_scope)
            return wert
        raise Unbeweisbar(f"{type(e).__name__} nicht statisch aufloesbar")

    def schutz_grund(self, call, ctx, positional=False):
        """None = geschuetzt, sonst der Grund der Meldung."""
        scope = self.scope_von(call)
        wert, fehler = None, []
        # Effektive Reihenfolge: jede spaetere Quelle ueberschreibt creationflags; geschuetzt nur, wenn die
        # LETZTE moegliche Quelle beweisbar ist (eine spaetere unbekannte **-Quelle macht den Stand unbekannt).
        quellen = []
        if positional and len(call.args) > POS_CREATIONFLAGS                 and not any(isinstance(a, ast.Starred) for a in call.args[:POS_CREATIONFLAGS + 1]):
            quellen.append((True, call.args[POS_CREATIONFLAGS]))      # Popen(..., creationflags) positionell
        quellen.extend((k.arg == "creationflags", k.value) for k in call.keywords if k.arg in (None, "creationflags"))
        for ist_wert, ausdruck in quellen:
            try:
                wert = self.wert(ausdruck, scope, ctx) if ist_wert else self.kw_wert(ausdruck, scope, ctx)
            except Unbeweisbar as ex:
                wert = None
                fehler.append(str(ex))
        if wert is None:
            if not fehler:
                return "ohne creationflags"
            return "nicht beweisbar geschuetzt: letzte creationflags-Quelle nicht beweisbar: " + "; ".join(fehler)
        if not wert & NO_WINDOW:
            return f"creationflags {wert:#x} ohne CREATE_NO_WINDOW"
        if wert & UNVERTRAEGLICH:
            return f"creationflags {wert:#x} mit DETACHED_PROCESS/CREATE_NEW_CONSOLE (Windows ignoriert CREATE_NO_WINDOW)"
        return None

    # ---- Pruefung einer Datei --------------------------------------------------------------
    def funde(self, beruehrt):
        """Alle Funde in Aufrufen/Weitergaben, die `beruehrt` (Menge von Zeilen) schneiden."""
        funde = []

        def getroffen(lo, hi, extra=()):
            return any(z in beruehrt for z in range(lo, hi + 1)) or \
                any(any(z in beruehrt for z in range(a, b + 1)) for a, b in extra)

        for n in ast.walk(self.baum):
            if isinstance(n, ast.Call):
                k = self.start_art(n.func)
                if k is not None:
                    art, modul, attr = k
                    name = f"{modul}.{attr}"
                    if art == "ohne":
                        if getroffen(n.lineno, n.end_lineno):
                            funde.append(Fund(n.lineno, name, "Art ohne creationflags-Parameter (immer melden)"))
                        continue
                    ctx = Kontext()
                    grund = self.schutz_grund(n, ctx, positional=modul == "subprocess")
                    if grund is not None and getroffen(n.lineno, n.end_lineno, ctx.bereiche):
                        funde.append(Fund(n.lineno, name, grund))
                    continue
                if self._parameter_start_form(n) and getroffen(n.lineno, n.end_lineno):
                    funde.append(Fund(n.lineno, n.func.id, "Aufruf eines Funktionsparameters in Programm-Aufruf-Form (Fabrik, nicht beweisbar)"))
                if isinstance(n.func, ast.Name) and n.func.id in self.unbekannt and self.start_wert_vorhanden() and getroffen(n.lineno, n.end_lineno):
                    funde.append(Fund(n.lineno, n.func.id, "Name mit nicht statisch bestimmbarem Wert (Entpacken/Schleife), im Modul kommt ein Start-Objekt oder Prozess-Modul als Wert vor (nicht beweisbar)"))
                if isinstance(n.func, ast.Attribute) and isinstance(n.func.value, (ast.Subscript, ast.Call)) and any(n.func.attr in nm for nm in PROZESS_AUFRUFE.values()) and self.container_bindung() and getroffen(n.lineno, n.end_lineno):
                    funde.append(Fund(n.lineno, "Container-Modul-Aufruf", "Modul aus Container/Aufruf-Ergebnis, im Modul ist ein Start-Objekt oder Prozess-Modul in einen Container gebunden (nicht beweisbar)"))
                if isinstance(n.func, (ast.Subscript, ast.Call)) and self.container_bindung()                         and getroffen(n.lineno, n.end_lineno):
                    funde.append(Fund(n.lineno, "Container-Aufruf", "Ziel ist ein Element oder Aufruf-Ergebnis, und im Modul "
                                      "ist ein Start-Objekt in einen Container gebunden (nicht beweisbar)"))
                if isinstance(n.func, ast.Name) and n.func.id == "getattr" and n.args:
                    k2 = self.start_art_modul(n.args[0])
                    if k2 is not None:
                        ziel = n.args[1] if len(n.args) > 1 else None
                        if not (isinstance(ziel, ast.Constant) and isinstance(ziel.value, str)) \
                                or ziel.value in PROZESS_AUFRUFE.get(k2, ()):
                            if getroffen(n.lineno, n.end_lineno):
                                funde.append(Fund(n.lineno, f"getattr({k2}, ...)", "dynamischer Zugriff auf einen Start"))
        for n in ast.walk(self.baum):
            if isinstance(n, ast.Subscript) and getroffen(n.lineno, n.end_lineno):
                v = n.value
                basis = None
                if isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and v.func.id == "vars" and v.args:
                    basis = v.args[0]
                elif isinstance(v, ast.Attribute) and v.attr == "__dict__":
                    basis = v.value
                if basis is not None and self.start_art_modul(basis) is not None:
                    funde.append(Fund(n.lineno, "vars/__dict__", "dynamischer Zugriff auf den Namensraum eines Prozess-Moduls"))
        funde.extend(self._weitergaben(getroffen))
        funde.sort(key=lambda f: (f.zeile, f.aufruf))
        return funde

    def _parameter_start_form(self, call):
        """Aufruf eines Funktionsparameters (auch *args/**kwargs, Lambda), der wie ein Programmstart aussieht."""
        if not isinstance(call.func, ast.Name):
            return False
        scope = self.scope_von(call)
        if isinstance(scope, ast.Module):
            return False
        tab = self._tab(scope)
        if tab is None or call.func.id not in tab.get_identifiers() or not tab.lookup(call.func.id).is_parameter():
            return False
        if any(k.arg in POPEN_SCHLUESSEL for k in call.keywords):
            return True
        if not call.args:
            return False
        a = call.args[0]
        if isinstance(a, (ast.List, ast.Tuple)) and a.elts:
            return isinstance(a.elts[0], ast.Constant) and isinstance(a.elts[0].value, str)
        return False

    def start_wert_vorhanden(self):
        """True, wenn ein Start-Objekt oder Prozess-Modul irgendwo als WERT vorkommt (nicht nur als Aufruf-Ziel)."""
        if not hasattr(self, "_wertvorkommen"):
            self._wertvorkommen = False
            for n in ast.walk(self.baum):
                if not isinstance(n, (ast.Name, ast.Attribute)) or not isinstance(getattr(n, "ctx", None), ast.Load):
                    continue
                if self._wert_kontext(n, self.eltern.get(n)) and (self.start_art(n) is not None or self.start_art_modul(n) is not None):
                    self._wertvorkommen = True
                    break
        return self._wertvorkommen

    def container_bindung(self):
        """True, wenn irgendwo ein Start-Objekt in einen Container gebunden wird (Literal, append/add/insert/
        extend/update/setdefault, Subscript-Zuweisung)."""
        if not hasattr(self, "_container"):
            self._container = False
            for n in ast.walk(self.baum):
                if not isinstance(n, (ast.Name, ast.Attribute)) or not isinstance(getattr(n, "ctx", None), ast.Load):
                    continue
                if self.start_art(n) is None and self.start_art_modul(n) is None:
                    continue
                p = self.eltern.get(n)
                if isinstance(p, (ast.List, ast.Tuple, ast.Set)) or (isinstance(p, ast.Dict) and n in p.values):
                    self._container = True
                elif isinstance(p, ast.Call) and n in p.args and isinstance(p.func, ast.Attribute)                         and p.func.attr in ("append", "add", "insert", "extend", "update", "setdefault"):
                    self._container = True
                elif isinstance(p, ast.Assign) and p.value is n and any(isinstance(t, ast.Subscript) for t in p.targets):
                    self._container = True
        return self._container

    def start_art_modul(self, ausdruck):
        for voll in self.kandidaten(ausdruck):
            letzte = voll.rsplit(".", 1)[-1]
            for m in PROZESS_AUFRUFE:
                if voll == m or letzte == m.rsplit(".", 1)[-1]:
                    return m
        return None

    def _weitergaben(self, getroffen):
        """Start-Funktionen als Wert (nicht als Aufruf-Ziel): Fabrik-Weitergabe, nicht aufloesbar."""
        funde = []
        for n in ast.walk(self.baum):
            if not isinstance(n, (ast.Name, ast.Attribute)) or not isinstance(getattr(n, "ctx", None), ast.Load):
                continue
            p = self.eltern.get(n)
            if isinstance(p, ast.Attribute) and p.value is n:
                continue
            if isinstance(p, ast.Call) and p.func is n:
                continue
            if not self._wert_kontext(n, p):
                continue
            k = self.start_art(n)
            if k is None:
                continue
            if isinstance(p, ast.Call) and p.args and p.args[0] is n:
                pk = self.start_art(p.func)
                if pk is not None and pk[0] == "wrapper":
                    continue        # an lastsicht.run/starte weitergereicht: der Wrapper-Aufruf selbst wird geprueft
            if getroffen(n.lineno, n.end_lineno):
                funde.append(Fund(n.lineno, f"{k[1]}.{k[2]}", "als Wert weitergereicht (Fabrik-Aufruf nicht aufloesbar)"))
        return funde

    def _wert_kontext(self, n, p):
        if isinstance(p, ast.Call):
            if isinstance(p.func, ast.Name) and p.func.id in ("isinstance", "issubclass", "getattr", "hasattr", "setattr"):
                return False
            return n in p.args
        if isinstance(p, ast.keyword):
            return True
        if isinstance(p, (ast.Assign, ast.AnnAssign, ast.NamedExpr)):
            return p.value is n
        if isinstance(p, ast.Return):
            return True
        if isinstance(p, ast.ClassDef):
            return n in p.bases
        if isinstance(p, ast.arguments):
            return n in p.defaults or n in p.kw_defaults
        if isinstance(p, (ast.List, ast.Tuple, ast.Set)):
            return True
        if isinstance(p, ast.Dict):
            return n in p.values or n in p.keys
        return False


def pruefe_quelle(quelle, beruehrt):
    """Funde einer Datei (Text) bei der Menge `beruehrt` hinzugefuegter/geaenderter Zeilen und Loesch-Anker."""
    return Analyse(quelle).funde(set(beruehrt))


# ---- git ------------------------------------------------------------------------------------
def _git(*args):
    r = subprocess.run(["git", *args], capture_output=True, **verborgen_kwargs())
    if r.returncode != 0:
        raise GitFehler(f"git {' '.join(args)}: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r.stdout


def im_umfang(pfad):
    teile = pfad.split("/")
    return pfad.endswith(".py") and "_archive" not in teile[:-1] and not pfad.startswith("tests/fixtures/")


def lies_dateien():
    """[(status, alter_pfad, neuer_pfad)] aus `git diff --cached --name-status -M -z` (A C M R T)."""
    teile = _git("diff", "--cached", "--name-status", "-M", "--diff-filter=ACMRT", "-z").decode("utf-8", "replace").split("\0")
    ergebnis, i = [], 0
    while i < len(teile) and teile[i]:
        status = teile[i]
        i += 1
        if status[0] in "RC":
            ergebnis.append((status[0], teile[i], teile[i + 1]))
            i += 2
        else:
            ergebnis.append((status[0], teile[i], teile[i]))
            i += 1
    return ergebnis


def lies_hunks(alt, neu):
    """(binaer, beruehrte_zeilen) einer Datei aus `git diff --cached -U0 -M`: Zeilen der neuen Seite
    plus Loesch-Anker (Hunk ohne neue Zeilen `+c,0`: Zeilen c und c+1)."""
    pfade = [alt] if alt == neu else [alt, neu]
    text = _git("--literal-pathspecs", "diff", "--cached", "-U0", "-M", "--diff-filter=ACMRT",
                "--no-color", "--no-ext-diff", "--", *pfade).decode("utf-8", "replace")
    if "\nBinary files " in "\n" + text or "GIT binary patch" in text:
        return True, set()
    zeilen = set()
    for z in text.splitlines():
        m = HUNK_RE.match(z)
        if not m:
            continue
        start = int(m.group(3))
        anzahl = 1 if m.group(4) is None else int(m.group(4))
        if anzahl == 0:
            zeilen.update((start, start + 1))
        else:
            zeilen.update(range(start, start + anzahl))
    return False, zeilen


def lies_ausnahmen(bereich):
    text = _git("log", "--format=%B", bereich).decode("utf-8", "replace")
    ausnahmen = {}
    for zeile in text.splitlines():
        m = AUSNAHME_RE.match(zeile)
        if m:
            ausnahmen[m.group("pfad")] = m.group("grund")
    return ausnahmen


def _ascii(text):
    return text.encode("ascii", "backslashreplace").decode("ascii")


class _Umzug:
    """Ticket #4260 (E25.5): echte Umzuege unveraenderter Funktionen (HEAD = Basis, Index = Kopf), lazy gelesen.

    Nur Funktionen aus `umzuege` (der Ursprung fehlt im Kopf; eine Kopie bleibt gezaehlt) UND nur bei gleicher
    Import-Bindung: jeder Start-Name der Prozessstart-Aufrufe der Funktion (die die Wache selbst findet, z. B.
    `subprocess`, `run`; andere Namen der Funktion zaehlen nicht), ist in Kopf- und
    Ursprungs-Datei gleich gebunden (gleiche Import-Anweisung bzw. gleiche Zuweisung/Definition, als Syntaxbaum
    ohne Positionen, samt der Namen in diesen Bindungen). Sonst bleibt die Stelle gezaehlt. Grenze: eine
    Funktion, die ein Alias in einem anderen Modul bindet, sieht der Vergleich nicht (nur diese zwei Dateien)."""

    def __init__(self, eintraege):
        self.pfade = sorted({p for _s, a, n in eintraege for p in (a, n) if im_umfang(p)})
        self._sicht = None
        self._baeume = {}
        self._texte = None

    def _lade(self):
        if self._sicht is None:
            try:
                kopf = ve.lies_funktionen(".", ve.INDEX, self.pfade)
                basis = ve.lies_funktionen(".", ve.Ref("HEAD"), self.pfade)
            except ve.VerschiebungsFehler as e:
                raise GitFehler(str(e)) from e
            self._sicht = (kopf, ve.verschoben(basis, kopf).umzuege)
        return self._sicht

    def _basis_baum(self, pfad):
        if pfad not in self._baeume:
            if self._texte is None:  # ein einziger Lesegang fuer alle Diff-Pfade statt ein Git-Start je Datei
                try:
                    self._texte = ve.lies_texte(".", ve.Ref("HEAD"), self.pfade)
                except ve.VerschiebungsFehler as e:
                    raise GitFehler(str(e)) from e
            text = self._texte.get(pfad)
            try:
                self._baeume[pfad] = ast.parse(text) if text is not None else None
            except (SyntaxError, ValueError, RecursionError):
                self._baeume[pfad] = None
        return self._baeume[pfad]

    @staticmethod
    def _start_namen(analyse, funktion, von, bis):
        """Start-Namen der Prozessstart-Aufrufe, die die Wache in der Funktion findet (`subprocess`, `run`).
        None, wenn ein Fund nicht auf einen solchen Aufruf zurueckgeht (dann vergleicht die Bindung streng
        jeden Aufruf-Wurzelnamen)."""
        funde = analyse.funde(set(range(von, bis + 1)))
        namen = set()
        for fund in funde:
            treffer = {ve.call_wurzel(n.func) for n in ast.walk(funktion)
                       if isinstance(n, ast.Call) and n.lineno == fund.zeile and analyse.start_art(n.func) is not None}
            treffer.discard(None)
            if not treffer:
                return None
            namen |= treffer
        return namen

    def zeilen(self, neu, analyse):
        """Zeilen der echt umgezogenen, unveraenderten Funktionen mit gleicher Bindung in `neu`."""
        kopf_baum = analyse.baum
        kopf, umzuege = self._lade()
        knoten = dict(ve.durchlaufe(kopf_baum, neu))
        aus = set()
        for schluessel, funktion in kopf.funktionen.items():
            if ve.datei_von(schluessel) != neu or schluessel not in umzuege or schluessel not in knoten:
                continue
            basis_baum = self._basis_baum(ve.datei_von(umzuege[schluessel]))
            namen = self._start_namen(analyse, knoten[schluessel], funktion.von, funktion.bis)
            if basis_baum is not None and ve.gleiche_bindung(basis_baum, kopf_baum, knoten[schluessel], namen):
                aus.update(range(funktion.von, funktion.bis + 1))
        return aus


def pruefe(bereich):
    """Returns (rc, ausgabezeilen)."""
    aus = []
    verstoesse, genutzt, ausfaelle = [], [], []
    uebergangen = 0
    try:
        ausnahmen = lies_ausnahmen(bereich)
        # Ohne `reset --soft <Basis>` ist der Index leer und die Pruefung laese nichts: nicht gruen melden.
        if not _git("diff", "--cached", "--name-only") and _git("--no-optional-locks", "diff", "--name-only", bereich):
            basis = bereich.split("..")[0]
            return 3, [_ascii(f"NICHT PRUEFBAR: nichts vorgemerkt, der Bereich {bereich} hat aber "
                              f"Aenderungen. Abhilfe: `git reset --soft {basis}`.")]
        eintraege = lies_dateien()
        umzug = _Umzug(eintraege)
        for status, alt, neu in eintraege:
            if not im_umfang(neu):
                continue
            try:
                binaer, zeilen = lies_hunks(alt, neu)
                if binaer:
                    aus.append(f"uebergangen (Binaerdatei): {neu}")
                    continue
                if not zeilen:
                    continue                 # reine Umbenennung, Moduswechsel: nichts Neues
                quelle = _git("show", f":{neu}").decode("utf-8-sig")
                analyse = Analyse(quelle)
                funde = analyse.funde(set(zeilen))
                if funde:
                    # E25.5: nur echt umgezogene, unveraenderte Funktionen mit gleicher Bindung fallen heraus.
                    try:
                        uebrig = set(zeilen) - umzug.zeilen(neu, analyse)
                        if uebrig != set(zeilen):
                            rest = analyse.funde(uebrig)
                            uebergangen += len(funde) - len(rest)
                            funde = rest
                    except (SyntaxError, ValueError, RecursionError, GitFehler, OSError) as exc:
                        # Ohne vollstaendigen Umzugsnachweis bleiben die bereits erkannten Starts Funde.
                        ausfaelle.append(f"{neu}: Umzugsvergleich nicht pruefbar: {exc}")
            except UnicodeDecodeError as e:
                ausfaelle.append(f"{neu}: Datei nicht als UTF-8 lesbar ({e.reason})")
                continue                     # Lese-/Parse-Fehler: nie per Ausnahme unterdrueckbar
            except (SyntaxError, ValueError, RecursionError) as e:
                ausfaelle.append(f"{neu}:{getattr(e, 'lineno', None) or 1}: Datei nicht parsebar: {e}")
                continue
            except (GitFehler, OSError) as e:
                ausfaelle.append(f"{neu}: git nicht lesbar: {e}")
                continue
            if not funde:
                continue
            if neu in ausnahmen:
                genutzt.append((neu, ausnahmen[neu], len(funde)))
            else:
                verstoesse.extend((neu, f) for f in funde)
    except (GitFehler, OSError, IndexError) as e:
        ausfaelle.append(f"git nicht lesbar: {e}")
    aus.extend(_ascii(f"NICHT PRUEFBAR: {e}") for e in ausfaelle)
    for pfad, grund, n in genutzt:
        aus.append(_ascii(f"Ausnahme genutzt: {pfad} ({n} Stelle(n)) - {grund}"))
    if uebergangen:
        aus.append(f"{uebergangen} Stelle(n) als verschoben-unveraendert uebergangen")
    for pfad, f in verstoesse:
        aus.append(_ascii(f"ROT: {pfad}:{f.zeile}: {f.aufruf} - {f.grund}"))
    if verstoesse:
        aus.append("Abhilfe: **verborgen_kwargs() oder creationflags=flags_verborgen(...) aus scripts/start_hilfe.py "
                   "(oder creationflags=subprocess.CREATE_NO_WINDOW). Gewollt sichtbar? Dann eine Commit-Nachricht "
                   "des Pull-Requests mit der Zeile `Fenster-sichtbar: <pfad> <Mittelpunkt U+00B7> <Grund>` versehen.")
        return 1, aus
    if ausfaelle:
        return 3, aus
    aus.append(f"Fenster-Pruefung gruen ({len(genutzt)} Ausnahme(n) genutzt).")
    return 0, aus


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--bereich", required=True, help="BASE..HEAD des Pull-Requests (fuer die Ausnahme-Zeilen)")
    args = p.parse_args(argv)
    rc, aus = pruefe(args.bereich)
    for z in aus:
        print(z, file=sys.stderr if rc else sys.stdout)
    return rc


if __name__ == "__main__":
    sys.exit(main())
