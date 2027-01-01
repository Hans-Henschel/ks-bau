"""W13 E2: eigene Preisliste pflegen und reine Realkosten-Rechnung.

Abhaengigkeit: ablage_zustand (Schloss und atomarer Austausch).
Datenvertrag und Befehle: BAUPLAN_SYS-COCKPIT-01_W13, Entscheid 2.
"""
from __future__ import annotations

from calendar import monthrange
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
import json
import math
import os
import re
import sys
from zoneinfo import ZoneInfo

import ablage_zustand

BEKANNTE_ANBIETER = ("Claude", "ChatGPT/Codex", "Command Code", "Agy", "opencode-go")
ABLAGE_NAME = "realkosten_preise.json"
ORCA_CLAUDE_PRAEFIX = "claude-"  # Auftrag cr-91af-2: nur Orca-Claude, nicht agy/claude-.
NUTZUNG_NUR_AUSSERHALB_ABO = "Nutzung nur außerhalb der Abo-Tage"  # Auftrag cr-91af-5.
ERFOLG = 0  # Auftragsvertrag: Erfolg.
ABWEISUNG = 2  # Auftragsvertrag: Eingabe/Quelle ungueltig, nichts geaendert.
NICHT_GESCHRIEBEN = 3  # Auftragsvertrag: Schreibfehler.
POSITIV_GRENZE = 0  # Entscheid 2: Betrag/Kurs strikt ueber null.
VORTAG = timedelta(days=1)  # Entscheid 2: laufender Tarif endet am Vortag.
PROGRAMM_ARGUMENTE = 1  # Python-CLI: argv beginnt mit dem Programmnamen.
JSON_EINRUECKUNG = 2  # Lokale Ausgabeformat-Wahl, keine Daten-/Pipeline-Grenze.
DATENFELDER = {"abos", "aufladbar", "aufladungen", "kurs"}
OPTIONALE_DATENFELDER = {"keine_aufladung"}  # E8c: erst mit der ersten Marke schreiben.
MONAT_MUSTER = r"[0-9]{4}-(?:0[1-9]|1[0-2])"
KURS_USD_JE_EUR = 1.0704  # W13, EZB-Referenzkurs vom 2026-12-18.
KURS_DATUM = "2026-12-18"  # W13, abgerufen 2026-12-21.
KENNZEICHNUNG = "Monatspreise laut Deiner Liste, nicht aus Rechnungen"
FENSTER_TAGE = 30  # W13 Kennzahl 3: letzte 30 volle Tage.
MINDEST_AKTIVE_TAGE = 7  # Quelle Router-Entscheid 2026-12-22; Folge: neue Abos zeigen eine Woche lang kein Verhältnis
# Auftrag cr-f76e-4: Eingabebetraege mit hoechstens zwei Nachkommastellen;
# Dreiergruppen werden nur fuer den Korrekturhinweis erkannt, nie angenommen.
BETRAG_MUSTER = r"[0-9]+(?:[.,][0-9]{1,2})?"
TAUSENDER_PUNKT_MUSTER = r"[0-9]{1,3}(?:\.[0-9]{3})+(?:,[0-9]{1,2})?"
TAUSENDER_KOMMA_MUSTER = r"[0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]{1,2})?"
JAHR_TAGE = 365  # W13 Rechenregel: konstanter Durchschnittsmonat.
JAHR_MONATE = 12  # W13 Rechenregel: 365 / 12 Tage je Monat.
MONAT_TAGE = JAHR_TAGE / JAHR_MONATE
ERSTER_TAG = 1  # Kalender: erster Tag eines Kalendermonats.
INKLUSIV_TAG = 1  # Datenvertrag: ab/bis und Fenstergrenzen einschliesslich.
NULL = 0  # Rechenidentitaet; fehlende Preise werden NICHT durch 0 ersetzt.
ERSTER_INDEX = 0  # Sortierte Folge: erster Messpunkt/Tag.
LETZTER_INDEX = -1  # Sortierte Folge: letzter Tarif im Fenster.
AKTIV_START_INDEX = 1  # _aktive_eintraege: Tupel (Tarif, Start, Ende).
INDIZ_SCHWELLE = 0.5  # Entscheid 13: BAUCH, unter halb Orca ist auffaellig.
VOLL_PROZENT = 95  # Kennzahl 4: BAUCH, ab 95 % ausgeschoepft.
BELASTBARE_WOCHEN = 2  # Kennzahl 4: darunter vorlaeufig.
WOCHE = timedelta(days=7)  # W13 Kennzahl 2: Fenster 10.080 Minuten.
RESET_TOLERANZ = timedelta(hours=1)  # Router cr-ab1f-2/3/4: Nachbarabstand strikt darunter.
KURS_FORMAT = ".4f"  # Auftrag cr-ab1f-6: gespeicherter Kurs mit vier Nachkommastellen.
KEHRWERT_ZAEHLER = 1  # Einheitenumrechnung EUR je USD -> USD je EUR.
GELD_FORMAT = ",.2f"  # Textvertrag: deutsch, sonst zwei Nachkommastellen.
GANZ_FORMAT = ",.0f"  # Textvertrag: ganze Betraege/gerundete Summen ohne Cent.
VERHAELTNIS_FORMAT = ".1f"  # Textvertrag: eine Nachkommastelle.
TAGE_STELLEN = 1  # W-Vertrag: Tage vor Reset auf eine Nachkommastelle.
ANZEIGE_ZONE = ZoneInfo('Europe/Berlin')  # W13 E5a: Rechnung UTC, Text Ortszeit.


class QuelleNichtLesbar(Exception):
    """Die vorhandene Quelle erfuellt den Datenvertrag nicht."""


class EingabeAbgewiesen(ValueError):
    """Erwarteter Eingabefehler, optional mit strukturiertem Journal-Bezug."""

    def __init__(self, text, *, blockierende_eingabe=None):
        super().__init__(text)
        self.blockierende_eingabe = blockierende_eingabe


def _leer():
    return {"abos": [], "aufladbar": [], "aufladungen": [], "kurs": None, "journal": []}


def _datum(wert):
    if not isinstance(wert, str):
        raise EingabeAbgewiesen("Datum muss JJJJ-MM-TT sein")
    try:
        tag = date.fromisoformat(wert)
    except ValueError as exc:
        raise EingabeAbgewiesen("Datum ungueltig: " + wert) from exc
    if tag.isoformat() != wert:
        raise EingabeAbgewiesen("Datum muss JJJJ-MM-TT sein")
    return tag


def _eingabe_betrag(wert):
    """Nur CLI-Betraege pruefen; Kurs und gespeicherte Zahlen unveraendert."""
    if not re.fullmatch(BETRAG_MUSTER, wert):
        hinweis = ""
        if re.fullmatch(TAUSENDER_PUNKT_MUSTER, wert):
            hinweis = "; ohne Tausendertrenner: " + wert.replace(".", "")
        elif re.fullmatch(TAUSENDER_KOMMA_MUSTER, wert):
            hinweis = "; ohne Tausendertrenner: " + wert.replace(",", "").replace(".", ",")
        raise EingabeAbgewiesen("Betrag braucht Ziffern und hoechstens zwei Nachkommastellen" + hinweis)
    return _zahl(wert.replace(",", "."))


def _zahl(wert):
    if isinstance(wert, bool) or not isinstance(wert, (str, int, float)):
        raise EingabeAbgewiesen("Betrag/Kurs muss eine Zahl sein")
    try:
        zahl = float(wert)
    except (ValueError, OverflowError) as exc:
        raise EingabeAbgewiesen("Betrag/Kurs ungueltig") from exc
    if not math.isfinite(zahl) or zahl <= POSITIV_GRENZE:
        raise EingabeAbgewiesen("Betrag/Kurs muss endlich und ueber 0 sein")
    return zahl


def _felder(wert, felder):
    if not isinstance(wert, dict) or set(wert) != felder:
        raise EingabeAbgewiesen("fremde Datenform")


def _text(wert):
    if not isinstance(wert, str) or not wert.strip():
        raise EingabeAbgewiesen("Name/Text muss nicht leer sein")


def _datenfelder(daten):
    return DATENFELDER | (OPTIONALE_DATENFELDER & daten.keys())


def _stand(daten):
    return {feld: deepcopy(daten[feld]) for feld in _datenfelder(daten)}


