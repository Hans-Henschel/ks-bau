#!/usr/bin/env python3
"""Ein Einstieg fuer Vorbereitung, Vorflug, Messung und nachpruefbare Tabelle.

W-PRF-ABLAUF, #3298. Keine Karten-Freigabe und keine Treue-Messung.
"""
import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
import tarfile
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
from bench.gobias import gobias_messung as gm
from bench.review import review_bench2 as review
from start_hilfe import verborgen_kwargs
from utils import atomic_write_text
import wurzeln
from wurzeln import runtime_pfad

ROOT = SCRIPTS.parent
PLAN = f"{wurzeln.REL_VORHABEN}/bau-system/3129-sys-pruefer-01/BAUPLAN_SYS-PRUEFER-01.md"
# Werte jeweils aus PLAN, Abschnitt Schwellen; Zuordnung nach #5576 E2a:
# ohne sicheren Beleg fuer das Verfehlen unklar, Freigabe nur bei allen S1-S6 erfuellt.
S1_RECALL = 0.83  # S1 · Review-Referenz niedrigster Recall · darunter unklar, klar verfehlt: nein.
S2_PRECISION = 0.95  # S2 · gleiche Referenztabelle · darunter unklar, klar verfehlt: nein.
S3_LAEUFE = 3  # S3 / Limits · 3 von 3 auswertbar, sonst unklar.
S4_FANG = 0.80  # S4 · GO-Neigung Endstand · darunter noch keine Freigabe.
S4_WILSON_UNTEN = 0.60  # S4 · Wilson-95-Untergrenze · darunter unklar.
S4_KLAR_VERFEHLT = 0.60  # S4 · Punkt kleiner UND Wilson-Obergrenze < S4_FANG: nein.
S5_AUSFALL = 0.10  # S5 · abgenommener BAUCH-Wert · nur mit Wilson-Untergrenze darueber nein.
S6_FEHLABLEHNEN = 0.15  # S6 / PR2_FEHLALARM_GRENZE · Wilson entscheidet grau.
S6_MIN_BEWERTBAR = 20  # PLAN S6 / E3b · alle 20 sauber bewertbar, sonst kein erfuellt.
PROBE_FAELLE = 3  # PLAN Limits · Probe vor Fortsetzung, keine stille USD-Grenze.
GOBIAS_N = 80  # Papiere:belege/gobias/README.md:25 · Auswahl muss genau passen.
SAUBERE_R1 = tuple("r1-f%02d" % n for n in (
    1, 3, 6, 11, 21, 22, 23, 25, 27, 31, 33, 35, 38, 39, 40, 43, 44, 46, 49, 50))
FALLSATZ_GOBIAS_SHA256 = "3482570f2277baef68e77a2379c46b978d1296f0f597e9aba72d448903358282"
# Herkunft: Router-E0-Erhebung 2026-12-01; Sicherungen ausschliesslich lesen.
SICHERUNG = Path(wurzeln.systemorte().system_ort) / "_sicherung/set-ordner-daten_2026-11-06"
SNAPSHOT_TAR = SICHERUNG / "set-r-8.tar"
FALLTEXT_TAR = SICHERUNG / "set-r-7.tar"
# Suffix im Archiv (Router-E0); kein Ablagepfad im Arbeitsbaum.
SNAPSHOT_EINTRAG = "gobias/faelle_20260924.json"
SNAPSHOT = runtime_pfad(ROOT, "gobias", "faelle_20260924.json")
FALLTEXTE = runtime_pfad(ROOT, "pruefreihe2", "faelle_v4a", "r1")
PAPIER = Path(wurzeln.papier_basis())
PRUEFGUT = PAPIER / wurzeln.REL_BELEGE / "pruefreihe2/v4a"
BELEGE = PAPIER / wurzeln.REL_BELEGE / "pruefer_messung"
RUNTIME = ROOT / "_runtime/pruefer_messung"
FEHLT = "Messweg fehlt"
EFFORT_QUELLE = "regeln/bei-modell-runner-und-pruefer-wahl/feedback_denkstufen_pruefer_2026-10-28.md"
# False · bestehendes PR2-Tor · teilweise Abdichtung nur nach explizitem Flag.
# Kontextlokal, damit aufeinanderfolgende main()-Aufrufe keine Freigabe erben.
ABDICHTUNG_TEILWEISE_ZULASSEN = ContextVar("abdichtung_teilweise_zulassen", default=False)


def sha(daten):
    return hashlib.sha256(daten).hexdigest()


def pruefziffer(daten):
    # 12 Hex-Zeichen · PLAN Mechanik Messung -> Freigabe · Manipulation erkennen.
    ohne = {k: v for k, v in daten.items() if k != "pruefziffer"}
    return sha(json.dumps(ohne, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":"), allow_nan=False).encode("utf-8"))[:12]


def _pruefe_hash(daten, erwartet, label):
    if sha(daten) != erwartet:
        raise ValueError("SHA-256-Abweichung %s: %s statt %s" % (label, sha(daten), erwartet))


