#!/usr/bin/env python3
"""W-MW-1a: Verbrauchs-Metadaten der Claude-Mitschriften, nie Gespraechsinhalt.

Ein Ticket-Projektordner aus ks_paths, keine Profil-Suche. Nachrichtentexte
werden weder ausgewertet noch gespeichert, ausgegeben oder gesendet.
Oertliches Zaehlbuch je Ticket statt Langfuse-Wasserstand: ganze Nachrichten
nach eigener Preisstufe, Eintrag erst nach Generation und Versand-Leeren.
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
                    c = u.get("cache_creation")
                    if c is None:
                        c = {}
                    # Nullable optionale Anthropic-Felder sind wie fehlende
                    # Felder; andere Typen bleiben Fehler (auch bool/Leertext).
                    c = {k: v for k, v in c.items() if v is not None}
                    cache_read = u.get("cache_read_input_tokens")
                    cache_creation = u.get("cache_creation_input_tokens")
                    if cache_read is None:
                        cache_read = 0
                    if cache_creation is None:
                        cache_creation = 0
                    werte = (u["input_tokens"], u["output_tokens"], cache_read,
                             c.get("ephemeral_5m_input_tokens",
                                   cache_creation - c.get("ephemeral_1h_input_tokens", 0)),
                             c.get("ephemeral_1h_input_tokens", 0))
                    if any(type(w) is not int or w < 0 for w in werte):
                        raise ValueError("Usage ungueltig")
                    zeit = _zeit(e["timestamp"])
                    if ident in nachrichten:
                        zeit = nachrichten[ident][1]
                    nachrichten[ident] = (modell, zeit, dict(zip(NUTZUNG, werte)))
                except (ValueError, KeyError, TypeError, AttributeError):
                    fehler += 1
    except OSError:
        dateifehler = 1
    return cwd, adapter, nachrichten, fehler, dateifehler


def _gruppen(alle, gezaehlt):
    """Volle Nachrichten nach Rolle, Modell und eigener Preisstufe packen.

    Stufen ausschliesslich aus MODELLE. Derzeit: gt auf Eingabe samt Cache.
    Andere Bedingungen sperren laut, statt falsch zu rechnen. Niedrige Pakete
    duerfen die naechste Schwelle nicht ueberschreiten.
    """
    from langfuse_modelle import MODELLE
    pakete = {}
    for ident, (rolle, modell, zeit, usage) in alle.items():
        if ident in gezaehlt:
            continue
        grenzen = []
        if modell in MODELLE:
            for stufe in MODELLE[modell]["stufen"]:
                bed = stufe["bedingung"]
                if bed is None:
                    continue
                if (bed["operator"] != "gt" or
                        bed["usageDetailPattern"] != "(input|prompt|cached)" or
                        bed["caseSensitive"]):
                    raise ValueError("Unbekannte Preisbedingung; nichts geschrieben")
                grenzen.append(bed["value"])
        grenzen.sort()
        eingabe = sum(v for k, v in usage.items() if k != "output")
        rang = sum(eingabe > grenze for grenze in grenzen)
        deckel = grenzen[rang] if rang < len(grenzen) else None
        liste = pakete.setdefault((rolle, modell, rang), [])
        if (not liste or (deckel is not None and
                sum(v for k, v in liste[-1]["usage"].items() if k != "output")
                + eingabe > deckel)):
            liste.append(dict(rolle=rolle, model=modell, usage=dict.fromkeys(NUTZUNG, 0),
                              ids=[], nachrichten=0, verbrauch_von=zeit, verbrauch_bis=zeit))
        g = liste[-1]
        for k in NUTZUNG:
            g["usage"][k] += usage[k]
        g["ids"].append(ident)
        g["nachrichten"] += 1
        g["verbrauch_von"] = min(g["verbrauch_von"], zeit)
        g["verbrauch_bis"] = max(g["verbrauch_bis"], zeit)
    return [g for k in sorted(pakete) for g in pakete[k]]


def lesen(ticket_ordner, *, projects=None, gezaehlt=()):
    """Zahlen je Rolle/Modell/Preisstufe; keine Langfuse-Abfrage.

    Alle Dateien einmal, ohne Anzahl-/Zeitlimit. Erster cwd entscheidet auch
    bei spaeterem Ordnerwechsel; Helfer folgen bekannten Eltern allein.
    Erste Datei besitzt die message.id, letzte Zeile darin liefert die volle
    Nutzung. IDs im oertlichen Zaehlbuch sind unabhaengig von Zeit und Rolle
    erledigt. Waechst eine erledigte Nachricht doch nach, bleibt der Zuwachs
    bewusst ungezaehlt (Router-Messung: 0 von 23.618 Nachrichten betroffen).
    """
    ziel = _pfad(ticket_ordner)
    wurzel = Path(ks_paths.claude_projects_dir() if projects is None else projects)
    name = re.sub(r"[^a-zA-Z0-9-]", "-", str(ticket_ordner).replace("\\", "/").rstrip("/"))
    kandidaten = [p for p in wurzel.iterdir() if p.is_dir() and p.name.casefold() == name.casefold()]
    if len(kandidaten) != 1:
        raise ValueError("Ticket-Mitschriftordner fehlt oder ist nicht eindeutig")
    projekt = kandidaten[0]
    dateien = sorted(projekt.glob("*.jsonl"))
    dateien += sorted(projekt.glob("*/subagents/**/agent-*.jsonl"))
    daten = {p: _datei(p) for p in dateien}
    alle = {}
    fehler = dateifehler = 0
    for p, (cwd, adapter, nachrichten, f, df) in daten.items():
        rolle = "hauptsitzung" if p.parent == projekt else "helfer"
        if rolle == "helfer":
            teile = p.relative_to(projekt).parts
            eltern_pfad = projekt.joinpath(*teile[:teile.index("subagents")]).with_suffix(".jsonl")
            eltern = daten.get(eltern_pfad)
            if eltern is not None:
                cwd, adapter = eltern[:2]
        # Bekannte ausgeschlossene Herkunft zaehlt auch ihre Fehler nicht.
        # Unbekannte Herkunft bleibt dagegen als Luecke sichtbar.
        if adapter or (cwd is not None and cwd != ziel):
            continue
        fehler += f
        dateifehler += df
        if cwd != ziel:
            continue
        for ident, (modell, zeit, usage) in nachrichten.items():
            if ident not in alle:
                alle[ident] = (rolle, modell, zeit, usage)
    gruppen = _gruppen(alle, gezaehlt)
    if fehler:
        _warn("%d unlesbare Zeilen; lesbarer Verbrauch wird erfasst, Luecke als verbrauch_unlesbar markiert." % fehler)
    if dateifehler:
        _warn("%d unlesbare Dateien; Schreiben gesperrt, naechstes Landen holt nach." % dateifehler)
    return dict(dateien=len(dateien), unlesbar=fehler, dateien_unlesbar=dateifehler,
                gruppen=gruppen)


def _zaehlbuch_name(nr):
    return "sitzungs_verbrauch_%d.json" % int(nr)


VERSAND_WARTE_MS = 5000
"""Wert 5000 ms, Quelle: oertliche OTLP-Grenze, Router-Auftrag begrenztes
Leeren (BAUCH, ungemessen). Folge bei Frist/Fehler: Gruppe bleibt offen.
Client.flush leert NICHT den OTel-Puffer (langsmith 0.18.2); der aktive
TracerProvider.force_flush leert ihn. OTel 1.45.2 ignoriert timeout_millis,
deshalb umfasst die Frist BEIDE Aufrufe in einem Daemon-Faden. Nach Frist
bleibt die Gruppe offen; spaeterer Versand kann dann doppeln. True belegt
nur das Leeren, nicht HTTP-Annahme oder Zustellung nach dem Sammel-Dienst.
"""


def _versand_leeren():
    import threading
    from langsmith.run_trees import get_cached_client
    from opentelemetry import trace
    # get_otlp_tracer_provider() waere ein NEUER, unbenutzter Provider!
    ergebnis = []

    def leeren():
        try:
            client = get_cached_client()
            client.flush(timeout=VERSAND_WARTE_MS / 1000)
            ergebnis.append(trace.get_tracer_provider().force_flush(
                timeout_millis=VERSAND_WARTE_MS))
        except Exception:  # SDK-Grenze, keine Fremdtexte protokollieren
            ergebnis.append(False)

    faden = threading.Thread(target=leeren, daemon=True)
    faden.start()
    faden.join(timeout=VERSAND_WARTE_MS / 1000)
    return not faden.is_alive() and ergebnis == [True]


def schreiben(nr, ticket_ordner, *, projects=None):
    """Lesen, Senden und Buchen unter EINEM Ticket-Schloss (ablage_zustand).

    Buch enthaelt nur message.id -> True, weder Texte noch Namen. Kaputtes
    Buch sperrt vor dem Senden. Fehlgeschlagene Gruppen bleiben offen.
    Grenze: Prozessabbruch/Plattenfehler nach Versand und vor atomarem Buchen
    kann beim naechsten Lauf doppeln; kein verteiltes Exactly-once-Versprechen.
    """
    import ablage_zustand as az
    import cli_adapter as ca
    import otel_collector
    if not ca._trace_an():
        _warn("nicht geschrieben (KS_SPUREN_AN nicht an).")
        return None
    erg = None

    def buchfehler(_text):
        # ablage.lies kennt fehlend vs kaputt; nicht auf leer zurueckfallen.
        raise ValueError("Zaehlbuch nicht lesbar oder nicht schreibbar")

    def unter_schloss(buch):
        nonlocal erg
        if any(not isinstance(k, str) or not k or v is not True for k, v in buch.items()):
            raise ValueError("Zaehlbuch hat ungueltige Eintraege")
        erg = lesen(ticket_ordner, projects=projects, gezaehlt=buch)
        erg["offen"] = []
        erg["geschrieben"] = 0
        if erg["dateien_unlesbar"]:
            return buch
        if erg["gruppen"] and (not ca._collector_sicherstellen() or
                not otel_collector.schritt_aktiv("transform/sitzungs_usage")):
            _warn("Sammel-Dienst nicht erreichbar oder Einstellung nicht aktuell/feststellbar; "
                  "NICHTS geschrieben. Neustart: python scripts/otel_collector.py stop; "
                  "python scripts/otel_collector.py start")
            erg["offen"] = [g["ids"] for g in erg["gruppen"]]
            return buch
        for g in erg["gruppen"]:
            args = SimpleNamespace(cli="claude", model=g["model"], lauf_rolle=g["rolle"],
                                   set_id="ticket-" + str(nr), welle_id="ticket-" + str(nr),
                                   anlass="sitzung", verbrauch_von=g["verbrauch_von"],
                                   verbrauch_bis=g["verbrauch_bis"],
                                   verbrauch_nachrichten=str(g["nachrichten"]))
            if erg["unlesbar"]:
                args.verbrauch_unlesbar = str(erg["unlesbar"])
            erzeugt = False

            def senden(a):
                nonlocal erzeugt
                quelle = ca._verbrauch_in_spur("sitzung", a.model, {
                    "input_tokens": g["usage"]["input"], "output_tokens": g["usage"]["output"],
                    "sitzungs_usage": g["usage"]})
                erzeugt = quelle == "sitzung"
                ca._LETZTER_LAUF.update(run_status="ok" if erzeugt else "run_error",
                                        returncode=0 if erzeugt else 1)
                return 0 if erzeugt else 1

            try:
                ca._mit_trace(senden, args)
                ok = erzeugt and _versand_leeren()
            except Exception:  # SDK-/Versandgrenze: keine Fremdtexte ausgeben
                ok = False
            if ok:
                buch.update(dict.fromkeys(g["ids"], True))
                erg["geschrieben"] += g["nachrichten"]
            else:
                erg["offen"].append(g["ids"])
                _warn("Verbrauch nicht exportiert/geleert; Gruppe bleibt offen, naechstes Landen holt nach.")
        return buch

    try:
        gespeichert = az.aendere(_zaehlbuch_name(nr), unter_schloss, melder=buchfehler)
    except (OSError, ValueError):
        _warn("Zaehlbuch nicht lesbar/schreibbar; NICHTS bestaetigt, naechstes Landen holt nach.")
        return None
    if not gespeichert:
        _warn("Zaehlbuch nicht gespeichert; NICHTS bestaetigt, naechstes Landen holt nach.")
        return None
    return erg


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nr", type=int)
    parser.add_argument("--schreiben", action="store_true")
    parser.add_argument("--steuer-ordner", type=Path)
    args = parser.parse_args(argv)
    # Auch geloeschte Ticket-Ordner sind als Pfad bestimmbar.
    ordner = (args.steuer_ordner if args.steuer_ordner is not None
              else Path(__file__).resolve().parents[2] / str(args.nr))
    try:
        erg = (schreiben(args.nr, ordner) if args.schreiben else lesen(ordner))
    except (OSError, ValueError):
        _warn("Mitschriften nicht lesbar; keine Inhalte ausgegeben oder gesendet.")
        return 1
    print(json.dumps(erg, ensure_ascii=True))
    return 0 if erg is not None and not (erg["unlesbar"] or erg["dateien_unlesbar"] or erg.get("offen")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
