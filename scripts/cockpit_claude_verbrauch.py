"""W13 E4a: Orca-Claude-Tagesaggregate zum Standard-Listenpreis lesen.

Abhaengigkeiten: langfuse_modelle.MODELLE (unveraendert), Rechenkern-Fenster
und Claude-Praefix. Konsumenten: noch leer, Anschluss erst in E4c.
Datenvertrag: tage = {date: {modell: {usd: float | None, tokens: Zahl}}};
heute enthaelt nur den laufenden Ortszeit-Tag, mit Stand und Datenalter.
Keine Projektdaten, Sitzungen, Schreiboperationen oder Netzaufrufe.
"""
from datetime import date, datetime, time, timedelta, timezone
import json
import math
import os
from pathlib import Path
from zoneinfo import ZoneInfo

from cockpit_realkosten import ORCA_CLAUDE_PRAEFIX, fenster
from langfuse_modelle import MODELLE

FORMAT_VERSION = 7  # Orca-Quellenform gemessen 23.12.2026, E4a-Brief.
MILLISEKUNDEN = 1000  # Orca scanState-Zeitstempel in Millisekunden.
TOKEN_JE_MIO = 1_000_000  # Einheit aus langfuse_modelle.MODELLE.
STANDARD_STUFE = 0  # W13 Entscheid 5: erste Preisstufe, kein Kontextaufschlag.
NULL = 0  # Nichtnegative Token, Rechenidentitaet, nie fehlender Preis.
EIN_TAG = timedelta(days=1)  # W13: Kalendertage, nicht feste UTC-Dauer.
ZONE = ZoneInfo("Europe/Berlin")  # W13 Entscheid 5: Orca-Ortszeit.
VERBRAUCH_PFAD = Path(os.environ.get("APPDATA", ""), "orca", "orca-claude-usage.json")
TOKEN_FELDER = ("inputTokens", "outputTokens", "cacheReadTokens", "cacheWriteTokens")
PREIS_FELDER = ("eingabe", "ausgabe", "cache_lesen", "cache_schreiben_5m", "cache_schreiben_1h")
CACHE_HINWEIS = "Cache-Dauer angenommen: 1 h"  # W13 Entscheid 5.


class FormatFehler(ValueError):
    """Feste Diagnose ohne Rohwerte, Namen oder Pfade."""


def _zahl(wert):
    if type(wert) not in (int, float) or not math.isfinite(wert) or wert < NULL:
        raise FormatFehler("Zahl ungueltig")
    return wert


def _zeit(wert):
    try:
        return datetime.fromtimestamp(_zahl(wert) / MILLISEKUNDEN, ZONE)
    except (ValueError, OverflowError, OSError):
        raise FormatFehler("Zeit ungueltig") from None


def _tag(wert):
    if not isinstance(wert, str):
        raise FormatFehler("Tag ungueltig")
    try:
        tag = date.fromisoformat(wert)
    except ValueError:
        raise FormatFehler("Tag ungueltig") from None
    if tag.isoformat() != wert:
        raise FormatFehler("Tag ungueltig")
    return tag


def _leer():
    return {"lesbar": False, "hinweis": "Quelle nicht lesbar: Claude-Verbrauch",
            "tage": {}, "heute": {}, "fehlende_tage": [], "modelle_ohne_preis": [],
            "fremde_modelle": [], "stand": None, "scan_fehler": False,
            "cache_dauer_angenommen": False, "pillen": []}