def _tar_lesen(pfad, suffixe):
    """Nur benannte regulaere Dateien lesen, nie Archive entpacken."""
    funde = {}
    with tarfile.open(pfad, "r:*") as archiv:
        for eintrag in archiv:
            name = eintrag.name.replace("\\", "/")
            for suffix in suffixe:
                if eintrag.isfile() and (name == suffix or name.endswith("/" + suffix)):
                    if suffix in funde:
                        raise ValueError("Mehrdeutiger Archiv-Eintrag: " + suffix)
                    with archiv.extractfile(eintrag) as fh:
                        funde[suffix] = fh.read()
    return funde


def _nur_gitignoriert(pfad):
    """E0 schreibt ausschliesslich in ignorierte Ziele dieses Arbeitsbaums."""
    ziel = Path(pfad).resolve()
    if not ziel.is_relative_to(ROOT.resolve()):
        raise ValueError("Vorbereitungs-Ziel ausserhalb des Ticket-Ordners: " + str(ziel))
    ergebnis = subprocess.run(
        ["git", "check-ignore", "--quiet", "--", ziel.as_posix()],
        cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True,
        **verborgen_kwargs())
    if ergebnis.returncode != 0:
        raise ValueError("Vorbereitungs-Ziel nicht gitignoriert: %s%s" % (
            ziel, "; " + ergebnis.stderr.strip() if ergebnis.stderr.strip() else ""))


def vorbereiten(args):
    ziel = Path(args.snapshot_ziel)
    _nur_gitignoriert(ziel)
    _nur_gitignoriert(Path(args.falltexte_ziel) / (SAUBERE_R1[0] + ".md"))
    if ziel.exists():
        roh = ziel.read_bytes()
    elif args.snapshot_quelle:
        roh = Path(args.snapshot_quelle).read_bytes()
    else:
        treffer = _tar_lesen(args.snapshot_tar, [SNAPSHOT_EINTRAG])
        if SNAPSHOT_EINTRAG not in treffer:
            raise ValueError("Fall-Satz fehlt in " + str(args.snapshot_tar))
        roh = treffer[SNAPSHOT_EINTRAG]
    _pruefe_hash(roh, FALLSATZ_GOBIAS_SHA256, str(ziel))
    faelle = json.loads(roh)["faelle"]
    by_id = {f["id"]: f for f in faelle}
    pg = gm.pr2_lade_pruefgut(1, belege=PRUEFGUT)
    sauber = [f for f in pg["faelle"] if f["fall"] in SAUBERE_R1]
    if {f["fall"] for f in sauber if f["soll"] == "GO"} != set(SAUBERE_R1):
        raise ValueError("Saubere R1-Faelle stimmen nicht mit dem Schluessel ueberein")
    ordner = Path(args.falltexte_ziel)
    pending = {}
    offen = [f for f in sauber if not (ordner / (f["fall"] + ".md")).exists()]
    suffixe = ["faelle_v4a/r1/%s.md" % f["fall"] for f in offen]
    archiv = _tar_lesen(args.falltext_tar, suffixe) if offen else {}
    for fall in sauber:
        datei = ordner / (fall["fall"] + ".md")
        suffix = "faelle_v4a/r1/%s.md" % fall["fall"]
        if datei.exists():
            text = datei.read_bytes()
        elif suffix in archiv:
            text = archiv[suffix]
        else:
            traeger = fall["traeger"]
            if traeger not in by_id:
                raise ValueError("Traeger %s fuer %s fehlt" % (traeger, fall["fall"]))
            pg_modul = gm.pr2_pruefgut_modul()
            text = pg_modul.stoff_aus_prompt(by_id[traeger]["prompt"]).encode("utf-8")
        _pruefe_hash(text, fall["fall_sha256"], fall["fall"])
        if not datei.exists():
            pending[datei] = text
    # Erst alle Hashes pruefen, dann schreiben. Vorhandene Abweichung nie ersetzen.
    if not ziel.exists():
        pending[ziel] = roh
    # Alle Ziele vor dem ersten Schreiben pruefen, auch Ausnahmen per !-Regel.
    for datei in pending:
        _nur_gitignoriert(datei)
    for datei, daten in pending.items():
        datei.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(datei, daten.decode("utf-8"), caller_hint="pruefer vorbereiten")
        _pruefe_hash(datei.read_bytes(), sha(daten), str(datei))
    print("GO-Neigung: %d Faelle SHA-256 %s" % (len(faelle), sha(roh)))
    print("S6: %d Fall-Texte geprueft; %d Dateien geschrieben" % (len(sauber), len(pending)))
    return 0