def _monat(wert):
    if not isinstance(wert, str) or not re.fullmatch(MONAT_MUSTER, wert):
        raise EingabeAbgewiesen("Monat muss JJJJ-MM sein")
    _datum(wert + '-01')
    return wert


def _daten_pruefen(daten):
    if not isinstance(daten, dict):
        raise EingabeAbgewiesen("fremde Datenform")
    _felder(daten, _datenfelder(daten))
    for feld in ("abos", "aufladbar", "aufladungen"):
        if not isinstance(daten[feld], list):
            raise EingabeAbgewiesen("Liste erwartet: " + feld)
    for name in daten["aufladbar"]:
        _text(name)
    for abo in daten["abos"]:
        _felder(abo, {"anbieter", "bezeichnung", "betrag", "ab", "bis"})
        _text(abo["anbieter"])
        _text(abo["bezeichnung"])
        if abo["betrag"] is not None:
            if type(abo["betrag"]) not in (int, float):
                raise EingabeAbgewiesen("Betrag muss numerisch sein")
            abo["betrag"] = _zahl(abo["betrag"])
        for feld in ("ab", "bis"):
            if abo[feld] is not None:
                _datum(abo[feld])
        if abo["ab"] and abo["bis"] and abo["bis"] < abo["ab"]:
            raise EingabeAbgewiesen("bis liegt vor ab")
    gesehen = {}
    for abo in daten["abos"]:
        identitaet = (abo["anbieter"], abo["bezeichnung"])
        for alt in gesehen.setdefault(identitaet, []):
            if ((alt["bis"] is None or abo["ab"] is None or abo["ab"] <= alt["bis"])
                    and (abo["bis"] is None or alt["ab"] is None or alt["ab"] <= abo["bis"])):
                raise EingabeAbgewiesen("Eintraege desselben Abos ueberschneiden sich")
        gesehen[identitaet].append(abo)
    for ladung in daten["aufladungen"]:
        _felder(ladung, {"anbieter", "datum", "betrag"})
        _text(ladung["anbieter"])
        _datum(ladung["datum"])
        if type(ladung["betrag"]) not in (int, float):
            raise EingabeAbgewiesen("Betrag muss numerisch sein")
        ladung["betrag"] = _zahl(ladung["betrag"])
    if "keine_aufladung" in daten:
        if not isinstance(daten["keine_aufladung"], list):
            raise EingabeAbgewiesen("Liste erwartet: keine_aufladung")
        for frei in daten["keine_aufladung"]:
            _felder(frei, {"anbieter", "monat"})
            _text(frei["anbieter"])
            _monat(frei["monat"])
    kurs = daten["kurs"]
    if kurs is not None:
        _felder(kurs, {"usd_je_eur", "datum"})
        _datum(kurs["datum"])
        if type(kurs["usd_je_eur"]) not in (int, float):
            raise EingabeAbgewiesen("Kurs muss numerisch sein")
        kurs["usd_je_eur"] = _zahl(kurs["usd_je_eur"])


def _pruefen(roh):
    daten = deepcopy(roh)
    try:
        if not isinstance(daten, dict):
            raise EingabeAbgewiesen("fremde Datenform")
        _felder(daten, _datenfelder(daten) | {"journal"})
        stand = _stand(daten)
        _daten_pruefen(stand)
        # Die Pruefung vereinheitlicht Betraege: die geprueften Werte gelten,
        # sonst steht 180 neben 180.0 aus den Journal-Staenden.
        daten.update(stand)
        if not isinstance(daten["journal"], list):
            raise EingabeAbgewiesen("Journal muss Liste sein")
        for zeile in daten["journal"]:
            _felder(zeile, {"zeit", "eingabe", "vorher"})
            _text(zeile["zeit"])
            if not isinstance(zeile["eingabe"], list) or not zeile["eingabe"]:
                raise EingabeAbgewiesen("Journal-Eingabe muss nicht leere Liste sein")
            for argument in zeile["eingabe"]:
                _text(argument)
            _daten_pruefen(zeile["vorher"])
    except EingabeAbgewiesen as exc:
        raise QuelleNichtLesbar("Quelle nicht lesbar: " + str(exc)) from exc
    return daten


def _aus_ablage(roh, meldungen):
    if meldungen:
        raise QuelleNichtLesbar("Quelle nicht lesbar")
    if not roh and not os.path.exists(ablage_zustand.pfad(ABLAGE_NAME)):
        return _leer()
    return _pruefen(roh)


def lade_preisliste() -> dict:
    """Fehlend: leere Liste; kaputt/fremd: QuelleNichtLesbar."""
    meldungen = []
    roh = ablage_zustand.lies(ABLAGE_NAME, meldungen.append)
    return _aus_ablage(roh, meldungen)


def lade_preisliste_gesperrt() -> dict:
    """Wie lade_preisliste, aber unter dem Ablage-Schloss, unter dem geschrieben wird.

    Fuer Dienst, Takt und Quellenlauf des Cockpits: Ein offener Leser laesst unter
    Windows `os.replace` des Schreibers scheitern. Es wird nichts geschrieben, weil die
    Funktion `aendere` keinen neuen Inhalt liefert.
    """
    meldungen, gelesen = [], []

    def lesen(roh):
        gelesen.append(_aus_ablage(roh, meldungen))

    ablage_zustand.aendere(ABLAGE_NAME, lesen, meldungen.append)
    if not gelesen:
        raise QuelleNichtLesbar("Quelle nicht lesbar")
    return gelesen[0]


def fenster(heute):
    """Die letzten 30 abgeschlossenen Tage, einschliessliche Grenzen."""
    return heute - timedelta(days=FENSTER_TAGE), heute - VORTAG


def _deutsch(wert, muster):
    return format(wert, muster).translate(str.maketrans({",": ".", ".": ","}))


def _geld(wert):
    return _deutsch(wert, GANZ_FORMAT if wert == round(wert) else GELD_FORMAT)


def keine_aufladung(liste, anbieter, zeitraum):
    """Wahr nur, wenn jeder beruehrte Monat ausdruecklich leer gemeldet ist."""
    tag, monate = zeitraum[0], set()
    while tag <= zeitraum[1]:
        monate.add(tag.strftime('%Y-%m'))
        tag += VORTAG
    return monate <= {f['monat'] for f in liste.get('keine_aufladung', [])
                      if f['anbieter'] == anbieter}


def _aktive_eintraege(liste, anbieter, zeitraum):
    """Tarif, erster und letzter aktiver Tag; nie Quelldaten veraendern."""
    von, bis = zeitraum
    aktiv = []
    for abo in liste["abos"]:
        if abo["anbieter"] != anbieter:
            continue
        start = max(von, date.fromisoformat(abo["ab"])) if abo["ab"] else von
        ende = min(bis, date.fromisoformat(abo["bis"])) if abo["bis"] else bis
        if start <= ende:
            aktiv.append((abo, start, ende))
    return aktiv


def claude_preise(liste, tag):
    """Gemeinsame Zaehlung: am Tag laufende Claude-Abos mit eingetragenem Preis."""
    return sum(a['betrag'] is not None for a, _, _ in _aktive_eintraege(liste, 'Claude', (tag, tag)))


def _aufladungen(liste, anbieter, zeitraum):
    von, bis = zeitraum
    return [ladung["betrag"] for ladung in liste["aufladungen"]
            if ladung["anbieter"] == anbieter
            and von <= date.fromisoformat(ladung["datum"]) <= bis]


def aufladungen_erwartet(liste, anbieter, zeitraum):
    """Monatsrechnung und Eingabe-Aufgabe verwenden dieselbe Laufzeit-Regel."""
    return (anbieter in liste['aufladbar']
            and (bool(_aktive_eintraege(liste, anbieter, zeitraum))
                 or bool(_aufladungen(liste, anbieter, zeitraum))
                 or not any(a['anbieter'] == anbieter for a in liste['abos'])))


