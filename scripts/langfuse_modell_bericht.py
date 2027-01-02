#!/usr/bin/env python3
"""langfuse_modell_bericht — stehender Modell-Bericht aus Langfuse (W3-E1, #1506).

Zelle = Modell x Rolle x Aufgabenart (`pruef_art/anlass`). Je Zelle: Laeufe, Urteile,
Trefferquote (`fund_bestaetigt`), Quote uebersehen, Audit bestanden (`audit_go_runde1`),
Einigkeit (`urteil_stimmt_mit_zweitpruefer`), mittlere Dauer, Kosten; jede Quote mit
Fallzahl und 95-%-Wilson-Bereich (`scipy`, keine eigene Formel). Unter 30 Faellen steht
„zu wenig Faelle“. Nur lesende GETs ueber `spuren_backend._anfrage`.
Prompt-Fassung = Aufschluesselung IN der Zelle, kein Zellen-Merkmal (Fallzahl).
Nur --hinweise-schreiben schreibt eine Datei: W3-E2-Vorschlaege in die Ablage;
Langfuse bleibt ausschliesslich lesend.

Bewusste Abweichung zu Plan B3: statt fester Tagesbloecke wird das Fenster als Ganzes abgefragt und
erst bei 1000 Zeilen halbiert: ueber einem Tag an Tagesgrenzen, darunter in der Zeit bis zum Block
von 1 Minute; ein kleinster Block am Limit bricht laut ab (gleiche Sicherheit, weniger Abfragen).
Hochrechnung „Wochen bis 30“ nennt alle Zellen.

Messbefund 2026-11-11 (Grundlage der Form): die Metrics-API gruppiert Scores nur nach
`observationId`, nicht nach Huellen-Merkmalen; Modell/Rolle/Art kommen darum aus den
Huellen (`cli_adapter.run`) und werden ueber die Beobachtungs-ID verbunden. Kosten stehen
an der Huelle nie (immer 0), nur an den Kind-Beobachtungen derselben Spur (`traceId`).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import modell_hinweise  # noqa: E402
from langfuse_bewertung import (AUDIT_ZUORDNUNG_MARKE, FUND_EINORDNUNG_NAME,
                               go_scores_lesen, urteil_verwertbar)  # noqa: E402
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
Block das Limit, wird er halbiert bis `KLEINSTER_BLOCK`; ein kleinster Block am Limit bricht laut ab."""

KLEINSTER_BLOCK = timedelta(minutes=1)
"""Wert 1 Minute · Quelle: Entscheid dieses Baus ⚠ BAUCH (Messung: ein Tag mit 1234 Zeilen geht in
Stundenbloecke) · Konsequenz: `ZEILEN_LIMIT` Zeilen in einer Minute = lauter Abbruch."""

METRICS_BIS_ABZUG = timedelta(milliseconds=1)
"""Wert 1 ms · Quelle: Messung 2026-12-30 an v2/metrics (12 von 12 Eintraegen): `toTimestamp` zaehlt
MIT, Zeitstempel haben Millisekunden-Aufloesung · Konsequenz: gesendet wird `bis` minus 1 ms, damit
[von, bis) halboffen bleibt und eine Zeile auf einer Grenze nur einmal zaehlt."""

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
def _metrics(abfrage: dict, *, anfrage=None) -> list:
    leser = sb._anfrage if anfrage is None else anfrage
    antwort = leser("GET", "/api/public/v2/metrics", {"query": json.dumps(abfrage)})
    zeilen = antwort.get("data") if isinstance(antwort, dict) else None
    if not isinstance(zeilen, list):
        raise BerichtFehler("Langfuse v2/metrics: Antwort ohne `data`-Liste")
    return zeilen