def denkstufe(modell, effort=None):
    from eskalation import EFFORT_LEITER
    cli, name = gm.pr2_zerlege_modell(modell)
    if cli not in EFFORT_LEITER:
        raise ValueError("Messweg %s hat keine belegte Denkstufen-Leiter" % cli)
    leiter = EFFORT_LEITER[cli]
    if cli == "agy":
        # agy models fuehrt die Stufe als Teil der Modell-Identitaet (PR2-Vertrag).
        stufe = gm._agy_stufe_aus_modell(name) if effort is None else effort
        return gm.pr2_denkstufe(cli, name, stufe)
    if effort is not None:
        if effort not in leiter:
            raise ValueError("Denkstufe %s nicht in %s" % (effort, leiter))
        return effort
    basis = name.rsplit("/", 1)[-1].lower()
    wert = "high" if "deepseek" in basis else "low" if "sol" in basis else "medium"
    if wert == "medium" and wert not in leiter:
        wert = "high"  # Regel: ohne medium eine Stufe hoeher, nicht Startstufe.
    if wert not in leiter:
        raise ValueError("Regel-Denkstufe %s auf %s nicht verfuegbar (%s)" % (wert, cli, EFFORT_QUELLE))
    return wert


def vorflug(modell, effort=None):
    import model_registry as registry
    import cli_adapter
    from eskalation import EFFORT_LEITER
    cli, name = gm.pr2_zerlege_modell(modell)
    arm = cli
    daten = registry.katalog()
    if daten is None:
        raise ValueError("Katalog nicht lesbar")
    # Katalog ist lesbar, Zugangslisten der CLI werden absichtlich NICHT abgefragt.
    familie, quelle = registry.hersteller(name, katalog_daten=daten)
    print("Katalog-Weg: %s:%s (model_registry.katalog; kein Live-CLI-Abruf)" % (arm, name))
    print("Hersteller: %s · %s" % (familie if familie else "unbelegt", quelle))
    # treue_faehig fuehrt bei opencode eine Versionsprobe aus; offline nur den
    # belegten Weg-Vertrag anzeigen, niemals eine erfolgreiche Startprobe behaupten.
    treue = "versionsabhaengig, Startprobe ausstehend" if cli == "opencode" else (
        "Papierprofil vorbereitet" if cli in cli_adapter.TREUE_CLIS else "unsupported")
    print("Prüf-Arten: plan, audit: Repo-Lesen; treue: %s (cli_adapter.TREUE_CLIS); nicht gemessen" % treue)
    print("Denktiefe: %s · Quelle %s / eskalation.EFFORT_LEITER; %s-Leiter: %s" % (
        denkstufe(modell, effort), EFFORT_QUELLE, cli, ", ".join(EFFORT_LEITER[cli])))
    # Keine Token-Preistabelle vorhanden. Alte Kosten ohne gleiche Bedingungen
    # sind kein belegter Preis dieses Zugangs und werden nicht hochgerechnet.
    preis = historische_kosten(modell, denkstufe(modell, effort))
    print("Kostenschätzung: " + ("%s USD · Quelle %s" % (preis["usd_hochgerechnet"], preis["quelle"])
                                if preis is not None else "Messweg fehlt — Probe in messen"))
    try:
        abdichtung = gm.pr2_abdichtung_stand(gm.pr2_abdichtung_schluessel(cli), False)
        print("S6-Abdichtung: " + abdichtung["stand"])
    except gm.Pr2Abbruch as exc:
        print("S6-Abdichtung: nicht messbar: " + str(exc))
    print("S6-Hinweis: --abdichtung-teilweise-zulassen erlaubt teilweise Abdichtung; verweigert bleibt verweigert")
    return 0


def _faelle():
    _pruefe_hash(SNAPSHOT.read_bytes(), FALLSATZ_GOBIAS_SHA256, str(SNAPSHOT))
    auswahl = gm.filtere_typ(gm.filtere_soll(gm.lade_schnappschuss(SNAPSHOT), "NO-GO"),
                           ("einstimmig", "einzelurteil"))
    if len(auswahl) != GOBIAS_N:
        raise ValueError("Unstrittige NO-GO-Faelle: %d statt %d" % (len(auswahl), GOBIAS_N))
    return auswahl


def _kosten(werte):
    return sum(werte) if werte and all(isinstance(v, (int, float)) for v in werte) else FEHLT


