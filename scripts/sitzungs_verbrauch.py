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
import os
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
    eine unlesbare Schlusszeile ohne LF bleibt zum Nachholen offen, samt
    der zuletzt gelesenen Nachricht (deren Nutzung noch vorlaeufig sein kann).
    Nur ein Dateilesefehler sperrt Schreiben bis zum naechsten Landen.
    """
    cwd = None
    adapter = False
    nachrichten = {}
    letzte_nachricht = None
    fehler = 0
    dateifehler = 0
    zeilen_offen = 0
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
                    letzte_nachricht = ident
                except (ValueError, KeyError, TypeError, AttributeError):
                    if not zeile.endswith(b"\n"):
                        zeilen_offen += 1
                    else:
                        fehler += 1
    except OSError:
        dateifehler = 1
    if zeilen_offen and letzte_nachricht is not None:
        # Die halbe Fortsetzung kann zur letzten lesbaren Nachricht gehoeren.
        # Weder vorlaeufige Token noch eine leere Nachricht endgueltig buchen.
        del nachrichten[letzte_nachricht]
    return cwd, adapter, nachrichten, fehler, dateifehler, zeilen_offen


class PreisbedingungUnbekannt(ValueError):
    """Die Preistabelle verlangt eine noch nicht unterstuetzte Bedingung."""


def _listenpreis(modell, usage):
    """USD je voller Anfrage; unbekannte Modelle bleiben Langfuses Rechnung.

    Preise aus MODELLE, sonst NUR_BELEGT als einzige bedingungslose Stufe;
    fehlt beides, bleibt der Betrag weg. PREIS_SCHLUESSEL benennt die Arten.
    Die Bedingungen gelten fuer Eingabe SAMT allen Cache-Arten je Nachricht.
    """
    from langfuse_modelle import MODELLE, NUR_BELEGT, PREIS_SCHLUESSEL
    if modell in MODELLE:
        stufen = MODELLE[modell]["stufen"]
    elif modell in NUR_BELEGT:
        stufen = [{"bedingung": None, "preise": NUR_BELEGT[modell]}]
    else:
        return None
    preise = stufen[0]["preise"]
    eingabe = sum(v for k, v in usage.items() if k != "output")
    for stufe in stufen[1:]:
        bed = stufe["bedingung"]
        if (bed is None or bed["operator"] != "gt" or
                bed["usageDetailPattern"] != "(input|prompt|cached)" or
                bed["caseSensitive"]):
            raise PreisbedingungUnbekannt("Unbekannte Preisbedingung; nichts geschrieben")
        if eingabe > bed["value"]:
            preise = stufe["preise"]
    je_token = {alias: preise[name] / 1e6
                for name, aliase in PREIS_SCHLUESSEL.items() for alias in aliase}
    return sum(tokens * je_token[art] for art, tokens in usage.items())


def _gruppen(alle, gezaehlt):
    """Ein Paket je Rolle/Modell/UTC-Tag; Preis zuerst je Nachricht rechnen."""
    pakete = {}
    for ident, (rolle, modell, zeit, usage) in alle.items():
        if ident in gezaehlt:
            continue
        key = (rolle, modell, zeit[:10])  # _zeit liefert immer UTC.
        preis = _listenpreis(modell, usage)
        if key not in pakete:
            pakete[key] = dict(rolle=rolle, model=modell, usage=dict.fromkeys(NUTZUNG, 0),
                               ids=[], nachrichten=0, verbrauch_von=zeit, verbrauch_bis=zeit)
            if preis is not None:
                pakete[key]["kosten"] = {"total": 0.0}
        g = pakete[key]
        if preis is not None:
            g["kosten"]["total"] += preis
        for k in NUTZUNG:
            g["usage"][k] += usage[k]
        g["ids"].append(ident)
        g["nachrichten"] += 1
        g["verbrauch_von"] = min(g["verbrauch_von"], zeit)
        g["verbrauch_bis"] = max(g["verbrauch_bis"], zeit)
    return [pakete[k] for k in sorted(pakete)]


def _dach_aufgeloest(ordner):
    """Schreibweise mit aufgeloestem Dach (Verweis davor); der Ticket-Ordner selbst bleibt unaufgeloest."""
    ordner = Path(ordner)
    return _pfad(Path(os.path.realpath(ordner.parent)) / ordner.name)


def _eigene_orte(ticket_ordner):
    """Als eigene Herkunft geltende Orte: der gelesene Ordner; liegt er an einem der beiden Orte
    seines Tickets (`ticket_orte`), auch der andere (kopierte Mitschrift mit altem `cwd`). Verglichen wird
    mit aufgeloestem Dach; beide Schreibweisen (wie genannt und aufgeloest) gelten."""
    eigene = {_pfad(ticket_ordner), _dach_aufgeloest(ticket_ordner)}
    nr = Path(ticket_ordner).name
    if not (nr.isascii() and nr.isdecimal()):
        return eigene
    import wurzeln
    try:
        if wurzeln.neues_dach(wurzeln.CODE_ORDNERNAME) is None:
            return eigene
        # Einen zweiten Ort gibt es nur zum abgeleiteten Dach `<Ort>/Bau_System.worktrees`; es haengt allein am
        # Systemort, eine unbeteiligte ungueltige Orts-Variable stoert darum nicht.
        dach = wurzeln.neues_dach(wurzeln.HAUPTORDNER_NAME + wurzeln.DACH_ENDUNG)
        orte = [p for p in wurzeln.ticket_orte(wurzeln.CODE_ORDNERNAME, nr, dach) if p]
    except wurzeln.WurzelFehler as exc:
        raise OrtNichtPruefbar(str(exc)) from exc
    aufgeloest = {_dach_aufgeloest(p) for p in orte}
    if _dach_aufgeloest(ticket_ordner) not in aufgeloest:
        return eigene
    return eigene | aufgeloest | {_pfad(p) for p in orte}


def lesen(ticket_ordner, *, projects=None, gezaehlt=()):
    """Zahlen je Rolle/Modell/UTC-Tag; keine Langfuse-Abfrage.

    Alle Dateien einmal, ohne Anzahl-/Zeitlimit. Erster cwd entscheidet auch
    bei spaeterem Ordnerwechsel; Helfer folgen dem bekannten Eltern-Ort,
    sonst ihrem eigenen. sdk-cli am Helfer selbst oder an den Eltern
    schliesst den Helfer aus; fehlende Eltern-Herkunft hebt das nicht auf.
    Erste Datei besitzt die message.id, letzte Zeile darin liefert die volle
    Nutzung. IDs im oertlichen Zaehlbuch sind unabhaengig von Zeit und Rolle
    erledigt. Waechst eine erledigte Nachricht doch nach, bleibt der Zuwachs
    bewusst ungezaehlt (Router-Messung: 0 von 23.618 Nachrichten betroffen).
    """
    eigene = _eigene_orte(ticket_ordner)
    wurzel = Path(ks_paths.claude_projects_dir() if projects is None else projects)
    name = _mitschrift_name(ticket_ordner)
    kandidaten = [p for p in wurzel.iterdir() if p.is_dir() and p.name.casefold() == name.casefold()]
    if len(kandidaten) != 1:
        raise ValueError("Ticket-Mitschriftordner fehlt oder ist nicht eindeutig")
    projekt = kandidaten[0]
    dateien = sorted(projekt.glob("*.jsonl"))
    dateien += sorted(projekt.glob("*/subagents/**/agent-*.jsonl"))
    daten = {p: _datei(p) for p in dateien}
    alle = {}
    fehler = dateifehler = zeilen_offen = 0
    for p, (cwd, adapter, nachrichten, f, df, zo) in daten.items():
        rolle = "hauptsitzung" if p.parent == projekt else "helfer"
        if rolle == "helfer":
            teile = p.relative_to(projekt).parts
            eltern_pfad = projekt.joinpath(*teile[:teile.index("subagents")]).with_suffix(".jsonl")
            eltern = daten.get(eltern_pfad)
            if eltern is not None:
                if eltern[0] is not None:
                    cwd = eltern[0]
                adapter = adapter or eltern[1]
        # Bekannte ausgeschlossene Herkunft zaehlt auch ihre Fehler nicht.
        # Unbekannte Herkunft bleibt dagegen als Luecke sichtbar.
        if adapter or (cwd is not None and cwd not in eigene):
            continue
        fehler += f
        dateifehler += df
        zeilen_offen += zo
        if cwd is None:
            fehler += len(nachrichten)  # Fehlender Ort: Nachrichten-Luecke, kein OSError.
            continue
        for ident, (modell, zeit, usage) in nachrichten.items():
            if ident not in alle:
                alle[ident] = (rolle, modell, zeit, usage)
    leere = [ident for ident, (_, _, _, usage) in alle.items()
             if ident not in gezaehlt and sum(usage.values()) == 0]
    gruppen = _gruppen(alle, set(gezaehlt).union(leere))
    if fehler:
        _warn("%d unlesbare Zeilen; lesbarer Verbrauch wird erfasst, Luecke als verbrauch_unlesbar markiert." % fehler)
    if dateifehler:
        _warn("%d unlesbare Dateien; Schreiben gesperrt, naechstes Landen holt nach." % dateifehler)
    if zeilen_offen:
        _warn("%d noch offene Schlusszeilen; lesbarer Verbrauch wird erfasst, naechstes Landen holt nach." % zeilen_offen)
    return dict(dateien=len(dateien), unlesbar=fehler, dateien_unlesbar=dateifehler,
                zeilen_offen=zeilen_offen, gruppen=gruppen, leere=leere)


def _zaehlbuch_name(nr):
    return "sitzungs_verbrauch_%d.json" % int(nr)


VERSAND_WARTE_MS = 5000
"""Wert 5000 ms, Quelle: oertliche OTLP-Grenze, Router-Auftrag begrenztes
Leeren (BAUCH, ungemessen). Folge beim ersten Fristablauf/Fehler: diese
und alle weiteren Gruppen bleiben ohne weiteren Versuch offen.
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
            # langsmith 0.18.2 kehrt auch bei Fristablauf ohne Fehler zurueck.
            # Fehlende/unlesbare Queue ist kein Beleg fuer geleerten Versand.
            if client.tracing_queue.unfinished_tasks != 0:
                ergebnis.append(False)
                return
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

    def buchen(buch):
        # Vorhandener atomarer Schreibbaustein; das aeussere Ticket-Schloss
        # bleibt auch zwischen diesen Checkpoints und dem naechsten Versand an.
        if not az._unter_schloss(name, lambda _alt: buch, buchfehler,
                                rot, schloss, ziel, verz, rot.SCHLOSS_TIMEOUT_S):
            raise ValueError("Zaehlbuch nicht gespeichert")

    def unter_schloss(buch):
        nonlocal erg
        if any(not isinstance(k, str) or not k or v is not True for k, v in buch.items()):
            raise ValueError("Zaehlbuch hat ungueltige Eintraege")
        try:
            erg = lesen(ticket_ordner, projects=projects, gezaehlt=buch)
        except PreisbedingungUnbekannt:
            raise
        except (OSError, ValueError):
            _warn("Mitschriften nicht lesbar (Ordner fehlt, nicht eindeutig oder nicht lesbar); "
                  "NICHTS geschrieben, naechstes Landen holt nach.")
            return buch
        erg["geschrieben"] = 0
        erg["offen"] = [g["ids"] for g in erg["gruppen"]]
        if erg["dateien_unlesbar"]:
            return buch
        # Ganz leere Nachrichten benoetigen weder Huelle noch lebenden Dienst,
        # auch nicht neben Nachrichten mit Token desselben Modells/Tags.
        if erg["leere"]:
            buch.update(dict.fromkeys(erg["leere"], True))
            buchen(buch)
            erg["geschrieben"] += len(erg["leere"])
        pakete = erg["gruppen"]
        if pakete and (not ca._collector_sicherstellen() or
                not otel_collector.schritt_aktiv("transform/sitzungs_usage")):
            _warn("Sammel-Dienst nicht erreichbar oder Einstellung nicht aktuell/feststellbar; "
                  "Kein Verbrauch gesendet. Neustart: python scripts/otel_collector.py stop; "
                  "python scripts/otel_collector.py start")
            return buch
        for g in pakete:
            args = SimpleNamespace(cli="claude", model=g["model"], lauf_rolle=g["rolle"],
                                   set_id="ticket-" + str(nr), welle_id="ticket-" + str(nr),
                                   anlass="sitzung", verbrauch_von=g["verbrauch_von"],
                                   verbrauch_bis=g["verbrauch_bis"],
                                   verbrauch_nachrichten=str(g["nachrichten"]),
                                   sitzungs_startzeit=datetime.fromisoformat(g["verbrauch_bis"]))
            if erg["unlesbar"]:
                args.verbrauch_unlesbar = str(erg["unlesbar"])
            erzeugt = False

            def senden(a):
                nonlocal erzeugt
                zahlen = {"input_tokens": g["usage"]["input"],
                          "output_tokens": g["usage"]["output"],
                          "sitzungs_usage": g["usage"]}
                if "kosten" in g:
                    zahlen["sitzungs_kosten"] = g["kosten"]
                quelle = ca._verbrauch_in_spur("sitzung", a.model, zahlen,
                                               startzeit=a.sitzungs_startzeit)
                erzeugt = quelle == "sitzung"
                ca._LETZTER_LAUF.update(run_status="ok" if erzeugt else "run_error",
                                        returncode=0 if erzeugt else 1)
                return 0 if erzeugt else 1

            try:
                ca._mit_trace(senden, args)
                ok = (erzeugt and args.sitzungs_huelle_ok and _versand_leeren()
                      and otel_collector.erreichbar())
            except Exception:  # SDK-/Versandgrenze: keine Fremdtexte ausgeben
                ok = False
            if ok:
                buch.update(dict.fromkeys(g["ids"], True))
                buchen(buch)  # Fehler verlaesst den Lauf, kein weiterer Versand.
                erg["geschrieben"] += g["nachrichten"]
                erg["offen"].remove(g["ids"])
            else:
                _warn("Verbrauch nicht exportiert/geleert oder Dienst ausgefallen; "
                      "Gruppe bleibt offen, weitere Pakete ohne Versuch offen.")
                break
        return buch

    try:
        name = _zaehlbuch_name(nr)
        ziel = az.pfad(name)
        verz = os.path.dirname(ziel)
        os.makedirs(verz, exist_ok=True)
        rot = az._rotation()
        with rot._Schloss(ziel) as schloss:
            if not schloss.hat:
                raise ValueError("Ticket-Schloss nicht bekommen")
            unter_schloss(az.lies(name, melder=buchfehler))
    except PreisbedingungUnbekannt:
        _warn("Unbekannte Preisbedingung; NICHTS geschrieben, Preistabelle pruefen.")
        return None
    except (OSError, ValueError):
        _warn("Zaehlbuch nicht lesbar/schreibbar; NICHTS bestaetigt fuer diesen Buchschritt; "
              "fruehere Buchungen bleiben erhalten, naechstes Landen holt offene Gruppen nach.")
        return None
    return erg


