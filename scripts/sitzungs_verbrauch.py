#!/usr/bin/env python3
"""W-MW-1a: Verbrauchs-Metadaten der Claude-Mitschriften, nie Gespraechsinhalt.

Ein Ticket-Projektordner aus ks_paths, keine Profil-Suche. Nachrichtentexte
werden weder ausgewertet noch gespeichert, ausgegeben oder gesendet.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace

import ks_paths

ROLLEN = ("hauptsitzung", "helfer")
# Exakte Nutzungsarten aus langfuse_modelle.PREIS_SCHLUESSEL (nur gelesen).
NUTZUNG = ("input", "output", "cache_read_input_tokens",
           "cache_creation_input_tokens", "input_cache_creation_1h")


def _pfad(text):
    return str(text).replace("\\", "/").rstrip("/").casefold()


def _zeit(text):
    zeit = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if zeit.tzinfo is None:
        raise ValueError("Zeit ohne Zeitzone")
    return zeit.astimezone(timezone.utc).isoformat()


def _warn(text):
    print("[sitzungs_verbrauch] " + text, file=sys.stderr)


def _datei(pfad):
    """Externe JSONL-Grenze: nur Kennung, Ort, Herkunft, Zeit und Usage behalten.

    Keine Rohzeile/Exception im Fehlerkanal. Kaputte Zeilen werden gezaehlt;
    nur ein Dateilesefehler sperrt Schreiben bis zum naechsten Landen.
    """
    cwd = None
    adapter = False
    nachrichten = {}
    fehler = 0
    dateifehler = 0
    try:
        with pfad.open("rb") as quelle:
            for zeile in quelle:
                try:
                    if b"\x00" in zeile:
                        raise ValueError("Nullbytes")
                    e = json.loads(zeile.decode("utf-8"))
                    if not isinstance(e, dict):
                        raise ValueError("kein Objekt")
                    if cwd is None and "cwd" in e:
                        if not isinstance(e["cwd"], str):
                            raise ValueError("Ort ungueltig")
                        cwd = _pfad(e["cwd"])
                    if e.get("entrypoint") == "sdk-cli":
                        adapter = True
                    m = e.get("message")
                    if not isinstance(m, dict) or "usage" not in m:
                        continue
                    if m.get("model") == "<synthetic>":
                        continue
                    ident, modell = m["id"], m["model"]
                    if not isinstance(ident, str) or not isinstance(modell, str):
                        raise ValueError("Kennung ungueltig")
                    u = m["usage"]
                    # Anthropic-Schema: optionale Cache-Zahlen fehlen bei Null;
                    # aeltere Mitschriften kennen nur den Gesamt-5m-Wert.
                    c = u.get("cache_creation", {})
                    werte = (u["input_tokens"], u["output_tokens"],
                             u.get("cache_read_input_tokens", 0),
                             c.get("ephemeral_5m_input_tokens",
                                   u.get("cache_creation_input_tokens", 0)
                                   - c.get("ephemeral_1h_input_tokens", 0)),
                             c.get("ephemeral_1h_input_tokens", 0))
                    if any(type(w) is not int or w < 0 for w in werte):
                        raise ValueError("Usage ungueltig")
                    nachrichten[ident] = (modell, _zeit(e["timestamp"]), dict(zip(NUTZUNG, werte)))
                except (ValueError, KeyError, TypeError, AttributeError):
                    fehler += 1
    except OSError:
        dateifehler = 1
    return cwd, adapter, nachrichten, fehler, dateifehler


def lesen(ticket_ordner, *, projects=None, nach=None):
    """Zahlen je Rolle/Modell; `nach` = bestaetigter Wasserstand je Paar.

    Alle Dateien einmal, ohne Anzahl-/Zeitlimit. Erster cwd entscheidet auch
    bei spaeterem Ordnerwechsel; exakt ganzer Pfad, nie Nummer-Teilstring.
    """
    ziel = _pfad(ticket_ordner)
    wurzel = Path(ks_paths.claude_projects_dir() if projects is None else projects)
    name = re.sub(r"[^a-zA-Z0-9-]", "-", str(ticket_ordner).replace("\\", "/").rstrip("/"))
    kandidaten = [p for p in wurzel.iterdir() if p.is_dir() and p.name.casefold() == name.casefold()]
    if len(kandidaten) != 1:
        raise ValueError("Ticket-Mitschriftordner fehlt oder ist nicht eindeutig")
    projekt = kandidaten[0]
    dateien = sorted(projekt.glob("*.jsonl"))
    dateien += sorted(projekt.glob("*/subagents/agent-*.jsonl"))
    daten = {p: _datei(p) for p in dateien}
    alle = {}
    fehler = sum(d[3] for d in daten.values())
    dateifehler = sum(d[4] for d in daten.values())
    for p, (cwd, adapter, nachrichten, _f, _df) in daten.items():
        rolle = "hauptsitzung" if p.parent == projekt else "helfer"
        if rolle == "helfer":
            eltern = daten.get(projekt / (p.parent.parent.name + ".jsonl"))
            if eltern is not None and (eltern[1] or eltern[0] != ziel):
                continue
        if cwd != ziel or adapter:
            continue
        for ident, (modell, zeit, usage) in nachrichten.items():
            alle[ident] = (rolle, modell, zeit, usage)
    gruppen = {}
    for rolle, modell, zeit, usage in alle.values():
        paar = (rolle, modell)
        if nach is not None and paar in nach and zeit <= nach[paar]:
            continue
        if paar not in gruppen:
            gruppen[paar] = dict(rolle=rolle, model=modell, usage=dict.fromkeys(NUTZUNG, 0),
                                 nachrichten=0, verbrauch_von=zeit, verbrauch_bis=zeit)
        g = gruppen[paar]
        for k in NUTZUNG:
            g["usage"][k] += usage[k]
        g["nachrichten"] += 1
        g["verbrauch_von"] = min(g["verbrauch_von"], zeit)
        g["verbrauch_bis"] = max(g["verbrauch_bis"], zeit)
    if fehler:
        _warn("%d unlesbare Zeilen; lesbarer Verbrauch wird erfasst, Luecke als verbrauch_unlesbar markiert." % fehler)
    if dateifehler:
        _warn("%d unlesbare Dateien; Schreiben gesperrt, naechstes Landen holt nach." % dateifehler)
    return dict(dateien=len(dateien), unlesbar=fehler, dateien_unlesbar=dateifehler,
                gruppen=[gruppen[k] for k in sorted(gruppen)])


def wasserstaende(nr):
    from spuren_backend import laeufe_der_welle
    laeufe, abgeschnitten = laeufe_der_welle("ticket-" + str(nr))
    if abgeschnitten:
        raise ValueError("Spur-Abfrage abgeschnitten")
    staende = {}
    for lauf in laeufe:
        m = lauf["extra"]["metadata"]
        if m.get("anlass") != "sitzung" or m.get("rolle") not in ROLLEN:
            continue
        # Ohne Endmarke kein bestaetigter Export; spaeter erneut versuchen.
        if "verbrauch_bis" not in m:
            continue
        paar = (m["rolle"], m["model"])
        zeit = _zeit(m["verbrauch_bis"])
        staende[paar] = max(staende.get(paar, zeit), zeit)
    return staende


def schreiben(nr, ticket_ordner, *, projects=None):
    """Nur vorhandener Sender. Abfragefehler: null Schreiben, lautes Nachholen."""
    import cli_adapter as ca
    if not ca._trace_an():
        _warn("nicht geschrieben (KS_SPUREN_AN nicht an).")
        return None
    try:
        nach = wasserstaende(nr)
    except Exception:  # Telemetrie-Grenze: nie mit unbekanntem Wasserstand senden
        _warn("Spur nicht vollstaendig lesbar; NICHTS geschrieben, naechstes Landen holt nach.")
        return None
    erg = lesen(ticket_ordner, projects=projects, nach=nach)
    if erg["dateien_unlesbar"]:
        return erg
    for g in erg["gruppen"]:
        args = SimpleNamespace(cli="claude", model=g["model"], lauf_rolle=g["rolle"],
                               set_id="ticket-" + str(nr), welle_id="ticket-" + str(nr),
                               anlass="sitzung", verbrauch_von=g["verbrauch_von"],
                               verbrauch_bis=g["verbrauch_bis"],
                               verbrauch_nachrichten=str(g["nachrichten"]))
        if erg["unlesbar"]:
            args.verbrauch_unlesbar = str(erg["unlesbar"])

        def senden(a):
            quelle = ca._verbrauch_in_spur("sitzung", a.model, {
                "input_tokens": g["usage"]["input"], "output_tokens": g["usage"]["output"],
                "sitzungs_usage": g["usage"]})
            if quelle != "sitzung":
                _warn("Verbrauch nicht exportiert; keine Endmarke, naechstes Landen holt nach.")
            return 0

        ca._mit_trace(senden, args)
    return erg


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nr", type=int)
    parser.add_argument("--schreiben", action="store_true")
    args = parser.parse_args(argv)
    # Auch geloeschte Ticket-Ordner sind als Pfad bestimmbar.
    ordner = Path(__file__).resolve().parents[2] / str(args.nr)
    try:
        erg = (schreiben(args.nr, ordner) if args.schreiben else lesen(ordner))
    except (OSError, ValueError):
        _warn("Mitschriften nicht lesbar; keine Inhalte ausgegeben oder gesendet.")
        return 1
    print(json.dumps(erg, ensure_ascii=True))
    return 0 if erg is not None and not (erg["unlesbar"] or erg["dateien_unlesbar"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