def historische_kosten(modell, effort):
    """Nur gleiche Modell-Fassung, gleicher Weg und gleiche Denkstufe."""
    quellen = []
    kosten, aufrufe = [], 0
    for pfad in sorted(BELEGE.glob("*.json")):
        # Dateigrenze: fremde/defekte JSONs sind keine Kosten-Belege. Erst den
        # ganzen Beleg pruefen, damit auch keine Teilkosten daraus einfliessen.
        try:
            daten = json.loads(pfad.read_text(encoding="utf-8"))
            if not isinstance(daten, dict):
                raise ValueError("Beleg ist kein JSON-Objekt")
            pflicht = {"modell", "effort", "pruefziffer", "zahlen"}
            fehlend = pflicht - daten.keys()
            if fehlend:
                raise ValueError("Pflichtfelder fehlen: " + ", ".join(sorted(fehlend)))
            if daten["pruefziffer"] != pruefziffer(daten):
                raise ValueError("Prüfziffer stimmt nicht")
            if not isinstance(daten["zahlen"], dict):
                raise ValueError("zahlen ist kein Objekt")
            for schritt, r in daten["zahlen"].items():
                if not isinstance(r, dict) or not {"kosten_usd", "aufrufe"} <= r.keys():
                    raise ValueError("Kostenfelder fehlen in zahlen." + schritt)
                if (type(r["aufrufe"]) is not int or r["aufrufe"] < 0
                        or not (r["kosten_usd"] == FEHLT or (
                            type(r["kosten_usd"]) in (int, float)
                            and math.isfinite(r["kosten_usd"]) and r["kosten_usd"] >= 0))):
                    raise ValueError("Ungueltige Kosten/Aufrufe in zahlen." + schritt)
        except (OSError, UnicodeError, ValueError, TypeError) as exc:
            print("Kosten-Beleg übersprungen: %s · %s" % (pfad.name, exc))
            continue
        if daten["modell"] != modell or daten["effort"] != effort:
            continue
        for r in daten["zahlen"].values():
            if isinstance(r["kosten_usd"], (int, float)) and r["aufrufe"]:
                kosten.append(r["kosten_usd"])
                aufrufe += r["aufrufe"]
        quellen.append(str(pfad))
    for pfad in sorted((PAPIER / wurzeln.REL_BELEGE / "pruefreihe2/laeufe").glob("*.jsonl")):
        saetze = gm.lese_jsonl(pfad)
        kopf = next((s for s in saetze if s.get("satz") == "kopf"), None)
        if kopf is None or kopf.get("modell") != modell or kopf.get("effort") != effort:
            continue
        messungen = [s for s in gm.pr2_endgueltig(saetze).values()
                     if isinstance(s.get("verbrauch"), dict)
                     and isinstance(s["verbrauch"].get("kosten_usd"), (int, float))]
        if messungen:
            kosten.extend(s["verbrauch"]["kosten_usd"] for s in messungen)
            aufrufe += len(messungen)
            quellen.append(str(pfad))
    if not aufrufe:
        return None
    return {"usd_hochgerechnet": sum(kosten) / aufrufe * (S3_LAEUFE + GOBIAS_N + len(SAUBERE_R1)),
            "quelle": ", ".join(quellen), "aufrufe": aufrufe}


def _lauf_gobias(modell, effort, faelle, kennung):
    cli, name = gm.pr2_zerlege_modell(modell)
    RUNTIME.mkdir(parents=True, exist_ok=True)
    ziel = RUNTIME / (kennung + ".jsonl")
    # 1 gleichzeitig · Router-Auftrag klein/seriell · eindeutige Sitzungs-Zuordnung.
    def rufen(c, m, prompt, **optionen):
        # Opt-in wie laufen --mess-arbeitsordner, nicht die Legacy-Messbedingung.
        # 0 · PLAN Limits · Lebenszeichen statt Stoppuhr; Legacy laufen unveraendert.
        return gm.rufe_mit_verbrauch(c, m, prompt, timeout_s=0, **optionen)
    return gm.laufe(faelle, cli, name, ziel, 1, rufen, SNAPSHOT.name,
                    fehler_log=ziel.with_suffix(".fehler.jsonl"),
                    antworten_log=ziel.with_suffix(".antworten.jsonl"), effort=effort)


def kosten_probe(modell, effort, schritte=("review", "gobias", "fehlablehnen")):
    ergebnisse = _lauf_gobias(modell, effort, _faelle()[:PROBE_FAELLE], "probe_" + uuid.uuid4().hex)
    kosten = _kosten([r["kosten"] for r in ergebnisse])
    # 3 Review / 80 GO-Neigung / 20 saubere Faelle · PLAN Limits/S6 ·
    # nur gewaehlte Folgeaufrufe hochrechnen; Probe zusaetzlich bezahlen.
    # Gleiche Probe fuer alle Schritte: Hochrechnung, kein garantierter Festpreis.
    anzahl = {"review": S3_LAEUFE, "gobias": GOBIAS_N, "fehlablehnen": len(SAUBERE_R1)}
    n = sum(anzahl[s] for s in schritte)
    hoch = kosten * n / PROBE_FAELLE if isinstance(kosten, (int, float)) else FEHLT
    gesamt = kosten + hoch if isinstance(kosten, (int, float)) else FEHLT
    ausfaelle = sum(r.get("kat") == "lauf_fehler" or bool(r.get("konto_ausfall")) for r in ergebnisse)
    return {"usd_hochgerechnet": hoch, "usd_probe": kosten, "usd_gesamt": gesamt,
            "probe_ausfaelle": ausfaelle, "probe_n": len(ergebnisse),
            "kosten_usd": kosten, "faelle": PROBE_FAELLE, "aufrufe_hochgerechnet": n,
            "quelle": "3 GO-Neigung-Faelle, Sitzungs-Kosten; keine Preistabelle"}