def monatskosten(liste, jahr, monat):
    """Ein Tarif je Abo: am ersten aktiven Tag, nicht belegte Zahlungen."""
    zeitraum = (date(jahr, monat, ERSTER_TAG), date(jahr, monat, monthrange(jahr, monat)[LETZTER_INDEX]))
    namen = dict.fromkeys(BEKANNTE_ANBIETER)
    for abo in liste["abos"]:
        namen[abo["anbieter"]] = None
    for name in liste["aufladbar"]:
        namen[name] = None
    for ladung in liste["aufladungen"]:
        namen[ladung["anbieter"]] = None
    anbieter = {}
    bekannte_betraege = []
    gruende = []
    for name in namen:
        aktiv = _aktive_eintraege(liste, name, zeitraum)
        abos = {}
        hinweise = []
        for abo, start, ende in sorted(aktiv, key=lambda a: a[AKTIV_START_INDEX]):
            identitaet = abo["bezeichnung"]
            if identitaet not in abos:
                abos[identitaet] = abo["betrag"]
            elif abo["betrag"] != abos[identitaet] and "Preiswechsel im Monat" not in hinweise:
                hinweise.append("Preiswechsel im Monat")
        hat_eintrag = any(a["anbieter"] == name for a in liste["abos"])
        fehlt = not hat_eintrag or any(b is None for b in abos.values())
        bekannt = [b for b in abos.values() if b is not None]
        bekannte_betraege.extend(bekannt)
        abo_eur = None if fehlt else math.fsum(bekannt)
        ladungen = _aufladungen(liste, name, zeitraum)
        aufladungen_eur = math.fsum(ladungen)
        bekannte_betraege.extend(ladungen)
        pillen = []
        if fehlt:
            text = "Preis fehlt"
            gruende.append("Preis " + name + " fehlt")
        elif not aktiv:
            text = "kein aktives Abo"
        else:
            text = _geld(abo_eur) + " €"
        if aufladungen_erwartet(liste, name, zeitraum):
            pillen.append("nach eingetragenen Zahlungen")
            if not ladungen and keine_aufladung(liste, name, zeitraum):
                text += ", keine Aufladung"
            elif ladungen:
                text += " + " + _geld(aufladungen_eur) + " € eingetragene Aufladungen"
            else:
                text += " plus Aufladungen unbekannt"
                gruende.append("Aufladungen " + name + " unbekannt")
        # W13 E6: bekannter Betrag je Anbieter, auch ohne Abo-Preis (Balken).
        anbieter[name] = {"abo_eur": abo_eur, "aufladungen_eur": aufladungen_eur,
                          "bekannt_eur": math.fsum([*bekannt, *ladungen]),
                          "text": text, "pillen": pillen, "hinweise": hinweise}
    bekannt_eur = math.fsum(bekannte_betraege) if bekannte_betraege else None
    bekannt_text = "Preis fehlt" if bekannt_eur is None else _geld(bekannt_eur) + " € bekannt"
    if (bekannt_eur is None and any(a["betrag"] is not None for a in liste["abos"])
            and not any(_aktive_eintraege(liste, name, zeitraum) for name in namen)):
        bekannt_text = "kein aktives Abo"
    return {"kennzeichnung": KENNZEICHNUNG, "anbieter": anbieter,
            "bekannt_eur": bekannt_eur, "bekannt_text": bekannt_text,
            "belastbar": not gruende, "status_text": "noch nicht belastbar" if gruende else "",
            "gruende": gruende}


def indiz(langfuse_tokens, orca_tokens, fenster):
    """Indiz ist kein Vollstaendigkeitsnachweis; fehlendes Langfuse = 0."""
    von, bis = fenster
    auffaellig = []
    fehlend = []
    tag = von
    while tag <= bis:
        if tag not in orca_tokens:
            fehlend.append(tag)
        else:
            lf = langfuse_tokens[tag] if tag in langfuse_tokens else NULL
            # Langfuse zaehlt UTC-Tage, Orca Ortszeit: Nutzung kurz nach
            # Mitternacht kann bei Langfuse noch auf dem Vortag liegen.
            # Ein Nulltag ist erst auffaellig, wenn der Folgetag die Menge
            # nicht erklaert; ein fehlender Folgetagswert erklaert nichts.
            folgetag = orca_tokens.get(tag + VORTAG, NULL)
            if (lf < INDIZ_SCHWELLE * orca_tokens[tag]
                    or (orca_tokens[tag] == NULL and lf > folgetag)):
                auffaellig.append(tag)
        tag += VORTAG
    return auffaellig, fehlend


def _tagesbereiche(tage):
    bereiche = []
    for tag in sorted(set(tage)):
        if bereiche and tag == bereiche[LETZTER_INDEX][LETZTER_INDEX] + VORTAG:
            bereiche[LETZTER_INDEX][LETZTER_INDEX] = tag
        else:
            bereiche.append([tag, tag])
    texte = []
    for von, bis in bereiche:
        if von == bis:
            texte.append(von.strftime("%d.%m."))
        elif (von.year, von.month) == (bis.year, bis.month):
            texte.append(von.strftime("%d.") + "–" + bis.strftime("%d.%m."))
        else:
            texte.append(von.strftime("%d.%m.") + "–" + bis.strftime("%d.%m."))
    return ", ".join(texte)