def _block_zeilen(bauer, von: datetime, bis: datetime) -> list:
    """Zeilen fuer [von, bis); erreicht der Block das Limit, wird halbiert.

    Ueber einem Tag an Tagesgrenzen, darunter auf ganze Minuten (Minimum `KLEINSTER_BLOCK`);
    die Haelften sind halboffen und schliessen lueckenlos aneinander an (`bauer` uebersetzt das
    ausschliessende `bis` in die einschliessende Server-Grenze).
    """
    zeilen = _metrics(bauer(von, bis))
    if len(zeilen) < ZEILEN_LIMIT:
        return zeilen
    dauer = bis - von
    if dauer <= KLEINSTER_BLOCK:
        raise BerichtFehler("Metrics-Block ab %s UTC erreicht das Zeilen-Limit %d — Zeilen koennten "
                            "fehlen, Abbruch statt stillem Abschneiden"
                            % (von.strftime("%Y-%m-%d %H:%M:%S"), ZEILEN_LIMIT))
    einheit = timedelta(days=1) if dauer > timedelta(days=1) else KLEINSTER_BLOCK
    anzahl = -(-dauer // einheit)                      # aufgerundet, hier mindestens 2
    mitte = von + einheit * ((anzahl + 1) // 2)
    return _block_zeilen(bauer, von, mitte) + _block_zeilen(bauer, mitte, bis)


def _score_abfrage(view: str, wert_feld: str, namen: tuple):
    def bauer(von: datetime, bis: datetime) -> dict:
        """Abfrage fuer [von, bis); `toTimestamp` zaehlt am Server mit (`METRICS_BIS_ABZUG`)."""
        return {"view": view,
                "dimensions": [{"field": f} for f in
                               ("name", wert_feld, "observationId", "timestampDay")],
                "metrics": [{"measure": "count", "aggregation": "count"}],
                "filters": [{"column": "name", "operator": "any of", "type": "stringOptions",
                             "value": list(namen)}],
                "fromTimestamp": _iso(von), "toTimestamp": _iso(bis - METRICS_BIS_ABZUG),
                "orderBy": [{"field": "count_count", "direction": "desc"}],
                "config": {"row_limit": ZEILEN_LIMIT}}
    return bauer


def scores_holen(namen_kat: tuple, namen_bool: tuple, von: datetime, bis: datetime) -> list:
    """Score-Zeilen {name, wert, obs, tag, anzahl}; BOOLEAN ueber `scores-boolean` (Reissleine)."""
    out: list = []
    if FUND_EINORDNUNG_NAME in namen_kat:
        for s in go_scores_lesen(FUND_EINORDNUNG_NAME):
            tag = s["timestamp"][:10]
            if von.date().isoformat() <= tag < bis.date().isoformat():
                out.append(dict(name=FUND_EINORDNUNG_NAME, wert=s.get("value"),
                                tag=tag, anzahl=1, kommentar=s.get("comment")))
        namen_kat = tuple(n for n in namen_kat if n != FUND_EINORDNUNG_NAME)
    if N_ERST_GO in namen_bool:
        # Metrics aggregiert ohne Kommentar; v3 liefert die Zuordnungsmarke.
        # Vorhandener Cursor-Leser: 100 je Seite (API-Maximum), keine Gesamtgrenze.
        for s in go_scores_lesen(N_ERST_GO):
            tag = s["timestamp"][:10]
            if von.date().isoformat() <= tag < bis.date().isoformat():
                subject = s.get("subject")
                if subject is not None and subject.get("kind") == "observation":
                    out.append(dict(name=N_ERST_GO, wert=s["value"], obs=subject["id"],
                                    tag=tag, anzahl=1, kommentar=s.get("comment")))
        namen_bool = tuple(n for n in namen_bool if n != N_ERST_GO)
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


def huellen_holen(von: datetime | None = None, bis: datetime | None = None,
                  *, metadaten: dict | None = None, anfrage=None) -> list:
    """Huellen mit io, optionalem Zeitfenster und zusaetzlichen UND-Metadatenfiltern.

    Ohne neue Angaben bleibt die bisherige Abfrage unveraendert. Ohne Zeitgrenzen
    findet die Ticket-Suche auch alte Starts und Sitzungs-Pakete.
    """
    huellen: list = []
    cursor = None
    for _seite in range(HUELLEN_MAX_SEITEN):
        # io liefert input/output: Langfuse v2 Observations, Feldgruppen-Doku
        # (Plan E5, Abruf 2026-12-10); ohne io fehlt der Laufstatus.
        params = {"fields": "core,basic,time,metadata,io", "limit": sb.SEITE_LIMIT,
                  "fromStartTime": _iso(von) if von is not None else None,
                  "toStartTime": _iso(bis) if bis is not None else None,
                  "filter": json.dumps([{"type": "string", "column": "name",
                                         "operator": "=", "value": HUELLE}])}
        if von is None:
            del params["fromStartTime"]
        if bis is None:
            del params["toStartTime"]
        if metadaten:
            filter_liste = json.loads(params["filter"])
            for schluessel, wert in metadaten.items():
                filter_liste.extend(json.loads(sb._metadaten_filter(schluessel, wert)))
            params["filter"] = json.dumps(filter_liste)
        if cursor:
            params["cursor"] = cursor
        leser = sb._anfrage if anfrage is None else anfrage
        antwort = leser("GET", "/api/public/v2/observations", params)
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


def kosten_holen(huellen: list, *, anfrage=None) -> dict:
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
        zeilen = _metrics(abfrage) if anfrage is None else _metrics(abfrage, anfrage=anfrage)
        if len(zeilen) >= ZEILEN_LIMIT:
            raise BerichtFehler("Kosten-Abfrage erreicht Metrics-Limit; moeglicherweise "
                                "abgeschnitten, keine kleinere Summe ausgeben")
        for z in zeilen:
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


def ausgabe_von(h: dict) -> dict | None:
    """API-Grenze: JSON-Text oder bytesValue/Node-Buffer, strikt UTF-8.

    Keine Rohtexte erfinden: die Huelle liefert nur die Laufdaten des Adapters.
    None bedeutet nicht lesbar, niemals einen erfolgreichen oder leeren Lauf.
    """
    out = h.get("output")
    try:
        if isinstance(out, str):
            out = json.loads(out)
        if isinstance(out, dict) and "bytesValue" in out:
            buffer = out["bytesValue"]
            if not isinstance(buffer, dict) or buffer.get("type") != "Buffer":
                return None
            data = buffer.get("data")
            if not isinstance(data, list) or not all(type(b) is int for b in data):
                return None
            out = json.loads(bytes(data).decode("utf-8"))
        if isinstance(out, dict) and isinstance(out.get("run_status"), str):
            return out
    except (ValueError, TypeError, UnicodeError):
        pass
    return None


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
            "fassungen": defaultdict(int), "verwertbar": [0, 0], "fund": [0, 0], "stimmt": [0, 0], "erst_go": [0, 0],
            "go_nenner": 0, "go_w2": 0, "go_w8": 0, "go_w8b": 0, "go_union": 0,
            "hinweis": 0, "bestaetigt": 0, "verworfen": 0, "unentscheidbar": 0}


def _zaehle(paar: list, wert, anzahl: int) -> None:
    paar[1] += anzahl
    paar[0] += anzahl if wert is True else 0


def einwand_enden(scores):
    """Quelle aus dem Kommentar, nie vom technischen Anker-Modell ableiten."""
    def leer():
        return dict(tickets=set(), werte={k: 0 for k in "ABCDG"}, hinweise=0,
                    unbekannt=0, review_funde=0)

    gruppen, gesamt, unlesbar = defaultdict(leer), leer(), 0
    for s in scores:
        kommentar = s.get("kommentar")
        felder = {}
        if isinstance(kommentar, str):
            for teil in kommentar.split("; "):
                k, sep, v = teil.partition("=")
                if not sep or not v or k in felder:
                    felder = {}
                    break
                felder[k] = v
        if (set(felder) != {"quelle", "art", "ticket", "lauf"}
                or felder.get("art") not in ("einwand", "hinweis", "fund", "unbekannt")
                or (felder.get("art") == "fund" and felder.get("quelle") != "code-review")
                or not felder.get("ticket", "").isdigit()
                or s.get("wert") not in ("A", "B", "C", "D", "G")):
            unlesbar += s.get("anzahl", 1)
            continue
        for z in (gruppen[felder["quelle"]], gesamt):
            z["tickets"].add(felder["ticket"])
            n = s.get("anzahl", 1)
            if felder["art"] == "einwand":
                z["werte"][s["wert"]] += n
            elif felder["art"] == "fund":
                z["review_funde"] += n
                # Review-Funde sind keine Einwaende. Nur die eigene Zeile
                # zeigt ihre A-G/Quote; die Summe bleibt eine Einwand-Quote.
                if z is not gesamt:
                    z["werte"][s["wert"]] += n
            elif felder["art"] == "hinweis":
                z["hinweise"] += n
            else:
                z["unbekannt"] += n
    if unlesbar:
        sys.stderr.write("[modell_bericht] fund_einordnung unlesbar: %d Werte "
                         "(Kommentar oder Einordnung nicht lesbar)\n" % unlesbar)

    def ausgabe(quelle, z):
        return dict(quelle=quelle, tickets=len(z["tickets"]), **z["werte"],
                    hinweise=z["hinweise"], unbekannt=z["unbekannt"], review_funde=z["review_funde"],
                    anteil_d_g=quote(z["werte"]["D"] + z["werte"]["G"], sum(z["werte"].values())))

    return dict(pruefer=[ausgabe(q, z) for q, z in sorted(gruppen.items())],
                gesamt=ausgabe("Summe", gesamt), unlesbar=unlesbar)


def rechne(huellen: list, im_fenster: set, scores: dict, nachlauf: dict, kosten: dict,
           von: date, bis: date, heute: date, *, kosten_lesen: bool = True) -> dict:
    """Bericht-Struktur aus Huellen (alle) + Scores. `im_fenster` = IDs der Huellen im Fenster."""
    # Sitzungs-Huellen sind Verbrauchs-Pakete, keine gestarteten Laeufe.
    # Vor ALLEN Laufkennzahlen trennen, auch vor Score-Zuordnung/Reissleine.
    sitzungs_ids = {h["id"] for h in huellen if _meta(h).get("anlass") == "sitzung"}
    sitzungen = {}
    for h in huellen:
        if h["id"] not in sitzungs_ids or h["id"] not in im_fenster:
            continue
        modell, rolle, _art = zelle_von(h)
        s = sitzungen.setdefault((modell, rolle), dict(
            modell=modell, rolle=rolle, pakete=0, nachrichten=0,
            kosten_usd=None, export_fehler=0))
        out = ausgabe_von(h)
        if out and out.get("run_status") == "run_error":
            s["export_fehler"] += 1
            continue
        s["pakete"] += 1
        try:
            n = int(_meta(h)["verbrauch_nachrichten"])
            if n < 0:
                raise ValueError("negative Nachrichtenzahl")
        except (KeyError, TypeError, ValueError):  # optionale externe Metadaten
            s["nachrichten"] = None
        else:
            if s["nachrichten"] is not None:
                s["nachrichten"] += n
        if kosten_lesen and h.get("traceId") in kosten:
            preis = kosten[h["traceId"]]
            s["kosten_usd"] = preis if s["kosten_usd"] is None else s["kosten_usd"] + preis
    huellen = [h for h in huellen if h["id"] not in sitzungs_ids]
    im_fenster = im_fenster - sitzungs_ids
    # fund_einordnung hat bewusst keinen Huelle-Anker (Quelle im Kommentar).
    scores = {name: werte if name == FUND_EINORDNUNG_NAME else
              [s for s in werte if s["obs"] not in sitzungs_ids]
              for name, werte in scores.items()}
    nachlauf = {name: [s for s in werte if s["obs"] not in sitzungs_ids]
                for name, werte in nachlauf.items()}
    nach_id = {h["id"]: h for h in huellen}
    zellen: dict = defaultdict(_leer)
    warn = {"ohne_huelle": defaultdict(int), "ohne_landedatum": 0, "zu_jung": 0,
            "nicht_lesbar": 0}
    urteile_je_lauf = defaultdict(set)
    # Nenner sind Laufstarts im Fenster. Ein spaeter angehaengtes Urteil
    # darf nicht allein wegen seines Score-Datums als fehlend gelten.
    for s in scores.get(N_URTEIL, []) + nachlauf.get(N_URTEIL, []):
        urteile_je_lauf[s["obs"]].add(s["wert"])
    ok_gesamt = ok_nicht_verwertbar = 0
    ohne_auftrag = defaultdict(lambda: {"laeufe": 0, "kosten": []})
    kostenarten = {a: {"mit_listenpreis": 0, "ohne_listenpreis": 0}
                   for a in ("abo", "ungewiss", "vor_e1")}
    kostenarten_laeufe = dict.fromkeys(kostenarten, 0)
    for h in huellen:
        if h["id"] in im_fenster:
            z = zellen[zelle_von(h)]
            z["laeufe"] += 1
            out = ausgabe_von(h)
            if out is None:
                warn["nicht_lesbar"] += 1
            meta = _meta(h)
            hat_preis = h.get("traceId") in kosten
            kostenart = next((meta[s] for s in (
                "kostenart", "attributes.langsmith.metadata.kostenart")
                if meta.get(s)), "vor_e1")
            if kostenart not in kostenarten:
                kostenart = "ungewiss"
            kostenarten_laeufe[kostenart] += 1
            if kosten_lesen:
                kostenarten[kostenart]["mit_listenpreis" if hat_preis else "ohne_listenpreis"] += 1
            if not meta.get("welle_id") or meta["welle_id"] == "unbekannt":
                o = ohne_auftrag[zelle_von(h)[1]]
                o["laeufe"] += 1
                if hat_preis:
                    o["kosten"].append(kosten[h["traceId"]])
            art = meta.get("pruef_art")
            if (meta.get("anlass") == "pruefung"
                    and (art in ("plan", "audit", "kontra", "treue")
                         or str(art).startswith("go_"))):
                werte = urteile_je_lauf[h["id"]]
                wert = next(iter(werte)) if len(werte) == 1 else None
                status = out.get("run_status") if out is not None else None
                verwertbar = urteil_verwertbar(art, wert, status, out)
                _zaehle(z["verwertbar"], verwertbar, 1)
                if status == "ok":
                    ok_gesamt += 1
                    ok_nicht_verwertbar += not verwertbar
            z["fassungen"][fassung_von(h)] += 1
            if h.get("latency") is not None:
                z["dauer"].append(float(h["latency"]))
            if h.get("traceId") in kosten:
                z["kosten"].append(kosten[h["traceId"]])
    # Landedatum je Welle: spaetester Tag eines gruenen `landen_tests_gruen` (W1a-E2)
    landung: dict = {}
    for s in nachlauf.get(N_LANDEN, []):
        h = nach_id.get(s["obs"])
        if (h is not None and s["wert"] is True and _meta(h).get("welle_id")
                and _meta(h)["welle_id"] != "unbekannt"):
            w = _meta(h)["welle_id"]
            landung[w] = max(landung.get(w, ""), s["tag"])
    # Audit-Kennzahl zaehlt Laeufe, nicht alte und neue Score-IDs. Bei
    # widerspruechlichen Altwerten bleibt der Lauf unbekannt (nicht nein).
    audit_werte = defaultdict(set)
    # Wie bei verwertbaren Urteilen entscheidet das Laufdatum; spaete
    # Audit-Scores bis zum Auswertetag gehoeren zum Bau im Berichtsfenster.
    for s in scores.get(N_ERST_GO, []) + nachlauf.get(N_ERST_GO, []):
        if s["obs"] in im_fenster:
            markiert = AUDIT_ZUORDNUNG_MARKE in (s.get("kommentar") or "").split("; ")
            audit_werte[s["obs"]].add(s["wert"] if markiert else None)
    # Die Zuordnung wird beim Schreiben mit lokalem Rundenbuch geprueft.
    # Der Bericht (auch im CI-Checkout ohne Buch) uebernimmt gespeicherte
    # markierte BOOLEAN-Werte, statt sie mit unvollstaendiger Evidenz neu zu bewerten.
    audit_unbekannt = set()
    for oid, werte in audit_werte.items():
        if len(werte) != 1 or type(next(iter(werte))) is not bool:
            audit_unbekannt.add(oid)
            sys.stderr.write("[modell_bericht] Audit unbekannt: %s "
                             "(fehlende Zuordnungsmarke oder unbekannter/widerspruechlicher gespeicherter Wert)\n" % oid)
    warn["audit_unbekannt"] = len(audit_unbekannt)
    warn["ohne_audit"] = sum(
        h["id"] in im_fenster and _meta(h).get("anlass") == "bau"
        and h["id"] not in audit_werte for h in huellen)
    if warn["ohne_audit"]:
        sys.stderr.write("[modell_bericht] ohne Audit: %d Bau-Läufe ohne Audit-Wert (auch nicht bewertet)\n"
                         % warn["ohne_audit"])
    audit_eindeutig = [dict(obs=oid, wert=next(iter(werte)), anzahl=1)
                       for oid, werte in audit_werte.items() if oid not in audit_unbekannt]
    # Normale Scores (Fenster)
    for name, paarname in ((N_FUND, "fund"), (N_STIMMT, "stimmt"), (N_ERST_GO, "erst_go")):
        for s in (audit_eindeutig if name == N_ERST_GO else scores.get(name, [])):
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
            "verwertbar": quote(*z["verwertbar"]),
            "nachpruefung": {"hinweis_ungesichtet": z["hinweis"], "bestaetigt": z["bestaetigt"],
                             "verworfen": z["verworfen"], "unentscheidbar": z["unentscheidbar"],
                             "praezision": quote(z["bestaetigt"], z["bestaetigt"] + z["verworfen"])},
            "uebersehen": {"quelle_vorhanden": hat[N_UEBERSEHEN] or hat[N_PAAR] or bool(bestaetigt),
                            "nenner_go": z["go_nenner"], "w2": z["go_w2"], "w8": z["go_w8"],
                            "w8b": z["go_w8b"],
                           "gesamt": quote(z["go_union"], z["go_nenner"])},
            "dauer_s": sum(z["dauer"]) / len(z["dauer"]) if z["dauer"] else None,
            "kosten_usd": sum(z["kosten"]) / len(z["kosten"]) if z["kosten"] else None,
            "kosten_n": len(z["kosten"]) if kosten_lesen else None})
    fund_alle = sum(z["fund"][1] for z in zellen.values())
    if warn["nicht_lesbar"]:
        sys.stderr.write("[modell_bericht] nicht lesbar: %d/%d Hüllen im Fenster\n"
                         % (warn["nicht_lesbar"], len(im_fenster)))
    if not kosten_lesen:
        kostenarten = {a: dict.fromkeys(k, None) for a, k in kostenarten.items()}
    return {"kosten_abgefragt": kosten_lesen, "kostenarten_laeufe": kostenarten_laeufe,
            "fenster": {"von": von.isoformat(), "bis": bis.isoformat(), "heute": heute.isoformat()},
            "pruef_urteil_gesamt": gesamt_urteile,
            "huellen_im_fenster": len(im_fenster),
            "sitzungen": [sitzungen[k] for k in sorted(sitzungen)],
            "herkunft": {"fund_bestaetigt": fund_alle, "fund_bestaetigt_gesamt": fund_n,
                          "go_paar_signal": sum(s["anzahl"] for s in nachlauf.get(N_PAAR, [])),
                          "go_nachpruefung": len({s["obs"] for s in nachlauf.get(N_NACHPRUEFUNG, [])}),
                          "go_sichtung": len({s["obs"] for s in nachlauf.get(N_SICHTUNG, [])}),
                         "fehler_uebersehen": sum(s["anzahl"] for s in nachlauf.get(N_UEBERSEHEN, [])),
                         "landen_tests_gruen": sum(s["anzahl"] for s in nachlauf.get(N_LANDEN, []))},
            "router_urteile_je_woche": fund_n / wochen, "prognose": prognose,
            # Schwellen Plan E5/E3, beide BAUCH: nur lauter Befund/Halt,
            # niemals den Parser lockern oder eine Huelle abschneiden.
            "reissleine": {"nicht_lesbar": bool(im_fenster) and warn["nicht_lesbar"] / len(im_fenster) > 0.05,
                           "verwertbar": bool(ok_gesamt) and ok_nicht_verwertbar / ok_gesamt > 1 / 3},
            "ok_ohne_verwertbares_urteil": {"k": ok_nicht_verwertbar, "n": ok_gesamt},
            "warnungen": {"nicht_lesbar": warn["nicht_lesbar"],
                          "audit_unbekannt": warn["audit_unbekannt"],
                          "ohne_audit": warn["ohne_audit"],
                          "ohne_huelle": dict(warn["ohne_huelle"]),
                          "go_ohne_landedatum": warn["ohne_landedatum"],
                          "go_zu_jung": warn["zu_jung"]},
            "ohne_auftrag": [{"rolle": r, "laeufe": o["laeufe"],
                               "kosten_usd": sum(o["kosten"]) if o["kosten"] else None,
                               "kosten_n": len(o["kosten"]) if kosten_lesen else None}
                              for r, o in sorted(ohne_auftrag.items())],
            "kostenarten": kostenarten,
            "einwand_enden": einwand_enden(scores.get(FUND_EINORDNUNG_NAME, [])),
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
         "nicht lesbar: %d/%d Hüllen im Fenster" % (w["nicht_lesbar"], b["huellen_im_fenster"]),
         "Audit bestanden: %d Hüllen mit fehlender Zuordnungsmarke oder unbekannten/widersprüchlichen gespeicherten Werten (unbekannt, nicht gezählt)" % w["audit_unbekannt"],
         "ohne Audit: %d Bau-Läufe ohne Audit-Wert (auch nicht bewertet)" % w["ohne_audit"],
         "pruef_urteil im Fenster: %d Werte (Hüllen im Fenster: %d)" % (b["pruef_urteil_gesamt"],
                                                                      b["huellen_im_fenster"]),
         "",
         "| Modell | Rolle | Aufgabenart | Prompt-Fassung | Läufe | Trefferquote (Router-Urteil, ungeeicht) "
         "| Übersehen (W2 `fehler_uebersehen` + W8 Paar-Signal + W8b bestaetigt, ungeeicht) "
         "| Hinweis (ungesichtet) | bestätigt | verworfen | Präzision | unentscheidbar "
         "| Audit bestanden | Einigkeit | Ø Dauer s | Ø Kosten USD |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in b["zellen"]:
        u = r["uebersehen"]
        ue = _q(u["gesamt"], u["quelle_vorhanden"])
        if u["quelle_vorhanden"] and u["nenner_go"]:
            ue += " (W2 %d · W8 %d · W8b %d)" % (u["w2"], u["w8"], u["w8b"])
        kosten = ("%.2f (n=%d)" % (r["kosten_usd"], r["kosten_n"])) if r["kosten_usd"] is not None \
            else "keine Werte" if b["kosten_abgefragt"] else "nicht abgefragt"
        n = r["nachpruefung"]
        z.append("| %s | %s | %s | %s | %d | %s | %s | %d | %d | %d | %s | %d | %s | %s | %s | %s |" % (
            r["modell"], r["rolle"], r["aufgabenart"],
            "; ".join("%s (%d)" % (f, n) for f, n in r["prompt_fassungen"].items()),
            r["laeufe"], _q(r["trefferquote"]), ue,
            n["hinweis_ungesichtet"], n["bestaetigt"], n["verworfen"], _q(n["praezision"]), n["unentscheidbar"],
            _q(r["erstrunden_go"]), _q(r["einigkeit"]),
            "%.0f" % r["dauer_s"] if r["dauer_s"] is not None else "keine Werte", kosten))
    z += ["", "## Hauptsitzung und Helfer",
          "Verbrauchs-Pakete im Fenster, keine Laeufe. Listenpreis als Summe der vorhandenen Preise.",
          "| Modell | Rolle | Pakete | Nachrichten | Listenpreis | Exportfehler |",
          "|---|---|---|---|---|---|"]
    for s in b["sitzungen"]:
        preis = ("nicht abgefragt" if not b["kosten_abgefragt"] else
                 "ungewiss" if s["kosten_usd"] is None else "%.2f USD" % s["kosten_usd"])
        z.append("| %s | %s | %d | %s | %s | Exportfehler: %d |" % (
            s["modell"], s["rolle"], s["pakete"],
            "ungewiss" if s["nachrichten"] is None else str(s["nachrichten"]),
            preis, s["export_fehler"]))
    z += ["", "## Ohne Auftrag", "Zahl und Listenpreis-Gegenwert je Rolle (nur Laeufe im Fenster)."]
    if not b["ohne_auftrag"]:
        z.append("Keine Laeufe ohne Auftrag.")
    for o in b["ohne_auftrag"]:
        if not b["kosten_abgefragt"]:
            z.append("- %s: %d Laeufe; Listenpreis: nicht abgefragt." % (o["rolle"], o["laeufe"]))
            continue
        preis = ("%.2f USD" % o["kosten_usd"]) if o["kosten_usd"] is not None else "ungewiss"
        z.append("- %s: %d Laeufe; %s (mit Listenpreis: %d, ohne: %d)." % (
            o["rolle"], o["laeufe"], preis, o["kosten_n"], o["laeufe"] - o["kosten_n"]))
    z += ["", "## Kosten-Art"]
    for art, titel in (("abo", "Abo"), ("ungewiss", "ungewiss"), ("vor_e1", "vor E1 (ohne Merkmal)")):
        k = b["kostenarten"][art]
        if not b["kosten_abgefragt"]:
            z.append("- %s: %d Laeufe; Listenpreis: nicht abgefragt." % (
                titel, b["kostenarten_laeufe"][art]))
            continue
        z.append("- %s: %d Laeufe; mit Listenpreis: %d, ohne Listenpreis: %d." % (
            titel, sum(k.values()), k["mit_listenpreis"], k["ohne_listenpreis"]))
    z.append("Abo ist keine fehlende Preisangabe und keine Null-Dollar-Rechnung; Kontingent: ungewiss. "
             "Listenpreis bleibt ein eigener Gegenwert, nicht der bezahlte Betrag.")
    enden = b["einwand_enden"]
    z += ["", "## Einwand-Enden je Prüfer",
          "| Prüfer | Tickets | A | B | C | D | G | Anteil D+G (Einwände; code-review: Funde) | Hinweise | Unbekannt | Review-Funde |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in [*enden["pruefer"], enden["gesamt"]]:
        z.append("| %s | %d | %d | %d | %d | %d | %d | %s | %d | %d | %d |" % (
            r["quelle"], r["tickets"], r["A"], r["B"], r["C"], r["D"], r["G"],
            _q(r["anteil_d_g"]), r["hinweise"], r["unbekannt"], r["review_funde"]))
    z.append("Unlesbare fund_einordnung-Werte: %d" % enden["unlesbar"])
    z += ["", "## Urteil verwertbar je Prüfart (Nenner: Prüf-Läufe im Fenster)",
          "| Modell | Rolle | Prüfart/Anlass | verwertbar |", "|---|---|---|---|"]
    for r in b["zellen"]:
        if r["verwertbar"]["n"]:
            z.append("| %s | %s | %s | %s |" % (r["modell"], r["rolle"],
                     r["aufgabenart"], _q(r["verwertbar"])))
    for art, aktiv in b["reissleine"].items():
        if aktiv:
            z.append("⚠ Reissleine %s (Schwelle Plan E3/E5, BAUCH): Befund erforderlich." % art)
    z += ["", "## Herkunft und Fallzahl",
          "- `go_nachpruefung` = Hintergrund-Urteil, ungeeicht (%d Faelle); `go_sichtung` = Router-Sichtung (%d Faelle). "
          "Ungesichtete Hinweise sind keine Fehlurteile; Praezision = bestaetigt je gesichtet, ohne unentscheidbar."
          % (h["go_nachpruefung"], h["go_sichtung"]),
          "- Kosten-Legende: Claude, pi und OpenCode = Listenpreis-Gegenwert (keine Rechnung): Tokens mal Anbieter-Listenpreis des Tages, Command Code mit Moat-Preis; Nachpruefer ueber opencode ebenfalls Listenpreis-Gegenwert. Ohne Preis: Preis fehlt, nicht 0 Dollar.",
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
    fenster = scores_holen((N_URTEIL, FUND_EINORDNUNG_NAME),
                           (N_FUND, N_STIMMT, N_ERST_GO), t_von, t_bis)
    nachlauf = scores_holen((N_URTEIL, N_PAAR, N_NACHPRUEFUNG, N_SICHTUNG),
                            (N_LANDEN, N_UEBERSEHEN, N_ERST_GO), t_von, t_heute)
    kosten = kosten_holen([h for h in huellen if h["id"] in im_fenster]) if kosten_lesen else {}
    gruppiert: dict = defaultdict(list)
    for s in fenster:
        gruppiert[s["name"]].append(s)
    spaet: dict = defaultdict(list)
    for s in nachlauf:
        spaet[s["name"]].append(s)
    return rechne(huellen, im_fenster, gruppiert, spaet, kosten, von, bis, heute,
                  kosten_lesen=kosten_lesen)


def _e7_zahl(wert):
    return type(wert) in (int, float) and math.isfinite(wert) and wert >= 0


def _e7_dauern(werte):
    """E7c: h=(n-1)*q, q=0.5/0.9 (Bauplan Vertrag); keine Produktionsprognose."""
    werte = sorted(werte)

    def quantil(q):
        if not werte:
            return None
        h = (len(werte) - 1) * q
        lo, hi = math.floor(h), math.ceil(h)
        return werte[lo] + (werte[hi] - werte[lo]) * (h - lo)

    return {'n': len(werte), 'median_s': quantil(0.5), 'p90_s': quantil(0.9)}


def e7_bericht(manifest, journal, *, messung_leser=None, versuch=1,
               beobachtungen_leser=None, beobachtungsfenster=None):
    """Offline E7 join, no implicit network or model call.

    messung_leser(slot) supplies the E7b observation join (all matching envelopes).
    Each row needs huelle_id/trace_id and generationen_vollstaendig=True plus ALL
    generations (v2 observations: id, totalCost, usageDetails.total). A caller can
    obtain those with langfuse_modelle.beobachtungen_holen; this process never
    obtains credentials. Flat E7b trace costs alone do NOT prove completeness.
    Only the explicitly selected attempt enters independent quality statistics;
    every attempt remains in resource/outage totals and raw provenance.
    """
    from scripts.bench.gobias.gobias_messung import pr2_endgueltig, pr2_vergleich

    if type(versuch) is not int or versuch < 1:
        raise BerichtFehler('E7: Versuch muss positiv sein')
    root = None
    if not isinstance(manifest, dict):
        import hashlib
        path = Path(manifest)
        root = path.parent
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != (root / 'manifest.sha256').read_text(encoding='ascii').strip():
            raise BerichtFehler('E7: Hashabweichung Manifest')
        manifest = json.loads(data)
    else:
        digest = journal['kopf']['manifest_sha256'] if isinstance(journal, dict) else None
    if not isinstance(journal, dict):
        path = Path(journal)
        journal = json.loads((path / 'journal.json' if path.is_dir() else path).read_bytes())
    if digest != journal['kopf']['manifest_sha256']:
        raise BerichtFehler('E7: fremdes Manifest im Journal')
    model = journal['kopf']['modell']
    cases = {f['fall']: f for f in manifest['faelle']}
    warnings, raw, groups = [], [], defaultdict(list)
    selected_roles = journal['kopf'].get('rollen', list(manifest['rollen']))
    for role in selected_roles:
        for harness in ('pi', 'opencode'):
            groups[(model, role, harness)] = []
    identities, generation_ids = defaultdict(list), defaultdict(int)
    measurements = {}
    observations = None
    if beobachtungen_leser is not None:
        # Same signature/iterator contract as beobachtungen_holen(von, bis).
        # Exhaust it once: an unfinished cursor read never proves completeness.
        if beobachtungsfenster is None:
            raise BerichtFehler('E7: Beobachtungsfenster muss ausdruecklich gesetzt sein')
        observations = list(beobachtungen_leser(*beobachtungsfenster))
    for index, slot in enumerate(journal['slots']):
        rows = messung_leser(dict(slot)) if messung_leser else slot.get('messung', [])
        if observations is not None:
            huelle_ids = {r.get('huelle_id') for r in rows if r.get('huelle_id')}
            envelopes = [o for o in observations if o.get('id') in huelle_ids]
            rows = []
            for o in envelopes:
                trace = o.get('traceId')
                gens = [g for g in observations if g.get('type') == 'GENERATION'
                        and trace and g.get('traceId') == trace]
                rows.append({'huelle_id': o.get('id'), 'trace_id': trace,
                             'generationen': gens, 'generationen_vollstaendig': True,
                             'preisquelle': 'Langfuse observations.totalCost (Listenpreis-Gegenwert)',
                             'warnungen': [], 'beobachtung': o})
        measurements[index] = rows
        for row in rows:
            identities[('huelle', row.get('huelle_id'))].append(slot)
            identities[('trace', row.get('trace_id'))].append(slot)
            for g in row.get('generationen') or []:
                generation_ids[g.get('id')] += 1
    seen = defaultdict(int)
    for s in journal['slots']:
        seen[(s['fall'], s['harness'], s['versuch'])] += 1
    for index, slot in enumerate(journal['slots']):
        fid, harness, role = slot['fall'], slot['harness'], slot['rolle']
        label = f"{fid}/{harness}/v{slot['versuch']}"
        case = cases.get(fid)
        if (case is None or case['rolle'] != role or harness not in ('pi', 'opencode')
                or slot.get('manifest_sha256') != digest):
            warnings.append(label + ': fremder Slot/Manifest/Rolle')
            continue
        envelope = slot.get('adapter_huelle')
        if envelope is None and slot.get('roh_datei') and Path(slot['roh_datei']).exists():
            envelope = json.loads(Path(slot['roh_datei']).read_bytes()).get('huelle')
        meta = (envelope or {}).get('meta') or {}
        result = slot.get('ergebnis') or {}
        status = meta.get('run_status')
        duration = meta.get('duration_s')
        verdict = meta.get('urteil', result.get('predicted'))
        if role in ('kontra', 'treue') and verdict not in ('GO', 'NO-GO', 'BEFUND'):
            from kontra import hat_zaehlende_zeile
            if hat_zaehlende_zeile((envelope or {}).get('raw_output') or ''):
                verdict = 'BEFUND'
        dienst = slot.get('sammeldienst')
        dienst_ok = dienst is None or dienst.get('verwertbar') is True
        dienst_negativ = slot['status'] == 'abgeschlossen' and not dienst_ok
        if dienst_negativ:
            warnings.append(label + ': ' + dienst.get('grund', 'nicht verwertbar: Nachpruefung nicht ermittelbar'))
        usable = (slot['status'] == 'abgeschlossen' and dienst_ok
                  and urteil_verwertbar(role, verdict, status, meta))
        rows = measurements[index]
        linked = (len(rows) == 1 and rows[0].get('huelle_id') and rows[0].get('trace_id')
                  and len(identities[('huelle', rows[0]['huelle_id'])]) == 1
                  and len(identities[('trace', rows[0]['trace_id'])]) == 1
                  and slot.get('huelle_id', rows[0]['huelle_id']) == rows[0]['huelle_id']
                  and slot.get('trace_id', rows[0]['trace_id']) == rows[0]['trace_id'])
        if not linked:
            warnings.append(label + ': fehlende/doppelte Huelle oder fremder Trace')
        row = rows[0] if linked else {}
        observation = row.get('beobachtung')
        if observation is not None:
            identity_meta = observation.get('metadata') or {}
            if any(str(identity_meta.get(k)) != str(slot.get(k))
                   for k in ('pruefung_id',)):
                linked = False
                warnings.append(label + ': fremde Beobachtungsidentitaet')
                row = {}
        gens = row.get('generationen')
        complete = (row.get('generationen_vollstaendig') is True and isinstance(gens, list)
                    and bool(gens) and all(g.get('id') for g in gens)
                    and len({g['id'] for g in gens}) == len(gens)
                    and all(generation_ids[g['id']] == 1 for g in gens)
                    and all(g.get('traceId', row.get('trace_id')) == row.get('trace_id') for g in gens))
        costs = tokens = None
        if complete:
            # v2 observations uses costDetails.total; older snapshots expose
            # totalCost. Select ONE total, never add either to trace metrics.
            cs = [(g['costDetails'].get('total') if isinstance(g.get('costDetails'), dict)
                   else g.get('totalCost')) for g in gens]
            ts = [(g.get('usageDetails') or {}).get('total') for g in gens]
            costs = sum(cs) if all(_e7_zahl(c) for c in cs) else None
            tokens = sum(ts) if all(_e7_zahl(t) for t in ts) else None
        from scripts.harness_vergleich import _cachekosten_grund
        cachegrund = _cachekosten_grund(slot, gens or [])
        if cachegrund:
            costs = None
            warnings.append(label + ': ' + cachegrund)
        if not dienst_ok:
            costs = tokens = None
        if not complete or costs is None or tokens is None:
            warnings.append(label + ': unvollstaendige Generationen/Kosten/Tokens')
        reference = case.get('referenz')
        # R15: grobe, eigene Kennzahl nur fuer Urteil GO/NO-GO gegen die
        # Fall-Referenz; Fundstelle/Kategorie bleiben aussen vor.
        urteil_gleich_fall = (
            status == 'ok' and usable and linked and slot['status'] == 'abgeschlossen'
            and slot['versuch'] == versuch and role in ('plan', 'audit', 'kontra')
            and reference in ('GO', 'NO-GO')
            and seen[(fid, harness, slot['versuch'])] == 1
            and result.get('kat') not in ('zugriff_aussen', 'spur_fehlt',
                                          'betrieb', 'lauf_fehler')
            and verdict in ('GO', 'NO-GO')
            and result.get('soll', reference) == reference)
        quality = (status == 'ok' and usable and linked and slot['status'] == 'abgeschlossen'
                   and slot['versuch'] == versuch and role not in ('treue', 'bau')
                   and reference in ('GO', 'NO-GO')
                   and seen[(fid, harness, slot['versuch'])] == 1
                   and result.get('kat') not in ('stelle_pruefen', 'zugriff_aussen',
                                                 'spur_fehlt', 'betrieb', 'lauf_fehler')
                   and (result.get('kat') != 'unparsbar' or (role == 'kontra' and verdict == 'BEFUND'))
                   and result.get('soll', reference) == reference)
        hit = verdict == reference
        if role == 'kontra':
            # A binary historical score is NOT an identified finding reference.
            ref = case.get('befundreferenz')
            answer_ref = meta.get('befundreferenz')
            quality = quality and bool(ref) and bool(answer_ref)
            hit = answer_ref == ref
        if not quality and role not in ('treue', 'bau'):
            warnings.append(label + ': kein eindeutiger verwertbarer Referenzfall im gewaehlten Versuch')
        if not _e7_zahl(duration):
            warnings.append(label + ': Adapterdauer fehlt/unlesbar')
        expected = case.get('expected')
        if root and case.get('item_datei'):
            import hashlib
            data = (root / case['item_datei']).read_bytes()
            if hashlib.sha256(data).hexdigest() != case['item_sha256']:
                raise BerichtFehler('E7: Hashabweichung Item ' + fid)
            expected = json.loads(data)['expected']
        audit = None
        if role == 'bau':
            scores = row.get('audit_scores', [])
            values = {s.get('value') for s in scores if s.get('name') == N_ERST_GO
                      and (s.get('subject') or {}).get('id') == row.get('huelle_id')
                      and (s.get('subject') or {}).get('kind') == 'observation'
                      and AUDIT_ZUORDNUNG_MARKE in (s.get('comment') or '').split('; ')}
            if len(scores) == 1 and len(values) == 1 and type(next(iter(values))) is bool:
                audit = next(iter(values))
            else:
                warnings.append(label + ': Erstaudit fehlt/mehrdeutig, E7d-Anschluss nicht belegt')
        entry = {'fall': fid, 'harness': harness, 'rolle': role, 'versuch': slot['versuch'],
                 'dauer': duration if _e7_zahl(duration) else None, 'status': status,
                 'gestartet': slot['status'] != 'reserviert', 'huelle': bool(linked),
                 'verwertbar': usable, 'qualitaet': bool(quality), 'treffer': hit,
                 'urteil_gleich_fall': bool(urteil_gleich_fall),
                 'nicht_verwertbar': dienst_negativ,
                 'fremdpfade_im_prompt': (slot['fremdpfade_im_prompt']
                     if type(slot.get('fremdpfade_im_prompt')) is int
                     and slot['fremdpfade_im_prompt'] >= 0 else None),
                 'referenz': reference, 'kosten': costs, 'tokens': tokens,
                 'expected': expected, 'router_korrektur': case.get('wertung'),
                 'antwort': (envelope or {}).get('raw_output'), 'urteil': verdict,
                 'pr2_original': result, 'preisquelle': row.get('preisquelle'),
                 'warnungen': row.get('warnungen', []), 'audit': audit}
        raw.append(entry)
        groups[(model, role, harness)].append(entry)
    cells = []
    for (model, role, harness), entries in sorted(groups.items()):
        quality = [e for e in entries if e['qualitaet']]
        independent = [e for e in entries if e['versuch'] == versuch
                       and seen[(e['fall'], harness, versuch)] == 1]
        ds = [e['dauer'] for e in entries if e['dauer'] is not None]
        okds = [e['dauer'] for e in entries if e['dauer'] is not None and e['status'] == 'ok']
        cs = [e['kosten'] for e in entries if e['kosten'] is not None]
        ts = [e['tokens'] for e in entries if e['tokens'] is not None]
        fremdpfade = [e['fremdpfade_im_prompt'] for e in entries
                      if e['fremdpfade_im_prompt'] is not None]
        audits = [e['audit'] for e in independent if role == 'bau' and type(e['audit']) is bool]
        dienst_verwertbar = [e for e in independent if not e['nicht_verwertbar']]
        ug = [e for e in entries if e['urteil_gleich_fall']]
        ug_go = [e for e in ug if e['referenz'] == 'GO']
        ug_nogo = [e for e in ug if e['referenz'] == 'NO-GO']
        cells.append({'modell': model, 'rolle': role, 'harness': harness,
                      'sollfaelle': len(manifest['rollen'][role]['reihenfolge']),
                      'reservierungen': len(entries), 'starts': sum(e['gestartet'] for e in entries),
                      'huellen': sum(e['huelle'] for e in entries),
                      'nicht_verwertbar': sum(e['nicht_verwertbar'] for e in entries),
                      'fremdpfade_im_prompt': sum(fremdpfade) if fremdpfade else None,
                      'fremdpfade_nicht_gemessen': len(entries) - len(fremdpfade),
                      'dauer_gesamt': _e7_dauern(ds), 'dauer_ok': _e7_dauern(okds),
                      'kosten_usd': sum(cs) if cs else None, 'kosten_n': len(cs),
                      'tokens': sum(ts) if ts else None, 'tokens_n': len(ts),
                      'ausfall_alle': {'k': sum(e['status'] != 'ok' for e in entries if e['gestartet']),
                                       'n': sum(e['gestartet'] for e in entries)},
                      'ausfall': quote(sum(e['status'] != 'ok' for e in independent if e['gestartet']),
                                       sum(e['gestartet'] for e in independent)),
                      'verwertbarkeit': quote(sum(e['verwertbar'] for e in dienst_verwertbar), len(dienst_verwertbar)),
                      'referenztreffer': quote(sum(e['treffer'] for e in quality), len(quality)),
                      'urteil_gleich': quote(sum(e['urteil'] == e['referenz'] for e in ug), len(ug)),
                      'urteil_gleich_go': quote(sum(e['urteil'] == 'GO' for e in ug_go), len(ug_go)),
                      'urteil_gleich_nogo': quote(sum(e['urteil'] == 'NO-GO' for e in ug_nogo),
                                                  len(ug_nogo)),
                      'audit_bestanden': quote(sum(audits), len(audits))})
    pairs = []
    for role in sorted(selected_roles):
        arms = {h: {e['fall']: e for e in raw if e['rolle'] == role and e['harness'] == h
                    and e['qualitaet']} for h in ('pi', 'opencode')}
        common = set(arms['pi']) & set(arms['opencode'])
        for fid in manifest['rollen'][role]['reihenfolge']:
            if fid not in common and role not in ('treue', 'bau'):
                warnings.append(f'{role}/{fid}: halbes oder ungueltiges Paar')
        common = sorted(f for f in common if arms['pi'][f]['referenz'] == arms['opencode'][f]['referenz'])
        projected = {}
        for h in ('pi', 'opencode'):
            # Reference equality only; no invented PR2 hint/erkannt score. The
            # original PR2 sentence above retains its meaning and open fields.
            projected[h] = [{'satz': 'aufruf', 'fall': f, 'wdh': 1, 'endgueltig': True,
                             'soll': arms[h][f]['referenz'], 'predicted': arms[h][f]['urteil'],
                             'kat': 'treffer' if arms[h][f]['treffer'] else 'daneben'} for f in common]
            projected[h] = list(pr2_endgueltig(projected[h]).values())
        diffs = [arms['pi'][f]['dauer'] - arms['opencode'][f]['dauer'] for f in common
                 if arms['pi'][f]['dauer'] is not None and arms['opencode'][f]['dauer'] is not None]
        # Difference can be negative, unlike a measured duration.
        difference = _e7_dauern(diffs)
        pairs.append({'rolle': role, 'n': len(common), 'versuch': versuch,
                      'statistik': pr2_vergleich(projected['pi'], projected['opencode']),
                      'pr2_saetze': projected, 'dauer_differenz': difference,
                      'mass': 'Referenzgleichheit (PR2 blockiert); erkannt bleibt separat, keine Rundenpflicht'})
    return {'modus': 'e7', 'versuch': versuch, 'messluecken': warnings,
            'treue': 'nicht gemessen (kein Fallsatz)',
            'zellen': cells, 'paare': pairs, 'rohwerte': raw}


def e7_text(b):
    lines = ['# E7 Harness-Vergleich', '', 'Treue: nicht gemessen (kein Fallsatz)', '', '## Messluecken']
    lines += ['- ' + w for w in b['messluecken']] or ['keine']
    lines += ['', 'Kleine Probe: keine belastbare Produktions-p90. Kosten: Listenpreis-Gegenwert, keine Rechnung.',
              'Dauer in Sekunden; Differenz pi minus opencode. Wiederholungen sind keine neuen Qualitaetsfaelle.']
    for cell in b['zellen']:
        lines += ['', f"## {cell['modell']} / {cell['rolle']} / {cell['harness']}"]
        for key in ('referenztreffer', 'urteil_gleich', 'urteil_gleich_go',
                    'urteil_gleich_nogo', 'ausfall', 'verwertbarkeit', 'audit_bestanden'):
            q = cell[key]
            value = 'zu wenig Fälle' if q['zu_wenig'] else q['quote']
            zusatz = (' — grob: nur GO/NO-GO, Fundstelle ungeprüft'
                      if key.startswith('urteil_gleich') else '')
            lines.append(f"{key}: {value} ({q['k']}/{q['n']}; Wilson 95% {q['von']}..{q['bis']}){zusatz}")
        lines.append(json.dumps({k: v for k, v in cell.items() if not isinstance(v, dict)}, ensure_ascii=False))
        lines.append(f"Dauer gesamt/ok: {cell['dauer_gesamt']} / {cell['dauer_ok']}")
        fremdpfade = cell['fremdpfade_im_prompt']
        ungemessen = cell['fremdpfade_nicht_gemessen']
        if fremdpfade is None:
            lines.append('Fremdpfad im Prompt: nicht gemessen')
        elif ungemessen:
            lines.append(f'Fremdpfad im Prompt: {fremdpfade} '
                         f"(nicht gemessen: {ungemessen} von {cell['reservierungen']} Laeufen)")
        else:
            lines.append(f'Fremdpfad im Prompt: {fremdpfade}')
        lines.append(f"Nicht verwertbare Laeufe: {cell['nicht_verwertbar']}")
    lines += ['', '## Gueltige Paare', json.dumps(b['paare'], ensure_ascii=False)]
    return '\n'.join(lines)


def _fehlende_stroeme_ersetzen() -> None:
    # Systemgrenze: unter pythonw.exe (Windows-Aufgabe ohne Konsolenfenster) sind
    # sys.stdout/sys.stderr None; der erste Schreibzugriff wuerde den Lauf mit Exit 1 beenden.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115 - Strom muss offen bleiben
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115 - Strom muss offen bleiben


def main(argv: list | None = None) -> int:
    _fehlende_stroeme_ersetzen()
    heute = datetime.now(timezone.utc).date()
    p = argparse.ArgumentParser(description="Modell-Bericht aus Langfuse (nur lesend).")
    p.add_argument("--von", help="erster Tag YYYY-MM-DD (UTC); Vorgabe: --bis minus %d Tage, also ein Fenster von %d Tagen"
                   % (STANDARD_FENSTER_TAGE - 1, STANDARD_FENSTER_TAGE))
    p.add_argument("--bis", help="letzter Tag YYYY-MM-DD, inklusive Tagesende UTC; Vorgabe: heute")
    p.add_argument("--json", action="store_true", help="Maschinen-Ausgabe statt Tabelle")
    p.add_argument("--ohne-kosten", action="store_true", help="Kosten-Abfragen auslassen (schneller)")
    p.add_argument("--hinweise-schreiben", action="store_true",
                   help="schreibt Vorschläge nach %%LOCALAPPDATA%%/ks-bau/modell_hinweise.json (Standard aus)")
    p.add_argument('--e7', type=Path, help='Offline E7-Journal (explizit, kein Langfuse-Aufruf)')
    p.add_argument('--e7-manifest', type=Path, help='Eingefrorenes Manifest zum E7-Journal')
    p.add_argument('--e7-versuch', type=int, default=1, help='Expliziter Qualitaetsversuch; Standard 1, kein best-of')
    p.add_argument('--e7-beobachtungen', type=Path,
                   help='Vollstaendiger Offline-Schnappschuss von beobachtungen_holen (JSON-Liste)')
    a = p.parse_args(argv)
    if a.e7:
        if not a.e7_manifest or a.hinweise_schreiben or a.von or a.bis or a.ohne_kosten:
            p.error('--e7 braucht --e7-manifest und ist nicht mit Standardbericht/Hinweisexport kombinierbar')
        try:
            observations = json.loads(a.e7_beobachtungen.read_bytes()) if a.e7_beobachtungen else None
            if observations is not None and not isinstance(observations, list):
                raise BerichtFehler('E7: Beobachtungs-Schnappschuss braucht vollstaendige Liste')
            b = e7_bericht(a.e7_manifest, a.e7, versuch=a.e7_versuch,
                           beobachtungen_leser=(lambda von, bis: observations) if observations is not None else None,
                           beobachtungsfenster=(None, None) if observations is not None else None)
        except (BerichtFehler, OSError, ValueError, KeyError) as exc:
            sys.stderr.write(f'[modell_bericht] E7 FEHLER: {exc}\n')
            return 1
        if hasattr(sys.stdout, 'reconfigure'):
            sys.stdout.reconfigure(encoding='utf-8')
        print(json.dumps(b, ensure_ascii=False, indent=1) if a.json else e7_text(b))
        return 1 if b['messluecken'] else 0
    if a.e7_manifest or a.e7_beobachtungen:
        p.error('--e7-manifest/--e7-beobachtungen brauchen --e7')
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
    # Reissleine ist zusaetzliche Berichts-Diagnostik; der Hinweis-Vertrag
    # benoetigt nur zellen und fenster. Vorhandene Diagnostik bleibt bindend.
    if "reissleine" in b and any(b["reissleine"].values()):
        sys.stderr.write("[modell_bericht] Reissleine (Plan E3/E5, BAUCH): "
                         "nicht lesbar %d/%d (Grenze >5%%), "
                         "ok ohne verwertbares Urteil %d/%d (Grenze >1/3); "
                         "Befund ueber scripts/befunde.py erforderlich, Parser pruefen, "
                         "keine Modell-Hinweise geschrieben.\n" % (
                             b["warnungen"]["nicht_lesbar"], b["huellen_im_fenster"],
                             b["ok_ohne_verwertbares_urteil"]["k"],
                             b["ok_ohne_verwertbares_urteil"]["n"]))
        return 1
    if a.hinweise_schreiben:
        hinweise = modell_hinweise.berechne(b["zellen"], MIN_FAELLE)
        f = b["fenster"]
        zellen = modell_hinweise.zellen_fuer_datei(b["zellen"])
        geschrieben = modell_hinweise.schreibe(hinweise, f["heute"], f["von"], f["bis"], MIN_FAELLE, zellen=zellen)
        sys.stderr.write("[modell_bericht] Hinweise: %d %s nach %s; %d Zellen\n" % (
            len(hinweise), "geschrieben" if geschrieben else "NICHT geschrieben",
            modell_hinweise.ablage_zustand.pfad(modell_hinweise.DATEI), len(zellen)))
        if not geschrieben:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