EXIT_ZEILEN_LUECKE = 3
"""Alles Lesbare gebucht; nur unlesbare Zeilen bleiben, kein Nachhol-Befehl."""


class OrtNichtPruefbar(ValueError):
    """Ein Ticket- oder Mitschrift-Ort ist nicht lesbar; die Meldung nennt den Pfad."""


def _steuer_ordner(nr):
    """Ticket-Ordner am alten oder neuen Ort. Ist er weggeraeumt, entscheidet, unter welchem der
    beiden Namen eine Mitschrift liegt (unter beiden: der neue); ohne Mitschrift der alte Ort. Zwei
    vorhandene Ordner sind ein Fehler."""
    import wurzeln
    try:
        try:
            dach = wurzeln.systemorte().arbeitsordner_dach
        except wurzeln.WurzelFehler:
            # `systemorte()` prueft auch Orte, die fuer den Ticket-Ordner nichts bedeuten: wie `_eigene_orte()` haengt
            # das abgeleitete Dach allein am Systemort. Ein ausdrueckliches Dach wird nie uebergangen.
            dach = (None if any(os.environ.get(n, "").strip() for n in wurzeln.ENV_ARBEITSORDNER_DACH)
                    else wurzeln.neues_dach(wurzeln.HAUPTORDNER_NAME + wurzeln.DACH_ENDUNG))
            if dach is None:
                raise
        orte = [p for p in wurzeln.ticket_orte(wurzeln.CODE_ORDNERNAME, nr, dach) if p]
        treffer = [p for p in orte if wurzeln.pfad_steht(p)]
    except wurzeln.WurzelFehler as exc:
        raise OrtNichtPruefbar(str(exc)) from exc
    if not treffer:
        wurzel = Path(ks_paths.claude_projects_dir())
        namen = {p.name.casefold() for p in wurzel.iterdir() if p.is_dir()} if wurzel.is_dir() else set()
        treffer = [p for p in orte if _mitschrift_name(Path(p)).casefold() in namen][-1:]
    if len(treffer) > 1:
        raise ValueError("Ticket-Ordner steht an beiden Orten")
    return Path(treffer[0] if treffer else orte[0])


