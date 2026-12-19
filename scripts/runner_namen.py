"""Runner-Namen aus config/rechner.json (RV-3).

Laien-Ebene: Neue Rechner und deren Runner werden in den Rechner-Daten eingetragen.
Die oeffentlichen Tupel bleiben die Schnittstelle fuer Erfassung, Lastsicht und Weg-Messung.
Das Prometheus-YAML kann kein Python lesen: tests/test_runner_namen.py sichert den
Gleichlauf seiner zweiten Schreibung mit erfassung_regex().
"""
from __future__ import annotations

import json
from pathlib import Path

RECHNER_DATEI = Path(__file__).resolve().parents[1] / "config" / "rechner.json"


def lade_rechner(pfad=None) -> dict:
    """Rechner-Daten an der Dateigrenze lesen; Fehler laut, niemals Festwert-Ersatz.

    klon und fern_zugang sind optionale Rechner-Besonderheiten. Unbekannte
    Orca-Umgebungen duerfen ohne Eintrag per Orca ermittelt werden.
    """
    quelle = RECHNER_DATEI if pfad is None else Path(pfad)
    try:
        daten = json.loads(quelle.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Rechner-Daten nicht lesbar ({quelle}): {type(exc).__name__}") from exc
    if not isinstance(daten, dict) or not isinstance(daten.get("_zweck"), str) or not daten["_zweck"].strip():
        raise ValueError(f"Rechner-Daten ungueltig ({quelle}): _zweck fehlt")
    rechner = daten.get("rechner")
    if not isinstance(rechner, dict) or not rechner:
        raise ValueError(f"Rechner-Daten ungueltig ({quelle}): rechner muss ein nichtleeres Objekt sein")
    for name, eintrag in rechner.items():
        if not isinstance(name, str) or not name or not isinstance(eintrag, dict):
            raise ValueError(f"Rechner-Daten ungueltig ({quelle}): Rechner-Eintrag")
        for feld in ("runner_praefix", "klon", "fern_zugang"):
            if feld == "runner_praefix" or feld in eintrag:
                if not isinstance(eintrag.get(feld), str) or not eintrag[feld].strip():
                    raise ValueError(f"Rechner-Daten ungueltig ({quelle}): {name}.{feld}")
        for feld in ("runner_test", "runner_vortest", "runner_gate"):
            werte = eintrag.get(feld)
            if not isinstance(werte, list) or any(not isinstance(w, str) or not w.strip() for w in werte):
                raise ValueError(f"Rechner-Daten ungueltig ({quelle}): {name}.{feld}")
    return rechner


_RECHNER = lade_rechner()
NAMEN_TEST = tuple(n for r in _RECHNER.values() for n in r["runner_test"])
NAMEN_VORTEST = tuple(n for r in _RECHNER.values() for n in r["runner_vortest"])
NAMEN_ERFASSUNG = NAMEN_TEST + NAMEN_VORTEST
EIGENE_PRAEFIXE = tuple(r["runner_praefix"] for r in _RECHNER.values())


def ist_eigener_runner(name: str) -> bool:
    return name.startswith(EIGENE_PRAEFIXE)


def erfassung_regex() -> str:
    """Prometheus-Regex ueber alle Erfassungs-Runner, wie in ks_gruppen.rules.yml."""
    return "|".join(NAMEN_ERFASSUNG)
