#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""langfuse_modelle — Claude- und Tagespreise als Langfuse-Modelldefinitionen.

W-HARNESS-VERGLEICH E1 (#3583): `taeglich` liest alle je gesehenen Namen
(Huellen + Generationen), aktualisiert Preise und legt neue Preisversionen an.
Namensliste und Tagesbericht liegen in data/langfuse/. Quellen und Frische
stehen je Modell im Bericht; `preis_fehlt` ist nie eine Null-Definition.
Der bestehende Claude-Weg bleibt verfuegbar, versioniert nun ebenfalls.

W-LANGFUSE-DOPPEL-1 E5 (Bauplan SYS-TELEMETRIE-LANGFUSE-01, Karte
W-LANGFUSE-DOPPEL-1, B3 „Claude-Preise als eigene Modelldefinitionen").

AUFGABE
  Fuer jedes im Register gefuehrte Claude-Modell sicherstellen, dass die lokale
  Langfuse-Instanz eine Modelldefinition mit den Listenpreisen der
  Anthropic-Preisliste traegt — idempotent: zweimal laufen darf nichts doppeln.

MODELL-LISTE
  Aus `scripts/model_registry.py`, Familie „anthropic" (`FAMILIEN_ALLOWLIST`) —
  genau die dort gefuehrten Claude-Namen, keine zweite Namensliste hier.
  Fehlende Preise werden laut gemeldet; die uebrigen Modelle bleiben bearbeitbar.
  Alte Preiszeilen bleiben fuer die Abrechnung historischer Laeufe erhalten.

PREISE
  EINE Tabelle unten (`MODELLE`): je Modell und Stufe Eingabe, Ausgabe,
  Cache-Schreiben 5 min / 1 h und Cache-Lesen in USD pro 1 Mio Token — genau die
  Einheit der Quelle, damit die Tabelle ohne Umrechnung nachpruefbar bleibt.
  Je Modell stehen Quelle (URL) und Abruf-Datum. Nach USD je Token umgerechnet
  wird erst beim Senden.

API-FORM (gemessen an der laufenden Instanz, 2026-10-22, Langfuse 4.62.0 —
  nichts davon aus dem Gedaechtnis):
    GET  /api/public/models          Liste `{data, meta{page,limit,totalItems,totalPages}}`,
                                     Blaettern ueber `?page=&limit=`
    POST /api/public/models          anlegen (Body = CreateModelRequest)
    PUT  /api/public/models/{id}     ersetzen; NUR projekt-eigene Modelle —
                                     eingebaute (`isLangfuseManaged`) sind laut
                                     OpenAPI nicht aenderbar
  Preise stehen als `pricingTiers[].prices` (Schluessel -> USD JE TOKEN),
  `unit` ist Pflicht. Traegt eine eigene Definition denselben `modelName`,
  gewinnt sie laut SDK-Schema vor der eingebauten; die neueste passende
  startDate-Version gewinnt innerhalb der Klasse. E1 verwendet POST mit
  startDate (SDK-Parameter start_date), niemals PUT fuer Preisaenderungen.
  Die kontrollierte Live-Gegenprobe der Vorrang-Reihenfolge ist noch offen.

EXIT-VERTRAG
  0  alles wie erwartet (auch: nichts zu tun)
  1  Befund: Definition fehlt/doppelt, Preise weichen ab, oder eingebaute
     Definition weicht ab und ist nicht aenderbar; bei pruefen/anlegen auch
     freigegebenes Modell ohne Preiszeile (zeigen meldet es, Exit unveraendert)
  2  Aufruffehler: unbekannter Unterbefehl oder Pflicht-Variable fehlt
  3  Langfuse nicht erreichbar, Antwort unbrauchbar oder leeres Register
  Bei `taeglich` heisst 1 nur: echter Preis-Verlust (`preis_verloren`): ein Name
  aus `BEISPIELNAMEN` ist ohne Preis, oder ein Name mit Preis im letzten Bericht
  steht jetzt unter `preis_fehlt`. Sonstige Namen ohne Listenpreis: Exit 0.

BEFEHLE
  zeigen    nur lesen: was steht in Langfuse zu diesen Modellen
  pruefen   vergleichen und urteilen (Exit 0/1), schreibt nichts
  anlegen   fehlende anlegen, abweichende projekt-eigene aktualisieren;
            bestehende Tarifstufen werden dabei zusammengefuehrt — Stufen, die
            diese Tabelle nicht fuehrt, bleiben unangetastet erhalten
  taeglich  alle historischen Modellnamen plus neue Namen pruefen; Quellen
            abrufen, fehlende/abweichende Preisversionen mit startDate anlegen

FEHLER-AUSGABE
  Von einer API-Antwort erscheinen nur HTTP-Status und Fehlerklasse. Der
  Antwort-Rumpf und Kopfzeilen werden nie ausgegeben: sie koennen Zugangsdaten
  oder Adressen tragen und werden fuer keine Entscheidung gebraucht.
"""

from __future__ import annotations

import argparse
import base64
import copy
import json
import math
import re
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

_HIER = str(Path(__file__).resolve().parent)
_ROOT = str(Path(__file__).resolve().parents[1])
for _pfad in (_ROOT, _HIER):
    if _pfad in sys.path:
        sys.path.remove(_pfad)
    sys.path.insert(0, _pfad)

import model_registry


PREISQUELLE = "https://platform.claude.com/docs/en/about-claude/pricing"
"""Quelle JEDER Preiszeile unten (offizielle Anthropic-Preisliste, Abschnitt
„Model pricing"). Eine Quelle fuer alle Eintraege, weil alle am selben Tag aus
derselben Tabelle kamen; weicht spaeter ein Modell ab, bekommt es eine eigene
Zeile mit eigener Quelle und eigenem Datum."""

ABRUF_DATUM = "2026-10-22"
"""Wert: 2026-10-22 · Quelle: WebFetch dieser Sitzung auf PREISQUELLE ·
Konsequenz: die Preise gelten fuer Laeufe ab diesem Datum; eine spaetere
Preisaenderung wirkt erst, wenn diese Tabelle nachgezogen wird."""

#: Alle Preise in USD pro 1 Mio Token, so wie die Quelle sie nennt.
#: `stufen` ist die Reihenfolge der Langfuse-Tiers: die erste ist die
#: Standard-Stufe (isDefault, priority 0, keine Bedingung).
MODELLE = {
    "claude-opus-5-6": {
        "quelle": PREISQUELLE, "abruf": "2026-12-21",
        "stufen": [
            {"name": "Standard", "bedingung": None, "preise": {
                "eingabe": 4.0, "ausgabe": 20.0,
                "cache_lesen": 0.20,
                "cache_schreiben_5m": 5.0, "cache_schreiben_1h": 8.0}},
        ],
    },
    "claude-sonnet-5-6": {
        "quelle": PREISQUELLE, "abruf": "2026-12-21",
        "stufen": [
            {"name": "Standard", "bedingung": None, "preise": {
                "eingabe": 2.0, "ausgabe": 10.0,
                "cache_lesen": 0.10,
                "cache_schreiben_5m": 2.5, "cache_schreiben_1h": 4.0}},
        ],
    },
    "claude-opus-5-5": {
        "quelle": PREISQUELLE, "abruf": ABRUF_DATUM,
        # Alte Preise bleiben fuer preise_abrufen/taeglich erhalten, ohne Freigabe.
        "stufen": [
            {"name": "Standard", "bedingung": None, "preise": {
                "eingabe": 4.0, "ausgabe": 20.0,
                "cache_lesen": 0.20,
                "cache_schreiben_5m": 5.0, "cache_schreiben_1h": 8.0}},
        ],
    },
    "claude-sonnet-5-5": {
        "quelle": PREISQUELLE, "abruf": ABRUF_DATUM,
        "stufen": [
            {"name": "Standard", "bedingung": None, "preise": {
                "eingabe": 2.0, "ausgabe": 10.0,
                "cache_lesen": 0.10,
                "cache_schreiben_5m": 2.5, "cache_schreiben_1h": 4.0}},
        ],
    },
    "claude-haiku-5-5": {
        "quelle": PREISQUELLE, "abruf": ABRUF_DATUM,
        "stufen": [
            {"name": "Standard", "bedingung": None, "preise": {
                "eingabe": 0.10, "ausgabe": 0.50,
                "cache_lesen": 0.01,
                "cache_schreiben_5m": 0.125, "cache_schreiben_1h": 0.20}},
            # Die Preisliste rechnet Haiku 5.5 nach Prompt-Laenge ab: ueber
            # 100 000 Token gilt die hoehere Zeile. Die Bedingung ist die FORM
            # der eingebauten Definition (gemessen 2026-10-22): sie summiert die
            # Nutzungs-Schluessel, die auf `(input|prompt|cached)` passen.
            {"name": "Grosser Kontext (>100.000 Token)",
             "bedingung": {"usageDetailPattern": "(input|prompt|cached)",
                           "operator": "gt", "value": 100000,
                           "caseSensitive": False},
             "preise": {
                "eingabe": 0.50, "ausgabe": 2.50,
                "cache_lesen": 0.05,
                "cache_schreiben_5m": 0.625, "cache_schreiben_1h": 1.0}},
        ],
    },
}

#: Belegt, aber NICHT im Register — Orca-Verbrauch bepreisen, keine Definition:
#: ein Modell anzulegen, das keine Rolle fahren kann, waere toter Bestand.
#: W13 E8a-5: Quelle aller neuen Zeilen PREISQUELLE (offizielle Preisliste),
#: Abruf 2026-12-26 laut Bauauftrag; bestehende Preise bleiben unveraendert.
#: Wird bei jedem Lauf als Zeile genannt (kein stiller Ausschluss).
NUR_BELEGT = {
    # Quelle: PREISQUELLE, Abruf 2026-12-26; USD je Mio Token.
    "claude-opus-5": {"eingabe": 5.0, "ausgabe": 25.0, "cache_lesen": 0.50,
                       "cache_schreiben_5m": 6.25, "cache_schreiben_1h": 10.0},
    # Quelle: PREISQUELLE, Abruf 2026-12-26; USD je Mio Token.
    "claude-opus-4-8": {"eingabe": 5.0, "ausgabe": 25.0, "cache_lesen": 0.50,
                         "cache_schreiben_5m": 6.25, "cache_schreiben_1h": 10.0},
    # Quelle: PREISQUELLE, Abruf 2026-12-26; USD je Mio Token.
    "claude-opus-4-7": {"eingabe": 5.0, "ausgabe": 25.0, "cache_lesen": 0.50,
                         "cache_schreiben_5m": 6.25, "cache_schreiben_1h": 10.0},
    # Quelle: PREISQUELLE, Abruf 2026-12-26; USD je Mio Token.
    "claude-opus-4-6": {"eingabe": 5.0, "ausgabe": 25.0, "cache_lesen": 0.50,
                         "cache_schreiben_5m": 6.25, "cache_schreiben_1h": 10.0},
    # Quelle: PREISQUELLE, Abruf 2026-12-26; USD je Mio Token.
    "claude-sonnet-5": {"eingabe": 2.0, "ausgabe": 10.0, "cache_lesen": 0.20,
                         "cache_schreiben_5m": 2.5, "cache_schreiben_1h": 4.0},
    # Quelle: PREISQUELLE, Abruf 2026-12-26; USD je Mio Token.
    "claude-sonnet-4-6": {"eingabe": 3.0, "ausgabe": 15.0, "cache_lesen": 0.30,
                           "cache_schreiben_5m": 3.75, "cache_schreiben_1h": 6.0},
    # Quelle: PREISQUELLE, Abruf 2026-12-26; USD je Mio Token.
    "claude-haiku-4-5-20251001": {"eingabe": 1.0, "ausgabe": 5.0, "cache_lesen": 0.10,
                                 "cache_schreiben_5m": 1.25, "cache_schreiben_1h": 2.0},
    # Quelle: PREISQUELLE, Abruf 2026-12-26; USD je Mio Token.
    "claude-fable-5": {"eingabe": 10.0, "ausgabe": 50.0, "cache_lesen": 1.0,
                        "cache_schreiben_5m": 12.50, "cache_schreiben_1h": 20.0},
    # Quelle: PREISQUELLE, Abruf 2026-12-26; USD je Mio Token.
    "claude-fable-5-2": {"eingabe": 8.0, "ausgabe": 40.0, "cache_lesen": 0.20,
                          "cache_schreiben_5m": 10.0, "cache_schreiben_1h": 16.0},
    # Quelle: PREISQUELLE, Abruf 2026-12-26; USD je Mio Token.
    "claude-opus-4-5": {"eingabe": 5.0, "ausgabe": 25.0, "cache_lesen": 0.50,
                         "cache_schreiben_5m": 6.25, "cache_schreiben_1h": 10.0},
    # Quelle: PREISQUELLE, Abruf 2026-12-26; USD je Mio Token.
    "claude-haiku-4-5": {"eingabe": 1.0, "ausgabe": 5.0, "cache_lesen": 0.10,
                          "cache_schreiben_5m": 1.25, "cache_schreiben_1h": 2.0},
    "claude-fable-5-1": {"eingabe": 10.0, "ausgabe": 50.0, "cache_lesen": 0.25,
                         "cache_schreiben_5m": 12.50,
                         "cache_schreiben_1h": 20.0},
}

#: Die Preisfelder der Tabelle -> die Schluessel, die die laufende Instanz in
#: ihren Definitionen fuehrt (gemessen 2026-10-22 an `claude-haiku-5-5`).
#: Die Aliase zeigen alle auf denselben Preis; Langfuse rechnet je
#: Nutzungs-Schluessel, und der OTel-Weg des Collectors kann verschiedene
#: Schreibweisen liefern. `cache_creation_input_tokens` (ohne Dauer) traegt den
#: 5-Minuten-Preis — so haelt es die eingebaute Definition ebenfalls.
#: EINE Struktur fuer Erzeugen UND Vergleichen: `_abweichungen` leitet die
#: geprueften Schluessel aus dem erzeugten Satz ab, nicht aus einer zweiten
#: handgepflegten Liste — ein hier ergaenzter Schluessel wird automatisch
#: mitgeprueft.
PREIS_SCHLUESSEL = {
    "eingabe": ("input", "input_tokens"),
    "ausgabe": ("output", "output_tokens"),
    "cache_schreiben_5m": ("cache_creation_input_tokens", "input_cache_creation",
                           "input_cache_creation_5m"),
    "cache_schreiben_1h": ("input_cache_creation_1h",),
    "cache_lesen": ("cache_read_input_tokens", "input_cached_tokens",
                    "input_cache_read"),
}

UMGEBUNG = ("LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")
"""Nur NAMEN. Werte werden nie gelesen ausser fuer die Auth-Kopfzeile, nie
ausgegeben, nie geloggt, nie geschrieben."""

HTTP_ZEITGRENZE_S = 10.0
"""Wert: 10,0 s je Anfrage · Quelle: hier gesetzt (`urllib` kennt keine Vorgabe;
ohne Angabe haengt ein toter Dienst unbegrenzt) · Konsequenz: ein haengender
Langfuse-Dienst kostet hoechstens 10 s je Anfrage, dann Exit 3 mit Grund.
Kein Wiederholversuch: ein zweiter Anlauf gegen einen stummen Dienst bringt
keine neue Information und verschleiert den Ausfall."""

SEITENGROESSE = 100
"""Wert: 100 · Quelle: von der laufenden Instanz angenommen (`?limit=100`,
gemessen 2026-10-22; 187 Definitionen kamen in 2 Seiten) · Konsequenz: ein
kleinerer Wert waere mehr Verkehr, ein groesserer wird gekappt."""

MAX_SEITEN = 100
"""Wert: 100 · Quelle: hier gesetzt als Schleifen-Schutz gegen ein kaputtes
`meta.totalPages` · Konsequenz: mehr als 10 000 Definitionen brechen laut ab
(Exit 3), statt endlos zu blaettern."""

PREIS_TOLERANZ = 1e-9
"""Relativer Vergleichsmassstab fuer Preise · Quelle: hier gesetzt ·
Konsequenz: Gleichheit gilt bis auf ein Milliardstel; ein Preis, der sich erst
in der 10. Nachkommastelle unterscheidet, zaehlt als gleich. Absolut waere der
Massstab falsch, weil die Preise je Token zwischen 1e-8 und 5e-5 liegen."""


# --------------------------------------------------------------------------- #
# Zugang
# --------------------------------------------------------------------------- #
def _umgebung():
    """Die drei Pflicht-Variablen, oder None (mit lauter Meldung, Exit 2)."""
    fehlt = [name for name in UMGEBUNG if not os.environ.get(name, "").strip()]
    if fehlt:
        sys.stderr.write(
            "[LANGFUSE-MODELLE] Pflicht-Variable fehlt: %s — nichts gesendet.\n"
            % ", ".join(fehlt))
        return None
    return {name: os.environ[name].strip() for name in UMGEBUNG}


def _zugang_zeile():
    """Namen + gesetzt ja/nein. Nie ein Wert."""
    return "Zugang: " + " | ".join(
        "%s gesetzt: %s" % (name, "ja" if os.environ.get(name, "").strip() else "nein")
        for name in UMGEBUNG)


def _anfrage(methode, pfad, umg, koerper=None):
    """(status, antwort) — bei Netzfehler (None, None) mit lauter Zeile."""
    url = umg["LANGFUSE_BASE_URL"].rstrip("/") + pfad
    daten = json.dumps(koerper).encode("utf-8") if koerper is not None else None
    kopf = {"Authorization": "Basic " + base64.b64encode(
        ("%s:%s" % (umg["LANGFUSE_PUBLIC_KEY"],
                    umg["LANGFUSE_SECRET_KEY"])).encode("utf-8")).decode("ascii")}
    if daten is not None:
        kopf["Content-Type"] = "application/json"
    anfrage = urllib.request.Request(url, data=daten, headers=kopf, method=methode)  # noqa: S310 - Langfuse-Endpunkt aus eigener Umgebung
    try:
        with urllib.request.urlopen(anfrage, timeout=HTTP_ZEITGRENZE_S) as antwort:  # noqa: S310 - Langfuse-Endpunkt aus eigener Umgebung
            roh = antwort.read()
            return antwort.status, (json.loads(roh.decode("utf-8")) if roh else None)
    except urllib.error.HTTPError as exc:
        # Kein Antwort-Rumpf: er kann Zugangsdaten oder Adressen tragen und
        # wird fuer keine Entscheidung gebraucht. Nach aussen gehen nur
        # Status und Fehlerklasse (`_fehler_klasse`).
        return exc.code, None
    except Exception as exc:                                  # noqa: BLE001
        # Nur die Fehlerart: die Meldung kann die Adresse enthalten, nie einen Schluessel.
        sys.stderr.write("[LANGFUSE-MODELLE] %s %s fehlgeschlagen (%s).\n"
                         % (methode, pfad.split("?")[0], type(exc).__name__))
        return None, None


def _fehler_klasse(status):
    """Fehlerklasse aus dem HTTP-Status — nie der Antwort-Rumpf, nie eine
    Kopfzeile (beide koennen Zugangsdaten oder Adressen tragen)."""
    if status is None:
        return "Netzfehler"
    if status in (401, 403):
        return "Zugriff verweigert"
    if status == 404:
        return "nicht gefunden"
    if status in (400, 409, 422):
        return "Anfrage abgelehnt"
    if status == 429:
        return "zu viele Anfragen"
    if 500 <= status <= 599:
        return "Serverfehler"
    return "unerwarteter Status"


def _alle_definitionen(umg):
    """Alle Definitionen der Instanz, oder None bei Ausfall."""
    alle, seite = [], 1
    while True:
        status, antwort = _anfrage(
            "GET", "/api/public/models?page=%d&limit=%d" % (seite, SEITENGROESSE), umg)
        if status != 200 or not isinstance(antwort, dict):
            sys.stderr.write(
                "[LANGFUSE-MODELLE] Modelle nicht lesbar (HTTP %s) — Abbruch, "
                "nichts geaendert.\n" % status)
            return None
        alle.extend(antwort.get("data") or [])
        seiten = int((antwort.get("meta") or {}).get("totalPages") or 1)
        if seite >= seiten:
            return alle
        seite += 1
        if seite > MAX_SEITEN:
            sys.stderr.write(
                "[LANGFUSE-MODELLE] mehr als %d Seiten gemeldet — Abbruch statt "
                "Endlosschleife.\n" % MAX_SEITEN)
            return None


# --------------------------------------------------------------------------- #
# Register und Tabelle
# --------------------------------------------------------------------------- #
def _register_modelle(ohne_preis=None):
    """Freigegebene Namen mit Preis; optionale Befundliste fuer den Aufrufer."""
    try:
        namen = sorted(model_registry.FAMILIEN_ALLOWLIST.get("anthropic") or ())
    except model_registry._kartentabellen.ModellkarteError as exc:
        sys.stderr.write("[LANGFUSE-MODELLE] Modellkarte nicht lesbar: %s\n" % exc)
        return None
    if not namen:
        sys.stderr.write("[LANGFUSE-MODELLE] Register fuehrt keine "
                         "Anthropic-Modelle — Abbruch.\n")
        return None
    for name in namen:
        if name not in MODELLE:
            if ohne_preis is not None:
                ohne_preis.append(name)
            sys.stderr.write(
                "[LANGFUSE-MODELLE] HINWEIS: %s ohne Preiszeile — nur dieses Modell "
                "uebersprungen, keine Fantasie-Preise.\n" % name)
    mit_preis = [name for name in namen if name in MODELLE]
    if not mit_preis:
        sys.stderr.write("[LANGFUSE-MODELLE] Kein freigegebenes Modell mit Preis — Abbruch.\n")
        return None
    return mit_preis


# --------------------------------------------------------------------------- #
# Preise: Tabelle <-> Langfuse
# --------------------------------------------------------------------------- #
def _je_token(preis_pro_mio):
    return preis_pro_mio / 1000000.0


def _stufen_preise(preise):
    """USD je Token unter ALLEN Schluesseln der laufenden Instanz."""
    return {schluessel: _je_token(preise[feld])
            for feld, schluessel_liste in PREIS_SCHLUESSEL.items()
            for schluessel in schluessel_liste if feld in preise}


def _muster(name):
    """Match-Muster der eingebauten Definition (gemessen 2026-10-22)."""
    return (r"(?i)^((anthropic\/)?%(n)s|(eu\.|us\.|apac\.|au\.|jp\.|global\.)?"
            r"anthropic\.%(n)s(-v1(:0)?)?)$" % {"n": name})


def _stufe_koerper(erwartung, rang):
    """Eine von dieser Tabelle gefuehrte Stufe in CreateModelRequest-Form."""
    bedingung = erwartung["bedingung"]
    return {
        "name": erwartung["name"],
        "isDefault": bedingung is None,
        "priority": rang,
        "conditions": [] if bedingung is None else [dict(bedingung)],
        "prices": _stufen_preise(erwartung["preise"]),
    }


#: Felder, die eine Tarifstufe im Anfrage-Koerper traegt. Antwort-Felder der
#: Instanz (z. B. `id`) gehoeren nicht dazu und werden beim Zusammenfuehren
#: nicht zurueckgesendet.
_FREMD_FELDER = ("name", "isDefault", "priority", "conditions", "prices")


def _fremde_stufe(stufe, preis_schluessel=None):
    """Fremder Tier; optional auf den Default-Schluesselsatz projiziert.

    Preise nur aus derselben Stufe ableiten (bekannte Aliase), niemals aus
    Default-Preisen. Ohne Projektion bleibt der alte Claude-Weg unveraendert.
    """
    tier = {feld: copy.deepcopy(stufe[feld]) for feld in _FREMD_FELDER
            if feld in stufe}
    if preis_schluessel is not None:
        preise = _flache_preise(stufe)
        neu = {}
        for key in sorted(preis_schluessel):
            if key in preise:
                neu[key] = preise[key]
                continue
            gruppe = next((g for g in PREIS_SCHLUESSEL.values() if key in g), ())
            werte = [preise[k] for k in gruppe if k in preise]
            if not werte or any(w != werte[0] for w in werte):
                raise PreisAbgleichFehler(
                    "Preis-Schluessel %s in fremder Stufe %s nicht eindeutig ableitbar; kein POST"
                    % (key, tier.get("name")))
            neu[key] = werte[0]
        tier["prices"] = neu
    return tier


def _zuordnung(name, ist_stufen):
    """[(erwartung, gefundene Stufe|None)] in der Reihenfolge der Tabelle.

    EINE Zuordnung fuer Vergleich (`_vergleich`) und Zusammenfuehren
    (`_koerper`): was hier als Treffer gilt, wird verglichen UND ersetzt;
    alles andere ist fremd und bleibt unangetastet."""
    return [(erwartung, _stufe_zu_erwartung(ist_stufen, erwartung))
            for erwartung in MODELLE[name]["stufen"]]


def _koerper(name, vorhanden=None):
    """CreateModelRequest. `vorhanden`: bestehende Definition, deren
    Match-Muster unangetastet bleibt (sonst aenderte ein Update still, welche
    Modellnamen treffen) und deren FREMDE Stufen erhalten bleiben: Ausgangspunkt
    ist der bestehende Stufensatz, nur die von dieser Tabelle gefuehrten Stufen
    werden ersetzt oder ergaenzt. Kein PUT entfernt eine fremde Stufe."""
    muster = (vorhanden or {}).get("matchPattern") or _muster(name)
    ist_stufen = _stufen(vorhanden) if vorhanden else []
    zuordnung = _zuordnung(name, ist_stufen)
    ersatz = {id(treffer): _stufe_koerper(erwartung, rang)
              for rang, (erwartung, treffer) in enumerate(zuordnung)
              if treffer is not None}
    stufen = []
    for stufe in ist_stufen:
        neu = ersatz.get(id(stufe))
        stufen.append(neu if neu is not None else _fremde_stufe(stufe))
    for rang, (erwartung, treffer) in enumerate(zuordnung):
        if treffer is None:
            stufen.append(_stufe_koerper(erwartung, rang))
    return {"modelName": name, "matchPattern": muster, "unit": "TOKENS",
            "pricingTiers": stufen}


def _flache_preise(definition):
    """Die Preis-Map einer Definition (Tier-Form flach; Altform {key:{price}})."""
    roh = definition.get("prices") or {}
    flach = {}
    for schluessel, wert in roh.items():
        flach[schluessel] = wert.get("price") if isinstance(wert, dict) else wert
    return flach


def _stufen(definition):
    """Die Tiers einer Definition; Altbestand ohne Tiers wird zur Standard-Stufe."""
    stufen = definition.get("pricingTiers") or []
    if stufen:
        return stufen
    flach = _flache_preise(definition)
    if not flach:
        return []
    return [{"name": "Standard", "isDefault": True, "priority": 0,
             "conditions": [], "prices": flach}]


def _standard_stufe(stufen):
    for stufe in stufen:
        if stufe.get("isDefault"):
            return stufe
    for stufe in stufen:
        if int(stufe.get("priority") or 0) == 0:
            return stufe
    return None


def _bedingung_passt(ist, soll):
    if ist.get("usageDetailPattern") != soll["usageDetailPattern"]:
        return False
    if ist.get("operator") != soll["operator"]:
        return False
    return float(ist.get("value", 0)) == float(soll["value"])


def _stufe_zu_erwartung(stufen, erwartung):
    if erwartung["bedingung"] is None:
        return _standard_stufe(stufen)
    for stufe in stufen:
        for bedingung in stufe.get("conditions") or ():
            if _bedingung_passt(bedingung, erwartung["bedingung"]):
                return stufe
    return None


def _gleich(ist, soll):
    if ist is None:
        return False
    if soll == 0:
        return float(ist) == 0.0
    return abs(float(ist) - float(soll)) <= PREIS_TOLERANZ * abs(float(soll))


def _abweichungen(ist_preise, soll_preise):
    """[(Schluessel, ist, soll)] — JEDER Schluessel, den der Soll-Satz traegt.

    Die Schluessel-Menge kommt aus dem erzeugten Preissatz selbst (keine zweite
    Liste): ein in `_stufen_preise` ergaenzter Schluessel ist automatisch
    mitgeprueft. Fehlt ein Schluessel auf einer Seite, ist das eine Abweichung —
    nie Gleichheit. Schluessel, die nur die Instanz fuehrt, werden ebenfalls
    gemeldet: sie waeren sonst ungeprueft."""
    raus = []
    schluessel = list(soll_preise) + [s for s in ist_preise if s not in soll_preise]
    for s in schluessel:
        ist, soll = ist_preise.get(s), soll_preise.get(s)
        if ist is None or soll is None or not _gleich(ist, soll):
            raus.append((s, ist, soll))
    return raus


def _preis_wert(wert):
    """Zahl oder „fehlt" — nie ein roher Antwort-Rumpf."""
    return "fehlt" if wert is None else "%.10g" % float(wert)


def _vergleich(name, definition):
    """(ok, zeilen) — Vergleich EINER Definition gegen die Tabelle."""
    zeilen, ok = [], True
    ist_stufen = _stufen(definition)
    benutzt = set()
    for erwartung, treffer in _zuordnung(name, ist_stufen):
        if treffer is None:
            ok = False
            zeilen.append("  Stufe fehlt: %s" % erwartung["name"])
            continue
        benutzt.add(id(treffer))
        abw = _abweichungen(_flache_preise(treffer),
                            _stufen_preise(erwartung["preise"]))
        if abw:
            ok = False
            for schluessel, ist, soll in abw:
                zeilen.append("  Stufe %s / %s: ist %s, soll %s"
                              % (erwartung["name"], schluessel,
                                 _preis_wert(ist), _preis_wert(soll)))
    for stufe in ist_stufen:
        if id(stufe) not in benutzt and not stufe.get("isDefault"):
            # Kein Fehler: eine zusaetzliche Stufe der Instanz ist Information,
            # die ein Update zerstoeren wuerde. Sie wird nur benannt.
            zeilen.append("  zusaetzliche Stufe in Langfuse (nicht in dieser "
                          "Tabelle): %s" % stufe.get("name"))
    return ok, zeilen


def _preis_zeile(preise):
    """Tabelle in USD je 1 Mio Token — die Einheit der Quelle."""
    return ("E %.4g | A %.4g | L %.4g | S5 %.4g | S1 %.4g"
            % (preise["eingabe"], preise["ausgabe"], preise["cache_lesen"],
               preise["cache_schreiben_5m"], preise["cache_schreiben_1h"]))


def _langfuse_zeile(preise_je_token):
    """Preise einer Langfuse-Definition, zurueckgerechnet auf USD je 1 Mio Token.

    So steht in der Ausgabe dieselbe Einheit wie in der Quelle — nachpruefbar
    ohne Kopfrechnen. Fehlt ein Schluessel, steht dort 0 (die Abweichung selbst
    meldet `_vergleich` namentlich)."""
    def mio(schluessel):
        return (preise_je_token.get(schluessel) or 0) * 1000000.0
    return ("E %.4g | A %.4g | L %.4g | S5 %.4g | S1 %.4g"
            % (mio("input"), mio("output"), mio("cache_read_input_tokens"),
               mio("input_cache_creation_5m"), mio("input_cache_creation_1h")))


# --------------------------------------------------------------------------- #
# Befehle
# --------------------------------------------------------------------------- #
def _kopf():
    print("[LANGFUSE-MODELLE] Quelle: %s | Abruf: %s" % (PREISQUELLE, ABRUF_DATUM))
    print("[LANGFUSE-MODELLE] %s" % _zugang_zeile())
    for name, preise in sorted(NUR_BELEGT.items()):
        print("[LANGFUSE-MODELLE] %s: Preise belegt (%s), aber NICHT im Register "
              "- keine Definition angelegt." % (name, _preis_zeile(preise)))


def _definitionen(name, alle):
    """Aktive Version; historische Preisdefinitionen sind keine Dubletten."""
    jetzt = datetime.now(timezone.utc).isoformat()
    treffer = [m for m in alle if m.get("modelName") == name
               and (m.get("startDate") or "") <= jetzt]
    if not treffer:
        return []
    rang = lambda m: (not m.get("isLangfuseManaged", False), m.get("startDate") or "")
    bester = max(map(rang, treffer))
    return [m for m in treffer if rang(m) == bester]


def _pruefen(umg, namen, ohne_preis=()):
    alle = _alle_definitionen(umg)
    if alle is None:
        return 3
    befunde = 0
    for name in namen:
        defs = _definitionen(name, alle)
        if not defs:
            befunde += 1
            print("%-24s FEHLT      keine Definition" % name)
            continue
        if len(defs) > 1:
            befunde += 1
            print("%-24s DOPPELT    %d Definitionen - Vorrang waere still"
                  % (name, len(defs)))
            continue
        definition = defs[0]
        ok, zeilen = _vergleich(name, definition)
        stufe = _standard_stufe(_stufen(definition))
        print("%-24s %-10s %-14s %s"
              % (name,
                 "eingebaut" if definition.get("isLangfuseManaged") else "eigen",
                 "deckungsgleich" if ok else "ABWEICHUNG",
                 _langfuse_zeile(_flache_preise(stufe)) if stufe else "keine Preise"))
        for zeile in zeilen:
            print(zeile)
        if not ok:
            befunde += 1
    print("Ergebnis: %d von %d deckungsgleich."
          % (len(namen) - befunde, len(namen) + len(ohne_preis)))
    return 0 if befunde == 0 and not ohne_preis else 1


def _zeigen(umg, namen, ohne_preis=()):
    alle = _alle_definitionen(umg)
    if alle is None:
        return 3
    print("Definitionen in Langfuse gesamt: %d" % len(alle))
    for name in ohne_preis:
        print("%-24s OHNE PREISZEILE (uebersprungen)" % name)
    for name in namen:
        defs = _definitionen(name, alle)
        if not defs:
            print("%-24s (keine)" % name)
            continue
        for definition in defs:
            stufe = _standard_stufe(_stufen(definition))
            print("%-24s %-10s %-36s %s"
                  % (name,
                     "eingebaut" if definition.get("isLangfuseManaged") else "eigen",
                     definition.get("matchPattern", ""),
                     _langfuse_zeile(_flache_preise(stufe)) if stufe else "keine Preise"))
    return 0


def _anlegen(umg, namen, ohne_preis=()):
    alle = _alle_definitionen(umg)
    if alle is None:
        return 3
    vorher = len(alle)
    angelegt = aktualisiert = unveraendert = 0
    befunde = len(ohne_preis)
    for name in ohne_preis:
        print("%-24s OHNE PREISZEILE (uebersprungen)" % name)
    for name in namen:
        defs = _definitionen(name, alle)
        if len(defs) > 1:
            befunde += 1
            print("%-24s DOPPELT    %d Definitionen - nichts angefasst"
                  % (name, len(defs)))
            continue
        if not defs:
            koerper = _koerper(name)
            _preis_schluessel_pruefen(koerper)
            status, _ = _anfrage("POST", "/api/public/models", umg, koerper)
            if status in (200, 201):
                angelegt += 1
                print("%-24s ANGELEGT" % name)
            else:
                befunde += 1
                print("%-24s ANLEGEN FEHLGESCHLAGEN (HTTP %s, %s)"
                      % (name, status, _fehler_klasse(status)))
            continue
        definition = defs[0]
        ok, zeilen = _vergleich(name, definition)
        if ok:
            unveraendert += 1
            print("%-24s UNVERAENDERT (Preise deckungsgleich)" % name)
            continue
        # Auch der bisherige Claude-Befehl versioniert, statt Preise alter
        # Definitionen per PUT zu veraendern. Fremde Stufen bleiben erhalten.
        koerper = _koerper(name, definition)
        koerper["startDate"] = datetime.now(timezone.utc).isoformat()
        _preis_schluessel_pruefen(koerper)
        status, _ = _anfrage("POST", "/api/public/models", umg, koerper)
        if status in (200, 201):
            aktualisiert += 1
            print("%-24s AKTUALISIERT" % name)
            for zeile in zeilen:
                print(zeile)
        else:
            befunde += 1
            print("%-24s AKTUALISIEREN FEHLGESCHLAGEN (HTTP %s, %s)"
                  % (name, status, _fehler_klasse(status)))
    nachher = _alle_definitionen(umg)
    if nachher is None:
        return 3
    print("Definitionen: %d vorher, %d nachher | angelegt %d | aktualisiert %d | "
          "unveraendert %d | Befunde %d"
          % (vorher, len(nachher), angelegt, aktualisiert, unveraendert, befunde))
    return 0 if befunde == 0 else 1


def main(argv=None):
    zerleger = argparse.ArgumentParser(
        description="Claude-Modelldefinitionen mit Preisen in Langfuse halten.")
    zerleger.add_argument("befehl", choices=("zeigen", "pruefen", "anlegen", "taeglich"))
    zerleger.add_argument("--namensliste", type=Path, default=NAMEN_DATEI)
    zerleger.add_argument("--bericht", type=Path, default=PREIS_BERICHT)
    args = zerleger.parse_args(argv)
    if args.befehl == "taeglich":
        return taeglich(args.namensliste, args.bericht)

    ohne_preis = []
    namen = _register_modelle(ohne_preis)
    if namen is None:
        return 3
    umg = _umgebung()
    if umg is None:
        return 2
    _kopf()
    if args.befehl == "pruefen":
        return _pruefen(umg, namen, ohne_preis)
    return {"zeigen": _zeigen, "anlegen": _anlegen}[args.befehl](umg, namen, ohne_preis)


# --------------------------------------------------------------------------- #
# W-HARNESS-VERGLEICH E1: alle gesehenen Namen, Tagespreise und Versionen.
# --------------------------------------------------------------------------- #
OPENCODE_URL = "https://opencode.ai/inference/v1/models"
MODELSDEV_URL = "https://models.dev/api.json"
MOAT_URL = "https://commandcode.ai/moat"
PREISABRUF_USER_AGENT = "ks-preisabruf/1.0"
# Wert: generischer Name ks-preisabruf/1.0 ohne persoenliche Daten.
# Quelle: Router-Messung 2026-12-08: ohne Kopf 403, mit diesem Kopf 200
# bei allen drei Preisquellen. Konsequenz: jeder Preisabruf sendet diesen Kopf;
# kuenftige Bot-Sperren bleiben laut als "Preisquelle nicht lesbar" sichtbar.
DATEN_ORDNER = Path(__file__).resolve().parents[1] / "data/langfuse"
NAMEN_DATEI = DATEN_ORDNER / "modellnamen.json"
PREIS_BERICHT = DATEN_ORDNER / "preise_tagesbericht.json"
FRISCHE_TAGE = 2  # Plan B5: BAUCH; Warnung, kein Abbruch.


class PreisAbgleichFehler(RuntimeError):
    """Ein Schreibfehler stoppt den Abgleich vor dem naechsten POST."""


def _speichern(pfad, daten):
    from utils import atomic_write_text, validate_code_write
    atomic_write_text(pfad, json.dumps(daten, ensure_ascii=True, indent=2) + "\n",
                      caller_hint="3583 E1")
    pruefung = validate_code_write(pfad)
    if not pruefung["ok"]:
        raise PreisAbgleichFehler(pruefung["error"])


def _oeffentlich_holen(url):
    """Nur oeffentliche Preisquellen, keine Authentifizierung, keine Lauf-Stoppuhr."""
    # 10 s Socket-Inaktivitaet wie Langfuse-HTTP (HTTP_ZEITGRENZE_S):
    # Audit Runde 1: haengende Quelle blockiert sonst jeden Tagesbericht.
    # Keine Gesamt-Laufzeitgrenze; empfangene Bytes sind Lebenszeichen.
    anfrage = urllib.request.Request(url, headers={"User-Agent": PREISABRUF_USER_AGENT})  # noqa: S310 - Feste oeffentliche Preisquellen OPENCODE_URL, MODELSDEV_URL und MOAT_URL
    with urllib.request.urlopen(anfrage, timeout=HTTP_ZEITGRENZE_S) as antwort:  # noqa: S310 - Feste oeffentliche Preisquellen OPENCODE_URL, MODELSDEV_URL und MOAT_URL
        text = antwort.read().decode("utf-8")
    return text if url == MOAT_URL else json.loads(text)


class _SeitenText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.teile = []
        self.auslassen = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.auslassen += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.auslassen -= 1

    def handle_data(self, text):
        if not self.auslassen:
            self.teile.append(text)


def _moat_preise(html, modellname):
    parser = _SeitenText()
    parser.feed(html)
    text = " ".join(" ".join(parser.teile).split())
    # Modelle werden am sichtbaren Katalog-Namen erkannt, nicht an Spaltenpositionen.
    name = r"[\s-]*".join(re.escape(t) for t in re.split(r"[\s-]+", modellname))
    zahl = r"\$([0-9]+(?:\.[0-9]+)?)"
    treffer = re.search(name + r"\s+save\s+\d+%\s+in\s+" + zahl
                        + r"\s+out\s+" + zahl + r"\s+cache\s+" + zahl,
                        text, re.IGNORECASE)
    if not treffer:
        return None
    return dict(zip(("eingabe", "ausgabe", "cache_lesen"),
                    (float(x) for x in treffer.groups())))


def _gueltige_preise(preise):
    # Keine Null-Definitionen fuer Free-/Testnamen oder unbekannte Preise.
    return (all(k in preise for k in ("eingabe", "ausgabe"))
            and all(isinstance(v, (int, float)) and math.isfinite(v) and v > 0
                    for v in preise.values()))


def _kosten_felder(cost):
    return {de: float(cost[en]) for en, de in
            (("input", "eingabe"), ("output", "ausgabe"),
             ("cache_read", "cache_lesen"), ("cache_write", "cache_schreiben_5m"))
            if en in cost and cost[en] is not None}


def _text_felder(text):
    preise = {}
    for feld, richtung in (("eingabe", "input"), ("ausgabe", "output")):
        if "price" in text.get(richtung, {}):
            preise[feld] = float(text[richtung]["price"])
    cache = text.get("input", {}).get("cache", {})
    if cache.get("read") is not None:
        preise["cache_lesen"] = float(cache["read"])
    write = cache.get("write")
    if isinstance(write, dict):
        # Dauer nicht in Claude-5m/1h umetikettieren! Originale Quell-Schluessel.
        for dauer, wert in write.items():
            preise["input_cache_creation_" + dauer] = float(wert)
    elif write is not None:
        preise["input_cache_creation"] = float(write)
    return preise


def _preis_eintrag(preise, datum, quelle, art="liste", kontext=None):
    if not _gueltige_preise(preise):
        return None
    stufen = [{"name": "Standard", "bedingung": None, "preise": preise}]
    for schwelle, hoch in kontext or []:
        if not _gueltige_preise(hoch):
            raise ValueError("Kontextpreis fehlt")
        stufen.append({"name": "Kontext > %d" % schwelle,
                       "bedingung": {"usageDetailPattern": "(input|prompt|cached)",
                                     "operator": "gt", "value": schwelle,
                                     "caseSensitive": False}, "preise": hoch})
    return {"abruf_datum": datum, "quelle": quelle, "preis_quelle": art, "stufen": stufen}


def preise_abrufen(*, holen=None, jetzt=None, ausfaelle=None):
    """USD/Mio aus echten Quellformen; service_tier/multipliers bleiben unbenutzt.

    Systemgrenzen-Ausfaelle sind laut. Kein Modell-Lauf wird dadurch abgebrochen.
    Claude bleibt unveraendert in MODELLE; sein echtes Abrufdatum bleibt erhalten.
    """
    holen = holen or _oeffentlich_holen
    jetzt = jetzt or datetime.now(timezone.utc)
    datum = jetzt.date().isoformat()
    ergebnis = {}
    for name, info in MODELLE.items():
        eintrag = {"abruf_datum": info["abruf"], "quelle": info["quelle"],
                   "preis_quelle": "liste", "stufen": copy.deepcopy(info["stufen"])}
        for alias in (name, "claude/" + name, "anthropic/" + name):
            ergebnis[alias] = eintrag
    for url in (MODELSDEV_URL, OPENCODE_URL, MOAT_URL):
        try:
            daten = holen(url)
            if url == MODELSDEV_URL:
                for anbieter, katalog in daten.items():
                    if anbieter == "opencode":
                        continue  # Zen ausschliesslich aus OPENCODE_URL, kein stiller Ersatz.
                    for name, modell in katalog.get("models", {}).items():
                        # Claude bleibt laut E1 in MODELLE, auch wenn der volle
                        # models.dev-Katalog denselben Anthropic-Alias fuehrt.
                        if name in MODELLE and anbieter in ("anthropic", "claude"):
                            continue
                        try:
                            cost = modell.get("cost", {})
                            kontext = [(t["tier"]["size"], _kosten_felder(t))
                                       for t in cost.get("tiers", [])
                                       if t.get("tier", {}).get("type") == "context"]
                            info = _preis_eintrag(_kosten_felder(cost), datum, url, kontext=kontext)
                            if info:
                                info["katalog_name"] = modell.get("name", name)
                                ergebnis[anbieter + "/" + name] = info
                        except (TypeError, ValueError, KeyError):
                            print("preis_fehlt %s/%s Quelle %s: Parser-Fehler" % (anbieter, name, url), flush=True)
            elif url == OPENCODE_URL:
                for modell in daten["data"]:
                    name = "opencode/" + modell["id"]
                    try:
                        text = modell.get("cost", {}).get("text", {})
                        schwellen = sorted({o["when"]["context"]["gt"]
                                            for r in ("input", "output")
                                            for o in text.get(r, {}).get("overrides", [])
                                            if "context" in o.get("when", {})})
                        kontext = []
                        for schwelle in schwellen:
                            hoch = copy.deepcopy(text)
                            for richtung in ("input", "output"):
                                for o in text.get(richtung, {}).get("overrides", []):
                                    if o.get("when", {}).get("context", {}).get("gt") == schwelle:
                                        hoch[richtung].update({k: v for k, v in o.items() if k != "when"})
                            kontext.append((schwelle, _text_felder(hoch)))
                        info = _preis_eintrag(_text_felder(text), datum, url, kontext=kontext)
                        if info:
                            ergebnis[name] = info
                        else:
                            ergebnis.pop(name, None)
                            print("preis_fehlt %s Quelle %s: kein positiver Listenpreis" % (name, url), flush=True)
                    except (TypeError, ValueError, KeyError):
                        ergebnis.pop(name, None)
                        print("preis_fehlt %s Quelle %s: Parser-Fehler" % (name, url), flush=True)
            else:
                for name, info in list(ergebnis.items()):
                    if not name.startswith("commandcode/"):
                        continue
                    moat = _moat_preise(daten, info["katalog_name"])
                    if moat and _gueltige_preise(moat):
                        ergebnis[name] = _preis_eintrag(moat, datum, MOAT_URL, "moat")
                    else:
                        print("Moat Zeile nicht gefunden: %s; Rueckfall Listenpreis (liste)" % name, flush=True)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            if ausfaelle is not None:
                ausfaelle.append(url)
            print("Preisquelle nicht lesbar: %s (%s); %s" %
                  (url, type(exc).__name__, "Rueckfall Listenpreis (liste)" if url == MOAT_URL else "preis_fehlt pruefen"), flush=True)
    # Belegte Plugin-Namen (e0_vorab_kostenherkunft.md), nicht Command-Code:
    for alias, zen in OPENCODE_KIND_ALIASE.items():
        if zen in ergebnis:
            ergebnis[alias] = ergebnis[zen]
    for hinweis in frische_hinweise(ergebnis, jetzt):
        print("WARN Preisalter: %s %s (%s)" %
              (hinweis["modell"], hinweis["abruf_datum"], hinweis["art"]), flush=True)
    print("Standard-Listenpreis: multipliers/service_tier nicht angewandt.", flush=True)
    return ergebnis


# Beispiel 1 ist eine taegliche Zusicherung, auch vor der ersten Beobachtung.
BEISPIELNAMEN = ("opencode/gpt-6.1-sol", "opencode-go/deepseek-v4.1-flash",
                 "commandcode/z-ai/glm-5.3-flash")
OPENCODE_KIND_ALIASE = {"z-ai/glm-5.3-flash": "opencode/glm-5.3-flash",
                        "deepseek/deepseek-v4.1-flash": "opencode/deepseek-v4.1-flash"}


def erwartete_preisquelle(name):
    if name.startswith("opencode/") or name in OPENCODE_KIND_ALIASE:
        return OPENCODE_URL
    if name.startswith("commandcode/"):
        return MOAT_URL + " / Rueckfall " + MODELSDEV_URL + " (Anbieter commandcode)"
    if name.startswith(("claude/", "anthropic/")) or name in MODELLE:
        return PREISQUELLE
    return MODELSDEV_URL + " (Anbieter %s)" % name.split("/")[0]


def frische_hinweise(katalog, jetzt):
    """Statisches Claude-Quelldatum getrennt von einem taeglichen Abrufausfall."""
    hinweise = []
    for name, info in katalog.items():
        if (jetzt.date() - datetime.fromisoformat(info["abruf_datum"]).date()).days > FRISCHE_TAGE:
            hinweise.append({"modell": name, "abruf_datum": info["abruf_datum"],
                             "quelle": info["quelle"],
                             "art": "statische_claude_tabelle" if info["quelle"] == PREISQUELLE
                             else "abruf_veraltet"})
    return hinweise


def preise_fuer_namen(namen, katalog):
    preise, fehlt = {}, []
    for name, zaehlung in sorted(namen.items()):
        info = katalog.get(name)
        if info is not None:
            preise[name] = info
        else:
            z = {"modell": name, "huellen": zaehlung["huellen"],
                 "quelle": erwartete_preisquelle(name), "preis_quelle": "fehlt"}
            fehlt.append(z)
            print("preis_fehlt %s Huellen=%d Quelle=%s" % (name, z["huellen"], z["quelle"]), flush=True)
    return {"preise": preise, "preis_fehlt": fehlt}


def beobachtungen_holen(von, bis):
    """V2 Cursor: ganze Historie beim Erstlauf, sonst Startzeit-Wasserstand.

    SDK 5.0.2 belegt fromStartTime/toStartTime; createdAt ist KEIN belegter
    Filter. Nachtraegliche Altimporte erfasst namensliste_aktualisieren
    durch einen automatischen Gesamtlauf alle 7 Tage (BAUCH, Router-Urteil).
    Keine Seitenobergrenze; wiederholter Cursor meldet API-Fehler statt Abschneiden.
    """
    from scripts import spuren_backend as sb
    params = {"fields": "core,basic,time,metadata,usage,model", "limit": SEITENGROESSE,
              "toStartTime": bis}
    if von:
        params["fromStartTime"] = von
    cursor, gesehen = None, set()
    while True:
        if cursor:
            params["cursor"] = cursor
        try:
            antwort = sb._anfrage("GET", "/api/public/v2/observations", params)
        except sb.SpurenBackendFehler as exc:
            raise PreisAbgleichFehler(str(exc)) from None
        if not isinstance(antwort, dict) or not isinstance(antwort.get("data"), list):
            raise PreisAbgleichFehler("V2 observations: data-Liste fehlt")
        print("Langfuse gelesen: %d Beobachtungen" % len(antwort["data"]), flush=True)
        yield from antwort["data"]
        cursor = (antwort.get("meta") or {}).get("cursor")
        if not cursor:
            return
        if cursor in gesehen:
            raise PreisAbgleichFehler("V2 observations: Cursor wiederholt")
        gesehen.add(cursor)


def modellname(beob):
    meta = beob.get("metadata") or {}
    return (beob.get("model") or meta.get("modell") or meta.get("model")
            or meta.get("attributes.langsmith.metadata.modell")
            or meta.get("attributes.langsmith.metadata.model"))


def namensliste_aktualisieren(pfad, bis, lesen=None):
    """Transaktional: Wasserstand erst nach vollstaendig gelesener Historie.

    IDs werden je Name gehalten: inklusive Grenze doppelt gelesene Daten zaehlen
    nicht doppelt. Huelle und Generation bleiben getrennte Fallzahlen.
    """
    pfad = Path(pfad)
    zustand = json.loads(pfad.read_text(encoding="utf-8")) if pfad.exists() else {"bis": None, "namen": {}}
    lesen = lesen or beobachtungen_holen
    # 7 Tage BAUCH, Router-Urteil Audit R2: keine dauerhaft verlorenen Namen
    # bei spaetem Altimport; taeglich bleibt der Lauf inkrementell.
    letzter_voll = zustand.get("vollstaendig_bis")
    voll = (not letzter_voll or
            datetime.fromisoformat(bis) - datetime.fromisoformat(letzter_voll) >= timedelta(days=7))
    ids = {name: set(z["ids"]) for name, z in zustand["namen"].items()}
    for b in lesen(None if voll else zustand["bis"], bis):
        name = modellname(b)
        if not name:
            continue
        z = zustand["namen"].setdefault(name, {"huellen": 0, "generationen": 0, "ids": []})
        ident = b["id"]
        gesehen = ids.setdefault(name, set())
        if ident in gesehen:
            continue
        gesehen.add(ident)
        z["ids"].append(ident)
        if b.get("name") == "cli_adapter.run":
            z["huellen"] += 1
        elif b.get("type") == "GENERATION" or b.get("model"):
            z["generationen"] += 1
    zustand["bis"] = bis
    if voll:
        zustand["vollstaendig_bis"] = bis
    _speichern(pfad, zustand)
    return zustand


def _preis_stufe(erwartung, rang):
    tier = _stufe_koerper(erwartung, rang)
    # opencode benennt Cache-Dauern anders als Claude; keine Dauer umdeuten.
    tier["prices"].update({k: _je_token(v) for k, v in erwartung["preise"].items()
                           if k.startswith("input_cache_creation")})
    return tier


def preis_koerper(name, info, start_date, vorhanden=None):
    """CreateModelRequest: SDK start_date wird im HTTP-JSON startDate (SDK-Beleg)."""
    return {"modelName": (vorhanden or {}).get("modelName", name),
            "matchPattern": (vorhanden or {}).get("matchPattern") or r"(?i)^" + re.escape(name) + "$",
            "unit": "TOKENS", "startDate": start_date,
            "pricingTiers": [_preis_stufe(t, i) for i, t in enumerate(info["stufen"])]}


def passende_definition(name, definitionen, zeit):
    kandidaten = []
    for d in definitionen:
        if (d.get("startDate") or "") > zeit:
            continue
        if re.search(d.get("matchPattern") or r"(?!)", name):
            kandidaten.append(d)
    return max(kandidaten, key=lambda d: (not d.get("isLangfuseManaged", False),
                                         d.get("startDate") or ""), default=None)


def _preis_schluessel_pruefen(koerper):
    """Lokale Regeln aus Langfuse v4.62.0:
    packages/shared/src/features/model-pricing/validation.ts (validatePricingTiers).
    Gleiche usage keys, eindeutige Namen/Prioritaeten und genau ein Default.
    Kein vollstaendiger Ersatz fuer die serverseitige Validierung.
    """
    stufen = koerper["pricingTiers"]
    defaults = [t for t in stufen if t.get("isDefault")]
    if len(defaults) != 1:
        raise PreisAbgleichFehler("Preis-Schluessel: genau eine Default-Stufe erforderlich; kein POST")
    default = defaults[0]
    # Langfuse: priority 0 ist dem bedingungslosen Default vorbehalten.
    if default.get("priority") != 0 or default.get("conditions") != []:
        raise PreisAbgleichFehler("Preis-Stufen: Default braucht priority 0 und leere conditions; kein POST")
    erwartet = set(default["prices"])
    prioritaeten, namen = set(), set()
    for tier in stufen:
        if tier.get("priority") in prioritaeten:
            raise PreisAbgleichFehler("Preis-Stufen: doppelte priority %s fuer %s; kein POST"
                                     % (tier.get("priority"), koerper["modelName"]))
        if tier.get("name") in namen:
            raise PreisAbgleichFehler("Preis-Stufen: doppelter name %s fuer %s; kein POST"
                                     % (tier.get("name"), koerper["modelName"]))
        prioritaeten.add(tier.get("priority"))
        namen.add(tier.get("name"))
        if not tier.get("isDefault") and not tier.get("conditions"):
            raise PreisAbgleichFehler("Preis-Stufen: Nicht-Default %s braucht eine Bedingung; kein POST"
                                     % tier.get("name"))
        if set(tier["prices"]) != erwartet:
            raise PreisAbgleichFehler(
                "Preis-Schluessel ungleich fuer %s / %s: erwartet %s, erhalten %s; kein POST"
                % (koerper["modelName"], tier["name"], sorted(erwartet), sorted(tier["prices"])))


def preise_abgleichen(umg, preise, definitionen, start_date):
    """Nur POST: alte Definitionen und gespeicherte Kosten bleiben unveraendert."""
    definitionen = list(definitionen)
    anzahl = 0
    for name, info in sorted(preise.items()):
        alt = passende_definition(name, definitionen, start_date)
        koerper = preis_koerper(name, info, start_date, alt)
        if alt:
            # Ein gemeinsames eingebautes Muster darf nicht verschiedene
            # Anbieterwege mit unterschiedlichen Preisen ueberlagern.
            andere = [n for n, p in preise.items() if p["stufen"] != info["stufen"]
                      and re.search(alt.get("matchPattern") or r"(?!)", n)]
            if andere:
                koerper = preis_koerper(name, info, start_date)
            else:
                # Nicht von unserer Quelle gefuehrte Stufen erhalten (Claude Fast).
                for tier in _stufen(alt):
                    if not any(_stufe_zu_erwartung([tier], e) is not None for e in info["stufen"]):
                        default = next(t for t in koerper["pricingTiers"] if t["isDefault"])
                        fremd = _fremde_stufe(tier, set(default["prices"]))
                        # Eigene Stufen sind ab 0 durchnummeriert. Fremde folgen
                        # in ihrer bisherigen Reihenfolge, ohne Rang-Kollisionen.
                        fremd["priority"] = len(koerper["pricingTiers"])
                        koerper["pricingTiers"].append(fremd)
            soll = koerper["pricingTiers"]
            if all((t := _stufe_zu_erwartung(_stufen(alt), e)) is not None
                   and not _abweichungen(_flache_preise(t), s["prices"])
                   for e, s in zip(info["stufen"], soll)):
                continue
        _preis_schluessel_pruefen(koerper)
        status, antwort = _anfrage("POST", "/api/public/models", umg, koerper)
        if status not in (200, 201) or not isinstance(antwort, dict) or not antwort.get("id"):
            raise PreisAbgleichFehler("Langfuse Schreibfehler HTTP %s (%s); Halt, keine weiteren Writes" %
                                     (status, _fehler_klasse(status)))
        definitionen.append(dict(koerper, id=antwort["id"], isLangfuseManaged=False))
        anzahl += 1
        print("Preisdefinition angelegt: %s start_date=%s" % (name, start_date), flush=True)
    return anzahl


def _vorbericht_lesen(pfad):
    """(mit Preis, bekannt, Hinweis) aus dem letzten Bericht; Hinweis = kein Vergleich."""
    try:
        alt = json.loads(Path(pfad).read_text(encoding="utf-8"))
        preise, fehlt = alt["preise"], alt["preis_fehlt"]
        if not isinstance(preise, dict) or not isinstance(fehlt, list):
            raise ValueError("Berichtsform")
        mit_preis = set(preise)
        return mit_preis, mit_preis | {z["modell"] for z in fehlt}, None
    except FileNotFoundError:
        return set(), set(), "letzter Bericht fehlt"
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        return set(), set(), "letzter Bericht unlesbar"


def _namen_kurz(namen, hoechstens=None):
    zeigen = list(namen[:hoechstens])
    if len(namen) > len(zeigen):
        zeigen.append("und %d weitere" % (len(namen) - len(zeigen)))
    return ", ".join(zeigen) or "keine"


def taeglich(namensliste=NAMEN_DATEI, bericht=PREIS_BERICHT):
    jetzt = datetime.now(timezone.utc)
    try:
        umg = _umgebung()
        if umg is None:
            return 2
        zustand = namensliste_aktualisieren(namensliste, jetzt.isoformat())
        ausfaelle = []
        katalog = preise_abrufen(jetzt=jetzt, ausfaelle=ausfaelle)
        definitionen = _alle_definitionen(umg)
        if definitionen is None:
            return 3
        # Bereits eingebaute Preise koennen Namen ohne abrufbare Quelle abdecken.
        ohne_quelle = {}
        for name, z in zustand["namen"].items():
            if name in katalog:
                continue
            d = passende_definition(name, definitionen, jetzt.isoformat())
            tier = _standard_stufe(_stufen(d)) if d else None
            p = _flache_preise(tier) if tier else {}
            if p.get("input", 0) > 0 and p.get("output", 0) > 0:
                ohne_quelle[name] = "bestehende Definition; Tagesquelle nicht verifizierbar"
                print("WARN %s: Tagesquelle fehlt, bestehende Definition greift" % name, flush=True)
        # Keine Quelle ist auch bei alter Definition ein offener Tagespreis.
        # Die vorhandene Rechnung bleibt erhalten, preis_fehlt bleibt laut.
        namen = {n: {"huellen": 0} for n in BEISPIELNAMEN}
        namen.update(zustand["namen"])
        r = preise_fuer_namen(namen, katalog)
        r.update({"abruf": jetzt.isoformat(), "bestehende_definition": ohne_quelle,
                  "frische_hinweise": frische_hinweise(katalog, jetzt),
                  "multipliers": "nicht angewandt; Standard-Listenpreis",
                  "inkrementell_grenze": "fromStartTime; spaeter Import alter neuer Namen braucht Gesamtlauf mit neuer --namensliste",
                  "zaehlung": {n: {k: v for k, v in z.items() if k != "ids"}
                               for n, z in zustand["namen"].items()}})
        # Vergleich mit dem letzten Bericht, bevor er ueberschrieben wird.
        mit_preis, bekannt, hinweis = _vorbericht_lesen(bericht)
        ohne = [z["modell"] for z in r["preis_fehlt"]]
        r["preis_verloren"] = sorted(n for n in ohne if n in BEISPIELNAMEN or n in mit_preis)
        r["preis_fehlt_neu"] = [] if hinweis else sorted(n for n in ohne if n not in bekannt)
        r["angelegt"] = preise_abgleichen(umg, r["preise"], definitionen, jetzt.isoformat())
        _speichern(bericht, r)
        # Muss die letzte Ausgabezeile bleiben: die Routine zeigt das Ende im Tagesbericht.
        print("Preise: %d vorhanden, %d ohne Listenpreis, neu ohne Preis: %d (%s), verloren: %d (%s)%s%s"
              % (len(r["preise"]), len(ohne),
                 len(r["preis_fehlt_neu"]), _namen_kurz(r["preis_fehlt_neu"], 10),
                 len(r["preis_verloren"]), _namen_kurz(r["preis_verloren"], 10),
                 " - kein Vergleich moeglich: " + hinweis if hinweis else "",
                 " - Preisquelle nicht lesbar: " + ", ".join(ausfaelle) if ausfaelle else ""), flush=True)
        return 1 if r["preis_verloren"] else 0
    except (PreisAbgleichFehler, OSError, ValueError) as exc:
        # Nur eigene Fehlermeldungen ausgeben; fremde Exception kann URLs tragen.
        print("E1 BLOCKER: %s" % (str(exc) if isinstance(exc, PreisAbgleichFehler)
                                    else type(exc).__name__), flush=True)
        return 3


if __name__ == "__main__":
    sys.exit(main())