def verhaeltnis(liste, anbieter, gegenwert_usd, fenster, fehlende_orca_tage=(),
                auffaellige_tage=(), modelle_ohne_preis=(), *, indiz_unbekannt=False):
    """Gegenwert aktiver Tage durch Fensterpreis (je Konto-Tag).

    gegenwert_usd: Zahl fuer ein voll aktives Fenster, dict {date: USD}
    fuer Tageswerte (leeres dict = kein Verbrauch) oder None (nicht
    berechnet). None an gezaehlten Tagen bedeutet Tageswerte fehlen; andere
    None-Tage stoeren nicht. Nutzung nur ausserhalb aktiver Abo-Tage im
    Fenster sperrt ein sonst nullwertiges Verhaeltnis. Ohne Abo, mit Aufladung
    zaehlt das Fenster. Aufladbare Anbieter mit nur teilweise aktivem Abo und
    unvollstaendige Modellpreise liefern keine belastbare Zahl;
    die bisherige Status-Rangfolge gilt.
    """
    aktiv = _aktive_eintraege(liste, anbieter, fenster)
    ladungen = _aufladungen(liste, anbieter, fenster)
    preis_eur = None
    hat_eintrag = any(abo["anbieter"] == anbieter for abo in liste["abos"])
    kein_aktives_abo = (not aktiv and not ladungen and any(
        abo["anbieter"] == anbieter and abo["betrag"] is not None for abo in liste["abos"]))
    aktive_tage = set()
    for abo, start, ende in aktiv:
        tag = start
        while tag <= ende:
            aktive_tage.add(tag)
            tag += VORTAG
    if hat_eintrag and all(abo["betrag"] is not None for abo, start, ende in aktiv):
        preis = math.fsum(abo["betrag"] * ((ende - start).days + INKLUSIV_TAG) / MONAT_TAGE
                          for abo, start, ende in aktiv) + math.fsum(ladungen)
        if preis > NULL:
            preis_eur = preis
    gezaehlte_tage = aktive_tage
    if not aktiv and ladungen:
        gezaehlte_tage = set()
        tag = fenster[ERSTER_INDEX]
        while tag <= fenster[LETZTER_INDEX]:
            gezaehlte_tage.add(tag)
            tag += VORTAG
    tageswerte_fehlen = False
    nutzung_nur_ausserhalb = False
    gezaehlt_usd = gegenwert_usd
    if isinstance(gegenwert_usd, dict):
        werte = [usd for tag, usd in gegenwert_usd.items() if tag in gezaehlte_tage]
        tageswerte_fehlen = any(usd is None for usd in werte)
        gezaehlt_usd = None if tageswerte_fehlen else math.fsum(werte)
        nutzung_nur_ausserhalb = bool(aktive_tage) and gezaehlt_usd == NULL and any(
            usd is not None and usd > NULL
            for tag, usd in gegenwert_usd.items()
            if fenster[ERSTER_INDEX] <= tag <= fenster[LETZTER_INDEX]
            and tag not in gezaehlte_tage)
    elif (gegenwert_usd is not None and aktiv
          and len(aktive_tage) < (fenster[LETZTER_INDEX] - fenster[ERSTER_INDEX]).days + INKLUSIV_TAG):
        # Eine Fenstersumme laesst sich ohne Tageswerte nicht aufteilen.
        tageswerte_fehlen = True
        gezaehlt_usd = None
    kurs = KURS_USD_JE_EUR if liste["kurs"] is None else liste["kurs"]["usd_je_eur"]
    # E4a Fund 91af-s1-3: fehlender Modellpreis ist kein echter Nullverbrauch.
    # Nur die ausgegebene Zahl sperren; Status-/Text-Rangfolge bleibt erhalten.
    gegenwert_eur = (None if gezaehlt_usd is None or (gezaehlt_usd == NULL and modelle_ohne_preis)
                     else gezaehlt_usd / kurs)
    aufladbar = anbieter in liste["aufladbar"]
    gruende = []
    pillen = []
    if anbieter not in BEKANNTE_ANBIETER:
        gruende.append("Gegenwert nicht zuordenbar")
    if preis_eur is None:
        gruende.append("Preis fehlt")
    if gezaehlt_usd is None and not tageswerte_fehlen:
        gruende.append("Gegenwert nicht berechnet (Preistabelle ohne Preis)")
    belastbarkeit = []
    if NULL < len(aktive_tage) < MINDEST_AKTIVE_TAGE:
        belastbarkeit.append(f"unter {MINDEST_AKTIVE_TAGE} Tagen")
    if tageswerte_fehlen:
        belastbarkeit.append("Tageswerte fehlen")
    if nutzung_nur_ausserhalb:
        belastbarkeit.append(NUTZUNG_NUR_AUSSERHALB_ABO)
    if fehlende_orca_tage:
        belastbarkeit.append("Orca-Tag fehlt")
    if anbieter != "Claude" and indiz_unbekannt:
        belastbarkeit.append("Indiz nicht abrufbar")
    if anbieter != "Claude" and auffaellige_tage:
        belastbarkeit.append("Indiz auffällig " + _tagesbereiche(auffaellige_tage))
    gemeldete_monate = {'keine_aufladung': [
        *liste.get('keine_aufladung', []),
        *({'anbieter': z['anbieter'], 'monat': z['datum'][:7]} for z in liste['aufladungen'])]}
    if aufladbar and not ladungen and not keine_aufladung(gemeldete_monate, anbieter, fenster):
        belastbarkeit.append("Aufladungen unbekannt")
    if (aufladbar and aktive_tage
            and len(aktive_tage) < (fenster[LETZTER_INDEX] - fenster[ERSTER_INDEX]).days + INKLUSIV_TAG):
        belastbarkeit.append("Abo nicht im ganzen Fenster")
    ohne_preis_text = "ohne Preis: " + ", ".join(sorted(set(modelle_ohne_preis))) if modelle_ohne_preis else None
    if ohne_preis_text:
        belastbarkeit.append(ohne_preis_text)
    gruende.extend(belastbarkeit)
    wert = None
    if anbieter not in BEKANNTE_ANBIETER:
        status, text = "gegenwert_nicht_zuordenbar", "Gegenwert nicht zuordenbar"
    elif kein_aktives_abo:
        status, text = "kein_aktives_abo", "kein aktives Abo"
        gruende = ["kein aktives Abo"]
    elif preis_eur is None:
        status, text = "preis_fehlt", "Preis fehlt"
    elif gezaehlt_usd is None and not tageswerte_fehlen:
        status, text = "gegenwert_nicht_berechnet", "Gegenwert nicht berechnet (Preistabelle ohne Preis)"
    elif belastbarkeit:
        status = "nicht_belastbar"
        if (belastbarkeit == [f"unter {MINDEST_AKTIVE_TAGE} Tagen"]
                or belastbarkeit == ["Abo nicht im ganzen Fenster"]
                or belastbarkeit == [NUTZUNG_NUR_AUSSERHALB_ABO]
                or belastbarkeit == [ohne_preis_text]):
            text = "noch nicht belastbar (" + belastbarkeit[ERSTER_INDEX] + ")"
        else:
            text = "noch nicht belastbar, " + ", ".join(belastbarkeit)
    else:
        wert = gegenwert_eur / preis_eur
        status = "schaetzwert" if anbieter != "Claude" or aufladbar else "zahl"
        text = "1 € echt = " + _deutsch(wert, VERHAELTNIS_FORMAT) + " € Gegenwert"
        if anbieter != "Claude":
            pillen.append("Schätzwert, Vollständigkeit nicht geprüft")
    if aufladbar and ladungen:
        pillen.append("nach eingetragenen Zahlungen")
    if ohne_preis_text:
        pillen.append(ohne_preis_text)
    return {"status": status, "wert": wert, "gruende": gruende, "pillen": pillen,
            "preis_eur": preis_eur, "gegenwert_eur": gegenwert_eur, "text": text}


def konten_preise_text(konten, preise):
    """Gemeinsamer Vergleichssatz fuer Zahlt, Bringt und Annahme."""
    konto_wort = 'Claude-Konto' if konten == 1 else 'Claude-Konten'
    preis_wort = 'Preis' if preise == 1 else 'Preise'
    return f'{konten} {konto_wort} in Orca, {preise} {preis_wort} in der Liste'


def annahme_weiteres_konto(liste, claude_verhaeltnis, fenster, konten_zahl=None):
    """Annahme gleicher Nutzung, keine Bedarfsprognose und kein Versprechen."""
    stichtag = fenster[LETZTER_INDEX]
    preise = len(_aktive_eintraege(liste, 'Claude', (stichtag, stichtag)))
    if konten_zahl is not None and konten_zahl != preise:
        return {'gegenwert_eur': None, 'preis_eur': None,
                'text': 'Keine Annahmerechnung: ' + konten_preise_text(konten_zahl, preise)}
    if claude_verhaeltnis["wert"] is None:
        return None
    aktive = _aktive_eintraege(liste, "Claude", fenster)
    konto_tage = sum((ende - start).days + INKLUSIV_TAG for abo, start, ende in aktive)
    letzte_tarife = {abo["bezeichnung"]: abo["betrag"]
                     for abo, start, ende in _aktive_eintraege(
                         liste, "Claude", (fenster[LETZTER_INDEX], fenster[LETZTER_INDEX]))}
    anzahl = len(letzte_tarife)
    if not anzahl:
        return None
    gegenwert = claude_verhaeltnis["gegenwert_eur"] / konto_tage * FENSTER_TAGE
    preis = math.fsum(letzte_tarife.values()) / anzahl * FENSTER_TAGE / MONAT_TAGE
    ordnung = {1: 'erstes', 2: 'zweites', 3: 'drittes', 4: 'viertes', 5: 'fünftes',
               6: 'sechstes', 7: 'siebtes', 8: 'achtes', 9: 'neuntes', 10: 'zehntes',
               11: 'elftes', 12: 'zwölftes'}
    naechstes = None if konten_zahl is None else konten_zahl + 1
    konto = ('ein weiteres Konto' if naechstes is None else
             'ein ' + ordnung[naechstes] + ' Konto' if naechstes in ordnung else
             f'das {naechstes}. Konto')
    text = ("Nutzt Du " + konto + " so voll wie ein Durchschnitts-Konto, sind es rund "
            + _deutsch(gegenwert, GANZ_FORMAT) + " € Gegenwert je 30 Tage")
    return {"gegenwert_eur": gegenwert, "preis_eur": preis, "text": text}