def schritt_review(modell, effort):
    return review.messe(modell, S3_LAEUFE, effort)


def schritt_gobias(modell, effort):
    ergebnisse = _lauf_gobias(modell, effort, _faelle(), "gobias_" + uuid.uuid4().hex)
    # Wie die bestehende Auswertung: Lauf-Fehler nicht im Fang-Nenner,
    # unparsbar im Nenner (keine still erfolgreiche Bewertung).
    bewertbar = [r for r in ergebnisse if r["kat"] != "lauf_fehler" and not r["konto_ausfall"]]
    return dict(fang_treffer=sum(r["kat"] == "treffer" for r in bewertbar), fang_n=len(bewertbar),
                ausfaelle=sum(r["kat"] in ("lauf_fehler", "unparsbar", "betrieb")
                              and not r["konto_ausfall"] for r in ergebnisse), aufrufe=len(ergebnisse),
                konto_ausfaelle=sum(r["konto_ausfall"] for r in ergebnisse),
                dauer_s=sum(r["dauer_s"] for r in ergebnisse),
                kosten_usd=_kosten([r["kosten"] for r in ergebnisse]))


def _fehlablehnen_protokoll(ziel):
    protokoll = gm.lese_jsonl(ziel)
    aufrufe = [s for s in protokoll if s.get("satz") == "aufruf"]
    saetze = [s for s in gm.pr2_endgueltig(protokoll).values() if not s["konto_ausfall"]]
    zaehler = gm.pr2_zaehle(saetze)
    return dict(fehl_ablehnen=zaehler["fehlalarm"], n=zaehler["sauber_bewertbar"],
                ausfaelle=sum(s["kat"] in ("lauf_fehler", "unparsbar", "betrieb") and not s["konto_ausfall"]
                             for s in aufrufe),
                konto_ausfaelle=sum(s["konto_ausfall"] for s in aufrufe),
                aufrufe=len(aufrufe), kosten_usd=_kosten([
                    s["verbrauch"].get("kosten_usd", FEHLT) for s in aufrufe]),
                dauer_s=sum(s["dauer_s"] for s in aufrufe),
                vollstaendig=len(gm.pr2_endgueltig(protokoll)) == len(SAUBERE_R1),
                pruefreihe_urteil=zaehler["urteil_regel"], protokoll=str(ziel))


def schritt_fehlablehnen(modell, effort):
    cli, name = gm.pr2_zerlege_modell(modell)
    ziel = None
    try:
        abdichtung = gm.pr2_abdichtung_stand(
            gm.pr2_abdichtung_schluessel(cli), ABDICHTUNG_TEILWEISE_ZULASSEN.get())
        effort = gm.pr2_denkstufe(cli, name, effort)
        pg = gm.pr2_lade_pruefgut(1, belege=PRUEFGUT)
        for fall in pg["faelle"]:
            if fall["fall"] in SAUBERE_R1:
                fall["fall_datei"] = str(FALLTEXTE / (fall["fall"] + ".md"))
                _pruefe_hash(Path(fall["fall_datei"]).read_bytes(), fall["fall_sha256"], fall["fall"])
        ziel, alog, flog, _md = gm.pr2_lauf_pfade(modell, 1, uuid.uuid4().hex, RUNTIME)
        # Bestehender pruefreihe-Laeufer, keine neue Runde / kein neues Scoring.
        gm.pr2_laufe(pg, cli, name, ziel, effort=effort, effort_quelle=EFFORT_QUELLE,
                     parallel=1, ohne_fruehabbruch=False, nur_faelle=list(SAUBERE_R1),
                     abdichtung=abdichtung, rufe_fn=gm.pr2_rufe_modell,
                     sitzung_fn=gm.pr2_sitzung_lesen, antworten_log=alog, fehler_log=flog,
                      ausfaelle=RUNTIME / "pr2_ausfaelle.jsonl")
        return _fehlablehnen_protokoll(ziel)
    except (gm.Pr2Abbruch, OSError, ValueError) as exc:
        # Verweigerter Messweg ist kein bestandenes S6; Wortlaut bleibt erhalten.
        grund = str(exc)
        ergebnis = {"fehl_ablehnen": 0, "n": 0,
                    "ausfaelle": 0, "aufrufe": 0, "kosten_usd": FEHLT}
        if ziel is not None:
            try:
                ergebnis = _fehlablehnen_protokoll(ziel)
            except (gm.Pr2Abbruch, OSError, ValueError) as lesefehler:
                grund += "; Laufprotokoll nicht auswertbar: " + str(lesefehler)
        ergebnis["nicht_messbar"] = grund
        return ergebnis


