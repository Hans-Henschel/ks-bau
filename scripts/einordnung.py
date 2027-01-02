#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Einordnungs-Kern (Ticket #1307, W-RG-2; seit #2916 nur noch die drei sicheren Werkzeug-Muster).

Plan: Bauplan SYS-DECISION-LAYER-01 (#903), Abschnitt W-RG-4,
Rueckbau: BAUPLAN_SYS-DECISION-LAYER-01_RB.md (RB-E10). Regeln: `loeschen`, `kern_regel_pfad`, `ziel_karte_feld`.
Tests: tests/test_einordnung.py. Entferntes: einordnung_entfallen.py (Skript-Archiv, decision_layer_rueckbau_2916).

  lade_regeln(pfad=None) -> list[dict]     liest scripts/einordnung_regeln.json (eine Regel-Datei)
  urteile(lage, regeln)  -> dict           rein: keine Ein-/Ausgabe, veraendert weder Lage noch Regeln
  protokolliere(lage, ergebnis, pfad)      haengt eine JSON-Zeile (UTF-8) an das Protokoll

Semantik: keine Regel trifft -> weiter. anhalten nur bei Regel-Fehler, unvollstaendiger Lage (Pflichtschluessel
fehlt, Typfehler) oder unbekannter Aktionsart. unklar = die Regel erkennt, dass ihr Information fehlt; sie liefert
`unklar` und das Urteil aus ihrem Feld `bei_unklar`. Rangfolge: anhalten > hans_jetzt > hans_gesammelt > weiter.

Regel-Felder: id, bedingung (art + Parameter), urteil, bei_unklar, quelle, beispiel, aktionsarten.

Der Kern ruft kein Modell und kein Netz.
"""
import functools
import hashlib
import json
import os
import re
from datetime import datetime, timezone

REGEL_DATEI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "einordnung_regeln.json")

# Rangfolge | Quelle: Plan W-RG-2 "Rangfolge anhalten > hans_jetzt > hans_gesammelt > weiter" |
# Folge: bei mehreren Treffern gewinnt das strengere Urteil.
RANG = {"weiter": 0, "hans_gesammelt": 1, "hans_jetzt": 2, "anhalten": 3}

# Pflichtfelder der Lage | Quelle: W-RG-4 E1 | Folge: fehlt eines, urteilt der Kern anhalten mit fehler.feld.
PFLICHT_JE_ART = {
    "werkzeug": ("aktionsart", "werkzeug", "pfade", "loescht", "ziel_karte_aenderung", "lesefehler"),
}
AKTIONSARTEN = tuple(PFLICHT_JE_ART)
WERKZEUGE = ("Bash", "PowerShell", "Edit", "Write", "MultiEdit")


class RegelFehler(Exception):
    """Eine Regel ist unbrauchbar (Form, Parameter, Muster)."""


# ------------------------------------------------------------------ Laden und Regelstand

def lade_regeln(pfad=None):
    with open(pfad or REGEL_DATEI, encoding="utf-8") as f:
        regeln = json.load(f)
    if not isinstance(regeln, list):
        raise ValueError("Regel-Datei muss eine Liste von Regeln sein")
    return regeln


def regelstand(regeln):
    """Hash ueber den Regel-Inhalt (sha256, kanonisches JSON)."""
    text = json.dumps(regeln, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=repr)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ Bedingungs-Arten
# Jede Art: (lage, bedingung, regeln_nach_id) -> None | "treffer" | "unklar".

@functools.lru_cache(maxsize=None)
def _muster(text):
    return re.compile(text, re.IGNORECASE)


def _liste(bed, schluessel, pflicht=True):
    wert = bed.get(schluessel)
    if wert is None and not pflicht:
        return []
    if not isinstance(wert, list) or not all(isinstance(m, str) for m in wert):
        raise RegelFehler("Parameter %r muss eine Liste von Mustern sein" % schluessel)
    return wert


def _art_feld_gesetzt(lage, bed, regeln):
    wert = lage[bed["feld"]]
    if wert is None:
        return "unklar"
    return "treffer" if wert is True or (isinstance(wert, list) and wert) else None


def pfad_unter(pfad, praefixe):
    """E2: Ordner-Praefix mit '/', sonst exakter Dateiname; keine zweite Liste."""
    pfad = pfad.replace("\\", "/").lower()
    return any(pfad.startswith(p.lower().replace("\\", "/")) if p.endswith(("/", "\\"))
               else pfad == p.lower().replace("\\", "/") for p in praefixe)


def _art_pfad_unter(lage, bed, regeln):
    return "treffer" if any(pfad_unter(p, _liste(bed, "praefixe")) for p in lage["pfade"]) else None


ARTEN = {
    "feld_gesetzt": _art_feld_gesetzt,
    "pfad_unter": _art_pfad_unter,
}


def _bewerte(lage, bed, regeln):
    art = bed.get("art") if isinstance(bed, dict) else None
    if art not in ARTEN:
        raise RegelFehler("unbekannte bedingung.art %r" % (art,))
    return ARTEN[art](lage, bed, regeln)


# ------------------------------------------------------------------ urteile

def _pruefe_regel(regel):
    if not isinstance(regel, dict):
        raise RegelFehler("Regel ist kein Objekt")
    for feld in ("id", "bedingung", "urteil", "bei_unklar"):
        if feld not in regel:
            raise RegelFehler("Feld %r fehlt" % feld)
    for feld in ("urteil", "bei_unklar"):
        if regel[feld] is not None and regel[feld] not in RANG:
            raise RegelFehler("Feld %r hat den Wert %r" % (feld, regel[feld]))
    if "aktionsarten" in regel:
        arten = regel["aktionsarten"]
        if not isinstance(arten, list) or any(a not in AKTIONSARTEN for a in arten):
            raise RegelFehler("aktionsarten muss eine Liste bekannter Aktionsarten sein")


def urteile(lage, regeln):
    """Ergebnis: urteil, treffer (Regel-IDs), unklar, unklar_regeln, fehler, regelstand."""
    ergebnis = {"urteil": "weiter", "treffer": [], "unklar": False, "unklar_regeln": [],
                "fehler": [], "regelstand": ""}
    try:
        ergebnis["regelstand"] = regelstand(regeln)
    except (TypeError, ValueError) as exc:
        ergebnis["regelstand"] = "nicht-berechenbar"
        ergebnis["fehler"].append({"regel": None, "grund": "Regelstand: %s" % exc})

    if not isinstance(lage, dict):
        ergebnis["fehler"].append({"feld": None, "grund": "Lage ist kein Objekt"})
    else:
        if "aktionsart" not in lage:
            ergebnis["fehler"].append({"feld": "aktionsart", "grund": "Pflichtschluessel fehlt"})
        elif lage["aktionsart"] not in AKTIONSARTEN:
            ergebnis["fehler"].append({"feld": "aktionsart", "grund": "unbekannte Aktionsart"})
        if ergebnis["fehler"]:
            ergebnis["urteil"] = "anhalten"
            return ergebnis
        for schluessel in PFLICHT_JE_ART[lage["aktionsart"]]:
            if schluessel not in lage:
                ergebnis["fehler"].append({"feld": schluessel, "grund": "Pflichtschluessel fehlt"})
        if not ergebnis["fehler"] and lage["aktionsart"] == "werkzeug":
            pruefungen = {
                "werkzeug": lage["werkzeug"] in WERKZEUGE,
                "pfade": isinstance(lage["pfade"], list) and all(isinstance(p, str) for p in lage["pfade"]),
                "loescht": lage["loescht"] is None or isinstance(lage["loescht"], list),
                "ziel_karte_aenderung": lage["ziel_karte_aenderung"] is None or type(lage["ziel_karte_aenderung"]) is bool,
            }
            for feld, ok in pruefungen.items():
                if not ok:
                    ergebnis["fehler"].append({"feld": feld, "grund": "unbekannter Wert oder falscher Typ"})
    if ergebnis["fehler"]:
        ergebnis["urteil"] = "anhalten"
        return ergebnis

    nach_id = {r["id"]: r for r in regeln if isinstance(r, dict) and "id" in r}
    rang = 0
    for regel in regeln:
        rid = regel.get("id") if isinstance(regel, dict) else None
        try:
            _pruefe_regel(regel)
            # E1: fehlendes Feld ist laut Regel-Schema nie werkzeug.
            if lage["aktionsart"] not in regel.get("aktionsarten", []):
                continue
            status = _bewerte(lage, regel["bedingung"], nach_id)
            if status is None:
                continue
            wert = regel["bei_unklar"] if status == "unklar" else regel["urteil"]
            if wert is None:
                raise RegelFehler("Status %r ohne Urteil in der Regel" % status)
        except Exception as exc:  # Regel-Fehler -> anhalten mit fehler.regel (Plan), nie still weiter
            ergebnis["fehler"].append({"regel": rid, "grund": "%s: %s" % (type(exc).__name__, exc)})
            continue
        ergebnis["treffer"].append(rid)
        if status == "unklar":
            ergebnis["unklar"] = True
            ergebnis["unklar_regeln"].append(rid)
        rang = max(rang, RANG[wert])

    if ergebnis["fehler"]:
        ergebnis["urteil"] = "anhalten"
    else:
        ergebnis["urteil"] = next(name for name, r in RANG.items() if r == rang)
    return ergebnis


# ------------------------------------------------------------------ Protokoll

def protokolliere(lage, ergebnis, pfad):
    """Haengt ein JSON-Objekt als eine Zeile an (UTF-8). Fehler beim Schreiben werden nicht verschluckt."""
    eintrag = {"zeit": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "lage": lage}
    for feld in ("urteil", "treffer", "unklar", "unklar_regeln", "fehler", "regelstand"):
        eintrag[feld] = ergebnis[feld]
    zeile = json.dumps(eintrag, ensure_ascii=False) + "\n"
    with open(os.fspath(pfad), "a", encoding="utf-8", newline="\n") as f:
        f.write(zeile)