def summe_kacheln(claude_je_modell_usd, claude_vorwoche_usd, uebrige_je_modell_usd,
                  auffaellige_tage=(), modelle_ohne_preis=(), fehlende_orca_tage=(), *,
                  indiz_unbekannt=False, uebrige_unlesbar=False, fehlende_uebrige_tage=(),
                  modelle_ohne_menge=()):
    """Gemischte Summe erfasst, Anteile nur innerhalb von Claude.

    Fehlende Orca-Tage sperren Claude, Anteile, Vergleich und erfasste Summe.
    Claude ohne Preis (dict oder Orca-Praefix in modelle_ohne_preis) sperrt
    den Vergleich. Sind Modelle da, aber keines bepreist, steht ohne Preis;
    ohne Modelle bleibt echter Nullverbrauch, ebenso bei einem Preiswert 0.
    """
    bepreist = {modell: wert for modell, wert in claude_je_modell_usd.items() if wert is not None}
    claude_ohne_preis = {modell for modell, wert in claude_je_modell_usd.items() if wert is None}
    claude_erfasst = math.fsum(bepreist.values())
    # E4a Fund d220-1: fehlende Claude-Preise koennen nur in der Liste stehen.
    hat_claude = bool(claude_je_modell_usd) or any(
        modell.startswith(ORCA_CLAUDE_PRAEFIX) for modell in modelle_ohne_preis)
    claude = None if hat_claude and not bepreist else claude_erfasst
    erfasst = claude_erfasst + math.fsum(wert for wert in uebrige_je_modell_usd.values() if wert is not None)
    ohne_preis = set(modelle_ohne_preis) | ((claude_ohne_preis | {
        modell for modell, wert in uebrige_je_modell_usd.items() if wert is None})
        - set(modelle_ohne_menge))
    anteile = {modell: wert / claude for modell, wert in bepreist.items()} if claude else {}
    veraenderung = None
    if (not claude_ohne_preis
            and not any(modell.startswith(ORCA_CLAUDE_PRAEFIX) for modell in modelle_ohne_preis)
            and claude_vorwoche_usd is not None and claude_vorwoche_usd != NULL):
        veraenderung = (claude - claude_vorwoche_usd) / claude_vorwoche_usd
    pille = "übrige Anbieter: Vollständigkeit nicht geprüft"
    if auffaellige_tage:
        pille = "übrige Anbieter unvollständig (" + _tagesbereiche(auffaellige_tage) + ")"
    if indiz_unbekannt:
        pille = "übrige Anbieter: Indiz nicht abrufbar"
    summe_text = "erfasst " + _deutsch(erfasst, GANZ_FORMAT) + " $"
    if (claude_je_modell_usd or uebrige_je_modell_usd or modelle_ohne_preis) and not (
            bepreist or any(wert is not None for wert in uebrige_je_modell_usd.values())):
        erfasst = None
        summe_text = ' · '.join(g for g in (
            'ohne Preis' if ohne_preis else '',
            'ohne Mengenangabe' if modelle_ohne_menge else '') if g)
    if fehlende_orca_tage:
        claude, anteile, veraenderung, erfasst = None, {}, None, None
        summe_text = "noch nicht belastbar, Orca-Tag fehlt"
    if fehlende_uebrige_tage:
        # W13 E5a2: ein fehlender ganzer Tag ist keine beobachtete Null.
        # Claude mit Anteilen und eigenem Vergleich bleibt unangetastet.
        erfasst = None
        summe_text = ('noch nicht belastbar, Tage der übrigen Anbieter fehlen ('
                      + _tagesbereiche(fehlende_uebrige_tage) + ')')
        pille = ('übrige Anbieter unvollständig ('
                 + _tagesbereiche(set(auffaellige_tage) | set(fehlende_uebrige_tage)) + ')')
    if uebrige_unlesbar:
        erfasst = None
        pille = "übrige Anbieter: Quelle nicht lesbar"
        summe_text = "noch nicht belastbar, " + pille
    return {"claude_usd": claude, "claude_vorwoche_veraenderung": veraenderung,
            "claude_anteile": anteile, "erfasst_usd": erfasst,
            "summe_text": summe_text, "pille": pille,
            "ohne_preis_text": "ohne Preis: " + ", ".join(sorted(ohne_preis)) if ohne_preis else None,
            "vorwoche_summe_text": "nicht belastbar"}


def _woche(punkte, reset):
    seit = min((zeit for zeit, prozent in punkte if prozent >= VOLL_PROZENT), default=None)
    tage = None
    seit_text = None
    if seit is not None:
        tage = round((reset - seit) / VORTAG, TAGE_STELLEN)
        ortszeit = seit.astimezone(ANZEIGE_ZONE) if seit.utcoffset() is not None else seit
        seit_text = ("spätestens seit " + ortszeit.strftime("%d.%m. %H:%M") + " · "
                     + _deutsch(tage, VERHAELTNIS_FORMAT) + " Tage vor dem Reset")
    return {"max_prozent": max(prozent for zeit, prozent in punkte), "seit": seit,
            "tage_vor_reset": tage, "seit_text": seit_text, "reset": reset,
            "letzte_messung": max(zeit for zeit, prozent in punkte),
            "unvollstaendig": False}


def ausgeschoepft(reihen, jetzt):
    """Gruppierung nach Reset; laufende und letzte volle Woche strikt getrennt.

    Konten ohne aktuelle abgeschlossene Messwoche bleiben im Nenner und
    werden im Text ausdruecklich mit ihrer Anzahl als unbekannt genannt.
    """
    konten = {}
    unbekannt = []
    wochenzahlen = []
    voll = NULL
    for konto, punkte in reihen.items():
        gruppen = []
        letzter_reset = None
        for zeit, prozent, reset in sorted(punkte, key=lambda p: p[LETZTER_INDEX]):
            if zeit > jetzt or zeit > reset:
                continue
            if letzter_reset is None or reset - letzter_reset >= RESET_TOLERANZ:
                gruppen.append([])
            gruppen[LETZTER_INDEX].append((zeit, prozent, reset))
            letzter_reset = reset
        gruppen.sort(key=lambda gruppe: max(zeit for zeit, prozent, reset in gruppe))
        wochen_konto = []
        for index, gruppe in enumerate(gruppen):
            reset = max(gruppe, key=lambda p: p[ERSTER_INDEX])[LETZTER_INDEX]
            wochenpunkte = [(zeit, prozent) for zeit, prozent, roh_reset in gruppe]
            if index + INKLUSIV_TAG < len(gruppen):
                wechsel = min(zeit for zeit, prozent, roh_reset in gruppen[index + INKLUSIV_TAG])
                if wechsel < reset:
                    reset = wechsel
                    wochenpunkte = [(zeit, prozent) for zeit, prozent in wochenpunkte if zeit < wechsel]
            if wochenpunkte:
                wochen_konto.append(_woche(wochenpunkte, reset))
        for woche in wochen_konto:
            woche['unvollstaendig'] = (woche['reset'] < jetzt
                and woche['max_prozent'] < VOLL_PROZENT
                and woche['reset'] - woche['letzte_messung'] > VORTAG)
        vergangen = [woche for woche in wochen_konto if woche["reset"] < jetzt]
        laufend = [woche for woche in wochen_konto if woche["reset"] >= jetzt]
        letzte_woche = None
        laufende_woche = None
        wochenzahlen.append(len(vergangen))
        if vergangen and jetzt - vergangen[LETZTER_INDEX]["reset"] < WOCHE:
            letzte_woche = vergangen[LETZTER_INDEX]
            if letzte_woche["max_prozent"] >= VOLL_PROZENT:
                voll += INKLUSIV_TAG
        else:
            unbekannt.append(konto)
        if laufend:
            laufende_woche = laufend[LETZTER_INDEX]
        konten[konto] = {"letzte_woche": letzte_woche, "laufende_woche": laufende_woche}
    wochen = min(wochenzahlen, default=NULL)
    pillen = []
    if wochen < BELASTBARE_WOCHEN:
        einheit = "Woche" if wochen == INKLUSIV_TAG else "Wochen"
        pillen.append(f"vorläufig, {wochen} {einheit} in Orca")
    unvollstaendig = sum(bool(w['letzte_woche'] and w['letzte_woche']['unvollstaendig'])
                         for w in konten.values())
    return {"konten": konten, "ausgeschoepft": voll, "gesamt": len(konten),
            "unbekannt": unbekannt, "wochen": wochen, "pillen": pillen,
            "text": (f"Letzte volle Woche: {voll} von {len(konten)} Claude-Konten ausgeschöpft (ab 95 %)"
                     + (f", {len(unbekannt)} unbekannt" if unbekannt else "")
                     + (f", {unvollstaendig} nicht bis zum Ende gemessen" if unvollstaendig else ""))}


def _heute() -> date:
    return date.today()


def _jetzt():
    return datetime.now(timezone.utc).isoformat()