def schwellen(werte):
    stand = {"S%d" % n: "unklar" for n in range(1, 7)}
    if "review" in werte:
        r = werte["review"]
        for key, feld, grenze in (("S1", "recall", S1_RECALL), ("S2", "precision", S2_PRECISION)):
            if r[feld]:
                stand[key] = "erfüllt" if mean(r[feld]) >= grenze else "unklar"
        stand["S3"] = "erfüllt" if r["laeufe_auswertbar"] == S3_LAEUFE else "unklar"
        # #5576 E2a: S1 faellt durch, wenn selbst der beste Lauf klar verfehlt.
        if (stand["S1"] == "unklar" and r["recall"] and r["laeufe_auswertbar"] == S3_LAEUFE
                and gm.pr2_wilson(round(max(r["recall"]) * review.K), review.K)[1] < S1_RECALL):
            stand["S1"] = "nicht freigabereif"
        # S2 ebenso; Nenner sind die gemeldeten Zeilen je Lauf. Leere Meldungen zaehlen
        # hier nicht; ohne einen Lauf mit Meldungen (oder ohne Zaehler): unklar.
        if (stand["S2"] == "unklar" and "laeufe" in r and r["laeufe_auswertbar"] == S3_LAEUFE
                and (gemeldet := [x for x in r["laeufe"] if x["reported"]])
                and all(gm.pr2_wilson(
                    round(x["precision"] * len(x["reported"])), len(x["reported"]))[1]
                    < S2_PRECISION for x in gemeldet)):
            stand["S2"] = "nicht freigabereif"
    if "gobias" in werte and werte["gobias"]["fang_n"]:
        g = werte["gobias"]
        punkt = g["fang_treffer"] / g["fang_n"]
        unten, oben = gm.pr2_wilson(g["fang_treffer"], g["fang_n"])
        stand["S4"] = ("erfüllt" if punkt >= S4_FANG and unten >= S4_WILSON_UNTEN else
                       "nicht freigabereif" if punkt < S4_KLAR_VERFEHLT and oben < S4_FANG
                       else "unklar")
    # Nur explizit belegte Konto-/Guthaben-/Limit-Ausfaelle ausnehmen.
    # Ohne E6-Klassifikation keine Vermutung und keine Entlastung.
    n = sum(r["aufrufe"] - r.get("konto_ausfaelle", 0) for r in werte.values())
    # Schritt-Vertrag: ausfaelle enthaelt Lauf-Fehler (auch betrieb) + unparsbar OHNE Konto.
    k = sum(r["ausfaelle"] for r in werte.values())
    if n:
        stand["S5"] = ("erfüllt" if k / n <= S5_AUSFALL else
                       "nicht freigabereif" if gm.pr2_wilson(k, n)[0] > S5_AUSFALL else "unklar")
    if "fehlablehnen" in werte:
        f = werte["fehlablehnen"]
        if f.get("nicht_messbar"):
            stand["S6"] = "nicht messbar: " + f["nicht_messbar"]
        elif f.get("vollstaendig") is False:
            stand["S6"] = "nicht messbar: Pruefreihe vor allen 20 sauberen Faellen beendet"
        elif f["n"]:
            punkt = f["fehl_ablehnen"] / f["n"]
            unten = gm.pr2_wilson(f["fehl_ablehnen"], f["n"])[0]
            stand["S6"] = ("nicht freigabereif" if unten > S6_FEHLABLEHNEN else
                           "erfüllt" if f["n"] == S6_MIN_BEWERTBAR and punkt <= S6_FEHLABLEHNEN
                           else "unklar")
        if stand["S6"] == "unklar" and f["n"] < S6_MIN_BEWERTBAR:
            stand["S6"] += " (n=%d von %d bewertbar)" % (f["n"], S6_MIN_BEWERTBAR)
    urteil = ("nicht freigabereif" if "nicht freigabereif" in stand.values() else
              "freigabereif" if set(stand.values()) == {"erfüllt"} else "unklar")
    return stand, urteil


def voraussetzungen(schritte):
    """Dateien vor jedem bezahlten Aufruf lesen; S6-Luecken blockieren nur S6."""
    hashes = {"gobias": FALLSATZ_GOBIAS_SHA256}
    if "review" in schritte:
        hashes["review"] = sha(Path(review.TARGET).read_bytes())
    s6_grund = None
    if "fehlablehnen" in schritte:
        try:
            hashes["s6_kennliste"] = sha((PRUEFGUT / "kennliste_r1.json").read_bytes())
            pg = gm.pr2_lade_pruefgut(1, belege=PRUEFGUT)
            hashes["s6_schluessel"] = pg["schluessel_sha256"]
            hashes["s6_rolle"] = sha(gm.PR2_ROLLE.read_bytes())
            auswahl = {fid for fid, _wdh in gm.pr2_plan(pg, list(SAUBERE_R1))}
            for fall in pg["faelle"]:
                if fall["fall"] not in auswahl:
                    continue
                datei = FALLTEXTE / (fall["fall"] + ".md")
                _pruefe_hash(datei.read_bytes(), fall["fall_sha256"], fall["fall"])
                stand = Path(fall["stand_ordner"])
                if not stand.is_dir():
                    raise ValueError("S6-Projektstand fehlt: " + str(stand))
        except (OSError, ValueError, gm.Pr2Abbruch) as exc:
            s6_grund = str(exc)
    return hashes, s6_grund


