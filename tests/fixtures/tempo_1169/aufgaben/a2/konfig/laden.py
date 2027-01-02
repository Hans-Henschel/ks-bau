"""Konfiguration laden: Nutzer-Datei (JSON) ueber den Standardwerten (Fixture A2)."""
import json
from pathlib import Path

from konfig.standard import ERLAUBTE_LOG_STUFEN, STANDARD


def lese_nutzer_datei(pfad):
    """Liest die Nutzer-Datei. Fehlt sie, gilt ein leeres Dictionary."""
    pfad = Path(pfad)
    if not pfad.exists():
        return {}
    with open(pfad, encoding="utf-8") as f:
        daten = json.load(f)
    if not isinstance(daten, dict):
        raise ValueError("Nutzer-Datei muss ein JSON-Objekt sein")
    return daten


def pruefe(konfig):
    """Wirft ValueError bei unzulaessigen Werten."""
    if konfig.get("log_stufe") not in ERLAUBTE_LOG_STUFEN:
        raise ValueError("log_stufe unzulaessig: %r" % (konfig.get("log_stufe"),))
    if not isinstance(konfig.get("port"), int) or not 1 <= konfig["port"] <= 65535:
        raise ValueError("port unzulaessig: %r" % (konfig.get("port"),))
    return konfig


def laden(pfad):
    """Liefert die fertige Konfiguration: Nutzerwerte, sonst die Standardwerte."""
    nutzer = lese_nutzer_datei(pfad)
    konfig = {}
    for schluessel, wert in nutzer.items():
        konfig[schluessel] = wert
    return pruefe(konfig)