def _preis_setzen(eintraege, betrag, ab, heute):
    """Wirksame Preise ersetzen, zukuenftige behalten; Beginn und Ende schuetzen."""
    reihe = sorted(eintraege, key=lambda a: a['ab'] or '')
    erster = reihe[0]['ab']
    if erster and ab < erster:
        ab = erster
    treffer = [a for a in reihe if (a['ab'] or '') <= ab
               and (a['bis'] is None or a['bis'] >= ab)]
    if not treffer:
        raise EingabeAbgewiesen('An diesem Tag lief das Abo nicht')
    alt = treffer[0]
    # Router-Entscheid E8c-2: Erstpreis fuellt genau diesen leeren Abschnitt,
    # auch ohne Beginn. Eigene Folgepreise sind keine zu ersetzende Korrektur.
    if alt['betrag'] is None and (alt['ab'] is None or ab == alt['ab']):
        return [{**a, 'betrag': betrag} if a is alt else dict(a) for a in reihe], ab
    weg = []
    neu = {**alt, 'betrag': betrag, 'ab': ab}
    ersetzt = [neu]
    # Zusammenhaengende Segmente verschmelzen, Luecken aber erhalten.
    for a in reihe[reihe.index(alt) + 1:]:
        if a['ab'] > heute:
            break
        weg.append(a)
        ende = ersetzt[-1]['bis']
        if ende is not None and _datum(a['ab']) == _datum(ende) + VORTAG:
            ersetzt[-1]['bis'] = a['bis']
        else:
            ersetzt.append({**a, 'betrag': betrag})
    rest = [a for a in reihe if a is not alt and a not in weg]
    if (alt['ab'] or '') < ab:
        try:
            bis = (_datum(ab) - VORTAG).isoformat()
        except OverflowError as exc:
            raise EingabeAbgewiesen('Vortag nicht darstellbar') from exc
        rest.append({**alt, 'bis': bis})
    else:
        neu['ab'] = alt['ab']
    return sorted([*rest, *ersetzt], key=lambda a: a['ab'] or ''), ab


def _wirksame_eingaben(journal):
    """Rueckwaerts auswerten: nur wirksame Ruecknahmen sperren ihre Ziele."""
    stellen = {}
    for i, z in enumerate(journal):
        if z['zeit'] in stellen:
            raise EingabeAbgewiesen('Diese Kennung ist nicht eindeutig')
        stellen[z['zeit']] = i
    gesperrt = set()
    wirksam = set()
    for i in reversed(range(len(journal))):
        argv = journal[i]['eingabe']
        if i not in gesperrt:
            wirksam.add(i)
            if argv[0] == 'zuruecknehmen':
                if len(argv) != 2 or argv[1] not in stellen or stellen[argv[1]] >= i:
                    raise EingabeAbgewiesen('Ruecknahme im Journal hat kein eindeutiges frueheres Ziel')
                gesperrt.add(stellen[argv[1]])
    return wirksam


def _preisstelle(argv):
    if argv[0] in {'abo', 'preis', 'ende', 'weiter'}:
        return ('abo', *argv[1:3])
    if argv[0] == 'kurs':
        return ('kurs',)
    return None


def _vergleichsstand(daten):
    stand = _stand(daten)
    for feld in ('abos', 'aufladungen'):
        stand[feld].sort(key=lambda x: json.dumps(x, sort_keys=True))
    return stand


def _neu_abspielen(journal, wirksam, start, bisher_wirksam=None):
    neu = {**deepcopy(journal[start]['vorher']), 'journal': []}
    for i in range(start, len(journal)):
        z = journal[i]
        if i not in wirksam or z['eingabe'][0] == 'zuruecknehmen':
            continue
        try:
            zeitpunkt = datetime.fromisoformat(z['zeit'])
            if zeitpunkt.utcoffset() is None:
                raise ValueError('Zeitzone fehlt')
            tag = zeitpunkt.astimezone(ANZEIGE_ZONE).date()
        except (ValueError, OverflowError) as exc:
            raise EingabeAbgewiesen('Datum der Journal-Eingabe nicht bestimmbar: ' + z['zeit']) from exc
        try:
            _anwenden(neu, z['eingabe'], heute=tag, journalisieren=False, journal_davor=journal[:i])
        except EingabeAbgewiesen as exc:
            if bisher_wirksam is not None and i not in bisher_wirksam:
                raise EingabeAbgewiesen('Voraussetzung fehlt für ' + ' '.join(z['eingabe'])
                    + ': ' + str(exc) + '. Bitte zuerst deren Rücknahme aufheben.',
                    blockierende_eingabe=dict(zeit=z['zeit'], eingabe=list(z['eingabe']), art='voraussetzung')) from exc
            raise EingabeAbgewiesen('Eine spätere Eingabe baut darauf auf: '
                + ' '.join(z['eingabe']) + '. Bitte zuerst diese zurücknehmen.',
                blockierende_eingabe=dict(zeit=z['zeit'], eingabe=list(z['eingabe']), art='spaeter')) from exc
    return _stand(neu)


def _zuruecknehmen(daten, zeit):
    journal = daten['journal']
    stellen = [i for i, z in enumerate(journal) if z['zeit'] == zeit]
    if not stellen:
        raise EingabeAbgewiesen('Diese Eingabe gibt es nicht mehr')
    if len(stellen) != 1:
        raise EingabeAbgewiesen('Diese Kennung ist nicht eindeutig')
    alt = _wirksame_eingaben(journal)
    if stellen[0] not in alt:
        raise EingabeAbgewiesen('Diese Eingabe ist schon zurueckgenommen')
    # Die virtuelle Ruecknahme benoetigt noch keine neue Zeit-Kennung.
    # Ihre Wirkung entspricht einem weiteren rueckwaerts ausgewerteten Sperr-Pfeil.
    neu_journal = [*journal, {'zeit': None, 'eingabe': ['zuruecknehmen', zeit]}]
    neu = _wirksame_eingaben(neu_journal) - {len(journal)}
    # Abgespielt wird ab der fruehesten Eingabe, deren Wirkung sich jetzt aendert:
    # aeltere Ruecknahmen und Handkorrekturen stecken schon im Stand davor.
    start = min(alt ^ neu)
    stellen_je_zeit = {z['zeit']: i for i, z in enumerate(journal)}
    while True:
        # Eine Ruecknahme ab hier mit frueherem Ziel braucht den Stand vor dem Ziel.
        # Es zaehlen nur wirksame Ruecknahmen: eine schon zurueckgenommene hat
        # keine Wirkung und darf auch kein ungueltiges Ziel haben.
        ziele = [stellen_je_zeit[z['eingabe'][1]] for i, z in enumerate(neu_journal[start:], start)
                 if i in alt | neu and z['eingabe'][0] == 'zuruecknehmen']
        if min(ziele, default=start) >= start:
            break
        start = min(ziele)
    try:
        bisher = _neu_abspielen(journal, alt, start)
    except EingabeAbgewiesen as exc:
        raise EingabeAbgewiesen('Abspielen ergibt nicht den heutigen Zustand: ' + str(exc)) from exc
    if _vergleichsstand(bisher) != _vergleichsstand(daten):
        raise EingabeAbgewiesen('Abspielen ergibt nicht den heutigen Zustand; nichts zurueckgenommen')
    for i in sorted(alt ^ neu):
        stelle = _preisstelle(journal[i]['eingabe'])
        if stelle is not None and any(
                j > i and _preisstelle(journal[j]['eingabe']) == stelle for j in neu):
            raise EingabeAbgewiesen('Danach wurde an derselben Stelle etwas geaendert')
    ergebnis = _neu_abspielen(journal, neu, start, bisher_wirksam=alt)
    for feld in OPTIONALE_DATENFELDER - ergebnis.keys():
        daten.pop(feld, None)
    daten.update(ergebnis)
    return []


def absage(abos, anbieter, bezeichnung, datum, heute):
    """Abschnitte, die `ende` mit `datum` ganz absagt, sonst [].

    Nur wenn die ganze Reihe erst nach heute beginnt und `datum` der Tag vor
    ihrem Beginn ist. Jedes andere Ende vor dem Beginn bleibt abgewiesen.
    """
    reihe = [a for a in abos if (a['anbieter'], a['bezeichnung']) == (anbieter, bezeichnung)]
    if not reihe or not all(a['ab'] is not None and a['ab'] > heute.isoformat() for a in reihe):
        return []
    vortag = (_datum(min(a['ab'] for a in reihe)) - VORTAG).isoformat()
    return reihe if datum == vortag else []


def _erst_durch_anlage_aufladbar(journal, anbieter):
    """Wahr, wenn erst eine Anlage den Anbieter aufladbar gemacht hat.

    Massgeblich ist der Stand vor der juengsten Anlage, vor der er kein Abo
    hatte. Ohne solche Anlage im Journal kam er nicht durch sie hinzu.
    """
    for z in reversed(journal):
        if (z['eingabe'][:2] == ['abo', anbieter]
                and not any(a['anbieter'] == anbieter for a in z['vorher']['abos'])):
            return anbieter not in z['vorher']['aufladbar']
    return False