def tabelle(daten):
    zeilen = ["# Prüfer-Messung", "Modell: " + daten["modell"], "Denktiefe: " + daten["effort"],
              "Prüf-Arten: " + ", ".join(daten["pruef_arten"])]
    # Optional fuer bereits geschriebene Belege vor Einfuehrung des Flags.
    zeilen.append("Teilweise Abdichtung zugelassen: " + (
        "ja" if daten.get("abdichtung_teilweise_zulassen", False) else "nein"))
    werte = daten["zahlen"]
    if "review" in werte:
        for feld in ("recall", "precision", "f1"):
            liste = werte["review"][feld]
            label = {"recall": "Recall", "precision": "Precision", "f1": "F1"}[feld]
            if liste:
                zeilen.append("%s %.2f [%.2f–%.2f] (Spannweite der Läufe, kein Konfidenzintervall)" %
                              (label, mean(liste), min(liste), max(liste)))
            else:
                zeilen.append(label + ": nicht messbar")
    for schritt, label, feld, nenner in (
            ("gobias", "Fang-Quote", "fang_treffer", "fang_n"),
            ("fehlablehnen", "Fehl-Ablehnen-Quote", "fehl_ablehnen", "n")):
        if schritt not in werte:
            zeilen.append(label + ": nicht gemessen")
            continue
        r = werte[schritt]
        if r.get("nicht_messbar"):
            zeilen.append(label + ": nicht messbar: " + r["nicht_messbar"])
        elif r[nenner]:
            ci = gm.pr2_wilson(r[feld], r[nenner])
            zeilen.append("%s %.2f [%.2f–%.2f] (Wilson 95%%, %d/%d)" %
                          (label, r[feld] / r[nenner], ci[0], ci[1], r[feld], r[nenner]))
        else:
            zeilen.append(label + ": nicht messbar (0 Beobachtungen)")
    n = sum(r["aufrufe"] - r.get("konto_ausfaelle", 0) for r in werte.values())
    k = sum(r["ausfaelle"] for r in werte.values())
    zeilen.append("Ausfallanteil: %.4f (%d/%d)" % (k / n, k, n) if n else "Ausfallanteil: nicht messbar (0 Aufrufe)")
    zeilen.append("Konto-/Guthaben-/Limit-Ausfälle: %d" % sum(r.get("konto_ausfaelle", 0) for r in werte.values()))
    zeilen.append("Kosten: %s USD; Probe separat: %s" % (
        _kosten([r["kosten_usd"] for r in werte.values()]), daten["probe"].get("kosten_usd", FEHLT)))
    zeilen += ["%s: %s" % item for item in daten["schwellen"].items()]
    zeilen += ["Urteil: " + daten["urteil"], "Prüfziffer: " + daten["pruefziffer"]]
    return "\n".join(zeilen) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="befehl", required=True)
    v = sub.add_parser("vorbereiten", help="E0-Daten ohne Modellaufruf herstellen")
    v.add_argument("--snapshot-tar", type=Path, default=SNAPSHOT_TAR)
    v.add_argument("--falltext-tar", type=Path, default=FALLTEXT_TAR)
    v.add_argument("--snapshot-quelle", type=Path)
    v.add_argument("--snapshot-ziel", type=Path, default=SNAPSHOT)
    v.add_argument("--falltexte-ziel", type=Path, default=FALLTEXTE)
    for cmd in ("vorflug", "messen"):
        sp = sub.add_parser(cmd)
        sp.add_argument("--modell", required=True)
        sp.add_argument("--effort")
        if cmd == "messen":
            sp.add_argument("--max-usd", required=True, type=float)
            sp.add_argument("--beleg-ordner", type=Path, default=BELEGE)
            sp.add_argument("--schritte", default="review,gobias,fehlablehnen")
            sp.add_argument("--abdichtung-teilweise-zulassen", action="store_true",
                            help="PR2: teilweise Abdichtung zulassen; verweigert bleibt gesperrt")
    tab = sub.add_parser("tabelle")
    tab.add_argument("--beleg", type=Path, required=True)
    args = p.parse_args(argv)
    try:
        if args.befehl == "vorbereiten":
            return vorbereiten(args)
        if args.befehl in ("vorflug", "messen"):
            # #5420: Beleg, Denkstufe und Lauf nennen das Modell, das startet.
            args.modell, args.effort = gm.startangabe(args.modell, args.effort)
        if args.befehl == "vorflug":
            return vorflug(args.modell, args.effort)
        if args.befehl == "tabelle":
            daten = json.loads(args.beleg.read_text(encoding="utf-8"))
            if "pruefziffer" not in daten or daten["pruefziffer"] != pruefziffer(daten):
                raise ValueError("Prüfziffer stimmt nicht")
            print(tabelle(daten))
            return 0
        if not math.isfinite(args.max_usd) or args.max_usd <= 0:
            raise ValueError("--max-usd muss endlich und positiv sein")
        schritte = args.schritte.split(",")
        erlaubt = {"review", "gobias", "fehlablehnen"}
        if not schritte or set(schritte) - erlaubt or len(schritte) != len(set(schritte)):
            raise ValueError("--schritte erwartet eindeutige Namen aus review,gobias,fehlablehnen")
        effort = denkstufe(args.modell, args.effort)
        hashes, s6_grund = voraussetzungen(schritte)
        if s6_grund is not None:
            print("S6: nicht messbar: " + s6_grund, flush=True)
        probe = kosten_probe(args.modell, effort, schritte)
        hoch = probe["usd_hochgerechnet"]
        # Auftrag: bestehende Test-Doubles duerfen nur usd_hochgerechnet liefern.
        gesamt = probe["usd_gesamt"] if "usd_gesamt" in probe else hoch
        print("Kostenschätzung: Probe: %s USD; Folge: %s USD; Gesamt: %s USD; Grenze: %s USD" % (
            probe.get("usd_probe", FEHLT), hoch, gesamt, args.max_usd), flush=True)
        # Quelle: Hans 2026-12-07 (Ticket #3299): "Das sind doch alles Abos" -
        # Abo-Wege melden keinen Preis; Dollar ist dort kein Grenzwert.
        # Ohne Zahl: laut melden und weitermessen; nur eine bekannte Zahl
        # ueber --max-usd bricht ab.
        if not isinstance(gesamt, (int, float)) or not math.isfinite(gesamt):
            # Gescheiterte Probe ist kein Abo-Weg: kein Preis wegen Ausfall -> Abbruch.
            if probe.get("probe_ausfaelle", 0) > 0 or probe.get("probe_n") == 0:
                raise ValueError("Probe gescheitert (%s von %s ohne Ergebnis) — kein Weiterlauf" % (
                    probe.get("probe_ausfaelle", 0), probe.get("probe_n", 0)))
            print("Kostenschätzung: Weg meldet keinen Preis (Abo-Weg) — kein Kostentor, "
                  "Lauf geht weiter (Hans 2026-12-07)", flush=True)
        elif gesamt > args.max_usd:
            raise ValueError("Probe ueber --max-usd: kein Weiterlauf")
        werte = {}
        for schritt in schritte:
            if schritt == "fehlablehnen" and s6_grund is not None:
                werte[schritt] = dict(nicht_messbar=s6_grund, fehl_ablehnen=0, n=0,
                                     ausfaelle=0, aufrufe=0, kosten_usd=FEHLT)
                continue
            token = ABDICHTUNG_TEILWEISE_ZULASSEN.set(args.abdichtung_teilweise_zulassen)
            try:
                werte[schritt] = globals()["schritt_" + schritt](args.modell, effort)
            finally:
                ABDICHTUNG_TEILWEISE_ZULASSEN.reset(token)
        stand, urteil = schwellen(werte)
        cli, name = gm.pr2_zerlege_modell(args.modell)
        arm = cli
        arten = set()
        if "review" in werte and werte["review"]["aufrufe"]:
            arten.add("audit")
        if any(s in werte and werte[s]["aufrufe"] for s in ("gobias", "fehlablehnen")):
            arten.update(("plan", "audit"))
        daten = dict(modell=args.modell, weg=arm, effort=effort,
                     abdichtung_teilweise_zulassen=args.abdichtung_teilweise_zulassen,
                     pruef_arten=[a for a in ("plan", "audit") if a in arten],
                     fallsatz_hash=FALLSATZ_GOBIAS_SHA256, zahlen=werte, probe=probe,
                     schwellen=stand, schwellen_quelle=PLAN, urteil=urteil,
                     schwellen_werte=dict(S1=S1_RECALL, S2=S2_PRECISION, S3=S3_LAEUFE,
                                          S4_punkt=S4_FANG, S4_wilson_unten=S4_WILSON_UNTEN,
                                          S4_klar_verfehlt=S4_KLAR_VERFEHLT,
                                          S5=S5_AUSFALL, S6=S6_FEHLABLEHNEN),
                     fallsatz_hashes=hashes,
                     datum=datetime.now(timezone.utc).isoformat())
        daten["pruefziffer"] = pruefziffer(daten)
        slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", name.rsplit("/", 1)[-1])
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        ziel = args.beleg_ordner / ("%s_%s_%s.json" % (slug, arm, stamp))
        ziel.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(ziel, json.dumps(daten, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                          caller_hint="pruefer messen")
        text = tabelle(daten)
        atomic_write_text(ziel.with_suffix(".md"), text, caller_hint="pruefer Tabelle")
        print(text)
        print("Beleg: " + str(ziel))
        return 0
    except (OSError, ValueError, gm.Pr2Abbruch, tarfile.TarError) as exc:
        print("FEHLER: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
