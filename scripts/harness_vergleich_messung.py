#!/usr/bin/env python3
"""E0: lesende Rest-Messung, explizite Belegluecken statt Kostenherkunft raten.

V2-Listenpfad ersetzt die 404 der v1-Einzelabfrage. Keine Ingestion, kein
Anlegen einer Testdefinition: die aktive Vorrang-Probe bleibt ein Handgriff.
14 Tage Rollenfenster: Plan B5 (BAUCH). 50 juengste Adapter-Huellen je Harness:
B0-Stichprobe. Opencode: 50 juengste Plugin-Beobachtungen im Fenster,
unabhaengig von Adapter-Huellen (E0-Korrektur #3583).
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import langfuse_modelle as lm
from utils import atomic_write_text, validate_code_write

ROLLEN_TAGE = 14  # Plan B5, BAUCH; kann seltene Quellen verpassen.
HUELLEN_JE_HARNESS = 50  # B0 Nr.1: reproduzierbare juengste Stichprobe.
OPENCODE_BEOBACHTUNGEN = 50  # Plan B0 Nr.1 / Auftrag #3583: N=50 jetzt je Plugin-Stichprobe.
# Konsequenz: nur die juengsten N opencode.* im 14-Tage-Fenster, keine Vollerhebung.
UNBEKANNTE_NAMEN = 10  # Auftrag #3583: haeufigste Namen; Rest bleibt in n enthalten.
BELEG_REL = "docs/belege/3583/e0_messung_ausgabe.md"  # Vorgabewert; der Ort kommt aus wurzeln.papier_basis()


def beleg_pfad():
    """Ausgabe-Beleg im Papier-Ort (`KS_PAPIER_ROOT`, sonst Vorgabe der Wurzel-Kette), nie neben dieser Datei."""
    from scripts import wurzeln
    return Path(wurzeln.papier_basis(workspace_root=str(Path(__file__).resolve().parents[1]))) / BELEG_REL


def _meta(b, schluessel):
    m = b.get("metadata") or {}
    return m.get(schluessel) or m.get("attributes.langsmith.metadata." + schluessel)


def _quelle(b):
    # Plugin-Namen sind im E0-Vorab-Beleg nachgewiesen; ks_set/ks_welle
    # verbinden Laeufe, identifizieren allein aber KEIN Harness (Collector).
    if str(b.get("name", "")).startswith("opencode."):
        return "opencode"
    quelle = _meta(b, "cli") or _meta(b, "quelle")
    if quelle:
        return str(quelle)
    return "unbekannt"


def _ohne_sitzungen(beobachtungen):
    """Sitzungs-Huellen samt Kindern gehoeren nicht zur Adapter-Stichprobe."""
    sitzungen = {b["traceId"] for b in beobachtungen
                 if _meta(b, "anlass") == "sitzung" and b.get("traceId")}
    return [b for b in beobachtungen
            if _meta(b, "anlass") != "sitzung" and b.get("traceId") not in sitzungen]


def rollen_anteile(beobachtungen):
    """Spuren je Quelle, nicht Kind-Beobachtungen als unabhaengige Faelle zaehlen."""
    beobachtungen = _ohne_sitzungen(beobachtungen)
    spuren = defaultdict(dict)
    quellkarte = {b.get("traceId"): _quelle(b) for b in beobachtungen
                  if b.get("name") == "cli_adapter.run" and b.get("traceId")}
    # Eigene Plugin-Traces haben keine cli_adapter.run-Huelle. Ihre Quelle
    # gilt auch fuer weitere Beobachtungen derselben Spur, unabhaengig von Reihenfolge.
    for b in beobachtungen:
        if b.get("traceId") and _quelle(b) == "opencode":
            quellkarte.setdefault(b["traceId"], "opencode")
    unbekannte_namen = Counter()
    for b in beobachtungen:
        q = quellkarte.get(b.get("traceId"), _quelle(b))
        if q == "unbekannt":
            unbekannte_namen[str(b.get("name", ""))] += 1
        ident = b.get("traceId") or b["id"]
        spuren[q][ident] = spuren[q].get(ident, False) or bool(_meta(b, "rolle") or _meta(b, "ks_rolle"))
    ergebnis = {q: {"n": len(s), "ohne_rolle": sum(not x for x in s.values()),
                    "anteil": sum(not x for x in s.values()) / len(s)} for q, s in spuren.items()}
    if unbekannte_namen:
        # Namen-Haeufigkeiten zaehlen Beobachtungen; n oben zaehlt Spuren.
        ergebnis["unbekannt"]["haeufigste_namen"] = [
            {"name": name, "n": n} for name, n in unbekannte_namen.most_common(UNBEKANNTE_NAMEN)]
    return ergebnis


def listenpreis_kosten(usage, preis):
    """Usage * USD/Mio. Unbekannte Nutzungsarten niemals als kostenlos zaehlen."""
    if not preis or not usage:
        return None
    preise = preis["stufen"][0]["preise"]
    for t in preis["stufen"][1:]:
        bed = t["bedingung"]
        kontext = sum(v for k, v in usage.items() if re.search(bed["usageDetailPattern"], k, re.I))
        if bed["operator"] == "gt" and kontext > bed["value"]:
            preise = t["preise"]
    api_preise = lm._stufen_preise(preise)
    api_preise.update({k: lm._je_token(v) for k, v in preise.items() if k.startswith("input_cache_creation")})
    summe = 0.0
    for k, tokens in usage.items():
        if k == "total" or not tokens:
            continue
        if k not in api_preise:
            return None
        summe += tokens * api_preise[k]
    # Eine unvollstaendige Token-Aufschluesselung ist kein voller Gegenwert.
    if usage.get("total", 0) > 0 and sum(v for k, v in usage.items() if k != "total") < usage["total"]:
        return None
    return summe


def kostenexport_lesen(pfad):
    """Nur lokal vorbereiteter ClickHouse-Export, keine DB-Zugangsdaten.

    Schema: Langfuse canonical/0002_observations.up.sql (Beleg im E0-Doc).
    Ein Projekt, FINAL/neuester Stand, JSON-Liste; keine Inputs/Outputs noetig.
    """
    daten = json.loads(Path(pfad).read_text(encoding="utf-8"))
    if not isinstance(daten, list):
        raise ValueError("Kostenexport muss eine JSON-Liste sein")
    index = {}
    for z in daten:
        if (not isinstance(z, dict) or not z.get("id") or not z.get("trace_id")
                or not isinstance(z.get("provided_cost_details"), dict)
                or not isinstance(z.get("cost_details"), dict)):
            raise ValueError("Kostenexport: id/trace_id/provided_cost_details/cost_details fehlen")
        for wert in [*z["provided_cost_details"].values(), *z["cost_details"].values()]:
            if not math.isfinite(float(wert)) or float(wert) < 0:
                raise ValueError("Kostenexport: ungueltiger Dollarwert")
        schluessel = (z["id"], z["trace_id"])
        if schluessel in index:
            raise ValueError("Kostenexport: doppelte Beobachtung; FINAL/Projektfilter erforderlich")
        index[schluessel] = z
    return index


def opencode_abgleich(kinder, preise, kostenexport=None):
    ergebnis = {"n": 0, "plugin_0": 0, "herkunft": {"provided": 0, "calculated": 0, "unbekannt": 0},
                "abweichung_messbar": 0, "abweichung_nicht_messbar": 0, "kinder": []}
    for b in kinder:
        if b.get("name") not in ("opencode.llm", "opencode.session"):
            continue
        # V2 publiziert costDetails, aber keine provided/calculated-Felder.
        # Ohne internalModelId kann Langfuse nicht aus einer Definition rechnen.
        # Mit Definition ist die Herkunft NICHT eindeutig: Plugin darf vorgeben.
        kosten = (b.get("costDetails") or {}).get("total", b.get("totalCost"))
        herkunft = "provided" if b.get("costDetails") and kosten is not None and not b.get("internalModelId") else "unbekannt"
        grund = "indirekt: Kosten ohne Modelldefinition" if herkunft == "provided" else "V2 liefert keine direkte Herkunft"
        roh = (kostenexport or {}).get((b.get("id"), b.get("traceId")))
        plugin_kosten = kosten if herkunft == "provided" else None
        if roh is not None:
            geliefert = roh["provided_cost_details"]
            effektiv = roh["cost_details"]
            if geliefert:
                herkunft = "provided"
                # Auch explizite 0 bleibt provided, selbst MIT Modelldefinition.
                plugin_kosten = float(geliefert["total"] if "total" in geliefert else sum(float(v) for v in geliefert.values()))
            elif effektiv and roh.get("total_cost") is not None:
                herkunft, plugin_kosten = "calculated", None
            else:
                herkunft, plugin_kosten = "unbekannt", None
            grund = "direkt: ClickHouse provided_cost_details/cost_details"
        ergebnis["n"] += 1
        ergebnis["herkunft"][herkunft] += 1
        if herkunft == "provided" and plugin_kosten == 0:
            ergebnis["plugin_0"] += 1
        gegenwert = listenpreis_kosten(b.get("usageDetails"), preise.get(lm.modellname(b)))
        messluecke = None
        if gegenwert is None:
            messluecke = ("Preis fehlt" if lm.modellname(b) not in preise
                          else "Usage nicht vollstaendig bepreisbar")
        elif herkunft != "provided":
            messluecke = "Plugin-Kostenherkunft nicht belegt" if herkunft == "unbekannt" else "Berechnet, keine Plugin-Kosten"
        elif roh is not None and "total" not in roh["provided_cost_details"] and any(
                k != "total" and k not in roh["provided_cost_details"] for k in roh["cost_details"]):
            messluecke = "Plugin-Kosten nur teilweise geliefert; kein voller Gegenwertvergleich"
        if messluecke:
            ergebnis["abweichung_nicht_messbar"] += 1
            print("E0 Abweichung nicht messbar: %s Modell=%s Grund=%s" %
                  (b.get("id"), lm.modellname(b), messluecke), flush=True)
        else:
            ergebnis["abweichung_messbar"] += 1
        ergebnis["kinder"].append({"id": b.get("id"), "modell": lm.modellname(b), "herkunft": herkunft,
                                  "beleg": grund, "messluecke": messluecke,
                                  "plugin_usd": plugin_kosten,
                                  "listenpreis_usd": gegenwert,
                                  "abweichung_usd": plugin_kosten - gegenwert if messluecke is None else None})
    return ergebnis


def vorrang_auswerten(probe):
    """Lesende Auswertung einer extern vorbereiteten kontrollierten Probe.

    Eingabe: observation, eigene_definition_id, erwartete_kosten_usd.
    Nicht nur modelId pruefen: bekannter Dollar-Gegenwert muss ebenfalls passen.
    """
    b = probe["observation"]
    kosten = b.get("totalCost")
    if kosten is None or not b.get("internalModelId"):
        return {"status": "nicht messbar"}
    passt = (b["internalModelId"] == probe["eigene_definition_id"]
             and math.isclose(kosten, probe["erwartete_kosten_usd"], rel_tol=lm.PREIS_TOLERANZ))
    return {"status": "eigen gewinnt" if passt else "Abweichung", "observation": b["id"], "kosten_usd": kosten}


def messen(beobachtungen, preise, jetzt, probe=None, kostenexport=None):
    beobachtungen = _ohne_sitzungen(beobachtungen)
    bis = jetzt.isoformat()
    von = (jetzt - timedelta(days=ROLLEN_TAGE)).isoformat()
    fenster = [b for b in beobachtungen if von <= (b.get("startTime") or "") < bis]
    huellen = defaultdict(list)
    for b in fenster:
        if b.get("name") == "cli_adapter.run":
            huellen[_quelle(b)].append(b)
    # Kosten liegen an Generationen (cli_adapter.verbrauch / opencode.llm),
    # nicht an cli_adapter.run. Nur vorhandene traceIds verbinden Beobachtungen;
    # fehlende Kosten sind hier kein Nachweis fuer einen kostenlosen Lauf.
    kindkosten = defaultdict(float)
    tokenkinder = defaultdict(list)
    for b in beobachtungen:
        if b.get("traceId") and b.get("name") != "cli_adapter.run":
            if any(v > 0 for v in (b.get("usageDetails") or {}).values()):
                tokenkinder[b["traceId"]].append(b)
            kosten = (b.get("costDetails") or {}).get("total", b.get("totalCost"))
            if kosten is not None:
                kindkosten[b["traceId"]] += kosten
    stichprobe = {}
    for q, daten in huellen.items():
        auswahl = sorted(daten, key=lambda b: b.get("startTime") or "", reverse=True)[:HUELLEN_JE_HARNESS]
        stichprobe[q] = {"n": len(auswahl), "mit_kosten": sum(kindkosten[b["traceId"]] > 0 for b in auswahl if b.get("traceId")),
                         "ohne_trace_id": sum(not b.get("traceId") for b in auswahl),
                         "mit_tokens": 0, "preis_fehlt": 0, "messluecke": 0, "kostenluecken": []}
        for huelle in auswahl:
            kinder_mit_tokens = tokenkinder.get(huelle.get("traceId"), [])
            # Manche Quellen melden Usage bereits an der Huelle. Nicht doppelt
            # zaehlen, wenn dieselben Tokens an Generationen aufgeschluesselt sind.
            if not kinder_mit_tokens and any(v > 0 for v in (huelle.get("usageDetails") or {}).values()):
                kinder_mit_tokens = [huelle]
            if not kinder_mit_tokens:
                continue
            stichprobe[q]["mit_tokens"] += 1
            fehlend, messluecke = set(), set()
            for kind in kinder_mit_tokens:
                kosten = (kind.get("costDetails") or {}).get("total", kind.get("totalCost"))
                if kosten is not None and kosten > 0:
                    continue
                modell = lm.modellname(kind)
                # Ein fehlender Modellname ist ebenfalls kein belegter Preis.
                ziel = fehlend if not preise.get(modell) else messluecke
                ziel.add(modell or "Modellname fehlt")
            for feld, modelle, status in (
                    ("preis_fehlt", fehlend, "Preis fehlt"),
                    ("messluecke", messluecke, "Messluecke: Kosten fehlen trotz Preis")):
                if not modelle:
                    continue
                stichprobe[q][feld] += 1
                stichprobe[q]["kostenluecken"].append({
                    "lauf_id": huelle.get("id"), "trace_id": huelle.get("traceId"),
                    "status": status, "modelle": sorted(modelle), "kosten_usd": None})
                print("E2 %s: Harness=%s Lauf=%s Modelle=%s" %
                      (status, q, huelle.get("id"), ", ".join(sorted(modelle))), flush=True)
    plugin = [b for b in fenster if str(b.get("name", "")).startswith("opencode.")]
    kinder = sorted(plugin, key=lambda b: b.get("startTime") or "", reverse=True)[:OPENCODE_BEOBACHTUNGEN]
    return {"zeitraum": {"von": von, "bis": bis, "quelle": "Plan B5, 14 Tage BAUCH"},
            "stichprobe_huellen": stichprobe,
            "huellen_kosten_zaehlung": (
                "mit_kosten: Summe der Kosten der Kind-Beobachtungen mit derselben traceId > 0; "
                "costDetails.total, sonst totalCost, aus allen eingelesenen Beobachtungen. "
                "cli_adapter.run selbst wird nicht summiert; fehlende Kosten/traceId "
                "belegen keinen kostenlosen Lauf. Separate Plugin-Traces sind nicht zuordenbar. "
                "mit_tokens: Laeufe mit positiver Usage an Kindern, ersatzweise Huelle. "
                "preis_fehlt/messluecke: Laeufe mit Tokens ohne positive Kosten, getrennt nach "
                "fehlendem/vorhandenem Preis je Modell; auch bei teilweise bepreisten Laeufen. "
                "Ein Lauf kann beide Luecken tragen; kosten_usd bleibt unbekannt (null), nicht 0."),
            "rollen_je_quelle": rollen_anteile(fenster),
            "stichprobe_opencode": {"limit": OPENCODE_BEOBACHTUNGEN, "im_fenster": len(plugin),
                                    "n": len(kinder),
                                    "quelle": "Plan B0 Nr.1 / E0-Korrektur #3583: juengste opencode.* statt Huellen-Traces"},
            "opencode": opencode_abgleich(kinder, preise, kostenexport),
            "direkte_kostenherkunft": ("Kostenexport vorhanden; Beleg je Kind, fehlende Zeilen bleiben indirekt/unbekannt"
                                       if kostenexport is not None else
                                       "offen: V2 liefert keine Trennung; Handgriff --kostenexport erforderlich"),
            "vorrang": vorrang_auswerten(probe) if probe else {"status": "offen: kontrollierte Langfuse-Probe durch Hans"},
            "pi_usage_cost": "optional, nicht gemessen; kein kostenpflichtiger Lauf gestartet"}


def _beleg_schreiben(pfad, ergebnis, hinweis):
    text = "# E0 Rest-Messung (#3583)\n\n" + hinweis + "\n\n"
    text += "```json\n" + json.dumps(ergebnis, ensure_ascii=True, indent=2) + "\n```\n"
    atomic_write_text(pfad, text, caller_hint="3583 E0 Beleg")
    if not validate_code_write(pfad)["ok"]:
        raise ValueError("Beleg nicht validierbar")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--eingabe", type=Path, help="Offline-Beobachtungen als JSON-Liste")
    parser.add_argument("--quellen", type=Path, help="Offline-Preisfixtures (oc_models.json etc.)")
    parser.add_argument("--probe", type=Path, help="Kontrollierte Vorrang-Probe, nur lesen")
    parser.add_argument("--kostenexport", type=Path, help="Lesender ClickHouse-Kostenexport (Handgriff), JSON-Liste")
    parser.add_argument("--ausgabe", type=Path, default=None)
    parser.add_argument("--jetzt", help="ISO-Datum fuer reproduzierbaren Offline-Lauf")
    args = parser.parse_args(argv)
    if args.ausgabe is None:
        args.ausgabe = beleg_pfad()
    jetzt = datetime.fromisoformat(args.jetzt) if args.jetzt else datetime.now(timezone.utc)
    print("E0 Start: V2-Listenpfad, nur GET; Rollenfenster 14 Tage, 50 Huellen je Harness "
          "(Plan B0/B5), opencode-Abgleich: 50 juengste opencode.* im Fenster (#3583), keine Vollerhebung.", flush=True)
    try:
        if args.eingabe:
            beob = json.loads(args.eingabe.read_text(encoding="utf-8"))
        else:
            # Die erste Messung liest den ganzen Bestand: spaete alte Daten nicht verlieren.
            beob = list(lm.beobachtungen_holen(None, jetzt.isoformat()))
        def holen(url):
            namen = {lm.OPENCODE_URL: "oc_models.json", lm.MODELSDEV_URL: "modelsdev_auszug.json", lm.MOAT_URL: "moat_auszug.md"}
            text = (args.quellen / namen[url]).read_text(encoding="utf-8")
            return text if url == lm.MOAT_URL else json.loads(text)
        preise = lm.preise_abrufen(holen=holen if args.quellen else None, jetzt=jetzt)
        probe = json.loads(args.probe.read_text(encoding="utf-8")) if args.probe else None
        kostenexport = kostenexport_lesen(args.kostenexport) if args.kostenexport else None
        r = messen(beob, preise, jetzt, probe, kostenexport)
        hinweis = ("**Offline-Beobachtungen, kein Live-Beleg.**" if args.eingabe
                   else "V2-Listenpfad, nur lesende GETs.")
        _beleg_schreiben(args.ausgabe, r, hinweis)
        print("E0 Beleg: %s; direkte Herkunft/Vorrang siehe offene Belege." % args.ausgabe, flush=True)
        return 0
    except (OSError, ValueError, lm.PreisAbgleichFehler) as exc:
        grund = str(exc) if isinstance(exc, lm.PreisAbgleichFehler) else type(exc).__name__
        print("E0 BLOCKER: %s; keine Messwerte erfunden." % grund, flush=True)
        # Auch ein Ausfall ist ein Beleg, aber niemals eine Stichprobe n=0.
        try:
            _beleg_schreiben(args.ausgabe,
                             {"status": "blockiert", "zeitpunkt": jetzt.isoformat(),
                              "grund": grund, "lesepfad": "/api/public/v2/observations",
                              "offen": ["direkte provided/calculated-Herkunft",
                                        "Plugin-0 und Listenpreis-Abweichung",
                                        "Rollenanteile der letzten 14 Tage",
                                        "kontrollierte Definitionsvorrang-Probe"]},
                             "**Live-Messung nicht gemessen: Zugriff blockiert.**\n\n"
                             "Hans startet Langfuse und stellt den vorhandenen Zugang bereit. "
                             "Keine Zugangsdatei gelesen, keine Testdefinition angelegt. "
                             "Optionaler pi-Lauf nicht gestartet.\n\n"
                             "Handgriff #3583: https://github.com/Hans-Henschel/kalter-stern/"
                             "issues/3583#issuecomment-7506212517")
        except (OSError, ValueError):
            print("E0 Beleg konnte nicht geschrieben werden; BLOCKER bleibt bestehen.", flush=True)
        return 3


if __name__ == "__main__":
    sys.exit(main())