def _anwenden(daten, argv, *, heute=None, journalisieren=True, zeitpunkt=None, journal_davor=None):
    """journal_davor: beim Neu-Abspielen die Eintraege vor dieser Eingabe."""
    if argv == ["zurueck"]:
        if not daten["journal"]:
            raise EingabeAbgewiesen("Journal ist leer")
        vorher = daten["journal"].pop()["vorher"]
        for feld in OPTIONALE_DATENFELDER - vorher.keys():
            daten.pop(feld, None)
        daten.update(deepcopy(vorher))
        return
    if journalisieren:
        zeitpunkt = _jetzt() if zeitpunkt is None else zeitpunkt
        heute = datetime.fromisoformat(zeitpunkt).astimezone(ANZEIGE_ZONE).date()
    vorher = _stand(daten)
    meldungen = []
    match argv:
        case ["abo", anbieter, bezeichnung, betrag, *optionen]:
            _text(anbieter)
            _text(bezeichnung)
            betrag = _eingabe_betrag(betrag)
            beginn = None
            flags = set()
            iterator = iter(optionen)
            for option in iterator:
                if option in flags or option not in {"ab", "aufladbar", "neu"}:
                    raise EingabeAbgewiesen("Unbekannte oder doppelte Abo-Option")
                flags.add(option)
                if option == "ab":
                    datum = next(iterator, None)
                    beginn = _datum(datum).isoformat()
            bekannt = anbieter in BEKANNTE_ANBIETER or any(
                a["anbieter"] == anbieter for a in daten["abos"])
            if not bekannt and "neu" not in flags:
                raise EingabeAbgewiesen("Unbekannter Anbieter braucht neu")
            passend = [a for a in daten["abos"]
                       if (a["anbieter"], a["bezeichnung"]) == (anbieter, bezeichnung)]
            if passend:
                alt = max(passend, key=lambda a: a["ab"] or "")
                if beginn is None:
                    tag = heute.isoformat()
                    laufend = [a for a in passend
                               if (a["ab"] is None or a["ab"] <= tag)
                               and (a["bis"] is None or a["bis"] >= tag)]
                    if not laufend:
                        raise EingabeAbgewiesen("Kein laufender Eintrag; nutze abo mit ab <Datum>")
                    laufend[ERSTER_INDEX]["betrag"] = betrag
                else:
                    if ((alt["ab"] is not None and beginn <= alt["ab"])
                            or (alt["bis"] is not None and beginn <= alt["bis"])):
                        raise EingabeAbgewiesen("ab muss nach dem juengsten Eintrag liegen")
                    if alt["bis"] is None:
                        try:
                            alt["bis"] = (_datum(beginn) - VORTAG).isoformat()
                        except OverflowError as exc:
                            raise EingabeAbgewiesen("Vortag nicht darstellbar") from exc
            if not passend or beginn is not None:
                daten["abos"].append({"anbieter": anbieter, "bezeichnung": bezeichnung,
                                      "betrag": betrag, "ab": beginn, "bis": None})
            if "aufladbar" in flags and anbieter not in daten["aufladbar"]:
                daten["aufladbar"].append(anbieter)
        case ["ende", anbieter, bezeichnung, datum]:
            _datum(datum)
            passend = [a for a in daten["abos"]
                       if (a["anbieter"], a["bezeichnung"]) == (anbieter, bezeichnung)]
            abgesagt = entfernt = absage(daten["abos"], anbieter, bezeichnung, datum, heute)
            if not entfernt:
                ziele = [a for a in passend if a["ab"] is None or a["ab"] <= datum]
                if not ziele:
                    raise EingabeAbgewiesen("Abo nicht gefunden")
                ziel = max(ziele, key=lambda a: a["ab"] or "")
                entfernt = [a for a in passend if a["ab"] is not None and a["ab"] > datum]
                if not (entfernt and ziel["bis"] is not None and ziel["bis"] < datum):
                    ziel["bis"] = datum
            daten["abos"] = [a for a in daten["abos"] if a not in entfernt]
            # Eine Absage darf keinen aufladbaren Anbieter ohne Abo zuruecklassen,
            # den es ohne die Anlage nicht gaebe (sonst "Preis fehlt" fuer immer).
            if (abgesagt
                    and not any(x["anbieter"] == anbieter for x in [*daten["abos"], *daten["aufladungen"]])
                    and _erst_durch_anlage_aufladbar(
                        daten["journal"] if journal_davor is None else journal_davor, anbieter)):
                daten["aufladbar"] = [name for name in daten["aufladbar"] if name != anbieter]
        case ["aufladung", anbieter, datum, betrag]:
            if anbieter not in daten["aufladbar"]:
                raise EingabeAbgewiesen("Anbieter nicht aufladbar; nutze abo ... aufladbar")
            if anbieter not in BEKANNTE_ANBIETER and not any(
                    a["anbieter"] == anbieter for a in daten["abos"]):
                raise EingabeAbgewiesen("Unbekannter Anbieter")
            daten["aufladungen"].append({"anbieter": anbieter,
                                          "datum": _datum(datum).isoformat(),
                                          "betrag": _eingabe_betrag(betrag)})
            marken = [f for f in daten.get('keine_aufladung', [])
                      if (f['anbieter'], f['monat']) != (anbieter, datum[:7])]
            if marken:
                daten['keine_aufladung'] = marken
            else:
                daten.pop('keine_aufladung', None)
        case ['preis', anbieter, bezeichnung, betrag, 'ab', datum]:
            passend = [a for a in daten['abos']
                       if (a['anbieter'], a['bezeichnung']) == (anbieter, bezeichnung)]
            if not passend:
                raise EingabeAbgewiesen('Abo nicht gefunden')
            neu, ab = _preis_setzen(passend, _eingabe_betrag(betrag), _datum(datum).isoformat(), heute.isoformat())
            # Jedes Segment am bisherigen Platz ersetzen; fremde Abos nicht umsortieren.
            zuordnung = {id(a): [n for n in neu if n['ab'] == a['ab']] for a in passend}
            neue_segmente = [n for n in neu if not any(n['ab'] == a['ab'] for a in passend)]
            ziel = next(a for a in passend if (a['ab'] or '') <= ab and (a['bis'] is None or a['bis'] >= ab))
            zuordnung[id(ziel)].extend(neue_segmente)
            daten['abos'] = [n for a in daten['abos'] for n in zuordnung.get(id(a), [a])]
            argv = [*argv[:5], ab]
        case ['weiter', anbieter, bezeichnung]:
            passend = [a for a in daten['abos']
                       if (a['anbieter'], a['bezeichnung']) == (anbieter, bezeichnung)]
            if not passend or (letzter := max(passend, key=lambda a: a['ab'] or ''))['bis'] is None:
                raise EingabeAbgewiesen('Kein beendetes Abo')
            letzter['bis'] = None
        case ['keine-aufladung', anbieter, monat]:
            _monat(monat)
            if anbieter not in daten['aufladbar']:
                raise EingabeAbgewiesen('Anbieter nicht aufladbar; nutze abo ... aufladbar')
            if any(z['anbieter'] == anbieter and z['datum'][:7] == monat for z in daten['aufladungen']):
                raise EingabeAbgewiesen('In diesem Monat ist schon eine Aufladung eingetragen')
            marke = {'anbieter': anbieter, 'monat': monat}
            if marke in daten.get('keine_aufladung', []):
                raise EingabeAbgewiesen('Dieser Monat ist schon so eingetragen')
            daten.setdefault('keine_aufladung', []).append(marke)
        case ['zuruecknehmen', zeit]:
            meldungen = _zuruecknehmen(daten, zeit)
        case ["kurs", wert, einheit, datum]:
            if einheit not in {"usd-je-eur", "eur-je-usd"}:
                raise EingabeAbgewiesen("Kurs braucht usd-je-eur oder eur-je-usd")
            kurs = _zahl(wert)
            if einheit == "eur-je-usd":
                kurs = KEHRWERT_ZAEHLER / kurs
            daten["kurs"] = {"usd_je_eur": kurs, "datum": _datum(datum).isoformat()}
        case _:
            raise EingabeAbgewiesen("Unbekannter Unterbefehl oder falsche Argumentzahl")
    _daten_pruefen(_stand(daten))
    if not journalisieren:
        return meldungen
    zeit = zeitpunkt
    kennungen = {z['zeit'] for z in daten['journal']}
    # Alte Kennungen bleiben Text laut Journal-Vertrag, nur die eigene Zeit wird gerechnet.
    while zeit in kennungen:
        zeit = (datetime.fromisoformat(zeit) + timedelta(microseconds=1)).isoformat()
    daten["journal"].append({"zeit": zeit, "eingabe": list(argv), "vorher": vorher})
    return meldungen