def _projektion(roh, jetzt):
    if (not isinstance(roh, dict) or type(roh.get("schemaVersion")) is not int
            or roh["schemaVersion"] != FORMAT_VERSION
            or not isinstance(roh.get("dailyAggregates"), list)
            or not isinstance(roh.get("scanState"), dict)):
        raise FormatFehler("Form ungueltig")
    scan = roh["scanState"]
    stand = _zeit(scan.get("lastScanCompletedAt"))
    fehler = scan.get("lastScanError")
    if fehler is not None and not isinstance(fehler, str):
        raise FormatFehler("Scan-Status ungueltig")
    heute = jetzt.date()
    von, bis = fenster(heute)
    gruppen = {}
    ohne_preis, fremde = set(), set()
    angenommen = False
    for zeile in roh["dailyAggregates"]:
        if not isinstance(zeile, dict):
            raise FormatFehler("Zeile ungueltig")
        modell = zeile.get("model")
        if not isinstance(modell, str) or not modell.strip():
            raise FormatFehler("Modell ungueltig")
        if not modell.startswith(ORCA_CLAUDE_PRAEFIX):
            fremde.add(modell)
            continue  # Fremde Token/Projekte sind keine benoetigten Claude-Daten.
        tag = _tag(zeile.get("day"))
        token = [_zahl(zeile.get(feld)) for feld in TOKEN_FELDER]
        schreiben = zeile["cacheWriteTokens"]
        fehlt_dauer = "cacheWrite1hTokens" not in zeile
        eine_stunde = schreiben if fehlt_dauer else _zahl(zeile["cacheWrite1hTokens"])
        if eine_stunde > schreiben:
            raise FormatFehler("Cache-Anteil ungueltig")
        gesamt = math.fsum(token)  # 1-h-Token sind ein Anteil, nicht doppelt zaehlen.
        info = MODELLE.get(modell)
        usd = None
        if info is not None:
            # Standard ist bewusst fest: Haiku-Langkontext-Aufschlag gemessen
            # 14,72 von 29.010,72 USD (E4a-Brief), aus Tagesdaten nicht erkennbar.
            preise = info["stufen"][STANDARD_STUFE]["preise"]
            mengen = [zeile["inputTokens"], zeile["outputTokens"], zeile["cacheReadTokens"],
                      schreiben - eine_stunde, eine_stunde]
            usd = math.fsum(menge / TOKEN_JE_MIO * preise[feld]
                            for menge, feld in zip(mengen, PREIS_FELDER))
            _zahl(usd)
            angenommen |= fehlt_dauer
        elif von <= tag <= heute and gesamt > NULL:
            ohne_preis.add(modell)
        werte = gruppen.setdefault(tag, {}).setdefault(modell, {"usd": [], "tokens": []})
        if usd is not None:
            werte["usd"].append(usd)
        werte["tokens"].append(gesamt)
    tage = {tag: {modell: {"usd": math.fsum(w["usd"]) if w["usd"] else None,
                           "tokens": math.fsum(w["tokens"])}
                  for modell, w in sorted(modelle.items())}
            for tag, modelle in sorted(gruppen.items())}
    fehlend = []
    tag = von
    while tag <= bis:
        # Mitternacht des Folgetags konstruieren: DST-Tage haben 23/25 Stunden.
        ende = datetime.combine(tag + EIN_TAG, time.min, ZONE)
        if tag not in tage or stand.astimezone(timezone.utc) < ende.astimezone(timezone.utc):
            fehlend.append(tag)
        tag += EIN_TAG
    pillen = ["Preis fehlt für " + modell for modell in sorted(ohne_preis)]
    if angenommen:
        pillen.append(CACHE_HINWEIS)
    if fehler:
        pillen.append("Orca-Scan mit Fehler")
    return {"lesbar": True, "hinweis": "; ".join(pillen), "tage": tage,
            "heute": {"tag": heute, "modelle": tage.get(heute, {}), "stand": stand.isoformat(),
                      "datenalter_sekunden": (jetzt.astimezone(timezone.utc)
                                              - stand.astimezone(timezone.utc)).total_seconds(),
                      "text": "heute bisher"},
            "fehlende_tage": fehlend, "modelle_ohne_preis": sorted(ohne_preis),
            "fremde_modelle": sorted(fremde), "stand": stand.isoformat(),
            "scan_fehler": bool(fehler), "cache_dauer_angenommen": angenommen, "pillen": pillen}


def lesen(*, jetzt=None):
    """Eine Datei je Aufruf; Format-/Dateifehler bleiben auf diese Quelle begrenzt.

    jetzt ist eine zonierte datetime; ohne Vorgabe aktuelle Europe/Berlin-Zeit.
    Fehler des Aufrufers oder der internen Preistabelle werden nicht versteckt.
    """
    jetzt = datetime.now(ZONE) if jetzt is None else jetzt
    if jetzt.tzinfo is None or jetzt.utcoffset() is None:
        raise ValueError("jetzt braucht eine Zeitzone")
    try:
        roh = json.loads(VERBRAUCH_PFAD.read_text(encoding="utf-8"))
        return _projektion(roh, jetzt.astimezone(ZONE))
    except (OSError, UnicodeError, json.JSONDecodeError, FormatFehler, OverflowError):
        return _leer()
