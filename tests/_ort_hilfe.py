# -*- coding: utf-8 -*-
"""Hilfe der Ort-Tests (#3544): ohne Kindprozesse, damit Testdateien sie einbinden koennen,
ohne `tests/test_wurzeln.py` (startet Kindprozesse) zu importieren."""
import importlib.util
import os
import sys
from pathlib import Path

_HIER = os.path.dirname(os.path.abspath(__file__))
_SKRIPTE = os.path.join(os.path.dirname(_HIER), "scripts")
if _SKRIPTE not in sys.path:
    sys.path.append(_SKRIPTE)
import wurzeln  # noqa: E402

# --- Probe-Orte (#3544, 2.3-C): reine Zeichenketten, die Tests nie anlegen ---------
PROBE_LAUFWERK = "X:"
PROBE_ORT = PROBE_LAUFWERK + "/probe"
# Werkstatt-Aufbau unter dem Probe-Ort; die Ordnernamen kommen aus `wurzeln`.
PROBE_HAUPT = PROBE_ORT + "/" + wurzeln.HAUPTORDNER_NAME
PROBE_DACH = PROBE_HAUPT + wurzeln.DACH_ENDUNG
PROBE_FREMD = PROBE_HAUPT + wurzeln.FREMD_ENDUNG
# Label, das GitHub jedem eigenen Runner gibt: ein Bezeichner, kein Ort. Es steht hier einmal
# woertlich, damit die Tests den Wert weiter festnageln (Restzeile, Wurzel-Vertrag 7.2).
EIGEN_LABEL = "self-hosted"

# --- Hilfe der Ort-Tests (#3544, auch von den Testdateien der Skripte benutzt) --
REPO = Path(_HIER).parent
_ORTS_VARIABLEN = (
    "KS_SYSTEM_ORT", "KS_PAPIER_ROOT", "KS_MAIN_ROOT", "MAIN_ROOT", "REPO_ROOT",
    "KS_WORKTREES_ROOT", "KS_TICKET_WORKTREES", "KS_FREMD_ABLAGE", "KS_AUFTRAG_ORT",
)


def ohne_orte(monkeypatch):
    """Alle Orts-Variablen aus der Umgebung nehmen (der Test setzt dann seine eigene)."""
    for name in _ORTS_VARIABLEN:
        monkeypatch.delenv(name, raising=False)


def frisch(monkeypatch, rel):
    """`rel` (repo-relativ) als eigenes Modul unter Test-Namen laden, damit Orts-Konstanten die
    Test-Umgebung sehen; das echte Modul in `sys.modules` bleibt unberuehrt (kein reload)."""
    name = "_ort_frisch_" + Path(rel).stem
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    modul = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, modul)
    monkeypatch.setattr(sys, "path", [str(REPO / "scripts"), *sys.path])
    spec.loader.exec_module(modul)
    return modul


# Orts-Konstanten der Worker-Module, die `docs/worker/*` beim Import ueber die Werkstatt-Wurzel binden.
_WERKSTATT_KONSTANTEN = (("worker_start", "_REPO"), ("worker_automationen", "_REPO"), ("worker_pakete", "_REPO"),
                         ("worker_regeln", "_REPO"), ("worker_newsfeed", "WERKSTATT"))


def eigener_baum(monkeypatch):
    """Die Werkstatt-Wurzel der Worker-Skripte auf den Baum setzen, in dem die Tests liegen (#3544, 2.5):
    `REPO_ROOT` (Naht) und die beim Import gebundenen Konstanten schon geladener Module. Ein Test prueft
    so den eigenen Baum, nie den Stand des Hauptordners. Gibt den Baum-Ort zurueck."""
    monkeypatch.setenv("REPO_ROOT", str(REPO))
    monkeypatch.delenv("KS_AUFTRAG_ORT", raising=False)     # schluege REPO_ROOT
    for modul, konstante in _WERKSTATT_KONSTANTEN:
        if modul in sys.modules:
            monkeypatch.setattr(sys.modules[modul], konstante, REPO)
    return REPO