def _mitschrift_name(ticket_ordner):
    return re.sub(r"[^a-zA-Z0-9-]", "-", str(ticket_ordner).replace("\\", "/").rstrip("/"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nr", type=int)
    parser.add_argument("--schreiben", action="store_true")
    parser.add_argument("--steuer-ordner", type=Path)
    args = parser.parse_args(argv)
    try:
        # Auch geloeschte Ticket-Ordner sind aus den Systemorten bestimmbar.
        ordner = (args.steuer_ordner if args.steuer_ordner is not None
                  else _steuer_ordner(args.nr))
        erg = (schreiben(args.nr, ordner) if args.schreiben else lesen(ordner))
    except PreisbedingungUnbekannt:
        _warn("Unbekannte Preisbedingung; NICHTS geschrieben, Preistabelle pruefen.")
        return 1
    except OrtNichtPruefbar as exc:
        _warn("%s; keine Inhalte ausgegeben oder gesendet." % exc)
        return 1
    except (OSError, ValueError):
        _warn("Mitschriften nicht lesbar; keine Inhalte ausgegeben oder gesendet.")
        return 1
    if args.schreiben:
        print(json.dumps(dict(pakete=len(erg["gruppen"]) if erg is not None else 0,
                              geschrieben=erg["geschrieben"] if erg is not None else 0,
                              offen=sum(len(ids) for ids in erg["offen"]) if erg is not None else None,
                              zeilen_offen=erg["zeilen_offen"] if erg is not None else None,
                              unlesbar=erg["unlesbar"] + erg["dateien_unlesbar"] if erg is not None else None)))
    else:
        print(json.dumps(erg, ensure_ascii=True))
    if (args.schreiben and erg is not None and erg["unlesbar"]
            and not erg["dateien_unlesbar"] and not erg["zeilen_offen"] and not erg["offen"]):
        return EXIT_ZEILEN_LUECKE
    return 0 if erg is not None and not (erg["unlesbar"] or erg["dateien_unlesbar"]
                                       or erg["zeilen_offen"] or erg.get("offen")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