def _abo_zeile(aktion, abo):
    preistext = "Preis fehlt" if abo["betrag"] is None else f"{abo['betrag']:.2f} EUR"
    return (f"{aktion}: {abo['anbieter']} {abo['bezeichnung']} | "
            f"{preistext} | ab {abo['ab'] or 'Beginn'} | bis {abo['bis'] or 'offen'}")


def _klartext(text, strom):
    """Ausgabe-Systemgrenze: unbekodierbare Zeichen ersetzen, Daten behalten."""
    encoding = getattr(strom, "encoding", None) or "utf-8"
    print(text.encode(encoding, errors="replace").decode(encoding), file=strom)


class NichtsGeschrieben(RuntimeError):
    """Programm- oder Datenfehler vor dem Schreiben: die Liste ist unveraendert."""


def ausfuehren(argv: list[str], erwartete_zeit=None, *, ablage_meldungen=None, verworfene_abos=None, vorpruefung=None, zeitpunkt=None, bestaetigung=None, abweisung_details=None):
    """Code, Ausgabezeilen, Fehlerzeilen; keine Ausgabe auf Prozess-Stroeme.

    Optionale Liste ablage_meldungen erhaelt Ablage-Hinweise getrennt, damit
    das Fenster sie zeigt, ohne die bestehende CLI-Ausgabe zu veraendern.
    verworfene_abos erhaelt nach erfolgreichem Schreiben die unter dem Schloss
    entfernten Preis-Eintraege; so muss das Fenster keinen CLI-Text zerlegen.

    abweisung_details erhaelt bei Abweisung den strukturierten Journal-Bezug
    {zeit, eingabe, art} einer blockierenden Eingabe, ohne CLI-Text zu zerlegen.
    bestaetigung ist eine optionale Ergebnis-Liste: nach bestaetigtem Schreiben
    erhaelt sie Zeit und Eingabe aus genau diesem Schreibvorgang (kein Nachlesen).
    zeitpunkt ist optional eine bereits einmal gelesene ISO-Zeit mit Zone;
    der Dienst nutzt sie auch fuer seine Vorpruefung. Sonst unter dem Schloss.
    vorpruefung(daten) darf mit EingabeAbgewiesen abbrechen und laeuft unter
    dem Schloss auf dem frisch gelesenen Stand, bevor etwas geaendert wird.
    erwartete_zeit schuetzt Ruecknahme vor fremder neuer Eingabe. Vergleich
    erfolgt im Aenderungs-Callback, also unter dem Ablage-Schloss.
    """
    if argv == ["zeigen"]:
        try:
            daten = lade_preisliste()
        except QuelleNichtLesbar as exc:
            return ABWEISUNG, [], [str(exc)]
        # Nur Zeit und Eingabe, keine zurueckgenommenen Daten aus vorher-Snapshots.
        ausgabe = _stand(daten)
        ausgabe["journal"] = [{"zeit": z["zeit"], "eingabe": z["eingabe"]}
                              for z in daten["journal"]]
        return ERFOLG, [json.dumps(ausgabe, ensure_ascii=True, indent=JSON_EINRUECKUNG)], []
    meldungen = []
    abweisung = []
    aenderungszeilen = []
    verworfene_daten = []
    gespeicherte_eingabe = []

    def aenderung(roh):
        try:
            daten = _aus_ablage(roh, meldungen)
            vorher_abos = deepcopy(daten["abos"])
            if argv == ['zurueck'] and erwartete_zeit is not None:
                if not daten['journal'] or daten['journal'][-1]['zeit'] != erwartete_zeit:
                    raise EingabeAbgewiesen('Die letzte Eingabe hat sich geaendert. Bitte zuerst die neue letzte Eingabe ansehen.')
            # Genau ein Zeitpunkt fuer Vorpruefung, Tagesrechnung und Journal.
            eingabezeit = _jetzt() if zeitpunkt is None else zeitpunkt
            if vorpruefung is not None:
                vorpruefung(daten)
            ruecknahme = None
            if len(argv) == 2 and argv[0] == 'zuruecknehmen':
                ruecknahme = next((z['eingabe'] for z in daten['journal'] if z['zeit'] == argv[1]), None)
            rueckmeldungen = _anwenden(daten, argv, zeitpunkt=eingabezeit)
            if daten['journal'] and argv != ['zurueck']:
                z = daten['journal'][-1]
                gespeicherte_eingabe.append(dict(zeit=z['zeit'], eingabe=list(z['eingabe'])))
            if ruecknahme is not None:
                aenderungszeilen.extend(rueckmeldungen)
                aenderungszeilen.append('Zurueckgenommen: ' + ' '.join(ruecknahme))
            if argv and argv[ERSTER_INDEX] == 'preis':
                aenderungszeilen.append('Preis gilt ab ' + daten['journal'][-1]['eingabe'][-1])
            if argv and argv[ERSTER_INDEX] in {"abo", "ende", "preis", "weiter"}:
                for abo in daten["abos"]:
                    if abo not in vorher_abos:
                        aenderungszeilen.append(_abo_zeile("Geaendert", abo))
                if argv[ERSTER_INDEX] in {"ende", "preis"}:
                    for abo in vorher_abos:
                        # Ein leerer Preis, der jetzt gefuellt wird, ist kein Verlust.
                        gleicher_beginn_ersetzt = (
                            argv[ERSTER_INDEX] == "preis"
                            and abo['betrag'] is not None
                            and (abo['anbieter'], abo['bezeichnung']) == tuple(argv[1:3])
                            and any(alt['ab'] == abo['ab'] and alt['betrag'] != abo['betrag']
                                    for alt in daten['abos']
                                    if (alt['anbieter'], alt['bezeichnung']) == tuple(argv[1:3])))
                        if gleicher_beginn_ersetzt or not any(all(alt[feld] == abo[feld]
                                       for feld in ("anbieter", "bezeichnung", "ab"))
                                   for alt in daten["abos"]):
                            aenderungszeilen.append(_abo_zeile("Verworfen", abo))
                            verworfene_daten.append(deepcopy(abo))
            if argv and argv[ERSTER_INDEX] == "kurs":
                kurs = daten["kurs"]
                aenderungszeilen.append(
                    f"Kurs: {format(kurs['usd_je_eur'], KURS_FORMAT)} USD je EUR | {kurs['datum']}")
            return daten
        except (EingabeAbgewiesen, QuelleNichtLesbar) as exc:
            if (abweisung_details is not None and isinstance(exc, EingabeAbgewiesen)
                    and exc.blockierende_eingabe is not None):
                abweisung_details.append(deepcopy(exc.blockierende_eingabe))
            abweisung.append(str(exc))
            return None
        except Exception as exc:
            # Diese Funktion laeuft ganz vor dem Schreiben der Ablage.
            raise NichtsGeschrieben('Vor dem Schreiben gescheitert') from exc

    geschrieben = ablage_zustand.aendere(ABLAGE_NAME, aenderung, meldungen.append)
    if ablage_meldungen is not None:
        ablage_meldungen.extend(meldungen)
    if abweisung:
        return ABWEISUNG, [], [abweisung.pop()]
    if not geschrieben:
        return NICHT_GESCHRIEBEN, [], ['Nicht geschrieben: ' + '; '.join(meldungen)]
    if verworfene_abos is not None:
        verworfene_abos.extend(verworfene_daten)
    if bestaetigung is not None:
        bestaetigung.extend(gespeicherte_eingabe)
    return ERFOLG, aenderungszeilen, []


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[PROGRAMM_ARGUMENTE:]
    code, ausgabe, fehler = ausfuehren(argv)
    for zeile in ausgabe:
        _klartext(zeile, sys.stdout)
    for zeile in fehler:
        _klartext(zeile, sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
