#!/usr/bin/env python3
"""Waechter W-GRAPH-ABSCHLUSS-KNOTEN-1 E2: der Graph laeuft nur im Ticket-Ordner.

Prueft ohne Graph-Lauf, dass Graph und Starter nichts mehr aus dem Weg "alt"
tragen (Bauplan, Abschnitt "E2 bis E4 im Einzelnen"):
  1. Messgroesse: in beiden Skripten kein Treffer fuer
     `(?i)claim|(?<![a-z])lease|proposal|sperrtafel` und case-sensitiv
     `main_root` (`DEFAULT_MAIN_ROOT` trifft das nicht).
  2. Import-Liste: Attribute am früheren Sperrtafel-Modul bzw. `_wl()`/`wl` sind im Graphen
     keine (seit W-ABBAU-3 E1 kommt `plan_fingerprint` aus `plan_fingerprint.py`),
     im Starter ebenfalls keine (seit W-ABBAU-3 E2 kommen die sechs Prozess-
     Helfer ueber `_pk()`/`pk` aus `prozess_kennung.py`).
  3. `config/steuer_profil.json` nennt `claim_node` nicht, `vor_bau` haelt vor
     `build_node`.
  4. `build_graph` registriert `claim_node` nicht, und `_STEUER_PROFIL_KNOTEN`
     enthaelt genau die `add_node`-Literale.
"""
import ast
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
GRAPH = REPO / "scripts" / "graph_prototype_w_graph2.py"
STARTER = REPO / "scripts" / "graph_starter.py"
PROFIL = REPO / "config" / "steuer_profil.json"

MESSGROESSE = re.compile(r"(?i)claim|(?<![a-z])lease|proposal|sperrtafel")
MAIN_ROOT = re.compile(r"main_root")
#: Modulname des gelöschten früheren Sperrtafel-Moduls (aus Teilen, damit der Wächter ihn nicht ausschreibt).
_SPERRTAFEL_MODUL = "welle" + "_locks"

#: Erlaubte Namen aus dem früheren Sperrtafel-Modul je Skript (Bauplan "Import-Liste").
#: W-ABBAU-3 E1: der Graph holt nichts mehr aus dem früheren Sperrtafel-Modul.
ERLAUBT_GRAPH = set()
#: W-ABBAU-3 E2: der Starter holt nichts mehr aus dem früheren Sperrtafel-Modul ...
ERLAUBT_STARTER = set()
#: ... sondern die Prozess-Helfer samt exakter Stopp-Pruefung und Baum-Stopp.
ERLAUBT_STARTER_PK = {"_pid_alive", "_pid_start_time_iso", "_marker_target_status",
                       "_win_kind_pid", "_win_prozess_identitaet", "_win_eltern_pid",
                       "_exakte_stopp_startzeit", "_stoppe_baum"}


def _treffer(pfad):
    funde = []
    for nr, zeile in enumerate(pfad.read_text(encoding="utf-8").splitlines(), 1):
        if MESSGROESSE.search(zeile) or MAIN_ROOT.search(zeile):
            funde.append("%s:%d: %s" % (pfad.name, nr, zeile.strip()))
    return funde


def _ist_sperrtafel_ausdruck(knoten):
    """Das frühere Sperrtafel-Modul, `wl` oder ein Aufruf `_wl()`."""
    if isinstance(knoten, ast.Name):
        return knoten.id in (_SPERRTAFEL_MODUL, "wl")
    if isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Name):
        return knoten.func.id == "_wl" and not knoten.args
    return False


def _sperrtafel_attribute(pfad):
    baum = ast.parse(pfad.read_text(encoding="utf-8"))
    namen = set()
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Attribute) and _ist_sperrtafel_ausdruck(knoten.value):
            namen.add(knoten.attr)
        if isinstance(knoten, ast.ImportFrom) and knoten.module == _SPERRTAFEL_MODUL:
            namen.update(a.name for a in knoten.names)
    return namen


def _ist_prozess_kennung_ausdruck(knoten):
    """`prozess_kennung`, `pk` oder ein Aufruf `_pk()` (W-ABBAU-3 E2)."""
    if isinstance(knoten, ast.Name):
        return knoten.id in ("prozess_kennung", "pk")
    if isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Name):
        return knoten.func.id == "_pk" and not knoten.args
    return False


def _prozess_kennung_attribute(pfad):
    baum = ast.parse(pfad.read_text(encoding="utf-8"))
    namen = set()
    for knoten in ast.walk(baum):
        if (isinstance(knoten, ast.Attribute)
                and _ist_prozess_kennung_ausdruck(knoten.value)):
            namen.add(knoten.attr)
        if isinstance(knoten, ast.ImportFrom) and knoten.module == "prozess_kennung":
            namen.update(a.name for a in knoten.names)
    return namen


def _add_node_literale():
    baum = ast.parse(GRAPH.read_text(encoding="utf-8"))
    bau = next(n for n in baum.body
               if isinstance(n, ast.FunctionDef) and n.name == "build_graph")
    namen = []
    for knoten in ast.walk(bau):
        if (isinstance(knoten, ast.Call) and isinstance(knoten.func, ast.Attribute)
                and knoten.func.attr == "add_node" and knoten.args
                and isinstance(knoten.args[0], ast.Constant)):
            namen.append(knoten.args[0].value)
    return namen


def _steuer_profil_knoten():
    baum = ast.parse(GRAPH.read_text(encoding="utf-8"))
    for knoten in baum.body:
        if (isinstance(knoten, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "_STEUER_PROFIL_KNOTEN"
                        for t in knoten.targets)):
            return tuple(ast.literal_eval(knoten.value))
    raise AssertionError("_STEUER_PROFIL_KNOTEN fehlt im Graphen")


def test_messgroesse_ohne_treffer():
    funde = _treffer(GRAPH) + _treffer(STARTER)
    assert funde == [], "%d Treffer:\n%s" % (len(funde), "\n".join(funde))


def test_import_liste_graph():
    assert _sperrtafel_attribute(GRAPH) == ERLAUBT_GRAPH


def test_import_liste_starter():
    assert _sperrtafel_attribute(STARTER) == ERLAUBT_STARTER


def test_import_liste_starter_prozess_kennung():
    """Prozess-Helfer einschliesslich Stopp kommen aus `prozess_kennung`."""
    assert _prozess_kennung_attribute(STARTER) == ERLAUBT_STARTER_PK


def test_steuer_profil_haelt_vor_dem_bau():
    roh = PROFIL.read_text(encoding="utf-8")
    assert "claim_node" not in roh
    daten = json.loads(roh)
    assert daten["vor_bau"]["halte_vor"] == ["build_node"]


def test_graph_ohne_claim_node_und_profil_knoten_vollstaendig():
    literale = _add_node_literale()
    assert "claim_node" not in literale
    assert len(literale) == len(set(literale))
    assert set(_steuer_profil_knoten()) == set(literale)
    assert len(_steuer_profil_knoten()) == len(literale)
