"""W3-E2 (#3451): nur Anzeige, nie Umordnung oder Ausschluss; E6 bleibt ausser Umfang.

Ablage: modell_hinweise.json ueber ablage_zustand (Schloss, atomar, fail-soft).
Schema der eintraege: stand, lauf_um, von, bis, min_faelle, hinweise, optional zellen.
Zellen enthalten modell, rolle, engine_rolle, aufgabenart, k, n, von, bis. Jeder Hinweis enthaelt
art, modell, rolle, engine_rolle, aufgabenart, k, n, von, bis und gegen (Liste aus
modell, quote, von, bis, n). Jeder Schreiblauf ersetzt den gesamten Inhalt.
"""
from __future__ import annotations

import sys
from collections import defaultdict
from datetime import datetime, timezone

import ablage_zustand

DATEI = "modell_hinweise.json"
"""Quelle: W3-E2 E-3; eigene Betriebsdatei, kein Netz beim Auswaehlen."""
ENGINE_ROLLE = {"pruefer-audit": "pruefer", "pruefer-plan": "pruefer",
                "kontra": "pruefer", "treue": "pruefer", "pruefer": "pruefer"}
"""Quelle: cli_adapter.TRACE_LAUF_ROLLEN / E-3; andere Rollen liefern keine Hinweise."""


def berechne(zellen, min_faelle):
    """Plan W-DAUERBEWERTUNG W3-E2, Vorschlags-Regel: paarweise fund_bestaetigt.

    Beide n >= min_faelle (Bericht.MIN_FAELLE = 30, Untergrenze 30-50 je Klasse);
    nur strikt getrennte fertige 95-%-Wilson-Bereiche aus quote(). Beruehrung
    ist Ueberlappung. Darunter/bei Ueberlappung kein Vorschlag, keine Poolung.
    Gruppe: gleiche Rolle und Aufgabenart; andere Quoten bleiben unberuehrt.
    """
    gruppen = defaultdict(list)
    for z in zellen:
        if z["rolle"] in ENGINE_ROLLE and z["trefferquote"]["n"] >= min_faelle:
            gruppen[z["rolle"], z["aufgabenart"]].append(z)
    hinweise = []
    for (rolle, art), gruppe in sorted(gruppen.items()):
        for z in sorted(gruppe, key=lambda z: z["modell"]):
            q = z["trefferquote"]
            for typ in ("abfall", "heraus"):
                gegen = []
                for andere in sorted(gruppe, key=lambda z: z["modell"]):
                    if andere["modell"] == z["modell"]:
                        continue
                    a = andere["trefferquote"]
                    getrennt = q["bis"] < a["von"] if typ == "abfall" else a["bis"] < q["von"]
                    if getrennt:
                        gegen.append({"modell": andere["modell"],
                                      **{f: a[f] for f in ("quote", "von", "bis", "n")}})
                if gegen:
                    hinweise.append({"art": typ, "modell": z["modell"], "rolle": rolle,
                                     "engine_rolle": ENGINE_ROLLE[rolle], "aufgabenart": art,
                                     **{f: q[f] for f in ("k", "n", "von", "bis")}, "gegen": gegen})
    return hinweise


def zellen_fuer_datei(zellen):
    """E19c 11.14.2: alle bewerteten Pruefer-Zellen, auch unter min_faelle.

    Wilson-Bereiche unveraendert aus dem Bericht; ohne Fall keine Quote.
    """
    return [{"modell": z["modell"], "rolle": z["rolle"],
             "engine_rolle": ENGINE_ROLLE[z["rolle"]], "aufgabenart": z["aufgabenart"],
             **{f: z["trefferquote"][f] for f in ("k", "n", "von", "bis")}}
            for z in sorted(zellen, key=lambda z: (z["rolle"], z["aufgabenart"], z["modell"]))
            if z["rolle"] in ENGINE_ROLLE and z["trefferquote"]["n"] >= 1]


def schreibe(hinweise, stand, von, bis, min_faelle, melder=None, lauf_um=None, zellen=None):
    """Ersetzt alle Eintraege unter dem Ablage-Schloss; Schreibfehler bleiben laut.

    zellen (E19c): optional additive Liste; None schreibt wie bisher ohne Feld.
    Jeder Lauf ersetzt auch alte Zellen, statt sie zu uebernehmen.
    lauf_um (#3483) | Wert: ISO-Zeitpunkt mit Zone, ohne Parameter
    datetime.now(timezone.utc) auf Sekunden | Quelle: Cockpit braucht die Lauf-Uhrzeit fuer
    das Alter der Datei | Folge: `stand` bleibt das Datum der Hinweis-Zeile, `lauf_um` kommt
    zusaetzlich hinzu; Leser, die es nicht kennen, ignorieren es.
    """
    if lauf_um is None:
        lauf_um = datetime.now(timezone.utc).isoformat(timespec="seconds")
    return ablage_zustand.aendere(
        DATEI, lambda _alt: {"stand": stand, "lauf_um": lauf_um, "von": von, "bis": bis,
                             "min_faelle": min_faelle, "hinweise": hinweise,
                             **({"zellen": zellen} if zellen is not None else {})}, melder)


def _quote(q):
    return f'{q["quote"] * 100:.0f} % [{q["von"] * 100:.0f}–{q["bis"] * 100:.0f}] n={q["n"]}'


def zeilen(geordnet, engine_rolle, praefix, melder=None):
    """Liest nur; exakte model-Kennung, niemals Mutation oder Sortierung der Kandidaten."""
    daten = ablage_zustand.lies(DATEI, melder)
    modelle = {k["model"] for k in geordnet}
    try:
        return _zeilen(daten, modelle, engine_rolle, praefix)
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
        # Die Datei ist eine Systemgrenze: auch lesbares JSON kann kaputte Inhalte tragen.
        melden = melder or (lambda text: sys.stderr.write(text + "\n"))
        melden(f"[modell_hinweise] WARNUNG: {DATEI} hat unbekannte Form ({exc}) - nur Anzeige entfaellt.")
        return []


def _zeilen(daten, modelle, engine_rolle, praefix):
    ausgabe = []
    for h in daten.get("hinweise", []):
        if h["engine_rolle"] != engine_rolle or h["modell"] not in modelle:
            continue
        if h["art"] not in ("abfall", "heraus"):
            raise ValueError("unbekannte Hinweis-Art")
        ort = f'{h["rolle"]} / {h["aufgabenart"]}'
        aussage = f"fällt in {ort} ab" if h["art"] == "abfall" else f"ragt in {ort} heraus"
        q = {**h, "quote": h["k"] / h["n"]}
        gegen = "; ".join(f'{g["modell"]} {_quote(g)}' for g in h["gegen"])
        ausgabe.append(
            f"{praefix} HINWEIS (Modell-Bericht, nur Anzeige, Reihenfolge unverändert): "
            f'{h["modell"]} {aussage} — Treffer {_quote(q)} gegen {gegen} '
            "(je Vergleichsmodell, Bereiche überlappen nicht); "
            f'Bericht-Stand {daten["stand"]}, Fenster {daten["von"]} bis {daten["bis"]}; '
            "Fassungen und Aufgaben nicht herausgerechnet. "
            "Auswahl-Verzerrung: nur beanstandete Fälle, verschiedene Aufgaben; "
            "Vorschlag zum Hinsehen, kein Urteil.")
    return ausgabe


def melde(geordnet, engine_rolle, praefix, melder):
    """Meldet die Zeilen ohne Rueckgabe einer Kandidatenliste."""
    for zeile in zeilen(geordnet, engine_rolle, praefix, melder):
        melder(zeile)
