#!/usr/bin/env python3
"""Linien aus Quellen, nicht aus dem Modell (SYS-CODEBILD-01, B5).

Nur graph importiert den aktuellen Arbeitsstand; niemals invoke, niemals alte
Stände ausführen. Statische Ungewissheit bleibt eine belegte Lücke.
lauf, sitzung und marken lesen echte Quellen nur lesend und geben keine
Zustandswerte, Nachrichtentexte oder Werkzeug-Argumente aus (B4 L4, L5, L12).
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter, defaultdict
from contextlib import closing, redirect_stdout
from datetime import datetime, timedelta, timezone
import hashlib
import importlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tokenize
import uuid

import wurzeln


# B4 L1: harte Grenzen, keine Kürzung. L3: gemessene Vorgabe, erweiterbar.
MAX_ZEICHEN = 50_000
MAX_KANTEN = 500
GRAPH_MODUL = "scripts/graph_prototype_w_graph2.py"
MERMAID_URL = "https://esm.sh/mermaid@11.17.2/dist/mermaid.esm.min.mjs"
# Wert: relativer Pfad im Wegwerf-Ort; `graph_ziehen` bildet ihn ueber
# `wurzeln.runtime_pfad(root, …)` und haengt seine -wal/-shm-Geschwister an.
CHECKPOINT_DB = "graph_checkpoints.sqlite"
# Wert 80 · Quelle: Entscheid dieses Baus, Lesbarkeit der Kiste · Konsequenz:
# nur das Bild kürzt, sichtbar mit Ellipse; das JSON trägt den Text ungekürzt.
MARKE_ANZEIGE = 80
# Wert 100 · Quelle: Entscheid dieses Baus (gemessen 2 PRs je Ticket) ·
# Konsequenz: wird die Grenze erreicht, meldet marken eine Lücke statt still zu enden.
PR_GRENZE = 100
# Wert 100 · Quelle: Messung gh 2.95.0, nodejs/node #44710: 126 Commits, `gh pr view` liefert 100,
# Kommentare ungedeckelt (#5020: 466 von 466) · Konsequenz: an der Grenze meldet marken eine Lücke.
COMMIT_GRENZE = 100


class ZiehFehler(Exception):
    """Keine belastbare Ausgabe; CLI beendet mit 1, ohne Rahmen."""


class UsageFehler(Exception):
    """Aufruf nicht eindeutig; CLI beendet mit 2, ohne Rahmen."""


def fnv1a(text):
    h = 0x811C9DC5
    for b in text.encode("utf-8"):
        h ^= b
        h = (h * 0x01000193) & 0xFFFFFFFF
    return format(h, "08x")


def maskiere(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# Gemessene Vorlage codebild_825/vorlage_rahmen.py, ohne Messinstrumentierung.
STIL = (
    "<style>"
    ".sr-only{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap}"
    "#cb-text{margin:0 0 8px;padding:8px;border:1px solid var(--border);color:var(--text-secondary);"
    "font-family:var(--font-mono);font-size:12px;line-height:1.4;white-space:pre-wrap;overflow-wrap:anywhere}"
    "#cb-zoom{display:flex;gap:6px;margin:0 0 6px}#cb-zoom[hidden]{display:none}"
    "#cb-bild{overflow:auto;cursor:grab;touch-action:none;user-select:none}"
    "#cb-bild svg{display:block;margin:0 auto}"
    "#cb-fuss{margin-top:6px;color:var(--text-secondary);font-family:var(--font-mono);font-size:12px}"
    "#cb-fuss .abw{color:var(--text-danger)}"
    "</style>"
)
# Wert 640 px (HOEHE) · Quelle: Entscheid dieses Baus, Fensterhöhe im Chat ·
# Konsequenz: Einpassen skaliert höchstens auf diese Höhe; sie bleibt beim Zoomen stehen.
# Wert 1.25 (FAKTOR) · Quelle: Entscheid dieses Baus, Schrittweite je Klick ·
# Konsequenz: acht Klicks versechsfachen das Bild fast, Minus macht es rückgängig.
# Wert 8 (MAX_SKALA) · Quelle: Entscheid dieses Baus, obere Zoomgrenze ·
# Konsequenz: darüber kein Plus mehr; die untere Grenze ist die Einpass-Skala (höchstens 1).
SKRIPT = """<script type="module">
const pre = document.getElementById('cb-text');
const zustand = document.getElementById('cb-zustand');
const bild = document.getElementById('cb-bild');
function fnv1a(text) {
  const bytes = new TextEncoder().encode(text);
  let h = 0x811c9dc5;
  for (const b of bytes) {
    h ^= b;
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return h.toString(16).padStart(8, '0');
}
const text = pre.textContent;
const gerechnet = fnv1a(text);
if (gerechnet !== pre.dataset.fnv) {
  zustand.textContent = 'ABWEICHUNG vom Zieher-Text';
  zustand.className = 'abw';
} else {
  zustand.textContent = 'Text unverändert';
  try {
    const mod = await import('%s');
    const mermaid = mod.default;
    const dunkel = document.documentElement.dataset.mode === 'dark';
    mermaid.initialize({ startOnLoad: false, theme: 'base', themeVariables: dunkel ? { darkMode: true, background: '#1f1f1f', primaryColor: '#2d2d2d', primaryTextColor: '#e8e8e8', lineColor: '#bdbdbd' } : { darkMode: false, background: '#ffffff', primaryColor: '#f0f0f0', primaryTextColor: '#1a1a1a', lineColor: '#555555' } });
    const ergebnis = await mermaid.render('cb-svg', text);
    bild.innerHTML = ergebnis.svg;
    const svg = bild.querySelector('svg');
    const w = svg.viewBox.baseVal.width;
    const h = svg.viewBox.baseVal.height;
    svg.removeAttribute('width');
    svg.removeAttribute('height');
    svg.style.maxWidth = 'none';
    const HOEHE = 640;
    const FAKTOR = 1.25;
    const MAX_SKALA = 8;
    let skala = 1;
    let passt = 1;
    let eingepasst = true;
    let breite = 0;
    function setze(s) {
      eingepasst = false;
      const br = bild.getBoundingClientRect();
      const sr = svg.getBoundingClientRect();
      const mx = (br.left + br.width / 2 - sr.left) / skala;
      const my = (br.top + br.height / 2 - sr.top) / skala;
      skala = Math.min(Math.max(s, passt), MAX_SKALA);
      svg.style.width = (w * skala) + 'px';
      svg.style.height = (h * skala) + 'px';
      const sn = svg.getBoundingClientRect();
      bild.scrollLeft += sn.left + mx * skala - (br.left + br.width / 2);
      bild.scrollTop += sn.top + my * skala - (br.top + br.height / 2);
    }
    function einpassen() {
      const b = bild.getBoundingClientRect().width;
      if (b <= 0) return;
      eingepasst = true;
      breite = b;
      passt = Math.min(1, b / w, HOEHE / h);
      skala = passt;
      bild.style.height = Math.round(h * passt) + 'px';
      svg.style.width = (w * passt) + 'px';
      svg.style.height = (h * passt) + 'px';
      bild.scrollLeft = 0;
      bild.scrollTop = 0;
    }
    new ResizeObserver(() => {
      const b = bild.getBoundingClientRect().width;
      if (eingepasst && b > 0 && b !== breite) einpassen();
    }).observe(bild);
    const knoepfe = document.getElementById('cb-zoom').querySelectorAll('button');
    knoepfe[0].addEventListener('click', () => setze(skala * FAKTOR));
    knoepfe[1].addEventListener('click', () => setze(skala / FAKTOR));
    knoepfe[2].addEventListener('click', einpassen);
    let zug = null;
    bild.addEventListener('pointerdown', (e) => {
      zug = { x: e.clientX, y: e.clientY, l: bild.scrollLeft, o: bild.scrollTop };
      bild.setPointerCapture(e.pointerId);
      bild.style.cursor = 'grabbing';
    });
    bild.addEventListener('pointermove', (e) => {
      if (!zug) return;
      bild.scrollLeft = zug.l - (e.clientX - zug.x);
      bild.scrollTop = zug.o - (e.clientY - zug.y);
    });
    const ende = () => { zug = null; bild.style.cursor = ''; };
    bild.addEventListener('pointerup', ende);
    bild.addEventListener('pointercancel', ende);
    document.getElementById('cb-zoom').hidden = false;
    einpassen();
  } catch (fehler) {
    zustand.textContent += ' · Zeichnen nicht möglich';
  }
}
</script>""" % MERMAID_URL


def rahmen(bildtext, commit, unterbefehl):
    fnv = fnv1a(bildtext)
    return "\n".join([
        '<h2 class="sr-only">Bild des Codes: %s am Commit %s, Text und Zeichnung.</h2>'
        % (maskiere(unterbefehl), maskiere(commit)),
        STIL,
        '<pre id="cb-text" data-fnv="%s">%s</pre>' % (fnv, maskiere(bildtext)),
        '<div id="cb-zoom" hidden><button type="button" aria-label="Größer">+</button>'
        '<button type="button" aria-label="Kleiner">−</button>'
        '<button type="button">Einpassen</button></div>',
        '<div id="cb-bild"></div>',
        '<div id="cb-fuss">Commit %s · Prüfsumme %s · <span id="cb-zustand">Prüfsumme nicht prüfbar</span></div>'
        % (maskiere(commit), fnv),
        SKRIPT,
    ])


def git(root, *args):
    # L6: lokale Quelle, keine Stoppuhr; kein interaktiver Git-Befehl.
    p = subprocess.run(["git", "--no-pager", "-C", str(root), *args],
                       capture_output=True, encoding="utf-8", stdin=subprocess.DEVNULL)
    if p.returncode:
        raise ZiehFehler("Git-Quelle nicht lesbar: " + p.stderr.strip())
    return p.stdout.strip("\n")


def wurzel():
    return Path(git(Path.cwd(), "rev-parse", "--show-toplevel")).resolve()


def quellpfad(root, pfad):
    p = (root / pfad).resolve()
    if not p.is_relative_to(root):
        raise ZiehFehler("Quelle muss im Arbeitsordner liegen: " + str(pfad))
    return p


def lesen(pfad):
    with tokenize.open(pfad) as f:
        return f.read()


def modul_pfad(root, name, datei, level=0):
    """Nur existierende lokale Module, keine spekulative Alias-Auflösung."""
    basis = root / datei
    if level:
        basis = basis.parent
        for _ in range(level - 1):
            basis = basis.parent
        kandidaten = [basis / name.replace(".", "/")]
    else:
        kandidaten = [root / name.replace(".", "/"),
                      root / "scripts" / name.replace(".", "/")]
    for k in kandidaten:
        for p in (k.with_suffix(".py"), k / "__init__.py"):
            if p.is_file() and p.resolve().is_relative_to(root):
                return p.resolve().relative_to(root).as_posix()
    return None


def luecke(datei, node, grund):
    return {"datei": datei, "zeile": node.lineno, "grund": grund}


def linie(von, nach, datei, node, funktion, **extra):
    return dict(von=von, nach=nach, art="fest", herkunft="code", datei=datei,
                zeile=node.lineno, funktion=funktion, **extra)


def graph_ast(text, datei):
    """Explizite Kanten in build_graph; nur Literale und START/END."""
    tree = ast.parse(text, filename=datei)
    defs = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    if "build_graph" not in defs:
        raise ZiehFehler("build_graph fehlt: " + datei)
    fn = defs["build_graph"]
    kanten, luecken = [], []

    def wert(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            return n.value
        if isinstance(n, ast.Name) and n.id in ("START", "END"):
            return {"START": "__start__", "END": "__end__"}[n.id]
        raise ValueError("kein Knoten-Literal")

    for n in ast.walk(fn):
        if not isinstance(n, ast.Call) or not isinstance(n.func, ast.Attribute):
            continue
        if n.func.attr not in ("add_edge", "add_conditional_edges"):
            continue
        try:
            von = wert(n.args[0])
            if n.func.attr == "add_edge":
                kanten.append(linie(von, wert(n.args[1]), datei, n, "build_graph"))
            else:
                route = n.args[1]
                if not isinstance(route, ast.Name) or route.id not in defs:
                    raise ValueError("Route nicht lokal definiert")
                mapping = n.args[2]
                if isinstance(mapping, ast.Dict):
                    ziele = mapping.values
                elif isinstance(mapping, (ast.List, ast.Tuple)):
                    ziele = mapping.elts
                else:
                    raise ValueError("dynamische Ziele")
                for ziel in ziele:
                    e = linie(von, wert(ziel), datei, n, "build_graph")
                    e.update(art="bedingt", route=route.id, route_zeile=defs[route.id].lineno,
                             bedingung="nicht geprüft")
                    kanten.append(e)
        except (ValueError, IndexError) as exc:
            luecken.append(luecke(datei, n, "Graph-Aufruf nicht auflösbar: " + str(exc)))
    return kanten, luecken


def quellmenge(root, datei):
    """Statische transitive Repo-Imports, einschließlich Paketinitialisierern.

    Dynamische Imports außerhalb dieser Menge sind die offen benannte Grenze
    der SHA-Prüfung (B6), kein Sandbox-Versprechen.
    """
    offen, gesehen = [datei], set()
    while offen:
        rel = offen.pop()
        if rel in gesehen:
            continue
        gesehen.add(rel)
        p = root / rel
        tree = ast.parse(lesen(p), filename=rel)
        for parent in p.parents:
            if parent == root:
                break
            init = parent / "__init__.py"
            if init.is_file():
                offen.append(init.relative_to(root).as_posix())
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                namen = [(a.name, 0) for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                namen = [(n.module or "", n.level)]
                namen += [(".".join(filter(None, [n.module, a.name])), n.level) for a in n.names]
            else:
                continue
            for name, level in namen:
                ziel = modul_pfad(root, name, rel, level)
                if ziel is not None:
                    offen.append(ziel)
    return gesehen


def sha_stand(root, dateien):
    return {f: hashlib.sha256((root / f).read_bytes()).hexdigest()
            if (root / f).is_file() else None for f in sorted(dateien)}


def graph_ziehen(root, datei):
    text = lesen(root / datei)
    ast_kanten, luecken = graph_ast(text, datei)
    bauzeile = next(n.lineno for n in ast.parse(text).body
                   if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "build_graph")
    geschuetzt = quellmenge(root, datei)
    runtime = wurzeln.runtime_pfad(root)
    db = (runtime / CHECKPOINT_DB).relative_to(root).as_posix()
    geschuetzt.update(db + s for s in ("", "-wal", "-shm"))
    vorher = sha_stand(root, geschuetzt)
    runtime.mkdir(parents=True, exist_ok=True)
    wegwerf = runtime / ("codebild_checkpoint_" + uuid.uuid4().hex + ".sqlite")
    name = "_codebild_graph_" + uuid.uuid4().hex
    alte_pfade = sys.path[:]
    app = None
    fehler = None
    export = None
    try:
        sys.path[:0] = [str(root / Path(datei).parent), str(root / "scripts"), str(root)]
        spec = importlib.util.spec_from_file_location(name, root / datei)
        if spec is None or spec.loader is None:
            raise ZiehFehler("Modul nicht ladbar: " + datei)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        # Fremd-Modulköpfe dürfen den Drei-Pfade-stdout-Vertrag nicht brechen.
        with redirect_stdout(sys.stderr):
            spec.loader.exec_module(mod)
            app = mod.build_graph(checkpoint_db=str(wegwerf))
            export = app.get_graph()
    except (Exception, SystemExit) as exc:  # Ausführbare Fremdquellen-Grenze, auch Import-Abbruch.
        fehler = "Graph-Import/Export fehlgeschlagen; erwartet build_graph(checkpoint_db=...): " + str(exc)
    finally:
        sys.path[:] = alte_pfade
        sys.modules.pop(name, None)
        try:
            if app is not None:
                saver = getattr(app, "checkpointer", None)
                conn = getattr(saver, "conn", None)
                if conn is not None:
                    conn.close()
        except Exception as exc:  # Fremdverbindung: Aufräumen und SHA-Prüfung laufen trotzdem.
            fehler = (fehler + "; " if fehler else "") + "Checkpoint nicht geschlossen: " + str(exc)
        for suffix in ("", "-wal", "-shm", "-journal"):
            wegwerf.with_name(wegwerf.name + suffix).unlink(missing_ok=True)
        nachher = sha_stand(root, geschuetzt)
    geaendert = [p for p in vorher if vorher[p] != nachher[p]]
    if geaendert:
        raise ZiehFehler("SHA-256-Nebenwirkungs-Prüfung abweichend: " + ", ".join(geaendert))
    if fehler is not None:
        raise ZiehFehler(fehler)
    beleg = defaultdict(list)
    for e in ast_kanten:
        beleg[(e["von"], e["nach"], e["art"] == "bedingt")].append(e)
    kanten = []
    for e in export.edges:
        key = (e.source, e.target, e.conditional)
        if len(beleg[key]) == 1:
            kanten.append(beleg[key].pop())
        else:
            luecken.append({"datei": datei, "zeile": bauzeile,
                            "grund": "Gegenprobe: Export-Kante ohne eindeutigen AST-Beleg",
                            "fundstelle_art": "Suchbereich build_graph, keine Kantenfundstelle",
                            "von": e.source, "nach": e.target})
    for gruppe in beleg.values():
        for e in gruppe:
            luecken.append({"datei": datei, "zeile": e["zeile"],
                            "grund": "Gegenprobe: AST-Kante ohne Export-Gegenstück",
                            "von": e["von"], "nach": e["nach"]})
    versionen = {p: importlib.metadata.version(p) for p in
                 ("langgraph", "langchain-core", "langgraph-checkpoint-sqlite")}
    return dict(linien=kanten, luecken=luecken, boxen=[], versionen=versionen,
                export_kanten=len(export.edges), sha256_vorher=vorher, sha256_nachher=nachher)


def wege_rechnen(kanten, von, nach, ohne):
    nachbarn = defaultdict(list)
    for e in kanten:
        if e["von"] != ohne and e["nach"] != ohne:
            if e["nach"] not in nachbarn[e["von"]]:
                nachbarn[e["von"]].append(e["nach"])
    ergebnis = []
    offen = [[von]] if von != ohne else []
    while offen:
        pfad = offen.pop()
        if pfad[-1] == nach:
            ergebnis.append(pfad)
            # L1 auch beim Ausschnitt: keine unbegrenzte Pfad-Textproduktion.
            if sum(len(" → ".join(p)) for p in ergebnis) > MAX_ZEICHEN:
                raise ZiehFehler("Wege über L1 (50.000 Zeichen): Fokus enger")
        else:
            offen.extend(pfad + [z] for z in nachbarn[pfad[-1]] if z not in pfad)
    return ergebnis


PROZESS_AUFRUFE = {
    "subprocess": ("run", "Popen", "call", "check_call", "check_output", "getoutput", "getstatusoutput"),
    "os": ("startfile", "system", "popen", "spawnl", "spawnle", "spawnlp", "spawnlpe", "spawnv", "spawnve",
           "spawnvp", "spawnvpe", "execl", "execle", "execlp", "execlpe", "execv", "execve", "execvp", "execvpe",
           "posix_spawn", "posix_spawnp"),
    "webbrowser": ("open", "open_new", "open_new_tab"),
    "asyncio": ("create_subprocess_exec", "create_subprocess_shell"),
    "pty": ("spawn",),
}
AUSSEN_AUFRUFE = {"urllib.request": ("urlopen",), "socket": ("create_connection",)}


class Bereich:
    """Ein Python-Gültigkeitsbereich mit allen Bindungen seiner Namen."""

    def __init__(self, art, eltern=None):
        self.art, self.eltern = art, eltern
        self.namen = defaultdict(list)
        self.global_namen, self.nonlocal_namen = set(), set()

    def modul(self):
        b = self
        while b.eltern is not None:
            b = b.eltern
        return b

    def binden(self, name, bindung):
        if name in self.global_namen:
            self.modul().namen[name].append(bindung)
        elif name in self.nonlocal_namen:
            # Welche Ebene gemeint ist, zählt nicht: jede mögliche gilt als neu gebunden.
            b = self.eltern
            while b is not None:
                if b.art == "funktion":
                    b.namen[name].append(bindung)
                b = b.eltern
        else:
            self.namen[name].append(bindung)

    def sichtbar(self, name):
        """Von innen nach außen; einen Klassenrumpf sieht nur er selbst."""
        b = self
        while b is not None:
            if name in b.global_namen:
                b = b.modul()
            if b is self or b.art != "klasse":
                yield b
            b = b.eltern


class BereichsGang(ast.NodeVisitor):
    """Besucht jeden Knoten in dem Bereich, in dem Python ihn auswertet."""

    def __init__(self, modul, bereiche):
        self.bereich, self.bereiche = modul, bereiche

    def innen(self, n, art, teile):
        alt = self.bereich
        self.bereich = self.bereiche.setdefault(id(n), Bereich(art, alt))
        for t in teile:
            self.visit(t)
        self.bereich = alt

    def funktion_gehen(self, n, rumpf):
        a = n.args
        parameter = [*a.posonlyargs, *a.args, *a.kwonlyargs, *(p for p in (a.vararg, a.kwarg) if p is not None)]
        kopf = [*getattr(n, "decorator_list", []), *a.defaults, *(d for d in a.kw_defaults if d is not None),
                *(p.annotation for p in parameter if p.annotation is not None)]
        if getattr(n, "returns", None) is not None:
            kopf.append(n.returns)
        for t in kopf:
            self.visit(t)
        self.innen(n, "funktion", [*getattr(n, "type_params", []), *parameter, *rumpf])

    def visit_FunctionDef(self, n):
        self.funktion_gehen(n, n.body)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, n):
        self.funktion_gehen(n, [n.body])

    def visit_arg(self, n):
        pass  # Annotation gehört zum Kopf, der äußere Bereich wertet sie aus.

    def visit_ClassDef(self, n):
        for t in [*n.decorator_list, *n.bases, *n.keywords]:
            self.visit(t)
        self.innen(n, "klasse", [*getattr(n, "type_params", []), *n.body])

    def visit_ListComp(self, n):
        # Nur die erste Quelle läuft außen; Schleifennamen bleiben im eigenen Bereich.
        erste, *rest = n.generators
        self.visit(erste.iter)
        teile = [erste.target, *erste.ifs]
        for g in rest:
            teile += [g.target, g.iter, *g.ifs]
        teile += [n.key, n.value] if isinstance(n, ast.DictComp) else [n.elt]
        self.innen(n, "comp", teile)

    visit_SetComp = visit_DictComp = visit_GeneratorExp = visit_ListComp


def import_bindungen(root, datei, n):
    """Was eine Import-Anweisung bindet; `kette` ist der gebundene Attributpfad."""
    ergebnis = []
    for a in n.names:
        if a.name == "*":
            continue
        if isinstance(n, ast.Import):
            ziel = modul_pfad(root, a.name, datei)
            name = a.asname if a.asname else a.name.split(".")[0]
            kette = [name] if a.asname else a.name.split(".")
            schluessel = ("modul", ziel or a.name) if a.asname else ("paket", name)
            ergebnis.append((name, dict(art="import", modul=a.name, ziel=ziel, symbol=None, kette=kette,
                                        schluessel=schluessel, zeile=n.lineno)))
            continue
        modul = "." * n.level + (n.module or "")
        name = a.asname if a.asname else a.name
        ziel = modul_pfad(root, ".".join(filter(None, [n.module, a.name])), datei, n.level)
        ist_modul = ziel is not None
        if ziel is None and n.module is not None:
            ziel = modul_pfad(root, n.module, datei, n.level)
        ergebnis.append((name, dict(art="import", modul=modul, ziel=ziel, symbol=None if ist_modul else a.name,
                                    kette=[name], zeile=n.lineno,
                                    schluessel=("modul", ziel) if ist_modul else ("symbol", modul, a.name))))
    return ergebnis


class Binder(BereichsGang):
    """Erster Durchgang: alle Bindungen, unabhängig von ihrer Reihenfolge im Text."""

    def __init__(self, modul, bereiche, root, datei):
        super().__init__(modul, bereiche)
        self.root, self.datei, self.orte = root, datei, {}

    def anders(self, name, n):
        self.bereich.binden(name, dict(art="anders", zeile=n.lineno))

    def visit_Call(self, n):
        self.orte[id(n)] = self.bereich
        self.generic_visit(n)

    def visit_Name(self, n):
        if isinstance(n.ctx, (ast.Store, ast.Del)):
            self.anders(n.id, n)

    def visit_NamedExpr(self, n):
        ziel = self.bereich
        while ziel.art == "comp":
            ziel = ziel.eltern
        ziel.binden(n.target.id, dict(art="anders", zeile=n.lineno))
        self.visit(n.value)

    def visit_arg(self, n):
        self.anders(n.arg, n)

    def visit_FunctionDef(self, n):
        self.bereich.binden(n.name, dict(art="def", zeile=n.lineno))
        super().visit_FunctionDef(n)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, n):
        self.anders(n.name, n)
        super().visit_ClassDef(n)

    def visit_ExceptHandler(self, n):
        if n.name:
            self.anders(n.name, n)
        self.generic_visit(n)

    def visit_MatchAs(self, n):
        if n.name:
            self.anders(n.name, n)
        self.generic_visit(n)

    visit_MatchStar = visit_MatchAs

    def visit_MatchMapping(self, n):
        if n.rest:
            self.anders(n.rest, n)
        self.generic_visit(n)

    def visit_TypeVar(self, n):
        self.anders(n.name, n)

    visit_ParamSpec = visit_TypeVarTuple = visit_TypeVar

    def visit_Global(self, n):
        self.bereich.global_namen.update(n.names)

    def visit_Nonlocal(self, n):
        self.bereich.nonlocal_namen.update(n.names)

    def visit_Import(self, n):
        for name, bindung in import_bindungen(self.root, self.datei, n):
            self.bereich.binden(name, bindung)
        if any(a.name == "*" for a in n.names):
            self.bereich.namen["*"].append(dict(art="anders", zeile=n.lineno))

    visit_ImportFrom = visit_Import


def deutung(name, bereich, wrapper):
    """Was der Name am Aufrufort sicher bedeutet: frei, import, wrapper oder neu.

    Eine Bindung gilt im ganzen Bereich, die Textreihenfolge entscheidet nichts.
    """
    sichtbar = list(bereich.sichtbar(name))
    alle = [b for s in sichtbar for b in s.namen.get(name, [])]
    if not any(b["art"] == "import" or (b["art"] == "def" and name in wrapper) for b in alle):
        return "frei", []
    ort = next(s for s in sichtbar if name in s.namen)
    bindungen = ort.namen[name]
    im_modul = ort.eltern is None
    if im_modul and "*" in ort.namen:
        return "neu", [*alle, *ort.namen["*"]]
    if all(b["art"] == "import" for b in bindungen) and len({b["schluessel"] for b in bindungen}) == 1:
        return "import", bindungen
    if im_modul and name in wrapper and len(bindungen) == 1 and bindungen[0]["art"] == "def":
        return "wrapper", bindungen
    return "neu", alle


def attribut_kette(f):
    """`a.b.f` als Namenliste; alles Berechnete ist keine Kette."""
    teile = []
    while isinstance(f, ast.Attribute):
        teile.insert(0, f.attr)
        f = f.value
    return [f.id, *teile] if isinstance(f, ast.Name) else None


def modul_treffer(kette, bindungen):
    """Passende Bindung und gerufener Name, sonst None.

    Ein Modul trägt genau ein Attribut, ein importiertes Symbol den direkten
    Aufruf oder ein Attribut (dann ohne eigenen Namen: Popen.run ist nicht run).
    `import a.b` belegt a.b.f, nicht a.g.
    """
    passend = [b for b in bindungen if kette[:len(b["kette"])] == b["kette"]]
    if not passend:
        return None
    bindung = max(passend, key=lambda b: len(b["kette"]))
    rest = kette[len(bindung["kette"]):]
    if len(rest) > 1 or (bindung["symbol"] is None and not rest):
        return None
    if bindung["symbol"] is None:
        return bindung, rest[0]
    return bindung, None if rest else bindung["symbol"]


def prozess_treffer(treffer):
    return treffer is not None and treffer[1] in PROZESS_AUFRUFE.get(treffer[0]["modul"], ())


def aussen_treffer(treffer):
    return treffer is not None and treffer[1] in AUSSEN_AUFRUFE.get(treffer[0]["modul"], ())


def fokus_datei(root, datei):
    """Imports, exakt gebundene Modulaufrufe, lokale Wrapper, Prozessziele.

    Keine Datenfluss-Heuristik: cmd/skript/wm aus einem fremden Scope bleiben
    Lücken. Ein literales Programm vor *args belegt nur dieses Programm. Ein
    Name, der im eigenen oder umschließenden Bereich anders gebunden ist,
    ergibt keine Linie, sondern die Lücke „Name neu gebunden“.
    """
    tree = ast.parse(lesen(root / datei), filename=datei)
    kanten, luecken, nachbarn = [], [], set()
    aliases = {a.asname for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
               for a in n.names if a.asname is not None}
    modul, bereiche = Bereich("modul"), {}
    binder = Binder(modul, bereiche, root, datei)
    binder.visit(tree)
    # Zwischenglieder und Aufrufnamen sind keine zusätzlichen Referenzen.
    zwischenglieder = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    zwischenglieder.update(id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call))

    def ruft_prozess(c):
        kette = attribut_kette(c.func)
        if kette is None:
            return False
        art, bindungen = deutung(kette[0], binder.orte[id(c)], ())
        return art == "import" and prozess_treffer(modul_treffer(kette, bindungen))

    # Nur echte Prozess-Wrapper, nicht jede interne Hilfsfunktion als Baustein.
    lokale = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
              and any(isinstance(c, ast.Call) and ruft_prozess(c) for c in ast.walk(n))}

    class Zieher(BereichsGang):
        funktion = "<modul>"

        def visit_FunctionDef(self, n):
            alt, self.funktion = self.funktion, n.name
            super().visit_FunctionDef(n)
            self.funktion = alt

        visit_AsyncFunctionDef = visit_FunctionDef

        def visit_Import(self, n):
            if any(a.name == "*" for a in n.names):
                luecken.append(luecke(datei, n, "Stern-Import nicht auflösbar"))
            for _, bindung in import_bindungen(root, datei, n):
                if bindung["ziel"] is not None:
                    kanten.append(linie(datei, bindung["ziel"], datei, n, self.funktion, typ="import"))
                    nachbarn.add(bindung["ziel"])

        visit_ImportFrom = visit_Import

        def referenz(self, n):
            if id(n) in zwischenglieder or not isinstance(n.ctx, ast.Load):
                return
            kette = attribut_kette(n)
            if kette is None:
                return
            art, bindungen = deutung(kette[0], self.bereich, ())
            treffer = modul_treffer(kette, [b for b in bindungen if b["art"] == "import"])
            if not (prozess_treffer(treffer) or aussen_treffer(treffer)):
                return
            if art == "neu":
                orte = ", ".join(":" + str(z) for z in sorted({b["zeile"] for b in bindungen}))
                grund = "Name neu gebunden: %s (Bindungen %s)" % (kette[0], orte)
            else:
                grund = "Name ohne Aufruf, Ziel nicht gezogen: %s.%s" % (treffer[0]["modul"], treffer[1])
            luecken.append(luecke(datei, n, grund))

        def visit_Name(self, n):
            self.referenz(n)

        def visit_Attribute(self, n):
            self.referenz(n)
            self.generic_visit(n)

        def visit_Call(self, n):
            f = n.func
            name = ast.unparse(f)
            if isinstance(f, (ast.Call, ast.Subscript)):
                luecken.append(luecke(datei, n, "Dynamisch bestimmter Aufruf nicht auflösbar"))
            kette = attribut_kette(f)
            art, bindungen = deutung(kette[0], self.bereich, lokale) if kette else ("frei", [])
            prozess = False
            if art == "neu":
                orte = ", ".join(":" + str(z) for z in sorted({b["zeile"] for b in bindungen}))
                luecken.append(luecke(datei, n, "Name neu gebunden: %s (Bindungen %s)" % (kette[0], orte)))
            elif art == "wrapper" and len(kette) == 1:
                kanten.append(linie(datei, datei + "::" + kette[0], datei, n, self.funktion, typ="wrapper"))
            elif art == "import":
                treffer = modul_treffer(kette, bindungen)
                prozess = prozess_treffer(treffer) and treffer[0]["modul"] == "subprocess"
                if treffer is None:
                    if any(b["ziel"] is not None or b["modul"] == "subprocess" for b in bindungen):
                        luecken.append(luecke(datei, n, "Aufruf passt nicht zum Modul: " + name))
                elif (prozess_treffer(treffer) and not prozess) or aussen_treffer(treffer):
                    art_text = "Prozess-Start" if prozess_treffer(treffer) else "Außenaufruf"
                    luecken.append(luecke(datei, n, "%s ohne gezogenes Ziel: %s.%s"
                                          % (art_text, treffer[0]["modul"], treffer[1])))
                elif treffer[0]["ziel"] is not None:
                    kanten.append(linie(datei, treffer[0]["ziel"], datei, n, self.funktion, typ="modulaufruf"))
                    nachbarn.add(treffer[0]["ziel"])
            elif art == "frei" and isinstance(f, ast.Attribute) and kette and kette[0] in aliases:
                # Kein geratenes wm -> welle_merge; auch keine Objektmethoden-Kanten.
                luecken.append(luecke(datei, n, "Alias/Scope nicht statisch gebunden: " + name))
            if prozess:
                arg = n.args[0] if n.args else next((k.value for k in n.keywords if k.arg == "args"), None)
                ziel = None
                if isinstance(arg, (ast.List, ast.Tuple)) and arg.elts:
                    first = arg.elts[0]
                    if isinstance(first, ast.Constant) and isinstance(first.value, str):
                        ziel = "werkzeug:" + first.value
                        # Nur ein wörtliches Skript oder -m Modul ist ein belegtes Ziel.
                        if first.value in ("python", "python3", "python.exe") and len(arg.elts) > 1:
                            second = arg.elts[1]
                            if isinstance(second, ast.Constant) and isinstance(second.value, str):
                                if second.value.endswith(".py"):
                                    ziel = second.value
                        if any(not isinstance(x, ast.Constant) for x in arg.elts):
                            luecken.append(luecke(datei, n, "subprocess-Argumente dynamisch; nur Programm belegt"))
                if ziel is None:
                    luecken.append(luecke(datei, n, "Dynamischer subprocess-Aufruf: Ziel nicht auflösbar"))
                else:
                    kanten.append(linie(datei, ziel, datei, n, self.funktion, typ="subprocess"))
            if name in ("__import__", "importlib.import_module"):
                luecken.append(luecke(datei, n, "Dynamischer Import nicht aufgelöst"))
            self.generic_visit(n)

    Zieher(modul, bereiche).visit(tree)
    return kanten, luecken, nachbarn


def fokus_ziehen(root, datei, tiefe):
    zuordnung = json.loads(lesen(Path(__file__).with_name("code_bild_zuordnung.json")))
    kanten, luecken = [], []
    offen, gesehen = [(datei, 0)], set()
    while offen:
        rel, stufe = offen.pop(0)
        if rel in gesehen or stufe >= tiefe:
            continue
        gesehen.add(rel)
        e, l, nachbarn = fokus_datei(root, rel)
        kanten.extend(e)
        luecken.extend(l)
        if len(kanten) > MAX_KANTEN:
            raise ZiehFehler("Über L1 (500 Kanten): Fokus enger")
        offen.extend((n, stufe + 1) for n in sorted(nachbarn))
    namen = {datei} | {e[k] for e in kanten for k in ("von", "nach")}
    boxen = []
    for n in sorted(namen):
        rel = n.split("::")[0]
        label = zuordnung[rel] if rel in zuordnung else n
        if "::" in n and rel in zuordnung:
            label += " :: " + n.split("::", 1)[1]
        boxen.append(dict(id=n, name=label,
                          zuordnung="hand" if rel in zuordnung else "nicht zugeordnet"))
    return dict(linien=kanten, luecken=luecken, boxen=boxen)


def aktivitaet_ziehen(text, datei, funktion=None):
    """Quellnahe Aktivität: Syntax-Kanten, kein behaupteter Laufnachweis.

    try/except-Dispatch und dynamische Aufrufe bleiben Lücken. Kontrollkanten
    tragen die Zeile des auslösenden AST-Konstrukts, nie eine Modell-Lesung.
    """
    tree = ast.parse(text, filename=datei)
    if funktion is None:
        # Getrennte Funktionskörper, nie eine erfundene Ausführungskette.
        result = dict(linien=[], boxen=[], luecken=[], rauten=0,
                      hinweis="Getrennte Funktionsaktivitäten, keine Aufruf-/Laufreihenfolge")
        funktionen = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        for i, fn in enumerate(funktionen):
            part = aktivitaet_ziehen(text, datei, fn.name)
            prefix = "f" + str(i) + "_"
            for b in part["boxen"]:
                b["id"] = prefix + b["id"]
                b["name"] = fn.name + " · " + b["name"]
            for e in part["linien"]:
                e["von"], e["nach"] = prefix + e["von"], prefix + e["nach"]
            for key in ("linien", "boxen", "luecken"):
                result[key].extend(part[key])
            result["rauten"] += part["rauten"]
        if not funktionen:
            raise ZiehFehler("Keine Funktionsaktivität im Skript; --funktion wählen")
        result["luecken"].append({"datei": datei, "zeile": 1,
                                  "grund": "Skriptübersicht: Modulkopf und Klassenkörper nicht als Lauf aufgelöst"})
        return result
    if funktion is not None:
        kandidaten = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                      and n.name == funktion]
        if len(kandidaten) != 1:
            raise ZiehFehler("Funktion fehlt oder ist mehrdeutig: " + funktion)
        scope = kandidaten[0]
    else:
        scope = tree
    kanten, boxen, luecken = [], [], []
    fun = funktion if funktion is not None else "<skript>"
    geschuetzte_enden = set()
    for t in ast.walk(scope):
        if isinstance(t, (ast.Try, ast.TryStar)):
            for teil in [*t.body, *t.orelse, *t.handlers]:
                for n in ast.walk(teil):
                    if isinstance(n, ast.Raise) or (t.finalbody and isinstance(n, ast.Return)):
                        geschuetzte_enden.add(id(n))

    def box(label, n, raute=False):
        key = "a" + str(len(boxen))
        boxen.append(dict(id=key, name=label + " :" + str(n.lineno), zuordnung="code",
                          zeile=n.lineno, datei=datei, raute=raute))
        return key

    def verbindung(a, b, n, label=""):
        e = linie(a, b, datei, n, fun, label=label)
        kanten.append(e)

    anker = scope if hasattr(scope, "lineno") else (tree.body[0] if tree.body else ast.Constant(value=None, lineno=1))
    start = box("Start", anker)
    ende = box("Ende", anker)

    def block(nodes, eingang):
        letzte = eingang
        for n in nodes:
            if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
                continue  # Docstrings sind keine Aktionen.
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                # Definition ist kein Aufruf: nicht mit ihrem Rumpf verbinden.
                key = box("Definition " + n.name, n)
                for p in letzte:
                    verbindung(p, key, n)
                letzte = [key]
                continue
            if isinstance(n, ast.Match):
                luecken.append(luecke(datei, n, "match-Zweig-Text nicht dargestellt"))
                continue
            if isinstance(n, (ast.Break, ast.Continue)):
                luecken.append(luecke(datei, n, "Schleifensprung nicht dargestellt"))
                letzte = []
                continue
            verzweigung = isinstance(n, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.TryStar))
            label = type(n).__name__.lower()
            # Nur Kontrollausdruck, keine String-/Nachrichtentexte aus Aktionen.
            key = box(label, n, verzweigung)
            for p in letzte:
                verbindung(p, key, n)
            if isinstance(n, ast.If):
                ja = box("ja", n)
                verbindung(key, ja, n, "ja")
                yes = block(n.body, [ja])
                if n.orelse:
                    # else hat keinen AST-Knoten; seine echte Token-Zeile lesen.
                    zeile = n.orelse[0].lineno
                    if not isinstance(n.orelse[0], ast.If):
                        for i in range(n.body[-1].end_lineno, zeile):
                            if text.splitlines()[i - 1].strip().startswith("else:"):
                                zeile = i
                                break
                    if isinstance(n.orelse[0], ast.If):
                        no = block(n.orelse, [key])
                    else:
                        other = ast.Constant(value=None, lineno=zeile)
                        nein = box("else", other, True)
                        verbindung(key, nein, other, "nein")
                        no = block(n.orelse, [nein])
                else:
                    no = [key]
                letzte = yes + no
            elif isinstance(n, (ast.For, ast.AsyncFor, ast.While)):
                for p in block(n.body, [key]):
                    verbindung(p, key, n, "nächste Iteration")
                letzte = block(n.orelse, [key]) if n.orelse else [key]
            elif isinstance(n, (ast.Try, ast.TryStar)):
                normal = block(n.body, [key])
                if n.orelse:
                    normal = block(n.orelse, normal)
                # Handler-Einstieg ist syntaktisch belegt, die auslösende Aktion nicht.
                for h in n.handlers:
                    handler = box("except", h, True)
                    verbindung(key, handler, h, "Ausnahme: nicht geprüft")
                    normal += block(h.body, [handler])
                luecken.append(luecke(datei, n, "try: auslösende Ausnahme und finally bei return/raise nicht aufgelöst"))
                letzte = block(n.finalbody, normal) if n.finalbody else normal
            elif isinstance(n, (ast.Return, ast.Raise)):
                if id(n) in geschuetzte_enden:
                    luecken.append(luecke(datei, n, "Terminaler Sprung über try/finally nicht aufgelöst"))
                else:
                    verbindung(key, ende, n)
                letzte = []
            elif isinstance(n, (ast.With, ast.AsyncWith)):
                letzte = block(n.body, [key])
            else:
                letzte = [key]
            for c in ast.walk(n):
                if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) and c.func.attr in ("run", "Popen"):
                    if not c.args or not isinstance(c.args[0], (ast.List, ast.Tuple, ast.Constant)):
                        luecken.append(luecke(datei, c, "Dynamischer Aufruf nicht dargestellt"))
        return letzte

    for p in block(scope.body, [start]):
        verbindung(p, ende, anker)
    # Gleiche Fundlücke kann beim Besuch geschachtelter Konstrukte auftreten.
    luecken = [dict(t) for t in dict.fromkeys(tuple(l.items()) for l in luecken)]
    return dict(linien=kanten, boxen=boxen, luecken=luecken,
                rauten=sum(b["raute"] for b in boxen),
                hinweis="Syntax-Kontrollfluss; Bedingungen und Ausnahmen nicht ausgeführt")


def diff_ziehen(root, alt, neu, datei):
    def stand(ref):
        if ref is None:
            return lesen(root / datei), "Arbeitsstand (Basis " + git(root, "rev-parse", "HEAD") + ")"
        sha = git(root, "rev-parse", "--verify", ref + "^{commit}")
        return git(root, "show", sha + ":" + datei), sha

    at, ac = stand(alt)
    nt, nc = stand(neu)
    a, al = graph_ast(at, datei)
    n, nl = graph_ast(nt, datei)
    def key(e):
        return e["von"], e["nach"], e["art"]
    az, nz = Counter(map(key, a)), Counter(map(key, n))
    kanten = []
    for e in a:
        if nz[key(e)]:
            nz[key(e)] -= 1
        else:
            kanten.append(dict(e, commit=ac, status="entfallen"))
    for e in n:
        status = "unverändert" if az[key(e)] else "neu"
        if az[key(e)]:
            az[key(e)] -= 1
        kanten.append(dict(e, commit=nc, status=status))
    return dict(linien=kanten, boxen=[],
                luecken=[*al, *nl, {"datei": datei, "zeile": 1, "grund": "Bedingung nicht verglichen"}],
                alt_commit=ac, neu_commit=nc,
                knoten_neu=sorted({e[k] for e in n for k in ("von", "nach")} - {e[k] for e in a for k in ("von", "nach")}),
                knoten_entfallen=sorted({e[k] for e in a for k in ("von", "nach")} - {e[k] for e in n for k in ("von", "nach")}),
                aenderungen=dict(Counter(e["status"] for e in kanten)))


def skript_modul(name):
    """Geschwister-Skript wie ticket_sitzung: eine Modul-Identität, auch im Test."""
    ordner = str(Path(__file__).resolve().parent)
    if ordner not in sys.path:
        sys.path.insert(0, ordner)
    return importlib.import_module(name)


def plan_rel_nach_name(root, name):
    """Repo-relativer Pfad des Plans `name` in der Vorhaben-Tiefe <bereich>/<nr>-<name>/, nach
    `papier_pfade` (kein eigenes Pfad-Muster). None, wenn es ihn dort nicht gibt."""
    pp = skript_modul("papier_pfade")
    for muster in pp.papier_globs(pp.VORHABEN_ROOT):
        if "[0-9]" not in muster:
            continue
        for pfad in sorted(Path(root).glob(muster.rsplit("/", 1)[0] + "/" + name)):
            rel = pfad.relative_to(root).as_posix()
            if pfad.is_file() and pp.vorhaben_ordner(rel) is not None:
                return rel
    return None


def zeit_utc(text):
    gelesen = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    return (gelesen if gelesen.tzinfo else gelesen.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def iso(zeit):
    return zeit.isoformat(timespec="microseconds").replace("+00:00", "Z")


def uhr(zeit):
    return str(zeit)[11:19] if zeit else "Zeit fehlt in Quelle"


def uuid6_zeit(kennung):
    """Zeit der UUIDv6: 60 Bit in 100-ns-Einheiten seit 1582-10-15 (Messung: 0 s zu `ts`)."""
    u = uuid.UUID(kennung)
    if u.version != 6:
        raise ZiehFehler("checkpoint_id ist keine UUIDv6: " + kennung)
    h = u.hex
    einheiten = int(h[:12], 16) << 12 | int(h[13:16], 16)
    return datetime(1582, 10, 15, tzinfo=timezone.utc) + timedelta(microseconds=einheiten // 10)


HERKUNFT_FEHLT = "Herkunft des ersten Schritts fehlt in Quelle"


def lauf_linie(von, nach, datei, zeile, anzeige, **extra):
    return dict(von=von, nach=nach, art="fest", herkunft="lauf", datei=datei, zeile=zeile,
                funktion=None, anzeige=anzeige, **extra)


def checkpoints_lesen(kopie, thread):
    """Nur Schritt, Herkunft, Kennung, versions_seen, Kanalnamen; channel_values bleibt ungenutzt."""
    from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
    serde = JsonPlusSerializer()
    with closing(sqlite3.connect(kopie.as_uri() + "?mode=ro", uri=True)) as conn:
        roh = conn.execute(
            "SELECT checkpoint_id, parent_checkpoint_id, type, checkpoint, metadata FROM checkpoints"
            " WHERE thread_id=? AND checkpoint_ns='' ORDER BY checkpoint_id", (thread,)).fetchall()
        schreib = conn.execute(
            "SELECT DISTINCT checkpoint_id, channel FROM writes WHERE thread_id=? AND checkpoint_ns=''"
            " AND (channel LIKE 'branch:to:%' OR channel IN ('__interrupt__', '__resume__'))",
            (thread,)).fetchall()
        unter = conn.execute("SELECT COUNT(*) FROM checkpoints WHERE thread_id=? AND checkpoint_ns!=''",
                             (thread,)).fetchone()[0]
    gesehen, zeilen = {}, []
    for cid, eltern, typ, blob, meta in roh:
        try:
            cp = serde.loads_typed((typ, blob))
            stand, kanaele = cp["versions_seen"], cp["channel_versions"]
        except Exception as exc:  # Fremdformat; die Meldung darf keinen Zustandswert tragen.
            raise ZiehFehler("Checkpoint-Blob nicht lesbar: %s (%s)" % (cid, type(exc).__name__)) from None
        gesehen[cid] = stand
        alt = gesehen.get(eltern, {})
        m = json.loads(meta)
        zeilen.append(dict(cid=cid, eltern=eltern, schritt=m["step"], source=m["source"], zeit=uuid6_zeit(cid),
                           start=m["source"] == "input" and "__start__" in kanaele,
                           knoten=sorted(k for k, v in stand.items()
                                         if k not in ("__input__", "__start__", "__interrupt__")
                                         and alt.get(k) != v)))
    return zeilen, schreib, unter


def checkpoints_kopiert_lesen(root, db, thread):
    """Quelle nie per SQLite geöffnet: erst -wal, dann Hauptdatei kopieren, SHA-256 davor und danach."""
    quellen = [str(db) + s for s in ("", "-wal", "-shm")]
    vorher = sha_stand(root, quellen)
    ordner = wurzeln.runtime_pfad(root, "codebild_lauf_" + uuid.uuid4().hex)
    ordner.mkdir(parents=True)
    try:
        if Path(quellen[1]).is_file():
            shutil.copyfile(quellen[1], ordner / "kopie.sqlite-wal")
        shutil.copyfile(db, ordner / "kopie.sqlite")
        nachher = sha_stand(root, quellen)
        geaendert = [p for p in vorher if vorher[p] != nachher[p]]
        if geaendert:
            raise ZiehFehler("SHA-256 der Quelle während der Kopie abweichend: " + ", ".join(geaendert))
        return (*checkpoints_lesen(ordner / "kopie.sqlite", thread), vorher, nachher)
    finally:
        shutil.rmtree(ordner)


def lauf_grenzen(db, thread):
    """Quittungen neben der Datenbank; nur Kennung, Zeiten, Exit, nie Log oder Umgebung."""
    sicher = re.sub(r"[^A-Za-z0-9._-]", "_", thread)
    laeufe = []
    for p in sorted((db.parent / "graph_laeufe").glob(sicher + "__*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        ende = d.get("ende")
        laeufe.append(dict(run_id=d["run_id"], start=d["started_at"],
                           ende=ende["finished_at"] if ende else None,
                           exit_code=ende["exit_code"] if ende else None))
    return sorted(laeufe, key=lambda l: zeit_utc(l["start"]))


def lauf_von(zeit, laeufe):
    for i, l in enumerate(laeufe):
        grenze = l["ende"] if l["ende"] else (laeufe[i + 1]["start"] if i + 1 < len(laeufe) else None)
        if zeit_utc(l["start"]) <= zeit and (grenze is None or zeit <= zeit_utc(grenze)):
            return l["run_id"]
    return None


def aktivierungs_luecken(zeilen, schreib, datei):
    """branch:to:X an Checkpoint i belegt nur die Aktivierung für den nächsten Knoten-Lauf danach.

    Der Abstand gilt nur auf einer linearen Kette (gemessen: Update- und Halt-Fälle von ticket-825
    und Abschnitt Nacharbeit 3 des Berichts). Bei Abzweigungen: Lücke statt Aussage.
    """
    for a, b in zip(zeilen, zeilen[1:]):
        if b["eltern"] != a["cid"]:
            return [dict(datei=datei, zeile="%s@%s" % (b["cid"], b["schritt"]),
                         grund="Aktivierung nicht geprüft: Checkpoints nicht linear")]
    index = {z["cid"]: i for i, z in enumerate(zeilen)}
    ergebnis = []
    for cid, kanal in sorted(schreib):
        if not kanal.startswith("branch:to:") or cid not in index:
            continue
        ziel = kanal[len("branch:to:"):]
        folge = next((z for z in zeilen[index[cid] + 2:] if z["source"] != "update"), None)
        if folge is None or ziel not in folge["knoten"]:
            z = zeilen[index[cid]]
            ergebnis.append(dict(datei=datei, zeile="%s@%s" % (cid, z["schritt"]),
                                 grund="aktiviert, Ausführung nicht belegt: " + ziel))
    return ergebnis


def lauf_aus_checkpoints(db, thread, zeilen, schreib, unter, gewaehlt):
    datei = "checkpoints:" + db.as_posix()
    laeufe = lauf_grenzen(db, thread)
    luecken = aktivierungs_luecken(zeilen, schreib, datei)
    if unter:
        luecken.append(dict(datei=datei, zeile=thread, grund="Unter-Graph-Checkpoints nicht dargestellt: %d" % unter))
    if not laeufe:
        luecken.append(dict(datei=datei, zeile=thread, grund="Lauf-Grenze nicht in Quelle"))
    if gewaehlt and gewaehlt not in {l["run_id"] for l in laeufe}:
        raise ZiehFehler("--lauf braucht eine Quittung, die die Kennung kennt: " + gewaehlt)
    kanaele = defaultdict(set)
    for cid, kanal in schreib:
        kanaele[cid].add(kanal)
    linien, notizen, halte, durchlauf = [], [], [], Counter()
    updates = 0
    nach_cid, erstes_kind = {z["cid"]: z for z in zeilen}, {}
    for z in zeilen:
        erstes_kind.setdefault(z["eltern"], z)

    def herkunft(z):
        """Nächster Knoten die Eltern-Kette hoch, nie die Nachbarzeile; `sorted` ordnet nur die Ausgabe."""
        e = nach_cid.get(z["eltern"])
        while e is not None:
            stelle = "%s@%s" % (e["cid"], e["schritt"])
            if e["start"]:
                return ["__start__"], e["schritt"], stelle
            if e["source"] != "update" and e["knoten"]:
                return e["knoten"], e["schritt"], stelle
            e = nach_cid.get(e["eltern"])
        return [], None, None

    def notiz_ort(z):
        knoten = z["knoten"] if z["source"] != "update" and z["knoten"] else herkunft(z)[0]
        return knoten[0] if knoten else None

    def reihenfolge_luecke(schritt, knoten, stelle):
        luecken.append(dict(datei=datei, zeile=stelle, grund="Reihenfolge in Schritt %s nicht belegt: %s"
                            % (schritt, ", ".join(knoten))))

    for z in zeilen:
        stelle = "%s@%s" % (z["cid"], z["schritt"])
        run = lauf_von(z["zeit"], laeufe) if laeufe else None
        drin = not gewaehlt or run == gewaehlt
        if laeufe and run is None:
            luecken.append(dict(datei=datei, zeile=stelle, grund="Schritt außerhalb jeder Lauf-Grenze"))
        if not drin:
            continue
        if z["source"] == "update":
            updates += 1
            notizen.append(dict(nach=len(linien), ueber=notiz_ort(z), datei=datei, zeile=stelle,
                                text="Update ohne Knoten · Schritt %s · %s" % (z["schritt"], uhr(iso(z["zeit"])))))
        elif z["knoten"]:
            vorher, vorher_schritt, beleg = herkunft(z)
            if len(z["knoten"]) > 1:
                reihenfolge_luecke(z["schritt"], z["knoten"], stelle)
            if not vorher:
                luecken.append(dict(datei=datei, zeile=stelle, grund=HERKUNFT_FEHLT))
            elif len(vorher) > 1:
                reihenfolge_luecke(vorher_schritt, vorher, stelle)
            for k in z["knoten"]:
                durchlauf[k] += 1
                zusatz = " · wiederholter Schritt, Durchlauf %d" % durchlauf[k] if durchlauf[k] > 1 else ""
                # Mehrere Vorgänger: die Quelle sagt nicht, welcher aktivierte. Kein geratener Pfeil.
                von = vorher[0] if len(vorher) == 1 else k
                linien.append(lauf_linie(von, k, datei, stelle,
                                         "Schritt %s · %s%s" % (z["schritt"], uhr(iso(z["zeit"])), zusatz),
                                         schritt=z["schritt"], zeit=iso(z["zeit"]), lauf=run,
                                         durchlauf=durchlauf[k]))
                if len(vorher) == 1:
                    linien[-1]["von_beleg"] = beleg
        elif z["source"] != "input" and z["schritt"] > 0:
            luecken.append(dict(datei=datei, zeile=stelle, grund="Schritt ohne Knoten-Beleg in versions_seen"))
        if "__interrupt__" in kanaele[z["cid"]]:
            folge = erstes_kind.get(z["cid"])
            abstand = (folge["zeit"] - z["zeit"]).total_seconds() if folge else None
            halte.append(dict(schritt=z["schritt"], checkpoint_id=z["cid"], abstand_hoechstens_s=abstand))
            notizen.append(dict(nach=len(linien), ueber=notiz_ort(z), datei=datei, zeile=stelle,
                                text="Halt nach Schritt %s" % z["schritt"]))
            if folge:
                luecken.append(dict(datei=datei, zeile=stelle, grund="höchstens %.3f s Abstand am Halt, die Laufzeit des unterbrochenen Knotens steckt darin" % abstand))
            else:
                luecken.append(dict(datei=datei, zeile=stelle, grund="Halt ohne Fortsetzung in Quelle"))
        if "__resume__" in kanaele[z["cid"]]:
            luecken.append(dict(datei=datei, zeile=stelle, grund="Wiederaufnahme: Auslöser nicht in Quelle"))
    if not linien:
        raise ZiehFehler("Kein Lauf-Schritt in der Quelle belegt: " + thread)
    teilnehmer = {e[k] for e in linien for k in ("von", "nach")}
    for n in notizen:
        if n["ueber"] not in teilnehmer:  # Vor dem ersten Knoten oder Vorgänger außerhalb des Schnitts.
            n["ueber"] = linien[0]["nach"]
    return dict(datei=datei, linien=linien, notizen=notizen, luecken=luecken, laeufe=laeufe, halte=halte,
                updates=updates, schritte=len({e["schritt"] for e in linien}), checkpoint_zeilen=len(zeilen))


def lauf_aus_langfuse(thread):
    backend = skript_modul("spuren_backend")
    try:
        beob, trace, abgeschnitten = backend.graph_beobachtungen(thread)
    except backend.SpurenBackendFehler as exc:
        raise ZiehFehler("zweite Quelle nicht erreichbar: " + str(exc)) from None
    datei = "langfuse:trace/" + trace
    beob = sorted(beob, key=lambda b: (zeit_utc(b["start"]), b["id"]))
    knoten = [b for b in beob if b["name"].endswith("_node")]
    if not knoten:
        raise ZiehFehler("Kein Lauf in der zweiten Quelle: " + thread)
    wurzeln = [b for b in beob if b["name"] == "LangGraph"]
    luecken, linien, notizen, halte = [], [], [], []
    wurzel_folge = sorted(wurzeln, key=lambda b: zeit_utc(b["start"]))
    # Zwillings-Wurzeln überlappen; Pause ist nur, was hinter allen früheren Enden beginnt.
    bis, grenzen = None, []
    for b in wurzel_folge:
        if bis is not None and zeit_utc(b["start"]) > bis:
            grenzen.append(zeit_utc(b["start"]))
            pause = (zeit_utc(b["start"]) - bis).total_seconds()
            luecken.append(dict(datei=datei, zeile=b["id"], grund="Pause zwischen LangGraph-Wurzeln: %.3f s, Dauer, keine Arbeit" % pause))
            luecken.append(dict(datei=datei, zeile=b["id"], grund="Wiederaufnahme: Auslöser nicht in Quelle"))
        if b["ende"] is not None and (bis is None or zeit_utc(b["ende"]) > bis):
            bis = zeit_utc(b["ende"])

    def abschnitt(start):
        return sum(zeit_utc(start) >= g for g in grenzen)

    durchlauf, vorher_schritt = Counter(), None
    wurzel = wurzeln[0] if wurzeln and zeit_utc(wurzeln[0]["start"]) <= zeit_utc(knoten[0]["start"]) else None
    # Vorgänger als Gruppe wie bei den Checkpoints: gleicher Schritt im selben Prozess, verschiedene
    # Namen heißt parallel. Die Startzeit ordnet dann nur die Ausgabe und wird nie Kante.
    vorher = ["LangGraph"] if wurzel else []
    vorher_abschnitt = abschnitt(wurzel["start"]) if wurzel else None
    if wurzel is None:
        luecken.append(dict(datei=datei, zeile=knoten[0]["id"], grund=HERKUNFT_FEHLT))
    namen = defaultdict(set)
    for b in knoten:
        if b["schritt"] is not None:
            namen[(b["eltern"], b["schritt"])].add(b["name"])
    anker = {}
    for b in knoten:
        durchlauf[(b["name"], b["typ"])] += 1
        d = durchlauf[(b["name"], b["typ"])]
        zusatz = " · wiederholter Schritt, Durchlauf %d" % d if d > 1 else ""
        gruppe = namen.get((b["eltern"], b["schritt"]), set()) if b["schritt"] is not None else set()
        if len(gruppe) > 1 and (b["eltern"], b["schritt"]) not in anker:
            anker[(b["eltern"], b["schritt"])] = (vorher, vorher_schritt, vorher_abschnitt)
            luecken.append(dict(datei=datei, zeile=b["id"], grund="Reihenfolge in Schritt %s nicht belegt: %s"
                                % (b["schritt"], ", ".join(sorted(gruppe)))))
        herkunft, herkunft_schritt, herkunft_abschnitt = (anker[(b["eltern"], b["schritt"])] if len(gruppe) > 1
                                                       else (vorher, vorher_schritt, vorher_abschnitt))
        if len(herkunft) > 1:
            luecken.append(dict(datei=datei, zeile=b["id"], grund="Reihenfolge in Schritt %s nicht belegt: %s"
                                % (herkunft_schritt, ", ".join(herkunft))))
        von = herkunft[0] if len(herkunft) == 1 else b["name"]
        anzeige = "%s · %s · %s%s" % (b["typ"], "Zeitfolge" if b["schritt"] is None else "Schritt %s" % b["schritt"],
                                      uhr(b["start"]), zusatz)
        linien.append(lauf_linie(von, b["name"], datei, b["id"], anzeige, typ=b["typ"], schritt=b["schritt"],
                                 zeit=b["start"], durchlauf=d, folge="zeit" if b["schritt"] is None else "schritt"))
        aktuell = abschnitt(b["start"])
        if herkunft_abschnitt is not None and aktuell != herkunft_abschnitt:
            linien[-1].update(folge="zeit", ueber_lauf_grenze=True,
                              anzeige=("%s · Zeitfolge über Lauf-Grenze · %s%s" % (b["typ"], uhr(b["start"]), zusatz)
                                       if b["schritt"] is None else
                                       "%s · Zeitfolge über Lauf-Grenze · Schritt %s · %s%s"
                                       % (b["typ"], b["schritt"], uhr(b["start"]), zusatz)))
        vorher, vorher_schritt = sorted(gruppe) if len(gruppe) > 1 else [b["name"]], b["schritt"]
        vorher_abschnitt = aktuell
        if b["halt"]:
            halte.append(dict(schritt=b["schritt"], beobachtung=b["id"]))
            notizen.append(dict(nach=len(linien), ueber=b["name"], datei=datei, zeile=b["id"],
                                text="Halt · Schritt %s" % b["schritt"]))
    if wurzel:
        linien[0]["von_beleg"] = wurzel["id"]
    gruppen = defaultdict(Counter)
    for b in knoten:
        gruppen[(b["name"], b["schritt"])][b["typ"]] += 1
    zwillinge = sum(min(c["CHAIN"], c["SPAN"]) for c in gruppen.values())
    gleich = sum(max(c.values()) - 1 for c in gruppen.values())
    if zwillinge or gleich:
        luecken.append(dict(datei=datei, zeile=trace, grund="Spans doppelt: %d (CHAIN/SPAN-Zwillinge %d, gleicher Name und Schritt %d), nicht bereinigt"
                            % (zwillinge + gleich, zwillinge, gleich)))
    if abgeschnitten:
        luecken.append(dict(datei=datei, zeile=trace, grund="Beobachtungen abgeschnitten nach MAX_SEITEN: Zahl nicht bestimmbar"))
    if not wurzeln:
        luecken.append(dict(datei=datei, zeile=trace, grund="Lauf-Grenze nicht in Quelle"))
    laeufe = [dict(run_id=None, wurzel=b["id"], start=b["start"], ende=b["ende"]) for b in wurzel_folge]
    return dict(datei=datei, linien=linien, notizen=notizen, luecken=luecken, laeufe=laeufe, halte=halte,
                updates=sum(b["name"] == "LangGraphUpdateState" for b in beob),
                schritte=len({b["schritt"] for b in knoten}), wurzeln=len(wurzeln),
                beobachtungen=len(beob), knoten_beobachtungen=len(knoten),
                spans_doppelt=dict(gesamt=zwillinge + gleich, zwillinge=zwillinge, gleicher_schritt=gleich))


def standard_thread(root):
    zweig = git(root, "rev-parse", "--abbrev-ref", "HEAD")
    treffer = re.match(r"ticket/(\d+)-", zweig)
    if treffer is None:
        raise UsageFehler("Thread nicht aus dem Zweig ableitbar: --thread nennen")
    return "ticket-" + treffer.group(1)


def lauf_ziehen(root, args):
    """Vorgabe Checkpoints; Langfuse nur als sichtbare zweite Quelle (Fallback an der Systemgrenze)."""
    thread = args.thread if args.thread else standard_thread(root)
    db = (Path(args.checkpoint_db).resolve() if args.checkpoint_db
          else wurzeln.runtime_pfad(root, CHECKPOINT_DB))
    ergebnis, grund = None, None
    if args.quelle != "langfuse":
        if db.is_file():
            zeilen, schreib, unter, vorher, nachher = checkpoints_kopiert_lesen(root, db, thread)
            if zeilen:
                ergebnis = lauf_aus_checkpoints(db, thread, zeilen, schreib, unter, args.lauf)
                ergebnis.update(quelle_art="checkpoints", sha256_vorher=vorher, sha256_nachher=nachher,
                                versionen={"langgraph-checkpoint": importlib.metadata.version("langgraph-checkpoint")})
            else:
                grund = "Thread nicht in den Checkpoints: " + thread
        else:
            grund = "Checkpoint-Datei fehlt: " + db.as_posix()
        if ergebnis is None and args.quelle == "checkpoints":
            raise ZiehFehler(grund)
    if ergebnis is None:
        if args.lauf:
            raise ZiehFehler("--lauf geht bei Langfuse nicht: Quelle schneidet nicht nach Lauf")
        ergebnis = lauf_aus_langfuse(thread)
        ergebnis["quelle_art"] = "langfuse"
        if grund is not None:
            ergebnis["luecken"].append(dict(datei=db.as_posix(), zeile=thread, grund="Erste Quelle nicht nutzbar: " + grund))
    ergebnis["luecken"].append(dict(datei=ergebnis["datei"], zeile=thread,
                                    grund="Commit des Laufs fehlt in Quelle; quelle_commit ist der Stand des Aufrufs"))
    kennungen = [l["run_id"] if l["run_id"] else l["wurzel"] for l in ergebnis["laeufe"]]
    ergebnis.update(boxen=[], bildart="UML-Sequenz", thread=thread,
                    kopf_zeilen=["Lauf-IDs: " + (", ".join(kennungen) if kennungen else "nicht in Quelle")],
                    titel="Lauf %s · Quelle %s · Lauf-IDs %s · Commit ist der Stand des Aufrufs"
                    % (thread, ergebnis["quelle_art"], ", ".join(kennungen) if kennungen else "nicht in Quelle"))
    return ergebnis


def transkript_datei(args):
    if args.datei:
        if args.sitzung:
            raise UsageFehler("--sitzung gilt nur mit --ticket")
        return Path(args.datei).resolve()
    # Basis wie ticket_sitzung.basis; der Ordner selbst darf weggeräumt sein.
    wz = skript_modul("wurzeln")
    basis = os.environ.get("KS_TICKET_WORKTREES")
    if not basis:
        env = {k: v for k, v in os.environ.items() if k in wz.ENV_SYSTEM_ORT}
        basis = wz.systemorte(env=env).arbeitsordner_dach
    orte = [Path(p) for p in wz.ticket_orte(wz.CODE_ORDNERNAME, args.ticket,
                                            str(Path(basis).resolve())) if p]
    vorhanden = []
    for p in orte:
        try:
            if wz.ordner_steht(p.as_posix()):
                vorhanden.append(p)
        except wz.WurzelFehler as exc:
            raise UsageFehler(str(exc)) from exc
    if len(vorhanden) > 1:
        raise UsageFehler("Ticket-Ordner steht an beiden Orten: " + " UND ".join(p.as_posix() for p in vorhanden))
    # Ist der Ordner weggeräumt, werden beide Transkript-Orte geprüft.
    ordner_liste = [Path.home() / ".claude/projects"
                    / re.sub(r"[:\\/_.]", "-", str(p.parent.resolve() / p.name))
                    for p in (vorhanden or orte)]
    if args.sitzung:
        dateien = [o / (args.sitzung + ".jsonl") for o in ordner_liste]
        return next((d for d in reversed(dateien) if d.is_file()), dateien[0])
    # Dieselbe Sitzung unter beiden Namen zaehlt einmal; der neue Ort steht hinten und gilt.
    dateien = list({d.name: d for o in ordner_liste for d in sorted(o.glob("*.jsonl"))}.values())
    if not dateien:
        raise ZiehFehler("Keine Sitzung im Transkript-Ordner: " + " · ".join(o.as_posix() for o in ordner_liste))
    if len(dateien) > 1:
        raise UsageFehler("Mehrere Sitzungen, --sitzung wählen: " + ", ".join(p.stem for p in dateien))
    return dateien[0]


def helfer_lesen(datei):
    """Nur Rolle, Modell, Verknüpfung und Zeiten; `description` wird nie übernommen."""
    helfer = {}
    for meta in sorted((datei.parent / datei.stem / "subagents").glob("agent-*.meta.json")):
        m = json.loads(meta.read_text(encoding="utf-8"))
        agent = meta.name[len("agent-"):-len(".meta.json")]
        zeiten, unlesbar = [], 0
        verlauf = meta.with_name("agent-" + agent + ".jsonl")
        if verlauf.is_file():
            with verlauf.open(encoding="utf-8") as f:
                for roh in f:
                    try:
                        z = json.loads(roh)
                    except ValueError:
                        unlesbar += 1
                        continue
                    if "timestamp" in z:
                        zeiten.append(z["timestamp"])
        # Schema-optional: ohne Kennung bleibt die Datei eigener Eintrag und wird Lücke.
        helfer[m.get("toolUseId", "ohne-aufruf-" + agent)] = dict(
            agent_id=agent, typ=m.get("agentType"), modell=m.get("model"), tool_use_id=m.get("toolUseId"),
            start=zeiten[0] if zeiten else None, ende=zeiten[-1] if zeiten else None, zeilen_unlesbar=unlesbar)
    return helfer


ORIGIN_FEHLT = "origin.kind fehlt in Quelle"
AGENT_FEHLT = "agentType fehlt in Quelle"


def nachrichten_laenge(inhalt):
    if isinstance(inhalt, str):
        return len(inhalt)
    return sum(len(t["text"]) for t in inhalt if t.get("type") == "text")


def sitzung_ziehen(root, args):
    """Nur assistant-Zeilen je tool_use.id und user-Zeilen ohne tool_result (L12)."""
    pfad = transkript_datei(args)
    if not pfad.is_file():
        raise ZiehFehler("Transkript nicht lesbar: " + pfad.as_posix())
    datei = pfad.as_posix()
    helfer = helfer_lesen(pfad)
    linien, luecken, gesehen, verknuepft = [], [], set(), set()
    ohne_kind, ohne_typ = 0, 0
    with pfad.open(encoding="utf-8") as f:
        for nr, roh in enumerate(f, 1):
            try:
                z = json.loads(roh)
            except ValueError:
                luecken.append(dict(datei=datei, zeile=nr, grund="Zeile nicht lesbar"))
                continue
            art = z.get("type")
            if art not in ("assistant", "user"):
                continue
            inhalt = z["message"]["content"]
            zeit = z.get("timestamp")
            if art == "assistant":
                for t in (inhalt if isinstance(inhalt, list) else []):
                    if t.get("type") != "tool_use" or t["id"] in gesehen:
                        continue
                    gesehen.add(t["id"])
                    name = t["name"]
                    nach = name
                    if t["id"] in helfer:
                        h = helfer[t["id"]]
                        verknuepft.add(t["id"])
                        if h["typ"]:
                            nach = "Helfer %s %s" % (h["typ"], h["agent_id"])
                        else:
                            ohne_typ += 1
                            nach = "%s %s" % (AGENT_FEHLT, h["agent_id"])
                            luecken.append(dict(datei=datei, zeile=nr, grund=AGENT_FEHLT))
                    elif name in ("Agent", "Task"):
                        luecken.append(dict(datei=datei, zeile=nr, grund="Aufruf ohne Helfer-Datei"))
                    linien.append(lauf_linie("Haupt-Sitzung", nach, datei, nr, "%s · %s" % (name, uhr(zeit)),
                                             ereignis="werkzeug", zeit=zeit, werkzeug=name,
                                             tool_use_id=t["id"]))
            elif not (isinstance(inhalt, list) and any(t.get("type") == "tool_result" for t in inhalt)):
                herkunft = z.get("origin")
                kind = herkunft.get("kind") if isinstance(herkunft, dict) else None
                laenge = nachrichten_laenge(inhalt)
                if not kind:
                    ohne_kind += 1
                    luecken.append(dict(datei=datei, zeile=nr, grund=ORIGIN_FEHLT))
                linien.append(lauf_linie(kind if kind else ORIGIN_FEHLT, "Haupt-Sitzung", datei, nr,
                                         "Nachricht %d Zeichen · %s" % (laenge, uhr(zeit)),
                                         ereignis="nachricht", zeit=zeit, origin_kind=kind, nachrichtenlaenge=laenge))
    if not linien:
        raise ZiehFehler("Keine Ereignisse im Transkript: " + datei)
    for kennung in sorted(set(helfer) - verknuepft):
        luecken.append(dict(datei=datei, zeile=str(helfer[kennung]["agent_id"]), grund="Helfer-Datei ohne Aufruf in dieser Sitzung"))
    werkzeug = sum(e["ereignis"] == "werkzeug" for e in linien)
    return dict(datei=datei, linien=linien, luecken=luecken, boxen=[], bildart="UML-Sequenz",
                quelle_art="transkript-metadaten", ereignisse=len(linien), werkzeug_ereignisse=werkzeug,
                nachrichten=len(linien) - werkzeug, origin_kind_fehlt=ohne_kind, agent_type_fehlt=ohne_typ,
                helfer=list(helfer.values()), sitzung=pfad.stem,
                titel="Sitzung %s · Ereignisse %d · Helfer %d · Quelle transkript-metadaten"
                % (pfad.stem, len(linien), len(helfer)))


MARKEN_WOERTER = (("rein", r"(?<![\w-])rein(?![\w-])"), ("verworfen", "verworfen"), ("geparkt", "geparkt"),
                  ("gestrichen", "gestrichen"), ("gehalten", "gehalten"))
KOPF_MARKEN = (("stand-kopf", r"^\W*Stand\s+ticket-\d+"), ("wartet-auf-hans", r"Wartet auf Hans\b"),
               ("stopp-kopf", r"^\W*(Stopp|Berichtigung|Abbruch|Fund Abnahme|BEISPIEL-VERGLEICH)"),
               ("scope-kopf", "SCOPE-ÄNDERUNG"))
HANS_SATZ = re.compile(r"Hans[^„\n]{0,80}?„([^“\n]{3,160})“")
# Wortprobe, keine Deutung: ohne dieses Wort in der Zeile gilt der Grund als nicht genannt.
GRUND_WORT = re.compile(r"\b(Grund|weil|denn)\b")
VORLAGE_ZEILE = re.compile(r"^- (rein|verworfen|geparkt):(\s*)$")
SPIEGEL_ZEILE = re.compile(r"^- (rein|verworfen|geparkt):")
VORLAGE_GRUND = "leerer Vorlagen-Abschnitt: Kopf, Erklärzeile, leerer Spiegelstrich"


def gh_json(root, *args):
    # L6: lokaler Aufruf ohne Stoppuhr; gh nutzt seine eigene Anmeldung.
    p = subprocess.run(["gh", *args], cwd=root, capture_output=True, encoding="utf-8",
                       stdin=subprocess.DEVNULL)
    if p.returncode:
        raise ZiehFehler("gh-Quelle nicht lesbar: " + p.stderr.strip())
    return json.loads(p.stdout)


def vorlagen_zeilen(zeilen):
    """Zeilen-Indizes (ab 0) der leeren Vorlage. Sind alle Spiegelstriche leer, auch Kopf und Erklärung."""
    kopf = next((i for i, l in enumerate(zeilen) if l.lstrip().startswith("#") and "SCOPE-ÄNDERUNG" in l), None)
    if kopf is None:
        return set()
    spiegel = []
    for i in range(kopf + 1, len(zeilen)):
        if zeilen[i].lstrip().startswith("#"):
            break
        if SPIEGEL_ZEILE.match(zeilen[i]):
            spiegel.append(i)
    leer = {i for i in spiegel if VORLAGE_ZEILE.match(zeilen[i])}
    if leer and len(leer) == len(spiegel):
        return set(range(kopf, max(leer) + 1))
    return leer


def plan_zeiten(root, rel):
    """Autor-Zeit je Zeile aus git blame; nicht committete Zeilen haben keine Zeit."""
    zeiten, sha, nr = {}, None, None
    for z in git(root, "blame", "--line-porcelain", "--", rel).split("\n"):
        kopf = re.match(r"^([0-9a-f]{40}) \d+ (\d+)", z)
        if kopf:
            sha, nr = kopf.group(1), int(kopf.group(2))
        elif z.startswith("author-time "):
            zeiten[nr] = None if set(sha) == {"0"} else iso(
                datetime.fromtimestamp(int(z.split()[1]), timezone.utc))
    return zeiten


def marken_quellen(root, args, luecken):
    """Quelle je Textstück: Fundstelle, Zeit, Art; PR-Eltern nur aus closingIssuesReferences."""
    nr = args.nr
    issue = gh_json(root, "issue", "view", str(nr), "--json", "createdAt,body,comments,title")
    quellen = [dict(datei="gh:issue/%d" % nr, praefix="", zeit=issue["createdAt"], text=issue["body"], art="issue")]
    for c in issue["comments"]:
        quellen.append(dict(datei="gh:issue/%d#comment-%s" % (nr, c["id"]), praefix="", zeit=c["createdAt"],
                            text=c["body"], art="issue"))
    # gh laeuft hier mit der geerbten Umgebung: `gh pr list` folgt `GH_REPO`, `gh repo view` ohne Angabe nicht.
    repo = wurzeln.repo_name_aktuell(os.environ.get("GH_REPO") or None, lambda args: gh_json(root, *args),
                                     ordner=root, fehler=ZiehFehler)
    prs = gh_json(root, "pr", "list", "--state", "all", "--search", "head:ticket/%d" % nr,
                  "--limit", str(PR_GRENZE), "--json", "number,headRefName", "--repo", repo)
    if len(prs) >= PR_GRENZE:
        luecken.append(dict(datei="gh:issue/%d" % nr, zeile=0, grund="PR-Liste an der Grenze %d: evtl. unvollständig" % PR_GRENZE))
    for eintrag in prs:
        zahl = eintrag["number"]
        if not eintrag["headRefName"].startswith("ticket/%d-" % nr):
            luecken.append(dict(datei="gh:pr/%d" % zahl, zeile=0, grund="PR aus anderem Zweig nicht gelesen"))
            continue
        pr = gh_json(root, "pr", "view", str(zahl), "--json",
                     "mergedAt,createdAt,body,commits,comments,closingIssuesReferences")
        schliesst = nr in [r["number"] for r in pr["closingIssuesReferences"]]
        pr_zeit = pr["mergedAt"] if pr["mergedAt"] else pr["createdAt"]
        quellen.append(dict(datei="gh:pr/%d" % zahl, praefix="", zeit=pr_zeit, text=pr["body"], art="pr-rumpf",
                            schliesst=schliesst))
        if len(pr["commits"]) >= COMMIT_GRENZE:
            luecken.append(dict(datei="gh:pr/%d" % zahl, zeile=0,
                                grund="Liste an der Grenze: %d Commits, evtl. unvollständig" % COMMIT_GRENZE))
        for c in pr["commits"]:
            quellen.append(dict(datei="gh:pr/%d" % zahl, praefix="commit-%s:" % c["oid"][:12], zeit=c["committedDate"],
                                text=c["messageHeadline"] + "\n" + c["messageBody"], art="pr", schliesst=schliesst))
        for c in pr["comments"]:
            quellen.append(dict(datei="gh:pr/%d#comment-%s" % (zahl, c["id"]), praefix="", zeit=c["createdAt"],
                                text=c["body"], art="pr", schliesst=schliesst))
    plaene = [quellpfad(root, args.plan).relative_to(root).as_posix()] if args.plan else []
    if not args.plan:
        namen = sorted(set(re.findall(r"BAUPLAN_[\w.-]+?\.md", issue["body"])))
        for name in namen:
            rel = plan_rel_nach_name(root, name)
            if rel is not None:
                plaene.append(rel)
            else:
                luecken.append(dict(datei="gh:issue/%d" % nr, zeile=0, grund="Plan nicht gefunden: " + name))
        if not namen:
            luecken.append(dict(datei="gh:issue/%d" % nr, zeile=0, grund="Plan nicht im Issue-Rumpf genannt"))
    for rel in plaene:
        quellen.append(dict(datei=rel, praefix="", zeit=None, text=(root / rel).read_text(encoding="utf-8"),
                            art="plan", zeiten=plan_zeiten(root, rel)))
    return quellen


def marken_ziehen(root, args):
    """Regex-Satz aus der Messung: Wort für Wort, nur Rausch-Ursache leere Vorlage (L4)."""
    from wartet_marke import bilanz_abtrennen
    nr, luecken = args.nr, []
    marken, ausgeschlossen = [], []
    for q in marken_quellen(root, args, luecken):
        # #6418: die Bilanz ist Erzaehltes und setzt keine Marke.
        zeilen = [l.rstrip("\r") for l in bilanz_abtrennen(q["text"])[0].split("\n")]
        vorlage = vorlagen_zeilen(zeilen) if q["art"] == "pr-rumpf" else set()
        for i, l in enumerate(zeilen):
            if not l.strip():
                continue
            treffer = [(m, l.strip()) for m, rx in (*MARKEN_WOERTER, *KOPF_MARKEN) if re.search(rx, l)]
            treffer += [("hans", h.group(0)) for h in HANS_SATZ.finditer(l)]
            zeit = q["zeiten"].get(i + 1) if q["art"] == "plan" else q["zeit"]
            if q["art"] == "plan" and zeit is None and treffer:
                luecken.append(dict(datei=q["datei"], zeile=i + 1, grund="Plan-Zeile ohne Zeit: nicht committet"))
            for marke, text in treffer:
                eintrag = dict(marke=marke, text=text, zeit=zeit, datei=q["datei"], zeile=q["praefix"] + str(i + 1))
                if i in vorlage:
                    ausgeschlossen.append(dict(eintrag, grund=VORLAGE_GRUND))
                    continue
                eintrag["eltern"] = "gh:issue/%d" % nr if q.get("schliesst") else None
                if marke == "hans" and not GRUND_WORT.search(l):
                    eintrag["grund"] = "Grund fehlt in Quelle"
                marken.append(eintrag)
    marken.sort(key=lambda m: (m["zeit"] is None, zeit_utc(m["zeit"]) if m["zeit"] else 0))
    boxen, linien = [], []
    wurzel = "Issue #%d" % nr
    for i, m in enumerate(marken):
        m["id"] = "M" + str(i + 1)
        ort = m["datei"] if m["datei"].startswith("gh:") else Path(m["datei"]).name
        kopf = "%s · %s · %s:%s · " % (m["marke"], str(m["zeit"])[:19], ort, m["zeile"])
        name = kopf + m["text"]
        bereich = [len(kopf), len(name)]
        if "grund" in m:
            name += " · " + m["grund"]
        boxen.append(dict(id=m["id"], name=name, zuordnung="code", text_bereich=bereich))
        if i:
            linien.append(dict(von=marken[i - 1]["id"], nach=m["id"], art="fest", herkunft="marke", datei=m["datei"],
                               zeile=m["zeile"], funktion=None, label="Zeitfolge"))
        if m["eltern"]:
            linien.append(dict(von=wurzel, nach=m["id"], art="fest", herkunft="marke", datei=m["datei"],
                               zeile=m["zeile"], funktion=None, label="closingIssuesReferences"))
    mit_eltern = sum(1 for m in marken if m["eltern"])
    if len(marken) > mit_eltern:
        luecken.append(dict(datei="gh:issue/%d" % nr, zeile=0, grund="Eltern-Knoten fehlt in Quelle: %d von %d Marken"
                            % (len(marken) - mit_eltern, len(marken))))
    return dict(datei="gh:issue/%d" % nr, linien=linien, boxen=boxen, luecken=luecken, marken=marken,
                ausgeschlossen=ausgeschlossen, treffer=len(marken), marken_mit_eltern=mit_eltern,
                bildart="Entscheidungskette", quelle_art="marken")


def mlabel(text):
    # Mermaid-HTML-Entities, keine ausführbare Beschriftung.
    return (str(text).replace("&", "&amp;").replace('"', "&quot;")
            .replace("<", "&lt;").replace(">", "&gt;").replace("\n", " ")
            .replace("|", "&#124;").replace("`", "&#96;"))


def kommentar(text):
    """Genau eine `%%`-Zeile: Quellwerte dürfen keine Mermaid-Zeile anhängen."""
    return "%% " + re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+", " ", str(text))


def bild_kopf(daten, aufruf):
    return [kommentar(f"Quelle: commit {daten['quelle_commit']}, Datei {daten['datei']}"),
            kommentar("Bildart: " + daten["bildart"]), kommentar("Zieher: scripts/code_bild.py " + aufruf),
            "%% Prüfsumme: FNV-1a des Textes ohne diese Kommentarzeile (siehe JSON/Rahmen)",
            kommentar(daten["arbeitsstand_hinweis"])]


def bild_abschluss(zeilen, daten):
    text = "\n".join(zeilen) + "\n"
    checksum_zeile = zeilen[3]
    summe = fnv1a(text.replace(checksum_zeile + "\n", ""))
    text = text.replace(checksum_zeile, "%% Prüfsumme: " + summe + " (ohne diese Kommentarzeile)")
    if len(text) > MAX_ZEICHEN:
        raise ZiehFehler("Über L1 (50.000 Zeichen): Fokus enger")
    daten["pruefsumme_ohne_kommentar"] = summe
    return text


def slabel(text):
    """Sequenz-Beschriftung: `;` beendet dort die Zeile, also Mermaid-Zeichencodes."""
    return "".join(z if z.isalnum() or z in " _-.:/·,()@" else "#%d;" % ord(z)
                   for z in str(text).replace("\n", " "))


def sequenz_text(daten, aufruf):
    """UML-Sequenz aus Zieher-Linien; eine Notiz steht nach `nach` Linien."""
    kanten = daten["linien"]
    if len(kanten) > MAX_KANTEN:
        raise ZiehFehler("Über L1 (500 Kanten): Fokus enger")
    boxen = {b["id"]: b for b in daten["boxen"]}
    for e in kanten:
        for key in ("von", "nach"):
            if e[key] not in boxen:
                boxen[e[key]] = dict(id=e[key], name=e[key], zuordnung="code")
    daten["boxen"] = list(boxen.values())
    ids = {n: "n" + str(i) for i, n in enumerate(boxen)}
    zeilen = [*bild_kopf(daten, aufruf), *(kommentar(z) for z in daten.get("kopf_zeilen", [])),
              "sequenceDiagram", "  title " + slabel(daten["titel"])]
    zeilen += ["  participant %s as %s" % (ids[n], slabel(b["name"])) for n, b in boxen.items()]
    notizen = daten.get("notizen", [])

    def notiz(i):
        return ["  Note over %s: %s" % (ids[z["ueber"]], slabel(z["text"])) for z in notizen if z["nach"] == i]

    for i, e in enumerate(kanten):
        zeilen += notiz(i)
        e["id"] = "L" + str(i + 1)
        pfeil = "-->>" if e.get("folge") == "zeit" else "->>"
        zeilen.append("  %s%s%s: %s" % (ids[e["von"]], pfeil, ids[e["nach"]], slabel(e["id"] + " · " + e["anzeige"])))
    zeilen += notiz(len(kanten))
    erster = next(iter(ids.values()))
    zeilen.append("  Note over %s: Lücken: %d" % (erster, len(daten["luecken"])))
    zeilen += ["  Note over %s: %s" % (erster, slabel("Lücke · %s:%s · %s" % (l["datei"], l["zeile"], l["grund"])))
               for l in daten["luecken"]]
    return bild_abschluss(zeilen, daten)


def kisten_name(box):
    """Kürzung nur im Bild, sichtbar mit Ellipse; `boxen[].name` im JSON bleibt voll."""
    name = box["name"]
    if "text_bereich" not in box:
        return name
    von, bis = box["text_bereich"]
    if bis - von <= MARKE_ANZEIGE:
        return name
    return name[:von + MARKE_ANZEIGE] + "…" + name[bis:]


def bildtext(daten, aufruf):
    if daten["bildart"] == "UML-Sequenz":
        return sequenz_text(daten, aufruf)
    if daten["bildart"] == "UML-Aktivität" and daten["quelle_art"] == "langgraph+ast":
        erweitert = []
        for i, e in enumerate(daten["linien"]):
            if e["art"] == "bedingt":
                r = "route_entscheidung_" + str(i)
                daten["boxen"].append(dict(id=r, name=e["route"] + " :" + str(e["route_zeile"]),
                                           zuordnung="code", raute=True, datei=e["datei"], zeile=e["route_zeile"]))
                erweitert.extend([dict(e, nach=r), dict(e, von=r)])
            else:
                erweitert.append(e)
        daten["linien"] = erweitert
    kanten = daten["linien"]
    if len(kanten) > MAX_KANTEN:
        raise ZiehFehler("Über L1 (500 Kanten): Fokus enger")
    boxen = {b["id"]: b for b in daten["boxen"]}
    for e in kanten:
        for key in ("von", "nach"):
            if e[key] not in boxen:
                boxen[e[key]] = dict(id=e[key], name=e[key], zuordnung="code")
    daten["boxen"] = list(boxen.values())
    ids = {n: "n" + str(i) for i, n in enumerate(boxen)}
    zeilen = [*bild_kopf(daten, aufruf), "flowchart TD"]
    for n, b in boxen.items():
        suffix = {"hand": " · Zuordnung: Hand", "nicht zugeordnet": " · nicht zugeordnet", "code": ""}[b["zuordnung"]]
        label = mlabel(kisten_name(b) + suffix)
        if n in daten.get("knoten_neu", []):
            label += " · neu"
        if n in daten.get("knoten_entfallen", []):
            label += " · entfallen"
        if daten["bildart"] == "UML-Aktivität" and (n in ("__start__", "__end__") or b["name"].startswith(("Start :", "Ende :"))):
            zeilen.append('  %s(("%s"))' % (ids[n], label))
            continue
        zeilen.append('  %s%s"%s"%s' % (ids[n], "{" if b.get("raute") else "[", label,
                                             "}" if b.get("raute") else "]"))
    for i, e in enumerate(kanten):
        e["id"] = "L" + str(i + 1)
        label = e["id"] + " :" + str(e["zeile"])
        if e["art"] == "bedingt":
            label += " · nicht geprüft · %s :%s" % (e["route"], e["route_zeile"])
        if "label" in e and e["label"]:
            label += " · " + e["label"]
        if "status" in e:
            label += " · " + e["status"]
        pfeil = "-.->" if e["art"] == "bedingt" or e.get("status") == "entfallen" else "-->"
        if e.get("status") == "neu":
            pfeil = "==>"
        zeilen.append('  %s %s|"%s"| %s' % (ids[e["von"]], pfeil, mlabel(label), ids[e["nach"]]))
        if e.get("status") == "unverändert":
            zeilen.append("  linkStyle %d stroke:#999,color:#777" % i)
    zeilen.append('  luecken["Lücken: %d"]' % len(daten["luecken"]))
    if "treffer" in daten:
        zeilen.append('  zahlen["Treffer / ausgeschlossen: %d / %d"]'
                      % (daten["treffer"], len(daten["ausgeschlossen"])))
    if "wege" in daten:
        zeilen.append('  wege["Gerechnete einfache Wege: %d · Bedingungen nicht geprüft"]' % len(daten["wege"]))
    for i, l in enumerate(daten["luecken"]):
        zeilen.append('  l%d["Lücke · %s:%s · %s"]' % (i, mlabel(l["datei"]), l["zeile"], mlabel(l["grund"])))
    for p in daten.get("wege", []):
        zeilen.insert(5, "%% Gerechneter Weg: " + " → ".join(p))
    return bild_abschluss(zeilen, daten)


QUELL_ZIEHER = dict(lauf=lauf_ziehen, sitzung=sitzung_ziehen, marken=marken_ziehen)


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ausgabe", help="Ausgabeordner statt _runtime/codebild/<aufruf-id>")
    sub = p.add_subparsers(dest="unterbefehl", required=True)
    for name in ("graph", "fokus", "diff", "lauf", "sitzung", "marken"):
        s = sub.add_parser(name)
        s.add_argument("--ausgabe", default=argparse.SUPPRESS)
        if name == "graph":
            s.add_argument("--modul", default=GRAPH_MODUL)
            s.add_argument("--wege", nargs=2, metavar=("VON", "NACH"))
            s.add_argument("--ohne")
            s.add_argument("--bild", choices=["aktivitaet"])
        elif name == "fokus":
            s.add_argument("datei")
            s.add_argument("--tiefe", type=int, default=1)
            s.add_argument("--funktion")
            s.add_argument("--bild", choices=["aktivitaet"])
        elif name == "diff":
            s.add_argument("alt")
            s.add_argument("neu", nargs="?")
            s.add_argument("--modul", default=GRAPH_MODUL)
        elif name == "lauf":
            s.add_argument("--thread")
            s.add_argument("--lauf")
            s.add_argument("--checkpoint-db")
            s.add_argument("--quelle", choices=["auto", "checkpoints", "langfuse"], default="auto")
        elif name == "sitzung":
            wahl = s.add_mutually_exclusive_group(required=True)
            wahl.add_argument("--ticket", type=int)
            wahl.add_argument("--datei")
            s.add_argument("--sitzung")
        elif name == "marken":
            s.add_argument("nr", type=int)
            s.add_argument("--plan")
    return p


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    p = parser()
    args = p.parse_args(argv)
    if args.unterbefehl == "graph" and args.ohne and not args.wege:
        p.error("--ohne benötigt --wege VON NACH")
    if args.unterbefehl == "fokus":
        if args.tiefe < 1:
            p.error("--tiefe muss mindestens 1 sein")
        if args.funktion and args.bild != "aktivitaet":
            p.error("--funktion benötigt --bild aktivitaet")
        if args.bild and args.tiefe != 1:
            p.error("Aktivitätsbilder unterstützen keine Nachbar-Tiefe; --tiefe nur ohne --bild")
    geschrieben = []
    try:
        root = wurzel()
        commit = git(root, "rev-parse", "HEAD")
        # Ohne optionale Sperre schreibt status .git/index nicht neu (B6: nur Wegwerf-Datei).
        sauber = not bool(git(root, "--no-optional-locks", "status", "--porcelain"))
        if args.unterbefehl in QUELL_ZIEHER:
            daten = QUELL_ZIEHER[args.unterbefehl](root, args)
            art, quelle, datei = daten["bildart"], daten["quelle_art"], daten["datei"]
        elif args.unterbefehl == "graph":
            datei = quellpfad(root, args.modul).relative_to(root).as_posix()
            daten = graph_ziehen(root, datei)
            if args.wege:
                namen = {e[k] for e in daten["linien"] for k in ("von", "nach")}
                if any(n not in namen for n in args.wege) or (args.ohne and args.ohne not in namen):
                    raise ZiehFehler("Unbekannter Knoten in --wege/--ohne")
                pfade = wege_rechnen(daten["linien"], *args.wege, args.ohne)
                paare = {(a, b) for pfad in pfade for a, b in zip(pfad, pfad[1:])}
                daten["linien"] = [e for e in daten["linien"] if (e["von"], e["nach"]) in paare]
                daten["wege"] = pfade
            art = "UML-Aktivität" if args.bild else "Ablaufgraph"
            quelle = "langgraph+ast"
        elif args.unterbefehl == "fokus":
            datei = quellpfad(root, args.datei).relative_to(root).as_posix()
            if args.bild:
                daten = aktivitaet_ziehen(lesen(root / datei), datei, args.funktion)
                art = "UML-Aktivität"
            else:
                daten = fokus_ziehen(root, datei, args.tiefe)
                art = "C4"
            quelle = "ast"
        else:
            datei = quellpfad(root, args.modul).relative_to(root).as_posix()
            daten = diff_ziehen(root, args.alt, args.neu, datei)
            art, quelle = "Ablaufgraph", "ast"
        daten.update(bild=args.unterbefehl, bildart=art, unterbefehl=args.unterbefehl,
                     quelle_commit=commit, arbeitsbaum_sauber=sauber, datei=datei,
                     arbeitsstand_hinweis="Commit " + commit if sauber else "Arbeitsstand, nicht committet; Basis " + commit,
                     erzeugt=datetime.now(timezone.utc).isoformat(), quelle_art=quelle)
        if "versionen" not in daten:
            daten["versionen"] = {}
        if args.unterbefehl == "diff":
            daten["quelle_commit"] = daten["alt_commit"] + " → " + daten["neu_commit"]
        text = bildtext(daten, " ".join(argv).replace("\n", " "))
        daten["pruefsumme"] = fnv1a(text)
        daten["pruefsumme_vertrag"] = "FNV-1a UTF-8 des vollständigen .mmd; Kopf-Kommentar separat ohne eigene Zeile"
        widget = rahmen(text, daten["quelle_commit"], args.unterbefehl)
        kennung = uuid.uuid4().hex
        out = (Path(args.ausgabe).resolve() if args.ausgabe
               else wurzeln.runtime_pfad(root, "codebild", kennung))
        out.mkdir(parents=True, exist_ok=True)
        # Eindeutiger Name auch bei --ausgabe: ein alter Rahmen wird nie als neuer ausgegeben.
        name = args.unterbefehl + "_" + kennung
        for suffix, inhalt in ((".mmd", text), (".json", json.dumps(daten, ensure_ascii=False, indent=2) + "\n"),
                               (".widget.html", widget)):
            pfad = out / (name + suffix)
            geschrieben.append(pfad)
            pfad.write_text(inhalt, encoding="utf-8", newline="\n")
        for pfad in geschrieben:
            print(pfad)
        return 0
    except UsageFehler as exc:
        p.error(str(exc))
    except Exception as exc:  # Vertrag B5: jeder Fehler nach dem Start ist Exit 1 ohne Rahmen.
        grund = str(exc) if isinstance(exc, ZiehFehler) else type(exc).__name__ + ": " + str(exc)
        for pfad in geschrieben:
            try:
                pfad.unlink(missing_ok=True)
            except OSError as rest:
                grund += "\nAusgabe nicht entfernt: " + str(rest)
        print("Kein Zieher-Ergebnis, daher kein Bild\n" + grund, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
