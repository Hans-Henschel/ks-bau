#!/usr/bin/env python3
"""langfuse_modell_bericht — stehender Modell-Bericht aus Langfuse (W3-E1, #1506).

Zelle = Modell x Rolle x Aufgabenart (`pruef_art/anlass`). Je Zelle: Laeufe, Urteile,
Trefferquote (`fund_bestaetigt`), Quote uebersehen, Erstrunden-GO (`audit_go_runde1`),
Einigkeit (`urteil_stimmt_mit_zweitpruefer`), mittlere Dauer, Kosten; jede Quote mit
Fallzahl und 95-%-Wilson-Bereich (`scipy`, keine eigene Formel). Unter 30 Faellen steht
„zu wenig Faelle“. Nur lesende GETs ueber `spuren_backend._anfrage`.
Prompt-Fassung = Aufschluesselung IN der Zelle, kein Zellen-Merkmal (Fallzahl).
Nur --hinweise-schreiben schreibt eine Datei: W3-E2-Vorschlaege in die Ablage;
Langfuse bleibt ausschliesslich lesend.

Bewusste Abweichung zu Plan B3: statt fester Tagesbloecke wird das Fenster als Ganzes abgefragt und
erst bei 1000 Zeilen halbiert, bis zum Tagesblock; ein Tagesblock am Limit bricht laut ab (gleiche
Sicherheit, weniger Abfragen). Hochrechnung „Wochen bis 30“ nennt alle Zellen.

Messbefund 2026-11-11 (Grundlage der Form): die Metrics-API gruppiert Scores nur nach
`observationId`, nicht nach Huellen-Merkmalen; Modell/Rolle/Art kommen darum aus den
Huellen (`cli_adapter.run`) und werden ueber die Beobachtungs-ID verbunden. Kosten stehen
an der Huelle nie (immer 0), nur an den Kind-Beobachtungen derselben Spur (`traceId`).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import modell_hinweise  # noqa: E402
import spuren_backend as sb  # noqa: E402
from scipy.stats import binomtest  # noqa: E402

MIN_FAELLE = 30
"""Wert 30 · Quelle: Plan B3 (Untergrenze 30-50 Faelle, Hamel Husain) · Konsequenz: darunter
„zu wenig Faelle“ statt Quote (der Wilson-Bereich bleibt in der JSON-Ausgabe)."""

KONFIDENZ = 0.95
"""Wert 95 % · Quelle: Plan B3 (Wilson) · Konsequenz: breite Bereiche bei wenig Faellen."""

UEBERSEHEN_FENSTER_TAGE = 14
"""Wert 14 Tage · Quelle: Plan B3 ⚠ BAUCH · Konsequenz: GO-Laeufe, deren Welle juenger als 14
Tage gelandet ist, zaehlen nicht in den Nenner der Quote uebersehen."""

ZEILEN_LIMIT = sb.METRICS_ROW_LIMIT
"""Wert 1000 · Quelle: Plan B3 / spuren_backend (HTTP 400 darueber) · Konsequenz: erreicht ein
Block das Limit, wird er halbiert bis zum Tagesblock; ein Tagesblock am Limit bricht laut ab."""

HUELLEN_MAX_SEITEN = 50
"""Wert 50 Seiten x `sb.SEITE_LIMIT` (50 000 Huellen) · Quelle: Entscheid dieses Baus ⚠ BAUCH
(heute ~10 000 Huellen, 8-10 Seiten) · Konsequenz: erreicht = lauter Abbruch, kein Abschneiden."""

HUELLEN_VORLAUF_TAGE = 90
"""Wert 90 Tage · Quelle: Entscheid dieses Baus ⚠ BAUCH · Konsequenz: Scores werden auch an
Huellen verbunden, die bis zu 90 Tage VOR dem Fenster liefen; weiter zurueck steht der Score
als „ohne Huelle“ in den Warnungen."""

KOSTEN_CHUNK = 100
"""Wert 100 Spuren je Kosten-Abfrage · Quelle: Messung 2026-11-11 — 525 IDs in der GET-URL geben
HTTP 431, 100 laufen · Konsequenz: ~1 Abfrage je 100 Huellen im Fenster (`--ohne-kosten`)."""

STANDARD_FENSTER_TAGE = 28
"""Wert 28 Tage (4 Wochen) · Quelle: Entscheid dieses Baus ⚠ BAUCH · Konsequenz: ohne `--von`
reicht das Fenster 28 Tage bis `--bis`."""

HUELLE = sb.HUELLE_NAME
N_URTEIL, N_FUND, N_STIMMT = sb.URTEIL_NAME, "fund_bestaetigt", "urteil_stimmt_mit_zweitpruefer"
N_ERST_GO, N_LANDEN = "audit_go_runde1", "landen_tests_gruen"
N_UEBERSEHEN, N_PAAR = "fehler_uebersehen", "go_paar_signal"
N_NACHPRUEFUNG, N_SICHTUNG = "go_nachpruefung", "go_sichtung"
KATEGORIE_NAMEN = (N_URTEIL, N_PAAR, N_NACHPRUEFUNG, N_SICHTUNG)
BOOLEAN_NAMEN = (N_FUND, N_STIMMT, N_ERST_GO, N_LANDEN, N_UEBERSEHEN)
ROLLE_SCHLUESSEL = ("rolle", "attributes.langsmith.metadata.rolle")
"""Messung 2026-11-11 an 9 855 Huellen: direkt `rolle` 0, unter `attributes.langsmith.metadata.rolle`
6 050 (Sammel-Dienst bildet `rolle` nicht ab, Cross-Cut). Fehlt beides: „(ohne Rolle)“."""
KEINE_ROLLE = "(ohne Rolle)"
FASSUNG_SCHLUESSEL = ("prompt_fassung", "attributes.langsmith.metadata.prompt_fassung")
"""Messung 2026-12-02: direkt 0, unter attributes 8471 von 20603 Huellen;
fehlt beides: KEINE_FASSUNG."""
KEINE_FASSUNG = "(ohne Fassung)"


class BerichtFehler(Exception):
    """Lauter Abbruch mit Ursache."""


# --------------------------------------------------------------------------- #
# Zeit
# --------------------------------------------------------------------------- #
def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).isoformat()


def _tag_start(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)


def _parse_tag(text: str) -> date:
    try:
        return date.fromisoformat(str(text)[:10])
    except ValueError:
        raise BerichtFehler("Datum nicht lesbar: %r (erwartet YYYY-MM-DD)" % text) from None


# --------------------------------------------------------------------------- #
# Abfragen
# --------------------------------------------------------------------------- #
def _metrics(abfrage: dict) -> list:
    antwort = sb._anfrage("GET", "/api/public/v2/metrics", {"query": json.dumps(abfrage)})
    zeilen = antwort.get("data") if isinstance(antwort, dict) else None
    if not isinstance(zeilen, list):
        raise BerichtFehler("Langfuse v2/metrics: Antwort ohne `data`-Liste")
    return zeilen


def _block_zeilen(bauer, von: datetime, bis: datetime) -> list:
    """Zeilen fuer [von, bis); erreicht der Block das Limit, wird halbiert (Tagesblock = Minimum)."""
    zeilen = _metrics(bauer(von, bis))
    if len(zeilen) < ZEILEN_LIMIT:
        return zeilen
    tage = (bis - von).days
    if tage <= 1:
        raise BerichtFehler("Metrics-Tagesblock %s erreicht das Zeilen-Limit %d — Zeilen koennten "
                            "fehlen, Abbruch statt stillem Abschneiden" % (von.date(), ZEILEN_LIMIT))
    mitte = von + timedelta(days=(tage + 1) // 2)
    return _block_zeilen(bauer, von, mitte) + _block_zeilen(bauer, mitte, bis)


def _score_abfrage(view: str, wert_feld: str, namen: tuple):
    def bauer(von: datetime, bis: datetime) -> dict:
        return {"view": view,
                "dimensions": [{"field": f} for f in
                               ("name", wert_feld, "observationId", "timestampDay")],
                "metrics": [{"measure": "count", "aggregation": "count"}],
                "filters": [{"column": "name", "operator": "any of", "type": "stringOptions",
                             "value": list(namen)}],
                "fromTimestamp": _iso(von), "toTimestamp": _iso(bis),
                "orderBy": [{"field": "count_count", "direction": "desc"}],
                "config": {"row_limit": ZEILEN_LIMIT}}
    return bauer


def scores_holen(namen_kat: tuple, namen_bool: tuple, von: datetime, bis: datetime) -> list:
    """Score-Zeilen {name, wert, obs, tag, anzahl}; BOOLEAN ueber `scores-boolean` (Reissleine)."""
    out: list = []
    for namen, view, feld in ((namen_kat, "scores-categorical", "stringValue"),
                              (namen_bool, "scores-boolean", "booleanValue")):
        if not namen:
            continue
        for z in _block_zeilen(_score_abfrage(view, feld, namen), von, bis):
            anzahl = z.get("count_count")
            out.append({"name": z.get("name"), "wert": z.get(feld), "obs": z.get("observationId"),
                        "tag": str(z.get("timestampDay") or "")[:10],
                        "anzahl": anzahl if isinstance(anzahl, int) and anzahl > 0 else 1})
    return out


def huellen_holen(von: datetime, bis: datetime) -> list:
    """Huellen `cli_adapter.run` mit Startzeit in [von, bis) — Cursor-Schleife, Seiten-Grenze laut."""
    huellen: list = []
    cursor = None
    for _seite in range(HUELLEN_MAX_SEITEN):
        params = {"fields": "core,basic,time,metadata", "limit": sb.SEITE_LIMIT,
                  "fromStartTime": _iso(von), "toStartTime": _iso(bis),
                  "filter": json.dumps([{"type": "string", "column": "name",
                                         "operator": "=", "value": HUELLE}])}
        if cursor:
            params["cursor"] = cursor
        antwort = sb._anfrage("GET", "/api/public/v2/observations", params)
        daten = antwort.get("data") if isinstance(antwort, dict) else None
        if not isinstance(daten, list):
            raise BerichtFehler("Langfuse v2/observations: Antwort ohne `data`-Liste")
        huellen.extend(b for b in daten if b.get("name") == HUELLE)
        meta = antwort.get("meta")
        cursor = meta.get("cursor") if isinstance(meta, dict) else None
        if not cursor:
            return huellen
    raise BerichtFehler("Huellen-Abfrage: Seiten-Grenze %d erreicht, Cursor noch offen — Huellen "
                        "koennten fehlen (HUELLEN_MAX_SEITEN)" % HUELLEN_MAX_SEITEN)


def kosten_holen(huellen: list) -> dict:
    """traceId -> Summe `totalCost` (USD) der Spur; nur Spuren mit Kosten > 0 (Kind-Beobachtungen)."""
    kosten: dict = {}
    geordnet = sorted(huellen, key=lambda h: h.get("startTime") or "")
    for i in range(0, len(geordnet), KOSTEN_CHUNK):
        teil = geordnet[i:i + KOSTEN_CHUNK]
        starts = [_hstart(h) for h in teil]
        abfrage = {"view": "observations", "dimensions": [{"field": "traceId"}],
                   "metrics": [{"measure": "totalCost", "aggregation": "sum"}],
                   "filters": [{"column": "traceId", "operator": "any of", "type": "stringOptions",
                                "value": [h["traceId"] for h in teil]}],
                   "fromTimestamp": _iso(min(starts) - timedelta(days=1)),
                   "toTimestamp": _iso(max(starts) + timedelta(days=2)),
                   "orderBy": [{"field": "sum_totalCost", "direction": "desc"}],
                   "config": {"row_limit": ZEILEN_LIMIT}}
        for z in _metrics(abfrage):
            if (z.get("sum_totalCost") or 0) > 0:
                kosten[z["traceId"]] = z["sum_totalCost"]
    return kosten


def _hstart(h: dict) -> datetime:
    text = str(h.get("startTime") or "")
    try:
        t = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise BerichtFehler("Huelle %s ohne lesbare Startzeit" % h.get("id")) from None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


# --------------------------------------------------------------------------- #
# Rechnen
# --------------------------------------------------------------------------- #
def quote(k: int, n: int) -> dict:
    """Quote mit 95-%-Wilson-Bereich (scipy); n=0 -> keine Werte."""
    if n <= 0:
        return {"k": 0, "n": 0, "quote": None, "von": None, "bis": None, "zu_wenig": True}
    ci = binomtest(k, n).proportion_ci(confidence_level=KONFIDENZ, method="wilson")
    return {"k": k, "n": n, "quote": k / n, "von": ci.low, "bis": ci.high, "zu_wenig": n < MIN_FAELLE}


def _meta(h: dict) -> dict:
    m = h.get("metadata")
    return m if isinstance(m, dict) else {}


def zelle_von(h: dict) -> tuple:
    m = _meta(h)
    rolle = next((str(m[s]) for s in ROLLE_SCHLUESSEL if m.get(s)), KEINE_ROLLE)
    art = "%s/%s" % (m.get("pruef_art") or "(leer)", m.get("anlass") or "(leer)")
    return str(m.get("model") or "(ohne Modell)"), rolle, art


def fassung_von(h: dict) -> str:
    m = _meta(h)
    return next((str(m[s]) for s in FASSUNG_SCHLUESSEL if m.get(s)), KEINE_FASSUNG)


def _leer() -> dict:
    return {"laeufe": 0, "dauer": [], "kosten": [], "urteile": defaultdict(int),
            "fassungen": defaultdict(int), "fund": [0, 0], "stimmt": [0, 0], "erst_go": [0, 0],
            "go_nenner": 0, "go_w2": 0, "go_w8": 0, "go_w8b": 0, "go_union": 0,
            "hinweis": 0, "bestaetigt": 0, "verworfen": 0, "unentscheidbar": 0}


def _zaehle(paar: list, wert, anzahl: int) -> None:
    paar[1] += anzahl
    paar[0] += anzahl if wert is True else 0


def rechne(huellen: list, im_fenster: set, scores: dict, nachlauf: dict, kosten: dict,
           von: date, bis: date, heute: date) -> dict:
    """Bericht-Struktur aus Huellen (alle) + Scores. `im_fenster` = IDs der Huellen im Fenster."""
    nach_id = {h["id"]: h for h in huellen}
    zellen: dict = defaultdict(_leer)
    warn = {"ohne_huelle": defaultdict(int), "ohne_landedatum": 0, "zu_jung": 0}
    for h in huellen:
        if h["id"] in im_fenster:
            z = zellen[zelle_von(h)]
            z["laeufe"] += 1
            z["fassungen"][fassung_von(h)] += 1
            if h.get("latency") is not None:
                z["dauer"].append(float(h["latency"]))
            if h.get("traceId") in kosten:
                z["kosten"].append(kosten[h["traceId"]])
    # Landedatum je Welle: spaetester Tag eines gruenen `landen_tests_gruen` (W1a-E2)
    landung: dict = {}
    for s in nachlauf.get(N_LANDEN, []):
        h = nach_id.get(s["obs"])
        if h is not None and s["wert"] is True and _meta(h).get("welle_id"):
            w = _meta(h)["welle_id"]
            landung[w] = max(landung.get(w, ""), s["tag"])
    # Normale Scores (Fenster)
    for name, paarname in ((N_FUND, "fund"), (N_STIMMT, "stimmt"), (N_ERST_GO, "erst_go")):
        for s in scores.get(name, []):
            h = nach_id.get(s["obs"])
            if h is None:
                warn["ohne_huelle"][name] += s["anzahl"]
                continue
            _zaehle(zellen[zelle_von(h)][paarname], s["wert"], s["anzahl"])
    gesamt_urteile = 0
    go_ids: set = set()
    for s in scores.get(N_URTEIL, []):
        gesamt_urteile += s["anzahl"]
        h = nach_id.get(s["obs"])
        if h is None:
            warn["ohne_huelle"][N_URTEIL] += s["anzahl"]
            continue
        zellen[zelle_von(h)]["urteile"][str(s["wert"])] += s["anzahl"]
        if s["wert"] == "GO":
            go_ids.add(s["obs"])
    # Quote uebersehen: Nenner nur GO-Laeufe mit Landung >= 14 Tage zurueck; W2/W8 getrennt, Union einmal
    w2 = {s["obs"] for s in nachlauf.get(N_UEBERSEHEN, []) if s["wert"] is True}
    w8 = {s["obs"] for s in nachlauf.get(N_PAAR, []) if s["wert"] == "uebersehen"}
    # Fallmengen statt Score-Summen: ein GO-Lauf hoechstens einmal (W3-E1).
    hinweise = {s["obs"] for s in nachlauf.get(N_NACHPRUEFUNG, []) if s["wert"] == "uebersehen"}
    # "ausstehend" invalidiert die alte Sichtung nach geaendertem Vermerk.
    # Nur explizit bestaetigt/verworfen zaehlen als gesichtet (auch Praezision).
    bestaetigt = hinweise & {s["obs"] for s in nachlauf.get(N_SICHTUNG, []) if s["wert"] == "bestaetigt"}
    verworfen = hinweise & {s["obs"] for s in nachlauf.get(N_SICHTUNG, []) if s["wert"] == "verworfen"}
    if bestaetigt & verworfen:
        raise BerichtFehler("go_sichtung: widerspruechliche Werte an derselben Huelle")
    unentscheidbar = {s["obs"] for s in nachlauf.get(N_NACHPRUEFUNG, []) if s["wert"] == "unentscheidbar"}
    for feld, ids in (("hinweis", hinweise - bestaetigt - verworfen),
                      ("bestaetigt", bestaetigt), ("verworfen", verworfen),
                      ("unentscheidbar", unentscheidbar)):
        for oid in ids:
            h = nach_id.get(oid)
            if h is None:
                warn["ohne_huelle"][N_NACHPRUEFUNG] += 1
            elif oid in go_ids:
                zellen[zelle_von(h)][feld] += 1
    for oid in go_ids:
        h = nach_id.get(oid)
        if h is None:
            continue
        gelandet = landung.get(_meta(h).get("welle_id"))
        if not gelandet:
            warn["ohne_landedatum"] += 1
            continue
        if (heute - _parse_tag(gelandet)).days < UEBERSEHEN_FENSTER_TAGE:
            warn["zu_jung"] += 1
            continue
        z = zellen[zelle_von(h)]
        z["go_nenner"] += 1
        z["go_w2"] += oid in w2
        z["go_w8"] += oid in w8
        z["go_w8b"] += oid in bestaetigt
        z["go_union"] += (oid in w2) or (oid in w8) or (oid in bestaetigt)
    # Router-Urteile je Woche (Zeitpunkt = Score-Tag)
    fund_tage = [s["tag"] for s in scores.get(N_FUND, []) if s["tag"]]
    anfang = max(von, _parse_tag(min(fund_tage))) if fund_tage else von
    wochen = max(((bis - anfang).days + 1) / 7.0, 1 / 7.0)     # ab dem ersten Router-Urteil im Fenster
    fund_n = sum(s["anzahl"] for s in scores.get(N_FUND, []))
    je_zelle: dict = defaultdict(int)
    for s in scores.get(N_FUND, []):
        h = nach_id.get(s["obs"])
        if h is not None:
            m, r, _a = zelle_von(h)
            je_zelle[(m, r)] += s["anzahl"]
    prognose = [{"modell": m, "rolle": r, "n": n, "je_woche": n / wochen,
                 "wochen_bis_30": max((MIN_FAELLE - n) / (n / wochen), 0.0)}
                for (m, r), n in sorted(je_zelle.items(), key=lambda kv: -kv[1])]
    hat = {n: bool(scores.get(n) or nachlauf.get(n)) for n in (*BOOLEAN_NAMEN, *KATEGORIE_NAMEN)}
    zeilen = []
    for (modell, rolle, art), z in sorted(zellen.items(), key=lambda kv: (-kv[1]["laeufe"], kv[0])):
        zeilen.append({
            "modell": modell, "rolle": rolle, "aufgabenart": art,
            "prompt_fassungen": dict(sorted(z["fassungen"].items(), key=lambda p: (-p[1], p[0]))),
            "laeufe": z["laeufe"], "urteile": dict(z["urteile"]),
            "trefferquote": quote(*z["fund"]), "einigkeit": quote(*z["stimmt"]),
            "erstrunden_go": quote(*z["erst_go"]),
            "nachpruefung": {"hinweis_ungesichtet": z["hinweis"], "bestaetigt": z["bestaetigt"],
                             "verworfen": z["verworfen"], "unentscheidbar": z["unentscheidbar"],
                             "praezision": quote(z["bestaetigt"], z["bestaetigt"] + z["verworfen"])},
            "uebersehen": {"quelle_vorhanden": hat[N_UEBERSEHEN] or hat[N_PAAR] or bool(bestaetigt),
                            "nenner_go": z["go_nenner"], "w2": z["go_w2"], "w8": z["go_w8"],
                            "w8b": z["go_w8b"],
                           "gesamt": quote(z["go_union"], z["go_nenner"])},
            "dauer_s": sum(z["dauer"]) / len(z["dauer"]) if z["dauer"] else None,
            "kosten_usd": sum(z["kosten"]) / len(z["kosten"]) if z["kosten"] else None,
            "kosten_n": len(z["kosten"])})
    fund_alle = sum(z["fund"][1] for z in zellen.values())
    return {"fenster": {"von": von.isoformat(), "bis": bis.isoformat(), "heute": heute.isoformat()},
            "pruef_urteil_gesamt": gesamt_urteile,
            "huellen_im_fenster": len(im_fenster),
            "herkunft": {"fund_bestaetigt": fund_alle, "fund_bestaetigt_gesamt": fund_n,
                          "go_paar_signal": sum(s["anzahl"] for s in nachlauf.get(N_PAAR, [])),
                          "go_nachpruefung": len({s["obs"] for s in nachlauf.get(N_NACHPRUEFUNG, [])}),
                          "go_sichtung": len({s["obs"] for s in nachlauf.get(N_SICHTUNG, [])}),
                         "fehler_uebersehen": sum(s["anzahl"] for s in nachlauf.get(N_UEBERSEHEN, [])),
                         "landen_tests_gruen": sum(s["anzahl"] for s in nachlauf.get(N_LANDEN, []))},
            "router_urteile_je_woche": fund_n / wochen, "prognose": prognose,
            "warnungen": {"ohne_huelle": dict(warn["ohne_huelle"]),
                          "go_ohne_landedatum": warn["ohne_landedatum"],
                          "go_zu_jung": warn["zu_jung"]},
            "zellen": zeilen}


# --------------------------------------------------------------------------- #
# Ausgabe
# --------------------------------------------------------------------------- #
def _q(q: dict, vorhanden: bool = True) -> str:
    if not vorhanden or q["n"] == 0:
        return "keine Werte"
    if q["zu_wenig"]:
        return "zu wenig Fälle (n=%d)" % q["n"]
    return "%.0f %% [%.0f–%.0f] n=%d" % (q["quote"] * 100, q["von"] * 100, q["bis"] * 100, q["n"])


def text(b: dict) -> str:
    f, h, w = b["fenster"], b["herkunft"], b["warnungen"]
    z = ["# Modell-Bericht · %s bis %s (UTC, bis inklusive) · Stand %s" % (f["von"], f["bis"], f["heute"]),
         "pruef_urteil im Fenster: %d Werte (Hüllen im Fenster: %d)" % (b["pruef_urteil_gesamt"],
                                                                      b["huellen_im_fenster"]),
         "",
         "| Modell | Rolle | Aufgabenart | Prompt-Fassung | Läufe | Trefferquote (Router-Urteil, ungeeicht) "
         "| Übersehen (W2 `fehler_uebersehen` + W8 Paar-Signal + W8b bestaetigt, ungeeicht) "
         "| Hinweis (ungesichtet) | bestätigt | verworfen | Präzision | unentscheidbar "
         "| Erstrunden-GO | Einigkeit | Ø Dauer s | Ø Kosten USD |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in b["zellen"]:
        u = r["uebersehen"]
        ue = _q(u["gesamt"], u["quelle_vorhanden"])
        if u["quelle_vorhanden"] and u["nenner_go"]:
            ue += " (W2 %d · W8 %d · W8b %d)" % (u["w2"], u["w8"], u["w8b"])
        kosten = ("%.2f (n=%d)" % (r["kosten_usd"], r["kosten_n"])) if r["kosten_usd"] is not None \
            else "keine Werte"
        n = r["nachpruefung"]
        z.append("| %s | %s | %s | %s | %d | %s | %s | %d | %d | %d | %s | %d | %s | %s | %s | %s |" % (
            r["modell"], r["rolle"], r["aufgabenart"],
            "; ".join("%s (%d)" % (f, n) for f, n in r["prompt_fassungen"].items()),
            r["laeufe"], _q(r["trefferquote"]), ue,
            n["hinweis_ungesichtet"], n["bestaetigt"], n["verworfen"], _q(n["praezision"]), n["unentscheidbar"],
            _q(r["erstrunden_go"]), _q(r["einigkeit"]),
            "%.0f" % r["dauer_s"] if r["dauer_s"] is not None else "keine Werte", kosten))
    z += ["", "## Herkunft und Fallzahl",
          "- `go_nachpruefung` = Hintergrund-Urteil, ungeeicht (%d Faelle); `go_sichtung` = Router-Sichtung (%d Faelle). "
          "Ungesichtete Hinweise sind keine Fehlurteile; Praezision = bestaetigt je gesichtet, ohne unentscheidbar."
          % (h["go_nachpruefung"], h["go_sichtung"]),
          "- Kosten-Legende: Claude = Listenpreis-Gegenwert (keine Rechnung); OpenCode = echte Betraege des Anbieters; Nachpruefer laufen ueber opencode (echte Betraege).",
          "- Auswahl-Verzerrung durch Hilfsdatei-Filter: nur eigenstaendige Papiere ohne _runtime/, "
          "Bau_System.worktrees/ oder Bau_System.fremd werden nachgeprueft.",
          "- Auswahl-Verzerrung durch Landungs-Filter: kanonischer Ticket-PR-Merge ab Commit-Datum plus gleiche Patch-ID (--verbatim) eines eingebrachten Commits; Aenderungs-Nachweis, kein identischer Gesamtstand. Leere oder beim Rebase veraenderte Patches sowie Laeufe ausserhalb des Ticket-Wegs fallen heraus.",
          "- Landungs-Nachweis über die Änderung des geprüften Commits; enthielt der Zweig davor Änderungen, die nicht gelandet sind, gilt der Fall trotzdem als gelandet (Audit-Einwand 692657b51b58, bewusst hingenommen).",
          "- `fund_bestaetigt` = Router-Urteil, ungeeicht (%d Werte im Fenster, %d davon einer Hülle "
          "zugeordnet)." % (h["fund_bestaetigt_gesamt"], h["fund_bestaetigt"]),
          "- `go_paar_signal` = Paar-Signal, Router-bestätigt, ungeeicht (%d Werte, bis heute gelesen)."
          % h["go_paar_signal"],
          "- `fehler_uebersehen` = W2 „Folge von“ (%d Werte, bis heute gelesen); ein GO-Lauf zählt "
          "höchstens einmal als übersehen." % h["fehler_uebersehen"],
          "- Nenner „übersehen“: nur GO-Läufe, deren Welle ≥ %d Tage gelandet ist (Landung = Tag von "
          "`landen_tests_gruen`, %d Werte). Ohne Landedatum: %d GO-Läufe ausgeschlossen; zu jung: %d."
          % (UEBERSEHEN_FENSTER_TAGE, h["landen_tests_gruen"], w["go_ohne_landedatum"], w["go_zu_jung"]),
          "- Kosten nur dort, wo die Spur der Hülle Kosten trägt (Kind-Beobachtungen); sonst „keine Werte“.",
          "", "## Pflicht-Hinweise",
          "1. „Übersehen“ ist nur ein **Mindestwert**: Router-Urteile gibt es nur zu NO-GOs, und W2 findet "
          "nur Fehler, die später auffallen.",
          "2. **Auswahl-Verzerrung** je Aufgabenart: bewertet wird nur, was ein Prüfer beanstandet hat, und "
          "jedes Modell bekommt andere Aufgaben.",
          "3. Neue Router-Urteile je Woche: **%.1f** (seit dem ersten im Fenster). Wochen bis %d Fälle in einer Zelle "
          "Modell × Rolle:" % (b["router_urteile_je_woche"], MIN_FAELLE)]
    for p in b["prognose"]:                       # alle Zellen, keine Kuerzung
        z.append("   - %s / %s: %d Urteile, %.1f je Woche → ca. %.0f Wochen bis %d"
                 % (p["modell"], p["rolle"], p["n"], p["je_woche"], p["wochen_bis_30"], MIN_FAELLE))
    if not b["prognose"]:
        z.append("   - keine Werte")
    if w["ohne_huelle"]:
        z += ["", "⚠ Scores ohne Hülle im Lesefenster (nicht in Zellen): %s"
              % json.dumps(w["ohne_huelle"], ensure_ascii=False)]
    return "\n".join(z)


# --------------------------------------------------------------------------- #
# Ablauf
# --------------------------------------------------------------------------- #
def bericht(von: date, bis: date, heute: date | None = None, kosten_lesen: bool = True) -> dict:
    heute = heute or datetime.now(timezone.utc).date()
    if bis < von:
        raise BerichtFehler("--bis liegt vor --von")
    t_von, t_bis = _tag_start(von), _tag_start(bis) + timedelta(days=1)
    t_heute = _tag_start(max(heute, bis)) + timedelta(days=1)
    # Huellen bis `heute`: `landen_tests_gruen` haengt an der juengsten Bau-Huelle der Welle (bewertung:703-722),
    # die nach dem Berichtsende liegen kann; das Landedatum darf nicht vom Fenster abhaengen.
    huellen = huellen_holen(t_von - timedelta(days=HUELLEN_VORLAUF_TAGE), t_heute)
    im_fenster = {h["id"] for h in huellen if t_von <= _hstart(h) < t_bis}
    fenster = scores_holen(KATEGORIE_NAMEN[:1], (N_FUND, N_STIMMT, N_ERST_GO), t_von, t_bis)
    nachlauf = scores_holen((N_PAAR, N_NACHPRUEFUNG, N_SICHTUNG), (N_LANDEN, N_UEBERSEHEN), t_von, t_heute)
    kosten = kosten_holen([h for h in huellen if h["id"] in im_fenster]) if kosten_lesen else {}
    gruppiert: dict = defaultdict(list)
    for s in fenster:
        gruppiert[s["name"]].append(s)
    spaet: dict = defaultdict(list)
    for s in nachlauf:
        spaet[s["name"]].append(s)
    return rechne(huellen, im_fenster, gruppiert, spaet, kosten, von, bis, heute)


def main(argv: list | None = None) -> int:
    heute = datetime.now(timezone.utc).date()
    p = argparse.ArgumentParser(description="Modell-Bericht aus Langfuse (nur lesend).")
    p.add_argument("--von", help="erster Tag YYYY-MM-DD (UTC); Vorgabe: --bis minus %d Tage, also ein Fenster von %d Tagen"
                   % (STANDARD_FENSTER_TAGE - 1, STANDARD_FENSTER_TAGE))
    p.add_argument("--bis", help="letzter Tag YYYY-MM-DD, inklusive Tagesende UTC; Vorgabe: heute")
    p.add_argument("--json", action="store_true", help="Maschinen-Ausgabe statt Tabelle")
    p.add_argument("--ohne-kosten", action="store_true", help="Kosten-Abfragen auslassen (schneller)")
    p.add_argument("--hinweise-schreiben", action="store_true",
                   help="schreibt Vorschläge nach %%LOCALAPPDATA%%/ks-bau/modell_hinweise.json (Standard aus)")
    a = p.parse_args(argv)
    try:
        bis = _parse_tag(a.bis) if a.bis else heute
        von = _parse_tag(a.von) if a.von else bis - timedelta(days=STANDARD_FENSTER_TAGE - 1)
        b = bericht(von, bis, heute, kosten_lesen=not a.ohne_kosten)
    except (BerichtFehler, sb.SpurenBackendFehler) as exc:
        sys.stderr.write("[modell_bericht] FEHLER: %s\n" % exc)
        return 1
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")      # Windows-Konsole: cp1252 kennt „–“/„≥“ nicht
    sys.stdout.write((json.dumps(b, ensure_ascii=False, indent=1) if a.json else text(b)) + "\n")
    if a.hinweise_schreiben:
        hinweise = modell_hinweise.berechne(b["zellen"], MIN_FAELLE)
        f = b["fenster"]
        geschrieben = modell_hinweise.schreibe(hinweise, f["heute"], f["von"], f["bis"], MIN_FAELLE)
        sys.stderr.write("[modell_bericht] Hinweise: %d %s nach %s\n" % (
            len(hinweise), "geschrieben" if geschrieben else "NICHT geschrieben",
            modell_hinweise.ablage_zustand.pfad(modell_hinweise.DATEI)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
