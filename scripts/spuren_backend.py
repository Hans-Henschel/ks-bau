#!/usr/bin/env python3
"""spuren_backend — schmale Weiche fuer Zaehlung und Pruef-Urteile (W-LANGFUSE-LESER-1).

Genau die gebrauchten Operationen, keine Anbieter-Abstraktion:
  * laeufe_der_welle     — die Huellen (`cli_adapter.run`) einer Welle holen, in der
                           Form `extra.metadata`/`start_time`/`feedback_stats`, die
                           Zaehler und Bewertung lesen
  * huellen_zu_pruefung  — die Huellen einer `pruefung_id` finden
  * urteil_anhaengen     — Score/Feedback `pruef_urteil` an eine Huelle haengen
  * score_haengen        — Bewertungs-Wert mit fester Kennung an eine Huelle haengen

Backend-Wahl: Umgebungsvariable KS_SPUREN_BACKEND = `langfuse` (Standard).
Der fruehere Rueckfall-Modus ist mit UMSTIEG-1 E6c entfernt und meldet laut; ein
unbekannter Wert ist ein lauter Fehler. Es gibt keinen automatischen Rueckfall
und kein Parallel-Schreiben.

Langfuse laeuft ueber die Standardbibliothek (HTTP Basic aus LANGFUSE_PUBLIC_KEY /
LANGFUSE_SECRET_KEY, Basis LANGFUSE_BASE_URL). Schluesselwerte erscheinen nie in
Meldungen; Meldungen nennen nur die Variablen-NAMEN.

Lese-/Schreib-Wege: plan/_runtime/W-LANGFUSE-LESER-1_E0.md (F1 Lese-Weg, F2
Feld-Abbildung, F5 Score), E0b. Live-Nachweis erbracht 2026-10-22: Audit-NO-GO ueber einen
temporaeren Sammel-Dienst (Worktree-Konfiguration) als Score `pruef_urteil` an der Huelle,
Bericht plan/_runtime/W-LANGFUSE-LESER-1_live2_bericht.md.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any

MODUS_LANGFUSE = "langfuse"
_MODI = (MODUS_LANGFUSE,)
ENV_MODUS = "KS_SPUREN_BACKEND"

# --------------------------------------------------------------------------- #
# Grenzwerte — jeder mit Wert · Quelle · Konsequenz (keine stillen Limits).
# --------------------------------------------------------------------------- #
SEITE_LIMIT = 1000
"""Wert 1000 · Quelle: E0 F1 — `limit` max 1000 (5000 -> HTTP 400 `too_big`) ·
Konsequenz: eine Seite holt hoechstens 1000 Beobachtungen; weitere Seiten ueber
`meta.cursor`."""

MAX_SEITEN = 10
"""Wert 10 · Quelle: Entscheid dieses Baus (kein Messwert; gemessene Wellen
liegen bei 2-286 Beobachtungen, E0 F1) · Konsequenz: nach 10 Seiten (10 000
Beobachtungen) bricht die Cursor-Schleife ab; ist dann noch ein Cursor offen, meldet
die Weiche `abgeschnitten=True` — der Zaehler zeigt `nicht bestimmbar`, nie eine
stille Teilzahl."""

LANGFUSE_MAX_LAUFE = 1000
"""Wert 1000 · Quelle: E0 F1 — `limit` max 1000 (5000 -> HTTP 400 `too_big`);
ein hoeheres Aufrufer-Limit wird darum laut abgewiesen (Hinweis Audit
W-LANGFUSE-LESER-1 Runde 1) · Konsequenz: Standard-Obergrenze fuer die Zaehlung
im Modus langfuse; erreicht = `abgeschnitten=True`."""

HTTP_TIMEOUT_S = 10
"""Wert 10 s (Connect+Read in einem) · Quelle: gemessene Lese-Obergrenze der
frueheren Zaehlung, E11b M6: ein toter Endpunkt antwortet nach 7,0 s; die
Instanz laeuft lokal auf 127.0.0.1 (E0) · Konsequenz: ein haengender Dienst
kostet hoechstens ~10 s PRO Aufruf, keine Wiederholung; danach laute
Fehlermeldung."""

METRICS_ROW_LIMIT = 1000
"""Wert 1000 · Quelle: Live-Messung 2026-10-22 gegen die lokale Instanz — `config.row_limit`
> 1000 gibt HTTP 400 (`too_big`, maximum 1000, path query.config.row_limit); E0 F5 hatte
den Wert nur als Pflichtfeld belegt · Konsequenz: liefert die Abfrage >= 1000 Zeilen, ist
sie evtl. abgeschnitten -> laute Fehlermeldung statt stiller Teil-Urteile."""

METRICS_NACHLAUF_TAGE = 1
"""Wert 1 Tag · Quelle: Entscheid dieses Baus (v2/metrics verlangt ein Zeitfenster;
Urteile entstehen nach dem Lauf) · Konsequenz: das Fenster reicht vom fruehesten
Start der Huellen bis jetzt + 1 Tag."""

METRICS_TRACE_BLOCK = 100
"""Wert 100 · Quelle: Live-Messung 2026-11-12: 100 Ids = 4169 Byte,
300 Ids HTTP 200, 400 Ids HTTP 431 · Konsequenz: hoechstens 100 Trace-Ids
je Abfrage, bei 1000 eindeutigen Traces zehn Abfragen statt zu grosser Header."""

HUELLE_NAME = "cli_adapter.run"
"""Name der Huelle (cli_adapter.py TRACE_NAME, E0b B1). Nur Huellen tragen die
Merkmale welle_id/pruefung_id/... (werden nicht an Kinder vererbt, E0 F2)."""

URTEIL_NAME = "pruef_urteil"

# --------------------------------------------------------------------------- #
# Zuordnungs-Merkmale — EINE Quelle fuer beide Lese-Seiten (dieses Modul und
# `gegencheck._urteil_anhaengen`) und fuer den Vertrags-Test
# (`tests/test_otel_collector.py`). Die Lese-Seite liest sie DIREKT aus
# `metadata`; Langfuse legt einen direkten Schluessel nur an, wenn der
# Sammel-Dienst das Roh-Merkmal nach `langfuse.trace.metadata.<name>` kopiert
# (`config/otel_collector.yaml`, `attributes/langfuse_ks`). Sonst landet es
# unter `metadata.attributes.*` (E0 F2) und die Zuordnung findet nichts.
# Quelle der Namen: `cli_adapter._trace_felder` (TRACE_METADATA_FELDER).
# --------------------------------------------------------------------------- #
MERKMAL_WELLE = "welle_id"
MERKMAL_SET = "set_id"
MERKMAL_PRUEFUNG = "pruefung_id"
MERKMAL_PRUEF_ART = "pruef_art"
MERKMAL_ANLASS = "anlass"
MERKMAL_PRUEF_PLATZ = "pruef_platz"
MERKMAL_PRUEF_VERSUCH = "pruef_versuch"
MERKMAL_PRUEF_RUNDE = "pruef_runde"

ZUORDNUNGS_MERKMALE = (
    MERKMAL_WELLE,
    MERKMAL_SET,
    MERKMAL_PRUEFUNG,
    MERKMAL_PRUEF_ART,
    MERKMAL_ANLASS,
    MERKMAL_PRUEF_PLATZ,
    MERKMAL_PRUEF_VERSUCH,
    MERKMAL_PRUEF_RUNDE,
)
"""Merkmale, an denen die Lese-Seite eine Huelle ihrer Welle bzw. ihrem
Pruefvorgang zuordnet (Abfrage-Filter, Topf-Logik, Urteils-Anhaengen). Der
Sammel-Dienst MUSS sie als `langfuse.trace.metadata.<name>` abbilden — der
Vertrags-Test haelt beide Seiten zusammen."""


class SpurenBackendFehler(Exception):
    """Lauter Fehler der Weiche — Text enthaelt nie einen Schluesselwert."""


def modus() -> str:
    """Gewaehlter Modus; unbekannter Wert = laute Fehlermeldung (kein Rueckfall)."""
    roh = os.environ.get(ENV_MODUS)
    if roh is None or not roh.strip():
        return MODUS_LANGFUSE
    wahl = roh.strip().lower()
    if wahl == "langsmith":
        raise SpurenBackendFehler(
            "%s=%s: Modus entfernt (UMSTIEG-1 E6c) — Langfuse ist der einzige "
            "Anbieter; Variable entfernen oder `langfuse` setzen"
            % (ENV_MODUS, wahl))
    if wahl not in _MODI:
        raise SpurenBackendFehler(
            "%s hat einen unbekannten Wert (erlaubt: %s)"
            % (ENV_MODUS, " | ".join(_MODI)))
    return wahl


# --------------------------------------------------------------------------- #
# Langfuse — HTTP
# --------------------------------------------------------------------------- #
def _zugang() -> tuple:
    namen = ("LANGFUSE_BASE_URL", "LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")
    fehlend = [n for n in namen if not os.environ.get(n, "").strip()]
    if fehlend:
        raise SpurenBackendFehler(
            "Langfuse-Zugang unvollstaendig — Umgebungsvariable(n) nicht gesetzt: %s"
            % ", ".join(fehlend))
    basis = os.environ["LANGFUSE_BASE_URL"].strip().rstrip("/")
    if not basis.lower().startswith(("http://", "https://")):
        raise SpurenBackendFehler("LANGFUSE_BASE_URL muss mit http:// oder https:// beginnen")
    roh = "%s:%s" % (os.environ["LANGFUSE_PUBLIC_KEY"].strip(),
                     os.environ["LANGFUSE_SECRET_KEY"].strip())
    return basis, "Basic " + base64.b64encode(roh.encode("utf-8")).decode("ascii")


def _anfrage(methode: str, pfad: str, params: dict | None = None,
             body: dict | None = None) -> Any:
    """Ein HTTP-Aufruf an Langfuse; Antwort als JSON. Tests ersetzen diese Funktion."""
    basis, auth = _zugang()
    url = basis + pfad
    if params:
        url += "?" + urllib.parse.urlencode(params)
    daten = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=daten, method=methode)  # noqa: S310 - _zugang prueft die konfigurierte Basis auf HTTP oder HTTPS
    req.add_header("Authorization", auth)
    req.add_header("Accept", "application/json")
    if daten is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_S) as antwort:  # noqa: S310 - _zugang prueft die konfigurierte Basis auf HTTP oder HTTPS
            text = antwort.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise SpurenBackendFehler("Langfuse %s %s -> HTTP %d" % (methode, pfad, exc.code)) from None
    except (urllib.error.URLError, OSError) as exc:
        raise SpurenBackendFehler("Langfuse nicht erreichbar bei %s (%s)"
                                  % (pfad, type(exc).__name__)) from None
    try:
        return json.loads(text) if text.strip() else {}
    except ValueError:
        raise SpurenBackendFehler("Langfuse %s %s: Antwort ist kein JSON" % (methode, pfad)) from None


def _metadaten_filter(schluessel: str, wert: str) -> str:
    return json.dumps([{"type": "stringObject", "column": "metadata",
                        "key": schluessel, "operator": "=", "value": str(wert)}])


def _als_lauf(beob: dict) -> dict:
    """Langfuse-Beobachtung -> Lauf-Form des Zaehlers (E0 F2)."""
    meta = beob.get("metadata")
    return {"id": beob.get("id"), "trace_id": beob.get("traceId"),
            "start_time": beob.get("startTime"),
            "extra": {"metadata": meta if isinstance(meta, dict) else {}},
            "feedback_stats": None}


def _huellen_holen(schluessel: str, wert: str, limit: int, *, ohne_sitzungen=False) -> tuple:
    """Cursor-Schleife ueber v2/observations (E0 F1); (laeufe, abgeschnitten)."""
    laeufe: list = []
    cursor = None
    for _seite in range(MAX_SEITEN):
        params = {"fields": "core,basic,time,metadata,usage,model",
                  "limit": SEITE_LIMIT,
                  "filter": _metadaten_filter(schluessel, wert)}
        if cursor:
            params["cursor"] = cursor
        antwort = _anfrage("GET", "/api/public/v2/observations", params)
        daten = antwort.get("data") if isinstance(antwort, dict) else None
        if not isinstance(daten, list):
            raise SpurenBackendFehler("Langfuse v2/observations: Antwort ohne `data`-Liste")
        for b in daten:
            if b.get("name") != HUELLE_NAME:
                continue
            lauf = _als_lauf(b)
            if ohne_sitzungen and lauf["extra"]["metadata"].get(MERKMAL_ANLASS) == "sitzung":
                continue
            laeufe.append(lauf)
        meta = antwort.get("meta")
        cursor = meta.get("cursor") if isinstance(meta, dict) else None
        if len(laeufe) >= limit:
            return laeufe[:limit], True
        if not cursor:
            return laeufe, False
    return laeufe, True                      # MAX_SEITEN erreicht, Cursor noch offen


def _start(lauf: dict) -> datetime:
    text = str(lauf.get("start_time") or "")
    try:
        gelesen = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise SpurenBackendFehler("Huelle %s ohne lesbare Startzeit" % lauf.get("id")) from None
    return gelesen if gelesen.tzinfo else gelesen.replace(tzinfo=timezone.utc)


def _urteile_haengen(laeufe: list) -> None:
    """Urteile (Score `pruef_urteil`) per v2/metrics lesen und als `feedback_stats`
    an die Huellen haengen (E0 F5; /scores ist in v4 404)."""
    if not laeufe:
        return
    trace_ids = {}
    for lauf in laeufe:
        trace_id = lauf.get("trace_id")
        if not trace_id:
            raise SpurenBackendFehler("Huelle %s ohne trace_id" % lauf["id"])
        trace_ids[trace_id] = None
    trace_ids = list(trace_ids)
    von = min(_start(l) for l in laeufe)
    bis = datetime.now(timezone.utc) + timedelta(days=METRICS_NACHLAUF_TAGE)
    abfrage = {
        "view": "scores-categorical",
        "dimensions": [{"field": f} for f in
                       ("name", "stringValue", "observationId", "traceId")],
        "metrics": [{"measure": "count", "aggregation": "count"}],
        "filters": [{"column": "name", "operator": "=", "type": "string",
                     "value": URTEIL_NAME}],
        "fromTimestamp": von.isoformat(), "toTimestamp": bis.isoformat(),
        "orderBy": [{"field": "count_count", "direction": "desc"}],
        "config": {"row_limit": METRICS_ROW_LIMIT},
    }
    nach_huelle: dict = {}
    paeckchen = (len(trace_ids) + METRICS_TRACE_BLOCK - 1) // METRICS_TRACE_BLOCK
    for nr, start in enumerate(range(0, len(trace_ids), METRICS_TRACE_BLOCK), 1):
        abfrage["filters"] = [
            {"column": "name", "operator": "=", "type": "string", "value": URTEIL_NAME},
            {"column": "traceId", "operator": "any of", "type": "stringOptions",
             "value": trace_ids[start:start + METRICS_TRACE_BLOCK]},
        ]
        antwort = _anfrage("GET", "/api/public/v2/metrics", {"query": json.dumps(abfrage)})
        zeilen = antwort.get("data") if isinstance(antwort, dict) else None
        if not isinstance(zeilen, list):
            raise SpurenBackendFehler("Langfuse v2/metrics: Antwort ohne `data`-Liste")
        if len(zeilen) >= METRICS_ROW_LIMIT:
            raise SpurenBackendFehler(
                "Langfuse v2/metrics: Paeckchen %d von %d: row_limit %d erreicht "
                "— Urteile evtl. abgeschnitten" % (nr, paeckchen, METRICS_ROW_LIMIT))
        for z in zeilen:
            if z.get("name") != URTEIL_NAME or not z.get("stringValue"):
                continue
            werte = nach_huelle.setdefault(z.get("observationId"), {})
            anzahl = z.get("count_count")
            anzahl = anzahl if isinstance(anzahl, int) and anzahl > 0 else 1
            werte[str(z["stringValue"])] = werte.get(str(z["stringValue"]), 0) + anzahl
    for lauf in laeufe:
        werte = nach_huelle.get(lauf["id"])
        if werte:
            lauf["feedback_stats"] = {URTEIL_NAME: {"n": sum(werte.values()),
                                                    "values": werte}}


# --------------------------------------------------------------------------- #
# Operationen
# --------------------------------------------------------------------------- #
def laeufe_der_welle(welle_id: str, limit: int | None = None) -> tuple:
    """(laeufe, abgeschnitten) — Huellen zur Kennung (welle_id oder set_id).

    Je Teilabfrage gilt das Aufruferlimit fuer echte Laeufe (Standard
    LANGFUSE_MAX_LAUFE 1000); Sitzungs-Pakete zaehlen nicht zum Mengenlimit.
    Die bestehende Seitengrenze MAX_SEITEN gilt weiterhin. Vereinigung auf
    limit gekuerzt und laut als abgeschnitten markiert. Erste Abfrage hat
    bei gleicher Id Vorrang.
    """
    modus()
    limit = LANGFUSE_MAX_LAUFE if limit is None else limit
    # Kein Leser dieser Operation benoetigt Verbrauchs-Pakete. Bereits vor
    # den Teilabfrage-Limits auslassen, nicht erst nach deren Kuerzung.
    erste, a1 = _huellen_holen(MERKMAL_WELLE, welle_id, limit, ohne_sitzungen=True)
    zweite, a2 = _huellen_holen(MERKMAL_SET, welle_id, limit, ohne_sitzungen=True)
    nach_id = {}
    for lauf in erste + zweite:
        nach_id.setdefault(lauf["id"], lauf)
    laeufe = list(nach_id.values())
    abgeschnitten = a1 or a2 or len(laeufe) > limit
    laeufe = laeufe[:limit]
    _urteile_haengen(laeufe)
    return laeufe, abgeschnitten


def huellen_zu_pruefung(pruefung_id: str, limit: int, *, vollstaendig: bool = False) -> list:
    """Huellen (Laeufe) zu einer `pruefung_id`.

    `vollstaendig=True` verlangt alle Huellen: Mengen- oder Seitengrenze mit
    abgeschnittenem Ergebnis wirft SpurenBackendFehler statt einer Teilliste.
    Bestehende Such-Aufrufer koennen weiterhin begrenzte Teillisten lesen.
    """
    modus()
    huellen, abgeschnitten = _huellen_holen(MERKMAL_PRUEFUNG, pruefung_id, limit)
    if vollstaendig and abgeschnitten:
        raise SpurenBackendFehler(
            "Huellen-Abfrage zur Pruefung %s abgeschnitten "
            "(Mengenlimit %d oder Seitengrenze %d erreicht)"
            % (pruefung_id, limit, MAX_SEITEN))
    return huellen


def graph_beobachtungen(welle_id: str) -> tuple:
    """(beobachtungen, trace_id, abgeschnitten) — alle Beobachtungen eines Graph-Laufs.

    Der Graph schreibt in einen festen Trace aus der Welle-ID (`graph_telemetrie`,
    `Langfuse.create_trace_id(seed=...)`), nicht auf die Huelle; darum eigener Filter
    statt `_huellen_holen`. Angefordert werden nur `core,basic,metadata`, nie die
    Gruppe `io`. Zurueck gehen nur Gerueststuecke: `statusMessage` wird nie weitergegeben,
    nur ob sie als Unterbrechung beginnt."""
    modus()
    trace_id = hashlib.sha256(welle_id.encode("utf-8")).hexdigest()[:32]
    filter_text = json.dumps([{"type": "string", "column": "traceId",
                               "operator": "=", "value": trace_id}])
    beobachtungen: list = []
    cursor = None
    for _seite in range(MAX_SEITEN):
        params = {"fields": "core,basic,metadata", "limit": SEITE_LIMIT, "filter": filter_text}
        if cursor:
            params["cursor"] = cursor
        antwort = _anfrage("GET", "/api/public/v2/observations", params)
        daten = antwort.get("data") if isinstance(antwort, dict) else None
        if not isinstance(daten, list):
            raise SpurenBackendFehler("Langfuse v2/observations: Antwort ohne `data`-Liste")
        for b in daten:
            meta = b.get("metadata")
            meta = meta if isinstance(meta, dict) else {}
            # CHAIN traegt den Schritt direkt, der SPAN-Zwilling unter dem Langsmith-Schluessel.
            schritt = meta["langgraph_step"] if "langgraph_step" in meta else \
                meta.get("attributes.langsmith.metadata.langgraph_step")
            beobachtungen.append({
                "id": b["id"], "name": b["name"], "typ": b["type"],
                "start": b["startTime"], "ende": b.get("endTime"),
                "eltern": b.get("parentObservationId"), "schritt": schritt,
                "halt": str(b.get("statusMessage") or "").startswith("(Interrupt(")})
        meta_seite = antwort.get("meta")
        cursor = meta_seite.get("cursor") if isinstance(meta_seite, dict) else None
        if not cursor:
            return beobachtungen, trace_id, False
    return beobachtungen, trace_id, True      # MAX_SEITEN erreicht, Cursor noch offen


def urteil_anhaengen(huelle, wert: str, kommentar: str = "",
                     ist_go: bool = False) -> None:
    """Urteil `pruef_urteil` (GO | NO-GO | ...) an die Huelle haengen."""
    modus()
    body = {"traceId": huelle["trace_id"], "observationId": huelle["id"],
            "name": URTEIL_NAME, "value": wert, "dataType": "CATEGORICAL"}
    if kommentar:
        body["comment"] = kommentar
    _anfrage("POST", "/api/public/scores", body=body)


# BOOLEAN/NUMERIC/CATEGORICAL: Langfuse-Score-Typen; W8-E1 braucht String-Werte.
SCORE_DATENTYPEN = ("BOOLEAN", "NUMERIC", "CATEGORICAL")


def score_haengen(huelle, name: str, wert, datentyp: str, score_id: str,
                  kommentar: str = "") -> None:
    """Bewertungs-Wert `name` (BOOLEAN 0/1 | NUMERIC | CATEGORICAL nicht-leerer str)
    mit fester Kennung `score_id`
    an die Huelle haengen (W-LANGFUSE-BEWERTUNG-1 E1). Dieselbe `score_id` ersetzt
    laut Langfuse-Doku den alten Wert statt ihn zu verdoppeln (Live-Beleg: Reissleine E1)."""
    modus()
    if datentyp not in SCORE_DATENTYPEN:
        raise SpurenBackendFehler("Datentyp %r unbekannt (erlaubt: %s)"
                                  % (datentyp, " | ".join(SCORE_DATENTYPEN)))
    if datentyp == "CATEGORICAL" and (not isinstance(wert, str) or not wert.strip()):
        raise SpurenBackendFehler("CATEGORICAL braucht einen nicht-leeren String")
    body = {"id": score_id, "traceId": huelle["trace_id"], "observationId": huelle["id"],
            "name": name, "value": wert, "dataType": datentyp}
    if kommentar:
        body["comment"] = kommentar
    _anfrage("POST", "/api/public/scores", body=body)
